#!/bin/sh
# Generate the iPhone/iPad App Store icon from the tracked original artwork.
# macOS sips is provided by the OS; no network or fetched art is needed.
set -eu
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ROOT=$(CDPATH= cd -- "$HERE/../.." && pwd)
SOURCE="$ROOT/docs/images/app_icon.jpg"
DEST="$ROOT/mobile/ios/LaptopWatchMobile/Images.xcassets/AppIcon.appiconset/AppIcon-1024.png"
command -v sips >/dev/null 2>&1 || { echo 'macOS sips required for Apple icon preparation' >&2; exit 1; }
test -s "$SOURCE" || { echo 'Original LaptopWatch artwork missing' >&2; exit 1; }
mkdir -p "$(dirname "$DEST")"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT HUP INT TERM
# Retain JPEG's opaque RGB channels through contain/pad, then convert
# to final PNG. App Store primary icons must not have an alpha channel.
sips -Z 1024 "$SOURCE" --out "$TMP/source.jpg" >/dev/null
sips -p 1024 1024 --padColor F5F5F7 "$TMP/source.jpg" --out "$TMP/padded.jpg" >/dev/null
sips -s format png "$TMP/padded.jpg" --out "$TMP/icon.png" >/dev/null
python3 "$HERE/verify_ios_icon.py" "$TMP/icon.png"
mv -f "$TMP/icon.png" "$DEST"
echo 'Prepared the LaptopWatch iPhone/iPad 1024px opaque application icon.'
