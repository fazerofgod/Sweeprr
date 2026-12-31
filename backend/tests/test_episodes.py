"""A season opened like a folder: every episode is a card, and its own choice wins over the season's."""

import hashlib
import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app import db, encoder, replace
from app.adapters import plex, sonarr
from app.main import app
from app.models import Card

from test_encoder import fake_ffmpeg  # noqa: F401
from test_sonarr import FakeSonarr, release

api = TestClient(app)
ok = {"confirm": "VIDER"}


class Media:
    """Season 1 (plex:100) with four episodes, E03 and E04 in one file; season 2 copy (plex:200) holds another E01."""

    def __init__(self, tmp_path):
        self.vol = tmp_path / "volume1"
        self.show = self.vol / "Series" / "Show" / "S01"
        self.show.mkdir(parents=True)
        self.p = {n: str(self.show / n) for n in ("e1.avi", "e2.mkv", "e34.mkv", "e5.mkv")}
        self.p["copy"] = str(self.vol / "Series" / "Other" / "e1.mkv")
        for path in self.p.values():
            Path(path).parent.mkdir(exist_ok=True)
            Path(path).write_text("x" * 100)
        self.eps = {"100": [self.item(1, "e1.avi"), self.item(2, "e2.mkv"), self.item(3, "e34.mkv"), self.item(4, "e34.mkv"), self.item(5, "e5.mkv")],
                    "200": [self.item(1, "copy", key=201)]}

    def item(self, n, *names, key=None):
        media = [{"duration": 1000, "videoCodec": "h264", "videoResolution": "1080", "Part": [{"file": self.p[x], "size": 100}]} for x in names]
        return {"ratingKey": str(key or 100 + n), "index": n, "parentIndex": 1, "title": f"T{n}", "grandparentTitle": "Show", "year": 2000, "Media": media}

    def __call__(self, req):
        path = req.url.path.removeprefix("/library/metadata/")
        if path.endswith("/children"):
            items = self.eps[path.split("/")[0]]
        else:
            wanted = path.split(",")
            items = [e for eps in self.eps.values() for e in eps if e["ratingKey"] in wanted]
        return httpx.Response(200, json={"MediaContainer": {"Metadata": items}})

    def season(self, i, names):
        files = [{"path": self.p[n], "size": 100} for n in names]
        return Card(id=f"plex:{i}", source="plex", kind="season", library="series", title="Show — Season 1", year=2000,
                    size_bytes=100 * len(files), meta={"files": files, "duration_ms": 4000, "imdb_id": "tt1"})

    def left(self):
        return sorted(n for n, p in self.p.items() if Path(p).exists())


@pytest.fixture
def media(tmp_path, monkeypatch):
    monkeypatch.setenv("SWEEPRR_DB", str(tmp_path / "db" / "test.db"))
    monkeypatch.setenv("SWEEPRR_VOLUMES", str(tmp_path / "volume1"))
    monkeypatch.setattr(plex, "refresh", lambda card: True)
    m, real = Media(tmp_path), plex.client
    monkeypatch.setattr(plex, "client", lambda *a, **kw: real("http://plex", "t", transport=httpx.MockTransport(m)))
    db.upsert_cards(plex.mark_duplicates([m.season(100, ["e1.avi", "e2.mkv", "e34.mkv", "e5.mkv"]), m.season(200, ["copy"])]))
    return m


def opened():
    return {i["card"]["id"]: i for i in api.get("/api/episodes/plex:100").json()}


def put(i, action, **kw):
    return api.put(f"/api/queue/plex:{i}", json={"action": action, **kw})


def apply(*ids):
    return {i["card"]["id"]: i for i in api.post("/api/apply", json={"card_ids": [f"plex:{i}" for i in ids]}).json()}


def test_load_double_episode_copies_and_hidden_from_lists(media):
    eps = opened()
    assert list(eps) == ["plex:101", "plex:102", "plex:103", "plex:105"]
    double = eps["plex:103"]["card"]
    assert double["title"] == "Show — S01E03-E04 · T3 / T4" and double["size_bytes"] == 100
    first = eps["plex:101"]["card"]
    assert first["kind"] == "episode" and first["meta"]["season_id"] == "plex:100" and first["meta"]["imdb_id"] == "tt1"
    assert [v["id"] for v in first["meta"]["copies"]] == ["plex:101", "plex:201"]
    assert {c["kind"] for c in api.get("/api/cards").json()} == {"season"}
    assert api.get("/api/stats").json()["counts"] == {"series": 2}
    assert [c["id"] for c in api.get("/api/cards?library=duplicates").json()] == ["plex:100"]
    assert api.get("/api/episodes/plex:101").status_code == 409 and api.get("/api/episodes/plex:9").status_code == 404
    media.eps.pop("100")
    assert api.get("/api/episodes/plex:100").status_code == 502


