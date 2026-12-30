from fastapi.testclient import TestClient

from app import db
from app.main import app
from app.models import Card

client = TestClient(app)


def test_min_size(tmp_path, monkeypatch):
    monkeypatch.setenv("SWEEPRR_DB", str(tmp_path / "test.db"))
    db.upsert_cards([Card(id=f"plex:{n}", source="plex", kind="movie", library="films", title="T", size_bytes=n * 10**9) for n in (1, 3)])
    assert len(client.get("/api/cards").json()) == 2
    assert [c["id"] for c in client.get(f"/api/cards?min_size={2 * 10**9}").json()] == ["plex:3"]
