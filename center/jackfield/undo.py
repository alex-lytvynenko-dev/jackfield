"""Takes back what was deleted: at once with Undo, or later from a daily copy of the database."""
import os
import re
import shutil
import sqlite3
import tempfile
import time
import uuid
from pathlib import Path

KEYS = {"network": "id", "device": "id", "port": "id", "session": "id", "talk": "id", "uplink_change": "rowid", "setting": "key"}
TIME = 3600         # seconds for which a deletion can be undone
COPY = re.compile(r"jackfield-(\d{4}-\d\d-\d\d)\.db")


class Undo:
    """Part of the Store."""

    def _rows(self):
        where = {"setting": " WHERE key='network' OR key LIKE 'network of %'"}
        return {t: {r[0]: dict(r) for r in self.db.execute(f"SELECT {key} AS _key, * FROM {t}{where.get(t, '')}")} for t, key in KEYS.items()}

    def undoable(self, delete, accounts=(), what=""):
        """Deletes, and gives a word to undo it with. The accounts are the router passwords to forget when it is too late for that."""
        with self.lock:
            before = self._rows()
            delete()
            after = self._rows()
            gone = {t: [r for k, r in rows.items() if k not in after[t]] for t, rows in before.items()}
            other = {t: [(r, after[t][k]) for k, r in rows.items() if k in after[t] and after[t][k] != r] for t, rows in before.items()}
            # Deleting the last network makes an empty one, and taking a router out of its group notes the change.
            new = {t: [k for k in after[t] if k not in before[t]] for t in ("network", "uplink_change")}
            word = uuid.uuid4().hex
            self.bin[word] = {"until": time.time() + TIME, "gone": gone, "other": other, "new": new, "accounts": list(accounts), "what": what, "time": time.time()}
            if accounts:        # also if the program ends before
                self.set_setting("forget", [*self.setting("forget", []), *accounts])
            return word

    def called(self, ids):
        """The names of devices, for the list of what was deleted."""
        found = [d for i in ids if (d := self.device(i))]
        return ", ".join(d["name"] or (d["guess"] or {}).get("name") or d["facts"].get("hostname") or d["facts"].get("vendor") or d["mac"] or "?" for d in found)

    def deleted(self):
        """What can still be taken back in the open network, and deleted networks, the newest first."""
        with self.lock:
            return [{"undo": word, "what": kept["what"], "time": kept["time"]} for word, kept in reversed(self.bin.items())
                    if kept["what"] and kept["until"] > time.time()]

    def undo(self, word):
        with self.lock:
            kept = self.bin.get(word)
            if not kept or kept["until"] < time.time():
                raise ValueError("It is too late to undo this. Setup can bring a network back from a daily copy.")
            try:
                with self.change():
                    self._put_back(kept)
                    self.touch()
            except sqlite3.IntegrityError:
                raise ValueError("This cannot be undone, because the device was identified again in the meantime.") from None
            del self.bin[word]
            if kept["accounts"]:
                self.set_setting("forget", [a for a in self.setting("forget", []) if a not in kept["accounts"]])

    def _put_back(self, kept):
        exists = lambda table, key: self.db.execute(f"SELECT 1 FROM {table} WHERE id=?", (key,)).fetchone()
        cables = []
        for table, rows in kept["gone"].items():
            for row in rows:
                row = {k: v for k, v in row.items() if k != "_key"}
                if table == "device" and not exists("network", row["network_id"]):
                    raise ValueError("The network of this device does not exist anymore.")
                if table == "port" and row["peer_id"]:
                    cables.append((row["peer_id"], row["id"]))
                    row["peer_id"] = None
                self.db.execute(f"INSERT INTO {table}({', '.join(row)}) VALUES({', '.join('?' * len(row))})", tuple(row.values()))
                if row.get("uid"):
                    self.db.execute("DELETE FROM deleted WHERE uid=?", (row["uid"],))
        # What the deletion changed elsewhere goes back, unless it was changed again since.
        for table, pairs in kept["other"].items():
            key = KEYS[table]
            for old, new in pairs:
                now = self.db.execute(f"SELECT * FROM {table} WHERE {key}=?", (old["_key"],)).fetchone()
                for column in old if now else ():
                    if column in ("_key", "changed") or old[column] == new[column] or now[column] != new[column]:
                        continue
                    if table == "port" and column == "peer_id":
                        self.db.execute("UPDATE port SET peer_id=NULL WHERE id=?", (old["id"],))
                        if old["peer_id"]:
                            cables.append((old["peer_id"], old["id"]))
                    else:
                        self.db.execute(f"UPDATE {table} SET {column}=? WHERE {key}=?", (old[column], old["_key"]))
        for peer, port in cables:
            self.db.execute("UPDATE OR IGNORE port SET peer_id=? WHERE id=?", (peer, port))
        self.db.execute("UPDATE port SET peer_id=NULL WHERE peer_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM port AS q WHERE q.id=port.peer_id AND q.peer_id=port.id)")
        for column in ("parent_id", "uplink_id"):       # may have been deleted since as well
            self.db.execute(f"UPDATE device SET {column}=NULL WHERE {column} IS NOT NULL AND {column} NOT IN (SELECT id FROM device)")
        for change in kept["new"]["uplink_change"]:
            self.db.execute("DELETE FROM uplink_change WHERE rowid=?", (change,))
        for network in kept["new"]["network"]:
            if not self.db.execute("SELECT 1 FROM device WHERE network_id=? UNION SELECT 1 FROM session WHERE network_id=?", (network, network)).fetchone():
                uid = self.db.execute("SELECT uid FROM network WHERE id=?", (network,)).fetchone()
                self.db.execute("DELETE FROM network WHERE id=?", (network,))
                self.db.execute("DELETE FROM deleted WHERE uid=?", tuple(uid or (None,)))

    def too_late(self, everything=False):
        """The accounts whose passwords can go now. At the start of the program nothing can be undone anymore."""
        with self.lock:
            for word in [w for w, kept in self.bin.items() if kept["until"] < time.time()]:
                del self.bin[word]
            waiting = {a for kept in self.bin.values() for a in kept["accounts"]}
            accounts = [a for a in self.setting("forget", []) if everything or a not in waiting]
            if accounts:
                self.set_setting("forget", [a for a in self.setting("forget", []) if a not in accounts])
            return accounts

    # ------------------------------------------------------------ daily copies

    def _copies(self):
        folder = os.path.join(os.path.dirname(os.path.abspath(self.path)), "backups")
        names = sorted(os.listdir(folder), reverse=True) if os.path.isdir(folder) else []
        return {m[1]: os.path.join(folder, name) for name in names if (m := COPY.fullmatch(name))}

    def copies(self):
        """The networks in each daily copy, the newest first."""
        found = []
        for day, file in self._copies().items():
            try:
                db = sqlite3.connect(Path(file).as_uri() + "?mode=ro", uri=True)
                try:
                    rows = db.execute("""SELECT id, name, (SELECT COUNT(*) FROM device WHERE network_id=network.id AND type<>'uplink')
                                         FROM network ORDER BY name COLLATE NOCASE, id""").fetchall()
                finally:
                    db.close()
            except sqlite3.Error:
                continue        # a damaged copy does not hide the others
            found.append({"day": day, "networks": [{"id": i, "name": n, "devices": c} for i, n, c in rows]})
        return found

    def bring_back(self, day, network_id):
        """Adds a network as it was on that day next to the others. Nothing is replaced."""
        file = self._copies().get(day)
        if not file:
            raise ValueError("There is no copy of that day.")
        with tempfile.TemporaryDirectory() as folder:
            name = os.path.join(folder, "copy.db")
            shutil.copyfile(file, name)
            old = type(self)(name)
            try:
                data = old.export_network(network_id)
            finally:
                old.db.close()
        data["name"] = f"{data['name'][:58]} {day}"
        return self.import_network(data)
