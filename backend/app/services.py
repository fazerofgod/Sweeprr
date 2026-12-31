"""The apps Sweeprr relies on: are they there, linked together and working? Repairs what is missing when asked.

Run on the NAS by scripts/services.sh, which finds the containers and pipes one line per app:
    <app> <running|stopped> <port> <API key, or qBittorrent password> [qBittorrent temporary password] [its download folder]
    python -m app.services check|fix HOST...      (HOST: names under which the apps can reach each other)
    python -m app.services kometa                 (TMDb key on stdin: prints the config.yml of a new Kometa)
Only ever adds what is absent: an existing setting is reported, never changed.
Last lines, read by nas.sh: "@install <apps>" (absent and needed), "@fix" (can be repaired here).
"""

import json
import os
import sys
from collections.abc import Callable

import httpx

from . import db
from .adapters import plex

LOCAL = "host.docker.internal"
LABEL = {"sonarr": "Sonarr", "radarr": "Radarr", "prowlarr": "Prowlarr", "qbittorrent": "qBittorrent", "kometa": "Kometa"}
API = {"sonarr": "/api/v3", "radarr": "/api/v3", "prowlarr": "/api/v1"}
SECTION = {"sonarr": "show", "radarr": "movie"}  # Plex library type holding their files


class Problem(Exception):
    """Something the user can read."""


def client(url: str, **kw) -> httpx.Client:  # replaced by the tests
    return httpx.Client(base_url=url, timeout=60, **kw)


def ok(text: str) -> None:
    print(f"  \033[32m✓\033[0m {text}")


def warn(text: str) -> None:
    print(f"  \033[33m!\033[0m {text}")


class App:
    def __init__(self, name: str, state: str, port: str, key: str = "-", temporary: str = "-", downloads: str = "-"):
        self.name, self.label, self.running, self.port = name, LABEL[name], state == "running", int(port)
        self.key, self.temporary, self.downloads = ("" if v == "-" else v for v in (key, temporary, downloads))
        self.http = client(f"http://{LOCAL}:{port}{API.get(name, '')}", headers={"X-Api-Key": self.key} if name in API else {})

    def call(self, method: str, path: str, accept: tuple = (), **kw):
        """JSON answer (also for the error codes in `accept`), or a Problem with the reason given by the app."""
        try:
            r = self.http.request(method, path, **kw)
        except httpx.HTTPError as e:
            raise Problem(f"{self.label} ne répond pas") from e
        if r.status_code == 401:
            raise Problem(f"{self.label} refuse sa clé API")
        try:
            body = r.json()
        except ValueError as e:
            raise Problem(f"{self.label} : réponse illisible (erreur {r.status_code})") from e
        if r.is_error and r.status_code not in accept:
            first = body[0] if isinstance(body, list) and body else body
            reason = isinstance(first, dict) and (first.get("errorMessage") or first.get("message"))
            raise Problem(f"{self.label} : {reason or f'erreur {r.status_code}'}")
        return body

    def add(self, path: str, implementation: str, name: str, hosts: list[str], values: Callable[[str], dict]) -> None:
        """Create a link to another app. The app tests it before saving: the first host that works is kept."""
        schema = next(s for s in self.call("GET", f"{path}/schema") if s["implementation"] == implementation)
        error = Problem(f"{self.label} : aucune adresse à essayer")
        for host in hosts:
            v = values(host)
            fields = [{**f, "value": v[f["name"]]} if f["name"] in v else f for f in schema["fields"]]
            try:
                self.call("POST", path, json={**schema, "name": name, "enable": True, "fields": fields})
                return
            except Problem as e:
                error = e
        raise error


