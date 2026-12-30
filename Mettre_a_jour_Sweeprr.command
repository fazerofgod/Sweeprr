#!/bin/bash
# Double-click from Finder: updates Sweeprr on the NAS (keeps settings and choices).
cd "$(dirname "$0")" || exit 1
{ # Read as one block: the download below replaces this very file.
  status=0
  if [ ! -d .git ]; then
    echo "Téléchargement de la dernière version de Sweeprr…"
    new=$(mktemp)
    curl -fsSL -o "$new" https://github.com/fazerofgod/Sweeprr/archive/refs/heads/main.tar.gz \
      && tar -tzf "$new" >/dev/null && tar -xzf "$new" --strip-components 1 -C . \
      || { echo "Téléchargement impossible : vérifie ta connexion Internet, puis relance."; status=1; }
    rm -f "$new"
  fi
  if [ "$status" = 0 ]; then bash scripts/nas.sh update; status=$?; fi
  echo
  read -r -p "Appuie sur Entrée pour fermer cette fenêtre… " _
  exit $status
}
