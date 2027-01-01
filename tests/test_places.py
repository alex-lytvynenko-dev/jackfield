"""Where the data is kept and how it gets there, several devices at once, and the question about the AI."""
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[1] / "center"))
from jackfield import demo      # noqa: E402
from jackfield.__main__ import App      # noqa: E402
from jackfield.move import move     # noqa: E402
from jackfield.store import Store       # noqa: E402


def files(folder):
    return {str(f.relative_to(folder)): (f.read_bytes(), f.stat().st_mtime_ns) for f in Path(folder).rglob("*") if f.is_file()}


class Move(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.old, self.new = self.dir.name + "/program/data", self.dir.name + "/Application Support/Jackfield"
        os.makedirs(self.old + "/this-mac")
        Path(self.old, "this-mac", "log").write_text("x")
        s = Store(self.old + "/jackfield.db")
        demo.fill(s)
        s.back_up()
        s.db.execute("PRAGMA wal_autocheckpoint=0")
        s.add_manual({"name": "Only in the -wal file"})
        # As after a crash: the last change is not in the database itself.
        kept = {n: Path(self.old, n).read_bytes() for n in ("jackfield.db", "jackfield.db-wal")}
        s.db.close()
        for name, content in kept.items():
            Path(self.old, name).write_bytes(content)

    def names(self):
        s = Store(self.new + "/jackfield.db")
        try:
            return [d["name"] for d in s.devices()], s.copies()
        finally:
            s.db.close()

    def test_everything_is_copied_and_the_old_folder_stays(self):
        before = files(self.old)
        self.assertTrue(move(self.old, self.new))
        self.assertEqual(files(self.old), before)
        names, copies = self.names()
        self.assertIn("Only in the -wal file", names)
        self.assertEqual(len(copies), 1)
        self.assertTrue(os.path.exists(self.new + "/this-mac/log"))
        self.assertFalse(os.path.exists(self.new + "/moving"))
        if os.name == "posix":
            self.assertEqual(os.stat(self.new).st_mode & 0o777, 0o700)

    def test_data_in_the_new_folder_is_never_replaced(self):
        move(self.old, self.new)
        s = Store(self.new + "/jackfield.db")
        s.add_manual({"name": "Newer"})
        s.db.close()
        self.assertFalse(move(self.old, self.new))
        self.assertIn("Newer", self.names()[0])

    def test_nothing_to_move(self):
        self.assertFalse(move(self.dir.name + "/none", self.new))
        self.assertFalse(os.path.exists(self.new))

    def test_a_damaged_or_interrupted_copy_is_tried_again(self):
        good = Path(self.old, "jackfield.db").read_bytes()
        Path(self.old, "jackfield.db").write_bytes(b"no database" * 1000)
        with self.assertRaises(sqlite3.Error):
            move(self.old, self.new)
        self.assertFalse(os.path.exists(self.new + "/jackfield.db"))
        Path(self.old, "jackfield.db").write_bytes(good)
        os.makedirs(self.new + "/this-mac", exist_ok=True)
        self.assertTrue(move(self.old, self.new))
        self.assertIn("Main router", self.names()[0])


class Several(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.app = App(self.dir.name)
        self.s = self.app.store
        self.addCleanup(self.s.db.close)

    def test_add(self):
        switch = self.s.add_manual({"name": "Switch", "type": "switch", "ports": 3, "mac": "00:11:22:33:44:55"})
        done = self.app.post("/api/devices", {"parent_id": switch, "devices": [
            {"name": "TV", "type": "tv", "room": "Hall", "main_ip": "10.0.0.5", "mac": "AA-BB-CC-00-00-01"}, {"name": "", "room": ""},
            {"name": "Known", "mac": "00:11:22:33:44:55"}, {"name": "Twice", "mac": "aa:bb:cc:00:00:01"}, {"name": "Radio"}, {"name": "Lamp"}]})
        self.assertEqual((len(done["ids"]), done["known"]), (3, 2))
        tv = self.s.device(done["ids"][0])
        self.assertEqual([tv[k] for k in ("name", "type", "room", "main_ip", "mac", "parent_id")], ["TV", "tv", "Hall", "10.0.0.5", "aa:bb:cc:00:00:01", switch])
        self.assertEqual(len({p["peer_id"] for p in self.s.device(switch)["port_list"]}), 3)
        with self.assertRaisesRegex(ValueError, "in use"):
            self.app.post("/api/devices", {"parent_id": switch, "devices": [{"name": "One more"}]})
        self.assertEqual(len(self.s.devices()), 4)

    def test_all_or_none(self):
        for bad in ([{"name": "One"}, {"name": "Two", "main_ip": "nonsense"}], [], None, [1]):
            with self.assertRaises(ValueError):
                self.app.post("/api/devices", {"devices": bad})
        self.assertEqual(self.s.devices(), [])

    def test_edit_and_delete_can_be_undone(self):
        ids = self.app.post("/api/devices", {"devices": [{"name": "A", "room": "Hall"}, {"name": "B"}]})["ids"]
        rooms = lambda: sorted((d["name"], d["room"], d["type"]) for d in self.s.devices())
        before = rooms()
        word = self.app.post("/api/devices/edit", {"ids": ids, "changes": {"room": "Attic", "type": "tv"}})["undo"]
        self.assertEqual(rooms(), [("A", "Attic", "tv"), ("B", "Attic", "tv")])
        self.app.post("/api/undo", {"undo": word})
        self.assertEqual(rooms(), before)
        word = self.app.post("/api/devices/delete", {"ids": ids})["undo"]
        self.assertEqual(rooms(), [])
        self.app.post("/api/undo", {"undo": word})
        self.assertEqual(rooms(), before)
        for body in ({"ids": ids, "changes": {"mac": "x"}}, {"ids": [999], "changes": {"room": "x"}}, {"ids": [], "changes": {"room": "x"}}):
            with self.assertRaises(ValueError):
                self.app.post("/api/devices/edit", body)
        self.assertEqual(rooms(), before)


class Guessing(unittest.TestCase):
    def test_nothing_is_sent_before_the_answer(self):
        with tempfile.TemporaryDirectory() as folder:
            app = App(folder)
            with mock.patch.object(app.guesser, "ask") as ask:
                device = app.store.add_manual({"name": "", "mac": "aa:bb:cc:00:00:01"})
                app.guesser.settle(device, 0)
                self.assertEqual((app.state()["asked"], app.guesser.timers), (False, {}))
                app.post("/api/guessing", {"auto": False})
                self.assertEqual((app.state()["asked"], app.guesser.config()["auto"]), (True, False))
                app.post("/api/guessing", {"auto": True})
                app.guesser.settle(device, 0)
                app.guesser.timers[device].join()
                ask.assert_called_once_with(device)
            app.store.db.close()


if __name__ == "__main__":
    unittest.main()
