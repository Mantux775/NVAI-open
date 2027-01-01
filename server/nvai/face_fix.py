"""Gesicht nachrechnen (seit 28.11.2026, Nutzer: „baue die nachrechnen funktion in studio und generieren ein“).

Auftrag „face_fix“ für ein Bild oder ein Video mit einer Person, deren Gesicht klein ist oder vom Original abweicht:
1. Gesicht finden (face_tools.py detect, Haar-Kaskaden aus opencv-python-headless < 5 im ComfyUI-venv; fehlt OpenCV,
   wird es beim ersten Mal eingerichtet, rund 40 MB).
2. Kopfausschnitt (2,4 × Gesichtsbreite) auf 1024 px, die Gesichtszüge weichgezeichnet: So nimmt FLUX 3 das Gesicht
   aus dem Originalfoto (zweite Referenz). Mit „Keep the first image exactly“ übernahm es das abweichende Gesicht, über
   eine Kette von Clips summierte sich das.
3. Ergebnis am Ausschnitt ausrichten (outpaint_align), mit weicher Ellipse einsetzen; außerhalb bleibt jedes Pixel.
4. Video: dasselbe an einem Schlüsselbild (0,5 s, kleinere Videos auf 1920 Breite vergrößert), dann das neue Gesicht in
   jedem Bild per ECC auf den laufenden Kopf legen, Licht je Bild angleichen (face_tools.py video). Die Augen sind in
   jedem Bild dieselben; schließt der Clip sie, bleiben seit 1.12.4 seine Lider (vorher schienen offene Augen durch).
   Gemessen an Video-Clips (Gesicht ~105 px in 768p, Pupillen ab Bild 0 weg): 73 Bilder in ~24 s plus ein FLUX-Lauf,
   ECC 0,995+. Seit 1.12.4 so viele Schlüsselbilder wie nötig (höchstens 1 + MORE_KEYS): Fährt die Kamera heran oder
   dreht sich der Kopf, passt das erste nicht mehr; vorher lagen altes und neues Gesicht dann halb übereinander.

Vorerst ein Gesicht je Auftrag (das sicherste oder face_index); face_tools nimmt Listen, damit später mehrere
Gesichter mit je eigenem Foto gehen (Nutzer: „in der zukunft will ich mehrere gesichter tauschen“).

Seit 1.8.7 zweiter Weg method="video" (Nutzer 6.12.2026: „die methode trotzdem in das studio und generieren
einbauen“): Das Videomodell selbst rechnet nach, der Ton des Clips führt die Lippen, also auch für Clips mit Sprechen und
ohne Foto. face_pass_tools.py schneidet das Gesicht ruhig aus, workflows.ltx_face_pass rechnet den Ausschnitt mit
LTX-2.5 (Originalton eingefroren, zwei Schritte ab Sigma 0,725), face_pass_tools setzt nur den Mund (große Gesichter)
oder das ganze Gesicht (unter 150 px) zurück. Ausschnitt und Spur bleiben liegen (<Daten>/face_pass/<Asset>), damit
das Hochskalieren sie später in voller Größe einsetzen kann.

Seit 1.11.0 zeichnet dieser Weg einen sprechenden Mund ganz neu (enger Ausschnitt, Maske um den Mund, voller Zeitplan):
Aus zwei Schritten kam bei verschmolzenen Zähnen wieder ein verschmolzener Mund. Wo sich der Mund im Clip nicht bewegt,
bleibt er original.
"""
from __future__ import annotations

import asyncio
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import uuid
from pathlib import Path
from typing import Any

from . import cleanup, clip_info, comfy, config, db, gpu, registry, workflows
from .i18n import t
from .jobs import JobContext, _badge_meta, _ensure_backend, _name, _restore_model, master_path, register
from .schemas import Job

TOOLS = Path(__file__).with_name("face_tools.py")
PASS_TOOLS = Path(__file__).with_name("face_pass_tools.py")
# Höchstens so viele Pixel mal Bilder je Durchgang: 1024² × 257 Bilder (rund 10 s bei großen Gesichtern, 19 s bei 768²);
# gemessen lief 1024² × 121 in 75 s auf 16 GB, das Doppelte entspricht einem 1080p-Clip von 5 s
PASS_MAX_PF = 1024 * 1024 * 257
# Ohne LTX-Prompt (Clip aus einem anderen Modell): beschreiben, was zu sehen ist, nichts Verbotenes nennen
PASS_PROMPT = ("A close-up of a person's face as they speak, with natural lips, clean even teeth and clear eyes, the same "
               "light and the same framing throughout.")
