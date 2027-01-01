"""Reads which addresses a MikroTik has given out, while the Pi is plugged into it.

The Mac signs in itself. The Pi only passes the encrypted connection (api-ssl) on through its Ethernet port, so
the password never reaches the Pi. Nothing but "print" commands is ever sent: the router is not changed."""
import base64
import contextlib
import ipaddress
import json
import re
import socket
import ssl
import subprocess
import threading
import time
import uuid

from . import system
from .link import NO_SSH, agent_command, explain
from .ports import MAC, port_number

PORT = 8729
LISTS = {"leases": ("/ip/dhcp-server/lease/print", "address,active-address,mac-address,active-mac-address,host-name,comment,status,disabled"),
         "arp": ("/ip/arp/print", "address,mac-address,interface,complete,disabled"),
         "addresses": ("/ip/address/print", "address,interface,disabled"),
         "interfaces": ("/interface/print", "name,default-name,mac-address,type"),
         "hosts": ("/interface/bridge/host/print", "mac-address,on-interface,interface,local")}


class RouterError(ValueError):
    pass


class Refused(RouterError):
    """Trying again would not help."""


# ---------------------------------------------------------------- the RouterOS API

def _length(n):
    for limit, size, mark in ((0x80, 1, 0), (0x4000, 2, 0x8000), (0x200000, 3, 0xC00000), (0x10000000, 4, 0xE0000000)):
        if n < limit:
            return (n | mark).to_bytes(size, "big")
    return b"\xf0" + n.to_bytes(4, "big")


def sentence(*words):
    return b"".join(_length(len(w)) + w for w in (x.encode() for x in words)) + b"\0"


class Api:
    def __init__(self, sock):
        self.sock, self.data = sock, b""

    def _take(self, n):
        while len(self.data) < n:
            part = self.sock.recv(65536)
            if not part:
                raise RouterError("The router closed the connection.")
            self.data += part
        taken, self.data = self.data[:n], self.data[n:]
        return taken

    def _word(self):
        first = self._take(1)[0]
        more = 0 if first < 0x80 else 1 if first < 0xC0 else 2 if first < 0xE0 else 3 if first < 0xF0 else 4
        size = int.from_bytes(bytes([first & (0x7F, 0x3F, 0x1F, 0x0F, 0)[more]]) + self._take(more), "big")
        if size > 1 << 20:
            raise RouterError("The router sent something unexpected.")
        return self._take(size).decode("utf-8", "replace")

    def ask(self, *words):
        """Sends one command. Returns (rows, None) or (rows, what the router objected to)."""
        self.sock.sendall(sentence(*words))
        rows, trouble = [], None
        while True:
            reply = []
            while word := self._word():
                reply.append(word)
            if not reply:
                continue
            values = dict(w[1:].split("=", 1) for w in reply[1:] if w.startswith("=") and "=" in w[1:])
            if reply[0] == "!re" and len(rows) < 5000:
                rows.append(values)
            elif reply[0] == "!trap":
                trouble = trouble or values.get("message", "?")
            elif reply[0] == "!fatal":
                raise RouterError("The router closed the connection.")
            elif reply[0] == "!done":
                return rows, trouble


