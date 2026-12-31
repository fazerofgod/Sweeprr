import json
import os
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from . import quarantine
from .models import Card

SCHEMA = """
CREATE TABLE IF NOT EXISTS config (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS cards (id TEXT PRIMARY KEY, library TEXT, data JSON, scanned_at REAL);
CREATE TABLE IF NOT EXISTS queue (
    card_id TEXT PRIMARY KEY,
    action TEXT CHECK (action IN ('delete', 'keep', 'compress')),
    created_at REAL,
    options JSON,
    -- delete: pending -> quarantined | error ; compress: pending -> queued -> encoding -> encoded | error
    status TEXT NOT NULL DEFAULT 'pending',
    error TEXT,
    after_bytes INTEGER  -- real size once re-encoded
);
-- Every quarantine move, so it can be undone file by file.
CREATE TABLE IF NOT EXISTS journal (
    card_id TEXT,
    src TEXT,
    dst TEXT,
    moved_at REAL,
    restored_at REAL,
    purged_at REAL  -- quarantine emptied: the file is gone for good
);
-- Seasons and films being replaced by another release, downloaded and imported by Sonarr or Radarr.
CREATE TABLE IF NOT EXISTS replacements (
    card_id TEXT PRIMARY KEY,
    job JSON NOT NULL,
    state TEXT NOT NULL DEFAULT 'queued',  -- queued -> downloading -> importing -> done | error
    error TEXT,
    created_at REAL,
    seen_at REAL  -- last time Sonarr/Radarr still knew the download
);
"""


def _migrate(conn: sqlite3.Connection) -> None:
    # Databases created before these queue columns existed.
    have = {r[1] for r in conn.execute("PRAGMA table_info(queue)")}
    for col, ddl in (("options", "options JSON"), ("status", "status TEXT NOT NULL DEFAULT 'pending'"), ("error", "error TEXT"), ("after_bytes", "after_bytes INTEGER")):
        if col not in have:
            conn.execute(f"ALTER TABLE queue ADD COLUMN {ddl}")
    if "purged_at" not in {r[1] for r in conn.execute("PRAGMA table_info(journal)")}:
        conn.execute("ALTER TABLE journal ADD COLUMN purged_at REAL")


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Open the DB (creating tables if needed), commit on success, always close."""
    path = Path(os.getenv("SWEEPRR_DB", "./sweeprr.db"))
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    try:
        conn.executescript(SCHEMA)
        _migrate(conn)
        with conn:
            yield conn
    finally:
        conn.close()


def upsert_cards(cards: list[Card]) -> None:
    now = time.time()
    with connect() as conn:
        conn.executemany(
            "INSERT INTO cards VALUES (?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET "
            "library = excluded.library, data = excluded.data, scanned_at = excluded.scanned_at",
            [(c.id, c.library, json.dumps(c.model_dump()), now) for c in cards],
        )


def drop_missing(seen: set[str]) -> None:
    """Forget cards Plex no longer has, except those with a choice or files in quarantine (still restorable)."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT id FROM cards WHERE id LIKE 'plex:%' AND id NOT IN (SELECT card_id FROM queue) "
            "AND id NOT IN (SELECT card_id FROM journal WHERE restored_at IS NULL AND purged_at IS NULL) "
            f"AND id NOT IN (SELECT card_id FROM replacements WHERE state NOT IN {ENDED})"
        ).fetchall()
        conn.executemany("DELETE FROM cards WHERE id = ?", [r for r in rows if r[0] not in seen])


def all_cards() -> list[Card]:
    with connect() as conn:
        return [Card.model_validate_json(d) for (d,) in conn.execute("SELECT data FROM cards")]


# Cards entirely marked for deletion (a delete with options only takes some of the files).
WHOLE_DELETE = "SELECT card_id FROM queue WHERE action = 'delete' AND options IS NULL"


# Episodes are only reached through their season: never in the stacks or the counts.
NOT_EPISODE = "json_extract(data, '$.kind') != 'episode'"


def _cards(conn: sqlite3.Connection, rows: list[tuple[str]]) -> list[Card]:
    """Rows to cards; copies already marked for deletion no longer count as copies."""
    return _live_copies(conn, [Card.model_validate_json(data) for (data,) in rows])


