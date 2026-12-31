"""The control center: a small web server for this Mac only."""
import argparse
import json
import mimetypes
import os
import re
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import ai, demo, pdf
from .link import HOST, PI_HOST, PORT_HELPER, THIS_MAC, Installer, Link, control, mac_ports, probe_of
from .routers import Routers, forget_password
from .store import Store

STATIC = Path(__file__).parent / "static"


def page_version():
    """Changes with the page's files, so that an open page notices it is out of date and reloads itself."""
    return "-".join(str(f.stat().st_mtime_ns) for f in sorted(STATIC.iterdir()))


class App:
    def __init__(self, data, demo=False):
        self.demo = demo
        os.makedirs(data, mode=0o700, exist_ok=True)
        self.store = Store(os.path.join(data, "jackfield.db"))
        self.guesser = ai.Guesser(self.store)
        self.link = Link(self.store, self.found, lambda d: self.guesser.settle(d, 0.5))
        self.routers = Routers(self.store, self.link)
        self.installer = Installer(self.store, self.installed)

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

    def state(self):
        with self.store.lock:
            return {"version": self.store.version, "page": page_version(),
                    "link": {"state": self.link.state, "detail": self.link.detail, "cable": self.link.cable,
                             "host": probe_of(self.store), "here": probe_of(self.store) == THIS_MAC},
                    "network": self.store.network, "context": self.store.context(self.store.network), "networks": self.store.networks(),
                    "live": self.link.cable and self.store.live(self.link.cable), "devices": [d for d in self.store.devices() if d["type"] != "uplink"], "uplinks": self.store.uplinks(), "suggestions": self.store.suggestions(self.store.network), "sessions": self.store.sessions(), "types": ai.TYPES, "lang": self.store.setting("lang", "en"),
                    "talk": {"messages": self.store.talk(self.store.network), **self.guesser.talk_state(self.store.network)}, "install": self.installer.job}

    def setup(self):
        saved = self.store.setting("ai", {})
        providers = {}
        for name, base in ai.PROVIDERS.items():
            chosen = saved.get(name, {})
            providers[name] = {"label": base["label"], "model": chosen.get("model", base["model"]),
                               "url": chosen.get("url", base.get("url")),
                               "has_key": bool(ai.read_key(name)) if name != "claude" else None}
        return {"pi_host": self.store.setting("pi_host", PI_HOST), "probe": self.store.setting("probe", "pi"), "mac_port": self.store.setting("mac_port", ""),
                "mac_ports": {} if self.demo else mac_ports(), "mac_ready": os.path.exists(PORT_HELPER), "provider": saved.get("provider", "claude"),
                "auto": saved.get("auto", True), "providers": providers}

    def save_setup(self, new):
        host = str(new.get("pi_host", "")).strip()
        if not HOST.match(host):
            raise ValueError("The SSH host may hold letters, digits and . _ @ : - only.")
        probe, port = new.get("probe", "pi"), str(new.get("mac_port") or "")
        if probe not in ("pi", "mac") or port and not re.fullmatch(r"en\d+", port):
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
        chosen = {"pi_host": host, "probe": probe, "mac_port": port}
        before = {"pi_host": PI_HOST, "probe": "pi", "mac_port": ""}
        if any(self.store.setting(k, before[k]) != v for k, v in chosen.items()):
            for key, value in chosen.items():
                self.store.set_setting(key, value)
            self.link.restart()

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
        if self.demo and re.fullmatch(r"/api/(setup|install|service|router/\d+/login)", path):    # they reach a real Pi or the Keychain
            raise ValueError("This is the demo. It has no Raspberry Pi and saves no settings.")
        if m := re.fullmatch(r"/api/device/(\d+)(/delete|/guess)?", path):
            device, action = int(m[1]), m[2]
            if action == "/delete":
                account = s.router(device).get("account")
                s.delete(device)
                if account:
                    forget_password(account)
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
            s.delete_uplink(int(m[1])) if m[2] else s.edit_uplink(int(m[1]), body)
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
        elif m := re.fullmatch(r"/api/network/(\d+)/(open|rename|copy|delete|context|guess)", path):
            network = int(m[1])
            if m[2] == "open":
                s.open_network(network)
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
                accounts = s.router_accounts(network)
                s.delete_network(network)
                for account in accounts:
                    forget_password(account)
        elif m := re.fullmatch(r"/api/network/(\d+)/talk(/clear)?", path):
            self.guesser.forget_talk(int(m[1])) if m[2] else self.guesser.discuss(int(m[1]), body.get("text"))
        elif path == "/api/pdf":
            return pdf.make(str(body.get("svg")), str(body.get("title"))[:120], str(body.get("note"))[:120], bool(body.get("wide")))
        elif path == "/api/language":
            if body.get("lang") not in ai.LANGUAGES:
                raise ValueError("Unknown language.")
            s.set_setting("lang", body["lang"])
        elif path == "/api/setup":
            self.save_setup(body)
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

    def log_message(self, *args):
        pass

    def reply(self, status, body, kind="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "img-src 'self' data: blob:; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def trusted(self):
        """Only this Mac's own pages: other websites in the browser must not reach the data."""
        own = {f"localhost:{self.port}", f"127.0.0.1:{self.port}"}
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in own and (origin is None or origin in {f"http://{h}" for h in own})

    def do_GET(self):
        if not self.trusted():
            return self.reply(403, {"error": "forbidden"})
        url = urlparse(self.path)
        try:
            if url.path == "/api/state":
                return self.reply(200, self.app.state())
            if url.path == "/api/wait":
                seen = int(parse_qs(url.query).get("v", ["0"])[0])
                return self.reply(200, {"version": self.app.store.wait(seen, 20), "page": page_version()})
            if m := re.fullmatch(r"/api/network/(\d+)/export", url.path):
                return self.reply(200, self.app.store.export_network(int(m[1])))
            if url.path == "/api/setup":
                return self.reply(200, self.app.setup())
            if url.path == "/api/models":
                return self.reply(200, self.app.models())
        except KeyError as e:
            return self.reply(404, {"error": str(e.args[0])})
        except (ValueError, ai.AIError) as e:
            return self.reply(400, {"error": str(e)})
        file = (STATIC / (url.path.lstrip("/") or "index.html")).resolve()
        if file.parent != STATIC.resolve() or not file.is_file():
            return self.reply(404, {"error": "not found"})
        data = file.read_bytes()
        if file.name == "index.html":       # the page knows from the start which version it is
            data = data.replace(b"<html ", b'<html data-page="%s" ' % page_version().encode(), 1)
        self.reply(200, data, mimetypes.guess_type(file.name)[0] or "application/octet-stream")

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        limit = 32 << 20 if self.path in ("/api/network/import", "/api/pdf") else 1 << 20
        if not self.trusted() or self.headers.get("Content-Type") != "application/json" or size > limit:
            self.close_connection = True
            return self.reply(403, {"error": "forbidden"})
        body = self.rfile.read(size)
        try:
            done = self.app.post(urlparse(self.path).path, json.loads(body or b"{}"))
            self.reply(200, done, "application/pdf" if isinstance(done, bytes) else "application/json")
        except KeyError as e:
            self.reply(404, {"error": str(e.args[0])})
        except (ValueError, ai.AIError) as e:
            self.reply(400, {"error": str(e)})


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        pass  # a closed browser tab


def main():
    parser = argparse.ArgumentParser(prog="jackfield", description="Jackfield, the control center")
    parser.add_argument("--port", type=int, help="8790, or 8791 for the demo")
    parser.add_argument("--data", default=str(Path(__file__).parents[2] / "data"))
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--demo", action="store_true", help="an invented network and a simulated Pi; nothing is kept")
    a = parser.parse_args()
    a.port = a.port or (8791 if a.demo else 8790)
    if a.demo:
        a.data = demo.prepare()
    Handler.app, Handler.port = App(a.data, a.demo), a.port
    server = Server(("127.0.0.1", a.port), Handler)
    Handler.app.link.start()
    address = f"http://localhost:{a.port}"
    print(f"Control center: {address}   (Ctrl+C stops it)")
    if not a.no_browser:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        if Handler.app.link.process:
            Handler.app.link.process.kill()


if __name__ == "__main__":
    main()
