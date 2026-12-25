"""Fassung in anderem Format (seit 1.9.5): Ausschnitt eines abgenommenen Startbilds im neuen Seitenverhältnis wählen und
schneiden. Läuft wie face_tools.py im Python mit OpenCV (ComfyUI-venv), der Server-venv hat es nicht.

    python reframe_tools.py window <bild> <ziel_breite> <ziel_hoehe> [<mitte 0-1>]
    python reframe_tools.py crop <bild> <ziel.png> <x0> <y0> <w> <h>
    python reframe_tools.py fit <bild> <ziel.png> <w> <h>            (Erweitern, seit 1.11.0: auf diese Größe bringen)

Hintergrund (Musikvideo, 11.12.2026): Neu erzeugte Hochformat-Startbilder erfanden die Fahrzeuge neu (falsche Breite,
Scheiben, falsche Seite), Erweitern wiederholte das Motiv (ein zweiter Kopf). Ein Streifen aus dem abgenommenen
Querformat-Startbild, mit SeedVR2 geschärft, erfindet nichts. Die Lage des Streifens wählt window(): Gesichter (YuNet
wie der Prüfschritt) zählen am meisten, sonst die Bildstelle mit den meisten Kanten (Sand und Himmel sind glatt), leicht
zur Mitte gezogen. Liegt ein Gesicht oder viel Kante auf einem Rand des Ausschnitts, meldet window() das (cut), denn
was angeschnitten ist, erfindet das Videomodell, sobald es ins Bild kommt (Nutzer: „es soll komplett zu sehen sein“).
Ausgabe: eine JSON-Zeile.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np

# Mit python -I fehlt der eigene Ordner in sys.path; face_tools.py liegt daneben.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from face_tools import _imread, image_faces  # noqa: E402

WORK_SIDE = 512        # Arbeitsgröße der Kantenkarte
FACE_SHARE = 0.6       # Anteil, den alle Gesichter zusammen am Gewicht haben (Rest: Kanten)
FACE_CENTER = 0.6      # Abzug für Gesichter am Bildrand (0 = keiner)
CENTER_PULL = 0.4      # Abzug am Rand des Schiebewegs (0 = keiner), zieht bei gleichmäßigem Bild zur Mitte
EDGE_BAND = 0.03       # Breite des Prüfstreifens an jedem Rand des Ausschnitts (Anteil der Ausschnittbreite)
EDGE_BUSY = 1.6        # so viel mehr Kante als im Mittel des Ausschnitts gilt als angeschnittenes Motiv


def _window_size(w: int, h: int, tw: int, th: int) -> tuple[str, int, int]:
    """Achse, Breite und Höhe des größten Ausschnitts mit dem Zielverhältnis (gerade Kantenlängen)."""
    aspect = tw / th
    if w / h > aspect + 1e-3:
        win_w = min(w, int(round(h * aspect / 2)) * 2)
        return "x", win_w, h - h % 2
    if w / h < aspect - 1e-3:
        win_h = min(h, int(round(w / aspect / 2)) * 2)
        return "y", w - w % 2, win_h
    return "none", w - w % 2, h - h % 2


def _profile(img: np.ndarray, axis: str) -> np.ndarray:
    """Kantenenergie je Spalte (axis x) bzw. Zeile (axis y), in Pixeln des Bildes, Summe 1. Am Musikvideo gegen die 41
    von Hand gesetzten, abgenommenen Hochformat-Streifen gemessen (12.12.2026): feine Kanten mit Gesichtern und Zug zur
    Mitte im Mittel 116 px daneben, 9 über 200 px (Streifen 616 px breit); immer mittig 138 px und 12, Farbabstand zum
    Hintergrund 148 px und 14 (versagt bei Innenraum-Nahaufnahmen), spektrale Auffälligkeit 135 px und 14."""
    h, w = img.shape[:2]
    scale = min(1.0, WORK_SIDE / max(h, w))
    small = cv2.resize(img, (max(1, round(w * scale)), max(1, round(h * scale))), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32)
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    mag = cv2.GaussianBlur(np.sqrt(gx * gx + gy * gy), (0, 0), max(1.0, 0.015 * max(small.shape[:2])))
    prof = mag.sum(axis=0 if axis == "x" else 1).astype(np.float64)
    n = w if axis == "x" else h
    prof = np.interp(np.arange(n), np.linspace(0, n - 1, len(prof)), prof)
    return prof / max(prof.sum(), 1e-9)


def _face_scores(faces: list[dict[str, Any]], axis: str, n: int, size: int) -> np.ndarray:
    """Je möglicher Lage des Ausschnitts: Anteil der Gesichter, die ganz drin liegen, samt halbem Gewicht für den Körper
    darunter (Kasten 2,5 × Gesichtsbreite). Gewicht je Gesicht = Fläche × Sicherheit; zwei Gesichter weit auseinander
    ergeben so den Ausschnitt um das größere statt einen dazwischen, der beide anschneidet."""
    starts = np.arange(n - size + 1, dtype=np.float64)
    if not faces:
        return np.zeros_like(starts)
    total = np.zeros_like(starts)
    # Bei zwei ähnlich großen Gesichtern gewinnt das näher an der Mitte (Szene 15/29: die Räuberin, nicht Mad am Rand)
    weights = []
    for f in faces:
        mid = ((f["x"] + f["w"] / 2) / n) if axis == "x" else ((f["y"] + f["h"] / 2) / n)
        weights.append(max(f["w"] * f["h"], 1) * max(f.get("score", 1.0), 0.1) ** 2
                       * max(1.0 - FACE_CENTER * abs(mid - 0.5) * 2.0, 0.05) ** 0.5)
    for f, wt in zip(faces, weights):
        a, fs = (f["x"], f["w"]) if axis == "x" else (f["y"], f["h"])
        inside = (starts <= a) & (a + fs <= starts + size)
        lo, hi = (a - 0.75 * fs, a + 1.75 * fs) if axis == "x" else (a - 0.3 * fs, a + 6.0 * fs)
        lo, hi = max(0.0, lo), min(float(n), hi)
        overlap = np.clip(np.minimum(starts + size, hi) - np.maximum(starts, lo), 0, None) / max(hi - lo, 1.0)
        total += wt * (inside * 1.0 + 0.5 * overlap)
    return total / (1.5 * sum(weights))


def window(path: str, tw: int, th: int, center: float | None = None) -> dict[str, Any]:
    img = _imread(path)
    if img is None:
        raise ValueError(f"Bild nicht lesbar: {path}")
    h, w = img.shape[:2]
    axis, win_w, win_h = _window_size(w, h, tw, th)
    out: dict[str, Any] = {"cols": int(w), "rows": int(h), "axis": axis, "w": int(win_w), "h": int(win_h),
                           "x0": 0, "y0": 0, "faces": [], "cut": {"start": False, "end": False}, "auto": center is None}
    if axis == "none":
        return {**out, "center": 0.5}
    try:
        faces = image_faces(path).get("faces") or []
    except (ValueError, cv2.error):
        faces = []
    out["faces"] = [{k: f[k] for k in ("x", "y", "w", "h", "eyes", "score") if k in f} for f in faces]
    n, size = (w, win_w) if axis == "x" else (h, win_h)
    span = n - size
    prof = _profile(img, axis)
    if center is not None:
        start = int(round(min(max(float(center), 0.0), 1.0) * span))
    else:
        csum = np.concatenate([[0.0], np.cumsum(prof)])
        sums = csum[size:] - csum[:n - size + 1]
        share = FACE_SHARE if faces else 0.0
        score = (1.0 - share) * sums + share * _face_scores(faces, axis, n, size)
        pos = np.arange(len(sums), dtype=np.float64)
        pull = 1.0 - CENTER_PULL * np.abs(pos / max(span, 1) - 0.5) * 2.0
        start = int(np.argmax(score * pull))
    start = max(0, min(span, start))
    if axis == "x":
        out["x0"] = start
    else:
        out["y0"] = start
    out["center"] = round(start / span, 4) if span else 0.5
    # Angeschnitten? Ein Gesicht, das über einen Rand ragt, oder deutlich mehr Kante im Randstreifen als im Mittel
    band = max(2, int(EDGE_BAND * size))
    inside = prof[start:start + size].mean()
    for edge, lo in (("start", start), ("end", start + size - band)):
        busy = prof[lo:lo + band].mean() > EDGE_BUSY * inside
        face_cut = False
        for f in faces:
            a, fs = (f["x"], f["w"]) if axis == "x" else (f["y"], f["h"])
            line = start if edge == "start" else start + size
            if a < line < a + fs:
                face_cut = True
        out["cut"][edge] = bool(busy or face_cut)
    # Gesichter im Bild, aber keins ganz im Ausschnitt: die Person fehlt (zwei Personen weit auseinander)
    lo_hi = [((f["x"], f["w"]) if axis == "x" else (f["y"], f["h"])) for f in faces]
    out["cut"]["faces_outside"] = bool(lo_hi) and not any(start <= a and a + fs <= start + size for a, fs in lo_hi)
    return out


def crop(path: str, out: str, x0: int, y0: int, w: int, h: int) -> dict[str, Any]:
    img = _imread(path)
    if img is None:
        raise ValueError(f"Bild nicht lesbar: {path}")
    part = img[y0:y0 + h, x0:x0 + w]
    if part.size == 0:
        raise ValueError("Ausschnitt leer")
    ok, buf = cv2.imencode(".png", part)
    if not ok:
        raise ValueError("PNG nicht schreibbar")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    buf.tofile(out)  # Bytes statt imwrite: OpenCV öffnet unter Windows keine Pfade mit Umlauten
    return {"w": int(part.shape[1]), "h": int(part.shape[0])}


def fit(path: str, out: str, w: int, h: int) -> dict[str, Any]:
    img = _imread(path)
    if img is None:
        raise SystemExit(f"Bild nicht lesbar: {path}")
    small = w < img.shape[1]
    img = cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA if small else cv2.INTER_LANCZOS4)
    ok, buf = cv2.imencode(".png", img)
    if not ok:
        raise SystemExit("PNG nicht geschrieben")
    Path(out).write_bytes(buf.tobytes())
    return {"w": w, "h": h}


def main(argv: list[str]) -> None:
    cmd = argv[0] if argv else ""
    if cmd == "window" and len(argv) in (4, 5):
        result: Any = window(argv[1], int(argv[2]), int(argv[3]), float(argv[4]) if len(argv) == 5 else None)
    elif cmd == "crop" and len(argv) == 7:
        result = crop(argv[1], argv[2], *(int(v) for v in argv[3:7]))
    elif cmd == "fit" and len(argv) == 5:
        result = fit(argv[1], argv[2], int(argv[3]), int(argv[4]))
    else:
        raise SystemExit(__doc__)
    print(json.dumps(result))


if __name__ == "__main__":
    main(sys.argv[1:])
