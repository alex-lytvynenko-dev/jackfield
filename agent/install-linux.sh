#!/bin/sh
# Prepares this Linux computer for a direct connection, or undoes it. Runs as root; Setup in the dashboard does it for you.
#   sudo agent/install-linux.sh
#   sudo agent/install-linux.sh UID remove
# It installs the analyzer and a socket of systemd. Nothing runs until the control center connects to that. Then the analyzer takes the
# Ethernet port, and the kernel gives it back when the analyzer ends, for whatever reason.
set -eu
PATH=/usr/sbin:/usr/bin:/sbin:/bin; export PATH
uid=${1:-${SUDO_UID:-}} action=${2:-install}
fail() { echo "$1" >&2; exit 1; }

[ "$(uname -s)" = Linux ] || fail "This is not a Linux system."
[ "$(id -u)" = 0 ] || fail "This needs administrator rights: sudo agent/install-linux.sh"
case $uid in ""|0|*[!0-9]*) fail "Unknown user.";; esac
user=$(id -nu "$uid" 2>/dev/null) || fail "Unknown user."
{ [ -d /run/systemd/system ] && command -v ip >/dev/null; } || fail "The direct connection needs systemd and iproute2."
cd "$(dirname "$0")"

stop() { systemctl stop jackfield-port.socket "jackfield-port@*.service" 2>/dev/null || true; }

if [ "$action" = remove ]; then
    stop
    systemctl disable jackfield-port.socket 2>/dev/null || true
    rm -f /etc/systemd/system/jackfield-port.socket /etc/systemd/system/jackfield-port@.service /run/jackfield-port.sock
    rm -rf /opt/jackfield-direct /run/jackfield-direct /var/lib/jackfield-direct
    systemctl daemon-reload
    echo "Removed. The Ethernet port of this computer is back in normal use."
    exit
fi
[ "$action" = install ] || fail "Unknown action."

# The Python of the system, because only root can change it.
/usr/bin/python3 -I -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null ||
    fail "The direct connection needs Python 3.11 or newer as /usr/bin/python3."
stop
rm -rf /opt/jackfield-direct
install -d -o root -g root -m 755 /opt/jackfield-direct /opt/jackfield-direct/jackfield_agent
install -o root -g root -m 644 jackfield_agent/*.py /opt/jackfield-direct/jackfield_agent/
cat > /etc/systemd/system/jackfield-port.socket <<END
[Unit]
Description=Jackfield: lends the Ethernet port to the control center

[Socket]
ListenStream=/run/jackfield-port.sock
SocketUser=$user
SocketMode=0600
Accept=yes
MaxConnections=8

[Install]
WantedBy=sockets.target
END
cat > /etc/systemd/system/jackfield-port@.service <<END
[Unit]
Description=Jackfield: identifies whatever is plugged into the Ethernet port
CollectMode=inactive-or-failed

[Service]
ExecStart=/usr/bin/python3 -m jackfield_agent lend --uid $uid --state /var/lib/jackfield-direct
WorkingDirectory=/opt/jackfield-direct
StandardInput=socket
StandardOutput=journal
StandardError=journal
StateDirectory=jackfield-direct
StateDirectoryMode=0700
RuntimeDirectory=jackfield-direct
RuntimeDirectoryPreserve=yes
# Root only for the network: a private namespace, raw frames and DHCP.
CapabilityBoundingSet=CAP_NET_ADMIN CAP_NET_RAW CAP_NET_BIND_SERVICE CAP_SYS_ADMIN CAP_CHOWN CAP_DAC_OVERRIDE
NoNewPrivileges=yes
ProtectHome=yes
ProtectSystem=full
MemoryMax=200M
TimeoutStopSec=5
END
chmod 644 /etc/systemd/system/jackfield-port.socket /etc/systemd/system/jackfield-port@.service
systemctl daemon-reload
systemctl enable --now jackfield-port.socket 2>/dev/null || fail "The service for the Ethernet port did not start."
echo "The direct connection is ready."
