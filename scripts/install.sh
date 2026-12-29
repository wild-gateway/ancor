#!/bin/bash
# Installs (or updates) Ancor in /Applications. Run it from the unzipped download.
# The app is self-contained: after installing, the downloaded folder can be deleted.
set -e
SRC="$(cd "$(dirname "$0")/.." && pwd)"
PY="/opt/homebrew/bin/python3"
APP="/Applications/Ancor.app"
OLD_DEV="$HOME/Applications/Ancor.app"

say() { printf "\n\033[1m%s\033[0m\n" "$1"; }

say "⚓  Ancor — installazione / installation"

# 1. Homebrew + tools
if ! command -v brew >/dev/null 2>&1 && [ ! -x /opt/homebrew/bin/brew ]; then
  say "Serve Homebrew / Homebrew is required: https://brew.sh"
  echo "Installalo, poi rilancia questo installer. / Install it, then run this installer again."
  exit 1
fi
BREW="$(command -v brew || echo /opt/homebrew/bin/brew)"
say "1/4 Controllo Python, Tkinter e rsync… / Checking Python, Tkinter and rsync…"
[ -x "$PY" ] || "$BREW" install python
"$PY" -c "import tkinter" 2>/dev/null || "$BREW" install python-tk
[ -x /opt/homebrew/bin/rsync ] || "$BREW" install rsync

# 2. Close a running Ancor
say "2/4 Chiudo Ancor se è aperto… / Closing Ancor if running…"
pkill -f "Ancor.app/Contents/Resources/app/ancor_app.py" 2>/dev/null || true
pkill -f "Projects/ancor/ancor_app.py" 2>/dev/null || true
sleep 1

# 3. Build the app
say "3/4 Installo in Applicazioni… / Installing into Applications…"
if ! touch /Applications/.ancor-write-test 2>/dev/null; then
  APP="$HOME/Applications/Ancor.app"
  mkdir -p "$HOME/Applications"
  echo "Nessun permesso su /Applications: installo in $APP / No permission, installing in $APP"
else
  rm -f /Applications/.ancor-write-test
fi
TMP="$(mktemp -d)/Ancor.app"
mkdir -p "$TMP/Contents/MacOS" "$TMP/Contents/Resources/app"
cp -R "$SRC/ancor" "$SRC/ancor_app.py" "$TMP/Contents/Resources/app/"
find "$TMP" -name "__pycache__" -prune -exec rm -rf {} \;
cp "$SRC/resources/Ancor.icns" "$TMP/Contents/Resources/Ancor.icns"
cat > "$TMP/Contents/MacOS/Ancor" <<'LAUNCH'
#!/bin/bash
HERE="$(cd "$(dirname "$0")/../Resources/app" && pwd)"
cd "$HERE"
exec /opt/homebrew/bin/python3 "$HERE/ancor_app.py"
LAUNCH
chmod +x "$TMP/Contents/MacOS/Ancor"
VERSION=$("$PY" -c "import sys; sys.path.insert(0,'$SRC'); import ancor; print(ancor.__version__)")
cat > "$TMP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Ancor</string>
  <key>CFBundleDisplayName</key><string>Ancor</string>
  <key>CFBundleIdentifier</key><string>com.wildgateway.ancor</string>
  <key>CFBundleShortVersionString</key><string>$VERSION</string>
  <key>CFBundleVersion</key><string>$VERSION</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleExecutable</key><string>Ancor</string>
  <key>CFBundleIconFile</key><string>Ancor</string>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>NSHighResolutionCapable</key><true/>
</dict>
</plist>
PLIST
xattr -cr "$TMP" 2>/dev/null || true
rm -rf "$APP"
mv "$TMP" "$APP"
# Old development install in ~/Applications is no longer needed
[ "$APP" != "$OLD_DEV" ] && [ -d "$OLD_DEV" ] && rm -rf "$OLD_DEV"
touch "$APP"

# 4. Done
say "4/4 Fatto! Ancor $VERSION è in $APP / Done!"
echo "Le tue impostazioni e la cronologia sono state mantenute. / Your settings and history were kept."
echo "Puoi cancellare la cartella scaricata. / You can delete the downloaded folder."
open "$APP"
