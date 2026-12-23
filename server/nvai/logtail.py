"""Das Ende einer Logdatei lesen (seit 1.9.10): für den Problembericht, /api/backend/log und Fehlermeldungen.

Gelesen werden nur die letzten 2 MB: Die Logs wachsen über Wochen (nvai-server.log 67 MB, comfyui.log 46 MB auf der
Referenzinstallation). Fortschrittsbalken (tqdm) schreiben jeden Schritt als eigene Zeile; von den letzten 200 Zeilen
in comfyui.log waren das 134, in chatterbox.log 181, und der Fehler darüber fiel aus dem Bericht. Von jedem Balken
bleibt deshalb nur der letzte Stand, mit Tempo und Abbruchstelle. Überlange Zeilen werden gekürzt: ComfyUI zählt beim
Laden von LTX-2.5 unbekannte Gewichte in einer Zeile mit 90 000 Zeichen auf.
"""
from __future__ import annotations

import re
from pathlib import Path

TAIL_BYTES = 2 * 1024 * 1024
MAX_LINE = 2000
_PROGRESS = re.compile(r"\d{1,3}%\|[^|]*\| *[\d.]+[A-Za-z]*/[\d.?]+[A-Za-z]* \[|\b\d+it \[")


_REASON = re.compile(r"\b\w*(Error|Exception)\b\s*:|\b(error|fatal|failed|cannot|could not)\b", re.I)


def last_run(path: Path, lines: int = 60) -> list[str]:
    """Wie tail, aber nur der letzte Start: Die Logs laufen über viele Starts weiter, und der Grund eines früheren
    Absturzes gehört nicht zu diesem (ComfyUI und die Worker schreiben vor jedem Start „Start 2026-…“)."""
    content = tail(path, 400)
    starts = [i for i, line in enumerate(content) if line.startswith("Start 20")]
    return content[starts[-1] + 1 if starts else 0:][-lines:]


def reason(lines: list[str]) -> str:
    """Die Zeile, die am ehesten sagt, warum ein Programm aufhörte: die letzte mit einem Fehler, sonst nichts."""
    return next((x.strip()[:400] for x in reversed(lines[-60:]) if _REASON.search(x)), "")


def tail(path: Path, lines: int) -> list[str]:
    """Die letzten `lines` Zeilen, Fortschrittsbalken zusammengefasst; leer, wenn es die Datei nicht gibt."""
    if not path.exists():
        return []
    with path.open("rb") as f:
        size = f.seek(0, 2)
        f.seek(max(0, size - TAIL_BYTES))
        content = f.read().decode("utf-8", errors="replace").splitlines()
    if size > TAIL_BYTES and content:
        content = content[1:]  # die erste Zeile ist angeschnitten
    out: list[str] = []
    after_bar = False  # letzte übernommene Zeile war ein Balken
    for line in content:
        bar = bool(_PROGRESS.search(line))
        if after_bar and bar:
            out[-1] = line
            continue
        if after_bar and not line.strip():
            continue  # Leerzeilen zwischen zwei Ständen desselben Balkens
        if len(line) > MAX_LINE:
            line = f"{line[:MAX_LINE]} … (+{len(line) - MAX_LINE} characters)"
        out.append(line)
        after_bar = bar
    return out[-lines:]
