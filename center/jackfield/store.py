"""Everything the control center remembers, in one SQLite file."""
import contextlib
import json
import os
import re
import sqlite3
import threading
import time
import uuid

from .cables import COLORS, Cables
from .ports import MAC, Ports, settle_addresses, port_side
from .routers import Reports
from .undo import Undo
from .uplink import UPLINK, Uplinks

# A network is a named collection of devices with its map and history. It is not tied to an address range.
SCHEMA = [
    "CREATE TABLE IF NOT EXISTS setting(key TEXT PRIMARY KEY, value TEXT)",
    "CREATE TABLE IF NOT EXISTS network(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, created REAL, context TEXT DEFAULT '')",
    """CREATE TABLE IF NOT EXISTS session(id TEXT PRIMARY KEY, network_id INTEGER NOT NULL, started REAL, ended REAL,
        kind TEXT, speed TEXT, device_id INTEGER, findings TEXT, port_id INTEGER)""",
    """CREATE TABLE IF NOT EXISTS port(id INTEGER PRIMARY KEY AUTOINCREMENT, device_id INTEGER NOT NULL, mac TEXT,
        name TEXT DEFAULT '', number TEXT DEFAULT '', first_seen REAL, last_seen REAL,
        auto INTEGER DEFAULT 0, peer_id INTEGER, ip TEXT DEFAULT '', label TEXT DEFAULT '', sure INTEGER DEFAULT 0,
        side TEXT DEFAULT '', uplink_ips TEXT DEFAULT '', color TEXT DEFAULT '', report TEXT DEFAULT '', own_ip TEXT DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS device(id INTEGER PRIMARY KEY AUTOINCREMENT, network_id INTEGER NOT NULL, mac TEXT,
        name TEXT DEFAULT '', type TEXT DEFAULT '', room TEXT DEFAULT '', notes TEXT DEFAULT '', parent_id INTEGER,
        port TEXT DEFAULT '', facts TEXT DEFAULT '{}', guess TEXT, guess_state TEXT DEFAULT '', first_seen REAL,
        last_seen REAL, model TEXT DEFAULT '', ports TEXT DEFAULT '', main_ip TEXT DEFAULT '', uplink_id INTEGER,
        active INTEGER DEFAULT 0, router TEXT DEFAULT '', wan_ip TEXT DEFAULT '',
        lan_ip TEXT DEFAULT '', wan_dynamic TEXT DEFAULT '', UNIQUE(network_id, mac))""",
    "CREATE TABLE IF NOT EXISTS talk(id INTEGER PRIMARY KEY AUTOINCREMENT, network_id INTEGER NOT NULL, role TEXT, text TEXT, by TEXT DEFAULT '', time REAL)",
    "CREATE TABLE IF NOT EXISTS uplink_change(group_id INTEGER NOT NULL, device_id INTEGER, name TEXT, time REAL)",
    "CREATE TABLE IF NOT EXISTS viewer(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, token TEXT NOT NULL UNIQUE, created REAL, seen REAL)",
    "CREATE TABLE IF NOT EXISTS deleted(kind TEXT NOT NULL, uid TEXT NOT NULL, time REAL)",
]
ADDED_LATER = [("network", "context", "TEXT DEFAULT ''"), ("device", "model", "TEXT DEFAULT ''"),
               ("device", "ports", "TEXT DEFAULT ''"), ("session", "port_id", "INTEGER"),
               ("port", "auto", "INTEGER DEFAULT 0"), ("port", "peer_id", "INTEGER"), ("port", "ip", "TEXT DEFAULT ''"),
               ("port", "label", "TEXT DEFAULT ''"), ("port", "sure", "INTEGER DEFAULT 0"),
               ("port", "side", "TEXT DEFAULT ''"), ("device", "main_ip", "TEXT DEFAULT ''"),
               ("port", "uplink_ips", "TEXT DEFAULT ''"), ("device", "uplink_id", "INTEGER"), ("device", "active", "INTEGER DEFAULT 0"),
               ("port", "color", "TEXT DEFAULT ''"), ("port", "report", "TEXT DEFAULT ''"), ("port", "own_ip", "TEXT DEFAULT ''"), ("device", "router", "TEXT DEFAULT ''"),
               *(("device", c, "TEXT DEFAULT ''") for c in ("wan_ip", "lan_ip", "wan_dynamic")),
               *((t, c, kind) for t in ("network", "device", "port") for c, kind in (("uid", "TEXT"), ("changed", "REAL")))]
# What its owner can change in a record. Such a change is dated, so that two copies could be compared one day.
OWNED = {"network": ("name", "context"),
         "device": ("mac", "name", "type", "room", "notes", "model", "ports", "main_ip", "wan_ip", "lan_ip", "wan_dynamic", "parent_id", "uplink_id", "active"),
         "port": ("mac", "number", "label", "ip", "own_ip", "color", "peer_id")}
NOW = "(julianday('now') - 2440587.5) * 86400"
OLD_DEVICE = "id, mac, name, type, room, notes, parent_id, port, facts, guess, guess_state, first_seen, last_seen"
OLD_SESSION = "id, started, ended, kind, speed, device_id, findings"
FILE_FORMAT = "jackfield-network"         # "rpa-network" in files from before the first release
EDITABLE = {"name": 120, "type": 40, "room": 80, "notes": 4000, "model": 120, "ports": 3, "main_ip": 45, "wan_ip": 45, "lan_ip": 45, "wan_dynamic": 1}
ADDRESSES = ("main_ip", "wan_ip", "lan_ip")


