"""Connections to the device on the cable without the help of the operating system, made of raw frames.

On a Pi the port has a network namespace of its own. macOS has none, and an address on the port would mix the cable with
the networks of the Mac: the same range may well be in use on the Wi-Fi. So on a Mac the port never gets an address.
The analyzer answers for its address itself and speaks just enough TCP and UDP to ask one device its questions."""
import asyncio
import contextlib
import random
import socket
import struct
from ipaddress import IPv4Address, IPv6Address, ip_address

from . import packets as pk

FIN, SYN, RST, PSH, ACK = 1, 2, 4, 8, 16
WINDOW, TRIES, LINGER = 65535, 6, 5.0
later = lambda a, b: (a - b) & 0xFFFFFFFF       # how far a is after b; more than half the range means before
is_after = lambda a, b: 0 < later(a, b) < 1 << 31


def packet(src_mac, dst_mac, src, dst, proto, payload, csum_at, ttl=64):
    """An Ethernet frame with an IPv4 or IPv6 packet."""
    if ":" in dst:
        return pk._ipv6(src_mac, dst_mac, src, dst, proto, payload, csum_at, ttl)
    a, b = IPv4Address(src).packed, IPv4Address(dst).packed
    csum = pk.checksum(a + b + struct.pack("!BBH", 0, proto, len(payload)) + payload) or 0xFFFF
    payload = payload[:csum_at] + struct.pack("!H", csum) + payload[csum_at + 2:]
    head = struct.pack("!BBHHHBBH", 0x45, 0, 20 + len(payload), random.getrandbits(16), 0x4000, ttl, proto, 0) + a + b
    head = head[:10] + struct.pack("!H", pk.checksum(head)) + head[12:]
    return pk.ethernet(dst_mac, src_mac, 0x0800, head + payload)


class Wire:
    """Our end of the cable. Feed it every frame; it answers those that are meant for our address."""

    def __init__(self, mac, send):
        self.mac, self.send_frame = mac, send
        self.ip = None                      # our IPv4 address on this cable
        self.macs, self.waiting = {}, {}    # who has which address
        self.open, self.ears = {}, {}       # TCP connections by (ip, port, our port), UDP by our port

    def set_address(self, ip):
        if ip != self.ip:
            self.ip = ip
            for c in list(self.open.values()):
                if ":" not in c.ip:
                    c.drop()
        if not ip:
            self.macs.clear()

    def source(self, ip):
        return pk.link_local_v6(self.mac) if ":" in ip else self.ip

    def feed(self, frame):
        eth = pk.parse_ethernet(frame)
        if not eth or eth["src"] == self.mac or not pk.is_unicast(eth["src"]):
            return
        if eth["type"] == 0x0806:
            if (arp := pk.parse_arp(eth["payload"])) and arp["spa"] != "0.0.0.0":
                self.learn(arp["spa"], arp["sha"])
            if arp and arp["op"] == 1 and self.ip and arp["tpa"] == self.ip:
                self.send_frame(pk.arp(2, self.mac, self.ip, arp["sha"], arp["spa"], arp["sha"]))
            return
        parse = {0x0800: pk.parse_ipv4, 0x86DD: pk.parse_ipv6}.get(eth["type"])
        ip = parse and parse(eth["payload"])
        if not ip or eth["dst"] != self.mac or ip["dst"] != self.source(ip["src"]):
            return
        if ":" in ip["src"]:
            self.learn(ip["src"], eth["src"])
        body = ip["payload"]
        if ip["proto"] == 6 and len(body) >= 20:
            sport, dport, seq, ack, offset, flags, window = struct.unpack_from("!HHIIBBH", body)
            if c := self.open.get((ip["src"], sport, dport)):
                c.receive(seq, ack, flags, window, body[(offset >> 4) * 4:])
            elif not flags & RST:       # left over from a connection that is gone
                taken = len(body) - (offset >> 4) * 4 + bool(flags & SYN) + bool(flags & FIN)
                self.segment(ip["src"], eth["src"], dport, sport, ack, seq + taken, RST | ACK, b"")
        elif ip["proto"] == 17 and (udp := pk.parse_udp(body)) and (ear := self.ears.get(udp["dport"])) is not None:
            ear.put_nowait((udp["payload"], (ip["src"], udp["sport"])))

    def learn(self, ip, mac):
        self.macs[ip] = mac
        if (w := self.waiting.get(ip)) and not w.done():
            w.set_result(mac)

    async def find(self, ip):
        """The MAC address behind an address."""
        for _ in range(3):
            if ip in self.macs:
                return self.macs[ip]
            if ":" in ip:           # only ever asked after the device spoke from it
                break
            if not (found := self.waiting.get(ip)):
                found = self.waiting[ip] = asyncio.get_running_loop().create_future()
                self.send_frame(pk.arp(1, self.mac, self.ip, "00:00:00:00:00:00", ip))
            try:
                with contextlib.suppress(asyncio.TimeoutError):
                    return await asyncio.wait_for(asyncio.shield(found), 0.3)
            finally:
                self.waiting.pop(ip, None)
        raise OSError("nobody has this address")

    def free_port(self, used):
        while (port := random.randrange(49152, 65536)) in used:
            pass
        return port

    def segment(self, ip, mac, sport, dport, seq, ack, flags, data, options=b"", window=0):
        head = struct.pack("!HHIIBBHHH", sport, dport, seq & 0xFFFFFFFF, ack & 0xFFFFFFFF, (20 + len(options)) << 2, flags, window, 0, 0)
        if source := self.source(ip):
            self.send_frame(packet(self.mac, mac, source, ip, 6, head + options + data, 16))

    async def connect(self, ip, port, timeout):
        """A socket that is connected to a service of the device."""
        if not self.source(ip):
            raise OSError("no address on this cable")

        async def go():
            c = Connection(self, ip, await self.find(ip), port)
            try:
                return await c.start()
            except BaseException:
                c.drop()
                if c.program:
                    c.program.close()
                raise
        return await asyncio.wait_for(go(), timeout)

    async def ask(self, ip, port, payload, wait):
        """One datagram out, all answers within the time back."""
        if not self.ip:
            return []
        group = ip_address(ip)
        try:
            mac = pk.mac_str(b"\x01\0\x5e" + bytes([group.packed[1] & 127]) + group.packed[2:]) if group.is_multicast else await self.find(ip)
        except OSError:
            return []
        ours, answers = self.free_port(self.ears), []
        ear = self.ears[ours] = asyncio.Queue()

        async def collect():
            while len(answers) < 20:
                answers.append(await ear.get())
        try:
            self.send_frame(pk.udp4(self.mac, mac, self.ip, ip, ours, port, payload, 1 if group.is_multicast else 64))
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(collect(), wait)
        finally:
            del self.ears[ours]
        return answers


