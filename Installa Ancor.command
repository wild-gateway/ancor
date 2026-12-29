#!/bin/bash
# Doppio clic per installare o aggiornare Ancor. / Double-click to install or update Ancor.
cd "$(dirname "$0")"
bash scripts/install.sh
echo ""
read -p "Premi Invio per chiudere / Press Enter to close… "
