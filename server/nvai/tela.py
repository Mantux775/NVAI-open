"""MiniMax H3 ueber tela (seit 1.9.11): ein C++20/CUDA-Programm ohne Python (sfumato-ai/tela), das MiniMax H3 (FL2VA,
Ref2VA) mit eigener Speicherplanung rechnet, statt ueber ComfyUI. Der Bildweg (H3-Image) ist vorbereitet, greift aber
erst mit einer Datei, die tela lesen kann (handles).

Lizenz BUSL-1.1 (ScrapeGraphAI Inc., d/b/a Sfumato AI) mit Zusatz: frei fuer private Nutzung und fuer Einzelpersonen
oder Firmen unter 1 Mio. US-$ „Total Finances“ (hoechster Wert aus Umsatz, eingesammeltem Kapital und Jahresbudget),
Einbau in ein eigenes Programm erlaubt, nicht als allgemeiner gehosteter Dienst; jede Fassung wird vier Jahre nach
ihrem Erscheinen Apache-2.0. NVAI-open liefert tela nicht mit: engine.install laedt das feste Release mit der SHA-256
von GitHub beim ersten MiniMax-Auftrag nach external/tela (wie sd.cpp), dazu ffmpeg und ffprobe (Gyan, GPL), die tela
fuer MP4 und Referenzvideos aufruft.

Rechenweg in <Daten>/engine.json, "minimax_engine": "auto" | "tela" | "comfyui". tela läuft auf NVIDIA RTX 30, 40 und 50
(Release-Programme für sm_86, sm_89, sm_120/121; RTX 20, A100 und Radeons nicht). Auto nimmt es auf RTX 30 und 40 und bei wenig
Arbeitsspeicher; auf RTX 50 rechnet seit 1.13.0 ComfyUI (prefers_comfy): Ab 0.50 hat es dieselben Beschleuniger und ist dort
gleich schnell. Was tela nicht kann, bleibt bei ComfyUI: Ripple, Veda, FastH3, H3-Tiny, NVFP4-Checkpoints auf Karten vor
Blackwell.

Ein Auftrag = ein Aufruf von `tela render` (kein dauerhafter Server: der hielte Grafikspeicher neben ComfyUI, und
`tela serve` haengt auf 16 GB, solange ein anderer Prozess Speicher haelt, tela #171). Vorher gibt ComfyUI den
Speicher frei (jobs._run_tela). tela schreibt verlustfrei (H.264, CRF 0, 4:4:4); video_tools.finish-tela macht daraus
wie der ComfyUI-Weg den Master (FFV1/MKV, Ton als Float-PCM) und das MP4 (CRF 12) mit gehobenem und begrenztem Ton.

„Bestes Bild“ (quality=refine, seit 1.9.15): zwei Aufrufe. Der erste rechnet Bewegung, Lippen und Ton in 1280 × 704 und
vergrößert das Latent um 1,5, der zweite zeichnet in 1920 × 1056 mit NVIDIAs Refiner feine Details nach (REFINE_WAYS). Das
Latent des ersten bleibt neben dem Clip (meta.latent, rund 28 MB je 5 s); daraus rechnet „Finalisieren“ (finalize.py) nur
den zweiten Durchgang neu, mit NVIDIAs vollen Stufen. In ComfyUI geht derselbe Ablauf seit 1.13.0 (minimax.build_refine); die
Latents liest jeder der beiden Wege vom anderen (drafts.for_tela, nvai_video.latent_from_file).
"""
from __future__ import annotations

import asyncio
import functools
import math
import os
import re
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from . import cleanup, config, gpu, lanes, remote, resume, workflows
from .i18n import t

VERSION = "0.6.3"
LICENSE = "BUSL-1.1 (Sfumato AI)"
LOG = config.DATA_DIR / "tela.log"
# Unsere Workflows -> tela-Fassung. FastH3 (eigene PDD-Köpfe, VSA) und H3-Tiny (eigener Lader) bleiben bei ComfyUI.
WORKFLOWS = {"minimax_h3": "fl2va", "minimax_h3_ref2va": "ref2va", "minimax_h3_image": "image"}
ENGINES = ("auto", "tela", "comfyui")
SPARSE = ("spark-attn", "sol-attn")  # beide Namen aus dem ComfyUI-Weg heißen hier Spark
# Release-Programme von tela: Fatbins fuer sm_86, sm_89 und sm_120 (CUDA-Binaerkompatibilitaet innerhalb der
# Hauptnummer: 8.6 bis 8.9 und 12.x). sm_75 ginge nur selbst gebaut, sm_80 (A100) unterstuetzt tela nicht.
CAPS = ((8.6, 9.0), (12.0, 13.0))
# Auto rechnet ab hier in ComfyUI statt mit tela (seit 1.13.0): ab ComfyUI 0.50 (Spark, Forecast Cache, INT8-Attention) auf RTX 50.
# Gemessen auf der RTX 5060 Ti, 5,2 s: „Bestes Bild“ 386 statt 395 s, ein Durchgang in 1920 × 1088 682 statt 752 s. RTX 30/40 bleiben
# bei tela: dort ungemessen, und ComfyUI #18121 meldet auf einer RTX 40 schwarze Bilder mit INT8-Modellen
COMFY_MIN, COMFY_AUTO_CAP = (0, 50), 12.0
NVFP4_MIN_CAP = 12.0  # NVFP4-Checkpoints rechnet tela nur auf Blackwell
SAMPLER, SHIFT = "res_multistep", "12/3"  # wie der ComfyUI-Weg (minimax._tail, Vorgabe des Modells)
IMAGE_DEFAULTS = {"steps": 6, "sampler": "euler", "shift": "3/3"}  # H3-Image wie ComfyUIs Vorlage (euler, 6 Schritte)
# LiteCa (tela: „10+ step un-distilled base schedules“ mit festem ODE-Sampler; bei lcm der Turbo-LoRAs ohnehin aus)
LITECA_MIN_STEPS = 10
LITECA_SAMPLERS = ("res_multistep", "euler", "dpmpp_2m", "piflow")
# Zweiter Durchgang mit NVIDIAs Refiner (Open-H3-Regenerate-2K). tela schneidet mit --denoise den Rauschplan ab, --knots
# nennt die Stufen darin (1 = Anfang des zweiten Durchgangs). „soft“ ist die Vorgabe (vom Nutzer im Vergleich gewählt, 2:21
# min je 5,2 s auf der RTX 5060 Ti): zwei Stufen bei wenig Rauschen, Lippen und Lider bewegen sich wie im ersten Durchgang.
# „full“ sind NVIDIAs Stufen (3:48 min): deutlich feiner gezeichnet, aber Mund und Lider stehen fast still, deshalb holt
# „Finalisieren“ sie aus dem Clip (lips_tool.py). Messwerte: docs/MINIMAX_QUALITY.md.
REFINE_WAYS: dict[str, dict[str, Any]] = {
    "soft": {"denoise": "0.6", "knots": "1.0,0.4,0.0", "strength": 0.8, "warmup": 0},
    "full": {"denoise": "0.909375", "knots": "1.0,0.857143,0.666667,0.0", "strength": 1.0},
}
REFINE_AREA = 1920 * 1056   # Fläche des Ergebnisses; der erste Durchgang rechnet zwei Drittel der Seiten
# Fortschritt: Ohne Terminal schreibt tela nichts je Schritt; mit --preview on zeichnet es seine Anzeige trotzdem (mit
# NO_COLOR als ASCII, ohne Vorschaubild, weil TELA_OFFLINE den kleinen Vorschau-Decoder nicht lädt) und nennt darin
# „step i/n“ (native/apps/tela/preview.cpp). Abtasten 2..90 %, danach Dekodieren.
_STEP = re.compile(r"\bstep[s]?\s*[:=]?\s*(\d+)\s*/\s*(\d+)", re.I)
_DECODE = re.compile(r"\b(decod|vae[_ ]dec)", re.I)
# Die Anzeige zeichnet ein Vorschaubild aus Halbblöcken und eine Ladeleiste und wiederholt sich mehrmals je Sekunde
# (rund 6 MB je Clip): ins Protokoll kommen nur die übrigen Zeilen und je Schritt eine
_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b_G[^\x1b]*\x1b\\|\x1b\][^\x07]*\x07")
_HUD = re.compile(r"[▀▄█▓▒░]")


