"""Lizenzen der mitgeladenen Teile (seit 1.8.3): Text-Encoder, VAEs, Vocoder und LoRAs, die nicht vom Hersteller des
Modells stammen und eine eigene Lizenz haben. Für den kommerziellen Einsatz zählt jede davon, nicht nur die des
Modells (Wunsch eines Testers aus der kommerziellen Produktion: „Model catalog information covering commercial usage
and third-party component licenses“).

Geprüft am 6.12.2026 an den Original-Repos (Hugging-Face-API, Feld license, dazu die verlinkte Lizenz): Gemma 3 und
T5Gemma „gemma“ (Gemma Terms of Use), Gemma 4 apache-2.0, Qwen2.5-VL/Qwen3-VL/Qwen3/Qwen3.5 apache-2.0, UMT5-XXL,
T5 v1.1 XXL und T5 Base apache-2.0, OpenCLIP ViT-H MIT (OpenAI CLIP: MIT laut GitHub, auf Hugging Face ohne Angabe),
HunyuanVideo tencent-hunyuan-community, MMAudio cc-by-nc-4.0, BigVGAN MIT, FLUX.1 [schnell] apache-2.0, FLUX.2 [klein] 4B
apache-2.0, Wan 2.2 und Wan2.2-Lightning apache-2.0. Teile ohne Regel gelten als Teil des Modells (dessen Lizenz).
"""
from __future__ import annotations

import re
from typing import Any

from .i18n import t

GEMMA_URL = "https://ai.google.dev/gemma/terms"
TENCENT_URL = "https://huggingface.co/tencent/HunyuanVideo/blob/main/LICENSE"


def _gemma_note() -> str:
    return t("kommerziell erlaubt; Googles Verbotsliste (Prohibited Use Policy) gilt und ist an eigene Nutzer "
             "weiterzugeben",
             "commercial use allowed; Google's Prohibited Use Policy applies and has to be passed on to your users")


def _tencent_note() -> str:
    return t("gilt nicht in der EU, in Großbritannien und Südkorea; sonst kommerziell erlaubt (ab 100 Mio. "
             "monatlichen Nutzern eigene Lizenz von Tencent)",
             "not valid in the EU, the UK and South Korea; elsewhere commercial use is allowed (above 100 million "
             "monthly users a separate license from Tencent)")


