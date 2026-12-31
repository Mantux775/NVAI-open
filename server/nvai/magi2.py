"""MAGI-2 (Sand.ai, seit 1.15.0): Video und Ton in einem Durchgang, aus Text oder einem Startbild. Eingebaut ist die Fassung
QTIP-1.5-Mix von Alissonerdx (113 GB). Von den 482 Mrd. Parametern rechnen je Token nur rund 27 Mrd.; die Experten kommen bei
jedem Schritt stückweise von der SSD auf die Karte. Deshalb passt das Modell in 16 GB, und deshalb rechnet es lange.
catalog.py, catalog_en.py, workflows.py, hardware.py und estimate.py holen Eintrag, Texte, Builder und Zeiten von hier; die
ComfyUI-Knoten kommen bei Bedarf von GitHub (nodepacks.ensure_magi2, magi2_node.py): Sie stehen unter derselben Lizenz wie das
Modell und gehören nicht ins Setup.

Zwei Stufen, beide in einem Auftrag: Das Modell rechnet klein mit 12,5 Bildern je Sekunde (896 × 512), der Refiner macht daraus
in einem Schritt 1920 × 1088 mit 25. Allein die Ausgabegröße entscheidet über den Weg (STAGES); einen Entwurf gibt es nicht, weil
der Refiner nur ein kleiner Teil der Zeit ist.
"""
from __future__ import annotations

import math
from typing import Any

from .i18n import t

MODEL = "magi2-qtip15-mix"
FAMILY = WORKFLOW = "magi2"
REPO = "Alissonerdx/MAGI-2-ComfyUI"
REVISION = "6de961c38d0fcadd2a81253718798c015e586cd1"
MIX = "qtip_15_mix_sharded"  # der Ordner, wie ihn der Knoten zur Auswahl stellt
FPS, STAGE_FPS = 25, 12.5
FRAME_STEP, FRAME_REST = 8, 2  # aus 4n+1 Bildern der ersten Stufe macht der Refiner 8n+2
MIN_FRAMES, DEFAULT_FRAMES, MAX_FRAMES = 50, 130, 202
STEPS, CFG = 8, 1.0

_ENCODER, _TOKENIZER = "qwen3.5_27b_w4a8_int.safetensors", "text_encoders/Qwen3.5-27B"
_QWEN = ("Qwen/Qwen3.5-27B", "81a287ca484a5e71148f5beb7f367bb5286d70f9")
_TURBO = ("sand-ai/MAGI-2-TurboVAED", "e71461270f40d2d3f0105961213ba959e06d668b")
_EAR = ("earlab/EAR_VAE", "5950873f1bca6d105fb873af8b68f43b05380093")
_WAN = ("Wan-AI/Wan2.2-TI2V-5B", "921dbaf3f1674a56f47e83fb80a34bac8a8f203e")
LORA = "magi2_dmd2_v3_4-6step_WIP_g0042.safetensors"
REFINER, ONE_STEP = "magi2_refiner_int8_convrot.safetensors", "magi2_refiner_distill_1step_lora.safetensors"


def _part(name: str, target: str, size: int, repo: str = REPO, revision: str = REVISION) -> dict[str, Any]:
    return {"repo": repo, "revision": revision, "file": name, "target": target, "size": size}


def _shards() -> list[dict[str, Any]]:
    """Die 41 Teile des Modells: die ersten drei und letzten zwei klein, sechs mit 3,7 GB, der Rest 2,9 GB"""
    def size(i: int) -> int:
        if i == 1:
            return 525632552
        if i in (2, 3, 40, 41):
            return 720403960 if i > 3 else 720403928
        if i in (4, 5, 6, 37, 38, 39):
            return 3718416564 if i > 6 else 3718416500
        return 2913110204 if i > 11 else 2913110140
    out = [_part(f"{MIX}/model-{i:05d}-of-00041.safetensors", f"diffusion_models/{MIX}", size(i)) for i in range(1, 42)]
    return out + [_part(f"{MIX}/{n}", f"diffusion_models/{MIX}", s) for n, s in (
        ("model.safetensors.index.json", 213622), ("audio_latent_stats.safetensors", 672), ("LICENSE", 25277), ("NOTICE", 10186))]


