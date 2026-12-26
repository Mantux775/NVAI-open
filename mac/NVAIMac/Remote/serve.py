"""Startet NVAI-opens Rechenprogramm auf einem gemieteten Linux-Server mit NVIDIA-Karte (NVAI-open für Mac, seit 1.12.0).

Ein Mac rechnet die großen Modelle für NVIDIA-Karten nicht selbst. Wählt man in NVAI-open für Mac eine Remote-GPU, legt die App
auf dem Server neben ComfyUI (derselbe Ordner ~/nvai-remote wie bei der Windows-Fassung) den Python-Teil von NVAI-open ab,
unverändert aus server/nvai, und startet ihn mit dieser Datei. Er baut die Arbeitsabläufe für ComfyUI, rechnet Aufträge der
Reihe nach und legt die Ergebnisse ab. Die App spricht durch ihre SSH-Verbindung mit ihm, holt das Ergebnis und räumt ab.

Was diese Datei dazutut:
- Er lauscht nur auf 127.0.0.1 und antwortet nur mit dem Schlüssel, den die App bei jedem Start neu ablegt.
- /mac/…: Eingaben unter ihrer eigenen ID ablegen (Assets, Studio-Projekte), vorab fragen, welche Dateien ein Auftrag
  braucht (es geht nur das hinüber), Ergebnisse als ProRes holen, alles wieder löschen.
- Mehrere Rechner können sich den Server teilen. Ein zweiter Mac benutzt dasselbe Programm, ein PC mit Windows nur ComfyUI. Wer
  dort ein ComfyUI startet, trägt es in comfy.pid, comfy.port und comfy.owner (eine zufällige Kennung) ein. Ein ComfyUI, in dem
  ein Lauf eines anderen steht, beendet niemand; der eigene Auftrag wartet so lange. Aufgeräumt wird nur, was von hier stammt.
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
import re
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

IDLE_S = 15 * 60       # ohne Anfrage und ohne Auftrag: Karte frei, Programm beendet
KEEP_S = 48 * 3600     # fertige Ergebnisse, die der Mac noch nicht geholt hat, warten so lange
FAST_DISK_GB = 60      # wie in der Windows-Fassung (remote_setup.start): darunter lädt ComfyUI mit --fast-disk
OTHERS_S = 2 * 3600    # so lange wartet ein Auftrag höchstens, bis ein anderer Rechner dort fertig ist
SILENT_S = 120         # ein ComfyUI lebt, antwortet aber nicht: So lange kann es gerade starten oder ein großes Modell laden
PAUSE_S = 20           # erst nach so viel Ruhe gilt ein fremdes als frei: Zwischen zwei Aufträgen legt der andere den nächsten hinüber
SERIES_S = 10 * 60     # rechnete der andere vor so kurzer Zeit noch im ComfyUI von hier, bleibt es für ihn an
OLD_S = 12 * 3600      # was in ComfyUIs Ordnern so lange liegt, holt niemand mehr ab
MARKS = ("comfy.pid", "comfy.port", "comfy.owner")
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


# ------------------------------------------------------------ andere Rechner am selben Server

_own: set[str] = set()  # Nummern aller Läufe, die von hier an ComfyUI gingen; alle übrigen gehören jemand anderem
_seen: dict[str, set[str]] = {"input": set(), "output": set()}  # eigene Eingaben und Anfänge eigener Ergebnisse
_job: contextvars.ContextVar[str | None] = contextvars.ContextVar("nvai_job", default=None)
_who: contextvars.ContextVar[str] = contextvars.ContextVar("nvai_who", default="")  # Kennung des Macs, der gerade fragt
_behind: contextvars.ContextVar[bool] = contextvars.ContextVar("nvai_behind", default=False)  # vor dem Lauf steht der eines anderen


def _ours(base: Path) -> tuple[int, int] | None:
    """Prozess und Anschluss des ComfyUI aus ~/nvai-remote, wenn es läuft (dieses, das eines anderen Rechners oder eins von früher)."""
    try:
        pid = int((base / "comfy.pid").read_text().strip())
        port = int((base / "comfy.port").read_text().strip())
        if b"nvai-remote" not in Path(f"/proc/{pid}/cmdline").read_bytes():
            return None
        return pid, port
    except (OSError, ValueError):
        return None


def _runs(port: int) -> dict[str, list[str]] | None:
    """Nummern der Läufe, die ComfyUI dort rechnet („running“) und einreiht („pending“); None: Es antwortet nicht. Was ein anderer
    rechnet, geht dieses Programm nichts an, es sieht nur die Nummern an."""
    import httpx
    try:
        q = httpx.get(f"http://127.0.0.1:{port}/api/queue", timeout=5, trust_env=False).json()
        return {k: [str(x[1]) for x in q.get(f"queue_{k}") or []] for k in ("running", "pending")}
    except (httpx.HTTPError, ValueError, LookupError, TypeError, AttributeError):
        return None


def _in_series(port: int) -> bool:
    """Endete dort eben noch ein Lauf eines anderen Rechners? Dann legt er vielleicht gerade den nächsten hinüber."""
    import httpx
    try:
        h = httpx.get(f"http://127.0.0.1:{port}/api/history", params={"max_items": 12}, timeout=5, trust_env=False).json()
        ends = [m[1]["timestamp"] / 1000 for i, x in h.items() if i not in _own
                for m in (x.get("status") or {}).get("messages") or [] if "timestamp" in m[1]]
    except (httpx.HTTPError, ValueError, LookupError, TypeError, AttributeError):
        return False
    return bool(ends) and time.time() - max(ends) < SERIES_S


def others(base: Path) -> int | None:
    """Läufe eines anderen Rechners im ComfyUI aus ~/nvai-remote. None: Es lebt, antwortet aber nicht."""
    now = _ours(base)
    runs = _runs(now[1]) if now else {}
    return None if runs is None else sum(x not in _own for ids in runs.values() for x in ids)


def quiet(base: Path) -> int | None:
    """Sekunden seit der letzten Zeile im Protokoll von ComfyUI: So lange hat dort niemand gerechnet."""
    try:
        return max(0, int(time.time() - (base / "comfy.log").stat().st_mtime))
    except OSError:
        return None


class Others:
    """Rechnet dort gerade ein anderer Rechner? Ein ComfyUI, das lebt und schweigt, lädt vielleicht ein großes Modell für ihn; erst nach
    SILENT_S gilt es als hängen geblieben. Benutzt niemand sonst den Server, zählt Schweigen nicht."""

    def __init__(self, base: Path) -> None:
        self.base, self.silent = base, 0.0

    def busy(self) -> bool:
        n = others(self.base)
        if n is not None or not shared(self.base):
            self.silent = 0.0
            return bool(n)
        self.silent = self.silent or time.monotonic()
        return time.monotonic() - self.silent < SILENT_S


def take_over(base: Path, who: Others) -> bool:
    """Platz für das eigene ComfyUI machen: Ein ruhendes beenden, zwei passen nicht in den Grafikspeicher. False, solange dort ein
    anderer Rechner rechnet oder eben noch gerechnet hat."""
    now = _ours(base)
    if now is not None:
        rest = quiet(base)
        if who.busy() or (not who.silent and rest is not None and rest < PAUSE_S and shared(base)):
            return False
        with contextlib.suppress(OSError):
            os.kill(now[0], signal.SIGTERM)
            for _ in range(20):
                time.sleep(0.5)
                os.kill(now[0], 0)
            os.kill(now[0], getattr(signal, "SIGKILL", signal.SIGTERM))
    for name in MARKS:
        (base / name).unlink(missing_ok=True)
    return True


def shared(base: Path) -> bool:
    """Benutzt noch ein anderer Rechner den Server mit NVAI-open? Jeder trägt seinen Schlüssel als „nvai-open“ ein."""
    try:
        keys = (base.parent / ".ssh" / "authorized_keys").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return False
    return sum(" nvai-open" in line for line in keys) > 1


def _name(base: Path) -> str:
    """Zufällige Kennung dieses Programms. Sie steht neben ComfyUI, damit ein zweites NVAI-open weiß, dass es nicht seins ist."""
    f = base / "app" / "kennung"
    with contextlib.suppress(OSError):
        if len(name := f.read_text().strip()) >= 16:
            return name
    name = secrets.token_hex(16)
    f.write_text(name)
    return name


class Makers:
    """Von welchem Mac ein Auftrag, ein Eintrag oder ein Projekt stammt. Zwei Macs benutzen dasselbe Programm; jeder schickt seine Kennung
    mit und räumt nur seins weg: Das Ergebnis des anderen wartet, bis er es holt, höchstens KEEP_S."""

    def __init__(self, file: Path) -> None:
        self.file, self.lock = file, threading.Lock()
        try:
            self.all: dict[str, list[Any]] = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.all = {}

    def note(self, ids: Any) -> None:
        now = time.time()
        with self.lock:
            self.all = {k: v for k, v in self.all.items() if now - v[1] < KEEP_S} | {i: [_who.get(), now] for i in ids}
            self.file.write_text(json.dumps(self.all), encoding="utf-8")

    def of(self, one: str) -> str:
        return (self.all.get(one) or [""])[0]

    def theirs(self) -> set[str]:
        """Alles, was ein anderer Mac als der fragende hier noch braucht"""
        me, now = _who.get(), time.time()
        with self.lock:
            return {k for k, (who, at) in self.all.items() if who != me and now - at < KEEP_S}


def busy_text() -> str:
    from nvai.i18n import t
    return t("Auf dem Server rechnet gerade ein anderes NVAI-open. Bitte warte, bis es fertig ist.",
             "Another NVAI-open is computing on the server right now. Please wait until it is done.")


def waits_text() -> str:
    from nvai.i18n import t
    return t("wartet: Auf dem Server rechnet gerade ein anderes NVAI-open", "waiting: another NVAI-open is computing on the server")


def _stage(text: str, begins: bool = False) -> None:
    """Stufe des Auftrags, in dem wir gerade stecken; die App liest sie dort ab. begins: Er rechnet erst jetzt, das Warten zählt nicht
    als Rechenzeit (daraus lernt die App ihre Schätzungen)."""
    from nvai import db
    if job := _job.get():
        db.update_job(job, stage=text, **({"started_at": time.time()} if begins else {}))


async def _patiently(free: Any) -> None:
    """Warten, bis `free` wahr wird, weil ein anderer Rechner fertig ist. Eine Frage ohne Auftrag („Prompt ausbauen“) wartet nicht."""
    from fastapi import HTTPException
    from nvai.i18n import t
    end, waited = time.monotonic() + OTHERS_S, False
    while not await asyncio.to_thread(free):
        if _job.get() is None:
            raise HTTPException(409, busy_text())
        if time.monotonic() > end:
            raise RuntimeError(busy_text())
        _stage(waits_text())
        waited = True
        await asyncio.sleep(3)
    if waited:
        _stage(t("startet", "starting"), begins=True)


# ------------------------------------------------------------ Zugang

class Gate:
    """Nur Anfragen mit dem Schlüssel der App. Merkt sich, wann zuletzt jemand gefragt hat."""

    def __init__(self, app: Any, key: str) -> None:
        self.app, self.key, self.seen = app, key.encode(), time.monotonic()

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] in ("http", "websocket"):
            head = dict(scope.get("headers") or [])
            if not hmac.compare_digest(head.get(b"x-nvai-mac", b""), self.key):
                if scope["type"] == "http":
                    await send({"type": "http.response.start", "status": 401, "headers": [(b"content-type", b"text/plain")]})
                    await send({"type": "http.response.body", "body": b"key"})
                else:
                    await send({"type": "websocket.close", "code": 4401})
                return
            _who.set(head.get(b"x-nvai-me", b"").decode("ascii", "replace")[:64])
            if scope.get("path") != "/mac/use":  # nachsehen, wer rechnet, ist keine Arbeit
                self.seen = time.monotonic()
        await self.app(scope, receive, send)


# ------------------------------------------------------------ /mac/…

_capture: contextvars.ContextVar[list[tuple[str, dict[str, Any]]] | None] = contextvars.ContextVar("nvai_capture", default=None)
_wants: contextvars.ContextVar[set[str] | None] = contextvars.ContextVar("nvai_wants", default=None)


def routes(base: Path, gate_box: dict[str, Any], signature: str, makers: Makers) -> Any:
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

    @r.get("/use")
    async def use() -> dict[str, Any]:
        """Wer rechnet hier sonst noch? others: Läufe anderer Rechner in ComfyUI und Aufträge eines zweiten Macs (None: ComfyUI antwortet
        nicht); jobs: nur diese Aufträge; quiet: Sekunden, seit dort zuletzt etwas rechnete."""
        theirs = makers.theirs()
        n, jobs = await asyncio.to_thread(others, base), sum(j.id in theirs for j in db.list_jobs(limit=1000, active=True))
        return {"others": jobs or None if n is None else n + jobs, "jobs": jobs, "quiet": quiet(base)}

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
        makers.note(a["id"] for a in rows)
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
        makers.note([pid])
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
        `keep` (Assets) und `keep_jobs` nennen, weil weitere Aufträge es brauchen, was gerade rechnet und was ein zweiter Mac
        noch nicht geholt hat."""
        body = await request.json()
        return await asyncio.to_thread(_wipe, set(body.get("keep") or []), set(body.get("keep_jobs") or []), set(body.get("keep_projects") or []))

    def _wipe(keep: set[str], keep_jobs: set[str], keep_projects: set[str]) -> dict[str, int]:
        active, theirs = db.list_jobs(limit=10000, active=True), makers.theirs()
        keep, keep_projects = keep | theirs, keep_projects | theirs
        keep_jobs |= {j.id for j in active} | theirs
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
            _wipe_comfyui()
        return {"assets": gone_assets, "jobs": gone_jobs, "left": sum(1 for p in config.ASSET_DIR.rglob("*") if p.is_file())}

    def _wipe_comfyui() -> None:
        """ComfyUIs eigene Ordner. Benutzt noch ein anderer Rechner den Server, geht nur, was von hier stammt und was seit zwölf Stunden
        liegt: Er holt vielleicht gerade sein Ergebnis ab, oder seine Eingaben warten auf ihren Lauf."""
        mine = {k: set(v) for k, v in _seen.items()}
        for v in _seen.values():
            v.clear()
        if not shared(base):
            for sub in ("input", "output", "temp"):
                for p in (config.COMFY_ROOT / sub).glob("*"):
                    shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)
            return
        for name in mine["input"]:
            (config.COMFY_ROOT / "input" / name).unlink(missing_ok=True)
        for start in mine["output"]:
            for p in (config.COMFY_ROOT / "output").glob(f"{start}*"):
                p.unlink(missing_ok=True)
        for sub in ("input", "output", "temp"):
            for p in (config.COMFY_ROOT / sub).rglob("*"):
                with contextlib.suppress(OSError):
                    if p.is_file() and time.time() - p.stat().st_mtime > OLD_S:
                        p.unlink()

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
        """Karte freigeben und beenden (die App schließt, der Server wird abgemeldet). Rechnet ein anderer Rechner im ComfyUI von hier, bleibt
        das für ihn an."""
        gate_box["stop"]()
        return {"ok": True}

    return r


