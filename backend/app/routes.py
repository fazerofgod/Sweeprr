import os
import shutil
import threading
from pathlib import Path
from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from fastapi.responses import FileResponse

from . import db, encoder, quarantine, replace, schedule, sync
from .adapters import plex, sonarr
from .models import Card, Library

Action = Literal["delete", "keep", "compress"]

router = APIRouter(prefix="/api")


@router.get("/cards")
def get_cards(
    library: Library | Literal["all", "sagas", "duplicates"] = "all",
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    sort: Literal["smart", "size", "rating"] = "smart",
    min_size: int = Query(0, ge=0),  # bytes: "ignore small files" setting
) -> list[Card]:
    if library == "sagas":
        return db.list_sagas(limit, offset, min_size)  # always saga by saga, in release order
    if library == "duplicates":
        return db.list_duplicates(sort, min_size)[offset : offset + limit]
    return db.list_cards(None if library == "all" else library, limit, offset, sort=sort, min_size=min_size)


def _follow_renames(cards: list[Card]) -> None:
    """Plex gives a renamed file a new id: the choice made on it follows (same film, same size = same file)."""
    live = {c.id for c in cards}
    same: dict[tuple, list[str]] = {}
    for c in cards:
        same.setdefault((plex.dup_key(c), c.size_bytes), []).append(c.id)
    for i in db.list_queue():
        old = i["card"]
        if old.id in live or i["status"] not in ("pending", "error") or (i["options"] or {}).get("files") or db.pending_moves(old.id):
            continue
        # Another copy already known beside it is not the renamed file: "delete" must never jump to the copy that stays.
        others = {v["id"] for v in [*(old.meta.get("copies") or []), *(old.meta.get("duplicates") or [])]}
        new = [i for i in same.get((plex.dup_key(old), old.size_bytes), []) if i not in others]
        if len(new) == 1:
            db.move_choice(old.id, new[0])


@router.post("/scan")
def scan() -> dict:
    # shortcut: synchronous (~30 s for ~800 items); move to a background task with progress if it gets too long.
    with plex.client() as c:
        cards = plex.mark_sagas(plex.mark_duplicates(list(plex.scan(c))))
    db.upsert_cards(cards)
    if cards:  # an empty answer is more likely a Plex problem than an empty library
        _follow_renames(cards)
        db.drop_missing({c.id for c in cards})
    sync.wake()
    return {"scanned": len(cards)}


def disk_usage(paths: list[str]) -> dict | None:
    """Sum capacity over distinct filesystems; None when no media volume is mounted (local dev)."""
    seen, total, used = set(), 0, 0
    for p in paths:
        if not os.path.isdir(p):
            continue
        u = shutil.disk_usage(p)
        # Several SMB shares / bind mounts of one NAS volume report the same figures: count it once.
        if (key := (u.total, u.used >> 30)) in seen:
            continue
        seen.add(key)
        total, used = total + u.total, used + u.used
    return {"total": total, "used": used} if seen else None


@router.get("/stats")
def stats() -> dict:
    volumes = [v for v in os.getenv("SWEEPRR_VOLUMES", "/volume1,/volume2").split(",") if v]
    return {"counts": db.count_by_library(), "sagas": db.count_sagas(), "duplicates": len(db.list_duplicates()), "disk": disk_usage(volumes), "encoder": encoder.state, "hold": schedule.hold()}


def _thumb_dir() -> Path:
    return Path(os.getenv("SWEEPRR_DB", "./sweeprr.db")).parent / "thumbs"


