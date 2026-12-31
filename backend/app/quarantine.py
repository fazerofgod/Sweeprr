"""Reversible delete: move files into <volume>/<share>/.quarantine/, same filesystem, journaled by the caller.

/volume2/Films/A/a.mkv -> /volume2/Films/.quarantine/A/a.mkv
Nothing is removed by a swipe: only purge() and empty_bin(), behind an explicit confirmation, delete files.
"""

import os
from pathlib import Path

QUARANTINE = ".quarantine"  # dot folder: Plex and DSM indexing skip it
BIN = ".corbeille-"  # recycle bins of Sonarr and Radarr, as named by Sweeprr
# A sidecar is never a video: "Film.mkv" must not drag "Film.4k.mkv" (another version) along.
VIDEO = {".mkv", ".mp4", ".avi", ".m4v", ".mov", ".ts", ".m2ts", ".wmv", ".mpg", ".mpeg", ".iso"}


class Refused(Exception):
    """A move that would be unsafe (outside the media volumes, overwrite, already quarantined)."""


def roots() -> list[Path]:
    return [Path(v) for v in os.getenv("SWEEPRR_VOLUMES", "/volume1,/volume2").split(",") if v]


def target(src: Path, allowed: list[Path]) -> Path:
    real = src.resolve(strict=True)  # follows symlinks: the real file must be inside a volume
    for root in allowed:
        root = root.resolve()
        if real.is_relative_to(root):
            rel = real.relative_to(root)
            if len(rel.parts) < 2:
                raise Refused(f"fichier à la racine du volume : {real}")
            if QUARANTINE in rel.parts:
                raise Refused(f"déjà en quarantaine : {real}")
            return root / rel.parts[0] / QUARANTINE / Path(*rel.parts[1:])
    raise Refused(f"hors des volumes autorisés : {real}")


def sidecars(f: Path) -> list[Path]:
    """Subtitles / nfo next to a video: same name, extra suffix (film.fr.srt, film.nfo)."""
    stem = f.name.rsplit(".", 1)[0] + "."
    entries = [p for p in f.parent.iterdir() if p.is_file()]
    # "Film.4k.fr.srt" belongs to "Film.4k.mkv", not to "Film.mkv": the longest matching video name wins.
    others = [v.name.rsplit(".", 1)[0] + "." for v in entries if v != f and v.suffix.lower() in VIDEO]
    return sorted(
        p
        for p in entries
        if p != f
        and p.name.startswith(stem)
        and p.suffix.lower() not in VIDEO
        and not any(len(o) > len(stem) and p.name.startswith(o) for o in others)
    )


def plan(files: list[str], allowed: list[Path]) -> list[tuple[Path, Path]]:
    moves: dict[Path, Path] = {}
    for name in files:
        f = Path(name)
        if not f.is_file():
            raise Refused(f"fichier introuvable : {f}")
        for p in [f, *sidecars(f)]:
            real = p.resolve()
            moves.setdefault(real, target(real, allowed))
    for dst in moves.values():
        if dst.exists():
            raise Refused(f"existe déjà en quarantaine : {dst}")
    return list(moves.items())


def move_all(moves: list[tuple[Path, Path]]) -> None:
    """All or nothing: on any failure, already moved files go back."""
    done: list[tuple[Path, Path]] = []
    try:
        for src, dst in moves:
            dst.parent.mkdir(parents=True, exist_ok=True)
            os.rename(src, dst)  # same filesystem: instant, no copy
            done.append((src, dst))
    except OSError:
        for src, dst in reversed(done):
            os.rename(dst, src)
        raise


def restore(moves: list[tuple[Path, Path]]) -> None:
    for src, dst in moves:
        if src.exists():
            raise Refused(f"un fichier occupe déjà l'emplacement d'origine : {src}")
    move_all([(dst, src) for src, dst in moves])


def in_quarantine(p: Path, allowed: list[Path]) -> bool:
    real = p.resolve()
    return QUARANTINE in real.parts and any(real.is_relative_to(r.resolve()) for r in allowed)


def purge(files: list[Path], allowed: list[Path]) -> int:
    """Delete quarantined files for good; returns bytes freed. Refuses anything outside a .quarantine folder."""
    for f in files:
        if not in_quarantine(f, allowed):
            raise Refused(f"pas dans une quarantaine : {f}")
    freed = 0
    for f in files:
        if f.is_file():
            freed += f.stat().st_size
            f.unlink()
        # Drop the folders left empty, up to the .quarantine folder itself.
        d = f.parent
        while d.name != QUARANTINE and in_quarantine(d, allowed):
            try:
                d.rmdir()
            except OSError:
                break
            d = d.parent
    return freed


def is_bin(folder: Path, allowed: list[Path]) -> bool:
    """Only a folder under the name Sweeprr gives: a library set as recycle bin by mistake must never be emptied."""
    real = folder.resolve()
    return real.name.startswith(BIN) and real.is_dir() and any(real.is_relative_to(r.resolve()) for r in allowed)


def bin_files(folder: Path) -> list[Path]:
    return [Path(d) / f for d, _, names in os.walk(folder) for f in names]  # links are listed, never followed


def empty_bin(folder: Path, allowed: list[Path]) -> int:
    """Delete everything in a recycle bin, not the bin itself; returns bytes freed."""
    if not is_bin(folder, allowed):
        raise Refused(f"pas une corbeille de Sweeprr : {folder}")
    freed = 0
    for f in bin_files(folder):
        size = f.lstat().st_size
        f.unlink()
        freed += size
    for d, _, _ in os.walk(folder, topdown=False):
        if Path(d) != folder:
            try:
                os.rmdir(d)
            except OSError:  # DSM may keep an index folder of its own
                pass
    return freed
