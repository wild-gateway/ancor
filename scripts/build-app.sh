#!/bin/bash
# EXPERIMENTAL: builds a standalone dist/Ancor.app with py2app.
# Note: rsync 3 is not bundled yet; the Mac running the app still needs `brew install rsync`.
set -e
cd "$(dirname "$0")/.."
PY="/opt/homebrew/bin/python3"
"$PY" -m venv .venv
.venv/bin/pip install --upgrade pip py2app setuptools
rm -rf build dist
.venv/bin/python setup.py py2app
echo "Built: $(pwd)/dist/Ancor.app"
open -R dist/Ancor.app
