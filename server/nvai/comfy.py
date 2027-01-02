"""Client fuer den ComfyUI-Backend-Prozess.

Wir sprechen ausschliesslich die HTTP-/WebSocket-API an -- ComfyUI bleibt eine
austauschbare Blackbox. Workflows werden hier als API-Format-Graph gebaut, damit
das Frontend nie Node-Graphen kennen muss.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Callable

import httpx
import websockets

from urllib.parse import urlparse

from . import cleanup, config, gpu, lanes, logtail, own_kernels, remote
from .i18n import t

ProgressCb = Callable[[float, str], None]

# Unter diesen Schluesseln liefert ComfyUI Ergebnisdateien -- je nach Save-Node.
OUTPUT_KEYS = ("images", "audio", "video", "gifs", "3d", "model_file", "result")
# Verlustfreie Master (NVAISaveMaster, comfy_nodes/nvai_video.py) melden sich unter eigenem Schluessel: Sie
# gehoeren zum MP4 und werden kein eigenes Asset.
MASTER_KEY = "nvai_master"
# INT8-Attention mit Beleg (seit 1.8.3, comfy_nodes/nvai_attention.py): der Knoten ersetzt ComfyUIs
# „Model Attention Backend“, zählt die Aufrufe des Kerns und meldet sie nach jedem Abtasten per Websocket
ATTENTION_NODE = "NVAIAttentionBackend"
_attention_reports: dict[str, list[dict[str, Any]]] = {}

# Dateiendung -> Asset-Typ fuer die Library.
EXT_KIND = {
    ".png": "image", ".jpg": "image", ".jpeg": "image", ".webp": "image",
    ".mp3": "audio", ".flac": "audio", ".wav": "audio", ".opus": "audio", ".ogg": "audio", ".m4a": "audio", ".aac": "audio",
    ".webm": "video", ".mp4": "video", ".mkv": "video", ".gif": "video",
    # Kamera- und Schnittformate (seit 1.9.3: eine hochgeladene MOV-Aufnahme galt sonst als Bild, Greenscreen und die
    # anderen Video-Werkzeuge lehnten sie ab)
    ".mov": "video", ".m4v": "video", ".avi": "video", ".mxf": "video", ".mts": "video", ".m2ts": "video",
    ".mpg": "video", ".mpeg": "video", ".wmv": "video", ".flv": "video", ".ts": "video", ".m2v": "video", ".vob": "video",
    ".dv": "video",  # so viele wie db.UPLOAD_VIDEO (seit 1.9.16)
    ".glb": "mesh", ".gltf": "mesh", ".obj": "mesh", ".ply": "mesh", ".stl": "mesh",
}


def kind_for(path: Path) -> str:
    return EXT_KIND.get(path.suffix.lower(), "image")


def _explain(message: str) -> str:
    """Haengt an bekannte ComfyUI-Fehler eine verwertbare Erklaerung an."""
    if "clip input is invalid" in message.lower():
        return f"{message}\n\n" + t(
            "Das bedeutet fast immer: Der Checkpoint enthält keinen Text-Encoder und "
            "braucht ihn als separate Datei. Betrifft reine Diffusion-Modelle wie Chroma. "
            "Im Katalog muss der Eintrag dann 'text_encoders' und 'vae' mitführen.",
            "This almost always means: the checkpoint contains no text encoder and "
            "needs it as a separate file. Affects pure diffusion models such as Chroma. "
            "The catalog entry must then include 'text_encoders' and 'vae'.",
        )
    if "not in list" in message and "ckpt_name" in message:
        return f"{message}\n\n" + t(
            "ComfyUI sieht die Modelldatei nicht. Liegt sie im richtigen Unterordner des Modellordners "
            "(„Modelle“ → „Speicherorte“)? Nach einem Download hilft ein Neuladen der Liste.",
            "ComfyUI cannot see the model file. Is it in the right subfolder of the models folder "
            "(“Models” → “Storage locations”)? After a download, reloading the list helps.",
        )
    return message


# ------------------------------------------------------------ Prozess
#
# Normalerweise genau ein ComfyUI. Seit 0.5 (experimentell) optional ein zweites fuer
# die Sprachmodelle (FLUX-3-Upsampler, "Prompt ausbauen"), wenn die auf einer anderen
# Karte liegen als die Bildmodelle (gpu.separate_text_backend). Beide teilen sich
# Programm, Modelle und input/, haben aber eigene Benutzer-, Ausgabe- und Temp-Ordner --
# zwei Prozesse auf derselben ComfyUI-Datenbank vertragen sich nicht.


def _install_nodes() -> None:
    """NVAI-opens eigene Knoten (nvai/comfy_nodes, z. B. der Audio-Limiter) nach ComfyUIs custom_nodes/
    legen, wenn sie dort fehlen oder veraltet sind. ComfyUI liest sie beim Start ein."""
    dest = config.COMFY_ROOT / "custom_nodes"
    if not dest.is_dir():
        return
    for src in Path(__file__).with_name("comfy_nodes").glob("*.py"):
        target = dest / src.name
        if not target.exists() or target.read_bytes() != src.read_bytes():
            shutil.copyfile(src, target)


# Was ComfyUI selbst setzt bzw. NVAI-open braucht: in <Daten>/comfy_start.json nicht überschreibbar
_OWN_ARGS = ("--port", "--listen", "--cpu", "--cuda-device", "--user-directory", "--output-directory",
             "--temp-directory", "--models-directory", "--disable-auto-launch")


def start_options() -> dict[str, Any]:
    """Zusätzliche Startoptionen aus <Daten>/comfy_start.json (seit 1.5.0, zum Testen auf fremden Karten ohne neues
    Release): {"args": ["--disable-dynamic-vram"], "env": {"COMFYUI_ENABLE_MIOPEN": "1"}, "amd_defaults": false}.
    "amd_defaults": false lässt die AMD-Vorgaben weg (Compiler aus, HIP-Cache klein); den gepinnten Speicher nicht.
    "int8_attention": true (seit 1.6.0) schaltet auf Radeons mit Matrix-Einheiten die INT8-Attention frei und wählt sie
    vor (hardware.amd_int8_attention): dort ungemessen, deshalb nur als Testschalter."""
    none = {"args": [], "env": {}, "amd_defaults": True, "int8_attention": False}
    try:
        raw = json.loads((config.DATA_DIR / "comfy_start.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return none
    if not isinstance(raw, dict):
        return none
    args = [str(a) for a in raw.get("args") or [] if isinstance(a, (str, int, float))]
    args = [a for i, a in enumerate(args) if not (a.split("=")[0] in _OWN_ARGS
                                                    or (i and args[i - 1].split("=")[0] in _OWN_ARGS))]
    env = {str(k): str(v) for k, v in (raw.get("env") or {}).items()
           if isinstance(k, str) and k.replace("_", "").isalnum() and k.upper() == k}
    return {"args": args, "env": env, "amd_defaults": raw.get("amd_defaults", True) is not False,
            "int8_attention": raw.get("int8_attention") is True}


# Speicherreserve (1.9.5): --vram-headroom in comfy_start.json. Vor 1.10.0 half sie bei DFR in 1080p auf 16 GB (5 s in
# 311–352 statt 431 s). Seit NVAILTXTimesteps nicht mehr: 262 s ohne, 271 s mit; 10 s passen auch mit ihr nicht. Preis:
# Qwen-Image-2512 rund 9 % langsamer. Der Schalter erscheint nur noch, wo sie an ist (attention.headroom_supported).
HEADROOM_GB = 2
# Neue Startoptionen: der GPU-Worker beendet ComfyUI vor dem nächsten Auftrag, der es dann mit ihnen neu startet
# (jobs._worker_loop); so bricht kein laufender Auftrag ab.
restart_pending = False
headroom_just_off = False  # die Speicherreserve wurde in dieser Sitzung ausgeschaltet: Schalter bis zum Neustart zeigen


def headroom_gb() -> float | None:
    """Eingestellte Speicherreserve in GB (--vram-headroom N bzw. --vram-headroom=N in comfy_start.json), sonst None."""
    args = start_options()["args"]
    for i, a in enumerate(args):
        value = a.split("=", 1)[1] if a.startswith("--vram-headroom=") else (
            args[i + 1] if a == "--vram-headroom" and i + 1 < len(args) else None)
        if value is not None:
            try:
                return float(value)
            except ValueError:
                return None
    return None


def set_headroom(on: bool) -> bool:
    """Speicherreserve ein- oder ausschalten: schreibt --vram-headroom in <Daten>/comfy_start.json, alle übrigen
    Einträge bleiben. True, wenn sich etwas geändert hat; dann ComfyUI vor dem nächsten Auftrag neu starten
    (restart_pending)."""
    global restart_pending, headroom_just_off
    path = config.DATA_DIR / "comfy_start.json"
    if (headroom_gb() is not None) == on:
        return False
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        raw = {}
    if not isinstance(raw, dict):
        raw = {}
    args: list[str] = []
    skip = False
    for a in [str(x) for x in raw.get("args") or [] if isinstance(x, (str, int, float))]:
        if skip:
            skip = False
        elif a == "--vram-headroom":
            skip = True
        elif not a.startswith("--vram-headroom="):
            args.append(a)
    if on:
        args += ["--vram-headroom", str(HEADROOM_GB)]
    raw["args"] = args
    path.write_text(json.dumps(raw, ensure_ascii=False, indent=1), encoding="utf-8")
    restart_pending, headroom_just_off = True, not on
    return True


def comfy_python() -> Path:
    """Interpreter des ComfyUI-venv (separat vom Server-venv, siehe Architektur)."""
    venv = config.COMFY_ROOT / ".venv"
    exe = venv / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    return exe


def installed_version() -> str | None:
    """ComfyUI-Version laut Installation -- auch ohne laufendes Backend."""
    try:
        text = (config.COMFY_ROOT / "comfyui_version.py").read_text(encoding="utf-8")
    except OSError:
        return None
    for line in text.splitlines():
        if line.startswith("__version__"):
            return line.split("=", 1)[1].strip().strip("\"'")
    return None


class Backend:
    """Ein ComfyUI-Prozess: Start, Status, Speicher freigeben, Abbrechen. Alle Adressen mit /api davor: Ohne den Zusatz
    kündigt ComfyUI sie seit 0.50 ab („will be removed“), mit ihm gehen sie in alten und neuen Fassungen (/ws bleibt ohne)."""

    remote = False  # True: remote_backend.RemoteBackend, ComfyUI auf einer Remote-GPU

    def __init__(self, key: str, url: str, role: str) -> None:
        self.key = key
        self.url = url
        self.role = role  # Rolle aus gpu.ROLES: auf welcher Karte er rechnet
        self.port = urlparse(url).port or 8188
        self.log_path = config.DATA_DIR / ("comfyui.log" if key == "main" else f"comfyui-{key}.log")
        self._proc: subprocess.Popen | None = None
        # Welches Modell zuletzt an dieses ComfyUI ging. ComfyUI selbst verraet das
        # nicht ueber die API, also fuehren wir Buch: gesetzt beim Start eines Jobs,
        # geloescht beim Freigeben oder Beenden.
        self.loaded: str | None = None
        # Welche Modelle dieser Prozess seit seinem Start gerechnet hat (seit 1.9.11): vram_guard startet ComfyUI vor
        # einem langen Video frisch, wenn andere darunter sind
        self.ran: set[str] = set()
        self.own_paths: str | None = None  # Ordner eigener Modelle beim Start (own_models.stamp)
        self._runs: set[str] = set()  # eigene Läufe in der Warteschlange dort; alle übrigen gehören jemand anderem
        self.saving = 0  # so viele Dateien schreibt er gerade noch im Hintergrund (_written)
        # Womit NVAI-open ihn zuletzt gestartet hat (Argumente, geänderte Umgebung), für „Problem melden“
        self.launch: dict[str, Any] | None = None

    @property
    def output_dir(self) -> Path:
        """Wohin dieses ComfyUI seine Dateien schreibt (start: jedes weitere bekommt eigene Ordner)."""
        return config.COMFY_ROOT / "output" if self.key == "main" else config.DATA_DIR / f"comfy-{self.key}" / "output"

    async def is_running(self, timeout: float = 2.0) -> bool:
        # Erst ein schneller Portcheck: Unter Windows wartet ein Verbindungsversuch auf einen geschlossenen Port rund
        # 2 s (gemessen 2.11.2026), etwa vor jeder Sprecherzeile, solange ComfyUI noch nicht gestartet ist.
        from urllib.parse import urlparse

        u = urlparse(self.url)
        try:
            _, writer = await asyncio.wait_for(asyncio.open_connection(u.hostname or "127.0.0.1", u.port or 80), 0.25)
            writer.close()
        except (OSError, asyncio.TimeoutError):
            return False
        try:
            async with httpx.AsyncClient(timeout=timeout) as c:
                return (await c.get(f"{self.url}/api/system_stats")).status_code == 200
        except (httpx.HTTPError, OSError):
            return False

    def process_alive(self) -> bool:
        """Läuft der von NVAI-open gestartete Prozess noch? Unter Last (Modell lädt, Sampling) beantwortet ComfyUI
        /system_stats manchmal nicht in der Zeit; die Oberfläche bot dann mitten im Auftrag „Backend starten“ an."""
        return self._proc is not None and self._proc.poll() is None

    async def system_stats(self, timeout: float = 5.0) -> dict[str, Any] | None:
        try:
            async with httpx.AsyncClient(timeout=timeout) as c:
                r = await c.get(f"{self.url}/api/system_stats")
                r.raise_for_status()
                return r.json()
        except (httpx.HTTPError, OSError):
            return None

    def start(self) -> subprocess.Popen:
        """Startet ComfyUI headless als Kindprozess.

        Der Output geht in eine Logdatei, nicht in eine Pipe: ComfyUI schreibt beim
        Start mehr, als ein Pipe-Puffer fasst, und wuerde sonst beim Schreiben
        blockieren, solange niemand liest.
        """
        if self._proc is not None and self._proc.poll() is None:
            return self._proc
        mode = gpu.cpu_mode()
        py = comfy_python()
        if not py.exists():
            from . import failure, folders
            raise failure.Explained(t("ComfyUI ist nicht eingerichtet. ", "ComfyUI is not set up. ")
                                    + folders.setup_hint("comfyui") + "\n\n" + t(f"Es fehlt: {py}", f"Missing: {py}"))
        config.ensure_dirs()
        _install_nodes()
        log = self.log_path.open("a", encoding="utf-8", errors="replace")
        log.write(f"\n{'=' * 60}\nStart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        args = [str(py), "main.py", "--port", str(self.port), "--listen", "127.0.0.1",
                "--disable-auto-launch",
                # Seit ComfyUI 0.45.0 standardmaessig an: Cloud-Anmeldung und Partner-Token auf ComfyUIs eigener
                # Webseite. NVAI-open zeigt die nie und nutzt keine Partner-Knoten; aus, damit alles lokal bleibt.
                # --feature-flag kennt ComfyUI seit 0.42; aeltere Fassungen ohne diese Schluessel reichen sie wirkungslos
                # an ihre Webseite durch.
                "--feature-flag", "local_web_sso=false", "--feature-flag", "partner_node_token=false"]
        if config.MODEL_DIR_OVERRIDE:
            args += ["--models-directory", str(config.COMFY_MODEL_DIR)]
        from . import own_models
        if extra_paths := own_models.write_paths():  # Ordner eigener Modelle (seit 1.15.0)
            args += ["--extra-model-paths-config", str(extra_paths)]
        self.own_paths = own_models.stamp()
        env = None
        if mode:
            # Keine Karte, auf der PyTorch rechnet (gpu.cpu_mode, GitHub-Issue #3): ComfyUI rechnet auf dem Prozessor
            # (Ton, Prompt ausbauen; Bilder und Videos gehen dort ueber die Vulkan-Engine, sdcpp.py), und ROCm/CUDA
            # sehen die Karte nicht (sonst stuerzte torch.cuda.is_available auf einer RX 5700 XT ab).
            args.append("--cpu")
            env = {**os.environ, **gpu.CPU_ENV}
        elif gpu.multi_gpu():
            # Erst mit mehreren Karten eine feste Karte vorgeben; mit einer bleibt alles
            # wie vor 0.5. ComfyUI setzt daraus CUDA_VISIBLE_DEVICES (bzw. HIP_*).
            cards = str(gpu.device_for(self.role))
            if self.key == "pair":  # beide, die Hauptkarte zuerst (seit 1.17.0)
                with lanes.on_second():
                    cards += f",{gpu.device_for(self.role)}"
            args += ["--cuda-device", cards]
        elif gpu.vendor() == "amd" and (hip := gpu.hip_main_device()) is not None:
            # Unter Windows macht ComfyUI ohne Vorgabe Gerät 0 sichtbar. Auf AMD kann das die Radeon im Prozessor
            # sein; deshalb die HIP-Nummer der größten Karte (gpu.hip_devices fragt ROCm selbst).
            args += ["--cuda-device", str(hip)]
        if not mode and gpu.vendor() == "amd" and not gpu.simulated_card():
            # Radeon mit ROCm: ComfyUI (0.46 bis 0.50) pinnt unter Windows bis zu 40 % des Arbeitsspeichers und schaltet ab HIP 7.14
            # (ROCm 10) seine dynamische VRAM-Verwaltung (comfy-aimdo) ein. Auf einer RX 9060 XT brach Wan 2.2 A14B damit
            # beim Wechsel zum zweiten Experten ab („HostBuffer.read_file_slice failed“, GitHub-Issue #5, wie ComfyUI
            # #14250); ohne gepinnten Speicher lief derselbe Auftrag durch. Mit NVAI_SIMULATE_GPU rechnet ComfyUI auf der
            # echten NVIDIA-Karte und bleibt deshalb ohne den Schalter.
            args.append("--disable-pinned-memory")
            if start_options()["amd_defaults"]:
                # Seit 1.5.0: ComfyUIs Modell-Compiler (HIP-Graphen) aus. Auf ROCm kostete er rund 30 s je Schritt (ComfyUI
                # #17573, RX 7900 XTX), brach LTX mit „aimdo memory compile error“ ab (#17096, comfy-aimdo #129; so auch
                # LTX-2.5 auf der RX 9060 XT aus GitHub-Issue #5) und verdarb auf RDNA4 die Ausgabe eines Text-Encoders
                # (#16222). Langsamer wird nur das Prompt-Ausbauen (Text Token für Token).
                args.append("--disable-comfy-compiler")
                if sys.platform == "win32" and "GPU_RESOURCE_CACHE_SIZE" not in os.environ:
                    # Windows-HIP hält freigegebenen Grafikspeicher bis zu einem Achtel des VRAM als Cache, den es nicht als
                    # belegt meldet; ComfyUI plante damit, spätere Aufträge liefen in den geteilten Speicher (ComfyUI
                    # #16502: RX 9070 XT 36,5 statt 13,1 s/it, RX 9060 XT 2,27 → 8 s/it). 64 MiB wie in AMDs PR #17850.
                    env = {**(env or os.environ), "GPU_RESOURCE_CACHE_SIZE": "64"}
        if not mode and gpu.vendor() == "amd":
            from . import radeon_kernels
            if fast := radeon_kernels.environment():  # eigene Rechenkerne, auf dieser Karte geprüft (seit 1.18.0)
                env = {**(env or os.environ), **fast}
        if not mode:
            extra = start_options()
            if extra["args"] or extra["env"]:
                args += extra["args"]
                env = {**(env or os.environ), **extra["env"]}
        if self.key != "main":
            own = config.DATA_DIR / f"comfy-{self.key}"
            for flag, sub in (("--user-directory", "user"), ("--output-directory", "output"),
                              ("--temp-directory", "temp")):
                (own / sub).mkdir(parents=True, exist_ok=True)
                args += [flag, str(own / sub)]
        log.write(f"Args: {' '.join(args[1:])}\n")
        # Seit 1.6.0 auch die geänderten Umgebungsvariablen (AMD-Vorgaben, comfy_start.json) und für „Problem melden“
        changed = {k: v for k, v in (env or {}).items() if os.environ.get(k) != v}
        if changed:
            log.write(f"Env: {' '.join(f'{k}={v}' for k, v in sorted(changed.items()))}\n")
        self.launch = {"args": args[2:], "env": changed, "at": time.time()}
        log.flush()
        self._proc = subprocess.Popen(
            args,
            cwd=str(config.COMFY_ROOT),
            stdout=log,
            stderr=subprocess.STDOUT,
            env=env,
            # Ohne das oeffnet sich unter pythonw (installierte Fassung) ein Konsolenfenster.
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.ran = set()
        return self._proc

    def log_tail(self, lines: int = 40) -> str:
        return "\n".join(logtail.tail(self.log_path, lines))

    def stop(self) -> None:
        self.loaded = None
        self.ran = set()
        if self._proc is not None and self._proc.poll() is None:
            self._proc.terminate()
        self._proc = None

    async def shutdown(self, timeout: float = 20.0) -> None:
        """Wie stop(), wartet aber, bis der Prozess wirklich beendet ist (sein Grafikspeicher also frei). Schreibt er noch einen
        fertigen Clip (seit 1.16.0, _written), darf er das vorher beenden."""
        for _ in range(600):
            if not self.saving:
                break
            await asyncio.sleep(0.1)
        proc = self._proc
        self.stop()
        if proc is not None:
            try:
                await asyncio.to_thread(proc.wait, timeout)
            except subprocess.TimeoutExpired:
                proc.kill()

    async def wait_until_ready(self, timeout: float = 180.0) -> bool:
        """ComfyUI braucht beim ersten Start lange (Torch-Import, Modell-Scan)."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while loop.time() < deadline:
            if await self.is_running():
                return True
            if self._proc is not None and self._proc.poll() is not None:
                return False  # beendet, statt bis zum Ablauf zu warten
            await asyncio.sleep(1.5)
        return False

    async def ensure(self) -> None:
        """Laeuft er nicht, starten und warten. Wirft mit dem Log-Ende, wenn er nicht kommt."""
        if await self.is_running():
            if self.remote or not await self._paths_changed():
                return
            await self.shutdown()  # ein Ordner mit eigenen Modellen kam dazu: ComfyUI liest sie nur beim Start
        from . import card_change
        if reason := await asyncio.to_thread(card_change.blocker):  # andere Karte als bei der Einrichtung (seit 1.9.15)
            raise RuntimeError(reason)
        self.start()
        if not await self.wait_until_ready():
            raise self.not_started()

    async def _paths_changed(self) -> bool:
        """Kam seit dem Start ein Ordner mit eigenen Modellen dazu? Nur für ein von hier gestartetes ComfyUI: Ein fremdes oder
        übrig gebliebenes kann NVAI-open nicht beenden, das meldet dann selbst, dass es die Datei nicht kennt."""
        from . import own_models
        if self._proc is None:
            return False
        now, known = await asyncio.to_thread(own_models.roots), json.loads(self.own_paths or "{}")
        return any(not targets <= set(known.get(root, [])) for root, targets in now.items())

    def not_started(self) -> RuntimeError:
        from . import failure
        ended = self._proc is None or self._proc.poll() is not None
        return failure.Explained(failure.not_started("ComfyUI", logtail.last_run(self.log_path), ended))

    async def free_memory(self) -> None:
        """Modelle aus dem VRAM werfen -- vor dem Umschalten auf den 3D-Worker."""
        self.loaded = None
        try:
            async with httpx.AsyncClient(timeout=30.0) as c:
                await c.post(f"{self.url}/api/free", json={"unload_models": True, "free_memory": True})
        except (httpx.HTTPError, OSError):
            pass

    def began(self, prompt_id: str) -> None:
        self._runs.add(prompt_id)

    def ended(self, prompt_id: str) -> None:
        self._runs.discard(prompt_id)

    async def interrupt(self) -> bool:
        """Bricht die laufende Generierung ab. Ohne das rechnet ComfyUI weiter, auch
        wenn wir den Job-Task abbrechen -- die GPU bliebe belegt. Nur die eigenen Läufe: Mit demselben ComfyUI kann noch
        jemand rechnen, auf einem gemieteten Server etwa ein zweites NVAI-open."""
        if self._runs or self.remote:
            runs = list(self._runs)
            for prompt_id in runs:
                await _drop_prompt(self.url, prompt_id)
            return bool(runs)
        try:
            async with httpx.AsyncClient(timeout=15.0) as c:
                r = await c.post(f"{self.url}/api/interrupt")
                return r.status_code < 400
        except (httpx.HTTPError, OSError):
            return False


