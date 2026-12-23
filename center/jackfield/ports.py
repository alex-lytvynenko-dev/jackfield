"""Ports: one device may have a MAC address for each of its Ethernet ports. This decides when a new address is
a port of a device that is already known, and keeps the list of ports under that device."""
import json
import re
import time

MAC = re.compile(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}")
PLAIN_NAMES = {"", "mikrotik", "routeros", "router", "switch", "gateway", "localhost", "openwrt", "ubnt"}
ONE_ID = {"TP-Link Easy Smart", "STP"}      # these announce one address for the whole switch, never one per port


def _is_mac(text):
    return isinstance(text, str) and bool(MAC.fullmatch(text))


def _distance(a, b):
    """How far apart two factory addresses of one maker are, or None."""
    if not (_is_mac(a) and _is_mac(b)) or a[:8] != b[:8] or int(a[:2], 16) & 2:
        return None
    return abs(int(a.replace(":", ""), 16) - int(b.replace(":", ""), 16))


def _own_name(facts):
    """The name its owner gave it. Factory names say nothing about which one it is."""
    n = facts.get("neighbor") or {}
    name = (n.get("name") or "").casefold()
    factory = {(n.get(k) or "").casefold() for k in ("model", "platform")} | {((facts.get("switch") or {}).get("model") or "").casefold()}
    return "" if name in PLAIN_NAMES | factory else name


def _addresses(facts):
    known = [*(facts.get("ips") or {}), facts.get("ip"), (facts.get("neighbor") or {}).get("ip")]
    # 10.77.77.x is what the Pi itself hands out, so every device could have it.
    return {ip for ip in known if ip and ":" not in ip and not ip.startswith(("169.254.", "10.77.77.", "0."))}


def usable_ip(facts):
    """Its address, unless the Pi only lent it one or it works on the one cable only (fe80, 169.254)."""
    ips = facts.get("ips") or {}
    known = [ip for ip in dict.fromkeys([facts.get("ip"), *ips]) if ip and ips.get(ip) != "leased by Pi"
             and not ip.lower().startswith(("fe80:", "169.254.", "10.77.77.", "0."))]
    return next((ip for ip in known if ":" not in ip), known[0] if known else "")


def port_side(port):
    """wan, lan or nothing. The owner's label counts more than what the Pi saw."""
    m = re.match(r"(wan|internet|uplink|lan)\d*\b", port["label"], re.I)
    return ("lan" if m[1].lower() == "lan" else "wan") if m else port["side"]


def is_wifi(port):
    """A card that needs no cable. The owner says so with the label, or the device with the name."""
    return bool(re.search(r"wi-?fi|wlan|wireless", f"{port['label']} {port['name']}", re.I))


def _card_addresses(d):
    """A computer with several network cards: the address of each, that of the card the Pi knows it by first."""
    cards = sorted(d["port_list"], key=lambda p: (not p["mac"] or p["mac"] != d["mac"], int(p["number"] or 0)))
    known = {}
    for p in cards:
        if p["ip"]:
            known.setdefault(p["ip"], {"ip": p["ip"], "side": "", "card": p["number"], "label": p["label"] or p["name"]})
    return list(known.values())


def address_of(d):
    """The address to show for a device. Addresses belong to ports; the one towards the internet stands for the
    device, else the one in its own network. A choice of the owner comes before both."""
    wan = [p for p in d["port_list"] if port_side(p) == "wan"]
    outside = list(dict.fromkeys(p["ip"] for p in wan if p["ip"]))
    if d.get("wan_ip") and not any(p.get("uplinks") for p in wan):     # there each router in the group gives its own
        outside = [d["wan_ip"]]
    told = {p["mac"]: p["ip"] for p in d["port_list"] if p.get("reported") and port_side(p) != "wan"}      # by a router
    typed = {p["mac"]: p["own_ip"] for p in d["port_list"] if p.get("own_ip")}
    own = typed.get(d["mac"]) or told.get(d["mac"]) or usable_ip(d["facts"])
    inside = [ip for ip in dict.fromkeys([own, *(p["ip"] for p in d["port_list"] if port_side(p) == "lan"), *told.values(), *(p["own_ip"] for p in d["port_list"] if p.get("own_ip") and port_side(p) != "wan")]) if ip and ip not in outside]
    if d.get("lan_ip"):
        inside = [d["lan_ip"]]
    serves = wan or outside or d.get("lan_ip") or d["facts"].get("dhcp_server") or any(port_side(p) == "lan" for p in d["port_list"])
    known = [{"ip": ip, "side": "wan", **({"changes": True} if d.get("wan_dynamic") else {})} for ip in outside] + [{"ip": ip, "side": "lan" if serves else ""} for ip in inside]
    if several := d.get("cards") and len(d["port_list"]) > 1:
        known = _card_addresses(d)
    if d["main_ip"]:
        known.sort(key=lambda x: x["ip"] != d["main_ip"])
        if not several and (not known or known[0]["ip"] != d["main_ip"]):     # typed in: it takes the place of the recorded one
            known[:0 if known and known[0]["side"] else 1] = [{"ip": d["main_ip"], "side": ""}]
    return {**(known[0] if known else {"ip": "", "side": ""}), "more": known[1:], "chosen": bool(d["main_ip"]),
            "wan_unknown": bool(wan) and not outside, "dynamic": bool(d.get("wan_dynamic"))}