@router.get("/thumb/{card_id}")
def thumb(card_id: str) -> FileResponse:
    card = db.get_card(card_id)
    if not card or not card.thumb_url or card.source != "plex":
        raise HTTPException(404)
    # "-clean": Kometa-free poster when available (older cached files kept its overlays).
    path = _thumb_dir() / f"{card_id.replace(':', '_')}-clean.jpg"
    if not path.exists():
        try:
            with plex.client() as c:
                for url in plex.poster_urls(c, card):
                    r = c.get("/photo/:/transcode", params={"url": url, "width": 600, "height": 900, "upscale": 1})
                    if r.status_code == 200:
                        break
                else:
                    raise HTTPException(404, "Pas d'affiche lisible dans Plex")
        except httpx.HTTPError as e:
            raise HTTPException(502, "Plex injoignable") from e
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(f".{threading.get_ident()}.part")  # two devices may ask for the same poster at once
        tmp.write_bytes(r.content)
        tmp.replace(path)
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=604800"})


class Reduction(BaseModel):
    """Re-encode target chosen on the card: a level around the ideal, resolved to a video bitrate."""

    level: int = Field(0, ge=-2, le=2)  # -2 lighter ... 0 ideal ... +2 best quality
    video_kbps: int | None = Field(None, ge=100, le=100_000)


class Dedupe(BaseModel):
    """A delete that only takes some of the card's files (the other copies stay)."""

    files: list[str] = Field(min_length=1, max_length=2000)  # a season minus some episodes lists all the others


class Replacement(BaseModel):
    """A season or film being swapped for another release by Sonarr or Radarr."""

    app: Literal["sonarr", "radarr"] = "sonarr"
    state: Literal["queued", "downloading", "importing", "done", "error"]
    title: str
    size: int
    old_size: int
    error: str | None = None
    progress: float | None = None  # 0..1 while downloading


class QueueItem(BaseModel):
    card: Card
    action: Action
    options: Dedupe | Reduction | None = None
    status: Literal["pending", "quarantined", "queued", "encoding", "encoded", "error"] = "pending"
    error: str | None = None
    after_bytes: int | None = None
    progress: float | None = None  # 0..1 while encoding
    restorable: bool = False  # original still in quarantine (False once the quarantine is emptied)
    replacement: Replacement | None = None


class SetAction(BaseModel):
    action: Action
    options: Dedupe | Reduction | None = None


@router.get("/queue")
def get_queue() -> list[QueueItem]:
    return _items()


def _items(ids: set[str] | None = None) -> list[QueueItem]:
    swaps, claimed, queue = db.replacements(), db.claimed_paths(), db.list_queue()
    for i in queue:  # a season only counts the files its own choice still takes
        card = i["card"]
        if i["status"] == "quarantined" and (i["options"] or {}).get("files"):
            # Partial delete: a scan since then no longer lists what was moved, but the Revue still weighs it.
            files = card.meta.setdefault("files", [])
            listed = {f["path"] for f in files}
            files += [{"path": s, "size": os.path.getsize(d)} for s, d in db.pending_moves(card.id) if s not in listed and os.path.exists(d)]
            continue
        if card.kind != "season" or not claimed:
            continue
        files = db.own_files(card, claimed)
        if len(files) == len(card.meta.get("files", [])) or (not files and i["status"] == "quarantined"):
            continue  # nothing left out, or already scanned again without what was moved
        size = sum(f["size"] for f in files)
        if duration := card.meta.get("duration_ms"):
            card.meta["duration_ms"] = round(duration * size / card.size_bytes) if card.size_bytes else 0
        card.meta["files"], card.size_bytes = files, size
    return [
        QueueItem(
            **i,
            progress=encoder.progress.get(i["card"].id),
            restorable=bool(db.pending_moves(i["card"].id)),
            replacement=(r := swaps.get(i["card"].id)) and {**r, "progress": replace.progress.get(i["card"].id)},
        )
        for i in queue
        if ids is None or i["card"].id in ids
    ]


def _not_quarantined(card_id: str) -> None:
    item = db.queue_item(card_id)
    if item and item[1] in ("quarantined", "encoding", "encoded") or db.pending_moves(card_id):
        # Changing or dropping the choice would orphan the moved files: restore first.
        raise HTTPException(409, "Fichiers déjà déplacés : restaurer d'abord")


