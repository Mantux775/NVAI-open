"""GPU-Erkennung ohne laufendes Backend.

ComfyUI meldet VRAM erst, wenn es laeuft. Fuer die Modellauswahl braucht der
Server die Zahl aber schon vorher -- sonst kann er nicht sagen, welches Modell
auf diese Karte passt. nvidia-smi liegt auf jedem NVIDIA-System im Systempfad
und antwortet in Millisekunden.

Seit 0.5 (experimentell): alle Karten statt nur der ersten, und AMD-Karten (ROCm).
Seit 1.9.15 zaehlen Radeon und Intel Arc nur, wenn sie wirklich im Rechner stecken
(display.py); bis dahin blieb eine ausgebaute Radeon in der Liste.
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from typing import Any, Callable

from pathlib import Path

from . import config, display, lanes, memo, remote
from .i18n import t

# Ergebnis kurz halten: die Karte wechselt nicht waehrend der Laufzeit, aber ein
# Prozessaufruf pro Health-Abfrage waere trotzdem Verschwendung.
_cache: list[dict[str, Any]] | None = None
_cached_at = 0.0
_choices: tuple[float, list[dict[str, Any]]] = (0.0, [])
_TTL = 300.0

ROLES = ("image", "text", "mesh")
ASSIGNMENT_FILE = config.DATA_DIR / "gpus.json"

# Karten nach Steckplatz zaehlen, wie nvidia-smi. CUDA sortiert sonst "schnellste zuerst", dann
# meinte --cuda-device 1 in ComfyUI auf manchen Rechnern eine andere Karte als GPU 1 in NVAI-open.
# Wird vom Server an ComfyUI und die 3D-Worker vererbt.
os.environ.setdefault("CUDA_DEVICE_ORDER", "PCI_BUS_ID")


def _nvidia() -> list[dict[str, Any]]:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return []
    try:
        out = subprocess.run(
            [exe, "--query-gpu=index,name,memory.total,compute_cap,pci.bus", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, errors="replace", timeout=8, check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout.strip()
    except (subprocess.SubprocessError, OSError):
        return []
    cards = []
    for line in out.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 3 or not parts[0].isdigit() or not parts[2].isdigit():
            continue
        try:
            # 12.0 = RTX 50 (Blackwell), 8.9 = RTX 40, 8.6 = RTX 30, 7.5 = RTX 20
            compute_cap = float(parts[3])
        except (IndexError, ValueError):
            compute_cap = None
        try:
            bus = int(parts[4], 16)  # Steckplatz („0x08“): daran erkennt gpu_busy, welche Karte ein Programm benutzt
        except (IndexError, ValueError):
            bus = None
        total_mb = int(parts[2])
        cards.append({"index": int(parts[0]), "vendor": "nvidia", "name": parts[1],
                      "vram_total_mb": total_mb, "vram_total_gb": round(total_mb / 1024, 1),
                      "compute_cap": compute_cap, "bus": bus})
    pcie = _nvidia_pcie(exe)
    for card in cards:
        card.update(pcie.get(card["index"], {"pcie_gen": None, "pcie_width": None, "pcie_gbps": None}))
    return cards


# Nutzbare PCIe-Bandbreite je Lane in GB/s nach Generation
_PCIE_LANE_GBPS = {1: 0.25, 2: 0.5, 3: 0.985, 4: 1.969, 5: 3.938, 6: 7.563}


def _nvidia_pcie(exe: str) -> dict[int, dict[str, Any]]:
    """Anschluss je Karte: hoechste moegliche Generation (die aktuelle faellt im Leerlauf auf 1) und
    ausgehandelte Breite. Eigener Aufruf, weil aeltere Treiber die Felder womoeglich nicht kennen --
    dann bleibt die Kartenerkennung trotzdem intakt. Gemessen 25.10.: Die RTX 4060 am Riser meldet
    Gen 3 x4 (3,9 GB/s), die RTX 5060 Ti Gen 4 x8 (15,8 GB/s)."""
    try:
        out = subprocess.run(
            [exe, "--query-gpu=index,pcie.link.gen.max,pcie.link.width.current",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, errors="replace", timeout=8, check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout.strip()
    except (subprocess.SubprocessError, OSError):
        return {}
    info: dict[int, dict[str, Any]] = {}
    for line in out.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 3 or not all(p.isdigit() for p in parts[:3]):
            continue
        gen, width = int(parts[1]), int(parts[2])
        gbps = _PCIE_LANE_GBPS.get(gen)
        info[int(parts[0])] = {"pcie_gen": gen, "pcie_width": width,
                               "pcie_gbps": round(gbps * width, 1) if gbps else None}
    return info


# Der mitgelieferte PyTorch-Bau (CUDA 13.0) hat Rechenkerne ab Compute Capability 7.5: GTX 16, RTX 20 und neuer. Auf
# GTX 900, GTX 10, den Titan bis zur Titan V, Quadro K/M/P/GV100 und Tesla K/M/P/V100 startete ComfyUI bis 1.9.15 ganz
# normal, dann brach jeder Auftrag ab („no kernel image is available for execution on the device“). Seit 1.9.16 rechnen
# sie ueber Vulkan wie eine RX 580 (cpu_mode, reason "nvidia_unsupported"). Dieselbe Regel steht in
# packaging\windows\install-runtime.ps1 (Test-OldNvidia) und nvai-setup.iss (CudaOk).
CUDA_MIN_CAP = 7.5
# Compute Capability nach dem Namen, wenn nvidia-smi sie nicht nennt; das erste Muster gewinnt
NVIDIA_CAPS: list[tuple[str, float]] = [
    (r"\bAda\b", 8.9),  # RTX 500 bis 6000 Ada
    (r"RTX\s*PRO\s*\d{3,4}", 12.0),  # RTX PRO 500 bis 6000 (Blackwell)
    (r"Quadro\s*RTX|TITAN\s*RTX|\bT(?:4|\d{3,4})\b", 7.5),  # Turing: Quadro RTX 3000 bis 8000, T400 bis T2000
    (r"RTX\s*A\d{3,4}", 8.6),  # RTX A400 bis A6000
    (r"RTX\s*50\d{2}", 12.0), (r"RTX\s*40\d{2}", 8.9), (r"RTX\s*30\d{2}|RTX\s*2050|MX\s*570", 8.6),
    (r"RTX\s*20\d{2}|GTX\s*16\d{2}|MX\s*[45]50", 7.5),
    (r"TITAN\s*V\b|GV100|V100", 7.0),
    (r"GTX?\s*10\d{2}|TITAN\s*Xp?\b|Quadro\s*G?P\d+|Tesla\s*P\d+|MX\s*[1-3]\d{2}", 6.1),
    (r"GTX\s*9\d{2}|GTX\s*750|Quadro\s*M\d+|Tesla\s*M\d+|\b9[1-4]0MX?\b", 5.2),
    (r"GTX?\s*[4-8]\d{2}|TITAN|Quadro\s*K?\d{3,4}|Tesla\s*[CK]\d+|\bNVS\b", 3.5),
]


def nvidia_unsupported(card: dict[str, Any]) -> bool:
    """GeForce, Titan, Quadro oder Tesla, auf der der mitgelieferte PyTorch-Bau nicht rechnet (aelter als GTX 16 und
    RTX 20)? Unbekannte Namen gelten als neu."""
    if card.get("vendor") != "nvidia":
        return False
    cap = card.get("compute_cap") or _cap_by_name(str(card.get("name") or ""))
    return cap is not None and cap < CUDA_MIN_CAP


def no_tensor_cores(card: dict[str, Any]) -> bool:
    """GeForce GTX 16, MX450/MX550 und die kleinen T-Karten (T400 bis T2000): CUDA ja, aber keine Tensor-Einheiten. ComfyUI
    rechnet sie in FP32, die großen INT8-Modelle bräuchten dort über eine Stunde je Bild (seit 1.9.16)."""
    return card.get("vendor") == "nvidia" and bool(
        re.search(r"GTX\s*16\d{2}|MX\s*[45]50|\bT\d{3,4}\b", str(card.get("name") or ""), re.IGNORECASE))


def has_cuda() -> bool:
    """Rechnet PyTorch hier mit CUDA auf der Karte? Fuer alles, was nur dort laeuft (Training, Jeveration, 3D)."""
    return vendor() == "nvidia" and cpu_mode() is None


# AMD-Architektur (gfx-Ziel) aus dem Kartennamen; die Treiberdaten in der Registry nennen sie nicht. Danach richten
# sich die Empfehlung (RDNA4 rechnet FP8 in Hardware, RDNA3 nicht) und die ROCm-Kernel, die install-runtime.ps1
# laedt (dieselbe Tabelle steht dort). Quelle: ComfyUIs README (AMD unter Windows, ROCm 10) und AMDs
# Zieltabelle (github.com/ROCm/TheRock, RELEASES.md). Reihenfolge zaehlt: das erste Muster gewinnt.
AMD_TARGETS: list[tuple[str, str]] = [
    (r"RX\s*9070|R9700|AI\s*PRO\s*R9", "gfx1201"),
    (r"RX\s*9060", "gfx1200"),
    (r"RX\s*7900|W7900|W7800", "gfx1100"),
    (r"RX\s*7800|RX\s*7700|W7700", "gfx1101"),
    (r"RX\s*76[05]0|W7600|W7500", "gfx1102"),
    (r"8060S|8050S|8040S|AI\s*Max", "gfx1151"),
    (r"890M|880M", "gfx1150"),
    (r"780M|760M|740M", "gfx1103"),
    # RX 6000 in Laptops (seit 0.5.38): die S-Modelle sind Navi 23, RX 6800M/6850M XT Navi 22
    (r"RX\s*6[678]00S", "gfx1032"),
    (r"RX\s*67[05]0|RX\s*68[05]0M", "gfx1031"),
    (r"RX\s*69[05]0|RX\s*6800|W6800|V620", "gfx1030"),
    (r"RX\s*66[05]0|RX\s*6600|W6600", "gfx1032"),
    # Seit 0.5.38 experimentell (AMD_EXPERIMENTAL): RX 6500/6400/6300 (Navi 24) und RX 5000 (Navi 10, 12, 14)
    (r"RX\s*6[345][05]0|W6[34]00", "gfx1034"),
    (r"Pro\s*5600M|V520", "gfx1011"),
    (r"RX\s*5[67]00|W5700|Pro\s*5700", "gfx1010"),
    (r"RX\s*5[345]\d0|W5[35]00|Pro\s*5[35]00", "gfx1012"),
]
# Karten, fuer die AMD erst seit Herbst 2026 PyTorch-Pakete fuer Windows anbietet (dieselbe Fassung, PyTorch 2.13 mit
# ROCm 10.0; Nutzer 24.11.2026: „bau ROCm für RX 5000 und 6000 so ein. keine zluda.“). Auf echter Karte ungemessen,
# bei RX 5000 berichten Nutzer anderer Programme von schwacher Leistung: Das Setup richtet ROCm ein und prueft es, die
# Vorgabe bleibt aber Vulkan; ComfyUI mit ROCm ist eine Wahl unter „Deine Hardware“ (rocm_optional, engine.py).
AMD_EXPERIMENTAL: tuple[str, ...] = ("gfx1010", "gfx1011", "gfx1012", "gfx1034")


# Radeons, die AMDs PyTorch fuer Windows (ROCm) nicht kennt: Vega und Radeon VII (gfx90x), Polaris (RX 400/500, gfx80x)
# und aeltere GCN-Karten, dazu RX-5000-Namen ohne Eintrag in AMD_TARGETS (bis 0.5.37 alle RX 5000). Auf ihnen rechnet
# kein ROCm-Bau; eine RX 5700 XT stuerzte mit den Kerneln der RX 9000/7000 beim Pruefen der Karte sogar ab (access
# violation in torch.cuda.is_available, GitHub-Issue #3, 17.11.2026). NVAI-open rechnet dann auf dem Prozessor
# (cpu_mode). Dieselbe Liste steht in packaging\windows\install-runtime.ps1.
# „R9 390“ braucht das Leerzeichen: R9700 (Radeon AI PRO, RDNA4) gehoert nicht dazu.
AMD_UNSUPPORTED: tuple[str, ...] = (r"RX\s*5\d{3}", r"\bW5\d{3}\b", r"Vega", r"Radeon\s*(Pro\s*)?VII", r"RX\s*[45]\d0\b",
                                    r"\bR[579]\s+(\d{3}|Fury|Nano)", r"\bHD\s*[5-8]\d{3}")
# Umgebung fuer Prozesse ohne Grafikkarte: die Karte vor ROCm/CUDA verbergen, damit torch sie gar nicht erst anfasst.
CPU_ENV = {"HIP_VISIBLE_DEVICES": "-1", "CUDA_VISIBLE_DEVICES": "-1"}


def amd_unsupported(name: str) -> bool:
    """Kennt AMDs PyTorch fuer Windows diese Radeon nicht (Vega, Polaris und aelter)? Karten mit gfx-Ziel in
    AMD_TARGETS zaehlen nie dazu (seit 0.5.38 auch RX 5000 und RX 6500/6400)."""
    import re
    if amd_arch(name):
        return False
    return any(re.search(p, name or "", re.IGNORECASE) for p in AMD_UNSUPPORTED)


def _gpu_mode_note() -> dict[str, Any]:
    """Vermerk des Setups in DATA_DIR/gpu_mode.json (install-runtime.ps1), {} ohne ihn."""
    try:
        saved = json.loads((config.DATA_DIR / "gpu_mode.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return saved if isinstance(saved, dict) else {}


def rocm_optional() -> dict[str, Any] | None:
    """Radeon RX 5000 oder RX 6500/6400 (AMD_EXPERIMENTAL, seit 0.5.38), auf der die Pruefrechnung des Setups mit ROCm
    lief: Vermerk {"mode": "rocm_optional", "cards", "targets", "vulkan", "audio"} in gpu_mode.json, sonst None. Bilder
    und Videos rechnen dort zunaechst ueber Vulkan wie auf Karten ohne ROCm (cpu_mode mit reason "rocm_optional");
    ComfyUI mit ROCm auf der Karte ist die Wahl „ComfyUI (ROCm, experimentell)“ unter „Deine Hardware“
    (engine.rocm_chosen)."""
    note = _gpu_mode_note()
    if note.get("mode") != "rocm_optional" or vendor() != "amd":
        return None
    return note


@memo.once
def cpu_mode() -> dict[str, Any] | None:
    """Rechnet ComfyUI ohne CUDA/ROCm? {"reason", "cards"} oder None. reason "amd_unsupported": alle eigenen Radeons
    (ohne eigene: alle) sind ohne ROCm unter Windows und es steckt keine NVIDIA im Rechner; "no_gpu_compute": das Setup
    fand keine Karte, auf der PyTorch rechnet, und richtete PyTorch fuer den Prozessor ein (DATA_DIR/gpu_mode.json);
    "no_cuda_rocm" (seit 0.5.35): eine Karte ohne CUDA und ROCm, etwa Intel Arc; "nvidia_unsupported" (seit 1.9.16): eine
    GeForce, die aelter ist als GTX 16 und RTX 20 (nvidia_unsupported); "rocm_optional" (seit 0.5.38): RX 5000 oder
    RX 6500/6400 mit eingerichtetem ROCm, das unter „Deine Hardware“ nicht gewaehlt ist (rocm_optional);
    "needs_setup" (seit 1.9.15): Im Rechner steckt eine andere Karte als bei der Einrichtung, PyTorch passt nicht zu ihr
    (card_change.py). Liegt die Vulkan-Engine schon da, rechnet sie bis zur Umstellung.

    Bilder und Videos (die GGUF-Modelle, SDXL, Wan 2.1 1.3B) rechnen dann ueber die Vulkan-Engine auf der Karte, wenn das
    Setup sie einrichten konnte (sdcpp.py), Ton und Stimme ueber audio.cpp, alles andere aus ComfyUI auf dem Prozessor."""
    mode: dict[str, Any] | None = None
    if remote.active():
        return None  # dort rechnet PyTorch auf einer NVIDIA-Karte (remote.probe verlangt sie)
    cards = list_gpus()
    saved = _gpu_mode_note()
    if cards and cards[0]["vendor"] == "intel":
        return {"reason": "no_cuda_rocm", "cards": [str(c["name"]) for c in cards]}
    if cards and all(nvidia_unsupported(c) for c in cards):
        return {"reason": "nvidia_unsupported", "cards": [str(c["name"]) for c in cards]}
    from . import card_change
    if card_change.pending():
        return {"reason": "needs_setup", "cards": [str(c["name"]) for c in cards]}
    if cards and all(c.get("vendor") == "amd" for c in cards):
        names = [str(c.get("name") or "") for c in cards]
        own = [n for n in names if _is_discrete(n)] or names
        if all(amd_unsupported(n) for n in own):
            mode = {"reason": "amd_unsupported", "cards": own}
        elif saved.get("mode") not in ("rocm_optional", "cpu") and all(amd_arch(n) in AMD_EXPERIMENTAL for n in own):
            # RX 5000, RX 6500/6400 ohne Urteil des Setups (abgebrochen, oder -Rocm 10.0 und die Pruefung scheiterte):
            # ROCm nie ungeprueft, eine RX 5700 XT stuerzte mit falschen Kerneln schon beim Fragen nach der Karte ab
            mode = {"reason": "no_gpu_compute", "cards": own}
    if mode is None:
        listed = [str(c) for c in saved.get("cards") or [c.get("name") for c in cards] if c]
        if saved.get("mode") == "rocm_optional" and vendor() == "amd":
            from . import engine
            return None if engine.rocm_chosen() else {"reason": "rocm_optional", "cards": listed}
        if saved.get("mode") != "cpu":
            return None
        mode = {"reason": str(saved.get("reason") or "no_gpu_compute"), "cards": listed}
    return mode


def vulkan_device() -> int | None:
    """Vulkan-Nummer der eigenen Karte, die das Setup gefunden hat (gpu_mode.json "vulkan": {"index"}, seit 0.5.35;
    0.5.34 schrieb nur true). Die Engines rechnen nur dort (GGML_VK_VISIBLE_DEVICES), auch wenn Vulkan zuerst die
    Prozessorgrafik meldet."""
    try:
        saved = json.loads((config.DATA_DIR / "gpu_mode.json").read_text(encoding="utf-8-sig"))
        index = saved.get("vulkan", {}).get("index")
        return int(index) if index is not None else None
    except (OSError, ValueError, AttributeError, TypeError):
        return None


def amd_arch(name: str) -> str | None:
    """gfx-Ziel einer Radeon nach ihrem Namen, etwa "gfx1201" fuer die RX 9070 XT; None = unbekannt."""
    import re
    for pattern, target in AMD_TARGETS:
        if re.search(pattern, name or "", re.IGNORECASE):
            return target
    return None


def rdna(arch: str | None) -> int | None:
    """RDNA-Generation eines gfx-Ziels: gfx12xx = 4, gfx11xx = 3, gfx103x = 2, gfx101x = 1."""
    if not arch:
        return None
    if arch.startswith("gfx12"):
        return 4
    if arch.startswith("gfx11"):
        return 3
    if arch.startswith("gfx103"):
        return 2
    if arch.startswith("gfx101"):
        return 1
    return None


def _windows_cards() -> list[dict[str, Any]]:
    """Karten ohne Antwort von nvidia-smi, aus den Treiberdaten der vorhandenen Geraete (display.py), je Rechner nur ein
    Hersteller: eigene Radeon mit ROCm, eigene Intel Arc, andere eigene Radeon, zuletzt die Radeon im Prozessor (eine APU
    allein, etwa Ryzen AI Max, bleibt). Eingebaute Intel-Grafik steht nie hier, auf ihr rechnet NVAI-open nicht. Eine
    aeltere GeForce (nvidia_unsupported) steht wie in _first_vendor hinter Radeon mit ROCm und Arc.

    Die eigene Karte geht vor, weil ein Ryzen 7000/9000 eine kleine Radeon mitbringt: ComfyUI soll nicht dort rechnen,
    und comfy-kitchen schaltet seine schnellen Kernel ab, sobald eine RDNA2-Karte sichtbar ist. Neben einer Arc hielt
    NVAI-open bis 1.9.14 diese Radeon fuer die Karte. Die Reihenfolge entspricht der, in der ROCm zaehlt, nur wenn keine
    anderen Grafikkarten dazwischenliegen."""
    found = [a for a in display.adapters() if a["usable"]]
    nvidia = [_card(i, a) for i, a in enumerate(a for a in found if a["vendor"] == "nvidia")]
    amd = [a for a in found if a["vendor"] == "amd"]
    own = [a for a in amd if _is_discrete(a["name"])]
    rocm = [a for a in own if not amd_unsupported(a["name"]) and amd_arch(a["name"]) not in AMD_EXPERIMENTAL]
    arc = [a for a in found if a["vendor"] == "intel" and is_arc(a["name"])]
    if nvidia and (not (rocm or arc) or not all(nvidia_unsupported(c) for c in nvidia)):
        # nvidia-smi antwortet gerade nicht (Zeitueberschreitung, Treiber frisch eingespielt), die Karte steckt aber:
        # nie auf die Radeon im Prozessor ausweichen
        return _cache if _cache and _cache[0].get("vendor") == "nvidia" else nvidia
    return [_card(i, a) for i, a in enumerate(own if rocm else arc or own or amd)]


def _card(index: int, a: dict[str, Any]) -> dict[str, Any]:
    """Kartenzeile aus den Treiberdaten (display.adapters) oder einem Testschalter."""
    total_mb, name = int(a.get("vram_total_mb") or 0), str(a.get("name") or "")
    amd = a["vendor"] == "amd"
    return {"index": index, "vendor": a["vendor"], "name": name or ("AMD Radeon" if amd else display.VENDOR_NAMES[a["vendor"]]),
            "vram_total_mb": total_mb, "vram_total_gb": round(total_mb / 1024, 1),
            "compute_cap": _cap_by_name(name) if a["vendor"] == "nvidia" else None,
            "driver": a.get("driver"), "arch": amd_arch(name) if amd else None}


def _cap_by_name(name: str) -> float | None:
    """CUDA compute capability nach dem Namen (NVIDIA_CAPS), wenn nvidia-smi sie nicht nennt; None = unbekannt."""
    return next((cap for pattern, cap in NVIDIA_CAPS if re.search(pattern, name or "", re.IGNORECASE)), None)


def is_arc(name: str) -> bool:
    """Eigene Intel-Arc-Karte (A310 bis B580, Pro A40 bis Pro B70, auch fuer Laptops)? Die Grafik in Core-Ultra-
    Prozessoren heisst ebenfalls Arc: „Arc(TM) Graphics“, „Arc(TM) 140V GPU“, „Arc(TM) B390 GPU“ (Panther Lake). Dieselbe
    Regel steht in packaging/windows/install-runtime.ps1."""
    import re
    return bool(re.search(r"\bArc\b.*\b[A-E]\d{2,3}M?\b", name or "", re.IGNORECASE)
                and not re.search(r"\bB3[79]0\b", name or "", re.IGNORECASE))


def is_integrated(name: str) -> bool:
    """Radeon im Prozessor: Ryzen 7000/9000 („AMD Radeon(TM) Graphics“), 610M bis 890M, 8040S bis 8060S, Vega 3 bis 11.
    _is_discrete kennt dagegen nur die Namen neuerer eigener Karten, nicht etwa Vega 64 oder R9 390."""
    import re
    return bool(re.search(r"Vega\s*(?:3|6|7|8|9|10|11)\b|\b[6-8]\d0M\b|\b80[4-6]0S\b|^AMD Radeon(?:\s*\(TM\))? Graphics$",
                          (name or "").strip(), re.IGNORECASE))


def _is_discrete(name: str) -> bool:
    import re
    return bool(re.search(r"\bRX\b|\bPRO\s*W|AI\s*PRO|R9700", name or "", re.IGNORECASE))


# HIP-Geräte, wie ROCm sie zählt (nicht unbedingt die Reihenfolge der Registry): einmal im ComfyUI-venv abgefragt
# und mit Treiber und torch-Fassung in DATA_DIR/hip_devices.json gemerkt.
HIP_PROBE = (
    "import json, torch\n"
    "out = {'torch': torch.__version__, 'hip': torch.version.hip, 'devices': []}\n"
    "if torch.version.hip and torch.cuda.is_available():\n"
    "    for i in range(torch.cuda.device_count()):\n"
    "        p = torch.cuda.get_device_properties(i)\n"
    "        out['devices'].append({'index': i, 'name': p.name, 'arch': p.gcnArchName.split(':')[0],\n"
    "                               'total_mb': p.total_memory // (1024 * 1024)})\n"
    "print(json.dumps(out))\n"
)
_hip_cache: dict[str, Any] | None = None


def hip_devices(python: str | None = None) -> dict[str, Any] | None:
    """{"torch", "hip", "devices": [{index, name, arch, total_mb}]} aus dem ComfyUI-venv, oder None (kein ROCm,
    kein venv, Abfrage fehlgeschlagen). Der Import von torch mit ROCm dauert einige Sekunden; das Ergebnis gilt,
    solange Treiber und Karten gleich bleiben."""
    global _hip_cache
    if vendor() != "amd" or simulated_card() or cpu_mode():
        # ohne nutzbare Karte ROCm gar nicht erst fragen (auf einer RX 5700 XT stuerzte schon die Abfrage ab)
        return None
    if _hip_cache is not None:
        return _hip_cache
    stamp = ";".join(f"{c['name']}|{c.get('driver')}" for c in list_gpus())
    path = config.DATA_DIR / "hip_devices.json"
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        if saved.get("stamp") == stamp and saved.get("devices"):
            _hip_cache = saved
            return saved
    except (OSError, ValueError):
        pass
    if python is None:
        from .comfy import comfy_python
        python = str(comfy_python())
    if not Path(python).exists():
        return None
    try:
        out = subprocess.run([python, "-c", HIP_PROBE], capture_output=True, text=True, errors="replace", timeout=120,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        result = json.loads(out.strip().splitlines()[-1])
    except (subprocess.SubprocessError, OSError, ValueError, IndexError):
        return None
    result["stamp"] = stamp
    try:
        path.write_text(json.dumps(result, indent=1), encoding="utf-8")
    except OSError:
        pass
    _hip_cache = result
    return result


def hip_main_device() -> int | None:
    """Die HIP-Nummer der Karte mit dem meisten Speicher (die eigene Radeon vor der integrierten), oder None."""
    info = hip_devices()
    devices = (info or {}).get("devices") or []
    if not devices:
        return None
    return max(devices, key=lambda d: d.get("total_mb") or 0)["index"]


def list_gpus(force: bool = False) -> list[dict[str, Any]]:
    """Alle nutzbaren Karten eines Herstellers. NVIDIA hat Vorrang: steckt eine NVIDIA-Karte ab GTX 16 im
    Rechner, rechnet NVAI-open mit CUDA, und eine zusaetzliche Radeon (etwa die integrierte
    Grafik) spielt keine Rolle. Danach Radeon und Intel Arc (_windows_cards, _first_vendor). Seit 1.9.15 geht die
    eigene Wahl vor (chosen_vendor), solange eine Karte dieses Herstellers im Rechner steckt. Seit 1.12.0: Rechnet eine
    Remote-GPU, ist es deren Karte (remote.here() fragt nach diesem PC)."""
    global _cache, _cached_at, _choices
    if (far := remote.card()) is not None:
        return [far]
    if not force and _cache is not None and time.time() - _cached_at < _TTL:
        return _cache
    if force:
        _choices = (0.0, [])
    want = chosen_vendor()
    if simulated_card() or (want and want != "nvidia"):
        every = choices()
        cards = [c for c in every if c["vendor"] == want] or (_first_vendor(every) if simulated_card() else
                                                              _nvidia() or _windows_cards())
    else:
        cards = _nvidia() or _windows_cards()
        if not want and cards and all(nvidia_unsupported(c) for c in cards) and sys.platform == "win32":
            cards = _first_vendor(choices()) or cards  # neben einer GTX 1080 rechnet eine Arc oder RX 7900 schneller
    sim = _simulated()
    if sim and cards:
        # Testschalter: die erste Karte mehrfach melden, damit sich die Mehrkarten-Pfade
        # (Zuordnung, zweites ComfyUI, Anzeige) mit einer Karte pruefen lassen.
        cards = [{**cards[0], "index": i, "name": f"{cards[0]['name']} (sim {i})"} for i in range(sim)]
    _cache, _cached_at = cards, time.time()
    return cards


def choices() -> list[dict[str, Any]]:
    """Alle eigenen Karten im Rechner, auch von verschiedenen Herstellern, fuer „Auf welcher Karte rechnen?“ (seit 1.9.15;
    Nutzer 22.12.2026: „bei multi gpu soll ich auch auswählen können auf welchem“). index zaehlt je Hersteller wie in
    list_gpus. Die Grafik im Prozessor fehlt, auf ihr rechnet NVAI-open nur, wenn es nichts anderes gibt; ebenso eine
    aeltere GeForce neben einer mit CUDA (das Setup richtet NVIDIA-Karten nur gemeinsam ein)."""
    global _choices
    if _choices[0] and time.time() - _choices[0] < _TTL:
        return _choices[1]
    if simulated_card():
        every = _simulated_cards()
        cards = [c for c in every if not (c["vendor"] == "amd" and is_integrated(c["name"]))] or every
    elif sys.platform != "win32":
        cards = _nvidia()
    else:
        found = [a for a in display.adapters() if a["usable"]]
        by = {v: [a for a in found if a["vendor"] == v] for v in ("nvidia", "amd", "intel")}
        cards = _nvidia() or [_card(i, a) for i, a in enumerate(by["nvidia"])]
        own = [a for a in by["amd"] if _is_discrete(a["name"])] or by["amd"]
        cards = cards + [_card(i, a) for i, a in enumerate(own) if not is_integrated(a["name"])]
        cards = cards + [_card(i, a) for i, a in enumerate(a for a in by["intel"] if is_arc(a["name"]))]
    if any(c["vendor"] == "nvidia" and not nvidia_unsupported(c) for c in cards):
        cards = [c for c in cards if not nvidia_unsupported(c)]
    _choices = (time.time(), cards)
    return cards


def chosen_vendor() -> str | None:
    """Eigene Wahl bei Karten mehrerer Hersteller (gpus.json "vendor", seit 1.9.15); None = die Reihenfolge oben. Das
    Setup-Skript liest sie ebenfalls, sonst richtete ein Update den Rechner wieder fuer die andere Karte ein."""
    v = _stored().get("vendor")
    return v if v in display.VENDOR_NAMES else None


def _first_vendor(cards: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Welcher Hersteller ohne eigene Wahl rechnet: NVIDIA mit CUDA, Radeon mit ROCm, Intel Arc, aeltere GeForce, andere
    Radeon (die letzten drei ueber Vulkan). Fuer nachgestellte Karten und eine aeltere GeForce neben anderen."""
    mine = {v: [c for c in cards if c["vendor"] == v] for v in ("nvidia", "amd", "intel")}
    cuda = any(not nvidia_unsupported(c) for c in mine["nvidia"])
    rocm = any(not amd_unsupported(c["name"]) and c["arch"] not in AMD_EXPERIMENTAL for c in mine["amd"])
    order = (("nvidia",) if cuda else ()) + (("amd",) if rocm else ()) + ("intel", "nvidia", "amd")
    return next((mine[v] for v in order if mine[v]), [])


