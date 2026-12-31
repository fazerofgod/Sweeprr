"""Radarr and Sonarr are told about what Plex has, against fake ones."""

import json
import threading

import httpx
import pytest
from fastapi.testclient import TestClient

from app import db, sync
from app.adapters import plex, sonarr
from app.main import app
from app.models import Card

api = TestClient(app)


class Fake:
    def __init__(self):
        self.movies, self.series = [{"id": 1, "imdbId": "tt1"}], [{"id": 1, "imdbId": "tt8", "path": "/x"}]
        self.posts, self.refuse, self.down, self.on_post = [], set(), set(), lambda: None
        self.slow, self.clash, self.roots = set(), set(), []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        app_ = "radarr" if req.url.port == 7878 else "sonarr"
        path = req.url.path.removeprefix("/api/v3")
        if app_ in self.down:
            raise httpx.ConnectError("x")
        if req.method == "POST":
            body = json.loads(req.content)
            if path == "/rootfolder":
                if body["path"] in self.refuse:
                    return httpx.Response(400, json=[{"errorMessage": "Folder is not writable"}])
                self.roots.append(body)
                return httpx.Response(201, json=body)
            self.on_post()
            if body["imdbId"] in self.clash:
                self.clash.remove(body["imdbId"])
                return httpx.Response(500, json={"message": "constraint failed\nUNIQUE constraint failed: MovieMetadata.TmdbId"})
            if body["imdbId"] in self.refuse:
                return httpx.Response(400, json=[{"errorMessage": "path already used"}])
            self.posts.append((app_, body))
            return httpx.Response(201, json=body)
        imdb = req.url.params.get("imdbId") or req.url.params.get("term", "").removeprefix("imdb:")
        if imdb in self.slow:
            raise httpx.ReadTimeout("x")
        match = {"title": "T", "year": 2000, "imdbId": imdb, "seasons": [{"seasonNumber": 1, "monitored": True}]}
        return httpx.Response(200, json={
            "/movie": self.movies, "/series": self.series, "/movie/lookup/imdb": match, "/series/lookup": [match],
            "/rootfolder": self.roots, "/qualityprofile": [{"id": 4}],
        }[path])


