"""stable-diffusion.cpp: fuer Karten ohne CUDA und ROCm ueber Vulkan (seit 0.5.34 Video, seit 0.5.35 auch Bilder;
GitHub-Issue #3), seit 0.5.35 auf Wunsch auch auf NVIDIA ueber CUDA oder Vulkan (Wahl unter „Deine Hardware“, engine.py).

Aeltere Radeons (RX 5000, Vega, Polaris) und Intel-Karten: stable-diffusion.cpp rechnet ueber Vulkan, ohne PyTorch.
DirectML (0.5.33/0.5.34) ist seit 0.5.35 raus: auf einer echten RX 5700 XT brauchte ein Pony-Bild 1344 x 768 mit
zweitem Durchgang rund 6 min (Issue #3), Video ging dort gar nicht, und es hing an PyTorch 2.4.1 und Flicken in ComfyUI.
Gemessen auf der RTX 5060 Ti mit dem Budget einer 8-GB-Karte (notizen/gpu.md): SDXL 1024² 22 s, ohne Matrix-Einheiten
57 s (DirectML 83 s); Wan 2.1 1.3B, 832 x 480, 33 Bilder in 194 s.

Ein Auftrag = ein Aufruf von ``sd-cli.exe``; die Engine nimmt dieselben Dateien wie ComfyUI (Katalog). Fortschritt aus
der Ausgabe ("|===>  | 5/30 - 4.15s/it"), Abbrechen beendet den Prozess, das Protokoll steht in ``<Daten>/sdcpp.log``.
"""
from __future__ import annotations

import asyncio
import os
import re
import shutil
import subprocess
import tempfile
import time
import uuid
from contextvars import ContextVar
from pathlib import Path
from typing import Any, Callable

from . import cleanup, config, db, gpu, imagesize, workflows
from .i18n import t

# Was die Engine rechnet (Workflow-Namen des Katalogs). VACE 1.3B seit 0.5.35: Referenzbild ueber -i. Seit 3.12.2026 fuer
# Karten ohne CUDA/ROCm (catalog.VULKAN_IMAGE_MODELS, VULKAN_VIDEO_MODELS): Wan 2.2 TI2V 5B mit Startbild ueber -i und
# drei Diffusions-Transformer als GGUF mit einem Sprachmodell als Text-Encoder (--llm).
VIDEO_WORKFLOWS = {"wan_t2v", "wan_vace", "wan22_ti2v_sdcpp", "ltx25_sdcpp"}
DIT_IMAGE_WORKFLOWS = {"flux2_klein_sdcpp", "zimage_turbo_sdcpp", "flux3_klein_sdcpp"}
IMAGE_WORKFLOWS = {"sdxl"} | DIT_IMAGE_WORKFLOWS
WORKFLOWS = VIDEO_WORKFLOWS | IMAGE_WORKFLOWS
# Nehmen Referenzbilder (VACE ueber -i, FLUX ueber -r)
REFERENCE_WORKFLOWS = {"wan_vace", "flux2_klein_sdcpp", "flux3_klein_sdcpp"}
LOG = config.DATA_DIR / "sdcpp.log"
_STEP = re.compile(r"\|\s*(\d+)/(\d+)\s*-\s*([\d.]+)\s*(s/it|it/s)")

# ComfyUI-Namen -> stable-diffusion.cpp (sd-cli --help); was fehlt, faellt auf die naechste Verwandte
SAMPLERS = {
    "euler": "euler", "euler_ancestral": "euler_a", "heun": "heun", "dpm_2": "dpm2",
    "dpmpp_2s_ancestral": "dpm++2s_a", "dpmpp_2m": "dpm++2m", "dpmpp_2m_sde": "dpm++2m_sde",
    "dpmpp_2m_sde_gpu": "dpm++2m_sde", "dpmpp_sde": "dpm++2m_sde", "lcm": "lcm", "ipndm": "ipndm",
    "ipndm_v": "ipndm_v", "ddim": "ddim_trailing", "res_multistep": "res_multistep", "er_sde": "er_sde",
    "lms": "lms", "euler_cfg_pp": "euler_cfg_pp", "euler_ancestral_cfg_pp": "euler_a_cfg_pp",
}
SCHEDULERS = {
    "normal": "discrete", "karras": "karras", "exponential": "exponential", "sgm_uniform": "sgm_uniform",
    "simple": "simple", "beta": "beta", "kl_optimal": "kl_optimal", "ddim_uniform": "discrete",
}


# Was sd.cpp nicht kann: rechnet PyTorch auf der Karte (NVIDIA, ROCm), uebernimmt ComfyUI solche Auftraege
UNSUPPORTED = (("controlnet_image_asset_id", "ControlNet", "ControlNet"), ("reference_asset_ids", "Referenzbilder", "reference images"))


def _unsupported(workflow: str | None) -> tuple[tuple[str, str, str], ...]:
    """Was sd.cpp bei diesem Workflow nicht kann; VACE und die FLUX-Modelle nehmen Referenzbilder."""
    if workflow in REFERENCE_WORKFLOWS:
        return tuple(u for u in UNSUPPORTED if u[0] != "reference_asset_ids")
    return UNSUPPORTED


def gguf_card() -> bool:
    """Karte mit CUDA oder ROCm, für die die GGUF-Modelle zusätzlich gedacht sind: Radeon mit ROCm und höchstens 8 GB (RX
    6600, RX 7600 …; seit 1.5.0), weil die empfohlenen INT8-Modelle dort nicht in den Grafikspeicher passen, und seit
    1.9.16 GeForce ohne Tensor-Einheiten (GTX 16, 4 bis 6 GB). Die GGUF-Modelle (catalog, engine "sdcpp") rechnen dann
    über das Vulkan-Programm, ComfyUI den Rest (Nutzer 3.12.2026 auf die Frage, ob diese Radeons die GGUF-Modelle
    zusätzlich bekommen: „Ja, zusätzlich anbieten“)."""
    if gpu.cpu_mode() is not None:
        return False
    if gpu.vendor() == "nvidia":
        return bool(gpu.detect() and gpu.no_tensor_cores(gpu.detect() or {}))
    if gpu.vendor() != "amd":
        return False
    # nur eigene Karten: Prozessorgrafik (780M, 890M …) sieht die Vulkan-Engine nicht als eigene Karte (engine.install)
    cards = [c for c in gpu.list_gpus() if c.get("vendor") == "amd" and gpu._is_discrete(str(c.get("name") or ""))]
    return bool(cards) and 0 < max(float(c.get("vram_total_gb") or 0) for c in cards) <= 8.5


