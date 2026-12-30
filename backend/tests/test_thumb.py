import httpx
from fastapi.testclient import TestClient

from app import db
from app.adapters import plex
from app.main import app
from app.models import Card

client = TestClient(app)


def card(i, size=5, **meta):
    return Card(id=f"plex:{i}", source="plex", kind="movie", library="films", title="A", year=2000, size_bytes=size, thumb_url="/selected", meta=meta)


def test_thumb_falls_back_to_a_readable_poster(tmp_path, monkeypatch):
    monkeypatch.setenv("SWEEPRR_DB", str(tmp_path / "test.db"))
    readable, real = {"/other"}, plex.client

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/photo/:/transcode":
            return httpx.Response(200 if req.url.params["url"] in readable else 404, content=b"jpg")
        if req.url.path == "/library/metadata/1/posters":
            return httpx.Response(200, json={"MediaContainer": {"Metadata": [{"key": "/other"}]}})
        return httpx.Response(404)  # plex:2 is no longer in Plex

    monkeypatch.setattr(plex, "client", lambda: real("http://plex", "t", transport=httpx.MockTransport(handler)))
    db.upsert_cards([card(1, overlay=True), card(2, overlay=True)])
    assert client.get("/api/thumb/plex:1").content == b"jpg"
    assert client.get("/api/thumb/plex:2").status_code == 404
    readable.add("/selected")
    assert client.get("/api/thumb/plex:2").status_code == 200


def test_choices_follow_a_renamed_file(tmp_path, monkeypatch):
    monkeypatch.setenv("SWEEPRR_DB", str(tmp_path / "test.db"))
    old = [card(1, size=10, imdb_id="tt1"), card(2, size=20, imdb_id="tt2"), card(3, size=30, imdb_id="tt3")]
    db.upsert_cards(old)
    for i in (1, 2, 3):
        db.set_action(f"plex:{i}", "delete")
    db.set_status("plex:1", "error", "fichier introuvable")
    # 1 renamed (new id, same size); 2 replaced by another file; 3 gone.
    monkeypatch.setattr(plex, "scan", lambda c: [card(11, size=10, imdb_id="tt1"), card(12, size=99, imdb_id="tt2")])
    client.post("/api/scan")
    assert {i["card"].id: i["status"] for i in db.list_queue()} == {"plex:11": "pending", "plex:2": "pending", "plex:3": "pending"}
    assert db.get_card("plex:1") is None


def test_delete_never_jumps_to_the_copy_that_stays(tmp_path, monkeypatch):
    monkeypatch.setenv("SWEEPRR_DB", str(tmp_path / "test.db"))
    def copy(i):
        return card(i, size=10, imdb_id="tt1", files=[{"path": f"/v/{i}.mkv", "size": 10}])
    db.upsert_cards(plex.mark_duplicates([copy(1), copy(2)]))
    db.set_action("plex:1", "delete")
    monkeypatch.setattr(plex, "scan", lambda c: [copy(2)])  # copy 1 removed by hand, copy 2 weighs the same
    client.post("/api/scan")
    assert db.queue_item("plex:2") is None