def _not_replacing(card_id: str) -> None:
    if db.replacing(card_id):
        raise HTTPException(409, "Remplacement en cours : attends qu'il se termine")


def _season_busy(card: Card) -> str | None:
    """Why an episode cannot be acted on right now: the season holding its files is being worked on."""
    if card.kind != "episode":
        return None
    paths = db.episode_paths(card)
    for s in db.all_cards():
        if s.kind != "season" or not (s.id == card.meta.get("season_id") or paths & {f["path"] for f in s.meta.get("files", [])}):
            continue
        if db.replacing(s.id):
            return "Saison en cours de remplacement : attends qu'il se termine"
        item = db.queue_item(s.id)
        if item and item[1] in ("quarantined", "queued", "encoding", "encoded") or db.pending_moves(s.id):
            return "Saison déjà traitée ou en cours : restaure-la d'abord"
    return None


def _season_done_moving(card_id: str) -> bool:
    card = db.get_card(card_id)
    season = card and db.queue_item(card.meta.get("season_id") or "")
    return bool(season and season[1] in ("quarantined", "encoded"))


def _season_free(card_id: str) -> None:
    if (card := db.get_card(card_id)) and (why := _season_busy(card)):
        raise HTTPException(409, why)


@router.put("/queue/{card_id}", status_code=204)
def put_queue(card_id: str, body: SetAction) -> None:
    if not db.get_card(card_id):
        raise HTTPException(404)
    _not_quarantined(card_id)
    if body.action != "keep":
        _not_replacing(card_id)
    _season_free(card_id)
    card, opts = db.get_card(card_id), body.options
    if isinstance(opts, Dedupe):
        known = {f["path"] for f in card.meta.get("files", [])}
        # Only this card's own files, and never all of them (that is a plain delete).
        if body.action != "delete" or not set(opts.files) <= known or set(opts.files) == known:
            raise HTTPException(422, "Fichiers à dédoublonner invalides")
    elif not (isinstance(opts, Reduction) and body.action == "compress"):
        opts = None  # options only make sense for re-encoding or a partial delete
    db.set_action(card_id, body.action, opts.model_dump() if opts else None)


@router.delete("/queue/{card_id}", status_code=204)
def delete_queue(card_id: str) -> None:
    _not_quarantined(card_id)
    item = db.queue_item(card_id)
    # A failed choice can always be dropped once its season has done its moves: nothing else will follow.
    if not (item and item[1] == "error" and _season_done_moving(card_id)):
        _season_free(card_id)
    db.remove_action(card_id)
    if not db.replacing(card_id):
        db.drop_replacement(card_id)  # finished or failed: back in the stack, ready for another try


class Copies(BaseModel):
    files: list[str] = Field(min_length=1, max_length=2000)  # a season copy lists all its episodes


@router.post("/dedupe/{card_id}")
def dedupe(card_id: str, body: Copies) -> list[QueueItem]:
    """Mark the chosen copies of a film for deletion, on whichever cards they live. One copy always stays."""
    card = db.get_card(card_id)
    if not card:
        raise HTTPException(404)
    files = set(body.files)
    copies = card.meta.get("copies") or []
    chosen = [v for v in copies if files.issuperset(v["files"])]
    if not chosen or files != {f for v in chosen for f in v["files"]}:
        raise HTTPException(422, "Fichiers à dédoublonner invalides")
    ids = {v["id"] for v in chosen}
    # Copies already marked for deletion (whole card) do not count as the one that stays.
    gone = {i["card"].id for i in db.list_queue() if i["action"] == "delete" and not i["options"]}
    if not [v for v in copies if v not in chosen and v["id"] not in gone]:
        raise HTTPException(422, "Garde au moins une copie")
    for i in ids:
        _not_quarantined(i)
        _not_replacing(i)
        _season_free(i)
    for i in ids:
        owner = db.get_card(i)
        if not owner:
            raise HTTPException(409, "Médiathèque modifiée : relis-la depuis le menu")
        mine = {f for v in chosen if v["id"] == i for f in v["files"]}
        everything = mine >= {f["path"] for f in owner.meta.get("files", [])}
        db.set_action(i, "delete", None if everything else {"files": sorted(mine)})
    return _items(ids)


