#!/bin/bash
# Sweeprr installer / updater for a Synology NAS, run from a Mac (macOS bash 3.2 compatible).
#   scripts/nas.sh install   finds the NAS, checks it, asks only what it cannot guess, then installs
#   scripts/nas.sh update    copies the new version and restarts (keeps .env, settings and choices)
#   scripts/nas.sh check     checks Plex, Sonarr, Prowlarr… and offers to install or link what is missing
#   scripts/nas.sh test      a full first install next to the real one (own folder, port, empty database,
#                            media read-only), removed at the end
# Nothing else is ever deleted on the NAS. The DSM password stays in memory: never in a file nor on a command line.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$(pwd)
CONF="$ROOT/.sweeprr-install.conf"  # remembered answers (no secret), gitignored
MODE="${1:-install}"
IMAGE=ghcr.io/fazerofgod/sweeprr:latest  # same name as in docker-compose.yml
SYNOPKG=/usr/syno/bin/synopkg
PASS=""
PROJECT=sweeprr
[ "$MODE" != test ] || PROJECT=sweeprr-test
ARR_MISSING=""; ARR_DONE=""
ADD_APPS=1  # 0 = do not offer to install the missing apps
PLEX=ok; OPENED=""; TMDB_KEY=""; NO_KOMETA=""

bold() { printf '\n\033[1m%s\033[0m\n' "$*"; }
info() { printf '  %s\n' "$*"; }
ok() { printf '  \033[32m✓\033[0m %s\n' "$*"; }
warn() { printf '  \033[33m!\033[0m %s\n' "$*"; }
die() { printf '\n  \033[31m✗ %s\033[0m\n\n' "$*" >&2; exit 1; }
ask() { # ask VAR "question" "default"
  local answer
  read -r -p "  $2${3:+ [$3]} : " answer
  printf -v "$1" '%s' "${answer:-$3}"
}
ask_pass() { read -r -s -p "  Mot de passe DSM de $NAS_USER (rien ne s'affiche quand tu tapes) : " PASS; echo; }

# ---------------------------------------------------------------- SSH
# One SSH connection for the whole run. The password reaches ssh through SSH_ASKPASS (environment only).
SOCK="/tmp/sweeprr-ssh-$$"
ERR=$(mktemp); ASKPASS=$(mktemp)
printf '#!/bin/sh\nprintf "%%s\\n" "$SWEEPRR_PASS"\n' > "$ASKPASS"; chmod 700 "$ASKPASS"
SSH_AUTH="-o BatchMode=yes"  # keys only, until login() needs the password
# SWEEPRR_SSH_OPTS: extra ssh options, e.g. "-i ~/.ssh/my_key" (advanced, optional).
ssh_pipe() {
  SWEEPRR_PASS="$PASS" SSH_ASKPASS="$ASKPASS" SSH_ASKPASS_REQUIRE=force \
    ssh ${SWEEPRR_SSH_OPTS:-} $SSH_AUTH -o StrictHostKeyChecking=accept-new -o ControlMaster=auto -o ControlPath="$SOCK" \
    -o ControlPersist=15m -o ConnectTimeout=10 -p "$NAS_PORT" "$NAS_USER@$NAS_HOST" "$@"
}
# Default: no stdin, so ssh never swallows the answers typed for the next questions. ssh_pipe when data is sent.
ssh_nas() { ssh_pipe "$@" </dev/null; }
cleanup() { ssh -o ControlPath="$SOCK" -O exit "${NAS_USER:-x}@${NAS_HOST:-x}" 2>/dev/null || true; rm -f "$ERR" "$ASKPASS"; }
trap cleanup EXIT

# root "command" ["folder"]: run it as root on the NAS; the password goes to sudo through stdin.
root() {
  if [ -n "$PASS" ]; then printf '%s\n' "$PASS" | ssh_pipe "cd '${2:-/}' && sudo -S -p '' $1"
  else ssh_nas "cd '${2:-/}' && sudo -n $1"; fi
}
# sudo_ready "command": make sure root() can run it, asking for the password only if needed.
sudo_ready() {
  if root "$1" >/dev/null 2>&1; then return; fi
  for _ in 1 2 3; do
    ask_pass
    if root "$1" >/dev/null 2>&1; then return; fi
    warn "refusé par le NAS"
  done
  die "Droits administrateur refusés pour $NAS_USER : mot de passe incorrect, ou compte non administrateur."
}

port_open() { nc -z -G 3 "$NAS_HOST" "$1" >/dev/null 2>&1; }

