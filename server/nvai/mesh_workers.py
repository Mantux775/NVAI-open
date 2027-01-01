"""Clients fuer die Worker-Prozesse: Mesh-Worker (TripoSG, TRELLIS.2) und seit 0.5.21 die Sprecherstimme
(Qwen3-TTS, seit 1.9.8 dazu Chatterbox fuer Stimmen aus Aufnahmen in 19 Sprachen).

Alle laufen als eigener Prozess mit eigenem venv und sprechen dieselbe kleine
HTTP-Schnittstelle (/health, /generate, /unload; Qwen3-TTS dazu /cancel). Deshalb eine Klasse statt
fast identischer Module.

Warum ueberhaupt eigene Prozesse: Die Modelle brauchen unvereinbare torch- und
CUDA-Kombinationen und teils selbst kompilierte CUDA-Extensions. ComfyUI bleibt
davon unberuehrt.
"""
from __future__ import annotations

import asyncio
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable

import httpx

from . import config, gpu, logtail, remote
from .i18n import t

WORKER_DIR = Path(__file__).resolve().parent.parent / "workers"


class WorkerError(RuntimeError):
    """Fehlerantwort eines Workers mit HTTP-Status (Jeveration: 507 = zu wenig Grafikspeicher)."""

    def __init__(self, message: str, status: int) -> None:
        super().__init__(message)
        self.status = status


