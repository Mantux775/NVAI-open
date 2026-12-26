"""Erinnert an einen gemieteten Server, auf dem nichts mehr rechnet, und friert ihn auf Wunsch ein (seit 1.12.0).

Ein Server kostet, solange er läuft. Als Arbeit zählen laufende und wartende Aufträge dorthin, Downloads und das Einrichten. Nach
REMIND_MIN ohne Arbeit erinnert die Oberfläche (mit den Kosten seitdem). Hat der Nutzer den API-Schlüssel seines Anbieters
eingetragen und „von selbst einfrieren“ gewählt, friert NVAI-open den Server nach dieser Zeit ein, auch beim Beenden. Nicht, solange
dort etwas anderes rechnet: Der Nutzer kann auf seinem Server auch ohne NVAI-open arbeiten.
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from . import remote, remote_provider

log = logging.getLogger("nvai.remote")
TICK_S = 30.0
REMIND_MIN = 20
LOOK_S = 300.0  # ohne Verbindung höchstens so oft nachsehen, ob der Server noch läuft
CARE_S = 48 * 3600.0  # so lange nach der letzten Arbeit; danach hat der Nutzer ihn längst gekündigt oder will ihn so
_started = time.time()
_looked: dict[str, float] = {}
_reach: dict[str, bool] = {}  # antwortet er noch (ohne Anmeldung, nur ob dort ein SSH-Dienst lauscht)
_told: dict[str, Any] = {}
_task: asyncio.Task[None] | None = None


def touch(server_id: str) -> None:
    """Dort wird gerade gearbeitet, oder der Nutzer will ihn noch behalten: Die Uhr beginnt neu."""
    server = next((s for s in remote.servers() if s["id"] == server_id), None)
    if server is None:
        return
    now = int(time.time())
    late = now - int(server.get("used") or 0) > 60
    server["used"] = now
    if late:
        remote.save()


def working(server_id: str) -> bool:
    """Rechnet, lädt oder richtet NVAI-open dort gerade etwas ein, oder wartet ein Auftrag darauf?"""
    from . import db, jobs, remote_auto, remote_setup
    if remote_auto.running(server_id) or ((now := remote_setup.progress(server_id)) and not now["error"]):
        return True
    for job in db.list_jobs(limit=1000, active=True):
        if job.status not in ("queued", "running"):
            continue
        if job.kind == "download":
            if job.params.get("server_id") == server_id:
                return True
        elif remote.chosen_id() == server_id and not remote.runs_here(job.kind) and job.kind not in jobs.RENDER_KINDS:
            return True
    return False


def _linked(server_id: str) -> bool:
    lk = remote._links.get(server_id)
    return bool(lk and lk.alive())


async def _answers(server: dict[str, Any]) -> bool:
    try:
        rd, wr = await asyncio.wait_for(asyncio.open_connection(server["host"], server["port"]), 6)
        try:
            return (await asyncio.wait_for(rd.read(4), 6)).startswith(b"SSH-")
        finally:
            wr.close()
    except (OSError, asyncio.TimeoutError):
        return False


def _up(server: dict[str, Any]) -> bool:
    """Läuft er, soweit bekannt: Verbindung offen, der Anbieter sagte es zuletzt, oder er antwortete beim letzten Nachsehen."""
    if _linked(server["id"]):
        return True
    if remote_provider.usable(server):
        return (remote_provider._seen.get(server["id"]) or {}).get("status") == "running"
    return _reach.get(server["id"], False)


def reminds(server: dict[str, Any]) -> bool:
    """Erinnern? Vorgabe: bei bekanntem Anbieter oder eingetragenem Preis, nicht beim eigenen Rechner im Keller."""
    return bool(server.get("remind", bool(server.get("price_h") or server.get("provider"))))


def idle(server: dict[str, Any]) -> dict[str, Any] | None:
    """Seit wie vielen Minuten dort nichts rechnet, was das kostete und wann er eingefroren wird. None: läuft nicht, arbeitet
    oder ruht erst kurz."""
    if not _up(server) or working(server["id"]):
        return None
    since = max(float(server.get("used") or 0), _started)
    minutes = (time.time() - since) / 60
    limit = server.get("auto_freeze_min") if remote_provider.usable(server) else None
    if not (limit or reminds(server)) or minutes < min(REMIND_MIN, max(1, (limit or REMIND_MIN) - 5)):
        return None
    price = server.get("price_h")
    return {"minutes": int(minutes), "cost": round(price * minutes / 60, 2) if price else None,
            "freeze_at": int(since + limit * 60) if limit else None}


async def _elsewhere(server_id: str) -> bool:
    """Arbeitet dort etwas, das nicht von NVAI-open stammt: Last auf der Karte oder jemand am ComfyUI oder Jupyter des Anbieters?"""
    out = remote.parse_lines(await remote.link(server_id).script(r'''
echo "load=$(nvidia-smi --query-gpu=utilization.gpu --format=csv,noheader,nounits 2>/dev/null | sort -rn | head -1)"
P=$(cat "$HOME/nvai-remote/comfy.port" 2>/dev/null || echo 0)
echo "web=$(ss -Htn state established 2>/dev/null | awk '{print $3}' | grep -E ':(8188|8888|48079|48080)$' | grep -vc ":$P$")"
''', 25))
    count = lambda k: int(out[k]) if out.get(k, "").isdigit() else 0  # noqa: E731
    return count("load") > 10 or count("web") > 0


async def _look(server: dict[str, Any]) -> None:
    sid, limit = server["id"], server.get("auto_freeze_min")
    if working(sid):
        touch(sid)
        return
    auto = bool(limit) and remote_provider.usable(server)
    if (auto or reminds(server)) and not _linked(sid) and time.time() - _looked.get(sid, 0) > LOOK_S \
            and (auto or time.time() - float(server.get("used") or 0) < CARE_S):
        _looked[sid] = time.time()
        if remote_provider.usable(server):
            await remote_provider.status(sid)
        else:
            _reach[sid] = await _answers(server)
    if not auto or not _up(server) or time.time() - max(float(server.get("used") or 0), _started) < limit * 60:
        return
    if await _elsewhere(sid):
        touch(sid)
        return
    await remote_provider.freeze(sid, "idle")


async def tick() -> None:
    from . import jobs
    for server in list(remote.servers()):
        try:
            await _look(server)
        except remote.RemoteError as exc:
            log.info("Remote-GPU beobachten: %s", exc.code)
        now = idle(server)
        # nur melden, wenn sich an der Anzeige etwas ändert: Hinweis erscheint, zählt fünf Minuten weiter oder verschwindet
        key = (now["minutes"] // 5, now["freeze_at"]) if now else (None, server.get("asleep") and server["asleep"]["at"])
        if _told.get(server["id"], (None, None)) != key:
            _told[server["id"]] = key
            jobs.publish({"type": "remote.changed"})


async def _loop() -> None:
    while True:
        await asyncio.sleep(TICK_S)
        try:
            await tick()
        except Exception:  # noqa: BLE001 - die Beobachtung darf nie aufhören, sonst läuft der Server auf Kosten des Nutzers weiter
            log.exception("Remote-GPU beobachten")


def start() -> None:
    global _task, _started
    _started = time.time()
    _task = asyncio.create_task(_loop(), name="nvai-remote-watch")


async def shutdown() -> None:
    """Beim Beenden: Wer „von selbst einfrieren“ gewählt hat, soll nachts keinen laufenden Server bezahlen."""
    if _task is not None:
        _task.cancel()
    for server in list(remote.servers()):
        if server.get("auto_freeze_min") and remote_provider.usable(server) and _up(server):
            try:
                await asyncio.wait_for(_leave(server["id"]), 12)
            except (remote.RemoteError, asyncio.TimeoutError) as exc:
                log.warning("Remote-GPU beim Beenden nicht eingefroren: %s", type(exc).__name__)


async def _leave(server_id: str) -> None:
    from . import remote_setup
    await remote_setup.stop(server_id)  # erst das eigene ComfyUI beenden, sonst zählte dessen Last als fremde Arbeit
    if not await _elsewhere(server_id):
        await remote_provider.freeze(server_id, "exit")
