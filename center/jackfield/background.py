"""On Linux: running without a terminal, as a service of this account in systemd, and starting at login. The Mac app does this on a Mac."""
import contextlib
import os
import socket
import subprocess
import time
from pathlib import Path

from . import system

PROGRAM = Path(__file__).parents[2] / "jackfield"
NAME = "jackfield.service"


def folder():
    return Path(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "systemd", "user")


def systemctl(*arguments):
    """Whether it worked, and what it said."""
    try:
        p = subprocess.run(["systemctl", "--user", *arguments], capture_output=True, text=True, timeout=30)
        return p.returncode == 0, (p.stdout + p.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)


def offered():
    return system.LINUX and systemctl("show-environment")[0]


def at_login():
    """None where it is not offered."""
    return systemctl("is-enabled", NAME)[0] if offered() else None


def quoted(path):
    """For a line of systemd."""
    return '"' + str(path).replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%").replace("$", "$$") + '"'


def write():
    """Each time anew, since the folder of the program may have moved."""
    folder().mkdir(parents=True, exist_ok=True)
    (folder() / NAME).write_text(f"""[Unit]
Description=Jackfield, the control center

[Service]
ExecStart=/bin/sh {quoted(PROGRAM)} --no-browser
Environment=PYTHONUNBUFFERED=1 JACKFIELD_APP=1
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
""", encoding="utf-8")
    systemctl("daemon-reload")


def start_at_login(on):
    if not offered():
        raise ValueError("This needs systemd.")
    write()
    done, said = systemctl("enable" if on else "disable", NAME)
    if not done:
        raise ValueError(said or "This needs systemd.")


def answers(port):
    with contextlib.suppress(OSError), socket.create_connection(("127.0.0.1", port), 1):
        return True
    return False


def start(port):
    """Whether it runs in the background now."""
    if answers(port):
        return True
    if not offered():
        return False
    write()
    systemctl("reset-failed", NAME)
    if not systemctl("start", NAME)[0]:
        return False
    end = time.time() + 20
    while not answers(port) and time.time() < end:
        time.sleep(0.2)
    return answers(port)
