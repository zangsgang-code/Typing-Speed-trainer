import sqlite3

import pytest

from config import TestingConfig
from trainer import create_app
from trainer import race_engine as engine


class FakeClock:
    def __init__(self):
        self.value = 1_800_000_000.0

    def __call__(self):
        return self.value

    def advance(self, seconds):
        self.value += seconds


@pytest.fixture
def clock(monkeypatch):
    fake = FakeClock()
    monkeypatch.setattr(engine, "now", fake)
    return fake


def _login(app, username, password="student123"):
    client = app.test_client()
    client.post("/auth/login", data={"username": username, "password": password})
    return client


def _code(response):
    return response.headers["Location"].rstrip("/").rsplit("/", 1)[-1]


def _target(query, code):
    return query("SELECT target_text FROM races WHERE code = ?", (code,))[0]["target_text"]


def _room(app, clock, level="beginner"):
    host = _login(app, "alice")
    guest = _login(app, "ben")
    code = _code(host.post("/race/create", data={"level": level}))
    guest.post("/race/join", data={"code": code.lower()})
    return host, guest, code


def _start(host, code, clock):
    response = host.post(f"/race/{code}/start")
    assert response.status_code == 200
    assert response.get_json()["status"] == "countdown"
    clock.advance(TestingConfig.RACE_COUNTDOWN_SECONDS)


def test_create_room_and_join_with_code(app, clock):
    host, guest, code = _room(app, clock)
    assert len(code) == engine.CODE_LENGTH
    state = guest.get(f"/race/{code}/state").get_json()
    assert state["status"] == "waiting"
    assert state["target"] is None
    assert [p["name"] for p in state["players"]] == ["Alice Tan", "Ben Cruz"]
    assert state["players"][0]["is_host"] is True
    assert state["is_host"] is False


def test_room_page_shows_invite_code(app, clock):
    host, _, code = _room(app, clock)
    page = host.get(f"/race/{code}").get_data(as_text=True)
    assert code in page
    assert "Start race" in page


def test_join_with_unknown_or_short_code(client, auth, clock):
    auth.login()
    response = client.post("/race/join", data={"code": "ZZZZZZ"}, follow_redirects=True)
    assert b"No race uses that code" in response.data
    response = client.post("/race/join", data={"code": "AB"}, follow_redirects=True)
    assert b"6-character room code" in response.data


def test_only_host_can_start(app, clock):
    host, guest, code = _room(app, clock)
    response = guest.post(f"/race/{code}/start")
    assert response.status_code == 400
    assert "Only the host" in response.get_json()["error"]
    assert host.post(f"/race/{code}/start").get_json()["status"] == "countdown"


def test_text_is_revealed_when_countdown_starts(app, clock, query):
    host, guest, code = _room(app, clock)
    host.post(f"/race/{code}/start")
    state = guest.get(f"/race/{code}/state").get_json()
    assert state["target"] == _target(query, code)
    assert state["countdown"] == TestingConfig.RACE_COUNTDOWN_SECONDS


def test_progress_is_ignored_during_countdown(app, clock, query):
    host, _, code = _room(app, clock)
    host.post(f"/race/{code}/start")
    state = host.post(f"/race/{code}/progress", json={"typed": _target(query, code)[:5]}).get_json()
    assert state["me"]["progress"] == 0


def test_full_race_with_places(app, clock, query):
    host, guest, code = _room(app, clock)
    target = _target(query, code)
    _start(host, code, clock)

    clock.advance(30)
    state = host.post(f"/race/{code}/progress", json={"typed": target, "mistakes": 2}).get_json()
    assert state["me"]["finished"] is True
    assert state["me"]["place"] == 1
    assert state["me"]["wpm"] == round(len(target) / 5 / 0.5, 1)
    assert state["me"]["accuracy"] == round(len(target) / (len(target) + 2) * 100, 1)
    assert state["status"] == "running"

    clock.advance(10)
    state = guest.post(f"/race/{code}/progress", json={"typed": target, "mistakes": 0}).get_json()
    assert state["status"] == "finished"
    assert state["me"]["place"] == 2
    assert state["me"]["accuracy"] == 100.0


def test_progress_counts_only_the_correct_prefix(app, clock, query):
    host, _, code = _room(app, clock)
    target = _target(query, code)
    _start(host, code, clock)
    clock.advance(20)
    typed = target[:10] + ("#" if target[10] != "#" else "@") + target[11:20]
    state = host.post(f"/race/{code}/progress", json={"typed": typed, "mistakes": 1}).get_json()
    assert state["me"]["progress"] == 10
    assert state["me"]["finished"] is False


def test_unrealistic_progress_is_rejected(app, clock, query):
    host, _, code = _room(app, clock)
    target = _target(query, code)
    _start(host, code, clock)
    clock.advance(1)
    state = host.post(f"/race/{code}/progress", json={"typed": target}).get_json()
    assert "unrealistic" in state["error"]
    assert state["me"]["progress"] == 0


def test_time_limit_ends_the_race(app, clock):
    host, _, code = _room(app, clock)
    _start(host, code, clock)
    clock.advance(TestingConfig.RACE_TIME_LIMIT_SECONDS + 1)
    state = host.get(f"/race/{code}/state").get_json()
    assert state["status"] == "finished"
    assert state["me"]["finished"] is False
    assert state["me"]["place"] is None