find_nas() { # prints the address of every Synology answering on this Mac's /24
  local ip
  ip=$(ipconfig getifaddr "$(route -n get default 2>/dev/null | awk '/interface:/ {print $2}')" 2>/dev/null) || return 0
  # shortcut: default DSM port, same /24 only; anything else is typed by hand.
  seq 1 254 | xargs -P 64 -I{} sh -c 'curl -skL -m 3 "http://$1:5000/webapi/query.cgi?api=SYNO.API.Info&version=1&method=query&query=SYNO.API.Auth" | grep -q SYNO.API.Auth && echo "$1"' _ "${ip%.*}.{}" 2>/dev/null || true
}

choose_nas() {
  local found
  if [ -z "${NAS_HOST:-}" ]; then
    info "Recherche du NAS sur le réseau…"
    found=$(find_nas)
    [ -z "$found" ] || { ok "NAS Synology trouvé :"; echo "$found" | awk '{print "      " NR ". " $0}'; }
    NAS_HOST=$(echo "$found" | head -1)
  fi
  if [ -z "$NAS_HOST" ]; then
    warn "aucun NAS trouvé automatiquement"
    info "Tape son adresse IP, ou juste Entrée pour ouvrir la page Synology qui l'affiche."
    ask NAS_HOST "Adresse du NAS" ""
    if [ -z "$NAS_HOST" ]; then open https://finds.synology.com; ask NAS_HOST "Adresse du NAS" ""; fi
  else
    ask NAS_HOST "Adresse du NAS (Entrée pour garder)" "$NAS_HOST"
    case "$NAS_HOST" in [1-9]) NAS_HOST=$(echo "${found:-}" | sed -n "${NAS_HOST}p") ;; esac
  fi
  case "$NAS_HOST" in ''|-*|*[!A-Za-z0-9._:-]*) die "Adresse du NAS manquante ou invalide." ;; esac
}

wait_ssh() {
  if port_open "$NAS_PORT"; then return; fi
  warn "SSH ne répond pas sur $NAS_HOST : il faut l'activer (le seul réglage à faire à la main)."
  info "J'ouvre DSM dans ton navigateur. Connecte-toi, puis :"
  info "  1. Panneau de configuration > Terminal et SNMP"
  info "  2. coche « Activer le service SSH », puis Appliquer"
  info "J'attends, la suite démarre toute seule… (la page DSM ne s'ouvre pas ? l'adresse est fausse : Ctrl+C et relance)"
  open "http://$NAS_HOST:5000" 2>/dev/null || true
  for _ in $(seq 1 100); do
    if port_open "$NAS_PORT"; then ok "SSH activé"; return; fi
    sleep 3
  done
  ask NAS_PORT "Toujours rien. Port SSH affiché dans DSM" "$NAS_PORT"
  port_open "$NAS_PORT" || die "SSH ne répond pas sur $NAS_HOST:$NAS_PORT."
}

