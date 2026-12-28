"""Clip fertig rechnen: Auftrag „video_finalize“.

Entwürfe (seit 1.10.0, drafts.py): „⇧ Final“ rechnet ab der ersten Stufe des Entwurfs weiter, LTX-2.5 und MiniMax H3.

Fertige MiniMax-Clips (seit 1.9.15): Ein Clip aus „Bestes Bild“ (quality=refine) behält das Latent seines ersten Durchgangs (meta.latent). Bewegung,
Lippen und Ton stehen darin fest. „Finalisieren“ rechnet daraus nur den zweiten Durchgang neu, mit den vollen Stufen von
NVIDIAs Refiner: Haut, Haare, Stoff und Hintergrund werden feiner als in der Vorgabe. Weil Mund und Lider dabei fast
stillstehen, kommen sie aus dem Clip selbst (lips_tool.py, nur CPU). Gemessen auf der RTX 5060 Ti für 5,2 s in
1920 × 1056: 3:48 min zweiter Durchgang und rund 30 s Lippen, statt den Clip ganz neu zu rechnen. Es rechnet der Weg, der für
MiniMax gerade gilt (tela oder seit 1.13.0 ComfyUI); beide lesen das Latent des anderen.

Der Clip bleibt; das Ergebnis ist ein eigenes Asset daneben (im Studio ein neuer Take). Startbild und Endbild müssen
noch da sein: Der zweite Durchgang braucht sie wie der erste.
"""
from __future__ import annotations

import asyncio
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from . import comfy, config, db, drafts, jobs, loras, minimax, registry, tela, vram_guard, workflows
from .drafts import latent_path
from .i18n import t
from .jobs import JobContext, _name, _prepare_tela, _stage_image, _store_assets, master_path, register
from .schemas import Job


def problem(asset: Any) -> str:
    """Warum sich dieser Clip hier nicht finalisieren lässt; leer, wenn es geht."""
    if asset is None or asset.kind != "video" or not (config.ASSET_DIR / asset.filename).exists():
        return t("Video nicht gefunden.", "Video not found.")
    if drafts.is_draft(asset):  # Entwurf (seit 1.10.0): LTX-2.5 und MiniMax H3, der fertige Clip rechnet ab seinem Latent
        return drafts.problem(asset)
    meta = asset.meta or {}
    if (meta.get("refine") or {}).get("way") == "full":
        return t("Der Clip ist schon finalisiert.", "The clip is already finalized.")
    if latent_path(asset) is None:
        return t("Finalisieren geht mit Entwürfen (ab 1.10.0) und mit Clips von MiniMax H3 aus „Bestes Bild“ (ab 1.9.15): Sie "
                 "behalten die erste Stufe, aus der hier weitergerechnet wird.",
                 "Finalizing works with drafts (1.10.0 or later) and with MiniMax H3 clips made with “Best picture” (1.9.15 or "
                 "later): they keep the first stage, from which this continues.")
    entry = registry.get_entry(asset.model_id or minimax.MODEL_ID)
    if entry is None or not registry.is_installed(entry) or not tela.refine_ok(entry):
        return t("Zum Finalisieren fehlen MiniMax H3 FL2VA oder seine Zusätze (Refiner und Latent-Upscaler): unter „Modelle“ "
                 "prüfen.",
                 "Finalizing needs MiniMax H3 FL2VA with its extras (refiner and latent upscaler): check under “Models”.")
    for key in ("image_asset_id", "end_image_asset_id"):
        src = db.get_asset(meta[key]) if meta.get(key) else None
        if meta.get(key) and (src is None or not (config.ASSET_DIR / src.filename).exists()):
            return t("Das Startbild oder Endbild des Clips ist gelöscht; ohne es lässt er sich nicht finalisieren.",
                     "The clip's start or end image has been deleted; it cannot be finalized without it.")
    return ""


async def submit(asset: Any, **extra: Any) -> Job:
    """Den passenden Auftrag abschicken: aus einem Entwurf den fertigen Clip (txt2video ab der zweiten Stufe), aus einem Clip
    von MiniMax H3 den feinsten zweiten Durchgang (video_finalize). extra: Ablage und Verweise (project_id, studio_…), für
    den feinsten Durchgang auch lips."""
    if drafts.is_draft(asset):
        extra.pop("lips", None)
        return await jobs.submit("txt2video", {**drafts.request(asset), **extra})
    return await jobs.submit("video_finalize", {**extra, "asset_id": asset.id, "prompt": asset.prompt or "",
                                                "model_id": asset.model_id})