@pytest.mark.parametrize("difficulty", ["easy", "normal", "hard"])
def test_ai_race_for_each_difficulty(client, auth, clock, query, difficulty):
    auth.login()
    code = _code(client.post("/race/ai", data={"level": "beginner", "difficulty": difficulty}))
    state = client.get(f"/race/{code}/state").get_json()
    bot = next(p for p in state["players"] if p["is_bot"])
    low, high = engine.AI_PROFILES[difficulty]["wpm"]
    bot_wpm = query("SELECT bot_wpm FROM race_players WHERE bot_name IS NOT NULL")[0]["bot_wpm"]
    assert low <= bot_wpm <= high
    assert engine.AI_PROFILES[difficulty]["label"] in bot["name"]
    assert state["kind"] == "ai"

    _start(client, code, clock)
    clock.advance(10)
    bot = next(p for p in client.get(f"/race/{code}/state").get_json()["players"] if p["is_bot"])
    expected = int((10 - engine.BOT_REACTION_SECONDS) * bot_wpm * 5 / 60)
    assert bot["progress"] == min(expected, state["target_length"])


def test_ai_bot_finishes_and_takes_a_place(client, auth, clock, query):
    auth.login()
    code = _code(client.post("/race/ai", data={"level": "beginner", "difficulty": "hard"}))
    _start(client, code, clock)
    clock.advance(60)
    state = client.get(f"/race/{code}/state").get_json()
    bot = next(p for p in state["players"] if p["is_bot"])
    assert bot["finished"] is True
    assert bot["place"] == 1

    target = _target(query, code)
    state = client.post(f"/race/{code}/progress", json={"typed": target}).get_json()
    assert state["status"] == "finished"
    assert state["me"]["place"] == 2


def test_ai_race_rejects_bad_difficulty(client, auth):
    auth.login()
    response = client.post("/race/ai", data={"level": "beginner", "difficulty": "insane"}, follow_redirects=True)
    assert b"Choose a level and an AI difficulty" in response.data


def test_cannot_join_ai_race_or_started_room(app, clock):
    alice = _login(app, "alice")
    ben = _login(app, "ben")
    ai_code = _code(alice.post("/race/ai", data={"level": "beginner", "difficulty": "easy"}))
    response = ben.post("/race/join", data={"code": ai_code}, follow_redirects=True)
    assert b"private race against the AI" in response.data

    room_code = _code(alice.post("/race/create", data={"level": "beginner"}))
    alice.post(f"/race/{room_code}/start")
    response = ben.post("/race/join", data={"code": room_code}, follow_redirects=True)
    assert b"already started" in response.data


def test_room_is_limited_to_max_players(app, clock):
    host = _login(app, "teacher", "teacher123")
    code = _code(host.post("/race/create", data={"level": "beginner"}))
    for name in ("alice", "ben", "carla", "dan"):
        _login(app, name).post("/race/join", data={"code": code})
    app.config["RACE_MAX_PLAYERS"] = 5
    extra_client = app.test_client()
    extra_client.post(
        "/auth/register",
        data={
            "full_name": "Eve Santos", "username": "eve", "password": "secret123",
            "confirm": "secret123", "role": "student", "class_code": "CS101",
        },
    )
    response = extra_client.post("/race/join", data={"code": code}, follow_redirects=True)
    assert b"That room is full" in response.data


def test_rematch_puts_players_in_the_same_new_room(app, clock, query):
    host, guest, code = _room(app, clock)
    target = _target(query, code)
    _start(host, code, clock)
    clock.advance(30)
    host.post(f"/race/{code}/progress", json={"typed": target})
    guest.post(f"/race/{code}/progress", json={"typed": target})

    new_code = _code(host.post(f"/race/{code}/rematch"))
    assert new_code != code
    assert host.get(f"/race/{code}/state").get_json()["next_code"] == new_code
    assert _code(guest.post(f"/race/{code}/rematch")) == new_code
    assert len(host.get(f"/race/{new_code}/state").get_json()["players"]) == 2


def test_leaving_hands_host_to_next_player_and_empty_rooms_close(app, clock, query):
    host, guest, code = _room(app, clock)
    host.post(f"/race/{code}/leave")
    state = guest.get(f"/race/{code}/state").get_json()
    assert state["is_host"] is True
    assert len(state["players"]) == 1
    guest.post(f"/race/{code}/leave")
    assert query("SELECT * FROM races WHERE code = ?", (code,)) == []


def test_non_players_see_a_join_page_but_not_the_state(app, clock):
    host = _login(app, "alice")
    code = _code(host.post("/race/create", data={"level": "beginner"}))
    outsider = _login(app, "carla")
    assert outsider.get(f"/race/{code}/state").status_code == 403
    page = outsider.get(f"/race/{code.lower()}", follow_redirects=True).get_data(as_text=True)
    assert "Join race" in page


def test_race_pages_require_login(client):
    assert "/auth/login" in client.get("/race/").headers["Location"]


def test_lobby_lists_recent_races(client, auth, clock):
    auth.login()
    code = _code(client.post("/race/ai", data={"level": "advanced", "difficulty": "normal"}))
    page = client.get("/race/").get_data(as_text=True)
    assert "Race against AI" in page
    assert code in page


def test_existing_database_gets_race_tables(tmp_path):
    path = tmp_path / "old.sqlite"
    create_app(TestingConfig, {"DATABASE": str(path)})
    with sqlite3.connect(path) as db:
        db.execute("DROP TABLE race_players")
        db.execute("DROP TABLE races")
    create_app(TestingConfig, {"DATABASE": str(path)})
    with sqlite3.connect(path) as db:
        names = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"races", "race_players"} <= names


def test_removing_a_student_removes_their_race_entries(app, clock, query):
    _room(app, clock)
    ben_id = query("SELECT id FROM users WHERE username = 'ben'")[0]["id"]
    teacher = _login(app, "teacher", "teacher123")
    teacher.post(f"/instructor/students/{ben_id}/remove")
    assert query("SELECT * FROM race_players WHERE user_id = ?", (ben_id,)) == []