def test_scan_keeps_only_chosen_episodes(media):
    opened()
    put(102, "keep")
    db.drop_missing({"plex:100"})
    assert db.get_card("plex:102") and not db.get_card("plex:101")


@pytest.mark.parametrize("together", [True, False])
def test_episode_choices_win_over_the_season(media, together):
    opened()
    put(102, "keep"), put(103, "delete"), put(100, "delete")
    [season] = [i for i in api.get("/api/queue").json() if i["card"]["id"] == "plex:100"]
    assert season["card"]["size_bytes"] == 200 and season["card"]["meta"]["duration_ms"] == 2000
    assert [Path(f["path"]).name for f in season["card"]["meta"]["files"]] == ["e1.avi", "e5.mkv"]
    q = apply(100, 103) if together else apply(103) | apply(100)
    assert q["plex:100"]["status"] == q["plex:103"]["status"] == "quarantined"
    assert media.left() == ["copy", "e2.mkv"]
    assert db.queue_options("plex:100") == {"files": [media.p["e1.avi"], media.p["e5.mkv"]]}
    # Both can be undone on their own, then purged.
    assert api.post("/api/restore/plex:103").status_code == 204 and media.left() == ["copy", "e2.mkv", "e34.mkv"]
    assert api.post("/api/restore/plex:100").status_code == 204 and len(media.left()) == 5


def test_partial_delete_keeps_its_weight_after_a_scan(media):
    opened()
    put(102, "keep"), put(100, "delete"), apply(100)
    db.upsert_cards([media.season(100, ["e2.mkv"])])  # scanned again: only the kept episode is left
    [season] = [i for i in api.get("/api/queue").json() if i["card"]["id"] == "plex:100"]
    assert sum(f["size"] for f in season["card"]["meta"]["files"] if f["path"] in season["options"]["files"]) == 300


def test_purge_updates_the_season(media):
    opened()
    put(102, "keep"), put(103, "delete"), put(100, "delete")
    apply(100, 103)
    assert api.post("/api/quarantine/purge", json=ok).status_code == 200
    assert db.get_card("plex:103") is None
    season = db.get_card("plex:100")
    assert season.meta["files"] == [{"path": media.p["e2.mkv"], "size": 100}] and season.size_bytes == 100
    assert db.queue_item("plex:100") is None and db.queue_item("plex:102")[0] == "keep"


def test_what_an_episode_kept_outlives_its_purge(media):
    """Purged dedupe: the choice is over, but the season still to be deleted must not take the version that was kept."""
    media.eps["100"][0] = media.item(1, "e1.avi", "copy")
    opened()
    put(101, "delete", options={"files": [media.p["copy"]]}), put(100, "delete"), apply(101)
    assert api.post("/api/quarantine/purge", json=ok).status_code == 200
    assert db.queue_item("plex:101") == ("keep", "pending")
    apply(100)
    assert media.left() == ["e1.avi"]


def test_every_episode_already_chosen(media):
    opened()
    for i in (101, 102, 103, 105):
        put(i, "keep")
    put(100, "delete")
    assert "propre choix" in apply(100)["plex:100"]["error"] and len(media.left()) == 5


def test_renamed_episode(media):
    opened()
    put(102, "keep"), put(100, "delete")
    new = str(media.show / "renamed.mkv")
    Path(media.p["e2.mkv"]).rename(new)
    media.p["e2.mkv"] = new
    db.upsert_cards([media.season(100, ["e1.avi", "e2.mkv", "e34.mkv", "e5.mkv"])])  # scanned again
    assert "renommés" in apply(100)["plex:100"]["error"] and len(media.left()) == 5
    media.eps["100"][1] = media.item(2, "e2.mkv", key=999)  # Plex gives it a new id
    assert opened()["plex:999"]["action"] == "keep" and db.get_card("plex:102") is None
    put(100, "delete")
    assert apply(100)["plex:100"]["status"] == "quarantined" and media.left() == ["copy", "e2.mkv"]