FILES: list[dict[str, Any]] = [
    *_shards(),
    _part(f"loras/{LORA}", "loras", 113280072),
    _part("magi2_refiner/" + REFINER, "diffusion_models/magi2_refiner", 7010257912),
    _part("loras/" + ONE_STEP, "loras", 1175492664),
    _part(_ENCODER, "text_encoders", 18253926187),
    *(_part(n, _TOKENIZER, s, *_QWEN) for n, s in (
        ("config.json", 4134), ("tokenizer.json", 12807982), ("tokenizer_config.json", 16710), ("vocab.json", 6722759),
        ("merges.txt", 3353259), ("chat_template.jinja", 7756), ("generation_config.json", 244),
        ("preprocessor_config.json", 390), ("video_preprocessor_config.json", 385))),
    *(_part(n, "vae/turbo_vae", s, *_TURBO) for n, s in (
        ("model.safetensors", 428501176), ("config.json", 700), ("LICENSE", 25277), ("NOTICE", 10186))),
    _part("config.json", "vae/ear_vae", 890, *_EAR),
    _part("config/model_config.json", "vae/ear_vae/config", 665, *_EAR),
    _part("pretrained_weight/ear_vae_44k.pyt", "vae/ear_vae/pretrained_weight", 591453838, *_EAR),
    _part("LICENSE", "vae/ear_vae", 11357, *_EAR),
    _part("Wan2.2_VAE.pth", "vae", 2818839170, *_WAN),
]

# Ausgabe -> erste Stufe. Der Refiner ist auf Seiten trainiert, die 15/7- und 17/8-mal so groß sind (896 × 512 -> 1920 × 1088).
# 640 × 352 -> 1360 × 752 ist fast doppelt so schnell, verzog aber feine Linien (Geländer, Fensterrahmen) und Ränder: nicht im Angebot
STAGES: dict[tuple[int, int], tuple[int, int]] = {
    (1920, 1088): (896, 512), (1088, 1920): (512, 896)}
SIZES = [
    {"label": "1920 × 1088 — 16:9, Full HD", "w": 1920, "h": 1088},
    {"label": "1088 × 1920 — 9:16, hochkant, Full HD", "w": 1088, "h": 1920},
]
SIZE_LABELS = {
    SIZES[1]["label"]: "1088 × 1920 — 9:16, portrait, Full HD",
}

PROMPT_HINT = (
    "In ganzen englischen Sätzen: zuerst Stil, Ort, Licht und Einstellung, dann die Handlung der Reihe nach, so viel, wie in die "
    "Länge passt, dann die Kamera, zuletzt der Ton. Gesprochenes wörtlich in Anführungszeichen (says \"…\"). Soll niemand reden "
    "und keine Musik spielen, ans Ende: No music or speech. Mit Startbild beschreiben, was ab dem Bild geschieht.")
PROMPT_HINT_EN = (
    "Whole English sentences: first style, place, light and framing, then the action in order, as much as fits the length, then "
    "the camera, the sound last. Spoken words literally in quotation marks (says \"…\"). If nobody should talk and no music play, "
    "end with: No music or speech. With a start image, describe what happens from the image on.")
PLACEHOLDER = (
    "Handheld 35mm documentary shot at blue hour in a rain-soaked alley with warm shop lights reflecting on the wet asphalt. A "
    "courier in a yellow jacket pushes a bicycle past a steaming noodle stall, slows down and glances back over her shoulder. The "
    "camera follows her at walking pace. Steady rain on metal awnings, the clicking freewheel of the bicycle, distant traffic. No "
    "music or speech.")

LICENSE = "MAGI Model Community License v1.0 (nur nicht kommerziell)"
LICENSE_EN = "MAGI Model Community License v1.0 (non-commercial only)"
WARNING = (
    "Nur für nicht kommerzielle Zwecke, und das gilt auch für die erzeugten Videos: Für Werbung, verkaufte Spiele oder Aufträge "
    "braucht es eine eigene schriftliche Lizenz von Sand.ai (opensource@sand.ai). Echte Personen nur mit ihrer Zustimmung, keine "
    "pornografischen Inhalte, und die Ergebnisse dürfen keine anderen KI-Modelle trainieren.")
WARNING_EN = (
    "For non-commercial use only, and that includes the videos it makes: advertising, games you sell or client work need a "
    "separate written license from Sand.ai (opensource@sand.ai). Real people only with their consent, no pornographic content, and "
    "the results must not train other AI models.")

