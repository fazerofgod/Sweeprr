"""Replace a season by a lighter release: Sonarr downloads, renames and swaps; Sweeprr follows and unblocks the import.

Sonarr refuses to import a file it scores lower than the current one, which is often the case of a lighter one.
Only then, and once everything is downloaded and checked, Sweeprr asks for a manual import.
Sweeprr never deletes a file here: Sonarr does, when the new version is ready to take its place.
"""

import hashlib
import logging
import threading
import time
from datetime import datetime

import httpx

from . import db
from .adapters import plex, sonarr
from .adapters.sonarr import SonarrError, call
from .models import Card

TICK = 30  # seconds between two looks at Sonarr, only while something is being replaced
LOST = 15 * 60  # seconds without any trace of the download before giving up
# The only refusals a manual import may override: "the new file is not better", which is the whole point here.
NOT_BETTER = ("Not an upgrade for existing", "Not a Custom Format upgrade", "Not a quality revision upgrade")
CODEC = {"x265": "hevc", "h265": "hevc", "x264": "h264", "h264": "h264", "av1": "av1"}  # Sonarr name -> Plex name

progress: dict[str, float] = {}  # card_id -> 0..1, read by GET /api/queue
_found: dict[str, tuple[dict, dict]] = {}  # last search per card: only what it returned can be downloaded


def search(card: Card) -> dict:
    with sonarr.client() as c:
        where, out = sonarr.lighter(c, card)
    # C411 puts the user's API key inside the guid: it stays here, the app only gets a fingerprint.
    known = {hashlib.sha256(r["guid"].encode()).hexdigest()[:24]: r for r in out["results"]}
    _found[card.id] = (where, {(r["indexerId"], i): r for i, r in known.items()})
    return {**out, "results": [{**r, "guid": i} for i, r in known.items()]}


def start_replacement(card: Card, indexer_id: int, guid: str) -> None:
    where, releases = _found.get(card.id, ({}, {}))
    release = releases.get((indexer_id, guid))
    if not release:
        raise SonarrError("Recherche expirée : relance-la")
    old = [f["id"] for f in where["files"]]
    with sonarr.client() as c:
        episodes = call(c, "GET", "/episode", params={"seriesId": where["series_id"], "seasonNumber": where["season"]})
        job = {
            "series_id": where["series_id"],
            "season": where["season"],
            "title": release["title"],
            "size": release["sizeBytes"],
            "old_size": sum(f["size"] for f in where["files"]),
            "old_files": old,
            "episodes": [e["id"] for e in episodes if e.get("episodeFileId") in old],
        }
        if not job["episodes"]:
            raise SonarrError("La saison a changé dans Sonarr : relance la recherche")
        # Saved before the download starts: a restart or a lost answer still leaves something to follow.
        if not db.add_replacement(card.id, job):
            raise SonarrError("Remplacement déjà en cours")
        try:
            call(c, "POST", "/release", json={"guid": release["guid"], "indexerId": indexer_id})
        except SonarrError as e:
            if isinstance(e.__cause__, httpx.TimeoutException):
                return  # maybe started: the follow-up finds it, or gives up after LOST
            db.drop_replacement(card.id)
            raise
    _found.pop(card.id, None)


def _importable(files: list[dict], job: dict, waiting: set[int]) -> list[dict]:
    """Files to import by hand, covering every waiting episode; raises rather than import a partial or doubtful season."""
    if sum(f["size"] for f in files) >= job["old_size"]:
        raise SonarrError("La version téléchargée n'est pas plus légère")
    chosen, covered, refused = [], set(), None
    for f in sorted(files, key=lambda f: -f["size"]):
        ids = {e["id"] for e in f.get("episodes") or []}
        if not ids & waiting or ids & covered:
            continue
        bad = [r["reason"] for r in f.get("rejections") or [] if not r["reason"].startswith(NOT_BETTER)]
        if (f.get("series") or {}).get("id") != job["series_id"] or f.get("seasonNumber") != job["season"]:
            bad.append("mauvaise série ou saison")
        if bad:
            refused = refused or bad[0]
            continue
        chosen.append(f)
        covered |= ids
    if waiting - covered:
        raise SonarrError(f"Import refusé, l'ancienne version reste en place : {refused or 'il manque des épisodes'}")
    return chosen


def _download_id(c, job: dict, created: float) -> str | None:
    params = {"seriesId": job["series_id"], "seasonNumber": job["season"]}
    for h in call(c, "GET", "/history/series", params=params):
        when = datetime.fromisoformat(h["date"].replace("Z", "+00:00")).timestamp()
        if h["eventType"] == "grabbed" and h.get("sourceTitle") == job["title"] and when > created - 300:
            return h.get("downloadId")
    return None