def simulated_card() -> str:
    """Testschalter NVAI_SIMULATE_GPU="Intel(R) Arc(TM) Pro B70 Graphics:32" (seit 1.9.15, jeder Hersteller, mehrere Karten
    durch Strichpunkt getrennt; bis dahin NVAI_SIMULATE_AMD, gilt weiter): meldet statt der echten Karte eine mit diesem
    Namen und Speicher in GB. Nur fuer Empfehlungen, Hinweise und Anzeige; ComfyUI rechnet weiter auf der echten Karte."""
    return (os.getenv("NVAI_SIMULATE_GPU") or os.getenv("NVAI_SIMULATE_AMD") or "").strip()


def _simulated_cards() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for spec in filter(None, (x.strip() for x in simulated_card().split(";"))):
        name, _, gb = spec.rpartition(":")
        try:
            total_mb = int(float(gb) * 1024)
        except ValueError:
            name, total_mb = spec, 16 * 1024
        vendor_id = ("intel" if "Intel" in name or "Arc" in name else
                     "nvidia" if re.search(r"NVIDIA|GeForce|Quadro|Tesla|TITAN|NVS", name) else "amd")
        out.append(_card(sum(c["vendor"] == vendor_id for c in out),
                         {"vendor": vendor_id, "name": name, "vram_total_mb": total_mb, "driver": "simulated"}))
    return out


