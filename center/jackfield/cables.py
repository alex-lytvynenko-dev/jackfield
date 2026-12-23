"""Cables: each one joins a port of one device to a port of another, and a port holds one cable at most.
From them the map gets its tree: device.parent_id always follows a cable, and cables beyond the tree stay extra."""
from .ports import is_wifi, port_side

COLORS = ("", "blue", "red", "orange", "yellow", "purple", "pink", "grey")       # "" is the usual one
RANK = {"uplink": -1, "router": 0, "modem": 0, "switch": 1, "hub": 1, "access point": 2}


def _order(port):
    n = port["number"]
    return (int(n) if n.isdecimal() else 0, port["id"])


class Cables:
    """The part of the store that deals with cables."""

    def _called(self, device_id):
        d = self.device(device_id)
        return d["name"] or (d["guess"] or {}).get("name") or d["facts"].get("hostname") or d["facts"].get("vendor") or d["mac"] or "the device"

    def _ensure_ports(self):
        """Every device has at least one port. It is a placeholder until something is known about it."""
        self.db.execute("""INSERT INTO port(device_id, number, auto)
            SELECT id, '1', 1 FROM device WHERE id NOT IN (SELECT device_id FROM port)""")

    def _fill_ports(self, device_id, count):
        """A list as long as the device has ports. Ports that something is known about are never removed."""
        if count > 1:
            self._first_card(device_id)
        used = {p["number"] for p in self._ports(device_id)}
        for n in range(1, count + 1):
            if str(n) not in used:
                self.db.execute("INSERT INTO port(device_id, number, auto) VALUES(?,?,1)", (device_id, str(n)))
        for p in self._ports(device_id):
            if p["auto"] and not p["mac"] and not p["peer_id"] and not p["label"] and not p["own_ip"] and int(p["number"]) > count:
                self.db.execute("DELETE FROM port WHERE id=?", (p["id"],))

    def _new_port(self, device_id):
        """The next port by number."""
        d, n = self.device(device_id), self._next_number(device_id)
        if d["ports"] and int(n) > int(d["ports"]):
            raise ValueError(f"All {d['ports']} ports of {self._called(device_id)} are in use.")
        self._first_card(device_id)
        return self.db.execute("INSERT INTO port(device_id, number, auto) VALUES(?,?,1)", (device_id, n)).lastrowid

    def _free_port(self, device_id, up=False):
        """The first free one, or the WAN port for a cable that leads up."""
        free = sorted((p for p in self._ports(device_id) if not p["peer_id"] and not is_wifi(p)), key=lambda p: (up and port_side(p) != "wan", _order(p)))
        return free[0]["id"] if free else self._new_port(device_id)

    def _plug(self, a, b, color=""):
        """A cable that only moves to another port brings its color along."""
        self.db.execute("UPDATE port SET peer_id=?, color=? WHERE id=?", (b, color, a))
        self.db.execute("UPDATE port SET peer_id=?, color=? WHERE id=?", (a, color, b))

    def _unplug(self, port_id):
        self.db.execute("UPDATE port SET peer_id=NULL, color='' WHERE id=? OR peer_id=?", (port_id, port_id))

    def _between(self, a, b):
        return [r[0] for r in self.db.execute("""SELECT p.id FROM port p JOIN port q ON p.peer_id=q.id
                                                 WHERE p.device_id=? AND q.device_id=?""", (a, b))]

    def _neighbours(self, device_id):
        return [r[0] for r in self.db.execute("""SELECT DISTINCT q.device_id FROM port p JOIN port q ON p.peer_id=q.id
                                                 WHERE p.device_id=? ORDER BY q.device_id""", (device_id,))]

    def _rank(self, d):
        kind = d["type"] or (d["guess"] or {}).get("type") or ("switch" if d["facts"].get("network_behind") or d["facts"].get("unmanaged") else "")
        return RANK.get(kind, 3)

    def _hang(self, a, b):
        """Puts one of two cabled devices below the other on the map, unless they are connected there already."""
        one, two = self.device(a), self.device(b)
        if one["parent_id"] == b or two["parent_id"] == a:
            return
        pairs = [(one, b), (two, a)] if self._rank(one) >= self._rank(two) else [(two, a), (one, b)]
        for child, parent in pairs:
            if not child["parent_id"]:
                try:
                    self.db.execute("UPDATE device SET parent_id=? WHERE id=?", (self._checked_parent(child["id"], parent), child["id"]))
                    return
                except ValueError:
                    pass        # connected through others already: an extra cable

    def _loosen(self, a, b):
        """After a cable between two devices is gone."""
        if self._between(a, b):
            return
        for child, parent in ((a, b), (b, a)):
            if self.db.execute("UPDATE device SET parent_id=NULL WHERE id=? AND parent_id=?", (child, parent)).rowcount:
                for d in (a, b):        # an extra cable may hold it on the map
                    for other in self._neighbours(d):
                        self._hang(d, other)

    def _set_parent(self, child, parent, where=""):
        """Connects a device below another one, on the next free ports where none are given."""
        d, now = self.device(child), self.device(child)["parent_id"]
        if parent and (d["uplink_id"] or d["type"] == "uplink"):
            raise ValueError("The uplink group is at the top of the map. Connect other devices to it instead.")
        if parent and (above := self.device(int(parent))) and above["uplink_id"] and not self._between(child, above["id"]):
            parent = above["uplink_id"]
        if parent:              # dropped onto the one just below it: the two change places
            swapped = self.db.execute("UPDATE device SET parent_id=NULL WHERE id=? AND parent_id=?", (int(parent), child)).rowcount
        parent = self._checked_parent(child, parent)
        ports = None
        if parent and not self._between(child, parent):
            there = next((p for p in self._ports(parent) if where and where in (p["number"], p["label"])), None)
            if where and not there:
                there = {"id": self._add_port(parent, None, number=where if where.isdecimal() else ""), "peer_id": None}
                if not where.isdecimal():
                    self._label(there["id"], {"label": where})
            ports = (there["id"] if there and not there["peer_id"] else self._free_port(parent))
        if now and now != parent and not (parent and swapped):
            for port in self._between(child, now):
                self._unplug(port)
        self.db.execute("UPDATE device SET parent_id=? WHERE id=?", (parent, child))
        if ports:
            self._plug(self._free_port(child, True), ports)
        if not parent or swapped:       # its other cables stay, wherever they lead now
            for other in self._neighbours(child):
                self._hang(child, other)

    def _cut_all(self, device_id):
        for other in self._neighbours(device_id):
            for port in self._between(device_id, other):
                self._unplug(port)
            self._loosen(device_id, other)

    # ------------------------------------------------------------ by hand

    def connect(self, port_id, device_id, to=None):
        """Plugs a cable into a port. `to` is a port of the other device, "new" for its next number,
        or nothing for its next free port. The cable that was in port_id is taken out."""
        with self.change():
            p, d = self._port_row(port_id), self.device(device_id)
            own = self.device(p["device_id"])
            if not d or d["network_id"] != own["network_id"]:
                raise ValueError("Choose another device of this network.")
            if d["id"] == own["id"]:
                raise ValueError("A device cannot be connected to itself.")
            if d["id"] == own["uplink_id"] or own["id"] == d["uplink_id"]:
                raise ValueError("This router is part of that uplink group.")
            if to and to != "new":
                q = self._port_row(int(to))
                if q["device_id"] != d["id"]:
                    raise ValueError("That port belongs to a different device.")
                if q["peer_id"] and q["peer_id"] != port_id:
                    other = self._port_row(q["peer_id"])
                    raise ValueError(f"Port {q['number']} of {self._called(d['id'])} is already connected to "
                                     f"{self._called(other['device_id'])}. Disconnect it there first.")
            if p["peer_id"]:
                before = self._port_row(p["peer_id"])
                if not to and before["device_id"] == d["id"]:
                    return p["peer_id"]
                self._unplug(port_id)
            else:
                before = None
            to = self._new_port(d["id"]) if to == "new" else int(to) if to else self._free_port(d["id"])
            self._plug(port_id, to, p["color"])
            if before and before["device_id"] != d["id"]:
                self._loosen(own["id"], before["device_id"])
            self._hang(own["id"], d["id"])
            self.touch()
            return to

    def _paint(self, port_id, color):
        self.db.execute("UPDATE port SET color=? WHERE id=? OR peer_id=?", (color, port_id, port_id))

    def color_cable(self, port_id, color):
        with self.change():
            if color not in COLORS:
                raise ValueError("Unknown color.")
            if not self._port_row(port_id)["peer_id"]:
                raise ValueError("There is no cable in this port.")
            self._paint(port_id, color)
            self.touch()

    def disconnect(self, port_id):
        with self.change():
            p = self._port_row(port_id)
            if p["peer_id"]:
                other = self._port_row(p["peer_id"])["device_id"]
                self._unplug(port_id)
                self._loosen(p["device_id"], other)
            self.touch()