def _extra_files(meta: dict[str, Any]) -> list[str]:
    """Dateien, die außer der eigentlichen zu einem Asset gehören (verlustfreie Kopie, Latent des Entwurfs …)."""
    from nvai import db
    return [str(meta[k]) for k in db.FILE_KEYS if isinstance(meta.get(k), str) and meta.get(k)]


# ------------------------------------------------------------ Anpassungen an nvai

def _considerate(base: Path, makers: Makers) -> None:
    """Rücksicht auf andere Rechner am selben Server: vor dem Start warten, bis sie fertig sind, nur eigene Läufe abbrechen, beim Beenden
    ihr Rechnen nicht mitreißen."""
    from nvai import comfy, config, db, jobs
    from nvai.i18n import t

    Backend = comfy.Backend
    start, stop, shutdown, ensure, began, free_memory = (
        Backend.start, Backend.stop, Backend.shutdown, Backend.ensure, Backend.began, Backend.free_memory)
    run_one, ready, execute, stage_input = jobs._run_one, jobs._ensure_backend, comfy._execute, comfy.stage_input
    # Ein gemeinsames Protokoll: Daran sieht auch die Windows-Fassung, wann hier zuletzt jemand gerechnet hat
    comfy.LOCAL.log_path = comfy.LOG_PATH = base / "comfy.log"
    name = _name(base)
    # Läufe eines Programms, das abgestürzt ist, sind eigene: Auf sie wartet hier niemand
    runs_file = base / "app" / "laeufe"
    with contextlib.suppress(OSError):
        _own.update(runs_file.read_text().split()[-200:])
        runs_file.write_text("".join(f"{x}\n" for x in _own))

    def running(b: Any) -> bool:
        return b._proc is not None and b._proc.poll() is None

    def noted(self: Any) -> Any:
        if self.key != "main" or running(self):
            return start(self)
        with contextlib.suppress(OSError):  # wächst sonst mit jedem Start
            old = self.log_path.read_bytes()
            if len(old) > 400_000:
                self.log_path.write_bytes(old[-400_000:])
        # Eigene Knoten legt nvai gleich auf den Stand des Programms. Ohne nodes.signature gleicht die Windows-Fassung ihre beim
        # nächsten Mal von selbst ab.
        there = config.COMFY_ROOT / "custom_nodes"
        there.mkdir(parents=True, exist_ok=True)
        for p in Path(comfy.__file__).with_name("comfy_nodes").glob("*.py"):
            if not (there / p.name).is_file() or (there / p.name).read_bytes() != p.read_bytes():
                (base / "nodes.signature").unlink(missing_ok=True)
        proc = start(self)
        for file, text in zip(MARKS, (proc.pid, self.port, name)):
            (base / file).write_text(str(text))
        return proc

    async def room() -> None:
        """Läuft das eigene ComfyUI noch nicht: erst das eines anderen Rechners abwarten, wenn es rechnet, und beenden, wenn es ruht."""
        if not running(comfy.LOCAL):
            who = Others(base)
            await _patiently(lambda: take_over(base, who))

    async def ensured(self: Any) -> None:
        if self.key == "main":
            await room()
        await ensure(self)

    async def prepared(ctx: Any) -> None:
        await room()
        await ready(ctx)

    def left(self: Any) -> None:
        """Ende des Programms. Rechnet im eigenen ComfyUI ein anderer Rechner, läuft es ohne dieses Programm weiter."""
        if self.key == "main" and running(self):
            n = others(base)
            if n or (n is None and shared(base)) or (n == 0 and _in_series(self.port)):
                self._proc = None
            else:
                _ending.append(self._proc)
        stop(self)

    async def restarted(self: Any, timeout: float = 20.0) -> None:
        """Neustart zwischen zwei Aufträgen (neue Knoten): erst, wenn der Lauf des anderen fertig ist."""
        if self.key != "main" or not running(self):
            return await shutdown(self, timeout)
        who = Others(base)
        await _patiently(lambda: not who.busy())
        proc = self._proc
        stop(self)
        try:
            await asyncio.to_thread(proc.wait, timeout)
        except subprocess.TimeoutExpired:
            proc.kill()

    async def only_own_memory(self: Any) -> None:
        if self.key != "main" or running(self):  # sonst träfe es das Modell eines anderen
            await free_memory(self)

    async def only_own(self: Any) -> bool:
        runs = list(self._runs)
        for i in runs:
            await comfy._drop_prompt(self.url, i)
        return bool(runs)

    def counted(self: Any, prompt_id: str) -> None:
        _own.add(prompt_id)
        with contextlib.suppress(OSError), runs_file.open("a") as fh:
            fh.write(f"{prompt_id}\n")
        began(self, prompt_id)

    async def named(job_id: str) -> None:
        _job.set(job_id)
        _who.set(makers.of(job_id))  # was er selbst noch einreiht, gehört demselben Mac
        await run_one(job_id)

    def staged(src: Path) -> str:
        file = stage_input(src)
        _seen["input"].add(file)
        return file

    async def queued(workflow: dict[str, Any], on_progress: Any, timeout: float, base_url: str, backend: Any = None) -> Any:
        """Steht in unserem ComfyUI noch der Lauf eines anderen vor diesem, sagt es der Auftrag, und die Zeit läuft erst danach."""
        for node in workflow.values():
            values = (node.get("inputs") or {}) if isinstance(node, dict) else {}
            if isinstance(p := values.get("filename_prefix"), str) and p:
                _seen["output"].add(p)
            _seen["input"] |= {f for v in values.values() if isinstance(v, str) and (f := v.removesuffix(" [input]"))
                               and re.fullmatch(r"[\w .()\[\]-]{1,200}\.\w{2,5}", f) and (config.COMFY_ROOT / "input" / f).is_file()}
        if not await asyncio.to_thread(others, base):
            return await execute(workflow, on_progress, timeout, base_url, backend)
        _stage(waits_text())
        mark = _behind.set(True)
        try:
            return await execute(workflow, on_progress, timeout, base_url, backend)
        finally:
            _behind.reset(mark)

    class Patient(comfy._Deadline):
        """Hinter dem Lauf eines anderen steht die eigene Zeit still, höchstens OTHERS_S. Mit der ersten Meldung des eigenen Laufs beginnt
        sie, und der Auftrag sagt es: dasselbe wie in der Windows-Fassung mit einer Remote-GPU."""

        def __init__(self, timeout: float, now: float, *more: float) -> None:
            super().__init__(timeout, now, *more)
            self.limit, self.behind = timeout, _behind.get()

        def alive(self, now: float) -> None:
            if self.behind:
                super().__init__(self.limit, now)
                self.behind = False
                _stage(t("startet", "starting"), begins=True)
            super().alive(now)

        def wait(self, now: float) -> float | None:
            if self.behind:
                return max(0.5, min(5.0, left)) if (left := self.start + OTHERS_S - now) > 0 else None
            return super().wait(now)

        def reason(self, now: float) -> str:
            if self.behind:
                return t("so lange rechnete dort ein anderes NVAI-open", "another NVAI-open was computing there all that time")
            return super().reason(now)

    Backend.start, Backend.stop, Backend.shutdown, Backend.ensure = noted, left, restarted, ensured
    Backend.interrupt, Backend.began, Backend.free_memory = only_own, counted, only_own_memory
    jobs._run_one, comfy._execute, comfy.stage_input, comfy._Deadline = named, queued, staged, Patient
    for m in [m for n, m in sys.modules.items() if n.startswith("nvai.")]:  # manche Module haben sie unter eigenem Namen
        if getattr(m, "_ensure_backend", None) is ready:
            m._ensure_backend = prepared


