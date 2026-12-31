"""Replace a season or an episode (Sonarr) or a film (Radarr) by another release: they download, rename and swap; Sweeprr follows
and unblocks the import. A film goes through the same steps: its only "episode" is the film itself.

Sonarr refuses to import a file it scores lower than the current one, which is often the case of a lighter one.
Only then, and once everything is downloaded and checked, Sweeprr asks for a manual import.
Sweeprr never deletes a file here: Sonarr or Radarr does, when the new version is ready to take its place. A film
file Radarr did not manage stays, and is then proposed for deletion in the review.
"""

import hashlib
import logging
import threading
import time
from datetime import datetime
from pathlib import Path

import httpx

from . import db
from .adapters import plex, radarr, sonarr
from .adapters.sonarr import SonarrError, call
from .models import Card

TICK = 30  # seconds between two looks at Sonarr and Radarr, only while something is being replaced
LOST = 15 * 60  # seconds without any trace of the download before giving up
# The only refusals a manual import may override: "the new file is not better", which is the whole point here.
NOT_BETTER = ("Not an upgrade for existing", "Not a Custom Format upgrade", "Not a quality revision upgrade")
CODEC = {"x265": "hevc", "h265": "hevc", "x264": "h264", "h264": "h264", "av1": "av1"}  # Sonarr/Radarr name -> Plex name

progress: dict[str, float] = {}  # card_id -> 0..1, read by GET /api/queue
_found: dict[str, tuple[dict, dict]] = {}  # last search per card: only what it returned can be downloaded


def _app(card: Card) -> str:
    return "radarr" if card.kind == "movie" else "sonarr"


def search(card: Card) -> dict:
    app = _app(card)
    with sonarr.client(app) as c:
        where, out = (radarr if app == "radarr" else sonarr).lighter(c, card)
    # C411 puts the user's API key inside the guid: it stays here, the app only gets a fingerprint.
    known = {hashlib.sha256(r["guid"].encode()).hexdigest()[:24]: r for r in out["results"]}
    _found[card.id] = (where, {(r["indexerId"], i): r for i, r in known.items()})
    return {**out, "results": [{**r, "guid": i} for i, r in known.items()]}


def start_replacement(card: Card, indexer_id: int, guid: str) -> None:
    where, releases = _found.get(card.id, ({}, {}))
    release = releases.get((indexer_id, guid))
    if not release:
        raise SonarrError("Recherche expirée : relance-la")
    if release["blocked"]:
        raise SonarrError(f"Release non téléchargeable : {release['blocked']}")
    app = _app(card)
    job = {"app": app, "title": release["title"], "size": release["sizeBytes"]}
    with sonarr.client(app) as c:
        if app == "radarr":
            movie, paths = where["movie_id"], [f["path"] for f in card.meta.get("files", [])]
            old = [f["id"] for f in radarr.managed(c, movie, paths)]
            job |= {"movie_id": movie, "old_size": card.size_bytes, "old_files": old, "old_paths": paths, "episodes": [movie]}
        else:
            old = [f["id"] for f in where["files"]]
            episodes = call(c, "GET", "/episode", params={"seriesId": where["series_id"], "seasonNumber": where["season"]})
            job |= {
                "series_id": where["series_id"],
                "season": where["season"],
                "old_size": sum(f["size"] for f in where["files"]),
                "old_files": old,
                "episodes": [e["id"] for e in episodes if e.get("episodeFileId") in old],
            }
            if card.kind == "episode":
                job |= {"episode": True, "old_paths": [f["path"] for f in where["files"]]}
            # An episode release was checked against these exact episodes.
            if not job["episodes"] or (card.kind == "episode" and set(job["episodes"]) != set(where["episodes"])):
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
    """Files to import by hand, covering every waiting episode; raises rather than import a partial or doubtful season.
    A film takes a single file: the biggest acceptable one."""
    film = job.get("app") == "radarr"
    chosen, covered, refused = [], set(), None
    for f in sorted(files, key=lambda f: -f["size"]):
        ids = set(job["episodes"]) if film else {e["id"] for e in f.get("episodes") or []}
        if not ids & waiting or ids & covered:
            continue
        bad = [r["reason"] for r in f.get("rejections") or [] if not r["reason"].startswith(NOT_BETTER)]
        if film and (f.get("movie") or {}).get("id") != job["movie_id"]:
            bad.append("mauvais film")
        elif not film and ((f.get("series") or {}).get("id") != job["series_id"] or f.get("seasonNumber") != job["season"]):
            bad.append("mauvaise série ou saison")
        if job.get("episode") and not ids <= set(job["episodes"]):
            bad.append("le fichier couvre un épisode non visé")
        if bad:
            refused = refused or bad[0]
            continue
        chosen.append(f)
        covered |= ids
    if waiting - covered:
        raise SonarrError(f"Import refusé, l'ancienne version reste en place : {refused or 'il manque des épisodes'}")
    size = sum(f["size"] for f in chosen)
    # A bonus clip must not take the film's place when the film itself is refused.
    if film and size < job["size"] / 2:
        raise SonarrError(f"Import refusé, l'ancienne version reste en place : {refused or 'fichier bien plus petit qu’annoncé'}")
    # Only a release picked as lighter has to be: a heavier one is the user's choice.
    if job["size"] < job["old_size"] and size >= job["old_size"]:
        raise SonarrError("La version téléchargée n'est pas plus légère")
    return chosen


