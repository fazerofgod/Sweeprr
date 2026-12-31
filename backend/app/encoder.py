"""Re-encode confirmed "compress" choices on the NAS: hardware HEVC (VAAPI), one file at a time.

Each file is encoded next to itself (same filesystem), checked, then swapped:
the original goes to quarantine (restorable) and the new file takes its place as <stem>.mkv.
"""

import json
import logging
import os
import signal
import subprocess
import threading
from pathlib import Path

from . import db, quarantine, schedule
from .adapters import plex

TICK = 5  # seconds between two looks at the queue and at the schedule
TMP = ".sweeprr-tmp-"  # dot prefix: Plex ignores the file while it is being written
DEVICE = os.getenv("SWEEPRR_VAAPI", "/dev/dri/renderD128")
# Already efficient audio is copied; anything heavier (dts, truehd, flac, pcm) becomes AAC. Mirrors estimate.ts.
LIGHT_AUDIO = {"aac", "ac3", "eac3", "mp3", "opus", "vorbis"}

progress: dict[str, float] = {}  # card_id -> 0..1, read by GET /api/queue
_proc: subprocess.Popen | None = None
# "off" (not started: dev, or SWEEPRR_ENCODE unset), "unavailable" (no working HEVC encoder), else the VAAPI driver in use.
state = "off"
# iHD: Broadwell and newer (Apollo/Gemini Lake: DS218+, DS918+, DS920+, DS224+...); i965: older chips.
DRIVERS = ("iHD", "i965")


def detect() -> str | None:
    """Encode one second of test pattern with each driver; the first that works is used for real files."""
    for drv in DRIVERS:
        test = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-init_hw_device", f"vaapi=va:{DEVICE}",
                "-f", "lavfi", "-i", "testsrc=size=640x360:duration=1", "-filter_hw_device", "va",
                "-vf", "format=nv12,hwupload", "-c:v", "hevc_vaapi", "-f", "null", "-"]
        try:
            if subprocess.run(test, env={**os.environ, "LIBVA_DRIVER_NAME": drv}, capture_output=True, timeout=60).returncode == 0:
                return drv
        except (OSError, subprocess.TimeoutExpired):
            pass
    return None


def _freeze_while_held(proc: subprocess.Popen, done: threading.Event) -> None:
    """SIGSTOP ffmpeg while held, SIGCONT when allowed again: the file resumes where it stopped."""
    frozen = False
    while not done.wait(TICK):
        schedule.watch(proc.pid)
        held = schedule.hold() is not None
        if held != frozen:
            proc.send_signal(signal.SIGSTOP if held else signal.SIGCONT)
            frozen = held


class Failed(Exception):
    pass


def probe(f: Path) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(f)], capture_output=True, text=True, check=True
    ).stdout
    return json.loads(out)


def command(src: Path, dst: Path, info: dict, kbps: int) -> list[str]:
    cmd = [
        "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-progress", "pipe:1",
        # Hardware decode when the codec allows it, software decode + upload otherwise (xvid, ...).
        "-init_hw_device", f"vaapi=va:{DEVICE}", "-hwaccel", "vaapi", "-hwaccel_device", "va",
        "-hwaccel_output_format", "vaapi", "-filter_hw_device", "va",
        "-i", str(src),
        "-map", "0:v:0", "-map", "0:a?", "-map", "0:s?", "-map", "0:t?",
        # scale_vaapi=format=nv12: 10-bit sources become 8-bit on the GPU (most Intel NAS chips have no 10-bit encoder).
        "-vf", "format=nv12|vaapi,hwupload,scale_vaapi=format=nv12",
        "-c:v", "hevc_vaapi", "-b:v", f"{kbps}k", "-maxrate", f"{kbps * 3 // 2}k", "-bufsize", f"{kbps * 2}k",
        "-c:s", "copy", "-c:t", "copy", "-map_metadata", "0", "-map_chapters", "0",
    ]
    streams = info.get("streams", [])
    for i, s in enumerate(x for x in streams if x.get("codec_type") == "audio"):
        if s.get("codec_name") in LIGHT_AUDIO:
            cmd += [f"-c:a:{i}", "copy"]
        else:
            cmd += [f"-c:a:{i}", "aac", f"-b:a:{i}", "384k" if (s.get("channels") or 2) > 2 else "160k"]
    for i, s in enumerate(x for x in streams if x.get("codec_type") == "subtitle"):
        if s.get("codec_name") == "mov_text":  # mp4 text subtitles cannot go into mkv as is
            cmd += [f"-c:s:{i}", "srt"]
    return [*cmd, str(dst)]


def duration(info: dict) -> float:
    return float(info.get("format", {}).get("duration") or 0)


