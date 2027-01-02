"""The probe, on a Raspberry Pi or on the Mac itself: waits for a cable, identifies what is on it, keeps the findings for the control center."""
import argparse
import asyncio
import contextlib
import grp
import json
import logging
import os
import random
import select
import signal
import socket
import sqlite3
import subprocess
import sys
import time
import uuid
from ipaddress import IPv4Address, IPv4Interface

from . import __version__, probe
from . import packets as pk
from .session import Session

if sys.platform == "darwin":
    from . import mac as system
else:
    from . import netif as system

log = logging.getLogger("jackfield")
SOCKET = "/run/jackfield/agent.sock"
OUI_FILE = "/usr/lib/udev/hwdb.d/20-OUI.hwdb"
MDNS_NAMES = ["_services._dns-sd._udp.local", "_device-info._tcp.local", "_airplay._tcp.local", "_raop._tcp.local",
              "_googlecast._tcp.local", "_hap._tcp.local", "_ipp._tcp.local", "_printer._tcp.local",
              "_http._tcp.local", "_ssh._tcp.local", "_smb._tcp.local", "_workstation._tcp.local",
              "_companion-link._tcp.local", "_matter._tcp.local", "_esphomelib._tcp.local"]
# Usual factory addresses of devices with a fixed address that say nothing by themselves.
USUAL_IPS = ["192.168.0.1", "192.168.1.1", "192.168.2.1", "192.168.88.1", "192.168.100.1", "192.168.178.1",
             "192.168.8.1", "192.168.10.1", "192.168.0.254", "192.168.1.254", "10.0.0.1", "10.0.0.138",
             "192.168.1.10", "192.168.1.20", "192.168.1.64", "192.168.1.100", "192.168.1.108", "192.168.0.100"]


class Vendors:
    """The IEEE register that ships with systemd."""

    def __init__(self, path=OUI_FILE):
        self.table = {}
        with contextlib.suppress(OSError), open(path, encoding="utf-8", errors="replace") as f:
            prefix = None
            for line in f:
                if line.startswith("OUI:"):
                    prefix = line[4:].strip().rstrip("*")
                elif prefix and "ID_OUI_FROM_DATABASE=" in line:
                    self.table[prefix] = line.split("=", 1)[1].strip()

    def __call__(self, mac):
        digits = mac.replace(":", "").upper()
        for n in (9, 7, 6):
            if name := self.table.get(digits[:n]):
                return name
        return None


class Journal:
    """Events survive restarts and wait here while the Mac is asleep."""

    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.executescript("""PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS event(seq INTEGER PRIMARY KEY AUTOINCREMENT, session TEXT, type TEXT, body TEXT);
            CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);""")
        self.db.execute("INSERT OR IGNORE INTO meta VALUES('epoch', ?)", (uuid.uuid4().hex,))
        self.db.commit()
        self.epoch = self.db.execute("SELECT value FROM meta WHERE key='epoch'").fetchone()[0]
        self.waiters = set()

    def add(self, kind, session, /, **data):
        event = {"type": kind, "session": session, "time": time.time(), **data}
        if kind == "findings":  # only the latest findings of a session matter
            self.db.execute("DELETE FROM event WHERE session=? AND type='findings'", (session,))
        cur = self.db.execute("INSERT INTO event(session, type, body) VALUES(?,?,?)",
                              (session, kind, json.dumps(event, ensure_ascii=False)))
        self.db.execute("DELETE FROM event WHERE seq <= ?", (cur.lastrowid - 20000,))
        self.db.commit()
        for w in self.waiters:
            w.set()

    def get_meta(self, key):
        row = self.db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row and row[0]

    def set_meta(self, key, value):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (key, value))

    def since(self, seq):
        rows = self.db.execute("SELECT seq, body FROM event WHERE seq > ? ORDER BY seq LIMIT 200", (seq,))
        return [{"seq": s, **json.loads(b)} for s, b in rows]