login() {
  local try
  case "$NAS_USER" in ''|-*|*[\'\"\\\$\`]*) die "Compte DSM manquant ou invalide." ;; esac
  wait_ssh
  for try in 0 1 2 3; do  # 0 = SSH key, then three passwords
    if ssh_nas true 2>"$ERR"; then ok "connecté à $NAS_HOST"; return; fi
    if grep -q "Host key verification failed" "$ERR"; then
      die "Le NAS a changé d'identité (réinstallé ?). Si c'est normal : ssh-keygen -R $NAS_HOST dans le Terminal, puis relance."
    fi
    grep -q "Permission denied" "$ERR" || die "Connexion SSH impossible : $(tail -1 "$ERR")"
    [ -z "$PASS" ] || warn "mot de passe refusé"
    [ "$try" = 3 ] || ask_pass
    SSH_AUTH="-o PubkeyAuthentication=no -o NumberOfPasswordPrompts=1"
  done
  die "Connexion refusée pour $NAS_USER. Le compte doit être administrateur dans DSM."
}

# ---------------------------------------------------------------- steps
save_conf() { # everything but the password, for Mettre_a_jour_Sweeprr.command
  cat > "$CONF" <<EOF
NAS_HOST='$NAS_HOST'
NAS_USER='$NAS_USER'
NAS_PORT='$NAS_PORT'
INSTALL_DIR='$INSTALL_DIR'
PORT='$PORT'
DOCKER='$DOCKER'
EOF
}

find_docker() { ssh_nas 'command -v docker || ls /usr/local/bin/docker 2>/dev/null' | head -1 || true; }

install_docker() {
  bold "Installation de Container Manager (1 à 3 min)"
  root "$SYNOPKG install_from_server ContainerManager $1" || true
  DOCKER=$(find_docker)
  if [ -z "$DOCKER" ]; then
    warn "Je n'ai pas pu l'installer. Dans DSM : Centre de paquets > Container Manager > Installer. J'attends…"
    open "http://$NAS_HOST:5000" 2>/dev/null || true
  fi
  for _ in $(seq 1 200); do
    [ -n "$DOCKER" ] || DOCKER=$(find_docker)
    if [ -n "$DOCKER" ] && root "$DOCKER info" >/dev/null 2>&1; then ok "Container Manager est prêt"; return; fi
    sleep 3
  done
  die "Container Manager ne démarre pas : ouvre-le dans DSM, puis relance l'installateur."
}

plex_answers() { curl -fs -m 5 "http://$NAS_HOST:32400/identity" 2>/dev/null; }

find_plex() { # PLEX = ok, stopped, absent (to install) or elsewhere
  if plex_answers >/dev/null; then ok "Plex répond"
  elif [ "$MODE" = test ]; then warn "Plex ne répond pas sur ce NAS"
  elif ssh_nas '[ -d /var/packages/PlexMediaServer ]'; then PLEX=stopped; warn "Plex est installé mais arrêté : je vais le démarrer"
  else PLEX=absent; warn "Plex n'est pas sur ce NAS"; fi
}

setup_plex() { # start or install Plex, then its two steps only the user can do (account, choice of the folders)
  case "$PLEX" in stopped|absent) sudo_ready true ;; esac
  case "$PLEX" in
    stopped) bold "Démarrage de Plex"; root "$SYNOPKG start PlexMediaServer" || true ;;
    absent) bold "Installation de Plex (1 à 3 min)"; root "$SYNOPKG install_from_server PlexMediaServer ${VOLUMES%% *}" || true ;;
    elsewhere) return ;;
  esac
  for _ in $(seq 1 40); do if plex_answers >/dev/null; then break; fi; sleep 3; done
  if ! plex_answers >/dev/null; then
    warn "Plex ne répond toujours pas. Dans DSM : Centre de paquets > Plex Media Server > Installer ou Lancer."
    open "http://$NAS_HOST:5000" 2>/dev/null || true
    read -r -p "  Entrée quand c'est fait : " _ || true
  fi
  case "$(plex_answers || true)" in
    *'claimed="0"'*)
      info "Plex est neuf. J'ouvre sa page dans ton navigateur :"
      info "  1. connecte-toi avec ton compte Plex (gratuit)"
      info "  2. ajoute une bibliothèque Films et une bibliothèque Séries TV, en choisissant tes dossiers"
      info "Un dossier n'apparaît pas ? DSM > Panneau de configuration > Dossier partagé > Modifier > Permissions >"
      info "« Utilisateur interne du système » > PlexMediaServer : Lecture/écriture."
      open "http://$NAS_HOST:32400/web" 2>/dev/null || true
      read -r -p "  Entrée quand tes bibliothèques sont ajoutées : " _ || true ;;
  esac
}

# Sonarr and what it needs, plus Radarr, only when absent. Each one gets its own folder and compose project.
arr_port() { case "$1" in radarr) echo 7878 ;; sonarr) echo 8989 ;; prowlarr) echo 9696 ;; esac; }

find_arr() { # fills ARR_MISSING; $1 = images of every container on the NAS
  local app
  for app in radarr sonarr; do
    if echo "$1" | grep -qi "$app" || port_open "$(arr_port $app)"; then ok "$app déjà installé"
    else ARR_MISSING="$ARR_MISSING $app"; fi
  done
  if echo "$1" | grep -qi kometa; then ok "kometa déjà installé"; else ARR_MISSING="$ARR_MISSING kometa"; fi
  # An existing Sonarr may use other tools: services() looks at its settings before offering these two.
  case "$ARR_MISSING" in *sonarr*) ;; *) return 0 ;; esac
  for app in qbittorrent prowlarr; do
    if echo "$1" | grep -qi "$app"; then ok "$app déjà installé"; else ARR_MISSING=" $app$ARR_MISSING"; fi
  done
}

apps_base() { local base; base=$(docker_share); dirname "${base:-$INSTALL_DIR}"; }