FEATURES: dict[str, Any] = {
    "start_image": "optional", "fps": FPS, "max_seconds": MAX_FRAMES // FPS,
    "default_frames": DEFAULT_FRAMES, "min_frames": MIN_FRAMES, "max_frames": MAX_FRAMES,
    "frame_step": FRAME_STEP, "frame_rule": "8n+2",
    "distilled": {"steps": STEPS, "fixed": True}, "negative_prompt": False, "audio_input": True,
    "recommended": {"size": [1920, 1088], "seconds": 5},
    "sizes": SIZES, "prompt_hint": PROMPT_HINT, "placeholder": PLACEHOLDER,
}

SIZE_GB = round(sum(f["size"] for f in FILES) / 1024**3, 1)
MODEL_GB = round(sum(f["size"] for f in FILES if f["target"].endswith(MIX)) / 1024**3, 1)

MODELS: list[dict[str, Any]] = [{
    "id": MODEL, "name": "MAGI-2 (QTIP 1,5 Bit, mit Ton)", "kind": "video", "family": FAMILY, "workflow": WORKFLOW,
    "files": FILES, "size_gb": SIZE_GB, "model_gb": MODEL_GB, "vram_gb": 12, "license": LICENSE, "commercial_ok": False,
    "warning": WARNING,
    "best_for": "Einzelne Clips in Full HD mit Ton, wenn du Zeit hast; nur nicht kommerziell",
    "description": (
        "Videomodell von Sand.ai mit 482 Milliarden Parametern, von denen für jedes Bildstück rund 27 Milliarden rechnen; Bild "
        "und Ton entstehen in einem Durchgang. NVAI-open nutzt die Fassung mit 1,5 Bit von Alissonerdx mit der LoRA für acht "
        "Schritte und dem Refiner, der aus 896 × 512 Full HD mit 25 Bildern je Sekunde macht. Was gerade nicht rechnet, wartet "
        "auf der SSD: Deshalb passt es in 16 GB, und deshalb braucht es Geduld."),
    "pros": [
        "Läuft auf einer Karte mit 16 GB, obwohl das Modell 105 GB groß ist",
        ("Full HD mit 25 Bildern je Sekunde und Ton, aus Text, mit Startbild oder zu einem vorgegebenen Ton, 2 bis 8 s am "
         "Stück"),
        ("Gesicht, Augen, Zähne und Hände blieben im Test auch beim Sprechen sauber; ein vorgegebener Ton bleibt "
         "unverändert"),
    ],
    "cons": [
        ("Braucht 134 GB auf einer schnellen SSD und viel Arbeitsspeicher: gemessen mit 64 GB, laut den Autoren gehen "
         "auch 32 GB, dann länger"),
        "Rund 15 Minuten für 5 s auf einer RTX 5060 Ti, LTX-2.5 macht denselben Clip in rund 4",
        "Nur nicht kommerziell, und das gilt auch für die Videos; für die LoRA des Refiners nennt ihr Autor keine Lizenz",
    ],
    "features": {**FEATURES, "tested": (
        "31.12.2026 auf der RTX 5060 Ti mit 64 GB: 5,2 s in Full HD mit Startbild und gesprochenem Satz in 15:00 min, zu einem "
        "vorgegebenen Ton in 14:48 min, 8,1 s im Hochformat in 24:12 min")},
}]

