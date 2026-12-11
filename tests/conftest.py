import time

import pytest

from config import TestingConfig
from trainer import create_app
from trainer.db import get_db

from sample_data import seed_sample_data


def make_app(database_path, config=TestingConfig):
    app = create_app(config, {"DATABASE": str(database_path)})
    with app.app_context():
        seed_sample_data(get_db())
    return app


@pytest.fixture
def app(tmp_path):
    return make_app(tmp_path / "test.sqlite")


@pytest.fixture
def client(app):
    return app.test_client()


class AuthActions:
    def __init__(self, client):
        self._client = client

    def login(self, username="alice", password="student123"):
        return self._client.post("/auth/login", data={"username": username, "password": password})

    def logout(self):
        return self._client.post("/auth/logout")


@pytest.fixture
def auth(client):
    return AuthActions(client)


@pytest.fixture
def query(app):
    def run(sql, params=()):
        with app.app_context():
            return get_db().execute(sql, params).fetchall()

    return run


@pytest.fixture
def age_attempt(client):
    def run(seconds):
        with client.session_transaction() as session:
            attempt = session["attempt"]
            attempt["started_at"] = time.time() - seconds
            session["attempt"] = attempt
            return attempt

    return run
