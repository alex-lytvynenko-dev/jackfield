"""This Mac as the analyzer, without an Ethernet port or administrator rights: tests/mac_net.py has the real thing.
Run: python3 -m unittest discover tests"""
import contextlib
import json
import os
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

if sys.platform == "win32":
    raise unittest.SkipTest("there is no direct connection on Windows yet")

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT / "agent"), str(ROOT / "center"), str(ROOT / "tests")]
from jackfield import link                              # noqa: E402
from jackfield.__main__ import App                      # noqa: E402
from jackfield_agent import macport, packets as pk      # noqa: E402

PORTS = """
Hardware Port: Ethernet Adapter (en4)
Device: en4
Ethernet Address: 02:00:00:00:00:04

Hardware Port: USB 10/100/1000 LAN
Device: en7
Ethernet Address: 02:00:00:00:00:07

Hardware Port: Thunderbolt Bridge
Device: bridge0
Ethernet Address: 02:00:00:00:00:08

Hardware Port: Wi-Fi
Device: en0
Ethernet Address: 02:00:00:00:00:00

Hardware Port: Thunderbolt 1
Device: en1
Ethernet Address: 02:00:00:00:00:01

Hardware Port: Thunderbolt Ethernet Slot 1
Device: en9
Ethernet Address: 02:00:00:00:00:09

Hardware Port: iPhone USB
Device: en8
Ethernet Address: 02:00:00:00:00:0a

VLAN Configurations
===================
"""
SERVICES = """An asterisk (*) denotes that a network service is disabled.
(1) USB 10/100/1000 LAN
(Hardware Port: USB 10/100/1000 LAN, Device: en7)

(*) Old (home) LAN
(Hardware Port: USB 10/100/1000 LAN, Device: en7)

(2) Wi-Fi
(Hardware Port: Wi-Fi, Device: en0)

(3) Some VPN
(Hardware Port: com.example.vpn, Device: )
"""


