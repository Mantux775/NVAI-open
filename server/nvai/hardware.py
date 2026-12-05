"""Hardware-Katalog (seit 0.5.28; Nutzer 14.11.2026: „samele dafür ein katalog für unterschiedliche hardware und
platformen“, „nutze dieses hardware katalog auch bei model vorschlägen in Modelle und anderen berreichen“).

`hardware.json` beschreibt 110 Grafikkarten und Chips (NVIDIA RTX 20 bis 50 samt Laptops und Workstation-Karten, AMD
Radeon RX 7000/9000, Apple M1 bis M6) mit Speicher, Bandbreite und dichtem Rechendurchsatz je Genauigkeit, jeweils mit
Quellen und markierten Unsicherheiten (recherchiert 14.11.2026 aus Whitepapern, Datenblättern und Herstellerseiten).

Daraus:
- **profile():** die rechnende Karte mit Katalogeintrag und geschätzter Geschwindigkeit gegenüber der Referenzkarte, auf
  der alle Laufzeiten gemessen sind (RTX 5060 Ti 16 GB mit NVFP4-Fassungen).
- **estimates():** typische Rechenzeit je Modell für diese Karte (Modelle-Seite, Reiter Generieren, Assistent).

Die Geschwindigkeit ist eine grobe Schätzung aus Datenblattwerten: dichter FP4-Durchsatz für RTX 50 (NVFP4-Fassungen),
dichter INT8-Durchsatz für ältere NVIDIA-Karten (INT8-Fassungen), FP8 (RDNA 4) bzw. FP16 (RDNA 3) mit Abschlag für Radeon
unter ROCm. Gegenprobe an einem zweiten Messpunkt: RTX 4060 (INT8, 121 TOPS) gegen 5060 Ti (FP4, 379,5 TFLOPS) sagt
3,1-fach langsamer voraus, gemessen wurde mit FLUX 3 3,2-fach (23.10.2026).
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import gpu

CATALOG_FILE = Path(__file__).with_name("hardware.json")
REFERENCE_ID = "rtx-5060-ti-16"
REFERENCE_NAME = "NVIDIA GeForce RTX 5060 Ti 16 GB"
REF_VRAM_GB = 16.0
# Radeon unter ROCm erreicht weniger vom Datenblatt als CUDA mit fertigen Kernen (experimentell, notizen/gpu.md); grober
# Abschlag, die Zeiten sind dort als grob markiert
AMD_EFFICIENCY = 0.6

# Typische Aufträge je Modellfamilie (oder einzelnem Modell), gemessen auf der Referenzkarte, Sekunden
# (notizen/laufzeiten.md, CLAUDE.md „Laufzeiten“). task benennt die Einheit für die Anzeige.
MODEL_REF: dict[str, tuple[float, str]] = {
    "qwen-image-2512-lightning": (17, "image_1024"),
    "jeveration": (0.21, "image_512"),          # Jeveration: 193-235 ms je Entwurf, nur 512 × 512

    "qwenimage": (98, "image_1024"),            # Qwen-Image-2512 NVFP4, 1024², 50 Schritte
    "flux3": (30, "image_1024"),                # FLUX 3 Klein, 1024², neuer Prompt (bekannter 13–16 s)
    "krea2": (20, "image_1mp"),
    "moss_image": (51, "image_1mp"),
    "ltx25": (159, "video_5s_1080"),            # 1920 × 1088, 5 s, Standard mit INT8-Attention (30.11.; ohne 209 s), DFR 326 s
    "wan22-i2v-a14b": (308, "video_5s_720"),    # 1280 × 720, 5 s, Lightning + INT8-Attention (30.11.; ohne INT8 ~541 s)
    "wan22-t2v-a14b": (288, "video_5s_720"),    # dasselbe aus Text (ohne INT8 541 s)
    # Rapid AIO Mega v12 (Phr00t, VACE, reines fp8): 720p, 5 s, euler_a, INT8 (30.11.; dpmpp_sde 849 s)
    "wan22-rapid-mega-v12": (442, "video_5s_720"),
    "wan22-rapid-mega-v12-nsfw": (442, "video_5s_720"),
    "kandinsky6-pro-distill-int8": (996, "video_5s_480"),
    "kandinsky6-lite-distill-int8": (294, "video_5s_480"),
    "stable_audio": (12, "sfx_6s"),
    "stable_audio3": (10, "music_60s"),
    "qwen3_tts": (2.3, "line"),
    "triposg": (60, "mesh"),
    "trellis2": (75, "mesh"),
    "relayvsr": (38, "upscale_5s"),             # 1024 × 576 -> 2048 × 1152, 5 s
}

# Die Video-Referenzen oben liefen mit INT8-Attention (comfy-kitchen, NVIDIA ab SM 7.5). Ohne sie (Radeon, ältere
# NVIDIA, abgeschaltet) dauert derselbe Auftrag länger: LTX-2.5 1080p 209 statt 159 s, 720p 93 statt 76 s; Wan 2.2
# A14B 720p ~541 statt 288–308 s (30.11.2026). Bestätigt an einer RX 9060 XT (GitHub-Issue #5, 4.12.2026): LTX-2.5
# INT8, 1280 × 704, 5 s mit Ton und Startbild 353–366 s samt Laden; ohne diesen Aufschlag hieß es 213 s.
NO_INT8_ATTENTION: dict[str, float] = {"ltx25": 1.3, "wan22-i2v-a14b": 1.75, "wan22-t2v-a14b": 1.85}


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
    # LTX-2.5 mit Ton (seit 1.5.0): RX-580-Grenzen 437 s; mit FP16 841 s, die Schritte schwankten stark (gestört?)
    "ltx25-distilled-gguf": {"polaris": 437, "fp16": 841, "task": "video_2s_480", "frames": 49},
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
]


def vulkan_class(name: str) -> str:
    """Klasse der Vulkan-Messungen: "polaris" (RX 400/500 und ältere GCN-Karten, Vulkan ohne FP16), sonst "fp16"."""
    return "polaris" if re.search(r"RX\s*[45]\d0\b|\bR[79]\s*\d{3}\b", name or "", re.I) else "fp16"


def vulkan_factor(name: str) -> float:
    """Wie viel länger die Karte braucht als ihre Klasse auf der Referenzkarte. Unbekannte Karten: RX 580 rund 4-mal,
    sonst 2-mal (wie RX 5700 XT und Vega 64, docs/CARDS.md)."""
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
    """Durchsatz für den Rechenweg der Karte und dessen Name (fp4, int8, fp16, amd, apple)."""
    if not dev:
        return None, ""
    vendor = dev.get("vendor")
    if vendor == "nvidia":
        if (dev.get("compute_cap") or 0) >= 12 and dev.get("fp4_tflops"):
            return float(dev["fp4_tflops"]), "fp4"
        if dev.get("int8_tops"):
            return float(dev["int8_tops"]), "int8"
        if dev.get("fp16_tflops"):
            return 2 * float(dev["fp16_tflops"]), "fp16"
    if vendor == "amd":
        v = dev.get("fp8_tflops") or dev.get("fp16_tflops")
        return (float(v) * AMD_EFFICIENCY, "amd") if v else (None, "")
    if vendor == "apple":
        return (float(dev["fp16_tflops"]), "apple") if dev.get("fp16_tflops") else (None, "")
    return None, ""


def speed(dev: dict[str, Any] | None) -> float | None:
    """Wie viel schneller (>1) oder langsamer (<1) als die Referenzkarte; None ohne Katalogwerte."""
    ref = next((d for d in catalog().get("devices", []) if d.get("id") == REFERENCE_ID), None)
    mine, _ = metric(dev)
    base, _ = metric(ref)
    if not mine or not base:
        return None
    return max(0.05, min(20.0, mine / base))


def profile() -> dict[str, Any]:
    """Die rechnende Karte (die stärkste; so rechnet NVAI-open ohne eigene Zuordnung) mit Katalogeintrag."""
    cards = gpu.list_gpus()
    if not cards:
        return {"name": None, "vendor": None, "vram_gb": None, "catalog_id": None, "arch": None, "speed": None,
                "path": None, "uncertain": False, "reference": REFERENCE_NAME}
    card = max(cards, key=gpu.strength)
    vram = card.get("vram_total_gb")
    dev = match_device(card.get("name") or "", vram)
    cpu = bool(gpu.cpu_mode())
    sp = None if cpu else speed(dev)  # rechnet auf dem Prozessor (gpu.cpu_mode): die Werte der Karte gelten nicht
    path = metric(dev)[1] or None
    if cpu:
        from . import sdcpp
        # Bilder und Videos über die Vulkan-Engine: Zeiten aus den Klassenmessungen (VULKAN_REF, seit 1.5.0)
        path = "vulkan" if sdcpp.active() else None
    return {"name": card.get("name"), "vendor": card.get("vendor"), "vram_gb": vram,
            "catalog_id": dev.get("id") if dev else None, "catalog_name": dev.get("name") if dev else None,
            "arch": dev.get("arch") if dev else None, "laptop": bool(dev.get("laptop")) if dev else None,
            "speed": round(sp, 2) if sp else None, "path": path,
            "uncertain": bool(dev and dev.get("uncertain")), "reference": REFERENCE_NAME, "cpu_mode": cpu}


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
    sp = prof["speed"] or 1.0
    smaller = bool(prof["vram_gb"]) and prof["vram_gb"] < REF_VRAM_GB - 0.5
    fam_has_rec = {m.family for m in models if getattr(m, "recommended", False)}
    for m in models:
        ref = _ref_for(m.id, m.family)
        if not ref or (m.family in fam_has_rec and not m.recommended) or m.id in out:
            continue
        seconds = ref[0] / sp * no_int8_factor(m.id, m.family or "")
        if m.fits_vram == "nein" and smaller:
            seconds *= 1.5  # wird je Schritt nachgeladen (gpu.fits); auf der Referenz schon in den Messwerten
        out[m.id] = {"seconds": round(seconds, 1), "task": ref[1], "measured": prof["catalog_id"] == REFERENCE_ID}
    return out
