#!/bin/bash
# Moves Ancor's app, settings and logs to the Trash. Backups are never touched.
STAMP=$(date +%Y-%m-%d\ %H.%M.%S)
N=1
for p in "$HOME/Applications/Ancor.app" "$HOME/Library/Application Support/Ancor" "$HOME/Library/Logs/Ancor"; do
  if [ -e "$p" ]; then
    mv "$p" "$HOME/.Trash/$(basename "$p") $STAMP ($N)" && echo "Moved to Trash: $p"
    N=$((N+1))
  fi
done
echo "Done. The source folder ($(cd "$(dirname "$0")/.." && pwd)) was left in place: delete it yourself if you want."
