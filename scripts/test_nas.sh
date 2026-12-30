#!/bin/bash
# Self-check of nas.sh against a fake NAS (stubbed ssh, curl, nc…): no network, nothing installed. Run: scripts/test_nas.sh
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
mkdir "$TMP/bin"
stub() { cat > "$TMP/bin/$1"; chmod +x "$TMP/bin/$1"; }

stub ssh <<'EOF'
#!/bin/bash
# $S = state folder of the scenario; every remote command is logged there.
case "$*" in *"-O exit"*) exit 0 ;; esac
echo "$*" >> "$S/log"
deny() { echo "x@nas: Permission denied (publickey,password)." >&2; exit 255; }
case "$*" in *BatchMode=yes*) deny ;; esac
[ "$("$SSH_ASKPASS")" = "good pass" ] || deny
cmd="${!#}"
case "$cmd" in *"sudo -S"*|*"sudo -k -S"*) read -r p; [ "$p" = "good pass" ] || exit 1 ;; esac
case "$cmd" in
  *productversion*) printf '%s\n' 7.2.1 "${ARCH:-x86_64}" 1026 100 "users administrators" ;;
  *"ls -d /volume"*) printf '/volume1\n/volume2\n' ;;
  *renderD128*) echo 937 ;;
  *"command -v docker"*) if [ -e "$S/docker" ]; then echo /usr/local/bin/docker; fi ;;
  *"install_from_server Plex"*) touch "$S/plex" ;;
  *install_from_server*) touch "$S/docker" ;;
  *"-d /var/packages/Plex"*) exit 1 ;;
  *"services.sh check"*) if [ -n "${BROKEN:-}" ]; then printf '  ! chain broken\n@install kometa qbittorrent\n@fix\n'; fi ;;
  *"services.sh kometa"*) cat > "$S/kometa-stdin" ;;
  *"for d in"*) if [ -e "$S/docker" ]; then echo /volume1/docker/sweeprr; fi ;;
  *"{{.Image}}"*) echo "${IMAGES:-}" ;;
  *" ps -a "*) echo "${RUNNING_IN:-}" ;;
  *"df -Pk"*) printf 'head\ndev 1 1 99999999 1%% /volume1\n' ;;
  *" pull "*) [ -z "${NOPULL:-}" ] ;;
  *"tar -xzf"*) cat > /dev/null; touch "$S/copied" ;;
  *"[ -e "*) exit 1 ;;
  *"docker-compose.yml'") cat > "$S/arr-$(echo "$cmd" | sed "s/.*docker\/\([a-z]*\)\/docker-compose.*/\1/")" ;;
  *"override.yml'") cat > "$S/override" ;;
  *"/.env'") cat > "$S/env" ;;
