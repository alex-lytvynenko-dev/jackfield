"""The agent against real Linux networking, without root and without touching the machine's own network:
    unshare -Urn python3 tests/linux_net.py fixed|dhcp|router|lan|switch
Each scenario has its own sandbox, so all can run side by side.
A veth pair plays the cable; a second namespace plays the device."""
import atexit
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

AGENT = Path(__file__).parents[1] / "agent"
sys.path.insert(0, str(AGENT))
from jackfield_agent import netif, packets as pk     # noqa: E402

sh = lambda c: subprocess.run(c, shell=True, check=True)
tmp = tempfile.mkdtemp()
failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name, detail, flush=True)
    if not ok:
        failures.append(name)


scenario = sys.argv[1]
device = subprocess.Popen(["unshare", "-n", "sleep", "60"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
atexit.register(device.kill)
time.sleep(0.3)
in_dev = f"nsenter -t {device.pid} -n "
sh("ip link set lo up; ip link add eth0 type veth peer name dev0")
sh(f"ip link set dev0 netns {device.pid}")
# The reporting LAN: "wlan0" here, its router in the device namespace.
sh("ip link add wlan0 type veth peer name lan0")
sh(f"ip link set lan0 netns {device.pid}")
sh("ip addr add 192.168.0.23/24 dev wlan0; ip link set wlan0 up")
sh(in_dev + "sh -c 'echo 1 >/proc/sys/net/ipv4/conf/all/arp_ignore; ip link set lo up; ip link add br0 type bridge; ip link set lan0 master br0; ip link set lan0 up; "
   "ip addr add 192.168.0.1/24 dev br0; ip link set br0 up'")
sh("ip route add default via 192.168.0.1 dev wlan0; ping -c1 -W2 192.168.0.1 >/dev/null")

agent = subprocess.Popen([sys.executable, "-m", "jackfield_agent", "run", "--port", "eth0", "--state", tmp,
                          "--socket", tmp + "/a.sock"], cwd=AGENT)
atexit.register(agent.kill)
events, news = [], threading.Condition()


def listen():
    for _ in range(100):
        s = socket.socket(socket.AF_UNIX)
        try:
            s.connect(tmp + "/a.sock")
            break
        except OSError:
            time.sleep(0.1)
    s.sendall(b'{"since": 0, "epoch": ""}\n')
    for line in s.makefile():
        with news:
            events.append((time.time(), json.loads(line)))
            news.notify_all()


threading.Thread(target=listen, daemon=True).start()


def until(test, timeout, start):
    with news:
        def hit():
            return next(((t, e) for t, e in events[start:] if test(e)), None)
        news.wait_for(hit, timeout)
        return hit() or (None, None)


def findings(test):
    return lambda e: e["type"] == "findings" and test(e)


def dev_socket():
    """A raw socket on the device's end of the cable."""
    fd = os.open(f"/proc/{device.pid}/ns/net", os.O_RDONLY)
    own = os.open("/proc/self/ns/net", os.O_RDONLY)
    netif._setns(fd, netif.CLONE_NEWNET)
    s = netif.raw_socket("dev0")
    mac = netif.links()["dev0"]["mac"]
    netif._setns(own, netif.CLONE_NEWNET)
    s.setblocking(True)
    return s, mac


def unplug():
    n, t = len(events), time.time()
    sh(in_dev + "ip link set dev0 down")
    at, _ = until(lambda e: e["type"] == "link_down", 3, n)
    check("unplug is reported", at is not None, f"{(at or 0) - t:.3f} s" if at else "")
    sh(in_dev + "ip addr flush dev dev0")


time.sleep(1.5)
check("the port left the normal network", "eth0" not in netif.links())

WEB = """
import http.server
class H(http.server.BaseHTTPRequestHandler):
    server_version = 'TestCam/1'
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b'<title>Garden camera</title>')
http.server.HTTPServer(('0.0.0.0', 80), H).serve_forever()"""


ECHO = """
import socket
s = socket.create_server(('0.0.0.0', 8729))
while True:
    c, _ = s.accept()
    while data := c.recv(65536):
        c.sendall(data)"""


def fixed():
    # a device with a fixed address and a web server
    n = len(events)
    sh(in_dev + "ip addr add 192.168.50.7/24 dev dev0")
    web = subprocess.Popen(in_dev.split() + [sys.executable, "-c", WEB], stderr=subprocess.DEVNULL)
    time.sleep(0.5)
    t = time.time()
    sh(in_dev + "ip link set dev0 up")
    subprocess.Popen((in_dev + "ping -c2 -W1 192.168.50.1").split(), stdout=subprocess.DEVNULL)
    at, _ = until(lambda e: e["type"] == "link_up", 3, n)
    check("plug-in is reported", at is not None, f"{(at or 0) - t:.3f} s")
    at, _ = until(findings(lambda e: e["primary"]), 5, n)
    check("MAC address", at is not None, f"{(at or 0) - t:.3f} s")
    at, _ = until(findings(lambda e: e["primary"] and e["primary"]["ip"] == "192.168.50.7"), 8, n)
    check("fixed IP address", at is not None, f"{(at or 0) - t:.3f} s")
    at, e = until(findings(lambda e: e["primary"] and e["primary"].get("web")), 12, n)
    check("web page title over the cable", e and e["primary"]["web"]["80"] == {"server": "TestCam/1 Python/" + sys.version.split()[0], "title": "Garden camera"}, f"{(at or 0) - t:.1f} s")
    web.terminate()
    # the control center reaches one service of the device through the agent, and nothing else
    echo = subprocess.Popen(in_dev.split() + [sys.executable, "-c", ECHO])
    time.sleep(0.5)

    def through(ip, port, data=b""):
        p = subprocess.Popen([sys.executable, "-m", "jackfield_agent", "connect", ip, str(port), "--socket", tmp + "/a.sock"], cwd=AGENT,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        first = json.loads(p.stdout.readline())
        threading.Thread(target=lambda: (p.stdin.write(data), p.stdin.flush()), daemon=True).start()
        got = p.stdout.read(len(data)) if "mac" in first else b""
        p.kill()
        return first, got
    data = os.urandom(300000)
    first, got = through("192.168.50.7", 8729, data)
    check("a connection is passed on", got == data, str(first))
    check("but not to other services or addresses", all("error" in through(*x)[0] for x in (("192.168.50.7", 80), ("192.168.0.1", 8729))))
    echo.kill()
    unplug()


def dhcp():
    # a DHCP client that asks for the address it has at home, which is also a reporting LAN address
    n = len(events)
    s, mac = dev_socket()
    sh(in_dev + "ip link set dev0 up")
    got, stop = {}, threading.Event()


    def dhcp_client():
        s.settimeout(0.5)
        ask = pk.dhcp(1, 99, mac, [(53, b"\3"), (50, socket.inet_aton("192.168.0.77")), (12, b"printer")])
        while not stop.is_set():
            try:
                s.send(pk.udp4(mac, pk.BROADCAST, "0.0.0.0", "255.255.255.255", 68, 67, ask))
                end = time.time() + 1
                while time.time() < end:
                    eth = pk.parse_ethernet(s.recv(2000))
                    ip = eth["type"] == 0x800 and pk.parse_ipv4(eth["payload"])
                    udp = ip and ip["proto"] == 17 and pk.parse_udp(ip["payload"])
                    d = udp and udp["dport"] == 68 and pk.parse_dhcp(udp["payload"])
                    if d and d["kind"] == 5:
                        got.update(d)
                        return
            except OSError:
                pass


    threading.Thread(target=dhcp_client).start()
    at, e = until(findings(lambda e: e["primary"] and e["primary"]["hostname"] == "printer"), 5, n)
    check("DHCP client: name and usual address", e and e["primary"]["ips"].get("192.168.0.77") == "dhcp request")
    time.sleep(4.5)
    stop.set()
    check("DHCP client is given its own address", got.get("yiaddr") == "192.168.0.77")
    sh(in_dev + "ip addr add 192.168.0.77/32 dev dev0")
    unplug()
    check("the reporting LAN still works", subprocess.run("ping -c1 -W2 192.168.0.1", shell=True, stdout=subprocess.DEVNULL).returncode == 0)


def router():
    # a router with its own DHCP server and another device behind it
    n = len(events)
    s, mac = dev_socket()
    offered, asked = [], []


    def dhcp_server():
        s.settimeout(0.5)
        end = time.time() + 9
        other = "52:54:00:aa:00:01"
        while time.time() < end:
            try:
                frame = s.recv(2000)
            except OSError:
                continue
            eth = pk.parse_ethernet(frame)
            if eth["type"] == 0x806:
                a = pk.parse_arp(eth["payload"])
                asked.append(a["tpa"])
                if a["tpa"] == "10.5.0.20":      # a device that only speaks when asked
                    s.send(pk.arp(2, "52:54:00:aa:00:02", "10.5.0.20", a["sha"], a["spa"], a["sha"]))
                if a["tpa"] == "10.5.0.1":
                    s.send(pk.arp(2, mac, "10.5.0.1", a["sha"], a["spa"], a["sha"]))
                continue
            ip = eth["type"] == 0x800 and pk.parse_ipv4(eth["payload"])
            udp = ip and ip["proto"] == 17 and pk.parse_udp(ip["payload"])
            d = udp and udp["dport"] == 67 and pk.parse_dhcp(udp["payload"])
            if d and d["op"] == 1:
                offered.append(d["kind"])
                opts = [(53, b"\2" if d["kind"] == 1 else b"\5"), (54, socket.inet_aton("10.5.0.1")), (1, b"\xff\xff\xff\0"),
                        (3, socket.inet_aton("10.5.0.1"))]
                s.send(pk.udp4(mac, d["mac"], "10.5.0.1", "10.5.0.30", 67, 68, pk.dhcp(2, d["xid"], d["mac"], opts, yiaddr="10.5.0.30")))
                s.send(pk.arp(1, other, "10.5.0.9", "00:00:00:00:00:00", "10.5.0.1"))


    sh(in_dev + "ip link set dev0 up")
    dhcp_server()
    _, e = until(findings(lambda e: e["kind"] == "network" and e["primary"]["ip"] == "10.5.0.1" and e["others"]), 3, n)
    check("router and the device behind it", e and e["others"][0]["ip"] == "10.5.0.9" and e["primary"]["mac"] == mac)
    check("the Pi joins with a proper lease", 3 in offered)
    _, e = until(findings(lambda e: e.get("swept") and any(o["ip"] == "10.5.0.20" for o in e["others"])), 3, n)
    check("a quiet device behind the router is found", e and e["swept"]["network"] == "10.5.0.0/24", f"{len(set(asked))} addresses asked")
    unplug()


def lan():
    # the reporting LAN itself
    n = len(events)
    sh(in_dev + "sh -c 'ip link set dev0 master br0; ip link set dev0 up'")
    at, e = until(findings(lambda e: e["kind"] == "main_lan"), 8, n)
    time.sleep(2)
    last = [e for _, e in events[n:] if e["type"] == "findings"][-1:]
    check("the reporting LAN is recognised and forgotten", last and last[0]["kind"] == "main_lan" and not last[0]["primary"], "" if at else json.dumps([netif.uplink_facts("eth0"), last]))
    unplug()


def switch():
    # two separate devices behind one cable and nothing that introduces itself
    n = len(events)
    sh(in_dev + "ip link set dev0 up")
    time.sleep(0.3)
    s, _ = dev_socket()
    macs = ["00:11:32:10:00:01", "b8:27:eb:20:00:01"]
    for i, mac in enumerate(macs):
        s.send(pk.arp(1, mac, f"10.6.0.{i + 5}", "00:00:00:00:00:00", "10.6.0.99"))
    at, e = until(findings(lambda e: e["unmanaged"] == macs), 12, n)
    check("an unmanaged switch is assumed", e and e["primary"] is None)
    # then the switch turns out to be a managed one
    bpdu = bytes.fromhex("00000202 3c 8000 4c5e0c999999 00000004 8000 4c5e0c000030 8007".replace(" ", "")) + bytes(9)
    s.send(pk.mac_bytes("01:80:c2:00:00:00") + pk.mac_bytes("4c:5e:0c:00:00:37") + bytes([0, 3 + len(bpdu), 0x42, 0x42, 3]) + bpdu)
    at, e = until(findings(lambda e: e["primary"] and e["primary"]["mac"] == "4c:5e:0c:00:00:30"), 4, n)
    check("spanning tree names the switch", e and not e["unmanaged"] and e["neighbor"]["port"] == "7")
    unplug()


{"fixed": fixed, "switch": switch, "dhcp": dhcp, "router": router, "lan": lan}[scenario]()

# stopping
agent.terminate()
check("the agent stops cleanly", agent.wait(5) == 0)
print("ALL PASSED" if not failures else f"FAILED: {failures}")
sys.exit(bool(failures))