# Für die Dauer eines GGUF-Auftrags auf einer gguf_card(): Vulkan, obwohl der Rechenweg sonst ComfyUI ist (jobs._run_sdcpp)
_forced: ContextVar[str | None] = ContextVar("nvai_sdcpp_forced", default=None)


def force_vulkan(entry: dict[str, Any]) -> Any:
    """Auf einer gguf_card() für einen GGUF-Auftrag Vulkan erzwingen; gibt das Token für reset_force zurück, sonst None."""
    if entry.get("engine") != "sdcpp" or backend() is not None or not gguf_card():
        return None
    return _forced.set("vulkan")


def reset_force(token: Any) -> None:
    if token is not None:
        _forced.reset(token)


def backend() -> str | None:
    """Programm, mit dem sd.cpp hier rechnet ("cuda" oder "vulkan"), oder None: dann rechnet ComfyUI. Auto ist Vulkan
    auf Karten ohne CUDA/ROCm (gpu.cpu_mode), sonst ComfyUI; die Wahl unter „Deine Hardware“ steht in engine.json.
    NVAI_SDCPP_ENGINE=0 schaltet sd.cpp ab. Während eines GGUF-Auftrags auf einer gguf_card() Vulkan (force_vulkan)."""
    if os.getenv("NVAI_SDCPP_ENGINE", "1") == "0":
        return None
    if _forced.get():
        return _forced.get()
    from . import engine
    eff = engine.effective()
    if eff["engine"] != "sdcpp" or not engine.installed(eff["backend"]):
        return None
    return eff["backend"]


def backend_label() -> str:
    return {"cuda": "CUDA", "vulkan": "Vulkan"}.get(backend() or "", "Vulkan")


def exe() -> Path:
    from . import engine
    return engine.exe(backend() or "vulkan")


def available() -> bool:
    return exe().exists()


def active() -> bool:
    """Rechnet sd.cpp auf diesem Rechner Bilder und Videos (SDXL, Wan 2.1 1.3B)?"""
    return backend() is not None


def handles(entry: dict[str, Any], kind: str, p: dict[str, Any] | None = None) -> bool:
    wf = entry.get("workflow")
    if not ((kind == "video" and wf in VIDEO_WORKFLOWS) or (kind == "image" and wf in IMAGE_WORKFLOWS)):
        return False
    if entry.get("engine") == "sdcpp" and not active() and gguf_card():
        return True  # Mischbetrieb: das Vulkan-Programm kommt in jobs._run_sdcpp, notfalls dort erst geladen
    if not active():
        return False
    # Rechnet PyTorch auf der Karte, macht ComfyUI, was sd.cpp fehlt, statt den Auftrag abzulehnen (VACE nimmt Referenzen)
    if p and gpu.cpu_mode() is None and (any(p.get(key) for key, _, _ in _unsupported(wf))
                                         or (kind == "video" and p.get("loras"))):
        return False
    return True


# umt5-xxl als GGUF (seit 1.5.0): Wan 2.1 1.3B gleichwertig wie mit fp8, Arbeitsspeicher 4,4 statt 7,2 GB (3.12.2026,
# notizen/gpu.md). Wan 2.2 TI2V (Vulkan) lädt ihn mit; liegt er da, nehmen ihn auch Wan 2.1 1.3B und VACE über sd.cpp,
# deren Katalogeintrag die fp8-Datei mit dem ComfyUI-Weg teilt.
UMT5_GGUF = "umt5-xxl-encoder-Q4_K_M.gguf"


def _t5_file(entry: dict[str, Any]) -> Path:
    gguf = config.COMFY_MODEL_DIR / "text_encoders" / UMT5_GGUF
    return gguf if gguf.exists() else model_file(entry, "text_encoders")


def model_file(entry: dict[str, Any], target: str) -> Path:
    from . import registry   # spät, registry importiert dieses Modul

    for f in entry["files"]:
        if f["target"] == target:
            return registry.file_path(f)   # eigene Dateien liegen außerhalb des Modellordners
    raise RuntimeError(t(f"{entry['id']}: keine Datei für {target}", f"{entry['id']}: no file for {target}"))


# Grafikspeicher fuer die Vulkan-Engine (seit 1.9.15, GitHub-Issue #10; Nutzer 22.12.2026: „es soll die grenze anhand der
# verfügbarem gpu vram ermitteln“, „einstellen können, die empfohlene größe ist markiert (ermittelt)“). Bis dahin bekamen
# Videos auf jeder Karte fest 7 GiB, auch auf 32 GB: Mit mehr blieb Wan 2.1 1.3B auf der RTX 5060 Ti stehen. Schuld waren
# grosse Puffer, die Windows bei Resizable BAR in den Arbeitsspeicher schob; das verhindert jetzt engine.vulkan_env. Mit
# 7 GiB musste sd.cpp das Video in 9 Kacheln dekodieren (30,6 statt 9,8 s am Stueck) und das Modell je Schritt nachladen.
# Empfohlen ist, was andere Programme frei lassen, abzueglich einer Reserve; sd.cpp kappt eine Zahl darueber selbst auf
# den freien Speicher, den der Treiber nennt. Messung: notizen/gpu.md.
VRAM_RESERVE_GB = 1.0      # Rechenpuffer ausserhalb des Plans, und Platz fuer einen Browser, der zwischendurch waechst
VRAM_MIN_GB = 4.0          # darunter passt der Rechenpuffer eines Videoschritts nicht
VRAM_GUESS_USED_GB = 1.0   # nennt Windows den belegten Speicher nicht: ein Desktop mit Browser
VAE_GB_PER_MP = 3.1        # Bild am Stueck dekodieren: 1728 x 960 nahm 5,1 GB und 1,4 s (in Kacheln 3,1 s; 22.12.2026)

