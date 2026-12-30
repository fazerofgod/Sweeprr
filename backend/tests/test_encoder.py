import json
import os
import stat
import subprocess
import sys
import threading
import time

import pytest
from fastapi.testclient import TestClient

from app import db, encoder, schedule
from app.main import app
from app.models import Card

client = TestClient(app)

PROBE = {"format": {"duration": "100.0"}, "streams": [
    {"codec_type": "video", "codec_name": "h264"},
    {"codec_type": "audio", "codec_name": "dts", "channels": 6},
    {"codec_type": "audio", "codec_name": "ac3", "channels": 2},
    {"codec_type": "subtitle", "codec_name": "mov_text"},
]}


@pytest.fixture
def fake_ffmpeg(tmp_path, monkeypatch):
    """ffprobe answers PROBE; ffmpeg writes a small output file and reports progress."""
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    scripts = {
        "ffprobe": f"import json; print(json.dumps({PROBE!r}))",
        "ffmpeg": "import sys, os\nif os.environ.get('FAIL'): sys.exit('boom')\nsys.argv[-1] != '-' and open(sys.argv[-1], 'w').write('enc')\nprint('out_time_us=50000000')",
    }
    for name, code in scripts.items():
        p = bin_ / name
        p.write_text(f"#!{sys.executable}\n{code}\n")
        p.chmod(p.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{bin_}{os.pathsep}{os.environ['PATH']}")


@pytest.fixture
def card(tmp_path, monkeypatch, fake_ffmpeg):
    vol = tmp_path / "volume1"
    film = vol / "Films" / "B"
    film.mkdir(parents=True)
    (film / "B.avi").write_text("x" * 1000)
    (film / "B.fr.srt").write_text("sub")
    monkeypatch.setenv("SWEEPRR_DB", str(tmp_path / "test.db"))
    monkeypatch.setenv("SWEEPRR_VOLUMES", str(vol))
    db.upsert_cards([Card(id="plex:2", source="plex", kind="movie", library="films", title="B", size_bytes=1000,
                          meta={"files": [{"path": str(film / "B.avi"), "size": 1000}]})])
    client.put("/api/queue/plex:2", json={"action": "compress", "options": {"level": 0, "video_kbps": 2000}})
    client.post("/api/apply", json={"card_ids": ["plex:2"]})
    return vol, film


def test_command_audio_and_subs():
    cmd = encoder.command(encoder.Path("a.mp4"), encoder.Path("b.mkv"), PROBE, 2000)
    assert cmd[cmd.index("-c:v") + 1] == "hevc_vaapi" and "2000k" in cmd and "3000k" in cmd
    assert cmd[cmd.index("-c:a:0") + 1 : cmd.index("-c:a:0") + 4] == ["aac", "-b:a:0", "384k"]  # dts 5.1 -> AAC
    assert cmd[cmd.index("-c:a:1") + 1] == "copy"  # ac3 kept
    assert cmd[cmd.index("-c:s:0") + 1] == "srt" and cmd[-1] == "b.mkv"


def test_encode_swap_and_restore(card):
    vol, film = card
    assert encoder.process("plex:2") == 3
    assert (film / "B.mkv").read_text() == "enc" and not (film / "B.avi").exists()
    assert (film / "B.fr.srt").exists()  # sidecars stay with the new file
    assert (vol / "Films" / ".quarantine" / "B" / "B.avi").exists()
    assert not list(film.glob(".sweeprr-tmp-*"))
    db.set_status("plex:2", "encoded", after_bytes=3)
    assert client.delete("/api/queue/plex:2").status_code == 409
    assert client.post("/api/restore/plex:2").status_code == 204
    assert (film / "B.avi").read_text() == "x" * 1000 and not (film / "B.mkv").exists()
    assert (vol / "Films" / ".quarantine" / "B" / "B.reencode.mkv").exists()


def test_encode_failure_keeps_original(card, monkeypatch):
    vol, film = card
    monkeypatch.setenv("FAIL", "1")
    with pytest.raises(encoder.Failed, match="boom"):
        encoder.process("plex:2")
    assert (film / "B.avi").exists() and not list(film.glob(".sweeprr-tmp-*")) and not (film / "B.mkv").exists()


def test_refuses_bigger_output(card):
    vol, film = card
    (film / "B.avi").write_text("x")  # smaller than the fake 3-byte output
    with pytest.raises(encoder.Failed, match="plus léger"):
        encoder.process("plex:2")
    assert (film / "B.avi").read_text() == "x"


def test_worker_marks_error_and_moves_on(card, monkeypatch):
    monkeypatch.setenv("FAIL", "1")
    db.set_status("plex:2", "queued")
    stop = encoder.threading.Event()
    monkeypatch.setattr(stop, "wait", lambda t: stop.is_set() or (db.next_queued() is None and stop.set()))
    encoder.worker(stop)
    [item] = client.get("/api/queue").json()
    assert item["status"] == "error" and "boom" in item["error"]


def test_detect_picks_first_working_driver(fake_ffmpeg, monkeypatch):
    assert encoder.detect() == "iHD"
    monkeypatch.setenv("FAIL", "1")
    assert encoder.detect() is None


def test_10bit_sources_converted_on_gpu():
    cmd = encoder.command(encoder.Path("a.mkv"), encoder.Path("b.mkv"), PROBE, 2000)
    assert cmd[cmd.index("-vf") + 1].endswith("scale_vaapi=format=nv12")


def test_no_encoder_rejects_reductions(card, monkeypatch):
    monkeypatch.setattr(encoder, "state", "unavailable")
    client.put("/api/queue/plex:2", json={"action": "compress", "options": {"level": 0, "video_kbps": 2000}})
    [item] = client.post("/api/apply", json={"card_ids": ["plex:2"]}).json()
    assert item["status"] == "error" and "encodeur" in item["error"]
    assert client.get("/api/stats").json()["encoder"] == "unavailable"


SLOW = """import sys, time
for i in range(1, 11):
    print(f'out_time_us={i}0000000', flush=True)
    time.sleep(0.05)
open(sys.argv[-1], 'w').write('enc')"""


@pytest.fixture
def slow_ffmpeg(tmp_path, card, monkeypatch):
    (tmp_path / "bin" / "ffmpeg").write_text(f"#!{sys.executable}\n{SLOW}\n")
    monkeypatch.setattr(encoder, "TICK", 0.02)
    monkeypatch.setattr(schedule, "watch", lambda pid=None: None)
    held = []
    monkeypatch.setattr(schedule, "hold", lambda: held[0] if held else None)
    return held


def wait_for(check, timeout=10):
    end = time.monotonic() + timeout
    while not check():
        assert time.monotonic() < end, "timeout"
        time.sleep(0.01)


def frozen():
    p = encoder._proc
    return bool(p) and subprocess.run(["ps", "-o", "stat=", "-p", str(p.pid)], capture_output=True, text=True).stdout.startswith("T")


def test_hold_freezes_then_resumes_the_same_encode(card, slow_ffmpeg):
    vol, film = card
    out = []
    t = threading.Thread(target=lambda: out.append(encoder.process("plex:2")))
    t.start()
    wait_for(lambda: encoder.progress.get("plex:2"))
    slow_ffmpeg.append("hors plage")
    wait_for(frozen)
    pid, at = encoder._proc.pid, encoder.progress["plex:2"]
    time.sleep(0.3)
    assert encoder.progress["plex:2"] - at <= 0.1 and t.is_alive()  # at most one line already in the pipe
    slow_ffmpeg.clear()
    wait_for(lambda: encoder.progress["plex:2"] > at + 0.1 or not t.is_alive())
    assert encoder._proc is None or encoder._proc.pid == pid
    t.join(10)
    assert out == [3] and (film / "B.mkv").read_text() == "enc"
    encoder.progress.clear()


def test_worker_waits_then_shutdown_ends_a_frozen_encode(card, slow_ffmpeg):
    vol, film = card
    slow_ffmpeg.append("hors plage")
    stop = threading.Event()
    t = threading.Thread(target=encoder.worker, args=(stop,))
    t.start()
    time.sleep(0.2)
    assert db.queue_item("plex:2")[1] == "queued"  # nothing starts while held
    slow_ffmpeg.clear()
    wait_for(lambda: encoder.progress.get("plex:2"))
    slow_ffmpeg.append("hors plage")
    wait_for(frozen)
    encoder.shutdown(stop)
    t.join(10)
    assert not t.is_alive() and db.queue_item("plex:2")[1] == "queued"
    assert (film / "B.avi").exists() and not list(film.glob(".sweeprr-tmp-*"))
