"""Job-Queue mit genau einem GPU-Worker.

Die 16 GB VRAM erlauben nur ein aktives Modell. Statt Semaphoren zu verteilen,
gibt es deshalb bewusst nur einen Consumer -- die Serialisierung ist die
Architektur, nicht ein Detail.
"""
from __future__ import annotations

import asyncio
import contextlib
import contextvars
import copy
import functools
import heapq
import itertools
import json
import math
import random
import subprocess
import time
import traceback
import uuid
from pathlib import Path
from typing import Any, Awaitable, Callable

import httpx

from . import nodepacks  # noqa: E402  (Layout-To-Render: Knoten bei Bedarf von GitHub)
from . import (attention, awake, cleanup, clip_info, comfy, config, db, drafts, failure, flux3_prompt, gpu, i18n, imagesize, kandinsky6, lanes, logtail, longcat, magi2,
               loras, mesh_workers,
               minimax, own_kernels, preselect, prompt_targets, registry, remote, resume, sdcpp, vram_guard, workflows)

# Modellname in der Sprache der Anfrage (catalog_en.py), fuer Meldungen und Asset-Meta.
_name = registry.display_name
from .i18n import t
from .schemas import Job

Handler = Callable[[Job, "JobContext"], Awaitable[list[str]]]

# Zwei getrennte Queues: die GPU traegt nur einen Job gleichzeitig, Downloads
# sind reine Netzwerkarbeit. Wuerden sie sich eine Queue teilen, blockierte ein
# 20-GB-Download jede Generierung.
_gpu_queue: _GpuQueue | None = None
_io_queue: asyncio.Queue[str] | None = None
# Experimentell seit 0.5: Liegen die Sprachmodelle auf einer eigenen Karte, laufen
# Textjobs ("Prompt ausbauen") in einer eigenen Schlange neben den Bildjobs.
_text_queue: asyncio.Queue[str] | None = None
# Studio-Export: eigene Warteschlange, weil er Hardware-Encoder und CPU nutzt und neben dem Erzeugen laufen soll.
_render_queue: asyncio.Queue[str] | None = None
_workers: list[asyncio.Task] = []
_subscribers: set[asyncio.Queue] = set()
_loop: asyncio.AbstractEventLoop | None = None
_handlers: dict[str, Handler] = {}
_current_job_id: str | None = None
_current_download_id: str | None = None
# Laufende Jobs mit Abbruchwunsch (Downloads pruefen das bei jedem Datenblock)
_cancel_requested: set[str] = set()
# Der Task des laufenden GPU-Jobs -- nur so laesst er sich einzeln abbrechen.
_current_gpu_task: asyncio.Task | None = None
# Zweite Spur (seit 1.16.0): der Auftrag, der gerade auf der zweiten Karte neben dem der Hauptkarte rechnet
_second_job_id: str | None = None
_second_task: asyncio.Task | None = None
# Dekodieren auf der zweiten Karte (seit 1.16.0): Der Auftrag gibt die Hauptkarte frei, sobald sein letztes Latent gesichert ist
_release: dict[str, asyncio.Event] = {}  # Auftrag der Hauptspur → „der nächste darf anfangen“
_main_card: asyncio.Lock | None = None  # wer auf der Hauptkarte rechnet; ein zurückkommender Auftrag stellt sich an
_returning: set[str] = set()  # Dekodieren drüben gescheitert: wartet wieder auf die Hauptkarte
_parked: str | None = None  # Latent gesichert, wartet auf die zweite Karte (höchstens eins, _second_turn)
_decode_rate: dict[tuple[bool, bool | str], float] = {}  # gemessen: (zweite Karte, womit: _decoder) -> Sekunden je Million Bildpunkte
_decode_until: tuple[str, float, float] | None = None  # Auftrag, Beginn und erwartetes Ende (monotonic) des Dekodierens dort
# Sprachmodell auf der zweiten Karte (seit 1.16.0): der Auftrag, dessen Prompt dort gerade gelesen wird, und die wartenden Bilder, deren
# Prompt schon vorab gelesen wird
_second_text: str | None = None
_second_pair: str | None = None  # MOSS-Image: dieser Auftrag der Hauptkarte rechnet auch auf der zweiten (seit 1.17.0, _claim_pair)
_ahead: dict[str, asyncio.Task] = {}
_ahead_tries: dict[str, int] = {}
_warming: asyncio.Task | None = None  # startet das zweite ComfyUI im Hintergrund
# Alle Job-Tasks, die noch laufen oder gerade enden (seit 1.6.0): Ein abgebrochener räumt noch auf (ComfyUI anhalten,
# Status setzen); wer ihn fortsetzt, wartet darauf, sonst setzte das Aufräumen den wartenden Auftrag wieder auf
# „abgebrochen“ (gemessen im GPU-Test des Fortsetzens)
_running: dict[str, asyncio.Task] = {}
_stopping = False  # shutdown laeuft: ein abgebrochener Job-Task beendet dann auch seine Schleife
# Sprache je Job. Die Worker-Loops laufen seit dem Serverstart als eigene Tasks und
# erben deshalb nicht den contextvars-Stand der Anfrage: submit() merkt sich die
# Sprache der Anfrage, _run_one setzt sie im Task des Jobs wieder.
_job_lang: dict[str, str] = {}

IO_KINDS = {"download"}
TEXT_KINDS = {"expand_prompt"}
RENDER_KINDS = {"studio_export", "vhs_clean", "text_restore", "greenscreen"}  # Render: neben GPU-Auftraegen (nur CPU)
# Kurze Auftraege zuerst (seit 1.9.2; Music Clip 10.12.2026: eine Korrektur am Startbild wartete hinter 26 Videos rund
# drei Stunden): Bilder, Ton, Sprache, Prompt ausbauen, 3D und Charakterblaetter ziehen in der GPU-Schlange an Videos,
# Training und allem anderen vorbei; innerhalb einer Stufe bleibt die Reihenfolge des Eingangs. Der laufende Auftrag
# wird nie unterbrochen.
# Größte Bildseite, wenn das Modell keine eigene nennt (features.max_side; MiniMax-H3-Image bis 6272)
IMAGE_MAX_SIDE = 2560
SHORT_KINDS = {"txt2img", "restore", "txt2audio", "tts", "expand_prompt", "img23d", "character_sheet"}


class _GpuQueue(asyncio.Queue):
    """asyncio.Queue mit zwei Stufen (SHORT_KINDS vorn), sonst gleich: put/get mit der Job-ID, qsize zaehlt alle."""

    def _init(self, maxsize: int) -> None:
        self._queue: list[tuple[int, int, str]] = []
        self._seq = itertools.count(1)
        self._front: set[str] = set()
        # Etwas Neues wartet, oder die zweite Karte ist wieder frei: Beide Spuren sehen sofort nach (seit 1.17.0)
        self.changed, self.second = asyncio.Event(), asyncio.Event()

    def nudge(self) -> None:
        self.changed.set()
        self.second.set()

    def _put(self, item: str) -> None:
        try:
            job = db.get_job(item)
            short = job is not None and job.kind in SHORT_KINDS
        except Exception:  # noqa: BLE001 - im Zweifel hinten anstellen wie bisher
            short = False
        place = next(self._seq)
        if item in self._front:
            self._front.discard(item)
            place = -place
        heapq.heappush(self._queue, (0 if short else 1, place, item))
        self.nudge()

    def again(self, item: str) -> None:
        """Wieder in die Reihe, vor alle seiner Stufe: ein Auftrag, der auf der zweiten Karte nicht ging."""
        self._front.add(item)
        self.put_nowait(item)

    def _get(self) -> str:
        return heapq.heappop(self._queue)[2]

    def take(self, ok: Callable[[str], bool]) -> str | None:
        """Der erste wartende Auftrag, den ok() annimmt, aus der Reihe genommen (zweite Spur, seit 1.16.0); sonst None.
        Wer ihn nimmt, ruft danach task_done() wie nach get()."""
        for entry in sorted(self._queue):
            if ok(entry[2]):
                self._queue.remove(entry)
                heapq.heapify(self._queue)
                return entry[2]
        return None


# Wohin die Dateien eines fertigen Auftrags gehören, bevor job.done rausgeht: Das Studio legt die seiner Projekte in
# deren Ordner (seit 0.5.15; studio.py setzt den Haken, jobs.py kennt das Studio nicht). Läuft in einem Thread.
place_assets: Callable[[Job, list[str]], None] | None = None
# Ein abgebrochener Auftrag läuft wieder (seit 1.6.0): Das Studio hängt ihn an seine Szene zurück. Läuft in einem Thread.
on_resume: Callable[[Job], None] | None = None

# Fortsetzen und „Neu starten“ (seit 1.6.0): nicht für Downloads (die setzt „Modelle“ selbst fort) und LoRA-Training
# (eigenes Pausieren und Fortsetzen im LoRA-Bereich)
NO_RETRY = {"download", "lora_train"}


class JobContext:
    """Was ein Handler zum Melden von Fortschritt braucht.

    `progress` ist bewusst threadsicher: Download-Callbacks laufen in einem
    Worker-Thread (asyncio.to_thread), asyncio.Queue ist aber an den Loop gebunden.
    """

    def __init__(self, job: Job, loop: asyncio.AbstractEventLoop) -> None:
        self.job = job
        self._loop = loop

    def should_stop(self) -> bool:
        """Abbruch angefordert (POST /api/jobs/{id}/cancel)? Threadsicher: nur ein Set-Lookup."""
        return self.job.id in _cancel_requested

    def progress(self, value: float, stage: str = "", phase: str = "") -> None:
        """`phase` (seit 0.5.42, Konzept „NVAI im Fluss“): sprachunabhängiger Abschnitt für die Anzeige in Phasen
        („start“ GPU-Backend startet, „load“ Modell lädt, „save“ speichert); Schritte erkennt die Oberfläche selbst."""
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is self._loop:
            self._emit(value, stage, phase)
        else:
            self._loop.call_soon_threadsafe(self._emit, value, stage, phase)

    def _emit(self, value: float, stage: str, phase: str = "") -> None:
        db.update_job(self.job.id, progress=round(value, 4), stage=stage)
        if value > _reached_at.get(self.job.id, (0.0, 0.0))[0]:
            _reached_at.pop(self.job.id, None)
            _reached_at[self.job.id] = (value, time.time())
            if len(_reached_at) > 16:
                _reached_at.pop(next(iter(_reached_at)))
        _publish({"type": "job.progress", "job_id": self.job.id, "progress": value, "stage": stage,
                  **({"phase": phase} if phase else {})})


_reached_at: dict[str, tuple[float, float]] = {}  # je Auftrag der letzte Fortschritt und wann er erreicht war


def register(kind: str) -> Callable[[Handler], Handler]:
    def deco(fn: Handler) -> Handler:
        _handlers[kind] = fn
        return fn
    return deco


def _publish(event: dict[str, Any]) -> None:
    for q in list(_subscribers):
        with contextlib.suppress(asyncio.QueueFull):
            q.put_nowait(event)


def publish(event: dict[str, Any]) -> None:
    """Ereignis an alle Abonnenten, auch aus einem Arbeits-Thread: asyncio.Queue ist nicht thread-sicher."""
    loop = _loop
    if loop is None or loop.is_closed():
        return
    try:
        running = asyncio.get_running_loop()
    except RuntimeError:
        running = None
    if running is loop:
        _publish(event)
    else:
        loop.call_soon_threadsafe(_publish, event)


def subscribe() -> asyncio.Queue:
    q: asyncio.Queue = asyncio.Queue(maxsize=200)
    _subscribers.add(q)
    return q


def unsubscribe(q: asyncio.Queue) -> None:
    _subscribers.discard(q)


def _queue_for(kind: str) -> asyncio.Queue[str]:
    if kind in TEXT_KINDS and gpu.separate_text_backend() and _text_queue is not None:
        return _text_queue
    if kind in RENDER_KINDS and _render_queue is not None:
        return _render_queue
    q = _io_queue if kind in IO_KINDS else _gpu_queue
    assert q is not None, t("jobs.start() wurde nicht aufgerufen", "jobs.start() was not called")
    return q


class MissingFile(ValueError):
    """Eine Eingangsdatei eines Auftrags gibt es nicht mehr. In der API eine 422 mit lesbarem Satz."""


class WrongCard(ValueError):
    """Das verlangte Modell rechnet auf dieser Karte nicht. In der API eine 422 mit lesbarem Satz."""


def check_model(params: dict[str, Any]) -> None:
    """Rechnet das verlangte Modell auf dieser Karte? Sonst WrongCard, sofort beim Absenden. Nach einem Kartenwechsel steht
    in Projekten und Einstellungen noch das Modell der alten Karte; bis 1.9.15 rechnete es dann auf dem Prozessor, Stunden
    je Bild, oder scheiterte tief in ComfyUI."""
    for key in ("model_id", "upscale_model_id"):
        entry = registry.get_entry(str(params.get(key) or "")) if params.get(key) else None
        if entry is not None and not registry.usable_here(entry):
            raise WrongCard(registry.not_here(entry))


# Wie die Eingangsdateien eines Auftrags in Meldungen heißen (check_inputs, Prüfbericht des Studios)
_INPUT_NAMES: dict[str, tuple[str, str]] = {
    "image_asset_id": ("Startbild", "Start image"), "end_image_asset_id": ("Endbild", "End image"),
    "guide_asset_id": ("Layout-Video", "Layout video"), "audio_asset_id": ("Ton", "Sound"),
    "voice_asset_id": ("Aufnahme der Stimme", "Voice recording"), "song_asset_id": ("Lied", "Song"), "extend_asset_id": ("Video zum Verlängern", "Video to extend"),
    "chain_asset_id": ("Clip der vorherigen Szene", "Clip of the previous scene"),
    "reference_asset_ids": ("Referenzbild", "Reference image"), "reference_asset_id": ("Vorlage", "Reference"),
    "mask_asset_id": ("Maske", "Mask"), "photo_asset_id": ("Foto", "Photo"), "asset_id": ("Quelldatei", "Source file"),
    "source_asset_id": ("Quelldatei", "Source file"), "background_asset_id": ("Hintergrund", "Background"),
    "controlnet_image_asset_id": ("Vorlage für den Aufbau", "Template for the structure"), "anchors": ("Bearbeitetes Bild", "Edited frame"),
    "face_ref_asset_id": ("Originalfoto fürs Gesicht", "Original photo for the face"),
    "edit_person_asset_id": ("Foto der Person", "Photo of the person"),
    "print_ref_asset_id": ("Vorlage für den Druck", "Print reference"), "print_mask_asset_id": ("Maske für den Druck", "Print mask"),
}
_PHOTO_KINDS = {"restore", "talking_photo"}   # dort ist image_asset_id ein Foto, kein Startbild


def input_name(key: str, kind: str = "") -> str:
    if key == "image_asset_id" and kind in _PHOTO_KINDS:
        key = "photo_asset_id"
    elif key == "image_asset_id" and kind in ("txt2img", "img23d"):
        return t("Ausgangsbild", "Source image")
    return t(*_INPUT_NAMES.get(key, ("Eingangsdatei", "Input file")))


def check_inputs(kind: str, params: dict[str, Any]) -> None:
    """Alle Eingangsdateien eines Auftrags da? Sonst MissingFile, sofort beim Absenden. Bis 1.9.15 ging der Auftrag in die
    Schlange und scheiterte erst, wenn er dran war: Wer abends zehn Szenen startete, sah es am Morgen."""
    for key, asset_id in db.input_ids(params):
        asset = db.get_asset(asset_id)
        if asset is not None and (config.ASSET_DIR / asset.filename).exists():
            continue
        name = input_name(key, kind)
        if asset is None:
            raise MissingFile(t(f"{name} fehlt: Es wurde gelöscht. Bitte neu wählen.",
                                f"{name} is missing: it was deleted. Please choose another one."))
        file = str((asset.meta or {}).get("original_name") or Path(asset.filename).name)
        raise MissingFile(t(f"{name} fehlt: Die Datei „{file}“ wurde gelöscht oder verschoben. Bitte neu wählen.",
                            f'{name} is missing: the file "{file}" was deleted or moved. Please choose another one.'))


async def submit(kind: str, params: dict[str, Any]) -> Job:
    if kind not in _handlers:
        raise ValueError(t(f"Unbekannter Job-Typ: {kind}", f"Unknown job type: {kind}"))
    check_model(params)
    check_inputs(kind, params)
    if kind == "download":  # auf die Remote-GPU oder auf diesen PC, auch wenn bis dahin umgeschaltet wird
        params = {**params, "server_id": remote.active_id() if params.get("entry") and registry.runs_remote(params["entry"]) else None}
    job = db.create_job(kind, params)
    _job_lang[job.id] = i18n.lang()
    await _queue_for(kind).put(job.id)
    _publish({"type": "job.queued", "job_id": job.id, "kind": kind})
    return job


def current_job_id() -> str | None:
    """Der laufende GPU-Job. Downloads zaehlen hier bewusst nicht mit. Rechnet nur die zweite Karte (lanes.py), ist es ihrer."""
    return _current_job_id or _second_job_id or next(iter(_finishing), None)


def second_job_id() -> str | None:
    """Der Auftrag, der gerade auf der zweiten Karte rechnet."""
    return _second_job_id


def second_busy_with() -> str | None:
    """Wofür die zweite Karte gerade arbeitet: ein ganzer Auftrag, ihre Hälfte eines Bildes oder ein Prompt für die Hauptkarte."""
    return _second_job_id or _second_pair or _second_text


def is_running(job_id: str) -> bool:
    return job_id in (_current_job_id, _second_job_id, _parked) or job_id in _returning or job_id in _finishing


def current_download_id() -> str | None:
    return _current_download_id


def queue_depth() -> int:
    return _gpu_queue.qsize() if _gpu_queue else 0


def download_queue_depth() -> int:
    return _io_queue.qsize() if _io_queue else 0


def models_downloading() -> list[str]:
    """IDs aller Modelle, fuer die gerade ein Download laeuft oder wartet."""
    out = []
    for job in db.list_jobs(limit=1000, kind="download", active=True):
        if job.kind == "download" and job.status in ("queued", "running"):
            mid = (job.params.get("entry") or {}).get("id")
            if mid:
                out.append(mid)
    return out


def downloads_to(server_id: str | None) -> list[dict[str, Any]]:
    """Modelle, die gerade auf diese Remote-GPU (None = diesen PC) geladen werden oder darauf warten."""
    return [job.params["entry"] for job in db.list_jobs(limit=1000, kind="download", active=True)
            if job.status in ("queued", "running") and job.params.get("server_id") == server_id and job.params.get("entry")]


def model_in_use(model_id: str) -> str | None:
    """Gibt die Job-ID zurueck, die dieses Modell gerade belegt -- sonst None. Fuer den Rechner, den remote.at vorgibt:
    Ein Auftrag auf diesem PC haelt dasselbe Modell auf der Remote-GPU nicht fest und umgekehrt.

    Nur so ein Job darf das Loeschen blockieren. Ein laufender Bild-Job ist
    kein Grund, ein Videomodell nicht loeschen zu duerfen.
    """
    for job in db.list_jobs(limit=1000, active=True):
        if job.status not in ("queued", "running"):
            continue
        if job.kind == "download":
            if (job.params.get("entry") or {}).get("id") == model_id and job.params.get("server_id") == remote.active_id():
                return job.id
        elif remote.active_id() != remote.chosen_id():
            continue  # Auftraege rechnen auf dem gewaehlten Rechner
        elif model_id in _job_models(job):
            return job.id
        elif job.kind == "talking_photo" and model_id in _talking_models(job.params):
            return job.id
    return None


# Auftragsarten, die ohne model_id das aktive Modell ihrer Art nehmen
_JOB_MODEL_KIND = {"txt2img": "image", "txt2video": "video", "txt2audio": "audio", "tts": "speech", "img23d": "3d",
                   "video_upscale": "video_upscale", "singing": "singing"}


def _job_models(job: Job) -> set[str]:
    """Alle Modelle, die ein offener Auftrag nennt oder von selbst nehmen wird (seit 1.9.16: auch LoRAs, ControlNet,
    Schärfen und das aktive Modell; vorher ließen sie sich löschen, und der Auftrag scheiterte)."""
    p = job.params or {}
    out = {str(v) for k, v in p.items() if k.endswith("model_id") and v}
    out |= {str(lo.get("model_id")) for lo in p.get("loras") or [] if isinstance(lo, dict)}
    if not p.get("model_id") and job.kind in _JOB_MODEL_KIND:
        kind = _JOB_MODEL_KIND[job.kind]
        out.add(str(registry.audio_model_for(p.get("seconds")) if kind == "audio" else registry.get_active_model(kind)))
    if job.kind == "restore":
        if p.get("sharpen") and not p.get("upscale_model_id"):
            out.add(str(registry.get_active_model("upscale")))
        if (p.get("repair") or p.get("colorize")) and not p.get("model_id"):
            try:
                out.add(str(_restore_model(p)["id"]))
            except RuntimeError:  # keins geladen: der Auftrag sagt es selbst
                pass
    return out


def _talking_models(p: dict[str, Any]) -> set[str]:
    """Was ein wartendes sprechendes Foto belegt (seit 1.8.1, Löschschutz): TalkingHead und, ohne Aufnahme, das
    Sprachmodell für seinen Text."""
    ids = {p.get("model_id") or registry.get_active_model("talking_photo")}
    if not p.get("audio_asset_id"):
        ids.add(p.get("speech_model_id") or registry.get_active_model("speech"))
    return {i for i in ids if i}


def _set_current(job_kind: str, job_id: str | None, ended: str | None = None) -> None:
    """Merken, was gerade rechnet. Mit `ended` nur räumen, wenn dort noch dieser Auftrag steht (die Karte kann schon am nächsten sein)."""
    global _current_job_id, _current_download_id, _second_job_id
    if lanes.second.get():
        if ended is None or _second_job_id == ended:
            _second_job_id = job_id
        return
    if job_kind in TEXT_KINDS and gpu.separate_text_backend():
        return  # laeuft auf der Textkarte, blockiert die Bildkarte nicht
    if job_kind in RENDER_KINDS:
        return  # Export laeuft neben den GPU-Jobs (Hardware-Encoder, CPU)
    if job_kind in IO_KINDS:
        _current_download_id = job_id
    elif ended is None or _current_job_id == ended:
        _current_job_id = job_id


def _engine_log(exc: BaseException) -> list[str]:
    """Die letzten Logzeilen von ComfyUI, wenn die Verbindung zu ihm abriss und es nicht mehr läuft."""
    if type(exc).__name__.startswith("ConnectionClosed") or isinstance(exc, (httpx.TransportError, ConnectionError)):
        proc = comfy.MAIN._proc
        if proc is not None and proc.poll() is not None:
            return logtail.last_run(comfy.MAIN.log_path, 400)
    return []


async def _run_one(job_id: str) -> None:
    i18n.set_lang(_job_lang.pop(job_id, "en"))
    job = db.get_job(job_id)
    # Nur Wartendes starten (seit 1.8.1): Ein abgebrochener wartender Auftrag bleibt in der Schlange, und „Neu starten“
    # legt ihn ein zweites Mal hinein. Mit „nicht cancelled“ lief er danach zweimal (der zweite Eintrag sah „done“).
    if job is None or job.status != "queued":
        return

    _set_current(job.kind, job_id)
    db.update_job(job_id, status="running", started_at=time.time(),
                  stage=t("startet", "starting"))
    _publish({"type": "job.started", "job_id": job_id})
    ctx = JobContext(job, asyncio.get_running_loop())
    _keep_seed(job)
    _mark_card(job)
    cleanup.begin()
    own_kernels.begin(job.params)
    try:
        # Der Rechner steht für den ganzen Auftrag fest (seit 1.12.0). Ein Download läuft dort, wo er bestellt wurde.
        where = None if remote.runs_here(job.kind) else job.params.get("server_id") if job.kind == "download" else remote.active_id()
        with remote.at(where):
            asset_ids = await _handlers[job.kind](job, ctx)
        if place_assets is not None and asset_ids:
            await _place(job, asset_ids)
        db.update_job(
            job_id, status="done", progress=1.0, stage=t("fertig", "done"),
            asset_ids=asset_ids, finished_at=time.time(),
        )
        _publish({"type": "job.done", "job_id": job_id, "asset_ids": asset_ids})
    except asyncio.CancelledError:
        # NVAI-open wurde beendet, während der Auftrag lief (seit 1.9.16 mit demselben Merker wie nach einem Absturz):
        # Beim nächsten Start bietet die Auftragsleiste „Fortsetzen“ an
        db.update_job(job_id, status="cancelled", finished_at=time.time(),
                      **(_interrupted(db.get_job(job_id)) if _stopping else {}))
        _publish({"type": "job.cancelled", "job_id": job_id})
        await asyncio.to_thread(cleanup.settle)
        raise
    except registry.DownloadCancelled:
        db.update_job(job_id, status="cancelled", finished_at=time.time(),
                      stage=t("vom Nutzer abgebrochen", "cancelled by the user"))
        _publish({"type": "job.cancelled", "job_id": job_id})
    except Exception as exc:  # noqa: BLE001 - Fehler gehoert in den Job, nicht in den Worker
        traceback.print_exc()
        if lanes.second.get() and _gpu_queue is not None and not _stopping:
            # Auf der zweiten Karte ging es nicht (zu wenig Speicher, Programm beendet): noch einmal auf der Hauptkarte
            _not_second.add(job_id)
            again = t("wartet auf die Hauptkarte (auf der zweiten ging es nicht)",
                      "waiting for the main card (it failed on the second one)")
            await asyncio.to_thread(cleanup.settle)
            _job_lang[job_id] = i18n.lang()
            db.update_job(job_id, status="queued", progress=0.0, started_at=None, stage=again)
            _publish({"type": "job.queued", "job_id": job_id, "kind": job.kind, "stage": again})
            _gpu_queue.again(job_id)
            return
        detail = failure.text(exc, job.kind, await asyncio.to_thread(_engine_log, exc))
        db.update_job(job_id, status="error", error=detail, finished_at=time.time())
        _publish({"type": "job.error", "job_id": job_id, "error": detail})
        await asyncio.to_thread(cleanup.settle)
    finally:
        _set_current(job.kind, None, job_id)
        _cancel_requested.discard(job_id)
        _foreign.pop(job_id, None)
        _finishing.discard(job_id)


# Aufträge, die ohne vorgegebenen Seed jedes Mal anders ausfallen; Hochskalieren, VHS und das sprechende Foto rechnen ohne
# Vorgabe absichtlich mit einem festen Seed
_RANDOM_SEED = {"txt2img", "txt2video", "txt2audio", "tts", "restore", "face_fix", "video_edit", "character_sheet"}


def _keep_seed(job: Job) -> None:
    """Ohne vorgegebenen Seed einmal würfeln und am Auftrag merken (run_seed): „Fortsetzen“ und „Neu starten“ rechnen damit
    auf jedem Weg dasselbe noch einmal, wie es dort steht (seit 1.9.16; bis dahin nur über ComfyUI und tela, über Vulkan, beim
    Restaurieren, Einfärben und Tauschen kam ein anderes Ergebnis). In der Datenbank bleibt seed leer."""
    p = job.params
    if job.kind not in _RANDOM_SEED or p.get("seed") is not None:
        return
    if p.get("run_seed") is None:
        seed = random.randint(0, 2 ** 31 - 1)  # passt in jedes Programm (sd.cpp, audio.cpp: 32 Bit)
        db.update_job(job.id, params={**p, "run_seed": seed})
        p["run_seed"] = seed
    p["seed"] = int(p["run_seed"])


def _mark_card(job: Job) -> None:
    """Am Auftrag merken, dass die zweite Karte ihn rechnet: Seine Zeit zählt nur für Schätzungen dieser Karte. Ein „Neu
    starten“ auf der Hauptkarte nimmt den Merker wieder weg."""
    second = lanes.second.get()
    if second == bool(job.params.get("second_card")) and not job.params.get("decode_card") and not job.params.get("both_cards"):
        return
    stored = db.get_job(job.id)
    p = {k: v for k, v in ((stored.params if stored else None) or job.params).items() if k not in ("second_card", "decode_card", "both_cards")}
    job.params.pop("decode_card", None)
    job.params.pop("both_cards", None)
    db.update_job(job.id, params={**p, "second_card": True} if second else p)
    job.params.pop("second_card", None)
    if second:
        job.params["second_card"] = True


async def _place(job: Job, asset_ids: list[str]) -> None:
    """Fertiges ins Projekt legen. Gerechnet ist es schon: Ein „Abbrechen“ in diesem Augenblick macht daraus keinen
    abgebrochenen Auftrag mehr (bis 1.9.15 stand der Clip im Projekt und der Auftrag als „abgebrochen“ da)."""
    placing = asyncio.create_task(asyncio.to_thread(place_assets, job, asset_ids))
    while not placing.done():
        try:
            await asyncio.shield(placing)
        except asyncio.CancelledError:
            if placing.cancelled():
                raise
            task = asyncio.current_task()
            if task is not None:
                task.uncancel()  # der Auftrag läuft zu Ende
        except Exception:  # noqa: BLE001 - dann bleibt das Material eben im Verlauf
            traceback.print_exc()


async def _worker_loop(queue: asyncio.Queue[str], name: str) -> None:
    global _current_gpu_task
    while not _stopping:
        job_id = await (_next_on_main(queue) if isinstance(queue, _GpuQueue) else queue.get())
        if name == "gpu" and comfy.restart_pending:
            # Neue Startoptionen (Speicherreserve, seit 1.9.5): ComfyUI hier zwischen zwei Aufträgen beenden, der
            # nächste startet es mit ihnen neu (_ensure_backend); so bricht kein laufender Auftrag ab
            comfy.restart_pending = False
            try:
                await comfy.LOCAL.shutdown()
                await comfy.PAIR.shutdown()
                if _second_job_id is None and _parked is None:
                    await comfy.SECOND.shutdown()
            except Exception:  # noqa: BLE001 - dann gilt die Option eben erst nach einem Neustart von NVAI-open
                traceback.print_exc()
        if name == "gpu" and _main_card is not None:
            await _main_card.acquire()  # frei, außer ein Auftrag kommt gerade von der zweiten Karte zurück
            if comfy.PAIR.process_alive() and not await asyncio.to_thread(_is_split, job_id):
                await comfy.PAIR.shutdown()
        # Der Job laeuft als eigener Task, damit er einzeln abgebrochen werden
        # kann, ohne den Worker-Loop mitzureissen.
        task = asyncio.create_task(_run_one(job_id), name=f"nvai-job-{job_id}")
        _running[job_id] = task
        if name == "gpu":
            _current_gpu_task = task
            _release[job_id] = asyncio.Event()
        apart = False  # sein Rest läuft auf der zweiten Karte weiter
        try:
            with awake.hold():  # Windows schläft sonst auch mitten im Rechnen ein (seit 1.9.16)
                if name == "gpu":
                    apart = not await _done_or_released(task, _release[job_id])
                else:
                    await task
        except asyncio.CancelledError:
            # Wurde der Loop selbst abgebrochen (Shutdown)? Dann durchreichen. Beim Shutdown reicht asyncio den
            # Abbruch an den Job-Task weiter, task.cancelled() ist dann auch wahr; ohne den Merker liefe die Schleife
            # weiter zu queue.get() und Beenden hinge fuer immer.
            if _stopping or not task.cancelled():
                raise
        except Exception:  # noqa: BLE001 - der Worker darf nie sterben
            traceback.print_exc()
        finally:
            if name == "gpu":
                _release.pop(job_id, None)
                if _current_gpu_task is task:
                    _current_gpu_task = None
                if _main_card is not None and _main_card.locked():
                    _main_card.release()
            if apart:
                task.add_done_callback(functools.partial(_ended_apart, job_id, queue))
            else:
                if _running.get(job_id) is task:
                    _running.pop(job_id, None)
                queue.task_done()


async def _next_on_main(queue: _GpuQueue) -> str:
    """Der nächste Auftrag für die Hauptkarte. Sprecherstimmen bleiben liegen, solange die zweite Karte sie gleich spricht (seit 1.17.0):
    So bleibt hier das Bild- oder Videomodell geladen, und die Stimme wartet nicht auf einen laufenden Clip."""
    while True:
        queue.changed.clear()
        if not queue.empty():
            there = await _second_speaks(queue)
            job_id = queue.take(lambda j: not (there and _is_voice(j)))
            if job_id is not None:
                return job_id
            queue.second.set()
        with contextlib.suppress(asyncio.TimeoutError):  # wartet nur eine Stimme, regelmäßig nachsehen, ob sie drüben drankommt
            await asyncio.wait_for(queue.changed.wait(), None if queue.empty() else SECOND_POLL_S)


_finishing: set[str] = set()  # fertig gerechnet, speichert nur noch; auf der Hauptkarte kann schon der nächste laufen


def _let_next(job: Job) -> None:
    """Der Rest dieses Auftrags braucht keine Karte mehr: Dateien schreiben, holen, ablegen. Die Schleife darf mit dem nächsten
    anfangen (seit 1.16.0; in 1080p sind das je Clip rund 5 s, auf einer langsamen Platte mehr)."""
    global _current_job_id
    release = _release.get(job.id)
    if release is None or lanes.second.get() or _current_job_id != job.id:
        return
    _finishing.add(job.id)
    _current_job_id = None
    release.set()


async def _done_or_released(task: asyncio.Task, release: asyncio.Event) -> bool:
    """Wartet, bis der Auftrag fertig ist (True, Fehler und Abbruch kommen durch wie bei „await task“) oder die Hauptkarte
    freigibt, weil sein Rest auf der zweiten rechnet oder nur noch zu speichern ist (False)."""
    flag = asyncio.create_task(release.wait())
    try:
        await asyncio.wait({task, flag}, return_when=asyncio.FIRST_COMPLETED)
    except asyncio.CancelledError:  # NVAI-open wird beendet: wie „await task“ den Auftrag mitnehmen
        task.cancel()
        await asyncio.wait({task}, timeout=15)
        raise
    finally:
        flag.cancel()
    if task.done():
        await task
        return True
    return False


def _ended_apart(job_id: str, queue: asyncio.Queue[str], task: asyncio.Task) -> None:
    """Ein Auftrag, der die Hauptkarte vorzeitig freigab, ist fertig."""
    global _second_task
    if _running.get(job_id) is task:
        _running.pop(job_id, None)
    if _second_task is task:
        _second_task = None
    _returning.discard(job_id)
    if not task.cancelled() and task.exception() is not None:
        traceback.print_exception(task.exception())
    queue.task_done()


# So viel muss Windows noch zusagen können, damit ein zweites ComfyUI neben dem laufenden dekodiert (GiB): sein Prozess 4 bis 5,
# der Decoder 2 bis 3, die Bilder eines Clips in 1080p 3 bis 6
DECODE_COMMIT_GB = 9.0  # ein zweites ComfyUI mit dem VAE (gemessen 6,7 GB) und gut 2 GB Luft; dazu die Bilder des Clips


def _clip_mpx(p: dict[str, Any]) -> float:
    """Bildpunkte eines ganzen Clips in Millionen."""
    frames = int(p.get("frames") or 121) * (2 if p.get("temporal_upscale") else 1)
    return frames * int(p.get("width") or 1920) * int(p.get("height") or 1088) / 1e6


def _decode_commit_gb(p: dict[str, Any], loaded: bool = False) -> float:
    """So viel muss Windows noch zusagen können, bevor ein zweites ComfyUI den Clip dekodiert. Gemessen am 31.12.2026 in
    1920 × 1088: 11,1 GB bei 121 Bildern, 13,7 GB bei 193. loaded: Es läuft schon und hat den vorigen Clip dekodiert."""
    return (2.0 if loaded else DECODE_COMMIT_GB) + 1.6 * _clip_mpx(p) * 12e6 / 1024 ** 3


async def _decode_short(p: dict[str, Any], loaded: bool = False) -> float | None:
    """Fehlt für das zweite ComfyUI Arbeitsspeicher? Dann, was frei ist (GiB), sonst None. Die Auslagerungsdatei darf dafür wachsen, der
    Arbeitsspeicher selbst muss aber reichen: Sonst schriebe Windows die Bilder auf die Festplatte."""
    need = _decode_commit_gb(p, loaded)
    room, ram = await asyncio.to_thread(gpu.commit_room_gb), await asyncio.to_thread(gpu.ram_free_gb)
    return next((free for free in (room, ram) if free is not None and free < need), None)


# Dekodieren in Sekunden je Million Bildpunkte, solange auf diesem Rechner nichts gemessen ist: RTX 5060 Ti, 1920 × 1088, 121 Bilder,
# 25 s mit den eigenen Rechenkernen (nvai_ltx_decode.py, ab RTX 30), 77 s ohne. Dort sind unter 12 GB die Kacheln kleiner und überlappen
# sich stärker: 100 statt 74 s, bei 193 Bildern mehr
DECODE_S_MPX, PLAIN_DECODE_S_MPX, SMALL_TILES, SECOND_START_S = 0.1, 0.3, 1.45, 15.0
FAST_DECODE_S_MPX = 0.08  # „Schnell dekodieren“ kommt ohne Kacheln aus, auch in 8 GB: 121 Bilder rund 19 s