def plex_folders() -> dict[str, list[str]]:
    """{"movie": [...], "show": [...]}: library folders, after checking that Sweeprr can work in them."""
    url, token = plex.credentials()
    if not token:
        raise Problem("Plex n'est pas encore relié : ouvre Sweeprr et touche « Se connecter avec Plex »")
    try:
        with plex.client() as c:
            r = c.get("/library/sections")
    except httpx.HTTPError as e:
        raise Problem(f"Plex ne répond pas à {url}") from e
    if r.status_code in (401, 403):
        raise Problem("Plex refuse le compte relié : menu ☰ de Sweeprr, Compte et serveur Plex")
    if r.is_error:
        raise Problem(f"Plex a répondu {r.status_code}")
    out: dict[str, list[str]] = {"movie": [], "show": []}
    for d in r.json()["MediaContainer"].get("Directory", []):
        if d["type"] in out:
            out[d["type"]] += [loc["path"] for loc in d.get("Location", [])]
    folders = out["movie"] + out["show"]
    if not folders:
        raise Problem("Plex n'a aucune bibliothèque de films ou de séries : ajoute-les dans Plex")
    ok(f"Plex relié, {len(folders)} dossier(s) de films et séries")
    for f in folders:
        if not os.path.isdir(f):
            warn(f"{f} : Sweeprr ne voit pas ce dossier de Plex")
        elif not os.access(f, os.R_OK | os.W_OK | os.X_OK):
            warn(f"{f} : Sweeprr n'a pas le droit d'écrire (DSM, Dossier partagé, Permissions)")
    return out


def prepare(qbit: App) -> None:
    """A new qBittorrent only has a temporary password, lost at each restart: replace it by the installer's.
    Its download folder has the same path in Sonarr and Radarr, so they find the files."""
    for password in (qbit.key, qbit.temporary):
        if not password:
            continue
        try:
            qbit.http.post("/api/v2/auth/login", data={"username": "admin", "password": password})
            if qbit.http.get("/api/v2/app/version").status_code != 200:
                continue
            if password != qbit.key:
                prefs = {"web_ui_password": qbit.key} | ({"save_path": qbit.downloads} if qbit.downloads else {})
                r = qbit.http.post("/api/v2/app/setPreferences", data={"json": json.dumps(prefs)})
                r.raise_for_status()
            return
        except httpx.HTTPError as e:
            raise Problem("qBittorrent ne répond pas") from e
    raise Problem("qBittorrent refuse le mot de passe de l'installateur : relie-le à la main")


def shows(roots: list[str]) -> dict[str, str]:
    """{show folder: IMDb id}, from the seasons Sweeprr read in Plex."""
    out = {}
    for card in db.all_cards():
        if card.kind != "season" or not card.meta.get("imdb_id"):
            continue
        for f in card.meta.get("files", []):
            root = max((r for r in roots if f["path"].startswith(r + "/")), key=len, default=None)
            folder, _, rest = f["path"][len(root) + 1 :].partition("/") if root else ("", "", "")
            if rest:
                out[f"{root}/{folder}"] = card.meta["imdb_id"]
    return out


def series_body(match: dict, folder: str, profile: int) -> dict:
    """Body of POST /series. Unmonitored and never searched: Sonarr must not download anything by itself."""
    seasons = [{**s, "monitored": False} for s in match.get("seasons", [])]
    options = {"monitor": "none", "searchForMissingEpisodes": False, "searchForCutoffUnmetEpisodes": False}
    return {
        **match, "path": folder, "qualityProfileId": profile, "seasonFolder": True, "seasons": seasons,
        "monitored": False, "monitorNewItems": "none", "addOptions": options,
    }  # fmt: skip


def import_shows(sonarr: App, roots: list[str]) -> None:
    """Tell a new Sonarr about the shows already on disk. Unmonitored: it must never download anything by itself."""
    found, profile, added = shows(roots), sonarr.call("GET", "/qualityprofile")[0]["id"], 0
    for i, (folder, imdb) in enumerate(sorted(found.items()), 1):
        print(f"\r    séries ajoutées à Sonarr : {i}/{len(found)}", end="", file=sys.stderr, flush=True)
        try:
            match = next((s for s in sonarr.call("GET", "/series/lookup", params={"term": f"imdb:{imdb}"}) if s.get("imdbId") == imdb), None)
            if not match:
                continue
            sonarr.call("POST", "/series", json=series_body(match, folder, profile))
            added += 1
        except Problem:  # one odd show must not stop the others
            continue
    print(file=sys.stderr)
    ok(f"Sonarr connaît maintenant {added} série(s) sur {len(found)}, sans rien télécharger")


def failures(app: App, path: str) -> list[str]:
    """Live test of every indexer or download client: names of the ones that fail."""
    names = {x["id"]: x["name"] for x in app.call("GET", path)}
    return [names.get(t["id"], "?") for t in app.call("POST", f"{path}/testall", accept=(400,)) if not t["isValid"]]


