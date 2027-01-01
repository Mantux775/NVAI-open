"""Workflow-Builder: uebersetzt einfache Parameter in ComfyUI-API-Graphen.

Alle verwendeten Nodes wurden gegen /object_info der lokalen ComfyUI-Installation
geprueft. Ein Builder pro `workflow`-Schluessel aus catalog.py.
"""
from __future__ import annotations

import math
import random
import re
from pathlib import Path
from typing import Any

from . import resume
from .i18n import t

Graph = dict[str, Any]

# Defaults je Workflow-Typ. Werden von expliziten Nutzerangaben ueberschrieben.
DEFAULTS: dict[str, dict[str, Any]] = {
    "sdxl":       {"steps": 28, "cfg": 6.5, "sampler": "dpmpp_2m", "scheduler": "karras"},
    "flux":       {"steps": 4,  "cfg": 1.0, "sampler": "euler",    "scheduler": "simple"},
    "flux-dev":   {"steps": 22, "cfg": 3.5, "sampler": "euler",    "scheduler": "simple"},
    "chroma":     {"steps": 26, "cfg": 4.0, "sampler": "euler",    "scheduler": "beta"},
    # Werte aus ComfyUIs LongCat-Template; guidance ist zusaetzlich (FluxGuidance).
    "longcat":    {"steps": 20, "cfg": 4.0, "sampler": "euler",    "scheduler": "simple",
                   "guidance": 4.0},
    # Z-Image: Werte aus dem Template image_z_image.json (Note dort: 30-50 Schritte, cfg 3-5).
    "zimage":     {"steps": 25, "cfg": 4.0, "sampler": "res_multistep", "scheduler": "simple",
                   "shift": 3.0},
    # Qwen-Image 2512: Werte aus dem Template image_qwen_Image_2512.json. Die Lightning-
    # LoRA destilliert auf 8 Schritte bei cfg 1 -- der negative Prompt wirkt dort nicht.
    "qwen_image": {"steps": 50, "cfg": 4.0, "sampler": "euler",    "scheduler": "simple",
                   "shift": 3.1},
    # Jeveration (seit 1.2.0, eigener Worker, kein ComfyUI-Graph): ein Vorwärtslauf statt Schritten
    "jeveration": {"steps": 1, "cfg": 1.0, "sampler": "", "scheduler": ""},
    "qwen_image_lightning": {"steps": 8, "cfg": 1.0, "sampler": "euler", "scheduler": "simple",
                             "shift": 3.1},
    # Qwen-Image 2.1: Werte aus ComfyUIs Vorlagen image_qwen_image_2_1_{t2i,image_edit}.json
    # (Qwens Diffusers-Pipeline: 40 Schritte, true_cfg 1). Shift steckt im Modell.
    "qwen_image21": {"steps": 25, "cfg": 1.0, "sampler": "euler", "scheduler": "simple"},
    # FLUX 3 Image Klein: Werte aus den Vorlagen image_flux3_klein_*.json und der
    # Modellkarte. Die destillierte Fassung ist eine Flow-Map ohne Guidance (cfg 1,
    # negativer Prompt wirkungslos), die Base-Fassung braucht CFG 3.5 -- BFLs
    # Referenzcode nimmt 4.0. Shift steckt in den Modell-Metadaten, kein eigener Node.
    "flux3_klein": {"steps": 16, "cfg": 1.0, "sampler": "euler", "scheduler": "simple"},
    "flux3_klein_base": {"steps": 50, "cfg": 3.5, "sampler": "euler", "scheduler": "simple"},
    # Krea 2 Turbo: Werte aus ComfyUIs Vorlage image_krea2_turbo_t2i.json (destilliert, cfg 1,
    # negativer Prompt als ConditioningZeroOut, kein Shift-Knoten).
    "krea2_turbo": {"steps": 8, "cfg": 1.0, "sampler": "euler", "scheduler": "simple"},
    # MOSS-Image (OpenMOSS, 16.10.2026): Einstellung von OpenMOSS (50 Schritte, cfg 3, euler). ComfyUIs Vorlage
    # image_moss_image_t2i.json nimmt kijais schnelle Einstellung aus PR #17095 (25 Schritte, cfg 2,5, er_sde).
    # Gemessen 25.10.2026, gleiche Prompts und Seeds: Kistenseile durch Bohrungen 3 von 3 statt 2 von 3, Schrift
    # beide Male buchstabengenau; 51 statt 28 s je Bild mit 1 MP. Shift 5 steckt im Modell.
    "moss_image": {"steps": 50, "cfg": 3.0, "sampler": "euler", "scheduler": "simple"},
    # Boogu-Image 0.1: Werte aus ComfyUIs Vorlagen image_boogu_image_0_1_{turbo_t2i,edit}.json.
    # Turbo ist destilliert (4 Schritte, cfg 1, Negativ ausgenullt); Base und Edit rechnen
    # 25 Schritte mit cfg 3,5 und shift 3,16 (nur fuer die Sigmas, wie in der Vorlage).
    "boogu_turbo": {"steps": 4, "cfg": 1.0, "sampler": "lcm", "scheduler": "sgm_uniform"},
    "boogu":      {"steps": 25, "cfg": 3.5, "sampler": "dpmpp_2m", "scheduler": "simple", "shift": 3.16},
    # Qwen-Image-Edit-2511 mit der Lightning-LoRA: wie ComfyUIs Vorlage image_qwen_image_edit_2511 (Shift 3,1,
    # CFGNorm) und lora_train._edit_graph, 8 Schritte bei cfg 1
    "qwen_image_edit": {"steps": 8, "cfg": 1.0, "sampler": "euler", "scheduler": "simple", "shift": 3.1},
    # HiDream-O1: Werte aus image_hidream_o1{,_dev}.json. Pixelraum-Modell, Text-Encoder und
    # VAE stecken im Checkpoint; trainiert um 4 Megapixel (darunter deutlich schlechter).
    "hidream_o1_dev": {"steps": 28, "cfg": 1.0, "sampler": "lcm", "scheduler": "normal",
                       "noise_scale": 7.6},
    # Sampler: Die Vorlage nimmt dpmpp_2m_sde_gpu; mit der fp8-Datei zerfiel der Hintergrund
    # dabei in 32-px-Bloecke (gemessen 2026-10-21, 1728 x 2304, Seed 7). euler: sauber, 142 s.
    "hidream_o1": {"steps": 40, "cfg": 5.0, "sampler": "euler", "scheduler": "normal",
                   "noise_scale": 8.0},
    "stable_audio": {"steps": 50, "cfg": 5.0, "sampler": "dpmpp_3m_sde_gpu", "scheduler": "exponential"},
    # Wie ComfyUIs Vorlage audio_stable_audio_3_medium: destilliert, 8 Schritte, CFG 1, lcm.
    "stable_audio_3": {"steps": 8, "cfg": 1.0, "sampler": "lcm", "scheduler": "simple"},
    # audio.cpp ueber Vulkan (Karten ohne CUDA/ROCm, seit 0.5.35, audiocpp.py): Stable Audio 3 als GGUF, Vorgaben von
    # audio.cpp (8 Schritte, CFG 1); Sampler und Scheduler waehlt audio.cpp selbst
    "audiocpp_stable_audio": {"steps": 8, "cfg": 1.0, "sampler": "euler", "scheduler": "simple"},
    "wan_t2v":    {"steps": 30, "cfg": 6.0, "sampler": "uni_pc",   "scheduler": "simple", "shift": 8.0},
    "wan_vace":   {"steps": 30, "cfg": 6.0, "sampler": "uni_pc",   "scheduler": "simple", "shift": 8.0},
    "wan22_ti2v": {"steps": 30, "cfg": 5.0, "sampler": "uni_pc",   "scheduler": "simple", "shift": 8.0},
    "wan_i2v":    {"steps": 30, "cfg": 6.0, "sampler": "uni_pc",   "scheduler": "simple", "shift": 8.0},
    # Nur stable-diffusion.cpp (sdcpp.py, Karten ohne CUDA/ROCm, seit 3.12.2026): Werte aus dessen Doku, so gemessen
    "flux2_klein_sdcpp":  {"steps": 4,  "cfg": 1.0, "sampler": "euler", "scheduler": "simple"},
    "zimage_turbo_sdcpp": {"steps": 8,  "cfg": 1.0, "sampler": "euler", "scheduler": "simple"},
    "flux3_klein_sdcpp":  {"steps": 16, "cfg": 1.0, "sampler": "euler", "scheduler": "simple"},
    # Wan 2.2 TI2V: shift 8 wie die ComfyUI-Vorlage. Mit 3 verschmierten Beine und Körper in der Bewegung, mit 5 blieb
    # ein Farbfleck, mit 8 scharf (laufender Hund 832 × 480, gleicher Seed, 3.12.2026, notizen/gpu.md)
    "wan22_ti2v_sdcpp":   {"steps": 30, "cfg": 6.0, "sampler": "euler", "scheduler": "simple", "shift": 8.0},
    # LTX-2.5 destilliert über sd.cpp (seit 1.5.0): einstufig mit den Sigmas der ersten Stufe (LTX25_SIGMAS_1), cfg 1
    "ltx25_sdcpp":        {"steps": 8,  "cfg": 1.0, "sampler": "euler_ancestral", "scheduler": "simple"},
    # Wan 2.2 A14B: zwei Experten teilen sich die Schritte an "boundary". Ohne die Lightning-LoRAs (WAN22_LIGHTNING)
    # 20 Schritte mit cfg 3,5, auf 16 GB eine Stunde je Clip.
    "wan22_i2v":  {"steps": 20, "cfg": 3.5, "sampler": "euler",    "scheduler": "simple",
                   "shift": 8.0, "boundary": 0.5},
    "wan22_t2v":  {"steps": 20, "cfg": 3.5, "sampler": "euler",    "scheduler": "simple",
                   "shift": 8.0, "boundary": 0.5},
    # Wan 2.2 Rapid AIO Mega von Phr00t (seit 1.2.3): Beschleuniger eingemischt, 4 Schritte, cfg 1, Shift 8 aus dem
    # Mega-Ablauf der Modellkarte. Die Karte empfiehlt für v12 dpmpp_sde/beta (zwei Modellaufrufe je Schritt), bis v11
    # euler_a/beta. Gemessen 30.11.2026 (RTX 5060 Ti, 720p, 81 Bilder, INT8, gleicher Seed): dpmpp_sde 849 s,
    # euler_ancestral 442 s, beide ein anatomisch richtiges Rad in voller Auflösung
    "wan22_aio_mega": {"steps": 4, "cfg": 1.0, "sampler": "euler_ancestral", "scheduler": "beta", "shift": 8.0},
    # HunyuanVideo 1.5 bringt shift 7.0 selbst mit -- kein ModelSamplingSD3 noetig.
    # Beide Katalogeintraege sind CFG-destilliert: cfg 1.0, negativer Prompt wirkungslos.
    "hunyuan15_t2v": {"steps": 30, "cfg": 1.0, "sampler": "euler", "scheduler": "simple"},
    "hunyuan15_i2v": {"steps": 30, "cfg": 1.0, "sampler": "euler", "scheduler": "simple"},
    "ltxv_t2v":   {"steps": 30, "cfg": 3.0, "sampler": "euler",    "scheduler": "simple"},
    # LTX-2.5 (destilliert): Werte aus video_ltx2_5_{t2v,i2v}.json. Zwei Stufen mit festen
    # Sigmas statt Schritten, cfg 1 fuer Bild und Ton, euler_ancestral.
    "ltx25":      {"steps": 8, "cfg": 1.0, "sampler": "euler_ancestral", "scheduler": "simple"},
    # LTX-2.3: Vorlagen video_ltx2_3_{t2v,i2v}.json -- dev-Checkpoint plus destillierte LoRA
    # (Staerke 0,5), dieselben zwei Stufen mit festen Sigmas wie LTX-2.5, aber euler.
    "ltx23":      {"steps": 8, "cfg": 1.0, "sampler": "euler", "scheduler": "simple"},
    # Kandinsky 5.0 Lite: Vorlagen video_kandinsky5_{t2v,i2v}.json (50 Schritte, cfg 5,
    # shift 5). Die destillierte Fassung laut Modellkarte 16 Schritte, CFG-destilliert.
    "kandinsky5_t2v": {"steps": 50, "cfg": 5.0, "sampler": "euler_ancestral", "scheduler": "beta",
                       "shift": 5.0},
    "kandinsky5_t2v_distilled": {"steps": 16, "cfg": 1.0, "sampler": "euler_ancestral",
                                 "scheduler": "beta", "shift": 5.0},
    "kandinsky5_i2v": {"steps": 50, "cfg": 5.0, "sampler": "euler_ancestral", "scheduler": "beta",
                       "shift": 5.0},
    # Mochi 1 preview: Werte aus ComfyUIs Mochi-Beispiel (30 Schritte, cfg 4.5).
    "mochi":      {"steps": 30, "cfg": 4.5, "sampler": "euler", "scheduler": "simple"},
}

# Wan 2.2 A14B mit den Lightning-LoRAs von lightx2v (seit 1.2.2, wie ComfyUIs Vorlagen mit lightx2v): 4 Schritte, zwei
# je Experte, cfg 1, shift 5, euler/simple. Gemessen 30.11.2026 (RTX 5060 Ti, 1280 × 720, 81 Bilder): Text zu Video 541 s,
# mit INT8-Attention 288 s, Bild zu Video 308 s; beim Turnen (ein Rad im Prompt) blieb der Körper anatomisch richtig,
# wo LTX-2.5 ihn verschmierte. 960 × 544 nur 130 s, aber die schwierige Bewegung kam dort nicht (anderes Bild bei gleichem Seed).
WAN22_LIGHTNING = {"steps": 4, "cfg": 1.0, "shift": 5.0, "sampler": "euler", "scheduler": "simple", "boundary": 0.5}

# Workflows, die zwingend ein Startbild brauchen.
I2V_WORKFLOWS = {"wan_i2v", "wan22_i2v", "hunyuan15_i2v", "kandinsky5_i2v"}  # dazu longcat (unten, aus longcat.py)
# Workflows, die ein Startbild nehmen koennen, aber nicht muessen.
OPTIONAL_START_WORKFLOWS = {"wan22_ti2v", "ltx25", "ltx23", "wan22_aio_mega"}  # dazu pan2 (unten, aus pan2.py)


def start_use(entry: dict[str, Any]) -> str | None:
    """Startbild eines Videomodells: „required“ (ohne läuft es nicht), „optional“ oder None (rechnet nur aus Text oder aus
    Referenzen). registry.features_for gibt es als features.start_image an Oberfläche und MCP weiter."""
    wf = str(entry.get("workflow") or "")
    if wf in I2V_WORKFLOWS:
        return "required"
    return "optional" if wf in OPTIONAL_START_WORKFLOWS or (entry.get("features") or {}).get("start_image") else None

DEFAULT_VIDEO_NEGATIVE = (
    "blurry, low quality, static, jpeg artifacts, watermark, text, distorted, "
    "deformed, ugly, oversaturated, jittery motion"
)

# Negativprompt aus Qwens Modellkarte zu Qwen-Image-2512 (Beispielcode, woertlich).
# Greift, wenn der Nutzer keinen eigenen angibt -- wie DEFAULT_VIDEO_NEGATIVE beim Video.
# Inhalt: niedrige Aufloesung und Qualitaet, deformierte Glieder und Finger, uebersaettigt,
# wachsern, Gesichter ohne Detail, zu glatt, KI-Look, wirre Komposition, verzerrte Schrift.
QWEN_IMAGE_NEGATIVE = (
    "低分辨率，低画质，肢体畸形，手指畸形，画面过饱和，蜡像感，人脸无细节，过度光滑，"
    "画面具有AI感。构图混乱。文字模糊，扭曲。"
)

# Negativprompt aus ComfyUIs Vorlage image_moss_image_t2i.json, dort als Empfehlung von OpenMOSS.
MOSS_IMAGE_NEGATIVE = "nsfw, worst quality, bad anatomy, watermark, jpeg artifact"

# Negativprompts, die ein Workflow einsetzt, wenn keiner angegeben ist. Fuer
# registry.features_for, damit Frontend und Claude es sehen.
DEFAULT_NEGATIVES = {"qwen_image": QWEN_IMAGE_NEGATIVE, "moss_image": MOSS_IMAGE_NEGATIVE}

# Prompt-Ausbau von MOSS-Image: Systemprompt aus ComfyUIs Vorlage image_moss_image_t2i.json, dort nach dem
# „MOSS-Image Prompt Enhancer“-Skill von OpenMOSS geschrieben. MOSS-Image ist auf Bildbeschreibungen
# trainiert; der Ausbau laeuft auf seinem eigenen Text-Encoder (jobs._moss_caption).
MOSS_ENHANCER_SYSTEM = (
    "You turn a user's image idea into one detailed caption for a text-to-image model. The model learned from "
    "captions that describe finished images, so write the caption as a description of the image itself, not as "
    "instructions.\n\n"
    "Keep the request\n"
    "- Keep everything the user specified: subjects, counts, actions, relationships, medium, style, mood, colors "
    "and anything they excluded. Never contradict or drop it.\n"
    "- Fill in what they left open with concrete visual choices: setting, composition and framing, viewpoint, "
    "lighting, materials and textures, color palette, and the artistic medium.\n"
    "- Describe only what can be seen. Leave out sounds, smells, backstory and intentions.\n"
    "- Do not invent real-world facts the user did not give, such as specific dates, prices, names or "
    "specifications.\n\n"
    "Text in the image\n"
    "- Quote every piece of visible text exactly, in double quotes. Keep the user's wording, language, spelling, "
    "capitalization, punctuation and line breaks; never translate it.\n"
    "- If the user asks for a designed image (poster, cover, menu, label, sign, infographic) without giving its "
    "text, write short, specific copy that fits instead of placeholders.\n"
    "- Describe where each text sits and how it looks: position, reading order, alignment, line breaks, relative "
    "size, font style, color and spacing.\n"
    "- Do not mention watermarks or artist signatures.\n\n"
    "Writing\n"
    "- Write in English, in plain prose: one to three paragraphs, usually 80 to 200 words, longer only when there "
    "is a lot of text to place.\n"
    "- Open with the medium and the main subject, then the setting and composition, then lighting, colors and "
    "finer details.\n"
    "- Give positions with words such as left, right, top, bottom, foreground and background. No coordinates, "
    "lists, headings, JSON or Markdown.\n"
    "- No quality keywords such as \"masterpiece\", \"best quality\", \"8k\" or \"highly detailed\", and no "
    "negative prompt.\n\n"
    "Reply with the caption only: no title, introduction, explanation or surrounding quotes.")


# Einstellungen, die ein Rechenweg fest vorgibt: Ein eigener Wert hätte keine Wirkung (seit 1.9.16; geprüft am fertigen
# Auftrag mit und ohne Angabe). Die Oberfläche zeigt solche Felder nicht (features.fixed), am
# Ergebnis steht der wirkliche Wert, und was ein Auftrag trotzdem nennt, kommt unter meta.ignored zurück.
_FIXED_ALL = ("steps", "cfg", "sampler", "scheduler", "negative_prompt")
FIXED_SETTINGS: dict[str, tuple[str, ...]] = {
    "ltx25": _FIXED_ALL, "ltx23": _FIXED_ALL, "ltx25_sdcpp": _FIXED_ALL, "kandinsky6": _FIXED_ALL,
    "minimax_h3": _FIXED_ALL[1:], "minimax_h3_ref2va": _FIXED_ALL[1:], "minimax_h3_fast": _FIXED_ALL,
    "minimax_h3_tiny_fewstep": _FIXED_ALL, "minimax_h3_image": ("negative_prompt",),
    "chroma": ("scheduler",), "wan22_aio_mega": ("scheduler",), "kandinsky5_t2v": ("scheduler",),
    "kandinsky5_t2v_distilled": ("scheduler",), "kandinsky5_i2v": ("scheduler",), "hidream_o1_dev": ("sampler",),
    "krea2_turbo": ("negative_prompt",), "boogu_turbo": ("negative_prompt",), "qwen_image_edit": ("negative_prompt",),
    "flux2_klein_sdcpp": ("sampler", "scheduler", "negative_prompt"),
    "zimage_turbo_sdcpp": ("sampler", "scheduler", "negative_prompt"),
    "flux3_klein_sdcpp": ("sampler", "scheduler", "negative_prompt"),
    "wan22_ti2v_sdcpp": ("sampler", "scheduler"),
}
# Bildmodelle, die einen Aufbau nach Vorlage nehmen (ControlNet ihrer Familie im Katalog, seit 1.11.0)
CONTROLNET_WORKFLOWS = frozenset({"qwen_image", "qwen_image_lightning"})
# Bildmodelle ohne zweiten Durchgang (hires)
NO_HIRES = frozenset({"qwen_image21", "hidream_o1", "hidream_o1_dev", "boogu", "boogu_turbo", "qwen_image_edit",
                      "minimax_h3_image", "jeveration", "flux2_klein_sdcpp", "zimage_turbo_sdcpp", "flux3_klein_sdcpp"})


def ignored_settings(workflow: str, p: dict[str, Any]) -> list[str]:
    """Angaben eines Auftrags, die dieses Modell nicht umsetzt."""
    fixed = FIXED_SETTINGS.get(workflow, ())
    out = [k for k in fixed if k != "negative_prompt" and p.get(k) not in (None, "")]
    if p.get("hires") and workflow in NO_HIRES:
        out.append("hires")
    cfg = p.get("cfg") if p.get("cfg") is not None else defaults_for(workflow)["cfg"]
    if str(p.get("negative_prompt") or "").strip() and ("negative_prompt" in fixed or float(cfg) <= 1.0):
        out.append("negative_prompt")
    return out


# Raster der Bildseiten je Videomodell, auf das der Rechenweg abrundet (seit 1.9.16 schon vor dem Lauf: Aus 1280 × 720 macht
# LTX-2.5 1280 × 704, am Clip standen aber die verlangten Zahlen)
SIZE_GRID = {"ltx25": 64, "ltx23": 64, "ltx25_sdcpp": 32, "ltxv_t2v": 32, "wan22_ti2v": 32, "wan22_ti2v_sdcpp": 32,
             "minimax_h3": 32, "minimax_h3_fast": 32, "minimax_h3_ref2va": 32, "minimax_h3_tiny_fewstep": 32}