ask_tmdb() { # Kometa reads the sagas on TMDb, which wants a free personal key
  [ -z "$TMDB_KEY" ] || return 0
  [ -z "$NO_KOMETA" ] || return 1
  info "Kometa (pile Sagas) a besoin d'une clé TMDb, gratuite. J'ouvre la page :"
  info "  1. crée un compte ou connecte-toi, puis demande une clé (usage personnel)"
  info "  2. copie la « Clé d'API » : 32 caractères, pas le long « jeton d'accès »"
  open https://www.themoviedb.org/settings/api 2>/dev/null || true
  for _ in 1 2 3; do
    read -r -s -p "  Colle la clé ici (rien ne s'affiche ; Entrée seule pour te passer de Kometa) : " TMDB_KEY || true; echo
    TMDB_KEY=${TMDB_KEY//[^0-9a-zA-Z]/}
    [ -n "$TMDB_KEY" ] || break
    # The address goes through stdin: a key on a command line is visible to the other programs.
    if printf 'url = "https://api.themoviedb.org/3/configuration?api_key=%s"\n' "$TMDB_KEY" | curl -fs -m 15 -o /dev/null -K -; then
      ok "clé TMDb valide"; return 0
    fi
    warn "TMDb refuse cette clé"; TMDB_KEY=""
  done
  NO_KOMETA=1; return 1
}

install_kometa() { # $1 = its folder
  ask_tmdb || { info "Sans Kometa : la pile Sagas restera vide."; return 0; }
  ssh_nas "mkdir -p '$1/config'" || { warn "impossible d'écrire dans $1"; return 0; }
  if ! run_services kometa "$TMDB_KEY"; then
    warn "Kometa n'est pas installé (voir au-dessus). Relie Plex dans Sweeprr, puis lance Verifier_Sweeprr.command."
    NO_KOMETA=1; return 0
  fi
  {
    echo "# Written by Installer_Sweeprr.command. Settings: config/config.yml"
    echo "services:"
    echo "  kometa:"
    echo "    image: kometateam/kometa:latest"
    echo "    user: \"$PUID:$PGID\""
    echo "    environment: {TZ: Europe/Paris, KOMETA_TIMES: \"05:00\"}"
    echo "    extra_hosts: [\"host.docker.internal:host-gateway\"]  # Plex, same address as in Sweeprr"
    echo "    volumes: [\"./config:/config\"]"
    echo "    restart: unless-stopped"
  } | ssh_pipe "cat > '$1/docker-compose.yml'" || { warn "impossible d'écrire dans $1"; return 0; }
  info "Premier passage, il crée tes sagas dans Plex : 2 à 20 min selon le nombre de films…"
  if root "$DOCKER compose -p kometa run -T --rm kometa --run" "$1" >/dev/null 2>"$ERR"; then
    ok "premier passage terminé"; (scan) || true
  else warn "premier passage interrompu ($(tail -1 "$ERR")) : il réessaiera cette nuit à 5 h."; fi
  if root "$DOCKER compose -p kometa up -d" "$1"; then ok "kometa démarré"; ARR_DONE="$ARR_DONE kometa"
  else warn "kometa n'a pas démarré (voir au-dessus)."; fi
}

install_arr() {
  local app port dir base v
  base=$(apps_base)
  for app in $ARR_MISSING; do
    port=$(arr_port "$app"); dir="$base/$app"
    bold "Installation de $app"
    if ssh_nas "[ -e '$dir' ]"; then
      warn "le dossier $dir existe déjà (ancienne installation ?) : je n'y touche pas, $app n'est pas installé."
      continue
    fi
    if [ "$app" = kometa ]; then install_kometa "$dir"; continue; fi
    if [ "$app" = qbittorrent ]; then
      port=8080; while port_open "$port"; do port=$((port + 1)); done
      # Its password is made on the NAS and stays there; same download path as in Sonarr, which mounts every volume.
      ssh_nas "umask 077; mkdir -p '$dir/telechargements' && head -c 18 /dev/urandom | base64 | tr -d '+/=' > '$dir/mot-de-passe.txt'" \
        || { warn "impossible d'écrire dans $dir"; continue; }
    fi
    {
      echo "# Written by Installer_Sweeprr.command. Media volumes at the same paths as on the NAS."
      echo "services:"
      echo "  $app:"
      echo "    image: lscr.io/linuxserver/$app:latest"
      echo "    environment:"
      echo "      PUID: \"$PUID\""
      echo "      PGID: \"$PGID\""
      echo "      UMASK: \"002\""
      echo "      TZ: Europe/Paris"
      if [ "$app" = qbittorrent ]; then echo "      WEBUI_PORT: \"$port\""; fi
      echo "    ports: [\"$port:$port\"]"
      echo "    extra_hosts: [\"host.docker.internal:host-gateway\"]  # how these apps reach each other"
      echo "    volumes:"
      echo "      - ./config:/config"
      case "$app" in
        radarr|sonarr) for v in $VOLUMES; do echo "      - $v:$v"; done ;;
        qbittorrent) echo "      - $dir/telechargements:$dir/telechargements" ;;
      esac
      echo "    restart: unless-stopped"
    } | ssh_pipe "mkdir -p '$dir/config' && cat > '$dir/docker-compose.yml'" || { warn "impossible d'écrire dans $dir"; continue; }
    if root "$DOCKER compose -p $app up -d" "$dir"; then
      for _ in $(seq 1 60); do if curl -s -m 3 -o /dev/null "http://$NAS_HOST:$port/"; then break; fi; sleep 3; done
      ok "$app démarré"; ARR_DONE="$ARR_DONE $app"
    else warn "$app n'a pas démarré (voir au-dessus). Sweeprr marche sans."; fi
  done
}