def read_lists(sock, user, password):
    """Signs in and returns the lists as they are."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    # Without a certificate, as it comes from the factory, a MikroTik only offers anonymous ciphers. It is at the
    # other end of the Pi's own cable, and the Pi connects to no other device than that one.
    context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
    context.maximum_version = ssl.TLSVersion.TLSv1_2
    try:
        context.set_ciphers("ALL:@SECLEVEL=0")
    except ssl.SSLError:        # the Python that comes with macOS is built without them
        raise RouterError("Reading a MikroTik needs a newer Python, for example from python.org.") from None
    with context.wrap_socket(sock) as tls:
        api = Api(tls)
        _, trouble = api.ask("/login", f"=name={user}", f"=password={password}")
        if trouble:
            raise Refused("The router refused the user name or the password.")
        found, troubles = {}, []
        for name, (command, fields) in LISTS.items():
            found[name], trouble = api.ask(command, f"=.proplist={fields}")
            if trouble and name in ("leases", "arp"):
                troubles.append(trouble)
        if len(troubles) == 2:
            raise Refused(f"The router did not show its lists: {troubles[0][:120]}")
        return found


def digest(lists, skip=()):
    """One entry for each device the router knows, and the addresses of the router's own ports."""
    on = lambda r: r.get("disabled") != "true"
    mac_of = lambda r, *keys: next((m for k in keys if MAC.fullmatch(m := r.get(k, "").lower()) and m != "00:00:00:00:00:00"), None)
    v4 = lambda text: text if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", text or "") and all(int(x) < 256 for x in text.split(".")) else ""
    real = {i.get("name"): i for i in lists["interfaces"]}
    number = lambda name: port_number((real.get(name) or {}).get("default-name") or name or "")
    own = {m for i in lists["interfaces"] if (m := mac_of(i, "mac-address"))} | {m for h in lists["hosts"] if h.get("local") == "true" and (m := mac_of(h, "mac-address"))}
    behind = {m: number(h.get("on-interface") or h.get("interface")) for h in lists["hosts"] if h.get("local") != "true" and (m := mac_of(h, "mac-address"))}
    entries = {}
    for r in lists["arp"]:
        mac, ip = mac_of(r, "mac-address"), v4(r.get("address"))
        if mac and ip and on(r) and r.get("complete") != "false":
            entries[mac] = {"mac": mac, "ip": ip, "name": "", "port": behind.get(mac) or number(r.get("interface")), "how": "arp"}
    for r in lists["leases"]:
        mac, ip = mac_of(r, "active-mac-address", "mac-address"), v4(r.get("active-address") or r.get("address"))
        if mac and ip and on(r) and r.get("status") in ("bound", "waiting", None):
            if r.get("status") != "bound" and mac in entries:
                continue        # it is using another address right now
            entries[mac] = {"mac": mac, "ip": ip, "name": (r.get("host-name") or r.get("comment") or "")[:60],
                            "port": behind.get(mac, ""), "how": "lease" if r.get("status") == "bound" else "old lease"}
    ports = [{"mac": mac_of(real.get(r.get("interface")) or {}, "mac-address"), "number": n, "ip": ip} for r in lists["addresses"]
             if on(r) and (n := number(r.get("interface"))) and (ip := v4(r.get("address", "").split("/")[0]))]
    return {"entries": [e for m, e in sorted(entries.items(), key=lambda x: [int(n) for n in x[1]["ip"].split(".")]) if m not in own | set(skip)][:500], "ports": ports}


# ---------------------------------------------------------------- the password, kept where the computer keeps secrets

def read_password(account):
    code = system.read_secret(account)
    return None if code is None else base64.b64decode(code).decode()


def save_password(account, password):
    if not system.save_secret(account, base64.b64encode(password.encode()).decode()):
        raise ValueError("The Keychain did not accept the password.")


def forget_password(account):
    system.forget_secret(account)


# ---------------------------------------------------------------- through the Pi

REFUSALS = {"closed": "The router does not answer on port 8729 (api-ssl). Turn that service on in the router.",
            "address": "The analyzer has no address in the network of this router yet.", "cable": "Connect the analyzer to this router first."}


def join(program, sock):
    """Passes on what either of the two says, until one has nothing more to say. Windows cannot give a program a socket to speak through."""
    def up():
        with contextlib.suppress(OSError):
            while data := sock.recv(65536):
                program.stdin.write(data)
                program.stdin.flush()
        with contextlib.suppress(OSError):
            program.stdin.close()

    def down():
        with contextlib.suppress(OSError, ValueError):
            while data := program.stdout.read1(65536):
                sock.sendall(data)
        with contextlib.suppress(OSError):
            sock.shutdown(socket.SHUT_WR)
    jobs = [threading.Thread(target=job, daemon=True) for job in (up, down)]
    for job in jobs:
        job.start()
    return jobs


