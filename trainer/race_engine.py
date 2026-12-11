import random
import secrets
import time

from flask import current_app

from .db import get_db
from .typing_logic import accuracy_percent, collapse_whitespace, normalize_typed, words_per_minute

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 6
BOT_REACTION_SECONDS = 0.6
MAX_MISTAKES = 10000

AI_PROFILES = {
    "easy": {"label": "Easy", "name": "Rookie Bot", "wpm": (26, 34), "accuracy": (90, 94)},
    "normal": {"label": "Normal", "name": "Pacer Bot", "wpm": (50, 60), "accuracy": (94, 97)},
    "hard": {"label": "Hard", "name": "Turbo Bot", "wpm": (82, 95), "accuracy": (97, 99.5)},
}


class RaceError(Exception):
    pass


def now():
    return time.time()


def normalize_code(code):
    return "".join(ch for ch in (code or "").upper() if ch.isalnum())[:CODE_LENGTH]


def _new_code(db):
    while True:
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
        if db.execute("SELECT 1 FROM races WHERE code = ?", (code,)).fetchone() is None:
            return code


def _pick_text(level):
    rows = get_db().execute("SELECT id, content FROM texts WHERE level = ?", (level,)).fetchall()
    if not rows:
        raise RaceError("There are no practice texts for that level yet.")
    row = random.choice(rows)
    return row["id"], collapse_whitespace(row["content"])


def _add_human(db, race_id, user_id):
    db.execute(
        "INSERT INTO race_players (race_id, user_id, joined_at) VALUES (?, ?, ?)",
        (race_id, user_id, now()),
    )


def _add_bot(db, race_id, difficulty):
    profile = AI_PROFILES[difficulty]
    db.execute(
        "INSERT INTO race_players (race_id, bot_name, bot_wpm, bot_accuracy, joined_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (
            race_id,
            profile["name"],
            round(random.uniform(*profile["wpm"]), 1),
            round(random.uniform(*profile["accuracy"]), 1),
            now(),
        ),
    )


def create_race(user_id, kind, level, difficulty=None):
    if kind == "ai" and difficulty not in AI_PROFILES:
        raise RaceError("Choose Easy, Normal or Hard for the AI.")
    db = get_db()
    text_id, target = _pick_text(level)
    code = _new_code(db)
    cursor = db.execute(
        "INSERT INTO races (code, host_id, kind, difficulty, level, text_id, target_text, created_ts) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (code, user_id, kind, difficulty if kind == "ai" else None, level, text_id, target, now()),
    )
    race_id = cursor.lastrowid
    _add_human(db, race_id, user_id)
    if kind == "ai":
        _add_bot(db, race_id, difficulty)
    db.commit()
    return code


def get_race(code):
    return get_db().execute("SELECT * FROM races WHERE code = ?", (normalize_code(code),)).fetchone()


def _reload(race_id):
    return get_db().execute("SELECT * FROM races WHERE id = ?", (race_id,)).fetchone()


def players(race_id):
    return get_db().execute(
        "SELECT p.*, u.full_name, u.username FROM race_players p "
        "LEFT JOIN users u ON u.id = p.user_id WHERE p.race_id = ? ORDER BY p.joined_at, p.id",
        (race_id,),
    ).fetchall()


def player_for(race_id, user_id):
    return get_db().execute(
        "SELECT * FROM race_players WHERE race_id = ? AND user_id = ?", (race_id, user_id)
    ).fetchone()


def _player_count(race_id):
    return get_db().execute(
        "SELECT COUNT(*) AS n FROM race_players WHERE race_id = ?", (race_id,)
    ).fetchone()["n"]


def join_problem(race):
    if race["kind"] != "room":
        return "That is a private race against the AI."
    if race["status"] != "waiting":
        return "That race has already started. Ask the host for the rematch code."
    if now() - race["created_ts"] > current_app.config["RACE_ROOM_TTL_SECONDS"]:
        return "That room has expired. Ask the host to create a new one."
    if _player_count(race["id"]) >= current_app.config["RACE_MAX_PLAYERS"]:
        return "That room is full."
    return None


def join_race(code, user_id):
    race = get_race(code)
    if race is None:
        raise RaceError("No race uses that code. Check it and try again.")
    if player_for(race["id"], user_id) is not None:
        return race["code"]
    problem = join_problem(race)
    if problem:
        raise RaceError(problem)
    db = get_db()
    _add_human(db, race["id"], user_id)
    db.commit()
    return race["code"]