def card_ok() -> bool:
    """Laeuft ein Release-Programm von tela auf der Bildkarte? Nur NVIDIA mit passender Rechenfaehigkeit."""
    if remote.active() or gpu.vendor() != "nvidia" or gpu.cpu_mode() is not None:
        return False  # tela rechnet nur auf diesem PC; auf einer Remote-GPU übernimmt ComfyUI
    cap = gpu.compute_cap("image") or 0.0
    return any(lo <= cap < hi for lo, hi in CAPS)


def choice() -> str:
    from . import engine
    value = str(engine.load().get("minimax_engine") or "auto")
    return value if value in ENGINES else "auto"


@functools.lru_cache(maxsize=4)
def _version_in(path: str, changed: int) -> tuple[int, ...]:
    from . import comfy
    return tuple(int(x) for x in re.findall(r"\d+", comfy.installed_version() or "")[:2])


def comfy_current() -> bool:
    """Hat das ComfyUI, das gerade rechnet, Spark und den Forecast Cache (ab 0.50)? Auf einem gemieteten Server zählt dessen
    Fassung laut seiner Einrichtung (remote_setup), sonst die dieses Rechners."""
    server = remote.active()
    if server:
        found = re.findall(r"\d+", str((server.get("setup") or {}).get("comfyui") or ""))
        return tuple(int(x) for x in found[:2]) >= COMFY_MIN
    path = config.COMFY_ROOT / "comfyui_version.py"
    try:
        return _version_in(str(path), path.stat().st_mtime_ns) >= COMFY_MIN
    except OSError:
        return False


def prefers_comfy() -> bool:
    """Rechnet Auto auf diesem Rechner in ComfyUI statt mit tela (COMFY_AUTO_CAP)? Zwei Durchgänge belegen dort 37 GB
    Arbeitsspeicher; mit weniger als REFINE_MIN_RAM_GB bleibt es bei tela, das ihn selbst einteilt."""
    from . import minimax
    ram = gpu.ram_gb()
    return ((gpu.compute_cap("image") or 0.0) >= COMFY_AUTO_CAP and (ram is None or ram >= minimax.REFINE_MIN_RAM_GB)
            and comfy_current())


def active() -> bool:
    """Rechnet MiniMax gerade mit tela? Nur auf passenden Karten: ausdrücklich gewählt oder bei Auto, wo tela der bessere Weg
    ist (prefers_comfy). Eine Wahl, die hier nicht läuft, gilt als Auto."""
    return card_ok() and (choice() == "tela" or (choice() == "auto" and not prefers_comfy()))


def comfy_refines() -> bool:
    """Rechnet ComfyUI hier „Bestes Bild“ (seit 1.13.0, minimax.build_refine)? Ab 0.50 auf NVIDIA-Karten, die Spark können. Auf
    einer Remote-GPU nicht: Dort fehlen die beiden Zusatzdateien."""
    return (not remote.active() and gpu.vendor() == "nvidia" and gpu.cpu_mode() is None
            and (gpu.compute_cap("image") or 0.0) >= 8.0 and comfy_current())


def _optional_file(entry: dict[str, Any], name: str) -> Path | None:
    """Optionale Datei `name` des Eintrags, wenn sie auf diesem Rechner gilt (registry.file_relevant) und da ist."""
    from . import registry
    for f in entry.get("files") or []:
        if f.get("optional") == name and registry.file_relevant(f):
            path = registry.file_path(f)
            return path if path.exists() else None
    return None


def nvfp4_file(entry: dict[str, Any]) -> Path | None:
    """Die nachkalibrierte NVFP4-Fassung von tela (minimax.TELA_NVFP4), wenn sie auf dieser Karte gilt (Blackwell) und
    da ist; sonst None."""
    from . import minimax
    return _optional_file(entry, minimax.TELA_NVFP4)


def int4_file(entry: dict[str, Any]) -> Path | None:
    """Die INT4-Fassung (W4A8) von tela (minimax.TELA_INT4, seit 1.9.12), wenn sie hier gilt (RTX 30/40 mit höchstens
    32 GB Arbeitsspeicher und weniger als 20 GB Grafikspeicher) und da ist; sonst None."""
    from . import minimax
    return _optional_file(entry, minimax.TELA_INT4)


def int4_note(entry: dict[str, Any]) -> str:
    """Kurzer Hinweis unter dem Modell (Modelle, gpu_note, seit 1.9.12): Wo die INT4-Fassung gilt und tela rechnet, sie
    aber fehlt, empfehlen; sonst leer. Ein neuer Download des Modells lädt sie ohnehin mit."""
    from . import minimax, registry
    f = next((f for f in entry.get("files") or [] if f.get("optional") == minimax.TELA_INT4), None)
    if (f is None or not active() or not registry.is_installed(entry) or not registry.file_relevant(f)
            or registry.file_path(f).exists()):
        return ""
    ram = round(gpu.ram_gb() or 32)
    return t(f"Bei {ram} GB Arbeitsspeicher empfohlen: die INT4-Fassung für tela (11,8 statt 21 GB), über "
             "„Zusätze laden“.",
             f"Recommended with {ram} GB of system memory: the INT4 version for tela (11.8 instead of 21 GB), via "
             "“Download extras”.")


def refine_files(entry: dict[str, Any]) -> list[Path]:
    """Refiner und Latent-Upscaler für „Bestes Bild“ (minimax.REFINE_FILES), wenn beide hier gelten und da sind; sonst
    leer. Reihenfolge wie im Katalog: LoRA, Upscaler."""
    from . import minimax, registry
    files = [f for f in entry.get("files") or [] if f.get("optional") == minimax.REFINE]
    if not files or not all(registry.file_relevant(f) for f in files):
        return []
    paths = [registry.file_path(f) for f in files]
    return paths if all(p.exists() for p in paths) else []


