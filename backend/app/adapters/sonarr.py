"""Sonarr connector: find lighter releases of a season (C411, through Sonarr's own indexers) and read its state."""

import os
import re

import httpx

from .. import db
from ..models import Card

DEFAULT_URL = "http://host.docker.internal:8989"  # Sonarr on the same NAS, seen from the container
SEARCH_TIMEOUT = 60  # a season search takes ~30 s: Sonarr waits for Prowlarr, which waits for the tracker


class SonarrError(Exception):
    """Something the user can read: Sonarr missing, unreachable, or refusing."""


def credentials() -> tuple[str, str]:
    """(url, key): the key saved in the settings, else the .env values. Key may be ''."""
    saved = db.get_config("api_keys") or {}
    return os.getenv("SONARR_URL") or DEFAULT_URL, saved.get("SONARR_API_KEY") or os.getenv("SONARR_API_KEY") or ""


def client(**kw) -> httpx.Client:
    url, key = credentials()
    if not key:
        raise SonarrError("Clé API Sonarr manquante : ajoute-la dans le menu, Sonarr et Radarr")
    return httpx.Client(base_url=f"{url.rstrip('/')}/api/v3", headers={"X-Api-Key": key}, timeout=SEARCH_TIMEOUT, **kw)


def call(c: httpx.Client, method: str, path: str, **kw):
    """JSON answer, or a SonarrError with a readable reason."""
    try:
        r = c.request(method, path, **kw)
    except httpx.TimeoutException as e:
        raise SonarrError("Sonarr ou C411 met trop de temps à répondre") from e
    except httpx.HTTPError as e:
        raise SonarrError("Sonarr est injoignable") from e
    if r.status_code == 401:
        raise SonarrError("Clé API Sonarr refusée : vérifie-la dans le menu, Sonarr et Radarr")
    if r.is_error:
        try:
            body = r.json()
            first = body[0] if isinstance(body, list) else body
            reason = first.get("errorMessage") or first.get("message")
        except (ValueError, LookupError, AttributeError):
            reason = None
        raise SonarrError(f"Sonarr : {reason or f'erreur {r.status_code}'}")
    try:
        return r.json()
    except ValueError as e:
        raise SonarrError("Réponse de Sonarr illisible : vérifie son adresse") from e


def locate(c: httpx.Client, card: Card) -> dict:
    """The Sonarr season holding exactly this card's files: {series_id, season, files}."""
    paths = {f["path"] for f in card.meta.get("files", [])}
    if card.kind != "season" or not paths:
        raise SonarrError("Seules les saisons de séries peuvent être remplacées")
    imdb, one = card.meta.get("imdb_id"), next(iter(paths))
    for s in call(c, "GET", "/series"):
        if not (imdb and s.get("imdbId") == imdb) and not one.startswith(s["path"].rstrip("/") + "/"):
            continue
        files = call(c, "GET", "/episodefile", params={"seriesId": s["id"]})
        mine = [f for f in files if f["path"] in paths]
        if len(mine) < len(paths):
            continue
        seasons = {f["seasonNumber"] for f in mine}
        if len(seasons) > 1:
            raise SonarrError("Cette carte mélange plusieurs saisons dans Sonarr")
        season = seasons.pop()
        return {"series_id": s["id"], "season": season, "files": [f for f in files if f["seasonNumber"] == season]}
    raise SonarrError("Sonarr ne connaît pas tous les fichiers de cette saison : actualise la série dans Sonarr, puis relis la médiathèque")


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


def lighter(c: httpx.Client, card: Card) -> tuple[dict, dict]:
    """(where the season is in Sonarr, what the app shows): full-season releases strictly lighter than the files."""
    where = locate(c, card)
    size = sum(f["size"] for f in where["files"])
    results = []
    for r in call(c, "GET", "/release", params={"seriesId": where["series_id"], "seasonNumber": where["season"]}):
        same = r.get("mappedSeriesId") == where["series_id"] and r.get("mappedSeasonNumber") == where["season"]
        if not (same and r.get("fullSeason") and 0 < r["size"] < size):
            continue
        saved = size - r["size"]
        results.append(
            {
                "guid": r["guid"],
                "indexerId": r["indexerId"],
                "title": r["title"],
                "language": tag(r["title"], LANGUAGES) or ", ".join(x["name"] for x in r.get("languages", [])) or None,
                "sizeBytes": r["size"],
                "savingsBytes": saved,
                "savingsPercent": round(saved / size * 100),
                "seeders": r.get("seeders") or 0,
                "quality": r["quality"]["quality"]["name"],
                "codec": tag(r["title"], CODECS),
            }
        )
    results.sort(key=lambda r: (r["seeders"] == 0, -r["savingsBytes"]))
    current = {"sizeBytes": size, "quality": where["files"][0]["quality"]["quality"]["name"], "language": _current_language(card)}
    keep_old = bool(call(c, "GET", "/config/mediamanagement").get("recycleBin"))
    return where, {"current": current, "results": results, "recycleBin": keep_old}