# Flash Attention fuer das Diffusionsmodell fest an (GitHub-Issue #6, RX 580): Bei "auto" schaltet sd.cpp sie nur fuer
# CUDA, HIP und NVIDIA RTX ueber Vulkan fest ein; auf anderen Vulkan-Karten entscheidet ein Probelauf mit 512 und 1024
# Token nach Tempo, nicht nach Speicher (src/core/probe/flash_attn.cpp). Ohne sie legt Wan die volle
# Aufmerksamkeitsmatrix an: 832 x 480 mit 33 Bildern sind 14 040 Token, bei 12 Koepfen rund 9,5 GB in f32 je
# CFG-Zweig, mehr als eine 8-GB-Karte hat; gemessen landete sie im Arbeitsspeicher und auf dem Prozessor. Ebenso fuer
# die GGUF-Bildmodelle: ein Referenzbild verdoppelt die Token. Kann eine Karte sie nicht, nimmt sd.cpp von selbst den
# normalen Weg (ggml_ext_attention_ext). Text-Encoder und VAE bleiben bei "auto"; SDXL auch (passt auf 8 GB, gemessen).
DIFFUSION_FLASH_ATTN = ("--flash-attn", "auto,diffusion=on")


def _vae_direct() -> tuple[str, ...]:
    """Video-VAE mit direkter Faltung über Vulkan, auch wo sd.cpps Selbstprüfung scheitert (seit 1.5.0): Mit FP16 und
    ohne Matrix-Einheiten (RX 5000, Vega, RX 6500/6400) fiel sie durch („probe output check failed“), der Umweg über
    im2col dekodierte Wan 2.1 1.3B in 201 statt 48 s, bei gleichem Bild (PSNR 44 dB, RX-5000-Grenzen, 3.12.2026). Karten,
    die die Prüfung bestehen, nehmen die direkte Faltung ohnehin. NVAI_SDCPP_VAE_DIRECT=0 schaltet es ab."""
    if backend() != "vulkan" or os.getenv("NVAI_SDCPP_VAE_DIRECT", "1") == "0":
        return ()
    return ("--conv-direct", "auto,vae=on")


# Rechnet sd.cpp still auf dem Prozessor weiter? (GitHub-Issue #6, RX 580: 4 h für 8 %, Karte 1 %, Prozessor 65 %.) Das
# Programm bricht dann nicht ab, es sagt es nur in seiner Ausgabe: (1) der Plan legt Modell oder VAE auf „CPU“
# (backend_fit.cpp), (2) Vulkan findet keine Karte („ggml_vulkan: No devices found.“; ggml nimmt nur Karten mit Vulkan
# 1.2 und 16-Bit-Speicherzugriff, storageBuffer16BitAccess), (3) der Rechenpuffer eines Teils liegt mit GB im
# Arbeitsspeicher (im Fehlerfall 9295 MB für Wan 2.1 1.3B, sonst 0,02 bis 212 MB; Text-Encoder rechnen als INT8 gewollt
# auf dem Prozessor, gemma4_12b 2213 MB, und zählen nicht). Formate aus 60 aufgezeichneten Läufen (3.12. und 5.12.2026).
# Seit master-1199 (1.8.0) heißt die Planzeile „[V] load_dit: 2708.92 MB params, compute Vulkan0, params Vulkan0“;
# SDXL heißt dort load_unet, der Ton-VAE von LTX-2.5 load_audio_vae (seit 1.8.1 erkannt; vorher fehlte die Warnung
# bei SDXL). Text-Encoder (load_text_encoder) rechnen gewollt auf dem Prozessor und zählen nicht.
_CPU_PLAN = re.compile(r"\[I\]\s+(DiT|VAE)\s+params\b.*->\s*compute\s+CPU\b"
                       r"|\[[IV]\]\s+load_(dit|unet|vae|audio_vae):.*\bcompute\s+CPU\b", re.IGNORECASE)
_PLAN_PART = {"dit": "DiT", "unet": "DiT", "vae": "VAE", "audio_vae": "VAE"}
_CPU_BUFFER = re.compile(r"(\S+) compute buffer size:\s*([\d.]+) MB\(RAM\) on CPU")
_TEXT_PARTS = ("clip", "t5", "umt5", "qwen", "gemma", "llm", "ltxav_text")
CPU_BUFFER_MB = 1024.0


def cpu_fallback(line: str) -> dict[str, Any] | None:
    """Sagt diese Ausgabezeile von sd-cli, dass ein Teil auf dem Prozessor statt auf der Karte rechnet? {"part",
    "reason": "no_device" | "plan" | "buffer", "ram_mb"} oder None."""
    if "ggml_vulkan" in line and "No devices found" in line:
        return {"part": "all", "reason": "no_device"}
    m = _CPU_PLAN.search(line)
    if m:
        part = m.group(1) or _PLAN_PART[m.group(2).lower()]
        return {"part": part, "reason": "plan"}
    m = _CPU_BUFFER.search(line)
    if m and float(m.group(2)) >= CPU_BUFFER_MB and not m.group(1).lower().startswith(_TEXT_PARTS):
        return {"part": m.group(1), "reason": "buffer", "ram_mb": int(float(m.group(2)))}
    return None


def _is_vae(found: dict[str, Any]) -> bool:
    return str(found.get("part", "")).lower().endswith("vae")


def _fallback_label(found: dict[str, Any]) -> str:
    """Kurzer Zusatz für die Fortschrittszeile, sobald ein Teil auf dem Prozessor rechnet."""
    if _is_vae(found):
        return t(" · Dekodieren läuft auf dem Prozessor (langsam)", " · decoding runs on the CPU (slow)")
    return t(" · rechnet auf dem Prozessor statt auf der Karte (sehr langsam)",
             " · computing on the CPU instead of the card (very slow)")


def recommend_vram(total_gb: float, used_gb: float | None) -> float:
    """Empfohlene Grenze in GB, auf halbe GB abgerundet: gesamt minus andere Programme minus Reserve."""
    free = total_gb - (VRAM_GUESS_USED_GB if used_gb is None else used_gb) - VRAM_RESERVE_GB
    return max(min(VRAM_MIN_GB, total_gb), int(free * 2) / 2)


def vram_plan() -> dict[str, Any] | None:
    """Grafikspeicher der Vulkan-Engine auf dieser Karte: total_gb, used_gb (andere Programme, None = unbekannt),
    recommended_gb (ermittelt), choice_gb (eigene Grenze oder None = automatisch), limit_gb (gilt jetzt), min_gb. None ohne
    erkannte Karte. Neu ermittelt bei jedem Aufruf, also vor jedem Auftrag."""
    from . import engine
    card = gpu.detect()
    total = float((card or {}).get("vram_total_gb") or 0)
    if not card or total < 1:
        return None
    used = gpu.used_by_others_gb(card)
    best, choice = recommend_vram(total, used), engine.vulkan_vram_choice()
    if choice is not None:
        choice = min(max(choice, min(VRAM_MIN_GB, total)), total)  # Karte gewechselt: nie ueber ihren Speicher
    return {"total_gb": round(total, 1), "used_gb": used, "reserve_gb": VRAM_RESERVE_GB, "recommended_gb": best,
            "choice_gb": choice, "limit_gb": choice if choice is not None else best, "min_gb": min(VRAM_MIN_GB, total)}


