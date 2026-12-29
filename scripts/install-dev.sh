#!/bin/bash
# Installs a development copy of Ancor in ~/Applications.
# The app runs the code straight from this folder: edit, quit, reopen.
set -e
REPO="$(cd "$(dirname "$0")/.." && pwd)"
APP="$HOME/Applications/Ancor.app"
PY="/opt/homebrew/bin/python3"

echo "1/3 Checking Python, Tkinter and rsync…"
[ -x "$PY" ] || { echo "Homebrew Python not found. Install Homebrew first: https://brew.sh"; exit 1; }
"$PY" -c "import tkinter" 2>/dev/null || brew install python-tk
[ -x /opt/homebrew/bin/rsync ] || brew install rsync

echo "2/3 Creating $APP…"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$REPO/resources/Ancor.icns" "$APP/Contents/Resources/Ancor.icns"
cat > "$APP/Contents/MacOS/Ancor" <<LAUNCH
#!/bin/bash
cd "$REPO"
exec "$PY" "$REPO/ancor_app.py"
LAUNCH
chmod +x "$APP/Contents/MacOS/Ancor"
VERSION=$("$PY" -c "import sys; sys.path.insert(0,'$REPO'); import ancor; print(ancor.__version__)")
cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Ancor</string>
  <key>CFBundleDisplayName</key><string>Ancor</string>
  <key>CFBundleIdentifier</key><string>com.wildgateway.ancor.dev</string>
  <key>CFBundleShortVersionString</key><string>$VERSION</string>
  <key>CFBundleVersion</key><string>$VERSION</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleExecutable</key><string>Ancor</string>
  <key>CFBundleIconFile</key><string>Ancor</string>
  <key>NSHighResolutionCapable</key><true/>
</dict>
</plist>
PLIST

echo "3/3 Done: $APP"
open -R "$APP"
