"""Replacing a film, against a fake Radarr."""

import hashlib
import json
from datetime import datetime, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from app import db, replace
from app.adapters import plex, sonarr
from app.main import app
from app.models import Card

api = TestClient(app)
GB = 10**9
WORSE = {"reason": "Not an upgrade for existing movie file(s)", "type": "permanent"}


def release(gb=1.0, title="Film.2024.FRENCH.DVDRip.x264", **kw):
    return {"guid": f"https://c411.example/api?id={title}&apikey=TRACKERKEY", "indexerId": 2, "title": title, "size": int(gb * GB), "seeders": 3,
            "mappedMovieId": 5, "rejected": True, "quality": {"quality": {"name": "DVD", "resolution": 480}}, **kw}


class FakeRadarr:
    def __init__(self):
        self.movies, self.files, self.queue, self.manual, self.posts = [], [], [], [], []
        self.releases = [release()]
        self.command, self.down = "started", False

    def __call__(self, req: httpx.Request) -> httpx.Response:
        path = req.url.path.removeprefix("/api/v3")
        assert req.headers["X-Api-Key"] == "radarr-key"
        if self.down:
            raise httpx.ConnectError("x")
        if req.method == "POST":
            body = json.loads(req.content)
            self.posts.append((path, body))
            if path == "/movie":
                self.movies.append(body | {"id": 5})
                return httpx.Response(201, json=self.movies[-1])
            return httpx.Response(200, json={"id": 99, **body})
        grabbed = [{"eventType": "grabbed", "sourceTitle": r["title"], "downloadId": "DL", "date": datetime.now(timezone.utc).isoformat()} for r in self.releases]
        return httpx.Response(200, json={
            "/system/status": {}, "/movie": self.movies, "/moviefile": self.files, "/release": self.releases, "/history/movie": grabbed,
            "/movie/lookup/imdb": {"title": "Film: le retour", "year": 2024, "imdbId": "tt9", "tmdbId": 1},
            "/rootfolder": [{"path": "/elsewhere"}], "/qualityprofile": [{"id": 3}], "/queue/details": self.queue,
            "/manualimport": self.manual, "/command/99": {"status": self.command}, "/config/mediamanagement": {"recycleBin": ""},
        }[path])

    def sent(self, path):
        return [b for p, b in self.posts if p == path]

    def downloaded(self, *files):
        self.queue = [{"downloadId": "DL", "trackedDownloadState": "importBlocked", "size": 10, "sizeleft": 0}]
        self.manual = [{"path": f"/dl/{name}.mkv", "size": int(gb * GB), "movie": {"id": movie}, "quality": {}, "languages": [], "rejections": why}
                       for name, gb, movie, why in files or [("film", 0.9, 5, [WORSE])]]  # fmt: skip


@pytest.fixture
def fake(tmp_path, monkeypatch):
    monkeypatch.setenv("SWEEPRR_DB", str(tmp_path / "test.db"))
    monkeypatch.setenv("RADARR_API_KEY", "radarr-key")
    monkeypatch.setattr(plex, "refresh", lambda card: True)
    replace._found.clear()
    f, real = FakeRadarr(), sonarr.client
    monkeypatch.setattr(sonarr, "client", lambda app="sonarr": real(app, transport=httpx.MockTransport(f)))
    f.share = tmp_path / "Films"
    f.share.mkdir()
    f.old = f.share / "Film.(2024).mkv"
    f.old.write_bytes(b"x" * 100)
    f.new = f"{f.share}/Film le retour (2024)/Film.DVDRip.mkv"
    meta = {"files": [{"path": str(f.old), "size": 4 * GB}], "imdb_id": "tt9", "codec": "h264", "resolution": "1080", "duration_ms": 1000,
            "versions": [{"path": str(f.old), "files": [str(f.old)], "size": 4 * GB, "resolution": "1080", "codec": "h264", "duration_ms": 1000}]}
    db.upsert_cards([Card(id="plex:1", source="plex", kind="movie", library="films", title="Film", year=2024, size_bytes=4 * GB, path=str(f.old), meta=meta)])
    return f