async def _in_comfy(job: Job, ctx: JobContext, entry: dict[str, Any], render: dict[str, Any], latent: Path, clip: Path, lips: bool,
                    on_progress: Callable[[float, str], None]) -> tuple[list[Path], list[Path], dict[str, Any]]:
    """Der feinste zweite Durchgang in ComfyUI (seit 1.13.0): derselbe Graph wie „Bestes Bild“, ab dem behaltenen Latent und mit den
    vollen Stufen; danach wie bei tela Mund und Augen aus dem Clip."""
    room = await vram_guard.before(ctx, entry, _name(entry)) if vram_guard.applies(entry, "video") else {}
    await jobs._ensure_backend(ctx)
    feats = registry.features_for(entry)
    p = {**render, "quality": minimax.REFINE, "refine_way": "full", "stage_latent": str(latent),
         "int8_attention": bool(feats.get("int8_attention")), "master": await comfy.has_node(workflows.MASTER_NODE)}
    graph, seed = workflows.build(entry, p)
    files = jobs._resolve_loras(render, entry)
    if files:
        loras.apply(graph, files)
        minimax.refine_loras(graph, files)
    comfy.set_loaded_model(_name(entry))
    share, label = (0.88 if lips else 0.97), t("finalisiert", "finalizing")
    masters: list[Path] = []
    timeout = await asyncio.to_thread(jobs._workflow_timeout, job, "video")
    t0 = time.monotonic()
    paths = await comfy.run_workflow(graph, on_progress=lambda f, stage: on_progress(f * share, f"{label} · {stage}"),
                                     timeout=timeout, masters=masters)
    t1 = time.monotonic()
    if not paths:
        raise RuntimeError(t("ComfyUI lieferte keine Ausgabedatei zurück.", "ComfyUI returned no output file."))
    face: dict[str, Any] = {"faces": 0}
    merged_ok = False
    if lips:
        with tempfile.TemporaryDirectory(prefix="nvai-final-") as tmp:
            merged = Path(tmp) / "lips.mkv"
            face = await tela._lips(masters[0] if masters else paths[0], clip, merged,
                                    lambda f, stage: on_progress(share + (0.97 - share) * f, stage))
            merged_ok = merged.exists() and bool(face.get("faces"))
            if merged_ok:
                on_progress(0.97, t("speichert (Master und MP4)", "saving (master and MP4)"))
                stem = f"{uuid.uuid4().hex[:12]}_nvai_video_final"
                out, master = config.ASSET_DIR / f"{stem}.mp4", config.ASSET_DIR / f"{stem}_master.mkv"
                sound = await tela.save_video(merged, out, master)
                for old in (*paths, *masters):
                    old.unlink(missing_ok=True)
                paths, masters = [out], [master] if master.exists() else []
                face = {**face, "sound": sound}
    meta = {**room, **jobs._where_meta(), "engine": "comfyui", "seed": seed, "steps": minimax.refine_meta("full")["steps"], "cfg": 1.0,
            "width": int(render["width"]), "height": int(render["height"]), "frames": int(render["frames"]), "quality": "refine",
            "refine": {**minimax.refine_meta("full"), "pass2_s": round(t1 - t0, 1), "lips": merged_ok,
                       "lips_s": round(time.monotonic() - t1, 1),
                       **{k: face[k] for k in ("faces", "eyes_px", "lips_error") if face.get(k)}},
            **(face.get("sound") or {}), "engine_s": round(time.monotonic() - t0, 1)}
    return paths, masters, meta


@register("video_finalize")
async def _video_finalize(job: Job, ctx: JobContext) -> list[str]:
    p = job.params
    source = db.get_asset(p["asset_id"])
    why = problem(source)
    if why:
        raise RuntimeError(why)
    meta = dict(source.meta or {})
    entry = registry.get_entry(source.model_id or minimax.MODEL_ID)
    in_tela = tela.handles(entry, "video")
    room = await _prepare_tela(ctx, entry) if in_tela else {}
    render: dict[str, Any] = {
        # der Prompt, wie ihn der erste Durchgang bekam (MiniMax-Format, minimax_prompt.for_job)
        "prompt": meta.get("prompt_sent") or source.prompt or "", "seed": int(meta["seed"]),
        "frames": int(meta["frames"]), "width": int(meta["width"]), "height": int(meta["height"]),
        "loras": meta.get("loras") or [], "sparse_attention": meta.get("sparse_attention"),
    }
    if meta.get("image_asset_id"):
        render["start_image"] = _stage_image(meta["image_asset_id"], t("Startbild", "Start image"))
    if meta.get("end_image_asset_id"):
        render["end_image"] = _stage_image(meta["end_image_asset_id"], t("Endbild", "End image"))
    elif meta.get("loop") and render.get("start_image"):
        render["end_image"] = render["start_image"]
    ctx.progress(0.02, t("finalisiert (tela)", "finalizing (tela)") if in_tela else t("finalisiert", "finalizing"), phase="load")

    def on_progress(frac: float, stage: str) -> None:
        ctx.progress(0.02 + frac * 0.96, stage)

    clip = master_path(source) or config.ASSET_DIR / source.filename
    async with vram_guard.SwapMeter(vram_guard.applies(entry, "video")) as meter:
        if in_tela:
            paths, masters, done = await tela.finalize(entry, render, latent_path(source), clip, bool(p.get("lips", True)),
                                                       on_progress)
        else:
            paths, masters, done = await _in_comfy(job, ctx, entry, render, latent_path(source), clip,
                                                   bool(p.get("lips", True)), on_progress)
    ctx.progress(0.99, t("speichert", "saving"), phase="save")
    keep = ("fps", "duration_s", "image_asset_id", "end_image_asset_id", "loop", "lead_in_s", "sparse_attention", "loras",
            "prompt_sent", "minimax_format", "carry_frames", "chain_asset_id")
    done = {**{k: meta[k] for k in keep if meta.get(k) is not None}, **done, "source_asset_id": source.id,
            "finalized_from": source.id, "model_name": _name(entry)}
    job.params["prompt"] = source.prompt or ""
    ids = _store_assets(job, entry, paths, done["seed"], masters, {**done, **room, **meter.meta()})
    if not p.get("studio_project") and source.folder:
        for asset_id in ids:
            try:
                await asyncio.to_thread(db.move_asset, asset_id, source.folder)  # neben den Clip
            except (OSError, ValueError):
                pass  # bleibt im Verlauf
    return ids
