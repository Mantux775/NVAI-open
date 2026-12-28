"""LongCat-Video-Avatar 1.6 (Meituan, Gewichte MIT, seit 1.12.0): Ein Startbild spricht eine Aufnahme. Lippen, Zähne und
Mimik folgen dem Ton, Körper und Kamera dem Prompt; das Bild entsteht stückweise (93 Bilder, jedes weitere Stück setzt die
letzten 13 fort). An derselben Szene genauer als LTX-2.5 (25.12.2026), deshalb die Empfehlung fürs Sprechen im Video.
catalog.py, catalog_en.py, workflows.py und hardware.py holen Eintrag, Texte und Builder von hier, wie bei kandinsky6.py; die
ComfyUI-Knoten kommen bei Bedarf von GitHub (nodepacks.ensure_longcat, longcat_node.py).

Das Modell kennt nur Sprache: Ohne Aufnahme rechnet es nicht (features.needs_sound), und Musik unter der Stimme hält den
Mund an. Gerechnet wird mit 24 Bildern je Sekunde wie überall in NVAI-open; das Modell ist auf 25 trainiert, der Knoten
rechnet die Tonmerkmale dafür um.
"""
from __future__ import annotations

import math
import re
from typing import Any

from .i18n import t

MODEL = "longcat-avatar-1.6-int8"
FAMILY = WORKFLOW = "longcat_avatar"  # „longcat“ ist das Bildmodell LongCat-Image
REPO = "PedroMarinhoDev/LongCat-Video-Avatar-1.6-ComfyUI"
FPS = 24
MIN_FRAMES, MAX_FRAMES = 25, 481  # 481 = 20 s (schemas.GenerateVideoRequest.frames)
PIECE, CARRY = 93, 13  # Bilder je Stück im Training, davon ab dem zweiten so viele übernommen (longcat_node.py)
SHORTEST, LONGEST = 57, 105  # so kurz und so lang rechnet der Knoten ein Stück
STEPS, CFG = 8, 1.0
# Der Mund kam zu früh (25.12.2026, drei Clips gegen den Mund der echten Aufnahme desselben Satzes): 80 ms bei 25 Bildern je
# Sekunde, 120 ms bei 24. So viel später hört das Modell den Ton; im Video bleibt er, wo er ist.
LIP_DELAY_MS = 100
# Anlauf (28.12.2026): Aus dem Startbild mit geschlossenem Mund kam er erst nach acht Bildern in Gang, vom ersten Wort sah man
# nichts. Das Modell bekommt deshalb so viele Bilder Stille vor das erste Wort; im Clip fehlen sie (longcat_node.py). Fängt die
# Aufnahme selbst mit Stille an, zählt die mit. Mit zwölf Bildern begann der Clip bei beiden Testpersonen mitten im Blinzeln
LEAD = 8
SPARK_KEEP = 20.0  # Spark: so viel Prozent der Blöcke zählen genau, wie bei MiniMax H3 und LTX-2.5

FILES: list[dict[str, Any]] = [
    {"repo": REPO, "file": "diffusion_models/longcat-video-avatar/longcat_video_avatar_1.6_int8_convrot.safetensors",
     "target": "diffusion_models"},
    {"repo": REPO, "file": "loras/longcat-video-avatar/longcat_video_avatar_1.6_dmd_lora_bf16.safetensors", "target": "loras"},
    {"repo": REPO, "file": "loras/longcat-video-avatar/longcat_video_avatar_1.6_opsd_lora_bf16.safetensors", "target": "loras"},
    {"repo": REPO, "file": "audio_encoders/whisper_large_v3_encoder_fp16.safetensors", "target": "audio_encoders"},
    {"repo": "Comfy-Org/LongCat-Video-Avatar", "file": "text_encoders/umt5_xxl_int8_convrot.safetensors",
     "target": "text_encoders"},
    {"repo": "Comfy-Org/Wan_2.1_ComfyUI_repackaged", "file": "split_files/vae/wan_2.1_vae.safetensors", "target": "vae"},
]

