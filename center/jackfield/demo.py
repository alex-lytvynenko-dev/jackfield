"""An invented home network and a simulated Pi, to look at the dashboard without one: ./jackfield --demo
All names and addresses are made up. Everything is in a temporary folder that goes away with the program."""
import atexit
import json
import os
import shlex
import shutil
import signal
import sys
import tempfile
import time

FIBRE, MOBILE, ROUTER, NAS, PRINTER = "00:1d:aa:00:00:01", "00:1e:42:00:00:01", "24:a4:3c:00:00:01", "00:11:32:00:00:01", "00:1b:a9:00:00:01"
SPEED = "1000 Mb/s full duplex"
FOUND = {"mac": PRINTER, "vendor": "Brother industries, LTD.", "hostname": "BRN001BA9000001", "ip": "192.168.20.30", "ips": {"192.168.20.30": "dhcp request"},
         "open_ports": {"80": "http", "515": "lpd", "631": "ipp", "9100": "raw printing"}, "web": {"80": {"title": "Brother HL-L2350DW series"}}}
GUESS = {"name": "Laser printer", "type": "printer", "manufacturer": "Brother", "model": "HL-L2350DW", "confidence": "high", "question": "", "by": "demo",
         "reasoning": "It answers on the printing ports 515, 631 and 9100, and its web page names the model."}

# What the button "Plug in another device" connects, one after the other.
NEXT = [
    {"mac": "00:40:8c:00:00:02", "vendor": "Axis Communications AB", "hostname": "axis-door", "ip": "192.168.20.61", "ips": {"192.168.20.61": "dhcp request"},
     "open_ports": {"80": "http", "554": "rtsp"}, "web": {"80": {"title": "AXIS M3085-V Network Camera"}}},
    {"mac": "00:04:20:00:00:03", "vendor": "Slim Devices, Inc.", "hostname": "squeezebox", "ip": "192.168.20.62", "ips": {"192.168.20.62": "dhcp request"}, "open_ports": {"9000": "http"}},
    {"mac": "00:17:88:00:00:04", "vendor": "Philips Lighting BV", "hostname": "hue-bridge", "ip": "192.168.20.63", "ips": {"192.168.20.63": "dhcp request"},
     "open_ports": {"80": "http", "443": "https"}, "web": {"80": {"title": "hue personal wireless lighting"}}},
    FOUND]


def fill(s):
    """The network the demo starts with."""
    s.set_setting("ai", {"provider": "claude", "auto": False})      # nothing is asked unless a button is pressed
    s.rename_network(s.network, "Home")
    s.set_context(s.network, "House with an office. The fibre line is used normally, the 4G router takes over when it fails.")
    now, seq = time.time(), [0]

    def plug(sid, ago, mac, vendor, ip, kind="device", name=None, **more):
        for e in ({"type": "link_up", "speed": SPEED}, {"type": "findings", "kind": kind, "speed": SPEED, "others": [], "first_mac_ms": 80,
                  "primary": {"mac": mac, "vendor": vendor, "ip": ip, "ips": {ip: "dhcp server" if kind == "network" else "arp"}, **({"hostname": name} if name else {})}, **more},
                  {"type": "link_down"}):
            seq[0] += 1
            found = s.apply({"seq": seq[0], "session": sid, "time": now - ago, **e}, "de30") or None
            ago -= 60
        return found

    server = lambda mac, ip: {"dhcp_server": {"mac": mac, "server": ip}}
    fibre = plug("d1", 9000, FIBRE, "DrayTek Corp.", "192.168.1.1", "network", **server(FIBRE, "192.168.1.1"))
    mobile = plug("d2", 8000, MOBILE, "Teltonika", "192.168.9.1", "network", **server(MOBILE, "192.168.9.1"))
    router = plug("d3", 7000, ROUTER, "Ubiquiti Inc", "192.168.20.1", "network", **server(ROUTER, "192.168.20.1"),
                  neighbor={"protocol": "LLDP", "name": "gateway", "mac": ROUTER, "port": "eth2"})
    nas = plug("d4", 6000, NAS, "Synology Incorporated", "192.168.20.10", name="storage")
    printer = plug("d5", 5000, PRINTER, FOUND["vendor"], FOUND["ip"], name=FOUND["hostname"])
    s.set_guess(printer, "", GUESS)
    s.edit(fibre, {"name": "Fibre router", "type": "router", "wan_ip": "203.0.113.24", "room": "Hall"})
    s.edit(mobile, {"name": "4G router", "type": "router", "wan_ip": "100.64.7.20", "wan_dynamic": "1", "room": "Attic"})
    s.edit(router, {"name": "Main router", "type": "router", "model": "EdgeRouter X", "ports": "5", "room": "Hall"})
    s.edit(nas, {"name": "Storage", "type": "nas", "room": "Office"})

    def add(name, kind, room="", ip="", **more):
        d = s.add_manual({"name": name, "type": kind, "room": room, **more})
        if ip:
            s.edit(d, {"main_ip": ip})
        return d

    port = lambda d, n: next(p["id"] for p in s.device(d)["port_list"] if p["number"] == str(n))
    cable = lambda a, n, b, m, color="": (s.connect(port(a, n), b, port(b, m)), color and s.color_cable(port(a, n), color))
    line = add("Line switch", "switch", "Hall", ports="5", model="TL-SG105")
    office = add("Office switch", "switch", "Office", ports="8", model="TL-SG108")
    desk = add("Desktop", "computer", "Office", "192.168.20.20")
    s.edit_port(s.add_port(desk, {"card": True, "label": "Wi-Fi"}), {"ip": "192.168.20.120"})
    ap = add("Access point", "access point", "Living room", "192.168.20.2")
    tv, garage = add("TV", "tv", "Living room", "192.168.20.40"), add("Garage switch", "switch", "Garage", ports="5", model="TL-SG105")
    camera = add("Camera", "camera", "Garage", "192.168.20.60")
    group = s.new_uplink({"name": "Internet uplink", "members": [fibre, mobile], "active": fibre})
    s.edit_port(port(router, 1), {"number": "2"})       # the Pi was in the second port; the two change places
    s.edit_port(port(router, 1), {"label": "WAN"})
    cable(group, 1, line, 1)
    cable(line, 2, router, 1, "orange")
    cable(router, 2, office, 1, "blue")
    cable(router, 3, ap, 1)
    cable(router, 4, tv, 1)
    cable(router, 5, garage, 1, "purple")
    cable(garage, 2, camera, 1, "purple")
    cable(office, 2, desk, 1, "blue")
    cable(office, 3, nas, 1, "red")
    cable(office, 4, printer, 1, "blue")
    s.set_uplink_ip(port(router, 1), fibre, "192.168.1.2")
    s.set_uplink_ip(port(router, 1), mobile, "192.168.9.2")


