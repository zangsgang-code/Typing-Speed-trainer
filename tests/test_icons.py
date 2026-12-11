import unittest
from tests.base import AppTestCase


class IconTests(AppTestCase):

    def test_icon_files_are_served(self):
        client = self.client
        for path, mimetype in [
            ("/favicon.ico", "image/vnd.microsoft.icon"),
            ("/static/favicon.svg", "image/svg+xml"),
            ("/static/apple-touch-icon.png", "image/png"),
            ("/static/icon-192.png", "image/png"),
            ("/static/icon-512.png", "image/png"),
        ]:
            with self.subTest(path=path, mimetype=mimetype):
                response = client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.mimetype, mimetype)
                self.assertGreater(len(response.data), 100)

    def test_every_page_links_the_tab_icon(self):
        client = self.client
        page = client.get("/").get_data(as_text=True)
        self.assertIn('rel="icon"', page)
        self.assertIn("favicon.svg", page)
        self.assertIn("favicon.ico", page)
        self.assertIn('rel="apple-touch-icon"', page)
        self.assertIn('rel="manifest"', page)


if __name__ == "__main__":
    unittest.main()