def without_gone(cards: list[Card]) -> list[Card]:
    with connect() as conn:
        return _live_copies(conn, cards)


def _live_copies(conn: sqlite3.Connection, cards: list[Card]) -> list[Card]:
    gone = {i for (i,) in conn.execute(WHOLE_DELETE)}
    for c in cards:
        if copies := c.meta.get("copies"):
            left = [v for v in copies if v["id"] not in gone]
            c.meta["copies"] = left if len(left) > 1 else []
    return cards


SIZE = "json_extract(c.data, '$.size_bytes') DESC"
RATING = "COALESCE(json_extract(c.data, '$.meta.imdb_rating'), 99)"  # unrated last
ORDERS = {
    # Never watched first, then biggest files, then lowest rated.
    "smart": f"json_extract(c.data, '$.meta.last_viewed_at') IS NOT NULL, {SIZE}, {RATING}",
    "size": f"{SIZE}, {RATING}",
    "rating": f"{RATING}, {SIZE}",
}


def list_cards(
    library: str | None,
    limit: int,
    offset: int,
    exclude_queued: bool = True,
    sort: str = "smart",
    min_size: int = 0,
) -> list[Card]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT c.data FROM cards c LEFT JOIN queue q ON q.card_id = c.id "
            f"WHERE {NOT_EPISODE} AND (?1 IS NULL OR c.library = ?1) AND (NOT ?2 OR q.card_id IS NULL) "
            "AND json_extract(c.data, '$.size_bytes') >= ?5 "
            f"ORDER BY q.card_id IS NOT NULL, {ORDERS[sort]}, c.id LIMIT ?3 OFFSET ?4",  # sort is validated by the route
            (library, exclude_queued, limit, offset, min_size),
        ).fetchall()
        return _cards(conn, rows)


SAGA = "json_extract(c.data, '$.meta.saga_count') >= 2"  # a saga needs at least two films in the library


def list_sagas(limit: int, offset: int, min_size: int = 0) -> list[Card]:
    """Films grouped saga by saga, in release order, so a whole saga can be sorted in one go."""
    with connect() as conn:
        rows = conn.execute(
            f"SELECT c.data FROM cards c LEFT JOIN queue q ON q.card_id = c.id WHERE {SAGA} AND q.card_id IS NULL "
            "AND json_extract(c.data, '$.size_bytes') >= ? "
            "ORDER BY json_extract(c.data, '$.meta.saga'), json_extract(c.data, '$.year'), c.id LIMIT ? OFFSET ?",
            (min_size, limit, offset),
        ).fetchall()
        return _cards(conn, rows)


def list_saga(name: str) -> list[Card]:
    """Every film of a saga, sorted or not."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT data FROM cards WHERE json_extract(data, '$.meta.saga') = ? "
            "ORDER BY json_extract(data, '$.year'), json_extract(data, '$.title'), id",
            (name,),
        ).fetchall()
        return _cards(conn, rows)


def list_duplicates(sort: str = "smart", min_size: int = 0) -> list[Card]:
    """One card per film still to deduplicate: at least two copies left and no choice made on any of them."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT c.data FROM cards c WHERE json_array_length(c.data, '$.meta.copies') > 1 "
            f"AND {NOT_EPISODE} AND json_extract(c.data, '$.size_bytes') >= ? ORDER BY {ORDERS[sort]}, c.id",
            (min_size,),
        ).fetchall()
        cards = _cards(conn, rows)
        chosen = {i for (i,) in conn.execute(f"SELECT card_id FROM queue WHERE card_id NOT IN ({WHOLE_DELETE})")}
    out = []
    for c in cards:
        ids = [v["id"] for v in c.meta["copies"]]
        # The copies list is the same on every card of the film: its first card stands for all of them.
        if ids and ids[0] == c.id and not chosen.intersection(ids):
            out.append(c)
    return out


def count_sagas() -> int:
    with connect() as conn:
        return conn.execute(f"SELECT COUNT(*) FROM cards c WHERE {SAGA}").fetchone()[0]


