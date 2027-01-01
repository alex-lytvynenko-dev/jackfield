"""Reading the address lists of a MikroTik, against tests/fake_mikrotik.py."""
import os
import shlex
import shutil
import ssl
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).parents[1] / "center"), str(Path(__file__).parent)]
from fake_mikrotik import Router                # noqa: E402
from jackfield import routers                  # noqa: E402
from jackfield.store import Store              # noqa: E402

REAL_THROUGH = routers.through_probe
MIKROTIK, WAN, GATEWAY, PHONE = "4c:5e:0c:10:20:42", "4c:5e:0c:10:20:41", "c0:74:ad:00:20:06", "c0:74:ad:00:20:07"
PI, LAPTOP, OTHER = "d8:3a:dd:00:40:01", "00:1b:21:00:00:54", "00:1b:21:00:00:55"


# What the agent does for "connect IP PORT": it says who it is, then passes everything on.
RELAY = """
import json, os, socket, sys, threading
s = socket.create_connection(("127.0.0.1", int(sys.argv[1])))
sys.stdout.buffer.write(json.dumps({"mac": "pi", "arguments": sys.argv[2:]}).encode() + b"\\n"); sys.stdout.buffer.flush()
def up():
    while data := os.read(0, 65536):
        s.sendall(data)
    s.shutdown(socket.SHUT_WR)
threading.Thread(target=up, daemon=True).start()
while data := s.recv(65536):
    sys.stdout.buffer.write(data); sys.stdout.buffer.flush()
"""


def through_agent(port):
    return mock.patch.dict(os.environ, JACKFIELD_AGENT_COMMAND=shlex.join([sys.executable, "-c", RELAY, str(port)]))


class Through(unittest.TestCase):
    """The connection that the agent passes on, without a router."""
    store = mock.Mock(setting=lambda key, default=None: default)

    def test_much_data_both_ways(self):
        listener, data = socket.create_server(("127.0.0.1", 0)), os.urandom(1 << 20)
        self.addCleanup(listener.close)

        def echo():
            s, _ = listener.accept()
            with s:
                while part := s.recv(65536):
                    s.sendall(part)
        threading.Thread(target=echo, daemon=True).start()

        def work(s, about):
            self.assertEqual((about["mac"], about["arguments"]), ("pi", ["connect", "10.0.0.1", "8729"]))
            threading.Thread(target=s.sendall, args=(data,), daemon=True).start()
            got = b""
            while len(got) < len(data):
                got += s.recv(65536)
            return got
        with through_agent(listener.getsockname()[1]):
            self.assertEqual(routers.through_probe(self.store, "10.0.0.1", work), data)

    def test_an_agent_that_ends(self):
        command = shlex.join([sys.executable, "-c", "import sys; sys.exit('cannot reach the agent: gone')"])
        with mock.patch.dict(os.environ, JACKFIELD_AGENT_COMMAND=command), self.assertRaisesRegex(routers.RouterError, "cannot reach the agent"):
            routers.through_probe(self.store, "10.0.0.1", lambda *_: None)


