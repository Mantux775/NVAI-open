"""Im Video tauschen (seit 1.8.7; Nutzer 6.12.2026: „baue ein feature ein zum beispiel klamoten oder objekte auf einem
video zu tauschen, oder die pose. es soll in studio und generieren vorhanden sein.“).

Auftrag „video_edit“, drei Wege, alle mit LTX-2.5 und FLUX 3:
- restyle (Kleidung, Objekte, Aussehen): FLUX 3 ändert das erste Bild nach der Anweisung („the man wears a yellow
  raincoat“), LTX-2.5 rechnet den Clip daraus neu und folgt dabei Bild für Bild den Posen des Originals (SDPose,
  Union-Control-IC-LoRA). Der Originalton bleibt eingefroren, die Lippen folgen ihm. Gemessen am Hafenclip (1280 × 704,
  3 s): gleiche Kopfdrehung, gleicher Schritt, gleicher Schwenk; der Hintergrund wird neu gerechnet, nicht kopiert.
- pose_edit (Haltung ändern): FLUX 3 ändert die Haltung im ersten Bild („he raises his right hand“), LTX-2.5 rechnet den
  Clip daraus neu (Standardweg mit Startbild, Ton eingefroren); die Bewegung entsteht neu.
- motion (Bewegung übernehmen): Die Person aus image_asset_id (Foto oder Video) macht die Bewegung aus dem Video
  asset_id nach. FLUX 3 stellt sie zuerst in die Haltung und den Bildausschnitt des ersten Bilds der Vorlage
  (abschaltbar), dann führen deren Posen.
Ergebnis in Größe, Länge und Bildrate des Originals, mit dessen Ton; das umgebaute erste Bild bleibt als eigenes Asset.
Union-Control liest die Führung in halber Auflösung, deshalb rechnet LTX auf Vielfachen von 128 und das Ergebnis wird
danach auf das Originalformat gebracht.
"""
from __future__ import annotations

import math
import random
import shutil
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from . import cleanup, comfy, config, db, nodepacks, registry, workflows
from .face_fix import PASS_TOOLS, _ensure_opencv, _is_video, _ltx_entry, _next_to_source, _path_of, _run
from .i18n import t
from .jobs import (JobContext, _badge_meta, _ensure_backend, _name, _pad_staged_audio, _restore_model, master_path,
                   register)
from .schemas import Job

MODES = ("restyle", "pose_edit", "motion")
# Pixel mal Bilder je Lauf: 1920 × 1152 × 121 (5 s in Full HD); mehr läuft auf 16 GB über den Grafikspeicher
MAX_PF = 1920 * 1152 * 121
MAX_FLUX_MP = 2.0

FLUX_RESTYLE = ("Edit the first image: {instruction} Keep everything else exactly unchanged: the faces, the hair, the "
                "poses and positions of all people, the background, the light, the colors and the camera framing.")
FLUX_POSE = ("Edit the first image: {instruction} Keep the same person with exactly the same face, hair and clothing, "
             "the same background, the same light and the same camera framing.")
FLUX_MOTION = ("The person from the first image, with exactly the same face, hair and clothing, in exactly the pose, "
               "position, size and camera framing of the person in the second image. The place, background, light "
               "and colors of the first image.")
MOTION_PROMPT = "A person moves naturally in the scene. The camera follows the movement as in the original."


def _sentence(text: str) -> str:
    text = " ".join(str(text or "").split())
    return text if not text or text[-1] in ".!?" else text + "."


