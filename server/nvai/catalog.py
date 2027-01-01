"""Kuratierter Modellkatalog fuer 16 GB VRAM.

Jeder Eintrag wurde gegen die HuggingFace-API geprueft (Repo + Datei existieren,
Groesse stimmt) und gegen die Node-Liste der lokalen ComfyUI-Installation
(`workflow` ist nur gesetzt, wenn die noetigen Nodes vorhanden sind).

Feldbedeutung:
  files      Liste der noetigen Downloads. Viele moderne Modelle sind aufgeteilt
             in Diffusion-Model + Text-Encoder + VAE.
  vram_gb    Realistischer VRAM-Bedarf beim Sampling, nicht die Dateigroesse.
  workflow   Schluessel des Workflow-Builders in comfy.py. None = noch kein Builder.
  commercial_ok  Fuer ein verkauftes Spiel nutzbar. Kein Rechtsrat.
"""
from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Any

# ---------------------------------------------------------------- BILD

# Qwens eigene Formatempfehlung (Modellkarte Qwen-Image-2512, aspect_ratios): rund
# 1,76 MP statt der ~1 MP der allgemeinen Formatliste.
QWEN_NATIVE_SIZES = [
    {"label": "1328 × 1328 — Qwen nativ, Objekte", "w": 1328, "h": 1328},
    {"label": "1056 × 1584 — Qwen nativ 2:3, Figuren", "w": 1056, "h": 1584},
    {"label": "1104 × 1472 — Qwen nativ 3:4", "w": 1104, "h": 1472},
    {"label": "1584 × 1056 — Qwen nativ 3:2, Fahrzeuge", "w": 1584, "h": 1056},
    {"label": "1472 × 1104 — Qwen nativ 4:3", "w": 1472, "h": 1104},
    {"label": "1664 × 928 — Qwen nativ 16:9, Panorama", "w": 1664, "h": 928},
    {"label": "928 × 1664 — Qwen nativ 9:16", "w": 928, "h": 1664},
]
QWEN_PROMPT_HINT = (
    "Ganze Sätze statt Stichworte: zuerst Medium und Stil, dann das Motiv mit Material, "
    "Farbe und Zustand, dann Licht und Hintergrund. Schrift in Anführungszeichen setzt "
    "Qwen buchstabengenau. Konstruktion ausdrücklich nennen („rope handles pass through "
    "drilled holes“), sonst wird sie erfunden."
)
QWEN_PLACEHOLDER = (
    'Studio product photograph of a weathered wooden ammunition crate. Black stenciled '
    'letters on the front read "MUNITION 7,92". Rope handles pass through drilled holes in '
    'the side boards. Plain light grey background, soft even light.'
)

# FLUX 3 Image Klein erzeugt nativ bis 4K (BFL). Die Formatschranke der API liegt bei
# 2048; alle Seiten sind Vielfache von 16, wie EmptyFlux2LatentImage es verlangt.
FLUX3_LARGE_SIZES = [
    {"label": "1152 × 1728 — 2 MP hochkant, Figuren mit Detail", "w": 1152, "h": 1728},
    {"label": "1440 × 1440 — 2 MP, Objekte mit Detail", "w": 1440, "h": 1440},
    {"label": "1728 × 1152 — 2 MP quer, Fahrzeuge mit Detail", "w": 1728, "h": 1152},
    {"label": "2048 × 2048 — 4 MP, maximal", "w": 2048, "h": 2048},
]
# HiDream-O1 ist auf rund 4 Megapixel trainiert (ComfyUI, EmptyHiDreamO1LatentImage);
# darunter wird es laut Hersteller deutlich schlechter.
HIDREAM_O1_SIZES = [
    {"label": "2048 × 2048 — 4 MP, trainiert", "w": 2048, "h": 2048},
    {"label": "1728 × 2304 — 4 MP hochkant, Figuren", "w": 1728, "h": 2304},
    {"label": "2304 × 1728 — 4 MP quer", "w": 2304, "h": 1728},
    {"label": "1664 × 2496 — 4 MP 2:3, Figuren", "w": 1664, "h": 2496},
    {"label": "2496 × 1664 — 4 MP 3:2, Fahrzeuge", "w": 2496, "h": 1664},
    {"label": "2560 × 1440 — 4 MP 16:9, Panorama", "w": 2560, "h": 1440},
]
# Qwen-Image-Edit-2511 (seit 23.11.2026 auch zum Generieren, Nutzer: „auch andere modelle als flux3 auswählen
# können“ bei „Person aus einem Foto“): dieselben Dateien wie lora_train.EDIT_FILES (Bilder aus der Vorlage im
# LoRA-Assistenten), Text-Encoder und VAE wie Qwen-Image-2512
QWEN_EDIT_2511_FILES = [
    {"repo": "Comfy-Org/Qwen-Image-Edit_ComfyUI",
     "file": "split_files/diffusion_models/qwen_image_edit_2511_fp8mixed.safetensors", "target": "diffusion_models"},
    {"repo": "lightx2v/Qwen-Image-Edit-2511-Lightning",
     "file": "Qwen-Image-Edit-2511-Lightning-8steps-V1.0-bf16.safetensors", "target": "loras"},
    {"repo": "Comfy-Org/Qwen-Image_ComfyUI",
     "file": "split_files/text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors", "target": "text_encoders"},
    {"repo": "Comfy-Org/Qwen-Image_ComfyUI",
     "file": "split_files/vae/qwen_image_vae.safetensors", "target": "vae"},
]
BOOGU_FILES_SHARED = [
    {"repo": "Comfy-Org/Boogu-Image", "file": "text_encoders/qwen3vl_8b_fp8_scaled.safetensors",
     "target": "text_encoders"},
    {"repo": "Comfy-Org/Boogu-Image", "file": "vae/flux1_vae_bf16.safetensors", "target": "vae"},
]

FLUX3_PROMPT_HINT = (
    "Kurz und vollständig beschreiben: Stil, Motiv, Anzahl, Anordnung, Konstruktion. Der "
    "Upsampler baut daraus die lange Bildbeschreibung, auf die FLUX 3 trainiert ist — ohne "
    "Stilangabe plant er ein Foto, und was offen bleibt, erfindet er (im Test einen Mantel "
    "als Umhang). Text in Anführungszeichen bleibt wörtlich. Referenzbilder heißen im Prompt "
    "„the first image“, „the second image“ usw."
)
FLUX3_PLACEHOLDER = (
    'a weathered wooden ammunition crate, black stenciled "MUNITION 7,92" on the front, '
    'rope handles pass through drilled holes in the side boards, studio shot on plain '
    'light grey'
)
FLUX3_FILES_SHARED = [
    # Qwen3-VL-4B als Text-Encoder (int8, Standard der ComfyUI-Vorlagen fuer <= 24 GB).
    {"repo": "black-forest-labs/flux-3-image-klein-comfy",
     "file": "text_encoders/qwen3vl_4b_int8_convrot.safetensors", "target": "text_encoders"},
    # Der Prompt-Upsampler (Qwen3.5-9B). BFL: ohne ihn generische Bilder, das Modell ist
    # auf seine Beschreibungen trainiert. int8 ist BFLs Standard; w4a8 waere 3 GB kleiner.
    {"repo": "black-forest-labs/flux-3-image-klein-comfy",
     "file": "text_encoders/qwen3.5_9b_flux3_prompt_upsampler_int8_convrot.safetensors",
     "target": "text_encoders"},
    {"repo": "black-forest-labs/flux-3-image-klein-comfy",
     "file": "vae/flux2-vae.safetensors", "target": "vae"},
]
# Für eine zweite Karte, die das Sprachmodell übernimmt (seit 1.16.0): In 8 GB passt nur BFLs kleine Fassung ganz (RTX 4060: 7,5 bis 8,6 s
# je Prompt, mit der großen 134 bis 203 s)
FLUX3_SECOND = {"repo": "black-forest-labs/flux-3-image-klein-comfy",
                "file": "text_encoders/qwen3.5_9b_flux3_prompt_upsampler_w4a8.safetensors", "target": "text_encoders",
                "optional": "second_text", "second_card": True}
# Für Karten ohne FP4 (RTX 20/30/40) und mit wenig Speicher: BFLs eigene INT8-Vorlage
# (workflows/flux3_klein_int8_t2i.json im Repo) nimmt den w4a8-Upsampler, 3 GB kleiner.
FLUX3_FILES_SMALL = [
    FLUX3_FILES_SHARED[0],
    {"repo": "black-forest-labs/flux-3-image-klein-comfy",
     "file": "text_encoders/qwen3.5_9b_flux3_prompt_upsampler_w4a8.safetensors",
     "target": "text_encoders"},
    FLUX3_FILES_SHARED[2],
]
FLUX3_LICENSE_WARNING = (
    "FLUX Kommunity License: Bilder kommerziell nur bei unter 5 Mio. US-$ Jahresumsatz "
    "(inkl. verbundener Unternehmen), jedes Bild vor der Veröffentlichung prüfen, KI-Kennzeichnung "
    "soweit gesetzlich verlangt. BFL kann die Lizenz jederzeit kündigen."
)

# Krea 2 (Krea.ai, Juni 2026): laut Krea 1 bis 2 MP; Seiten Vielfache von 16.
KREA2_SIZES = [
    {"label": "1408 × 1408 — 2 MP, Objekte mit Detail", "w": 1408, "h": 1408},
    {"label": "1152 × 1728 — 2 MP hochkant, Figuren mit Detail", "w": 1152, "h": 1728},
    {"label": "1728 × 1152 — 2 MP quer, Fahrzeuge mit Detail", "w": 1728, "h": 1152},
    {"label": "1920 × 1088 — 2 MP 16:9, Panorama", "w": 1920, "h": 1088},
]
KREA2_PROMPT_HINT = (
    "Ganze englische Sätze, Stil zuerst: Medium, dann das Motiv mit Material und Licht, zuletzt der "
    "Hintergrund. Den Bildausschnitt ausdrücklich nennen („medium shot from the waist up, his whole "
    "head inside the frame“), sonst rückt Krea das Betonte ins Bild und schneidet anderes ab. Krea 2 "
    "ist auf ausführliche Beschreibungen trainiert; ein paar Worte vorher mit „Prompt ausbauen“ "
    "ausbauen. Der Negativprompt wirkt hier nicht (cfg 1)."
)
KREA2_PLACEHOLDER = (
    "Candid 35 mm film photograph of an old fisherman mending a net on a wooden pier at golden hour, "
    "weathered hands, salt-stained wool sweater, soft warm light, shallow depth of field"
)
KREA2_LICENSE_WARNING = (
    "Krea 2 Community License: kommerziell nur bei unter 1 Mio. US-$ Jahresumsatz (inkl. "
    "verbundener Unternehmen), Inhaltsfilter oder Prüfung jedes Bildes von Hand vorgeschrieben, "
    "KI-Kennzeichnung soweit gesetzlich verlangt. Krea kann die Lizenz mit 30 Tagen Frist kündigen."
)
KREA2_FILES_SHARED = [
    # Derselbe Qwen3-VL-4B wie bei FLUX 3 und derselbe VAE wie bei Qwen-Image (beide bytegleich,
    # SHA-256 am 24.10. verglichen); Comfy-Org/Krea-2 ist anders als Kreas eigene Repos nicht gated.
    {"repo": "Comfy-Org/Krea-2", "file": "text_encoders/qwen3vl_4b_int8_convrot.safetensors",
     "target": "text_encoders"},
    {"repo": "Comfy-Org/Krea-2", "file": "vae/qwen_image_vae.safetensors", "target": "vae"},
    # Stil-Referenz (ostris, Krea 2 Community License, 0,46 GB, nicht gated): optional, schaltet bis
    # zu zwei Referenzbilder frei, deren Stil Krea übernimmt (workflows.build_krea2).
    {"repo": "ostris/krea2_turbo_style_reference", "file": "krea2_style_reference.safetensors",
     "target": "loras", "optional": "style_reference"},
]
# Was die optionale Stil-Referenz freischaltet (registry.features_for, "with_optional"). Laut ostris
# auf ein bis zwei Referenzbilder trainiert.
KREA2_WITH_OPTIONAL = {"style_reference": {"references": 2, "reference_kind": "style"}}

# MOSS-Image (OpenMOSS, 16.10.2026): laut OpenMOSS 1 bis 2 MP empfohlen, 0,25 bis 4 MP möglich, Seiten
# Vielfache von 16 -- dieselben 2-MP-Formate wie bei Krea 2.
MOSS_IMAGE_SIZES = KREA2_SIZES
MOSS_IMAGE_PROMPT_HINT = (
    "MOSS-Image ist auf Bildbeschreibungen trainiert: beschreiben, wie das fertige Bild aussieht, nicht was zu "
    "tun ist. Erst Medium und Motiv, dann Ort und Aufbau, dann Licht und Farben. Schrift wörtlich in "
    "Anführungszeichen, mit Ort, Größe und Schriftart; Zeilenumbrüche selbst setzen. Kurze Prompts baut "
    "MOSS-Image vorher mit seinem eigenen Text-Encoder aus (abschaltbar). Layout: ein JSON mit „summary“ und "
    "„items“ als Prompt, dann ohne Ausbau. Der Negativprompt wirkt (cfg 3)."
)
MOSS_IMAGE_PLACEHOLDER = (
    "Vintage travel poster in flat gouache colors: snow-capped peaks at sunrise above a red cable car, bold "
    "Art Deco lettering \"ALPENGLOW\" across the top and \"SINCE 1928\" in small capitals at the bottom"
)
MOSS_IMAGE_FILES = [
    {"repo": "Comfy-Org/MOSS-Image", "file": "diffusion_models/moss_image_sft_int8_convrot.safetensors",
     "target": "diffusion_models"},
    # Standard-Qwen3.5-9B (W4A8) wie in ComfyUIs Vorlage; der Upsampler von FLUX 3 ist ein feinjustiertes
    # Qwen3.5-9B und taugt nicht als Text-Encoder.
    {"repo": "Comfy-Org/MOSS-Image", "file": "text_encoders/qwen3.5_9b_w4a8_gptq.safetensors",
     "target": "text_encoders"},
    # Die kleine FLUX.2-VAE wie in der Vorlage: Apache-2.0 (BFLs FLUX.2-small-decoder); die große führt
    # flux-2-swift-mlx als „FLUX.2 Non-Commercial“ -- so bleibt MOSS-Image durchgehend Apache-2.0.
    {"repo": "Comfy-Org/MOSS-Image", "file": "vae/flux2-vae_small.safetensors", "target": "vae"},
]

QWEN21_LICENSE_WARNING = (
    "Qwen Research License: nur für Forschung und Evaluation, keine kommerzielle Nutzung — "
    "auch keine Bilder für ein verkauftes Spiel. Für Endassets Qwen-Image-2512 (Apache-2.0) "
    "nehmen."
)
# Qwens Seitenverhaeltnisse aus der Modellkarte, auf die 2048er-Grenze der API verkleinert
# (Qwen selbst nennt 2048 × 2048 und 2400 × 1792 usw.). Vielfache von 32.
QWEN21_SIZES = [
    {"label": "1536 × 1536 — 2,4 MP, Objekte", "w": 1536, "h": 1536},
    {"label": "1344 × 1792 — 3:4, Figuren", "w": 1344, "h": 1792},
    {"label": "1792 × 1344 — 4:3, Fahrzeuge", "w": 1792, "h": 1344},
    {"label": "2048 × 2048 — Qwen nativ, maximal", "w": 2048, "h": 2048},
]


# Kandinsky 5.0 Video Lite: Text-Encoder und VAE wie in ComfyUIs Vorlagen. Qwen2.5-VL kommt
# aus demselben Repo wie bei Qwen-Image, damit die Datei nur einmal auf der Platte liegt.
KANDINSKY5_SHARED = [
    {"repo": "Comfy-Org/Qwen-Image_ComfyUI",
     "file": "split_files/text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors", "target": "text_encoders"},
    {"repo": "comfyanonymous/flux_text_encoders", "file": "clip_l.safetensors", "target": "text_encoders"},
    {"repo": "Kijai/HunyuanVideo_comfy", "file": "hunyuan_video_vae_bf16.safetensors", "target": "vae"},
]
KANDINSKY5_VAE_WARNING = (
    "Das Modell steht unter MIT, der VAE stammt aber von HunyuanVideo (Tencent Hunyuan Community "
    "License). Die gilt laut Tencent nicht in der EU, in Großbritannien und Südkorea — vor "
    "kommerzieller Nutzung dort prüfen."
)

