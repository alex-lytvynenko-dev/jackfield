"""Lets phones and other computers use this control center. The data stays here. Tailscale carries the connection: it gives this
Mac an HTTPS address that only the owner's devices can reach, and passes what arrives there to a port of its own on 127.0.0.1.
Whatever comes through that port has to be paired first, by a code that works once."""
import contextlib
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import threading
import time

from .ai import AIError

PUBLIC_PORT = 8790              # in the HTTPS address. Not 443, which the owner may use for something else
APPS = ["/Applications/Tailscale.app/Contents/MacOS/Tailscale", "/opt/homebrew/bin/tailscale", "/usr/local/bin/tailscale"]
LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"       # without those that look alike
CODE_LASTS, TRIES = 600, 5
COOKIE = "jackfield"
# What a paired device may do. Setup, keys, router logins and the analyzer's installation stay on the Mac.
ALLOWED = {"GET": re.compile(r"/api/(state|wait|network/\d+/export)"),
           "POST": re.compile(r"/api/((device|port|uplink|session|network)(/.*)?|router/\d+/(read|assign)|pdf|language|service|again|reconnect)")}


class NotPaired(Exception):
    pass


def tailscale(*arguments, timeout=15):
    """Runs Tailscale's command. Returns whether it worked and what it said. Without its HTTPS turned on, it prints a link and waits."""
    program = os.environ.get("JACKFIELD_TAILSCALE") or shutil.which("tailscale") or next((a for a in APPS if os.path.exists(a)), None)
    if not program:
        raise ValueError("Tailscale is not installed on this Mac.")
    try:
        p = subprocess.run([program, *arguments], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
                           timeout=timeout, env={**os.environ, "TAILSCALE_BE_CLI": "1"})
        return p.returncode == 0, p.stdout
    except subprocess.TimeoutExpired as e:
        said = e.stdout or b""
        return False, said.decode("utf-8", "replace") if isinstance(said, bytes) else said
    except OSError as e:
        return False, str(e)


def own_name():
    """The name of this Mac in the owner's private network."""
    worked, said = tailscale("status", "--json")
    try:
        status = json.loads(said) if worked else {}
    except ValueError:
        status = {}
    name = ((status.get("Self") or {}).get("DNSName") or "").rstrip(".").lower()
    if status.get("BackendState") != "Running" or not re.fullmatch(r"[a-z0-9.-]+", name):
        raise ValueError("Tailscale is not connected. Open it and sign in.")
    return name


def served():
    """What Tailscale passes on from the public port now, if anything."""
    worked, said = tailscale("serve", "status", "--json")
    try:
        web = (json.loads(said) or {}).get("Web") or {} if worked else {}
    except ValueError:
        return []
    return [h.get("Proxy") or "something else" for address, site in web.items() if address.endswith(f":{PUBLIC_PORT}") for h in (site.get("Handlers") or {}).values()]


