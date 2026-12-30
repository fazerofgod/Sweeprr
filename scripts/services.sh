#!/bin/sh
# Runs on the NAS (called by nas.sh): finds the apps around Sweeprr and hands them to app/services.py inside
# the Sweeprr container. The API keys go through a pipe: never printed, never sent to the Mac.
#   services.sh check|fix|kometa DOCKER SWEEPRR_CONTAINER APPS_FOLDER      (DOCKER may be "sudo -n /path/docker")
MODE=$1; D=$2; SWEEPRR=$3; BASE=$4

list() { $D ps "$@" --format '{{.Names}} {{.Image}}'; }
find_app() { list "$@" | awk -v a="$app" '{n=split($2,p,"/"); sub(/[:@].*/,"",p[n]); if (p[n]==a) {print $1; exit}}'; }

apps() {
  for app in sonarr radarr prowlarr qbittorrent kometa; do
    c=$(find_app); state=running
    [ -n "$c" ] || { c=$(find_app -a); state=stopped; }
    case $app in sonarr) port=8989 ;; radarr) port=7878 ;; prowlarr) port=9696 ;; qbittorrent) port=8080 ;; *) port=0 ;; esac
    if [ -z "$c" ]; then  # not a container: a DSM package maybe, whose key we cannot read
      if [ $app != qbittorrent ] && [ $app != kometa ] && curl -s -o /dev/null -m 3 "http://localhost:$port/"; then echo "$app running $port -"; fi
      continue
    fi
    if [ $state = stopped ] && [ "$MODE" = fix ] && [ $app != kometa ] && $D start "$c" >/dev/null; then state=running; sleep 15; fi
    key=""; temporary=""; downloads=""
    if [ $app = qbittorrent ]; then
      web=$($D inspect "$c" --format '{{range .Config.Env}}{{println .}}{{end}}' | sed -n 's/^WEBUI_PORT=//p')
      port=${web:-$port}
      key=$(cat "$BASE/qbittorrent/mot-de-passe.txt" 2>/dev/null)
      [ -z "$key" ] || downloads="$BASE/qbittorrent/telechargements"
      [ -z "$key" ] || temporary=$($D logs "$c" 2>&1 | sed -n 's/.*temporary password.*: *\([^ ]*\) *$/\1/p' | tail -1)
    elif [ $state = running ]; then
      key=$($D exec "$c" sed -n 's:.*<ApiKey>\(.*\)</ApiKey>.*:\1:p' /config/config.xml 2>/dev/null)
    fi
    published=$($D port "$c" "$port/tcp" 2>/dev/null | head -1 | sed 's/.*://')
    echo "$app $state ${published:-$port} ${key:--} ${temporary:--} ${downloads:--}"
  done
}

if [ "$MODE" = kometa ]; then  # writes the settings of a new Kometa; TMDb key on stdin, Plex token from Sweeprr
  umask 077; dir="$BASE/kometa"
  if $D exec -i "$SWEEPRR" python -m app.services kometa > "$dir/config/config.yml"; then
    chown "$(stat -c %u:%g "$dir")" "$dir/config/config.yml"; exit
  fi
  rm -f "$dir/config/config.yml"; rmdir "$dir/config" "$dir"; exit 1  # as before, so that it can be tried again
fi

ip=$(ip -4 route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' | head -1)
apps </dev/null | $D exec -i "$SWEEPRR" python -u -m app.services "$MODE" host.docker.internal $ip