SIZES = [
    {"label": "1280 × 704 — 16:9", "w": 1280, "h": 704},
    {"label": "704 × 1280 — 9:16, hochkant", "w": 704, "h": 1280},
    {"label": "960 × 960 — 1:1", "w": 960, "h": 960},
    {"label": "832 × 480 — 16:9, schneller, weicher", "w": 832, "h": 480},
    {"label": "480 × 832 — 9:16, schneller, weicher", "w": 480, "h": 832},
]
SIZE_LABELS = {
    SIZES[1]["label"]: "704 × 1280 — 9:16, portrait",
    SIZES[3]["label"]: "832 × 480 — 16:9, faster, softer",
    SIZES[4]["label"]: "480 × 832 — 9:16, faster, softer",
}

PROMPT_HINT = (
    "Beschreiben, wer spricht und wie: Haltung, Gestik, Blick, Licht, Kamera („talking calmly, small gestures, eyes on the "
    "camera, the camera holds still“). Was gesagt wird, kommt aus der Aufnahme und gehört nicht in den Prompt: Zitierte Sätze "
    "malt das Modell als Untertitel ins Bild, NVAI-open nimmt sie deshalb heraus. Die Aufnahme ohne Musik darunter.")
PROMPT_HINT_EN = (
    "Describe who speaks and how: posture, gestures, gaze, light, camera (“talking calmly, small gestures, eyes on the "
    "camera, the camera holds still”). What is said comes from the recording and does not belong in the prompt: the model paints "
    "quoted lines into the picture as subtitles, so NVAI-open takes them out. Use a recording without music underneath.")
PLACEHOLDER = (
    "A woman in a green cardigan sits at a wooden desk by a window and talks to the camera in a calm, friendly way. She "
    "gestures lightly with one hand and looks into the camera. Soft daylight, a softly blurred living room behind her. "
    "The camera holds still.")

# Der Prompt, wenn sonst keiner dasteht (Oberfläche: „Im Video sprechen lassen“)
SPEAKING = ("The person looks into the camera and talks in a calm, natural way, with small movements of the head and hands. "
            "The camera holds still.")

FEATURES: dict[str, Any] = {
    "start_image": "required", "audio_input": True, "needs_sound": True, "speaking_prompt": SPEAKING,
    "fps": FPS, "max_seconds": 20,
    "default_frames": 121, "min_frames": MIN_FRAMES, "max_frames": MAX_FRAMES, "frame_step": 1, "frame_rule": "n",
    "distilled": {"steps": STEPS, "fixed": True}, "negative_prompt": False,
    "int8_attention": True, "min_compute": {"int8_attention": 7.5, "spark-attn": 8.0},
    "sparse_attention": ["spark-attn"],  # ComfyUI ab 0.50 (registry.features_for)
    "recommended": {"size": [1280, 704], "seconds": 5, "int8_attention": True, "sparse_attention": "spark-attn"},
    "sizes": SIZES, "prompt_hint": PROMPT_HINT, "placeholder": PLACEHOLDER,
}

_LICENSE = "MIT (ComfyUI-Knoten: GPL-3.0)"
_LICENSE_EN = "MIT (ComfyUI nodes: GPL-3.0)"
MODELS: list[dict[str, Any]] = [{
    "id": MODEL, "name": "LongCat-Video-Avatar 1.6 (INT8, spricht deine Aufnahme)", "kind": "video", "family": FAMILY,
    "workflow": WORKFLOW, "files": FILES, "size_gb": 26.52, "model_gb": 15.97, "vram_gb": 14, "license": _LICENSE,
    "commercial_ok": True,
    "best_for": "Eine Person im Bild spricht eine Aufnahme: Lippen, Zähne und Mimik folgen dem Ton",
    "description": (
        "Meituan, MIT. Ein Startbild und eine Aufnahme ergeben ein Video, in dem die Person genau das sagt. Aus einer eigenen "
        "Aufnahme, einem Satz der Sprecherstimme oder einem Dialog aus dem Studio; die Sprache ist egal.\n\n"
        "Verglichen mit LTX-2.5 an derselben Szene und derselben Aufnahme (704 × 1280, 4,8 s): Zähne und Lippen bleiben klar, wo "
        "LTX-2.5 sie verwischt, und der Mund bewegt sich fast wie der echte des Sprechers. Dafür rechnet es länger, auf einer RTX 5060 Ti rund 6,5 min für 4 s "
        "und 10,5 min für 6 s in 1280 × 704, und die Person blinzelt öfter als ein echter Mensch.\n\n"
        "Für alles ohne gesprochenen Satz ist LTX-2.5 die bessere Wahl: LongCat macht keinen eigenen Ton und braucht immer ein "
        "Startbild und eine Aufnahme."),
    "pros": ["Lippen und Zähne folgen der Aufnahme am genauesten", "Jede Sprache, eigene Stimme oder Sprecherstimme",
             "Bis 20 s am Stück", "Gewichte unter MIT"],
    "cons": ["Langsam: 6 s in 1280 × 704 rund 10,5 min auf einer RTX 5060 Ti", "Braucht Startbild und Aufnahme",
             "Musik unter der Stimme stört die Lippen", "Blinzelt öfter als ein echter Mensch", "26,5 GB Download"],
    "features": {**FEATURES, "tested": (
        "Gemessen auf einer RTX 4080 SUPER mit 32 GB (gemietet): 4,8 s in 704 × 1280 in 513 s, mit nur 16 GB davon in 519 s. RTX 5060 Ti mit 16 GB, ComfyUI 0.50 mit Spark: 4 s in 1280 × 704 in 389 s, 6 s in 618 s (Fassung 1.13.0 ohne Spark: 1203 s)")},
}]

