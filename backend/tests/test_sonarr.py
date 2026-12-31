"""Lighter releases and their follow-up, against a fake Sonarr."""

import hashlib
import json
import time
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
FOLDER = "/volume1/Series/Show/S01"
WORSE = {"reason": "Not a Custom Format upgrade for existing episode file(s). New: [] (0)", "type": "permanent"}


def release(title, gb, seeders=5, **kw):
    return {"guid": title, "indexerId": 1, "title": title, "size": int(gb * GB), "seeders": seeders, "fullSeason": True, "mappedSeriesId": 7,
            "mappedSeasonNumber": 1, "quality": {"quality": {"name": "WEBDL-1080p"}}, "languages": [{"id": 2, "name": "French"}], **kw}


class FakeSonarr:
    def __init__(self):
        self.files = [{"id": i, "seriesId": 7, "seasonNumber": 1, "path": f"{FOLDER}/e{i}.mkv", "size": 2 * GB, "quality": {"quality": {"name": "HDTV-1080p"}}} for i in (1, 2)]
        self.episodes = [{"id": 10 + i, "episodeFileId": i} for i in (1, 2)]
        self.releases = [release("Show.S01.MULTI.1080p.x265-A", 1.5)]
        self.queue, self.manual, self.posts = [], [], []
        self.command = "started"
        self.conf = {"id": 1, "recycleBin": "", "recycleBinCleanupDays": 7, "other": "kept"}
        self.fail = None  # path -> response or exception

    def __call__(self, req: httpx.Request) -> httpx.Response:
        path = req.url.path.removeprefix("/api/v3")
        assert req.headers["X-Api-Key"] == "secret-key"
        if self.fail and self.fail[0] == path:
            if isinstance(self.fail[1], Exception):
                raise self.fail[1]
            return self.fail[1]
        if req.method != "GET":
            body = json.loads(req.content)
            self.posts.append((path, body))
            if path.startswith("/config"):
                self.conf = body
            return httpx.Response(200, json={"id": 99, **body})
        grabbed = [{"eventType": "grabbed", "sourceTitle": b["guid"], "downloadId": "DL", "date": datetime.now(timezone.utc).isoformat()} for p, b in self.posts if p == "/release"]
        return httpx.Response(200, json={
            "/system/status": {}, "/series": [{"id": 7, "imdbId": "tt1", "path": "/volume1/Series/Show"}], "/episodefile": self.files,
            "/episode": self.episodes, "/release": self.releases, "/history/series": grabbed, "/queue/details": self.queue,
            "/manualimport": self.manual, "/command/99": {"status": self.command}, "/config/mediamanagement": self.conf,
            "/rootfolder": [{"path": "/volume1/Series"}, {"path": "/volume2/data/media/tv"}],
        }[path])

    def sent(self, path):
        return [b for p, b in self.posts if p == path]

    def downloaded(self, rejections=(WORSE,), episodes=(11, 12), size=0.75):
        """Download over, Sonarr refuses the import."""
        self.queue = [{"downloadId": "DL", "trackedDownloadState": "importBlocked", "size": 10, "sizeleft": 0}]
        self.manual = [{"path": f"/dl/{e}.mkv", "size": int(size * GB), "series": {"id": 7}, "seasonNumber": 1, "episodes": [{"id": e}],
                        "quality": {}, "languages": [], "rejections": list(rejections)} for e in episodes]

    def imported(self):
        self.files = [{**f, "id": f["id"] + 100, "path": f["path"].replace("S01/e", "Season 1/n"), "size": GB // 2, "mediaInfo": {"videoCodec": "x265"}} for f in self.files]
        self.episodes = [{**e, "episodeFileId": e["episodeFileId"] + 100} for e in self.episodes]


@pytest.fixture
def fake(tmp_path, monkeypatch):
    monkeypatch.setenv("SWEEPRR_DB", str(tmp_path / "test.db"))
    monkeypatch.setenv("SONARR_API_KEY", "secret-key")
    monkeypatch.setattr(plex, "refresh", lambda card: True)
    replace._found.clear()
    f, real = FakeSonarr(), sonarr.client
    monkeypatch.setattr(sonarr, "client", lambda app="sonarr": real(app, transport=httpx.MockTransport(f)))
    files = [{"path": x["path"], "size": x["size"]} for x in f.files]
    db.upsert_cards([Card(id="plex:1", source="plex", kind="season", library="series", title="Show — Season 1", size_bytes=4 * GB, path=FOLDER,
                          meta={"files": files, "imdb_id": "tt1", "audio_langs": ["eng", "fra"], "codec": "h264"})])
    return f


def search():
    return api.get("/api/c411/lighter?card_id=plex:1")


def swap(guid=None):
    guid = guid or hashlib.sha256(b"Show.S01.MULTI.1080p.x265-A").hexdigest()[:24]
    return api.post("/api/sonarr/replace", json={"card_id": "plex:1", "guid": guid, "indexerId": 1})


def state():
    return db.replacements()["plex:1"]


def test_search_returns_everything_and_says_what_is_blocked(fake):
    fake.releases = [
        release("Show.S01.VOSTFR.720p.WEB.H264-B", 3),
        release("Show.S01.MULTI.VFF.1080p.x265-A", 1),
        release("Show.S01.FRENCH.HEVC-Dead", 0.5, seeders=0),
        release("Show.S01.Same.Size", 4),
        release("Show.S01.Bigger", 9),
        release("Show.S01E01.MULTI", 0.5, fullSeason=False),
        release("Other.S01", 1, mappedSeriesId=8),
        release("Show.S02", 1, mappedSeasonNumber=2),
        release("Show.S01.No.Size", 1, size=None),
    ]
    out = search().json()
    assert out["current"] == {"sizeBytes": 4 * GB, "quality": "HDTV-1080p", "language": "MULTI"}
    assert out["app"] == "sonarr" and out["keepsOld"] is False
    rows = [(r["title"], r["savingsBytes"], r["savingsPercent"], r["blocked"]) for r in out["results"]]
    assert rows == [
        ("Show.S01.MULTI.VFF.1080p.x265-A", 3 * GB, 75, None),
        ("Show.S01.VOSTFR.720p.WEB.H264-B", GB, 25, None),
        ("Show.S01.Same.Size", 0, 0, None),
        ("Show.S01.No.Size", 0, 0, None),
        ("Show.S01.Bigger", -5 * GB, -125, None),
        ("Show.S01.FRENCH.HEVC-Dead", int(3.5 * GB), 88, None),
        ("Show.S01E01.MULTI", int(3.5 * GB), 88, "Épisode seul"),
        ("Other.S01", 3 * GB, 75, "Autre série ou saison"),
        ("Show.S02", 3 * GB, 75, "Autre série ou saison"),
    ]
    assert [(r["language"], r["codec"]) for r in out["results"][:2]] == [("MULTI", "x265"), ("VOSTFR", "x264")]
    blocked = out["results"][-1]
    assert swap(blocked["guid"]).status_code == 409 and not fake.posts


@pytest.mark.parametrize("title,lang", [("A.S01.TRUEFRENCH.x264", "VFF"), ("A.S01.VFQ", "VFQ"), ("A.S01.VF2.WEB", "FR"), ("Multiverse.S01.1080p", None)])
def test_language_from_title(title, lang):
    assert sonarr.tag(title, sonarr.LANGUAGES) == lang


def test_search_refuses_what_sonarr_does_not_hold(fake):
    fake.files[1]["path"] = "/volume1/Series/Show/S01/renamed.mkv"
    assert search().status_code == 502 and "ne connaît pas" in search().json()["detail"]
    fake.files = [{**f, "path": f"{FOLDER}/e{f['id']}.mkv", "seasonNumber": f["id"]} for f in fake.files]
    assert "plusieurs saisons" in search().json()["detail"]


@pytest.mark.parametrize("fail,msg", [(httpx.ReadTimeout("x"), "trop de temps"), (httpx.ConnectError("x"), "injoignable"), (httpx.Response(401), "refusée"),
                                      (httpx.Response(400, json=[{"errorMessage": "nope"}]), "nope"), (httpx.Response(200, text="<html>"), "illisible")])
def test_search_errors_are_readable(fake, fail, msg):
    fake.fail = ("/release", fail)
    r = search()
    assert r.status_code == 502 and msg in r.json()["detail"]


def test_replace_only_what_was_found_and_only_once(fake):
    assert swap().status_code == 409  # nothing searched yet
    search()
    assert swap("unknown").status_code == 409
    assert swap().json() == {"status": "queued"}
    assert swap().status_code == 409 and search().status_code == 409
    assert fake.sent("/release") == [{"guid": "Show.S01.MULTI.1080p.x265-A", "indexerId": 1}]
    # Neither deleted nor re-encoded meanwhile, but it can be filed under "keep".
    assert api.put("/api/queue/plex:1", json={"action": "delete"}).status_code == 409
    assert api.put("/api/queue/plex:1", json={"action": "keep"}).status_code == 204
    assert api.get("/api/queue").json()[0]["replacement"]["state"] == "queued"


def test_tracker_key_never_reaches_the_app(fake):
    fake.releases = [release("Show.S01", 1, guid="https://c411.example/api?t=get&id=1&apikey=TRACKERKEY")]
    r = search()
    assert "TRACKERKEY" not in r.text
    assert swap(r.json()["results"][0]["guid"]).status_code == 200
    assert "TRACKERKEY" in fake.sent("/release")[0]["guid"]
    assert "TRACKERKEY" not in api.get("/api/queue").text + json.dumps(db.active_replacements())


def test_replace_refused_when_marked_for_deletion(fake):
    search()
    api.put("/api/queue/plex:1", json={"action": "delete"})
    assert swap().status_code == 409 and not fake.posts


def test_refused_download_can_be_retried(fake):
    search()
    fake.fail = ("/release", httpx.Response(404, json={"message": "try searching again"}))
    assert "try searching again" in swap().json()["detail"] and not db.replacements()
    fake.fail = None
    assert swap().status_code == 200


def test_lost_answer_is_still_followed(fake):
    search()
    fake.fail = ("/release", httpx.ReadTimeout("x"))
    assert swap().status_code == 200 and state()["state"] == "queued"


def test_blocked_import_is_forced_then_card_updated(fake):
    search(), swap()
    fake.queue = [{"downloadId": "DL", "trackedDownloadState": "downloading", "size": 10, "sizeleft": 4}]
    replace.tick()
    assert state()["state"] == "downloading" and replace.progress["plex:1"] == pytest.approx(0.6)
    fake.downloaded()
    replace.tick(), replace.tick()  # the second look waits for the command, it does not send another one
    (cmd,) = fake.sent("/command")
    assert cmd["name"] == "ManualImport" and [f["episodeIds"] for f in cmd["files"]] == [[11], [12]]
    assert {f["downloadId"] for f in cmd["files"]} == {"DL"} and state()["state"] == "importing"
    fake.imported()
    replace.tick()
    card = db.get_card("plex:1")
    assert state()["state"] == "done" and card.size_bytes == GB and card.meta["codec"] == "hevc" and "Season 1" in card.path
    assert not db.active_replacements()


@pytest.mark.parametrize("kw,msg", [({"rejections": [WORSE, {"reason": "Sample"}]}, "Sample"), ({"episodes": (11,)}, "manque des épisodes"), ({"size": 2.5}, "pas plus légère")])
def test_doubtful_download_is_never_forced(fake, kw, msg):
    search(), swap()
    fake.downloaded(**kw)
    replace.tick()
    assert state()["state"] == "error" and msg in state()["error"] and not fake.sent("/command")
    api.delete("/api/queue/plex:1")  # back in the stack: a new try starts clean
    assert not db.replacements() and search().status_code == 200


def test_heavier_release_chosen_on_purpose_is_imported(fake):
    fake.releases = [release("Show.S01.MULTI.1080p.x265-A", 6)]
    search(), swap()
    fake.downloaded(size=3)
    replace.tick()
    assert state()["state"] == "importing" and fake.sent("/command")


def test_import_sonarr_has_not_tried_is_left_alone(fake):
    search(), swap()
    fake.downloaded()
    fake.queue[0] |= {"trackedDownloadState": "importPending", "statusMessages": []}
    replace.tick()
    assert state()["state"] == "importing" and not fake.sent("/command")


def test_incomplete_import_is_reported(fake):
    search(), swap()
    fake.downloaded()
    replace.tick()
    fake.command = "completed"
    replace.tick()
    assert state()["state"] == "error" and "2 épisode(s)" in state()["error"]


def test_vanished_download_and_sonarr_outage(fake, monkeypatch):
    search(), swap()
    later = time.time() + replace.LOST + 60
    monkeypatch.setattr(time, "time", lambda: later)
    fake.fail = ("/system/status", httpx.ConnectError("x"))
    replace.tick()  # Sonarr down for a while: not the download's fault
    fake.fail = None
    replace.tick()
    assert state()["state"] == "queued"
    monkeypatch.setattr(time, "time", lambda: later + replace.LOST + 60)
    replace.tick()
    assert state()["state"] == "error" and "introuvable" in state()["error"]


def test_season_being_replaced_survives_a_scan(fake):
    search(), swap()
    db.drop_missing({"plex:2"})
    assert db.get_card("plex:1")
    db.move_choice("plex:1", "plex:9")  # Plex gave the season a new id
    assert db.replacing("plex:9") and not db.replacing("plex:1")


def test_keys_are_saved_and_never_returned(fake):
    assert api.get("/api/settings/config").json() == {"SONARR_API_KEY": True, "RADARR_API_KEY": False}
    r = api.post("/api/settings/config", json={"key": "SONARR_API_KEY", "value": "abc123"})
    assert r.json()["SONARR_API_KEY"] is True and "abc123" not in r.text
    assert sonarr.credentials()[1] == "abc123"
    assert api.post("/api/settings/config", json={"key": "SONARR_API_KEY", "value": "a\nb"}).status_code == 422
    assert api.post("/api/settings/config", json={"key": "PATH", "value": "x"}).status_code == 422


def test_missing_key(fake, monkeypatch):
    monkeypatch.delenv("SONARR_API_KEY")
    assert "Clé API Sonarr manquante" in search().json()["detail"]


def test_recycle_bin(fake, tmp_path, monkeypatch):
    monkeypatch.setenv("SWEEPRR_VOLUMES", str(tmp_path / "vol"))
    (tmp_path / "vol" / "data").mkdir(parents=True)
    assert api.get("/api/settings/sonarr").json() == {"recycle_bin": "", "days": 7, "suggested": "/volume2/data/media/.corbeille-sonarr"}
    folder = tmp_path / "vol" / "data" / "bin"
    assert api.put("/api/settings/sonarr", json={"recycle_bin": str(folder), "days": 30}).json()["days"] == 30
    assert folder.stat().st_mode & 0o777 == 0o775  # writable by Sonarr, another user of the group
    assert folder.is_dir() and fake.conf["recycleBin"] == str(folder) and fake.conf["other"] == "kept"
    assert search().json()["recycleBin"] is True
    api.put("/api/settings/sonarr", json={"recycle_bin": f"{tmp_path}/vol/../outside", "days": 7})
    assert not (tmp_path / "outside").exists()


def test_empty_recycle_bin(fake, tmp_path, monkeypatch):
    monkeypatch.setenv("SWEEPRR_VOLUMES", str(tmp_path / "vol"))
    library, bin_ = tmp_path / "vol" / "Series", tmp_path / "vol" / "data" / ".corbeille-sonarr"
    for f in (library / "Show" / "a.mkv", bin_ / "Show" / "S1" / "old.mkv"):
        f.parent.mkdir(parents=True)
        f.write_bytes(b"x" * 10)
    (bin_ / "link").symlink_to(library)  # never followed
    ok = {"confirm": "VIDER"}
    purge = lambda body=ok: api.post("/api/recycle-bin/purge", json=body)  # noqa: E731

    for wrong in ("", str(library), str(tmp_path / "vol"), str(tmp_path / "nowhere" / ".corbeille-sonarr")):
        fake.conf["recycleBin"] = wrong
        assert api.get("/api/recycle-bin").json() == {"files": 0, "bytes": 0}
        assert purge().json() == {"freed": 0}
    assert (library / "Show" / "a.mkv").is_file() and (bin_ / "Show" / "S1" / "old.mkv").is_file()

    fake.conf["recycleBin"] = str(bin_)
    assert api.get("/api/recycle-bin").json()["files"] >= 1
    assert purge({"confirm": "oui"}).status_code == 422
    db.add_replacement("plex:1", {"app": "sonarr"})
    assert purge().status_code == 409 and (bin_ / "Show" / "S1" / "old.mkv").is_file()
    db.drop_replacement("plex:1")
    # The link stays, and what it points to is untouched.
    assert purge().json()["freed"] == 10
    assert not (bin_ / "Show").exists() and bin_.is_dir() and (library / "Show" / "a.mkv").is_file()
