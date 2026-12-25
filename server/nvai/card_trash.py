"""Papierkorb der Charakterkarten (seit 1.11.0).

Nutzer 25.12.2026: „wenn ich im projekt eine character card lösche soll es mich warnen dass es auch wo anders gelöscht wird. es muss
wiederherstellbar sein. aber nur einen tag lang. am besten im verlauf. dort kann ich es dann final löschen.“

Eine Karte ist im Studio und unter Generieren derselbe Eintrag. Gelöscht liegt sie samt ihren Plätzen in den Szenen noch einen
Tag als eigene Datei unter studio/papierkorb/karten; der Verlauf zeigt sie oben, holt sie zurück (Befehl character.restore)
oder löscht sie endgültig. Der Eintrag bleibt auch liegen, wenn „Rückgängig“ die Karte zurückbringt: Gezeigt wird er nur,
solange sie im Projekt fehlt, und „Wiederholen“ braucht ihn wieder."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

from . import db

KEEP_S = 24 * 3600.0


def _folder(root: Path) -> Path:
    return root / "papierkorb" / "karten"


def _file(root: Path, pid: str, cid: str) -> Path:
    return _folder(root) / (re.sub(r"[^A-Za-z0-9_-]", "_", pid)[:60] + "." + re.sub(r"[^A-Za-z0-9_-]", "_", cid)[:60] + ".json")


def places(p: dict[str, Any], cid: str) -> list[dict[str, Any]]:
    """Szenen, in denen die Karte zu sehen ist (at = ihr Platz in der Liste) oder spricht"""
    out = []
    for s in p["scenes"]:
        params = s.get("params") or {}
        seen, speaks = params.get("characters") or [], params.get("character") == cid
        if cid in seen or speaks:
            out.append({"id": s["id"], "at": seen.index(cid) if cid in seen else None, "speaks": speaks})
    return out


def _write(root: Path, p: dict[str, Any], c: dict[str, Any], **rest: Any) -> None:
    path = _file(root, p["id"], c["id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"card": c, "project": p["id"], "project_name": p.get("name") or "", "folder": p.get("folder") or "", **rest},
                              ensure_ascii=False), encoding="utf-8")
    db.replace_file(tmp, path)


def put(root: Path, p: dict[str, Any], c: dict[str, Any]) -> None:
    """Karte ablegen, bevor sie das Projekt verlässt; eine ältere Ablage derselben Karte ersetzt sie."""
    _write(root, p, c, index=p["characters"].index(c), scenes=places(p, c["id"]), deleted_at=time.time())


def move(root: Path, r: dict[str, Any], p: dict[str, Any]) -> None:
    """Die Karte kam in ein anderes Projekt (ihres gibt es nicht mehr): Der Eintrag gehört nun dorthin."""
    _write(root, p, r["card"], index=len(p.get("characters") or []), scenes=[], deleted_at=r["deleted_at"])
    drop(root, r["project"], r["card"]["id"])


def _read(path: Path) -> dict[str, Any] | None:
    try:
        r = json.loads(path.read_text(encoding="utf-8"))
        return r if r["card"]["id"] and r["project"] and float(r["deleted_at"]) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def rows(root: Path) -> list[dict[str, Any]]:
    """Was noch keinen Tag her ist, das zuletzt Gelöschte zuerst; Älteres verschwindet dabei von der Platte."""
    out = []
    for path in _folder(root).glob("*.json"):
        r = _read(path)
        if r is None or time.time() - r["deleted_at"] > KEEP_S:
            path.unlink(missing_ok=True)
        else:
            out.append({**r, "expires_at": r["deleted_at"] + KEEP_S})
    return sorted(out, key=lambda r: -r["deleted_at"])


def get(root: Path, pid: str, cid: str) -> dict[str, Any] | None:
    r = _read(_file(root, pid, cid))
    return r if r is not None and time.time() - r["deleted_at"] <= KEEP_S else None


def drop(root: Path, pid: str, cid: str) -> None:
    _file(root, pid, cid).unlink(missing_ok=True)
