"""Jackfield on Linux without a terminal, and what Setup says before it asks for a password."""
import os
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "center"))
if not sys.platform.startswith("linux"):
    raise unittest.SkipTest("Linux only")
from jackfield import background, link, updates    # noqa: E402

# Keeps in a file what is enabled, like systemd.
SYSTEMCTL = """#!/bin/sh
echo "$*" >> "$LOG"
case $2 in enable) touch "$LOG.on";; disable) rm -f "$LOG.on";; is-enabled) test -e "$LOG.on";; esac
"""


class Background(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        env = mock.patch.dict(os.environ, {"PATH": f"{self.folder}:/usr/bin:/bin", "XDG_CONFIG_HOME": folder.name, "LOG": folder.name + "/log"})
        env.start()
        self.addCleanup(env.stop)
        (self.folder / "systemctl").write_text(SYSTEMCTL)
        (self.folder / "systemctl").chmod(0o755)

    def test_start_at_login(self):
        self.assertIs(background.at_login(), False)
        background.start_at_login(True)
        self.assertIs(background.at_login(), True)
        unit = (self.folder / "systemd/user/jackfield.service").read_text()
        self.assertIn(f'ExecStart=/bin/sh "{ROOT / "jackfield"}" --no-browser\n', unit)
        background.start_at_login(False)
        self.assertIs(background.at_login(), False)

    def test_where_there_is_no_systemd(self):
        (self.folder / "systemctl").write_text("#!/bin/sh\nexit 1\n")
        self.assertIsNone(background.at_login())
        self.assertFalse(background.start(1))
        with self.assertRaises(ValueError):
            background.start_at_login(True)

    def test_one_that_runs_already_is_shown(self):
        with mock.patch.object(background, "answers", return_value=True):
            self.assertTrue(background.start(1))
        self.assertFalse((self.folder / "log").exists())

    def test_a_folder_with_unusual_characters(self):
        self.assertEqual(background.quoted('/a b/50%/"$x"'), '"/a b/50%%/\\"$$x\\""')


class Obstacles(unittest.TestCase):
    def found(self, only="[]", python="3 12", systemd=True):
        def run(argv, **_):
            return subprocess.CompletedProcess(argv, 0, python if argv[0] == "/usr/bin/python3" and "-I" in argv else only, "")
        with mock.patch.object(link.subprocess, "run", run), mock.patch.object(link.os.path, "isdir", return_value=systemd):
            return link.obstacles()

    def test_none(self):
        self.assertEqual(self.found(), {"only": [], "lacks": None})

    def test_an_old_python(self):
        self.assertIn("Python 3.11", self.found(python="3 10")["lacks"])
        self.assertIn("Python 3.11", self.found(python="")["lacks"])

    def test_no_systemd(self):
        self.assertIn("systemd", self.found(systemd=False)["lacks"])

    def test_the_only_connection(self):
        self.assertEqual(self.found('["eth7"]')["only"], ["eth7"])

    def test_this_computer(self):
        self.assertIsInstance(link.obstacles()["only"], list)


class NoRelease(unittest.TestCase):
    def test_it_is_no_failure(self):
        def answer(code):
            return mock.patch.object(updates.urllib.request, "urlopen", side_effect=urllib.error.HTTPError("", code, "", None, None))
        with answer(404):
            updates.Updates(mock.Mock()).look()
        with answer(500), self.assertRaises(OSError):
            updates.Updates(mock.Mock()).look()


if __name__ == "__main__":
    unittest.main()