connect_plex() { # first run: wait for the sign-in and the first reading of the library, the next step needs both
  local url="http://$NAS_HOST:$PORT" s
  s=$(curl -fs -m 5 "$url/api/setup" || true)
  case "$s" in *'"configured":false'*|*'"cards":0'*) ;; *) return 0 ;; esac
  bold "Connexion à Plex"
  info "J'ouvre Sweeprr dans ton navigateur : touche « Se connecter avec Plex », puis laisse-le lire ta médiathèque."
  info "J'attends, la suite démarre toute seule… (Entrée pour passer cette étape)"
  open "$url" 2>/dev/null || true; OPENED=1
  for _ in $(seq 1 600); do
    case "$(curl -fs -m 5 "$url/api/setup" || true)" in
      *'"cards":0'*|*'"configured":false'*|'') ;;
      *) ok "Plex relié, médiathèque lue"; return 0 ;;
    esac
    if read -r -t 3 _; then break; fi
  done
  warn "Plex n'est pas encore relié. Fais-le dans Sweeprr, puis lance Verifier_Sweeprr.command pour finir les réglages."
}

run_services() { # run_services check|fix|kometa ["line for its stdin"]
  local args; args="$PROJECT-sweeprr-1 '$(apps_base)'"
  if [ -n "$PASS" ]; then  # -k: sudo always reads the password, so the second line is always ours
    printf '%s\n' "$PASS" "${2:-}" | ssh_pipe "cd '$INSTALL_DIR' && sudo -k -S -p '' sh scripts/services.sh $1 '$DOCKER' $args"
  else  # sudo may only allow docker
    printf '%s\n' "${2:-}" | ssh_pipe "cd '$INSTALL_DIR' && sh scripts/services.sh $1 'sudo -n $DOCKER' $args"
  fi
}

services() { # are the other apps there, linked and working? Repairs only by adding, and only once agreed.
  local out todo first=check
  bold "Vérification des applications liées"
  [ -z "$ARR_DONE" ] || first=fix  # just accepted
  out=$(run_services $first) || { echo "$out"; warn "vérification impossible (voir au-dessus) : Sweeprr marche quand même."; return 0; }
  echo "$out" | grep -v '^@' || true
  todo=$(echo "$out" | sed -n 's/^@install//p')
  [ -z "$NO_KOMETA" ] || todo=${todo// kometa/}  # already refused, or failed, in this run
  if [ -n "$todo" ] && [ "$ADD_APPS" = 0 ]; then
    info "Absents :$todo. Pour les installer et les relier plus tard : Verifier_Sweeprr.command."
    todo=""
  fi
  if [ -z "$todo" ] && ! echo "$out" | grep -qx '@fix'; then return 0; fi
  echo
  [ -z "$todo" ] || info "À installer :$todo"
  info "Je n'ajoute que ce qui manque : aucun réglage existant n'est modifié."
  read -r -p "  Je m'en occupe ? (O/n) : " r || r=n
  case "$r" in [nN]*) return 0 ;; esac
  if [ -n "$todo" ]; then ARR_MISSING="$todo"; install_arr; fi
  bold "Réglage des applications liées"
  run_services fix | grep -v '^@' || warn "réglage interrompu : relance Verifier_Sweeprr.command."
}

remove_test() { # only ever this folder, made by the test mode
  case "$INSTALL_DIR" in /volume[0-9]*/sweeprr-test) ;; *) die "Dossier de test inattendu : $INSTALL_DIR" ;; esac
  root "$DOCKER compose -p sweeprr-test down" "$INSTALL_DIR" || warn "conteneur de test non arrêté"
  if ! ssh_nas "rm -rf '$INSTALL_DIR'" 2>/dev/null; then  # DSM adds root-owned index folders
    sudo_ready true
    root "rm -rf '$INSTALL_DIR'"
  fi
  ok "installation de test supprimée"
}

docker_share() { ssh_nas 'for d in /volume*/docker; do [ -d "$d" ] && echo "$d/sweeprr" && break; done' || true; }

copy_code() {
  bold "Copie de Sweeprr sur le NAS ($INSTALL_DIR)"
  # Only the source: no dependencies, builds, local database or secrets.
  COPYFILE_DISABLE=1 tar -cz --no-xattrs --no-mac-metadata --exclude .git --exclude node_modules --exclude .venv --exclude dist --exclude __pycache__ \
    --exclude .pytest_cache --exclude config --exclude .env --exclude .DS_Store --exclude '._*' --exclude .sweeprr-install.conf \
    --exclude docker-compose.override.yml --exclude '*.db' --exclude tsconfig.tsbuildinfo . \
    | ssh_pipe "mkdir -p '$INSTALL_DIR/config' && tar -xzf - -C '$INSTALL_DIR'" || die "Copie impossible : vérifie que le dossier $INSTALL_DIR existe et t'appartient."
  ok "fichiers copiés"
}

