"""The demo: an invented network that never touches a Pi or the Keychain."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "center"))
from jackfield import demo                  # noqa: E402
from jackfield.__main__ import App          # noqa: E402


class Demo(unittest.TestCase):
    def test_network_is_complete(self):
        with tempfile.TemporaryDirectory() as folder:
            app = App(folder, demo=True)
            demo.fill(app.store)
            devices = app.store.devices()
            self.assertTrue(all(d["name"] or d["guess"] for d in devices))
            self.assertTrue(all(any(p["peer_id"] for p in d["port_list"]) or d["uplink_id"] for d in devices))
            for path in ("/api/setup", "/api/install", "/api/service", "/api/router/3/login"):
                with self.assertRaisesRegex(ValueError, "demo"):
                    app.post(path, {})
            app.store.db.close()
