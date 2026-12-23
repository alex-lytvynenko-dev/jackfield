"""Frames in, findings out. Run: python3 -m unittest discover tests"""
import socket
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "agent"))
from jackfield_agent import packets as pk          # noqa: E402
from jackfield_agent.session import Session        # noqa: E402

PI, DEV, ROUTER, WLAN = "88:a2:9e:00:00:01", "00:11:32:aa:bb:cc", "50:c7:bf:00:00:09", "88:a2:9e:00:00:02"


def label(name):
    return b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\0"


def dhcp_ask(mac, kind, *more):
    options = [(53, bytes([kind])), (12, b"diskstation"), (55, bytes([1, 3, 6])), *more]
    return pk.udp4(mac, pk.BROADCAST, "0.0.0.0", "255.255.255.255", 68, 67, pk.dhcp(1, 7, mac, options))


def lldp(chassis, name, caps):
    tlv = lambda t, v: struct.pack("!H", t << 9 | len(v)) + v
    return pk.ethernet("01:80:c2:00:00:0e", chassis, 0x88CC, tlv(1, b"\x04" + pk.mac_bytes(chassis)) + tlv(2, b"\x05port 7") +
                       tlv(5, name) + tlv(7, struct.pack("!HH", caps, caps)) + tlv(0, b""))


