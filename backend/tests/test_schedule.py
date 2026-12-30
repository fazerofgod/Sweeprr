from datetime import datetime

import httpx
import pytest
from fastapi.testclient import TestClient

from app import schedule
from app.adapters import plex
from app.main import app

client = TestClient(app)
URL = "/api/settings/encoder"


@pytest.fixture(autouse=True)
def fresh(tmp_path, monkeypatch):
    monkeypatch.setenv("SWEEPRR_DB", str(tmp_path / "test.db"))
    for name, value in {"_checked": float("-inf"), "_playing": False, "_busy": False, "_calm_since": None, "_cpu": None}.items():
        monkeypatch.setattr(schedule, name, value)


def test_windows():
    w = [schedule.Window(start="23:00", end="07:00"), schedule.Window(start="13:00", end="17:30")]
    got = {t: schedule.closed_until(w, datetime.fromisoformat(f"2026-12-30 {t}")) for t in ("22:59", "23:00", "03:00", "07:00", "13:00", "17:29", "17:30")}
    assert got == {"22:59": "23:00", "23:00": None, "03:00": None, "07:00": "13:00", "13:00": None, "17:29": None, "17:30": "23:00"}
    assert schedule.closed_until([schedule.Window(start="01:00", end="08:00")], datetime(2026, 12, 30, 9)) == "01:00"  # tomorrow
    assert schedule.closed_until([schedule.Window(start="05:00", end="05:00")], datetime(2026, 12, 30, 9)) is None  # all day


def test_api():
    o = client.get(URL).json()
    assert o == {**schedule.Options().model_dump(), "hold": None} and not o["windows_on"]  # everything off by default
    assert client.put(URL, json={**o, "paused": True}).json()["hold"]
    assert client.get("/api/stats").json()["hold"]
    now = datetime.now().strftime("%H:%M")
    shut = {"start": "00:00", "end": "00:01"} if now >= "12:00" else {"start": "23:58", "end": "23:59"}
    assert "hors plage" in client.put(URL, json={**o, "windows_on": True, "windows": [shut]}).json()["hold"]
    for bad in ([], [{"start": "24:00", "end": "07:00"}], [{"start": "", "end": "07:00"}]):
        assert client.put(URL, json={**o, "windows": bad}).status_code == 422
    assert client.get(URL).json()["windows"] == [shut]  # refused values change nothing


@pytest.mark.parametrize("answer, expected", [
    (httpx.Response(200, json={"MediaContainer": {"size": 0}}), None),
    (httpx.Response(200, json={"MediaContainer": {"Metadata": [{"type": "track"}]}}), None),
    (httpx.Response(200, json={"MediaContainer": {"Metadata": [{"type": "track"}, {"type": "movie"}]}}), "lecture Plex en cours"),
    (httpx.Response(401), None),
    (httpx.ConnectError("down"), None),
])
def test_plex_playback(monkeypatch, answer, expected):
    def handler(req):
        assert req.url.path == "/status/sessions"
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(plex, "client", lambda: httpx.Client(base_url="http://plex", transport=httpx.MockTransport(handler)))
    schedule.watch()
    assert schedule.hold() is None  # option off: Plex is not even asked
    monkeypatch.setattr(schedule, "_checked", float("-inf"))
    schedule.save(schedule.Options(pause_on_play=True))
    schedule.watch()
    assert schedule.hold() == expected


def test_idle_only(tmp_path, monkeypatch):
    schedule.save(schedule.Options(idle_only=True))
    monkeypatch.setattr(schedule, "PROC", tmp_path)
    (tmp_path / "42").mkdir()
    clock = [0.0]
    monkeypatch.setattr(schedule.time, "monotonic", lambda: clock[0])
    total = [0, 0, 0]  # others, ours, idle

    def step(others, ours, pid=42):
        """30 s later: percentages of the whole CPU."""
        clock[0] += 30
        for i, v in enumerate((others, ours, 100 - others - ours)):
            total[i] += v
        (tmp_path / "stat").write_text(f"cpu  {total[0] + total[1]} 0 0 {total[2]} 0 0 0 0 0 0\ncpu0 1 1\n")
        (tmp_path / "42" / "stat").write_text(f"42 (ff mpeg) R {' '.join(['0'] * 10)} {total[1]} 0 0\n")
        schedule.watch(pid)
        return schedule.hold() is not None

    assert not step(5, 0)  # first look
    assert not step(5, 90)  # our own ffmpeg does not count
    assert step(60, 10)
    assert all(step(5, 0) for _ in range(10))  # needs 5 minutes of calm...
    assert not step(5, 0)  # ...then resumes
    assert step(60, 0)
    assert step(5, 0, pid=43)  # vanished ffmpeg: no crash, verdict kept
    schedule.save(schedule.Options())
    assert not step(60, 0)