def _simulated() -> int:
    try:
        n = int(os.getenv("NVAI_SIMULATE_GPUS", "0"))
    except ValueError:
        return 0
    return n if n > 1 else 0


def index_for(role: str) -> int:
    """Auf welcher Karte eine Aufgabe rechnet; in der zweiten Spur (lanes.py) immer auf der zweiten."""
    if lanes.second.get() and (card := second_card()) is not None:
        return card["index"]
    return assignment()[role]


def device_for(role: str) -> int:
    """Die echte Karte fuer eine Aufgabe -- mit NVAI_SIMULATE_GPUS immer Karte 0."""
    return 0 if _simulated() else index_for(role)


SECOND_MIN_GB = 7.5  # eine Karte mit 8 GB meldet 8188 MB


# Was die zweite Karte übernimmt, einzeln wählbar (Nutzer 31.12.2026: „sinnvolle auswahl … wie clips parallel rechen, modelle aufteilen
# (sprach model in die kleine GPU) und weiteres“): clips = fertige LTX-Clips dekodieren und MiniMax-Clips rechnen, jobs = Bilder, Töne und
# Prompts neben einem langen Auftrag, text = das Sprachmodell liest dort, während das Bild- oder Videomodell auf der Hauptkarte bleibt;
# seit 1.17.0 voice = Sprecherstimmen (immer dort, sobald sie Zeit hat) und split = MOSS-Image auf beiden Karten zugleich
SECOND_USES = ("clips", "jobs", "text", "voice", "split")