class Connection:
    """One TCP connection. The program gets an ordinary socket, whose other end is served here."""

    def __init__(self, wire, ip, mac, port):
        self.wire, self.ip, self.mac, self.port = wire, ip, mac, port
        self.loop = asyncio.get_running_loop()
        self.ours = wire.free_port({k[2] for k in wire.open})
        self.key = (ip, port, self.ours)
        self.una = self.nxt = random.getrandbits(32)        # first byte not yet confirmed, and next one to send
        self.rcv = 0                                        # next byte expected
        self.room, self.size = 0, 1220 if ":" in ip else 1460
        self.out, self.inbox = bytearray(), bytearray()     # not yet confirmed by the device, not yet taken by the program
        self.eof = self.fin_sent = self.fin_seen = self.gone = False
        self.tries, self.timer = 0, None
        self.up = self.loop.create_future()
        self.program, self.end = None, None
        wire.open[self.key] = self

    async def start(self):
        self.transmit(SYN)
        self.arm()
        await self.up
        return self.program

    def transmit(self, flags, seq=None, data=b""):
        options = struct.pack("!BBH", 2, 4, self.size) if flags & SYN else b""
        self.wire.segment(self.ip, self.mac, self.ours, self.port, self.nxt if seq is None else seq, self.rcv, flags, data, options, self.space())

    def space(self):
        return max(0, WINDOW - len(self.inbox))

    # ------------------------------------------------------------ from the device

    def receive(self, seq, ack, flags, window, data):
        if not self.program:                        # waiting for the answer to our SYN
            if not flags & ACK or ack != (self.una + 1) & 0xFFFFFFFF:
                return
            if flags & RST:
                return self.drop(ConnectionRefusedError("refused"))
            if flags & SYN:
                self.una = self.nxt = ack
                self.rcv, self.room = (seq + 1) & 0xFFFFFFFF, window
                self.calm()
                self.program, self.end = socket.socketpair()
                for s in (self.program, self.end):
                    s.setblocking(False)
                self.transmit(ACK)
                self.loop.add_reader(self.end, self.from_program)
                if not self.up.done():
                    self.up.set_result(True)
            return
        if flags & RST:
            return self.drop() if seq == self.rcv or is_after(seq, self.rcv) else None
        if flags & SYN:                             # our confirmation was lost
            return self.transmit(ACK)
        if flags & ACK:
            self.room = window
            done = later(ack, self.una)
            if 0 < done <= later(self.nxt, self.una):
                del self.out[:done]
                self.una = ack
                self.calm()
            self.push()
        old = later(self.rcv, seq)
        if old < 1 << 31 and (data or flags & FIN):
            fresh = data[old:old + self.space()]
            end = old <= len(data) and len(fresh) == len(data[old:])
            if fresh:
                self.inbox += fresh
                self.rcv = (self.rcv + len(fresh)) & 0xFFFFFFFF
            if flags & FIN and end and not self.fin_seen:
                self.fin_seen, self.rcv = True, (self.rcv + 1) & 0xFFFFFFFF
            self.to_program()
        if (data or flags & FIN) and not self.gone:
            self.transmit(ACK)
        self.finish()

    def to_program(self):
        full = self.space() < self.size
        try:
            while self.inbox:
                del self.inbox[:self.end.send(self.inbox)]
        except (BlockingIOError, InterruptedError):
            return self.loop.add_writer(self.end, self.to_program)
        except OSError:             # the program is not interested any more
            return self.drop()
        self.loop.remove_writer(self.end)
        if full:                    # the device waits for this
            self.transmit(ACK)
        if self.fin_seen:
            with contextlib.suppress(OSError):
                self.end.shutdown(socket.SHUT_WR)

    # ------------------------------------------------------------ from the program

    def from_program(self):
        try:
            data = self.end.recv(65536)
        except (BlockingIOError, InterruptedError):
            return
        except OSError:
            data = b""
        if data:
            self.out += data
        else:
            self.eof = True
        if self.eof or len(self.out) > WINDOW:
            self.loop.remove_reader(self.end)
        self.push()
        self.finish()

    def push(self):
        """Sends what the device has room for."""
        if self.gone or self.fin_sent:
            return
        while (sent := later(self.nxt, self.una)) < min(len(self.out), self.room):
            part = bytes(self.out[sent:min(sent + self.size, self.room)])
            self.transmit(ACK | PSH, data=part)
            self.nxt = (self.nxt + len(part)) & 0xFFFFFFFF
        if self.eof and later(self.nxt, self.una) == len(self.out):
            self.transmit(FIN | ACK)
            self.nxt, self.fin_sent = (self.nxt + 1) & 0xFFFFFFFF, True
            self.loop.call_later(LINGER, self.drop)
        if not self.eof and len(self.out) <= WINDOW:
            self.loop.add_reader(self.end, self.from_program)
        if self.out or self.fin_sent and self.una != self.nxt:
            self.arm()

    # ------------------------------------------------------------ lost frames and the end

    def arm(self):
        if not self.timer and not self.gone:
            self.timer = self.loop.call_later(0.3 * 2 ** self.tries, self.again)

    def calm(self):
        self.tries = 0
        if self.timer:
            self.timer.cancel()
            self.timer = None

    def again(self):
        self.timer = None
        self.tries += 1
        if self.tries > TRIES:
            return self.drop(TimeoutError("no answer"))
        if not self.program:
            self.transmit(SYN, self.una)
        elif self.out:
            # The first part once more, or one byte when the device had no room: it then says how much it has now.
            self.transmit(ACK | PSH, self.una, bytes(self.out[:max(1, min(self.size, later(self.nxt, self.una)))]))
            if self.una == self.nxt:
                self.nxt = (self.nxt + 1) & 0xFFFFFFFF
        elif self.fin_sent and self.una != self.nxt:
            self.transmit(FIN | ACK, self.una)
        self.arm()

    def finish(self):
        if self.fin_sent and self.fin_seen and self.una == self.nxt and not self.inbox:
            self.drop()

    def drop(self, error=None):
        if self.gone:
            return
        self.gone = True
        self.calm()
        self.wire.open.pop(self.key, None)
        if self.program:
            if not (self.fin_sent and self.fin_seen):
                self.transmit(RST | ACK)
            self.loop.remove_reader(self.end)
            self.loop.remove_writer(self.end)
            self.end.close()
        if not self.up.done():
            if error:
                self.up.set_exception(error)
            else:
                self.up.cancel()