def test_delete_never_follows_another_file(media):
    opened()
    put(102, "delete")
    Path(media.p["e2.mkv"]).unlink()
    media.p["e2.mkv"] = str(media.show / "better.mkv")
    Path(media.p["e2.mkv"]).write_text("y")
    media.eps["100"][1] = media.item(2, "e2.mkv", key=999)
    media.eps["100"][1]["Media"][0]["Part"][0]["size"] = 1
    assert opened()["plex:999"]["action"] is None and db.queue_item("plex:102") is None


@pytest.mark.parametrize("status", ["quarantined", "queued", "encoding", "encoded", "replacing"])
def test_conflicts_with_a_busy_season(media, status):
    opened()
    if status == "replacing":
        db.add_replacement("plex:100", {"app": "sonarr"})
    else:
        put(100, "compress")
        db.set_status("plex:100", status)
    assert put(101, "keep").status_code == 409 and put(101, "delete").status_code == 409
    assert api.delete("/api/queue/plex:101").status_code == 409
    assert api.post("/api/dedupe/plex:101", json={"files": [media.p["e1.avi"]]}).status_code == 409
    assert api.post("/api/sonarr/replace", json={"card_id": "plex:101", "guid": "x", "indexerId": 1}).status_code == 409
    assert api.get("/api/queue").json() == [] or db.queue_item("plex:101") is None


def test_season_applied_between_choice_and_apply(media):
    opened()
    put(101, "delete"), put(100, "delete")
    apply(100)
    q = apply(101)
    assert q["plex:101"]["status"] == "error" and "Saison" in q["plex:101"]["error"] and "e1.avi" in media.left()
    assert api.delete("/api/queue/plex:101").status_code == 204  # the failed choice is not stuck


@pytest.mark.parametrize("action", ["delete", "compress"])
def test_season_replacement_refused_when_an_episode_has_a_choice(media, action):
    opened()
    put(101, action)
    r = api.post("/api/sonarr/replace", json={"card_id": "plex:100", "guid": "x", "indexerId": 1})
    assert r.status_code == 409 and "épisodes" in r.json()["detail"]


def test_dedupe_an_episode(media):
    opened()
    q = api.post("/api/dedupe/plex:101", json={"files": [media.p["copy"]]}).json()
    assert [i["card"]["id"] for i in q] == ["plex:201"]
    assert apply(201)["plex:201"]["status"] == "quarantined"
    assert media.left() == ["e1.avi", "e2.mkv", "e34.mkv", "e5.mkv"]


def test_encoded_episode_survives_the_season(media, fake_ffmpeg):  # noqa: F811
    opened()
    put(101, "compress", options={"video_kbps": 2000}), apply(101)
    db.set_status("plex:101", "encoded", after_bytes=encoder.process("plex:101"))
    mkv = media.show / "e1.mkv"
    assert mkv.exists()
    db.upsert_cards([media.season(100, ["e2.mkv", "e34.mkv", "e5.mkv"])])
    season = db.get_card("plex:100")  # scanned again: it lists the new .mkv
    season.meta["files"].append({"path": str(mkv), "size": 3})
    db.upsert_cards([season])
    put(100, "delete"), apply(100)
    assert mkv.exists() and media.left() == ["copy"]
    assert api.post("/api/restore/plex:101").status_code == 204 and "e1.avi" in media.left()


def test_partial_season_encode(media, fake_ffmpeg):  # noqa: F811
    opened()
    put(102, "keep"), put(100, "compress", options={"video_kbps": 2000}), apply(100)
    size = encoder.process("plex:100")
    assert size == 9 and Path(media.p["e2.mkv"]).read_text() == "x" * 100
    [season] = [i for i in api.get("/api/queue").json() if i["card"]["id"] == "plex:100"]
    assert season["card"]["size_bytes"] == 300


class Show(FakeSonarr):
    """Sonarr holding the files of `media`: one per file, E03 and E04 sharing theirs."""

    def __init__(self, media):
        super().__init__()
        self.files = [{"id": i, "seriesId": 7, "seasonNumber": 1, "path": media.p[n], "size": 100} for i, n in ((1, "e1.avi"), (2, "e2.mkv"), (3, "e34.mkv"))]
        self.episodes = [{"id": 10 + n, "episodeNumber": n, "episodeFileId": f} for n, f in ((1, 1), (2, 2), (3, 3), (4, 3))]


@pytest.fixture
def arr(media, monkeypatch):
    monkeypatch.setenv("SONARR_API_KEY", "secret-key")
    replace._found.clear()
    f, real = Show(media), sonarr.client
    monkeypatch.setattr(sonarr, "client", lambda app="sonarr": real(app, transport=httpx.MockTransport(f)))
    opened()
    return f