class Store(Ports, Cables, Uplinks, Reports, Undo):
    def __init__(self, path):
        self.path = path
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        self.changed = threading.Condition(self.lock)
        self.version, self.changing, self.bin = 1, False, {}
        self.seat = threading.local()       # who is asking: "mac", the id of a paired device, or nobody for the program itself
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA wal_autocheckpoint=25")      # keeps jackfield.db itself up to date, for whoever copies it
        self._prepare()
        self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()

    def _prepare(self):
        columns = [r["name"] for r in self.db.execute("PRAGMA table_info(device)")]
        old = columns and "network_id" not in columns
        portless = columns and not self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='port'").fetchone()
        uncabled = columns and "peer_id" not in [r["name"] for r in self.db.execute("PRAGMA table_info(port)")]
        unlabelled = columns and "label" not in [r["name"] for r in self.db.execute("PRAGMA table_info(port)")]
        sideless = columns and "side" not in [r["name"] for r in self.db.execute("PRAGMA table_info(port)")]
        single = columns and "uplink_id" not in columns
        if columns and "uid" not in columns:       # an older version: its file is kept as it was
            name = f"{self.path}.before-{'networks' if old else 'ports' if portless else 'cables' if uncabled else 'labels' if unlabelled else 'addresses' if sideless else 'uplink' if single else 'sharing'}"
            with sqlite3.connect(name) as copy:
                self.db.backup(copy)
            copy.close()
            os.chmod(name, 0o600)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if old:
                self.db.execute("ALTER TABLE device RENAME TO old_device")
                self.db.execute("ALTER TABLE session RENAME TO old_session")
            for statement in SCHEMA:
                self.db.execute(statement)
            for table, column, kind in ADDED_LATER:
                if column not in [r["name"] for r in self.db.execute(f"PRAGMA table_info({table})")]:
                    self.db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")
            self._identify()
            network = self._network_or_new()
            if old:
                self.db.execute(f"INSERT INTO device(network_id, {OLD_DEVICE}) SELECT ?, {OLD_DEVICE} FROM old_device", (network,))
                self.db.execute(f"INSERT INTO session(network_id, {OLD_SESSION}) SELECT ?, {OLD_SESSION} FROM old_session", (network,))
                self.db.execute("DROP TABLE old_device")
                self.db.execute("DROP TABLE old_session")
            self.db.execute("UPDATE device SET guess_state='' WHERE guess_state='working'")
            # One cable per port, whatever the program does.
            self.db.execute("CREATE UNIQUE INDEX IF NOT EXISTS one_cable ON port(peer_id)")
            if unlabelled and not uncabled:
                self.db.execute("UPDATE port SET sure=CASE WHEN auto OR number='' THEN 0 WHEN name<>'' THEN 1 ELSE 2 END")
                self._number_ports()
            if uncabled:
                self.changing = True
                try:
                    self._ensure_ports()
                    if portless:
                        self._group_recorded()
                    self._number_ports()
                    self._lay_cables()
                    self._ensure_ports()
                finally:
                    self.changing = False
            if sideless:
                self.db.execute("UPDATE port SET ip='' WHERE ip LIKE 'fe80:%' OR ip LIKE '169.254.%'")
                for d in self.db.execute("SELECT id FROM device").fetchall():
                    self._note_addresses(d["id"])
            self._orient()

    def _identify(self):
        """Every record has an ID that is the same in all copies, the time of its last change by the owner, and leaves a note when deleted."""
        for table, owned in OWNED.items():
            self.db.execute(f"UPDATE {table} SET uid=lower(hex(randomblob(16))) WHERE uid IS NULL")
            other = " OR ".join(f"OLD.{c} IS NOT NEW.{c}" for c in owned)
            self.db.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_new AFTER INSERT ON {table} BEGIN
                UPDATE {table} SET uid=COALESCE(NEW.uid, lower(hex(randomblob(16)))), changed={NOW} WHERE id=NEW.id; END""")
            self.db.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_changed AFTER UPDATE OF {", ".join(owned)} ON {table} WHEN {other} BEGIN
                UPDATE {table} SET changed={NOW} WHERE id=NEW.id; END""")
            self.db.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_deleted AFTER DELETE ON {table} WHEN OLD.uid IS NOT NULL BEGIN
                INSERT INTO deleted VALUES('{table}', OLD.uid, {NOW}); END""")

    def back_up(self, keep=14):
        """One copy a day, next to the database."""
        folder = os.path.join(os.path.dirname(os.path.abspath(self.path)), "backups")
        name = os.path.join(folder, time.strftime("jackfield-%Y-%m-%d.db"))
        if os.path.exists(name):
            return None
        os.makedirs(folder, mode=0o700, exist_ok=True)
        new = name + ".new"
        source, copy = sqlite3.connect(self.path), sqlite3.connect(new)
        try:
            os.chmod(new, 0o600)
            source.backup(copy)
            copy.execute("PRAGMA journal_mode=DELETE").fetchall()       # a copy is a single file
        finally:
            source.close()
            copy.close()
        os.replace(new, name)
        for old in sorted(f for f in os.listdir(folder) if re.fullmatch(r"jackfield-\d{4}-\d\d-\d\d\.db", f))[:-keep]:
            os.remove(os.path.join(folder, old))
        return name

    @contextlib.contextmanager
    def change(self):
        """One transaction. Used inside another one, it becomes part of that."""
        with self.lock:
            if self.changing:
                yield
                return
            self.changing = True
            try:
                with self.db:
                    yield
                    self._ensure_ports()
                    self._orient()
            finally:
                self.changing = False

    def _lay_cables(self, network_id=None):
        """Gives each connection that was only noted between two devices a cable between two ports."""
        for d in self.db.execute("""SELECT id, parent_id, port, ports, facts FROM device
                                    WHERE network_id=COALESCE(?, network_id) ORDER BY id""", (network_id,)).fetchall():
            if count := int(d["ports"] or 0) or _port_count(json.loads(d["facts"] or "{}")):
                self._fill_ports(d["id"], count)
        for d in self.db.execute("SELECT id, parent_id, port FROM device WHERE network_id=COALESCE(?, network_id) AND parent_id>0 ORDER BY id",
                                 (network_id,)).fetchall():
            self.db.execute("UPDATE device SET port='' WHERE id=?", (d["id"],))
            try:
                self._set_parent(d["id"], d["parent_id"], self._checked_label(d["port"]))
            except ValueError:      # more devices than ports: the connection stays without one
                self.db.execute("UPDATE device SET ports='' WHERE id=?", (d["parent_id"],))
                self._set_parent(d["id"], d["parent_id"])

    def touch(self):
        self.version += 1
        self.changed.notify_all()

    def wait(self, version, timeout):
        with self.lock:
            self.changed.wait_for(lambda: self.version != version, timeout)
            return self.version

    # ------------------------------------------------------------ networks

    def _network_or_new(self):
        """The network that new plug-ins are saved in; there is always one."""
        row = self.db.execute("SELECT id FROM network WHERE id=?", (self.setting("network", 0),)).fetchone() or \
            self.db.execute("SELECT id FROM network ORDER BY id DESC LIMIT 1").fetchone()
        network = row[0] if row else self.db.execute(
            "INSERT INTO network(name, created) VALUES('My network', ?)", (time.time(),)).lastrowid
        self._record_in(network)
        return network

    def _record_in(self, network_id):
        self.db.execute("INSERT OR REPLACE INTO setting VALUES('network', ?)", (json.dumps(network_id),))

    def _own(self, key):
        """The name of a setting that each paired device has for itself."""
        who = getattr(self.seat, "id", None)
        return f"{key} of {who}" if who else key

    def _open(self, network_id):
        """Each device opens networks for itself. What the Mac opens also receives the plug-ins."""
        if getattr(self.seat, "id", None) in (None, "mac"):
            self._record_in(network_id)
        self.db.execute("INSERT OR REPLACE INTO setting VALUES(?, ?)", (self._own("network"), json.dumps(network_id)))

    @property
    def recording(self):
        """The network that new plug-ins are saved in."""
        return self.setting("network")

    @property
    def network(self):
        """The network that is open on the device that asks."""
        with self.lock:
            own = self.setting(self._own("network"))
            return own if own and self.db.execute("SELECT 1 FROM network WHERE id=?", (own,)).fetchone() else self.recording

    def record_in(self, network_id):
        with self.change():
            self._must_exist(network_id)
            if self.setting("network of mac") is None:
                self.set_setting("network of mac", self.recording)      # the Mac stays where it is
            self._record_in(network_id)
            self.touch()

    @property
    def lang(self):
        return self.setting(self._own("lang")) or self.setting("lang", "en")

    def speak(self, lang):
        with self.change():
            if getattr(self.seat, "id", None) == "mac":
                self.set_setting("lang", lang)
            self.set_setting(self._own("lang"), lang)

    def networks(self):
        with self.lock:
            rows = self.db.execute("""SELECT id, name, (SELECT COUNT(*) FROM device WHERE network_id=network.id AND type<>'uplink') AS devices
                                      FROM network ORDER BY name COLLATE NOCASE, id""").fetchall()
        return [dict(r) for r in rows]

    def _free_name(self, name, own=None):
        name = " ".join(str(name).split())[:80]
        if not name:
            raise ValueError("Give the network a name.")
        taken = {n["name"].casefold() for n in self.networks() if n["id"] != own}
        if name.casefold() in taken:
            raise ValueError(f"There is already a network called {name}.")
        return name

    def new_network(self, name):
        with self.change():
            new = self.db.execute("INSERT INTO network(name, created) VALUES(?,?)", (self._free_name(name), time.time())).lastrowid
            self._open(new)
            self.touch()
            return new

    def open_network(self, network_id):
        with self.change():
            self._must_exist(network_id)
            self._open(network_id)
            self.touch()

    def rename_network(self, network_id, name):
        with self.change():
            self._must_exist(network_id)
            self.db.execute("UPDATE network SET name=? WHERE id=?", (self._free_name(name, network_id), network_id))
            self.touch()

    def delete_network(self, network_id):
        with self.change():
            self._must_exist(network_id)
            self.db.execute("DELETE FROM port WHERE device_id IN (SELECT id FROM device WHERE network_id=?)", (network_id,))
            self.db.execute("DELETE FROM uplink_change WHERE group_id IN (SELECT id FROM device WHERE network_id=?)", (network_id,))
            for table in ("device", "session", "talk"):
                self.db.execute(f"DELETE FROM {table} WHERE network_id=?", (network_id,))
            self.db.execute("DELETE FROM network WHERE id=?", (network_id,))
            self._network_or_new()
            self.touch()

    def context(self, network_id):
        """What the owner wrote about the whole network, for the AI."""
        with self.lock:
            row = self.db.execute("SELECT context FROM network WHERE id=?", (network_id,)).fetchone()
        return row[0] or "" if row else ""

    def set_context(self, network_id, text):
        with self.change():
            self._must_exist(network_id)
            self.db.execute("UPDATE network SET context=? WHERE id=?", (str(text)[:20000].strip(), network_id))
            self.touch()

    def _must_exist(self, network_id):
        row = self.db.execute("SELECT name FROM network WHERE id=?", (network_id,)).fetchone()
        if not row:
            raise KeyError("no such network")
        return row[0]

    def export_network(self, network_id):
        with self.lock:
            return {"format": FILE_FORMAT, "version": 1, "name": self._must_exist(network_id),
                    "context": self.context(network_id), "saved": time.time(),
                    "devices": [{k: v for k, v in d.items() if k != "router"} for d in self.devices(network_id)],
                    "uplinks": [{"id": g["id"], "changes": g["changes"]} for g in self.uplinks(network_id)], "sessions": self.sessions(None, network_id)}

    def import_network(self, data, name=None):
        """Adds a saved network next to the others and opens it. All of it or nothing."""
        if not isinstance(data, dict) or data.get("format") not in (FILE_FORMAT, "rpa-network") or data.get("version") != 1:
            raise ValueError("This is not a saved network file.")
        number = lambda v: float(v) if isinstance(v, (int, float)) else None
        text = lambda v, size: v[:size] if isinstance(v, str) else ""
        with self.change():
            wanted = " ".join(str(name or data.get("name") or "Network").split())[:70]
            if name is None:  # a file may be opened twice
                taken, base, n = {x["name"].casefold() for x in self.networks()}, wanted, 2
                while wanted.casefold() in taken:
                    wanted, n = f"{base} ({n})", n + 1
            new, ids, parents, ports, cables = self.new_network(wanted), {}, [], {}, []
            self.set_context(new, text(data.get("context"), 20000))
            try:
                for d in data["devices"]:
                    facts, guess = d.get("facts") or {}, d.get("guess")
                    if not (_sound(facts, FACT_SHAPES) and (guess is None or _sound(guess, GUESS_SHAPES))):
                        raise ValueError
                    ids[d["id"]] = own = self.db.execute(
                        """INSERT INTO device(network_id, mac, name, type, room, notes, port, model, ports, main_ip, wan_ip, lan_ip, wan_dynamic, facts, guess, first_seen, last_seen)
                           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (new, text(d.get("mac"), 17) or None, *(text(d.get(k), EDITABLE.get(k, 60)) for k in ("name", "type", "room", "notes", "port", "model", "ports")),
                         *(self._checked_ip(d.get(k)) for k in ADDRESSES), "1" if d.get("wan_dynamic") else "",
                         json.dumps(facts), json.dumps(guess) if guess else None, number(d.get("first_seen")),
                         number(d.get("last_seen")))).lastrowid
                    parents.append((own, d.get("parent_id")))
                    for p in d.get("port_list") or []:
                        cables.append((p["id"], p.get("peer_id")))
                        ports[p["id"]] = self.db.execute(
                            "INSERT INTO port(device_id, mac, name, number, first_seen, last_seen, auto, ip, label, sure, side, color, report, own_ip) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (own, text(p.get("mac"), 17) or None, text(p.get("name"), 60), text(p.get("number"), 20),
                             number(p.get("first_seen")), number(p.get("last_seen")), int(bool(p.get("auto"))), self._checked_ip(p.get("seen_ip", p.get("ip"))),
                             text(p.get("label"), 20), p["sure"] if p.get("sure") in (1, 2) else 0,
                             p["side"] if p.get("side") in ("wan", "lan") else "", p["color"] if p.get("color") in COLORS else "", self._saved_report(p.get("report")), self._checked_ip(p.get("own_ip")))).lastrowid
                for own, parent in parents:
                    if parent in ids:
                        self.db.execute("UPDATE device SET parent_id=? WHERE id=?", (self._checked_parent(own, ids[parent]), own))
                for d in data["devices"]:
                    if d.get("uplink_id") in ids:
                        self.db.execute("UPDATE device SET uplink_id=?, active=? WHERE id=?", (ids[d["uplink_id"]], int(bool(d.get("active"))), ids[d["id"]]))
                    for p in d.get("port_list") or []:
                        given = {str(ids[int(k)]): self._checked_ip(v) for k, v in json.loads(p.get("uplink_ips") or "{}").items() if int(k) in ids}
                        self.db.execute("UPDATE port SET uplink_ips=? WHERE id=?", (json.dumps(given) if given else "", ports[p["id"]]))
                for g in data.get("uplinks") or []:
                    for c in reversed(g["changes"]):
                        self.db.execute("INSERT INTO uplink_change(group_id, device_id, name, time) VALUES(?,?,?,?)",
                                        (ids[g["id"]], ids.get(c.get("device_id")), text(c.get("name"), 120), number(c.get("time"))))
                for a, b in cables:
                    if b in ports and (b, a) in cables:
                        self.db.execute("UPDATE port SET peer_id=? WHERE id=?", (ports[b], ports[a]))
                self._ensure_ports()
                self._number_ports(new)
                self._lay_cables(new)
                for s in data["sessions"]:
                    f = s.get("findings")
                    hosts = [f.get("primary") or {}, *f.get("others", [])] if f else []
                    if not all(_sound(h, FACT_SHAPES) for h in hosts):
                        raise ValueError
                    self.db.execute("INSERT INTO session(id, network_id, started, ended, kind, speed, device_id, findings, port_id) VALUES(?,?,?,?,?,?,?,?,?)",
                                    (uuid.uuid4().hex, new, number(s["started"]), number(s.get("ended")) or number(s["started"]),
                                     text(s.get("kind"), 20), text(s.get("speed"), 40), ids.get(s.get("device_id")),
                                     json.dumps(f) if f else None, ports.get(s.get("port_id"))))
            except (KeyError, TypeError, AttributeError, ValueError, sqlite3.Error):
                raise ValueError("The file is damaged or was changed by hand.") from None
            return new

    def _saved_report(self, r):
        """What a router had reported is kept in a saved network, without the login."""
        if not isinstance(r, dict) or not isinstance(r.get("time"), (int, float)) or not self._checked_ip(r.get("ip")):
            return ""
        return json.dumps({"ip": self._checked_ip(r["ip"]), "time": r["time"], "how": str(r.get("how"))[:20]})

    def copy_network(self, network_id, name):
        with self.lock:
            return self.import_network(self.export_network(network_id), self._free_name(name))

    # ------------------------------------------------------------ questions to the AI about a whole network

    def talk(self, network_id):
        with self.lock:
            rows = self.db.execute("SELECT role, text, by, time FROM talk WHERE network_id=? ORDER BY id DESC LIMIT 40", (network_id,)).fetchall()
        return [dict(r) for r in reversed(rows)]

    def add_talk(self, network_id, role, text, by=""):
        with self.change():
            self._must_exist(network_id)
            self.db.execute("INSERT INTO talk(network_id, role, text, by, time) VALUES(?,?,?,?,?)", (network_id, role, text, by, time.time()))
            self.touch()

    def clear_talk(self, network_id):
        with self.change():
            self.db.execute("DELETE FROM talk WHERE network_id=?", (network_id,))
            self.touch()

    # ------------------------------------------------------------ settings

    def setting(self, key, default=None):
        with self.lock:
            row = self.db.execute("SELECT value FROM setting WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set_setting(self, key, value):
        with self.change():
            self.db.execute("INSERT OR REPLACE INTO setting VALUES(?,?)", (key, json.dumps(value)))
            self.touch()

    # ------------------------------------------------------------ events from the Pi

    def apply(self, event, epoch, host="pi"):
        """Stores one event together with its number, so none is lost or counted twice.
        Returns the id of the device the event is about, if any."""
        kind, sid, when = event["type"], event.get("session"), event.get("time", time.time())
        device_id = None
        with self.change():
            if kind == "link_up":
                self.db.execute("INSERT OR IGNORE INTO session(id, network_id, started, kind, speed) VALUES(?,?,?,?,?)",
                                (sid, self.recording, when, "waiting", event.get("speed")))
            elif kind == "link_down":
                self.db.execute("UPDATE session SET ended=? WHERE id=?", (when, sid))
                row = self.db.execute("SELECT device_id FROM session WHERE id=?", (sid,)).fetchone()
                device_id = row and row[0]
            elif kind == "findings":
                device_id = self._findings(event, sid, when)
            self.db.execute("INSERT OR REPLACE INTO setting VALUES(?,?)",
                            (f"cursor {host}", json.dumps({"seq": event["seq"], "epoch": epoch})))
            self.touch()
        return device_id

    def _findings(self, event, sid, when):
        # A plug-in belongs to the network that received them when it began.
        self.db.execute("INSERT OR IGNORE INTO session(id, network_id, started) VALUES(?,?,?)", (sid, self.recording, when))
        old = self.db.execute("SELECT * FROM session WHERE id=?", (sid,)).fetchone()
        findings = {k: v for k, v in event.items() if k not in ("seq", "type", "session", "time")}
        device_id, port_id, primary = None, None, findings.get("primary")
        if findings["kind"] == "main_lan":
            findings = {"kind": "main_lan", "primary": None, "others": []}
        elif findings.get("unmanaged") and len(one := {self._owner(old["network_id"], m) for m in findings["unmanaged"]}) == 1 \
                and None not in one:
            device_id = one.pop()       # what looked like several devices are ports of a known one
            findings["primary"] = next(h for h in findings["others"] if h["mac"] in findings["unmanaged"])
        elif findings.get("unmanaged"):
            device_id = self._unmanaged(old["network_id"], old["device_id"], findings, event.get("speed") or "", when)
        elif primary:
            device_id = self._see(old["network_id"], primary, when, findings)
            port_id = self._note_port(device_id, old, primary, findings, when)
        if old["port_id"] and port_id is None:
            self._drop_first_impression(old["port_id"], old)
        self.db.execute("UPDATE session SET kind=?, speed=?, device_id=?, findings=?, port_id=? WHERE id=?",
                        (findings["kind"], event.get("speed"), device_id, json.dumps(findings), port_id, sid))
        if device_id:
            self._note_addresses(device_id)
            if findings["kind"] == "network" and findings.get("swept"):
                self._seen_behind(device_id, findings, when)
        if old["device_id"] and old["device_id"] != device_id:
            self._replace_unmanaged(old["device_id"], device_id)
            self._drop_untouched(old["device_id"])
        if findings["kind"] == "main_lan" and old["findings"]:
            # Whatever was noted in the moments before the reporting LAN was recognised goes as well.
            before = json.loads(old["findings"])
            for host in [before.get("primary") or {}, *before.get("others", [])]:
                row = self.db.execute("SELECT id FROM device WHERE network_id=? AND mac=? AND first_seen>=?",
                                      (old["network_id"], host.get("mac"), old["started"])).fetchone()
                if row:
                    self._drop_untouched(row["id"])
        return device_id

    def _see(self, network, facts, when, findings=None):
        known = self._known_as(network, facts, findings)
        row = self.db.execute("SELECT id, mac, facts FROM device WHERE id=?", (known,)).fetchone()
        before, new = json.loads(row["facts"]) if row else {}, {k: v for k, v in facts.items() if v not in (None, {}, [])}
        merged = {**before, **new}
        if row and row["mac"] and row["mac"] != facts["mac"] and (not findings or findings["kind"] == "device"):
            merged = {**new, **before}      # only one of its other ports, such as WAN: that is not the address of the device
        if findings and findings.get("neighbor", {}).get("mac") == facts["mac"]:
            merged["neighbor"] = findings["neighbor"]
        if findings and findings.get("dhcp_server", {}).get("mac") == facts["mac"]:
            merged["dhcp_server"] = findings["dhcp_server"]
        if findings and findings["kind"] == "network":
            merged["network_behind"] = True
        if row:
            merged["mac"] = row["mac"] or facts["mac"]
            self.db.execute("UPDATE device SET facts=?, last_seen=?, first_seen=COALESCE(first_seen, ?) WHERE id=?", (json.dumps(merged), when, when, row["id"]))
            device = row["id"]
        else:
            device = self.db.execute("INSERT INTO device(network_id, mac, facts, first_seen, last_seen) VALUES(?,?,?,?,?)",
                               (network, facts["mac"], json.dumps(merged), when, when)).lastrowid
        if (count := _port_count(merged)) and len(self._ports(device)) < count and not self.device(device)["ports"]:
            self._fill_ports(device, count)
        return device

    def _unmanaged(self, network, current, findings, speed, when):
        """An entry for a switch or hub that never shows itself, with the devices seen through it attached."""
        members = [self._see(network, h, when) for h in findings["others"] if h["mac"] in findings["unmanaged"]][:64]
        marks = ",".join("?" * len(members))
        # It has no address of its own. It is taken for a known one when it carries a device of that one.
        row = self.db.execute(f"""SELECT s.id FROM device s LEFT JOIN device d ON d.parent_id=s.id
            WHERE s.network_id=? AND s.mac IS NULL AND s.facts LIKE '%"unmanaged"%' AND (s.id=? OR d.id IN ({marks}))
            ORDER BY s.id=? DESC LIMIT 1""", (network, current, *members, current)).fetchone()
        facts = json.dumps({"unmanaged": True, "half_duplex": "half" in speed, "link": speed})
        if row:
            switch = row["id"]
            self.db.execute("UPDATE device SET facts=?, last_seen=? WHERE id=?", (facts, when, switch))
        else:
            switch = self.db.execute("INSERT INTO device(network_id, facts, first_seen, last_seen) VALUES(?,?,?,?)",
                                     (network, facts, when, when)).lastrowid
        for member in members:
            if self.db.execute("SELECT 1 FROM device WHERE id=? AND parent_id IS NULL", (member,)).fetchone():
                with contextlib.suppress(ValueError):       # the switch may itself hang below this device
                    self._set_parent(member, switch)
        return switch

    def _replace_unmanaged(self, old, new):
        """A switch or router introduced itself after all: it takes the place of the assumed one."""
        d = self.device(old)
        if d and d["facts"].get("unmanaged") and not any(d[k] for k in EDITABLE):
            below = [r[0] for r in self.db.execute("SELECT id FROM device WHERE parent_id=?", (old,)).fetchall()]
            self._cut_all(old)
            if new and d["parent_id"] and not self.device(new)["parent_id"]:
                with contextlib.suppress(ValueError):
                    self._set_parent(new, d["parent_id"])
            for child in below:
                if new and child != new and not self.device(child)["parent_id"]:
                    with contextlib.suppress(ValueError):
                        self._set_parent(child, new)

    def _drop_untouched(self, device_id):
        """A device that was only a first impression, corrected by later frames of the same plug-in."""
        used = self.db.execute("SELECT 1 FROM session WHERE device_id=? LIMIT 1", (device_id,)).fetchone()
        child = self.db.execute("SELECT 1 FROM device WHERE parent_id=? LIMIT 1", (device_id,)).fetchone()
        d = self.db.execute("SELECT * FROM device WHERE id=?", (device_id,)).fetchone()
        child = child or self.db.execute("SELECT 1 FROM port WHERE device_id=? AND (peer_id OR label<>'' OR (first_seen IS NULL AND NOT auto))", (device_id,)).fetchone()
        if d and not used and not child and not any(d[k] for k in (*EDITABLE, "parent_id", "uplink_id")):
            self.db.execute("DELETE FROM port WHERE device_id=?", (device_id,))
            self.db.execute("DELETE FROM device WHERE id=?", (device_id,))

    # ------------------------------------------------------------ devices

    def devices(self, network_id=None):
        with self.lock:
            rows = self.db.execute("SELECT * FROM device WHERE network_id=? ORDER BY last_seen DESC",
                                   (network_id or self.network,)).fetchall()
            return [self._device(r) for r in rows]

    def device(self, device_id):
        with self.lock:
            row = self.db.execute("SELECT * FROM device WHERE id=?", (device_id,)).fetchone()
            return self._device(row) if row else None

    def _device(self, row, whole=True):
        d = dict(row)
        d["port_list"] = self._ports(d["id"])
        d["facts"] = json.loads(d["facts"] or "{}")
        d["guess"] = json.loads(d["guess"]) if d["guess"] else None
        d["router"] = {k: v for k, v in json.loads(d["router"] or "{}").items() if k != "account"} or None
        if not whole:
            return d
        for p in d["port_list"]:
            p["side"], p["seen_ip"] = port_side(p), p["ip"]
            self._merge_report(p)
            self._behind_uplink(p)
        settle_addresses(d)
        return d

    def edit(self, device_id, changes):
        with self.change():
            if not self.device(device_id):
                raise KeyError("no such device")
            for key, value in changes.items():
                if key in EDITABLE:
                    value = str(value)[:EDITABLE[key]].strip()
                    if key == "ports" and value and not (value.isdigit() and 1 <= int(value) <= 256):
                        raise ValueError("The number of ports must be between 1 and 256.")
                    if key in ADDRESSES:
                        value = self._checked_ip(value)
                    if key == "type" and UPLINK in (value, self.device(device_id)["type"]):
                        raise ValueError("This type is for the uplink group only.")
                elif key == "mac":
                    value, before = self._checked_mac(device_id, value), self.device(device_id)["mac"]
                    if before and before != value:
                        self.db.execute("UPDATE port SET mac=?, report='' WHERE device_id=? AND mac=?", (value, device_id, before))
                elif key == "parent_id":
                    self._set_parent(device_id, value)
                    continue
                else:
                    raise ValueError(f"cannot change {key}")
                self.db.execute(f"UPDATE device SET {key}=? WHERE id=?", (value, device_id))
                if key == "mac" and value:
                    self._spread_all(self.device(device_id)["network_id"])
                if key == "ports" and value:
                    self._ensure_ports()
                    self._fill_ports(device_id, int(value))
            self.touch()

    def _checked_mac(self, device_id, value):
        """A MAC typed in by hand lets the Pi recognise the device when it is plugged in later."""
        d, mac = self.device(device_id), self._clean_mac(value)
        if d["mac"] and d["first_seen"] and mac != d["mac"]:
            raise ValueError("The analyzer recorded this MAC address, so it cannot be changed.")
        if mac and self._owner(d["network_id"], mac) not in (None, device_id):
            raise ValueError("Another device in this network has this MAC address.")
        return mac

    @staticmethod
    def _clean_mac(value):
        if not str(value or "").strip():
            return None
        digits = re.sub(r"[^0-9a-f]", "", str(value).lower())
        mac = ":".join(digits[i:i + 2] for i in range(0, len(digits), 2))
        if not MAC.fullmatch(mac):
            raise ValueError("A MAC address has 12 hexadecimal digits, such as 50:c7:bf:12:34:56.")
        return mac

    def _checked_parent(self, device_id, parent):
        if parent in (None, "", 0):
            return None
        parent, seen, at = int(parent), {device_id}, int(parent)
        while at:
            if at in seen:
                raise ValueError("That would connect the device to itself.")
            seen.add(at)
            row = self.db.execute("""SELECT parent_id FROM device WHERE id=? AND
                network_id=(SELECT network_id FROM device WHERE id=?)""", (at, device_id)).fetchone()
            if not row:
                raise ValueError("The device it should connect to does not exist.")
            at = row[0]
        return parent

    def add_manual(self, fields):
        with self.change():
            new = self.db.execute("INSERT INTO device(network_id) VALUES(?)", (self.network,)).lastrowid
            self.edit(new, fields)
            return new

    def add_many(self, rows, parent=None):
        """Several devices at once, all or none. Those whose MAC address is in the network already are left out."""
        if not isinstance(rows, list) or not 1 <= len(rows) <= 500 or not all(isinstance(r, dict) for r in rows):
            raise ValueError("Choose between 1 and 500 devices.")
        new, known = [], 0
        with self.change():
            for row in rows:
                mac = self._clean_mac(row.get("mac") or "")
                if mac and self._owner(self.network, mac) is not None:
                    known += 1
                    continue
                fields = {k: v for k, v in row.items() if k in ("name", "type", "room", "mac", "model", "main_ip") and str(v or "").strip()}
                if not fields:
                    continue
                new.append(self.add_manual({**fields, **({"parent_id": parent} if parent else {})}))
        return {"ids": new, "known": known}

    def these(self, ids):
        """Checks a choice of devices. They have to be in the open network."""
        here = {d["id"] for d in self.devices() if d["type"] != UPLINK}
        if not isinstance(ids, list) or not ids or not here.issuperset(ids):
            raise ValueError("One of these devices does not exist anymore.")
        return list(dict.fromkeys(ids))

    def edit_many(self, ids, changes):
        if not isinstance(changes, dict) or not changes or not changes.keys() <= {"room", "type", "parent_id"}:
            raise ValueError("Only the room, the type and the connection can be changed for several devices.")
        with self.change():
            for device in self.these(ids):
                if device != changes.get("parent_id"):      # the switch itself may be among them
                    self.edit(device, changes)

    def delete_many(self, ids):
        with self.change():
            for device in self.these(ids):
                self.delete(device)

    def adopt_host(self, session_id, mac):
        """Put a device that was seen behind a switch or router on the map."""
        with self.change():
            row = self.db.execute("SELECT * FROM session WHERE id=?", (session_id,)).fetchone()
            hosts = json.loads(row["findings"] or "{}").get("others", []) if row else []
            host = next((h for h in hosts if h["mac"] == mac), None)
            if not host:
                raise KeyError("not seen in that session")
            new = self._see(row["network_id"], host, row["ended"] or time.time())
            if row["device_id"] and not self.device(new)["parent_id"]:
                try:
                    self.edit(new, {"parent_id": row["device_id"]})
                except ValueError:
                    pass
            self.touch()
            return new

    def delete(self, device_id):
        with self.change():
            if (d := self.device(device_id)) and d["type"] == UPLINK:
                return self.delete_uplink(device_id)
            if d and d["uplink_id"]:
                self._leave(device_id, d["uplink_id"])
            self._cut_all(device_id)
            self.db.execute("UPDATE device SET parent_id=NULL WHERE parent_id=?", (device_id,))
            self.db.execute("DELETE FROM port WHERE device_id=?", (device_id,))
            self.db.execute("UPDATE session SET device_id=NULL, port_id=NULL WHERE device_id=?", (device_id,))
            self.db.execute("DELETE FROM device WHERE id=?", (device_id,))
            self.touch()

    def set_guess(self, device_id, state, guess=None):
        with self.change():
            if guess:
                self.db.execute("UPDATE device SET guess=? WHERE id=?", (json.dumps(guess), device_id))
            self.db.execute("UPDATE device SET guess_state=? WHERE id=?", (state, device_id))
            self.touch()

    @staticmethod
    def _session(row):
        return {**dict(row), "findings": json.loads(row["findings"]) if row["findings"] else None}

    def sessions(self, limit=200, network_id=None):
        with self.lock:
            rows = self.db.execute("SELECT * FROM session WHERE network_id=? ORDER BY started DESC LIMIT ?",
                                   (network_id or self.network, limit or -1)).fetchall()
        return [self._session(r) for r in rows]

    def live(self, session_id):
        """The current plug-in, also when it belongs to a network that is not open."""
        with self.lock:
            row = self.db.execute("SELECT * FROM session WHERE id=?", (session_id,)).fetchone()
            if not row:
                return None
            return {"session": self._session(row), "device": self.device(row["device_id"]),
                    "network": self._must_exist(row["network_id"])}

    def move_session(self, session_id):
        """Bring the connected device into the open network. The network it was first saved in keeps its copy."""
        with self.change():
            row = self.db.execute("SELECT * FROM session WHERE id=?", (session_id,)).fetchone()
            if not row:
                raise KeyError("no such connection")
            findings, device, port = json.loads(row["findings"] or "{}"), None, None
            if findings.get("unmanaged"):
                device = self._unmanaged(self.network, None, findings, row["speed"] or "", time.time())
            elif findings.get("primary"):
                device = self._see(self.network, findings["primary"], time.time(), findings)
                port = self._note_port(device, {**dict(row), "port_id": None}, findings["primary"], findings, time.time())
            self.db.execute("UPDATE session SET network_id=?, device_id=?, port_id=? WHERE id=?", (self.network, device, port, session_id))
            self.touch()
            return device


FACT_SHAPES = {"mac": str, "vendor": str, "hostname": str, "ip": str, "ips": dict, "services": list, "open_ports": dict,
               "banners": dict, "web": dict, "neighbor": dict, "dhcp_server": dict, "upnp": dict, "switch": dict, "mdns_details": dict}
GUESS_SHAPES = {"name": str, "type": str, "confidence": str, "reasoning": str, "question": str, "manufacturer": str,
                "model": str, "by": str}


def _port_count(facts):
    """How many ports the device says it has."""
    n = (facts.get("switch") or {}).get("ports") or (facts.get("neighbor") or {}).get("ports")
    return n if isinstance(n, int) and 1 <= n <= 64 else 0


def _sound(data, shapes):
    return isinstance(data, dict) and all(data.get(k) is None or isinstance(data[k], t) for k, t in shapes.items())