def _finish(c, card_id: str, job: dict) -> None:
    card = db.get_card(card_id)
    if card:
        plex.refresh(card)  # the old folder too: the new files may live in another one
        files = [f for f in call(c, "GET", "/episodefile", params={"seriesId": job["series_id"]}) if f["seasonNumber"] == job["season"]]
        card.meta["files"] = [{"path": f["path"], "size": f["size"]} for f in files]
        card.size_bytes, card.path = sum(f["size"] for f in files), plex._path(card.meta["files"])
        codec = ((files[0].get("mediaInfo") or {}).get("videoCodec") or "").lower()
        # Bitrates are the old ones: unknown until the library is read again.
        card.meta |= {"codec": CODEC.get(codec, card.meta.get("codec")), "bitrate": None, "video_bitrate": None}
        db.upsert_cards([card])
        plex.refresh(card)
    progress.pop(card_id, None)
    db.set_replacement(card_id, "done")


def step(c, card_id: str, job: dict, created: float, seen: float) -> None:
    """One look at one replacement."""
    params = {"seriesId": job["series_id"], "seasonNumber": job["season"]}
    now = {e["id"]: e.get("episodeFileId") or 0 for e in call(c, "GET", "/episode", params=params)}
    waiting = {e for e in job["episodes"] if not now.get(e) or now[e] in job["old_files"]}
    if not waiting:
        return _finish(c, card_id, job)

    if job.get("command"):  # manual import asked: a season copied to another volume takes minutes
        status = call(c, "GET", f"/command/{job['command']}")["status"]
        if status in ("queued", "started"):
            return db.set_replacement(card_id, "importing")
        raise SonarrError(f"Import incomplet dans Sonarr ({len(waiting)} épisode(s) manquant(s)) : à terminer dans Sonarr, Activité")

    if not job.get("download_id"):
        job["download_id"] = _download_id(c, job, created)
    item = job["download_id"] and next(
        (q for q in call(c, "GET", "/queue/details", params={"seriesId": job["series_id"]}) if q.get("downloadId") == job["download_id"]), None
    )
    if not item:
        if time.time() - seen > LOST:
            raise SonarrError("Téléchargement introuvable dans Sonarr (retiré ?) : l'ancienne version reste en place")
        return db.set_replacement(card_id, "queued", job, touch=False)

    if item.get("size"):
        progress[card_id] = 1 - float(item.get("sizeleft") or 0) / float(item["size"])
    state = item.get("trackedDownloadState")
    if state in ("failed", "failedPending", "ignored"):
        raise SonarrError(f"Téléchargement en échec : {item.get('errorMessage') or 'voir Sonarr'}")
    # "Pending" without a message: Sonarr has not tried yet.
    if state == "importBlocked" or (state == "importPending" and item.get("statusMessages")):
        files = call(c, "GET", "/manualimport", params={"downloadId": job["download_id"], "filterExistingFiles": False})
        chosen = _importable(files, job, waiting)
        keys = ("path", "folderName", "quality", "languages", "releaseGroup", "indexerFlags", "releaseType")
        body = [
            {k: f[k] for k in keys if k in f}
            | {"seriesId": job["series_id"], "episodeIds": [e["id"] for e in f["episodes"]], "downloadId": job["download_id"]}
            for f in chosen
        ]
        job["command"] = call(c, "POST", "/command", json={"name": "ManualImport", "importMode": "auto", "files": body})["id"]
        return db.set_replacement(card_id, "importing", job)
    db.set_replacement(card_id, "importing" if state in ("importing", "importPending", "imported") else "downloading", job)


def tick() -> None:
    jobs = db.active_replacements()
    if not jobs:
        return
    try:
        with sonarr.client() as c:
            call(c, "GET", "/system/status")
            for card_id, job, created, seen in jobs:
                try:
                    step(c, card_id, job, created, seen)
                except SonarrError as e:
                    if isinstance(e.__cause__, httpx.HTTPError):
                        raise  # Sonarr went away: nothing wrong with this replacement
                    progress.pop(card_id, None)
                    db.set_replacement(card_id, "error", error=str(e)[:500])
    except SonarrError:
        for card_id, *_ in jobs:  # Sonarr unreachable: the "lost" countdown does not run meanwhile
            db.touch_replacement(card_id)


def worker(stop: threading.Event) -> None:
    while not stop.wait(TICK):
        try:
            tick()
        except Exception:  # an unexpected answer must not end the follow-up
            logging.getLogger("sweeprr").exception("replacement follow-up failed")


def start() -> threading.Event:
    stop = threading.Event()
    threading.Thread(target=worker, args=(stop,), daemon=True, name="replace").start()
    return stop