class Agent:
    def __init__(self, port, journal, vendors, exclude_uplink=True):
        self.port, self.journal, self.vendors = port, journal, vendors
        self.ns = system.Namespace()
        self.session = self.sock = self.mac = None
        self.session_id, self.index = None, 0
        self.ready = asyncio.Event()        # the port is ours
        self.tasks, self.present = set(), False
        self.use_uplink = exclude_uplink
        self.uplink, self.speed = json.loads(journal.get_meta("uplink") or "{}"), None
        self.publishing = None
        self.reset_link_state()

    # ------------------------------------------------------------ port

    async def run(self):
        while not self.ns.adopt(self.port):
            log.info("waiting for port %s", self.port)
            await asyncio.sleep(2)
        monitor = self.ns.link_monitor(self.port)
        self.sock = self.ns.open(self.port)
        with self.ns.inside():
            sink = system.hold_dhcp_port()
            state = system.links()[self.port]
        self.sink, self.mac, self.index = sink, state["mac"], state["index"]
        self.present = True
        self.ready.set()
        self.journal.add("agent_start", None, version=__version__, port=self.port)
        loop = asyncio.get_running_loop()
        loop.add_reader(self.sock, self.on_frames)
        loop.add_reader(monitor, self.on_link, monitor)
        self.spawn(self.watch_uplink(), session=False)
        self.learn_uplink(system.uplink_facts(self.port) if self.use_uplink else {})
        if state["carrier"]:
            self.link_up()
        log.info("ready on %s (%s), cable %s", self.port, self.mac, "in" if state["carrier"] else "out")
        while self.present:
            await asyncio.sleep(1)
        raise SystemExit("The Ethernet port is gone. The adapter may have been unplugged.")

    async def watch_uplink(self):
        while True:
            if self.use_uplink:
                facts = await asyncio.to_thread(system.uplink_facts, self.port)
                self.learn_uplink(facts)
            await asyncio.sleep(20 if self.uplink.get("gateway_mac") else 2)

    def learn_uplink(self, facts):
        """Kept on disk too, so the reporting LAN is recognised even while Wi-Fi is down."""
        known = {**self.uplink, **{k: v for k, v in facts.items() if v}}
        if facts.get("gateway_ip") and facts["gateway_ip"] != self.uplink.get("gateway_ip") and not facts.get("gateway_mac"):
            known.pop("gateway_mac", None)      # another network: the old router's MAC no longer applies
        if known != self.uplink:
            self.uplink.clear()
            self.uplink.update(known)
            self.journal.set_meta("uplink", json.dumps(known))

    def on_link(self, monitor):
        with self.ns.inside():
            states = system.read_monitor(monitor)
            for state in states:
                info = (system.links() if state is None else state).get(self.port)
                if info is None:
                    continue
                if info["removed"]:
                    self.link_down()
                    self.present = False
                elif info["carrier"] and not self.session:
                    self.link_up()
                elif not info["carrier"] and self.session:
                    self.link_down()

    def spawn(self, job, session=True):
        task = asyncio.get_running_loop().create_task(job)
        if session:
            self.tasks.add(task)
            task.add_done_callback(self.tasks.discard)
        task.add_done_callback(lambda t: t.cancelled() or not t.exception() or
                               log.error("task failed", exc_info=t.exception()))
        return task

    def reset_link_state(self):
        self.xid = random.getrandbits(32)
        self.foreign_dhcp = self.serving = self.checked_main = False
        self.pending_offer = self.offer = None
        self.lease_frame_time = 0
        self.our_ip, self.probed, self.lan = None, set(), None

    def link_up(self):
        self.reset_link_state()
        with self.ns.inside(), contextlib.suppress(OSError):
            self.speed = system.speed(self.port)
        self.session_id = uuid.uuid4().hex
        self.session = Session(self.mac, time.monotonic(), self.uplink)
        self.journal.add("link_up", self.session_id, speed=self.speed)
        log.info("cable in, %s", self.speed)
        self.on_frames()
        self.spawn(self.hello())
        self.spawn(self.watch_session())

    def link_down(self):
        if not self.session:
            return
        self.publish(force=self.session.dirty)
        self.journal.add("link_down", self.session_id)
        log.info("cable out")
        for task in list(self.tasks):
            task.cancel()
        if self.publishing:
            self.publishing.cancel()
            self.publishing = None
        self.session = self.session_id = None
        with contextlib.suppress(Exception):
            self.ns.set_address(self.port, None)

    def send(self, frame):
        with contextlib.suppress(OSError):
            self.sock.send(frame)

    def stop(self):
        self.link_down()
        self.journal.db.close()
        os._exit(0)          # ends the namespace, which gives the port back

    # ------------------------------------------------------------ findings

    def publish(self, force=False):
        s = self.session
        if not s or not (s.dirty or force):
            return
        s.dirty = s.urgent = False
        self.journal.add("findings", self.session_id, speed=self.speed, **s.export(self.vendors))

    def publish_soon(self):
        """Key facts go out at once, details at most twice a second."""
        if self.session.urgent:
            self.publish()
        elif self.session.dirty and not self.publishing:
            def later():
                self.publishing = None
                self.publish()
            self.publishing = asyncio.get_running_loop().call_later(0.5, later)

    def on_frames(self):
        for _ in range(200):
            try:
                frame = self.sock.recv(65535)
            except (BlockingIOError, InterruptedError):
                break
            except OSError:      # ENETDOWN right after the cable is pulled
                break
            if not self.session:
                continue
            self.ns.feed(frame)
            eth = self.session.feed(frame, time.monotonic())
            if self.session.main_lan:
                self.stop_probing()
            elif eth:
                self.react(eth)
        if self.session:
            self.publish_soon()

    def stop_probing(self):
        if self.tasks:
            log.info("this is the reporting LAN: not analysed")
        for task in list(self.tasks):
            task.cancel()
        with contextlib.suppress(Exception):
            self.ns.set_address(self.port, None)
        self.our_ip = None

    def react(self, eth):
        if d := eth.get("dhcp"):
            self.on_dhcp(eth, d)
        ip = eth.get("ip")
        # Answer neighbour solicitations at once; the kernel's own address takes a second to settle.
        if ip and ip["proto"] == 58 and ip["payload"][:1] == b"\x87" and len(ip["payload"]) >= 24:
            if ip["payload"][8:24] == socket.inet_pton(socket.AF_INET6, pk.link_local_v6(self.mac)) and ip["src"] != "::":
                self.send(pk.neighbor_advert(self.mac, eth["src"], ip["src"]))

    # ------------------------------------------------------------ talking to the device

    async def hello(self):
        """Makes a quiet device show itself. Repeated, since many are still starting their port."""
        for n, pause in enumerate((0, 0.3, 0.7, 1, 2, 4, 8, 15)):
            await asyncio.sleep(pause)
            for ip in {self.uplink.get("gateway_ip"), self.uplink.get("ip")} - {None}:
                self.send(pk.arp_probe(self.mac, ip))
            self.send(pk.ping6_all_nodes(self.mac))
            self.send(pk.router_solicit(self.mac))
            self.send(pk.mdns_query6(self.mac, MDNS_NAMES))
            if not self.serving and not self.foreign_dhcp:
                self.send(pk.dhcp_client_frame(self.mac, self.xid, 1))
            if n in (2, 3, 5):      # not in the first second, while the reporting LAN may still be unrecognised
                self.send(pk.tplink_discovery(self.mac, self.our_ip or "169.254.77.77", n))
            if n in (1, 3, 5) and not any(":" not in i for h in self.session.hosts.values() for i in h.ips):
                for ip in USUAL_IPS:
                    self.send(pk.arp_probe(self.mac, ip))
            if self.our_ip:
                self.send(pk.mdns_query4(self.mac, self.our_ip, MDNS_NAMES))

    async def watch_session(self):
        """Decides, as facts come in, when to hand out an address and when to ask the device."""
        while True:
            await asyncio.sleep(0.1)
            s, age = self.session, time.monotonic() - self.session.started
            if age > 1 and self.offer and not self.our_ip:
                try:
                    await self.take_lease()
                except (OSError, ValueError, subprocess.SubprocessError) as e:
                    log.warning("could not use the offered address: %s", e)
                    self.offer = None
            if self.may_serve() and self.pending_offer and time.monotonic() - self.lease_frame_time < 5:
                pending, self.pending_offer = self.pending_offer, None
                self.serve(*pending)
            if age > 8 and not s.settled:
                s.settle()
                self.publish_soon()
            host = s.primary()
            if not host or age < 1:       # one second for the reporting LAN to be recognised
                continue
            v4 = [i for i in sorted(host.ips, key=lambda i: host.ips[i] == "dhcp request") if ":" not in i]
            v4 = [i for i in v4 if host.ips[i] != "dhcp request" or s.leased.get(host.mac) == i]
            v6 = [i for i in host.ips if i.startswith("fe80")]
            if v4 and (host.mac, v4[0]) not in self.probed and (not s.is_network() or self.our_ip or age > 6):
                self.probed.add((host.mac, v4[0]))
                self.spawn(self.ask_v4(host.mac, v4[0]))
            elif v6 and not v4 and age > 4 and (host.mac, v6[0]) not in self.probed:
                self.probed.add((host.mac, v6[0]))
                self.spawn(probe.device(self.ns, s, host.mac, v6[0], None, self.index, self.publish))

    async def ask_v4(self, mac, ip):
        if not self.our_ip or IPv4Address(self.our_ip) not in IPv4Interface(f"{ip}/24").network:
            await self.use_address(await self.free_address(ip), 16 if ip.startswith("169.254.") else 24)
        self.send(pk.mdns_query4(self.mac, self.our_ip, MDNS_NAMES))
        await probe.device(self.ns, self.session, mac, ip, self.our_ip, self.index, self.publish)

    async def free_address(self, ip):
        """An address in the device's own network that nobody answers for."""
        base, s = ip.rsplit(".", 1)[0], self.session
        known = {i for h in s.hosts.values() for i in h.ips} | {s.asked_gateway, ip}
        choices = [f"{base}.{n}" for n in (254, 253, 251, 249, 247, 243) if f"{base}.{n}" not in known]
        if not s.is_network():
            return choices[0]
        for choice in choices:
            self.send(pk.arp_probe(self.mac, choice))
            await asyncio.sleep(0.4)
            if not any(choice in h.ips for h in s.hosts.values()):
                return choice
        raise OSError("no free address found")

    async def use_address(self, ip, prefix):
        self.session.our_ips.add(ip)
        self.our_ip = ip
        self.ns.set_address(self.port, f"{ip}/{prefix}")

    # ------------------------------------------------------------ DHCP

    def may_serve(self):
        """Hand out addresses only to a single device that is wired straight to the Pi."""
        s = self.session
        return (not s.main_lan and not self.foreign_dhcp and not s.is_network() and len(s.hosts) == 1
                and time.monotonic() - s.started > 3)

    def on_dhcp(self, eth, d):
        now = time.monotonic()
        if d["op"] == 2:
            if d["server"] in self.session.our_ips:
                return
            self.foreign_dhcp, self.serving = True, False
            if d["xid"] == self.xid and d["mac"] == self.mac and d["kind"] == 2 and not self.offer:
                self.offer = d
            elif d["xid"] == self.xid and d["kind"] == 5 and self.offer:
                self.offer["acked"] = True
            return
        if d["kind"] == 3 and d["server"] and d["server"] not in self.session.our_ips:
            self.foreign_dhcp = True
            return
        if d["kind"] in (1, 3):
            self.pending_offer, self.lease_frame_time = (eth["src"], d), now
            if self.may_serve():
                self.pending_offer = None
                self.serve(eth["src"], d)

    def serve(self, src, d):
        """The device gets the very address it asks for, if it names one, so it keeps its own."""
        s, mac = self.session, d["mac"]
        wanted = s.leased.get(mac) or d["requested"] or d["ciaddr"]
        try:
            if not wanted or not IPv4Address(wanted).is_private or wanted.startswith("169.254."):
                wanted = "10.77.77.10"
        except ValueError:
            wanted = "10.77.77.10"
        base, last = wanted.rsplit(".", 1)
        ours = f"{base}.254" if last != "254" else f"{base}.253"
        if self.our_ip != ours:
            s.our_ips.add(ours)
            self.our_ip = ours
            self.ns.set_address(self.port, f"{ours}/24")
        self.serving = True
        s.leased[mac] = wanted
        kind = 2 if d["kind"] == 1 else 5
        options = [(53, bytes([kind])), (54, IPv4Address(ours).packed), (51, (600).to_bytes(4, "big")),
                   (1, b"\xff\xff\xff\0")]
        body = pk.dhcp(2, d["xid"], mac, options, yiaddr=wanted, siaddr=ours, ciaddr=d["ciaddr"] or "0.0.0.0")
        target = d["ciaddr"] or "255.255.255.255"
        self.send(pk.udp4(self.mac, mac if d["ciaddr"] else pk.BROADCAST, ours, target, 67, 68, body))
        if kind == 5:
            s.add_ip(mac, wanted, "leased by Pi")
            self.publish_soon()

    async def take_lease(self):
        """The far end runs a network of its own: join it properly, as any other device would."""
        d = self.offer
        for _ in range(3):
            self.send(pk.dhcp_client_frame(self.mac, self.xid, 3, d["yiaddr"], d["server"]))
            await asyncio.sleep(0.5)
            if d.get("acked"):
                prefix = IPv4Interface(f"0.0.0.0/{d['mask'] or '255.255.255.0'}").network.prefixlen
                await self.use_address(d["yiaddr"], prefix)
                self.lan = IPv4Interface(f"{d['yiaddr']}/{max(prefix, 24)}").network       # of a large one only the part around us
                self.spawn(self.sweep())
                return
        self.offer = None

    async def sweep(self):
        """Asks every address of the router's network who has it, as any device does before it talks to another.
        Never in the reporting LAN: that is recognised before an address is taken, and its range is left out as well."""
        s, lan = self.session, self.lan
        if not lan or s.main_lan or any(IPv4Address(ip) in lan for ip in (self.uplink.get("ip"), self.uplink.get("gateway_ip")) if ip):
            return
        for pause in (0, 3, 8):         # some are asleep and miss the first one
            await asyncio.sleep(pause)
            for ip in lan.hosts():
                if str(ip) != self.our_ip:
                    self.send(pk.arp(1, self.mac, self.our_ip, "00:00:00:00:00:00", str(ip)))
                    await asyncio.sleep(0.01)
            await asyncio.sleep(1)
            s.swept = {"network": str(lan), "time": time.time()}
            s.dirty = True
            self.publish_soon()

    def again(self):
        """Ask the connected device once more."""
        if self.session and not self.session.main_lan:
            self.probed.clear()
            self.spawn(self.hello())
            self.spawn(self.sweep())


