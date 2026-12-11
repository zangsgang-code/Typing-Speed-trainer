import unittest
from tests.base import AppTestCase
from tests.base import register as _register
from flask import g


class AuthTests(AppTestCase):

    def test_register_student_with_existing_class(self):
        client = self.client
        query = self.query
        response = _register(client)
        self.assertIn(b"Welcome to TypeTrack, Eve Santos!", response.data)
        user = query("SELECT * FROM users WHERE username = 'eve'")[0]
        self.assertEqual(user["class_code"], "CS101")
        self.assertEqual(user["role"], "student")

    def test_register_student_with_unknown_class_fails(self):
        client = self.client
        response = _register(client, class_code="NOPE1")
        self.assertIn(b"No instructor has created class NOPE1", response.data)

    def test_register_instructor_can_create_new_class(self):
        client = self.client
        query = self.query
        _register(
            client, username="mrlee", full_name="Mr. Lee", role="instructor", class_code="ENG-7"
        )
        user = query("SELECT * FROM users WHERE username = 'mrlee'")[0]
        self.assertEqual(user["role"], "instructor")
        self.assertEqual(user["class_code"], "ENG-7")

    def test_register_rejects_duplicate_username(self):
        client = self.client
        response = _register(client, username="alice")
        self.assertIn(b"already taken", response.data)

    def test_register_rejects_mismatched_passwords(self):
        client = self.client
        response = _register(client, confirm="different")
        self.assertIn(b"do not match", response.data)

    def test_login_and_logout(self):
        client = self.client
        auth = self.auth
        response = auth.login()
        self.assertTrue(response.headers["Location"].endswith("/dashboard"))
        with client:
            client.get("/dashboard")
            self.assertEqual(g.user["username"], "alice")
        auth.logout()
        response = client.get("/dashboard")
        self.assertIn("/auth/login", response.headers["Location"])

    def test_login_with_wrong_password(self):
        auth = self.auth
        response = auth.login(password="wrong")
        self.assertIn(b"Incorrect username or password", response.data)

    def test_protected_pages_require_login(self):
        client = self.client
        for path in ["/dashboard", "/practice", "/test", "/history", "/leaderboard"]:
            with self.subTest(path=path):
                response = client.get(path)
                self.assertEqual(response.status_code, 302)
                self.assertIn("/auth/login", response.headers["Location"])


if __name__ == "__main__":
    unittest.main()