EN: dict[str, dict[str, Any]] = {MODEL: {
    "name": "LongCat-Video-Avatar 1.6 (INT8, speaks your recording)",
    "best_for": "A person in the picture speaks a recording: lips, teeth and expression follow the sound",
    "description": (
        "Meituan, MIT. A start image and a recording become a video in which the person says exactly that. From your own "
        "recording, a line of the narrator voice or a dialogue in the Studio; the language does not matter.\n\n"
        "Compared with LTX-2.5 on the same scene and the same recording (704 × 1280, 4.8 s): teeth and lips stay clear where "
        "LTX-2.5 smears them, and the mouth moves almost like the real one of the speaker. It computes longer, though: on an RTX 5060 Ti about 6.5 min for 4 s "
        "and 10.5 min for 6 s at 1280 × 704, and the person blinks more often than a real one.\n\n"
        "For everything without a spoken line LTX-2.5 is the better choice: LongCat makes no sound of its own and always needs "
        "a start image and a recording."),
    "pros": ["Lips and teeth follow the recording most closely", "Any language, your own voice or the narrator voice",
             "Up to 20 s in one go", "Weights under MIT"],
    "cons": ["Slow: 6 s at 1280 × 704 take about 10.5 min on an RTX 5060 Ti", "Needs a start image and a recording",
             "Music under the voice disturbs the lips", "Blinks more often than a real person", "26.5 GB download"],
    "license": _LICENSE_EN,
    "features": {"prompt_hint": PROMPT_HINT_EN, "tested": (
        "Measured on a (rented) RTX 4080 SUPER with 32 GB: 4.8 s at 704 × 1280 in 513 s, with only 16 GB of it in 519 s. RTX 5060 Ti with 16 GB, ComfyUI 0.50 with Spark: 4 s at 1280 × 704 in 389 s, 6 s in 618 s (version 1.13.0 without Spark: 1203 s)")},
}}

# Zitate in allen Schreibweisen: "…", “…”, „…“, «…», »…«
_QUOTE = re.compile(r'\s*[:,]?\s*(?:"([^"]{2,})"|“([^”]{2,})”|„([^“”]{2,})[“”]|«([^»]{2,})»|»([^«]{2,})«)')
_TALKS = re.compile(r"\b(speak|spoke|talk|say|said|tell|told|ask|answer|repl(?:y|ies)|whisper|shout|explain|announc|narrat|"
                    r"recit|present|sprich|sprech|sagt|erzähl|redet)", re.IGNORECASE)


