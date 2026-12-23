"""The way to the internet: interchangeable routers share one place on the map, and one of them is active.
Also puts everything else below it: what is up and what is down follows from the uplink and from WAN ports."""
import heapq
import ipaddress
import json
import time

from .ports import port_side

UPLINK = "uplink"       # the type of the group, which is kept like a device so that it has ports and cables


def _network_of(facts):
    """The address range a router serves."""
    served = facts.get("dhcp_server") or {}
    try:
        return ipaddress.ip_network(f"{served.get('server') or facts.get('ip')}/{served['mask']}", strict=False)
    except (KeyError, ValueError):
        return None


class Uplinks:
    """The part of the store that deals with uplink groups and the direction of the map."""

    def _members(self, group):
        return [dict(r) for r in self.db.execute("SELECT * FROM device WHERE uplink_id=? ORDER BY id", (group,))]

    def _group(self, group):
        row = self.db.execute("SELECT * FROM device WHERE id=? AND type=?", (group, UPLINK)).fetchone()
        if not row:
            raise KeyError("no such uplink group")
        return dict(row)

    def uplinks(self, network_id=None):
        with self.lock:
            groups = [d for d in self.devices(network_id) if d["type"] == UPLINK]
            for g in groups:
                g["members"] = [m["id"] for m in self._members(g["id"])]
                g["changes"] = [dict(r) for r in self.db.execute(
                    "SELECT device_id, name, time FROM uplink_change WHERE group_id=? ORDER BY time DESC, rowid DESC LIMIT 200", (g["id"],))]
            return groups

    def new_uplink(self, fields):
        with self.change():
            members = [int(x) for x in fields.get("members") or []]
            if not members:
                raise ValueError("Choose at least one router.")
            group = self.db.execute("INSERT INTO device(network_id, name, type) VALUES(?,?,?)",
                                    (self.network, self._uplink_name(fields.get("name") or "Internet uplink"), UPLINK)).lastrowid
            for m in members:
                self._take_in(group, m)
            self._activate(group, int(fields.get("active") or members[0]))
            self.touch()
            return group

    @staticmethod
    def _uplink_name(name):
        if not (name := " ".join(str(name).split())[:120]):
            raise ValueError("Give the group a name.")
        return name

    def edit_uplink(self, group, fields):
        """name, active (a router), add (a router) or remove (a router)."""
        with self.change():
            self._group(group)
            if "name" in fields:
                self.db.execute("UPDATE device SET name=? WHERE id=?", (self._uplink_name(fields["name"]), group))
            if "add" in fields:
                self._take_in(group, int(fields["add"] or 0))
            if "active" in fields:
                self._activate(group, int(fields["active"] or 0))
            if "remove" in fields:
                self._leave(int(fields["remove"] or 0), group)
            self.touch()

    def _take_in(self, group, device):
        d, g = self.device(device), self._group(group)
        if not d or d["network_id"] != g["network_id"] or d["type"] == UPLINK:
            raise ValueError("Choose a router of this network.")
        if d["uplink_id"]:
            raise ValueError(f"{self._called(device)} is in an uplink group already.")
        self._ensure_ports()
        # The cable that leads down now belongs to whichever router is active. The router's other cables stay its own.
        for p in d["port_list"]:
            other = p["peer_id"] and self.device(self._port_row(p["peer_id"])["device_id"])
            if other and p["side"] != "wan" and (self._rank(other) <= 1 or any(q["id"] == p["peer_id"] and q["side"] == "wan" for q in other["port_list"])):
                self._unplug(p["id"])
                if other["id"] != group:
                    self._plug(self._free_port(group), p["peer_id"], p["color"])
        self.db.execute("UPDATE device SET uplink_id=?, active=0, parent_id=NULL WHERE id=?", (group, device))

    def _activate(self, group, device):
        members = {m["id"]: m for m in self._members(group)}
        if device not in members:
            raise ValueError("This router is not in the uplink group.")
        if members[device]["active"]:
            return
        self.db.execute("UPDATE device SET active=(id=?) WHERE uplink_id=?", (device, group))
        self.db.execute("INSERT INTO uplink_change(group_id, device_id, name, time) VALUES(?,?,?,?)",
                        (group, device, self._called(device), time.time()))

    def _leave(self, device, group):
        members = self._members(group)
        if device not in [m["id"] for m in members]:
            raise ValueError("This router is not in the uplink group.")
        if len(members) == 1:
            return self._dissolve(group)
        if next(m for m in members if m["id"] == device)["active"]:
            self._activate(group, next(m["id"] for m in members if m["id"] != device))
        self.db.execute("UPDATE device SET uplink_id=NULL, active=0 WHERE id=?", (device,))

    def _dissolve(self, group):
        """The routers stay. The active one keeps the cables."""
        active = next((m["id"] for m in self._members(group) if m["active"]), None)
        self.db.execute("UPDATE device SET uplink_id=NULL, active=0 WHERE uplink_id=?", (group,))
        for p in self._ports(group):
            if p["peer_id"]:
                self._unplug(p["id"])
                if active:
                    try:
                        self._plug(self._free_port(active), p["peer_id"], p["color"])
                    except ValueError:
                        pass        # it has fewer ports than the group had cables
        self.db.execute("UPDATE device SET parent_id=NULL WHERE parent_id=?", (group,))
        self.db.execute("DELETE FROM port WHERE device_id=?", (group,))
        self.db.execute("DELETE FROM uplink_change WHERE group_id=?", (group,))
        self.db.execute("DELETE FROM device WHERE id=?", (group,))

    def delete_uplink(self, group):
        with self.change():
            self._group(group)
            self._dissolve(group)
            self.touch()

    # ------------------------------------------------------------ the WAN address behind each router

    def _leads_to(self, port):
        """The routers a WAN port may be behind: straight, or through switches, but not through another router."""
        row = port["peer_id"] and self.db.execute("SELECT device_id FROM port WHERE id=?", (port["peer_id"],)).fetchone()
        at, seen = row and row[0], {port["device_id"]}
        while at and at not in seen:
            seen.add(at)
            d = dict(self.db.execute("SELECT * FROM device WHERE id=?", (at,)).fetchone())
            if group := at if d["type"] == UPLINK else d["uplink_id"]:
                return self._members(group)
            if (d["type"] or (json.loads(d["guess"] or "{}") or {}).get("type")) == "router" or any(port_side(p) == "wan" for p in self._ports(at)):
                return []
            at = d["parent_id"]
        return []

    def _behind_uplink(self, port):
        """Sets the address of a WAN port to the one it has behind the active router, or to nothing if that is not known."""
        members = self._leads_to(port) if port["side"] == "wan" else []
        if not members:
            return
        given = json.loads(port["uplink_ips"] or "{}")
        port["uplinks"] = []
        for m in members:
            served, ip = _network_of(json.loads(m["facts"] or "{}")), ""
            if port["ip"]:       # what the Pi saw fits one of the routers
                if served and served.version == ipaddress.ip_address(port["ip"]).version and ipaddress.ip_address(port["ip"]) in served:
                    ip = port["ip"]
            if not ip and port.get("reported") and port["report"].get("via") == m["id"]:
                ip = port["report"]["ip"]
            port["uplinks"].append({"id": m["id"], "active": bool(m["active"]), "ip": given.get(str(m["id"])) or ip, "found": ip})
        port["ip"] = next((u["ip"] for u in port["uplinks"] if u["active"]), "")

    def set_uplink_ip(self, port_id, device, value):
        with self.change():
            p, value = self._port_row(port_id), self._checked_ip(value)
            given = {k: v for k, v in json.loads(p["uplink_ips"] or "{}").items() if k != str(int(device))}
            if value:
                given[str(int(device))] = value
            self.db.execute("UPDATE port SET uplink_ips=? WHERE id=?", (json.dumps(given), port_id))
            self.touch()

    @staticmethod
    def _checked_ip(value):
        try:
            return str(ipaddress.ip_address(str(value).strip())) if str(value or "").strip() else ""
        except ValueError:
            raise ValueError("This is not an IP address.") from None

    # ------------------------------------------------------------ up and down

    def _orient(self):
        """Everything hangs below the uplink, and a device with a WAN port below what that port is connected to.
        Where neither is known, the map stays as the owner arranged it. No cable is changed."""
        rows = {r["id"]: dict(r) for r in self.db.execute("SELECT * FROM device")}
        node = lambda device: rows[device]["uplink_id"] or device
        ports = {r["id"]: dict(r) for r in self.db.execute("SELECT id, device_id, label, side, peer_id FROM port")}
        links = {}
        for p in ports.values():
            q = ports.get(p["peer_id"])
            if q and node(p["device_id"]) != node(q["device_id"]):
                links.setdefault(node(p["device_id"]), []).append((p, q))
        above = lambda p, q: port_side(p) == "wan" and port_side(q) != "wan"        # q is on the side of the internet
        parents, done = {m: None for m, r in rows.items() if r["uplink_id"] or r["type"] == UPLINK}, set()

        def spread(start, follow):
            found, todo = {start}, [start]
            while todo:
                for p, q in links.get(todo.pop(), []):
                    n = node(q["device_id"])
                    if n not in found and follow(p, q):
                        found.add(n)
                        todo.append(n)
            return found

        for start in links:
            if start in done:
                continue
            part = spread(start, lambda p, q: True)
            done |= part
            if not any(rows[n]["type"] == UPLINK for n in part) and not any(above(p, q) for n in part for p, q in links[n]):
                continue
            tops, left = [], set(part)      # groups of devices joined by ordinary cables, with nothing above them
            while left:
                level = spread(min(left), lambda p, q: not above(p, q) and not above(q, p))
                left -= level
                if not any(above(p, q) and node(q["device_id"]) not in level for n in level for p, q in links[n]):
                    tops.append(level)
            best = lambda n: (rows[n]["type"] != UPLINK, rows[n]["parent_id"] is not None or self._rank(self._device(rows[n], False)) > 2,
                              self._rank(self._device(rows[n], False)), n)
            top = max(tops or [part], key=lambda t: (any(rows[n]["type"] == UPLINK for n in t), len(t), -min(t)))
            root = min(top, key=best)
            parents[root], reached, todo, count = None, set(), [(0, 0, 0, 0, root, None)], 0
            while todo:
                wrong, new, depth, _, n, parent = heapq.heappop(todo)
                if n in reached:
                    continue
                reached.add(n)
                parents[n] = parent
                for p, q in links[n]:
                    a, b, count = p["device_id"], q["device_id"], count + 1
                    old = rows[a]["parent_id"] == b or rows[b]["parent_id"] == a
                    heapq.heappush(todo, (wrong + above(p, q), new + (not old), depth + 1, count, node(b), a))
        for device, parent in parents.items():
            if rows[device]["parent_id"] != parent:
                self.db.execute("UPDATE device SET parent_id=? WHERE id=?", (parent, device))