class MeshWorker:
    """Ein Bild-zu-Mesh-Worker als Kindprozess."""

    def __init__(
        self,
        key: str,
        name: str,
        repo_root: Path,
        script: str,
        port: int,
        env_prefix: str,
        package_dir: str,
        role: str = "mesh",
        extra_env: Callable[[], dict[str, str]] | None = None,
    ) -> None:
        self.key = key
        self.name = name
        self.repo_root = repo_root
        self.script = WORKER_DIR / script
        self.port = port
        self.env_prefix = env_prefix
        self.package_dir = package_dir
        self.role = role  # welche Karte (gpu.ROLES): 3D auf der 3D-Karte, die Stimme auf der fuer Bild/Video/Ton
        self.extra_env = extra_env
        self.log_path = config.DATA_DIR / f"{key}.log"
        self._proc: subprocess.Popen | None = None
        self._started_at: float | None = None
        # Mit mehreren Karten (seit 1.17.0): die Nummer der Karte, auf der sein Prozess rechnet
        self.card: int | None = None
        # Sprache: ein Auftrag zur Zeit, auch wenn ein sprechendes Foto und eine Zeile der zweiten Karte zusammenkommen
        self.lock = asyncio.Lock()
        self.job: str | None = None    # Auftrag, für den er gerade rechnet: nur dessen Abbruch hält ihn an
        self.holds: str | None = None  # Modell, das er geladen hat (nach einem Auftrag), None nach dem Entladen

    # ------------------------------------------------------------ Zustand

    def alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def wanted_card(self) -> int | None:
        """Die Karte, auf der er hier und jetzt rechnen soll (in der zweiten Spur die zweite). None mit einer einzigen."""
        with remote.here():
            return gpu.index_for(self.role) if gpu.multi_gpu() and not gpu.cpu_mode() else None

    def sits_on(self) -> int:
        """Die Karte, die er belegt; läuft er nicht, die seiner Aufgabe."""
        return self.card if self.alive() and self.card is not None else gpu.assignment()[self.role]

    def elsewhere(self) -> bool:
        """Läuft sein Prozess auf einer anderen Karte, als er jetzt soll? Dann muss er neu starten."""
        return self.alive() and self.card != self.wanted_card()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def python(self) -> Path:
        venv = self.repo_root / ".venv"
        return venv / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")

    def is_set_up(self) -> bool:
        return self.python().exists() and (self.repo_root / self.package_dir).is_dir()

    def setup_hint(self) -> str:
        """Der Satz, wenn der Worker fehlt: was fehlt und wie man es einrichtet."""
        from . import folders
        hint = folders.setup_hint(self.key)
        return hint if self.name in hint or hint.startswith("3D") else t(
            f"{self.name} ist nicht eingerichtet. {hint}", f"{self.name} is not set up. {hint}")

    async def _port_open(self, timeout: float = 0.25) -> bool:
        """Schneller Portcheck. Unter Windows wartet ein Verbindungsversuch auf einen geschlossenen Port rund 2 s
        (gemessen 2.11.2026: 2,0-2,1 s je Worker); _ensure_backend fragt vor jedem Bild-, Video- und Tonauftrag alle
        Worker, das kostete 4-6 s je Auftrag. Ein laufender Worker nimmt die Verbindung sofort an."""
        try:
            _, writer = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", self.port), timeout)
        except (OSError, asyncio.TimeoutError):
            return False
        writer.close()
        try:
            await writer.wait_closed()
        except OSError:
            pass
        return True

    async def is_running(self, timeout: float = 2.0) -> bool:
        if not await self._port_open():
            return False
        try:
            async with httpx.AsyncClient(timeout=timeout) as c:
                return (await c.get(f"{self.url}/health")).status_code == 200
        except (httpx.HTTPError, OSError):
            return False

    async def health(self, timeout: float = 5.0) -> dict[str, Any] | None:
        try:
            async with httpx.AsyncClient(timeout=timeout) as c:
                r = await c.get(f"{self.url}/health")
                r.raise_for_status()
                return r.json()
        except (httpx.HTTPError, OSError):
            return None

    # ------------------------------------------------------------- Prozess

    def _code_is_newer(self) -> bool:
        """Wurde der Worker-Code geaendert, seit der Prozess laeuft?

        Ein laufender Worker haelt seinen Code im Speicher -- Aenderungen wirken
        erst nach einem Neustart. Das einmal zu uebersehen kostet leicht eine
        Stunde Fehlersuche an einem Ergebnis, das mit altem Code entstand.
        """
        if self._started_at is None:
            return False
        newest = self.script.stat().st_mtime
        pkg = self.repo_root / self.package_dir
        if pkg.is_dir():
            for p in pkg.rglob("*.py"):
                newest = max(newest, p.stat().st_mtime)
        return newest > self._started_at

    def start(self, model_dir: Path) -> subprocess.Popen:
        if self.alive():
            if self._code_is_newer():
                print(f"[{self.name}] Code neuer als der laufende Prozess -- Neustart",
                      flush=True)
                self.stop()
            elif self.elsewhere():
                self.stop()
            else:
                return self._proc
        py = self.python()
        if not py.exists():
            raise RuntimeError(self.setup_hint())
        config.ensure_dirs()
        # Ausgabe in eine Datei, nicht in eine Pipe: die liefe sonst voll und
        # der Prozess blockierte beim Schreiben.
        log = self.log_path.open("a", encoding="utf-8", errors="replace")
        log.write(f"\n{'=' * 60}\nStart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        log.flush()

        import os

        env = dict(os.environ)
        env.pop("PYTHONPATH", None)  # sonst zieht der Worker Pakete aus dem falschen venv
        env[f"{self.env_prefix}_ROOT"] = str(self.repo_root)
        env[f"{self.env_prefix}_MODEL"] = str(model_dir)
        env[f"{self.env_prefix}_PORT"] = str(self.port)
        with remote.here():  # Worker rechnen immer auf diesem PC
            if gpu.cpu_mode():
                env.update(gpu.CPU_ENV)   # keine nutzbare Karte: der Worker meldet das selbst (Qwen3-TTS: 503)
            elif gpu.multi_gpu():
                # Mehrere Karten (experimentell seit 0.5): der Worker sieht nur seine.
                env["CUDA_VISIBLE_DEVICES"] = str(gpu.device_for(self.role))
            if self.extra_env is not None:
                env.update(self.extra_env())
        self.card, self.holds = self.wanted_card(), None

        self._proc = subprocess.Popen(
            [str(py), str(self.script)],
            cwd=str(self.repo_root),
            stdout=log,
            stderr=subprocess.STDOUT,
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self._started_at = time.time()
        return self._proc

    def stop(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        self._proc = None
        self._started_at = None
        self.holds = None

    def log_tail(self, lines: int = 40) -> str:
        return "\n".join(logtail.tail(self.log_path, lines))

    async def wait_until_ready(self, timeout: float = 420.0) -> bool:
        """Erster Start dauert: Torch-Import plus mehrere GB Modell von Platte."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while loop.time() < deadline:
            if await self.is_running():
                return True
            if self._proc is not None and self._proc.poll() is not None:
                raise self.not_started()
            await asyncio.sleep(0.5)  # eine Stimme ist nach 3 s bereit
        return False

    def not_started(self) -> RuntimeError:
        from . import failure
        ended = self._proc is None or self._proc.poll() is not None
        return failure.Explained(failure.not_started(self.name, logtail.last_run(self.log_path), ended))

    async def unload(self) -> None:
        self.holds = None
        try:
            async with httpx.AsyncClient(timeout=60.0) as c:
                await c.post(f"{self.url}/unload")
        except (httpx.HTTPError, OSError):
            pass

    async def cancel(self) -> bool:
        """Laufenden Auftrag anhalten, ohne den Prozess zu beenden (nur Worker mit /cancel, z. B. Qwen3-TTS)."""
        try:
            async with httpx.AsyncClient(timeout=5.0) as c:
                return (await c.post(f"{self.url}/cancel")).status_code == 200
        except (httpx.HTTPError, OSError):
            return False

    # ---------------------------------------------------------- Generierung

    async def _crash_text(self) -> str | None:
        """Riss die Verbindung ab, weil der Prozess abgestürzt ist (Treiber, Grafikkarte)? Dann eine Meldung mit den
        letzten Logzeilen statt „Server disconnected“; None, wenn er noch läuft oder absichtlich beendet wurde."""
        proc = self._proc
        if proc is None:
            return None
        for _ in range(20):  # das Prozessende kommt manchmal kurz nach dem Abriss
            if proc.poll() is not None:
                break
            await asyncio.sleep(0.1)
        await asyncio.sleep(0.3)  # beim Abbrechen setzt stop() _proc gleich nach dem Prozessende auf None
        if self._proc is not proc or proc.poll() is None:
            return None
        from . import failure
        return failure.crashed(self.name, logtail.last_run(self.log_path))  # nur dieser Lauf, nicht der davor

    async def generate(self, payload: dict[str, Any], timeout: float = 2400.0) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=timeout) as c:
            try:
                r = await c.post(f"{self.url}/generate", json=payload)
            except httpx.TransportError as exc:
                crash = None if isinstance(exc, httpx.TimeoutException) else await self._crash_text()
                if crash is None:
                    raise
                err = WorkerError(crash, 500)
                err.explained = True  # der Text sagt schon, was los ist (failure.text)
                raise err from exc
            if r.status_code >= 400:
                detail = r.text
                if r.headers.get("content-type", "").startswith("application/json"):
                    detail = r.json().get("detail", r.text)
                raise WorkerError(f"{self.name}: {detail}", r.status_code)
            return r.json()


TRIPOSG = MeshWorker(
    key="triposg",
    name="TripoSG",
    repo_root=config.TRIPOSG_ROOT,
    script="triposg_worker.py",
    port=8200,
    env_prefix="TRIPOSG",
    package_dir="triposg",
)

TRELLIS2 = MeshWorker(
    key="trellis2",
    name="TRELLIS.2",
    repo_root=config.TRELLIS2_ROOT,
    script="trellis2_worker.py",
    port=8201,
    env_prefix="TRELLIS2",
    package_dir="trellis2",
)

def _site_packages(venv: Path) -> Path:
    return venv / "Lib" / "site-packages" if sys.platform == "win32" else next(
        iter(sorted((venv / "lib").glob("python3*/site-packages"))), venv / "lib" / "site-packages")


def _qwen3tts_env() -> dict[str, str]:
    """PyTorch fuer den Stimm-Worker kommt aus dem venv von ComfyUI (gleiche CUDA- bzw. ROCm-Fassung, kein zweites
    PyTorch auf der Platte); der Worker haengt den Pfad hinten an sys.path."""
    return {"QWEN3TTS_TORCH_SITE": str(_site_packages(config.COMFY_ROOT / ".venv"))}


QWEN3TTS = MeshWorker(
    key="qwen3tts",
    name="Qwen3-TTS",
    repo_root=config.QWEN3TTS_ROOT,
    script="qwen3tts_worker.py",
    port=config.QWEN3TTS_PORT,
    env_prefix="QWEN3TTS",
    package_dir=str(_site_packages(Path(".venv")) / "faster_qwen3_tts"),
    role="image",
    extra_env=_qwen3tts_env,
)

def _jeveration_env() -> dict[str, str]:
    """Wie bei der Stimme: PyTorch aus dem venv von ComfyUI (2.14.1, CUDA 13); triton-windows im eigenen venv passt
    dazu (3.8). /unload parkt Jeveration bei genug Arbeitsspeicher im RAM (zurück in rund 2,5 s)."""
    import os

    # NVAI_JEVERATION_TORCH_SITE: nur für Testserver ohne eigenes ComfyUI-venv (der Pfad wird bloß gelesen)
    site = os.environ.get("NVAI_JEVERATION_TORCH_SITE") or str(_site_packages(config.COMFY_ROOT / ".venv"))
    return {"JEVERATION_TORCH_SITE": site}


JEVERATION = MeshWorker(
    key="jeveration",
    name="Jeveration",
    repo_root=config.JEVERATION_ROOT,
    script="jeveration_worker.py",
    port=config.JEVERATION_PORT,
    env_prefix="JEVERATION",
    package_dir="code/jeveration",
    role="image",
    extra_env=_jeveration_env,
)

def _chatterbox_env() -> dict[str, str]:
    """Wie bei Qwen3-TTS: PyTorch aus dem venv von ComfyUI; der Worker haengt den Pfad hinten an sys.path."""
    import os

    # NVAI_CHATTERBOX_TORCH_SITE: nur für Testserver ohne eigenes ComfyUI-venv (der Pfad wird bloß gelesen)
    site = os.environ.get("NVAI_CHATTERBOX_TORCH_SITE") or str(_site_packages(config.COMFY_ROOT / ".venv"))
    return {"CHATTERBOX_TORCH_SITE": site}


CHATTERBOX = MeshWorker(
    key="chatterbox",
    name="Chatterbox",
    repo_root=config.CHATTERBOX_ROOT,
    script="chatterbox_worker.py",
    port=config.CHATTERBOX_PORT,
    env_prefix="CHATTERBOX",
    package_dir="code/chatterbox",
    role="image",
    extra_env=_chatterbox_env,
)

# Zuordnung workflow-Schluessel aus catalog.py -> Worker
BY_WORKFLOW: dict[str, MeshWorker] = {
    "triposg": TRIPOSG,
    "trellis2": TRELLIS2,
    "qwen3tts": QWEN3TTS,
    "chatterbox": CHATTERBOX,
    "jeveration": JEVERATION,
}


def get(workflow: str) -> MeshWorker:
    worker = BY_WORKFLOW.get(workflow)
    if worker is None:
        raise RuntimeError(t(f"Kein Mesh-Worker für Workflow '{workflow}'",
                             f"No mesh worker for workflow '{workflow}'"))
    return worker


def all_workers() -> list[MeshWorker]:
    return list(BY_WORKFLOW.values())


def sharing(role: str = "image") -> list[MeshWorker]:
    """Die Worker auf der Karte, auf der diese Aufgabe hier und jetzt rechnet (seit 1.17.0): Nur sie nehmen ihr Speicher weg. Mit
    einer Karte alle, mit einer Remote-GPU keiner (dort rechnet nur ComfyUI, sie bleiben auf diesem PC)."""
    if remote.active():
        return []
    if not gpu.multi_gpu():
        return all_workers()
    card = gpu.index_for(role)
    return [w for w in all_workers() if w.sits_on() == card]


def stop_all() -> None:
    for w in BY_WORKFLOW.values():
        w.stop()
