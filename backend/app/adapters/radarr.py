"""Radarr connector: the same for a film. A film Radarr does not know yet is added unmonitored, with no search."""

import re
from pathlib import PurePosixPath

import httpx

from ..models import Card
from . import sonarr
from .sonarr import SonarrError, call


def _share(file: str) -> str:
    return str(PurePosixPath(*PurePosixPath(file).parts[:3]))


def roots(c: httpx.Client, files: list[str]) -> list[str]:
    """Radarr's root folders. The shares of these files join them: without that, it raises an alert on every film collection."""
    known = [r["path"].rstrip("/") for r in call(c, "GET", "/rootfolder")]
    for share in sorted({_share(f) for f in files if not any(f.startswith(r + "/") for r in known)}):
        try:
            call(c, "POST", "/rootfolder", json={"path": share})
            known.append(share)
        except SonarrError as e:
            if isinstance(e.__cause__, httpx.HTTPError):
                raise
            # Refused (not writable, parent of another root...): only the alert stays.
    return known


def add(c: httpx.Client, imdb: str, files: list[str]) -> dict:
    """Unmonitored and never searched: Radarr must not download anything by itself."""
    match = call(c, "GET", "/movie/lookup/imdb", params={"imdbId": imdb})
    if not match or match.get("imdbId") != imdb:
        raise SonarrError("Radarr ne trouve pas ce film d'après son identifiant IMDb")
    if not files:
        raise SonarrError("Aucun fichier connu pour ce film : relis la médiathèque")
    # Same share as the current file, so the film stays in the same Plex library.
    root = max((r for r in roots(c, files[:1]) if files[0].startswith(r + "/")), key=len, default=None) or _share(files[0])
    folder = re.sub(r'[/\\:*?"<>|]', "", match.get("folder") or f"{match['title']} ({match.get('year')})").strip(" .") or imdb
    return call(c, "POST", "/movie", json={
        **match, "path": f"{root}/{folder}", "qualityProfileId": call(c, "GET", "/qualityprofile")[0]["id"], "monitored": False,
        "minimumAvailability": "released", "addOptions": {"searchForMovie": False, "monitor": "none"},
    })  # fmt: skip


def managed(c: httpx.Client, movie_id: int, paths: list[str]) -> list[dict]:
    """The film's file as Radarr holds it, if any. Refuses one that is not this card's: an import would overwrite it."""
    files = call(c, "GET", "/moviefile", params={"movieId": movie_id})
    if any(f["path"] not in paths for f in files):
        raise SonarrError("Radarr gère déjà un autre fichier de ce film, qu'il écraserait : règle-le d'abord dans Radarr")
    return files


def lighter(c: httpx.Client, card: Card) -> tuple[dict, dict]:
    """(where the film is in Radarr, what the app shows)."""
    imdb, paths = card.meta.get("imdb_id"), [f["path"] for f in card.meta.get("files", [])]
    if not imdb:
        raise SonarrError("Film sans identifiant IMDb dans Plex : Radarr ne peut pas le chercher")
    movie = next((m for m in call(c, "GET", "/movie") if m.get("imdbId") == imdb), None) or add(c, imdb, paths)
    releases = call(c, "GET", "/release", params={"movieId": movie["id"]})
    # Read after the search: a film just added gets its folder scanned in the background.
    files = managed(c, movie["id"], paths)
    results = [sonarr.result(r, card.size_bytes, None if r.get("mappedMovieId") == movie["id"] else "Autre film") for r in releases]
    conf = call(c, "GET", "/config/mediamanagement")
    held = sonarr.quality(files[0]) if files else None
    return {"movie_id": movie["id"], "files": files}, sonarr.report("radarr", card, card.size_bytes, held, results, conf, not files)
