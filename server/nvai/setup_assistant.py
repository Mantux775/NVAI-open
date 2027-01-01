"""Einrichtungsassistent (seit 1.5.0). GitHub-Issue #5, Vorschlag des Melders: Hardware analysieren, passende Modelle
und Einstellungen wählen, mit Zustimmung installieren, messen; ein automatischer und ein Experten-Modus. Nutzer
3.12.2026: „bitte setze den assistenten um, aber ohne ki analyse, es kann oben neben engine auswahl bei gpu Anzeige dann
auch nach dem update durchgeführt werden.“, „und es soll auch erkennen wenn festplatte langsam für modelle ist und auch
empfehlungen aussprechen können.“

Regelbasiert, ohne Sprachmodell:
- analyze(): Karte (Rechenweg, Grafikspeicher, Treiber), Arbeitsspeicher, Prozessor, Laufwerke (Anschluss und Art über
  Windows, dazu eine Lesemessung ohne Windows-Cache am größten Modell), daraus Befunde mit Empfehlung.
- plan(): je Aufgabe das Modell für diese Karte (die Empfehlungen der Registry, wie Assistent und Willkommen), dazu die
  Alternativen für den Experten-Modus.
- Was zuletzt mit welcher Version eingerichtet wurde, steht in <Daten>/setup.json; nach einem Update öffnet die
  Oberfläche den Assistenten einmal von selbst.
"""
from __future__ import annotations

import ctypes
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from . import __version__, catalog, config, gpu, hardware, registry
from .i18n import t

STATE_FILE = config.DATA_DIR / "setup.json"
# Lesegeschwindigkeit des Modell-Laufwerks (MB/s): darunter langsam bzw. sehr langsam. Ein 20-GB-Modell braucht bei
# 100 MB/s über drei Minuten zum Laden, bei 2000 MB/s zehn Sekunden.
SLOW_MB_S = 200
VERY_SLOW_MB_S = 80
FREE_WARN_GB = 80   # ein Video-Satz (LTX-2.5 mit Startbildmodell und Musik) belegt 40 bis 60 GB
FREE_BAD_GB = 25
NVIDIA_MIN_DRIVER = 580.88  # PyTorch mit CUDA 13 (INSTALL.md)
MODEL_DIRS = ("diffusion_models", "checkpoints", "text_encoders", "unet", "vae", "loras")


# ------------------------------------------------------------------------------------------------- Laufwerke

def _drives() -> dict[str, dict[str, Any]]:
    """Laufwerke mit Buchstaben: Anschluss (NVMe, SATA, USB …), Art (SSD, HDD), Name, Größe und freier Platz. Über
    PowerShell (Get-Partition, Get-Disk, Get-PhysicalDisk); ohne Windows nur der freie Platz."""
    out: dict[str, dict[str, Any]] = {}
    if sys.platform == "win32":
        script = (
            "$r = @(); foreach ($p in Get-Partition | Where-Object DriveLetter) { try { $d = $p | Get-Disk; "
            "$pd = Get-PhysicalDisk | Where-Object DeviceId -eq ([string]$d.Number) | Select-Object -First 1; "
            "$r += [pscustomobject]@{Letter=[string]$p.DriveLetter; Bus=[string]$d.BusType; "
            "Media=[string]$pd.MediaType; Model=[string]$d.FriendlyName} } catch {} }; "
            "$r | ConvertTo-Json -Compress")
        try:
            proc = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                                  capture_output=True, text=True, errors="replace", timeout=30,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            data = json.loads(proc.stdout.strip() or "[]")
            for d in data if isinstance(data, list) else [data]:
                letter = str(d.get("Letter") or "").strip().upper()
                if letter:
                    out[letter] = {"letter": letter, "bus": d.get("Bus") or "", "media": d.get("Media") or "",
                                   "model": (d.get("Model") or "").strip()}
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
    for letter, info in list(out.items()):
        try:
            u = shutil.disk_usage(f"{letter}:\\")
            info.update(total_gb=round(u.total / 1e9, 1), free_gb=round(u.free / 1e9, 1))
        except OSError:
            pass
    return out


def _letter(path: Path) -> str:
    """Laufwerksbuchstabe nach Auflösen von Verknüpfungen (NV-AI-Data liegt teils als Junction auf E:)."""
    try:
        real = os.path.realpath(path)
    except OSError:
        real = str(path)
    return real[0].upper() if len(real) > 1 and real[1] == ":" else ""


