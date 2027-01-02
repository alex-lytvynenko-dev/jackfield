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


@unittest.skipUnless(system.LINUX, "Linux only")
class Keyring(unittest.TestCase):
    """secret-tool is played by a script, so that no test touches a real keyring."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        env = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": folder.name, "PATH": folder.name + ":/usr/bin:/bin", "KEPT": folder.name + "/kept"})
        env.start()
        self.addCleanup(env.stop)
        vault = mock.patch.object(system, "_vault", system._Keyring())
        vault.start()
        self.addCleanup(vault.stop)

    def tool(self, script):
        (self.folder / "secret-tool").write_text("#!/bin/sh\n" + script)
        (self.folder / "secret-tool").chmod(0o755)

    def round(self):
        for secret in ("sk-first", "sk-second"):
            self.assertTrue(system.save_secret("key", secret))
            self.assertEqual(system.read_secret("key"), secret)

    def test_with_a_keyring(self):
        self.tool('case $1 in store) cat > "$KEPT";; lookup) cat "$KEPT";; clear) rm "$KEPT";; esac')
        self.round()
        self.assertIsNone(system.secrets_file())
        self.assertFalse((self.folder / "jackfield").exists())
        system.forget_secret("key")
        self.assertIsNone(system.read_secret("key"))

    def test_without_one(self):
        self.tool("echo no keyring >&2; exit 1")
        self.assertIsNone(system.read_secret("key"))
        self.round()
        file = Path(system.secrets_file())
        self.assertEqual(file.stat().st_mode & 0o777, 0o600)
        system.forget_secret("key")
        self.assertIsNone(system.read_secret("key"))
        self.assertIsNone(system.secrets_file())

    def test_a_keyring_that_arrives_later_takes_over(self):
        self.tool("exit 1")
        self.round()
        self.tool('case $1 in store) cat > "$KEPT";; lookup) cat "$KEPT";; esac')
        self.round()
        self.assertIsNone(system.secrets_file())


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
    def shown(self, name):
        """Each text of the page in both languages, as it is shown on that system."""
        script = f"""globalThis.document = {{ documentElement: {{ dataset: {{ system: "{name}" }} }} }};
            const m = await import('{(CENTER / "jackfield/static/i18n.js").as_uri()}'), out = {{}};
            for (const lang of ["en", "uk"]) {{ m.setLang(lang); out[lang] = Object.values(m.texts).flatMap((t) => Object.keys(t)).map((k) => m.say(k)); }}
            console.log(JSON.stringify(out));"""
        shown = json.loads(subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, check=True, encoding="utf-8").stdout)
        for lang, texts in shown.items():
            for text in texts:
                self.assertNotRegex(text, r"\bMac\b|macOS|Keychain|[Вв]’яз\w+ ключів", lang)
        self.assertIn("Центр керування на цьому ПК не відповідає", shown["uk"])
        return shown

    def test_no_text_speaks_of_a_mac_on_windows(self):
        shown = self.shown("windows")
        for text in shown["en"] + shown["uk"]:
            self.assertNotRegex(text, r"\./jackfield|ssh-copy-id")
        self.assertIn("The Credential Manager did not accept the key.", shown["en"])

    def test_nor_on_linux(self):
        shown = self.shown("linux")
        self.assertIn("The password store did not accept the key.", shown["en"])
        self.assertIn("Сховище паролів не прийняло ключ.", shown["uk"])
        self.assertIn("Linux не передав порт Ethernet.", shown["uk"])


if __name__ == "__main__":
    unittest.main()