@unittest.skipUnless(shutil.which("openssl") and "LibreSSL" not in ssl.OPENSSL_VERSION, "needs openssl, and a Python that is built with it")
class Reading(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.router = Router()
        threading.Thread(target=cls.router.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.router.shutdown()
        cls.router.server_close()

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.s, self.seq, self.vault = Store(self.dir.name + "/t.db"), 0, {}
        self.link = mock.Mock(cable="aa")
        self.r = routers.Routers(self.s, self.link, (0, 0, 0))
        for p in (mock.patch.object(routers, "save_password", self.vault.__setitem__), mock.patch.object(routers, "read_password", self.vault.get),
                  mock.patch.object(routers, "forget_password", lambda a: self.vault.pop(a, None)), mock.patch.object(routers, "through_probe", self.through)):
            p.start()
            self.addCleanup(p.stop)
        self.box = self.found(MIKROTIK, "network", ip="10.20.30.49", neighbor={"mac": MIKROTIK, "chassis": MIKROTIK, "port": "bridge1/ether2"})
        self.s.add_port(self.box, {"number": 1, "label": "WAN", "mac": WAN})

    def tearDown(self):
        self.s.db.close()
        self.dir.cleanup()

    def through(self, store, ip, work):
        self.assertEqual(ip, "10.20.30.49")
        with socket.create_connection(self.router.server_address) as s:
            return work(s, {"mac": PI})

    def found(self, mac, kind="device", sid="aa", neighbor=None, **facts):
        self.seq += 1
        return self.s.apply({"seq": self.seq, "type": "findings", "session": sid, "time": 100.0 + self.seq, "kind": kind, "others": [],
                             "primary": {"mac": mac, **facts}, **({"neighbor": neighbor} if neighbor else {})}, "e1")

    def test_encrypted_through_the_agent(self):
        with through_agent(self.router.server_address[1]):
            found = REAL_THROUGH(self.s, "10.20.30.49", lambda s, about: routers.read_lists(s, "jackfield", "secret"))
        self.assertEqual(len(found["leases"]), 3)

    def read(self, password="secret"):
        self.s.set_router_login(self.box, "jackfield", "x")
        self.vault["x"] = password
        self.r.read(self.box)

    def test_known_devices_get_their_addresses(self):
        g = self.s.add_manual({"name": "Gateway", "mac": GATEWAY})
        self.s.add_port(g, {"number": 2, "label": "WAN", "mac": PHONE})
        lap = self.s.add_manual({"name": "Laptop", "mac": LAPTOP})
        self.read()
        self.assertEqual(self.s.device(g)["address"]["ip"], "10.20.30.53")
        self.assertEqual(self.s.device(lap)["address"]["ip"], "10.20.30.54")
        self.assertEqual(self.s.device(lap)["port_list"][0]["report"]["how"], "old lease")
        box = self.s.device(self.box)
        self.assertEqual((box["address"]["ip"], box["address"]["side"]), ("192.168.1.70", "wan"))
        self.assertNotIn("account", box["router"])

    def test_only_reads_and_leaves_out_itself(self):
        self.router.asked.clear()
        self.read()
        self.assertTrue(all(x == "/login" or x.endswith("/print") for x in self.router.asked))
        self.assertEqual([(e["mac"], e["port"]) for e in self.s.router(self.box)["entries"]],
                         [(PHONE, ""), (LAPTOP, ""), (OTHER, "5"), ("00:1d:aa:00:30:01", "1")])

    def test_typed_address_wins_and_newer_sighting_too(self):
        lap = self.s.add_manual({"name": "Laptop", "mac": LAPTOP, "main_ip": "10.0.0.9"})
        self.read()
        self.assertEqual(self.s.device(lap)["address"]["ip"], "10.0.0.9")
        self.s.edit(lap, {"main_ip": ""})
        self.seq = int(time.time())
        self.found(LAPTOP, sid="bb", ip="10.20.30.60")
        self.assertEqual(self.s.device(lap)["address"]["ip"], "10.20.30.60")

    def test_unknown_entry_becomes_the_device_at_that_port(self):
        self.read()
        lap = self.s.add_manual({"name": "Desk", "ports": "2"})
        five = self.s.add_port(self.box, {"number": 5})
        second = self.s.device(lap)["port_list"][1]["id"]
        self.s.connect(five, lap, second)
        self.s.assign(self.box, OTHER, lap)
        d = self.s.device(lap)
        self.assertEqual((d["mac"], d["port_list"][1]["mac"], d["address"]["ip"], len(d["port_list"])), (OTHER, OTHER, "10.20.30.55", 2))
        with self.assertRaises(ValueError):
            self.s.assign(self.box, OTHER, "new")
        self.s.edit(lap, {"mac": ""})
        self.assertEqual(self.s.device(lap)["address"]["ip"], "")

    def test_mac_typed_in_at_a_port(self):
        self.read()
        pc = self.s.add_manual({"name": "PC", "ports": "2"})
        one, two = (p["id"] for p in self.s.device(pc)["port_list"])
        self.s.edit_port(two, {"mac": OTHER.upper()})
        d = self.s.device(pc)
        self.assertEqual((d["mac"], d["address"]["ip"], [p["mac"] for p in d["port_list"]]), (OTHER, "10.20.30.55", [None, OTHER]))
        for port, mac in ((one, OTHER), (one, MIKROTIK), (one, "12:34")):
            with self.assertRaises(ValueError):
                self.s.edit_port(port, {"mac": mac})
        self.s.edit_port(two, {"mac": ""})
        d = self.s.device(pc)
        self.assertEqual((d["mac"], d["address"]["ip"]), (None, ""))
        # Typed in for the device, it goes to the port that is cabled to the router.
        five = self.s.add_port(self.box, {"number": 5})
        self.s.connect(five, pc, two)
        self.s.edit(pc, {"mac": OTHER})
        self.assertEqual([p["mac"] for p in self.s.device(pc)["port_list"]], [None, OTHER])

    def test_recorded_mac_can_be_corrected(self):
        port = next(p["id"] for p in self.s.device(self.box)["port_list"] if p["mac"] == MIKROTIK)
        self.s.edit_port(port, {"mac": "4c-5e-0c-10-20-99"})
        d = self.s.device(self.box)
        self.assertEqual((d["mac"], len(d["port_list"])), ("4c:5e:0c:10:20:99", 2))
        self.assertEqual(self.found("4c:5e:0c:10:20:99", "network", "cc", ip="10.20.30.49"), self.box)
        self.assertEqual((len(self.s.devices()), len(self.s.device(self.box)["port_list"])), (1, 2))

    def test_unknown_entry_becomes_a_new_device(self):
        self.read()
        five = self.s.add_port(self.box, {"number": 5})
        new = self.s.assign(self.box, OTHER, "new")
        self.assertEqual(self.s._port_row(self.s._port_row(five)["peer_id"])["device_id"], new)
        self.assertEqual(self.s.device(new)["address"]["ip"], "10.20.30.55")

    def test_wrong_password_is_tried_once(self):
        self.router.asked.clear()
        self.s.set_router_login(self.box, "jackfield", "x")
        self.vault["x"] = "wrong"
        for _ in range(3):
            self.r.notice(self.box)
            self.settled()
        self.assertEqual(self.router.asked, ["/login"])
        self.assertIn("refused", self.s.router(self.box)["error"])
        # A corrected login is tried at once, without plugging in again.
        self.r.save(self.box, "jackfield", "secret")
        self.settled()
        self.assertEqual((self.s.router(self.box)["error"], len(self.s.router(self.box)["entries"])), ("", 4))

    def settled(self):
        until = time.time() + 5
        while self.r.busy and time.time() < until:
            time.sleep(0.01)

    def test_nothing_without_a_login_or_from_the_wan_side(self):
        self.r.notice(self.box)
        self.assertFalse(self.r.busy)
        self.link.cable = None
        with self.assertRaises(ValueError):
            self.r.read(self.box)

    def test_devices_that_answer_the_pi(self):
        lap = self.s.add_manual({"name": "Laptop", "mac": LAPTOP})

        def swept(sid, *others):
            self.seq += 1
            self.s.apply({"seq": self.seq, "type": "findings", "session": sid, "time": 100.0 + self.seq, "kind": "network", "primary": {"mac": MIKROTIK, "ip": "10.20.30.49"},
                          "others": [{"mac": m, "ip": ip, "ips": {ip: "arp"}} for m, ip in others], "swept": {"network": "10.20.30.48/28", "time": 1}}, "e1")
        swept("bb", (LAPTOP, "10.20.30.54"), (OTHER, "10.20.30.55"), (WAN, "10.20.30.50"), ("00:1b:21:00:00:77", "8.8.8.8"))
        self.assertEqual(self.s.device(lap)["address"]["ip"], "10.20.30.54")
        r = self.s.router(self.box)
        self.assertEqual(([e["mac"] for e in r["entries"]], r["swept"]["count"]), ([LAPTOP, OTHER], 2))
        swept("cc", (PHONE, "10.20.30.55"))        # the laptop is off, and the other one lost its address
        self.assertEqual([e["mac"] for e in self.s.router(self.box)["entries"]], [LAPTOP, PHONE])
        self.assertEqual(self.s.device(lap)["address"]["ip"], "10.20.30.54")
        phone = self.s.assign(self.box, PHONE, "new")
        self.assertEqual(self.s.device(phone)["address"]["ip"], "10.20.30.55")

    def test_saved_network_has_no_login_but_keeps_addresses(self):
        lap = self.s.add_manual({"name": "Laptop", "mac": LAPTOP})
        self.read()
        saved = self.s.export_network(self.s.network)
        self.assertNotIn('"jackfield"', str(saved).replace("'", '"'))
        self.s.import_network(saved)
        d = next(d for d in self.s.devices() if d["name"] == "Laptop")
        self.assertEqual(d["address"]["ip"], "10.20.30.54")
        self.assertNotEqual(d["id"], lap)


if __name__ == "__main__":
    unittest.main()
