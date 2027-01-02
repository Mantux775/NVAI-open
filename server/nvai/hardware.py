"""Hardware-Katalog (seit 0.5.28; Nutzer 14.11.2026: „samele dafür ein katalog für unterschiedliche hardware und
platformen“, „nutze dieses hardware katalog auch bei model vorschlägen in Modelle und anderen berreichen“).

`hardware.json` beschreibt 176 Grafikkarten und Chips (NVIDIA GTX 900 bis RTX 50 samt Laptops und Workstation-Karten, AMD
Radeon RX 5000 bis 9000, Apple M1 bis M6) mit Speicher, Bandbreite und dichtem Rechendurchsatz je Genauigkeit, jeweils mit
Quellen und markierten Unsicherheiten (recherchiert 14.11. und 22.12.2026 aus Whitepapern, Datenblättern und Tabellen).

Daraus:
- **profile():** die rechnende Karte mit Katalogeintrag und geschätzter Geschwindigkeit gegenüber der Referenzkarte, auf
  der alle Laufzeiten gemessen sind (RTX 5060 Ti 16 GB mit NVFP4-Fassungen).
- **estimates():** typische Rechenzeit je Modell für diese Karte (Modelle-Seite, Reiter Generieren, Assistent).

Die Geschwindigkeit ist eine grobe Schätzung aus Datenblattwerten: Karten mit NVFP4 (RTX 50) vergleichen ihren
FP4-Durchsatz, Karten mit INT8-Fassungen (RTX 20 bis 40) ihren INT8-Durchsatz mit dem der Referenzkarte. Auf derselben
Karte rechnet INT8 nämlich fast so schnell wie NVFP4 (INT8_STEP), obwohl das Datenblatt den halben Durchsatz nennt. Bis
1.9.15 stand der INT8-Wert der einen Karte gegen den FP4-Wert der anderen, und die Zeiten für RTX 20 bis 40 waren rund
1,8-mal zu lang; die damalige Gegenprobe (RTX 4060, FLUX 3 3,2-mal so lang) lief an einem Riser mit PCIe 3.0 x4.
Radeons mit ROCm: FP8 bzw. INT8 mal AMD_EFFICIENCY; auf der RX 9060 XT trifft das die gemessene Zeit von Wan 2.2 A14B
(487 s gegen 288 bis 308 s, also 0,6; gerechnet 0,59).
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import gpu, magi2

CATALOG_FILE = Path(__file__).with_name("hardware.json")
REFERENCE_ID = "rtx-5060-ti-16"
REFERENCE_NAME = "NVIDIA GeForce RTX 5060 Ti 16 GB"
REF_VRAM_GB = 16.0
# Radeon unter ROCm erreicht weniger vom Datenblatt als CUDA mit fertigen Kernen (experimentell, notizen/gpu.md); grober
# Abschlag, die Zeiten sind dort als grob markiert
AMD_EFFICIENCY = 0.6
# INT8 statt NVFP4 auf derselben Karte (RTX 5060 Ti): Krea 2 12,2 gegen 15,4 s, LTX-2.5 (W4A8, INT8-Kerne) 60 gegen 62 s,
# MiniMax H3 mit tela 306 gegen 266 s, Qwen-Image-2512 119 gegen 97 s, im Mittel rund ein Zehntel länger
INT8_STEP = 1.1
# Ohne Matrix-Einheiten rechnen die INT8-Fassungen in FP16 (RDNA 1 und 2) oder FP32 (GTX 16: ComfyUI, FP16 gibt dort
# schwarze Bilder). Vom Datenblattwert kommt dabei mehr an als von INT8: eine bf16-Schicht dauerte 2,2-mal so lang wie in
# INT8, nicht 4-mal (notizen/gpu.md, Kernmessung). SDXL-Zeiten aus Berichten: RX 6800 XT rund halb so schnell wie die
# Referenzkarte, GTX 1660 Super rund 13-mal so lang.
PLAIN_STEP = 1.8
GTX16_EFFICIENCY = 0.7
# Familien, die auch auf der Referenzkarte in FP16 rechneten: ohne Matrix-Einheiten entfällt dort PLAIN_STEP als Nachteil
FP16_FAMILIES = ("sdxl", "stable_audio", "stable_audio3", "qwen3_tts", "chatterbox")
# Karten ohne Eintrag im Katalog: vorsichtige Annahme je Bauart statt „so schnell wie die Referenzkarte“ (bis 1.9.15)
UNKNOWN_SPEED = {"fp4": 0.6, "int8": 0.35, "gtx16": 0.02, "rdna4": 0.5, "rdna3": 0.15, "rdna2": 0.09, "rdna1": 0.07}

# Typische Aufträge je Modellfamilie (oder einzelnem Modell), gemessen auf der Referenzkarte, Sekunden
# (notizen/laufzeiten.md, CLAUDE.md „Laufzeiten“). task benennt die Einheit für die Anzeige.
MODEL_REF: dict[str, tuple[float, str]] = {
    "qwen-image-2512-lightning": (17, "image_1024"),
    "jeveration": (0.21, "image_512"),          # Jeveration: 193-235 ms je Entwurf, nur 512 × 512

    "qwenimage": (98, "image_1024"),            # Qwen-Image-2512 NVFP4, 1024², 50 Schritte
    "flux3": (26, "image_1024"),                # FLUX 3 Klein, 1024², neuer Prompt mit Laden, bis 1.15.0 (seither 20 bis 24 s, bekannter 7 s)
    "krea2": (20, "image_1mp"),
    "sdxl": (20, "image_1024"),                 # SDXL Base, 28 Schritte (Juggernaut, Pony, Illustrious, NoobAI: dieselbe Familie)
    "qwen-image-2.1-int8": (26, "image_1024"),  # 25 Schritte
    "boogu-image-turbo-nvfp4": (10, "image_1mp"),   # 832 × 1216, 4 Schritte
    "boogu-image-nvfp4": (66, "image_1mp"),         # 832 × 1216, 25 Schritte
    "boogu-image-edit-nvfp4": (147, "image_1mp"),   # Bearbeiten 832 × 1216
    "moss_image": (51, "image_1mp"),
    "wan21-t2v-1.3b": (117, "video_2s_480"),    # 832 × 480, 33 Bilder, 30 Schritte
    "ltx25": (85, "video_5s_1080"),             # 1920 × 1088, 5 s, Standard, dichte INT8-Attention (31.12.: 81 s mit Spark; bis 1.15.0 159 s)
    "wan22-i2v-a14b": (308, "video_5s_720"),    # 1280 × 720, 5 s, Lightning + INT8-Attention (30.11.; ohne INT8 ~541 s)
    "wan22-t2v-a14b": (288, "video_5s_720"),    # dasselbe aus Text (ohne INT8 541 s)
    # Rapid AIO Mega v12 (Phr00t, VACE, reines fp8): 720p, 5 s, euler_a, INT8 (30.11.; dpmpp_sde 849 s)
    "wan22-rapid-mega-v12": (442, "video_5s_720"),
    "wan22-rapid-mega-v12-nsfw": (442, "video_5s_720"),
    # Kandinsky 6 Pro mit Startbild, INT8-Attention und gekacheltem Dekodieren (ohne INT8-Attention rund 1,7-mal so
    # lang; mit ungekacheltem Dekodieren waren es 996 bis 1176 s)
    "kandinsky6-pro-distill-int8": (550, "video_5s_480"),
    # MiniMax H3: 1344 × 768, 124 Bilder (5,2 s), 20 Schritte, sol-attn + INT8-Attention, mit Startbild. Andere
    # Schrittzahlen (Turbo-LoRA) und Beschleuniger rechnet minimax_factor um.
    "minimax_h3": (483, "video_5s_768"),
    "minimax_h3_ref2va": (483, "video_5s_768"),
    "minimax_h3_fast": (483, "video_5s_768"),
    "kandinsky6-lite-distill-int8": (294, "video_5s_480"),
    # LongCat-Video-Avatar 1.6: 1280 × 704, zwei Stücke (4 bis 7,2 s Sprache), INT8 (27.12.2026)
    "longcat_avatar": (1170, "video_5s_720"),
    # MAGI-2: 1920 × 1088, 130 Bilder (5,2 s), samt Refiner (magi2.work rechnet andere Längen und Größen um)
    "magi2": (magi2.REF_S, "video_5s_1080"),
    "stable_audio": (12, "sfx_6s"),
    "stable_audio3": (10, "music_60s"),
    "soulx_singer": (110, "song_30s"),          # Gesang mit eigener Stimme: 30 s Lied, sechs Durchgänge samt Trennen und Mischen
    "qwen3_tts": (2.3, "line"),
    "triposg": (60, "mesh"),
    "trellis2": (75, "mesh"),
    "relayvsr": (38, "upscale_5s"),             # 1024 × 576 -> 2048 × 1152, 5 s
}

# Die Video-Referenzen oben liefen mit INT8-Attention (comfy-kitchen, NVIDIA ab SM 7.5). Ohne sie (Radeon, ältere
# NVIDIA, abgeschaltet) dauert derselbe Auftrag länger: LTX-2.5 1080p 209 statt 159 s, 720p 93 statt 76 s; Wan 2.2
# A14B 720p ~541 statt 288–308 s (30.11.2026). Bestätigt an einer RX 9060 XT (GitHub-Issue #5, 4.12.2026): LTX-2.5
# INT8, 1280 × 704, 5 s mit Ton und Startbild 353–366 s samt Laden; ohne diesen Aufschlag hieß es 213 s.
# Kandinsky 6 Pro: Abtasten 874 statt 496 s (60 Blöcke, 50 220 Token), mit Dekodieren und Speichern 1,7-mal so lang.
# LongCat (704 × 1280, zwei Stücke, RTX 4080 SUPER, 25.12.2026): 61,6 statt 27,5 bis 30 s je Schritt.
NO_INT8_ATTENTION: dict[str, float] = {"ltx25": 1.3, "wan22-i2v-a14b": 1.75, "wan22-t2v-a14b": 1.85,
                                       "kandinsky6-pro-distill-int8": 1.7, "longcat_avatar": 2.0}
# Familien, deren Referenz nur umgerechnet ist
ROUGH_REF: tuple[str, ...] = ()
# MiniMax H3: Die Referenz lief mit sol-attn und INT8-Attention. Gemessen gegenüber beiden zusammen: nur sol-attn
# 1,35-mal so lang, nur INT8-Attention 1,27-mal, ohne beide 2,67-mal (ältere NVIDIA-Karten, Radeon). Schlüssel:
# (INT8-Attention, Sparse Attention).
MINIMAX_FAMILIES = ("minimax_h3", "minimax_h3_ref2va", "minimax_h3_fast")
MINIMAX_ACCEL: dict[tuple[bool, bool], float] = {(True, True): 1.0, (False, True): 1.35, (True, False): 1.27,
                                                 (False, False): 2.67}
# spark-attn und Schritt-Cache (ComfyUI ab 0.50) kürzen nur das Abtasten: Spark 375 statt 447 s, mit dem Cache
# 204 s (9 von 20 Schritten vorhergesagt)
MINIMAX_SPARK, MINIMAX_CACHE = 0.84, 0.55
# Schritte: Das Abtasten wächst linear (20 Schritte 447 s, 16 Schritte 364 s, Turbo-LoRA mit 8 Schritten 209 s), rund
# ein Zehntel der Referenz ist fest (Text, Dekodieren, Speichern).
MINIMAX_REF_STEPS = 20
# Mit LoRA kostet jeder Schritt mehr (dünner Schritt 23,4 statt 19 s: ComfyUI rechnet sie bei jedem Aufruf auf die
# nachgeladenen Gewichte): Abtasten mit Turbo-LoRA 8 Schritte 209 bis 225 s.
MINIMAX_LORA = 1.19
# tela (seit 1.9.11, tela.py), gemessen auf der RTX 5060 Ti, GPU vorher geprüft frei (5,2 s, 1344 × 768,
# 20 Schritte, Startbild, Prompt neu): INT8 mit Spark und LiteCa (Vorwahl) 306 s, NVFP4 266 s, INT8 dicht 607 s;
# gegenüber der Referenz 483 s (ComfyUI, sol-attn + INT8-Attention) also 0,63, 0,55 und 1,26.
TELA_ACCEL, TELA_NVFP4, TELA_DENSE = 0.63, 0.55, 1.26
TELA_NO_CACHE = 1.42  # Spark ohne LiteCa: 437 statt 308 s


def int8_attention_here() -> bool:
    """Rechnet die Karte INT8-Attention? Dieselbe Grenze wie registry._hardware_limits (min_compute 7.5), dazu Radeons
    mit freigeschaltetem Testschalter (amd_int8_attention)."""
    cap = gpu.compute_cap()
    return (cap is not None and cap >= 7.5) or amd_int8_attention()


def amd_int8_attention() -> bool:
    """INT8-Attention auf einer Radeon? comfy-kitchen 0.2.41 (ComfyUIs Pin) bringt dafür einen eigenen HIP-Kern mit, auch
    mit Maske: `int8_attention_is_available()` gilt auf Karten mit Matrix-Einheiten (RDNA 3, 3.5 und 4:
    backends/hip/architectures.json), ComfyUIs Knoten „Model Attention Backend“ nennt ihn „available only on Nvidia and
    AMD GPUs“. Auf NVIDIA brachte er 1,3-mal (LTX-2.5) bis 1,85-mal (Wan 2.2 A14B) so schnelle Läufe; auf einer Radeon
    hat ihn noch niemand für NVAI-open gemessen. Deshalb nur mit {"int8_attention": true} in <Daten>/comfy_start.json
    (Messpaket scripts/amd_measure.py); danach gilt er wie auf NVIDIA als Fähigkeit und Vorwahl."""
    if gpu.vendor() != "amd" or gpu.cpu_mode():
        return False
    arch = str((gpu.detect() or {}).get("arch") or "")
    if not arch.startswith(("gfx11", "gfx12")):
        return False
    from . import attention, comfy
    # Testschalter in comfy_start.json (Messpaket) oder seit 1.6.0 der Schalter im Klappmenü der Speicher-Anzeige
    return bool(comfy.start_options()["int8_attention"]) or attention.settings()["radeon"]


def no_int8_factor(model_id: str, family: str, wanted: bool | None = None) -> float:
    """Aufschlag auf die Referenzzeit, wenn ein Auftrag ohne INT8-Attention läuft: die Karte kann sie nicht, oder der
    Auftrag schaltet sie ab (wanted=False). None = Vorgabe der Karte, wie jobs.apply_recommended sie setzt."""
    factor = NO_INT8_ATTENTION.get(model_id) or NO_INT8_ATTENTION.get(family)
    if not factor:
        return 1.0
    return 1.0 if wanted is not False and int8_attention_here() else factor


def computes_here(kind: str, family: str) -> bool:
    """Rechnet ein Modell dieser Art und Familie auf der Karte überhaupt? Auf Radeons mit ROCm brauchen 3D (TripoSG,
    TRELLIS.2) und Kandinsky 6 eine NVIDIA-Karte (registry._amd_advice); dafür gibt es dort keine Zeit. Ohne
    CUDA/ROCm entscheiden die Vulkan-Messungen (VULKAN_REF)."""
    if gpu.vendor() == "amd" and not gpu.cpu_mode():
        return kind != "3d" and family not in ("kandinsky6", "magi2")
    return True


def minimax_factor(entry: dict[str, Any], p: dict[str, Any]) -> float:
    """MiniMax H3: Faktor auf die Referenzzeit für die Schritte und die Beschleuniger, mit denen der Auftrag wirklich
    liefe (minimax.run_meta) und die diese Karte rechnet (registry.features_for: spark-attn und sol-attn ab SM 8.0, INT8-Attention ab
    SM 7.5; auf Radeons beides nicht). p: der Auftrag, nachdem die Vorwahl des Modells gesetzt ist."""
    from . import minimax, registry
    feats = registry.features_for(entry)
    meta = minimax.run_meta(entry, p)
    sparse = meta.get("sparse_attention")
    cap = gpu.compute_cap()
    if sparse == "vsa":  # FastH3: fest im Checkpoint, derselbe Kern wie sol-attn
        has_sparse = cap is not None and cap >= 8.0
    else:
        has_sparse = bool(sparse) and sparse in (feats.get("sparse_attention") or [])
    has_int8 = bool(meta.get("int8_attention")) and bool(feats.get("int8_attention"))
    steps = max(1, int(meta.get("steps") or MINIMAX_REF_STEPS))
    lora = MINIMAX_LORA if p.get("loras") or (steps <= 8 and not feats.get("distilled")) else 1.0
    from . import tela
    if tela.handles(entry, "video", p):
        # tela plant den Speicher selbst und faltet LoRAs ein (kein Aufpreis je Schritt); NVFP4 nur mit Beschleunigern
        # gemessen, dicht wie INT8 dicht gerechnet
        # „Bestes Bild“ (seit 1.9.15) rechnet beide Durchgänge mit INT8 (tela._refine_checkpoint)
        nvfp4 = tela.nvfp4_file(entry) is not None and p.get("quality") != "refine"
        accel = TELA_NVFP4 if nvfp4 else TELA_ACCEL
        if p.get("step_cache") is False:
            accel *= TELA_NO_CACHE
        same = 1 / INT8_STEP if not nvfp4 and profile().get("path") == "int8" else 1.0
        return (0.1 + 0.9 * steps / MINIMAX_REF_STEPS) * (accel if sparse else TELA_DENSE) * same
    faster = (MINIMAX_SPARK if has_sparse and sparse == "spark-attn" else 1.0) * (MINIMAX_CACHE if meta.get("step_cache") else 1.0)
    return (0.1 + 0.9 * steps / MINIMAX_REF_STEPS * lora * faster) * MINIMAX_ACCEL[(has_int8, has_sparse)]


# LTX-2.5 rechnet seit 1.16.0 mit eigenem Dekoder und eigenen Blöcken (comfy_nodes/nvai_ltx_decode.py, nvai_ltx_fast.py), die Referenz
# hat beides. In W4A8 und INT8 („-d“: RTX 30 und 40) rechnet ComfyUI die Matrizen und die Blöcke bringen weniger, ohne beides („“:
# RTX 20, Radeon) dauert es länger, aus den Teilzeiten vom 31.12.2026: DFR in 1080p 112 und 178 statt 107 s, 720p 40 und 55 statt 38 s
def ltx_way(model_id: str, cap: float | None = None) -> str:
    """Was von den eigenen Kernen für LTX-2.5 die Karte nutzt: „-b“ Dekoder und Blöcke in FP4, „-d“ Dekoder und Blöcke um ComfyUIs Matrizen, „“ nichts davon."""
    if cap is None:
        if gpu.vendor() != "nvidia" or gpu.cpu_mode():
            return ""
        cap = gpu.compute_cap()
    if (cap or 0.0) < 8.0:
        return ""
    return "-b" if (cap or 0.0) >= 12.0 and "nvfp4" in model_id else "-d"


def ltx_slower(model_id: str, guided: bool = False, own: bool = True) -> float:
    """Aufschlag auf die Referenzzeit von LTX-2.5 für das, was diese Karte von den eigenen Kernen nicht nutzt; own=False: Der Auftrag wählt sie ab."""
    return {"-b": 1.0, "-d": 1.06 if guided else 1.08, "": 1.65}[ltx_way(model_id) if own else ""]


# Qwen-Image, FLUX 3 und Krea 2 rechnen in NVFP4 seit 1.16.0 mit eigenen Blöcken (comfy_nodes/nvai_image_fast.py). Die Referenzen sind ohne sie
# gemessen: was von der Zeit bleibt (31.12.2026, RTX 5060 Ti, je ein Bild alt und neu), bei FLUX 3 nur von den Schritten. In INT8 rechnet ComfyUI die
# Matrizen, die Blöcke bringen weniger (RTX 4060, je Block 15 und 18 %), FLUX 3 bleibt dort ganz bei ComfyUI
IMAGE_LEFT = {"qwenimage": 0.63, "krea2": 0.67, "flux3": 0.75}
IMAGE_LEFT_ALL = {**IMAGE_LEFT, "flux3": 0.95}  # am ganzen Auftrag mit neuem Prompt
IMAGE_LEFT_INT8 = {"qwenimage": 0.87, "krea2": 0.84}


def image_way(model_id: str, family: str, cap: float | None = None) -> str:
    """Womit die Karte dieses Bildmodell rechnet: „-b“ eigene Blöcke in FP4 (NVFP4 auf RTX 50), „-d“ eigene Blöcke um ComfyUIs INT8-Matrizen (ab RTX 30), sonst leer."""
    if family not in IMAGE_LEFT:
        return ""
    if cap is None:
        if gpu.vendor() != "nvidia" or gpu.cpu_mode():
            return ""
        cap = gpu.compute_cap()
    if "nvfp4" in model_id:
        return "-b" if (cap or 0.0) >= 12.0 else ""
    return "-d" if "int8" in model_id and family in IMAGE_LEFT_INT8 and (cap or 0.0) >= 8.0 else ""


def image_left(way: str, family: str, whole: bool = False) -> float:
    """Was mit diesem Rechenweg (image_way) von der Zeit bis 1.15.0 bleibt; whole: ganzer Auftrag mit neuem Prompt, sonst nur die Schritte."""
    return {"b": IMAGE_LEFT_ALL if whole else IMAGE_LEFT, "d": IMAGE_LEFT_INT8}.get(way[-1:], {}).get(family, 1.0)


def _accel_factor(model: Any) -> float:
    """Faktor je Modell für die typische Zeit der Modellliste: so, wie ein Auftrag ohne eigene Angaben hier liefe."""
    family = getattr(model, "family", "") or ""
    if family in MINIMAX_FAMILIES:
        from . import jobs, registry
        entry = registry.get_entry(model.id)
        if entry:
            p: dict[str, Any] = {}
            jobs._apply_recommended(p, entry)
            return minimax_factor(entry, p)
    return no_int8_factor(model.id, family)


# Vulkan-Engine (stable-diffusion.cpp) auf Karten ohne CUDA/ROCm, seit 1.5.0 auch die GGUF-Modelle auf Radeons mit ROCm und
# 8 GB: Sekunden je Auftrag samt Programmstart, gemessen auf der Referenzkarte mit den Grenzen der Kartenklasse
# (docs/CARDS.md, 3.12.2026): "polaris" ohne FP16 (RX 400/500), "fp16" mit FP16, ohne Matrix-Einheiten (Vega, RX 5000,
# RX 6000). Bilder 1024², Video in 832 × 480 mit `frames` Bildern (rund 2 s).
VULKAN_REF: dict[str, dict[str, Any]] = {
    "flux2-klein-4b-gguf": {"polaris": 22, "fp16": 21, "task": "image_1024"},
    "zimage-turbo-gguf": {"polaris": 60, "fp16": 46, "task": "image_1024"},
    "flux3-klein-gguf": {"polaris": 92, "fp16": 65, "task": "image_1024"},
    "sdxl": {"polaris": 60, "fp16": 60, "task": "image_1024"},
    "wan": {"polaris": 975, "fp16": 852, "task": "video_2s_480", "frames": 33},
    "wan_vace": {"polaris": 975, "fp16": 852, "task": "video_2s_480", "frames": 33},
    "wan22-ti2v-5b-gguf": {"polaris": 589, "fp16": 714, "task": "video_2s_480", "frames": 49},
    # LTX-2.5 mit Ton, neu gemessen am 22.12.2026 (am 3.12. lief ein Spiel mit: 437 und 841 s, die Schritte schwankten)
    # Gemessen 147 und 125,5 s mit dem alten Speichern, das neue (sdcpp.run_video) spart rund 3 s. Die Schritte wachsen
    # linear mit Bildern und Fläche (ganze Karte: 25, 63 und 151 s bei 832 x 480 x 49, x 121 und 1280 x 704 x 121), gut
    # ein Viertel bleibt fest.
    "ltx25-distilled-gguf": {"polaris": 144, "fp16": 122, "task": "video_2s_480", "frames": 49, "fixed": 0.28},
}
# Eine echte Karte braucht länger als die nachgestellte Klasse, grob im Verhältnis ihrer FP32-Leistung (die Shader der
# Vulkan-Engine rechnen ohne Matrix-Einheiten): Referenz 23,7 TFLOPS. Datenblattwerte beim Boost-Takt, RDNA 3 ohne
# Dual-Issue; erste passende Zeile gilt.
REF_FP32_TFLOPS = 23.7
VULKAN_FP32: list[tuple[str, float]] = [
    (r"RX\s*470\b", 4.9), (r"RX\s*480\b", 5.8), (r"RX\s*570\b", 5.1), (r"RX\s*580", 6.2), (r"RX\s*590\b", 7.1),
    (r"Vega\s*56", 10.5), (r"Vega\s*64", 12.7), (r"Radeon\s*(Pro\s*)?VII", 13.4),
    (r"RX\s*5500", 5.2), (r"RX\s*5600", 7.2), (r"RX\s*5700\s*XT", 9.75), (r"RX\s*5700", 7.9),
    (r"RX\s*6400", 3.6), (r"RX\s*6500", 5.8), (r"RX\s*6600\s*XT", 10.6), (r"RX\s*6650", 10.8), (r"RX\s*6600", 8.9),
    (r"RX\s*7600", 10.9),
    (r"Arc.*A380", 4.1), (r"Arc.*A580", 12.3), (r"Arc.*A750", 17.2), (r"Arc.*A770", 19.7), (r"Arc.*B570", 11.5),
    (r"Arc.*B580", 13.7),
    # Arc Pro (seit 1.9.15, GitHub-Issue #10): Intels Datenblätter; B50 aus Takt und Kernen gerechnet (2,6 GHz × 16 × 256)
    (r"Arc.*B70\b", 22.9), (r"Arc.*B65\b", 12.3), (r"Arc.*B60\b", 12.3), (r"Arc.*B50\b", 10.6),
]


def vulkan_class(name: str) -> str:
    """Klasse der Vulkan-Messungen: "polaris" (RX 400/500 und ältere GCN-Karten, GTX 900 und GTX 10: Vulkan ohne FP16),
    sonst "fp16"."""
    if re.search(r"nvidia|geforce|quadro|tesla|titan", name or "", re.I):
        return "polaris" if (gpu._cap_by_name(name) or 9.0) < 7.0 else "fp16"
    return "polaris" if re.search(r"RX\s*[45]\d0\b|\bR[79]\s*\d{3}\b", name or "", re.I) else "fp16"


def vulkan_factor(name: str) -> float:
    """Wie viel länger die Karte braucht als ihre Klasse auf der Referenzkarte: FP32-Leistung aus hardware.json, sonst aus
    VULKAN_FP32. Unbekannte Karten: RX 580 rund 4-mal, sonst 2-mal (wie RX 5700 XT und Vega 64, docs/CARDS.md)."""
    known = (match_device(name) or {}).get("fp32_tflops")
    if known:
        return REF_FP32_TFLOPS / float(known)
    for pattern, tflops in VULKAN_FP32:
        if re.search(pattern, name or "", re.I):
            return REF_FP32_TFLOPS / tflops
    return 4.0 if vulkan_class(name) == "polaris" else 2.0


def vulkan_reference(model_id: str, family: str, name: str) -> tuple[float, dict[str, Any]] | None:
    """Sekunden eines typischen Auftrags über die Vulkan-Engine auf dieser Karte und die Bezugsgröße, oder None."""
    ref = VULKAN_REF.get(model_id) or VULKAN_REF.get(family)
    if not ref:
        return None
    return ref[vulkan_class(name)] * vulkan_factor(name), ref


def _vulkan_here(model: Any) -> bool:
    """Rechnet dieses Modell hier über die Vulkan-Engine? Ohne CUDA/ROCm alles mit Eintrag in VULKAN_REF, sobald die
    Engine eingerichtet ist; auf Radeons mit ROCm und 8 GB nur die GGUF-Modelle (sdcpp.gguf_card)."""
    from . import registry, sdcpp
    entry = registry.get_entry(getattr(model, "id", "")) if getattr(model, "id", None) else None
    if not entry or entry.get("kind") not in ("image", "video") or not sdcpp.handles(entry, entry["kind"]):
        return False  # etwa Wan 2.1 I2V 14B oder die SDXL-VAE: gleiche Familie, aber nicht über sd.cpp
    return bool(gpu.cpu_mode()) or (entry.get("engine") == "sdcpp" and sdcpp.gguf_card())


@lru_cache(maxsize=1)
def catalog() -> dict[str, Any]:
    try:
        return json.loads(CATALOG_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"devices": []}


def match_device(name: str, memory_gb: float | None = None) -> dict[str, Any] | None:
    """Eintrag zu einem Gerätenamen: einer der `match`-Teile kommt vor, kein `exclude`-Teil; bei mehreren der genaueste
    (längster Treffer), bei Varianten mit gleichem Namen (RTX 5060 Ti 8/16 GB, 3080 10/12 GB …) die passende Speichergröße."""
    n = " ".join((name or "").lower().split())
    hits = []
    for d in catalog().get("devices", []):
        found = [m for m in d.get("match") or [] if m in n]
        if found and not any(x in n for x in d.get("exclude") or []):
            hits.append((max(len(m) for m in found), d))
    if not hits:
        return None
    if memory_gb:
        sized = [h for h in hits if any(abs(float(g) - memory_gb) <= 1.5 for g in h[1].get("memory_gb") or [])]
        hits = sized or hits
    return max(hits, key=lambda h: h[0])[1]


def metric(dev: dict[str, Any] | None) -> tuple[float | None, str]:
    """Durchsatz für den Rechenweg der Karte und dessen Name (fp4, int8, fp16, fp32, amd, apple); fp4 in FP4-TFLOPS, alle
    übrigen als INT8-TOPS, so wie sie in der Praxis ankommen."""
    if not dev:
        return None, ""
    vendor = dev.get("vendor")
    if vendor == "nvidia":
        if (dev.get("compute_cap") or 0) >= 12 and dev.get("fp4_tflops"):
            return float(dev["fp4_tflops"]), "fp4"
        if dev.get("int8_tops"):
            return float(dev["int8_tops"]), "int8"
        if dev.get("fp16_tflops"):
            return PLAIN_STEP * float(dev["fp16_tflops"]), "fp16"
        if dev.get("fp32_tflops"):
            return PLAIN_STEP * GTX16_EFFICIENCY * float(dev["fp32_tflops"]), "fp32"
    if vendor == "amd":
        if dev.get("matrix_units") is False:
            return PLAIN_STEP * AMD_EFFICIENCY * float(dev["fp16_tflops"]), "amd"
        v = dev.get("fp8_tflops") or dev.get("int8_tops") or dev.get("fp16_tflops")
        return (float(v) * AMD_EFFICIENCY, "amd") if v else (None, "")
    if vendor == "apple":
        return (float(dev["fp16_tflops"]), "apple") if dev.get("fp16_tflops") else (None, "")
    return None, ""


def speed(dev: dict[str, Any] | None) -> float | None:
    """Wie viel schneller (>1) oder langsamer (<1) als die Referenzkarte; None ohne Katalogwerte."""
    ref = next((d for d in catalog().get("devices", []) if d.get("id") == REFERENCE_ID), None)
    mine, path = metric(dev)
    if not mine or not ref:
        return None
    base = float(ref["fp4_tflops"]) if path in ("fp4", "apple") else float(ref["int8_tops"]) * INT8_STEP
    return max(0.01, min(20.0, mine / base))


def unknown_speed(card: dict[str, Any]) -> float | None:
    """Vorsichtige Annahme für eine Karte ohne Katalogeintrag, nach Hersteller und Bauart (UNKNOWN_SPEED)."""
    if card.get("vendor") == "nvidia":
        cap = card.get("compute_cap") or gpu._cap_by_name(str(card.get("name") or "")) or 0
        kind = "fp4" if cap >= 10 else "gtx16" if gpu.no_tensor_cores(card) else "int8"
        return UNKNOWN_SPEED[kind]
    if card.get("vendor") == "amd":
        return UNKNOWN_SPEED.get(f"rdna{gpu.rdna(card.get('arch'))}", UNKNOWN_SPEED["rdna1"])
    return None


def speed_for(prof: dict[str, Any], family: str) -> float:
    """Geschwindigkeit dieser Karte für eine Modellfamilie: wie profile()["speed"], bei Familien in FP16 (FP16_FAMILIES)
    auf Karten ohne Matrix-Einheiten höher, weil auch die Referenz dort kein INT8 rechnete."""
    sp = float(prof.get("speed") or 1.0)
    return sp * PLAIN_STEP if prof.get("plain") and family in FP16_FAMILIES else sp


def profile() -> dict[str, Any]:
    """Die rechnende Karte (die für Bilder und Videos; ohne eigene Zuordnung die stärkste) mit Katalogeintrag."""
    card = gpu.detect()
    if card is None:
        return {"name": None, "vendor": None, "vram_gb": None, "catalog_id": None, "arch": None, "speed": None,
                "path": None, "uncertain": False, "reference": REFERENCE_NAME}
    vram = card.get("vram_total_gb")
    dev = match_device(card.get("name") or "", vram)
    cpu = bool(gpu.cpu_mode())
    # rechnet auf dem Prozessor (gpu.cpu_mode): die Werte der Karte gelten nicht; ohne Katalogeintrag eine vorsichtige
    # Annahme (seit 1.9.16), damit nicht jede unbekannte Karte so schnell wie die Referenzkarte aussieht
    known = None if cpu else speed(dev)
    sp = None if cpu else known or unknown_speed(card)
    path = metric(dev)[1] or None
    if cpu:
        from . import sdcpp
        # Bilder und Videos über die Vulkan-Engine: Zeiten aus den Klassenmessungen (VULKAN_REF, seit 1.5.0)
        path = "vulkan" if sdcpp.active() else None
    return {"name": card.get("name"), "vendor": card.get("vendor"), "vram_gb": vram,
            "catalog_id": dev.get("id") if dev else None, "catalog_name": dev.get("name") if dev else None,
            "arch": dev.get("arch") if dev else None, "laptop": bool(dev.get("laptop")) if dev else None,
            "speed": round(sp, 2) if sp else None, "path": path,
            "uncertain": bool(dev and dev.get("uncertain")) or bool(sp and not known), "reference": REFERENCE_NAME,
            "cpu_mode": cpu, "assumed": bool(sp and not known),
            # ohne Matrix-Einheiten (RDNA 1 und 2, GTX 16): INT8-Fassungen rechnen in FP16 oder FP32 (speed_for)
            "plain": bool(dev and (dev.get("matrix_units") is False or metric(dev)[1] == "fp32")),
            # rechnet die Karte INT8-Attention (Videomodelle; ohne sie gelten die Aufschläge NO_INT8_ATTENTION)
            "int8_attention": False if cpu else int8_attention_here(),
            "tela": _tela_card()}


def _tela_card() -> bool:
    """Läuft MiniMax H3 hier über tela (RTX 30/40/50)? Für orientation.pick (seit 1.9.16)."""
    from . import tela
    return bool(tela.card_ok())


# Auf einem anderen Kartenmodell selbst gemessen (seit 1.8.3): Sekunden für dieselbe Aufgabe wie MODEL_REF; gilt dort
# statt Referenz geteilt durch die Geschwindigkeit, die das Verhältnis der Datenblattwerte nicht trifft. RX 9060 XT
# 16 GB, Bericht eines Testers mit NVAI-open 1.8.1, INT8-Attention an: LTX-2.5 in 1280 × 704, 121 Bilder mit Ton,
# 349 s Rechnen in ComfyUI (Abtasten ~73 s, Dekodieren ~212 s; der Diffusions-Decoder rechnet dort mit der langsamen
# Ersatz-Attention, weil ComfyUIs Flash-Attention-Probe auf RDNA 4 scheiterte), geschätzt waren 235 s; Wan 2.2
# A14B mit Lightning in 1280 × 720, 81 Bilder 487 s, geschätzt waren rund 890 s (Startbild oder Text nicht genannt).
DEVICE_REF: dict[str, dict[str, tuple[float, str]]] = {
    # RTX 4060 8 GB an PCIe 4.0 x4 (31.12.2026), geschätzt war das Anderthalb- bis Doppelte: FLUX 3 NVFP4 19 s mit bekanntem Prompt
    # (bis 1.15.0 28), dazu rund 9 s fürs Ausbauen mit der W4A8-Fassung (INT8 passt nicht hinein: 106 s, jobs.TEXT_SLOW_S); Krea 2 26 bis 30 s (36), MOSS-Image mit
    # 50 Schritten 75 s samt Ausbau, LTX-2.5 W4A8 in 1280 × 704, 5 s mit Ton, 122 s samt Laden
    "rtx-4060": {
        "flux3": (28, "image_1024"),
        "krea2": (28, "image_1024"),
        "moss_image": (75, "image_1024"),
        "ltx25": (64, "video_5s_720"),  # seit 1.16.0 mit eigenem Dekoder, davor 122 s
        # mit tela aus dem Arbeitsspeicher (INT8): „Bestes Bild“ 5,2 s in 492 s neben der RTX 5060 Ti, 1280 × 704 in 316 s; geschätzt
        # waren 615 und 416 s, bei nur zwei wartenden Clips hätte sie deshalb keinen genommen
        "minimax_h3": (660, "video_5s_768"),
        "minimax_h3_ref2va": (660, "video_5s_768"),
        "expand_prompt": (9, ""),
        "qwen3_tts": (3.2, "line"),  # 1.1.2027: je Zeile 1,25- bis 1,45-mal so lang wie die RTX 5060 Ti
    },
    "rx-9060-xt-16": {
        "ltx25": (340, "video_5s_720"),  # gemessen 349 s, seit 1.16.0 speichert NVAI-open schneller
        "wan22-t2v-a14b": (487, "video_5s_720"),
        "wan22-i2v-a14b": (487, "video_5s_720"),
    },
    # „@32“: nur mit so viel Speicher. Karten mit doppeltem Speicher gibt es umgebaut bei Vermietern (Remote-GPU); mit 16 GB
    # müssten dieselben Modelle auslagern. Gemessen am 25.12.2026 auf einem Server mit 32 GB RAM (--fast-disk): FLUX 3 INT8
    # mit neuem Prompt 23,6 s (bekannter Prompt 4,7 s), LTX-2.5 INT8 in 1920 × 1088, 5 s, Standard 107,6 s (DFR 152 s)
    "rtx-4080-super@32": {
        "flux3": (24, "image_1024"),
        "ltx25": (76, "video_5s_1080"),  # gemessen 107,6 s mit ComfyUIs Dekoder, umgerechnet auf den eigenen
        "longcat_avatar": (513, "video_5s_720"),
    },
}


def device_ref(model_id: str, family: str, catalog_id: str | None, vram_gb: float | None = None) -> tuple[float, str] | None:
    """Auf diesem Kartenmodell gemessene Zeit (DEVICE_REF), sonst None. „kennung@32“ gilt nur mit so viel Speicher."""
    d = DEVICE_REF.get(f"{catalog_id}@{round(vram_gb or 0)}") or DEVICE_REF.get(catalog_id or "") or {}
    return d.get(model_id) or d.get(family)


def _ref_for(model_id: str, family: str) -> tuple[float, str] | None:
    return MODEL_REF.get(model_id) or MODEL_REF.get(family)


def estimates(models: list[Any]) -> dict[str, dict[str, Any]]:
    """Typische Rechenzeit je Modell auf dieser Karte (Referenzmessung geteilt durch die Geschwindigkeit). Nur für die
    Fassung, die der Server für diese Karte empfiehlt, oder Familien ohne Empfehlung: Andere Fassungen (INT8 auf einer
    RTX 50, bf16) liefen auf der Referenz nicht so und bekämen eine falsche Zahl."""
    prof = profile()
    out: dict[str, dict[str, Any]] = {}
    for m in models:
        # über die Vulkan-Engine: Klassenmessung mal Leistungsfaktor der Karte, immer grob (seit 1.5.0)
        ref = vulkan_reference(m.id, m.family or "", prof.get("name") or "")
        if ref is not None and _vulkan_here(m):
            out[m.id] = {"seconds": round(ref[0], 1), "task": ref[1]["task"], "measured": False, "rough": True}
    if prof.get("cpu_mode"):
        return out  # sonst rechnet hier alles auf dem Prozessor: dort stimmt keine Zeit der Referenzkarte
    smaller = bool(prof["vram_gb"]) and prof["vram_gb"] < REF_VRAM_GB - 0.5
    fam_has_rec = {m.family for m in models if getattr(m, "recommended", False)}
    for m in models:
        ref = _ref_for(m.id, m.family)
        if not ref or (m.family in fam_has_rec and not m.recommended) or m.id in out:
            continue
        if not computes_here(getattr(m, "kind", "") or "", m.family or ""):
            continue  # rechnet hier nicht (Radeon: 3D, Kandinsky 6)
        dev = device_ref(m.id, m.family or "", prof.get("catalog_id"), prof.get("vram_gb"))
        if dev:
            ref = dev  # auf diesem Kartenmodell gemessen (seit 1.8.3), mit seiner eigenen Aufgabe (Format)
            # ohne INT8-Attention gemessen, wo die Karte sie nicht kann: der Aufschlag steckt schon darin
            seconds = dev[0] * (_accel_factor(m) if int8_attention_here() or (m.family or "") in MINIMAX_FAMILIES else 1.0)
        else:
            seconds = ref[0] / speed_for(prof, m.family or "") * _accel_factor(m) * (ltx_slower(m.id) if m.family == "ltx25" else 1.0)
            seconds *= image_left(image_way(m.id, m.family or ""), m.family or "", True)
        rough_here = ((m.family or "") in MINIMAX_FAMILIES and not int8_attention_here()
                      or (m.family or "") in ROUGH_REF and not dev)
        if m.fits_vram == "nein" and smaller and not dev:
            seconds *= 1.5  # wird je Schritt nachgeladen (gpu.fits); auf der Referenz schon in den Messwerten
        out[m.id] = {"seconds": round(seconds, 1), "task": ref[1],
                     "measured": (prof["catalog_id"] == REFERENCE_ID and (m.family or "") not in ROUGH_REF) or bool(dev),
                     **({"rough": True} if rough_here or prof.get("assumed") else {})}
    return out
