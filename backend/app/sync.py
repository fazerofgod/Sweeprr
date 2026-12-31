"""Tell Radarr and Sonarr about every film and show of Plex, so that a lighter release can be searched for.

Unmonitored: nothing is searched, downloaded or moved. Only what they do not know yet is added, one by one.
"""

import logging
import threading
import time
from functools import partial

import httpx

from . import db, quarantine, services
from .adapters import plex, radarr, sonarr
from .adapters.sonarr import SonarrError, call

RETRY = 10 * 60  # seconds before another try when an app does not answer
SLOW = 3  # timeouts in a row before giving up on an app: a single one is that media's problem
log = logging.getLogger("sweeprr")
_wake = threading.Event()
_state: dict = {"running": False, "done": 0, "total": 0, "failed": 0, "skipped": 0, "eta_seconds": None, "error": None}


def enabled() -> bool:
    return (db.get_config("sync") or {}).get("enabled", True)


def status() -> dict:
    return {"enabled": enabled(), **_state}


def wake() -> None:
    _wake.set()


def _show_roots() -> list[str]:
    with plex.client() as c:
        r = c.get("/library/sections")
        r.raise_for_status()
    return [loc["path"].rstrip("/") for d in r.json()["MediaContainer"].get("Directory", []) if d["type"] == "show" for loc in d.get("Location", [])]


def _add_show(c: httpx.Client, imdb: str, folder: str) -> None:
    match = next((s for s in call(c, "GET", "/series/lookup", params={"term": f"imdb:{imdb}"}) if s.get("imdbId") == imdb), None)
    if not match:
        raise SonarrError("Sonarr ne trouve pas cette série")
    call(c, "POST", "/series", json=services.series_body(match, folder, call(c, "GET", "/qualityprofile")[0]["id"]))


def _missing(c: httpx.Client, app: str, wanted: dict) -> list[tuple]:
    if app == "radarr":
        known = {m.get("imdbId") for m in call(c, "GET", "/movie")}
        return [(i, files) for i, files in wanted.items() if i not in known]
    series = call(c, "GET", "/series")
    ids, paths = {s.get("imdbId") for s in series}, {s["path"].rstrip("/") for s in series}
    return [(i, folder) for i, folder in wanted.items() if i not in ids and folder not in paths]


def sync(stop: threading.Event) -> bool:
    """One pass. True when it must be tried again later."""
    # No media volume visible (development Mac, demo): the real Radarr and Sonarr are left alone.
    if not enabled() or not any(r.is_dir() for r in quarantine.roots()):
        return False
    cards = db.all_cards()
    films, skipped = {}, 0
    for c in cards:
        if c.kind != "movie":
            continue
        if imdb := c.meta.get("imdb_id"):
            films.setdefault(imdb, [f["path"] for f in c.meta.get("files", [])])
        else:
            skipped += 1
    errors, shows = [], {}
    _state.update(running=True, done=0, total=len(films), failed=0, skipped=skipped, eta_seconds=None, error=None)
    if any(c.kind == "season" for c in cards):
        try:
            shows = {imdb: folder for folder, imdb in services.shows(_show_roots()).items()}
        except (httpx.HTTPError, KeyError, ValueError):
            errors.append("Plex ne répond pas : les séries attendront")
    _state["total"] += len(shows)

    todo = []  # (app, [(imdb, files or folder)]): listed first, so that the time left counts both apps
    for app, wanted in (("radarr", films), ("sonarr", shows)):
        if not wanted:
            continue
        try:
            with sonarr.client(app) as c:
                missing = _missing(c, app, wanted)
                if app == "radarr":
                    radarr.roots(c, [files[0] for files in wanted.values() if files])
        except SonarrError as e:
            errors.append(str(e))
            continue
        _state["done"] += len(wanted) - len(missing)
        todo.append((app, missing))

    left, tried, started = sum(len(m) for _, m in todo), 0, time.monotonic()
    for app, missing in todo:
        try:
            with sonarr.client(app) as c:
                add, slow = partial(radarr.add if app == "radarr" else _add_show, c), 0
                again = set()
                for n, (imdb, where) in enumerate(missing):
                    if stop.is_set() or not enabled():
                        _state["eta_seconds"] = None
                        return False
                    try:
                        add(imdb, where)
                        slow = 0
                    except SonarrError as e:
                        slow = slow + 1 if isinstance(e.__cause__, httpx.TimeoutException) else 0
                        if isinstance(e.__cause__, httpx.HTTPError) and slow in (0, SLOW):
                            left -= len(missing) - n  # this app is out of reach: the other one goes on
                            raise
                        # Radarr was saving the same film itself, while refreshing its collection: once more, at the end.
                        if "constraint failed" in str(e) and imdb not in again:
                            again.add(imdb)
                            missing.append((imdb, where))
                            continue
                        log.warning("sync: %s %s refused: %s", app, imdb, e)
                        _state["failed"] += 1
                    except Exception:  # an unexpected answer about one media must not stop the others
                        log.exception("sync: %s %s failed", app, imdb)
                        _state["failed"] += 1
                    tried, left = tried + 1, left - 1
                    _state["done"] += 1
                    _state["eta_seconds"] = round((time.monotonic() - started) / tried * left)
        except SonarrError as e:
            errors.append(str(e))
    _state.update(eta_seconds=None, error=" ; ".join(errors) or None)
    return bool(errors)


def worker(stop: threading.Event) -> None:
    while not stop.is_set():
        _wake.clear()
        try:
            again = sync(stop)
        except Exception:  # nothing may end the thread
            log.exception("sync failed")
            _state["error"], again = "Synchronisation interrompue : voir le journal de Sweeprr", True
        _state["running"] = False
        _wake.wait(RETRY if again else None)


def start() -> threading.Event:
    stop = threading.Event()
    threading.Thread(target=worker, args=(stop,), daemon=True, name="sync").start()
    return stop


def shutdown(stop: threading.Event) -> None:
    stop.set()
    _wake.set()
