#!/bin/sh
# Makes Jackfield.app, the control center as a Mac app, and puts it into the folder Applications of your account.
#   mac/build.sh            builds and installs ~/Applications/Jackfield.app
#   mac/build.sh FOLDER     only builds FOLDER/Jackfield.app
# It needs macOS 13 or later and Apple's Command Line Tools (xcode-select --install).
set -eu
cd "$(dirname "$0")/.."
fail() { echo "$1" >&2; exit 1; }
[ "$(uname -s)" = Darwin ] || fail "This is not a Mac."
[ "$(sw_vers -productVersion | cut -d. -f1)" -ge 13 ] || fail "The app needs macOS 13 or later. Use ./jackfield instead."
xcrun --find swiftc >/dev/null 2>&1 || fail "Apple's Command Line Tools are needed. Install them with: xcode-select --install"

target=${1:-$HOME/Applications}
version=$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' center/jackfield/__init__.py)
step=$(mktemp -d)
trap 'rm -rf "$step"' EXIT
app=$step/Jackfield.app
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources" "$step/Jackfield.iconset"

for arch in ${JACKFIELD_ARCHS:-$(uname -m)}; do
    xcrun swiftc -O -target "$arch-apple-macos13.0" mac/Jackfield.swift -o "$step/part-$arch"
done
lipo -create "$step"/part-* -output "$app/Contents/MacOS/Jackfield"

# The same places as in the repository, because the programs look for each other there.
cp -R center agent LICENSE NOTICE "$app/Contents/Resources/"
find "$app/Contents/Resources" -name __pycache__ -prune -exec rm -rf {} +
for size in 16 32 128 256; do
    sips -z $size $size center/jackfield/static/icon-512.png --out "$step/Jackfield.iconset/icon_${size}x${size}.png" >/dev/null
    sips -z $((size * 2)) $((size * 2)) center/jackfield/static/icon-512.png --out "$step/Jackfield.iconset/icon_${size}x${size}@2x.png" >/dev/null
done
iconutil -c icns "$step/Jackfield.iconset" -o "$app/Contents/Resources/Jackfield.icns"

cat > "$app/Contents/Info.plist" <<END
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>Jackfield</string>
  <key>CFBundleIdentifier</key><string>dev.jackfield.app</string>
  <key>CFBundleExecutable</key><string>Jackfield</string>
  <key>CFBundleIconFile</key><string>Jackfield</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>$version</string>
  <key>CFBundleVersion</key><string>$version</string>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>LSApplicationCategoryType</key><string>public.app-category.utilities</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>CFBundleLocalizations</key><array><string>en</string><string>uk</string></array>
  <key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
  <key>NSHumanReadableCopyright</key><string>Apache License 2.0</string>
</dict></plist>
END
codesign --force --sign - "$app"
codesign --verify --strict "$app"

# The app does not know this folder, so data that an earlier version kept here has to be copied now. The copy here stays.
if [ -z "${1:-}" ] && [ -f data/jackfield.db ] && [ ! -f "$HOME/Library/Application Support/Jackfield/jackfield.db" ]; then
    if curl -s -m 3 -o /dev/null http://localhost:8790/; then fail "Jackfield is running. End it, then run this again, so that your data can be copied."; fi
    (cd center && python3 -B -c "from jackfield import move, system; print('Your data was copied to', system.data_folder()) if move.move('../data', system.data_folder()) else None")
fi

mkdir -p "$target"
if [ -d "$target/Jackfield.app" ]; then
    osascript -e 'tell application id "dev.jackfield.app" to quit' >/dev/null 2>&1 || true
    sleep 1
    rm -rf "$target/Jackfield.app"
fi
ditto "$app" "$target/Jackfield.app"
echo "Done: $target/Jackfield.app"
