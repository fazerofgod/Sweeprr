#!/bin/bash
# Double-click from Finder: checks the apps Sweeprr relies on, and repairs what is missing if you agree.
cd "$(dirname "$0")"
bash scripts/nas.sh check
status=$?
echo
read -r -p "Appuie sur Entrée pour fermer cette fenêtre… " _
exit $status