LOCAL = Backend("main", config.COMFY_URL, "image")
TEXT = Backend("text", config.COMFY_TEXT_URL, "text")
SECOND = Backend("second", config.COMFY_SECOND_URL, "image")  # zweite Spur auf der zweiten Karte (seit 1.16.0, lanes.py)
PAIR = Backend("pair", config.COMFY_PAIR_URL, "image")  # sieht beide Karten: MOSS-Image teilt sich auf (seit 1.17.0, jobs._claim_pair)
_far: Backend | None = None  # ComfyUI der aktiven Remote-GPU (setzt remote_backend.activate)


def main() -> Backend:
    """Das ComfyUI, das Bilder, Videos und Ton rechnet: auf diesem PC oder auf der aktiven Remote-GPU (seit 1.12.0). Was
    immer hier rechnet (remote.here: Sprache, 3D, Training, Bereich „Audio“ …), bekommt das auf diesem PC. In der zweiten
    Spur (seit 1.16.0) das ComfyUI der zweiten Karte."""
    if lanes.second.get():
        return SECOND
    if lanes.pair.get():
        return PAIR
    return _far if _far is not None and getattr(_far, "server_id", None) == remote.active_id() else LOCAL


def __getattr__(name: str) -> Any:
    if name == "MAIN":  # comfy.MAIN: überall sonst im Server, je Auftrag neu bestimmt
        return main()
    raise AttributeError(name)


