"""Shared setup for the unittest test cases: a fresh app and database for every test."""

import shutil
import tempfile
import time
import unittest
from pathlib import Path

from config import TestingConfig
from trainer import create_app
from trainer.db import get_db

from tests.sample_data import seed_sample_data


def make_app(database_path, config=TestingConfig, seed=True, output_dir=None):
    overrides = {"DATABASE": str(database_path)}
    if output_dir is not None:
        overrides["PIPELINE_OUTPUT_DIR"] = str(output_dir)
    app = create_app(config, overrides)
    if seed:
        with app.app_context():
            seed_sample_data(get_db())
    return app


def register(client, **overrides):
    data = {
        "full_name": "Eve Santos",
        "username": "eve",
        "password": "secret123",
        "confirm": "secret123",
        "role": "student",
        "class_code": "cs101",
    }
    data.update(overrides)
    return client.post("/auth/register", data=data, follow_redirects=True)


class AuthActions:
    def __init__(self, client):
        self._client = client

    def login(self, username="alice", password="student123"):
        return self._client.post("/auth/login", data={"username": username, "password": password})

    def logout(self):
        return self._client.post("/auth/logout")


class AppTestCase(unittest.TestCase):
    """Creates a temporary database with the small test sample (1 instructor, 4 students)."""

    seed = True

    def setUp(self):
        self._tmp_dir = tempfile.mkdtemp(prefix="typetrack-test-")
        self.tmp_path = Path(self._tmp_dir)
        self.output_dir = self.tmp_path / "processed"
        self.app = make_app(
            self.tmp_path / "test.sqlite", seed=self.seed, output_dir=self.output_dir
        )
        self.client = self.app.test_client()
        self.auth = AuthActions(self.client)

    def tearDown(self):
        shutil.rmtree(self._tmp_dir, ignore_errors=True)

    def query(self, sql, params=()):
        with self.app.app_context():
            return get_db().execute(sql, params).fetchall()

    def execute(self, sql, params=()):
        with self.app.app_context():
            db = get_db()
            db.execute(sql, params)
            db.commit()

    def login_client(self, username="alice", password="student123"):
        client = self.app.test_client()
        client.post("/auth/login", data={"username": username, "password": password})
        return client

    def age_attempt(self, seconds, client=None):
        client = client or self.client
        with client.session_transaction() as session:
            attempt = session["attempt"]
            attempt["started_at"] = time.time() - seconds
            session["attempt"] = attempt
            return attempt

    def user_id(self, username):
        return self.query("SELECT id FROM users WHERE username = ?", (username,))[0]["id"]
