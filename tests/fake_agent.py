"""Stands in for the Pi, to try the dashboard without one:
JACKFIELD_AGENT_COMMAND="python3 $PWD/tests/fake_agent.py" ./jackfield --data /tmp/jackfield-demo"""
import json
import sys
import time

out = lambda **e: print(json.dumps(e), flush=True)
out(type="hello", epoch="de30", version="demo", port="eth0")
since, seq = int(sys.argv[sys.argv.index("--since") + 1]), 0


def event(kind, sid, wait=0.0, /, **data):
    global seq
    seq += 1
    if seq > since:
        time.sleep(wait)
        out(seq=seq, type=kind, session=sid, time=time.time(), **data)


def plug(sid, primary, stay, kind="device", others=(), **more):
    event("link_up", sid, 1, speed="1000 Mb/s full duplex")
    event("findings", sid, 0.1, kind=kind, primary={k: primary[k] for k in ("mac", "vendor")}, others=[], speed="1000 Mb/s full duplex", first_mac_ms=90)
    event("findings", sid, 1, kind=kind, primary=primary, others=list(others), speed="1000 Mb/s full duplex", first_mac_ms=90, **more)
    if stay:
        event("link_down", sid, stay)


plug("a1", {"mac": "4c:5e:0c:10:20:30", "vendor": "Routerboard.com", "ip": "192.168.88.1", "ips": {"192.168.88.1": "dhcp server"}, "hostname": "MikroTik",
            "open_ports": {"22": "ssh", "80": "http", "8291": "mikrotik winbox"}, "banners": {"22": "SSH-2.0-ROSSSH"}, "web": {"80": {"title": "RouterOS"}}}, 2, "network",
     [{"mac": "b8:27:eb:01:02:03", "vendor": "Raspberry Pi Foundation", "ip": "192.168.88.20", "hostname": "octopi"}],
     neighbor={"protocol": "MNDP", "name": "MikroTik", "model": "RB750Gr3", "version": "7.16", "mac": "4c:5e:0c:10:20:30"}, dhcp_server={"mac": "4c:5e:0c:10:20:30", "server": "192.168.88.1"})
plug("a2", {"mac": "00:11:32:aa:bb:cc", "vendor": "Synology Incorporated", "ip": "192.168.0.40", "ips": {"192.168.0.40": "dhcp request"}, "hostname": "diskstation<img src=x onerror=alert(1)>",
            "open_ports": {"22": "ssh", "80": "http", "445": "smb", "5000": "http"}, "web": {"5000": {"title": "DiskStation - Synology DiskStation", "server": "nginx"}}, "dhcp_fingerprint": "1,3,6,12,15"}, 2)
plug("a3", {"mac": "da:11:22:33:44:55", "vendor": None, "random_mac": True, "ip": "fe80::d811:22ff:fe33:4455", "ips": {"fe80::d811:22ff:fe33:4455": "ipv6", "10.77.77.10": "leased by Pi"}, "dhcp_vendor_class": "android-dhcp-14"}, 1)
event("link_up", "a4", 1, speed="100 Mb/s half duplex")
event("findings", "a4", 1, kind="network", primary=None, unmanaged=["00:11:32:aa:bb:cc", "00:17:88:01:02:03"], speed="100 Mb/s half duplex",
      others=[{"mac": "00:11:32:aa:bb:cc", "vendor": "Synology Incorporated", "ip": "192.168.0.40"}, {"mac": "00:17:88:01:02:03", "vendor": "Philips Lighting BV", "ip": "192.168.0.41"}])
if "--silent" in sys.argv:
    event("link_down", "a4", 1)
    event("link_up", "a5", 1, speed="100 Mb/s full duplex")
while True:
    out(type="alive", connected=True, session="a5" if "--silent" in sys.argv else "a4")
    time.sleep(4)