# ---------------------------------------------------------------- control center connection

RELAYED = {8729}        # the encrypted API of a MikroTik


async def relay(agent, reader, writer, ip, port):
    """Passes a connection of the control center on to the device at the other end of the cable, and to no other.
    The control center signs in and encrypts by itself, so nothing of it can be read here."""
    s, sock, trouble = agent.session, None, "cable"
    host = s and not s.main_lan and s.primary()
    if host and ip in host.ips and port in RELAYED:
        trouble = "closed" if agent.our_ip else "address"
        if agent.our_ip:
            with contextlib.suppress(OSError, asyncio.TimeoutError):
                sock = await agent.ns.connect(ip, port, 0, 4)
    writer.write(json.dumps({"mac": agent.mac} if sock else {"error": trouble}).encode() + b"\n")
    await writer.drain()
    if not sock:
        return
    there, back = await asyncio.open_connection(sock=sock)

    async def copy(source, target):
        while data := await source.read(65536):
            target.write(data)
            await target.drain()
    jobs = [asyncio.ensure_future(copy(reader, back)), asyncio.ensure_future(copy(there, writer))]
    try:
        await asyncio.wait(jobs, timeout=60, return_when=asyncio.FIRST_COMPLETED)
        await writer.drain()
    finally:
        for job in jobs:
            job.cancel()
        await asyncio.gather(*jobs, return_exceptions=True)
        back.close()