def _snap(width: int, height: int, multiple: int) -> tuple[int, int]:
    """Erzeugungsgröße auf dem Raster `multiple`, Seitenverhältnis möglichst wie das Original, Fläche mindestens wie das
    Original (höchstens Full HD mit Rand)."""
    aspect = width / height
    area = min(width * height, 1920 * 1152)
    best: tuple[float, int, int] | None = None
    for hh in range(multiple, 2304 + 1, multiple):
        ww = max(multiple, round(hh * aspect / multiple) * multiple)
        if ww * hh < area * 0.97 or ww * hh > max(area * 1.6, multiple * multiple * 4):
            continue
        err = abs(math.log((ww / hh) / aspect)) * 4 + (ww * hh - area) / area
        if best is None or err < best[0]:
            best = (err, ww, hh)
    if best is None:
        return max(multiple, width // multiple * multiple), max(multiple, height // multiple * multiple)
    return best[1], best[2]


def _flux_size(width: int, height: int) -> tuple[int, int]:
    s = min(1.0, math.sqrt(MAX_FLUX_MP * 1e6 / (width * height)))
    return max(256, int(width * s) // 16 * 16), max(256, int(height * s) // 16 * 16)


async def _flux_edit(ctx: JobContext, entry: dict[str, Any], prompt: str, refs: list[Path], width: int, height: int, seed: int,
                     label: str, lo: float, hi: float) -> Path:
    fw, fh = _flux_size(width, height)
    pp = {"prompt": prompt, "negative_prompt": "", "reference_images": [comfy.stage_input(r) for r in refs],
          "width": fw, "height": fh, "batch_size": 1, "seed": seed,
          "reference_megapixels": round(min(MAX_FLUX_MP, fw * fh / 1e6), 2), "upsample_prompt": False}
    graph, _ = workflows.build(entry, pp)
    comfy.set_loaded_model(_name(entry))

    def on_progress(frac: float, step: str) -> None:
        ctx.progress(lo + frac * (hi - lo), f"{label} · {step}")

    outs = await comfy.run_workflow(graph, on_progress=on_progress, timeout=900.0)
    if not outs:
        raise RuntimeError(t("FLUX 3 lieferte kein Bild zurück.", "FLUX 3 returned no image."))
    for extra in outs[1:]:
        Path(extra).unlink(missing_ok=True)
    return Path(outs[0])


@register("video_edit")
async def _video_edit(job: Job, ctx: JobContext) -> list[str]:
    p = job.params
    mode = p.get("mode") if p.get("mode") in MODES else "restyle"
    src = db.get_asset(p.get("asset_id", ""))
    if src is None or not _path_of(src).exists() or not _is_video(src):
        raise RuntimeError(t("Video nicht gefunden.", "Video not found."))
    instruction = _sentence(p.get("instruction") or "")
    if mode in ("restyle", "pose_edit") and not instruction:
        raise RuntimeError(t("Was soll sich ändern? Eine Anweisung fehlt.", "What should change? An instruction is missing."))
    person = db.get_asset(p.get("image_asset_id") or "") if mode == "motion" else None
    if mode == "motion" and (person is None or not _path_of(person).exists()):
        raise RuntimeError(t("Für „Bewegung übernehmen“ ein Foto oder Video der Person wählen.",
                             "For “Take over the movement”, choose a photo or video of the person."))
    entry = _ltx_entry(src, ("„Im Video tauschen“", "“Swap in the video”"))
    # Vor dem ersten Schritt klären: Bis 1.9.16 fiel ein fehlendes FLUX 3 erst nach dem Start von ComfyUI auf
    flux = None if mode == "motion" and p.get("match_pose") is False else _restore_model(
        {"model_id": None}, ("„Im Video tauschen“", "“Swap in the video”"))
    feats = registry.features_for(entry)
    if mode != "pose_edit" and not registry.optional_status(entry).get("pose_control"):
        raise RuntimeError(t("Dafür fehlen Union-Control und SDPose (unter „Modelle“ bei LTX-2.5 nachladen).",
                             "Union-Control and SDPose are missing for this (download them under “Models” with LTX-2.5)."))
    await _ensure_opencv(ctx)
    seed = int(p["seed"]) if p.get("seed") is not None else random.randint(0, 2 ** 31 - 1)
    source = master_path(src) or _path_of(src)
    tmp = Path(tempfile.mkdtemp(prefix="nvai_edit_", dir=config.DATA_DIR))
    try:
        label = t("Im Video tauschen", "Swap in the video")
        ctx.progress(0.02, f"{label} · " + t("liest das erste Bild", "reading the first frame"))
        first = tmp / "first.png"
        info = await _run("frame", source, 0.0, 0, first)
        width, height, fps = int(info["width"]), int(info["height"]), float(info["fps"] or 24.0)
        n = int((await _run("probe", source, tool=PASS_TOOLS))["frames"])
        frames = max(9, (n - 1) // 8 * 8 + 1)
        multiple = 64 if mode == "pose_edit" else 128
        gw, gh = _snap(width, height, multiple)
        if gw * gh * frames > MAX_PF:
            secs = round(MAX_PF / (gw * gh) / fps, 1)
            raise RuntimeError(t(f"Der Clip ist für einen Lauf zu lang (in dieser Größe bis rund {secs} s): erst "
                                 "schneiden, dann je Abschnitt tauschen.",
                                 f"The clip is too long for one run (up to about {secs} s at this size): cut it first, "
                                 "then swap each part."))
        if mode != "pose_edit":
            # Union-Control läuft über die IC-LoRA-Knoten von Lightricks (nodepacks, bei Bedarf von GitHub). Bis 1.9.12
            # lud sie nur Layout-To-Render: Wer das nie benutzt hatte, bekam bei 25 % „Node 'LTXICLoRALoaderModelOnly'
            # not found“ (Meldung eines Testers auf einer Radeon RX 9060 XT)
            ctx.progress(0.03, f"{label} · " + t("prüft die IC-LoRA-Knoten von Lightricks",
                                                 "checking the Lightricks IC-LoRA nodes"))
            if await nodepacks.ensure_ltxv_iclora():
                await comfy.MAIN.shutdown()  # startet gleich mit den neuen Knoten
            elif await comfy.MAIN.is_running(timeout=1.0) and not await comfy.has_node(nodepacks.LTXV_NODES[0]):
                await comfy.MAIN.shutdown()  # lief schon, bevor die Knoten dalagen
        await _ensure_backend(ctx)

        # 1. Erstes Bild umbauen (FLUX 3)
        t0 = time.time()
        if mode == "motion":
            pic = _path_of(person)
            if _is_video(person):
                pic = tmp / "person.png"
                await _run("frame", master_path(person) or _path_of(person), 0.0, 0, pic)
            start = pic if flux is None else await _flux_edit(
                ctx, flux, FLUX_MOTION, [pic, first], width, height, seed, t("stellt die Person in die erste Pose",
                                                                       "placing the person in the first pose"), 0.05, 0.25)
        else:
            tmpl = FLUX_RESTYLE if mode == "restyle" else FLUX_POSE
            start = await _flux_edit(ctx, flux, tmpl.format(instruction=instruction), [first], width, height, seed,
                                     t("ändert das erste Bild", "changing the first frame"), 0.05, 0.25)
        flux_s = round(time.time() - t0, 1)
        start_asset = None
        if flux is not None:
            kept = config.ASSET_DIR / f"{uuid.uuid4().hex[:12]}_nvai_edit_start.png"
            shutil.copyfile(start, kept)
            start_asset = db.create_asset(kind="image", filename=kept.name, job_id=job.id,
                                          prompt=instruction or FLUX_MOTION, model_id=flux["id"],
                                          meta={"source_asset_id": src.id, "video_edit_start": True, **_badge_meta(p)})
            _next_to_source(start_asset.id, src, p)

        # 2. Clip neu rechnen (LTX-2.5)
        wav = tmp / "audio.wav"
        has_audio = p.get("keep_audio", True) and bool((await _run("wav", source, wav, tool=PASS_TOOLS)).get("audio"))
        if mode == "motion":
            prompt = _sentence(p.get("user_prompt") or "") or MOTION_PROMPT
        else:
            prompt = " ".join(x for x in (instruction, _sentence(p.get("user_prompt") or src.prompt or "")) if x)
        pp: dict[str, Any] = {
            "prompt": prompt, "seed": seed, "width": gw, "height": gh, "frames": frames, "fps": fps,
            "start_image": comfy.stage_input(start),
            "int8_attention": bool((feats.get("recommended") or {}).get("int8_attention")),
            "master": False,
        }
        if mode != "pose_edit":
            pp["motion_video"] = comfy.stage_input(source)
        if has_audio:
            pp["audio_input"] = comfy.stage_input(wav)
            # Lippen (seit 1.11.0): Das Modell hört den Ton etwas später, sonst laufen sie ihm voraus. Der Gesichtsdurchgang
            # braucht das nicht, dort bleibt der Mund des Clips (gemessen 0 ms)
            late = workflows.lip_delay_ms({"audio_asset_id": src.id}) / 1000
            pp["audio_guide"] = await _pad_staged_audio(pp["audio_input"], frames / max(1.0, fps), late)
        if await comfy.has_node(workflows.LTX_DECODE_NODE):
            pp["seamless_decode"] = True
        graph, _ = workflows.build(entry, pp)
        comfy.set_loaded_model(_name(entry))
        step = t("rechnet den Clip neu", "recomputing the clip")

        def on_progress(frac: float, s: str) -> None:
            ctx.progress(0.28 + frac * 0.62, f"{label} · {step} · {s}")

        t1 = time.time()
        outs = await comfy.run_workflow(graph, on_progress=on_progress, timeout=3600.0)
        if not outs:
            raise RuntimeError(t("ComfyUI lieferte kein Video zurück.", "ComfyUI returned no video."))
        ltx_s = round(time.time() - t1, 1)

        # 3. Auf das Originalformat bringen, Originalton anlegen
        ctx.progress(0.92, f"{label} · " + t("bringt es auf das Originalformat", "fitting it to the original format"))
        out = cleanup.expect(config.ASSET_DIR / f"{uuid.uuid4().hex[:12]}_nvai_edit.mp4")
        try:
            fit = await _run("fit", outs[0], width, height, _path_of(src) if has_audio else "-", out, "--frames", n,
                             tool=PASS_TOOLS)
        except RuntimeError as exc:
            # Der Clip hat Minuten gekostet: Er bleibt in der gerechneten Größe liegen, die Meldung nennt ihn
            raise RuntimeError(t(f"Der Clip ist gerechnet, ließ sich aber nicht auf das Originalformat bringen: {exc}\n"
                                 f"Er liegt ohne Originalton hier: {cleanup.keep(Path(outs[0]))}",
                                 f"The clip is computed but could not be fitted to the original format: {exc}\n"
                                 f"It is kept here, without the original sound: {cleanup.keep(Path(outs[0]))}")) from exc
        for f in outs:
            Path(f).unlink(missing_ok=True)
        asset = db.create_asset(
            kind="video", filename=out.name, job_id=job.id, prompt=prompt, model_id=entry["id"],
            meta={"source_asset_id": src.id, "model_name": _name(entry), "seed": seed, **_badge_meta(p),
                  "width": width, "height": height, "fps": fps, "frames": fit["frames"],
                  "duration_s": round(fit["frames"] / max(1.0, fps), 3), "audio": has_audio,
                  "video_edit": {"mode": mode, "instruction": instruction or None,
                                 "person_asset_id": person.id if person else None,
                                 "start_asset_id": start_asset.id if start_asset else None,
                                 "generated": [gw, gh], "seconds": {"flux": flux_s, "ltx": ltx_s}}})
        _next_to_source(asset.id, src, p)
        # Nur das Video: Das Studio macht jedes Ergebnis eines Auftrags zum Take (das erste Bild steht in meta)
        return [asset.id]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
