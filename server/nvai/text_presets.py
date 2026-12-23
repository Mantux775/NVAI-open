"""Eigene Vorlagen für Textblöcke des Studios (seit 1.10.0; Nutzer 23.12.2026: „eigene vorlage auch hinzufügen können aus
autuell eingestelleten mit position und allen einstellungen, den namen selbst vergeben. und auch löschen können mit
rechtsclick menü und umbenenen auch“).

Sie gelten in allen Projekten und stehen in <Daten>/text_presets.json: [{id, name, look}]. look ist alles, was ein Textblock
außer Text und Zeit hat: Schrift, Farbe, Kontur, Schatten, Kasten, Lage, Ein- und Ausblendung und seine Keys
(studio.text_look prüft es vor dem Speichern)."""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

from . import config, db
from .i18n import t

NAME_MAX = 60
COUNT_MAX = 200
_lock = threading.RLock()


class PresetError(ValueError):
    """Name fehlt oder ist vergeben, Vorlage gibt es nicht mehr; die API macht daraus 422."""


def _file() -> Path:
    return config.DATA_DIR / "text_presets.json"


def rows() -> list[dict[str, Any]]:
    try:
        data = json.loads(_file().read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return []
    return [r for r in data if isinstance(r, dict) and r.get("id") and r.get("name") and isinstance(r.get("look"), dict)] \
        if isinstance(data, list) else []


def _write(data: list[dict[str, Any]]) -> None:
    path = _file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def _name(data: list[dict[str, Any]], name: Any, reserved: tuple[str, ...], own: str | None = None) -> str:
    text = " ".join(str(name or "").split())[:NAME_MAX]
    if not text:
        raise PresetError(t("Die Vorlage braucht einen Namen.", "The preset needs a name."))
    if text.casefold() in reserved or any(r["name"].casefold() == text.casefold() and r["id"] != own for r in data):
        raise PresetError(t(f"Eine Vorlage „{text}“ gibt es schon.", f'There already is a preset "{text}".'))
    return text


def find(key: Any) -> dict[str, Any] | None:
    """Vorlage nach id oder Namen (Groß- und Kleinschreibung egal)."""
    want, data = str(key or "").strip(), rows()
    return next((r for r in data if r["id"] == want), None) \
        or next((r for r in data if r["name"].casefold() == want.casefold()), None)


def add(name: Any, look: dict[str, Any], reserved: tuple[str, ...] = (), rid: str | None = None) -> dict[str, Any]:
    """Neue Vorlage; mit rid kommt eine eben gelöschte unter derselben Kennung zurück."""
    with _lock:
        data = rows()
        if len(data) >= COUNT_MAX:
            raise PresetError(t(f"Mehr als {COUNT_MAX} Vorlagen gehen nicht.", f"There can be at most {COUNT_MAX} presets."))
        free = isinstance(rid, str) and rid.startswith("tp_") and all(r["id"] != rid for r in data)
        row = {"id": rid if free else db.new_id("tp"), "name": _name(data, name, reserved), "look": look}
        _write([*data, row])
        return row


def change(rid: str, name: Any = None, look: dict[str, Any] | None = None, reserved: tuple[str, ...] = ()) -> dict[str, Any]:
    """Umbenennen oder mit neuen Einstellungen überschreiben."""
    with _lock:
        data = rows()
        row = next((r for r in data if r["id"] == rid), None)
        if row is None:
            raise PresetError(t("Diese Vorlage gibt es nicht mehr.", "This preset no longer exists."))
        if name is not None:
            row["name"] = _name(data, name, reserved, rid)
        if look is not None:
            row["look"] = look
        _write(data)
        return row


def remove(rid: str) -> dict[str, Any]:
    with _lock:
        data = rows()
        row = next((r for r in data if r["id"] == rid), None)
        if row is None:
            raise PresetError(t("Diese Vorlage gibt es nicht mehr.", "This preset no longer exists."))
        _write([r for r in data if r is not row])
        return row