def _decoder(p: dict[str, Any]) -> bool | str:
    """Womit ein Clip dekodiert wird: True das Faltungs-VAE („schnell“), False der genaue Dekoder mit den eigenen Kernen, "plain" derselbe ohne
    sie (abgewählt, seit 1.19.0). Jeder Weg hat seine eigene gemessene Zeit."""
    return True if p.get("fast_decode") else "plain" if p.get("own_kernels") is False else False


def _decode_s(p: dict[str, Any], second: bool) -> float:
    """Wie lange eine Karte diesen Clip dekodiert: nach dem vorigen Clip, sonst nach ihrer Stärke."""
    rate = _decode_rate.get((second, _decoder(p)))
    if rate is None:
        from . import hardware
        with lanes.on_second() if second else contextlib.nullcontext():
            prof, cap = hardware.profile(), gpu.compute_cap() or 0.0
        speed = max(0.1, hardware.speed_for(prof, "ltx25"))
        if _decoder(p) is False and cap >= 8.0:
            rate = DECODE_S_MPX / speed  # die RTX 4060 schafft 0,53 der RTX 5060 Ti (44 und 23 s, 31.12.2026)
        else:
            rate = FAST_DECODE_S_MPX if p.get("fast_decode") else PLAIN_DECODE_S_MPX * (SMALL_TILES if (prof.get("vram_gb") or 16) < 12 else 1)
            # Hier zählen 16-Bit-Rechnung und Speicherweg, das Tempo der Karten liegt näher beieinander: 0,79 mit gleichen Kacheln
            rate /= (1.0 + speed) / 2
    return rate * _clip_mpx(p) + (SECOND_START_S if second and not comfy.SECOND.process_alive() else 0.0)


def _left(job: Job, guess: float | None) -> float | None:
    """Wie lange ein laufender Auftrag noch rechnet, in Sekunden: seine geschätzte Dauer minus der Zeit, die er schon läuft. Der Balken
    zählt nur, wenn die Schätzung überschritten ist oder er viel mehr verspricht (der Speicher läuft über, ein Spiel rechnet mit): Das
    Laden kennt er nicht, und er springt von Schritt zu Schritt. Bis zum 31.12.2026 galt immer das Längere: Nach 58 s sagte er 212 s
    voraus, es waren 64, und ein Bild ging an die langsame Karte, das hier früher fertig gewesen wäre."""
    now = time.time()
    start = job.started_at or now
    ran = max(0.0, now - start)
    value, at = _reached_at.get(job.id) or (job.progress or 0.0, now)
    whole = (at - start) / value if value >= 0.1 else None  # seine ganze Dauer nach dem Balken
    if whole is not None and (guess is None or ran >= guess or whole > 1.5 * guess):
        return max((guess or 0.0) - ran, whole - ran, 0.1 * ran)
    return None if guess is None else max(guess - ran, 0.1 * ran)  # überfällig: noch ein Zehntel der bisherigen Zeit


def _left_on_second() -> float | None:
    """Wie lange die zweite Karte noch beschäftigt ist, in Sekunden; 0.0 = frei, None = unbekannt lang."""
    from . import estimate
    job, now = db.get_job(_second_job_id) if _second_job_id else None, time.monotonic()
    if _second_pair is not None:  # MOSS-Image rechnet auf beiden
        return _left_on_main()
    if job is None:
        return TEXT_S if _second_text is not None else 0.0
    if _decode_until is not None and _decode_until[0] == job.id:
        return max(_decode_until[2] - now, 0.1 * (now - _decode_until[1]))  # überfällig: noch ein Zehntel der bisherigen Zeit
    with lanes.on_second():
        guess = estimate.one(job.kind, job.params, True).get("seconds")
    left = _left(job, None if guess is None else guess + _slow_text_s(job))
    return None if left is None else max(5.0, left)


def _worth_waiting(job: Job, waiting: list[Job]) -> bool:
    """Lohnt es sich, dass die zweite Karte diesen Clip dekodiert, jetzt oder wenn sie frei wird? Solange das höchstens doppelt so lange
    dauert, wie die Hauptkarte selbst dekodierte, und der Clip samt den wartenden Aufträgen so früher fertig ist. Mit einer knapperen
    Grenze dekodierte in einer Reihe aus vier Clips (105 s Rechnen, 69 s Dekodieren hier, 127 s dort) die Hauptkarte den dritten selbst,
    weil 72 s zu warten waren, und der vierte fing 69 s später an. Wartet nur ein kurzes Bild, dekodiert die Hauptkarte selbst: Sie
    braucht 24 s, die RTX 4060 53 (seit 1.16.0)."""
    from . import estimate
    left, here = _left_on_second(), _decode_s(job.params, False)
    if left is None or left > 2 * here:
        return False
    times = [(j, estimate.one(j.kind, j.params, True).get("seconds")) for j in waiting[:6]]
    ahead = sum(s if s is not None else 0.0 if j.kind in SHORT_KINDS else 120.0 for j, s in times)
    return left + _decode_s(job.params, True) <= here + ahead


async def _can_split(job: Job, entry: dict[str, Any]) -> bool:
    """Lohnt es sich, den Graphen vor dem Dekodieren zu teilen? Nur bei LTX-2.5: Dort dauert es 60 bis 90 von 217 bis 370 s, bei
    MiniMax H3 23 von 390. Und nur auf der Hauptkarte eines Rechners mit zweiter Karte."""
    if entry.get("workflow") != "ltx25" or lanes.second.get() or remote.active() or job.id not in _release:
        return False
    from . import gpu_busy
    card = await asyncio.to_thread(gpu.second_card, "clips")
    return card is not None and await asyncio.to_thread(gpu_busy.beside, card["index"]) \
        and await comfy.ends_a_graph(workflows.CHECKPOINT_NODE)


async def _give_up_main(job: Job) -> bool:
    """Den Rest dieses Auftrags auf die zweite Karte legen und die Hauptkarte für den nächsten freigeben: nur, wenn einer wartet,
    die Reihe so früher fertig ist (_worth_waiting) und der Arbeitsspeicher für ein zweites ComfyUI reicht."""
    global _current_job_id, _second_job_id, _second_task, _parked
    release, queue = _release.get(job.id), _gpu_queue
    if release is None or queue is None or remote.active():
        return False
    card = await asyncio.to_thread(gpu.second_card, "clips")
    waiting = [j for j in (db.get_job(entry[2]) for entry in sorted(queue._queue)) if j is not None and j.status == "queued"]
    if card is None or not waiting or _parked is not None:
        return False
    if not await asyncio.to_thread(_worth_waiting, job, waiting):
        return False
    if _second_idle() and await _decode_short(job.params) is not None:  # rechnet sie noch, prüft das _second_turn, wenn er dran ist
        return False
    # Ab hier ohne await: Die zweite Karte (oder der Warteplatz) ist vergeben, bevor eine andere Stelle nachsehen kann
    if _parked is not None:
        return False
    if _second_idle():
        _second_job_id, _second_task = job.id, asyncio.current_task()
    else:
        _parked = job.id
    if _current_job_id == job.id:
        _current_job_id = None
    lanes.second.set(True)
    stored = db.get_job(job.id)
    db.update_job(job.id, params={**((stored.params if stored else None) or job.params), "decode_card": card["name"]})
    release.set()
    return True


async def _second_turn(job: Job) -> None:
    """Auf die zweite Karte warten und sie belegen. Reicht der Arbeitsspeicher dann nicht, geht es auf der Hauptkarte weiter."""
    global _parked, _second_job_id, _second_task
    try:
        while _second_job_id is not None or _second_text is not None:
            await asyncio.sleep(0.2)
        _second_job_id, _second_task = job.id, asyncio.current_task()
    finally:
        if _parked == job.id:
            _parked = None
    free = await _decode_short(job.params, comfy.SECOND.process_alive())
    if free is not None:
        raise RuntimeError(f"decoding on the second card: only {free:.1f} GB of memory left")


@contextlib.asynccontextmanager
async def _back_on_main(job: Job):
    """Drüben ging es nicht: auf der Hauptkarte zu Ende, hinter dem Auftrag, der dort gerade rechnet."""
    global _current_job_id, _current_gpu_task, _second_job_id, _second_task
    if _second_job_id == job.id:
        _second_job_id = _second_task = None
    lanes.second.set(False)
    _returning.add(job.id)
    async with _main_card or contextlib.nullcontext():
        _returning.discard(job.id)
        _current_job_id, _current_gpu_task = job.id, asyncio.current_task()
        try:
            yield
        finally:
            if _current_gpu_task is asyncio.current_task():
                _current_gpu_task = None


async def _run_split(job: Job, ctx: JobContext, entry: dict[str, Any], parts: tuple[dict[str, Any], dict[str, Any]],
                     on_progress: Callable[[float, str], None], timeout: float, masters: list[Path], guard: bool,
                     on_rendered: Callable[[], None]) -> tuple[list[Path], dict[str, Any], float]:
    """Einen LTX-Clip in zwei Teilen rechnen: bis zum letzten Latent auf der Hauptkarte, dann dekodieren, wo gerade Platz ist.
    Gibt Dateien, Angaben für die Metadaten und die Rechenzeit ohne Wartezeit zurück. on_rendered: dekodiert auf der Hauptkarte,
    sie ist frei, das Speichern läuft noch."""
    global _decode_until
    first, rest = parts
    if (_gpu_queue is not None and not _gpu_queue.empty() and not comfy.SECOND.process_alive()
            and await _decode_short(job.params) is None):
        _warm_second(1.0)  # der Start dauert rund 10 s, bis zum Dekodieren läuft es
    p, begun = job.params, time.monotonic()
    async with vram_guard.SwapMeter(guard) as meter:
        await comfy.run_workflow(first, on_progress=lambda f, s: on_progress(f * 0.75, s), timeout=timeout)
    meta, spent = dict(meter.meta()), time.monotonic() - begun
    if await _give_up_main(job):
        try:
            with awake.hold():
                if _parked == job.id:
                    on_progress(0.75, t("wartet kurz auf die zweite Karte", "waiting briefly for the second card"))
                    await _second_turn(job)
                on_progress(0.75, t("dekodiert auf der zweiten Karte", "decoding on the second card"))
                expected, begun = await asyncio.to_thread(_decode_s, p, True), time.monotonic()
                _decode_until = (job.id, begun, begun + expected)
                await _ensure_backend(ctx)
                comfy.set_loaded_model(f"{_name(entry)} · VAE")
                started = time.monotonic()
                paths = await comfy.run_workflow(rest, on_progress=on_progress, timeout=timeout, masters=masters)
                _decode_rate[True, _decoder(p)] = (time.monotonic() - started) / _clip_mpx(p)
            return paths, {**meta, "decoded_on": gpu.detect().get("name")}, spent + time.monotonic() - begun
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - zu wenig Speicher, ComfyUI dort beendet: Das Latent ist gesichert
            traceback.print_exc()
            masters.clear()
            on_progress(0.75, t("wartet auf die Hauptkarte (Dekodieren auf der zweiten ging nicht)",
                                "waiting for the main card (decoding on the second one failed)"))
            async with _back_on_main(job):
                begun = time.monotonic()
                with awake.hold():
                    await _ensure_backend(ctx)
                    paths = await comfy.run_workflow(rest, on_progress=on_progress, timeout=timeout, masters=masters)
                return paths, meta, spent + time.monotonic() - begun
    begun, took = time.monotonic(), 0.0

    def rendered() -> None:
        nonlocal took
        took = time.monotonic() - begun
        on_rendered()
    paths = await comfy.run_workflow(rest, on_progress=on_progress, timeout=timeout, masters=masters, on_rendered=rendered)
    took = took or time.monotonic() - begun
    _decode_rate[False, _decoder(p)] = took / _clip_mpx(p)
    return paths, meta, spent + took


# Was die zweite Spur annimmt (seit 1.16.0): was in ComfyUI rechnet und kurz ist. Sprache und 3D rechnen in eigenen Programmen
# auf der Karte ihrer Rolle.
SECOND_KINDS = {"txt2img", "txt2audio", "expand_prompt", "character_sheet"}
SECOND_POLL_S = 1.0
SECOND_BUSY_S = 30.0  # läuft auf der zweiten Karte ein Spiel, sieht die Spur erst dann wieder nach (gpu_busy.beside)
_not_second: set[str] = set()  # ging dort nicht, rechnet auf der Hauptkarte


def _second_idle() -> bool:
    """Rechnet und wartet auf der zweiten Karte nichts?"""
    return _second_job_id is None and _parked is None and _second_text is None and _second_pair is None


# ------------------------------------------------- Sprachmodell auf der zweiten Karte (seit 1.16.0)
# FLUX 3 und MOSS-Image bauen jeden Prompt erst mit einem Sprachmodell aus. Auf einer Karte mit 16 GB verdrängt es das Bildmodell: Ein neuer
# Prompt kostete FLUX 3 rund 13 s (23 statt 10 s je Bild), MOSS-Image 6 s (RTX 5060 Ti, 31.12.2026). Liest die zweite Karte, bleibt das
# Bildmodell liegen, und sie liest den nächsten Prompt schon, während die Hauptkarte noch rechnet.
TEXT_S = 9.0  # so lange dauert ein Prompt dort etwa (RTX 4060, W4A8: 7,5 bis 8,6 s)
TEXT_SLOW_S = 110.0  # und so viel länger, wenn es nicht ganz in die Karte passt (RTX 4060, INT8: 106 s je Prompt)
TEXT_ROOM_GB = 0.9  # neben den Gewichten: ComfyUI selbst und der Zwischenspeicher der Antwort
TEXT_COMMIT_GB = 3.0  # ein zweites ComfyUI, zugesagter Arbeitsspeicher ohne die Gewichte
AHEAD_JOBS, AHEAD_TRIES = 6, 3  # so weit voraus, und so oft versuchen
BESIDE_AGE_S = 45.0  # so alt darf die Auskunft über ein Spiel dort sein: Neu zu fragen dauert rund 4 s


def _file_gb(f: dict[str, Any]) -> float:
    """Größe einer Modelldatei in GiB, 0 wenn sie nicht hier liegt."""
    try:
        return registry.file_path(f).stat().st_size / 1024 ** 3
    except OSError:
        return 0.0


def _whole(f: dict[str, Any], card: int) -> bool:
    """Passt dieses Sprachmodell ganz in die Karte? Sonst holte sie die Gewichte für jedes Wort neu über PCIe (134 bis 203 statt 8 s)."""
    size = _file_gb(f)
    return 0 < size and size + TEXT_ROOM_GB <= (gpu.card_vram_gb(card) or 0)


def _second_writer(pick: Callable[[int], Any]) -> Any:
    """Welches Sprachmodell die zweite Karte nähme (pick mit ihrer Nummer), None, wenn sie keine Prompts liest."""
    if lanes.second.get() or remote.active() or gpu.cpu_mode():
        return None
    card = gpu.second_card("text")
    return pick(card["index"]) if card is not None else None


async def _text_short(size_gb: float) -> bool:
    """Fehlt Arbeitsspeicher, um dieses Sprachmodell nebenher zu laden?"""
    need = 1.0 if comfy.SECOND.process_alive() and comfy.SECOND.loaded == "Prompt-Upsampler" else size_gb + TEXT_COMMIT_GB
    return any(free is not None and free < need for free in (await asyncio.to_thread(gpu.commit_room_gb),
                                                             await asyncio.to_thread(gpu.ram_free_gb)))


def _warm_second(size_gb: float) -> None:
    """Das ComfyUI der zweiten Karte im Hintergrund starten: Diesen Prompt liest noch die Hauptkarte, den nächsten die zweite."""
    global _warming
    if (_warming is not None and not _warming.done()) or not _second_idle():
        return  # neben einer Stimme oder einem Clip dort fehlte ihnen sein Speicher

    async def begin() -> None:
        try:
            if not await _text_short(size_gb):
                with lanes.on_second():
                    await comfy.SECOND.ensure()
        except Exception:  # noqa: BLE001 - dann liest weiter die Hauptkarte
            traceback.print_exc()
    _warming = asyncio.create_task(begin(), name="nvai-second-warm")


async def _claim_text(job_id: str, size_gb: float) -> bool:
    """Belegt die zweite Karte, um diesen Prompt dort zu lesen. False, wenn sie gerade etwas anderes tut, dort ein Spiel läuft oder der
    Arbeitsspeicher nicht reicht."""
    global _second_text
    from . import gpu_busy
    if not comfy.SECOND.process_alive() and not lanes.ahead.get():
        _warm_second(size_gb)
        return False
    card = await asyncio.to_thread(gpu.second_card, "text")
    if card is None or not await asyncio.to_thread(gpu_busy.beside, card["index"], BESIDE_AGE_S) or await _text_short(size_gb):
        return False
    if not _second_idle() or _voice_waits():  # ab hier ohne await vergeben
        return False
    _second_text = job_id
    return True


async def _read_already(job_id: str) -> None:
    """Liest die zweite Karte den Prompt dieses Auftrags gerade vorab? Dann auf sie warten, statt ihn hier ein zweites Mal zu lesen."""
    task = _ahead.get(job_id)
    if task is not None and not task.done() and not lanes.ahead.get():
        await asyncio.wait({task}, timeout=60)


Writer = tuple[dict[str, Any], str]  # Datei und CLIPLoader-Typ, wie text_writer sie nennt


async def _ask_writer(ctx: JobContext, stage: str, here: Writer, there: Writer | None,
                      ask: Callable[[Writer], dict[str, Any]]) -> tuple[Writer, list[str]]:
    """Das Sprachmodell fragen; gibt das benutzte und die Antwort zurück. `there` ist die Fassung für die zweite Karte: Ist sie frei,
    liest sie, und das Bildmodell bleibt auf der Hauptkarte im Speicher. Sonst, und wenn dort etwas schiefgeht, liest die Hauptkarte."""
    global _second_text
    if there is not None and await _claim_text(ctx.job.id, _file_gb(there[0])):
        try:
            ctx.progress(0.0, f"{stage} · " + t("zweite Karte", "second card"))
            with lanes.on_second():
                await _unload_workers(ctx)  # eine Stimme dort belegt 5 GB, das Sprachmodell braucht fast die ganze Karte
                texts = await comfy.run_text_workflow(ask(there))
            if texts and texts[-1].strip():
                return there, texts
        except asyncio.CancelledError:
            with lanes.on_second():
                await asyncio.shield(comfy.interrupt())
            raise
        except Exception:  # noqa: BLE001 - dann liest die Hauptkarte
            traceback.print_exc()
        finally:
            _second_text = None
    if lanes.ahead.get():
        raise lanes.OnlyText  # vorab nur dort, nie auf der Hauptkarte
    if comfy.text_backend() is comfy.MAIN:  # mit eigener Textkarte startet run_text_workflow dieses ComfyUI selbst
        await _ensure_backend(ctx)
    ctx.progress(0.0, stage)
    return here, await comfy.run_text_workflow(ask(here))


def second_text_state() -> dict[str, Any] | None:
    """Für die Oberfläche: für welche geladenen Modelle die zweite Karte die Prompts lesen kann, und welche Zusatzdatei FLUX 3 dafür
    fehlt. None ohne eine solche Karte."""
    card = gpu.second_candidate()
    if card is None:
        return None
    here = [e for e in registry.all_entries() if e.get("kind") == "image" and registry.is_installed(e)]
    flux = [e for e in here if e.get("workflow") in workflows.FLUX3_WORKFLOWS]
    ready = ["FLUX 3"] if flux and prompt_upsampler(card["index"]) is not None else []
    ready += ["MOSS-Image"] if any(e.get("workflow") == "moss_image" and _moss_writer(e, card["index"]) for e in here) else []
    lacks = next((e for e in flux for f in e["files"] if f.get("second_card") and not registry.file_there(f)), None)
    missing = None if "FLUX 3" in ready or lacks is None else {"model_id": lacks["id"], "size_gb": 6.7}
    return {"ready": ready, "missing": missing}


class _Quiet(JobContext):
    """Meldet nichts: Der Auftrag wartet noch, nur sein Prompt wird schon gelesen."""

    def progress(self, value: float, stage: str = "", phase: str = "") -> None:
        return None


def _caption_file(p: dict[str, Any], entry: dict[str, Any]) -> dict[str, Any] | None:
    """Das Sprachmodell, mit dem die zweite Karte den Prompt dieses Bildauftrags ausbauen kann, sonst None."""
    if p.get("upsample_prompt") is False or not (p.get("prompt") or "").strip() or sdcpp.handles(entry, "image", p):
        return None
    if entry.get("workflow") == "moss_image":
        return _second_writer(lambda card: _moss_writer(entry, card))
    return _second_writer(prompt_upsampler) if entry.get("workflow") in workflows.FLUX3_WORKFLOWS else None


def _moss_writer(entry: dict[str, Any], card: int) -> dict[str, Any] | None:
    """MOSS-Image baut Prompts mit seinem eigenen Text-Encoder aus: die Datei, wenn sie ganz in diese Karte passt."""
    f = next((f for f in entry["files"] if f.get("target") == "text_encoders"), None)
    return f if f is not None and _whole(f, card) else None


def _wants_reading(job_id: str) -> bool:
    """Wartet hier ein Bild, dessen Prompt die zweite Karte schon ausbauen kann? Füllen und Erweitern nicht: Dort beschreibt das
    Sprachmodell ein Zwischenbild, das erst im Auftrag entsteht."""
    job = db.get_job(job_id)
    if job is None or job.status != "queued" or job.kind != "txt2img" or _ahead_tries.get(job_id, 0) >= AHEAD_TRIES:
        return False
    p = job.params
    if p.get("mask_asset_id") or any(p.get("outpaint") or []):
        return False
    try:
        entry = _resolve_model(dict(p), "image")
        if _caption_file(p, entry) is None:
            return False
    except RuntimeError:
        return False
    if entry.get("workflow") != "moss_image":
        return True
    # MOSS-Image: Ist der Prompt schon ausgebaut oder ein Layout, hat sie nichts zu lesen und bleibt frei, das Bild mitzurechnen
    prompt = (p.get("prompt") or "").strip()
    encoder = workflows._file_by_target(entry, "text_encoders")
    return not prompt.startswith("{") and flux3_prompt.cache_get(flux3_prompt.cache_key(encoder, "moss_image", prompt, [])) is None


async def _read_ahead(job_id: str) -> None:
    """Den Prompt eines wartenden Bildes auf der zweiten Karte ausbauen. Der Auftrag läuft dafür bis vor das Bild durch (lanes.ahead); die
    Beschreibung liegt danach im Zwischenspeicher, und er findet sie, wenn er dran ist."""
    job = db.get_job(job_id)
    _ahead_tries[job_id] = _ahead_tries.get(job_id, 0) + 1
    if job is None or _loop is None:
        return
    lanes.ahead.set(True)
    i18n.set_lang(_job_lang.get(job_id, "en"))
    try:
        await _handlers[job.kind](job, _Quiet(job, _loop))
    except lanes.OnlyText as got:
        if got.args:  # gelesen
            _ahead_tries[job_id] = AHEAD_TRIES


def _clip_for_second(p: dict[str, Any]) -> bool:
    """Ein ganzer Clip für die zweite Karte: nur MiniMax H3 mit tela (tela.second_ok), und nur, wenn der Arbeitsspeicher neben
    dem laufenden Auftrag reicht. LTX-2.5 rechnet auf 8 GB in 1280 × 704 zwar (W4A8: 128 statt 63 s), braucht dafür aber 33 GB
    Arbeitsspeicher neben dem ersten Clip; davon übernimmt sie das Dekodieren (_run_split). Wer einen Seed vorgibt, will denselben
    Clip wieder: Er bleibt auf der Hauptkarte, wenn die zweite ihn anders zeichnete. Beim Fertigrechnen steht die Szene schon im Latent."""
    from . import tela
    if remote.active():
        return False
    try:
        entry = _resolve_model(dict(p), "video")
        with lanes.on_second():
            if not tela.second_ok(entry, p):
                return False
        if p.get("seed") is not None and not p.get("draft_asset_id") and not tela.same_clip(entry, p):
            return False
    except RuntimeError:
        return False
    free = gpu.commit_free_gb()
    return free is None or free >= tela.SECOND_COMMIT_GB


def _left_on_main() -> float | None:
    """Wie lange die Hauptkarte noch beschäftigt ist, in Sekunden (_left). 0.0 = frei, None = unbekannt lang."""
    from . import estimate
    job = db.get_job(_current_job_id) if _current_job_id else None
    if job is None or job.status != "running":
        return 0.0
    left = _left(job, estimate.one(job.kind, job.params, True).get("seconds"))
    return 0.0 if left is None and job.kind in SHORT_KINDS else left


def _allowed_there(job: Job) -> bool:
    """Nimmt die zweite Karte solche Aufträge (Auswahl „Clips“, „Bilder und Ton“, „Sprachmodell“)?"""
    if job.kind == "txt2video":
        return gpu.second_card("clips") is not None and _clip_for_second(job.params)
    if job.kind == "txt2img" and job.params.get("model_id") and (registry.get_entry(job.params["model_id"]) or {}).get("workflow") == "jeveration":
        return False  # eigenes Programm mit 11 GB auf der Hauptkarte, und in zwei Sekunden fertig
    return job.kind in SECOND_KINDS and bool(gpu.second_card("jobs") or (job.kind == "expand_prompt" and gpu.second_card("text")))


def _slow_text_s(job: Job) -> float:
    """So viel länger braucht die zweite Karte für den Prompt dieses Auftrags, weil sein Sprachmodell dort nicht ganz hineinpasst."""
    card = (gpu.second_card() or {}).get("index", 0)
    if job.kind == "expand_prompt":
        return 0.0 if text_writer(job.params.get("target") or "image", card) is not None else TEXT_SLOW_S
    if job.kind != "txt2img" or job.params.get("upsample_prompt") is False:
        return 0.0
    try:
        entry = _resolve_model(dict(job.params), "image")
    except RuntimeError:
        return 0.0
    return TEXT_SLOW_S if entry.get("workflow") in workflows.FLUX3_WORKFLOWS and prompt_upsampler(card) is None else 0.0


def _for_second(job_id: str, left: float | None) -> bool:
    """Nimmt die zweite Spur diesen wartenden Auftrag? Nur, wenn er dort klar früher fertig ist als hier nach dem Warten (left): Eine
    schwächere Karte braucht für große Modelle ein Vielfaches (RTX 4060: Qwen-Image-2512 653 bis 1095 statt 97 s). Kann sie statt des
    ganzen Bildes nur seinen Prompt lesen, dann das Bild selbst nur, wenn es fertig ist, bevor die Hauptkarte frei wird."""
    from . import estimate
    job = db.get_job(job_id)
    if job is None or job.status != "queued" or job_id in _not_second or not _allowed_there(job):
        return False
    here = estimate.one(job.kind, job.params, True).get("seconds")
    with lanes.on_second():
        there = estimate.one(job.kind, job.params, comfy.SECOND.process_alive())
    if there.get("unusable") or there.get("seconds") is None or here is None:
        return False
    wait = there["seconds"] + sum((there.get("cold") or {}).values()) + _slow_text_s(job)
    return left is None or wait < (left if _wants_reading(job_id) else 0.9 * (left + here))


LOOK_AHEAD = 16  # so viele wartende Aufträge sieht die zweite Spur an


def _pick_for_second(waiting: list[str], left: float | None) -> tuple[str | None, str | None]:
    """(Auftrag, Prompt): was die zweite Karte als Nächstes übernimmt. Zuerst den Prompt des Bildes, das gleich auf der Hauptkarte dran ist,
    dann ganze Aufträge, dann weitere Prompts."""
    from . import estimate
    if waiting and _wants_reading(waiting[0]) and not _for_second(waiting[0], left):
        return None, waiting[0]
    before = left  # so lange braucht die Hauptkarte, bis sie bei diesem Auftrag ankommt
    for job_id in waiting[:LOOK_AHEAD]:
        if _for_second(job_id, left if _wants_reading(job_id) else before):
            return job_id, None
        job = db.get_job(job_id)
        here = estimate.one(job.kind, job.params, True).get("seconds") if job is not None and before is not None else None
        before = before + here if before is not None and here is not None else before
    return None, next((j for j in waiting[:AHEAD_JOBS] if _wants_reading(j)), None)


# ------------------------------------------------- Sprecherstimmen auf der zweiten Karte (seit 1.17.0)
# Qwen3-TTS und Chatterbox rechnen in eigenen Programmen und passen ganz in 8 GB. Gemessen am 1.1.2027 (RTX 4060 an PCIe 4.0 x4 neben einer
# RTX 5060 Ti): eine Zeile von 4 bis 7 s mit Qwen3-TTS in 2,2 bis 3,6 statt 1,8 bis 2,8 s, drei geprüfte Takes mit Chatterbox in 15,2 s auf
# beiden. Auf der Hauptkarte verdrängte jede Zeile das Bild- oder Videomodell, und während eines Clips wartete sie minutenlang.
VOICE_GB = {"qwen3tts": 5.2, "chatterbox": 7.5}          # Spitze auf der Karte, bei Chatterbox samt Whisper und WavLM
VOICE_COMMIT_GB = {"qwen3tts": 12.0, "chatterbox": 14.5}  # zugesagter Arbeitsspeicher beim Laden; der Prozess allein hält 5 GB
VOICE_RAM_GB = 6.0
VOICE_WAIT_S = (20.0, 60.0)  # so lange darf die zweite Karte noch beschäftigt sein: wenn die Hauptkarte sonst nichts hat, und wenn doch
VOICE_ALONE_GB = 1.0  # belegen andere Programme dort weniger, läuft kein Spiel: Die genaue Prüfung dauert 4 s, so lange wie eine Zeile
_voice_rest = 0.0  # bis dahin (monotonic) spricht sie nicht: Spiel dort oder zu wenig Arbeitsspeicher


def _voice_worker(p: dict[str, Any]) -> mesh_workers.MeshWorker | None:
    """Das Programm, das diesen Sprachauftrag auf der zweiten Karte sprechen kann; None, wenn er auf der Hauptkarte bleibt."""
    from . import audiocpp
    card = gpu.second_card("voice")
    if card is None:
        return None
    try:
        entry = _resolve_model(_speech_params(p), "speech")
    except RuntimeError:  # kein Modell: der Auftrag sagt es selbst
        return None
    worker = mesh_workers.BY_WORKFLOW.get(entry["workflow"])
    if worker is None or not worker.is_set_up() or audiocpp.handles(entry, "speech"):
        return None
    return worker if VOICE_GB.get(worker.key, 99.0) <= (card.get("vram_total_gb") or 0) else None


def speaks_there(p: dict[str, Any]) -> bool:
    """Spricht die zweite Karte solche Aufträge? Für die Schätzung: ihre Zeit, nicht die der Hauptkarte."""
    return _voice_worker(p) is not None


def second_voice_state() -> dict[str, Any] | None:
    """Für die Oberfläche: welche geladenen Sprachmodelle die zweite Karte spricht. None ohne eine solche Karte."""
    from . import audiocpp
    card = gpu.second_candidate()
    if card is None:
        return None
    ready = []
    for e in registry.all_entries():
        w = mesh_workers.BY_WORKFLOW.get(e.get("workflow") or "") if e.get("kind") == "speech" and registry.is_installed(e) else None
        if w is not None and w.name not in ready and w.is_set_up() and not audiocpp.handles(e, "speech") \
                and VOICE_GB.get(w.key, 99.0) <= (card.get("vram_total_gb") or 0):
            ready.append(w.name)
    return {"ready": ready}


def _is_voice(job_id: str) -> bool:
    """Wartet hier eine Sprecherstimme, die noch nicht auf der zweiten Karte gescheitert ist?"""
    job = db.get_job(job_id)
    return job is not None and job.kind == "tts" and job.status == "queued" and job_id not in _not_second


def _voice_waits() -> bool:
    """Wartet eine Stimme, die gleich auf der zweiten Karte dran ist? Dann liest sie vorher keinen Prompt: Das Umladen dauert länger als die Zeile."""
    queue = _gpu_queue
    return queue is not None and time.monotonic() >= _voice_rest and any(_is_voice(e[2]) for e in list(queue._queue)) \
        and gpu.second_card("voice") is not None


async def _second_speaks(queue: _GpuQueue) -> bool:
    """Überlässt die Hauptkarte wartende Stimmen der zweiten? Nur, wenn die jetzt oder gleich Zeit hat."""
    voices = [e[2] for e in queue._queue if _is_voice(e[2])]
    if not voices or time.monotonic() < _voice_rest:
        return False
    limit = VOICE_WAIT_S[len(voices) < len(queue._queue)]

    def soon() -> bool:
        job = db.get_job(voices[0])
        if job is None or _voice_worker(job.params) is None:
            return False
        left = 0.0 if _second_idle() else _left_on_second()
        return left is not None and left <= limit
    return await asyncio.to_thread(soon)


def _voice_short(worker: mesh_workers.MeshWorker) -> bool:
    """Fehlt Arbeitsspeicher, um hier eine Stimme nebenher zu laden?"""
    if worker.alive() and not worker.elsewhere():
        commit, ram = (1.0, 1.0) if worker.holds else (VOICE_COMMIT_GB[worker.key] - 4.5, VOICE_RAM_GB - 2.0)
    else:
        commit, ram = VOICE_COMMIT_GB[worker.key], VOICE_RAM_GB
    room, free = gpu.commit_room_gb(), gpu.ram_free_gb()
    return (room is not None and room < commit) or (free is not None and free < ram)


async def _voice_for_second(queue: _GpuQueue) -> str | None:
    """Die nächste Stimme für die zweite Karte. Geht es dort gerade nicht (Spiel, zu wenig Arbeitsspeicher), nimmt sie die Hauptkarte."""
    global _voice_rest
    job = next((db.get_job(e[2]) for e in sorted(queue._queue) if _is_voice(e[2])), None)
    if job is None or time.monotonic() < _voice_rest:
        return None

    def possible() -> bool | None:
        from . import gpu_busy
        with lanes.on_second():  # „die Karte“ ist hier die zweite
            worker, card = _voice_worker(job.params), gpu.second_card("voice")
            if worker is None or card is None:
                return None
            if _voice_short(worker):
                return False
        others = gpu.used_by_others_gb(card)
        return (others is not None and others < VOICE_ALONE_GB) or gpu_busy.beside(card["index"], BESIDE_AGE_S)
    fine = await asyncio.to_thread(possible)
    if fine is False:
        _voice_rest = time.monotonic() + SECOND_BUSY_S
        queue.changed.set()
    return job.id if fine else None


@contextlib.asynccontextmanager
async def _voice_lane(job_id: str, p: dict[str, Any]):
    """Die Stimme eines sprechenden Fotos kommt aus demselben Auftrag: Hat die zweite Karte Zeit, spricht auch sie dort."""
    global _second_text
    from . import gpu_busy
    claimed = False
    if not lanes.second.get():
        def fits() -> bool:
            with lanes.on_second():
                worker, card = _voice_worker(p), gpu.second_card("voice")
                if worker is None or card is None or _voice_short(worker):
                    return False
            others = gpu.used_by_others_gb(card)
            return (others is not None and others < VOICE_ALONE_GB) or gpu_busy.beside(card["index"], BESIDE_AGE_S)
        if await asyncio.to_thread(fits):
            end = time.monotonic() + VOICE_WAIT_S[0]
            while not _second_idle() and time.monotonic() < end:
                await asyncio.sleep(0.2)
            if _second_idle():
                _second_text, claimed = job_id, True
    try:
        with lanes.on_second() if claimed else contextlib.nullcontext():
            yield
    finally:
        if claimed:
            _second_text = None
            if _gpu_queue is not None:
                _gpu_queue.nudge()


# ------------------------------------------------- MOSS-Image auf beiden Karten (seit 1.17.0)
# Mit Guidance rechnet jeder Schritt das Bild zweimal, mit dem Prompt und ohne. ComfyUI kann jeder Karte eine Hälfte geben („MultiGPU CFG
# Split“). Das lohnt nur, wenn die kleinere Karte das ganze Modell trägt: MOSS-Image (5 Mrd. Parameter) belegt auf ihr 5,5 GB, Qwen-Image
# wurde mit Auslagern 1,7-mal so langsam. Dafür läuft ein drittes ComfyUI, das beide Karten sieht; es bleibt für das nächste MOSS-Bild
# stehen und endet vor jedem anderen Auftrag.
PAIR_LEFT = 0.78  # so viel der Zeit bleibt übrig (1.1.2027, RTX 5060 Ti und RTX 4060: 1024² 33,7 statt 42,5 s, 1408² 69,4 statt 89,2 s)
PAIR_GB = 6.5     # so viel muss die zweite Karte tragen
PAIR_START_S, PAIR_RELOAD_S = 7.0, 7.0  # ein weiteres ComfyUI starten; das Modell dort noch einmal laden, wenn es hier schon liegt (zusammen 13,7 s gemessen)
PAIR_COMMIT_GB, PAIR_RAM_GB = 30.0, 12.0
_pair_lost = 0.0  # Sekunden, die das Teilen bei den letzten MOSS-Bildern gespart hätte: Ab den Kosten des Umzugs lohnt er
_pair_failed = 0  # zweimal gescheitert: bis zum Neustart nicht mehr