def settle_addresses(d):
    """What was recorded stays in "found", and what the owner typed in counts. A port that alone stands for a side of
    its device shares the address with the field of the device ("ip_key"), so that both always say the same."""
    ports, kind = d["port_list"], d["type"] or (d["guess"] or {}).get("type")
    d["sides"] = bool(kind in ("router", "modem", "access point", "voip gateway") or d["facts"].get("dhcp_server") or any(p["side"] == "wan" for p in ports)
                      or d["wan_ip"] or d["lan_ip"] or d["wan_dynamic"])
    d["cards"] = not d["sides"] and kind not in ("switch", "hub") and d["type"] != "uplink" and not d["facts"].get("switch") and not d["facts"].get("unmanaged")
    for p in ports:
        if d["cards"] and not p["ip"] and p["mac"] and p["mac"] == d["mac"]:
            p["ip"] = usable_ip(d["facts"])
        p["found_ip"] = p["ip"]
    seen = address_of({**d, "main_ip": "", "wan_ip": "", "lan_ip": "", "port_list": [{**p, "own_ip": ""} for p in ports]})
    every = [{k: v for k, v in x.items() if k in ("ip", "side", "card", "label")} for x in [seen, *seen["more"]] if x["ip"]]
    first = lambda known, wan: next((x["ip"] for x in known if x["ip"] and (x["side"] == "wan") == wan), "")
    d["found"] = {"ip": seen["ip"], "wan": first(every, True), "lan": first(every, False), "all": every}
    for p in ports:
        if p["own_ip"] and not p.get("uplinks"):
            p["ip"] = p["own_ip"]
    d["address"] = a = address_of(d)
    now, wan = [a, *a["more"]], [p for p in ports if p["side"] == "wan"]
    for p in ports:
        if p.get("uplinks") or d["type"] == "uplink":
            continue
        key = "wan_ip" if wan == [p] else "" if len(ports) > 1 or p["side"] == "wan" else "lan_ip" if d["sides"] else "main_ip"
        if key:
            p["found_ip"] = d["found"][{"wan_ip": "wan", "lan_ip": "lan", "main_ip": "ip"}[key]]
            p["ip"] = a["ip"] if key == "main_ip" else first(now, key == "wan_ip")
            p["ip_key"] = key
        elif d["lan_ip"] and not p["own_ip"] and p["side"] != "wan" and p["ip"] and p["ip"] == d["found"]["lan"]:
            p["ip"] = d["lan_ip"]


def _wan_side(router, other):
    """A router asks for an address on its WAN port like any computer, and gives its own name doing so."""
    return bool(router.get("network_behind") and not other.get("network_behind") and _own_name(router)
                and _own_name(router) == (other.get("hostname") or "").casefold())


def same_device(a, b):
    """Whether two sets of facts with different MAC addresses describe two ports of one device.
    Only for routers and switches: two cameras of one kind also look alike, and they are two."""
    apart = _distance(a.get("mac"), b.get("mac"))
    if apart is not None and apart < 64 and (_wan_side(a, b) or _wan_side(b, a)):
        return True
    if apart is None or apart >= 64 or not (a.get("network_behind") and b.get("network_behind")):
        return False
    m, n = a.get("neighbor") or {}, b.get("neighbor") or {}
    if m.get("serial") and n.get("serial"):
        return m["serial"] == n["serial"]
    if {m.get("protocol"), n.get("protocol")} & ONE_ID:
        return False
    mine, other = _own_name(a), _own_name(b)
    if mine or other:
        return mine == other
    if m or n:
        return False        # both still have their factory name, so they may well be two new ones
    return apart < 8 and bool(_addresses(a) & _addresses(b))


def may_be_same(a, b):
    """Good enough to ask the owner, not to decide: a router and a neighbouring address without a network behind it."""
    apart = _distance(a.get("mac"), b.get("mac"))
    return apart is not None and apart < 8 and bool(a.get("network_behind")) and not b.get("network_behind")