def refine_here(entry: dict[str, Any]) -> bool:
    """Rechnet hier ein Weg „Bestes Bild“ für diesen Eintrag, tela oder ComfyUI, sobald die Zusatzdateien da sind? Nur FL2VA
    (Text oder Startbild)."""
    return (WORKFLOWS.get(str(entry.get("workflow") or "")) == "fl2va"
            and (handles(entry, "video") or (not active() and comfy_refines())))


def refine_ok(entry: dict[str, Any]) -> bool:
    """Kann dieser Eintrag hier „Bestes Bild“ rechnen?"""
    return refine_here(entry) and bool(refine_files(entry))


def draft_ok(entry: dict[str, Any]) -> bool:
    """Geht „Bestes Bild“ hier als Entwurf (seit 1.10.0)? In ComfyUI immer. tela (tela_draft.py) braucht dafür die Bibliothek
    neben dem Programm; fehlt es noch ganz, kommt sie mit ihm (jobs._prepare_tela)."""
    return refine_ok(entry) and (not handles(entry, "video") or not exe().exists() or _library().exists())


def _library() -> Path:
    return exe().with_name("tela.dll")


def refine_note(entry: dict[str, Any]) -> str:
    """Kurzer Hinweis unter dem Modell (gpu_note, seit 1.9.15): die Dateien für „Bestes Bild“ empfehlen, solange sie
    fehlen; sonst leer."""
    from . import minimax, registry
    files = [f for f in entry.get("files") or [] if f.get("optional") == minimax.REFINE]
    if (not files or not refine_here(entry) or not registry.is_installed(entry) or refine_files(entry)
            or not all(registry.file_relevant(f) for f in files)):
        return ""
    gb = f"{minimax.REFINE_GB:g}"
    return t(f"Empfohlen für das beste Bild: NVIDIAs Refiner und der Latent-Upscaler ({gb.replace('.', ',')} GB), über "
             "„Zusätze laden“. Damit rechnet MiniMax in zwei Durchgängen in 1920 × 1056.",
             f"Recommended for the best picture: NVIDIA's refiner and the latent upscaler ({gb} GB), via “Download "
             "extras”. With them MiniMax computes in two passes at 1920 × 1056.")


def refine_sizes(width: int | None, height: int | None) -> tuple[tuple[int, int], tuple[int, int]]:
    """(erster Durchgang, Ergebnis) von „Bestes Bild“. Breite und Höhe geben nur das Seitenverhältnis vor: Der erste
    Durchgang liegt auf Vielfachen von 64 bei rund 0,9 MP (dem Format, auf das H3 trainiert ist), das Ergebnis ist das
    1,5-fache. 16:9 und 9:16 rechnen immer 1920 × 1056 bzw. 1056 × 1920 (so gemessen)."""
    w, h = max(1, int(width or 1920)), max(1, int(height or 1056))
    ratio = w / h
    if 1.69 <= max(ratio, 1 / ratio) <= 1.87:
        a, b = (20, 11) if ratio > 1 else (11, 20)
    else:
        best = None
        for i in range(4, 41):
            for j in range(4, 41):
                area = i * j * 96 * 96 / REFINE_AREA
                if 0.84 <= area <= 1.06:
                    score = abs(math.log(i / j / ratio)) + 0.15 * abs(math.log(area))
                    if best is None or score < best[0]:
                        best = (score, i, j)
        a, b = best[1:] if best else (20, 11)
    return (a * 64, b * 64), (a * 96, b * 96)


def _refine_checkpoint(entry: dict[str, Any]) -> Path:
    """Beide Durchgänge rechnen mit INT8, so ist der Weg gemessen; bei wenig Arbeitsspeicher (im Lauf waren 30 bis 35 GB
    belegt) oder ohne INT8-Datei mit der 4-Bit-Fassung der Karte (ungemessen)."""
    from . import minimax, sdcpp
    full = sdcpp.model_file(entry, "diffusion_models")
    ram = gpu.ram_gb()
    if full.exists() and (ram is None or ram >= minimax.REFINE_MIN_RAM_GB):
        return full
    return _checkpoint(entry)


def _checkpoint(entry: dict[str, Any]) -> Path:
    """Auf RTX 50 die NVFP4-Fassung von tela, wenn sie da ist (seit 1.9.11 empfohlen: 266 statt 306 s), auf RTX 30/40
    mit höchstens 32 GB Arbeitsspeicher seine INT4-Fassung (seit 1.9.12), sonst der INT8-Checkpoint des Eintrags."""
    from . import sdcpp
    return nvfp4_file(entry) or int4_file(entry) or sdcpp.model_file(entry, "diffusion_models")


def _foreign_lora(p: dict[str, Any]) -> bool:
    """Ist eine eigene LoRA dabei, die nicht im LoRA-Ordner liegt (own_models)? tela liest nur diesen, ComfyUI jeden."""
    from . import registry
    return any(f.get("local") for ref in p.get("loras") or [] for f in (registry.get_entry(ref["model_id"]) or {"files": []})["files"])


def handles(entry: dict[str, Any], kind: str, p: dict[str, Any] | None = None) -> bool:
    """Nimmt tela diesen Auftrag? MiniMax FL2VA und Ref2VA, wenn tela aktiv ist und der Auftrag nichts braucht, was tela
    fehlt; sonst rechnet ComfyUI wie bisher. H3-Image bleibt vorerst bei ComfyUI: tela 0.5.25 liest dessen
    ComfyUI-NVFP4-Datei nicht (siehe unten)."""
    if p and _foreign_lora(p):
        return False
    wf = WORKFLOWS.get(str(entry.get("workflow") or ""))
    if not wf or not active():
        return False
    if (kind == "image") != (wf == "image"):
        return False
    p = p or {}
    if p.get("ripple") or p.get("sparse_attention") == "veda" or p.get("resume_dir"):
        return False
    if wf == "fl2va":
        # Höchstens 8 Schritte ohne eigene Turbo-LoRA heißt: ComfyUIs eingebaute dazunehmen (minimax.build). tela kennt
        # sie nicht und rechnete bis 1.9.15 das volle Modell mit 8 Schritten, also ein unfertiges Bild
        from . import minimax
        turbo = minimax._turbo(entry, p)
        if not turbo and minimax._steps(turbo, p) <= minimax.TURBO_STEPS:
            return False
    ckpt = _checkpoint(entry)
    if "nvfp4" in ckpt.name.lower() and ckpt != nvfp4_file(entry):
        # ComfyUI-NVFP4-Dateien (H3-Image minimax_h3_image_pruned_nvfp4) lehnt tela ab: „unsupported ComfyUI NVFP4
        # checkpoint (… CUTLASS 128x4 swizzled scales …)“. Lesen kann es nur seine eigene NVFP4-Fassung
        # (minimax.TELA_NVFP4) und INT8.
        return False
    if "nvfp4" in ckpt.name.lower() and (gpu.compute_cap("image") or 0.0) < NVFP4_MIN_CAP:
        return False
    return True


