"""ComfyUI auf einer Remote-GPU einrichten, starten und beenden (seit 1.12.0, Gegenstück zu remote.py).

Alles liegt auf dem Server unter ~/nvai-remote und braucht keine Rechte dort: ein eigenes Python (uv), ComfyUI in derselben
Fassung wie auf diesem PC, PyTorch und alle Pakete nach fester Liste mit Prüfsummen (comfyui-linux.lock), dazu NVAI-opens
eigene Knoten. Ein vorhandenes ComfyUI des Anbieters bleibt unberührt. Das Einrichten läuft auf dem Server weiter, auch wenn
die Verbindung abreißt; NVAI-open liest nur den Stand. ComfyUI lauscht dort nur auf 127.0.0.1.
"""
from __future__ import annotations

import asyncio
import hashlib
import io
import json
import logging
import tarfile
import time
from pathlib import Path
from typing import Any, Callable

from . import config, remote
from .i18n import t

log = logging.getLogger("nvai.remote")

LOCK = Path(__file__).with_name("comfyui-linux.lock")
COMFY_VERSION = "0.46.0"
PYTHON = "3.12"
UV_VERSION = "0.11.19"
UV_SHA256 = "7035608168e106375b36d0c818d537a889c51a8625fe7f8f7cad5e62b947c368"
PORT = 8188  # ab hier der erste freie: Bringt der Anbieter selbst ein ComfyUI mit, sitzt es meist schon auf 8188
# Zusatzknoten, die NVAI-open auf diesem PC nachlädt oder mitbringt (nodepacks.py, build-setup.ps1): liegen sie hier, kommen
# sie mit auf den Server
PACKS = ("nvai_ltxv_iclora", "nvai_wepenerd_ripple", "nvai_longcat_avatar", "Comfyui-Kandinsky-T8", "Veda-on-ComfyUI")
STEPS = ("tools", "python", "comfyui", "packages", "nodes", "check")
# Anteil am Balken: gemessen am 25.12.2026, das Laden der Pakete (rund 4 GB) ist fast alles
_SHARE = {"tools": 0.02, "python": 0.04, "comfyui": 0.06, "packages": 0.1, "nodes": 0.92, "check": 0.94, "done": 1.0}
PACKAGES_MB = 6500  # so groß wird der Paketordner


def signature() -> str:
    """Was eingerichtet sein muss; ändert es sich mit einer neuen Fassung, richtet NVAI-open neu ein (nur die Unterschiede)."""
    return hashlib.sha256(f"{COMFY_VERSION}|{PYTHON}|{UV_VERSION}|".encode() + LOCK.read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:16]


def ready(server: dict[str, Any]) -> bool:
    return (server.get("setup") or {}).get("signature") == signature()


def _node_files() -> list[tuple[str, Path]]:
    files = [(p.name, p) for p in sorted(Path(__file__).with_name("comfy_nodes").glob("*.py"))]
    base = config.COMFY_ROOT / "custom_nodes"
    for pack in PACKS:
        folder = base / pack
        if folder.is_dir():
            files += [(f"{pack}/{p.relative_to(folder).as_posix()}", p) for p in sorted(folder.rglob("*"))
                      if p.is_file() and not {"__pycache__", ".git"} & set(p.parts)]
    return files


