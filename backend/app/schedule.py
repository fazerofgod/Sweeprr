"""When the NAS may re-encode: pause button, daily time windows, no Plex playback, NAS otherwise idle. All off by default.

The encoder threads call watch() then hold() every few seconds; the API only calls hold().
"""

import logging
import time
from datetime import datetime
from pathlib import Path

import httpx
from pydantic import BaseModel, Field

from . import db
from .adapters import plex

EVERY = 30  # seconds between two looks at Plex and the CPU
BUSY = 0.25  # share of the whole CPU used by everything but our ffmpeg (DS918+ at rest: 3 to 7 %)
CALM = 300  # seconds below BUSY before encoding again

HHMM = r"^([01]\d|2[0-3]):[0-5]\d$"
PROC = Path("/proc")  # in a container, /proc/stat still counts the whole NAS


class Window(BaseModel):
    start: str = Field(pattern=HHMM)
    end: str = Field(pattern=HHMM)  # before start = the next morning; same as start = all day


class Options(BaseModel):
    paused: bool = False
    windows_on: bool = False
    windows: list[Window] = Field([Window(start="01:00", end="08:00")], min_length=1, max_length=12)
    pause_on_play: bool = False
    idle_only: bool = False


_checked = float("-inf")
_playing = False
_busy = False
_calm_since: float | None = None
_cpu: tuple[int | None, int, int] | None = None  # pid, ticks used by the others, all ticks


def load() -> Options:
    return Options.model_validate(db.get_config("encoder") or {})


def save(o: Options) -> None:
    db.set_config("encoder", o.model_dump())


def closed_until(windows: list[Window], now: datetime | None = None) -> str | None:
    """Next opening time when outside every window, None when encoding is allowed."""
    t = (now or datetime.now()).strftime("%H:%M")  # container clock: TZ in docker-compose.yml
    for w in windows:
        if w.start <= t < w.end if w.start < w.end else t >= w.start or t < w.end:
            return None
    starts = sorted(w.start for w in windows)
    return next((x for x in starts if x > t), starts[0])


def playing() -> bool:
    """Someone has a video open in Plex (paused counts: it will resume). Plex unreachable = nobody is watching."""
    try:
        with plex.client() as c:
            r = c.get("/status/sessions", timeout=5)
        r.raise_for_status()
        return any(m.get("type") != "track" for m in r.json()["MediaContainer"].get("Metadata", []))
    except (httpx.HTTPError, ValueError, KeyError):
        return False


def _ticks(pid: int | None) -> tuple[int | None, int, int]:
    v = [int(x) for x in (PROC / "stat").read_text().split("\n", 1)[0].split()[1:9]]
    own = 0
    try:
        if pid:
            f = (PROC / str(pid) / "stat").read_text().rsplit(")", 1)[1].split()
            own = int(f[11]) + int(f[12])  # utime + stime
    except OSError:
        pid = None  # ffmpeg just ended
    return pid, sum(v) - v[3] - v[4] - own, sum(v)  # v[3], v[4]: idle, iowait


def _watch_cpu(pid: int | None, now: float) -> None:
    global _cpu, _busy, _calm_since
    prev, _cpu = _cpu, _ticks(pid)
    if not prev or prev[0] != pid or _cpu[2] <= prev[2]:
        return  # first look, or another ffmpeg since: nothing to compare with
    if (_cpu[1] - prev[1]) / (_cpu[2] - prev[2]) > BUSY:
        _busy, _calm_since = True, None
    elif _busy:
        _calm_since = _calm_since or now
        if now - _calm_since >= CALM:
            _busy, _calm_since = False, None


def watch(pid: int | None = None) -> None:
    """Look at Plex and the CPU, at most every EVERY seconds. pid = our running ffmpeg."""
    global _checked, _playing, _busy, _calm_since, _cpu
    now = time.monotonic()
    if now - _checked < EVERY:
        return
    _checked = now
    try:
        o = load()
        _playing = o.pause_on_play and playing()
        if o.idle_only:
            _watch_cpu(pid, now)
        else:
            _cpu, _busy, _calm_since = None, False, None
    except Exception:  # must not kill the thread that can unfreeze ffmpeg
        logging.getLogger("sweeprr").exception("Plex / CPU check failed")


def hold() -> str | None:
    """Why encoding must wait right now (shown as is in the app), else None. Never raises, same reason."""
    try:
        o = load()
        if o.paused:
            return "demandé dans le menu"
        if o.windows_on and (at := closed_until(o.windows)):
            return f"hors plage horaire, reprise à {at}"
        if o.pause_on_play and _playing:
            return "lecture Plex en cours"
        if o.idle_only and _busy:
            return "NAS occupé, reprise après 5 min de calme"
    except Exception:
        logging.getLogger("sweeprr").exception("encoding schedule unreadable: not holding")
    return None
