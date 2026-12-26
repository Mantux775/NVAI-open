"""Den gemieteten Server beim Anbieter wecken und einfrieren (seit 1.12.0).

Nur mit dem API-Schlüssel, den der Nutzer selbst einträgt, und nur bei Anbietern, deren Schnittstelle wirklich geprüft ist: zurzeit
Trooper.AI (25.12.2026). Der Schlüssel liegt wie der SSH-Schlüssel verschlüsselt im Datenordner und geht nur an den Anbieter.
NVAI-open startet und friert damit genau den angemeldeten Server ein; es mietet nichts, kündigt nichts und fragt keine
Passwörter ab. Nach dem Auftauen kann der Server einen anderen Port haben: Den liest NVAI-open mit und trägt ihn nach.
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import time
from typing import Any, Callable

import httpx

from . import config, remote
from .i18n import t

log = logging.getLogger("nvai.remote")

API = {"trooper": os.environ.get("NVAI_TROOPER_API") or "https://james.trooper.ai"}
KEY_PAGE = {"trooper": "https://www.trooper.ai/api"}
KEYS = config.DATA_DIR / "remote" / "anbieter.json"
WAKE_S = 12 * 60.0  # so lange darf der Start beim Anbieter dauern (gemessen: gut zwei Minuten)
ASK_S = 5.0
BOOT_TRIES = 8
REST_MIN = 15  # nach dem Einfrieren nimmt Trooper.AI so lange keinen Start an („cooldown“, gemessen 26.12.2026)
REST_ASK_S = 30.0
_seen: dict[str, dict[str, Any]] = {}


def _name(provider: str) -> str:
    return remote.PROVIDERS[provider][0]


# ------------------------------------------------------------ Schlüssel des Anbieters

def _keys() -> dict[str, Any]:
    try:
        saved = json.loads(KEYS.read_text(encoding="utf-8"))
        return saved if isinstance(saved, dict) else {}
    except (OSError, ValueError):
        return {}


def has_key(provider: str | None) -> bool:
    return bool(provider in API and _keys().get(provider))


def _key(provider: str) -> str | None:
    saved = _keys().get(provider)
    if not saved:
        return None
    try:
        return remote.unseal(saved).decode("utf-8")
    except (OSError, ValueError, KeyError) as exc:  # anderes Windows-Konto oder kopierter Datenordner
        log.warning("API-Schlüssel des Anbieters nicht lesbar (%s)", type(exc).__name__)
        return None


async def save_key(provider: str, key: str | None) -> None:
    """Schlüssel prüfen und merken; leer = vergessen."""
    if provider not in API:
        raise remote.RemoteError("input", t("Für diesen Anbieter gibt es keine Anbindung.", "There is no connection to this provider."))
    key = (key or "").strip()
    if key:
        await servers(provider, key)  # ein falscher Schlüssel fällt hier auf, nicht erst nachts beim Einfrieren
    keys = _keys()
    keys.pop(provider, None)
    if key:
        keys[provider] = remote.seal(key.encode("utf-8"))
    KEYS.parent.mkdir(parents=True, exist_ok=True)
    KEYS.write_text(json.dumps(keys), encoding="utf-8")
    if os.name != "nt":
        os.chmod(KEYS, 0o600)
    for s in remote.servers():
        if s.get("provider") == provider:
            _seen.pop(s["id"], None)
            if not key:
                for k in ("auto_freeze_min", "provider_ref"):
                    s.pop(k, None)
    remote.save()


# ------------------------------------------------------------ Schnittstelle

async def _call(provider: str, path: str, data: dict[str, Any] | None = None, key: str | None = None) -> Any:
    who = _name(provider)
    key = key or _key(provider)
    if not key:
        raise remote.RemoteError("provider", t(f"Für {who} ist kein API-Schlüssel eingetragen.", f"No API key is stored for {who}."))
    head = {"Authorization": f"Bearer {key}", "Accept": "application/json", "User-Agent": "api-client"}
    for attempt in range(3):
        try:
            async with httpx.AsyncClient(timeout=30) as c:
                r = await (c.get(API[provider] + path, headers=head) if data is None else c.post(API[provider] + path, headers=head, json=data))
        except httpx.HTTPError as exc:
            if attempt == 2:
                raise remote.RemoteError("provider", t(f"{who} antwortet gerade nicht.", f"{who} is not answering right now.")) from exc
            await asyncio.sleep(2)
            continue
        if r.status_code != 429:
            break
        await asyncio.sleep(5 * (attempt + 1))
    try:
        body = r.json()
    except ValueError:
        body = None
    why = str((body or {}).get("error") or "")[:160] if isinstance(body, dict) else ""
    if r.status_code in (401, 403) and "lock" not in why.lower():
        raise remote.RemoteError("provider", t(
            f"{who} nimmt den API-Schlüssel nicht an. Bitte neu kopieren; zum Starten und Einfrieren braucht er die Berechtigung READ + WRITE.",
            f"{who} does not accept the API key. Please copy it again; to start and freeze it needs the permission READ + WRITE."))
    if "cooldown" in why.lower():
        raise remote.RemoteError("resting", t(f"{who} nimmt für diesen Server gerade keine Änderung an.",
                                              f"{who} does not accept a change for this server right now."))
    if r.status_code >= 400 or (isinstance(body, dict) and body.get("success") is False):
        raise remote.RemoteError("provider", t(f"{who} lehnt das ab: {why or r.status_code}", f"{who} refused this: {why or r.status_code}"))
    return body


def _num(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _row(o: dict[str, Any]) -> dict[str, Any]:
    return {"ref": str(o.get("serverId") or o.get("order_id") or ""), "host": str(o.get("public_hostname") or ""),
            "port": int(_num(o.get("ssh_port")) or 0), "user": str(o.get("ssh_username") or ""), "status": str(o.get("current_status") or ""),
            "wanted": str(o.get("desired_status") or ""), "alive": bool(o.get("is_alive")),
            "locked": bool(o.get("is_locked") or o.get("is_admin_locked")), "price_h": _num(o.get("price_h")),
            "frozen_pct": _num(o.get("frozen_price_pct")), "stopped_pct": _num(o.get("stopped_price_pct"))}


async def servers(provider: str, key: str | None = None) -> list[dict[str, Any]]:
    raw = await _call(provider, "/api/orders", key=key)
    rows = raw if isinstance(raw, list) else next((raw[k] for k in ("servers", "orders", "data") if isinstance(raw.get(k), list)), []) \
        if isinstance(raw, dict) else []
    return [_row(x) for x in rows if isinstance(x, dict) and x.get("current_status") != "terminated"]


def _match(server: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Den angemeldeten Server in der Liste des Anbieters finden: an seiner Nummer, sonst an Adresse, Benutzer und Port."""
    if ref := server.get("provider_ref"):
        return next((r for r in rows if r["ref"] == ref), None)
    same = [r for r in rows if r["user"] == server["user"] and r["host"].lower() == server["host"].lower()]
    exact = [r for r in same if r["port"] == server["port"]]
    return exact[0] if exact else same[0] if len(same) == 1 else None