EN: dict[str, dict[str, Any]] = {MODEL: {
    "name": "MAGI-2 (QTIP 1.5-bit, with sound)",
    "best_for": "Single clips in Full HD with sound, when you have time; non-commercial only",
    "description": (
        "Video model by Sand.ai with 482 billion parameters, of which about 27 billion compute for each piece of the picture; "
        "picture and sound come from one pass. NVAI-open uses the 1.5-bit version by Alissonerdx with the LoRA for eight steps "
        "and the refiner that turns 896 × 512 into Full HD at 25 frames per second. Whatever isn't computing waits on the SSD: "
        "that is why it fits into 16 GB, and why it takes patience."),
    "pros": [
        "Runs on a card with 16 GB although the model is 105 GB",
        ("Full HD at 25 frames per second with sound, from text, with a start image or to a given sound, 2 to 8 s in one "
         "piece"),
        "In the test face, eyes, teeth and hands stayed clean even while speaking; a given sound stays unchanged",
    ],
    "cons": [
        ("Needs 134 GB on a fast SSD and a lot of system memory: measured with 64 GB, the makers say 32 GB work too, but "
         "take longer"),
        "About 15 minutes for 5 s on an RTX 5060 Ti, LTX-2.5 makes the same clip in about 4",
        "Non-commercial only, and that includes the videos; the author of the refiner's LoRA names no license for it",
    ],
    "license": LICENSE_EN, "warning": WARNING_EN,
    "features": {"prompt_hint": PROMPT_HINT_EN, "tested": (
        "31 December 2026 on the RTX 5060 Ti with 64 GB: 5.2 s in Full HD with a start image and a spoken line in 15:00 min, "
        "to a given sound in 14:48 min, 8.1 s upright in 24:12 min")},
}}


def output_size(width: Any, height: Any) -> tuple[int, int]:
    """Die Ausgabegröße des Modells, die dem Wunsch am nächsten kommt: erst das Seitenverhältnis, dann die Fläche."""
    w, h = float(width or 1920), float(height or 1088)
    return min(STAGES, key=lambda s: (abs(math.log((s[0] / s[1]) / (w / h))) > 0.35, abs(math.log(s[0] * s[1] / (w * h)))))


def latents(frames: int) -> int:
    """Latent-Bilder der ersten Stufe für diese Bildzahl am Ende."""
    return (int(frames) - FRAME_REST) // FRAME_STEP + 1


