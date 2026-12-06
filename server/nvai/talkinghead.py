"""Sprechendes Foto (seit 1.8.0): TalkingHead von Ampixa (Apache-2.0, eine destillierte Fassung von Ditto mit dem
Renderer von LivePortrait, MIT) über audio.cpp (Apache-2.0) bewegt ein Porträt passend zu einer Sprachaufnahme: Lippen,
Kopf, Blinzeln. Das Gesicht wird in das Originalfoto zurückgesetzt, Ausgabe 25 fps mit dem Ton der Aufnahme.

Rechnet auf jeder Karte über Vulkan (audio.cpp kommt auf NVIDIA bei Bedarf nach, engine.ensure("audio")), auf dem
Prozessor sehr langsam. Kein ComfyUI, kein PyTorch. DITTO (ebenfalls in audio.cpp) bleibt draußen: Es braucht
InsightFace, dessen Modelle nur für die Forschung freigegeben sind.

Gemessen auf einer RTX 5060 Ti über Vulkan, Foto 1920 × 1088 (samt Laden): 7,8 s deutsche Sprache „Genau“ (full) 42 s,
„Schnell“ (realtime) 17 s; 5,0 s Englisch 24 / 12 s; MP4 und verlustfreie Kopie danach rund 6 s je 5 s."""
from __future__ import annotations

import asyncio
import math
import shutil
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from . import audiocpp, config, workflows
from .i18n import t

MODEL_ID = "talkinghead-ampixa"
REPO = "audio-cpp/TalkingHead-GGUF"
REV = "fbf257f22b6d3ea3715eb1ba75a66b9ec255341e"
TARGET = "audiocpp/TalkingHead-GGUF"
FULL, FAST = "talkinghead-full-f16.gguf", "talkinghead-realtime-f16.gguf"
FPS = 25
MAX_SECONDS = 30          # Rohbilder liegen bis zum Kodieren auf der Platte (1080p: 6,3 MB je Bild)
MAX_PIXELS = 1920 * 1088  # größere Fotos werden verkleinert; das Gesicht rechnet TalkingHead ohnehin in 512 × 512
EMOTIONS = ("neutral", "happy", "sad", "angry", "surprise", "fear", "disgust", "contempt")
WORKFLOW = "audiocpp_talkinghead"

TESTED = ("Gemessen (RTX 5060 Ti, Vulkan, Foto 1920 × 1088, samt Laden): 7,8 s Sprache „Genau“ 42 s, „Schnell“ 17 s; "
          "danach MP4 und verlustfreie Kopie rund 6 s je 5 s")
TESTED_EN = ("Measured (RTX 5060 Ti, Vulkan, photo 1920 × 1088, loading included): 7.8 s of speech \"exact\" 42 s, "
             "\"fast\" 17 s; then the MP4 and the lossless copy about 6 s per 5 s")

ENTRY: dict[str, Any] = {
    "id": MODEL_ID,
    "name": "TalkingHead (sprechendes Foto)",
    "kind": "talking_photo",
    "family": "talkinghead",
    "workflow": WORKFLOW,
    "files": [
        {"repo": REPO, "revision": REV, "file": FULL, "target": TARGET},
        # „Schnell“: kleinerer Renderer mit reduzierter Verzerrung, rund 2,5-mal so schnell
        {"repo": REPO, "revision": REV, "file": FAST, "target": TARGET, "optional": "fast"},
    ],
    "size_gb": 0.44,
    "vram_gb": 2,
    "license": "Apache-2.0",
    "commercial_ok": True,
    "best_for": "Ein Foto spricht: Lippen, Kopf und Blinzeln passend zu einer Sprachaufnahme",
    "description": (
        "TalkingHead von Ampixa (November 2026) ist eine destillierte Fassung von Ditto (Ant Group) mit dem Renderer "
        "von LivePortrait: Aus einem Porträt und einer Sprachaufnahme entsteht ein Video, in dem die Person spricht, "
        "mit Lippen, leichter Kopfbewegung und Blinzeln. Das Gesicht wird in das Originalfoto zurückgesetzt, Ausgabe "
        "25 Bilder je Sekunde mit dem Ton der Aufnahme. Es erzeugt keine Sprache: Die Stimme kommt aus einer Aufnahme "
        "oder vorher von der Sprecherstimme.\n\n"
        "Rechnet über audio.cpp und Vulkan auf jeder Karte, ohne ComfyUI. Am besten ist ein Foto von vorn mit "
        "geschlossenem Mund; trainiert ist es auf Englisch und Nepali, bei anderen Sprachen das Ergebnis ansehen."
        "\n\n" + TESTED + "."
    ),
    "pros": ["Klein (0,4 GB) und schnell, läuft auf jeder Karte über Vulkan", "Das Originalfoto bleibt, nur das "
             "Gesicht bewegt sich", "Apache-2.0, kommerziell nutzbar"],
    "cons": ["Nur ein Gesicht, von vorn, Mund geschlossen", "Trainiert auf Englisch und Nepali",
             "Höchstens 30 s je Auftrag"],
    "features": {"max_seconds": MAX_SECONDS, "fps": FPS, "emotions": list(EMOTIONS), "quality": ["full", "fast"],
                 "recommended": {"quality": "full"}, "tested": TESTED},
}
MODELS: list[dict[str, Any]] = [ENTRY]

