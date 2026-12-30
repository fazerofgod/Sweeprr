import os

import pytest
from fastapi.testclient import TestClient

from app import db, quarantine
from app.main import app
from app.models import Card

client = TestClient(app)


@pytest.fixture
def media(tmp_path, monkeypatch):
    vol = tmp_path / "volume1"
    film = vol / "Films" / "A (2000)"
    film.mkdir(parents=True)
    for n in ("A.mkv", "A.fr.srt", "A.nfo", "A.4k.mkv"):
        (film / n).write_text(n)
    monkeypatch.setenv("SWEEPRR_DB", str(tmp_path / "test.db"))
    monkeypatch.setenv("SWEEPRR_VOLUMES", str(vol))
    db.upsert_cards([Card(id="plex:1", source="plex", kind="movie", library="films", title="A", size_bytes=1,
                          meta={"files": [{"path": str(film / "A.mkv"), "size": 1}]})])
    return vol, film


def test_plan_sidecars_and_refusals(media, tmp_path):
    vol, film = media
    moves = dict(quarantine.plan([str(film / "A.mkv")], [vol]))
    assert sorted(p.name for p in moves) == ["A.fr.srt", "A.mkv", "A.nfo"]  # the other version stays
    assert moves[(film / "A.mkv").resolve()] == vol.resolve() / "Films" / ".quarantine" / "A (2000)" / "A.mkv"
    outside = tmp_path / "x.mkv"
    outside.write_text("x")
    with pytest.raises(quarantine.Refused):
        quarantine.plan([str(outside)], [vol])
    (vol / "root.mkv").write_text("x")
    with pytest.raises(quarantine.Refused):
        quarantine.plan([str(vol / "root.mkv")], [vol])
    with pytest.raises(quarantine.Refused):
        quarantine.plan([str(film / "missing.mkv")], [vol])


def test_move_all_rolls_back(media, monkeypatch):
    vol, film = media
    moves = quarantine.plan([str(film / "A.mkv")], [vol])
    real, calls = os.rename, []

    def flaky(src, dst):
        calls.append(src)
        if len(calls) == 2:
            raise OSError("disk full")
        real(src, dst)

    monkeypatch.setattr(quarantine.os, "rename", flaky)
    with pytest.raises(OSError):
        quarantine.move_all(moves)
    assert all(src.exists() for src, _ in moves)


def test_apply_restore_api(media):
    vol, film = media
    assert client.put("/api/queue/plex:1", json={"action": "delete"}).status_code == 204
    [item] = client.post("/api/apply", json={"card_ids": ["plex:1"]}).json()
    assert item["status"] == "quarantined"
    assert not (film / "A.mkv").exists() and (film / "A.4k.mkv").exists()
    assert (vol / "Films" / ".quarantine" / "A (2000)" / "A.fr.srt").exists()
    # locked while quarantined
    assert client.put("/api/queue/plex:1", json={"action": "keep"}).status_code == 409
    assert client.delete("/api/queue/plex:1").status_code == 409
    # applying twice is a no-op
    assert client.post("/api/apply", json={"card_ids": ["plex:1"]}).json()[0]["status"] == "quarantined"
    assert client.post("/api/restore/plex:1").status_code == 204
    assert (film / "A.mkv").read_text() == "A.mkv" and (film / "A.nfo").exists()
    assert client.get("/api/queue").json() == []
    assert client.post("/api/restore/plex:1").status_code == 404


def test_apply_error_is_recorded(media):
    vol, film = media
    (film / "A.mkv").unlink()
    client.put("/api/queue/plex:1", json={"action": "delete"})
    [item] = client.post("/api/apply", json={"card_ids": ["plex:1"]}).json()
    assert item["status"] == "error" and "introuvable" in item["error"]
    assert client.delete("/api/queue/plex:1").status_code == 204  # errors can be dropped


def test_apply_queues_compress(media):
    vol, film = media
    client.put("/api/queue/plex:1", json={"action": "compress", "options": {"level": 0, "video_kbps": 2000}})
    assert client.post("/api/apply", json={"card_ids": ["plex:1"]}).json()[0]["status"] == "queued"
    assert (film / "A.mkv").exists()  # nothing moves until the encoder runs
    assert client.delete("/api/queue/plex:1").status_code == 204  # still cancellable


def test_purge_api(media, tmp_path):
    vol, film = media
    client.put("/api/queue/plex:1", json={"action": "delete"})
    client.post("/api/apply", json={"card_ids": ["plex:1"]})
    usage = client.get("/api/quarantine").json()
    assert usage["files"] == 3 and usage["deleted"] == 1 and usage["bytes"] > 0
    assert client.post("/api/quarantine/purge", json={"confirm": "oui"}).status_code == 422  # must type VIDER
    assert client.post("/api/quarantine/purge", json={"confirm": "VIDER"}).json()["files"] == 3
    q = vol / "Films" / ".quarantine"
    assert q.is_dir() and not any(q.iterdir())  # files and emptied folders gone, .quarantine kept
    assert (film / "A.4k.mkv").exists()  # the other version was never touched
    assert db.get_card("plex:1") is None and client.get("/api/queue").json() == []
    assert client.get("/api/quarantine").json()["files"] == 0


def test_purge_refuses_outside_quarantine(media, tmp_path):
    vol, film = media
    with pytest.raises(quarantine.Refused):
        quarantine.purge([film / "A.mkv"], [vol])
    assert (film / "A.mkv").exists()


def test_sidecars_of_another_version_stay(media):
    vol, film = media
    (film / "A.4k.fr.srt").write_text("x")
    assert [p.name for p in quarantine.sidecars(film / "A.mkv")] == ["A.fr.srt", "A.nfo"]
    assert [p.name for p in quarantine.sidecars(film / "A.4k.mkv")] == ["A.4k.fr.srt"]


def test_partial_delete_api(media):
    vol, film = media
    two = [{"path": str(film / "A.mkv"), "size": 1}, {"path": str(film / "A.4k.mkv"), "size": 1}]
    db.upsert_cards([Card(id="plex:1", source="plex", kind="movie", library="films", title="A", size_bytes=2, meta={"files": two})])
    bad = [{"files": [str(film / "A.nfo")]}, {"files": [two[0]["path"], two[1]["path"]]}]  # not a video of the card / every file
    for opts in bad:
        assert client.put("/api/queue/plex:1", json={"action": "delete", "options": opts}).status_code == 422
    assert client.put("/api/queue/plex:1", json={"action": "keep", "options": {"files": [two[0]["path"]]}}).status_code == 422
    assert client.put("/api/queue/plex:1", json={"action": "delete", "options": {"files": [two[0]["path"]]}}).status_code == 204
    assert client.get("/api/queue").json()[0]["options"] == {"files": [two[0]["path"]]}
    client.post("/api/apply", json={"card_ids": ["plex:1"]})
    assert not (film / "A.mkv").exists() and not (film / "A.fr.srt").exists()
    assert (film / "A.4k.mkv").exists()  # the copy kept
    assert client.post("/api/restore/plex:1").status_code == 204
    assert (film / "A.mkv").exists() and (film / "A.fr.srt").exists()
