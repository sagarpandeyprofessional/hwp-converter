#!/bin/bash
# Build the HWP to PDF window app (PDF or Word output) and install it into ~/Applications.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
app="$HOME/Applications/HWP to PDF.app"

swift build -c release --package-path "$here/HWPtoPDF"
binary="$(swift build -c release --package-path "$here/HWPtoPDF" --show-bin-path)/HWPtoPDF"

rm -rf "$app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
cp "$binary" "$app/Contents/MacOS/HWPtoPDF"
cp "$here/Info.plist" "$app/Contents/Info.plist"
cp "$here/Resources/AppIcon.icns" "$app/Contents/Resources/AppIcon.icns"
codesign --force --sign - "$app"
echo "built $app"
