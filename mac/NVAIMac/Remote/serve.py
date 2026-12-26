"""Startet NVAI-opens Rechenprogramm auf einem gemieteten Linux-Server mit NVIDIA-Karte (NVAI-open für Mac, seit 1.12.0).

Ein Mac rechnet die großen Modelle für NVIDIA-Karten nicht selbst. Wählt man in NVAI-open für Mac eine Remote-GPU, legt die App
auf dem Server neben ComfyUI (derselbe Ordner ~/nvai-remote wie bei der Windows-Fassung) den Python-Teil von NVAI-open ab,
unverändert aus server/nvai, und startet ihn mit dieser Datei. Er baut die Arbeitsabläufe für ComfyUI, rechnet Aufträge der
Reihe nach und legt die Ergebnisse ab. Die App spricht durch ihre SSH-Verbindung mit ihm, holt das Ergebnis und räumt ab.

Was diese Datei dazutut:
- Er lauscht nur auf 127.0.0.1 und antwortet nur mit dem Schlüssel, den die App bei jedem Start neu ablegt.
- /mac/…: Eingaben unter ihrer eigenen ID ablegen (Assets, Studio-Projekte), vorab fragen, welche Dateien ein Auftrag
  braucht (es geht nur das hinüber), Ergebnisse als ProRes holen, alles wieder löschen.
- ComfyUI trägt sich in comfy.pid und comfy.port ein, wie es die Windows-Fassung macht: Beide erkennen das ComfyUI der
  anderen, und keine beendet eins, das gerade rechnet.
- Fragt niemand mehr und rechnet nichts, gibt er nach IDLE_S die Karte frei und beendet sich.

Aufruf: python serve.py --port 8230 --comfy-port 8188 [--base ~/nvai-remote]
"""
import argparse
import asyncio
import contextlib
import contextvars
import hmac
import json
import os
import shutil
import signal
import sys
import time
from pathlib import Path
from typing import Any

IDLE_S = 15 * 60       # ohne Anfrage und ohne Auftrag: Karte frei, Programm beendet
KEEP_S = 48 * 3600     # fertige Ergebnisse, die der Mac noch nicht geholt hat, warten so lange
FAST_DISK_GB = 60      # wie in der Windows-Fassung (remote_setup.start): darunter lädt ComfyUI mit --fast-disk
CHUNK = 1 << 20


def environment(base: Path, port: int, comfy_port: int) -> None:
    """Pfade und Ports, bevor nvai geladen wird (nvai/config.py liest sie beim Import)."""
    app = base / "app"
    data = app / "daten"
    data.mkdir(parents=True, exist_ok=True)
    for key in [k for k in os.environ if k.startswith("NVAI_") and k != "NVAI_SIMULATE_GPU"]:
        del os.environ[key]
    os.environ.update(NVAI_DATA_DIR=str(data), NVAI_COMFY_ROOT=str(base / "ComfyUI"), NVAI_MODEL_DIR=str(base / "models"),
                      NVAI_HOST="127.0.0.1", NVAI_PORT=str(port), NVAI_COMFY_URL=f"http://127.0.0.1:{comfy_port}",
                      NVAI_COMFY_TEXT_URL=f"http://127.0.0.1:{comfy_port + 1}", PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1",
                      # Sprache, 3D und Entwürfe rechnen hier nie: Anschlüsse, auf denen nichts läuft, statt der üblichen
                      # Nummern, unter denen ein anderes Programm antworten könnte
                      NVAI_TRIPOSG_URL="http://127.0.0.1:9", NVAI_TRELLIS2_URL="http://127.0.0.1:9", NVAI_QWEN3TTS_PORT="9",
                      NVAI_JEVERATION_PORT="9", NVAI_CHATTERBOX_PORT="9")
    sys.path.insert(0, str(app / "server"))
    # ComfyUIs venv liegt neben ComfyUI; nvai sucht es darin
    link = base / "ComfyUI" / ".venv"
    if os.name == "posix" and not link.exists():
        with contextlib.suppress(OSError):
            link.unlink(missing_ok=True)
            link.symlink_to(Path("..") / "venv")
    ram = _ram_gb()
    (data / "comfy_start.json").write_text(json.dumps({"args": ["--fast-disk"] if ram and ram < FAST_DISK_GB else []}), encoding="utf-8")


def _ram_gb() -> int | None:
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal"):
                return int(int(line.split()[1]) / 1048576)
    except (OSError, ValueError, IndexError):
        pass
    return None