def set_remote(backend: Backend | None) -> None:
    global _far
    _far = backend



def text_backend() -> Backend:
    """Wohin Textjobs (Upsampler) gehen: das eigene ComfyUI fuer Sprachmodelle, falls
    eingerichtet, sonst dasselbe wie fuer Bilder."""
    return TEXT if gpu.separate_text_backend() and not lanes.second.get() else main()


# Die bisherige Schnittstelle (ein ComfyUI) -- zeigt auf das Bild-Backend.
LOG_PATH = LOCAL.log_path


async def is_running(timeout: float = 2.0) -> bool:
    return await main().is_running(timeout)


async def system_stats(timeout: float = 5.0) -> dict[str, Any] | None:
    return await main().system_stats(timeout)


def start() -> subprocess.Popen:
    return main().start()


def log_tail(lines: int = 40) -> str:
    return main().log_tail(lines)


def stop() -> None:
    """Beendet alle ComfyUI-Prozesse von NVAI-open auf diesem PC."""
    LOCAL.stop()
    TEXT.stop()
    SECOND.stop()
    PAIR.stop()


async def wait_until_ready(timeout: float = 180.0) -> bool:
    return await main().wait_until_ready(timeout)


def set_loaded_model(name: str | None) -> None:
    main().loaded = name
    if name:
        main().ran.add(name)


