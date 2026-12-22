"""Gibt es eine neuere NVAI-open-Version auf GitHub? (Nutzer 3.12.2026: „wenn es einen neuen Release gibt, gibt es
einen ausrufezeichen eingekreist in blau neben dem nvai logo oben links (mouseover text "update verfügbar"). wenn ich
es anklicke, leitet es mich auf die release seite. wo ich auch die exe runterladen kann.“)

Fragt die öffentliche GitHub-API nach den Releases, ohne Anmeldung und ohne Angaben über den Rechner (nur ein
allgemeiner User-Agent, den GitHub verlangt), höchstens alle 12 Stunden; nach einem Fehler (kein Netz, Proxy,
Ratenlimit) wieder nach einer Stunde und bis dahin still. Es zählen nur fertige Releases mit einem Windows-Setup
(.exe), damit ein reines Mac-Release keinen Hinweis auslöst.

Abschalten: in `<Daten>/ui.json` {"update_check": false} oder die Umgebungsvariable NVAI_UPDATE_CHECK=0.
NVAI_UPDATE_API ersetzt die Adresse (für Tests mit einer eigenen Antwort).
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.request
from datetime import datetime, timezone
from typing import Any

from . import __version__, config

REPO = "Mantux775/NVAI-open"
RELEASES_PAGE = f"https://github.com/{REPO}/releases"
API = f"https://api.github.com/repos/{REPO}/releases?per_page=10"
INTERVAL_S = 12 * 3600
RETRY_S = 3600
TIMEOUT_S = 8

_lock = threading.Lock()
_cache: dict[str, Any] = {"at": 0.0, "ttl": 0.0, "data": None}


def _version(text: str | None) -> tuple[int, int, int] | None:
    """„v1.3.0“, „1.3“ oder „NVAI-open 1.3.1“ → (1, 3, 0); None ohne Versionsnummer."""
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", text or "")
    return (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)) if m else None


def _candidate(text: str | None) -> bool:
    """„1.9.15-rc1“: ein Release-Kandidat, älter als die fertige Fassung mit derselben Nummer (seit 1.9.15)."""
    return re.search(r"\d-(?:rc|beta|alpha)", text or "", re.I) is not None


def newer(latest: str | None, current: str = __version__) -> bool:
    a, b = _version(latest), _version(current)
    return bool(a and b and (a > b or (a == b and _candidate(current) and not _candidate(latest))))


def enabled() -> bool:
    if os.environ.get("NVAI_UPDATE_CHECK", "").strip().lower() in ("0", "false", "off", "no", "nein"):
        return False
    try:
        data = json.loads((config.DATA_DIR / "ui.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return True
    return not (isinstance(data, dict) and data.get("update_check") is False)


def pick(releases: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Das neueste fertige Release mit Windows-Setup (die API liefert die neuesten zuerst)."""
    found = [r for r in releases if isinstance(r, dict) and not r.get("draft") and not r.get("prerelease")
             and _version(r.get("tag_name")) and any(str(a.get("name", "")).lower().endswith(".exe")
                                                     for a in r.get("assets") or [] if isinstance(a, dict))]
    return max(found, key=lambda r: _version(r.get("tag_name"))) if found else None


def _fetch() -> list[dict[str, Any]]:
    req = urllib.request.Request(os.environ.get("NVAI_UPDATE_API") or API, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "NVAI-open-update-check"})
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
        data = json.loads(r.read())
    if not isinstance(data, list):
        raise ValueError("unerwartete Antwort")
    return data


def check(force: bool = False) -> dict[str, Any]:
    """Stand der Prüfung: available, latest (Version des Releases), url (seine Seite mit dem Setup)."""
    base: dict[str, Any] = {"enabled": enabled(), "current": __version__, "available": False, "latest": None,
                            "url": None}
    if not base["enabled"]:
        return base
    now = time.time()
    with _lock:
        if not force and _cache["data"] is not None and now - _cache["at"] < _cache["ttl"]:
            return _cache["data"]
    try:
        rel = pick(_fetch())
        data = {**base, "checked": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        if rel:
            v = _version(rel.get("tag_name"))
            data.update(latest=".".join(map(str, v)), available=newer(rel.get("tag_name")),
                        url=rel.get("html_url") or RELEASES_PAGE)
        ttl = INTERVAL_S
    except Exception as e:  # noqa: BLE001 -- ohne Netz, hinter einem Proxy oder im Ratenlimit: still bleiben
        data = {**base, "error": str(e)[:200]}
        ttl = RETRY_S
    with _lock:
        _cache.update(at=now, ttl=ttl, data=data)
    return data
