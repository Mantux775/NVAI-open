"""Musikvideo (seit 1.9.3): die Begleitung eines Songs (Song ohne Gesang) für Szenen, in denen niemand singt.

Im Music Clip bekamen nur die Gesangseinstellungen den Songabschnitt als Ton; alle übrigen das Instrumental, sonst
bewegen sich fremde Münder mit (jeder sichtbare Mund singt, sobald Gesang im Ton ist). Trommeln und Gitarren schlagen
mit der Begleitung trotzdem im Takt. Getrennt wird mit Mel-RoFormer (Kim, MIT) aus dem Bereich „Audio“: ein
Audio-Projekt aus dem Song, Aufgabe „Stimme“, die Spur „Begleitung“ kommt als FLAC in den Studio-Projektordner und
steht am Song (meta.backing_asset_id). Dauer gemessen: 33 s für 2:33 min (Modell laden 12 s).
"""
from __future__ import annotations

import asyncio
import logging
import shutil
import time
from pathlib import Path
from typing import Any

from . import audio_lab, config, db
from .i18n import t

log = logging.getLogger("nvai.music_video")

MODEL = "melroformer_kim"
# Laufende und gescheiterte Trennungen je Song (asset_id); fertige stehen am Song selbst
_runs: dict[str, dict[str, Any]] = {}


class MusicVideoError(ValueError):
    """Fehler, den der Nutzer beheben kann (Route: 400)."""


def backing_of(song_id: str) -> str | None:
    """Asset der Begleitung (Song ohne Gesang), wenn es sie gibt und die Datei noch da ist."""
    a = db.get_asset(song_id)
    bid = ((a.meta or {}).get("backing_asset_id") if a else None) or None
    if not bid:
        return None
    b = db.get_asset(bid)
    path = db.asset_file(b.filename) if b else None
    return bid if path is not None and path.exists() else None


def _ready() -> str | None:
    """Fehlt etwas für die Trennung, ein Satz dazu; sonst None."""
    if not audio_lab.env_ready():
        return t("Für die Begleitung fehlt die Audio-Umgebung: einmal im Bereich „Audio“ einrichten.",
                 "The backing track needs the audio environment: set it up once in the “Audio” area.")
    try:
        m = audio_lab.manifest(MODEL)
    except Exception:  # noqa: BLE001 - Manifest fehlt in alten Installationen
        m = None
    if not m or not audio_lab.model_installed(m):
        return t("Für die Begleitung fehlt das Modell „Stimme trennen“ (Mel-RoFormer): im Bereich „Audio“ laden.",
                 "The backing track needs the “Separate voice” model (Mel-RoFormer): download it in the “Audio” area.")
    return None


def state(song_id: str) -> dict[str, Any]:
    """Stand der Trennung: done (mit backing_asset_id), running, error (mit error), none (mit missing, wenn etwas fehlt)."""
    bid = backing_of(song_id)
    if bid:
        return {"status": "done", "backing_asset_id": bid}
    run = _runs.get(song_id)
    if run:
        return dict(run)
    return {"status": "none", "missing": _ready()}


async def start(song_id: str, folder: str = "") -> dict[str, Any]:
    """Trennung anstoßen (läuft im Hintergrund weiter); fertig oder laufend: den Stand zurück."""
    a = db.get_asset(song_id)
    if a is None:
        raise MusicVideoError(t("Unbekannter Song.", "Unknown song."))
    st = state(song_id)
    if st["status"] in ("done", "running"):
        return st
    missing = _ready()
    if missing:
        raise MusicVideoError(missing)
    _runs[song_id] = {"status": "running", "started": time.time()}
    asyncio.get_running_loop().create_task(_separate(song_id, folder))
    return dict(_runs[song_id])


async def _wait(job_id: str, limit_s: float = 3600) -> None:
    t0 = time.time()
    while time.time() - t0 < limit_s:
        job = db.get_job(job_id)
        if job is None:
            raise MusicVideoError(t("Auftrag verschwunden.", "Job disappeared."))
        if job.status == "done":
            return
        if job.status in ("error", "cancelled"):
            raise MusicVideoError(job.error or job.status)
        await asyncio.sleep(1.0)
    raise MusicVideoError(t("Die Trennung dauert zu lange.", "Separation takes too long."))


async def _separate(song_id: str, folder: str) -> None:
    try:
        song = db.get_asset(song_id)
        label = (song.meta or {}).get("original_name") or Path(song.filename).name if song else song_id
        ap = await audio_lab.create_project(song_id, None, name=t(f"Song: {label}", f"Song: {label}"))
        if ap.get("job_id"):
            await _wait(ap["job_id"])
        job = await audio_lab.submit_op(ap["id"], {"kind": "ai", "model": MODEL, "task": "voice", "track": "t_orig"})
        await _wait(job.id)
        p = audio_lab.load(ap["id"])
        tr = next((x for x in p["tracks"] if x.get("kind") == "stem" and (x.get("op") or {}).get("stem") == "rest"
                   and not x.get("offset")), None)
        if tr is None:
            raise MusicVideoError(t("Die Trennung lieferte keine Begleitung.", "Separation gave no backing track."))
        src = Path(audio_lab._track_paths(ap["id"], tr["id"])["flac"])
        name = f"{folder}/{db.new_id('song')}_backing.flac" if folder else f"{db.new_id('song')}_backing.flac"
        dst = config.ASSET_DIR / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(shutil.copy2, src, dst)
        b = db.create_asset(kind="upload", filename=name, prompt=t(f"Begleitung ohne Gesang: {label}",
                                                                   f"Backing track without vocals: {label}"),
                            model_id="", meta={"backing_of": song_id, "audio_project": ap["id"],
                                               "original_name": f"{Path(str(label)).stem} (backing).flac"})
        db.update_asset_meta(song_id, {"backing_asset_id": b.id})
        _runs.pop(song_id, None)
        log.info("Begleitung für %s: %s", song_id, b.id)
    except Exception as e:  # noqa: BLE001 - der Stand zeigt den Fehler, der Server läuft weiter
        log.exception("Trennung für %s gescheitert", song_id)
        _runs[song_id] = {"status": "error", "error": str(e)[:400]}
