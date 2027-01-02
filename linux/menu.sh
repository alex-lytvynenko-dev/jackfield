#!/bin/sh
# Puts Jackfield into the menu of applications of this account, or takes it out with: linux/menu.sh remove
# From the menu it runs in the background, without a terminal. Setup has the button to quit.
set -eu
folder=$(cd "$(dirname "$0")/.." && pwd)
entry=${XDG_DATA_HOME:-$HOME/.local/share}/applications/jackfield.desktop
unit=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/jackfield.service
if [ "${1:-}" = remove ]; then
    systemctl --user disable --now jackfield.service 2>/dev/null || true
    rm -f "$entry" "$unit"
    systemctl --user daemon-reload 2>/dev/null || true
    echo "Removed from the menu. Jackfield no longer runs in the background or starts at login."
    exit
fi
case $folder in *[!A-Za-z0-9_./\ -]*) echo "The path of the folder has characters that a menu entry cannot hold: $folder" >&2; exit 1;; esac
mkdir -p "$(dirname "$entry")"
cat > "$entry" <<END
[Desktop Entry]
Type=Application
Name=Jackfield
Comment=Network map: see what is at the other end of a cable
Comment[uk]=Карта мережі: дізнайтеся, що на іншому кінці кабелю
Exec="$folder/jackfield" --background
Icon=$folder/center/jackfield/static/icon-512.png
Terminal=false
Categories=Network;System;
END
echo "Jackfield is in the menu now. It runs in the background from there; Setup has the button to quit and the switch to start at login."
