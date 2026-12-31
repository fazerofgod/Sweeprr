import pytest

from app import db
from app.models import Card


@pytest.fixture(autouse=True)
def tmp_db(tmp_path, monkeypatch):
    monkeypatch.setenv("SWEEPRR_DB", str(tmp_path / "test.db"))


def card(id, library="films", title="T"):
    return Card(id=id, source="plex", kind="movie", library=library, title=title, size_bytes=1)


def ids(cards):
    return [c.id for c in cards]


def test_upsert_then_list():
    db.upsert_cards([card("plex:1"), card("plex:2")])
    db.upsert_cards([card("plex:1", title="New")])
    cards = db.list_cards(None, 20, 0)
    assert ids(cards) == ["plex:1", "plex:2"]
    assert cards[0].title == "New"
    assert ids(db.list_cards(None, 1, 1)) == ["plex:2"]


def test_filter_by_library():
    db.upsert_cards([card("plex:1"), card("plex:2", "series")])
    assert ids(db.list_cards("series", 20, 0)) == ["plex:2"]


def test_queued_excluded():
    db.upsert_cards([card("plex:1"), card("plex:2")])
    with db.connect() as conn:
        conn.execute("INSERT INTO queue (card_id, action, created_at) VALUES ('plex:1', 'keep', 0)")
    assert ids(db.list_cards(None, 20, 0)) == ["plex:2"]
    assert ids(db.list_cards(None, 20, 0, exclude_queued=False)) == ["plex:2", "plex:1"]


def test_card_without_any_file_left_is_forgotten(tmp_path, monkeypatch):
    monkeypatch.setenv("SWEEPRR_DB", str(tmp_path / "forget.db"))
    files = [{"path": "/v/F/a.mkv", "size": 3}, {"path": "/v/F/b.mkv", "size": 2}]
    db.upsert_cards([Card(id="plex:1", source="plex", kind="movie", library="films", title="A", size_bytes=5, meta={"files": files})])
    db.forget_files("plex:1", ["/v/F/a.mkv"])
    assert db.get_card("plex:1").size_bytes == 2
    db.forget_files("plex:1", ["/v/F/b.mkv"])
    assert db.get_card("plex:1") is None