class Port(unittest.TestCase):
    """macport.py, the part that runs as root."""

    def test_ports_for_a_cable(self):
        self.assertEqual(macport.parse_ports(PORTS), {"en7": "USB 10/100/1000 LAN", "en9": "Thunderbolt Ethernet Slot 1"})

    def test_services_that_are_on(self):
        self.assertEqual(macport.parse_services(SERVICES, "en7"), ["USB 10/100/1000 LAN"])
        self.assertEqual(macport.parse_services(SERVICES, "en9"), [])

    def test_the_only_connection_is_not_taken(self):
        wifi, cable, vpn = ("default  10.0.0.1  UGScg  en0  \n", "default  10.1.0.1  UGScIg  en7  \n", "default  link#29  UCSg  utun5  \n")
        self.assertFalse(macport.only_way_out(wifi + cable, "en7"))
        self.assertFalse(macport.only_way_out(vpn, "en7"))
        self.assertTrue(macport.only_way_out(vpn + cable, "en7"))

    def test_frames_of_one_read(self):
        def packed(data):
            return (struct.pack("=IIIIH", 0, 0, len(data), len(data), 18) + data).ljust((18 + len(data) + 3) & ~3, b"\0")
        frames = [b"a" * 60, b"b" * 61, b"c" * 1514]
        self.assertEqual(list(macport.split_frames(b"".join(map(packed, frames)))), frames)
        self.assertEqual(list(macport.split_frames(b"\0" * 40)), [])

    def test_services_are_switched_on_again(self):
        with tempfile.TemporaryDirectory() as d:
            done, works = [], [False]

            def run(*args):
                if args[1] == "-listnetworkserviceorder":
                    return SERVICES
                done.append(args[2:])
                if args[3] == "on" and not works[0]:
                    raise OSError("not now")
            with mock.patch.object(macport, "NOTE", d + "/x/note.json"), mock.patch.object(macport, "run", run), mock.patch("builtins.print"):
                macport.take("en7")
                macport.give_back()
                self.assertTrue(os.path.exists(macport.NOTE))       # it failed, so it is tried again later
                works[0] = True
                macport.give_back()
                self.assertFalse(os.path.exists(macport.NOTE))
                macport.give_back()
            self.assertEqual(done, [("USB 10/100/1000 LAN", "off"), ("USB 10/100/1000 LAN", "on"), ("USB 10/100/1000 LAN", "on")])

    def test_lending(self):
        """The port is lent while the connection lasts, to one at a time. A socket stands in for BPF."""
        with tempfile.TemporaryDirectory(dir="/tmp") as d:
            log, path = [], d + "/s"
            here, cable = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
            header = lambda data: struct.pack("=IIIIH", 0, 0, len(data), len(data), 18) + data
            for name, new in {"take": lambda p: log.append("take " + p), "give_back": lambda: log.append("back"), "keep_up": lambda p: None,
                              "run": lambda *a: "", "open_frames": lambda p: (os.dup(here.fileno()), 4096)}.items():
                p = mock.patch.object(macport, name, new)
                p.start()
                self.addCleanup(p.stop)
            umask = os.umask(0o022)
            self.addCleanup(os.umask, umask)
            threading.Thread(target=macport.serve, args=(os.getuid(), path, lambda: {"en7": "x"}), daemon=True).start()

            def ask(port):
                s = socket.socket(socket.AF_UNIX)
                for _ in range(100):
                    try:
                        s.connect(path)
                        break
                    except OSError:
                        time.sleep(0.02)
                s.settimeout(5)
                with contextlib.suppress(BrokenPipeError):      # as in mac.py: "busy" is said at once
                    s.sendall(json.dumps({"port": port}).encode() + b"\n")
                said, handles, _, _ = socket.recv_fds(s, 1000, 1)
                if handles:
                    s.sendall(b"got it\n")
                return s, json.loads(said), handles
            s, said, handles = ask("en0")
            self.assertEqual((said, handles), ({"error": "no such port"}, []))
            s.close()
            self.assertEqual(os.stat(path).st_mode & 0o77, 0)
            first, said, handles = ask("en7")
            self.assertEqual(said, {"ok": True})
            frames = socket.socket(fileno=handles[0])
            frames.settimeout(5)
            cable.send(header(b"from the device".ljust(60)))
            self.assertEqual(frames.recv(2000), b"from the device".ljust(60))
            frames.send(b"to the device")
            cable.settimeout(5)
            self.assertEqual(cable.recv(2000), b"to the device")
            other, said, _ = ask("en7")
            self.assertEqual(said, {"error": "busy"})
            other.close()
            self.assertEqual(log, ["back", "take en7"])
            first.close()
            for _ in range(100):
                if len(log) == 3:
                    break
                time.sleep(0.02)
            self.assertEqual(log, ["back", "take en7", "back"])
            for x in (frames, here, cable):
                x.close()


