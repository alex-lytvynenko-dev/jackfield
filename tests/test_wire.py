"""Connections made of raw frames, against a small device that loses some. Run: python3 -m unittest discover tests"""
import asyncio
import random
import struct
import sys
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parents[1] / "agent"), str(Path(__file__).parent)]
from fake_device import DEV, IP, OURS, US, Device           # noqa: E402
from jackfield_agent import packets as pk, probe, wire      # noqa: E402

LL = pk.link_local_v6(DEV)


class Namespace:
    """As the probe sees it, see mac.Namespace."""

    def __init__(self, w):
        self.w = w

    async def connect(self, ip, port, scope, timeout):
        return await self.w.connect(ip, port, timeout)

    async def ask(self, ip, port, payload, wait, source_ip=None):
        return await self.w.ask(ip, port, payload, wait)


@unittest.skipIf(sys.platform == "win32", "the agent does not run on Windows yet")
class Wire(unittest.TestCase):
    def play(self, job, **device):
        async def go():
            d = Device(**device)
            d.wire.set_address(OURS)
            return await asyncio.wait_for(job(d), 60)
        return asyncio.run(go())

    def test_our_address_is_answered_for_and_no_other(self):
        sent = []
        w = wire.Wire(US, sent.append)
        ask = lambda ip: w.feed(pk.arp(1, DEV, IP, "00:00:00:00:00:00", ip))
        ask(OURS)
        self.assertEqual(sent, [])
        w.set_address(OURS)
        ask("192.168.50.1")
        self.assertEqual(sent, [])
        ask(OURS)
        a = pk.parse_arp(pk.parse_ethernet(sent[0])["payload"])
        self.assertEqual((a["op"], a["sha"], a["spa"], a["tha"], a["tpa"]), (2, US, OURS, DEV, IP))

    def test_web_page(self):
        async def job(d):
            d.services[80] = lambda got: b"HTTP/1.1 200 OK\r\nServer: Cam\r\n\r\n<title>Garden</title>" if got.endswith(b"\r\n\r\n") else None
            return await probe.http(Namespace(d.wire), IP, 80, 0), d
        (about, _), d = self.play(job)
        self.assertEqual(about, {"server": "Cam", "title": "Garden"})
        self.assertEqual(d.asked[0], IP)

    def test_over_ipv6_without_an_address_of_our_own(self):
        async def job(d):
            d.wire.set_address(None)
            d.wire.feed(pk.ping6_all_nodes(DEV))          # not for us, so nothing is learned from it
            with self.assertRaises(OSError):
                await d.wire.connect(LL, 80, 1)
            d.wire.learn(LL, DEV)
            d.services[80] = lambda got: b"HTTP/1.1 200 OK\r\n\r\n<title>six</title>" if got.endswith(b"\r\n\r\n") else None
            return await probe.http(Namespace(d.wire), LL, 80, 5)
        self.assertEqual(self.play(job)[0], {"title": "six"})

    def test_only_open_ports_are_reported(self):
        async def job(d):
            d.services = {22: lambda got: None, 8009: lambda got: None}
            found = await probe.ports(Namespace(d.wire), IP, 0)
            await asyncio.sleep(0.1)
            return found
        self.assertEqual(self.play(job), [22, 8009])

    def test_nobody_there(self):
        async def job(d):
            with self.assertRaises((OSError, asyncio.TimeoutError)):
                await d.wire.connect("192.168.50.99", 80, 1.2)
            self.assertEqual((d.wire.open, d.wire.waiting), ({}, {}))
        self.play(job)

    def transfer(self, size, **device):
        data = random.Random(3).randbytes(size) if hasattr(random.Random, "randbytes") else bytes(size)

        async def job(d):
            d.services[8729] = lambda got: got[::-1] if len(got) == size else None
            reader, writer = await asyncio.open_connection(sock=await d.wire.connect(IP, 8729, 10))
            writer.write(data)
            got = await reader.read(-1)
            writer.close()
            await asyncio.sleep(0.05)
            return got, d.wire.open
        got, left = self.play(job, **device)
        self.assertEqual(len(got), size)
        self.assertTrue(got == data[::-1])
        return left

    def test_much_data_both_ways(self):
        self.assertEqual(self.transfer(300000), {})

    def test_lost_frames_are_sent_again(self):
        self.transfer(20000, loss=0.04)

    def test_a_device_with_little_room(self):
        self.transfer(20000, window=500)

    def test_datagrams(self):
        async def job(d):
            return await d.wire.ask(IP, 137, b"who", 0.2), await d.wire.ask("239.255.255.250", 1900, b"all", 0.2), d.wire.ears
        one, all_, ears = self.play(job)
        self.assertEqual((one, all_, ears), ([(b"re:who", (IP, 137))], [(b"re:all", (IP, 1900))], {}))

    def test_a_closed_address_ends_its_connections(self):
        async def job(d):
            d.services[80] = lambda got: None
            reader, writer = await asyncio.open_connection(sock=await d.wire.connect(IP, 80, 1))
            d.wire.set_address(None)
            got = await reader.read()
            writer.close()
            return got, d.wire.open
        self.assertEqual(self.play(job), (b"", {}))

    def test_damaged_frames_do_no_harm(self):
        async def job(d):
            d.services[80] = lambda got: None
            sock, rnd = await d.wire.connect(IP, 80, 1), random.Random(1)
            c = next(iter(d.wire.open.values()))
            head = struct.pack("!HHIIBBHHH", 80, c.ours, c.rcv, c.nxt, 80, wire.ACK, 9, 0, 0)
            good = [wire.packet(DEV, US, IP, OURS, 6, head + b"data", 16), pk.arp(1, DEV, IP, US, OURS), pk.udp4(DEV, US, IP, OURS, 1, 2, b"x")]
            for _ in range(20000):
                f = bytearray(rnd.choice(good))
                for _ in range(rnd.randint(1, 6)):
                    f[rnd.randrange(12, len(f))] = rnd.randrange(256)
                d.wire.feed(bytes(f[:rnd.randint(0, len(f))]))
            sock.close()
        self.play(job)


if __name__ == "__main__":
    unittest.main()
