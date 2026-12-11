"""The REST API under /api, called through the Flask test client."""

import unittest
from unittest import mock

import services
from services.errors import ServiceUnavailableError, WordNotFoundError
from tests.base import AppTestCase

CONTENT = "Typing through the API is a handy way to add new practice texts."


class ApiTestCase(AppTestCase):
    def setUp(self):
        super().setUp()
        services.reset_services()
        self.addCleanup(services.reset_services)

    def api_login(self, username="alice", password="student123", client=None):
        client = client or self.client
        response = client.post("/api/session", json={"username": username, "password": password})
        self.assertEqual(response.status_code, 200)
        return client

    def teacher(self):
        return self.api_login("teacher", "teacher123")

    def assertError(self, response, status, text=None):
        self.assertEqual(response.status_code, status)
        body = response.get_json()
        self.assertEqual(list(body), ["error"])
        if text:
            self.assertIn(text, body["error"])


class SessionApiTests(ApiTestCase):
    def test_login_me_logout(self):
        response = self.client.post("/api/session", json={"username": "alice", "password": "student123"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["user"]["username"], "alice")
        self.assertNotIn("password_hash", response.get_json()["user"])
        self.assertEqual(self.client.get("/api/me").get_json()["user"]["role"], "student")
        self.assertEqual(self.client.delete("/api/session").status_code, 204)
        self.assertError(self.client.get("/api/me"), 401)

    def test_bad_login(self):
        self.assertError(self.client.post("/api/session", json={"username": "alice", "password": "nope"}), 401)
        self.assertError(self.client.post("/api/session", json={"username": "", "password": ""}), 400)
        self.assertError(self.client.post("/api/session", json=["alice"]), 400)

    def test_login_is_throttled(self):
        for _ in range(self.app.config["LOGIN_MAX_ATTEMPTS"]):
            self.client.post("/api/session", json={"username": "alice", "password": "wrong"})
        self.assertError(
            self.client.post("/api/session", json={"username": "alice", "password": "student123"}), 429
        )

    def test_post_needs_a_json_body(self):
        self.assertError(self.client.post("/api/session", data="username=alice"), 415)
        self.assertError(
            self.client.post("/api/session", data="{bad json", content_type="application/json"), 400
        )

    def test_unknown_endpoint_and_method(self):
        self.assertError(self.client.get("/api/nothing-here"), 404)
        self.assertError(self.client.patch("/api/me", json={}), 405)

    def test_server_error_is_json(self):
        self.app.config["PROPAGATE_EXCEPTIONS"] = False
        self.api_login()
        with mock.patch("trainer.api.queries.user_summary", side_effect=RuntimeError("database exploded")):
            with self.assertLogs(self.app.logger, "ERROR"):
                response = self.client.get("/api/stats/summary")
        self.assertError(response, 500)
        self.assertNotIn("exploded", response.get_json()["error"])


class TextApiTests(ApiTestCase):
    def test_list_and_get_texts(self):
        self.api_login()
        body = self.client.get("/api/texts").get_json()
        self.assertEqual(body["count"], len(body["texts"]))
        self.assertGreater(body["count"], 0)
        beginner = self.client.get("/api/texts?level=beginner").get_json()["texts"]
        self.assertTrue(all(text["level"] == "beginner" for text in beginner))
        first = body["texts"][0]
        self.assertEqual(self.client.get(f"/api/texts/{first['id']}").get_json()["title"], first["title"])
        self.assertError(self.client.get("/api/texts/99999"), 404)
        self.assertError(self.client.get("/api/texts?level=expert"), 400)

    def test_texts_need_login(self):
        self.assertError(self.client.get("/api/texts"), 401)

    def test_create_update_delete(self):
        self.teacher()
        response = self.client.post("/api/texts", json={"title": "API Drill", "level": "beginner", "content": CONTENT})
        self.assertEqual(response.status_code, 201)
        created = response.get_json()
        self.assertEqual(created["source"], "instructor")
        self.assertIsNotNone(created["difficulty"])
        text_id = created["id"]

        updated = self.client.put(
            f"/api/texts/{text_id}", json={"title": "API Drill 2", "level": "advanced", "content": CONTENT}
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.get_json()["level"], "advanced")

        self.assertEqual(self.client.delete(f"/api/texts/{text_id}").status_code, 204)
        self.assertError(self.client.get(f"/api/texts/{text_id}"), 404)
        self.assertError(self.client.delete(f"/api/texts/{text_id}"), 404)

    def test_create_validation(self):
        self.teacher()
        cases = [
            ({"title": "AB", "level": "beginner", "content": CONTENT}, "Title"),
            ({"title": "Valid", "level": "expert", "content": CONTENT}, "level"),
            ({"title": "Valid", "level": "beginner", "content": "short"}, "20 characters"),
            ({"title": "Valid", "level": "beginner", "content": CONTENT + " é"}, "keyboard"),
            ({"title": 5, "level": "beginner", "content": CONTENT}, None),
        ]
        for body, text in cases:
            with self.subTest(body=body):
                self.assertError(self.client.post("/api/texts", json=body), 400, text)

    def test_duplicate_title_conflicts(self):
        self.teacher()
        body = {"title": "Same Title", "level": "beginner", "content": CONTENT}
        self.assertEqual(self.client.post("/api/texts", json=body).status_code, 201)
        self.assertError(self.client.post("/api/texts", json=body), 409, "already exists")

    def test_students_cannot_change_texts(self):
        self.api_login()
        text_id = self.query("SELECT id FROM texts LIMIT 1")[0]["id"]
        body = {"title": "Hacked", "level": "beginner", "content": CONTENT}
        self.assertError(self.client.post("/api/texts", json=body), 403)
        self.assertError(self.client.put(f"/api/texts/{text_id}", json=body), 403)
        self.assertError(self.client.delete(f"/api/texts/{text_id}"), 403)

    def test_instructors_cannot_change_each_others_texts(self):
        teacher = self.teacher()
        text_id = teacher.post("/api/texts", json={"title": "Mine", "level": "beginner", "content": CONTENT}).get_json()["id"]
        other = self.app.test_client()
        other.post(
            "/auth/register",
            data={"full_name": "Mr. Lee", "username": "mrlee", "password": "secret123", "confirm": "secret123",
                  "role": "instructor", "class_code": "ENG-7"},
        )
        self.assertError(other.delete(f"/api/texts/{text_id}"), 403)


class ResultAndStatsApiTests(ApiTestCase):
    def test_student_sees_only_their_results(self):
        self.api_login()
        body = self.client.get("/api/results?limit=5").get_json()
        self.assertLessEqual(len(body["results"]), 5)
        self.assertGreater(body["total"], 5)
        alice = self.user_id("alice")
        self.assertTrue(all(result["user_id"] == alice for result in body["results"]))
        result_id = body["results"][0]["id"]
        detail = self.client.get(f"/api/results/{result_id}").get_json()
        self.assertIn("char_errors", detail)
        ben_result = self.query("SELECT id FROM results WHERE user_id = ? LIMIT 1", (self.user_id("ben"),))[0]["id"]
        self.assertError(self.client.get(f"/api/results/{ben_result}"), 403)
        self.assertError(self.client.get("/api/results/999999"), 404)
        self.assertError(self.client.get("/api/results?mode=race"), 400)

    def test_instructor_can_read_a_students_results(self):
        self.teacher()
        ben = self.user_id("ben")
        results = self.client.get(f"/api/results?student_id={ben}").get_json()["results"]
        self.assertTrue(results)
        self.assertTrue(all(result["user_id"] == ben for result in results))

    def test_summary_errors_and_leaderboard(self):
        self.api_login()
        summary = self.client.get("/api/stats/summary").get_json()
        self.assertGreater(summary["tests_taken"], 0)
        errors = self.client.get("/api/stats/errors").get_json()
        self.assertIn("errors", errors)
        board = self.client.get("/api/leaderboard?level=beginner&period=30").get_json()
        self.assertEqual(board["class_code"], "CS101")
        self.assertError(self.client.get("/api/leaderboard?period=365"), 400)
        self.assertError(self.client.get("/api/leaderboard?level=pro"), 400)


class RaceApiTests(ApiTestCase):
    def test_create_join_progress_and_leave(self):
        host = self.api_login("alice")
        guest = self.api_login("ben", client=self.app.test_client())
        response = host.post("/api/races", json={"kind": "room", "level": "beginner"})
        self.assertEqual(response.status_code, 201)
        code = response.get_json()["code"]

        joined = guest.post(f"/api/races/{code}/players", json={})
        self.assertEqual(joined.status_code, 201)
        self.assertEqual(guest.post(f"/api/races/{code}/players", json={}).status_code, 200)
        self.assertError(guest.post("/api/races/ZZZZZZ/players", json={}), 404)

        self.assertError(guest.post(f"/api/races/{code}/start", json={}), 403)
        self.assertError(host.put(f"/api/races/{code}/players/me", json={"typed": "x", "mistakes": "lots"}), 400)
        self.assertEqual(guest.delete(f"/api/races/{code}/players/me").status_code, 204)
        guest.post(f"/api/races/{code}/players", json={})

        started = host.post(f"/api/races/{code}/start", json={})
        self.assertEqual(started.status_code, 200)
        self.assertEqual(started.get_json()["status"], "countdown")
        self.assertError(host.post(f"/api/races/{code}/start", json={}), 409)
        self.assertError(guest.delete(f"/api/races/{code}/players/me"), 409)
        late = self.api_login("carla", client=self.app.test_client())
        self.assertError(late.post(f"/api/races/{code}/players", json={}), 409)
        self.assertError(late.get(f"/api/races/{code}"), 403)

    def test_create_validation(self):
        self.api_login()
        self.assertError(self.client.post("/api/races", json={"kind": "solo", "level": "beginner"}), 400)
        self.assertError(self.client.post("/api/races", json={"kind": "room", "level": "x"}), 400)
        self.assertError(self.client.post("/api/races", json={"kind": "ai", "level": "beginner", "difficulty": "insane"}), 400)
        response = self.client.post("/api/races", json={"kind": "ai", "level": "beginner", "difficulty": "hard"})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["kind"], "ai")