def loaded_model() -> str | None:
    return main().loaded


async def free_memory() -> None:
    """Gibt den VRAM aller laufenden ComfyUI frei."""
    await main().free_memory()
    for other in (TEXT, SECOND):
        if other is not main() and await other.is_running(timeout=1.0):
            await other.free_memory()
    if PAIR is not main() and PAIR.process_alive() and not PAIR._runs:
        await PAIR.shutdown()  # steht nur für das nächste Bild bereit


async def interrupt() -> bool:
    return await main().interrupt()


async def list_checkpoints() -> list[str]:
    """Fragt ComfyUI, welche Checkpoints es tatsaechlich sieht."""
    try:
        async with httpx.AsyncClient(timeout=10.0) as c:
            r = await c.get(f"{main().url}/api/object_info/CheckpointLoaderSimple")
            r.raise_for_status()
            info = r.json()["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0]
            return list(info)
    except (httpx.HTTPError, OSError, KeyError, IndexError):
        return []


def stage_input(src: Path) -> str:
    """Legt ein Startbild dort ab, wo LoadImage es findet, und gibt den Namen zurueck.

    ComfyUI kennt nur seinen eigenen input/-Ordner. Statt die Datei ueber die
    Upload-API zu schieben, kopieren wir sie direkt -- beides laeuft auf derselben
    Maschine. Der Praefix haelt gleichnamige Quellbilder auseinander.
    """
    dest_dir = config.COMFY_ROOT / "input"
    dest_dir.mkdir(parents=True, exist_ok=True)

    # Kopien von vorgestern raeumen wir weg -- sonst waechst der Ordner mit jedem
    # Bild-zu-Video-Lauf. Was juenger ist, koennte noch in einem Job stecken.
    cutoff = time.time() - 24 * 3600
    for old in dest_dir.glob("nvai_*"):
        try:
            if old.is_file() and old.stat().st_mtime < cutoff:
                old.unlink()
        except OSError:
            pass

    name = f"nvai_{uuid.uuid4().hex[:8]}{src.suffix.lower() or '.png'}"
    # copyfile statt copy2: Die Kopie bekommt die jetzige Zeit. Mit copy2 trug sie das Datum der Quelle, und war
    # die aelter als einen Tag, loeschte das Aufraeumen oben sie beim naechsten Ablegen gleich wieder -- im selben
    # Auftrag (zweite Referenz, Endbild nach Startbild): "Invalid image file" (28.10.2026).
    shutil.copyfile(src, dest_dir / name)
    return name


# ----------------------------------------------------------- Ausfuehrung


async def run_workflow(
    workflow: dict[str, Any],
    on_progress: ProgressCb | None = None,
    timeout: float = 900.0,
    masters: list[Path] | None = None,
    on_rendered: Callable[[], None] | None = None,
) -> list[Path]:
    """Schickt einen Graphen an ComfyUI, verfolgt den Fortschritt und kopiert die
    Ergebnisse nach data/assets/. Gibt die lokalen Pfade zurueck; verlustfreie Master
    landen in `masters` (in derselben Reihenfolge wie die Videos). on_rendered (seit 1.16.0): kommt, sobald ComfyUI
    fertig gerechnet hat; die Dateien schreibt es dann im Hintergrund, und die Karte ist frei für den nächsten Auftrag."""
    # Für vram_guard (seit 1.9.11): Ohne Modellnamen (Pfade, die set_loaded_model(None) setzen) zählt der Lauf als
    # „anderes Modell“
    main().ran.add(main().loaded or "?")
    graph = _fresh_outputs(workflow)
    if gpu.vendor() == "amd" and not main().remote:
        from . import radeon_kernels
        await radeon_kernels.ready(graph, on_progress)
    await share_ltx_times(graph)
    await quick_images(graph)
    plain_decode(graph)
    backend = main()
    await quick_save(graph, later=on_rendered is not None and not backend.remote)
    if backend.remote:
        if on_progress:
            on_progress(0.0, t("überträgt die Eingaben", "transferring the inputs"))
        await backend.push_inputs(graph)
    try:
        files, _ = await _execute(graph, on_progress, timeout, backend.url, backend)
        if backend.remote and on_progress:
            on_progress(0.99, t("holt das Ergebnis vom Server", "fetching the result from the server"))
        if on_rendered is not None and not backend.remote:
            on_rendered()
        paths = await _collect([f for f in files if not f.get("master")])
        extra = [f for f in files if f.get("master")]
        if extra and masters is not None:
            # verschieben statt kopieren: ein Master hat bei 1080p einige hundert MB
            masters.extend(await _collect(extra, move=True))
    finally:
        if backend.remote:
            await asyncio.shield(backend.tidy())
    return paths


def _fresh_outputs(workflow: dict[str, Any]) -> dict[str, Any]:
    """Jeder Speicherknoten bekommt je Lauf einen eigenen Dateinamen. Sonst nimmt ComfyUI bei gleichem Graphen (fester
    Seed) die Ausgabe aus seinem Cache und meldet die Datei des ersten Laufs, die NVAI-open schon verschoben (Master)
    oder beim Aufraeumen von output/ geloescht hat: Fehler 404 statt Ergebnis. Die Rechenknoten davor kommen weiter aus
    dem Cache, nur das Speichern laeuft neu."""
    run = uuid.uuid4().hex[:6]
    out: dict[str, Any] = {}
    for nid, node in workflow.items():
        inputs = node.get("inputs") if isinstance(node, dict) else None
        if isinstance(inputs, dict) and isinstance(inputs.get("filename_prefix"), str):
            node = {**node, "inputs": {**inputs, "filename_prefix": f"{inputs['filename_prefix']}_{run}"}}
        out[nid] = node
    return out


def _clean_output() -> None:
    """ComfyUIs output/ aufraeumen: NVAI-open kopiert jedes Ergebnis in den Asset-Ordner, das Original bliebe sonst fuer
    immer liegen (auch nach dem Loeschen im Verlauf; in einer Installation waren es 3,6 GB). Was juenger als ein Tag
    ist, koennte noch ein laufender Auftrag abholen."""
    cutoff = time.time() - 24 * 3600
    for old in main().output_dir.glob("nvai*"):
        try:
            if old.is_file() and old.stat().st_mtime < cutoff:
                old.unlink()
        except OSError:
            pass


_nodes_seen: set[str] = set()


async def has_node(name: str) -> bool:
    """Kennt das laufende ComfyUI diesen Knoten? Eigene Knoten (comfy_nodes) kommen erst mit einem Neustart dazu."""
    key = f"{main().url}|{name}"
    if key in _nodes_seen:
        return True
    try:
        async with httpx.AsyncClient(timeout=5.0) as c:
            r = await c.get(f"{main().url}/api/object_info/{name}")
        known = r.status_code == 200 and name in r.json()
    except (httpx.HTTPError, ValueError):
        return False
    if known:
        _nodes_seen.add(key)
    return known


async def ends_a_graph(name: str) -> bool:
    """Darf ein Graph im laufenden ComfyUI mit diesem Knoten enden (OUTPUT_NODE)? Sonst lehnt es ihn ab."""
    try:
        async with httpx.AsyncClient(timeout=5.0) as c:
            r = await c.get(f"{main().url}/api/object_info/{name}")
        return r.status_code == 200 and bool((r.json().get(name) or {}).get("output_node"))
    except (httpx.HTTPError, ValueError, AttributeError):
        return False


async def run_text_workflow(workflow: dict[str, Any], timeout: float = 600.0) -> list[str]:
    """Wie run_workflow, liefert aber Textausgaben (PreviewAny) statt Dateien --
    gebraucht fuer den Prompt-Upsampler von FLUX 3. Laeuft auf dem Text-Backend."""
    backend = text_backend()
    await backend.ensure()
    backend.loaded = "Prompt-Upsampler"
    backend.ran.add("Prompt-Upsampler")
    if backend.remote:
        await backend.push_inputs(workflow)
    _, texts = await _execute(workflow, None, timeout, backend.url, backend)
    if backend.remote:
        await backend.tidy()
    return texts


# Knoten, die Schritte rechnen und dabei Fortschritt melden (je einer eine Stufe des Balkens)
STEP_NODES = ("KSampler", "KSamplerAdvanced", "SamplerCustom", "SamplerCustomAdvanced", "Kandinsky6Sampler", "MAGI2Sampler",
              "MAGI2Refiner")
MAGI_LAYERS = 40  # MAGI-2 meldet je Schicht statt je Schritt
# Knoten ohne eigenen Fortschritt, die eine Weile brauchen: was sie tun
QUIET_NODES = {"MAGI2W4A8TextEncode": ("liest den Prompt", "reading the prompt"),
               "MAGI2Decode": ("dekodiert Bild und Ton", "decoding picture and sound")}
# Dekodieren in Kacheln meldet eigene Schritte. Bis 1.12.0 zählten sie als neuer Durchgang: Der Balken sprang bei jedem
# LTX-Clip in 1080p nach dem letzten Schritt von 98 auf 53 % zurück und lief noch einmal hoch.
DECODE_NODES = ("NVAILTXDecode", "VAEDecodeTiled")


def _shares(workflow: dict[str, Any], stages: int) -> tuple[list[float], float]:
    """Anteile der Durchgänge am Balken und wo das Dekodieren beginnt (0 bis 1). Gemessen an LTX-2.5 in 1920 × 1088 mit
    Startbild (334 s): Durchgang 1 (halbe Größe) 44 s, Durchgang 2 154 s, Dekodieren 90 s; bei den übrigen Videomodellen
    dauert das Dekodieren nur wenige Sekunden."""
    kinds = {str(n.get("class_type", "")) for n in workflow.values()}
    ltx = any(k.startswith(("LTXV", "NVAILTX")) for k in kinds)
    decode = (0.25 if ltx else 0.05) if kinds & set(DECODE_NODES) else 0.0
    if "MAGI2Refiner" in kinds:  # MAGI-2 (1.15.0), 5 s in 1920 × 1088: acht Schritte 593 s, Refiner 166 s, Dekodieren 100 s
        return [0.69, 0.2], 0.89
    # „Bestes Bild“ von MiniMax H3 (seit 1.13.0): Durchgang 1 175 s, Durchgang 2 119 s. LTX-2.5 mit den eigenen Blöcken (1.16.0),
    # 5 s in 1080p mit DFR: 29 s, 50 s, Dekodieren 25 s
    weights = [1.0] + [(1.7 if LTX_FAST_NODE in kinds else 2.5) if "LTXVLatentUpsampler" in kinds else 0.7 if "MiniMaxH3LatentUpscaleWithModel" in kinds else 1.0] * (stages - 1)
    return [w * (1 - decode) / sum(weights) for w in weights], 1 - decode


# Zeitgrenze mit Fortschritt (13.12.2026): `timeout` gilt für einen Lauf ohne Lebenszeichen. Meldet ComfyUI danach
# noch etwas zu diesem Lauf (Schritte, Knoten), rechnet er weiter, bis STALL_S lang nichts mehr kommt (höchstens so
# lang wie `timeout`) oder HARD_CAP_S erreicht ist. Vorher brach ein Hauptbild einer Charakterkarte auf einer
# RX 9060 XT nach 1244 s hart ab, obwohl ComfyUI weiterrechnete (die Schätzung war zu niedrig); 20 Minuten Rechnung
# waren verloren, die GPU danach leer.
STALL_S = 20 * 60.0
HARD_CAP_S = 6 * 3600.0
OTHERS_S = 2 * 3600.0  # so lange darf ein Lauf auf der Remote-GPU hinter dem eines anderen NVAI-open warten


class _Deadline:
    """Wann ein Lauf als hängend gilt. Zeiten in Sekunden der Ereignisschleife."""

    def __init__(self, timeout: float, now: float, stall: float = STALL_S, cap: float = HARD_CAP_S) -> None:
        self.start = self.seen = now
        self.soft = now + timeout
        self.hard = now + max(timeout, cap)
        self.stall = min(stall, timeout)

    def alive(self, now: float) -> None:
        self.seen = now

    def wait(self, now: float) -> float | None:
        """Sekunden bis zur nächsten Prüfung; None = abgelaufen."""
        if now >= self.hard or (now >= self.soft and now - self.seen >= self.stall):
            return None
        until = self.soft if now < self.soft else self.seen + self.stall
        return max(0.5, min(until, self.hard) - now)

    def reason(self, now: float) -> str:
        if now >= self.hard:
            return t("Obergrenze", "upper limit")
        mins = f"{self.stall / 60:.0f}"
        return t(f"{mins} min ohne Fortschritt", f"{mins} min without progress")


def _rejected(body: str) -> str:
    """ComfyUI nimmt einen Graphen nicht an: der Wert, der nicht passt, statt 500 Zeichen JSON."""
    errors: list[tuple[str, str]] = []
    said = ""
    try:
        d = json.loads(body)
        said = str((d.get("error") or {}).get("message") or "")
        errors = [(str(e.get("type")), str(e.get("details") or e.get("message") or ""))
                  for n in (d.get("node_errors") or {}).values() for e in n.get("errors") or []]
    except (ValueError, AttributeError, TypeError):
        pass
    missing = [m.group(1) for kind, text in errors if kind == "value_not_in_list"
               and (m := re.match(r"\w+: '([^']+\.(?:safetensors|sft|gguf|ckpt|pth?|bin))' not in", text))]
    if missing:
        names = ", ".join(dict.fromkeys(missing))
        return t(f"ComfyUI sieht diese Modelldatei nicht: {names}. Liegt sie im richtigen Unterordner des Modellordners "
                 "(„Modelle“ → „Speicherorte“)? Fehlt sie, das Modell unter „Modelle“ noch einmal laden.",
                 f"ComfyUI does not see this model file: {names}. Is it in the right subfolder of the models folder "
                 "(\"Models\" → \"Storage locations\")? If it is missing, download the model again under \"Models\".")
    what = "; ".join(dict.fromkeys(x[:300] for _, x in errors if x)) or said or body[:500]
    return t(f"ComfyUI nimmt den Auftrag so nicht an: {what}", f"ComfyUI does not accept the job like this: {what}")


def begins_now() -> None:
    """Der laufende Auftrag rechnet erst jetzt, bis hierher wartete er auf ein anderes NVAI-open am selben Server. Das zählt nicht als
    Rechenzeit, aus ihr lernen die Schätzungen."""
    from . import db, jobs

    if job := jobs.current_job_id():
        db.update_job(job, started_at=time.time())


async def _execute(
    workflow: dict[str, Any],
    on_progress: ProgressCb | None,
    timeout: float,
    base_url: str,
    backend: Backend | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Gemeinsamer Kern: Graph abschicken, Websocket mitlesen, Datei- und Textausgaben
    einsammeln. Ist backend eine Remote-GPU und reißt die Verbindung zu ihr ab, rechnet sie weiter, und nach dem Wiederverbinden
    geht es dort weiter, wo der Lauf dann steht."""
    owner, backend = backend, backend if backend is not None and backend.remote else None
    client_id = uuid.uuid4().hex
    ws_url = base_url.replace("http://", "ws://").replace("https://", "wss://")

    # Mehrstufige Graphen (Hires-Fix, Wan 2.2 mit zwei Experten, LTX-2.5 mit zwei Stufen) haben mehr als einen
    # Sampler. ComfyUI zaehlt je Sampler bei 0 los -- ohne diese Aufteilung faellt der
    # Balken beim Uebergang zurueck. Die IDs vergeben wir aufsteigend in Laufreihenfolge.
    # Seit 0.5.42 nur Knoten, die wirklich Schritte rechnen: vorher zählte „KSamplerSelect“ (wählt nur den Sampler) mit,
    # SamplerCustomAdvanced (LTX-2.5) nicht, und der Balken sprang bei jedem LTX-Video von 98 auf 34 % zurück.
    sampler_ids = sorted(
        (nid for nid, n in workflow.items() if str(n.get("class_type", "")) in STEP_NODES),
        key=lambda x: int(x) if str(x).isdigit() else 0,
    )
    stages = max(1, len(sampler_ids))
    shares, decode_from = _shares(workflow, stages)
    last_idx = 0
    reached = 0.0  # der Balken läuft nie zurück
    # Der letzte Durchgang ist durch; ohne Sampler (nur noch dekodieren: fortgesetzt oder auf der zweiten Karte) von Anfang an
    sampled = not sampler_ids and any(str(n.get("class_type", "")) in DECODE_NODES for n in workflow.values())

    # ping_timeout (seit 9.12.2026): Mit den Vorgaben (Ping alle 20 s, 20 s Wartezeit) brach ein Bildauftrag nach 51 s mit
    # „1011 keepalive ping timeout“ ab, während ComfyUI kurz nicht antwortete; ComfyUI rechnete dabei weiter. Die
    # Gesamtzeit begrenzt `timeout` unten, ein beendetes ComfyUI schließt die Verbindung ohnehin.
    prompt_id = ""
    outputs: list[dict[str, Any]] = []
    texts: list[str] = []
    loop = asyncio.get_running_loop()
    deadline = _Deadline(timeout, loop.time())
    begun = waits = False  # Remote-GPU: Der eigene Lauf rechnet, oder er wartet noch auf ein anderes NVAI-open
    kernels: dict[str, bool] = {}  # welcher Teil gerade mit den eigenen Kernen rechnet (seit 1.19.0, own_kernels)

    async def watch(ws: Any) -> None:
        nonlocal prompt_id, last_idx, reached, sampled, begun, waits, deadline
        if prompt_id:  # nach einem Abriss wieder da: Ist der Lauf inzwischen fertig?
            if await _over(prompt_id, base_url):
                return
        else:
            async with httpx.AsyncClient(timeout=60.0) as http:
                r = await http.post(
                    f"{base_url}/api/prompt", json={"prompt": workflow, "client_id": client_id}
                )
                if r.status_code != 200:
                    raise RuntimeError(_rejected(r.text))
                prompt_id = r.json()["prompt_id"]
                if owner:
                    owner.began(prompt_id)
        try:
            while True:
                wait = deadline.wait(loop.time())
                if wait is None:
                    raise TimeoutError
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=wait)
                except TimeoutError:
                    continue  # nur prüfen, ob die Zeit abgelaufen ist (recv lässt sich gefahrlos abbrechen)
                if isinstance(raw, bytes):
                    continue  # Preview-Frames ignorieren wir
                msg = json.loads(raw)
                mtype, data = msg.get("type"), msg.get("data", {})
                if data.get("prompt_id") not in (None, prompt_id):
                    continue
                if data.get("prompt_id") == prompt_id:
                    deadline.alive(loop.time())  # Lebenszeichen dieses Laufs (nicht fremde Monitor-Meldungen)

                if backend and not begun:
                    if mtype == "status" and not waits:
                        left = ((data.get("status") or {}).get("exec_info") or {}).get("queue_remaining") or 0
                        if left > 1:  # der eigene und mindestens einer davor
                            waits = True
                            deadline = _Deadline(timeout + OTHERS_S, deadline.start)  # die Zeit des anderen geht nicht von der eigenen ab
                            if on_progress:
                                on_progress(0.0, t("wartet: Auf dem Server rechnet gerade ein anderes NVAI-open", "waiting: another NVAI-open is computing on the server"))
                    elif mtype == "execution_start":
                        begun = True
                        if waits:
                            deadline = _Deadline(timeout, loop.time())
                            begins_now()
                            if on_progress:
                                on_progress(0.0, t("startet", "starting"))
                if mtype == "progress" and on_progress:
                    mx = max(1, data.get("max", 1))
                    val = data.get("value", 0)
                    node = str(data.get("node"))
                    stage = t(f"Schritt {val}/{mx}", f"Step {val}/{mx}")
                    kind = str((workflow.get(node) or {}).get("class_type", ""))
                    if kind == "MAGI2Sampler":
                        steps = max(1, mx // MAGI_LAYERS)
                        now_at = min(steps, val // MAGI_LAYERS + 1)
                        stage = t(f"Schritt {now_at}/{steps}", f"Step {now_at}/{steps}")
                    elif kind == "MAGI2Refiner":
                        stage = t(f"Refiner {100 * val // mx} %", f"refiner {100 * val // mx}%")
                    if sampled and node not in sampler_ids and str(
                            (workflow.get(node) or {}).get("class_type", "")) in DECODE_NODES:
                        reached = max(reached, decode_from + (1 - decode_from) * val / mx)
                        on_progress(reached, t(f"Bilder dekodieren · {stage}", f"Decoding the frames · {stage}")
                                    + (own_kernels.MARK if kernels.get("decode") else ""))
                        continue
                    # Fortschritt anderer Knoten gehört zur laufenden Stufe
                    idx = sampler_ids.index(node) if node in sampler_ids else last_idx
                    last_idx = idx
                    sampled = sampled or (node in sampler_ids and idx == stages - 1 and val >= mx)
                    if stages > 1:
                        stage = t(f"Durchgang {idx + 1}/{stages} · {stage}",
                                  f"Pass {idx + 1}/{stages} · {stage}")
                    reached = max(reached, sum(shares[:idx]) + shares[idx] * val / mx)
                    on_progress(reached, stage + (own_kernels.MARK if kernels.get("steps") and node in sampler_ids else ""))
                elif mtype == "executing" and on_progress and (
                        doing := QUIET_NODES.get(str((workflow.get(str(data.get("node"))) or {}).get("class_type", "")))):
                    reached = max(reached, decode_from if sampled else 0.0)
                    on_progress(reached, t(*doing))
                elif mtype == "executed":
                    outputs.extend(_files_from_output(data.get("output") or {}))
                    texts.extend(_texts_from_output(data.get("output") or {}))
                elif mtype == "nvai_attention":
                    _attention_reports.setdefault(str(data.get("tag") or ""), []).append(data)
                elif mtype == "nvai_kernels":
                    own_kernels.told(data, kernels)
                elif mtype == "execution_error":
                    raise RuntimeError(_explain(data.get(
                        "exception_message", t("ComfyUI-Fehler", "ComfyUI error"))))
                elif mtype == "executing" and data.get("node") is None:
                    break
        except TimeoutError as exc:
            # Sonst rechnete ComfyUI weiter: die GPU bliebe belegt, und der naechste Auftrag stuende unsichtbar dahinter
            await _drop_prompt(base_url, prompt_id)
            now = loop.time()
            why = deadline.reason(now)
            took = now - deadline.start
            raise RuntimeError(t(f"Nach {took / 60:.0f} min abgebrochen ({why}). Lief nebenbei etwas auf der Grafikkarte? "
                                 "Noch einmal starten; ein kleineres Format oder ein kürzerer Clip rechnet schneller.",
                                 f"Stopped after {took / 60:.0f} min ({why}). Was something else using the graphics card? "
                                 "Start again; a smaller size or a shorter clip computes faster.")) from exc
        except asyncio.CancelledError:
            await _drop_prompt(base_url, prompt_id)  # auch ein noch wartender Lauf soll nicht spaeter rechnen
            raise

    try:
        while True:
            try:
                async with websockets.connect(f"{ws_url}/ws?clientId={client_id}", max_size=None,
                                              ping_timeout=60 if backend else 300) as ws:
                    await watch(ws)
                break
            except (websockets.ConnectionClosed, httpx.TransportError, OSError) as exc:
                if backend is None or not prompt_id:
                    raise
                if on_progress:
                    on_progress(last_idx / stages, t("Verbindung unterbrochen, der Server rechnet weiter",
                                                     "connection interrupted, the server keeps computing"))
                if not await backend.recover():
                    await backend.pull_log()
                    raise RuntimeError(t(
                        "Die Verbindung zur Remote-GPU ist abgerissen und kam nicht wieder, oder ComfyUI ist dort beendet.",
                        "The connection to the remote GPU was lost and did not come back, or ComfyUI has ended there.")) from exc
                outputs.clear()  # nach dem Wiederverbinden zählt der ganze Verlauf des Laufs
                texts.clear()
    finally:
        if owner:
            owner.ended(prompt_id)

    # Fallback, falls die WS-Nachricht verpasst wurde -- oder ComfyUI die Ausgabe aus
    # seinem Cache nahm und deshalb gar kein "executed" schickte.
    if not outputs and not texts:
        outputs, texts = await _outputs_from_history(prompt_id, base_url)

    return outputs, texts


async def _over(prompt_id: str, base_url: str) -> bool:
    """Ist der Lauf auf der Remote-GPU fertig? Ein Fehler von dort wird hier zum Fehler des Auftrags."""
    async with httpx.AsyncClient(timeout=30.0) as c:
        hist = (await c.get(f"{base_url}/api/history/{prompt_id}")).json().get(prompt_id)
    if not hist:
        return False
    for kind, data in (hist.get("status") or {}).get("messages") or []:
        if kind == "execution_error":
            raise RuntimeError(_explain(data.get("exception_message", t("ComfyUI-Fehler", "ComfyUI error"))))
    return True


async def _drop_prompt(base_url: str, prompt_id: str) -> None:
    """Einen eigenen Lauf in ComfyUI beenden: aus der Warteschlange nehmen und, falls er schon rechnet, gezielt nur
    diesen unterbrechen (ComfyUI ab 0.4x nimmt prompt_id an /interrupt)."""
    try:
        async with httpx.AsyncClient(timeout=5.0) as c:
            await c.post(f"{base_url}/api/queue", json={"delete": [prompt_id]})
            await c.post(f"{base_url}/api/interrupt", json={"prompt_id": prompt_id})
    except (httpx.HTTPError, OSError):
        pass


def _texts_from_output(node_output: dict[str, Any]) -> list[str]:
    """Textausgaben eines Nodes -- PreviewAny meldet sie unter "text"."""
    return [s for s in node_output.get("text") or [] if isinstance(s, str)]


def _files_from_output(node_output: dict[str, Any]) -> list[dict[str, Any]]:
    """Sammelt Dateiverweise aus einem Node-Output. Je nach Save-Node heisst der
    Schluessel images, audio, video oder 3d -- wir nehmen alles, was wie eine
    Datei aussieht. Ausser Eingaben: LoadVideo meldet sein Eingangsvideo als
    Vorschau mit type "input" (Latent-Kette, 0.5.17), das ist kein Ergebnis."""
    found: list[dict[str, Any]] = []
    for key in OUTPUT_KEYS:
        for item in node_output.get(key) or []:
            if isinstance(item, dict) and "filename" in item and item.get("type") != "input":
                found.append(item)
    for item in node_output.get(MASTER_KEY) or []:
        if isinstance(item, dict) and "filename" in item:
            found.append({**item, "master": True})
    return found


async def _outputs_from_history(prompt_id: str, base_url: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Fallback, falls die WS-Nachricht verpasst wurde."""
    async with httpx.AsyncClient(timeout=30.0) as c:
        r = await c.get(f"{base_url}/api/history/{prompt_id}")
        if r.status_code != 200:
            return [], []
        hist = r.json().get(prompt_id, {})
    files: list[dict[str, Any]] = []
    texts: list[str] = []
    for node_out in hist.get("outputs", {}).values():
        files.extend(_files_from_output(node_out))
        texts.extend(_texts_from_output(node_out))
    return files, texts


async def _collect(images: list[dict[str, Any]], move: bool = False) -> list[Path]:
    """Holt die Dateien aus ComfyUI und legt sie in data/assets/ ab (mit move verschoben statt kopiert)."""
    config.ensure_dirs()
    if main().remote:
        wanted = [(img, cleanup.expect(config.ASSET_DIR / f"{uuid.uuid4().hex[:12]}_{img['filename']}")) for img in images
                  if img.get("type") != "temp"]
        await main().fetch(wanted)
        return [dest for _, dest in wanted]
    _clean_output()
    paths: list[Path] = []
    async with httpx.AsyncClient(timeout=120.0) as c:
        for img in images:
            if img.get("type") == "temp":
                continue
            src = main().output_dir / (img.get("subfolder") or "") / img["filename"]
            dest = cleanup.expect(config.ASSET_DIR / f"{uuid.uuid4().hex[:12]}_{img['filename']}")
            if img.get("later"):
                await _written(src)
            if src.exists():
                # im eigenen Thread: Die verlustfreie Kopie hat oft über 100 MB, und bis 1.15.0 stand der Server so lange still
                await asyncio.to_thread(shutil.move if move else shutil.copy2, src, dest)
            else:
                r = await c.get(
                    f"{main().url}/api/view",
                    params={
                        "filename": img["filename"],
                        "subfolder": img.get("subfolder", ""),
                        "type": img.get("type", "output"),
                    },
                )
                r.raise_for_status()
                dest.write_bytes(r.content)
            paths.append(dest)
    return paths

async def tag_attention(graph: dict[str, Any], tag: str) -> bool:
    """INT8-Attention im Graphen (ModelAttentionBackend mit „comfy kitchen attention“) durch den zählenden Knoten
    ersetzen (seit 1.8.3). Kennt das laufende ComfyUI ihn noch nicht (eigene Knoten erst nach einem Neustart), bleibt
    der Graph, wie er ist. True, wenn ersetzt wurde: dann liefert attention_meta(tag) den Bericht."""
    nodes = [n for n in graph.values() if n.get("class_type") == "ModelAttentionBackend"
             and (n.get("inputs") or {}).get("attention") == "comfy kitchen attention"]
    if not nodes or not await has_node(ATTENTION_NODE):
        return False
    for n in nodes:
        n["class_type"] = ATTENTION_NODE
        n["inputs"]["tag"] = tag
    _attention_reports.pop(tag, None)
    return True


MASK_CHUNK_NODE = "NVAIMaskedAttentionChunks"
_GUIDERS = ("LTXVDualCFGGuider", "CFGGuider", "BasicGuider")


def _needs_mask_chunks() -> bool:
    """Radeons (ROCm) bekommen den Knoten; NVAI_MASK_CHUNKS=1 erzwingt ihn zum Testen, =0 schaltet ihn ab."""
    import os

    forced = os.getenv("NVAI_MASK_CHUNKS")
    if forced in ("0", "1"):
        return forced == "1"
    return gpu.vendor() == "amd" and not gpu.cpu_mode()


async def chunk_masked_attention(graph: dict[str, Any]) -> bool:
    """Seit 1.9.8: In Graphen mit Guide-Maske (LTXVAddGuide mit Stärke ungleich 1: Endbild, Schleife) auf Radeons den
    Knoten setzen, der maskierte Attention in Stücke teilt (comfy_nodes/nvai_mask_chunks.py). Grund: Auf einer RX
    9060 XT brach die Schleife in `_attention_with_guide_mask` ab (#5), bei 704 x 1280 mit 193 Bildern wären es 16,7 Mrd.
    Maskenelemente je Aufruf. Ohne Guide-Maske, auf NVIDIA und mit einem ComfyUI ohne den Knoten bleibt der Graph.
    Seit 1.16.0 entsteht die Maske bei Endbild und Schleife gar nicht mehr (NVAIFullGuides)."""
    if not _needs_mask_chunks() or any(n.get("class_type") == "NVAIFullGuides" for n in graph.values()):
        return False
    guides = [n for n in graph.values() if n.get("class_type") == "LTXVAddGuide"
              and float((n.get("inputs") or {}).get("strength", 1.0)) != 1.0]
    guiders = [n for n in graph.values() if n.get("class_type") in _GUIDERS and "model" in (n.get("inputs") or {})]
    if not guides or not guiders or not await has_node(MASK_CHUNK_NODE):
        return False
    done: dict[str, str] = {}
    for g in guiders:
        src = g["inputs"]["model"]
        key = repr(src)
        if key not in done:
            nid = str(max(int(k) for k in graph if str(k).isdigit()) + 1)
            graph[nid] = {"class_type": MASK_CHUNK_NODE, "inputs": {"model": src, "max_elements": 2 ** 30}}
            done[key] = nid
        g["inputs"]["model"] = [done[key], 0]
    return True


LTX_TIME_NODE = "NVAILTXTimesteps"
LTX_FAST_NODE = "NVAILTXFast"  # seit 1.16.0, comfy_nodes/nvai_ltx_fast.py: rechnet auf NVIDIA ab RTX 30, sonst reicht er durch


async def share_ltx_times(graph: dict[str, Any]) -> bool:
    """Seit 1.10.0, in run_workflow für jeden Graphen mit LTX: vor den Abtastern der Knoten, der die Zeitwerte einmal je
    Rauschpegel statt einmal je Bildfeld hält (comfy_nodes/nvai_ltx_time.py). Mit einer Führung in halber Größe (DFR,
    Union-Control, Layout) oder einer Maske belegten sie bei 1920 × 1088 und 121 Bildern 5,8 GB, und auf 16 GB lagerte
    Windows aus. Der Graph kommt aus _fresh_outputs: geänderte Knoten werden ersetzt, nicht verändert, sonst zeigte der
    ursprüngliche (für einen zweiten Versuch) auf einen Knoten, den er nicht hat. NVAI_LTX_TIMES=0 schaltet ab.
    Dahinter seit 1.16.0 NVAILTXFast (NVAI_LTX_BLOCKS=0 schaltet ihn ab, own_kernels=false seit 1.19.0 für einen Auftrag)."""
    if os.getenv("NVAI_LTX_TIMES") == "0" \
            or not any(str(n.get("class_type") or "").startswith(("LTX", "EmptyLTX")) for n in graph.values()):
        return False
    guiders = [k for k, n in graph.items() if n.get("class_type") in _GUIDERS and "model" in (n.get("inputs") or {})]
    if not guiders or not await has_node(LTX_TIME_NODE):
        return False
    fast = os.getenv("NVAI_LTX_BLOCKS") != "0" and await has_node(LTX_FAST_NODE)
    if fast and not own_kernels.wanted():
        own_kernels.skipped()
        fast = False
    done: dict[str, str] = {}
    for k in guiders:
        g = graph[k]
        src = g["inputs"]["model"]
        key = repr(src)
        if key not in done:
            nid = str(max((int(i) for i in graph if str(i).isdigit()), default=0) + 1)
            graph[nid] = {"class_type": LTX_TIME_NODE, "inputs": {"model": src}}
            if fast:
                graph[str(int(nid) + 1)] = {"class_type": LTX_FAST_NODE, "inputs": {"model": [nid, 0]}}
                nid = str(int(nid) + 1)
            done[key] = nid
        graph[k] = {**g, "inputs": {**g["inputs"], "model": [done[key], 0]}}
    return True


IMAGE_FAST_NODE = "NVAIImageFast"  # seit 1.16.0, comfy_nodes/nvai_image_fast.py: rechnet NVFP4-Dateien auf NVIDIA ab RTX 30, sonst reicht er durch
_IMAGE_FAST_CLIPS = ("qwen_image", "flux3", "krea2")


async def quick_images(graph: dict[str, Any]) -> bool:
    """Seit 1.16.0, in run_workflow für jeden Graphen: Qwen-Image, FLUX 3 und Krea 2 rechnen ihre Blöcke mit eigenen Kernen. Der Knoten sitzt als
    letzter vor dem Abtaster, damit er auch die LoRAs sieht. NVAI_IMAGE_FAST=0 schaltet ab, own_kernels=false (seit 1.19.0) für einen Auftrag."""
    if os.getenv("NVAI_IMAGE_FAST") == "0" or not any(
            n.get("class_type") == "CLIPLoader" and n["inputs"].get("type") in _IMAGE_FAST_CLIPS for n in graph.values()):
        return False
    users = [k for k, n in graph.items() if n.get("class_type") in ("KSampler", "SamplerCustom", "CFGGuider") and "model" in n["inputs"]]
    if not users or not await has_node(IMAGE_FAST_NODE):
        return False
    if not own_kernels.wanted():
        own_kernels.skipped()
        return False
    done: dict[str, str] = {}
    for k in users:
        src = graph[k]["inputs"]["model"]
        key = repr(src)
        if key not in done:
            done[key] = str(max((int(i) for i in graph if str(i).isdigit()), default=0) + 1)
            graph[done[key]] = {"class_type": IMAGE_FAST_NODE, "inputs": {"model": src}}
        graph[k] = {**graph[k], "inputs": {**graph[k]["inputs"], "model": [done[key], 0]}}
    return True


def plain_decode(graph: dict[str, Any]) -> bool:
    """Eigene Kerne abgewählt (seit 1.19.0): Der Dekoder von LTX-2.5 rechnet auf ComfyUIs Weg. Ein älterer Knoten kennt die Angabe nicht
    und übergeht sie."""
    mine = [] if own_kernels.wanted() else [k for k, n in graph.items() if n.get("class_type") == "NVAILTXDecode"]
    for k in mine:
        graph[k] = {**graph[k], "inputs": {**graph[k]["inputs"], "own_kernels": False}}
        own_kernels.skipped()
    return bool(mine)


SAVE_NODE = "NVAISaveVideo"


async def quick_save(graph: dict[str, Any], later: bool = False) -> bool:
    """Seit 1.16.0, in run_workflow für jeden Graphen: MP4 mit H.264 schreibt unser Knoten (comfy_nodes/nvai_video.py), gleiche
    Bilder in der halben Zeit und neben der verlustfreien Kopie her: 1080p, 5 s rund 4 statt 10 s. NVAI_SAVE=0 schaltet ab.
    later: beide schreiben im Hintergrund, der Graph endet ohne sie (_written wartet auf die Dateien)."""
    plain = {"video", "filename_prefix", "format", "format.codec", "format.codec.encoding", "format.codec.encoding.crf"}
    mine = [k for k, n in graph.items() if n.get("class_type") == "SaveVideo" and set(n["inputs"]) <= plain
            and n["inputs"].get("format") == "mp4" and n["inputs"].get("format.codec") == "h264"]
    if not mine or os.getenv("NVAI_SAVE") == "0" or not await has_node(SAVE_NODE):
        return False
    for k in mine:
        i = graph[k]["inputs"]
        graph[k] = {"class_type": SAVE_NODE, "inputs": {"video": i["video"], "filename_prefix": i["filename_prefix"],
                                                        "crf": float(i.get("format.codec.encoding.crf", 18.0)), "later": later}}
    if later:
        for n in graph.values():
            if n.get("class_type") == "NVAISaveMaster":
                n["inputs"] = {**n["inputs"], "later": True}
    return True


async def _written(src: Path) -> None:
    """Auf eine Datei warten, die ComfyUI noch im Hintergrund schreibt (nvai_video._write): Sie bekommt ihren Namen erst, wenn sie
    fertig ist. Ein Fehler dabei steht in <Datei>.error."""
    backend, failed, looks = main(), src.with_name(src.name + ".error"), 0
    backend.saving += 1
    try:
        while not src.exists():
            if failed.exists():
                await asyncio.sleep(0.05)  # der Grund kann gerade erst geschrieben werden
                reason = failed.read_text(encoding="utf-8", errors="replace").strip()
                failed.unlink(missing_ok=True)
                raise RuntimeError(t(f"Das Video ließ sich nicht speichern: {reason}", f"The video could not be saved: {reason}"))
            looks += 1
            if looks % 50 == 0 and not await backend.is_running():
                raise RuntimeError(t("ComfyUI wurde beendet, bevor der Clip gespeichert war.",
                                     "ComfyUI ended before the clip was saved."))
            await asyncio.sleep(0.1)
    finally:
        backend.saving -= 1


def attention_meta(tag: str) -> dict[str, Any]:
    """Was der zählende Knoten gemeldet hat, zusammengefasst über alle Durchgänge (LTX-2.5 zwei Stufen, Wan 2.2 A14B
    zwei Experten): {"int8_attention_check": {"ran", "int8_calls", "pytorch_calls", "errors", "error", "passes",
    "sampling_s"}}.
    Leer, wenn nichts kam (etwa ein Lauf ganz aus ComfyUIs Zwischenspeicher)."""
    reps = _attention_reports.pop(tag, [])
    if not reps:
        return {}
    calls = sum(int(r.get("int8_calls") or 0) for r in reps)
    check = {"ran": calls > 0, "int8_calls": calls,
             "pytorch_calls": sum(int(r.get("pytorch_calls") or 0) for r in reps),
             "errors": sum(int(r.get("errors") or 0) for r in reps), "passes": len(reps),
             "backend": str(reps[0].get("backend") or ""),
             # reine Abtastzeit aller Durchgänge: Der Rest der Laufzeit ist Laden, Text-Encoder und Dekodieren
             "sampling_s": round(sum(float(r.get("seconds") or 0) for r in reps), 1)}
    err = next((str(r["error"]) for r in reps if r.get("error")), "")
    if err:
        check["error"] = err
    return {"int8_attention_check": check}