@unittest.skipUnless(sys.platform == "darwin", "macOS only")
class Mac(unittest.TestCase):
    def test_facts_from_the_tools_of_macos(self):
        from jackfield_agent import mac
        speeds = {"\tmedia: autoselect (1000baseT <full-duplex,flow-control>)": "1000 Mb/s full duplex", "\tmedia: autoselect (100baseTX <half-duplex>)": "100 Mb/s half duplex",
                  "\tmedia: autoselect (10Gbase-T <full-duplex>)": "10000 Mb/s full duplex", "\tmedia: autoselect (2500Base-T <full-duplex>)": "2500 Mb/s full duplex", "\tmedia: autoselect (none)": None}
        for text, speed in speeds.items():
            self.assertEqual(mac.parse_speed(text), speed)
        routes = "default  link#29  UCSg  utun5\ndefault  10.1.0.1  UGSc  en7\ndefault  10.0.0.1  UGScIg  en0\n"
        self.assertEqual((mac.parse_uplink(routes, "en7"), mac.parse_uplink("", "en7")), (("en0", "10.0.0.1"), (None, None)))
        self.assertEqual(mac.full_mac("0:1b:2:a:ff:9"), "00:1b:02:0a:ff:09")

    def test_choice_of_the_port(self):
        from jackfield_agent import mac
        with mock.patch.object(macport, "ethernet_ports", lambda: {"en7": "a", "en9": "b"}), mock.patch.object(mac, "carrier", lambda p: p == "en9"):
            self.assertEqual((mac.choose(), mac.choose("en7")), ("en9", "en7"))
            with self.assertRaises(mac.Unavailable):
                mac.choose("en5")

    def test_from_the_cable_to_the_events(self):
        """The analyzer as the control center starts it. This test plays macport.py and a device with a web server."""
        import asyncio
        from fake_device import DEV, IP, Device
        with tempfile.TemporaryDirectory(dir="/tmp") as d:
            listener = socket.socket(socket.AF_UNIX)
            listener.bind(d + "/port")
            listener.listen(1)
            Path(d, "cable").touch()
            start = f"""
import os, sys
from jackfield_agent import agent, mac, macport
macport.ethernet_ports = lambda: {{"en77": "test"}}
mac.Namespace.path = {d + "/port"!r}
mac.carrier = lambda p: os.path.exists({d + "/cable"!r})
mac.links = lambda: {{"en77": {{"index": 1, "mac": "02:00:00:00:00:01", "removed": False, "carrier": mac.carrier("en77")}}}}
mac.speed = lambda p: "1000 Mb/s full duplex"
mac.uplink_facts = lambda p: {{}}
sys.argv = ["x", "local", "--state", {d + "/state"!r}, "--socket", {d + "/run/agent.sock"!r}]
agent.main()"""
            p = subprocess.Popen([sys.executable, "-c", start], cwd=ROOT / "agent", stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            lease, _ = listener.accept()
            self.assertEqual(json.loads(lease.recv(1000)), {"port": "en77"})
            cable, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
            for s in (cable, theirs):
                s.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1 << 20)
                s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 20)
            socket.send_fds(lease, [b'{"ok": true}\n'], [theirs.fileno()])
            self.assertEqual(lease.recv(100), b"got it\n")
            theirs.close()
            events = []

            async def play():
                loop, device = asyncio.get_running_loop(), Device()
                device.wire.feed = cable.send
                device.services[80] = lambda got: b"HTTP/1.1 200 OK\r\nServer: Cam\r\n\r\n<title>Garden</title>" if got.endswith(b"\r\n\r\n") else None
                device.services[8729] = lambda got: got[::-1] if got.endswith(b"!") else None
                cable.setblocking(False)
                loop.add_reader(cable, lambda: device.receive(cable.recv(65535)))
                cable.send(pk.arp(1, DEV, IP, "00:00:00:00:00:00", "192.168.50.1"))

                def read():
                    for line in p.stdout:
                        events.append(json.loads(line))
                threading.Thread(target=read, daemon=True).start()

                async def until(test):
                    for _ in range(400):
                        if found := next((e for e in list(events) if test(e)), None):
                            return found
                        await asyncio.sleep(0.05)
                    self.fail(f"did not happen: {events}")
                found = (await until(lambda e: e["type"] == "findings" and (e["primary"] or {}).get("web")))["primary"]
                self.assertEqual((found["mac"], found["ip"], found["web"]["80"]), (DEV, IP, {"server": "Cam", "title": "Garden"}))
                # a connection of the control center to the device, as for a MikroTik
                c = await asyncio.create_subprocess_exec(sys.executable, "-m", "jackfield_agent", "connect", IP, "8729", "--socket", d + "/run/agent.sock",
                                                         cwd=ROOT / "agent", stdin=subprocess.PIPE, stdout=subprocess.PIPE)
                self.assertEqual(json.loads(await c.stdout.readline()), {"mac": "02:00:00:00:00:01"})
                c.stdin.write(b"hello!")
                self.assertEqual(await c.stdout.readexactly(6), b"!olleh")
                c.kill()
                await c.wait()
                os.unlink(d + "/cable")
                await until(lambda e: e["type"] == "link_down")
            asyncio.run(play())
            self.assertEqual(events[0]["type"], "hello")
            p.stdin.close()
            self.assertEqual(p.wait(10), 0)
            self.assertEqual(lease.recv(10), b"")       # the port is given back
            p.stdout.close()
            for s in (lease, listener, cable):
                s.close()


