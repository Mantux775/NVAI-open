"""Schriften für die Textspur im Studio (seit 1.9.0): Katalog der installierten Schriften (Familie, Schnitt, Datei),
einmal im ComfyUI-venv mit Pillow gelesen (video_tools.py fonts; der Server hat kein Pillow) und in
<Daten>/fonts.json gemerkt. Die Vorschau im Browser zeichnet mit derselben Familie per Namen, der Export
(studio_render.py) mit der Datei, die resolve() für Familie, fett und kursiv findet.
"""
from __future__ import annotations

import json
import subprocess
import threading
from pathlib import Path
from typing import Any

from . import comfy, config

CACHE_NAME = "fonts.json"
_lock = threading.Lock()
_cache: list[dict[str, Any]] | None = None
# Wenn eine gewählte Schrift fehlt (Projekt von einem anderen Rechner): diese der Reihe nach
FALLBACK = ("Arial", "Segoe UI", "Helvetica", "Helvetica Neue", "DejaVu Sans", "Liberation Sans")


def _cache_path() -> Path:
    return config.DATA_DIR / CACHE_NAME


def catalog(refresh: bool = False) -> list[dict[str, Any]]:
    """Alle Schriftschnitte: [{family, style, path, index}] (index für Sammlungen .ttc)."""
    global _cache
    with _lock:
        if _cache is not None and not refresh:
            return _cache
        path = _cache_path()
        if path.exists() and not refresh:
            try:
                _cache = json.loads(path.read_text(encoding="utf-8"))["fonts"]
                return _cache
            except (OSError, ValueError, KeyError):
                pass
        script = Path(__file__).with_name("video_tools.py")
        try:
            proc = subprocess.run([str(comfy.comfy_python()), "-I", str(script), "fonts"], capture_output=True, text=True, errors="replace",
                                  timeout=300, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            found = json.loads(proc.stdout.strip().splitlines()[-1]).get("fonts") if proc.returncode == 0 and proc.stdout.strip() else None
        except (OSError, ValueError, subprocess.SubprocessError):
            found = None  # etwa vor der Einrichtung: ComfyUIs Python fehlt noch
        if not found:
            return []  # nicht merken: Beim nächsten Öffnen der Texteigenschaften kann es schon gehen
        _cache = found
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"fonts": _cache}, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
        return _cache


def _is_bold(style: str) -> bool:
    s = style.lower()
    return any(w in s for w in ("bold", "black", "heavy")) and "semi" not in s and "demi" not in s


def _is_italic(style: str) -> bool:
    s = style.lower()
    return "italic" in s or "oblique" in s


def families() -> list[dict[str, Any]]:
    """Für die Oberfläche: je Familie, ob es fett und kursiv gibt; alphabetisch."""
    out: dict[str, dict[str, Any]] = {}
    for f in catalog():
        fam = f["family"]
        row = out.setdefault(fam.lower(), {"family": fam, "bold": False, "italic": False, "styles": 0})
        row["styles"] += 1
        row["bold"] = row["bold"] or _is_bold(f["style"])
        row["italic"] = row["italic"] or _is_italic(f["style"])
    return sorted(out.values(), key=lambda r: r["family"].lower())


def resolve(family: str, bold: bool, italic: bool) -> dict[str, Any] | None:
    """Datei für Familie und Schnitt; fehlt die Familie, eine der Ersatzschriften (FALLBACK)."""
    fonts = catalog()
    for fam in (family, *FALLBACK):
        cands = [f for f in fonts if f["family"].lower() == fam.lower()]
        if not cands:
            continue

        def score(f: dict[str, Any]) -> tuple[int, int]:
            st = f["style"].lower()
            plain = st in ("regular", "normal", "book", "roman", "") or st == "bold" or st == "italic" \
                or st == "bold italic"
            return ((_is_bold(f["style"]) == bold) + (_is_italic(f["style"]) == italic), int(plain))

        best = max(cands, key=score)
        return {"path": best["path"], "index": best.get("index", 0), "family": best["family"], "style": best["style"]}
    return None