def prepare():
    """The data folder of the demo. The simulated Pi takes the place of the SSH connection."""
    from .store import Store        # not at the top: this file also runs by itself, as the simulated Pi
    folder = tempfile.mkdtemp(prefix="jackfield-demo-")
    atexit.register(shutil.rmtree, folder, ignore_errors=True)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit())    # so that the folder goes away then as well
    store = Store(os.path.join(folder, "jackfield.db"))
    fill(store)
    store.db.close()
    os.environ["JACKFIELD_AGENT_COMMAND"] = f"{shlex.quote(sys.executable)} {shlex.quote(__file__)}"
    os.environ["JACKFIELD_DEMO_PLUG"] = os.path.join(folder, "plug")
    return folder


def plug_next():
    """Another cable goes into the simulated Pi."""
    with open(os.environ["JACKFIELD_DEMO_PLUG"], "a") as f:
        f.write("x")


def plugged():
    file = os.environ.get("JACKFIELD_DEMO_PLUG", "")
    return os.path.getsize(file) if os.path.exists(file) else 0


def pretend():
    """Speaks like the agent on a Pi: a printer is plugged in after a moment and stays."""
    out = lambda **e: print(json.dumps(e), flush=True)
    since = int(sys.argv[sys.argv.index("--since") + 1])
    out(type="hello", epoch="de31", version="demo", port="eth0")
    if since < 3:
        time.sleep(2)
        out(seq=1, type="link_up", session="de01", time=time.time(), speed=SPEED)
        time.sleep(0.4)
        out(seq=2, type="findings", session="de01", time=time.time(), kind="device", primary={k: FOUND[k] for k in ("mac", "vendor")}, others=[], speed=SPEED, first_mac_ms=90)
        time.sleep(1.5)
        out(seq=3, type="findings", session="de01", time=time.time(), kind="device", primary=FOUND, others=[], speed=SPEED, first_mac_ms=90)
    done, beat = max(0, since - 3) // 4, 0
    while True:
        if done < plugged():
            out(seq=4 * done + 4, type="link_down", session=f"de{done + 1:02x}", time=time.time())
            time.sleep(1)
            found, done = NEXT[done % len(NEXT)], done + 1
            event = lambda n, **e: out(seq=4 * done + n, session=f"de{done + 1:02x}", time=time.time(), **e)
            event(1, type="link_up", speed=SPEED)
            time.sleep(0.4)
            event(2, type="findings", kind="device", primary={k: found[k] for k in ("mac", "vendor")}, others=[], speed=SPEED, first_mac_ms=110)
            time.sleep(1.5)
            event(3, type="findings", kind="device", primary=found, others=[], speed=SPEED, first_mac_ms=110)
            beat = 0
        if time.time() - beat > 4:
            out(type="alive", connected=True, session=f"de{done + 1:02x}")
            beat = time.time()
        time.sleep(0.2)


if __name__ == "__main__":
    pretend()