def get_card(card_id: str) -> Card | None:
    with connect() as conn:
        row = conn.execute("SELECT data FROM cards WHERE id = ?", (card_id,)).fetchone()
    return Card.model_validate_json(row[0]) if row else None


def count_by_library() -> dict[str, int]:
    with connect() as conn:
        return dict(conn.execute(f"SELECT library, COUNT(*) FROM cards WHERE {NOT_EPISODE} GROUP BY library").fetchall())


def set_action(card_id: str, action: str, options: dict | None = None) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO queue (card_id, action, created_at, options) VALUES (?, ?, ?, ?) ON CONFLICT(card_id) DO UPDATE SET "
            "action = excluded.action, created_at = excluded.created_at, options = excluded.options, status = 'pending', error = NULL, "
            "after_bytes = NULL",
            (card_id, action, time.time(), json.dumps(options) if options else None),
        )


def remove_action(card_id: str) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM queue WHERE card_id = ?", (card_id,))


def move_choice(old: str, new: str) -> None:
    with connect() as conn:
        # A choice already made on the new card wins.
        conn.execute("UPDATE OR IGNORE queue SET card_id = ?, status = 'pending', error = NULL WHERE card_id = ?", (new, old))
        conn.execute("DELETE FROM queue WHERE card_id = ?", (old,))
        conn.execute("UPDATE OR IGNORE replacements SET card_id = ? WHERE card_id = ?", (new, old))


def list_queue() -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT c.data, q.action, q.options, q.status, q.error, q.after_bytes FROM queue q JOIN cards c ON c.id = q.card_id "
            "ORDER BY q.created_at"
        ).fetchall()
    return [
        {"card": Card.model_validate_json(d), "action": a, "options": json.loads(o) if o else None, "status": st, "error": err, "after_bytes": ab}
        for d, a, o, st, err, ab in rows
    ]


def queue_item(card_id: str) -> tuple[str, str] | None:
    with connect() as conn:
        return conn.execute("SELECT action, status FROM queue WHERE card_id = ?", (card_id,)).fetchone()


def set_options(card_id: str, options: dict) -> None:
    """What was really taken: status and date stay."""
    with connect() as conn:
        conn.execute("UPDATE queue SET options = ? WHERE card_id = ?", (json.dumps(options), card_id))


def set_status(card_id: str, status: str, error: str | None = None, after_bytes: int | None = None) -> None:
    with connect() as conn:
        conn.execute("UPDATE queue SET status = ?, error = ?, after_bytes = ? WHERE card_id = ?", (status, error, after_bytes, card_id))


def queue_options(card_id: str) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT options FROM queue WHERE card_id = ?", (card_id,)).fetchone()
    return json.loads(row[0]) if row and row[0] else None


def next_queued() -> str | None:
    with connect() as conn:
        row = conn.execute("SELECT card_id FROM queue WHERE status = 'queued' ORDER BY created_at LIMIT 1").fetchone()
    return row[0] if row else None


def requeue_interrupted() -> None:
    """An encode cut short by a restart starts over."""
    with connect() as conn:
        conn.execute("UPDATE queue SET status = 'queued' WHERE status = 'encoding'")


def log_moves(card_id: str, moves: list[tuple]) -> None:
    now = time.time()
    with connect() as conn:
        conn.executemany("INSERT INTO journal (card_id, src, dst, moved_at) VALUES (?, ?, ?, ?)", [(card_id, str(s), str(d), now) for s, d in moves])


def pending_moves(card_id: str) -> list[tuple[str, str]]:
    with connect() as conn:
        return conn.execute(
            "SELECT src, dst FROM journal WHERE card_id = ? AND restored_at IS NULL AND purged_at IS NULL", (card_id,)
        ).fetchall()


def mark_restored(card_id: str) -> None:
    with connect() as conn:
        conn.execute("UPDATE journal SET restored_at = ? WHERE card_id = ? AND restored_at IS NULL", (time.time(), card_id))
        conn.execute("DELETE FROM queue WHERE card_id = ?", (card_id,))


def get_config(key: str) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT value FROM config WHERE key = ?", (key,)).fetchone()
    return json.loads(row[0]) if row else None