IMAGE_MODELS: list[dict[str, Any]] = [
    {
        "id": "sdxl-base",
        "name": "SDXL Base 1.0",
        "kind": "image",
        "family": "sdxl",
        "workflow": "sdxl",
        "files": [{"repo": "stabilityai/stable-diffusion-xl-base-1.0",
                   "file": "sd_xl_base_1.0.safetensors", "target": "checkpoints"}],
        "size_gb": 6.46,
        "vram_gb": 8,
        "license": "CreativeML Open RAIL++-M",
        "commercial_ok": True,
        "best_for": "Allrounder und Ausgangspunkt für eigene Stile",
        "description": (
            "Das Basismodell, um das herum das größte Ökosystem der Szene gewachsen ist. "
            "Für sich genommen unspektakulär, aber jede LoRA, jeder ControlNet und jeder "
            "Feintune für Game-Art setzt darauf auf. Wenn du einen konsistenten Look über "
            "hunderte Assets brauchst, trainierst du am Ende eine LoRA — und die wird "
            "SDXL-basiert sein."
        ),
        "pros": [
            "Riesige Auswahl an LoRAs, ControlNets und Feintunes",
            "Sehr genügsam: ~8 GB VRAM, viel Luft für parallele Arbeit",
            "Schnell (rund 20 s für 1024², 28 Schritte auf der RTX 5060 Ti)",
            "Lizenz unkritisch für kommerzielle Spiele",
        ],
        "cons": [
            "Prompt-Treue deutlich unter FLUX/SD3.5 — lange Prompts werden ignoriert",
            "Text im Bild ist praktisch unbrauchbar",
            "Roh oft flau; braucht gute Prompts oder einen Feintune",
        ],
    },
    {
        "id": "juggernaut-xl-v9",
        "name": "Juggernaut XL v9",
        "kind": "image",
        "family": "sdxl",
        "workflow": "sdxl",
        "files": [{"repo": "RunDiffusion/Juggernaut-XL-v9",
                   "file": "Juggernaut-XL_v9_RunDiffusionPhoto_v2.safetensors", "target": "checkpoints"}],
        "size_gb": 6.62,
        "vram_gb": 8,
        "license": "CreativeML Open RAIL++-M",
        "commercial_ok": True,
        "best_for": "Realistische Texturen, Materialien, Environment-Referenzen",
        "description": (
            "SDXL-Feintune mit Fokus auf Fotorealismus. Für Game-Dev vor allem dann stark, "
            "wenn du Material- und Texturreferenzen brauchst: Stein, Metall, Stoff, Rost, "
            "Holz. Auch für Concept-Art von Umgebungen, die realistisch wirken sollen."
        ),
        "pros": [
            "Deutlich besseres Out-of-the-box-Ergebnis als SDXL Base",
            "Sehr gut bei Materialien und Oberflächen",
            "Voll LoRA-kompatibel zu SDXL",
        ],
        "cons": [
            "Zieht alles Richtung Fotorealismus — für Stilisiertes ungeeignet",
            "Erbt die SDXL-Schwächen bei Prompt-Treue und Text",
        ],
    },
    {
        "id": "realvisxl-v5",
        "name": "RealVisXL V5.0",
        "kind": "image",
        "family": "sdxl",
        "workflow": "sdxl",
        # Repo des Urhebers, feste Revision; dieselbe Datei wie auf Civitai (139562), sha256 6a35a7855770ae98…
        "files": [{"repo": "SG161222/RealVisXL_V5.0", "revision": "ac93e0dda1f6d448cae19bbfab8c5e720a5e48bc",
                   "file": "RealVisXL_V5.0_fp16.safetensors", "target": "checkpoints"}],
        "size_gb": 6.46,
        "vram_gb": 8,
        "license": "CreativeML Open RAIL++-M",
        "commercial_ok": True,
        "best_for": "Fotos von Menschen auf jeder Karte, auch mit 8 GB und über Vulkan",
        "features": {
            "steps": 50,
            "prompt_hint": (
                "Mit „photo of …“ beginnen, dann Person oder Gegenstand, Kleidung, Ort, Licht und Objektiv, durch Kommas "
                "getrennt und unter rund 55 Wörtern. Gewichtung wie (begriff:1.2) wirkt. Negativprompt laut Modellkarte: "
                "„bad hands, bad anatomy, ugly, deformed, deformed eyes, deformed mouth“."),
            "placeholder": (
                "photo of an old fisherman in a yellow raincoat mending a net on a wooden pier, overcast morning light, "
                "50mm lens, natural skin texture, sharp focus"),
        },
        "description": (
            "SDXL-Feintuning von SG161222 mit dem Ziel Fotorealismus, seit 2024 viel genutzt. Als gewöhnlicher "
            "SDXL-Checkpoint rechnet es auf jeder Karte, die NVAI-open kennt, auch über Vulkan auf älteren Radeons, "
            "GeForce GTX und Intel Arc, und nimmt SDXL-LoRAs und ControlNets.\n\n"
            "Gemessen auf der RTX 5060 Ti in 832 × 1216: mit den vorgewählten 50 Schritten rund 21 s, über Vulkan 38 s. Mit "
            "28 Schritten (13 s) war in einem von drei Bildern eine Hand verformt, mit 50 in keinem.\n\n"
            "Zum Inhalt schreibt der Hersteller, es könne „sfw and nsfw images of decent quality“ erzeugen, also Bilder mit "
            "und ohne Nacktheit. Bei Schrift im Bild und langen Prompts bleibt es hinter den neueren Modellen zurück."
        ),
        "pros": [
            "Fotorealistische Menschen auf jeder Karte, auch über Vulkan",
            "Nur 6,5 GB, läuft auch auf Karten mit 8 GB",
            "Voll LoRA-kompatibel zu SDXL",
        ],
        "cons": [
            "Braucht 50 Schritte für saubere Hände",
            "Erbt die SDXL-Schwächen bei Schrift und langen Prompts",
            "Nicht für Gezeichnetes",
        ],
    },
    {
        "id": "illustrious-xl",
        "name": "Illustrious XL v0.1",
        "kind": "image",
        "family": "sdxl",
        "workflow": "sdxl",
        "files": [{"repo": "OnomaAIResearch/Illustrious-xl-early-release-v0",
                   "revision": "dca0dac303e6dc4b0c31d8001bc685b89b5d0204",
                   "file": "Illustrious-XL-v0.1.safetensors", "target": "checkpoints"}],
        "size_gb": 6.46,
        "vram_gb": 8,
        "license": "Fair AI Public License 1.0-SD",
        "commercial_ok": True,
        "warning": (
            "Der Hersteller rät davon ab, mit dem Modell Geld zu verdienen, und gibt auf Civitai den Verkauf der Bilder "
            "nicht frei; die Lizenz selbst verbietet ihn nicht. Für ein verkauftes Spiel lieber ein Modell unter "
            "Apache-2.0 nehmen."),
        # Werte der Modellkarte (Euler a, 20 bis 28 Schritte, CFG 5 bis 7,5), hier nicht gemessen
        "features": {
            "sampler": "euler_ancestral", "scheduler": "normal",
            "prompt_hint": (
                "Danbooru-Tags, durch Kommas getrennt: Figur, Merkmale, Kleidung, Pose, Ort, dahinter „masterpiece, best "
                "quality“. Negativprompt laut Modellkarte: „worst quality, comic, multiple views, bad quality, low "
                "quality, lowres, bad anatomy, bad hands, signature, jpeg artifacts“."),
            "placeholder": (
                "1boy, old wizard, long white beard, blue robe, holding staff, stone library, candlelight, masterpiece, "
                "best quality"),
        },
        "best_for": "Stilisierte 2D-Assets, Charaktere, Anime-/Cartoon-Look",
        "description": (
            "Der Standard für stilisierte 2D-Kunst. Versteht Tag-basierte Prompts (Danbooru-Stil) "
            "sehr präzise, was bei Charakter-Assets enorm hilft: Pose, Kleidung, Ausdruck und "
            "Perspektive lassen sich gezielt steuern. Für 2D-Spiele oder stilisierte UI-Assets "
            "meist die bessere Wahl als SDXL Base."
        ),
        "pros": [
            "Exzellente Kontrolle über Charaktermerkmale via Tags",
            "Konsistenter Stil über viele Generierungen",
            "Sehr aktive LoRA-Szene",
        ],
        "cons": [
            "Tag-Syntax will gelernt sein — natürliche Sprache funktioniert schlechter",
            "Für Fotorealismus oder Environments ungeeignet",
            "Lizenz verlangt, dass abgeleitete Modelle offen bleiben",
        ],
    },
    {
        "id": "flux1-schnell-fp8",
        "name": "FLUX.1 schnell (fp8)",
        "kind": "image",
        "family": "flux",
        "workflow": "flux",
        "files": [{"repo": "Comfy-Org/flux1-schnell",
                   "file": "flux1-schnell-fp8.safetensors", "target": "checkpoints"}],
        "size_gb": 16.05,
        "vram_gb": 12,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Komplexe Prompts, schnelle Iteration, kommerzielle Nutzung",
        "description": (
            "Versteht lange, verschachtelte Prompts, die SDXL ignoriert, und braucht dafür nur 4 Schritte. "
            "Apache-2.0 heißt: uneingeschränkt kommerziell nutzbar — anders als FLUX.1 dev. "
            "Für Endassets ist Qwen-Image-2512 heute die bessere Wahl, unter derselben Lizenz."
        ),
        "pros": [
            "Hervorragende Prompt-Treue, versteht Beziehungen zwischen Objekten",
            "Nur 4 Steps nötig — trotz Größe schnell",
            "Apache-2.0: keine Lizenzsorgen",
            "Brauchbarer Text im Bild",
        ],
        "cons": [
            "16 GB Download; ComfyUI lagert den Text-Encoder auf die CPU aus",
            "Erster Lauf nach dem Laden dauert spürbar länger",
            "Negative Prompts wirkungslos (CFG 1.0)",
            "Weniger LoRAs als für SDXL",
        ],
    },
    {
        "id": "z-image",
        "name": "Z-Image",
        "kind": "image",
        "family": "zimage",
        "workflow": "zimage",
        "files": [
            {"repo": "Comfy-Org/z_image",
             "file": "split_files/diffusion_models/z_image_bf16.safetensors",
             "target": "diffusion_models"},
            {"repo": "Comfy-Org/z_image",
             "file": "split_files/text_encoders/qwen_3_4b_fp8_mixed.safetensors",
             "target": "text_encoders"},
            {"repo": "Comfy-Org/z_image", "file": "split_files/vae/ae.safetensors",
             "target": "vae", "as": "flux_ae.safetensors"},
        ],
        "size_gb": 17.0,
        "vram_gb": 12,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Prompt-Treue bei mittleren Karten — 6 B Parameter mit starkem Encoder",
        "description": (
            "Deutlich kleiner als Chroma (6 statt 8,9 Mrd. Parameter), hält sich aber "
            "sehr genau an lange Beschreibungen. Der Text-Encoder ist Qwen3-4B, also ein "
            "echtes Sprachmodell statt CLIP — mehrteilige Szenen werden dadurch "
            "zuverlässiger umgesetzt. Nicht CFG-destilliert, der negative Prompt wirkt "
            "also (cfg 4.0); die Turbo-Variante kann das nicht. Der VAE ist derselbe "
            "Flux-VAE wie bei Chroma und LongCat — ist eines davon installiert, "
            "entfallen 0,3 GB vom Download."
        ),
        "pros": [
            "Sehr gute Prompt-Treue bei einem Drittel der Parameter größerer Modelle",
            "Negativer Prompt wirkt (cfg 4.0)",
            "Apache-2.0",
            "Läuft auf 12-GB-Karten mit Reserve",
        ],
        "cons": [
            "Neuer und weniger erprobt als Chroma",
            "Kaum LoRAs im Umlauf",
            "Auf 8 GB passen Encoder und Modell nicht — dort die int8-Fassung nehmen",
        ],
    },
    {
        "id": "z-image-int8",
        "name": "Z-Image (int8, für kleine Karten)",
        "kind": "image",
        "family": "zimage",
        "workflow": "zimage",
        "files": [
            {"repo": "Comfy-Org/z_image",
             "file": "split_files/diffusion_models/z_image_int8_convrot.safetensors",
             "target": "diffusion_models"},
            {"repo": "Comfy-Org/z_image",
             "file": "split_files/text_encoders/qwen_3_4b_fp4_mixed.safetensors",
             "target": "text_encoders"},
            {"repo": "Comfy-Org/z_image", "file": "split_files/vae/ae.safetensors",
             "target": "vae", "as": "flux_ae.safetensors"},
        ],
        "size_gb": 9.3,
        "vram_gb": 7,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Die Wahl für 8-GB-Karten — dasselbe Modell, stark quantisiert",
        "description": (
            "Dasselbe Modell wie `z-image`, aber in int8 statt bf16 und mit einem in "
            "fp4 quantisierten Text-Encoder: 9,3 GB Download statt 17, und der "
            "Speicherbedarf sinkt auf rund 7 GB. Damit läuft es auf einer 8-GB-Karte. "
            "Quantisierung kostet etwas Detailtreue — auf einer Karte, die die große "
            "Fassung nicht halten kann, ist das trotzdem der bessere Handel: ein Modell "
            "im Speicher ist um ein Vielfaches schneller als eines, das bei jedem "
            "Schritt nachgeladen wird."
        ),
        "pros": [
            "Läuft auf 8 GB VRAM",
            "Nur 9,3 GB Download",
            "Negativer Prompt wirkt",
            "Apache-2.0",
        ],
        "cons": [
            "Leichter Qualitätsverlust gegenüber der bf16-Fassung",
            "INT8 rechnet erst ab RTX 20 in Hardware",
        ],
    },
    {
        "id": "qwen-image-2512-lightning",
        "name": "Qwen-Image-2512 (NVFP4, Lightning 8 Schritte)",
        "kind": "image",
        "family": "qwenimage",
        "workflow": "qwen_image_lightning",
        "files": [
            # Community-Quantisierung in ComfyUIs eigenem NVFP4-Format, laeuft ohne
            # Zusatz-Node. v2 haelt einige Schichten in bf16 -- laut Ersteller an Kanten
            # und Haaren deutlich sauberer als v1 (11,6 GB).
            {"repo": "Hippotes/Qwen-Image-2512-quants",
             "file": "qwen-image-2512-nvfp4-v2.safetensors",
             "target": "diffusion_models"},
            {"repo": "Comfy-Org/Qwen-Image_ComfyUI",
             "file": "split_files/text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors",
             "target": "text_encoders"},
            {"repo": "Comfy-Org/Qwen-Image_ComfyUI",
             "file": "split_files/vae/qwen_image_vae.safetensors", "target": "vae"},
            {"repo": "lightx2v/Qwen-Image-2512-Lightning",
             "file": "Qwen-Image-2512-Lightning-8steps-V1.0-bf16.safetensors",
             "target": "loras"},
        ],
        "size_gb": 25.4,
        "vram_gb": 14,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Schnelle Entwürfe mit dem stärksten Apache-Modell — Endassets mit 50 Schritten",
        "features": {
            "text_rendering": True, "sizes": QWEN_NATIVE_SIZES,
            "prompt_hint": QWEN_PROMPT_HINT + " Der Negativprompt wirkt hier nicht (cfg 1) — "
                           "Ausschlüsse positiv formulieren.",
            "placeholder": QWEN_PLACEHOLDER,
        },
        "description": (
            "Qwen-Image-2512 hat 20 Mrd. Parameter und ist das bestplatzierte offene "
            "Bildmodell mit Apache-Lizenz (Arena-Elo 999, Stand Oktober 2026). In bf16 "
            "wären das 41 GB — hier in NVFP4 sind es 14,9 GB, und RTX-50-Karten rechnen "
            "dieses Format in Hardware.\n\n"
            "Die Lightning-LoRA verkürzt das Sampling von 50 auf 8 Schritte bei cfg 1. "
            "Der negative Prompt wirkt dadurch nicht mehr; Ausschlüsse positiv "
            "formulieren oder die volle Fassung `qwen-image-2512-nvfp4` nehmen. Beide "
            "teilen sich dieselben Dateien.\n\n"
            "Text-Encoder ist Qwen2.5-VL-7B, ein echtes Sprachmodell: lange, mehrteilige "
            "Beschreibungen und Schrift im Bild gelingen deutlich zuverlässiger als mit "
            "CLIP. Native Auflösung ist 1328 × 1328; die ~1-MP-Formate aus der "
            "Formattabelle funktionieren ebenfalls.\n\n"
            "Gemessen auf einer RTX 5060 Ti mit PyTorch cu130: rund 17 s pro Bild bei "
            "1024 × 1024, beim ersten Lauf nach dem Start 28 s. `batch_size=4` lohnt sich: "
            "40 s für vier Bilder."
        ),
        "pros": [
            "Apache-2.0, bestplatziertes offenes Modell mit kommerzieller Lizenz",
            "8 statt 50 Schritte",
            "NVFP4: 20 Mrd. Parameter in 14,9 GB statt 41 GB",
            "Qwen2.5-VL als Encoder: lange Prompts, Schrift im Bild",
        ],
        "cons": [
            "Verliert konstruktive Details: Bei gleichem Seed lagen die Seilgriffe einer "
            "Kiste ohne Bohrung lose auf dem Holz, die 50-Schritt-Fassung führte sie durch "
            "Löcher",
            "Negativer Prompt wirkungslos (cfg 1.0)",
            "Community-Quantisierung, kein offizielles Release — leichter Qualitätsverlust "
            "gegenüber bf16",
            "Encoder (9,4 GB) und Modell (14,9 GB) passen nicht gleichzeitig in 16 GB — "
            "jeder neue Prompt zahlt einen Nachlade-Zyklus",
            "Braucht PyTorch cu130 im ComfyUI-venv — mit cu128 dauert jedes Bild dreimal so "
            "lang (gemessen 50 statt 17 s)",
        ],
    },
    {
        "id": "qwen-image-2512-nvfp4",
        "name": "Qwen-Image-2512 (NVFP4, volle 50 Schritte)",
        "kind": "image",
        "family": "qwenimage",
        "workflow": "qwen_image",
        "files": [
            {"repo": "Hippotes/Qwen-Image-2512-quants",
             "file": "qwen-image-2512-nvfp4-v2.safetensors",
             "target": "diffusion_models"},
            {"repo": "Comfy-Org/Qwen-Image_ComfyUI",
             "file": "split_files/text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors",
             "target": "text_encoders"},
            {"repo": "Comfy-Org/Qwen-Image_ComfyUI",
             "file": "split_files/vae/qwen_image_vae.safetensors", "target": "vae"},
        ],
        "size_gb": 24.5,
        "model_gb": 14.9,
        "vram_gb": 14,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Endassets — konstruktive Details stimmen deutlich besser als bei Lightning",
        "features": {
            "text_rendering": True, "sizes": QWEN_NATIVE_SIZES,
            "prompt_hint": QWEN_PROMPT_HINT + " Ohne eigenen Negativprompt gilt der aus "
                           "Qwens Modellkarte.",
            "placeholder": QWEN_PLACEHOLDER,
        },
        "description": (
            "Dasselbe Modell wie `qwen-image-2512-lightning`, aber ohne Destillation: "
            "50 Schritte bei cfg 4.0. Das kostet ein Vielfaches an Zeit, dafür wirkt der "
            "negative Prompt, und Texturen bleiben näher am unquantisierten Original. "
            "Gemessen auf einer RTX 5060 Ti mit PyTorch cu130: rund 93 s pro Bild bei "
            "1024 × 1024. Unter cu128 waren es 500 s.\n\n"
            "Bei gleichem Seed deutlich besser als Lightning: Die Seilgriffe der Testkiste "
            "liefen durch Bohrungen und unter die Leisten, statt ohne Halt auf dem Holz zu "
            "liegen. Für Endassets diese Fassung nehmen, Lightning nur für Entwürfe.\n\n"
            "Qwens Modellkarte empfiehlt als Negativprompt: `低分辨率，低画质，肢体畸形，"
            "手指畸形，画面过饱和，蜡像感，人脸无细节，过度光滑，画面具有AI感。构图混乱。"
            "文字模糊，扭曲` (niedrige Auflösung, deformierte Glieder und Finger, "
            "übersättigt, wächsern, zu glatt, KI-Look, wirre Komposition, verzerrte Schrift)."
        ),
        "pros": [
            "Konstruktiv stimmiger als Lightning: Seilgriffe mit Bohrungen statt lose aufgelegt",
            "Negativer Prompt wirkt (cfg 4.0)",
            "Keine Destillation — näher am Original",
            "Apache-2.0",
            "Teilt alle Dateien mit der Lightning-Fassung",
        ],
        "cons": [
            "50 Schritte mit je zwei Durchgängen — ein Vielfaches der Lightning-Zeit",
            "Encoder und Modell passen nicht gleichzeitig in 16 GB",
        ],
    },
    {
        "id": "qwen-image-2512-int8",
        "name": "Qwen-Image-2512 (INT8, für RTX 20/30/40)",
        "kind": "image",
        "family": "qwenimage",
        "workflow": "qwen_image",
        "files": [
            # Mit Comfy-Orgs eigenem Werkzeug quantisiert (comfy-quants, int8 tensorwise mit ConvRot,
            # dieselbe Schichtauswahl wie die offiziellen Exporte). Laeuft ohne Zusatz-Node ab ComfyUI
            # 0.27 und rechnet auf jeder NVIDIA-Karte ab RTX 20 in Hardware. Community-Upload; eine
            # bytegleiche Kopie liegt unter wazimondo/Qwen-Image-2512-int8-tensorwise.
            {"repo": "LAXMAYDAY/Qwen-Image-2512-int8-tensorwise",
             "file": "qwen-image-2512-int8-tensorwise.safetensors",
             "target": "diffusion_models"},
            {"repo": "Comfy-Org/Qwen-Image_ComfyUI",
             "file": "split_files/text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors",
             "target": "text_encoders"},
            {"repo": "Comfy-Org/Qwen-Image_ComfyUI",
             "file": "split_files/vae/qwen_image_vae.safetensors", "target": "vae"},
        ],
        "size_gb": 30.2,
        "model_gb": 20.56,
        "vram_gb": 16,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Qwen-Image-2512 auf Karten ohne FP4 (RTX 20/30/40)",
        "features": {
            "text_rendering": True, "sizes": QWEN_NATIVE_SIZES,
            "prompt_hint": QWEN_PROMPT_HINT + " Ohne eigenen Negativprompt gilt der aus "
                           "Qwens Modellkarte.",
            "placeholder": QWEN_PLACEHOLDER,
        },
        "description": (
            "Dasselbe Modell wie `qwen-image-2512-nvfp4` (50 Schritte, cfg 4), aber in INT8 statt "
            "NVFP4. INT8 rechnet auf jeder NVIDIA-Karte ab RTX 20 in Hardware; NVFP4 nur auf RTX 50, "
            "auf älteren Karten wird es Schicht für Schicht entpackt und ist deutlich langsamer.\n\n"
            "Quantisiert mit Comfy-Orgs Werkzeug comfy-quants (int8 tensorwise mit ConvRot), läuft "
            "ohne Zusatz-Node. Die Datei ist 20,6 GB groß; auf Karten mit weniger Speicher lädt "
            "ComfyUI Teile aus dem Arbeitsspeicher nach.\n\n"
            "Gemessen auf einer RTX 5060 Ti (16 GB) bei 1024 × 1024: 119 s pro Bild, mit Laden "
            "132 s (NVFP4 dort 101 bzw. 108 s). Die Testkiste kam gleichwertig: Schrift "
            "buchstabengenau, Seilgriffe durch Bohrungen.\n\n"
            "Auf einer RTX 4060 mit 8 GB (am Riser, PCIe 3.0 x4) gemessen: 653 s samt Laden, die "
            "NVFP4-Fassung dort 1095 s. Keine der beiden passt in 8 GB, INT8 rechnet aber in Hardware. "
            "Schrift und Seilgriffe auch hier sauber.\n\n"
            "Alles Weitere — Prompt-Regeln, Negativprompt, native Formate — wie bei der NVFP4-Fassung."
        ),
        "pros": [
            "Rechnet auf RTX 20/30/40 in Hardware",
            "RTX 4060 (8 GB): 653 statt 1095 s mit NVFP4",
            "Negativer Prompt wirkt (cfg 4.0)",
            "Apache-2.0",
            "Teilt Text-Encoder und VAE mit den NVFP4-Fassungen",
        ],
        "cons": [
            "20,6 GB statt 14,9 GB: auf 16 GB und weniger lädt ComfyUI Teile nach",
            "Auf RTX 50 ist die NVFP4-Fassung die schnellere Wahl",
            "Community-Upload, keine offizielle Fassung von Qwen oder Comfy-Org",
        ],
    },
    {
        "id": "qwen-image-2.1-int8",
        "name": "Qwen-Image 2.1 (INT8, 25 Schritte) — nicht kommerziell",
        "kind": "image",
        "family": "qwenimage21",
        "workflow": "qwen_image21",
        "files": [
            {"repo": "Comfy-Org/Qwen-Image-2.1",
             "file": "diffusion_models/qwen_image_2.1_int8_convrot.safetensors",
             "target": "diffusion_models"},
            {"repo": "Comfy-Org/Qwen-Image-2.1",
             "file": "text_encoders/qwen3vl_8b_int8_convrot.safetensors",
             "target": "text_encoders"},
            {"repo": "Comfy-Org/Qwen-Image-2.1",
             "file": "vae/qwen_image_2.1_vae_bf16.safetensors", "target": "vae"},
        ],
        "size_gb": 17.29,
        "vram_gb": 12,
        "license": "Qwen Research License",
        "commercial_ok": False,
        "warning": QWEN21_LICENSE_WARNING,
        "best_for": "Ausprobieren: Bearbeiten mit bis zu zehn Referenzbildern, Schrift — nur "
                    "nicht kommerziell",
        "features": {
            "references": 10, "reference_label": "image", "img2img": False, "mask": False, "hires": False,
            "text_rendering": True, "sizes": QWEN21_SIZES,
            "prompt_hint": QWEN_PROMPT_HINT + " Referenzbilder heißen im Prompt <image1>, "
                           "<image2> usw.; das erste ist das Bild, das bearbeitet wird.",
            "placeholder": QWEN_PLACEHOLDER,
        },
        "description": (
            "Qwen (Alibaba), September 2026. Nachfolger von Qwen-Image-2512 mit 7 Mrd. "
            "Parametern im Bildteil und Qwen3-VL-8B als Text-Encoder. Ein Modell für Text "
            "zu Bild und Bearbeiten: bis zu zehn Referenzbilder, laut Qwen auch durchsichtige "
            "Bilder (RGBA) und bessere Schrift. Diese Fassung ist ComfyUIs INT8-Paket, "
            "Einstellungen wie in ComfyUIs Vorlage: 25 Schritte, cfg 1 — der Negativprompt "
            "wirkt deshalb nicht.\n\n"
            "Gemessen auf der RTX 5060 Ti: 1024² in 26 s, 1344 × 1792 in 64 s, erster Lauf "
            "mit Laden 109 s; Bearbeiten mit einem Referenzbild 34–38 s. Text zu Bild im Test "
            "sehr sauber, Schrift buchstabengenau. Beim Bearbeiten blieben Form und Schrift "
            "erhalten, das Ergebnis wirkte aber überzeichnet (harter Kontrast, körniger "
            "Hintergrund) — auch mit 50 Schritten und genau ComfyUIs Vorlagengraph.\n\n"
            "**Nur für nicht-kommerzielle Zwecke.** Die Qwen Research License erlaubt "
            "Forschung und Evaluation; jede kommerzielle Nutzung, also auch Bilder für ein "
            "verkauftes Spiel, braucht eine eigene Lizenz von Alibaba. Für Endassets "
            "Qwen-Image-2512 (Apache-2.0) oder FLUX 3 nehmen."
        ),
        "pros": [
            "Bearbeiten mit bis zu zehn Referenzbildern",
            "Schrift im Bild",
            "Kleiner als Qwen-Image-2512: 7 statt 20 Mrd. Parameter im Bildteil",
        ],
        "cons": [
            "Qwen Research License: nur nicht kommerziell — nicht für Assets im verkauften Spiel",
            "cfg 1: der Negativprompt wirkt nicht",
            "Bearbeiten wirkt im Test überzeichnet: harter Kontrast, körniger Hintergrund",
        ],
    },
    {
        "id": "flux3-klein-nvfp4",
        "name": "FLUX 3 Image Klein (NVFP4, 16 Schritte)",
        "kind": "image",
        "family": "flux3",
        "workflow": "flux3_klein",
        "files": [
            # Offizielle NVFP4-Fassung von BFL. Repo ist gated: Lizenz auf Hugging Face
            # akzeptieren und Token hinterlegen (hf auth login), sonst 401.
            {"repo": "black-forest-labs/flux-3-image-klein-comfy",
             "file": "diffusion_models/flux3-image-klein-nvfp4.safetensors",
             "target": "diffusion_models"},
            *FLUX3_FILES_SHARED,
            FLUX3_SECOND,
        ],
        "size_gb": 20.23,
        "model_gb": 5.28,
        "vram_gb": 12,
        "license": "FLUX Kommunity License v1.0",
        "commercial_ok": True,
        "warning": FLUX3_LICENSE_WARNING,
        "best_for": "Bearbeiten mit Referenzbildern, gleichbleibende Figuren, Platzierung per Box — schnell",
        "description": (
            "Black Forest Labs, Oktober 2026. 5,6 Mrd. Parameter, Text-Encoder Qwen3-VL-4B. "
            "Ein Modell für Text-zu-Bild und Bearbeitung: bis zu zehn Referenzbilder, im "
            "Prompt als „the first image“, „the second image“ angesprochen. Damit lassen "
            "sich Figuren über mehrere Bilder gleich halten, Teile ersetzen oder Motive "
            "kombinieren.\n\n"
            "Die destillierte Fassung ist BFLs Produktionsmodell (dieselbe wie hinter ihrer "
            "API): 16 Schritte ohne Guidance, der negative Prompt wirkt deshalb nicht.\n\n"
            "Vor jedem Bild baut ein mitgelieferter Upsampler (Qwen3.5-9B) den Prompt zur "
            "vollen Bildbeschreibung aus — BFL zufolge ist das Modell genau darauf trainiert, "
            "und kurze Prompts ergäben sonst generische Bilder. Die ausgebaute Beschreibung "
            "steht im Asset unter „caption“. Wiederholte Prompts nimmt NVAI-open aus dem "
            "Zwischenspeicher.\n\n"
            "Elemente lassen sich per Bounding-Box-Tabelle am Prompt-Ende platzieren "
            "([oben, links, unten, rechts] auf einem 0–1000-Raster). Die Boxen lenken Lage "
            "und Größe, sind aber keine harte Maske.\n\n"
            "Gemessen auf einer RTX 5060 Ti (NVFP4, cu130, ComfyUI 0.41.3) bei 1024 × 1024: "
            "neuer Prompt rund 30 s (Upsampler 8–15 s, Bild 12 s), derselbe Prompt mit neuem "
            "Seed 13–16 s, vier Bilder 37 s, 1440 × 1440 in 26 s, Bearbeiten mit einem "
            "Referenzbild 45 s.\n\n"
            "Im Test: Schrift dreimal von drei fehlerfrei („MUNITION 7,92“), fünf von fünf "
            "Soldaten vollständig mit Füßen, drei Kisten genau an den Box-Positionen, und beim "
            "Bearbeiten blieb die Vorlage bis auf die Griffe unverändert. Schwächen: Ohne "
            "Stilangabe plant der Upsampler ein Foto, und was der Prompt offen lässt, erfindet "
            "er — den Soldaten hängte er einen Mantel wie einen Umhang über den Rücken, "
            "Seilgriffe hingen lose über die Front statt eine Schlaufe zu bilden. Was zählt, "
            "ausdrücklich vorgeben und die `caption` prüfen. Konstruktion löst Qwen-Image-2512 "
            "mit 50 Schritten zuverlässiger.\n\n"
            "Lizenz: FLUX Kommunity License — siehe Warnhinweis."
        ),
        "features": {
            "upsampler": True, "references": 10, "bbox": True,
            # Ein Startbild wird zur Referenz (jobs.py); angerauschtes img2img und der
            # zweite Durchgang passen nicht zur Flow-Map der destillierten Fassung.
            "img2img": False, "hires": False, "text_rendering": True,
            "sizes": FLUX3_LARGE_SIZES,
            "prompt_hint": FLUX3_PROMPT_HINT + " Der Negativprompt wirkt hier nicht (cfg 1).",
            "placeholder": FLUX3_PLACEHOLDER,
        },
        "pros": [
            "Bearbeiten mit Referenzbild: Vorlage blieb im Test bis auf die geänderten Griffe "
            "unverändert",
            "Bis zu 10 Referenzbilder: Figuren konsistent halten, Motive kombinieren",
            "Box-Platzierung traf im Test alle drei Positionen",
            "Schnell: 13–16 s pro Bild bei bekanntem Prompt, rund 30 s bei neuem",
            "Schrift im Test dreimal von drei fehlerfrei",
            "Offizielle NVFP4-Fassung von BFL, rechnet auf RTX 50 in Hardware",
        ],
        "cons": [
            "Kommunity-Lizenz statt Apache: Umsatzgrenze, Prüfpflicht, jederzeit kündbar",
            "Upsampler erfindet, was offen bleibt (Mantel als Umhang, lose hängende Seile) — "
            "Wichtiges ausdrücklich vorgeben",
            "Seilgriffe im Test dreimal ohne sinnvolle Befestigung — Konstruktion kann Qwen 50 "
            "besser",
            "Ohne Stilangabe fotorealistisch",
            "Negativer Prompt wirkungslos (destilliert, cfg 1)",
            "Repo gated: Lizenz auf Hugging Face akzeptieren und Token hinterlegen",
        ],
    },
    {
        "id": "flux3-klein-int8",
        "name": "FLUX 3 Image Klein (INT8, für RTX 20/30/40)",
        "kind": "image",
        "family": "flux3",
        "workflow": "flux3_klein",
        "files": [
            # BFLs offizielle INT8-Fassung (convrot). Rechnet nativ auf allen NVIDIA-Karten
            # ab RTX 20; NVFP4 dagegen nur auf RTX 50 in Hardware. Repo gated wie oben.
            {"repo": "black-forest-labs/flux-3-image-klein-comfy",
             "file": "diffusion_models/flux3-image-klein-int8-convrot.safetensors",
             "target": "diffusion_models"},
            *FLUX3_FILES_SMALL,
        ],
        "size_gb": 17.75,
        "model_gb": 5.83,
        # BFL: laeuft auf 8-GB-Karten wie der RTX 3070 -- auf 8 GB also "knapp" (gpu.fits)
        "vram_gb": 6.5,
        "license": "FLUX Kommunity License v1.0",
        "commercial_ok": True,
        "warning": FLUX3_LICENSE_WARNING,
        "best_for": "FLUX 3 auf Karten ohne FP4 (RTX 20/30/40) und ab 8 GB Grafikspeicher",
        "description": (
            "Dasselbe Modell wie FLUX 3 Image Klein (NVFP4), aber in BFLs INT8-Fassung. "
            "INT8 rechnet auf jeder NVIDIA-Karte ab RTX 20 in Hardware; NVFP4 nur auf RTX 50 — "
            "auf älteren Karten wird es Schicht für Schicht entpackt und ist deutlich langsamer.\n\n"
            "Wie in BFLs eigener INT8-Vorlage mit dem kleineren Upsampler (w4a8, 6,7 statt "
            "9,8 GB). Laut BFL läuft diese Fassung auf 8-GB-Karten wie der RTX 3070 und auf "
            "einer RTX 4070 in unter 9 s pro Bild (16 Schritte, 1 Megapixel).\n\n"
            "Alles Weitere — Referenzbilder, Box-Platzierung, Upsampler, Prompt-Regeln — wie "
            "bei der NVFP4-Fassung.\n\n"
            "Lizenz: FLUX Kommunity License — siehe Warnhinweis."
        ),
        "features": {
            "upsampler": True, "references": 10, "bbox": True,
            "img2img": False, "hires": False, "text_rendering": True,
            "sizes": FLUX3_LARGE_SIZES,
            "prompt_hint": FLUX3_PROMPT_HINT + " Der Negativprompt wirkt hier nicht (cfg 1).",
            "placeholder": FLUX3_PLACEHOLDER,
        },
        "pros": [
            "Läuft auf RTX 20/30/40 in Hardware, laut BFL schon mit 8 GB Grafikspeicher",
            "Referenzbilder, Box-Platzierung und Upsampler wie die NVFP4-Fassung",
            "3 GB kleinerer Upsampler (w4a8), wie in BFLs INT8-Vorlage",
        ],
        "cons": [
            "Kommunity-Lizenz statt Apache: Umsatzgrenze, Prüfpflicht, jederzeit kündbar",
            "Auf RTX 50 ist die NVFP4-Fassung die schnellere Wahl",
            "Zeiten stammen von BFL, nicht von uns gemessen",
            "Repo gated: Lizenz auf Hugging Face akzeptieren und Token hinterlegen",
        ],
    },
    {
        "id": "flux3-klein-base-nvfp4",
        "name": "FLUX 3 Image Klein Base (NVFP4, 50 Schritte)",
        "kind": "image",
        "family": "flux3",
        "workflow": "flux3_klein_base",
        "files": [
            {"repo": "black-forest-labs/flux-3-image-klein-comfy",
             "file": "diffusion_models/flux3-image-klein-base-nvfp4.safetensors",
             "target": "diffusion_models"},
            *FLUX3_FILES_SHARED,
            FLUX3_SECOND,
        ],
        "size_gb": 20.21,
        "vram_gb": 12,
        "license": "FLUX Kommunity License v1.0",
        "commercial_ok": True,
        "warning": FLUX3_LICENSE_WARNING,
        "best_for": "FLUX 3 mit wirksamem Negativprompt — undestilliert, 50 Schritte",
        "description": (
            "Dasselbe Modell wie `flux3-klein-nvfp4`, aber undestilliert: 50 Schritte mit "
            "CFG 3,5, je Schritt zwei Durchgänge. BFL bietet diese Fassung vor allem für "
            "Feintuning und LoRA-Training an; dafür wirkt hier der negative Prompt.\n\n"
            "Teilt Text-Encoder, Upsampler und VAE mit der destillierten Fassung — "
            "zusätzlich sind nur 5,3 GB zu laden.\n\n"
            "Gemessen: 53 s bei 1024 × 1024 (1,09 Schritte pro Sekunde mit CFG). Im Test ohne "
            "erkennbaren Vorteil gegenüber der destillierten Fassung — bei derselben "
            "Beschreibung hingen die Seilgriffe ebenso lose."
        ),
        "features": {
            "upsampler": True, "references": 10, "bbox": True,
            "img2img": False, "hires": False, "text_rendering": True,
            "sizes": FLUX3_LARGE_SIZES,
            "prompt_hint": FLUX3_PROMPT_HINT + " Der Negativprompt wirkt (cfg 3,5).",
            "placeholder": FLUX3_PLACEHOLDER,
        },
        "pros": [
            "Negativer Prompt wirkt (CFG 3,5)",
            "Undestilliert — Grundlage für eigene LoRAs",
            "Teilt alle Zusatzdateien mit der destillierten Fassung",
        ],
        "cons": [
            "Kommunity-Lizenz statt Apache: Umsatzgrenze, Prüfpflicht, jederzeit kündbar",
            "53 statt 13 s pro Bild — im Test ohne sichtbaren Gewinn",
            "BFL nennt als Produktionsmodell die destillierte Fassung",
        ],
    },
    {
        "id": "krea2-turbo-nvfp4",
        "name": "Krea 2 Turbo (NVFP4, 8 Schritte)",
        "kind": "image",
        "family": "krea2",
        "workflow": "krea2_turbo",
        "files": [
            {"repo": "Comfy-Org/Krea-2", "file": "diffusion_models/krea2_turbo_nvfp4.safetensors",
             "target": "diffusion_models"},
            *KREA2_FILES_SHARED,
        ],
        "size_gb": 12.8,
        "model_gb": 7.67,
        "vram_gb": 10,
        "license": "Krea 2 Community License",
        "commercial_ok": True,
        "warning": KREA2_LICENSE_WARNING,
        "best_for": "Fotografische, ästhetische Bilder mit wenig KI-Look — dritte Wahl nach Qwen und FLUX 3",
        "features": {
            "hires": False, "mask": False, "outpaint": None, "sizes": KREA2_SIZES,
            "with_optional": KREA2_WITH_OPTIONAL,
            "prompt_hint": KREA2_PROMPT_HINT, "placeholder": KREA2_PLACEHOLDER,
        },
        "description": (
            "Krea 2 von Krea.ai (Juni 2026): ein Diffusion-Transformer mit 12 Mrd. Parametern, offen "
            "veröffentlicht als Raw (zum Feintunen) und Turbo (destilliert, 8 Schritte, cfg 1). Krea ist "
            "für Bilder mit wenig KI-Look bekannt. Text-Encoder ist Qwen3-VL-4B, derselbe wie bei FLUX 3, "
            "der VAE ist der von Qwen-Image; wer eines der beiden Modelle hat, lädt nur noch 7,7 GB.\n\n"
            "Gemessen auf der RTX 5060 Ti (24.10.): rund 20 s je Bild mit 1 MP, erster Lauf mit Laden 41 s, "
            "1408 × 1408 (2 MP) 37 s; im selben Vergleich mit gleichem Prompt und Seed Qwen-Image-2512 "
            "109–160 s und FLUX 3 31–36 s. Krea wirkte am fotografischsten: Hände und Gesichter natürlich, "
            "die Kistenschrift buchstabengenau, die Seile laufen durch Bohrungen (die Kiste kam aber offen, "
            "einen Deckel nannte der Prompt nicht), die stehende Figur hat beide Stiefel im Bild. Beim alten Fischer, dessen Prompt die Hände betont, lag der Kopf in drei "
            "von drei Bildern oben außerhalb; mit „medium shot from the waist up, his whole head inside the "
            "frame“ in zwei von zwei im Bild.\n\n"
            "Stil-Referenz (seit 0.5.10): Mit der optionalen LoRA von ostris (0,46 GB, Krea-2-Lizenz; „Zusätze laden“ unter „Modelle“ holt sie) nimmt Krea 2 ein oder zwei Bilder als Stilvorlage. Malweise, Farben und Licht kommen aus dem Bild, der Inhalt aus dem Prompt. Gemessen: ein Leuchtturm mit einer Aquarell- bzw. Holzschnitt-Vorlage deutlich in deren Stil, 41–48 statt 24 s; mit beiden Vorlagen 71 s, dabei setzte sich die erste fast ganz durch.\n\n"
            "Ausgaben von 1 bis 2 MP. Der Negativprompt wirkt nicht (cfg 1). Kreas Vorlage baut kurze "
            "Prompts vorher aus; hier übernimmt das „Prompt ausbauen“.\n\n"
            "Lizenz: Krea 2 Community License — siehe Warnhinweis."
        ),
        "pros": [
            "Fotografischer Look, wenig KI-Glätte",
            "Gemessen rund 20 s je Bild (1 MP), 2 MP in 37 s",
            "Schrift im Bild buchstabengenau",
            "Stil-Referenz mit 1–2 Bildern (optionale LoRA, 0,46 GB)",
            "8 Schritte, NVFP4 nur 7,7 GB",
            "Teilt Text-Encoder und VAE mit FLUX 3 und Qwen-Image",
        ],
        "cons": [
            "Community-Lizenz: kommerziell nur unter 1 Mio. US-$ Umsatz, Prüfpflicht, kündbar",
            "Bildausschnitt ausdrücklich nennen, sonst schneidet es ab (Fischer: Kopf 3 von 3)",
            "Negativer Prompt wirkungslos (cfg 1)",
            "Referenzbilder nur als Stilvorlage; zum Bearbeiten bleibt FLUX 3",
        ],
    },
    {
        "id": "krea2-turbo-int8",
        "name": "Krea 2 Turbo (INT8, für RTX 20/30/40)",
        "kind": "image",
        "family": "krea2",
        "workflow": "krea2_turbo",
        "files": [
            {"repo": "Comfy-Org/Krea-2", "file": "diffusion_models/krea2_turbo_int8_convrot.safetensors",
             "target": "diffusion_models"},
            *KREA2_FILES_SHARED,
        ],
        "size_gb": 18.6,
        "model_gb": 13.49,
        "vram_gb": 16,
        "license": "Krea 2 Community License",
        "commercial_ok": True,
        "warning": KREA2_LICENSE_WARNING,
        "best_for": "Krea 2 auf Karten ohne FP4 (RTX 20/30/40)",
        "features": {
            "hires": False, "mask": False, "outpaint": None, "sizes": KREA2_SIZES,
            "with_optional": KREA2_WITH_OPTIONAL,
            "prompt_hint": KREA2_PROMPT_HINT, "placeholder": KREA2_PLACEHOLDER,
        },
        "description": (
            "Dasselbe Modell wie `krea2-turbo-nvfp4`, in Comfy-Orgs INT8-Fassung (ConvRot), die auf jeder "
            "NVIDIA-Karte ab RTX 20 in Hardware rechnet. 13,5 GB; auf Karten mit weniger Speicher lädt "
            "ComfyUI Teile aus dem Arbeitsspeicher nach. Die Prompt-Hinweise der NVFP4-Fassung gelten "
            "auch hier.\n\n"
            "Gemessen auf einer RTX 4060 mit 8 GB (am Riser, PCIe 3.0 x4), 1024 × 1024: erstes Bild 193 s, "
            "danach 82 s, Bild wie mit NVFP4 (Schrift genau). Die NVFP4-Fassung brauchte dort 46 s samt "
            "Laden: Sie passt mit 7,7 GB in den Grafikspeicher, die INT8-Fassung muss über den langsamen "
            "Anschluss nachgeladen werden. An einem normalen Anschluss (PCIe 4.0 x8, RTX 40 ohne FP4 "
            "nachgestellt) war INT8 dagegen doppelt so schnell: mit 8 GB 13 statt 25 s, mit 16 GB 12 statt "
            "25 s. NVAI-open empfiehlt deshalb INT8 und nur am langsamen Anschluss NVFP4.\n\n"
            "Lizenz: Krea 2 Community License — siehe Warnhinweis."
        ),
        "pros": [
            "Rechnet auf RTX 20/30/40 in Hardware",
            "Teilt Text-Encoder und VAE mit FLUX 3 und Qwen-Image",
        ],
        "cons": [
            "Community-Lizenz: kommerziell nur unter 1 Mio. US-$ Umsatz, Prüfpflicht, kündbar",
            "Auf RTX 50 ist die NVFP4-Fassung die schnellere Wahl",
            "Am langsamen Anschluss (PCIe 3.0 x4) langsamer als NVFP4 (RTX 4060 am Riser: 82 statt 46 s)",
        ],
    },
    {
        "id": "moss-image-sft-int8",
        "name": "MOSS-Image SFT (INT8, 50 Schritte)",
        "kind": "image",
        "family": "moss_image",
        "workflow": "moss_image",
        "files": MOSS_IMAGE_FILES,
        "size_gb": 13.0,
        "model_gb": 5.41,
        "vram_gb": 12,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Schrift und Layout im Bild, Plakate und Grafiken — frei nutzbar (Apache-2.0)",
        "features": {
            "hires": False, "img2img": False, "mask": False, "outpaint": None, "upsampler": True,
            "text_rendering": True, "sizes": MOSS_IMAGE_SIZES,
            "prompt_hint": MOSS_IMAGE_PROMPT_HINT, "placeholder": MOSS_IMAGE_PLACEHOLDER,
        },
        "description": (
            "MOSS-Image von OpenMOSS (16.10.2026): ein Diffusion-Transformer mit 5 Mrd. Parametern unter "
            "Apache-2.0, trainiert auf ausführliche Bildbeschreibungen. Text-Encoder ist Qwen3.5-9B (W4A8), dazu "
            "kommt die kleine FLUX.2-VAE, die ebenfalls unter Apache-2.0 steht. Einen knappen Prompt baut NVAI-open "
            "vorher mit MOSS' eigenem Text-Encoder zur vollen Beschreibung aus (Systemprompt aus ComfyUIs Vorlage, "
            "abschaltbar); sie steht danach im Asset unter „caption“.\n\n"
            "Gemessen auf der RTX 5060 Ti (25.10.) mit OpenMOSS' Einstellung (50 Schritte, cfg 3, Vorgabe): rund "
            "51 s je Bild mit 1 MP, der Ausbau beim ersten Mal rund 11 s dazu; mit den 25 Schritten aus ComfyUIs "
            "Vorlage 28 s. Die Schrift kam in allen Tests buchstabengenau („MUNITION 7,92“, das Plakat "
            "„ALPENGLOW“ mit „SINCE 1928“), der Soldat stand mit beiden Stiefeln im Bild, der Fischer behielt "
            "den Kopf im Bild. Mit 50 Schritten liefen die Kistenseile in drei von drei Bildern durch Bohrungen, "
            "mit 25 Schritten in zwei von drei; einmal fehlte der Deckel (nicht im Prompt genannt).\n\n"
            "Auf dem Mac gibt es MOSS-Image nicht (keine MLX-Fassung)."
        ),
        "pros": [
            "Apache-2.0: Bilder ohne Umsatzgrenze und Prüfpflicht verkaufbar",
            "Schrift im Bild in Englisch und Chinesisch, auch lange Texte",
            "Layout per JSON: wo welches Objekt und welche Zeile steht",
            "Eigener Prompt-Ausbau (abschaltbar), Negativprompt wirkt",
        ],
        "cons": [
            "Nur Text zu Bild: keine Referenzbilder, kein Bearbeiten, keine Maske",
            "Text-Encoder Qwen3.5-9B: 7,3 GB zusätzlich (nicht derselbe wie der Upsampler von FLUX 3)",
            "Auf dem Mac nicht verfügbar (keine MLX-Fassung)",
        ],
    },
    {
        "id": "longcat-image",
        "name": "LongCat-Image",
        "kind": "image",
        "family": "longcat",
        "workflow": "longcat",
        "files": [
            {"repo": "Comfy-Org/LongCat-Image",
             "file": "split_files/diffusion_models/longcat_image_bf16.safetensors",
             "target": "diffusion_models"},
            # Beide liegen bereits auf der Platte: der Encoder kam mit HunyuanVideo 1.5,
            # der VAE mit Chroma. Die Dateien sind bitgleich mit denen, die ComfyUIs
            # LongCat-Template laedt (VAE sha256 afc8e282…) — der Download ueberspringt
            # sie deshalb und es bleiben nur 11,7 GiB fuer das Modell selbst.
            {"repo": "Comfy-Org/HunyuanVideo_1.5_repackaged",
             "file": "split_files/text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors",
             "target": "text_encoders"},
            {"repo": "lodestones/Chroma", "file": "ae.safetensors",
             "target": "vae", "as": "flux_ae.safetensors"},
        ],
        "size_gb": 21.4,
        "vram_gb": 12,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Szenen mit mehreren Objekten und einer Handlung",
        "description": (
            "Flux-Architektur mit Qwen2.5-VL als Text-Encoder — dasselbe Sprachmodell, das "
            "auch HunyuanVideo 1.5 benutzt. Dadurch versteht es lange, mehrteilige "
            "Beschreibungen deutlich besser als ein CLIP-basiertes Modell, das den Prompt "
            "in 77-Token-Blöcke zerlegt.\n\n"
            "Nicht CFG-destilliert: der negative Prompt wirkt wirklich (cfg 4.0), anders "
            "als bei FLUX schnell.\n\n"
            "Den VAE teilt es mit Chroma und Z-Image: Ist eines davon geladen, wird er nicht noch "
            "einmal heruntergeladen."
        ),
        "pros": [
            "Qwen2.5-VL versteht lange Szenenbeschreibungen ohne 77-Token-Blöcke",
            "Negativer Prompt wirkt (cfg 4.0)",
            "Apache-2.0",
        ],
        "cons": [
            "Encoder (9,4 GB) und Modell (12,5 GB) passen nicht gleichzeitig in 16 GB — "
            "jeder Lauf zahlt einen Nachlade-Zyklus",
            "Neu und wenig erprobt; kaum LoRAs oder ControlNets im Umlauf",
            "Nur Text-zu-Bild in NVAI-open; die Edit-Variante ist nicht eingebunden",
        ],
    },
    {
        "id": "chroma1-hd-fp8",
        "name": "Chroma1-HD (fp8, passt in den Speicher)",
        "kind": "image",
        "family": "chroma",
        "workflow": "chroma",
        "files": [
            {"repo": "Comfy-Org/Chroma1-HD_repackaged",
             "file": "split_files/diffusion_models/Chroma1-HD-fp8mixed.safetensors",
             "target": "diffusion_models"},
            {"repo": "comfyanonymous/flux_text_encoders",
             "file": "t5xxl_fp8_e4m3fn_scaled.safetensors", "target": "text_encoders"},
            {"repo": "lodestones/Chroma", "file": "ae.safetensors",
             "target": "vae", "as": "flux_ae.safetensors"},
        ],
        "size_gb": 13.68,
        "vram_gb": 11,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Szenenbilder nach langen Prompts, passt ganz in 16 GB",
        "description": (
            "Dieselbe Chroma1-HD, aber in gemischtem fp8 statt bf16: 8,6 statt 16,6 GB. "
            "Das ist der entscheidende Unterschied auf einer 16-GB-Karte — die bf16-Datei "
            "passt physisch nicht hinein und muss bei jedem Sampling-Schritt über PCIe "
            "nachgeladen werden, was ein Bild von etwa 30 auf 110 Sekunden streckt.\n\n"
            "Inhaltlich unverändert: aus FLUX.1 schnell weiterentwickelt, Apache-2.0, ohne "
            "Inhaltsfilter, und mit funktionierendem negativem Prompt (anders als FLUX "
            "schnell, das CFG-destilliert ist). Genau die Datei, die ComfyUIs eigenes "
            "Chroma-Template lädt.\n\n"
            "Für narrative Szenen mit mehreren Objekten und einer Handlung war es im "
            "direkten Vergleich das treffsicherste der hier verfügbaren Modelle."
        ),
        "pros": [
            "Passt vollständig in den Speicher — rund dreimal schneller als die bf16-Fassung",
            "Negativer Prompt wirkt wirklich (cfg 4.0), anders als bei FLUX schnell",
            "Beste Prompt-Treue bei langen Szenenbeschreibungen im Testvergleich",
            "Apache-2.0, keine Inhaltsfilter",
        ],
        "cons": [
            "fp8 statt bf16 — minimaler Qualitätsverlust gegenüber der großen Datei",
            "Braucht mehr Schritte als FLUX schnell",
            "Community-Projekt ohne Support-Garantie",
        ],
    },
    {
        "id": "chroma1-hd",
        "name": "Chroma1-HD (bf16 — zu groß für 16 GB)",
        "kind": "image",
        "family": "chroma",
        "workflow": "chroma",
        "files": [
            {"repo": "lodestones/Chroma1-HD", "file": "Chroma1-HD.safetensors",
             "target": "diffusion_models"},
            {"repo": "comfyanonymous/flux_text_encoders",
             "file": "t5xxl_fp8_e4m3fn_scaled.safetensors", "target": "text_encoders"},
            {"repo": "lodestones/Chroma", "file": "ae.safetensors",
             "target": "vae", "as": "flux_ae.safetensors"},
        ],
        "size_gb": 21.69,
        "vram_gb": 17,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "warning": "Passt mit 16,6 GB nicht in die Karte — nimm die fp8-Fassung",
        "best_for": "Nur mit mehr als 16 GB VRAM sinnvoll — sonst die fp8-Fassung nehmen",
        "description": (
            "Die volle bf16-Fassung. Inhaltlich identisch mit `chroma1-hd-fp8`, aber die "
            "Datei allein wiegt 16,6 GB und passt damit nicht in eine 16-GB-Karte. ComfyUI "
            "lädt sie dann bei jedem Sampling-Schritt stückweise über PCIe nach — gemessen "
            "rund 110 Sekunden pro Bild statt etwa 30.\n\n"
            "Nur behalten, wenn eine größere Karte im Spiel ist. Sonst ist "
            "`chroma1-hd-fp8` in jeder Hinsicht die bessere Wahl: gleiches Modell, "
            "8 GB weniger, dreifache Geschwindigkeit."
        ),
        "pros": [
            "Volle bf16-Genauigkeit ohne Quantisierungsverlust",
            "Apache-2.0, keine Inhaltsfilter",
        ],
        "cons": [
            "16,6 GB Modelldatei — passt nicht in 16 GB VRAM",
            "Dauerhaftes Nachladen über PCIe: etwa dreimal langsamer als fp8",
            "21,7 GB Download für ein Ergebnis, das die fp8-Fassung schneller liefert",
        ],
    },
    {
        "id": "pony-v6-xl",
        "name": "Pony Diffusion V6 XL",
        "kind": "image",
        "family": "sdxl",
        "workflow": "sdxl",
        "files": [{"repo": "LyliaEngine/Pony_Diffusion_V6_XL",
                   "revision": "14885f1c01d7723bcbf676773def286c1fd733bc",
                   "file": "ponyDiffusionV6XL_v6StartWithThisOne.safetensors", "target": "checkpoints"}],
        "size_gb": 6.46,
        "vram_gb": 8,
        # Bis 1.9.16 „CDLA-Permissive-2.0“: das steht nur in der Kopfzeile des Spiegels, der Text der Karte nennt diese hier
        "license": "Fair AI Public License 1.0-SD (modified)",
        "commercial_ok": True,
        "warning": (
            "Abgewandelte Fair AI Public License: Das Modell darf nicht auf Webseiten oder in Apps rechnen, die damit Geld "
            "einnehmen; für kommerzielle Nutzung bittet der Hersteller um Rücksprache (Adresse auf der Modellkarte). Den "
            "Verkauf erzeugter Bilder gibt er auf Civitai frei."),
        # Werte der Modellkarte (Euler a, 25 Schritte), hier nicht gemessen
        "features": {
            "steps": 25, "sampler": "euler_ancestral", "scheduler": "normal",
            "prompt_hint": (
                "Mit „score_9, score_8_up, score_7_up, score_6_up, score_5_up, score_4_up“ beginnen, dann das Motiv in "
                "kurzen Sätzen oder Tags. „rating_safe“ hält das Bild jugendfrei, „source_cartoon“ oder „source_anime“ "
                "legt den Stil fest. Ein Negativprompt ist laut Modellkarte meist nicht nötig."),
            "placeholder": (
                "score_9, score_8_up, score_7_up, score_6_up, score_5_up, score_4_up, rating_safe, a red dragon curled "
                "around a stone watchtower, snowy mountains, sunrise"),
        },
        "best_for": "Charaktere und Kreaturen, ungefiltert, riesiges LoRA-Ökosystem",
        "description": (
            "Trotz des Namens ein breit einsetzbarer SDXL-Feintune und eine der meistgenutzten "
            "Basen der Szene — ein Großteil aller Charakter-LoRAs setzt darauf auf. Ungefiltert "
            "und sehr gut steuerbar über Qualitäts-Tags (score_9, score_8_up …), die man aber "
            "kennen muss. Für stilisierte Charaktere, Kreaturen und Monster stark."
        ),
        "pros": [
            "Erzeugte Bilder dürfen laut Hersteller verkauft werden",
            "Keine Inhaltsfilter",
            "Enormes LoRA-Ökosystem für Charaktere",
            "Nur 6,5 GB und ~8 GB VRAM",
        ],
        "cons": [
            "Eigene Prompt-Syntax mit score-Tags — ohne die sind Ergebnisse schlecht",
            "Ignoriert natürliche Sprache weitgehend",
            "Für realistische Environments ungeeignet",
        ],
    },
    {
        "id": "noobai-xl-v1.1",
        "name": "NoobAI-XL v1.1",
        "kind": "image",
        "family": "sdxl",
        "workflow": "sdxl",
        "files": [{"repo": "Laxhar/noobai-XL-1.1",
                   "revision": "814a274af2b8097c0828819d561ec74c7d0c6cea",
                   "file": "NoobAI-XL-v1.1.safetensors", "target": "checkpoints"}],
        "size_gb": 6.62,
        "vram_gb": 8,
        # Bis 1.9.16 als kommerziell nutzbar geführt; Karte, Abschnitt II: „We prohibit any form of commercialization,
        # including … model-generated products“
        "license": "Fair AI Public License 1.0-SD (non-commercial)",
        "commercial_ok": False,
        "warning": (
            "Nur nicht kommerziell: Der Hersteller verbietet jede Vermarktung des Modells und der damit erzeugten Bilder. "
            "Für ein verkauftes Spiel ein Modell unter Apache-2.0 nehmen."),
        # Werte der Modellkarte (Euler a, 25 bis 30 Schritte, CFG 5 bis 6), hier nicht gemessen
        "features": {
            "cfg": 5.5, "sampler": "euler_ancestral", "scheduler": "normal",
            "prompt_hint": (
                "Danbooru-Tags, durch Kommas getrennt: erst Anzahl und Figur („1boy“), dann Merkmale, Kleidung und Ort. "
                "Mit „masterpiece, best quality, newest, absurdres, highres, safe“ beginnen; „safe“ hält das Bild "
                "jugendfrei. Negativprompt laut Modellkarte: „worst quality, old, early, low quality, lowres, signature, "
                "username, logo, bad hands, mutated hands“."),
            "placeholder": (
                "masterpiece, best quality, newest, absurdres, highres, safe, 1boy, old knight, full plate armor, "
                "standing, castle courtyard, banner, cloudy sky"),
        },
        "best_for": "Stilisierte 2D-Assets ohne Filter, breiteres Wissen als Illustrious",
        "description": (
            "Auf Illustrious aufgebaut und deutlich weiter trainiert. Kennt mehr Charaktere, "
            "Stile und Konzepte als das Original und filtert nichts. Wenn Illustrious bei "
            "einem Motiv passt, aber inhaltlich ausweicht, ist das hier der direkte Ersatz."
        ),
        "pros": [
            "Ungefiltert bei gleichzeitig sehr guter Tag-Steuerung",
            "Größeres Konzeptwissen als Illustrious v0.1",
            "SDXL-kompatibel: LoRAs und ControlNets funktionieren",
        ],
        "cons": [
            "Nur nicht kommerziell, auch die Bilder",
            "Tag-Syntax nötig (Danbooru-Stil)",
            "Nicht für Fotorealismus",
        ],
    },
    {
        "id": "hidream-o1-dev-fp8",
        "name": "HiDream-O1-Image Dev (fp8, 28 Schritte)",
        "kind": "image",
        "family": "hidream_o1",
        "workflow": "hidream_o1_dev",
        "files": [{"repo": "Comfy-Org/HiDream-O1-Image",
                   "file": "checkpoints/hidream_o1_image_dev_fp8_scaled.safetensors",
                   "target": "checkpoints"}],
        "size_gb": 8.07,
        "vram_gb": 12,
        "license": "MIT",
        "commercial_ok": True,
        "best_for": "Große Bilder (4 MP), Bearbeiten mit Referenzbildern — MIT-Lizenz",
        "description": (
            "HiDream.ai, Mai 2026. 8 Mrd. Parameter, rechnet direkt im Pixelraum: Text-Encoder "
            "und Bildausgabe stecken in einer einzigen Datei, eine eigene VAE gibt es nicht. "
            "Auf rund 4 Megapixel trainiert (2048 × 2048 und ähnliche Formate); kleinere Bilder "
            "werden laut Hersteller deutlich schlechter.\n\n"
            "Die Dev-Fassung ist destilliert: 28 Schritte bei cfg 1, der negative Prompt wirkt "
            "deshalb nicht. Referenzbilder werden an den Prompt gehängt (Bearbeiten, Motive "
            "kombinieren).\n\n"
            "Gemessen auf einer RTX 5060 Ti (fp8, ComfyUI 0.42.1) bei 1728 × 2304: 41 s, beim "
            "ersten Bild mit ComfyUI-Start 87 s. Im Test ganze Figur mit beiden Stiefeln, saubere "
            "Hände; der „glatte graue“ Hintergrund wurde ein gefleckter Stoff. Bearbeiten mit "
            "Referenzbild (104 s) traf die Änderung, machte aber Farben flau und den Hintergrund "
            "dunkel — zum Bearbeiten ist Boogu-Image Edit besser.\n\n"
            "Werte aus ComfyUIs Vorlage image_hidream_o1_dev.json. MIT-Lizenz."
        ),
        "features": {
            "references": 4, "img2img": False, "mask": False, "hires": False,
            "sizes": HIDREAM_O1_SIZES,
            "prompt_hint": ("Ganze Sätze: Stil, Motiv, Material, Licht, Hintergrund. Für "
                            "Bearbeitungen sagen, was sich ändert und was bleibt. Format um "
                            "4 Megapixel wählen, darunter leidet die Qualität."),
        },
        "pros": ["MIT-Lizenz, kommerziell frei", "Eine Datei, 8 GB",
                 "Referenzbilder zum Bearbeiten und Kombinieren", "Nativ 4 Megapixel"],
        "cons": ["Unter 4 Megapixel deutlich schlechter (laut Hersteller)",
                 "Negativer Prompt wirkungslos (destilliert, cfg 1)",
                 "Zensur nicht dokumentiert"],
    },
    {
        "id": "hidream-o1-fp8",
        "name": "HiDream-O1-Image (fp8, 40 Schritte)",
        "kind": "image",
        "family": "hidream_o1",
        "workflow": "hidream_o1",
        "files": [{"repo": "Comfy-Org/HiDream-O1-Image",
                   "file": "checkpoints/hidream_o1_image_fp8_scaled.safetensors",
                   "target": "checkpoints"}],
        "size_gb": 8.07,
        "vram_gb": 12,
        "license": "MIT",
        "commercial_ok": True,
        "best_for": "Volle Qualität mit Negativprompt, 4 MP — langsamer als Dev",
        "description": (
            "Die volle, nicht destillierte Fassung von HiDream-O1-Image: 40 Schritte mit cfg 5, "
            "der negative Prompt wirkt. Dazu glättet ein eigener Knoten die Nähte zwischen den "
            "Bildkacheln. Sonst wie die Dev-Fassung: Pixelraum, eine Datei, rund 4 Megapixel, "
            "Referenzbilder.\n\n"
            "Gemessen auf einer RTX 5060 Ti bei 1728 × 2304: 142 s. Die Vorlage nimmt den Sampler "
            "dpmpp_2m_sde_gpu; mit der fp8-Datei zerfiel der Hintergrund dabei in Blöcke, NVAI-open "
            "nimmt deshalb euler (sauber).\n\n"
            "Werte aus ComfyUIs Vorlage image_hidream_o1.json, Sampler geändert. MIT-Lizenz."
        ),
        "features": {
            "references": 4, "img2img": False, "mask": False, "hires": False,
            "sizes": HIDREAM_O1_SIZES,
            "prompt_hint": ("Ganze Sätze: Stil, Motiv, Material, Licht, Hintergrund. Der "
                            "Negativprompt wirkt (cfg 5). Format um 4 Megapixel wählen."),
        },
        "pros": ["MIT-Lizenz", "Negativer Prompt wirkt (cfg 5)", "Referenzbilder", "Nativ 4 Megapixel"],
        "cons": ["40 Schritte bei 4 MP: deutlich langsamer als Dev", "Zensur nicht dokumentiert"],
    },
    {
        "id": "boogu-image-turbo-nvfp4",
        "name": "Boogu-Image 0.1 Turbo (NVFP4, 4 Schritte)",
        "kind": "image",
        "family": "boogu",
        "workflow": "boogu_turbo",
        "files": [{"repo": "Comfy-Org/Boogu-Image",
                   "file": "diffusion_models/boogu_image_turbo_hotfix_nvfp4.safetensors",
                   "target": "diffusion_models"}, *BOOGU_FILES_SHARED],
        "size_gb": 16.59,
        "vram_gb": 11,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Schnelle Entwürfe in 4 Schritten — Apache-2.0",
        "description": (
            "Boogu, Juni 2026 (Forschungsprojekt, Version 0.1). 10 Mrd. Parameter mit Qwen3-VL-8B "
            "als Text-Encoder. Die Turbo-Fassung rechnet 4 Schritte bei cfg 1, der negative "
            "Prompt wirkt nicht. NVAI-open nimmt die korrigierte „hotfix“-Fassung.\n\n"
            "Gemessen auf einer RTX 5060 Ti bei 832 × 1216: 9,8 s, beim ersten Bild 17 s. Im Test "
            "ganze Figur, glatter grauer Hintergrund wie verlangt.\n\n"
            "Werte aus ComfyUIs Vorlage image_boogu_image_0_1_turbo_t2i.json. Apache-2.0."
        ),
        "features": {"references": 0, "img2img": False, "mask": False, "hires": False,
                     "prompt_hint": "Ganze Sätze: Stil, Motiv, Material, Licht, Hintergrund."},
        "pros": ["Apache-2.0", "4 Schritte", "NVFP4: Modell nur 5,8 GB"],
        "cons": ["Version 0.1, laut Hersteller Forschungsprojekt",
                 "Negativer Prompt wirkungslos (cfg 1)", "Text-Encoder 10,6 GB",
                 "Zensur nicht dokumentiert"],
    },
    {
        "id": "boogu-image-nvfp4",
        "name": "Boogu-Image 0.1 Base (NVFP4, 25 Schritte)",
        "kind": "image",
        "family": "boogu",
        "workflow": "boogu",
        "files": [{"repo": "Comfy-Org/Boogu-Image",
                   "file": "diffusion_models/boogu_image_base_nvfp4.safetensors",
                   "target": "diffusion_models"}, *BOOGU_FILES_SHARED],
        "size_gb": 16.59,
        "vram_gb": 11,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Volle Qualität mit Negativprompt — Apache-2.0",
        "description": (
            "Die nicht destillierte Base-Fassung von Boogu-Image 0.1: 25 Schritte mit cfg 3,5, "
            "der negative Prompt wirkt. Text-Encoder und VAE teilt sie mit Turbo und Edit.\n\n"
            "Werte wie in ComfyUIs Vorlage image_boogu_image_0_1_edit.json (eine eigene "
            "Text-zu-Bild-Vorlage für Base gibt es nicht). Gemessen auf einer RTX 5060 Ti bei "
            "832 × 1216: 66 s. Apache-2.0."
        ),
        "features": {"references": 0, "img2img": False, "mask": False, "hires": False,
                     "prompt_hint": "Ganze Sätze: Stil, Motiv, Material, Licht, Hintergrund. Der Negativprompt wirkt."},
        "pros": ["Apache-2.0", "Negativer Prompt wirkt (cfg 3,5)"],
        "cons": ["Version 0.1, laut Hersteller Forschungsprojekt", "Zensur nicht dokumentiert"],
    },
    {
        "id": "boogu-image-edit-nvfp4",
        "name": "Boogu-Image 0.1 Edit (NVFP4, Bearbeiten)",
        "kind": "image",
        "family": "boogu",
        "workflow": "boogu",
        "files": [{"repo": "Comfy-Org/Boogu-Image",
                   "file": "diffusion_models/boogu_image_edit_nvfp4.safetensors",
                   "target": "diffusion_models"}, *BOOGU_FILES_SHARED],
        "size_gb": 16.59,
        "vram_gb": 11,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Ein Bild nach Anweisung ändern — Apache-2.0",
        "description": (
            "Die Bearbeiten-Fassung von Boogu-Image 0.1: ein Referenzbild plus Anweisung "
            "(„remove the hat“, „make it winter“). Das Bild geht zweimal ein: als Bildverständnis "
            "für die Anweisung und als Referenz für den Inhalt. 25 Schritte, cfg 3,5.\n\n"
            "Gemessen auf einer RTX 5060 Ti bei 832 × 1216: rund 147 s. Im Test („Tropenhelm durch "
            "rote Baseballkappe ersetzen“) änderte es nur den Hut; Gesicht, Kleidung, Tasche, "
            "Stiefel und Hintergrund blieben gleich.\n\n"
            "Werte aus ComfyUIs Vorlage image_boogu_image_0_1_edit.json. Apache-2.0."
        ),
        "features": {"references": 4, "img2img": False, "mask": False, "hires": False,
                     "prompt_hint": ("Anweisung, was sich ändern soll, und was bleiben soll. "
                                     "Am besten ein Referenzbild; mehrere sind erlaubt.")},
        "pros": ["Apache-2.0-Alternative zum Bearbeiten mit FLUX 3", "Anweisung in Alltagssprache"],
        "cons": ["Braucht ein Referenzbild", "Version 0.1, laut Hersteller Forschungsprojekt",
                 "Zensur nicht dokumentiert"],
    },
    {
        "id": "qwen-image-edit-2511",
        "name": "Qwen-Image-Edit-2511 (FP8, Lightning, Bearbeiten)",
        "kind": "image",
        "family": "qwenimageedit",
        "workflow": "qwen_image_edit",
        "files": QWEN_EDIT_2511_FILES,
        "size_gb": 31.0,
        "model_gb": 20.5,
        "vram_gb": 16,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Dieselbe Person oder Figur in neuer Haltung und Szene — Apache-2.0",
        "description": (
            "Das Bearbeitungsmodell von Qwen (Alibaba), Fassung 2511, mit der Lightning-LoRA in 8 Schritten "
            "(cfg 1). Bis zu drei Referenzbilder gehen über das Bildverständnis von Qwen2.5-VL und als Referenz "
            "ein; die Ausgabegröße ist frei. Darauf trainiert, dieselbe Person oder Figur in neue Haltungen und "
            "Szenen zu setzen: Der LoRA-Assistent baut damit seine Datensätze (eine Figur in 24 Haltungen).\n\n"
            "Dieselben Dateien wie „Aus der Vorlage erzeugen“ im LoRA-Assistenten: Löschen entfernt sie auch dort, "
            "der Assistent lädt sie bei Bedarf neu. Text-Encoder und VAE teilt es mit Qwen-Image-2512. Das "
            "fp8-Modell (20,5 GB) passt nicht ganz in 16 GB, ComfyUI lagert Teile aus. Gemessen auf einer "
            "RTX 5060 Ti: rund 44 s je Bild im LoRA-Assistenten, vier Bilder in 1296 × 720 in 144 s samt Laden.\n\n"
            "Person aus einem Foto (Test 23.11.2026, dasselbe Foto und derselbe Text wie mit FLUX 3): Augen in "
            "allen vier Bildern sauber, das Gesicht aber weniger getroffen als mit FLUX 3, eher eine ähnliche "
            "Person. Für echte Personen deshalb FLUX 3. Apache-2.0."
        ),
        "features": {"references": 3, "img2img": False, "mask": False, "hires": False, "negative_prompt": False,
                     "prompt_hint": ("Ganze englische Sätze: was gleich bleibt (Gesicht, Haare, Kleidung) und was "
                                     "neu ist (Haltung, Ort, Licht). Referenzbilder heißen im Prompt „the first "
                                     "image“, „the second image“. Der Negativprompt wirkt hier nicht (cfg 1).")},
        "pros": ["Apache-2.0, ohne Umsatzgrenze",
                 "Hält dieselbe Figur über viele Haltungen (LoRA-Assistent: 24 Haltungen aus einer Vorlage)",
                 "Bis zu drei Referenzbilder, Ausgabegröße frei"],
        "cons": ["20,5-GB-Modell auf 16 GB: Teile werden ausgelagert, langsamer als FLUX 3",
                 "Negativprompt wirkungslos (cfg 1)", "Zensur nicht dokumentiert"],
    },
    {
        # Jeveration (seit 1.2.0): kein Diffusionsmodell, sondern ein
        # eingefrorenes Qwen3.5-4B, das das ganze Bild in EINEM Vorwärtslauf entscheidet. Rechnet im eigenen Worker
        # (server/workers/jeveration_worker.py), nicht in ComfyUI. Die vier Repos mit festen Revisionen: die, gegen
        # die Jeveration trainiert ist (jeveration/config.py des Projekts) und die getestet sind.
        "id": "jeveration",
        "name": "Jeveration (Entwürfe in 0,15 s)",
        "kind": "image",
        "family": "jeveration",
        "workflow": "jeveration",
        "files": [
            {"repo": "linlinlinlinsdada/Jeveration", "revision": "48c66dceebe76fbfa588072547d5360f8029ee29",
             "snapshot": True, "target": "jeveration/jeveration", "check": "decoder512.pt",
             "allow_patterns": ["jeveration.pt", "decoder512.pt", "config.json", "README.md"]},
            {"repo": "Qwen/Qwen3.5-4B", "revision": "851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a",
             "snapshot": True, "target": "jeveration/qwen3.5-4b",
             "check": "model.safetensors-00002-of-00002.safetensors",
             "allow_patterns": ["*.json", "*.safetensors", "*.txt", "*.jinja", "LICENSE"]},
            {"repo": "turkeyju/tokenizer_tatitok_bl128_vq", "revision": "7650d466a955c754265d20e57513518a4e049f00",
             "snapshot": True, "target": "jeveration/tatitok", "check": "model.safetensors",
             "allow_patterns": ["config.json", "model.safetensors"]},
            {"repo": "timm/vit_large_patch14_clip_336.openai", "revision": "81e38efc4637de5023b10e75a7f9bd1c6fa6b010",
             "snapshot": True, "target": "jeveration/clip", "check": "open_clip_model.safetensors",
             "allow_patterns": ["open_clip_model.safetensors"]},
        ],
        "size_gb": 17.9,
        "model_gb": 11.2,
        "vram_gb": 11.7,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Sofort-Entwürfe: acht Bilder in zwei Sekunden, den besten dann fertigstellen",
        "description": (
            "Kein Diffusionsmodell: Ein eingefrorenes Sprachmodell (Qwen3.5-4B mit Adaptern) liest den Prompt und "
            "entscheidet alle 128 Bild-Token in einem einzigen Durchlauf, ein Decoder macht daraus 512 × 512 Pixel "
            "(Liu, Li, Zhang, Wang 2026). Gemessen auf einer RTX 5060 Ti: 135 bis 170 ms je Bild, rund 30-mal "
            "schneller als Krea 2 Turbo in derselben Größe.\n\n"
            "Anordnung und Licht gelingen, Schrift nicht (Buchstabensalat statt „SUPPLIES“), Konstruktion und "
            "Gesichter bleiben grob. Gedacht als Entwurf: unter den Ergebnissen „⇧ Fertigstellen“ gibt den "
            "gewählten Entwurf als Startbild an Qwen-Image-2512 (mit der Wuli-Turbo-LoRA in rund 22 s). Bei "
            "Änderungsgrad 0,55 blieben Anordnung und Licht, der Blickwinkel meist, und „SUPPLIES“ stand in 5 von 6 "
            "Bildern richtig.\n\n"
            "Rechnet in einem eigenen Prozess neben ComfyUI; wechselt sich auf 16 GB mit den anderen Modellen ab "
            "und wartet bei genug Arbeitsspeicher dort (zurück in rund 2,5 s). Nur NVIDIA ab RTX 30 mit 16 GB."
        ),
        "features": {
            "steps": 1, "cfg": 1.0, "negative_prompt": False, "img2img": False, "mask": False, "outpaint": None,
            "references": 0, "hires": False, "text_rendering": False, "loras": False,
            "sizes": [{"label": "512 × 512 — Jeveration", "w": 512, "h": 512}], "sizes_only": True,
            "draft": True,
            "prompt_hint": ("Ganze englische Sätze: Medium und Stil, Motiv, Licht, Hintergrund. Gleiche Dinge ordnen statt "
                            "zählen („behind it a row of separate houses, each with its own chimney“). Schrift "
                            "gelingt nicht; die kommt beim Fertigstellen."),
            "placeholder": ("Watercolor illustration of a cozy mountain village in autumn at golden hour. In the front an "
                            "old stone bridge over a small river, behind it a row of separate wooden houses with red "
                            "roofs, each with its own chimney."),
        },
        "pros": ["Ein Bild in rund 0,15 s: acht Entwürfe in gut zwei Sekunden",
                 "Anordnung und Licht gelingen, gut zum Ausprobieren von Prompts",
                 "Apache-2.0, ohne Umsatzgrenze"],
        "cons": ["Nur 512 × 512", "Keine Schrift, wenig Konstruktionsdetails, grobe Gesichter",
                 "Nur NVIDIA ab RTX 30 mit 16 GB", "17,9 GB Download für einen Entwurfsschritt"],
    },
    {
        "id": "sdxl-vae-fp16",
        "name": "SDXL VAE (fp16-fix)",
        "kind": "image",
        "family": "sdxl",
        "workflow": None,
        "files": [{"repo": "madebyollin/sdxl-vae-fp16-fix",
                   "file": "sdxl_vae.safetensors", "target": "vae"}],
        "size_gb": 0.31,
        "vram_gb": 0,
        "license": "MIT",
        "commercial_ok": True,
        "best_for": "Zubehör: behebt Artefakte bei SDXL-Feintunes",
        "description": (
            "Kein eigenständiges Modell, sondern ein Ersatz-VAE. Hilft, wenn SDXL-Feintunes "
            "schwarze Flächen oder Farbstiche produzieren."
        ),
        "pros": ["Winzig", "Behebt bekannte fp16-Artefakte"],
        "cons": ["Allein nutzlos — nur in Kombination mit einem SDXL-Checkpoint"],
    },
]

