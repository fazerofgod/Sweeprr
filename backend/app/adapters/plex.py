"""Plex connector: movies and TV seasons -> Card. Episodes are read only when a season is opened."""

import os
import re
from collections.abc import Iterator

import httpx

from .. import db
from ..models import Card

PAGE = 500
DEFAULT_URL = "http://host.docker.internal:32400"  # Plex on the same NAS, seen from the container


def credentials() -> tuple[str, str]:
    """(url, token): what the onboarding saved, else the .env values. Token may be ''."""
    saved = db.get_config("plex") or {}
    return (
        saved.get("url") or os.getenv("PLEX_URL") or DEFAULT_URL,
        saved.get("token") or os.getenv("PLEX_TOKEN") or "",
    )


def client(url: str | None = None, token: str | None = None, **kw) -> httpx.Client:
    if not (url and token):
        saved_url, saved_token = credentials()
        url, token = url or saved_url, token or saved_token
    return httpx.Client(
        base_url=url,
        headers={"Accept": "application/json", "X-Plex-Token": token},
        timeout=30,
        **kw,
    )


def _items(c: httpx.Client, section: str, type_: int) -> Iterator[dict]:
    start = 0
    while True:
        r = c.get(
            f"/library/sections/{section}/all",
            params={"type": type_, "includeGuids": 1, "X-Plex-Container-Start": start, "X-Plex-Container-Size": PAGE},
        )
        r.raise_for_status()
        mc = r.json()["MediaContainer"]
        items = mc.get("Metadata", [])
        yield from items
        start += len(items)
        if not items or start >= mc.get("totalSize", start):
            return


def _parts(item: dict) -> list[dict]:
    return [p for m in item.get("Media", []) for p in m.get("Part", [])]


def _streams(c: httpx.Client, rating_key: str) -> dict:
    r = c.get(f"/library/metadata/{rating_key}")
    r.raise_for_status()
    return _stream_info(r.json()["MediaContainer"]["Metadata"][0])


def _stream_info(item: dict) -> dict:
    streams = [s for p in _parts(item) for s in p.get("Stream", [])]
    # Encoding details from the first file only (the one an encoder would process first).
    first = (_parts(item) or [{}])[0].get("Stream", [])
    video = next((s for s in first if s.get("streamType") == 1), {})
    tracks = [
        {"lang": s.get("languageCode"), "codec": s.get("codec"), "channels": s.get("channels"), "bitrate": s.get("bitrate")}
        for s in first
        if s.get("streamType") == 2
    ]
    audio = sorted({s["languageCode"] for s in streams if s.get("streamType") == 2 and s.get("languageCode")})
    subs = sorted({s["languageCode"] for s in streams if s.get("streamType") == 3 and s.get("languageCode")})
    # VOSTFR: original audio only, French subtitles available.
    return {
        "audio_langs": audio,
        "subtitle_langs": subs,
        "vostfr": bool(audio) and "fra" not in audio and "fra" in subs,
        "video_bitrate": video.get("bitrate"),  # kb/s
        "audio_tracks": tracks,
        # Kometa (ex-PMM) marks items whose poster it replaced with an overlaid copy.
        "overlay": any(l.get("tag") == "Overlay" for l in item.get("Label", [])),
    }


def _imdb(item: dict) -> dict:
    out = {}
    for g in item.get("Guid", []):
        if g["id"].startswith("imdb://"):
            out["imdb_id"] = g["id"].removeprefix("imdb://")
    if str(item.get("audienceRatingImage", "")).startswith("imdb://"):
        out["imdb_rating"] = item.get("audienceRating")
    return out


def _video(item: dict) -> dict:
    m = (item.get("Media") or [{}])[0]
    return {"codec": m.get("videoCodec"), "resolution": m.get("videoResolution"), "bitrate": m.get("bitrate"), "duration_ms": m.get("duration")}


def _files(parts: list[dict]) -> list[dict]:
    return [{"path": p["file"], "size": p.get("size", 0)} for p in parts if p.get("file")]


def _unique(files: list[dict]) -> list[dict]:
    return list({f["path"]: f for f in files}.values())


def _versions(item: dict) -> list[dict]:
    """One entry per Plex "Media": a film split in cd1/cd2 is one version with two files, not two copies."""
    out = []
    for m in item.get("Media", []):
        files = _files(m.get("Part", []))
        if files:
            out.append(
                {
                    "path": _path(files),
                    "files": [f["path"] for f in files],
                    "size": sum(f["size"] for f in files),
                    "resolution": m.get("videoResolution"),
                    "codec": m.get("videoCodec"),
                    "duration_ms": m.get("duration"),
                }
            )
    return out


def _path(files: list[dict]) -> str | None:
    if not files:
        return None
    return files[0]["path"] if len(files) == 1 else os.path.commonpath([f["path"] for f in files])


def _saga(item: dict) -> str | None:
    """Kometa names TMDb collections "<Name> - Saga"; other collections (Trending, Oscars, universes) are lists, not sagas."""
    for t in item.get("Collection", []):
        if t.get("tag", "").endswith(" - Saga"):
            return t["tag"].removesuffix(" - Saga").strip()
    return None