class Sharing:
    def __init__(self, store, port):
        self.store, self.port = store, port         # the port on 127.0.0.1 that Tailscale passes requests to
        self.problem, self.link, self.code, self.server = "", "", None, None
        self.seen = {}

    @property
    def address(self):
        return self.store.setting("share address", "")

    @property
    def on(self):
        return bool(self.address)

    def state(self):
        code = self.code if self.code and self.code["until"] > time.time() else None
        return {"on": self.on, "address": self.address, "problem": self.problem, "link": self.link,
                "code": code and {"text": code["text"], "until": code["until"]}, "devices": self.devices()}

    def found(self):
        """For Setup: the address this Mac would get, or what is missing."""
        try:
            name = own_name()
            changed = self.on and self.address != f"https://{name}:{PUBLIC_PORT}"
            return {"name": name, "missing": "The name of this Mac in Tailscale has changed. Turn sharing off and on again." if changed else ""}
        except ValueError as e:
            return {"name": "", "missing": str(e)}

    # ------------------------------------------------------------ on and off

    def listen(self, make_server):
        """Opens the port for Tailscale, which stays closed as long as nothing is shared."""
        if self.server or not self.on:
            return
        try:
            self.server = make_server(("127.0.0.1", self.port))
            threading.Thread(target=self.server.serve_forever, daemon=True).start()
            self.problem = ""
        except OSError:
            self.problem = "Another program uses the port that sharing needs. Close it and start Jackfield again."

    def turn_on(self, make_server):
        target, name = f"http://127.0.0.1:{self.port}", own_name()
        if any(t != target for t in served()):
            raise ValueError("Tailscale already shares something else on port 8790 of this Mac.")
        worked, said = tailscale("serve", "--bg", f"--https={PUBLIC_PORT}", target)
        if not worked:
            link = re.search(r"https://login\.tailscale\.com/\S+", said)
            with self.store.lock:
                self.link = link[0] if link else ""
                self.store.touch()
            if link:
                raise ValueError("Tailscale needs your permission first. Open the link below, allow it, and turn sharing on again.")
            raise AIError(f"Tailscale could not share the dashboard: {said.strip()[-300:] or 'no answer'}")
        self.link = ""
        self.store.set_setting("share address", f"https://{name}:{PUBLIC_PORT}")
        self.listen(make_server)
        if self.problem:
            raise ValueError(self.problem)

    def turn_off(self):
        """Closes the way in. Paired devices stay in the list, for the next time."""
        self.code = None
        self.store.set_setting("share address", "")
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
        with contextlib.suppress(ValueError):       # Tailscale itself may be gone by now
            if f"http://127.0.0.1:{self.port}" in served():
                tailscale("serve", f"--https={PUBLIC_PORT}", "off")

    # ------------------------------------------------------------ pairing

    def new_code(self):
        if not self.on:
            raise ValueError("Turn sharing on first.")
        text = "".join(secrets.choice(LETTERS) for _ in range(8))
        with self.store.lock:
            self.code = {"text": f"{text[:4]}-{text[4:]}", "until": time.time() + CODE_LASTS, "tries": TRIES}
            self.store.touch()

    def forget_code(self):
        with self.store.lock:
            self.code = None
            self.store.touch()

    def pair(self, given, name):
        """Returns the secret that the new device shows from now on. Only its hash is kept."""
        plain = lambda s: re.sub(r"[^A-Z0-9]", "", str(s).upper()).encode()
        with self.store.lock:
            code = self.code
            if not code or code["until"] < time.time():
                raise ValueError("There is no valid code. Get a new one on the Mac, in Setup.")
            if not secrets.compare_digest(plain(given), plain(code["text"])):
                code["tries"] -= 1
                if code["tries"] <= 0:
                    self.code = None
                    self.store.touch()
                raise ValueError("This code is not right.")
            self.code, token = None, secrets.token_urlsafe(32)
            with self.store.change():
                new = self.store.db.execute("INSERT INTO viewer(name, token, created, seen) VALUES(?,?,?,?)",
                                            (" ".join(str(name or "").split())[:60] or "Device", self._hash(token), time.time(), time.time())).lastrowid
                self.store.set_setting(f"network of {new}", self.store.recording)
            return token

    @staticmethod
    def _hash(token):
        return hashlib.sha256(token.encode()).hexdigest()

    def who(self, token):
        """The paired device that shows this secret."""
        with self.store.lock:
            row = token and self.store.db.execute("SELECT id, seen FROM viewer WHERE token=?", (self._hash(token),)).fetchone()
            if not row:
                raise NotPaired
            now = time.time()
            self.seen[row["id"]] = now
            if now - (row["seen"] or 0) > 3600:
                with self.store.change():
                    self.store.db.execute("UPDATE viewer SET seen=? WHERE id=?", (now, row["id"]))
            return str(row["id"])

    def devices(self):
        with self.store.lock:
            rows = self.store.db.execute("SELECT id, name, created, seen FROM viewer ORDER BY id").fetchall()
        return [{**dict(r), "seen": self.seen.get(r["id"], r["seen"])} for r in rows]

    def remove(self, device):
        with self.store.change():
            self.store.db.execute("DELETE FROM viewer WHERE id=?", (device,))
            self.store.db.execute("DELETE FROM setting WHERE key IN (?, ?)", (f"network of {device}", f"lang of {device}"))
            self.store.touch()      # also wakes the device up, if it is waiting for news
