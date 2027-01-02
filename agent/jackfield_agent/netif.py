"""Linux network plumbing: a private network namespace, link state, the raw socket. mac.py is its counterpart for macOS.
lend.py uses this computer's own port with it."""
import array
import asyncio
import contextlib
import ctypes
import fcntl
import logging
import os
import socket
import struct
import subprocess

if hasattr(os, "setns"):
    CLONE_NEWNET, _setns, _unshare = os.CLONE_NEWNET, os.setns, os.unshare
else:  # Python 3.11, as on Raspberry Pi OS 12
    CLONE_NEWNET, _libc = 0x40000000, ctypes.CDLL(None, use_errno=True)

    def _checked(result):
        if result:
            raise OSError(ctypes.get_errno(), os.strerror(ctypes.get_errno()))

    def _setns(fd, kind):
        _checked(_libc.setns(fd, kind))

    def _unshare(kind):
        _checked(_libc.unshare(kind))

NLMSG_DONE, NLMSG_ERROR, RTM_NEWLINK, RTM_GETLINK = 3, 2, 16, 18
IFLA_ADDRESS, IFLA_IFNAME = 1, 3
IFF_UP, IFF_LOWER_UP = 0x1, 0x10000
SOL_PACKET, PACKET_ADD_MEMBERSHIP, PACKET_MR_PROMISC, PACKET_IGNORE_OUTGOING = 263, 1, 1, 23


class Namespace:
    """The Ethernet port is moved in here, away from Wi-Fi and everything else on the Pi.

    The namespace belongs to this process: when the process ends, for whatever reason, the
    kernel removes the namespace and gives a physical port back to the system.
    """

    def __init__(self):
        self.host = os.open("/proc/thread-self/ns/net", os.O_RDONLY)
        _unshare(CLONE_NEWNET)
        self.private = os.open("/proc/thread-self/ns/net", os.O_RDONLY)
        # Nothing is ever forwarded, whatever the host's own setting is.
        for path in ("ipv4/ip_forward", "ipv6/conf/all/forwarding"):
            with contextlib.suppress(OSError), open(f"/proc/sys/net/{path}", "w") as f:
                f.write("0")
        run("ip", "link", "set", "lo", "up")
        _setns(self.host, CLONE_NEWNET)

    @contextlib.contextmanager
    def inside(self):
        _setns(self.private, CLONE_NEWNET)
        try:
            yield
        finally:
            _setns(self.host, CLONE_NEWNET)

    def adopt(self, ifname):
        """Take the port from the system. False when it is not there (yet)."""
        with self.inside():
            if ifname in links():
                return True
        if ifname not in links():
            return False
        run("ip", "link", "set", ifname, "netns", f"/proc/{os.getpid()}/fd/{self.private}")
        with self.inside():
            run("ip", "link", "set", ifname, "up")
        return True

    def open(self, ifname):
        with self.inside():
            return raw_socket(ifname)

    def link_monitor(self, ifname):
        with self.inside():
            return link_monitor()

    def set_address(self, ifname, cidr):
        with self.inside():
            run("ip", "-4", "addr", "flush", "dev", ifname)
            if cidr:
                run("ip", "addr", "add", cidr, "dev", ifname)

    def feed(self, frame):
        """The kernel sees the frames by itself."""

    async def connect(self, ip, port, scope, timeout):
        with self.inside():
            s = socket.socket(socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM)
        s.setblocking(False)
        target = (ip, port, 0, scope) if ":" in ip else (ip, port)
        try:
            await asyncio.wait_for(asyncio.get_running_loop().sock_connect(s, target), timeout)
            return s
        except BaseException:
            s.close()
            raise

    async def ask(self, ip, port, payload, wait, source_ip=None):
        """Send one datagram and collect the answers."""
        loop, answers = asyncio.get_running_loop(), []
        with self.inside():
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setblocking(False)

        async def collect():
            while len(answers) < 20:
                answers.append(await loop.sock_recvfrom(s, 4096))
        try:
            if source_ip:
                s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(source_ip))
            s.sendto(payload, (ip, port))
            await asyncio.wait_for(collect(), wait)
        except (OSError, asyncio.TimeoutError):
            pass
        finally:
            s.close()
        return answers


def run(*args):
    return subprocess.run(args, check=True, capture_output=True, text=True, timeout=10).stdout


def _has(ifname, what):
    return os.path.exists(f"/sys/class/net/{ifname}/{what}")


def ethernet_ports():
    """{device: name} of the Ethernet ports of this computer. Left out: Wi-Fi, a phone that shares its connection, and what exists only in
    the kernel."""
    found = {}
    for name in sorted(os.listdir("/sys/class/net")):
        if not _has(name, "device") or _has(name, "wireless") or _has(name, "phy80211") or name.startswith(("usb", "wl", "ww", "thunderbolt")):
            continue
        with contextlib.suppress(OSError), open(f"/sys/class/net/{name}/type") as f:
            if f.read().strip() == "1":
                found[name] = "USB-Ethernet" if "/usb" in os.path.realpath(f"/sys/class/net/{name}/device") else "Ethernet"
    return found


def ways_out():
    """The ports that lead to the world now, as far as the routes say."""
    routes = [line.split() for family in ("-4", "-6") for line in run("ip", family, "route", "show", "default").splitlines()]
    return {r[r.index("dev") + 1] for r in routes if "dev" in r}


