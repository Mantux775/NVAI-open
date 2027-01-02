"""Schalter für INT8-Attention im Klappmenü der Speicher-Anzeige (seit 1.6.0).

- **Radeon (RDNA 3, 3.5, 4):** comfy-kitchen 0.2.41 (ComfyUIs Pin) bringt einen eigenen HIP-Kern für INT8-Attention mit,
  auch mit Maske (hardware.amd_int8_attention). Auf NVIDIA machte er LTX-2.5 1,3-mal und Wan 2.2 A14B 1,75- bis
  1,85-mal so schnell; auf einer Radeon ist er für NVAI-open noch ungemessen. Eingeschaltet gilt er dort wie auf NVIDIA
  als Fähigkeit und Vorwahl der Videomodelle. Nutzer 5.12.2026: „baue "RDNA 4" schalter in das "Vram" klappmenü unten
  ein, es soll nur dann erscheinen wenn es unterstuzt wird.“
- **Bilder:** Dieselbe Attention im Diffusionsmodell von Qwen-Image-2512, FLUX 3 Klein und Krea 2 (Knoten „Model
  Attention Backend“ hinter dem Modell-Lader, Text-Encoder unverändert). Gemessen 5.12.2026 auf der RTX 5060 Ti, warm,
  gleiche Seeds: Qwen 50 Schritte 73,5 statt 88,7 s, 25 Schritte 37,0 statt 46,6 s, FLUX 3 6,7 statt 7,9 s, Krea 2
  14,3 statt 15,4 s. Bei gleichem Seed entsteht ein anderes Bild (Schrift in 8 von 8 richtig, einmal ein Seilgriff
  falsch); deshalb ein Schalter, keine Vorgabe (Nutzer 5.12.: „ja als schalter anbieten“).

- **Eigene Rechenkerne auf einer Radeon** (seit 1.18.0, radeon_kernels.py): an, solange die Prüfung auf der Karte bestanden ist.

Gespeichert in <Daten>/attention.json: {"radeon": bool, "images": bool, "kernels": bool}.
"""
from __future__ import annotations

import json
from typing import Any

from . import config, gpu

# Gemessene Bildmodelle (Workflow-Namen des Katalogs)
# Workflow-Namen wie im Katalog (Rauchtest 5.12.: „flux3“/„krea2“ trafen FLUX 3 und Krea 2 nicht)
IMAGE_WORKFLOWS = {"qwen_image", "flux3_klein", "krea2_turbo"}
LOADERS = ("UNETLoader", "CheckpointLoaderSimple")
BACKEND = "comfy kitchen attention"


def _file():
    return config.DATA_DIR / "attention.json"


def settings() -> dict[str, bool]:
    try:
        raw = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    if not isinstance(raw, dict):
        raw = {}
    return {"radeon": raw.get("radeon") is True, "images": raw.get("images") is True, "kernels": raw.get("kernels") is not False}


def save(radeon: bool | None = None, images: bool | None = None, kernels: bool | None = None) -> dict[str, bool]:
    cur = settings()
    if radeon is not None:
        cur["radeon"] = bool(radeon)
    if images is not None:
        cur["images"] = bool(images)
    if kernels is not None:
        cur["kernels"] = bool(kernels)
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    _file().write_text(json.dumps(cur, indent=2), encoding="utf-8")
    return cur


def radeon_arch() -> str | None:
    """gfx-Kennung der Radeon, wenn sie Matrix-Einheiten für den Kern hat (RDNA 3, 3.5, 4) und ComfyUI auf ihr rechnet."""
    if gpu.vendor() != "amd" or gpu.cpu_mode():
        return None
    arch = str((gpu.detect() or {}).get("arch") or "")
    return arch if arch.startswith(("gfx11", "gfx12")) else None


def radeon_label(arch: str | None) -> str:
    if not arch:
        return ""
    if arch.startswith("gfx12"):
        return "RDNA 4"
    return "RDNA 3.5" if arch.startswith("gfx115") else "RDNA 3"


def _nvidia_ok() -> bool:
    cap = gpu.compute_cap()
    return cap is not None and cap >= 7.5


def images_supported() -> bool:
    """INT8-Attention für Bilder geht, wo sie überhaupt rechnet: NVIDIA ab SM 7.5, Radeon mit eingeschaltetem Schalter."""
    if _nvidia_ok():
        return True
    return bool(radeon_arch()) and settings()["radeon"]


def images_active(entry: dict[str, Any]) -> bool:
    return entry.get("workflow") in IMAGE_WORKFLOWS and settings()["images"] and images_supported()


def apply_images(graph: dict[str, Any]) -> dict[str, Any]:
    """Hinter jeden Modell-Lader einen Knoten „Model Attention Backend“; alle Abnehmer des Modells hängen danach an ihm
    (auch LoRA-Lader). Text-Encoder und VAE bleiben unberührt."""
    loaders = [nid for nid, n in graph.items() if n.get("class_type") in LOADERS]
    for nid in loaders:
        new = f"int8_{nid}"
        for oid, other in graph.items():
            for key, val in (other.get("inputs") or {}).items():
                if isinstance(val, list) and len(val) == 2 and str(val[0]) == str(nid) and val[1] == 0:
                    other["inputs"][key] = [new, 0]
        graph[new] = {"class_type": "ModelAttentionBackend", "inputs": {"model": [nid, 0], "attention": BACKEND}}
    return graph


def state() -> dict[str, Any]:
    """Für das Klappmenü: was es hier gibt und was an ist. Ein Schalter erscheint nur, wenn supported."""
    from . import radeon_kernels
    s = settings()
    arch = radeon_arch()
    return {
        "radeon": {"supported": bool(arch), "arch": arch, "label": radeon_label(arch), "on": s["radeon"]},
        "images": {"supported": images_supported(), "on": s["images"], "available_with_radeon": bool(arch)},
        "headroom": headroom_state(),
        "kernels": radeon_kernels.state(),
    }


def headroom_supported() -> bool:
    """Speicherreserve (1.9.5) zeigen: nur noch, wo sie eingestellt ist, damit man sie ausschalten kann. Seit 1.10.0 hält
    NVAILTXTimesteps die Zeitwerte klein, DFR in 1080p passt auch ohne sie (5 s: 262 s ohne, 271 s mit 2 GB Reserve), und
    Bilder rechnen mit ihr rund 9 % langsamer. Nach dem Ausschalten bleibt sie sichtbar, bis ComfyUI neu gestartet ist."""
    from . import comfy
    return comfy.headroom_gb() is not None or (comfy.headroom_just_off and comfy.restart_pending)


def headroom_state() -> dict[str, Any]:
    from . import comfy
    gb = comfy.headroom_gb()
    return {"supported": headroom_supported(), "on": gb is not None, "gb": gb or comfy.HEADROOM_GB,
            "pending": comfy.restart_pending}
