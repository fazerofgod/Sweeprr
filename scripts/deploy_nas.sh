#!/bin/sh
# Copy the committed code to the NAS share; first run also seeds .env and config/ (never overwritten).
set -eu
cd "$(dirname "$0")/.."
DEST="${1:-/Volumes/Web/Sweeprr}"
[ -d "$(dirname "$DEST")" ] || { echo "Share not mounted: $(dirname "$DEST")" >&2; exit 1; }
git diff --quiet HEAD || echo "warning: uncommitted changes are NOT deployed" >&2
mkdir -p "$DEST"
git archive HEAD | tar -x -C "$DEST"
if [ ! -f "$DEST/.env" ]; then
  # Same token, Plex URL as seen from inside the container.
  sed 's|^PLEX_URL=.*|PLEX_URL=http://host.docker.internal:32400|' backend/.env > "$DEST/.env"
  chmod 600 "$DEST/.env"
fi
if [ ! -e "$DEST/config/sweeprr.db" ] && [ -f config/sweeprr.db ]; then
  mkdir -p "$DEST/config"
  # sqlite backup = consistent snapshot even while the local server runs.
  backend/.venv/bin/python -c "import sqlite3,sys; s=sqlite3.connect(sys.argv[1]); d=sqlite3.connect(sys.argv[2]); s.backup(d); d.close()" config/sweeprr.db "$DEST/config/sweeprr.db"
  [ -d config/thumbs ] && cp -R config/thumbs "$DEST/config/"
fi
echo "Deployed $(git rev-parse --short HEAD) to $DEST"