start() {
  local up="$DOCKER compose -p $PROJECT up -d"
  bold "Téléchargement et démarrage (quelques minutes)"
  # A git checkout is a working copy: build what is here, not the last published version.
  if [ ! -d .git ] && root "$DOCKER pull $IMAGE"; then
    root "$up --no-build" "$INSTALL_DIR" || die "Le démarrage a échoué (voir les messages au-dessus)."
  else
    info "Construction sur le NAS : 10 à 25 min la première fois. Ne ferme pas cette fenêtre."
    root "$up --build" "$INSTALL_DIR" || die "La construction a échoué (voir les messages au-dessus)."
  fi
  info "Attente du démarrage…"
  for _ in $(seq 1 60); do
    if curl -fs -m 3 "http://$NAS_HOST:$PORT/api/health" >/dev/null 2>&1; then ok "Sweeprr répond"; return; fi
    sleep 3
  done
  die "Sweeprr ne répond pas sur http://$NAS_HOST:$PORT. Logs : ssh $NAS_USER@$NAS_HOST puis sudo $DOCKER logs $PROJECT-sweeprr-1"
}

scan() {
  bold "Lecture de la médiathèque Plex (1 à 10 min selon la taille)"
  local out
  out=$(curl -fs -m 1800 -X POST "http://$NAS_HOST:$PORT/api/scan") || die "Le scan a échoué : vérifie la connexion à Plex dans l'app (menu ☰ > Compte et serveur Plex)."
  ok "médiathèque lue : $out"
}

done_msg() {
  bold "C'est prêt 🎉"
  info "Ouvre  http://$NAS_HOST:$PORT  (sur le téléphone : même adresse, ou l'adresse Tailscale du NAS)."
  for app in $ARR_DONE; do
    case "$app" in
      qbittorrent) info "qbittorrent : compte admin, mot de passe dans $(apps_base)/qbittorrent/mot-de-passe.txt" ;;
      kometa) info "kometa : passe chaque nuit à 5 h. Ensuite, relis la médiathèque dans Sweeprr pour voir les nouvelles sagas." ;;
      *) info "$app : http://$NAS_HOST:$(arr_port "$app")  (crée ton compte à la première ouverture)" ;;
    esac
  done
  case "$ARR_DONE" in *prowlarr*) info "Reste à faire : ajouter tes sources dans Prowlarr (Indexers > Add Indexer), avec ton propre compte. Sonarr les reçoit tout seul." ;; esac
  [ "$MODE" = update ] || [ -n "$OPENED" ] || info "Au premier lancement, touche « Se connecter avec Plex » : l'app fait le reste."
  info "iPhone : Safari > Partager > « Sur l'écran d'accueil » pour l'avoir comme une app."
  warn "Pas de mot de passe dans Sweeprr : ne l'ouvre jamais sur Internet (réseau local ou Tailscale seulement)."
  [ -n "$OPENED" ] || open "http://$NAS_HOST:$PORT" 2>/dev/null || true
}

update() {
  copy_code
  start
  read -r -p "  Relire la médiathèque Plex maintenant ? (o/N) : " r
  case "$r" in [oOyY]*) scan ;; esac
  install_arr
  services
  done_msg
}

[ -f "$CONF" ] && . "$CONF"
NAS_PORT="${NAS_PORT:-22}"

nas_ids() { # account ids and volumes, for the files written on the NAS
  PUID=$(ssh_nas 'id -u'); PGID=$(ssh_nas 'id -g')
  VOLUMES=$(ssh_nas 'ls -d /volume[0-9]* 2>/dev/null' | tr '\n' ' ')
}

if [ "$MODE" = check ]; then
  [ -n "${INSTALL_DIR:-}" ] && [ -n "${DOCKER:-}" ] || die "Pas d'installation connue sur ce Mac : lance d'abord Installer_Sweeprr.command."
  bold "Vérification de Sweeprr et de ce qu'il utilise, sur $NAS_HOST"
  login
  sudo_ready "$DOCKER --version"
  ssh_nas "[ -f '$INSTALL_DIR/scripts/services.sh' ]" || die "Version trop ancienne sur le NAS : lance d'abord Mettre_a_jour_Sweeprr.command."
  nas_ids
  if curl -fs -m 5 "http://$NAS_HOST:$PORT/api/health" >/dev/null; then ok "Sweeprr répond"
  else die "Sweeprr ne répond pas : lance Mettre_a_jour_Sweeprr.command pour le redémarrer."; fi
  find_plex
  if [ "$PLEX" = stopped ]; then
    read -r -p "  Démarrer Plex ? (O/n) : " r
    case "$r" in [nN]*) ;; *) setup_plex ;; esac
  fi
  services
  exit 0