def second_uses() -> dict[str, bool]:
    """Eigene Wahl aus gpus.json: "second": "off" schaltet alles ab, {"text": false} nur das Genannte."""
    own = _stored().get("second")
    if own == "off":
        return dict.fromkeys(SECOND_USES, False)
    own = own if isinstance(own, dict) else {}
    return {use: own.get(use) is not False for use in SECOND_USES}


def second_card(use: str | None = None) -> dict[str, Any] | None:
    """Karte der zweiten Spur (seit 1.16.0), None ohne sie oder abgeschaltet; mit `use` nur, wenn sie genau das übernimmt."""
    uses = second_uses()
    return second_candidate() if (uses.get(use, False) if use else any(uses.values())) else None


def second_candidate() -> dict[str, Any] | None:
    """Die staerkste NVIDIA-Karte neben der, die Bilder und Videos rechnet, ab 8 GB und mit Matrix-Einheiten. None mit einer
    Remote-GPU oder wenn die eigene Verteilung ihr schon eine Aufgabe gibt (dann gilt die Wahl des Nutzers)."""
    if remote.active():
        return None
    cards = list_gpus()
    if len(cards) < 2:
        return None
    roles = assignment()
    if len(set(roles.values())) > 1:
        return None
    rest = [c for c in cards if c["index"] != roles["image"] and c["vendor"] == "nvidia" and not nvidia_unsupported(c)
            and not no_tensor_cores(c) and (c.get("vram_total_gb") or 0) >= SECOND_MIN_GB]
    return max(rest, key=strength) if rest else None