esac
EOF
stub nc <<'EOF'
#!/bin/bash
# SSH opens at the second try; 8484 is taken when $TAKEN is set.
port="${!#}"
if [ "$port" = 22 ]; then [ -e "$S/ssh" ] || { touch "$S/ssh"; exit 1; }; else [ "$port" = "${TAKEN:-}" ]; fi
EOF
stub curl <<'EOF'
#!/bin/bash
case "$*" in
  *//10.0.0.7:5000/*) echo SYNO.API.Auth ;;
  *:5000/*) exit 7 ;;
  *:32400/*) if [ -n "${NOPLEX:-}" ] && [ ! -e "$S/plex" ]; then exit 7; fi; echo '<MediaContainer claimed="0">' ;;
  *"-K -"*) grep -q "api_key=goodkey\"" ;;
  *api/setup*) # signed in at the third look
    echo x >> "$S/setup"
    if [ "$(wc -l < "$S/setup")" -lt 3 ]; then echo '{"configured":false,"url":"","cards":0}'; else echo '{"configured":true,"url":"","cards":12}'; fi ;;
esac
EOF
printf '#!/bin/sh\necho 10.0.0.5\n' | stub ipconfig
printf '#!/bin/sh\necho "interface: en0"\n' | stub route
for c in sleep open; do printf '#!/bin/sh\n' | stub $c; done

run() { # run NAME "answers" [VAR=value…]: exit code in code, output in out
  local d="$TMP/$1" answers="$2"; shift 2
  mkdir -p "$d/scripts"; cp "$HERE/nas.sh" "$d/scripts/"
  for v in "$@"; do case "$v" in DOCKER=1) touch "$d/docker" ;; GIT=1) mkdir "$d/.git" ;; CONF=1) printf "$KNOWN" > "$d/.sweeprr-install.conf" ;; esac; done
  printf "$answers" | env -u SWEEPRR_SSH_OPTS "$@" S="$d" PATH="$TMP/bin:$PATH" /bin/bash "$d/scripts/nas.sh" "${MODE_:-install}" > "$d/out" 2>&1
  echo $? > "$d/code"
}
KNOWN="NAS_HOST=10.0.0.7\nNAS_USER=me\nINSTALL_DIR=/volume1/docker/sweeprr\nPORT=8484\nDOCKER=/usr/local/bin/docker\n"
# Answers: address, account, password(s), then port / Plex / other apps / TMDb key / confirmation / Plex libraries added / sign-in waits / rescan.
run fresh '\nme\nbad\ngood pass\n8485\n\nbadkey\n goodkey\n\n\n' TAKEN=8484 &
run noplex '\nme\ngood pass\n\nn\n\n\n' NOPLEX=1 DOCKER=1 &
run elsewhere '\nme\ngood pass\nn\nn\n\n' NOPLEX=1 DOCKER=1 &
MODE_=check run repair 'good pass\n\ngoodkey\n' DOCKER=1 CONF=1 BROKEN=1 &
MODE_=check run refuse 'good pass\nn\n' DOCKER=1 CONF=1 BROKEN=1 &
MODE_=update run quiet 'good pass\nn\nn\n' DOCKER=1 CONF=1 BROKEN=1 &
run nopull '\nme\ngood pass\nn\n\n' DOCKER=1 NOPULL=1 &
run git '\nme\ngood pass\n\n\n\n' DOCKER=1 GIT=1 IMAGES=lscr.io/linuxserver/radarr &
run existing '1\nme\ngood pass\n\nn\n' DOCKER=1 RUNNING_IN=/volume2/Web/Sweeprr IMAGES='radarr sonarr kometa' &
MODE_=test run test '\nme\ngood pass\n\n\n' DOCKER=1 RUNNING_IN=/volume2/Web/Sweeprr &
run cancel '\nme\ngood pass\nn\nn\n' DOCKER=1 &
run arm '\nme\ngood pass\n' ARCH=aarch64 &
run badpass '\nme\na\nb\nc\n' &
(mkdir "$TMP/demo"; printf '\nme\nx\n\n\nkey\n\n\n' | PAUSE=0 bash "$HERE/demo.sh" > "$TMP/demo/out" 2>&1; echo $? > "$TMP/demo/code") &
wait

fail=0
check() { # check NAME "description" command…
  local d="$TMP/$1" what="$2"; shift 2
  if (cd "$d" && "$@") >/dev/null 2>&1; then echo "ok    $(basename "$d"): $what"
  else echo "FAIL  $(basename "$d"): $what"; cat "$d/out"; fail=1; fi
}
no() { ! "$@"; }
absent() { local f; for f in "$@"; do [ ! -e "$f" ] || return 1; done; }
for s in fresh nopull git existing test noplex elsewhere repair refuse quiet; do check $s "succeeds" grep -qx 0 code; done
for s in cancel arm badpass; do check $s "stops" grep -qx 1 code; check $s "changes nothing" absent copied env override arr-radarr .sweeprr-install.conf; done
check demo "plays to the end" grep -qx 0 code
check demo "shows every step" sh -c "grep -q 'installerait le paquet' out && grep -q 'démarrerait : sweeprr' out && grep -q 'démarrerait : sonarr' out"
check fresh "finds the NAS" grep -q "NAS_HOST='10.0.0.7'" .sweeprr-install.conf
check fresh "installs Container Manager" grep -q "install_from_server ContainerManager /volume1" log
check fresh "writes the account ids" grep -qx PUID=1026 env
check fresh "writes the chosen port" grep -qx SWEEPRR_PORT=8485 env
check fresh "mounts every volume" grep -q "SWEEPRR_VOLUMES: /volume1,/volume2" override
check fresh "starts the published image" grep -q -- "up -d --no-build" log
check fresh "never puts the password on a command line or on disk" no grep -rq "good pass" log out env override .sweeprr-install.conf
check fresh "installs Radarr and Sonarr" grep -q "7878:7878" arr-radarr
check fresh "starts them" grep -q -- "docker compose -p sonarr up -d" log
check fresh "installs what Sonarr needs" sh -c "grep -q 9696:9696 arr-prowlarr && grep -q 'WEBUI_PORT: \"8080\"' arr-qbittorrent"
check fresh "shares the download folder at the same path" grep -q -- "- /volume1/docker/qbittorrent/telechargements:/volume1/docker/qbittorrent/telechargements" arr-qbittorrent
check fresh "links them after the Plex sign-in" sh -c "[ \$(wc -l < setup) -ge 3 ] && grep -q 'services.sh fix ./usr/local/bin/docker. sweeprr-sweeprr-1' log"
check fresh "leaves an existing Plex in place" no grep -q "install_from_server Plex" log
check fresh "sets Kometa up, then runs it once" sh -c "[ \"\$(cat kometa-stdin)\" = goodkey ] && grep -q 'user: \"1026:100\"' arr-kometa && grep -q 'compose -p kometa run -T --rm kometa --run' log && grep -q 'compose -p kometa up -d' log"
check fresh "never puts the TMDb key on a command line" no grep -rq goodkey log out arr-kometa .sweeprr-install.conf
check fresh "refuses a bad TMDb key" grep -q "TMDb refuse" out
check git "goes on without a TMDb key" sh -c "[ ! -e arr-kometa ] && grep -q 'Sans Kometa' out"
check repair "adds a missing Kometa" grep -q "05:00" arr-kometa
check noplex "installs Plex" grep -q "install_from_server PlexMediaServer /volume1" log
check elsewhere "does not install Plex when it is elsewhere" no grep -q "install_from_server Plex" log
check repair "installs only what is missing, then links" sh -c "[ -e arr-qbittorrent ] && [ ! -e arr-sonarr ] && grep -q 'services.sh fix' log"
check refuse "changes nothing" sh -c "[ ! -e arr-qbittorrent ] && [ ! -e copied ] && ! grep -q 'services.sh fix' log"
check quiet "update does not push new apps" sh -c "[ ! -e arr-qbittorrent ] && grep -q 'plus tard : Verifier' out"
check test "does not look at the other apps" no grep -q "services.sh" log
check nopull "skips them when refused" absent arr-radarr arr-sonarr arr-prowlarr arr-qbittorrent arr-kometa
check git "installs only the missing one" sh -c "[ -e arr-sonarr ] && [ ! -e arr-radarr ]"
check test "uses its own project and folder" grep -q "cd '/volume1/docker/sweeprr-test' && sudo -S -p '' /usr/local/bin/docker compose -p sweeprr-test up" log
check test "mounts the media read-only" grep -q -- "- /volume2:/volume2:ro" override
check test "removes only itself" sh -c "grep -q \"rm -rf '/volume1/docker/sweeprr-test'\" log && [ \$(grep -c 'rm -rf' log) = 1 ]"
check test "never touches the real install" no grep -qE "Web/Sweeprr|compose -p sweeprr (up|down)" log
check test "does not replace the remembered answers" absent .sweeprr-install.conf
check existing "leaves Radarr and Sonarr alone" absent arr-radarr arr-sonarr
check nopull "builds when the download fails" grep -q -- "up -d --build" log
check git "builds a working copy" no grep -q " pull " log
check existing "updates the folder in use" grep -q "cd '/volume2/Web/Sweeprr' && sudo -S -p '' /usr/local/bin/docker compose" log
check existing "keeps its settings" absent env override
exit $fail