def only_way_out(port, ways):
    """Whether this computer would lose its network without the port: it is part of a bridge or a bond, or every route to the world needs
    it. A VPN is not another way, since it runs over one of the others."""
    return _has(port, "master") or bool(ways) and not any(w != port and _has(w, "device") for w in ways)


def _parse_links(data):
    i, done = 0, False
    found = {}
    while i + 16 <= len(data):
        size, kind = struct.unpack_from("=IH", data, i)
        if size < 16:
            break
        if kind == NLMSG_DONE:
            done = True
        elif kind in (RTM_NEWLINK, 17):
            _, _, _, index, flags, _ = struct.unpack_from("=BBHiII", data, i + 16)
            j, name, mac = i + 32, None, None
            while j + 4 <= i + size:
                n, attr = struct.unpack_from("=HH", data, j)
                if n < 4:
                    break
                value = data[j + 4:j + n]
                if attr == IFLA_IFNAME:
                    name = value.rstrip(b"\0").decode()
                elif attr == IFLA_ADDRESS and len(value) == 6:
                    mac = ":".join(f"{b:02x}" for b in value)
                j += (n + 3) & ~3
            if name:
                found[name] = {"index": index, "mac": mac, "removed": kind == 17,
                               "carrier": bool(flags & IFF_UP and flags & IFF_LOWER_UP)}
        i += (size + 3) & ~3
    return found, done


def links():
    """Interfaces of the current namespace: {name: {index, mac, carrier}}."""
    with socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, 0) as s:
        s.settimeout(3)
        s.sendto(struct.pack("=IHHIIBBHiII", 32, RTM_GETLINK, 0x301, 1, 0, 0, 0, 0, 0, 0, 0), (0, 0))
        found, done = {}, False
        while not done:
            part, done = _parse_links(s.recv(1 << 18))
            found.update(part)
        return found


def link_monitor():
    """A socket that becomes readable the moment a link changes. Open it inside the namespace."""
    s = socket.socket(socket.AF_NETLINK, socket.SOCK_RAW | socket.SOCK_NONBLOCK, 0)
    s.bind((0, 1))  # RTMGRP_LINK
    return s


def read_monitor(s):
    """Every state the port went through since the last read, so a quick unplug is not missed."""
    states = []
    while True:
        try:
            states.append(_parse_links(s.recv(1 << 18))[0])
        except BlockingIOError:
            return states
        except OSError:      # buffer overrun: read the state afresh
            return states + [None]


def raw_socket(ifname):
    s = socket.socket(socket.AF_PACKET, socket.SOCK_RAW | socket.SOCK_NONBLOCK, socket.htons(3))
    with contextlib.suppress(OSError):
        s.setsockopt(SOL_PACKET, PACKET_IGNORE_OUTGOING, 1)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 21)
    s.bind((ifname, 3))
    index = socket.if_nametoindex(ifname)
    # Promiscuous, because a device may still send to the router it was unplugged from.
    s.setsockopt(SOL_PACKET, PACKET_ADD_MEMBERSHIP, struct.pack("iHH8s", index, PACKET_MR_PROMISC, 0, b""))
    return s


def hold_dhcp_port():
    """Keeps the kernel from refusing port 67. Open it inside the namespace."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("0.0.0.0", 67))
    return s


def speed(ifname):
    """Negotiated speed as text, for example "1000 Mb/s full duplex"."""
    data = array.array("B", struct.pack("=I", 1) + b"\0" * 40)
    request = struct.pack("16sP", ifname.encode(), data.buffer_info()[0]).ljust(40, b"\0")
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            fcntl.ioctl(s, 0x8946, request)
    except OSError:
        return None
    raw = data.tobytes()
    mbps = struct.unpack_from("=H", raw, 12)[0] | struct.unpack_from("=H", raw, 28)[0] << 16
    if mbps in (0, 0xFFFF, 0xFFFFFFFF):
        return None
    return f"{mbps} Mb/s {'full' if raw[14] else 'half'} duplex"


def uplink_facts(exclude):
    """The reporting LAN, read from the Pi's own tables so that it can be recognised and left alone."""
    try:
        import json
        routes = [r for r in json.loads(run("ip", "-j", "-4", "route", "show", "default")) if r.get("dev") != exclude]
        if not routes:
            return {}
        route = min(routes, key=lambda r: r.get("metric", 0))
        dev, gateway = route["dev"], route.get("gateway")
        info = json.loads(run("ip", "-j", "addr", "show", "dev", dev))[0]
        out = {"mac": info["address"], "gateway_ip": gateway,
               "ip": next((a["local"] for a in info["addr_info"] if a["family"] == "inet"), None)}
        if gateway:
            neigh = json.loads(run("ip", "-j", "neigh", "show", gateway, "dev", dev))
            out["gateway_mac"] = next((n["lladdr"] for n in neigh if n.get("lladdr")), None)
            if not out["gateway_mac"]:  # an ordinary packet to the router makes the kernel learn its MAC
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                    s.sendto(b"", (gateway, 9))
        return out
    except (OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError) as e:
        logging.getLogger("jackfield").warning("cannot read the reporting LAN's data: %r", e)
        return {}