async def serve_clients(agent, path, group=None, uid=None):
    async def client(reader, writer, ask=None):
        ready = asyncio.Event()

        async def commands():
            while line := await reader.readline():
                with contextlib.suppress(ValueError, AttributeError):
                    if json.loads(line).get("command") == "again":
                        agent.again()
        listener = None
        try:
            ask = ask or json.loads(await asyncio.wait_for(reader.readline(), 10))
            if "connect" in ask:
                return await relay(agent, reader, writer, *ask["connect"])
            listener = asyncio.create_task(commands())
            listener.add_done_callback(lambda _: ready.set())
            seq = int(ask.get("since", 0)) if ask.get("epoch") == agent.journal.epoch else 0
            agent.journal.waiters.add(ready)

            def write(item):
                writer.write(json.dumps(item, ensure_ascii=False).encode() + b"\n")
            write({"type": "hello", "epoch": agent.journal.epoch, "version": __version__, "port": agent.port})
            while not listener.done():
                ready.clear()
                while events := agent.journal.since(seq):
                    for e in events:
                        write(e)
                    seq = events[-1]["seq"]
                    await writer.drain()
                write({"type": "alive", "connected": bool(agent.session), "session": agent.session_id})
                await writer.drain()
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(ready.wait(), 5)
        except (OSError, ValueError, asyncio.TimeoutError):
            pass
        finally:
            agent.journal.waiters.discard(ready)
            if listener:
                listener.cancel()
            writer.close()

    with contextlib.suppress(FileNotFoundError):
        os.unlink(path)
    server = await asyncio.start_unix_server(client, path)
    if group:
        os.chown(path, 0, grp.getgrnam(group).gr_gid)
    os.chmod(path, 0o660 if group else 0o600)
    if uid is not None:     # last, since afterwards it is not ours to change
        os.chown(path, uid, -1)
    return server, client


