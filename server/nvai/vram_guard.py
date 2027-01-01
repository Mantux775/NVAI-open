"""Grafikspeicher vor und während langer Videoaufträge (seit 1.9.11).

Befund 18.12.2026 (Studio-Projekt „Sturm in der Arktis“, RTX 5060 Ti 16 GB, LTX-2.5 DFR 1920 × 1088, 5 s mit Vorlauf,
Speicherreserve 2 GB): Direkt nach den FLUX-3-Startbildern brauchte der erste Clip 767 s statt der gemessenen
311–352 s, weil Windows in der zweiten Stufe den Grafikspeicher in den Arbeitsspeicher auslagerte (100 % Last bei rund
40 W statt 110–180 W). Entladen half nur halb: im selben ComfyUI-Prozess danach 569, 433 und 571 s. ComfyUI lief seit
dem Vortag. Nutzer: „lösse das problem … im studio darf das auch nicht passieren“.

Deshalb vor einem langen Videoauftrag auf Karten bis 16 GB:
- Worker, die nur entladen sind (Sprecherstimme, 3D, Jeveration), beenden: Ihr Prozess hält auch entladen
  0,2–0,6 GB Grafikspeicher (gemessen an Qwen3-TTS und Chatterbox).
- Hat ComfyUI seit seinem Start andere Modelle gerechnet (Bilder, Upsampler, ein anderes Video), deren Speicher
  freigeben (wie „VRAM leeren“): Erster Clip nach den Startbildern 767 s, nach dem Freigeben 433–596 s.
Ein frischer Prozess half nicht (Szene 6 nach dem Neustart 574 s; Testkopie frisch 975 s, davon 555 s ausgelagert), also
kein Neustart. Während des Auftrags misst `SwapMeter` die Sekunden mit voller Last bei wenig Leistung (nur NVIDIA,
nvidia-smi alle 10 s) und schreibt sie in die Metadaten (gpu_swap_s); health() zeigt den Zustand jetzt (gpu_now).
MiniMax über tela braucht dazu zugesagten Arbeitsspeicher (`room_for_tela`): Ohne ihn brach der zweite Durchgang
in der letzten Stufe ab, obwohl 30 GB RAM frei waren; mit 34 GB zugesagtem Speicher läuft er durch.
Die Ursache in der zweiten DFR-Stufe fand sich am 23.12.2026: ComfyUI hielt dort 5,8 GB Zeitwerte, für jedes Bildfeld
einzeln, obwohl es nur zwei Rauschpegel gibt. Seit 1.10.0 hält comfy_nodes/nvai_ltx_time.py sie einmal je Pegel
(comfy.share_ltx_times): fertiger Clip ab dem Entwurf 232 statt 372–543 s, nichts mehr ausgelagert (notizen/gpu.md).
"""
from __future__ import annotations

import asyncio
import shutil
import subprocess
import time
from typing import Any

from . import comfy, gpu, hardware, mesh_workers, remote
from .i18n import t

HEAVY_MIN_GB = 10.0      # Videomodelle ab dieser Downloadgröße (LTX-2.5, Wan 2.2 A14B, MiniMax H3, Kandinsky 6 …)
SMALL_CARD_GB = 16.5     # bis hier lagert Windows bei LTX-2.5 in 1080p aus, sobald noch etwas anderes im Speicher liegt
SAMPLE_S = 10.0          # Abstand der Messungen während eines Auftrags
SWAP_UTIL = 95.0         # volle Last …
SWAP_POWER_SHARE = 0.35  # … bei weniger als 35 % der Leistungsgrenze (RTX 5060 Ti: 180 W, ausgelagert rund 40 W)
TELA_COMMIT_GB = 40.0     # so viel soll Windows vor einem Lauf mit tela noch zusagen können (gemessen: 30 GB und 4 GB Reserve)
SWAP_MIN_S = 60.0        # erst ab einer Minute ausgelagert zählt es
SWAP_SHARE = 0.25        # und ab einem Viertel der Laufzeit


def _vram_gb() -> float | None:
    try:
        return hardware.profile().get("vram_gb")
    except Exception:  # noqa: BLE001 - ohne Karte keine Regel
        return None


def applies(entry: dict[str, Any], kind: str) -> bool:
    """Ein langer Videoauftrag auf einer Karte bis 16 GB, in ComfyUI oder (seit 1.12.4) über tela."""
    if kind != "video" or float(entry.get("size_gb") or 0) < HEAVY_MIN_GB or gpu.cpu_mode() or remote.active():
        return False  # eine Remote-GPU verwaltet ComfyUI dort allein
    vram = _vram_gb()
    return bool(vram and vram <= SMALL_CARD_GB)