def tokens(frames: int, width: Any, height: Any) -> int:
    w, h = STAGES[output_size(width, height)]
    return latents(frames) * (w // 16) * (h // 16)


def work(frames: float, width: Any, height: Any) -> float:
    """Sekunden auf der RTX 5060 Ti 16 GB für einen Clip (estimate.py)."""
    n = tokens(int(frames), width, height) / 1000
    step = 7 + 2.05 * n
    # Refiner und Dekodieren wachsen schneller als die Länge
    return 115 + STEPS * step + 0.77 * latents(int(frames)) ** 2


REF_S = round(work(DEFAULT_FRAMES, 1920, 1088))  # hardware.MODEL_REF


def frames_for(seconds: float | None, asked: int | None) -> int:
    """Bilder für einen vorgegebenen Ton dieser Länge, mit `asked` mindestens so lang (die Szene des Studios)."""
    need = (seconds or 0.0) * FPS - 0.05 * FPS  # bis 0,05 s hält der Schluss das letzte Bild (workflows.frames_to_fill)
    if need > MAX_FRAMES:
        raise RuntimeError(t(
            f"MAGI-2 rechnet hier höchstens {MAX_FRAMES // FPS} s am Stück, der Ton ist {seconds:.0f} s lang. Bitte einen "
            "kürzeren Ton nehmen oder ihn auf mehrere Szenen verteilen.",
            f"MAGI-2 computes at most {MAX_FRAMES // FPS} s in one go here, the sound is {seconds:.0f} s long. Please use a "
            "shorter sound or spread it over several scenes."))
    n = max(MIN_FRAMES, int(asked or 0), math.ceil(max(0.0, need - FRAME_REST) / FRAME_STEP) * FRAME_STEP + FRAME_REST)
    return min(MAX_FRAMES, n)


def prepare(p: dict[str, Any]) -> None:
    """Vor dem Lauf (jobs._txt2video): feste Bildrate, eine Größe, für die es die erste Stufe gibt, und eine Länge auf dem Raster."""
    from . import workflows as wfm

    p["fps"], p["lead_in_s"] = FPS, None
    p["width"], p["height"] = output_size(p.get("width"), p.get("height"))
    p["frames"] = min(MAX_FRAMES, max(MIN_FRAMES, wfm.normalize_frames(int(p.get("frames") or DEFAULT_FRAMES), WORKFLOW)))
    if p.get("steps") not in (None, STEPS) or p.get("cfg") not in (None, CFG):
        raise RuntimeError(t(f"MAGI-2 rechnet hier fest mit {STEPS} Schritten und CFG 1.",
                             f"MAGI-2 runs here with a fixed {STEPS} steps and CFG 1."))


def build(entry: dict[str, Any], p: dict[str, Any]) -> tuple[dict[str, Any], int]:
    """Graph wie die Beispiele der Knoten: Modell mit LoRA für acht Schritte, Text-Encoder, kleine erste Stufe, Refiner, Dekodieren.
    Den Ton hebt und begrenzt NVAI-open wie bei LTX-2.5; die verlustfreie Kopie hängt workflows.build an (add_master)."""
    from . import workflows as wfm  # erst hier: workflows importiert dieses Modul

    def node(kind: str, **inputs: Any) -> dict[str, Any]:
        return {"class_type": kind, "inputs": inputs}

    seed = wfm._seed(p)
    frames = min(MAX_FRAMES, max(MIN_FRAMES, wfm.normalize_frames(int(p.get("frames") or DEFAULT_FRAMES), WORKFLOW)))
    w, h = STAGES[output_size(p.get("width"), p.get("height"))]
    g: dict[str, Any] = {
        "1": node("MAGI2LoadModel", model=MIX, ram_gb=0.0, vram_preset="Auto (Detect GPU)", vram_cache_gb=0.0, experts_per_batch=64,
                  token_chunk=1024, prefetch=True, fast_grouped_mm=True, direct_io=True, model_path_override="",
                  progressive_experts_dir="Auto", progressive_bpw="Auto", keep_in_ram=False),
        "2": node("MAGI2W4A8LoadLoRA", model=["1", 0], lora=LORA, strength=1.0, lora_path_override="", skip_layers="auto",
                  first_step=1, last_step=0),
        "3": node("MAGI2W4A8TextEncode", text_encoder=_ENCODER, prompt=p["prompt"], tokenizer_dir=""),
        "4": node("MAGI2EmptyLatent", width=w, height=h, seconds=(4 * (latents(frames) - 1) + 1) / STAGE_FPS, fps=STAGE_FPS,
                  batch_size=1, vae_name="auto"),
        "5": node("MAGI2Sampler", model=["2", 0], positive=["3", 0], latent_image=["4", 0], seed=seed, steps=STEPS,
                  sampler_name="euler", scheduler="magi2_shifted", speed_mode="Exact", live_metrics=False, top_k=8, video_shift=7.0,
                  audio_shift=3.0, attention_backend="Default", spark_keep_percent=30.0,  # dicht (magi2_node.py)
                  spark_warmup="Flash H8", preview_step=0, save_resume_checkpoint=False, grow="Off",
                  show_simulations=False),
        "6": node("MAGI2Refiner", samples=["5", 0], positive=["3", 0], refiner="magi2_refiner/" + REFINER, one_step_lora=ONE_STEP,
                  size="Trained size (about 2.1x)", seed=seed, noise=220, text="Plain prompt"),
        "7": node("MAGI2Decode", samples=["6", 0], video_decoder="auto", audio_decoder="auto", tile_size=-1, audio_stats_override="",
                  clip_index=0),
        "8": wfm.video_audio_lift(["7", 1]),  # leise Szenen auf die Mindestlautheit
        "9": node("NVAIAudioLimiter", audio=["8", 0], ceiling_db=wfm.VIDEO_AUDIO_CEILING_DB, lookahead_ms=5.0, release_ms=80.0),
        "10": node("CreateVideo", images=["7", 0], fps=float(FPS), audio=["9", 0]),
    }
    if p.get("start_image"):
        g["11"] = node("LoadImage", image=p["start_image"])
        g["4"]["inputs"]["first_frame"] = ["11", 0]
    if p.get("audio_input"):  # der vorgegebene Ton bleibt, wie er ist, und das Bild entsteht dazu
        g["12"] = node("LoadAudio", audio=p["audio_input"])
        g["4"]["inputs"]["guide_audio"] = ["12", 0]
        g["10"]["inputs"]["audio"] = ["12", 0]
    crf = p.get("crf")
    g["13"] = node("SaveVideo", video=["10", 0], filename_prefix="nvai_video", format="mp4", **{
        "format.codec": "h264", "format.codec.encoding": "re-encode",
        "format.codec.encoding.crf": float(wfm.VIDEO_CRF if crf is None else crf)})
    return g, seed


FRAME_GRID = {WORKFLOW: (FRAME_STEP, FRAME_REST)}
BUILDERS = {WORKFLOW: build}