def check_arr(app: App, apps: dict[str, App], folders: dict, hosts: list[str], fix: bool, todo: set[str]) -> None:
    """Sonarr or Radarr: folders, download client, indexers, library."""
    name = app.name
    app.call("GET", "/system/status")
    ok(f"{app.label} répond")

    roots = [r["path"].rstrip("/") for r in app.call("GET", "/rootfolder")]
    wanted = [f.rstrip("/") for f in folders.get(SECTION[name], [])]
    if not roots and wanted and fix:
        for f in wanted:
            app.call("POST", "/rootfolder", json={"path": f})
        roots = wanted
        ok(f"{app.label} : {len(roots)} dossier(s) repris de Plex")
    elif not roots:
        warn(f"{app.label} n'a aucun dossier")
        if wanted:
            todo.add("@fix")

    clients, qbit = app.call("GET", "/downloadclient"), apps.get("qbittorrent")
    if not clients and qbit and qbit.running and qbit.key and fix:
        prepare(qbit)
        app.add("/downloadclient", "QBittorrent", "qBittorrent", hosts,
                lambda h: {"host": h, "port": qbit.port, "username": "admin", "password": qbit.key})  # fmt: skip
        ok(f"{app.label} relié à qBittorrent")
    elif not clients:
        warn(f"{app.label} n'a aucun logiciel de téléchargement")
        if not qbit:
            todo.add("qbittorrent")
        elif qbit.key:
            todo.add("@fix")
        else:
            warn(f"  qBittorrent est là, mais je n'ai pas son mot de passe : {app.label}, Settings, Download Clients")
    elif not any(c["enable"] for c in clients):
        warn(f"{app.label} : tous les logiciels de téléchargement sont désactivés")
    elif bad := failures(app, "/downloadclient"):
        warn(f"{app.label} n'arrive pas à joindre : {', '.join(bad)}")
    else:
        ok(f"{app.label} joint son logiciel de téléchargement")

    indexers, prowlarr = app.call("GET", "/indexer"), apps.get("prowlarr")
    if indexers:
        if bad := failures(app, "/indexer"):
            warn(f"{app.label} : source en échec : {', '.join(bad)}")
        else:
            ok(f"{app.label} joint ses {len(indexers)} source(s) de recherche")
    elif not prowlarr:
        warn(f"{app.label} n'a aucune source de recherche")
        todo.add("prowlarr")
    elif prowlarr.running and prowlarr.key:
        linked = any(a["implementation"] == app.label for a in prowlarr.call("GET", "/applications"))
        if not linked and fix:
            # Two unknown addresses, but both apps live on the same NAS: the same host works for both.
            prowlarr.add("/applications", app.label, app.label, hosts,
                         lambda h: {"prowlarrUrl": f"http://{h}:{prowlarr.port}", "baseUrl": f"http://{h}:{app.port}", "apiKey": app.key})  # fmt: skip
            ok(f"{app.label} relié à Prowlarr")
        elif not linked:
            warn(f"{app.label} n'est pas relié à Prowlarr")
            todo.add("@fix")

    if name == "sonarr":
        if not app.call("GET", "/series") and roots and shows(roots):
            if fix:
                import_shows(app, roots)
            else:
                warn("Sonarr ne connaît aucune de tes séries")
                todo.add("@fix")
    check_key(app, fix, todo)


def check_key(app: App, fix: bool, todo: set[str]) -> None:
    """Sweeprr's own access to Sonarr or Radarr."""
    variable, url, default = f"{app.name.upper()}_API_KEY", f"{app.name.upper()}_URL", {"sonarr": 8989, "radarr": 7878}[app.name]
    saved = db.get_config("api_keys") or {}
    if (saved.get(variable) or os.getenv(variable)) == app.key:
        ok(f"Sweeprr a la clé de {app.label}")
    elif fix:
        db.set_config("api_keys", {**saved, variable: app.key})
        ok(f"clé de {app.label} enregistrée dans Sweeprr")
    else:
        warn(f"Sweeprr n'a pas la bonne clé de {app.label}")
        todo.add("@fix")
    if app.port != default and not os.getenv(url):
        warn(f"{app.label} est sur le port {app.port} : ajoute {url}=http://{LOCAL}:{app.port} au fichier .env de Sweeprr")


