"""Keeps the connection to the probe and stores what comes through it. The probe is a Raspberry Pi, reached by SSH, or this Mac
itself with a cable in its own Ethernet port."""
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import threading
import time
from collections import deque
from pathlib import Path

from . import system

PI_HOST = "raspberrypi.local"       # the name a new Raspberry Pi has; Setup changes it
AGENT = Path(__file__).parents[2] / "agent"
THIS_MAC = "this Mac"               # stands where the SSH host of a Pi would, and cannot be one because of the space
VENDORS = "https://raw.githubusercontent.com/systemd/systemd/main/hwdb.d/20-OUI.hwdb"    # the register that a Pi has already
PORT_HELPER = system.PORT_HELPER
HOST = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.@:-]{0,200}$")


def on_pi(arguments):
    """The command that runs the agent. Before the first release it was called rpa-agent; installing it again renames it."""
    return f"command -v jackfield-agent >/dev/null && exec jackfield-agent {arguments}; exec rpa-agent {arguments}"


def probe_of(store):
    """The SSH host of the Pi, or THIS_MAC."""
    return THIS_MAC if system.DIRECT and store.setting("probe", "pi") == "mac" else store.setting("pi_host", PI_HOST)


def agent_command(store, arguments, *ssh_options):
    """What to run, and where, to reach the agent: "stream …" for its events, "connect …" for the device on the cable."""
    host = probe_of(store)
    if test := os.environ.get("JACKFIELD_AGENT_COMMAND"):
        return shlex.split(test) + arguments.split(), None
    if host == THIS_MAC:
        data = os.path.dirname(os.path.abspath(store.path))
        # Not in the data folder: the path of a socket has to be short.
        sock = os.path.join(tempfile.gettempdir(), f"jackfield-{hashlib.sha256(data.encode()).hexdigest()[:12]}", "agent.sock")
        if system.LINUX:        # the one of the service that holds the port, see agent/jackfield_agent/lend.py
            sock = "/run/jackfield-direct/agent.sock"
        verb, *rest = arguments.split()
        if verb == "stream":
            verb, port = "local", store.setting("mac_port", "")
            rest += ["--state", os.path.join(data, "this-mac"), "--vendors", os.path.join(data, "vendors.hwdb"), *(["--port", port] if port else [])]
        return [sys.executable, "-m", "jackfield_agent", verb, *rest, "--socket", sock], AGENT
    if not HOST.match(host):
        raise OSError("The SSH host in Setup is not valid.")
    return [system.ssh(), "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", *ssh_options, "-o", "ForwardAgent=no", host, on_pi(arguments)], None


