"""A simulated device at the other end of the cable, for test_wire.py and test_mac.py. It can lose frames."""
import asyncio
import random
import socket
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "agent"))
from jackfield_agent import packets as pk, wire      # noqa: E402

US, DEV, IP, OURS = "02:00:00:00:00:01", "00:11:32:aa:bb:cc", "192.168.50.7", "192.168.50.254"


class Device:
    """The other end of the cable: answers ARP and UDP, and serves TCP with a program on each port."""

    def __init__(self, loss=0.0, window=65535):
        self.wire = wire.Wire(US, self.receive)
        self.loss, self.window, self.rnd = loss, window, random.Random(5)
        self.services, self.talks, self.asked = {}, {}, []

    def send(self, frame):
        if self.rnd.random() >= self.loss:
            asyncio.get_running_loop().call_soon(self.wire.feed, frame)

    def receive(self, frame):
        if self.rnd.random() < self.loss:
            return
        eth = pk.parse_ethernet(frame)
        if eth["type"] == 0x806:
            a = pk.parse_arp(eth["payload"])
            self.asked.append(a["tpa"])
            if a["tpa"] == IP:
                self.send(pk.arp(2, DEV, IP, a["sha"], a["spa"], a["sha"]))
            return
        ip = (pk.parse_ipv4 if eth["type"] == 0x800 else pk.parse_ipv6)(eth["payload"])
        proto, body = ip["proto"], ip["payload"]
        pseudo = socket.inet_pton(socket.AF_INET6 if ":" in ip["src"] else socket.AF_INET, ip["src"]) + \
            socket.inet_pton(socket.AF_INET6 if ":" in ip["dst"] else socket.AF_INET, ip["dst"]) + struct.pack("!HH", proto, len(body))
        assert pk.checksum(pseudo + body) == 0, "checksum"
        if proto == 17:
            udp = pk.parse_udp(body)
            if ":" in ip["src"] or ip["src"] == "0.0.0.0":
                return
            return self.send(pk.udp4(DEV, US, IP, ip["src"], udp["dport"], udp["sport"], b"re:" + udp["payload"]))
        sport, dport, seq, ack, offset, flags, window = struct.unpack_from("!HHIIBBH", body)
        data, key = body[(offset >> 4) * 4:], (ip["src"], sport)

        def reply(flags, data=b"", at=None):
            t = self.talks.get(key)
            head = struct.pack("!HHIIBBHHH", dport, sport, (t["una"] if at is None else at) & 0xFFFFFFFF if t else ack,
                               t["rcv"] if t else (seq + 1) & 0xFFFFFFFF, 80, flags, self.window, 0, 0)
            self.send(wire.packet(DEV, US, ip["dst"], ip["src"], 6, head + data, 16))
        if flags & wire.SYN:
            if dport not in self.services:
                return reply(wire.RST | wire.ACK)
            self.talks.setdefault(key, {"una": 0xFFFFFFF0, "rcv": (seq + 1) & 0xFFFFFFFF, "in": b"", "out": None, "up": False, "end": False})
            return reply(wire.SYN | wire.ACK)
        t = self.talks.get(key)
        if not t or flags & wire.RST:
            return self.talks.pop(key, None)
        if not t["up"]:
            t["up"], t["una"] = True, (t["una"] + 1) & 0xFFFFFFFF
        done = wire.later(ack, t["una"])
        if t["out"] is not None and 0 < done <= len(t["out"]) + 1:
            t["out"], t["una"] = t["out"][done:], ack
        if seq == t["rcv"]:
            t["in"] += data
            t["rcv"] = (seq + len(data) + bool(flags & wire.FIN)) & 0xFFFFFFFF
            t["end"] |= bool(flags & wire.FIN)
        if t["out"] is None and (answer := self.services[dport](t["in"])) is not None:
            t["out"] = answer
            t["fin"] = True
        if t["out"] is not None and "sent" not in t:
            t["sent"] = t["una"]
            self.repeat(key, t, reply)
        self.push(t, reply)
        if data or flags & wire.FIN:
            reply(wire.ACK)

    def push(self, t, reply):
        while t["out"] and (at := wire.later(t["sent"], t["una"])) < min(len(t["out"]), 14600):
            part = t["out"][at:at + 1460]
            reply(wire.ACK, part, t["sent"])
            t["sent"] = (t["sent"] + len(part)) & 0xFFFFFFFF
        if t["out"] == b"" and t.pop("fin", False):
            reply(wire.FIN | wire.ACK)

    def repeat(self, key, t, reply):
        """What was not confirmed in time is sent again."""
        def again():
            if self.talks.get(key) is t and t["out"]:
                if t["una"] == t.get("before"):
                    t["sent"] = t["una"]
                    self.push(t, reply)
                t["before"] = t["una"]
                self.repeat(key, t, reply)
        asyncio.get_running_loop().call_later(0.1, again)
