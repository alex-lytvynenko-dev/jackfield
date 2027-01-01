"""What differs between the systems: secrets, other programs, a port for one program only, the words on the page."""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest import mock

CENTER = Path(__file__).parents[1] / "center"
sys.path.insert(0, str(CENTER))
from jackfield import ai, link, pdf, system            # noqa: E402
from jackfield.__main__ import App, Handler, Server     # noqa: E402

WINDOWS = sys.platform == "win32"


@unittest.skipUnless(WINDOWS, "Windows only")
class CredentialManager(unittest.TestCase):
    def test_a_secret(self):
        name = f"test-{uuid.uuid4().hex}"
        self.addCleanup(system.forget_secret, name)
        self.assertIsNone(system.read_secret(name))
        for secret in ("sk-first", "x" * 500):
            self.assertTrue(system.save_secret(name, secret))
            self.assertEqual(system.read_secret(name), secret)
        system.forget_secret(name)
        self.assertIsNone(system.read_secret(name))
        system.forget_secret(name)

    def test_a_port_belongs_to_one_program(self):
        first = Server(("127.0.0.1", 0), Handler)
        self.addCleanup(first.server_close)
        with self.assertRaises(OSError):
            Server(first.server_address, Handler)
        with socket.socket() as other, self.assertRaises(OSError):
            other.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            other.bind(first.server_address)


class Programs(unittest.TestCase):
    def test_places_on_windows(self):
        with tempfile.TemporaryDirectory() as d:
            edge = os.path.join(d, r"Microsoft\Edge\Application\msedge.exe")
            os.makedirs(os.path.dirname(edge), exist_ok=True)
            Path(edge).touch()
            with mock.patch.dict(os.environ, {"ProgramFiles(x86)": d, "ProgramFiles": "", "ProgramW6432": "", "LOCALAPPDATA": ""}), mock.patch.object(system, "WINDOWS", True):
                self.assertEqual(system.browser(), edge)
                self.assertEqual(pdf.find_browser(), edge)

    def test_ukrainian_reaches_claude(self):
        """Whatever encoding the system prefers."""
        fake = "import json, sys; print(json.dumps({'result': sys.stdin.buffer.read().decode('utf-8')}))"
        run = subprocess.run
        with mock.patch.object(ai.system, "claude", return_value="claude"), \
                mock.patch.object(ai.subprocess, "run", lambda argv, **o: run([sys.executable, "-c", fake], **o)):
            self.assertEqual(ai.ask_claude({"model": ""}, "Принтер у вітальні", "system"), "Принтер у вітальні")

    def test_without_ssh(self):
        with tempfile.TemporaryDirectory() as d:
            app = App(d)
            try:
                with mock.patch.object(link.system, "ssh", return_value=os.path.join(d, "no-ssh")):
                    with self.assertRaisesRegex(ValueError, "ssh is missing"):
                        link.control("pi.example", "start")
            finally:
                app.store.db.close()

    def test_no_direct_connection_where_there_is_none(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(system, "DIRECT", False), mock.patch("jackfield.ai.read_key", return_value=""):
            app = App(d)
            try:
                app.store.set_setting("probe", "mac")       # from a database that came from a Mac
                setup = app.setup()
                self.assertEqual((setup["direct"], setup["probe"], setup["mac_ports"], link.probe_of(app.store)), (False, "pi", {}, link.PI_HOST))
                with self.assertRaises(ValueError):
                    app.save_setup({**setup, "probe": "mac"})
            finally:
                app.store.db.close()


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class Words(unittest.TestCase):
    def test_no_text_speaks_of_a_mac_on_windows(self):
        """Each text of the page in both languages, as it is shown on Windows."""
        script = f"""globalThis.document = {{ documentElement: {{ dataset: {{ system: "windows" }} }} }};
            const m = await import('{(CENTER / "jackfield/static/i18n.js").as_uri()}'), out = {{}};
            for (const lang of ["en", "uk"]) {{ m.setLang(lang); out[lang] = Object.values(m.texts).flatMap((t) => Object.keys(t)).map((k) => m.say(k)); }}
            console.log(JSON.stringify(out));"""
        shown = json.loads(subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, check=True, encoding="utf-8").stdout)
        for lang, texts in shown.items():
            for text in texts:
                self.assertNotRegex(text, r"\bMac\b|macOS|Keychain|[Вв]’яз\w+ ключів|\./jackfield|ssh-copy-id", lang)
        self.assertIn("The Credential Manager did not accept the key.", shown["en"])
        self.assertIn("The control center on this PC does not answer", shown["en"])
        self.assertIn("Центр керування на цьому ПК не відповідає", shown["uk"])


if __name__ == "__main__":
    unittest.main()