class Choice(unittest.TestCase):
    """The control center with a Pi or this Mac."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.app = App(self.dir.name)
        self.s = self.app.store
        self.addCleanup(self.dir.cleanup)
        self.addCleanup(self.s.db.close)
        for p in (mock.patch.dict(os.environ), mock.patch("jackfield.ai.read_key", return_value=None),      # never the real Keychain
                  mock.patch("jackfield.ai.save_key"), mock.patch("jackfield.ai.delete_key")):
            p.start()
            self.addCleanup(p.stop)
        os.environ.pop("JACKFIELD_AGENT_COMMAND", None)

    def setup_with(self, **new):
        self.app.save_setup({**self.app.setup(), **new})

    def test_a_pi_is_the_usual_probe(self):
        argv, folder = link.agent_command(self.s, "stream --since 0 --epoch none")
        self.assertEqual((argv[0], argv[-2], folder, self.app.state()["link"]["here"]), ("ssh", link.PI_HOST, None, False))

    def test_this_mac_as_the_probe(self):
        self.setup_with(probe="mac", mac_port="en7")
        argv, folder = link.agent_command(self.s, "stream --since 4 --epoch ab")
        self.assertEqual((argv[1:4], argv[4:8], folder), (["-m", "jackfield_agent", "local"], ["--since", "4", "--epoch", "ab"], link.AGENT))
        self.assertEqual(argv[argv.index("--port") + 1], "en7")
        self.assertLess(len(argv[argv.index("--socket") + 1]), 104)     # macOS allows no more
        relay, _ = link.agent_command(self.s, "connect 10.0.0.1 8729")
        self.assertEqual((relay[3:6], relay[-1]), (["connect", "10.0.0.1", "8729"], argv[-1]))
        self.assertTrue(self.app.state()["link"]["here"])
        self.setup_with(probe="pi")
        self.assertEqual(link.agent_command(self.s, "stream")[0][0], "ssh")
        self.assertEqual(self.app.setup()["mac_port"], "en7")

    def test_nonsense_is_refused(self):
        for bad in ({"probe": "x"}, {"probe": "mac", "mac_port": "en7; reboot"}):
            with self.assertRaises(ValueError):
                self.setup_with(**bad)

    def test_stop_and_start(self):
        self.setup_with(probe="mac")
        with mock.patch("jackfield.__main__.control") as control:
            self.app.post("/api/service", {"action": "stop"})
            self.assertTrue(self.app.link.paused)
            with mock.patch.object(self.app.link, "_session", side_effect=OSError("not reached")):
                self.app.link.start()
                for _ in range(100):
                    if self.app.link.state == "stopped":
                        break
                    time.sleep(0.02)
                self.assertEqual(self.app.link.state, "stopped")
                self.app.post("/api/service", {"action": "start"})
                for _ in range(100):
                    if self.app.link.state == "offline":
                        break
                    time.sleep(0.02)
                self.assertEqual((self.app.link.state, self.app.link.detail), ("offline", "not reached"))
                self.app.post("/api/service", {"action": "stop"})       # ends the attempts
                time.sleep(0.1)
            control.assert_not_called()

    def test_setting_up_makes_it_the_probe(self):
        self.app.installed(link.THIS_MAC, False)
        self.assertEqual(link.probe_of(self.s), link.THIS_MAC)
        self.app.installed("pi.example", False)
        self.assertEqual(link.probe_of(self.s), "pi.example")

    def test_words_of_osascript(self):
        self.assertEqual(link.admin_error("170:391: execution error: No such thing. (1)"), "No such thing.")
        self.assertIn("cancelled", link.admin_error("0:10: execution error: User canceled. (-128)"))
        self.assertEqual(link.admin_error("The direct connection is ready."), "The direct connection is ready.")


if __name__ == "__main__":
    unittest.main()
