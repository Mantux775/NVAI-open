"""Startbild aus Greenscreen (seit 1.9.3; ein Tester filmt Schauspieler vor Grün, hat eine Radeon mit 16 GB und will sie in
erzeugte Szenen setzen, mit dem Originalton).

Auftrag „greenscreen“: eine Greenscreen-Aufnahme (Bild oder ein Bild aus einem Video) freistellen, auf einen Hintergrund
setzen (erzeugtes Bild, eigenes Bild oder Video, Farbe) und das Licht angleichen. Ausgabe: das Startbild (PNG), etwa
für LTX-2.5 mit dem Originalton als audio_asset_id; oder das ganze Video freigestellt, mit Ton. Nur CPU, keine Modelle:
läuft in der Warteschlange „render“ neben GPU-Aufträgen und auf jeder Karte. Am Gesicht rechnet keine KI. Das
Werkzeug greenscreen_tools.py läuft im ComfyUI-venv (OpenCV, numpy, PyAV).

Vorschau: dieselbe Rechnung verkleinert (rund 1 s), ohne Asset, für die Regler in der Oberfläche.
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

from . import cleanup, comfy, config, db
from .face_fix import _ensure_opencv, _is_video, _path_of, face_python
from .i18n import t
from .jobs import JobContext, master_path, register
from .schemas import Job

TOOLS = Path(__file__).with_name("greenscreen_tools.py")
KEY_DEFAULTS = {"color": "auto", "tolerance": 0.5, "softness": 0.5, "spill": 0.6, "choke": 0.2, "clean": True,
                "crop": [0, 0, 0, 0]}


class GreenscreenError(Exception):
    pass


def _asset_path(asset_id: str, what: str) -> tuple[Any, Path]:
    a = db.get_asset(asset_id or "")
    if a is None or not _path_of(a).exists():
        raise GreenscreenError(t(f"{what} nicht gefunden.", f"{what} not found."))
    return a, master_path(a) or _path_of(a)


def settings_for(req: dict[str, Any]) -> tuple[dict[str, Any], Any, Any]:
    """Einstellungen fürs Werkzeug aus der Anfrage; dazu Aufnahme und Hintergrund (Assets)."""
    src, src_path = _asset_path(str(req.get("source_asset_id") or ""), t("Die Aufnahme", "The recording"))
    if comfy.kind_for(_path_of(src)) not in ("image", "video"):
        raise GreenscreenError(t("Die Aufnahme muss ein Bild oder Video sein.", "The recording has to be an image or a video."))
    bg = None
    bg_path = None
    if req.get("background_asset_id"):
        bg, bg_path = _asset_path(str(req["background_asset_id"]), t("Der Hintergrund", "The background"))
        if comfy.kind_for(_path_of(bg)) not in ("image", "video"):
            raise GreenscreenError(t("Der Hintergrund muss ein Bild oder Video sein.",
                                     "The background has to be an image or a video."))
    key = {**KEY_DEFAULTS, **{k: v for k, v in (req.get("key") or {}).items() if k in KEY_DEFAULTS}}
    place = {"scale": float((req.get("place") or {}).get("scale", 1.0)), "x": float((req.get("place") or {}).get("x", 0.0)),
             "y": float((req.get("place") or {}).get("y", 0.0))}
    width, height = int(req.get("width") or 0), int(req.get("height") or 0)
    if width and height and not (64 <= width <= 4096 and 64 <= height <= 4096):
        raise GreenscreenError(t("Bildgröße zwischen 64 und 4096 Pixeln.", "Picture size between 64 and 4096 pixels."))
    s = {"source": str(src_path), "time_s": float(req.get("time_s") or 0.0),
         "background": str(bg_path) if bg_path else None, "color": str(req.get("color") or "#202226"),
         "width": width, "height": height, "key": key, "place": place,
         "light": max(0.0, min(1.0, float(req.get("light", 0.5))))}
    return s, src, bg


async def _run_tool(cmd: str, settings: dict[str, Any], ctx: JobContext | None = None,
                    label: str = "") -> dict[str, Any]:
    tmp = Path(tempfile.mkdtemp(prefix="nvai_gs_", dir=config.DATA_DIR))
    try:
        path = tmp / "settings.json"
        path.write_text(json.dumps(settings), encoding="utf-8")
        proc = await asyncio.create_subprocess_exec(
            str(face_python()), "-I", str(TOOLS), cmd, str(path), stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        err_task = asyncio.create_task(proc.stderr.read()) if proc.stderr else None
        result: dict[str, Any] = {}
        error = ""
        try:
            assert proc.stdout is not None
            async for raw in proc.stdout:
                line = raw.decode(errors="replace").strip()
                if not line.startswith("{"):
                    continue
                msg = json.loads(line)
                if "progress" in msg and ctx is not None:
                    ctx.progress(0.03 + 0.95 * float(msg["progress"]), label)
                if "result" in msg:
                    result = msg["result"]
                if "error" in msg:
                    error = str(msg["error"])
                if ctx is not None and ctx.should_stop():
                    proc.kill()
                    raise asyncio.CancelledError
            err = (await err_task).decode(errors="replace") if err_task else ""
            code = await proc.wait()
        finally:
            if proc.returncode is None:
                await cleanup.stop(proc)
        if code != 0 or not result:
            if "no screen" in error:
                raise GreenscreenError(t("Kein Greenscreen erkannt: Am Bildrand ist keine kräftig gefärbte Fläche. Die "
                                         "Schirmfarbe unter „Freistellen“ selbst wählen.",
                                         "No green screen found: the edge of the picture has no strongly coloured area. "
                                         "Choose the screen colour under “Keying” yourself."))
            raise GreenscreenError(t(f"Greenscreen fehlgeschlagen: {(error or err)[-400:]}",
                                     f"Green screen failed: {(error or err)[-400:]}"))
        return result
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


async def preview(req: dict[str, Any]) -> bytes:
    """Vorschau als JPEG (größte Seite höchstens 960 Pixel), ohne Asset."""
    settings, _, _ = settings_for(req)
    tmp = Path(tempfile.mkdtemp(prefix="nvai_gsp_", dir=config.DATA_DIR))
    try:
        out = tmp / "preview.jpg"
        settings.update({"out": str(out), "view": "matte" if req.get("view") == "matte" else "composite",
                         "max_side": int(req.get("max_side") or 960)})
        await _run_tool("preview", settings)
        return out.read_bytes()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@register("greenscreen")
async def _greenscreen(job: Job, ctx: JobContext) -> list[str]:
    p = job.params
    try:
        settings, src, bg = settings_for(p)
    except GreenscreenError as e:
        raise RuntimeError(str(e)) from e
    video = p.get("output") == "video"
    if video and not _is_video(src):
        raise RuntimeError(t("Ein ganzes Video freistellen geht nur mit einer Video-Aufnahme.",
                             "Keying a whole video needs a video recording."))
    await _ensure_opencv(ctx)
    stem = uuid.uuid4().hex[:12]
    out = cleanup.expect(config.ASSET_DIR / (f"{stem}_nvai_greenscreen.mp4" if video else f"{stem}_nvai_greenscreen.png"))
    settings.update({"out": str(out), "output": "video" if video else "image"})
    label = t("Greenscreen · freistellen und einsetzen", "Green screen · keying and compositing")
    ctx.progress(0.03, label)
    try:
        info = await _run_tool("run", settings, ctx, label)
    except GreenscreenError as e:
        raise RuntimeError(str(e)) from e
    meta: dict[str, Any] = {
        "width": info["width"], "height": info["height"],
        "greenscreen": {"source_asset_id": src.id, "time_s": settings["time_s"],
                        "background_asset_id": bg.id if bg is not None else None,
                        "color": None if bg is not None else settings["color"], "key": settings["key"],
                        "place": settings["place"], "light": settings["light"], "screen": info.get("screen")}}
    if video:
        meta.update({"fps": info["fps"], "frames": info["frames"], "duration_s": info["duration_s"],
                     "source_asset_id": src.id})
    prompt = (bg.prompt if bg is not None and bg.prompt else "") or src.prompt or ""
    asset = db.create_asset(kind="video" if video else "image", filename=out.name, job_id=job.id, prompt=prompt,
                            model_id="", meta=meta)
    return [asset.id]
