import unittest
from web import TOKEN
from http_fixture import HTTPFixture


class JourneyTests(HTTPFixture, unittest.TestCase):
    def setUp(self):
        self.start_server()

    def test_create_update_and_customer_reply(self):
        status, body, _ = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("Support queue", body)
        data = dict(csrf=TOKEN, submission="journey", subject="Demo issue", customer="Example", body="Booking failed")
        status, _, headers = self.request("POST", "/create", data)
        self.assertEqual(status, 303)
        path = headers["Location"]
        self.assertEqual(self.request("POST", "/create", data)[2]["Location"], path)
        status, _, _ = self.request("POST", path, dict(csrf=TOKEN, version=1, action="status", value="open"))
        self.assertEqual(status, 303)
        status, _, _ = self.request("POST", path, dict(csrf=TOKEN, version=2, action="note", reason="Private marker"))
        self.assertEqual(status, 303)
        status, body, _ = self.request("GET", path + "?view=customer")
        self.assertEqual(status, 200)
        self.assertNotIn("Private marker", body)
        status, _, _ = self.request("POST", path, dict(csrf=TOKEN, version=3, action="reply", view="customer", reason="Still blocked"))
        self.assertEqual(status, 303)
        self.assertIn("Still blocked", self.request("GET", path + "?view=customer")[1])

    def test_stale_and_invalid_forms(self):
        path = "/ticket/1"
        self.assertEqual(self.request("POST", path, dict(csrf=TOKEN, version=1, action="status", value="closed"))[0], 409)
        ticket, _ = self.server.store.get(1)
        status, body, _ = self.request("POST", path, dict(csrf=TOKEN, version=ticket["version"], action="status", value="closed", reason="My entry"))
        self.assertEqual(status, 422)
        self.assertIn("My entry", body)

    def test_graceful_shutdown_and_restart(self):
        from pathlib import Path
        from web import make_server
        self.server.store.create("restart", "Persistent issue", "Example", "Fictional report")
        self.server.shutdown()
        self.thread.join(timeout=5)
        self.assertFalse(self.thread.is_alive())
        self.server.server_close()
        restarted = make_server(Path(self.tmp.name) / "http.sqlite3", 0)
        try:
            self.assertIn("Persistent issue", [t["subject"] for t in restarted.store.list()])
            self.assertEqual(len(restarted.store.list()), 13)
        finally:
            restarted.server_close()

    def test_queue_filters(self):
        status, body, _ = self.request("GET", "/?queue=urgent")
        self.assertEqual(status, 200)
        self.assertIn("Portal unavailable", body)
        self.assertNotIn("Invoice download fails", body)
        self.assertIn('aria-current="page">Urgent', body)
        self.assertEqual(self.request("GET", "/?queue=unknown")[0], 400)
        self.assertIn("Invoice download fails", self.request("GET", "/?queue=waiting_customer")[1])

    def test_demo_guide(self):
        status, body, _ = self.request("GET", "/guide")
        self.assertEqual(status, 200)
        self.assertIn("Demo guide", body)
        self.assertIn("no authentication", body)
        self.assertIn('href="/?queue=urgent"', body)
