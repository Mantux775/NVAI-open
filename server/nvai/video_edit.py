"""Im Video tauschen (seit 1.8.7; Nutzer 6.12.2026: „baue ein feature ein zum beispiel klamoten oder objekte auf einem
video zu tauschen, oder die pose. es soll in studio und generieren vorhanden sein.“).

Auftrag „video_edit“, drei Wege, alle mit LTX-2.5 und FLUX 3:
- restyle (Kleidung, Objekte, Aussehen): FLUX 3 ändert das erste Bild nach der Anweisung („the man wears a yellow
  raincoat“), LTX-2.5 rechnet den Clip daraus neu und folgt dabei Bild für Bild den Posen des Originals (SDPose,
  Union-Control-IC-LoRA). Der Originalton bleibt eingefroren. Seit 1.12.4 rechnet es nur, was sich ändert (swap_tools.py): Der
  Raum bleibt der Originalclip, ebenso der Kopf, wenn die Anweisung ihn nicht meint. Vorher rückte der Raum bei stehender Kamera um
  bis zu 180 px weg und das Gesicht machte eine andere Miene. Ändert sich das ganze Bild (Tageszeit, Stil), rechnet es alles neu.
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

import hashlib
import logging
import math
import random
import re
import shutil
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from . import cleanup, clip_info, comfy, config, db, flux3_prompt, nodepacks, prompt_targets, registry, workflows
from . import face_fix
from .face_fix import PASS_TOOLS, _ensure_opencv, _is_video, _ltx_entry, _next_to_source, _path_of, check_rate
from .i18n import t
from .jobs import (JobContext, _badge_meta, _ensure_backend, _name, _pad_staged_audio, _restore_model, master_path,
                   register, text_writer)
from .schemas import Job

log = logging.getLogger(__name__)

MODES = ("restyle", "pose_edit", "motion")
SWAP_TOOLS = Path(__file__).with_name("swap_tools.py")
KEEP_NODE = "NVAIKeepClip"
# Pixel mal Bilder je Lauf: 5 s in 1920 × 1088, das Raster macht daraus 2048 × 1152 (bis 1.12.3 war hier bei 4,7 s Schluss).
# Gemessen auf 16 GB (27.12.2026): 121 Bilder 414 s, ohne Auslagern, das Licht bleibt. 169 Bilder liefen auch (631 s), aber ab
# der Mitte baute das Modell Licht und Raum um: dunkler, andere Jacken an der Wand. Deshalb nicht länger
MAX_PF = 2048 * 1152 * 121
MAX_FLUX_MP = 2.0

FLUX_RESTYLE = ("Edit the first image: {instruction} Keep everything else exactly unchanged: the faces, the hair, the "
                "poses and positions of all people, the background, the light, the colors and the camera framing.")
FLUX_POSE = ("Edit the first image: {instruction} Keep the same person with exactly the same face, hair and clothing, "
             "the same background, the same light and the same camera framing.")
FLUX_MOTION = ("The person from the first image, with exactly the same face, hair and clothing, in exactly the pose, "
               "position, size and camera framing of the person in the second image. The place, background, light "
               "and colors of the first image.")
# Mit der Haltung in Worten (seit 1.12.4): Steht die Person auf ihrem Bild am gleichen Ort wie im Clip, malte FLUX mit FLUX_MOTION
# einfach ihr Bild ab, samt der alten Haltung (4 von 4, 27.12.2026)
FLUX_POSTURE = ("Edit the first image: change the pose of the person. {posture} It is exactly the pose, position, size and camera "
                "framing of the person in the second image. Keep the same person with exactly the same face, hair and clothing as "
                "in the first image, the same place, the same background, the same light and the same colors.")
MOTION_PROMPT = "A person moves naturally in the scene."
CAMERA_STILL = re.compile(r"\b(?:camera|shot|frame)\b[^.]{0,40}\b(?:still|static|fixed|locked|steady|motionless|not move)\b"
                          r"|\b(?:static|fixed|locked|still)[ -](?:camera|shot)\b", re.IGNORECASE)
CAMERA_MOVES = re.compile(r"\bcamera\b[^.]{0,60}\b(?:pan|follow|mov|track|push|pull|doll|orbit|zoom|glid|drift|tilt|circl|fl[iy])", re.IGNORECASE)


async def _run(*args: Any, **kw: Any) -> dict[str, Any]:
    return await face_fix._run(*args, what=("Im Video tauschen", "Swap in the video"), **kw)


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


def plan(width: int, height: int, frames: int, fps: float, lead_s: float = 0.0, mode: str = "restyle") -> tuple[int, int, int, int]:
    """(Breite, Höhe der Rechnung, weggelassene Bilder am Anfang, gerechnete Bilder). Im Studio haben Clips mit Startbild einen Vorlauf,
    den der Schnitt überspringt: 5 s sind dort 153 Bilder. Bis 1.12.3 zählte er mit, die übliche Szene in 1080p war „zu lang“. Seit
    1.12.4 fällt vom Vorlauf so viel weg, wie nötig ist; passt der ganze Clip, bleibt er ganz."""
    gw, gh = _snap(width, height, 64 if mode == "pose_edit" else 128)
    most = max(9, (MAX_PF // (gw * gh) - 1) // 8 * 8 + 1)
    skip = min(max(0, round(lead_s * fps)), max(0, frames - most))
    return gw, gh, skip, max(9, (frames - skip - 1) // 8 * 8 + 1)


def _flux_size(width: int, height: int) -> tuple[int, int]:
    s = min(1.0, math.sqrt(MAX_FLUX_MP * 1e6 / (width * height)))
    return max(256, int(width * s) // 16 * 16), max(256, int(height * s) // 16 * 16)


async def _keep(ctx: JobContext, pp: dict[str, Any], source: Path, start: Path, instruction: str, tmp: Path, label: str) -> dict[str, Any]:
    """„Aussehen ändern“ (seit 1.12.4): Nur was sich ändert, wird neu gerechnet, der Raum und ein unveränderter Kopf bleiben der
    Originalclip (swap_tools.py). Liest dafür die Körperpunkte und trägt das Nötige in den Auftrag ein. {"keep": False}, wenn sich
    das ganze Bild ändern soll oder die Person nicht zu finden ist: Dann rechnet der Clip wie bisher ganz neu."""
    if not (await comfy.has_node(KEEP_NODE) and await comfy.has_node("NVAISavePose")):
        return {"keep": False, "reason": "node"}   # ComfyUI läuft noch mit dem Stand vor dem Update
    step = t("liest die Bewegung", "reading the movement")
    ctx.progress(0.26, f"{label} · {step}")
    files: list[Path] = []
    await comfy.run_workflow(workflows.pose_graph(pp["motion_video"], pp["width"] // 2, pp["height"] // 2, pp["fps"]),
                             timeout=1200.0, masters=files)
    drawn, points = (next((Path(f) for f in files if Path(f).suffix == s), None) for s in (".mkv", ".json"))
    try:
        if drawn is None or points is None:
            return {"keep": False, "reason": "pose"}
        area = await _run("area", source, points, start, pp["width"], pp["height"], tmp / "redo.mkv", tmp / "laid.png",
                          "--text", instruction, tool=SWAP_TOOLS)
        if area["keep"]:
            pp |= {"start_image": comfy.stage_input(tmp / "laid.png"), "pose_video": comfy.stage_input(drawn),
                   "keep_mask": comfy.stage_input(tmp / "redo.mkv")}
        return area
    finally:
        for f in files:
            Path(f).unlink(missing_ok=True)


_DOES = re.compile(r"^(?:he|she|they|it|his|her|their|er|sie|es|sein\w*|ihr\w*)\b", re.IGNORECASE)


def plain_change(instruction: str, old: str, mode: str) -> str:
    """Ohne Sprachmodell: die Änderung vor die alte Beschreibung; bei einer neuen Haltung ohne die Sätze darüber, was die Person tat"""
    kept = re.split(r"(?<=[.!?])\s+", old.strip())
    if mode == "pose_edit":
        kept = [x for x in kept if not _DOES.match(x)]
    return " ".join(x for x in (instruction, *kept) if x)


async def _ask(ctx: JobContext, target: str, text: str, label: str, step: str, at: float, picture: Path | None = None) -> str:
    """Eine kurze Antwort des Sprachmodells dort, wo gerechnet wird; leer, wenn keins geladen ist oder es scheitert (der Clip geht
    auch ohne)."""
    writer = text_writer(target)
    if writer is None:
        return ""
    file, clip_type = workflows.file_name(writer[0]), writer[1]
    key = flux3_prompt.cache_key(file, target, text, [hashlib.sha256(picture.read_bytes()).hexdigest()] if picture else [])
    got = flux3_prompt.cache_get(key)
    if got is None:
        ctx.progress(at, f"{label} · {step}")
        try:
            out = await comfy.run_text_workflow(flux3_prompt.build_graph(
                file, "i2i" if picture else "t2i", text, [comfy.stage_input(picture)] if picture else [],
                system_text=prompt_targets.SYSTEM[target], presence_penalty=prompt_targets.PRESENCE[target], clip_type=clip_type))
        except RuntimeError as exc:
            log.warning("video_edit: keine Antwort des Sprachmodells (%s): %s", target, exc)
            return ""
        got = prompt_targets.clean(target, out[-1]) if out else ""
        if got:
            flux3_prompt.cache_put(key, got)
    return got


async def posture(ctx: JobContext, first: Path, label: str) -> str:
    """Die Haltung im ersten Bild des Clips in einem Satz („The person stands … with both hands on the hips“), sonst leer"""
    said = await _ask(ctx, "posture", "Describe the posture of the person.", label, t("liest die Haltung", "reading the pose"), 0.04, first)
    return _sentence(said) if 5 <= len(said.split()) <= 90 and said.lower().startswith("the person") else ""


def with_camera(text: str, still: bool | None) -> str:
    """Eine ruhige Kamera steht im ersten Satz. Bis 1.12.3 bekam jeder Clip „The camera follows the movement“: In einem Raum, in dem
    sie im Original stand, fuhr sie im neuen bis an die leere Wand nebenan (gemessen 27.12.2026)"""
    if CAMERA_STILL.search(text) or CAMERA_MOVES.search(text) or still is None:
        return text
    return f"The camera holds still. {text}" if still else f"{text} The camera follows the movement."


async def takeover(ctx: JobContext, picture: Path, held: str, old: str, still: bool | None, label: str) -> str:
    """Beschreibung für „Bewegung übernehmen“: Person und Ort vom neuen ersten Bild, Bewegung, Kamera und Ton aus der alten"""
    who, where = prompt_targets.seen(await _ask(ctx, "seen", "Write the two lines.", label, t("sieht sich die Person an", "looking at the person"),
                                                0.26, picture))
    if not who:
        return with_camera(" ".join(x for x in (held, MOTION_PROMPT) if x), still)
    if old:
        change = f"The person in the clip is now another one: {_sentence(who)}" + (f" The place is now this one: {_sentence(where)}" if where else "")
        text = await describe(ctx, change, old, "motion", label)
        if text:
            return with_camera(text, still)
    return with_camera(" ".join(x for x in (_sentence(who), _sentence(where), held, MOTION_PROMPT) if x), still)


async def describe(ctx: JobContext, instruction: str, old: str, mode: str, label: str) -> str:
    """Beschreibung des neuen Clips für LTX-2.5. Bis 1.12.3 stand die alte unverändert hinter der Änderung und widersprach ihr:
    „he waves at the camera“, dahinter „his hands stay on his hips the whole time“ und noch der alte Pulli. Der Clip hielt sich
    ab dem neunten Bild an den längeren Text (gemessen 27.12.2026)."""
    if not old:
        return instruction
    text = await _ask(ctx, "changed", f"Change: {instruction}\nOld description: {old}\nWrite the description of the new clip.", label,
                      t("schreibt die Beschreibung um", "rewriting the description"), 0.27)
    if 6 <= len(text.split()) <= 60 + 2 * len(old.split()):
        return text
    return "" if mode == "motion" else plain_change(instruction, old, mode)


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
        check_rate(fps)
        n = int((await _run("probe", source, tool=PASS_TOOLS))["frames"])
        lead = clip_info.lead_in(src)
        gw, gh, skip, frames = plan(width, height, n, fps, lead, mode)
        if gw * gh * frames > MAX_PF:
            secs = round(MAX_PF / (gw * gh) / fps, 1)
            raise RuntimeError(t(f"Der Clip ist für einen Lauf zu lang (in dieser Größe bis rund {secs} s): erst "
                                 "schneiden, dann je Abschnitt tauschen.",
                                 f"The clip is too long for one run (up to about {secs} s at this size): cut it first, "
                                 "then swap each part."))
        sound = _path_of(src)
        if skip:
            # Ohne den Teil des Vorlaufs, der nicht mehr hineinpasst: Bilder und Ton ab dort, der neue Take beginnt später
            n = int((await _run("cut", source, tmp / "cut.mkv", "--start", skip, tool=PASS_TOOLS))["frames"])
            if (await _run("wav", sound, tmp / "sound.wav", "--start", skip / fps, tool=PASS_TOOLS)).get("audio"):
                sound = tmp / "sound.wav"
            await _run("frame", tmp / "cut.mkv", 0.0, 0, first)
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
            held = await posture(ctx, first, label) if flux is not None else ""
            asked = FLUX_POSTURE.format(posture=held) if held else FLUX_MOTION
            start = pic if flux is None else await _flux_edit(
                ctx, flux, asked, [pic, first], width, height, seed,
                t("stellt die Person in die erste Pose", "placing the person in the first pose"), 0.05, 0.25)
        else:
            asked = (FLUX_RESTYLE if mode == "restyle" else FLUX_POSE).format(instruction=instruction)
            start = await _flux_edit(ctx, flux, asked, [first], width, height, seed, t("ändert das erste Bild", "changing the first frame"), 0.05, 0.25)
        flux_s = round(time.time() - t0, 1)
        start_asset = None
        if flux is not None:
            kept = config.ASSET_DIR / f"{uuid.uuid4().hex[:12]}_nvai_edit_start.png"
            shutil.copyfile(start, kept)
            start_asset = db.create_asset(kind="image", filename=kept.name, job_id=job.id,
                                          prompt=instruction or asked, model_id=flux["id"],
                                          meta={"source_asset_id": src.id, "video_edit_start": True, **_badge_meta(p)})
            _next_to_source(start_asset.id, src, p)

        # 2. Clip neu rechnen (LTX-2.5)
        wav = tmp / "audio.wav"
        has_audio = p.get("keep_audio", True) and bool((await _run("wav", source, wav, "--start", skip / fps, tool=PASS_TOOLS)).get("audio"))
        if skip:
            source = tmp / "cut.mkv"
        if mode == "motion":
            own = _sentence(p.get("user_prompt") or "")
            camera = {} if own else await _run("camera", source, tool=SWAP_TOOLS)
            prompt = own or await takeover(ctx, start, held, _sentence(src.prompt or ""), camera.get("still"), label)
        else:
            own = _sentence(p.get("user_prompt") or "")
            prompt = f"{instruction} {own}" if own else await describe(ctx, instruction, _sentence(src.prompt or ""), mode, label)
        pp: dict[str, Any] = {
            "prompt": prompt, "seed": seed, "width": gw, "height": gh, "frames": frames, "fps": fps,
            "start_image": comfy.stage_input(start),
            "int8_attention": bool((feats.get("recommended") or {}).get("int8_attention")),
            "sparse_attention": (feats.get("recommended") or {}).get("sparse_attention"),
            "master": False,
        }
        if pp["sparse_attention"] and not await comfy.has_node(workflows.CACHE_NODE):
            pp["sparse_attention"] = None  # älteres ComfyUI, etwa auf einem gemieteten Server
        if mode != "pose_edit":
            pp["motion_video"] = comfy.stage_input(source)
        kept = await _keep(ctx, pp, source, start, instruction, tmp, label) if mode == "restyle" else {"keep": False}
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
            if kept["keep"]:
                fit = await _run("lay", source, outs[0], tmp / "redo.mkv", out, sound if has_audio else "-", tool=SWAP_TOOLS)
            else:
                fit = await _run("fit", outs[0], width, height, sound if has_audio else "-", out, "--frames", n,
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
                  **({"lead_in_s": round(lead - skip / fps, 3)} if lead - skip / fps > 0.02 else {}),
                  "video_edit": {"mode": mode, "instruction": instruction or None,
                                 "person_asset_id": person.id if person else None,
                                 "start_asset_id": start_asset.id if start_asset else None,
                                 "generated": [gw, gh], "seconds": {"flux": flux_s, "ltx": ltx_s},
                                 **({"kept": {k: v for k, v in kept.items() if k != "frames"}} if mode == "restyle" else {})}})
        _next_to_source(asset.id, src, p)
        # Nur das Video: Das Studio macht jedes Ergebnis eines Auftrags zum Take (das erste Bild steht in meta)
        return [asset.id]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
