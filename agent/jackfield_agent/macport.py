"""Lends an Ethernet port of this Mac to the analyzer. The only part that runs as root, installed by agent/install-mac.sh.

While a port is lent, macOS does not use it: its network service is switched off, so that the Mac never takes an address
or its internet connection from the cable. The analyzer gets the raw frames of that one port and nothing else. The port
goes back to macOS when the analyzer lets go of it or ends for whatever reason.

This file runs by itself and needs nothing but Python 3.9."""
import contextlib
import fcntl
import json
import os
import re
import select
import signal
import socket
import struct
import subprocess
import sys

SOCKET = "/var/run/jackfield.sock"
NOTE = "/var/db/jackfield/switched-off.json"        # which services to switch on again, also after a crash or a power cut
FRAMES = 1 << 20                                    # room for frames that wait to be read

BIOCSBLEN, BIOCPROMISC, BIOCSETIF = 0xC0044266, 0x20004269, 0x8020426C
BIOCIMMEDIATE, BIOCSHDRCMPLT, BIOCSSEESENT = 0x80044270, 0x80044275, 0x80044277
SIOCGIFFLAGS, SIOCSIFFLAGS, IFF_UP = 0xC0206911, 0x80206910, 1


class Refused(Exception):
    """Says why a port is not lent."""


def run(*args):
    return subprocess.run(args, check=True, capture_output=True, text=True, timeout=20).stdout


# ---------------------------------------------------------------- the ports of this Mac

# Not for a cable to a device: Wi-Fi, the Thunderbolt sockets themselves, a phone, and the ports named "Ethernet Adapter (en4)",
# which a Mac with Apple silicon has inside and never connects.
OTHERS = re.compile(r"Wi-?Fi|AirPort|Thunderbolt (\d+|Bridge)$|iPhone|iPad|Bluetooth|Ethernet Adapter \(en\d+\)$", re.I)


def parse_ports(text):
    """{device: name} of the Ethernet ports, from "networksetup -listallhardwareports"."""
    found = re.findall(r"^Hardware Port: (.+)\nDevice: (en\d+)$", text, re.M)
    return {device: name for name, device in found if not OTHERS.match(name)}


def ethernet_ports():
    return parse_ports(run("/usr/sbin/networksetup", "-listallhardwareports"))


def parse_services(text, port):
    """The network services of a port that are switched on, from "networksetup -listnetworkserviceorder"."""
    found = re.findall(r"^\((\d+|\*)\) (.+)\n\(Hardware Port: .*, Device: (.*)\)$", text, re.M)
    return [name for mark, name, device in found if device == port and mark != "*"]


def only_way_out(routes, port):
    """Whether the Mac reaches its network through this port alone, from "netstat -rnf inet"."""
    ways = {line.split()[3] for line in routes.splitlines() if line.startswith("default") and len(line.split()) > 3}
    return port in ways and not any(re.match(r"en\d", w) for w in ways - {port})


# ---------------------------------------------------------------- taking a port from macOS and giving it back

def switch(service, on):
    run("/usr/sbin/networksetup", "-setnetworkserviceenabled", service, "on" if on else "off")


