#!/usr/bin/env python3
"""Installs the agent on a Raspberry Pi over SSH, or removes it. Also used by Setup in the dashboard. Works on macOS and Windows.

    python3 agent/install.py HOST            HOST is an SSH config name or user@address (key sign-in)
    python3 agent/install.py HOST remove
"""
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent

# What runs on the Pi, in its shell.
REMOVE = r'''
for n in jackfield rpa; do      # rpa was the name before the first release
    [ -e /etc/systemd/system/$n-agent.service ] || continue
    sudo -n systemctl disable --now $n-agent
    sudo -n rm -rf /opt/$n /etc/systemd/system/$n-agent.service /usr/local/bin/$n-agent
done
sudo -n systemctl daemon-reload
'''
CHECK = r'''
fail() { echo "$1" >&2; exit 1; }
[ "$(uname -s)" = Linux ] || fail "This is not a Linux system."
command -v systemctl >/dev/null && command -v ip >/dev/null || fail "systemd and iproute2 are needed (Raspberry Pi OS has both)."
python3 -c "import sys; sys.exit(sys.version_info < (3, 11))" 2>/dev/null || fail "Python 3.11 or newer is needed (Raspberry Pi OS 12 or newer)."
sudo -n true 2>/dev/null || fail "sudo asks for a password. The installer needs a user with passwordless sudo."
port=$( (systemctl cat jackfield-agent || systemctl cat rpa-agent) 2>/dev/null | sed -n "s/^ExecStart=.*--port \([^ ]*\).*/\1/p")
if [ -z "$port" ]; then
    for n in /sys/class/net/*; do
        [ -e "$n/device" ] && [ ! -e "$n/wireless" ] && [ ! -e "$n/phy80211" ] && [ "$(cat "$n/type")" = 1 ] || continue
        case ${n##*/} in usb*|wl*) continue;; esac
        port=${n##*/}; break
    done
fi
[ -n "$port" ] || fail "No Ethernet port was found."
# The port is about to leave the normal network, so the Pi must be reachable another way.
mine=$(echo "$SSH_CONNECTION" | cut -d" " -f3)
used=$(ip -o addr show | grep -wF "$mine" | cut -d" " -f2 | head -1)
[ "$used" != "$port" ] || fail "This SSH connection runs over $port itself. Connect the Pi by Wi-Fi first, then try again with its Wi-Fi address."
ip route show default | grep -qv "dev $port " || fail "The Pi has no other connection than $port. Connect it by Wi-Fi first."
echo "$port"'''
INSTALL = r'''
set -eu
tmp=$(mktemp -d); trap "rm -rf $tmp" EXIT; tar -xf - -C "$tmp"
if [ -e /etc/systemd/system/rpa-agent.service ]; then      # the name before the first release: take over its log, remove the rest
    sudo -n systemctl disable --now rpa-agent 2>/dev/null
    [ -e /var/lib/jackfield ] || { [ ! -d /var/lib/rpa ] || sudo -n mv /var/lib/rpa /var/lib/jackfield; }
    sudo -n rm -rf /opt/rpa /etc/systemd/system/rpa-agent.service /usr/local/bin/rpa-agent
fi
sudo -n rm -rf /opt/jackfield; sudo -n mkdir -p /opt/jackfield
sudo -n cp -r "$tmp/jackfield_agent" /opt/jackfield/; sudo -n chown -R root:root /opt/jackfield; sudo -n chmod -R u=rwX,go=rX /opt/jackfield
sed -e "s/@GROUP@/$(id -gn)/" -e "s/@PORT@/@THE_PORT@/" "$tmp/jackfield-agent.service" | sudo -n tee /etc/systemd/system/jackfield-agent.service >/dev/null
printf "#!/bin/sh\ncd /opt/jackfield && exec /usr/bin/python3 -m jackfield_agent \"\$@\"\n" | sudo -n tee /usr/local/bin/jackfield-agent >/dev/null
sudo -n chmod 755 /usr/local/bin/jackfield-agent
sudo -n systemctl daemon-reload; sudo -n systemctl enable jackfield-agent 2>/dev/null; sudo -n systemctl restart jackfield-agent
for n in 1 2 3 4 5 6 7 8 9 10; do
    sleep 1; [ -S /run/jackfield/agent.sock ] && systemctl is-active --quiet jackfield-agent && { echo "The agent is running."; exit 0; }
done
sudo -n journalctl -u jackfield-agent -n 15 --no-pager -o cat >&2; echo "The agent did not start." >&2; exit 1
'''


def remote(host, script, **options):
    options.setdefault("input", b"")        # closed at once. Windows' ssh may wait forever with no input at all
    ssh = shutil.which("ssh") or os.path.expandvars(r"%SystemRoot%\System32\OpenSSH\ssh.exe")
    try:
        return subprocess.run([ssh, "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=5", host, script], **options)
    except FileNotFoundError:
        sys.exit("The program ssh is missing. On Windows, add OpenSSH Client under Optional features.")


def parcel():
    """The agent as a tar file, the same from every system."""
    file = io.BytesIO()
    with tarfile.open(fileobj=file, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for path in [*sorted((HERE / "jackfield_agent").glob("*.py")), HERE / "jackfield-agent.service"]:
            data = path.read_bytes().replace(b"\r\n", b"\n")       # Git may have put in the line ends of Windows
            entry = tarfile.TarInfo(path.relative_to(HERE).as_posix())
            entry.size, entry.mode, entry.mtime = len(data), 0o644, int(path.stat().st_mtime)
            tar.addfile(entry, io.BytesIO(data))
    return file.getvalue()


def say(text):
    print(text, flush=True)


def main():
    if len(sys.argv) not in (2, 3) or sys.argv[2:] not in ([], ["remove"]):
        sys.exit("usage: install.py HOST [remove]")
    host = sys.argv[1]
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.@:-]{0,200}", host):
        sys.exit("Not a valid SSH host.")
    if sys.argv[2:]:
        if code := remote(host, REMOVE).returncode:
            sys.exit(code)
        return say("Removed. The Ethernet port is back in normal use. Findings kept on the Pi: /var/lib/jackfield")
    say(f"Checking {host}")
    found = remote(host, CHECK, stdout=subprocess.PIPE)
    if found.returncode:
        sys.exit(found.returncode)
    port = found.stdout.decode("utf-8", "replace").strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]+", port):
        sys.exit("Unexpected port name.")
    say(f"Installing for port {port}")
    sys.exit(remote(host, INSTALL.replace("@THE_PORT@", port), input=parcel()).returncode)


if __name__ == "__main__":
    main()