class PipelineApiTests(ApiTestCase):
    def test_run_rows_and_read_the_log(self):
        self.teacher()
        self.assertError(self.client.get("/api/pipeline/runs/latest"), 404)
        rows = [
            {"title": "From the API", "level": "", "content": CONTENT},
            {"title": "", "level": "beginner", "content": CONTENT},
        ]
        response = self.client.post("/api/pipeline/runs", json={"source": "rows", "rows": rows})
        self.assertEqual(response.status_code, 201)
        run = response.get_json()
        self.assertEqual(run["records_in"], 2)
        self.assertEqual(run["records_out"], 1)
        self.assertEqual(len(run["stages"]), 5)
        self.assertEqual(run["rejects"][0]["stage"], "Validate")
        self.assertEqual(self.client.get("/api/pipeline/runs/latest").get_json()["id"], run["id"])
        self.assertEqual(self.client.get(f"/api/pipeline/runs/{run['id']}").get_json()["status"], "done")
        self.assertEqual(len(self.client.get("/api/pipeline/runs").get_json()["runs"]), 1)
        self.assertError(self.client.get("/api/pipeline/runs/999"), 404)

    def test_sample_dry_run(self):
        self.teacher()
        response = self.client.post("/api/pipeline/runs", json={"source": "sample", "dry_run": True})
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.get_json()["dry_run"])
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM texts WHERE source = 'csv'")[0]["n"], 0)

    def test_quotes_source_uses_the_mocked_service(self):
        self.teacher()
        quotes = [{"text": "Every expert was once a beginner who kept on practising every day.", "author": "Ada"}]
        with mock.patch("services.quotes.ZenQuotesService.fetch_quotes", return_value=quotes) as fetch:
            run = self.client.post("/api/pipeline/runs", json={"source": "quotes", "limit": 999}).get_json()
        fetch.assert_called_once_with(50)
        self.assertEqual(run["records_out"], 1)
        saved = self.query("SELECT * FROM texts WHERE source = 'zenquotes'")[0]
        self.assertEqual(saved["attribution"], "Ada")

    def test_quotes_failure_is_logged_as_a_failed_run(self):
        self.teacher()
        with mock.patch(
            "services.quotes.ZenQuotesService.fetch_quotes",
            side_effect=ServiceUnavailableError("The quotes service took too long to answer."),
        ):
            run = self.client.post("/api/pipeline/runs", json={"source": "quotes"}).get_json()
        self.assertEqual(run["status"], "failed")
        self.assertIn("took too long", run["stages"][0]["message"])

    def test_validation_and_roles(self):
        self.teacher()
        self.assertError(self.client.post("/api/pipeline/runs", json={"source": "ftp"}), 400)
        self.assertError(self.client.post("/api/pipeline/runs", json={"source": "rows", "rows": []}), 400)
        self.assertError(self.client.post("/api/pipeline/runs", json={"source": "rows", "rows": [{}] * 201}), 400)
        student = self.api_login(client=self.app.test_client())
        self.assertError(student.post("/api/pipeline/runs", json={"source": "sample"}), 403)
        self.assertEqual(student.get("/api/pipeline/runs").status_code, 200)


