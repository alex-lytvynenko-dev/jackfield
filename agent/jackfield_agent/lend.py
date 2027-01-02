"""This computer's own Ethernet port, on Linux. Two halves:

main() runs as root. systemd starts it for each connection of the control center to its socket, see agent/install-linux.sh. It moves the
port into a network namespace, as on a Pi, and ends with the connection. Then the kernel gives the port back, also after a crash.

stream() runs as the user, started by the control center. It asks for the port and passes the events on."""
import asyncio
import contextlib
import fcntl
import json
import os
import re
import socket
import sys
import threading
import time

from . import netif
from .mac import NOT_SET_UP, REASONS, Unavailable

DOOR = "/run/jackfield-port.sock"       # systemd listens here
FOLDER = "/run/jackfield-direct"        # agent.sock in it is for connections to a router on the cable, while the port is lent


# ---------------------------------------------------------------- as root

def choose(wanted):
    """The port named in Setup. Without one: the one with a cable in it, and of several the one that does not lead to the world."""
    ports = [p for p in netif.ethernet_ports() if not wanted or p == wanted]
    if not ports:
        raise Unavailable("no such port")
    ways, links = netif.ways_out(), netif.links()
    free = [p for p in ports if not netif.only_way_out(p, ways)]
    if not free:
        raise Unavailable("only way out")
    return min(free, key=lambda p: (not links.get(p, {}).get("carrier"), p in ways))


def alone(folder=FOLDER, patience=8):
    """One at a time. The one before may still be giving the port back."""
    lock = os.open(os.path.join(folder, "lock"), os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
    end = time.monotonic() + patience
    while True:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return lock
        except OSError:
            if time.monotonic() > end:
                os.close(lock)
                raise Unavailable("busy") from None
            time.sleep(0.1)


def question(client):
    """What the other half asks for, in its first line."""
    line = b""
    while not line.endswith(b"\n") and len(line) < 1000 and (c := client.recv(1)):
        line += c
    ask = json.loads(line)
    port, since, epoch = ask["port"], ask["since"], ask["epoch"]
    if not (isinstance(port, str) and re.fullmatch(r"[A-Za-z0-9_.-]{0,15}", port) and type(since) is int and isinstance(epoch, str)):
        raise ValueError("not a question")
    return port, since, epoch


def main(uid, state, client, folder=FOLDER):
    """Lends the port to one client until that goes away. uid is the account that may use it."""
    from .agent import work
    client.settimeout(10)
    spare = client.dup()        # still open when the service has closed its own
    lock = None
    try:
        wanted, since, epoch = question(client)
        lock = alone(folder)
        for _ in range(20):     # right after the one before has ended, the port may be a moment away
            ports = netif.ethernet_ports()
            if wanted in ports or ports and not wanted:
                break
            time.sleep(0.1)
        port = choose(wanted)
        client.setblocking(False)
        asyncio.run(work(port, state, os.path.join(folder, "agent.sock"), lent=(uid, client, {"since": since, "epoch": epoch})))
    except Unavailable as e:
        refuse(spare, str(e))
    except SystemExit:
        refuse(spare, "gone")
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"port not lent: {e!r}", file=sys.stderr, flush=True)
        refuse(spare, "failed")
    finally:
        if lock is not None:
            os.close(lock)


def refuse(client, error):
    with contextlib.suppress(OSError):
        client.settimeout(2)
        client.sendall(json.dumps({"error": error}).encode() + b"\n")


# ---------------------------------------------------------------- as the user

def stream(port, since, epoch, door=DOOR):
    """Passes events to the control center, and its commands back, until either side closes."""
    with socket.socket(socket.AF_UNIX) as s:
        try:
            s.connect(door)
        except OSError:
            sys.exit(NOT_SET_UP)
        s.sendall(json.dumps({"port": port, "since": since, "epoch": epoch}).encode() + b"\n")

        def commands():
            with contextlib.suppress(OSError):
                while line := sys.stdin.buffer.readline():
                    s.sendall(line)
            with contextlib.suppress(OSError):
                s.shutdown(socket.SHUT_WR)
        threading.Thread(target=commands, daemon=True).start()
        error = None
        with s.makefile("rb") as lines, contextlib.suppress(OSError):
            for line in lines:
                if line.startswith(b'{"error"'):
                    error = json.loads(line)["error"]
                    break
                sys.stdout.buffer.write(line)
                sys.stdout.buffer.flush()
    if error:
        print(REASONS.get(error, REASONS["failed"]), file=sys.stderr, flush=True)
    os._exit(1 if error else 0)     # without waiting for the thread, which may be waiting for the control center