EN: dict[str, dict[str, Any]] = {
    MODEL_ID: {
        "name": "TalkingHead (talking photo)",
        "best_for": "A photo speaks: lips, head and blinking matching a speech recording",
        "description": (
            "TalkingHead by Ampixa (November 2026) is a distilled version of Ditto (Ant Group) with the LivePortrait "
            "renderer: from a portrait and a speech recording it makes a video in which the person speaks, with lips, "
            "a slight head movement and blinking. The face is put back into the original photo, output at 25 frames "
            "per second with the sound of the recording. It does not make speech: the voice comes from a recording "
            "or first from the narrator voice.\n\n"
            "Runs through audio.cpp and Vulkan on any card, without ComfyUI. A photo from the front with the mouth "
            "closed works best; it was trained on English and Nepali, with other languages check the result."
            "\n\n" + TESTED_EN + "."
        ),
        "pros": ["Small (0.4 GB) and fast, runs on any card through Vulkan",
                 "The original photo stays, only the face moves", "Apache-2.0, usable commercially"],
        "cons": ["One face, from the front, mouth closed", "Trained on English and Nepali", "At most 30 s per job"],
        "features": {"tested": TESTED_EN},
    },
}


def model_file(entry: dict[str, Any], fast: bool) -> Path:
    """GGUF der gewählten Fassung; „Schnell“ fällt auf „Genau“ zurück, wenn die Datei fehlt."""
    files = {f["file"]: config.COMFY_MODEL_DIR / f["target"] / workflows.file_name(f) for f in entry["files"]}
    fast_path = files.get(FAST)
    if fast and fast_path is not None and fast_path.exists():
        return fast_path
    return files[FULL]


def audiocpp_ready() -> bool:
    """audio.cpp da und neu genug: TalkingHead gibt es ab 0.9.7 (dort liegt model_specs/talkinghead.json bei)."""
    exe = audiocpp.exe()
    return exe.exists() and (exe.parent / "model_specs" / "talkinghead.json").exists()


async def ensure_audiocpp(on_progress: Callable[[float, str], None]) -> None:
    """audio.cpp bei Bedarf laden (NVIDIA-Installationen haben es nicht) oder auf 0.9.7 erneuern (ältere Fassung)."""
    from . import engine
    if audiocpp_ready():
        return
    # Sieht audio.cpp keine Karte (beim Einrichten festgestellt), gleich mit klarer Meldung statt zweier Downloads
    if engine.load().get("audio_no_card"):
        raise RuntimeError(t("audio.cpp sieht auf diesem Rechner keine Grafikkarte über Vulkan; das sprechende Foto "
                             "braucht eine (Grafiktreiber aktualisieren).",
                             "audio.cpp sees no graphics card through Vulkan on this computer; the talking photo "
                             "needs one (update the graphics driver)."))
    on_progress(0.02, t("lädt audio.cpp (88 MB, einmalig)", "downloading audio.cpp (88 MB, once)"))
    # Über die Download-Aufgabe der Engines (seit 1.8.1): vorher rief das engine.install direkt auf, und die Anzeige
    # „Lädt …“ blieb bis zum Neustart stehen; eine ältere Fassung ersetzt sie genauso
    await engine.ensure("audio", ready=audiocpp_ready)
    if not audiocpp_ready():
        raise RuntimeError(t("audio.cpp ließ sich nicht einrichten (TalkingHead braucht 0.9.7 oder neuer).",
                             "audio.cpp could not be set up (TalkingHead needs 0.9.7 or later)."))


def photo_readable(path: Path) -> bool:
    """Liest sich das Foto? PNG, JPEG und WebP über den Dateikopf (imagesize); BMP, GIF und TIFF liest das Werkzeug
    (Pillow). Seit 1.8.1 vor der Stimme geprüft: vorher kamen Videos und HEIC durch und scheiterten erst danach."""
    from . import imagesize
    return imagesize.size(path) is not None or path.suffix.lower() in (".bmp", ".gif", ".tif", ".tiff")


def unreadable_photo() -> str:
    return t("Das Foto lässt sich nicht lesen: bitte ein Bild als PNG, JPEG oder WebP.",
             "The photo cannot be read: please use an image as PNG, JPEG or WebP.")


