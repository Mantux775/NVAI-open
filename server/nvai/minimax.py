"""MiniMax H3 (seit 0.5.18): Video mit Stereoton, Startbild- (FL2VA) und Referenz-Fassung (Ref2VA), FastH3 und die
Turbo-LoRAs von lightx2v. catalog.py, catalog_en.py, workflows.py und loras.py holen Eintraege, Builder und LoRA-Basen
von hier.

Die MiniMax H3 Community License schliesst die EU, Grossbritannien, Suedkorea und die USA aus, auch private Nutzung und
die erzeugten Videos (Abschnitt I.3, I.5, V.4). Deshalb tragen alle Eintraege eine rote Lizenzmarke (license_badge),
jedes Ergebnis "Nicht veröffentlichen" (output_badge), und die Warnung steht, bis der Nutzer unter "Modelle" eine eigene
Genehmigung bestaetigt (registry.set_license). Graph nach ComfyUIs Vorlage video_minimax_h3_t2v (Unterprogramm "Image
to Video (MiniMax H3)"), Knoten aus comfy_extras/nodes_minimax_h3.py (ComfyUI 0.42.1).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from . import config
from .i18n import t

REPO = "Comfy-Org/MiniMax-H3"
# NVFP4-Fassung für tela (seit 1.9.11, auf RTX 50, wenn dort tela rechnet): von tela selbst nachkalibriert (Full-Hessian GPTQ +
# Rang-32-SVDQuant), 12,8 GB statt 21 GB, MiniMax-Lizenz. Gemessen auf der RTX 5060 Ti (5,2 s in 1344 × 768, Spark +
# LiteCa): 266 statt 306 s mit INT8 (tela) bzw. 259 s (ComfyUI 0.50, bis 0.46 532 s). Nur tela rechnet sie; ComfyUI bleibt bei INT8.
TELA_NVFP4_REPO = "sfumato-ai/MiniMax-H3-NVFP4"
TELA_NVFP4_REV = "35c176c2770d47b11598f28b639203665d6769e4"
TELA_NVFP4 = "tela_nvfp4"
# INT4-Fassung (W4A8) für tela (seit 1.9.12, empfohlen auf RTX 30/40 mit höchstens 32 GB Arbeitsspeicher): von tela aus
# der offiziellen Basis nachkalibriert (Full-Hessian GPTQ, Audio und Video ausgewogen), 11,8 statt 21 GB, dieselben
# INT8-Kerne, MiniMax-Lizenz. tela hält unter Windows höchstens die Hälfte des Arbeitsspeichers fest
# (H3_HOST_PIN_LIMIT_MB), INT8 passt bei 32 GB dann nicht ganz hinein. Bei uns nicht gemessen (keine RTX 30/40);
# mit mehr Arbeitsspeicher bleibt INT8 die Qualitätsreferenz, Karten mit 24 GB halten INT8 fast ganz im Grafikspeicher.
TELA_INT4_REPO = "sfumato-ai/MiniMax-H3-INT4"
TELA_INT4_REV = "8d84e5ea06fcb341efb78478c2f5a947452f34d9"
TELA_INT4 = "tela_int4"
TELA_INT4_LIMITS = {"min_compute": 8.6, "max_compute": 12.0, "max_ram_gb": 40.0, "max_vram_gb": 20.0}
# Schreibt „Prompt ausbauen“ im MiniMax-Format (seit 1.9.15, jobs.minimax_writer): das unveränderte Qwen3.5-9B aus dem Paket
# von MOSS-Image, Apache-2.0; liest das Startbild mit
WRITER, WRITER_FILE = "minimax_writer", "qwen3.5_9b_w4a8_gptq.safetensors"
WRITER_ENTRY = {"repo": "Comfy-Org/MOSS-Image", "file": f"text_encoders/{WRITER_FILE}", "target": "text_encoders",
                "optional": WRITER}
# „Bestes Bild“ (seit 1.9.15, tela.REFINE_WAYS): zwei Durchgänge, mit tela oder ComfyUI. Der erste rechnet 1280 × 704 und vergrößert das
# Latent mit dem Latent-Upscaler von LBH-123-AI (3D v1, Apache-2.0) um 1,5, der zweite zeichnet mit NVIDIAs Refiner
# (Open-H3-Regenerate-2K; hier die verkleinerte LoRA von sandpies, Rang 256) feine Details nach. Gemessen auf der
# RTX 5060 Ti: 5,2 s in 1920 × 1056 in rund 6,6 min statt 12,5 min in einem Durchgang.
REFINE = "refine"
REFINER_REPO, REFINER_REV = "sandpies/ComfyUI-H3-Video-Upsampler", "974827403a27eb5bc29904d2fa07b78c59b05ab6"
REFINER_FILE = "open_h3_regenerate_2k_r256pp_bf16.safetensors"
UPSCALER_REPO, UPSCALER_REV = "LBH-123-AI/Minimax_h3_latent_Upscaler", "ac1ced10fad08fc720546129b2470cbc1d9979dc"
UPSCALER_FILE = "minimax_h3_latent_upscaler_3d_conv_v1_bf16.safetensors"
REFINE_FILES = [
    {"repo": REFINER_REPO, "file": f"lora/{REFINER_FILE}", "target": "loras", "revision": REFINER_REV,
     "optional": REFINE, "min_compute": 8.6},
    {"repo": UPSCALER_REPO, "file": f"minimax_h3_latent_upscaler_3d_conv_v1/{UPSCALER_FILE}",
     "target": "latent_upscale_models", "revision": UPSCALER_REV, "optional": REFINE, "min_compute": 8.6},
]
REFINE_GB = 4.5            # beide Dateien zusammen
REFINE_MIN_RAM_GB = 40.0   # vorgewählt nur mit mehr als 32 GB: im Lauf waren 30 bis 35 GB belegt (tela), 37 GB (ComfyUI)
# Der zweite Durchgang in ComfyUI (seit 1.13.0, build_refine): dieselben Stufen wie tela.REFINE_WAYS, als Sigmas. Gemessen auf der
# RTX 5060 Ti mit ComfyUI 0.50, 5,2 s: 386 s für beide Durchgänge (tela 395 s), gleichwertiges Bild
REFINE_SIGMAS = {"soft": "0.6, 0.4, 0.0", "full": "0.909375, 0.857143, 0.666667, 0.0"}
WORKFLOW = "minimax_h3"
MODEL_ID = "minimax-h3-fl2va-int8"
# Die offenen Gewichte rechnen mit 24 fps; der Ton entsteht fuer genau diese Laenge.
FPS = 24
# MiniMaxH3ImageToVideo: 17k+5 Bilder, trainiert auf rund 124 bis 362 (5 bis 15 s bei 24 fps).
FRAME_STEP, FRAME_REST = 17, 5
DEFAULT_FRAMES, MAX_FRAMES = 124, 362
MIN_FRAMES = FRAME_STEP + FRAME_REST  # 22; 5 nahm die API nie an (mindestens 9), kurze Szenen im Studio scheiterten daran
# Vorlage: res_multistep, simple, 20 Schritte ohne CFG (das Modell ist CFG-destilliert); mit der Turbo-LoRA 8.
STEPS, TURBO_STEPS = 20, 8
TURBO = "turbo"
# sol-attn (Model Sparse Attention): ComfyUIs Vorgaben fuer tau und den Beginn (Anteil der Schritte)
SOL_TAU, SOL_START = 1.3, 0.2
# spark-attn (ComfyUI ab 0.50): je Abfrage die wichtigsten 20 % der Blöcke, ab dem ersten Schritt; ComfyUIs Vorgabe, dieselbe
# Technik wie Spark in tela. Gemessen (RTX 5060 Ti, 5,2 s, 1344 × 768, INT8): 425 statt 483 s mit sol-attn, mit Schritt-Cache
# 259 s, gleichwertiges Bild (notizen/video.md)
SPARK_KEEP = 20.0
# Veda (Knotenpaket Veda-on-ComfyUI, MIT; Praediktor Veda-Sparse/Minimax-H3-T2VA-Veda-8NFE-600Step-Preview, MiniMax-Lizenz)
# in models/veda; Budget = Kacheln zu 128 Token je Abfrage-Kachel (Vorgabe des Knotens)
VEDA_PREDICTOR = "minimax_h3_t2va_veda_8nfe_600step_preview_fp8.safetensors"
# Fuer Ref2VA der eigene Praediktor (Veda-Sparse/Minimax-H3-R2VA-Veda-Preview): vom T2VA-Praediktor 600 Schritte auf
# 5,17-s-R2VA-Clips mit der Turbo-LoRA (8 Schritte) weitertrainiert, je 32 Referenz- und Video-Kacheln
VEDA_PREDICTOR_REF = "minimax_h3_r2va_veda_preview_fp8.safetensors"
VEDA_BUDGET = "32"
# Veda richtet NVAI-open nicht ein (Knotenpaket, triton-windows und Praediktoren von Hand): angeboten wird es nur, wenn
# das Knotenpaket in ComfyUIs custom_nodes liegt.
SPARSE_METHODS = ["spark-attn", "sol-attn"] + (["veda"] if (config.COMFY_ROOT / "custom_nodes" / "Veda-on-ComfyUI").is_dir() else [])
# Kleinste NVIDIA-Architektur je Beschleuniger (comfy-kitchen 0.2.39: sol_attn "requires sm_80+", die INT8-Attention
# "SM75 or newer"; Veda rechnet mit Triton-INT8, ebenfalls ab 8.0). registry.features_for nimmt sie auf anderen Karten
# (und auf AMD) aus Auswahl und Empfehlung.
MIN_COMPUTE = {"spark-attn": 8.0, "sol-attn": 8.0, "veda": 8.0, "int8_attention": 7.5}

# Reihenfolge (22.12.2026): Das erste Format gilt, wenn niemand eines wählt (Generieren, MCP). Bis 1.9.14 stand 864 × 480
# vorn, obwohl H3 für 768p gebaut ist (Modellkarte: „native 768p“); darüber kommt laut ComfyUIs Anleitung kein Detail dazu.
# Eigene Messung zu 1080p: je 32 x 32 Pixel ein Token; ein Gesicht ab den Knien (~105 px in 768p) verlor die Pupillen schon
# in Bild 0, in 1080p blieben sie. Zeit mit tela INT8 für 5,2 s: 306 s in 768p, 752 s in 1080p (RTX 5060 Ti).
SIZES = [
    {"label": "1344 × 768 — 16:9, empfohlen: dafür ist H3 gebaut", "w": 1344, "h": 768},
    {"label": "1920 × 1088 — 16:9, 1080p: hält auch kleinere Gesichter, rund 2,5-mal so lang", "w": 1920, "h": 1088},
    {"label": "960 × 544 — 16:9, Entwurf", "w": 960, "h": 544},
    {"label": "864 × 480 — 16:9, schneller Entwurf", "w": 864, "h": 480},
    {"label": "768 × 1344 — 9:16, hochkant, empfohlen", "w": 768, "h": 1344},
    {"label": "480 × 864 — 9:16, hochkant, schneller Entwurf", "w": 480, "h": 864},
]
# Formate von „Bestes Bild“ (features.refine): Größe des Ergebnisses, der erste Durchgang rechnet zwei Drittel davon
REFINE_SIZES = [
    {"label": "1920 × 1056 — 16:9, Bestes Bild (zwei Durchgänge), empfohlen", "w": 1920, "h": 1056, "quality": REFINE},
    {"label": "1056 × 1920 — 9:16, hochkant, Bestes Bild (zwei Durchgänge)", "w": 1056, "h": 1920, "quality": REFINE},
]
SIZE_LABELS = {
    REFINE_SIZES[0]["label"]: "1920 × 1056 — 16:9, best picture (two passes), recommended",
    REFINE_SIZES[1]["label"]: "1056 × 1920 — 9:16, portrait, best picture (two passes)",
    SIZES[0]["label"]: "1344 × 768 — 16:9, recommended: what H3 is built for",
    SIZES[1]["label"]: "1920 × 1088 — 16:9, 1080p: keeps smaller faces too, takes about 2.5 times as long",
    SIZES[2]["label"]: "960 × 544 — 16:9, draft",
    SIZES[3]["label"]: "864 × 480 — 16:9, quick draft",
    SIZES[4]["label"]: "768 × 1344 — 9:16, portrait, recommended",
    SIZES[5]["label"]: "480 × 864 — 9:16, portrait, quick draft",
}
BEST_SIZE = [1344, 768]
# Entwurf und Final (seit 1.1.0): erst im Entwurf rechnen, den besten Take mit gleichem Seed final. final_max_frames gilt
# auf Karten unter 24 GB: 73 Bilder mit ComfyUI bis 0.46, mit tela TELA_FINAL_FRAMES (1080p am Stück bis 7,3 s), mit ComfyUI ab 0.50
# COMFY_FINAL_FRAMES („Bestes Bild“: 10,1 s in 819 s, 15,5 GB, kein Sprung; länger nicht gemessen); registry setzt es
TELA_FINAL_FRAMES, COMFY_FINAL_FRAMES = 175, 243
DRAFT_FINAL = {"draft": {"w": 1344, "h": 768}, "final": {"w": 1920, "h": 1088}, "final_max_frames": 73}

# Lizenz I.3/I.5 und V.4 sichtbar machen; das Antragsformular gilt laut MiniMax' Modellkarte "only for USA/EU/UK/South
# Korea". Die Warnung verschwindet erst, wenn der Nutzer unter "Modelle" eine eigene Genehmigung bestaetigt.
WARNING = ("Ohne eigene Lizenz von MiniMax in der EU, in Großbritannien, Südkorea und den USA nicht erlaubt, auch "
           "privat und für alles damit Erzeugte (Lizenz V.4): nichts davon veröffentlichen, auch keine Standbilder. "
           "Lizenz anfragen, auch als Privatperson (Pflichtfeld Firma z. B. „Private“): "
           "https://platform.minimax.io/h3-license. Mit Genehmigung unter „Modelle“ den Haken setzen.")
WARNING_EN = ("Not allowed in the EU, the UK, South Korea or the USA without a license of your own from MiniMax, "
              "private use and everything made with it included (license V.4): publish nothing from it, not even "
              "stills. Request a license, also as a private person (required company field, e.g. “Private”): "
              "https://platform.minimax.io/h3-license. With a permission, tick the box under “Models”.")
# Rote Marken (schemas.ModelInfo): am Modell und an jedem Ergebnis im Verlauf und im Studio.
LICENSE_BADGE = "In EU, UK, Südkorea und USA nicht erlaubt"
LICENSE_BADGE_EN = "Not allowed in the EU, UK, South Korea or USA"
OUTPUT_BADGE, OUTPUT_BADGE_EN = "Nicht veröffentlichen", "Do not publish"
# MiniMax neigt zu Zeitlupe: Die Dateien haben 24 fps, die Zeitlupe kommt aus dem Modell (gemessen: bei einer Explosion
# halb so viel Bildaenderung wie LTX-2.5; Tempo im Prompt hob die Spitze um 30-55 %, FastH3 bewegt sich fast wie LTX).
# Rat aus der lightx2v-Community (Hugging Face, Minimax-h3-Turbo, Diskussion #58): Bewegung mit Tempo beschreiben; die
# Referenz-Turbo-LoRAs machen die Bewegung steifer. Steht im Prompt-Hinweis und unter dem Modell.
TEMPO_HINT = (" MiniMax rechnet fest mit 24 fps (flüssig wie im Kino), neigt aber zu Zeitlupe: jede Bewegung mit Tempo "
              "beschreiben („streaks down fast“, „bursts in a split second“, „a quick, energetic …“, „at full real-time "
              "speed“), Wörter wie „slowly“ meiden. Turbo-LoRAs und die Referenz-Fassung bewegen sich etwas steifer.")
TEMPO_HINT_EN = (" MiniMax runs at a fixed 24 fps (smooth like cinema) but tends to slow motion: describe every movement "
                 "with its pace (\"streaks down fast\", \"bursts in a split second\", \"a quick, energetic …\", \"at full "
                 "real-time speed\") and avoid words like \"slowly\". Turbo LoRAs and the reference version move a bit "
                 "more stiffly.")
TEMPO_NOTE = " · neigt zu Zeitlupe: Tempo im Prompt beschreiben"
TEMPO_NOTE_EN = " · tends to slow motion: describe the pace in the prompt"

FEATURES: dict[str, Any] = {
    "start_image": "optional",
    # FL2VA heißt „first and last frame to video and audio“: Endbild und Schleife (das Startbild auch als Endbild), seit
    # 1.9.16 angeschlossen
    "end_image": True, "loop": True,
    "negative_prompt": False,       # rechnet bei CFG 1 ohne Negativprompt, das Feld täuschte eine Wirkung vor
    "fps": FPS, "max_seconds": 15,
    "default_frames": DEFAULT_FRAMES, "min_frames": MIN_FRAMES, "max_frames": MAX_FRAMES,
    "frame_step": FRAME_STEP, "frame_rule": "17k+5",
    "sparse_attention": SPARSE_METHODS, "int8_attention": True, "min_compute": MIN_COMPUTE, "step_cache": True,
    "sizes": SIZES, "draft_final": DRAFT_FINAL,
    "prompt_hint": (
        "Der Prompt entscheidet hier am meisten. Ganze englische Sätze in dieser Reihenfolge: Stil und "
        "Einstellungsgröße, dann das Startbild, wie es ist (Personen, Gegenstände, Anzahl, Licht), dann der Zeit nach, was "
        "geschieht, zuletzt die Kamera („The camera holds a static shot.“). Nur nennen, was im Startbild ganz zu sehen "
        "ist, nichts verneinen. Gesprochenes wörtlich in Anführungszeichen, Geräusche als „Audio: …“. „Prompt ausbauen“ "
        "schreibt das aus einer Idee und liest das Startbild mit. Mehrere Einstellungen: „[0s-3s] … [3s-5s] …“. "
        "Vorgewählt sind 20 Schritte (16 sparen ein Fünftel); von den Turbo-LoRAs wird abgeraten." + TEMPO_HINT),
    "placeholder": (
        "Live-action, cinematic. A medium close-up frames an old fisherman with a short white beard, a navy wool cap and "
        "a yellow oilskin jacket, seated on a crate with a green net across his knees. Behind him the white hull of a "
        "moored boat, out of focus; low morning sun comes from the right. He pulls the net tight, ties a quick knot, "
        "looks up at the camera and says in a deep, calm voice: \"Tomorrow we go out again.\" Steam drifts from a tin cup, "
        "the boat rocks gently. The camera holds a static shot. Audio: water against the hull, creaking rope, gulls."),
}

# Ref2VA: eigene Gewichte (minimax_h3_ref2va_*), bis zu 9 Referenzbilder; im Prompt <Picture 1>, <Picture 2> … in der
# Reihenfolge der Bilder (Vorlage video_minimax_h3_r2v). Laut Vorlage traegt "beta" bei Referenzen besser als "simple";
# "max" laesst die Referenzen bis 2048 px kurze Seite (staerkere Identitaet), "match" verkleinert sie aufs Videoformat.
MODEL_ID_REF = "minimax-h3-ref2va-int8"
WORKFLOW_REF = "minimax_h3_ref2va"
REF_LIMIT = 9
REF_SCHEDULER = "beta"
REF_IMAGE_SIZE = "max"
# Vorlagenvideo der Referenz-Fassung (seit 1.8.5): ein graues Blocking oder ein anderes Video gibt Kamera und Bewegung
# vor; der Knoten nimmt es als ref_videos.ref_video_0 und stellt es dem Text-Encoder als <Video 1> vor. Fehlt die Marke
# im Prompt, haengt der Auftrag GUIDE_LINE an (Lehre aus einem Nachbau: nur Kamera und Bewegung uebernehmen, nie den
# Look). GUIDE_SCALE verkleinert das Video vor dem Knoten (der nimmt hoechstens 768p): Halbe Groesse gibt ein Viertel
# der zusaetzlichen Bildzeichen; in voller Groesse verdoppelte ein 768p-Blocking die Laenge der Sequenz (16 GB).
GUIDE_TAG = "<Video 1>"
GUIDE_LINE = " Follow only the camera path, the timing and the motion of <Video 1>, never its look."
GUIDE_SCALE = 0.5
# FastH3 (FastVideo, DMD2-destilliert, nur T2V/FL2VA): eigener Checkpoint mit festen 8 Schritten
MODEL_ID_FAST = "minimax-h3-fasth3-8step-int8"
WORKFLOW_FAST = "minimax_h3_fast"
FASTH3_REPO = "FastVideo/FastVideo-FastH3-Comfy"

# Gemessene Zeiten (RTX 5060 Ti 16 GB, dieselbe Szene mit Seed 42): je Modell und Turbo-LoRA eine kurze Zeile unter dem
# Namen (features.tested). Erzeugt aus der Messreihe, deren Tabelle in docs/de/MODELLE.md steht; nicht von Hand aendern.
# <messreihe>
TESTED: dict[str, str] = {
    MODEL_ID: "Gemessen: Vorwahl (20 Schritte, Spark, INT8, Schritt-Cache) 5,2 s in 1344 × 768 in 4,3 min, in 1920 × 1088 in 11,4 min · 9,4 s in 1344 × 576: ohne Beschleuniger 37,3 · Turbo 8 + sol-attn + INT8 6,9 · Turbo 4 + sol-attn 4,5 min (Turbo nicht empfohlen)",
    MODEL_ID_REF: "Gemessen (9,4 s in 1344 × 576): 20 Schritte 37,1 · Turbo 8 16,8 · + INT8 8,3 · + sol-attn 8,3 · + sol-attn + INT8 6,6 · + Veda 6,7 · Turbo 4 + sol-attn 4,8 min",
    MODEL_ID_FAST: "Gemessen (9,4 s in 1344 × 576): 8 Schritte fest 7,9 min",
    "minimax-h3-turbo-fl2v-8step-v1.0": "Gemessen (9,4 s in 1344 × 576): 15,8 min statt 37,3 ohne LoRA",
    "minimax-h3-turbo-ref2v-8step-v1.1-768p": "Gemessen (9,4 s in 1344 × 576): 16,8 min statt 37,1 ohne LoRA, mit sol-attn 8,3 min",
    "minimax-h3-turbo-fl2v-8step-v1.1-768p": "Gemessen (9,4 s in 1344 × 576): 15,8 min statt 37,3 ohne LoRA, mit sol-attn 8,2 min",
    "minimax-h3-turbo-ref2v-4step-v1.0-768p": "Gemessen (9,4 s in 1344 × 576): 8,5 min statt 37,1 ohne LoRA, mit sol-attn 4,8 min",
    "minimax-h3-turbo-fl2v-4step-v1.2-768p": "Gemessen (9,4 s in 1344 × 576): 8,7 min statt 37,3 ohne LoRA, mit sol-attn 4,5 min",
    "minimax-h3-turbo-ref2v-8step-v1.0-768p": "Gemessen (9,4 s in 1344 × 576): 15,7 min statt 37,1 ohne LoRA",
    # Nicht aus der Reihe oben: eigene Szene (Fuchs im Schnee), 22.11.2026
    "minimax-h3-pika-flex-fl2va-v1": "Gemessen (5,2 s in 864 × 480, mit sol-attn + INT8): 100 s",
    "minimax-h3-tiny-17b-fewstep-ref2va": "Gemessen (5,2 s in 864 × 480, eine Referenz, mit sol-attn + INT8): 140 s",
}
TESTED_EN: dict[str, str] = {
    MODEL_ID: "Measured: preselection (20 steps, Spark, INT8, step cache) 5.2 s at 1344 × 768 in 4.3 min, at 1920 × 1088 in 11.4 min · 9.4 s at 1344 × 576: without speed-ups 37.3 · turbo 8 + sol-attn + INT8 6.9 · turbo 4 + sol-attn 4.5 min (turbo not recommended)",
    MODEL_ID_REF: "Measured (9.4 s at 1344 × 576): 20 steps 37.1 · turbo 8 16.8 · + INT8 8.3 · + sol-attn 8.3 · + sol-attn + INT8 6.6 · + Veda 6.7 · turbo 4 + sol-attn 4.8 min",
    MODEL_ID_FAST: "Measured (9.4 s at 1344 × 576): 8 fixed steps 7.9 min",
    "minimax-h3-turbo-fl2v-8step-v1.0": "Measured (9.4 s at 1344 × 576): 15.8 min instead of 37.3 without a LoRA",
    "minimax-h3-turbo-ref2v-8step-v1.1-768p": "Measured (9.4 s at 1344 × 576): 16.8 min instead of 37.1 without a LoRA, with sol-attn 8.3 min",
    "minimax-h3-turbo-fl2v-8step-v1.1-768p": "Measured (9.4 s at 1344 × 576): 15.8 min instead of 37.3 without a LoRA, with sol-attn 8.2 min",
    "minimax-h3-turbo-ref2v-4step-v1.0-768p": "Measured (9.4 s at 1344 × 576): 8.5 min instead of 37.1 without a LoRA, with sol-attn 4.8 min",
    "minimax-h3-turbo-fl2v-4step-v1.2-768p": "Measured (9.4 s at 1344 × 576): 8.7 min instead of 37.3 without a LoRA, with sol-attn 4.5 min",
    "minimax-h3-turbo-ref2v-8step-v1.0-768p": "Measured (9.4 s at 1344 × 576): 15.7 min instead of 37.1 without a LoRA",
    "minimax-h3-pika-flex-fl2va-v1": "Measured (5.2 s at 864 × 480, with sol-attn + INT8): 100 s",
    "minimax-h3-tiny-17b-fewstep-ref2va": "Measured (5.2 s at 864 × 480, one reference, with sol-attn + INT8): 140 s",
}
# </messreihe>
# Die Reihe oben lief über ComfyUI bis 0.46; die Zeiten von heute (ComfyUI 0.50 und tela) stehen unter dem Modell
TELA_TESTED = ("Gemessen auf einer RTX 5060 Ti, 5,2 s: Bestes Bild (zwei Durchgänge, 1920 × 1056) in 6,4 min mit ComfyUI, "
               "6,6 min mit tela · in einem Durchgang 11,4 min · Turbo-LoRAs nicht empfohlen")
TELA_TESTED_EN = ("Measured on an RTX 5060 Ti, 5.2 s: best picture (two passes, 1920 × 1056) in 6.4 min with ComfyUI, "
                  "6.6 min with tela · in one pass 11.4 min · turbo LoRAs not recommended")
FEATURES["tested"] = TELA_TESTED
# Vorgewaehlt (features.recommended, seit 1.7.1): 20 Schritte mit sol-attn + INT8-Attention, keine Turbo-LoRA. Gemessen
# auf einer RTX 5060 Ti: 5,2 s in 1344 × 768 in 483 s, 3 s in 1920 × 1088 in 672 s. Bis 1.7.0 war Turbo 8 v1.1
# vorgewaehlt (269 s): in 1080p fehlten damit Nebenhandlung (kein Dampf) und viel vom Ton, mit einem NVFP4-Transformer
# von Dritten blieb die Figur stehen. Die Generieren-Seite setzt die Vorwahl beim Wechsel aufs Modell,
# Studio und MCP bekommen sie vom Server (GenerateVideoRequest.recommended), solange der Auftrag nichts anderes sagt.
TURBO_FL2V = "minimax-h3-turbo-fl2v-8step-v1.1-768p"
TURBO_REF2V = "minimax-h3-turbo-ref2v-8step-v1.1-768p"
# Seit ComfyUI 0.50 spark-attn und der Schritt-Cache statt sol-attn: 259 statt 483 s (tela rechnet dasselbe als Spark + LiteCa)
FEATURES["recommended"] = {"size": BEST_SIZE, "sparse_attention": "spark-attn", "int8_attention": True, "step_cache": True}

FEATURES_REF: dict[str, Any] = {
    "negative_prompt": False,
    "tested": TESTED.get(MODEL_ID_REF, ""),
    "recommended": {"size": BEST_SIZE, "sparse_attention": "spark-attn", "int8_attention": True, "step_cache": True},
    "references": REF_LIMIT,
    "fps": FPS, "max_seconds": 15,
    "default_frames": DEFAULT_FRAMES, "min_frames": MIN_FRAMES, "max_frames": MAX_FRAMES,
    "frame_step": FRAME_STEP, "frame_rule": "17k+5",
    "sparse_attention": SPARSE_METHODS, "int8_attention": True, "min_compute": MIN_COMPUTE, "step_cache": True,
    "sizes": SIZES, "draft_final": DRAFT_FINAL,
    "prompt_hint": (
        "Referenzen im Prompt als <Picture 1>, <Picture 2> … in der Reihenfolge der Bilder ansprechen und sagen, was "
        "jede vorgibt („the man from <Picture 1>, with exactly his face“); dann Szene, Handlung, Kamera und Ton wie "
        "bei FL2VA. Kein Startbild: die ganze Szene entsteht aus dem Text. Laut Vorlage reagiert diese Fassung stark "
        "auf die Wortwahl. Ein Vorlagenvideo (Weg „Layout/Blocking“, etwa ein graues Blocking) heißt im Prompt "
        "<Video 1>: Figuren an die Farben der Puppen binden („the woman from <Picture 1> is the red figure in "
        "<Video 1>“); fehlt <Video 1>, hängt NVAI-open an, dass nur Kamera, Timing und Bewegung daraus kommen."
        + TEMPO_HINT),
    # Vorlagenvideo (seit 1.8.5): guide_asset_id geht als ref_videos.ref_video_0 ein, im Prompt <Video 1>
    "guide_video": True,
    "placeholder": (
        "Realistic live-action cinematic look. The man from <Picture 1>, with exactly his face, sits at a wooden "
        "table in a dim tavern and lifts a tin mug. Medium shot, the camera slowly pushes in. Audio: low chatter, "
        "the clink of the mug, a crackling fire."),
}

# FastH3: wie FL2VA, aber Schritte, Shift, Sampler und Sparse Attention fest nach ComfyUIs Doku zu FastVideo FastH3
# ("Steps are fixed at 8", MiniMaxH3SigmaShift 10/3, res_multistep/simple, BlockSparseAttention VSA keep 10 ab 20 %).
# Keine LoRAs (kein Eintrag in LORA_BASES), keine andere Sparse Attention; INT8-Attention ungemessen, also nicht
# vorgewaehlt.
FEATURES_FAST: dict[str, Any] = {
    **FEATURES,
    "distilled": {"steps": 8, "fixed": True, "shift": [10.0, 3.0], "sampler": "res_multistep", "scheduler": "simple",
                  "sparse": "vsa", "keep_percent": 10.0},
    "sparse_attention": [], "step_cache": False,
    "recommended": {},
    "tested": TESTED.get(MODEL_ID_FAST, ""),
    "prompt_hint": (
        "Wie bei der Startbild-Fassung: ein Block in ganzen englischen Sätzen, Szene, Zeitleiste mit Kamera, zuletzt der "
        "Ton. Die Schritte stehen fest auf 8 (der Checkpoint ist darauf destilliert)." + TEMPO_HINT),
}

# H3-Tiny 17B FewStep Ref2VA v0.1 (Nutzer 22.11.2026: „super baue neue modelle ein“): MiniMax H3
# Ref2VA ohne Training von 33 auf 17 Mrd. Parameter beschnitten (8 von 50 Bloecken weg, AdaLN Rang 8) und auf wenige
# Schritte destilliert. Laut README in ComfyUI: Lader "H3-Tiny Few-Step Loader" (Knoten aus dem H3-Tiny-Repo, Apache-2.0,
# liegt als comfy_nodes/nvai_h3tiny.py bei), Sigmas aus "H3-Tiny Few-Step Sigmas" (6 Schritte, Shift 12 eingebaut),
# euler, BasicGuider ohne CFG, keine Turbo-LoRA (kein Eintrag in LORA_BASES). Veda nicht: dessen Praediktor ist auf die
# 50 Bloecke des vollen Modells gelernt.
MODEL_ID_TINY = "minimax-h3-tiny-17b-fewstep-ref2va"
WORKFLOW_TINY = "minimax_h3_tiny_fewstep"
TINY_REPO = "H3-Tiny/MiniMax-H3-Tiny-ComfyUI"
TINY_STEPS = 6
FEATURES_TINY: dict[str, Any] = {
    **FEATURES_REF,
    "distilled": {"steps": TINY_STEPS, "fixed": True, "sampler": "euler", "sigmas_node": "H3TinyFewStepSigmas"},
    "sparse_attention": ["sol-attn"], "step_cache": False,
    "recommended": {"size": [864, 480]},
    # Kein Vorlagenvideo: jobs._prepare_layout reicht es nur bei der Referenz-Fassung weiter, H3-Tiny lehnte es ab
    # (gefunden 6.12.2026 beim Eintrag „Blocking“); ungetestet, deshalb aus statt freigeschaltet
    "guide_video": False,
    "tested": TESTED.get(MODEL_ID_TINY, ""),
    "prompt_hint": (
        "Wie bei der Referenz-Fassung: Referenzen im Prompt als <Picture 1>, <Picture 2> … ansprechen und sagen, was "
        "jede vorgibt; dann Szene, Handlung, Kamera und Ton. Kein Startbild. Die Schritte stehen fest auf 6 (der "
        "Checkpoint ist darauf destilliert)." + TEMPO_HINT),
}

# Turbo-LoRAs (lightx2v, ModelTC/Minimax-H3-Turbo; v1.1 seit 20.10.2026). Zu jeder gehoeren Schritte, Shift (Video/Ton)
# und Sampler (euler, simple, BasicGuider wie in deren ComfyUI-Workflows). Shift laut lightx2v-Release-Notizen auf
# Hugging Face: Startbild-LoRAs in 768p Video 6 ("This recommendation applies to FL2V, not REF2V", 20.10.), die
# 8-Schritt-v1.0 auf 544p 12; Referenz-LoRAs 12 (8-Schritt-v1.0 768p vom 3.9.: "Video shift: 12"); Ton immer 3. 12/3 ist
# auch ComfyUIs Vorgabe fuer H3. Fuer Ref2VA empfiehlt lightx2v ref_image_size "match" wie im Training. Die Builder lesen
# das aus features.turbo der gewaehlten LoRA (loras=[...] am Auftrag); ohne Angabe von steps nimmt der Auftrag die
# Schritte der LoRA.
TURBO_REPO = "lightx2v/Minimax-h3-Turbo"
LORA_FL2VA, LORA_REF2VA = "minimax_h3_fl2va", "minimax_h3_ref2va"
FAMILY_REF = "minimax_h3_ref2va"  # eigene Modellfamilie, damit die Generieren-Seite nur passende LoRAs empfiehlt
# loras.WORKFLOW_BASES / loras.BASES: welche LoRA-Basis zu welchem Graphen passt
LORA_BASES = {WORKFLOW: (LORA_FL2VA,), WORKFLOW_REF: (LORA_REF2VA,)}
LORA_LABELS = {LORA_FL2VA: "MiniMax H3 FL2VA", LORA_REF2VA: "MiniMax H3 Ref2VA"}


def _turbo_lora(lid: str, repo: str, file: str, family: str, turbo: dict[str, Any], name: str, best_for: str,
                description: str) -> dict[str, Any]:
    return {
        "id": lid, "name": name, "kind": "lora", "family": family, "workflow": None,
        "files": [{"repo": repo, "file": file, "target": "loras"}],
        "size_gb": 1.83, "vram_gb": 0, "trigger": "", "source_url": f"https://huggingface.co/{repo}",
        "license": "MiniMax H3 Community License", "commercial_ok": False,
        "warning": WARNING, "license_badge": LICENSE_BADGE,
        "best_for": best_for, "description": description,
        "pros": [f"{turbo['steps']} statt {STEPS} Schritte"],
        "cons": ["Nicht empfohlen: Mit der Turbo-LoRA v1.1 (8 Schritte) fehlten in 1080p Nebenhandlung (kein Dampf) "
                 "und viel vom Ton; vorgewählt sind 20 Schritte"],
        # seit 1.7.1 nicht mehr unter den empfohlenen LoRAs (recommended_for leer)
        "features": {"strength": 1.0, "recommended_for": [], "turbo": turbo, "tested": TESTED.get(lid, "")},
    }


TURBO_LORAS: list[dict[str, Any]] = [
    _turbo_lora(
        "minimax-h3-turbo-fl2v-8step-v1.1-768p", TURBO_REPO,
        "minimax_h3_fl2v_turbo_8step_v1.1_768p_comfyui_bf16.safetensors", LORA_FL2VA,
        {"steps": 8, "shift": [6.0, 3.0], "sampler": "euler", "scheduler": "simple"},
        "MiniMax H3 Turbo 8 Schritte v1.1 768p (Startbild, lightx2v)",
        "Schneller: 8 statt 20 Schritte für die Startbild-Fassung, trainiert auf 768p",
        "Turbo-LoRA von lightx2v (20.10.2026) für die FL2VA-Fassung: 8 Schritte bis 768p, Shift 6 (Video) / 3 (Ton), "
        "wie lightx2v es für die neuen Startbild-LoRAs empfiehlt. NVAI-open setzt Shift, Sampler euler und Scheduler "
        "simple selbst. Die 768p-Fassung (dort v1.0) nutzt lightx2v in seinem eigenen Online-Studio."),
    _turbo_lora(
        "minimax-h3-turbo-ref2v-8step-v1.1-768p", TURBO_REPO,
        "minimax_h3_ref2v_turbo_8step_v1.1_768p_comfyui_bf16.safetensors", LORA_REF2VA,
        {"steps": 8, "shift": [12.0, 3.0], "sampler": "euler", "scheduler": "simple", "ref_image_size": "match"},
        "MiniMax H3 Turbo 8 Schritte v1.1 768p (Referenz, lightx2v)",
        "Schneller: 8 statt 20 Schritte für die Referenz-Fassung, trainiert auf 768p",
        "Turbo-LoRA von lightx2v (20.10.2026) für die Ref2VA-Fassung: 8 Schritte bis 768p, Shift 12 (Video) / 3 (Ton) "
        "wie alle Referenz-LoRAs von lightx2v, Referenzen in der Größe „match“. NVAI-open setzt Shift, euler, simple "
        "und „match“ selbst. Laut ComfyUI schwächen Turbo-LoRAs die Referenzen; soll ein Gesicht sicher halten, 20 bis "
        "25 Schritte ohne LoRA."),
    _turbo_lora(
        "minimax-h3-turbo-fl2v-4step-v1.2-768p", TURBO_REPO,
        "minimax_h3_fl2v_turbo_4step_v1.2_768p_comfyui_bf16.safetensors", LORA_FL2VA,
        {"steps": 4, "shift": [6.0, 3.0], "sampler": "euler", "scheduler": "simple"},
        "MiniMax H3 Turbo 4 Schritte v1.2 768p (Startbild, lightx2v)",
        "Am schnellsten: 4 statt 20 Schritte für die Startbild-Fassung, bis 768p, saubererer Ton",
        "Turbo-LoRA von lightx2v (4.9.2026) für die FL2VA-Fassung: 4 Schritte bis 768p, Shift 6 (Video) / 3 (Ton), "
        "euler, laut lightx2v mit saubererem Ton als v1.1. Ein Nutzer fand das Bild dort schlechter als bei v1.1; die "
        "neuere v1.3 soll mit Sparse Attention schlechter laufen als v1.2."),
    _turbo_lora(
        "minimax-h3-turbo-ref2v-8step-v1.0-768p", TURBO_REPO,
        "minimax_h3_ref2v_turbo_8step_v1.0_768p_comfyui_bf16.safetensors", LORA_REF2VA,
        {"steps": 8, "shift": [12.0, 3.0], "sampler": "euler", "scheduler": "simple", "ref_image_size": "match"},
        "MiniMax H3 Turbo 8 Schritte v1.0 768p (Referenz, lightx2v)",
        "Schneller: 8 statt 20 Schritte für die Referenz-Fassung, die Vorgängerin von v1.1",
        "Turbo-LoRA von lightx2v (3.9.2026) für die Ref2VA-Fassung: 8 Schritte bis 768p, Shift 12 (Video) / 3 (Ton), "
        "euler, Referenzen in der Größe „match“ (Release-Notiz). Ein Nutzer fand sie bei lightx2v besser als v1.1 "
        "(Sprache und Prompt-Treue)."),
    _turbo_lora(
        "minimax-h3-turbo-ref2v-4step-v1.0-768p", TURBO_REPO,
        "minimax_h3_ref2v_turbo_4step_v1.0_768p_comfyui_bf16.safetensors", LORA_REF2VA,
        {"steps": 4, "shift": [12.0, 3.0], "sampler": "euler", "scheduler": "simple", "ref_image_size": "match"},
        "MiniMax H3 Turbo 4 Schritte v1.0 768p (Referenz, lightx2v)",
        "Am schnellsten: 4 statt 20 Schritte für die Referenz-Fassung, bis 768p",
        "Turbo-LoRA von lightx2v (20.10.2026) für die Ref2VA-Fassung: 4 Schritte bis 768p, Shift 12 / 3 wie alle "
        "Referenz-LoRAs von lightx2v, Referenzen in der Größe „match“. Laut ComfyUI geht Turbo bei Referenzen auf Kosten "
        "von Gesicht und Ton; ein Nutzer meldete bei lightx2v unscharfe, zitternde Bilder mit dieser Fassung."),
    _turbo_lora(
        "minimax-h3-turbo-fl2v-8step-v1.0", "Comfy-Org/MiniMax-H3",
        "loras/minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors", LORA_FL2VA,
        {"steps": 8, "shift": [12.0, 3.0], "sampler": "euler", "scheduler": "simple"},
        "MiniMax H3 Turbo 8 Schritte v1.0 (Startbild, lightx2v)",
        "Schneller: 8 statt 20 Schritte für die Startbild-Fassung, trainiert auf 544p",
        "Die Turbo-LoRA aus ComfyUIs Vorlage (lightx2v v1.0): 8 Schritte (laut lightx2v auch 4), trainiert auf 544p mit "
        "Shift 12 / 3. Als LoRA gewählt rechnet NVAI-open wie lightx2v mit euler; nur mit steps ≤ 8 ohne LoRA-Wahl "
        "nimmt die Startbild-Fassung dieselbe Datei wie ComfyUIs Vorlage (res_multistep)."),
]

# Pika H3 Flex (Nutzer 22.11.2026: „super baue neue modelle ein“): Adapter von Pika Labs fuer die
# FL2VA-Fassung, liegt bei Comfy-Org im MiniMax-H3-Repo. Einstellungen wie ComfyUIs Vorlage video_pika_h3_flex_fl2va:
# Staerke 1, lcm, BasicGuider ohne CFG, sechs feste Sigmas (statt Shift und Scheduler). Zaehlt als Turbo-LoRA: immer nur
# eine ist aktiv, Generieren ersetzt die lightx2v-LoRA, wenn Pika gewaehlt wird.
PIKA_FL2VA = "minimax-h3-pika-flex-fl2va-v1"
PIKA_SIGMAS = "1.0, 0.972973, 0.923077, 0.8, 0.571429, 0.333333, 0.0"
_pika = _turbo_lora(
    PIKA_FL2VA, REPO, "loras/pika_h3_flex_fl2va_v1_bf16.safetensors", LORA_FL2VA,
    {"steps": 6, "fixed": True, "sigmas": PIKA_SIGMAS, "sampler": "lcm"},
    "Pika H3 Flex (Startbild, Pika Labs)",
    "Natürlichere Bewegung ohne Zeitlupe, Kamerafahrten und Schnitte nach Zeitangabe, in 6 Schritten",
    "Adapter von Pika Labs (29.10.2026) für die FL2VA-Fassung von MiniMax H3, wie in ComfyUIs Vorlage "
    "video_pika_h3_flex_fl2va: Stärke 1, sechs feste Schritte, Sampler lcm, ohne CFG. Laut Pika Labs bewegt sich das "
    "Bild in Echtzeit statt in Zeitlupe, folgt Kamerafahrten und mehreren Einstellungen mit Zeitangaben („0-3 s: …“) "
    "und erzeugt den Ton dazu. Gilt als Ableger von MiniMax H3 und steht unter dessen Lizenz.")
_pika.update({"size_gb": 1.96, "source_url": "https://huggingface.co/Pika-Labs/Pika-H3-Flex",
              "pros": ["6 statt 20 Schritte", "Laut Pika Labs Bewegung in Echtzeit statt Zeitlupe"],
              "cons": ["Neu in NVAI-open, erst einmal gemessen"]})
_pika["features"]["recommended_for"] = ["minimax_h3"]  # abgeraten wird nur von den lightx2v-Turbo-LoRAs (seit 1.7.1)
TURBO_LORAS.append(_pika)

MODELS: list[dict[str, Any]] = [
    {
        "id": MODEL_ID,
        "name": "MiniMax H3 (INT8, mit Ton)",
        "kind": "video",
        "family": "minimax_h3",
        "workflow": WORKFLOW,
        "files": [
            {"repo": REPO, "file": "diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors",
             "target": "diffusion_models"},
            {"repo": REPO, "file": "text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors",
             "target": "text_encoders"},
            {"repo": REPO, "file": "vae/minimax_h3_video_vae_int8_convrot.safetensors", "target": "vae"},
            {"repo": REPO, "file": "vae/minimax_h3_audio_vae_fp32.safetensors", "target": "vae"},
            {"repo": TELA_NVFP4_REPO, "file": "dit/minimax-h3-fl2va-nvfp4.safetensors", "target": "diffusion_models",
             "revision": TELA_NVFP4_REV, "optional": TELA_NVFP4, "min_compute": 12.0, "tela": True},
            {"repo": TELA_INT4_REPO, "file": "dit/minimax-h3-fl2va-int4.safetensors", "target": "diffusion_models",
             "revision": TELA_INT4_REV, "optional": TELA_INT4, **TELA_INT4_LIMITS},
            *REFINE_FILES,
            WRITER_ENTRY,
            # Die Turbo-LoRA v1.0 aus Comfy-Orgs Paket lädt das Modell seit 1.7.1 nicht mehr mit (nicht empfohlen: in
            # 1080p fehlten Nebenhandlung und Ton); wer sie will, lädt sie als eigene LoRA.
        ],
        "size_gb": 37.32,
        "model_gb": 19.53,
        "vram_gb": 14,
        "license": "MiniMax H3 Community License",
        "commercial_ok": False,
        "warning": WARNING,
        "license_badge": LICENSE_BADGE,
        "output_badge": OUTPUT_BADGE,
        "best_for": "Video mit Stereoton aus Text oder Startbild, 5 bis 15 s, folgt der Beschreibung genau" + TEMPO_NOTE,
        "description": (
            "MiniMax, Juli 2026. Ein Transformer erzeugt Bild und Stereoton (32 kHz) in einem Durchgang: Stimmen, "
            "Geräusche und Musik. Das volle Modell hat 33 Mrd. Parameter; eingebaut ist die beschnittene Fassung "
            "(pruned, laut Dateigröße rund 20 Mrd.) in INT8. Text-Encoder ist Qwen3-VL-32B (NVFP4). Die offenen "
            "Gewichte sind auf 768p (kurze Seite) trainiert, 5 bis 15 s, 24 fps. Diese Fassung (FL2VA) nimmt Text und "
            "auf Wunsch ein Startbild und ein Endbild.\n\n"
            "„Bestes Bild“ (vorgewählt, sobald die zwei Zusatzdateien da sind) rechnet einen Entwurf in 1280 × 704 und "
            "danach NVIDIAs Refiner in 1920 × 1056. Gemessen auf einer RTX 5060 Ti 16 GB, 5,2 s: 6:26 min in ComfyUI 0.50, "
            "6:35 min mit tela; ein Durchgang in 1920 × 1088 11:22 min. 10,1 s am Stück: 13:39 min in ComfyUI.\n\n"
            "Graph nach ComfyUIs Vorlage video_minimax_h3_t2v: 20 Schritte res_multistep ohne CFG. Die Turbo-LoRAs "
            "(8 Schritte) rechnen doppelt so schnell, werden aber nicht empfohlen: In 1080p fehlten damit "
            "Nebenhandlung und viel vom Ton. Länge auf dem Raster 17k+5 Bilder (124 = 5,2 s).\n\n"
            "Im Test folgte MiniMax der Beschreibung genauer als LTX-2.5. Gesichter zerfallen in weiten Einstellungen: "
            "Köpfe ab rund 200 Pixeln Breite planen. Nach jeder Prompt-Änderung lädt ComfyUI das Modell neu von der Platte."
        ),
        "pros": ["Video mit Stereoton (Stimmen, Geräusche, Musik)",
                 "Bestes Bild in 1080p: zwei Durchgänge mit NVIDIAs Refiner, 5,2 s in 6,4 min (RTX 5060 Ti)",
                 "5 bis 15 s am Stück, 24 fps", "Startbild als erstes Bild",
                 "Folgte im Test der Beschreibung genauer als LTX-2.5",
                 "16 statt 20 Schritte sparen ein Fünftel (in 1080p praktisch dasselbe Video)"],
        "cons": ["Lizenz: ohne eigene Lizenz von MiniMax in der EU, Großbritannien, Südkorea und den USA verboten, "
                 "auch privat und samt der Ergebnisse",
                 "Rund 37 GB Download",
                 "„Bestes Bild“ braucht zwei Zusatzdateien (4,5 GB) und rund 37 GB Arbeitsspeicher; ein Durchgang in 1080p "
                 "bringt kaum mehr Detail als 768p",
                 "Ruhiger als LTX-2.5: Köpfe, Körper und Mimik bewegen sich deutlich weniger",
                 "Gesichter zerfallen in weiten Einstellungen (Bericht)"],
        "features": FEATURES,
    },
    {
        "id": MODEL_ID_REF,
        "name": "MiniMax H3 Referenz (INT8, mit Ton)",
        "kind": "video",
        "family": FAMILY_REF,
        "workflow": WORKFLOW_REF,
        "files": [
            {"repo": REPO, "file": "diffusion_models/minimax_h3_ref2va_pruned_int8_convrot.safetensors",
             "target": "diffusion_models"},
            # Text-Encoder und VAEs teilt sie mit der FL2VA-Fassung.
            {"repo": REPO, "file": "text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors",
             "target": "text_encoders"},
            {"repo": REPO, "file": "vae/minimax_h3_video_vae_int8_convrot.safetensors", "target": "vae"},
            {"repo": REPO, "file": "vae/minimax_h3_audio_vae_fp32.safetensors", "target": "vae"},
            {"repo": TELA_NVFP4_REPO, "file": "dit/minimax-h3-ref2va-nvfp4.safetensors", "target": "diffusion_models",
             "revision": TELA_NVFP4_REV, "optional": TELA_NVFP4, "min_compute": 12.0, "tela": True},
            {"repo": TELA_INT4_REPO, "file": "dit/minimax-h3-ref2va-int4.safetensors", "target": "diffusion_models",
             "revision": TELA_INT4_REV, "optional": TELA_INT4, **TELA_INT4_LIMITS},
        ],
        "size_gb": 37.32,
        "model_gb": 19.53,
        "vram_gb": 14,
        "license": "MiniMax H3 Community License",
        "commercial_ok": False,
        "warning": WARNING,
        "license_badge": LICENSE_BADGE,
        "output_badge": OUTPUT_BADGE,
        "best_for": "Video mit Stereoton aus Text und Referenzbildern (Figur, Gesicht)" + TEMPO_NOTE,
        "description": (
            "Die Referenz-Fassung von MiniMax H3 (Ref2VA, eigene Gewichte): bis zu 9 Referenzbilder legen Figur, "
            "Gesicht oder Stil fest, im Prompt als <Picture 1>, <Picture 2> … angesprochen; die Szene selbst entsteht "
            "aus dem Text, ohne Startbild. Bild und Stereoton in einem Durchgang, 24 fps, 5 bis 15 s.\n\n"
            "Graph nach ComfyUIs Vorlage video_minimax_h3_r2v: 20 Schritte res_multistep ohne CFG, Zeitplan beta (laut "
            "Vorlage bei Referenzen besser als simple), Referenzen in voller Größe bis 2048 px (ref_image_size max, "
            "stärkere Identität). Laut Vorlage reagiert diese Fassung stark auf die Wortwahl.\n\n"
            "Seit 1.8.5 nimmt sie dazu ein Vorlagenvideo (Weg „Layout/Blocking“): Ein graues Blocking, etwa aus Blender, "
            "gibt Kamera, Timing und Bewegung vor, die Referenzbilder Figuren und Look; im Prompt heißt es <Video 1>. "
            "Andere Bildraten rechnet NVAI-open auf 24 fps um, der Clip ist höchstens so lang wie das Video.\n\n"
            "Gemessen auf einer RTX 5060 Ti 16 GB: 5,2 s in 768 × 1344 mit vier Referenzbildern in 300 s (tela, "
            "NVFP4). Ein Gesicht aus zwei Referenzbildern "
            "blieb im Test über den ganzen Clip gleich; der Hintergrund einer Referenz wanderte ins Bild. "
            "Text-Encoder und VAEs teilt sie mit der FL2VA-Fassung; geladen wird nur der eigene Transformer (21 GB)."
        ),
        "pros": ["Figur oder Gesicht aus Referenzbildern, ohne Startbild",
                 "Gesicht aus Referenzbildern im Test über den ganzen Clip gehalten",
                 "Video mit Stereoton in einem Durchgang", "Bis zu 9 Referenzbilder",
                 "Kamera und Bewegung aus einem Vorlagenvideo (graues Blocking)"],
        "cons": ["Lizenz: ohne eigene Lizenz von MiniMax in der EU, Großbritannien, Südkorea und den USA verboten, "
                 "auch privat und samt der Ergebnisse",
                 "Weitere 21 GB",
                 "Reagiert stark auf die Wortwahl (laut Vorlage)",
                 "Hintergrund einer Referenz kann ins Bild wandern (Test)"],
        "features": FEATURES_REF,
    },
    {
        "id": MODEL_ID_FAST,
        "name": "MiniMax H3 FastH3 8 Schritte (INT8, mit Ton)",
        "kind": "video",
        "family": "minimax_h3_fast",
        "workflow": WORKFLOW_FAST,
        "files": [
            {"repo": FASTH3_REPO, "file": "diffusion_models/fastvideo_fasth3_8step_v2_pruned_int8_convrot.safetensors",
             "target": "diffusion_models"},
            # Text-Encoder und VAEs wie MiniMax H3
            {"repo": REPO, "file": "text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors",
             "target": "text_encoders"},
            {"repo": REPO, "file": "vae/minimax_h3_video_vae_int8_convrot.safetensors", "target": "vae"},
            {"repo": REPO, "file": "vae/minimax_h3_audio_vae_fp32.safetensors", "target": "vae"},
        ],
        "size_gb": 38.42,
        "model_gb": 20.61,
        "vram_gb": 14,
        "license": "MiniMax H3 Community License",
        "commercial_ok": False,
        "warning": WARNING,
        "license_badge": LICENSE_BADGE,
        "output_badge": OUTPUT_BADGE,
        "best_for": "Schnell mit Ton aus Text oder Startbild, fest 8 Schritte, kaum Zeitlupe",  # gemessen, ohne TEMPO_NOTE
        "description": (
            "FastVideo FastH3 8-Step V2: ein DMD2-destillierter MiniMax-H3-Checkpoint (FastVideo mit Nuva Lab und "
            "NVIDIAs FastGen), Bild und Ton in genau 8 Schritten. Nur Text und Startbild (FL2VA), keine Referenzen. Er "
            "rechnet mit Video Sparse Attention (VSA) über eigene to_gate_compress-Schichten, Shift 10/3, res_multistep; "
            "NVAI-open setzt das fest wie ComfyUIs Vorlage. Laut ComfyUI tauscht FastH3 etwas Bewegungs- und Tonqualität "
            "gegen Tempo: für Entwürfe. Text-Encoder und VAEs teilt er mit MiniMax H3."
        ),
        "pros": ["8 Schritte und Video Sparse Attention fest eingebaut", "Video mit Stereoton in einem Durchgang"],
        "cons": ["Lizenz: ohne eigene Lizenz von MiniMax in der EU, Großbritannien, Südkorea und den USA verboten, "
                 "auch privat und samt der Ergebnisse",
                 "Weitere 22 GB", "Etwas schwächere Bewegung und schwächerer Ton (laut ComfyUI)",
                 "Keine Referenzbilder"],
        "features": FEATURES_FAST,
    },
    {
        "id": MODEL_ID_TINY,
        "name": "MiniMax H3-Tiny 17B, 6 Schritte (Referenz, mit Ton)",
        "kind": "video",
        "family": "minimax_h3_tiny",
        "workflow": WORKFLOW_TINY,
        "files": [
            {"repo": TINY_REPO, "file": "minimax_h3_tiny_17b_fewstep_ref2va_bf16.safetensors",
             "target": "diffusion_models"},
            # Text-Encoder und VAEs wie MiniMax H3 (laut H3-Tiny-README aus Comfy-Org/MiniMax-H3)
            {"repo": REPO, "file": "text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors",
             "target": "text_encoders"},
            {"repo": REPO, "file": "vae/minimax_h3_video_vae_int8_convrot.safetensors", "target": "vae"},
            {"repo": REPO, "file": "vae/minimax_h3_audio_vae_fp32.safetensors", "target": "vae"},
        ],
        "size_gb": 50.58,
        "model_gb": 31.88,
        "vram_gb": 14,
        "license": "MiniMax H3 Community License",
        "commercial_ok": False,
        "warning": WARNING,
        "license_badge": LICENSE_BADGE,
        "output_badge": OUTPUT_BADGE,
        "best_for": "Wie die Referenz-Fassung, aber in 6 Schritten: Figur oder Gesicht aus Referenzbildern, mit Ton"
                    + TEMPO_NOTE,
        "description": (
            "H3-Tiny (November 2026): MiniMax H3 Ref2VA, ohne Training von 33 auf 17 Mrd. Parameter beschnitten (8 von "
            "50 Blöcken entfernt) und auf wenige Schritte destilliert (Version 0.1). Wie die Referenz-Fassung: bis zu 9 "
            "Referenzbilder legen Figur, Gesicht oder Stil fest, im Prompt als <Picture 1>, <Picture 2> … angesprochen, "
            "Bild und Stereoton in einem Durchgang, 24 fps, 5 bis 15 s, kein Startbild.\n\n"
            "Gerechnet wie im H3-Tiny-README: 6 Schritte euler ohne CFG, mit dem Lader und den Sigmas aus dem H3-Tiny-Repo "
            "(Apache-2.0, bringt NVAI-open mit). Die Gewichte liegen in bf16 vor (34 GB), auf 16 GB rechnet das Modell "
            "mit Auslagern. Text-Encoder und VAEs teilt es mit MiniMax H3. Die Gewichte sind ein Ableger von MiniMax H3 "
            "und stehen unter dessen Lizenz."
        ),
        "pros": ["6 Schritte statt 20, ohne Turbo-LoRA", "Figur oder Gesicht aus bis zu 9 Referenzbildern",
                 "Video mit Stereoton in einem Durchgang"],
        "cons": ["Lizenz: ohne eigene Lizenz von MiniMax in der EU, Großbritannien, Südkorea und den USA verboten, "
                 "auch privat und samt der Ergebnisse",
                 "Weitere 34 GB (bf16)", "Version 0.1, keine LoRAs"],
        "features": FEATURES_TINY,
    },
]
MODELS += TURBO_LORAS

EN: dict[str, dict[str, Any]] = {
    MODEL_ID: {
        "name": "MiniMax H3 (INT8, with sound)",
        "best_for": "Video with stereo sound from text or a start image, 5 to 15 s, follows the description closely" + TEMPO_NOTE_EN,
        "description": (
            "MiniMax, July 2026. A transformer makes picture and stereo sound (32 kHz) in one pass: voices, sound "
            "effects and music. The full model has 33B parameters; built in is the pruned version (about 20B going "
            "by the file size) in INT8. The text encoder is Qwen3-VL-32B (NVFP4). The open weights are trained at 768p "
            "(short side), 5 to 15 s, 24 fps. This version (FL2VA) takes text and optionally a start image and an end "
            "image.\n\n"
            "“Best picture” (preselected once its two extra files are there) computes a draft at 1280 × 704 and then "
            "NVIDIA's refiner at 1920 × 1056. Measured on an RTX 5060 Ti 16 GB, 5.2 s: 6:26 min in ComfyUI 0.50, 6:35 min "
            "with tela; one pass at 1920 × 1088 11:22 min. 10.1 s in one take: 13:39 min in ComfyUI.\n\n"
            "Graph after ComfyUI's template video_minimax_h3_t2v: 20 steps of res_multistep without CFG. The turbo "
            "LoRAs (8 steps) render twice as fast but are not recommended: at 1080p they lost side action and much "
            "of the sound. Length on the 17k+5 frame grid (124 = 5.2 s).\n\n"
            "In the test MiniMax followed the description more closely than LTX-2.5. Faces fall apart in wide shots: "
            "plan heads about 200 pixels wide or more. After every prompt change ComfyUI loads the model from disk again."
        ),
        "pros": ["Video with stereo sound (voices, effects, music)",
                 "Best picture in 1080p: two passes with NVIDIA's refiner, 5.2 s in 6.4 min (RTX 5060 Ti)",
                 "5 to 15 s in one go, 24 fps", "Start image as the first frame",
                 "Followed the description more closely than LTX-2.5 in the test",
                 "16 instead of 20 steps save a fifth (at 1080p practically the same video)"],
        "cons": ["License: prohibited in the EU, the UK, South Korea and the USA without a separate license from "
                 "MiniMax, private use and the results included",
                 "About 37 GB download",
                 "“Best picture” needs two extra files (4.5 GB) and about 37 GB of system memory; one pass at 1080p brings "
                 "hardly more detail than 768p",
                 "Calmer than LTX-2.5: heads, bodies and faces move clearly less",
                 "Faces fall apart in wide shots (report)"],
        "warning": WARNING_EN,
        "license_badge": LICENSE_BADGE_EN,
        "output_badge": OUTPUT_BADGE_EN,
        "features": {
            "prompt_hint": (
                "The prompt decides most here. Full English sentences in this order: style and shot size, then the start "
                "image as it is (people, objects, how many, light), then what happens in time order, the camera last "
                "(\"The camera holds a static shot.\"). Name only what the start image shows completely, negate nothing. "
                "Spoken words word for word in quotation marks, sounds as \"Audio: …\". “Expand prompt” writes this from "
                "an idea and reads the start image. Several shots: \"[0s-3s] … [3s-5s] …\". 20 steps are preselected (16 "
                "save a fifth); the turbo LoRAs are not recommended." + TEMPO_HINT_EN),
        },
    },
    MODEL_ID_REF: {
        "name": "MiniMax H3 Reference (INT8, with sound)",
        "best_for": "Video with stereo sound from text and reference images (character, face)" + TEMPO_NOTE_EN,
        "description": (
            "The reference version of MiniMax H3 (Ref2VA, its own weights): up to 9 reference images set a character, "
            "a face or a style, addressed in the prompt as <Picture 1>, <Picture 2> …; the scene itself comes from the "
            "text, without a start image. Picture and stereo sound in one pass, 24 fps, 5 to 15 s.\n\n"
            "Graph after ComfyUI's template video_minimax_h3_r2v: 20 steps of res_multistep without CFG, beta schedule "
            "(better than simple with references, says the template), references at full size up to 2048 px "
            "(ref_image_size max, stronger identity). The template says this version reacts strongly to wording.\n\n"
            "Since 1.8.5 it also takes a guide video (path “Layout/Blocking”): a grey blocking, for example from "
            "Blender, sets the camera, timing and motion, the reference images the characters and the look; the "
            "prompt calls it <Video 1>. NVAI-open converts other frame rates to 24 fps; the clip is at most as long "
            "as the video.\n\n"
            "Measured on an RTX 5060 Ti 16 GB: 5.2 s at 768 × 1344 with four reference images in 300 s (tela, NVFP4). "
            "A face from two reference images "
            "stayed the same through the whole clip in the test; the background of one reference moved into the "
            "picture. It shares the text encoder and the VAEs with the FL2VA version; only its own transformer "
            "(21 GB) is downloaded."
        ),
        "pros": ["Character or face from reference images, without a start image",
                 "Face from reference images held through the whole clip in the test",
                 "Video with stereo sound in one pass", "Up to 9 reference images",
                 "Camera and motion from a guide video (grey blocking)"],
        "cons": ["License: prohibited in the EU, the UK, South Korea and the USA without a separate license from "
                 "MiniMax, private use and the results included",
                 "Another 21 GB", "Slow in ComfyUI: 37 min for 9.4 s at 1344 × 576",
                 "Reacts strongly to wording (says the template)",
                 "The background of a reference can move into the picture (test)"],
        "warning": WARNING_EN,
        "license_badge": LICENSE_BADGE_EN,
        "output_badge": OUTPUT_BADGE_EN,
        "features": {
            "prompt_hint": (
                "Address the references in the prompt as <Picture 1>, <Picture 2> … in the order of the images and say "
                "what each one sets (\"the man from <Picture 1>, with exactly his face\"); then scene, action, camera "
                "and sound as with FL2VA. No start image: the whole scene comes from the text. The template says this "
                "version reacts strongly to wording. A guide video (path “Layout/Blocking”, for example a grey blocking) "
                "is <Video 1> in the prompt: bind the characters to the colors of the mannequins (\"the woman from "
                "<Picture 1> is the red figure in <Video 1>\"); without <Video 1> NVAI-open adds that only camera, "
                "timing and motion come from it." + TEMPO_HINT_EN),
        },
    },
}
_TURBO_CONS_EN = ["Not recommended: with the turbo LoRA v1.1 (8 steps) side action (no steam) and much of the sound "
                  "went missing at 1080p; 20 steps are preselected"]
EN[MODEL_ID_FAST] = {
    "name": "MiniMax H3 FastH3 8 steps (INT8, with sound)",
    "best_for": "Fast, with sound, from text or a start image, fixed 8 steps, hardly any slow motion",
    "description": (
        "FastVideo FastH3 8-Step V2: a DMD2-distilled MiniMax H3 checkpoint (FastVideo with Nuva Lab and NVIDIA's "
        "FastGen), picture and sound in exactly 8 steps. Text and start image only (FL2VA), no references. It runs with "
        "video sparse attention (VSA) through its own to_gate_compress layers, shift 10/3, res_multistep; NVAI-open fixes "
        "these like ComfyUI's template. ComfyUI says FastH3 trades some motion and sound quality for speed: for drafts. "
        "It shares the text encoder and the VAEs with MiniMax H3."
    ),
    "pros": ["8 steps and video sparse attention built in", "Video with stereo sound in one pass"],
    "cons": ["License: prohibited in the EU, the UK, South Korea and the USA without a separate license from MiniMax, "
             "private use and the results included",
             "Another 22 GB", "Slightly weaker motion and sound (says ComfyUI)", "No reference images"],
    "warning": WARNING_EN, "license_badge": LICENSE_BADGE_EN, "output_badge": OUTPUT_BADGE_EN,
    "features": {"prompt_hint": (
        "As with the start image version: one block of full English sentences, the scene, a timeline with the camera, "
        "the sound last. The steps are fixed at 8 (the checkpoint is distilled for that)." + TEMPO_HINT_EN)},
}
EN.update({
    "minimax-h3-turbo-fl2v-8step-v1.1-768p": {
        "name": "MiniMax H3 Turbo 8 steps v1.1 768p (start image, lightx2v)",
        "best_for": "Faster: 8 instead of 20 steps for the start image version, trained at 768p",
        "description": (
            "Turbo LoRA by lightx2v (20 October 2026) for the FL2VA version: 8 steps up to 768p, shift 6 (video) / 3 "
            "(sound), as lightx2v recommends for its new start image LoRAs. NVAI-open sets the shift, the euler sampler "
            "and the simple scheduler itself. lightx2v uses the 768p version (v1.0 there) in its own online studio."),
        "pros": ["8 instead of 20 steps"], "cons": _TURBO_CONS_EN,
        "warning": WARNING_EN, "license_badge": LICENSE_BADGE_EN,
    },
    "minimax-h3-turbo-ref2v-8step-v1.1-768p": {
        "name": "MiniMax H3 Turbo 8 steps v1.1 768p (reference, lightx2v)",
        "best_for": "Faster: 8 instead of 20 steps for the reference version, trained at 768p",
        "description": (
            "Turbo LoRA by lightx2v (20 October 2026) for the Ref2VA version: 8 steps up to 768p, shift 12 (video) / 3 "
            "(sound) like all reference LoRAs by lightx2v, references sized \"match\". NVAI-open sets the shift, euler, "
            "simple and \"match\" itself. ComfyUI says turbo LoRAs weaken the references; if a face must hold, use 20 "
            "to 25 steps without a LoRA."),
        "pros": ["8 instead of 20 steps"], "cons": _TURBO_CONS_EN,
        "warning": WARNING_EN, "license_badge": LICENSE_BADGE_EN,
    },
    "minimax-h3-turbo-fl2v-4step-v1.2-768p": {
        "name": "MiniMax H3 Turbo 4 steps v1.2 768p (start image, lightx2v)",
        "best_for": "Fastest: 4 instead of 20 steps for the start image version, up to 768p, cleaner sound",
        "description": (
            "Turbo LoRA by lightx2v (4 September 2026) for the FL2VA version: 4 steps up to 768p, shift 6 (video) / 3 "
            "(sound), euler, with cleaner sound than v1.1 says lightx2v. One user found the picture worse than v1.1 "
            "there; the newer v1.3 is said to run worse with sparse attention than v1.2."),
        "pros": ["4 instead of 20 steps"], "cons": _TURBO_CONS_EN,
        "warning": WARNING_EN, "license_badge": LICENSE_BADGE_EN,
    },
    "minimax-h3-turbo-ref2v-8step-v1.0-768p": {
        "name": "MiniMax H3 Turbo 8 steps v1.0 768p (reference, lightx2v)",
        "best_for": "Faster: 8 instead of 20 steps for the reference version, the predecessor of v1.1",
        "description": (
            "Turbo LoRA by lightx2v (3 September 2026) for the Ref2VA version: 8 steps up to 768p, shift 12 (video) / 3 "
            "(sound), euler, references sized \"match\" (release note). One user at lightx2v found it better than v1.1 "
            "(speech and prompt following)."),
        "pros": ["8 instead of 20 steps"], "cons": _TURBO_CONS_EN,
        "warning": WARNING_EN, "license_badge": LICENSE_BADGE_EN,
    },
    "minimax-h3-turbo-ref2v-4step-v1.0-768p": {
        "name": "MiniMax H3 Turbo 4 steps v1.0 768p (reference, lightx2v)",
        "best_for": "Fastest: 4 instead of 20 steps for the reference version, up to 768p",
        "description": (
            "Turbo LoRA by lightx2v (20 October 2026) for the Ref2VA version: 4 steps up to 768p, shift 12 / 3 like all "
            "reference LoRAs by lightx2v, references sized \"match\". ComfyUI says turbo costs face and sound with "
            "references; one user reported blurry, jittery pictures with this version at lightx2v."),
        "pros": ["4 instead of 20 steps"], "cons": _TURBO_CONS_EN,
        "warning": WARNING_EN, "license_badge": LICENSE_BADGE_EN,
    },
    "minimax-h3-turbo-fl2v-8step-v1.0": {
        "name": "MiniMax H3 Turbo 8 steps v1.0 (start image, lightx2v)",
        "best_for": "Faster: 8 instead of 20 steps for the start image version, trained at 544p",
        "description": (
            "The turbo LoRA from ComfyUI's template (lightx2v v1.0): 8 steps (4 also work, says lightx2v), trained at "
            "544p with shift 12 / 3. Chosen as a LoRA, NVAI-open runs it like lightx2v with euler; only with "
            "steps ≤ 8 and no LoRA chosen does the start image version use the same file like ComfyUI's template "
            "(res_multistep)."),
        "pros": ["8 instead of 20 steps"], "cons": _TURBO_CONS_EN,
        "warning": WARNING_EN, "license_badge": LICENSE_BADGE_EN,
    },
})
EN[PIKA_FL2VA] = {
    "name": "Pika H3 Flex (start image, Pika Labs)",
    "best_for": "More natural motion without slow motion, camera moves and cuts by time, in 6 steps",
    "description": (
        "Adapter by Pika Labs (29 October 2026) for the FL2VA version of MiniMax H3, as in ComfyUI's template "
        "video_pika_h3_flex_fl2va: strength 1, six fixed steps, the lcm sampler, without CFG. According to Pika Labs "
        "the picture moves in real time instead of slow motion, follows camera moves and several shots with times "
        "(\"0-3 s: …\") and creates the sound with it. It is a derivative of MiniMax H3 and under its license."),
    "pros": ["6 instead of 20 steps", "According to Pika Labs, motion in real time instead of slow motion"],
    "cons": ["New in NVAI-open, measured once so far"],
    "warning": WARNING_EN, "license_badge": LICENSE_BADGE_EN,
}
EN[MODEL_ID_TINY] = {
    "name": "MiniMax H3-Tiny 17B, 6 steps (reference, with sound)",
    "best_for": "Like the reference version, but in 6 steps: a character or face from reference images, with sound"
                + TEMPO_NOTE_EN,
    "description": (
        "H3-Tiny (November 2026): MiniMax H3 Ref2VA pruned without training from 33 to 17 billion parameters (8 of 50 "
        "blocks removed) and distilled to a few steps (version 0.1). Like the reference version: up to 9 reference "
        "images set the character, face or style, addressed in the prompt as <Picture 1>, <Picture 2> …, picture and "
        "stereo sound in one pass, 24 fps, 5 to 15 s, no start image.\n\n"
        "Run as in the H3-Tiny README: 6 steps of euler without CFG, with the loader and the sigmas from the H3-Tiny "
        "repository (Apache-2.0, included with NVAI-open). The weights are bf16 (34 GB); on 16 GB the model runs with "
        "offloading. It shares the text encoder and VAEs with MiniMax H3. The weights are a derivative of MiniMax H3 "
        "and under its license."),
    "pros": ["6 steps instead of 20, without a turbo LoRA", "A character or face from up to 9 reference images",
             "Video with stereo sound in one pass"],
    "cons": ["License: prohibited in the EU, the UK, South Korea and the USA without a separate license from MiniMax, "
             "private use and the results included",
             "Another 34 GB (bf16)", "Version 0.1, no LoRAs"],
    "features": {"prompt_hint": (
        "As with the reference version: address the references in the prompt as <Picture 1>, <Picture 2> … and say "
        "what each one sets; then scene, action, camera and sound. No start image. The steps are fixed at 6 (the "
        "checkpoint is distilled to them)." + TEMPO_HINT_EN)},
    "warning": WARNING_EN, "license_badge": LICENSE_BADGE_EN, "output_badge": OUTPUT_BADGE_EN,
}
# Gemessene Zeiten auch auf Englisch (registry.localized fuehrt features zusammen)
for _id in [MODEL_ID, MODEL_ID_REF, MODEL_ID_FAST, MODEL_ID_TINY] + [e["id"] for e in TURBO_LORAS]:
    EN[_id].setdefault("features", {})["tested"] = TESTED_EN.get(_id, "")
EN[MODEL_ID]["features"]["tested"] = TELA_TESTED_EN


def _turbo(entry: dict[str, Any], p: dict[str, Any]) -> dict[str, Any]:
    """Schritte, Shift, Sampler …: fest beim destillierten Checkpoint (features.distilled, FastH3), sonst features.turbo
    der am Auftrag gewaehlten Turbo-LoRA, sonst leer."""
    from . import registry

    if (entry.get("features") or {}).get("distilled"):
        return entry["features"]["distilled"]
    for ref in p.get("loras") or []:
        e = registry.get_entry(str(ref.get("model_id") or ""))
        if e and (e.get("features") or {}).get("turbo"):
            return e["features"]["turbo"]
    return {}


def _steps(turbo: dict[str, Any], p: dict[str, Any]) -> int:
    # Destillierte Checkpoints (FastH3) sind auf genau ihre Schrittzahl trainiert: dann gilt nur diese.
    return int(turbo["steps"] if turbo.get("fixed") else p.get("steps") or turbo.get("steps") or STEPS)


def run_meta(entry: dict[str, Any], p: dict[str, Any]) -> dict[str, Any]:
    """Was der Lauf wirklich nimmt, fuer die Angaben am Ergebnis: Schritte (Turbo-LoRA bzw. destilliert), CFG 1 (das
    Modell ist CFG-destilliert), Sparse Attention und INT8-Attention."""
    turbo = _turbo(entry, p)
    out = {"steps": _steps(turbo, p), "cfg": 1.0,
           "sparse_attention": p.get("sparse_attention") or turbo.get("sparse"),
           "int8_attention": bool(p.get("int8_attention")),
           "step_cache": "forecast" if caches_steps(turbo, p) else None}
    if p.get("quality") == REFINE:  # „Bestes Bild“: Größe des ersten Durchgangs und die Stufen des zweiten
        from . import tela
        out["refine"] = {**({} if p.get("draft") else refine_meta(str(p.get("refine_way") or "soft"))),
                         "draft": list(tela.refine_sizes(p.get("width"), p.get("height"))[0])}
    return out


def refine_meta(way: str) -> dict[str, Any]:
    from . import tela
    return {"way": way, "steps": len(REFINE_SIGMAS[way].split(",")) - 1, "strength": tela.REFINE_WAYS[way]["strength"]}


def caches_steps(turbo: dict[str, Any], p: dict[str, Any]) -> bool:
    """Rechnet dieser Auftrag mit dem Schritt-Cache? Nur ohne Turbo-LoRA und ab workflows.CACHE_MIN_STEPS Schritten."""
    from . import workflows as wf
    return bool(p.get("step_cache")) and not turbo and _steps(turbo, p) >= wf.CACHE_MIN_STEPS


def _shift(g: dict[str, Any], model: list[Any], turbo: dict[str, Any]) -> list[Any]:
    """Shift (Video/Ton), auf den die Turbo-LoRA trainiert ist; ohne Angabe bleibt ComfyUIs Vorgabe 12/3. Haengt am
    UNET-Ausgang: loras.apply setzt die LoRA-Kette spaeter davor (UNET -> LoRA -> Shift)."""
    if not turbo.get("shift"):
        return model
    video, audio = turbo["shift"]
    g["1s"] = {"class_type": "MiniMaxH3SigmaShift", "inputs": {
        "model": model, "shift_video": float(video), "shift_audio": float(audio)}}
    return ["1s", 0]


def _attention(g: dict[str, Any], model: list[Any], p: dict[str, Any], node: str = "1b") -> list[Any]:
    """Dichte Attention in INT8 (comfy-kitchen, ComfyUIs "Model Attention Backend" mit "comfy kitchen attention"); mit
    Sparse Attention gilt sie fuer deren dichte Teile (erste Schritte, kurze Sequenzen). Gemessen: halbiert die Rechenzeit
    wie sol-attn, beide zusammen 6,6 statt 16,8 min (Referenz, Turbo 8)."""
    if not p.get("int8_attention"):
        return model
    g[node] = {"class_type": "ModelAttentionBackend", "inputs": {"model": model, "attention": "comfy kitchen attention"}}
    return [node, 0]


def spark_inputs() -> dict[str, Any]:
    """Eingänge von ComfyUIs BlockSparseAttention für Spark, auch für LTX-2.5 (workflows)."""
    return {"selection": "spark-attn", "selection.keep_percent": SPARK_KEEP, "start_percent": 0.0, "end_percent": 1.0, "dense_blocks": "",
            "min_tokens": 12288, "extra_tokens": 256, "sink_conditioning": "exact_kv_and_rows", "verbose": False}


def _sparse(g: dict[str, Any], model: list[Any], p: dict[str, Any], turbo: dict[str, Any],
            veda_predictor: str = VEDA_PREDICTOR, node: str = "1a") -> list[Any]:
    """Sparse Attention, vor Schritt-Cache, Sampler und Guider. spark-attn: Vorgabe seit ComfyUI 0.50 (SPARK_KEEP). sol-attn: ohne Training (ComfyUIs "Model Sparse Attention", Kernel
    aus comfy-kitchen, laeuft auf der 5060 Ti ohne Triton), ComfyUIs Vorgaben tau 1,3 ab 20 % der Schritte, Ton-Zeilen
    exakt (exact_kv_and_rows). vsa: fest beim
    FastH3-Checkpoint (dessen to_gate_compress-Schichten), keep 10 % ab 20 % laut ComfyUI-Doku. veda: gelernter Praediktor
    (Knotenpaket Veda-on-ComfyUI in custom_nodes, braucht triton-windows; Vorgabe 32 Kacheln je Abfrage), nicht mit
    sol-attn kombinierbar."""
    method = p.get("sparse_attention") or turbo.get("sparse")
    if not method:
        return model
    if method == "veda":
        g["1a"] = {"class_type": "VedaSparseAttention", "inputs": {
            "model": model, "predictor": veda_predictor, "generated_sparsity": VEDA_BUDGET,
            "reference_sparsity": VEDA_BUDGET, "full_attention_layers": "", "full_attention_steps": "", "verbose": False}}
        return ["1a", 0]
    start = SOL_START
    if method == "spark-attn":
        selection, start = {"selection": "spark-attn", "selection.keep_percent": SPARK_KEEP}, 0.0
    elif method == "sol-attn":
        tau = p.get("sparse_tau")
        selection = {"selection": "sol-attn", "selection.tau": float(SOL_TAU if tau is None else tau)}
    elif method == "vsa":
        selection = {"selection": "vsa", "selection.keep_percent": float(turbo.get("keep_percent") or 10.0)}
    else:
        raise ValueError(t(f"Unbekannte Sparse Attention: {method}", f"Unknown sparse attention: {method}"))
    g[node] = {"class_type": "BlockSparseAttention", "inputs": {
        "model": model, **selection, "start_percent": start, "end_percent": 1.0, "dense_blocks": "",
        "min_tokens": 12288, "extra_tokens": 256, "sink_conditioning": "exact_kv_and_rows", "verbose": False}}
    return [node, 0]


def _cache(g: dict[str, Any], model: list[Any], p: dict[str, Any], turbo: dict[str, Any]) -> list[Any]:
    """Schritt-Cache, zuletzt vor Sampler und Guider (workflows.CACHE_NODE)."""
    from . import workflows as wf
    if not caches_steps(turbo, p):
        return model
    g["1c"] = {"class_type": wf.CACHE_NODE, "inputs": {"model": model, **wf.CACHE_VALUES}}
    return ["1c", 0]


def check(entry: dict[str, Any], p: dict[str, Any]) -> None:
    """Prüfungen vor der Rechnung, gemeinsam für ComfyUI und tela (seit 1.9.16): tela rechnete bis dahin mit 16 fps
    bestellte Clips mit 24, 8 Schritte ohne Turbo-LoRA und die Referenz-Fassung ohne Referenz, ohne etwas zu sagen."""
    from . import registry

    fps = float(p.get("fps") or FPS)
    if abs(fps - FPS) > 0.01:
        raise ValueError(t(f"MiniMax H3 rechnet mit {FPS} fps; bitte fps={FPS} angeben.",
                           f"MiniMax H3 runs at {FPS} fps; please pass fps={FPS}."))
    if entry.get("workflow") in (WORKFLOW_REF, WORKFLOW_TINY):
        if not p.get("reference_images") and not p.get("guide_video"):
            raise ValueError(t("Die Referenz-Fassung braucht mindestens ein Referenzbild (reference_asset_ids) oder ein "
                               "Vorlagenvideo (guide_asset_id).",
                               "The reference version needs at least one reference image (reference_asset_ids) or a "
                               "guide video (guide_asset_id)."))
        if p.get("start_image"):
            raise ValueError(t("Die Referenz-Fassung nimmt kein Startbild; das Bild als Referenz übergeben.",
                               "The reference version takes no start image; pass the image as a reference."))
        return
    turbo = _turbo(entry, p)
    steps = _steps(turbo, p)
    if steps <= TURBO_STEPS and not turbo and not registry.optional_status(entry).get(TURBO):
        raise ValueError(t(f"Für {steps} Schritte fehlt die Turbo-LoRA; ohne sie {STEPS} Schritte.",
                           f"{steps} steps need the turbo LoRA; without it use {STEPS} steps."))


def _head(entry: dict[str, Any], p: dict[str, Any], workflow: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """Gemeinsamer Anfang beider Wege: Pruefungen, Format auf dem 32er-Raster, Laenge auf 17k+5, die vier Lader."""
    from . import workflows as wf  # erst hier: workflows laedt diese Datei beim Import

    check(entry, p)
    turbo = _turbo(entry, p)
    v = {"seed": wf._seed(p), "fps": FPS,
         "width": max(256, int(p.get("width") or BEST_SIZE[0]) // 32 * 32),
         "height": max(256, int(p.get("height") or BEST_SIZE[1]) // 32 * 32),
         "frames": wf.normalize_frames(int(p.get("frames") or DEFAULT_FRAMES), workflow),
         "steps": _steps(turbo, p), "turbo": turbo}
    g: dict[str, Any] = {
        "1": {"class_type": "UNETLoader", "inputs": {
            "unet_name": wf._file_by_target(entry, "diffusion_models"), "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {
            "clip_name": wf._file_by_target(entry, "text_encoders"), "type": "minimax"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": wf._file_by_target(entry, "vae", "video")}},
        "4": {"class_type": "VAELoader", "inputs": {"vae_name": wf._file_by_target(entry, "vae", "audio")}},
    }
    return g, v


def _tail(g: dict[str, Any], v: dict[str, Any], p: dict[str, Any], model: list[Any], scheduler: str) -> None:
    """Gemeinsames Ende: Rauschen, res_multistep (mit Turbo-LoRA deren Sampler), BasicGuider ohne CFG auf Knoten 8
    (Conditioning, Latent), beide VAEs dekodieren dasselbe Latent, der Ton geht wie bei LTX-2.5 durch den Limiter ins
    MP4."""
    from . import workflows as wf

    g["9"] = {"class_type": "RandomNoise", "inputs": {"noise_seed": v["seed"]}}
    g["10"] = {"class_type": "KSamplerSelect", "inputs": {
        "sampler_name": v["turbo"].get("sampler") or "res_multistep"}}
    if v["turbo"].get("sigmas_node"):
        # Destillierter Checkpoint mit eigenem Stufenraster (H3-Tiny: linspace(1, 0, n+1) bei Shift 12)
        g["11"] = {"class_type": v["turbo"]["sigmas_node"], "inputs": {"steps": v["steps"]}}
    elif v["turbo"].get("sigmas"):
        # Turbo-LoRA mit eigenen, festen Sigmas (Pika H3 Flex): statt Scheduler und Shift genau diese Stufen
        g["11"] = {"class_type": "ManualSigmas", "inputs": {"sigmas": v["turbo"]["sigmas"]}}
    else:
        g["11"] = {"class_type": "BasicScheduler", "inputs": {
            "model": model, "scheduler": scheduler, "steps": v["steps"], "denoise": 1.0}}
    g["12"] = {"class_type": "BasicGuider", "inputs": {"model": model, "conditioning": ["8", 0]}}
    g["13"] = {"class_type": "SamplerCustomAdvanced", "inputs": {
        "noise": ["9", 0], "guider": ["12", 0], "sampler": ["10", 0], "sigmas": ["11", 0],
        "latent_image": ["8", 1]}}
    g["14"] = {"class_type": "VAEDecode", "inputs": {"samples": ["13", 0], "vae": ["3", 0]}}
    g["15"] = {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["13", 0], "vae": ["4", 0]}}
    g["15l"] = wf.video_audio_lift(["15", 0])  # leise Szenen auf die Mindestlautheit
    g["16"] = {"class_type": "NVAIAudioLimiter", "inputs": {
        "audio": ["15l", 0], "ceiling_db": wf.VIDEO_AUDIO_CEILING_DB, "lookahead_ms": 5.0, "release_ms": 80.0}}
    g["17"] = {"class_type": "CreateVideo", "inputs": {"images": ["14", 0], "fps": v["fps"], "audio": ["16", 0]}}
    crf = p.get("crf")
    g["18"] = {"class_type": "SaveVideo", "inputs": {
        "video": ["17", 0], "filename_prefix": "nvai_video", "format": "mp4",
        "format.codec": "h264", "format.codec.encoding": "re-encode",
        "format.codec.encoding.crf": float(wf.VIDEO_CRF if crf is None else crf)}}


def build(entry: dict[str, Any], p: dict[str, Any]) -> tuple[dict[str, Any], int]:
    """FL2VA wie die Vorlage video_minimax_h3_t2v: UNET (+ Turbo-LoRA bei steps <= 8), MiniMaxH3ImageToVideo mit
    optionalem erstem Bild liefert Conditioning und das gemeinsame Bild-Ton-Latent."""
    from . import registry, workflows as wf

    if p.get("ripple"):
        return build_ripple(entry, p)
    if p.get("quality") == REFINE:
        return build_refine(entry, p)
    g, v = _head(entry, p, WORKFLOW)
    # Die eingebaute Turbo-LoRA (ComfyUIs Vorlage) nur ohne am Auftrag gewaehlte Turbo-LoRA
    turbo = v["steps"] <= TURBO_STEPS and not v["turbo"]
    model: list[Any] = ["1", 0]
    if turbo:
        g["5"] = {"class_type": "LoraLoaderModelOnly", "inputs": {
            "model": ["1", 0], "lora_name": wf._file_by_target(entry, "loras", TURBO), "strength_model": 1.0}}
        model = ["5", 0]
    cond: dict[str, Any] = {"clip": ["2", 0], "vae": ["3", 0], "prompt": p["prompt"],
                            "width": v["width"], "height": v["height"], "length": v["frames"]}
    if p.get("start_image"):
        # Der Knoten zieht das erste Bild ohne Zuschnitt auf das Format; vorher mittig zuschneiden, sonst verzerrt.
        g["6"] = {"class_type": "LoadImage", "inputs": {"image": p["start_image"]}}
        g["7"] = {"class_type": "ImageScale", "inputs": {
            "image": ["6", 0], "upscale_method": "lanczos", "width": v["width"], "height": v["height"],
            "crop": "center"}}
        cond["first_frame"] = ["7", 0]
    if p.get("end_image"):
        g["6e"] = {"class_type": "LoadImage", "inputs": {"image": p["end_image"]}}
        g["7e"] = {"class_type": "ImageScale", "inputs": {
            "image": ["6e", 0], "upscale_method": "lanczos", "width": v["width"], "height": v["height"],
            "crop": "center"}}
        cond["last_frame"] = ["7e", 0]
    g["8"] = {"class_type": "MiniMaxH3ImageToVideo", "inputs": cond}
    model = _cache(g, _sparse(g, _attention(g, _shift(g, model, v["turbo"]), p), p, v["turbo"]), p, v["turbo"])
    _tail(g, v, p, model, v["turbo"].get("scheduler") or "simple")
    return g, v["seed"]


def build_refine(entry: dict[str, Any], p: dict[str, Any]) -> tuple[dict[str, Any], int]:
    """„Bestes Bild“ in ComfyUI (seit 1.13.0, ab ComfyUI 0.50): derselbe Ablauf wie tela._run_refine in einem Graphen. Durchgang 1
    rechnet zwei Drittel der Seiten (Bewegung, Lippen, Ton), der Latent-Upscaler hebt das Ergebnis auf die volle Größe, Durchgang 2
    zeichnet mit NVIDIAs Refiner feine Details nach. Bilder aus Durchgang 2, Ton aus Durchgang 1.

    Dazwischen sichert NVAILatentCheckpoint das vergrößerte Latent (p.resume_dir): Ein abgebrochener Auftrag rechnet nur noch den
    zweiten Durchgang, ein Entwurf (p.draft) hört hier auf, sein „Final“ beginnt hier (p.stage_latent), und „Finalisieren“ rechnet
    von hier aus noch einmal mit NVIDIAs vollen Stufen (p.refine_way = "full")."""
    from . import resume, tela, workflows as wf

    small, final = tela.refine_sizes(p.get("width"), p.get("height"))
    way = str(p.get("refine_way") or "soft")
    g, seed = build(entry, {**p, "quality": None, "width": small[0], "height": small[1]})
    stage_tag = resume.tag(entry["id"], p, "pass1", seed=seed, small=list(small), final=list(final))
    ready = p.get("stage_latent") or resume.saved(p, "pass1", stage_tag)
    if ready:
        for k in ("5", "7", "7e", "8", "1s", "1b", "1a", "1c", "10", "11", "12", "13"):  # der erste Durchgang ist schon da
            g.pop(k, None)
        g["22"] = {"class_type": wf.LOAD_CHECKPOINT_NODE, "inputs": {"path": str(ready)}}
        first: list[Any] = ["22", 0]
    else:
        g["20"] = {"class_type": "LatentUpscaleModelLoader", "inputs": {
            "model_name": UPSCALER_FILE}}
        g["21"] = {"class_type": "MiniMaxH3LatentUpscaleWithModel", "inputs": {
            "model": ["20", 0], "samples": ["13", 0], "width": final[0], "height": final[1]}}
        first = ["21", 0]
        if path := resume.stage_path(p, "pass1"):
            g["22"] = {"class_type": wf.CHECKPOINT_NODE, "inputs": {
                "latent": first, "path": path, "tag": stage_tag, "label": "1/2"}}
            first = ["22", 0]
    g["15"]["inputs"]["samples"] = first
    if p.get("draft"):
        g["14"]["inputs"]["samples"] = first  # weich, aber in der Größe des fertigen Clips
        for k in ("9",) if ready else ():
            g.pop(k, None)
        return g, seed
    g["23"] = {"class_type": "LoraLoaderModelOnly", "inputs": {
        "model": ["1", 0], "lora_name": REFINER_FILE, "strength_model": tela.REFINE_WAYS[way]["strength"]}}
    model = _sparse(g, _attention(g, ["23", 0], p, "24"), p, {}, node="25")
    cond: dict[str, Any] = {"clip": ["2", 0], "vae": ["3", 0], "prompt": p["prompt"], "width": final[0], "height": final[1],
                            "length": wf.normalize_frames(int(p.get("frames") or DEFAULT_FRAMES), WORKFLOW)}
    for source, scaled, key in (("6", "26", "first_frame"), ("6e", "26e", "last_frame")):
        if source in g:
            g[scaled] = {"class_type": "ImageScale", "inputs": {
                "image": [source, 0], "upscale_method": "lanczos", "width": final[0], "height": final[1], "crop": "center"}}
            cond[key] = [scaled, 0]
    g["27"] = {"class_type": "MiniMaxH3ImageToVideo", "inputs": cond}
    g["28"] = {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}}
    g["29"] = {"class_type": "ManualSigmas", "inputs": {"sigmas": REFINE_SIGMAS[way]}}
    g["30"] = {"class_type": "BasicGuider", "inputs": {"model": model, "conditioning": ["27", 0]}}
    g["31"] = {"class_type": "SamplerCustomAdvanced", "inputs": {
        "noise": ["9", 0], "guider": ["30", 0], "sampler": ["28", 0], "sigmas": ["29", 0], "latent_image": first}}
    g["14"]["inputs"]["samples"] = ["31", 0]
    return g, seed


def refine_loras(g: dict[str, Any], files: list[dict[str, Any]]) -> None:
    """Zweiter Durchgang von „Bestes Bild“: dieselben LoRAs wie im ersten, aber ohne Turbo-LoRA. Der Refiner hat seine eigenen
    Stufen (wie tela._lora_args). Nach loras.apply aufrufen, das alle an den gemeinsamen Lader hängt."""
    from . import registry
    keep = [lo for lo in files
            if not ((registry.get_entry(lo["model_id"]) or {}).get("features") or {}).get("turbo")]
    if "23" not in g or len(keep) == len(files):
        return
    model: list[Any] = ["1", 0]
    for i, lo in enumerate(keep):
        g[f"lora_23_{i}"] = {"class_type": "LoraLoaderModelOnly", "inputs": {
            "model": model, "lora_name": lo["file"], "strength_model": float(lo.get("strength", 1.0))}}
        model = [f"lora_23_{i}", 0]
    g["23"]["inputs"]["model"] = model


# H3 Ripple (seit 1.9.4): der Prompt aus WepeNerds Vorlage, wörtlich (ripple_core.DEFAULT_PROMPT). Die Änderung kommt aus
# den bearbeiteten Bildern, nicht aus dem Text.
RIPPLE_PROMPT = (
    "Edit propagation: each edited frame shows exactly how that moment of the video should look after the edit. "
    "Apply the same changes to every frame of the clip, before, between and after the edited frames, so the edit "
    "stays consistent through the whole video. Keep the guide video's motion, timing, camera movement, composition "
    "and all unedited content unchanged."
)
RIPPLE_STEPS = 6  # WepeNerds Vorlage: lcm, BasicScheduler simple, 6 Schritte, CFG 1, beide LoRAs mit Stärke 1


def ripple_sparse(p: dict[str, Any]) -> str | None:
    """Ripple rechnet sechs Schritte und ist mit sol-attn gemessen; spark-attn aus der Vorwahl wird hier dazu."""
    return "sol-attn" if p.get("sparse_attention") == "spark-attn" else p.get("sparse_attention")


def build_ripple(entry: dict[str, Any], p: dict[str, Any]) -> tuple[dict[str, Any], int]:
    """H3 Ripple (seit 1.9.4): bearbeitete Bilder eines Clips auf den ganzen Clip übertragen.
    WN_RippleClip lädt das Fenster aus dem Video (im Eingangsordner von ComfyUI) samt Marken mit den bearbeiteten
    Bildern, WN_RippleApply baut daraus Conditioning und Bild-Ton-Latent für die FL2VA-Fassung mit der Pika-Flex- und
    der Ripple-LoRA; WN_RippleOutput schneidet auf den Bildinhalt und gibt den Ton der Quelle, der unverändert ins MP4
    geht (kein Limiter). Beschleuniger wie sonst bei H3 (INT8-Attention, sol-attn), wenn der Auftrag sie setzt."""
    import json as _json

    from . import registry, workflows as wf

    r = p["ripple"]
    seed = wf._seed(p)
    pika = registry.get_entry(PIKA_FL2VA)
    ripple = registry.get_entry(RIPPLE_LORA)
    if not pika or not ripple:
        raise ValueError(t("Für Ripple fehlen Katalogeinträge.", "Ripple catalog entries are missing."))
    g: dict[str, Any] = {
        "1": {"class_type": "UNETLoader", "inputs": {
            "unet_name": wf._file_by_target(entry, "diffusion_models"), "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {
            "clip_name": wf._file_by_target(entry, "text_encoders"), "type": "minimax"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": wf._file_by_target(entry, "vae", "video")}},
        "5": {"class_type": "LoraLoaderModelOnly", "inputs": {
            "model": ["1", 0], "lora_name": Path(pika["files"][0]["file"]).name, "strength_model": 1.0}},
        "6": {"class_type": "LoraLoaderModelOnly", "inputs": {
            "model": ["5", 0], "lora_name": Path(ripple["files"][0]["file"]).name, "strength_model": 1.0}},
        "20": {"class_type": "WN_RippleClip", "inputs": {
            "video": r["video"], "duration": float(r["duration"]), "megapixels": float(r["megapixels"]),
            "window_start": int(r["window_start"]),
            "markers": _json.dumps(r["markers"], separators=(",", ":")),
            "crop": "", "allow_upscale": False, "resize_method": "lanczos", "output_width": 0, "output_height": 0}},
        "8": {"class_type": "WN_RippleApply", "inputs": {
            "clip": ["2", 0], "vae": ["3", 0], "ripple": ["20", 1], "prompt": RIPPLE_PROMPT}},
    }
    model = _sparse(g, _attention(g, ["6", 0], p), {**p, "sparse_attention": ripple_sparse(p)}, {})
    g["9"] = {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}}
    g["10"] = {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "lcm"}}
    g["11"] = {"class_type": "BasicScheduler", "inputs": {
        "model": model, "scheduler": "simple", "steps": RIPPLE_STEPS, "denoise": 1.0}}
    g["12"] = {"class_type": "BasicGuider", "inputs": {"model": model, "conditioning": ["8", 0]}}
    g["13"] = {"class_type": "SamplerCustomAdvanced", "inputs": {
        "noise": ["9", 0], "guider": ["12", 0], "sampler": ["10", 0], "sigmas": ["11", 0], "latent_image": ["8", 1]}}
    g["14"] = {"class_type": "VAEDecode", "inputs": {"samples": ["13", 0], "vae": ["3", 0]}}
    g["21"] = {"class_type": "WN_RippleOutput", "inputs": {"images": ["14", 0], "ripple": ["20", 1], "save": "nothing"}}
    g["17"] = {"class_type": "CreateVideo", "inputs": {"images": ["21", 0], "fps": float(FPS), "audio": ["21", 1]}}
    crf = p.get("crf")
    g["18"] = {"class_type": "SaveVideo", "inputs": {
        "video": ["17", 0], "filename_prefix": "nvai_video", "format": "mp4",
        "format.codec": "h264", "format.codec.encoding": "re-encode",
        "format.codec.encoding.crf": float(wf.VIDEO_CRF if crf is None else crf)}}
    return g, seed


def build_ref(entry: dict[str, Any], p: dict[str, Any]) -> tuple[dict[str, Any], int]:
    """Ref2VA wie die Vorlage video_minimax_h3_r2v: MiniMaxH3ReferenceToVideo mit den Referenzbildern als
    ref_images.ref_image_0 … (im Prompt <Picture 1> …), beiden VAEs und ref_image_size max; Zeitplan beta. Seit 1.8.5
    dazu ein Vorlagenvideo als ref_videos.ref_video_0 (<Video 1>), das Kamera und Bewegung vorgibt."""
    refs = p.get("reference_images") or []
    guide = p.get("guide_video")
    g, v = _head(entry, p, WORKFLOW_REF)
    turbo = v["turbo"]
    # Mit Turbo-LoRA die Referenzgroesse ihres Trainings ("match"), sonst volle Groesse fuer staerkere Identitaet
    cond: dict[str, Any] = {"clip": ["2", 0], "vae": ["3", 0], "audio_vae": ["4", 0], "prompt": p["prompt"],
                            "width": v["width"], "height": v["height"], "length": v["frames"],
                            "ref_image_size": turbo.get("ref_image_size") or REF_IMAGE_SIZE}
    for i, name in enumerate(refs):
        g[f"r{i}"] = {"class_type": "LoadImage", "inputs": {"image": name}}
        cond[f"ref_images.ref_image_{i}"] = [f"r{i}", 0]
    if guide:
        # Vorlagenvideo (seit 1.8.5, mit 24 fps aus jobs._prepare_guide_minimax) als <Video 1>, wahlweise verkleinert
        g["v0"] = {"class_type": "LoadVideo", "inputs": {"file": guide}}
        g["v1"] = {"class_type": "GetVideoComponents", "inputs": {"video": ["v0", 0]}}
        vid: list[Any] = ["v1", 0]
        scale = float(p.get("guide_scale") or GUIDE_SCALE)
        gw, gh = (p.get("guide_size") or [0, 0])[:2]
        if scale < 1.0 and gw and gh:
            g["v2"] = {"class_type": "ImageScale", "inputs": {
                "image": vid, "upscale_method": "area", "crop": "disabled",
                "width": max(32, round(gw * scale / 32) * 32), "height": max(32, round(gh * scale / 32) * 32)}}
            vid = ["v2", 0]
        cond["ref_videos.ref_video_0"] = vid
    g["8"] = {"class_type": "MiniMaxH3ReferenceToVideo", "inputs": cond}
    _tail(g, v, p, _cache(g, _sparse(g, _attention(g, _shift(g, ["1", 0], turbo), p), p, turbo, VEDA_PREDICTOR_REF), p, turbo),
          p.get("scheduler") or turbo.get("scheduler") or REF_SCHEDULER)
    return g, v["seed"]


def build_tiny(entry: dict[str, Any], p: dict[str, Any]) -> tuple[dict[str, Any], int]:
    """H3-Tiny FewStep: der Graph der Referenz-Fassung, geladen mit H3TinyFewStepLoader (Intervall-Zeiteinbettung und
    AdaLN Rang 8 des Checkpoints); die Sigmas setzt _tail aus features.distilled.sigmas_node."""
    g, seed = build_ref(entry, p)
    g["1"] = {"class_type": "H3TinyFewStepLoader", "inputs": {"unet_name": g["1"]["inputs"]["unet_name"]}}
    return g, seed


FRAME_GRID = {WORKFLOW: (FRAME_STEP, FRAME_REST), WORKFLOW_REF: (FRAME_STEP, FRAME_REST),
              WORKFLOW_FAST: (FRAME_STEP, FRAME_REST), WORKFLOW_TINY: (FRAME_STEP, FRAME_REST)}
BUILDERS = {WORKFLOW: build, WORKFLOW_REF: build_ref, WORKFLOW_FAST: build, WORKFLOW_TINY: build_tiny}


# ------------------------------------------------------------------------------------------------ MiniMax-H3-Image
# Seit 1.9.2: Bildmodell aus dem H3-Video (33 Mrd. Parameter, hier die beschnittene NVFP4-Fassung). Text zu Bild und
# Bearbeiten mit bis zu 16 Referenzbildern, im Prompt <Picture 1>, <Picture 2> …; 6 Schritte euler/simple ohne CFG,
# Arbeitsbereich laut Vorlage 4 bis 20 MP, am besten um 16 MP. Graph nach ComfyUIs Vorlagen image_minimax_h3_image_t2i/_edit ohne Prompt-Ausbauer (für
# Figuren rät die Anleitung davon ab); der Bedingungsknoten skaliert die Referenzen selbst. Text-Encoder dieselbe
# Datei wie beim H3-Video. Eigene Lizenz (MiniMax H3 Image Community License): rote Marken wie beim Video, den Haken
# unter „Modelle“ setzt nur, wer eine Genehmigung hat. Dazu die LoRA „Character Swap“ von akatz-ai: <Picture 1> = Szene,
# <Picture 2> = Figur, laut Karte 6 Schritte, CFG 1, Stärke 1,0, rund 1 MP, getestet mit der INT8-Fassung.
IMAGE_REPO = "Comfy-Org/MiniMax-H3-Image"
SWAP_REPO = "akatz-ai/MiniMax-H3-Image-Character-Swap-LoRA"
WORKFLOW_IMAGE = "minimax_h3_image"
MODEL_ID_IMAGE = "minimax-h3-image-nvfp4"
LORA_ID_SWAP = "minimax-h3-image-character-swap-v1"
LORA_IMAGE = "minimax_h3_image"
IMAGE_LICENSE = "MiniMax H3 Image Community License"
IMAGE_WORKFLOWS = {WORKFLOW_IMAGE}
IMAGE_DEFAULTS = {WORKFLOW_IMAGE: {"steps": 6, "cfg": 1.0, "sampler": "euler", "scheduler": "simple"}}
IMAGE_SIZE = 2048  # ohne Angabe: 2048² (4 MP), die untere Grenze des Arbeitsbereichs
# Größer als andere Bildmodelle (jobs._txt2img prüft features.max_side): 16 MP in 21:9 sind 6272 × 2688
IMAGE_MAX_SIDE = 6272
LORA_BASES[WORKFLOW_IMAGE] = (LORA_IMAGE,)
LORA_LABELS[LORA_IMAGE] = "MiniMax H3-Image"

IMAGE_WARNING = ("Ohne eigene Lizenz von MiniMax in der EU, in Großbritannien, Südkorea und den USA nicht erlaubt, auch "
                 "privat und für alles damit Erzeugte: nichts davon veröffentlichen. Lizenz anfragen, mit dem Formular "
                 "fürs Bildmodell (Konto bei MiniMax nötig): https://platform.minimax.io/console/license. Mit "
                 "Genehmigung unter „Modelle“ den Haken setzen.")
IMAGE_WARNING_EN = ("Not allowed in the EU, the UK, South Korea or the USA without a license of your own from MiniMax, "
                    "private use and everything made with it included: publish nothing from it. Request a license with "
                    "the form for the image model (MiniMax account required): https://platform.minimax.io/console/license. "
                    "With a permission, tick the box under “Models”.")
IMAGE_SIZES = [
    {"label": "2048 × 2048 — 1:1, 4 MP, untere Grenze des Arbeitsbereichs", "w": 2048, "h": 2048},
    {"label": "2880 × 1632 — 1,5 × Videoformat, 4,7 MP, Startbild fürs Video", "w": 2880, "h": 1632},
    {"label": "1632 × 2880 — Hochformat, 4,7 MP", "w": 1632, "h": 2880},
    {"label": "2368 × 1760 — 4:3, 4 MP", "w": 2368, "h": 1760},
    {"label": "3840 × 2176 — 2 × Videoformat, 8,4 MP", "w": 3840, "h": 2176},
    {"label": "1920 × 1088 — Videoformat, 2 MP (im Test genauso treffsicher, nicht schneller)", "w": 1920,
     "h": 1088},
    {"label": "1344 × 768 — 16:9, 1 MP, Character Swap laut LoRA", "w": 1344, "h": 768},
]
SIZE_LABELS.update({
    IMAGE_SIZES[0]["label"]: "2048 × 2048 — 1:1, 4 MP, lower end of the working range",
    IMAGE_SIZES[1]["label"]: "2880 × 1632 — 1.5 × video format, 4.7 MP, start image for a video",
    IMAGE_SIZES[2]["label"]: "1632 × 2880 — portrait, 4.7 MP",
    IMAGE_SIZES[3]["label"]: "2368 × 1760 — 4:3, 4 MP",
    IMAGE_SIZES[4]["label"]: "3840 × 2176 — 2 × video format, 8.4 MP",
    IMAGE_SIZES[5]["label"]: "1920 × 1088 — video format, 2 MP (as accurate in the test, not faster)",
    IMAGE_SIZES[6]["label"]: "1344 × 768 — 16:9, 1 MP, character swap per the LoRA",
})
_IMAGE_HINT = ("Ganze englische Sätze, Stil und Bildart zuerst, dann Motiv, Anordnung, Licht. Referenzbilder heißen im "
               "Prompt <Picture 1>, <Picture 2> … in ihrer Reihenfolge; beim Bearbeiten ist <Picture 1> das Bild selbst. "
               "6 Schritte ohne CFG, der Negativprompt wirkt nicht. Arbeitsbereich 4 bis 20 MP (laut Anleitung am besten um "
               "16 MP); darunter wird es schwächer. Character Swap (LoRA): <Picture 1> = Szene, <Picture 2> = Figur, etwa „Replace the man on "
               "the left in <Picture 1> with the character from <Picture 2>. Keep his position, pose and expression. "
               "Preserve the background and everyone else.“")
_IMAGE_HINT_EN = ("Full English sentences, style and medium first, then subject, layout, light. Reference images are "
                  "<Picture 1>, <Picture 2> … in their order; when editing, <Picture 1> is the image itself. 6 steps "
                  "without CFG, the negative prompt has no effect. Working range 4 to 20 MP (best around 16 MP per the guide); "
                  "smaller gets weaker. "
                  "Character swap (LoRA): <Picture 1> = scene, <Picture 2> = character, e.g. “Replace the man on the "
                  "left in <Picture 1> with the character from <Picture 2>. Keep his position, pose and expression. "
                  "Preserve the background and everyone else.”")
_IMAGE_PLACEHOLDER = ("A cinematic photo in harsh afternoon sunlight: the man from <Picture 1> stands on the hood of the "
                      "car from <Picture 2>, which races across an orange desert towards the camera.")

MODELS.append({
    "id": MODEL_ID_IMAGE,
    "name": "MiniMax H3-Image (NVFP4)",
    "kind": "image",
    "family": "minimax_h3_image",
    "workflow": WORKFLOW_IMAGE,
    "files": [
        {"repo": IMAGE_REPO, "file": "diffusion_models/minimax_h3_image_pruned_nvfp4.safetensors",
         "target": "diffusion_models"},
        # dieselbe Datei wie beim H3-Video (byte-gleich in beiden Paketen von Comfy-Org)
        {"repo": REPO, "file": "text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors", "target": "text_encoders"},
        {"repo": IMAGE_REPO, "file": "vae/minimax_h3_image_vae_fp16.safetensors", "target": "vae"},
    ],
    "size_gb": 29.4,
    "model_gb": 12.54,
    "vram_gb": 14,
    "license": IMAGE_LICENSE,
    "commercial_ok": False,
    "warning": IMAGE_WARNING,
    "license_badge": LICENSE_BADGE,
    "output_badge": OUTPUT_BADGE,
    "best_for": "Bilder aus vielen Referenzen (bis 16): Figuren, Fahrzeuge und Orte in einem Bild, 4 MP in 6 Schritten",
    "description": (
        "MiniMax, November 2026. Bildmodell aus dem H3-Video: Text zu Bild und Bearbeiten mit bis zu 16 "
        "Referenzbildern, im Prompt <Picture 1>, <Picture 2> … Eingebaut ist die beschnittene NVFP4-Fassung (12,5 GB, "
        "für RTX 50). 6 Schritte euler/simple ohne CFG; Arbeitsbereich laut Anleitung 4 bis 20 MP, am besten um 16 MP. "
        "Text-Encoder ist "
        "Qwen3-VL-32B wie beim H3-Video (dieselbe Datei). Graph nach ComfyUIs Vorlagen ohne Prompt-Ausbauer. Mit der "
        "LoRA „Character Swap“ (akatz-ai) tauscht es eine Person im fertigen Bild gegen eine Figur aus einer Referenz."),
    "pros": ["Bis zu 16 Referenzbilder in einem Bild",
             "Hält Fahrtrichtung und Bauweise genauer als FLUX 3 (Test mit zwei Startbildern: 8 von 8 gegen 1 von 4)",
             "6 Schritte ohne CFG",
             "Character-Swap-LoRA: eine Person im Bild gegen eine Figur tauschen, Pose und Licht bleiben"],
    "cons": ["Lizenz: ohne eigene Lizenz von MiniMax in der EU, Großbritannien, Südkorea und den USA nicht erlaubt, "
             "auch privat und samt der Ergebnisse",
             "Großer Download: Text-Encoder 15,7 GB (mit dem H3-Video geteilt), Modell 12,5 GB",
             "Text-Encoder und Modell passen zusammen nicht in 16 GB: rund 7 GB weichen in den geteilten Speicher "
             "aus, zwei Bilder in 1920 × 1088 brauchten 149–165 s (FLUX 3: 116–119 s)",
             "Kräftige Farben und Kontrast mit Schärfesäumen, auch in 8 MP",
             "Ein Bild je Durchgang: mehrere Bilder entstehen nacheinander"],
    "features": {
        "references": 16, "reference_label": "picture", "img2img": False, "mask": False, "outpaint": None,
        "hires": False, "bbox": False, "text_rendering": False, "negative_prompt": False, "upsampler": False,
        "sizes": IMAGE_SIZES, "prompt_hint": _IMAGE_HINT, "placeholder": _IMAGE_PLACEHOLDER,
        "max_side": IMAGE_MAX_SIDE, "recommended": {"size": [IMAGE_SIZE, IMAGE_SIZE]},
    },
})
MODELS.append({
    "id": LORA_ID_SWAP, "name": "MiniMax H3-Image Character Swap v1 (akatz-ai)", "kind": "lora", "family": LORA_IMAGE,
    "workflow": None,
    "files": [{"repo": SWAP_REPO, "file": "h3_image_character_swap_v1.safetensors", "target": "loras"}],
    "size_gb": 0.16, "vram_gb": 0, "trigger": "", "source_url": f"https://huggingface.co/{SWAP_REPO}",
    "license": IMAGE_LICENSE, "commercial_ok": False, "warning": IMAGE_WARNING, "license_badge": LICENSE_BADGE,
    "best_for": "Eine Person im fertigen Bild gegen eine Figur tauschen; Pose, Ausschnitt und Licht bleiben",
    "description": (
        "LoRA von akatz-ai (Rang 16) für MiniMax H3-Image: <Picture 1> ist die Szene, <Picture 2> die Figur (etwa ein "
        "Charakterblatt). Laut Karte 6 Schritte, CFG 1, Stärke 1,0, Prompt-Ausbauer aus, rund 1 MP im Seitenverhältnis "
        "der Szene. Beispiel: „Replace the woman in the dark jacket in <Picture 1> with the character from <Picture "
        "2>. Keep her position, pose, and expression. Preserve the background and everyone else in the scene.“ "
        "Bei mehreren Personen die gemeinte nach Ort, Kleidung oder Tun benennen."),
    "pros": ["Übernimmt Gesicht, Kostüm und Stil der Figur, folgt Pose, Ausschnitt und Licht der Szene"],
    "cons": ["Laut Karte nur mit der INT8-Fassung getestet",
             "Kann Teile der alten Kleidung behalten oder die falsche Person nehmen (laut Karte; im Test blieb "
             "einmal ein Rest der alten Frisur)"],
    "features": {"strength": 1.0, "recommended_for": [MODEL_ID_IMAGE],
                 "tested": "Auf H3-Image NVFP4 getestet: einen Gitarristen gegen die Figur einer Karte getauscht, "
                           "Haltung, Licht und Kamerawinkel blieben; zwei Bilder 1344 × 768 in rund 90 s"},
})

# H3 Ripple (seit 1.9.4): LoRA von WepeNerd, die ein oder
# mehrere bearbeitete Bilder eines Clips auf den ganzen Clip überträgt, mit der Pika-Flex-LoRA und den Ripple-Knoten
# (nodepacks.ensure_wepenerd_ripple). Eigene Familie, damit sie nicht in der normalen LoRA-Wahl steht: ohne die
# Ripple-Knoten tut sie nichts Sinnvolles. Die LoRA nennt keine eigene Lizenz; als Ableger von MiniMax H3 gilt dessen.
RIPPLE_LORA = "minimax-h3-ripple-v1"
RIPPLE_REPO = "WepeNerd/H3_Ripple"
LORA_RIPPLE = "minimax_h3_ripple"
MODELS.append({
    "id": RIPPLE_LORA, "name": "MiniMax H3 Ripple v1 (WepeNerd)", "kind": "lora", "family": LORA_RIPPLE,
    "workflow": None,
    "files": [{"repo": RIPPLE_REPO, "file": "minimax_H3_Ripple-v1.safetensors", "target": "loras"}],
    "size_gb": 0.3, "vram_gb": 0, "trigger": "", "source_url": f"https://huggingface.co/{RIPPLE_REPO}",
    "license": "MiniMax H3 Community License (Ableger; die LoRA nennt keine eigene Lizenz)", "commercial_ok": False,
    "warning": WARNING, "license_badge": LICENSE_BADGE,
    "best_for": "Ein bearbeitetes Bild eines Clips auf den ganzen Clip übertragen, etwa den Greenscreen durch eine Szene "
                "ersetzt; Bewegung, Timing und Ton bleiben",
    "description": (
        "LoRA von WepeNerd (Rang 16) für die FL2VA-Fassung von MiniMax H3, zusammen mit der Pika-Flex-LoRA und WepeNerds "
        "Ripple-Knoten: Man bearbeitet ein oder zwei Bilder des Clips selbst, und H3 überträgt die Änderung auf jedes "
        "Bild davor, dazwischen und danach. Nach WepeNerds Vorlage 6 Schritte, lcm, CFG 1, beide LoRAs mit Stärke 1."),
    "pros": ["Ein bearbeitetes Bild genügt; Bewegung, Kamera und Ton des Clips bleiben"],
    "cons": ["Nur mit der FL2VA-Fassung, der Pika-Flex-LoRA und den Ripple-Knoten",
             "Lizenz: keine eigene Angabe; als Ableger von MiniMax H3 gilt dessen Lizenz",
             "H3 rechnet das ganze Bild mit 1 MP neu; im Test blieb das Gesicht gleich, feine Details wurden weicher"],
    "features": {"strength": 1.0, "recommended_for": [], "ripple": True},
})
EN[RIPPLE_LORA] = {
    "name": "MiniMax H3 Ripple v1 (WepeNerd)",
    "best_for": "Carry an edited frame of a clip over the whole clip, for example the green screen replaced with a "
                "scene; motion, timing and sound stay",
    "description": (
        "LoRA by WepeNerd (rank 16) for the FL2VA version of MiniMax H3, together with the Pika Flex LoRA and WepeNerd's "
        "Ripple nodes: you edit one or two frames of the clip yourself, and H3 carries the change over every frame "
        "before, between and after them. Following WepeNerd's template: 6 steps, lcm, CFG 1, both LoRAs at strength 1."),
    "pros": ["One edited frame is enough; the motion, camera and sound of the clip stay"],
    "cons": ["Only with the FL2VA version, the Pika Flex LoRA and the Ripple nodes",
             "License: none stated; as a derivative of MiniMax H3 its license applies",
             "H3 computes the whole picture anew at 1 MP; in a test the face stayed the same, fine detail got softer"],
    "warning": WARNING_EN, "license_badge": LICENSE_BADGE_EN,
}
EN[MODEL_ID_IMAGE] = {
    "name": "MiniMax H3-Image (NVFP4)",
    "best_for": "Images from many references (up to 16): characters, vehicles and places in one picture, 4 MP in 6 steps",
    "description": (
        "MiniMax, November 2026. Image model derived from the H3 video model: text to image and editing with up to 16 "
        "reference images, referred to in the prompt as <Picture 1>, <Picture 2> … Built in is the pruned NVFP4 "
        "version (12.5 GB, for RTX 50). 6 steps euler/simple without CFG; working range 4 to 20 MP per the guide, "
        "best around 16 MP. "
        "The text encoder is Qwen3-VL-32B as for the H3 video model (the same file). Graph after ComfyUI's templates "
        "without the prompt expander. With the “Character Swap” LoRA (akatz-ai) it replaces a person in a finished "
        "image with a character from a reference."),
    "pros": ["Up to 16 reference images in one picture",
             "Keeps driving direction and construction more exactly than FLUX 3 (test with two start images: 8 "
             "of 8 against 1 of 4)",
             "6 steps without CFG",
             "Character swap LoRA: replace a person in a picture with a character, pose and light stay"],
    "cons": ["License: not allowed in the EU, the UK, South Korea or the USA without a license of your own from "
             "MiniMax, private use and the results included",
             "Large download: text encoder 15.7 GB (shared with the H3 video model), model 12.5 GB",
             "Text encoder and model do not fit into 16 GB together: about 7 GB spill into shared memory, two "
             "pictures at 1920 × 1088 took 149–165 s (FLUX 3: 116–119 s)",
             "Strong colors and contrast with sharpening halos, also at 8 MP",
             "One picture per pass: several pictures are made one after another"],
    "warning": IMAGE_WARNING_EN, "license_badge": LICENSE_BADGE_EN, "output_badge": OUTPUT_BADGE_EN,
    "features": {"prompt_hint": _IMAGE_HINT_EN},
}
EN[LORA_ID_SWAP] = {
    "name": "MiniMax H3-Image Character Swap v1 (akatz-ai)",
    "best_for": "Replace a person in a finished picture with a character; pose, framing and light stay",
    "description": (
        "LoRA by akatz-ai (rank 16) for MiniMax H3-Image: <Picture 1> is the scene, <Picture 2> the character (for "
        "example a character sheet). Per the card 6 steps, CFG 1, strength 1.0, prompt expander off, about 1 MP in "
        "the scene's aspect ratio. Example: “Replace the woman in the dark jacket in <Picture 1> with the character "
        "from <Picture 2>. Keep her position, pose, and expression. Preserve the background and everyone else in the "
        "scene.” With several people, name the one you mean by position, clothing or action."),
    "pros": ["Carries over the character's face, costume and style, follows the scene's pose, framing and light"],
    "cons": ["Tested on the INT8 version only, per its card",
             "May keep pieces of the old outfit or pick the wrong person (per the card; in the test a rest of the "
             "old hairstyle stayed once)"],
    "warning": IMAGE_WARNING_EN, "license_badge": LICENSE_BADGE_EN,
    "features": {"tested": "Tested on H3-Image NVFP4: replaced a guitarist with a card's character, pose, light "
                           "and camera angle stayed; two pictures at 1344 × 768 in about 90 s"},
}


def build_image(entry: dict[str, Any], p: dict[str, Any]) -> tuple[dict[str, Any], int]:
    """MiniMax-H3-Image nach ComfyUIs Vorlage: Lader, Bedingung mit den Referenzen (images.image_n, skaliert der Knoten
    selbst), leere Gegenbedingung, KSampler 6 Schritte ohne CFG, Dekodieren, Speichern. Breite und Höhe auf dem
    32er-Raster; ohne Angabe 2048². Mehrere Bilder nacheinander (Batch 1 je Kette)."""
    from . import workflows as wf  # erst hier: workflows laedt diese Datei beim Import

    seed = wf._seed(p)
    d = IMAGE_DEFAULTS[WORKFLOW_IMAGE]
    width = max(256, int(p.get("width") or IMAGE_SIZE) // 32 * 32)
    height = max(256, int(p.get("height") or IMAGE_SIZE) // 32 * 32)
    g: dict[str, Any] = {
        "1": {"class_type": "UNETLoader", "inputs": {
            "unet_name": wf._file_by_target(entry, "diffusion_models"), "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {
            "clip_name": wf._file_by_target(entry, "text_encoders"), "type": "minimax"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": wf._file_by_target(entry, "vae")}},
    }
    cond: dict[str, Any] = {"clip": ["2", 0], "vae": ["3", 0], "prompt": p.get("prompt", ""),
                            "width": width, "height": height}
    for i, name in enumerate(p.get("reference_images") or []):
        g[f"r{i + 1}"] = {"class_type": "LoadImage", "inputs": {"image": name}}
        cond[f"images.image_{i + 1}"] = [f"r{i + 1}", 0]
    g["5"] = {"class_type": "MiniMaxH3ImageConditioning", "inputs": cond}
    g["6"] = {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["5", 0]}}
    # Das Modell rechnet nur ein Bild je Durchgang (ComfyUI meldet sonst „MiniMax H3 supports batch size 1“):
    # mehrere Bilder als eigene Ketten mit Seed, Seed + 1 … auf derselben Bedingung, der Text-Encoder läuft dabei nur
    # einmal.
    for k in range(max(1, min(8, int(p.get("batch_size") or 1)))):
        g[f"8_{k}"] = {"class_type": "KSampler", "inputs": {
            "model": ["1", 0], "positive": ["5", 0], "negative": ["6", 0], "latent_image": ["5", 1],
            "seed": seed + k, "steps": int(p.get("steps") or d["steps"]), "cfg": float(p.get("cfg") or d["cfg"]),
            "sampler_name": p.get("sampler") or d["sampler"], "scheduler": p.get("scheduler") or d["scheduler"],
            "denoise": 1.0}}
        g[f"9_{k}"] = {"class_type": "VAEDecode", "inputs": {"samples": [f"8_{k}", 0], "vae": ["3", 0]}}
        g[f"10_{k}"] = {"class_type": "SaveImage", "inputs": {"filename_prefix": "nvai", "images": [f"9_{k}", 0]}}
    return g, seed


BUILDERS[WORKFLOW_IMAGE] = build_image