# Zweite Karte (seit 1.16.0): Rechnet die Hauptkarte an einem Clip, nimmt sie den nächsten. tela kommt mit 8 GB Grafikspeicher
# aus (nach eigener Messung rund 2 % langsamer als mit 24 GB), weil es das Modell aus dem Arbeitsspeicher nachlädt. Davon
# bekommt es hier nur einen festen Teil, den Rest liest es von der SSD: Nebenan hält ComfyUI bis zu 37 GB.
SECOND_RAM_GB = 16
SECOND_COMMIT_GB = 26.0    # Arbeitsspeicher nach dieser Grenze, 8 GB Grafikspeicher (Windows sagt ihn mit zu), 2 GB Luft
SECOND_MAX_FRAMES = 129    # rund 5,4 s am Stück; längere könnte tela auf 8 GB in Fenster teilen (Sprünge)


def second_ok(entry: dict[str, Any], p: dict[str, Any]) -> bool:
    """Kann die zweite Karte diesen Clip ganz rechnen? In der zweiten Spur aufrufen (lanes.on_second)."""
    from . import engine
    return (handles(entry, "video", p) and int(p.get("frames") or 0) <= SECOND_MAX_FRAMES
            and engine.installed("tela") and engine.current("tela"))


def same_clip(entry: dict[str, Any], p: dict[str, Any]) -> bool:
    """Gäbe die zweite Karte zum selben Seed denselben Clip wie die Hauptkarte? Nur, wenn beide mit tela und derselben Datei rechnen:
    INT8 auf der RTX 4060 gab eine andere Szene als NVFP4 auf der 5060 Ti (31.12.2026: 21 dB, andere Jacke, anderer Steg)."""
    with lanes.on_second():
        there = _checkpoint(entry)
    return handles(entry, "video", p) and _checkpoint(entry) == there


def second_state() -> dict[str, Any] | None:
    """Für die Auswahl der zweiten Karte (GET /api/gpus, second.clips): Kann sie MiniMax-Clips rechnen, und fehlt tela dafür noch?
    Auf RTX 50 rechnet die Hauptkarte MiniMax in ComfyUI, tela käme dort nie von selbst. None, wo „Clips“ aus ist oder kein
    MiniMax-Modell liegt, das tela dort liest."""
    from . import engine, registry
    if gpu.second_card("clips") is None:
        return None
    with lanes.on_second():
        if not any(e.get("workflow") in WORKFLOWS and registry.is_installed(e) and handles(e, "video") for e in registry.all_entries()):
            return None
    return {"missing": engine.missing("tela")}


def _second_args() -> list[str]:
    """Zusätzliche Angaben in der zweiten Spur: fester Anteil am Arbeitsspeicher, der Rest liegt neben den Daten."""
    if not lanes.second.get():
        return []
    spill = config.DATA_DIR / "tela" / "spill"
    spill.mkdir(parents=True, exist_ok=True)
    return ["--ram-budget", f"{SECOND_RAM_GB}gb", "--spill-dir", str(spill)]


def exe() -> Path:
    from . import engine
    return engine.exe("tela")


def _input(name: str | None, tmp: Path, alias: str) -> str:
    """Datei, die jobs.py fuer ComfyUI in dessen input/ gelegt hat (Startbild, Endbild, Referenzen, Vorlagenvideo), als
    Kopie mit einfachem Namen im Arbeitsordner; tela bekommt den relativen Pfad (./ref0.png). Ein Windows-Pfad mit
    „C:“ kollidierte mit den Doppelpunkt-Angaben von --ref (Datei:Groesse)."""
    path = config.COMFY_ROOT / "input" / str(name)
    if not name or not path.exists():
        raise RuntimeError(t(f"Eingabedatei fehlt: {path}", f"Input file missing: {path}"))
    target = tmp / f"{alias}{path.suffix.lower()}"
    target.unlink(missing_ok=True)
    try:
        os.link(path, target)
    except OSError:
        shutil.copyfile(path, target)
    return "./" + target.name


def _lora_args(p: dict[str, Any], entry: dict[str, Any], four_bit: bool,
               turbo: bool = True) -> tuple[list[str], list[dict[str, Any]]]:
    """LoRAs des Auftrags als --lora Datei:Stärke:Modus; auf INT8 eingefaltet (fold, 0 ms je Schritt), auf
    4-Bit-Checkpoints als Zweig (branch), wie tela es verlangt. turbo=False lässt die Turbo-LoRAs weg (zweiter
    Durchgang: der Refiner hat seine eigenen Stufen)."""
    from . import jobs, registry
    files = jobs._resolve_loras(p, entry)
    if not turbo:
        files = [lo for lo in files
                 if not ((registry.get_entry(lo["model_id"]) or {}).get("features") or {}).get("turbo")]
    out: list[str] = ["--lora", "none"]
    for lo in files:
        # Bloßer Dateiname: tela sucht ihn in COMFYUI_MODELS/loras; ein Windows-Pfad mit „C:“ kollidierte mit den
        # Doppelpunkten der Angabe
        out += ["--lora", f"{Path(lo['file']).name}:{float(lo['strength']):g}:{'branch' if four_bit else 'fold'}"]
    return out, files


def _schedule(entry: dict[str, Any], p: dict[str, Any], wf: str) -> tuple[list[str], dict[str, Any]]:
    """Schritte, Sampler, Shift und feste Stufen wie im ComfyUI-Weg (minimax._turbo/_steps/_tail)."""
    from . import minimax
    if wf == "image":
        steps = int(p.get("steps") or IMAGE_DEFAULTS["steps"])
        return (["--steps", str(steps), "--sampler", str(p.get("sampler") or IMAGE_DEFAULTS["sampler"]),
                 "--shift", IMAGE_DEFAULTS["shift"], "--cfg", f"{float(p.get('cfg') or 1.0):g}"],
                {"steps": steps})
    turbo = minimax._turbo(entry, p)
    steps = minimax._steps(turbo, p)
    args = ["--cfg", "1.0", "--sampler", str(turbo.get("sampler") or SAMPLER)]
    if turbo.get("sigmas"):
        knots = ",".join(s.strip() for s in str(turbo["sigmas"]).split(","))
        args += ["--knots", knots]
        steps = len(knots.split(",")) - 1
    else:
        args += ["--steps", str(steps)]
    shift = turbo.get("shift")
    args += ["--shift", f"{shift[0]:g}/{shift[1]:g}" if shift else SHIFT]
    return args, {"steps": steps}


