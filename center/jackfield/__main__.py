"""The control center: a small web server for this Mac, and for the devices that were paired with it."""
import argparse
import json
import mimetypes
import os
import re
import shutil
import socket
import sqlite3
import sys
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import __version__, ai, background, demo, pdf, system
from .link import HOST, PI_HOST, PORT_HELPER, THIS_MAC, Installer, Link, control, mac_ports, obstacles, probe_of
from .move import move
from .routers import Routers, forget_password
from .sharing import ALLOWED, COOKIE, NotPaired, Sharing
from .store import Store
from .updates import Updates

STATIC = Path(__file__).parent / "static"


def page_version():
    """Changes with the page's files, so that an open page notices it is out of date and reloads itself."""
    return "-".join(str(f.stat().st_mtime_ns) for f in sorted(STATIC.iterdir()))


class App:
    def __init__(self, data, demo=False, share_port=8792):
        self.demo = demo
        self.ordinary, self.end = False, None        # main() sets both: with the usual data and port, and how to quit
        os.makedirs(data, mode=0o700, exist_ok=True)
        self.store = Store(os.path.join(data, "jackfield.db"))
        self.guesser = ai.Guesser(self.store)
        self.link = Link(self.store, self.found, lambda d: self.guesser.settle(d, 0.5))
        self.routers = Routers(self.store, self.link)
        self.installer = Installer(self.store, self.installed)
        self.sharing = Sharing(self.store, share_port)
        self.updates = Updates(self.store)
        self.forget(self.store.too_late(everything=True))

    @staticmethod
    def forget(accounts):
        for account in accounts:
            forget_password(account)

    def found(self, device):
        self.guesser.settle(device)
        self.routers.notice(device)

    def installed(self, host, removed):
        """The freshly installed probe becomes the one the dashboard listens to."""
        if not removed:
            self.store.set_setting("probe", "mac" if host == THIS_MAC else "pi")
            if host != THIS_MAC:
                self.store.set_setting("pi_host", host)
        self.link.paused = False
        self.link.restart()

    def keep_copies(self):
        while True:
            try:
                self.store.back_up()
            except Exception as e:      # a full disk must not stop anything else
                print(f"The daily copy of the database failed: {e}", file=sys.stderr)
            for _ in range(60):
                time.sleep(60)
                self.forget(self.store.too_late())

    def state(self, remote=False):
        with self.store.lock:
            return {"demo": self.demo, "update": None if remote or self.demo else self.updates.newer(), "asked": "auto" in self.store.setting("ai", {}), "share": None if remote else self.sharing.state(), "recording": self.store.recording,
                    "version": self.store.version, "page": page_version(),
                    "link": {"state": self.link.state, "detail": self.link.detail, "cable": self.link.cable,
                             "host": probe_of(self.store), "here": probe_of(self.store) == THIS_MAC, "set_up": self.link.set_up(), "chosen": self.store.setting("probe") is not None},
                    "network": self.store.network, "context": self.store.context(self.store.network), "networks": self.store.networks(),
                    "live": self.link.cable and self.store.live(self.link.cable), "devices": [d for d in self.store.devices() if d["type"] != "uplink"], "uplinks": self.store.uplinks(), "suggestions": self.store.suggestions(self.store.network), "sessions": self.store.sessions(), "types": ai.TYPES, "lang": self.store.lang,
                    "talk": {"messages": self.store.talk(self.store.network), **self.guesser.talk_state(self.store.network)}, "install": None if remote else self.installer.job}

    def setup(self):
        saved = self.store.setting("ai", {})
        providers = {}
        for name, base in ai.PROVIDERS.items():
            chosen = saved.get(name, {})
            providers[name] = {"label": base["label"], "model": chosen.get("model", base["model"]),
                               "url": chosen.get("url", base.get("url")),
                               "has_key": bool(ai.read_key(name)) if name != "claude" else None}
        return {"pi_host": self.store.setting("pi_host", PI_HOST), "direct": system.DIRECT, "probe": self.store.setting("probe", "pi") if system.DIRECT else "pi", "mac_port": self.store.setting("mac_port", ""),
                "mac_ports": {} if self.demo else mac_ports(), "mac_ready": os.path.exists(PORT_HELPER), "obstacles": {"only": [], "lacks": None} if self.demo else obstacles(), "login": background.at_login() if self.ordinary else None, "quit": self.ordinary, "secrets_file": None if self.demo else system.secrets_file(), "provider": saved.get("provider", "claude"),
                "auto": saved.get("auto", False), "updates": self.updates.wanted(), "version": __version__, "providers": providers, **self.places()}

    def places(self):
        """Where the data is, and the copy that stayed with the program when it was moved."""
        old = self.store.setting("old_data")
        return {"data": os.path.dirname(os.path.abspath(self.store.path)), "old_data": old if old and os.path.isdir(old) else None}

    def save_setup(self, new):
        host = str(new.get("pi_host", "")).strip()
        if not HOST.match(host):
            raise ValueError("The SSH host may hold letters, digits and . _ @ : - only.")
        probe, port = new.get("probe", "pi"), str(new.get("mac_port") or "")
        if probe not in ("pi", "mac") or probe == "mac" and not system.DIRECT or port and not re.fullmatch(r"[A-Za-z0-9_.-]{1,15}" if system.LINUX else r"en\d+", port):
            raise ValueError("Unknown probe.")
        if new.get("provider") not in ai.PROVIDERS:
            raise ValueError("Unknown provider.")
        saved = {"provider": new["provider"], "auto": bool(new.get("auto"))}
        for name, base in ai.PROVIDERS.items():
            given = new.get("providers", {}).get(name, {})
            saved[name] = {"model": str(given.get("model", "")).strip()[:200]}
            if "url" in base:
                url = str(given.get("url", "")).strip()[:500]
                if not re.match(r"https?://[^/\s]+", url):
                    raise ValueError("The provider address must start with http:// or https://.")
                saved[name]["url"] = url
        # A saved key only ever goes to the address it was entered for.
        old = self.store.setting("ai", {})
        for name, given in new.get("providers", {}).items():
            if name not in ("anthropic", "openai"):
                continue
            old_url = old.get(name, {}).get("url", ai.PROVIDERS[name]["url"])
            if given.get("key"):
                ai.save_key(name, str(given["key"]).strip())
            elif given.get("forget_key") or old_url != saved[name]["url"]:
                ai.delete_key(name)
        self.store.set_setting("ai", saved)
        self.store.set_setting("updates", bool(new.get("updates", True)))
        chosen = {"pi_host": host, "probe": probe, "mac_port": port}
        before = {"pi_host": PI_HOST, "probe": "pi", "mac_port": ""}
        if any(self.store.setting(k, before[k]) != v for k, v in chosen.items()):
            for key, value in chosen.items():
                self.store.set_setting(key, value)
            self.link.restart()

    def allow_guesses(self, auto):
        self.store.set_setting("ai", {**self.store.setting("ai", {}), "auto": auto})
        if auto and self.link.cable and (live := self.store.live(self.link.cable)) and live.get("device"):
            self.guesser.settle(live["device"]["id"], 0.5)

    def models(self):
        """Models the OpenAI-compatible provider offers."""
        config = self.store.setting("ai", {}).get("openai", {})
        url = config.get("url", ai.PROVIDERS["openai"]["url"]).rstrip("/") + "/models"
        key = ai.read_key("openai")
        request = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}"} if key else {})
        try:
            with urllib.request.urlopen(request, timeout=5) as r:
                return sorted(m["id"] for m in json.loads(r.read(4 << 20))["data"])
        except (OSError, ValueError, KeyError, TypeError) as e:
            raise ai.AIError(f"No model list from {url}: {getattr(e, 'reason', e)}") from None

    def post(self, path, body):
        s = self.store
        if self.demo and re.fullmatch(r"/api/(setup|install|service|folder|share/.*|router/\d+/login)", path):    # they reach a real Pi or the Keychain
            raise ValueError("This is the demo. It has no Raspberry Pi and saves no settings.")
        if m := re.fullmatch(r"/api/device/(\d+)(/delete|/guess)?", path):
            device, action = int(m[1]), m[2]
            if action == "/delete":
                account = s.router(device).get("account")
                return {"undo": s.undoable(lambda: s.delete(device), [account] if account else [], s.called([device]))}
            elif action == "/guess":
                self.guesser.ask(device)
            else:
                s.edit(device, body)
        elif m := re.fullmatch(r"/api/device/(\d+)/(port|join|apart)", path):
            if m[2] == "port":
                return {"id": s.add_port(int(m[1]), body)}
            if m[2] == "apart":
                s.keep_apart(int(m[1]), int(body.get("other") or 0))
                return {"ok": True}
            return {"id": s.join(int(m[1]), int(body.get("into") or 0), body.get("number"), body.get("label"))}
        elif m := re.fullmatch(r"/api/router/(\d+)/(login|forget|read|assign)", path):
            router = int(m[1])
            if m[2] == "login":
                self.routers.save(router, body.get("user"), str(body.get("password") or ""))
            elif m[2] == "forget":
                self.routers.forget(router)
            elif m[2] == "read":
                self.routers.read(router)
            else:
                return {"id": s.assign(router, str(body.get("mac")), body.get("device"))}
        elif m := re.fullmatch(r"/api/port/(\d+)(/delete|/separate|/connect|/disconnect|/color)?", path):
            if m[2] == "/separate":
                new = s.separate_port(int(m[1]))
                self.guesser.settle(new, 0.5)
                return {"id": new}
            elif m[2] == "/connect":
                return {"id": s.connect(int(m[1]), int(body.get("device") or 0), body.get("port"))}
            elif m[2] == "/color":
                s.color_cable(int(m[1]), body.get("color"))
            elif m[2] == "/disconnect":
                s.disconnect(int(m[1]))
            elif m[2]:
                s.delete_port(int(m[1]))
            else:
                return {"id": s.edit_port(int(m[1]), body)}
        elif path == "/api/uplink":
            return {"id": s.new_uplink(body)}
        elif m := re.fullmatch(r"/api/uplink/(\d+)(/delete)?", path):
            if m[2]:
                return {"undo": s.undoable(lambda: s.delete_uplink(int(m[1])), what=s.called([int(m[1])]))}
            s.edit_uplink(int(m[1]), body)
        elif path == "/api/devices":
            return s.add_many(body.get("devices"), body.get("parent_id"))
        elif path == "/api/devices/edit":
            return {"undo": s.undoable(lambda: s.edit_many(body.get("ids"), body.get("changes")))}
        elif path == "/api/devices/delete":
            ids = s.these(body.get("ids"))
            accounts = [a for i in ids if (a := s.router(i).get("account"))]
            return {"undo": s.undoable(lambda: s.delete_many(ids), accounts, s.called(ids))}
        elif path == "/api/guessing":       # the other question at the first start
            self.allow_guesses(bool(body.get("auto")))
        elif path == "/api/login" and self.ordinary:
            background.start_at_login(bool(body.get("on")))
            return {"on": background.at_login()}
        elif path == "/api/quit" and self.ordinary and self.end:
            threading.Timer(0.3, self.end).start()      # after the answer
        elif path == "/api/folder":
            system.show_folder(self.places()["data"])
        elif path == "/api/demo/plug" and self.demo:
            demo.plug_next()
        elif path == "/api/undo":
            s.undo(str(body.get("undo")))
        elif path == "/api/copies":
            return {"id": s.bring_back(str(body.get("day")), int(body.get("network") or 0))}
        elif path == "/api/probe":      # the answer to the question at the first start
            if body.get("probe") not in ("pi", "mac") or body["probe"] == "mac" and not system.DIRECT:
                raise ValueError("Unknown probe.")
            s.set_setting("probe", body["probe"])
            self.link.restart()
        elif m := re.fullmatch(r"/api/port/(\d+)/uplink", path):
            s.set_uplink_ip(int(m[1]), int(body.get("device") or 0), body.get("ip"))
        elif m := re.fullmatch(r"/api/session/([0-9a-f]+)/port", path):
            s.number_session(m[1], body)
        elif path == "/api/device":
            return {"id": s.add_manual(body)}
        elif m := re.fullmatch(r"/api/session/([0-9a-f]+)/adopt", path):
            new = s.adopt_host(m[1], str(body.get("mac")))
            self.guesser.settle(new, 0.5)
            return {"id": new}
        elif m := re.fullmatch(r"/api/session/([0-9a-f]+)/move", path):
            new = s.move_session(m[1])
            if new:
                self.guesser.settle(new, 0.5)
        elif path == "/api/network":
            return {"id": s.new_network(body.get("name", ""))}
        elif path == "/api/network/import":
            return {"id": s.import_network(body)}
        elif m := re.fullmatch(r"/api/network/(\d+)/(open|record|rename|copy|delete|context|guess)", path):
            network = int(m[1])
            if m[2] == "open":
                s.open_network(network)
            elif m[2] == "record":
                s.record_in(network)
            elif m[2] == "rename":
                s.rename_network(network, body.get("name", ""))
            elif m[2] == "context":
                s.set_context(network, body.get("context", ""))
            elif m[2] == "guess":       # everything the owner has not settled already
                for d in s.devices(network):
                    if not d["type"] and (d["mac"] or d["notes"] or d["model"]):
                        self.guesser.ask(d["id"])
            elif m[2] == "copy":
                return {"id": s.copy_network(network, body.get("name", ""))}
            else:
                return {"undo": s.undoable(lambda: s.delete_network(network), s.router_accounts(network), next((n["name"] for n in s.networks() if n["id"] == network), ""))}
        elif m := re.fullmatch(r"/api/network/(\d+)/talk(/clear)?", path):
            self.guesser.forget_talk(int(m[1])) if m[2] else self.guesser.discuss(int(m[1]), body.get("text"))
        elif path == "/api/pdf":
            return pdf.make(str(body.get("svg")), str(body.get("title"))[:120], str(body.get("note"))[:120], bool(body.get("wide")))
        elif path == "/api/language":
            if body.get("lang") not in ai.LANGUAGES:
                raise ValueError("Unknown language.")
            s.speak(body["lang"])
        elif path == "/api/setup":
            self.save_setup(body)
        elif m := re.fullmatch(r"/api/share/(on|off|code|nocode|remove)", path):
            if m[1] == "on":
                self.sharing.turn_on(remote_server)
            elif m[1] == "off":
                self.sharing.turn_off()
            elif m[1] == "code":
                self.sharing.new_code()
            elif m[1] == "nocode":
                self.sharing.forget_code()
            else:
                self.sharing.remove(int(body.get("device") or 0))
        elif path == "/api/install":
            self.installer.start(THIS_MAC if body.get("here") else str(body.get("host", "")).strip(), bool(body.get("remove")))
        elif path == "/api/service":
            action, host = str(body.get("action")), probe_of(s)
            if host == THIS_MAC:
                self.link.paused = action == "stop"
            else:
                control(host, action)
            self.link.restart()
        elif path == "/api/again":
            if not self.link.command("again"):
                raise ValueError("The analyzer is not connected.")
        elif path == "/api/reconnect":
            self.link.restart()
        else:
            raise KeyError("no such address")
        return {"ok": True}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    app = port = None
    remote = False

    def log_message(self, *args):
        pass

    def reply(self, status, body, kind="application/json", cookie=None):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if cookie:
            self.send_header("Set-Cookie", f"{COOKIE}={cookie}; Path=/; Max-Age=34560000; HttpOnly; Secure; SameSite=Strict")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "img-src 'self' data: blob:; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def trusted(self):
        """Only this Mac's own pages: other websites in the browser must not reach the data."""
        own = {f"localhost:{self.port}", f"127.0.0.1:{self.port}"}
        origin = self.headers.get("Origin")
        if self.headers.get("X-Forwarded-For") or self.headers.get("X-Forwarded-Host"):
            return False        # somebody else's request, passed on by a program on this Mac
        return self.headers.get("Host") in own and (origin is None or origin in {f"http://{h}" for h in own})

    def allowed(self, path):
        """Notes who is asking, which decides what is open and in which language. This Mac may do everything."""
        self.app.store.seat.id = "mac"
        return True

    def do_GET(self):
        if not self.trusted():
            return self.reply(403, {"error": "forbidden"})
        url = urlparse(self.path)
        try:
            if url.path.startswith("/api/") and not self.allowed(url.path):
                return self.reply(403, {"error": "This can only be done on the Mac itself."})
            if url.path == "/api/state":
                return self.reply(200, self.app.state(self.remote))
            if url.path == "/api/wait":
                seen = int(parse_qs(url.query).get("v", ["0"])[0])
                return self.reply(200, {"version": self.app.store.wait(seen, 20), "page": page_version()})
            if m := re.fullmatch(r"/api/network/(\d+)/export", url.path):
                return self.reply(200, self.app.store.export_network(int(m[1])))
            if url.path == "/api/setup":
                return self.reply(200, self.app.setup())
            if url.path == "/api/copies":
                return self.reply(200, self.app.store.copies())
            if url.path == "/api/deleted":
                return self.reply(200, self.app.store.deleted())
            if url.path == "/api/share":
                return self.reply(200, {"name": "", "missing": ""} if self.app.demo else self.app.sharing.found())
            if url.path == "/api/models":
                return self.reply(200, self.app.models())
        except NotPaired:
            return self.reply(401, {"error": "This device is not paired."})
        except KeyError as e:
            return self.reply(404, {"error": str(e.args[0])})
        except (ValueError, ai.AIError) as e:
            return self.reply(400, {"error": str(e)})
        file = (STATIC / (url.path.lstrip("/") or "index.html")).resolve()
        if file.parent != STATIC.resolve() or not file.is_file():
            return self.reply(404, {"error": "not found"})
        data = file.read_bytes()
        if file.name == "index.html":       # the page knows from the start which version it is
            data = data.replace(b"<html ", b'<html data-page="%s" data-system="%s" data-app="%s" ' % (page_version().encode(), system.NAME.encode(), os.environ.get("JACKFIELD_APP", "").encode()), 1)
        kind = {".webmanifest": "application/manifest+json", ".js": "text/javascript", ".css": "text/css", ".woff2": "font/woff2"}.get(file.suffix) or mimetypes.guess_type(file.name)[0]
        self.reply(200, data, kind or "application/octet-stream", self.renewed() if file.name == "index.html" else None)

    def renewed(self):
        """The cookie of a paired device, so that it does not run out while the device is in use."""

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        limit = 32 << 20 if self.path in ("/api/network/import", "/api/pdf") else 1 << 20
        if not self.trusted() or self.headers.get("Content-Type") != "application/json" or size > limit:
            self.close_connection = True
            return self.reply(403, {"error": "forbidden"})
        body, path = self.rfile.read(size), urlparse(self.path).path
        try:
            if self.remote and path == "/api/pair":
                body = json.loads(body or b"{}")
                return self.reply(200, {"ok": True}, cookie=self.app.sharing.pair(body.get("code"), body.get("name")))
            if not self.allowed(path):
                return self.reply(403, {"error": "This can only be done on the Mac itself."})
            done = self.app.post(path, json.loads(body or b"{}"))
            self.reply(200, done, "application/pdf" if isinstance(done, bytes) else "application/json")
        except NotPaired:
            self.reply(401, {"error": "This device is not paired."})
        except KeyError as e:
            self.reply(404, {"error": str(e.args[0])})
        except (ValueError, ai.AIError) as e:
            self.reply(400, {"error": str(e)})


