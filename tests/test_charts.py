from trainer import charts

PNG_SIGNATURE = b"\x89PNG"


def test_progress_chart_renders_empty_and_filled_data():
    assert charts.progress_chart([]).startswith(PNG_SIGNATURE)
    rows = [{"wpm": 30, "accuracy": 90}, {"wpm": 35, "accuracy": 93}, {"wpm": 41, "accuracy": 95}]
    assert charts.progress_chart(rows).startswith(PNG_SIGNATURE)


def test_error_chart_renders_empty_and_filled_data():
    assert charts.error_chart([]).startswith(PNG_SIGNATURE)
    rows = [{"char": "e", "total": 7}, {"char": " ", "total": 3}]
    assert charts.error_chart(rows).startswith(PNG_SIGNATURE)


def test_chart_label_names_special_keys():
    assert charts.chart_label(" ") == "Space"
    assert charts.chart_label("e") == "'e'"


def test_chart_endpoints_respect_permissions(client, auth, query):
    alice = query("SELECT id FROM users WHERE username = 'alice'")[0]["id"]
    ben = query("SELECT id FROM users WHERE username = 'ben'")[0]["id"]

    auth.login()
    response = client.get(f"/charts/progress/{alice}.png")
    assert response.status_code == 200
    assert response.mimetype == "image/png"
    assert client.get(f"/charts/errors/{alice}.png").status_code == 200
    assert client.get(f"/charts/progress/{ben}.png").status_code == 403
    assert client.get("/charts/class-errors.png").status_code == 403

    auth.logout()
    auth.login("teacher", "teacher123")
    assert client.get(f"/charts/progress/{ben}.png").status_code == 200
    assert client.get("/charts/class-errors.png").status_code == 200


def test_small_charts_for_phones(client, auth, query):
    alice = query("SELECT id FROM users WHERE username = 'alice'")[0]["id"]
    auth.login()
    for path in (f"/charts/progress/{alice}.png", f"/charts/errors/{alice}.png"):
        normal = client.get(path).data
        small = client.get(path + "?size=small").data
        assert small.startswith(PNG_SIGNATURE)
        assert small != normal
    assert charts.progress_chart([], size="small").startswith(PNG_SIGNATURE)
    assert charts.error_chart([], size="small").startswith(PNG_SIGNATURE)
