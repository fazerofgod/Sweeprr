from pathlib import Path

from fastapi.testclient import TestClient

from app import db
from app.adapters import plex
from app.main import app
from app.models import Card

client = TestClient(app)


def test_health():
    body = client.get("/api/health").json()
    assert body["status"] == "ok" and body["version"] == (Path(__file__).parents[2] / "VERSION").read_text().strip()


def test_cards(tmp_path, monkeypatch):
    monkeypatch.setenv("SWEEPRR_DB", str(tmp_path / "test.db"))
    db.upsert_cards([Card(id="plex:1", source="plex", kind="movie", library="films", title="T", size_bytes=1)])
    assert [c["id"] for c in client.get("/api/cards?library=films").json()] == ["plex:1"]
    assert client.get("/api/cards?library=audio").json() == []
    assert len(client.get("/api/cards?library=all").json()) == 1
    assert client.get("/api/cards?library=nope").status_code == 422
    assert client.get("/api/cards?limit=-1").status_code == 422


def test_stats(tmp_path, monkeypatch):
    monkeypatch.setenv("SWEEPRR_DB", str(tmp_path / "test.db"))
    monkeypatch.setenv("SWEEPRR_VOLUMES", f"{tmp_path},{tmp_path},/nonexistent")
    db.upsert_cards([Card(id="plex:1", source="plex", kind="movie", library="films", title="T", size_bytes=1)])
    s = client.get("/api/stats").json()
    assert s["counts"] == {"films": 1}
    assert s["disk"]["total"] > 0  # same filesystem listed twice is counted once
    monkeypatch.setenv("SWEEPRR_VOLUMES", "/nonexistent")
    assert client.get("/api/stats").json()["disk"] is None


def test_queue_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("SWEEPRR_DB", str(tmp_path / "test.db"))
    db.upsert_cards([Card(id=f"plex:{i}", source="plex", kind="movie", library="films", title="T", size_bytes=1) for i in (1, 2)])
    assert client.put("/api/queue/plex:1", json={"action": "delete"}).status_code == 204
    assert client.put("/api/queue/plex:1", json={"action": "nuke"}).status_code == 422
    assert client.put("/api/queue/plex:404", json={"action": "keep"}).status_code == 404
    assert [(q["card"]["id"], q["action"]) for q in client.get("/api/queue").json()] == [("plex:1", "delete")]
    assert [c["id"] for c in client.get("/api/cards").json()] == ["plex:2"]  # queued cards leave the stack
    client.delete("/api/queue/plex:1")
    assert client.get("/api/queue").json() == []


def test_compress_options_and_migration(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    monkeypatch.setenv("SWEEPRR_DB", str(path))
    import sqlite3

    old = sqlite3.connect(path)  # queue table as created before the options column
    old.execute("CREATE TABLE queue (card_id TEXT PRIMARY KEY, action TEXT, created_at REAL)")
    old.execute("INSERT INTO queue VALUES ('plex:1', 'keep', 0)")
    old.commit()
    old.close()
    db.upsert_cards([Card(id=f"plex:{i}", source="plex", kind="movie", library="films", title="T", size_bytes=1) for i in (1, 2)])
    opts = {"level": -1, "video_kbps": 3600}
    client.put("/api/queue/plex:2", json={"action": "compress", "options": opts})
    client.put("/api/queue/plex:1", json={"action": "delete", "options": opts})  # ignored for delete
    q = {i["card"]["id"]: i for i in client.get("/api/queue").json()}
    assert q["plex:2"]["options"] == opts
    assert q["plex:1"]["options"] is None and q["plex:1"]["action"] == "delete"
    assert client.put("/api/queue/plex:2", json={"action": "compress", "options": {**opts, "level": 5}}).status_code == 422
    # Options saved by the previous format (codec/crf/audio) still load.
    with db.connect() as conn:
        conn.execute("""UPDATE queue SET options = '{"codec": "hevc", "crf": 22, "audio": "copy"}' WHERE card_id = 'plex:2'""")
    q = {i["card"]["id"]: i for i in client.get("/api/queue").json()}
    assert q["plex:2"]["options"] == {"level": 0, "video_kbps": None}


def test_card_order(tmp_path, monkeypatch):
    monkeypatch.setenv("SWEEPRR_DB", str(tmp_path / "test.db"))
    mk = lambda id, size, seen=None, rating=None: Card(
        id=id, source="plex", kind="movie", library="films", title=id, size_bytes=size, meta={"last_viewed_at": seen, "imdb_rating": rating}
    )
    db.upsert_cards([mk("seen-big", 900, seen=1), mk("unseen-small", 10), mk("unseen-big", 500), mk("seen-low", 900, seen=1, rating=3.1)])
    assert [c["id"] for c in client.get("/api/cards").json()] == ["unseen-big", "unseen-small", "seen-low", "seen-big"]


def test_sagas_tab(tmp_path, monkeypatch):
    monkeypatch.setenv("SWEEPRR_DB", str(tmp_path / "test.db"))
    mk = lambda i, saga, year, n: Card(id=f"plex:{i}", source="plex", kind="movie", library="films", title=str(i), year=year, size_bytes=i,
                                       meta={"saga": saga, "saga_count": n} if saga else {})
    db.upsert_cards([mk(1, "Zorro", 1998, 2), mk(2, "Alien", 1986, 2), mk(3, "Alien", 1979, 2), mk(4, "Zorro", 2005, 2), mk(5, "Solo", 2000, 1), mk(6, None, 2001, 0)])
    assert [c["id"] for c in client.get("/api/cards?library=sagas").json()] == ["plex:3", "plex:2", "plex:1", "plex:4"]
    assert client.get("/api/stats").json()["sagas"] == 4
    client.put("/api/queue/plex:3", json={"action": "keep"})
    assert client.get("/api/cards?library=sagas").json()[0]["id"] == "plex:2"


def test_sort_orders(tmp_path, monkeypatch):
    monkeypatch.setenv("SWEEPRR_DB", str(tmp_path / "test.db"))
    mk = lambda i, size, rating, seen: Card(id=f"plex:{i}", source="plex", kind="movie", library="films", title=str(i), size_bytes=size,
                                            meta={"imdb_rating": rating, "last_viewed_at": 1 if seen else None})
    db.upsert_cards([mk(1, 10, 8.0, True), mk(2, 5, 3.0, False), mk(3, 7, None, False)])
    ids = lambda sort: [c["id"] for c in client.get(f"/api/cards?sort={sort}").json()]
    assert ids("smart") == ["plex:3", "plex:2", "plex:1"]  # unwatched first, then size
    assert ids("size") == ["plex:1", "plex:3", "plex:2"]
    assert ids("rating") == ["plex:2", "plex:1", "plex:3"]  # unrated last
    assert client.get("/api/cards?sort=x").status_code == 422


def test_trailer(tmp_path, monkeypatch):
    monkeypatch.setenv("SWEEPRR_DB", str(tmp_path / "test.db"))
    db.upsert_cards([Card(id=f"plex:{i}", source="plex", kind="movie", library="films", title="T", size_bytes=1, meta=m) for i, m in ((1, {}), (2, {"trailer_key": "/k"}))])
    monkeypatch.setattr(plex, "trailer_url", lambda c, key: f"http://plex{key}")
    assert client.get("/api/trailer/plex:1").status_code == 404
    assert client.get("/api/trailer/plex:2").json() == {"url": "http://plex/k"}