async def status(server_id: str) -> dict[str, Any]:
    """Zustand beim Anbieter: status running, frozen, stopped …, alive = der Rechner antwortet dort."""
    server = remote.get(server_id)
    who = _name(server["provider"])
    row = _match(server, await servers(server["provider"]))
    if row is None:
        raise remote.RemoteError("provider", t(f"Dieser Server steht nicht in deiner Liste bei {who}. Gehört der API-Schlüssel zum richtigen Konto?",
                                               f"This server is not in your list at {who}. Does the API key belong to the right account?"))
    facts: dict[str, Any] = {"provider_ref": row["ref"], "frozen_pct": row["frozen_pct"], "stopped_pct": row["stopped_pct"]}
    if row["status"] == "running" and row["alive"]:
        if server.get("asleep") or (_seen.get(server_id) or {"status": "running"})["status"] != "running":
            # eben erst gestartet, auch beim Anbieter von Hand: Ab jetzt zählt die Ruhe neu, sonst fröre er gleich wieder ein
            from . import remote_watch
            server.pop("asleep", None)
            remote_watch.touch(server_id)
            remote.save()
        await _adopt(server, row)
    elif row["status"] in ("frozen", "stopped") and not server.get("asleep"):
        facts["asleep"] = {"at": int(time.time()), "why": "provider"}
    if row["price_h"] and not server.get("price_h"):
        facts.update(price_h=round(row["price_h"], 4), currency="€")
    if any(server.get(k) != v for k, v in facts.items()):
        server.update(facts)
        remote.save()
    _seen[server_id] = {**row, "at": time.time()}
    return row


def usable(server: dict[str, Any]) -> bool:
    return has_key(server.get("provider"))