def _split_entry(p: dict[str, Any]) -> dict[str, Any] | None:
    """Das Modell, wenn sich dieser Bildauftrag auf beide Karten verteilen lässt."""
    card = gpu.second_card("split")
    if card is None or (card.get("vram_total_gb") or 0) < PAIR_GB or _pair_failed > 1 or p.get("both_cards") is False:
        return None
    if p.get("model_id") and (registry.get_entry(p["model_id"]) or {}).get("workflow") != "moss_image":
        return None
    try:
        entry = _resolve_model(dict(p), "image")
    except RuntimeError:
        return None
    if entry.get("workflow") != "moss_image" or not (config.COMFY_ROOT / "comfy_extras" / "nodes_multigpu.py").is_file():
        return None
    cfg = p.get("cfg") if p.get("cfg") is not None else workflows.defaults_for("moss_image")["cfg"]
    return entry if float(cfg) > 1 else None  # ohne Guidance gibt es nur eine Hälfte


def second_split_state() -> dict[str, Any] | None:
    """Für die Oberfläche: welche geladenen Bildmodelle auf beiden Karten zugleich rechnen können. None ohne eine solche Karte."""
    card = gpu.second_candidate()
    if card is None:
        return None
    fits = (card.get("vram_total_gb") or 0) >= PAIR_GB and (config.COMFY_ROOT / "comfy_extras" / "nodes_multigpu.py").is_file()
    return {"ready": [e["name"] for e in registry.all_entries() if fits and e.get("workflow") == "moss_image" and registry.is_installed(e)]}


def _is_split(job_id: str) -> bool:
    job = db.get_job(job_id)
    return job is not None and job.kind == "txt2img" and _split_entry(job.params) is not None


def _pair_cost(entry: dict[str, Any]) -> float:
    """Sekunden, die der Umzug auf beide Karten kostet: nichts, wenn das Modell dort schon liegt."""
    if comfy.PAIR.process_alive():
        return 0.0
    here = comfy.LOCAL.process_alive()
    return (PAIR_START_S if here else 0.0) + (PAIR_RELOAD_S if here and comfy.LOCAL.loaded == entry.get("name") else 0.0)


def _pair_gain(p: dict[str, Any]) -> float:
    from . import estimate
    alone = estimate.one("txt2img", {**p, "both_cards": False}, True).get("seconds")
    return (alone or 0.0) * (1 - PAIR_LEFT)


def splits(p: dict[str, Any]) -> bool:
    """Rechnete dieser Auftrag jetzt auf beiden Karten? Für die Schätzung; läuft er schon so, sagt es sein Merker."""
    if p.get("both_cards"):
        return True
    entry = _split_entry(p)
    return entry is not None and _second_idle() and not _voice_waits() and _pair_lost + _pair_gain(p) >= _pair_cost(entry)


async def _claim_pair(job: Job) -> bool:
    """Die zweite Karte für dieses Bild belegen. Nicht, wenn für sie etwas anderes wartet: Zwei Bilder nebeneinander sind schneller fertig als
    zwei geteilte nacheinander."""
    global _second_pair, _pair_lost
    if lanes.second.get() or lanes.ahead.get() or not _second_idle() or _voice_waits() or comfy.main().remote:
        return False
    queue = _gpu_queue
    waiting = [e[2] for e in sorted(queue._queue)] if queue is not None else []

    def decide() -> bool:
        global _pair_lost
        from . import estimate, gpu_busy
        entry, card = _split_entry(job.params), gpu.second_card("split")
        if entry is None or card is None:
            return False
        if waiting:
            left = estimate.one("txt2img", {**job.params, "both_cards": False}, True).get("seconds")
            if _pick_for_second(waiting, left) != (None, None):
                return False
        others = gpu.used_by_others_gb(card)
        if not ((others is not None and others < VOICE_ALONE_GB) or gpu_busy.beside(card["index"], BESIDE_AGE_S)):
            return False
        gain = _pair_gain(job.params)
        if _pair_lost + gain < _pair_cost(entry):
            _pair_lost += gain
            return False
        return True
    if not await asyncio.to_thread(decide) or not _second_idle():  # ab hier ohne await vergeben
        return False
    _second_pair, _pair_lost = job.id, 0.0
    return True


async def _clear_for_pair(ctx: JobContext) -> bool:
    """Beide Karten räumen. False, wenn der Arbeitsspeicher auch danach nicht reicht."""
    await _unload_workers(ctx)
    with lanes.on_second():
        await _unload_workers(ctx)
    for other in (comfy.LOCAL, comfy.SECOND):
        if other.process_alive() and await other.is_running():
            ctx.progress(0.0, t("macht beide Karten frei", "clearing both cards"))
            await other.free_memory()
    if comfy.PAIR.process_alive():
        return True
    room, free = await asyncio.to_thread(gpu.commit_room_gb), await asyncio.to_thread(gpu.ram_free_gb)
    return (room is None or room >= PAIR_COMMIT_GB) and (free is None or free >= PAIR_RAM_GB)


def _mark_split(job: Job, on: bool) -> None:
    stored = (db.get_job(job.id) or job).params
    db.update_job(job.id, params={**{k: v for k, v in stored.items() if k != "both_cards"}, **({"both_cards": True} if on else {})})
    job.params.pop("both_cards", None)
    if on:
        job.params["both_cards"] = True


async def _second_loop() -> None:
    """Zweite Spur (seit 1.16.0): Rechnet die Hauptkarte an etwas Langem, nimmt die zweite Karte wartende Bilder, Töne, Prompts
    und MiniMax-Clips aus derselben Schlange. Ist die Hauptkarte frei, bleibt das bei ihr: Sie ist die schnellere. Sprecherstimmen
    spricht die zweite immer (seit 1.17.0), auch wenn die Hauptkarte nichts zu tun hat."""
    global _second_task, _second_job_id, _voice_rest
    from . import gpu_busy
    while not _stopping:
        queue = _gpu_queue
        if queue is None:
            await asyncio.sleep(SECOND_POLL_S)
            continue
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(queue.second.wait(), SECOND_POLL_S)
        queue.second.clear()
        if queue.empty() or not _second_idle() or gpu.second_card() is None:
            continue
        try:
            voice = wanted = await _voice_for_second(queue)
            if voice is None:
                if _current_job_id is None:
                    continue
                left = await asyncio.to_thread(_left_on_main)
                if left is not None and left <= 0:
                    continue
            waiting = [entry[2] for entry in sorted(queue._queue)]
            wanted, read = (voice, None) if voice else await asyncio.to_thread(_pick_for_second, waiting, left)
            if read is not None:
                task = _ahead[read] = asyncio.create_task(_read_ahead(read), name=f"nvai-read-{read}")
                try:
                    await asyncio.wait({task})
                    if not task.cancelled() and task.exception() is not None:
                        traceback.print_exception(task.exception())
                except asyncio.CancelledError:
                    task.cancel()
                    raise
                finally:
                    _ahead.pop(read, None)
                continue
        except Exception:  # noqa: BLE001 - dann wartet der Auftrag wie bisher auf die Hauptkarte
            traceback.print_exc()
            _voice_rest = time.monotonic() + 30
            queue.changed.set()
            await asyncio.sleep(30)
            continue
        if wanted is not None and _second_pair is None and comfy.PAIR.process_alive():
            await comfy.PAIR.shutdown()  # steht nur für das nächste MOSS-Bild bereit und belegt beide Karten
        card = await asyncio.to_thread(gpu.second_card) if wanted is not None and voice is None else None
        if card is not None and not await asyncio.to_thread(gpu_busy.beside, card["index"]):
            _voice_rest = time.monotonic() + SECOND_BUSY_S  # auch Stimmen gehen solange an die Hauptkarte
            await asyncio.sleep(SECOND_BUSY_S)
            continue
        if wanted is None or (_current_job_id is None and voice is None) or not _second_idle() or queue.take(lambda j: j == wanted) is None:
            continue
        _second_job_id = wanted  # vergeben, bevor der Auftrag anläuft
        inside = contextvars.copy_context()
        inside.run(lanes.second.set, True)
        task = asyncio.create_task(_run_one(wanted), name=f"nvai-job-{wanted}", context=inside)
        _running[wanted] = _second_task = task
        try:
            with awake.hold():
                await task
        except asyncio.CancelledError:
            if _stopping or not task.cancelled():
                raise
        except Exception:  # noqa: BLE001 - die Spur darf nie sterben
            traceback.print_exc()
        finally:
            if _running.get(wanted) is task:
                _running.pop(wanted, None)
            _second_task = None
            if _second_job_id == wanted:  # lief gar nicht erst an (inzwischen abgebrochen)
                _second_job_id = None
            queue.task_done()
            queue.nudge()  # die nächste Zeile ohne Pause


async def cancel_job(job_id: str) -> dict[str, Any]:
    """Einen einzelnen Job abbrechen: wartend sofort, laufender GPU-Job wie cancel_current,
    laufender Download beim naechsten Datenblock (siehe registry.DownloadCancelled)."""
    job = db.get_job(job_id)
    if job is None:
        return {"ok": False, "reason": t(f"Unbekannter Job: {job_id}", f"Unknown job: {job_id}")}
    if job.status not in ("queued", "running"):
        return {"ok": False, "job_id": job_id,
                "reason": t("Der Job ist schon beendet.", "The job has already finished.")}
    if job.status == "queued":
        db.update_job(job_id, status="cancelled", finished_at=time.time(),
                      stage=t("vom Nutzer abgebrochen", "cancelled by the user"))
        if job.kind == "lora_train":
            from . import lora_train
            await asyncio.to_thread(lora_train.job_cancelled, (job.params or {}).get("run_id"))
        _publish({"type": "job.cancelled", "job_id": job_id})
        return {"ok": True, "job_id": job_id, "stopped": []}
    if job_id == _current_job_id:
        return await cancel_current()
    if job_id == _second_job_id:
        with lanes.on_second():
            return await _halt(job_id, _second_task)
    if (job_id in _returning or job_id == _parked or job_id in _finishing) and (task := _running.get(job_id)) is not None:
        task.cancel()  # rechnet gerade nirgends: wartet auf eine der Karten oder speichert nur noch
        return {"ok": True, "job_id": job_id, "stopped": []}
    # Laufender Download (oder Text-Job auf eigener Karte): Flag setzen, der Job endet selbst.
    _cancel_requested.add(job_id)
    db.update_job(job_id, stage=t("bricht ab …", "cancelling …"))
    _publish({"type": "job.progress", "job_id": job_id, "progress": job.progress,
              "stage": t("bricht ab …", "cancelling …")})
    return {"ok": True, "job_id": job_id, "stopped": [], "pending": True}


async def cancel_current() -> dict[str, Any]:
    """Bricht den laufenden GPU-Job ab und gibt den Speicher frei.

    Reihenfolge ist wichtig: erst das Backend anhalten, dann den Task abbrechen.
    Sonst rechnet ComfyUI weiter, obwohl niemand mehr auf das Ergebnis wartet.
    """
    job_id = _current_job_id
    if job_id is None and _finishing:
        return await cancel_job(next(iter(_finishing)))
    if job_id is None:
        return {"ok": False,
                "reason": t("Es läuft gerade kein Job.", "No job is running right now.")}
    # Task jetzt festhalten: Waehrend das Backend unten anhaelt (ein Mesh-Worker braucht Sekunden), kann der Job schon
    # enden und die Schleife den naechsten starten, der sonst mit abgebrochen wuerde
    return await _halt(job_id, _current_gpu_task)


async def _halt(job_id: str, task: asyncio.Task | None) -> dict[str, Any]:
    """Den laufenden Auftrag einer Spur anhalten: erst das Programm, das rechnet, dann den Task."""
    if task is not None and task.get_name() != f"nvai-job-{job_id}":
        task = None

    job = db.get_job(job_id)
    stopped: list[str] = []

    if job and job.kind == "img23d":
        # Mesh-Worker rechnen in einem blockierenden HTTP-Aufruf; nur ein
        # Prozessende bricht das wirklich ab.
        for w in mesh_workers.all_workers():
            if await w.is_running():
                await asyncio.to_thread(w.stop)  # wartet bis zu 15 s auf das Prozessende, nicht im Event-Loop
                stopped.append(w.name)
    elif job and job.kind in ("tts", "talking_photo"):
        # Der Stimm-Worker kennt /cancel: Er haelt nach dem naechsten Ton-Frame an und bleibt geladen. Das sprechende
        # Foto spricht seinen Text im selben Auftrag (seit 1.8.1 hier mit); audio.cpp beendet der Abbruch des Tasks.
        for speaker in (mesh_workers.QWEN3TTS, mesh_workers.CHATTERBOX):  # Chatterbox hält zwischen zwei Takes an
            if speaker.job == job_id and await speaker.cancel():  # die andere Karte kann gerade für einen anderen Auftrag sprechen
                stopped.append(speaker.name)
    else:
        with lanes.on_pair() if job_id == _second_pair else contextlib.nullcontext():
            if await comfy.interrupt():
                stopped.append("ComfyUI")

    if task is not None and not task.done():
        task.cancel()

    # Ist der Auftrag waehrend des Anhaltens oben doch noch fertig geworden, bleibt er fertig: sonst stuende ein Ergebnis
    # mit Dateien als abgebrochen da, und das Studio naehme seinen Take nicht. Ein Fehler wird dagegen zu "abgebrochen":
    # Den loest meist das Anhalten selbst aus (ein beendeter Mesh-Worker reisst seine Anfrage ab).
    job = db.get_job(job_id)
    if job is not None and job.status == "done":
        return {"ok": False, "job_id": job_id, "stopped": stopped,
                "reason": t("Der Job ist schon beendet.", "The job has already finished.")}
    db.update_job(job_id, status="cancelled", finished_at=time.time(),
                  stage=t("vom Nutzer gestoppt", "stopped by the user"))
    _publish({"type": "job.cancelled", "job_id": job_id})
    return {"ok": True, "job_id": job_id, "stopped": stopped}


def _interrupted(job: Job | None) -> dict[str, Any]:
    """Merker und Text für einen Auftrag, den das Ende des Servers unterbrach. Der Merker nur, wo eine Wahl hilft: laufende
    Aufträge und wartende außerhalb des Studios (dessen wartende Szenen holt „Erzeugen“ ohnehin nach, sonst stünden nach
    einem Absturz 20 Zeilen da); nie Downloads, LoRA-Training und Prompt-Ausbau (dessen Anfrage ist mit dem Neustart weg)."""
    flag = job is not None and job.kind not in NO_RETRY and job.kind not in TEXT_KINDS and not (
        job.status == "queued" and (job.params or {}).get("studio_project"))
    return {"interrupted": 1 if flag else 0,
            "stage": t("durch Serverneustart unterbrochen - nicht automatisch fortgesetzt",
                       "interrupted by a server restart - not resumed automatically")}


async def _requeue_orphans() -> None:
    """Nach einem Serverneustart haengen Jobs in der DB auf 'queued'/'running',
    obwohl die Queues leer sind.

    Nichts wird automatisch fortgesetzt -- auch keine Downloads. Ein Job, den der
    Server von selbst wieder anwirft, ist ein Job, den niemand gestartet hat; fertige
    Dateien bleiben liegen, und "Fortsetzen" unter "Modelle" laedt nur, was fehlt.
    Seit 1.6.0 tragen sie den Merker `interrupted`: Die Auftragsleiste bietet „Fortsetzen“ (mit Zwischenstand) oder
    „Neu starten“ an. Bewusst kein Automatismus: Hat der Auftrag selbst den Absturz ausgelöst, stürzte der Rechner
    nach jedem Start wieder ab.
    """
    for job in db.list_jobs(limit=100000, active=True):
        if job.status not in ("queued", "running"):
            continue
        db.update_job(job.id, status="cancelled", finished_at=time.time(), **_interrupted(job))

    def keep(job_id: str) -> bool:
        job = db.get_job(job_id)
        return job is not None and job.status in ("cancelled", "error")
    try:
        await asyncio.to_thread(resume.prune, keep)
    except Exception:  # noqa: BLE001 - Aufräumen darf den Start nie verhindern
        traceback.print_exc()


def resume_state(job: Job) -> dict[str, Any] | None:
    """Für Antworten (seit 1.6.0): Lässt sich der Auftrag fortsetzen (Zwischenstand da: stages, last, label, at) oder
    mit denselben Einstellungen neu starten? None bei wartenden, laufenden, fertigen und Arten ohne Wiederholung."""
    if job.status not in ("cancelled", "error") or job.kind not in _handlers or job.kind in NO_RETRY:
        return None
    return {"retry": True, **(resume.info(job.id) or {})}


def with_resume(job: Job | None) -> Job | None:
    if job is not None:
        job.resume = resume_state(job)
    return job


class ResumeError(Exception):
    pass


async def resume_job(job_id: str) -> Job:
    """Einen abgebrochenen, abgestürzten oder fehlgeschlagenen Auftrag wieder anstellen (seit 1.6.0): derselbe
    Auftrag mit derselben ID und denselben Einstellungen samt Seed des ersten Laufs. Gibt es Zwischenstände
    (resume.py), rechnet er erst nach der letzten gesicherten Stufe weiter. Das Studio hängt ihn an seine Szene."""
    job = db.get_job(job_id)
    if job is None:
        raise ResumeError(t(f"Unbekannter Auftrag: {job_id}", f"Unknown job: {job_id}"))
    if job.status in ("queued", "running"):
        raise ResumeError(t("Der Auftrag wartet oder läuft schon.", "The job is already queued or running."))
    if job.status == "done":
        raise ResumeError(t("Der Auftrag ist schon fertig.", "The job has already finished."))
    if job.kind not in _handlers or job.kind in NO_RETRY:
        raise ResumeError(t("Diese Art Auftrag lässt sich hier nicht neu starten.",
                            "This kind of job cannot be restarted here."))
    # Gerade abgebrochen: erst das Aufräumen des alten Laufs abwarten (höchstens 60 s)
    old = _running.get(job_id)
    if old is not None and not old.done():
        with contextlib.suppress(asyncio.CancelledError, asyncio.TimeoutError, Exception):
            await asyncio.wait_for(asyncio.shield(old), timeout=60)
        if not old.done():
            raise ResumeError(t("Der Auftrag wird noch beendet; gleich noch einmal versuchen.",
                                "The job is still shutting down; please try again in a moment."))
        job = db.get_job(job_id) or job
        if job.status in ("queued", "running", "done"):
            raise ResumeError(t("Der Auftrag ist nicht mehr abgebrochen.", "The job is no longer cancelled."))
    try:
        await asyncio.to_thread(check_model, job.params)  # die Karte kann seitdem eine andere sein
        await asyncio.to_thread(check_inputs, job.kind, job.params)  # und eine Vorlage gelöscht
    except (MissingFile, WrongCard) as exc:
        raise ResumeError(str(exc)) from exc
    saved = resume.info(job.id)
    stage = (t(f"wartet, setzt nach Stufe {saved['label']} fort", f"queued, resumes after stage {saved['label']}")
             if saved and saved.get("label") else
             t("wartet, startet neu mit denselben Einstellungen", "queued, restarts with the same settings"))
    db.update_job(job_id, status="queued", progress=0.0, error=None, started_at=None, finished_at=None,
                  interrupted=0, stage=stage)
    _job_lang[job_id] = i18n.lang()
    if on_resume is not None:
        try:
            await asyncio.to_thread(on_resume, job)
        except Exception:  # noqa: BLE001 - dann fehlt nur der Verweis in der Szene
            traceback.print_exc()
    await _queue_for(job.kind).put(job_id)
    _publish({"type": "job.queued", "job_id": job_id, "kind": job.kind})
    return with_resume(db.get_job(job_id)) or job


def dismiss_job(job_id: str) -> dict[str, Any]:
    """Unterbrochenen Auftrag nicht fortsetzen (seit 1.6.0): Hinweis weg, Zwischenstände gelöscht. Der Eintrag im
    Verlauf bleibt."""
    job = db.get_job(job_id)
    if job is None:
        raise ResumeError(t(f"Unbekannter Auftrag: {job_id}", f"Unknown job: {job_id}"))
    if job.status in ("queued", "running"):
        raise ResumeError(t("Der Auftrag wartet oder läuft gerade.", "The job is queued or running."))
    db.update_job(job_id, interrupted=0)
    freed = resume.discard(job_id)
    _publish({"type": "job.dismissed", "job_id": job_id})
    return {"ok": True, "job_id": job_id, "freed_bytes": freed}


async def start() -> None:
    global _gpu_queue, _io_queue, _text_queue, _render_queue, _loop, _stopping, _main_card
    _stopping = False
    _main_card = asyncio.Lock()
    _loop = asyncio.get_running_loop()
    _gpu_queue = _GpuQueue()
    _io_queue = asyncio.Queue()
    _text_queue = asyncio.Queue()
    _render_queue = asyncio.Queue()
    _workers.append(asyncio.create_task(_worker_loop(_render_queue, "render"), name="nvai-render-worker"))
    _workers.append(asyncio.create_task(_worker_loop(_text_queue, "text"), name="nvai-text-worker"))
    _workers.append(asyncio.create_task(_worker_loop(_gpu_queue, "gpu"), name="nvai-gpu-worker"))
    _workers.append(asyncio.create_task(_second_loop(), name="nvai-second-worker"))
    _workers.append(asyncio.create_task(_worker_loop(_io_queue, "io"), name="nvai-io-worker"))
    await _requeue_orphans()


async def shutdown() -> None:
    global _stopping
    _stopping = True
    for w in _workers:
        w.cancel()
    if _workers:
        # nicht ewig warten: Ein Handler, der seinen Abbruch verschluckt, darf das Beenden nicht aufhalten (sonst
        # liefen comfy.stop() und das Beenden der Mesh-Worker im Lifespan nie)
        await asyncio.wait(_workers, timeout=15)
    _workers.clear()
    if apart := [task for task in _running.values() if not task.done()]:  # dekodiert gerade auf der zweiten Karte
        for task in apart:
            task.cancel()
        await asyncio.wait(apart, timeout=15)


# --------------------------------------------------------- Handler

def _same_gpu(a: str, b: str) -> bool:
    """Teilen sich zwei Aufgaben (gpu.ROLES) eine Karte? Mit einer Karte immer; mit einer Remote-GPU nie: Dort rechnet nur
    ComfyUI, die Worker bleiben auf diesem PC."""
    if remote.active():
        return False
    if not gpu.multi_gpu():
        return True
    return gpu.index_for(a) == gpu.index_for(b)


# Größe (Download, GB) der zuletzt in ComfyUI geladenen Modelle nach Namen, für _switch_needs_free (seit 1.8.3)
_loaded_gb: dict[str, float] = {}


def _switch_needs_free(prev: str | None, entry: dict[str, Any]) -> bool:
    """Vor einem Videomodell den Speicher des vorigen Modells freigeben, auf Rechnern unter 48 GB Arbeitsspeicher
    (etwa 32 GB), wenn beide Modelle zusammen nicht hineinpassen (8 GB Luft für System und Programme). ComfyUI hielte
    das vorige sonst im RAM und lagerte beim Laden des neuen aus. Mit 48 GB und mehr bleibt alles wie bisher: Dort
    ist ungemessen, ob es hilft (LTX-2.5 37,5 GB und Wan 2.2 A14B 38 GB träfe die Regel bei jedem Wechsel)."""
    if not prev or prev == _name(entry) or entry.get("kind") != "video":
        return False
    if entry.get("family") == magi2.FAMILY:
        return True  # füllt den freien Arbeitsspeicher selbst mit seinen Experten: Was ComfyUI hielte, fehlte ihm
    ram = gpu.ram_gb()
    if not ram or ram >= 48:
        return False
    return _loaded_gb.get(prev, 0.0) + float(entry.get("size_gb") or 0) + 8.0 > ram


async def _unload_workers(ctx: Any, keep: tuple[str, ...] = ()) -> None:
    """Ein Worker (3D, Jeveration, Sprecherstimme) haelt sein Modell im VRAM, bis er entladen wird. Bliebe er stehen,
    faende ein grosses Modell keinen Platz mehr -- die Gegenrichtung macht _img23d bereits. Rechnet er auf einer
    anderen Karte, darf er bleiben; `keep` nennt Worker, die bleiben sollen."""
    # Alle zugleich fragen (seit 1.16.0): Ein geschlossener Port kostet unter Windows 0,25 s, nacheinander waren das vor jedem Clip
    # und jedem Bild 1,3 s
    there = [w for w in mesh_workers.sharing() if w.name not in keep]
    for w, up in zip(there, await asyncio.gather(*(w.is_running() for w in there))):
        if up:
            ctx.progress(0.0, t(f"entlade {w.name}", f"unloading {w.name}"))
            await _clear(w)


async def _clear(w: mesh_workers.MeshWorker) -> None:
    """Einen Worker von der Karte nehmen. Auf einer kleinen zweiten Karte endet er ganz (seit 1.17.0): Auch entladen hält er 0,6 GB
    Grafikspeicher und 5 GB zugesagten Arbeitsspeicher, und dort fehlt beides dem Nächsten. Ein Neustart dauert rund 3 s."""
    if lanes.second.get() and (gpu.vram_gb() or 0) < 12 and w.alive():
        await asyncio.to_thread(w.stop)
    else:
        await w.unload()


async def _ensure_backend(ctx: JobContext) -> None:
    await _unload_workers(ctx)

    far = comfy.MAIN
    if far.remote:
        if not await far.is_running():
            ctx.progress(0.0, t("Remote-GPU wird vorbereitet", "preparing the remote GPU"), phase="start")
        await far.ensure(lambda f, s: ctx.progress(0.0, t(f"Remote-GPU: {s}", f"remote GPU: {s}"), phase="start"))
        return
    if not await comfy.is_running():
        # Andere Karte als bei der Einrichtung (seit 1.9.16 auch hier, vorher nur in comfy.ensure): ComfyUI stürzte sonst
        # beim Start ab oder rechnete stundenlang auf dem Prozessor
        from . import card_change
        if reason := await asyncio.to_thread(card_change.blocker):
            raise RuntimeError(reason)
        # Nur melden, wenn es wirklich startet (seit 0.5.42): Vorher stand die Meldung bei jedem Auftrag kurz da, und die
        # Anzeige in Phasen hätte jedes Mal einen Start gezeigt
        ctx.progress(0.0, t("GPU-Backend wird gestartet", "starting GPU backend"), phase="start")
        comfy.start()
        if not await comfy.wait_until_ready():
            raise comfy.MAIN.not_started()


def _resolve_model(p: dict[str, Any], kind: str) -> dict[str, Any]:
    model_id = (registry.audio_model_for(p.get("seconds"), p.get("model_id")) if kind == "audio"
                else p.get("model_id") or registry.get_active_model(kind))
    if not model_id:
        label = {"image": t("Bild", "image"), "video": t("Video", "video"), "audio": t("Ton", "audio"),
                 "3d": "3D", "speech": t("Sprach", "speech"), "singing": t("Gesangs", "singing")}.get(kind, kind)
        raise RuntimeError(t(
            f"Kein {label}-Modell installiert. Erst eines unter 'Modelle' herunterladen.",
            f"No {label} model installed. Download one under 'Models' first.",
        ))
    entry = registry.get_entry(model_id)
    if entry is None:
        raise RuntimeError(t(f"Unbekanntes Modell: {model_id}", f"Unknown model: {model_id}"))
    if not registry.is_installed(entry) and (there := registry.version_there(entry)) is not None:
        entry = there  # Remote-GPU: dasselbe Modell in der Fassung, die dort liegt (INT8 statt NVFP4)
    if not registry.is_installed(entry):
        # Snapshot-Modelle (ganze Repos wie TRELLIS.2) haben kein "file", nur "repo".
        missing = [f.get("file") or f["repo"] for f in entry["files"]
                   if not f.get("optional") and not registry.file_there(f)]
        raise RuntimeError(t(
            f"Modell '{model_id}' unvollständig. Fehlt: {', '.join(missing)}",
            f"Model '{model_id}' is incomplete. Missing: {', '.join(missing)}",
        ))
    if entry.get("workflow") is None:
        raise RuntimeError(t(
            f"Für '{model_id}' gibt es noch keinen Workflow-Builder.",
            f"There is no workflow builder for '{model_id}' yet.",
        ))
    if not registry.usable_here(entry):  # das aktive, wenn keins der geladenen auf dieser Karte rechnet
        raise RuntimeError(registry.not_here(entry))
    return entry


def _resolve_loras(p: dict[str, Any], entry: dict[str, Any]) -> list[dict[str, Any]]:
    """LoRA-Angaben der Anfrage pruefen und in Dateinamen fuer loras.apply uebersetzen."""
    out = []
    for ref in p.get("loras") or []:
        lora = registry.get_entry(ref["model_id"])
        if lora is None or lora.get("kind") != "lora":
            raise RuntimeError(t(f"Unbekannte LoRA: {ref['model_id']}", f"Unknown LoRA: {ref['model_id']}"))
        if not registry.is_installed(lora):
            raise RuntimeError(t(f"LoRA '{lora['name']}' ist nicht geladen.",
                                 f"LoRA '{lora['name']}' is not downloaded."))
        if not loras.compatible(lora, entry):
            raise RuntimeError(t(
                f"LoRA '{lora['name']}' ist für {loras.BASES.get(lora['family'], lora['family'])} "
                f"und passt nicht zu {_name(entry)}.",
                f"LoRA '{lora['name']}' is for {loras.BASES.get(lora['family'], lora['family'])} "
                f"and does not fit {_name(entry)}."))
        name = workflows.file_name(lora["files"][0])
        # Wan 2.2 A14B: Zuordnung des Nutzers (high, low, both), sonst der Dateiname
        out.append({"model_id": lora["id"], "file": name, "path": str(registry.file_path(lora["files"][0])), "strength": float(ref.get("strength", 1.0)),
                    "expert": loras.expert_for(lora, name)})
    return out


def _workflow_timeout(job: Job, kind: str) -> float:
    """Obergrenze für einen ComfyUI-Lauf in Sekunden: Video 60 min, sonst 15 min. Das reicht auf der Referenzkarte, auf
    langsameren Karten nicht immer (seit 1.6.0): Eine RX 9060 XT rechnet laut Katalog mit einem Drittel der
    Geschwindigkeit (in GitHub-Issue #5 an LTX-2.5 bestätigt), vier Qwen-Bilder in einem Auftrag wären dort rund 20 min
    und liefen in „Timeout nach 900 s“. Deshalb mindestens das Dreifache der Schätzung für diese Karte (estimate.one:
    eigene Läufe, sonst Referenz durch Geschwindigkeit) plus Laden, höchstens 6 Stunden; kürzer als bisher wird sie nie."""
    base = 3600.0 if kind == "video" else 900.0
    try:
        from . import estimate
        est = estimate.one(job.kind, job.params, True)
        seconds = float(est.get("seconds") or 0.0) + sum(float(v) for v in (est.get("cold") or {}).values())
    except Exception:  # noqa: BLE001 - ohne Schätzung gilt die feste Grenze
        return base
    return max(base, min(6 * 3600.0, 3.0 * seconds + 300.0))


def _where_meta() -> dict[str, Any]:
    """Am Ergebnis festhalten, dass es auf einer Remote-GPU entstand, auf welchem Server und welcher Karte, oder auf der
    zweiten Karte dieses Rechners (seit 1.16.0)."""
    if lanes.second.get():
        return {"computed_on": gpu.detect().get("name")}
    card, server = remote.card(), remote.active()
    return {"remote_gpu": card["name"], "remote_server": server["name"]} if card and server else {}


def _other_noise(p: dict[str, Any]) -> None:
    """Bild aus Bild (seit 1.10.0): Mit dem Seed, aus dem auch das Ausgangsbild entstand, legt sich dasselbe Rauschen ein zweites
    Mal darüber. Der Himmel wurde körnig und Kanten fransten aus, über ComfyUI wie über Vulkan (23.12.2026, Juggernaut XL, Stärke
    0,5: Körnung 2,3 statt 0,7 Graustufen), mit jedem anderen Seed nicht. Dann zählt der Seed um 1000 weiter, damit sich auch
    ein Stapel nicht überschneidet. Die neue Zahl steht am Ergebnis, derselbe Auftrag gibt wieder dasselbe Bild."""
    if not p.get("image_asset_id") or p.get("seed") is None or any(p.get("outpaint") or []) \
            or float(p.get("denoise") or 1.0) >= 1.0:
        return
    source = db.get_asset(p["image_asset_id"])
    if source is not None and (source.meta or {}).get("seed") == int(p["seed"]):
        p["seed"] = int(p["seed"]) + 1000


_watching: set[asyncio.Task] = set()
_foreign: dict[str, list[dict[str, Any]]] = {}  # Auftrag → fremde Programme, die dabei auf derselben Karte rechneten


async def _watch_others(job: Job, ctx: JobContext) -> None:
    """Ist die GPU frei? (seit 1.9.11, gpu_busy.py): Fremde Last steht in der Fortschrittszeile und am Ergebnis, damit niemand eine
    langsame Zeit dem Modell anlastet. Abgelehnt wird beim Abschicken (main._require_free_gpu). Seit 1.16.0 neben dem Auftrag: Die
    Auskunft von Windows braucht rund 4 s, und so lange stand die Karte vor jedem Video."""
    from . import gpu_busy
    with contextlib.suppress(Exception):  # die Auskunft darf nie einen Auftrag stören
        busy = await asyncio.to_thread(gpu_busy.check, True)
        now = db.get_job(job.id)
        if busy["free"] or now is None or now.status != "running":
            return
        _foreign[job.id] = [{k: r[k] for k in ("name", "pid", "load_pct", "vram_mb")} for r in busy["busy"]]
        ctx.progress(now.progress or 0.0, busy["text"])