fi

if [ "$MODE" = update ]; then
  ADD_APPS=0
  [ -n "${INSTALL_DIR:-}" ] && [ -n "${DOCKER:-}" ] || die "Pas d'installation connue sur ce Mac : lance d'abord Installer_Sweeprr.command."
  bold "Mise à jour de Sweeprr sur $NAS_HOST"
  login
  sudo_ready "$DOCKER --version"
  update
  exit 0
fi

# ---------------------------------------------------------------- install
if [ "$MODE" = test ]; then
  INSTALL_DIR=""
  bold "TEST : installation de Sweeprr sur un NAS Synology"
  info "Une seconde installation, vide, à côté de la vraie. Tes films sont en lecture seule. Tout est supprimé à la fin."
else
  bold "Installation de Sweeprr sur un NAS Synology"
fi
info "Je cherche et j'installe tout ce que je peux ; je ne te demande que le reste."

bold "1/3  Connexion au NAS"
choose_nas
ask NAS_USER "Compte DSM (administrateur)" "${NAS_USER:-$USER}"
login

bold "2/3  Vérification du NAS"
{ read -r DSM; read -r ARCH; read -r PUID; read -r PGID; read -r GROUPS_; } <<EOF || true
$(ssh_nas 'sed -n "s/^productversion=\"\(.*\)\"/\1/p" /etc.defaults/VERSION; uname -m; id -u; id -g; id -Gn')
EOF
case "$DSM" in
  7.[2-9]*|[89].*|[1-9][0-9].*) ok "DSM $DSM" ;;
  *) die "DSM 7.2 minimum (ici : ${DSM:-inconnu}). Panneau de configuration > Mise à jour et restauration." ;;
esac
[ "$ARCH" = x86_64 ] || die "Processeur $ARCH non pris en charge : Sweeprr demande un NAS Intel ou AMD."
case " $GROUPS_ " in *" administrators "*) ok "compte $NAS_USER administrateur" ;; *) die "$NAS_USER n'est pas administrateur : utilise un autre compte DSM." ;; esac
VOLUMES=$(ssh_nas 'ls -d /volume[0-9]* 2>/dev/null' | tr '\n' ' ')
[ -n "$VOLUMES" ] || die "Aucun volume /volumeN trouvé."
ok "volumes : $VOLUMES"
GPU_GID=$(ssh_nas 'stat -c %g /dev/dri/renderD128 2>/dev/null || true')
if [ -n "$GPU_GID" ]; then ok "puce vidéo Intel trouvée : réduction activée"; else warn "pas de puce vidéo : le bouton Réduire sera désactivé, le reste marche"; fi
find_plex

DOCKER=$(find_docker)
EXISTING=""
if [ -n "$DOCKER" ]; then
  ok "Container Manager installé"
  sudo_ready "$DOCKER --version"
  # Sweeprr may live in another folder (other Mac, manual install): update it instead of starting an empty one.
  EXISTING=$(root "$DOCKER ps -a --filter label=com.docker.compose.project=sweeprr --format '{{.Label \"com.docker.compose.project.working_dir\"}}'" | head -1) \
    || die "Docker ne répond pas : ouvre Container Manager dans DSM, puis relance."
  if [ "$MODE" = test ]; then EXISTING=""; fi
  find_arr "$(root "$DOCKER ps -a --format '{{.Image}}'")"
else
  [ "$MODE" != test ] || die "Le mode test demande Container Manager. Ici, lance directement Installer_Sweeprr.command."
  find_arr ""
  warn "Container Manager absent : je vais l'installer"
  sudo_ready true
fi
if [ -n "$EXISTING" ]; then INSTALL_DIR="$EXISTING"
elif [ -z "${INSTALL_DIR:-}" ]; then
  INSTALL_DIR=$(docker_share)
  INSTALL_DIR="${INSTALL_DIR:-${VOLUMES%% *}/docker/sweeprr}"
  if [ "$MODE" = test ]; then
    INSTALL_DIR="${INSTALL_DIR%/*}/sweeprr-test"
    if ssh_nas "[ -e '$INSTALL_DIR' ]"; then info "Un test précédent est resté en place : je le supprime."; remove_test; fi
  fi