def switched_off():
    try:
        with open(NOTE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def take(port):
    services = parse_services(run("/usr/sbin/networksetup", "-listnetworkserviceorder"), port)
    if services:
        os.makedirs(os.path.dirname(NOTE), exist_ok=True)
        known = switched_off()
        with open(NOTE, "w", encoding="utf-8") as f:       # first the note, so that no crash can leave a service off
            json.dump(known + [s for s in services if s not in known], f)
            f.flush()
            os.fsync(f.fileno())
    for service in services:
        switch(service, False)


def give_back():
    failed = []
    for service in switched_off():
        try:
            switch(service, True)
        except (OSError, subprocess.SubprocessError) as e:
            failed.append(service)
            print(f"could not switch on {service!r}: {getattr(e, 'stdout', None) or e}", file=sys.stderr, flush=True)
    if not failed:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(NOTE)


def keep_up(port):
    """The port must be on, although macOS has no use for it now."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        name = port.encode()
        flags = struct.unpack_from("=H", fcntl.ioctl(s, SIOCGIFFLAGS, struct.pack("16s16x", name)), 16)[0]
        if not flags & IFF_UP:
            fcntl.ioctl(s, SIOCSIFFLAGS, struct.pack("=16sH14x", name, flags | IFF_UP))


# ---------------------------------------------------------------- raw frames

def open_frames(port):
    """A BPF device on the port, and the size of its buffer."""
    for n in range(256):
        try:
            bpf = os.open(f"/dev/bpf{n}", os.O_RDWR)
            break
        except OSError as e:
            if n == 255 or not os.path.exists(f"/dev/bpf{n}") and n > 0:
                raise Refused(f"no free /dev/bpf: {e}") from None
    try:
        size = struct.unpack("=I", fcntl.ioctl(bpf, BIOCSBLEN, struct.pack("=I", 1 << 18)))[0]
        fcntl.ioctl(bpf, BIOCSETIF, struct.pack("16s16x", port.encode()))
        for option, value in ((BIOCIMMEDIATE, 1), (BIOCSHDRCMPLT, 1), (BIOCSSEESENT, 0)):
            fcntl.ioctl(bpf, option, struct.pack("=I", value))
        with contextlib.suppress(OSError):      # a device may still send to the router it was unplugged from
            fcntl.ioctl(bpf, BIOCPROMISC)
        return bpf, size
    except BaseException:
        os.close(bpf)
        raise


def split_frames(data):
    """One read from BPF holds several frames, each behind a header and padded to four bytes."""
    at = 0
    while at + 18 <= len(data):
        length, _, head = struct.unpack_from("=IIH", data, at + 8)
        if head < 18:
            return
        yield data[at + head:at + head + length]
        at += (head + length + 3) & ~3


# ---------------------------------------------------------------- service

def answer(client, **data):
    client.sendall(json.dumps(data).encode() + b"\n")


def lend(listener, client, port, ports):
    if port not in ports():
        raise Refused("no such port")
    if only_way_out(run("/usr/sbin/netstat", "-rnf", "inet"), port):
        raise Refused("only way out")
    bpf, ours = None, None
    try:
        take(port)
        keep_up(port)
        bpf, size = open_frames(port)
        ours, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
        for s in (ours, theirs):
            s.setblocking(False)
            for option in (socket.SO_SNDBUF, socket.SO_RCVBUF):
                s.setsockopt(socket.SOL_SOCKET, option, FRAMES)
        socket.send_fds(client, [b'{"ok": true}\n'], [theirs.fileno()])
        # macOS can break a socket whose sender closes it before it has arrived, so the agent confirms it first.
        try:
            if not client.recv(100):
                return
        finally:
            theirs.close()
        while True:
            ready = select.select([listener, client, bpf, ours], [], [], 1)[0]
            if client in ready and not client.recv(100):
                return
            if bpf in ready:
                for frame in split_frames(os.read(bpf, size)):
                    with contextlib.suppress(OSError):      # full: lost, as on any cable
                        ours.send(frame)
            if ours in ready:
                with contextlib.suppress(OSError):          # no cable
                    os.write(bpf, ours.recv(65535))
            if listener in ready:
                other, _ = listener.accept()
                with other, contextlib.suppress(OSError):
                    answer(other, error="busy")
            if not ready:
                keep_up(port)       # fails when the adapter was unplugged from the Mac
    finally:
        if ours:
            ours.close()
        if bpf is not None:
            os.close(bpf)
        give_back()


def serve(uid, path=SOCKET, ports=ethernet_ports):
    give_back()
    with contextlib.suppress(FileNotFoundError):
        os.unlink(path)
    os.umask(0o077)
    with socket.socket(socket.AF_UNIX) as listener:
        listener.bind(path)
        os.chown(path, uid, -1)         # only the user who installed it may ask
        listener.listen(4)
        while True:
            client, _ = listener.accept()
            with client:
                try:
                    client.settimeout(5)
                    port = json.loads(client.recv(1000))["port"]
                    lend(listener, client, port, ports)
                except Refused as e:
                    with contextlib.suppress(OSError):
                        answer(client, error=str(e))
                except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as e:
                    print(f"port no longer lent: {e!r}", file=sys.stderr, flush=True)
                    with contextlib.suppress(OSError):
                        answer(client, error="failed")


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit())        # so that the port goes back then as well
    if sys.argv[1] == "restore":
        give_back()
    else:
        serve(int(sys.argv[1]))
