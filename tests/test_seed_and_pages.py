"""Sample data, database migration and the Pipeline, Architecture and Compare pages."""

import io
from html import unescape
import os
import sqlite3
import unittest
from contextlib import redirect_stdout
from unittest import mock

from config import TestingConfig
from pipeline.diagram import MERMAID, STAGE_DESCRIPTIONS
from pipeline.run import STAGE_NAMES
from scripts import seed
from tests.base import AppTestCase, make_app
from trainer import create_app
from trainer.db import get_db

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class SeedTests(AppTestCase):
    seed = False

    def seed_now(self):
        with self.app.app_context():
            return seed.seed_database(get_db(), output_dir=str(self.output_dir))

    def test_at_least_20_users_per_role_and_rows_per_table(self):
        counts = self.seed_now()
        self.assertGreaterEqual(counts["users (instructors)"], 20)
        self.assertGreaterEqual(counts["users (students)"], 20)
        for table in ("texts", "results", "char_errors", "races", "race_players", "pipeline_stages", "pipeline_rejects"):
            with self.subTest(table=table):
                self.assertGreaterEqual(counts[table], 20)
        self.assertEqual(counts["pipeline_runs"], 4)

    def test_test_logins_work(self):
        self.seed_now()
        teacher = self.app.test_client()
        response = teacher.post("/auth/login", data={"username": "teacher", "password": seed.INSTRUCTOR_PASSWORD})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.auth.login("alice", seed.STUDENT_PASSWORD).status_code, 302)

    def test_passwords_are_hashed_and_class_codes_unique(self):
        self.seed_now()
        from werkzeug.security import check_password_hash

        users = self.query("SELECT password_hash, role, class_code FROM users")
        self.assertTrue(all(user["password_hash"].startswith(("scrypt:", "pbkdf2:")) for user in users))
        self.assertNotIn(seed.STUDENT_PASSWORD, {user["password_hash"] for user in users})
        student = next(user for user in users if user["role"] == "student")
        self.assertTrue(check_password_hash(student["password_hash"], seed.STUDENT_PASSWORD))
        codes = [user["class_code"] for user in users if user["role"] == "instructor"]
        self.assertEqual(len(codes), len(set(codes)))

    def test_every_student_has_results(self):
        self.seed_now()
        missing = self.query(
            "SELECT COUNT(*) AS n FROM users u WHERE role = 'student' "
            "AND NOT EXISTS (SELECT 1 FROM results r WHERE r.user_id = u.id)"
        )[0]["n"]
        self.assertEqual(missing, 0)

    def test_seed_command_asks_before_replacing_data(self):
        self.seed_now()
        with mock.patch("trainer.create_app", return_value=self.app), mock.patch("builtins.input", return_value="n"):
            with redirect_stdout(io.StringIO()) as output:
                code = seed.main([])
        self.assertEqual(code, 1)
        self.assertIn("Nothing was changed", output.getvalue())

    def test_seed_command_with_yes_reseeds(self):
        with mock.patch("trainer.create_app", return_value=self.app):
            with redirect_stdout(io.StringIO()) as output:
                code = seed.main(["--yes"])
        self.assertEqual(code, 0)
        self.assertIn("Test logins: teacher / teacher123", output.getvalue())
        self.assertGreaterEqual(self.query("SELECT COUNT(*) AS n FROM users")[0]["n"], 40)


class AutoSeedTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        import shutil

        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)

    def count(self, app, table):
        with app.app_context():
            return get_db().execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

    def test_empty_database_is_seeded_on_start(self):
        app = create_app(
            TestingConfig,
            {"DATABASE": os.path.join(self.folder, "auto.sqlite"), "SEED_SAMPLE_DATA": True,
             "PIPELINE_OUTPUT_DIR": os.path.join(self.folder, "out")},
        )
        self.assertGreaterEqual(self.count(app, "users"), 40)

    def test_seeding_can_be_turned_off(self):
        app = create_app(TestingConfig, {"DATABASE": os.path.join(self.folder, "off.sqlite")})
        self.assertEqual(self.count(app, "users"), 0)
        self.assertGreater(self.count(app, "texts"), 0)

    def test_old_database_is_migrated(self):
        path = os.path.join(self.folder, "old.sqlite")
        connection = sqlite3.connect(path)
        connection.executescript(
            "CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, full_name TEXT NOT NULL,"
            " password_hash TEXT NOT NULL, role TEXT NOT NULL, class_code TEXT NOT NULL,"
            " created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);"
            "CREATE TABLE texts (id INTEGER PRIMARY KEY, title TEXT NOT NULL, level TEXT NOT NULL,"
            " content TEXT NOT NULL, created_by INTEGER, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);"
            "INSERT INTO texts (title, level, content) VALUES ('Old', 'beginner', 'kept after the update');"
        )
        connection.close()
        app = create_app(TestingConfig, {"DATABASE": path})
        with app.app_context():
            db = get_db()
            columns = {row[1] for row in db.execute("PRAGMA table_info(texts)")}
            tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            old = db.execute("SELECT * FROM texts WHERE title = 'Old'").fetchone()
        self.assertTrue({"source", "attribution", "difficulty"} <= columns)
        self.assertTrue({"pipeline_runs", "pipeline_stages", "pipeline_rejects", "races"} <= tables)
        self.assertEqual(old["source"], "built-in")