def one(title, numbers, **kw):
    return release(title, 1, fullSeason=False, mappedEpisodeNumbers=numbers, size=50, **kw)


def test_episode_search_blocks_what_would_overwrite_neighbours(arr):
    arr.releases = [one("ok", [1]), one("two", [1, 2]), one("other", [2]), release("pack", 1)]
    rows = api.get("/api/c411/lighter?card_id=plex:101").json()["results"]
    assert {r["title"]: r["blocked"] for r in rows} == {"ok": None, "two": "Autre épisode", "other": "Autre épisode", "pack": "Saison entière"}
    arr.releases = [one("half", [3]), one("both", [3, 4])]
    rows = api.get("/api/c411/lighter?card_id=plex:103").json()["results"]
    assert {r["title"]: r["blocked"] for r in rows} == {"half": "Autre épisode", "both": None}


def grab(arr, numbers):
    arr.releases = [one("ok", [1])]
    api.get("/api/c411/lighter?card_id=plex:101")
    body = {"card_id": "plex:101", "guid": hashlib.sha256(b"ok").hexdigest()[:24], "indexerId": 1}
    assert api.post("/api/sonarr/replace", json=body).status_code == 200
    arr.downloaded(episodes=(11,), size=0)
    arr.manual[0] |= {"size": 50, "episodes": [{"id": 10 + n} for n in numbers]}


@pytest.mark.parametrize("season_goes", [True, False])
def test_new_file_stays_out_of_the_season(media, arr, season_goes):
    grab(arr, [1])
    if season_goes:
        put(100, "delete")
    replace.tick()
    new = media.show / "new.mkv"
    new.write_text("x")
    arr.files[0] = {**arr.files[0], "id": 101, "path": str(new), "size": 50}
    arr.episodes[0]["episodeFileId"] = 101
    replace.tick()
    assert db.queue_item("plex:101") == (("keep", "pending") if season_goes else None)
    if season_goes:
        apply(100)
        assert new.exists()


def test_episode_replaced_end_to_end(media, arr):
    grab(arr, [1])
    put(100, "delete")
    assert "plex:101" not in apply(100) and "e1.avi" in media.left()  # being replaced: left alone
    api.post("/api/restore/plex:100")
    replace.tick()
    assert arr.sent("/command")[0]["files"][0]["episodeIds"] == [11]
    new = str(media.show / "new.mkv")
    arr.files[0] = {**arr.files[0], "id": 101, "path": new, "size": 50, "mediaInfo": {"videoCodec": "x265"}, "quality": {"quality": {"resolution": 720}}}
    arr.episodes[0]["episodeFileId"] = 101
    replace.tick()
    card = db.get_card("plex:101")
    assert db.replacements()["plex:101"]["state"] == "done"
    assert card.meta["files"] == [{"path": new, "size": 50}] and card.size_bytes == 50
    assert card.meta["codec"] == "hevc" and card.meta["resolution"] == "720"
    season = db.get_card("plex:100")
    assert media.p["e1.avi"] not in [f["path"] for f in season.meta["files"]] and season.size_bytes == 350


def test_import_covering_another_episode_is_refused(arr):
    grab(arr, [1, 2])
    replace.tick()
    state = db.replacements()["plex:101"]
    assert state["state"] == "error" and "non visé" in state["error"] and not arr.sent("/command")


def test_season_replacement_drops_its_episodes(media, arr):
    put(102, "keep")
    for n, f in enumerate(arr.files):
        arr.files[n] = {**f, "path": f["path"] + ".new.mkv", "id": f["id"] + 100}
    replace._season_done(sonarr.client(), db.get_card("plex:100"), {"series_id": 7, "season": 1})
    assert db.queue_item("plex:102") is None
    assert [c.id for c in db.all_cards() if c.kind == "episode"] == ["plex:201"]


def test_episode_versions_stay_apart(media):
    alt = str(media.show / "e2.4k.mkv")
    Path(alt).write_text("x")
    media.p["alt"] = alt
    media.eps["100"][1] = media.item(2, "e2.mkv", "alt")
    card = opened()["plex:102"]["card"]
    assert card["size_bytes"] == 200 and len(card["meta"]["versions"]) == len(card["meta"]["copies"]) == 2
    assert put(102, "delete", options={"files": [alt]}).status_code == 204
    apply(102)
    assert not Path(alt).exists() and "e2.mkv" in media.left()
