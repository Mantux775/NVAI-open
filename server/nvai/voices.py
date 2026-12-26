"""„Meine Stimmen“ (seit 1.11.0; Nutzer 24.12.2026: „ich muss meine Stimme auch für andere Projekte übernehmen können als ein
asset, auch umbenennen und löschen, also mehrere aufgelistet im dropdown“).

Jede Stimme ist ein Asset im Ordner „Stimmen“ neben „Studio“, unabhängig von Projekten und Verlauf: Weder ein gelöschtes Projekt
noch „Verlauf leeren“ nimmt sie mit. Ein Projekt, das eine nimmt, bekommt eine Kopie in seinen Ordner (studio._voice_here) mit
meta.voice_id; so ist sein Paket vollständig, und eine gelöschte Stimme fehlt keiner Szene.

Angaben: meta.recorded {said, language} (vorgelesener Text, damit bleibt die Sprechweise erhalten), meta.original_name ist
der Name, den die Listen zeigen."""
from __future__ import annotations

import hashlib
import shutil
import threading
from pathlib import Path
from typing import Any

from . import config, db
from .i18n import t
from .schemas import Asset

FOLDER = "Stimmen"
NAME_MAX = 60
_SUFFIXES = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac", ".opus"}
_lock = threading.RLock()


class VoiceError(ValueError):
    """Name fehlt oder ist vergeben, keine Tondatei, Stimme gibt es nicht mehr; die API macht daraus 422."""


def is_voice(asset: Asset | None) -> bool:
    return asset is not None and asset.folder == FOLDER


def name_of(asset: Asset) -> str:
    raw = str((asset.meta or {}).get("original_name") or "")
    return Path(raw).stem if Path(raw).suffix.lower() in _SUFFIXES else raw or Path(asset.filename).stem


def rows() -> list[Asset]:
    """Alle, nach Namen; nur solche, deren Datei es noch gibt."""
    found = [a for a in db.list_assets(folder=FOLDER, limit=1000) if (config.ASSET_DIR / a.filename).exists()]
    return sorted(found, key=lambda a: (name_of(a).casefold(), a.created_at))


def view(asset: Asset) -> dict[str, Any]:
    rec = (asset.meta or {}).get("recorded") or {}
    return {"id": asset.id, "name": name_of(asset), "url": asset.url, "filename": asset.filename, "said": str(rec.get("said") or ""),
            "language": str(rec.get("language") or ""), "seconds": (asset.meta or {}).get("seconds"), "created_at": asset.created_at}


def _clean(name: Any) -> str:
    return " ".join(str(name or "").split())[:NAME_MAX].strip()


def _free(name: str, own: str | None = None) -> str:
    """Ein freier Name: „Meine Stimme“, „Meine Stimme 2“ …"""
    taken = {name_of(a).casefold() for a in rows() if a.id != own}
    if name.casefold() not in taken:
        return name
    return next(f"{name} {n}" for n in range(2, 10_000) if f"{name} {n}".casefold() not in taken)


def _file_name(name: str, suffix: str) -> str:
    return f"{name}{suffix.lower() or '.wav'}"


def folder() -> Path:
    path = config.ASSET_DIR / FOLDER
    path.mkdir(parents=True, exist_ok=True)
    return path


def adopt(asset: Asset, name: Any = None) -> Asset:
    """Ein eben in den Ordner geschriebenes Asset (POST /api/upload) bekommt einen freien Namen."""
    with _lock:
        free = _free(_clean(name) or name_of(asset), asset.id)
        return db.update_asset_meta(asset.id, {"original_name": _file_name(free, Path(asset.filename).suffix)}) or asset


def words(asset: Any) -> str:
    """Was in einer Aufnahme gesagt wird, soweit bekannt: der im Rekorder vorgelesene Text oder der Text einer gesprochenen
    Zeile. Leer, wenn es niemand angegeben hat."""
    meta = (asset.meta or {}) if asset is not None else {}
    return str((meta.get("recorded") or {}).get("said") or (meta.get("text") if meta.get("speech") else "") or "").strip()


