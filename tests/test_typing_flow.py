import unittest
from tests.base import AppTestCase
from trainer.main import _build_target


def _target(app, text_ids):
    with app.app_context():
        return _build_target(text_ids)


class TypingFlowTests(AppTestCase):

    def test_practice_session_is_scored_and_saved(self):
        app = self.app
        client = self.client
        auth = self.auth
        query = self.query
        age_attempt = self.age_attempt
        auth.login()
        self.assertEqual(client.get("/practice/1").status_code, 200)
        attempt = age_attempt(60)
        target = _target(app, attempt["text_ids"])
        wrong = "#" if target[0] != "#" else "@"
        typed = wrong + target[1:50]
        response = client.post(
            "/submit", data={"token": attempt["token"], "typed": typed, "elapsed": "30"}
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn("/results/", response.headers["Location"])
        row = query("SELECT * FROM results ORDER BY id DESC LIMIT 1")[0]
        self.assertEqual(row["mode"], "practice")
        self.assertEqual(row["typed_chars"], 50)
        self.assertEqual(row["correct_chars"], 49)
        self.assertEqual(row["elapsed_seconds"], 30)
        self.assertEqual(row["wpm"], round(49 / 5 / 0.5, 1))
        errors = query("SELECT * FROM char_errors WHERE result_id = ?", (row["id"],))
        self.assertEqual(
            [(e["expected_char"], e["typed_char"], e["count"]) for e in errors],
            [(target[0], wrong, 1)],
        )
        page = client.get(response.headers["Location"])
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Error analysis", page.data)

    def test_submit_with_wrong_token_is_rejected(self):
        client = self.client
        auth = self.auth
        auth.login()
        client.get("/practice/1")
        response = client.post(
            "/submit",
            data={"token": "bogus", "typed": "abc", "elapsed": "5"},
            follow_redirects=True,
        )
        self.assertIn(b"expired", response.data)

    def test_timed_test_caps_elapsed_time_at_duration(self):
        app = self.app
        client = self.client
        auth = self.auth
        query = self.query
        age_attempt = self.age_attempt
        auth.login()
        self.assertEqual(client.get("/test/start?level=beginner&duration=30").status_code, 200)
        attempt = age_attempt(100)
        target = _target(app, attempt["text_ids"])
        self.assertGreaterEqual(len(target), 30 * app.config["TEST_CHARS_PER_SECOND"])
        client.post(
            "/submit", data={"token": attempt["token"], "typed": target[:100], "elapsed": "95"}
        )
        row = query("SELECT * FROM results ORDER BY id DESC LIMIT 1")[0]
        self.assertEqual(row["mode"], "test")
        self.assertEqual(row["duration_seconds"], 30)
        self.assertEqual(row["elapsed_seconds"], 30)
        self.assertEqual(row["wpm"], 40.0)
        self.assertEqual(row["accuracy"], 100.0)

    def test_client_cannot_claim_more_time_than_server_measured(self):
        app = self.app
        client = self.client
        auth = self.auth
        query = self.query
        age_attempt = self.age_attempt
        auth.login()
        client.get("/practice/2")
        attempt = age_attempt(20)
        target = _target(app, attempt["text_ids"])
        client.post(
            "/submit", data={"token": attempt["token"], "typed": target[:40], "elapsed": "500"}
        )
        row = query("SELECT * FROM results ORDER BY id DESC LIMIT 1")[0]
        self.assertLessEqual(row["elapsed_seconds"], 22)

    def test_unrealistic_speed_is_not_saved(self):
        app = self.app
        client = self.client
        auth = self.auth
        query = self.query
        age_attempt = self.age_attempt
        auth.login()
        client.get("/practice/1")
        attempt = age_attempt(60)
        target = _target(app, attempt["text_ids"])
        before = query("SELECT COUNT(*) AS n FROM results")[0]["n"]
        response = client.post(
            "/submit",
            data={"token": attempt["token"], "typed": target, "elapsed": "1"},
            follow_redirects=True,
        )
        self.assertIn(b"unrealistic", response.data)
        self.assertEqual(query("SELECT COUNT(*) AS n FROM results")[0]["n"], before)

    def test_invalid_test_settings_redirect_to_setup(self):
        client = self.client
        auth = self.auth
        auth.login()
        response = client.get("/test/start?level=expert&duration=30")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].endswith("/test"))

    def test_practice_page_lists_texts_by_level(self):
        client = self.client
        auth = self.auth
        auth.login()
        response = client.get("/practice?level=advanced")
        self.assertIn(b"Punctuation Drill", response.data)
        self.assertNotIn(b"Home Row Basics", response.data)

    def test_leaderboard_lists_class_students(self):
        client = self.client
        auth = self.auth
        auth.login()
        response = client.get("/leaderboard")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Alice Tan", response.data)
        self.assertIn(b"Ben Cruz", response.data)
        self.assertIn(b"Leaderboard", response.data)

    def test_history_and_dashboard_render(self):
        client = self.client
        auth = self.auth
        auth.login()
        self.assertIn(b"Your progress", client.get("/dashboard").data)
        self.assertIn(b"All sessions", client.get("/history?mode=test").data)

    def test_student_cannot_view_another_students_result(self):
        client = self.client
        auth = self.auth
        query = self.query
        result_id = query(
            "SELECT r.id FROM results r JOIN users u ON u.id = r.user_id WHERE u.username = 'ben' LIMIT 1"
        )[0]["id"]
        auth.login()
        self.assertEqual(client.get(f"/results/{result_id}").status_code, 403)

    def test_student_cannot_open_instructor_pages(self):
        client = self.client
        auth = self.auth
        auth.login()
        self.assertEqual(client.get("/instructor/").status_code, 403)
        self.assertEqual(client.get("/instructor/texts").status_code, 403)

    def test_instructor_sees_class_and_student_detail(self):
        client = self.client
        auth = self.auth
        query = self.query
        student_id = query("SELECT id FROM users WHERE username = 'carla'")[0]["id"]
        auth.login("teacher", "teacher123")
        overview = client.get("/instructor/")
        self.assertIn(b"Carla Lim", overview.data)
        detail = client.get(f"/instructor/students/{student_id}")
        self.assertEqual(detail.status_code, 200)
        self.assertIn(b"Carla Lim", detail.data)

    def test_instructor_can_add_edit_and_delete_text(self):
        client = self.client
        auth = self.auth
        query = self.query
        auth.login("teacher", "teacher123")
        response = client.post(
            "/instructor/texts/new",
            data={
                "title": "New Drill",
                "level": "beginner",
                "content": "a quick drill\ntext for the class",
            },
            follow_redirects=True,
        )
        self.assertIn(b"New Drill", response.data)
        text = query("SELECT * FROM texts WHERE title = 'New Drill'")[0]
        self.assertEqual(text["content"], "a quick drill text for the class")
        client.post(
            f"/instructor/texts/{text['id']}/edit",
            data={"title": "Renamed Drill", "level": "advanced", "content": text["content"]},
        )
        self.assertEqual(
            query("SELECT level FROM texts WHERE id = ?", (text["id"],))[0]["level"], "advanced"
        )
        client.post(f"/instructor/texts/{text['id']}/delete")
        self.assertEqual(query("SELECT * FROM texts WHERE id = ?", (text["id"],)), [])

    def test_text_form_rejects_short_content(self):
        client = self.client
        auth = self.auth
        auth.login("teacher", "teacher123")
        response = client.post(
            "/instructor/texts/new",
            data={"title": "Tiny", "level": "beginner", "content": "too short"},
        )
        self.assertIn(b"at least 20 characters", response.data)

    def test_every_timed_test_length_starts_for_every_level(self):
        app = self.app
        client = self.client
        auth = self.auth
        auth.login()
        for level in app.config["LEVELS"]:
            for duration in app.config["TEST_DURATIONS"]:
                response = client.get(f"/test/start?level={level}&duration={duration}")
                self.assertEqual(response.status_code, 200, (level, duration))

    def test_long_test_repeats_texts_to_fill_the_time(self):
        app = self.app
        client = self.client
        auth = self.auth
        age_attempt = self.age_attempt
        auth.login()
        client.get("/test/start?level=beginner&duration=120")
        attempt = age_attempt(10)
        self.assertGreater(len(attempt["text_ids"]), len(set(attempt["text_ids"])))
        target = _target(app, attempt["text_ids"])
        self.assertGreaterEqual(len(target), 120 * app.config["TEST_CHARS_PER_SECOND"])


if __name__ == "__main__":
    unittest.main()
