"""Undo after a deletion, and networks from the daily copies."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[1] / "center"))
from jackfield import demo, link             # noqa: E402
from jackfield.__main__ import App           # noqa: E402

TABLES = {"network": "id", "device": "id", "port": "id", "session": "id", "talk": "id", "uplink_change": "rowid", "setting": "key", "deleted": "rowid"}


class Undo(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.app = App(self.dir.name)
        self.s = self.app.store
        self.addCleanup(self.s.db.close)
        demo.fill(self.s)
        self.s.seat.id = "mac"

    def all(self):
        rows = {t: [dict(r) for r in self.s.db.execute(f"SELECT * FROM {t} ORDER BY {key}")] for t, key in TABLES.items()}
        for row in [r for t in rows.values() for r in t]:
            row.pop("changed", None)
        return rows

    def named(self, name):
        return next(d["id"] for d in [*self.s.devices(), *self.s.uplinks()] if name in (d["name"], (d["guess"] or {}).get("name")))

    def test_every_device_comes_back_as_it_was(self):
        for d in self.s.devices():
            before = self.all()
            word = self.app.post(f"/api/device/{d['id']}/delete", {})["undo"]
            self.assertIsNone(self.s.device(d["id"]))
            self.app.post("/api/undo", {"undo": word})
            self.assertEqual(self.all(), before, d["name"])

    def test_network_comes_back_also_the_last_one(self):
        self.s.add_talk(self.s.network, "user", "Is this fine?")
        before = self.all()
        word = self.app.post(f"/api/network/{self.s.network}/delete", {})["undo"]
        self.assertEqual([n["devices"] for n in self.s.networks()], [0])
        self.app.post("/api/undo", {"undo": word})
        self.assertEqual(self.all(), before)

    def test_later_changes_stay(self):
        switch, desk, nas = self.named("Office switch"), self.named("Desktop"), self.named("Storage")
        port = self.s.device(desk)["port_list"][0]["id"]
        word = self.app.post(f"/api/device/{switch}/delete", {})["undo"]
        self.s.edit(nas, {"room": "Cellar"})
        router = self.named("Main router")
        new = self.s.add_port(router, {})
        self.s.connect(port, router, new)
        self.app.post("/api/undo", {"undo": word})
        self.assertEqual(self.s.device(nas)["room"], "Cellar")
        self.assertEqual(self.s.device(desk)["port_list"][0]["peer_id"], new)
        peers = {r["id"]: r["peer_id"] for r in self.s.db.execute("SELECT id, peer_id FROM port")}
        self.assertTrue(all(peers[b] == a for a, b in peers.items() if b))
        self.assertEqual(sum(1 for p in self.s.device(switch)["port_list"] if p["peer_id"]), 3)

    def test_once_and_not_forever(self):
        word = self.app.post(f"/api/device/{self.named('TV')}/delete", {})["undo"]
        with mock.patch("jackfield.undo.time.time", return_value=9e12), self.assertRaises(ValueError):
            self.app.post("/api/undo", {"undo": word})
        self.app.post("/api/undo", {"undo": word})
        with self.assertRaises(ValueError):
            self.app.post("/api/undo", {"undo": word})

    def test_device_identified_again(self):
        mac = self.s.device(self.named("Storage"))["mac"]
        word = self.app.post(f"/api/device/{self.named('Storage')}/delete", {})["undo"]
        self.s.add_manual({"name": "Again", "mac": mac})
        before = self.all()
        with self.assertRaisesRegex(ValueError, "identified again"):
            self.app.post("/api/undo", {"undo": word})
        self.assertEqual(self.all(), before)

    def test_password_goes_only_when_it_is_too_late(self):
        router, gone = self.named("Main router"), []
        self.s.db.execute("UPDATE device SET router=? WHERE id=?", (json.dumps({"account": "x"}), router))
        self.s.db.commit()
        word = self.app.post(f"/api/device/{router}/delete", {})["undo"]
        self.assertEqual(self.s.too_late(), [])
        self.app.post("/api/undo", {"undo": word})
        self.assertEqual(self.s.too_late(everything=True), [])
        self.app.post(f"/api/device/{router}/delete", {})
        with mock.patch("jackfield.__main__.forget_password", gone.append):
            App(self.dir.name).store.db.close()       # the program was started again
        self.assertEqual(gone, ["x"])

    def test_daily_copy(self):
        self.assertEqual(self.s.copies(), [])
        file = self.s.back_up()
        old, day = self.s.network, os.path.basename(file)[10:20]
        self.app.post(f"/api/network/{old}/delete", {})
        listed = self.s.copies()
        self.assertEqual(listed, [{"day": day, "networks": [{"id": old, "name": "Home", "devices": 12}]}])
        new = self.app.post("/api/copies", {"day": day, "network": old})["id"]
        self.assertEqual(self.s.network, new)
        self.assertEqual(len(self.s.uplinks()), 1)
        self.assertIn(f"Home {day}", [n["name"] for n in self.s.networks()])
        for wrong in ("../x", "2001-01-01"):
            with self.assertRaises(ValueError):
                self.app.post("/api/copies", {"day": wrong, "network": old})
        self.assertEqual(self.s.copies(), listed)


class FirstStart(unittest.TestCase):
    def test_choice_is_kept_and_nothing_is_called_offline(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(link, "PORT_HELPER", folder + "/none"), mock.patch.object(link.system, "DIRECT", True):
            app = App(folder)
            self.assertEqual([app.state()["link"][k] for k in ("set_up", "chosen", "here")], [False, False, False])
            app.post("/api/probe", {"probe": "mac"})
            self.assertEqual([app.state()["link"][k] for k in ("set_up", "chosen", "here")], [False, True, True])
            app.post("/api/probe", {"probe": "pi"})
            app.store.set_setting("pi_host", "me@10.0.0.5")
            self.assertTrue(app.link.set_up())
            app.store.db.close()


if __name__ == "__main__":
    unittest.main()
