"""Check and repair of the apps around Sweeprr, against fake ones."""

import io
import json
import sys

import httpx
import pytest

from app import db, services
from app.adapters import plex
from app.models import Card

SCHEMAS = {
    "/downloadclient": [{"implementation": "QBittorrent", "enable": False, "name": "", "fields": [{"name": n} for n in ("host", "port", "username", "password", "tvCategory")]}],
    "/applications": [{"implementation": "Sonarr", "enable": True, "name": "", "fields": [{"name": n} for n in ("prowlarrUrl", "baseUrl", "apiKey")]}],
}


class Fake:
    """Sonarr, Prowlarr and qBittorrent behind one transport; only `reachable` is a host the apps can use between them."""

    def __init__(self):
        self.data = {8989: {"/rootfolder": [], "/downloadclient": [], "/indexer": [], "/series": []}, 7878: {"/rootfolder": [], "/downloadclient": [], "/indexer": []}, 9696: {"/indexer": [], "/applications": []}}
        self.password, self.prefs, self.reachable, self.writes, self.broken = "temp", {}, "10.0.0.7", [], set()

    def __call__(self, req: httpx.Request) -> httpx.Response:
        port, path = req.url.port, req.url.path
        if port == 8080:
            return self.qbit(req, path)
        path = path.removeprefix("/api/v3").removeprefix("/api/v1")
        if req.headers["X-Api-Key"] != f"key{port}":
            return httpx.Response(401)
        data = self.data[port]
        if path.endswith("/schema"):
            return httpx.Response(200, json=SCHEMAS[path.removesuffix("/schema")])
        if path.endswith("/testall"):
            items = data[path.removesuffix("/testall")]
            return httpx.Response(400 if self.broken else 200, json=[{"id": x["id"], "isValid": x["name"] not in self.broken} for x in items])
        if path == "/series/lookup":
            imdb = req.url.params["term"].removeprefix("imdb:")
            return httpx.Response(200, json=[{"title": imdb, "imdbId": imdb, "seasons": [{"seasonNumber": 1, "monitored": True}]}])
        if req.method == "GET":
            return httpx.Response(200, json={"/qualityprofile": [{"id": 1}], "/system/status": {}}.get(path) or data.get(path, {}))
        body = json.loads(req.content)
        fields = {f["name"]: f.get("value") for f in body.get("fields", [])}
        if fields and self.reachable not in str(fields):
            return httpx.Response(400, json=[{"errorMessage": "Unable to connect"}])
        self.writes.append((port, path, body))
        data[path].append({"id": len(data[path]) + 1, **body})
        return httpx.Response(201, json=body)

    def qbit(self, req, path):
        if path == "/api/v2/auth/login":
            good = httpx.QueryParams(req.content.decode())["password"] == self.password
            return httpx.Response(200, text="Ok." if good else "Fails.", headers={"Set-Cookie": "SID=1; HttpOnly; path=/"} if good else {})
        if "SID" not in req.headers.get("Cookie", ""):
            return httpx.Response(403)
        if path == "/api/v2/app/setPreferences":
            self.prefs = json.loads(httpx.QueryParams(req.content.decode())["json"])
            self.password = self.prefs["web_ui_password"]
        return httpx.Response(200, text="v5")


@pytest.fixture
def fake(tmp_path, monkeypatch):
    monkeypatch.setenv("SWEEPRR_DB", str(tmp_path / "t.db"))
    monkeypatch.delenv("SONARR_API_KEY", raising=False)
    f = Fake()
    f.root = str(tmp_path / "Series")
    (tmp_path / "Series").mkdir()
    monkeypatch.setattr(services, "client", lambda url, **kw: httpx.Client(base_url=url, transport=httpx.MockTransport(f), **kw))
    sections = {"MediaContainer": {"Directory": [{"type": "show", "title": "Séries", "Location": [{"path": f.root}]}, {"type": "movie", "title": "Films: été", "Location": []}]}}
    plex_api = httpx.MockTransport(lambda _: httpx.Response(200, json=sections))
    monkeypatch.setattr(plex, "client", lambda *a, **kw: httpx.Client(base_url="http://plex", transport=plex_api))
    db.set_config("plex", {"url": "http://plex", "token": "t"})
    files = [{"path": f"{f.root}/Show/S01/e1.mkv", "size": 1}, {"path": f"{f.root}/loose.mkv", "size": 1}]
    db.upsert_cards([Card(id="plex:1", source="plex", kind="season", library="series", title="Show", size_bytes=2, meta={"imdb_id": "tt1", "files": files})])
    return f


ALL = "sonarr running 8989 key8989\nprowlarr running 9696 key9696\nqbittorrent running 8080 final temp /volume1/docker/qbittorrent/telechargements\n"


def play(monkeypatch, capsys, mode, apps=ALL) -> str:
    monkeypatch.setattr(sys, "argv", ["services", mode, "host.docker.internal", "10.0.0.7"])
    monkeypatch.setattr(sys, "stdin", io.StringIO(apps))
    services.main()
    return capsys.readouterr().out


