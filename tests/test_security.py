import unittest
from tests.base import AppTestCase
from config import TestingConfig
from trainer import create_app
from tests.base import make_app
from tests.base import register as _register
from trainer.db import get_db


def make_csrf_client(tmp_path):

    class CsrfConfig(TestingConfig):
        WTF_CSRF_ENABLED = True

    return make_app(tmp_path / "csrf.sqlite", CsrfConfig).test_client()


class SecurityTests(AppTestCase):

    def test_post_without_csrf_token_is_rejected(self):
        tmp_path = self.tmp_path
        csrf_client = make_csrf_client(tmp_path)
        response = csrf_client.post(
            "/auth/login", data={"username": "alice", "password": "student123"}
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn(b"Request rejected", response.data)

    def test_post_with_csrf_token_is_accepted(self):
        tmp_path = self.tmp_path
        csrf_client = make_csrf_client(tmp_path)
        page = csrf_client.get("/auth/login").get_data(as_text=True)
        token = page.split('name="csrf_token" value="')[1].split('"')[0]
        response = csrf_client.post(
            "/auth/login", data={"username": "alice", "password": "student123", "csrf_token": token}
        )
        self.assertEqual(response.status_code, 302)

    def test_logout_requires_post(self):
        client = self.client
        auth = self.auth
        auth.login()
        self.assertEqual(client.get("/auth/logout").status_code, 405)
        self.assertEqual(client.get("/dashboard").status_code, 200)

    def test_login_is_locked_after_repeated_failures(self):
        app = self.app
        client = self.client
        auth = self.auth
        for _ in range(app.config["LOGIN_MAX_ATTEMPTS"]):
            self.assertEqual(auth.login(password="wrong").status_code, 200)
        blocked = auth.login(password="wrong")
        self.assertEqual(blocked.status_code, 429)
        self.assertIn(b"Too many failed attempts", blocked.data)
        self.assertEqual(auth.login().status_code, 429)

    def test_successful_login_resets_failures(self):
        app = self.app
        client = self.client
        auth = self.auth
        for _ in range(app.config["LOGIN_MAX_ATTEMPTS"] - 1):
            auth.login(password="wrong")
        self.assertEqual(auth.login().status_code, 302)
        auth.logout()
        for _ in range(app.config["LOGIN_MAX_ATTEMPTS"] - 1):
            self.assertEqual(auth.login(password="wrong").status_code, 200)

    def test_lockout_expires(self):
        app = self.app
        client = self.client
        auth = self.auth
        app.config["LOGIN_LOCKOUT_SECONDS"] = -1
        for _ in range(app.config["LOGIN_MAX_ATTEMPTS"] + 2):
            self.assertEqual(auth.login(password="wrong").status_code, 200)

    def test_login_ignores_unsafe_next_url(self):
        client = self.client
        for target in ["//evil.example", "https://evil.example", "/\\evil.example"]:
            with self.subTest(target=target):
                response = client.post(
                    "/auth/login",
                    query_string={"next": target},
                    data={"username": "alice", "password": "student123"},
                )
                self.assertTrue(response.headers["Location"].endswith("/dashboard"))

    def test_login_follows_safe_next_url(self):
        client = self.client
        response = client.post(
            "/auth/login",
            query_string={"next": "/history"},
            data={"username": "alice", "password": "student123"},
        )
        self.assertTrue(response.headers["Location"].endswith("/history"))

    def test_instructor_can_sign_up_without_an_invite_code(self):
        client = self.client
        query = self.query
        response = _register(client, username="newteach", role="instructor", class_code="NEW-1")
        self.assertIn(b"Welcome to TypeTrack", response.data)
        user = query("SELECT * FROM users WHERE username = 'newteach'")[0]
        self.assertEqual(user["role"], "instructor")
        self.assertEqual(user["class_code"], "NEW-1")

    def test_instructor_cannot_take_over_an_existing_class(self):
        client = self.client
        query = self.query
        response = _register(client, username="sneaky", role="instructor", class_code="cs101")
        self.assertIn(b"already used by another instructor", response.data)
        self.assertEqual(query("SELECT * FROM users WHERE username = 'sneaky'"), [])

    def test_register_page_has_no_invite_code_field(self):
        client = self.client
        page = client.get("/auth/register").get_data(as_text=True)
        self.assertNotIn("invite_code", page)
        self.assertNotIn("Instructor invite code", page)

    def test_register_rejects_short_password(self):
        client = self.client
        response = _register(client, password="short1", confirm="short1")
        self.assertIn(b"at least 8 characters", response.data)

    def test_change_password(self):
        client = self.client
        auth = self.auth
        auth.login()
        response = client.post(
            "/auth/password",
            data={"current": "student123", "password": "brandnew99", "confirm": "brandnew99"},
        )
        self.assertEqual(response.status_code, 302)
        auth.logout()
        self.assertIn(b"Incorrect username or password", auth.login().data)
        self.assertEqual(auth.login(password="brandnew99").status_code, 302)

    def test_change_password_needs_current_password(self):
        client = self.client
        auth = self.auth
        auth.login()
        response = client.post(
            "/auth/password",
            data={"current": "nope", "password": "brandnew99", "confirm": "brandnew99"},
        )
        self.assertIn(b"current password is not correct", response.data)

    def test_change_password_requires_login(self):
        client = self.client
        self.assertEqual(client.get("/auth/password").status_code, 302)

    def test_production_requires_secret_key(self):
        tmp_path = self.tmp_path

        class ProdConfig(TestingConfig):
            IS_PRODUCTION = True
            SECRET_KEY = None

        with self.assertRaisesRegex(RuntimeError, "SECRET_KEY"):
            create_app(ProdConfig, {"DATABASE": str(tmp_path / "prod.sqlite")})

    def test_new_database_has_practice_texts_but_no_accounts(self):
        tmp_path = self.tmp_path
        app = create_app(TestingConfig, {"DATABASE": str(tmp_path / "fresh.sqlite")})
        with app.app_context():
            db = get_db()
            self.assertEqual(db.execute("SELECT COUNT(*) FROM users").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM results").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM texts").fetchone()[0], 12)
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM texts WHERE created_by IS NOT NULL").fetchone()[0],
                0,
            )

    def test_pages_do_not_advertise_demo_accounts(self):
        tmp_path = self.tmp_path
        client = create_app(
            TestingConfig, {"DATABASE": str(tmp_path / "fresh.sqlite")}
        ).test_client()
        for path in ("/", "/auth/login"):
            page = client.get(path).data
            self.assertNotIn(b"Demo accounts", page)
            self.assertNotIn(b"teacher123", page)
            self.assertNotIn(b"student123", page)

    def test_demo_passwords_do_not_work_on_a_new_site(self):
        tmp_path = self.tmp_path
        client = create_app(
            TestingConfig, {"DATABASE": str(tmp_path / "fresh.sqlite")}
        ).test_client()
        response = client.post(
            "/auth/login", data={"username": "teacher", "password": "teacher123"}
        )
        self.assertIn(b"Incorrect username or password", response.data)


if __name__ == "__main__":
    unittest.main()