# (Muster auf den Dateinamen, Art, Name, Lizenz, kommerziell, Link, Hinweis). kommerziell: True, False oder "region"
# (nur in bestimmten Ländern). Die Reihenfolge zählt: das erste passende Muster gewinnt.
_RULES: list[tuple[str, str, Any, str, Any, str, Any]] = [
    (r"^gemma_3_12B", "text_encoder", "Gemma 3 12B (Google)", "Gemma Terms of Use", True, GEMMA_URL, _gemma_note),
    (r"^t5gemma", "text_encoder", "T5Gemma (Google)", "Gemma Terms of Use", True, GEMMA_URL, _gemma_note),
    (r"^gemma4-12b", "text_encoder", lambda: t("Gemma 4 12B (Google), mit LTX-Projektion", "Gemma 4 12B (Google), with LTX projection"), "Apache-2.0", True,
     "https://ai.google.dev/gemma/docs/gemma_4_license", None),
    (r"^qwen_2\.5_vl_7b", "text_encoder", "Qwen2.5-VL 7B (Alibaba)", "Apache-2.0", True,
     "https://huggingface.co/Qwen/Qwen2.5-VL-7B-Instruct", None),
    (r"^(qwen3vl_4b|Qwen3VL-4B)", "text_encoder", "Qwen3-VL 4B (Alibaba)", "Apache-2.0", True,
     "https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct", None),
    (r"^qwen3vl_8b", "text_encoder", "Qwen3-VL 8B (Alibaba)", "Apache-2.0", True,
     "https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct", None),
    (r"^qwen3vl_32b", "text_encoder", "Qwen3-VL 32B (Alibaba)", "Apache-2.0", True,
     "https://huggingface.co/Qwen/Qwen3-VL-32B-Instruct", None),
    (r"^qwen3\.5_9b", "text_encoder", "Qwen3.5 9B (Alibaba)", "Apache-2.0", True,
     "https://huggingface.co/Qwen/Qwen3.5-9B", None),
    (r"^(qwen_3_4b|Qwen3-4B)", "text_encoder", "Qwen3 4B (Alibaba)", "Apache-2.0", True,
     "https://huggingface.co/Qwen/Qwen3-4B", None),
    (r"^umt5", "text_encoder", "UMT5-XXL (Google)", "Apache-2.0", True, "https://huggingface.co/google/umt5-xxl", None),
    (r"^t5xxl", "text_encoder", "T5 v1.1 XXL (Google)", "Apache-2.0", True,
     "https://huggingface.co/google/t5-v1_1-xxl", None),
    (r"^clip_l\.", "text_encoder", "CLIP ViT-L/14 (OpenAI)", "MIT", True, "https://github.com/openai/CLIP", None),
    (r"^clip_vision_h", "clip_vision", "OpenCLIP ViT-H/14 (LAION)", "MIT", True,
     "https://huggingface.co/laion/CLIP-ViT-H-14-laion2B-s32B-b79K", None),
    (r"^hunyuan_video_vae", "vae", lambda: t("HunyuanVideo-VAE (Tencent)", "HunyuanVideo VAE (Tencent)"), "Tencent Hunyuan Community License", "region",
     TENCENT_URL, _tencent_note),
    (r"^v1-44\.pth$", "audio_vae", lambda: t("MMAudio-VAE (Ton)", "MMAudio VAE (sound)"), "CC BY-NC 4.0", False,
     "https://huggingface.co/hkchengrex/MMAudio", lambda: t("nicht kommerziell", "non-commercial")),
    (r"^bigvgan_generator", "vocoder", "BigVGAN v2 (NVIDIA)", "MIT", True,
     "https://huggingface.co/nvidia/bigvgan_v2_44khz_128band_512x", None),
    (r"^(ae\.safetensors|flux1_vae)", "vae", lambda: t("FLUX.1-VAE (Black Forest Labs, aus FLUX.1 [schnell])", "FLUX.1 VAE (Black Forest Labs, from FLUX.1 [schnell])"), "Apache-2.0", True,
     "https://huggingface.co/black-forest-labs/FLUX.1-schnell", None),
    (r"^flux2-vae\.safetensors", "vae", lambda: t("FLUX.2-VAE (Black Forest Labs, wie in FLUX.2 [klein] 4B)", "FLUX.2 VAE (Black Forest Labs, as in FLUX.2 [klein] 4B)"), "Apache-2.0", True,
     "https://huggingface.co/black-forest-labs/FLUX.2-klein-4b-fp8", None),
    (r"^qwen_image_vae", "vae", lambda: t("Qwen-Image-VAE (Alibaba)", "Qwen-Image VAE (Alibaba)"), "Apache-2.0", True,
     "https://huggingface.co/Qwen/Qwen-Image", None),
    (r"^(wan_2\.1_vae|wan2\.2_vae)", "vae", lambda: t("Wan-VAE (Alibaba)", "Wan VAE (Alibaba)"), "Apache-2.0", True,
     "https://huggingface.co/Wan-AI/Wan2.2-T2V-A14B", None),
    (r"^wan2\.2_.*lightx2v.*lora", "lora", "Wan 2.2 Lightning (LightX2V)", "Apache-2.0", True,
     "https://huggingface.co/lightx2v/Wan2.2-Lightning", None),
    # Geprüft: NVIDIAs Modellkarte nennt die MiniMax H3 Community License und eingerechnete Teile von
    # LightX2V und LMS Sharp mit eigenen Lizenzen („not covered by a single blanket license“)
    (r"^open_h3_regenerate_2k", "lora", "Open-H3-Regenerate-2K (NVIDIA)", "MiniMax H3 Community License + LightX2V + LMS Sharp",
     False, "https://huggingface.co/Efficient-Large-Model/Open-H3-Regenerate-2K",
     lambda: t("Ableger von MiniMax H3; enthält Teile von LightX2V und LMS Sharp mit eigenen Lizenzen",
               "a derivative of MiniMax H3; contains parts by LightX2V and LMS Sharp under licenses of their own")),
    (r"^minimax_h3_latent_upscaler", "upscaler", lambda: t("Latent-Upscaler für MiniMax H3 (LBH-123-AI)",
                                                          "latent upscaler for MiniMax H3 (LBH-123-AI)"), "Apache-2.0", True,
     "https://huggingface.co/LBH-123-AI/Minimax_h3_latent_Upscaler", None),
    (r"^mel-band-roformer", "separator", "Mel-Band RoFormer (Kimberley Jensen)", "MIT", True,
     "https://huggingface.co/KimberleyJSN/melbandroformer", None),
]
_COMPILED = [(re.compile(r[0], re.I), r[1:]) for r in _RULES]

