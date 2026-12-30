from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import db
from app.adapters import plex
from app.main import app
from app.models import Card

client = TestClient(app)


@pytest.fixture
def media(tmp_path, monkeypatch):
    """One film in three copies: a.mkv and b.mkv in Plex item 1, c.mkv in item 2. Item 3 is another film."""
    vol = tmp_path / "volume1"
    monkeypatch.setenv("SWEEPRR_DB", str(tmp_path / "db" / "test.db"))
    monkeypatch.setenv("SWEEPRR_VOLUMES", str(vol))
    monkeypatch.setattr(plex, "refresh", lambda card: True)
    (vol / "Films").mkdir(parents=True)
    paths = {n: str(vol / "Films" / f"{n}.mkv") for n in "abcd"}
    for p in paths.values():
        Path(p).write_text("video")

    def card(i, title, names):
        files = [{"path": paths[n], "size": 5} for n in names]
        versions = [{"path": f["path"], "files": [f["path"]], "size": 5, "resolution": "1080", "codec": "h264", "duration_ms": 6_000_000} for f in files]
        return Card(id=f"plex:{i}", source="plex", kind="movie", library="films", title=title, size_bytes=5 * len(files), meta={"files": files, "versions": versions})

    db.upsert_cards(plex.mark_duplicates([card(1, "A", "ab"), card(2, "A", "c"), card(3, "D", "d")]))
    return paths


def pile():
    ids = [c["id"] for c in client.get("/api/cards?library=duplicates").json()]
    assert client.get("/api/stats").json()["duplicates"] == len(ids)
    return ids


def test_one_card_per_film(media):
    assert pile() == ["plex:1"]
    assert len(client.get("/api/cards?library=duplicates").json()[0]["meta"]["copies"]) == 3
    client.put("/api/queue/plex:2", json={"action": "keep"})  # a choice on any copy takes the film out of the pile
    assert pile() == []


def test_dedupe_across_items(media):
    a, b, c, d = (media[n] for n in "abcd")
    for files, code in [([a, b, c], 422), ([d], 422), ([a, "/etc/passwd"], 422)]:  # every copy / not a copy / unknown file
        assert client.post("/api/dedupe/plex:1", json={"files": files}).status_code == code
    assert client.get("/api/queue").json() == []

    items = {i["card"]["id"]: i for i in client.post("/api/dedupe/plex:1", json={"files": [a, c]}).json()}
    assert items["plex:1"]["options"] == {"files": [a]} and items["plex:2"]["options"] is None
    assert pile() == []
    client.post("/api/apply", json={"card_ids": ["plex:1", "plex:2"]})
    assert [Path(media[n]).exists() for n in "abcd"] == [False, True, False, True]

    # Emptying the quarantine keeps the film, now with a single copy.
    client.post("/api/quarantine/purge", json={"confirm": "VIDER"})
    left = {c["id"]: c for c in client.get("/api/cards").json()}
    assert set(left) == {"plex:1", "plex:3"}
    assert left["plex:1"]["size_bytes"] == 5 and left["plex:1"]["meta"]["copies"] == []
    assert pile() == []


def test_last_copy_is_protected(media):
    client.put("/api/queue/plex:1", json={"action": "delete"})  # a and b already marked: c is the last one
    assert pile() == []
    assert client.post("/api/dedupe/plex:2", json={"files": [media["c"]]}).status_code == 422
    client.delete("/api/queue/plex:1")
    assert pile() == ["plex:1"]


def test_scan_forgets_cards_gone_from_plex(media):
    client.put("/api/queue/plex:2", json={"action": "delete"})
    db.drop_missing({"plex:1"})
    assert db.get_card("plex:1") and db.get_card("plex:2")  # still in Plex / has a choice
    assert db.get_card("plex:3") is None