def prompt(text: str, said: str = "") -> str:
    """Der Prompt, wie ihn das Modell bekommt: ohne zitierte Sätze (es malt sie als erfundene Untertitel ins Bild, 25.12.2026)
    und mit einem Wort dafür, dass jemand spricht (laut Hersteller bewegt sich der Mund dann natürlicher). said = was in der
    Aufnahme gesagt wird: Das kommt auch ohne Anführungszeichen heraus; bleibt nichts übrig, gilt SPEAKING."""
    def drop(m: re.Match[str]) -> str:
        line = next((g for g in m.groups() if g), m.group(0)).rstrip()
        rest = m.string[m.end():].lstrip()
        return ". " if line[-1:] in ".!?…" and (not rest or rest[0].isupper()) else " "
    out = _QUOTE.sub(drop, text or "")
    words = re.findall(r"\w+", said)
    if len(words) > 1:
        out = re.sub(r"\s*[:,]?\s*\b" + r"\W+".join(map(re.escape, words)) + r"\b\s*[.!?…]*", drop, out, flags=re.IGNORECASE)
    out = re.sub(r"\s+(?=[,.])", "", re.sub(r"\s{2,}", " ", out)).strip()
    if not re.search(r"\w", out):
        return SPEAKING
    if not _TALKS.search(out):
        out = f"{out} The person is talking.".strip()
    return out


def frames_for(seconds: float | None, asked: int | None) -> int:
    """Bilder für eine Aufnahme dieser Länge: so lang wie der Ton, mit `asked` mindestens so lang (die Szene des Studios)."""
    need = math.ceil((seconds or 0.0) * FPS - 0.02 * FPS)  # 20 ms Überhang zählen nicht (wie ltx_frames_for_seconds)
    if need > MAX_FRAMES:
        raise RuntimeError(t(
            f"LongCat rechnet höchstens {MAX_FRAMES // FPS} s am Stück, die Aufnahme ist {seconds:.0f} s lang. Bitte in Sätze "
            "teilen und je Satz eine Szene rechnen, zum Beispiel im Studio.",
            f"LongCat computes at most {MAX_FRAMES // FPS} s in one go, the recording is {seconds:.0f} s long. Please split it "
            "into lines and compute one scene per line, for example in the Studio."))
    return min(MAX_FRAMES, max(MIN_FRAMES, need, int(asked or 0)))


def plan(frames: int) -> tuple[int, int]:
    """Stücke und Bilder je Stück, die der Knoten für diese Länge samt Anlauf rechnet (wie longcat_node._plan)."""
    need = max(1, frames - 3)
    n = 1 + math.ceil(max(0, need - LONGEST) / (LONGEST - CARRY))
    length = math.ceil((need + (n - 1) * CARRY) / n)
    return n, min(LONGEST, max(SHORTEST, math.ceil((length - 1) / 4) * 4 + 1))


def lead_frames(quiet_s: float = 0.0) -> int:
    """Anlauf vor dem ersten Wort in Bildern, wenn die Aufnahme mit `quiet_s` Sekunden Stille beginnt."""
    return max(0, LEAD - int((quiet_s or 0.0) * FPS))