# --------------------------------------------------------------- AUDIO

AUDIO_MODELS: list[dict[str, Any]] = [
    {
        "id": "stable-audio-open-1.0",
        "name": "Stable Audio Open 1.0",
        "kind": "audio",
        "family": "stable_audio",
        "workflow": "stable_audio",
        "files": [
            {"repo": "Comfy-Org/stable-audio-open-1.0_repackaged",
             "file": "stable-audio-open-1.0.safetensors", "target": "checkpoints"},
            # Der Checkpoint enthaelt keinen Text-Encoder -- ComfyUI erwartet ihn
            # separat unter dem Namen t5_base.safetensors.
            {"repo": "google-t5/t5-base", "file": "model.safetensors",
             "target": "text_encoders", "as": "t5_base.safetensors"},
        ],
        "size_gb": 5.41,
        "vram_gb": 6,
        "license": "Stability AI Community License",
        "commercial_ok": True,
        "features": {"max_seconds": 47},
        "best_for": "Soundeffekte und Ambient-Loops — der Game-Dev-Fall",
        "description": (
            "Auf Soundeffekte und Klanglandschaften trainiert, nicht auf Songs. Genau das, "
            "was man beim Spielebau ständig braucht: Schritte auf Kies, Schwerthieb, "
            "Türknarren, Regen, Lagerfeuer, Menschenmenge. Erzeugt bis zu 47 Sekunden bei "
            "44,1 kHz Stereo. Beschreibe den Klang, nicht die Musik."
        ),
        "pros": [
            "Klar der beste Kandidat für SFX und Ambience",
            "Nur ~6 GB VRAM, läuft nebenher",
            "47 s am Stück reichen für Loops",
        ],
        "cons": [
            "Kann keine Musik mit Struktur und keinen Gesang",
            "Community License mit 1-Mio.-USD-Umsatzgrenze",
            "Ergebnisse brauchen oft Nachbearbeitung (Schnitt, Loop-Punkte)",
        ],
    },
    {
        "id": "stable-audio-3-medium",
        "name": "Stable Audio 3 Medium",
        "kind": "audio",
        "family": "stable_audio3",
        "workflow": "stable_audio_3",
        "files": [
            {"repo": "Comfy-Org/stable-audio-3",
             "file": "checkpoints/stable_audio_3_medium.safetensors", "target": "checkpoints"},
            # Text-Encoder T5Gemma separat, wie in ComfyUIs Vorlage audio_stable_audio_3_medium
            {"repo": "Comfy-Org/stable-audio-3",
             "file": "text_encoders/t5gemma_b_b_ul2.safetensors", "target": "text_encoders"},
        ],
        "size_gb": 10.41,
        "vram_gb": 10,
        "license": "Stability AI Community License",
        "commercial_ok": True,
        "best_for": "Instrumentale Spielmusik, Ambient und Spannungsflächen",
        "description": (
            "Das Musikmodell von Stability AI aus dem Jahr 2026, destilliert auf 8 Schritte. "
            "Erzeugt instrumentale Stücke in 44,1 kHz Stereo, in NVAI-open bis 5 Minuten (laut "
            "Stability kann das Modell bis 6:20), laut Stability nur mit lizenzierten Daten "
            "trainiert. Kein Gesang und keine Liedtexte, "
            "ein Chor kommt höchstens als wortlose Klangfläche. Gattung, Instrumente, Stimmung "
            "und Tempo beschreiben, als Satz oder als Liste."
        ),
        "pros": [
            "Laut Stability nur mit lizenzierten Daten trainiert",
            "Bis 5 Minuten am Stück, 44,1 kHz Stereo; gemessen 60 s in 9–12 s, 300 s in 64 s",
            "Destilliert: 8 Schritte, CFG 1",
        ],
        "cons": [
            "Kein Gesang, keine Liedtexte",
            "Community License mit 1-Mio.-USD-Umsatzgrenze; der Text-Encoder (T5Gemma) steht unter den Gemma-Bedingungen",
            "Lange Stücke brauchen viel Grafikspeicher: 300 s füllten 16 GB fast ganz (60 s: 9,7 GB)",
            "Neu in NVAI-open, noch wenig erprobt",
        ],
    },
    # Karten ohne CUDA/ROCm (seit 0.5.35): Stable Audio 3 als GGUF ueber audio.cpp und Vulkan (audiocpp.py), nur dort
    # sichtbar (registry._visible). Gemessen auf der RTX 5060 Ti ohne Matrix-Einheiten, wie eine RX 5700 XT.
    {
        "id": "stable-audio-3-small-sfx-gguf",
        "name": "Stable Audio 3 Small SFX (Vulkan)",
        "kind": "audio",
        "family": "stable_audio",
        "workflow": "audiocpp_stable_audio",
        "engine": "audiocpp",
        "files": [{"repo": "audio-cpp/audio.cpp-gguf",
                   "file": "Stable-Audio-3-Small-SFX-GGUF/stable-audio-3-small-sfx-q8_0.gguf",
                   "target": "audiocpp/Stable-Audio-3-Small-SFX-GGUF"}],
        "size_gb": 1.68,
        "vram_gb": 3,
        "license": "Stability AI Community License",
        "commercial_ok": True,
        "features": {"max_seconds": 120},
        "best_for": "Geräusche auf Karten ohne CUDA und ROCm (über Vulkan)",
        "description": (
            "Das kleine Geräuschmodell aus der Familie Stable Audio 3 von Stability AI, als GGUF (Q8) über audio.cpp "
            "und Vulkan: für ältere Radeons und Intel-Karten, auf denen PyTorch nicht rechnet. Den Klang beschreiben, "
            "nicht die Szene: Material, Anschlag, Raum."
        ),
        "pros": [
            "Gemessen ohne Matrix-Einheiten: 6 s Geräusch in rund 8 s samt Laden",
            "Klein: 1,7 GB, wenig Grafikspeicher",
        ],
        "cons": [
            "Community License mit 1-Mio.-USD-Umsatzgrenze",
            "Ein anderes Modell als Stable Audio Open: Klang und Verhalten beim Prompt weichen ab",
            "Neu in NVAI-open, noch wenig erprobt",
        ],
        "features": {"recommended": {"seconds": 6}},
    },
    {
        "id": "stable-audio-3-medium-gguf",
        "name": "Stable Audio 3 Medium (Vulkan)",
        "kind": "audio",
        "family": "stable_audio3",
        "workflow": "audiocpp_stable_audio",
        "engine": "audiocpp",
        "files": [{"repo": "audio-cpp/audio.cpp-gguf",
                   "file": "Stable-Audio-3-Medium-GGUF/stable-audio-3-medium-q8_0.gguf",
                   "target": "audiocpp/Stable-Audio-3-Medium-GGUF"}],
        "size_gb": 3.58,
        "vram_gb": 5,
        "license": "Stability AI Community License",
        "commercial_ok": True,
        "best_for": "Instrumentale Musik auf Karten ohne CUDA und ROCm (über Vulkan)",
        "description": (
            "Dasselbe Musikmodell wie Stable Audio 3 Medium, als GGUF (Q8) über audio.cpp und Vulkan, für ältere "
            "Radeons und Intel-Karten. Gattung, Instrumente, Schlagwerk und Stimmung in einem Satz beschreiben, dann "
            "„BPM: 100.“"
        ),
        "pros": [
            "Gemessen ohne Matrix-Einheiten: 30 s Musik in rund 8 s samt Laden",
            "3,6 statt 10,4 GB und viel weniger Grafikspeicher als der Weg über ComfyUI",
        ],
        "cons": [
            "Kein Gesang, keine Liedtexte",
            "Community License mit 1-Mio.-USD-Umsatzgrenze",
            "Neu in NVAI-open, noch wenig erprobt",
        ],
        "features": {"recommended": {"seconds": 30}},
    },
]