@pytest.fixture
def fake(tmp_path, monkeypatch):
    monkeypatch.setenv("SWEEPRR_DB", str(tmp_path / "test.db"))
    monkeypatch.setenv("SWEEPRR_VOLUMES", str(tmp_path))
    for key in ("SONARR_URL", "RADARR_URL"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("SONARR_API_KEY", "s")
    monkeypatch.setenv("RADARR_API_KEY", "r")
    f, real = Fake(), sonarr.client
    monkeypatch.setattr(sonarr, "client", lambda app="sonarr": real(app, transport=httpx.MockTransport(f)))
    sections = {"MediaContainer": {"Directory": [{"type": "show", "Location": [{"path": "/volume1/Series"}]}]}}
    monkeypatch.setattr(plex, "client", lambda *a, **kw: httpx.Client(base_url="http://plex", transport=httpx.MockTransport(lambda _: httpx.Response(200, json=sections))))

    def card(i, kind, imdb, path):
        meta = {"files": [{"path": path, "size": 1}]} | ({"imdb_id": imdb} if imdb else {})
        return Card(id=f"plex:{i}", source="plex", kind=kind, library="films" if kind == "movie" else "series", title=str(i), size_bytes=1, meta=meta)

    db.upsert_cards([
        card(1, "movie", "tt1", "/volume2/Films/a.mkv"), card(2, "movie", "tt2", "/volume2/Films/b.mkv"),
        card(3, "movie", "tt3", "/volume2/Films/c.mkv"), card(4, "movie", "tt3", "/volume2/Films/c2.mkv"),
        card(5, "movie", None, "/volume2/Films/d.mkv"), card(6, "season", "tt6", "/volume1/Series/Show/S01/e1.mkv"),
    ])  # fmt: skip
    sync._state.update(running=False, done=0, total=0, failed=0, skipped=0, eta_seconds=None, error=None)
    return f


def run():
    return sync.sync(threading.Event())


def test_only_what_is_missing_is_added_unmonitored(fake):
    assert run() is False
    assert [(a, b["imdbId"], b["path"]) for a, b in fake.posts] == [
        ("radarr", "tt2", "/volume2/Films/T (2000)"), ("radarr", "tt3", "/volume2/Films/T (2000)"), ("sonarr", "tt6", "/volume1/Series/Show")]
    assert all(b["monitored"] is False for _, b in fake.posts)
    assert not fake.posts[-1][1]["seasons"][0]["monitored"]
    assert sync.status() == {"enabled": True, "running": True, "done": 4, "total": 4, "failed": 0, "skipped": 1, "eta_seconds": None, "error": None}


def test_one_refusal_does_not_stop_the_others_and_time_left_is_measured(fake, monkeypatch):
    fake.refuse = {"tt2"}
    clock, seen = iter(range(0, 100, 10)), []
    monkeypatch.setattr(sync.time, "monotonic", lambda: next(clock))
    fake.on_post = lambda: seen.append(sync.status()["eta_seconds"])
    run()
    assert seen == [None, 20, 10]  # 10 s per media, then 2 and 1 left
    assert [b["imdbId"] for _, b in fake.posts] == ["tt3", "tt6"]
    assert sync.status()["failed"] == 1 and sync.status()["done"] == 4


@pytest.mark.parametrize("break_it,msg", [(lambda f, m: f.down.add("radarr"), "Radarr est injoignable"), (lambda f, m: m.delenv("RADARR_API_KEY"), "Clé API Radarr manquante")])
def test_one_app_out_of_reach_does_not_stop_the_other(fake, monkeypatch, break_it, msg):
    break_it(fake, monkeypatch)
    assert run() is True  # to be tried again
    assert [a for a, _ in fake.posts] == ["sonarr"] and msg in sync.status()["error"]
    assert sync.status()["done"] == 1 and sync.status()["total"] == 4


def test_app_lost_in_the_middle(fake):
    fake.on_post = lambda: (_ for _ in ()).throw(httpx.ConnectError("x"))
    fake.movies = []
    assert run() is True
    assert not fake.posts and "Radarr est injoignable ; Sonarr est injoignable" == sync.status()["error"]


def test_disabled_between_two_media(fake):
    fake.on_post = lambda: db.set_config("sync", {"enabled": False})
    run()
    assert len(fake.posts) == 1


def test_nothing_without_a_media_volume_or_when_disabled(fake, monkeypatch):
    monkeypatch.setenv("SWEEPRR_VOLUMES", "/nonexistent")
    assert run() is False and not fake.posts
    monkeypatch.delenv("SWEEPRR_VOLUMES")
    monkeypatch.setattr(sync.quarantine, "roots", lambda: [])
    assert run() is False and not fake.posts


def test_setting(fake):
    assert api.get("/api/settings/sync").json()["enabled"] is True
    sync._wake.clear()
    assert api.put("/api/settings/sync", json={"enabled": False}).json()["enabled"] is False
    assert not sync._wake.is_set() and run() is False and not fake.posts
    assert api.put("/api/settings/sync", json={"enabled": True}).json()["enabled"] is True and sync._wake.is_set()


def test_thread_survives_and_stops(fake, monkeypatch):
    calls = threading.Event()

    def boom(stop):
        calls.set()
        raise RuntimeError

    monkeypatch.setattr(sync, "sync", boom)
    stop = sync.start()
    assert calls.wait(2)
    calls.clear()
    sync.wake()
    assert calls.wait(2)  # still alive after an exception
    sync.shutdown(stop)


def test_one_slow_media_does_not_stop_the_others(fake):
    fake.slow = {"tt2"}
    assert run() is False
    assert [b["imdbId"] for _, b in fake.posts] == ["tt3", "tt6"]
    assert sync.status()["failed"] == 1 and sync.status()["error"] is None


def test_an_app_always_too_slow_is_left_for_later(fake, monkeypatch):
    monkeypatch.setattr(sync, "SLOW", 2)
    fake.slow = {"tt2", "tt3"}
    assert run() is True
    assert [b["imdbId"] for _, b in fake.posts] == ["tt6"] and sync.status()["error"]


def test_a_clash_inside_radarr_is_tried_again_at_the_end(fake):
    fake.clash = {"tt2"}
    assert run() is False
    assert [b["imdbId"] for _, b in fake.posts] == ["tt3", "tt2", "tt6"]
    s = sync.status()
    assert (s["done"], s["total"], s["failed"], s["error"]) == (4, 4, 0, None)


def test_shares_become_root_folders_once(fake):
    run()
    assert fake.roots == [{"path": "/volume2/Films"}]
    run()
    assert len(fake.roots) == 1


def test_a_refused_root_folder_does_not_stop_the_sync(fake):
    fake.refuse = {"/volume2/Films"}
    assert run() is False
    assert [b["path"] for a, b in fake.posts if a == "radarr"] == ["/volume2/Films/T (2000)"] * 2 and sync.status()["failed"] == 0
