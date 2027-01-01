"""Zwischenstände langer Aufträge (seit 1.6.0): Fortsetzen nach Absturz, Stromausfall oder Stopp.

Lange Videos rechnen in Stufen (LTX-2.5: halbe Größe, dann volle; DFR drei Stufen; Wan 2.2 A14B: zwei Experten).
Nach jeder Stufe sichert der ComfyUI-Knoten NVAILatentCheckpoint (comfy_nodes/nvai_video.py) das Latent als
safetensors in <Daten>/job_resume/<Auftrag>/<Stufe>.safetensors. Wird derselbe Auftrag fortgesetzt
(POST /api/jobs/{id}/resume), baut workflows.py den Graphen wieder, nimmt aber für jede gesicherte Stufe den Lader
NVAILoadLatentCheckpoint statt des Samplers: ComfyUI rechnet nur, was danach kommt. Seeds und Sigmas sind dieselben,
das Ergebnis also dasselbe wie ohne Unterbrechung.

Jede Datei trägt im Kopf eine Kennung (Modell, Stufe, Seed, Sigmas, Prompt, Größe …). Passt sie nicht mehr (etwa
nach einem Update mit anderen Sigmas), wird die Stufe neu gerechnet statt ein fremdes Latent zu nehmen. Gelesen wird
hier nur der JSON-Kopf, ohne torch und ohne pickle.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import struct
import time
from pathlib import Path
from typing import Any

from . import config

SUFFIX = ".safetensors"
NOTE = ".json"  # Beizettel mit Kennung und Anzeige, wenn das Latent von einem anderen Programm kommt (keep_file)
# Wie lange Zwischenstände abgebrochener Aufträge liegen bleiben (Tage); fertige räumt jobs.py sofort weg
KEEP_DAYS = 14
# Stufen je Weg in Laufreihenfolge, für die Anzeige „fortsetzen nach Stufe 1 von 2“
STAGES: dict[str, tuple[str, ...]] = {
    "standard": ("s1", "s2"),
    "keyframes": ("k1",),
    "dfr": ("d1", "d2"),
    "dfr48": ("d1", "d2", "d3"),
    "wan_a14b": ("w1", "w2"),
}
# Nicht in der Kennung: was das Ergebnis einer Stufe nicht ändert (Ausgabe, Ablage, Studio-Verweise) und die Namen der
# für ComfyUI abgelegten Kopien (comfy.stage_input vergibt je Lauf neue; die Asset-IDs dahinter zählen mit)
# „seed“ geben die Builder aufgelöst als eigene Angabe mit (beim ersten Lauf steht hier oft None, beim Fortsetzen
# der Seed dieses Laufs)
_VOLATILE = {"seed", "resume_dir", "run_seed", "master", "crf", "studio_project", "project_id", "studio_scene", "folder",
             "wait", "upscale", "upscale_keep", "chain_keep", "interrupted", "stage_latent", "keep_stage", "run_engine",
             "start_image", "end_image", "carry_video", "guide_video", "audio_input", "audio_guide", "mask_image",
             "controlnet_image", "reference_images", "outpaint_original", "expanded", "caption"}


def root() -> Path:
    return config.DATA_DIR / "job_resume"


def job_dir(job_id: str) -> Path:
    return root() / job_id


def tag(entry_id: str, p: dict[str, Any], stage: str, **extra: Any) -> str:
    """Kennung einer Stufe: Modell, Stufe und alles, was ihr Ergebnis bestimmt (Parameter des Auftrags samt Seed, die
    Sigmas und was der Builder sonst mitgibt). Gleiche Kennung = dasselbe Latent."""
    params = {k: v for k, v in sorted(p.items()) if k not in _VOLATILE}
    raw = json.dumps({"model": entry_id, "stage": stage, "params": params, **extra}, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _header(path: Path) -> dict[str, Any] | None:
    """Metadaten aus dem Kopf einer safetensors-Datei (8 Byte Länge, dann JSON). None, wenn sie fehlt oder kaputt
    ist (etwa halb geschrieben, als der Rechner abstürzte)."""
    try:
        with path.open("rb") as f:
            raw = f.read(8)
            if len(raw) != 8:
                return None
            (size,) = struct.unpack("<Q", raw)
            if size <= 0 or size > 16 * 1024 * 1024:
                return None
            head = json.loads(f.read(size).decode("utf-8"))
        meta = head.get("__metadata__") or {}
        info = json.loads(meta.get("nvai") or "{}")
        # Die Datei muss so lang sein, wie der Kopf sagt (sonst brach das Schreiben ab)
        end = max((v["data_offsets"][1] for k, v in head.items() if k != "__metadata__"), default=0)
        if path.stat().st_size < 8 + size + end:
            return None
        return info if isinstance(info, dict) else None
    except (OSError, ValueError, KeyError, TypeError, struct.error):
        return None


def _info(path: Path) -> dict[str, Any] | None:
    """Kennung und Anzeige einer Stufe: aus dem Kopf der Datei, bei Latents von tela aus dem Beizettel daneben."""
    info = _header(path)
    if info == {}:
        try:
            note = json.loads(path.with_suffix(NOTE).read_text(encoding="utf-8"))
            return note if isinstance(note, dict) else info
        except (OSError, ValueError):
            return info
    return info


def keep_file(base: str | Path, stage: str, src: Path, stage_tag: str, label: str) -> bool:
    """Das Latent eines anderen Programms (tela, seit 1.12.4) als Stufe sichern. Seinen Dateikopf lässt NVAI, wie er ist;
    Kennung und Anzeige stehen daneben in <Stufe>.json. Ohne Platz auf dem Laufwerk rechnet der Auftrag einfach weiter."""
    target = Path(base) / f"{stage}{SUFFIX}"
    tmp = target.with_suffix(".tmp")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.unlink(missing_ok=True)  # erst weg, dann der neue Beizettel: nie ein altes Latent mit neuer Kennung
        shutil.copyfile(src, tmp)
        target.with_suffix(NOTE).write_text(json.dumps({"tag": stage_tag, "label": label}), encoding="utf-8")
        os.replace(tmp, target)
        return True
    except OSError:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        return False


# Fertige Latents auf dem Weg zum Decoder der zweiten Karte (seit 1.16.0, workflows.split_decode): keine Stufe zum Fortsetzen
HANDOVER = ".handover"


def stage_path(p: dict[str, Any], stage: str) -> str | None:
    """Wohin der Knoten diese Stufe sichert; None, wenn der Auftrag keine Zwischenstände führt."""
    base = p.get("resume_dir")
    return str(Path(base) / f"{stage}{SUFFIX}") if base else None


def saved(p: dict[str, Any], stage: str, stage_tag: str) -> str | None:
    """Pfad eines gültigen Zwischenstands dieser Stufe mit genau dieser Kennung, sonst None."""
    path = stage_path(p, stage)
    if not path:
        return None
    info = _info(Path(path))
    return path if info is not None and info.get("tag") == stage_tag else None


def _is_plain_dir(path: Path) -> bool:
    """Ein echter Ordner, keine Verknüpfung (Junction oder Symlink): durch die wird nie gelöscht."""
    try:
        return path.is_dir() and not path.is_symlink() and not (hasattr(os.path, "isjunction") and os.path.isjunction(path))
    except OSError:
        return False


def info(job_id: str) -> dict[str, Any] | None:
    """Gesicherte Stufen eines Auftrags: {"stages": [...], "last": "s1", "at": Zeit, "bytes": n} oder None."""
    d = job_dir(job_id)
    if not _is_plain_dir(d):
        return None
    found = []
    for f in d.glob(f"*{SUFFIX}"):
        meta = _info(f)
        if meta is None:
            continue
        try:
            st = f.stat()
        except OSError:
            continue
        found.append((st.st_mtime, f.stem, st.st_size, meta))
    if not found:
        return None
    found.sort()
    return {"stages": [x[1] for x in found], "last": found[-1][1], "at": found[-1][0],
            "bytes": sum(x[2] for x in found), "label": found[-1][3].get("label") or ""}


def discard(job_id: str) -> int:
    """Zwischenstände eines Auftrags löschen (nur die Dateien im eigenen Ordner, nicht rekursiv). Gibt Bytes zurück."""
    d = job_dir(job_id)
    if not _is_plain_dir(d):
        return 0
    freed = 0
    for f in list(d.iterdir()):
        if f.is_file() and not f.is_symlink() and f.suffix in (SUFFIX, NOTE, HANDOVER, ".tmp"):
            try:
                freed += f.stat().st_size
                f.unlink()
            except OSError:
                pass
    try:
        d.rmdir()
    except OSError:
        pass
    return freed


def prune(keep: Any = None, days: float = KEEP_DAYS) -> int:
    """Beim Start: Zwischenstände von Aufträgen, die es nicht mehr gibt oder die fertig sind, und alles, was älter als
    `days` ist. `keep(job_id) -> bool` (oder eine Menge von IDs) nennt die abgebrochenen, die noch fortgesetzt werden
    können. Gibt Bytes zurück."""
    if keep is not None and not callable(keep):
        ids = set(keep)
        keep = ids.__contains__
    base = root()
    if not _is_plain_dir(base):
        return 0
    cutoff = time.time() - days * 86400
    freed = 0
    for d in list(base.iterdir()):
        if not _is_plain_dir(d):
            continue
        try:
            newest = max((f.stat().st_mtime for f in d.iterdir()), default=d.stat().st_mtime)
        except OSError:
            continue
        if (keep is not None and not keep(d.name)) or newest < cutoff:
            freed += discard(d.name)
    return freed
