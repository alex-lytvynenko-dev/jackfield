import json
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[1] / "center"))
from jackfield import ai                    # noqa: E402
from jackfield.store import Store           # noqa: E402

A, B, C, D, E = (f"00:11:32:aa:{n}0:cc" for n in "12345")


class Center(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.s, self.seq = Store(self.dir.name + "/t.db"), 0

    def tearDown(self):
        self.s.db.close()
        self.dir.cleanup()

    def event(self, kind, sid="aa", /, **data):
        self.seq += 1
        return self.s.apply({"seq": self.seq, "type": kind, "session": sid, "time": 100.0 + self.seq, **data}, "e1")

    def found(self, mac, kind="device", others=(), **facts):
        return self.event("findings", kind=kind, primary={"mac": mac, **facts}, others=list(others))

    def test_plug_and_unplug(self):
        self.event("link_up")
        d = self.found(A, ip="10.0.0.2")
        self.found(A, hostname="nas")
        self.event("link_down")
        self.assertEqual(self.s.device(d)["facts"], {"mac": A, "ip": "10.0.0.2", "hostname": "nas"})
        self.assertEqual(self.s.sessions()[0]["ended"], 104.0)
        self.assertEqual(self.s.setting("cursor pi"), {"seq": 4, "epoch": "e1"})

    def test_first_impression_is_replaced_but_edits_are_kept(self):
        first = self.found(A)
        self.found(B)
        self.assertIsNone(self.s.device(first))
        kept = self.s.devices()[0]["id"]
        self.s.edit(kept, {"notes": "mine"})
        self.found(A)
        self.assertEqual(self.s.device(kept)["notes"], "mine")

    def test_main_lan_leaves_nothing(self):
        self.found(A, others=[{"mac": B}])
        self.event("findings", kind="main_lan", primary=None, others=[])
        self.assertEqual(self.s.devices(), [])
        self.assertNotIn(B, str(self.s.sessions()))

    def test_wan_and_lan_typed_in(self):
        r = self.found(A, "network", ip="192.168.8.1")
        self.s.edit(r, {"wan_ip": "100.64.7.20", "wan_dynamic": "1"})
        a = self.s.device(r)["address"]
        self.assertEqual((a["ip"], a["side"], a["changes"]), ("100.64.7.20", "wan", True))
        self.assertEqual(a["more"], [{"ip": "192.168.8.1", "side": "lan"}])
        self.assertEqual(len(self.s.device(r)["port_list"]), 1)         # a SIM card is no port
        self.found(A, "network", ip="192.168.8.1")                      # plugging in again changes nothing
        self.s.edit(r, {"lan_ip": "192.168.9.1", "main_ip": "192.168.9.1"})
        a = self.s.device(r)["address"]
        self.assertEqual((a["ip"], a["side"], [x["ip"] for x in a["more"]]), ("192.168.9.1", "lan", ["100.64.7.20"]))
        with self.assertRaises(ValueError):
            self.s.edit(r, {"wan_ip": "100.64.7"})
        self.s.import_network(self.s.export_network(self.s.network))
        d = self.s.devices()[0]
        self.assertEqual((d["wan_ip"], d["lan_ip"], d["wan_dynamic"], d["address"]["ip"]), ("100.64.7.20", "192.168.9.1", "1", "192.168.9.1"))
        self.s.edit(r, {"lan_ip": "", "main_ip": "", "wan_ip": "", "wan_dynamic": ""})
        self.assertEqual(self.s.device(r)["address"]["ip"], "192.168.8.1")

    def test_recorded_addresses_can_be_changed(self):
        # A device with one port: device and port say the same.
        pc = self.found(A, ip="192.168.1.5")
        ip = lambda d, n=0: (self.s.device(d)["address"]["ip"], self.s.device(d)["port_list"][n]["ip"], self.s.device(d)["port_list"][n]["found_ip"])
        port = self.s.device(pc)["port_list"][0]["id"]
        self.assertEqual(ip(pc), ("192.168.1.5",) * 3)
        self.s.edit_port(port, {"ip": "192.168.1.6"})
        self.assertEqual(ip(pc), ("192.168.1.6", "192.168.1.6", "192.168.1.5"))
        self.assertEqual(self.s.device(pc)["address"]["more"], [])
        self.found(A, ip="192.168.1.7")                                   # plugged in again: the typed one stays
        self.assertEqual(ip(pc), ("192.168.1.6", "192.168.1.6", "192.168.1.7"))
        self.s.edit(pc, {"main_ip": "192.168.1.8"})
        self.assertEqual(ip(pc)[:2], ("192.168.1.8",) * 2)
        self.s.edit_port(port, {"ip": "192.168.1.7"})                     # the recorded one: automatic again
        self.assertEqual((self.s.device(pc)["main_ip"], ip(pc)), ("", ("192.168.1.7",) * 3))
        with self.assertRaises(ValueError):
            self.s.edit_port(port, {"ip": "192.168.1"})

    def test_recorded_addresses_of_a_router_can_be_changed(self):
        r = self.found(A, "network", ip="192.168.8.1")
        self.s.edit(r, {"type": "router"})
        port = self.s.device(r)["port_list"][0]["id"]
        self.s.edit_port(port, {"ip": "192.168.9.1"})
        d = self.s.device(r)
        self.assertEqual((d["lan_ip"], d["address"]["ip"], d["address"]["side"], d["found"]["lan"]), ("192.168.9.1", "192.168.9.1", "lan", "192.168.8.1"))
        # With several ports each has its own, and those with the recorded LAN address follow the device.
        second = self.s.add_port(r, {"number": 2})
        self.s.edit_port(second, {"ip": "192.168.20.1"})
        self.found(A, "network", ip="192.168.8.1")
        d = self.s.device(r)
        self.assertEqual([p["ip"] for p in d["port_list"]], ["192.168.9.1", "192.168.20.1"])
        self.s.import_network(self.s.export_network(self.s.network))
        self.assertEqual([p["ip"] for p in self.s.devices()[0]["port_list"]], ["192.168.9.1", "192.168.20.1"])
        self.s.edit_port(second, {"ip": ""})
        self.s.edit(r, {"lan_ip": ""})
        self.assertEqual([p["ip"] for p in self.s.device(r)["port_list"]], ["192.168.8.1", ""])

    def test_several_network_cards(self):
        pc = self.s.add_manual({"name": "PC", "type": "computer"})
        self.s.edit(pc, {"main_ip": "10.0.0.5"})
        wifi = self.s.add_port(pc, {"card": True, "label": "Wi-Fi"})
        self.s.edit_port(wifi, {"ip": "10.0.1.5", "mac": B})
        d = self.s.device(pc)
        self.assertEqual([(p["number"], p["label"], p["ip"]) for p in d["port_list"]], [("1", "", "10.0.0.5"), ("2", "Wi-Fi", "10.0.1.5")])
        both = lambda: [(x["ip"], x["card"]) for x in (self.s.device(pc)["address"], *self.s.device(pc)["address"]["more"])]
        self.assertEqual(sorted(both()), [("10.0.0.5", "1"), ("10.0.1.5", "2")])
        for ip in ("10.0.0.5", "10.0.1.5"):
            self.s.edit(pc, {"main_ip": ip})
            self.assertEqual(both()[0][0], ip)
        # A cable never goes into the Wi-Fi card by itself.
        sw = self.s.add_manual({"name": "SW", "type": "switch"})
        one = self.s.device(pc)["port_list"][0]["id"]
        self.assertEqual(self.s.connect(self.s.device(sw)["port_list"][0]["id"], pc), one)
        self.s.edit_port(wifi, {"ip": "10.0.1.6"})          # shown first, and stays first
        self.assertEqual(both(), [("10.0.1.6", "2"), ("10.0.0.5", "1")])
        self.assertEqual([p["own_ip"] for d in self.s.export_network(self.s.network)["devices"] if d["name"] == "PC" for p in d["port_list"]], ["10.0.0.5", "10.0.1.6"])
        self.s.delete_port(wifi)
        self.assertEqual((self.s.device(pc)["address"]["ip"], self.s.device(pc)["port_list"][0]["ip"]), ("10.0.0.5", "10.0.0.5"))
        self.assertFalse(self.s.device(sw)["cards"])

    def test_joined_devices_keep_their_addresses_as_cards(self):
        a, b = self.found(A, ip="10.0.0.5"), self.event("findings", "bb", kind="device", primary={"mac": B, "ip": "10.0.1.5"}, others=[])
        self.s.edit(b, {"main_ip": "10.0.1.9"})
        self.s.join(b, a)
        self.assertEqual([p["ip"] for p in self.s.device(a)["port_list"]], ["10.0.0.5", "10.0.1.9"])
        self.assertEqual([x["ip"] for x in (self.s.device(a)["address"], *self.s.device(a)["address"]["more"])], ["10.0.0.5", "10.0.1.9"])

    def test_no_loops_on_the_map(self):
        a, b = self.s.add_manual({"name": "a"}), self.s.add_manual({"name": "b"})
        self.s.edit(a, {"parent_id": b})
        c = self.s.add_manual({"name": "c", "parent_id": a})
        with self.assertRaises(ValueError):
            self.s.edit(b, {"parent_id": c})
        self.assertEqual(self.s.device(b)["parent_id"], None)
        self.s.edit(b, {"parent_id": a})                # these two only change places, on the same cable
        self.assertEqual((self.s.device(a)["parent_id"], self.s.device(b)["parent_id"], len(self.s._between(a, b))), (None, a, 1))
        self.s.edit(a, {"parent_id": b})
        self.s.delete(b)
        self.assertIsNone(self.s.device(a)["parent_id"])

    def test_host_behind_a_switch_is_connected_to_it(self):
        sw = self.found(A, kind="network", others=[{"mac": B, "ip": "10.0.0.9"}])
        self.assertEqual(self.s.device(self.s.adopt_host("aa", B))["parent_id"], sw)

    def through(self, sid, *macs, speed="1000 Mb/s full duplex"):
        return self.event("findings", sid, kind="network", primary=None, unmanaged=list(macs),
                          others=[{"mac": m} for m in macs], speed=speed)

    def test_unmanaged_switch_gets_an_entry_and_is_known_again(self):
        self.found(A)
        sw = self.through("aa", A, B)
        by = {d["mac"]: d for d in self.s.devices()}
        self.assertEqual((by[A]["parent_id"], by[B]["parent_id"], len(by)), (sw, sw, 3))
        self.assertEqual(self.through("aa", A, B, C), sw)
        self.event("link_down")
        self.assertEqual(self.through("bb", B, C, speed="100 Mb/s half duplex"), sw)
        self.assertTrue(self.s.device(sw)["facts"]["half_duplex"])
        self.assertNotEqual(self.through("cc", D, E), sw)

    def test_a_switch_that_introduces_itself_replaces_the_assumed_one(self):
        assumed = self.through("aa", A, B)
        real = self.found(C, kind="network", others=[{"mac": A}, {"mac": B}])
        self.assertIsNone(self.s.device(assumed))
        self.assertEqual({d["mac"]: d["parent_id"] for d in self.s.devices()}, {A: real, B: real, C: None})
        self.s.set_guess(real, "")
        kept = self.through("bb", D, E)
        self.s.edit(kept, {"name": "Attic switch"})
        self.found_in("bb", A)
        self.assertEqual(self.s.device(kept)["name"], "Attic switch")

    def found_in(self, sid, mac):
        return self.event("findings", sid, kind="network", primary={"mac": mac}, others=[])

    def test_main_lan_also_removes_devices_noted_through_a_switch(self):
        self.found(C)
        self.event("link_up", "bb")
        self.through("bb", A, B)
        self.event("findings", "bb", kind="main_lan", primary=None, others=[])
        self.assertEqual([d["mac"] for d in self.s.devices()], [C])

    def test_the_router_seen_through_a_switch_does_not_hang_below_itself(self):
        self.through("aa", A, B)
        r = self.found(A, kind="network", others=[{"mac": B}])
        self.assertEqual({d["mac"]: d["parent_id"] for d in self.s.devices()}, {A: None, B: r})

    def test_switch_added_by_hand_is_recognised_later(self):
        sw = self.s.add_manual({"name": "Attic", "type": "switch", "model": "TL-SG108", "ports": "8", "mac": A.upper().replace(":", "-")})
        for bad in ({"ports": "0"}, {"ports": "x"}, {"mac": "12:34"}):
            with self.assertRaises(ValueError):
                self.s.edit(sw, bad)
        self.assertEqual(self.found(A, ip="10.0.0.2"), sw)
        with self.assertRaises(ValueError):
            self.s.edit(sw, {"mac": B})
        with self.assertRaises(ValueError):
            self.s.add_manual({"mac": A})
        self.assertEqual(len(self.s.devices()), 1)

    def test_context_belongs_to_the_network_and_reaches_the_ai(self):
        self.s.set_context(self.s.network, "Two TP-Link switches in the attic")
        a = self.found(A)
        b = self.s.add_manual({"name": "Hub"})
        self.s.edit(a, {"parent_id": b, "notes": "white box"})
        asked = json.loads(ai.describe(self.s.device(a), [self.s.device(b)], self.s.context(self.s.network)))
        self.assertEqual((asked["network_context"], asked["connected_to"], asked["owner"]["notes"]),
                         ("Two TP-Link switches in the attic", "Hub", "white box"))
        saved = self.s.export_network(self.s.network)
        self.s.new_network("Empty")
        self.assertEqual(self.s.context(self.s.network), "")
        self.assertEqual(self.s.context(self.s.import_network(saved)), "Two TP-Link switches in the attic")

    def router(self, mac, sid="aa", chassis=None, port="", name="attic", ip="10.1.0.1", dhcp=True, **neighbor):
        self.event("link_up", sid)
        n = {"protocol": "MNDP", "mac": mac, "chassis": chassis or mac, "port": port, "name": name, "platform": "MikroTik", **neighbor} if name else {}
        d = self.event("findings", sid, kind="network", primary={"mac": mac, "ip": ip, "ips": {ip: "arp"}}, others=[],
                       neighbor=n, dhcp_server={"mac": mac} if dhcp else {})
        self.event("link_down", sid)
        return d

    def ports(self, device):
        return [(p["mac"][-2:] if p["mac"] else None, p["name"], p["number"]) for p in self.s.device(device)["port_list"] if not p["auto"]]

    def test_ports_with_their_own_mac_are_grouped_once(self):
        base = "4c:5e:0c:00:00:"
        d = self.router(base + "21", port="bridge1/ether5")
        self.assertEqual(self.router(base + "1e", "bb", port="bridge1/ether2"), d)
        for again in range(2):      # announced by the port, answered by the bridge
            self.assertEqual(self.router(base + "1e", f"c{again}", chassis=base + "21", port="bridge1/ether5"), d)
        self.assertEqual(self.ports(d), [("21", "ether5", "5"), ("1e", "ether2", "2")])
        self.assertEqual(len(self.s.devices()), 1)
        self.assertEqual({s["port_id"] for s in self.s.sessions() if s["id"] != "bb"}, {self.s.device(d)["port_list"][0]["id"]})

    def test_port_noted_too_early_is_corrected(self):
        base = "4c:5e:0c:00:00:"
        self.event("link_up")
        say = lambda mac, chassis: self.event("findings", kind="network", primary={"mac": mac}, others=[], neighbor={
            "protocol": "MNDP", "mac": mac, "chassis": chassis, "port_mac": base + "1e", "port": "ether5", "name": "attic"})
        d = say(base + "21", base + "21")
        self.assertEqual(say(base + "1e", base + "21"), d)
        self.assertEqual(self.ports(d), [("21", "ether5", "5")])

    def test_lookalikes_stay_separate(self):
        base = "4c:5e:0c:00:00:"
        first = self.router(base + "01", name="MikroTik", ip="192.168.88.1")
        for n, other in enumerate(({"name": "MikroTik", "ip": "192.168.88.1"}, {"name": "cellar"})):
            self.assertNotEqual(self.router(base + f"0{n + 6}", f"b{n}", **other), first)
        one = self.router(base + "81", "c1", name="MikroTik", serial="AAA")
        self.assertNotEqual(self.router(base + "82", "c2", name="MikroTik", serial="BBB"), one)
        self.assertEqual(self.router(base + "83", "c3", name="MikroTik", serial="AAA"), one)
        tp = {"protocol": "TP-Link Easy Smart", "name": "same", "ip": "192.168.0.1"}
        self.assertNotEqual(self.router("50:c7:bf:00:00:01", "d1", **tp), self.router("50:c7:bf:00:00:02", "d2", **tp))
        cameras = [self.event("findings", f"e{n}", kind="device", primary={"mac": f"44:19:b6:00:00:0{n}", "hostname": "cam", "ip": "192.168.1.64"}, others=[]) for n in (1, 2)]
        self.assertNotEqual(*cameras)

    def test_nameless_router_is_grouped_by_address_and_can_be_separated(self):
        base = "00:1e:10:00:00:"
        d = self.router(base + "55", name="")
        self.assertEqual(self.ports(d), [])
        self.assertEqual(self.router(base + "5a", "bb", name=""), d)
        self.assertEqual(self.ports(d), [("55", "", "1"), ("5a", "", "2")])
        self.s.edit_port(self.s.device(d)["port_list"][1]["id"], {"number": "4"})
        self.router(base + "5a", "cc", name="")
        self.assertEqual(self.ports(d), [("55", "", "1"), ("5a", "", "4")])
        new = self.s.separate_port(self.s.device(d)["port_list"][1]["id"])
        self.assertEqual((self.ports(d), self.router(base + "5a", "dd", name="")), ([], new))
        self.assertEqual(self.s.join(new, d), d)
        self.assertEqual((len(self.s.devices()), self.router(base + "5a", "ee", name="")), (1, d))

    def test_port_numbers_by_hand(self):
        d = self.router(A, name="")
        self.s.number_session("aa", {"number": "1"})
        self.router(A, "bb", name="")
        self.s.number_session("bb", {"number": "2"})
        self.router(A, "cc", name="")
        self.s.number_session("cc", {"number": " 1 "})
        self.assertEqual(self.ports(d), [("cc", "", "1"), ("cc", "", "2")])
        typed = self.s.add_port(d, {"number": "5"})
        with self.assertRaises(ValueError):
            self.s.add_port(d, {"number": "5"})
        with self.assertRaises(ValueError):
            self.s.add_port(self.s.add_manual({"name": "x"}), {"mac": A})
        self.assertEqual(self.router(A, "dd", chassis="00:11:32:aa:10:d1", port="ether5"), d)
        self.assertEqual([p["id"] for p in self.s.device(d)["port_list"] if p["number"] == "5" and p["mac"]], [typed])
        copy = self.s.copy_network(self.s.network, "copy")
        self.assertEqual(sorted(p["number"] for x in self.s.devices(copy) for p in x["port_list"] if not p["auto"]), ["1", "2", "5"])
        self.s.delete_network(copy)
        self.assertEqual(self.s.db.execute("SELECT COUNT(*) FROM port WHERE NOT auto").fetchone()[0], 3)

    def test_main_lan_leaves_no_ports(self):
        d = self.router("4c:5e:0c:00:00:21", port="ether5")
        self.event("link_up", "bb")
        n = {"protocol": "MNDP", "mac": "4c:5e:0c:00:00:22", "chassis": "4c:5e:0c:00:00:22", "port": "ether6", "name": "attic"}
        self.event("findings", "bb", kind="network", primary={"mac": n["mac"]}, others=[], neighbor=n)
        self.assertEqual(len(self.ports(d)), 2)
        self.event("findings", "bb", kind="main_lan", primary=None, others=[])
        self.assertEqual(self.ports(d), [("21", "ether5", "5")])

    def number(self, device, number):
        return next(p["id"] for p in self.s.device(device)["port_list"] if p["number"] == str(number))

    def cables(self, network=None):
        at = {p["id"]: (d["name"], p) for d in self.s.devices(network) for p in d["port_list"]}
        for name, p in at.values():
            self.assertTrue(p["peer_id"] is None or at[p["peer_id"]][1]["peer_id"] == p["id"])
        return sorted((n, p["number"], at[p["peer_id"]][0], at[p["peer_id"]][1]["number"]) for n, p in at.values() if p["peer_id"] and n < at[p["peer_id"]][0])

    def test_every_device_has_a_port(self):
        a, b = self.s.add_manual({"name": "a"}), self.found(A)
        for d in (a, b):
            self.assertEqual([p["number"] for p in self.s.device(d)["port_list"]], ["1"])
        self.s.delete_port(self.number(a, 1))
        self.assertEqual([p["number"] for p in self.s.device(a)["port_list"]], ["1"])

    def test_connecting_ports(self):
        a, b, c = (self.s.add_manual({"name": n, "type": t}) for n, t in (("a", "computer"), ("b", "switch"), ("c", "computer")))
        self.s.connect(self.number(a, 1), b)
        self.s.connect(self.number(c, 1), b)            # its port 1 is taken: the next number is added
        self.assertEqual(self.cables(), [("a", "1", "b", "1"), ("b", "2", "c", "1")])
        self.assertEqual([self.s.device(x)["parent_id"] for x in (a, b, c)], [b, None, b])
        d = self.s.add_manual({"name": "d"})
        with self.assertRaisesRegex(ValueError, "already connected to a"):
            self.s.connect(self.number(d, 1), b, self.number(b, 1))
        with self.assertRaises(ValueError):
            self.s.connect(self.number(b, 1), b, self.number(b, 2))
        self.s.connect(self.number(a, 1), b, "new")     # moved to another port afterwards
        self.assertEqual(self.cables(), [("a", "1", "b", "3"), ("b", "2", "c", "1")])
        self.s.edit_port(self.number(b, 3), {"number": "8"})
        self.s.edit_port(self.number(b, 8), {"number": "2"})       # the two change places, with their cables
        self.assertEqual(self.cables(), [("a", "1", "b", "2"), ("b", "8", "c", "1")])
        self.s.edit_port(self.number(b, 8), {"number": "2"})
        self.assertEqual(self.cables(), [("a", "1", "b", "8"), ("b", "2", "c", "1")])
        self.s.disconnect(self.number(b, 8))
        self.assertEqual((self.cables(), self.s.device(a)["parent_id"]), ([("b", "2", "c", "1")], None))
        with self.assertRaises(sqlite3.IntegrityError):
            self.s.db.execute("UPDATE port SET peer_id=? WHERE id=?", (self.number(b, 2), self.number(d, 1)))
        self.s.db.rollback()

    def test_rings_and_double_cables(self):
        a, b, c = (self.s.add_manual({"name": n, "type": "switch"}) for n in "abc")
        for x, y in ((a, b), (b, c), (c, a), (a, b)):
            self.s.connect(self.s._free_port(x), y)
        self.assertEqual(len(self.cables()), 4)
        parents = lambda: {x: self.s.device(x)["parent_id"] for x in (a, b, c)}
        self.assertEqual(parents(), {a: b, b: c, c: None})
        self.s.disconnect(next(p for p in self.s._between(a, b)))
        self.assertEqual(parents()[a], b)               # the second cable is still there
        self.s.disconnect(self.s._between(a, b)[0])
        self.assertEqual(parents()[a], c)               # held by the ring
        self.s.delete(c)
        self.assertEqual((self.cables(), self.s.device(a)["parent_id"]), ([], None))

    def test_port_count_and_moving_on_the_map(self):
        sw, a = self.s.add_manual({"name": "sw", "ports": "2", "type": "switch"}), self.s.add_manual({"name": "a"})
        self.assertEqual([p["number"] for p in self.s.device(sw)["port_list"]], ["1", "2"])
        self.s.edit(a, {"parent_id": sw})
        self.s.add_manual({"name": "b", "parent_id": sw})
        with self.assertRaisesRegex(ValueError, "All 2 ports of sw"):
            self.s.add_manual({"name": "c", "parent_id": sw})
        self.assertEqual((len(self.s.devices()), len(self.cables())), (3, 2))
        self.s.edit(sw, {"ports": "4"})
        self.assertEqual(len(self.s.device(sw)["port_list"]), 4)
        self.s.edit(sw, {"ports": "1"})                 # port 2 is in use and stays
        self.assertEqual(len(self.s.device(sw)["port_list"]), 2)
        self.s.edit(a, {"parent_id": None})
        self.assertEqual(self.cables(), [("b", "1", "sw", "2")])

    def test_cables_survive_grouping_copying_and_the_pi(self):
        base = "4c:5e:0c:00:00:"
        one, two = self.s.add_manual({"name": "one"}), self.s.add_manual({"name": "two"})
        d = self.router(base + "21", port="ether5")
        self.s.edit(d, {"name": "tik", "type": "router"})
        self.s.connect(self.number(one, 1), d, self.number(d, 5))
        self.router(base + "1e", "bb", port="ether2")
        self.router(base + "21", "cc", port="ether5")
        self.assertEqual(self.cables(), [("one", "1", "tik", "5")])
        typed = self.s.add_manual({"name": "x"})
        self.s.connect(self.number(two, 1), typed)
        self.s.join(typed, d)
        self.assertEqual(self.cables(), [("one", "1", "tik", "5"), ("tik", "1", "two", "1")])
        self.assertEqual({self.s.device(x)["parent_id"] for x in (one, two)}, {d})
        copy = self.s.copy_network(self.s.network, "copy")
        self.assertEqual(self.cables(copy), self.cables(self.s.devices()[0]["network_id"]))
        self.assertEqual(len(self.cables(copy)), 2)
        old = self.s.export_network(copy)
        for x in old["devices"]:                        # a file from before there were ports
            x["port"] = "7" if x["name"] == "one" else ""
            del x["port_list"]
        self.assertEqual(self.cables(self.s.import_network(old)), [("one", "1", "tik", "7"), ("tik", "1", "two", "1")])

    def wan(self, sid, name="attic", mac="4c:5e:0c:00:00:1d"):
        self.event("link_up", sid)
        d = self.event("findings", sid, kind="device", primary={"mac": mac, "hostname": name, "ip": "fe80::1d",
                       "ips": {"fe80::1d": "ipv6", "10.77.77.10": "leased by Pi"}}, others=[], neighbor={}, dhcp_server={})
        self.event("link_down", sid)
        return d

    def test_wan_port_moved_by_hand_stays_moved(self):
        base = "4c:5e:0c:00:00:"
        lan = lambda sid, n: self.router(base + "1e", sid, chassis=base + f"{0x1c + n:02x}", port=f"bridge1/ether{n}")
        phantom = self.wan("aa", "other-name")
        d = lan("bb", 2)
        self.assertNotEqual(phantom, d)
        self.assertEqual(self.s.suggestions(self.s.network), {phantom: d})
        far = self.s.add_manual({"name": "provider"})
        self.s.connect(self.number(phantom, 1), far)
        lan("cc", 5)
        self.assertEqual(self.s.join(phantom, d), d)
        for sid in ("dd", "ee"):
            self.assertEqual(self.wan(sid, "other-name"), d)
            self.assertEqual(self.s.sessions()[0]["port_id"], self.number(d, 1))
            self.assertEqual(lan(sid + "1", 5), d)
        now = self.s.device(d)
        self.assertEqual((now["facts"]["ip"], now["mac"], len(self.s.devices())), ("10.1.0.1", base + "1e", 2))
        self.assertEqual(sorted((p["number"], p["mac"][-2:], p["ip"]) for p in now["port_list"]),
                         [("1", "1d", ""), ("2", "1e", "10.1.0.1"), ("5", "21", "10.1.0.1")])
        self.assertEqual([(a, b, c) for a, b, c, _ in self.cables()], [("", "1", "provider")])
        self.assertEqual(self.s.suggestions(self.s.network), {})

    def test_wan_port_with_the_name_of_the_router_is_no_phantom(self):
        base = "4c:5e:0c:00:00:"
        d = self.router(base + "1e", port="ether2")
        self.assertEqual(self.wan("bb"), d)
        self.assertEqual(self.ports(d), [("1e", "ether2", "2"), ("1d", "", "1")])
        self.s.new_network("the other way round")
        d = self.wan("cc")
        self.assertEqual(self.router(base + "1e", "dd", port="ether2"), d)
        self.assertEqual((self.ports(d), self.s.device(d)["facts"]["ip"]), ([("1d", "", "1"), ("1e", "ether2", "2")], "10.1.0.1"))
        self.assertEqual((self.wan("ee"), len(self.s.devices())), (d, 1))
        self.assertNotEqual(self.wan("ff", mac="00:11:32:aa:10:cc"), d)

    def test_a_suggestion_can_be_declined(self):
        d, phantom = self.router(A, name=""), self.wan("bb", "x", A[:-1] + "d")
        self.assertEqual(self.s.suggestions(self.s.network), {phantom: d})
        self.s.keep_apart(phantom, d)
        self.assertEqual(self.s.suggestions(self.s.network), {})

    def test_numbers_and_labels(self):
        d = self.s.add_manual({"name": "gs"})
        self.s.edit_port(self.number(d, 1), {"label": " WAN "})
        two = self.s.add_port(d, {"label": "LAN"})
        look = lambda: [(p["number"], p["label"]) for p in sorted(self.s.device(d)["port_list"], key=lambda p: int(p["number"]))]
        self.assertEqual(look(), [("1", "WAN"), ("2", "LAN")])
        for bad in ("WAN", "0", "1.5", ""):
            with self.assertRaises(ValueError):
                self.s.edit_port(two, {"number": bad})
        self.s.edit_port(two, {"number": "1"})
        self.assertEqual(look(), [("1", "LAN"), ("2", "WAN")])
        self.s.edit_port(two, {"label": ""})
        self.assertEqual(look()[0], ("1", ""))

    def test_number_stated_by_the_device_beats_a_counted_one_only(self):
        base = "4c:5e:0c:00:00:"
        d = self.router(base + "1e", port="ether9")
        self.wan("bb")                                  # counted: 1
        self.router(base + "1e", "cc", chassis=base + "1f", port="ether1")
        self.assertEqual(sorted(self.ports(d)), [("1d", "", "2"), ("1e", "ether9", "9"), ("1f", "ether1", "1")])
        self.s.edit_port(self.number(d, 2), {"number": "3"})
        self.router(base + "1e", "dd", chassis=base + "20", port="ether3")
        self.assertEqual(sorted(self.ports(d))[-1], ("20", "ether3", "2"))

    def test_moving_an_entry_with_number_and_label(self):
        d, wan = self.router(A, name=""), self.wan("bb", "x", A[:-1] + "d")
        self.s.join(wan, d, "1", "WAN")
        self.assertEqual({(p["mac"], p["number"], p["label"]) for p in self.s.device(d)["port_list"]}, {(A[:-1] + "d", "1", "WAN"), (A, "2", "")})

    def test_words_in_the_number_become_labels(self):
        d = self.router(A, name="")
        self.s.join(self.wan("bb", "x", A[:-1] + "d"), d)
        far = self.s.add_manual({"name": "far"})
        self.s.connect(self.number(d, 2), far)
        ports = self.s.device(d)["port_list"]
        with self.s.db:
            self.s.db.execute("UPDATE port SET number='WAN' WHERE number='2'")
            self.s.db.execute("DROP TRIGGER port_changed")
            self.s.db.execute("ALTER TABLE port DROP COLUMN label")
            self.s.db.execute("ALTER TABLE port DROP COLUMN sure")
        self.s.db.close()
        self.s = Store(self.dir.name + "/t.db")
        now = self.s.device(d)["port_list"]
        self.assertEqual([(p["id"], p["mac"], p["peer_id"], p["ip"]) for p in now], [(p["id"], p["mac"], p["peer_id"], p["ip"]) for p in ports])
        self.assertEqual([(p["number"], p["label"]) for p in now], [("1", ""), ("2", "WAN")])

    def address(self, d):
        a = self.s.device(d)["address"]
        return a["ip"], a["side"], [x["ip"] for x in a["more"]], a["wan_unknown"]

    def test_wan_address_stands_for_a_router(self):
        mac = "4c:5e:0c:00:00:1d"
        d = self.router(A, name="")
        self.assertEqual(self.address(d), ("10.1.0.1", "lan", [], False))
        self.event("link_up", "bb")
        wan = self.event("findings", "bb", kind="device", primary={"mac": mac, "ip": "192.0.2.7", "ips": {"192.0.2.7": "arp"}}, others=[])
        self.event("link_down", "bb")
        self.s.join(wan, d)
        self.assertEqual(self.address(d), ("192.0.2.7", "wan", ["10.1.0.1"], False))
        # Later it takes an address the Pi lends it: the real one stays.
        self.event("findings", "cc", kind="device", primary={"mac": mac, "ip": "fe80::1", "ips": {"fe80::1": "ipv6", "10.77.77.10": "leased by Pi"}}, others=[])
        self.assertEqual(self.address(d), ("192.0.2.7", "wan", ["10.1.0.1"], False))
        self.s.edit(d, {"main_ip": "10.1.0.1"})
        self.router(A, "dd", name="")
        self.assertEqual(self.address(d), ("10.1.0.1", "lan", ["192.0.2.7"], False))
        with self.assertRaises(ValueError):
            self.s.edit(d, {"main_ip": "10.1.0"})
        copy = self.s.copy_network(self.s.network, "copy")
        self.assertEqual(self.address(self.s.devices(copy)[0]["id"]), self.address(d))
        self.s.edit(d, {"main_ip": ""})
        self.assertEqual(self.address(d)[0], "192.0.2.7")

    def test_lent_wan_address_is_not_shown(self):
        d = self.router("4c:5e:0c:00:00:1e")
        self.event("findings", "bb", kind="device", others=[], primary={"mac": "4c:5e:0c:00:00:1d", "hostname": "attic", "ip": "fe80::1",
                   "ips": {"fe80::1": "ipv6", "10.77.77.10": "leased by Pi"}})
        self.assertEqual(self.address(d), ("10.1.0.1", "lan", [], True))
        self.s.edit_port(next(p["id"] for p in self.s.device(d)["port_list"] if p["side"] == "wan"), {"label": "LAN"})
        self.assertEqual(self.address(d), ("10.1.0.1", "lan", [], False))

    def test_plain_device_has_no_side(self):
        d = self.found(A, ip="10.0.0.2", ips={"10.0.0.2": "arp"})
        self.assertEqual(self.address(d), ("10.0.0.2", "", [], False))

    # Two interchangeable routers, a switch, a router behind it and what hangs below that one.
    def uplink(self):
        add = lambda name, type="", **more: self.s.add_manual({"name": name, "type": type, **more})
        main, spare, switch = add("main", "router"), add("spare", "router"), add("sw", "switch", ports="8")
        inner, pc, last = add("inner", "router"), add("pc", "laptop"), add("last", "router")
        for d in (inner, last):
            self.s.edit_port(self.number(d, 1), {"label": "WAN"})
            self.s.add_port(d, {"number": "2"})
            self.s.add_port(d, {"number": "3"})
        # Laid in the wrong order on purpose: from the bottom up.
        self.s.connect(self.number(inner, 2), last, self.number(last, 1))
        self.s.edit(inner, {"parent_id": last})
        self.s.connect(self.number(pc, 1), inner, self.number(inner, 3))
        self.s.connect(self.number(switch, 1), inner, self.number(inner, 1))
        self.s.connect(self.number(spare, 1), switch, self.number(switch, 2))
        return main, spare, switch, inner, pc, last

    def tree(self):
        return {d["name"]: next((o["name"] for o in self.s.devices() if o["id"] == d["parent_id"]), None) for d in self.s.devices()}

    def test_map_runs_from_the_internet_down(self):
        self.uplink()
        cables = self.cables()
        self.assertEqual(self.tree(), {"main": None, "spare": None, "sw": "spare", "inner": "sw", "pc": "inner", "last": "inner"})
        ids = {d["name"]: d["id"] for d in self.s.devices()}
        self.s.edit(ids["inner"], {"parent_id": ids["last"]})       # arranged the wrong way round again
        self.assertEqual((self.tree()["last"], self.cables()), ("inner", cables))

    def test_uplink_group(self):
        main, spare, switch, inner, pc, last = self.uplink()
        count = len(self.s.db.execute("SELECT 1 FROM port WHERE peer_id").fetchall())
        g = self.s.new_uplink({"members": [main, spare], "active": main})
        name = "Internet uplink"
        below = {"main": None, "spare": None, name: None, "sw": name, "inner": "sw", "pc": "inner", "last": "inner"}
        self.assertEqual(self.tree(), below)
        self.assertEqual(len(self.s.db.execute("SELECT 1 FROM port WHERE peer_id").fetchall()), count)
        self.assertIn(name, [x for c in self.cables() for x in c if c[0] == "sw" or c[2] == "sw"])
        cables = self.cables()
        self.s.edit_uplink(g, {"active": spare})
        self.s.edit_uplink(g, {"active": spare})
        self.assertEqual((self.tree(), self.cables()), (below, cables))
        self.assertEqual([c["name"] for c in self.s.uplinks()[0]["changes"]], ["spare", "main"])
        self.assertEqual({d["name"]: d["active"] for d in self.s.devices() if d["uplink_id"]}, {"main": 0, "spare": 1})
        with self.assertRaises(ValueError):
            self.s.edit(main, {"parent_id": pc})
        with self.assertRaises(ValueError):
            self.s.connect(self.number(main, 1), g)
        with self.assertRaises(ValueError):
            self.s.edit(pc, {"type": "uplink"})
        self.assertEqual(self.s.networks()[0]["devices"], 6)
        # A copy has all of it.
        here = self.s.network
        self.s.copy_network(here, "copy")
        copied = self.s.uplinks()[0]
        self.assertEqual((self.tree(), [c["name"] for c in copied["changes"]], len(copied["members"])), (below, ["spare", "main"], 2))
        self.assertNotEqual(copied["id"], g)
        self.s.open_network(here)
        # Deleting the active one leaves the other in charge, and without the group it has the cable.
        self.s.delete(spare)
        self.assertEqual([c["name"] for c in self.s.uplinks()[0]["changes"]], ["main", "spare", "main"])
        self.s.edit_uplink(g, {"remove": main})
        self.assertEqual((self.s.uplinks(), self.tree()["sw"]), ([], "main"))

    def test_second_cable_and_dragging_onto_the_group(self):
        main, spare, switch, *_ = self.uplink()
        g = self.s.new_uplink({"members": [main, spare]})
        self.s.connect(self.number(switch, 3), g, "new")
        self.assertEqual(len(self.s._between(g, switch)), 2)
        extra = self.s.add_manual({"name": "extra", "parent_id": spare})
        self.assertEqual(self.tree()["extra"], "Internet uplink")

    def test_wan_address_behind_each_router(self):
        main, spare, switch, inner, pc, last = self.uplink()
        g = self.s.new_uplink({"members": [main, spare]})
        wan = self.number(inner, 1)
        self.s.set_uplink_ip(wan, main, "192.168.1.5")
        self.s.set_uplink_ip(wan, spare, " 192.168.8.50 ")
        self.assertEqual(self.address(inner)[:2], ("192.168.1.5", "wan"))
        self.s.edit_uplink(g, {"active": spare})
        self.assertEqual(self.address(inner)[:2], ("192.168.8.50", "wan"))
        self.s.copy_network(self.s.network, "copy")
        self.assertEqual(self.address(next(d["id"] for d in self.s.devices() if d["name"] == "inner"))[0], "192.168.8.50")
        self.s.set_uplink_ip(wan, spare, "")
        self.assertEqual(self.address(inner), ("", "", [], True))
        with self.assertRaises(ValueError):
            self.s.set_uplink_ip(wan, spare, "8.137")
        self.assertNotIn("uplinks", next(p for p in self.s.device(last)["port_list"] if p["number"] == "1"))

    def test_networks_are_separate(self):
        home = self.s.network
        a = self.found(A)
        self.s.edit(a, {"notes": "at home"})
        office = self.s.new_network("Office")
        self.assertEqual((self.s.devices(), self.s.sessions()), ([], []))
        self.event("link_up", "bb")
        self.event("findings", "bb", kind="device", primary={"mac": A}, others=[])
        self.assertEqual(self.s.devices()[0]["notes"], "")
        with self.assertRaises(ValueError):
            self.s.edit(a, {"parent_id": self.s.devices()[0]["id"]})
        with self.assertRaises(ValueError):
            self.s.new_network(" office ")
        self.s.delete_network(office)
        self.assertEqual((self.s.network, self.s.devices()[0]["notes"]), (home, "at home"))
        self.s.delete_network(home)
        self.assertEqual([(n["name"], n["devices"]) for n in self.s.networks()], [("My network", 0)])

    def test_running_session_stays_in_its_network_until_moved(self):
        home = self.s.network
        self.found(A)
        self.s.new_network("Office")
        self.found(A, hostname="nas")
        self.assertEqual((len(self.s.devices()), self.s.live("aa")["network"]), (0, "My network"))
        self.s.move_session("aa")
        self.found(A, ip="10.0.0.2")
        self.assertEqual(self.s.devices()[0]["facts"]["ip"], "10.0.0.2")
        self.assertEqual(self.s.devices(home)[0]["facts"].get("ip"), None)

    def test_file_and_copy_keep_everything(self):
        self.event("link_up")
        a = self.found(A, others=[{"mac": B}])
        b = self.s.adopt_host("aa", B)
        self.s.edit(b, {"name": "tv"})
        self.s.set_guess(a, "", {"name": "Switch", "type": "switch", "confidence": "low"})
        self.event("link_down")
        saved = json.loads(json.dumps(self.s.export_network(self.s.network)))
        self.s.copy_network(self.s.network, "Copy")
        self.s.import_network(saved)
        self.assertEqual([n["name"] for n in self.s.networks()], ["Copy", "My network", "My network (2)"])
        by = {d["mac"]: d for d in self.s.devices()}
        self.assertEqual((by[B]["name"], by[B]["parent_id"], by[A]["guess"]["name"]), ("tv", by[A]["id"], "Switch"))
        self.assertEqual(self.s.sessions()[0]["device_id"], by[A]["id"])

    def test_bad_files_leave_nothing_behind(self):
        good = {"format": "jackfield-network", "version": 1, "name": "x", "sessions": []}
        for bad in ({}, [], {**good, "devices": None}, {**good, "devices": [{"id": 1, "facts": {"ips": "no"}}]},
                    {**good, "devices": [{"id": 1, "parent_id": 2}, {"id": 2, "parent_id": 1}]},
                    {**good, "devices": [{"id": 1, "mac": A}, {"id": 2, "mac": A}]}):
            with self.assertRaises(ValueError):
                self.s.import_network(bad)
        self.assertEqual(len(self.s.networks()), 1)
        self.assertEqual(self.s.network, self.s.networks()[0]["id"])

    def test_devices_from_the_first_version_are_kept(self):
        path = self.dir.name + "/old.db"
        db = sqlite3.connect(path)
        db.executescript("""CREATE TABLE setting(key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE session(id TEXT PRIMARY KEY, started REAL, ended REAL, kind TEXT, speed TEXT, device_id INTEGER, findings TEXT);
            CREATE TABLE device(id INTEGER PRIMARY KEY, mac TEXT UNIQUE, name TEXT DEFAULT '', type TEXT DEFAULT '',
                room TEXT DEFAULT '', notes TEXT DEFAULT '', parent_id INTEGER, port TEXT DEFAULT '', facts TEXT DEFAULT '{}',
                guess TEXT, guess_state TEXT DEFAULT '', first_seen REAL, last_seen REAL);
            INSERT INTO device(id, mac, name) VALUES(7, 'm', 'nas'); INSERT INTO session(id, started, device_id) VALUES('s', 1, 7);""")
        db.close()
        for _ in range(2):      # the second start must change nothing
            s = Store(path)
            self.assertEqual([(d["id"], d["name"]) for d in s.devices()], [(7, "nas")])
            self.assertEqual((s.sessions()[0]["device_id"], len(s.networks())), (7, 1))
            s.db.close()

    def test_model_answers(self):
        good = '<think>{no}</think>Sure!\n```json\n{"name":"NAS","type":"NAS","confidence":"High"}\n```'
        r = ai.parse(good)
        self.assertEqual((r["name"], r["type"], r["confidence"], r["model"]), ("NAS", "nas", "high", ""))
        for bad in ("no idea", "{broken}", '{"type":"nas"}'):
            with self.assertRaises(ai.AIError):
                ai.parse(bad)

    def color(self, device, number):
        return next(p["color"] for p in self.s.device(device)["port_list"] if p["number"] == number)

    def test_cable_color(self):
        a, b, c = (self.s.add_manual({"name": n}) for n in "abc")
        port = self.s.device(a)["port_list"][0]["id"]
        with self.assertRaises(ValueError):
            self.s.color_cable(port, "blue")                    # no cable yet
        there = self.s.connect(port, b)
        with self.assertRaises(ValueError):
            self.s.color_cable(port, "javascript:")
        self.s.color_cable(there, "blue")
        self.assertEqual((self.color(a, "1"), self.color(b, "1")), ("blue", "blue"))
        self.s.connect(port, c)                                 # the same cable, plugged in elsewhere
        self.assertEqual((self.color(a, "1"), self.color(b, "1"), self.color(c, "1")), ("blue", "", "blue"))
        copy = self.s.copy_network(self.s.network, "copy")
        self.assertEqual(sorted(p["color"] for d in self.s.devices(copy) for p in d["port_list"]), ["", "blue", "blue"])
        self.s.disconnect(port)
        self.assertEqual((self.color(a, "1"), self.color(c, "1")), ("", ""))

    def test_color_moves_into_an_uplink_group(self):
        r, sw = self.s.add_manual({"name": "r", "type": "router"}), self.s.add_manual({"name": "sw", "type": "switch"})
        port = self.s.device(r)["port_list"][0]["id"]
        self.s.connect(port, sw)
        self.s.color_cable(port, "red")
        group = self.s.new_uplink({"members": [r], "active": r})
        self.assertEqual((self.color(group, "1"), self.color(sw, "1"), self.color(r, "1")), ("red", "red", ""))

    def wait_for_ai(self, g, network):
        for _ in range(200):
            if not g.talk_state(network)["working"]:
                return g.talk_state(network)["failed"]
            time.sleep(0.01)
        self.fail("no answer")

    def test_opinion_about_the_network(self):
        a, b = self.s.add_manual({"name": "bar", "type": "switch", "notes": "old"}), self.s.add_manual({"name": "till"})
        self.s.connect(self.s.device(b)["port_list"][0]["id"], a)
        self.s.set_context(self.s.network, "a restaurant")
        self.s.set_setting("lang", "uk")
        asked, before = [], self.s.devices()
        ask = lambda config, prompt, system, schema=None: asked.append((prompt, system)) or f"<think>x</think>answer {len(asked)}"
        g, n = ai.Guesser(self.s), self.s.network
        with mock.patch.dict(ai.ASK, claude=ask):
            g.discuss(n, "")
            self.assertEqual(self.wait_for_ai(g, n), "")
            g.discuss(n, "What about the till?")
            self.assertEqual(self.wait_for_ai(g, n), "")
        self.assertIn(ai.OPINION, asked[0][0])
        self.assertIn(f"bar (ref {a}), port 1", asked[0][0])
        self.assertIn("a restaurant", asked[0][0])
        self.assertIn("in Ukrainian", asked[0][1])
        self.assertIn("answer 1", asked[1][0])
        self.assertTrue(asked[1][0].endswith("What about the till?"))
        self.assertEqual([m["text"] for m in self.s.talk(n)], ["", "answer 1", "What about the till?", "answer 2"])
        self.assertEqual(self.s.devices(), before)              # it only advises

        def fails(*args):
            raise ai.AIError("no luck")
        with mock.patch.dict(ai.ASK, claude=fails):
            g.discuss(n, "again?")
            self.assertEqual(self.wait_for_ai(g, n), "no luck")
        with mock.patch.dict(ai.ASK, claude=ask):
            g.discuss(n)                                        # the open question once more
            self.wait_for_ai(g, n)
        self.assertEqual(len(self.s.talk(n)), 6)
        with self.assertRaises(ValueError):
            g.discuss(n)
        g.forget_talk(n)
        self.assertEqual(self.s.talk(n), [])


if __name__ == "__main__":
    unittest.main()