# --------------------------------------------------------------- SPRACHE (seit 0.5.21)

QWEN3TTS_ALLOW = ["*.json", "*.safetensors", "*.txt"]
QWEN3TTS_LANGUAGES = ["auto", "de", "en", "fr", "es", "it", "pt", "ru", "zh", "ja", "ko"]
# Chatterbox: die Sprachen, für die das venv alles mitbringt (Chinesisch, Japanisch, Russisch und Hebräisch bräuchten
# eigene Pakete für Silbentrennung, Lesung und Betonung; die spricht Qwen3-TTS)
CHATTERBOX_LANGUAGES = ["ar", "da", "de", "el", "en", "es", "fi", "fr", "hi", "it", "ko", "ms", "nl", "no", "pl", "pt",
                        "sv", "sw", "tr"]
CHATTERBOX_ALLOW = ["t3_mtl23ls_v3.safetensors", "s3gen.pt", "ve.pt", "conds.pt", "grapheme_mtl_merged_expanded_v1.json",
                    "Cangjie5_TC.json", "README.md"]
SPEECH_MODELS: list[dict[str, Any]] = [
    {
        "id": "qwen3-tts-1.7b",
        "name": "Qwen3-TTS 1.7B",
        "kind": "speech",
        "family": "qwen3_tts",
        "workflow": "qwen3tts",
        # Zwei Snapshots: VoiceDesign (Stimme aus einer Beschreibung) und Base (Stimme aus einer Aufnahme). Der Worker
        # (server/workers/qwen3tts_worker.py, faster-qwen3-tts) haelt immer nur eins davon im Speicher.
        "files": [
            {"repo": "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign", "snapshot": True,
             "target": "qwen3-tts/12Hz-1.7B-VoiceDesign", "check": "model.safetensors",
             "allow_patterns": QWEN3TTS_ALLOW},
            {"repo": "Qwen/Qwen3-TTS-12Hz-1.7B-Base", "snapshot": True,
             "target": "qwen3-tts/12Hz-1.7B-Base", "check": "model.safetensors",
             "allow_patterns": QWEN3TTS_ALLOW},
        ],
        "size_gb": 9.06,
        "vram_gb": 5,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Sprecherstimme: eine Stimme beschreiben oder aus einer kurzen Aufnahme übernehmen",
        "description": (
            "Das Sprachmodell von Alibabas Qwen-Team (Januar 2026) in zwei Fassungen: VoiceDesign macht aus "
            "einer Beschreibung eine Stimme („eine ruhige, tiefe Männerstimme, etwa fünfzig, warm und leicht "
            "rau“), Base übernimmt eine Stimme aus einer Aufnahme von wenigen Sekunden. Im Studio wird die "
            "erste Zeile einer Stimme zur Vorlage der übrigen, damit sie gleich klingen. Zehn Sprachen, "
            "darunter Deutsch und Englisch. Rechnet mit faster-qwen3-tts (CUDA-Graphen) in einem eigenen "
            "Prozess neben ComfyUI."
        ),
        "pros": [
            "Apache-2.0: kommerziell ohne Umsatzgrenze",
            "Gemessen auf der RTX 5060 Ti: 5,8 s deutsche Sprache in 2,3 s, eine übernommene Stimme in 2 s",
            "Whisper erkannte jedes Wort der deutschen Testsätze wieder",
            "Gleicher Seed, gleiche Aufnahme",
        ],
        "cons": [
            "Kein Gesang",
            "Eine Stimme aus einer Beschreibung fällt je Seed anders aus: Proben anhören, dann die beste als "
            "Vorlage nehmen",
            "Lädt 9 GB (beide Fassungen) und braucht rund 5 GB Grafikspeicher",
            "Stimmen nur aus Aufnahmen übernehmen, deren Sprecher zugestimmt haben",
        ],
        "features": {
            "languages": QWEN3TTS_LANGUAGES,
            "voice_design": True,
            "voice_clone": True,
            "max_chars": 1500,
            "prompt_hint": (
                "Die Stimme in einem Satz beschreiben: Geschlecht, Alter, Tonlage, Tempo und Stimmung, etwa "
                "„eine ruhige, tiefe Männerstimme, etwa fünfzig, warm und leicht rau“. Der Text wird so "
                "gesprochen, wie er dasteht; Satzzeichen setzen Pausen."
            ),
            "best_for_task": "voice_design",
        },
    },
    {
        # Chatterbox Multilingual V3 (seit 1.9.8, Resemble AI, MIT): Stimme aus einer Aufnahme in 19 Sprachen, auch die,
        # die Qwen3-TTS fehlen (Türkisch u. a.). Worker server/workers/chatterbox_worker.py im eigenen venv; die zweite
        # Datei (WavLM-SV) misst nur, wie ähnlich jeder Take der Stimmprobe ist, und sortiert danach.
        # Gemessen 14.12.2026 (RTX 5060 Ti): eine echte türkische Stimme 0,92-0,96 WavLM-Ähnlichkeit, LTX-Stimme 0,76; dieselbe
        # Stimme auf Englisch und Deutsch 0,90-0,96 gegen 0,47-0,95 mit Qwen3-TTS (notizen/audio.md).
        "id": "chatterbox-multilingual-v3",
        "name": "Chatterbox Multilingual V3",
        "kind": "speech",
        "family": "chatterbox",
        "workflow": "chatterbox",
        "files": [
            {"repo": "ResembleAI/chatterbox", "revision": "5bb1f6ee58e50c3b8d408bc82a6d3740c2db6e18", "snapshot": True,
             "target": "chatterbox/multilingual-v3", "check": "t3_mtl23ls_v3.safetensors",
             "allow_patterns": CHATTERBOX_ALLOW},
            {"repo": "microsoft/wavlm-base-plus-sv", "revision": "feb593a6c23c1cc3d9510425c29b0a14d2b07b1e",
             "snapshot": True, "target": "chatterbox/wavlm-base-plus-sv", "check": "pytorch_model.bin",
             "allow_patterns": ["config.json", "preprocessor_config.json", "pytorch_model.bin", "README.md"]},
        ],
        "size_gb": 3.61,
        "vram_gb": 4,
        "license": "MIT",
        "commercial_ok": True,
        "best_for": "Stimme aus einer Aufnahme, in 19 Sprachen, auch Türkisch",
        "description": (
            "Chatterbox Multilingual V3 von Resemble AI übernimmt eine Stimme aus rund zehn Sekunden Aufnahme, ohne "
            "Training, und spricht damit 19 Sprachen: neben Deutsch und Englisch auch die, die Qwen3-TTS fehlen, etwa "
            "Türkisch, Niederländisch, Polnisch, Schwedisch, Arabisch und Hindi. NVAI-open sucht aus der Aufnahme "
            "selbst das beste Stück, rechnet auf Wunsch mehrere Takes, misst jeden auf Stimmähnlichkeit und richtige "
            "Wörter (mit Whisper aus dem Bereich „Audio“, wenn eingerichtet) und legt den besten nach vorn. Jede "
            "Ausgabe trägt ein unhörbares Wasserzeichen (Perth), das sie als KI-Stimme ausweist."
        ),
        "pros": [
            "MIT: kommerziell ohne Umsatzgrenze",
            "Gemessen: eine echte türkische Stimme 0,92–0,96 ähnlich (so nah wie seine eigenen Aufnahmen "
            "untereinander, 0,93–0,99); dieselbe Stimme auf Englisch und Deutsch 0,90–0,96 (Qwen3-TTS 0,47–0,95)",
            "Trifft die Tonlage: 139–162 Hz bei einem Sprecher mit 152 Hz (Qwen3-TTS auf Deutsch 200–218 Hz)",
            "Rund 5 s je Satz auf der RTX 5060 Ti, 3,6 GB Grafikspeicher",
            "Mehrere Takes in einem Auftrag, der beste zuerst; falsche Wörter (oft Namen) rutschen nach hinten",
        ],
        "cons": [
            "Keine Stimme aus einer Beschreibung: ohne Aufnahme spricht eine eingebaute Stimme (dafür Qwen3-TTS)",
            "Kein Gesang",
            "Ausdruck nur grob steuerbar (exaggeration 0,5 ruhig, 0,7 angespannt); die Betonung anhören",
            "Chinesisch, Japanisch, Russisch und Hebräisch hier nicht eingerichtet: dafür Qwen3-TTS",
            "Auf Radeons (ROCm) noch nicht gemessen",
            "Stimmen nur aus Aufnahmen übernehmen, deren Sprecher zugestimmt haben",
            "Das Messmodell WavLM-SV (0,4 GB) steht unter CC BY-SA 3.0; es bewertet nur, die Stimme kommt von "
            "Chatterbox",
        ],
        "features": {
            "languages": CHATTERBOX_LANGUAGES,
            "voice_design": False,
            "voice_clone": True,
            "takes": 6,
            "max_chars": 300,
            "recommended": {"takes": 3, "exaggeration": 0.5, "cfg_weight": 0.5},
            "best_for_task": "voice_clone",
            "prompt_hint": (
                "Eine Aufnahme der Stimme wählen (Ton oder Video, am besten 8–10 s durchgehend gesprochen, ohne Musik); "
                "NVAI-open nimmt das beste Stück selbst. Die Sprache des Textes angeben. Ruhige Sätze mit Ausdruck "
                "0,5, angespannte oder laute mit 0,7 und Bindung 0,3. Drei Takes rechnen und anhören."
            ),
        },
    },
]

# --------------------------------------------------------------- VIDEO

# LTX-2.5: was beide Fassungen (NVFP4 fuer RTX 50, INT8 fuer RTX 20/30/40) teilen. Die optionalen
# Dateien schalten Zusatzfunktionen frei (registry.is_installed/features_for): den Laengenkopf fuer
# "Laenge automatisch", den zeitlichen Hochskalierer fuer DFR mit 48 fps und das Detail-IC-LoRA fuer
# DFR. Das IC-LoRA liegt in einem eigenen Repo mit eigener Freigabe auf Hugging Face; fehlt sie,
# laeuft LTX-2.5 trotzdem, nur ohne DFR.
# W4A8-Fassung von LTX-2.5 (neuregex, fester Stand)
LTX25_W4A8_REPO = "neuregex/LTX-2.5-w4a8-comfy"
LTX25_W4A8_REV = "3ed7991ccda2b07db86e9ba197e2049fde768070"
LTX25_SHARED_FILES: list[dict[str, Any]] = [
    {"repo": "Lightricks/LTX-2.5",
     "file": "text_encoders/gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors",
     "target": "text_encoders"},
    {"repo": "Lightricks/LTX-2.5", "file": "vae/ltx-2.5-video-vae-bf16.safetensors", "target": "vae"},
    {"repo": "Lightricks/LTX-2.5", "file": "vae/ltx-2.5-audio-vae-bf16.safetensors", "target": "vae"},
    {"repo": "Lightricks/LTX-2.5",
     "file": "latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors",
     "target": "latent_upscale_models"},
    {"repo": "Lightricks/LTX-2.5", "file": "model_patches/ltx-2.5-duration-head-bf16.safetensors",
     "target": "model_patches", "optional": "auto_duration"},
    {"repo": "Lightricks/LTX-2.5",
     "file": "latent_upscale_models/ltx-2.5-latent-temporal-upscaler-x2-bf16-1.0.safetensors",
     "target": "latent_upscale_models", "optional": "temporal_upscale"},
    {"repo": "Lightricks/LTX-2.5-22b-IC-LoRA-Pixel-Spatial-Upscaler",
     "file": "ltx-2.5-22b-ic-lora-pixel-spatial-upscaler-x2-1.0.safetensors",
     "target": "loras", "optional": "dfr"},
    # Layout-To-Render (seit 0.5.36): IC-LoRA, das ein grobes Layout-Video in eine fertige Einstellung verwandelt;
    # die zwei Knoten dazu laedt nodepacks.py beim ersten Auftrag von GitHub (LTX-2 Community License)
    {"repo": "Lightricks/LTX-2.5-22b-IC-LoRA-Layout-To-Render",
     "file": "ltx-2.5-22b-ic-lora-layout-to-render-1.0.safetensors",
     "target": "loras", "optional": "layout"},
    # Schnelles Dekodieren (seit 1.7.0): das Faltungs-VAE (dasselbe wie für die Vulkan-Fassung, 1,45 GB), zeitlich am
    # Stück und seit 1.16.0 ohne Kacheln. Gemessen RTX 5060 Ti, 5 s: 1080p 20,2 statt 72,4 s, 720p 8,4 statt 28,9 s,
    # Spitze 5,5 GB; Bild etwas kontrastreicher, keine Nähte. Ohne die Datei bleibt es beim
    # Diffusions-Decoder.
    {"repo": "unsloth/LTX-2.5-GGUF", "file": "vae/ltx-2.5-video-vae-conv-bf16.safetensors", "target": "vae",
     "optional": "fast_decode"},
    # Im Video tauschen (seit 1.8.7, Nutzer 6.12.2026: „klamoten oder objekte auf einem video zu tauschen, oder die
    # pose“): SDPose (MIT) liest die Posen, Union-Control (für LTX-2.3 trainiert, Lightricks setzt es mit 2.5 ein)
    # führt. Nicht aufgenommen: In-/Outpainting (2.3) ließ mit LTX-2.5 NVFP4 die Grünfläche stehen, DubIt mit
    # eingefrorenem Ton behielt die alten Lippen (notizen/video.md, 6.12.2026).
    {"repo": "Lightricks/LTX-2.3-22b-IC-LoRA-Union-Control",
     "file": "ltx-2.3-22b-ic-lora-union-control-ref0.5.safetensors", "target": "loras", "optional": "pose_control"},
    {"repo": "Comfy-Org/SDPose", "file": "checkpoints/sdpose_wholebody_fp16.safetensors", "target": "checkpoints",
     "optional": "pose_control"},
    {"repo": "Comfy-Org/SDPose", "file": "diffusion_models/rt_detr_v4-x-hgnet_fp16.safetensors",
     "target": "diffusion_models", "optional": "pose_control"},
]

# Breite und Hoehe auf Vielfachen von 64 (die erste Stufe rechnet auf halber Groesse).
# 1080p zuerst (Nutzer, 24.10.: "die höhere Qualität immer bevorzugen, aber darauf hinweisen"); die
# Generieren-Seite nimmt das erste Format als Vorgabe. Gemessen 5 s mit INT8-Attention (30.11.2026): 1080p 159-170 s
# (ohne 209 s), 720p 76 s (ohne 93 s).
LTX25_SIZES = [
    {"label": "1920 × 1088 — 1080p, beste Qualität (rund doppelt so lang)", "w": 1920, "h": 1088},
    {"label": "1088 × 1920 — 1080p hochkant, beste Qualität", "w": 1088, "h": 1920},
    {"label": "1280 × 704 — 16:9, 720p, schneller", "w": 1280, "h": 704},
    {"label": "704 × 1280 — 9:16, hochkant, schneller", "w": 704, "h": 1280},
    {"label": "1024 × 576 — 16:9, am schnellsten", "w": 1024, "h": 576},
    {"label": "1024 × 1024 — quadratisch", "w": 1024, "h": 1024},
]

# LTX-2.5 über die Vulkan-Engine (Vielfache von 32, einstufig). Vorwahl je nach Grafikspeicher: VULKAN_RECOMMENDED.
LTX25_GGUF_SIZES = [
    {"label": "1280 × 704 — 16:9, 720p, beste Qualität", "w": 1280, "h": 704},
    {"label": "704 × 1280 — 9:16, hochkant, beste Qualität", "w": 704, "h": 1280},
    {"label": "1024 × 576 — 16:9", "w": 1024, "h": 576},
    {"label": "576 × 1024 — 9:16, hochkant", "w": 576, "h": 1024},
    {"label": "832 × 480 — am schnellsten", "w": 832, "h": 480},
    {"label": "480 × 832 — hochkant, am schnellsten", "w": 480, "h": 832},
    {"label": "640 × 640 — quadratisch", "w": 640, "h": 640},
]

# Was die Generieren-Seite und Claude (list_models) anbieten. auto_duration, dfr und temporal_upscale
# setzt registry.features_for auf False, solange die optionalen Dateien fehlen.
LTX25_FEATURES: dict[str, Any] = {
    "start_image": "optional", "end_image": True, "loop": True, "audio_input": True,
    "auto_duration": True, "dfr": True, "temporal_upscale": True, "motion_speed": True, "layout": True,
    "multishot": True, "fps": 24, "max_seconds": 20, "sizes": LTX25_SIZES,
    # Dichte Attention in INT8 (comfy-kitchen, "SM75 or newer"); registry.features_for nimmt sie auf älteren Karten
    # und auf AMD aus Auswahl und Empfehlung.
    "int8_attention": True, "min_compute": {"int8_attention": 7.5, "spark-attn": 8.0},
    # Spark (seit 1.13.0, ComfyUI ab 0.50): rechnet in Stufe 2 nur die wichtigsten 20 % der Attention. Gemessen an einer Szene mit
    # Startbild, 1080p, 5 s, RTX 5060 Ti: DFR 217 statt 249 s, Standard 192 statt 206 s, Bild gleichwertig (seit 1.16.0 mit eigenen Kernen: DFR 107, Standard 81 s). Vorgewählt seit 1.14.0
    # (Nutzer 28.12.2026, _LTX25_BEST). Der Schritt-Cache bringt hier nichts: er rechnet die ersten drei Schritte immer.
    "sparse_attention": ["spark-attn"],
    # Entwurf und Final (27.11.2026): schnell im Standardweg prüfen (5 s 1280 × 704 ~36 s), den besten Take mit
    # gleichem Seed final in 1080p DFR (5 s ~107 s auf 16 GB, 31.12.)
    "draft_final": {"draft": {"w": 1280, "h": 704, "quality": "standard"},
                    "final": {"w": 1920, "h": 1088, "quality": "dfr"}},
    "prompt_hint": (
        "Ein Absatz im Präsens, 4 bis 8 Sätze: Einstellung, Ort und Licht, die Handlung von Anfang "
        "bis Ende mit Verben, Figuren, die Kamerabewegung, zuletzt der Ton. Gesprochenes in "
        "Anführungszeichen. Mehrere Einstellungen: jeden Schnitt ausschreiben (\"A hard cut "
        "transitions to …\"), 2 bis 4 Einstellungen. Personen: Gesicht groß und frontal im Startbild, "
        "nicht abwenden lassen; sprechen nur mit Gesicht im Bild und immer gleich beschriebener Stimme, "
        "sonst klingt sie anders. Reaktionen klein und körperlich beschreiben und sagen, was still bleibt "
        "(LTX übertreibt); was zu sehen sein muss, mit Größe und Ort nennen; Anzahlen festlegen "
        "(\"exactly one …\"). Mit Endbild oder Schleife bewegt sich nur die beschriebene Handlung; für "
        "Wasser, Rauch und Wind nur ein Startbild."),
    "placeholder": (
        "Cinematic wide shot of a lighthouse on a rocky coast at dusk. Waves crash against the rocks "
        "while the beam sweeps slowly across the dark sea. The camera pushes in slowly. Sound: roaring "
        "surf, gusting wind, a distant foghorn."),
}

# Gelesen am 25.12.2026 (Fassung vom 11.11.2026, github.com/Lightricks/LTX-2/blob/main/LICENSE-2_x): Abschnitt 2.1 Umsatz samt
# verbundener Unternehmen, Anlage A Nr. 5 Kennzeichnung; Einzelheiten notizen/video.md „LTX-Lizenz“
LTX25_WARNING = ("LTX-2.x Community License: kostenlos nur unter 10 Mio. US-$ Jahresumsatz, verbundene "
                 "Unternehmen zählen mit. Veröffentlichte Clips als KI-erzeugt kennzeichnen. Repo "
                 "gated — Lizenz auf Hugging Face akzeptieren und Token hinterlegen. Für DFR hat das "
                 "Detail-IC-LoRA eine eigene Freigabe.")

LTX25_WAYS = (
    "Wege in NVAI-open:\n"
    "• Text zu Video oder mit Startbild: zwei Stufen, erst halbe Auflösung, dann hochskaliert und "
    "nachgerechnet.\n"
    "• Start- und Endbild: ein Übergang zwischen zwei Bildern. Mit „Schleife“ ist das Startbild "
    "auch das Endbild, für nahtlose Loops. Was in beiden Bildern gleich ist, bleibt dazwischen "
    "stehen (Wasser, Rauch).\n"
    "• Höchste Qualität (DFR, Diffusion Fidelity Rendering): Detail-Keyframes und ein "
    "Detail-IC-LoRA, auf Wunsch mit 48 fps.\n"
    "• Länge automatisch: Ein Zusatzkopf schätzt die Dauer aus der beschriebenen Handlung.\n"
    "• Ton vorgeben: ein vorhandener Ton, etwa Musik aus Stable Audio 3, bleibt unverändert, das Bild "
    "richtet sich danach.\n"
    "• Mehrere Einstellungen (Multishot): Schnitte im Prompt ausschreiben.\n"
    "• Zeitlupe: zusammen mit der Slow-Motion-LoRA von Lightricks.\n"
)


# Wan 2.2 A14B (Text und Bild zu Video, seit 1.2.2 mit den Lightning-LoRAs von lightx2v): 81 Bilder bei 16 fps sind
# 5 s, darauf ist das Modell trainiert. Gemessen 30.11.2026 (RTX 5060 Ti 16 GB, 4 Schritte, INT8-Attention): 1280 × 720
# Text zu Video 288 s, Bild zu Video 308 s (ohne INT8 541 s); 960 × 544 130 s, aber die schwierige Bewegung (ein Rad)
# kam dort nicht. Danach „Hochskalieren ×2“ (RelayVSR): 1280 × 720 -> 2560 × 1440 in 25 s.
WAN22_A14B_SIZES = [
    {"label": "1280 × 720 — 720p, beste Qualität (rund 5 min)", "w": 1280, "h": 720},
    {"label": "720 × 1280 — 720p hochkant", "w": 720, "h": 1280},
    {"label": "960 × 544 — schneller (rund 2 min)", "w": 960, "h": 544},
    {"label": "832 × 480 — 480p, am schnellsten", "w": 832, "h": 480},
]
WAN22_A14B_FEATURES: dict[str, Any] = {
    # 5 s bei 16 fps = 81 Bilder, die Länge, auf die Wan 2.2 trainiert ist: Generieren setzt sie beim Modellwechsel
    # (default_frames), der Regler und das Studio gehen nicht darüber (max_frames)
    "fps": 16, "max_seconds": 5, "default_frames": 81, "max_frames": 81, "sizes": WAN22_A14B_SIZES,
    # die Lightning-LoRAs (optionale Dateien): 4 Schritte mit cfg 1 statt 20 mit 3,5 (jobs setzt sie, wenn sie da sind)
    "lightning": True, "steps": 4, "cfg": 1.0,
    # INT8-Attention wie bei LTX-2.5: halbe Zeit (288 statt 541 s), gleichwertig
    "int8_attention": True, "min_compute": {"int8_attention": 7.5},
    "prompt_hint": (
        "Ganze englische Sätze: wer, was sie tun (die Bewegung Schritt für Schritt mit Verben), Ort und Licht, die "
        "Kamera. Den ganzen Körper ausdrücklich ins Bild nehmen („her whole body is visible from head to toe“). "
        "Personen zählen („exactly one dancer“): sonst kamen zwei. Kein Ton."),
    "placeholder": (
        "A side view of a gymnast in a red leotard performing a cartwheel on a long blue mat in a sports hall. Her "
        "hands touch the mat one after the other, her legs swing over in a wide arc, and she lands on her feet with "
        "her arms raised. Her whole body stays in the frame from head to toe. The camera is locked off."),
}

# Modelle, die hier mangels Karte nicht laufen (24 GB und mehr): Hinweis des Nutzers (30.11.2026: „für 24GB Modelle bitte
# vermerken, please test, if have any issues please send a report, i will be glad to fix it.“), steht unter dem Modell
UNTESTED_24GB = ("Nicht getestet (hier gibt es keine Karte mit 24 GB). Bitte testen; bei Problemen über „Problem "
                 "melden“ einen Bericht schicken, ich behebe es gern.")
# Wan 2.2 A14B in fp16 (seit 1.2.3): derselbe Ablauf wie fp8, jeder Experte 28,6 GB
WAN22_A14B_FP16_FEATURES: dict[str, Any] = {**WAN22_A14B_FEATURES, "tested": UNTESTED_24GB}
# Wan 2.2 Rapid AIO Mega von Phr00t (seit 1.2.3): eine Datei, VACE für alle Wege; 4 Schritte, cfg 1. Formate mit den
# eigenen Zeiten (30.11.2026, 81 Bilder, INT8): 720p aus Text 442 s, mit Bildern 479 s; 832 × 480 168 s
WAN22_AIO_MEGA_SIZES = [
    {"label": "1280 × 720 — 720p, beste Qualität (rund 7½ min)", "w": 1280, "h": 720},
    {"label": "720 × 1280 — 720p hochkant", "w": 720, "h": 1280},
    {"label": "832 × 480 — 480p, am schnellsten (rund 3 min)", "w": 832, "h": 480},
]
WAN22_AIO_MEGA_FEATURES: dict[str, Any] = {
    "start_image": "optional", "end_image": True,
    "fps": 16, "max_seconds": 5, "default_frames": 81, "max_frames": 81, "sizes": WAN22_AIO_MEGA_SIZES,
    "steps": 4, "cfg": 1.0,
    "int8_attention": True, "min_compute": {"int8_attention": 7.5},
    "prompt_hint": WAN22_A14B_FEATURES["prompt_hint"],
    "placeholder": WAN22_A14B_FEATURES["placeholder"],
}