# ------------------------------------------------------------ ein ComfyUI, das schon läuft

def _ours(base: Path) -> tuple[int, int] | None:
    """Prozess und Anschluss des ComfyUI aus ~/nvai-remote, wenn es läuft (von der Windows-Fassung oder einem früheren Lauf)."""
    try:
        pid = int((base / "comfy.pid").read_text().strip())
        port = int((base / "comfy.port").read_text().strip())
        if b"nvai-remote" not in Path(f"/proc/{pid}/cmdline").read_bytes():
            return None
        return pid, port
    except (OSError, ValueError):
        return None


def computing(port: int) -> bool:
    """Rechnet oder wartet dort gerade ein Auftrag?"""
    import httpx
    try:
        q = httpx.get(f"http://127.0.0.1:{port}/api/queue", timeout=8).json()
    except (httpx.HTTPError, ValueError):
        return False
    return bool(q.get("queue_running") or q.get("queue_pending"))


def take_over(base: Path) -> bool:
    """Ein ruhendes ComfyUI beenden, damit unseres frisch startet. False, wenn es gerade rechnet: Dann gehört die Karte dem
    anderen Rechner."""
    now = _ours(base)
    if now is None:
        return True
    pid, port = now
    if computing(port):
        return False
    with contextlib.suppress(OSError):
        os.kill(pid, signal.SIGTERM)
        for _ in range(20):
            time.sleep(0.5)
            os.kill(pid, 0)
        os.kill(pid, getattr(signal, "SIGKILL", signal.SIGTERM))
    for name in ("comfy.pid", "comfy.port"):
        (base / name).unlink(missing_ok=True)
    return True


# ------------------------------------------------------------ Zugang

class Gate:
    """Nur Anfragen mit dem Schlüssel der App. Merkt sich, wann zuletzt jemand gefragt hat."""

    def __init__(self, app: Any, key: str) -> None:
        self.app, self.key, self.seen = app, key.encode(), time.monotonic()

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] in ("http", "websocket"):
            given = dict(scope.get("headers") or []).get(b"x-nvai-mac", b"")
            if not hmac.compare_digest(given, self.key):
                if scope["type"] == "http":
                    await send({"type": "http.response.start", "status": 401, "headers": [(b"content-type", b"text/plain")]})
                    await send({"type": "http.response.body", "body": b"key"})
                else:
                    await send({"type": "websocket.close", "code": 4401})
                return
            self.seen = time.monotonic()
        await self.app(scope, receive, send)


# ------------------------------------------------------------ /mac/…

_capture: contextvars.ContextVar[list[tuple[str, dict[str, Any]]] | None] = contextvars.ContextVar("nvai_capture", default=None)
_wants: contextvars.ContextVar[set[str] | None] = contextvars.ContextVar("nvai_wants", default=None)