def work(frames: float, scale: float, spark: bool = False) -> float:
    """Aufwand für die Schätzung (estimate.py) gegen die Referenz (hardware.MODEL_REF: zwei volle Stücke in 1280 × 720 ohne
    Spark). scale = Bildgröße gegen 1280 × 720. Je volles Stück gemessen auf der RTX 5060 Ti: 545 s in 1280 × 704 und 168 s in
    832 × 480, mit Spark 364 und 127 s. Die Attention wächst mit dem Quadrat der Tokens, und Spark kürzt genau sie."""
    n, length = plan(int(frames) + LEAD)
    tokens = scale * (length // 4 + 1) / (PIECE // 4 + 1)
    return n / 2 * (0.67 * tokens ** 1.32 if spark else tokens ** 1.45)


def prepare(p: dict[str, Any]) -> None:
    """Vor dem Lauf (jobs._txt2video): feste Bildrate, und was das Modell braucht, mit einer Meldung, die sagt, woher es kommt."""
    p["fps"], p["lead_in_s"] = FPS, None
    if p.get("lip_delay_ms") is None:
        p["lip_delay_ms"] = LIP_DELAY_MS
    if not (p.get("audio_asset_id") or p.get("audio_input")):
        raise RuntimeError(t(
            "LongCat bewegt den Mund zu einer Aufnahme und braucht deshalb einen Ton: bitte eine Aufnahme oder einen Satz der "
            "Sprecherstimme angeben. Bild und Stimme aus dem Text zugleich macht LTX-2.5.",
            "LongCat moves the mouth to a recording and therefore needs a sound: please give it a recording or a line of the "
            "narrator voice. LTX-2.5 makes picture and voice from the text at once."))
    if p.get("audio_asset_id"):
        from . import db, voices  # erst hier: der Katalog lädt dieses Modul, bevor die Datenbank steht
        p["spoken_words"] = voices.words(db.get_asset(p["audio_asset_id"]))


def build(entry: dict[str, Any], p: dict[str, Any]) -> tuple[dict[str, Any], int]:
    """Graph: Whisper-Merkmale der Aufnahme, UMT5 für den Prompt, der eigene Knoten für alle Stücke; ins MP4 kommt die Aufnahme
    selbst. Die verlustfreie Kopie hängt workflows.build an (add_master)."""
    from . import workflows as wfm  # erst hier: workflows importiert dieses Modul

    def node(kind: str, **inputs: Any) -> dict[str, Any]:
        return {"class_type": kind, "inputs": inputs}

    seed = wfm._seed(p)
    w, h = wfm.snap_size(p.get("width") or 1280, WORKFLOW), wfm.snap_size(p.get("height") or 704, WORKFLOW)
    frames = min(MAX_FRAMES, max(MIN_FRAMES, int(p.get("frames") or 121)))
    g: dict[str, Any] = {
        "1": node("LongCatAvatarModelLoader", unet_name=wfm._file_by_target(entry, "diffusion_models")),
        "2": node("CLIPLoader", clip_name=wfm._file_by_target(entry, "text_encoders"), type="wan", device="default"),
        "3": node("CLIPTextEncode", text=prompt(p["prompt"], p.get("spoken_words") or ""), clip=["2", 0]),
        "4": node("VAELoader", vae_name=wfm._file_by_target(entry, "vae")),
        "5": node("LoadImage", image=p["start_image"]),
        "6": node("LoadAudio", audio=p["audio_input"]),
        "7": node("AudioEncoderLoader", audio_encoder_name=wfm._file_by_target(entry, "audio_encoders")),
        "8": node("LongCatAvatarAudioEncode", audio_encoder=["7", 0], audio=["6", 0]),
    }
    lead = int(p.get("lead_frames") or 0)
    if lead:  # das Modell hört die Aufnahme mit Stille davor, ins MP4 kommt sie, wie sie ist
        g["6b"] = node("LoadAudio", audio=p["audio_lead_input"])
        g["8"]["inputs"]["audio"] = ["6b", 0]
    model: list[Any] = ["1", 0]
    if p.get("int8_attention"):
        g["1b"] = node("ModelAttentionBackend", model=model, attention="comfy kitchen attention")
        model = ["1b", 0]
    g["9"] = node("NVAILongCatAvatar", model=model, positive=["3", 0], vae=["4", 0], audio_features=["8", 0],
                  start_image=["5", 0], dmd_lora=wfm._file_by_target(entry, "loras", "_dmd_"),
                  opsd_lora=wfm._file_by_target(entry, "loras", "_opsd_"), seed=seed, width=w, height=h, frames=frames,
                  fps=float(FPS), lip_delay_ms=int(LIP_DELAY_MS if p.get("lip_delay_ms") is None else p["lip_delay_ms"]),
                  lead_frames=lead, keep_percent=SPARK_KEEP if p.get("sparse_attention") == "spark-attn" else 0.0)
    g["10"] = node("CreateVideo", images=["9", 0], fps=float(FPS), audio=["6", 0])
    crf = p.get("crf")
    g["11"] = node("SaveVideo", video=["10", 0], filename_prefix="nvai_video", format="mp4", **{
        "format.codec": "h264", "format.codec.encoding": "re-encode",
        "format.codec.encoding.crf": float(wfm.VIDEO_CRF if crf is None else crf)})
    return g, seed


# Rest 0: Bis 0,05 s darf der Take kürzer sein als seine Studio-Szene (workflows.frames_to_fill), dort steht das letzte Bild.
# Mit Rest 1 fragte eine 4-s-Szene 97 Bilder an, eines mehr als ein Stück hergibt, und rechnete doppelt so lange
FRAME_GRID = {WORKFLOW: (1, 0)}
BUILDERS = {WORKFLOW: build}
