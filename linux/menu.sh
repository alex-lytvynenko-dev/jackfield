#!/bin/sh
# Puts Jackfield into the menu of applications of this account, or takes it out with: linux/menu.sh remove
set -eu
folder=$(cd "$(dirname "$0")/.." && pwd)
entry=${XDG_DATA_HOME:-$HOME/.local/share}/applications/jackfield.desktop
if [ "${1:-}" = remove ]; then
    rm -f "$entry"
    echo "Removed from the menu."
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
Exec="$folder/jackfield"
Icon=$folder/center/jackfield/static/icon-512.png
Terminal=true
Categories=Network;System;
END
echo "Jackfield is in the menu now. Its window in the terminal stays open while it runs; closing that ends it."
