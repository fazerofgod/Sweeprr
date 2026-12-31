"""Sonarr connector: find lighter releases of a season (C411, through Sonarr's own indexers) and read its state.

Its client and call() also serve Radarr, whose API has the same shape.
"""

import os
import re

import httpx

from .. import db
from ..models import Card

DEFAULT_URL = "http://host.docker.internal:8989"  # Sonarr on the same NAS, seen from the container
RADARR_URL = "http://host.docker.internal:7878"
SEARCH_TIMEOUT = 60  # a season search takes ~30 s: Sonarr waits for Prowlarr, which waits for the tracker


class SonarrError(Exception):
    """Something the user can read: Sonarr missing, unreachable, or refusing."""


def credentials(app: str = "sonarr") -> tuple[str, str]:
    """(url, key): the key saved in the settings, else the .env values. Key may be ''."""
    saved = db.get_config("api_keys") or {}
    name, default = app.upper(), RADARR_URL if app == "radarr" else DEFAULT_URL
    return os.getenv(f"{name}_URL") or default, saved.get(f"{name}_API_KEY") or os.getenv(f"{name}_API_KEY") or ""


def client(app: str = "sonarr", **kw) -> httpx.Client:
    url, key = credentials(app)
    if not key:
        raise SonarrError(f"Clé API {app.title()} manquante : ajoute-la dans le menu, Sonarr et Radarr")
    c = httpx.Client(base_url=f"{url.rstrip('/')}/api/v3", headers={"X-Api-Key": key}, timeout=SEARCH_TIMEOUT, **kw)
    c.label = app.title()  # named in call()'s messages
    return c


def call(c: httpx.Client, method: str, path: str, **kw):
    """JSON answer, or a SonarrError with a readable reason. An httpx cause means the app itself is out of reach."""
    label = getattr(c, "label", "Sonarr")
    try:
        r = c.request(method, path, **kw)
    except httpx.TimeoutException as e:
        raise SonarrError(f"{label} ou C411 met trop de temps à répondre") from e
    except httpx.HTTPError as e:
        raise SonarrError(f"{label} est injoignable") from e
    if r.status_code == 401:
        raise SonarrError(f"Clé API {label} refusée : vérifie-la dans le menu, Sonarr et Radarr") from httpx.HTTPError("401")
    if r.is_error:
        try:
            body = r.json()
            first = body[0] if isinstance(body, list) else body
            reason = first.get("errorMessage") or first.get("message")
        except (ValueError, LookupError, AttributeError):
            reason = None
        raise SonarrError(f"{label} : {reason or f'erreur {r.status_code}'}")
    try:
        return r.json()
    except ValueError as e:
        raise SonarrError(f"Réponse de {label} illisible : vérifie son adresse") from e


def locate(c: httpx.Client, card: Card) -> dict:
    """The Sonarr season holding exactly this card's files: {series_id, season, files}.

    For an episode: the one file of the card that Sonarr manages (other versions stay), plus its episodes and numbers.
    """
    paths = {f["path"] for f in card.meta.get("files", [])}
    if card.kind not in ("season", "episode") or not paths:
        raise SonarrError("Seules les saisons et les épisodes de séries peuvent être remplacés")
    imdb, one = card.meta.get("imdb_id"), next(iter(paths))
    for s in call(c, "GET", "/series"):
        if not (imdb and s.get("imdbId") == imdb) and not one.startswith(s["path"].rstrip("/") + "/"):
            continue
        files = call(c, "GET", "/episodefile", params={"seriesId": s["id"]})
        mine = [f for f in files if f["path"] in paths]
        if card.kind == "episode":
            if not mine:
                continue
            if len(mine) > 1:
                raise SonarrError("Sonarr gère plusieurs fichiers pour cette carte")
            season = mine[0]["seasonNumber"]
            held = [e for e in call(c, "GET", "/episode", params={"seriesId": s["id"], "seasonNumber": season}) if e.get("episodeFileId") == mine[0]["id"]]
            if not held:
                raise SonarrError("La saison a changé dans Sonarr : relance la recherche")
            return {"series_id": s["id"], "season": season, "files": mine,
                    "episodes": [e["id"] for e in held], "numbers": [e["episodeNumber"] for e in held]}  # fmt: skip
        if len(mine) < len(paths):
            continue
        seasons = {f["seasonNumber"] for f in mine}
        if len(seasons) > 1:
            raise SonarrError("Cette carte mélange plusieurs saisons dans Sonarr")
        season = seasons.pop()
        return {"series_id": s["id"], "season": season, "files": [f for f in files if f["seasonNumber"] == season]}
    what = "le fichier de cet épisode" if card.kind == "episode" else "tous les fichiers de cette saison"
    raise SonarrError(f"Sonarr ne connaît pas {what} : actualise la série dans Sonarr, puis relis la médiathèque")