def mac_ports():
    """{device: name} of the Ethernet ports of this Mac."""
    if not system.DIRECT:
        return {}
    try:
        return json.loads(subprocess.run([sys.executable, "-c", f"import json; from jackfield_agent import {'netif' if system.LINUX else 'macport'} as m; print(json.dumps(m.ethernet_ports()))"],
                                         cwd=AGENT, capture_output=True, text=True, timeout=20).stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


CHECK = """import json
from jackfield_agent import netif
ways = netif.ways_out()
print(json.dumps([p for p in netif.ethernet_ports() if netif.only_way_out(p, ways)]))"""


def obstacles():
    """What would keep this computer's own port from working, for Setup to say before it asks for a password: the ports that are its only
    connection, and what its Linux lacks."""
    if not system.LINUX:
        return {"only": [], "lacks": None}
    try:
        only = json.loads(subprocess.run([sys.executable, "-c", CHECK], cwd=AGENT, capture_output=True, text=True, timeout=20).stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        only = []
    lacks = None
    if not os.path.isdir("/run/systemd/system"):
        lacks = "The direct connection needs systemd and iproute2."
    else:       # the one that agent/install-linux.sh uses
        try:
            version = subprocess.run(["/usr/bin/python3", "-I", "-c", "import sys; print(*sys.version_info[:2])"], capture_output=True, text=True, timeout=20).stdout.split()
        except (OSError, subprocess.SubprocessError):
            version = []
        if not version or tuple(map(int, version)) < (3, 11):
            lacks = "The direct connection needs Python 3.11 or newer as /usr/bin/python3."
    return {"only": only, "lacks": lacks}


class Link:
    def __init__(self, store, on_findings, on_ended):
        self.store, self.on_findings, self.on_ended = store, on_findings, on_ended
        self.state, self.detail, self.cable = "connecting", "", None
        self.host, self.process, self.restarting = "pi", None, threading.Event()
        self.paused = False         # "Stop analyzer" for this Mac: until "Start analyzer" or the next start of the program

    def start(self):
        threading.Thread(target=self._loop, daemon=True).start()

    def restart(self):
        self.restarting.set()
        if self.process:
            self.process.terminate()

    def command(self, name):
        if self.process and self.process.poll() is None and self.state == "online":
            try:
                self.process.stdin.write(json.dumps({"command": name}).encode() + b"\n")
                self.process.stdin.flush()
                return True
            except OSError:
                pass
        return False

    def set_up(self):
        """Whether there is an analyzer to speak of: one that answered before, or that the owner has named or installed."""
        host, get = probe_of(self.store), self.store.setting
        if self.state == "online" or os.environ.get("JACKFIELD_AGENT_COMMAND"):
            return True
        if host == THIS_MAC:
            return os.path.exists(PORT_HELPER)
        return host != PI_HOST or bool(get("reached")) or bool(get(f"cursor {host}"))

    def _set(self, state, detail="", cable=None):
        if (state, detail, cable) != (self.state, self.detail, self.cable):
            with self.store.lock:
                self.state, self.detail, self.cable = state, detail, cable
                self.store.touch()

    def _command(self):
        self.host = probe_of(self.store)
        cursor = self.store.setting(f"cursor {self.host}", {"seq": 0, "epoch": ""})   # each probe has its own
        since, epoch = cursor["seq"], cursor["epoch"]
        epoch = epoch if re.fullmatch(r"[0-9a-f]*", epoch) else ""
        return agent_command(self.store, f"stream --since {int(since)} --epoch {epoch or 'none'}",
                             "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=3")

    def _loop(self):
        pause = 1
        while True:
            started, error = time.time(), ""
            self.restarting.clear()
            here = probe_of(self.store) == THIS_MAC
            if self.paused and here:
                self._set("stopped")
                self.restarting.wait()
                continue
            try:
                error = self._session()
            except FileNotFoundError:
                error = NO_SSH if not here else "The connection closed."
            except (OSError, ValueError, KeyError) as e:
                error = str(e)
            if self.restarting.is_set():
                self._set("connecting")
                pause = 1
                continue
            # Signed in to the Pi, but the service there is not running.
            stopped = error.startswith("cannot reach the agent")
            self._set("stopped" if stopped else "offline", error or "The connection closed.")
            pause = 1 if time.time() - started > 30 else min(pause * 2, 3 if here else 15)       # an adapter is noticed soon
            self.restarting.wait(pause)

    def _session(self):
        epoch = ""
        argv, folder = self._command()
        p = self.process = subprocess.Popen(argv, cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                            stderr=subprocess.PIPE)
        errors = deque(maxlen=20)       # read to the end, since a full pipe would stop the program at the other end
        reader = threading.Thread(target=lambda: errors.extend(e[:4000].decode("utf-8", "replace") for e in p.stderr), daemon=True)
        reader.start()
        # A connection that goes silent (Mac slept, Pi lost power) is dropped by this watchdog.
        heard = [time.time()]

        def watchdog():
            while p.poll() is None:
                if time.time() - heard[0] > 25:
                    p.kill()
                time.sleep(2)
        threading.Thread(target=watchdog, daemon=True).start()
        try:
            for line in p.stdout:
                heard[0] = time.time()
                event = json.loads(line)
                if event["type"] == "hello":
                    epoch = event["epoch"]
                    self._set("online", f"agent {event['version']}", self.cable)
                    if self.host != THIS_MAC and not self.store.setting("reached"):
                        self.store.set_setting("reached", True)
                elif event["type"] == "alive":
                    self._set("online", self.detail, event["session"] if event["connected"] else None)
                else:
                    device = self.store.apply(event, epoch, self.host)
                    if event["type"] == "findings" and device:
                        self.on_findings(device)
                    elif event["type"] == "link_down" and device:
                        self.on_ended(device)
        finally:
            p.kill()
            p.wait()
            reader.join(1)
        lines = [e.strip() for e in errors if e.strip()]
        text = lines[-1] if lines else ""
        return text if self.host == THIS_MAC else explain(text)


NO_SSH = "The program ssh is missing on this Mac. On Windows, add OpenSSH Client under Optional features."


def explain(text):
    if "not found" in text:
        return "The agent is not installed on this Pi yet. Install it in Setup."
    if "Host key verification failed" in text:
        return "This Pi is new to your Mac. Run ssh to it once in Terminal and confirm its key."
    if "Permission denied" in text:
        return "The Pi refused the sign-in. It needs your SSH key (ssh-copy-id)."
    return text


def control(host, action):
    """Starts or stops the service on the Pi. A stopped service starts again when the Pi boots."""
    if action not in ("start", "stop") or not HOST.match(host):
        raise ValueError("Unknown action or host.")
    try:
        p = subprocess.run([system.ssh(), "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", host,
                            f"n=jackfield-agent; systemctl cat $n >/dev/null 2>&1 || n=rpa-agent; sudo -n systemctl {action} $n"],
                           input="", capture_output=True, encoding="utf-8", errors="replace", timeout=30)
    except FileNotFoundError:
        raise ValueError(NO_SSH) from None
    except subprocess.TimeoutExpired:
        raise ValueError("The Pi did not answer in time.") from None
    if p.returncode:
        lines = p.stderr.strip().splitlines()
        raise ValueError(explain(lines[-1]) if lines else f"The Pi could not {action} the service.")


AS_ADMIN = """on run argv
set c to "/bin/sh " & quoted form of (item 1 of argv) & " " & quoted form of (item 2 of argv) & " " & quoted form of (item 3 of argv)
do shell script c with prompt (item 4 of argv) with administrator privileges without altering line endings
end run"""
PROMPTS = {"install": {"en": "Jackfield wants to set up the direct connection, so that it can use the Ethernet port of this Mac.",
                       "uk": "Jackfield хоче налаштувати пряме під’єднання, щоб користуватися портом Ethernet цього Mac."},
           "remove": {"en": "Jackfield wants to remove what it needs for the direct connection from this Mac.",
                      "uk": "Jackfield хоче видалити з цього Mac те, що потрібно для прямого під’єднання."}}


def admin_error(line):
    """The words of a script that macOS ran as administrator, without what osascript puts around them."""
    if "(-128)" in line:
        return "The password dialog was cancelled, so nothing was changed."
    return re.sub(r"^\d+:\d+: execution error: (.*?)( \(-?\d+\))?$", r"\1", line)


# What pkexec ends with when the dialog was closed, and when it could not ask.
PKEXEC = {126: "The password dialog was cancelled, so nothing was changed.",
          127: "Linux could not ask for the administrator password. In the folder of Jackfield, run in a terminal: sudo agent/install-linux.sh"}


class Installer:
    """Puts the agent on a Pi with agent/install.py, or prepares this computer with agent/install-mac.sh or install-linux.sh. Removes both as well."""

    def __init__(self, store, done):
        self.store, self.done, self.job = store, done, None

    def start(self, host, remove=False):
        if host != THIS_MAC and not HOST.match(host):
            raise ValueError("The SSH host is not valid.")
        with self.store.lock:
            if self.job and self.job["running"]:
                raise ValueError("An installation is already running.")
            self.job = {"host": host, "running": True, "ok": None, "remove": remove, "output": ""}
            self.store.touch()
        threading.Thread(target=self._run, args=(host, remove), daemon=True).start()

    def _run(self, host, remove):
        here, action = host == THIS_MAC, "remove" if remove else "install"
        if here and system.LINUX:       # the desktop asks for the password
            argv = ["pkexec", "/bin/sh", str(AGENT / "install-linux.sh"), str(os.getuid()), action]
        elif here:      # macOS asks for the password itself
            argv = ["osascript", "-e", AS_ADMIN, str(AGENT / "install-mac.sh"), str(os.getuid()), action,
                    PROMPTS[action].get(self.store.setting("lang", "en"), PROMPTS[action]["en"])]
        else:
            argv = [sys.executable, str(AGENT / "install.py"), host] + (["remove"] if remove else [])
        ok = False
        try:
            p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
            timer = threading.Timer(300 if here else 120, p.kill)
            timer.start()
            for line in p.stdout:
                self._add(admin_error(line.strip()) if here else explain(line.strip()) if "Permission denied" in line or "Host key" in line else line.strip())
            ok = p.wait() == 0
            timer.cancel()
            if here and system.LINUX:       # which comes with the list of vendors
                if p.returncode in PKEXEC:
                    self._add(PKEXEC[p.returncode])
            elif ok and here and not remove:
                self._vendors()
        except OSError as e:
            self._add(PKEXEC[127] if here and system.LINUX else str(e))
        with self.store.lock:
            self.job.update(running=False, ok=ok)
            self.store.touch()
        if ok:
            self.done(host, remove)

    def _vendors(self):
        """macOS has no list of the makers of network devices. Without one everything else works."""
        file = os.path.join(os.path.dirname(self.store.path), "vendors.hwdb")
        got = subprocess.run(["/usr/bin/curl", "-fsSL", "--max-time", "60", "-o", file + ".new", VENDORS], capture_output=True)
        if got.returncode == 0 and os.path.getsize(file + ".new") > 1 << 20:
            os.replace(file + ".new", file)
            self._add("The list of vendors was downloaded.")
        else:
            self._add("The list of vendors could not be downloaded. Devices are identified without their vendor until you set this up again.")

    def _add(self, line):
        with self.store.lock:
            self.job["output"] = (self.job["output"] + line + "\n")[-4000:]
            self.store.touch()
