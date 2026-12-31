"""The direct connection against real macOS networking: BPF, the lent port, and the Mac's own TCP at the other end.
    sudo python3 tests/mac_net.py
A pair of "feth" interfaces plays the cable. No real port is touched and nothing is left behind."""
import http.server
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

AGENT = Path(__file__).parents[1] / "agent"
sys.path.insert(0, str(AGENT))
from jackfield_agent import mac, macport        # noqa: E402

PORT, FAR = "feth7700", "feth7701"
if os.getuid():
    sys.exit("This test needs sudo.")
user = int(os.environ.get("SUDO_UID") or 0) or sys.exit("Run it with sudo from your own account.")
sh = lambda c, check=True: subprocess.run(c, shell=True, check=check, capture_output=not check)
failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name, detail, flush=True)
    if not ok:
        failures.append(name)


class Web(http.server.BaseHTTPRequestHandler):
    server_version = "TestCam/1"

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"<title>Garden camera</title>")

    def log_message(self, *args):
        pass


def echo(server):
    while True:
        c, _ = server.accept()
        while data := c.recv(65536):
            c.sendall(data)


events, news = [], threading.Condition()


def listen(stream):
    for line in stream:
        with news:
            events.append((time.time(), json.loads(line)))
            news.notify_all()


def until(test, timeout):
    with news:
        def hit():
            return next(((t, e) for t, e in events if test(e)), None)
        news.wait_for(hit, timeout)
        return hit() or (None, None)


tmp = tempfile.mkdtemp(dir="/tmp")
os.chown(tmp, user, -1)
helper = agent = None
try:
    sh(f"ifconfig {PORT} create; ifconfig {FAR} create; ifconfig {PORT} peer {FAR}; ifconfig {FAR} inet 192.168.250.7/24 up")
    http_server = http.server.ThreadingHTTPServer(("192.168.250.7", 80), Web)
    threading.Thread(target=http_server.serve_forever, daemon=True).start()
    threading.Thread(target=echo, args=(socket.create_server(("192.168.250.7", 8729)),), daemon=True).start()

    helper = subprocess.Popen([sys.executable, "-c", f"from jackfield_agent import macport; macport.NOTE = {tmp + '/note'!r}; import signal, sys; "
                               f"signal.signal(signal.SIGTERM, lambda *_: sys.exit()); macport.serve({user}, {tmp + '/port'!r}, lambda: {{{PORT!r}: 'test'}})"], cwd=AGENT)
    for _ in range(50):
        if os.path.exists(tmp + "/port"):
            break
        time.sleep(0.1)
    start = (f"import sys; from jackfield_agent import agent, mac, macport; macport.ethernet_ports = lambda: {{{PORT!r}: 'test'}}; mac.Namespace.path = {tmp + '/port'!r}; "
             f"sys.argv = ['x', 'local', '--state', {tmp + '/state'!r}, '--socket', {tmp + '/run/a.sock'!r}]; agent.main()")
    t = time.time()
    agent = subprocess.Popen([sys.executable, "-c", start], cwd=AGENT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, user=user)
    threading.Thread(target=listen, args=(agent.stdout,), daemon=True).start()
    at, _ = until(lambda e: e["type"] == "hello", 10)
    check("the port is lent to an ordinary user", at is not None, f"{(at or 0) - t:.1f} s")
    at, _ = until(lambda e: e["type"] == "link_up", 3)
    check("the cable is noticed", at is not None)
    sh("ping -c2 -t2 192.168.250.99", check=False)      # makes the device speak
    at, e = until(lambda e: e["type"] == "findings" and e["primary"] and e["primary"]["ip"] == "192.168.250.7", 8)
    check("MAC and IP address", e and e["primary"]["mac"] == mac.links()[FAR]["mac"], f"{(at or 0) - t:.1f} s")
    at, e = until(lambda e: e["type"] == "findings" and e["primary"] and e["primary"].get("web"), 12)
    check("web page title over the cable", e and e["primary"]["web"]["80"]["title"] == "Garden camera", f"{(at or 0) - t:.1f} s")
    check("the port has no address in macOS", "inet " not in macport.run("/sbin/ifconfig", PORT))
    p = subprocess.Popen([sys.executable, "-m", "jackfield_agent", "connect", "192.168.250.7", "8729", "--socket", tmp + "/run/a.sock"], cwd=AGENT,
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, user=user)
    first, data = json.loads(p.stdout.readline()), os.urandom(300000)
    threading.Thread(target=lambda: (p.stdin.write(data), p.stdin.flush()), daemon=True).start()
    t = time.time()
    check("a connection is passed on", "mac" in first and p.stdout.read(len(data)) == data, f"300 kB there and back in {time.time() - t:.1f} s")
    p.kill()
    n = time.time()
    sh(f"ifconfig {FAR} down; ifconfig {FAR} destroy")
    at, _ = until(lambda e: e["type"] == "link_down", 5)
    check("unplug is reported", at is not None, f"{(at or 0) - n:.2f} s")
    agent.stdin.close()
    check("the analyzer ends with its client", agent.wait(10) == 0)
    time.sleep(0.5)
    check("the port can be lent again", helper.poll() is None)
    helper.terminate()
    check("the service stops cleanly", helper.wait(10) == 0)
finally:
    for p in (agent, helper):
        if p and p.poll() is None:
            p.kill()
    for f in (PORT, FAR):
        sh(f"ifconfig {f} destroy", check=False)
    if re.match(r"/tmp/tmp\w+$", tmp):
        sh(f"rm -rf {tmp}", check=False)
print("ALL PASSED" if not failures else f"FAILED: {failures}")
os._exit(bool(failures))