def tip(server: dict[str, Any]) -> str:
    """Zusatz zu „Der Server antwortet nicht“, wenn NVAI-open ihn mit einem API-Schlüssel selbst starten könnte; sonst leer."""
    if server.get("provider") not in API or usable(server):
        return ""
    return t("Mit deinem API-Schlüssel startet NVAI-open ihn von selbst: Modelle → Remote-GPU → „Kosten im Griff“.",
             "With your API key NVAI-open starts it by itself: Models → Remote GPU → “Costs under control”.")


def public(server: dict[str, Any]) -> dict[str, Any] | None:
    """Für die Oberfläche: Gibt es eine Anbindung, liegt ein Schlüssel vor, was weiß man über den Zustand? None = keine Anbindung."""
    provider = server.get("provider")
    if provider not in API:
        return None
    seen = _seen.get(server["id"]) or {}
    return {"key": has_key(provider), "key_url": KEY_PAGE[provider], "status": seen.get("status"), "alive": seen.get("alive"),
            "locked": bool(seen.get("locked")), "checked": seen.get("at"), "frozen_pct": server.get("frozen_pct"),
            "stopped_pct": server.get("stopped_pct"), "auto_freeze_min": server.get("auto_freeze_min"),
            "auto_start": server.get("auto_start", True), "asleep": server.get("asleep")}


# ------------------------------------------------------------ Wecken und Einfrieren

async def _order(server: dict[str, Any], info: dict[str, Any], wanted: str) -> None:
    if info["locked"]:
        who = _name(server["provider"])
        raise remote.RemoteError("provider", t(f"Der Server ist bei {who} gegen Änderungen gesperrt. Die Sperre lässt sich dort aufheben.",
                                               f"The server is locked against changes at {who}. You can remove the lock there."))
    try:
        await _call(server["provider"], "/api/order-status", {"serverId": int(info["ref"]), "desired_status": wanted, "migration_allowed": False})
    except remote.RemoteError as exc:
        if exc.code != "resting" or wanted != "running":
            raise
        who, at = _name(server["provider"]), time.strftime("%H:%M", time.localtime(_rested(server)))
        raise remote.RemoteError("resting", t(
            f"{who} lässt einen Server nach dem Einfrieren rund {REST_MIN} Minuten ruhen. Ab etwa {at} Uhr startet er wieder. "
            "Ein Auftrag dorthin wartet von selbst so lange.",
            f"{who} lets a server rest for about {REST_MIN} minutes after freezing. It starts again from about {at}. "
            "A job for it waits by itself until then.")) from exc


def _rested(server: dict[str, Any]) -> float:
    """Ab wann der Anbieter wieder einen Start annimmt: Die Ruhezeit zählt, sobald er eingefroren ist, gut eine Minute nach dem
    Auftrag dazu. Fror ihn jemand anderes ein, ist der Zeitpunkt nur ungefähr bekannt."""
    return max(time.time() + 60, float((server.get("asleep") or {}).get("at") or 0) + (REST_MIN + 1) * 60)


async def _start(server: dict[str, Any], info: dict[str, Any], say: Callable[[float, str], None]) -> None:
    """Den Start bestellen und die Ruhezeit des Anbieters abwarten: Wer kurz nach dem Einfrieren weiterrechnet, muss nichts tun."""
    begin = time.monotonic()
    while True:
        try:
            await _order(server, info, "running")
            return
        except remote.RemoteError as exc:
            if exc.code != "resting" or time.monotonic() - begin > (REST_MIN + 5) * 60:
                raise
        who, left = _name(server["provider"]), math.ceil((_rested(server) - time.time()) / 60)
        say(0.0, t(f"{who} lässt den Server nach dem Einfrieren ruhen, er startet in etwa {left} min",
                   f"{who} lets the server rest after freezing, it starts in about {left} min"))
        await asyncio.sleep(REST_ASK_S)


async def freeze(server_id: str, why: str = "user") -> None:
    """Einfrieren: Rechnen dort beenden, Verbindung schließen, beim Anbieter einfrieren. Die Platte samt Modellen bleibt."""
    from . import comfy, remote_backend
    server = remote.get(server_id)
    info = await status(server_id)
    if info["status"] == "frozen" or info["wanted"] == "frozen":
        return
    far = comfy.main()
    if isinstance(far, remote_backend.RemoteBackend) and far.server_id == server_id and far.process_alive() and why != "exit":
        await far.shutdown(12.0)
    await _order(server, info, "frozen")
    server["asleep"] = {"at": int(time.time()), "why": why}
    _seen[server_id] = {**info, "wanted": "frozen", "status": "frozen", "alive": False, "at": time.time()}
    remote.save()
    if lk := remote._links.get(server_id):
        await lk.close()
    log.info("Remote-GPU beim Anbieter eingefroren (%s)", why)


