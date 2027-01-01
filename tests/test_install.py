"""The installer for the Pi, with a stand-in for ssh that notes what it is asked to run."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

AGENT = Path(__file__).parents[1] / "agent"
sys.path.insert(0, str(AGENT))
import install      # noqa: E402


class Install(unittest.TestCase):
    def run_with(self, *arguments, port=b"eth0\n", codes=(0, 0)):
        calls, codes = [], iter(codes)

        def ssh(argv, **options):
            calls.append((argv, options))
            return subprocess.CompletedProcess(argv, next(codes), stdout=port)
        out = io.StringIO()
        with mock.patch.object(install.subprocess, "run", ssh), mock.patch.object(sys, "argv", ["install.py", *arguments]), contextlib.redirect_stdout(out):
            try:
                install.main()
                code = 0
            except SystemExit as e:
                code = e.code or 0
        return code, calls, out.getvalue()

    def test_install(self):
        code, calls, said = self.run_with("user@pi.example")
        self.assertEqual((code, len(calls)), (0, 2))
        self.assertIn("Installing for port eth0", said)
        argv, options = calls[1]
        self.assertEqual(argv[-2], "user@pi.example")
        self.assertIn("s/@PORT@/eth0/", argv[-1])
        self.assertNotIn("@THE_PORT@", argv[-1])
        self.assertLess(len(subprocess.list2cmdline(argv)), 32000)      # Windows allows no more
        with tarfile.open(fileobj=io.BytesIO(options["input"])) as tar:
            files = {m.name: tar.extractfile(m).read() for m in tar if m.isfile()}
        self.assertEqual(set(files), {"jackfield-agent.service", *(f"jackfield_agent/{p.name}" for p in (AGENT / "jackfield_agent").glob("*.py"))})
        self.assertFalse([n for n, data in files.items() if b"\r" in data])

    def test_what_stops_it(self):
        self.assertEqual(self.run_with("pi", codes=(7,))[0], 7)
        self.assertEqual(self.run_with("pi", port=b"eth0; reboot")[0], "Unexpected port name.")
        self.assertEqual(self.run_with("-oProxyCommand=x")[1], [])
        self.assertIn("usage", self.run_with("pi", "delete")[0])

    def test_remove(self):
        code, calls, said = self.run_with("pi", "remove")
        self.assertEqual((code, len(calls)), (0, 1))
        self.assertIn("systemctl disable --now", calls[0][0][-1])
        self.assertIn("Removed.", said)

    def test_scripts_reach_the_shell_of_the_pi_unharmed(self):
        """Windows joins the arguments of a program into one line, which has to come apart again as it was."""
        script = install.INSTALL + install.CHECK + install.REMOVE
        got = subprocess.run([sys.executable, "-c", "import json, sys; print(json.dumps(sys.argv[1]))", script], capture_output=True, check=True).stdout
        self.assertEqual(json.loads(got), script)

    def test_line_ends_of_windows_are_undone(self):
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(d + "/jackfield_agent")
            for name in ("jackfield_agent/a.py", "jackfield-agent.service"):
                Path(d, name).write_bytes(b"a\r\nb\r\n")
            with mock.patch.object(install, "HERE", Path(d)), tarfile.open(fileobj=io.BytesIO(install.parcel())) as tar:
                self.assertEqual(tar.extractfile("jackfield_agent/a.py").read(), b"a\nb\n")


if __name__ == "__main__":
    unittest.main()
