"""Load realistic sample data: python -m scripts.seed

Creates 20 instructors and 60 students (made-up names, hashed passwords), runs
the pipeline on data/raw/ to add practice texts, then adds typing results,
character errors and finished races. Run it again with --reset to start over.
"""

import argparse
import random
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone

from werkzeug.security import generate_password_hash

INSTRUCTOR_PASSWORD = "teacher123"
STUDENT_PASSWORD = "student123"

INSTRUCTORS = [
    ("teacher", "Ms. Rivera", "CS101"),
    ("mr_santos", "Mr. Santos", "CS102"),
    ("ms_delacruz", "Ms. Dela Cruz", "CS103"),
    ("mr_reyes", "Mr. Reyes", "CS104"),
    ("ms_garcia", "Ms. Garcia", "IT201"),
    ("mr_mendoza", "Mr. Mendoza", "IT202"),
    ("ms_torres", "Ms. Torres", "IT203"),
    ("mr_flores", "Mr. Flores", "IT204"),
    ("ms_ramos", "Ms. Ramos", "IS301"),
    ("mr_aquino", "Mr. Aquino", "IS302"),
    ("ms_castillo", "Ms. Castillo", "IS303"),
    ("mr_villanueva", "Mr. Villanueva", "IS304"),
    ("ms_bautista", "Ms. Bautista", "EDU11"),
    ("mr_navarro", "Mr. Navarro", "EDU12"),
    ("ms_salazar", "Ms. Salazar", "ENG21"),
    ("mr_domingo", "Mr. Domingo", "ENG22"),
    ("ms_pascual", "Ms. Pascual", "BA101"),
    ("mr_soriano", "Mr. Soriano", "BA102"),
    ("ms_manalo", "Ms. Manalo", "HM201"),
    ("mr_ocampo", "Mr. Ocampo", "HM202"),
]

FIRST_NAMES = [
    "Alice",
    "Ben",
    "Carla",
    "Dan",
    "Ella",
    "Franco",
    "Gia",
    "Hector",
    "Ivy",
    "Jomar",
    "Kaye",
    "Leo",
    "Mika",
    "Noel",
    "Olive",
    "Paolo",
    "Queenie",
    "Rafael",
    "Sofia",
    "Tristan",
    "Uma",
    "Vince",
    "Wendy",
    "Xavier",
    "Yna",
    "Zed",
    "Aira",
    "Bryan",
    "Cathy",
    "Dario",
]
LAST_NAMES = [
    "Tan",
    "Cruz",
    "Lim",
    "Reyes",
    "Santos",
    "Mercado",
    "Gomez",
    "Lopez",
    "Ramos",
    "Diaz",
    "Ortiz",
    "Rivera",
    "Morales",
    "Castro",
    "Navarro",
    "Perez",
    "Valdez",
    "Fernandez",
    "Herrera",
    "Medina",
]
FIXED_STUDENTS = [("alice", "Alice Tan"), ("ben", "Ben Cruz"), ("carla", "Carla Lim"), ("dan", "Dan Reyes")]
STUDENT_COUNT = 60
MAIN_CLASS_SIZE = 12
SESSIONS_PER_STUDENT = (7, 12)
RACES_PER_KIND = 12

NEIGHBOR_KEYS = {
    "e": "wr",
    "t": "ry",
    "a": "sq",
    "o": "ip",
    "i": "uo",
    "n": "bm",
    "s": "ad",
    "r": "et",
    "l": "k;",
    "c": "xv",
    "d": "sf",
    "h": "gj",
    "u": "yi",
    "m": "n,",
    "p": "o[",
    "g": "fh",
    "y": "tu",
    ",": "m.",
    ".": ",/",
    ";": "l'",
    " ": "nbv",
}


def _student_names(rng):
    names = list(FIXED_STUDENTS)
    used = {username for username, _ in names}
    combos = [(first, last) for first in FIRST_NAMES for last in LAST_NAMES]
    rng.shuffle(combos)
    for first, last in combos:
        if len(names) >= STUDENT_COUNT:
            break
        if first in {"Alice", "Ben", "Carla", "Dan"} and last in {"Tan", "Cruz", "Lim", "Reyes"}:
            continue
        username = f"{first}_{last}".lower()
        if username in used:
            continue
        used.add(username)
        names.append((username, f"{first} {last}"))
    return names