# Mund neu zeichnen: beschreibt nur die Nahaufnahme. Der Prompt des Clips („halbnah, er sitzt am Tisch“) passt nicht zu ihr
MOUTH_PROMPT = ("An extreme close-up of a person's face as they {act}, in the same light as the clip, {look}. {line}{lips} The "
                "upper front teeth show as one calm, clean, even row, natural in color, and below them the inside of the mouth "
                "is softly dark. The camera is locked off, the framing stays the same.")
MOUTH_SMALL_SIDE = 896   # Ausschnitt auf Radeons und unter 15 GB: 0,80 MP (auf einer RX 9060 XT lief LTX-2.5 bis 0,90 MP)
SPEAKS = re.compile(r"\b(say|speak|ask|shout|whisper|answer|repl|tell|call|explain|announc|narrat|sing|voice|words?\b|lines?\b)", re.I)
SINGS = re.compile(r"\b(sings?|singing|sang)\b", re.I)
DRAWN = re.compile(r"\b(3d[- ]anim|animated|animation|cartoon|anime|illustrat|painting|painted|watercolou?r|clay|stop[- ]motion"
                   r"|comic|puppet|paper[- ]cut|pixel art|low[- ]poly|cel[- ]shad)", re.I)
OPENCV = "opencv-python-headless>=4.10,<5"   # OpenCV 5 hat keine Haar-Kaskaden mehr
KEY_SECONDS = 0.5
MORE_KEYS = 3           # höchstens so viele weitere Schlüsselbilder je Video (seit 1.12.4), jedes ein FLUX-Lauf
WORK_WIDTH = 1920
# Kein „beard“ und keine anderen Merkmale, die nicht jede Person hat: Mit „…, mouth, beard and skin“ (für einen
# bärtigen Mann geschrieben) bekam eine Frau einen Bart und männliche Züge (Mac, FLUX.2 Klein, 2 von 2). Alter und
# Geschlecht kommen aus dem Foto.
PROMPT = ("Edit the first image, a close-up of a person's head. Replace the face with the face of the person in the "
          "second image, so that it is clearly the same person, with the same age and the same gender as in the second "
          "image: exactly their face shape, forehead, cheeks, jaw, eyes, eyebrows, nose, mouth and skin. "
          "From the first image keep only the headgear, "
          "the hair outline, the clothing, the head position, size and angle, the light, the colors and the "
          "background. Both eyes are clear and natural, the same size, with the pupils centered, looking in the same "
          "direction as in the first image. The same expression as in the first image, the mouth as in the first "
          "image. Photorealistic, natural skin texture.")
# Kleine Gesichter (seit 1.9.5): unter so viel Augenabstand (wie studio.FIX_SMALL_FACE) der Weg über die ganze Person
PERSON_BELOW = 30.0
PERSON_PROMPT = ("Edit the first image: the person in it becomes the person from the second image, with the same face, "
                 "hair, facial hair and headwear, the same age and the same gender as in the second image. Keep "
                 "everything else in the first image exactly as it is: the pose, the hands, the clothes below the neck, "
                 "the surroundings, the framing, the colors and the light. Photorealistic, natural skin texture.")
# Gezeichnete Figuren (Charakterkarten mit Stil oder LoRA, seit 1.9.16): „Photorealistic“ machte aus ihnen Menschen
PHOTO_LOOK = "Photorealistic, natural skin texture."
DRAWN_LOOK = ("Exactly the same art style as the first image: the same rendering technique, lines, colors and shading, the "
              "face drawn like the face in the second image.")


def is_drawn(asset: Any) -> bool:
    """Gezeichnet oder animiert? Bild einer Charakterkarte mit so einem Stil oder LoRA (studio.cast_generate), sonst ein Prompt, der
    so anfängt (seit 1.12.1; der Stil steht vorn). Vorher bekam eine Trickfilmfigur aus einem importierten Projekt Fotohaut."""
    if asset is None:
        return False
    job = db.get_job(asset.job_id) if asset.job_id else None
    lead = (asset.prompt or "")[:200]
    return (bool((((job.params if job is not None else None) or {}).get("cast") or {}).get("drawn"))
            or (DRAWN.search(lead) is not None and re.search(r"\bphoto", lead, re.I) is None))


MAX_FPS = 60.0