def second_state() -> dict[str, Any]:
    """Für die Oberfläche: Gibt es eine Karte, die mitrechnen kann, ist sie an, welche ist es und was übernimmt sie?"""
    card = second_candidate()
    return {"available": card is not None, "on": second_card() is not None, "card": card["index"] if card else None,
            "name": card["name"] if card else None, "vram_gb": card.get("vram_total_gb") if card else None, "uses": second_uses()}


def set_second(on: bool | dict[str, bool]) -> None:
    """Zweite Karte ein- oder ausschalten (True, False) oder einzeln wählen, was sie übernimmt ({"text": false}, Teilangaben genügen);
    die Verteilung der Aufgaben bleibt, wie sie ist."""
    if isinstance(on, dict):
        if unknown := [k for k in on if k not in SECOND_USES]:
            raise ValueError(t(f"Unbekannte Wahl für die zweite Karte: {unknown[0]} (erlaubt: {', '.join(SECOND_USES)})",
                               f"Unknown choice for the second card: {unknown[0]} (allowed: {', '.join(SECOND_USES)})"))
        uses = {**second_uses(), **{k: bool(v) for k, v in on.items()}}
    else:
        uses = dict.fromkeys(SECOND_USES, bool(on))
    data = {k: v for k, v in _stored().items() if k != "second"} or {"auto": True}
    off = {k: False for k, v in uses.items() if not v}
    _store_assignment({**data, "second": "off"} if len(off) == len(SECOND_USES) else {**data, "second": off} if off else data)