def image_tiles(pixels: float) -> bool:
    """Ein Bild mit so vielen Bildpunkten in Kacheln dekodieren? Bis 1.9.14 ab gut 1 MP immer: 1728 x 960 brauchte am Stueck
    127 s, weil Windows den Speicher auslagerte (engine.vulkan_env verhindert das jetzt). Ueber Vulkan nur noch, wenn
    1. der groesste Baustein (256 Kanaele in f32 bei voller Aufloesung) nicht auf die Karte darf: aeltere Intel-Treiber ab
       1024 x 1024 (gpu.vulkan_tensor_limit). ggml legt ihn sonst still auf den Prozessor; nachgestellt dekodierte SDXL in
       12,9 statt 1,7 s, FLUX.2 stuerzte ab (22.12.2026),
    2. oder der Grafikspeicher fuers Dekodieren am Stueck nicht reicht."""
    if backend() == "vulkan":
        if pixels * 1024 >= gpu.vulkan_tensor_limit():
            return True
        plan = vram_plan()
        if plan:
            return pixels > 1.1e6 and plan["limit_gb"] < pixels / 1e6 * VAE_GB_PER_MP + 1.0
    return pixels > 1.1e6


def _budget(args: list[str], video: bool = False) -> list[str]:
    """--max-vram: Testschalter (GiB, so viel wie eine kleinere Karte), sonst ueber Vulkan die eigene Grenze fuer Bilder und
    Videos, fuer Videos ohne sie die ermittelte. Bilder rechnen ohne eigene Grenze weiter mit allem freien Speicher."""
    budget = os.getenv("NVAI_SDCPP_MAX_VRAM")
    if not budget and backend() == "vulkan" and (plan := vram_plan()):
        limit = plan["limit_gb"] if video else plan["choice_gb"]
        budget = f"{limit:g}" if limit else None
    return args + (["--max-vram", budget] if budget else [])


def _used_budget(args: list[str]) -> dict[str, Any]:
    """Die Grenze dieses Auftrags fuer die Metadaten (meta.vram_limit_gb)."""
    if "--max-vram" not in args:
        return {}
    try:
        return {"vram_limit_gb": float(args[args.index("--max-vram") + 1])}
    except (ValueError, IndexError):
        return {}


def video_args(entry: dict[str, Any], p: dict[str, Any], out: Path,
               tmp: Path | None = None) -> tuple[list[str], dict[str, Any]]:
    """Aufruf fuer Wan 2.1 T2V und VACE 1.3B und Wan 2.2 TI2V 5B und die Angaben fuer die Asset-Metadaten. Formate und
    Laengen wie im ComfyUI-Weg (workflows.build_video): 832 x 480, Bilder 4n+1, 16 fps (TI2V 24), Negativprompt und Shift
    aus den Vorgaben. VACE bekommt das Referenzbild ueber -i (sd.cpp-Doku docs/models/wan.md, „R2V“), TI2V ein
    Startbild, zugeschnitten wie ImageScale im ComfyUI-Weg (tmp: Ordner dafuer)."""
    wf = entry["workflow"]
    if wf == "ltx25_sdcpp":
        return _ltx_args(entry, p, out, tmp)
    d = workflows.defaults_for(wf)
    seed = int(p["seed"]) if p.get("seed") is not None else int.from_bytes(os.urandom(4), "big") >> 1
    width, height = int(p.get("width", 832)), int(p.get("height", 480))
    frames = workflows.normalize_frames(int(p.get("frames", 49)), wf)
    fps = max(1, int(round(float(p.get("fps") or (24 if wf == "wan22_ti2v_sdcpp" else 16)))))
    steps = int(p.get("steps") or d["steps"])
    cfg = float(p.get("cfg") if p.get("cfg") is not None else d["cfg"])
    shift = float(p.get("shift") or d.get("shift", 8.0))
    negative = p.get("negative_prompt") or workflows.DEFAULT_VIDEO_NEGATIVE
    args = [str(exe()), "-M", "vid_gen",
            "--diffusion-model", str(model_file(entry, "diffusion_models")),
            "--vae", str(model_file(entry, "vae")),
            "--t5xxl", str(_t5_file(entry)),
            "-p", p.get("prompt", ""), "-n", negative,
            "--cfg-scale", f"{cfg:g}", "--sampling-method", "euler", "--flow-shift", f"{shift:g}",
            "-W", str(width), "-H", str(height), "--video-frames", str(frames), "--fps", str(fps),
            "--steps", str(steps), "--seed", str(seed), "-o", str(out), "-v",
            *DIFFUSION_FLASH_ATTN, *_vae_direct()]
    meta = {"engine": f"stable-diffusion.cpp ({backend_label()})", "seed": seed, "width": width, "height": height,
            "frames": frames, "fps": fps, "steps": steps, "cfg": cfg, "sampler": "euler", "shift": shift}
    refs = [a for a in (p.get("reference_asset_ids") or []) if a]
    if wf == "wan_vace":
        if refs:
            args += ["-i", str(_asset_file(refs[0], ("Referenzbild", "Reference image")))]
        # VACE kodiert seinen Kontext mit dem VAE: am Stück 10,2 GB, mit 7 GiB Budget brach es ab („cannot make enough
        # memory available“); in Kacheln liefen 33 Bilder in 276 s über Vulkan (22.11.2026)
        args += ["--vae-tiling"]
        meta["vae_tiling"] = True
    elif backend() == "vulkan" and gpu.vulkan_tensor_limit() < 2 << 30:
        # Aeltere Intel-Treiber (Baustein hoechstens 1 GiB): am Stueck dekodiert gingen Teile des Wan-VAE auf den Prozessor,
        # Wan 2.2 TI2V stuerzte in der Nachstellung dabei ab; in Kacheln 79 s, Wan 2.1 54 statt 65 s (22.12.2026)
        args += ["--vae-tiling"]
        meta["vae_tiling"] = True
    if wf == "wan22_ti2v_sdcpp" and p.get("image_asset_id"):
        if tmp is None:
            raise RuntimeError("video_args: tmp fehlt")
        start = _asset_file(p["image_asset_id"], ("Startbild", "Start image"))
        args += ["-i", str(_fit(start, width, height, tmp / "start.png"))]
        meta["start_image"] = True
    return _budget(args, video=True), meta