def add(source_id: str, name: Any = None, said: Any = None, language: Any = None) -> Asset:
    """Aus einer Aufnahme, die es schon gibt (hochgeladen, aus einem Projekt oder ein gesprochener Satz), wird eine eigene
    Stimme: Die Datei wird kopiert, das Original gehört danach dazu (meta.voice_id)."""
    src = db.get_asset(str(source_id or ""))
    path = db.asset_file(src.filename) if src is not None else None
    if src is None or path is None or not path.exists():
        raise VoiceError(t("Diese Aufnahme gibt es nicht mehr.", "This recording no longer exists."))
    if is_voice(src):
        return src
    if path.suffix.lower() not in _SUFFIXES:
        raise VoiceError(t("Eine Stimme braucht eine Tondatei (WAV, MP3, FLAC, OGG, M4A), kein Video.",
                           "A voice needs a sound file (WAV, MP3, FLAC, OGG, M4A), not a video."))
    meta = src.meta or {}
    rec = meta.get("recorded") or {}
    spoken = str(said if said is not None else words(src)).strip()
    lang = str(language or rec.get("language") or meta.get("language") or "").strip()
    with _lock:
        wanted = _free(_clean(name) or (name_of(src) if meta.get("original_name") else "") or t("Meine Stimme", "My voice"))
        target = folder() / f"{db.new_id('voc')}{path.suffix.lower()}"
        shutil.copyfile(path, target)
        spoke = {"said": spoken[:2000], "language": "" if lang == "auto" else lang[:5]}
        made = db.create_asset(kind="upload", filename=f"{FOLDER}/{target.name}", meta={
            "original_name": _file_name(wanted, path.suffix), "recorded": spoke,
            **{k: meta[k] for k in ("seconds", "duration_s") if meta.get(k)}})
        # Eine hochgeladene Datei ist ab hier dieselbe Stimme wie der Eintrag; ein gesprochener Satz bleibt ein Take
        db.update_asset_meta(src.id, {"voice_id": made.id, **({"recorded": spoke} if src.kind == "upload" else {})})
    return made


def _voice(voice_id: str) -> Asset:
    asset = db.get_asset(voice_id)
    if not is_voice(asset):
        raise VoiceError(t("Diese Stimme gibt es nicht mehr.", "This voice no longer exists."))
    assert asset is not None
    return asset


def change(voice_id: str, name: Any = None, said: Any = None, language: Any = None) -> Asset:
    """Umbenennen, vorgelesenen Text oder Sprache berichtigen; die Kopien in den Projekten ziehen mit."""
    with _lock:
        asset = _voice(voice_id)
        changes: dict[str, Any] = {}
        if name is not None:
            wanted = _clean(name)
            if not wanted:
                raise VoiceError(t("Die Stimme braucht einen Namen.", "The voice needs a name."))
            if any(name_of(a).casefold() == wanted.casefold() for a in rows() if a.id != asset.id):
                raise VoiceError(t(f"Eine Stimme „{wanted}“ gibt es schon.", f'There already is a voice "{wanted}".'))
            changes["original_name"] = _file_name(wanted, Path(asset.filename).suffix)
        if said is not None or language is not None:
            rec = dict((asset.meta or {}).get("recorded") or {})
            if said is not None:
                rec["said"] = str(said).strip()[:2000]
            if language is not None:
                rec["language"] = "" if str(language) == "auto" else str(language).strip()[:5]
            changes["recorded"] = rec
        if not changes:
            return asset
        for a in db.voice_copies(asset.id):
            db.update_asset_meta(a.id, changes)
        return db.update_asset_meta(asset.id, changes) or asset


def remove(voice_id: str) -> int:
    """Löschen; Projekte behalten ihre Kopie. Gibt die freien Bytes zurück."""
    with _lock:
        asset = _voice(voice_id)
        if asset.id in db.needed_by_jobs():
            raise VoiceError(t("Ein wartender oder laufender Auftrag braucht diese Stimme noch. Erst den Auftrag abwarten oder "
                               "abbrechen.", "A waiting or running job still needs this voice. Wait for the job or cancel it first."))
        _, freed = db.delete_asset(asset.id)
        return freed


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def migrate() -> int:
    """Beim Start: Aufnahmen aus dem Rekorder von 1.10.1 lagen nur in ihrem Projekt oder im Verlauf und stehen danach unter
    „Meine Stimmen“. Was schon dazugehört (meta.voice_id), bleibt, wie es ist, auch wenn seine Stimme inzwischen gelöscht ist.
    Dieselbe Aufnahme in mehreren Projekten (etwa nach dem Duplizieren) wird eine Stimme."""
    fresh = [a for a in reversed(db.list_assets(recorded=True, limit=5000))
             if a.folder != FOLDER and not (a.meta or {}).get("voice_id")]
    if not fresh:
        return 0
    made = 0
    known: dict[str, str] = {}
    for v in rows():
        known.setdefault(_digest(config.ASSET_DIR / v.filename), v.id)
    for a in fresh:
        path = db.asset_file(a.filename)
        if path is None or not path.exists():
            continue
        try:
            digest = _digest(path)
            if digest in known:
                db.update_asset_meta(a.id, {"voice_id": known[digest]})
                continue
            known[digest] = add(a.id).id
            made += 1
        except (VoiceError, OSError):
            continue
    return made