class Remote(Handler):
    """What comes from phones and other computers, through a port of its own, so that nothing here can be taken for the Mac itself."""
    remote = True

    def trusted(self):
        address = self.app.sharing.address
        return bool(address) and self.headers.get("Host", "").lower() == address.split("//")[1] and self.headers.get("Origin") in (None, address)

    def token(self):
        m = re.search(rf"(?:^|;\s*){COOKIE}=([\w-]+)", self.headers.get("Cookie", ""))
        return m and m[1]

    def allowed(self, path):
        self.app.store.seat.id = self.app.sharing.who(self.token())
        return bool(ALLOWED[self.command].fullmatch(path))

    def renewed(self):
        try:
            return self.app.sharing.who(self.token()) and self.token()
        except NotPaired:
            return None


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = not system.WINDOWS        # there it would let two programs share the port

    def server_bind(self):
        if system.WINDOWS:
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def handle_error(self, request, client_address):
        pass  # a closed browser tab


def remote_server(address):
    return Server(address, Remote)


def main():
    parser = argparse.ArgumentParser(prog="jackfield", description="Jackfield, the control center")
    parser.add_argument("--port", type=int, help="8790, or 8791 for the demo")
    parser.add_argument("--data", help=f"the folder for what is saved, usually {system.data_folder()}")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--demo", action="store_true", help="an invented network and a simulated Pi; nothing is kept")
    parser.add_argument("--until-closed", action="store_true", help="end when the standard input closes; the Mac app uses this")
    parser.add_argument("--background", action="store_true", help="on Linux: run without this terminal, and open the dashboard")
    a = parser.parse_args()
    ordinary = system.LINUX and not (a.port or a.data or a.demo)
    a.port = a.port or (8791 if a.demo else 8790)
    if a.background:
        os.environ["JACKFIELD_APP"] = "1"       # also if it has to run here: the page then says how to open it again
    if a.background and ordinary and background.start(a.port):
        print(f"Jackfield runs in the background: http://localhost:{a.port}   (to end it, open Setup and press Quit Jackfield)")
        if not a.no_browser:
            webbrowser.open(f"http://localhost:{a.port}")
        return
    if a.demo:
        a.data = demo.prepare()
    try:        # before the data is touched: a Jackfield that runs already may be using it
        server = Server(("127.0.0.1", a.port), Handler)
    except OSError as e:
        sys.exit(f"Port {a.port} is in use, perhaps by a Jackfield that is running already: http://localhost:{a.port}   ({e})")
    moved = False
    if not a.data:
        a.data, old = system.data_folder(), str(Path(__file__).parents[2] / "data")
        try:
            moved = move(old, a.data)
        except (OSError, shutil.Error, sqlite3.Error) as e:
            sys.exit(f"The data could not be copied from {old} to {a.data}, so nothing was changed: {e}")
    Handler.app, Handler.port = App(a.data, a.demo, a.port + 2), a.port
    Handler.app.ordinary, Handler.app.end = ordinary, server.shutdown
    if moved:
        Handler.app.store.set_setting("old_data", old)
        print(f"Your data is now in {a.data}. The old copy in {old} was left as it is.")
    Handler.app.link.start()
    if not a.demo:
        threading.Thread(target=Handler.app.keep_copies, daemon=True).start()
        Handler.app.sharing.listen(remote_server)
        Handler.app.updates.start()
    address = f"http://localhost:{a.port}"
    print(f"Control center: {address}   (Ctrl+C stops it)")
    if not a.no_browser:
        webbrowser.open(address)
    if a.until_closed:
        threading.Thread(target=lambda: (sys.stdin.buffer.read(), server.shutdown()), daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    if Handler.app.link.process:
        Handler.app.link.process.kill()


if __name__ == "__main__":
    main()
