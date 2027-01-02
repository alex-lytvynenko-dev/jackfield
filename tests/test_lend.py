"""This computer's own Ethernet port on Linux: who gets it, and when not. The port itself is played here; tests/linux_net.py has real ones."""
import contextlib
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT / "agent"), str(ROOT / "center")]
if sys.platform.startswith("linux"):
    from jackfield import link, system                      # noqa: E402
    from jackfield_agent import lend, netif                 # noqa: E402
    from jackfield_agent.mac import NOT_SET_UP, REASONS     # noqa: E402
else:
    raise unittest.SkipTest("Linux only")

ASK = {"port": "", "since": 0, "epoch": "none"}


class Lending(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def ask(self, line, ports=None, ways=""):
        """What the half that runs as root answers, and the port it takes."""
        here, there = socket.socketpair()
        taken = []

        async def work(port, *_, lent):
            taken.append(port)
        with here, there, mock.patch.object(netif, "ethernet_ports", return_value={"eth7": "Ethernet", "eth8": "Ethernet"} if ports is None else ports), \
                mock.patch.object(netif, "links", return_value={"eth7": {"carrier": False}, "eth8": {"carrier": True}}), \
                mock.patch.object(netif, "run", side_effect=lambda *a: ways if "-4" in a else ""), mock.patch.object(lend.time, "sleep"), \
                mock.patch.object(netif, "_has", side_effect=lambda port, what: what == "device" and port in ("eth7", "eth8", "wlan0")), \
                mock.patch("jackfield_agent.agent.work", work), contextlib.redirect_stderr(io.StringIO()):
            here.sendall((line if isinstance(line, str) else json.dumps(line)).encode() + b"\n")
            lend.main(os.getuid(), self.folder, there, self.folder)
            here.settimeout(0.05)
            try:
                answer = json.loads(here.recv(1000))["error"]
            except socket.timeout:     # its name before Python 3.10
                answer = None
        return taken, answer

    def test_the_port_with_a_cable(self):
        self.assertEqual(self.ask(ASK), (["eth8"], None))

    def test_the_port_from_setup(self):
        self.assertEqual(self.ask({**ASK, "port": "eth7"}), (["eth7"], None))

    def test_no_port(self):
        self.assertEqual(self.ask(ASK, ports={}), ([], "no such port"))
        self.assertEqual(self.ask({**ASK, "port": "eth9"}), ([], "no such port"))

    def test_never_the_only_way_out(self):
        for ways in ("default via 192.0.2.1 dev eth8", "default dev tun0\ndefault via 192.0.2.1 dev eth8"):
            self.assertEqual(self.ask({**ASK, "port": "eth8"}, ways=ways), ([], "only way out"))
            self.assertEqual(self.ask(ASK, ports={"eth8": "Ethernet"}, ways=ways), ([], "only way out"))
            self.assertEqual(self.ask(ASK, ways=ways), (["eth7"], None))        # the other one is free
        self.assertEqual(self.ask(ASK, ways="default via 192.0.2.1 dev eth8\ndefault via 198.51.100.1 dev wlan0"), (["eth8"], None))

    def test_nonsense(self):
        for line in ("", "nonsense", "[]", {}, {**ASK, "port": "../x"}, {**ASK, "port": "x" * 16}, {**ASK, "since": "0"}, {**ASK, "epoch": 1}, "x" * 2000):
            with self.subTest(line):
                self.assertEqual(self.ask(line), ([], "failed"))

    def test_one_at_a_time(self):
        lock = lend.alone(self.folder)
        with self.assertRaisesRegex(lend.Unavailable, "busy"):
            lend.alone(self.folder, patience=0)
        os.close(lock)
        os.close(lend.alone(self.folder))


class Streaming(unittest.TestCase):
    """The half that the control center runs."""

    def run_it(self, answer, door=None):
        with tempfile.TemporaryDirectory() as folder, socket.socket(socket.AF_UNIX) as server:
            path, asked = os.path.join(folder, "door"), []
            server.bind(path)
            server.listen()

            def serve():
                c, _ = server.accept()
                with c, c.makefile("rb") as f:
                    asked.append(json.loads(f.readline()))
                    c.sendall(answer)
                    if b"error" not in answer:
                        asked.append(json.loads(f.readline()))
            threading.Thread(target=serve, daemon=True).start()
            p = subprocess.run([sys.executable, "-c", f"from jackfield_agent import lend; lend.stream('eth7', 3, 'ab', {door or path!r})"], cwd=ROOT / "agent",
                               input=b'{"command": "again"}\n', capture_output=True, timeout=20)
        return p.returncode, p.stdout, p.stderr.decode().strip(), asked

    def test_events_and_commands(self):
        self.assertEqual(self.run_it(b'{"type": "hello"}\n'),
                         (0, b'{"type": "hello"}\n', "", [{"port": "eth7", "since": 3, "epoch": "ab"}, {"command": "again"}]))

    def test_errors_in_words(self):
        for code, text in REASONS.items():
            self.assertEqual(self.run_it(json.dumps({"error": code}).encode() + b"\n")[:3], (1, b"", text))

    def test_not_set_up(self):
        self.assertEqual(self.run_it(b"", "/nowhere/door")[:3], (1, b"", NOT_SET_UP))


class SettingUp(unittest.TestCase):
    def run_it(self, pkexec):
        with tempfile.TemporaryDirectory() as folder:
            if pkexec:
                Path(folder, "pkexec").write_text("#!/bin/sh\n" + pkexec)
                Path(folder, "pkexec").chmod(0o755)
            store = mock.MagicMock()
            installer = link.Installer(store, mock.Mock())
            installer.job = {"output": ""}
            with mock.patch.dict(os.environ, {"PATH": folder}):
                installer._run(link.THIS_MAC, False)
        return installer.job["ok"], installer.job["output"]

    def test_the_password_dialog(self):
        self.assertEqual(self.run_it('echo "$2" "$3" "$4"'), (True, f"{link.AGENT / 'install-linux.sh'} {os.getuid()} install\n"))
        self.assertEqual(self.run_it("exit 126"), (False, link.PKEXEC[126] + "\n"))
        self.assertEqual(self.run_it(None), (False, link.PKEXEC[127] + "\n"))

    def test_the_script_and_the_program_agree(self):
        script = (ROOT / "agent/install-linux.sh").read_text()
        self.assertEqual(system.PORT_HELPER, lend.DOOR)
        self.assertIn(f"ListenStream={lend.DOOR}\n", script)
        self.assertIn(f"RuntimeDirectory={os.path.basename(lend.FOLDER)}\n", script)


if __name__ == "__main__":
    unittest.main()