class Apply(BaseModel):
    card_ids: list[str] = Field(min_length=1, max_length=500)


@router.post("/apply")
def apply(body: Apply) -> list[QueueItem]:
    """Confirmed choices: deletes go to quarantine now (all-or-nothing per card), re-encodes join the encoder queue."""
    allowed = quarantine.roots()
    # Episodes first: confirmed together with their season, they must not find it already moved.
    for card_id in sorted(body.card_ids, key=lambda i: not ((c := db.get_card(i)) and c.kind == "episode")):
        item, card = db.queue_item(card_id), db.get_card(card_id)
        if not item or not card or item[1] not in ("pending", "error"):
            continue  # already applied or in progress
        if item[0] != "keep" and db.replacing(card_id):
            db.set_status(card_id, "error", "remplacement en cours : attends qu'il se termine")
            continue
        if item[0] != "keep" and (why := _season_busy(card)):
            db.set_status(card_id, "error", why)
            continue
        if item[0] == "compress":
            if encoder.state == "unavailable":
                db.set_status(card_id, "error", "pas d'encodeur vidéo matériel sur ce NAS")
            elif (db.queue_options(card_id) or {}).get("video_kbps"):
                try:
                    db.acted_files(card)  # tell now what the encoder would refuse later
                    db.set_status(card_id, "queued")
                except quarantine.Refused as e:
                    db.set_status(card_id, "error", str(e))
            else:
                db.set_status(card_id, "error", "pas de débit cible : 4K HDR ou gain trop faible pour l'encodeur du NAS")
            continue
        if item[0] != "delete":
            continue
        try:
            chosen = (db.queue_options(card_id) or {}).get("files")  # partial delete (dedupe), else every file
            files = db.acted_files(card, chosen)
            moves = quarantine.plan(files, allowed)
            if not moves:
                raise quarantine.Refused("aucun fichier connu pour cette carte (relancer le scan)")
            quarantine.move_all(moves)
        except (quarantine.Refused, OSError) as e:
            # Read-only mount (docker-compose :ro) ends up here: nothing moved.
            db.set_status(card_id, "error", str(e))
            continue
        db.log_moves(card_id, moves)
        db.set_status(card_id, "quarantined")
        if card.kind == "season" and set(files) < set(chosen or [f["path"] for f in card.meta.get("files", [])]):
            db.set_options(card_id, {"files": files})  # the purge must forget these only
        plex.refresh(card)
    return _items(set(body.card_ids))


@router.post("/restore/{card_id}", status_code=204)
def restore(card_id: str) -> None:
    moves = [(Path(s), Path(d)) for s, d in db.pending_moves(card_id)]
    if not moves:
        raise HTTPException(404, "Rien à restaurer")
    item = db.queue_item(card_id)
    try:
        # A re-encoded card also parks the encoded file in quarantine.
        (encoder.restore if item and item[0] == "compress" else quarantine.restore)(moves)
    except (quarantine.Refused, OSError) as e:
        raise HTTPException(409, str(e)) from e
    db.mark_restored(card_id)  # also drops the choice: the card goes back to the stack
    if card := db.get_card(card_id):
        plex.refresh(card)


@router.get("/trailer/{card_id}")
def trailer(card_id: str) -> dict:
    card = db.get_card(card_id)
    key = card and card.meta.get("trailer_key")
    if not key:
        raise HTTPException(404, "Pas de bande-annonce")
    with plex.client() as c:
        url = plex.trailer_url(c, key)
    if not url:
        raise HTTPException(404, "Bande-annonce non lisible")
    return {"url": url}


class EncoderOptions(schedule.Options):
    hold: str | None = None  # why encoding is waiting right now


@router.get("/settings/encoder")
def get_encoder_options() -> EncoderOptions:
    return EncoderOptions(**schedule.load().model_dump(), hold=schedule.hold())


