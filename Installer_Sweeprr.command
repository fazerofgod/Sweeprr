#!/bin/bash
# Double-click from Finder: installs Sweeprr on a Synology NAS (guided).
cd "$(dirname "$0")"
bash scripts/nas.sh install
status=$?
echo
read -r -p "Appuie sur Entrée pour fermer cette fenêtre… " _
exit $status