def _largest_model(folder: Path) -> Path | None:
    best: tuple[int, Path] | None = None
    for sub in MODEL_DIRS:
        base = folder / sub
        if not base.is_dir():
            continue
        for f in base.iterdir():
            try:
                if f.is_file() and f.suffix.lower() in (".safetensors", ".gguf", ".ckpt", ".pt", ".bin"):
                    size = f.stat().st_size
                    if best is None or size > best[0]:
                        best = (size, f)
            except OSError:
                continue
    return best[1] if best else None


def read_speed(path: Path, limit_mb: int = 768, limit_s: float = 4.0) -> float | None:
    """Lesegeschwindigkeit in MB/s: ein Stück aus der Mitte der Datei, unter Windows ohne Cache (FILE_FLAG_NO_BUFFERING),
    sonst lieferte ein kürzlich geladenes Modell die Geschwindigkeit des Arbeitsspeichers. None, wenn es nicht geht."""
    try:
        size = path.stat().st_size
    except OSError:
        return None
    chunk = 8 << 20
    if size < 4 * chunk:
        return None
    if sys.platform != "win32":
        t0, done = time.perf_counter(), 0
        with path.open("rb", buffering=0) as f:
            f.seek(size // 2 // chunk * chunk)
            while done < limit_mb << 20 and time.perf_counter() - t0 < limit_s:
                b = f.read(chunk)
                if not b:
                    break
                done += len(b)
        dt = time.perf_counter() - t0
        return round(done / dt / 1e6) if done and dt > 0 else None
    k32 = ctypes.windll.kernel32
    k32.CreateFileW.restype = ctypes.c_void_p
    k32.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong,
                                ctypes.c_ulong, ctypes.c_void_p]
    k32.ReadFile.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong),
                             ctypes.c_void_p]
    k32.SetFilePointerEx.argtypes = [ctypes.c_void_p, ctypes.c_longlong, ctypes.c_void_p, ctypes.c_ulong]
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    k32.VirtualAlloc.restype = ctypes.c_void_p
    k32.VirtualAlloc.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_ulong, ctypes.c_ulong]
    k32.VirtualFree.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_ulong]
    handle = k32.CreateFileW(str(path), 0x80000000, 7, None, 3, 0x20000000 | 0x08000000, None)
    if not handle or handle == ctypes.c_void_p(-1).value:
        return None
    buf = k32.VirtualAlloc(None, chunk, 0x3000, 0x04)
    try:
        if not buf or not k32.SetFilePointerEx(handle, size // 2 // chunk * chunk, None, 0):
            return None
        got = ctypes.c_ulong(0)
        t0, done = time.perf_counter(), 0
        while done < limit_mb << 20 and time.perf_counter() - t0 < limit_s:
            if not k32.ReadFile(handle, buf, chunk, ctypes.byref(got), None) or got.value == 0:
                break
            done += got.value
        dt = time.perf_counter() - t0
        return round(done / dt / 1e6) if done and dt > 0 else None
    finally:
        if buf:
            k32.VirtualFree(buf, 0, 0x8000)
        k32.CloseHandle(handle)


def _kind_label(drive: dict[str, Any]) -> str:
    bus, media = (drive.get("bus") or "").upper(), (drive.get("media") or "").upper()
    if bus == "USB":
        return t("USB-Laufwerk", "USB drive")
    if bus == "NVME":
        return t("NVMe-SSD", "NVMe SSD")
    if media == "HDD":
        return t("Festplatte (HDD)", "hard disk (HDD)")
    if media == "SSD":
        return t("SATA-SSD", "SATA SSD") if bus == "SATA" else "SSD"
    return bus or t("Laufwerk", "drive")


# --------------------------------------------------------------------------------------------------- Prüfen

def _cpu() -> dict[str, Any]:
    name = ""
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                name = str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
        except OSError:
            pass
    return {"name": " ".join(name.split()) or "?", "threads": os.cpu_count() or 0}


def _os() -> str:
    if sys.platform == "win32":
        try:
            v = sys.getwindowsversion()
            return f"Windows {11 if v.build >= 22000 else 10} (Build {v.build}), {'64' if sys.maxsize > 2**32 else '32'} Bit"
        except AttributeError:
            pass
    import platform
    return platform.platform()


def _finding(level: str, area: str, text: str, action: str | None = None, url: str | None = None) -> dict[str, Any]:
    """level: ok, info, warn, bad; action: was die Oberfläche anbietet (folders = Speicherorte, repair); url: Treiberseite."""
    return {"level": level, "area": area, "text": text, **({"action": action} if action else {}), **({"url": url} if url else {})}


def _second_card() -> list[dict[str, Any]]:
    """Eine zweite Karte im Rechner (seit 1.17.1): rechnet sie mit? Die Oberfläche fragt dazu, ob beide zusammen getestet werden sollen."""
    state = gpu.second_state()
    if state["available"]:
        name = f"{state['name']}, {state['vram_gb'] or 0:.0f} GB"
        if state["on"]:
            return [_finding("ok", "second", t(f"Zweite Karte: {name}. Sie rechnet mit.", f"Second card: {name}. It helps out."))]
        return [_finding("info", "second", t(f"Zweite Karte: {name}. Sie ruht gerade; einschalten unter „Modelle“ → „Deine Hardware“.",
                                          f'Second card: {name}. It is resting; switch it on under "Models" → "Your hardware".'))]
    if len(set(gpu.assignment().values())) > 1:
        return [_finding("info", "second", t(
            "Die Aufgaben sind fest auf mehrere Karten verteilt. Empfohlen ist „Automatisch“ unter „Modelle“ → „Deine Hardware“.",
            'The tasks are assigned permanently to several cards. "Automatic" under "Models" → "Your hardware" is recommended.'))]
    return []


def analyze() -> dict[str, Any]:
    """Rechner prüfen; dauert wegen der Lesemessung einige Sekunden (in einem Thread aufrufen)."""
    from . import comfy, engine, report, sdcpp
    prof = hardware.profile()
    mode = gpu.cpu_mode()
    eff = engine.effective()
    ram = gpu.ram_gb()
    cpu = _cpu()
    drives = _drives()
    findings: list[dict[str, Any]] = []

    # Andere Grafikkarte als bei der Einrichtung (seit 1.9.15): das zuerst; bis zum Umstellen gilt das Übrige noch nicht
    from . import card_change
    change = card_change.status()
    if change:
        findings.append(_finding("info" if change["kind"] == "new" else "bad", "gpu", f"{change['title']}. {change['text']}", "card"))
    switch = bool(change) and change["kind"] in ("setup", "missing")

    # Karte und Rechenweg
    name, vram = prof.get("name"), prof.get("vram_gb") or 0
    if switch:
        pass
    elif not name:
        findings.append(_finding("bad", "gpu", t(
            "Keine Grafikkarte erkannt: Bilder und Videos rechnen auf dem Prozessor und dauern sehr lange.",
            "No graphics card detected: images and videos compute on the processor and take very long.")))
    elif mode and sdcpp.active():
        findings.append(_finding("info", "gpu", t(
            f"{name}: Diese Karte rechnet über Vulkan (stable-diffusion.cpp). Empfohlen sind die GGUF-Modelle; Videos "
            "dauern dort deutlich länger als mit CUDA oder ROCm, die Zeiten je Modell stehen beim Einrichten.",
            f"{name}: this card computes through Vulkan (stable-diffusion.cpp). The GGUF models are recommended; videos "
            "take much longer there than with CUDA or ROCm, the times per model are shown when setting up.")))
    elif mode:
        findings.append(_finding("warn", "gpu", t(
            f"{name}: Ohne CUDA, ROCm und Vulkan-Engine rechnet alles auf dem Prozessor.",
            f"{name}: without CUDA, ROCm and the Vulkan engine everything computes on the processor."), "repair"))
    else:
        path = prof.get("path") or ""
        if path == "fp4":
            findings.append(_finding("ok", "gpu", t(
                f"{name}: RTX 50 mit FP4-Einheiten, die NVFP4-Fassungen sind hier am schnellsten.",
                f"{name}: RTX 50 with FP4 units, the NVFP4 versions are fastest here.")))
        elif sdcpp.gguf_card() and gpu.vendor() == "nvidia":
            findings.append(_finding("ok", "gpu", t(
                f"{name}: ohne Tensor-Einheiten. Bilder und Videos rechnen hier am besten mit den GGUF-Modellen über "
                "Vulkan, Ton und Sprache mit CUDA.",
                f"{name}: no tensor cores. Images and videos compute best here with the GGUF models through Vulkan, sound "
                "and speech with CUDA.")))
        elif path in ("int8", "fp16"):
            findings.append(_finding("ok", "gpu", t(f"{name}: Die INT8-Fassungen sind hier am schnellsten.",
                                                    f"{name}: the INT8 versions are fastest here.")))
        elif path == "amd" or gpu.vendor() == "amd":
            findings.append(_finding("ok", "gpu", t(
                f"{name}: Radeon mit ROCm (experimentell), empfohlen sind FP8 und bf16 (RX 9000) bzw. INT8.",
                f"{name}: Radeon with ROCm (experimental); FP8 and bf16 (RX 9000) or INT8 are recommended.")))
            if sdcpp.gguf_card():
                findings.append(_finding("info", "gpu", t(
                    "Mit 8 GB passen die INT8-Modelle nicht ganz in den Grafikspeicher; die GGUF-Modelle rechnen "
                    "zusätzlich über Vulkan.",
                    "With 8 GB the INT8 models do not fit into graphics memory; the GGUF models also compute through "
                    "Vulkan.")))
        else:
            findings.append(_finding("ok", "gpu", t(f"{name} erkannt.", f"{name} detected.")))
        if vram and vram < 7.5:
            findings.append(_finding("warn", "gpu", t(
                f"{vram:.0f} GB Grafikspeicher: Video und große Bildmodelle laufen nur mit Auslagern und deutlich "
                "langsamer.",
                f"{vram:.0f} GB of graphics memory: video and large image models only run with offloading and much "
                "slower.")))
    if not switch:
        findings += _second_card()

    # Software: PyTorch passend zur Karte (CUDA, ROCm oder Prozessor), ComfyUI, Vulkan-Engine
    torch = report._torch_version()
    comfy_version = comfy.installed_version()
    vendor = gpu.vendor()
    repair = t("NVAI-open über das Startmenü reparieren („NVAI-open reparieren“).",
               'Repair NVAI-open from the Start menu ("Repair NVAI-open").')
    if torch == "?":
        findings.append(_finding("bad", "software", t("PyTorch fehlt im ComfyUI-venv.",
                                                      "PyTorch is missing from the ComfyUI venv.") + " " + repair,
                                 "repair"))
    elif not mode and vendor == "nvidia" and "+cu" not in torch:
        findings.append(_finding("bad", "software", t(f"PyTorch {torch} rechnet nicht mit CUDA.",
                                                      f"PyTorch {torch} does not compute with CUDA.") + " " + repair,
                                 "repair"))
    elif not mode and vendor == "amd" and "rocm" not in torch:
        findings.append(_finding("bad", "software", t(f"PyTorch {torch} rechnet nicht mit ROCm.",
                                                      f"PyTorch {torch} does not compute with ROCm.") + " " + repair,
                                 "repair"))
    else:
        findings.append(_finding("ok", "software", f"PyTorch {torch}, ComfyUI {comfy_version or '?'}."))
    if mode and name and not switch and not engine.installed("vulkan"):
        findings.append(_finding("warn", "software", t(
            "Die Vulkan-Engine fehlt: Bilder und Videos rechnen auf dem Prozessor. Unter „Modelle“ → „Deine Hardware“ "
            "lädt „Erneut versuchen“ sie nach.",
            'The Vulkan engine is missing: images and videos compute on the processor. Under "Models" → "Your '
            'hardware", "Try again" downloads it.'), "repair"))

    driver = report._driver()
    if driver.startswith("NVIDIA ") and not mode:  # ältere GeForce rechnen über Vulkan, dort gilt die CUDA-Grenze nicht
        try:
            ver = float(driver.split()[1])
            if ver < NVIDIA_MIN_DRIVER:
                findings.append(_finding("bad", "driver", t(
                    f"NVIDIA-Treiber {ver} ist zu alt: PyTorch mit CUDA 13 braucht {NVIDIA_MIN_DRIVER} oder neuer "
                    "(nvidia.com/drivers).",
                    f"NVIDIA driver {ver} is too old: PyTorch with CUDA 13 needs {NVIDIA_MIN_DRIVER} or newer "
                    "(nvidia.com/drivers).")))
        except (IndexError, ValueError):
            pass
    build = gpu.intel_driver_build()
    if build is not None and build < gpu.INTEL_BIG_TENSOR_DRIVER:
        # GitHub-Issue #10: ältere Intel-Treiber rechnen einen Baustein über Vulkan nur bis 1 GiB
        from .card_change import DRIVER_PAGES
        need = f"32.0.101.{gpu.INTEL_BIG_TENSOR_DRIVER}"
        findings.append(_finding("warn", "driver", t(
            f"Der Intel-Treiber (…{build}) ist älter als {need}. Er lässt auf der Karte nur Datenblöcke bis 1 GB zu, deshalb "
            "dekodiert NVAI-open größere Bilder und lange Videos in Stücken. Mit dem aktuellen Treiber geht es am Stück.",
            f"The Intel driver (…{build}) is older than {need}. It only allows blocks of data up to 1 GB on the card, so NVAI-open "
            "decodes larger images and long videos in pieces. With the current driver they decode in one go."),
            url=DRIVER_PAGES["intel"]))

    # Arbeitsspeicher
    if ram:
        if ram + 1 < 16:
            findings.append(_finding("warn", "ram", t(
                f"{ram:.0f} GB Arbeitsspeicher: Große Modelle werden aus dem Arbeitsspeicher nachgeladen, mit unter "
                "16 GB wird das langsam.",
                f"{ram:.0f} GB of system RAM: large models are streamed from system RAM, which gets slow below 16 GB.")))
        elif mode and ram + 1 < 32:
            findings.append(_finding("info", "ram", t(
                f"{ram:.0f} GB Arbeitsspeicher: LTX-2.5 mit Ton über Vulkan braucht 32 GB; Wan 2.2 TI2V geht.",
                f"{ram:.0f} GB of system RAM: LTX-2.5 with sound through Vulkan needs 32 GB; Wan 2.2 TI2V works.")))
        else:
            findings.append(_finding("ok", "ram", t(f"{ram:.0f} GB Arbeitsspeicher.", f"{ram:.0f} GB of system RAM.")))

    # Laufwerk der Modelle: Platz, Anschluss, gemessene Geschwindigkeit
    models_dir = config.COMFY_MODEL_DIR
    letter = _letter(models_dir)
    drive = dict(drives.get(letter) or {"letter": letter})
    if not drive.get("free_gb"):
        try:
            u = shutil.disk_usage(models_dir if models_dir.exists() else models_dir.anchor)
            drive.update(total_gb=round(u.total / 1e9, 1), free_gb=round(u.free / 1e9, 1))
        except OSError:
            pass
    sample = _largest_model(models_dir)
    speed = read_speed(sample) if sample else None
    drive.update(path=str(models_dir), read_mb_s=speed, sample=sample.name if sample else None)
    label = _kind_label(drive)
    where = f"{letter}: ({label}, " + t(f"gemessen {speed} MB/s", f"measured {speed} MB/s") + ")" if speed \
        else f"{letter}: ({label})"
    usb = (drive.get("bus") or "").upper() == "USB"
    slow = usb or (drive.get("media") or "").upper() == "HDD" or (speed is not None and speed < SLOW_MB_S)
    if slow:
        text = t(f"Die Modelle liegen auf {where}. Das Laden großer Modelle dauert dort Minuten, bei Wan 2.2 A14B jeder "
                 "Wechsel zwischen den Experten. Empfehlung: den Modellordner auf eine interne SSD legen (Modelle → "
                 "Speicherorte).",
                 f"The models are on {where}. Loading large models takes minutes there, with Wan 2.2 A14B every switch "
                 "between the experts. Recommendation: put the model folder on an internal SSD (Models → Storage "
                 "locations).")
        better = _better_drive(drives, letter)
        if better:
            text += " " + t(f"Schneller wäre {better['letter']}: ({_kind_label(better)}, {better['free_gb']:.0f} GB frei).",
                            f"{better['letter']}: ({_kind_label(better)}, {better['free_gb']:.0f} GB free) would be "
                            "faster.")
        level = "bad" if usb or (speed is not None and speed < VERY_SLOW_MB_S) else "warn"
        findings.append(_finding(level, "disk", text, "folders"))
    elif letter:
        findings.append(_finding("ok", "disk", t(f"Modelle auf {where}.", f"Models on {where}.")))
    free = drive.get("free_gb")
    if free is not None and free < FREE_WARN_GB:
        findings.append(_finding("bad" if free < FREE_BAD_GB else "warn", "space", t(
            f"Auf {letter}: sind nur {free:.0f} GB frei. Ein Videomodell mit Startbild-Modell und Musik braucht 40 bis "
            "60 GB.",
            f"Only {free:.0f} GB are free on {letter}:. A video model with a start image model and music needs 40 to "
            "60 GB."), "folders"))
    return {
        "version": __version__,
        "os": _os(), "torch": torch, "comfyui": comfy_version,
        "gpu": {**prof, "driver": driver}, "cpu_mode": bool(mode), "engine": eff, "ram_gb": ram, "cpu": cpu,
        "models_drive": drive, "drives": sorted(drives.values(), key=lambda d: d["letter"]),
        "findings": findings,
    }


def _better_drive(drives: dict[str, dict[str, Any]], current: str) -> dict[str, Any] | None:
    """Ein internes SSD-Laufwerk mit mindestens 150 GB frei, NVMe vor SATA, dann nach freiem Platz."""
    cands = [d for d in drives.values()
             if d["letter"] != current and (d.get("bus") or "").upper() not in ("USB", "SD", "FILE BACKED VIRTUAL")
             and (d.get("media") or "").upper() != "HDD"
             and ((d.get("media") or "").upper() == "SSD" or (d.get("bus") or "").upper() == "NVME")
             and (d.get("free_gb") or 0) >= 150]
    cands.sort(key=lambda d: ((d.get("bus") or "").upper() != "NVME", -(d.get("free_gb") or 0)))
    return cands[0] if cands else None


# --------------------------------------------------------------------------------------------------- Planen

# Aufgaben: Art im Katalog und die Familien in der Reihenfolge der Vorliebe (die besten zuerst, dahinter die
# Vulkan-Fassungen); "with" = Aufgabe, zu der sie gehört (Startbilder zum Video)
# Aufgaben und die Familien dafür, die beste zuerst: catalog.PREFERRED
TASKS: dict[str, dict[str, Any]] = {
    task: {"kind": catalog.PURPOSE_KIND[task], "families": list(catalog.PREFERRED[task]),
           **({"with": "video"} if task == "start_images" else {})}
    for task in ("video", "start_images", "speaking", "image", "music", "sfx", "speech", "photo")}


def _title(task: str) -> str:
    return {"video": t("Video mit Ton", "Video with sound"),
            "start_images": t("Startbilder für Videos", "Start images for videos"),
            "speaking": t("Jemand im Video spricht eine Aufnahme", "Someone in the video speaks a recording"),
            "image": t("Bilder, Schrift im Bild", "Images, text in the image"),
            "music": t("Musik", "Music"), "sfx": t("Geräusche", "Sound effects"),
            "speech": t("Sprecherstimme", "Narrator voice"),
            "photo": t("Alte Fotos schärfen", "Sharpen old photos")}[task]


AUTO_TASKS = ("video", "start_images", "image", "music", "sfx", "speech")


def _skip(task: str, m: Any, fp4: bool, radeon: bool = True) -> bool:
    mid = m.id
    if "AMD Radeon" in m.name and not radeon:
        return True  # FP8- und bf16-Fassungen für Radeons: auf NVIDIA größer und langsamer als INT8 (seit 1.9.16)
    if "lightning" in mid or mid.endswith("-base") or "flux3-klein-base" in mid:
        return True
    if "nvfp4" in mid and not fp4:
        return True  # NVFP4 nur auf RTX 50 (FP4-Einheiten); auf Radeons und älteren Karten die falsche Fassung
    if m.content == "uncensored" or (not m.commercial_ok and not m.recommended):
        return True  # unzensierte und nur nicht-kommerzielle Modelle schlägt der Assistent nicht vor
    if task == "music" and ("small" in mid or "sfx" in mid):
        return True
    if task == "sfx" and "medium" in mid:
        return True
    if task == "photo" and "-3b-" in mid:
        return True
    return False


def plan() -> dict[str, Any]:
    """Je Aufgabe das Modell für diese Karte und die Alternativen (lauffähig, empfohlen zuerst), mit Größe, Lizenz und
    typischer Zeit (hardware.estimates)."""
    models = registry.list_models()
    est = hardware.estimates(models)
    prof = hardware.profile()
    fp4, radeon = prof.get("path") == "fp4", prof.get("vendor") != "nvidia"
    out: list[dict[str, Any]] = []
    for task, spec in TASKS.items():
        fams = spec["families"]
        cands = [m for m in models if m.kind == spec["kind"] and m.usable is not False and m.family in fams
                 and not _skip(task, m, fp4, radeon)]

        def rank(m: Any) -> tuple[Any, ...]:
            return registry.preference(m, task), not m.installed, m.size_gb or 0

        cands.sort(key=rank)
        if not cands:
            out.append({"task": task, "title": _title(task), "model": None,
                        "reason": t("Auf dieser Karte nicht verfügbar.", "Not available on this card.")})
            continue
        out.append({"task": task, "title": _title(task), "with": spec.get("with"),
                    "model": _model(cands[0], est), "alternatives": [_model(m, est) for m in cands[1:6]]})
    return {"tasks": out, "auto": list(AUTO_TASKS), "upgrades": _upgrades()}


def _upgrades() -> list[dict[str, Any]]:
    """Zusätze, die ein schon geladenes Modell deutlich besser machen (seit 1.9.15): zurzeit NVIDIAs Refiner samt
    Latent-Upscaler für MiniMax H3. Nur, wenn sie hier rechnen (tela oder ComfyUI ab 0.50) und die Lizenz des
    Modells bestätigt ist. MiniMax H3 selbst schlägt der Assistent nicht vor (Lizenz mit gesperrten Regionen)."""
    from . import minimax, tela

    out = []
    for entry in registry.all_entries():
        files = [f for f in entry.get("files") or [] if f.get("optional") == minimax.REFINE]
        if (not files or not registry.is_installed(entry) or entry.get("license", "") not in registry.get_licenses()
                or not tela.refine_here(entry)
                or not all(registry.file_relevant(f) for f in files)):
            continue
        ready = bool(tela.refine_files(entry))
        out.append({"id": entry["id"], "name": registry.display_name(entry), "ready": ready,
                    "size_gb": minimax.REFINE_GB, "title": t("MiniMax H3: Bestes Bild", "MiniMax H3: best picture"),
                    "text": t("NVIDIAs Refiner und Latent-Upscaler: zwei Durchgänge, 1920 × 1056",
                              "NVIDIA's refiner and a latent upscaler: two passes, 1920 × 1056")})
    return out


def _model(m: Any, est: dict[str, Any]) -> dict[str, Any]:
    missing = max(0.0, (m.size_gb or 0) - ((m.disk_gb or 0) if m.partially_installed else 0))
    return {"id": m.id, "name": m.name, "kind": m.kind, "family": m.family, "installed": bool(m.installed),
            "recommended": bool(m.recommended), "size_gb": m.size_gb, "missing_gb": round(0 if m.installed else missing, 2),
            "license": m.license, "commercial_ok": bool(m.commercial_ok),
            "gated": [r for r in (m.gated_repos or []) if (m.gated_access or {}).get(r) != "granted"],
            "gpu_note": m.gpu_note, "estimate": est.get(m.id)}


# --------------------------------------------------------------------------------------------------- Stand

def state() -> dict[str, Any]:
    try:
        saved = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    done = saved.get("version")
    if done:
        after = done != __version__
    else:
        # noch nie gelaufen: nach dem Update auf die erste Version mit Assistent (Modelle sind schon da) einmal öffnen;
        # beim allerersten Start ohne Modelle übernimmt das Willkommen
        after = any(registry.installed_models(k) for k in ("image", "video", "audio", "speech"))
    from . import card_change
    return {"current": __version__, "done_version": done, "mode": saved.get("mode") or "auto",
            "tasks": saved.get("tasks") or list(AUTO_TASKS), "after_update": after,
            # andere Grafikkarte als bei der Einrichtung (seit 1.9.15, card_change.status)
            "card": card_change.status()}


def save(mode: str | None, tasks: list[str] | None, later: bool = False) -> dict[str, Any]:
    """Assistent geschlossen oder abgeschlossen. later: „Später“ bei einer Karte, für die umzustellen wäre."""
    from . import card_change
    cur = state()
    card_change.acknowledge(later)
    card_change._save({"version": __version__, "mode": mode if mode in ("auto", "expert") else cur["mode"],
                       "tasks": [x for x in (tasks or cur["tasks"]) if x in TASKS], "at": int(time.time())})
    return state()