@router.put("/settings/encoder")
def put_encoder_options(body: schedule.Options) -> EncoderOptions:
    schedule.save(body)
    return get_encoder_options()


@router.get("/c411/lighter")
def lighter(card_id: str) -> dict:
    """Releases of a season or film. Sonarr or Radarr searches: C411 is one of its indexers, and it only downloads what it found."""
    card = db.get_card(card_id)
    if not card:
        raise HTTPException(404)
    _not_replacing(card_id)
    try:
        return replace.search(card)
    except sonarr.SonarrError as e:
        raise HTTPException(502, str(e)) from e


def _episodes_engaged(season: Card) -> bool:
    """An episode of the season to delete or shrink, already moved or being replaced."""
    paths = {f["path"] for f in season.meta.get("files", [])}
    for e in db.all_cards():
        if e.kind != "episode" or not (e.meta.get("season_id") == season.id or paths & db.episode_paths(e)):
            continue
        if (db.queue_item(e.id) or ("keep",))[0] != "keep" or db.pending_moves(e.id) or db.replacing(e.id):
            return True
    return False


class Replace(BaseModel):
    card_id: str
    guid: str
    indexerId: int


@router.post("/sonarr/replace")
def replace_season(body: Replace) -> dict:
    card = db.get_card(body.card_id)
    if not card:
        raise HTTPException(404)
    _not_replacing(card.id)
    _not_quarantined(card.id)
    if (item := db.queue_item(card.id)) and item[0] != "keep":
        raise HTTPException(409, "Déjà à supprimer ou à réduire : retire ce choix de la Revue d'abord")
    _season_free(card.id)
    if card.kind == "season" and _episodes_engaged(card):
        raise HTTPException(409, "Des épisodes ont leur propre choix : retire-le ou termine-le d'abord")
    try:
        replace.start_replacement(card, body.indexerId, body.guid)
    except sonarr.SonarrError as e:
        raise HTTPException(409, str(e)) from e
    return {"status": "queued"}


class SonarrOptions(BaseModel):
    """Where Sonarr or Radarr puts the files it replaces or deletes. Kept in that app, not here."""

    recycle_bin: str = Field("", max_length=500)  # '' = deleted for good
    days: int = Field(7, ge=1, le=365)


Arr = Literal["sonarr", "radarr"]


@router.get("/settings/sonarr")
def get_sonarr_options(app: Arr = "sonarr") -> dict:
    try:
        with sonarr.client(app) as c:
            conf = sonarr.call(c, "GET", "/config/mediamanagement")
            roots = [Path(r["path"]) for r in sonarr.call(c, "GET", "/rootfolder")]
    except sonarr.SonarrError as e:
        raise HTTPException(502, str(e)) from e
    # Beside a media folder, never at the root of a volume, where DSM only allows shares.
    beside = next((r.parent for r in roots if len(r.parts) > 3), None)
    return {
        "recycle_bin": conf.get("recycleBin") or "",
        "days": conf.get("recycleBinCleanupDays") or 0,
        "suggested": str(beside / f"{quarantine.BIN}{app}") if beside else "",
    }


@router.put("/settings/sonarr")
def put_sonarr_options(body: SonarrOptions, app: Arr = "sonarr") -> dict:
    if body.recycle_bin:
        folder = Path(body.recycle_bin)
        # The app wants an existing folder. Created only inside a media volume; elsewhere the app gives its own verdict.
        inside = folder.is_absolute() and any(folder.resolve().is_relative_to(r.resolve()) for r in quarantine.roots())
        if inside and folder.parent.is_dir() and not folder.exists():
            try:
                folder.mkdir()
                folder.chmod(0o775)  # Sonarr and Radarr run as another user of the same group
            except OSError as e:
                raise HTTPException(409, f"Dossier impossible à créer : {e.strerror}") from e
    try:
        with sonarr.client(app) as c:
            conf = sonarr.call(c, "GET", "/config/mediamanagement")
            conf |= {"recycleBin": body.recycle_bin, "recycleBinCleanupDays": body.days}
            sonarr.call(c, "PUT", f"/config/mediamanagement/{conf['id']}", json=conf)
    except sonarr.SonarrError as e:
        raise HTTPException(502, str(e)) from e
    return get_sonarr_options(app)