def held(fake, id_=50, path=None):
    return {"id": id_, "movieId": 5, "path": str(path or fake.old), "size": 4 * GB, "quality": {"quality": {"name": "Bluray-1080p", "resolution": 1080}}}


def search():
    return api.get("/api/c411/lighter?card_id=plex:1")


def swap():
    guid = hashlib.sha256(fake_guid.encode()).hexdigest()[:24]
    return api.post("/api/sonarr/replace", json={"card_id": "plex:1", "guid": guid, "indexerId": 2})


fake_guid = release()["guid"]


def state():
    return db.replacements()["plex:1"]


def imported(fake):
    fake.files = [{"id": 60, "movieId": 5, "path": fake.new, "size": GB, "quality": {"quality": {"name": "DVD", "resolution": 480}},
                   "mediaInfo": {"videoCodec": "x265"}}]  # fmt: skip


def test_film_is_added_unmonitored_and_never_searched(fake):
    r = search()
    out = r.json()
    (movie,) = fake.sent("/movie")
    assert movie["monitored"] is False and movie["addOptions"] == {"searchForMovie": False, "monitor": "none"}
    assert movie["qualityProfileId"] == 3 and movie["path"] == f"/{'/'.join(fake.old.parts[1:3])}/Film le retour (2024)"
    assert out["app"] == "radarr" and out["keepsOld"] is True and out["recycleBin"] is False
    assert out["current"] == {"sizeBytes": 4 * GB, "quality": None, "language": None}
    assert "TRACKERKEY" not in r.text
    search()
    assert len(fake.sent("/movie")) == 1  # known now


def test_new_folder_goes_under_the_radarr_root_holding_the_file(fake):
    real = fake.__call__
    with httpx.Client(base_url="http://r/api/v3", headers={"X-Api-Key": "radarr-key"}, transport=httpx.MockTransport(
            lambda q: httpx.Response(200, json=[{"path": str(fake.share) + "/"}]) if q.url.path.endswith("/rootfolder") else real(q))) as c:  # fmt: skip
        from app.adapters import radarr

        assert radarr.add(c, "tt9", [str(fake.old)])["path"] == f"{fake.share}/Film le retour (2024)"


def test_film_already_held_by_radarr(fake):
    fake.movies, fake.files = [{"id": 5, "imdbId": "tt9"}], [held(fake)]
    out = search().json()
    assert out["keepsOld"] is False and out["current"]["quality"] == "Bluray-1080p" and not fake.posts


def test_another_file_of_the_film_is_never_overwritten(fake):
    fake.movies, fake.files = [{"id": 5, "imdbId": "tt9"}], [held(fake, path="/elsewhere/Film.4k.mkv")]
    r = search()
    assert r.status_code == 502 and "autre fichier" in r.json()["detail"]


def test_film_without_imdb(fake):
    card = db.get_card("plex:1")
    del card.meta["imdb_id"]
    db.upsert_cards([card])
    assert "IMDb" in search().json()["detail"] and not fake.posts


def test_blocked_release_is_refused(fake):
    fake.releases = [release(mappedMovieId=8)]
    assert search().json()["results"][0]["blocked"] == "Autre film"
    r = swap()
    assert r.status_code == 409 and "Autre film" in r.json()["detail"] and not db.replacements() and not fake.sent("/release")


def test_sd_is_forced_and_only_the_old_file_is_proposed_for_deletion(fake):
    search()
    assert swap().status_code == 200
    assert fake.sent("/release") == [{"guid": fake_guid, "indexerId": 2}] and state()["app"] == "radarr"
    fake.downloaded(("film", 0.9, 5, [WORSE]), ("bonus", 0.1, 5, []))
    replace.tick(), replace.tick()
    (cmd,) = fake.sent("/command")
    assert cmd["name"] == "ManualImport" and [(f["path"], f["movieId"], f["downloadId"]) for f in cmd["files"]] == [("/dl/film.mkv", 5, "DL")]
    imported(fake)
    replace.tick()
    card = db.get_card("plex:1")
    assert state()["state"] == "done" and card.size_bytes == 100 + GB
    assert [f["path"] for f in card.meta["files"]] == [str(fake.old), fake.new] and len(card.meta["copies"]) == 2
    assert card.meta["codec"] == "h264"  # the old file is still there
    (item,) = api.get("/api/queue").json()
    assert item["action"] == "delete" and item["options"] == {"files": [str(fake.old)]} and item["status"] == "pending"
    assert fake.old.exists()
    db.forget_files("plex:1", [str(fake.old)])
    left = db.get_card("plex:1")
    assert left.size_bytes == GB and [v["path"] for v in left.meta["versions"]] == [fake.new]


