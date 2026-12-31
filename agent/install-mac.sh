#!/bin/sh
# Prepares this Mac for a direct connection, or undoes it. Runs as root; Setup in the dashboard does it for you.
#   sudo agent/install-mac.sh
#   sudo agent/install-mac.sh UID remove
# It installs one small service (jackfield_agent/macport.py), which lends the Ethernet port to the analyzer while that runs.
set -eu
PATH=/usr/bin:/bin:/usr/sbin:/sbin; export PATH
uid=${1:-${SUDO_UID:-}} action=${2:-install}
name=jackfield.port
program=/Library/PrivilegedHelperTools/$name
plist=/Library/LaunchDaemons/$name.plist
fail() { echo "$1" >&2; exit 1; }

[ "$(uname -s)" = Darwin ] || fail "This is not a Mac."
[ "$(id -u)" = 0 ] || fail "This needs administrator rights: sudo agent/install-mac.sh"
case $uid in ""|0|*[!0-9]*) fail "Unknown user.";; esac
cd "$(dirname "$0")"

stop() {        # the service gives the port back to macOS before it ends
    launchctl bootout system/$name 2>/dev/null || true
    n=0; while launchctl print system/$name >/dev/null 2>&1 && [ $n -lt 30 ]; do sleep 1; n=$((n + 1)); done
}

if [ "$action" = remove ]; then
    stop
    # Only if the service could not do it itself, for example because it was ended by force.
    [ ! -f "$program" ] || /usr/bin/python3 -I "$program" restore
    rm -rf "$program" "$plist" /var/run/jackfield.sock /var/db/jackfield /var/log/$name.log
    echo "Removed. The Ethernet port of this Mac is back in normal use."
    exit
fi
[ "$action" = install ] || fail "Unknown action."

# Apple's Python, because only root can change it. One from Homebrew could be changed by any program of the user.
xcode-select -p >/dev/null 2>&1 && /usr/bin/python3 -I -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null ||
    fail "Apple's Command Line Tools are needed. Install them with: xcode-select --install"
stop
mkdir -p /Library/PrivilegedHelperTools /var/db/jackfield
rm -f "$program"
install -o root -g wheel -m 755 jackfield_agent/macport.py "$program"
rm -f "$plist"
cat > "$plist" <<END
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$name</string>
  <key>ProgramArguments</key><array><string>/usr/bin/python3</string><string>-I</string><string>$program</string><string>$uid</string></array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ExitTimeOut</key><integer>20</integer>
  <key>StandardErrorPath</key><string>/var/log/$name.log</string>
</dict></plist>
END
chown root:wheel "$plist"; chmod 644 "$plist"
launchctl bootstrap system "$plist"
n=0; while [ $n -lt 15 ]; do
    [ -S /var/run/jackfield.sock ] && { echo "The direct connection is ready."; exit 0; }
    sleep 1; n=$((n + 1))
done
tail -5 /var/log/$name.log >&2 2>/dev/null || true
fail "The service for the Ethernet port did not start."
