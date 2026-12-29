import unittest
from web import TOKEN
from http_fixture import HTTPFixture


class SecurityTests(HTTPFixture, unittest.TestCase):
    def setUp(self):
        self.start_server()

    def test_host_origin_and_token(self):
        before = self.server.store.list()
        self.assertEqual(self.request("GET", "/", headers={"Host": "evil.example"})[0], 403)
        self.assertEqual(self.request("POST", "/create", {"csrf": TOKEN}, {"Origin": "http://evil.example"})[0], 403)
        self.assertEqual(self.request("POST", "/create", {"csrf": "bad"})[0], 403)
        self.assertEqual(self.server.store.list(), before)

    def test_escape_and_headers(self):
        data = dict(csrf=TOKEN, submission="escape", subject='<script>alert("x")</script>', customer="Example", body="<b>text</b>")
        status, _, headers = self.request("POST", "/create", data)
        self.assertEqual(status, 303)
        status, body, headers = self.request("GET", headers["Location"])
        self.assertNotIn('<script>alert', body)
        self.assertIn("&lt;script&gt;", body)
        self.assertIn("default-src 'none'", headers["Content-Security-Policy"])

    def test_oversized_and_recovery(self):
        self.assertEqual(self.request("POST", "/create", {"body": "x" * 66000})[0], 413)
        self.assertEqual(self.request("GET", "/")[0], 200)