def _scope(job: dict) -> dict:
    if job.get("app") == "radarr":
        return {"movieId": job["movie_id"]}
    return {"seriesId": job["series_id"], "seasonNumber": job["season"]}


def _download_id(c, job: dict, created: float) -> str | None:
    path = "/history/movie" if job.get("app") == "radarr" else "/history/series"
    for h in call(c, "GET", path, params=_scope(job)):
        when = datetime.fromisoformat(h["date"].replace("Z", "+00:00")).timestamp()
        if h["eventType"] == "grabbed" and h.get("sourceTitle") == job["title"] and when > created - 300:
            return h.get("downloadId")
    return None


def _season_done(c, card: Card, job: dict) -> None:
    files = [f for f in call(c, "GET", "/episodefile", params={"seriesId": job["series_id"]}) if f["seasonNumber"] == job["season"]]
    old = {f["path"] for f in card.meta.get("files", [])}
    new = {f["path"] for f in files}
    for e in db.all_cards():  # the old episodes are gone with their files, and their "keep" with them
        if e.kind != "episode" or db.pending_moves(e.id) or (db.queue_item(e.id) or ("keep",))[0] != "keep":
            continue
        paths = {f["path"] for f in e.meta.get("files", [])}
        if (e.meta.get("season_id") == card.id or paths & old) and not paths & new:
            db.remove_action(e.id)
            db.drop_card(e.id)
    card.meta["files"] = [{"path": f["path"], "size": f["size"]} for f in files]
    card.size_bytes, card.path = sum(f["size"] for f in files), plex._path(card.meta["files"])
    codec = ((files[0].get("mediaInfo") or {}).get("videoCodec") or "").lower()
    # Bitrates are the old ones: unknown until the library is read again.
    card.meta |= {"codec": CODEC.get(codec, card.meta.get("codec")), "bitrate": None, "video_bitrate": None}
    db.upsert_cards([card])


def _take(card: Card, new: dict, left: list[dict]) -> None:
    """The card holds the new file, plus `left`: its other files still on disk."""
    codec = CODEC.get(((new.get("mediaInfo") or {}).get("videoCodec") or "").lower(), card.meta.get("codec"))
    height = ((new.get("quality") or {}).get("quality") or {}).get("resolution")
    resolution = "4k" if height == 2160 else str(height) if height else card.meta.get("resolution")  # Plex's names
    version = {"path": new["path"], "files": [new["path"]], "size": new["size"], "resolution": resolution, "codec": codec,
               "duration_ms": card.meta.get("duration_ms")}  # fmt: skip
    kept = {f["path"] for f in left}
    card.meta["versions"] = [v for v in card.meta.get("versions", []) if set(v["files"]) <= kept] + [version]
    card.meta["files"] = left + [{"path": new["path"], "size": new["size"]}]
    card.size_bytes, card.path = sum(f["size"] for f in card.meta["files"]), plex._path(card.meta["files"])
    card.meta |= {"bitrate": None, "video_bitrate": None} | ({} if left else {"codec": codec, "resolution": resolution})
    db.upsert_cards([card])
    db.upsert_cards(plex.mark_duplicates(db.all_cards()))


def _film_done(c, card: Card, job: dict) -> None:
    """The old files Radarr did not manage stay: those are proposed for deletion."""
    new = call(c, "GET", "/moviefile", params=_scope(job))[0]
    left = [{"path": p, "size": Path(p).stat().st_size} for p in job["old_paths"] if p != new["path"] and Path(p).is_file()]
    _take(card, new, left)
    if left:
        db.set_action(card.id, "delete", {"files": [f["path"] for f in left]})


