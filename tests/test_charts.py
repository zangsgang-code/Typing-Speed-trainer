import unittest
from tests.base import AppTestCase
from trainer import charts

PNG_SIGNATURE = b"\x89PNG"


class ChartTests(AppTestCase):

    def test_progress_chart_renders_empty_and_filled_data(self):
        self.assertTrue(charts.progress_chart([]).startswith(PNG_SIGNATURE))
        rows = [
            {"wpm": 30, "accuracy": 90},
            {"wpm": 35, "accuracy": 93},
            {"wpm": 41, "accuracy": 95},
        ]
        self.assertTrue(charts.progress_chart(rows).startswith(PNG_SIGNATURE))

    def test_error_chart_renders_empty_and_filled_data(self):
        self.assertTrue(charts.error_chart([]).startswith(PNG_SIGNATURE))
        rows = [{"char": "e", "total": 7}, {"char": " ", "total": 3}]
        self.assertTrue(charts.error_chart(rows).startswith(PNG_SIGNATURE))

    def test_chart_label_names_special_keys(self):
        self.assertEqual(charts.chart_label(" "), "Space")
        self.assertEqual(charts.chart_label("e"), "'e'")

    def test_chart_endpoints_respect_permissions(self):
        client = self.client
        auth = self.auth
        query = self.query
        alice = query("SELECT id FROM users WHERE username = 'alice'")[0]["id"]
        ben = query("SELECT id FROM users WHERE username = 'ben'")[0]["id"]
        auth.login()
        response = client.get(f"/charts/progress/{alice}.png")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "image/png")
        self.assertEqual(client.get(f"/charts/errors/{alice}.png").status_code, 200)
        self.assertEqual(client.get(f"/charts/progress/{ben}.png").status_code, 403)
        self.assertEqual(client.get("/charts/class-errors.png").status_code, 403)
        auth.logout()
        auth.login("teacher", "teacher123")
        self.assertEqual(client.get(f"/charts/progress/{ben}.png").status_code, 200)
        self.assertEqual(client.get("/charts/class-errors.png").status_code, 200)

    def test_small_charts_for_phones(self):
        client = self.client
        auth = self.auth
        query = self.query
        alice = query("SELECT id FROM users WHERE username = 'alice'")[0]["id"]
        auth.login()
        for path in (f"/charts/progress/{alice}.png", f"/charts/errors/{alice}.png"):
            normal = client.get(path).data
            small = client.get(path + "?size=small").data
            self.assertTrue(small.startswith(PNG_SIGNATURE))
            self.assertNotEqual(small, normal)
        self.assertTrue(charts.progress_chart([], size="small").startswith(PNG_SIGNATURE))
        self.assertTrue(charts.error_chart([], size="small").startswith(PNG_SIGNATURE))


if __name__ == "__main__":
    unittest.main()
