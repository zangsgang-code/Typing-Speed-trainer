import pytest


@pytest.mark.parametrize(
    "path, mimetype",
    [
        ("/favicon.ico", "image/vnd.microsoft.icon"),
        ("/static/favicon.svg", "image/svg+xml"),
        ("/static/apple-touch-icon.png", "image/png"),
        ("/static/icon-192.png", "image/png"),
        ("/static/icon-512.png", "image/png"),
    ],
)
def test_icon_files_are_served(client, path, mimetype):
    response = client.get(path)
    assert response.status_code == 200
    assert response.mimetype == mimetype
    assert len(response.data) > 100


def test_every_page_links_the_tab_icon(client):
    page = client.get("/").get_data(as_text=True)
    assert 'rel="icon"' in page
    assert "favicon.svg" in page
    assert "favicon.ico" in page
    assert 'rel="apple-touch-icon"' in page
    assert 'rel="manifest"' in page