def _insert_users(db, rng):
    instructor_hash = generate_password_hash(INSTRUCTOR_PASSWORD)
    student_hash = generate_password_hash(STUDENT_PASSWORD)
    instructor_ids = {}
    for username, full_name, class_code in INSTRUCTORS:
        cursor = db.execute(
            "INSERT INTO users (username, full_name, password_hash, role, class_code) VALUES (?, ?, ?, 'instructor', ?)",
            (username, full_name, instructor_hash, class_code),
        )
        instructor_ids[class_code] = cursor.lastrowid

    class_codes = [code for _, _, code in INSTRUCTORS]
    students = []
    for index, (username, full_name) in enumerate(_student_names(rng)):
        if index < MAIN_CLASS_SIZE:
            class_code = class_codes[0]
        else:
            class_code = class_codes[1 + (index - MAIN_CLASS_SIZE) % (len(class_codes) - 1)]
        cursor = db.execute(
            "INSERT INTO users (username, full_name, password_hash, role, class_code) VALUES (?, ?, ?, 'student', ?)",
            (username, full_name, student_hash, class_code),
        )
        skill = 24 + rng.random() * 40
        students.append({"id": cursor.lastrowid, "class_code": class_code, "skill": skill})
    return instructor_ids, students


def _run_pipeline(db, teacher_id, output_dir):
    from pipeline.run import SAMPLE_CSV, SAMPLE_JSON, run_pipeline
    from pipeline.sources import CsvSource, JsonSource

    reports = [
        run_pipeline(CsvSource(SAMPLE_CSV), db, triggered_by=teacher_id, output_dir=output_dir),
        run_pipeline(JsonSource(SAMPLE_JSON), db, triggered_by=teacher_id, output_dir=output_dir),
    ]
    # Dry runs of the same files show the duplicate check: every row is rejected and nothing is saved.
    for source in (CsvSource(SAMPLE_CSV), JsonSource(SAMPLE_JSON)):
        reports.append(run_pipeline(source, db, triggered_by=teacher_id, dry_run=True, output_dir=output_dir))
    return reports


def _insert_results(db, students, rng, now):
    from trainer.typing_logic import accuracy_percent, words_per_minute

    texts = db.execute("SELECT id, level FROM texts").fetchall()
    weak_pool = list("etaoinsrlcdhumpgy,.;")
    total = 0
    for student in students:
        weak_keys = rng.sample(weak_pool, 4) + [" "]
        sessions = rng.randint(*SESSIONS_PER_STUDENT)
        for attempt in range(sessions):
            text = rng.choice(texts)
            mode = "practice" if attempt % 3 == 2 else "test"
            duration = rng.choice([30, 60, 120]) if mode == "test" else None
            elapsed = float(duration) if duration else round(rng.uniform(35, 90), 1)
            target_wpm = student["skill"] + attempt * 1.2 + rng.uniform(-3, 3)
            target_accuracy = min(99.0, 83 + attempt * 0.9 + rng.uniform(-3, 3))
            correct = max(1, round(target_wpm * 5 * elapsed / 60))
            typed = max(correct, round(correct * 100 / target_accuracy))
            created_at = now - timedelta(days=(sessions - attempt) * 2, hours=rng.randint(0, 9))
            cursor = db.execute(
                "INSERT INTO results (user_id, text_id, mode, level, duration_seconds, elapsed_seconds, "
                "typed_chars, correct_chars, error_count, wpm, raw_wpm, accuracy, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    student["id"],
                    text["id"],
                    mode,
                    text["level"],
                    duration,
                    elapsed,
                    typed,
                    correct,
                    typed - correct,
                    words_per_minute(correct, elapsed),
                    words_per_minute(typed, elapsed),
                    accuracy_percent(correct, typed),
                    created_at.strftime("%Y-%m-%d %H:%M:%S"),
                ),
            )
            mistakes = Counter()
            for expected in rng.choices(weak_keys, weights=[5, 4, 3, 2, 2], k=typed - correct):
                mistakes[
                    (expected, rng.choice(NEIGHBOR_KEYS.get(expected, "abcdefghijklmnopqrstuvwxyz")))
                ] += 1
            db.executemany(
                "INSERT INTO char_errors (result_id, expected_char, typed_char, count) VALUES (?, ?, ?, ?)",
                [(cursor.lastrowid, e, a, c) for (e, a), c in mistakes.items()],
            )
            total += 1
    return total


