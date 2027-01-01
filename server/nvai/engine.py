"""Rechenweg fuer Bilder und Videos (seit 0.5.35): ComfyUI oder stable-diffusion.cpp, und sd.cpp ueber CUDA oder Vulkan.

Nutzer 22.11.2026: „ich soll unter Models Your hardware zwischen cuda und vulkan mit stabledifusion.cpp umstellen
koennen, dann von der stable difusion unterschiedliche modi auswaehlen koennen, aktuell cuda und vulkan. mit dem tip
welches ist am besten fuer welches und auto als auswahl in dropdown“, „genau so beim anklicken auf die ram anzeige (wie
beim multigpu)“, „bei nicht kompaktiblen gpus gibt es dann nur kompaktible optionen zur auswahl“.

Zwei Wahlen in <Daten>/engine.json:
- engine "auto" | "comfyui" | "sdcpp": Auto rechnet mit ComfyUI, wo PyTorch auf der Karte laeuft (NVIDIA, Radeon mit
  ROCm), sonst mit stable-diffusion.cpp ueber Vulkan (gpu.cpu_mode). "sdcpp" rechnet, was die Engine kann (sdcpp.WORKFLOWS:
  SDXL-Bilder, Wan 2.1 T2V 1.3B), mit sd.cpp; alles andere, und Auftraege mit Funktionen, die sd.cpp fehlen, bleiben bei
  ComfyUI.
- sdcpp_backend "auto" | "cuda" | "vulkan": Auto nimmt CUDA auf NVIDIA, sonst Vulkan.
Angeboten wird nur, was auf der Karte laeuft (compatible): CUDA nur mit NVIDIA, ComfyUI nur mit CUDA oder ROCm.

Die Programme kommen aus dem festen Release von stable-diffusion.cpp (MIT) mit den SHA-256 von GitHub: Vulkan (30 MB)
nach external/sdcpp wie im Setup, CUDA 12 (412 MB plus CUDA-Laufzeit 563 MB) nach external/sdcpp-cuda; geladen beim
ersten Wechsel. Ein Setup-Update laesst external/ stehen (nur die Deinstallation loescht es).

Reparatur (seit 0.5.37, GitHub-Issue #3): Konnte das Setup auf einer Karte ohne CUDA/ROCm die Vulkan-Engine nicht
pruefen (Download, Pruefsumme, in 0.5.34 und 0.5.35 der Abbruch beim Lesen der Geraeteliste), laedt der Server beim Start
sd.cpp und audio.cpp selbst und prueft die Karte wie das Setup (start_repair). Steht fest, dass keine eigene Karte da
ist, laedt er nichts.

ROCm als Wahl (seit 0.5.38, Nutzer 24.11.2026: „bau ROCm für RX 5000 und 6000 so ein. keine zluda.“): Auf RX 5000 und
RX 6500/6400 (gpu.AMD_EXPERIMENTAL) richtet das Setup ROCm ein und prueft es; lief die Pruefrechnung, steht
"rocm_optional" in gpu_mode.json. Auto bleibt dort Vulkan wie auf Karten ohne ROCm (ComfyUI auf dem Prozessor, Ton und
Stimme ueber audio.cpp), "comfyui" rechnet alles mit ROCm auf der Karte (rocm_chosen; gpu.cpu_mode ist dann None). Sieht
Vulkan keine eigene Karte, rechnet auch Auto mit ROCm. Ein Wechsel zwischen beiden startet ComfyUI und die Worker neu
(main.put_engine).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from typing import Any, Callable

import httpx

from . import config, gpu, memo, remote
from .i18n import t

FILE = config.DATA_DIR / "engine.json"
ENGINES = ("auto", "comfyui", "sdcpp")
BACKENDS = ("auto", "cuda", "vulkan")
RELEASE = "https://github.com/leejet/stable-diffusion.cpp/releases/download/master-1247-bb5af6a/"
# Je Modus: Ordner unter external/ und die Dateien des Releases (Name, SHA-256, Bytes)
PACKAGES: dict[str, dict[str, Any]] = {
    "vulkan": {"dir": "sdcpp", "exe_size": 1984000, "files": [
        ("sd-master-bb5af6a-bin-win-vulkan-x64.zip",
         "e7eb629d08ba95cb8352e4262e6c11f9151db61631c83619287dc916ca7cb59e", 32690540)]},
    "cuda": {"dir": "sdcpp-cuda", "exe_size": 1984000, "files": [
        ("sd-master-bb5af6a-bin-win-cuda12-x64.zip",
         "e230487167ff7accbfdbe93dd905f5ffe2dda1b5d20151802b16c18d75fd8a32", 443914093),
        ("cudart-sd-bin-win-cu12-x64.zip",
         "fe20366827d357c00797eebb58244dddab7fd9a348d70090c3871004c320f38d", 563452046)]},
    # audio.cpp (Apache-2.0) fuer Ton und Stimme ohne CUDA/ROCm, dieselbe Datei wie im Setup; Reparatur und, seit
    # 1.8.0, das sprechende Foto auf jeder Karte (TalkingHead gibt es ab 0.9.7, audiocpp.ensure_spec)
    # Seit 1.9.9 die portable Fassung: das normale Vulkan-Paket von 0.9.8-mr3 enthält AVX-512 und brach auf einem
    # Ryzen 7 5700X (Zen 3) mit 0xC000001D ab (wie audio.cpp #908); portable wählt die CPU-Befehle zur Laufzeit
    "audio": {"dir": "audiocpp", "exe": "audiocpp_cli.exe", "exe_size": 36844032,
              "url": "https://github.com/0xShug0/audio.cpp/releases/download/v0.9.8-mr3-acemusic/", "files": [
        ("audio-v0.9.8-mr3-acemusic-bin-windows-x64-vulkan-portable.zip",
         "654ca7de4f4b1ba484f3ec2a097971f419c1174ae7cbe361c56f0dc9b3b4d17f", 58397746)]},
    # tela (seit 1.9.11, tela.py): MiniMax H3 ohne ComfyUI auf NVIDIA RTX 30/40/50, BUSL-1.1, das feste Release mit der
    # SHA-256 von GitHub; dazu ffmpeg und ffprobe (Gyan 9.1, GPL), die tela für MP4 und Referenzvideos aufruft. Der
    # Paketaufbau bleibt (bin/, assets/, presets/): tela sucht seine Vorgaben neben bin/.
    # stamp: Fassung, wenn der Paketname in jedem Release gleich heißt (seit 1.9.15, sonst bliebe 0.5.25 liegen)
    "tela": {"dir": "tela", "exe": "bin/tela.exe", "keep_layout": True, "exe_size": 0, "stamp": "tela-0.6.3",
             "url": "https://github.com/sfumato-ai/tela/releases/download/v0.6.3/", "files": [
        ("tela-windows-x86_64-cu134.zip",
         "c66bb825d6725f7fbb15f4c2f16b22d0a1adbc18f2d5c96681eafb74e1dc0f89", 486208847),
        ("ffmpeg-9.1-essentials_build.zip",
         "b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd", 119467219,
         "https://github.com/GyanD/codexffmpeg/releases/download/9.1/")]},
}
# Fassung einer Engine (seit 1.8.1, current): engine.install und das Setup schreiben den Namen des ersten Pakets (bei
# tela „stamp“) hierher; ohne die Datei (Installationen bis 1.8.0) zählt die Größe des Programms (exe_size: sd-cli master-1247,
# audio.cpp 0.9.8-mr3, seit 1.9.9). Vorher reichte die Datei, und selbst geladene Engines blieben für immer auf
# ihrem Stand. Ein neuer Paketname hier erneuert die Engine bestehender Installationen beim nächsten Start.
STAMP = "nvai_package.txt"
# Tests: Programme ausserhalb der Installation
OVERRIDES = {"vulkan": "NVAI_SDCPP", "cuda": "NVAI_SDCPP_CUDA", "audio": "NVAI_AUDIOCPP", "tela": "NVAI_TELA"}
# Was das Setup sicher weiss: keine eigene Karte (install-runtime.ps1, Install-VulkanEngine). Jeder andere Fehler dort
# heisst nur „nicht geprueft“.
SETUP_NO_CARD = ("only integrated graphics", "no Vulkan device")

_install: dict[str, Any] = {}  # laufender oder zuletzt gescheiterter Download: backend, done, total, error
_task: asyncio.Task[None] | None = None


def load() -> dict[str, Any]:
    return dict(memo.value("engine.load", _load))  # Kopie: Aufrufer ändern und speichern sie


def _load() -> dict[str, Any]:
    s: dict[str, Any] = {"engine": "auto", "sdcpp_backend": "auto", "minimax_engine": "auto"}
    try:
        saved = json.loads(FILE.read_text(encoding="utf-8"))
        if isinstance(saved, dict):
            s.update({k: v for k, v in saved.items()
                      if k in ("engine", "sdcpp_backend", "minimax_engine", "vulkan_index", "vulkan_no_card",
                               "audio_no_card", "vulkan_vram_gb")})
    except (OSError, ValueError):
        pass
    return s


def _save(s: dict[str, Any]) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(s, indent=2), encoding="utf-8")


def compatible() -> dict[str, list[str]]:
    """Was auf diesem Rechner laeuft. ComfyUI rechnet auf der Karte nur mit CUDA (NVIDIA ab GTX 16) oder ROCm (Radeon ab RX 6000,
    seit 0.5.38 auch RX 5000 und RX 6500/6400 als Wahl neben Vulkan); sd.cpp gibt es fuer Windows als CUDA- (nur NVIDIA)
    und Vulkan-Programm. Ohne Karte, die Vulkan kann, bleibt nur Auto (ComfyUI auf dem Prozessor)."""
    if sys.platform != "win32" or remote.active():
        return {"engines": ["auto"], "backends": []}
    if gpu.rocm_optional() is not None:
        # RX 5000, RX 6500/6400 mit eingerichtetem ROCm (seit 0.5.38): ComfyUI mit ROCm oder sd.cpp ueber Vulkan. Vor
        # gpu.cpu_mode(), das hier selbst rocm_chosen() fragt.
        if _setup_vulkan() or _vulkan_unchecked():
            return {"engines": ["auto", "comfyui", "sdcpp"], "backends": ["auto", "vulkan"]}
        return {"engines": ["auto", "comfyui"], "backends": []}
    vendor, cpu = gpu.vendor(), gpu.cpu_mode()
    engines = ["auto"]
    if cpu is None and vendor in ("nvidia", "amd"):
        engines.append("comfyui")
    backends: list[str] = []
    if vendor == "nvidia" and cpu is None:
        backends.append("cuda")
    if (cpu is None and vendor in ("nvidia", "amd")) or (cpu is not None and (_setup_vulkan() or _vulkan_unchecked())):
        backends.append("vulkan")
    if backends:
        engines.append("sdcpp")
        backends.insert(0, "auto")
    return {"engines": engines, "backends": backends}


def _setup_note() -> Any:
    """Eintrag "vulkan" des Setups in gpu_mode.json: {"ok", "device", "index"}, {"ok": false, "error"} oder None."""
    try:
        saved = json.loads((config.DATA_DIR / "gpu_mode.json").read_text(encoding="utf-8-sig"))
        return saved.get("vulkan") if isinstance(saved, dict) else None
    except (OSError, ValueError):
        return None


def _setup_vulkan() -> bool:
    """Hat das Setup auf einer Karte ohne CUDA/ROCm die Vulkan-Engine eingerichtet (gpu_mode.json) oder liegt sie da?"""
    v = _setup_note()
    if v is True or (isinstance(v, dict) and v.get("ok")):
        return True
    return installed("vulkan")


def _vulkan_unchecked() -> bool:
    """Konnte das Setup Vulkan nicht pruefen, ohne dass feststand, dass keine eigene Karte da ist? In 0.5.34 und 0.5.35
    brach es beim Lesen der Geraeteliste auf jeder Karte ab (Issue #3); dann laedt der Server die Engines (start_repair)."""
    v = _setup_note()
    if not isinstance(v, dict) or v.get("ok") or load().get("vulkan_no_card"):
        return False
    return not any(e in str(v.get("error") or "") for e in SETUP_NO_CARD)


def repair_todo() -> list[str]:
    """Was der Server ohne CUDA/ROCm nachlaedt: die Vulkan-Engine, wenn das Setup sie nicht pruefen konnte, und audio.cpp,
    wenn es neben ihr fehlt (wie im Setup). Was die eigene Pruefung schon verneint hat, nie wieder."""
    if sys.platform != "win32":
        return []
    todo: list[str] = []
    if gpu.cpu_mode() is None:
        # Seit 1.8.1: eine gewählte, veraltete sd.cpp-Fassung (NVIDIA mit Wahl sd.cpp) beim Start erneuern
        eff = effective()
        if eff["engine"] == "sdcpp" and installed(eff["backend"]) and not current(eff["backend"]):
            todo.append(eff["backend"])
        return todo
    if not installed("vulkan"):
        if not _vulkan_unchecked():
            return []
        todo.append("vulkan")
    elif not current("vulkan"):
        todo.append("vulkan")  # seit 1.8.1: ältere Fassung erneuern
    if not load().get("audio_no_card") and not (installed("audio") and current("audio")):
        todo.append("audio")
    return todo


def start_repair() -> None:
    """Beim Serverstart und bei „Erneut versuchen“: fehlende Vulkan-Engines im Hintergrund laden (repair_todo); die
    Oberflaeche zeigt den Fortschritt wie beim Wechsel des Rechenwegs."""
    global _task, _install
    todo = repair_todo()
    if not todo or (_task is not None and not _task.done()):
        return
    _install = {"backend": todo[0], "done": 0, "error": None,
                "total": sum(f[2] for b in todo for f in PACKAGES[b]["files"])}
    _task = asyncio.get_running_loop().create_task(_repair_task(todo))


def pick_vulkan(listing: str, card: dict[str, Any] | None) -> tuple[int, str] | None:
    """Vulkan-Nummer und -Name der rechnenden Karte aus der Geräteliste von sd.cpp oder audio.cpp (seit 1.9.15): nach dem
    Namen, sonst nach dem Hersteller, sonst die erste eigene Karte (uma: 0). Bis 1.9.14 immer die erste; neben einer
    GeForce war das nicht die Arc oder Radeon."""
    found = [(int(i), n.strip()) for i, n in re.findall(r"(?m)^ggml_vulkan: (\d+) = (.+?) \| uma: 0 ", listing)]
    if not found or card is None:
        return found[0] if found else None
    maker = {"nvidia": r"nvidia|geforce", "amd": r"amd|radeon", "intel": r"intel|\barc\b"}[card["vendor"]]
    mine = [x for x in found if re.search(maker, x[1], re.I)] or found
    # Windows und Vulkan schreiben denselben Namen manchmal anders („Radeon RX 580 Series“, „AMD Radeon RX 580“)
    words = lambda s: set(re.findall(r"[a-z0-9]+", s.lower())) - {"r", "tm", "series", "graphics"}
    best = max(len(words(card["name"]) & words(x[1])) for x in mine)
    same = [x for x in mine if len(words(card["name"]) & words(x[1])) == best]
    twins = [c for c in gpu.choices() if c["vendor"] == card["vendor"] and c["name"] == card["name"]]
    place = next((n for n, c in enumerate(twins) if c["index"] == card["index"]), 0)  # mehrere gleiche Karten
    return same[place] if place < len(same) else same[0]


def _vulkan_device(cli: Path, card: dict[str, Any]) -> tuple[int, str] | None:
    """Nummer für GGML_VK_VISIBLE_DEVICES und Name. Die Variable zählt alle Vulkan-Geräte, die Liste nur die brauchbaren ohne
    Doppelte (Microsofts Kompatibilitätspaket meldet jede Karte noch einmal); deshalb nachsehen, wer sich dort meldet."""
    dev = pick_vulkan(_list_devices(cli), card)
    if dev is None:
        return None
    for i in [dev[0], *[n for n in range(8) if n != dev[0]]]:
        only = pick_vulkan(_list_devices(cli, i), None)
        if only and only[1] == dev[1]:
            return i, dev[1]
    return dev


def recheck_card() -> None:
    """Beim Serverstart und nach einer anderen Kartenwahl (seit 1.9.15, in einem Thread): Rechnet eine andere Karte als beim
    Setup und liegt die Vulkan-Engine schon da, ihre Vulkan-Nummer neu bestimmen, sonst rechnete die Engine auf der alten
    Nummer, womöglich auf der Grafik im Prozessor. Rechnet die neue Karte ebenfalls über Vulkan (Radeon RX 580 → Intel
    Arc), ist sie damit eingerichtet: Der Vermerk des Setups (gpu_mode.json) nennt dann sie."""
    from . import card_change
    card, note = card_change.main_card(), gpu._gpu_mode_note()
    if sys.platform != "win32" or gpu.simulated_card() or card is None:
        return
    several = len(gpu.choices()) > 1  # dann immer nachsehen, auch die Reihenfolge der Treiber kann sich ändern
    tool = next((b for b in ("vulkan", "audio") if installed(b)), None)
    if tool is None or not (several or (note.get("mode") == "cpu" and not card_change._judged(card))):
        return
    dev = _vulkan_device(exe(tool), card)
    if dev is None:
        return
    if "vulkan" not in note:  # CUDA oder ROCm: Vulkan rechnet nur das sprechende Foto oder auf eigene Wahl
        s = load()
        if s.get("vulkan_index") != dev[0]:
            _save({**s, "vulkan_index": dev[0]})
        return
    note["vulkan"] = {"ok": True, "device": dev[1], "index": dev[0]}
    if note.get("mode") == "cpu" and card_change.needed(card) == "vulkan":
        note.update(cards=[card["name"]], reason={"intel": "no_cuda_rocm", "nvidia": "nvidia_unsupported"}.get(
            card["vendor"], "amd_unsupported"))
    (config.DATA_DIR / "gpu_mode.json").write_text(json.dumps(note, ensure_ascii=False), encoding="utf-8")
    s = load()
    if any(s.pop(k, None) is not None for k in ("vulkan_index", "vulkan_no_card", "audio_no_card")):
        _save(s)


async def _repair_task(todo: list[str]) -> None:
    try:
        for backend in todo:
            _install["backend"] = backend
            await install(backend)
        _install.clear()
    except Exception as exc:  # noqa: BLE001 - die Oberflaeche zeigt den Grund
        _install["error"] = str(exc) or exc.__class__.__name__


def rocm_chosen(choice: str | None = None) -> bool:
    """RX 5000, RX 6500/6400 mit eingerichtetem ROCm (gpu.rocm_optional): rechnet ComfyUI mit ROCm auf der Karte? Ja,
    wenn „ComfyUI (ROCm)“ gewaehlt ist, oder bei Auto, wenn Vulkan hier keine eigene Karte sieht. choice: statt der
    gespeicherten Wahl diese pruefen (main.put_engine fragt vorher, ob ein Wechsel ComfyUI neu starten muss)."""
    c = compatible()
    engine = load()["engine"] if choice is None else choice
    if engine not in c["engines"]:
        engine = "auto"
    return engine == "comfyui" or (engine == "auto" and "sdcpp" not in c["engines"])


def _no_card(key: str) -> None:
    """Ohne CUDA/ROCm das Nein der eigenen Pruefung merken, damit der Server sie nicht bei jedem Start wiederholt."""
    if gpu.cpu_mode() is not None:
        s = load()
        s[key] = True
        _save(s)


def effective() -> dict[str, Any]:
    """Was gerade rechnet: {"engine": "comfyui"|"sdcpp", "backend": "cuda"|"vulkan"|None}. Eine Wahl, die hier nicht
    laeuft (Karte gewechselt), gilt als Auto."""
    if remote.active():
        return {"engine": "comfyui", "backend": None}
    s, c = load(), compatible()
    engine = s["engine"] if s["engine"] in c["engines"] else "auto"
    if engine == "auto":
        engine = "sdcpp" if gpu.cpu_mode() is not None and "sdcpp" in c["engines"] else "comfyui"
    if engine != "sdcpp":
        return {"engine": "comfyui", "backend": None}
    backend = s["sdcpp_backend"] if s["sdcpp_backend"] in c["backends"] else "auto"
    if backend == "auto":
        backend = "cuda" if "cuda" in c["backends"] else "vulkan"
    return {"engine": "sdcpp", "backend": backend}


def exe(backend: str) -> Path:
    override = os.getenv(OVERRIDES.get(backend, ""), "") if backend in OVERRIDES else ""
    if override:
        return Path(override)
    return config.ROOT / "external" / PACKAGES[backend]["dir"] / Path(PACKAGES[backend].get("exe", "sd-cli.exe"))


def installed(backend: str) -> bool:
    return backend in PACKAGES and exe(backend).exists()


def _stamp(pkg: dict[str, Any]) -> str:
    return str(pkg.get("stamp") or pkg["files"][0][0])


def current(backend: str) -> bool:
    """Ist das vorhandene Programm die Fassung dieser Version (seit 1.8.1)? Stempel von engine.install bzw. dem Setup,
    ohne ihn die Programmgröße. Ein Programm ausserhalb der Installation (Tests) gilt als aktuell."""
    if backend not in PACKAGES or os.getenv(OVERRIDES.get(backend, ""), ""):
        return True
    pkg = PACKAGES[backend]
    try:
        return (exe(backend).parent / STAMP).read_text(encoding="utf-8").strip() == _stamp(pkg)
    except OSError:
        pass
    try:
        return exe(backend).stat().st_size == pkg.get("exe_size", -1)
    except OSError:
        return False


def vulkan_index() -> int | None:
    """Vulkan-Nummer der eigenen Karte: vom Setup (gpu_mode.json), sonst beim Laden hier ermittelt (engine.json)."""
    device = gpu.vulkan_device()
    if device is not None:
        return device
    idx = load().get("vulkan_index")
    return int(idx) if isinstance(idx, int) else None


def vulkan_env() -> dict[str, str]:
    """Umgebung für sd-cli und audiocpp_cli über Vulkan: die gewählte Karte, und Speicher ohne Zugriff vom Prozessor (seit
    1.9.15). Mit Resizable BAR legt ggml seine Puffer sonst in Grafikspeicher, den auch der Prozessor sieht. Davon hielt
    Windows auf einer RTX 5060 Ti nur einen Teil auf der Karte und schob große Blöcke in den Arbeitsspeicher, obwohl 8 GB
    frei waren: Wan 2.1 stand beim Dekodieren am Stück bei 100 % Last und 38 W, mit dem Schalter dauerte es 9,8 s. Das war
    auch der Grund der alten festen Grenze von 7 GiB für Videos. NVAI_VULKAN_REBAR=1 stellt ggmls Vorgabe wieder her."""
    env = dict(os.environ)
    if env.get("NVAI_VULKAN_REBAR") != "1":
        env["GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM"] = "1"  # schon das Vorhandensein schaltet, der Wert zählt nicht
    device = vulkan_index()
    if device is not None:
        env["GGML_VK_VISIBLE_DEVICES"] = str(device)
    return env


def vulkan_vram_choice() -> float | None:
    """Eigene Grenze fuer den Grafikspeicher der Vulkan-Engine in GB (seit 1.9.15), None = automatisch (sdcpp.vram_plan)."""
    v = load().get("vulkan_vram_gb")
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 else None


def set_vulkan_vram(gb: float | None) -> None:
    """Grenze speichern; None oder 0 = automatisch. Gilt ab dem naechsten Auftrag."""
    s = load()
    s.pop("vulkan_vram_gb", None)
    if gb:
        s["vulkan_vram_gb"] = round(float(gb), 1)
    _save(s)


def _vulkan_vram_state() -> dict[str, Any] | None:
    """Fuer den Regler im Klappmenue der Speicher-Anzeige und unter „Deine Hardware“: nur, wo Bilder oder Videos ueber
    Vulkan rechnen (auch die GGUF-Modelle auf Radeons mit ROCm und 8 GB)."""
    from . import sdcpp
    if effective()["backend"] != "vulkan" and not sdcpp.gguf_card():
        return None
    return sdcpp.vram_plan()


def set_choice(engine: str | None, backend: str | None, minimax: str | None = None) -> dict[str, Any]:
    """Wahl speichern; was hier nicht laeuft, lehnt sie ab (ValueError). Fehlt das Programm des neuen Wegs, startet der
    Download (start_install). minimax (seit 1.9.11): Rechenweg fuer MiniMax H3, "auto" | "tela" | "comfyui"."""
    c = compatible()
    s = load()
    if minimax is not None:
        from . import tela
        if minimax not in tela.ENGINES or (minimax == "tela" and not tela.card_ok()):
            raise ValueError(t(f"„{minimax}“ läuft für MiniMax auf dieser Karte nicht.",
                               f"“{minimax}” does not run for MiniMax on this card."))
        s["minimax_engine"] = minimax
    if engine is not None:
        if engine not in c["engines"]:
            raise ValueError(t(f"„{engine}“ läuft auf dieser Karte nicht.", f"“{engine}” does not run on this card."))
        s["engine"] = engine
    if backend is not None:
        if backend not in c["backends"]:
            raise ValueError(t(f"sd.cpp über „{backend}“ läuft auf dieser Karte nicht.",
                               f"sd.cpp through “{backend}” does not run on this card."))
        s["sdcpp_backend"] = backend
    _save(s)
    eff = effective()
    if repair_todo():
        start_repair()
    elif eff["engine"] == "sdcpp" and not (installed(eff["backend"]) and current(eff["backend"])):
        start_install(eff["backend"])
    elif minimax == "tela" and not (installed("tela") and current("tela")):
        start_install("tela")  # ausdrücklich gewählt: gleich laden; Auto lädt beim ersten MiniMax-Auftrag
    elif _install.get("error") and (_task is None or _task.done()):
        _install.clear()  # „Erneut versuchen“, ohne dass etwas zu laden ist: die alte Fehlermeldung weg (seit 1.8.1)
    return state()


def state() -> dict[str, Any]:
    s, c, eff = load(), compatible(), effective()
    return {
        "engine": s["engine"], "sdcpp_backend": s["sdcpp_backend"],
        "engines": c["engines"],
        "backends": [{"id": b, "installed": b == "auto" or installed(b),
                      "download_mb": round(sum(f[2] for f in PACKAGES[b]["files"]) / 1e6) if b in PACKAGES else 0}
                     for b in c["backends"]],
        "effective": eff,
        # Laeuft der gewaehlte Weg schon? Sonst rechnet bis zum Ende des Downloads ComfyUI.
        "ready": eff["engine"] == "comfyui" or installed(eff["backend"]),
        "vendor": gpu.vendor(), "cpu_mode": gpu.cpu_mode() is not None,
        # RX 5000, RX 6500/6400 (seit 0.5.38): ROCm eingerichtet, Auto = Vulkan, „ComfyUI (ROCm, experimentell)“ waehlbar
        "rocm_optional": gpu.rocm_optional() is not None,
        "install": dict(_install) if _install else None,
        "minimax": _minimax_state(s),
        # Grafikspeicher fuer Vulkan (seit 1.9.15): ermittelte Empfehlung und eigene Grenze; None, wo nichts ueber Vulkan rechnet
        "vulkan_vram": _vulkan_vram_state(),
    }


def _minimax_state(s: dict[str, Any]) -> dict[str, Any] | None:
    """Rechenweg fuer MiniMax H3 (seit 1.9.11): Wahl, was hier laeuft, ob tela da ist und was es laedt. None, wo tela
    nicht laeuft (dann rechnet ComfyUI)."""
    from . import tela
    if not tela.card_ok():
        return None
    choice = s.get("minimax_engine") if s.get("minimax_engine") in tela.ENGINES else "auto"
    return {"choice": choice, "choices": list(tela.ENGINES), "effective": "tela" if tela.active() else "comfyui",
            "auto": "comfyui" if tela.prefers_comfy() else "tela",
            "installed": installed("tela") and current("tela"), "version": tela.VERSION, "license": tela.LICENSE,
            "download_mb": round(sum(f[2] for f in PACKAGES["tela"]["files"]) / 1e6),
            "nvfp4": _nvfp4_state(), "int4": _int4_state()}


def _tela_file_state(optional: str, download_gb: float) -> dict[str, Any] | None:
    """Optionale tela-Fassung (minimax.TELA_NVFP4, TELA_INT4): je installiertem MiniMax-Eintrag, ob sie da ist. None,
    wo sie auf diesem Rechner nicht gilt (registry.file_relevant)."""
    from . import registry, tela
    rows = []
    for e in registry.all_entries():
        f = next((f for f in e.get("files") or [] if f.get("optional") == optional), None)
        if f is None or not registry.file_relevant(f) or not registry.is_installed(e):
            continue
        rows.append({"model_id": e["id"], "name": e.get("name"),
                     "installed": tela._optional_file(e, optional) is not None})
    if not rows:
        return None
    return {"recommended": True, "models": rows, "missing": [r["model_id"] for r in rows if not r["installed"]],
            "download_gb": download_gb}


def _nvfp4_state() -> dict[str, Any] | None:
    """NVFP4-Fassung für tela (seit 1.9.11, empfohlen auf RTX 50)."""
    from . import minimax
    return _tela_file_state(minimax.TELA_NVFP4, 12.8)


def _int4_state() -> dict[str, Any] | None:
    """INT4-Fassung für tela (seit 1.9.12, empfohlen auf RTX 30/40 mit höchstens 32 GB Arbeitsspeicher), dazu der
    erkannte Arbeitsspeicher für den Hinweis."""
    from . import minimax
    state = _tela_file_state(minimax.TELA_INT4, 11.8)
    return {**state, "ram_gb": gpu.ram_gb()} if state else None


def ffmpeg_tool(name: str) -> Path | None:
    """ffmpeg bzw. ffprobe fuer tela: aus dem tela-Paket (Gyan), sonst aus dem PATH."""
    root = config.ROOT / "external" / PACKAGES["tela"]["dir"]
    found = next(iter(sorted(root.glob(f"ffmpeg-*/bin/{name}.exe"))), None) if root.is_dir() else None
    if found is not None:
        return found
    which = shutil.which(name)
    return Path(which) if which else None


def missing(backend: str) -> dict[str, Any] | None:
    """Fehlt ein Zusatzprogramm oder ist es veraltet: Größe, ob es gerade lädt, der letzte Fehler. None, wenn es da ist."""
    if installed(backend) and current(backend):
        return None
    mine = _install if _install.get("backend") == backend else {}
    return {"size_mb": round(sum(f[2] for f in PACKAGES[backend]["files"]) / 1e6),
            "loading": bool(mine) and not mine.get("error"), "error": mine.get("error")}


def start_install(backend: str) -> None:
    global _task, _install
    if _task is not None and not _task.done():
        return
    _install = {"backend": backend, "done": 0, "total": sum(f[2] for f in PACKAGES[backend]["files"]), "error": None}
    _task = asyncio.get_running_loop().create_task(_install_task(backend))


async def _install_task(backend: str) -> None:
    try:
        await install(backend)
        _install.clear()
    except Exception as exc:  # noqa: BLE001 - die Oberflaeche zeigt den Grund
        _install["error"] = str(exc) or exc.__class__.__name__


async def ensure(backend: str, ready: Callable[[], bool] | None = None) -> None:
    """Programm laden, falls es fehlt oder (seit 1.8.1) veraltet ist, und darauf warten (seit 1.5.0: der erste
    GGUF-Auftrag einer Radeon mit ROCm und 8 GB, sdcpp.gguf_card). Läuft schon ein Download, wird auf ihn gewartet; ein
    Fehler kommt als RuntimeError. `ready`: eigene Prüfung statt installed + current (TalkingHead braucht audio.cpp
    mit model_specs/talkinghead.json)."""
    ok = ready or (lambda: installed(backend) and current(backend))
    for _ in range(2):  # lief gerade ein anderer Download (Reparatur), danach den eigenen
        if ok():
            return
        own = _task is None or _task.done()
        if own:
            start_install(backend)
        if _task is not None:
            await asyncio.shield(_task)
        if own and _install.get("error"):
            break  # der eigene Download scheiterte: nicht gleich noch einmal (vorher zweimal 88 MB, seit 1.9.9 58 MB)
    if not ok():
        name = {"audio": "audio.cpp", "cuda": "CUDA"}.get(backend, "Vulkan")
        raise RuntimeError((_install or {}).get("error") or t(
            f"Die {name}-Engine ließ sich nicht laden.", f"The {name} engine could not be loaded."))


async def install(backend: str) -> None:
    """Release-Dateien laden, SHA-256 pruefen, in einen frischen Ordner entpacken, mit --list-devices pruefen, ob das
    Programm eine Karte sieht (Vulkan: eine eigene, uma 0), dann an seinen Platz legen."""
    pkg = PACKAGES[backend]
    cli_name = pkg.get("exe", "sd-cli.exe")
    dest = config.ROOT / "external" / pkg["dir"]
    tmp_dir = config.DATA_DIR / "downloads" / f"sdcpp-{backend}"
    new = dest.with_name(dest.name + ".new")
    shutil.rmtree(new, ignore_errors=True)
    tmp_dir.mkdir(parents=True, exist_ok=True)
    new.mkdir(parents=True)
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=httpx.Timeout(60.0, connect=30.0)) as client:
            for spec in pkg["files"]:
                name, sha = spec[0], spec[1]
                part = tmp_dir / name
                url = spec[3] if len(spec) > 3 else pkg.get("url", RELEASE)
                if await _fetch(client, url + name, part) != sha:
                    raise RuntimeError(t(f"{name}: Prüfsumme stimmt nicht", f"{name}: checksum mismatch"))
                await asyncio.to_thread(_unzip, part, new)
                part.unlink(missing_ok=True)
        if pkg.get("keep_layout"):
            cli = new / Path(cli_name)  # tela: bin/tela.exe, Vorgaben und Tokenizer daneben
            if not cli.exists():
                raise RuntimeError(t(f"{cli_name} fehlt im Paket", f"{cli_name} is missing from the package"))
        else:
            cli = next(new.rglob(cli_name), None)
            if cli is None:
                raise RuntimeError(t(f"{cli_name} fehlt im Paket", f"{cli_name} is missing from the package"))
            if cli.parent != new:  # Paket mit Unterordner: Inhalt nach oben holen
                for item in cli.parent.iterdir():
                    shutil.move(str(item), new / item.name)
            cli = new / cli_name
        out = await asyncio.to_thread(_doctor if backend == "tela" else _list_devices, cli)
        dev = pick_vulkan(out, gpu.detect()) if backend in ("vulkan", "audio") else None
        if backend == "vulkan":
            if dev is None:
                _no_card("vulkan_no_card")
                raise RuntimeError(t("Vulkan sieht keine eigene Grafikkarte.", "Vulkan sees no dedicated graphics card."))
            if gpu.vulkan_device() is None:
                s = load()
                s["vulkan_index"] = dev[0]
                _save(s)
        elif backend == "audio":
            if not re.search(r"(?m)^Vulkan:\d", out):
                _no_card("audio_no_card")
                raise RuntimeError(t("audio.cpp sieht keine Karte über Vulkan.", "audio.cpp sees no card through Vulkan."))
            # Seit 1.8.0 auch auf NVIDIA (sprechendes Foto): die eigene Karte merken, nicht die Grafik im Prozessor
            if dev and gpu.vulkan_device() is None and load().get("vulkan_index") is None:
                s = load()
                s["vulkan_index"] = dev[0]
                _save(s)
        elif backend == "tela":
            if not re.search(r"\bsupported\b", out) or re.search(r"\bunsupported\b", out):
                raise RuntimeError(t("tela findet keine passende NVIDIA-Karte.",
                                     "tela finds no suitable NVIDIA card.") + "\n" + out[-400:])
        elif not re.search(r"found \d+ CUDA devices|CUDA[0-9]?\s*:|Device 0:", out):
            raise RuntimeError(t("Die CUDA-Fassung findet keine NVIDIA-Karte.", "The CUDA build finds no NVIDIA card."))
        (cli.parent / STAMP).write_text(_stamp(pkg), encoding="utf-8")  # Fassung (seit 1.8.1, current)
        await asyncio.to_thread(_swap, new, dest)
    finally:
        shutil.rmtree(new, ignore_errors=True)
        shutil.rmtree(tmp_dir, ignore_errors=True)


