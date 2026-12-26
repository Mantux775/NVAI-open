"""Remote-GPU mit einem Klick einrichten (seit 1.12.0): Programme, Modelle, Umschalten und ein Probebild, nacheinander.

Nach „Verbinden und prüfen“ kennt NVAI-open die Karte des Servers und schlägt je Vorhaben das Modell dafür vor (plan). begin()
arbeitet die Schritte im Hintergrund ab, auch wenn das Fenster zugeht. Was fertig ist, bleibt: Nach einem Fehler oder einem Neustart
von NVAI-open geht es dort weiter, wo es stehen blieb.
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from . import catalog, db, registry, remote
from .i18n import t

log = logging.getLogger("nvai.remote")

STEPS = ("program", "models", "switch", "test")
PROGRAM_GB = 7.0  # ComfyUI, PyTorch und Pakete, solange der Server noch nicht eingerichtet ist
SUGGESTED = ("start_images", "video")  # damit entsteht ein Clip mit Ton; der Rest ist zum Dazunehmen
TEST_PROMPT = ("A photograph of a small red lighthouse on a rocky coast at sunrise, calm sea, a few seagulls in the sky, soft golden light.")


class _Run:
    def __init__(self, server_id: str, models: list[str], test: bool) -> None:
        self.server_id, self.models, self.test = server_id, models, test
        self.steps = {s: {"id": s, "status": "waiting", "progress": 0.0, "text": "", "seconds": None} for s in STEPS}
        self.error: str | None = None
        self.job: str | None = None  # der Auftrag, auf den gerade gewartet wird
        self.asset: str | None = None
        self.test_s: float | None = None
        self.now: str | None = None
        self.since = time.monotonic()
        self.task: asyncio.Task[None] | None = None

    def step(self, name: str, text: str = "") -> None:
        self.close()
        self.now, self.since = name, time.monotonic()
        self.steps[name].update(status="running", progress=0.0, text=text)

    def say(self, frac: float, text: str) -> None:
        if self.now:
            self.steps[self.now].update(progress=round(max(0.0, min(1.0, frac)), 3), text=text)

    def close(self, status: str = "done") -> None:
        if self.now:
            self.steps[self.now].update(status=status, seconds=round(time.monotonic() - self.since))
            if status == "done":
                self.steps[self.now]["progress"] = 1.0
            self.now = None


_runs: dict[str, _Run] = {}


def running(server_id: str) -> bool:
    run = _runs.get(server_id)
    return bool(run and run.task and not run.task.done())


def public(server: dict[str, Any]) -> dict[str, Any] | None:
    """Stand für die Oberfläche. state: running, error, paused (angefangen, NVAI-open war zwischendurch aus), done; None = nie
    begonnen oder der Hinweis ist weggeklickt."""
    run, saved = _runs.get(server["id"]), server.get("auto")
    if run and (running(server["id"]) or run.error):
        return {"state": "error" if run.error else "running", "error": run.error, "models": run.models, "steps": list(run.steps.values())}
    if not saved:
        return None
    if saved.get("done"):
        asset = db.get_asset(saved["asset_id"]) if saved.get("asset_id") else None
        return {"state": "done", "models": saved["models"], "image": asset and (asset.thumb_url or asset.url), "seconds": saved.get("seconds"),
                "steps": list(run.steps.values()) if run else []}
    return {"state": "paused", "models": saved["models"], "steps": []}


# ------------------------------------------------------------ Vorschlag

def plan(server_id: str) -> dict[str, Any]:
    """Je Vorhaben das Modell für die Karte dieses Servers samt Alternativen (setup_assistant.plan), und was vorgewählt ist."""
    from . import remote_setup, setup_assistant
    server = remote.get(server_id)
    with remote.at(server_id):
        tasks = [x for x in setup_assistant.plan()["tasks"] if catalog.PURPOSE_KIND[x["task"]] not in registry.LOCAL_KINDS]
    room = (server.get("disk_free_gb") or 0) - (0 if remote_setup.ready(server) else PROGRAM_GB) - 1
    want, seen = [], set()
    for x in sorted(tasks, key=lambda x: SUGGESTED.index(x["task"]) if x["task"] in SUGGESTED else 99):
        m = x.get("model")
        if x["task"] not in SUGGESTED or not m:
            continue
        need = 0 if m["id"] in seen else m["missing_gb"]
        if need <= room:
            want.append(x["task"])
            seen.add(m["id"])
            room -= need
    return {"tasks": tasks, "suggested": want, "program_gb": 0 if remote_setup.ready(server) else PROGRAM_GB,
            "free_gb": server.get("disk_free_gb") or 0}


# ------------------------------------------------------------ Ablauf

def begin(server_id: str, models: list[str], test: bool = True) -> None:
    """Loslegen oder weitermachen. Läuft es schon, passiert nichts."""
    if running(server_id):
        return
    server = remote.get(server_id)
    ids = list(dict.fromkeys(m for m in models if (e := registry.get_entry(m)) and e.get("kind") not in registry.LOCAL_KINDS))
    run = _Run(server_id, ids, test)
    server["auto"] = {"models": ids, "test": test}
    remote.save()
    _runs[server_id] = run
    run.task = asyncio.create_task(_work(run), name="nvai-remote-auto")


async def cancel(server_id: str) -> None:
    """Anhalten (was fertig ist, bleibt auf dem Server) oder den Hinweis am Ende wegräumen."""
    from . import jobs
    run = _runs.pop(server_id, None)
    if run and run.task and not run.task.done():
        run.task.cancel()
        if run.job:
            await jobs.cancel_job(run.job)
    remote.get(server_id).pop("auto", None)
    remote.save()


async def _work(run: _Run) -> None:
    try:
        await _program(run)
        await _models(run)
        await _switch(run)
        await _test(run)
        run.close()
        server = remote.get(run.server_id)
        server["auto"] = {"models": run.models, "done": int(time.time()), "asset_id": run.asset, "seconds": run.test_s}
        remote.save()
    except asyncio.CancelledError:
        raise
    except Exception as exc:  # noqa: BLE001 - die Meldung gehört ins Fenster
        run.close("error")
        run.error = remote.scrub(str(exc) or type(exc).__name__, run.server_id)
        if not isinstance(exc, (remote.RemoteError, RuntimeError)):
            log.exception("Remote-GPU einrichten")
    finally:
        from . import jobs
        jobs.publish({"type": "remote.changed"})


async def _program(run: _Run) -> None:
    from . import remote_models, remote_provider, remote_setup
    run.step("program", t("verbindet", "connecting"))
    try:
        await remote.link(run.server_id).get()
    except remote.RemoteError as exc:
        if exc.code != "unreachable" or not await remote_provider.wake(run.server_id, run.say):
            raise
    if not remote_setup.ready(remote.get(run.server_id)):
        await remote_setup.install(run.server_id, run.say)
    await remote_models.refresh(run.server_id)


async def _wait(run: _Run, job_id: str, say: Any) -> Any:
    run.job = job_id
    try:
        while True:
            job = db.get_job(job_id)
            if job is None or job.status in ("done", "error", "cancelled"):
                break
            say(job.progress or 0.0, job.stage or "")
            await asyncio.sleep(1)
    finally:
        run.job = None
    if job is None or job.status == "cancelled":
        raise RuntimeError(t("Abgebrochen. „Weiter“ macht dort weiter, wo es stehen blieb.", "Cancelled. “Continue” goes on where it stopped."))
    if job.status == "error":
        raise RuntimeError(job.error or t("Unbekannter Fehler", "Unknown error"))
    return job


async def _models(run: _Run) -> None:
    from . import jobs
    run.step("models")
    entries = [registry.get_entry(m) for m in run.models]
    with remote.at(run.server_id):
        todo = [e for e in entries if e and not await asyncio.to_thread(registry.is_installed, e)]
        whole = sum(float(e.get("size_gb") or 1) for e in todo) or 1.0
        before = 0.0
        for i, entry in enumerate(todo):
            share, head = float(entry.get("size_gb") or 1), f"{i + 1}/{len(todo)} {registry.display_name(entry)}"
            waiting = next((j for j in db.list_jobs(limit=1000, kind="download", active=True) if j.status in ("queued", "running")
                            and j.params.get("server_id") == run.server_id and (j.params.get("entry") or {}).get("id") == entry["id"]), None)
            job = waiting or await jobs.submit("download", {"entry": entry, "name": registry.display_name(entry), "clean": False})
            await _wait(run, job.id, lambda f, s, before=before, share=share, head=head: run.say((before + share * f) / whole, f"{head} · {s}" if s else head))
            before += share


async def _switch(run: _Run) -> None:
    from . import jobs, remote_backend
    run.step("switch")
    if remote.chosen_id() == run.server_id:
        return
    while jobs.current_job_id():  # auf diesem PC rechnet noch etwas: nichts abbrechen
        run.say(0.0, t("wartet, bis der laufende Auftrag auf diesem PC fertig ist", "waiting until the running job on this PC is finished"))
        await asyncio.sleep(2)
    run.say(0.5, t("schaltet um", "switching over"))
    await remote_backend.activate(run.server_id)


async def _test(run: _Run) -> None:
    """Ein Bild rechnen; ohne Bildmodell nur prüfen, ob ComfyUI dort startet und antwortet."""
    from . import comfy, jobs, main, schemas
    run.step("test", t("ComfyUI startet auf dem Server", "ComfyUI is starting on the server"))
    model = await asyncio.to_thread(registry.best_model, "start_images") if run.test else None
    if model is None:
        await comfy.MAIN.ensure(run.say)
        return
    # Der Prompt ist schon vollständig; ohne Ausbau ist das Bild rund 20 s früher da
    job = await main.generate_image(schemas.GenerateImageRequest(prompt=TEST_PROMPT, model_id=model.id, width=1024, height=1024,
                                                                 upsample_prompt=False))
    done = await _wait(run, job.id, lambda f, s: run.say(f, s))
    run.asset = (done.asset_ids or [None])[0]
    if done.started_at and done.finished_at:
        run.test_s = round(done.finished_at - done.started_at, 1)
    log.info("Remote-GPU: Probebild in %s s", run.test_s)
    if jobs.current_job_id() == job.id:
        await asyncio.sleep(0.2)