class ApiKey(BaseModel):
    key: Literal["SONARR_API_KEY", "RADARR_API_KEY"]
    value: str = Field(pattern=r"^[A-Za-z0-9_-]*$", max_length=200)


@router.get("/settings/config")
def get_config() -> dict[str, bool]:
    """Which API keys are known. Never the keys themselves."""
    saved = db.get_config("api_keys") or {}
    return {k: bool(saved.get(k) or os.getenv(k)) for k in ("SONARR_API_KEY", "RADARR_API_KEY")}


@router.post("/settings/config")
def save_config(body: ApiKey) -> dict[str, bool]:
    db.set_config("api_keys", {**(db.get_config("api_keys") or {}), body.key: body.value})
    sync.wake()
    return get_config()


class SagaItem(BaseModel):
    card: Card
    action: Action | None = None
    status: str | None = None


@router.get("/saga/{card_id}")
def saga(card_id: str) -> list[SagaItem]:
    card = db.get_card(card_id)
    if not card:
        raise HTTPException(404)
    if not (name := card.meta.get("saga")):
        return []
    chosen = {i["card"].id: i for i in db.list_queue()}
    return [SagaItem(card=c, action=(i := chosen.get(c.id, {})).get("action"), status=i.get("status")) for c in db.list_saga(name)]


@router.get("/episodes/{card_id}")
def episodes(card_id: str) -> list[SagaItem]:
    """A season opened like a folder: every episode is a card of its own."""
    season = db.get_card(card_id)
    if not season:
        raise HTTPException(404)
    if season.kind != "season":
        raise HTTPException(409, "Ce n'est pas une saison")
    others = []
    try:
        with plex.client() as c:
            fresh = plex.episodes(c, season)
            # The other copies of the season, so that each episode knows its duplicates.
            for i in {v["id"] for v in season.meta.get("copies") or []} - {season.id}:
                try:
                    if copy := db.get_card(i):
                        others += plex.episodes(c, copy)
                except (httpx.HTTPError, LookupError, ValueError):
                    pass  # an unreadable copy does not block the season
    except (httpx.HTTPError, LookupError, ValueError) as e:
        raise HTTPException(502, "Plex injoignable") from e
    plex.mark_duplicates(fresh + others)
    for e in fresh + others:
        old, item = db.get_card(e.id), db.queue_item(e.id)
        # A choice made on one episode must not spread to the neighbour now sharing its file.
        if old and item and item[0] != "keep" and item[1] in ("pending", "error") and plex.episode_code(old) != plex.episode_code(e):
            if not db.pending_moves(e.id):
                db.remove_action(e.id)
    db.upsert_cards([e for e in fresh + others if not db.pending_moves(e.id)])
    if fresh:
        _reconcile(season, fresh)
    shown = {e.id: db.get_card(e.id) for e in fresh}
    shown |= {e.id: e for e in db.episodes_of(season) if db.pending_moves(e.id)}  # in quarantine: still restorable
    chosen = {i["card"].id: i for i in db.list_queue()}
    cards = db.without_gone(sorted(shown.values(), key=lambda e: (e.meta.get("index", 0), e.id)))
    return [SagaItem(card=c, action=(i := chosen.get(c.id, {})).get("action"), status=i.get("status")) for c in cards]