async def run(entry: dict[str, Any], image: Path, audio: Path, p: dict[str, Any],
              on_progress: Callable[[float, str], None]) -> tuple[Path, Path | None, dict[str, Any]]:
    """Foto und Aufnahme zu MP4 (und verlustfreier Kopie). Fortschritt aus der Zahl der geschriebenen Bilder."""
    from . import db
    work = config.DATA_DIR / "tmp" / "talkinghead" / uuid.uuid4().hex[:10]
    frames_dir = work / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    try:
        photo = work / "portrait.png"
        size = await asyncio.to_thread(audiocpp._tool, "portrait", str(image), str(photo), str(MAX_PIXELS))
        w, h = int(size["width"]), int(size["height"])
        wav = work / "speech.wav"
        got = await asyncio.to_thread(audiocpp._tool, "to-wav", str(audio), str(wav), str(MAX_SECONDS))
        seconds = float(got.get("seconds") or 0)
        # Länger als 30 s: TalkingHead nimmt den Anfang; seit 1.8.1 sagt das der Fortschritt und meta (cut_from_s)
        source_s = float(got.get("source_seconds") or seconds)
        cut = source_s > MAX_SECONDS + 0.05
        if cut:
            on_progress(0.1, t(f"Aufnahme {source_s:.0f} s: TalkingHead nimmt die ersten {MAX_SECONDS} s",
                               f"recording {source_s:.0f} s: TalkingHead takes the first {MAX_SECONDS} s"))
        if seconds < 0.5:
            raise RuntimeError(t("Die Aufnahme ist kürzer als eine halbe Sekunde oder hat keinen Ton.",
                                 "The recording is shorter than half a second or has no sound."))
        expected = max(1, math.ceil(seconds * FPS))
        need = expected * w * h * 3 + (512 << 20)
        free = shutil.disk_usage(work).free
        if free < need:
            raise RuntimeError(t(f"Zu wenig freier Platz für die Zwischenbilder: {need / 2**30:.1f} GB nötig, "
                                 f"{free / 2**30:.1f} GB frei.",
                                 f"Not enough free space for the intermediate frames: {need / 2**30:.1f} GB needed, "
                                 f"{free / 2**30:.1f} GB free."))
        fast = p.get("quality") == "fast"
        gguf = model_file(entry, fast)
        seed = int(p["seed"]) if p.get("seed") is not None else 42
        args = [str(audiocpp.exe()), "--family", "talkinghead", "--task", "gen", "--backend", "vulkan",
                "--model", str(gguf), "--audio", str(wav), "--request-option", f"reference_image_file={photo}",
                "--request-option", f"seed={seed}", "--out-dir", str(frames_dir), "--log"]
        emotion = str(p.get("emotion") or "")
        if emotion in EMOTIONS:
            args += ["--request-option", f"emotion={emotion}"]
        if p.get("head_motion") is not None:
            args += ["--request-option", f"head_motion={float(p['head_motion']):g}"]
        if p.get("gestures"):
            args += ["--request-option", "gestures=auto"]
        label = t("bewegt das Gesicht (Vulkan)", "animating the face (Vulkan)")
        stop = asyncio.Event()

        async def watch() -> None:  # TalkingHead meldet keinen Fortschritt: geschriebene Bilder zählen
            while not stop.is_set():
                n = sum(1 for _ in frames_dir.glob("*.rgb"))
                on_progress(0.12 + 0.68 * min(1.0, n / expected), label)
                try:
                    await asyncio.wait_for(stop.wait(), 1.0)
                except asyncio.TimeoutError:
                    pass

        watcher = asyncio.create_task(watch())
        t0 = time.monotonic()
        try:
            rc, tail = await audiocpp._run(args, entry, label, lambda _f, _s: None,
                                           lambda: shutil.rmtree(work, ignore_errors=True), set())
        finally:
            stop.set()
            await watcher
        gen_s = round(time.monotonic() - t0, 1)
        n = sum(1 for _ in frames_dir.glob("*.rgb"))
        if rc != 0 or n == 0:
            raise audiocpp._failed(tail)
        on_progress(0.82, t("speichert das Video", "saving the video"))
        base = db.new_id("talk")
        mp4 = config.ASSET_DIR / f"{base}.mp4"
        master = config.ASSET_DIR / f"{base}_master.mkv"
        try:
            # Abbrechbar (seit 1.8.1): Mit to_thread schrieb das Werkzeug nach einem Abbruch weiter, während finally die
            # Einzelbilder unter ihm löschte; halbe Videos (bis 1,2 GB) blieben ohne Asset im Ordner
            out = await audiocpp.tool_async("rgb-video", str(frames_dir), str(w), str(h), str(FPS), str(audio),
                                            str(mp4), str(master), "12")
        except BaseException:
            mp4.unlink(missing_ok=True)
            master.unlink(missing_ok=True)
            raise
        meta = {
            "engine": "audio.cpp (Vulkan)", "width": out["width"], "height": out["height"], "fps": FPS,
            "frames": out["frames"], "duration_s": out["seconds"], "audio": True,
            "seed": seed,  # seit 1.8.1 auch oben: Verlauf, MCP und „Seed kopieren“ lesen ihn dort
            "talking_photo": {"quality": "fast" if gguf.name == FAST else "full", "emotion": emotion or None,
                              "head_motion": p.get("head_motion"), "gestures": bool(p.get("gestures")),
                              "seed": seed, "gen_s": gen_s,
                              "cut_from_s": round(source_s, 1) if cut else None},
        }
        if master.exists():
            meta["master"] = master.name
        return mp4, (master if master.exists() else None), meta
    finally:
        shutil.rmtree(work, ignore_errors=True)
