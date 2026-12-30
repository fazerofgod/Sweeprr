#!/bin/bash
# The real installer (nas.sh) played against a fake NAS: every command that would leave this Mac (ssh, curl, open…) is
# replaced by a stub, and nas.sh runs from a temporary folder, so neither the NAS nor this project is touched.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
S=$(mktemp -d); export S
trap 'rm -rf "$S"' EXIT
mkdir -p "$S/bin" "$S/app/scripts"
cp "$HERE/nas.sh" "$S/app/scripts/"
stub() { cat > "$S/bin/$1"; chmod +x "$S/bin/$1"; }
bold() { printf '\n\033[1m%s\033[0m\n' "$*"; }
# What the real installation would do at this point, shown in blue.
cat > "$S/say" <<'EOF'
say() { printf '  \033[36m[démo] %s\033[0m\n' "$*" >&2; }
EOF

stub ssh <<'EOF'
#!/bin/bash
. "$S/say"
case "$*" in *"-O exit"*) exit 0 ;; *BatchMode=yes*) echo "Permission denied" >&2; exit 255 ;; esac
cmd="${!#}"
case "$cmd" in *"sudo -S"*|*"sudo -k -S"*) read -r _ ;; esac
case "$cmd" in
  true) say "connexion SSH simulée, n'importe quel mot de passe est accepté" ;;
  *productversion*) printf '%s\n' 7.2.2 x86_64 1026 100 "users administrators" ;;
  *"ls -d /volume"*) printf '/volume1\n/volume2\n' ;;
  *renderD128*) echo 937 ;;
  *"command -v docker"*) if [ -e "$S/docker" ]; then echo /usr/local/bin/docker; fi ;;
  *"install_from_server Plex"*) say "installerait le paquet Plex Media Server"; /bin/sleep ${PAUSE:-2}; touch "$S/plex" ;;
  *"-d /var/packages/Plex"*) exit 1 ;;
  *"services.sh kometa"*) cat > /dev/null; say "écrirait les réglages de Kometa (accès Plex, clé TMDb, sagas)" ;;
  *" run -T"*) say "ferait passer Kometa une première fois"; /bin/sleep ${PAUSE:-2} ;;
  *"services.sh fix"*)
    say "relierait les applications entre elles"; /bin/sleep ${PAUSE:-2}
    for l in "Plex relié, 2 dossier(s) de films et séries" "Prowlarr répond" "Sonarr : 1 dossier(s) repris de Plex" "Sonarr relié à qBittorrent" \
      "Sonarr relié à Prowlarr" "Sonarr connaît maintenant 42 série(s) sur 42, sans rien télécharger" "clé de Sonarr enregistrée dans Sweeprr" \
      "57 saga(s) créée(s) par Kometa"; do
      printf '  \033[32m✓\033[0m %s\n' "$l"
    done ;;
  *install_from_server*) say "installerait le paquet Container Manager"; /bin/sleep ${PAUSE:-2}; touch "$S/docker" ;;
  *"for d in"*) if [ -e "$S/docker" ]; then echo /volume1/docker/sweeprr; fi ;;
  *"df -Pk"*) printf 'head\ndev 1 1 899999999 1%% /volume1\n' ;;
  *" pull "*) say "téléchargerait l'image de Sweeprr"; /bin/sleep ${PAUSE:-2} ;;
  *" up -d"*) say "démarrerait : $(echo "$cmd" | sed 's/.*compose -p \([a-z]*\).*/\1/')"; /bin/sleep ${PAUSE:-1} ;;
  *"tar -xzf"*) cat > /dev/null; say "copierait les fichiers de Sweeprr" ;;
  *"[ -e "*) exit 1 ;;
  *"cat > "*) say "écrirait $(echo "$cmd" | sed "s/.*cat > '\(.*\)'/\1/") :"; sed 's/^/        /' >&2 ;;
esac
EOF
stub nc <<'EOF'
#!/bin/bash
# SSH is off at first, to show that step; no other port is in use.
[ "${!#}" = 22 ] || exit 1
n=$(cat "$S/ssh" 2>/dev/null || echo 0); echo $((n + 1)) > "$S/ssh"
[ "$n" -ge 3 ]
EOF
stub curl <<'EOF'
#!/bin/bash
case "$*" in
  *//192.168.1.50:5000/*) echo SYNO.API.Auth ;;
  *:5000/*) exit 7 ;;
  *:32400/*) [ -e "$S/plex" ] || exit 7; echo '<MediaContainer claimed="0">' ;;
  *"-K -"*) cat > /dev/null; . "$S/say"; say "vérifierait la clé auprès de TMDb" ;;
  *api/scan*) echo '{"scanned":812}' ;;
  *api/setup*) # signed in after a few seconds
    n=$(cat "$S/setup" 2>/dev/null || echo 0); echo $((n + 1)) > "$S/setup"
    if [ "$n" -lt 3 ]; then echo '{"configured":false,"cards":0}'; else echo '{"configured":true,"cards":812}'; fi ;;
esac
EOF
stub open <<'EOF'
#!/bin/bash
. "$S/say"; say "ouvrirait $1 dans ton navigateur"
EOF
printf '#!/bin/sh\necho 192.168.1.10\n' | stub ipconfig
printf '#!/bin/sh\necho "interface: en0"\n' | stub route
printf '#!/bin/sh\n/bin/sleep ${PAUSE:-1}\n' | stub sleep

bold "DÉMO : rien n'est contacté, installé ni modifié"
echo "  Le NAS est inventé (192.168.1.50). C'est le vrai installateur qui te parle, avec les vraies questions."
echo "  N'entre ni ton vrai mot de passe, ni une vraie clé : tape n'importe quoi."
echo "  Les lignes en bleu disent ce que l'installation réelle ferait."

env -u SWEEPRR_SSH_OPTS PATH="$S/bin:$PATH" /bin/bash "$S/app/scripts/nas.sh" install
status=$?

bold "Fin de la démo : rien n'a été modifié"
echo "  Pour la vraie installation, il te faut :"
echo "    □ un NAS Synology Intel ou AMD, avec DSM 7.2 ou plus récent et 3 Go libres"
echo "    □ ce Mac sur le même réseau que le NAS (sinon, l'adresse IP du NAS)"
echo "    □ un compte DSM administrateur et son mot de passe"
echo "    □ SSH activé dans DSM (l'installateur t'y emmène)"
  echo "    □ un compte Plex (gratuit), et tes films et séries dans des dossiers du NAS"
  echo "    □ pour « Chercher plus léger » : un compte chez une source de recherche, à ajouter toi-même dans Prowlarr"
echo "    □ pour la pile Sagas : une clé TMDb gratuite (l'installateur ouvre la page)"
echo "    □ une connexion Internet sur le NAS"
echo "  Container Manager, Plex, Sonarr, Prowlarr, qBittorrent, Radarr et Kometa sont installés et reliés s'ils manquent."
exit $status