def test_check_reports_and_changes_nothing(fake, monkeypatch, capsys):
    out = play(monkeypatch, capsys, "check")
    assert out.endswith("@fix\n") and "@install" not in out
    assert "aucune de tes séries" not in out  # no folder in Sonarr yet: that comes first
    assert not fake.writes and not fake.prefs and not db.get_config("api_keys")


def test_fix_links_everything_once(fake, monkeypatch, capsys):
    out = play(monkeypatch, capsys, "fix")
    assert "@" not in out, out
    done = {path: body for _, path, body in fake.writes}
    assert done["/rootfolder"] == {"path": fake.root}
    assert fake.prefs == {"web_ui_password": "final", "save_path": "/volume1/docker/qbittorrent/telechargements"}
    client = {f["name"]: f.get("value") for f in done["/downloadclient"]["fields"]}
    assert client == {"host": "10.0.0.7", "port": 8080, "username": "admin", "password": "final", "tvCategory": None}
    link = {f["name"]: f["value"] for f in done["/applications"]["fields"]}
    assert link == {"prowlarrUrl": "http://10.0.0.7:9696", "baseUrl": "http://10.0.0.7:8989", "apiKey": "key8989"}
    assert db.get_config("api_keys") == {"SONARR_API_KEY": "key8989"}
    # The show is known but nothing can be downloaded without the user.
    show = done["/series"]
    assert show["path"] == f"{fake.root}/Show" and not show["monitored"] and not show["seasons"][0]["monitored"]
    assert show["addOptions"] == {"monitor": "none", "searchForMissingEpisodes": False, "searchForCutoffUnmetEpisodes": False}

    writes = len(fake.writes)
    assert "@" not in play(monkeypatch, capsys, "fix")
    assert len(fake.writes) == writes  # second run: nothing left to add
    assert "key8989" not in out and "final" not in out


def test_radarr_key_is_saved_too(fake, monkeypatch, capsys):
    monkeypatch.delenv("RADARR_API_KEY", raising=False)
    monkeypatch.delenv("RADARR_URL", raising=False)
    assert "pas la bonne clé de Radarr" in play(monkeypatch, capsys, "check", "radarr running 7878 key7878\n")
    assert not db.get_config("api_keys")
    play(monkeypatch, capsys, "fix", "radarr running 7878 key7878\n")
    assert db.get_config("api_keys") == {"RADARR_API_KEY": "key7878"}


def test_existing_settings_are_reported_not_changed(fake, monkeypatch, capsys):
    fake.data[8989] = {
        "/rootfolder": [{"path": "/mine"}],
        "/downloadclient": [{"id": 1, "name": "Mine", "enable": True}],
        "/indexer": [{"id": 1, "name": "Src"}],
        "/series": [{"id": 1}],
    }
    fake.broken = {"Mine"}
    db.set_config("api_keys", {"SONARR_API_KEY": "key8989"})
    out = play(monkeypatch, capsys, "fix")
    assert "n'arrive pas à joindre : Mine" in out
    assert not fake.writes and not fake.prefs


def test_missing_stopped_or_refusing_apps(fake, monkeypatch, capsys):
    assert "@install prowlarr qbittorrent sonarr" in play(monkeypatch, capsys, "check", "")
    out = play(monkeypatch, capsys, "check", "sonarr running 8989 key8989\n")
    assert "@install prowlarr qbittorrent\n" in out
    assert "Sonarr est arrêté" in play(monkeypatch, capsys, "check", "sonarr stopped 8989 -\n")
    assert "clé API introuvable" in play(monkeypatch, capsys, "check", "sonarr running 8989 -\n")
    assert "refuse sa clé API" in play(monkeypatch, capsys, "check", "sonarr running 8989 bad\n")
    # A qBittorrent we did not install: its password is unknown, so nothing is promised.
    assert "je n'ai pas son mot de passe" in play(monkeypatch, capsys, "check", "sonarr running 8989 key8989\nqbittorrent running 8080 -\n")


def test_kometa_is_judged_on_its_sagas(fake, monkeypatch, capsys):
    movie = Card(id="plex:2", source="plex", kind="movie", library="films", title="Alien", size_bytes=1)
    db.upsert_cards([movie])
    assert "kometa" in play(monkeypatch, capsys, "check").split("@install")[1]
    out = play(monkeypatch, capsys, "check", ALL + "kometa running 0 -\n")
    assert "aucune saga pour l'instant" in out and "@install" not in out
    movie.meta["saga"] = "Alien"
    db.upsert_cards([movie])
    out = play(monkeypatch, capsys, "check")  # Kometa runs somewhere else
    assert "1 saga(s)" in out and "@install" not in out


def test_kometa_config(fake, monkeypatch, capsys):
    out = play(monkeypatch, capsys, "kometa", "tmdbkey\n")
    assert '  "Films: été":\n    collection_files:\n      - default: franchise\n' in out and "Séries" not in out
    assert 'url: "http://plex"' in out and 'token: "t"' in out and 'apikey: "tmdbkey"' in out and "language: fr" in out
    db.set_config("plex", {})
    monkeypatch.delenv("PLEX_TOKEN", raising=False)
    with pytest.raises(SystemExit, match="pas encore relié"):
        play(monkeypatch, capsys, "kometa", "tmdbkey\n")