VIDEO_MODELS: list[dict[str, Any]] = [
    # LTX-2.5 steht vorn: Ohne eigene Wahl nimmt NVAI-open das erste installierte Videomodell
    # (registry.get_active_model), und LTX-2.5 ist das empfohlene (Nutzerwunsch 24.10.2026).
    {
        "id": "ltx25-distilled-nvfp4",
        "name": "LTX-2.5 (NVFP4, destilliert, mit Ton)",
        "kind": "video",
        "family": "ltx25",
        "workflow": "ltx25",
        "files": [
            # Repo ist gated: Lizenz auf Hugging Face akzeptieren und Token hinterlegen.
            {"repo": "Lightricks/LTX-2.5",
             "file": "diffusion_models/ltx-2.5-22b-distilled-transformer-nvfp4.safetensors",
             "target": "diffusion_models"},
            *LTX25_SHARED_FILES,
        ],
        "size_gb": 37.51,
        "model_gb": 18.72,
        "vram_gb": 16,
        "license": "LTX-2.x Community License",
        "commercial_ok": True,
        "warning": LTX25_WARNING,
        "best_for": "Das empfohlene Videomodell: Video mit Ton aus Text, Startbild oder Start- und Endbild",
        "description": (
            "Lightricks, August 2026. 22 Mrd. Parameter, erzeugt Bild und Ton in einem Durchgang: "
            "Geräusche, Musik und Sprache passend zur Szene; Gesprochenes gehört in "
            "Anführungszeichen in den Prompt. Text-Encoder ist Gemma 4 12B (INT8). Modell und Encoder "
            "passen nicht gleichzeitig in 16 GB, ComfyUI lagert aus.\n\n"
            + LTX25_WAYS + "\n"
            "Gemessen auf einer RTX 5060 Ti (16 GB, 24 fps, 1280 × 704, mit Ton und der vorgewählten "
            "INT8-Attention): 5 s aus Text in 76 s (erster Lauf nach „VRAM leeren“ 87 s), mit Startbild 86 s, "
            "Start- und Endbild 104 s, Schleife über 4 s 78 s, 8 s mit zwei Einstellungen 113 s; "
            "1920 × 1088 in 160 bis 170 s; 20 s zu vorgegebenem Ton bei 1024 × 576 in 270 s. "
            "Der Grafikspeicher ist dabei fast voll. Leise beschriebene Geräusche („crackles softly“) "
            "kommen sehr leise heraus, laute Quellen ausdrücklich nennen.\n\n"
            "Ausgabe als MP4 mit Ton. Graphen nach ComfyUIs Vorlagen video_ltx2_5_t2v, _i2v, _flf2v "
            "und _dfr_i2v."
        ),
        "pros": ["Video mit passendem Ton", "Text, Startbild, Start- und Endbild, Schleife",
                 "DFR für mehr Detail, auf Wunsch mit 48 fps",
                 "Länge automatisch, Ton vorgeben, Multishot, Zeitlupe",
                 "NVFP4: rechnet auf RTX 50 in Hardware", "Lizenz erlaubt die EU"],
        "cons": ["37,5 GB Download", "Kostenlos nur unter 10 Mio. US-$ Umsatz",
                 "DFR braucht eine eigene Freigabe auf Hugging Face (Detail-IC-LoRA)",
                 "Breite und Höhe werden auf Vielfache von 64 gerundet", "Zensur nicht dokumentiert"],
        "features": LTX25_FEATURES,
    },
    {
        "id": "ltx25-distilled-int8",
        "name": "LTX-2.5 (INT8, destilliert, mit Ton)",
        "kind": "video",
        "family": "ltx25",
        "workflow": "ltx25",
        "files": [
            {"repo": "Lightricks/LTX-2.5",
             "file": "diffusion_models/ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors",
             "target": "diffusion_models"},
            *LTX25_SHARED_FILES,
        ],
        "size_gb": 40.29,
        "model_gb": 21.5,
        "vram_gb": 16,
        "license": "LTX-2.x Community License",
        "commercial_ok": True,
        "warning": LTX25_WARNING,
        "best_for": "Dasselbe LTX-2.5 für RTX 20, RTX 30/40 mit 24 GB und AMD Radeon",
        "description": (
            "Dasselbe Modell in der INT8-Fassung, die ComfyUIs eigene LTX-2.5-Vorlagen verwenden "
            "(INT8 mit ConvRot). Gedacht für RTX 20, für RTX 30 und 40 mit 24 GB und für Radeons. Auf RTX 30 und 40 bis "
            "16 GB passt die W4A8-Fassung (12,5 GB) besser hinein und rechnet mit denselben INT8-Kernen; auf einer RTX "
            "50 ist die NVFP4-Fassung die richtige.\n\n"
            + LTX25_WAYS + "\n"
            "Berichtet von einer Radeon RX 9060 XT 16 GB: 5 s mit Ton in 1280 × 704 in 409 s."
        ),
        "pros": ["Alle Wege wie die NVFP4-Fassung", "INT8 läuft ab RTX 20 in Hardware",
                 "Lizenz erlaubt die EU"],
        "cons": ["40,3 GB Download",
                 "Kostenlos nur unter 10 Mio. US-$ Umsatz",
                 "DFR braucht eine eigene Freigabe auf Hugging Face (Detail-IC-LoRA)"],
        "features": LTX25_FEATURES,
    },
    {
        # LTX-2.5 W4A8 (Kandidat 5.12.2026 abends, Nutzer: „LTX-2.5 W4A8 testen. und dann eventuell einbauen.“):
        # Transformer und Gemma-Encoder in ComfyUIs eigenem Format asym_w4a8_int8 (neuregex, LTX-2.x Community License),
        # laden mit den normalen Ladern; ab RTX 30 mit INT8-Kernen. 12,5 statt 21,5 GB (INT8) bzw. 10,6 statt 15,4 GB.
        "id": "ltx25-distilled-w4a8",
        "name": "LTX-2.5 (W4A8, destilliert, mit Ton)",
        "kind": "video",
        "family": "ltx25",
        "workflow": "ltx25",
        "files": [
            {"repo": LTX25_W4A8_REPO, "revision": LTX25_W4A8_REV,
             "file": "diffusion_models/ltx-2.5-22b-distilled-transformer-w4a8.safetensors",
             "target": "diffusion_models"},
            {"repo": LTX25_W4A8_REPO, "revision": LTX25_W4A8_REV,
             "file": "text_encoders/gemma4-12b-with-proj-ltx-2.5-w4a8.safetensors", "target": "text_encoders"},
            *[f for f in LTX25_SHARED_FILES if f["target"] != "text_encoders"],
        ],
        "size_gb": 26.5,
        "model_gb": 12.52,
        "vram_gb": 12,
        "license": "LTX-2.x Community License",
        "commercial_ok": True,
        "warning": LTX25_WARNING,
        "best_for": "Dasselbe LTX-2.5, kleiner: 4-Bit-Gewichte mit INT8-Rechnung (W4A8)",
        "description": (
            "Dasselbe Modell, Transformer und Text-Encoder in ComfyUIs Format W4A8 (4-Bit-Gewichte, gerechnet in "
            "INT8): 12,5 statt 21,5 GB und 10,6 statt 15,4 GB. Quantisiert von neuregex aus den offiziellen "
            "Dateien, unter der LTX-2.x Community License.\n\n"
            + LTX25_WAYS
        ),
        "pros": ["Alle Wege wie die übrigen Fassungen", "Rund 14 GB kleiner als INT8", "Lizenz erlaubt die EU"],
        "cons": ["Quantisiert von Dritten", "Kostenlos nur unter 10 Mio. US-$ Umsatz",
                 "DFR braucht eine eigene Freigabe auf Hugging Face (Detail-IC-LoRA)"],
        "features": LTX25_FEATURES,
    },
    {
        "id": "wan21-t2v-1.3b",
        "name": "Wan 2.1 T2V 1.3B",
        "kind": "video",
        "family": "wan",
        "workflow": "wan_t2v",
        "files": [
            {"repo": "Comfy-Org/Wan_2.1_ComfyUI_repackaged",
             "file": "split_files/diffusion_models/wan2.1_t2v_1.3B_fp16.safetensors",
             "target": "diffusion_models"},
            {"repo": "Comfy-Org/Wan_2.1_ComfyUI_repackaged",
             "file": "split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
             "target": "text_encoders"},
            {"repo": "Comfy-Org/Wan_2.1_ComfyUI_repackaged",
             "file": "split_files/vae/wan_2.1_vae.safetensors", "target": "vae"},
        ],
        "size_gb": 9.15,
        "vram_gb": 8,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Kleines Videomodell für wenig Grafikspeicher (ohne Ton, nur aus Text)",
        "description": (
            "Das kleine Wan-Modell für wenig Grafikspeicher: nur "
            "1,3B Parameter, ~8 GB VRAM, und trotzdem zeitlich stabile Clips. Typisch sind "
            "480p und 3–5 Sekunden bei 16 fps. Für Spiele brauchbar bei animierten Texturen, "
            "Effekt-Loops, Hintergrundvideos oder Trailer-Schnipseln."
        ),
        "pros": [
            "Läuft mit Reserve auf 16 GB — kein Offload nötig",
            "Apache-2.0, uneingeschränkt kommerziell",
            "Gute zeitliche Konsistenz für seine Größe",
            "Schnellster Weg zu einem ersten Video",
        ],
        "cons": [
            "480p und wenige Sekunden — kein fertiges Trailermaterial",
            "Details flimmern, Text im Bild zerfällt",
            "Dreiteiliger Download (Modell + Encoder + VAE)",
        ],
    },
    {
        # Wan 2.1 VACE 1.3B (seit 0.5.35): Referenz zu Video mit demselben Text-Encoder und VAE wie das T2V-1.3B; klein
        # genug für 8-GB-Karten und über stable-diffusion.cpp auch auf älteren Radeons und Intel-Karten
        "id": "wan21-vace-1.3b",
        "name": "Wan 2.1 VACE 1.3B (Referenz zu Video)",
        "kind": "video",
        "family": "wan_vace",
        "workflow": "wan_vace",
        "files": [
            {"repo": "Comfy-Org/Wan_2.1_ComfyUI_repackaged",
             "file": "split_files/diffusion_models/wan2.1_vace_1.3B_fp16.safetensors",
             "target": "diffusion_models"},
            {"repo": "Comfy-Org/Wan_2.1_ComfyUI_repackaged",
             "file": "split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
             "target": "text_encoders"},
            {"repo": "Comfy-Org/Wan_2.1_ComfyUI_repackaged",
             "file": "split_files/vae/wan_2.1_vae.safetensors", "target": "vae"},
        ],
        "size_gb": 10.62,
        "vram_gb": 8,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Eine Figur aus einem Referenzbild ins Video bringen, klein genug für 8 GB",
        "description": (
            "Die VACE-Fassung des kleinen Wan 2.1 nimmt ein Referenzbild und bringt dessen Figur in eine Szene, die der "
            "Prompt beschreibt: 832 × 480, 16 fps, wenige Sekunden. Text-Encoder und VAE teilt sie mit Wan 2.1 T2V "
            "1.3B, geladen werden nur weitere 4,3 GB. Über stable-diffusion.cpp läuft sie auch auf älteren Radeons und "
            "Intel-Karten mit 8 GB."),
        "pros": ["Figur aus einem Referenzbild, ohne Startbild", "Apache-2.0, uneingeschränkt kommerziell",
                 "Läuft auf 8-GB-Karten, auch über Vulkan"],
        "cons": ["480p und wenige Sekunden", "Details flimmern wie beim T2V-1.3B",
                 "Ein Referenzbild; die Szene entsteht aus dem Text"],
        "features": {"references": 1, "default_frames": 33, "frame_rule": "4n+1",
                     "prompt_hint": "Das Referenzbild legt die Figur fest, am besten freigestellt auf schlichtem Grund. Im Prompt Stil, Szene, Handlung und Kamera beschreiben und die Figur mit ihren Merkmalen nennen; Bewegung ausdrücklich beschreiben."},
    },
    {
        "id": "wan22-ti2v-5b",
        "name": "Wan 2.2 TI2V 5B",
        "kind": "video",
        "family": "wan22",
        "workflow": "wan22_ti2v",
        "files": [
            {"repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
             "file": "split_files/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors",
             "target": "diffusion_models"},
            {"repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
             "file": "split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
             "target": "text_encoders"},
            {"repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
             "file": "split_files/vae/wan2.2_vae.safetensors", "target": "vae"},
        ],
        "size_gb": 16.89,
        "vram_gb": 13,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Text und Startbild in einem Modell, Apache-2.0, passt in 16 GB (ohne Ton)",
        "description": (
            "Wan 2.2 in der 5B-Variante wurde ausdrücklich für Consumer-Karten gebaut und "
            "kann Text-zu-Video und Bild-zu-Video im selben Modell. 720p wird erreichbar. "
            "Wenn du ein generiertes Konzeptbild in Bewegung sehen willst, ist das hier der "
            "richtige Griff."
        ),
        "pros": [
            "Text-zu-Video und Bild-zu-Video in einem Modell",
            "Deutlich bessere Bewegung und Detailtreue als 1.3B",
            "720p realistisch erreichbar",
            "Apache-2.0",
        ],
        "cons": [
            "~13 GB VRAM: parallel läuft nichts mehr",
            "16,9 GB Download",
            "Merklich langsamer — mehrere Minuten pro Clip",
        ],
    },
    {
        "id": "wan22-i2v-a14b",
        "name": "Wan 2.2 I2V A14B (fp8, Lightning)",
        "kind": "video",
        "family": "wan22",
        "workflow": "wan22_i2v",
        "files": [
            {"repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
             "file": "split_files/diffusion_models/wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors",
             "target": "diffusion_models"},
            {"repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
             "file": "split_files/diffusion_models/wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors",
             "target": "diffusion_models"},
            {"repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
             "file": "split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
             "target": "text_encoders"},
            # A14B rechnet mit dem Wan-2.1-VAE (16 Kanaele). Der neue wan2.2_vae gehoert
            # ausschliesslich zum 5B-TI2V-Modell -- vertauscht ergibt das Farbmatsch.
            {"repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
             "file": "split_files/vae/wan_2.1_vae.safetensors", "target": "vae"},
            # Lightning (lightx2v, Apache-2.0): je Experte eine LoRA, 4 Schritte statt 20
            {"repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
             "file": "split_files/loras/wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors",
             "target": "loras", "optional": "lightning"},
            {"repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
             "file": "split_files/loras/wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors",
             "target": "loras", "optional": "lightning"},
        ],
        "size_gb": 35.59,
        "vram_gb": 14,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Körper in Bewegung aus einem Standbild: Tanz, Sport und Akrobatik bleiben anatomisch stimmig",
        "description": (
            "Zwei Experten zu je 14B teilen sich den Lauf: der High-Noise-Experte legt "
            "Bewegung und Bildaufbau an, der Low-Noise-Experte zeichnet die Details aus. ComfyUI lädt sie "
            "nacheinander, deshalb passt das Modell auf 16 GB. Anders als Wan 2.1 I2V braucht es kein CLIP-Vision: das Startbild geht direkt ins Conditioning.\n\n"
            "Mit den Lightning-LoRAs von lightx2v rechnet es 4 statt 20 Schritte; mit INT8-Attention (vorgewählt) "
            "dauern 5 s in 1280 × 720 aus einem Startbild auf einer RTX 5060 Ti rund 308 s. Gemessen an schneller "
            "Körperbewegung: Beim Turnen (ein Rad im Prompt) blieb der Körper in jedem Bild anatomisch richtig, wo "
            "LTX-2.5 ihn verschmierte. Ohne Ton, 16 fps."
        ),
        "pros": [
            "Körper in schneller Bewegung anatomisch richtig (gemessen: Rad, Tanz)",
            "Lightning und INT8-Attention: 5 s in 720p in rund 5 Minuten",
            "Apache-2.0 — uneingeschränkt kommerziell nutzbar",
        ],
        "cons": [
            "35,6 GB Download (mit Lightning-LoRAs)",
            "Ohne Ton, 16 fps",
            "Mit Lightning kräftiger und gesättigter als LTX-2.5",
            "Braucht zwingend ein Startbild",
        ],
        "features": WAN22_A14B_FEATURES,
    },
    {
        "id": "wan22-t2v-a14b",
        "name": "Wan 2.2 T2V A14B (fp8, Lightning)",
        "kind": "video",
        "family": "wan22",
        "workflow": "wan22_t2v",
        "files": [
            {"repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
             "file": "split_files/diffusion_models/wan2.2_t2v_high_noise_14B_fp8_scaled.safetensors",
             "target": "diffusion_models"},
            {"repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
             "file": "split_files/diffusion_models/wan2.2_t2v_low_noise_14B_fp8_scaled.safetensors",
             "target": "diffusion_models"},
            {"repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
             "file": "split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
             "target": "text_encoders"},
            # A14B rechnet mit dem Wan-2.1-VAE (16 Kanaele). Der neue wan2.2_vae gehoert
            # ausschliesslich zum 5B-TI2V-Modell -- vertauscht ergibt das Farbmatsch.
            {"repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
             "file": "split_files/vae/wan_2.1_vae.safetensors", "target": "vae"},
            # Lightning (lightx2v, Apache-2.0): je Experte eine LoRA, 4 Schritte statt 20
            {"repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
             "file": "split_files/loras/wan2.2_t2v_lightx2v_4steps_lora_v1.1_high_noise.safetensors",
             "target": "loras", "optional": "lightning"},
            {"repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
             "file": "split_files/loras/wan2.2_t2v_lightx2v_4steps_lora_v1.1_low_noise.safetensors",
             "target": "loras", "optional": "lightning"},
        ],
        "size_gb": 38.03,
        "vram_gb": 14,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Körper in Bewegung aus Text: Tanz, Sport und Akrobatik bleiben anatomisch stimmig",
        "description": (
            "Zwei Experten zu je 14B teilen sich den Lauf: der High-Noise-Experte legt "
            "Bewegung und Bildaufbau an, der Low-Noise-Experte zeichnet die Details aus. ComfyUI lädt sie "
            "nacheinander, deshalb passt das Modell auf 16 GB.\n\n"
            "Mit den Lightning-LoRAs von lightx2v rechnet es 4 statt 20 Schritte; mit INT8-Attention (vorgewählt) "
            "dauern 5 s in 1280 × 720 aus Text auf einer RTX 5060 Ti rund 288 s. Gemessen an schneller "
            "Körperbewegung: Beim Turnen (ein Rad im Prompt) blieb der Körper in jedem Bild anatomisch richtig, wo "
            "LTX-2.5 ihn verschmierte. Ohne Ton, 16 fps."
        ),
        "pros": [
            "Körper in schneller Bewegung anatomisch richtig (gemessen: Rad, Tanz)",
            "Lightning und INT8-Attention: 5 s in 720p in rund 5 Minuten",
            "Apache-2.0 — uneingeschränkt kommerziell nutzbar",
        ],
        "cons": [
            "38,0 GB Download (mit Lightning-LoRAs)",
            "Ohne Ton, 16 fps",
            "Mit Lightning kräftiger und gesättigter als LTX-2.5",
            "Hielt sich nicht immer an die Zahl der Personen (aus einer Tänzerin wurden zwei)",
        ],
        "features": WAN22_A14B_FEATURES,
    },
    {
        "id": "wan22-rapid-mega-v12",
        "name": "Wan 2.2 Rapid AIO Mega v12 (fp8)",
        "kind": "video",
        "family": "wan22",
        "workflow": "wan22_aio_mega",
        "files": [
            # Eine Datei mit Modell, Text-Encoder und VAE (CheckpointLoaderSimple)
            {"repo": "Phr00t/WAN2.2-14B-Rapid-AllInOne", "file": "Mega-v12/wan2.2-rapid-mega-aio-v12.safetensors",
             "target": "checkpoints"},
        ],
        "size_gb": 23.28,
        "vram_gb": 14,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Wan 2.2 in einer Datei und 4 Schritten: aus Text, mit Startbild oder mit Start- und Endbild",
        "description": (
            "Mischung von Phr00t: Wan 2.2 Fun VACE als Basis, die Beschleuniger rCM und lightx2v, Text-Encoder und VAE "
            "in einer fp8-Datei. Über VACE kann ein Modell Text zu Video, Bild zu Video sowie Start- und Endbild; "
            "4 Schritte mit cfg 1. Laut Modellkarte nicht mehr gepflegt.\n\n"
            "Gemessen auf einer RTX 5060 Ti (16 GB) mit INT8-Attention: 5 s in 1280 × 720 aus Text in rund 440 s, "
            "mit Startbild 479 s, mit Start- und Endbild 479 s. Beim Turnen kam ein ganzes Rad, anatomisch "
            "richtig. Vorgabe ist euler_ancestral: Das dpmpp_sde, das die Modellkarte für v12 nennt, brauchte bei "
            "gleichwertigem Bild 849 s. Die Datei ist reines fp8 und mit VACE 16,5 GB groß, deshalb langsamer als "
            "Wan 2.2 A14B. Ohne Ton, 16 fps."
        ),
        "pros": [
            "Eine Datei für Text, Startbild sowie Start- und Endbild",
            "4 Schritte mit cfg 1, INT8-Attention vorgewählt",
        ],
        "cons": [
            "23,3 GB Download",
            "Ohne Ton, 16 fps",
            "Nicht mehr gepflegt; die Lizenz steht nur als Apache-2.0 am Repo, die eingemischten Teile nennen keine eigene",
            "Gesichtszüge aus dem Startbild hält VACE laut Modellkarte schlechter als ein reines Bild-zu-Video-Modell",
        ],
        "features": WAN22_AIO_MEGA_FEATURES,
    },
    {
        "id": "wan22-rapid-mega-v12-nsfw",
        "name": "Wan 2.2 Rapid AIO Mega v12.2 NSFW (fp8)",
        "kind": "video",
        "family": "wan22",
        "workflow": "wan22_aio_mega",
        "files": [
            {"repo": "Phr00t/WAN2.2-14B-Rapid-AllInOne",
             "file": "Mega-v12/wan2.2-rapid-mega-aio-nsfw-v12.2.safetensors", "target": "checkpoints"},
        ],
        "size_gb": 23.28,
        "vram_gb": 14,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Wie Mega v12, mit eingemischten NSFW-LoRAs: unzensiert",
        "description": (
            "Dieselbe Mischung wie Mega v12, dazu laut Modellkarte mehrere NSFW-LoRAs für Wan 2.1 und 2.2 in geringer "
            "Stärke, gedacht für explizite Inhalte. Text zu Video, Bild zu Video sowie Start- und Endbild über VACE, "
            "4 Schritte mit cfg 1. Laut Modellkarte nicht mehr gepflegt.\n\n"
            "Getestet nur mit nicht expliziten Szenen: 5 s in 832 × 480 in 168 s; gleich groß wie Mega v12, in "
            "720p also ähnlich schnell (rund 440 s). Ohne Ton, 16 fps."
        ),
        "pros": [
            "Unzensiert (Modellkarte)",
            "Eine Datei für Text, Startbild sowie Start- und Endbild",
            "4 Schritte mit cfg 1, INT8-Attention vorgewählt",
        ],
        "cons": [
            "23,3 GB Download",
            "Ohne Ton, 16 fps",
            "Nicht mehr gepflegt; die Lizenz steht nur als Apache-2.0 am Repo, die eingemischten LoRAs nennen keine eigene",
        ],
        "features": WAN22_AIO_MEGA_FEATURES,
    },
    {
        "id": "wan22-t2v-a14b-fp16",
        "name": "Wan 2.2 T2V A14B (fp16, 24 GB)",
        "kind": "video",
        "family": "wan22",
        "workflow": "wan22_t2v",
        "files": [
            {"repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
             "file": "split_files/diffusion_models/wan2.2_t2v_high_noise_14B_fp16.safetensors",
             "target": "diffusion_models"},
            {"repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
             "file": "split_files/diffusion_models/wan2.2_t2v_low_noise_14B_fp16.safetensors",
             "target": "diffusion_models"},
            {"repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
             "file": "split_files/text_encoders/umt5_xxl_fp16.safetensors", "target": "text_encoders"},
            {"repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
             "file": "split_files/vae/wan_2.1_vae.safetensors", "target": "vae"},
            {"repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
             "file": "split_files/loras/wan2.2_t2v_lightx2v_4steps_lora_v1.1_high_noise.safetensors",
             "target": "loras", "optional": "lightning"},
            {"repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
             "file": "split_files/loras/wan2.2_t2v_lightx2v_4steps_lora_v1.1_low_noise.safetensors",
             "target": "loras", "optional": "lightning"},
        ],
        "size_gb": 71.23,
        "vram_gb": 24,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Wan 2.2 aus Text in voller Genauigkeit, für Karten ab 24 GB",
        "description": (
            "Dasselbe Modell wie Wan 2.2 T2V A14B (fp8), mit den Experten in fp16 (je 28,6 GB) und dem Text-Encoder in "
            "fp16: etwas feiner als fp8. Auf 24 GB lagert ComfyUI teilweise aus, ohne Auslagern ab 32 GB; dazu viel "
            "Arbeitsspeicher. Lightning und INT8-Attention wie bei fp8. Ohne Ton, 16 fps.\n\n"
            "Nicht getestet (hier gibt es keine Karte mit 24 GB). Bitte testen; bei Problemen über „Problem melden“ "
            "einen Bericht schicken, ich behebe es gern."
        ),
        "pros": [
            "Volle Genauigkeit statt fp8",
            "Lightning und INT8-Attention wie bei fp8",
            "Apache-2.0 — uneingeschränkt kommerziell nutzbar",
        ],
        "cons": [
            "71,2 GB Download",
            "Ab 24 GB Grafikspeicher, ohne Auslagern erst ab 32 GB",
            "Nicht getestet",
        ],
        "features": WAN22_A14B_FP16_FEATURES,
    },
    {
        "id": "wan22-i2v-a14b-fp16",
        "name": "Wan 2.2 I2V A14B (fp16, 24 GB)",
        "kind": "video",
        "family": "wan22",
        "workflow": "wan22_i2v",
        "files": [
            {"repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
             "file": "split_files/diffusion_models/wan2.2_i2v_high_noise_14B_fp16.safetensors",
             "target": "diffusion_models"},
            {"repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
             "file": "split_files/diffusion_models/wan2.2_i2v_low_noise_14B_fp16.safetensors",
             "target": "diffusion_models"},
            {"repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
             "file": "split_files/text_encoders/umt5_xxl_fp16.safetensors", "target": "text_encoders"},
            {"repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
             "file": "split_files/vae/wan_2.1_vae.safetensors", "target": "vae"},
            {"repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
             "file": "split_files/loras/wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors",
             "target": "loras", "optional": "lightning"},
            {"repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
             "file": "split_files/loras/wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors",
             "target": "loras", "optional": "lightning"},
        ],
        "size_gb": 68.78,
        "vram_gb": 24,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Wan 2.2 mit Startbild in voller Genauigkeit, für Karten ab 24 GB",
        "description": (
            "Dasselbe Modell wie Wan 2.2 I2V A14B (fp8), mit den Experten in fp16 (je 28,6 GB) und dem Text-Encoder in "
            "fp16: etwas feiner als fp8. Auf 24 GB lagert ComfyUI teilweise aus, ohne Auslagern ab 32 GB; dazu viel "
            "Arbeitsspeicher. Lightning und INT8-Attention wie bei fp8. Ohne Ton, 16 fps.\n\n"
            "Nicht getestet (hier gibt es keine Karte mit 24 GB). Bitte testen; bei Problemen über „Problem melden“ "
            "einen Bericht schicken, ich behebe es gern."
        ),
        "pros": [
            "Volle Genauigkeit statt fp8",
            "Lightning und INT8-Attention wie bei fp8",
            "Apache-2.0 — uneingeschränkt kommerziell nutzbar",
        ],
        "cons": [
            "68,8 GB Download",
            "Ab 24 GB Grafikspeicher, ohne Auslagern erst ab 32 GB",
            "Braucht zwingend ein Startbild",
            "Nicht getestet",
        ],
        "features": WAN22_A14B_FP16_FEATURES,
    },
    {
        "id": "ltx23-nvfp4",
        "name": "LTX-2.3 (NVFP4, mit Ton)",
        "kind": "video",
        "family": "ltx23",
        "workflow": "ltx23",
        "features": {"recommended": {"size": [1280, 704]}},
        "files": [
            {"repo": "Lightricks/LTX-2.3-nvfp4", "file": "ltx-2.3-22b-dev-nvfp4.safetensors",
             "target": "checkpoints"},
            {"repo": "Comfy-Org/ltx-2",
             "file": "split_files/text_encoders/gemma_3_12B_it_fp4_mixed.safetensors",
             "target": "text_encoders"},
            {"repo": "Comfy-Org/ltx-2.3",
             "file": "split_files/loras/ltx_2.3_22b_distilled_1.1_lora_dynamic_fro09_avg_rank_111_bf16.safetensors",
             "target": "loras"},
            {"repo": "Lightricks/LTX-2.3", "file": "ltx-2.3-spatial-upscaler-x2-1.1.safetensors",
             "target": "latent_upscale_models"},
        ],
        "size_gb": 34.89,
        "vram_gb": 16,
        "license": "LTX-2 Community License",
        "commercial_ok": True,
        "warning": ("LTX-2 Community License: kostenlos nur unter 10 Mio. US-$ Jahresumsatz."),
        "best_for": "Video mit Ton; Basis der meisten Community-LoRAs und -Feintunings für LTX",
        "description": (
            "Lightricks, Vorgänger von LTX-2.5 mit derselben Architektur (22 Mrd. Parameter, Bild "
            "und Ton in einem Durchgang). Für 2.3 gibt es weit mehr Community-Erweiterungen als für "
            "2.5: LoRAs für Stile, Figuren und Bewegung, und Feintunings ohne Inhaltsfilter. Dafür "
            "ist es der richtige Unterbau.\n\n"
            "NVAI-open rechnet wie ComfyUIs Vorlage video_ltx2_3_t2v.json: dev-Checkpoint in NVFP4 "
            "plus destillierte LoRA (Stärke 0,5), zwei Stufen mit festen Sigmas, Text-Encoder "
            "Gemma 3 12B (fp4). Mit Startbild Bild zu Video. Gemessen auf einer RTX 5060 Ti, 97 "
            "Frames (4 s) bei 24 fps: 1280 × 704 mit Ton in 101 s, Bild zu Video 448 × 832 in 65 s. "
            "Im Test Schmied mit Hammerklang; mit Startbild blieb die Figur erhalten."
        ),
        "pros": ["Video mit passendem Ton", "Text und Bild zu Video in einem Modell",
                 "Größte Auswahl an Community-LoRAs für LTX", "Kein Gated-Repo"],
        "cons": ["35 GB Download", "Kostenlos nur unter 10 Mio. US-$ Umsatz",
                 "Neuere Fassung LTX-2.5 ist bei gleicher Größe besser",
                 "Breite und Höhe werden auf Vielfache von 64 gerundet"],
    },
    {
        "id": "kandinsky5-lite-t2v",
        "name": "Kandinsky 5.0 Video Lite T2V (2B)",
        "kind": "video",
        "family": "kandinsky5",
        "workflow": "kandinsky5_t2v",
        "files": [
            {"repo": "kandinskylab/Kandinsky-5.0-T2V-Lite-sft-5s",
             "file": "model/kandinsky5lite_t2v_sft_5s.safetensors", "target": "diffusion_models"},
            *KANDINSKY5_SHARED,
        ],
        "size_gb": 14.69,
        "vram_gb": 12,
        "license": "MIT (VAE: Tencent Hunyuan Community License)",
        "commercial_ok": True,
        "warning": KANDINSKY5_VAE_WARNING,
        "best_for": "Kleines, MIT-lizenziertes Videomodell, 5 s in 768 × 512",
        "description": (
            "Kandinsky Lab (Sber), 2 Mrd. Parameter, MIT-Lizenz. Text-Encoder Qwen2.5-VL 7B und "
            "CLIP-L, der VAE stammt von HunyuanVideo. Auf 5 s trainiert: 121 Frames bei 24 fps in "
            "768 × 512 (Hersteller), längere Clips nicht.\n\n"
            "Werte aus ComfyUIs Vorlage video_kandinsky5_t2v.json: 50 Schritte, cfg 5, "
            "euler_ancestral, beta, shift 5. Der Text-Encoder ist derselbe wie bei Qwen-Image und "
            "wird nur einmal geladen. Gemessen auf einer RTX 5060 Ti: 5 s Video in 768 × 512 in "
            "26 Minuten (1578 s) — für Entwürfe die destillierte Fassung nehmen."
        ),
        "pros": ["MIT-Lizenz für das Modell", "Nur 2 Mrd. Parameter",
                 "Text-Encoder mit Qwen-Image geteilt", "Negativprompt wirkt (cfg 5)"],
        "cons": ["VAE unter Tencent-Lizenz", "50 Schritte", "Höchstens 5 s",
                 "Zensur nicht dokumentiert"],
    },
    {
        "id": "kandinsky5-lite-t2v-distilled",
        "name": "Kandinsky 5.0 Video Lite T2V, destilliert (16 Schritte)",
        "kind": "video",
        "family": "kandinsky5",
        "workflow": "kandinsky5_t2v_distilled",
        "files": [
            {"repo": "kandinskylab/Kandinsky-5.0-T2V-Lite-distilled16steps-5s",
             "file": "model/kandinsky5lite_t2v_distilled16steps_5s.safetensors",
             "target": "diffusion_models"},
            *KANDINSKY5_SHARED,
        ],
        "size_gb": 14.69,
        "vram_gb": 12,
        "license": "MIT (VAE: Tencent Hunyuan Community License)",
        "commercial_ok": True,
        "warning": KANDINSKY5_VAE_WARNING,
        "best_for": "Schnelle Videoentwürfe mit Kandinsky",
        "description": (
            "Dieselbe Kandinsky 5.0 Lite, auf 16 Schritte und ohne CFG destilliert. Laut "
            "Modellkarte auf einer H100 35 s statt 77 s für 5 s Video. NVAI-open rechnet mit 16 "
            "Schritten und cfg 1; der Negativprompt wirkt dabei nicht. Gemessen auf einer RTX 5060 "
            "Ti: 5 s Video (121 Frames, 768 × 512) in rund 300 s. Im Test ein Schmied mit "
            "schlüssiger Hammerbewegung und Glut."
        ),
        "pros": ["Rund dreimal weniger Schritte", "MIT-Lizenz für das Modell"],
        "cons": ["VAE unter Tencent-Lizenz", "Negativprompt wirkungslos (cfg 1)", "Höchstens 5 s"],
    },
    {
        "id": "kandinsky5-lite-i2v",
        "name": "Kandinsky 5.0 Video Lite I2V (2B)",
        "kind": "video",
        "family": "kandinsky5",
        "workflow": "kandinsky5_i2v",
        "files": [
            {"repo": "kandinskylab/Kandinsky-5.0-I2V-Lite-5s",
             "file": "model/kandinsky5lite_i2v_5s.safetensors", "target": "diffusion_models"},
            *KANDINSKY5_SHARED,
        ],
        "size_gb": 14.69,
        "vram_gb": 12,
        "license": "MIT (VAE: Tencent Hunyuan Community License)",
        "commercial_ok": True,
        "warning": KANDINSKY5_VAE_WARNING,
        "best_for": "Ein Standbild beleben, mit kleinem Modell",
        "description": (
            "Bild-zu-Video-Fassung von Kandinsky 5.0 Lite. Das Startbild wird auf das gewählte "
            "Format zugeschnitten und nach dem Rechnen wieder als erster Frame eingesetzt, wie in "
            "ComfyUIs Vorlage video_kandinsky5_i2v.json. Startbild ist Pflicht. Gemessen auf einer "
            "RTX 5060 Ti: 5 s in 768 × 512 in 27 Minuten (1617 s). Im Querformat hielt es die Szene "
            "und setzte die Anweisung um; im Hochformat 512 × 768 sprang das Video nach dem ersten "
            "Frame in eine Nahaufnahme — nur 768 × 512 verwenden."
        ),
        "pros": ["MIT-Lizenz für das Modell", "Startbild bleibt als erster Frame exakt erhalten"],
        "cons": ["VAE unter Tencent-Lizenz", "Braucht ein Startbild", "Nur im Querformat 768 × 512 verlässlich",
                 "27 Minuten für 5 s"],
    },
    {
        "id": "mochi-1-preview-fp8",
        "name": "Mochi 1 preview (fp8)",
        "kind": "video",
        "family": "mochi",
        "workflow": "mochi",
        "files": [
            {"repo": "Comfy-Org/mochi_preview_repackaged",
             "file": "split_files/diffusion_models/mochi_preview_fp8_scaled.safetensors",
             "target": "diffusion_models"},
            {"repo": "comfyanonymous/flux_text_encoders",
             "file": "t5xxl_fp8_e4m3fn_scaled.safetensors", "target": "text_encoders"},
            {"repo": "Comfy-Org/mochi_preview_repackaged",
             "file": "split_files/vae/mochi_vae.safetensors", "target": "vae"},
        ],
        "size_gb": 16.11,
        "vram_gb": 14,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Apache-lizenziertes Text-zu-Video mit flüssiger Bewegung",
        "description": (
            "Genmo, 10 Mrd. Parameter, Apache-2.0. Laut Hersteller stark bei Bewegung und "
            "Prompttreue, gedacht für 480p (848 × 480) bei 30 fps. Text-Encoder T5-XXL (mit Chroma "
            "geteilt).\n\n"
            "NVAI-open rechnet wie ComfyUIs Mochi-Beispiel: 30 Schritte, cfg 4,5, euler. Frames werden "
            "auf 6n+1 gerundet, der VAE dekodiert gekachelt. Gemessen auf einer RTX 5060 Ti: 49 "
            "Frames in 848 × 480 in 351 s mit Laden. Im Test ein Fuchs, der sauber durch Schnee "
            "läuft, mit seitlicher Kamerafahrt."
        ),
        "pros": ["Apache-2.0, auch kommerziell", "Negativprompt wirkt", "Nur Text, keine Lizenzbedingungen"],
        "cons": ["Nur Text zu Video", "Preview-Stand von 2024, kein Nachfolger",
                 "Laut Modellkarte NSFW-Inhalte eingeschränkt"],
    },
    {
        "id": "ltxv-2b-095",
        "name": "LTX-Video 2B v0.9.5",
        "kind": "video",
        "family": "ltxv",
        "workflow": "ltxv_t2v",
        "files": [{"repo": "Lightricks/LTX-Video",
                   "file": "ltx-video-2b-v0.9.5.safetensors", "target": "checkpoints"}],
        "size_gb": 5.91,
        "vram_gb": 8,
        "license": "LTX-Video Open Weights License",
        "commercial_ok": True,
        "best_for": "Schnelle Iteration — Videovorschau in Sekunden statt Minuten",
        "description": (
            "Auf Geschwindigkeit optimiert und erzeugt Clips oft schneller als deren "
            "Abspieldauer. Genau richtig, um zwanzig Varianten einer Idee durchzuprobieren, "
            "bevor du das gute Modell darauf ansetzt. Qualitativ unter Wan 2.2, dafür "
            "um Größenordnungen schneller."
        ),
        "pros": [
            "Mit Abstand das schnellste Videomodell hier",
            "Nur 5,9 GB Download, eine Datei",
            "Ideal zum Ausprobieren von Bewegungsideen",
        ],
        "cons": [
            "Sichtbar schwächer als Wan bei Details und Konsistenz",
            "Braucht sehr ausführliche Prompts, sonst passiert wenig",
            "Eigene Lizenz — vor kommerzieller Nutzung lesen",
        ],
    },
    {
        "id": "wan21-i2v-480p-14b",
        "name": "Wan 2.1 I2V 480p 14B (fp8)",
        "kind": "video",
        "family": "wan",
        "workflow": "wan_i2v",
        "files": [
            {"repo": "Comfy-Org/Wan_2.1_ComfyUI_repackaged",
             "file": "split_files/diffusion_models/wan2.1_i2v_480p_14B_fp8_scaled.safetensors",
             "target": "diffusion_models"},
            {"repo": "Comfy-Org/Wan_2.1_ComfyUI_repackaged",
             "file": "split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
             "target": "text_encoders"},
            {"repo": "Comfy-Org/Wan_2.1_ComfyUI_repackaged",
             "file": "split_files/vae/wan_2.1_vae.safetensors", "target": "vae"},
            {"repo": "Comfy-Org/Wan_2.1_ComfyUI_repackaged",
             "file": "split_files/clip_vision/clip_vision_h.safetensors", "target": "clip_vision"},
        ],
        "size_gb": 22.9,
        "vram_gb": 15,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Bild-zu-Video der Vorgängergeneration — nur noch, wenn Wan 2.2 nicht passt",
        "description": (
            "Das große 14B-Modell aus der Wan-2.1-Reihe in fp8. Belebt ein Standbild "
            "ordentlich, ist aber inzwischen von Wan 2.2 I2V A14B überholt — dort ist die "
            "Bewegung sauberer und die Anatomie stabiler. Vorteil hier: nur ein Modell statt "
            "zwei Experten, also 10 GB weniger Download und kein Modellwechsel mitten im "
            "Lauf. Braucht als einziges I2V-Modell zusätzlich CLIP-Vision, das das Startbild "
            "beschreibt."
        ),
        "pros": [
            "Ein Modell statt zwei Experten — kein Wechsel mitten im Lauf",
            "10 GB weniger Download als Wan 2.2 I2V",
            "Apache-2.0",
        ],
        "cons": [
            "Von Wan 2.2 I2V A14B in Bewegung und Anatomie geschlagen",
            "~15 GB VRAM: keinerlei Reserve, Offload-Risiko",
            "22,9 GB Download",
            "Sehr langsam — viele Minuten pro Clip",
            "Braucht zwingend ein Startbild",
        ],
    },
]