async def _run_generation(job: Job, ctx: JobContext, kind: str, extra_meta: dict[str, Any]) -> list[str]:
    """Gemeinsamer Pfad fuer Bild, Audio und Video: Modell aufloesen, Graph bauen,
    ausfuehren, Ergebnisse in die Library legen."""
    p = job.params
    entry = _resolve_model(p, kind)
    if kind == "image":
        _other_noise(p)
    from . import audiocpp
    if audiocpp.handles(entry, kind):
        return await _run_audiocpp(job, ctx, entry, extra_meta)
    if kind == "video" and not remote.active():
        watch = asyncio.create_task(_watch_others(job, ctx))
        _watching.add(watch)  # asyncio hält eigene Aufgaben nur schwach fest
        watch.add_done_callback(_watching.discard)
    from . import tela
    if tela.handles(entry, kind, p):
        return await _run_tela(job, ctx, entry, kind, extra_meta)
    if sdcpp.handles(entry, kind, job.params):
        return await _run_sdcpp(job, ctx, entry, kind, extra_meta)
    if entry.get("engine") == "sdcpp":
        # GGUF-Modelle fuer Karten ohne CUDA/ROCm (catalog.VULKAN_IMAGE_MODELS): ComfyUI hat fuer sie keinen Workflow
        raise RuntimeError(t(
            f"„{_name(entry)}“ rechnet nur über die Vulkan-Engine (stable-diffusion.cpp), und die ist hier nicht aktiv.",
            f"“{_name(entry)}” only computes through the Vulkan engine (stable-diffusion.cpp), which is not active here."))
    # Lange Videos auf Karten bis 16 GB (seit 1.9.11, vram_guard): ruhende Worker beenden, den Speicher vorher gerechneter
    # Modelle freigeben; währenddessen messen, ob Windows auslagert
    guard = vram_guard.applies(entry, kind)
    if guard:
        extra_meta = {**extra_meta, **await vram_guard.before(ctx, entry, _name(entry))}
    await _ensure_backend(ctx)
    if card := remote.card():  # eigene Zeiten: Läufe dort zählen nicht für diesen PC und umgekehrt (estimate._history)
        from . import estimate
        _note_engine(job, estimate.remote_way(entry, p, card))
    if kind == "video" and p.get("master", True) and not await comfy.has_node(workflows.MASTER_NODE):
        # ComfyUI lief schon, bevor der Knoten dazukam: diesmal nur das MP4, ab dem naechsten Start mit Master
        p = {**p, "master": False}
    # Zwischenstände nach jeder Stufe (LTX-2.5, Wan 2.2 A14B, „Bestes Bild“ von MiniMax H3): ein abgebrochener Auftrag setzt
    # dort wieder an
    if kind == "video" and (entry.get("workflow") in workflows.RESUME_WORKFLOWS or p.get("quality") == "refine") \
            and await comfy.has_node(workflows.CHECKPOINT_NODE):
        p = {**p, "resume_dir": str(resume.job_dir(job.id))}
    # LTX-2.5 nahtlos dekodieren (5.12.2026, workflows.LTX_DECODE_NODE); ein ComfyUI, das älter ist als der Knoten,
    # dekodiert wie bisher
    if kind == "video" and entry.get("workflow") == "ltx25" and await comfy.has_node(workflows.LTX_DECODE_NODE):
        p = {**p, "seamless_decode": True}

    if (p.get("step_cache") or p.get("sparse_attention") == "spark-attn") and not await comfy.has_node(workflows.CACHE_NODE):
        # ComfyUI vor 0.50 (gemieteter Server, der noch nicht neu eingerichtet ist): wie bisher mit sol-attn, ohne Schritt-Cache;
        # LTX-2.5 rechnet dann dicht (sol-attn war dort in DFR langsamer und weicht im Bild stärker ab)
        older = {"step_cache": None}
        if p.get("sparse_attention") == "spark-attn":
            older["sparse_attention"] = None if entry.get("family") in ("ltx25", longcat.FAMILY) else "sol-attn"
        p, extra_meta = {**p, **older}, {**extra_meta, **older}

    if kind == "video":
        # MiniMax H3 FL2VA: Prompt im MiniMax-Format wie beim tela-Weg (seit 1.9.14, minimax_prompt.py)
        from . import minimax_prompt
        sent, fmt_meta = minimax_prompt.for_job(entry, p)
        if sent:
            p = {**p, "prompt": sent}
        extra_meta = {**extra_meta, **fmt_meta}
    if entry.get("workflow") in workflows.FLUX3_WORKFLOWS:
        p = {**p, "vram_gb": gpu.vram_gb()}  # teilt Stapel mit vielen Referenzen (workflows.images_per_pass)
    graph, seed = workflows.build(entry, p)
    # Fortgesetzt: Der Vorsatz bleibt über den ganzen Lauf stehen (Schritte zählen nur die verbleibenden Stufen)
    resumed = workflows.resumed_stages(graph)
    lead = t(f"fortgesetzt nach {resumed} Stufe(n) · ", f"resumed after {resumed} stage(s) · ") if resumed else ""
    for node in (workflows.FULL_MASK_NODE, workflows.DOUBLE_RATE_NODE, workflows.FULL_GUIDE_NODE):
        if any(n.get("class_type") == node for n in graph.values()) and not await comfy.has_node(node):
            # ComfyUI lief schon, bevor der Knoten dazukam (eigene Knoten liest es nur beim Start)
            raise RuntimeError(t(
                "Dieser Weg braucht einen neuen ComfyUI-Knoten: bitte NVAI-open einmal neu starten.",
                "This needs a new ComfyUI node: please restart NVAI-open once."))
    lora_files = _resolve_loras(p, entry)
    if lora_files:
        loras.apply(graph, lora_files)
        if p.get("quality") == "refine":
            minimax.refine_loras(graph, lora_files)
        extra_meta = {**extra_meta, "loras": [
            {"model_id": lo["model_id"], "strength": lo["strength"]} for lo in lora_files]}
    if kind == "image" and attention.images_active(entry):
        # Schalter „INT8-Attention auch für Bilder“ (seit 1.6.0): schneller, bei gleichem Seed ein anderes Bild
        graph = attention.apply_images(graph)
        extra_meta = {**extra_meta, "int8_attention": True}
    # Wechsel auf ein großes Videomodell, und beide passen nicht zusammen in den Arbeitsspeicher (seit 1.8.3, Bericht
    # eines Testers mit 32 GB RAM: Wan 2.2 A14B nach LTX-2.5 belegte 98 % des Grafikspeichers und 1,4 GB geteilten):
    # vorher freigeben, statt ComfyUI mitten im Laden auslagern zu lassen
    if _switch_needs_free(comfy.loaded_model(), entry):
        ctx.progress(0.01, t("gibt den Speicher des vorigen Modells frei", "freeing the previous model's memory"),
                     phase="load")
        await comfy.free_memory()
    # Lag ein anderes Modell im Speicher, lädt ComfyUI jetzt erst (Phase „Modell lädt“ bis zum ersten Schritt)
    fresh = comfy.loaded_model() != _name(entry)
    comfy.set_loaded_model(_name(entry))  # fuer die VRAM-Anzeige
    _loaded_gb[_name(entry)] = float(entry.get("size_gb") or 0)
    ctx.progress(0.02, lead + t("generiert", "generating"), phase="load" if fresh else "")

    def on_progress(frac: float, stage: str) -> None:
        # 2..98 % bleiben fuer das Sampling, der Rest fuer Start und Speichern.
        ctx.progress(0.02 + frac * 0.96, lead + stage)

    # Video braucht deutlich mehr Luft: Wan 2.2 A14B laedt mitten im Lauf den
    # zweiten Experten nach, das allein kostet Minuten.
    timeout = await asyncio.to_thread(_workflow_timeout, job, kind)
    masters: list[Path] = []
    if p.get("outpaint_passes"):
        paths, outpaint_meta = await _outpaint_passes(ctx, entry, p, lora_files, seed)
        extra_meta = {**extra_meta, **outpaint_meta}
    elif p.get("inpaint_reference"):
        paths, fill_meta = await _inpaint_by_reference(entry, p, graph, lora_files, seed, on_progress)
        extra_meta = {**extra_meta, **fill_meta}
    else:
        # INT8-Attention mit Beleg (seit 1.8.3): der zählende Knoten meldet, wie oft der Kern wirklich rechnete
        counted = await comfy.tag_attention(graph, job.id)
        # Seit 1.9.8: auf Radeons maskierte Attention (Endbild, Schleife) in Stücken, unter 2^31 Elementen je Aufruf
        if await comfy.chunk_masked_attention(graph):
            extra_meta = {**extra_meta, "masked_attention_chunks": True}
        parts = workflows.split_decode(graph, p.get("resume_dir")) if kind == "video" and await _can_split(job, entry) else None

        def saving() -> None:  # die Karte ist fertig: Der nächste Auftrag darf anfangen, dieser schreibt noch
            ctx.progress(0.99, t("speichert", "saving"), phase="save")
            _let_next(job)
        if parts:
            paths, run_meta, took = await _run_split(job, ctx, entry, parts, on_progress, timeout, masters, guard, saving)
        else:
            t_run, t_done = time.monotonic(), 0.0

            def rendered() -> None:
                nonlocal t_done
                t_done = time.monotonic()
                meter.stop()
                saving()
            async with vram_guard.SwapMeter(guard) as meter:
                paths = await comfy.run_workflow(graph, on_progress=on_progress, timeout=timeout, masters=masters,
                                                 on_rendered=rendered if kind == "video" else None)
            run_meta, took = meter.meta(), (t_done or time.monotonic()) - t_run
        # Rechenweg und Rechenzeit für die Clip-Info (seit 1.9.14; tela schreibt beides selbst)
        extra_meta = {**extra_meta, **run_meta, **_where_meta(), "engine": "comfyui", "engine_s": round(took, 1)}
        if counted:
            extra_meta = {**extra_meta, **comfy.attention_meta(job.id)}
    ctx.progress(0.99, t("speichert", "saving"), phase="save")

    if not paths:
        raise RuntimeError(t("ComfyUI lieferte keine Ausgabedatei zurück.",
                             "ComfyUI returned no output file."))
    if extra_meta.get("draft"):  # Entwurf (seit 1.10.0): „Final“ rechnet ab diesem Latent weiter
        kept = await asyncio.to_thread(drafts.keep, p.get("resume_dir"), extra_meta["draft"]["stage"], paths[0])
        if kept:
            extra_meta = {**extra_meta, "latent": kept}
    elif p.get("quality") == "refine":  # „Bestes Bild“ (MiniMax H3): „Finalisieren“ rechnet ab der ersten Stufe weiter
        kept = await asyncio.to_thread(drafts.keep_first, p, paths[0])
        if kept:
            extra_meta = {**extra_meta, "latent": kept}
    ids = _store_assets(job, entry, paths, seed, masters, extra_meta)
    if p.get("resume_dir"):
        await asyncio.to_thread(resume.discard, job.id)  # fertig: die Zwischenstände braucht niemand mehr
    return ids


async def _prepare_tela(ctx: JobContext, entry: dict[str, Any]) -> dict[str, Any]:
    """Vor einem Lauf mit tela: Fehlt das Programm in dieser Fassung (rund 600 MB samt ffmpeg), kommt es jetzt. ComfyUI
    und die Worker geben den Grafikspeicher frei: tela plant ihn selbst und streamt, was nicht passt (tela #171: neben
    fremder Belegung hängt es sonst). Seit 1.12.4 enden dazu wie vor Videos in ComfyUI die ruhenden Worker (eine nur
    entladene Sprecherstimme hält 0,6 GB Grafikspeicher und 4 GB zugesagten Arbeitsspeicher) und, wenn Windows nur noch
    wenig Arbeitsspeicher zusagt, ComfyUI selbst. Zurück kommt, was davon in die Metadaten gehört."""
    from . import engine
    if not (engine.installed("tela") and engine.current("tela")):
        mb = round(sum(f[2] for f in engine.PACKAGES["tela"]["files"]) / 1e6)
        ctx.progress(0.01, t(f"lädt tela (einmalig, rund {mb} MB)", f"downloading tela (once, about {mb} MB)"),
                     phase="load")
        await engine.ensure("tela")
    if lanes.second.get():  # Auf der zweiten Karte nur deren ComfyUI beenden (es hält 0,5 von 8 GB), nebenan wird gerechnet
        if await comfy.SECOND.is_running():
            await comfy.SECOND.shutdown()
        await _unload_workers(ctx)
        return {"commit_free_gb": await asyncio.to_thread(gpu.commit_free_gb)}
    meta = await vram_guard.before(ctx, entry, _name(entry)) if vram_guard.applies(entry, "video") else {}
    await _unload_workers(ctx)
    await comfy.free_memory()
    await asyncio.sleep(1.5)  # ComfyUI gibt nach /free mit kurzer Verzögerung frei
    return {**meta, **await vram_guard.room_for_tela(ctx)}


def _note_engine(job: Job, name: str) -> None:
    """Rechenweg am Auftrag merken: Die Schätzung (estimate._history) vergleicht nur Läufe desselben Wegs. Aus der Datenbank
    ergänzt, nicht aus job.params: Handler schreiben dort abgeleitete Werte hinein (Kopien, Anweisungen, den Seed)."""
    stored = (db.get_job(job.id) or job).params
    db.update_job(job.id, params={**stored, "run_engine": name})
    job.params["run_engine"] = name


async def _run_tela(job: Job, ctx: JobContext, entry: dict[str, Any], kind: str,
                    extra_meta: dict[str, Any]) -> list[str]:
    """MiniMax H3 über tela (seit 1.9.11, tela.py) statt über ComfyUI, auf NVIDIA RTX 30/40/50."""
    from . import tela
    p = dict(job.params)
    extra_meta = {**extra_meta, **await _prepare_tela(ctx, entry)}
    _note_engine(job, "tela")
    p["keep_stage"] = str(resume.job_dir(job.id))
    # Prompt im MiniMax-Format (seit 1.9.14, minimax_prompt.py): gemessen schärfere Gesichter ohne Mehrzeit; der Auftrag
    # behält den Prompt des Nutzers, die gesendete Form steht im Asset (prompt_sent)
    from . import minimax_prompt
    sent, fmt_meta = minimax_prompt.for_job(entry, p)
    if sent:
        p["prompt"] = sent
    extra_meta = {**extra_meta, **fmt_meta}
    ctx.progress(0.02, t("generiert (tela)", "generating (tela)"), phase="load")

    def on_progress(frac: float, stage: str) -> None:
        ctx.progress(0.02 + frac * 0.96, stage)

    async with vram_guard.SwapMeter(vram_guard.applies(entry, kind)) as meter:
        paths, masters, meta = await tela.run(entry, p, on_progress)
    ctx.progress(0.99, t("speichert", "saving"), phase="save")
    ids = _store_assets(job, entry, paths, meta["seed"], masters, {**extra_meta, **meta, **meter.meta(), **_where_meta()})
    await asyncio.to_thread(resume.discard, job.id)  # fertig: den gesicherten ersten Durchgang braucht niemand mehr
    return ids


async def _run_sdcpp(job: Job, ctx: JobContext, entry: dict[str, Any], kind: str,
                     extra_meta: dict[str, Any]) -> list[str]:
    """Bilder (SDXL) und Videos (Wan 2.1 1.3B) ueber stable-diffusion.cpp (sdcpp.py) statt ueber ComfyUI: auf Karten
    ohne CUDA/ROCm ueber Vulkan (ComfyUI rechnet dort nur noch auf dem Prozessor: Ton, Prompt ausbauen), seit 0.5.35 auf
    Wunsch auch auf NVIDIA (engine.py). Dort gibt ComfyUI vorher den Grafikspeicher frei, sonst teilen sich beide die Karte."""
    p = job.params
    if kind == "video" and p.get("loras"):
        raise RuntimeError(t("LoRAs für Video gehen mit stable-diffusion.cpp noch nicht.",
                             "LoRAs for video do not work with stable-diffusion.cpp yet."))
    # Radeon mit ROCm und 8 GB (seit 1.5.0): GGUF-Modelle über das Vulkan-Programm, ComfyUI rechnet den Rest; fehlt das
    # Programm (rund 30 MB), kommt es jetzt
    token = sdcpp.force_vulkan(entry)
    try:
        if token is not None:
            from . import engine
            if not (engine.installed("vulkan") and engine.current("vulkan")):  # seit 1.8.1 auch eine alte Fassung
                ctx.progress(0.01, t("lädt die Vulkan-Engine (einmalig, rund 30 MB)",
                                     "loading the Vulkan engine (once, about 30 MB)"))
                await engine.ensure("vulkan")
        return await _run_sdcpp_inner(job, ctx, entry, kind, extra_meta)
    finally:
        sdcpp.reset_force(token)


async def _run_sdcpp_inner(job: Job, ctx: JobContext, entry: dict[str, Any], kind: str,
                           extra_meta: dict[str, Any]) -> list[str]:
    p = job.params
    if gpu.cpu_mode() is None:
        # Seit 1.8.1 auch hier: geladene Worker (3D, Jeveration, Sprecherstimme) räumen wie _ensure_backend; sd.cpp teilte
        # sich die Karte sonst mit einem 3D-Modell von 14 GB
        await _unload_workers(ctx)
        if sdcpp.backend() == "vulkan":
            # Ueber Vulkan reicht Freigeben nicht: Nach H3-Tiny und PAN 2 hielt ComfyUI trotz /free Speicher, den Windows
            # dem Vulkan-Prozess nur im Arbeitsspeicher gab; SDXL dekodierte 72 statt 1,6 s (22.11.2026, notizen/gpu.md).
            # ComfyUI startet beim naechsten eigenen Auftrag von selbst neu (rund 30 s).
            await comfy.MAIN.shutdown()
        else:
            await comfy.free_memory()
    lora_files = _resolve_loras(p, entry) if kind == "image" else []
    if lora_files:
        extra_meta = {**extra_meta, "loras": [
            {"model_id": lo["model_id"], "strength": lo["strength"]} for lo in lora_files]}
    ctx.progress(0.02, t(f"generiert ({sdcpp.backend_label()})", f"generating ({sdcpp.backend_label()})"))

    def on_progress(frac: float, stage: str) -> None:
        ctx.progress(0.02 + frac * 0.96, stage)

    if kind == "image":
        paths, meta = await sdcpp.run_image(entry, p, lora_files, on_progress)
        masters: list[Path] = []
    else:
        paths, masters, meta = await sdcpp.run_video(entry, p, on_progress)
    ctx.progress(0.99, t("speichert", "saving"))
    return _store_assets(job, entry, paths, meta["seed"], masters, {**extra_meta, **meta})


async def _run_audiocpp(job: Job, ctx: JobContext, entry: dict[str, Any], extra_meta: dict[str, Any]) -> list[str]:
    """Karten ohne CUDA/ROCm: Musik und Geraeusche ueber audio.cpp und Vulkan (audiocpp.py, seit 0.5.35)."""
    from . import audiocpp
    ctx.progress(0.02, t("erzeugt Ton (Vulkan)", "generating sound (Vulkan)"))

    def on_progress(frac: float, stage: str) -> None:
        ctx.progress(0.02 + frac * 0.96, stage)

    paths, meta = await audiocpp.run_audio(entry, job.params, on_progress)
    ctx.progress(0.99, t("speichert", "saving"))
    return _store_assets(job, entry, paths, meta["seed"], [], {**extra_meta, **meta})


async def _tts_vulkan(job: Job, ctx: JobContext, entry: dict[str, Any]) -> list[str]:
    """Karten ohne CUDA/ROCm: Sprecherstimme ueber audio.cpp und Vulkan (seit 0.5.35), mit denselben Modellordnern wie
    der CUDA-Weg; gemessen ohne Matrix-Einheiten rund 7 s Sprache in 21 s."""
    from . import audiocpp
    import wave
    p = job.params
    dirs = {("design" if "VoiceDesign" in f["repo"] else "clone"): registry.file_path(f) for f in entry["files"]}
    ref_path: Path | None = None
    if p.get("voice_asset_id"):
        ref = db.get_asset(p["voice_asset_id"])
        ref_path = db.asset_file(ref.filename) if ref is not None else None
        if ref_path is None or not ref_path.exists():
            raise RuntimeError(t(f"Aufnahme nicht gefunden: {p['voice_asset_id']}",
                                 f"Recording not found: {p['voice_asset_id']}"))

    def on_progress(frac: float, stage: str) -> None:
        ctx.progress(0.02 + frac * 0.96, stage)

    p = {**p, "voice_text": _voice_words(p)}
    out, info = await audiocpp.run_speech(entry, p, dirs, ref_path, on_progress)
    meta: dict[str, Any] = {"speech": True, "text": p["text"], "voice": p.get("voice") or "", **info}
    try:
        with wave.open(str(out)) as w:
            meta |= {"seconds": round(w.getnframes() / w.getframerate(), 2), "sample_rate": w.getframerate()}
    except (OSError, wave.Error):
        pass
    if ref_path is not None:
        meta |= {"voice_asset_id": p["voice_asset_id"], "voice_text": p["voice_text"], **_accent_meta(p, entry),
                 "voice_reference": "text" if p["voice_text"] else "x_vector"}
    asset = db.create_asset(kind="audio", filename=out.name, job_id=job.id, prompt=p["text"], model_id=entry["id"],
                            meta=meta)
    return [asset.id]


def _badge_meta(p: dict[str, Any]) -> dict[str, str]:
    """Herkunft mit Veröffentlichungs-Marke aus den Eingangs-Assets eines Auftrags (Startbild, Endbild, Referenzen,
    Quelle beim Hochrechnen, Verlängern …): Abgeleitetes erbt sie als meta.badge_model (Nutzer 27.11.: hochgerechnete
    MiniMax-Clips trugen keine Marke). Ob sie gezeigt wird, prüft die Anzeige mit dem aktuellen Lizenzhaken."""
    ids: list[str] = []
    for key, value in p.items():
        if key.endswith("asset_id") and isinstance(value, str) and value:
            ids.append(value)
        elif key.endswith("asset_ids") and isinstance(value, list):
            ids += [x for x in value if isinstance(x, str) and x]
    for aid in ids:
        badge = registry.badge_model_of(db.get_asset(aid))
        if badge:
            return {"badge_model": badge}
    return {}


# Verweise in meta, über die Abgeleitetes auf seine Quelle zeigt (Hochrechnen, Verlängern, letztes Bild im Studio)
_SOURCE_LINKS = ("source_asset_id", "extended_from", "studio_last_frame_of")


def backfill_badges() -> int:
    """Beim Start: Abgeleitetes, das vor dem 27.11.2026 entstand (etwa hochgerechnete MiniMax-Clips), bekommt die
    Herkunft mit Veröffentlichungs-Marke nachgetragen (meta.badge_model), wenn seine Quelle sie hat. Mehrere Runden
    für Ketten (verlängert, dann hochgerechnet). Gibt die Zahl der nachgetragenen Assets zurück."""
    found = 0
    candidates: dict[str, Any] = {}
    for key in _SOURCE_LINKS:
        for a in db.list_assets(limit=1_000_000, query=key):
            if (a.meta or {}).get(key):
                candidates[a.id] = a
    for _ in range(4):
        changed = 0
        for aid, a in list(candidates.items()):
            if registry.badge_model_of(a):
                candidates.pop(aid)
                continue
            for key in _SOURCE_LINKS:
                src = db.get_asset(str((a.meta or {}).get(key) or ""))
                badge = registry.badge_model_of(src)
                if badge:
                    candidates[aid] = db.update_asset_meta(aid, {"badge_model": badge}) or a
                    changed += 1
                    break
        found += changed
        if not changed:
            break
    return found


def _store_assets(job: Job, entry: dict[str, Any], paths: list[Path], seed: int, masters: list[Path],
                  extra_meta: dict[str, Any]) -> list[str]:
    """Ergebnisse als Assets eintragen (ComfyUI- und Vulkan-Weg)."""
    p = job.params
    d = workflows.defaults_for_entry(entry)
    fixed = workflows.FIXED_SETTINGS.get(entry["workflow"], ())
    ignored = workflows.ignored_settings(entry["workflow"], p)
    badge = _badge_meta(p)
    if foreign := _foreign.pop(job.id, None):
        extra_meta = {**extra_meta, "gpu_busy": foreign}
    asset_ids = []
    for i, path in enumerate(paths):
        meta = {
            "seed": seed,
            # was wirklich lief: fest vorgegebene Werte nicht aus dem Auftrag (seit 1.9.16)
            "steps": d["steps"] if "steps" in fixed else p.get("steps") or d["steps"],
            "cfg": d["cfg"] if "cfg" in fixed or p.get("cfg") is None else p["cfg"],
            "negative_prompt": p.get("negative_prompt", ""),
            **({"ignored": ignored} if ignored else {}),
            "model_name": _name(entry),
            **own_kernels.meta(entry),  # wer gerechnet hat: eigene Kerne oder ComfyUI (seit 1.19.0)
            **extra_meta,
            **badge,
        }
        if i < len(masters) and comfy.kind_for(path) == "video":
            meta["master"] = masters[i].name  # verlustfreie Fassung (FFV1/MKV) neben dem MP4
        asset = db.create_asset(
            kind=comfy.kind_for(path),
            filename=path.name,
            job_id=job.id,
            prompt=p.get("prompt", ""),
            model_id=entry["id"],
            meta=meta,
        )
        asset_ids.append(asset.id)
    return asset_ids


def master_path(asset: Any) -> Path | None:
    """Der verlustfreie Master eines Video-Assets, wenn es einen gibt (meta.master)."""
    name = (asset.meta or {}).get("master") if asset is not None else None
    path = config.ASSET_DIR / name if name else None
    return path if path is not None and path.exists() else None


# Reserve beim Erweitern (Anteil der Bildseite) und Mindest-Korrelation, darunter wird neu gerechnet.
OUTPAINT_RESERVE = 0.08     # je neuer Seite, Anteil des fertigen Bildes
OUTPAINT_MIN_SCORE = 0.9
OUTPAINT_MAX_GAP = 0.15     # so viel eines neuen Randes darf fehlen und gedehnt werden
OUTPAINT_MAX_SEAM = 14.0    # mittlerer Unterschied entlang der Naht (0 bis 255), gemessen 4,5 bis 12


def _outpaint_flaw(info: dict[str, Any], edges: list[int]) -> float:
    """Wie sehr missriet ein Durchgang beim Erweitern? Über 1 lohnt ein zweiter Versuch: stark umgebaut, dem Modell fehlte am
    Rand viel Bild, oder die Naht ist zu sehen. Ein Bild mit eigenem Rand rettet auch ein zweiter Versuch nicht."""
    if info.get("own_margin"):
        return 0.0
    gap = max((g / e for g, e in zip(info["gap"], edges) if e), default=0.0)
    return max((1 - info["score"]) / (1 - OUTPAINT_MIN_SCORE), gap / OUTPAINT_MAX_GAP,
               info.get("seam", 0.0) / OUTPAINT_MAX_SEAM)


INPAINT_MAX_GREY = 0.08  # Füllen: mehr als 8 % der Fläche noch flach grau -> einmal mit anderem Seed (seit 1.9.2)


async def _outpaint_passes(ctx: JobContext, entry: dict[str, Any], p: dict[str, Any],
                           lora_files: list[dict[str, Any]], seed: int) -> tuple[list[Path], dict[str, Any]]:
    """Outpainting per Referenzbild: je Durchgang Rand anlegen, rechnen, ausrichten (_prepare_outpaint).

    Der erste Durchgang rechnet alle Varianten in einem Lauf, ein zweiter (andere Achse) jede
    Variante einzeln weiter. Gerechnet wird mit 8 % Reserve auf den neuen Seiten; sie faengt den
    Versatz von FLUX ab und wird nach dem Ausrichten abgeschnitten (ohne sie blieben Streifen). Der
    Versatz waechst mit dem ganzen Bild, nicht mit dem Original darin: 407 px hoch in 1072 waren es bis
    92 px, bei 33 px Reserve (27.12.2026).
    Variante missraten (_outpaint_flaw: Korrelation unter 0,9, gemessen 0,82 mit doppelten Beinen,
    grosse Luecke am Rand, sichtbare Naht): einmal mit anderem Seed neu, die bessere bleibt.
    """
    is_flux3 = entry["workflow"] in workflows.FLUX3_WORKFLOWS
    input_dir = config.COMFY_ROOT / "input"
    passes = p["outpaint_passes"]
    batch = int(p.get("batch_size") or 1)
    runs, done = 1 + (len(passes) - 1) * batch, 0
    sources, measured, caption = [p["outpaint_original"]], [], None
    paths: list[Path] = []
    for i, edges in enumerate(passes):
        left, top, right, bottom = edges
        last = i == len(passes) - 1
        produced: list[Path] = []
        for j, src in enumerate(sources):
            dims = imagesize.size(input_dir / src)
            if dims is None:
                raise RuntimeError(t("Zwischenbild nicht lesbar.", "Intermediate image not readable."))
            whole = (dims[0] + left + right, dims[1] + top + bottom)
            reserve = [round(OUTPAINT_RESERVE * whole[k % 2]) if edges[k] else 0 for k in range(4)]
            gen_edges = [e + r for e, r in zip(edges, reserve)]
            ctx.progress(0.02 + 0.96 * done / runs, t("legt den Rand an", "adding the border"))
            padded = await comfy.run_workflow(workflows.outpaint_pad_graph(src, gen_edges))
            if not padded:
                raise RuntimeError(t("ComfyUI lieferte das erweiterte Bild nicht.",
                                     "ComfyUI did not return the extended image."))
            ref = comfy.stage_input(padded[0])
            for path in padded:
                path.unlink(missing_ok=True)
            # Ergebnis nach dem Abschneiden: im letzten Durchgang das Zielformat, davor Bild plus Rand.
            size = (int(p["width"]), int(p["height"])) if last else whole
            pp = {**p, "outpaint": gen_edges, "reference_images": [ref], "caption": None,
                  "width": max(256, round((dims[0] + gen_edges[0] + gen_edges[2]) / 16) * 16),
                  "height": max(256, round((dims[1] + gen_edges[1] + gen_edges[3]) / 16) * 16)}
            if is_flux3:
                # Eigener Cache-Schluessel je Randbild, sonst kaeme eine fremde Beschreibung zurueck.
                await _flux3_caption(pp, entry, [f"outpaint:{ref}"], ctx)
                caption = pp.get("caption") or caption
                # Der Graph nimmt die ausgebaute Beschreibung statt des Prompts; die Anweisung fiel dabei weg und das
                # Grau blieb oben zu 84 % stehen (seit 1.9.5 deshalb auch vor der Beschreibung)
                if pp.get("caption") and not pp["caption"].startswith(OUTPAINT_INSTRUCTION):
                    pp["caption"] = f"{OUTPAINT_INSTRUCTION} {pp['caption']}"

            async def render(n: int, s: int, done: int = done, pp: dict[str, Any] = pp) -> list[Path]:
                graph, _ = workflows.build(entry, {**pp, "seed": s, "batch_size": n})
                if lora_files:
                    loras.apply(graph, lora_files)

                def on_progress(frac: float, stage: str) -> None:
                    ctx.progress(0.02 + 0.96 * (done + frac) / runs, stage)
                return await comfy.run_workflow(graph, on_progress=on_progress, timeout=900.0)

            outs = await render(batch if i == 0 else 1, seed + j)
            done += 1
            for k, out in enumerate(outs):
                info = await _align_outpaint(out, input_dir / src, gen_edges, reserve, size)
                if _outpaint_flaw(info, edges) > 1:
                    retry = await render(1, seed + 1000 + 10 * j + k)
                    if retry:
                        second = await _align_outpaint(retry[0], input_dir / src, gen_edges, reserve, size)
                        if _outpaint_flaw(second, edges) < _outpaint_flaw(info, edges):
                            retry[0].replace(out)
                            info = {**second, "retried": True}
                        else:
                            retry[0].unlink(missing_ok=True)
                measured.append(info)
            produced.extend(outs)
        if not last:
            sources = [comfy.stage_input(path) for path in produced]
            for path in produced:
                path.unlink(missing_ok=True)
        else:
            paths = produced
    meta: dict[str, Any] = {"outpaint_align": measured, "upsampled": caption is not None}
    if caption:
        meta["caption"] = caption
    return paths, meta