def test_managed_file_is_swapped_by_radarr_and_the_choice_stays(fake):
    fake.movies, fake.files = [{"id": 5, "imdbId": "tt9"}], [held(fake)]
    search(), swap()
    api.put("/api/queue/plex:1", json={"action": "keep"})
    replace.tick()
    assert state()["state"] == "queued"  # the file Radarr holds is still the old one
    fake.old.unlink()
    imported(fake)
    replace.tick()
    card = db.get_card("plex:1")
    assert state()["state"] == "done" and card.size_bytes == GB and card.path == fake.new
    assert card.meta["codec"] == "hevc" and card.meta["resolution"] == "480"
    assert api.get("/api/queue").json()[0]["action"] == "keep"


def test_old_file_picked_up_late_is_not_taken_for_the_new_one(fake):
    search(), swap()
    fake.files = [held(fake)]
    replace.tick()
    assert state()["state"] == "queued"


@pytest.mark.parametrize("files,msg", [
    ([("film", 0.9, 5, [WORSE, {"reason": "Sample"}])], "Sample"),
    ([("film", 0.9, 8, [WORSE])], "mauvais film"),
    ([("film", 0.9, 5, [{"reason": "Unknown"}]), ("bonus", 0.1, 5, [])], "Unknown"),
    ([("film", 5, 5, [WORSE])], "pas plus légère"),
])  # fmt: skip
def test_doubtful_film_is_never_forced(fake, files, msg):
    search(), swap()
    fake.downloaded(*files)
    replace.tick()
    assert state()["state"] == "error" and msg in state()["error"] and not fake.sent("/command")


def test_heavier_film_chosen_on_purpose_is_imported(fake):
    fake.releases = [release(9)]
    assert search().json()["results"][0]["savingsBytes"] == -5 * GB
    swap()
    fake.downloaded(("film", 9, 5, [WORSE]))
    replace.tick()
    assert fake.sent("/command")


def test_radarr_down_does_not_hold_sonarr_back(fake, monkeypatch):
    search(), swap()
    db.add_replacement("plex:2", {"series_id": 7, "season": 1, "title": "S", "size": 1, "old_size": 2, "old_files": [1], "episodes": [11]})
    real = sonarr.client
    ok = httpx.MockTransport(lambda q: httpx.Response(200, json=[{"id": 11, "episodeFileId": 2}] if q.url.path.endswith("/episode") else {}))
    monkeypatch.setattr(sonarr, "client", lambda app="sonarr": httpx.Client(base_url="http://s/api/v3", transport=ok) if app == "sonarr" else real(app))
    fake.down = True
    replace.tick()
    assert db.replacements()["plex:2"] == {"app": "sonarr", "state": "done", "error": None, "title": "S", "size": 1, "old_size": 2}
    assert state()["state"] == "queued"


def test_saga(fake):
    for i, (title, year, saga) in enumerate([("B", 2010, "Film"), ("A", 2010, "Film"), ("Z", 2001, "Film"), ("Other", 2000, None)], 2):
        db.upsert_cards([Card(id=f"plex:{i}", source="plex", kind="movie", library="films", title=title, year=year, size_bytes=1, meta={"saga": saga})])
    api.put("/api/queue/plex:3", json={"action": "keep"})
    out = api.get("/api/saga/plex:2").json()
    assert [(x["card"]["title"], x["action"], x["status"]) for x in out] == [("Z", None, None), ("A", "keep", "pending"), ("B", None, None)]
    assert api.get("/api/saga/plex:5").json() == [] and api.get("/api/saga/nope").status_code == 404
