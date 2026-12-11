import unittest
from unittest import mock
from tests.base import AppTestCase
import sqlite3
from config import TestingConfig
from trainer import create_app
from trainer import race_engine as engine


class FakeClock:

    def __init__(self):
        self.value = 1800000000.0

    def __call__(self):
        return self.value

    def advance(self, seconds):
        self.value += seconds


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
    return (host, guest, code)


def _start(host, code, clock):
    response = host.post(f"/api/races/{code}/start", json={})
    if response.status_code != 200 or response.get_json()["status"] != "countdown":
        raise AssertionError(f"race {code} did not start: {response.get_json()}")
    clock.advance(TestingConfig.RACE_COUNTDOWN_SECONDS)


class RaceTests(AppTestCase):
    """Races use a fake clock (unittest.mock.patch) so countdowns and time limits run instantly."""

    def setUp(self):
        super().setUp()
        self.clock = FakeClock()
        patcher = mock.patch.object(engine, "now", self.clock)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_create_room_and_join_with_code(self):
        app = self.app
        clock = self.clock
        host, guest, code = _room(app, clock)
        self.assertEqual(len(code), engine.CODE_LENGTH)
        state = guest.get(f"/api/races/{code}").get_json()
        self.assertEqual(state["status"], "waiting")
        self.assertIsNone(state["target"])
        self.assertEqual([p["name"] for p in state["players"]], ["Alice Tan", "Ben Cruz"])
        self.assertIs(state["players"][0]["is_host"], True)
        self.assertIs(state["is_host"], False)

    def test_room_page_shows_invite_code(self):
        app = self.app
        clock = self.clock
        host, _, code = _room(app, clock)
        page = host.get(f"/race/{code}").get_data(as_text=True)
        self.assertIn(code, page)
        self.assertIn("Start race", page)

    def test_join_with_unknown_or_short_code(self):
        client = self.client
        auth = self.auth
        clock = self.clock
        auth.login()
        response = client.post("/race/join", data={"code": "ZZZZZZ"}, follow_redirects=True)
        self.assertIn(b"No race uses that code", response.data)
        response = client.post("/race/join", data={"code": "AB"}, follow_redirects=True)
        self.assertIn(b"6-character room code", response.data)

    def test_only_host_can_start(self):
        app = self.app
        clock = self.clock
        host, guest, code = _room(app, clock)
        response = guest.post(f"/api/races/{code}/start", json={})
        self.assertEqual(response.status_code, 403)
        self.assertIn("Only the host", response.get_json()["error"])
        self.assertEqual(
            host.post(f"/api/races/{code}/start", json={}).get_json()["status"], "countdown"
        )

    def test_text_is_revealed_when_countdown_starts(self):
        app = self.app
        clock = self.clock
        query = self.query
        host, guest, code = _room(app, clock)
        host.post(f"/api/races/{code}/start", json={})
        state = guest.get(f"/api/races/{code}").get_json()
        self.assertEqual(state["target"], _target(query, code))
        self.assertEqual(state["countdown"], TestingConfig.RACE_COUNTDOWN_SECONDS)

    def test_progress_is_ignored_during_countdown(self):
        app = self.app
        clock = self.clock
        query = self.query
        host, _, code = _room(app, clock)
        host.post(f"/api/races/{code}/start", json={})
        state = host.put(
            f"/api/races/{code}/players/me", json={"typed": _target(query, code)[:5]}
        ).get_json()
        self.assertEqual(state["me"]["progress"], 0)

    def test_full_race_with_places(self):
        app = self.app
        clock = self.clock
        query = self.query
        host, guest, code = _room(app, clock)
        target = _target(query, code)
        _start(host, code, clock)
        clock.advance(30)
        state = host.put(
            f"/api/races/{code}/players/me", json={"typed": target, "mistakes": 2}
        ).get_json()
        self.assertIs(state["me"]["finished"], True)
        self.assertEqual(state["me"]["place"], 1)
        self.assertEqual(state["me"]["wpm"], round(len(target) / 5 / 0.5, 1))
        self.assertEqual(state["me"]["accuracy"], round(len(target) / (len(target) + 2) * 100, 1))
        self.assertEqual(state["status"], "running")
        clock.advance(10)
        state = guest.put(
            f"/api/races/{code}/players/me", json={"typed": target, "mistakes": 0}
        ).get_json()
        self.assertEqual(state["status"], "finished")
        self.assertEqual(state["me"]["place"], 2)
        self.assertEqual(state["me"]["accuracy"], 100.0)

    def test_progress_counts_only_the_correct_prefix(self):
        app = self.app
        clock = self.clock
        query = self.query
        host, _, code = _room(app, clock)
        target = _target(query, code)
        _start(host, code, clock)
        clock.advance(20)
        typed = target[:10] + ("#" if target[10] != "#" else "@") + target[11:20]
        state = host.put(
            f"/api/races/{code}/players/me", json={"typed": typed, "mistakes": 1}
        ).get_json()
        self.assertEqual(state["me"]["progress"], 10)
        self.assertIs(state["me"]["finished"], False)

    def test_unrealistic_progress_is_rejected(self):
        app = self.app
        clock = self.clock
        query = self.query
        host, _, code = _room(app, clock)
        target = _target(query, code)
        _start(host, code, clock)
        clock.advance(1)
        response = host.put(f"/api/races/{code}/players/me", json={"typed": target})
        self.assertEqual(response.status_code, 400)
        body = response.get_json()
        self.assertIn("unrealistic", body["error"])
        self.assertEqual(body["state"]["me"]["progress"], 0)

    def test_time_limit_ends_the_race(self):
        app = self.app
        clock = self.clock
        host, _, code = _room(app, clock)
        _start(host, code, clock)
        clock.advance(TestingConfig.RACE_TIME_LIMIT_SECONDS + 1)
        state = host.get(f"/api/races/{code}").get_json()
        self.assertEqual(state["status"], "finished")
        self.assertIs(state["me"]["finished"], False)
        self.assertIsNone(state["me"]["place"])

    def test_ai_race_for_each_difficulty(self):
        client = self.client
        auth = self.auth
        clock = self.clock
        query = self.query
        for difficulty in ["easy", "normal", "hard"]:
            with self.subTest(difficulty=difficulty):
                auth.login()
                code = _code(
                    client.post("/race/ai", data={"level": "beginner", "difficulty": difficulty})
                )
                state = client.get(f"/api/races/{code}").get_json()
                bot = next((p for p in state["players"] if p["is_bot"]))
                low, high = engine.AI_PROFILES[difficulty]["wpm"]
                bot_wpm = query("SELECT bot_wpm FROM race_players WHERE bot_name IS NOT NULL ORDER BY id DESC")[0][
                    "bot_wpm"
                ]
                self.assertTrue(low <= bot_wpm <= high)
                self.assertIn(engine.AI_PROFILES[difficulty]["label"], bot["name"])
                self.assertEqual(state["kind"], "ai")
                _start(client, code, clock)
                clock.advance(10)
                bot = next(
                    (
                        p
                        for p in client.get(f"/api/races/{code}").get_json()["players"]
                        if p["is_bot"]
                    )
                )
                expected = int((10 - engine.BOT_REACTION_SECONDS) * bot_wpm * 5 / 60)
                self.assertEqual(bot["progress"], min(expected, state["target_length"]))

    def test_ai_bot_finishes_and_takes_a_place(self):
        client = self.client
        auth = self.auth
        clock = self.clock
        query = self.query
        auth.login()
        code = _code(client.post("/race/ai", data={"level": "beginner", "difficulty": "hard"}))
        _start(client, code, clock)
        clock.advance(60)
        state = client.get(f"/api/races/{code}").get_json()
        bot = next((p for p in state["players"] if p["is_bot"]))
        self.assertIs(bot["finished"], True)
        self.assertEqual(bot["place"], 1)
        target = _target(query, code)
        state = client.put(f"/api/races/{code}/players/me", json={"typed": target}).get_json()
        self.assertEqual(state["status"], "finished")
        self.assertEqual(state["me"]["place"], 2)

    def test_ai_race_rejects_bad_difficulty(self):
        client = self.client
        auth = self.auth
        auth.login()
        response = client.post(
            "/race/ai", data={"level": "beginner", "difficulty": "insane"}, follow_redirects=True
        )
        self.assertIn(b"Choose a level and an AI difficulty", response.data)

    def test_cannot_join_ai_race_or_started_room(self):
        app = self.app
        clock = self.clock
        alice = _login(app, "alice")
        ben = _login(app, "ben")
        ai_code = _code(alice.post("/race/ai", data={"level": "beginner", "difficulty": "easy"}))
        response = ben.post("/race/join", data={"code": ai_code}, follow_redirects=True)
        self.assertIn(b"private race against the AI", response.data)
        room_code = _code(alice.post("/race/create", data={"level": "beginner"}))
        alice.post(f"/api/races/{room_code}/start", json={})
        response = ben.post("/race/join", data={"code": room_code}, follow_redirects=True)
        self.assertIn(b"already started", response.data)

    def test_room_is_limited_to_max_players(self):
        app = self.app
        clock = self.clock
        host = _login(app, "teacher", "teacher123")
        code = _code(host.post("/race/create", data={"level": "beginner"}))
        for name in ("alice", "ben", "carla", "dan"):
            _login(app, name).post("/race/join", data={"code": code})
        app.config["RACE_MAX_PLAYERS"] = 5
        extra_client = app.test_client()
        extra_client.post(
            "/auth/register",
            data={
                "full_name": "Eve Santos",
                "username": "eve",
                "password": "secret123",
                "confirm": "secret123",
                "role": "student",
                "class_code": "CS101",
            },
        )
        response = extra_client.post("/race/join", data={"code": code}, follow_redirects=True)
        self.assertIn(b"That room is full", response.data)

    def test_rematch_puts_players_in_the_same_new_room(self):
        app = self.app
        clock = self.clock
        query = self.query
        host, guest, code = _room(app, clock)
        target = _target(query, code)
        _start(host, code, clock)
        clock.advance(30)
        host.put(f"/api/races/{code}/players/me", json={"typed": target})
        guest.put(f"/api/races/{code}/players/me", json={"typed": target})
        new_code = _code(host.post(f"/race/{code}/rematch"))
        self.assertNotEqual(new_code, code)
        self.assertEqual(host.get(f"/api/races/{code}").get_json()["next_code"], new_code)
        self.assertEqual(_code(guest.post(f"/race/{code}/rematch")), new_code)
        self.assertEqual(len(host.get(f"/api/races/{new_code}").get_json()["players"]), 2)

    def test_leaving_hands_host_to_next_player_and_empty_rooms_close(self):
        app = self.app
        clock = self.clock
        query = self.query
        host, guest, code = _room(app, clock)
        host.post(f"/race/{code}/leave")
        state = guest.get(f"/api/races/{code}").get_json()
        self.assertIs(state["is_host"], True)
        self.assertEqual(len(state["players"]), 1)
        guest.post(f"/race/{code}/leave")
        self.assertEqual(query("SELECT * FROM races WHERE code = ?", (code,)), [])

    def test_non_players_see_a_join_page_but_not_the_state(self):
        app = self.app
        clock = self.clock
        host = _login(app, "alice")
        code = _code(host.post("/race/create", data={"level": "beginner"}))
        outsider = _login(app, "carla")
        self.assertEqual(outsider.get(f"/api/races/{code}").status_code, 403)
        page = outsider.get(f"/race/{code.lower()}", follow_redirects=True).get_data(as_text=True)
        self.assertIn("Join race", page)

    def test_race_pages_require_login(self):
        client = self.client
        self.assertIn("/auth/login", client.get("/race/").headers["Location"])

    def test_lobby_lists_recent_races(self):
        client = self.client
        auth = self.auth
        clock = self.clock
        auth.login()
        code = _code(client.post("/race/ai", data={"level": "advanced", "difficulty": "normal"}))
        page = client.get("/race/").get_data(as_text=True)
        self.assertIn("Race against AI", page)
        self.assertIn(code, page)

    def test_existing_database_gets_race_tables(self):
        tmp_path = self.tmp_path
        path = tmp_path / "old.sqlite"
        create_app(TestingConfig, {"DATABASE": str(path)})
        with sqlite3.connect(path) as db:
            db.execute("DROP TABLE race_players")
            db.execute("DROP TABLE races")
        create_app(TestingConfig, {"DATABASE": str(path)})
        with sqlite3.connect(path) as db:
            names = {
                row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
            }
        self.assertLessEqual({"races", "race_players"}, names)

    def test_removing_a_student_removes_their_race_entries(self):
        app = self.app
        clock = self.clock
        query = self.query
        _room(app, clock)
        ben_id = query("SELECT id FROM users WHERE username = 'ben'")[0]["id"]
        teacher = _login(app, "teacher", "teacher123")
        teacher.post(f"/instructor/students/{ben_id}/remove")
        self.assertEqual(query("SELECT * FROM race_players WHERE user_id = ?", (ben_id,)), [])


if __name__ == "__main__":
    unittest.main()
