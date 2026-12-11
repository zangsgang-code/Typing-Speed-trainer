from trainer.main import _build_target


def _target(app, text_ids):
    with app.app_context():
        return _build_target(text_ids)


def test_practice_session_is_scored_and_saved(app, client, auth, query, age_attempt):
    auth.login()
    assert client.get("/practice/1").status_code == 200
    attempt = age_attempt(60)

    target = _target(app, attempt["text_ids"])
    wrong = "#" if target[0] != "#" else "@"
    typed = wrong + target[1:50]

    response = client.post("/submit", data={"token": attempt["token"], "typed": typed, "elapsed": "30"})
    assert response.status_code == 302
    assert "/results/" in response.headers["Location"]

    row = query("SELECT * FROM results ORDER BY id DESC LIMIT 1")[0]
    assert row["mode"] == "practice"
    assert row["typed_chars"] == 50
    assert row["correct_chars"] == 49
    assert row["elapsed_seconds"] == 30
    assert row["wpm"] == round((49 / 5) / 0.5, 1)

    errors = query("SELECT * FROM char_errors WHERE result_id = ?", (row["id"],))
    assert [(e["expected_char"], e["typed_char"], e["count"]) for e in errors] == [(target[0], wrong, 1)]

    page = client.get(response.headers["Location"])
    assert page.status_code == 200
    assert b"Error analysis" in page.data


def test_submit_with_wrong_token_is_rejected(client, auth):
    auth.login()
    client.get("/practice/1")
    response = client.post(
        "/submit", data={"token": "bogus", "typed": "abc", "elapsed": "5"}, follow_redirects=True
    )
    assert b"expired" in response.data


def test_timed_test_caps_elapsed_time_at_duration(app, client, auth, query, age_attempt):
    auth.login()
    assert client.get("/test/start?level=beginner&duration=30").status_code == 200
    attempt = age_attempt(100)
    target = _target(app, attempt["text_ids"])
    assert len(target) >= 30 * app.config["TEST_CHARS_PER_SECOND"]

    client.post("/submit", data={"token": attempt["token"], "typed": target[:100], "elapsed": "95"})

    row = query("SELECT * FROM results ORDER BY id DESC LIMIT 1")[0]
    assert row["mode"] == "test"
    assert row["duration_seconds"] == 30
    assert row["elapsed_seconds"] == 30
    assert row["wpm"] == 40.0
    assert row["accuracy"] == 100.0


def test_client_cannot_claim_more_time_than_server_measured(app, client, auth, query, age_attempt):
    auth.login()
    client.get("/practice/2")
    attempt = age_attempt(20)
    target = _target(app, attempt["text_ids"])
    client.post("/submit", data={"token": attempt["token"], "typed": target[:40], "elapsed": "500"})
    row = query("SELECT * FROM results ORDER BY id DESC LIMIT 1")[0]
    assert row["elapsed_seconds"] <= 22


def test_unrealistic_speed_is_not_saved(app, client, auth, query, age_attempt):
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

    assert b"unrealistic" in response.data
    assert query("SELECT COUNT(*) AS n FROM results")[0]["n"] == before


def test_invalid_test_settings_redirect_to_setup(client, auth):
    auth.login()
    response = client.get("/test/start?level=expert&duration=30")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/test")


def test_practice_page_lists_texts_by_level(client, auth):
    auth.login()
    response = client.get("/practice?level=advanced")
    assert b"Punctuation Drill" in response.data
    assert b"Home Row Basics" not in response.data


def test_leaderboard_lists_class_students(client, auth):
    auth.login()
    response = client.get("/leaderboard")
    assert response.status_code == 200
    assert b"Alice Tan" in response.data
    assert b"Ben Cruz" in response.data
    assert b"Leaderboard" in response.data


def test_history_and_dashboard_render(client, auth):
    auth.login()
    assert b"Your progress" in client.get("/dashboard").data
    assert b"All sessions" in client.get("/history?mode=test").data


def test_student_cannot_view_another_students_result(client, auth, query):
    result_id = query(
        "SELECT r.id FROM results r JOIN users u ON u.id = r.user_id WHERE u.username = 'ben' LIMIT 1"
    )[0]["id"]
    auth.login()
    assert client.get(f"/results/{result_id}").status_code == 403


def test_student_cannot_open_instructor_pages(client, auth):
    auth.login()
    assert client.get("/instructor/").status_code == 403
    assert client.get("/instructor/texts").status_code == 403


def test_instructor_sees_class_and_student_detail(client, auth, query):
    student_id = query("SELECT id FROM users WHERE username = 'carla'")[0]["id"]
    auth.login("teacher", "teacher123")
    overview = client.get("/instructor/")
    assert b"Carla Lim" in overview.data
    detail = client.get(f"/instructor/students/{student_id}")
    assert detail.status_code == 200
    assert b"Carla Lim" in detail.data


def test_instructor_can_add_edit_and_delete_text(client, auth, query):
    auth.login("teacher", "teacher123")
    response = client.post(
        "/instructor/texts/new",
        data={"title": "New Drill", "level": "beginner", "content": "a quick drill\ntext for the class"},
        follow_redirects=True,
    )
    assert b"New Drill" in response.data
    text = query("SELECT * FROM texts WHERE title = 'New Drill'")[0]
    assert text["content"] == "a quick drill text for the class"

    client.post(
        f"/instructor/texts/{text['id']}/edit",
        data={"title": "Renamed Drill", "level": "advanced", "content": text["content"]},
    )
    assert query("SELECT level FROM texts WHERE id = ?", (text["id"],))[0]["level"] == "advanced"

    client.post(f"/instructor/texts/{text['id']}/delete")
    assert query("SELECT * FROM texts WHERE id = ?", (text["id"],)) == []


def test_text_form_rejects_short_content(client, auth):
    auth.login("teacher", "teacher123")
    response = client.post(
        "/instructor/texts/new", data={"title": "Tiny", "level": "beginner", "content": "too short"}
    )
    assert b"at least 20 characters" in response.data


def test_every_timed_test_length_starts_for_every_level(app, client, auth):
    auth.login()
    for level in app.config["LEVELS"]:
        for duration in app.config["TEST_DURATIONS"]:
            response = client.get(f"/test/start?level={level}&duration={duration}")
            assert response.status_code == 200, (level, duration)


def test_long_test_repeats_texts_to_fill_the_time(app, client, auth, age_attempt):
    auth.login()
    client.get("/test/start?level=beginner&duration=120")
    attempt = age_attempt(10)
    assert len(attempt["text_ids"]) > len(set(attempt["text_ids"]))
    target = _target(app, attempt["text_ids"])
    assert len(target) >= 120 * app.config["TEST_CHARS_PER_SECOND"]