def check_prowlarr(app: App) -> None:
    app.call("GET", "/system/status")
    if not (indexers := [i for i in app.call("GET", "/indexer") if i["enable"]]):
        warn("Prowlarr n'a aucune source de recherche : à ajouter toi-même, avec ton propre compte (Indexers, Add Indexer)")
    elif bad := failures(app, "/indexer"):
        warn(f"Prowlarr : source en échec : {', '.join(bad)}")
    else:
        ok(f"Prowlarr répond, {len(indexers)} source(s) de recherche")


def check_kometa(present: bool, todo: set[str]) -> None:
    """Judged on its result: Kometa may run elsewhere, or be started once a night and stopped the rest of the time."""
    movies = [c for c in db.all_cards() if c.kind == "movie"]
    if sagas := {c.meta["saga"] for c in movies if c.meta.get("saga")}:
        ok(f"{len(sagas)} saga(s) créée(s) par Kometa")
    elif present:
        warn("Kometa est là, mais aucune saga pour l'instant : il passe la nuit, relis ensuite la médiathèque")
    elif movies:
        warn("Kometa est absent : la pile Sagas restera vide")
        todo.add("kometa")


def kometa_config(tmdb_key: str) -> str:
    """Sagas only, no badge on the posters. In French, TMDb names them "<Name> - Saga", which plex._saga() looks for."""
    url, token = plex.credentials()
    if not token:
        raise Problem("Plex n'est pas encore relié à Sweeprr")
    try:
        with plex.client() as c:
            r = c.get("/library/sections")
            r.raise_for_status()
    except httpx.HTTPError as e:
        raise Problem("Plex ne répond pas") from e
    names = [d["title"] for d in r.json()["MediaContainer"].get("Directory", []) if d["type"] == "movie"]
    if not names:
        raise Problem("Plex n'a aucune bibliothèque de films")
    q = json.dumps  # a JSON string is a valid YAML one
    libraries = "".join(f"  {q(n, ensure_ascii=False)}:\n    collection_files:\n      - default: franchise\n" for n in names)
    return (
        "# Written by Sweeprr: sagas only. More collections and badges: https://kometa.wiki\n"
        f"plex:\n  url: {q(url)}\n  token: {q(token)}\n  timeout: 60\n"
        f"tmdb:\n  apikey: {q(tmdb_key)}\n  language: fr\n  region: FR\n"
        f"libraries:\n{libraries}"
    )


def run(apps: dict[str, App], hosts: list[str], fix: bool) -> set[str]:
    """Prints the report; returns what is left to do: "@fix" and names of the apps to install."""
    todo: set[str] = set()
    folders: dict = {}
    try:
        folders = plex_folders()
    except Problem as e:
        warn(str(e))
    if "sonarr" not in apps:
        warn("Sonarr est absent : « Trouver plus léger » ne marchera pas pour les séries, le reste de Sweeprr oui")
        todo |= {"sonarr", "prowlarr", "qbittorrent"} - set(apps)  # Sonarr alone cannot find nor download anything
    for name in ("prowlarr", "sonarr", "radarr"):  # Prowlarr first: the two others link to it
        app = apps.get(name)
        if not app:
            continue
        if not app.running:
            warn(f"{app.label} est arrêté")
            todo.add("@fix")
        elif not app.key:
            warn(f"{app.label} : clé API introuvable, à vérifier à la main")
        else:
            try:
                check_prowlarr(app) if name == "prowlarr" else check_arr(app, apps, folders, hosts, fix, todo)
            except Problem as e:
                warn(str(e))
    qbit = apps.get("qbittorrent")
    if qbit and not qbit.running:
        warn("qBittorrent est arrêté")
        todo.add("@fix")
    check_kometa("kometa" in apps, todo)
    return todo


def main() -> None:
    mode, hosts = sys.argv[1], sys.argv[2:]
    if mode == "kometa":
        try:
            print(kometa_config(sys.stdin.readline().strip()), end="")
        except Problem as e:
            sys.exit(str(e))
        return
    apps = {a.name: a for a in (App(*line.split()) for line in sys.stdin if line.strip())}
    todo = run(apps, hosts, mode == "fix")
    if install := sorted(todo - {"@fix"}):
        print("@install", *install)
    if "@fix" in todo:
        print("@fix")


if __name__ == "__main__":
    main()
