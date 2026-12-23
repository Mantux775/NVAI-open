"""MiniMax-Clip finalisieren (seit 1.9.15): Auftrag „video_finalize“.

Ein Clip aus „Bestes Bild“ (quality=refine, tela.py) behält das Latent seines ersten Durchgangs (meta.latent). Bewegung,
Lippen und Ton stehen darin fest. „Finalisieren“ rechnet daraus nur den zweiten Durchgang neu, mit den vollen Stufen von
NVIDIAs Refiner: Haut, Haare, Stoff und Hintergrund werden feiner als in der Vorgabe. Weil Mund und Lider dabei fast
stillstehen, kommen sie aus dem Clip selbst (lips_tool.py, nur CPU). Gemessen auf der RTX 5060 Ti für 5,2 s in
1920 × 1056: 3:48 min zweiter Durchgang und rund 30 s Lippen, statt den Clip ganz neu zu rechnen.

Der Clip bleibt; das Ergebnis ist ein eigenes Asset daneben (im Studio ein neuer Take). Startbild und Endbild müssen
noch da sein: Der zweite Durchgang braucht sie wie der erste.
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from . import config, db, minimax, registry, tela, vram_guard
from .i18n import t
from .jobs import JobContext, _name, _prepare_tela, _stage_image, _store_assets, master_path, register
from .schemas import Job


def latent_path(asset: Any) -> Path | None:
    """Das behaltene Latent eines Clips (meta.latent), wenn es noch da ist."""
    name = (asset.meta or {}).get("latent") if asset is not None else None
    path = config.ASSET_DIR / name if name else None
    return path if path is not None and path.exists() else None


def problem(asset: Any) -> str:
    """Warum sich dieser Clip hier nicht finalisieren lässt; leer, wenn es geht."""
    if asset is None or asset.kind != "video" or not (config.ASSET_DIR / asset.filename).exists():
        return t("Video nicht gefunden.", "Video not found.")
    meta = asset.meta or {}
    if (meta.get("refine") or {}).get("way") == "full":
        return t("Der Clip ist schon finalisiert.", "The clip is already finalized.")
    if latent_path(asset) is None:
        return t("Finalisieren geht nur mit Clips von MiniMax H3 aus „Bestes Bild“ (ab 1.9.15): Sie behalten den ersten "
                 "Durchgang, aus dem hier weitergerechnet wird.",
                 "Finalizing only works with MiniMax H3 clips made with “Best picture” (1.9.15 or later): they keep the "
                 "first pass, from which this continues.")
    entry = registry.get_entry(asset.model_id or minimax.MODEL_ID)
    if entry is None or not registry.is_installed(entry) or not tela.refine_ok(entry):
        return t("Zum Finalisieren fehlen MiniMax H3 FL2VA oder seine Zusätze (Refiner und Latent-Upscaler), oder es "
                 "rechnet hier nicht mit tela: unter „Modelle“ prüfen.",
                 "Finalizing needs MiniMax H3 FL2VA with its extras (refiner and latent upscaler), computed with tela: "
                 "check under “Models”.")
    for key in ("image_asset_id", "end_image_asset_id"):
        src = db.get_asset(meta[key]) if meta.get(key) else None
        if meta.get(key) and (src is None or not (config.ASSET_DIR / src.filename).exists()):
            return t("Das Startbild oder Endbild des Clips ist gelöscht; ohne es lässt er sich nicht finalisieren.",
                     "The clip's start or end image has been deleted; it cannot be finalized without it.")
    return ""


@register("video_finalize")
async def _video_finalize(job: Job, ctx: JobContext) -> list[str]:
    p = job.params
    source = db.get_asset(p["asset_id"])
    why = problem(source)
    if why:
        raise RuntimeError(why)
    meta = dict(source.meta or {})
    entry = registry.get_entry(source.model_id or minimax.MODEL_ID)
    await _prepare_tela(ctx)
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
    ctx.progress(0.02, t("finalisiert (tela)", "finalizing (tela)"), phase="load")

    def on_progress(frac: float, stage: str) -> None:
        ctx.progress(0.02 + frac * 0.96, stage)

    async with vram_guard.SwapMeter(vram_guard.applies(entry, "video")) as meter:
        paths, masters, done = await tela.finalize(entry, render, latent_path(source),
                                                   master_path(source) or config.ASSET_DIR / source.filename,
                                                   bool(p.get("lips", True)), on_progress)
    ctx.progress(0.99, t("speichert", "saving"), phase="save")
    keep = ("fps", "duration_s", "image_asset_id", "end_image_asset_id", "loop", "lead_in_s", "sparse_attention", "loras",
            "prompt_sent", "minimax_format", "carry_frames", "chain_asset_id")
    done = {**{k: meta[k] for k in keep if meta.get(k) is not None}, **done, "source_asset_id": source.id,
            "finalized_from": source.id, "model_name": _name(entry)}
    job.params["prompt"] = source.prompt or ""
    ids = _store_assets(job, entry, paths, done["seed"], masters, {**done, **meter.meta()})
    if not p.get("studio_project") and source.folder:
        for asset_id in ids:
            try:
                await asyncio.to_thread(db.move_asset, asset_id, source.folder)  # neben den Clip
            except (OSError, ValueError):
                pass  # bleibt im Verlauf
    return ids
