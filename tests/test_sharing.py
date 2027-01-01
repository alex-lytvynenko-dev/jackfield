"""Phones and other computers that use the control center of the Mac."""
import http.client
import json
import os
import shlex
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[1] / "center"))
from jackfield import sharing                                           # noqa: E402
from jackfield.__main__ import App, Handler, Server, remote_server     # noqa: E402

NAME = "mac.example.ts.net"
HOST = f"{NAME}:8790"


class Sharing(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.file = Path(self.dir.name, "tailscale.json")
        self.tailscale(name=NAME)
        patch = mock.patch.dict(os.environ, JACKFIELD_TAILSCALE=shlex.join([sys.executable, str(Path(__file__).with_name("fake_tailscale.py"))]), FAKE_TAILSCALE=str(self.file))
        patch.start()
        self.addCleanup(patch.stop)
        self.app = App(self.dir.name + "/data", share_port=0)           # any free port
        self.s, self.sharing = self.app.store, self.app.sharing
        Handler.app = self.app
        self.mac = Server(("127.0.0.1", 0), Handler)
        Handler.port = self.mac.server_address[1]
        threading.Thread(target=self.mac.serve_forever, args=(0.02,), daemon=True).start()

    def tearDown(self):
        if self.sharing.server:
            self.sharing.server.shutdown()
            self.sharing.server.server_close()
        self.mac.shutdown()
        self.mac.server_close()
        Handler.app = None
        self.s.db.close()
        self.dir.cleanup()

    def tailscale(self, **state):
        self.file.write_text(json.dumps(state))

    def ask(self, path, body=None, cookie=None, port=None, **headers):
        """A request as it comes from the Mac's own browser, or from a paired device through Tailscale."""
        away = port is None and cookie is not None
        c = http.client.HTTPConnection("127.0.0.1", port or (self.sharing.server.server_address[1] if away else Handler.port), timeout=10)
        headers = {"Host": HOST if away else f"localhost:{Handler.port}", **({"Cookie": f"jackfield={cookie}"} if cookie else {}), **{k.replace("_", "-"): v for k, v in headers.items()}}
        if body is not None:
            headers["Content-Type"] = "application/json"
        c.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), headers)
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, json.loads(data) if data[:1] in (b"{", b"[") else data, r.headers

    def share(self):
        self.assertEqual(self.ask("/api/share/on", {})[0], 200)

    def paired(self, name="iPhone"):
        self.ask("/api/share/code", {})
        status, _, headers = self.ask("/api/pair", {"code": self.sharing.code["text"].lower(), "name": name}, cookie="")
        self.assertEqual(status, 200)
        cookie = headers["Set-Cookie"]
        for word in ("HttpOnly", "Secure", "SameSite=Strict"):
            self.assertIn(word, cookie)
        return cookie.split(";")[0].split("=", 1)[1]

    # ------------------------------------------------------------ the way in

    def test_nothing_is_open_until_it_is_turned_on(self):
        self.sharing.listen(remote_server)
        self.assertIsNone(self.sharing.server)
        self.share()
        self.assertIn(["serve", "--bg", "--https=8790", "http://127.0.0.1:0"], json.loads(self.file.read_text())["calls"])
        self.assertEqual(self.sharing.address, f"https://{HOST}")
        self.assertEqual(self.ask("/api/share/off", {})[0], 200)
        self.assertIsNone(self.sharing.server)
        self.assertIsNone(json.loads(self.file.read_text())["target"])

    def test_what_tailscale_lacks_is_said(self):
        self.tailscale(name="")
        self.assertIn("sign in", self.ask("/api/share/on", {})[1]["error"])
        self.tailscale(name=NAME, target="http://127.0.0.1:3000")
        self.assertIn("something else", self.ask("/api/share/on", {})[1]["error"])
        self.tailscale(name=NAME, ask=True)
        with mock.patch.object(sharing.tailscale, "__defaults__", None), mock.patch.object(sharing.tailscale, "__kwdefaults__", {"timeout": 2}):
            self.assertIn("permission", self.ask("/api/share/on", {})[1]["error"])
        self.assertEqual(self.sharing.state()["link"], "https://login.tailscale.com/f/serve?node=abc")
        self.assertFalse(self.sharing.on)

    def test_only_paired_devices_get_data(self):
        self.share()
        for cookie in ("", "wrong"):
            self.assertEqual(self.ask("/api/state", cookie=cookie)[0], 401)
            self.assertEqual(self.ask("/api/network", {"name": "x"}, cookie=cookie)[0], 401)
        self.assertEqual(self.ask("/", cookie="")[0], 200)              # the page itself, to enter the code
        phone = self.paired()
        self.assertEqual(self.ask("/api/state", cookie=phone)[0], 200)
        self.assertNotIn(phone, Path(self.s.path).read_bytes().decode("latin-1") + str(self.s.db.execute("SELECT * FROM viewer").fetchone()[:]))

    def test_code_works_once_and_not_forever(self):
        self.share()
        self.paired()
        pair = lambda code: self.ask("/api/pair", {"code": code}, cookie="")[1]["error"]
        self.assertIn("no valid code", pair("ABCD-EFGH"))
        self.sharing.new_code()
        code = self.sharing.code["text"]
        for _ in range(5):
            self.assertIn("not right", pair("0000-0000"))
        self.assertIn("no valid code", pair(code))
        self.sharing.new_code()
        self.sharing.code["until"] = time.time() - 1
        self.assertIn("no valid code", pair(self.sharing.code["text"]))

    def test_setup_stays_on_the_mac(self):
        self.share()
        phone = self.paired()
        for path in ("/api/setup", "/api/models", "/api/share"):
            self.assertEqual(self.ask(path, cookie=phone)[0], 403, path)
        for path in ("setup", "install", "share/code", "share/off", "share/remove", "router/1/login", "router/1/forget"):
            self.assertEqual(self.ask(f"/api/{path}", {}, cookie=phone)[0], 403, path)
        state = self.ask("/api/state", cookie=phone)[1]
        self.assertIsNone(state["share"])
        self.assertIsNone(state["install"])

    def test_removed_device_is_out_at_once(self):
        self.share()
        phone, other = self.paired(), self.paired("Tablet")
        self.ask("/api/share/remove", {"device": self.sharing.devices()[0]["id"]})
        self.assertEqual(self.ask("/api/state", cookie=phone)[0], 401)
        self.assertEqual(self.ask("/api/state", cookie=other)[0], 200)

    def test_nobody_passes_for_the_mac(self):
        self.share()
        through, own = self.sharing.server.server_address[1], f"localhost:{Handler.port}"
        self.assertEqual(self.ask("/api/state", port=through, Host=own)[0], 403)
        self.assertEqual(self.ask("/api/state", X_Forwarded_For="100.64.0.9")[0], 403)          # Tailscale pointed at the wrong port
        phone = self.paired()
        self.assertEqual(self.ask("/api/state", cookie=phone, Origin="https://evil.example")[0], 403)
        self.assertEqual(self.ask("/api/network", {"name": "x"}, cookie=phone, Origin=f"https://{HOST}")[0], 200)

    # ------------------------------------------------------------ several devices, one Jackfield

    def test_each_device_opens_its_own_network(self):
        self.share()
        phone, home = self.paired(), self.s.network
        new = self.ask("/api/network", {"name": "Garden"}, cookie=phone)[1]["id"]
        seen = lambda cookie=None: [self.ask("/api/state", cookie=cookie)[1][k] for k in ("network", "recording")]
        self.assertEqual((seen(phone), seen()), ([new, home], [home, home]))
        device = self.ask("/api/device", {"name": "Pump"}, cookie=phone)[1]["id"]
        self.assertEqual(self.s.device(device)["network_id"], new)
        self.s.apply({"seq": 1, "type": "findings", "session": "aa", "time": 1.0, "kind": "device", "primary": {"mac": "00:11:32:aa:10:cc"}, "others": []}, "e")
        self.assertEqual(len(self.s.devices(home)), 1)                  # plug-ins still go to the network of the Mac
        self.ask(f"/api/network/{new}/record", {}, cookie=phone)
        self.assertEqual((seen(phone), seen()), ([new, new], [home, new]))
        self.ask(f"/api/network/{home}/open", {})                       # what the Mac opens receives them again
        self.assertEqual((seen(phone), seen()), ([new, home], [home, home]))
        self.ask(f"/api/network/{new}/delete", {})
        self.assertEqual(seen(phone), [home, home])

    def test_each_device_has_its_language(self):
        self.share()
        phone = self.paired()
        self.ask("/api/language", {"lang": "uk"}, cookie=phone)
        self.assertEqual([self.ask("/api/state", cookie=c)[1]["lang"] for c in (None, phone)], ["en", "uk"])

    # ------------------------------------------------------------ the database

    def test_daily_copy(self):
        name = self.s.back_up()
        if sys.platform != "win32":
            self.assertEqual(os.stat(name).st_mode & 0o777, 0o600)
        with sqlite3.connect(name) as copy:
            self.assertEqual(copy.execute("SELECT COUNT(*) FROM network").fetchone()[0], 1)
        copy.close()
        self.assertIsNone(self.s.back_up())
        for day in range(10, 30):
            Path(name).with_name(f"jackfield-2020-01-{day}.db").touch()
        os.remove(name)
        self.s.back_up()
        left = sorted(os.listdir(os.path.dirname(name)))
        self.assertEqual((len(left), left[-1]), (14, os.path.basename(name)))

    def test_permanent_ids(self):
        row = lambda d: self.s.db.execute("SELECT uid, changed FROM device WHERE id=?", (d,)).fetchone()
        a, b = self.s.add_manual({"name": "a"}), self.s.add_manual({"name": "b"})
        self.assertNotEqual(row(a)["uid"], row(b)["uid"])
        uid = row(a)["uid"]
        with self.s.db:
            self.s.db.execute("UPDATE device SET changed=1")
        self.s.set_guess(a, "working")
        self.assertEqual(row(a)["changed"], 1)                          # not a change by the owner
        self.s.edit(a, {"room": "Office"})
        self.assertAlmostEqual(row(a)["changed"], time.time(), delta=5)
        self.s.delete(a)
        self.assertIn(("device", uid), [tuple(r) for r in self.s.db.execute("SELECT kind, uid FROM deleted")])


if __name__ == "__main__":
    unittest.main()