async def check(server_id: str) -> dict[str, Any]:
    """remote.check; antwortet der Server nicht, sagt der Anbieter, warum: eingefroren oder unter einem neuen Port."""
    server = remote.get(server_id)
    try:
        return await remote.check(server_id)
    except remote.RemoteError as exc:
        if exc.code != "unreachable" or not usable(server):
            raise
        before, who = _address(server), _name(server["provider"])
        info = await status(server_id)
        if info["status"] == "running" and _address(server) != before:
            return await remote.check(server_id)
        if info["status"] != "running":
            raise remote.RemoteError("asleep", t(f"Der Server läuft bei {who} gerade nicht. „Starten“ weckt ihn, ebenso der nächste Auftrag dorthin.",
                                                 f"The server is not running at {who} right now. “Start” wakes it, and so does the next job for it.")) from exc
        raise


def _address(server: dict[str, Any]) -> tuple[Any, ...]:
    return server["host"], server["port"], server["user"]


async def _adopt(server: dict[str, Any], info: dict[str, Any]) -> None:
    """Neue Adresse oder neuer Port nach dem Auftauen. Der Schlüssel des Servers muss trotzdem stimmen (remote._open)."""
    new = {k: info[k] for k in ("host", "port", "user") if info[k] and info[k] != server[k]}
    if new:
        log.info("Remote-GPU hat nach dem Start eine neue Adresse: %s", ", ".join(sorted(new)))
        await remote.update(server["id"], new)


async def _booting(server_id: str, say: Callable[[float, str], None]) -> bool:
    """Läuft beim Anbieter unter derselben Adresse, antwortet aber nicht: Vielleicht fährt er gerade erst hoch. Sonst klärt es
    der Nutzer (False)."""
    for i in range(BOOT_TRIES):
        say(i / BOOT_TRIES, t("wartet, bis der Server antwortet", "waiting for the server to answer"))
        await asyncio.sleep(ASK_S)
        try:
            await remote.link(server_id).get()
            return True
        except remote.RemoteError as exc:
            if exc.code != "unreachable":
                raise
    return False


async def wake(server_id: str, say: Callable[[float, str], None] | None = None, asked: bool = False) -> bool:
    """Antwortet der Server nicht: beim Anbieter nachsehen, ihn starten und warten, bis er wieder da ist. asked: Der Nutzer hat
    „Starten“ geklickt (ruht der Server noch, sagt die Meldung, bis wann); sonst nur, wenn „von selbst starten“ an ist, und dann
    wartet es die Ruhezeit ab. False, wenn der Anbieter hier nicht helfen kann."""
    server = remote.get(server_id)
    if not usable(server):
        return False
    say = say or (lambda f, s: None)
    who, before = _name(server["provider"]), _address(server)
    info = await status(server_id)
    if info["status"] == "running" and info["alive"]:
        if _address(server) == before:
            return await _booting(server_id, say)
    elif not asked and not server.get("auto_start", True):
        return False
    elif info["wanted"] != "running":
        await (_order(server, info, "running") if asked else _start(server, info, say))
    begin, price = time.monotonic(), f" ({remote.money(server)})" if server.get("price_h") else ""
    while True:
        waited = time.monotonic() - begin
        say(min(0.95, waited / 180), t(f"{who} startet den Server{price}, das dauert meist zwei bis drei Minuten",
                                       f"{who} is starting the server{price}; this usually takes two to three minutes"))
        if info["status"] == "running" and info["alive"]:
            try:
                await remote.link(server_id).get()
                break
            except remote.RemoteError as exc:
                if exc.code != "unreachable":
                    raise
        if waited > WAKE_S:
            raise remote.RemoteError("unreachable", t(
                f"{who} hat den Server nach {round(WAKE_S / 60)} Minuten noch nicht gestartet (Zustand: {info['status'] or '?'}). Sieh dort nach. "
                "Bis dahin rechnet dieser PC, wenn du oben in der Speicher-Anzeige „Dieser PC“ wählst.",
                f"{who} has not started the server after {round(WAKE_S / 60)} minutes (state: {info['status'] or '?'}). Please look there. "
                "Until then this PC computes if you choose “This PC” in the memory display at the top."))
        await asyncio.sleep(ASK_S)
        info = await status(server_id)
    server.pop("asleep", None)
    remote.save()
    return True