def stream(path, since, epoch):
    """Run over SSH by the control center: joins its terminal to the agent's socket."""
    async def main():
        await pass_on(path, since, epoch)
        os._exit(0)
    try:
        asyncio.run(main())
    except (OSError, KeyboardInterrupt) as e:
        sys.exit(f"cannot reach the agent: {e}")


async def pass_on(path, since, epoch):
    """Until either side closes."""
    loop = asyncio.get_running_loop()
    reader, writer = await asyncio.open_unix_connection(path, limit=1 << 24)
    writer.write(json.dumps({"since": since, "epoch": epoch}).encode() + b"\n")

    async def up():
        stdin = asyncio.StreamReader()
        await loop.connect_read_pipe(lambda: asyncio.StreamReaderProtocol(stdin), sys.stdin)
        while line := await stdin.readline():
            writer.write(line)

    async def down():
        while line := await reader.readline():
            sys.stdout.buffer.write(line)
            sys.stdout.buffer.flush()
    await asyncio.wait({asyncio.ensure_future(up()), asyncio.ensure_future(down())},
                       return_when=asyncio.FIRST_COMPLETED)


def connect(path, ip, port):
    """Run over SSH by the control center: joins its terminal to a connection to the device on the cable."""
    with socket.socket(socket.AF_UNIX) as s:
        try:
            s.connect(path)
            s.sendall(json.dumps({"connect": [ip, port]}).encode() + b"\n")
            sources = [0, s]
            while True:
                for source in select.select(sources, [], [])[0]:
                    data = os.read(0, 65536) if source == 0 else s.recv(65536)
                    if not data:
                        return
                    if source == 0:
                        s.sendall(data)
                    else:
                        sys.stdout.buffer.write(data)
                        sys.stdout.buffer.flush()
        except OSError as e:
            sys.exit(f"cannot reach the agent: {e}")