def _reconcile(season: Card, fresh: list[Card]) -> None:
    """Plex gives a renamed episode a new id: its choice follows, or goes when its files are gone."""
    live = {e.id for e in fresh}
    for old in db.episodes_of(season):
        item = db.queue_item(old.id)
        if old.id in live or not item or item[1] not in ("pending", "error") or db.pending_moves(old.id) or db.replacing(old.id):
            continue
        new = next((e for e in fresh if plex.episode_code(e) == plex.episode_code(old) and not db.queue_item(e.id)), None)
        # "delete" and "compress" only follow the very same file (same size), never a different one.
        if new and not (db.queue_options(old.id) or {}).get("files") and (item[0] == "keep" or new.size_bytes == old.size_bytes):
            db.move_choice(old.id, new.id)
        elif any(r.is_dir() for r in quarantine.roots()) and not any(Path(p).exists() for p in db.episode_paths(old)):
            db.remove_action(old.id)
        else:
            continue
        db.drop_card(old.id)


class SyncSetting(BaseModel):
    enabled: bool


@router.get("/settings/sync")
def get_sync() -> dict:
    return sync.status()


@router.put("/settings/sync")
def put_sync(body: SyncSetting) -> dict:
    db.set_config("sync", body.model_dump())
    if body.enabled:
        sync.wake()
    return sync.status()


@router.get("/quarantine")
def quarantine_usage() -> dict:
    rows = db.purgeable()
    files = [Path(d) for _, d, _ in rows if Path(d).is_file()]
    return {
        "files": len(files),
        "bytes": sum(f.stat().st_size for f in files),
        "deleted": len({c for c, _, a in rows if a == "delete"}),
        "encoded": len({c for c, _, a in rows if a == "compress"}),
    }


class Purge(BaseModel):
    confirm: Literal["VIDER"]  # typed on purpose: the two purges are the only calls that delete files for good


@router.post("/quarantine/purge")
def purge_quarantine(_body: Purge) -> dict:
    rows = db.purgeable()
    try:
        freed = quarantine.purge([Path(d) for _, d, _ in rows], quarantine.roots())
    except (quarantine.Refused, OSError) as e:
        raise HTTPException(409, str(e)) from e
    deleted = {c for c, _, a in rows if a == "delete"}
    partial = {c: o["files"] for c in deleted if (o := db.queue_options(c)) and o.get("files")}
    erased = set()  # episode files gone for good: their season must not list them any more
    for card_id in deleted:
        if (card := db.get_card(card_id)) and card.kind == "episode":
            erased.update(partial.get(card_id) or [f["path"] for f in card.meta.get("files", [])])
    db.mark_purged({c for c, _, _ in rows}, deleted - partial.keys())
    for card_id, gone in partial.items():
        db.forget_files(card_id, gone)
        db.keep_from_season(card_id)
    db.swap_files(erased)
    if deleted:  # the copies left may no longer be duplicates
        db.upsert_cards(plex.mark_duplicates(db.all_cards()))
    return {"freed": freed, "files": len(rows)}


def _bins() -> set[Path]:
    """Recycle bins of Sonarr and Radarr that can be emptied from here. An app that does not answer is left out."""
    out = set()
    for app in ("sonarr", "radarr"):
        try:
            with sonarr.client(app) as c:
                folder = sonarr.call(c, "GET", "/config/mediamanagement").get("recycleBin")
        except sonarr.SonarrError:
            continue
        if folder and quarantine.is_bin(Path(folder), quarantine.roots()):
            out.add(Path(folder))
    return out


@router.get("/recycle-bin")
def recycle_bin_usage() -> dict:
    files = [f for b in _bins() for f in quarantine.bin_files(b)]
    return {"files": len(files), "bytes": sum(f.lstat().st_size for f in files)}


@router.post("/recycle-bin/purge")
def purge_recycle_bin(_body: Purge) -> dict:
    if db.active_replacements():  # the old version must stay recoverable until the new one is in place
        raise HTTPException(409, "Un remplacement est en cours : attends qu'il se termine")
    try:
        return {"freed": sum(quarantine.empty_bin(b, quarantine.roots()) for b in _bins())}
    except (quarantine.Refused, OSError) as e:
        raise HTTPException(409, str(e)) from e