def _insert_races(db, students, rng, now):
    from trainer.race_engine import AI_PROFILES, BOT_REACTION_SECONDS, _new_code
    from trainer.typing_logic import accuracy_percent, collapse_whitespace, words_per_minute

    texts = db.execute("SELECT id, level, content FROM texts").fetchall()
    by_class = {}
    for student in students:
        by_class.setdefault(student["class_code"], []).append(student)
    room_classes = [code for code, members in by_class.items() if len(members) >= 2]

    def add_race(kind, host, racers, difficulty, days_ago):
        text = rng.choice(texts)
        target = collapse_whitespace(text["content"])
        length = len(target)
        starts_at = (now - timedelta(days=days_ago, hours=rng.randint(1, 8))).timestamp()
        created_at = datetime.fromtimestamp(starts_at - 60, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        finishes = []
        player_rows = []
        for racer in racers:
            wpm = max(18.0, racer["skill"] + rng.uniform(-4, 6))
            seconds = length / (wpm * 5 / 60)
            mistakes = rng.randint(0, 9)
            finish = starts_at + seconds
            finishes.append(finish)
            player_rows.append(
                (
                    racer["id"],
                    None,
                    None,
                    None,
                    length,
                    length,
                    mistakes,
                    finish,
                    finish,
                    words_per_minute(length, seconds),
                    accuracy_percent(length, length + mistakes),
                    starts_at - 30,
                )
            )
        finished_at = max(finishes)
        if kind == "ai":
            profile = AI_PROFILES[difficulty]
            bot_wpm = round(rng.uniform(*profile["wpm"]), 1)
            bot_accuracy = round(rng.uniform(*profile["accuracy"]), 1)
            bot_finish = starts_at + BOT_REACTION_SECONDS + length / (bot_wpm * 5 / 60)
            done = bot_finish <= finished_at
            progress = (
                length if done else int((finished_at - starts_at - BOT_REACTION_SECONDS) * bot_wpm * 5 / 60)
            )
            player_rows.append(
                (
                    None,
                    profile["name"],
                    bot_wpm,
                    bot_accuracy,
                    max(progress, 0),
                    max(progress, 0),
                    0,
                    None,
                    None,
                    None,
                    None,
                    starts_at - 29,
                )
            )
        cursor = db.execute(
            "INSERT INTO races (code, host_id, kind, difficulty, level, text_id, target_text, status, created_ts, "
            "starts_at, ends_at, finished_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, 'finished', ?, ?, ?, ?, ?)",
            (
                _new_code(db),
                host["id"],
                kind,
                difficulty,
                text["level"],
                text["id"],
                target,
                starts_at - 60,
                starts_at,
                starts_at + 180,
                finished_at,
                created_at,
            ),
        )
        db.executemany(
            "INSERT INTO race_players (race_id, user_id, bot_name, bot_wpm, bot_accuracy, typed_chars, progress, "
            "mistakes, updated_at, finished_at, wpm, accuracy, joined_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(cursor.lastrowid, *row) for row in player_rows],
        )

    for number in range(RACES_PER_KIND):
        student = rng.choice(students)
        add_race("ai", student, [student], rng.choice(list(AI_PROFILES)), days_ago=number + 1)
    for number in range(RACES_PER_KIND):
        members = by_class[rng.choice(room_classes)]
        racers = rng.sample(members, min(len(members), rng.randint(2, 4)))
        add_race("room", racers[0], racers, None, days_ago=number + 1)
    return RACES_PER_KIND * 2


def seed_database(db, output_dir=None, seed=2026):
    """Fill an empty database with sample data and return the row counts."""
    rng = random.Random(seed)
    now = datetime.now(timezone.utc)
    instructor_ids, students = _insert_users(db, rng)
    db.commit()
    _run_pipeline(db, instructor_ids["CS101"], output_dir)
    _insert_results(db, students, rng, now)
    _insert_races(db, students, rng, now)
    db.commit()
    return table_counts(db)


def table_counts(db):
    counts = {}
    for role in ("instructor", "student"):
        counts[f"users ({role}s)"] = db.execute(
            "SELECT COUNT(*) FROM users WHERE role = ?", (role,)
        ).fetchone()[0]
    for table in (
        "texts",
        "results",
        "char_errors",
        "races",
        "race_players",
        "pipeline_runs",
        "pipeline_stages",
        "pipeline_rejects",
    ):
        counts[table] = db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    return counts


def main(argv=None):
    parser = argparse.ArgumentParser(description="Load TypeTrack sample data.")
    parser.add_argument(
        "--reset", action="store_true", help="Delete everything first, then load the sample data."
    )
    parser.add_argument("--yes", action="store_true", help="Do not ask before replacing existing data.")
    args = parser.parse_args(argv)

    from trainer import create_app
    from trainer.db import get_db, init_db

    app = create_app(overrides={"SEED_SAMPLE_DATA": False})
    with app.app_context():
        db = get_db()
        existing = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if existing and not args.yes:
            try:
                answer = input(
                    f"The database already has {existing} users. Delete everything and reseed? [y/N] "
                )
            except EOFError:
                answer = ""
            if answer.strip().lower() not in ("y", "yes"):
                print("Nothing was changed.")
                return 1
        if existing or args.reset:
            init_db()
        counts = seed_database(db, output_dir=app.config.get("PIPELINE_OUTPUT_DIR"))

    print("Sample data loaded:")
    for name, count in counts.items():
        print(f"  {name:<22}{count:>6}")
    print(
        f"Test logins: teacher / {INSTRUCTOR_PASSWORD} (instructor, CS101), alice / {STUDENT_PASSWORD} (student, CS101)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