class PipelinePageTests(AppTestCase):
    def test_page_needs_login(self):
        self.assertEqual(self.client.get("/pipeline").status_code, 302)

    def test_page_before_any_run(self):
        self.auth.login()
        page = self.client.get("/pipeline").get_data(as_text=True)
        self.assertIn("has not run yet", page)
        for name in STAGE_NAMES:
            self.assertIn(name, page)
        self.assertNotIn("Run the sample", page)

    def test_instructor_runs_the_sample_and_sees_every_stage(self):
        self.auth.login("teacher", "teacher123")
        response = self.client.post("/pipeline/run", data={"source": "sample"}, follow_redirects=True)
        page = response.get_data(as_text=True)
        self.assertIn("22 passage(s) added, 6 row(s) rejected", page)
        self.assertIn("Rejected rows", page)
        self.assertEqual(page.count('class="stage-result stage-done"'), 5)
        self.assertIn("is not a level", page)

    def test_upload_and_dry_run(self):
        self.auth.login("teacher", "teacher123")
        csv_text = "title,level,content\nUploaded Drill,,Typing a brand new passage from an uploaded file works well.\n"
        data = {"source": "upload", "dry_run": "1", "csv_file": (io.BytesIO(csv_text.encode()), "mine.csv")}
        page = self.client.post("/pipeline/run", data=data, content_type="multipart/form-data", follow_redirects=True)
        self.assertIn("1 passage(s) would be added", page.get_data(as_text=True))
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM texts WHERE title = 'Uploaded Drill'")[0]["n"], 0)

    def test_bad_upload(self):
        self.auth.login("teacher", "teacher123")
        data = {"source": "upload", "csv_file": (io.BytesIO(b"\xff\xfe\x00bad"), "bad.csv")}
        page = self.client.post("/pipeline/run", data=data, content_type="multipart/form-data", follow_redirects=True)
        self.assertIn("must be saved as UTF-8 text", page.get_data(as_text=True))
        data = {"source": "upload", "csv_file": (io.BytesIO(b"a,b"), "notes.txt")}
        page = self.client.post("/pipeline/run", data=data, content_type="multipart/form-data", follow_redirects=True)
        self.assertIn("Only .csv files", page.get_data(as_text=True))
        page = self.client.post("/pipeline/run", data={"source": "upload"}, follow_redirects=True)
        self.assertIn("Choose a CSV file", page.get_data(as_text=True))

    def test_students_cannot_run_it(self):
        self.auth.login()
        self.assertEqual(self.client.post("/pipeline/run", data={"source": "sample"}).status_code, 403)

    def test_sample_csv_download(self):
        self.auth.login("teacher", "teacher123")
        response = self.client.get("/pipeline/sample.csv")
        self.assertEqual(response.mimetype, "text/csv")
        self.assertTrue(response.data.startswith(b"title,level,content"))


class ArchitectureAndComparePageTests(AppTestCase):
    def test_architecture_is_public_and_complete(self):
        page = self.client.get("/architecture").get_data(as_text=True)
        for text in ("Live", "Inactive", "Simulated", "Planned", "Users", "Hosting", "Frontend", "Backend",
                     "Data", "External APIs", "Build and deploy", "Runtime flows", "Not built yet"):
            with self.subTest(text=text):
                self.assertIn(text.lower(), page.lower())
        self.assertIn("prefers-color-scheme: dark", page)
        self.assertIn('name="viewport"', page)
        self.assertIn(MERMAID.splitlines()[0], page)

    def test_docs_copies_match_the_code(self):
        with open(os.path.join(BASE_DIR, "docs", "pipeline.md"), encoding="utf-8") as handle:
            markdown = handle.read()
        self.assertIn(MERMAID, markdown)
        for name, what, source, result in STAGE_DESCRIPTIONS:
            self.assertIn(f"| {name} | {what} | {source} | {result} |", markdown)
        with open(os.path.join(BASE_DIR, "docs", "architecture.html"), encoding="utf-8") as handle:
            html = unescape(handle.read())
        self.assertIn("<!DOCTYPE html>", html)
        self.assertIn(MERMAID.splitlines()[1].strip(), html)

    def test_readme_shows_the_same_pipeline(self):
        with open(os.path.join(BASE_DIR, "README.md"), encoding="utf-8") as handle:
            readme = handle.read()
        self.assertIn(MERMAID, readme)

    def test_compare_page(self):
        page = self.client.get("/compare").get_data(as_text=True)
        for area in ("Code structure", "Readability", "Validation", "Error handling", "Security",
                     "Accessibility", "Responsiveness", "Performance", "Tests", "Documentation"):
            with self.subTest(area=area):
                self.assertIn(area, page)
        self.assertIn("before-phone.png", page)
        self.assertIn("after-desktop.png", page)
        for name in ("before-desktop.png", "before-phone.png", "after-desktop.png", "after-phone.png"):
            self.assertEqual(self.client.get(f"/static/compare/{name}").status_code, 200)


class ResultLookupTests(AppTestCase):
    def test_result_page_offers_dictionary_lookups(self):
        from trainer.typing_logic import mistyped_words

        self.assertEqual(mistyped_words("the quick brown fox", "the quack brpwn fox"), ["quick", "brown"])
        self.assertEqual(mistyped_words("a cat sat", "b cut"), ["cat"])
        self.assertEqual(mistyped_words("same words", "same words"), [])
        self.assertEqual(mistyped_words("hello world", ""), [])

        self.auth.login()
        self.client.get("/practice/1")
        attempt = self.age_attempt(60)
        target = self.query("SELECT content FROM texts WHERE id = ?", (attempt["text_ids"][0],))[0]["content"]
        typed = "".join("x" if char.isalpha() else char for char in target[:40])
        response = self.client.post("/submit", data={"token": attempt["token"], "typed": typed, "elapsed": "30"})
        page = self.client.get(response.headers["Location"]).get_data(as_text=True)
        self.assertIn("word-chip", page)
        self.assertIn("dictionaryapi.dev", page)


if __name__ == "__main__":
    unittest.main()