async def _fetch(client: httpx.AsyncClient, url: str, part: Path) -> str:
    """Eine Datei laden, SHA-256 zurück. Bricht die Verbindung ab, geht es an derselben Stelle weiter (seit 1.10.0; vorher
    begannen 0,6 bis 1 GB von vorn), höchstens sechs Anläufe."""
    h, got = hashlib.sha256(), 0
    for attempt in range(6):
        try:
            async with client.stream("GET", url, headers={"Range": f"bytes={got}-"} if got else {}) as r:
                if got and r.status_code != 206:  # der Server fängt von vorn an
                    _install["done"] = max(0, _install.get("done", 0) - got)
                    h, got = hashlib.sha256(), 0
                r.raise_for_status()
                with part.open("ab" if got else "wb") as f:
                    async for chunk in r.aiter_bytes(1 << 20):
                        f.write(chunk)
                        h.update(chunk)
                        got += len(chunk)
                        _install["done"] = _install.get("done", 0) + len(chunk)
            break
        except httpx.TransportError:
            if attempt == 5:
                raise
            await asyncio.sleep(min(20, 2 ** attempt))
    return h.hexdigest()


def _swap(new: Path, dest: Path) -> None:
    """Neue Fassung an ihren Platz. Die alte geht erst zur Seite: Rechnet sie gerade, scheitert das, und sie bleibt ganz (bis
    1.9.16 löschte rmtree, was nicht gesperrt war). Der Virenscanner hält frische Dateien ein paar Sekunden: neu versuchen."""
    old = dest.with_name(dest.name + ".old")
    shutil.rmtree(old, ignore_errors=True)
    for attempt in range(20):
        try:
            if dest.exists():
                dest.rename(old)
            new.rename(dest)
            break
        except OSError:
            if old.exists() and not dest.exists():
                old.rename(dest)
            if attempt == 19:
                raise RuntimeError(t("Die neue Fassung ließ sich nicht einsetzen, weil die alte gerade rechnet. Nach dem Auftrag noch einmal versuchen.",
                                     "The new version could not be put in place because the old one is computing. Try again after the job.")) from None
            time.sleep(0.5)
    shutil.rmtree(old, ignore_errors=True)