def check_rate(fps: float) -> None:
    """Zeitlupen vom Handy haben 120 oder 240 Bilder je Sekunde. ComfyUI lehnte sie erst nach dem gerechneten ersten Bild
    ab, und am Auftrag stand nur „frame_rate; fps“ (seit 1.12.4 vorher und in klaren Worten)."""
    if fps > MAX_FPS + 0.5:
        raise RuntimeError(t(f"Der Clip hat {fps:g} Bilder je Sekunde, das Videomodell schafft höchstens 60. Leg ihn im Studio in ein "
                             "Projekt mit 24 bis 60 Bildern je Sekunde, exportiere es und nimm den Export.",
                             f"The clip has {fps:g} frames per second, the video model takes at most 60. Put it into a Studio "
                             "project with 24 to 60 frames per second, export it and use the export."))


def face_python() -> Path:
    """Python mit OpenCV, numpy, Pillow und PyAV: das ComfyUI-venv (NVAI_FACE_PYTHON überschreibt es für Tests)."""
    return Path(os.getenv("NVAI_FACE_PYTHON") or comfy.comfy_python())


async def _run(*args: Any, timeout: float = 1800.0, tool: Path = TOOLS,
               what: tuple[str, str] = ("Gesicht nachrechnen", "Recompute face")) -> dict[str, Any]:
    proc = await asyncio.create_subprocess_exec(
        str(face_python()), "-I", str(tool), *(str(a) for a in args), stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        out, err = await cleanup.communicate(proc, timeout)
    except asyncio.TimeoutError:
        raise RuntimeError(t(f"{what[0]}: Zeit überschritten.", f"{what[1]}: timed out."))
    if proc.returncode != 0:
        raise RuntimeError(t(f"{what[0]} fehlgeschlagen: {err.decode(errors='replace')[-400:]}",
                             f"{what[1]} failed: {err.decode(errors='replace')[-400:]}"))
    return json.loads(out.decode().strip().splitlines()[-1])


async def _ensure_opencv(ctx: JobContext) -> None:
    """OpenCV im ComfyUI-venv; beim ersten Mal mit uv nachinstallieren (ohne Abhängigkeiten: numpy bleibt)."""
    py = face_python()
    check = await asyncio.create_subprocess_exec(
        str(py), "-I", "-c", "import cv2, os; assert os.path.isdir(cv2.data.haarcascades)",
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if await check.wait() == 0:
        return
    uv = config.ROOT / "tools" / ("uv.exe" if sys.platform == "win32" else "uv")
    uv_exe = str(uv) if uv.exists() else shutil.which("uv")
    if not uv_exe:
        raise RuntimeError(t("Für „Gesicht nachrechnen“ fehlt OpenCV, und uv zum Einrichten fehlt auch.",
                             "“Recompute face” needs OpenCV, and uv to set it up is missing too."))
    ctx.progress(0.02, t("richtet die Gesichtserkennung ein (einmalig, rund 40 MB)",
                         "setting up face detection (once, about 40 MB)"))
    proc = await asyncio.create_subprocess_exec(
        uv_exe, "pip", "install", "--python", str(py), "--no-deps", OPENCV, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT, env={**os.environ, "UV_LINK_MODE": "copy"},
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out, _ = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(t(f"OpenCV ließ sich nicht einrichten: {out.decode(errors='replace')[-400:]}",
                             f"Could not set up OpenCV: {out.decode(errors='replace')[-400:]}"))


def measure_eyes(video: Path, times: list[float]) -> dict[str, Any]:
    """Augen je Zeitpunkt (face_tools eyes) für „Köpfe in der Überblendung angleichen“ (studio, synchron, kurz).
    Fehlt OpenCV, wird es wie beim Nachrechnen einmal per uv eingerichtet."""
    py = _opencv_python()
    proc = subprocess.run([str(py), "-I", str(TOOLS), "eyes", str(video), json.dumps(times)], capture_output=True,
                          text=True, errors="replace", timeout=300, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if proc.returncode != 0:
        raise RuntimeError(t(f"Augen messen fehlgeschlagen: {proc.stderr[-400:]}",
                             f"Measuring the eyes failed: {proc.stderr[-400:]}"))
    return json.loads(proc.stdout.strip().splitlines()[-1])


def check_video(video: Path) -> dict[str, Any]:
    """Prüfschritt eines Video-Takes (face_tools check, seit 1.9.0; studio.check_take, synchron): Bewegung je Drittel,
    starre Bildwechsel, Gesichter mit Augenabstand. Rund 1 s je Sekunde 1080p auf der CPU (gemessen 9.12.2026)."""
    proc = subprocess.run([str(_opencv_python()), "-I", str(TOOLS), "check", str(video)], capture_output=True,
                          text=True, errors="replace", timeout=900, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if proc.returncode != 0:
        raise RuntimeError(t(f"Prüfung fehlgeschlagen: {proc.stderr[-400:]}",
                             f"The check failed: {proc.stderr[-400:]}"))
    return json.loads(proc.stdout.strip().splitlines()[-1])


def image_faces(image: Path) -> dict[str, Any]:
    """Gesichter eines Bildes mit Augenabstand (face_tools image-faces, seit 1.9.1; studio.check_image, synchron),
    im Python der Gesichtswerkzeuge (der Server hat kein OpenCV). Rund 0,2–0,5 s je 2-MP-Bild."""
    proc = subprocess.run([str(_opencv_python()), "-I", str(TOOLS), "image-faces", str(image)], capture_output=True,
                          text=True, errors="replace", timeout=300, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if proc.returncode != 0:
        raise RuntimeError(t(f"Gesichtsmessung fehlgeschlagen: {proc.stderr[-400:]}",
                             f"Measuring the faces failed: {proc.stderr[-400:]}"))
    return json.loads(proc.stdout.strip().splitlines()[-1])


def pick_face(faces: list[dict[str, Any]], p: dict[str, Any]) -> int:
    """Welches der gefundenen Gesichter gemeint ist: face_from_left (0 = ganz links, seit 1.9.16; bei mehreren Personen
    im Bild) oder face_index (0 = das sicherste)."""
    left = p.get("face_from_left")
    if left is None:
        return min(max(0, int(p.get("face_index") or 0)), len(faces) - 1)
    order = sorted(range(len(faces)), key=lambda i: faces[i]["x"] + faces[i]["w"] / 2)
    return order[min(max(0, int(left)), len(faces) - 1)]


def detect_faces(image: Path) -> list[dict[str, Any]]:
    """Gesichter in der Reihenfolge, in der „Gesicht nachrechnen“ sie nimmt (face_tools detect, face_index)."""
    proc = subprocess.run([str(_opencv_python()), "-I", str(TOOLS), "detect", str(image)], capture_output=True,
                          text=True, errors="replace", timeout=300, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if proc.returncode != 0:
        return []
    return json.loads(proc.stdout.strip().splitlines()[-1]).get("faces") or []


def _opencv_python() -> Path:
    """Python der Gesichtswerkzeuge; fehlt dort OpenCV, wird es wie beim Nachrechnen einmal per uv eingerichtet."""
    py = face_python()
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    probe = subprocess.run([str(py), "-I", "-c", "import cv2"], capture_output=True, creationflags=flags)
    if probe.returncode != 0:
        uv = config.ROOT / "tools" / ("uv.exe" if sys.platform == "win32" else "uv")
        uv_exe = str(uv) if uv.exists() else shutil.which("uv")
        if not uv_exe:
            raise RuntimeError(t("Für die Gesichtserkennung fehlt OpenCV, und uv zum Einrichten fehlt auch.",
                                 "Face detection needs OpenCV, and uv to set it up is missing too."))
        subprocess.run([uv_exe, "pip", "install", "--python", str(py), "--no-deps", OPENCV], capture_output=True,
                       env={**os.environ, "UV_LINK_MODE": "copy"}, creationflags=flags, timeout=600, check=True)
    return py


def _path_of(asset: Any) -> Path:
    return config.ASSET_DIR / asset.filename


def _next_to_source(asset_id: str, src: Any, p: dict[str, Any]) -> None:
    """Ohne Studio-Projekt neben die Quelle legen (wie upscale_video), etwa in ihren Projektordner; mit Projekt legt
    studio._place_job_assets das Ergebnis in dessen Ordner."""
    if p.get("studio_project") or not src.folder:
        return
    try:
        db.move_asset(asset_id, src.folder)
    except (OSError, ValueError):
        traceback.print_exc()  # bleibt im Verlauf


_is_video = db.is_video


def _ltx_entry(src: Any, what: tuple[str, str] | None = None) -> dict[str, Any]:
    """LTX-2.5 für den Durchgang: das Modell des Clips, wenn es eins ist, sonst das für diese Karte empfohlene geladene."""
    own = registry.get_entry(src.model_id) if src.model_id else None
    if own and own.get("family") == "ltx25" and registry.is_installed(own) and registry.usable_here(own):
        return own
    cands = [e for e in registry.all_entries() if e.get("family") == "ltx25" and e.get("kind") == "video"
             and registry.is_installed(e) and registry.usable_here(e)]
    if not cands:
        de, en = what or ("„Gesicht nachrechnen mit Ton“", "“Recompute face with sound”")
        raise RuntimeError(t(f"{de} braucht LTX-2.5: unter „Modelle“ laden.", f"{en} needs LTX-2.5: download it under “Models”."))
    rec = [e for e in cands if registry.gpu_advice(e).get("recommended")]
    return (rec or cands)[0]


def _keep_timing(meta: dict[str, Any]) -> dict[str, Any]:
    """Was die Zeitleiste eines Takes beschreibt und beim Nachrechnen gleich bleibt (seit 1.9.5): der Vorlauf, den der
    Schnitt überspringt. Ohne ihn setzte das Übernehmen den Einstieg des nachgerechneten Takes um den Vorlauf früher."""
    return clip_info.keep_timing(meta)


def spoken_line(prompt: str) -> str:
    """Die gesprochenen Worte eines Video-Prompts: Stellen in Anführungszeichen hinter einem Sprechverb; Schrift im Bild
    („a sign reads …“) zählt nicht. Höchstens rund 400 Zeichen."""
    out: list[str] = []
    for m in re.finditer(r'["“„]([^"“”„]{2,600})["”“]', prompt or ""):
        before = re.split(r'["”“„]', prompt[:m.start()])[-1][-220:]
        if SPEAKS.search(before) or (out and len(before) < 60 and not re.search(r"\b(reads?|sign|letter|label|logo|text)", before, re.I)):
            out.append(m.group(1).strip())
    line = " ".join(out)
    return line if len(line) <= 400 else line[:400].rsplit(" ", 1)[0]


def mouth_prompt(prompt: str) -> str:
    """Prompt für „Mund neu zeichnen“ aus dem Prompt des Clips: nur die Worte, ob gesungen wird und ob es gezeichnet ist."""
    line, sung = spoken_line(prompt), bool(SINGS.search(prompt or ""))
    return MOUTH_PROMPT.format(
        act="sing" if sung else "speak",
        look="in exactly the same art style, sharp focus" if DRAWN.search(prompt or "") else "sharp focus, fine natural skin texture",
        line=f'They {"sing" if sung else "say"}: "{line}" ' if line else "",
        lips=("The lips follow the singing naturally, wide open on the long notes." if sung
              else "The lips move softly and naturally with every word."))


def mouth_side() -> int:
    """Größter Ausschnitt fürs Neuzeichnen auf dieser Karte"""
    return 1024 if gpu.has_cuda() and (gpu.vram_gb() or 0) >= 15 else MOUTH_SMALL_SIDE


async def _face_pass(job: Job, ctx: JobContext, src: Any) -> list[str]:
    """Weg method="video": Ausschnitt, LTX-2.5 mit eingefrorenem Originalton, nur Mund oder ganzes Gesicht zurück."""
    p = job.params
    if not _is_video(src):
        raise RuntimeError(t("„Mit Ton nachrechnen“ geht nur bei Videos.", "“Recompute with sound” only works on videos."))
    await _ensure_opencv(ctx)
    entry = _ltx_entry(src)
    seed = int(p["seed"]) if p.get("seed") is not None else random.randint(0, 2 ** 31 - 1)
    keep = config.DATA_DIR / "face_pass" / job.id
    keep.mkdir(parents=True, exist_ok=True)
    source = master_path(src) or _path_of(src)
    stage = t("Gesicht nachrechnen mit Ton", "Recomputing the face with sound")
    ctx.progress(0.03, f"{stage} · " + t("sucht und schneidet das Gesicht aus", "finding and cropping the face"))
    t0 = time.time()
    which = (["--from-left", int(p["face_from_left"])] if p.get("face_from_left") is not None
             else ["--face", int(p.get("face_index") or 0)])
    crop = await _run("crop", source, keep, *which, "--region", p.get("region") or "auto", "--max-side", mouth_side(),
                      "--max-pf", PASS_MAX_PF, tool=PASS_TOOLS)
    if crop.get("error"):
        raise RuntimeError(t("Kein Gesicht gefunden, dem sich über den Clip folgen ließe.",
                             "No face found that could be followed through the clip."))
    check_rate(float(crop["fps"]))
    if int(crop["padded"]) * int(crop["crop_size"]) ** 2 > PASS_MAX_PF:
        secs = round(PASS_MAX_PF / int(crop["crop_size"]) ** 2 / float(crop["fps"]))
        raise RuntimeError(t(f"Der Clip ist für einen Durchgang zu lang (bei dieser Gesichtsgröße bis rund {secs} s): "
                             "erst schneiden, dann je Abschnitt nachrechnen.",
                             f"The clip is too long for one pass (up to about {secs} s at this face size): cut it "
                             "first, then recompute each part."))
    region, redraw = crop["region"], bool(crop.get("redraw"))
    crop_s = round(time.time() - t0, 1)
    own_prompt = src.prompt if (registry.get_entry(src.model_id or "") or {}).get("family") == "ltx25" else ""
    feats = registry.features_for(entry)
    pp: dict[str, Any] = {
        "prompt": mouth_prompt(src.prompt or "") if redraw else own_prompt or PASS_PROMPT, "seed": seed,
        "width": crop["crop_size"], "height": crop["crop_size"],
        "frames": crop["padded"], "fps": crop["fps"], "face_crops": comfy.stage_input(keep / "crops.mp4"),
        "int8_attention": bool((feats.get("recommended") or {}).get("int8_attention")),
        "sparse_attention": (feats.get("recommended") or {}).get("sparse_attention"),
    }
    if redraw:
        pp["face_mask"] = comfy.stage_input(keep / "mask.mp4")
    if crop.get("has_audio"):
        pp["audio_input"] = comfy.stage_input(keep / "audio.wav")
    await _ensure_backend(ctx)
    if await comfy.has_node(workflows.LTX_DECODE_NODE):
        pp["seamless_decode"] = True
    if pp["sparse_attention"] and not await comfy.has_node(workflows.CACHE_NODE):
        pp["sparse_attention"] = None  # älteres ComfyUI, etwa auf einem gemieteten Server
    graph = workflows.ltx_face_pass(entry, pp)
    comfy.set_loaded_model(_name(entry))

    def on_progress(frac: float, step: str) -> None:
        ctx.progress(0.10 + frac * 0.65, f"{stage} · {step}")

    t1 = time.time()
    outs = await comfy.run_workflow(graph, on_progress=on_progress, timeout=1800.0)
    if not outs:
        raise RuntimeError(t("ComfyUI lieferte keinen Ausschnitt zurück.", "ComfyUI returned no crop."))
    refined = keep / "crops_new.mp4"
    shutil.move(str(outs[0]), refined)
    for f in outs[1:]:
        Path(f).unlink(missing_ok=True)
    model_s = round(time.time() - t1, 1)
    ctx.progress(0.80, f"{stage} · " + t("setzt das Gesicht ein", "placing the face"))
    out = cleanup.expect(config.ASSET_DIR / f"{uuid.uuid4().hex[:12]}_nvai_face.mp4")
    t2 = time.time()
    paste = await _run("paste", source, refined, keep / "track.json", out, "--region", region,
                       "--smoothing", 0 if redraw else 1 if region == "mouth" else 2,
                       "--opacity", "1.0" if region == "mouth" else "auto", "--no-chroma-gain",
                       *(["--match-lips"] if redraw else []), "--audio", _path_of(src), tool=PASS_TOOLS)
    for name in ("audio.wav", "crops.mp4", "mask.mp4"):   # der Originalausschnitt lässt sich jederzeit neu schneiden
        (keep / name).unlink(missing_ok=True)
    meta_src = src.meta or {}
    fps = float(crop["fps"])
    asset = db.create_asset(
        kind="video", filename=out.name, job_id=job.id, prompt=src.prompt or "", model_id=entry["id"],
        meta={"source_asset_id": src.id, "model_name": _name(entry), "seed": seed, **_badge_meta(p),
              **_keep_timing(meta_src),
              "width": int(meta_src.get("width") or crop.get("width") or 0) or None,
              "height": int(meta_src.get("height") or crop.get("height") or 0) or None,
              "fps": fps, "frames": crop["frames"], "duration_s": round(crop["frames"] / max(1.0, fps), 3),
              "face_fix": {"method": "video", "region": region, "face_px": crop["face_px"],
                           "crop_size": crop["crop_size"], "factor": crop["factor"], "redraw": redraw,
                           "speaks": crop.get("speaks"), "lips": paste.get("lips"),
                           "sigmas": workflows.LTX25_SIGMAS_1 if redraw else workflows.FACE_PASS_SIGMAS,
                           "opacity": paste.get("opacity"), "sound": bool(crop.get("has_audio")),
                           "kept": str(keep), "seconds": {"crop": crop_s, "model": model_s,
                                                          "paste": round(time.time() - t2, 1)}}})
    _next_to_source(asset.id, src, p)
    return [asset.id]


@register("face_fix")
async def _face_fix(job: Job, ctx: JobContext) -> list[str]:
    p = job.params
    src = db.get_asset(p.get("asset_id", ""))
    if p.get("method") == "video":
        if src is None or not _path_of(src).exists():
            raise RuntimeError(t("Video nicht gefunden.", "Video not found."))
        try:
            return await _face_pass(job, ctx, src)
        except BaseException:
            # Ausschnitte eines gescheiterten oder abgebrochenen Durchgangs braucht niemand mehr
            shutil.rmtree(config.DATA_DIR / "face_pass" / job.id, ignore_errors=True)
            raise
    ref = db.get_asset(p.get("reference_asset_id", ""))
    if src is None or not _path_of(src).exists():
        raise RuntimeError(t("Bild oder Video nicht gefunden.", "Image or video not found."))
    if ref is None or not _path_of(ref).exists() or comfy.kind_for(_path_of(ref)) != "image":
        raise RuntimeError(t("Originalfoto fehlt: ein Foto der Person als Vorlage wählen.",
                             "The original photo is missing: choose a photo of the person as the reference."))
    video = _is_video(src)
    await _ensure_opencv(ctx)
    seed = int(p["seed"]) if p.get("seed") is not None else random.randint(0, 2 ** 31 - 1)
    tmp = Path(tempfile.mkdtemp(prefix="nvai_face_", dir=config.DATA_DIR))
    try:
        ctx.progress(0.05, t("sucht das Gesicht", "finding the face"))
        if video:
            source = master_path(src) or _path_of(src)
            key = tmp / "key.png"
            # Ohne vorgegebene Zeit sucht face_tools ein Bild mit offenen Augen, wenn sie bei 0,5 s zu sind (seit 1.12.4)
            fixed = p.get("key_seconds") is not None
            key_info = await _run("frame", source, float(p["key_seconds"] if fixed else KEY_SECONDS), WORK_WIDTH, key,
                                  *([] if fixed else ["open-eyes"]))
        else:
            key, key_info = _path_of(src), {}
        faces = (await _run("detect", key))["faces"]
        person = False
        if not video:
            # Kleine Gesichter (seit 1.9.5): YuNet findet sie auch unter 40 px; unter PERSON_BELOW Augenabstand geht es
            # über die ganze Person statt über den Kopfausschnitt (der saß schief, deshalb lehnte 1.9.1–1.9.4 ab)
            yu = (await _run("image-faces", key)).get("faces") or []
            pick = None
            if faces:
                f0 = faces[pick_face(faces, p)]
                cx, cy = f0["x"] + f0["w"] / 2, f0["y"] + f0["h"] / 2
                pick = next((y for y in yu if y["x"] <= cx <= y["x"] + y["w"] and y["y"] <= cy <= y["y"] + y["h"]), None)
            elif yu:
                pick = yu[pick_face(yu, p)]
            if pick is not None and float(pick["eyes"]) < PERSON_BELOW:
                person = True
                faces = [{k: pick[k] for k in ("x", "y", "w", "h")}]
        if not faces:
            raise RuntimeError(t("Kein Gesicht gefunden (frontal, ab rund 40 px Höhe).",
                                 "No face found (frontal, about 40 px tall or more)."))
        face = faces[pick_face(faces, p)] if not person else faces[0]
        crop, soft = tmp / "crop.png", tmp / "soft.png"
        if person:
            work = (await _run("prepare-person", key, json.dumps(face), crop))["work"]
        else:
            await _run("prepare", key, json.dumps(face), crop, soft)

        entry = _restore_model({"model_id": p.get("model_id")})
        await _ensure_backend(ctx)
        # Erste Referenz: der weiche Kopfausschnitt, im Personen-Weg der Personenausschnitt (dort gibt es kein soft.png;
        # 1.9.5-Test: stage_input(soft) vor der Weiche brach mit FileNotFoundError ab)
        pp: dict[str, Any] = {"prompt": PROMPT, "negative_prompt": "",
                              "reference_images": [comfy.stage_input(crop if person else soft),
                                                   comfy.stage_input(_path_of(ref))],
                              "width": 1024, "height": 1024, "batch_size": 1, "seed": seed,
                              "reference_megapixels": 1.0, "upsample_prompt": False}
        if person:
            pp.update({"prompt": PERSON_PROMPT, "width": int(work[0]), "height": int(work[1]),
                       "reference_megapixels": 1.3})
        if p["drawn"] if p.get("drawn") is not None else is_drawn(ref) or is_drawn(src):
            pp["prompt"] = pp["prompt"].replace(PHOTO_LOOK, DRAWN_LOOK)
        comfy.set_loaded_model(_name(entry))
        stage = t("Gesicht nachrechnen", "Recomputing the face")

        async def draw(low: float, high: float, step: str = "") -> tuple[list[Path], float]:
            """Ein FLUX-Lauf mit pp; Fortschritt von low bis high."""
            graph, _ = workflows.build(entry, pp)

            def on_progress(frac: float, at: str) -> None:
                ctx.progress(low + frac * (high - low), " · ".join(v for v in (stage, step, at) if v))

            began = time.time()
            made = await comfy.run_workflow(graph, on_progress=on_progress, timeout=900.0)
            if not made:
                raise RuntimeError(t("ComfyUI lieferte kein Bild zurück.", "ComfyUI returned no image."))
            return made, round(time.time() - began, 1)

        outs, flux_s = await draw(0.10, 0.45 if video else 0.90)
        base = {"source_asset_id": src.id, "reference_asset_id": ref.id, "model_name": _name(entry), "seed": seed,
                **_badge_meta(p)}
        if not video:
            out = cleanup.expect(config.ASSET_DIR / f"{uuid.uuid4().hex[:12]}_nvai_face.png")
            info = await _run("composite-person" if person else "composite", key, outs[0], crop, json.dumps(face), out)
            for f in outs:
                Path(f).unlink(missing_ok=True)
            asset = db.create_asset(kind="image", filename=out.name, job_id=job.id, prompt=src.prompt or "",
                                    model_id=entry["id"],
                                    meta={**base, "face_fix": {"face": face, "faces_found": len(faces), "align": info,
                                                               "seconds": flux_s}})
            _next_to_source(asset.id, src, p)
            return [asset.id]
        keyfix = tmp / "key_fix.png"
        info = await _run("composite", key, outs[0], crop, json.dumps(face), keyfix)
        for f in outs:
            Path(f).unlink(missing_ok=True)
        keys = [[str(key), str(keyfix), face]]
        ctx.progress(0.46, f"{stage} · " + t("verfolgt das Gesicht durch den Clip", "following the face through the clip"))
        weak, lost = None, []
        while len(keys) <= MORE_KEYS:
            # Ein weiteres Schlüsselbild, wo das Gesicht nicht mehr gut passt; ohne spürbaren Gewinn ist Schluss
            plan = await _run("more-keys", source, json.dumps(keys), json.dumps(lost))
            if weak is not None and plan["weak"] > weak - 0.35 * float(key_info.get("fps") or 24):
                break
            weak, spot = plan["weak"], None
            for at in plan["at"]:
                more = tmp / f"key{len(keys)}_{at['frame']}.png"
                await _run("frame", source, at["seconds"], WORK_WIDTH, more)
                near = [f for f in (await _run("detect", more))["faces"] if 0.6 <= f["w"] / at["w"] <= 1.6
                        and abs(f["x"] + f["w"] / 2 - at["x"]) + abs(f["y"] + f["h"] / 2 - at["y"]) < 0.6 * at["w"]]
                if near:
                    spot = (more, near[0])
                    break
            if spot is None:
                if not plan["at"]:
                    break
                lost.append(plan["at"][0]["frame"])   # in dieser Strecke findet sich kein Gesicht (abgewandt)
                weak = None
                continue
            await _run("prepare", spot[0], json.dumps(spot[1]), crop, soft)
            pp["reference_images"] = [comfy.stage_input(soft), pp["reference_images"][1]]
            step = 0.12 * (len(keys) - 1)
            outs, took = await draw(0.48 + step, 0.58 + step, t(f"Stelle {len(keys) + 1} im Clip", f"place {len(keys) + 1} in the clip"))
            flux_s = round(flux_s + took, 1)
            fixed_png = spot[0].with_name(spot[0].stem + "_fix.png")
            await _run("composite", spot[0], outs[0], crop, json.dumps(spot[1]), fixed_png)
            for f in outs:
                Path(f).unlink(missing_ok=True)
            keys.append([str(spot[0]), str(fixed_png), spot[1]])
        ctx.progress(0.84, f"{stage} · " + t("legt das Gesicht auf jedes Bild", "placing the face on every frame"))
        out = cleanup.expect(config.ASSET_DIR / f"{uuid.uuid4().hex[:12]}_nvai_face.mp4")
        t1 = time.time()
        vinfo = await _run("video", source, json.dumps(keys), out)
        asset = db.create_asset(
            kind="video", filename=out.name, job_id=job.id, prompt=src.prompt or "", model_id=entry["id"],
            meta={**base, **_keep_timing(src.meta or {}), "width": vinfo["width"], "height": vinfo["height"], "fps": vinfo["fps"],
                  "frames": vinfo["frames"], "duration_s": round(vinfo["frames"] / max(1.0, vinfo["fps"]), 3),
                  "face_fix": {"face": face, "faces_found": len(faces), "align": info, "key": key_info,
                               "key_frame": vinfo["key_frame"], "keys": vinfo["keys"], "track_misses": vinfo["track_misses"],
                               "faded_frames": vinfo.get("faded_frames", 0), "lid_frames": vinfo.get("lid_frames", 0),
                               "seconds": {"flux": flux_s, "video": round(time.time() - t1, 1)}}})
        _next_to_source(asset.id, src, p)
        return [asset.id]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