def snap_size(value: Any, workflow: str | None) -> int:
    grid = SIZE_GRID.get(workflow or "", 16)
    return max(256, int(value) // grid * grid)


def defaults_for(workflow: str) -> dict[str, Any]:
    return DEFAULTS.get(workflow, DEFAULTS["sdxl"])


def defaults_for_entry(entry: dict[str, Any]) -> dict[str, Any]:
    """Vorgaben eines Modells: die seines Workflows; ein Bildmodell darf in features eigene steps, cfg, sampler und scheduler
    nennen (seit 1.10.0; vorher zeigte die Oberfläche sie an, gerechnet wurde mit denen des Workflows). Nur für Bilder: bei
    Wan 2.2 A14B stehen dort 4 Schritte und cfg 1, die nur mit den Lightning-LoRAs gelten."""
    d = defaults_for(str(entry.get("workflow") or ""))
    if entry.get("kind") != "image":
        return d
    own = entry.get("features") or {}
    return d | {k: own[k] for k in ("steps", "cfg", "sampler", "scheduler") if own.get(k) is not None}


def _seed(p: dict[str, Any]) -> int:
    s = p.get("seed")
    # Höchstens 2^53 - 1: Die Oberfläche liest den Seed als JavaScript-Zahl, die darüber rundet (7044001977690445456
    # wurde als ...446000 angezeigt und so auch wieder gesendet); dann ließ sich kein Ergebnis per Seed wiederholen.
    return random.randint(0, 2**53 - 1) if s is None else int(s)


def _pick(p: dict[str, Any], d: dict[str, Any], key: str) -> Any:
    """Nutzerwert, falls gesetzt -- sonst der Default des Workflows."""
    v = p.get(key)
    return d[key] if v is None else v


def _fname(f: dict[str, Any]) -> str:
    """Dateiname, wie ComfyUI ihn in models/<target>/ sieht."""
    if f.get("comfy"):  # Name im Ordner eigener Modelle (own_models); ein Server rechnet unter Linux
        from . import remote   # spät: remote hängt an weiteren Modulen

        return f["comfy"].replace("\\", "/") if remote.active() else f["comfy"]
    return f.get("as") or Path(f["file"]).name


# Fuer jobs.py, das den ControlNet-Dateinamen selbst aufloesen muss.
file_name = _fname


def _ckpt(entry: dict[str, Any]) -> str:
    return _fname(entry["files"][0])


def _file_by_target(entry: dict[str, Any], target: str, contains: str = "") -> str:
    """Erste Datei fuer diesen Zielordner. `contains` trennt mehrere Dateien im
    selben Ordner -- Wan 2.2 A14B legt z. B. beide Experten in diffusion_models."""
    for f in entry["files"]:
        if f["target"] == target and (not contains or contains in (f.get("role") or f["file"])):
            return _fname(f)
    where = f"'{target}'" + (
        t(f" mit '{contains}' im Namen", f" with '{contains}' in its name") if contains else "")
    raise ValueError(t(f"Modell {entry['id']} hat keine Datei für {where}",
                       f"Model {entry['id']} has no file for {where}"))


# ---------------------------------------------------------------- BILD

class _Ids:
    """Vergibt freie Node-IDs. Die Grundgeruste nutzen 1-9, Zusaetze fangen bei 20 an."""

    def __init__(self, start: int = 20) -> None:
        self._n = start

    def __call__(self) -> str:
        self._n += 1
        return str(self._n)


Ref = list[Any]  # Verweis auf einen Node-Ausgang, z. B. ["4", 0]


# Vorwahl je Art der Vorlage (gemessen 25.12.2026 mit zwei Skizzen): Mit 0,8 folgt das Bild jedem Strich und wirkt flach wie
# ausgeschnitten, mit 0,5 steht alles am selben Platz und hat Licht und Tiefe, mit 0,35 verrutscht das Erste
STRUCTURE_STRENGTH = {"sketch": 0.5}


def structure_strength(p: dict[str, Any]) -> float:
    """Wie streng die Vorlage gilt: angegeben oder die Vorwahl zu ihrer Art."""
    given = p.get("controlnet_strength")
    return float(given) if given is not None else STRUCTURE_STRENGTH.get(p.get("controlnet_preprocess") or "", 0.8)


def _apply_controlnet(graph: Graph, p: dict[str, Any], pos: Ref, neg: Ref,
                      vae: Ref, ids: _Ids) -> tuple[Ref, Ref]:
    """Vorlage ins Conditioning legen, damit die Form nicht frei erfunden wird.

    Der `vae`-Eingang ist laut Signatur optional, in Wahrheit aber Pflicht: ControlNets für Latents mit 16 Kanälen brauchen
    sie. Fehlt die VAE, bricht ComfyUI nicht ab, sondern loggt nur eine Warnung und liefert Matsch. Deshalb wird sie hier
    immer verdrahtet.

    jobs.py legt vorher `controlnet_file` (Dateiname im controlnet-Ordner), `controlnet_image` (Dateiname in ComfyUIs input/)
    und `controlnet_fit` ab: die Größe, in der die Vorlage ganz ins Zielformat passt. Bis 1.10.1 wurde sie beschnitten, und
    Umrisse eines großen Fotos entstanden vor dem Verkleinern (dünne Linien verschwanden dabei).
    """
    cn_file = p.get("controlnet_file")
    cn_image = p.get("controlnet_image")
    if not cn_file or not cn_image:
        return pos, neg

    loader, load_img = ids(), ids()
    graph[loader] = {"class_type": "ControlNetLoader", "inputs": {"control_net_name": cn_file}}
    graph[load_img] = {"class_type": "LoadImage", "inputs": {"image": cn_image}}
    width, height = int(p.get("width", 1024)), int(p.get("height", 1024))
    fit = p.get("controlnet_fit")
    scale = ids()
    graph[scale] = {"class_type": "ImageScale", "inputs": {
        "image": [load_img, 0], "upscale_method": "lanczos", "width": int(fit[0]) if fit else width,
        "height": int(fit[1]) if fit else height, "crop": "disabled" if fit else "center"}}
    hint: Ref = [scale, 0]

    kind = p.get("controlnet_preprocess")
    if kind == "canny":
        nid = ids()
        graph[nid] = {"class_type": "Canny", "inputs": {
            "image": hint,
            "low_threshold": float(p.get("controlnet_canny_low", 0.4)),
            "high_threshold": float(p.get("controlnet_canny_high", 0.8)),
        }}
        hint = [nid, 0]
    elif kind == "pose":
        hint = _pose_skeleton(graph, hint, ids)
    elif kind == "sketch":  # das ControlNet kennt Skizzen als helle Striche auf Schwarz
        nid = ids()
        graph[nid] = {"class_type": "ImageInvert", "inputs": {"image": hint}}
        hint = [nid, 0]

    if fit and (int(fit[0]), int(fit[1])) != (width, height):  # der Rest bleibt schwarz = ohne Vorgabe
        pad = ids()
        graph[pad] = {"class_type": "ResizeAndPadImage", "inputs": {
            "image": hint, "target_width": width, "target_height": height, "padding_color": "black",
            "interpolation": "bicubic"}}
        hint = [pad, 0]

    apply = ids()
    graph[apply] = {"class_type": "ControlNetApplyAdvanced", "inputs": {
        "positive": pos, "negative": neg,
        "control_net": [loader, 0], "image": hint, "vae": vae,
        "strength": structure_strength(p),
        "start_percent": float(p.get("controlnet_start", 0.0)),
        "end_percent": float(p.get("controlnet_end", 1.0)),
    }}
    return [apply, 0], [apply, 1]


def _pose_skeleton(graph: Graph, image: Ref, ids: _Ids) -> Ref:
    """Haltung aller Personen als Strichfiguren auf Schwarz (seit 1.11.0), wie ComfyUIs Vorlage utility_sdpose_multi_person:
    RT-DETR findet die Personen (ohne ihre Rahmen läse SDPose nur eine), SDPose liest Körper, Hände und Gesicht. Beide sind
    in ComfyUI eingebaut."""
    det, boxes, ckpt, keys, draw = (ids() for _ in range(5))
    graph[det] = {"class_type": "UNETLoader", "inputs": {"unet_name": POSE_DETECTOR, "weight_dtype": "default"}}
    graph[boxes] = {"class_type": "RTDETR_detect", "inputs": {
        "model": [det, 0], "image": image, "threshold": 0.5, "class_name": "person", "max_detections": 20}}
    graph[ckpt] = {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": POSE_CHECKPOINT}}
    graph[keys] = {"class_type": "SDPoseKeypointExtractor", "inputs": {
        "model": [ckpt, 0], "vae": [ckpt, 2], "image": image, "batch_size": 16, "bboxes": [boxes, 0]}}
    graph[draw] = {"class_type": "SDPoseDrawKeypoints", "inputs": {
        "keypoints": [keys, 0], "draw_body": True, "draw_hands": True, "draw_face": True, "draw_feet": False,
        "stick_width": 4, "face_point_size": 3, "score_threshold": 0.3, "draw_head": True}}
    return [draw, 0]


# Wie weit die Outpainting-Maske weich ins vorhandene Bild hineinlaeuft (Pixel).
OUTPAINT_FEATHER = 48


# Wie viel ein Durchgang trägt: Megapixel je GB Grafikspeicher (seit 1.12.1). Jedes Bild eines Stapels rechnet seine
# eigene Fläche und dazu alle Referenzen. Gemessen auf 16 GB (FLUX 3 Klein NVFP4, 1920 × 1072, zehn Referenzen zu 0,5 MP):
# ein Bild (7 MP) 146 s, höchstens 11,3 GB; zwei zugleich (14 MP) 281 s, höchstens 15,1 GB, ohne Auslagern; vier (28 MP)
# lagerten aus, volle Last bei 38 W, und standen nach vier Minuten noch bei Schritt 1.
REF_PASS_MP_PER_GB = 0.9


def images_per_pass(p: dict[str, Any], vram_gb: float | None) -> int:
    """So viele Bilder eines Stapels rechnen zusammen, ohne dass der Grafikspeicher überläuft; ohne Referenzen alle."""
    batch, refs = int(p.get("batch_size") or 1), len(p.get("reference_images") or [])
    if batch < 2 or not refs or not vram_gb:
        return batch
    one = (int(p.get("width", 1024)) * int(p.get("height", 1024)) / 2 ** 20
           + refs * float(p.get("reference_megapixels") or 1.0))
    return max(1, min(batch, int(vram_gb * REF_PASS_MP_PER_GB / one)))


def _image_tail(graph: Graph, p: dict[str, Any], d: dict[str, Any], seed: int, wf: str,
                *, model: Ref, pos: Ref, neg: Ref, vae: Ref, latent_node: str,
                ids: _Ids) -> None:
    """Latent, Sampler, optionaler zweiter Durchgang, Decode, Speichern.

    Gemeinsam fuer alle Bildmodelle -- der Unterschied zwischen ihnen steckt nur im
    Kopf des Graphen (wie Modell, CLIP und VAE geladen werden).
    """
    width, height = int(p.get("width", 1024)), int(p.get("height", 1024))
    batch = int(p.get("batch_size", 1))
    steps = int(_pick(p, d, "steps"))
    sampler_common = {
        "seed": seed,
        "cfg": _pick(p, d, "cfg"),
        "sampler_name": p.get("sampler") or d["sampler"],
        "scheduler": p.get("scheduler") or d["scheduler"],
        "model": model, "positive": pos, "negative": neg,
    }

    # --- Ausgangslatent: leer oder aus einem vorhandenen Bild ---
    start_image = p.get("start_image")
    if start_image:
        load, enc = ids(), ids()
        graph[load] = {"class_type": "LoadImage", "inputs": {"image": start_image}}
        source: Ref = [load, 0]
        # Outpainting: grauen Rand anlegen; die Maske dazu ist im Rand weiss und laeuft
        # ueber `feathering` Pixel weich ins Bild hinein, damit keine Naht bleibt.
        outpaint = p.get("outpaint")
        pad_mask: Ref | None = None
        if outpaint:
            pad = ids()
            left, top, right, bottom = (int(v) for v in outpaint)
            graph[pad] = {"class_type": "ImagePadForOutpaint", "inputs": {
                "image": source, "left": left, "top": top, "right": right, "bottom": bottom,
                "feathering": OUTPAINT_FEATHER}}
            source, pad_mask = [pad, 0], [pad, 1]
        # Auf die angeforderte Groesse bringen; sonst bestimmt das Quellbild das Format.
        # Beim Outpainting ist das Format schon fast richtig (Rundung auf 16) -- dort
        # nicht beschneiden, sonst fiele ein Teil des neuen Randes weg.
        scale = ids()
        graph[scale] = {"class_type": "ImageScale", "inputs": {
            "image": source, "upscale_method": "lanczos",
            "width": width, "height": height, "crop": "disabled" if outpaint else "center"}}
        graph[enc] = {"class_type": "VAEEncode", "inputs": {"pixels": [scale, 0], "vae": vae}}
        latent: Ref = [enc, 0]
        if batch > 1:
            rep = ids()
            graph[rep] = {"class_type": "RepeatLatentBatch",
                          "inputs": {"samples": latent, "amount": batch}}
            latent = [rep, 0]

        # --- Maske: nur der weisse Bereich wird neu gerechnet (Inpainting) ---
        mask_image = p.get("mask_image")
        mask: Ref | None = pad_mask
        if mask_image:
            mload, mscale, mconv = ids(), ids(), ids()
            graph[mload] = {"class_type": "LoadImage", "inputs": {"image": mask_image}}
            graph[mscale] = {"class_type": "ImageScale", "inputs": {
                "image": [mload, 0], "upscale_method": "bilinear",
                "width": width, "height": height, "crop": "center"}}
            graph[mconv] = {"class_type": "ImageToMask",
                            "inputs": {"image": [mscale, 0], "channel": "red"}}
            mask = [mconv, 0]
        if mask is not None:
            noise, diff = ids(), ids()
            graph[noise] = {"class_type": "SetLatentNoiseMask",
                            "inputs": {"samples": latent, "mask": mask}}
            latent = [noise, 0]
            # Graustufen der Maske wirken erst mit Differential Diffusion stufenlos: Ein
            # weicher Rand wird anteilig neu gerechnet, statt hart umzuschalten -- sonst
            # bleibt an der Maskenkante eine sichtbare Naht. Der zweite Durchgang erbt die
            # Maske, weil KSampler und LatentUpscaleBy noise_mask im Latent weiterreichen.
            graph[diff] = {"class_type": "DifferentialDiffusion",
                           "inputs": {"model": sampler_common["model"]}}
            sampler_common["model"] = [diff, 0]
        denoise = float(p.get("denoise", 1.0))
    else:
        lat = ids()
        graph[lat] = {"class_type": latent_node, "inputs": {
            "width": width, "height": height, "batch_size": batch}}
        latent = [lat, 0]
        denoise = 1.0

    # Viele Referenzen (seit 1.12.1): Der Stapel rechnet in Teilen nacheinander (images_per_pass). LatentFromBatch gibt
    # jedem Bild das Rauschen seines Platzes im Stapel, bei gleichem Seed kommen also dieselben Bilder heraus.
    size = images_per_pass(p, p.get("vram_gb"))
    parts: list[Ref] = [latent]
    if size < batch:
        parts = []
        for i in range(0, batch, size):
            part = ids()
            graph[part] = {"class_type": "LatentFromBatch", "inputs": {
                "samples": latent, "batch_index": i, "length": min(size, batch - i)}}
            parts.append([part, 0])

    drawn: list[Ref] = []
    for part_latent in parts:
        first = ids()
        graph[first] = {"class_type": "KSampler", "inputs": {
            **sampler_common, "steps": steps, "denoise": denoise, "latent_image": part_latent}}
        drawn.append([first, 0])
    samples: Ref = drawn[0]
    for more in drawn[1:]:
        both = ids()
        graph[both] = {"class_type": "LatentBatch", "inputs": {"samples1": samples, "samples2": more}}
        samples = [both, 0]

    # --- Zweiter Durchgang auf vergroessertem Latent ---
    # Haende, Gesichter und Fahrzeugdetails messen im ersten Durchgang oft nur 60-100 px.
    # Der zweite rechnet sie bei hoeherer Aufloesung neu, ohne die Komposition zu kippen.
    if p.get("hires"):
        up, second = ids(), ids()
        graph[up] = {"class_type": "LatentUpscaleBy", "inputs": {
            "samples": samples, "upscale_method": "bicubic",
            "scale_by": float(p.get("hires_scale", 1.25))}}
        hs = p.get("hires_steps")
        graph[second] = {"class_type": "KSampler", "inputs": {
            **sampler_common,
            "steps": int(hs) if hs else max(8, steps // 2),
            "denoise": float(p.get("hires_denoise", 0.45)),
            "latent_image": [up, 0]}}
        samples = [second, 0]

    dec, save = ids(), ids()
    graph[dec] = {"class_type": "VAEDecode", "inputs": {"samples": samples, "vae": vae}}
    graph[save] = {"class_type": "SaveImage",
                   "inputs": {"filename_prefix": "nvai", "images": [dec, 0]}}


def build_chroma(entry: dict[str, Any], p: dict[str, Any]) -> tuple[Graph, int]:
    """Chroma laedt Modell, Text-Encoder und VAE getrennt.

    Der Checkpoint enthaelt nur das Diffusion-Model -- mit CheckpointLoaderSimple
    gaebe es "clip input is invalid: None".
    """
    d = defaults_for("chroma")
    seed = _seed(p)
    ids = _Ids()

    graph: Graph = {
        "1": {"class_type": "UNETLoader", "inputs": {
            "unet_name": _file_by_target(entry, "diffusion_models"), "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {
            "clip_name": _file_by_target(entry, "text_encoders"), "type": "chroma"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": _file_by_target(entry, "vae")}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": p["prompt"], "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode",
              "inputs": {"text": p.get("negative_prompt", ""), "clip": ["2", 0]}},
    }
    # Chroma bringt in seinen sampling_settings nur multiplier=1.0 mit, keinen shift --
    # ohne diesen Node greift der Flux-Default und das Sampling-Budget liegt zu weit im
    # hohen Rauschen, was bei Flow-Modellen die Grobkomposition trifft. Sowohl ComfyUIs
    # Stock-Template als auch der Workflow des Modellautors setzen shift ausdruecklich
    # auf 1.0.
    graph["6"] = {"class_type": "ModelSamplingAuraFlow",
                  "inputs": {"model": ["1", 0], "shift": 1.0}}

    pos, neg = _apply_controlnet(graph, p, ["4", 0], ["5", 0], ["3", 0], ids)
    _image_tail(graph, p, d, seed, "chroma", model=["6", 0], pos=pos, neg=neg, vae=["3", 0],
                latent_node="EmptySD3LatentImage", ids=ids)
    return graph, seed


def build_longcat(entry: dict[str, Any], p: dict[str, Any]) -> tuple[Graph, int]:
    """LongCat-Image: Flux-Architektur mit Qwen2.5-VL als Text-Encoder.

    Nachgebaut nach ComfyUIs ausgeliefertem Template image_longcat_text_to_image.json.
    Zwei Eigenheiten, die man nicht erraten kann:
    - FluxGuidance liegt auf BEIDEN Conditionings, positiv wie negativ (je 4.0).
    - CFGNorm daempft die kombinierte Vorhersage nach der Guidance.
    Das Modell ist nicht CFG-destilliert -- der negative Prompt wirkt also wirklich.
    """
    d = defaults_for("longcat")
    seed = _seed(p)
    ids = _Ids()
    guidance = float(p.get("guidance", d.get("guidance", 4.0)))

    graph: Graph = {
        "1": {"class_type": "UNETLoader", "inputs": {
            "unet_name": _file_by_target(entry, "diffusion_models"), "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {
            "clip_name": _file_by_target(entry, "text_encoders"), "type": "longcat_image"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": _file_by_target(entry, "vae")}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": p["prompt"], "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode",
              "inputs": {"text": p.get("negative_prompt", ""), "clip": ["2", 0]}},
        "6": {"class_type": "FluxGuidance",
              "inputs": {"conditioning": ["4", 0], "guidance": guidance}},
        "7": {"class_type": "FluxGuidance",
              "inputs": {"conditioning": ["5", 0], "guidance": guidance}},
        "8": {"class_type": "CFGNorm",
              "inputs": {"model": ["1", 0], "strength": 1.0, "pre_cfg": False}},
    }
    _image_tail(graph, p, d, seed, "longcat", model=["8", 0], pos=["6", 0], neg=["7", 0],
                vae=["3", 0], latent_node="EmptySD3LatentImage", ids=ids)
    return graph, seed


def build_zimage(entry: dict[str, Any], p: dict[str, Any]) -> tuple[Graph, int]:
    """Z-Image: Lumina2-Architektur mit Qwen3-4B als Text-Encoder.

    Nachgebaut nach ComfyUIs Template image_z_image.json. Die Falle steckt im
    CLIPLoader: der Typ heisst **lumina2**, nicht "zimage". ComfyUI erkennt den
    Qwen3-Encoder am State-Dict und waehlt den richtigen Tokenizer selbst -- mit
    einem anderen Typ baut es stillschweigend den falschen und liefert Unsinn.
    """
    d = defaults_for("zimage")
    seed = _seed(p)
    ids = _Ids()

    graph: Graph = {
        "1": {"class_type": "UNETLoader", "inputs": {
            "unet_name": _file_by_target(entry, "diffusion_models"), "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {
            "clip_name": _file_by_target(entry, "text_encoders"), "type": "lumina2"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": _file_by_target(entry, "vae")}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": p["prompt"], "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode",
              "inputs": {"text": p.get("negative_prompt", ""), "clip": ["2", 0]}},
        "6": {"class_type": "ModelSamplingAuraFlow",
              "inputs": {"model": ["1", 0], "shift": d.get("shift", 3.0)}},
    }
    pos, neg = _apply_controlnet(graph, p, ["4", 0], ["5", 0], ["3", 0], ids)
    _image_tail(graph, p, d, seed, "zimage", model=["6", 0], pos=pos, neg=neg, vae=["3", 0],
                latent_node="EmptySD3LatentImage", ids=ids)
    return graph, seed


def build_krea2(entry: dict[str, Any], p: dict[str, Any]) -> tuple[Graph, int]:
    """Krea 2 (Krea.ai, Juni 2026): Single-Stream-DiT mit 12 Mrd. Parametern, Qwen3-VL-4B als
    Text-Encoder (CLIPLoader-Typ "krea2") und dem VAE von Qwen-Image.

    Nachgebaut nach ComfyUIs Vorlage image_krea2_turbo_t2i.json: 8 Schritte, cfg 1, euler/simple,
    als Negativ ConditioningZeroOut des positiven Textes. Den Prompt-Ausbau der Vorlage
    (TextGenerate) uebernimmt hier "Prompt ausbauen".

    Mit Referenzbildern (Stil-Referenz, seit 0.5.10) nach der Vorlage
    image_krea2_turbo_int8_image_style_reference.json: die Stil-LoRA von ostris (1,0) hinter dem
    Modell, ModelSamplingFlux (1,15 / 0,5), die Bilder ueber TextEncodeQwenImageEditPlus (der
    Qwen3-VL-Encoder hat den Bildteil) und FluxKontextMultiReferenceLatentMethod
    ("index_timestep_zero"), CFGGuider mit cfg 1, euler/simple. Ohne die optionale LoRA-Datei
    meldet registry.features_for keine Referenzen, jobs lehnt sie dann mit Hinweis ab.
    """
    d = defaults_for(entry["workflow"])
    seed = _seed(p)
    ids = _Ids()

    graph: Graph = {
        "1": {"class_type": "UNETLoader", "inputs": {
            "unet_name": _file_by_target(entry, "diffusion_models"), "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {
            "clip_name": _file_by_target(entry, "text_encoders"), "type": "krea2", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": _file_by_target(entry, "vae")}},
    }
    refs = p.get("reference_images") or []
    if refs:
        width, height = int(p.get("width", 1024)), int(p.get("height", 1024))
        lora, shift, enc, method, neg = ids(), ids(), ids(), ids(), ids()
        graph[lora] = {"class_type": "LoraLoaderModelOnly", "inputs": {
            "model": ["1", 0], "lora_name": _file_by_target(entry, "loras"), "strength_model": 1.0}}
        graph[shift] = {"class_type": "ModelSamplingFlux", "inputs": {
            "model": [lora, 0], "max_shift": 1.15, "base_shift": 0.5, "width": width, "height": height}}
        images: dict[str, Ref] = {}
        for i, name in enumerate(refs[:3]):
            load = ids()
            graph[load] = {"class_type": "LoadImage", "inputs": {"image": name}}
            images[f"image{i + 1}"] = [load, 0]
        graph[enc] = {"class_type": "TextEncodeQwenImageEditPlus", "inputs": {
            "clip": ["2", 0], "prompt": p["prompt"], "vae": ["3", 0], **images}}
        graph[method] = {"class_type": "FluxKontextMultiReferenceLatentMethod", "inputs": {
            "conditioning": [enc, 0], "reference_latents_method": "index_timestep_zero"}}
        graph[neg] = {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": [method, 0]}}
        guider, sel, sched, noise, latent, samp, dec, save = (ids() for _ in range(8))
        graph[guider] = {"class_type": "CFGGuider", "inputs": {
            "model": [shift, 0], "positive": [method, 0], "negative": [neg, 0], "cfg": _pick(p, d, "cfg")}}
        graph[sel] = {"class_type": "KSamplerSelect", "inputs": {"sampler_name": p.get("sampler") or d["sampler"]}}
        graph[sched] = {"class_type": "BasicScheduler", "inputs": {
            "model": [shift, 0], "scheduler": p.get("scheduler") or d["scheduler"],
            "steps": int(_pick(p, d, "steps")), "denoise": 1.0}}
        graph[noise] = {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}}
        graph[latent] = {"class_type": "EmptyLatentImage", "inputs": {
            "width": width, "height": height, "batch_size": int(p.get("batch_size", 1))}}
        graph[samp] = {"class_type": "SamplerCustomAdvanced", "inputs": {
            "noise": [noise, 0], "guider": [guider, 0], "sampler": [sel, 0], "sigmas": [sched, 0],
            "latent_image": [latent, 0]}}
        graph[dec] = {"class_type": "VAEDecode", "inputs": {"samples": [samp, 0], "vae": ["3", 0]}}
        graph[save] = {"class_type": "SaveImage", "inputs": {"images": [dec, 0], "filename_prefix": "nvai"}}
        return graph, seed

    graph["4"] = {"class_type": "CLIPTextEncode", "inputs": {"text": p["prompt"], "clip": ["2", 0]}}
    graph["5"] = {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["4", 0]}}
    pos, neg = _apply_controlnet(graph, p, ["4", 0], ["5", 0], ["3", 0], ids)
    _image_tail(graph, p, d, seed, entry["workflow"], model=["1", 0], pos=pos, neg=neg, vae=["3", 0],
                latent_node="EmptyLatentImage", ids=ids)
    return graph, seed


def build_qwen_image(entry: dict[str, Any], p: dict[str, Any]) -> tuple[Graph, int]:
    """Qwen-Image 2512: MMDiT mit Qwen2.5-VL-7B als Text-Encoder.

    Nachgebaut nach ComfyUIs Template image_qwen_Image_2512.json; der CLIPLoader-Typ
    heisst "qwen_image". Liegt im Katalogeintrag eine Datei fuer loras, wird sie wie
    die Lightning-LoRA im Template zwischen Modell und Sampling-Shift gehaengt.
    """
    wf = entry["workflow"]
    d = defaults_for(wf)
    seed = _seed(p)
    ids = _Ids()
    # Nur die volle Fassung rechnet mit CFG -- bei Lightning (cfg 1) bliebe der
    # Negativprompt ohnehin ungenutzt.
    negative = p.get("negative_prompt") or (QWEN_IMAGE_NEGATIVE if wf == "qwen_image" else "")

    graph: Graph = {
        "1": {"class_type": "UNETLoader", "inputs": {
            "unet_name": _file_by_target(entry, "diffusion_models"), "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {
            "clip_name": _file_by_target(entry, "text_encoders"), "type": "qwen_image"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": _file_by_target(entry, "vae")}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": p["prompt"], "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["2", 0]}},
    }
    model: Ref = ["1", 0]
    if any(f["target"] == "loras" for f in entry["files"]):
        graph["7"] = {"class_type": "LoraLoaderModelOnly", "inputs": {
            "model": model, "lora_name": _file_by_target(entry, "loras"), "strength_model": 1.0}}
        model = ["7", 0]
    graph["6"] = {"class_type": "ModelSamplingAuraFlow",
                  "inputs": {"model": model, "shift": d.get("shift", 3.1)}}
    pos, neg = _apply_controlnet(graph, p, ["4", 0], ["5", 0], ["3", 0], ids)
    _image_tail(graph, p, d, seed, wf, model=["6", 0], pos=pos, neg=neg,
                vae=["3", 0], latent_node="EmptySD3LatentImage", ids=ids)
    return graph, seed


def build_qwen_image21(entry: dict[str, Any], p: dict[str, Any]) -> tuple[Graph, int]:
    """Qwen-Image 2.1: 7-Mrd.-DiT mit Qwen3-VL-8B als Text-Encoder, 64-Kanal-Latent.

    Nachgebaut nach ComfyUIs Vorlagen image_qwen_image_2_1_t2i.json und *_image_edit.json.
    TextEncodeQwenImage21 kodiert Prompt und Negativprompt und nimmt die Referenzbilder
    (im Prompt <image1>, <image2> ...; so setzt sie der Tokenizer). Mit Referenzen kommt das Latent aus dem Encoder,
    in der Groesse der ersten Referenz -- laut ComfyUI verschiebt jede andere Groesse die
    Bearbeitung. Ohne Referenzen ein leeres Latent im gewaehlten Format; EmptyLatentImage
    passt ComfyUI beim Sampeln selbst auf 64 Kanaele und Faktor 16 an.
    """
    wf = entry["workflow"]
    d = defaults_for(wf)
    seed = _seed(p)
    ids = _Ids()
    width, height = int(p.get("width", 1024)), int(p.get("height", 1024))

    graph: Graph = {
        "1": {"class_type": "UNETLoader", "inputs": {
            "unet_name": _file_by_target(entry, "diffusion_models"), "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {
            "clip_name": _file_by_target(entry, "text_encoders"), "type": "qwen_image"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": _file_by_target(entry, "vae")}},
    }
    # Referenzen auf etwa die gewaehlte Flaeche bringen, auf Vielfache von 32.
    resolution = max(256, round((width * height) ** 0.5 / 32) * 32)
    enc: dict[str, Any] = {"clip": ["2", 0], "vae": ["3", 0], "prompt": p["prompt"],
                           "negative_prompt": p.get("negative_prompt", ""),
                           "resolution": resolution}
    refs = p.get("reference_images") or []
    for i, name in enumerate(refs):
        load = ids()
        graph[load] = {"class_type": "LoadImage", "inputs": {"image": name}}
        enc[f"images.image_{i + 1}"] = [load, 0]
    graph["4"] = {"class_type": "TextEncodeQwenImage21", "inputs": enc}

    if refs:
        latent: Ref = ["4", 2]
        batch = int(p.get("batch_size", 1))
        if batch > 1:
            rep = ids()
            graph[rep] = {"class_type": "RepeatLatentBatch", "inputs": {"samples": latent, "amount": batch}}
            latent = [rep, 0]
    else:
        graph["5"] = {"class_type": "EmptyLatentImage", "inputs": {
            "width": width, "height": height, "batch_size": int(p.get("batch_size", 1))}}
        latent = ["5", 0]
    graph["6"] = {"class_type": "KSampler", "inputs": {
        "seed": seed, "steps": int(_pick(p, d, "steps")), "cfg": _pick(p, d, "cfg"),
        "sampler_name": p.get("sampler") or d["sampler"],
        "scheduler": p.get("scheduler") or d["scheduler"], "denoise": 1.0,
        "model": ["1", 0], "positive": ["4", 0], "negative": ["4", 1], "latent_image": latent}}
    graph["7"] = {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": ["3", 0]}}
    graph["8"] = {"class_type": "SaveImage", "inputs": {"images": ["7", 0], "filename_prefix": "nvai"}}
    return graph, seed


def build_flux3(entry: dict[str, Any], p: dict[str, Any]) -> tuple[Graph, int]:
    """FLUX 3 Image Klein: 5,6-Mrd.-DiT mit Qwen3-VL-4B als Text-Encoder.

    Nachgebaut nach ComfyUIs Vorlagen image_flux3_klein_{distilled_,}t2i.json und
    *_image_edit.json. Der Prompt kommt fertig ausgebaut an: jobs.py laesst vorher den
    Upsampler laufen und legt das Ergebnis unter "caption" ab (flux3_prompt.py).

    Referenzbilder haengt ReferenceMultiLatent an beide Conditionings -- das ist der
    Bearbeitungsweg dieses Modells. Die Groesse bestimmt trotzdem das Leerlatent, damit
    das gewaehlte Format gilt; die Vorlage nimmt sonst die Groesse der ersten Referenz.
    """
    wf = entry["workflow"]
    d = defaults_for(wf)
    seed = _seed(p)
    ids = _Ids()

    graph: Graph = {
        "1": {"class_type": "UNETLoader", "inputs": {
            "unet_name": _file_by_target(entry, "diffusion_models"), "weight_dtype": "default"}},
        # Der Upsampler liegt ebenfalls in text_encoders -- "qwen3vl" trennt die beiden.
        "2": {"class_type": "CLIPLoader", "inputs": {
            "clip_name": _file_by_target(entry, "text_encoders", "qwen3vl"), "type": "flux3"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": _file_by_target(entry, "vae")}},
        "4": {"class_type": "CLIPTextEncode",
              "inputs": {"text": p.get("caption") or p["prompt"], "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode",
              "inputs": {"text": p.get("negative_prompt", ""), "clip": ["2", 0]}},
    }
    pos: Ref = ["4", 0]
    neg: Ref = ["5", 0]

    refs = p.get("reference_images") or []
    if refs:
        ref = ids()
        # Referenzen rechnet die Vorlage mit 1 MP. Beim Restaurieren groesser (jobs.RESTORE_PIXELS),
        # sonst sieht das Modell vom Original weniger Detail, als es ausgeben soll.
        inputs: dict[str, Any] = {"positive": pos, "negative": neg, "vae": ["3", 0], "resolution": "resize",
                                  "resolution.megapixels": float(p.get("reference_megapixels") or 1.0)}
        for i, name in enumerate(refs):
            load = ids()
            graph[load] = {"class_type": "LoadImage", "inputs": {"image": name}}
            inputs[f"images.image{i}"] = [load, 0]
        graph[ref] = {"class_type": "ReferenceMultiLatent", "inputs": inputs}
        pos, neg = [ref, 0], [ref, 1]

    _image_tail(graph, p, d, seed, wf, model=["1", 0], pos=pos, neg=neg, vae=["3", 0],
                latent_node="EmptyFlux2LatentImage", ids=ids)
    return graph, seed


def _load_refs(graph: Graph, p: dict[str, Any], ids: _Ids, key: str) -> dict[str, Ref]:
    """Referenzbilder laden; Eingangsnamen wie images.image_1 (Autogrow-Eingaenge)."""
    out: dict[str, Ref] = {}
    for i, name in enumerate(p.get("reference_images") or []):
        load = ids()
        graph[load] = {"class_type": "LoadImage", "inputs": {"image": name}}
        out[f"{key}.image_{i + 1}"] = [load, 0]
    return out


def _sample_custom(graph: Graph, p: dict[str, Any], d: dict[str, Any], seed: int, ids: _Ids, *,
                   model: Ref, sigma_model: Ref, pos: Ref, neg: Ref, latent: Ref, sampler: Ref) -> Ref:
    """SamplerCustom mit BasicScheduler -- so rechnen die Vorlagen von Boogu und HiDream-O1."""
    sched, samp = ids(), ids()
    graph[sched] = {"class_type": "BasicScheduler", "inputs": {
        "model": sigma_model, "scheduler": p.get("scheduler") or d["scheduler"],
        "steps": int(_pick(p, d, "steps")), "denoise": 1.0}}
    graph[samp] = {"class_type": "SamplerCustom", "inputs": {
        "model": model, "add_noise": True, "noise_seed": seed, "cfg": _pick(p, d, "cfg"),
        "positive": pos, "negative": neg, "sampler": sampler, "sigmas": [sched, 0],
        "latent_image": latent}}
    return [samp, 0]


def build_boogu(entry: dict[str, Any], p: dict[str, Any]) -> tuple[Graph, int]:
    """Boogu-Image 0.1: 10-Mrd.-DiT mit Qwen3-VL-8B als Text-Encoder (CLIPLoader-Typ "boogu").

    Nachgebaut nach ComfyUIs Vorlagen image_boogu_image_0_1_turbo_t2i.json und *_edit.json.
    Turbo: KSampler mit lcm/sgm_uniform, cfg 1, Negativ ausgenullt. Base und Edit: SamplerCustom,
    die Sigmas kommen vom Modell mit ModelSamplingAuraFlow (shift 3,16), gerechnet wird mit dem
    unveraenderten Modell -- genau so in der Vorlage. Edit nimmt die Referenz ueber
    TextEncodeBooguEdit (Bildverstaendnis im Positiv, Referenzlatent in beiden).
    """
    wf = entry["workflow"]
    d = defaults_for(wf)
    seed = _seed(p)
    ids = _Ids()
    width, height = int(p.get("width", 1024)), int(p.get("height", 1024))
    batch = int(p.get("batch_size", 1))

    graph: Graph = {
        "1": {"class_type": "UNETLoader", "inputs": {
            "unet_name": _file_by_target(entry, "diffusion_models"), "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {
            "clip_name": _file_by_target(entry, "text_encoders"), "type": "boogu"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": _file_by_target(entry, "vae")}},
        "5": {"class_type": "EmptyLatentImage", "inputs": {
            "width": width, "height": height, "batch_size": batch}},
    }
    refs = _load_refs(graph, p, ids, "images")
    if refs:
        graph["4"] = {"class_type": "TextEncodeBooguEdit", "inputs": {
            "clip": ["2", 0], "vae": ["3", 0], "prompt": p["prompt"],
            "negative_prompt": p.get("negative_prompt", ""), **refs}}
        pos, neg = ["4", 0], ["4", 1]
    else:
        graph["4"] = {"class_type": "CLIPTextEncode", "inputs": {"text": p["prompt"], "clip": ["2", 0]}}
        pos = ["4", 0]
        if wf == "boogu_turbo":
            graph["6"] = {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": pos}}
        else:
            graph["6"] = {"class_type": "CLIPTextEncode",
                          "inputs": {"text": p.get("negative_prompt", ""), "clip": ["2", 0]}}
        neg = ["6", 0]

    if wf == "boogu_turbo" and not refs:
        graph["7"] = {"class_type": "KSampler", "inputs": {
            "seed": seed, "steps": int(_pick(p, d, "steps")), "cfg": _pick(p, d, "cfg"),
            "sampler_name": p.get("sampler") or d["sampler"],
            "scheduler": p.get("scheduler") or d["scheduler"], "denoise": 1.0,
            "model": ["1", 0], "positive": pos, "negative": neg, "latent_image": ["5", 0]}}
        samples: Ref = ["7", 0]
    else:
        shift, sel = ids(), ids()
        graph[shift] = {"class_type": "ModelSamplingAuraFlow",
                        "inputs": {"model": ["1", 0], "shift": d.get("shift", 3.16)}}
        graph[sel] = {"class_type": "KSamplerSelect",
                      "inputs": {"sampler_name": p.get("sampler") or d["sampler"]}}
        samples = _sample_custom(graph, p, d, seed, ids, model=["1", 0], sigma_model=[shift, 0],
                                 pos=pos, neg=neg, latent=["5", 0], sampler=[sel, 0])
    graph["8"] = {"class_type": "VAEDecode", "inputs": {"samples": samples, "vae": ["3", 0]}}
    graph["9"] = {"class_type": "SaveImage", "inputs": {"images": ["8", 0], "filename_prefix": "nvai"}}
    return graph, seed


def build_qwen_image_edit(entry: dict[str, Any], p: dict[str, Any]) -> tuple[Graph, int]:
    """Qwen-Image-Edit-2511 mit der Lightning-LoRA, gebaut wie lora_train._edit_graph (dort seit 15.11. im Einsatz)
    nach ComfyUIs Vorlage image_qwen_image_edit_2511: Shift 3,1, CFGNorm, Referenzlatent mit index_timestep_zero.
    Bis zu drei Referenzbilder gehen über TextEncodeQwenImageEditPlus ein (Bildverständnis und Referenzlatent), die
    Ausgabegröße kommt aus einem leeren Latent. Ohne Referenz zeichnet es nur nach dem Text."""
    d = defaults_for(entry["workflow"])
    seed = _seed(p)
    ids = _Ids()
    width, height = int(p.get("width", 1024)), int(p.get("height", 1024))
    graph: Graph = {
        "1": {"class_type": "UNETLoader", "inputs": {
            "unet_name": _file_by_target(entry, "diffusion_models"), "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {
            "clip_name": _file_by_target(entry, "text_encoders"), "type": "qwen_image", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": _file_by_target(entry, "vae")}},
        "5": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["1", 0], "shift": d.get("shift", 3.1)}},
        "6": {"class_type": "CFGNorm", "inputs": {"model": ["5", 0], "strength": 1.0}},
        "7": {"class_type": "LoraLoaderModelOnly", "inputs": {
            "model": ["6", 0], "lora_name": _file_by_target(entry, "loras"), "strength_model": 1.0}},
    }
    images: dict[str, Ref] = {}
    for i, name in enumerate((p.get("reference_images") or [])[:3]):
        load, scale = ids(), ids()
        graph[load] = {"class_type": "LoadImage", "inputs": {"image": name}}
        graph[scale] = {"class_type": "FluxKontextImageScale", "inputs": {"image": [load, 0]}}
        images[f"image{i + 1}"] = [scale, 0]
    for node, text in (("12", p["prompt"]), ("13", "")):
        graph[node] = {"class_type": "TextEncodeQwenImageEditPlus", "inputs": {
            "clip": ["2", 0], "vae": ["3", 0], "prompt": text, **images}}
    for node, cond in (("14", "12"), ("15", "13")):
        graph[node] = {"class_type": "FluxKontextMultiReferenceLatentMethod", "inputs": {
            "conditioning": [cond, 0], "reference_latents_method": "index_timestep_zero"}}
    graph["16"] = {"class_type": "EmptySD3LatentImage", "inputs": {
        "width": width, "height": height, "batch_size": int(p.get("batch_size", 1))}}
    graph["17"] = {"class_type": "KSampler", "inputs": {
        "model": ["7", 0], "positive": ["14", 0], "negative": ["15", 0], "latent_image": ["16", 0],
        "seed": seed, "steps": int(_pick(p, d, "steps")), "cfg": _pick(p, d, "cfg"),
        "sampler_name": p.get("sampler") or d["sampler"], "scheduler": p.get("scheduler") or d["scheduler"],
        "denoise": 1.0}}
    graph["18"] = {"class_type": "VAEDecode", "inputs": {"samples": ["17", 0], "vae": ["3", 0]}}
    graph["19"] = {"class_type": "SaveImage", "inputs": {"images": ["18", 0], "filename_prefix": "nvai"}}
    return graph, seed


def build_hidream_o1(entry: dict[str, Any], p: dict[str, Any]) -> tuple[Graph, int]:
    """HiDream-O1-Image: 8-Mrd.-Pixelraum-Modell; Text-Encoder und VAE stecken im Checkpoint.

    Nachgebaut nach ComfyUIs Vorlagen image_hidream_o1_dev.json und image_hidream_o1.json:
    ModelNoiseScale (dev 7,6, voll 8,0), BasicScheduler "normal", SamplerCustom. Dev rechnet
    mit SamplerLCM bei cfg 1, die volle Fassung mit dpmpp_2m_sde_gpu bei cfg 5 und glaettet
    Patch-Naehte. Referenzbilder haengt HiDreamO1ReferenceImages an beide Conditionings.
    Den Prompt-Ausbau der Vorlage (Gemma 4) laesst NVAI-open weg -- dafuer gibt es "Prompt ausbauen".
    """
    wf = entry["workflow"]
    d = defaults_for(wf)
    seed = _seed(p)
    ids = _Ids()
    width, height = int(p.get("width", 2048)), int(p.get("height", 2048))

    graph: Graph = {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": _ckpt(entry)}},
        "2": {"class_type": "ModelNoiseScale",
              "inputs": {"model": ["1", 0], "noise_scale": d.get("noise_scale", 8.0)}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"text": p["prompt"], "clip": ["1", 1]}},
        "4": {"class_type": "CLIPTextEncode",
              "inputs": {"text": p.get("negative_prompt", ""), "clip": ["1", 1]}},
        "5": {"class_type": "EmptyHiDreamO1LatentImage", "inputs": {
            "width": max(64, width // 32 * 32), "height": max(64, height // 32 * 32),
            "batch_size": int(p.get("batch_size", 1))}},
    }
    pos, neg = ["3", 0], ["4", 0]
    refs = _load_refs(graph, p, ids, "images")
    if refs:
        ref = ids()
        graph[ref] = {"class_type": "HiDreamO1ReferenceImages",
                      "inputs": {"positive": pos, "negative": neg, **refs}}
        pos, neg = [ref, 0], [ref, 1]

    model: Ref = ["2", 0]
    sel = ids()
    if wf == "hidream_o1_dev":
        graph[sel] = {"class_type": "SamplerLCM",
                      "inputs": {"s_noise": 1.0, "s_noise_end": 1.0, "noise_clip_std": 2.5}}
    else:
        smooth = ids()
        graph[smooth] = {"class_type": "HiDreamO1PatchSeamSmoothing", "inputs": {
            "model": model, "start_percent": 0.8, "end_percent": 1.0, "pattern": "single_shift",
            "passes": "ramp_2_4", "blend": "median", "strength": 1.0}}
        model = [smooth, 0]
        graph[sel] = {"class_type": "KSamplerSelect",
                      "inputs": {"sampler_name": p.get("sampler") or d["sampler"]}}
    samples = _sample_custom(graph, p, d, seed, ids, model=model, sigma_model=["2", 0],
                             pos=pos, neg=neg, latent=["5", 0], sampler=[sel, 0])
    graph["8"] = {"class_type": "VAEDecode", "inputs": {"samples": samples, "vae": ["1", 2]}}
    graph["9"] = {"class_type": "SaveImage", "inputs": {"images": ["8", 0], "filename_prefix": "nvai"}}
    return graph, seed


def outpaint_pad_graph(image: str, outpaint: list[int]) -> Graph:
    """Vorlauf fuer Bearbeitungsmodelle: das Bild mit grauem Rand als eigene Datei."""
    left, top, right, bottom = (int(v) for v in outpaint)
    return {
        "1": {"class_type": "LoadImage", "inputs": {"image": image}},
        "2": {"class_type": "ImagePadForOutpaint", "inputs": {
            "image": ["1", 0], "left": left, "top": top, "right": right, "bottom": bottom,
            "feathering": 0}},
        "3": {"class_type": "SaveImage", "inputs": {"filename_prefix": "nvai_pad", "images": ["2", 0]}},
    }


PAIR_NODE = "MultiGPU_WorkUnits"  # ComfyUI ab 0.50, „MultiGPU CFG Split“


def build_moss_image(entry: dict[str, Any], p: dict[str, Any]) -> tuple[Graph, int]:
    """MOSS-Image (OpenMOSS, 16.10.2026): Single-Stream-DiT mit 5 Mrd. Parametern im Latentraum von FLUX.2,
    Qwen3.5-9B als Text-Encoder (CLIPLoader-Typ "moss_image"), die kleine FLUX.2-VAE (Apache-2.0).

    Nachgebaut nach ComfyUIs Vorlage image_moss_image_t2i.json: CLIPTextEncode positiv und negativ,
    EmptyFlux2LatentImage, KSampler (25 Schritte, cfg 2,5, er_sde/simple). Den Prompt-Ausbau der Vorlage
    (TextGenerate auf demselben Text-Encoder) erledigt jobs._moss_caption vorher, damit die Beschreibung im
    Asset steht. Skip-Layer-Guidance (Schicht 22, erste Haelfte) ist dort aus.
    """
    d = defaults_for(entry["workflow"])
    seed = _seed(p)
    ids = _Ids()
    graph: Graph = {
        "1": {"class_type": "UNETLoader", "inputs": {
            "unet_name": _file_by_target(entry, "diffusion_models"), "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {
            "clip_name": _file_by_target(entry, "text_encoders"), "type": "moss_image", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": _file_by_target(entry, "vae")}},
        "4": {"class_type": "CLIPTextEncode",
              "inputs": {"text": p.get("caption") or p["prompt"], "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode",
              "inputs": {"text": p.get("negative_prompt") or MOSS_IMAGE_NEGATIVE, "clip": ["2", 0]}},
    }
    model = ["1", 0]
    if p.get("both_cards"):  # jede Karte rechnet eine Hälfte des Schritts: mit Prompt und ohne (seit 1.17.0, jobs._claim_pair)
        graph["6"] = {"class_type": PAIR_NODE, "inputs": {"model": model, "max_gpus": 2}}
        model = ["6", 0]
    _image_tail(graph, p, d, seed, "moss_image", model=model, pos=["4", 0], neg=["5", 0], vae=["3", 0],
                latent_node="EmptyFlux2LatentImage", ids=ids)
    return graph, seed


def moss_caption_graph(text_encoder: str, prompt: str) -> Graph:
    """Prompt-Ausbau von MOSS-Image wie in ComfyUIs Vorlage: TextGenerate auf dem eigenen Text-Encoder mit
    dem Enhancer-Systemprompt von OpenMOSS (MOSS_ENHANCER_SYSTEM); PreviewAny liefert den Text zurueck."""
    return {
        "1": {"class_type": "CLIPLoader", "inputs": {
            "clip_name": text_encoder, "type": "moss_image", "device": "default"}},
        "2": {"class_type": "PrimitiveStringMultiline", "inputs": {"value": MOSS_ENHANCER_SYSTEM}},
        "3": {"class_type": "TextGenerate", "inputs": {
            "clip": ["1", 0], "prompt": prompt, "max_length": 4096, "sampling_mode": "on",
            "sampling_mode.temperature": 0.7, "sampling_mode.top_k": 64, "sampling_mode.top_p": 0.95,
            "sampling_mode.min_p": 0.05, "sampling_mode.repetition_penalty": 1.0, "sampling_mode.seed": 0,
            "sampling_mode.presence_penalty": 0.0, "thinking": False, "use_default_template": True,
            "mtp": "auto", "system_prompt": ["2", 0]}},
        "4": {"class_type": "PreviewAny", "inputs": {"source": ["3", 0]}},
    }


def build_image(entry: dict[str, Any], p: dict[str, Any]) -> tuple[Graph, int]:
    wf = entry["workflow"]
    if wf == "moss_image":
        return build_moss_image(entry, p)
    if wf in BOOGU_WORKFLOWS:
        return build_boogu(entry, p)
    if wf in HIDREAM_O1_WORKFLOWS:
        return build_hidream_o1(entry, p)
    if wf == "qwen_image_edit":
        return build_qwen_image_edit(entry, p)
    if wf == "chroma":
        return build_chroma(entry, p)
    if wf == "longcat":
        return build_longcat(entry, p)
    if wf == "zimage":
        return build_zimage(entry, p)
    if wf == "krea2_turbo":
        return build_krea2(entry, p)
    if wf in ("qwen_image", "qwen_image_lightning"):
        return build_qwen_image(entry, p)
    if wf == "qwen_image21":
        return build_qwen_image21(entry, p)
    if wf in FLUX3_WORKFLOWS:
        return build_flux3(entry, p)
    d = defaults_for_entry(entry)
    seed = _seed(p)
    ids = _Ids()
    # FLUX arbeitet mit 16-Kanal-Latents und braucht einen anderen Latent-Node.
    latent_node = "EmptySD3LatentImage" if wf in ("flux", "flux-dev") else "EmptyLatentImage"

    graph: Graph = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": _ckpt(entry)}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": p["prompt"], "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode",
              "inputs": {"text": p.get("negative_prompt", ""), "clip": ["4", 1]}},
    }
    pos, neg = _apply_controlnet(graph, p, ["6", 0], ["7", 0], ["4", 2], ids)
    _image_tail(graph, p, d, seed, wf, model=["4", 0], pos=pos, neg=neg, vae=["4", 2],
                latent_node=latent_node, ids=ids)
    return graph, seed


# --------------------------------------------------------------- AUDIO

# Spitzenbegrenzer vor jedem Speichern (NVAIAudioLimiter, nvai/comfy_nodes/nvai_audio.py). Gemessen an
# ACE-Step (rohe Spitzen bis +5,7 dBFS): nach -3 dB griff er bei -1 dB nur 4 % der Zeit um mehr als 1 dB
# ein; ohne die Absenkung bei -1,5 dB 30 % (Blaskapelle), das presst hoerbar.
AUDIO_CEILING_DB = -1.0
# Videoton geht als AAC ins MP4, und AAC schwingt bei dichtem, lautem Material weiter ueber die Grenze
# als MP3: Schrei und jubelnde Menge (-7,5 LUFS) lagen mit -1 dB nach dem Dekodieren bei +0,7 dBFS
# (24.10.). Deshalb fuer Video mehr Abstand.
VIDEO_AUDIO_CEILING_DB = -2.5
# Mindestlautheit fuer erzeugten Videoton (NVAIAudioLift, nvai/comfy_nodes/nvai_audio.py; 16.12.2026): Leiser als
# -23 LUFS (EBU R128) hebt NVAI-open das ganze Stueck an, hoechstens um 36 dB und nur bis die Spitzen an
# VIDEO_AUDIO_CEILING_DB stossen. LTX-2.5 gab leise beschriebenen Szenen -35 bis -56 LUFS (kaum hoerbar), ueber
# ComfyUI wie ueber stable-diffusion.cpp; laute Szenen lagen bei -13 bis -20 LUFS und bleiben unveraendert.
VIDEO_AUDIO_MIN_LUFS = -23.0
VIDEO_AUDIO_MAX_LIFT_DB = 36.0
# H.264-Qualitaet der LTX-Videos (CRF, Preset medium). ComfyUIs SaveVideo nimmt ohne Angabe 18;
# das ergab bei 1080p nur 6 bis 13 Mbit/s (Nutzer, 24.10.: "8 Mbit, das ist zu wenig").
# Per Auftrag ueberschreibbar (GenerateVideoRequest.crf).
VIDEO_CRF = 12.0
_LIMITER_ID = "90"


def video_audio_lift(audio: list[Any]) -> dict[str, Any]:
    """Knoten fuer die Mindestlautheit von erzeugtem Videoton, vor den Limiter zu setzen (VIDEO_AUDIO_MIN_LUFS)."""
    return {"class_type": "NVAIAudioLift", "inputs": {
        "audio": audio, "min_lufs": VIDEO_AUDIO_MIN_LUFS, "ceiling_db": VIDEO_AUDIO_CEILING_DB,
        "max_gain_db": VIDEO_AUDIO_MAX_LIFT_DB}}


def build_audio(entry: dict[str, Any], p: dict[str, Any]) -> tuple[Graph, int]:
    """Audio-Graph je Workflow, vor dem Speichern immer durch den Limiter."""
    graph, seed = _audio_graph(entry, p)
    for node in list(graph.values()):
        if node["class_type"] == "SaveAudioMP3":
            graph[_LIMITER_ID] = {"class_type": "NVAIAudioLimiter", "inputs": {
                "audio": node["inputs"]["audio"], "ceiling_db": AUDIO_CEILING_DB,
                "lookahead_ms": 5.0, "release_ms": 80.0}}
            node["inputs"]["audio"] = [_LIMITER_ID, 0]
    return graph, seed


def _audio_graph(entry: dict[str, Any], p: dict[str, Any]) -> tuple[Graph, int]:
    wf = entry["workflow"]
    d = defaults_for(wf)
    seed = _seed(p)
    seconds = float(p.get("seconds", 10.0))
    ckpt = _ckpt(entry)

    common_sampler = {
        "seed": seed,
        "steps": _pick(p, d, "steps"),
        "cfg": _pick(p, d, "cfg"),
        "sampler_name": p.get("sampler") or d["sampler"],
        "scheduler": p.get("scheduler") or d["scheduler"],
        "denoise": 1.0,
    }

    if wf == "stable_audio":
        # Stable Audio konditioniert ueber Start-/Gesamtdauer statt ueber die Latent-Groesse.
        # Der Text-Encoder steckt nicht im Checkpoint und wird separat geladen.
        t5 = _file_by_target(entry, "text_encoders")
        graph: Graph = {
            "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
            "9": {"class_type": "CLIPLoader", "inputs": {"clip_name": t5, "type": "stable_audio"}},
            "2": {"class_type": "CLIPTextEncode", "inputs": {"text": p["prompt"], "clip": ["9", 0]}},
            "3": {"class_type": "CLIPTextEncode",
                  "inputs": {"text": p.get("negative_prompt", ""), "clip": ["9", 0]}},
            "4": {"class_type": "ConditioningStableAudio", "inputs": {
                "positive": ["2", 0], "negative": ["3", 0],
                "seconds_start": 0.0, "seconds_total": seconds,
            }},
            "5": {"class_type": "EmptyLatentAudio", "inputs": {"seconds": seconds, "batch_size": 1}},
            "6": {"class_type": "KSampler", "inputs": {
                **common_sampler,
                "model": ["1", 0], "positive": ["4", 0], "negative": ["4", 1],
                "latent_image": ["5", 0],
            }},
            "7": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["6", 0], "vae": ["1", 2]}},
            "8": {"class_type": "SaveAudioMP3",
                  "inputs": {"audio": ["7", 0], "filename_prefix": "nvai_audio", "quality": "V0"}},
        }
        return graph, seed

    if wf == "stable_audio_3":
        # Wie ComfyUIs Vorlage audio_stable_audio_3_medium: Modell und VAE aus dem Checkpoint, der
        # Text-Encoder (T5Gemma) separat; die Laenge steht nur im Latent, ohne
        # ConditioningStableAudio. Den Prompt-Ausbau der Vorlage (Qwen3.5-2B) uebernimmt NVAI-open nicht.
        te = _file_by_target(entry, "text_encoders")
        # Trainiert auf "... BPM: X. Length: Y seconds": die Laenge passend zur Dauer setzen,
        # eine abweichende Angabe im Prompt ersetzen.
        text = re.sub(r"[\s.]*Length:\s*\d+(?:[.,]\d+)?\s*(?:seconds|secs?|s)\b\.?\s*$", "",
                      p["prompt"].strip(), flags=re.I).rstrip(" .")
        text = f"{text}. Length: {round(seconds)} seconds"
        graph = {
            "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
            "9": {"class_type": "CLIPLoader", "inputs": {"clip_name": te, "type": "stable_audio"}},
            "2": {"class_type": "CLIPTextEncode", "inputs": {"text": text, "clip": ["9", 0]}},
            "3": {"class_type": "CLIPTextEncode",
                  "inputs": {"text": p.get("negative_prompt", ""), "clip": ["9", 0]}},
            "5": {"class_type": "EmptyLatentAudio", "inputs": {"seconds": seconds, "batch_size": 1}},
            "6": {"class_type": "KSampler", "inputs": {
                **common_sampler,
                "model": ["1", 0], "positive": ["2", 0], "negative": ["3", 0],
                "latent_image": ["5", 0],
            }},
            "7": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["6", 0], "vae": ["1", 2]}},
            "8": {"class_type": "SaveAudioMP3",
                  "inputs": {"audio": ["7", 0], "filename_prefix": "nvai_audio", "quality": "V0"}},
        }
        return graph, seed

    raise ValueError(t(f"Kein Audio-Builder für Workflow '{wf}'",
                       f"No audio builder for workflow '{wf}'"))


# --------------------------------------------------------------- VIDEO

# Bilderraster (Schritt, Rest) fuer Workflows, deren Builder nicht in dieser Datei steht (MODULE_BUILDERS).
FRAME_GRID: dict[str, tuple[int, int]] = {}


# Bildrate, für die ein Videomodell gebaut ist, und die Länge beim Wechsel auf das Modell, wo der Katalogeintrag selbst
# nichts nennt (seit 1.9.16; registry.features_for). Vorher fehlte die Angabe: Studio und Agenten rechneten Wan 2.2 TI2V,
# Kandinsky 5 und Mochi mit 16 Bildern je Sekunde, also in Zeitlupe, und Generieren behielt die Bildrate des Modells davor.
# Laut Modellkarten: Wan 2.2 TI2V 720p mit 24, Kandinsky 5 Lite 121 Bilder mit 24, Mochi 1 mit 30 und höchstens 163 Bilder.
VIDEO_FPS = {"wan22_ti2v": 24, "wan22_ti2v_sdcpp": 24, "ltx25": 24, "ltx25_sdcpp": 24, "ltx23": 24, "ltxv_t2v": 24,
             "kandinsky5_t2v": 24, "kandinsky5_t2v_distilled": 24, "kandinsky5_i2v": 24, "mochi": 30}
VIDEO_FRAMES = {"ltx25": 121, "wan22_ti2v": 121, "kandinsky5_t2v": 121, "kandinsky5_t2v_distilled": 121,
                "kandinsky5_i2v": 121, "ltx23": 97, "ltxv_t2v": 97}
VIDEO_MAX_FRAMES = {"mochi": 163}


def video_fps(workflow: str | None) -> int:
    return VIDEO_FPS.get(workflow or "", 16)


def frame_grid(workflow: str | None) -> tuple[int, int]:
    """Bilderraster eines Videomodells als (Schritt, Rest): Bilder = Schritt * n + Rest."""
    if workflow in FRAME_GRID:
        return FRAME_GRID[workflow]
    return (8 if workflow in ("ltxv_t2v", "ltx25", "ltx23", "ltx25_sdcpp") else 6 if workflow == "mochi" else 4), 1


def normalize_frames(frames: int, workflow: str) -> int:
    """Wan und Kandinsky brauchen 4n+1 Frames, LTX 8n+1, Mochi 6n+1; FRAME_GRID nennt weitere."""
    grid, rest = frame_grid(workflow)
    if workflow in FRAME_GRID:
        return max(0, round((frames - rest) / grid)) * grid + rest
    return max(1, round((frames - 1) / grid)) * grid + 1


def frames_to_fill(seconds: float, fps: float, workflow: str | None) -> int:
    """Die kleinste Bildzahl auf dem Raster des Modells, die eine Szene dieser Länge ganz füllt (Studio)."""
    grid, rest = frame_grid(workflow)
    if rest == 1:
        need = seconds * fps  # wie seit 0.5.26: glatte Sekunden plus das eine Bild (4 s mit 24 fps: 97)
    else:
        # Bis 0,05 s darf fehlen: „5,2 s“ meint die 124 Bilder von MiniMax H3 (5,167 s) und nicht die nächste Stufe (141
        # Bilder, ein Siebtel mehr Rechenzeit; bei 7,3 s wäre sie auf 16 GB zu lang). Export und Vorschau halten dort das
        # letzte Bild (studio_render.HOLD_S, frontend/src/studio/time.ts)
        need = (seconds - 0.05) * fps - rest
    return max(1, math.ceil(need / grid - 1e-6)) * grid + rest



# Feste Sigmas der destillierten LTX-2.5-Vorlagen (ComfyUI): Standard (video_ltx2_5_{t2v,i2v}.json)
# rechnet die erste Stufe auf halber Aufloesung und nach dem Hochskalieren eine zweite; DFR
# (video_ltx2_5_dfr_i2v.json) hat eigene Sigmas fuer die Detailstufe und die zeitliche Stufe.
LTX25_SIGMAS_1 = "1.0, 0.99375, 0.9875, 0.98125, 0.975, 0.909375, 0.725, 0.421875, 0.0"
LTX25_SIGMAS_2 = "0.85, 0.7250, 0.4219, 0.0"
LTX25_SIGMAS_DFR2 = "0.909375, 0.725, 0.421875, 0.0"
LTX25_SIGMAS_DFR3 = "0.975, 0.909375, 0.725, 0.421875, 0.0"
LTX25_MAX_SECONDS = 20.0
# Latent-Kette (seit 0.5.17): So viele Bilder des vorigen Clips stehen fest am Anfang des neuen (1 + 3 x 8 = 4
# Latent-Bilder, wie Lightricks' ltx-pipelines verketten). Gemessen 30.10.: Die Naht ragte dann nur 1,4-1,6-fach ueber
# die Nachbarschritte (harter Schnitt 1,9-2,5-fach).
LTX25_CARRY_FRAMES = 25
# Obergrenze der API (schemas.GenerateVideoRequest.frames): 20 s bei 24 fps, 16 s bei 30 fps.
LTX25_MAX_FRAMES = 481
# Kompression des Startbilds vor LTX (LTXVPreprocess), seit 1.9.2 33 wie der offizielle I2V-Workflow (vorher 18). Gemessen
# an drei Fahrzeug-Einstellungen (gleiche Seeds): Bewegung im Bild 1,3- bis 2,7-mal, Hintergrund 1,4- bis 3,5-mal so groß,
# ohne neue Verformungen, Gesicht gleich stabil, gleiche Rechenzeit. Höher löst das Video stärker vom Startbild, 0 hält
# sich am engsten daran; je Auftrag wählbar (img_compression).
LTX_IMG_COMPRESSION = 33
# Detail-Keyframes im DFR-Weg: einer je 24 Frames (eine Sekunde bei 24 fps), wie in der Vorlage.
LTX25_KEYFRAME_INTERVAL = 24
# Gekacheltes Dekodieren (gemessen RTX 5060 Ti, 1080p, 121 Bilder): Kacheln 512, Blöcke 64 Bilder mit 16 Bildern
# Überlappung 83 s; mit 8 Bildern Überlappung (wie im DFR-Weg) 70 s. Berichtigt 5.12.2026: An den Blockgrenzen (Bild
# 56 und 112) wechselten Gesicht und Feinzeichnung, das Bild dort war eine Überlagerung; deshalb dekodiert LTX-2.5
# jetzt mit LTX_DECODE_NODE, und diese Werte gelten nur noch ohne ihn. Kacheln 1024 brauchten in einem frisch
# gestarteten ComfyUI 61 s, im laufenden ComfyUI der Installation aber 245-248 s (dreimal hintereinander, 30.11.; mit
# 512 im selben Zustand 71 s): sie brauchen bis 14,5 GiB und hängen vom Speicherzustand ab. Deshalb bleibt es bei 512.
# Mit 128er-Blöcken liefen 1024er Kacheln über 16 GB (3 h statt 1 min): größer nie ohne Messung im laufenden ComfyUI.
LTX25_DECODE_T_OVERLAP = 8
LTX25_DECODE_TILE = 512


def ltx_frames_for_seconds(seconds: float, fps: float, at_least: bool = False) -> int:
    """Frames fuer `seconds` Sekunden auf dem 8n+1-Raster von LTX, 9 bis LTX25_MAX_FRAMES.

    Der naechste Wert (5 s bei 24 fps = 121 Frames, wie die Weboberflaeche); mit at_least mindestens so lang
    (frames / fps >= seconds), fuer einen vorgegebenen Ton, der ganz hineinpassen soll (seit 0.5.26; vorher
    hoechstens so lang, dann fehlten bis zu 7 Bilder, also bis 0,29 s vom Satzende). Bis 20 ms Ueberhang zaehlen
    nicht (seit 1.9.5): Ein Songausschnitt von 49 Bildern hatte 2 Samples mehr (98002 statt 98000 bei 48 kHz), und das
    Aufrunden machte 57 Bilder daraus, jeder Song-Clip 0,33 s zu lang.
    """
    steps = (seconds * fps - 1) / 8
    n = math.ceil(steps - 0.02 * fps / 8) if at_least else int(steps + 0.5)
    return max(9, min(LTX25_MAX_FRAMES, 1 + n * 8))


# Lippen zum vorgegebenen Ton (seit 1.11.0): LTX-2.5 bewegt den Mund früher, als der Ton es sagt, je nach Clip 90 bis 250 ms
# (gegen eine echte Aufnahme desselben Satzes, an den Lauten P, B und M und beim Singen), auf jeder Karte und mit jedem Seed;
# Zeitlagen, Mel und Ablauf sind dieselben wie in Lightricks' Referenz, es liegt am Modell. Es hört deshalb eine spätere Kopie.
# Der Wert hält jeden gemessenen Clip im unauffälligen Bereich: zu früh fällt ab rund 125 ms auf, zu spät schon ab 45 ms.
LTX25_LIP_DELAY_MS = 130
# Wer zum Song spielt statt zu singen (Studio: „nur Begleitung“): Mit dem Ausgleich für Lippen kam jeder Aufschlag 47 bis
# 119 ms nach dem Schlag (Kochlöffel und Hände am Bild gemessen, 28.12.2026), mit 65 ms saß er auf 17 bis 57 ms genau
LTX25_BEAT_DELAY_MS = 65


def lip_delay_ms(p: dict[str, Any]) -> int:
    """So viele Millisekunden später hört LTX-2.5 einen vorgegebenen Ton (p.lip_delay_ms; leer = gemessene Vorgabe)."""
    if not p.get("audio_asset_id"):
        return 0
    given = p.get("lip_delay_ms")
    return max(0, int(given if given is not None else LTX25_LIP_DELAY_MS))


# Layout-To-Render: Sigmas der zwei Stufen aus Lightricks' Workflow (destilliert, 8 und 3 Schritte)
LAYOUT_SIGMAS_1 = "1.0, 0.99375, 0.9875, 0.98125, 0.975, 0.909375, 0.725, 0.421875, 0.0"
LAYOUT_SIGMAS_2 = "0.909375, 0.725, 0.421875, 0.0"
# Im Video tauschen (seit 1.8.7): Bewegung übernehmen wie Lightricks' Union-Control-Workflow für LTX-2.5 (Stufe 2 ab
# 0,909); SDPose als eingebauter Posenleser (Comfy-Org/SDPose, MIT)
POSE_SIGMAS_2 = "0.909375, 0.725, 0.421875, 0.0"
POSE_CHECKPOINT = "sdpose_wholebody_fp16.safetensors"
POSE_DRAW = {"draw_body": True, "draw_hands": True, "draw_face": True, "draw_feet": True, "stick_width": 4, "face_point_size": 3,
             "score_threshold": 0.3, "draw_head": True}
POSE_DETECTOR = "rt_detr_v4-x-hgnet_fp16.safetensors"  # findet die Personen, wenn es mehrere sind


class _LTX:
    """Graph fuer LTX-2.5 (und LTX-2.3): Bild und Ton in einem Latent, nach ComfyUIs Vorlagen.

    Wege, gewaehlt aus den Parametern (jobs._txt2video legt Bild- und Tondateien in ComfyUIs input/):
      Standard   Zwei Stufen wie video_ltx2_5_{t2v,i2v}.json: halbe Aufloesung (8 feste Sigmas),
                 Latent hochskalieren, nachrechnen (3). Mit Startbild setzt LTXVImgToVideoInplace es
                 in beiden Stufen als ersten Frame ein (Staerke 0,7, dann 1,0).
      Endbild    end_image, mit oder ohne start_image (Schleife: dasselbe Bild an beiden Enden): eine
                 Stufe in voller Aufloesung, die Bilder als Fuehrung an Frame 0 und -1 (LTXVAddGuide,
                 0,7), danach LTXVCropGuides -- wie video_ltx2_5_flf2v.json.
      Voll       quality=full (nur API, Versuch): derselbe einstufige Weg ohne Endbild. Gemessen 24.10.
                 (Che, 1080p, gleicher Seed): nicht durchgehend schaerfer als Standard (Gesicht bei
                 0,5 s +39 %, bei 3 s -30 % Kantenschaerfe), aber 56 % laenger (430 statt 275 s). Der
                 Schaerfegewinn beim Koenig (+37 %) kam vom scharfen Endbild, nicht von der einen Stufe.
      DFR        Drei Stufen wie video_ltx2_5_dfr_i2v.json: halbe Aufloesung mit Detail-Keyframes
                 (einer je Sekunde), doppelte mit dem Detail-IC-LoRA und Stufe 1 als Referenz,
                 auf Wunsch zeitlich verdoppelt (24 -> 48 fps, Ton bleibt der aus Stufe 2).
    Fuer alle Wege: auto_duration (LTXVDurationPredictor waehlt die Laenge aus dem Prompt),
    audio_input (vorgegebener Ton, eingefroren -- das Bild richtet sich danach; ins MP4 kommt das
    Original) und motion_speed (Zeitlupe: das Modell sieht fps / speed, abgespielt wird mit fps --
    darauf ist die Slow-Motion-LoRA von Lightricks trainiert).
    """

    def __init__(self, entry: dict[str, Any], p: dict[str, Any], seed: int, width: int, height: int,
                 frames: int, fps: float) -> None:
        self.entry, self.p, self.seed, self.fps = entry, p, seed, float(fps)
        self.is23 = entry["workflow"] == "ltx23"
        # Die erste Stufe rechnet auf halber Groesse, und die muss auf dem 32er-Raster liegen.
        self.w = max(256, int(width) // 64 * 64)
        self.h = max(256, int(height) // 64 * 64)
        self.frames = frames
        speed = float(p.get("motion_speed") or 1.0)
        self.cond_fps = self.fps / min(max(speed, 0.02), 1.0)
        self.g: Graph = {}
        self.ids = _Ids(start=40)
        self.audio_in: Ref | None = None
        self.frozen_audio: Ref | None = None
        self._images: dict[str, Ref] = {}

    def add(self, cls: str, **inputs: Any) -> str:
        nid = self.ids()
        self.g[nid] = {"class_type": cls, "inputs": inputs}
        return nid

    # -- Lader, Text, Laenge, Ton, Bilder ----------------------------------------------------
    def _common(self) -> None:
        e = self.entry
        self.upscaler = self.add("LatentUpscaleModelLoader",
                                 model_name=_file_by_target(e, "latent_upscale_models", "spatial"))
        if self.is23:
            # LTX-2.3 (Vorlage video_ltx2_3_*): dev-Checkpoint mit Bild- und Ton-VAE; die destillierte
            # LoRA mit 0,5 macht daraus die schnelle Fassung, Gemma 3 laedt seine Projektion aus
            # demselben Checkpoint.
            ckpt = _file_by_target(e, "checkpoints")
            loader = self.add("CheckpointLoaderSimple", ckpt_name=ckpt)
            self.model: Ref = [self.add("LoraLoaderModelOnly", model=[loader, 0],
                                        lora_name=_file_by_target(e, "loras"), strength_model=0.5), 0]
            self.clip: Ref = [self.add("LTXAVTextEncoderLoader",
                                       text_encoder=_file_by_target(e, "text_encoders"),
                                       ckpt_name=ckpt, device="default"), 0]
            self.audio_vae: Ref = [self.add("LTXVAudioVAELoader", ckpt_name=ckpt), 0]
            self.vae: Ref = [loader, 2]
        else:
            self.model = [self.add("UNETLoader", unet_name=_file_by_target(e, "diffusion_models"),
                                   weight_dtype="default"), 0]
            self.clip = [self.add("CLIPLoader", clip_name=_file_by_target(e, "text_encoders"),
                                  type="ltxv"), 0]
            self.vae = [self.add("VAELoader", vae_name=_file_by_target(e, "vae", "video")), 0]
            self.audio_vae = [self.add("VAELoader", vae_name=_file_by_target(e, "vae", "audio")), 0]
        if self.p.get("int8_attention"):
            # Dichte Attention in INT8 (comfy-kitchen, ComfyUIs "Model Attention Backend"), auch mit Maske (Endbild,
            # Schleife). Gemessen RTX 5060 Ti, 1080p 5 s Standard: 168 statt 209 s, Stufe 2 48 statt 83 s; der
            # Kernel allein 2,9-mal so schnell wie cuDNN. Gesichter, Bildaufbau, Schaerfe und Unruhe gleichwertig.
            self.model = [self.add("ModelAttentionBackend", model=self.model,
                                   attention="comfy kitchen attention"), 0]
        if self.p.get("sparse_attention") == "spark-attn":
            # Spark (ComfyUI ab 0.50), hinter der INT8-Attention: greift ab 12 288 Token, also in Stufe 2 (1080p, 5 s: 32 640);
            # mit Maske (Endbild, Schleife) rechnet der Knoten von selbst dicht. Werte bei LTX25_FEATURES in catalog.py
            from . import minimax
            self.model = [self.add("BlockSparseAttention", model=self.model, **minimax.spark_inputs()), 0]
        self.pos_text = self.add("CLIPTextEncode", text=self.p["prompt"], clip=self.clip)
        self.neg_text = self.pos_text  # cfg 1: ComfyUI rechnet die Gegenprobe nicht, sie zu kodieren kostete 2,5 s
        name = self.p.get("audio_input")
        if name:
            # Ton vorgegeben: auf die Videolaenge kuerzen (LTXVEmptyLatentAudio rechnet mit
            # frames / fps), kodieren und einfrieren -- er wird nicht entrauscht, das Bild folgt ihm.
            load = self.add("LoadAudio", audio=name)
            trim = self.add("TrimAudioDuration", audio=[load, 0], start_index=0.0,
                            duration=round(self.frames / self.fps, 3))
            heard = trim
            if self.p.get("audio_guide"):
                # Lippen (seit 1.11.0): Das Modell hört die spätere Kopie (lip_delay_ms), ins MP4 kommt der Ton selbst
                late = self.add("LoadAudio", audio=self.p["audio_guide"])
                heard = self.add("TrimAudioDuration", audio=[late, 0], start_index=0.0,
                                 duration=round(self.frames / self.fps, 3))
            enc = self.add("LTXVAudioVAEEncode", audio=[heard, 0], audio_vae=self.audio_vae)
            self.frozen_audio = [self.add("LTXVFreezeLatent", latent=[enc, 0]), 0]
            self.audio_in = [trim, 0]

    def layout(self, start_image: str | None) -> Graph:
        """Layout-To-Render (IC-LoRA, seit 0.5.36) wie Lightricks' Workflow LTX-2.5_ICLoRA_Layout_To_Render_Two_Stage
        _Distilled: Das Layout-Video (grobe Ton- oder Kloetzchen-Animation) gibt Kamera, Bewegung und Lage vor und geht
        an Bild 0 ein (frame_idx 0, gestreckt), das Startbild als Einzelbild-Referenz (frame_idx -1, mittig) Look,
        Licht und Material. Stufe 1 in halber Groesse mit dem Verkleinerungsfaktor, den der Lader aus der LoRA liest,
        8 Sigmas; Stufe 2 nach dem x2-Latent-Upscaler mit Faktor 1 und 3 Sigmas; euler_ancestral, CFG 1, Fuehrungen nach
        jeder Stufe abgeschnitten, gekachelt dekodiert. Ohne Ton (der Workflow erzeugt keinen)."""
        self._common()
        e, p = self.entry, self.p
        lora = self.add("LTXICLoRALoaderModelOnly", model=self.model,
                        lora_name=_file_by_target(e, "loras", "layout-to-render"), strength_model=1.0)
        model, factor = [lora, 0], [lora, 1]
        cond = self.add("LTXVConditioning", positive=[self.pos_text, 0], negative=[self.neg_text, 0],
                        frame_rate=self.cond_fps)
        w1, h1 = self.w // 2, self.h // 2
        video = self.add("LoadVideo", file=p["guide_video"])
        comps = self.add("GetVideoComponents", video=[video, 0])
        cut = self.add("ImageFromBatch", image=[comps, 0], batch_index=0, length=self.frames)
        layout = [self.add("ImageScale", image=[cut, 0], upscale_method="lanczos", width=w1, height=h1,
                           crop="center"), 0]
        look = [self.add("LoadImage", image=start_image), 0] if start_image else None

        def guides(pos: Ref, neg: Ref, latent: Ref, ldf: Ref | float) -> tuple[Ref, Ref, Ref]:
            common = {"vae": self.vae, "strength": 1.0, "latent_downscale_factor": ldf, "use_tiled_encode": False,
                      "tile_size": 256, "tile_overlap": 64, "use_streaming": False, "tile_frames": 97}
            g = self.add("LTXAddVideoICLoRAGuide", positive=pos, negative=neg, latent=latent, image=layout,
                         frame_idx=0, crop="disabled", **common)
            pos, neg, latent = [g, 0], [g, 1], [g, 2]
            if look is not None:
                g = self.add("LTXAddVideoICLoRAGuide", positive=pos, negative=neg, latent=latent, image=look,
                             frame_idx=-1, crop="center", **common)
                pos, neg, latent = [g, 0], [g, 1], [g, 2]
            return pos, neg, latent

        noise = self.add("RandomNoise", noise_seed=self.seed)
        sampler = self.add("KSamplerSelect", sampler_name="euler_ancestral")
        empty = self.add("EmptyLTXVLatentVideo", width=w1, height=h1, length=self.frames, batch_size=1)
        pos, neg, lat = guides([cond, 0], [cond, 1], [empty, 0], factor)
        guider = self.add("CFGGuider", model=model, positive=pos, negative=neg, cfg=1.0)
        sig1 = self.add("ManualSigmas", sigmas=LAYOUT_SIGMAS_1)
        out1 = self.add("SamplerCustomAdvanced", noise=[noise, 0], guider=[guider, 0], sampler=[sampler, 0],
                        sigmas=[sig1, 0], latent_image=lat)
        crop1 = self.add("LTXVCropGuides", positive=pos, negative=neg, latent=[out1, 0])
        up = self.add("LTXVLatentUpsampler", samples=[crop1, 2], upscale_model=[self.upscaler, 0], vae=self.vae)
        pos2, neg2, lat2 = guides([cond, 0], [cond, 1], [up, 0], 1.0)
        guider2 = self.add("CFGGuider", model=model, positive=pos2, negative=neg2, cfg=1.0)
        sig2 = self.add("ManualSigmas", sigmas=LAYOUT_SIGMAS_2)
        out2 = self.add("SamplerCustomAdvanced", noise=[noise, 0], guider=[guider2, 0], sampler=[sampler, 0],
                        sigmas=[sig2, 0], latent_image=lat2)
        crop2 = self.add("LTXVCropGuides", positive=pos2, negative=neg2, latent=[out2, 0])
        dec = self.decode([crop2, 2], 512, 128, 32)
        vid = self.add("CreateVideo", images=[dec, 0], fps=self.fps)
        crf = p.get("crf")
        self.add("SaveVideo", video=[vid, 0], filename_prefix="nvai_video", format="mp4",
                 **{"format.codec": "h264", "format.codec.encoding": "re-encode",
                    "format.codec.encoding.crf": float(VIDEO_CRF if crf is None else crf)})
        return self.g

    def pose_frames(self, name: str, width: int, height: int) -> Ref:
        """Skelett-Video aus einem Bewegungsvideo (seit 1.8.7): SDPose (eingebaut in ComfyUI, MIT) liest Körper, Hände,
        Gesicht und Füße je Bild und zeichnet sie wie OpenPose, so wie Union-Control sie gelernt hat (Lightricks nimmt
        dafür DWPose)."""
        video = self.add("LoadVideo", file=name)
        comps = self.add("GetVideoComponents", video=[video, 0])
        cut = self.add("ImageFromBatch", image=[comps, 0], batch_index=0, length=self.frames)
        scaled = self.add("ImageScale", image=[cut, 0], upscale_method="lanczos", width=width, height=height,
                          crop="center")
        ckpt = self.add("CheckpointLoaderSimple", ckpt_name=POSE_CHECKPOINT)
        keys = self.add("SDPoseKeypointExtractor", model=[ckpt, 0], vae=[ckpt, 2], image=[scaled, 0], batch_size=16)
        return [self.add("SDPoseDrawKeypoints", keypoints=[keys, 0], **POSE_DRAW), 0]

    def pose(self, start_image: str | None) -> Graph:
        """Bewegung übernehmen (seit 1.8.7) wie Lightricks' LTX-2.5_ICLoRA_Union_Control_Distilled: Das Skelett-Video
        aus p["motion_video"] führt über das Union-Control-IC-LoRA (für LTX-2.3 trainiert, Lightricks setzt es mit 2.5
        ein) an Bild 0, das Startbild sitzt in beiden Stufen fest als erstes Bild (1,0). Stufe 1 in halber Größe,
        8 Sigmas, Führung danach abgeschnitten; Stufe 2 nach dem Latent-Upscaler mit 4 Sigmas ab 0,909. Ton erzeugt
        LTX aus dem Prompt, mit p["audio_input"] bleibt der vorgegebene."""
        self._common()
        lora = self.add("LTXICLoRALoaderModelOnly", model=self.model,
                        lora_name=_file_by_target(self.entry, "loras", "union-control"), strength_model=1.0)
        model, factor = [lora, 0], [lora, 1]
        cond = self.conditioning()
        w1, h1 = self.w // 2, self.h // 2
        drawn = self.p.get("pose_video")   # Skelett aus einem früheren Lauf (pose_graph)
        skeleton = self.clip_frames(drawn) if drawn else self.pose_frames(self.p["motion_video"], w1, h1)
        keep = bool(self.p.get("keep_mask"))
        image = self.image(start_image, crop="disabled" if keep else "center") if start_image else None
        video = self.held([self.add("EmptyLTXVLatentVideo", width=w1, height=h1, length=self.frames, batch_size=1), 0], image)
        guide = self.add("LTXAddVideoICLoRAGuide", positive=[cond, 0], negative=[cond, 1], vae=self.vae,
                         latent=video, image=skeleton, frame_idx=0, strength=1.0, latent_downscale_factor=factor,
                         crop="disabled", use_tiled_encode=False, tile_size=256, tile_overlap=64, use_streaming=False,
                         tile_frames=97)
        pos, neg = [guide, 0], [guide, 1]
        sampler = self.add("KSamplerSelect", sampler_name="euler_ancestral")
        guider = self.add("CFGGuider", model=model, positive=pos, negative=neg, cfg=1.0)
        av1 = self.add("LTXVConcatAVLatent", video_latent=[guide, 2], audio_latent=self.audio_latent(self.frames))
        sep1 = self.sample([av1, 0], LTX25_SIGMAS_1, guider, sampler, self.seed)
        crop = self.add("LTXVCropGuides", positive=pos, negative=neg, latent=[sep1, 0])
        up = self.add("LTXVLatentUpsampler", samples=[crop, 2], upscale_model=[self.upscaler, 0], vae=self.vae)
        video2 = self.held([up, 0], image)
        guider2 = self.add("CFGGuider", model=model, positive=[crop, 0], negative=[crop, 1], cfg=1.0)
        av2 = self.add("LTXVConcatAVLatent", video_latent=video2, audio_latent=self.frozen_audio or [sep1, 1])
        sep2 = self.sample([av2, 0], POSE_SIGMAS_2, guider2, sampler, self.seed + 1)
        return self.finish([sep2, 0], [sep2, 1], self.fps)

    def clip_frames(self, name: str) -> Ref:
        """Bilder eines abgelegten Videos (je Datei ein Ladeknoten)"""
        if name not in self._images:
            load = self.add("LoadVideo", file=name)
            self._images[name] = [self.add("GetVideoComponents", video=[load, 0]), 0]
        return self._images[name]

    def held(self, latent: Ref, image: Ref | None) -> Ref:
        """Das Startbild fest als erstes Bild. Mit p["keep_mask"] (seit 1.12.4) bleibt dazu der Clip aus p["motion_video"] überall
        stehen, wo die Maske schwarz ist; gerechnet wird nur ihr weißer Bereich (comfy_nodes/nvai_keep.py)."""
        if self.p.get("keep_mask"):
            return [self.add("NVAIKeepClip", latent=latent, vae=self.vae, frames=self.clip_frames(self.p["motion_video"]),
                             redo=self.clip_frames(self.p["keep_mask"]), **({"image": image} if image is not None else {})), 0]
        if image is None:
            return latent
        return [self.add("LTXVImgToVideoInplace", vae=self.vae, image=image, latent=latent, strength=1.0, bypass=False), 0]

    def length(self) -> Ref | int:
        """Frames als Zahl oder, mit auto_duration, vom Laengenkopf aus dem Prompt (8n+1)."""
        if not self.p.get("auto_duration") or self.audio_in is not None:
            return self.frames
        head = self.add("ModelPatchLoader", name=_file_by_target(self.entry, "model_patches"))
        pred = self.add("LTXVDurationPredictor", model=self.model, positive=[self.pos_text, 0],
                        duration_head=[head, 0], frame_rate=self.fps, min_seconds=1.0,
                        max_seconds=min(LTX25_MAX_SECONDS, (LTX25_MAX_FRAMES - 1) / self.fps))
        return [pred, 0]

    def audio_latent(self, length: Ref | int) -> Ref:
        if self.frozen_audio is not None:
            return self.frozen_audio
        return [self.add("LTXVEmptyLatentAudio", frames_number=length, frame_rate=int(round(self.fps)),
                         batch_size=1, audio_vae=self.audio_vae), 0]

    def img_compression(self) -> int:
        """Kompression des Startbilds (LTXVPreprocess), seit 1.9.2 Vorgabe LTX_IMG_COMPRESSION (33, wie der offizielle
        I2V-Workflow) statt fest 18 und je Auftrag wählbar (img_compression)."""
        value = self.p.get("img_compression")
        return LTX_IMG_COMPRESSION if value is None else max(0, min(100, int(value)))

    def image(self, name: str, crop: str = "center") -> Ref:
        """Bild auf Zielgroesse, mit der Kompression, auf die LTX trainiert ist (LTXVPreprocess)."""
        if name not in self._images:
            load = self.add("LoadImage", image=name)
            scale = self.add("ImageScale", image=[load, 0], upscale_method="lanczos",
                             width=self.w, height=self.h, crop=crop)
            self._images[name] = [self.add("LTXVPreprocess", image=[scale, 0],
                                           img_compression=self.img_compression()), 0]
        return self._images[name]

    def carry(self) -> Ref | None:
        """Latent-Kette (seit 0.5.17): die letzten Bilder des vorigen Clips als Stapel (LoadVideo), auf Zielgroesse.
        LTXVImgToVideoInplace kodiert einen Stapel als Video und schreibt die ersten Latent-Bilder fest (25 Bilder =
        4 Latent-Bilder); so setzt der Clip die Bewegung fort statt bei einem Standbild neu anzufangen. Ohne
        LTXVPreprocess: Das sind schon Videobilder, die Kompression fuer Einzelbilder braeuchten sie nicht. Ohne
        Beschnitt (seit 1.9.16): Beim Anfuegen wird das Stueck auf das Format des Videos zurueckskaliert, dann decken sich
        beide genau (1920 x 1080 rechnet als 1920 x 1088)."""
        name = self.p.get("carry_video")
        if not name:
            return None
        if "carry" not in self._images:
            load = self.add("LoadVideo", file=name)
            parts = self.add("GetVideoComponents", video=[load, 0])
            self._images["carry"] = [self.add("ImageScale", image=[parts, 0], upscale_method="bicubic",
                                              width=self.w, height=self.h, crop="disabled"), 0]
        return self._images["carry"]

    def conditioning(self) -> str:
        return self.add("LTXVConditioning", positive=[self.pos_text, 0], negative=[self.neg_text, 0],
                        frame_rate=self.cond_fps)

    def sample(self, av: Ref, sigmas: str, guider: str, sampler: str, seed: int, stage: str = "",
               label: str = "") -> str:
        """Eine Stufe entrauschen. Mit `stage` und Zwischenständen (p["resume_dir"], seit 1.6.0, resume.py): Ist die
        Stufe schon gesichert, lädt der Graph sie, statt zu rechnen (ComfyUI führt dann auch nichts davor aus, was nur
        sie brauchte); sonst sichert NVAILatentCheckpoint ihr Ergebnis. `label` („1/2“) zeigt die Oberfläche.
        Aus einem Entwurf (p["stage_latent"], seit 1.10.0, drafts.py) kommt die erste Stufe fertig."""
        if self.p.get("stage_latent") and stage in ("s1", "d1"):
            load = self.add(LOAD_CHECKPOINT_NODE, path=self.p["stage_latent"])
            return self.add("LTXVSeparateAVLatent", av_latent=[load, 0])
        stage_tag = (resume.tag(self.entry["id"], self.p, stage, sigmas=sigmas, seed=seed)
                     if stage and self.p.get("resume_dir") else "")
        done = resume.saved(self.p, stage, stage_tag) if stage_tag else None
        if done:
            load = self.add(LOAD_CHECKPOINT_NODE, path=done)
            return self.add("LTXVSeparateAVLatent", av_latent=[load, 0])
        noise = self.add("RandomNoise", noise_seed=seed)
        sig = self.add("ManualSigmas", sigmas=sigmas)
        samp = self.add("SamplerCustomAdvanced", noise=[noise, 0], guider=[guider, 0],
                        sampler=[sampler, 0], sigmas=[sig, 0], latent_image=av)
        out: Ref = [samp, 0]
        if stage_tag:
            out = [self.add(CHECKPOINT_NODE, latent=out, path=resume.stage_path(self.p, stage), tag=stage_tag,
                            label=label), 0]
        return self.add("LTXVSeparateAVLatent", av_latent=out)

    def decode(self, video: Ref, tile: int, temporal_size: int, temporal_overlap: int) -> str:
        """Video-Latent zu Bildern. LTX-2.5 mit NVAILTXDecode, wenn das laufende ComfyUI ihn kennt (jobs setzt dann
        p["seamless_decode"]): ein Rauschen für das ganze Video, zeitlich am Stück, räumlich ohne Nähte. Sonst
        ComfyUIs VAEDecodeTiled wie bisher (bei LTX-2.5 mit Nähten an den Zeitblöcken, siehe LTX_DECODE_NODE)."""
        if self.p.get("fast_decode") and not self.is23:
            # Schnell dekodieren (seit 1.7.0): Faltungs-VAE, zeitlich am Stück (in Zeitblöcken hätte es dieselben
            # Nähte an Bild 56/112); ohne den eigenen Knoten über VAEDecodeTiled mit einem Block länger als das Video
            conv: Ref = [self.add("VAELoader", vae_name=LTX25_CONV_VAE), 0]
            if self.p.get("seamless_decode"):
                # die Kacheln gelten nur, wenn das ganze Bild nicht in den Grafikspeicher passt
                return self.add(LTX_DECODE_NODE, samples=video, vae=conv, tile_size=LTX25_DECODE_TILE, overlap=128,
                                temporal_size=0)
            return self.add("VAEDecodeTiled", samples=video, vae=conv, tile_size=tile, overlap=128 if tile >= 512 else 64,
                            temporal_size=4096, temporal_overlap=8)
        if self.p.get("seamless_decode") and not self.is23:
            return self.add(LTX_DECODE_NODE, samples=video, vae=self.vae, **LTX25_SEAMLESS)
        return self.add("VAEDecodeTiled", samples=video, vae=self.vae, tile_size=tile, overlap=64,
                        temporal_size=temporal_size, temporal_overlap=temporal_overlap)

    def finish(self, video: Ref, audio_latent: Ref, fps_out: float, temporal_overlap: int | None = None) -> Graph:
        # LTX-2.3 wie bisher (nicht nachgemessen): Kacheln 512, im Standardweg 16 Bilder Überlappung
        if temporal_overlap is None:
            temporal_overlap = 16 if self.is23 else LTX25_DECODE_T_OVERLAP
        tile = 512 if self.is23 else LTX25_DECODE_TILE
        dec = self.decode(video, tile, 64, temporal_overlap)
        if self.audio_in is not None:
            audio = self.audio_in  # vorgegebener Ton: unveraendert ins MP4
        else:
            # Wie jede Audioausgabe durch den Limiter: Der Ton von LTX-2.5 erreichte gemessen
            # bis +1,7 dBTP (24.10., Schmiede-Prompt), das AAC im MP4 uebersteuert dann.
            raw = self.add("LTXVAudioVAEDecode", samples=audio_latent, audio_vae=self.audio_vae)
            # Leise Szenen vorher auf die Mindestlautheit; der verlustfreie Master nimmt den Ton nach dieser Stufe
            lifted = self.add("NVAIAudioLift", **video_audio_lift([raw, 0])["inputs"])
            audio = [self.add("NVAIAudioLimiter", audio=[lifted, 0], ceiling_db=VIDEO_AUDIO_CEILING_DB,
                              lookahead_ms=5.0, release_ms=80.0), 0]
        vid = self.add("CreateVideo", images=[dec, 0], fps=fps_out, audio=audio)
        crf = self.p.get("crf")
        self.add("SaveVideo", video=[vid, 0], filename_prefix="nvai_video", format="mp4",
                 **{"format.codec": "h264", "format.codec.encoding": "re-encode",
                    "format.codec.encoding.crf": float(VIDEO_CRF if crf is None else crf)})
        return self.g

    def keep_draft_sound(self, audio: Ref) -> None:
        """Aus einem Entwurf weiter: Sein Ton ist abgenommen und bleibt Sample für Sample, die zweite Stufe richtet nur das
        Bild danach (sonst rauscht sie auch den Ton noch einmal an)."""
        if self.p.get("stage_latent") and self.frozen_audio is None:
            self.frozen_audio = [self.add("LTXVFreezeLatent", latent=audio), 0]

    # -- die drei Wege -------------------------------------------------------------------------
    def standard(self, start_image: str | None) -> Graph:
        self._common()
        length = self.length()
        cond = self.conditioning()
        video: Ref = [self.add("EmptyLTXVLatentVideo", width=self.w // 2, height=self.h // 2,
                               length=length, batch_size=1), 0]
        carry = self.carry()
        image = carry if carry is not None else (self.image(start_image) if start_image else None)
        if image is not None:
            # Ein Startbild fuehrt in Stufe 1 mit 0,7 (Bewegung kommt in Gang), der Uebertrag einer Latent-Kette mit
            # 1,0: Er ist schon Bewegung und soll Bild fuer Bild bleiben (so verkettet Lightricks selbst).
            video = [self.add("LTXVImgToVideoInplace", vae=self.vae, image=image, latent=video,
                              strength=1.0 if carry is not None else 0.7, bypass=False), 0]
        if self.is23:
            sampler = self.add("KSamplerSelect", sampler_name="euler")
            guider = self.add("CFGGuider", model=self.model, positive=[cond, 0], negative=[cond, 1], cfg=1.0)
        else:
            sampler = self.add("KSamplerSelect", sampler_name="euler_ancestral")
            guider = self.add("LTXVDualCFGGuider", model=self.model, positive=[cond, 0], negative=[cond, 1],
                              video_cfg=1.0, audio_cfg=1.0)
        av1 = self.add("LTXVConcatAVLatent", video_latent=video, audio_latent=self.audio_latent(length))
        sep1 = self.sample([av1, 0], LTX25_SIGMAS_1, guider, sampler, self.seed, "s1", "1/2")
        if self.p.get("draft"):  # Entwurf (seit 1.10.0): hier aufhören, das Latent ist gesichert
            return self.finish([sep1, 0], [sep1, 1], self.fps)
        self.keep_draft_sound([sep1, 1])
        up = self.add("LTXVLatentUpsampler", samples=[sep1, 0], upscale_model=[self.upscaler, 0], vae=self.vae)
        video2: Ref = [up, 0]
        if image is not None:
            video2 = [self.add("LTXVImgToVideoInplace", vae=self.vae, image=image, latent=video2,
                               strength=1.0, bypass=False), 0]
        av2 = self.add("LTXVConcatAVLatent", video_latent=video2,
                       audio_latent=self.frozen_audio or [sep1, 1])
        sep2 = self.sample([av2, 0], LTX25_SIGMAS_2, guider, sampler, self.seed + 1, "s2", "2/2")
        return self.finish([sep2, 0], [sep2, 1], self.fps)

    def keyframes(self, start_image: str | None, end_image: str) -> Graph:
        self._common()
        length = self.length()
        cond = self.conditioning()
        latent = self.add("EmptyLTXVLatentVideo", width=self.w, height=self.h, length=length, batch_size=1)
        pos, neg, lat = [cond, 0], [cond, 1], [latent, 0]
        for name, idx in ((start_image, 0), (end_image, -1)):
            if not name:
                continue
            guide = self.add("LTXVAddGuide", positive=pos, negative=neg, vae=self.vae, latent=lat,
                             image=self.image(name), frame_idx=idx, strength=0.7)
            pos, neg, lat = [guide, 0], [guide, 1], [guide, 2]
        av = self.add("LTXVConcatAVLatent", video_latent=lat, audio_latent=self.audio_latent(length))
        seen: tuple[Ref, Ref] = (pos, neg)
        if start_image or end_image:  # seit 1.16.0: die Bilder voll in der Attention, sonst rechneten weder Spark noch INT8
            whole = self.add(FULL_GUIDE_NODE, positive=pos, negative=neg)
            seen = ([whole, 0], [whole, 1])
        guider = self.add("LTXVDualCFGGuider", model=self.model, positive=seen[0], negative=seen[1],
                          video_cfg=1.0, audio_cfg=1.0)
        # Wie in der Vorlage: Euler Ancestral ohne Rauschen (eta 0) -- im Ergebnis ein Euler-Schritt.
        sampler = self.add("SamplerEulerAncestral", eta=0.0, s_noise=1.0)
        sep = self.sample([av, 0], LTX25_SIGMAS_1, guider, sampler, self.seed, "k1", "1/1")
        crop = self.add("LTXVCropGuides", positive=pos, negative=neg, latent=[sep, 0])
        return self.finish([crop, 2], [sep, 1], self.fps)

    def dfr(self, start_image: str | None) -> Graph:
        self._common()
        e = self.entry
        length = self.length()
        cond = self.conditioning()
        detail = self.add("LoraLoaderModelOnly", model=self.model,
                          lora_name=_file_by_target(e, "loras", "pixel-spatial"), strength_model=1.0)
        euler = self.add("KSamplerSelect", sampler_name="euler")
        # Startbild: Stufe 1 vorverarbeitet wie im Standardweg, Stufe 2 und 3 unverarbeitet in
        # voller Aufloesung. Anders als ComfyUIs Vorlage, die in allen Stufen ein Viertel des
        # Bildes ("area") nimmt: LTXVImgToVideoInplace zieht ein kleineres Bild bilinear auf die
        # Latentgroesse und setzt es als festen ersten Frame ein. Bei 1080p wurde so aus 480 x 272
        # ein unscharfer Anker, und das ganze Video wurde weich (gemessen 24.10., Koenig, gleicher
        # Seed: Gesichtsschaerfe im ersten Frame 14 statt 554 im Standardweg).
        small: Ref | None = None
        pre: Ref | None = None
        carry = self.carry()
        if carry is not None:  # Latent-Kette: der Bildstapel in allen Stufen, ohne Einzelbild-Vorverarbeitung
            small = pre = carry
        elif start_image:
            load = self.add("LoadImage", image=start_image)
            small = [self.add("ImageScale", image=[load, 0], upscale_method="lanczos",
                              width=self.w, height=self.h, crop="center"), 0]
            pre = [self.add("LTXVPreprocess", image=small, img_compression=self.img_compression()), 0]

        # Stufe 1: halbe Aufloesung; leere Detail-Keyframes werden mit dem Video entrauscht.
        lat: Ref = [self.add("EmptyLTXVLatentVideo", width=self.w // 2, height=self.h // 2,
                             length=length, batch_size=1), 0]
        if pre is not None:
            lat = [self.add("LTXVImgToVideoInplace", vae=self.vae, image=pre, latent=lat,
                            strength=1.0, bypass=False), 0]
        kf1 = self.add("LTXVAddGeneratedKeyframes", positive=[cond, 0], negative=[cond, 1], vae=self.vae,
                       latent=lat, interval_frames=LTX25_KEYFRAME_INTERVAL, frame_indices="")
        av1 = self.add("LTXVConcatAVLatent", video_latent=[kf1, 2], audio_latent=self.audio_latent(length))
        g1 = self.add("CFGGuider", model=self.model, positive=[kf1, 0], negative=[kf1, 1], cfg=1.0)
        n_dfr = 3 if self.p.get("temporal_upscale") else 2
        s1 = self.sample([av1, 0], LTX25_SIGMAS_1, g1, euler, self.seed, "d1", f"1/{n_dfr}")

        # Stufe 2: Video und Keyframes getrennt hochskalieren, Keyframes an denselben Stellen
        # weiterfuehren, die halbe Aufloesung als Referenz fuer das Detail-IC-LoRA.
        sk1 = self.add("LTXVSeparateGeneratedKeyframes", positive=[kf1, 0], negative=[kf1, 1],
                       latent=[s1, 0], keyframes_to_batch=False)
        if self.p.get("draft"):  # Entwurf (seit 1.10.0): hier aufhören, das Latent samt Keyframes ist gesichert
            return self.finish([sk1, 2], [s1, 1], self.fps, temporal_overlap=8)
        self.keep_draft_sound([s1, 1])
        up = self.add("LTXVLatentUpsampler", samples=[sk1, 2], upscale_model=[self.upscaler, 0], vae=self.vae)
        lat2: Ref = [up, 0]
        if small is None:
            # Aus Text: Der Upsampler wirft die Rauschmaske weg, und ohne sie haelt LTXVAddGeneratedKeyframes (ComfyUI
            # 0.46) jedes Bild des hochskalierten Latents fuer belegt; DFR brach so in Stufe 2 ab. Mit Startbild setzt
            # LTXVImgToVideoInplace die Maske neu.
            lat2 = [self.add(FULL_MASK_NODE, latent=lat2), 0]
        if small is not None:
            lat2 = [self.add("LTXVImgToVideoInplace", vae=self.vae, image=small, latent=lat2,
                             strength=1.0, bypass=False), 0]
        upk = self.add("LTXVLatentUpsampler", samples=[sk1, 3], upscale_model=[self.upscaler, 0], vae=self.vae)
        kf2 = self.add("LTXVAddGeneratedKeyframes", positive=[sk1, 0], negative=[sk1, 1], vae=self.vae,
                       latent=lat2, interval_frames=LTX25_KEYFRAME_INTERVAL, keyframes=[upk, 0],
                       frame_indices="")
        ref = self.add("LTXVAddLatentGuide", positive=[kf2, 0], negative=[kf2, 1], vae=self.vae,
                       latent=[kf2, 2], guiding_latent=[sk1, 2], latent_idx=0, strength=1.0)
        av2 = self.add("LTXVConcatAVLatent", video_latent=[ref, 2],
                       audio_latent=self.frozen_audio or [s1, 1])
        g2 = self.add("CFGGuider", model=[detail, 0], positive=[ref, 0], negative=[ref, 1], cfg=1.0)
        s2 = self.sample([av2, 0], LTX25_SIGMAS_DFR2, g2, euler, self.seed, "d2", f"2/{n_dfr}")
        sk2 = self.add("LTXVSeparateGeneratedKeyframes", positive=[ref, 0], negative=[ref, 1],
                       latent=[s2, 0], keyframes_to_batch=False)
        crop2 = self.add("LTXVCropGuides", positive=[sk2, 0], negative=[sk2, 1], latent=[sk2, 2])
        video: Ref = [crop2, 2]
        fps_out = self.fps

        if self.p.get("temporal_upscale"):
            # Stufe 3: doppelte Bildrate bei gleicher Dauer. Die Keyframes aus Stufe 2 kommen als
            # Fuehrung (0,95) an dieselben Momente, neue fuellen die Luecken; der Ton dient nur der
            # Kreuzaufmerksamkeit, ins Video geht der aus Stufe 2.
            tloader = self.add("LatentUpscaleModelLoader",
                               model_name=_file_by_target(e, "latent_upscale_models", "temporal"))
            tup = self.add("LTXVLatentUpsampler", samples=[crop2, 2], upscale_model=[tloader, 0], vae=self.vae)
            lat3: Ref = [tup, 0]
            if small is not None:
                lat3 = [self.add("LTXVImgToVideoInplace", vae=self.vae, image=small, latent=lat3,
                                 strength=1.0, bypass=False), 0]
            kfg = self.add("LTXVGeneratedKeyframesToGuides", positive=[crop2, 0], negative=[crop2, 1],
                           vae=self.vae, latent=lat3, keyframes=[sk2, 3], strength=0.95,
                           override_frame_indices="")
            kf3 = self.add("LTXVAddGeneratedKeyframes", positive=[kfg, 0], negative=[kfg, 1], vae=self.vae,
                           latent=[kfg, 2], interval_frames=LTX25_KEYFRAME_INTERVAL, keyframes=lat3,
                           frame_indices="")
            rate = 2 * self.cond_fps
            known = LTX_RATE_HIGH if rate > LTX_RATE_LOW else rate
            cond3 = self.add("LTXVConditioning", positive=[kf3, 0], negative=[kf3, 1], frame_rate=known)
            cond3 = self.add(DOUBLE_RATE_NODE, positive=[cond3, 0], negative=[cond3, 1], audio=[s2, 1], speed=round(rate / known, 4))
            frozen = self.add("LTXVFreezeLatent", latent=[cond3, 2])
            av3 = self.add("LTXVConcatAVLatent", video_latent=[kf3, 2], audio_latent=[frozen, 0])
            g3 = self.add("CFGGuider", model=[detail, 0], positive=[cond3, 0], negative=[cond3, 1], cfg=1.0)
            stir = self.add("SamplerEulerAncestral", eta=LTX_RATE_ETA, s_noise=1.0)
            s3 = self.sample([av3, 0], LTX25_SIGMAS_DFR3, g3, stir, self.seed, "d3", "3/3")
            sk3 = self.add("LTXVSeparateGeneratedKeyframes", positive=[kf3, 0], negative=[kf3, 1],
                           latent=[s3, 0], keyframes_to_batch=False)
            crop3 = self.add("LTXVCropGuides", positive=[sk3, 0], negative=[sk3, 1], latent=[sk3, 2])
            video = [crop3, 2]
            fps_out = 2 * self.fps
        return self.finish(video, [s2, 1], fps_out, temporal_overlap=8)


def pose_graph(video: str, width: int, height: int, fps: float) -> Graph:
    """Nur die Körperpunkte eines Clips lesen (seit 1.12.4): als JSON (NVAISavePose) und als Skelett-Video, das pose() mit
    p["pose_video"] wieder lädt, statt es ein zweites Mal zu rechnen. Gestreckt statt beschnitten: Jeder Punkt des Bildes bleibt an
    seiner Stelle."""
    def node(kind: str, **inputs: Any) -> dict[str, Any]:
        return {"class_type": kind, "inputs": inputs}
    return {"1": node("LoadVideo", file=video), "2": node("GetVideoComponents", video=["1", 0]),
            "3": node("ImageScale", image=["2", 0], upscale_method="lanczos", width=width, height=height, crop="disabled"),
            "4": node("CheckpointLoaderSimple", ckpt_name=POSE_CHECKPOINT),
            "5": node("SDPoseKeypointExtractor", model=["4", 0], vae=["4", 2], image=["3", 0], batch_size=16),
            "6": node("SDPoseDrawKeypoints", keypoints=["5", 0], **POSE_DRAW),
            "7": node("NVAISaveMaster", images=["6", 0], fps=float(fps), filename_prefix="nvai_pose"),
            "8": node("NVAISavePose", keypoints=["5", 0], filename_prefix="nvai_pose")}


def _build_ltx2(entry, p, seed, width, height, frames, fps, start_image) -> tuple[Graph, int]:
    """LTX-2.5 (alle Wege, siehe _LTX) und LTX-2.3 (Standardweg). Ausgabe: MP4 mit Ton."""
    b = _LTX(entry, p, seed, width, height, frames, fps)
    if entry["workflow"] == "ltx25" and p.get("motion_video"):
        return b.pose(start_image), seed  # Im Video tauschen (seit 1.8.7): Bewegung aus einem Video
    if entry["workflow"] == "ltx25" and p.get("guide_video"):
        return b.layout(start_image), seed
    if entry["workflow"] == "ltx25" and p.get("end_image"):
        return b.keyframes(start_image, p["end_image"]), seed
    if entry["workflow"] == "ltx25" and p.get("quality") == "full":
        # Derselbe einstufige Weg wie mit Endbild, nur mit dem Startbild als Fuehrung (oder ohne).
        return b.keyframes(start_image, None), seed
    if entry["workflow"] == "ltx25" and p.get("quality") == "dfr":
        return b.dfr(start_image), seed
    return b.standard(start_image), seed


def _build_kandinsky5(entry, p, d, sampler, width, height, frames, fps, negative,
                      start_image) -> tuple[Graph, int]:
    """Kandinsky 5.0 Video Lite (2B, MIT), nachgebaut nach ComfyUIs Vorlagen
    video_kandinsky5_t2v.json und *_i2v.json: Qwen2.5-VL 7B und CLIP-L als Text-Encoder,
    HunyuanVideo-VAE, Ausgabe MP4 mit 24 fps. Beim Bild-zu-Video setzt
    ReplaceVideoLatentFrames das Startbild wieder als ersten Frame ein, und
    NormalizeVideoLatentStart gleicht die Helligkeit der ersten Frames an.
    """
    w = max(256, int(width) // 16 * 16)
    h = max(256, int(height) // 16 * 16)
    graph: Graph = {
        "1": {"class_type": "UNETLoader", "inputs": {
            "unet_name": _file_by_target(entry, "diffusion_models"), "weight_dtype": "default"}},
        "2": {"class_type": "DualCLIPLoader", "inputs": {
            "clip_name1": _file_by_target(entry, "text_encoders", "qwen"),
            "clip_name2": _file_by_target(entry, "text_encoders", "clip_l"),
            "type": "kandinsky5", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": _file_by_target(entry, "vae")}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": p["prompt"], "clip": ["2", 0]}},
        # Die Vorlagen lassen den Negativprompt leer; NVAI-open nimmt nur einen eigenen.
        "5": {"class_type": "CLIPTextEncode", "inputs": {
            "text": p.get("negative_prompt") or "", "clip": ["2", 0]}},
        "6": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["1", 0], "shift": d.get("shift", 5.0)}},
    }
    latent: dict[str, Any] = {"positive": ["4", 0], "negative": ["5", 0], "vae": ["3", 0],
                              "width": w, "height": h, "length": frames, "batch_size": 1}
    if start_image:
        graph["7"] = {"class_type": "LoadImage", "inputs": {"image": start_image}}
        graph["8"] = {"class_type": "ImageScale", "inputs": {
            "image": ["7", 0], "upscale_method": "lanczos", "width": w, "height": h, "crop": "center"}}
        latent["start_image"] = ["8", 0]
    graph["9"] = {"class_type": "Kandinsky5ImageToVideo", "inputs": latent}
    graph["10"] = {"class_type": "KSampler", "inputs": {
        **sampler, "model": ["6", 0], "positive": ["9", 0], "negative": ["9", 1],
        "latent_image": ["9", 2]}}
    samples: Ref = ["10", 0]
    if start_image:
        graph["11"] = {"class_type": "ReplaceVideoLatentFrames", "inputs": {
            "destination": ["10", 0], "source": ["9", 3], "index": 0}}
        graph["12"] = {"class_type": "NormalizeVideoLatentStart", "inputs": {
            "latent": ["11", 0], "start_frame_count": 4, "reference_frame_count": 5}}
        samples = ["12", 0]
    # Ungekachelt stuerzte ComfyUI beim HunyuanVideo-VAE ab (768 x 512 x 121, 16 GB:
    # "Fatal Python error: Aborted" in der 3D-Faltung). Gekachelt wie bei Mochi.
    graph["13"] = {"class_type": "VAEDecodeTiled", "inputs": {
        "samples": samples, "vae": ["3", 0], "tile_size": 256, "overlap": 64,
        "temporal_size": 64, "temporal_overlap": 8}}
    graph["14"] = {"class_type": "CreateVideo", "inputs": {"images": ["13", 0], "fps": fps}}
    graph["15"] = {"class_type": "SaveVideo", "inputs": {
        "video": ["14", 0], "filename_prefix": "nvai_video", "format": "mp4", "format.codec": "h264"}}
    return graph, sampler["seed"]


def _build_mochi(entry, p, sampler, width, height, frames, fps, negative) -> tuple[Graph, int]:
    """Mochi 1 preview (Genmo, 10B, Apache-2.0) nach ComfyUIs Mochi-Beispiel: T5-XXL als
    Text-Encoder, fp8-Modell, eigener VAE. Der VAE-Decoder braucht viel Speicher, deshalb
    gekachelt."""
    w = max(256, int(width) // 16 * 16)
    h = max(256, int(height) // 16 * 16)
    graph: Graph = {
        "1": {"class_type": "UNETLoader", "inputs": {
            "unet_name": _file_by_target(entry, "diffusion_models"), "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {
            "clip_name": _file_by_target(entry, "text_encoders"), "type": "mochi"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": _file_by_target(entry, "vae")}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": p["prompt"], "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["2", 0]}},
        "6": {"class_type": "EmptyMochiLatentVideo", "inputs": {
            "width": w, "height": h, "length": frames, "batch_size": 1}},
        "7": {"class_type": "KSampler", "inputs": {
            **sampler, "model": ["1", 0], "positive": ["4", 0], "negative": ["5", 0],
            "latent_image": ["6", 0]}},
        "8": {"class_type": "VAEDecodeTiled", "inputs": {
            "samples": ["7", 0], "vae": ["3", 0], "tile_size": 256, "overlap": 64,
            "temporal_size": 64, "temporal_overlap": 8}},
        "9": {"class_type": "CreateVideo", "inputs": {"images": ["8", 0], "fps": fps}},
        "10": {"class_type": "SaveVideo", "inputs": {
            "video": ["9", 0], "filename_prefix": "nvai_video", "format": "mp4", "format.codec": "h264"}},
    }
    return graph, sampler["seed"]


def build_video(entry: dict[str, Any], p: dict[str, Any]) -> tuple[Graph, int]:
    wf = entry["workflow"]
    d = defaults_for(wf)
    seed = _seed(p)
    width, height = p.get("width", 832), p.get("height", 480)
    frames = normalize_frames(int(p.get("frames", 49)), wf)
    fps = float(p.get("fps", 16))
    negative = p.get("negative_prompt") or DEFAULT_VIDEO_NEGATIVE

    sampler = {
        "seed": seed,
        "steps": _pick(p, d, "steps"),
        "cfg": _pick(p, d, "cfg"),
        "sampler_name": p.get("sampler") or d["sampler"],
        "scheduler": p.get("scheduler") or d["scheduler"],
        "denoise": 1.0,
    }

    # Von jobs.py gesetzt: Dateiname des Startbilds in ComfyUIs input/-Ordner.
    start_image = p.get("start_image")
    if wf in I2V_WORKFLOWS and not start_image:
        raise ValueError(t(
            f"{entry['name']} ist ein Bild-zu-Video-Modell und braucht ein Startbild.",
            f"{entry['name']} is an image-to-video model and needs a start image.",
        ))

    def save(node_in: str, idx: int = 0) -> Graph:
        return {"class_type": "SaveWEBM", "inputs": {
            "images": [node_in, idx], "filename_prefix": "nvai_video",
            "codec": "vp9", "fps": fps, "crf": 28.0}}

    if wf in ("hunyuan15_t2v", "hunyuan15_i2v"):
        return _build_hunyuan15(entry, p, wf, sampler, seed, width, height,
                                frames, negative, start_image, save)

    if wf in ("wan22_i2v", "wan22_t2v"):
        return _build_wan22_a14b(entry, p, d, seed, width, height, frames, fps, negative, start_image)

    if wf == "wan22_aio_mega":
        return _build_wan22_aio_mega(entry, p, d, seed, width, height, frames, fps, negative, start_image)

    if wf in ("ltx25", "ltx23"):
        return _build_ltx2(entry, p, seed, width, height, frames, fps, start_image)

    if wf in ("kandinsky5_t2v", "kandinsky5_t2v_distilled", "kandinsky5_i2v"):
        return _build_kandinsky5(entry, p, d, sampler, width, height, frames, fps, negative,
                                 start_image)

    if wf == "mochi":
        return _build_mochi(entry, p, sampler, width, height, frames, fps, negative)

    if wf == "ltxv_t2v":
        # LTX-Video liegt als all-in-one Checkpoint vor und braucht einen eigenen
        # Conditioning-Node, der die Bildrate ins Conditioning schreibt.
        graph: Graph = {
            "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": _ckpt(entry)}},
            "2": {"class_type": "CLIPTextEncode", "inputs": {"text": p["prompt"], "clip": ["1", 1]}},
            "3": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["1", 1]}},
            "4": {"class_type": "LTXVConditioning",
                  "inputs": {"positive": ["2", 0], "negative": ["3", 0], "frame_rate": fps}},
            "5": {"class_type": "EmptyLTXVLatentVideo", "inputs": {
                "width": width, "height": height, "length": frames, "batch_size": 1}},
            "6": {"class_type": "KSampler", "inputs": {
                **sampler, "model": ["1", 0], "positive": ["4", 0], "negative": ["4", 1],
                "latent_image": ["5", 0]}},
            "7": {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": ["1", 2]}},
            "8": {"class_type": "SaveWEBM", "inputs": {
                "images": ["7", 0], "filename_prefix": "nvai_video",
                "codec": "vp9", "fps": fps, "crf": 28.0}},
        }
        return graph, seed

    # Wan: Diffusion-Model, Text-Encoder und VAE liegen getrennt vor.
    unet = _file_by_target(entry, "diffusion_models")
    clip = _file_by_target(entry, "text_encoders")
    vae = _file_by_target(entry, "vae")

    graph = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": unet, "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": clip, "type": "wan"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": vae}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": p["prompt"], "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["2", 0]}},
        "6": {"class_type": "ModelSamplingSD3",
              "inputs": {"model": ["1", 0], "shift": d.get("shift", 8.0)}},
    }

    if wf == "wan_i2v":
        # Wan 2.1 I2V beschreibt das Startbild zusaetzlich ueber CLIP-Vision.
        # WanImageToVideo liefert Conditioning und passendes Leerlatent in einem.
        graph["7"] = {"class_type": "CLIPVisionLoader",
                      "inputs": {"clip_name": _file_by_target(entry, "clip_vision")}}
        graph["8"] = {"class_type": "LoadImage", "inputs": {"image": start_image}}
        graph["9"] = {"class_type": "CLIPVisionEncode",
                      "inputs": {"clip_vision": ["7", 0], "image": ["8", 0], "crop": "center"}}
        graph["10"] = {"class_type": "WanImageToVideo", "inputs": {
            "positive": ["4", 0], "negative": ["5", 0], "vae": ["3", 0],
            "width": width, "height": height, "length": frames, "batch_size": 1,
            "clip_vision_output": ["9", 0], "start_image": ["8", 0]}}
        graph["11"] = {"class_type": "KSampler", "inputs": {
            **sampler, "model": ["6", 0], "positive": ["10", 0], "negative": ["10", 1],
            "latent_image": ["10", 2]}}
        graph["12"] = {"class_type": "VAEDecode",
                       "inputs": {"samples": ["11", 0], "vae": ["3", 0]}}
        graph["13"] = save("12")
        return graph, seed

    if wf == "wan_vace":
        # VACE (Referenz zu Video) wie ComfyUIs Vorlage video_wan_vace_14B_ref2v: WanVaceToVideo liefert Conditioning,
        # Leerlatent und die Zahl der Referenz-Latents, die TrimVideoLatent nach dem Abtasten wieder abschneidet.
        vace: dict[str, Any] = {
            "positive": ["4", 0], "negative": ["5", 0], "vae": ["3", 0], "width": width, "height": height,
            "length": frames, "batch_size": 1, "strength": float(p.get("vace_strength") or 1.0)}
        refs = p.get("reference_images") or []
        if refs:
            graph["12"] = {"class_type": "LoadImage", "inputs": {"image": refs[0]}}
            vace["reference_image"] = ["12", 0]
        graph["7"] = {"class_type": "WanVaceToVideo", "inputs": vace}
        graph["8"] = {"class_type": "KSampler", "inputs": {
            **sampler, "model": ["6", 0], "positive": ["7", 0], "negative": ["7", 1], "latent_image": ["7", 2]}}
        graph["13"] = {"class_type": "TrimVideoLatent", "inputs": {"samples": ["8", 0], "trim_amount": ["7", 3]}}
        graph["9"] = {"class_type": "VAEDecode", "inputs": {"samples": ["13", 0], "vae": ["3", 0]}}
        graph["10"] = save("9")
        return graph, seed

    if wf == "wan22_ti2v":
        # Das 5B-Modell hat einen eigenen VAE mit 48 Kanaelen und Faktor 16.
        # EmptyHunyuanLatentVideo (16 Kanaele, Faktor 8) passt dazu nicht -- der
        # Latent-Node muss vom VAE ausgehen. Er deckt beide Richtungen ab:
        # mit start_image wird daraus Bild-zu-Video, ohne bleibt es Text-zu-Video.
        latent: dict[str, Any] = {
            "vae": ["3", 0], "width": width, "height": height,
            "length": frames, "batch_size": 1}
        if start_image:
            graph["11"] = {"class_type": "LoadImage", "inputs": {"image": start_image}}
            latent["start_image"] = ["11", 0]
        graph["7"] = {"class_type": "Wan22ImageToVideoLatent", "inputs": latent}
    else:
        graph["7"] = {"class_type": "EmptyHunyuanLatentVideo", "inputs": {
            "width": width, "height": height, "length": frames, "batch_size": 1}}

    graph["8"] = {"class_type": "KSampler", "inputs": {
        **sampler, "model": ["6", 0], "positive": ["4", 0], "negative": ["5", 0],
        "latent_image": ["7", 0]}}
    graph["9"] = {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}}
    graph["10"] = save("9")
    return graph, seed


def _build_wan22_a14b(entry, p, d, seed, width, height, frames, fps, negative,
                      start_image) -> tuple[Graph, int]:
    """Wan 2.2 A14B, Text oder Bild zu Video: zwei Experten, ein Lauf.

    Der High-Noise-Experte laeuft von Schritt 0 bis zur Grenze und gibt das Latent
    mit Restrauschen weiter; der Low-Noise-Experte zeichnet den Rest aus. Deshalb
    zwei KSamplerAdvanced statt eines KSampler -- ein normaler KSampler kann ein
    angefangenes Latent nicht fortsetzen.

    Kein CLIP-Vision: anders als bei Wan 2.1 geht das Startbild direkt ins
    Conditioning. Mit p["lightning"] (jobs setzt es, wenn die optionalen LoRA-Dateien da sind) haengt je Experte seine
    Lightning-LoRA davor und es gelten WAN22_LIGHTNING; mit p["int8_attention"] rechnet die Attention in INT8 (Hälfte
    der Zeit, gleichwertig). Ausgabe als MP4 mit VIDEO_CRF wie LTX (vorher WEBM mit crf 28): RelayVSR und der
    Studio-Export lesen ohnehin die verlustfreie Kopie, der Download soll aber nicht schlechter sein.
    """
    lightning = bool(p.get("lightning")) and any(f["target"] == "loras" for f in entry["files"])
    dd = {**d, **WAN22_LIGHTNING} if lightning else d
    shift = dd.get("shift", 8.0)
    steps = int(_pick(p, dd, "steps"))
    split = max(1, min(steps - 1, round(steps * float(dd.get("boundary", 0.5)))))
    common = {
        "steps": steps, "cfg": float(_pick(p, dd, "cfg")),
        "sampler_name": p.get("sampler") or dd["sampler"], "scheduler": p.get("scheduler") or dd["scheduler"],
        "noise_seed": seed,
    }
    graph: Graph = {
        "1": {"class_type": "UNETLoader", "inputs": {
            "unet_name": _file_by_target(entry, "diffusion_models", "high_noise"),
            "weight_dtype": "default"}},
        "2": {"class_type": "UNETLoader", "inputs": {
            "unet_name": _file_by_target(entry, "diffusion_models", "low_noise"),
            "weight_dtype": "default"}},
        "3": {"class_type": "CLIPLoader", "inputs": {
            "clip_name": _file_by_target(entry, "text_encoders"), "type": "wan"}},
        "4": {"class_type": "VAELoader", "inputs": {"vae_name": _file_by_target(entry, "vae")}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": p["prompt"], "clip": ["3", 0]}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["3", 0]}},
    }
    m_hi: Ref = ["1", 0]
    m_lo: Ref = ["2", 0]
    if lightning:
        graph["20"] = {"class_type": "LoraLoaderModelOnly", "inputs": {
            "model": m_hi, "lora_name": _file_by_target(entry, "loras", "high_noise"), "strength_model": 1.0}}
        graph["21"] = {"class_type": "LoraLoaderModelOnly", "inputs": {
            "model": m_lo, "lora_name": _file_by_target(entry, "loras", "low_noise"), "strength_model": 1.0}}
        m_hi, m_lo = ["20", 0], ["21", 0]
    if p.get("int8_attention"):
        graph["22"] = {"class_type": "ModelAttentionBackend", "inputs": {
            "model": m_hi, "attention": "comfy kitchen attention"}}
        graph["23"] = {"class_type": "ModelAttentionBackend", "inputs": {
            "model": m_lo, "attention": "comfy kitchen attention"}}
        m_hi, m_lo = ["22", 0], ["23", 0]
    graph["7"] = {"class_type": "ModelSamplingSD3", "inputs": {"model": m_hi, "shift": shift}}
    graph["8"] = {"class_type": "ModelSamplingSD3", "inputs": {"model": m_lo, "shift": shift}}
    if entry["workflow"] == "wan22_t2v":
        graph["10"] = {"class_type": "EmptyHunyuanLatentVideo", "inputs": {
            "width": width, "height": height, "length": frames, "batch_size": 1}}
        pos: Ref = ["5", 0]
        neg: Ref = ["6", 0]
        lat: Ref = ["10", 0]
    else:
        graph["9"] = {"class_type": "LoadImage", "inputs": {"image": start_image}}
        graph["10"] = {"class_type": "WanImageToVideo", "inputs": {
            "positive": ["5", 0], "negative": ["6", 0], "vae": ["4", 0],
            "width": width, "height": height, "length": frames, "batch_size": 1,
            "start_image": ["9", 0]}}
        pos, neg, lat = ["10", 0], ["10", 1], ["10", 2]
    graph["11"] = {"class_type": "KSamplerAdvanced", "inputs": {
        **common, "model": ["7", 0], "positive": pos, "negative": neg,
        "latent_image": lat, "add_noise": "enable",
        "start_at_step": 0, "end_at_step": split,
        "return_with_leftover_noise": "enable"}}
    graph["12"] = {"class_type": "KSamplerAdvanced", "inputs": {
        **common, "model": ["8", 0], "positive": pos, "negative": neg,
        "latent_image": ["11", 0], "add_noise": "disable",
        "start_at_step": split, "end_at_step": 10000,
        "return_with_leftover_noise": "disable"}}
    # 720p mit 81 Bildern gekachelt (38 s); ungekachelt reichte der Speicher neben den Experten nicht sicher
    graph["13"] = {"class_type": "VAEDecodeTiled", "inputs": {
        "samples": ["12", 0], "vae": ["4", 0], "tile_size": 512, "overlap": 64,
        "temporal_size": 64, "temporal_overlap": 8}}
    _wan_resume(graph, entry, p, seed, steps, split)
    graph["14"] = {"class_type": "CreateVideo", "inputs": {"images": ["13", 0], "fps": fps}}
    graph["15"] = {"class_type": "SaveVideo", "inputs": {
        "video": ["14", 0], "filename_prefix": "nvai_video", "format": "mp4", "format.codec": "h264",
        "format.codec.encoding": "re-encode", "format.codec.encoding.crf": float(VIDEO_CRF)}}
    return graph, seed


def _build_wan22_aio_mega(entry, p, d, seed, width, height, frames, fps, negative,
                          start_image) -> tuple[Graph, int]:
    """Wan 2.2 Rapid AIO Mega (Phr00t, seit 1.2.3): eine fp8-Datei mit Modell, Text-Encoder und VAE
    (CheckpointLoaderSimple), VACE für alle Wege wie im Mega-Ablauf der Modellkarte: Text zu Video mit VACE-Stärke 0,
    Startbild und/oder Endbild als Steuervideo mit Masken (NVAIVaceStartEnd). 4 Schritte, cfg 1, ein KSampler; mit
    p["int8_attention"] die Attention in INT8. Ausgabe wie Wan 2.2 A14B (gekachelt dekodiert, MP4 mit VIDEO_CRF)."""
    graph: Graph = {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {
            "ckpt_name": _file_by_target(entry, "checkpoints")}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": p["prompt"], "clip": ["1", 1]}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["1", 1]}},
    }
    model: Ref = ["1", 0]
    if p.get("int8_attention"):
        graph["22"] = {"class_type": "ModelAttentionBackend", "inputs": {
            "model": model, "attention": "comfy kitchen attention"}}
        model = ["22", 0]
    graph["7"] = {"class_type": "ModelSamplingSD3", "inputs": {"model": model, "shift": float(d.get("shift", 8.0))}}
    vace: dict[str, Any] = {
        "positive": ["5", 0], "negative": ["6", 0], "vae": ["1", 2],
        "width": width, "height": height, "length": frames, "batch_size": 1, "strength": 1.0}
    end_image = p.get("end_image")
    if start_image or end_image:
        frames_in: dict[str, Any] = {"length": frames, "width": width, "height": height, "empty_level": 0.5}
        if start_image:
            graph["8"] = {"class_type": "LoadImage", "inputs": {"image": start_image}}
            frames_in["start_image"] = ["8", 0]
        if end_image:
            graph["9"] = {"class_type": "LoadImage", "inputs": {"image": end_image}}
            frames_in["end_image"] = ["9", 0]
        graph["30"] = {"class_type": "NVAIVaceStartEnd", "inputs": frames_in}
        vace.update(control_video=["30", 0], control_masks=["30", 1])
    else:
        vace["strength"] = 0.0  # Modellkarte: Text zu Video mit Stärke 0
    graph["10"] = {"class_type": "WanVaceToVideo", "inputs": vace}
    graph["11"] = {"class_type": "KSampler", "inputs": {
        "seed": seed, "steps": int(_pick(p, d, "steps")), "cfg": float(_pick(p, d, "cfg")),
        "sampler_name": p.get("sampler") or d["sampler"], "scheduler": p.get("scheduler") or d["scheduler"],
        "denoise": 1.0, "model": ["7", 0], "positive": ["10", 0], "negative": ["10", 1],
        "latent_image": ["10", 2]}}
    graph["12"] = {"class_type": "TrimVideoLatent", "inputs": {"samples": ["11", 0], "trim_amount": ["10", 3]}}
    graph["13"] = {"class_type": "VAEDecodeTiled", "inputs": {
        "samples": ["12", 0], "vae": ["1", 2], "tile_size": 512, "overlap": 64,
        "temporal_size": 64, "temporal_overlap": 8}}
    graph["14"] = {"class_type": "CreateVideo", "inputs": {"images": ["13", 0], "fps": fps}}
    graph["15"] = {"class_type": "SaveVideo", "inputs": {
        "video": ["14", 0], "filename_prefix": "nvai_video", "format": "mp4", "format.codec": "h264",
        "format.codec.encoding": "re-encode", "format.codec.encoding.crf": float(VIDEO_CRF)}}
    return graph, seed


def _build_hunyuan15(entry, p, wf, sampler, seed, width, height,
                     frames, negative, start_image, save) -> tuple[Graph, int]:
    """HunyuanVideo 1.5 (Text- und Bild-zu-Video).

    Kein ModelSamplingSD3: shift 7.0 steckt bereits in den Modell-Metadaten.
    Das Leerlatent hat 32 Kanaele bei Faktor 16 -- deshalb der eigene Latent-Node
    statt EmptyHunyuanLatentVideo, das noch mit Faktor 8 rechnet.
    """
    graph: Graph = {
        "1": {"class_type": "UNETLoader", "inputs": {
            "unet_name": _file_by_target(entry, "diffusion_models"),
            "weight_dtype": "default"}},
        # DualCLIPLoader statt CLIPLoader: den Typ hunyuan_video_15 gibt es nur dort,
        # weil das Modell zwei Text-Encoder erwartet (Qwen2.5-VL + ByT5-Glyph).
        "2": {"class_type": "DualCLIPLoader", "inputs": {
            "clip_name1": _file_by_target(entry, "text_encoders", "qwen"),
            "clip_name2": _file_by_target(entry, "text_encoders", "byt5"),
            "type": "hunyuan_video_15"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": _file_by_target(entry, "vae")}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": p["prompt"], "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["2", 0]}},
    }

    if wf == "hunyuan15_i2v":
        graph["6"] = {"class_type": "CLIPVisionLoader",
                      "inputs": {"clip_name": _file_by_target(entry, "clip_vision")}}
        graph["7"] = {"class_type": "LoadImage", "inputs": {"image": start_image}}
        graph["8"] = {"class_type": "CLIPVisionEncode",
                      "inputs": {"clip_vision": ["6", 0], "image": ["7", 0], "crop": "center"}}
        graph["9"] = {"class_type": "HunyuanVideo15ImageToVideo", "inputs": {
            "positive": ["4", 0], "negative": ["5", 0], "vae": ["3", 0],
            "width": width, "height": height, "length": frames, "batch_size": 1,
            "start_image": ["7", 0], "clip_vision_output": ["8", 0]}}
        graph["10"] = {"class_type": "KSampler", "inputs": {
            **sampler, "model": ["1", 0], "positive": ["9", 0], "negative": ["9", 1],
            "latent_image": ["9", 2]}}
        graph["11"] = {"class_type": "VAEDecode",
                       "inputs": {"samples": ["10", 0], "vae": ["3", 0]}}
        graph["12"] = save("11")
        return graph, seed

    graph["6"] = {"class_type": "EmptyHunyuanVideo15Latent", "inputs": {
        "width": width, "height": height, "length": frames, "batch_size": 1}}
    graph["7"] = {"class_type": "KSampler", "inputs": {
        **sampler, "model": ["1", 0], "positive": ["4", 0], "negative": ["5", 0],
        "latent_image": ["6", 0]}}
    graph["8"] = {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["3", 0]}}
    graph["9"] = save("8")
    return graph, seed


# ---------------------------------------------------- SCHAERFEN (SeedVR2)

# Farbabgleich nach dem Schaerfen (SeedVR2PostProcessing): "lab" uebertraegt die Farbe des Eingangsbildes im
# CIELAB-Raum und laesst das neue Detail stehen -- laut Knoten die treueste Wahl; die Vorlage steht auf "none".
SEEDVR2_COLOR = "lab"


def seedvr2_graph(entry: dict[str, Any], image: str, width: int, height: int, seed: int,
                  color_correction: str = SEEDVR2_COLOR) -> Graph:
    """SeedVR2: ein Bild in einem Schritt schaerfen, entrauschen und auf width x height bringen.

    Nachgebaut nach ComfyUIs Vorlage utility_seedvr2_7b_int8_upscale_image.json: erst auf die Zielgroesse
    skalieren (lanczos; die Vorlage nimmt einen Faktor, hier die fertigen Masse), SeedVR2Preprocess polstert
    auf Vielfache von 16, gekachelt kodieren, ein Schritt euler/simple mit cfg 1, gekachelt dekodieren,
    SeedVR2PostProcessing schneidet die Polsterung ab und gleicht die Farbe ab. Je Lauf genau ein Bild:
    SeedVR2 liest einen Bild-Stapel als Video (Frames), Varianten rechnet jobs._restore einzeln.
    """
    return {
        "1": {"class_type": "UNETLoader", "inputs": {
            "unet_name": _file_by_target(entry, "diffusion_models"), "weight_dtype": "default"}},
        "2": {"class_type": "VAELoader", "inputs": {"vae_name": _file_by_target(entry, "vae")}},
        "3": {"class_type": "LoadImage", "inputs": {"image": image}},
        "4": {"class_type": "ImageScale", "inputs": {
            "image": ["3", 0], "upscale_method": "lanczos", "width": int(width), "height": int(height),
            "crop": "disabled"}},
        "5": {"class_type": "SeedVR2Preprocess", "inputs": {"resized_images": ["4", 0]}},
        "6": {"class_type": "VAEEncodeTiled", "inputs": {
            "pixels": ["5", 0], "vae": ["2", 0], "tile_size": 512, "overlap": 128,
            "temporal_size": 4096, "temporal_overlap": 8}},
        "7": {"class_type": "SeedVR2Conditioning", "inputs": {"model": ["1", 0], "vae_conditioning": ["6", 0]}},
        "8": {"class_type": "KSampler", "inputs": {
            "seed": int(seed), "steps": 1, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple",
            "denoise": 1.0, "model": ["1", 0], "positive": ["7", 0], "negative": ["7", 1],
            "latent_image": ["6", 0]}},
        "9": {"class_type": "VAEDecodeTiled", "inputs": {
            "samples": ["8", 0], "vae": ["2", 0], "tile_size": 512, "overlap": 128,
            "temporal_size": 4096, "temporal_overlap": 8}},
        "10": {"class_type": "SeedVR2PostProcessing", "inputs": {
            "images": ["9", 0], "original_resized_images": ["4", 0],
            "color_correction_method": color_correction}},
        "11": {"class_type": "SaveImage", "inputs": {"images": ["10", 0], "filename_prefix": "nvai_sharp"}},
    }


def seedvr2_video_graph(entry: dict[str, Any], video: str, width: int, height: int, fps: float, seed: int,
                        frames_per_chunk: int = 1, color_correction: str = SEEDVR2_COLOR) -> Graph:
    """SeedVR2 auf ein Videostueck (VHS-Bereich, seit 0.5.16): nach ComfyUIs Vorlage
    utility_seedvr2_3b_int8_upscale_video.json, Ausgabe nur verlustfrei (NVAISaveMaster), vhs_tools.py part kodiert.

    Gemessen 28.10. an 100 Bildern eines kuenstlichen VHS-Clips (768 x 576, 50 Bilder/s): Die Zeit steckt im VAE, das
    Modell selbst rechnet je Stueck gut 1 s. Kacheln 1024/64 statt 512/128 (Vorlage) 247 statt 278 s (3B, 1080p).
    7B 1440 x 1080 1,9 s je Bild, 960 x 720 1,1 s. frames_per_chunk: 1 (Einzelbild) war bei 720p gleich schnell wie 33
    (111 / 105 s), schaerfer und auf ruhiger Wand nicht unruhiger (4,6 gegen 5,5/255; Eingang 6,6). Die automatische
    Stueckwahl nahm 1 Bild, solange der VAE noch Speicher hielt; deshalb fest. Die Konditionierung entsteht je Stueck
    (SeedVR2Conditioning hinter SeedVR2TemporalChunk), sonst passen ihre Masse nicht zum Stueck."""
    chunking = ({"chunking_mode": "manual", "chunking_mode.frames_per_chunk": int(frames_per_chunk)}
                if frames_per_chunk else {"chunking_mode": "auto"})
    return {
        "1": {"class_type": "UNETLoader", "inputs": {
            "unet_name": _file_by_target(entry, "diffusion_models"), "weight_dtype": "default"}},
        "2": {"class_type": "VAELoader", "inputs": {"vae_name": _file_by_target(entry, "vae")}},
        "3": {"class_type": "LoadVideo", "inputs": {"file": video}},
        "4": {"class_type": "GetVideoComponents", "inputs": {"video": ["3", 0]}},
        "5": {"class_type": "ImageScale", "inputs": {
            "image": ["4", 0], "upscale_method": "lanczos", "width": int(width), "height": int(height),
            "crop": "disabled"}},
        "6": {"class_type": "SeedVR2Preprocess", "inputs": {"resized_images": ["5", 0]}},
        "7": {"class_type": "VAEEncodeTiled", "inputs": {
            "pixels": ["6", 0], "vae": ["2", 0], "tile_size": 1024, "overlap": 64,
            "temporal_size": 128, "temporal_overlap": 8}},
        "8": {"class_type": "SeedVR2TemporalChunk", "inputs": {
            "latent": ["7", 0], "temporal_overlap": 0 if int(frames_per_chunk) == 1 else 2, **chunking}},
        "9": {"class_type": "SeedVR2Conditioning", "inputs": {"model": ["1", 0], "vae_conditioning": ["8", 0]}},
        "10": {"class_type": "KSampler", "inputs": {
            "seed": int(seed), "steps": 1, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple",
            "denoise": 1.0, "model": ["1", 0], "positive": ["9", 0], "negative": ["9", 1],
            "latent_image": ["8", 0]}},
        "11": {"class_type": "SeedVR2TemporalMerge", "inputs": {"latents": ["10", 0], "temporal_overlap": ["8", 1]}},
        "12": {"class_type": "VAEDecodeTiled", "inputs": {
            "samples": ["11", 0], "vae": ["2", 0], "tile_size": 1024, "overlap": 64,
            "temporal_size": 128, "temporal_overlap": 8}},
        "13": {"class_type": "SeedVR2PostProcessing", "inputs": {
            "images": ["12", 0], "original_resized_images": ["5", 0], "color_correction_method": color_correction}},
        "14": {"class_type": "NVAISaveMaster", "inputs": {
            "images": ["13", 0], "fps": float(fps), "filename_prefix": "nvai_vhs"}},
    }


def relayvsr_graph(entry: dict[str, Any], video: str, detail: float = 1.0, seed: int = 42,
                   crf: float | None = None) -> Graph:
    """RelayVSR (seit 0.5.23, ComfyUI ab 0.45): ein Video in Breite und Hoehe verdoppeln, Ton und Bildrate bleiben.

    Nachgebaut nach ComfyUIs Vorlage utility_relayvsr_video_x2_upscale.json: RelayVSRConditioning nimmt die Bilder in
    ihrer Groesse (das Modell bestimmt den Faktor) und legt das leere Latent fuer jedes 15. Bild an, ein Schritt
    euler/simple mit cfg 1 (positiv = negativ, wie in der Vorlage), VSRDecode fuellt mit dem Flash-Decoder alle Bilder
    aus Schluesselbildern und Original. Ausgabe wie bei LTX: H.264 mit VIDEO_CRF und verlustfreier Master (add_master).
    Gemessen 11.11.2026 (RTX 5060 Ti): 121 Bilder 1024 x 576 -> 2048 x 1152 in 38 s, 1920 x 1088 -> 4K in 104 s,
    hoechstens 14,5 GB Grafikspeicher."""
    graph: Graph = {
        "1": {"class_type": "LoadVideo", "inputs": {"file": video}},
        "2": {"class_type": "GetVideoComponents", "inputs": {"video": ["1", 0]}},
        "3": {"class_type": "UNETLoader", "inputs": {
            "unet_name": _file_by_target(entry, "diffusion_models"), "weight_dtype": "default"}},
        "4": {"class_type": "RelayVSRConditioning", "inputs": {"model": ["3", 0], "images": ["2", 0]}},
        "5": {"class_type": "KSampler", "inputs": {
            "seed": int(seed), "steps": 1, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple",
            "denoise": 1.0, "model": ["3", 0], "positive": ["4", 0], "negative": ["4", 0],
            "latent_image": ["4", 1]}},
        "6": {"class_type": "VAELoader", "inputs": {"vae_name": _file_by_target(entry, "vae")}},
        "7": {"class_type": "VSRDecode", "inputs": {
            "vae": ["6", 0], "samples": ["5", 0], "images": ["2", 0], "detail": float(detail)}},
        "8": {"class_type": "CreateVideo", "inputs": {"images": ["7", 0], "fps": ["2", 2], "audio": ["2", 1]}},
        "9": {"class_type": "SaveVideo", "inputs": {
            "video": ["8", 0], "filename_prefix": "nvai_upscaled", "format": "mp4", "format.codec": "h264",
            "format.codec.encoding": "re-encode",
            "format.codec.encoding.crf": float(VIDEO_CRF if crf is None else crf)}},
    }
    return add_master(graph)


def add_interpolation(graph: Graph, model_file: str) -> Graph:
    """Zwischenbilder vor die verlustfreie Ausgabe haengen (VHS „Takt glaetten“, seit 0.5.16): FrameInterpolate aus
    dem ComfyUI-Kern (RIFE 4.26) mit multiplier 2 rechnet die Mitte zwischen allen Nachbarbildern; welche davon bleiben,
    waehlt vhs_tools.py part. Gemessen 28.10. am echten Band (600 Bilder 960 x 720): gleichmaessige Schritte statt
    40/40/20 ms, keine sichtbaren Fehler in Gesichtern."""
    save = next(k for k, n in graph.items() if n["class_type"] == "NVAISaveMaster")
    graph["90"] = {"class_type": "FrameInterpolationModelLoader", "inputs": {"model_name": model_file}}
    graph["91"] = {"class_type": "FrameInterpolate", "inputs": {
        "interp_model": ["90", 0], "images": graph[save]["inputs"]["images"], "multiplier": 2}}
    graph[save]["inputs"]["images"] = ["91", 0]
    return graph


def interpolate_video_graph(video: str, fps: float, model_file: str) -> Graph:
    """Nur Zwischenbilder (VHS „Takt glaetten“ ohne KI-Aufbessern): Video laden, FrameInterpolate, verlustfrei."""
    return add_interpolation({
        "1": {"class_type": "LoadVideo", "inputs": {"file": video}},
        "2": {"class_type": "GetVideoComponents", "inputs": {"video": ["1", 0]}},
        "3": {"class_type": "NVAISaveMaster", "inputs": {
            "images": ["2", 0], "fps": float(fps), "filename_prefix": "nvai_vhs"}},
    }, model_file)


# ------------------------------------------------------------- Dispatch

FLUX3_WORKFLOWS = {"flux3_klein", "flux3_klein_base"}
BOOGU_WORKFLOWS = {"boogu", "boogu_turbo"}
HIDREAM_O1_WORKFLOWS = {"hidream_o1", "hidream_o1_dev"}
IMAGE_WORKFLOWS = ({"sdxl", "flux", "flux-dev", "chroma", "longcat", "zimage",
                    "qwen_image", "qwen_image_lightning", "qwen_image21", "qwen_image_edit", "krea2_turbo",
                    "moss_image"}
                   | FLUX3_WORKFLOWS | BOOGU_WORKFLOWS | HIDREAM_O1_WORKFLOWS)
# ACE-Step (v1 und 1.5) am 26.10.2026 entfernt, Nutzer: „es ist einfach immer schlecht“
AUDIO_WORKFLOWS = {"stable_audio", "stable_audio_3"}
VIDEO_WORKFLOWS = {"wan_t2v", "wan_vace", "wan22_ti2v", "wan_i2v", "wan22_i2v", "wan22_t2v", "wan22_aio_mega",
                   "hunyuan15_t2v", "hunyuan15_i2v", "ltxv_t2v", "ltx25", "ltx23",
                   "kandinsky5_t2v", "kandinsky5_t2v_distilled", "kandinsky5_i2v", "mochi"}

# Diese laufen NICHT ueber ComfyUI, sondern in eigenen Worker-Prozessen
# (siehe nvai/mesh_workers.py). Sie haben deshalb hier bewusst keinen Graph-Builder.
EXTERNAL_WORKFLOWS = {"triposg", "trellis2"}
# Schaerfen beim Restaurieren: Graph aus seedvr2_graph, aufgerufen von jobs._restore.
UPSCALE_WORKFLOWS = {"seedvr2"}
# Video hochskalieren (seit 0.5.23): Graph aus relayvsr_graph, aufgerufen von jobs._video_upscale.
VIDEO_UPSCALE_WORKFLOWS = {"relayvsr"}
# Builder ausserhalb dieser Datei: MiniMax H3 (minimax.py, siehe Dateiende).
MODULE_BUILDERS: dict[str, Any] = {}


# Verlustfreier Master neben jedem gespeicherten Video (NVAISaveMaster, nvai/comfy_nodes/nvai_video.py; Nutzer
# 26.10.2026: "dass die ki erstellten videos unkomprimiert sind"). Abschaltbar je Auftrag mit master=False.
# Schritt-Cache (ComfyUI ab 0.50, „Forecast Cache“): überspringt Schritte, deren Ergebnis sich aus den letzten berechneten
# vorhersagen lässt, in jedem Modell; die ersten drei, alles vor 15 % und nach 90 % rechnet er immer. Werte = ComfyUIs Vorgabe.
CACHE_NODE = "ForecastCache"
CACHE_VALUES = {"reuse_threshold": 0.2, "start_percent": 0.15, "end_percent": 0.9, "max_skip": 2}
CACHE_MIN_STEPS = 10  # darunter (Turbo-LoRAs, destillierte Modelle) bleibt nichts zum Überspringen

MASTER_NODE = "NVAISaveMaster"
MASTER_PREFIX = "nvai_master"
# Rauschmaske 1 fuer DFR aus Text (nvai/comfy_nodes/nvai_video.py, siehe _LTX.dfr)
FULL_MASK_NODE = "NVAIFullNoiseMask"
# Stufe mit doppelter Bildrate wie im Original (seit 1.16.0, ebenda); Lightricks: „rates the model never saw (48, 50, 120, ...) decode as a
# motion spike at each latent border followed by a stall. Anything above 30 snaps to 60“. Dazu gehört ihr Abtaster mit frischem Rauschen je
# Schritt: Mit reinem Euler war in einer ruhigen Szene jedes sechste Bild doppelt (30 von 192), so noch eines (1.1.2027, notizen/tempo.md)
DOUBLE_RATE_NODE = "NVAIDoubleRate"
# Seit 1.16.0, Endbild und Schleife (comfy_nodes/nvai_video.py): Führungsbilder voll in der Attention, wie im Original
FULL_GUIDE_NODE = "NVAIFullGuides"
LTX_RATE_LOW, LTX_RATE_HIGH = 30.0, 60.0
LTX_RATE_ETA = 0.5
# Zwischenstände (seit 1.6.0, resume.py): sichern nach einer Stufe, laden statt sie neu zu rechnen
CHECKPOINT_NODE = "NVAILatentCheckpoint"
LOAD_CHECKPOINT_NODE = "NVAILoadLatentCheckpoint"
# Nahtloses Dekodieren des LTX-2.5-VAE (Diffusions-Decoder, nvai/comfy_nodes/nvai_ltx_decode.py, 5.12.2026): ComfyUIs
# VAEDecodeTiled gab jedem Zeitblock eigenes Rauschen, an den Blockgrenzen wechselten Gesicht und Feinzeichnung.
LTX_DECODE_NODE = "NVAILTXDecode"
# Größte Kachel und Überlappung dafür (seit 1.16.0, vorher 512/64 mit sichtbaren Stufen an den Kachelrändern)
LTX25_SEAMLESS = {"tile_size": 768, "overlap": 128, "temporal_size": 0}
# Faltungs-VAE für „Schnell dekodieren“ (seit 1.7.0, optionale Datei fast_decode der LTX-2.5-Einträge)
LTX25_CONV_VAE = "ltx-2.5-video-vae-conv-bf16.safetensors"
# Wege mit Zwischenständen: LTX-2.5 (Standard, Endbild/Schleife, DFR) und Wan 2.2 A14B (zwei Experten)
RESUME_WORKFLOWS = {"ltx25", "wan22_i2v", "wan22_t2v"}


def _wan_resume(graph: Graph, entry: dict[str, Any], p: dict[str, Any], seed: int, steps: int, split: int) -> None:
    """Wan 2.2 A14B mit Zwischenständen: nach dem High-Noise-Experten (w1, Latent mit Restrauschen) und nach dem
    Low-Noise-Experten (w2, vor dem Dekodieren). Gesicherte Stufen ersetzt der Lader; der Sampler davor fällt weg."""
    if not p.get("resume_dir"):
        return
    t1 = resume.tag(entry["id"], p, "w1", seed=seed, steps=steps, split=split)
    t2 = resume.tag(entry["id"], p, "w2", seed=seed, steps=steps, split=split)
    done2 = resume.saved(p, "w2", t2)
    if done2:
        graph["31"] = {"class_type": LOAD_CHECKPOINT_NODE, "inputs": {"path": done2}}
        graph.pop("11", None)
        graph.pop("12", None)
        graph["13"]["inputs"]["samples"] = ["31", 0]
        return
    done1 = resume.saved(p, "w1", t1)
    if done1:
        graph["30"] = {"class_type": LOAD_CHECKPOINT_NODE, "inputs": {"path": done1}}
        graph.pop("11", None)
    else:
        graph["30"] = {"class_type": CHECKPOINT_NODE, "inputs": {
            "latent": ["11", 0], "path": resume.stage_path(p, "w1"), "tag": t1, "label": "1/2"}}
    graph["12"]["inputs"]["latent_image"] = ["30", 0]
    graph["31"] = {"class_type": CHECKPOINT_NODE, "inputs": {
        "latent": ["12", 0], "path": resume.stage_path(p, "w2"), "tag": t2, "label": "2/2"}}
    graph["13"]["inputs"]["samples"] = ["31", 0]


_DECODERS = (LTX_DECODE_NODE, "VAEDecodeTiled", "VAEDecode", "LTXVAudioVAEDecode")
# Was beim Dekodieren nicht mehr vorkommen darf, damit es sich abtrennen lässt: Sampler, Diffusionsmodell, Text-Encoder
_COMPUTES = ("KSampler", "SamplerCustom", "UNETLoader", "CheckpointLoader", "CLIPLoader", "DualCLIPLoader", "CLIPTextEncode")


def _needed(graph: Graph, ends: list[str]) -> set[str]:
    """Diese Knoten und alles, wovon sie abhängen."""
    seen: set[str] = set()
    todo = list(ends)
    while todo:
        nid = todo.pop()
        if nid in seen or nid not in graph:
            continue
        seen.add(nid)
        todo += [str(v[0]) for v in graph[nid].get("inputs", {}).values()
                 if isinstance(v, (list, tuple)) and len(v) == 2 and str(v[0]) in graph]
    return seen


def split_decode(graph: Graph, folder: str | None) -> tuple[Graph, Graph] | None:
    """Einen Videograph vor dem Dekodieren teilen (seit 1.16.0): Teil 1 rechnet und sichert die fertigen Latents (Bild und Ton) in
    `folder`, Teil 2 lädt sie, dekodiert und speichert. Teil 2 braucht weder Diffusionsmodell noch Text-Encoder und passt damit auf
    eine zweite Karte mit 8 GB. Geschnitten wird direkt vor dem Decoder, nicht an der letzten gesicherten Stufe: DFR schneidet
    dahinter noch seine Führungsbilder ab und bräuchte dafür den Text-Encoder. None, wenn danach noch ein Modell rechnet."""
    if not folder:
        return None
    ends = [nid for nid, n in graph.items() if str(n.get("class_type", "")).startswith("Save") or n.get("class_type") == MASTER_NODE]
    first, rest = dict(graph), dict(graph)
    marks: list[str] = []
    number = max((int(nid) for nid in graph if str(nid).isdigit()), default=0)
    for nid in sorted(_needed(graph, ends)):
        node = graph[nid]
        source = node.get("inputs", {}).get("samples")
        if node.get("class_type") not in _DECODERS or not isinstance(source, (list, tuple)):
            continue
        number += 1
        path = str(Path(folder) / f"decode_{len(marks) + 1}{resume.HANDOVER}")
        first[str(number)] = {"class_type": CHECKPOINT_NODE, "inputs": {"latent": list(source), "path": path, "tag": "decode",
                                                                       "label": ""}}
        rest[str(number)] = {"class_type": LOAD_CHECKPOINT_NODE, "inputs": {"path": path}}
        rest[nid] = {**node, "inputs": {**node["inputs"], "samples": [str(number), 0]}}
        marks.append(str(number))
    keep = _needed(rest, ends)
    rest = {nid: n for nid, n in rest.items() if nid in keep}
    if not marks or any(str(n.get("class_type", "")).startswith(_COMPUTES) for n in rest.values()):
        return None
    before = _needed(first, marks)
    return {nid: n for nid, n in first.items() if nid in before}, rest


def resumed_stages(graph: Graph) -> int:
    """Wie viele Stufen dieser Graph aus Zwischenständen lädt (0 = rechnet alles)."""
    return sum(1 for n in graph.values() if n.get("class_type") == LOAD_CHECKPOINT_NODE)


def add_master(graph: Graph) -> Graph:
    """Haengt an jedes SaveVideo und SaveWEBM einen NVAISaveMaster mit denselben Bildern und derselben Bildrate.
    Der Ton kommt von vor dem Limiter: Float-PCM uebersteuert nicht, der Master behaelt die Modellausgabe (bei
    leisem Videoton nach der Mindestlautheit, NVAIAudioLift, wie das MP4)."""
    for node_id, node in list(graph.items()):
        inputs = node.get("inputs", {})
        if node.get("class_type") == "SaveVideo":
            create = graph.get(str((inputs.get("video") or [None])[0]))
            if not create or create.get("class_type") != "CreateVideo":
                continue
            master = {"images": create["inputs"]["images"], "fps": create["inputs"]["fps"]}
            audio = create["inputs"].get("audio")
            if audio is not None:
                source = graph.get(str(audio[0]))
                if source and source.get("class_type") == "NVAIAudioLimiter":
                    audio = source["inputs"]["audio"]
                master["audio"] = audio
        elif node.get("class_type") == "SaveWEBM":
            master = {"images": inputs["images"], "fps": inputs["fps"]}
        else:
            continue
        graph[f"master_{node_id}"] = {"class_type": MASTER_NODE, "inputs": {**master, "filename_prefix": MASTER_PREFIX}}
    return graph


# Gesichtsdurchgang mit LTX-2.5 (seit 1.8.7, face_fix.py method="video"): zwei Schritte ab Sigma 0,725 des
# destillierten Zeitplans. Gemessen am Kapitän (Gesicht 377 px, Ausschnitt 1024): Zähne bei 3,5 und 3,75 s sauber statt
# Brei, Person bleibt; ab 0,85 (drei Schritte) mehr Kontrast und Fehler an den Augen.
# Mit Maske (p["face_mask"], seit 1.11.0) zeichnet der volle Zeitplan den Mund ganz neu, der Rest des Ausschnitts steht fest.
FACE_PASS_SIGMAS = "0.725, 0.421875, 0.0"


def ltx_face_pass(entry: dict[str, Any], p: dict[str, Any]) -> Graph:
    """Den Gesichtsausschnitt eines Clips (p["face_crops"], face_pass_tools crop) mit LTX-2.5 nachrechnen: mit dem
    LTX-VAE kodieren, den Originalton (p["audio_input"]) kodiert und eingefroren dazu, damit die Lippen ihm folgen,
    wenige Schritte ab mittlerem Sigma mit dem Prompt des Clips, dekodieren, verlustfrei sichern. Mit p["face_mask"]
    (weiß = neu, Video in der Größe des Ausschnitts, ein Bild je Zelle des Modells) alle Schritte, aber nur dort. Breite,
    Höhe, Bilder (8n+1) und fps aus p; Einsetzen macht face_pass_tools paste."""
    seed = int(p.get("seed") or 0)
    L = _LTX(entry, p, seed, int(p["width"]), int(p["height"]), int(p["frames"]), float(p["fps"]))
    L._common()
    load = L.add("LoadVideo", file=p["face_crops"])
    comps = L.add("GetVideoComponents", video=[load, 0])
    enc = L.add("VAEEncode", pixels=[comps, 0], vae=L.vae)
    sigmas = FACE_PASS_SIGMAS
    if p.get("face_mask"):
        shape = L.add("GetVideoComponents", video=[L.add("LoadVideo", file=p["face_mask"]), 0])
        enc = L.add("SetLatentNoiseMask", samples=[enc, 0], mask=[L.add("ImageToMask", image=[shape, 0], channel="red"), 0])
        sigmas = LTX25_SIGMAS_1
    cond = L.conditioning()
    guider = L.add("LTXVDualCFGGuider", model=L.model, positive=[cond, 0], negative=[cond, 1],
                   video_cfg=1.0, audio_cfg=1.0)
    sampler = L.add("KSamplerSelect", sampler_name="euler")
    av = L.add("LTXVConcatAVLatent", video_latent=[enc, 0], audio_latent=L.audio_latent(L.frames))
    sep = L.sample([av, 0], str(p.get("sigmas") or sigmas), guider, sampler, seed)
    dec = L.decode([sep, 0], LTX25_DECODE_TILE, 64, LTX25_DECODE_T_OVERLAP)
    vid = L.add("CreateVideo", images=[dec, 0], fps=L.fps)
    L.add("SaveVideo", video=[vid, 0], filename_prefix="nvai_facepass", format="mp4",
          **{"format.codec": "h264", "format.codec.encoding": "re-encode", "format.codec.encoding.crf": 0.0})
    return L.g


def build(entry: dict[str, Any], p: dict[str, Any]) -> tuple[Graph, int]:
    wf = entry.get("workflow")
    if wf in MODULE_BUILDERS:
        graph, seed = MODULE_BUILDERS[wf](entry, p)
        # Bildmodelle aus Modulen (MiniMax-H3-Image, seit 1.9.2) bekommen keine verlustfreie Videokopie
        return (add_master(graph) if p.get("master", True) and wf not in IMAGE_WORKFLOWS else graph), seed
    if wf in IMAGE_WORKFLOWS:
        return build_image(entry, p)
    if wf in AUDIO_WORKFLOWS:
        return build_audio(entry, p)
    if wf in VIDEO_WORKFLOWS:
        graph, seed = build_video(entry, p)
        return (add_master(graph) if p.get("master", True) else graph), seed
    if wf in EXTERNAL_WORKFLOWS:
        raise ValueError(t(
            f"'{entry['id']}' läuft in einem eigenen Worker, nicht in ComfyUI "
            f"-- siehe jobs.py, Handler 'img23d'.",
            f"'{entry['id']}' runs in its own worker, not in ComfyUI "
            f"-- see jobs.py, handler 'img23d'.",
        ))
    if wf in UPSCALE_WORKFLOWS:
        raise ValueError(t(
            f"'{entry['id']}' erzeugt keine Bilder, es schaerft sie beim Restaurieren (POST /api/image/restore).",
            f"'{entry['id']}' does not create images, it sharpens them when restoring (POST /api/image/restore).",
        ))
    raise ValueError(t(
        f"Für '{entry['id']}' gibt es noch keinen Workflow-Builder (workflow={wf})",
        f"There is no workflow builder for '{entry['id']}' yet (workflow={wf})",
    ))


# MiniMax H3 (minimax.py): Bilderraster 17k+5 und die Builder der drei Fassungen
from . import minimax as _minimax  # noqa: E402
FRAME_GRID.update(_minimax.FRAME_GRID)
MODULE_BUILDERS.update(_minimax.BUILDERS)
IMAGE_WORKFLOWS.update(_minimax.IMAGE_WORKFLOWS)  # MiniMax-H3-Image (seit 1.9.2)
DEFAULTS.update(_minimax.IMAGE_DEFAULTS)
# Kandinsky 6 (kandinsky6.py): 4n+1 Bilder, Builder fuer Lite und Pro (Knotenpaket Comfyui-Kandinsky-T8)
from . import kandinsky6 as _kandinsky6  # noqa: E402
FRAME_GRID.update(_kandinsky6.FRAME_GRID)
MODULE_BUILDERS.update(_kandinsky6.BUILDERS)
# PAN 2 (pan2.py): Wan-2.2-Latent mit optionalem Startbild, 4n+1 Bilder
from . import pan2 as _pan2  # noqa: E402
FRAME_GRID.update(_pan2.FRAME_GRID)
MODULE_BUILDERS.update(_pan2.BUILDERS)
# Schritte und CFG der Module fuer die Angaben am Ergebnis (jobs._store_assets) und die Modellliste; ohne Eintrag
# fiele defaults_for auf SDXL zurueck (PAN 2 rechnete 50 Schritte mit CFG 2,5, am Ergebnis stand 28 und 6,5).
DEFAULTS.setdefault(_kandinsky6.WORKFLOW, {"steps": _kandinsky6.STEPS, "cfg": _kandinsky6.CFG,
                                           "sampler": "euler", "scheduler": "simple"})
DEFAULTS.setdefault(_pan2.WORKFLOW, {"steps": _pan2.STEPS, "cfg": _pan2.CFG, "sampler": "euler",
                                     "scheduler": "simple", "shift": _pan2.SHIFT})
OPTIONAL_START_WORKFLOWS.add(_pan2.WORKFLOW)
VIDEO_WORKFLOWS.add(_pan2.WORKFLOW)
# LongCat-Video-Avatar 1.6 (longcat.py): Startbild und Aufnahme, jede Bildzahl
from . import longcat as _longcat  # noqa: E402
FRAME_GRID.update(_longcat.FRAME_GRID)
MODULE_BUILDERS.update(_longcat.BUILDERS)
DEFAULTS.setdefault(_longcat.WORKFLOW, {"steps": _longcat.STEPS, "cfg": _longcat.CFG, "sampler": "euler",
                                        "scheduler": "distilled"})
FIXED_SETTINGS[_longcat.WORKFLOW] = _FIXED_ALL
I2V_WORKFLOWS.add(_longcat.WORKFLOW)
VIDEO_WORKFLOWS.add(_longcat.WORKFLOW)
# MAGI-2 (magi2.py): kleine erste Stufe mit 12,5 Bildern je Sekunde, der Refiner verdoppelt; 8n+2 Bilder
from . import magi2 as _magi2  # noqa: E402
FRAME_GRID.update(_magi2.FRAME_GRID)
MODULE_BUILDERS.update(_magi2.BUILDERS)
DEFAULTS.setdefault(_magi2.WORKFLOW, {"steps": _magi2.STEPS, "cfg": _magi2.CFG, "sampler": "euler",
                                      "scheduler": "magi2_shifted"})
FIXED_SETTINGS[_magi2.WORKFLOW] = _FIXED_ALL
OPTIONAL_START_WORKFLOWS.add(_magi2.WORKFLOW)
VIDEO_WORKFLOWS.add(_magi2.WORKFLOW)