def both_cards() -> list[int]:
    """Die Nummern der Hauptkarte und der zweiten; nur die Hauptkarte, wenn keine zweite mitrechnen kann."""
    other = second_candidate()
    return [assignment()["image"], *([other["index"]] if other else [])]


def usage() -> dict[int, int]:
    """Belegter Videospeicher je Karte in MB. Ohne Zwischenspeicher -- das aendert sich staendig. NVIDIA ueber
    nvidia-smi, Radeon und Intel Arc seit 1.9.15 ueber Windows (display.memory_used_mb, der Wert im Task-Manager); bis
    dahin blieb die Speicher-Anzeige auf ihnen leer."""
    if remote.active():
        return {0: used} if (used := remote.used_mb()) is not None else {}
    if simulated_card() or vendor() != "nvidia":
        return {c["index"]: used for c in list_gpus() if (used := _windows_used_mb(c)) is not None}
    exe = shutil.which("nvidia-smi")
    if not exe:
        return {}
    try:
        out = subprocess.run(
            [exe, "--query-gpu=index,memory.used", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, errors="replace", timeout=5, check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
    except (subprocess.SubprocessError, OSError):
        return {}
    used = {}
    for line in out.splitlines():
        parts = [p.strip() for p in line.split(",")]
        with contextlib.suppress(ValueError, IndexError):  # neuere Treiber schreiben manche Werte mit Nachkommastellen
            used[int(parts[0])] = round(float(parts[1]))
    return used


def _windows_used_mb(card: dict[str, Any], without: int | None = None) -> int | None:
    if sys.platform != "win32":
        return None
    name = str(card.get("name") or "")
    if simulated_card():  # Testschalter: belegt ist, was die echte Karte hält
        name = next((a["name"] for a in display.adapters() if a["usable"]), "")
    return display.memory_used_mb(name=name, without=without)


def used_by_others_gb(card: dict[str, Any] | None = None) -> float | None:
    """Was andere Programme auf der Karte belegen (Desktop, Browser, Spiele), in GB: ohne den Server und alles, was er
    gestartet hat (ComfyUI, sd.cpp, Worker). None, wenn Windows es nicht nennt (zwei gleiche Karten, anderes System)."""
    card = card or detect()
    if card and card.get("remote"):
        return None
    used = _windows_used_mb(card, without=os.getpid()) if card else None
    return None if used is None else round(used / 1024, 1)


def vendor() -> str | None:
    """"nvidia", "amd", "intel" (eigene Arc, seit 1.9.15) oder None (keine Karte erkannt)."""
    cards = list_gpus()
    return cards[0]["vendor"] if cards else None


# ----------------------------------------------------------- Zuordnung

def strength(card: dict[str, Any]) -> tuple[bool, float, float]:
    """Womit eine Karte rechnet: Karten, auf denen PyTorch rechnet, vor aelteren GeForce (seit 1.9.16; eine GTX 1080 Ti mit
    11 GB schlug bis dahin eine RTX 4060 mit 8 GB), dann der Grafikspeicher (er entscheidet, ob ein Modell ohne
    Nachladen passt), bei Gleichstand die Architektur (12.0 = RTX 50 mit FP4-Einheiten fuer
    NVFP4-Modelle, 8.9 = RTX 40)."""
    return (not nvidia_unsupported(card), float(card.get("vram_total_mb") or 0), float(card.get("compute_cap") or 0))


@memo.once
def compute_cap(role: str = "image") -> float | None:
    """CUDA compute capability der Karte fuer eine Aufgabe (8.9 = RTX 40, 12.0 = RTX 50); None bei AMD oder ohne Karte."""
    index = 0 if _simulated() else index_for(role)
    card = next((c for c in list_gpus() if c["index"] == index), None)
    cap = card.get("compute_cap") if card else None
    return float(cap) if cap else None


def card_vram_gb(index: int) -> float | None:
    """Grafikspeicher einer Karte in GB, None wenn sie unbekannt ist."""
    card = next((c for c in list_gpus() if c["index"] == index), None)
    return card["vram_total_gb"] if card and card.get("vram_total_gb") else None


def strongest() -> int:
    """Index der staerksten Karte, 0 ohne erkannte Karte."""
    cards = list_gpus()
    return max(cards, key=strength)["index"] if cards else 0


def recommended() -> dict[str, int]:
    """Automatische Verteilung: alles auf die staerkste Karte (meister Grafikspeicher, dann
    neueste Architektur).

    Gemessen mit RTX 5060 Ti 16 GB und RTX 4060 8 GB am Riser-Kabel (PCIe 3.0 x4), 23.10.2026:
    FLUX 3 auf der 4060 29 statt 9 s, Qwen-Image-2512 1095 statt 97 s. Text-Encoder auf die 4060:
    kein Gewinn, ComfyUI laedt Gewichte ohnehin dynamisch nach. Upsampler auf der 4060: int8 passt
    nicht (134-203 s je Prompt), w4a8 allein 7,5-8,6 s, FLUX 3 mit neuem Prompt dann aber 35-41
    statt 31-34 s. Volllast auf beiden Karten zugleich liess die 4060 einmal vom Bus fallen
    (nvlddmkm 153 "BusReset TDR"; Ollama lief dort mit beiden Karten unter Volllast stabil).
    Eine zweite Karte bleibt deshalb eine bewusste Wahl, Messwerte in Issue #1 auf GitHub.
    """
    best = strongest()
    return {role: best for role in ROLES}


@memo.once
def _stored() -> dict[str, Any]:
    if remote.active():
        return {}  # die Aufteilung gilt für die Karten in diesem PC
    try:
        data = json.loads(ASSIGNMENT_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def is_auto() -> bool:
    """Automatik an: keine eigene Einstellung gespeichert oder ausdruecklich zurueckgesetzt.
    Eine Datei ohne "auto" stammt von 0.5.0 bis 0.5.5 und ist eine eigene Wahl."""
    data = _stored()
    return not data or bool(data.get("auto"))


def assignment() -> dict[str, int]:
    """Welche Karte welche Arbeit macht: image (Bild-, Video- und Audiomodelle), text
    (Prompt-Upsampler, "Prompt ausbauen"), mesh (3D-Worker). Ohne eigene Einstellung die
    staerkste Karte fuer alles (bis 0.5.5: Karte 0, auch wenn das die schwaechere war)."""
    if is_auto():
        return recommended()
    data = _stored()
    cards = list_gpus()
    best = strongest()
    if any(not nvidia_unsupported(c) for c in cards):
        cards = [c for c in cards if not nvidia_unsupported(c)]  # mit CUDA eingerichtet: die aeltere GeForce rechnet nicht
    here = {c["index"] for c in cards} or {0}
    return {role: v if isinstance(v := data.get(role, best), int) and v in here else best for role in ROLES}


def set_assignment(values: dict[str, Any]) -> dict[str, int]:
    """Eigene Verteilung speichern; {"auto": true} schaltet zur Automatik zurueck. {"vendor": "intel", "index": 0} (seit
    1.9.15) laesst alles auf dieser Karte rechnen, auch neben einer GeForce; {"vendor": "auto"} nimmt das zurueck."""
    old = _stored()
    keep = {k: old[k] for k in ("vendor", "second") if old.get(k)}
    if "vendor" in values:
        want, index = values["vendor"], values.get("index")
        mine = [c for c in choices() if c["vendor"] == want]
        if want in (None, "", "auto"):
            _store_assignment({"auto": True, **{k: v for k, v in keep.items() if k != "vendor"}})
        elif not mine or (index is not None and index not in [c["index"] for c in mine]):
            raise ValueError(t(f"Diese Grafikkarte steckt nicht im Rechner: {want} {index if index is not None else ''}",
                               f"This graphics card is not in the computer: {want} {index if index is not None else ''}"))
        elif index is None or len(mine) == 1:
            _store_assignment({**keep, "auto": True, "vendor": want})
        else:
            _store_assignment({**keep, **{role: index for role in ROLES}, "auto": False, "vendor": want})
        return assignment()
    if values.get("auto") is True:
        _store_assignment({"auto": True, **keep})
        return assignment()
    count = len(list_gpus(force=True))
    for role, v in values.items():
        if role == "auto":
            continue
        if role not in ROLES:
            raise ValueError(t(f"Unbekannte Aufgabe: {role} (erlaubt: image, text, mesh)",
                               f"Unknown task: {role} (allowed: image, text, mesh)"))
        if not isinstance(v, int) or not 0 <= v < max(count, 1):
            raise ValueError(t(f"Keine Grafikkarte {v} (gefunden: {count})",
                               f"No graphics card {v} (found: {count})"))
        card = next((c for c in list_gpus() if c["index"] == v), None)
        if card and nvidia_unsupported(card) and has_cuda():
            raise ValueError(t(f"Auf {card['name']} rechnet PyTorch nicht, nötig ist GTX 16, RTX 20 oder neuer.",
                               f"PyTorch does not compute on {card['name']}; it needs GTX 16, RTX 20 or newer."))
    current = assignment()
    current.update({k: v for k, v in values.items() if k != "auto"})
    _store_assignment({**current, "auto": False, **keep})
    return current


def _store_assignment(data: dict[str, Any]) -> None:
    """gpus.json schreiben und die Kartenliste neu lesen (eine andere Herstellerwahl aendert sie)."""
    config.ensure_dirs()
    ASSIGNMENT_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    list_gpus(force=True)


def multi_gpu() -> bool:
    """Mehr als eine Karte im Einsatz -- erst dann bekommen ComfyUI und die Worker
    eine feste Karte, sonst bleibt alles wie in 0.4."""
    return len(list_gpus()) > 1


def separate_text_backend() -> bool:
    """Eigenes ComfyUI fuer die Sprachmodelle? Ja, wenn sie auf einer anderen Karte
    liegen als die Bildmodelle. NVAI_TEXT_BACKEND=separate erzwingt es auch mit einer
    Karte -- nur zum Testen der Aufteilung."""
    if os.getenv("NVAI_TEXT_BACKEND", "").lower() == "separate":
        return True
    a = assignment()
    return multi_gpu() and a["text"] != a["image"]


# ----------------------------------------------------- bisherige Schnittstelle

def detect(force: bool = False) -> dict[str, Any] | None:
    """Die Karte fuer die Bildmodelle (Name, Gesamtspeicher), oder None.

    None heisst: keine GPU gefunden. Das ist kein Fehler -- der Server laeuft dann
    trotzdem, kann aber keine Empfehlung zur Modellgroesse geben.
    """
    cards = list_gpus(force)
    if not cards:
        return None
    idx = index_for("image") if len(cards) > 1 else 0
    return next((c for c in cards if c["index"] == idx), cards[0])


def _memory_status() -> Any:
    """Windows: GlobalMemoryStatusEx (Arbeitsspeicher und zugesagter Speicher), None wenn es nicht antwortet."""
    try:
        import ctypes

        class _MemStatus(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        m = _MemStatus()
        m.dwLength = ctypes.sizeof(_MemStatus)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            return None
        return m
    except (OSError, AttributeError):
        return None


def commit_free_gb() -> float | None:
    """Speicher, den Windows noch zusagen kann (RAM plus Auslagerungsdatei, minus alles, was laufende Programme
    reserviert haben), in GiB; None auf anderen Systemen. Er geht oft aus, während noch viel RAM frei ist. Testschalter
    NVAI_SIMULATE_COMMIT_GB."""
    sim = os.getenv("NVAI_SIMULATE_COMMIT_GB")
    if sim:
        try:
            return float(sim)
        except ValueError:
            pass
    if sys.platform != "win32":
        return None
    status = _memory_status()
    return round(status.ullAvailPageFile / 1024 ** 3, 1) if status else None


def _page_file_limit(lines: list[str], ram: int, disk: Callable[[str], tuple[int, int]]) -> tuple[int, int]:
    """Höchstgröße aller Auslagerungsdateien und freier Platz auf ihren Laufwerken, in Byte. lines wie in der Registry:
    „?:\\pagefile.sys“ und „c:\\pagefile.sys 0 0“ verwaltet Windows selbst (bis zum Dreifachen des Arbeitsspeichers, höchstens ein
    Achtel des Laufwerks), sonst stehen Anfangs- und Höchstgröße in MB dahinter. disk(laufwerk) -> (groß, frei)."""
    limit = room = 0
    for line in lines:
        path, *sizes = line.split()
        drive = os.environ.get("SystemDrive", "C:") if path.startswith("?") else path[:2]
        total, free = disk(drive + "\\")
        top = int(sizes[1]) * 1024 ** 2 if len(sizes) > 1 else 0
        limit += top or min(max(3 * ram, 4 * 1024 ** 3), total // 8)
        room += max(0, free - PAGE_FILE_DISK_RESERVE)
    return limit, room


PAGE_FILE_DISK_RESERVE = 10 * 1024 ** 3


def commit_room_gb() -> float | None:
    """Wie commit_free_gb, dazu, was Windows die Auslagerungsdatei noch vergrößern darf (seit 1.16.0): Fordert ein Programm mehr an, als gerade
    frei ist, wächst sie von selbst (gemessen am 31.12.2026: 67 GB angefordert, 8 mehr als frei, nach 0,1 s bekommen). Nicht für tela:
    Es prüft vorher selbst, was in diesem Moment frei ist."""
    free = commit_free_gb()
    if free is None or os.getenv("NVAI_SIMULATE_COMMIT_GB") or (status := _memory_status()) is None:
        return free
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management") as key:
            lines = [s for s in winreg.QueryValueEx(key, "PagingFiles")[0] if s.strip()]
        limit, room = _page_file_limit(lines, status.ullTotalPhys, lambda d: shutil.disk_usage(d)[::2])
    except (OSError, ValueError, IndexError):
        return free
    now = max(0, status.ullTotalPageFile - status.ullTotalPhys)
    return round(free + max(0, min(limit - now, room)) / 1024 ** 3, 1)


def ram_free_gb() -> float | None:
    """Arbeitsspeicher, den Windows gerade hergeben kann (samt Dateicache), in GiB; None auf anderen Systemen."""
    status = _memory_status() if sys.platform == "win32" and not os.getenv("NVAI_SIMULATE_COMMIT_GB") else None
    return round(status.ullAvailPhys / 1024 ** 3, 1) if status else None


def ram_gb() -> float | None:
    """Arbeitsspeicher des Rechners in GB (Windows: GlobalMemoryStatusEx), None wenn unbekannt. Testschalter
    NVAI_SIMULATE_RAM_GB (seit 1.5.0: LTX-2.5 über Vulkan braucht rund 26 GB)."""
    if (far := remote.active()) is not None:
        return float(far["ram_gb"]) if far.get("ram_gb") else None
    sim = os.getenv("NVAI_SIMULATE_RAM_GB")
    if sim:
        try:
            return float(sim)
        except ValueError:
            pass
    if sys.platform != "win32":
        try:
            return round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024 ** 3, 1)
        except (AttributeError, ValueError, OSError):
            return None
    status = _memory_status()
    return round(status.ullTotalPhys / 1024 ** 3, 1) if status else None


# Intels Vulkan-Treiber unter Windows: Bis 32.0.101.8864 darf ein einzelner Baustein (Tensor) höchstens 1 GiB groß sein,
# ab 32.0.101.8974 (September 2026) 4 GiB, wie bei NVIDIA und AMD (maxStorageBufferRange, Arc B580 unter Windows 11:
# vulkan.gpuinfo.org, Berichte 50933 und 51647). Was größer ist, rechnet ggml ohne Meldung auf dem Prozessor.
INTEL_BIG_TENSOR_DRIVER = 8974


def intel_driver_build(card: dict[str, Any] | None = None) -> int | None:
    """Letzte Zahl des Intel-Treibers (32.0.101.8974 -> 8974) oder None (andere Karte, unbekannt)."""
    card = card if card is not None else detect()
    if not card or card.get("vendor") != "intel":
        return None
    m = re.search(r"\.(\d+)$", str(card.get("driver") or ""))
    return int(m.group(1)) if m else None


def vulkan_tensor_limit() -> int:
    """Größter einzelner Baustein in Byte, den die Karte über Vulkan rechnet; Intel ohne bekannten Treiber: vorsichtig."""
    card = detect()
    if card and card.get("vendor") == "intel" and (intel_driver_build(card) or 0) < INTEL_BIG_TENSOR_DRIVER:
        return 1 << 30
    return 4 << 30


def vram_gb() -> float | None:
    """Nutzbarer Videospeicher in GB, oder None wenn keine Karte erkannt wurde."""
    info = detect()
    return info["vram_total_gb"] if info and info["vram_total_gb"] else None


def budget_gb() -> float | None:
    """Wieviel VRAM einem Modell realistisch zur Verfuegung steht.

    Windows haelt sich selbst einen Teil des Speichers frei (Desktop, Browser),
    und ComfyUI braucht Luft fuer Aktivierungen. Aus Messungen auf der 16-GB-Karte:
    rund 1,5 GB gehen ab, bevor ein Modell ueberhaupt geladen wird.
    """
    total = vram_gb()
    return None if total is None else round(total - 1.5, 1)


def fits(need_gb: float) -> str:
    """Passt ein Modell mit diesem VRAM-Bedarf auf die erkannte Karte?

    "ja"       laeuft mit Reserve
    "knapp"    laeuft, aber ohne Puffer -- vorher VRAM leeren
    "nein"     Modell wird bei jedem Schritt nachgeladen; gemessen 25.10. an PCIe 4.0 x8 kaum langsamer
               (Krea 2 INT8 mit 8 GB 13,0 statt 12,2 s mit 16 GB), am langsamen Anschluss deutlich
    "unklar"   keine GPU erkannt
    """
    budget = budget_gb()
    if budget is None:
        return "unklar"
    if need_gb <= budget - 2:
        return "ja"
    if need_gb <= budget:
        return "knapp"
    return "nein"