def through_probe(store, ip, work):
    """Runs work(socket, about the probe) on a connection to the router."""
    try:
        argv, folder = agent_command(store, f"connect {ip} {PORT}")
        p = subprocess.Popen(argv, cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except FileNotFoundError:
        raise RouterError(NO_SSH) from None
    except OSError as e:
        raise RouterError(str(e)) from None
    ours, theirs = socket.socketpair()
    jobs = join(p, theirs)
    try:
        ours.settimeout(20)
        line = b""
        while not line.endswith(b"\n") and len(line) < 4000 and (c := ours.recv(1)):
            line += c
        if not line:
            p.wait(5)
            said = p.stderr.read(4000).decode("utf-8", "replace").strip().splitlines()
            if any("invalid choice" in s for s in said):
                raise Refused("The agent on the Pi is too old for this. Update it in Setup.")
            raise RouterError(explain(said[-1]) if said else "The analyzer closed the connection.")
        answer = json.loads(line)
        if answer.get("error"):
            raise RouterError(REFUSALS.get(answer["error"], REFUSALS["closed"]))
        return work(ours, answer)
    except ssl.SSLError as e:
        raise RouterError(f"The encrypted connection to the router failed: {e.reason or e}") from None
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
        raise RouterError("The router did not answer in time.") from None
    finally:
        ours.close()
        p.kill()
        p.wait()
        for job in jobs:
            job.join(5)
        theirs.close()
        p.stdout.close()
        p.stderr.close()


class Routers:
    def __init__(self, store, link, pauses=(2, 3, 6, 12)):
        self.store, self.link, self.pauses = store, link, pauses
        self.done, self.busy, self.lock = set(), set(), threading.Lock()

    def notice(self, device_id):
        """The Pi found something about this device. When it is a router with a saved login, its lists are read, once per plug-in."""
        session = self.link.cable
        with self.lock:
            if device_id in self.busy or session and session in self.done or not self.store.router(device_id).get("account"):
                return
            self.busy.add(device_id)
        threading.Thread(target=self._soon, args=(device_id,), daemon=True).start()

    def _soon(self, device_id):
        error = session = None
        try:
            for pause in self.pauses:
                time.sleep(pause)
                now = self.link.cable
                if session and now != session or now in self.done:
                    return
                if not (ip := self._plugged(device_id)):
                    continue
                session = now
                try:
                    self._read(device_id, ip)
                    error = None
                    break
                except RouterError as e:
                    error = str(e)
                    if isinstance(e, Refused):
                        break
            if session:
                self.done.add(session)
            if error:
                self.store.router_failed(device_id, error)
        except KeyError:
            pass        # deleted in the meantime
        finally:
            with self.lock:
                self.busy.discard(device_id)

    def _plugged(self, device_id):
        """The address of the router, if the Pi is in one of its LAN ports right now."""
        live = self.link.cable and self.store.live(self.link.cable)
        if not live or (live["device"] or {}).get("id") != device_id or live["session"]["kind"] != "network":
            return None
        primary = live["session"]["findings"]["primary"] or {}
        return next((ip for ip in [primary.get("ip"), *(primary.get("ips") or {})] if ip and ":" not in ip), None)

    def _read(self, device_id, ip):
        login = self.store.router(device_id)
        password = login.get("account") and read_password(login["account"])
        if password is None:
            raise Refused("There is no login for this router in the Keychain. Enter it again.")
        found = through_probe(self.store, ip, lambda sock, probe: digest(read_lists(sock, login["user"], password), {probe.get("mac")}))
        self.store.router_lists(device_id, found)

    def read(self, device_id):
        if not (ip := self._plugged(device_id)):
            raise RouterError("Connect the analyzer to this router first.")
        try:
            self._read(device_id, ip)
        except RouterError as e:
            self.store.router_failed(device_id, str(e))
            raise

    def save(self, device_id, user, password):
        user = str(user or "").strip()
        before = self.store.router(device_id)
        if not re.fullmatch(r"[^\x00-\x1f]{1,60}", user) or len(password) > 200 or re.search(r"[\x00-\x1f]", password):
            raise ValueError("Enter the user name and the password.")
        if not password and not (before.get("account") and before["user"] == user):
            raise ValueError("Enter the user name and the password.")
        account = before.get("account") or f"router-{uuid.uuid4().hex}"
        if password:
            save_password(account, password)
        self.store.set_router_login(device_id, user, account)
        self.done.discard(self.link.cable)
        self.notice(device_id)

    def forget(self, device_id):
        if account := self.store.router(device_id).get("account"):
            forget_password(account)
            self.store.set_router_login(device_id, "", "")


# ---------------------------------------------------------------- what the store keeps

class Reports:
    """The part of the store for what routers report. It is kept beside what the Pi saw itself and what the owner typed."""

    def router(self, device_id):
        with self.lock:
            row = self.db.execute("SELECT router FROM device WHERE id=?", (device_id,)).fetchone()
        return json.loads(row[0] or "{}") if row else {}

    def _set_router(self, device_id, **new):
        with self.change():
            if not self.db.execute("SELECT 1 FROM device WHERE id=?", (device_id,)).fetchone():
                raise KeyError("no such device")
            self.db.execute("UPDATE device SET router=? WHERE id=?", (json.dumps({**self.router(device_id), **new}), device_id))
            self.touch()

    def set_router_login(self, device_id, user, account):
        self._set_router(device_id, user=user, account=account, error="")

    def router_failed(self, device_id, error):
        self._set_router(device_id, error=error)

    def router_accounts(self, network_id):
        with self.lock:
            return [a for r in self.db.execute("SELECT router FROM device WHERE network_id=?", (network_id,)) if (a := json.loads(r[0] or "{}").get("account"))]

    def router_lists(self, device_id, found):
        with self.change():
            given = {k for e in found["entries"] for k in (e["mac"], e["ip"])}
            seen = [e for e in self.router(device_id).get("entries", []) if e["how"] == "answered" and not given & {e["mac"], e["ip"]}]
            self._set_router(device_id, error="", time=time.time(), entries=found["entries"] + seen, ports=found["ports"])
            self._spread(device_id)

    def _seen_behind(self, device_id, findings, when):
        """The devices that answered when the Pi asked all addresses of this router's network. Those that answered
        an earlier time stay in the list, until another one has their address."""
        lan = ipaddress.ip_network(findings["swept"]["network"])
        now, new = self.router(device_id), {}
        for h in findings["others"]:
            ip = next((ip for ip in [h.get("ip"), *(h.get("ips") or {})] if ip and ":" not in ip and ipaddress.ip_address(ip) in lan), None)
            if ip and self._owner(self.device(device_id)["network_id"], h["mac"]) != device_id:
                new[h["mac"]] = {"mac": h["mac"], "ip": ip, "name": (h.get("hostname") or "")[:60], "vendor": (h.get("vendor") or "")[:80], "port": "", "how": "answered", "time": when}
        used = {e["ip"] for e in new.values()}
        for e in now.get("entries", []):
            if e["mac"] in new:
                new[e["mac"]].update(port=e["port"], name=new[e["mac"]]["name"] or e["name"])
            elif e["ip"] not in used:
                new[e["mac"]] = e
        entries = sorted(new.values(), key=lambda e: ipaddress.ip_address(e["ip"]))[:500]
        self._set_router(device_id, entries=entries, swept={"network": str(lan), "time": when, "count": len(used)})
        self._spread(device_id)

    def _spread(self, router_id):
        """Gives the addresses in the router's lists to the devices that have those MAC addresses."""
        router, now = self.device(router_id), self.router(router_id)
        for e in now.get("entries", []):
            owner = self._owner(router["network_id"], e["mac"])
            if not owner or owner == router_id:
                continue
            if not any(p["mac"] == e["mac"] for p in self._ports(owner)):
                self._ensure_ports()
                self._place_mac(self.device(owner), e["mac"], router)
            self.db.execute("UPDATE port SET report=? WHERE device_id=? AND mac=?",
                            (json.dumps({"ip": e["ip"], "time": e.get("time") or now["time"], "how": e["how"], "by": router_id}), owner, e["mac"]))
        for own in now.get("ports", []):
            port = next((p for p in router["port_list"] if own["mac"] and p["mac"] == own["mac"]), None) or \
                next((p for p in router["port_list"] if p["number"] == own["number"]), None)
            if port:
                via = next((u["id"] for u in port.get("uplinks") or [] if u["active"]), None)
                self.db.execute("UPDATE port SET report=? WHERE id=?", (json.dumps({"ip": own["ip"], "time": now["time"], "how": "own", "by": router_id, "via": via}), port["id"]))

    def _spread_all(self, network_id):
        """After a MAC address was typed in: what the routers of this network know about it."""
        for (router,) in self.db.execute("SELECT id FROM device WHERE network_id=? AND router<>''", (network_id,)).fetchall():
            self._spread(router)

    def _place_mac(self, d, mac, router):
        """Puts an address seen in the network of a router on a port: the one that is cabled to the router, else a free one."""
        if d["first_seen"] and d["mac"] == mac:
            return self._own_port(d)
        mine = {p["id"] for p in router["port_list"]}
        free = sorted((p for p in d["port_list"] if not p["mac"]), key=lambda p: (p["peer_id"] not in mine, bool(p["peer_id"])))
        if free:
            self.db.execute("UPDATE port SET mac=?, auto=0 WHERE id=?", (mac, free[0]["id"]))
        else:
            self._add_port(d["id"], mac)

    def assign(self, router_id, mac, to):
        """The owner says which device an unknown entry in the router's list is."""
        with self.change():
            router, e = self.device(router_id), next((x for x in self.router(router_id).get("entries", []) if x["mac"] == mac), None)
            if not router or not e:
                raise KeyError("no such device")
            if self._owner(router["network_id"], mac):
                raise ValueError("Another device in this network has this MAC address.")
            if to == "new":
                to = self.db.execute("INSERT INTO device(network_id, mac, name) VALUES(?,?,?)", (router["network_id"], mac, e["name"])).lastrowid
                self._ensure_ports()
                self._own_port(self.device(to))
                at = next((p for p in router["port_list"] if e["port"] and p["number"] == e["port"] and not p["peer_id"]), None)
                if at:
                    self.connect(at["id"], to)
            else:
                d = self.device(int(to or 0))
                if not d or d["network_id"] != router["network_id"] or d["id"] == router_id or d["type"] == "uplink":
                    raise ValueError("Choose another device of this network.")
                self._place_mac(d, mac, router)
                self.db.execute("UPDATE device SET mac=COALESCE(mac, ?) WHERE id=?", (mac, d["id"]))
                to = d["id"]
            self._spread(router_id)
            self.touch()
            return to

    @staticmethod
    def _merge_report(port):
        """The address a router reported is newer than what the Pi saw itself, else it would have been dropped."""
        port["report"] = r = json.loads(port["report"]) if port["report"] else None
        port["reported"] = bool(r)
        if port["reported"]:
            port["ip"] = r["ip"]