_PART = {"text_encoder": lambda: t("Text-Encoder", "text encoder"), "vae": lambda: "VAE",
         "audio_vae": lambda: t("Ton-VAE", "audio VAE"), "vocoder": lambda: "Vocoder", "lora": lambda: "LoRA",
         "clip_vision": lambda: t("Bild-Encoder", "image encoder"), "upscaler": lambda: "Upscaler",
         "separator": lambda: t("Trennmodell", "separation model")}


def _norm(lic: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (lic or "").lower())


def _file_name(f: dict[str, Any]) -> str:
    return str(f.get("file") or "").split("/")[-1]


def for_entry(entry: dict[str, Any]) -> list[dict[str, Any]]:
    """Die Teile eines Katalogeintrags mit eigener Herkunft: je Teil Art, Name, Lizenz, kommerziell (True, False,
    "region"), Link, Hinweis, optional (Name des Zusatzes, z. B. "lightning") und differs (Lizenz weicht von der des
    Modells ab). Ein Teil, das mehrere Dateien belegt, steht einmal da."""
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    own = _norm(entry.get("license", ""))
    for f in entry.get("files") or []:
        name = _file_name(f)
        for rx, (part, label, lic, commercial, url, note) in _COMPILED:
            if not rx.search(name):
                continue
            if rx.pattern in seen:
                break
            seen.add(rx.pattern)
            part_label = _PART.get(part)
            item: dict[str, Any] = {
                "part": part, "part_label": part_label() if part_label else part,
                "name": label() if callable(label) else label, "license": lic,
                "commercial": commercial, "url": url, "differs": _norm(lic) not in own,
            }
            if note:
                item["note"] = note()
            if f.get("optional"):
                item["optional"] = f["optional"]
            out.append(item)
            break
    return out


def notable(c: dict[str, Any]) -> bool:
    """Ein Teil, das man sehen muss: andere Lizenz als das Modell, oder nicht überall kommerziell (auch wenn die
    Lizenzzeile des Modells es schon nennt, etwa „MIT (VAE: Tencent …)“)."""
    return bool(c["differs"]) or c["commercial"] is not True


def differing(entry: dict[str, Any]) -> list[dict[str, Any]]:
    """Nur die Teile, die man sehen muss (für kurze Listen)."""
    return [c for c in for_entry(entry) if notable(c)]


def summary(entry: dict[str, Any]) -> str:
    """Eine Zeile für Agenten: „Text-Encoder Gemma 3 12B (Google): Gemma Terms of Use; …“, leer ohne abweichende Teile."""
    parts = []
    for c in differing(entry):
        s = f"{c['part_label']} {c['name']}: {c['license']}"
        if c.get("optional"):
            s += t(f" (nur mit dem Zusatz {c['optional']})", f" (only with the add-on {c['optional']})")
        parts.append(s)
    return "; ".join(parts)