def movies(c: httpx.Client, section: str) -> Iterator[Card]:
    for m in _items(c, section, 1):
        files = _files(_parts(m))
        yield Card(
            id=f"plex:{m['ratingKey']}",
            source="plex",
            kind="movie",
            library="films",
            title=m["title"],
            year=m.get("year"),
            size_bytes=sum(p.get("size", 0) for p in _parts(m)),
            path=_path(files),
            thumb_url=m.get("thumb"),
            meta={
                "last_viewed_at": m.get("lastViewedAt"),
                "view_count": m.get("viewCount", 0),
                "trailer_key": m.get("primaryExtraKey"),
                "section": section,
                "studio": m.get("studio"),
                "saga": _saga(m),
                "files": files,
                "versions": _versions(m),
                **_video(m),
                **_imdb(m),
                **_streams(c, m["ratingKey"]),
            },
        )


def seasons(c: httpx.Client, section: str) -> Iterator[Card]:
    shows = {s["ratingKey"]: s for s in _items(c, section, 2)}
    by_season: dict[str, list[dict]] = {}
    for e in _items(c, section, 4):
        by_season.setdefault(e["parentRatingKey"], []).append(e)
    for s in _items(c, section, 3):
        eps = by_season.get(s["ratingKey"])
        if not eps:
            continue
        show = shows.get(s["parentRatingKey"], {})
        files = _unique(_files([p for e in eps for p in _parts(e)]))  # a double episode is one file
        viewed = [e["lastViewedAt"] for e in eps if e.get("lastViewedAt")]
        yield Card(
            id=f"plex:{s['ratingKey']}",
            source="plex",
            kind="season",
            library="series",
            title=f"{s.get('parentTitle', '')} — {s['title']}",
            year=show.get("year") or s.get("parentYear"),
            size_bytes=sum(f["size"] for f in files),
            path=_path(files),
            thumb_url=s.get("thumb") or s.get("parentThumb"),
            meta={
                "last_viewed_at": max(viewed, default=None),
                "view_count": len(viewed),
                "episode_count": len(eps),
                "trailer_key": show.get("primaryExtraKey"),
                "section": section,
                "files": files,
                **_video(eps[0]),
                "duration_ms": sum((e.get("Media") or [{}])[0].get("duration") or 0 for e in eps),
                **_imdb(show),
                # shortcut: languages from the first episode only, check every episode if seasons mix releases.
                **_streams(c, eps[0]["ratingKey"]),
            },
        )


def episodes(c: httpx.Client, season: Card) -> list[Card]:
    """The season's episodes as cards. Episodes sharing a file make a single card: deleting one would delete the other."""

    def get(path: str) -> list[dict]:
        r = c.get(path)
        r.raise_for_status()
        return r.json()["MediaContainer"].get("Metadata", [])

    keys = [e["ratingKey"] for e in get(f"/library/metadata/{season.id.removeprefix('plex:')}/children")]
    items = [e for n in range(0, len(keys), 50) for e in get(f"/library/metadata/{','.join(keys[n : n + 50])}")]
    groups: list[tuple[set[str], list[dict]]] = []
    for e in sorted(items, key=lambda e: e.get("index") or 0):
        paths = {f["path"] for f in _files(_parts(e))}
        if not paths:
            continue
        shared = [g for g in groups if g[0] & paths]
        merged = (paths.union(*(g[0] for g in shared)), [x for g in shared for x in g[1]] + [e])
        groups = [g for g in groups if g not in shared] + [merged]
    return [_episode(season, eps) for _, eps in sorted(groups, key=lambda g: g[1][0].get("index") or 0)]


def _episode(season: Card, eps: list[dict]) -> Card:
    first = eps[0]
    media = {tuple(p.get("file") for p in m.get("Part", [])): m for e in eps for m in e.get("Media", [])}
    item = {**first, "Media": list(media.values())}
    files = _unique(_files(_parts(item)))
    numbers = [e.get("index") or 0 for e in eps]
    code = f"S{first.get('parentIndex') or 0:02d}E{numbers[0]:02d}" + (f"-E{numbers[-1]:02d}" if len(eps) > 1 else "")
    return Card(
        id=f"plex:{first['ratingKey']}",
        source="plex",
        kind="episode",
        library="series",
        title=f"{first.get('grandparentTitle', '')} — {code} · {' / '.join(e.get('title', '') for e in eps)}",
        year=first.get("year"),
        size_bytes=sum(f["size"] for f in files),
        path=_path(files),
        thumb_url=first.get("thumb") or season.thumb_url,
        meta={
            "last_viewed_at": max((e["lastViewedAt"] for e in eps if e.get("lastViewedAt")), default=None),
            "view_count": max(e.get("viewCount", 0) for e in eps),
            "section": season.meta.get("section"),
            "season_id": season.id,
            "index": numbers[0],
            "files": files,
            "versions": _versions(item),
            **_video(item),
            **_stream_info(item),
            "imdb_id": season.meta.get("imdb_id"),  # the show's: that is how Sonarr finds it
        },
    )


