#!/bin/bash
# Double-click from Finder: rehearses the whole installation on a fake NAS. Nothing is contacted, installed or changed.
cd "$(dirname "$0")"
bash scripts/demo.sh
status=$?
echo
read -r -p "Appuie sur Entrée pour fermer cette fenêtre… " _
exit $status