# ------------------------------------------------------------------ 3D

MODEL_3D: list[dict[str, Any]] = [
    {
        "id": "trellis2-4b",
        "name": "TRELLIS.2-4B (PBR-Texturen)",
        "kind": "3d",
        "family": "trellis2",
        "workflow": "trellis2",
        # Snapshot: die Pipeline laedt ueber pipeline.json mehrere Teilmodelle.
        # Ohne die 1024er-Varianten, die auf 16 GB ohnehin nicht laufen.
        "files": [{
            "repo": "microsoft/TRELLIS.2-4B", "snapshot": True, "target": "trellis2_bf16",
            "check": "ckpts/slat_flow_img2shape_dit_1_3B_512_bf16.safetensors",
            "allow_patterns": ["*.json", "*.safetensors"],
        }, {
            # Den Sparse-Structure-Decoder holt pipeline.json aus dem ersten TRELLIS
            # (MIT). Liegt er daneben in ckpts/, verweist der Worker lokal darauf.
            "repo": "microsoft/TRELLIS-image-large", "snapshot": True, "target": "trellis2_bf16",
            "check": "ckpts/ss_dec_conv3d_16l8_fp16.safetensors",
            "allow_patterns": ["ckpts/ss_dec_conv3d_16l8_fp16.*"],
        }],
        "size_gb": 16.2,
        "vram_gb": 14,
        "license": "MIT",
        "commercial_ok": True,
        "best_for": "Meshes MIT Texturen — Albedo, Normal, Roughness/Metallic",
        "description": (
            "Microsofts aktuelles Bild-zu-3D-Modell und das einzige hier, das echte "
            "PBR-Materialien liefert: Albedo, Normal und Roughness/Metallic als Bitmaps, "
            "nicht nur Vertex-Farben. Damit ist ein Asset ohne manuelles Texturieren "
            "spielfertig. Läuft in einem eigenen Worker mit sechs selbst kompilierten "
            "CUDA-Extensions; MIT-Lizenz, also uneingeschränkt kommerziell nutzbar."
        ),
        "pros": [
            "Vollständige PBR-Texturen statt nur Geometrie — spart den Texturier-Schritt",
            "MIT-Lizenz, keine regionalen Einschränkungen",
            "Deutlich bessere Mesh-Qualität als TripoSG",
            "Texturauflösung bis 4096² einstellbar",
        ],
        "cons": [
            "~14 GB VRAM bei 512³ — auf 16 GB kaum Reserve, 1024³ ist nicht drin",
            "16,2 GB Download plus ~7 GB venv mit kompilierten Extensions",
            "Braucht Visual Studio 2022 Build Tools; mit VS 18 scheitert die Kompilierung",
            "Langsamer als TripoSG",
        ],
    },
    {
        "id": "hunyuan3d-2.1",
        "name": "Hunyuan3D 2.1 (ComfyUI)",
        "kind": "3d",
        "family": "hunyuan3d",
        "workflow": None,
        "files": [{"repo": "Comfy-Org/hunyuan3D_2.1_repackaged",
                   "file": "hunyuan_3d_v2.1.safetensors", "target": "checkpoints"}],
        "size_gb": 6.86,
        "vram_gb": 12,
        "license": "Tencent Hunyuan Community License",
        "commercial_ok": False,
        "best_for": "Beste Mesh-Qualität lokal — aber Lizenz für die EU prüfen",
        "description": (
            "Neueste Hunyuan3D-Version im ComfyUI-Format. Die nötigen Nodes sind in dieser "
            "ComfyUI-Installation vorhanden, es braucht also keinen separaten Worker-Prozess — "
            "nur der Workflow-Builder in NVAI-open fehlt noch."
        ),
        "pros": [
            "Beste lokal erreichbare Mesh-Qualität",
            "Nodes bereits nativ vorhanden — kein Zusatz-Setup",
            "GLB-Export direkt nach Unity",
        ],
        "cons": [
            "Workflow-Builder in NVAI-open fehlt noch",
            "Tencent-Lizenz mit regionalen Einschränkungen — für die EU kritisch",
            "Nicht für ein kommerzielles Spiel ohne Lizenzprüfung",
        ],
    },
    {
        "id": "triposg",
        "name": "TripoSG",
        "kind": "3d",
        "family": "triposg",
        "workflow": "triposg",
        # Snapshot statt Einzeldateien: der Worker nutzt from_pretrained() und
        # braucht die komplette Repo-Struktur inklusive config.json.
        "files": [{
            "repo": "VAST-AI/TripoSG", "snapshot": True, "target": "triposg",
            # Auf die Gewichte pruefen, nicht auf die config.json: die ist nach
            # wenigen Sekunden da, waehrend das 5-GB-Modell noch laedt.
            "check": "transformer/diffusion_pytorch_model.safetensors",
            "allow_patterns": ["*.json", "*.safetensors", "*.txt", "*.md"],
        }],
        "size_gb": 7.39,
        "vram_gb": 10,
        "license": "MIT",
        "commercial_ok": True,
        "best_for": "Bild zu Mesh mit sauberer Lizenz — die kommerzielle Wahl",
        "description": (
            "Qualitativ auf Augenhöhe mit Hunyuan3D, aber unter MIT-Lizenz: uneingeschränkt "
            "kommerziell nutzbar, keine regionalen Klauseln. Für ein verkauftes Spiel aus der "
            "EU heraus die unproblematischere Wahl. Läuft in einem eigenen Worker-Prozess "
            "neben ComfyUI, nicht darin. Liefert GLB-Meshes aus einem einzelnen Bild."
        ),
        "pros": [
            "MIT-Lizenz: keinerlei Einschränkung, auch nicht regional",
            "Mesh-Qualität nahe Hunyuan3D",
            "~10 GB VRAM, passt gut auf die Karte",
            "GLB-Export geht direkt nach Unity oder Blender",
        ],
        "cons": [
            "Eigener Worker-Prozess mit eigenem venv (~7 GB zusätzliche Abhängigkeiten)",
            "Nur Geometrie, keine Texturen — die kommen aus einem separaten Schritt",
            "Topologie ist Rohmaterial und braucht Retopo für Game-Assets",
        ],
    },
    {
        "id": "trellis-image-large",
        "name": "TRELLIS image-large (Microsoft)",
        "kind": "3d",
        "family": "trellis",
        "workflow": None,
        "files": [
            {"repo": "microsoft/TRELLIS-image-large",
             "file": "ckpts/slat_flow_img_dit_L_64l8p2_fp16.safetensors",
             "target": "diffusion_models", "as": "trellis_slat_flow.safetensors"},
            {"repo": "microsoft/TRELLIS-image-large",
             "file": "ckpts/slat_dec_mesh_swin8_B_64l8m256c_fp16.safetensors",
             "target": "diffusion_models", "as": "trellis_slat_dec_mesh.safetensors"},
            {"repo": "microsoft/TRELLIS-image-large",
             "file": "ckpts/slat_enc_swin8_B_64l8_fp16.safetensors",
             "target": "diffusion_models", "as": "trellis_slat_enc.safetensors"},
            {"repo": "microsoft/TRELLIS-image-large",
             "file": "ckpts/ss_dec_conv3d_16l8_fp16.safetensors",
             "target": "diffusion_models", "as": "trellis_ss_dec.safetensors"},
        ],
        "size_gb": 1.58,
        "vram_gb": 8,
        "license": "MIT",
        "commercial_ok": True,
        "best_for": "Schnell, winzig, MIT — gut für Masse und Prototypen",
        "description": (
            "Microsofts Bild-zu-3D-Modell unter MIT-Lizenz. Erzeugt Mesh, Gaussian Splats und "
            "Radiance Fields aus einem Bild. Mit gut 1,5 GB extrem kompakt und schnell, "
            "qualitativ etwas unter TripoSG und Hunyuan3D — aber für viele Assets in kurzer "
            "Zeit die praktischste Wahl."
        ),
        "pros": [
            "MIT-Lizenz, uneingeschränkt kommerziell",
            "Sehr klein (1,6 GB) und schnell",
            "Liefert auch Gaussian Splats, nicht nur Meshes",
        ],
        "cons": [
            "Noch nicht nutzbar: braucht einen eigenen Worker-Prozess",
            "Gröber als TripoSG und Hunyuan3D",
            "Installation der Abhängigkeiten (nvdiffrast) ist auf Windows aufwendig",
        ],
    },
    {
        "id": "instantmesh",
        "name": "InstantMesh (Apache-2.0)",
        "kind": "3d",
        "family": "instantmesh",
        "workflow": None,
        "files": [{"repo": "TencentARC/InstantMesh", "file": "instant_mesh_large.ckpt",
                   "target": "checkpoints"}],
        "size_gb": 1.41,
        "vram_gb": 8,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Kleinste kommerzielle Option, sehr schnell",
        "description": (
            "Erzeugt über Mehransichten-Diffusion ein Mesh aus einem Bild. Apache-2.0 und mit "
            "1,4 GB die schlankeste Option hier. Qualitativ hinter TripoSG, aber für einfache "
            "Props oft ausreichend."
        ),
        "pros": [
            "Apache-2.0, keine Einschränkungen",
            "Nur 1,4 GB, sehr schnell",
        ],
        "cons": [
            "Noch nicht nutzbar: braucht einen eigenen Worker-Prozess",
            "Deutlich gröbere Meshes als TripoSG oder Hunyuan3D",
            "Bei komplexen Formen unzuverlässig",
        ],
    },
    {
        "id": "hunyuan3d-2",
        "name": "Hunyuan3D 2.0 (ComfyUI)",
        "kind": "3d",
        "family": "hunyuan3d",
        # Nodes sind vorhanden, der Builder in workflows.py fehlt aber noch.
        "workflow": None,
        "files": [{"repo": "Comfy-Org/hunyuan3D_2.0_repackaged",
                   "file": "split_files/hunyuan3d-dit-v2_fp16.safetensors", "target": "checkpoints"}],
        "size_gb": 4.59,
        "vram_gb": 10,
        "license": "Tencent Hunyuan Community License",
        "commercial_ok": False,
        "best_for": "Bild zu 3D-Mesh — direkt in ComfyUI, ohne Zusatz-Worker",
        "description": (
            "Erzeugt aus einem einzelnen Bild ein 3D-Mesh und exportiert als GLB. Läuft "
            "nativ in dieser ComfyUI-Version, es braucht also keinen separaten Worker-Prozess. "
            "Liefert die Geometrie; Texturierung ist ein eigener Schritt."
        ),
        "pros": [
            "Beste Mesh-Qualität, die lokal auf 16 GB erreichbar ist",
            "Nativ unterstützt — kein Dependency-Hell",
            "GLB-Export geht direkt nach Unity",
        ],
        "cons": [
            "Tencent-Lizenz mit regionalen Einschränkungen — für die EU kritisch prüfen",
            "Nur Geometrie; Textur ist ein separater Durchlauf",
            "Topologie ist Rohmaterial und braucht Retopo",
        ],
    },
    {
        "id": "hunyuan3d-2-mv-turbo",
        "name": "Hunyuan3D 2.0 Multiview Turbo",
        "kind": "3d",
        "family": "hunyuan3d",
        # Nodes sind vorhanden, der Builder in workflows.py fehlt aber noch.
        "workflow": None,
        "files": [{"repo": "Comfy-Org/hunyuan3D_2.0_repackaged",
                   "file": "split_files/hunyuan3d-dit-v2-mv-turbo_fp16.safetensors", "target": "checkpoints"}],
        "size_gb": 4.59,
        "vram_gb": 10,
        "license": "Tencent Hunyuan Community License",
        "commercial_ok": False,
        "best_for": "Schneller, und nutzt mehrere Ansichten desselben Objekts",
        "description": (
            "Turbo-Variante mit weniger Steps. Kann mehrere Ansichten eines Objekts "
            "verrechnen, was Rückseiten deutlich plausibler macht — nützlich, wenn du "
            "vorher Front/Seite/Rücken als Bilder generiert hast."
        ),
        "pros": [
            "Schneller als die Standardvariante",
            "Mehransichten liefern glaubwürdigere Rückseiten",
        ],
        "cons": [
            "Dieselbe Tencent-Lizenzfrage",
            "Turbo kostet etwas Detailtreue",
        ],
    },
]

# ------------------------------------------------------- CONTROLNET
#
# Zusatzmodelle, die kein Bild erzeugen, sondern eine Form vorgeben: in „Generieren“ und im Studio „Aufbau nach Vorlage“.
#
# Qwen-Image-2512 Fun ControlNet Union 2602 (seit 1.11.0): offizielles Konto von Alibaba, Apache-2.0, eine Datei .safetensors;
# ComfyUI liest sie von Haus aus (comfy.controlnet.QwenFunControlNet), Aufbau wie ComfyUIs Vorlage
# image_qwen_Image_2512_controlnet. Die beiden für SD 3.5 stehen nur noch da, damit sich Geladenes löschen lässt
# (registry._visible): Comfy-Org-Repacks, weil die Originale unter stabilityai/ gesperrt sind; fp32, auf der Karte als fp16.

CONTROLNET_MODELS: list[dict[str, Any]] = [
    {
        "id": "qwen-image-2512-controlnet",
        "name": "Qwen-Image-2512 ControlNet (Aufbau nach Vorlage)",
        "kind": "controlnet",
        "family": "qwenimage",
        "workflow": "controlnet",
        "files": [
            {"repo": "alibaba-pai/Qwen-Image-2512-Fun-Controlnet-Union",
             "file": "Qwen-Image-2512-Fun-Controlnet-Union-2602.safetensors", "target": "controlnet"},
            # Haltung (preprocess "pose"): SDPose und RT-DETR lesen die Strichfiguren aus einem Foto. Dieselben Dateien wie für
            # „Im Video tauschen“ (LTX-2.5); wer das hat, lädt nur das ControlNet
            {"repo": "Comfy-Org/SDPose", "file": "checkpoints/sdpose_wholebody_fp16.safetensors", "target": "checkpoints",
             "optional": "pose"},
            {"repo": "Comfy-Org/SDPose", "file": "diffusion_models/rt_detr_v4-x-hgnet_fp16.safetensors",
             "target": "diffusion_models", "optional": "pose"},
        ],
        "size_gb": 5.55,
        "vram_gb": 3.5,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Bilder, deren Aufbau feststeht: Haltung, Umrisse, Skizze oder Tiefe aus einer Vorlage",
        "description": (
            "Zusatz für Qwen-Image-2512: Ein Bild gibt den Aufbau vor, der Prompt den Inhalt. So steht eine Person genau in der "
            "Haltung aus deinem Foto, oder ein Fahrzeug bekommt die Form deiner Zeichnung.\n\n"
            "Vier Arten von Vorlagen: Umrisse (Foto oder Zeichnung), Haltung (Personen als Strichfiguren), Skizze (dunkle Striche "
            "auf hellem Grund) und fertige Vorlage (Tiefenkarte, etwa aus Blender, oder weiße Linien auf Schwarz).\n\n"
            "Du findest es als „Aufbau nach Vorlage“ unter „Generieren“ → Bild und im Studio an Standbildern und Startbildern."
        ),
        "pros": [
            "Haltung, Umriss und Anordnung kommen aus der Vorlage statt aus dem Zufall",
            "Apache-2.0, ohne Umsatzgrenze",
            "Wer „Im Video tauschen“ von LTX-2.5 hat, lädt nur 3,5 GB: SDPose ist dann schon da",
        ],
        "cons": [
            "Nur für Qwen-Image-2512, das keine Referenzbilder nimmt: Figuren aus Karten kennt es nur aus ihrer Beschreibung",
            "Braucht zusätzlich Grafikspeicher neben dem Bildmodell",
        ],
    },
    {
        "id": "sd35-controlnet-depth",
        "name": "SD 3.5 ControlNet — Tiefe",
        "kind": "controlnet",
        "family": "sd3",
        "workflow": "controlnet",
        "files": [{"repo": "Comfy-Org/stable-diffusion-3.5-controlnets_ComfyUI_repackaged",
                   "file": "split_files/controlnet/sd3.5_large_controlnet_depth.safetensors",
                   "target": "controlnet"}],
        "size_gb": 8.66,
        "vram_gb": 4.3,
        "license": "Stability AI Community License",
        "commercial_ok": True,
        "best_for": "Fahrzeuge und Bauten: Silhouette und Proportion aus einer Vorlage erzwingen",
        "description": (
            "Nimmt eine Tiefenkarte als Vorgabe und zwingt das Bild in deren Form. Genau "
            "das Mittel gegen verbogene Panzer und Flugzeuge: statt zu hoffen, dass das "
            "Modell einen Panzer IV richtig rät, gibst du die Silhouette vor.\n\n"
            "Die Tiefenkarte kann aus Blender kommen, aus einem groben Blockout oder aus "
            "einer Dreiseitenansicht. Übergib sie als Referenzbild mit "
            "`preprocess=\"none\"` — NVAI-open verarbeitet sie dann unverändert weiter.\n\n"
            "Nur für SD 3.5 Large. Auf 16 GB wird es eng: vorher VRAM leeren."
        ),
        "pros": [
            "Der wirksamste Hebel gegen deformierte Fahrzeuge",
            "Kommerziell nutzbar, nicht gated",
            "Lässt am Ende los (`controlnet_end`), Details bleiben frei",
        ],
        "cons": [
            "8,7 GB Download",
            "Zusätzlich ~4,3 GB VRAM neben dem Bildmodell — auf 16 GB knapp",
            "Braucht eine Tiefenkarte; NVAI-open erzeugt selbst keine",
            "Nur SD 3.5, nicht für FLUX oder Chroma",
        ],
    },
    {
        "id": "sd35-controlnet-canny",
        "name": "SD 3.5 ControlNet — Kanten",
        "kind": "controlnet",
        "family": "sd3",
        "workflow": "controlnet",
        "files": [{"repo": "Comfy-Org/stable-diffusion-3.5-controlnets_ComfyUI_repackaged",
                   "file": "split_files/controlnet/sd3.5_large_controlnet_canny.safetensors",
                   "target": "controlnet"}],
        "size_gb": 8.66,
        "vram_gb": 4.3,
        "license": "Stability AI Community License",
        "commercial_ok": True,
        "best_for": "Vorlage ist eine Zeichnung, Blaupause oder ein Foto",
        "description": (
            "Führt das Bild an Kanten entlang. Praktisch, wenn deine Vorlage bereits ein "
            "Strichbild ist — Blaupause, technische Zeichnung, Konzeptskizze. Aus einem "
            "Foto holt NVAI-open die Kanten selbst heraus (`preprocess=\"canny\"`), dafür "
            "braucht es kein weiteres Modell.\n\n"
            "Kanten sind strenger als Tiefe: das Ergebnis folgt der Vorlage sehr genau. "
            "Für Silhouettentreue gut, für freie Interpretation zu eng."
        ),
        "pros": [
            "Kantenerkennung ist eingebaut — kein zusätzlicher Download",
            "Sehr genaue Übernahme der Vorlage",
            "Kommerziell nutzbar, nicht gated",
        ],
        "cons": [
            "8,7 GB Download",
            "Zusätzlich ~4,3 GB VRAM — auf 16 GB knapp",
            "Strenger als Tiefe: wenig Spielraum für das Modell",
            "Nur SD 3.5",
        ],
    },
]

# ---------------------------------------------------------------- LORAS

def _lora(repo: str, file: str, **fields: Any) -> dict[str, Any]:
    """Empfohlene LoRA als fester Katalogeintrag. Die ID folgt derselben Regel wie beim Laden aus der
    Suche (registry.register_custom), damit eine schon geladene LoRA als dieser Eintrag erscheint
    und nicht doppelt."""
    def slug(text: str) -> str:
        return re.sub(r"[^\w.-]+", "_", text.lower()).strip("_") or "lora"

    entry: dict[str, Any] = {
        "id": f"lora-{slug(repo.split('/')[-1])}-{slug(PurePosixPath(file).stem)}",
        "kind": "lora", "family": "ltx2", "workflow": None,
        "files": [{"repo": repo, "file": file, "target": "loras"}],
        "vram_gb": 0, "trigger": "", "source_url": f"https://huggingface.co/{repo}",
        "pros": [], "cons": [],
    }
    entry.update(fields)
    return entry


_NO_LICENSE = ("Keine Lizenzangabe im Repo: vor einer kommerziellen Nutzung beim Autor nachfragen.")
_GATED_LORA = ("LTX-2.x Community License. Repo gated — die Lizenz auf Hugging Face eigens akzeptieren "
               "(eigene Freigabe neben LTX-2.5).")

# Für LTX-2.5 empfohlene LoRAs (Nutzerwunsch 24.10.2026), auf der Generieren-Seite aufklappbar unter
# dem Videomodell. features: strength = empfohlene Stärke, use = wozu sie gehört (start_image,
# end_image, audio_input, motion_speed), recommended_for = Modellfamilien. LTX-2.3-LoRAs laufen laut
# Lightricks meist auch auf LTX-2.5 (Modellkarte Lightricks/LTX-2.5).
LORA_MODELS: list[dict[str, Any]] = [
    # Wuli Turbo (seit 1.2.0 im Katalog, vorher über die Suche): dieselbe ID wie aus der Suche, damit eine schon geladene
    # Datei als dieselbe LoRA gilt (registry.add_custom gibt dann den festen Eintrag zurück)
    _lora("Wuli-art/Qwen-Image-2512-Turbo-LoRA", "Wuli-Qwen-Image-2512-Turbo-LoRA-4steps-V3.0-bf16.safetensors",
          name="Wuli Turbo (Qwen-Image-2512, 4 Schritte)", family="qwenimage", size_gb=1.18,
          license="Apache-2.0", commercial_ok=True,
          best_for="Qwen-Image-2512 in 4 statt 50 Schritten, auch beim Fertigstellen von Jeveration-Entwürfen",
          description=("Turbo-LoRA von Wuli-art für Qwen-Image-2512: 4 Schritte bei cfg 1 statt 50 bei cfg 4. "
                       "Gemessen auf einer RTX 5060 Ti: 1024 × 1024 in 18 statt 100 s, fast gleiche Qualität; der "
                       "Negativprompt wirkt bei cfg 1 nicht. „⇧ Fertigstellen“ nimmt sie für Jeveration-Entwürfe "
                       "von selbst (Bild zu Bild, Änderungsgrad 0,55, rund 22 s). Von Hand: LoRA anhaken, Schritte 4, "
                       "CFG 1. Apache-2.0."),
          features={"strength": 1.0, "speed": {"steps": 4, "cfg": 1.0},
                    "tested": "Auf Qwen-Image-2512 getestet: 4 Schritte, cfg 1, 18 statt 100 s bei 1024²"}),
    _lora("Lightricks/LTX-2.5-22b-LoRA-Cinemagraph", "ltx-2.5-22b-lora-cinemagraph-0.9.safetensors",
          name="Cinemagraph (LTX-2.5, Lightricks)", size_gb=0.20,
          license="LTX-2.x Community License", commercial_ok=True, warning=_GATED_LORA,
          trigger="CINEMAGRAPH_MOTION",
          best_for="Lebendes Standbild: ein Element bewegt sich, der Rest steht still",
          description=("Offizielle LoRA von Lightricks für LTX-2.5. Aus einem Startbild wird ein "
                       "Cinemagraph: ein Element bewegt sich (Wasser, Rauch, Haare, Licht), alles "
                       "andere bleibt stehen. Wirkt nur zusammen mit „Schleife“, die NVAI-open beim "
                       "Aktivieren mit einschaltet; daraus wird ein nahtloser Loop, etwa für Menü- und "
                       "Ladebildschirme. Trigger CINEMAGRAPH_MOTION in den Prompt, Stärke 1,0 bis 1,2. "
                       "Gemessen (König vor flackernden Fackeln, 4 s): mit Schleife bewegten sich 6 % "
                       "des Bildes, das Gesicht stand still; Schleife ohne LoRA 28 %; ohne Schleife "
                       "82–84 %, auch mit Stärke 1,2, weil die Kamera heranfuhr."),
          features={"strength": 1.0, "use": "loop", "recommended_for": ["ltx25"],
                    "tested": "Auf LTX-2.5 getestet: wirkt nur mit „Schleife“ (6 % statt 28 % des Bildes "
                              "in Bewegung, Gesicht still)"}),
    _lora("Lightricks/LTX-2.5-22b-LoRA-Slow-Motion-Control",
          "ltx-2.5-22b-lora-slow-motion-control-1.0.safetensors",
          name="Slow Motion Control (LTX-2.5, Lightricks)", size_gb=0.65,
          license="LTX-2.x Community License", commercial_ok=True, warning=_GATED_LORA,
          best_for="Zeitlupe 2× bis 40× bei gleicher Abspielrate",
          description=("Offizielle LoRA von Lightricks für LTX-2.5. Mit Startbild und der "
                       "Einstellung „Zeitlupe“ (0,5 = 2×, 0,2 = 5×, 0,1 = 10× langsamer) läuft die "
                       "Bewegung langsamer ab, abgespielt wird weiter mit 24 fps. Kein Trigger-Wort, "
                       "und „slow motion“ nicht in den Prompt schreiben. Stärke 1,0. Gemessen mit "
                       "Lightricks' Einstellungen (Welle an Felsen, 1920 × 1088, 5 s, 0,2): Die Gischt sank "
                       "über die ganzen 5 s statt in rund 1,5 s, die Tropfen blieben scharf. Ohne LoRA stand "
                       "die Gischt als milchiger Schleier fast still. Mit 1280 × 704 und 0,25 war die Wirkung "
                       "schwächer."),
          features={"strength": 1.0, "use": "motion_speed", "recommended_for": ["ltx25"],
                    "tested": "Auf LTX-2.5 getestet (1080p, Zeitlupe 0,2): Gischt sinkt über 5 s statt in "
                              "1,5 s, Tropfen scharf; ohne LoRA nur ein milchiger, stehender Schleier"}),
    _lora("joyfox/LTX-2.3-Transition-LORA", "ltx2.3-transition.safetensors",
          name="Transition (LTX-2.3, joyfox)", size_gb=0.39,
          license="Apache-2.0", commercial_ok=True,
          best_for="Übergänge und Verwandlungen zwischen Start- und Endbild",
          description=("Für LTX-2.3 trainiert, auf Übergänge zwischen erstem und letztem Bild: "
                       "Verwandlungen, Szenen- und Stilwechsel. Hilft laut Autor auch bei Text und "
                       "Startbild. Stärke 1,0. Mit LTX-2.5 in NVAI-open getestet (Dorfplatz von Tag zu "
                       "Nacht, Start- und Endbild): kaum ein Unterschied zu ohne LoRA."),
          features={"strength": 1.0, "use": "end_image", "recommended_for": ["ltx25"],
                    "tested": "Auf LTX-2.5 getestet: bei Tag zu Nacht kaum ein Unterschied zu ohne LoRA"}),
    _lora("vrgamedevgirl84/LTX_2.3_Crisp_Enhance_Style_LoRa", "LTX2.3_Crisp_Enhance.safetensors",
          name="Crisp Enhance (LTX-2.3, vrgamedevgirl84)", size_gb=0.71,
          license="keine Angabe", commercial_ok=False, warning=_NO_LICENSE,
          best_for="Schärfer: mehr Mikrodetail, Kanten und Kontrast",
          description=("Für LTX-2.3. Hebt Schärfe, Kanten und Kontrast an. Mit LTX-2.3 in NVAI-open "
                       "getestet: deutlich schärfer, änderte aber den Bildaufbau."),
          features={"strength": 0.8, "recommended_for": ["ltx25"]}),
    _lora("vrgamedevgirl84/LTX_2.3_Fantasy_Anime_Style_LoRa", "Fantasy_Anime.safetensors",
          name="Fantasy Anime (LTX-2.3, vrgamedevgirl84)", size_gb=0.35,
          license="keine Angabe", commercial_ok=False, warning=_NO_LICENSE, trigger="f4nt4sy4n1m6",
          best_for="Fantasy-Anime mit Cel-Shading",
          description=("Für LTX-2.3. Fantasy-Anime-Illustration mit Cel-Shading; laut Autor ohne "
                       "fremde Figuren trainiert. Trigger f4nt4sy4n1m6, Stärke 1,0. Mit LTX-2.5 in "
                       "NVAI-open getestet: deutlicher Anime-Look mit Cel-Shading."),
          features={"strength": 1.0, "recommended_for": ["ltx25"],
                    "tested": "Auf LTX-2.5 getestet: deutlicher Anime-Look"}),
    _lora("vrgamedevgirl84/LTX_2.3_Fantasy_Painterly_Style_LoRa", "Fantasy_Painterly.safetensors",
          name="Fantasy Painterly (LTX-2.3, vrgamedevgirl84)", size_gb=0.35,
          license="keine Angabe", commercial_ok=False, warning=_NO_LICENSE, trigger="D4rkP41nt3r",
          best_for="Gemalte Fantasy-Szenen mit sichtbaren Pinselstrichen",
          description=("Für LTX-2.3. Fantasy wie in Öl gemalt: Pinselstriche, Farbschichten, "
                       "leuchtendes Licht. Trigger D4rkP41nt3r. Mit LTX-2.5 in NVAI-open getestet: "
                       "deutlich gemalt, dunklere Farben."),
          features={"strength": 1.0, "recommended_for": ["ltx25"],
                    "tested": "Auf LTX-2.5 getestet: deutlich gemalt"}),
    _lora("vrgamedevgirl84/LTX_2.3_Clay_Mation_Style_LoRa", "Claymation.safetensors",
          name="Claymation (LTX-2.3, vrgamedevgirl84)", size_gb=0.35,
          license="keine Angabe", commercial_ok=False, warning=_NO_LICENSE, trigger="claymation style",
          best_for="Knetfiguren und Stop-Motion-Dioramen",
          description=("Für LTX-2.3. Figuren und Orte wie aus Knete geformt, mit Fingerabdrücken und "
                       "Miniatur-Kulissen. Trigger claymation style. Mit LTX-2.5 in NVAI-open getestet: "
                       "nur angedeutet (Filz- und Miniatur-Look), auch mit Stärke 1,4."),
          features={"strength": 1.0, "recommended_for": ["ltx25"],
                    "tested": "Auf LTX-2.5 getestet: nur angedeutet, auch mit Stärke 1,4"}),
    _lora("vrgamedevgirl84/LTX_2.3_Paper_Cut_Out_Style_LoRa", "PaperCutOutStyle.safetensors",
          name="Paper Cut-Out (LTX-2.3, vrgamedevgirl84)", size_gb=0.35,
          license="keine Angabe", commercial_ok=False, warning=_NO_LICENSE, trigger="Pap3rCut0u7",
          best_for="Papierschnitt-Dioramen wie aus einem Bilderbuch",
          description=("Für LTX-2.3. Alles wirkt aus Papierlagen geschnitten und gefaltet. Trigger "
                       "Pap3rCut0u7. Mit LTX-2.5 in NVAI-open getestet: bei Stärke 1,0 kaum zu sehen, "
                       "bei 1,5 ein flacher Papierschnitt-Look."),
          features={"strength": 1.5, "recommended_for": ["ltx25"],
                    "tested": "Auf LTX-2.5 getestet: erst mit Stärke 1,5 deutlich"}),
    _lora("vrgamedevgirl84/LTX_2.3_Cinematic_Sci-fi-Cyberpunk_Style_LoRa",
          "Cinematic_sci-fi-cyberpunk.safetensors",
          name="Sci-fi Cyberpunk (LTX-2.3, vrgamedevgirl84)", size_gb=0.35,
          license="keine Angabe", commercial_ok=False, warning=_NO_LICENSE, trigger="C6b4rP8nk",
          best_for="Neon-Noir und Cyberpunk-Städte",
          description=("Für LTX-2.3. Realistischer Cyberpunk-Look: Neonlicht, nasse Straßen, "
                       "Hightech. Trigger C6b4rP8nk."),
          features={"strength": 1.0, "recommended_for": ["ltx25"]}),
    _lora("fal/ltx2.3-audio-reactive-lora", "ltx2.3_audio_reactive_lora_v2.safetensors",
          name="Audio Reactive (LTX-2.3, fal)", size_gb=1.35,
          license="LTX-2 Community License", commercial_ok=True,
          best_for="Visualizer und Musikvideos, die auf den Takt reagieren",
          description=("Für LTX-2.3, Fassung 2. Formen, Partikel und Licht pulsieren im Takt eines "
                       "vorgegebenen Tons. Am besten mit Startbild und „Ton vorgeben“, Stärke 1,0 bis "
                       "1,5, 5 bis 15 Sekunden. Mit LTX-2.5 in NVAI-open getestet: Schon ohne LoRA "
                       "pulsierte der Visualizer zum vorgegebenen Ton; mit LoRA folgte die Helligkeit der "
                       "Lautstärke etwas enger (Korrelation 0,23 statt 0,09), das Bild wurde weicher."),
          features={"strength": 1.0, "use": "audio_input", "recommended_for": ["ltx25"],
                    "tested": "Auf LTX-2.5 getestet: Das Bild folgt dem Ton etwas enger; LTX-2.5 pulsiert auch ohne"}),
]


