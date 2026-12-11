import pytest

from config import TestingConfig
from trainer import create_app

from conftest import make_app
from test_auth import _register
from trainer.db import get_db


# ---- CSRF ------------------------------------------------------------------


@pytest.fixture
def csrf_client(tmp_path):
    class CsrfConfig(TestingConfig):
        WTF_CSRF_ENABLED = True

    return make_app(tmp_path / "csrf.sqlite", CsrfConfig).test_client()


def test_post_without_csrf_token_is_rejected(csrf_client):
    response = csrf_client.post("/auth/login", data={"username": "alice", "password": "student123"})
    assert response.status_code == 400
    assert b"Request rejected" in response.data


def test_post_with_csrf_token_is_accepted(csrf_client):
    page = csrf_client.get("/auth/login").get_data(as_text=True)
    token = page.split('name="csrf_token" value="')[1].split('"')[0]
    response = csrf_client.post(
        "/auth/login", data={"username": "alice", "password": "student123", "csrf_token": token}
    )
    assert response.status_code == 302


# ---- logout ----------------------------------------------------------------


def test_logout_requires_post(client, auth):
    auth.login()
    assert client.get("/auth/logout").status_code == 405
    assert client.get("/dashboard").status_code == 200


# ---- login throttling ------------------------------------------------------


def test_login_is_locked_after_repeated_failures(app, client, auth):
    for _ in range(app.config["LOGIN_MAX_ATTEMPTS"]):
        assert auth.login(password="wrong").status_code == 200
    blocked = auth.login(password="wrong")
    assert blocked.status_code == 429
    assert b"Too many failed attempts" in blocked.data
    # Even the right password is refused while locked out.
    assert auth.login().status_code == 429


def test_successful_login_resets_failures(app, client, auth):
    for _ in range(app.config["LOGIN_MAX_ATTEMPTS"] - 1):
        auth.login(password="wrong")
    assert auth.login().status_code == 302
    auth.logout()
    for _ in range(app.config["LOGIN_MAX_ATTEMPTS"] - 1):
        assert auth.login(password="wrong").status_code == 200


def test_lockout_expires(app, client, auth):
    app.config["LOGIN_LOCKOUT_SECONDS"] = -1
    for _ in range(app.config["LOGIN_MAX_ATTEMPTS"] + 2):
        assert auth.login(password="wrong").status_code == 200


# ---- open redirect ---------------------------------------------------------


@pytest.mark.parametrize("target", ["//evil.example", "https://evil.example", r"/\evil.example"])
def test_login_ignores_unsafe_next_url(client, target):
    response = client.post(
        "/auth/login", query_string={"next": target}, data={"username": "alice", "password": "student123"}
    )
    assert response.headers["Location"].endswith("/dashboard")


def test_login_follows_safe_next_url(client):
    response = client.post(
        "/auth/login", query_string={"next": "/history"}, data={"username": "alice", "password": "student123"}
    )
    assert response.headers["Location"].endswith("/history")


# ---- registration rules ----------------------------------------------------


def test_instructor_can_sign_up_without_an_invite_code(client, query):
    response = _register(client, username="newteach", role="instructor", class_code="NEW-1")
    assert b"Welcome to TypeTrack" in response.data
    user = query("SELECT * FROM users WHERE username = 'newteach'")[0]
    assert user["role"] == "instructor"
    assert user["class_code"] == "NEW-1"


def test_instructor_cannot_take_over_an_existing_class(client, query):
    response = _register(client, username="sneaky", role="instructor", class_code="cs101")
    assert b"already used by another instructor" in response.data
    assert query("SELECT * FROM users WHERE username = 'sneaky'") == []


def test_register_page_has_no_invite_code_field(client):
    page = client.get("/auth/register").get_data(as_text=True)
    assert "invite_code" not in page
    assert "Instructor invite code" not in page


def test_register_rejects_short_password(client):
    response = _register(client, password="short1", confirm="short1")
    assert b"at least 8 characters" in response.data


# ---- change password -------------------------------------------------------


def test_change_password(client, auth):
    auth.login()
    response = client.post(
        "/auth/password",
        data={"current": "student123", "password": "brandnew99", "confirm": "brandnew99"},
    )
    assert response.status_code == 302
    auth.logout()
    assert b"Incorrect username or password" in auth.login().data
    assert auth.login(password="brandnew99").status_code == 302


def test_change_password_needs_current_password(client, auth):
    auth.login()
    response = client.post(
        "/auth/password", data={"current": "nope", "password": "brandnew99", "confirm": "brandnew99"}
    )
    assert b"current password is not correct" in response.data


def test_change_password_requires_login(client):
    assert client.get("/auth/password").status_code == 302


# ---- configuration ---------------------------------------------------------


def test_production_requires_secret_key(tmp_path):
    class ProdConfig(TestingConfig):
        IS_PRODUCTION = True
        SECRET_KEY = None

    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app(ProdConfig, {"DATABASE": str(tmp_path / "prod.sqlite")})


def test_new_database_has_practice_texts_but_no_accounts(tmp_path):
    app = create_app(TestingConfig, {"DATABASE": str(tmp_path / "fresh.sqlite")})
    with app.app_context():
        db = get_db()
        assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM results").fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM texts").fetchone()[0] == 12
        assert db.execute("SELECT COUNT(*) FROM texts WHERE created_by IS NOT NULL").fetchone()[0] == 0


def test_pages_do_not_advertise_demo_accounts(tmp_path):
    client = create_app(TestingConfig, {"DATABASE": str(tmp_path / "fresh.sqlite")}).test_client()
    for path in ("/", "/auth/login"):
        page = client.get(path).data
        assert b"Demo accounts" not in page
        assert b"teacher123" not in page
        assert b"student123" not in page


def test_demo_passwords_do_not_work_on_a_new_site(tmp_path):
    client = create_app(TestingConfig, {"DATABASE": str(tmp_path / "fresh.sqlite")}).test_client()
    response = client.post("/auth/login", data={"username": "teacher", "password": "teacher123"})
    assert b"Incorrect username or password" in response.data