class Findings(unittest.TestCase):
    def setUp(self):
        self.s = Session(PI, 0.0, {"mac": WLAN, "gateway_mac": ROUTER, "gateway_ip": "192.168.0.1"})

    def out(self, *frames):
        for n, f in enumerate(frames):
            self.s.feed(f, 0.01 * (n + 1))
        return self.s.export(lambda mac: "Vendor")

    def test_arp_gives_mac_and_ip_at_once(self):
        r = self.out(pk.arp(1, DEV, "10.1.2.3", "00:00:00:00:00:00", "10.1.2.1"))
        self.assertEqual((r["kind"], r["primary"]["mac"], r["primary"]["ip"]), ("device", DEV, "10.1.2.3"))
        self.assertEqual(r["primary"]["looks_for"], "10.1.2.1")
        self.assertTrue(self.s.urgent)
        self.assertEqual((r["first_mac_ms"], r["first_ip_ms"]), (10, 10))

    def test_dhcp_request_reveals_the_usual_address(self):
        r = self.out(dhcp_ask(DEV, 3, (50, socket.inet_aton("192.168.0.77")), (60, b"udhcp 1.2")))["primary"]
        self.assertEqual((r["ip"], r["ips"]["192.168.0.77"]), ("192.168.0.77", "dhcp request"))
        self.assertEqual((r["hostname"], r["dhcp_vendor_class"], r["dhcp_fingerprint"]), ("diskstation", "udhcp 1.2", "1,3,6"))

    def test_leased_address_is_marked_as_temporary(self):
        self.s.leased[DEV] = "10.77.77.10"
        r = self.out(pk.arp(1, DEV, "10.77.77.10", "00:00:00:00:00:00", "10.77.77.254"))["primary"]
        self.assertEqual(r["ips"], {"10.77.77.10": "leased by Pi"})

    def test_ipv6_ping_answer_identifies_a_silent_device(self):
        r = self.out(pk.ping6_all_nodes(DEV))["primary"]
        self.assertEqual((r["mac"], r["ip"]), (DEV, pk.link_local_v6(DEV)))

    def test_reporting_lan_is_forgotten(self):
        r = self.out(pk.arp(1, DEV, "192.168.0.5", "00:00:00:00:00:00", "192.168.0.1"),
                     pk.arp(2, ROUTER, "192.168.0.1", PI, "0.0.0.0", PI),
                     pk.arp(1, DEV, "192.168.0.5", "00:00:00:00:00:00", "192.168.0.1"))
        self.assertEqual((r["kind"], r["primary"], r["others"]), ("main_lan", None, []))

    def test_own_wifi_frames_on_the_cable_mean_reporting_lan(self):
        self.assertEqual(self.out(pk.arp(1, WLAN, "192.168.0.23", "00:00:00:00:00:00", "192.168.0.1"))["kind"], "main_lan")

    def test_switch_is_primary_over_the_devices_behind_it(self):
        sw = "4c:5e:0c:00:00:33"
        r = self.out(pk.arp(1, DEV, "10.0.0.5", "00:00:00:00:00:00", "10.0.0.1"), lldp(sw, b"attic-switch", 4),
                     pk.arp(1, "00:11:32:aa:bb:cd", "10.0.0.6", "00:00:00:00:00:00", "10.0.0.1"))
        self.assertEqual((r["kind"], r["primary"]["mac"], r["primary"]["hostname"]), ("network", sw, "attic-switch"))
        self.assertEqual(r["neighbor"]["port"], "port 7")
        self.assertEqual(len(r["others"]), 2)

    def test_devices_without_a_switch_in_sight_mean_an_unmanaged_one(self):
        ask = lambda mac, ip: pk.arp(1, mac, ip, "00:00:00:00:00:00", "10.0.0.99")
        r = self.out(ask(DEV, "10.0.0.5"), ask(ROUTER.replace("50", "54", 1), "10.0.0.6"))
        self.assertEqual((r["unmanaged"], bool(r["primary"])), ([], True))      # too early to tell
        self.s.settle()
        r = self.out()
        self.assertEqual((r["kind"], r["primary"], len(r["unmanaged"]), len(r["others"])), ("network", None, 2, 2))
        r = self.out(lldp("4c:5e:0c:00:00:33", b"sw", 4))
        self.assertEqual((r["unmanaged"], r["primary"]["hostname"]), ([], "sw"))

    def test_one_device_with_several_addresses_is_not_a_switch(self):
        self.s.settle()
        r = self.out(*(pk.ping6_all_nodes(m) for m in (DEV, DEV[:-2] + "cd", "02:42:ac:11:00:02")))
        self.assertEqual(r["unmanaged"], [])

    def test_router_that_announces_a_mac_per_port_is_one_device(self):
        port, lan = "4c:5e:0c:00:00:21", "4c:5e:0c:00:00:1e"
        mndp = b"\0" * 4 + b"".join(struct.pack("!HH", t, len(v)) + v for t, v in
                                    ((1, pk.mac_bytes(port)), (5, b"attic"), (17, socket.inet_aton("10.1.0.1"))))
        r = self.out(pk.udp4(port, pk.BROADCAST, "10.1.0.1", "255.255.255.255", 5678, 5678, mndp),
                     pk.arp(2, lan, "10.1.0.1", PI, "0.0.0.0", PI))
        self.assertEqual((r["primary"]["mac"], r["neighbor"]["name"], r["neighbor"]["mac"], r["others"]), (lan, "attic", lan, []))

    def test_spanning_tree_names_the_switch(self):
        sw, port = "4c:5e:0c:00:00:30", "4c:5e:0c:00:00:37"
        bpdu = b"\0\0\2\2\x3c" + b"\x80\0" + pk.mac_bytes("4c:5e:0c:99:99:99") + b"\0\0\0\4\x80\0" + pk.mac_bytes(sw) + b"\x80\7" + b"\0" * 9
        stp = pk.mac_bytes("01:80:c2:00:00:00") + pk.mac_bytes(port) + struct.pack("!H", 3 + len(bpdu)) + b"\x42\x42\3" + bpdu
        r = self.out(pk.arp(1, DEV, "10.0.0.5", "00:00:00:00:00:00", "10.0.0.1"), stp)
        self.assertEqual((r["primary"]["mac"], r["neighbor"]["port"], len(r["others"])), (sw, "7", 1))
        r = self.out(lldp("4c:5e:0c:00:00:31", b"sw", 4), stp)
        self.assertEqual((r["primary"]["mac"], r["neighbor"]["protocol"], len(r["others"])), ("4c:5e:0c:00:00:31", "LLDP", 1))

    def tplink(self, mac, model):
        tlv = lambda t, v: struct.pack("!HH", t, len(v)) + v
        body = tlv(1, model + b"\0") + tlv(2, b"attic\0") + tlv(3, pk.mac_bytes(mac)) + tlv(4, bytes([10, 0, 0, 2])) + tlv(10, b"\x08")
        head = struct.pack("!BB6s6sHIHHHHI", 1, 2, pk.mac_bytes(mac), pk.mac_bytes(PI), 1, 0, 36 + len(body), 0, 0, 0, 0)
        return pk.udp4(mac, pk.BROADCAST, "10.0.0.2", "255.255.255.255", 29808, 29809, pk.tplink_scramble(head + body + b"\xff\xff\0\0"))

    def test_tplink_smart_switches(self):
        first, second = "50:c7:bf:00:01:01", "50:c7:bf:00:02:01"
        r = self.out(pk.arp(1, DEV, "10.0.0.5", "00:00:00:00:00:00", "10.0.0.1"), self.tplink(first, b"TL-SG108E"), self.tplink(second, b"TL-SG105E"))
        self.assertEqual((r["primary"]["mac"], r["primary"]["switch"]["model"], r["neighbor"]["ports"]), (first, "TL-SG108E", 8))
        self.assertEqual({o["mac"]: o.get("switch", {}).get("model") for o in r["others"]}, {DEV: None, second: "TL-SG105E"})
        ask = pk.parse_ethernet(pk.tplink_discovery(PI, "10.0.0.9", 3))["payload"][28:]
        self.assertEqual(pk.tplink_scramble(ask)[:2] + pk.tplink_scramble(ask)[-4:], b"\1\0\xff\xff\0\0")
        self.assertEqual(pk.parse_tplink(b"garbage" * 9), {})

    def test_foreign_dhcp_server_is_a_network(self):
        other = "52:54:00:00:00:01"
        opts = [(53, b"\2"), (54, socket.inet_aton("10.9.0.1")), (3, socket.inet_aton("10.9.0.1")), (1, b"\xff\xff\xff\0")]
        r = self.out(pk.udp4(other, PI, "10.9.0.1", "10.9.0.50", 67, 68, pk.dhcp(2, 7, PI, opts, yiaddr="10.9.0.50")))
        self.assertEqual((r["kind"], r["primary"]["mac"], r["primary"]["ip"]), ("network", other, "10.9.0.1"))

    def test_mdns_name_service_and_model(self):
        rr = lambda n, t, d: label(n) + struct.pack("!HHIH", t, 1, 9, len(d)) + d
        dns = struct.pack("!HHHHHH", 0, 0x8400, 0, 3, 0, 0) + rr("tv.local", 1, socket.inet_aton("10.0.0.8"))
        dns += rr("_googlecast._tcp.local", 12, label("x._googlecast._tcp.local")) + rr("x.local", 16, b"\x07md=Bidi")
        r = self.out(pk.udp4(DEV, "01:00:5e:00:00:fb", "10.0.0.8", "224.0.0.251", 5353, 5353, dns))["primary"]
        self.assertEqual((r["hostname"], r["ip"], r["mdns_details"]), ("tv", "10.0.0.8", {"x": ["md=Bidi"]}))
        self.assertEqual(r["services"], ["x._googlecast._tcp"])

    def test_damaged_frames_do_no_harm(self):
        import random
        rnd = random.Random(1)
        good = [dhcp_ask(DEV, 1), lldp(DEV, b"n", 4), pk.mdns_query6(DEV, ["a.local"]), pk.ping6_all_nodes(DEV),
                pk.udp4(DEV, pk.BROADCAST, "10.0.0.8", "10.0.0.255", 137, 137, pk.nbstat_query())]
        for _ in range(20000):
            f = bytearray(rnd.choice(good))
            for _ in range(rnd.randint(1, 6)):
                f[rnd.randrange(12, len(f))] = rnd.randrange(256)
            self.s.feed(bytes(f[:rnd.randint(0, len(f))]), 1.0)
        self.s.export(lambda m: None)

    def test_checksums(self):
        f = pk.udp4(PI, DEV, "10.0.0.1", "10.0.0.2", 1, 2, b"abc")
        self.assertEqual(pk.checksum(f[14:34]), 0)


if __name__ == "__main__":
    unittest.main()
