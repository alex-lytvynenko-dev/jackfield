"""Both HTTP providers against a stand-in server; no key and no network needed."""
import json
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[1] / "center"))
from jackfield import ai                    # noqa: E402

ANSWER = '{"name": "TV", "type": "tv", "confidence": "high"}'


class Fake(BaseHTTPRequestHandler):
    seen = None

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Fake.seen = (self.path, dict(self.headers), body)
        bad = body["model"] == "missing"
        out = {"error": {"message": "no such model"}} if bad else \
            {"content": [{"type": "text", "text": ANSWER}]} if self.path == "/v1/messages" else \
            {"choices": [{"message": {"content": ANSWER}}]}
        raw = json.dumps(out).encode()
        self.send_response(404 if bad else 200)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class Providers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), Fake)
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_openai_compatible_without_key(self):
        with mock.patch.object(ai, "read_key", return_value=""):
            r = ai.parse(ai.ask_openai({"model": "m", "url": self.url + "/v1"}, "data", ai.SYSTEM, ai.SCHEMA))
        self.assertEqual((r["type"], Fake.seen[0]), ("tv", "/v1/chat/completions"))
        self.assertNotIn("Authorization", Fake.seen[1])

    def test_anthropic(self):
        with mock.patch.object(ai, "read_key", return_value="test-key"):
            r = ai.parse(ai.ask_anthropic({"model": "m", "url": self.url}, "data", ai.SYSTEM, ai.SCHEMA))
        self.assertEqual((r["name"], Fake.seen[2]["model"]), ("TV", "m"))

    def test_error_text_reaches_the_user(self):
        with mock.patch.object(ai, "read_key", return_value=""), self.assertRaisesRegex(ai.AIError, "no such model"):
            ai.parse(ai.ask_openai({"model": "missing", "url": self.url + "/v1"}, "data", ai.SYSTEM, ai.SCHEMA))


if __name__ == "__main__":
    unittest.main()