def render_args(entry: dict[str, Any], p: dict[str, Any], out: Path, tmp: Path,
                upscale_to: tuple[int, int] | None = None) -> tuple[list[str], dict[str, Any]]:
    """Befehlszeile fuer `tela render` aus den Auftragsparametern (nach jobs._video bzw. _image vorbereitet).
    upscale_to: erster Durchgang von „Bestes Bild“, schreibt das auf diese Größe gehobene Latent statt eines Videos."""
    wf = WORKFLOWS[str(entry["workflow"])]
    if wf != "image":
        from . import minimax
        minimax.check(entry, p)
    ckpt = _refine_checkpoint(entry) if upscale_to else _checkpoint(entry)
    four_bit = any(k in ckpt.name.lower() for k in ("nvfp4", "int4"))
    prompt_file = tmp / "prompt.txt"
    prompt_file.write_text(str(p.get("prompt") or ""), encoding="utf-8")
    seed = workflows._seed(p)
    args = [str(exe()), "render", "--checkpoint", ckpt.name, "--prompt", "@" + prompt_file.name,
            "--seed", str(seed), "--preview", "on", "--metadata", "none", "--device", str(gpu.device_for("image"))]
    sched, meta = _schedule(entry, p, wf)
    args += sched
    if "nvfp4" in ckpt.name.lower() and wf != "image":
        args += ["--quant", "dit=nvfp4"]  # gemessen schneller als nvfp4a8 (266 statt 343 s)
    elif "int4" in ckpt.name.lower():
        args += ["--quant", "dit=w4a8"]  # tela-Vorgabe für seine INT4-Fassung, hier ausdrücklich
    meta["dit"] = "nvfp4" if "nvfp4" in ckpt.name.lower() else "w4a8" if "int4" in ckpt.name.lower() else "int8"
    lora_args, loras = _lora_args(p, entry, four_bit)
    args += lora_args
    if wf == "image":
        width = max(256, int(p.get("width") or 2048) // 32 * 32)
        height = max(256, int(p.get("height") or 2048) // 32 * 32)
        args += ["--frames", "1", "--size", f"{width}x{height}", "--image-vae", "auto"]
        for i, name in enumerate(p.get("reference_images") or []):
            args += ["--ref", _input(name, tmp, f"ref{i}")]
    else:
        from . import minimax
        width = max(256, int(p.get("width") or minimax.BEST_SIZE[0]) // 32 * 32)
        height = max(256, int(p.get("height") or minimax.BEST_SIZE[1]) // 32 * 32)
        frames = workflows.normalize_frames(int(p.get("frames") or minimax.DEFAULT_FRAMES), str(entry["workflow"]))
        # Beschleuniger der Vorwahl (sparse_attention, step_cache): Spark und, bei mindestens 10 Schritten
        # mit einem festen ODE-Sampler, der Schritt-Cache LiteCa. Gemessen auf einer RTX 5060 Ti: 308 statt 437 s
        # (Spark allein), PSNR 33,5 dB / SSIM 0,965 gegen Spark allein. Ohne Beschleuniger rechnet tela dicht.
        accel = p.get("sparse_attention") in SPARSE
        args += ["--size", f"{width}x{height}", "--frames", str(frames), "--audio", "generate",
                 "--spark", "on" if accel else "off"]
        if upscale_to:
            args += ["--latent-upscaler", f"{refine_files(entry)[1].name}:size={upscale_to[0]}x{upscale_to[1]}",
                     "--decode=off"]
        else:
            args += ["--crf", "0", "--pix-fmt", "yuv444p"]
        meta["step_cache"] = None
        if accel and p.get("step_cache") is not False and meta["steps"] >= LITECA_MIN_STEPS and args[args.index("--sampler") + 1] in LITECA_SAMPLERS:
            args += ["--step-cache", "liteca"]
            meta["step_cache"] = "liteca"
        if wf == "fl2va":
            if p.get("start_image"):
                args += ["--first-frame", _input(p["start_image"], tmp, "first")]
            if p.get("end_image"):
                args += ["--last-frame", _input(p["end_image"], tmp, "last")]
        else:
            size = minimax._turbo(entry, p).get("ref_image_size") or minimax.REF_IMAGE_SIZE
            for i, name in enumerate(p.get("reference_images") or []):
                args += ["--ref", f"{_input(name, tmp, f'ref{i}')}:{size}"]
            if p.get("guide_video"):
                scale = float(p.get("guide_scale") or minimax.GUIDE_SCALE)
                gw, gh = (p.get("guide_size") or [0, 0])[:2]
                spec = _input(p["guide_video"], tmp, "guide")
                if scale < 1.0 and gw and gh:
                    spec += f":{gw * gh * scale * scale / 1e6:.3f}mp"
                args += ["--ref", spec]
        meta.update({"frames": frames, "spark": accel})
    args += ["-o", str(out), *_second_args()]
    meta.update({"engine": "tela", "engine_version": VERSION, "seed": seed, "width": width, "height": height})
    if loras:
        meta["loras"] = [{"model_id": lo["model_id"], "strength": lo["strength"]} for lo in loras]
    return args, meta


def refine_args(entry: dict[str, Any], p: dict[str, Any], canvas: Path, out: Path, tmp: Path, way: str,
                size: tuple[int, int], frames: int, seed: int) -> tuple[list[str], dict[str, Any]]:
    """Befehlszeile des zweiten Durchgangs (REFINE_WAYS): gleiches Startbild, gleicher Prompt und Seed, das Latent des
    ersten als Vorlage. Der Ton bleibt der des ersten Durchgangs (--audio forced: nur dekodiert, nicht neu gerechnet)."""
    w = REFINE_WAYS[way]
    ckpt = _refine_checkpoint(entry)
    four_bit = any(k in ckpt.name.lower() for k in ("nvfp4", "int4"))
    dit = "nvfp4" if "nvfp4" in ckpt.name.lower() else "w4a8" if "int4" in ckpt.name.lower() else "int8"
    (tmp / "prompt.txt").write_text(str(p.get("prompt") or ""), encoding="utf-8")
    accel = p.get("sparse_attention") in SPARSE
    mode = "branch" if four_bit else "fold"
    args = [str(exe()), "render", "--checkpoint", ckpt.name, "--quant", f"dit={dit}", "--prompt", "@prompt.txt",
            "--seed", str(seed), "--preview", "on", "--metadata", "none", "--device", str(gpu.device_for("image")),
            "--cfg", "1.0", "--shift", SHIFT, "--sampler", "euler", "--denoise", w["denoise"], "--knots", w["knots"],
            "--spark", "on" if accel else "off"]
    if accel and "warmup" in w:
        args += ["--spark-warmup", str(w["warmup"])]
    own, loras = _lora_args(p, entry, four_bit, turbo=False)
    args += own + ["--lora", f"{refine_files(entry)[0].name}:{w['strength']:g}:{mode}"]
    if p.get("start_image"):
        args += ["--first-frame", _input(p["start_image"], tmp, "first")]
    if p.get("end_image"):
        args += ["--last-frame", _input(p["end_image"], tmp, "last")]
    args += ["--size", f"{size[0]}x{size[1]}", "--frames", str(frames), "--canvas", str(canvas), "--audio", "forced",
             "--crf", "0", "--pix-fmt", "yuv444p", "-o", str(out), *_second_args()]
    return args, {"way": way, "steps": len(w["knots"].split(",")) - 1, "strength": w["strength"], "dit": dit}


def _env() -> dict[str, str]:
    """Modelle aus dem NVAI-Modellordner (nur lesend), Schreibziel und Zwischenspeicher im Datenordner, nichts aus dem
    Netz, ffmpeg aus external/tela."""
    from . import engine
    home = config.DATA_DIR / "tela"
    (home / "models").mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "TELA_MODELS": str(home / "models"), "COMFYUI_MODELS": str(config.COMFY_MODEL_DIR),
           "HF_HUB_CACHE": "off", "HF_HOME": "off", "TELA_OFFLINE": "1",
           "TELA_CACHE": str(home / ("cache-second" if lanes.second.get() else "cache")),  # zwei Programme, zwei Ordner
           "NO_COLOR": "1", "TELA_OVERWRITE": "1", "CUDA_DEVICE_ORDER": "PCI_BUS_ID"}
    for tool in ("ffmpeg", "ffprobe"):
        path = engine.ffmpeg_tool(tool)
        if path is not None:
            env[f"TELA_{tool.upper()}"] = str(path)
    return env


async def _run(args: list[str], cwd: Path, on_progress: Callable[[float, str], None], label: str,
               cleanup: Callable[[], None]) -> tuple[int, list[str], dict[str, Any]]:
    """tela ausfuehren, Schritte als Fortschritt melden (2..90 %), Protokoll nach <Daten>/tela.log; Abbrechen beendet
    den Prozess. Gibt Rueckgabewert, letzte Zeilen und gelesene Angaben (Zeiten, Speicherplan) zurueck."""
    t0 = time.monotonic()
    info: dict[str, Any] = {}
    with LOG.open("a", encoding="utf-8", errors="replace") as log:
        shown = args[1:]
        log.write(f"\n{'=' * 60}\nStart {time.strftime('%Y-%m-%d %H:%M:%S')} tela {VERSION}\nArgs: {' '.join(shown)}\n")
        log.flush()
        proc = await asyncio.create_subprocess_exec(
            *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, cwd=str(cwd),
            env=_env(), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        tail: list[str] = []
        buf = b""
        sampled = False
        last_step = (0, 0)
        try:
            assert proc.stdout is not None
            while True:
                chunk = await proc.stdout.read(4096)
                buf += chunk
                # Zeilen an \r, \n und am Ende der Anzeige (Cursor wieder sichtbar, ESC[?25h): tela schreibt eine
                # Fehlermeldung ohne Umbruch direkt hinter die letzte Anzeigezeile mit ihren Blockzeichen, der
                # Anzeige-Filter verwarf sie mit („tela stopped. Last lines:“ ohne Zeilen, gesehen an H3-Image mit
                # ComfyUI-NVFP4). Am Ende kommt auch die letzte Zeile ohne Umbruch dran.
                parts = re.split(rb"[\r\n]|\x1b\[\?25h", buf)
                buf = parts.pop() if chunk else b""
                for raw in parts:
                    line = _ANSI.sub("", raw.decode("utf-8", "replace")).strip()
                    if not line:
                        continue
                    m = _STEP.search(line)
                    if m and int(m.group(2)) > 0:
                        step = (int(m.group(1)), int(m.group(2)))
                        if step != last_step:
                            last_step = step
                            sampled = True
                            log.write(f"step {step[0]}/{step[1]} nach {time.monotonic() - t0:.1f} s\n")
                            # „step i/n“ nennt den laufenden Schritt (1-basiert): fertig sind i - 1
                            on_progress(0.9 * min(1.0, (step[0] - 1) / step[1]), label)
                        continue
                    if _HUD.search(line):
                        continue
                    log.write(line + "\n")
                    tail = (tail + [line])[-14:]
                    _collect(line, info)
                    if sampled and _DECODE.search(line):
                        on_progress(0.92, t("dekodiert (tela)", "decoding (tela)"))
                if not chunk:
                    break
            rc = await proc.wait()
        except asyncio.CancelledError:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
            cleanup()
            log.write(f"abgebrochen nach {time.monotonic() - t0:.1f} s\n")
            raise
        log.write(f"Ende rc={rc} nach {time.monotonic() - t0:.1f} s\n")
    if last_step[1]:
        info["tela_steps_total"] = last_step[1]  # Schritte aller Fenster zusammen (20 je Fenster bei 20 Schritten)
    return rc, tail, info


def _collect(line: str, info: dict[str, Any]) -> None:
    """Angaben aus dem Protokoll: Zeiten der Zusammenfassung und der Speicherplan (fuer meta und Problemberichte)."""
    m = re.search(r"render\b.*?([\d.]+)\s*s\s*\(DiT\s*([\d.]+).*?encode\s*([\d.]+).*?decode\s*([\d.]+)", line)
    if m:
        info.update({"tela_total_s": float(m.group(1)), "tela_dit_s": float(m.group(2)),
                     "tela_encode_s": float(m.group(3)), "tela_decode_s": float(m.group(4))})
    m = re.search(r"resident=(\d+)/(\d+)", line)
    if m:
        info["tela_resident"] = f"{m.group(1)}/{m.group(2)}"


async def _finish(*argv: str) -> dict[str, Any]:
    """video_tools.py finish-tela im ComfyUI-venv (PyAV); lange 1080p-Clips brauchen mehr als die 120 s von
    sdcpp._tool. Bricht der Auftrag ab, endet auch das Speichern (seit 1.9.16)."""
    import json
    from . import comfy
    script = Path(__file__).with_name("video_tools.py")
    proc = await asyncio.create_subprocess_exec(
        str(comfy.comfy_python()), "-I", str(script), "finish-tela", *argv, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out, err = await cleanup.communicate(proc, 1800)
    if proc.returncode != 0:
        raise RuntimeError((err or out).decode("utf-8", "replace").strip()[-600:])
    return json.loads(out.decode("utf-8", "replace").strip().splitlines()[-1])


def _part(on_progress: Callable[[float, str], None], start: float, end: float) -> Callable[[float, str], None]:
    """Fortschritt eines Teilschritts auf den Bereich start..end des Auftrags umrechnen."""
    return lambda frac, stage: on_progress(start + (end - start) * min(1.0, max(0.0, frac)), stage)


async def _run_refine(entry: dict[str, Any], p: dict[str, Any],
                      on_progress: Callable[[float, str], None]) -> tuple[list[Path], list[Path], dict[str, Any]]:
    """„Bestes Bild“ (quality=refine): erster Durchgang bis zum vergrößerten Latent, zweiter mit NVIDIAs Refiner in den
    sanften Stufen. Das Latent bleibt neben dem Clip (meta.latent).

    Entwurf (seit 1.10.0, drafts.py): mit p.draft nur der erste Durchgang, dazu eine Vorschau aus seinem Latent; mit
    p.stage_latent nur der zweite, ab dem Latent des Entwurfs. Zusammen derselbe Clip wie in einem Zug.

    Seit 1.12.4 bleibt der erste Durchgang bei einem Abbruch im zweiten erhalten (p.keep_stage = Ordner des Auftrags,
    resume.py): „Fortsetzen“ rechnet dann nur noch den zweiten. Anlass: Der zweite brach nach 6 min beim Dekodieren ab,
    weil Windows keinen Arbeitsspeicher mehr zusagte, und die ganze Rechnung war weg."""
    t0 = time.monotonic()
    small, final = refine_sizes(p.get("width"), p.get("height"))
    draft, ready = bool(p.get("draft")), p.get("stage_latent")
    keep, tag, again = None if draft or ready else p.get("keep_stage"), "", False
    stem = f"{uuid.uuid4().hex[:12]}_nvai_video_tela"
    out, master = config.ASSET_DIR / f"{stem}.mp4", _master_file(stem, p)
    latent = config.ASSET_DIR / f"{stem}_latent.safetensors"
    way: dict[str, Any] = {}
    with tempfile.TemporaryDirectory(prefix="nvai-tela-") as tmp:
        first, raw = Path(tmp) / "pass1.safetensors", Path(tmp) / ("preview.mkv" if draft else "raw.mp4")
        args, meta = await asyncio.to_thread(render_args, entry, {**p, "width": small[0], "height": small[1]}, first,
                                             Path(tmp), final)
        if keep:
            tag = resume.tag(entry["id"], p, "m1", seed=meta["seed"], small=list(small), final=list(final), engine=VERSION,
                             file=_checkpoint(entry).name)
            ready = resume.saved({"resume_dir": keep}, "m1", tag)
            again = bool(ready)
        t1 = time.monotonic()
        if ready:
            from . import drafts
            await asyncio.to_thread(drafts.for_tela, Path(ready), first)  # auch die erste Stufe aus ComfyUI
        else:
            if draft:
                from . import comfy
                args = [str(comfy.comfy_python()), "-I", str(Path(__file__).with_name("tela_draft.py")), str(_library()),
                        str(raw), *args[1:]]
            rc, tail, info = await _run(args, Path(tmp), _part(on_progress, 0.0, 0.96 if draft else 0.64),
                                        t("Entwurf: Bewegung und Ton (tela)", "draft: motion and sound (tela)") if draft else
                                        t("Durchgang 1 von 2: Bewegung (tela)", "pass 1 of 2: motion (tela)"), lambda: None)
            if rc != 0 or not first.exists() or first.stat().st_size == 0:
                raise _failed(tail)
            meta.update(info)
            if info.get("tela_steps_total") and meta.get("steps"):
                meta["tela_windows"] = max(1, round(int(info["tela_steps_total"]) / int(meta["steps"])))
            if tag:
                await asyncio.to_thread(resume.keep_file, keep, "m1", first, tag, "1/2")
        t2 = time.monotonic()
        if not draft:
            args, way = await asyncio.to_thread(refine_args, entry, p, first, raw, Path(tmp), "soft", final, meta["frames"],
                                                meta["seed"])
            rc, tail, info = await _run(args, Path(tmp), _part(on_progress, 0.0 if ready else 0.64, 0.96),
                                        t("ab dem gesicherten ersten Durchgang: Details (tela)",
                                          "from the saved first pass: detail (tela)") if again else
                                        t("ab dem Entwurf: Details (tela)", "from the draft: detail (tela)") if ready else
                                        t("Durchgang 2 von 2: Details (tela)", "pass 2 of 2: detail (tela)"), lambda: None)
        if rc != 0 or not raw.exists() or raw.stat().st_size == 0:
            raise _failed(tail)
        t3 = time.monotonic()
        on_progress(0.97, t("speichert das Video", "saving the video"))
        fin = await save_video(raw, out, master, crf=p.get("crf"))
        kept: str | None = latent.name
        try:
            await asyncio.to_thread(shutil.move, str(first), str(cleanup.expect(latent)))
        except OSError as exc:  # kein Platz mehr: Der Clip ist fertig, nur „Finalisieren“ geht mit ihm nicht
            kept = None
            with LOG.open("a", encoding="utf-8", errors="replace") as log:
                log.write(f"latent not kept: {exc}\n")
            latent.unlink(missing_ok=True)
    times = {**({} if ready else {"pass1_s": round(t2 - t1, 1)}), **({} if draft else {"pass2_s": round(t3 - t2, 1)}),
             **({"pass2_dit_s": info["tela_dit_s"]} if not draft and info.get("tela_dit_s") else {})}
    meta.update({"width": final[0], "height": final[1], "quality": "draft" if draft else "refine",
                 **({"latent": kept} if kept else {}), "refine": {**way, "draft": list(small), **times},
                 **fin, "engine_s": round(time.monotonic() - t0, 1)})
    return [out], [master] if master is not None and master.exists() else [], meta


def _master_file(stem: str, p: dict[str, Any]) -> Path | None:
    """Datei für die verlustfreie Kopie; None, wenn der Auftrag keine will (Schalter „Verlustfreie Kopie für den Schnitt“;
    bis 1.9.15 schrieb tela sie trotzdem, rund 32 MB je Sekunde)."""
    return config.ASSET_DIR / f"{stem}_master.mkv" if p.get("master", True) else None


async def finalize(entry: dict[str, Any], p: dict[str, Any], canvas: Path, clip: Path, lips: bool,
                   on_progress: Callable[[float, str], None]) -> tuple[list[Path], list[Path], dict[str, Any]]:
    """„Finalisieren“ (finalize.py): zweiter Durchgang aus dem behaltenen Latent `canvas` mit NVIDIAs vollen Stufen, danach
    Mund und Augen aus dem Clip selbst (`clip`, seine verlustfreie Kopie). p: prompt, seed, frames, width, height,
    start_image, end_image, loras, sparse_attention des Clips."""
    t0 = time.monotonic()
    size = (int(p["width"]), int(p["height"]))
    stem = f"{uuid.uuid4().hex[:12]}_nvai_video_tela"
    out, master = config.ASSET_DIR / f"{stem}.mp4", config.ASSET_DIR / f"{stem}_master.mkv"
    share = 0.84 if lips else 0.96
    with tempfile.TemporaryDirectory(prefix="nvai-tela-") as tmp:
        from . import drafts
        raw, first = Path(tmp) / "raw.mp4", Path(tmp) / "pass1.safetensors"
        await asyncio.to_thread(drafts.for_tela, canvas, first)
        args, way = await asyncio.to_thread(refine_args, entry, p, first, raw, Path(tmp), "full", size, int(p["frames"]),
                                            int(p["seed"]))
        rc, tail, info = await _run(args, Path(tmp), _part(on_progress, 0.0, share),
                                    t("finalisiert (tela)", "finalizing (tela)"), lambda: None)
        if rc != 0 or not raw.exists() or raw.stat().st_size == 0:
            raise _failed(tail)
        t1 = time.monotonic()
        src, face = raw, {"faces": 0}
        if lips:
            merged = Path(tmp) / "lips.mkv"
            face = await _lips(raw, clip, merged, _part(on_progress, share, 0.96))
            if merged.exists() and face.get("faces"):
                src = merged
        t2 = time.monotonic()
        on_progress(0.97, t("speichert (Master und MP4)", "saving (master and MP4)"))
        fin = await save_video(src, out, master)
    meta = {**info, "engine": "tela", "engine_version": VERSION, "seed": int(p["seed"]), "steps": way["steps"], "cfg": 1.0,
            "width": size[0], "height": size[1], "frames": int(p["frames"]), "quality": "refine",
            "refine": {**way, "pass2_s": round(t1 - t0, 1), "lips": bool(src is not raw), "lips_s": round(t2 - t1, 1),
                       **{k: face[k] for k in ("faces", "eyes_px", "lips_error") if face.get(k)}},
            **fin, "engine_s": round(time.monotonic() - t0, 1)}
    return [out], [master] if master.exists() else [], meta


async def _lips(new: Path, clip: Path, out: Path, on_progress: Callable[[float, str], None]) -> dict[str, Any]:
    """lips_tool.py im ComfyUI-venv (OpenCV, PyAV). Scheitert es, bleibt der neue Durchgang, wie er ist: Er hat Minuten
    gekostet; der Grund steht in meta.refine.lips_error."""
    import json
    from .face_fix import _opencv_python
    label = t("Lippen und Augen aus dem Clip", "lips and eyes from the clip")
    on_progress(0.0, label)
    proc = None
    try:
        py = await asyncio.to_thread(_opencv_python)
        proc = await asyncio.create_subprocess_exec(
            str(py), "-I", str(Path(__file__).with_name("lips_tool.py")), str(new), str(clip), str(out),
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        last: list[str] = []
        assert proc.stdout is not None
        async for raw_line in proc.stdout:
            line = raw_line.decode("utf-8", "replace").strip()
            if line.startswith("P "):
                on_progress(float(line[2:]), label)
            elif line:
                last = (last + [line])[-6:]
        if await proc.wait() != 0:
            raise RuntimeError(" | ".join(last)[-400:])
        return json.loads(last[-1])
    except asyncio.CancelledError:
        if proc is not None and proc.returncode is None:
            proc.kill()
            await proc.wait()
        raise
    except Exception as exc:  # noqa: BLE001 - siehe oben
        with LOG.open("a", encoding="utf-8", errors="replace") as log:
            log.write(f"lips_tool: {exc}\n")
        out.unlink(missing_ok=True)
        return {"faces": 0, "lips_error": str(exc)[:300]}


async def save_video(raw: Path, out: Path, master: Path | None, fps: float | None = None,
                     log_file: Path | None = None, crf: float | None = None) -> dict[str, Any]:
    """Rohausgabe zu MP4 und Master (finish-tela; auch sdcpp.run_video); gibt die Angaben zum Ton für meta zurück. Lässt
    sich der Clip nicht speichern, bleibt die Rohausgabe liegen, und die Meldung nennt den Ort: Die Rechnung hat Minuten
    gekostet (seit 1.9.16 auch bei tela, vorher nur bei stable-diffusion.cpp)."""
    cleanup.expect(out)
    if master is not None:
        cleanup.expect(master)
    try:
        fin = await _finish(str(raw), str(out), str(master or ""), str(workflows.VIDEO_CRF if crf is None else crf),
                            str(workflows.VIDEO_AUDIO_CEILING_DB), str(workflows.VIDEO_AUDIO_MIN_LUFS),
                            str(workflows.VIDEO_AUDIO_MAX_LIFT_DB), *([f"{fps:g}"] if fps else []))
    except Exception as exc:  # noqa: BLE001 - siehe oben; ein Abbruch ist kein Exception und geht durch
        with (log_file or LOG).open("a", encoding="utf-8", errors="replace") as log:
            log.write(f"NVAI: saving failed: {str(exc)[-600:]}\n")
        why = (str(exc).strip().splitlines() or [type(exc).__name__])[-1][:300]
        try:
            kept = await asyncio.to_thread(cleanup.keep_raw, raw, out.stem)
        except OSError as gone:
            raise RuntimeError(t(f"Das Video ist gerechnet, ließ sich aber nicht speichern: {why} ({gone})",
                                 f"The video is computed but could not be saved: {why} ({gone})")) from exc
        raise RuntimeError(t(f"Das Video ist gerechnet, ließ sich aber nicht speichern: {why}\nBilder und Ton liegen "
                             f"unbearbeitet hier: {kept}",
                             f"The video is computed but could not be saved: {why}\nPictures and sound are kept "
                             f"unprocessed here: {kept}")) from exc
    meta = {"audio_peak_db": fin.get("peak_db")}
    if fin.get("lift_db"):
        meta.update({"audio_lift_db": fin["lift_db"], "audio_lufs": fin.get("lufs")})
    return meta


def _failed(tail: list[str]) -> RuntimeError:
    from . import failure
    return failure.stopped("tela", tail)


async def run(entry: dict[str, Any], p: dict[str, Any],
              on_progress: Callable[[float, str], None]) -> tuple[list[Path], list[Path], dict[str, Any]]:
    """Rechnet einen MiniMax-Auftrag mit tela. Video: MP4 (CRF 12) plus verlustfreier Master; Bild: PNG je Seed.
    Rückgabe (Dateien, Master, meta)."""
    config.ensure_dirs()
    wf = WORKFLOWS[str(entry["workflow"])]
    label = t("generiert (tela)", "generating (tela)")
    t0 = time.monotonic()
    if wf == "image":
        files: list[Path] = []
        meta: dict[str, Any] = {}
        count = max(1, min(8, int(p.get("batch_size") or 1)))
        base_seed = workflows._seed(p)
        for k in range(count):
            out = cleanup.expect(config.ASSET_DIR / f"{uuid.uuid4().hex[:12]}_nvai_tela.png")
            with tempfile.TemporaryDirectory(prefix="nvai-tela-") as tmp:
                args, meta = await asyncio.to_thread(render_args, entry, {**p, "seed": base_seed + k}, out, Path(tmp))

                def part(frac: float, stage: str, k: int = k) -> None:
                    on_progress((k + frac) / count, stage)
                rc, tail, info = await _run(args, Path(tmp), part, label, lambda: out.unlink(missing_ok=True))
            if rc != 0 or not out.exists() or out.stat().st_size == 0:
                out.unlink(missing_ok=True)
                for f in files:
                    f.unlink(missing_ok=True)
                raise _failed(tail)
            files.append(out)
            meta.update(info)
        meta.update({"seed": base_seed, "engine_s": round(time.monotonic() - t0, 1)})
        return files, [], meta
    if p.get("quality") == "refine" and refine_ok(entry):
        return await _run_refine(entry, p, on_progress)
    stem = f"{uuid.uuid4().hex[:12]}_nvai_video_tela"
    out, master = config.ASSET_DIR / f"{stem}.mp4", _master_file(stem, p)
    with tempfile.TemporaryDirectory(prefix="nvai-tela-") as tmp:
        raw = Path(tmp) / "raw.mp4"
        args, meta = await asyncio.to_thread(render_args, entry, p, raw, Path(tmp))
        rc, tail, info = await _run(args, Path(tmp), on_progress, label, lambda: raw.unlink(missing_ok=True))
        if rc != 0 or not raw.exists() or raw.stat().st_size == 0:
            raise _failed(tail)
        meta.update(info)
        if info.get("tela_steps_total") and meta.get("steps"):
            # Fenster (seit 1.9.14 in der Clip-Info): passt ein Clip nicht am Stück, rechnet tela in Fenstern mit
            # möglichen Sprüngen an den Grenzen (docs/MINIMAX_LONG_CLIPS.md)
            meta["tela_windows"] = max(1, round(int(info["tela_steps_total"]) / int(meta["steps"])))
        on_progress(0.95, t("speichert das Video", "saving the video"))
        meta.update(await save_video(raw, out, master, crf=p.get("crf")))
    meta["engine_s"] = round(time.monotonic() - t0, 1)
    return [out], [master] if master is not None and master.exists() else [], meta