def _episode_done(c, card: Card, job: dict) -> None:
    """Other versions of the episode stay where they are; its season lists the new file instead of the old one."""
    held = next(e["episodeFileId"] for e in call(c, "GET", "/episode", params=_scope(job)) if e["id"] == job["episodes"][0])
    new = next(f for f in call(c, "GET", "/episodefile", params={"seriesId": job["series_id"]}) if f["id"] == held)
    gone = {*job["old_paths"], new["path"]}
    db.swap_files(set(job["old_paths"]), [{"path": new["path"], "size": new["size"]}])
    _take(card, new, [f for f in card.meta.get("files", []) if f["path"] not in gone])
    db.keep_from_season(card.id)


def _finish(c, card_id: str, job: dict) -> None:
    card = db.get_card(card_id)
    if card:
        plex.refresh(card)  # the old folder too: the new files may live in another one
        done = _film_done if job.get("app") == "radarr" else _episode_done if job.get("episode") else _season_done
        done(c, card, job)
        plex.refresh(card)
    progress.pop(card_id, None)
    db.set_replacement(card_id, "done")


def step(c, card_id: str, job: dict, created: float, seen: float) -> None:
    """One look at one replacement."""
    film = job.get("app") == "radarr"
    label = "Radarr" if film else "Sonarr"
    if film:
        files = call(c, "GET", "/moviefile", params=_scope(job))
        # Radarr may only now pick up an old file it did not manage when the replacement started.
        old = any(f["id"] in job["old_files"] or (not job["old_files"] and f["path"] in job["old_paths"]) for f in files)
        waiting = set(job["episodes"]) if old or not files else set()
    else:
        now = {e["id"]: e.get("episodeFileId") or 0 for e in call(c, "GET", "/episode", params=_scope(job))}
        waiting = {e for e in job["episodes"] if not now.get(e) or now[e] in job["old_files"]}
    if not waiting:
        return _finish(c, card_id, job)

    if job.get("command"):  # manual import asked: a season copied to another volume takes minutes
        status = call(c, "GET", f"/command/{job['command']}")["status"]
        if status in ("queued", "started"):
            return db.set_replacement(card_id, "importing")
        missing = "" if film else f" ({len(waiting)} épisode(s) manquant(s))"
        raise SonarrError(f"Import incomplet dans {label}{missing} : à terminer dans {label}, Activité")

    if not job.get("download_id"):
        job["download_id"] = _download_id(c, job, created)
    mine = {"movieId": job["movie_id"]} if film else {"seriesId": job["series_id"]}
    item = job["download_id"] and next((q for q in call(c, "GET", "/queue/details", params=mine) if q.get("downloadId") == job["download_id"]), None)
    if not item:
        if time.time() - seen > LOST:
            raise SonarrError(f"Téléchargement introuvable dans {label} (retiré ?) : l'ancienne version reste en place")
        return db.set_replacement(card_id, "queued", job, touch=False)

    if item.get("size"):
        progress[card_id] = 1 - float(item.get("sizeleft") or 0) / float(item["size"])
    state = item.get("trackedDownloadState")
    if state in ("failed", "failedPending", "ignored"):
        raise SonarrError(f"Téléchargement en échec : {item.get('errorMessage') or f'voir {label}'}")
    # "Pending" without a message: it has not tried yet.
    if state == "importBlocked" or (state == "importPending" and item.get("statusMessages")):
        files = call(c, "GET", "/manualimport", params={"downloadId": job["download_id"], "filterExistingFiles": False})
        chosen = _importable(files, job, waiting)
        keys = ("path", "folderName", "quality", "languages", "releaseGroup", "indexerFlags", "releaseType")
        body = [
            {k: f[k] for k in keys if k in f}
            | ({"movieId": job["movie_id"]} if film else {"seriesId": job["series_id"], "episodeIds": [e["id"] for e in f["episodes"]]})
            | {"downloadId": job["download_id"]}
            for f in chosen
        ]
        job["command"] = call(c, "POST", "/command", json={"name": "ManualImport", "importMode": "auto", "files": body})["id"]
        return db.set_replacement(card_id, "importing", job)
    db.set_replacement(card_id, "importing" if state in ("importing", "importPending", "imported") else "downloading", job)


def tick() -> None:
    jobs = db.active_replacements()
    for app in ("sonarr", "radarr"):  # one app being down does not hold the other back
        mine = [j for j in jobs if j[1].get("app", "sonarr") == app]
        if not mine:
            continue
        try:
            with sonarr.client(app) as c:
                call(c, "GET", "/system/status")
                for card_id, job, created, seen in mine:
                    try:
                        step(c, card_id, job, created, seen)
                    except SonarrError as e:
                        if isinstance(e.__cause__, httpx.HTTPError):
                            raise  # the app went away: nothing wrong with this replacement
                        progress.pop(card_id, None)
                        db.set_replacement(card_id, "error", error=str(e)[:500])
        except SonarrError:
            for card_id, *_ in mine:  # unreachable: the "lost" countdown does not run meanwhile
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