async def work(port, state, path, group=None, check_uplink=True, vendors=OUI_FILE, client=None, lent=None):
    """The service itself. With a client, it ends when that one does. So it does when the port is lent to an account over a connection."""
    os.makedirs(state, exist_ok=True)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    journal = Journal(os.path.join(state, "events.db"))
    # A session left open by a crash or a power cut is closed now.
    last = journal.db.execute("SELECT session, type FROM event WHERE session IS NOT NULL ORDER BY seq DESC").fetchone()
    if last and last[1] != "link_down":
        journal.add("link_down", last[0], interrupted=True)
    agent = Agent(port, journal, Vendors(vendors), check_uplink)
    server, serve = await serve_clients(agent, path, group, lent and lent[0])
    for sig in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(sig, agent.stop)
    if client or lent:
        async def attend():
            try:
                await asyncio.wait_for(agent.ready.wait(), 20 if lent else None)
                if lent:
                    await serve(*await asyncio.open_connection(sock=lent[1]), lent[2])
                else:
                    await pass_on(path, *client)
            except (OSError, asyncio.TimeoutError) as e:
                log.warning("the connection ended: %r", e)
            with contextlib.suppress(OSError):
                os.unlink(path)
            agent.stop()
        attending = asyncio.ensure_future(attend())        # noqa: F841  (kept, so that it is not collected)
    async with server:
        await agent.run()