def start_race(race, user_id):
    if race["host_id"] != user_id:
        raise RaceError("Only the host can start the race.")
    if race["status"] != "waiting":
        raise RaceError("This race has already started.")
    config = current_app.config
    starts_at = now() + config["RACE_COUNTDOWN_SECONDS"]
    db = get_db()
    db.execute(
        "UPDATE races SET status = 'running', starts_at = ?, ends_at = ? WHERE id = ? AND status = 'waiting'",
        (starts_at, starts_at + config["RACE_TIME_LIMIT_SECONDS"], race["id"]),
    )
    db.commit()
    return _reload(race["id"])


def leave_race(race, user_id):
    if race["status"] != "waiting":
        return
    db = get_db()
    db.execute("DELETE FROM race_players WHERE race_id = ? AND user_id = ?", (race["id"], user_id))
    humans = db.execute(
        "SELECT user_id FROM race_players WHERE race_id = ? AND user_id IS NOT NULL ORDER BY joined_at, id",
        (race["id"],),
    ).fetchall()
    if not humans:
        db.execute("DELETE FROM races WHERE id = ?", (race["id"],))
    elif race["host_id"] == user_id:
        db.execute("UPDATE races SET host_id = ? WHERE id = ?", (humans[0]["user_id"], race["id"]))
    db.commit()


def refresh(race):
    if race["status"] != "running":
        return race
    current = now()
    if current < race["starts_at"]:
        return race
    db = get_db()
    row = db.execute(
        "SELECT SUM(CASE WHEN finished_at IS NULL THEN 1 ELSE 0 END) AS pending, "
        "MAX(finished_at) AS last_finish FROM race_players WHERE race_id = ? AND user_id IS NOT NULL",
        (race["id"],),
    ).fetchone()
    pending = row["pending"] or 0
    if pending and current < race["ends_at"]:
        return race
    finished_at = row["last_finish"] if not pending and row["last_finish"] else min(current, race["ends_at"])
    db.execute(
        "UPDATE races SET status = 'finished', finished_at = ? WHERE id = ? AND status = 'running'",
        (finished_at, race["id"]),
    )
    db.commit()
    return _reload(race["id"])


def common_prefix(target, typed):
    count = 0
    for expected, actual in zip(target, typed):
        if expected != actual:
            break
        count += 1
    return count


def record_progress(race, user_id, typed, mistakes):
    race = refresh(race)
    player = player_for(race["id"], user_id)
    if player is None:
        raise RaceError("You are not in this race.")
    current = now()
    if race["status"] != "running" or current < race["starts_at"] or player["finished_at"] is not None:
        return race

    target = race["target_text"]
    typed = normalize_typed(typed)[: len(target)]
    progress = common_prefix(target, typed)
    elapsed = max(current - race["starts_at"], 0.5)
    if words_per_minute(progress, elapsed) > current_app.config["MAX_PLAUSIBLE_WPM"]:
        raise RaceError("That progress looks unrealistic and was not counted.")

    mistakes = max(player["mistakes"], min(max(int(mistakes), 0), MAX_MISTAKES))
    finished_at = wpm = accuracy = None
    if progress == len(target):
        finished_at = current
        wpm = words_per_minute(len(target), elapsed)
        accuracy = accuracy_percent(len(target), len(target) + mistakes)

    db = get_db()
    db.execute(
        "UPDATE race_players SET typed_chars = ?, progress = ?, mistakes = ?, updated_at = ?, "
        "finished_at = ?, wpm = ?, accuracy = ? WHERE id = ?",
        (len(typed), progress, mistakes, current, finished_at, wpm, accuracy, player["id"]),
    )
    db.commit()
    return refresh(_reload(race["id"]))


def _bot_entry(player, race, clock, length):
    progress, finish_time, wpm = 0, None, 0.0
    if race["starts_at"] is not None and clock is not None:
        chars_per_second = player["bot_wpm"] * 5 / 60
        elapsed = clock - race["starts_at"] - BOT_REACTION_SECONDS
        progress = int(max(0, min(length, elapsed * chars_per_second)))
        finish = race["starts_at"] + BOT_REACTION_SECONDS + length / chars_per_second
        if finish <= clock:
            finish_time = finish
        if progress:
            wpm = player["bot_wpm"]
    return progress, finish_time, wpm, player["bot_accuracy"] if progress else None


