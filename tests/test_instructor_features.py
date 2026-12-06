import csv
import io

import pytest

from trainer import queries
from test_auth import _register


def _teacher(auth):
    auth.login("teacher", "teacher123")


def _id(query, username):
    return query("SELECT id FROM users WHERE username = ?", (username,))[0]["id"]


def _second_instructor(client, auth):
    _register(
        client, username="mrlee", full_name="Mr. Lee", role="instructor",
        class_code="ENG-7", invite_code="test-invite",
    )
    auth.logout()


# ---- text ownership --------------------------------------------------------


def test_instructor_cannot_edit_or_delete_another_instructors_text(client, auth, query):
    _second_instructor(client, auth)
    teacher_text = query("SELECT id FROM texts WHERE created_by IS NOT NULL LIMIT 1")[0]["id"]
    auth.login("mrlee", "secret123")

    assert client.get(f"/instructor/texts/{teacher_text}/edit").status_code == 403
    assert client.post(f"/instructor/texts/{teacher_text}/delete").status_code == 403
    assert query("SELECT 1 FROM texts WHERE id = ?", (teacher_text,)) != []


def test_instructor_can_manage_system_texts(app, client, auth, query):
    with app.app_context():
        queries.create_text("System drill", "beginner", "a system drill with enough text", None)
    text_id = query("SELECT id FROM texts WHERE title = 'System drill'")[0]["id"]
    _second_instructor(client, auth)
    auth.login("mrlee", "secret123")
    assert client.get(f"/instructor/texts/{text_id}/edit").status_code == 200


def test_text_list_hides_actions_for_other_authors(client, auth):
    _second_instructor(client, auth)
    auth.login("mrlee", "secret123")
    page = client.get("/instructor/texts").get_data(as_text=True)
    assert "Managed by" in page


# ---- leaderboard minimum length --------------------------------------------


def test_short_tests_do_not_reach_the_leaderboard(app, client, auth, query):
    with app.app_context():
        board_before = [r["username"] for r in queries.leaderboard("CS101", 80.0, min_chars=50)]
    db_user = _id(query, "dan")
    from trainer.db import get_db

    with app.app_context():
        get_db().execute(
            "INSERT INTO results (user_id, mode, level, duration_seconds, elapsed_seconds, typed_chars, "
            "correct_chars, error_count, wpm, raw_wpm, accuracy, target_text, typed_text) "
            "VALUES (?, 'test', 'beginner', 30, 2, 5, 5, 0, 999, 999, 100, 'abcde', 'abcde')",
            (db_user,),
        )
        get_db().commit()
        with_filter = queries.leaderboard("CS101", 80.0, min_chars=50)
        without_filter = queries.leaderboard("CS101", 80.0, min_chars=0)

    assert [r["username"] for r in with_filter] == board_before
    assert without_filter[0]["username"] == "dan"
    assert without_filter[0]["best_wpm"] == 999


# ---- retry link fallback ---------------------------------------------------


def test_retry_falls_back_when_text_was_deleted(app, client, auth, query):
    auth.login()
    result = query("SELECT id, text_id, mode FROM results WHERE mode = 'practice' AND text_id IS NOT NULL "
                   "AND user_id = (SELECT id FROM users WHERE username = 'alice') LIMIT 1")
    if not result:
        pytest.skip("no seeded practice result")
    from trainer.db import get_db

    with app.app_context():
        get_db().execute("DELETE FROM texts WHERE id = ?", (result[0]["text_id"],))
        get_db().commit()
    page = client.get(f"/results/{result[0]['id']}").get_data(as_text=True)
    assert f"/practice/{result[0]['text_id']}" not in page


# ---- reset password / remove student ---------------------------------------


def test_instructor_can_reset_student_password(client, auth, query):
    student_id = _id(query, "carla")
    _teacher(auth)
    response = client.post(f"/instructor/students/{student_id}/password", data={"password": "freshpass1"})
    assert response.status_code == 302
    auth.logout()
    assert auth.login("carla", "freshpass1").status_code == 302


def test_reset_password_enforces_minimum_length(client, auth, query):
    student_id = _id(query, "carla")
    _teacher(auth)
    response = client.post(
        f"/instructor/students/{student_id}/password", data={"password": "tiny"}, follow_redirects=True
    )
    assert b"at least 8 characters" in response.data
    auth.logout()
    assert auth.login("carla", "student123").status_code == 302


def test_instructor_can_remove_student_and_results(client, auth, query):
    student_id = _id(query, "carla")
    assert query("SELECT 1 FROM results WHERE user_id = ?", (student_id,))
    _teacher(auth)
    response = client.post(f"/instructor/students/{student_id}/remove")
    assert response.status_code == 302
    assert query("SELECT 1 FROM users WHERE id = ?", (student_id,)) == []
    assert query("SELECT 1 FROM results WHERE user_id = ?", (student_id,)) == []


def test_instructor_cannot_manage_students_in_other_classes(client, auth, query):
    _second_instructor(client, auth)
    student_id = _id(query, "carla")
    auth.login("mrlee", "secret123")
    assert client.post(f"/instructor/students/{student_id}/remove").status_code == 404
    assert client.post(f"/instructor/students/{student_id}/password", data={"password": "freshpass1"}).status_code == 404


def test_student_cannot_remove_students(client, auth, query):
    student_id = _id(query, "carla")
    auth.login()
    assert client.post(f"/instructor/students/{student_id}/remove").status_code == 403


# ---- pagination ------------------------------------------------------------


def test_history_is_paginated(app, client, auth):
    app.config["PER_PAGE"] = 5
    auth.login()
    first = client.get("/history").get_data(as_text=True)
    assert "Page 1 of" in first
    second = client.get("/history?page=2").get_data(as_text=True)
    assert "Page 2 of" in second
    assert first != second


def test_page_number_is_clamped(app, client, auth):
    app.config["PER_PAGE"] = 5
    auth.login()
    assert client.get("/history?page=9999").status_code == 200
    assert client.get("/history?page=-3").status_code == 200
    assert client.get("/history?page=abc").status_code == 200


def test_student_detail_is_paginated(app, client, auth, query):
    app.config["PER_PAGE"] = 5
    student_id = _id(query, "alice")
    _teacher(auth)
    page = client.get(f"/instructor/students/{student_id}").get_data(as_text=True)
    assert "Page 1 of" in page


# ---- CSV export ------------------------------------------------------------


def test_instructor_can_export_class_results(client, auth):
    _teacher(auth)
    response = client.get("/instructor/export.csv")
    assert response.status_code == 200
    assert response.mimetype == "text/csv"
    assert "attachment" in response.headers["Content-Disposition"]
    rows = list(csv.reader(io.StringIO(response.get_data(as_text=True))))
    assert rows[0][:3] == ["username", "full_name", "result_id"]
    assert len(rows) > 1
    assert {row[0] for row in rows[1:]} <= {"alice", "ben", "carla", "dan"}


def test_csv_export_blocks_formula_injection(app, client, auth):
    from trainer.instructor import _csv_safe

    assert _csv_safe("=1+1") == "'=1+1"
    assert _csv_safe("@cmd") == "'@cmd"
    assert _csv_safe("-5") == "'-5"
    assert _csv_safe("alice") == "alice"
    assert _csv_safe(None) == ""


def test_student_cannot_export_csv(client, auth):
    auth.login()
    assert client.get("/instructor/export.csv").status_code == 403