fi
VOLUME=$(echo "$INSTALL_DIR" | cut -d/ -f1-2)
FREE=$(ssh_nas "df -Pk '$VOLUME'" | awk 'NR==2 {print int($4/1048576)}')
[ "${FREE:-0}" -ge 3 ] || die "Il reste ${FREE:-0} Go sur $VOLUME : il en faut 3 pour installer Sweeprr."
# A previous .env wins: its port is the one the container will use.
PORT=$(ssh_nas "sed -n 's/^SWEEPRR_PORT=//p' '$INSTALL_DIR/.env' 2>/dev/null" | head -1 || true)
PORT="${PORT:-8484}"
[ "$MODE" != test ] || PORT=8485  # 8484 is the real one
if [ -z "$EXISTING" ]; then
  while port_open "$PORT"; do
    warn "le port $PORT est déjà utilisé sur le NAS"
    ask PORT "Autre port pour Sweeprr" "$((PORT + 1))"
    case "$PORT" in ''|*[!0-9]*) die "Port invalide." ;; esac
  done
fi

bold "3/3  Installation"
if [ -n "$EXISTING" ]; then info "Sweeprr est déjà installé : je le mets à jour, tes réglages et tes choix sont gardés."; fi
info "NAS      $NAS_HOST (compte $NAS_USER)"
info "Dossier  $INSTALL_DIR"
info "Adresse  http://$NAS_HOST:$PORT"
[ -n "$DOCKER" ] || info "Paquet   Container Manager sera installé"
if [ "$MODE" = test ]; then
  [ -z "$ARR_MISSING" ] || info "Absents  $ARR_MISSING : seraient proposés ici, le test ne les installe pas"
  ARR_MISSING=""
fi
if [ "$PLEX" = absent ]; then
  read -r -p "  Installer Plex sur ce NAS ? (O/n, n s'il est sur un autre appareil) : " r
  case "$r" in [nN]*) PLEX=elsewhere; info "Tu indiqueras son adresse dans Sweeprr." ;; esac
fi
if [ -n "$ARR_MISSING" ]; then
  info "Absents  $ARR_MISSING"
  info "Facultatif : Kometa remplit la pile Sagas, les autres servent à « Chercher plus léger »."
  read -r -p "  Les installer et les relier entre eux ? (O/n) : " r
  case "$r" in [nN]*) ARR_MISSING=""; ADD_APPS=0 ;; esac
  case "$ARR_MISSING" in *kometa*) ask_tmdb || { ARR_MISSING=${ARR_MISSING// kometa/}; info "Sans Kometa : la pile Sagas restera vide."; } ;; esac
fi
read -r -p "  On y va ? (O/n) : " r
case "$r" in [nN]*) die "Annulé : rien n'a été modifié sur le NAS." ;; esac

if [ -n "$EXISTING" ]; then
  save_conf
  [ "$PLEX" = ok ] || setup_plex
  MODE=update
  update
  exit 0
fi
if [ -z "$DOCKER" ]; then
  install_docker "${VOLUMES%% *}"
  SHARE=$(docker_share)
  [ -z "$SHARE" ] || INSTALL_DIR="$SHARE"
fi
[ "$MODE" = test ] || { save_conf; setup_plex; }
copy_code
if ssh_nas "[ ! -e '$INSTALL_DIR/.env' ]"; then
  # No Plex token here: the app gets it with "Se connecter avec Plex".
  printf 'PLEX_URL=http://host.docker.internal:32400\nPLEX_TOKEN=\nPUID=%s\nPGID=%s\nSWEEPRR_PORT=%s\n' "$PUID" "$PGID" "$PORT" \
    | ssh_pipe "umask 077 && cat > '$INSTALL_DIR/.env'"
  ok "réglages écrits ($INSTALL_DIR/.env)"
fi
{
  echo "# Written by Installer_Sweeprr.command for this NAS. Media volumes at the same paths as Plex sees them."
  echo "services:"
  echo "  sweeprr:"
  echo "    volumes:"
  RO=""; if [ "$MODE" = test ]; then RO=":ro"; GPU_GID=""; fi
  for v in $VOLUMES; do echo "      - $v:$v$RO"; done
  echo "    environment:"
  echo "      SWEEPRR_VOLUMES: $(echo $VOLUMES | tr ' ' ',')"
  if [ -n "$GPU_GID" ]; then
    echo "      SWEEPRR_ENCODE: \"1\""
    echo "    devices:"
    echo "      - /dev/dri:/dev/dri"
    echo "    group_add:"
    echo "      - \"$GPU_GID\""
  fi
} | ssh_pipe "cat > '$INSTALL_DIR/docker-compose.override.yml'"
ok "volumes et puce vidéo configurés"
start
if [ "$MODE" != test ]; then
  connect_plex  # first: Kometa needs the Plex access
  install_arr
  services
fi
done_msg
if [ "$MODE" = test ]; then
  echo
  read -r -p "  Regarde, essaie… puis appuie sur Entrée ici pour supprimer l'installation de test : " _ || true
  remove_test
fi