def _human_entry(player, race):
    progress = player["progress"]
    if player["finished_at"] is not None:
        return progress, player["finished_at"], player["wpm"], player["accuracy"]
    wpm, accuracy = 0.0, None
    if progress and player["updated_at"] and race["starts_at"]:
        wpm = words_per_minute(progress, max(player["updated_at"] - race["starts_at"], 0.5))
        accuracy = accuracy_percent(progress, progress + player["mistakes"])
    return progress, None, wpm, accuracy


def build_state(race, user_id):
    race = refresh(race)
    current = now()
    target = race["target_text"]
    length = len(target)

    status = race["status"]
    if status == "running" and current < race["starts_at"]:
        status = "countdown"

    clock = None
    if race["starts_at"] is not None:
        clock = min(current, race["finished_at"] or race["ends_at"])

    entries = []
    for player in players(race["id"]):
        is_bot = player["user_id"] is None
        if is_bot:
            progress, finish_time, wpm, accuracy = _bot_entry(player, race, clock, length)
            label = AI_PROFILES.get(race["difficulty"] or "", {}).get("label", "AI")
            name = f"{player['bot_name']} ({label})"
        else:
            progress, finish_time, wpm, accuracy = _human_entry(player, race)
            name = player["full_name"] or "Player"
        entries.append(
            {
                "id": player["id"],
                "name": name,
                "is_bot": is_bot,
                "is_me": player["user_id"] == user_id,
                "is_host": player["user_id"] is not None and player["user_id"] == race["host_id"],
                "progress": progress,
                "percent": round(progress / length * 100, 1) if length else 0,
                "wpm": round(wpm or 0, 1),
                "accuracy": accuracy,
                "finished": finish_time is not None,
                "seconds": round(finish_time - race["starts_at"], 1) if finish_time else None,
                "finish_time": finish_time,
                "place": None,
            }
        )

    for place, entry in enumerate(sorted((e for e in entries if e["finished"]), key=lambda e: e["finish_time"]), 1):
        entry["place"] = place
    for entry in entries:
        entry.pop("finish_time")

    me = next((entry for entry in entries if entry["is_me"]), None)
    show_text = status != "waiting"
    return {
        "code": race["code"],
        "kind": race["kind"],
        "difficulty": race["difficulty"],
        "level": race["level"],
        "status": status,
        "server_time": current,
        "starts_at": race["starts_at"],
        "ends_at": race["ends_at"],
        "countdown": round(race["starts_at"] - current, 2) if status == "countdown" else 0,
        "elapsed": round(clock - race["starts_at"], 2) if clock is not None and clock > race["starts_at"] else 0,
        "time_left": round(race["ends_at"] - current, 1) if status in ("countdown", "running") else 0,
        "target": target if show_text else None,
        "target_length": length,
        "is_host": race["host_id"] == user_id,
        "max_players": current_app.config["RACE_MAX_PLAYERS"],
        "me": me,
        "players": entries,
        "next_code": race["next_code"],
    }


def rematch(race, user_id):
    race = refresh(race)
    if player_for(race["id"], user_id) is None:
        raise RaceError("You are not in this race.")
    if race["status"] != "finished":
        raise RaceError("You can start a rematch when the race is over.")
    if race["kind"] == "ai":
        return create_race(user_id, "ai", race["level"], race["difficulty"])
    if race["next_code"]:
        try:
            return join_race(race["next_code"], user_id)
        except RaceError:
            pass
    code = create_race(user_id, "room", race["level"])
    db = get_db()
    db.execute("UPDATE races SET next_code = ? WHERE id = ?", (code, race["id"]))
    db.commit()
    return code


def recent_races(user_id, limit=8):
    rows = get_db().execute(
        "SELECT r.* FROM races r JOIN race_players p ON p.race_id = r.id "
        "WHERE p.user_id = ? ORDER BY r.id DESC LIMIT ?",
        (user_id, limit),
    ).fetchall()
    summaries = []
    for race in rows:
        state = build_state(race, user_id)
        me = state["me"] or {}
        summaries.append(
            {
                "code": race["code"],
                "kind": race["kind"],
                "difficulty": race["difficulty"],
                "level": race["level"],
                "status": state["status"],
                "created_at": race["created_at"],
                "players": len(state["players"]),
                "place": me.get("place"),
                "wpm": me.get("wpm") if me.get("finished") else None,
                "accuracy": me.get("accuracy") if me.get("finished") else None,
            }
        )
    return summaries
