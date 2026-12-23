#!/bin/sh
# Runs tests/linux_net.py on a Pi, all scenarios side by side. Needs no root there and leaves nothing behind.
cd "$(dirname "$0")/.."
tar --no-xattrs --exclude __pycache__ -cf - agent tests | ssh "${1:?usage: tests/on_pi.sh HOST}" 'd=$(mktemp -d /tmp/jackfield-test.XXXX); tar -xf - -C $d; cd $d
for t in fixed dhcp router lan switch; do timeout -k 2 50 unshare -Urn python3 tests/linux_net.py $t >$t.log 2>&1 </dev/null & done; wait
for t in fixed dhcp router lan switch; do echo "== $t"; tail -25 $t.log; done; rm -rf $d'
