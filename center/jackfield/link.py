"""Keeps an SSH connection to the Pi and stores what comes through it."""
import json
import os
import re
import shlex
import subprocess
import threading
import time
from pathlib import Path

PI_HOST = "raspberrypi.local"       # the name a new Raspberry Pi has; Setup changes it
INSTALL = Path(__file__).parents[2] / "agent" / "install.sh"
HOST = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.@:-]{0,200}$")


def on_pi(arguments):
    """The command that runs the agent. Before the first release it was called rpa-agent; installing it again renames it."""
    return f"command -v jackfield-agent >/dev/null && exec jackfield-agent {arguments}; exec rpa-agent {arguments}"


class Link:
    def __init__(self, store, on_findings, on_ended):
        self.store, self.on_findings, self.on_ended = store, on_findings, on_ended
        self.state, self.detail, self.cable = "connecting", "", None
        self.host, self.process, self.restarting = "pi", None, threading.Event()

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

    def _set(self, state, detail="", cable=None):
        if (state, detail, cable) != (self.state, self.detail, self.cable):
            with self.store.lock:
                self.state, self.detail, self.cable = state, detail, cable
                self.store.touch()

    def _argv(self):
        host = self.host = self.store.setting("pi_host", PI_HOST)
        cursor = self.store.setting(f"cursor {host}", {"seq": 0, "epoch": ""})   # each Pi has its own
        since, epoch = cursor["seq"], cursor["epoch"]
        epoch = epoch if re.fullmatch(r"[0-9a-f]*", epoch) else ""
        remote = f"stream --since {int(since)} --epoch {epoch or 'none'}"
        if test := os.environ.get("JACKFIELD_AGENT_COMMAND"):
            return shlex.split(test) + remote.split()
        if not HOST.match(host):
            raise OSError("The SSH host in Setup is not valid.")
        return ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "-o", "ServerAliveInterval=5",
                "-o", "ServerAliveCountMax=3", "-o", "ForwardAgent=no", host, on_pi(remote)]

    def _loop(self):
        pause = 1
        while True:
            started, error = time.time(), ""
            self.restarting.clear()
            try:
                error = self._session()
            except (OSError, ValueError, KeyError) as e:
                error = str(e)
            if self.restarting.is_set():
                self._set("connecting")
                pause = 1
                continue
            # Signed in to the Pi, but the service there is not running.
            stopped = error.startswith("cannot reach the agent")
            self._set("stopped" if stopped else "offline", error or "The connection closed.")
            pause = 1 if time.time() - started > 30 else min(pause * 2, 15)
            self.restarting.wait(pause)

    def _session(self):
        epoch = ""
        p = self.process = subprocess.Popen(self._argv(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                            stderr=subprocess.PIPE)
        errors = []
        reader = threading.Thread(target=lambda: errors.extend(p.stderr.read(4000).decode("utf-8", "replace").split("\n")),
                                  daemon=True)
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
        return explain(text)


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
        p = subprocess.run(["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", host,
                            f"n=jackfield-agent; systemctl cat $n >/dev/null 2>&1 || n=rpa-agent; sudo -n systemctl {action} $n"],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired:
        raise ValueError("The Pi did not answer in time.") from None
    if p.returncode:
        lines = p.stderr.strip().splitlines()
        raise ValueError(explain(lines[-1]) if lines else f"The Pi could not {action} the service.")


class Installer:
    """Puts the agent on a Pi, or removes it, with agent/install.sh."""

    def __init__(self, store, done):
        self.store, self.done, self.job = store, done, None

    def start(self, host, remove=False):
        if not HOST.match(host):
            raise ValueError("The SSH host is not valid.")
        with self.store.lock:
            if self.job and self.job["running"]:
                raise ValueError("An installation is already running.")
            self.job = {"host": host, "running": True, "ok": None, "remove": remove, "output": ""}
            self.store.touch()
        threading.Thread(target=self._run, args=(host, remove), daemon=True).start()

    def _run(self, host, remove):
        argv = ["sh", str(INSTALL), host] + (["remove"] if remove else [])
        ok = False
        try:
            p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            timer = threading.Timer(120, p.kill)
            timer.start()
            for line in p.stdout:
                self._add(explain(line.strip()) if "Permission denied" in line or "Host key" in line else line.strip())
            ok = p.wait() == 0
            timer.cancel()
        except OSError as e:
            self._add(str(e))
        with self.store.lock:
            self.job.update(running=False, ok=ok)
            self.store.touch()
        if ok:
            self.done(host, remove)

    def _add(self, line):
        with self.store.lock:
            self.job["output"] = (self.job["output"] + line + "\n")[-4000:]
            self.store.touch()
