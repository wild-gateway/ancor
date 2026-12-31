#!/bin/bash
# Builds the public release: dist/Ancor-<version>.dmg
#   - rsync compiled from the official sources (no Homebrew needed by users)
#   - Python + Tk bundled with PyInstaller (a real .app)
#   - signed (Developer ID if available, otherwise ad-hoc) and packed in a .dmg
#
# Run on a Mac with the Xcode Command Line Tools:   bash scripts/build-release.sh
# Optional, for a fully trusted release:
#   DEVELOPER_ID="Developer ID Application: Your Name (TEAMID)"  NOTARY_PROFILE="ancor-notary"
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
BUILD="$ROOT/build/release"
DIST="$ROOT/dist"
step() { printf "\n\033[1m⚓ %s\033[0m\n" "$1"; }

VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' ancor/__init__.py)
step "Ancor $VERSION — release build"
xcode-select -p >/dev/null 2>&1 || { echo "Install the Xcode Command Line Tools first: xcode-select --install"; exit 1; }
rm -rf "$BUILD" && mkdir -p "$BUILD" "$DIST"

# --- 1. Python ----------------------------------------------------------------
# python.org's Python is preferred: the app then runs on older macOS versions too.
PY=""
for c in /Library/Frameworks/Python.framework/Versions/3.1[0-9]/bin/python3 /opt/homebrew/bin/python3; do
  if [ -x "$c" ] && "$c" -c "import tkinter" 2>/dev/null; then PY="$c"; break; fi
done
[ -n "$PY" ] || { echo "No Python with Tkinter found. Install it from https://www.python.org/downloads/macos/"; exit 1; }
case "$PY" in /opt/homebrew/*) echo "Note: using Homebrew Python — the app will need this macOS version or newer.";; esac
step "1/5 Python: $PY ($("$PY" --version))"
"$PY" -m venv "$BUILD/venv"
"$BUILD/venv/bin/pip" install --quiet --upgrade pip pyinstaller

# --- 2. rsync from source --------------------------------------------------------
RSYNC_VERSION="${RSYNC_VERSION:-$( (/opt/homebrew/bin/rsync --version 2>/dev/null || true) | head -1 | awk '{for (i = 1; i < NF; i++) if ($i == "version") { sub(/^v/, "", $(i+1)); print $(i+1); exit }}')}"
RSYNC_VERSION="${RSYNC_VERSION:-3.4.1}"
step "2/5 Building rsync $RSYNC_VERSION from the official sources"
cd "$BUILD"
curl -fsSL -o rsync.tar.gz "https://download.samba.org/pub/rsync/src/rsync-$RSYNC_VERSION.tar.gz"
tar xzf rsync.tar.gz
cd "rsync-$RSYNC_VERSION"
export MACOSX_DEPLOYMENT_TARGET=13.0
if ! env -u CPPFLAGS -u LDFLAGS ./configure --disable-openssl --disable-xxhash --disable-zstd \
     --disable-lz4 --disable-md2man --disable-idn --with-included-popt --with-included-zlib > "$BUILD/rsync-configure.log" 2>&1; then
  echo "rsync configure failed. Last lines of $BUILD/rsync-configure.log:"; tail -25 "$BUILD/rsync-configure.log"; exit 1
fi
if ! make -j"$(sysctl -n hw.ncpu)" > "$BUILD/rsync-make.log" 2>&1; then
  echo "rsync build failed. Last lines of $BUILD/rsync-make.log:"; tail -25 "$BUILD/rsync-make.log"; exit 1
fi
if otool -L rsync | grep -q "/opt/homebrew\|/usr/local"; then
  echo "rsync links to Homebrew libraries, refusing to bundle it:"; otool -L rsync; exit 1
fi
mkdir -p "$BUILD/bin" && cp rsync "$BUILD/bin/rsync" && cp COPYING "$BUILD/bin/rsync-COPYING.txt"
"$BUILD/bin/rsync" --version | head -1
cd "$ROOT"

# --- 3. The .app -------------------------------------------------------------
step "3/5 Building Ancor.app"
"$BUILD/venv/bin/pyinstaller" --noconfirm --clean --windowed --name Ancor \
  --icon "$ROOT/resources/Ancor.icns" --osx-bundle-identifier com.wildgateway.ancor \
  --add-binary "$BUILD/bin/rsync:ancor/bin" --add-data "$BUILD/bin/rsync-COPYING.txt:ancor/bin" --add-data "$ROOT/ancor/icon-64.png:ancor" \
  --distpath "$BUILD/dist" --workpath "$BUILD/work" --specpath "$BUILD" "$ROOT/ancor_app.py"
APP="$BUILD/dist/Ancor.app"
PL="$APP/Contents/Info.plist"
plutil -replace CFBundleShortVersionString -string "$VERSION" "$PL"
plutil -replace CFBundleVersion -string "$VERSION" "$PL"
plutil -replace CFBundleDisplayName -string "Ancor" "$PL"
plutil -replace LSMinimumSystemVersion -string "13.0" "$PL"
# Ancor is drawn in light colours: keep the native parts (menus, lists, title bar) light too
plutil -replace NSRequiresAquaSystemAppearance -bool YES "$PL"
plutil -replace NSHumanReadableCopyright -string "MIT License — Wild Gateway. Includes rsync (GPLv3)." "$PL"

# --- 4. Signing --------------------------------------------------------------
if [ -n "${DEVELOPER_ID:-}" ]; then
  step "4/5 Signing with $DEVELOPER_ID"
  codesign --force --deep --options runtime --timestamp --sign "$DEVELOPER_ID" "$APP"
else
  step "4/5 Ad-hoc signing (no Developer ID: users will need 'Open Anyway' the first time)"
  codesign --force --deep --sign - "$APP"
fi
codesign --verify --deep --strict "$APP"

# --- 5. The .dmg -------------------------------------------------------------
step "5/5 Creating the .dmg"
STAGE="$BUILD/dmg"
rm -rf "$STAGE" && mkdir -p "$STAGE"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
DMG="$DIST/Ancor-$VERSION.dmg"
rm -f "$DMG"
hdiutil create -quiet -volname "Ancor $VERSION" -srcfolder "$STAGE" -ov -format UDZO "$DMG"
if [ -n "${DEVELOPER_ID:-}" ]; then
  codesign --force --timestamp --sign "$DEVELOPER_ID" "$DMG"
  if [ -n "${NOTARY_PROFILE:-}" ]; then
    xcrun notarytool submit "$DMG" --keychain-profile "$NOTARY_PROFILE" --wait
    xcrun stapler staple "$DMG"
  fi
fi

step "Done: $DMG ($(du -h "$DMG" | cut -f1))"
open -R "$DMG"