def encode_file(src: Path, kbps: int, on_progress=lambda p: None, stop: threading.Event | None = None) -> tuple[Path, Path]:
    """Encode src into a temp file beside it; returns (tmp, final). Nothing is moved yet."""
    global _proc
    final = src.with_suffix(".mkv")
    if final != src and final.exists():
        raise Failed(f"un autre fichier porte déjà ce nom : {final.name}")
    tmp = src.with_name(TMP + src.stem + ".mkv")
    info = probe(src)
    total = duration(info)
    try:
        env = {**os.environ, "LIBVA_DRIVER_NAME": state} if state in DRIVERS else None
        _proc = subprocess.Popen(command(src, tmp, info, kbps), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        watching = threading.Event()
        threading.Thread(target=_freeze_while_held, args=(_proc, watching), daemon=True).start()
        try:
            for line in _proc.stdout:
                if line.startswith("out_time_us=") and total and line[12:].strip().isdigit():
                    on_progress(min(1.0, int(line[12:]) / 1e6 / total))
        finally:
            watching.set()
        err = _proc.stderr.read()
        if _proc.wait() != 0:
            raise Failed("arrêté" if stop and stop.is_set() else f"ffmpeg : {err.strip()[-400:] or _proc.returncode}")
        # Never replace a file with a truncated or bigger one.
        got = duration(probe(tmp))
        if abs(got - total) > max(2.0, total * 0.01):
            raise Failed(f"durée incohérente après encodage ({got:.0f} s au lieu de {total:.0f} s)")
        if tmp.stat().st_size >= src.stat().st_size:
            raise Failed("le fichier ré-encodé n'est pas plus léger")
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    finally:
        _proc = None
    return tmp, final


def swap(src: Path, tmp: Path, final: Path, allowed: list[Path]) -> tuple[Path, Path]:
    """Original -> quarantine, encoded -> original place. Returns the journal move."""
    real = src.resolve()
    move = (real, quarantine.target(real, allowed))
    if move[1].exists():
        raise Failed(f"existe déjà en quarantaine : {move[1]}")
    quarantine.move_all([move])
    try:
        os.rename(tmp, final)
    except OSError:
        quarantine.move_all([(move[1], move[0])])
        raise
    return move


def process(card_id: str, stop: threading.Event | None = None) -> int:
    """Encode every file of the card; returns the new total size of the card."""
    card, opts = db.get_card(card_id), db.queue_options(card_id) or {}
    kbps = opts.get("video_kbps")
    if not card or not kbps:
        raise Failed("débit cible manquant")
    files = [Path(p) for p in db.acted_files(card)]  # listed once: nothing joins or leaves while encoding
    if not files:
        raise Failed("aucun fichier connu pour cette carte (relancer le scan)")
    allowed, size = quarantine.roots(), 0
    done = {Path(src) for src, _ in db.pending_moves(card_id)}  # retry after a failure: keep what already worked
    for i, f in enumerate(files):
        if f.resolve() in done and f.with_suffix(".mkv").is_file():
            size += f.with_suffix(".mkv").stat().st_size
            continue
        if not f.is_file():
            raise Failed(f"fichier introuvable : {f}")
        tmp, final = encode_file(f, kbps, lambda p: progress.__setitem__(card_id, (i + p) / len(files)), stop)
        db.log_moves(card_id, [swap(f, tmp, final, allowed)])  # journaled per file: a later failure keeps earlier swaps restorable
        size += final.stat().st_size
    return size


def restore(moves: list[tuple[Path, Path]]) -> None:
    """Undo re-encodes: the encoded file goes to quarantine as <stem>.reencode.mkv, the original comes back."""
    plan = []
    for src, dst in moves:
        enc = src.with_suffix(".mkv")
        if enc.exists():
            parked = dst.with_name(dst.stem + ".reencode.mkv")
            if parked.exists():
                raise quarantine.Refused(f"existe déjà en quarantaine : {parked}")
            plan.append((enc, parked))
        elif src.exists():
            raise quarantine.Refused(f"un fichier occupe déjà l'emplacement d'origine : {src}")
        plan.append((dst, src))
    quarantine.move_all(plan)


def worker(stop: threading.Event) -> None:
    db.requeue_interrupted()
    while not stop.wait(TICK):
        schedule.watch()
        if schedule.hold():
            continue
        card_id = db.next_queued()
        if not card_id:
            continue
        db.set_status(card_id, "encoding")
        progress[card_id] = 0.0
        try:
            db.set_status(card_id, "encoded", after_bytes=process(card_id, stop))
        except Exception as e:  # one bad file must not stop the queue
            db.set_status(card_id, "queued" if stop.is_set() else "error", None if stop.is_set() else str(e)[:500])
        finally:
            progress.pop(card_id, None)
            if db.pending_moves(card_id) and (card := db.get_card(card_id)):
                plex.refresh(card)  # even a half-done season has swapped files Plex should see


def start() -> threading.Event | None:
    global state
    drv = detect()
    if not drv:
        state = "unavailable"
        logging.getLogger("sweeprr").warning("no working VAAPI HEVC encoder on %s: re-encoding disabled", DEVICE)
        return None
    state = drv
    stop = threading.Event()
    threading.Thread(target=worker, args=(stop,), daemon=True, name="encoder").start()
    return stop


def shutdown(stop: threading.Event) -> None:
    stop.set()
    if _proc:
        _proc.send_signal(signal.SIGCONT)  # a frozen ffmpeg would ignore SIGTERM until continued
        _proc.terminate()
