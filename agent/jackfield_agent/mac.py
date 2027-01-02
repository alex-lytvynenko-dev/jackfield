"""macOS network plumbing, the counterpart of netif.py: a port borrowed from macport.py, link state, facts about the Mac's own network."""
import contextlib
import fcntl
import json
import logging
import re
import socket
import struct
import subprocess
import threading
import time

from . import macport
from .wire import Wire

SIOCGIFMEDIA, IFM_AVALID, IFM_ACTIVE = 0xC02C6938, 1, 2
REASONS = {"no such port": "No Ethernet port was found on this Mac. Plug in a USB-Ethernet adapter.",
           "only way out": "This Mac has no other connection than its Ethernet port. Connect it by Wi-Fi or through a second port first.",
           "busy": "Another program is using the Ethernet port through Jackfield.",
           "gone": "The Ethernet port is gone. The adapter may have been unplugged.",
           "failed": "macOS did not hand over the Ethernet port."}     # on Linux the dashboard says Linux
NOT_SET_UP = "The Ethernet port of this Mac is not set up yet. Do it in Setup."
run = macport.run


class Unavailable(Exception):
    """Says why there is no port to work with."""


def carrier(ifname):
    """Whether a cable with something at the other end is in. Raises OSError when the port is gone."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        answer = fcntl.ioctl(s, SIOCGIFMEDIA, struct.pack("16s28x", ifname.encode()))
    status = struct.unpack_from("=i", answer, 24)[0]
    return status & (IFM_AVALID | IFM_ACTIVE) == IFM_AVALID | IFM_ACTIVE


def choose(wanted=""):
    """The port named in Setup, or else the one with a cable in it, or else the first."""
    ports = macport.ethernet_ports()
    if wanted:
        if wanted not in ports:
            raise Unavailable(REASONS["no such port"])
        return wanted

    def has_cable(port):
        with contextlib.suppress(OSError):
            return carrier(port)
        return False
    if not ports:
        raise Unavailable(REASONS["no such port"])
    return next(filter(has_cable, ports), next(iter(ports)))


class Namespace:
    """Keeps the cable apart from the Mac's networks. There are no namespaces in macOS, so the port is taken out of use
    there (macport.py), and everything the analyzer says on it is made in wire.py."""

    path = macport.SOCKET

    def __init__(self):
        self.lease = self.frames = self.wire = None

    def inside(self):
        return contextlib.nullcontext()

    def adopt(self, ifname):
        self.lease = socket.socket(socket.AF_UNIX)
        self.lease.settimeout(30)
        try:
            self.lease.connect(self.path)
        except OSError:
            raise Unavailable(NOT_SET_UP) from None
        try:
            with contextlib.suppress(BrokenPipeError):      # it may already have said that it is busy
                self.lease.sendall(json.dumps({"port": ifname}).encode() + b"\n")
            said, handles, _, _ = socket.recv_fds(self.lease, 1000, 1)
            answer = json.loads(said)
            if handles:
                self.lease.sendall(b"got it\n")
        except (OSError, ValueError):
            answer, handles = {}, []
        if not handles:
            raise Unavailable(REASONS.get(answer.get("error"), REASONS["failed"]))
        self.lease.setblocking(False)
        self.frames = socket.socket(fileno=handles[0])
        self.frames.setblocking(False)
        return True

    def open(self, ifname):
        def send(frame):
            with contextlib.suppress(OSError):
                self.frames.send(frame)
        self.wire = Wire(links()[ifname]["mac"], send)
        return self.frames

    def link_monitor(self, ifname):
        """A socket that becomes readable when the cable goes in or out. macOS tells changes of a port that it does not use
        unreliably, so the port is asked ten times a second, which costs next to nothing."""
        ours, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
        ours.setblocking(False)
        state = links()[ifname]

        def watch():
            while not state["removed"]:
                time.sleep(0.1)
                try:
                    now = {**state, "carrier": carrier(ifname), "removed": self.taken_back()}
                except OSError:
                    now = {**state, "carrier": False, "removed": True}
                if now != state:
                    state.update(now)
                    with contextlib.suppress(OSError):
                        theirs.send(json.dumps({ifname: now}).encode())
        threading.Thread(target=watch, daemon=True).start()
        return ours

    def taken_back(self):
        """macport.py says something only when it is over."""
        try:
            self.lease.recv(1000)
            return True
        except (BlockingIOError, InterruptedError):
            return False
        except OSError:
            return True

    def set_address(self, ifname, cidr):
        self.wire.set_address(cidr and cidr.split("/")[0])

    def feed(self, frame):
        self.wire.feed(frame)

    async def connect(self, ip, port, scope, timeout):
        return await self.wire.connect(ip, port, timeout)

    async def ask(self, ip, port, payload, wait, source_ip=None):
        return await self.wire.ask(ip, port, payload, wait)


def read_monitor(s):
    states = []
    with contextlib.suppress(BlockingIOError):
        while True:
            states.append(json.loads(s.recv(1000)))
    return states


def links():
    """{name: {index, mac, carrier, removed}} of the ports that have a MAC address."""
    found = {}
    for name, mac in re.findall(r"^(\w+): flags=(?:.*\n)(?:\t.*\n)*?\tether ([0-9a-f:]{17})", run("/sbin/ifconfig", "-a"), re.M):
        with contextlib.suppress(OSError):
            found[name] = {"index": socket.if_nametoindex(name), "mac": mac, "removed": False, "carrier": carrier(name)}
    return found


def hold_dhcp_port():
    """Not needed: without an address on the port the kernel answers nothing there."""


def parse_speed(text):
    """ "1000 Mb/s full duplex" from the media line of ifconfig."""
    m = re.search(r"media:.*?(\d+(?:\.\d+)?)(G?)[bB]ase\S*(?: <([^>]*)>)?", text)
    if not m:
        return None
    mbps = float(m[1]) * (1000 if m[2] else 1)
    return f"{mbps:.0f} Mb/s {'half' if 'half-duplex' in (m[3] or '') else 'full'} duplex"


def speed(ifname):
    try:
        return parse_speed(run("/sbin/ifconfig", ifname))
    except (OSError, subprocess.SubprocessError):
        return None


def parse_uplink(routes, exclude):
    """(port, router) of the Mac's own network, from "netstat -rnf inet". A VPN is not it, the network below the VPN is."""
    for line in routes.splitlines():
        p = line.split()
        if len(p) > 3 and p[0] == "default" and re.fullmatch(r"en\d+", p[3]) and p[3] != exclude and re.fullmatch(r"[\d.]+", p[1]):
            return p[3], p[1]
    return None, None


def full_mac(text):
    """arp leaves out leading zeros."""
    return ":".join(part.zfill(2) for part in text.lower().split(":"))


def uplink_facts(exclude):
    """The Mac's own network, so that it can be recognised on the cable and left alone."""
    try:
        dev, gateway = parse_uplink(run("/usr/sbin/netstat", "-rnf", "inet"), exclude)
        if not dev:
            return {}
        info = run("/sbin/ifconfig", dev)
        mac, ip = re.search(r"\tether ([0-9a-f:]{17})", info), re.search(r"\tinet ([\d.]+)", info)
        out = {"mac": mac and mac[1], "ip": ip and ip[1], "gateway_ip": gateway}
        known = subprocess.run(["/usr/sbin/arp", "-n", gateway], capture_output=True, text=True, timeout=10).stdout
        found = re.search(rf" at ([0-9a-fA-F:]+) on {dev}\b", known)
        out["gateway_mac"] = found and full_mac(found[1])
        if not found:           # an ordinary packet to the router makes the kernel learn its MAC
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.sendto(b"", (gateway, 9))
        return out
    except (OSError, subprocess.SubprocessError) as e:
        logging.getLogger("jackfield").warning("cannot read the data of the Mac's own network: %r", e)
        return {}