def port_mac(neighbor, primary):
    """The address of the port at the other end of the cable."""
    return next((m for m in (neighbor.get("chassis"), neighbor.get("port_mac")) if _is_mac(m) and m != primary), primary)


def port_name(neighbor):
    if neighbor.get("protocol") == "STP":
        return ""           # an internal number, not the one on the case
    name = neighbor.get("port") or ""
    if _is_mac(name.lower()):
        name = neighbor.get("port_description") or ""
    return re.sub(r"^(bridge|vlan|bond)[^/]*/", "", name, flags=re.I)[:60]


def port_number(name):
    """The number on the case, where the name states it plainly."""
    m = re.fullmatch(r"(?:ether|(?:gigabit|fast|tengigabit)ethernet(?:\d+/)+|(?:gi|fa|te|ge-)(?:\d+/)+|port ?)(\d+)", name, re.I)
    return m[1] if m else ""


OWNER, STATED = 2, 1      # how well a port number is founded: said by the owner, by the device, or (0) only counted


class Ports:
    """The part of the store that deals with ports."""

    def _ports(self, device_id):
        return [dict(r) for r in self.db.execute("SELECT * FROM port WHERE device_id=? ORDER BY id", (device_id,))]

    def _port_row(self, port_id):
        row = self.db.execute("SELECT * FROM port WHERE id=?", (port_id,)).fetchone()
        if not row:
            raise KeyError("no such port")
        return dict(row)

    def _owner(self, network, mac):
        """The device that has this MAC address, itself or on one of its ports."""
        row = self.db.execute("SELECT id FROM device WHERE network_id=? AND mac=?", (network, mac)).fetchone() or \
            self.db.execute("SELECT d.id FROM port p JOIN device d ON d.id=p.device_id WHERE d.network_id=? AND p.mac=?",
                            (network, mac)).fetchone()
        return row and row[0]

    def _known_as(self, network, facts, findings=None):
        """The device these facts belong to, if it is in the network already."""
        found = self._owner(network, facts["mac"])
        if found or not findings:
            return found
        neighbor = findings.get("neighbor") or {}
        neighbor = neighbor if neighbor.get("mac") == facts["mac"] else {}
        for mac in (neighbor.get("chassis"), neighbor.get("port_mac")):
            if _is_mac(mac) and (found := self._owner(network, mac)):
                return found
        new = {**facts, "neighbor": neighbor, "network_behind": findings["kind"] == "network"}
        return next((d["id"] for d in self.devices(network) if same_device({**d["facts"], "mac": d["mac"]}, new)), None)

    def _next_number(self, device_id):
        """The lowest number no port has. Ports are counted from left to right, so a gap is a port not seen yet."""
        used = {p["number"] for p in self._ports(device_id)}
        return next(str(n) for n in range(1, 10000) if str(n) not in used)

    def _add_port(self, device_id, mac, name="", number="", when=None, sure=OWNER):
        """Adds a port, or completes the entry that is there for it. Every port has a number: the given one,
        else the one the device states, else the next free one."""
        if self.device(device_id)["mac"] != mac:
            self._first_card(device_id, ip=False)
        if not number:
            number, sure = port_number(name), STATED
        ports = self._ports(device_id)
        if len(ports) == 1 and ports[0]["auto"] and not ports[0]["peer_id"]:     # only the placeholder so far
            port = ports[0]["id"]
            self.db.execute("UPDATE port SET mac=?, name=?, first_seen=?, last_seen=?, auto=0 WHERE id=?", (mac, name, when, when, port))
        else:
            self._first_card(device_id)
            port = self.db.execute("INSERT INTO port(device_id, mac, name, number, first_seen, last_seen) VALUES(?,?,?,?,?,?)",
                                   (device_id, mac, name, self._next_number(device_id), when, when)).lastrowid
        return self._claim(port, number, sure) if number else port

    def _first_card(self, device_id, ip=True):
        """While a device has one port, its addresses stand for that port. When more are added, they stay with the first."""
        d, ports = self.device(device_id), self._ports(device_id)
        if len(ports) == 1 and d["mac"] and not ports[0]["mac"]:
            self._own_port(d)
        if ip and d["cards"] and d["main_ip"] and len(ports) == 1:
            self.db.execute("UPDATE port SET own_ip=?, auto=0 WHERE id=?", (d["main_ip"], ports[0]["id"]))
            self.db.execute("UPDATE device SET main_ip='' WHERE id=?", (device_id,))

    def _without_card(self, port_id):
        """Before a card goes: if its address was the one to show first, that choice goes too."""
        d = self.device(self._port_row(port_id)["device_id"])
        if d["cards"] and d["main_ip"] and d["main_ip"] not in [p["ip"] for p in d["port_list"] if p["id"] != port_id]:
            self.db.execute("UPDATE device SET main_ip='' WHERE id=?", (d["id"],))

    def _claim(self, port_id, number, sure):
        """Gives a port a number. An entry with that number and no address is this port; any other one changes
        places with it, unless its own number is better founded. Returns the port, which may be the other entry."""
        p = self._port_row(port_id)
        other = self.db.execute("SELECT * FROM port WHERE device_id=? AND number=? AND id<>?", (p["device_id"], number, port_id)).fetchone()
        if other and bool(other["mac"]) != bool(p["mac"]) and not (other["peer_id"] and p["peer_id"]):
            keep, drop = sorted((p, dict(other)), key=lambda x: x["id"])
            seen, peer, color = p if p["mac"] else other, p["peer_id"] or other["peer_id"], p["color"] or other["color"]
            self.db.execute("UPDATE session SET port_id=? WHERE port_id=?", (keep["id"], drop["id"]))
            self._unplug(p["id"])
            self._unplug(other["id"])
            self.db.execute("DELETE FROM port WHERE id=?", (drop["id"],))
            self.db.execute("""UPDATE port SET mac=?, name=?, ip=?, first_seen=?, last_seen=?, label=?, number=?, sure=?, auto=0, own_ip=? WHERE id=?""",
                            (seen["mac"], seen["name"], seen["ip"], seen["first_seen"], seen["last_seen"],
                             p["label"] or other["label"], number, max(sure, other["sure"]), p["own_ip"] or other["own_ip"], keep["id"]))
            if peer:
                self._plug(keep["id"], peer, color)
            return keep["id"]
        if other:
            if sure < OWNER and other["sure"] >= sure:
                return port_id
            self.db.execute("UPDATE port SET number=? WHERE id=?", (p["number"] or self._next_number(p["device_id"]), other["id"]))
        self.db.execute("UPDATE port SET number=?, sure=? WHERE id=?", (number, sure, port_id))
        return port_id

    def _own_port(self, d):
        """Makes sure the address of the device itself is on one of its ports."""
        ports = self._ports(d["id"])
        if d["mac"] and not any(p["mac"] == d["mac"] for p in ports):
            if len(ports) == 1 and not ports[0]["mac"]:
                self.db.execute("UPDATE port SET mac=?, first_seen=?, last_seen=?, auto=0 WHERE id=?", (d["mac"], d["first_seen"], d["last_seen"], ports[0]["id"]))
            else:
                self._add_port(d["id"], d["mac"], when=d["last_seen"])
            self.db.execute("UPDATE port SET ip=? WHERE device_id=? AND mac=?", (usable_ip(d["facts"]), d["id"], d["mac"]))

    def _number_ports(self, network_id=None):
        """For what was stored while the number could also be a word, or be missing: words become labels."""
        for d in self.db.execute("SELECT id FROM device WHERE network_id=COALESCE(?, network_id)", (network_id,)).fetchall():
            for p in self._ports(d["id"]):
                if not (p["number"].isdecimal() and 1 <= int(p["number"]) <= 9999):
                    self.db.execute("UPDATE port SET label=CASE label WHEN '' THEN ? ELSE label END, number='', sure=0 WHERE id=?", (p["number"], p["id"]))
                else:
                    self.db.execute("UPDATE port SET number=? WHERE id=?", (str(int(p["number"])), p["id"]))
            taken = set()
            for p in self._ports(d["id"]):
                if not p["number"] or p["number"] in taken:
                    self.db.execute("UPDATE port SET number=? WHERE id=?", (self._next_number(d["id"]), p["id"]))
                    if number := port_number(p["name"]):
                        self._claim(p["id"], number, STATED)
                taken.add(p["number"])

    def _note_port(self, device_id, session, primary, findings, when):
        """Which port of the device the cable is in. None when the device does not let one tell its ports apart."""
        d, ports, now = self.device(device_id), self._ports(device_id), session["port_id"]
        now = now if any(p["id"] == now for p in ports) else None
        neighbor = findings.get("neighbor") or {}
        neighbor = neighbor if neighbor.get("mac") == primary["mac"] else {}
        elsewhere = primary["mac"] != d["mac"] and findings["kind"] == "device"      # such as the WAN port of a router
        if not neighbor and d["facts"].get("neighbor") and not elsewhere:
            return now      # it will introduce itself in a moment, and then names the port
        mac, name = port_mac(neighbor, primary["mac"]), port_name(neighbor)
        if not name and {d["mac"], *(p["mac"] for p in ports)} <= {mac, None}:
            return now
        fits = [p for p in ports if p["mac"] == mac and (not p["name"] or not name or p["name"] == name)]
        fits = [p for p in fits if p["name"] == name] or fits
        if len(fits) > 1:
            return now
        if fits:
            port = fits[0]["id"]
            self.db.execute("UPDATE port SET name=?, last_seen=?, first_seen=COALESCE(first_seen, ?) WHERE id=?",
                            (fits[0]["name"] or name, when, when, port))
            if fits[0]["sure"] < STATED and port_number(name):
                port = self._claim(port, port_number(name), STATED)
        else:
            if self._owner(d["network_id"], mac) not in (None, device_id):
                return now
            if d["mac"] not in (mac, primary["mac"], neighbor.get("chassis"), neighbor.get("port_mac")):
                self._own_port(d)
            port = self._add_port(device_id, mac, name, when=when)
        if now and now != port:
            self._drop_first_impression(now, session, port)
        return port

    def _note_addresses(self, device_id):
        """Which address each port has and which side it is on, from everything the Pi recorded there."""
        d, seen = self.device(device_id), []
        if not d:
            return
        for s in self.db.execute("SELECT port_id, kind, findings, started FROM session WHERE device_id=? AND findings IS NOT NULL ORDER BY started", (device_id,)):
            f = json.loads(s["findings"])
            if not (primary := f.get("primary")):
                continue
            fits = [p["id"] for p in d["port_list"] if p["id"] == s["port_id"]] or [p["id"] for p in d["port_list"] if p["mac"] == primary["mac"]]
            seen.append((fits[0] if len(fits) == 1 else None, s["kind"], primary, (f.get("dhcp_server") or {}).get("mac") == primary["mac"], s["started"]))
        inner = [(p["mac"], usable_ip(p)) for _, kind, p, *_ in seen if kind == "network"]
        for port, kind, primary, serves, started in seen:
            if not port:
                continue
            if ip := usable_ip(primary):        # one that was only lent does not replace a real one
                self.db.execute("UPDATE port SET ip=? WHERE id=?", (ip, port))
                if (told := self._port_row(port)["report"]) and json.loads(told)["time"] < started:
                    self.db.execute("UPDATE port SET report='' WHERE id=?", (port,))        # what a router said before is outdated
            asks = "leased by Pi" in (primary.get("ips") or {}).values()
            if kind == "network" and serves:
                self.db.execute("UPDATE port SET side='lan' WHERE id=?", (port,))
            elif kind == "device" and inner and primary["mac"] not in [m for m, _ in inner] and (asks or ip and ip not in [i for _, i in inner]):
                self.db.execute("UPDATE port SET side='wan' WHERE id=?", (port,))

    def _drop_first_impression(self, port_id, session, better=None):
        """A port noted in the first moments of this plug-in, corrected by what came later."""
        p = self.db.execute("SELECT * FROM port WHERE id=?", (port_id,)).fetchone()
        used = self.db.execute("SELECT 1 FROM session WHERE port_id=? AND id<>?", (port_id, session["id"])).fetchone()
        if p and not used and not p["peer_id"] and p["first_seen"] and p["first_seen"] >= session["started"]:
            self.db.execute("DELETE FROM port WHERE id=?", (port_id,))
            if better and p["sure"] > self._port_row(better)["sure"]:
                self._claim(better, p["number"], p["sure"])
            if better and p["label"]:
                self.db.execute("UPDATE port SET label=? WHERE id=? AND label=''", (p["label"], better))

    # ------------------------------------------------------------ by hand

    @staticmethod
    def _checked_number(value):
        text = str(value or "").strip()
        if text and not (text.isdecimal() and 1 <= int(text) <= 9999):
            raise ValueError("The port number is a whole number, such as 1. A name such as WAN goes into the label.")
        return str(int(text)) if text else ""

    @staticmethod
    def _checked_label(value):
        return " ".join(str(value or "").split())[:20]

    def _label(self, port_id, fields):
        if "label" in fields:
            self.db.execute("UPDATE port SET label=? WHERE id=?", (self._checked_label(fields["label"]), port_id))

    def add_port(self, device_id, fields):
        with self.change():
            d = self.device(device_id)
            if not d:
                raise KeyError("no such device")
            number, mac = self._checked_number(fields.get("number")), self._clean_mac(fields.get("mac"))
            if fields.get("card"):      # one more card: what is there so far is a card too, not a placeholder
                self.db.execute("UPDATE port SET auto=0 WHERE device_id=?", (device_id,))
            ports = self._ports(device_id)
            if number and (same := next((p for p in ports if p["number"] == number and not p["auto"]), None)):
                if not mac or same["mac"] or any(p["mac"] == mac for p in ports):
                    raise ValueError(f"Port {number} is already in the list.")
            if mac and any(p["mac"] == mac and (not number or p["sure"] < OWNER) for p in ports):
                raise ValueError("This MAC address is already in the list. Enter the number there.")
            if mac and self._owner(d["network_id"], mac) not in (None, device_id):
                raise ValueError("Another device has this MAC address. If both are one device, join them.")
            own = ports[0] if len(ports) == 1 and ports[0]["auto"] and not number and not mac else None
            if own:         # the placeholder counts as port 1, so the one asked for is another
                self.db.execute("UPDATE port SET auto=0 WHERE id=?", (own["id"],))
            port = self._add_port(device_id, mac, number=number)
            if not own and not mac:
                self.db.execute("UPDATE port SET auto=0 WHERE id=?", (port,))
            self._label(port, fields)
            self.touch()
            return port

    def edit_port(self, port_id, fields):
        """Changes the number, the label, the MAC or the IP address. Two ports of a device change places rather than share a number."""
        with self.change():
            device = self._port_row(port_id)["device_id"]
            if "number" in fields:
                number = self._checked_number(fields["number"])
                if not number:
                    raise ValueError("Every port has a number.")
                port_id = self._claim(port_id, number, OWNER)
                if count := int(self.device(device)["ports"] or 0):
                    self._fill_ports(device, count)
            self._label(port_id, fields)
            if "mac" in fields:
                self._set_mac(port_id, self._clean_mac(fields["mac"]))
            if "ip" in fields:
                self._set_ip(port_id, self._checked_ip(fields["ip"]))
            self.db.execute("UPDATE port SET auto=0 WHERE id=?", (port_id,))
            self.touch()
            return port_id

    def _set_ip(self, port_id, ip):
        """Typed in, so later connections do not change it. Nothing, or the recorded address, goes back to the recorded one."""
        d = self.device(self._port_row(port_id)["device_id"])
        p = next(p for p in d["port_list"] if p["id"] == port_id)
        if active := next((u for u in p.get("uplinks", []) if u["active"]), None):
            return self.set_uplink_ip(port_id, active["id"], "" if ip == active["found"] else ip)
        ip = "" if ip == p["found_ip"] else ip
        if p.get("ip_key"):
            self.db.execute(f"UPDATE device SET {p['ip_key']}=? WHERE id=?", (ip, d["id"]))
            ip = ""
        elif d["cards"] and d["main_ip"] and d["main_ip"] == p["ip"]:       # the card shown first stays first
            self.db.execute("UPDATE device SET main_ip=? WHERE id=?", (ip or p["found_ip"], d["id"]))
        self.db.execute("UPDATE port SET own_ip=? WHERE id=?", (ip, port_id))

    def _set_mac(self, port_id, mac):
        """The owner's word counts, also against what the Pi recorded. The first address of a device stands for the device."""
        p = self._port_row(port_id)
        d = self.device(p["device_id"])
        if mac == p["mac"]:
            return
        if same := next((q for q in d["port_list"] if mac and q["mac"] == mac), None):
            raise ValueError(f"Port {same['number']} of this device already has this MAC address.")
        if mac and (owner := self._owner(d["network_id"], mac)) not in (None, d["id"]):
            raise ValueError(f"{self._called(owner)} already has this MAC address.")
        self.db.execute("UPDATE port SET mac=?, report='' WHERE id=?", (mac, port_id))
        if d["mac"] in (None, p["mac"]):
            other = next((q["mac"] for q in self._ports(d["id"]) if q["mac"]), None)
            self.db.execute("UPDATE device SET mac=? WHERE id=?", (mac or other, d["id"]))
        self._spread_all(d["network_id"])

    def number_session(self, session_id, fields):
        """The owner says which port the cable is in."""
        with self.change():
            s = self.db.execute("SELECT * FROM session WHERE id=?", (session_id,)).fetchone()
            d = s and self.device(s["device_id"])
            if not d:
                raise KeyError("no such connection")
            number, now, when = self._checked_number(fields.get("number")), s["port_id"], s["ended"] or time.time()
            primary = (json.loads(s["findings"] or "{}").get("primary") or {}).get("mac")
            p = self._port_row(now) if now else None
            # Without a name or an address of its own, a port that was numbered before is another one with the same address.
            shared = p and not p["name"] and p["mac"] == d["mac"] and p["sure"] == OWNER and p["first_seen"] and p["first_seen"] < s["started"]
            if p and not (shared and number):
                port = self.edit_port(now, fields)
            else:
                if not number and len(d["port_list"]) > 1:
                    raise ValueError("Enter the port number first.")
                same = next((q for q in d["port_list"] if q["number"] == (number or d["port_list"][0]["number"])), None)
                port = same["id"] if same else self._add_port(d["id"], primary, number=number, when=when)
                self.db.execute("""UPDATE port SET mac=COALESCE(mac, ?), first_seen=COALESCE(first_seen, ?), last_seen=?, auto=0,
                                   sure=MAX(sure, ?) WHERE id=?""", (primary, when, when, OWNER if number else 0, port))
                self._label(port, fields)
            self.db.execute("UPDATE session SET port_id=? WHERE id=?", (port, session_id))
            self.touch()
            return port

    def delete_port(self, port_id):
        with self.change():
            self._without_card(port_id)
            self.disconnect(port_id)
            self.db.execute("UPDATE session SET port_id=NULL WHERE port_id=?", (port_id,))
            p = self._port_row(port_id)
            self.db.execute("DELETE FROM port WHERE id=?", (port_id,))
            d = self.device(p["device_id"])
            if p["mac"] and p["mac"] == d["mac"] and d["cards"] and not d["first_seen"]:
                self.db.execute("UPDATE device SET mac=? WHERE id=?", (next((q["mac"] for q in d["port_list"] if q["mac"]), None), d["id"]))
            self.touch()

    def separate_port(self, port_id):
        """This address was no port of the device, but a device of its own."""
        with self.change():
            self._without_card(port_id)
            p = self._port_row(port_id)
            d = self.device(p["device_id"])
            if not p["mac"] or p["mac"] == d["mac"]:
                raise ValueError("This is the address of the device itself.")
            facts = {"mac": p["mac"]}
            sessions = [s for s in self.sessions(None, d["network_id"]) if s["port_id"] == port_id]
            for s in reversed(sessions):
                if ((s["findings"] or {}).get("primary") or {}).get("mac") == p["mac"]:
                    facts.update(s["findings"]["primary"], network_behind=s["findings"]["kind"] == "network")
            new = self.db.execute("INSERT INTO device(network_id, mac, facts, first_seen, last_seen, main_ip) VALUES(?,?,?,?,?,?)",
                                  (d["network_id"], p["mac"], json.dumps(facts), p["first_seen"], p["last_seen"], p["own_ip"])).lastrowid
            self.db.execute("UPDATE session SET device_id=?, port_id=NULL WHERE port_id=?", (new, port_id))
            self.disconnect(port_id)
            self.db.execute("DELETE FROM port WHERE id=?", (port_id,))
            rest = self._ports(d["id"])
            if len(rest) == 1 and rest[0]["mac"] == d["mac"] and not rest[0]["name"] and rest[0]["sure"] < OWNER \
                    and not rest[0]["label"] and not rest[0]["peer_id"]:
                self.delete_port(rest[0]["id"])
            self.touch()
            return new

    def join(self, device_id, into, number="", label=""):
        """Two entries are one device: the first becomes a port of the second."""
        with self.change():
            a, b = self.device(device_id), self.device(into)
            if not a or not b or a["network_id"] != b["network_id"] or a["id"] == b["id"] or "uplink" in (a["type"], b["type"]):
                raise ValueError("Choose another device of this network.")
            for d in (a, b):
                if d["main_ip"]:
                    self._first_card(d["id"])
            a, b = self.device(a["id"]), self.device(b["id"])
            keep = {k: b[k] or a[k] for k in ("name", "type", "room", "model", "ports", "main_ip", "wan_ip", "lan_ip", "wan_dynamic", "guess", "mac")}
            keep["guess"] = json.dumps(keep["guess"]) if keep["guess"] else None
            keep["notes"] = "\n".join(dict.fromkeys(n for n in (b["notes"], a["notes"]) if n))[:4000]
            keep["facts"] = json.dumps({**a["facts"], **b["facts"]})
            for key, best in (("first_seen", min), ("last_seen", max)):
                times = [d[key] for d in (a, b) if d[key]]
                keep[key] = best(times) if times else None
            if (login := self.router(a["id"])).get("account") and not self.router(b["id"]).get("account"):
                self.db.execute("UPDATE device SET router=? WHERE id=?", (json.dumps(login), b["id"]))
            for port in self._between(a["id"], b["id"]):
                self._unplug(port)
            if a["uplink_id"] and b["uplink_id"]:
                if a["active"] and a["uplink_id"] == b["uplink_id"]:
                    self._activate(b["uplink_id"], b["id"])
                self._leave(a["id"], a["uplink_id"])
            elif a["uplink_id"]:
                self.db.execute("UPDATE device SET uplink_id=?, active=? WHERE id=?", (a["uplink_id"], a["active"], b["id"]))
            self.db.execute("UPDATE uplink_change SET device_id=? WHERE device_id=?", (b["id"], a["id"]))
            if a["mac"] and b["mac"]:
                self._own_port(b)
                self._own_port(a)
            number, label, only = self._checked_number(number), self._checked_label(label), self._ports(a["id"])
            if len(only) == 1:
                self.db.execute("UPDATE port SET auto=CASE WHEN ?<>'' THEN 0 ELSE auto END, label=CASE ? WHEN '' THEN label ELSE ? END WHERE id=?",
                                (number + label, label, label, only[0]["id"]))
            parent = b["parent_id"] if b["parent_id"] != a["id"] else None
            parent = parent or (a["parent_id"] if a["parent_id"] != b["id"] else None)
            self.db.execute("UPDATE device SET parent_id=NULL WHERE id IN (?,?)", (a["id"], b["id"]))
            self.db.execute("UPDATE device SET parent_id=? WHERE parent_id=?", (b["id"], a["id"]))
            self.db.execute("UPDATE session SET device_id=? WHERE device_id=?", (b["id"], a["id"]))
            for p in self._ports(a["id"]):
                if p["auto"] and not p["peer_id"] and not p["own_ip"]:
                    self.db.execute("DELETE FROM port WHERE id=?", (p["id"],))
                    continue
                same = next((q for q in self._ports(b["id"]) if p["mac"] and (q["mac"], q["name"]) == (p["mac"], p["name"])), None)
                if same and not (same["peer_id"] and p["peer_id"]):
                    if p["peer_id"]:
                        self._unplug(p["id"])
                        self._plug(same["id"], p["peer_id"], p["color"])
                    self.db.execute("UPDATE port SET label=CASE label WHEN '' THEN ? ELSE label END, own_ip=CASE own_ip WHEN '' THEN ? ELSE own_ip END WHERE id=?", (p["label"], p["own_ip"], same["id"]))
                    self.db.execute("UPDATE session SET port_id=? WHERE port_id=?", (same["id"], p["id"]))
                    self.db.execute("DELETE FROM port WHERE id=?", (p["id"],))
                else:
                    self.db.execute("UPDATE port SET device_id=?, number=?, sure=0 WHERE id=?", (b["id"], self._next_number(b["id"]), p["id"]))
                    typed = number if len(only) == 1 else ""
                    self._claim(p["id"], typed or p["number"], OWNER if typed else min(p["sure"], STATED))
            self.db.execute("DELETE FROM device WHERE id=?", (a["id"],))
            self.db.execute(f"UPDATE device SET {', '.join(f'{k}=?' for k in keep)} WHERE id=?", (*keep.values(), b["id"]))
            self._note_addresses(b["id"])
            for other in ([parent] if parent else []) + self._neighbours(b["id"]):
                if self._between(b["id"], other):
                    self._hang(b["id"], other)
            self.touch()
            return b["id"]

    def suggestions(self, network):
        """Entries that look like a port of another one: {entry: that device}."""
        apart, found = self.setting("apart", []), {}
        known = self.devices(network)
        for d in known:
            facts = {**d["facts"], "mac": d["mac"]}
            for r in known:
                router = {**r["facts"], "mac": r["mac"]}
                if r is not d and [d["id"], r["id"]] not in apart and (_wan_side(router, facts) or may_be_same(router, facts)) \
                        and _distance(r["mac"], d["mac"]) is not None:
                    found.setdefault(d["id"], r["id"])
        return found

    def keep_apart(self, device_id, other):
        self.set_setting("apart", [*self.setting("apart", []), [device_id, other]])

    def _group_recorded(self):
        """Once, for what was recorded before ports were kept: joins duplicates and fills the port lists."""
        for network in [n["id"] for n in self.networks()]:
            kept = []
            for d in self.devices(network):         # last seen first
                facts = {**d["facts"], "mac": d["mac"]}
                same = next((k for k in kept if same_device({**k["facts"], "mac": k["mac"]}, facts)
                             and not (k["name"] and d["name"] and k["name"] != d["name"])), None)
                if same:
                    self.join(d["id"], same["id"])
                else:
                    kept.append(d)
            for s in reversed(self.sessions(None, network)):
                f = s["findings"] or {}
                if s["device_id"] and f.get("primary") and self.device(s["device_id"]):
                    port = self._note_port(s["device_id"], s, f["primary"], f, s["ended"] or s["started"])
                    self.db.execute("UPDATE session SET port_id=? WHERE id=?", (port, s["id"]))