def local(a):
    """Run by the control center on this computer itself. On a Mac: the service and its only client in one program."""
    if sys.platform != "darwin":
        from . import lend
        return lend.stream(a.port, a.since, a.epoch)
    os.umask(0o077)
    try:
        asyncio.run(work(system.choose(a.port), a.state, a.socket, vendors=a.vendors, client=(a.since, a.epoch)))
    except system.Unavailable as e:
        sys.exit(str(e))
    except KeyboardInterrupt:
        pass


def main():
    parser = argparse.ArgumentParser(prog="jackfield-agent")
    sub = parser.add_subparsers(dest="mode", required=True)
    r = sub.add_parser("run")
    r.add_argument("--port", default="eth0")
    r.add_argument("--state", default="/var/lib/jackfield")
    r.add_argument("--socket", default=SOCKET)
    r.add_argument("--group")
    r.add_argument("--no-uplink-check", action="store_true", help="for tests only")
    s = sub.add_parser("stream")
    s.add_argument("--since", type=int, default=0)
    s.add_argument("--epoch", default="")
    s.add_argument("--socket", default=SOCKET)
    m = sub.add_parser("local", help="for this computer's own port: stream until the input closes")
    m.add_argument("--port", default="", help="such as en5; without it the port with a cable")
    m.add_argument("--state", required=True)
    m.add_argument("--socket", required=True)
    m.add_argument("--vendors", default="")
    m.add_argument("--since", type=int, default=0)
    m.add_argument("--epoch", default="")
    d = sub.add_parser("lend", help="on Linux, as root: started by systemd for a connection, see install-linux.sh")
    d.add_argument("--uid", type=int, required=True)
    d.add_argument("--state", required=True)
    c = sub.add_parser("connect")
    c.add_argument("ip")
    c.add_argument("port", type=int)
    c.add_argument("--socket", default=SOCKET)
    a = parser.parse_args()
    if a.mode == "stream":
        return stream(a.socket, a.since, a.epoch)
    if a.mode == "connect":
        return connect(a.socket, a.ip, a.port)
    logging.basicConfig(level=logging.INFO if a.mode == "run" else logging.WARNING, format="%(levelname)s %(message)s")
    if a.mode == "local":
        return local(a)
    if a.mode == "lend":
        from . import lend
        os.umask(0o077)
        return lend.main(a.uid, a.state, socket.socket(fileno=os.dup(0)))
    asyncio.run(work(a.port, a.state, a.socket, a.group, not a.no_uplink_check))
