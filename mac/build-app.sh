#!/bin/bash
# Build the drag-and-drop app into ~/Applications.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
app="$HOME/Applications/HWP to PDF.app"
rm -rf "$app"
osacompile -o "$app" "$here/droplet.applescript"
/usr/libexec/PlistBuddy -c "Delete :CFBundleDocumentTypes" "$app/Contents/Info.plist" 2>/dev/null || true
/usr/libexec/PlistBuddy \
  -c "Add :CFBundleDocumentTypes array" \
  -c "Add :CFBundleDocumentTypes:0 dict" \
  -c "Add :CFBundleDocumentTypes:0:CFBundleTypeRole string Viewer" \
  -c "Add :CFBundleDocumentTypes:0:CFBundleTypeExtensions array" \
  -c "Add :CFBundleDocumentTypes:0:CFBundleTypeExtensions:0 string hwp" \
  -c "Add :CFBundleDocumentTypes:0:CFBundleTypeExtensions:1 string hwpx" \
  "$app/Contents/Info.plist"
codesign --force --sign - "$app"  # the plist edit invalidated osacompile's ad-hoc signature
echo "built $app"