def set_config(key: str, value: dict) -> None:
    with connect() as conn:
        conn.execute("INSERT INTO config VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, json.dumps(value)))


def forget_files(card_id: str, files: list[str]) -> None:
    """Some copies of a card are gone for good: the card stays without them, or goes with the last one."""
    card = get_card(card_id)
    if not card:
        return
    gone, meta = set(files), card.meta
    meta["files"] = [f for f in meta.get("files", []) if f["path"] not in gone]
    meta["versions"] = [v for v in meta.get("versions", []) if not gone.intersection(v["files"])]
    remove_action(card_id)
    if not meta["files"]:  # a scan has since given the new version its own card
        with connect() as conn:
            conn.execute("DELETE FROM cards WHERE id = ?", (card_id,))
        return
    card.size_bytes = sum(f["size"] for f in meta["files"])
    upsert_cards([card])


def purgeable() -> list[tuple[str, str, str]]:
    """(card_id, dst, action) of quarantined files whose card is finished (deleted or re-encoded), never in progress."""
    with connect() as conn:
        return conn.execute(
            "SELECT j.card_id, j.dst, q.action FROM journal j JOIN queue q ON q.card_id = j.card_id "
            "WHERE j.restored_at IS NULL AND j.purged_at IS NULL AND q.status IN ('quarantined', 'encoded')"
        ).fetchall()


def mark_purged(card_ids: set[str], deleted: set[str]) -> None:
    """Journal rows closed; deleted cards leave the queue and the cache (their files no longer exist)."""
    with connect() as conn:
        conn.executemany(
            "UPDATE journal SET purged_at = ? WHERE card_id = ? AND restored_at IS NULL AND purged_at IS NULL",
            [(time.time(), c) for c in card_ids],
        )
        conn.executemany("DELETE FROM queue WHERE card_id = ?", [(c,) for c in deleted])
        conn.executemany("DELETE FROM cards WHERE id = ?", [(c,) for c in deleted])


ENDED = "('done', 'error')"


def add_replacement(card_id: str, job: dict) -> bool:
    """False when this card is already being replaced (double tap, second phone)."""
    now = time.time()
    with connect() as conn:
        return conn.execute(
            "INSERT INTO replacements (card_id, job, created_at, seen_at) VALUES (?1, ?2, ?3, ?3) ON CONFLICT(card_id) DO UPDATE SET "
            f"job = ?2, state = 'queued', error = NULL, created_at = ?3, seen_at = ?3 WHERE state IN {ENDED}",
            (card_id, json.dumps(job), now),
        ).rowcount > 0


def set_replacement(card_id: str, state: str, job: dict | None = None, error: str | None = None, touch: bool = True) -> None:
    with connect() as conn:
        conn.execute(
            "UPDATE replacements SET state = ?, error = ?, job = COALESCE(?, job), seen_at = COALESCE(?, seen_at) WHERE card_id = ?",
            (state, error, json.dumps(job) if job else None, time.time() if touch else None, card_id),
        )


def touch_replacement(card_id: str) -> None:
    with connect() as conn:
        conn.execute("UPDATE replacements SET seen_at = ? WHERE card_id = ?", (time.time(), card_id))


def drop_replacement(card_id: str) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM replacements WHERE card_id = ?", (card_id,))


def replacements() -> dict[str, dict]:
    with connect() as conn:
        rows = conn.execute("SELECT card_id, job, state, error FROM replacements").fetchall()
    keys = ("app", "title", "size", "old_size")
    # Jobs saved before films could be replaced have no "app": they are Sonarr's.
    return {i: {"app": "sonarr", "state": st, "error": err, **{k: v for k, v in json.loads(j).items() if k in keys}} for i, j, st, err in rows}


def active_replacements() -> list[tuple[str, dict, float, float]]:
    with connect() as conn:
        rows = conn.execute(f"SELECT card_id, job, created_at, seen_at FROM replacements WHERE state NOT IN {ENDED}").fetchall()
    return [(i, json.loads(j), created, seen) for i, j, created, seen in rows]


def replacing(card_id: str) -> bool:
    with connect() as conn:
        return conn.execute(f"SELECT 1 FROM replacements WHERE card_id = ? AND state NOT IN {ENDED}", (card_id,)).fetchone() is not None


def drop_card(card_id: str) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM cards WHERE id = ?", (card_id,))


def episode_paths(card: Card) -> set[str]:
    """Every path an episode's files may go by: a re-encode turns the extension into .mkv."""
    paths = {f["path"] for f in card.meta.get("files", [])} | set((queue_options(card.id) or {}).get("files") or [])
    paths |= {src for src, _ in pending_moves(card.id)}
    return paths | {str(Path(p).with_suffix(".mkv")) for p in paths}


def episodes_of(season: Card) -> list[Card]:
    """Episode cards of a season, including those left behind in its folders by a season card that is gone."""
    cards = all_cards()
    ids = {c.id for c in cards}
    folders = {os.path.dirname(f["path"]) for f in season.meta.get("files", [])}
    return [
        e for e in cards
        if e.kind == "episode" and (e.meta.get("season_id") == season.id or e.meta.get("season_id") not in ids
                                    and folders & {os.path.dirname(f["path"]) for f in e.meta.get("files", [])})
    ]  # fmt: skip


def claimed_paths() -> set[str]:
    """Files of the episodes that have their own choice, moves or replacement: their season leaves them alone."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT data FROM cards WHERE json_extract(data, '$.kind') = 'episode' AND (id IN (SELECT card_id FROM queue) "
            "OR id IN (SELECT card_id FROM journal WHERE restored_at IS NULL AND purged_at IS NULL) "
            f"OR id IN (SELECT card_id FROM replacements WHERE state NOT IN {ENDED}))"
        ).fetchall()
    return set().union(*(episode_paths(Card.model_validate_json(d)) for (d,) in rows))


def own_files(card: Card, claimed: set[str] | None = None) -> list[dict]:
    """The files a card may act on: a choice made on an episode wins over the one made on its season."""
    files = card.meta.get("files", [])
    if card.kind != "season":
        return files
    claimed = claimed_paths() if claimed is None else claimed
    return list({f["path"]: f for f in files if f["path"] not in claimed}.values())


def acted_files(card: Card, chosen: list[str] | None = None) -> list[str]:
    """Paths a delete or re-encode of this card may touch, among `chosen` (partial delete) or all of them."""
    paths = chosen or [f["path"] for f in card.meta.get("files", [])]
    if card.kind != "season":
        return paths
    for e in episodes_of(card):
        item = queue_item(e.id)
        # Its files are no longer where its choice says: they may be among the season's under another name.
        if item and item[1] != "quarantined" and not any(Path(p).exists() for p in episode_paths(e)):
            raise quarantine.Refused("des épisodes ont été renommés : rouvre la liste des épisodes de cette saison")
    claimed = claimed_paths()
    left = [p for p in dict.fromkeys(paths) if p not in claimed]
    if paths and not left:
        raise quarantine.Refused("chaque épisode a déjà son propre choix")
    return left


def keep_from_season(card_id: str) -> None:
    """The episode's choice is over but its season is still to be deleted or shrunk: what the episode kept stays out of it."""
    card = get_card(card_id)
    if not card or card.kind != "episode" or queue_item(card_id):
        return
    paths = {f["path"] for f in card.meta.get("files", [])}
    for s in all_cards():
        item = queue_item(s.id) if s.kind == "season" and paths & {f["path"] for f in s.meta.get("files", [])} else None
        if item and item[0] != "keep" and item[1] not in ("quarantined", "encoded"):
            return set_action(card_id, "keep")


def swap_files(gone: set[str], new: list[dict] | None = None) -> None:
    """Episode files erased or replaced: the season cards listing them follow, without waiting for a scan."""
    for card in all_cards():
        files = card.meta.get("files", [])
        left = [f for f in files if f["path"] not in gone]
        if card.kind != "season" or len(left) == len(files):
            continue
        left += new or []
        if not left and not queue_item(card.id):
            drop_card(card.id)
            continue
        card.meta["files"] = left
        card.size_bytes = sum(f["size"] for f in left)
        card.path = os.path.commonpath([f["path"] for f in left]) if left else None
        upsert_cards([card])