class ExternalApiEndpointTests(ApiTestCase):
    def test_dictionary_success(self):
        self.api_login()
        entry = {"word": "keyboard", "phonetic": "", "audio": None, "meanings": []}
        with mock.patch("services.dictionary.DictionaryService.lookup", return_value=entry):
            response = self.client.get("/api/dictionary/keyboard")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["word"], "keyboard")
        self.assertIn("dictionaryapi.dev", response.get_json()["source"])

    def test_dictionary_failures(self):
        self.api_login()
        with mock.patch("services.dictionary.DictionaryService.lookup", side_effect=WordNotFoundError("No definition found.")):
            self.assertError(self.client.get("/api/dictionary/qwzx"), 404, "No definition")
        with mock.patch(
            "services.dictionary.DictionaryService.lookup",
            side_effect=ServiceUnavailableError("The dictionary service is not reachable right now."),
        ):
            self.assertError(self.client.get("/api/dictionary/keyboard"), 503, "not reachable")
        self.assertError(self.client.get("/api/dictionary/abc123"), 400)

    def test_dictionary_needs_login(self):
        self.assertError(self.client.get("/api/dictionary/keyboard"), 401)

    def test_quotes(self):
        self.api_login()
        quotes = [{"text": "Keep going.", "author": "Ada"}]
        with mock.patch("services.quotes.ZenQuotesService.fetch_quotes", return_value=quotes) as fetch:
            response = self.client.get("/api/quotes?limit=3")
        fetch.assert_called_once_with(3)
        self.assertIn("ZenQuotes API", response.get_json()["attribution"])
        with mock.patch("services.quotes.ZenQuotesService.fetch_quotes", side_effect=ServiceUnavailableError("busy")):
            self.assertError(self.client.get("/api/quotes"), 503)


if __name__ == "__main__":
    unittest.main()