LANGUAGES = (  # first match wins: a MULTI.VFF release is a MULTI
    ("MULTI", r"MULTI"),
    ("VOSTFR", r"VOSTFR|SUBFRENCH"),
    ("VFF", r"VFF|TRUEFRENCH"),
    ("VFQ", r"VFQ"),
    ("FR", r"FRENCH|VF\d?|VFI"),
)
CODECS = (("x265", r"[XH]\.?265|HEVC"), ("x264", r"[XH]\.?264|AVC"), ("AV1", r"AV1"))


def tag(title: str, table: tuple) -> str | None:
    return next((name for name, rx in table if re.search(rf"(?<![A-Z0-9])(?:{rx})(?![A-Z0-9])", title.upper())), None)


def _current_language(card: Card) -> str | None:
    audio = card.meta.get("audio_langs") or []
    if card.meta.get("vostfr"):
        return "VOSTFR"
    if "fra" in audio:
        return "MULTI" if len(audio) > 1 else "FR"
    return audio[0].upper() if audio else None


def result(r: dict, current_size: int, blocked: str | None) -> dict:
    """One release as the app shows it (also used by Radarr). savings are negative when it is heavier."""
    size = r.get("size") or 0
    saved = current_size - size if size else 0  # unknown size: no gain announced
    return {
        "guid": r["guid"],
        "indexerId": r["indexerId"],
        "title": r["title"],
        "language": tag(r["title"], LANGUAGES) or ", ".join(x["name"] for x in r.get("languages") or []) or None,
        "sizeBytes": size,
        "savingsBytes": saved,
        "savingsPercent": round(saved / current_size * 100) if current_size else 0,
        "seeders": r.get("seeders") or 0,
        "quality": quality(r),
        "codec": tag(r["title"], CODECS),
        "blocked": blocked,
    }


def quality(item: dict) -> str | None:
    return ((item.get("quality") or {}).get("quality") or {}).get("name")


def report(app: str, card: Card, size: int, held: str | None, results: list[dict], conf: dict, keeps_old: bool = False) -> dict:
    results.sort(key=lambda r: (r["blocked"] is not None, r["seeders"] == 0, -r["savingsBytes"]))
    current = {"sizeBytes": size, "quality": held, "language": _current_language(card)}
    return {"app": app, "current": current, "results": results, "recycleBin": bool(conf.get("recycleBin")), "keepsOld": keeps_old}


def lighter(c: httpx.Client, card: Card) -> tuple[dict, dict]:
    """(where the season or episode is in Sonarr, what the app shows): every release, with why some cannot replace it."""
    where = locate(c, card)
    size = sum(f["size"] for f in where["files"])
    results, one = [], card.kind == "episode"
    search = {"episodeId": where["episodes"][0]} if one else {"seriesId": where["series_id"], "seasonNumber": where["season"]}
    for r in call(c, "GET", "/release", params=search):
        same = r.get("mappedSeriesId") == where["series_id"] and r.get("mappedSeasonNumber") == where["season"]
        if not same:
            blocked = "Autre série ou saison"
        elif not one:
            blocked = None if r.get("fullSeason") else "Épisode seul"
        elif r.get("fullSeason"):
            blocked = "Saison entière"
        else:  # a release holding a neighbour too would overwrite it
            blocked = None if set(r.get("mappedEpisodeNumbers") or []) == set(where["numbers"]) else "Autre épisode"
        results.append(result(r, size, blocked))
    conf = call(c, "GET", "/config/mediamanagement")
    return where, report("sonarr", card, size, quality(where["files"][0]), results, conf)