def routes(base: Path, gate_box: dict[str, Any], signature: str) -> Any:
    from fastapi import APIRouter, HTTPException, Request
    from fastapi.responses import FileResponse
    from nvai import __version__, comfy, config, db, resume, studio

    r = APIRouter(prefix="/mac")

    def _inside(name: str) -> Path:
        path = db.asset_file(name)
        if path is None or path == config.ASSET_DIR:
            raise HTTPException(400, f"path: {name}")
        return path

    async def _write(request: Request, path: Path) -> int:
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(path.name + ".part")
        size = 0
        try:
            with part.open("wb") as fh:
                async for chunk in request.stream():
                    size += len(chunk)
                    await asyncio.to_thread(fh.write, chunk) if len(chunk) >= CHUNK else fh.write(chunk)
            part.replace(path)
        finally:
            part.unlink(missing_ok=True)
        return size

    @r.get("/stand")
    async def stand() -> dict[str, Any]:
        """Lebenszeichen und Überblick: Fassung, Aufträge, ob ComfyUI läuft."""
        active = db.list_jobs(limit=1000, active=True)
        return {"signature": signature, "version": __version__, "comfyui": await comfy.main().is_running(),
                "running": sum(j.status == "running" for j in active), "queued": sum(j.status == "queued" for j in active),
                "pid": os.getpid()}

    @r.get("/files")
    def files() -> dict[str, int]:
        """Alle abgelegten Dateien mit Größe: Was schon da ist, schickt der Mac nicht noch einmal."""
        root = config.ASSET_DIR
        return {p.relative_to(root).as_posix(): p.stat().st_size for p in root.rglob("*") if p.is_file() and not p.name.endswith(".part")}

    @r.put("/files/{name:path}")
    async def put_file(name: str, request: Request) -> dict[str, int]:
        return {"size": await _write(request, _inside(name))}

    @r.put("/rows")
    async def put_rows(request: Request) -> dict[str, int]:
        """Einträge des Mac-Verlaufs unter ihrer eigenen ID, ohne die Dateien: [{id, kind, filename, prompt, model_id, meta,
        created_at}]. Projekte und Aufträge verweisen auf diese IDs."""
        rows = await request.json()
        for a in rows:
            _inside(a["filename"])
            await asyncio.to_thread(db.insert_asset, a["id"], a["kind"], a["filename"], a.get("prompt") or "", a.get("model_id") or "",
                                    a.get("meta") or {}, float(a.get("created_at") or time.time()))
        return {"rows": len(rows)}

    @r.put("/projects/{pid}")
    async def put_project(pid: str, request: Request) -> dict[str, str]:
        p = await request.json()
        if p.get("id") != pid:
            raise HTTPException(400, "id")
        with studio._lock:
            studio._save(p)
        return {"id": pid}

    @r.post("/needs")
    async def needs(request: Request) -> dict[str, Any]:
        """Probelauf eines Aufrufs ({"path", "body"}): Was schickte er ab, und welche Assets braucht das? Es wird nichts
        eingereiht. Der Mac legt danach genau diese Dateien ab und stellt die Anfrage wirklich."""
        import httpx
        want = await request.json()
        got: list[tuple[str, dict[str, Any]]] = []
        extra: set[str] = set()
        t1, t2 = _capture.set(got), _wants.set(extra)
        try:
            transport = httpx.ASGITransport(app=gate_box["inner"], client=("127.0.0.1", 1), raise_app_exceptions=False)
            async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1", timeout=120,
                                         headers={"accept-language": request.headers.get("accept-language", "en")}) as c:
                x = await c.request(want.get("method") or "POST", want["path"], json=want.get("body"))
        finally:
            _capture.reset(t1)
            _wants.reset(t2)
        ids = extra | {i for _, p in got for _, i in db.input_ids(p)}
        out = []
        for i in sorted(ids):
            a = db.get_asset(i)
            if a is not None:
                out.append({"id": i, "filename": a.filename, "extra": _extra_files(a.meta or {})})
        return {"status": x.status_code, "answer": x.json() if "json" in x.headers.get("content-type", "") else x.text,
                "requests": [{"kind": k, "params": p} for k, p in got], "assets": out}

    @r.post("/wipe")
    async def wipe(request: Request) -> dict[str, int]:
        """Alles löschen, was von der Arbeit des Nutzers hier liegt: Dateien, Einträge, Projekte, Prompts. Behalten wird nur, was
        `keep` (Assets) und `keep_jobs` nennen, weil weitere Aufträge es brauchen, und was gerade rechnet."""
        body = await request.json()
        return await asyncio.to_thread(_wipe, set(body.get("keep") or []), set(body.get("keep_jobs") or []), set(body.get("keep_projects") or []))

    def _wipe(keep: set[str], keep_jobs: set[str], keep_projects: set[str]) -> dict[str, int]:
        active = db.list_jobs(limit=10000, active=True)
        keep_jobs |= {j.id for j in active}
        for jid in keep_jobs:
            job = db.get_job(jid)
            if job is not None:
                keep |= {i for _, i in db.input_ids(job.params)} | set(job.asset_ids or [])
        names: set[str] = set()
        gone_assets = gone_jobs = 0
        with db._lock:
            for a in [db._row_to_asset(x) for x in db._c().execute("SELECT * FROM assets").fetchall()]:
                if a.id in keep or a.job_id in keep_jobs:
                    names |= {a.filename, *_extra_files(a.meta or {})}
                else:
                    db._c().execute("DELETE FROM assets WHERE id = ?", (a.id,))
                    gone_assets += 1
            for row in db._c().execute("SELECT id, kind, status FROM jobs").fetchall():
                if row["id"] not in keep_jobs and row["status"] not in ("queued", "running"):
                    db._c().execute("DELETE FROM jobs WHERE id = ?", (row["id"],))
                    gone_jobs += 1
            db._c().commit()
            with contextlib.suppress(Exception):
                db._c().execute("VACUUM")  # gelöschte Prompts bleiben sonst im freien Bereich der Datenbank lesbar
        busy = bool(active)
        for p in sorted(config.ASSET_DIR.rglob("*"), reverse=True):
            if p.is_dir():
                with contextlib.suppress(OSError):
                    p.rmdir()
            elif p.relative_to(config.ASSET_DIR).as_posix() not in names and not (busy and time.time() - p.stat().st_mtime < 120):
                p.unlink(missing_ok=True)
        for p in (config.DATA_DIR / "studio").glob("*.json"):
            if p.stem not in keep_projects:
                p.unlink(missing_ok=True)
        for folder in (resume.job_dir("x").parent, config.DATA_DIR / "face_pass"):  # beide je Auftrag, der zweite mit dem Gesicht aus dem Clip
            for p in folder.glob("*"):
                if p.name not in keep_jobs:
                    shutil.rmtree(p, ignore_errors=True)
        if not busy:
            for p in config.DATA_DIR.glob("nvai_*_*"):  # Arbeitsordner eines Laufs, den es abgewürgt hat
                if p.is_dir():
                    shutil.rmtree(p, ignore_errors=True)
            for sub in ("tmp", "uploads"):
                for p in (config.DATA_DIR / sub).glob("*"):
                    shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)
            for sub in ("input", "output", "temp"):
                for p in (config.COMFY_ROOT / sub).glob("*"):
                    shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)
        return {"assets": gone_assets, "jobs": gone_jobs, "left": sum(1 for p in config.ASSET_DIR.rglob("*") if p.is_file())}

    @r.get("/prores/{asset_id}")
    async def prores(asset_id: str) -> FileResponse:
        """Die verlustfreie Kopie eines Clips (FFV1) als ProRes 422 HQ mit seinem Ton: Das liest macOS, und es ist kleiner."""
        a = db.get_asset(asset_id)
        name = (a.meta or {}).get("master") if a is not None else None
        src = config.ASSET_DIR / name if name else None
        if src is None or not src.is_file():
            raise HTTPException(404, "master")
        dst = src.with_name(src.stem + "_prores.mov")
        if not dst.is_file():
            part = dst.with_suffix(".part.mov")
            proc = await asyncio.create_subprocess_exec(str(comfy.comfy_python()), "-I", str(Path(__file__).with_name("prores.py")), str(src), str(part),
                                                        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
            text, _ = await proc.communicate()
            if proc.returncode or not part.is_file():
                part.unlink(missing_ok=True)
                raise HTTPException(500, text.decode("utf-8", "replace")[-600:])
            part.replace(dst)
        return FileResponse(dst, media_type="video/quicktime")

    @r.post("/rest")
    async def rest() -> dict[str, bool]:
        """Karte freigeben und beenden (die App schließt, der Nutzer rechnet wieder auf dem Mac)."""
        gate_box["stop"]()
        return {"ok": True}

    return r


def _extra_files(meta: dict[str, Any]) -> list[str]:
    """Dateien, die außer der eigentlichen zu einem Asset gehören (verlustfreie Kopie, Latent des Entwurfs …)."""
    from nvai import db
    return [str(meta[k]) for k in db.FILE_KEYS if isinstance(meta.get(k), str) and meta.get(k)]


# ------------------------------------------------------------ Anpassungen an nvai

def adapt(base: Path) -> None:
    """ComfyUI trägt sich ein wie bei der Windows-Fassung; ein Probelauf (/mac/needs) reiht nichts ein."""
    from nvai import comfy, db, face_fix, jobs, studio
    from nvai.schemas import Job

    start = comfy.Backend.start

    def noted(self: Any) -> Any:
        before, proc = self._proc, start(self)
        if proc is not before and self.key == "main":
            (base / "comfy.pid").write_text(str(proc.pid))
            (base / "comfy.port").write_text(str(self.port))
        return proc

    comfy.Backend.start = noted

    submit = jobs.submit

    async def maybe(kind: str, params: dict[str, Any]) -> Any:
        got = _capture.get()
        if got is None:
            return await submit(kind, params)
        jobs.check_model(params)
        got.append((kind, params))
        return Job(id=db.new_id("job"), kind=kind, status="queued", progress=0.0, stage="", params=params, asset_ids=[], error=None,
                   created_at=time.time(), started_at=None, finished_at=None)

    jobs.submit = maybe

    # Was beim Bauen einer Anfrage schon aus einer Datei entsteht (letztes Bild eines Clips, Ausschnitt des Songs): im
    # Probelauf nur vormerken, welche Datei es braucht
    last_frame, excerpt = studio._last_frame_asset, studio._song_excerpt

    def last_frame_later(asset_id: str, *args: Any, **kwargs: Any) -> str:
        wants = _wants.get()
        if wants is None:
            return last_frame(asset_id, *args, **kwargs)
        wants.add(asset_id)
        return asset_id

    def excerpt_later(p: dict[str, Any], s: dict[str, Any], at: int, seconds: float) -> str:
        wants = _wants.get()
        song = studio._song_at(p, s["start"]) if wants is not None else None
        if wants is None or song is None:
            return excerpt(p, s, at, seconds)
        source = song["asset_id"]
        if (s.get("params") or {}).get("song_sync") == "backing":
            from nvai import music_video
            source = music_video.backing_of(source) or source
        wants.add(source)
        return source

    studio._last_frame_asset, studio._song_excerpt = last_frame_later, excerpt_later

    # „Gleicher Ort“: Das Bild, mit dem die Szene davor endet, hat der Mac schon aus ihrem Clip geholt
    last_shown = studio._last_shown
    studio._last_shown = lambda p, s: s.get("last_still") or last_shown(p, s)

    # Bild einer gezeichneten Charakterkarte: Sein Auftrag lief vielleicht auf dem Mac, dann steht die Angabe am Bild selbst
    is_drawn = face_fix.is_drawn

    def drawn(asset: Any) -> bool:
        cast = (asset.meta or {}).get("cast") if asset is not None else None
        return is_drawn(asset) or bool(isinstance(cast, dict) and cast.get("drawn"))

    face_fix.is_drawn = drawn


# ------------------------------------------------------------ Start

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=str(Path(__file__).resolve().parent.parent))
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--comfy-port", type=int, required=True)
    ap.add_argument("--idle", type=float, default=IDLE_S)
    a = ap.parse_args()
    base = Path(a.base).resolve()
    key = (base / "app" / "schluessel").read_text().strip()
    if len(key) < 24:
        print("state=key", flush=True)
        return 2
    environment(base, a.port, a.comfy_port)
    if not take_over(base):
        print("state=busy", flush=True)
        return 3

    import logging

    import uvicorn
    from nvai import comfy, db
    from nvai import main as nvai_main

    for name in ("httpx", "httpcore", "mcp"):
        logging.getLogger(name).setLevel(logging.WARNING)
    adapt(base)
    signature = ""
    with contextlib.suppress(OSError):
        signature = (base / "app" / "signature").read_text().strip()
    box: dict[str, Any] = {"inner": nvai_main.app}
    nvai_main.app.include_router(routes(base, box, signature))
    gate = Gate(nvai_main.app, key)
    server = uvicorn.Server(uvicorn.Config(gate, host="127.0.0.1", port=a.port, log_level="warning", access_log=False, timeout_keep_alive=75))

    def stop() -> None:
        server.should_exit = True

    box["stop"] = stop

    async def watch() -> None:
        freed = False
        while not server.should_exit:
            await asyncio.sleep(min(20.0, a.idle / 3))
            idle = time.monotonic() - gate.seen
            if idle < a.idle or db.list_jobs(limit=1, active=True):
                freed = False
                continue
            waiting = [j for j in db.list_jobs(limit=50) if j.kind != "download" and j.status == "done"]
            if waiting and idle < KEEP_S:
                if not freed:  # der Mac schläft vielleicht: Ergebnis behalten, Karte freigeben
                    await comfy.main().free_memory()
                    freed = True
                continue
            stop()

    async def run() -> None:
        task = asyncio.create_task(watch())
        try:
            await server.serve()
        finally:
            task.cancel()

    pid = base / "app" / "programm.pid"
    pid.write_text(str(os.getpid()))
    (base / "app" / "programm.port").write_text(str(a.port))
    print(f"state=start pid={os.getpid()} port={a.port}", flush=True)
    try:
        asyncio.run(run())
    finally:
        with contextlib.suppress(OSError):
            if pid.read_text().strip() == str(os.getpid()):
                pid.unlink()
                (base / "app" / "programm.port").unlink(missing_ok=True)
            if _ours(base) is None:
                for name in ("comfy.pid", "comfy.port"):
                    (base / name).unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
