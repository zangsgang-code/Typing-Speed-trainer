import pytest
from flask import g


def _register(client, **overrides):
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


def test_register_student_with_existing_class(client, query):
    response = _register(client)
    assert b"Welcome to TypeTrack, Eve Santos!" in response.data
    user = query("SELECT * FROM users WHERE username = 'eve'")[0]
    assert user["class_code"] == "CS101"
    assert user["role"] == "student"


def test_register_student_with_unknown_class_fails(client):
    response = _register(client, class_code="NOPE1")
    assert b"No instructor has created class NOPE1" in response.data


def test_register_instructor_can_create_new_class(client, query):
    _register(
        client,
        username="mrlee",
        full_name="Mr. Lee",
        role="instructor",
        class_code="ENG-7",
        invite_code="test-invite",
    )
    user = query("SELECT * FROM users WHERE username = 'mrlee'")[0]
    assert user["role"] == "instructor"
    assert user["class_code"] == "ENG-7"


def test_register_rejects_duplicate_username(client):
    response = _register(client, username="alice")
    assert b"already taken" in response.data


def test_register_rejects_mismatched_passwords(client):
    response = _register(client, confirm="different")
    assert b"do not match" in response.data


def test_login_and_logout(client, auth):
    response = auth.login()
    assert response.headers["Location"].endswith("/dashboard")

    with client:
        client.get("/dashboard")
        assert g.user["username"] == "alice"

    auth.logout()
    response = client.get("/dashboard")
    assert "/auth/login" in response.headers["Location"]


def test_login_with_wrong_password(auth):
    response = auth.login(password="wrong")
    assert b"Incorrect username or password" in response.data


@pytest.mark.parametrize("path", ["/dashboard", "/practice", "/test", "/history", "/leaderboard"])
def test_protected_pages_require_login(client, path):
    response = client.get(path)
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]