# Schärfen und Vergrößern beim Restaurieren (seit 0.5.11, jobs._restore). SeedVR2 von ByteDance ist ein
# Ein-Schritt-Diffusionsmodell für Bild- und Videorestaurierung; ComfyUI rechnet es nativ (Vorlage
# utility_seedvr2_7b_int8_upscale_image.json). Es erzeugt nichts selbst, sondern bessert ein Bild nach:
# Rauschen, Unschärfe und Korn weg, Auflösung hoch. Eigene Art "upscale", damit es nicht als Bildmodell
# auftaucht.
SEEDVR2_VAE = {"repo": "Comfy-Org/SeedVR2", "file": "vae/seedvr2_ema_vae_fp16.safetensors", "target": "vae"}
SEEDVR2_LICENSE = "Apache-2.0"
SEEDVR2_PROS = [
    "Apache-2.0, kommerziell frei",
    "Ein Schritt: bessert Rauschen, Korn und Unschärfe nach und vergrößert dabei",
    "Läuft nativ in ComfyUI, ohne Erweiterung",
]
SEEDVR2_CONS = [
    "Repariert keine Kratzer, Risse oder Flecken – das macht „Schäden entfernen“ mit FLUX 3",
    "Erfindet bei starker Vergrößerung Feindetail (Haut, Stoff), das so nicht im Original war",
]
UPSCALE_MODELS: list[dict[str, Any]] = [
    {
        "id": "seedvr2-7b-nvfp4",
        "name": "SeedVR2 7B (NVFP4, Schärfen und Vergrößern)",
        "kind": "upscale",
        "family": "seedvr2",
        "workflow": "seedvr2",
        "files": [
            {"repo": "Comfy-Org/SeedVR2", "file": "diffusion_models/seedvr2_7b_nvfp4.safetensors",
             "target": "diffusion_models"},
            SEEDVR2_VAE,
        ],
        "size_gb": 5.3,
        "model_gb": 4.76,
        "vram_gb": 8,
        "license": SEEDVR2_LICENSE,
        "commercial_ok": True,
        "best_for": "Alte Fotos nach dem Restaurieren schärfen, entrauschen und vergrößern",
        "features": {"scales": [1, 2, 4], "scale": 2, "max_pixels": 16_000_000},
        "description": (
            "SeedVR2 von ByteDance (Apache-2.0): ein Diffusionsmodell, das Bilder und Videos in einem "
            "einzigen Schritt restauriert. Es nimmt Rauschen, Filmkorn, Unschärfe und Kompressionsspuren "
            "heraus und vergrößert dabei, ohne den Bildinhalt neu zu erfinden wie ein Bildgenerator.\n\n"
            "In NVAI-open ist es der letzte Schritt von „Foto restaurieren“: Erst entfernt FLUX 3 Kratzer "
            "und Flecken, dann färbt es auf Wunsch ein, dann schärft und vergrößert SeedVR2. Es geht auch "
            "allein, etwa für einen kleinen, verrauschten Scan.\n\n"
            "Die NVFP4-Fassung rechnet auf RTX 50 in Hardware; für ältere Karten gibt es INT8."
        ),
        "pros": SEEDVR2_PROS,
        "cons": SEEDVR2_CONS,
    },
    {
        "id": "seedvr2-7b-int8",
        "name": "SeedVR2 7B (INT8, für RTX 20/30/40)",
        "kind": "upscale",
        "family": "seedvr2",
        "workflow": "seedvr2",
        "files": [
            {"repo": "Comfy-Org/SeedVR2", "file": "diffusion_models/seedvr2_7b_int8_convrot.safetensors",
             "target": "diffusion_models"},
            SEEDVR2_VAE,
        ],
        "size_gb": 8.8,
        "model_gb": 8.33,
        "vram_gb": 11,
        "license": SEEDVR2_LICENSE,
        "commercial_ok": True,
        "best_for": "SeedVR2 auf Karten ohne FP4 (RTX 20/30/40)",
        "features": {"scales": [1, 2, 4], "scale": 2, "max_pixels": 16_000_000},
        "description": (
            "Dasselbe Modell wie `seedvr2-7b-nvfp4` in Comfy-Orgs INT8-Fassung (ConvRot), die ab RTX 20 "
            "in Hardware rechnet; so steht es auch in ComfyUIs Vorlage. Auf dieser Karte ungemessen."
        ),
        "pros": SEEDVR2_PROS,
        "cons": SEEDVR2_CONS + ["Auf RTX 50 ist die NVFP4-Fassung die richtige"],
    },
    {
        "id": "seedvr2-3b-int8",
        "name": "SeedVR2 3B (INT8, klein)",
        "kind": "upscale",
        "family": "seedvr2",
        "workflow": "seedvr2",
        "files": [
            {"repo": "Comfy-Org/SeedVR2", "file": "diffusion_models/seedvr2_3b_int8_convrot.safetensors",
             "target": "diffusion_models"},
            SEEDVR2_VAE,
        ],
        "size_gb": 4.0,
        "model_gb": 3.46,
        "vram_gb": 6,
        "license": SEEDVR2_LICENSE,
        "commercial_ok": True,
        "best_for": "SeedVR2 für Karten mit 8 GB",
        "features": {"scales": [1, 2, 4], "scale": 2, "max_pixels": 16_000_000},
        "description": (
            "Die kleine Fassung mit 3 Mrd. Parametern (INT8, 3,5 GB). Laut ByteDance etwas weniger "
            "Detail als 7B, dafür passt sie auch in 8 GB Grafikspeicher. Ungemessen."
        ),
        "pros": SEEDVR2_PROS,
        "cons": SEEDVR2_CONS + ["Laut Hersteller weniger Detail als 7B"],
    },
    {
        "id": "seedvr2-3b-nvfp4",
        "name": "SeedVR2 3B (NVFP4, klein)",
        "kind": "upscale",
        "family": "seedvr2",
        "workflow": "seedvr2",
        "files": [
            {"repo": "Comfy-Org/SeedVR2", "file": "diffusion_models/seedvr2_3b_nvfp4.safetensors",
             "target": "diffusion_models"},
            SEEDVR2_VAE,
        ],
        "size_gb": 2.5,
        "model_gb": 2.0,
        "vram_gb": 6,
        "license": SEEDVR2_LICENSE,
        "commercial_ok": True,
        "best_for": "SeedVR2 klein für RTX 50",
        "features": {"scales": [1, 2, 4], "scale": 2, "max_pixels": 16_000_000},
        "description": (
            "Die kleine Fassung mit 3 Mrd. Parametern in NVFP4 (2,0 GB) für RTX 50. Gemessen 28.10. an einem "
            "VHS-Testclip (100 Bilder auf 1440 × 1080): nicht schneller als 7B, weil der VAE die Zeit bestimmt "
            "(3B 247 s, 7B 188 s); für Video deshalb 7B nehmen, 3B nur bei knappem Grafikspeicher."
        ),
        "pros": SEEDVR2_PROS,
        "cons": SEEDVR2_CONS + ["Laut Hersteller weniger Detail als 7B", "Gemessen nicht schneller als 7B"],
    },
]


# ------------------------------------------------------------ Fassungen für AMD Radeon (seit 0.5.12)
# NVFP4 rechnet nur RTX 50 in Hardware, auf AMD wird es Schicht für Schicht entpackt. RDNA4 (Radeon RX 9000, gfx1200/
# gfx1201) rechnet FP8 in Hardware: ComfyUI schaltet die FP8-Wege dort ab ROCm 6.4 und torch 2.7 selbst ein, und
# comfy-kitchen bringt eigene WMMA-Kernel mit (HIP-Backend, gfx1200/gfx1201 in seiner Zielliste). Für int8_convrot
# berichten Nutzer auf der RX 9070 XT schwarze Bilder, die mit der fp8_scaled-Fassung verschwanden. Deshalb nimmt
# NVAI-open auf RDNA4 die FP8-Dateien derselben Repos und bf16, wo es kein FP8 gibt und die Datei in 16 GB passt.
# Ungetestet auf echter AMD-Hardware (hier steckt eine RTX 5060 Ti); Text-Encoder wie in den INT8-Fassungen, außer wo
# Comfy-Org eine FP8-Datei anbietet.

def _variant(models: list[dict[str, Any]], source_id: str, new_id: str, swap: dict[str, tuple[str, str]],
             **fields: Any) -> None:
    """Kopie von `source_id` mit anderen Dateien (`swap`: alter Dateiname → (Repo, neuer Dateiname)) direkt
    hinter der Vorlage einfügen."""
    import copy
    index = next(i for i, e in enumerate(models) if e["id"] == source_id)
    entry = copy.deepcopy(models[index])
    for f in entry["files"]:
        if f["file"] in swap:
            f["repo"], f["file"] = swap[f["file"]]
    entry.update(id=new_id, **fields)
    models.insert(index + 1, entry)


_AMD_NOTE = ("Auf Radeons noch wenig getestet (Rückmeldungen über „Problem melden“ helfen). Auf NVIDIA-Karten ist die "
             "NVFP4- bzw. INT8-Fassung die bessere Wahl.")
_KREA_TE_FP8 = ("Comfy-Org/Krea-2", "text_encoders/qwen3vl_4b_fp8_scaled.safetensors")

_variant(
    IMAGE_MODELS, "qwen-image-2512-int8", "qwen-image-2512-fp8",
    {"qwen-image-2512-int8-tensorwise.safetensors":
        ("Comfy-Org/Qwen-Image_ComfyUI", "split_files/diffusion_models/qwen_image_2512_fp8_e4m3fn.safetensors")},
    name="Qwen-Image-2512 (FP8, für AMD Radeon)", size_gb=30.1, model_gb=20.43, vram_gb=16,
    best_for="Qwen-Image-2512 auf AMD Radeon RX 9000 (FP8 in Hardware)",
    description=(
        "Dasselbe Modell wie `qwen-image-2512-nvfp4`, in Comfy-Orgs FP8-Fassung (e4m3fn, 20,4 GB). Radeon RX 9000 "
        "(RDNA4) rechnet FP8 in Hardware; auf 16 GB lädt ComfyUI einen Teil aus dem Arbeitsspeicher nach. Prompt und "
        "Einstellungen wie bei der NVFP4-Fassung (50 Schritte, cfg 4).\n\n" + _AMD_NOTE),
    pros=["FP8 rechnet auf Radeon RX 9000 in Hardware", "Apache-2.0"],
    cons=["20,4 GB: auf 16 GB lädt ComfyUI Teile nach", "Auf Radeons noch wenig getestet"],
)
_variant(
    IMAGE_MODELS, "flux3-klein-int8", "flux3-klein-bf16",
    {"diffusion_models/flux3-image-klein-int8-convrot.safetensors":
        ("black-forest-labs/flux-3-image-klein-comfy", "diffusion_models/flux3-image-klein-bf16.safetensors"),
     "text_encoders/qwen3vl_4b_int8_convrot.safetensors": _KREA_TE_FP8},
    name="FLUX 3 Image Klein (bf16, für AMD Radeon)", size_gb=23.4, model_gb=11.1, vram_gb=14,
    best_for="FLUX 3 auf AMD Radeon (bf16, passt in 16 GB)",
    description=(
        "Dasselbe Modell wie `flux3-klein-nvfp4`, in BFLs voller bf16-Fassung (11,1 GB). Eine FP8-Fassung gibt es "
        "nicht; bf16 rechnet auf jeder Radeon ohne Sonderkernel und passt in 16 GB. Der Text-Encoder Qwen3-VL-4B "
        "kommt in FP8 aus Comfy-Orgs Krea-2-Repo (dieselben Gewichte wie bei FLUX 3, mit Krea 2 geteilt), der "
        "Upsampler wie bei der INT8-Fassung.\n\nRepo gesperrt: Lizenz auf Hugging Face annehmen und Token "
        "hinterlegen.\n\n" + _AMD_NOTE),
    pros=["Volle Genauigkeit, passt in 16 GB", "Keine Sonderkernel nötig"],
    cons=["Doppelt so groß wie INT8", "Repo gesperrt: Lizenz auf Hugging Face annehmen und Token hinterlegen",
          "Auf Radeons noch wenig getestet"],
)
_variant(
    IMAGE_MODELS, "krea2-turbo-int8", "krea2-turbo-fp8",
    {"diffusion_models/krea2_turbo_int8_convrot.safetensors":
        ("Comfy-Org/Krea-2", "diffusion_models/krea2_turbo_fp8_scaled.safetensors"),
     "text_encoders/qwen3vl_4b_int8_convrot.safetensors": _KREA_TE_FP8},
    name="Krea 2 Turbo (FP8, für AMD Radeon)", size_gb=18.6, model_gb=13.14, vram_gb=16,
    best_for="Krea 2 auf AMD Radeon RX 9000 (FP8 in Hardware)",
    description=(
        "Dasselbe Modell wie `krea2-turbo-nvfp4`, in Comfy-Orgs FP8-Fassung (fp8_scaled, 13,1 GB), Text-Encoder "
        "ebenfalls in FP8. Radeon RX 9000 (RDNA4) rechnet FP8 in Hardware, und es passt in 16 GB. Prompt-Hinweise "
        "wie bei der NVFP4-Fassung (Bildausschnitt nennen).\n\nLizenz: Krea 2 Community License — siehe "
        "Warnhinweis.\n\n" + _AMD_NOTE),
    pros=["FP8 rechnet auf Radeon RX 9000 in Hardware", "Passt in 16 GB"],
    cons=["Community-Lizenz: kommerziell nur unter 1 Mio. US-$ Umsatz, Prüfpflicht, kündbar", "Auf Radeons noch wenig getestet"],
)
_variant(
    IMAGE_MODELS, "moss-image-sft-int8", "moss-image-sft-bf16",
    {"diffusion_models/moss_image_sft_int8_convrot.safetensors":
        ("Comfy-Org/MOSS-Image", "diffusion_models/moss_image_sft_bf16.safetensors")},
    name="MOSS-Image SFT (bf16, für AMD Radeon)", size_gb=17.75, model_gb=10.16, vram_gb=14,
    best_for="MOSS-Image auf AMD Radeon (bf16, passt in 16 GB)",
    description=(
        "Dasselbe Modell wie `moss-image-sft-int8`, in Comfy-Orgs bf16-Fassung (10,2 GB): rechnet auf jeder Radeon "
        "ohne Sonderkernel und passt in 16 GB. Schrift und Layout im Bild unter Apache-2.0; Einstellungen wie bei "
        "der INT8-Fassung (50 Schritte, cfg 3).\n\n" + _AMD_NOTE),
    pros=["Apache-2.0, ohne Umsatzgrenze verkaufbar", "Volle Genauigkeit, passt in 16 GB"],
    cons=["Fast doppelt so groß wie INT8", "Auf Radeons noch wenig getestet"],
)
# Kromoss (seit 1.10.0): MOSS-Image, vollständig nachtrainiert. Nur der Diffusionsteil wechselt, Text-Encoder und VAE sind
# Datei für Datei die von MOSS-Image. Feste Revision; sha256 25adb080a562b0f4… (INT8) und 9aaf2388ea79a4fc… (bf16)
_KROMOSS = ("lodestones/Kromoss", "6aa0ae3503a073dc1b23d506a188972cc3cb8972")
_variant(
    IMAGE_MODELS, "moss-image-sft-int8", "kromoss-int8",
    {"diffusion_models/moss_image_sft_int8_convrot.safetensors":
        (_KROMOSS[0], "diffusion_models/kromoss_int8_convrot_OPD-priming.safetensors")},
    name="Kromoss (INT8, 50 Schritte)", size_gb=13.0, model_gb=5.41, vram_gb=12,
    best_for="MOSS-Image, freier nachtrainiert: Fotos und Zeichnungen unter Apache-2.0",
    description=(
        "MOSS-Image, vollständig nachtrainiert von lodestones, wo auch Chroma entstanden ist (Fassung 3, „OPD-priming“, "
        "November 2026). Bauweise, Text-Encoder und VAE sind dieselben wie bei `moss-image-sft-int8`: Wer das schon "
        "geladen hat, lädt nur 5,4 GB dazu. Trainiert mit 1024 Pixeln, deshalb ist hier 1 MP vorgewählt; 50 Schritte und "
        "cfg 3 wie beim Original.\n\n"
        "Gemessen auf der RTX 5060 Ti: rund 45 s je Bild mit 1 MP. Im Vergleich mit MOSS-Image (Tischler am Hobel, je zwei "
        "Seeds) blieb der Kopf wie verlangt ganz im Bild, MOSS-Image schnitt ihn beide Male an; Hände und Werkzeug gelangen "
        "MOSS-Image besser.\n\n"
        "Zum Inhalt sagt die Modellkarte nichts. Laut Nutzern erzeugt es Nacktheit, aber deutlich weniger zuverlässig als "
        "Chroma. Ohne eigenen Negativprompt gilt der von MOSS-Image, und der enthält „nsfw“; ein eigener ersetzt ihn. "
        "Beim eigenen Ausbau schreibt der Text-Encoder den Prompt um: Soll er wörtlich gelten, den Ausbau "
        "abschalten."),
    pros=[
        "Apache-2.0: Bilder ohne Umsatzgrenze verkaufbar",
        "Teilt Text-Encoder und VAE mit MOSS-Image, dann nur 5,4 GB zusätzlich",
        "Versteht ganze Sätze, Stichwörter und Layouts als JSON",
    ],
    cons=[
        "Hände und Werkzeug im Test weniger sauber als mit MOSS-Image",
        "Nur Text zu Bild: keine Referenzbilder, keine Maske, keine LoRAs in NVAI-open",
        "Für reine Schrift und Plakate bleibt MOSS-Image SFT die erste Wahl",
    ],
)
_variant(
    IMAGE_MODELS, "moss-image-sft-bf16", "kromoss-bf16",
    {"diffusion_models/moss_image_sft_bf16.safetensors":
        (_KROMOSS[0], "diffusion_models/kromoss_bf16_OPD-priming.safetensors")},
    name="Kromoss (bf16, für AMD Radeon)", size_gb=17.75, model_gb=10.16, vram_gb=14,
    best_for="Kromoss auf AMD Radeon (bf16, passt in 16 GB)",
    description=(
        "Dasselbe Modell wie `kromoss-int8` in voller bf16-Fassung (10,2 GB): rechnet auf jeder Radeon ohne Sonderkernel "
        "und passt in 16 GB. Text-Encoder und VAE wie bei MOSS-Image; 50 Schritte, cfg 3.\n\n" + _AMD_NOTE),
    pros=["Apache-2.0, ohne Umsatzgrenze verkaufbar", "Volle Genauigkeit, passt in 16 GB"],
    cons=["Fast doppelt so groß wie INT8", "Auf Radeons noch wenig getestet"],
)
for _m in IMAGE_MODELS:
    if _m["id"].startswith("kromoss-"):  # mit 1024 Pixeln trainiert: ohne die 2-MP-Formate von MOSS-Image
        _m["features"] = {**_m["features"], "sizes": []}
        for _f in _m["files"]:
            if _f["repo"] == _KROMOSS[0]:
                _f["revision"] = _KROMOSS[1]
_variant(
    UPSCALE_MODELS, "seedvr2-7b-int8", "seedvr2-7b-fp8",
    {"diffusion_models/seedvr2_7b_int8_convrot.safetensors":
        ("Comfy-Org/SeedVR2", "diffusion_models/seedvr2_7b_fp8_e4m3fn.safetensors")},
    name="SeedVR2 7B (FP8, für AMD Radeon)", size_gb=8.7, model_gb=8.24, vram_gb=11,
    best_for="Schärfen und Vergrößern auf AMD Radeon RX 9000 (FP8 in Hardware)",
    description=(
        "Dasselbe Modell wie `seedvr2-7b-nvfp4`, in Comfy-Orgs FP8-Fassung (e4m3fn, 8,2 GB). Radeon RX 9000 (RDNA4) "
        "rechnet FP8 in Hardware.\n\n" + _AMD_NOTE),
    pros=["FP8 rechnet auf Radeon RX 9000 in Hardware", "Apache-2.0"],
    cons=["Auf Radeons noch wenig getestet"],
)


# Zwischenbilder (seit 0.5.16, VHS „Takt glätten“): ComfyUI 0.42.1 rechnet RIFE und FILM im Kern (FrameInterpolate,
# Vorlage utility_video_frame_interpolation.json). Eigene Art, damit es nie als Modell zum Aufbessern gewählt wird.
INTERPOLATE_MODELS: list[dict[str, Any]] = [
    {
        "id": "rife-4.26",
        "name": "RIFE 4.26 (Zwischenbilder)",
        "kind": "interpolate",
        "family": "rife",
        "workflow": "interpolate",
        "files": [
            {"repo": "Comfy-Org/Frame-Interpolation", "file": "frame_interpolation/rife_v4.26.safetensors",
             "target": "frame_interpolation"},
        ],
        "size_gb": 0.02,
        "model_gb": 0.02,
        "vram_gb": 2,
        "license": "MIT",
        "commercial_ok": True,
        "best_for": "VHS-Aufnahmen mit 30 Bildern/s aus einem 50-Hz-Band ruckelfrei auf 50 Bilder/s bringen",
        "description": (
            "RIFE (Practical-RIFE von hzwer, MIT) rechnet Zwischenbilder aus dem Bewegungsfluss zweier Nachbarbilder. "
            "Im VHS-Bereich glättet es Aufnahmen von Wandlern, die ein 50-Hz-Band mit 30 Bildern/s aufnehmen: Die "
            "Bilder liegen dort 40, 40 und 20 ms auseinander, Schwenks ruckeln. Mit den fehlenden Zwischenbildern "
            "entsteht wieder ein gleichmäßiger Takt von 50 Bildern/s; drei von fünf Bildern bleiben echte.\n\n"
            "Gemessen am echten Band (20 s, 960 × 720): Schwenkschritte vorher 1,29 / 1,40 / 0,48 Pixel, nachher "
            "0,48 bis 0,62, in Gesichtern keine sichtbaren Fehler."
        ),
        "pros": ["MIT, kommerziell frei", "23 MB, rechnet im ComfyUI-Kern ohne Erweiterung",
                 "Drei von fünf Bildern bleiben echte Bilder"],
        "cons": ["Zwischenbilder sind gerechnet: bei schnellen Bewegungen und Verdeckungen können Kanten wabern"],
    },
]


# Video hochskalieren (seit 0.5.23, ComfyUI ab 0.45): RelayVSR (kopperx/RelayVSR, Apache-2.0) rechnet ein Wan-2.2-5B in
# einem Schritt auf jedem 15. Bild, ein kleiner Decoder („Flash“) füllt die Bilder dazwischen aus diesen Schlüsselbildern
# und dem Original. Knoten RelayVSRConditioning und VSRDecode, Vorlage utility_relayvsr_video_x2_upscale.json. Eigene Art,
# damit es nie beim Restaurieren oder im VHS-Bereich als Ersatz für SeedVR2 gewählt wird.
VIDEO_UPSCALE_MODELS: list[dict[str, Any]] = [
    {
        "id": "relayvsr-x2-int8",
        "name": "RelayVSR ×2 (INT8, Video hochskalieren)",
        "kind": "video_upscale",
        "family": "relayvsr",
        "workflow": "relayvsr",
        "files": [
            {"repo": "Comfy-Org/RelayVSR", "file": "diffusion_models/relayvsr_x2_lightx2v_int8_convrot.safetensors",
             "target": "diffusion_models"},
            {"repo": "Comfy-Org/RelayVSR", "file": "vae/relayvsr_flash_vae_x2_fp32.safetensors", "target": "vae"},
        ],
        "size_gb": 5.3,
        "model_gb": 5.16,
        "vram_gb": 9,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Fertige Videos verdoppeln, nur auf Wunsch: bei Bewegung keine gute Lösung, 1080p besser direkt erzeugen",
        "features": {"scale": 2, "max_input_pixels": 1920 * 1088, "max_output_pixel_frames": 3840 * 2176 * 121},
        "description": (
            "RelayVSR verdoppelt Breite und Höhe eines fertigen Videos und zeichnet dabei Feindetail nach, statt nur "
            "zu vergrößern. Ein Wan-2.2-Modell mit 5 Mrd. Parametern rechnet in einem Schritt jedes 15. Bild, ein "
            "kleiner Decoder füllt die Bilder dazwischen aus diesen Schlüsselbildern und dem Original. Ton und "
            "Bildrate bleiben.\n\n"
            "Gemessen auf einer RTX 5060 Ti (16 GB), je 5 s mit 24 Bildern/s: 1024 × 576 auf 2048 × 1152 in 38 s, "
            "1920 × 1088 auf 3840 × 2176 (4K) in 104 s bei höchstens 14,5 GB Grafikspeicher. Gegenüber einfachem "
            "Vergrößern war das Bild rund viermal so scharf (Mütze, Bart, Holz, Schrift), das Gesicht blieb dasselbe. "
            "Direkt in 1080p erzeugt war das Bild noch etwas feiner.\n\n"
            "Lizenz: Apache-2.0 (Projekt und Comfy-Org-Paket); die ×2-Fassung stammt von LightX2V, deren Modellseite "
            "selbst keine Lizenz nennt."
        ),
        "pros": ["Apache-2.0, kommerziell frei", "5 s Video von 1080p auf 4K in unter 2 Minuten",
                 "Behält Ton, Bildrate und Gesichter"],
        "cons": ["An ruhigen Flächen ein leichtes Zucken alle 15 Bilder (gemessen an einem Holzpfahl)",
                 "Erfindet Feindetail; starke Kompression oder Unschärfe im Original bleibt sichtbar",
                 "Bei schneller Bewegung (fliegende Steine, Kameraflug) rundete es Kanten, schärfte sie zu stark nach, "
                 "machte Objekte unscharf und erfand Inhalte (Pflanzen auf Schutt); nicht als Weg zu 1080p",
                 "Eingang höchstens 1920 × 1088, die Länge je Durchgang hängt von der Größe ab (1080p: 5 s)",
                 "Auf Radeons noch wenig getestet"],
    },
]


