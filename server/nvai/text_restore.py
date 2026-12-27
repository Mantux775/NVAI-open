"""Produktdruck wiederherstellen (seit 2.12.2026, Nutzer: „baue das feature auch in studio und generierung ein“).

Auftrag „text_restore“: Videomodelle (MiniMax H3 beim Produktersatz, LTX, Wan) behalten Form und Farbe eines Produkts,
lassen aber seinen kleinen Druck zerlaufen (der Video-VAE fasst 16 × 16 Pixel zu einer Zelle zusammen). Es werden
keine Buchstaben erfunden: ptr_core (Kopie aus dem Nebenprojekt „Product Text Restore“) verfolgt die bedruckte Fläche
durch den Clip und legt den Druck aus einer scharfen Vorlage auf die eigene Fläche des Clips, so weich wie der Clip
ringsum, Hände davor bleiben davor. Nur CPU, keine Modelle: läuft in der Warteschlange „render“ neben GPU-Aufträgen (bis
zu acht Rechenkerne, mit niedriger Priorität), ptr_tools.py im ComfyUI-venv (OpenCV, numpy, PyAV). Ergebnis: neues Video
neben dem alten, dazu eine kleine Vorschau der Verfolgung (meta.print_track). Bilder als 8 Bit im Speicher, gesucht in
~1080p, eingesetzt in voller Größe (bis 4K).
"""
from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any

from . import cleanup, clip_info, comfy, config, db
from .face_fix import _ensure_opencv, _is_video, _next_to_source, _path_of, face_python
from .i18n import t
from .jobs import JobContext, master_path, register
from .schemas import Job

TOOLS = Path(__file__).with_name("ptr_tools.py")
MAX_PIXELS = 8_900_000           # wie ptr_tools: bis 4096 × 2160 (Bilder als 8 Bit, verfolgt in ~1080p)


