"""Looks for a new version once a day, unless that is switched off in Setup. GitHub is asked for the latest release; the question says
nothing about this computer or its data. Nothing is installed."""
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.request

from . import __version__

LATEST = "https://api.github.com/repos/alex-lytvynenko-dev/jackfield/releases/latest"
PAGE = "https://github.com/alex-lytvynenko-dev/jackfield/releases/"


def numbers(version):
    """0.2.0 or v0.2.0 as numbers to compare, or None."""
    m = re.fullmatch(r"v?(\d{1,6})\.(\d{1,6})(?:\.(\d{1,6}))?", str(version or "").strip())
    return m and tuple(int(x or 0) for x in m.groups())


class Updates:
    def __init__(self, store):
        self.store = store

    def wanted(self):
        return self.store.setting("updates", True)

    def newer(self):
        """The newer version, as last heard of, or None."""
        latest = self.store.setting("latest") or {}
        there, here = numbers(latest.get("version")), numbers(__version__)
        if not self.wanted() or not there or there <= here:
            return None
        return {"version": ".".join(map(str, there)), "page": latest["page"] if str(latest.get("page", "")).startswith(PAGE) else PAGE}

    def look(self):
        request = urllib.request.Request(LATEST, headers={"User-Agent": "jackfield", "Accept": "application/vnd.github+json"})
        try:
            with urllib.request.urlopen(request, timeout=15) as r:
                found = json.loads(r.read(1 << 20))
        except urllib.error.HTTPError as e:
            if e.code == 404:       # there is no release yet
                return
            raise
        if numbers(found.get("tag_name")):
            self.store.set_setting("latest", {"version": found["tag_name"], "page": found.get("html_url")})
            with self.store.lock:
                self.store.touch()

    def run(self):
        while True:
            if self.wanted() and time.time() - self.store.setting("looked", 0) > 86400:
                self.store.set_setting("looked", time.time())
                try:
                    self.look()
                except (OSError, ValueError, KeyError) as e:       # offline
                    print(f"Looking for a new version failed: {e}", file=sys.stderr)
            time.sleep(600)

    def start(self):
        threading.Thread(target=self.run, daemon=True).start()