def episode_code(card: Card) -> str:
    """"Show — S01E03-E04", the episode titles left out."""
    m = re.match(r".*? — S\d+E\d+(?:-E\d+)?", card.title)
    return m[0] if m else card.title


def scan(c: httpx.Client) -> Iterator[Card]:
    r = c.get("/library/sections")
    r.raise_for_status()
    for d in r.json()["MediaContainer"].get("Directory", []):
        if d["type"] == "movie":
            yield from movies(c, d["key"])
        elif d["type"] == "show":
            yield from seasons(c, d["key"])


def refresh(card: Card) -> bool:
    """Ask Plex to rescan only the folder of a card whose files moved. Best effort: never blocks the move."""
    section, files = card.meta.get("section"), card.meta.get("files") or []
    if not section or not files:
        return False  # cards scanned before "section" was stored: Plex's own scan will catch up
    folder = card.path if len(files) > 1 and card.path else os.path.dirname(files[0]["path"])
    try:
        with client() as c:
            c.get(f"/library/sections/{section}/refresh", params={"path": folder}).raise_for_status()
        return True
    except (httpx.HTTPError, KeyError):
        return False


def trailer_url(c: httpx.Client, extra_key: str) -> str | None:
    """Public URL of a Plex trailer (Plex redirects online trailers to a signed CDN link, token-free)."""
    r = c.get(extra_key)
    r.raise_for_status()
    media = r.json()["MediaContainer"]["Metadata"][0].get("Media", [])
    if not media:
        return None
    # Prefer 720p: enough for a phone, lighter than 1080p.
    best = min(media, key=lambda m: abs((m.get("height") or 0) - 720))
    r = c.get(best["Part"][0]["key"], follow_redirects=False)
    loc = r.headers.get("location", "")
    # shortcut: only online (redirected) trailers; local trailer files would need a token-hiding stream proxy.
    ok = r.status_code in (301, 302, 307) and loc.startswith("https://") and c.headers["X-Plex-Token"] not in loc
    return loc if ok else None


def dup_key(card: Card) -> tuple:
    if card.kind == "movie" and card.meta.get("imdb_id"):
        return ("imdb", card.meta["imdb_id"])
    if card.kind == "episode":
        return (card.kind, episode_code(card).casefold(), card.year)
    return (card.kind, card.title.casefold(), card.year)


def _copies(group: list[Card]) -> list[dict]:
    """Every copy of a film or season, whether Plex keeps them in one item or in several."""
    copies: dict[str, dict] = {}  # by first file: one file listed in two libraries is a single copy
    for c in group:
        whole = {
            "path": c.path,
            "files": [f["path"] for f in c.meta.get("files", [])],
            "size": c.size_bytes,
            **{k: c.meta.get(k) for k in ("resolution", "codec", "duration_ms")},
        }
        for v in c.meta.get("versions") or [whole]:
            if v["files"]:
                copies.setdefault(v["files"][0], {"id": c.id, **v})
    # Plex also files trailers and bonuses under the film: much shorter than the longest one = not a copy.
    longest = max((v["duration_ms"] or 0 for v in copies.values()), default=0)
    return [v for v in copies.values() if not v["duration_ms"] or v["duration_ms"] >= longest * 0.6]


def mark_duplicates(cards: list[Card]) -> list[Card]:
    """Same movie (IMDb id) or same season (title + year) present several times: every card lists all the copies."""
    groups: dict[tuple, list[Card]] = {}
    for c in cards:
        groups.setdefault(dup_key(c), []).append(c)
    for group in groups.values():
        copies = _copies(group)
        for c in group:
            c.meta["copies"] = copies if len(copies) > 1 else []
    return cards


def mark_sagas(cards: list[Card]) -> list[Card]:
    """How many films of the saga are in the library, and their total size (shown on the back of the card)."""
    groups: dict[str, list[Card]] = {}
    for c in cards:
        if saga := c.meta.get("saga"):
            groups.setdefault(saga, []).append(c)
    for group in groups.values():
        for c in group:
            c.meta["saga_count"], c.meta["saga_size"] = len(group), sum(o.size_bytes for o in group)
    return cards


def poster_urls(c: httpx.Client, card: Card) -> Iterator[str]:
    """Posters to try, best first. The one selected in Plex can be a dead link, or a copy overlaid by Kometa."""

    def others() -> list[str]:
        r = c.get(f"/library/metadata/{card.id.removeprefix('plex:')}/posters")
        return [p["key"] for p in r.json()["MediaContainer"].get("Metadata", []) if p.get("key")] if r.status_code == 200 else []

    if card.meta.get("overlay"):
        yield from [k for k in others() if "url=metadata%3A%2F%2Fposters" in k][:1]  # agent poster, no overlay
    yield card.thumb_url
    yield from others()[:3]