async def _align_script(target: Path, *args: Any) -> dict[str, Any]:
    """outpaint_align.py im ComfyUI-venv (numpy, Pillow) aufrufen; `target` muss danach existieren."""
    script = Path(__file__).with_name("outpaint_align.py")
    cleanup.expect(target)
    proc = await asyncio.create_subprocess_exec(
        str(comfy.comfy_python()), "-I", str(script), *(str(a) for a in args),
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out, err = await cleanup.communicate(proc)
    if proc.returncode != 0 or not target.exists():
        raise RuntimeError(t(f"Ausrichten fehlgeschlagen: {err.decode(errors='replace')[-300:]}",
                             f"Aligning failed: {err.decode(errors='replace')[-300:]}"))
    return json.loads(out.decode().strip().splitlines()[-1])


async def _align_outpaint(result: Path, original: Path, edges: list[int], reserve: list[int],
                          size: tuple[int, int]) -> dict[str, Any]:
    """Versatz messen, Original deckungsgleich zuruecklegen, Reserve abschneiden, auf `size` bringen."""
    tmp = result.with_name(result.stem + "_aligned.png")
    info = await _align_script(tmp, result, original, *(int(v) for v in edges), tmp,
                               *(int(v) for v in reserve), size[0], size[1])
    tmp.replace(result)
    return info


async def _inpaint_by_reference(entry: dict[str, Any], p: dict[str, Any], graph: dict[str, Any],
                                lora_files: list[dict[str, Any]], seed: int,
                                on_progress: Any) -> tuple[list[Path], dict[str, Any]]:
    """Fuellen per Referenzbild (_prepare_inpaint_reference): rechnen, jede Variante am Bild
    ausrichten und nur den Maskenbereich einsetzen. Wie beim Erweitern: stark umgebaut
    (Korrelation unter 0,9) oder Grau stehen gelassen (ueber INPAINT_MAX_GREY der Flaeche) -> einmal
    mit anderem Seed neu, die bessere bleibt."""
    input_dir = config.COMFY_ROOT / "input"
    fill = p["inpaint_reference"]
    original, mask = input_dir / fill["original"], input_dir / fill["mask"]

    async def align(path: Path) -> dict[str, Any]:
        tmp = path.with_name(path.stem + "_filled.png")
        info = await _align_script(tmp, "--inpaint", path, original, mask, tmp)
        tmp.replace(path)
        return info

    def better(first: dict[str, Any], second: dict[str, Any]) -> bool:
        """Ist die Wiederholung besser? Stehengebliebenes Grau zählt vor der Ausrichtung."""
        g1, g2 = first.get("grey_left", 0.0), second.get("grey_left", 0.0)
        if g1 > INPAINT_MAX_GREY or g2 > INPAINT_MAX_GREY:
            return g2 < g1
        return second["score"] > first["score"]

    outs = await comfy.run_workflow(graph, on_progress=on_progress, timeout=900.0)
    measured = []
    for k, out in enumerate(outs):
        info = await align(out)
        if info["score"] < OUTPAINT_MIN_SCORE or info.get("grey_left", 0.0) > INPAINT_MAX_GREY:
            retry_graph, _ = workflows.build(entry, {**p, "seed": seed + 1000 + k, "batch_size": 1})
            if lora_files:
                loras.apply(retry_graph, lora_files)
            retry = await comfy.run_workflow(retry_graph, timeout=900.0)
            if retry:
                second = await align(retry[0])
                if better(info, second):
                    retry[0].replace(out)
                    info = {**second, "retried": True}
                else:
                    retry[0].unlink(missing_ok=True)
        measured.append(info)
    return outs, {"inpaint_align": measured, "width": fill["size"][0], "height": fill["size"][1]}


def _stage_image(asset_id: str, wofuer: str) -> str:
    """Asset-Bild nach ComfyUIs input/ legen und den dortigen Dateinamen zurueckgeben.

    ComfyUIs LoadImage kennt nur diesen Ordner -- ein absoluter Pfad funktioniert
    nicht. Genutzt fuer Startbilder (img2img, Bild-zu-Video) und ControlNet-Vorlagen.
    """
    asset = db.get_asset(asset_id)
    if asset is None:
        raise RuntimeError(t(f"{wofuer} nicht gefunden: {asset_id}",
                             f"{wofuer} not found: {asset_id}"))
    if db.is_video(asset):  # LoadImage gäbe jedes Bild des Videos weiter, LTX-2.5 hielte damit den ganzen Clip für vorgegeben
        raise RuntimeError(t(f"{wofuer}: {asset.filename} ist ein Video. Bitte ein Bild wählen, etwa ein Standbild daraus.",
                             f"{wofuer}: {asset.filename} is a video. Please choose an image, for example a still from it."))
    src = config.ASSET_DIR / asset.filename
    if not src.exists():
        raise RuntimeError(t(f"Bilddatei fehlt: {src}", f"Image file missing: {src}"))
    return comfy.stage_input(src)


# Was eine Karte fuer die Upsampler-Fassung mindestens an Grafikspeicher haben sollte: Dateigroesse
# auf Hugging Face (black-forest-labs/flux-3-image-klein-comfy) plus Luft fuer ComfyUI und Windows.
UPSAMPLER_NEED_GB = {"w4a8": 6.72 + 1.2, "int8": 9.75 + 1.5, "bf16": 18.82 + 1.5}


def _upsampler_variant(f: dict[str, Any]) -> str:
    name = f.get("file", "")
    return "w4a8" if "w4a8" in name else "bf16" if "bf16" in name else "int8"


def prompt_upsampler(card: int | None = None) -> dict[str, Any] | None:
    """Die Upsampler-Datei von FLUX 3 (Qwen3.5-9B, Apache-2.0), passend zur Karte der Sprachmodelle; mit `card` (seit 1.16.0) nur eine,
    die ganz in diese Karte passt.

    Sie baut auch fuer die anderen Bildmodelle einen knappen Prompt zur vollen Bildbeschreibung aus
    ("Prompt ausbauen"). Es gibt sie als int8 (9,75 GB, Standard) und w4a8 (6,72 GB). Passt int8
    nicht in die Karte, nimmt NVAI-open w4a8, wenn sie geladen ist. Gemessen 23.10.2026 auf einer RTX 4060
    mit 8 GB: "Prompt ausbauen" mit int8 134-203 s, weil ComfyUI die Gewichte fuer jedes erzeugte Wort
    erneut ueber PCIe holen musste; mit w4a8 7,5-8,6 s (RTX 5060 Ti mit int8: 10,8-11,0 s).
    """
    found: dict[str, dict[str, Any]] = {}
    if gpu.cpu_mode():
        # Karten, die ueber Vulkan rechnen: Das Sprachmodell liefe in ComfyUI auf dem Prozessor. Nach einem Kartenwechsel
        # (Radeon gegen Arc) liegen die Dateien noch da, bis 1.9.15 stand der Knopf deshalb trotzdem bereit.
        return None
    for entry in registry.all_entries():
        for f in entry.get("files", []):
            if "upsampler" in f.get("file", "") and registry.file_there(f):
                found.setdefault(_upsampler_variant(f), f)
    if not found:
        return None
    vram = gpu.card_vram_gb(gpu.index_for("text") if card is None else card)
    for variant in ("int8", "bf16", "w4a8"):
        if variant in found and (vram is None or UPSAMPLER_NEED_GB[variant] <= vram):
            return found[variant]
    if card is not None:
        return None
    # Nichts passt ganz: die kleinste vorhandene Fassung, sie laedt am wenigsten nach.
    return found.get("w4a8") or found.get("int8") or next(iter(found.values()))


def minimax_writer() -> dict[str, Any] | None:
    """Unverändertes Qwen3.5-9B (W4A8, Apache-2.0; kommt mit MOSS-Image oder als Zusatz von MiniMax H3) für „Prompt
    ausbauen“ im MiniMax-Format. Gemessen auf einer RTX 5060 Ti: Es hält die drei Felder ein und beschreibt das
    Startbild richtig (5 bis 16 s). Der auf FLUX-Bildbeschreibungen feinjustierte Upsampler ließ die Feldnamen weg und
    hängte seine JSON-Tabelle an; er bleibt der Ersatz, minimax_fields räumt seine Antwort auf."""
    from . import minimax
    for entry in registry.all_entries():
        for f in entry.get("files", []):
            if Path(f.get("file", "")).name == minimax.WRITER_FILE and registry.file_there(f):
                return f
    return None


def small_writer() -> dict[str, Any] | None:
    """Qwen3-VL-4B (Apache-2.0), der Text-Encoder von FLUX 3 Image Klein und Krea 2, als ganzes Sprachmodell."""
    for entry in registry.all_entries():
        for f in entry.get("files", []):
            name = Path(f.get("file", "")).name
            if name.startswith("qwen3vl_4b") and name.endswith(".safetensors") and registry.file_there(f):
                return f
    return None


def text_writer(target: str, card: int | None = None) -> tuple[dict[str, Any], str] | None:
    """Welches Sprachmodell „Prompt ausbauen“ fuer dieses Ziel schreibt: (Datei, CLIPLoader-Typ), None = keins geladen. Mit `card` (seit
    1.16.0) nur eins, das ganz in diese Karte passt.

    Video-Prompts (prompt_targets.PLAIN, seit 1.9.16) schreibt ein unveraendertes Modell: Qwen3.5-9B, wenn es geladen ist
    und in die Karte passt, sonst Qwen3-VL-4B, das mit FLUX 3 und Krea 2 schon da ist. Der auf Bildbeschreibungen
    feinjustierte Upsampler hielt weder Laenge noch Reihenfolge ein (Gemessenes: notizen/video.md); er bleibt fuer
    Bilder, Ton und 3D und als Ersatz."""
    target = prompt_targets.ALIASES.get(target, target)
    if gpu.cpu_mode():
        return None
    # auch Szenen in der Sprache des Nutzers und der Begleittext für die Netzwerke (seit 1.12.1): beides keine Bildbeschreibung
    plain = target in prompt_targets.PLAIN or target in ("outline", "social", "social_translate", "changed", "posture", "seen")
    big = minimax_writer() if target == "minimax" or plain else None
    small = small_writer() if plain else None
    if card is not None:
        big, small = (f if f is not None and _whole(f, card) else None for f in (big, small))
    elif big is not None and small is not None:
        vram = gpu.card_vram_gb(gpu.index_for("text"))
        if vram is not None and vram < UPSAMPLER_NEED_GB["w4a8"]:
            big = None
    if big is not None:
        return big, "flux3"
    if small is not None:
        return small, "stable_diffusion"
    up = prompt_upsampler(card)
    return (up, "flux3") if up is not None else None


def needs_flux3(what_de: str, what_en: str) -> str:
    """Meldung, wenn fuer eine Aufgabe FLUX 3 fehlt: mit der Fassung fuer diese Karte; auf Karten, die ueber Vulkan rechnen,
    dass es hier nicht geht. Bis 1.9.15 hiess es ueberall „flux3-klein-nvfp4 (RTX 50) oder flux3-klein-int8“."""
    entry = registry.card_version("flux3")
    if entry is None:
        return t(f"{what_de} geht auf dieser Karte noch nicht: Es rechnet über ComfyUI, und das braucht CUDA oder ROCm.",
                 f"{what_en} does not work on this card yet: it computes in ComfyUI, which needs CUDA or ROCm.")
    return t(f"{what_de} braucht FLUX 3 Image Klein: bitte unter „Modelle“ laden, für diese Karte „{_name(entry)}“ "
             f"({entry['id']}).",
             f"{what_en} needs FLUX 3 Image Klein: please download it under “Models”, for this card “{_name(entry)}” "
             f"({entry['id']}).")


def upsampler_fit() -> dict[str, Any] | None:
    """Welche Upsampler-Fassung die Karte der Sprachmodelle bekommt und ob sie ganz hineinpasst
    (Hinweis unter "Grafikkarten"). None, wenn kein Upsampler geladen ist."""
    f = prompt_upsampler()
    if f is None:
        return None
    card = gpu.assignment()["text"]
    vram = gpu.card_vram_gb(card)
    need = UPSAMPLER_NEED_GB[_upsampler_variant(f)]
    return {"variant": _upsampler_variant(f), "need_gb": round(need, 1), "card": card, "card_gb": vram,
            "fits": vram is None or need <= vram}


async def _upsample(prompt: str, upsampler: dict[str, Any], ref_ids: list[str],
                    ref_images: list[str], width: int, height: int,
                    ctx: JobContext) -> str:
    """Laesst den FLUX-3-Upsampler den Prompt zur vollen Bildbeschreibung ausbauen
    (Hintergrund in flux3_prompt.py). Gleiche Anfrage -> Zwischenspeicher. Eine zweite Karte liest mit ihrer Fassung (seit 1.16.0)."""
    key, user, locked = flux3_prompt.plan(prompt, len(ref_ids), width, height)
    await _read_already(ctx.job.id)
    other = await asyncio.to_thread(_second_writer, prompt_upsampler)
    cached = [flux3_prompt.cache_key(workflows.file_name(f), key, user, ref_ids) for f in (other, upsampler) if f is not None]
    caption = next((got for got in map(flux3_prompt.cache_get, cached) if got is not None), None)
    if caption is None:
        (used, _), texts = await _ask_writer(
            ctx, t("Upsampler baut den Prompt aus", "upsampler is expanding the prompt"), (upsampler, "flux3"),
            (other, "flux3") if other is not None else None,
            lambda w: flux3_prompt.build_graph(workflows.file_name(w[0]), key, user, ref_images))
        cache_key = flux3_prompt.cache_key(workflows.file_name(used), key, user, ref_ids)
        caption = (texts[-1] if texts else "").strip()
        if not caption:
            raise RuntimeError(t(
                "Der Prompt-Upsampler von FLUX 3 lieferte keinen Text. Ohne ihn: "
                "upsample_prompt=false und eine volle Bildbeschreibung als Prompt.",
                "The FLUX 3 prompt upsampler returned no text. To work without it: "
                "upsample_prompt=false and a full image description as the prompt.",
            ))
        if locked:
            caption = flux3_prompt.reconcile(caption, locked)
        flux3_prompt.cache_put(cache_key, caption)
    return caption


async def _flux3_caption(p: dict[str, Any], entry: dict[str, Any], ref_ids: list[str],
                         ctx: JobContext) -> dict[str, Any]:
    """FLUX 3: den Prompt vom mitgelieferten Upsampler zur vollen Bildbeschreibung
    ausbauen lassen, bevor das Bild entsteht.

    Legt das Ergebnis unter p["caption"] ab und gibt die Angaben fuer die Asset-Metadaten
    zurueck. Der eingegebene Prompt bleibt in p["prompt"] -- er ist es, den man spaeter
    wiederverwenden will.
    """
    prompt = p["prompt"]
    if p.get("upsample_prompt") is False:
        return {"upsampled": False}
    # Schon eine fertige Upsampler-Antwort (Box-Tabelle voll zitiert): BFL schickt die
    # unveraendert ans Bildmodell, wir auch.
    if flux3_prompt.is_finished(prompt):
        return {"upsampled": False}

    upsampler = prompt_upsampler() or next((f for f in entry["files"] if "upsampler" in f.get("file", "")), None)
    if upsampler is None:
        return {"upsampled": False}
    caption = await _upsample(prompt, upsampler, ref_ids, p.get("reference_images") or [],
                              int(p.get("width", 1024)), int(p.get("height", 1024)), ctx)
    p["caption"] = caption
    return {"upsampled": True, "caption": caption}


async def _moss_caption(p: dict[str, Any], entry: dict[str, Any], ctx: JobContext) -> dict[str, Any]:
    """MOSS-Image: den Prompt vorher von seinem eigenen Text-Encoder (Qwen3.5-9B) zur vollen Bildbeschreibung
    ausbauen lassen, wie in ComfyUIs Vorlage (workflows.moss_caption_graph). Die Beschreibung steht danach in
    p["caption"] und im Asset. Layout-JSON (beginnt mit "{") und upsample_prompt=False gehen unveraendert ans
    Modell; laut ComfyUI-Anleitung wuerde der Ausbau die Boxen verwerfen. Gleiche Anfrage -> Zwischenspeicher."""
    prompt = (p.get("prompt") or "").strip()
    if p.get("upsample_prompt") is False or not prompt or prompt.startswith("{"):
        return {"upsampled": False}
    encoder = workflows._file_by_target(entry, "text_encoders")
    cache_key = flux3_prompt.cache_key(encoder, "moss_image", prompt, [])
    await _read_already(ctx.job.id)
    caption = flux3_prompt.cache_get(cache_key)
    if caption is None:
        # Die zweite Karte liest hier nur vorab (seit 1.16.0): Den Text-Encoder braucht das Bild auf der Hauptkarte ohnehin
        ahead = await asyncio.to_thread(_second_writer, lambda card: _moss_writer(entry, card)) if lanes.ahead.get() else None
        _, texts = await _ask_writer(ctx, t("MOSS-Image baut den Prompt aus", "MOSS-Image is expanding the prompt"), ({}, ""),
                                     (ahead, "") if ahead is not None else None, lambda w: workflows.moss_caption_graph(encoder, prompt))
        caption = (texts[-1] if texts else "").strip()
        if not caption:
            raise RuntimeError(t(
                "Der Prompt-Ausbau von MOSS-Image lieferte keinen Text. Ohne ihn: upsample_prompt=false und "
                "eine volle Bildbeschreibung als Prompt.",
                "MOSS-Image's prompt expansion returned no text. To work without it: upsample_prompt=false and "
                "a full image description as the prompt."))
        flux3_prompt.cache_put(cache_key, caption)
    p["caption"] = caption
    return {"upsampled": True, "caption": caption}


async def _expand_other(p: dict[str, Any], upsampler: dict[str, Any], ref_images: list[str],
                        ctx: JobContext, clip_type: str = "flux3") -> str:
    """Prompt ausbauen fuer Video, Ton und 3D mit NVAI-opens eigenen Systemprompts (prompt_targets.py); welches
    Sprachmodell schreibt, sagt text_writer."""
    target = prompt_targets.variant(prompt_targets.ALIASES.get(p["target"], p["target"]), len(ref_images))
    system = prompt_targets.SYSTEM[target]
    images = ref_images[:prompt_targets.IMAGES.get(target, 0)]

    def request(writer: Writer) -> tuple[bool, str, str]:  # Klartext-Modell?, Auftrag, Schlüssel im Zwischenspeicher
        name = workflows.file_name(writer[0])
        plain = "upsampler" not in name and target in prompt_targets.PLAIN
        user = prompt_targets.user_text(target, p["prompt"], p.get("style") or "", p.get("people") or "", plain)
        return plain, user, flux3_prompt.cache_key(name, target, user, p.get("reference_asset_ids") or [])

    def graph(writer: Writer) -> dict[str, Any]:
        plain, user, _ = request(writer)
        return flux3_prompt.build_graph(workflows.file_name(writer[0]), "i2i" if images else "t2i", user, images, system_text=system,
                                        presence_penalty=0.0 if plain else prompt_targets.PRESENCE.get(target), clip_type=writer[1])

    here: Writer = (upsampler, clip_type)
    there = await asyncio.to_thread(_second_writer, lambda card: text_writer(p["target"], card))
    text = next((got for got in (flux3_prompt.cache_get(request(w)[2]) for w in (there, here) if w is not None) if got is not None), None)
    if text is not None and (target.startswith("minimax") or target in ("describe", "style")):
        text = prompt_targets.clean(target, text)  # Nachbearbeitung kann neuer sein als der Zwischenspeicher
    if text is None:
        used, texts = await _ask_writer(ctx, t("Upsampler baut den Prompt aus", "upsampler is expanding the prompt"), here, there, graph)
        plain, _, cache_key = request(used)
        text = prompt_targets.clean(target, texts[-1], p["prompt"], plain, p.get("people") or "") if texts and texts[-1].strip() else ""
        if not text:
            raise RuntimeError(t("Der Upsampler lieferte keinen Text.", "The upsampler returned no text."))
        flux3_prompt.cache_put(cache_key, text)
    if target.startswith("minimax"):
        from . import minimax_prompt
        text = minimax_prompt.bind_idea(p["prompt"], text)
    return text


@register("expand_prompt")
async def _expand_prompt(job: Job, ctx: JobContext) -> list[str]:
    """"Prompt ausbauen" fuer jedes Modell: nur Text, kein Bild. Das Ergebnis steht
    danach in job.params["expanded"]. target waehlt Bild, Video, Ton oder 3D."""
    p = job.params
    writer = text_writer(p.get("target") or "image")
    if writer is None:
        raise RuntimeError(needs_flux3("„Prompt ausbauen“", "“Expand prompt”"))
    upsampler, clip_type = writer
    # Mehr liest der Upsampler nicht mit; MiniMax-H3-Image nimmt bis 16 Referenzen (seit 1.9.16 hier kein Fehler mehr)
    ref_ids = [a for a in (p.get("reference_asset_ids") or []) if a][:flux3_prompt.MAX_REFERENCES]
    ref_images = [_stage_image(a, t(f"Referenzbild {i + 1}", f"Reference image {i + 1}"))
                  for i, a in enumerate(ref_ids)]
    target = p.get("target", "image")
    # Bilder mit Referenzen oder Box-Tabelle brauchen BFLs Systemprompts (Bearbeiten,
    # Platzierung); ein schlichter Bildprompt nimmt NVAI-opens kurzen.
    if target == "image" and not ref_ids and flux3_prompt.detect(p["prompt"]) is None:
        p["target"] = target
        p["expanded"] = await _expand_other(p, upsampler, [], ctx)
    elif target != "image":
        p["expanded"] = await _expand_other(p, upsampler, ref_images, ctx, clip_type)
    else:
        # mit Stil der Szene davor (seit 1.9.16, Studio): sonst wird aus dem Trickfilm ein Foto
        p["expanded"] = await _upsample(f"{p.get('style') or ''} {p['prompt']}".strip(), upsampler, ref_ids, ref_images,
                                        int(p.get("width", 1024)), int(p.get("height", 1024)), ctx)
        # Der Upsampler sagt „the first image“; wer <Picture 1> oder <image1> schrieb, bekommt seine Schreibweise zurück
        own = prompt_targets.refs(p["prompt"])
        if own:
            p["expanded"] = prompt_targets.keep_refs(prompt_targets.name_refs(
                p["expanded"], "picture" if own[0].lower().startswith("<picture") else "image", len(ref_ids)), p["prompt"])
    db.update_job(job.id, params=p)
    return []


# Bearbeitungsmodelle bekommen das Bild mit grauem Rand und diese Anweisung vor dem Prompt. Der zweite Satz seit 1.9.5:
# Ohne ihn ließ FLUX 3 den grauen Rand stehen (Haken-Ausschnitt 896 × 928, Rand oben/unten je 256, Seed 7, 12.12.2026:
# ohne Prompt-Ausbau 100 % Grau oben und unten, mit Ausbau oben 84 %; mit dem Satz ohne Ausbau 0,4 % und 0 %). „Keep the
# existing picture unchanged“ allein las das Modell offenbar so, dass das Grau zum Bild gehört.
OUTPAINT_INSTRUCTION = ("Extend the picture into the flat grey border: continue the scene seamlessly "
                        "with the same light, perspective and style, and keep the existing picture "
                        "unchanged. The flat grey border is not part of the picture: paint the scene over all of "
                        "it, so the finished picture shows only the scene.")


OUTPAINT_MAX_SIDE = 2560


def _fitted(asset: Any, dims: tuple[int, int]) -> str:
    """Das Bild in dieser Größe in ComfyUIs input/ (Dateiname dort), im Python mit OpenCV gerechnet."""
    from .face_fix import _opencv_python  # erst hier: face_fix zieht jobs nach
    out = config.COMFY_ROOT / "input" / f"nvai_fit_{asset.id}_{dims[0]}x{dims[1]}.png"
    done = subprocess.run([str(_opencv_python()), "-I", str(Path(__file__).with_name("reframe_tools.py")), "fit",
                           str(config.ASSET_DIR / asset.filename), str(out), str(dims[0]), str(dims[1])],
                          capture_output=True, text=True, errors="replace", timeout=300,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if done.returncode != 0:
        raise RuntimeError(t(f"Bild ließ sich nicht anpassen: {done.stderr[-300:]}",
                             f"The image could not be resized: {done.stderr[-300:]}"))
    try:
        return comfy.stage_input(out)
    finally:
        out.unlink(missing_ok=True)


async def _prepare_outpaint(p: dict[str, Any], entry: dict[str, Any], ref_ids: list[str],
                            ctx: JobContext) -> None:
    """Outpainting vorbereiten: Zielformat aus Bild plus Rand, je nach Modell auf zwei Wegen.

    Maskenmodelle (Qwen-Image-2512 u. a.): Rand und weiche Maske legt ImagePadForOutpaint im
    Graphen an. Das Modell malt den Rand aber oft als eigene Szene an -- gemessen eine harte
    Kante, auch mit 128 und 256 px Uebergang.
    Bearbeitungsmodelle (FLUX 3, Qwen-Image 2.1, Boogu Edit, HiDream-O1): bekommen das Bild mit
    grauem Rand als Referenz und fuehren die Szene weiter (_outpaint_passes). Rand auf beiden
    Achsen geht in zwei Durchgaengen: Rundum zoomte FLUX 3 um 25-42 % ins Bild, statt den Rahmen zu
    fuellen (der Upsampler beschreibt dann nur das innere Bild); je Achse blieb es bei Faktor
    0,98-1,015. Nach jedem Durchgang misst outpaint_align.py den Versatz und legt das Original
    deckungsgleich zurueck.
    """
    feats = registry.features_for(entry)
    # Stilvorlagen (Krea 2) bearbeiten nichts: Erweitern per Referenz gaebe dort ein fremdes Bild
    by_reference = feats.get("references", 0) > 0 and feats.get("reference_kind") != "style"
    if not by_reference and not feats.get("mask"):
        raise RuntimeError(t(
            f"'{_name(entry)}' kann nicht erweitern. FLUX 3 liefert dafür die nahtlosesten "
            "Übergänge, Qwen-Image-2512 voll geht auch.",
            f"'{_name(entry)}' cannot extend images. FLUX 3 gives the most seamless transitions; "
            "the full Qwen-Image-2512 works too.",
        ))
    source_id = ref_ids[0] if by_reference and ref_ids else p.get("image_asset_id")
    if not source_id:
        raise RuntimeError(t("Outpainting braucht ein Ausgangsbild (image_asset_id).",
                             "Outpainting needs a source image (image_asset_id)."))
    if p.get("mask_asset_id"):
        raise RuntimeError(t("Outpainting und eigene Maske gehen nicht zusammen.",
                             "Outpainting and a custom mask cannot be combined."))
    if len(ref_ids) > 1:
        raise RuntimeError(t("Outpainting nimmt genau ein Bild, keine weiteren Referenzen.",
                             "Outpainting takes exactly one image, no further references."))
    asset = db.get_asset(source_id)
    dims = imagesize.size(config.ASSET_DIR / asset.filename) if asset else None
    if dims is None:
        raise RuntimeError(t("Größe des Ausgangsbildes nicht lesbar (PNG, JPEG oder WebP).",
                             "Cannot read the source image size (PNG, JPEG or WebP)."))
    left, top, right, bottom = (int(v) for v in p["outpaint"])
    # Das Bild vorher auf eine andere Größe bringen (seit 1.11.0): im Studio passt es so in den Rahmen des Projekts, und ein
    # großes Handyfoto wird samt Rand verkleinert, statt an der Grenze zu scheitern
    fit = p.get("outpaint_fit")
    longest = max(dims[0] + left + right, dims[1] + top + bottom)
    if not fit and longest > OUTPAINT_MAX_SIDE:
        k = OUTPAINT_MAX_SIDE / longest
        left, top, right, bottom = (int(v * k) for v in (left, top, right, bottom))
        fit = [int(dims[0] * k), int(dims[1] * k)]
    if fit and (int(fit[0]), int(fit[1])) != dims:
        dims = (int(fit[0]), int(fit[1]))
        staged = await asyncio.to_thread(_fitted, asset, dims)
        if p.get("reference_images"):
            p["reference_images"] = [staged, *p["reference_images"][1:]]
        if p.get("start_image"):
            p["start_image"] = staged
    # Auf Vielfache von 16 runden: das verlangen FLUX-artige Latents, und die paar
    # Pixel Abweichung gleicht das ImageScale nach dem Rand aus.
    width = max(256, round((dims[0] + left + right) / 16) * 16)
    height = max(256, round((dims[1] + top + bottom) / 16) * 16)
    if width > OUTPAINT_MAX_SIDE or height > OUTPAINT_MAX_SIDE:
        raise RuntimeError(t(
            f"Erweitert wäre das Bild {width} x {height} px, erlaubt sind höchstens {OUTPAINT_MAX_SIDE}. "
            "Weniger Rand wählen oder das Bild vorher verkleinern.",
            f"Extended, the image would be {width} x {height} px; at most {OUTPAINT_MAX_SIDE} is allowed. "
            "Choose a smaller border or scale the image down first.",
        ))
    p["outpaint"] = [left, top, right, bottom]
    p["width"], p["height"] = width, height
    p["denoise"] = 1.0
    if not by_reference:
        return

    p["outpaint_original"] = p["reference_images"][0]
    both_axes = (left or right) and (top or bottom)
    p["outpaint_passes"] = ([[left, 0, right, 0], [0, top, 0, bottom]] if both_axes
                            else [[left, top, right, bottom]])
    if not p["prompt"].startswith(OUTPAINT_INSTRUCTION):
        p["prompt"] = f"{OUTPAINT_INSTRUCTION} {p['prompt']}".strip()


# Fuellen mit Bearbeitungsmodellen: der Maskenbereich ist grau, diese Anweisung steht vor dem Prompt.
INPAINT_INSTRUCTION = ("Fill the flat grey area with new content that blends seamlessly into the picture, "
                       "with the same light, perspective and style, and keep everything outside the grey "
                       "area unchanged.")
# Mit weiteren Referenzen (seit 1.9.2): das graue Bild ist das erste, die anderen zeigen, was hineingehört
INPAINT_INSTRUCTION_REFS = ("Fill the flat grey area in the first image with new content that blends seamlessly into "
                            "it, with the same light, perspective and style, and keep everything outside the grey area "
                            "unchanged. The other images show what belongs in it.")
# So viele Pixel bekommt der Ausschnitt um die Maske beim Fuellen (FLUX 3 rechnet nativ bei 1 MP);
# kleine Masken werden dafuer vergroessert, grosse verkleinert, eingesetzt wird in Originalgroesse.
INPAINT_PIXELS = 1_000_000


async def _prepare_inpaint_reference(p: dict[str, Any], ref_ids: list[str]) -> None:
    """Fuellen (Maske) mit einem Bearbeitungsmodell wie FLUX 3, das selbst keine Maske nimmt.

    Wie beim Erweitern: Ein Ausschnitt um die Maske (35 % Umgebung) kommt mit grau gefaerbtem
    Maskenbereich als Referenz, davor INPAINT_INSTRUCTION. Danach misst outpaint_align.py den Versatz
    ausserhalb des Graus (FLUX gibt das Bild nie pixelgenau wieder), rueckt das Ergebnis zurueck und
    setzt nur den Maskenbereich mit weichem Rand ein; ausserhalb bleibt das Bild pixelgleich
    (_inpaint_by_reference). Gemessen am Fischmarkt: Kisten entfernt mit durchlaufendem Pflaster,
    Moewe aufs Wasser gesetzt. Vorhandenes umschreiben (Schild) gelingt besser ohne Grau, als
    Bearbeitung mit Referenzbild ("Ueberarbeiten" im Add-on); grau malte FLUX ein neues Schild.
    """
    if not ref_ids or p.get("image_asset_id"):
        raise RuntimeError(t("Fuellen mit einer Maske braucht das Ausgangsbild (image_asset_id).",
                             "Filling with a mask needs the source image (image_asset_id)."))
    asset = db.get_asset(ref_ids[0])
    dims = imagesize.size(config.ASSET_DIR / asset.filename) if asset else None
    if dims is None:
        raise RuntimeError(t("Größe des Ausgangsbildes nicht lesbar (PNG, JPEG oder WebP).",
                             "Cannot read the source image size (PNG, JPEG or WebP)."))
    mask = _stage_image(p["mask_asset_id"], t("Maske", "Mask"))
    original = p["reference_images"][0]
    extras = p["reference_images"][1:]  # weitere Referenzen, z. B. das Porträt einer Figur, die hinein soll
    input_dir = config.COMFY_ROOT / "input"
    grey = input_dir / f"nvai_fill_{uuid.uuid4().hex[:8]}.png"
    try:
        prep = await _align_script(grey, "--inpaint-prepare", input_dir / original, input_dir / mask, grey)
    except RuntimeError as exc:
        if "Maske ist leer" in str(exc):
            raise RuntimeError(t("Die Maske ist leer: weiß markiert, was neu entstehen soll.",
                                 "The mask is empty: white marks what should be created anew.")) from exc
        raise
    cw, ch = prep["size"]
    scale = (INPAINT_PIXELS / (cw * ch)) ** 0.5
    p["width"] = min(2048, max(256, round(cw * scale / 16) * 16))
    p["height"] = min(2048, max(256, round(ch * scale / 16) * 16))
    p["reference_images"] = [grey.name, *extras]
    p["inpaint_reference"] = {"original": original, "mask": mask, "size": list(dims)}
    prompt = p.get("prompt", "").strip()
    instruction = INPAINT_INSTRUCTION_REFS if extras else INPAINT_INSTRUCTION
    if not prompt.startswith((INPAINT_INSTRUCTION, INPAINT_INSTRUCTION_REFS)):
        p["prompt"] = (f"{instruction} Fill it with: {prompt}" if prompt else
                       f"{instruction} Continue the surrounding scene so that the area fits in naturally.")


@register("txt2img")
async def _txt2img(job: Job, ctx: JobContext) -> list[str]:
    """Bilder. MOSS-Image rechnet auf beiden Karten zugleich, wenn die zweite gerade nichts anderes zu tun hat (seit 1.17.0)."""
    global _second_pair, _pair_failed
    if await _claim_pair(job):
        given = copy.deepcopy(job.params)
        try:
            with lanes.on_pair():
                if await _clear_for_pair(ctx):
                    _mark_split(job, True)
                    return await _image(job, ctx)
        except (asyncio.CancelledError, lanes.OnlyText):
            raise
        except Exception:  # noqa: BLE001 - zu wenig Speicher, Programm beendet: wie ohne zweite Karte
            traceback.print_exc()
            _pair_failed += 1
            await asyncio.to_thread(cleanup.settle)
        finally:
            _second_pair = None
            if _gpu_queue is not None:
                _gpu_queue.nudge()
        job.params.clear()
        job.params.update(given)
        _mark_split(job, False)
    if not lanes.second.get() and not lanes.ahead.get() and comfy.PAIR.process_alive():
        await comfy.PAIR.shutdown()
    return await _image(job, ctx)


async def _image(job: Job, ctx: JobContext) -> list[str]:
    p = job.params
    entry = _resolve_model(p, "image")
    preselect.fill("txt2img", p, entry)
    wf = entry["workflow"]
    if wf == "jeveration":
        return await _jeveration(job, ctx, entry)
    is_flux3 = wf in workflows.FLUX3_WORKFLOWS

    # FLUX 3 und Qwen-Image 2.1 bearbeiten ueber Referenzbilder, nicht ueber ein
    # angerauschtes Startbild -- dafuer sind sie trainiert. Ein Startbild wird dort
    # deshalb zur ersten Referenz.
    feats = registry.features_for(entry)
    if p.get("controlnet_image_asset_id") and not p.get("controlnet_model_id") and registry.controlnet_for(entry) is None:
        raise RuntimeError(t(f"'{_name(entry)}' nimmt keine Vorlage für den Aufbau. Das kann Qwen-Image-2512.",
                             f"'{_name(entry)}' takes no template for the structure. Qwen-Image-2512 does."))
    # Größe je Modell (seit 1.9.2): Die Anfrage nimmt bis 6272 je Seite für MiniMax-H3-Image (features.max_side),
    # alle anderen Modelle bleiben bei 2560 wie bisher
    max_side = int(feats.get("max_side") or IMAGE_MAX_SIDE)
    if max(int(p.get("width") or 0), int(p.get("height") or 0)) > max_side:
        raise RuntimeError(t(
            f"'{_name(entry)}' rechnet höchstens {max_side} Pixel je Seite. Bitte ein kleineres Format wählen.",
            f"'{_name(entry)}' renders at most {max_side} pixels per side. Please choose a smaller size."))
    by_reference = feats.get("references", 0) > 0
    style_refs = feats.get("reference_kind") == "style"
    if p.get("hires") and (not feats.get("hires") or (style_refs and p.get("reference_asset_ids"))):
        p["hires"] = False  # kennt das Modell nicht (features.hires): sonst stand „hires“ am Ergebnis, ohne gelaufen zu sein
    ref_ids = [a for a in (p.get("reference_asset_ids") or []) if a]
    # Startbilder aus Referenzen (seit 1.9.2): Referenzen mit der Vorwahl des Modells (features.recommended, FLUX 3:
    # 0,5 statt 1 MP); gemessen 1920 × 1088 mit drei Referenzen 49 statt 86 s bei praktisch gleichem Bild. Nicht beim
    # Bearbeiten, Füllen und Erweitern: Dort ist das Ausgangsbild die erste Referenz, kleiner kostete es Detail.
    rec_mp = (feats.get("recommended") or {}).get("reference_megapixels")
    if rec_mp and p.get("reference_megapixels") is None and (ref_ids or p.get("image_asset_id")):
        # Beim Bearbeiten steht 1 MP ausdrücklich im Auftrag (seit 1.9.16): Das Ausgangsbild wird gleich zur ersten Referenz,
        # und „4 Varianten“ davon rechneten sonst mit 0,5 MP
        editing = p.get("image_asset_id") or p.get("mask_asset_id") or any(p.get("outpaint") or [])
        p["reference_megapixels"] = 1.0 if editing else rec_mp
    # Füllen mit Maske und Figur (seit 1.9.2; Music Clip 10.12.2026: eine Person, nur in Worten in eine Maske
    # beschrieben, bekam 2 von 2 ein fremdes Gesicht): Ausgangsbild + Maske + weitere Referenzen (das Porträt der
    # Figur). Das Ausgangsbild wird zur ersten Referenz, außerhalb der Maske bleibt es pixelgleich.
    if (by_reference and not style_refs and p.get("image_asset_id") and ref_ids and p.get("mask_asset_id")
            and feats.get("mask") == "reference"):
        ref_ids = [p.pop("image_asset_id"), *ref_ids]
        p["reference_asset_ids"] = ref_ids
    elif (by_reference and not style_refs and p.get("image_asset_id") and ref_ids and not p.get("mask_asset_id")
          and not any(p.get("outpaint") or [])):
        # Ausgangsbild und weitere Referenzen ohne Maske (seit 1.9.16): Diese Modelle kennen kein angerauschtes Startbild,
        # bis 1.9.15 fiel es ohne Hinweis weg. Es ist jetzt das erste Bild („the first image“).
        first = p.pop("image_asset_id")
        ref_ids = [first, *(r for r in ref_ids if r != first)]
        p["reference_asset_ids"] = ref_ids
    # Stil-Referenzen (Krea 2) bearbeiten nichts: Ein Startbild bleibt dort Bild-zu-Bild.
    if by_reference and not style_refs and p.get("image_asset_id") and not ref_ids:
        ref_ids = [p.pop("image_asset_id")]
        # Als Referenz weiterführen (seit 1.8.1): _badge_meta liest die Eingänge aus den Parametern; ohne das verlor eine
        # Bearbeitung mit FLUX 3 die Veröffentlichungs-Marke ihres Ausgangsbilds (MiniMax H3)
        p["reference_asset_ids"] = ref_ids
    if ref_ids and not by_reference and "style_reference" in (feats.get("missing") or {}):
        raise RuntimeError(t(
            f"'{_name(entry)}' nimmt Referenzbilder als Stilvorlage erst mit der Stil-LoRA von ostris "
            "(0,46 GB): unter „Modelle“ beim Modell „Zusätze laden“.",
            f"'{_name(entry)}' takes reference images as a style template only with ostris' style LoRA "
            "(0.46 GB): “Download extras” for the model under “Models”.",
        ))
    if ref_ids and not by_reference:
        raise RuntimeError(t(
            f"Referenzbilder verarbeiten nur Modelle mit Referenzbild-Unterstützung (FLUX 3, "
            f"Qwen-Image 2.1, Boogu-Image Edit, HiDream-O1; Krea 2 als Stilvorlage), nicht '{_name(entry)}'. "
            "Für ein vorhandenes Bild als Ausgangspunkt: image_asset_id mit denoise.",
            f"Only models with reference support (FLUX 3, Qwen-Image 2.1, Boogu-Image Edit, "
            f"HiDream-O1; Krea 2 as a style template) process reference images, not '{_name(entry)}'. "
            "To start from an existing image: image_asset_id with denoise.",
        ))
    # so viele, wie das Modell nimmt (MiniMax-H3-Image 16; bis 1.9.15 war bei allen nach 10 Schluss)
    max_refs = int(feats.get("references") or flux3_prompt.MAX_REFERENCES)
    if len(ref_ids) > max_refs:
        raise RuntimeError(t(f"Höchstens {max_refs} Referenzbilder.",
                             f"At most {max_refs} reference images."))
    if style_refs and ref_ids and (p.get("image_asset_id") or p.get("outpaint")):
        # Der Graph mit Stilvorlage rechnet aus einem leeren Bild: ein Startbild oder Erweitern wuerde still ignoriert
        raise RuntimeError(t(
            f"'{_name(entry)}' nimmt eine Stilvorlage nur ohne Startbild und ohne Erweitern. Für ein vorhandenes Bild "
            "die Stilvorlage weglassen, zum Bearbeiten FLUX 3 nehmen.",
            f"'{_name(entry)}' takes a style template only without a start image and without extending. For an "
            "existing image leave the style template out; to edit, use FLUX 3."))
    if ref_ids:
        p["reference_images"] = [
            _stage_image(a, t(f"Referenzbild {i + 1}", f"Reference image {i + 1}"))
            for i, a in enumerate(ref_ids)
        ]
        if not style_refs:  # Referenzen heißen im Prompt so, wie dieses Modell sie kennt (seit 1.9.16)
            p["prompt"] = prompt_targets.name_refs(p["prompt"], feats.get("reference_label"), len(ref_ids))

    if (p.get("image_asset_id") and not by_reference and feats.get("img2img") is False and not p.get("mask_asset_id")
            and not any(p.get("outpaint") or [])):
        raise RuntimeError(t(
            f"'{_name(entry)}' rechnet nur aus Text und nimmt kein Ausgangsbild. Zum Bearbeiten FLUX 3 nehmen, zum "
            "Überarbeiten etwa Qwen-Image-2512.",
            f"'{_name(entry)}' works from text only and takes no source image. Use FLUX 3 to edit, or Qwen-Image-2512 to "
            "rework an image."))
    if p.get("image_asset_id"):
        p["start_image"] = _stage_image(p["image_asset_id"], t("Startbild", "Start image"))

    # Inpainting: Die Maske legt fest, wo neu gerechnet wird (weiss) und wo das Startbild
    # bleibt (schwarz). Maskenmodelle haengen sie am Startbild-Pfad an; Bearbeitungsmodelle
    # (features.mask == "reference", FLUX 3) fuellen ueber ein grau markiertes Referenzbild.
    mask_mode = registry.features_for(entry).get("mask") if p.get("mask_asset_id") else None
    if p.get("mask_asset_id") and not mask_mode:
        raise RuntimeError(t(f"'{_name(entry)}' kann keine Masken (Inpainting).",
                             f"'{_name(entry)}' cannot use masks (inpainting)."))
    if mask_mode == "reference":
        if any(p.get("outpaint") or []):
            raise RuntimeError(t("Outpainting und eigene Maske gehen nicht zusammen.",
                                 "Outpainting and a custom mask cannot be combined."))
        await _prepare_inpaint_reference(p, ref_ids)
    elif mask_mode:
        if not p.get("start_image"):
            raise RuntimeError(t(
                "Eine Maske (mask_asset_id) braucht ein Ausgangsbild (image_asset_id).",
                "A mask (mask_asset_id) needs a source image (image_asset_id).",
            ))
        p["mask_image"] = _stage_image(p["mask_asset_id"], t("Maske", "Mask"))

    if any(p.get("outpaint") or []):
        await _prepare_outpaint(p, entry, ref_ids, ctx)
    else:
        p["outpaint"] = None

    # Qwens Modellkarte rechnet mit ihrem Negativprompt. Hier eingesetzt statt erst im
    # Builder, damit er in den Asset-Metadaten steht.
    if wf == "qwen_image" and not p.get("negative_prompt"):
        p["negative_prompt"] = workflows.QWEN_IMAGE_NEGATIVE

    # Beim Outpainting per Referenz baut jeder Durchgang seinen Prompt selbst aus (_outpaint_passes).
    # Beim Fuellen beschreibt der Upsampler das grau markierte Bild: eigener Cache-Schluessel.
    caption_ids = [f"fill:{p['reference_images'][0]}"] if p.get("inpaint_reference") else ref_ids
    caption_meta = (await _flux3_caption(p, entry, caption_ids, ctx)
                    if is_flux3 and not p.get("outpaint_passes") else {})
    if wf == "moss_image":
        # Wie bei Qwen: der empfohlene Negativprompt soll in den Asset-Metadaten stehen.
        if not p.get("negative_prompt"):
            p["negative_prompt"] = workflows.MOSS_IMAGE_NEGATIVE
        caption_meta = await _moss_caption(p, entry, ctx)
    if lanes.ahead.get():  # Nur der Prompt war gefragt (_read_ahead): Er liegt jetzt im Zwischenspeicher
        raise lanes.OnlyText("read")

    # Aufbau nach Vorlage (ControlNet): Modelldatei aufloesen und Vorlage bereitstellen. Beides muss
    # da sein -- sonst laesst der Builder das ControlNet stillschweigend weg. Eine Vorlage ohne Modell nimmt das
    # ControlNet, das zum Bildmodell gehoert (seit 1.11.0).
    cn_id = p.get("controlnet_model_id")
    if p.get("controlnet_image_asset_id") and not cn_id:
        cn_id = registry.controlnet_for(entry)["id"]  # dass es eins gibt, ist oben schon geprüft
    if cn_id:
        cn_entry = registry.get_entry(cn_id)
        if cn_entry is None:
            raise RuntimeError(t(f"Unbekanntes ControlNet: {cn_id}",
                                 f"Unknown ControlNet: {cn_id}"))
        if not registry.is_installed(cn_entry):
            raise RuntimeError(t(
                f"ControlNet '{_name(cn_entry)}' ist nicht heruntergeladen.",
                f"ControlNet '{_name(cn_entry)}' is not downloaded.",
            ))
        # ControlNets sind an die Architektur gebunden. Ein SD3-Netz an einem
        # Chroma- oder FLUX-Modell laedt entweder gar nicht oder liefert Matsch --
        # lieber hier klar abbrechen.
        img_entry = _resolve_model(p, "image")
        if cn_entry.get("family") != img_entry.get("family"):
            raise RuntimeError(t(
                f"'{_name(cn_entry)}' passt nicht zu '{_name(img_entry)}': "
                f"ControlNets funktionieren nur mit der Modellfamilie, für die sie "
                f"trainiert wurden ({cn_entry.get('family')} statt "
                f"{img_entry.get('family')}).",
                f"'{_name(cn_entry)}' does not match '{_name(img_entry)}': "
                f"ControlNets only work with the model family they were trained for "
                f"({cn_entry.get('family')} instead of {img_entry.get('family')}).",
            ))
        if not p.get("controlnet_image_asset_id"):
            raise RuntimeError(t(
                "Für ein ControlNet wird ein Referenzbild gebraucht "
                "(controlnet_image_asset_id).",
                "A ControlNet needs a reference image (controlnet_image_asset_id).",
            ))
        if p.get("controlnet_preprocess") == "pose" and not registry.optional_status(cn_entry).get("pose", True):
            raise RuntimeError(t(
                f"Für „Haltung“ fehlt SDPose: '{_name(cn_entry)}' unter „Modelle“ noch einmal laden (rund 2 GB).",
                f"\"Pose\" needs SDPose: download '{_name(cn_entry)}' again under \"Models\" (about 2 GB)."))
        p["controlnet_file"] = workflows.file_name(cn_entry["files"][0])
        p["controlnet_image"] = _stage_image(
            p["controlnet_image_asset_id"],
            t("Vorlage für den Aufbau", "Template for the structure"),
        )
        # Die ganze Vorlage ins Zielformat, ohne etwas abzuschneiden (workflows._apply_controlnet)
        shape = db.get_asset(p["controlnet_image_asset_id"])
        dims = imagesize.size(config.ASSET_DIR / shape.filename) if shape else None
        if dims:
            k = min(int(p.get("width") or 1024) / dims[0], int(p.get("height") or 1024) / dims[1])
            p["controlnet_fit"] = [max(16, round(dims[0] * k)), max(16, round(dims[1] * k))]

    from . import estimate
    if not remote.active() and (way := estimate.comfy_way(entry, p)) != "comfyui":
        _note_engine(job, way)  # eigene Blöcke: Läufe von vorher zählen für die Schätzung umgerechnet (estimate._alike)
    return await _run_generation(job, ctx, "image", {
        "width": p.get("width"), "height": p.get("height"),
        "sampler": p.get("sampler"), "scheduler": p.get("scheduler"),
        "hires": bool(p.get("hires")), **({"both_cards": True} if lanes.pair.get() else {}),
        "hires_scale": p.get("hires_scale") if p.get("hires") else None,
        "hires_denoise": p.get("hires_denoise") if p.get("hires") else None,
        "image_asset_id": p.get("image_asset_id"),
        "denoise": p.get("denoise") if p.get("image_asset_id") else None,
        "mask_asset_id": p.get("mask_asset_id"),
        "outpaint": p.get("outpaint"),
        "controlnet_model_id": cn_id,
        "controlnet_strength": workflows.structure_strength(p) if cn_id else None,
        "controlnet_image_asset_id": p.get("controlnet_image_asset_id") if cn_id else None,
        "controlnet_preprocess": p.get("controlnet_preprocess") if cn_id else None,
        "controlnet_end": p.get("controlnet_end") if cn_id else None,
        "reference_asset_ids": ref_ids or None,
        **caption_meta,
    })


# ------------------------------------------------------- Foto restaurieren

# Anweisungen an das Bearbeitungsmodell; die Hinweise des Nutzers (notes) haengen hinten an.
RESTORE_REPAIR = (
    "Restore this old damaged photograph: remove all scratches, dust spots, cracks, stains, creases, tears "
    "and emulsion damage, and fill damaged areas so they blend in seamlessly. Keep the composition, every "
    "person, their faces, expressions, poses and clothing, and the original tones of the photograph exactly "
    "the same.")
RESTORE_COLORIZE = (
    "Colorize this black-and-white photograph with natural, realistic colors. Keep the composition, every "
    "person, their faces, expressions and poses and every detail exactly the same.")
# Arbeitsgroesse des Bearbeitungsmodells (Referenzbild und Ausgabe gleich gross): so gross wie das Foto,
# mindestens 1 MP (darauf ist FLUX 3 trainiert), hoechstens dieser Wert. Einfaerben braucht weniger: Von dort
# kommt nur die Farbe, die Helligkeit behaelt die volle Aufloesung.
RESTORE_MEGAPIXELS = 2.0
COLORIZE_MEGAPIXELS = 1.0
# Darunter hat das Modell das Bild umgebaut statt nur bereinigt: nicht verschieben, nur skalieren.
RESTORE_MIN_SCORE = 0.5
# Automatisch (Vorgabe): Der Upsampler von FLUX 3 (Qwen3.5-9B, sieht das Foto) beantwortet vor dem Lauf diese
# Frage. Ja -> gruendlich, nein -> schonend. Sie fragt genau nach dem, was schonend nicht erkennt. Gemessen an
# 21 Testfotos (25.10.2026): 20 wie erwartet (alle 8 stark gealterten ja, alle 8 leicht gealterten nein,
# Ferrotypie ja, Baseballspieler, Iwo Jima und Flugzeugwrack nein; nur die Tauben in Paris ja, dort waere
# schonend schaerfer gewesen). Der Wortlaut zaehlt: "Does this photograph show ...?" traf 18, "Is this photograph
# damaged by ...?" nur 14 von 21; "OVERALL oder SEPARATE" bekam 16-mal OVERALL. Rund 2,5 s.
RESTORE_KIND_SYSTEM = "You are an expert in restoring old photographs. Answer with one word: yes or no."
RESTORE_KIND_QUESTION = ("Are there water stains, rings left by water, or crack networks (craquelure) in this "
                         "photograph? Answer yes or no.")


def _restore_model(p: dict[str, Any], what: tuple[str, str] | None = None) -> dict[str, Any]:
    """Bearbeitungsmodell fuer Schaeden und Farbe: das gewaehlte, sonst FLUX 3 (destilliert) vor den
    anderen Modellen mit Referenzbildern; Stilvorlagen (Krea 2) bearbeiten nichts."""
    def edits(e: dict[str, Any]) -> bool:
        # "restore": False haben die GGUF-Modelle fuer stable-diffusion.cpp: Restaurieren laeuft nur ueber ComfyUI
        f = registry.features_for(e)
        return (f.get("references") or 0) > 0 and f.get("reference_kind") != "style" and f.get("restore") is not False

    if p.get("model_id"):
        entry = _resolve_model({"model_id": p["model_id"]}, "image")
        if entry.get("engine") == "sdcpp":
            raise RuntimeError(t(
                f"„{_name(entry)}“ rechnet über stable-diffusion.cpp; Restaurieren, Einfärben und Gesicht nachrechnen "
                "gehen damit noch nicht.",
                f"“{_name(entry)}” computes through stable-diffusion.cpp; restoring, colorizing and recomputing faces "
                "do not work with it yet."))
        if not edits(entry):
            raise RuntimeError(t(
                f"'{_name(entry)}' bearbeitet keine Bilder. Restaurieren und Einfärben brauchen ein Modell mit "
                "Referenzbildern, am besten FLUX 3.",
                f"'{_name(entry)}' does not edit images. Restoring and colorizing need a model with reference "
                "images, ideally FLUX 3."))
        return entry
    candidates = [e for e in registry.all_entries()
                  if e.get("kind") == "image" and e.get("workflow") and registry.is_installed(e) and edits(e)
                  and registry.usable_here(e)]
    if not candidates:
        raise RuntimeError(needs_flux3(*(what or ("Restaurieren und Einfärben", "Restoring and colorizing"))))
    active = registry.get_active_model("image")
    candidates.sort(key=lambda e: (e["workflow"] != "flux3_klein", e["workflow"] not in workflows.FLUX3_WORKFLOWS,
                                   e["id"] != active, not registry.gpu_advice(e).get("recommended")))
    return candidates[0]


def _restore_size(dims: tuple[int, int], megapixels: float) -> tuple[int, int]:
    """Arbeitsformat im Seitenverhaeltnis des Fotos: Vielfache von 16, je Seite hoechstens 2048."""
    w0, h0 = dims
    target = min(megapixels, max(1.0, w0 * h0 / 2 ** 20)) * 2 ** 20
    k = min((target / (w0 * h0)) ** 0.5, 2048 / max(w0, h0))
    return max(256, round(w0 * k / 16) * 16), max(256, round(h0 * k / 16) * 16)


async def _restore_script(target: Path, *args: Any) -> dict[str, Any]:
    """restore_tools.py im ComfyUI-venv aufrufen (numpy, Pillow, scipy); `target` muss danach existieren."""
    script = Path(__file__).with_name("restore_tools.py")
    cleanup.expect(target)
    proc = await asyncio.create_subprocess_exec(
        str(comfy.comfy_python()), "-I", str(script), *(str(a) for a in args),
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out, err = await cleanup.communicate(proc)
    if proc.returncode != 0 or not target.exists():
        raise RuntimeError(t(f"Bildbearbeitung fehlgeschlagen: {err.decode(errors='replace')[-300:]}",
                             f"Image processing failed: {err.decode(errors='replace')[-300:]}"))
    return json.loads(out.decode().strip().splitlines()[-1])


async def _restore_kind(ref: str, source_id: str, ctx: JobContext) -> dict[str, Any]:
    """Automatisch: Fragt den Upsampler nach Wasserflecken und Rissnetzen (RESTORE_KIND_QUESTION).
    "no" -> schonend, alles andere -> gruendlich (auch ohne Upsampler oder bei unklarer Antwort: gruendlich
    laesst keine Schaeden stehen). Die Antwort wird je Foto zwischengespeichert."""
    upsampler = prompt_upsampler()
    if upsampler is None:
        return {"auto": "thorough", "answer": None}
    upsampler_file = workflows.file_name(upsampler)
    cache_key = flux3_prompt.cache_key(upsampler_file, "restore_kind", RESTORE_KIND_QUESTION, [source_id])
    answer = flux3_prompt.cache_get(cache_key)
    if answer is None:
        # immer mit der Fassung der Hauptkarte: Mit ihr trafen 20 von 21 Testfotos, die kleine ist hier nicht geprüft
        if comfy.text_backend() is comfy.MAIN:
            await _ensure_backend(ctx)
        graph = flux3_prompt.build_graph(upsampler_file, "i2i", RESTORE_KIND_QUESTION, [ref],
                                         system_text=RESTORE_KIND_SYSTEM)
        graph["3"]["inputs"]["max_length"] = 8
        texts = await comfy.run_text_workflow(graph)
        answer = (texts[-1] if texts else "").strip()
        flux3_prompt.cache_put(cache_key, answer)
    gentle = answer.lower().lstrip("\"'“„ ").startswith("no")
    return {"auto": "gentle" if gentle else "thorough", "answer": answer[:80]}


@register("restore")
async def _restore(job: Job, ctx: JobContext) -> list[str]:
    """Foto restaurieren (seit 0.5.11): Schaeden entfernen, einfaerben, schaerfen -- je Schritt schaltbar.

    1. Schaeden: Das Bearbeitungsmodell (FLUX 3) rechnet das Foto mit RESTORE_REPAIR neu; restore_tools.py
       --align rueckt das Ergebnis deckungsgleich aufs Original (FLUX gibt ein Bild nie pixelgenau wieder).
       Gruendlich nimmt das ganze Bild vom Modell (in dessen Arbeitsgroesse). Schonend setzt --merge nur die
       gefundenen Schaeden ins Foto in voller Aufloesung ein: Beim Baseballspieler von 1911 aenderte FLUX in
       einer von zwei Varianten das Gesicht (breiter, anderes Laecheln); schonend blieb es das des Originals.
       Kontrast und Verblassen kommen dabei von FLUX. Gemessen an Testfotos mit bekannter Vorlage (SSIM der
       Helligkeit, Viertelgroesse): stark beschaedigt unbearbeitet 0,601, schonend 0,648, gruendlich 0,689 --
       schonend liess Craquele, feine Kratzer und Wasserraender stehen (Nutzer: „schaut nur eingefaerbt aus“);
       leicht beschaedigt 0,921 / 0,932 / 0,911 -- gruendlich zeichnete Gesichter in Gruppen anders. Es kommt auf
       die Art des Schadens an. Automatisch (Vorgabe) fragt deshalb vorher den Upsampler nach Wasserflecken und
       Rissnetzen (_restore_kind). Verworfen, weil sie die Art nicht trafen: die Schadflaeche von --merge (der
       echte Baseballspieler lag mit 3,1-4,6 % zwischen leicht 0,5-0,9 und stark 5,2-10,4 %), Korn, Feindetail-
       Anteil und -Korrelation zwischen Foto und FLUX, ein zweiter Erkennungslauf auf dem schonenden Ergebnis.
    2. Farbe: FLUX 3 faerbt ein, uebernommen wird nur die Farbe (Lab a/b) -- auf die Helligkeit des Fotos in
       voller Aufloesung bzw. des restaurierten Bildes. Gesichter und Detail bleiben so exakt erhalten;
       gemessen am Baseballspieler von 1911: FLUX allein glaettete Haut und Laecheln, mit der Uebertragung
       blieb das Gesicht das des Originals.
    3. Schaerfen: SeedVR2 bringt jede Variante auf Foto x scale (hoechstens features.max_pixels).
    """
    p = job.params
    repair, colorize, sharpen = bool(p.get("repair")), bool(p.get("colorize")), bool(p.get("sharpen"))
    if not (repair or colorize or sharpen):
        raise RuntimeError(t("Bitte mindestens einen Schritt wählen: Schäden entfernen, Einfärben oder Schärfen.",
                             "Please choose at least one step: remove damage, colorize or sharpen."))
    source = db.get_asset(p["image_asset_id"])
    src = config.ASSET_DIR / source.filename if source else None
    dims = imagesize.size(src) if src and src.exists() else None
    if dims is None:
        raise RuntimeError(t("Foto nicht gefunden oder nicht lesbar (PNG, JPEG oder WebP).",
                             "Photo not found or not readable (PNG, JPEG or WebP)."))
    edit = _restore_model(p) if repair or colorize else None
    sharp = _resolve_model({"model_id": p.get("upscale_model_id")}, "upscale") if sharpen else None
    if sharp is not None and sharp.get("workflow") not in workflows.UPSCALE_WORKFLOWS:
        raise RuntimeError(t(f"'{_name(sharp)}' ist kein Modell zum Schärfen.",
                             f"'{_name(sharp)}' is not a model for sharpening."))
    await _ensure_backend(ctx)

    batch = int(p.get("batch_size") or 1)
    seed = int(p["seed"]) if p.get("seed") is not None else random.randint(0, 2 ** 31 - 1)
    notes = (p.get("notes") or "").strip()
    # Nur Schaerfen kennt keine Varianten: SeedVR2 rechnet dasselbe Foto mit jedem Seed fast gleich.
    if sharpen and not (repair or colorize):
        batch = 1
    # Laeufe fuer den Fortschrittsbalken: ein Modelllauf je Schritt, Einfaerben nach dem Restaurieren und
    # Schaerfen je Variante.
    runs = int(repair) + (batch if colorize and repair else int(colorize)) + (batch if sharpen else 0)
    done = 0
    meta: dict[str, Any] = {"restore": {"repair": repair, "colorize": colorize, "sharpen": sharpen},
                            "source_asset_id": source.id, "source_size": list(dims)}
    timings: dict[str, float] = {}

    def progress(stage: str) -> Callable[[float, str], None]:
        def on_progress(frac: float, step: str) -> None:
            ctx.progress(0.02 + 0.94 * (done + frac) / runs, f"{stage} · {step}")
        return on_progress

    async def edit_run(instruction: str, ref: str, dims_ref: tuple[int, int], megapixels: float, n: int,
                       run_seed: int, cache_id: str, stage: str) -> tuple[list[Path], dict[str, Any]]:
        """Ein Lauf des Bearbeitungsmodells mit dem Foto als Referenz; Ergebnisse in data/assets/."""
        width, height = _restore_size(dims_ref, megapixels)
        prompt = f"{instruction} {notes}".strip()
        pp: dict[str, Any] = {"prompt": prompt, "negative_prompt": "", "reference_images": [ref],
                              "width": width, "height": height, "batch_size": n, "seed": run_seed,
                              "reference_megapixels": round(width * height / 2 ** 20, 2),
                              "upsample_prompt": p.get("upsample_prompt"), "vram_gb": gpu.vram_gb()}
        info: dict[str, Any] = {"width": width, "height": height}
        if edit["workflow"] in workflows.FLUX3_WORKFLOWS:
            ctx.progress(0.02 + 0.94 * done / runs, t(f"{stage} · Upsampler baut die Anweisung aus",
                                                      f"{stage} · upsampler is expanding the instruction"))
            info |= await _flux3_caption(pp, edit, [cache_id], ctx)
        graph, _ = workflows.build(edit, pp)
        comfy.set_loaded_model(_name(edit))
        t0 = time.time()
        outs = await comfy.run_workflow(graph, on_progress=progress(stage), timeout=900.0)
        if not outs:
            raise RuntimeError(t("ComfyUI lieferte kein Bild zurück.", "ComfyUI returned no image."))
        info["seconds"] = round(time.time() - t0, 1)
        return outs, info

    async def align(path: Path, original: Path) -> dict[str, Any]:
        tmp = path.with_name(path.stem + "_al.png")
        info = await _restore_script(tmp, "--align", path, original, tmp, RESTORE_MIN_SCORE)
        tmp.replace(path)
        return info

    made: list[Path] = []          # alles, was dieser Auftrag in data/assets/ anlegt
    current: list[Path] = []       # Ergebnis je Variante nach dem letzten Schritt
    try:
        # 1) Schaeden entfernen
        if repair:
            t0 = time.time()
            ref = comfy.stage_input(src)
            mode = p.get("repair_mode") or "auto"
            kind: dict[str, Any] = {}
            if mode == "auto":
                ctx.progress(0.02 + 0.94 * done / runs, t("Schäden entfernen · prüft die Art der Schäden",
                                                          "Removing damage · checking the kind of damage"))
                kind = await _restore_kind(ref, source.id, ctx)
            outs, info = await edit_run(RESTORE_REPAIR, ref, dims, float(p.get("megapixels") or RESTORE_MEGAPIXELS),
                                        batch, seed, f"restore:{source.id}", t("Schäden entfernen", "Removing damage"))
            made += outs
            current = outs
            info["align"] = [await align(out, src) for out in outs]
            info["mode"] = mode
            if kind:
                info["auto"], info["auto_answer"] = kind["auto"], kind["answer"]
            if kind.get("auto", mode) == "gentle":
                # Schonend: Foto in voller Aufloesung, nur die Schaeden aus dem Ergebnis des Modells.
                ctx.progress(0.02 + 0.94 * (done + 0.98) / runs, t("Schäden entfernen · setzt ein",
                                                                   "Removing damage · merging"))
                merged = []
                for out in outs:
                    target = config.ASSET_DIR / f"{uuid.uuid4().hex[:12]}_nvai_restored.png"
                    made.append(target)
                    info.setdefault("merge", []).append(await _restore_script(target, "--merge", out, src, target))
                    merged.append(target)
                current = merged
            meta["repair"] = info
            timings["repair"] = round(time.time() - t0, 1)
            done += 1

        # 2) Einfaerben: Farbe vom Modell, Helligkeit vom Foto bzw. vom restaurierten Bild
        if colorize:
            t0 = time.time()
            stage = t("Einfärben", "Colorizing")
            # Je Variante: das restaurierte Bild einzeln einfaerben; ohne Restaurieren alle Varianten in einem Lauf.
            pairs: list[tuple[Path, Path]] = []      # (eingefaerbt, Helligkeitsquelle)
            infos: list[dict[str, Any]] = []
            if repair:
                for k, base in enumerate(current):
                    ref = comfy.stage_input(base)
                    outs, info = await edit_run(RESTORE_COLORIZE, ref, imagesize.size(base) or dims,
                                                COLORIZE_MEGAPIXELS, 1, seed + 101 + k, f"colorize:{ref}", stage)
                    made += outs
                    pairs.append((outs[0], base))
                    infos.append(info)
                    done += 1
            else:
                outs, info = await edit_run(RESTORE_COLORIZE, comfy.stage_input(src), dims, COLORIZE_MEGAPIXELS,
                                            batch, seed, f"colorize:{source.id}", stage)
                made += outs
                pairs = [(out, src) for out in outs]
                infos = [info] * len(outs)
                done += 1
            ctx.progress(0.02 + 0.94 * done / runs, t(f"{stage} · überträgt die Farbe",
                                                      f"{stage} · transferring the color"))
            results: list[Path] = []
            for (color, base), info in zip(pairs, infos):
                aligned = await align(color, base)
                target = config.ASSET_DIR / f"{uuid.uuid4().hex[:12]}_nvai_color.png"
                made.append(target)
                transfer = await _restore_script(target, "--colorize", color, base, target)
                info.setdefault("align", []).append(aligned)
                info.setdefault("transfer", []).append(transfer)
                results.append(target)
            current = results
            meta["colorize"] = infos if repair else infos[0]
            timings["colorize"] = round(time.time() - t0, 1)

        # 3) Schaerfen und vergroessern: auf Foto x scale, hoechstens max_pixels
        if sharpen:
            t0 = time.time()
            feats = registry.features_for(sharp)
            scale = float(p.get("scale") or feats.get("scale") or 2.0)
            width, height = round(dims[0] * scale), round(dims[1] * scale)
            limit = float(feats.get("max_pixels") or 16_000_000)
            if width * height > limit:
                k = (limit / (width * height)) ** 0.5
                width, height = int(width * k), int(height * k)
            stage = t("Schärfen", "Sharpening")
            results = []
            for k, base in enumerate(current or [src]):
                graph = workflows.seedvr2_graph(sharp, comfy.stage_input(base), width, height, seed + 201 + k)
                comfy.set_loaded_model(_name(sharp))
                outs = await comfy.run_workflow(graph, on_progress=progress(stage), timeout=1800.0)
                made += outs
                if not outs:
                    raise RuntimeError(t("ComfyUI lieferte kein Bild zurück.", "ComfyUI returned no image."))
                results.append(outs[0])
                done += 1
            current = results
            meta["sharpen"] = {"model_id": sharp["id"], "width": width, "height": height, "scale": scale}
            timings["sharpen"] = round(time.time() - t0, 1)
    except BaseException:
        for path in made:
            path.unlink(missing_ok=True)
        raise
    for path in made:
        if path not in current:
            path.unlink(missing_ok=True)

    ctx.progress(0.99, t("speichert", "saving"))
    # Im Verlauf soll stehen, wie restauriert wurde (bei "auto" die getroffene Wahl): gruendlich und schonend
    # sehen verschieden aus.
    used = (meta.get("repair") or {}).get("auto") or (meta.get("repair") or {}).get("mode")
    repaired = {"thorough": t("gründlich restauriert", "restored thoroughly"),
                "gentle": t("schonend restauriert", "restored gently")}.get(used, t("restauriert", "restored"))
    steps = [name for name, on in ((repaired, repair), (t("eingefärbt", "colorized"), colorize),
                                   (t("geschärft", "sharpened"), sharpen)) if on]
    label = t("Foto ", "Photo ") + ", ".join(steps)
    model = edit or sharp
    asset_ids = []
    for k, path in enumerate(current):
        size = imagesize.size(path)
        asset = db.create_asset(
            kind="image", filename=path.name, job_id=job.id,
            prompt=f"{label}: {notes}" if notes else label, model_id=model["id"],
            meta={**meta, "seed": seed, "model_name": _name(model),
                  "upscale_model_name": _name(sharp) if sharp else None, "notes": notes,
                  "width": size[0] if size else None, "height": size[1] if size else None,
                  "variant": k + 1, "seconds": timings, **_badge_meta(p)})
        asset_ids.append(asset.id)
    return asset_ids


def check_audio_length(p: dict[str, Any]) -> None:
    """Ist das Stück länger, als das Modell kann? Dann eine Meldung mit dem Ausweg statt eines Tons, der nach 47 s zerfällt."""
    model_id, secs = registry.audio_model_for(p.get("seconds"), p.get("model_id")), float(p.get("seconds") or 0)
    limit = registry.audio_limit(model_id)
    if model_id and secs > limit:
        name = _name(registry.get_entry(model_id) or {"name": model_id})
        raise ValueError(t(f"{name} schafft höchstens {limit:g} s, verlangt sind {secs:g} s. Kürzer wählen oder Stable Audio 3 "
                           "Medium nehmen (bis 300 s).",
                           f"{name} does at most {limit:g} s, {secs:g} s were requested. Choose a shorter length or use "
                           "Stable Audio 3 Medium (up to 300 s)."))


@register("txt2audio")
async def _txt2audio(job: Job, ctx: JobContext) -> list[str]:
    p = job.params
    preselect.fill("txt2audio", p)
    check_audio_length(p)
    return await _run_generation(job, ctx, "audio", {
        "seconds": p.get("seconds"), "lyrics": p.get("lyrics", ""), "bpm": p.get("bpm"),
    })


def _apply_recommended(p: dict[str, Any], entry: dict[str, Any]) -> dict[str, Any]:
    """Empfohlene Einstellungen des Modells (features.recommended, auf die Grafikkarte zugeschnitten) fuer alles, was
    der Auftrag offen laesst; so bekommen Studio und MCP dieselbe Vorwahl wie die Generieren-Seite, die alles
    ausdruecklich schickt (recommended=False). LoRAs nur ohne eigene LoRAs und ohne eigene Schrittzahl, und nur
    geladene. Gibt zurueck, was gesetzt wurde."""
    if p.get("sparse_attention") == "off":  # ausdrücklich ohne, wie int8_attention und step_cache mit False
        p["sparse_attention"] = False
    rec = registry.features_for(entry).get("recommended") or {}
    if not rec or p.get("recommended") is False:
        return {}
    applied: dict[str, Any] = {}
    if rec.get("loras") and not p.get("loras") and p.get("steps") is None:
        picks = [lo for lo in rec["loras"]
                 if (e := registry.get_entry(lo["model_id"])) is not None and registry.is_installed(e)]
        if picks:
            p["loras"] = applied["loras"] = picks
    if rec.get("sparse_attention") and p.get("sparse_attention") is None:
        p["sparse_attention"] = applied["sparse_attention"] = rec["sparse_attention"]
    if rec.get("int8_attention") and p.get("int8_attention") is None:
        p["int8_attention"] = applied["int8_attention"] = True
    if rec.get("step_cache") and p.get("step_cache") is None:
        p["step_cache"] = applied["step_cache"] = True
    # „Bestes Bild“ (MiniMax H3, seit 1.9.15): ohne eigene Angabe, wenn das verlangte Format nicht ausdrücklich ein
    # kleineres ist (1344 × 768 bleibt der Entwurf); über 1344 war es bisher ein Durchgang, langsamer und weicher
    if (rec.get("quality") == "refine" and p.get("quality") is None and not p.get("ripple")
            and (not p.get("width") or max(int(p["width"]), int(p.get("height") or 0)) > max(minimax.BEST_SIZE))):
        p["quality"] = applied["quality"] = "refine"
    return applied


def _check_video_options(p: dict[str, Any], entry: dict[str, Any]) -> None:
    """Die Zusatzwege von LTX-2.5 (features des Modells) nur dort, wo es sie gibt -- und mit einer
    Meldung, die sagt, was fehlt, statt eines ComfyUI-Fehlers mitten im Lauf."""
    feats = registry.features_for(entry)
    asked = [k for k, v in (("end_image", p.get("end_image_asset_id")),
                            ("loop", p.get("loop")),
                            ("dfr", p.get("quality") == "dfr"),
                            ("refine", p.get("quality") == "refine"),
                            ("temporal_upscale", p.get("temporal_upscale")),
                            ("fast_decode", p.get("fast_decode")),
                            ("auto_duration", p.get("auto_duration")),
                            ("audio_input", p.get("audio_asset_id")),
                            ("motion_speed", float(p.get("motion_speed") or 1.0) < 1.0)) if v]
    # LTX-2.5 kennt alle Wege (fehlende optionale Dateien meldet der Teil darunter); andere Modelle nur, was ihre
    # features nennen (seit 1.2.3: Wan 2.2 Rapid AIO Mega mit Endbild über VACE; vorher lehnte das jedes Nicht-LTX ab)
    unsupported = [k for k in asked if not feats.get(k)] if entry.get("family") != "ltx25" else []
    if "refine" in asked and not feats.get("refine"):
        # „Bestes Bild“ (seit 1.9.15): MiniMax H3 FL2VA mit den zwei Zusatzdateien, über tela oder ComfyUI ab 0.50
        if "refine" in (feats.get("missing") or {}):
            raise RuntimeError(t(
                "Für „Bestes Bild“ fehlen NVIDIAs Refiner und der Latent-Upscaler: unter „Modelle“ bei MiniMax H3 "
                "„Zusätze laden“ (rund 4,5 GB).",
                "“Best picture” needs NVIDIA's refiner and the latent upscaler: use “Download extras” for MiniMax H3 "
                "under “Models” (about 4.5 GB)."))
        raise RuntimeError(t(
            f"„Bestes Bild“ (zwei Durchgänge) rechnet nur MiniMax H3 FL2VA auf NVIDIA-Karten ab RTX 30, {_name(entry)} hier nicht.",
            f"“Best picture” (two passes) only works with MiniMax H3 FL2VA on NVIDIA cards from RTX 30, not with {_name(entry)} here."))
    if unsupported:
        raise RuntimeError(t(
            f"{_name(entry)} kann das nicht ({', '.join(unsupported)}) — das geht mit LTX-2.5.",
            f"{_name(entry)} cannot do that ({', '.join(unsupported)}) — LTX-2.5 can."))
    # Eigene Tonbeschreibung (seit 0.5.25) nur, wo das Modell sie getrennt nimmt (Kandinsky 6)
    if (p.get("audio_prompt") or "").strip() and not feats.get("audio_prompt"):
        raise RuntimeError(t(
            f"{_name(entry)} nimmt keine eigene Tonbeschreibung (audio_prompt); den Klang dort im Prompt beschreiben.",
            f"{_name(entry)} takes no separate sound description (audio_prompt); describe the sound in the prompt."))
    missing = feats.get("missing") or {}
    texts = {
        "dfr": t("Für „Höchste Qualität (DFR)“ fehlt das Detail-IC-LoRA",
                 "“Best quality (DFR)” needs the detail IC-LoRA"),
        "temporal_upscale": t("Für 48 fps fehlt der zeitliche Hochskalierer",
                              "48 fps needs the temporal upscaler"),
        "auto_duration": t("Für „Länge automatisch“ fehlt der Längenkopf",
                           "“Automatic length” needs the duration head"),
        "fast_decode": t("Für „Schnell dekodieren“ fehlt das Faltungs-VAE",
                         "“Fast decoding” needs the convolutional VAE"),
    }
    for name in asked:
        if name in texts and not feats.get(name):
            url = missing.get(name, "")
            raise RuntimeError(texts[name] + t(
                f". Lizenz auf {url} akzeptieren und unter „Modelle“ bei LTX-2.5 „Zusätze laden“ "
                "(lädt nur, was fehlt).",
                f". Accept the license on {url} and use “Download extras” for LTX-2.5 under “Models” "
                "(only what is missing is downloaded)."))
    if p.get("temporal_upscale") and p.get("quality") != "dfr":
        raise RuntimeError(t("48 fps (zeitlich verdoppelt) gibt es nur mit „Höchste Qualität (DFR)“.",
                             "48 fps (temporal upscale) is only available with “Best quality (DFR)”."))
    if (p.get("end_image_asset_id") or p.get("loop")) and p.get("quality") == "dfr":
        raise RuntimeError(t("Start- und Endbild bzw. Schleife gehen nur ohne DFR.",
                             "Start and end image or a loop only work without DFR."))


AUDIO_UPLOAD_SUFFIXES = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac", ".opus"}


async def _stage_audio(asset_id: str) -> tuple[str, float | None]:
    """Ton-Asset nach ComfyUIs input/ (LoadAudio) und seine Laenge in Sekunden: aus den Metadaten der Erzeugung, bei WAV
    aus dem Dateikopf, sonst gemessen (seit 1.9.16; bei MP3, FLAC, OGG und M4A war sie unbekannt, und der Clip behielt
    die eingestellte Laenge). Auch ein hochgeladener Ton geht (Nutzer 27.10.: eine schon abgenommene Stimme einem neuen
    Clip vorgeben, damit sie gleich klingt), seit 1.9.16 auch der Ton eines Videos."""
    asset = db.get_asset(asset_id)
    uploaded_audio = (asset is not None and asset.kind == "upload"
                      and Path(asset.filename).suffix.lower() in AUDIO_UPLOAD_SUFFIXES)
    if asset is None or not (asset.kind == "audio" or uploaded_audio or db.is_video(asset)):
        raise RuntimeError(t(f"Ton nicht gefunden: {asset_id}", f"Audio not found: {asset_id}"))
    src = config.ASSET_DIR / asset.filename
    if not src.exists():
        raise RuntimeError(t(f"Tondatei fehlt: {src}", f"Audio file missing: {src}"))
    if db.is_video(asset):
        info = await _video_tool("probe", src)
        if not info.get("audio"):
            raise RuntimeError(t("Dieses Video hat keinen Ton, dem das Bild folgen könnte.",
                                 "This video has no sound the picture could follow."))
        out = f"nvai_{uuid.uuid4().hex[:8]}.wav"
        wav = await _video_tool("pad-audio", src, config.COMFY_ROOT / "input" / out, "0", "0")
        return out, float(wav["seconds"]) or None
    seconds = (asset.meta or {}).get("seconds")
    if seconds is None and src.suffix.lower() == ".wav":
        import wave
        with contextlib.suppress(wave.Error, OSError), wave.open(str(src)) as w:
            seconds = w.getnframes() / float(w.getframerate())
    if not seconds:
        with contextlib.suppress(RuntimeError):
            seconds = (await _video_tool("probe", src)).get("seconds")
    return comfy.stage_input(src), float(seconds) if seconds else None


async def _pad_staged_audio(name: str, seconds: float, lead: float = 0.0, info: dict[str, Any] | None = None) -> str:
    """Den nach ComfyUIs input/ gelegten Ton (Name aus _stage_audio) als WAV mit Stille auf `seconds` Sekunden
    verlaengern, neben die Kopie (seit 0.5.26); liefert den Namen fuer LoadAudio. Das Aufraeumen in
    comfy.stage_input erfasst die Datei wie jede andere Kopie (Praefix nvai_). `info` bekommt, was video_tools.pad_audio
    gemessen hat (quiet = Stille am Anfang)."""
    folder = config.COMFY_ROOT / "input"
    out = f"nvai_{uuid.uuid4().hex[:8]}.wav"
    found = await _video_tool("pad-audio", folder / name, folder / out, f"{seconds:.4f}", f"{lead:.4f}")
    if info is not None:
        info.update(found)
    return out


async def _video_tool(*args: Any) -> dict[str, Any]:
    """video_tools.py im ComfyUI-venv (PyAV) aufrufen, wie _align_script; liefert dessen JSON-Zeile."""
    script = Path(__file__).with_name("video_tools.py")
    proc = await asyncio.create_subprocess_exec(
        str(comfy.comfy_python()), "-I", str(script), *(str(a) for a in args),
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out, err = await cleanup.communicate(proc)
    if proc.returncode != 0:
        raise RuntimeError(t(f"Videowerkzeug fehlgeschlagen: {err.decode(errors='replace')[-300:]}",
                             f"Video tool failed: {err.decode(errors='replace')[-300:]}"))
    return json.loads(out.decode().strip().splitlines()[-1])


async def _prepare_extension(job: Job, p: dict[str, Any], entry: dict[str, Any]) -> tuple[Any, Path]:
    """Video verlaengern (seit 0.5.10): Seit 0.5.17 beginnt das neue Stueck mit der letzten Sekunde des Originals
    (Latent-Kette, _stage_carry), sonst wird der letzte Frame Startbild. Format und Bildrate kommen vom Original, damit
    sich das neue Stueck nahtlos anfuegen laesst (_txt2video haengt es an)."""
    if entry.get("family") != "ltx25":
        raise RuntimeError(t("Verlängern geht mit LTX-2.5.", "Extending works with LTX-2.5."))
    if p.get("image_asset_id") or p.get("loop") or p.get("audio_asset_id"):
        raise RuntimeError(t(
            "Beim Verlängern ist das Ende des Videos der Anfang; ein eigenes Startbild, eine Schleife oder ein "
            "vorgegebener Ton gehen dabei nicht.",
            "When extending, the end of the video is the beginning; your own start image, a loop or a given sound "
            "cannot be used with it."))
    source = db.get_asset(p["extend_asset_id"])
    if not db.is_video(source):  # seit 1.9.16 auch ein hochgeladenes Video
        raise RuntimeError(t(f"Video nicht gefunden: {p['extend_asset_id']}",
                             f"Video not found: {p['extend_asset_id']}"))
    if drafts.is_draft(source):
        raise RuntimeError(t("Das Video ist ein Entwurf: erst mit „⇧ Final“ fertig rechnen, dann verlängern.",
                             "The video is a draft: finish it with “⇧ Final” first, then extend it."))
    path = config.ASSET_DIR / source.filename
    if not path.exists():
        raise RuntimeError(t(f"Videodatei fehlt: {path}", f"Video file missing: {path}"))
    info = await _video_tool("info", path)
    if info["fps"] > 30:
        # 48 fps entstehen nur mit DFR und zeitlicher Verdopplung; das neue Stueck muss dieselbe Rate haben.
        if not (p.get("quality") == "dfr" and p.get("temporal_upscale")):
            raise RuntimeError(t(
                f"Das Video hat {info['fps']:g} fps. Mit derselben Rate fortsetzen geht nur mit „Höchste "
                "Qualität (DFR)“ und 48 fps.",
                f"The video has {info['fps']:g} fps. Continuing at the same rate needs “Best quality (DFR)” "
                "with 48 fps."))
        p["fps"] = info["fps"] / 2
    else:
        p["fps"] = info["fps"]
    p["width"], p["height"] = preselect.clip_size(int(info["width"]), int(info["height"]), entry)
    if _carry_possible(p):
        await _stage_carry(job, p, source, path)  # seit 0.5.17: die letzte Sekunde statt des letzten Bildes
        return source, path
    frame = cleanup.expect(config.DATA_DIR / "tmp" / f"{job.id}_last_frame.png")
    frame.parent.mkdir(parents=True, exist_ok=True)
    # Startbild aus dem verlustfreien Master, sonst wanderten die H.264-Fehler ins neue Stueck
    await _video_tool("last-frame", master_path(source) or path, frame)
    try:
        p["start_image"] = comfy.stage_input(frame)
    finally:
        frame.unlink(missing_ok=True)
    return source, path


def _carry_possible(p: dict[str, Any]) -> bool:
    """Die Latent-Kette (seit 0.5.17) geht im Standardweg und mit DFR; nicht mit 48 fps (Stufe 3 rechnet mit doppelter
    Bildrate), Endbild, Schleife, vorgegebenem Ton, automatischer Laenge oder dem einstufigen Versuchsweg „full“."""
    return not (p.get("temporal_upscale") or p.get("end_image_asset_id") or p.get("loop") or p.get("audio_asset_id")
                or p.get("auto_duration") or p.get("quality") == "full")


async def _stage_carry(job: Job, p: dict[str, Any], source: Any, path: Path) -> None:
    """Die letzten LTX25_CARRY_FRAMES Bilder aus dem verlustfreien Master (sonst aus dem MP4) als verlustfreies MP4 in
    ComfyUIs input/; workflows._LTX.carry schreibt sie als erste Latent-Bilder fest."""
    n = workflows.LTX25_CARRY_FRAMES
    tmp = cleanup.expect(config.DATA_DIR / "tmp" / f"{job.id}_carry.mp4")
    tmp.parent.mkdir(parents=True, exist_ok=True)
    found = await _video_tool("last-frames", master_path(source) or path, tmp, n)
    if int(found.get("frames") or n) < n:
        # Kürzer als eine Sekunde (seit 1.10.0): so viele ganze Latent-Bilder (8n+1), wie es hergibt. Bis 1.9.16 stand
        # trotzdem 25 am Clip, und der Schnitt blendete über Bilder, die niemand übernommen hatte
        n = max(1, (int(found["frames"]) - 1) // 8 * 8 + 1)
        await _video_tool("last-frames", master_path(source) or path, tmp, n)
    try:
        p["carry_video"] = comfy.stage_input(tmp)
    finally:
        tmp.unlink(missing_ok=True)
    p["carry_frames"] = n


async def _prepare_chain(job: Job, p: dict[str, Any], entry: dict[str, Any]) -> Any:
    """Latent-Kette ohne Anhaengen (seit 0.5.17, chain_asset_id): Der neue Clip beginnt mit der letzten Sekunde eines
    vorhandenen Videos, fest uebernommen; Format und Bildrate kommen von dort. Zusammengefuegt wird im Schnitt (Studio:
    Ueberblendung ueber genau diese Bilder) oder von Hand."""
    if entry.get("family") != "ltx25":
        raise RuntimeError(t("Anschließen geht mit LTX-2.5.", "Chaining works with LTX-2.5."))
    if (p.get("image_asset_id") or p.get("end_image_asset_id") or p.get("loop") or p.get("audio_asset_id")
            or p.get("extend_asset_id")):
        raise RuntimeError(t(
            "Beim Anschließen ist die letzte Sekunde des Videos der Anfang; ein eigenes Start- oder Endbild, eine "
            "Schleife, ein vorgegebener Ton oder Verlängern gehen dabei nicht.",
            "When chaining, the last second of the video is the beginning; your own start or end image, a loop, a "
            "given sound or extending cannot be used with it."))
    if not _carry_possible(p):
        raise RuntimeError(t("Anschließen geht nicht mit 48 fps, automatischer Länge oder dem Versuchsweg „full“.",
                             "Chaining does not work with 48 fps, automatic length or the experimental “full” path."))
    source = db.get_asset(p["chain_asset_id"])
    if not db.is_video(source):
        raise RuntimeError(t(f"Video nicht gefunden: {p['chain_asset_id']}",
                             f"Video not found: {p['chain_asset_id']}"))
    path = config.ASSET_DIR / source.filename
    if not path.exists():
        raise RuntimeError(t(f"Videodatei fehlt: {path}", f"Video file missing: {path}"))
    info = await _video_tool("info", path)
    if info["fps"] > 30:
        raise RuntimeError(t(f"Das Video hat {info['fps']:g} fps; anschließen geht bis 30 fps.",
                             f"The video has {info['fps']:g} fps; chaining works up to 30 fps."))
    p["fps"] = info["fps"]
    p["width"], p["height"] = preselect.clip_size(int(info["width"]), int(info["height"]), entry)
    if (planned := drafts.final_size(source)) and not p.get("draft_asset_id"):
        # Der Clip davor ist ein Entwurf (seit 1.10.0): Dieser wird auch einer, im Format, das beide am Ende haben. In voller
        # Größe gerechnet begänne er mit einer Sekunde aus dem weichen Entwurf
        p["width"], p["height"] = planned
        p["draft"] = True
    await _stage_carry(job, p, source, path)
    return source


async def _prepare_guide_minimax(ctx: JobContext, p: dict[str, Any], frames: int) -> int:
    """MiniMax H3, Referenz-Fassung (seit 1.8.5): das Vorlagenvideo (guide_asset_id) nach ComfyUIs input/, mit 24 fps
    (andere Bildraten rechnet video_tools.retime um), Laenge hoechstens die des Videos im 17k+5-Raster. Fehlt <Video 1>
    im Prompt, kommt minimax.GUIDE_LINE dazu: nur Kamera, Timing und Bewegung uebernehmen, nie den Look."""
    asset = db.get_asset(p["guide_asset_id"])
    path = config.ASSET_DIR / asset.filename if asset else None
    # Erzeugte Videos haben die Art "video", hochgeladene "upload": nach der Datei entscheiden
    if path is None or not path.exists() or comfy.kind_for(path) != "video":
        raise RuntimeError(t(f"Vorlagenvideo nicht gefunden: {p['guide_asset_id']}",
                             f"Guide video not found: {p['guide_asset_id']}"))
    info = await _video_tool("info", str(path))
    tmp: Path | None = None
    if abs(float(info.get("fps") or 0) - minimax.FPS) > 0.01:
        ctx.progress(0.01, t(f"rechnet das Vorlagenvideo auf {minimax.FPS} fps um",
                             f"converting the guide video to {minimax.FPS} fps"))
        tmp = cleanup.expect(config.DATA_DIR / "tmp" / f"guide_{uuid.uuid4().hex[:10]}.mp4")
        tmp.parent.mkdir(parents=True, exist_ok=True)
        info = await _video_tool("retime", str(path), str(tmp), str(minimax.FPS))
    try:
        have = int(info.get("frames") or 0) or int(round(float(info.get("seconds") or 0) * minimax.FPS))
        if have < minimax.FRAME_REST:
            raise RuntimeError(t("Das Vorlagenvideo ist zu kurz (mindestens 5 Bilder).",
                                 "The guide video is too short (at least 5 frames)."))
        usable = (have - minimax.FRAME_REST) // minimax.FRAME_STEP * minimax.FRAME_STEP + minimax.FRAME_REST
        frames = min(frames, usable)
        p["frames"] = frames
        p["guide_video"] = comfy.stage_input(tmp or path)
        p["guide_size"] = [int(info.get("width") or 0), int(info.get("height") or 0)]
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
    if minimax.GUIDE_TAG not in p["prompt"]:
        p["prompt"] = p["prompt"].rstrip() + minimax.GUIDE_LINE
    return frames


async def _prepare_layout(ctx: JobContext, p: dict[str, Any], entry: dict[str, Any], frames: int) -> int:
    """Layout-To-Render (seit 0.5.36): Layout-Video nach ComfyUIs input/, Laenge hoechstens die des Videos (8n+1), und
    die zwei Knoten von Lightricks bei Bedarf von GitHub (nodepacks); ComfyUI startet dann neu, um sie zu laden. Bei
    der MiniMax-Referenz-Fassung (seit 1.8.5) ist es ein Vorlagenvideo (<Video 1>)."""
    if entry.get("workflow") == minimax.WORKFLOW_REF:
        return await _prepare_guide_minimax(ctx, p, frames)
    if entry["workflow"] != "ltx25" or not registry.features_for(entry).get("layout"):
        raise RuntimeError(t(
            "Layout-To-Render braucht LTX-2.5 mit der Layout-To-Render-LoRA (unter „Modelle“ bei LTX-2.5 "
            "„Zusätze laden“).",
            "Layout-To-Render needs LTX-2.5 with the Layout-To-Render LoRA (“Download extras” for LTX-2.5 under "
            "“Models”)."))
    if (p.get("end_image_asset_id") or p.get("loop") or p.get("audio_asset_id") or p.get("extend_asset_id")
            or p.get("chain_asset_id") or p.get("quality") == "dfr"):
        raise RuntimeError(t(
            "Layout-To-Render geht nicht zusammen mit Endbild, Schleife, vorgegebenem Ton, Verlängern oder DFR.",
            "Layout-To-Render does not combine with an end image, loop, given sound, extending or DFR."))
    asset = db.get_asset(p["guide_asset_id"])
    path = config.ASSET_DIR / asset.filename if asset else None
    if path is None or not path.exists():
        raise RuntimeError(t(f"Layout-Video nicht gefunden: {p['guide_asset_id']}",
                             f"Layout video not found: {p['guide_asset_id']}"))
    info = await _video_tool("info", str(path))
    have = int(info.get("frames") or 0)
    if have >= 9:
        frames = min(frames, (have - 1) // 8 * 8 + 1)
    p["frames"] = frames
    p["auto_duration"] = False
    p["guide_video"] = comfy.stage_input(path)
    ctx.progress(0.01, t("prüft die Layout-Knoten von Lightricks", "checking the Lightricks layout nodes"))
    await _pack_ready(await nodepacks.ensure_ltxv_iclora(), nodepacks.LTXV_NODES[0])
    return frames


async def _pack_ready(new: bool, node: str) -> None:
    """ComfyUI beenden, wenn ein Knotenpaket gerade neu abgelegt wurde oder ComfyUI schon lief, bevor es dalag: Der Auftrag
    startet es dann mit den Knoten."""
    if new or (await comfy.MAIN.is_running(timeout=1.0) and not await comfy.has_node(node)):
        await comfy.MAIN.shutdown()


@register("txt2video")
async def _txt2video(job: Job, ctx: JobContext) -> list[str]:
    p = job.params
    entry = _resolve_model(p, "video")
    from_draft = drafts.source(p) if p.get("draft_asset_id") else None  # „Final“ (seit 1.10.0): ab seinem Latent
    preselect.fill("txt2video", p, entry)
    wf = entry["workflow"]
    p["width"], p["height"] = workflows.snap_size(p["width"], wf), workflows.snap_size(p["height"], wf)
    _check_video_options(p, entry)
    asked = {k: p.get(k) for k in ("width", "height", "frames", "fps")}  # vor Anschluss und Ton
    if wf in kandinsky6.BUILDERS:
        kandinsky6.prepare(p)  # fest 24 fps, 49 bis 121 Bilder, 10 Schritte
    if wf == longcat.WORKFLOW:
        longcat.prepare(p)
    if wf == magi2.WORKFLOW:
        magi2.prepare(p)
    extension = await _prepare_extension(job, p, entry) if p.get("extend_asset_id") else None
    if p.get("chain_asset_id") and extension is None:
        await _prepare_chain(job, p, entry)
    fps = float(p.get("fps", 16))
    frames = workflows.normalize_frames(int(p.get("frames", 49)), wf)
    carry = int(p.get("carry_frames") or 0)
    if carry:
        # Die uebernommenen Bilder kommen vor die verlangten neuen; aus 8n+1 und 8m+1 wird wieder 8k+1.
        frames += carry - 1
        p["auto_duration"] = False

    # Bild-zu-Video: das Startbild muss in ComfyUIs input/ liegen, damit LoadImage
    # es findet. Der Workflow-Builder bekommt nur den Dateinamen.
    use = workflows.start_use(entry)
    if (p.get("image_asset_id") or p.get("start_image")) and use is None:
        # Bis 1.9.15 rechnete ein reines Text-zu-Video-Modell einfach ohne das Startbild, auch bei „Verlängern“ und
        # „Anschluss“: ein ganz anderer Clip ohne jeden Hinweis
        raise RuntimeError(t(
            f"{_name(entry)} nimmt kein Startbild. Das Bild als Referenz übergeben oder ein Modell mit Startbild wählen.",
            f"{_name(entry)} takes no start image. Pass the image as a reference or choose a model with a start image.")
            if registry.features_for(entry).get("references") else t(
            f"{_name(entry)} rechnet nur aus Text und nimmt kein Startbild. Das Startbild weglassen oder ein Modell mit "
            "Startbild wählen, etwa LTX-2.5.",
            f"{_name(entry)} works from text only and takes no start image. Leave the start image out or choose a model "
            "with a start image, such as LTX-2.5."))
    if p.get("image_asset_id"):
        p["start_image"] = _stage_image(p["image_asset_id"], t("Startbild", "Start image"))
    elif wf in workflows.I2V_WORKFLOWS:
        raise RuntimeError(t(
            f"{_name(entry)} ist ein Bild-zu-Video-Modell — bitte ein Startbild angeben.",
            f"{_name(entry)} is an image-to-video model — please provide a start image.",
        ))
    if p.get("guide_asset_id"):
        frames = await _prepare_layout(ctx, p, entry, frames)
    # Referenzbilder (Figur, Gesicht, Stil) nur fuer Videomodelle, deren Katalogeintrag sie nennt (features.references).
    refs = [a for a in (p.get("reference_asset_ids") or []) if a]
    if refs:
        limit = int(registry.features_for(entry).get("references") or 0)
        if len(refs) > limit:
            raise RuntimeError(t(f"{_name(entry)} nimmt keine Referenzbilder.",
                                 f"{_name(entry)} takes no reference images.") if not limit else t(
                f"{_name(entry)} nimmt {limit} Referenzbilder.",
                f"{_name(entry)} takes {limit} reference images."))
        p["reference_images"] = [_stage_image(a, t("Referenzbild", "Reference image")) for a in refs]
        p["prompt"] = prompt_targets.name_refs(p["prompt"], "picture", len(refs))  # auch „the first image“ (seit 1.9.16)
    recommended = _apply_recommended(p, entry)
    draft_stage = drafts.stage(entry, p) if p.get("draft") else None
    if p.get("draft") and not draft_stage:
        raise RuntimeError(drafts.why_not(entry, p))
    if p.get("quality") == "refine":
        # Breite und Höhe geben das Seitenverhältnis vor, das Ergebnis hat rund 2 MP (tela.refine_sizes)
        from . import tela
        if p.get("sparse_attention") == "veda":
            # Bis 1.9.15 rechnete ComfyUI dann einen Durchgang, und am Clip stand „Bestes Bild“
            raise RuntimeError(t("„Bestes Bild“ rechnet mit Spark, nicht mit Veda: eins von beiden abwählen.",
                                 "“Best picture” computes with Spark, not with Veda: deselect one of them."))
        if not tela.refine_ok(entry):
            p["quality"] = None  # Vorwahl aus einer älteren Modellliste; eine eigene Angabe fing die Prüfung oben ab
            recommended.pop("quality", None)
        else:
            p["width"], p["height"] = tela.refine_sizes(p.get("width"), p.get("height"))[1]
    if entry.get("workflow") in ("wan22_i2v", "wan22_t2v"):
        # Wan 2.2 A14B (seit 1.2.2): mit den Lightning-LoRAs (optionale Dateien) 4 Schritte mit cfg 1 statt 20 mit 3,5
        p["lightning"] = bool(registry.features_for(entry).get("lightning"))
        if p["lightning"]:
            for k in ("steps", "cfg"):
                if p.get(k) is None:      # die Seite schickt leere Felder als None
                    p[k] = workflows.WAN22_LIGHTNING[k]
    sparse, offered = p.get("sparse_attention"), registry.features_for(entry).get("sparse_attention") or []
    if sparse == "spark-attn" and sparse not in offered and entry.get("family") in ("ltx25", longcat.FAMILY, magi2.FAMILY):
        # Szene von einem anderen Rechner oder ein Server mit älterem ComfyUI: Der Clip wird ohne Spark gleichwertig, nur langsamer
        sparse = p["sparse_attention"] = None
    if sparse and sparse not in offered:
        raise RuntimeError(t(f"{_name(entry)} kennt keine Sparse Attention „{sparse}“.",
                             f"{_name(entry)} has no sparse attention \"{sparse}\"."))
    if p.get("int8_attention") and not registry.features_for(entry).get("int8_attention"):
        raise RuntimeError(t(f"{_name(entry)} kennt keine INT8-Attention.",
                             f"{_name(entry)} has no INT8 attention."))
    if p.get("step_cache") and not registry.features_for(entry).get("step_cache"):
        raise RuntimeError(t(f"{_name(entry)} kennt keinen Schritt-Cache.", f"{_name(entry)} has no step cache."))
    # LTX-2.5: Endbild bzw. Schleife (das Startbild auch als Endbild) und vorgegebener Ton.
    if p.get("loop"):
        if not p.get("start_image"):
            raise RuntimeError(t("Eine Schleife braucht ein Startbild.", "A loop needs a start image."))
        p["end_image"] = p["start_image"]
    elif p.get("end_image_asset_id"):
        p["end_image"] = _stage_image(p["end_image_asset_id"], t("Endbild", "End image"))
    if p.get("audio_asset_id") and wf == longcat.WORKFLOW:
        p["audio_input"], seconds = await _stage_audio(p["audio_asset_id"])
        frames = longcat.frames_for(seconds, frames if p.get("audio_pad") or not seconds else None)
        heard: dict[str, Any] = {}
        p["audio_input"] = await _pad_staged_audio(p["audio_input"], frames / fps, info=heard)
        p["lead_frames"] = lead = longcat.lead_frames(heard.get("quiet") or 0.0)
        if lead:
            p["audio_lead_input"] = await _pad_staged_audio(p["audio_input"], (frames + lead) / fps, lead / fps)
        await _pack_ready(await nodepacks.ensure_longcat(), nodepacks.LC_NODES[0])
    elif p.get("audio_asset_id") and wf == magi2.WORKFLOW:
        p["audio_input"], seconds = await _stage_audio(p["audio_asset_id"])
        frames = magi2.frames_for(seconds, frames if p.get("audio_pad") or not seconds else None)
        p["audio_input"] = await _pad_staged_audio(p["audio_input"], frames / fps)
        p["lip_delay_ms"] = 0
    elif p.get("audio_asset_id"):
        p["audio_input"], seconds = await _stage_audio(p["audio_asset_id"])
        # Vorlauf (seit 1.9.2): so viel Stille vor den Ton, frames hat ihn. Ein Songausschnitt des Studios enthält den
        # Vorlauf schon (audio_lead_included, seit 1.9.5): bis 1.9.4 kam die Stille trotzdem davor, jeder Song-Clip
        # wurde 1,33 s länger (Shorts 12.12.2026: 4,04 s bestellt, 5,71 s gerechnet, über 16 GB, 13–16 statt ~3,5 min)
        # und der Song lag 1,33 s verschoben
        lead = 0.0 if p.get("audio_lead_included") else float(p.get("lead_in_s") or 0.0)
        # Lippen (seit 1.11.0): Das Modell hört den Ton so viel später (workflows.lip_delay_ms). Bei Sprache zählt das zur
        # Länge, sonst fehlte dem Modell die letzte Silbe; ein Songausschnitt läuft ohnehin über das Ende weiter
        p["lip_delay_ms"] = workflows.lip_delay_ms(p)
        late = p["lip_delay_ms"] / 1000
        if seconds:
            seconds += lead
            # Das Video ist mindestens so lang wie der Ton (hoechstens 20 s), auf das 8n+1-Raster aufgerundet; bis zum
            # Ende des Videos folgt Stille (seit 0.5.26: vorher abgerundet, dann fehlten bis zu 0,29 s vom Satzende,
            # und im Studio blieb nach dem Clip eine schwarze Luecke). audio_pad: eine laengere angegebene Laenge
            # behalten (das Studio gibt so die Laenge der Szene vor) und den Ton bis dahin mit Stille auffuellen.
            need = workflows.ltx_frames_for_seconds(
                min(seconds + (0.0 if p.get("audio_lead_included") else late), workflows.LTX25_MAX_SECONDS), fps, at_least=True)
            frames = max(frames, need) if p.get("audio_pad") else need
            if frames / fps > seconds + 0.001 or lead:
                p["audio_input"] = await _pad_staged_audio(p["audio_input"], frames / fps, lead)
        elif lead:  # Länge des Tons unbekannt: die Stille davor trotzdem, sonst schnitte der Einstieg den Anfang ab
            p["audio_input"] = await _pad_staged_audio(p["audio_input"], frames / fps, lead)
        if late:
            p["audio_guide"] = await _pad_staged_audio(p["audio_input"], frames / fps, late)
        p["auto_duration"] = False
    if wf == magi2.WORKFLOW:
        ctx.progress(0.01, t("prüft die Knoten für MAGI-2", "checking the nodes for MAGI-2"))
        await _pack_ready(await nodepacks.ensure_magi2(), nodepacks.MG_NODES[0])
    p["frames"] = frames
    if from_draft is not None:
        drafts.check_size(from_draft, p["width"], p["height"])
    shown = (p.get("width"), p.get("height"))
    draft_meta: dict[str, Any] = {}
    if draft_stage:
        shown = drafts.size(entry, p["width"], p["height"])
        raw = db.get_job(job.id)
        draft_meta = {"draft": drafts.meta((raw.params if raw is not None else None) or p, p, draft_stage, asked)}
        p["master"] = False  # die verlustfreie Kopie bekommt erst der fertige Clip

    temporal = p.get("quality") == "dfr" and bool(p.get("temporal_upscale")) and not draft_stage
    fps_out = fps * (2 if temporal else 1)
    frames_out = (frames - 1) * 2 + 1 if temporal else frames
    from . import estimate
    if not remote.active() and (way := estimate.comfy_way(entry, p)) != "comfyui":
        _note_engine(job, way)
    ids = await _run_generation(job, ctx, "video", {
        "width": shown[0], "height": shown[1],
        # Mit "Laenge automatisch" waehlt das Modell die Laenge erst im Lauf.
        "frames": None if p.get("auto_duration") else frames_out, "fps": fps_out,
        "duration_s": None if p.get("auto_duration") else round(frames / max(fps, 1), 2),
        "image_asset_id": p.get("image_asset_id"), "reference_asset_ids": refs or None,
        "end_image_asset_id": p.get("end_image_asset_id"), "loop": bool(p.get("loop")),
        "quality": "draft" if draft_stage else p.get("quality") or "standard",
        "auto_duration": bool(p.get("auto_duration")),
        "audio_asset_id": p.get("audio_asset_id"),
        "lip_delay_ms": (p.get("lip_delay_ms") or None) if p.get("audio_asset_id") else None,
        "motion_speed": float(p.get("motion_speed") or 1.0),
        "extend_asset_id": p.get("extend_asset_id"),
        "guide_asset_id": p.get("guide_asset_id"),
        # Latent-Kette: so viele Bilder am Anfang stammen vom Video chain_asset_id (das Studio blendet darueber)
        "chain_asset_id": p.get("chain_asset_id") if extension is None else None,
        "carry_frames": carry or None,
        # Vorlauf (seit 1.9.2): so viele Sekunden am Anfang überspringt der Schnitt (das Studio rechnet sie mit)
        "lead_in_s": round(float(p.get("lead_in_s") or 0.0), 4) or None,
        # MiniMax H3: Schritte, CFG und Beschleuniger, wie sie wirklich liefen; dazu, was die Empfehlung gesetzt hat
        **(minimax.run_meta(entry, p) if wf in minimax.BUILDERS else {}),
        # LTX-2.5 u. a.: INT8-Attention, wenn sie lief (MiniMax nennt sie in run_meta)
        **({"int8_attention": True} if p.get("int8_attention") and wf not in minimax.BUILDERS else {}),
        **({"sparse_attention": p["sparse_attention"]} if p.get("sparse_attention") and wf not in minimax.BUILDERS else {}),
        # Schnell dekodiert (Faltungs-VAE, seit 1.7.0)
        **({"fast_decode": True} if p.get("fast_decode") else {}),
        **({"recommended": recommended} if recommended else {}),
        **draft_meta, **({"finalized_from": from_draft.id} if from_draft is not None else {}),
    })
    if from_draft is not None:
        await asyncio.to_thread(db.update_asset_meta, from_draft.id, {"final_asset_id": ids[0]})
        if not p.get("studio_project") and from_draft.folder:
            for asset_id in ids:
                with contextlib.suppress(OSError, ValueError):
                    await asyncio.to_thread(db.move_asset, asset_id, from_draft.folder)  # neben den Entwurf
    if extension is None:
        return ids
    # Neues Stueck anfuegen. Latent-Kette: seine ersten `carry` Bilder sind die letzten des Originals, neu gerechnet;
    # sie werden ueberblendet statt gedoppelt. Sonst ist nur sein erster Frame der letzte des Originals und faellt weg.
    source, source_path = extension
    segment = db.get_asset(ids[0])
    ctx.progress(0.995, t("fügt an", "joining"))
    out_name = f"{Path(segment.filename).stem}_extended.mp4"
    cleanup.expect(config.ASSET_DIR / out_name)
    crf = p.get("crf") if p.get("crf") is not None else workflows.VIDEO_CRF
    if carry:
        joined = await _video_tool("concat-xfade", source_path, config.ASSET_DIR / segment.filename,
                                   config.ASSET_DIR / out_name, crf, carry)
    else:
        joined = await _video_tool("concat", source_path, config.ASSET_DIR / segment.filename,
                                   config.ASSET_DIR / out_name, crf, 1)
    meta = {"model_name": _name(entry), "extended_from": source.id, "segment_asset": segment.id,
            "seconds": joined["seconds"], "frames": joined["frames"], "fps": joined["fps"],
            "width": joined["width"], "height": joined["height"], "audio": joined["audio"],
            "duration_s": joined["seconds"], "carry_frames": carry or None, **_badge_meta(p)}
    first_master, second_master = master_path(source), master_path(segment)
    if first_master and second_master:
        master_name = f"{Path(segment.filename).stem}_extended_master.mkv"
        cleanup.expect(config.ASSET_DIR / master_name)
        if carry:
            await _video_tool("concat-xfade-master", first_master, second_master, config.ASSET_DIR / master_name,
                              carry)
        else:
            await _video_tool("concat-master", first_master, second_master, config.ASSET_DIR / master_name, 1)
        meta["master"] = master_name
    combined = db.create_asset(
        kind="video", filename=out_name, job_id=job.id, prompt=p.get("prompt", ""), model_id=entry["id"],
        meta=meta,
    )
    return [combined.id, *ids]


@register("ripple")
async def _ripple(job: Job, ctx: JobContext) -> list[str]:
    """H3 Ripple (seit 1.9.4): ein oder mehrere
    bearbeitete Bilder eines Clips (etwa die Greenscreen-Montage eines Bildes) auf den ganzen Clip übertragen, mit
    MiniMax H3 FL2VA, der Pika-Flex- und der Ripple-LoRA und WepeNerds Ripple-Knoten (nodepacks.py). Bewegung, Timing und
    Ton der Quelle bleiben. Ein H3-Lauf: Das Ergebnis trägt dessen rote Lizenzmarke (model_id des FL2VA-Modells).

    params: source_asset_id, anchors [{asset_id, time_s}] (Zeit im Quellvideo), start_s (Fensteranfang, sonst so, dass
    die Anker hineinpassen), duration_s (Vorgabe 5 s, H3-Raster 17k+5 Bilder bei 24 fps), megapixels (Vorgabe 1)."""
    p = job.params
    p["model_id"] = minimax.MODEL_ID
    entry = _resolve_model(p, "video")
    for lid in (minimax.PIKA_FL2VA, minimax.RIPPLE_LORA):
        e = registry.get_entry(lid)
        if e is None or not registry.is_installed(e):
            raise RuntimeError(t(f"Für Ripple fehlt „{e['name'] if e else lid}“: unter „Modelle“ laden.",
                                 f"Ripple needs “{e['name'] if e else lid}”: download it under “Models”."))
    src = db.get_asset(p.get("source_asset_id") or "")
    path = (master_path(src) or config.ASSET_DIR / src.filename) if src else None
    if path is None or not path.exists() or comfy.kind_for(config.ASSET_DIR / src.filename) != "video":
        raise RuntimeError(t("Ripple braucht ein Video als Quelle.", "Ripple needs a video as its source."))
    anchors = [a for a in (p.get("anchors") or []) if a.get("asset_id")]
    if not anchors:
        raise RuntimeError(t("Ripple braucht mindestens ein bearbeitetes Bild.", "Ripple needs at least one edited frame."))
    info = await _video_tool("info", str(path))
    fps_src = float(info.get("fps") or 24.0)
    # MOV und manche MP4 nennen keine Bildanzahl: dann die Dauer des Containers
    seconds = float(info.get("seconds") or 0.0) or float(info.get("frames") or 0) / max(fps_src, 1.0)
    # Fenster wie der Knoten: Bilder auf dem 24-fps-Raster, Länge auf 17k+5 gerundet, am Ende zurückgerückt
    # (ripple_core.grid_frame_count, duration_frames, fit_window); so liegen die Marken auch dann auf ihrem Bild
    fps = float(minimax.FPS)
    grid = math.floor(seconds * fps + 0.5)
    if grid < 5:
        raise RuntimeError(t("Das Video ist für H3 zu kurz.", "The video is too short for H3."))
    want = float(p.get("duration_s") or 5.0)
    length = max(5, 5 + 17 * math.floor((want * fps - 5) / 17 + 0.5))
    if length > grid:
        length = 17 * ((grid - 5) // 17) + 5
    times = sorted(max(0.0, float(a.get("time_s") or 0.0)) for a in anchors)
    start = p.get("start_s")
    if start is None:  # die Anker ins Fenster: mittig um sie
        start = (times[0] + times[-1]) / 2 - length / fps / 2
    first = min(max(0, int(round(float(start) * fps))), grid - length)
    duration = length / fps
    start = first / fps
    markers = []
    for i, a in enumerate(sorted(anchors, key=lambda x: float(x.get("time_s") or 0.0)), 1):
        frame = int(round(float(a.get("time_s") or 0.0) * fps)) - first
        if frame < 0 or frame >= length:
            raise RuntimeError(t(f"Das bearbeitete Bild bei {a.get('time_s')} s liegt außerhalb des Fensters "
                                 f"({start:.2f}–{start + duration:.2f} s).",
                                 f"The edited frame at {a.get('time_s')} s lies outside the window "
                                 f"({start:.2f}–{start + duration:.2f} s)."))
        markers.append({"id": i, "frame": frame, "edited": _stage_image(a["asset_id"], t("Bearbeitetes Bild",
                                                                                          "Edited frame")),
                        "edited_at": None})
    ctx.progress(0.01, t("prüft die Ripple-Knoten", "checking the Ripple nodes"))
    if await nodepacks.ensure_wepenerd_ripple():
        await comfy.MAIN.shutdown()  # startet beim Auftrag mit den neuen Knoten
    elif await comfy.MAIN.is_running(timeout=1.0) and not await comfy.has_node(nodepacks.WN_NODES[0]):
        await comfy.MAIN.shutdown()  # lief schon, bevor die Knoten dalagen
    p["ripple"] = {"video": comfy.stage_input(path), "duration": duration,
                   "megapixels": float(p.get("megapixels") or 1.0),
                   "window_start": first, "markers": markers}
    p["fps"] = fps
    recommended = _apply_recommended(p, entry)  # Beschleuniger wie sonst bei H3; Schritte legt Ripple fest
    ids = await _run_generation(job, ctx, "video", {
        "fps": fps, "duration_s": round(duration, 2), "source_asset_id": src.id,
        "ripple": {"source_asset_id": src.id, "start_s": round(start, 3), "duration_s": round(duration, 2),
                   "megapixels": p["ripple"]["megapixels"],
                   "anchors": [{"asset_id": a["asset_id"], "time_s": a.get("time_s")} for a in anchors]},
        "steps": minimax.RIPPLE_STEPS, "cfg": 1.0,
        "sparse_attention": minimax.ripple_sparse(p), "int8_attention": bool(p.get("int8_attention")),
        **({"recommended": recommended} if recommended else {}),
    })
    # Größe und Länge stehen erst nach dem Lauf fest (der Knoten rechnet sie aus Megapixeln und dem H3-Raster)
    for asset_id in ids:
        out = db.get_asset(asset_id)
        if out is not None and out.kind == "video":
            with contextlib.suppress(Exception):
                done = await _video_tool("info", str(config.ASSET_DIR / out.filename))
                db.update_asset_meta(asset_id, {k: done.get(k) for k in ("width", "height", "frames") if done.get(k)}
                                     | ({"duration_s": done["seconds"]} if done.get("seconds") else {}))
    return ids


@register("video_upscale")
async def _video_upscale(job: Job, ctx: JobContext) -> list[str]:
    """Video hochskalieren (seit 0.5.23): RelayVSR verdoppelt Breite und Hoehe (workflows.relayvsr_graph), Ton und
    Bildrate bleiben. Gelesen wird die verlustfreie Kopie, wenn das Video eine hat, sonst die Datei selbst. Das
    Ergebnis liegt im Ordner des Quellvideos, mit project_id im Projektordner (studio._place_job_assets).

    Grenzen aus der Messung vom 11.11.2026 (RTX 5060 Ti, 16 GB): 121 Bilder 1920 x 1088 -> 3840 x 2176 brauchten
    hoechstens 14,5 GB Grafikspeicher, die Bilder liegen als Float32 im Arbeitsspeicher (4K, 5 s: 12 GB). Daraus
    features.max_input_pixels (Eingang) und features.max_output_pixel_frames (Ausgabepixel mal Bilder je Durchgang)."""
    p = job.params
    entry = _resolve_model(p, "video_upscale")
    if entry.get("workflow") not in workflows.VIDEO_UPSCALE_WORKFLOWS:
        raise RuntimeError(t(f"'{_name(entry)}' ist kein Modell zum Hochskalieren von Videos.",
                             f"'{_name(entry)}' is not a model for upscaling videos."))
    source = db.get_asset(p["asset_id"])
    path = config.ASSET_DIR / source.filename if source else None
    if source is None or path is None or not path.exists() or comfy.kind_for(path) != "video":
        raise RuntimeError(t("Video nicht gefunden oder keine Videodatei.", "Video not found or not a video file."))
    src = master_path(source) or path
    info = await _video_tool("info", src)
    feats = registry.features_for(entry)
    scale = int(feats.get("scale") or 2)
    w, h, fps = int(info["width"]), int(info["height"]), float(info.get("fps") or 24.0)
    frames = int(info.get("frames") or 0) or round(float(info.get("seconds") or 0) * fps)
    if w * h > int(feats.get("max_input_pixels") or 1920 * 1088):
        raise RuntimeError(t(
            f"Das Video ist schon {w} × {h} groß; {_name(entry)} nimmt höchstens 1920 × 1088 (daraus wird 4K).",
            f"The video is already {w} × {h}; {_name(entry)} takes at most 1920 × 1088 (which becomes 4K)."))
    limit = int(feats.get("max_output_pixel_frames") or 3840 * 2176 * 121) // (w * h * scale * scale)
    if frames > limit:
        raise RuntimeError(t(
            f"Zu lang für einen Durchgang: bei {w} × {h} höchstens {limit} Bilder (rund {limit / fps:.0f} s), das "
            f"Video hat {frames}. Bitte vorher kürzen, im Studio etwa den Clip teilen und die Teile einzeln "
            "hochskalieren.",
            f"Too long for one run: at {w} × {h} at most {limit} frames (about {limit / fps:.0f} s), the video has "
            f"{frames}. Please shorten it first, in the Studio for example split the clip and upscale the parts "
            "one by one."))
    await _ensure_backend(ctx)
    if not await comfy.has_node("RelayVSRConditioning"):
        raise RuntimeError(t("Video hochskalieren braucht ComfyUI ab 0.45: bitte NVAI-open aktualisieren.",
                             "Upscaling video needs ComfyUI 0.45 or later: please update NVAI-open."))
    seed = int(p["seed"]) if p.get("seed") is not None else 42
    detail = float(p.get("detail", 1.0))
    graph = workflows.relayvsr_graph(entry, comfy.stage_input(src), detail=detail, seed=seed)
    if not await comfy.has_node(workflows.MASTER_NODE):
        # ComfyUI lief schon, bevor der Knoten dazukam: diesmal nur das MP4
        graph = {k: v for k, v in graph.items() if v.get("class_type") != workflows.MASTER_NODE}
    comfy.set_loaded_model(_name(entry))
    ctx.progress(0.02, t("skaliert hoch", "upscaling"))

    def on_progress(frac: float, stage: str) -> None:
        ctx.progress(0.02 + frac * 0.96, stage)

    masters: list[Path] = []
    t0 = time.time()
    paths = await comfy.run_workflow(graph, on_progress=on_progress, timeout=3600.0, masters=masters)
    if not paths:
        raise RuntimeError(t("ComfyUI lieferte kein Video zurück.", "ComfyUI returned no video."))
    ctx.progress(0.99, t("speichert", "saving"))
    meta: dict[str, Any] = {
        "model_name": _name(entry), "source_asset_id": source.id, "seed": seed,
        "upscale": {"scale": scale, "detail": detail, "from": [w, h], "source": "master" if src != path else "file",
                    "seconds": round(time.time() - t0, 1)},
        "width": w * scale, "height": h * scale, "frames": frames, "fps": fps,
        "duration_s": info.get("seconds"), "audio": info.get("audio"), **clip_info.keep_timing(source.meta, frames),
        **_badge_meta(p),  # MiniMax hochgerechnet bleibt MiniMax: rote Marke erben
    }
    # Anschluss-Angaben des Quellvideos mitnehmen (seit 1.2.3): Hochskaliert ein Studio-Take, der den Anfang seiner
    # Vorlage übernommen hat, legt das Übernehmen ihn sonst ohne die Überlappung an (studio._carry_ticks, _chain_source)
    src_meta = source.meta or {}
    # talking_photo (seit 1.8.1): Auch hochgerechnet bietet die Oberfläche kein Gesicht-Nachrechnen an (Lippen stünden)
    meta.update({k: src_meta[k] for k in ("carry_frames", "chain_asset_id", "image_asset_id", "end_image_asset_id",
                                          "talking_photo")
                 if src_meta.get(k)})
    if masters:
        meta["master"] = masters[0].name
    asset = db.create_asset(kind="video", filename=paths[0].name, job_id=job.id, prompt=source.prompt or "",
                            model_id=entry["id"], meta=meta)
    if not p.get("studio_project") and source.folder:
        try:
            db.move_asset(asset.id, source.folder)  # neben das Quellvideo, etwa in seinen Projektordner
        except (OSError, ValueError):
            traceback.print_exc()  # bleibt im Verlauf
    return [asset.id]


class _PartContext:
    """Fortschritt eines Teilschritts in einem Bereich des ganzen Auftrags (sprechendes Foto: erst die Stimme)."""

    def __init__(self, ctx: JobContext, start: float, end: float) -> None:
        self._ctx, self._a, self._b = ctx, start, end

    def progress(self, value: float, stage: str = "", phase: str = "") -> None:
        self._ctx.progress(self._a + (self._b - self._a) * value, stage, phase)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._ctx, name)


@register("talking_photo")
async def _talking_photo(job: Job, ctx: JobContext) -> list[str]:
    """Sprechendes Foto (seit 1.8.0): TalkingHead über audio.cpp (talkinghead.py) bewegt das Gesicht eines Fotos passend
    zu einer Aufnahme. Ohne audio_asset_id entsteht die Stimme vorher aus text wie bei der Sprecherstimme (_tts), im
    selben Auftrag; sie kommt mit in den Verlauf. Das Video liegt beim Foto, mit project_id im Projektordner."""
    from types import SimpleNamespace

    from . import talkinghead
    p = job.params
    entry = _resolve_model(p, "talking_photo")
    image = db.get_asset(p["image_asset_id"])
    img_path = db.asset_file(image.filename) if image is not None else None
    if image is None or img_path is None or not img_path.exists() or comfy.kind_for(img_path) != "image":
        raise RuntimeError(t("Foto nicht gefunden oder keine Bilddatei.", "Photo not found or not an image file."))
    if not talkinghead.photo_readable(img_path):  # seit 1.8.1 vor der Stimme, nicht erst danach
        raise RuntimeError(talkinghead.unreadable_photo())
    created: list[str] = []
    audio_id = p.get("audio_asset_id")
    if not audio_id:
        if not str(p.get("text") or "").strip():
            raise RuntimeError(t("Es fehlt, was das Foto sagt: eine Aufnahme oder ein Text.",
                                 "Missing what the photo says: a recording or a text."))
        speech = SimpleNamespace(id=job.id, kind="tts", params={
            "text": p["text"], "voice": p.get("voice") or "", "voice_asset_id": p.get("voice_asset_id"),
            "voice_text": p.get("voice_text") or "", "language": p.get("language") or "auto", "accent": p.get("accent") or "keep",
            "model_id": p.get("speech_model_id"), "seed": p.get("seed")})
        async with _voice_lane(job.id, speech.params):
            created = await _tts(speech, _PartContext(ctx, 0.0, 0.3))  # type: ignore[arg-type]
        audio_id = created[0]
        # Seit 1.8.1 in den Parametern festhalten: Scheitert TalkingHead oder bricht der Nutzer ab, nimmt „Fortsetzen“
        # dieselbe Stimme, statt eine zweite (andere) zu sprechen, die dann neben der ersten am Auftrag hing
        p["audio_asset_id"] = audio_id
        db.update_job(job.id, params={**(db.get_job(job.id) or job).params, "audio_asset_id": audio_id})
    audio = db.get_asset(audio_id)
    audio_path = db.asset_file(audio.filename) if audio is not None else None
    if audio is None or audio_path is None or not audio_path.exists():
        raise RuntimeError(t(f"Aufnahme nicht gefunden: {audio_id}", f"Recording not found: {audio_id}"))
    part = _PartContext(ctx, 0.3 if created else 0.0, 1.0)
    # Seit 1.8.1 auch die Worker (3D, Jeveration): Neben TRELLIS.2 (14 GB) brach audio.cpp ab oder lagerte aus. Die
    # Sprecherstimme bleibt auf großen Karten geladen (gleich wieder gebraucht), unter 12 GB geht auch sie.
    small = (gpu.vram_gb() or 0) < 12
    await _unload_workers(part, keep=() if small else (mesh_workers.QWEN3TTS.name, mesh_workers.CHATTERBOX.name))
    # Eine 16-GB-Karte trägt nur ein großes Modell: ComfyUI räumen; TalkingHead selbst braucht rund 1,5 GB
    if await comfy.is_running():
        part.progress(0.01, t("gebe VRAM von ComfyUI frei", "freeing ComfyUI's VRAM"))
        await comfy.MAIN.free_memory()
    await talkinghead.ensure_audiocpp(part.progress)
    mp4, _master, meta = await talkinghead.run(entry, img_path, audio_path, p, part.progress)
    meta |= {"model_name": _name(entry), "image_asset_id": image.id, "audio_asset_id": audio.id,
             # seit 1.8.1: Foto oder Aufnahme aus MiniMax H3 vererben die rote Marke (wie Hochrechnen, Verlängern)
             **_badge_meta({**p, "audio_asset_id": audio.id})}
    text = str(p.get("text") or (audio.meta or {}).get("text") or audio.prompt or "")
    asset = db.create_asset(kind="video", filename=mp4.name, job_id=job.id, prompt=text, model_id=entry["id"], meta=meta)
    if not p.get("studio_project") and image.folder:
        try:
            db.move_asset(asset.id, image.folder)  # neben das Foto, etwa in seinen Projektordner
        except (OSError, ValueError):
            traceback.print_exc()  # bleibt im Verlauf
    return [asset.id, *created]


@register("singing")
async def _singing(job: Job, ctx: JobContext) -> list[str]:
    """Gesang mit deiner Stimme (seit 1.11.0, singing.py). Das Ergebnis liegt beim Lied, mit project_id im Projektordner; mit
    stems kommen die neue Stimme und die Begleitung einzeln dazu."""
    from . import singing, voices
    p = job.params
    entry = _resolve_model(p, "singing")
    files, meta = await singing.run(entry, p, ctx)
    song = db.get_asset(p["song_asset_id"])
    s = meta["singing"]
    labels = {"mix": t(f"{s['song']}, gesungen mit der Stimme „{s['voice']}“", f"{s['song']}, sung with the voice \"{s['voice']}\""),
              "voice": t(f"{s['song']}, nur die neue Stimme", f"{s['song']}, the new voice only"),
              "backing": t(f"{s['song']}, nur die Begleitung", f"{s['song']}, the backing only")}
    meta |= {"model_name": _name(entry), **_badge_meta(p)}
    out: list[str] = []
    for part, path in files:
        own = meta if part == "mix" else {**meta, "lufs": None, "singing": {**s, "part": part}, "original_name":
                                          f"{singing.song_name(song) if song else s['song']} ({t(*singing.PART_NAMES[part])}).flac"}
        asset = db.create_asset(kind="audio", filename=path.name, job_id=job.id, prompt=labels[part], model_id=entry["id"],
                                meta={k: v for k, v in own.items() if v is not None})
        if not p.get("studio_project") and song is not None and song.folder and song.folder != voices.FOLDER:
            try:
                db.move_asset(asset.id, song.folder)  # neben das Lied, etwa in seinen Projektordner
            except (OSError, ValueError):
                traceback.print_exc()  # bleibt im Verlauf
        out.append(asset.id)
    return out


@register("tts")
async def _tts(job: Job, ctx: JobContext) -> list[str]:
    """Sprecherstimme (seit 0.5.21): Text zu Sprache im Qwen3-TTS-Worker, einem eigenen Prozess wie die Mesh-Worker.

    Mit voice_asset_id uebernimmt die Base-Fassung die Stimme einer Aufnahme (Ton, Video oder Upload; die ersten
    20 s, mit voice_text auch Sprechweise und Betonung), sonst macht VoiceDesign sie aus der Beschreibung `voice`.
    Gemessen auf der RTX 5060 Ti: 5,8 s deutsche Sprache in 2,3 s, Laden mit CUDA-Graphen rund 5-15 s."""
    p = _speech_params(job.params)
    entry = _resolve_model(p, "speech")
    lang = str(p.get("language") or "auto").lower()
    if lang != "auto" and lang not in registry.speech_languages(entry):
        raise RuntimeError(f"{entry['name']}: " + registry.speech_missing_hint(lang))
    if entry.get("workflow") == "chatterbox":
        return await _tts_chatterbox(job, ctx, entry, p)
    from . import audiocpp
    if audiocpp.handles(entry, "speech"):
        return await _tts_vulkan(job, ctx, entry)
    worker = mesh_workers.get(entry["workflow"])
    if not worker.is_set_up():
        raise RuntimeError(worker.setup_hint())
    dirs = {("design" if "VoiceDesign" in f["repo"] else "clone"): registry.file_path(f) for f in entry["files"]}
    ref_path: Path | None = None
    if p.get("voice_asset_id"):
        ref = db.get_asset(p["voice_asset_id"])
        ref_path = db.asset_file(ref.filename) if ref is not None else None
        if ref_path is None or not ref_path.exists():
            raise RuntimeError(t(f"Aufnahme nicht gefunden: {p['voice_asset_id']}",
                                 f"Recording not found: {p['voice_asset_id']}"))
    mode = "clone" if ref_path is not None else "design"
    out_name = f"{db.new_id('tts')}.wav"
    payload: dict[str, Any] = {
        "mode": mode, "model_path": str(dirs[mode]), "text": p["text"], "language": p.get("language") or "auto",
        "instruct": p.get("voice") or "", "seed": p.get("seed"),
        "output_path": str(cleanup.expect(config.ASSET_DIR / out_name)),
        "lang": i18n.lang(),  # Meldungen des Workers in der Sprache des Auftrags
    }
    if ref_path is not None:
        payload |= {"ref_audio_path": str(ref_path), "ref_text": _voice_words(p) or None, "ref_language": _voice_language(p),
                    "work_dir": str(config.DATA_DIR / "tmp" / "tts")}
    async with _speaker(worker, dirs[mode], ctx, job.id):
        ctx.progress(0.15, t("spricht", "speaking"))
        try:
            result = await worker.generate(payload, timeout=900.0)
        except mesh_workers.WorkerError as exc:
            if exc.status == 409:  # der Worker hat nach /cancel angehalten
                raise asyncio.CancelledError() from exc
            raise
        worker.holds = str(dirs[mode])
    meta = {
        "speech": True, "text": p["text"], "voice": p.get("voice") or "", "mode": mode,
        "language": result.get("language"), "seed": result.get("seed"), "seconds": result.get("seconds"),
        "sample_rate": result.get("sample_rate"), "gen_s": result.get("gen_s"),
    }
    if ref_path is not None:
        meta |= {"voice_asset_id": p["voice_asset_id"], "voice_text": _voice_words(p), **_accent_meta(p, entry),
                 "voice_reference": result.get("ref_mode")}
        if str(result.get("ref_mode") or "").startswith("klang"):   # nur der Stimmklang galt: der Akzent ist weg
            meta.pop("accent_kept", None)
    asset = db.create_asset(kind="audio", filename=out_name, job_id=job.id, prompt=p["text"], model_id=entry["id"],
                            meta=meta)
    return [asset.id]


def _speech_params(p: dict[str, Any]) -> dict[str, Any]:
    """Die Angaben eines Sprachauftrags samt Modell: seit 1.9.8 nach Sprache und Stimme gewählt (Studio und sprechendes Foto kommen nicht
    über /api/generate/speech)."""
    clone_meta: dict[str, Any] | None = None
    if p.get("voice_asset_id"):
        ref = db.get_asset(p["voice_asset_id"])
        if ref is not None:
            clone_meta = {**(ref.meta or {}), "model_id": ref.model_id}
    return {**p, "model_id": registry.pick_speech_model(p.get("language"), p.get("model_id"), clone_meta,
                                                        bool(str(p.get("voice") or "").strip()), p.get("accent"))}


@contextlib.asynccontextmanager
async def _speaker(worker: mesh_workers.MeshWorker, model_dir: Path, ctx: JobContext, job_id: str):
    """Den Stimm-Worker für diesen Auftrag belegen: Platz schaffen, auf der Karte dieser Spur starten und warten, bis er antwortet."""
    async with worker.lock:
        await _make_room_for(worker, ctx)
        ctx.progress(0.05, t(f"starte {worker.name}", f"starting {worker.name}"))
        if worker.elsewhere():
            await asyncio.to_thread(worker.stop)  # läuft noch auf der anderen Karte
        worker.start(model_dir)
        if not await worker.wait_until_ready():
            raise worker.not_started()
        worker.job = job_id
        try:
            yield
        finally:
            worker.job = None


def _voice_words(p: dict[str, Any]) -> str:
    """Wortlaut der Stimmaufnahme für Qwen3-TTS (seit 1.10.1): der angegebene, sonst der im Rekorder vorgelesene Text. Mit ihm
    übernimmt das Modell auch Sprechweise und Akzent, ohne ihn nur den Stimmklang; „Akzent entfernen“ lässt ihn deshalb weg."""
    if p.get("accent") == "remove":
        return ""
    ref = db.get_asset(p["voice_asset_id"]) if p.get("voice_asset_id") else None
    recorded = (ref.meta or {}).get("recorded") if ref is not None else None
    return str(p.get("voice_text") or (recorded or {}).get("said") or "").strip()


def _voice_language(p: dict[str, Any]) -> str | None:
    """Sprache der Stimmaufnahme, wenn sie bekannt ist: im Rekorder gewählt oder die eines Sprach-Takes"""
    ref = db.get_asset(p["voice_asset_id"]) if p.get("voice_asset_id") else None
    m = (ref.meta or {}) if ref is not None else {}
    lang = (m.get("recorded") or {}).get("language") if isinstance(m.get("recorded"), dict) else None
    return lang or m.get("accent_kept") or None


def _accent_meta(p: dict[str, Any], entry: dict[str, Any]) -> dict[str, Any]:
    """Was aus dem Akzent der Aufnahme wurde: entfernt, oder von Qwen3-TTS behalten samt seiner Sprache (registry.kept_accent)."""
    if p.get("accent") == "remove":
        return {"accent": "remove"}
    ref = db.get_asset(p["voice_asset_id"]) if p.get("voice_asset_id") else None
    kept = registry.kept_accent(p.get("language"), ref.meta, p.get("accent")) if ref is not None else ""
    return {"accent_kept": kept} if kept and entry.get("family") == "qwen3_tts" else {}


async def _make_room_for(worker: mesh_workers.MeshWorker, ctx: JobContext) -> None:
    """Eine Karte trägt nur ein großes Modell: ComfyUI und die anderen Worker räumen, wenn sie auf derselben liegen."""
    if _same_gpu(worker.role, "image") and await comfy.is_running():
        ctx.progress(0.02, t("gebe VRAM von ComfyUI frei", "freeing ComfyUI's VRAM"))
        if lanes.second.get() and (gpu.vram_gb() or 0) - VOICE_GB.get(worker.key, 0.0) < 0.9:
            await comfy.MAIN.shutdown()  # auch leer hält es 0,5 GB, und Chatterbox braucht 7,5 von 8
        else:
            await comfy.MAIN.free_memory()
    if (gpu.separate_text_backend() and _same_gpu(worker.role, "text")
            and await comfy.TEXT.is_running(timeout=1.0)):
        await comfy.TEXT.free_memory()
    for other in mesh_workers.sharing(worker.role):
        if other is not worker and await other.is_running():
            ctx.progress(0.03, t(f"entlade {other.name}", f"unloading {other.name}"))
            await _clear(other)


def _whisper_dir() -> Path | None:
    """Whisper large-v3 aus dem Bereich „Audio“, wenn eingerichtet: Chatterbox prüft damit die Wörter jedes Takes."""
    try:
        from . import audio_forensic, audio_lab
        folder = audio_lab.MODELS_DIR / audio_forensic.ASR_MODEL
    except Exception:  # noqa: BLE001 - der Bereich „Audio“ ist optional
        return None
    return folder if (folder / "model.safetensors").exists() and (folder / "config.json").exists() else None


async def _tts_chatterbox(job: Job, ctx: JobContext, entry: dict[str, Any], p: dict[str, Any]) -> list[str]:
    """Stimme aus einer Aufnahme mit Chatterbox Multilingual V3 (seit 1.9.8), 19 Sprachen, auch Türkisch.

    Der Worker sucht in der Aufnahme das beste 10-s-Stück (oder nimmt voice_start_s..voice_end_s), rechnet `takes`
    Takes (Vorgabe 3 mit Aufnahme) und misst jeden: Stimmähnlichkeit zur Stimmprobe (WavLM-SV) und, wenn der Bereich
    „Audio“ Whisper large-v3 hat, die Wörter. Die Assets kommen in dieser Reihenfolge, der beste zuerst; das Studio
    nimmt den ersten als Take. Gemessen 14.12.2026 (RTX 5060 Ti): rund 5 s je Take, Laden 11 s, mit Whisper und
    WavLM rund 7 GB Spitze."""
    worker = mesh_workers.CHATTERBOX
    if not worker.is_set_up():
        raise RuntimeError(worker.setup_hint())
    lang = str(p.get("language") or "auto").lower()
    if lang == "auto":
        raise RuntimeError(t("Chatterbox braucht die Sprache des Textes (language, etwa tr, de oder en).",
                             "Chatterbox needs the language of the text (language, e.g. tr, de or en)."))
    model_dir = registry.file_path(entry["files"][0])
    sv_dir = registry.file_path(entry["files"][1]) if len(entry["files"]) > 1 else None
    ref_path: Path | None = None
    if p.get("voice_asset_id"):
        ref = db.get_asset(p["voice_asset_id"])
        ref_path = db.asset_file(ref.filename) if ref is not None else None
        if ref_path is None or not ref_path.exists():
            raise RuntimeError(t(f"Aufnahme nicht gefunden: {p['voice_asset_id']}",
                                 f"Recording not found: {p['voice_asset_id']}"))
    rec = (entry.get("features") or {}).get("recommended") or {}
    takes = int(p.get("takes") or (rec.get("takes", 3) if ref_path is not None else 1))
    whisper = _whisper_dir() if takes > 1 else None
    out_name = f"{db.new_id('tts')}.wav"
    for k in range(1, takes):  # weitere Takes heißen _2, _3 …
        cleanup.expect(config.ASSET_DIR / f"{Path(out_name).stem}_{k + 1}.wav")
    payload: dict[str, Any] = {
        "model_path": str(model_dir), "text": p["text"], "language": lang, "takes": takes,
        "seed": p.get("seed"), "output_path": str(cleanup.expect(config.ASSET_DIR / out_name)), "lang": i18n.lang(),
        "exaggeration": float(p.get("exaggeration") or rec.get("exaggeration", 0.5)),
        "cfg_weight": float(p["cfg_weight"] if p.get("cfg_weight") is not None else rec.get("cfg_weight", 0.5)),
        "work_dir": str(config.DATA_DIR / "tmp" / "tts"),
    }
    if ref_path is not None:
        payload |= {"ref_audio_path": str(ref_path), "ref_start_s": p.get("voice_start_s"),
                    "ref_end_s": p.get("voice_end_s"), "accent": p.get("accent") or "keep"}
        if sv_dir is not None and sv_dir.exists():
            payload["sv_model_path"] = str(sv_dir)
    if whisper is not None:
        payload["asr_model_path"] = str(whisper)
    async with _speaker(worker, model_dir, ctx, job.id):
        ctx.progress(0.15, t(f"spricht {takes} Take(s)", f"speaking {takes} take(s)"))
        try:
            # Reichlich bemessen: Versagt die Karte, rechnet der Worker auf dem Prozessor weiter (seit 1.9.10; 3 Takes samt
            # Bewertung 160 s mit 6 Threads eines Ryzen 7 5700X, auf kleineren Prozessoren entsprechend länger)
            result = await worker.generate(payload, timeout=600.0 + 180.0 * takes)
        except mesh_workers.WorkerError as exc:
            if exc.status == 409:  # der Worker hat nach /cancel angehalten
                raise asyncio.CancelledError() from exc
            raise
        worker.holds = str(model_dir)
    created: list[str] = []
    for take in result.get("takes") or []:
        meta: dict[str, Any] = {
            "speech": True, "text": p["text"], "voice": "", "mode": "clone" if ref_path is not None else "builtin",
            "language": result.get("language"), "seed": take.get("seed"), "seconds": take.get("seconds"),
            "sample_rate": result.get("sample_rate"), "gen_s": take.get("gen_s"), "rank": take.get("rank"),
            "takes": len(result.get("takes") or []), "exaggeration": result.get("exaggeration"),
            "cfg_weight": result.get("cfg_weight"), "watermark": result.get("watermark"),
        }
        for key in ("similarity", "heard", "word_errors", "words_ok"):
            if key in take:
                meta[key] = take[key]
        if ref_path is not None:
            meta |= {"voice_asset_id": p["voice_asset_id"], "voice_reference": result.get("reference"),
                     **_accent_meta(p, entry)}
        if result.get("computed_on") == "cpu":  # die Karte hat versagt (seit 1.9.10), gleiches Modell, nur langsamer
            meta |= {"computed_on": "cpu", "computed_on_reason": str(result.get("computed_on_reason") or "")[:300]}
        name = Path(take["output_path"]).name
        asset = db.create_asset(kind="audio", filename=name, job_id=job.id, prompt=p["text"], model_id=entry["id"],
                                meta=meta)
        created.append(asset.id)
    if not created:
        raise RuntimeError(t("Chatterbox lieferte keinen Take.", "Chatterbox returned no take."))
    return created


async def _jeveration(job: Job, ctx: JobContext, entry: dict[str, Any]) -> list[str]:
    """Entwürfe mit Jeveration (seit 1.2.0): Text zu Bild in einem Vorwärtslauf, 512 x 512, im eigenen Worker.

    Jedes Bild bekommt seinen eigenen Seed (seed, seed+1, ...), damit sich ein einzelner Entwurf wiederholen lässt.
    Gemessen auf der RTX 5060 Ti: 193-235 ms je Bild, Laden 17-35 s, aus dem Arbeitsspeicher zurück rund 2,5 s.
    Fertigstellen ist ein eigener Auftrag: der Entwurf als Startbild (Bild zu Bild) für ein großes Bildmodell."""
    p = job.params
    if (p.get("image_asset_id") or p.get("reference_asset_ids") or p.get("mask_asset_id")
            or p.get("controlnet_model_id") or p.get("loras") or any(p.get("outpaint") or [])):
        raise RuntimeError(t(
            "Jeveration rechnet nur aus Text: ohne Startbild, Referenzbilder, Maske, Erweitern, ControlNet und LoRAs. "
            "Zum Fertigstellen den Entwurf als Startbild an ein anderes Bildmodell geben.",
            "Jeveration works from text only: no start image, reference images, mask, extending, ControlNet or LoRAs. "
            "To finish a draft, give it as the start image to another image model."))
    worker = mesh_workers.get(entry["workflow"])
    if not worker.is_set_up():
        raise RuntimeError(worker.setup_hint() + t(" (Es braucht eine NVIDIA-Karte ab RTX 30.)", " (It needs an NVIDIA card, RTX 30 or newer.)"))
    model_dir = registry.file_path(entry["files"][0]).parent  # <Modelle>/jeveration mit den vier Unterordnern

    # Eine 16-GB-Karte trägt nur ein großes Modell: ComfyUI und die anderen Worker räumen, wenn sie auf derselben liegen
    if await comfy.is_running():
        ctx.progress(0.01, t("gebe VRAM von ComfyUI frei", "freeing ComfyUI's VRAM"))
        await comfy.MAIN.free_memory()
    if (gpu.separate_text_backend() and _same_gpu(worker.role, "text")
            and await comfy.TEXT.is_running(timeout=1.0)):
        await comfy.TEXT.free_memory()
    for other in mesh_workers.sharing(worker.role):
        if other is not worker and await other.is_running():
            ctx.progress(0.02, t(f"entlade {other.name}", f"unloading {other.name}"))
            await other.unload()

    worker.start(model_dir)
    if not await worker.wait_until_ready():
        raise worker.not_started()
    where = ((await worker.health()) or {}).get("where")
    if where != "gpu":
        ctx.progress(0.05, t("Jeveration lädt", "loading Jeveration") if where is None
                     else t("Jeveration kommt aus dem Arbeitsspeicher", "Jeveration comes back from system RAM"),
                     phase="load")
    n = max(1, min(int(p.get("batch_size") or 1), 8))
    seed = workflows._seed(p)
    seeds = [(seed + i) % 2**53 for i in range(n)]
    prefix = db.new_id("jev")
    for i in range(n):
        cleanup.expect(config.ASSET_DIR / f"{prefix}_{i + 1}.png")
    payload = {"prompt": p.get("prompt") or "", "seeds": seeds, "output_dir": str(config.ASSET_DIR),
               "prefix": prefix, "model_dir": str(model_dir), "lang": i18n.lang()}
    try:
        result = await worker.generate(payload, timeout=600.0)
    except mesh_workers.WorkerError as exc:
        # 507 = zu wenig Grafikspeicher. Ein ComfyUI ohne Modelle hält trotzdem seinen CUDA-Kontext: gemessen
        # 29.11.2026 13,1 statt 14,1 GB frei, mit Browser und Desktop daneben. Dann ComfyUI beenden und noch einmal;
        # der nächste ComfyUI-Auftrag startet es neu (rund 30 s).
        if exc.status != 507 or not await comfy.MAIN.is_running(timeout=1.0):
            raise
        ctx.progress(0.05, t("beende ComfyUI für mehr Grafikspeicher", "stopping ComfyUI for more VRAM"),
                     phase="load")
        await comfy.MAIN.shutdown()
        if gpu.separate_text_backend() and _same_gpu(worker.role, "text"):
            await comfy.TEXT.shutdown()
        result = await worker.generate(payload, timeout=600.0)
    ctx.progress(0.99, t("speichert", "saving"), phase="save")
    badge = _badge_meta(p)
    ids = []
    for i, f in enumerate(result["files"]):
        meta = {"seed": result["seeds"][i], "width": 512, "height": 512, "steps": 1, "model_name": _name(entry),
                "ms": result["ms"][i], "draft": True, "load_s": result.get("load_s"), **badge}
        asset = db.create_asset(kind="image", filename=Path(f).name, job_id=job.id, prompt=p.get("prompt", ""),
                                model_id=entry["id"], meta=meta)
        ids.append(asset.id)
    return ids


@register("img23d")
async def _img23d(job: Job, ctx: JobContext) -> list[str]:
    """Bild zu Mesh ueber einen der Mesh-Worker (TripoSG oder TRELLIS.2).

    Laeuft ausserhalb von ComfyUI, teilt sich aber dieselbe GPU -- deshalb raeumt
    ComfyUI vorher, und der jeweils andere Mesh-Worker ebenfalls.
    """
    p = job.params
    entry = _resolve_model(p, "3d")
    worker = mesh_workers.get(entry["workflow"])

    asset = db.get_asset(p["image_asset_id"])
    if asset is None:
        raise RuntimeError(t(f"Bild-Asset nicht gefunden: {p.get('image_asset_id')}",
                             f"Image asset not found: {p.get('image_asset_id')}"))
    src = config.ASSET_DIR / asset.filename
    if not src.exists():
        raise RuntimeError(t(f"Bilddatei fehlt: {src}", f"Image file missing: {src}"))

    if not worker.is_set_up():
        raise RuntimeError(worker.setup_hint())

    # 16 GB tragen nur ein Modell -- auf derselben Karte. Mit eigener 3D-Karte bleibt
    # das Bildmodell geladen.
    if _same_gpu("mesh", "image") and await comfy.is_running():
        ctx.progress(0.02, t("gebe VRAM von ComfyUI frei", "freeing ComfyUI's VRAM"))
        await comfy.MAIN.free_memory()
    if (gpu.separate_text_backend() and _same_gpu("mesh", "text")
            and await comfy.TEXT.is_running(timeout=1.0)):
        await comfy.TEXT.free_memory()
    for other in mesh_workers.sharing("mesh"):
        if other is not worker and await other.is_running():
            ctx.progress(0.03, t(f"entlade {other.name}", f"unloading {other.name}"))
            await other.unload()

    ctx.progress(0.05, t(f"starte {worker.name}", f"starting {worker.name}"))
    model_dir = registry.file_path(entry["files"][0])
    worker.start(model_dir)
    if not await worker.wait_until_ready():
        raise worker.not_started()

    ctx.progress(0.15, t("erzeuge Mesh", "generating mesh"))
    out_name = f"{db.new_id('msh')}.glb"
    cleanup.expect(config.ASSET_DIR / out_name)
    cleanup.expect(config.ASSET_DIR / f"{Path(out_name).stem}_cutout.png")
    payload: dict[str, Any] = {
        "image_path": str(src),
        "output_path": str(config.ASSET_DIR / out_name),
        "seed": p.get("seed"),
        "remove_background": bool(p.get("remove_background", True)),
        "project_front": bool(p.get("project_front")),
    }
    if entry["workflow"] == "trellis2":
        payload |= {
            "resolution": int(p.get("resolution") or 512),
            "texture_size": int(p.get("texture_size") or 2048),
            # -1 heißt „volles Mesh“ und gilt nur für TripoSG; TRELLIS.2 bekam sie über REST als Zielzahl
            "faces": int(p["faces"]) if int(p.get("faces") or 0) > 0 else 100_000,
            "background_mode": p.get("background_mode") or "birefnet",
            "clean_specks": bool(p.get("clean_specks", True)),
            "speck_ratio": float(p.get("speck_ratio", 0.02)),
        }
    else:
        payload |= {
            "num_inference_steps": int(p.get("steps") or 50),
            "guidance_scale": float(p.get("guidance") if p.get("guidance") is not None else 7.0),
            "faces": int(p.get("faces") or -1),
        }

    result = await worker.generate(payload)

    ctx.progress(0.97, t("speichert", "saving"))

    # Das freigestellte Bild als eigenes Asset ablegen: daran laesst sich
    # nachvollziehen, was tatsaechlich ins Mesh eingegangen ist.
    cutout_id = None
    cutout = result.get("cutout_path")
    if cutout and Path(cutout).exists():
        cutout_asset = db.create_asset(
            kind="image",
            filename=Path(cutout).name,
            job_id=job.id,
            prompt=t(f"Freistellung für {asset.filename}", f"Cutout for {asset.filename}"),
            model_id=entry["id"],
            meta={"cutout_for": asset.id, "background_mode": result.get("background_mode")},
        )
        cutout_id = cutout_asset.id

    mesh_asset = db.create_asset(
        kind="mesh",
        filename=out_name,
        job_id=job.id,
        prompt=asset.prompt or p.get("prompt", ""),
        model_id=entry["id"],
        meta={
            "source_asset": asset.id,
            "source_image": asset.filename,
            "vertices": result.get("vertices"),
            "faces": result.get("faces"),
            "seconds": result.get("seconds"),
            "seed": p.get("seed"),
            "model_name": _name(entry),
            "textured": bool(result.get("textured")),
            "texture_size": result.get("texture_size"),
            "resolution": result.get("resolution"),
            "specks_removed": result.get("specks_removed"),
            "background_mode": result.get("background_mode"),
            "cutout_asset": cutout_id,
            "front_projection": result.get("front_projection"),
        },
    )
    return [mesh_asset.id]


@register("download")
async def _download(job: Job, ctx: JobContext) -> list[str]:
    entry = job.params["entry"]
    clean = bool(job.params.get("clean"))
    ctx.progress(0.0, t(f"lade {_name(entry)}", f"downloading {_name(entry)}"))
    await asyncio.to_thread(registry.download, entry, ctx.progress, clean, ctx.should_stop)
    # ComfyUI cached die Modellliste -- nach dem Download neu einlesen lassen.
    if await comfy.is_running():
        await comfy.list_checkpoints()
    return []