async def before(ctx: Any, entry: dict[str, Any], name: str) -> dict[str, Any]:
    """Vor dem Auftrag aufräumen (siehe Modulkopf). Gibt die Angaben für die Metadaten des Ergebnisses zurück."""
    meta: dict[str, Any] = {}
    stopped = []
    here = mesh_workers.sharing()
    # Auf der anderen Karte nur, wer gerade nicht spricht, und nur, wenn der Arbeitsspeicher knapp ist: Eine geladene Stimme hält
    # 9 GB zugesagten Speicher, und LTX-2.5 braucht 33 (seit 1.17.0)
    if len(here) < len(mesh_workers.all_workers()) and any(w.alive() for w in mesh_workers.all_workers() if w not in here):
        free = await asyncio.to_thread(gpu.commit_free_gb)
        if free is not None and free < TELA_COMMIT_GB:
            here = here + [w for w in mesh_workers.all_workers() if w not in here and w.job is None and not w.lock.locked()]
    for w in here:
        if w.alive():
            ctx.progress(0.0, t(f"beendet {w.name} (Grafikspeicher für das Video)",
                                f"stopping {w.name} (graphics memory for the video)"))
            await asyncio.to_thread(w.stop)
            stopped.append(w.name)
    if stopped:
        meta["vram_stopped_workers"] = stopped
    others = sorted(comfy.MAIN.ran - {name})
    if others and await comfy.MAIN.is_running():
        ctx.progress(0.0, t("gibt den Speicher der vorigen Modelle frei (sonst lagert Windows aus)",
                            "freeing the memory of the previous models (otherwise Windows swaps memory)"),
                     phase="load")
        await comfy.free_memory()
        comfy.MAIN.ran = set()
        meta["vram_freed_before"] = others[:6]
    return meta


async def room_for_tela(ctx: Any) -> dict[str, Any]:
    """Kann Windows nur noch wenig Arbeitsspeicher zusagen, endet das ruhende ComfyUI vor dem Lauf: Sein Prozess hält auch
    entladen 4 bis 5 GB, tela braucht ihn nicht, und der nächste Auftrag startet ihn wieder (rund 10 bis 30 s)."""
    free = await asyncio.to_thread(gpu.commit_free_gb)
    if free is None:
        return {}
    meta: dict[str, Any] = {"commit_free_gb": free}
    if free < TELA_COMMIT_GB and await comfy.MAIN.is_running():
        ctx.progress(0.01, t("beendet ComfyUI (Arbeitsspeicher für das Video)", "stopping ComfyUI (memory for the video)"),
                     phase="load")
        await comfy.MAIN.shutdown()
        meta["commit_freed_comfyui"] = True
        meta["commit_free_gb"] = await asyncio.to_thread(gpu.commit_free_gb)
    return meta


def sample() -> dict[str, Any] | None:
    """Last, Leistung und Speicher der rechnenden NVIDIA-Karte jetzt (nvidia-smi), sonst None."""
    exe = shutil.which("nvidia-smi")
    if not exe or remote.active() or gpu.vendor() != "nvidia":
        return None  # die Werte einer Remote-GPU liest remote.sample
    try:
        index = int(gpu.device_for("image"))  # Bild, Video und Ton rechnen auf der Karte der Rolle „image“
    except Exception:  # noqa: BLE001
        index = 0
    try:
        out = subprocess.run(
            [exe, f"--id={index}", "--query-gpu=utilization.gpu,power.draw,power.limit,memory.used,memory.total",
             "--format=csv,noheader,nounits"], capture_output=True, text=True, errors="replace", timeout=5, check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        util, power, limit, used, total = [float(x) for x in out.strip().splitlines()[0].split(",")]
    except (subprocess.SubprocessError, OSError, ValueError, IndexError):
        return None
    swapping = util >= SWAP_UTIL and limit > 0 and power < SWAP_POWER_SHARE * limit
    return {"util": round(util), "power_w": round(power), "power_limit_w": round(limit), "vram_used_mb": round(used),
            "vram_total_mb": round(total), "swapping": swapping}


class SwapMeter:
    """Zählt während eines Auftrags die Sekunden, in denen die Karte voll ausgelastet ist, aber kaum Leistung zieht
    (Windows lagert Grafikspeicher in den Arbeitsspeicher aus)."""

    def __init__(self, active: bool) -> None:
        self.active = active and not remote.active() and gpu.vendor() == "nvidia" and shutil.which("nvidia-smi") is not None
        self.samples = 0
        self.swap_samples = 0
        self.started = 0.0
        self.ended = 0.0
        self._task: asyncio.Task[None] | None = None

    async def __aenter__(self) -> "SwapMeter":
        if self.active:
            self.started = time.time()
            self._task = asyncio.create_task(self._run(), name="nvai-swap-meter")
        return self

    def stop(self) -> None:
        """Fertig gerechnet: Was danach auf der Karte läuft, gehört schon dem nächsten Auftrag (seit 1.16.0)."""
        self.ended = self.ended or time.time()
        if self._task is not None:
            self._task.cancel()

    async def __aexit__(self, *exc: Any) -> None:
        self.stop()
        if self._task is not None:
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _run(self) -> None:
        while True:
            await asyncio.sleep(SAMPLE_S)
            s = await asyncio.to_thread(sample)
            if s is None:
                continue
            self.samples += 1
            self.swap_samples += 1 if s["swapping"] else 0

    @property
    def swap_s(self) -> float:
        return self.swap_samples * SAMPLE_S

    def too_slow(self) -> bool:
        elapsed = max(1.0, (self.ended or time.time()) - self.started)
        return self.swap_s >= SWAP_MIN_S and self.swap_s >= SWAP_SHARE * elapsed

    def meta(self) -> dict[str, Any]:
        if not self.active or not self.samples:
            return {}
        out: dict[str, Any] = {"gpu_swap_s": round(self.swap_s), "gpu_samples": self.samples}
        if self.too_slow():
            out["gpu_swapped"] = True  # lagerte mindestens eine Minute und ein Viertel der Laufzeit aus
        return out