# Karten ohne CUDA und ROCm (RX 580, RX 5700 XT, Vega, Intel Arc; seit 3.12.2026, GitHub-Issue #6): GGUF-Modelle über
# stable-diffusion.cpp und Vulkan (sdcpp.py), sichtbar nur dort (registry._visible: "engine": "sdcpp"). Nutzer 3.12.:
# „kannst du es so einrichten, dass bei solchen Grafikkarten empfohlene modelle passen?“, „eventuell suche und teste
# weitere modelle, die passen könnten“; gewählt nach dem Vergleich aller vier. Gemessen auf der RTX 5060 Ti mit den
# Grenzen einer RX 580 (kein FP16, keine Matrix-Einheiten, 6,8 GiB), notizen/gpu.md. Eigene Familien, damit die Wege der
# Oberfläche, die FLUX 3 oder Qwen bevorzugen, nicht die langsamen Fassungen vorwählen; Restaurieren und „Gesicht
# nachrechnen“ laufen nur über ComfyUI ("restore": False).
_VK_FLUX2_VAE = {"repo": "Comfy-Org/flux2-klein-4B", "file": "split_files/vae/flux2-vae.safetensors", "target": "vae"}
VULKAN_IMAGE_MODELS: list[dict[str, Any]] = [
    {
        "id": "flux2-klein-4b-gguf",
        "name": "FLUX.2 Klein 4B (Vulkan)",
        "kind": "image",
        "family": "flux2_klein",
        "workflow": "flux2_klein_sdcpp",
        "engine": "sdcpp",
        "files": [
            {"repo": "leejet/FLUX.2-klein-4B-GGUF", "file": "flux-2-klein-4b-Q8_0.gguf", "target": "diffusion_models"},
            {"repo": "unsloth/Qwen3-4B-GGUF", "file": "Qwen3-4B-Q4_K_M.gguf", "target": "text_encoders"},
            _VK_FLUX2_VAE,
        ],
        "size_gb": 7.14,
        "model_gb": 4.30,
        "vram_gb": 8,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Schnelle Bilder mit Schrift, Bearbeiten mit Referenzbildern, Person aus einem Foto",
        "description": (
            "Black Forest Labs, 4 Mrd. Parameter, Apache-2.0: das kleine FLUX.2 mit dem Text-Encoder Qwen3-4B, als GGUF "
            "(Q8_0) über stable-diffusion.cpp und Vulkan. Vier Schritte ohne Guidance, Schrift im Bild gelingt, und es "
            "nimmt Referenzbilder: eine Figur in eine neue Szene setzen, ein Bild bearbeiten oder eine Person aus einem "
            "Foto übernehmen.\n\n"
            "Gemessen auf einer Vergleichskarte mit den Grenzen einer RX 580 (kein FP16, keine Matrix-Einheiten, 8 GB): "
            "1024 × 1024 in 20 s, mit einem Referenzbild in 38 s; eine RX 580 braucht grob viermal so lange. Das Modell "
            "liegt auf der Karte, der Text-Encoder im Arbeitsspeicher."
        ),
        "pros": [
            "Das schnellste Bildmodell auf diesen Karten",
            "Schrift im Bild und Referenzbilder (Person aus einem Foto)",
            "Apache-2.0, auch kommerziell frei",
        ],
        "cons": [
            "Weniger Details als FLUX 3",
            "Der Negativprompt wirkt nicht (cfg 1)",
            "Keine Masken und kein Erweitern",
        ],
        "features": {
            "steps": 4, "cfg": 1.0, "negative_prompt": False, "default_negative": "", "upsampler": False,
            "references": 4, "bbox": False, "img2img": False, "mask": False, "outpaint": None, "hires": False,
            "text_rendering": True, "sizes": [], "restore": False,
            "prompt_hint": (
                "Ganze englische Sätze: Stil, Motiv, Bildausschnitt, Licht. Schrift in Anführungszeichen. "
                "Referenzbilder heißen im Prompt „the first image“, „the second image“; sagen, was bleibt und was sich "
                "ändert. Der Negativprompt wirkt hier nicht (cfg 1)."),
            "placeholder": ("A photograph of an old fisherman mending a fishing net on a wooden pier at noon, medium "
                            "shot. A small wooden sign behind him reads \"FRESH FISH\"."),
        },
    },
    {
        "id": "zimage-turbo-gguf",
        "name": "Z-Image Turbo (Vulkan)",
        "kind": "image",
        "family": "zimage_turbo",
        "workflow": "zimage_turbo_sdcpp",
        "engine": "sdcpp",
        "files": [
            {"repo": "leejet/Z-Image-Turbo-GGUF", "file": "z_image_turbo-Q4_K.gguf", "target": "diffusion_models"},
            {"repo": "unsloth/Qwen3-4B-Instruct-2507-GGUF", "file": "Qwen3-4B-Instruct-2507-Q4_K_M.gguf",
             "target": "text_encoders"},
            {"repo": "Comfy-Org/z_image_turbo", "file": "split_files/vae/ae.safetensors", "target": "vae"},
        ],
        "size_gb": 6.70,
        "model_gb": 3.86,
        "vram_gb": 8,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Fotorealistische Bilder mit Schrift",
        "description": (
            "Tongyi-MAI (Alibaba), 6 Mrd. Parameter, Apache-2.0: die destillierte Turbo-Fassung mit dem Text-Encoder "
            "Qwen3-4B, als GGUF (Q4_K) über stable-diffusion.cpp und Vulkan. Acht Schritte ohne Guidance, sehr "
            "fotorealistisch, Hände natürlich, Schrift buchstabengenau. Nur Text zu Bild, keine Referenzbilder.\n\n"
            "Gemessen auf einer Vergleichskarte mit den Grenzen einer RX 580 (kein FP16, keine Matrix-Einheiten, 8 GB): "
            "1024 × 1024 in 59 s; eine RX 580 braucht grob viermal so lange."
        ),
        "pros": [
            "Am fotorealistischsten auf diesen Karten",
            "Schrift buchstabengenau",
            "Apache-2.0, auch kommerziell frei",
        ],
        "cons": [
            "Nur Text zu Bild, keine Referenzbilder",
            "Schneidet Köpfe an, wenn der Prompt den Bildausschnitt nicht nennt",
            "Der Negativprompt wirkt nicht (cfg 1)",
        ],
        "features": {
            "steps": 8, "cfg": 1.0, "negative_prompt": False, "default_negative": "", "upsampler": False,
            "references": 0, "bbox": False, "img2img": False, "mask": False, "outpaint": None, "hires": False,
            "text_rendering": True, "sizes": [], "restore": False,
            "prompt_hint": (
                "Ganze englische Sätze: Medium und Stil, Motiv mit Material und Farbe, Licht. Den Bildausschnitt "
                "ausdrücklich nennen und Platz über dem Kopf verlangen („medium shot from the waist up, his whole head "
                "inside the frame with space above it“): Im Test war der Kopf damit in 4 von 4 Bildern ganz drin, ohne "
                "in keinem, auch nicht im Hochformat. Schrift in Anführungszeichen. Der Negativprompt wirkt hier nicht "
                "(cfg 1)."),
            "placeholder": ("A photograph of an old fisherman mending a fishing net on a wooden pier at noon, medium "
                            "shot from the waist up, his whole head inside the frame with space above it."),
        },
    },
    {
        "id": "flux3-klein-gguf",
        "name": "FLUX 3 Image Klein (Vulkan)",
        "kind": "image",
        "family": "flux3_gguf",
        "workflow": "flux3_klein_sdcpp",
        "engine": "sdcpp",
        "files": [
            {"repo": "leejet/flux-3-image-klein-GGUF", "file": "flux3-image-klein-Q4_K.gguf",
             "target": "diffusion_models"},
            {"repo": "Qwen/Qwen3-VL-4B-Instruct-GGUF", "file": "Qwen3VL-4B-Instruct-Q4_K_M.gguf",
             "target": "text_encoders"},
            _VK_FLUX2_VAE,
        ],
        "size_gb": 6.35,
        "model_gb": 3.51,
        "vram_gb": 8,
        "license": "FLUX Kommunity License v1.0",
        "commercial_ok": True,
        "warning": FLUX3_LICENSE_WARNING,
        "best_for": "Die meisten Details und Bearbeiten mit Referenzbildern, wenn die Zeit keine Rolle spielt",
        "description": (
            "Dasselbe Modell wie FLUX 3 Image Klein auf NVIDIA, hier als GGUF (Q4_K) mit dem Text-Encoder Qwen3-VL-4B "
            "über stable-diffusion.cpp und Vulkan: 16 Schritte ohne Guidance, bis zu vier Referenzbilder. Ohne den "
            "Prompt-Upsampler der NVIDIA-Fassung, deshalb ganze Sätze schreiben.\n\n"
            "Gemessen auf einer Vergleichskarte mit den Grenzen einer RX 580 (kein FP16, keine Matrix-Einheiten, 8 GB): "
            "1024 × 1024 in 91 s, mit einem Referenzbild in 4 min; eine RX 580 braucht grob viermal so lange.\n\n"
            "Lizenz: FLUX Kommunity License, siehe Warnhinweis."
        ),
        "pros": [
            "Die meisten Details der Bildmodelle auf diesen Karten",
            "Schrift, Referenzbilder, Person aus einem Foto",
            "Dasselbe Modell wie auf NVIDIA",
        ],
        "cons": [
            "Langsam: mit Referenzbild rund 4 min auf der Vergleichskarte",
            "Ohne den Prompt-Upsampler der NVIDIA-Fassung",
            "FLUX Kommunity License: kommerziell nur unter 5 Mio. US-$ Umsatz",
        ],
        "features": {
            "steps": 16, "cfg": 1.0, "negative_prompt": False, "default_negative": "", "upsampler": False,
            "references": 4, "bbox": False, "img2img": False, "mask": False, "outpaint": None, "hires": False,
            "text_rendering": True, "sizes": [], "restore": False,
            "prompt_hint": (
                "Ganze englische Sätze, Stil zuerst, dann Motiv, Anzahl, Anordnung und Konstruktion; was offen bleibt, "
                "erfindet das Modell. Ohne Prompt-Upsampler: so beschreiben, wie das fertige Bild aussieht. "
                "Referenzbilder heißen im Prompt „the first image“ usw. Der Negativprompt wirkt hier nicht (cfg 1)."),
            "placeholder": ("A photograph of an old fisherman mending a fishing net on a wooden pier at noon, medium "
                            "shot. A small wooden sign behind him reads \"FRESH FISH\"."),
        },
    },
]
VULKAN_VIDEO_MODELS: list[dict[str, Any]] = [
    {
        # LTX-2.5 über sd.cpp (seit 1.5.0; Nutzer 3.12.2026: „Einbauen, gated GGUF“). Gemessen mit RX-580-Grenzen:
        # 2 s mit Ton in 147 s (22.12.2026), Arbeitsspeicher 25,2 GB (notizen/gpu.md). Eigene Familie: LoRAs, DFR, Endbild und
        # Schleife des ComfyUI-Wegs gibt es hier nicht.
        "id": "ltx25-distilled-gguf",
        "name": "LTX-2.5 (Vulkan, mit Ton)",
        "kind": "video",
        "family": "ltx25_gguf",
        "workflow": "ltx25_sdcpp",
        "engine": "sdcpp",
        "files": [
            {"repo": "unsloth/LTX-2.5-GGUF", "file": "distilled/ltx-2.5-22b-distilled-Q4_K_M.gguf",
             "target": "diffusion_models"},
            {"repo": "elix3r/gemma4-12b-with-proj-ltx-2.5-GGUF", "file": "gemma4-12b-with-proj-ltx-2.5-Q4_K_M.gguf",
             "target": "text_encoders"},
            {"repo": "unsloth/LTX-2.5-GGUF", "file": "vae/ltx-2.5-video-vae-conv-bf16.safetensors", "target": "vae"},
            {"repo": "unsloth/LTX-2.5-GGUF", "file": "vae/ltx-2.5-audio-vae-bf16.safetensors", "target": "vae"},
        ],
        "size_gb": 23.8,
        "model_gb": 13.58,
        "vram_gb": 8,
        "license": "LTX-2.x Community License",
        "commercial_ok": True,
        "best_for": "Video mit Ton aus einem Startbild oder aus Text",
        "description": (
            "LTX-2.5 destilliert als GGUF (Q4_K_M) über stable-diffusion.cpp und Vulkan: dasselbe Modell wie auf NVIDIA, "
            "Bild und Ton in einem Durchgang, aus Text oder mit Startbild, einstufig in 832 × 480, ab 15 GB Grafikspeicher "
            "auch 5 s in 1280 × 704. Der Text-Encoder "
            "(Gemma 4 mit Projektion, GGUF) rechnet auf der Karte. 2 s (49 Bilder, 24 fps) mit Ton in rund 2½ min auf "
            "einer Vergleichskarte mit den Grenzen einer RX 580 (Wan 2.2 TI2V: 10 min ohne Ton); eine RX 580 braucht "
            "grob viermal so lange.\n\n"
            "Braucht rund 26 GB Arbeitsspeicher, empfohlen ab 32 GB. Der Text-Encoder liegt gesperrt bei elix3r auf "
            "Hugging Face: einmal die Lizenz annehmen und einen Token eintragen (Anleitung unter „Modelle“)."
        ),
        "pros": [
            "Video mit Ton auf Karten ohne CUDA und ROCm",
            "Rund viermal so schnell wie Wan 2.2 TI2V",
            "Dasselbe Modell und dieselben Prompts wie auf NVIDIA",
        ],
        "cons": [
            "Braucht rund 26 GB Arbeitsspeicher",
            "Text-Encoder gesperrt: Konto und Token bei Hugging Face",
            "Kein Endbild, keine Schleife, keine höchste Qualität (DFR)",
        ],
        "features": {
            "start_image": "optional", "fps": 24, "sizes": LTX25_GGUF_SIZES,
            "prompt_hint": (
                "Ein Absatz im Präsens, 4 bis 8 Sätze: Einstellung, Ort und Licht, die Handlung mit Verben, Figuren, die "
                "Kamerabewegung, zuletzt der Ton; laute Geräusche ausdrücklich nennen, leise kommen kaum hörbar. Mit "
                "Startbild nur Bewegung und Ton beschreiben."),
            "placeholder": ("Cinematic wide shot of a lighthouse on a rocky coast at dusk. Waves crash against the rocks while the beam sweeps slowly across the dark sea. The camera pushes in slowly. Sound: roaring surf, gusting wind, a distant foghorn."),
        },
    },
    {
        "id": "wan22-ti2v-5b-gguf",
        "name": "Wan 2.2 TI2V 5B (Vulkan)",
        "kind": "video",
        "family": "wan22_gguf",
        "workflow": "wan22_ti2v_sdcpp",
        "engine": "sdcpp",
        "files": [
            {"repo": "QuantStack/Wan2.2-TI2V-5B-GGUF", "file": "Wan2.2-TI2V-5B-Q4_K_M.gguf",
             "target": "diffusion_models"},
            # umt5-xxl als GGUF statt fp8 (seit 1.5.0): gleichwertig, Arbeitsspeicher 4,4 statt 7,2 GB (notizen/gpu.md)
            {"repo": "city96/umt5-xxl-encoder-gguf", "file": "umt5-xxl-encoder-Q4_K_M.gguf", "target": "text_encoders"},
            {"repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
             "file": "split_files/vae/wan2.2_vae.safetensors", "target": "vae"},
        ],
        "size_gb": 8.5,
        "model_gb": 3.43,
        "vram_gb": 8,
        "license": "Apache-2.0",
        "commercial_ok": True,
        "best_for": "Video aus einem Startbild oder aus Text, ohne Ton",
        "description": (
            "Wan 2.2 in der 5B-Fassung als GGUF (Q4_K_M) über stable-diffusion.cpp und Vulkan, mit eigenem, stärker "
            "komprimierendem VAE und dem Text-Encoder von Wan 2.1, ebenfalls als GGUF (3,7 GB). Nimmt ein Startbild oder "
            "nur Text, ohne Ton. "
            "Durch das stärkere VAE rechnet es 832 × 480 schneller als Wan 2.1 1.3B: 2 s (49 Bilder, 24 fps) in 10 min "
            "auf einer Vergleichskarte mit den Grenzen einer RX 580 (Wan 2.1 1.3B: 16 min); eine RX 580 braucht grob "
            "viermal so lange.\n\n"
            "Gerechnet wird mit Flow-Shift 8 wie in ComfyUIs Vorlage: Ein laufender Hund blieb damit im Test scharf, mit "
            "dem früheren Wert 3 verschmierten Beine und Körper."
        ),
        "pros": [
            "Nimmt ein Startbild, auch auf Rechnern mit 16 GB Arbeitsspeicher",
            "Schneller als Wan 2.1 1.3B",
            "Apache-2.0, auch kommerziell frei",
        ],
        "cons": [
            "Ohne Ton",
            "Langsam auf älteren Karten: 30 Schritte mit Guidance",
        ],
        "features": {
            "start_image": "optional", "fps": 24,
            "prompt_hint": (
                "Mit Startbild nur die Bewegung beschreiben, ausdrücklich und mit der Richtung, und das "
                "Seitenverhältnis des Startbilds treffen."),
        },
    },
]

ALL_MODELS: list[dict[str, Any]] = (
    VULKAN_IMAGE_MODELS + IMAGE_MODELS + AUDIO_MODELS + SPEECH_MODELS + VIDEO_MODELS + VULKAN_VIDEO_MODELS + MODEL_3D
    + CONTROLNET_MODELS + LORA_MODELS + UPSCALE_MODELS + INTERPOLATE_MODELS + VIDEO_UPSCALE_MODELS
)
# MiniMax H3 (minimax.py, seit 0.5.18): Startbild-, Referenz- und FastH3-Fassung samt Turbo-LoRAs, mit roten
# Lizenzmarken (in EU, UK, Südkorea und USA ohne eigene Lizenz verboten).
from .minimax import MODELS as _MINIMAX_MODELS  # noqa: E402
ALL_MODELS = ALL_MODELS + _MINIMAX_MODELS
# Kandinsky 6 Lite und Pro, destilliert (kandinsky6.py, seit 0.5.25): Video mit Ton über das Knotenpaket
# Comfyui-Kandinsky-T8, das das Setup mitbringt.
from .kandinsky6 import MODELS as _KANDINSKY6_MODELS  # noqa: E402
ALL_MODELS = ALL_MODELS + _KANDINSKY6_MODELS
# PAN 2 (pan2.py, seit 0.5.35): Weltmodell von MBZUAI, nativ in ComfyUI 0.46.0, Apache-2.0
from .pan2 import MODELS as _PAN2_MODELS  # noqa: E402
ALL_MODELS = ALL_MODELS + _PAN2_MODELS
# LongCat-Video-Avatar 1.6 (longcat.py, seit 1.12.0): ein Startbild spricht eine Aufnahme; Knoten bei Bedarf von GitHub
from .longcat import MODELS as _LONGCAT_MODELS  # noqa: E402
ALL_MODELS = ALL_MODELS + _LONGCAT_MODELS
# MAGI-2 (magi2.py, seit 1.15.0): Video mit Ton, die Experten kommen von der SSD; Knoten bei Bedarf von GitHub
from .magi2 import MODELS as _MAGI2_MODELS  # noqa: E402
ALL_MODELS = ALL_MODELS + _MAGI2_MODELS
# Sprechendes Foto (talkinghead.py, seit 1.8.0): TalkingHead über audio.cpp und Vulkan, auf jeder Karte
from .talkinghead import MODELS as _TALKINGHEAD_MODELS  # noqa: E402
ALL_MODELS = ALL_MODELS + _TALKINGHEAD_MODELS
# Gesang mit deiner Stimme (singing.py, seit 1.11.0): SoulX-Singer-SVC über audio.cpp und Vulkan, auf jeder Karte
from .singing import MODELS as _SINGING_MODELS  # noqa: E402
ALL_MODELS = ALL_MODELS + _SINGING_MODELS

# Vorwahl für das bestmögliche Ergebnis (features.recommended, seit 0.5.18; Nutzer 31.10.2026: „es soll sofort
# bestmögliches Ergebniss rauskommen“): nur Gemessenes oder die Angabe des Herstellers. Schritte und CFG sind ohnehin
# die des Modells. Die Generieren-Seite setzt das beim Wechsel aufs Modell, das MCP für alles, was ein Aufruf offen
# lässt; das Studio rechnet ohnehin im Projektformat (LTX-2.5 1080p mit DFR). MiniMax H3 hat seine eigene (minimax.py).
# INT8-Attention (30.11.2026, RTX 5060 Ti, 1080p 5 s, gleicher Seed): Standard 168 statt 209 s, DFR mit Startbild 300
# statt 404 s; Gesichter, Bildaufbau, Schärfe und Unruhe gleichwertig.
_LTX25_BEST = {"size": [1920, 1088], "seconds": 5, "quality": "dfr", "int8_attention": True, "sparse_attention": "spark-attn"}
RECOMMENDED: dict[str, dict[str, Any]] = {
    # Qwen ist auf ~1,76 MP trainiert: gemessen feinere Seildrehung und Maserung bei doppelter Zeit (197 statt 98 s)
    "qwen-image-2512-nvfp4": {"size": [1328, 1328]},
    "qwen-image-2512-int8": {"size": [1328, 1328]},
    "qwen-image-2512-lightning": {"size": [1328, 1328]},
    # FLUX 3 rechnet nativ bis 4K: 1440² in 26 statt 12 s; beim Restaurieren bekam ein Gesicht mit 1 MP fremde Züge.
    # Referenzen für neue Bilder (Startbilder) mit 0,5 MP (seit 1.9.2): 1920 × 1088 mit drei Referenzen 49 statt 86 s,
    # praktisch dasselbe Bild; beim Bearbeiten, Füllen und Erweitern bleibt es bei 1 MP (jobs._txt2img)
    "flux3-klein-nvfp4": {"size": [1440, 1440], "reference_megapixels": 0.5},
    "flux3-klein-int8": {"size": [1440, 1440], "reference_megapixels": 0.5},
    # Die bf16-Fassung für Radeons hatte keine Vorwahl, ihre Referenzen gingen mit 1 MP hinein: Ein Hauptbild einer
    # Charakterkarte mit fünf Referenzen lief bei einem Tester auf der RX 9060 XT über 20 min (13.12.2026). Nur die
    # Referenzgröße; das Format bleibt, bis es auf einer Radeon gemessen ist.
    "flux3-klein-bf16": {"reference_megapixels": 0.5},
    # Krea 2 und MOSS-Image laut Hersteller 1 bis 2 MP; Krea 2 gemessen 1408² in 37 statt 20 s
    "krea2-turbo-nvfp4": {"size": [1408, 1408]},
    "krea2-turbo-int8": {"size": [1408, 1408]},
    "moss-image-sft-int8": {"size": [1408, 1408]},
    "kromoss-int8": {"size": [1024, 1024]},  # mit 1024 Pixeln trainiert
    "kromoss-bf16": {"size": [1024, 1024]},
    # Jeveration kennt nur 512²; acht Entwürfe (die Höchstzahl) in gut zwei Sekunden, dann einen fertigstellen
    "jeveration": {"size": [512, 512], "batch_size": 8},
    # HiDream-O1 ist auf rund 4 MP trainiert, darunter laut Hersteller deutlich schlechter
    "hidream-o1-dev-fp8": {"size": [2048, 2048]},
    "hidream-o1-fp8": {"size": [2048, 2048]},
    # LTX-2.5: 1080p mit DFR, gemessen Gesicht und Stoff über den ganzen Clip scharf (5 s: rund 107 statt 81 s)
    "ltx25-distilled-nvfp4": _LTX25_BEST,
    "ltx25-distilled-int8": _LTX25_BEST,
    "ltx25-distilled-w4a8": _LTX25_BEST,
    # Wan 2.2 A14B: 720p mit INT8-Attention (5 s rund 5 min), danach ×2 hochskalieren; 960 × 544 verlor die schwierige Bewegung
    "wan22-i2v-a14b": {"size": [1280, 720], "seconds": 5, "int8_attention": True},
    "wan22-t2v-a14b": {"size": [1280, 720], "seconds": 5, "int8_attention": True},
    "wan22-i2v-a14b-fp16": {"size": [1280, 720], "seconds": 5, "int8_attention": True},
    "wan22-t2v-a14b-fp16": {"size": [1280, 720], "seconds": 5, "int8_attention": True},
    "wan22-rapid-mega-v12": {"size": [1280, 720], "seconds": 5, "int8_attention": True},
    "wan22-rapid-mega-v12-nsfw": {"size": [1280, 720], "seconds": 5, "int8_attention": True},
    # Stable Audio 3: Musik 30–120 s, gemessen 60 s in rund 10 s; Stable Audio Open: kurze Effekte 3–8 s
    "stable-audio-3-medium": {"seconds": 60},
    "stable-audio-open-1.0": {"seconds": 6},
}
for _m in ALL_MODELS:
    if _m["id"] in RECOMMENDED:
        _m["features"] = {**(_m.get("features") or {}), "recommended": RECOMMENDED[_m["id"]]}

KIND_LABELS = {"image": "Bild", "audio": "Audio", "speech": "Sprache", "video": "Video", "3d": "3D",
               "controlnet": "ControlNet", "upscale": "Hochskalieren", "interpolate": "Zwischenbilder",
               "video_upscale": "Video hochskalieren", "talking_photo": "Sprechendes Foto", "singing": "Gesang"}


# Empfehlung nach Grafikkarte (registry.gpu_advice). RTX 50 rechnet NVFP4 in Hardware;
# ältere Karten entpacken es Schicht für Schicht und sind deutlich langsamer — dort
# INT8-Fassungen, die ab RTX 20 nativ laufen.
# LTX-2.5 ist das empfohlene Videomodell (Nutzerwunsch 24.10.2026).
_SOUND_GOOD = ["stable-audio-3-medium", "stable-audio-open-1.0", "qwen3-tts-1.7b", "chatterbox-multilingual-v3"]
RECOMMENDED_FP4 = ["qwen-image-2512-nvfp4", "flux3-klein-nvfp4", "krea2-turbo-nvfp4", "moss-image-sft-int8",
                   "ltx25-distilled-nvfp4", "longcat-avatar-1.6-int8", "seedvr2-7b-nvfp4", "talkinghead-ampixa",
                   "soulx-singer-svc", *_SOUND_GOOD]
RECOMMENDED_OLDER = ["qwen-image-2512-int8", "flux3-klein-int8", "krea2-turbo-int8", "moss-image-sft-int8",
                     "z-image-int8", "ltx25-distilled-int8", "longcat-avatar-1.6-int8", "seedvr2-7b-int8",
                     "talkinghead-ampixa", "soulx-singer-svc", *_SOUND_GOOD]
# W4A8 statt INT8 (seit 1.8.0) auf RTX 30/40 (ab compute capability 8.0, ohne FP4), wenn die INT8-Fassung nicht in den
# Grafikspeicher passt (registry._w4a8_swap): 4-Bit-Gewichte, gerechnet mit denselben INT8-Kernen. Gemessen auf der RTX
# 5060 Ti: LTX-2.5 W4A8 so schnell wie NVFP4 (720p 60 statt 62 s, 1080p 170 statt 172 s), gleichwertiges Bild; laut
# neuregex auf einer auf 16 GB begrenzten L40S 70 statt 232 s mit den INT8-Dateien. RTX 20 entpackt W4A8 je Schicht.
W4A8_TWINS = {"ltx25-distilled-int8": "ltx25-distilled-w4a8"}
# Radeon RX 9000 (RDNA4) ab 16 GB: FP8 in Hardware, bf16 wo es kein FP8 gibt (siehe „Fassungen für AMD Radeon“).
# Z-Image in bf16 (12,3 GB) statt INT8; LTX-2.5 gibt es offiziell nur in bf16 (42 GB), INT8 und NVFP4 -- INT8 bleibt.
RECOMMENDED_AMD_RDNA4 = ["qwen-image-2512-fp8", "flux3-klein-bf16", "krea2-turbo-fp8", "moss-image-sft-bf16",
                         "z-image", "ltx25-distilled-int8", "seedvr2-7b-fp8", "talkinghead-ampixa",
                         "soulx-singer-svc", *_SOUND_GOOD]

# Rangfolge der Modellfamilien je Zweck, die gemessen beste zuerst, dahinter die Fassungen für die Vulkan-Engine (seit
# 1.9.16 eine Liste für alle, die selbst wählen: aktives Modell, neue Szenen, beide Assistenten; bis dahin hatte jede
# Stelle ihre eigene, und auf Vulkan-Karten kam im Studio Wan 2.1 ohne Ton statt LTX-2.5). Was auf der Karte nicht
# rechnet, überspringt registry.best_model; die Oberfläche bekommt den Rang je Modell mit (ModelInfo.rank).
PREFERRED: dict[str, tuple[str, ...]] = {
    "image": ("qwenimage", "flux3", "krea2", "moss_image", "flux3_gguf", "flux2_klein", "zimage_turbo", "sdxl"),
    "start_images": ("flux3", "flux3_gguf", "flux2_klein", "qwenimage", "krea2", "moss_image", "zimage_turbo"),
    "video": ("ltx25", "ltx25_gguf", "wan22", "wan22_gguf", "wan"),
    "speaking": ("longcat_avatar", "ltx25"),  # jemand im Bild spricht eine Aufnahme (seit 1.12.0)
    "music": ("stable_audio3", "stable_audio"),
    "sfx": ("stable_audio", "stable_audio3"),
    "speech": ("qwen3_tts", "chatterbox"),
    "3d": ("trellis2", "triposg"),
    "photo": ("seedvr2",),
}
PURPOSE_KIND = {"image": "image", "start_images": "image", "video": "video", "speaking": "video", "music": "audio",
                "sfx": "audio", "speech": "speech", "3d": "3d", "photo": "upscale"}
# Zweck, nach dem das aktive Modell einer Kategorie fällt, solange niemand eins gewählt hat (Ton ohne Länge: Geräusch)
ACTIVE_PURPOSE = {"image": "image", "video": "video", "audio": "sfx", "speech": "speech", "3d": "3d", "upscale": "photo"}
# Nie von selbst: Entwurfs- und Base-Fassungen
DRAFT_ONLY = ("qwen-image-2512-lightning", "flux3-klein-base")
# Nur für einen Zweck gemacht: das kleine Geräuschmodell macht keine Musik (Familie stable_audio wie Stable Audio Open)
NOT_AUTO_FOR: dict[str, tuple[str, ...]] = {"music": ("stable-audio-3-small-sfx-gguf",)}
# Rechnet ein typischer Auftrag hier länger als das (Sekunden, hardware.estimates), geht das nächste Modell der Rangfolge
# vor: Qwen-Image INT8 läge auf einer RX 7600 mit 8 GB bei rund 20 min je Bild, FLUX.2 Klein über Vulkan bei einer Minute.
CEILING_S = {"video": 1800, "image": 600, "start_images": 300, "music": 600, "sfx": 300, "speech": 300}

# Karten ohne CUDA und ROCm (aeltere Radeons RX 5000/Vega/Polaris, Intel; GitHub-Issue #3, registry._no_rocm_advice).
# Seit 0.5.35 rechnen Bilder (SDXL) und Videos (Wan 2.1 1.3B) ueber die Vulkan-Engine (sdcpp.py); DirectML (0.5.33,
# 0.5.34) ist raus: auf einer echten RX 5700 XT 6 min je Pony-Bild 1344 x 768 mit zweitem Durchgang, Video gar nicht.
# Gemessen auf der RTX 5060 Ti mit dem Budget einer 8-GB-Karte und ohne ihre Matrix-Einheiten, wie eine RX 5700 XT
# (notizen/gpu.md). Wert: Hinweis unter der Modellwahl (DE, EN).
_VK_SDXL = ("Läuft über Vulkan (stable-diffusion.cpp). Auf einer Vergleichskarte ohne Matrix-Einheiten: 1024 × 1024 "
            "mit 28 Schritten in rund 1 min; langsamere Karten brauchen länger.",
            "Runs through Vulkan (stable-diffusion.cpp). On a comparison card without matrix units: 1024 × 1024 "
            "with 28 steps in about 1 min; slower cards take longer.")
# RealVisXL rechnet vorgewählt 50 Schritte (mit 28 war 1 von 6 Händen verformt, 23.12.2026)
_VK_REALVIS = ("Läuft über Vulkan (stable-diffusion.cpp). Die vorgewählten 50 Schritte dauern fast doppelt so lange wie die 28 "
               "der anderen SDXL-Modelle; für Entwürfe reichen 28.",
               "Runs through Vulkan (stable-diffusion.cpp). The preselected 50 steps take almost twice as long as the 28 of "
               "the other SDXL models; 28 are enough for drafts.")
VULKAN_GOOD: dict[str, tuple[str, str]] = {
    "juggernaut-xl-v9": _VK_SDXL, "sdxl-base": _VK_SDXL, "illustrious-xl": _VK_SDXL, "pony-v6-xl": _VK_SDXL,
    "noobai-xl-v1.1": _VK_SDXL, "realvisxl-v5": _VK_REALVIS,
}
# Vorwahl auf diesen Karten (Nutzer 22.11.: „erstelle recomended settings und modell vorauswahl für vulkan karten“, „in
# generieren und studio“): features.recommended und default_frames (Generieren setzt sie beim Modellwechsel, Studio und
# MCP bekommen sie vom Server). Formate, die in 8 GB passen und in vertretbarer Zeit fertig werden: SDXL 1024², Wan 2 s.
VULKAN_RECOMMENDED: dict[str, dict[str, Any]] = {
    **{m: {"size": [1024, 1024]} for m in VULKAN_GOOD},
    "wan21-t2v-1.3b": {"size": [832, 480], "frames": 33},
    "wan21-vace-1.3b": {"size": [832, 480], "frames": 33},
    "flux2-klein-4b-gguf": {"size": [1024, 1024]},
    "zimage-turbo-gguf": {"size": [1024, 1024]},
    "flux3-klein-gguf": {"size": [1024, 1024]},
    "wan22-ti2v-5b-gguf": {"size": [832, 480], "frames": 49},
    "ltx25-distilled-gguf": {"size": [832, 480], "frames": 49},
}
# Ab so viel Grafikspeicher (GB) die größere Vorwahl über die Vulkan-Engine (seit 1.9.15, GitHub-Issue #10: Arc Pro B70 mit
# 32 GB; Nutzer 22.12.2026: „vor allem quallität und länge ist interesant“). Bis dahin bekam jede Karte die Vorwahl für 8 GB.
VULKAN_LARGE: dict[str, tuple[float, dict[str, Any]]] = {
    "ltx25-distilled-gguf": (15.0, {"size": [1280, 704], "frames": 121}),
}
# Modelle über die Vulkan-Engine, die viel Arbeitsspeicher brauchen: auf Rechnern mit weniger (GB) nicht vorgeschlagen.
# LTX-2.5 hielt mit RX-580-Grenzen 25,2 GB (Diffusionsmodell, Text-Encoder und VAE liegen im Arbeitsspeicher).
VULKAN_MIN_RAM_GB: dict[str, int] = {"ltx25-distilled-gguf": 32}
# Die GGUF-Modelle für diese Karten (VULKAN_IMAGE_MODELS, VULKAN_VIDEO_MODELS): Hinweis unter der Modellwahl (DE, EN) und
# ob sie vorgeschlagen werden. FLUX 3 nicht: mit Referenzbild rund 4 min auf der Vergleichskarte, auf einer RX 580 grob
# eine Viertelstunde; „Person aus einem Foto“ nimmt deshalb FLUX.2 Klein 4B. Gemessen wie oben, zusätzlich ohne FP16.
VULKAN_SDCPP_ADVICE: dict[str, tuple[str, str, bool]] = {
    "flux2-klein-4b-gguf": (
        "Läuft über Vulkan (stable-diffusion.cpp). Auf einer Vergleichskarte ohne Matrix-Einheiten und FP16: "
        "1024 × 1024 in 20 s, mit Referenzbild in 38 s; langsamere Karten brauchen länger.",
        "Runs through Vulkan (stable-diffusion.cpp). On a comparison card without matrix units and FP16: "
        "1024 × 1024 in 20 s, with a reference image in 38 s; slower cards take longer.", True),
    "zimage-turbo-gguf": (
        "Läuft über Vulkan (stable-diffusion.cpp). Auf einer Vergleichskarte ohne Matrix-Einheiten und FP16: "
        "1024 × 1024 in 59 s; langsamere Karten brauchen länger.",
        "Runs through Vulkan (stable-diffusion.cpp). On a comparison card without matrix units and FP16: "
        "1024 × 1024 in 59 s; slower cards take longer.", True),
    "flux3-klein-gguf": (
        "Langsam auf dieser Karte. Läuft über Vulkan (stable-diffusion.cpp): auf einer Vergleichskarte ohne "
        "Matrix-Einheiten und FP16 1024 × 1024 in 91 s, mit Referenzbild in 4 min; langsamere Karten brauchen länger. "
        "Schneller: FLUX.2 Klein 4B (Vulkan).",
        "Slow on this card. Runs through Vulkan (stable-diffusion.cpp): on a comparison card without matrix units and "
        "FP16, 1024 × 1024 in 91 s, with a reference image in 4 min; slower cards take longer. Faster: FLUX.2 Klein 4B "
        "(Vulkan).", False),
    "wan22-ti2v-5b-gguf": (
        "Langsam auf dieser Karte. Läuft über die Vulkan-Engine (stable-diffusion.cpp) und nimmt ein Startbild: 2 s "
        "Video in 832 × 480 in rund 10 min auf einer Vergleichskarte ohne Matrix-Einheiten und FP16; langsamere "
        "Karten brauchen länger.",
        "Slow on this card. Runs through the Vulkan engine (stable-diffusion.cpp) and takes a start image: 2 s of video "
        "at 832 × 480 in about 10 min on a comparison card without matrix units and FP16; slower cards take longer.",
        True),
    "ltx25-distilled-gguf": (
        "Video mit Ton über die Vulkan-Engine (stable-diffusion.cpp), mit Startbild oder aus Text: 2 s in 832 × 480 in "
        "rund 2½ min auf einer Vergleichskarte ohne Matrix-Einheiten und FP16; langsamere Karten brauchen länger. Braucht "
        "rund 26 GB Arbeitsspeicher.",
        "Video with sound through the Vulkan engine (stable-diffusion.cpp), from a start image or text: 2 s at "
        "832 × 480 in about 2½ min on a comparison card without matrix units and FP16; slower cards take longer. Needs "
        "about 26 GB of system RAM.", True),
}
# Ab so viel Grafikspeicher (GB) anderer Hinweis, und das Modell gehört zu den empfohlenen (seit 1.9.16): FLUX 3 hält Figuren
# mit Referenzbildern besser als die 4B-Fassung. Diese Karten rechnen FP16 und müssen nichts auslagern; geschätzt sind auf
# einer Arc Pro B70 rund 70 s, auf einer A770 rund 80 s je Bild in 1024 × 1024 (hardware.VULKAN_REF).
VULKAN_ADVICE_LARGE: dict[str, tuple[float, str, str]] = {
    "flux3-klein-gguf": (
        15.0,
        "Läuft über Vulkan (stable-diffusion.cpp) und hält Figuren mit Referenzbildern am besten. Auf einer Vergleichskarte "
        "ohne Matrix-Einheiten und FP16 1024 × 1024 in 91 s, mit Referenzbild in 4 min. Schneller: FLUX.2 Klein 4B (Vulkan).",
        "Runs through Vulkan (stable-diffusion.cpp) and keeps characters best with reference images. On a comparison card "
        "without matrix units and FP16, 1024 × 1024 in 91 s, with a reference image in 4 min. Faster: FLUX.2 Klein 4B "
        "(Vulkan)."),
}

# Repos, deren Lizenz auf Hugging Face erst angenommen werden muss (Stand 26.10.2026, alle mit Sofortfreigabe).
# registry prüft je Repo, ob der hinterlegte Token Zugriff hat; die Oberfläche verlinkt die Anleitung.
GATED_REPOS = {
    "black-forest-labs/flux-3-image-klein-comfy",
    "Lightricks/LTX-2.5",
    "Lightricks/LTX-2.5-22b-IC-LoRA-Pixel-Spatial-Upscaler",
    "Lightricks/LTX-2.5-22b-IC-LoRA-Layout-To-Render",
    "Lightricks/LTX-2.5-22b-LoRA-Cinemagraph",
    "Lightricks/LTX-2.5-22b-LoRA-Slow-Motion-Control",
    "elix3r/gemma4-12b-with-proj-ltx-2.5-GGUF",  # Text-Encoder für LTX-2.5 über Vulkan (seit 1.5.0)
}
# Bebilderte Anleitung (Konto, Lizenz annehmen, Token) im öffentlichen Repo.
HF_GUIDE_URL = {"de": "https://github.com/Mantux775/NVAI-open/blob/main/docs/de/HUGGINGFACE.md",
                "en": "https://github.com/Mantux775/NVAI-open/blob/main/docs/HUGGINGFACE.md"}