def nodes_signature() -> str:
    h = hashlib.sha256()
    for name, path in _node_files():
        h.update(name.encode() + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return h.hexdigest()[:16]


def _nodes_tar() -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz", compresslevel=6) as tar:
        for name, path in _node_files():
            data = path.read_bytes()
            info = tarfile.TarInfo(name)
            info.size, info.mode, info.mtime = len(data), 0o644, int(time.time())
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


# Lädt eine Datei mit dem, was der Server hat; schlanke Abbilder haben mal kein curl, mal kein wget
_GET = r'''
get() {
  if command -v curl >/dev/null 2>&1; then curl -fsSL --retry 4 --retry-delay 2 -o "$2" "$1"
  elif command -v wget >/dev/null 2>&1; then wget -q -t 4 -O "$2" "$1"
  else python3 -c 'import sys,urllib.request; urllib.request.urlretrieve(sys.argv[1], sys.argv[2])' "$1" "$2"; fi
}
'''

_SETUP = r'''#!/bin/sh
# Von NVAI-open angelegt: richtet ComfyUI in diesem Ordner ein. Löschen des Ordners entfernt alles.
set -eu
B=$(cd "$(dirname "$0")" && pwd); cd "$B"
rm -f setup.failed setup.json
trap 'c=$?; [ $c -eq 0 ] || echo $c > "$B/setup.failed"' EXIT
step() { printf '%s\n' "$1" > "$B/setup.step"; echo "== $1 $(date '+%H:%M:%S')"; }
''' + _GET + r'''
export UV_PYTHON_INSTALL_DIR="$B/python" UV_CACHE_DIR="$B/cache" UV_PYTHON_PREFERENCE=only-managed UV_NO_PROGRESS=1 UV_HTTP_TIMEOUT=120
step tools
if [ "$(bin/uv --version 2>/dev/null | awk '{print $2}')" != "@UV@" ]; then
  get https://github.com/astral-sh/uv/releases/download/@UV@/uv-x86_64-unknown-linux-gnu.tar.gz uv.tar.gz
  echo "@UV_SHA@  uv.tar.gz" | sha256sum -c -
  mkdir -p bin && tar -xzf uv.tar.gz -C bin --strip-components=1 && rm -f uv.tar.gz
fi
step python
venv/bin/python -c 'import sys; sys.exit(sys.version_info[:2] != tuple(map(int, "@PY@".split("."))))' 2>/dev/null || { rm -rf venv; bin/uv venv --python @PY@ venv; }
step comfyui
if [ "$(sed -n 's/^__version__ = "\(.*\)"/\1/p' ComfyUI/comfyui_version.py 2>/dev/null)" != "@COMFY@" ]; then
  rm -rf neu && mkdir neu && get https://github.com/comfyanonymous/ComfyUI/archive/refs/tags/v@COMFY@.tar.gz comfyui.tar.gz
  tar -xzf comfyui.tar.gz -C neu --strip-components=1 && rm -rf ComfyUI comfyui.tar.gz && mv neu ComfyUI
fi
mkdir -p models ComfyUI/input ComfyUI/output ComfyUI/temp ComfyUI/user
step packages
bin/uv pip sync --python venv/bin/python --require-hashes --index-strategy unsafe-best-match comfyui-linux.lock
step nodes
rm -rf ComfyUI/custom_nodes.neu && mkdir ComfyUI/custom_nodes.neu && tar -xzf nodes.tar.gz -C ComfyUI/custom_nodes.neu
rm -rf ComfyUI/custom_nodes && mv ComfyUI/custom_nodes.neu ComfyUI/custom_nodes && printf '%s' "@NODES@" > nodes.signature
step check
T=$(venv/bin/python -c 'import torch; assert torch.cuda.is_available(), "CUDA"; x = torch.ones(8, device="cuda") * 2; assert float(x.sum()) == 16; print(torch.__version__)')
rm -rf cache
printf '{"signature": "%s", "comfyui": "%s", "torch": "%s", "at": %s}\n' "@SIG@" "@COMFY@" "$T" "$(date +%s)" > setup.json
step done
'''


def _script() -> str:
    text = _SETUP
    for k, v in {"UV": UV_VERSION, "UV_SHA": UV_SHA256, "PY": PYTHON, "COMFY": COMFY_VERSION, "NODES": nodes_signature(),
                 "SIG": signature()}.items():
        text = text.replace(f"@{k}@", v)
    return text


async def _put(conn: Any, files: dict[str, bytes]) -> None:
    """Dateien nach ~/nvai-remote legen (SFTP)."""
    async with conn.start_sftp_client() as sftp:
        await sftp.makedirs(remote.FOLDER, exist_ok=True)
        for name, data in files.items():
            async with sftp.open(f"{remote.FOLDER}/{name}", "wb") as fh:
                await fh.write(data)


_STATE = r'''
cd "$HOME/nvai-remote" 2>/dev/null || exit 0
echo "step=$(cat setup.step 2>/dev/null)"; echo "failed=$(cat setup.failed 2>/dev/null)"
p="$(cat setup.pid 2>/dev/null)"; echo "alive=$([ -n "$p" ] && kill -0 "$p" 2>/dev/null && echo 1)"
echo "mb=$(du -sm cache 2>/dev/null | cut -f1)"; echo "setup=$(cat setup.json 2>/dev/null | tr -d '\n')"
'''


def _label(step: str) -> str:
    return {"tools": t("lädt das Werkzeug zum Einrichten", "downloading the setup tool"),
            "python": t("richtet Python ein", "setting up Python"),
            "comfyui": t("lädt ComfyUI", "downloading ComfyUI"),
            "packages": t("lädt PyTorch und die übrigen Pakete (rund 4 GB)", "downloading PyTorch and the other packages (about 4 GB)"),
            "nodes": t("legt die Knoten von NVAI-open ab", "adding NVAI-open's nodes"),
            "check": t("prüft die Grafikkarte", "checking the graphics card"),
            "done": t("fertig", "done")}.get(step, t("bereitet vor", "preparing"))


async def install(server_id: str, on_progress: Callable[[float, str], None] | None = None, waited: bool = False) -> dict[str, Any]:
    """Einrichten oder auf den neuen Stand bringen. Läuft es dort schon (Verbindung war weg), nur weiter zusehen. waited: Der Aufrufer hat
    schon gewartet, bis dort niemand anders rechnet."""
    say = on_progress or (lambda f, s: None)
    lk = remote.link(server_id)
    state = remote.parse_lines(await lk.script(_STATE))
    if not state.get("alive"):
        from . import remote_backend
        say(0.0, _label(""))
        end = time.monotonic() + (0.0 if waited else remote_backend.SILENT_S)
        while (n := await remote_backend.others(server_id)) is None and time.monotonic() < end:
            await asyncio.sleep(3)  # ComfyUI lebt dort, sagt aber nichts: vielleicht lädt es gerade ein großes Modell für den anderen
        if n:  # das Einrichten tauscht ComfyUI unter seinem Lauf aus
            raise remote.RemoteError("busy", busy_text())
        await _put(await lk.get(), {"einrichten.sh": _script().encode(), "nodes.tar.gz": _nodes_tar(),
                                    "comfyui-linux.lock": LOCK.read_bytes().replace(b"\r\n", b"\n")})
        await lk.script('cd "$HOME/nvai-remote" && rm -f setup.step setup.failed && (setsid nohup sh einrichten.sh > setup.log 2>&1 < /dev/null & echo $! > setup.pid)')
        await asyncio.sleep(1)
    lost = 0
    while True:
        try:
            state = remote.parse_lines(await lk.script(_STATE, 30))
            lost = 0
        except remote.RemoteError:
            lost += 1
            if lost > 20:
                raise
            await asyncio.sleep(3)
            continue
        step = state.get("step") or ""
        frac = _SHARE.get(step, 0.0)
        if step == "packages" and state.get("mb", "").isdigit():
            frac += (_SHARE["nodes"] - frac) * min(1.0, int(state["mb"]) / PACKAGES_MB)
        say(frac, _label(step))
        if state.get("setup"):
            break
        if state.get("failed") or not state.get("alive"):
            tail = await lk.script('tail -n 25 "$HOME/nvai-remote/setup.log"')
            raise remote.RemoteError("setup", t("Das Einrichten auf dem Server ist fehlgeschlagen.", "The setup on the server failed.")
                                     + "\n\n" + remote.scrub(tail.strip()[-1800:], server_id))
        await asyncio.sleep(2)
    server = remote.get(server_id)
    server["setup"] = json.loads(state["setup"])
    remote.save()
    return server


_running: dict[str, dict[str, Any]] = {}


def begin(server_id: str) -> None:
    """Einrichten im Hintergrund; den Stand zeigt GET /api/remote (installing). Läuft es schon, passiert nichts."""
    now = _running.get(server_id)
    if now and not now["task"].done():
        return
    state: dict[str, Any] = {"progress": 0.0, "stage": _label(""), "error": None}

    def say(frac: float, stage: str) -> None:
        state.update(progress=round(frac, 3), stage=stage)

    async def work() -> None:
        from . import remote_models
        try:
            await install(server_id, say)
            await remote_models.refresh(server_id)
        except remote.RemoteError as exc:
            state["error"] = str(exc)
        except Exception as exc:  # noqa: BLE001 - die Meldung gehört ins Fenster
            log.exception("Einrichten der Remote-GPU")
            state["error"] = remote.scrub(str(exc), server_id)

    state["task"] = asyncio.create_task(work(), name="nvai-remote-setup")
    _running[server_id] = state


def progress(server_id: str) -> dict[str, Any] | None:
    """{"progress", "stage", "error"} beim Einrichten und nach einem Fehler, sonst None."""
    now = _running.get(server_id)
    if now is None or (now["task"].done() and not now["error"]):
        return None
    return {k: now[k] for k in ("progress", "stage", "error")}


# ------------------------------------------------------------ Knoten abgleichen, starten, beenden

async def nodes_differ(server_id: str) -> bool:
    want = await asyncio.to_thread(nodes_signature)
    return (await remote.link(server_id).script('cat "$HOME/nvai-remote/nodes.signature" 2>/dev/null; echo')).strip() != want


async def sync_nodes(server_id: str) -> bool:
    """Eigene Knoten auf den Stand dieses PCs bringen. True, wenn sich etwas geändert hat (ComfyUI liest sie beim Start)."""
    if not await nodes_differ(server_id):
        return False
    want, lk = await asyncio.to_thread(nodes_signature), remote.link(server_id)
    await _put(await lk.get(), {"nodes.tar.gz": await asyncio.to_thread(_nodes_tar)})
    out = await lk.script('cd "$HOME/nvai-remote/ComfyUI" && rm -rf custom_nodes.neu && mkdir custom_nodes.neu && tar -xzf ../nodes.tar.gz -C custom_nodes.neu '
                          f'&& rm -rf custom_nodes && mv custom_nodes.neu custom_nodes && printf %s {want} > ../nodes.signature && echo ok')
    if "ok" not in out:
        raise remote.RemoteError("setup", t("Die Knoten von NVAI-open ließen sich auf dem Server nicht ablegen.",
                                            "NVAI-open's nodes could not be stored on the server."))
    return True


_STOP = r'''
cd "$HOME/nvai-remote" 2>/dev/null || exit 0
p=$(cat comfy.pid 2>/dev/null)
if [ -n "$p" ] && grep -qa "nvai-remote" "/proc/$p/cmdline" 2>/dev/null; then
  kill "$p"; for i in 1 2 3 4 5 6 7 8 9 10; do kill -0 "$p" 2>/dev/null || break; sleep 0.5; done; kill -9 "$p" 2>/dev/null
fi
rm -f comfy.pid comfy.port comfy.owner; echo stopped
'''

# Läuft dort ein ComfyUI von NVAI-open, wem gehört es, wie viele Läufe rechnen oder warten, und seit wann schweigt sein Protokoll?
_USE = r'''
cd "$HOME/nvai-remote" 2>/dev/null || exit 0
p=$(cat comfy.pid 2>/dev/null)
if [ -n "$p" ] && grep -qa "nvai-remote" "/proc/$p/cmdline" 2>/dev/null; then
  echo "running=1"; echo "owner=$(cat comfy.owner 2>/dev/null)"
  echo "quiet=$(( $(date +%s) - $(stat -c %Y comfy.log 2>/dev/null || echo 0) ))"
  venv/bin/python - "$(cat comfy.port 2>/dev/null)" <<'@@P'
import json, sys, urllib.request
try:
    with urllib.request.urlopen("http://127.0.0.1:%s/api/prompt" % sys.argv[1], timeout=8) as r:
        print("queue=%d" % json.load(r)["exec_info"]["queue_remaining"])
except Exception:
    pass
@@P
fi
echo
'''


async def use(server_id: str) -> dict[str, Any]:
    """Wer benutzt das ComfyUI dort? running; mine: von diesem NVAI-open gestartet (None: von 1.12.2 oder älter, ohne Vermerk);
    queue: Läufe, die rechnen oder warten (None: es antwortet nicht); quiet: Sekunden seit der letzten Zeile im Protokoll."""
    out = remote.parse_lines(await remote.link(server_id).script(_USE, 25))
    owner, queue, quiet = out.get("owner"), out.get("queue", ""), out.get("quiet", "")
    return {"running": out.get("running") == "1", "mine": owner == remote.me() if owner else None,
            "queue": int(queue) if queue.isdigit() else None, "quiet": int(quiet) if quiet.isdigit() else None}


def busy_text() -> str:
    return t("Auf dem Server rechnet gerade ein anderes NVAI-open. Bitte warte, bis es fertig ist.",
             "Another NVAI-open is computing on the server right now. Please wait until it is done.")


async def start(server_id: str, extra: list[str] | None = None) -> None:
    """ComfyUI auf dem Server starten; läuft es noch, erst beenden. Unter 60 GB Arbeitsspeicher mit --fast-disk: Eine gemietete
    Maschine zeigt ihre NVMe nur als einfache Platte (virtio), ComfyUI hielte deshalb jedes Modell zusätzlich im RAM. Bei 32 GB
    beendete der Kernel es damit mitten im Clip (gemessen 25.12.2026)."""
    await sync_nodes(server_id)
    args = " ".join(["--listen 127.0.0.1", '--port "$P"', "--disable-auto-launch", "--feature-flag local_web_sso=false",
                     "--feature-flag partner_node_token=false", '--models-directory "$B/models"', *(extra or [])])
    out = await remote.link(server_id).script(_STOP + f'''
B="$HOME/nvai-remote"; cd "$B/ComfyUI" || exit 0
F=""; [ "$(awk '/^MemTotal/{{print int($2 / 1048576)}}' /proc/meminfo 2>/dev/null || echo 99)" -lt 60 ] 2>/dev/null && F="--fast-disk"
P=$("$B/venv/bin/python" - {PORT} <<'@@P'
import os, socket, sys
for p in range(int(sys.argv[1]), int(sys.argv[1]) + 40):
    s = socket.socket()
    if os.name == "posix":
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind(("127.0.0.1", p))
    except OSError:
        continue
    s.close()
    print(p)
    break
@@P
)
P=$(printf %s "$P" | tr -d '\\r'); [ -n "$P" ] || exit 0
[ -f ../comfy.log ] && tail -c 400000 ../comfy.log > ../comfy.alt && mv ../comfy.alt ../comfy.log
printf '\\n============================================================\\nStart %s\\n' "$(date '+%Y-%m-%d %H:%M:%S')" >> ../comfy.log
(setsid nohup "$B/venv/bin/python" main.py {args} $F >> ../comfy.log 2>&1 < /dev/null & echo $! > ../comfy.pid); echo "$P" > ../comfy.port; echo {remote.me()} > ../comfy.owner
sleep 0.5; kill -0 "$(cat ../comfy.pid)" 2>/dev/null && echo "started=$(cat ../comfy.pid)"
''', 60)
    if "started=" not in out:
        raise remote.RemoteError("setup", t("ComfyUI startet auf dem Server nicht.", "ComfyUI does not start on the server."))


async def running_port(server_id: str) -> int | None:
    """Anschluss des ComfyUI, das NVAI-open dort gestartet hat; None, wenn es nicht läuft. Ein ComfyUI des Anbieters auf
    demselben Server ist damit nie gemeint: Nach einem Neustart kann die gemerkte Nummer zu einem fremden Prozess gehören,
    deshalb zählt auch der Ordner in dessen Befehlszeile (wie beim Beenden)."""
    out = await remote.link(server_id).script(
        'cd "$HOME/nvai-remote" 2>/dev/null && p=$(cat comfy.pid 2>/dev/null) && [ -n "$p" ] && grep -qa "nvai-remote" "/proc/$p/cmdline" 2>/dev/null '
        '&& echo "port=$(cat comfy.port 2>/dev/null)"; echo')
    port = remote.parse_lines(out).get("port", "")
    return int(port) if port.isdigit() else None


async def stop(server_id: str) -> None:
    await remote.link(server_id).script(_STOP, 30)


async def log_tail(server_id: str, chars: int = 60000) -> str:
    return remote.scrub(await remote.link(server_id).script(f'tail -c {int(chars)} "$HOME/nvai-remote/comfy.log" 2>/dev/null', 30), server_id)