def _vae_file(entry: dict[str, Any], audio: bool) -> Path:
    """Video- bzw. Audio-VAE eines Eintrags mit beiden im Ordner vae (LTX-2.5): nach dem Dateinamen unterschieden."""
    for f in entry["files"]:
        if f["target"] == "vae" and ("audio" in workflows.file_name(f)) == audio:
            return config.COMFY_MODEL_DIR / "vae" / workflows.file_name(f)
    raise RuntimeError(t(f"{entry['id']}: VAE fehlt", f"{entry['id']}: VAE missing"))


def ltx_tensor_bytes(width: int, height: int, frames: int) -> int:
    """Größter Baustein beim Dekodieren von LTX-2.5: 128 Kanäle in f32 bei einem Viertel der Breite und Höhe, alle Bilder."""
    return width * height * frames * 32


def _ltx_args(entry: dict[str, Any], p: dict[str, Any], out: Path,
              tmp: Path | None) -> tuple[list[str], dict[str, Any]]:
    """LTX-2.5 destilliert über sd.cpp (seit 1.5.0, docs/models/ltx2.md): Bild und Ton in einem Durchgang, einstufig mit
    den festen Sigmas der ersten Stufe der ComfyUI-Vorlage, euler_a, cfg 1 (der Negativprompt wirkt nicht). Der
    Text-Encoder (Gemma 4 mit Projektion als GGUF) rechnet auf der Karte: als INT8 auf dem Prozessor brauchte er mit
    RX-580-Grenzen 238 statt 17 s (3.12.2026). Formate in Vielfachen von 32, Bilder 8n+1, 24 fps."""
    wf = entry["workflow"]
    seed = int(p["seed"]) if p.get("seed") is not None else int.from_bytes(os.urandom(4), "big") >> 1
    width = max(256, int(p.get("width", 832)) // 32 * 32)
    height = max(256, int(p.get("height", 480)) // 32 * 32)
    frames = workflows.normalize_frames(int(p.get("frames", 49)), wf)
    fps = max(1, int(round(float(p.get("fps") or 24))))
    sigmas = workflows.LTX25_SIGMAS_1.replace(" ", "")
    args = [str(exe()), "-M", "vid_gen",
            "--diffusion-model", str(model_file(entry, "diffusion_models")),
            "--llm", str(model_file(entry, "text_encoders")),
            "--vae", str(_vae_file(entry, audio=False)),
            "--audio-vae", str(_vae_file(entry, audio=True)),
            "-p", p.get("prompt", ""),
            "--cfg-scale", "1", "--sampling-method", "euler_a", "--sigmas", sigmas,
            "-W", str(width), "-H", str(height), "--video-frames", str(frames), "--fps", str(fps),
            "--seed", str(seed), "-o", str(out), "-v", *DIFFUSION_FLASH_ATTN, *_vae_direct()]
    meta: dict[str, Any] = {"engine": f"stable-diffusion.cpp ({backend_label()})", "seed": seed, "width": width,
                            "height": height, "frames": frames, "fps": fps, "steps": len(sigmas.split(",")) - 1,
                            "cfg": 1.0, "sampler": "euler_ancestral", "sound": True}
    if p.get("image_asset_id"):
        if tmp is None:
            raise RuntimeError("video_args: tmp fehlt")
        start = _asset_file(p["image_asset_id"], ("Startbild", "Start image"))
        args += ["-i", str(_fit(start, width, height, tmp / "start.png"))]
        meta["start_image"] = True
    # Lange oder große Clips in Zeitstücken dekodieren, sobald ein Baustein größer würde, als die Karte ihn über Vulkan
    # rechnet: Den Rest übernähme sonst ohne Meldung der Prozessor, und sd.cpp kachelt nur bei vollem Speicher von selbst.
    # Der Decoder reicht den Zusammenhang von Stück zu Stück weiter; gemessen ohne Naht und 2,2 s länger (832 x 480, 49
    # Bilder). Nur für LTX-2.5: Der Wan-Decoder braucht in Zeitstücken mehr Speicher statt weniger (16,6 statt 10,2 GB).
    if backend() == "vulkan" and ltx_tensor_bytes(width, height, frames) >= gpu.vulkan_tensor_limit():
        args.append("--temporal-tiling")
    return _budget(args, video=True), meta


def _asset_file(asset_id: str, what: tuple[str, str]) -> Path:
    asset = db.get_asset(asset_id)
    path = config.ASSET_DIR / asset.filename if asset else None
    if path is None or not path.exists():
        raise RuntimeError(t(f"{what[0]} nicht gefunden: {asset_id}", f"{what[1]} not found: {asset_id}"))
    return path


def _tool(*argv: str) -> dict[str, Any]:
    """video_tools.py im ComfyUI-venv (Pillow): Start- und Maskenbild vorbereiten; im Server-venv gibt es kein Pillow."""
    import json
    from . import comfy
    script = Path(__file__).with_name("video_tools.py")
    proc = subprocess.run([str(comfy.comfy_python()), "-I", str(script), *argv], capture_output=True, text=True, errors="replace",
                          timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout).strip()[-600:])
    return json.loads(proc.stdout.strip().splitlines()[-1])


def _fit(src: Path, width: int, height: int, out: Path, *, mode: str = "RGB") -> Path:
    """Bild auf die Zielgroesse bringen wie ImageScale im ComfyUI-Weg (mittig beschnitten, Lanczos)."""
    _tool("fit-image", str(src), str(out), str(width), str(height), mode)
    return out


def _outpaint(src: Path, pads: list[int], width: int, height: int, tmp: Path) -> tuple[Path, Path]:
    """Erweitern wie ImagePadForOutpaint (Rand, Maske mit weichem Uebergang, Zielgroesse ohne Beschnitt)."""
    img, mask = tmp / "outpaint.png", tmp / "outpaint_mask.png"
    _tool("outpaint-image", str(src), str(img), str(mask), str(width), str(height),
          *[str(int(v)) for v in pads], str(int(workflows.OUTPAINT_FEATHER)))
    return img, mask


def _lora_place(loras: list[dict[str, Any]], tmp: Path) -> tuple[Path, list[str]]:
    """Ordner für --lora-model-dir und die Namen der LoRAs darin. sd.cpp kennt nur einen Ordner, und ein Name darf keinen
    Doppelpunkt enthalten. Eigene LoRAs (own_models) liegen aber irgendwo: Dann ist der Ordner die Wurzel ihres Laufwerks,
    und bei verschiedenen Laufwerken kommen sie als Kopie in den Arbeitsordner."""
    home = config.COMFY_MODEL_DIR / "loras"
    paths = [Path(lo.get("path") or home / lo["file"]) for lo in loras]
    if all(p.is_relative_to(home) for p in paths):
        folder = home
    elif len({p.anchor.lower() for p in paths}) == 1:
        folder = Path(paths[0].anchor)
    else:
        folder = tmp / "loras"
        folder.mkdir(parents=True, exist_ok=True)
        for n, p in enumerate(paths):
            shutil.copyfile(p, folder / f"{n}_{p.name}")
        paths = [folder / f"{n}_{p.name}" for n, p in enumerate(paths)]
    return folder, [p.relative_to(p.anchor if folder == Path(p.anchor) else folder).with_suffix("").as_posix() for p in paths]


def image_args(entry: dict[str, Any], p: dict[str, Any], loras: list[dict[str, Any]], out: Path,
               tmp: Path) -> tuple[list[str], dict[str, Any]]:
    """Aufruf fuer SDXL-Checkpoints mit denselben Angaben wie workflows.build_image: Groesse, Schritte, CFG, Sampler und
    Scheduler (uebersetzt), Seed, Stapel, Startbild mit Staerke, Maske, Erweitern, zweiter Durchgang, LoRAs."""
    if entry.get("workflow") in DIT_IMAGE_WORKFLOWS:
        return _dit_image_args(entry, p, out)
    for key, de, en in UNSUPPORTED:
        if p.get(key):
            raise RuntimeError(t(f"{de} geht mit stable-diffusion.cpp nicht.",
                                 f"{en} does not work with stable-diffusion.cpp."))
    d = workflows.defaults_for_entry(entry)
    seed = int(p["seed"]) if p.get("seed") is not None else int.from_bytes(os.urandom(4), "big") >> 1
    width, height = int(p.get("width", 1024)), int(p.get("height", 1024))
    batch = max(1, int(p.get("batch_size", 1)))
    steps = int(p.get("steps") or d["steps"])
    cfg = float(p.get("cfg") if p.get("cfg") is not None else d["cfg"])
    sampler = p.get("sampler") or d["sampler"]
    scheduler = p.get("scheduler") or d["scheduler"]
    prompt = p.get("prompt", "")
    lora_dir, names = _lora_place(loras, tmp) if loras else (None, [])
    for lo, name in zip(loras, names):  # Schreibweise von stable-diffusion.cpp: <lora:Name ohne Endung:Staerke>
        prompt += f" <lora:{name}:{float(lo['strength']):g}>"
    args = [str(exe()), "-M", "img_gen", "-m", str(model_file(entry, "checkpoints")),
            "-p", prompt, "-n", p.get("negative_prompt", ""),
            "-W", str(width), "-H", str(height), "--steps", str(steps), "--cfg-scale", f"{cfg:g}",
            "--sampling-method", SAMPLERS.get(sampler, "euler_a"),
            "--scheduler", SCHEDULERS.get(scheduler, "discrete"),
            # Rauschen wie ComfyUI (auf dem Prozessor erzeugt): gleiche Seeds geben ein aehnliches Bild wie mit CUDA
            "--rng", "cpu", "-s", str(seed), "-b", str(batch), "-o", str(out), "-v"]
    vae = config.COMFY_MODEL_DIR / "vae" / "sdxl_vae.safetensors"
    if vae.exists():  # SDXL-VAE (fp16-fix) statt der eingebauten, wenn geladen (Katalog: sdxl-vae-fp16)
        args += ["--vae", str(vae)]
    if loras:
        args += ["--lora-model-dir", str(lora_dir)]
    meta: dict[str, Any] = {"engine": f"stable-diffusion.cpp ({backend_label()})", "seed": seed, "width": width, "height": height,
                            "steps": steps, "cfg": cfg, "sampler": sampler, "scheduler": scheduler}
    outpaint = [int(v) for v in (p.get("outpaint") or [])]
    if any(outpaint):
        if not p.get("image_asset_id"):
            raise RuntimeError(t("Erweitern braucht ein Ausgangsbild.", "Extending needs a source image."))
        src = _asset_file(p["image_asset_id"], ("Startbild", "Start image"))
        pads = outpaint
        if p.get("outpaint_fit") and (dims := imagesize.size(src)):  # der Rand zählt in der angepassten Größe (seit 1.11.0)
            kx, ky = dims[0] / int(p["outpaint_fit"][0]), dims[1] / int(p["outpaint_fit"][1])
            pads = [round(v * (ky if i % 2 else kx)) for i, v in enumerate(outpaint)]
        img, mask = _outpaint(src, pads, width, height, tmp)
        args += ["-i", str(img), "--mask", str(mask), "--strength", "1"]
        meta["outpaint"] = outpaint
    elif p.get("image_asset_id"):
        img = _fit(_asset_file(p["image_asset_id"], ("Startbild", "Start image")), width, height, tmp / "start.png")
        strength = float(p.get("denoise", 1.0))
        args += ["-i", str(img), "--strength", f"{strength:g}"]
        meta["denoise"] = strength
        if p.get("mask_asset_id"):
            mask = _fit(_asset_file(p["mask_asset_id"], ("Maske", "Mask")), width, height, tmp / "mask.png", mode="L")
            args += ["--mask", str(mask)]
    final = width * height * (float(p.get("hires_scale", 1.25)) ** 2 if p.get("hires") else 1.0)
    if image_tiles(final):
        args += ["--vae-tiling"]
        meta["vae_tiling"] = True
    if p.get("hires"):
        hs = p.get("hires_steps")
        hires = {"scale": float(p.get("hires_scale", 1.25)), "denoise": float(p.get("hires_denoise", 0.45)),
                 "steps": int(hs) if hs else max(8, steps // 2)}
        args += ["--hires", "--hires-scale", f"{hires['scale']:g}", "--hires-denoising-strength",
                 f"{hires['denoise']:g}", "--hires-steps", str(hires["steps"]), "--hires-upscaler", "Latent (bicubic)"]
        meta["hires"] = hires
    return _budget(args), meta


def _dit_image_args(entry: dict[str, Any], p: dict[str, Any], out: Path) -> tuple[list[str], dict[str, Any]]:
    """FLUX.2 Klein 4B, Z-Image Turbo und FLUX 3 Klein als GGUF (seit 3.12.2026, Karten ohne CUDA/ROCm): Text-Encoder
    als --llm, eigenes VAE, CFG 1 und euler wie in der sd.cpp-Doku (docs/models/flux2.md, z_image.md, flux3.md).
    Referenzbilder ueber -r (die FLUX-Modelle, hoechstens features.references); ein Startbild wird wie bei FLUX 3 unter
    ComfyUI zur ersten Referenz. Masken, Erweitern, ControlNet und ein zweiter Durchgang gehen hier nicht."""
    wf = entry["workflow"]
    name = entry.get("name", entry["id"])
    for key, de, en in (("mask_asset_id", "Masken", "Masks"), ("outpaint", "Erweitern", "Extending"),
                        ("controlnet_image_asset_id", "ControlNet", "ControlNet")):
        val = p.get(key)
        if val and (not isinstance(val, list) or any(val)):
            raise RuntimeError(t(f"{de} gehen mit {name} nicht.", f"{en} do not work with {name}."))
    d = workflows.defaults_for(wf)
    seed = int(p["seed"]) if p.get("seed") is not None else int.from_bytes(os.urandom(4), "big") >> 1
    width, height = int(p.get("width", 1024)), int(p.get("height", 1024))
    batch = max(1, int(p.get("batch_size", 1)))
    steps = int(p.get("steps") or d["steps"])
    cfg = float(p.get("cfg") if p.get("cfg") is not None else d["cfg"])
    args = [str(exe()), "-M", "img_gen",
            "--diffusion-model", str(model_file(entry, "diffusion_models")),
            "--llm", str(model_file(entry, "text_encoders")),
            "--vae", str(model_file(entry, "vae")),
            "-p", p.get("prompt", ""), "-W", str(width), "-H", str(height), "--steps", str(steps),
            "--cfg-scale", f"{cfg:g}", "--sampling-method", "euler", "-s", str(seed), "-b", str(batch),
            "-o", str(out), "-v", *DIFFUSION_FLASH_ATTN]
    meta: dict[str, Any] = {"engine": f"stable-diffusion.cpp ({backend_label()})", "seed": seed, "width": width,
                            "height": height, "steps": steps, "cfg": cfg, "sampler": "euler"}
    refs = [a for a in ([p.get("image_asset_id")] + list(p.get("reference_asset_ids") or [])) if a]
    if refs:
        limit = int((entry.get("features") or {}).get("references") or 0)
        if wf not in REFERENCE_WORKFLOWS or not limit:
            raise RuntimeError(t(f"{name} nimmt keine Referenzbilder.", f"{name} takes no reference images."))
        # Kleiner rechnen lassen sich Referenzen hier nicht: sd.cpp bringt sie für FLUX selbst auf rund 1 MP, auch eine
        # vorher verkleinerte (3.12.2026, notizen/gpu.md)
        for asset_id in refs[:limit]:
            args += ["-r", str(_asset_file(asset_id, ("Referenzbild", "Reference image")))]
        meta["references"] = len(refs[:limit])
    if image_tiles(width * height):
        args += ["--vae-tiling"]
        meta["vae_tiling"] = True
    return _budget(args), meta


async def _run(args: list[str], entry: dict[str, Any], label: str, passes: int,
               on_progress: Callable[[float, str], None], cleanup: Callable[[], None],
               notes: dict[str, Any] | None = None) -> tuple[int, list[str]]:
    """sd-cli ausfuehren, Fortschritt melden (Abtasten 0..90 % ueber alle Durchgaenge, Rest Dekodieren), Protokoll
    schreiben. Abbrechen beendet den Prozess und raeumt auf. Rechnet ein Teil auf dem Prozessor statt auf der Karte
    (cpu_fallback), steht es ab dann in der Fortschrittszeile, im Protokoll und unter notes["cpu_fallback"]."""
    t0 = time.monotonic()
    frac_now, flagged, base_label = 0.0, 0, label
    fallback: dict[str, Any] | None = None
    prompts ={a for i, a in enumerate(args) if i and args[i - 1] in ("-p", "-n")}
    with LOG.open("a", encoding="utf-8", errors="replace") as log:
        log.write(f"\n{'=' * 60}\nStart {time.strftime('%Y-%m-%d %H:%M:%S')} {entry['id']}\n"
                  f"Args: {' '.join('<prompt>' if a in prompts else a for a in args[1:])}\n")
        log.flush()
        env = None
        from . import engine
        if backend() == "cuda":
            if gpu.multi_gpu():  # dieselbe Karte wie ComfyUIs Bilder (nvidia-smi zaehlt nach PCI-Bus)
                env = {**os.environ, "CUDA_DEVICE_ORDER": "PCI_BUS_ID", "CUDA_VISIBLE_DEVICES": str(gpu.device_for("image"))}
        else:
            env = engine.vulkan_env()
        proc = await asyncio.create_subprocess_exec(
            *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, cwd=str(config.ASSET_DIR),
            env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        tail: list[str] = []
        buf = b""
        done_passes, last_done = 0, 0
        try:
            assert proc.stdout is not None
            while True:
                chunk = await proc.stdout.read(4096)
                if not chunk:
                    break
                buf += chunk
                parts = re.split(rb"[\r\n]", buf)
                buf = parts.pop()
                for raw in parts:
                    line = raw.decode("utf-8", "replace").strip()
                    if not line:
                        continue
                    m = _STEP.search(line)
                    if m:
                        done, total = int(m.group(1)), int(m.group(2))
                        if done < last_done:  # neuer Durchgang (zweiter Durchgang, naechstes Bild im Stapel)
                            done_passes += 1
                        last_done = done
                        frac = min(1.0, (done_passes + done / max(1, total)) / max(1, passes))
                        frac_now = 0.9 * frac
                        on_progress(frac_now, label)
                        continue
                    # Erst nach dem ersten Schritt (seit 1.8.1): 1199 schreibt „phase vae_decode“ schon in den Plan vor
                    # dem Abtasten, und „vae decoder: ch“ steht beim Laden; die Anzeige sprang auf 92 % und zurück
                    if (last_done > 0 and "decode" in line and "completed" not in line and "phase " not in line
                            and "decoder:" not in line):
                        on_progress(0.92, t(f"dekodiert ({backend_label()})", f"decoding ({backend_label()})"))
                    elif "DGL execution completed" in line:  # Bilder und Ton stehen, WebP schreiben dauert bis 30 s
                        on_progress(0.96, t("speichert", "saving"))
                    found = cpu_fallback(line)
                    level = 0 if not found else 1 if _is_vae(found) else 2
                    if level > flagged:
                        # einmal je Stufe: erst das VAE (langsames Dekodieren), dann das Modell selbst (Stunden)
                        flagged, fallback = level, found
                        if notes is not None:
                            notes["cpu_fallback"] = found
                        label = base_label + _fallback_label(found)
                        on_progress(frac_now, label)
                        log.write(f"NVAI: cpu fallback {found}\n")
                    log.write(line + "\n")
                    tail = (tail + [line])[-12:]
            rc = await proc.wait()
        except asyncio.CancelledError:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
            cleanup()
            # der Befund noch einmal ans Ende: „Problem melden“ nimmt nur die letzten Zeilen des Protokolls mit
            log.write(f"abgebrochen nach {time.monotonic() - t0:.1f} s"
                      + (f"; cpu fallback {fallback}" if fallback else "") + "\n")
            raise
        log.write(f"Ende rc={rc} nach {time.monotonic() - t0:.1f} s"
                  + (f"; cpu fallback {fallback}" if fallback else "") + "\n")
    return rc, tail


def _failed(tail: list[str]) -> RuntimeError:
    from . import failure
    return failure.stopped(f"stable-diffusion.cpp ({backend_label()})", tail)


async def run_video(entry: dict[str, Any], p: dict[str, Any],
                    on_progress: Callable[[float, str], None]) -> tuple[list[Path], list[Path], dict[str, Any]]:
    """Rechnet einen Clip und legt ihn in den Asset-Ordner: MP4 plus verlustfreie Kopie. Rueckgabe (Dateien, Kopien, meta).

    sd-cli gibt die Bilder als animiertes WebP in Qualitaet 100 ab (gemessen 50 dB) und legt den Ton als WAV daneben;
    video_tools.finish-tela macht daraus wie im ComfyUI-Weg das MP4 (CRF 12, leise Szenen gehoben, Ton begrenzt) und die Kopie.
    Bis 1.9.14 schrieb sd-cli WebM: Seit master-1247 (1.9.9) ruft es dafuer bei Videos mit Ton ein ffmpeg aus dem Suchpfad
    auf; ohne ffmpeg brach LTX-2.5 nach der ganzen Rechnung ab. AVI kann sd-cli auch ohne, aber nur als JPEG 90 (40 dB, das
    MP4 daraus 37 statt 41 dB); das bleibt der Weg fuer eine aeltere Fassung des Programms."""
    from . import engine, tela
    config.ensure_dirs()
    stem = f"{uuid.uuid4().hex[:12]}_nvai_video_{backend() or 'vulkan'}"
    out, master = config.ASSET_DIR / f"{stem}.mp4", config.ASSET_DIR / f"{stem}_master.mkv"
    t0 = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="nvai-sdcpp-") as tmp:
        raw = Path(tmp) / ("raw.webp" if engine.current(backend() or "vulkan") else "raw.avi")
        args, meta = await asyncio.to_thread(video_args, entry, p, raw, Path(tmp))
        args += ["--compression-quality", "100"]
        notes: dict[str, Any] = {}
        rc, tail = await _run(args, entry, t(f"generiert ({backend_label()})", f"generating ({backend_label()})"), 1,
                              on_progress, lambda: None, notes)
        meta.update(notes)
        meta.update(_used_budget(args))
        if rc != 0 or not raw.exists() or raw.stat().st_size == 0:
            raise _failed(tail)
        on_progress(0.98, t("speichert das Video", "saving the video"))
        meta.update(await tela.save_video(raw, out, master if p.get("master", True) else None,
                                          float(meta.get("fps") or p.get("fps") or 24), LOG, p.get("crf")))
    meta["engine_s"] = round(time.monotonic() - t0, 1)
    return [out], [master] if master.exists() else [], meta


async def run_image(entry: dict[str, Any], p: dict[str, Any], loras: list[dict[str, Any]],
                    on_progress: Callable[[float, str], None]) -> tuple[list[Path], dict[str, Any]]:
    """Rechnet ein Bild oder einen Stapel und legt sie in den Asset-Ordner (PNG)."""
    config.ensure_dirs()
    stem = f"{uuid.uuid4().hex[:12]}_nvai_{backend() or 'vulkan'}"
    out = config.ASSET_DIR / f"{stem}.png"

    def produced() -> list[Path]:
        return sorted(config.ASSET_DIR.glob(f"{stem}*.png"), key=lambda q: (len(q.name), q.name))

    def discard() -> None:  # nicht „cleanup“: das verdeckte in 1.9.16 das Modul, und jedes Bild ging am Ende verloren
        for q in produced():
            q.unlink(missing_ok=True)

    with tempfile.TemporaryDirectory(prefix="nvai-sdcpp-") as tmp:
        # im Thread: Start-, Masken- und Referenzbilder vorbereiten startet Python mit Pillow (je 1-2 s); der Kontext
        # (force_vulkan) geht mit
        args, meta = await asyncio.to_thread(image_args, entry, p, loras, out, Path(tmp))
        passes = int(meta.get("hires") is not None) + 1
        passes *= max(1, int(p.get("batch_size", 1)))
        t0 = time.monotonic()
        notes: dict[str, Any] = {}
        rc, tail = await _run(args, entry, t(f"generiert ({backend_label()})", f"generating ({backend_label()})"), passes, on_progress,
                              discard, notes)
    meta.update(notes)
    meta.update(_used_budget(args))
    files = [cleanup.expect(q) for q in produced() if q.stat().st_size > 0]
    if rc != 0 or not files:
        discard()
        raise _failed(tail)
    meta["engine_s"] = round(time.monotonic() - t0, 1)
    return files, meta