async def _run_tool(settings: Path, ctx: JobContext) -> dict[str, Any]:
    """ptr_tools.py im ComfyUI-venv; JSON-Zeilen mit progress/log, am Ende result oder error."""
    proc = await asyncio.create_subprocess_exec(
        str(face_python()), "-I", str(TOOLS), "run", str(settings), stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
        | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
    err_task = asyncio.create_task(proc.stderr.read()) if proc.stderr else None
    result: dict[str, Any] = {}
    error = ""
    stage = t("Produktdruck wiederherstellen", "Restoring the product print")
    step = t("sucht den Druck", "finding the print")
    try:
        assert proc.stdout is not None
        async with cleanup.stoppable(proc, ctx.should_stop):
            async for raw in proc.stdout:
                line = raw.decode(errors="replace").strip()
                if not line.startswith("{"):
                    continue
                msg = json.loads(line)
                if "progress" in msg:
                    f = float(msg["progress"])
                    step = (t("sucht und verfolgt den Druck", "finding and following the print") if f < 0.8 else
                            t("legt den Druck auf", "laying the print on") if f < 0.92 else
                            t("schreibt das Video", "writing the video"))
                    ctx.progress(0.03 + 0.95 * f, f"{stage} · {step}")
                if "result" in msg:
                    result = msg["result"]
                if "error" in msg:
                    error = str(msg["error"])
        err = (await err_task).decode(errors="replace") if err_task else ""
        code = await proc.wait()
    finally:
        if proc.returncode is None:
            await cleanup.stop(proc)
    if code != 0 or not result:
        if "not found" in error or "was not found" in error:
            raise RuntimeError(t("Der Druck der Vorlage wurde im Video nicht gefunden. Die Vorlage muss dieselbe "
                                 "Produktseite zeigen, scharf und von vorn; bei einem Foto das Etikett als Rechteck "
                                 "markieren. Ist das Produkt klein im Bild, unter „Suchbereiche“ ein grobes Rechteck "
                                 "darum ziehen.",
                                 "The reference print was not found in the video. The reference has to show the same "
                                 "product side, sharp and straight on; for a photo, mark the label with a rectangle. If "
                                 "the product is small in the picture, drag a rough rectangle around it under \"Search "
                                 "boxes\"."))
        if error.startswith("too large"):
            raise RuntimeError(t("Das Video ist größer als 4K (4096 × 2160).",
                                 "The video is larger than 4K (4096 × 2160)."))
        raise RuntimeError(t(f"Produktdruck wiederherstellen fehlgeschlagen: {(error or err)[-500:]}",
                             f"Restoring the product print failed: {(error or err)[-500:]}"))
    return result


# replace: label = die ganze Druckfläche (Vorgabe, seit 1.1.0 des Nebenprojekts), print only = nur der Druck mit
# Flicken drumherum (ältere Art), whole area = die ganze markierte Fläche
REPLACE_MODES = ("label", "print only", "whole area")


@register("text_restore")
async def _text_restore(job: Job, ctx: JobContext) -> list[str]:
    p = job.params
    src = db.get_asset(p.get("asset_id", ""))
    ref = db.get_asset(p.get("reference_asset_id", ""))
    mask = db.get_asset(p["mask_asset_id"]) if p.get("mask_asset_id") else None
    # schon ein wiederhergestellter Druck: noch einmal vom Original aus (sonst läge der Druck doppelt)
    first = db.get_asset(((src.meta or {}) if src is not None else {}).get("source_asset_id") or "")         if src is not None and (src.meta or {}).get("text_restore") else None
    if first is not None and _path_of(first).exists():
        src = first
    if src is None or not _path_of(src).exists() or not _is_video(src):
        raise RuntimeError(t("Video nicht gefunden.", "Video not found."))
    if ref is None or not _path_of(ref).exists() or comfy.kind_for(_path_of(ref)) != "image":
        raise RuntimeError(t("Vorlage fehlt: ein scharfes Bild derselben Produktseite wählen (Packshot oder Foto).",
                             "The reference is missing: choose a sharp picture of the same product side (a packshot "
                             "or a photo)."))
    if mask is not None and (not _path_of(mask).exists() or comfy.kind_for(_path_of(mask)) != "image"):
        mask = None
    await _ensure_opencv(ctx)
    tmp = Path(tempfile.mkdtemp(prefix="nvai_print_", dir=config.DATA_DIR))
    try:
        stem = uuid.uuid4().hex[:12]
        out = cleanup.expect(config.ASSET_DIR / f"{stem}_nvai_print.mp4")
        preview = cleanup.expect(config.ASSET_DIR / f"{stem}_nvai_print_track.mp4")
        # die verlustfreie Kopie, wenn es eine gibt (weniger Kompressionsspuren, die wie Druck aussehen könnten)
        source = master_path(src) or _path_of(src)
        settings = tmp / "settings.json"
        boxes = {str(int(k)): [float(v) for v in b] for k, b in (p.get("search_boxes") or {}).items()
                 if isinstance(b, (list, tuple)) and len(b) == 4}
        replace = p.get("replace") if p.get("replace") in REPLACE_MODES else "label"
        soften = float(p.get("soften", 1.0))
        settings.write_text(json.dumps({
            "video": str(source), "reference": str(_path_of(ref)), "mask": str(_path_of(mask)) if mask else None,
            "out": str(out), "preview": str(preview), "soften": soften, "search_boxes": boxes, "area": replace,
            "smooth": float(p.get("smooth", 1.0)), "min_fit": float(p.get("min_fit", 0.35))}), encoding="utf-8")
        ctx.progress(0.03, t("Produktdruck wiederherstellen · liest das Video",
                             "Restoring the product print · reading the video"))
        info = await _run_tool(settings, ctx)
        meta = {"source_asset_id": src.id, "reference_asset_id": ref.id,
                "mask_asset_id": mask.id if mask else None,
                "width": info["width"], "height": info["height"], "fps": info["fps"], "frames": info["frames"],
                "duration_s": round(info["frames"] / max(1.0, info["fps"]), 3), **clip_info.keep_timing(src.meta, info["frames"]),
                # db.FILE_KEYS: wandert beim Verschieben mit und wird mit dem Asset gelöscht
                "print_track": preview.name if preview.exists() else None,
                "text_restore": {"shots": info["shots"], "found": info["found"], "restored": info["restored"],
                                 "seconds": {"track": info["track_s"], "apply": info["apply_s"]},
                                 # je Einstellung {a, b, found, fit, kept, box}; die Oberfläche zeigt, wo ein
                                 # Suchbereich fehlt (seit 3.12.2026) und wie gut der Druck passt (fit, seit 24.12.2026)
                                 "shot_list": info.get("shot_list", []), "search_boxes": boxes,
                                 "replace": replace, "soften": soften,
                                 "log": info.get("log", [])}}
        asset = db.create_asset(kind="video", filename=out.name, job_id=job.id, prompt=src.prompt or "",
                                model_id=src.model_id or "", meta=meta)
        _next_to_source(asset.id, src, p)
        return [asset.id]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