def _unzip(archive: Path, target: Path) -> None:
    """Entpacken ohne Pfade ausserhalb des Ziels (Zip-Slip)."""
    root = target.resolve()
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            out = (target / info.filename).resolve()
            if root != out and root not in out.parents:
                raise RuntimeError(f"{archive.name}: {info.filename}")
        z.extractall(target)


def _doctor(cli: Path) -> str:
    """tela doctor: sieht tela die Karte (GPU-Zeile mit „supported“)? ffmpeg aus dem Paket wie beim Rechnen."""
    env = {**os.environ, "NO_COLOR": "1", "COMFYUI_MODELS": "off", "HF_HUB_CACHE": "off", "TELA_OFFLINE": "1"}
    root = cli.parent.parent
    for name in ("ffmpeg", "ffprobe"):
        found = next(iter(sorted(root.glob(f"ffmpeg-*/bin/{name}.exe"))), None)
        if found is not None:
            env[f"TELA_{name.upper()}"] = str(found)
    r = subprocess.run([str(cli), "doctor"], capture_output=True, text=True, timeout=120, encoding="utf-8",
                       errors="replace", cwd=str(cli.parent), env=env,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return (r.stdout or "") + (r.stderr or "")


def _list_devices(cli: Path, only: int | None = None) -> str:
    """Geräteliste von sd.cpp oder audio.cpp; only: als sähe das Programm nur dieses Vulkan-Gerät."""
    env = None if only is None else {**os.environ, "GGML_VK_VISIBLE_DEVICES": str(only)}
    r = subprocess.run([str(cli), "--list-devices"], capture_output=True, text=True, timeout=120, env=env,
                       encoding="utf-8", errors="replace", cwd=str(cli.parent),
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return (r.stdout or "") + (r.stderr or "")
