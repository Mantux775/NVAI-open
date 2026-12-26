"""Erinnert an einen gemieteten Server, auf dem nichts mehr rechnet (seit 1.12.0).

Ein Server kostet, solange er läuft. Als Arbeit zählen laufende und wartende Aufträge dorthin, Downloads und das Einrichten. Nach
REMIND_MIN ohne Arbeit erinnert die Oberfläche, mit den Kosten seitdem. Anhalten tut ihn nur der Nutzer, mit einem Klick (Nutzer
26.12.2026: „kein automatisches freeze“, danach „freeze … nicht benutzen, maximal stop“): Anbieter begrenzen, wie oft ein eingefrorener
Server starten darf, und sperren ihn sonst für Stunden (remote_provider.START_MAX). 1.12.0 fror noch von selbst ein, 1.12.1 auf Klick.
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
REST_LOOK_S = 1800.0  # angehalten oder eingefroren: seltener, dann geht es nur darum, ob ihn jemand beim Anbieter gestartet hat
CARE_S = 48 * 3600.0  # so lange nach der letzten Arbeit; danach hat der Nutzer ihn längst gekündigt oder will ihn so
_started = time.time()
_looked: dict[str, float] = {}
_reach: dict[str, bool] = {}  # antwortet er noch (ohne Anmeldung, nur ob dort ein SSH-Dienst lauscht)
_told: dict[str, Any] = {}
_asked: dict[str, float] = {}  # wann zuletzt auf dem Server nachgesehen, ob ihn ein anderes NVAI-open benutzt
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


def up(server: dict[str, Any]) -> bool:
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
    """Seit wie vielen Minuten dort nichts rechnet und was das kostete. None: läuft nicht, arbeitet oder ruht erst kurz."""
    if not reminds(server) or not up(server) or working(server["id"]):
        return None
    minutes = (time.time() - max(float(server.get("used") or 0), _started)) / 60
    if minutes < REMIND_MIN:
        return None
    price = server.get("price_h")
    return {"minutes": int(minutes), "cost": round(price * minutes / 60, 2) if price else None}


async def _used_elsewhere(server: dict[str, Any]) -> None:
    """Kurz vor der Erinnerung: Rechnet dort ein anderes NVAI-open (zweiter PC, jemand aus dem Team), ruht der Server nicht. ComfyUI
    schreibt bei jedem Lauf in sein Protokoll; dessen letzte Zeile zählt wie eigene Arbeit."""
    from . import remote_setup
    use = await remote_setup.use(server["id"])
    if not use["running"] or use["quiet"] is None:
        return
    last = int(time.time()) - (0 if use["queue"] else use["quiet"])
    if last > int(server.get("used") or 0):
        server["used"] = last
        remote.save()


async def _look(server: dict[str, Any]) -> None:
    sid, known = server["id"], remote_provider.usable(server)
    if working(sid):
        touch(sid)
        return
    if (reminds(server) and up(server) and time.time() - max(float(server.get("used") or 0), _started) > (REMIND_MIN - 2) * 60
            and time.time() - _asked.get(sid, 0) > LOOK_S):
        _asked[sid] = time.time()
        try:
            await _used_elsewhere(server)
        except remote.RemoteError as exc:  # aus oder nicht erreichbar: Das stellt die Prüfung darunter fest
            log.info("Remote-GPU: fremde Arbeit nicht zu erfragen: %s", exc.code)
    # Mit Schlüssel sagt es der Anbieter, solange er angemeldet ist. Ohne klopft NVAI-open nur am SSH-Zugang, und das nicht ewig
    if not reminds(server) or _linked(sid) or not known and time.time() - float(server.get("used") or 0) > CARE_S:
        return
    if time.time() - _looked.get(sid, 0) <= (REST_LOOK_S if server.get("asleep") else LOOK_S):
        return
    _looked[sid] = time.time()
    if known:
        await remote_provider.status(sid)
    else:
        _reach[sid] = await _answers(server)


async def tick() -> None:
    from . import jobs
    for server in list(remote.servers()):
        try:
            await _look(server)
        except remote.RemoteError as exc:
            log.info("Remote-GPU beobachten: %s", exc.code)
        now = idle(server)
        # nur melden, wenn sich an der Anzeige etwas ändert: Hinweis erscheint, zählt fünf Minuten weiter oder verschwindet
        key = (now["minutes"] // 5, None) if now else (None, server.get("asleep") and server["asleep"]["at"])
        if _told.get(server["id"], (None, None)) != key:
            _told[server["id"]] = key
            jobs.publish({"type": "remote.changed"})


async def _loop() -> None:
    while True:
        await asyncio.sleep(TICK_S)
        try:
            await tick()
        except Exception:  # noqa: BLE001 - die Beobachtung darf nie aufhören, sonst erinnert niemand an die laufenden Kosten
            log.exception("Remote-GPU beobachten")


def start() -> None:
    global _task, _started
    _started = time.time()
    _task = asyncio.create_task(_loop(), name="nvai-remote-watch")


async def shutdown() -> None:
    """Beim Beenden: Der Server läuft weiter, das sagt der Starter dem Nutzer (launcher.stop)."""
    if _task is not None:
        _task.cancel()