_ending: list[subprocess.Popen[Any]] = []  # eigenes ComfyUI, das gerade endet


def adapt(base: Path, makers: Makers) -> None:
    """Rücksicht auf andere Rechner; ein Probelauf (/mac/needs) reiht nichts ein."""
    from nvai import db, face_fix, jobs, studio
    from nvai.schemas import Job

    _considerate(base, makers)

    submit = jobs.submit

    async def maybe(kind: str, params: dict[str, Any]) -> Any:
        got = _capture.get()
        if got is None:
            job = await submit(kind, params)
            makers.note([job.id])
            if job.status == "queued" and any(j.id in makers.theirs() for j in db.list_jobs(limit=1000, active=True)):
                db.update_job(job.id, stage=waits_text())
            return job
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

    import logging

    import uvicorn
    from nvai import comfy, db
    from nvai import main as nvai_main

    for name in ("httpx", "httpcore", "mcp"):
        logging.getLogger(name).setLevel(logging.WARNING)
    makers = Makers(base / "app" / "daten" / "mac_wer.json")
    adapt(base, makers)
    signature = ""
    with contextlib.suppress(OSError):
        signature = (base / "app" / "signature").read_text().strip()
    box: dict[str, Any] = {"inner": nvai_main.app}
    nvai_main.app.include_router(routes(base, box, signature, makers))
    gate = Gate(nvai_main.app, key)
    server = uvicorn.Server(uvicorn.Config(gate, host="127.0.0.1", port=a.port, log_level="warning", access_log=False, timeout_keep_alive=75))

    def stop(*_: Any) -> None:
        server.should_exit = True

    box["stop"] = stop
    # app_stop.sh schickt SIGTERM, oft mitten ins Aufräumen. uvicorn gibt es nach dem Herunterfahren an die vorige Behandlung
    # weiter: Ohne eigene endete das Programm da sofort, ohne auf sein ComfyUI zu warten und mit dessen Vermerken.
    signal.signal(signal.SIGTERM, stop)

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
            for proc in _ending:  # kurz warten, bis es wirklich zu Ende ist
                try:
                    proc.wait(5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(5)
            if _ours(base) is None:
                for name in MARKS:
                    (base / name).unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
