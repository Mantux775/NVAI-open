"""Outpainting: Ergebnis eines Bearbeitungsmodells am Original ausrichten und das Original zurücklegen.

Läuft als eigenes Skript im ComfyUI-venv (numpy und Pillow; der Server-venv hat beides nicht):

    python outpaint_align.py <ergebnis> <original> <links> <oben> <rechts> <unten> <ziel>
                             [<reserve l o r u> <breite> <höhe>]

Die Ränder sind die, mit denen gerechnet wurde. Die optionale Reserve (Pixel je Seite, im Maßstab des
Originals) steckt in ihnen und wird nach dem Ausrichten abgeschnitten: Sie fängt den Versatz ab,
sonst fehlte an der Gegenseite Bildinhalt (gemessen: Streifen am rechten Rand). Danach wird auf
<breite> × <höhe> gebracht.

FLUX 3 rechnet das ganze Bild neu und gibt das Original dabei nie pixelgenau wieder. Gemessen am
Löwenbild (23.10.2026): je Achse Faktor 0,98 bis 1,015 und bis 36 px Versatz. Ein blind
darübergelegtes Original gab deshalb Geisterkonturen und verbaute Kanten im Übergang. Hier wird
erst gemessen, das Ergebnis passend zurückgerückt und dann das Original eingesetzt.

Seit 1.12.4 in vier Schritten (Befund 27.12.2026, zwölf Durchgänge): Das Modell streckt beide Achsen
verschieden, einmal 0,998 in der Breite und 1,120 in der Höhe. Mit einem gemeinsamen Maßstab lag das
Original an der Naht bis 26 px daneben, und 96 px weiches Mischen gab ein Mädchen mit zwei Scheiteln,
doppelte Regalbretter und zwei Tassen ineinander.
1. gemeinsamer Maßstab und Versatz mit der besten Korrelation (measure, refine),
2. Maßstab je Achse aus dem Versatz vieler kleiner Felder (axes): höchstens 1 px daneben,
3. was an der Naht noch bleibt, weich nachgezogen (_seam_shift),
4. Naht auf dem Weg des kleinsten Unterschieds (_seam_path). Die Zeichnung kommt überall aus genau einem
   der beiden Bilder, nur Ton und Licht gehen weich ineinander über.
Ausgabe: eine JSON-Zeile mit den gemessenen Werten; „seam“ ist der mittlere Unterschied entlang der Naht.

Dasselbe für „Füllen“ mit Bearbeitungsmodellen (seit 0.5.6), die keine Maske nehmen:

    python outpaint_align.py --inpaint-prepare <bild> <maske> <ziel>
    python outpaint_align.py --inpaint <ergebnis> <bild> <maske> <ziel>

Der erste schneidet die Maske mit 35 % Umgebung aus und färbt den Maskenbereich (etwas vergrößert)
flach grau; das Modell bekommt das als Referenz. Der zweite misst Skalierung und Versatz nur außerhalb
des Graus, rückt das Ergebnis zurück, setzt es mit weichem Rand ein und legt den Ausschnitt ins Bild;
außerhalb bleibt das Bild pixelgleich. Gemessen am Fischmarkt (FLUX 3, 23.10.2026): Kisten entfernt mit
durchlaufendem Pflaster, Möwe aufs Wasser gesetzt; ein vorhandenes Schild umschreiben gelingt dagegen
mit „Überarbeiten“ (Original sichtbar), grau gefärbt malte FLUX ein neues, frontales Schild.
"""
from __future__ import annotations

import json
import sys

import numpy as np
from PIL import Image, ImageFilter, ImageOps

BLEND = 96          # so tief ins Original reicht der Übergang zum neuen Rand (Pixel)
SEAM_FEATHER = 14   # Saum, in dem die Zeichnung von einem Bild zum anderen wechselt
SEAM_KEEP = 0.12    # so viele Stufen Unterschied je Pixel Tiefe ist es wert, am Original festzuhalten
SEAM_REACH = 14     # weiter wird an der Naht nicht nachgezogen
TONE_RADIUS = 26    # Weichzeichner, der Ton und Licht von der Zeichnung trennt
SEARCH_SIDE = 384   # Kantenlänge der verkleinerten Suchbilder
SCALES = np.arange(0.86, 1.2401, 0.01)   # gemessen bis 1,055 je Achse; Reserve nach oben
SHIFT = 0.06        # gesuchter Versatz: ± 6 % der Bildgröße


def _gray(img: Image.Image, size: tuple[int, int]) -> np.ndarray:
    return np.asarray(img.convert("L").resize(size, Image.BILINEAR), dtype=np.float32)


def _ncc(a: np.ndarray, b: np.ndarray, w: np.ndarray | None = None) -> float:
    """Normierte Kreuzkorrelation; mit Gewichten ``w`` zählen nur die Pixel mit w > 0."""
    if w is None:
        a = a - a.mean()
        b = b - b.mean()
        return float((a * b).sum() / (np.sqrt((a * a).sum() * (b * b).sum()) + 1e-6))
    total = w.sum() + 1e-6
    a = a - (w * a).sum() / total
    b = b - (w * b).sum() / total
    return float((w * a * b).sum() / (np.sqrt((w * a * a).sum() * (w * b * b).sum()) + 1e-6))


def measure(result: Image.Image, original: Image.Image, left: int, top: int,
            weight: Image.Image | None = None, scales: np.ndarray = SCALES) -> tuple[float, float, float, float]:
    """(Skalierung, x, y, Korrelation): wo das Original im Ergebnis liegt, in Ergebnis-Pixeln.

    ``weight`` (Graustufen, Größe des Originals): nur heller Bereich zählt beim Vergleich, der
    neu gemalte Teil beim Füllen bleibt außen vor.
    """
    f = max(result.size) / SEARCH_SIDE
    res = _gray(result, (round(result.width / f), round(result.height / f)))
    best = (-2.0, 1.0, left / f, top / f)
    span_x, span_y = SHIFT * res.shape[1], SHIFT * res.shape[0]

    def try_at(s: float, steps: np.ndarray, steps_y: np.ndarray) -> None:
        nonlocal best
        w, h = round(original.width * s / f), round(original.height * s / f)
        o = _gray(original, (w, h))
        mx, my = w // 10, h // 10            # Rand des Originals nicht vergleichen
        t = o[my:h - my, mx:w - mx]
        wt = None
        if weight is not None:
            wt = _gray(weight, (w, h))[my:h - my, mx:w - mx] / 255.0
        for x in steps:
            for y in steps_y:
                xs, ys = int(round(x)) + mx, int(round(y)) + my
                if xs < 0 or ys < 0 or xs + t.shape[1] > res.shape[1] or ys + t.shape[0] > res.shape[0]:
                    continue
                v = _ncc(t, res[ys:ys + t.shape[0], xs:xs + t.shape[1]], wt)
                if v > best[0]:
                    best = (v, s, int(round(x)), int(round(y)))

    x0, y0 = left / f, top / f
    for s in scales:
        try_at(s, np.arange(x0 - span_x, x0 + span_x + 1, 2), np.arange(y0 - span_y, y0 + span_y + 1, 2))
    _, s, bx, by = best
    for s2 in np.arange(s - 0.01, s + 0.0101, 0.0025):
        try_at(s2, np.arange(bx - 2, bx + 3), np.arange(by - 2, by + 3))
    v, s, bx, by = best
    return s, bx * f, by * f, v


def refine(result: Image.Image, original: Image.Image, s: float, px: float, py: float,
           weight: Image.Image | None = None, side: int = 1152) -> tuple[float, float, float, float]:
    """Nachmessen in dreifacher Suchauflösung um (s, px, py): die grobe Suche trifft auf etwa
    ± 2 px (gemessen am Fischmarkt, 1728 × 832). Beim Füllen sitzt neuer Inhalt mitten im Bild,
    da sähe man das an jeder Kante, die über den Maskenrand läuft."""
    f = max(result.size) / side
    res = _gray(result, (round(result.width / f), round(result.height / f)))
    best = (-2.0, s, px / f, py / f)
    for s2 in np.arange(s - 0.006, s + 0.00601, 0.0015):
        w, h = round(original.width * s2 / f), round(original.height * s2 / f)
        o = _gray(original, (w, h))
        mx, my = w // 10, h // 10
        t = o[my:h - my, mx:w - mx]
        wt = _gray(weight, (w, h))[my:h - my, mx:w - mx] / 255.0 if weight is not None else None
        for x in range(int(round(px / f)) - 4, int(round(px / f)) + 5):
            for y in range(int(round(py / f)) - 4, int(round(py / f)) + 5):
                xs, ys = x + mx, y + my
                if xs < 0 or ys < 0 or xs + t.shape[1] > res.shape[1] or ys + t.shape[0] > res.shape[0]:
                    continue
                v = _ncc(t, res[ys:ys + t.shape[0], xs:xs + t.shape[1]], wt)
                if v > best[0]:
                    best = (v, float(s2), x, y)
    v, s, bx, by = best
    return s, bx * f, by * f, v


AXIS_PATCH = (24, 64)    # Kantenlänge der Felder, kleinste und größte (Pixel im Suchbild)
AXIS_MIN = 12            # mit weniger brauchbaren Feldern bleibt es beim gemeinsamen Maßstab


def _peaks(result: Image.Image, original: Image.Image, sx: float, sy: float, px: float, py: float,
           reach: float, weight: Image.Image | None = None, side: int = 1152) -> np.ndarray:
    """Wohin sind kleine Felder des Originals im Ergebnis gewandert? Zeilen (Mitte x, Mitte y, dx, dy, Güte x, Güte y).

    Gemessen wird gegen die erwartete Stelle (px + sx * x, py + sy * y), höchstens ``reach`` Pixel weit. Die Güte ist je
    Achse, wie spitz der Treffer dort ist: Eine Dielenfuge sagt nichts über die Richtung, in der sie läuft. ``weight`` wie bei
    measure: Felder, die in den dunklen Bereich ragen, zählen nicht."""
    f = max(1.0, max(result.size) / side)
    res = _gray(result, (round(result.width / f), round(result.height / f)))
    w, h = max(16, round(original.width * sx / f)), max(16, round(original.height * sy / f))
    orig = _gray(original, (w, h))
    free = None if weight is None else _gray(weight, (w, h)) / 255.0
    n = int(np.clip(min(w, h) // 5, *AXIS_PATCH))
    far = int(np.ceil(reach / f)) + 2
    pad, full = far + n + 4, 1
    res = np.pad(res, pad, mode="edge")
    while full < n + 2 * far:
        full *= 2
    out = []
    for cy in np.linspace(0, h - n, max(2, min(16, 2 * h // n))).round().astype(int):
        for cx in np.linspace(0, w - n, max(2, min(24, 2 * w // n))).round().astype(int):
            if free is not None and free[cy:cy + n, cx:cx + n].mean() < 0.9:
                continue
            t = orig[cy:cy + n, cx:cx + n]
            t = t - t.mean()
            power = float(np.sqrt((t * t).sum()))
            if power < 3.0 * n:                    # einfarbig: kein Halt
                continue
            ex, ey = px / f + cx, py / f + cy
            ix, iy = round(ex), round(ey)
            ya, xa = pad + iy - far, pad + ix - far
            if ya < 0 or xa < 0 or ya + n + 2 * far > res.shape[0] or xa + n + 2 * far > res.shape[1]:
                continue
            win = res[ya:ya + n + 2 * far, xa:xa + n + 2 * far]
            win = (win - win.mean()).astype(np.float64)
            c = np.fft.irfft2(np.fft.rfft2(win, (full, full)) * np.conj(np.fft.rfft2(t, (full, full))),
                              (full, full))[:2 * far + 1, :2 * far + 1]
            q = np.pad(win.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
            q2 = np.pad((win * win).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
            s1 = q[n:, n:] - q[:-n, n:] - q[n:, :-n] + q[:-n, :-n]
            s2 = q2[n:, n:] - q2[:-n, n:] - q2[n:, :-n] + q2[:-n, :-n]
            v = c / (power * np.sqrt(np.maximum(s2 - s1 * s1 / (n * n), 1e-3)) + 1e-6)
            my, mx = divmod(int(v.argmax()), 2 * far + 1)
            top = float(v[my, mx])
            if top < 0.6 or not (1 < mx < 2 * far - 1 and 1 < my < 2 * far - 1):
                continue

            def between(a: float, b: float, c: float) -> float:   # Scheitel einer Parabel durch drei Werte
                d = a - 2 * b + c
                return 0.0 if abs(d) < 1e-6 else float(np.clip(0.5 * (a - c) / d, -0.5, 0.5))
            dx = ix - far + mx + between(v[my, mx - 1], top, v[my, mx + 1]) - ex
            dy = iy - far + my + between(v[my - 1, mx], top, v[my + 1, mx]) - ey
            sharp_x = top - 0.5 * (v[my, mx - 2] + v[my, mx + 2])
            sharp_y = top - 0.5 * (v[my - 2, mx] + v[my + 2, mx])
            out.append(((cx + n / 2) * f / sx, (cy + n / 2) * f / sy, dx * f, dy * f,
                        sharp_x * (top - 0.5), sharp_y * (top - 0.5)))
    return np.array(out, dtype=np.float64).reshape(-1, 6)


def _line(x: np.ndarray, d: np.ndarray, w: np.ndarray, tol: float) -> tuple[float, float] | None:
    """Gerade d = a + b * x durch die Felder, unempfindlich gegen Ausreißer; None ohne genug Halt."""
    pick = np.where(w > np.quantile(w, 0.25))[0]
    if len(pick) < 6:
        return None
    rng, best, span = np.random.default_rng(1), None, 0.25 * float(np.ptp(x))
    for _ in range(300):
        i, j = rng.choice(pick, 2, replace=False)
        if abs(x[i] - x[j]) < span:
            continue
        b = (d[i] - d[j]) / (x[i] - x[j])
        if abs(b) > 0.2:
            continue
        a = d[i] - b * x[i]
        votes = float((w * (np.abs(d - a - b * x) < tol)).sum())
        if best is None or votes > best[0]:
            best = (votes, a, b)
    if best is None:
        return None
    _, a, b = best
    for _ in range(12):
        r = np.abs(d - a - b * x)
        near = r < 3 * tol
        c = max(tol, 4.45 * float(np.median(r[near]))) if near.any() else tol
        g = w * np.where(r < c, (1 - (r / c) ** 2) ** 2, 0.0)
        if g.sum() < 1e-6:
            return None
        mx, md = (g * x).sum() / g.sum(), (g * d).sum() / g.sum()
        v = (g * (x - mx) ** 2).sum()
        if v < 1e-6:
            return None
        b = float((g * (x - mx) * (d - md)).sum() / v)
        a = float(md - b * mx)
    share = float((w * (np.abs(d - a - b * x) < tol)).sum() / w.sum())
    return (a, b) if share > 0.25 else None


def axes(result: Image.Image, original: Image.Image, s: float, px: float, py: float,
         weight: Image.Image | None = None) -> tuple[float, float, float, float]:
    """(Maßstab x, Maßstab y, x, y): von (s, px, py) ausgehend jede Achse für sich, erst grob, dann fein."""
    sx = sy = s
    big = max(result.size)
    for reach, tol in ((0.05 * big, max(2.0, 0.003 * big)), (0.012 * big, max(1.2, 0.0012 * big))):
        p = _peaks(result, original, sx, sy, px, py, reach, weight)
        if len(p) < AXIS_MIN:
            break
        along_x, along_y = _line(p[:, 0], p[:, 2], p[:, 4], tol), _line(p[:, 1], p[:, 3], p[:, 5], tol)
        if along_x:
            px, sx = px + along_x[0], sx + along_x[1]
        if along_y:
            py, sy = py + along_y[0], sy + along_y[1]
    return float(sx), float(sy), float(px), float(py)


STRETCH = 12       # So viel breiter als die Lücke ist der Streifen am Bildrand, der sie weich gedehnt füllt


def _inside(pos: np.ndarray, size: int, first: int, last: int,
            seam: tuple[int, int] | None = None) -> tuple[np.ndarray, float, float]:
    """Quellstellen einer Achse so zurechtrücken, dass die sichtbaren Zeilen first bis last alle im Ergebnis liegen.

    Hat das Modell hineingezoomt, fehlen am Rand ein paar Zeilen, auf der Achse ohne neuen Rand auch ohne Reserve (gemessen
    25.12.2026: 10 von 1072 oben und unten). Wiederholte Randpixel gaben dort Streifen. Stattdessen reicht der äußerste Streifen,
    zwölfmal so breit wie die Lücke, weich gedehnt bis an die Kante; weiter innen bleibt jede Zeile, wo sie war.
    ``seam`` = Anfang und Ende des Originals: Spätestens dort hört der Streifen auf, sonst rückte er das Bild an der Naht wieder
    weg (27.12.2026: Lücke 110, Streifen 1320, bis zur Naht waren es 412)."""
    i = np.arange(len(pos), dtype=np.float32)
    lo, hi = max(0.0, 0.5 - float(pos[first])), max(0.0, float(pos[last]) - (size - 0.5))
    out = pos.copy()
    wide_lo, wide_hi = max(32.0, STRETCH * lo), max(32.0, STRETCH * hi)
    if seam and seam[0] > first:
        wide_lo = min(wide_lo, max(32.0, seam[0] - first))
    if seam and seam[1] <= last:
        wide_hi = min(wide_hi, max(32.0, last - seam[1]))
    if lo > 0:
        out += lo * np.clip(1 - np.maximum(i - first, 0) / wide_lo, 0, 1) ** 2
    if hi > 0:
        out -= hi * np.clip(1 - np.maximum(last - i, 0) / wide_hi, 0, 1) ** 2
    return out, lo, hi


def _sample(a: np.ndarray, pos: np.ndarray, axis: int) -> np.ndarray:
    """Bikubisch entlang einer Achse abtasten; pos sind Stellen im Bild, Pixel n reicht von n bis n + 1."""
    base = np.floor(pos - 0.5)
    f = (pos - 0.5 - base).astype(np.float32)
    weights = (((-0.5 * f + 1.0) * f - 0.5) * f, (1.5 * f - 2.5) * f * f + 1.0,
               ((-1.5 * f + 2.0) * f + 0.5) * f, (0.5 * f - 0.5) * f * f)
    shape = [1, 1, 1]
    shape[axis] = len(pos)
    out = np.zeros([len(pos) if k == axis else n for k, n in enumerate(a.shape)], dtype=np.float32)
    for k, w in enumerate(weights):
        rows = np.clip(base + k - 1, 0, a.shape[axis] - 1).astype(np.int64)
        out += np.take(a, rows, axis=axis) * w.reshape(shape)
    return out


def _sample_at(a: np.ndarray, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
    """Bikubisch an freien Stellen abtasten (xs, ys je Ausgabepixel), wie _sample."""
    bx, by = np.floor(xs - 0.5), np.floor(ys - 0.5)
    fx, fy = (xs - 0.5 - bx).astype(np.float32), (ys - 0.5 - by).astype(np.float32)
    bx, by = bx.astype(np.int64), by.astype(np.int64)

    def weights(f: np.ndarray) -> tuple[np.ndarray, ...]:
        return (((-0.5 * f + 1.0) * f - 0.5) * f, (1.5 * f - 2.5) * f * f + 1.0,
                ((-1.5 * f + 2.0) * f + 0.5) * f, (0.5 * f - 0.5) * f * f)
    wx, wy = weights(fx), weights(fy)
    cols = [np.clip(bx + k - 1, 0, a.shape[1] - 1) for k in range(4)]
    out = np.zeros(xs.shape + (a.shape[2],), dtype=np.float32)
    for j in range(4):
        rows = np.clip(by + j - 1, 0, a.shape[0] - 1)
        line = np.zeros_like(out)
        for k in range(4):
            line += a[rows, cols[k]] * wx[k][..., None]
        out += line * wy[j][..., None]
    return out


def _blur(a: np.ndarray, radius: float) -> np.ndarray:
    """Weichzeichnen wie eine Glocke mit diesem Radius (drei Kästen je Achse), Randwerte fortgesetzt. Pillow kann es nur in 8 Bit."""
    n = max(1, round((np.sqrt(4 * radius * radius + 1) - 1) / 2))
    out = np.asarray(a, dtype=np.float64)
    for axis in (0, 1):
        size = out.shape[axis]
        for _ in range(3):
            pad = [(n + 1, n) if k == axis else (0, 0) for k in range(out.ndim)]
            c = np.pad(out, pad, mode="edge").cumsum(axis=axis)
            out = (np.take(c, np.arange(2 * n + 1, 2 * n + 1 + size), axis=axis)
                   - np.take(c, np.arange(size), axis=axis)) / (2 * n + 1)
    return out.astype(np.float32)


def _seam_shift(aligned: Image.Image, orig: Image.Image, ox: int, oy: int,
                edges: list[int]) -> dict[int, tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """Was nach dem Ausrichten an den Nähten noch bleibt: je Seite (0 links, 1 oben, 2 rechts, 3 unten) Stellen entlang der
    Naht und dort dx, dy, weich gemittelt aus den Feldern in ihrer Nähe."""
    p = _peaks(aligned, orig, 1.0, 1.0, ox, oy, SEAM_REACH)
    if len(p) < AXIS_MIN:
        return {}
    out = {}
    for side in range(4):
        if not edges[side]:
            continue
        across, length = side % 2, orig.size[1 - side % 2]
        depth = p[:, across] if side < 2 else orig.size[across] - p[:, across]
        near = depth < 2 * BLEND
        if near.sum() < 4:
            continue
        q, depth = p[near], depth[near]
        at = np.arange(0, length + 8, 8.0)
        wide = max(60.0, length / 16)
        moves = []
        for k in (0, 1):
            values = []
            for x in at:
                g = np.exp(-0.5 * ((q[:, 1 - across] - x) / wide) ** 2 - depth / 120.0)
                w = g * q[:, 4 + k]
                mean = (w * q[:, 2 + k]).sum() / (w.sum() + 1e-9)
                off = np.abs(q[:, 2 + k] - mean)
                w = w * (off < max(1.5, 2.5 * float(np.median(off))))
                values.append((w * q[:, 2 + k]).sum() / (w.sum() + 0.02 * g.max() + 1e-9))
            moves.append(np.clip(values, -SEAM_REACH, SEAM_REACH))
        out[side] = (at, moves[0], moves[1])
    return out


def _seam_path(cost: np.ndarray) -> np.ndarray:
    """Weg des kleinsten Unterschieds durch cost (Tiefe × Länge): je Stelle die Tiefe, von einer zur nächsten höchstens zwei Schritte."""
    depth, length = cost.shape
    best = cost[:, 0].astype(np.float64)
    back = np.zeros((depth, length), dtype=np.int8)
    wall = np.full(2, 1e18)
    for i in range(1, length):
        q = np.concatenate([wall, best, wall])
        ways = np.stack([q[k:k + depth] + 1.2 * abs(k - 2) for k in range(5)])
        k = ways.argmin(axis=0)
        back[:, i] = k - 2
        best = ways[k, np.arange(depth)] + cost[:, i]
    path = np.empty(length, dtype=np.int64)
    path[-1] = int(best.argmin())
    for i in range(length - 1, 0, -1):
        path[i - 1] = path[i] + back[path[i], i]
    return path


MARGIN_SEAM = 35.0       # eigener Rand: So weit (0 bis 255) weicht das Original an der Naht vom neu gemalten Bild ab …
MARGIN_INNER = 20.0      # … und innen stimmen beide überein, das Modell hat also dasselbe Bild gemalt,
MARGIN_PLAIN = 0.6       # oder der äußerste Streifen des Originals ist zu diesem Anteil einfarbig


def _own_margin(aligned: Image.Image, orig: Image.Image, sides: tuple[int, int, int, int]) -> bool:
    """Bringt das Original einen eigenen Rand mit (weißes Papier um ein Aquarell, ein Rahmen)?

    Ein solcher Rand gehört nicht in die Mitte des größeren Bildes. Das Modell malt ihn zu, das eingesetzte Original brachte ihn
    als hellen Streifen zurück. Gemessen am 25.12.2026: Abweichung an der Naht 64 bis 88, bei fünf anderen Bildern 4 bis 12;
    einfarbiger Streifen am Rand 93 bis 97 % gegen höchstens 33 %."""
    a, o = (np.asarray(i.filter(ImageFilter.GaussianBlur(12)), dtype=np.float32) for i in (aligned, orig))
    d = np.abs(a - o).mean(axis=2)
    if min(d.shape) <= 3 * BLEND:
        return False
    inner = float(d[BLEND:-BLEND, BLEND:-BLEND].mean())
    raw = np.asarray(orig, dtype=np.float32)
    strips = (raw[:, :8], raw[:8], raw[:, -8:], raw[-8:])
    for n, band, strip in zip(sides, (d[:, :BLEND], d[:BLEND], d[:, -BLEND:], d[-BLEND:]), strips):
        if n and float(band.mean()) >= MARGIN_SEAM:
            middle = np.median(strip.reshape(-1, 3), axis=0)
            plain = float((np.abs(strip - middle).max(axis=2) <= 16).mean())
            if inner <= MARGIN_INNER or plain >= MARGIN_PLAIN:
                return True
    return False


def composite(result: Image.Image, original: Image.Image, edges: list[int],
              reserve: list[int] | None = None) -> tuple[Image.Image, dict]:
    left, top, right, bottom = edges
    width, height = result.size
    # Zielraster: Original + Rand, auf die Ergebnisgröße skaliert (Rundung auf 16 px).
    cw, ch = original.width + left + right, original.height + top + bottom
    sx, sy = width / cw, height / ch
    orig = original.convert("RGB").resize((round(original.width * sx), round(original.height * sy)), Image.LANCZOS)
    ox, oy = round(left * sx), round(top * sy)

    s, px, py, score = measure(result, orig, ox, oy)
    s, px, py, _ = refine(result, orig, s, px, py)   # die Note bleibt die der groben Suche, an ihr hängt der zweite Versuch
    scale_x, scale_y, px, py = axes(result, orig, s, px, py)
    # Sichtbar bleibt am Ende dieser Ausschnitt, der Rest ist Reserve.
    rl, rt, rr, rb = reserve if reserve else (0, 0, 0, 0)
    box = (round(rl * sx), round(rt * sy), width - round(rr * sx), height - round(rb * sy))
    h0, w0 = orig.height, orig.width
    # Ergebnis so verschieben und skalieren, dass das Original darin bei (ox, oy) mit Faktor 1 läge:
    # Ausgabepixel q -> Eingabe p = (px, py) + Maßstab * (q - (ox, oy))
    xs, gap_l, gap_r = _inside(px + scale_x * (np.arange(width, dtype=np.float32) + 0.5 - ox), width, box[0], box[2] - 1,
                               (ox, ox + w0))
    ys, gap_t, gap_b = _inside(py + scale_y * (np.arange(height, dtype=np.float32) + 0.5 - oy), height, box[1], box[3] - 1,
                               (oy, oy + h0))
    drawn = np.asarray(result.convert("RGB"), dtype=np.float32)
    aligned = _sample(_sample(drawn, ys, 0), xs, 1)

    def picture(a: np.ndarray) -> Image.Image:
        return Image.fromarray(np.clip(a + 0.5, 0, 255).astype(np.uint8))
    margin = _own_margin(picture(aligned).crop((ox, oy, ox + w0, oy + h0)), orig, (left, top, right, bottom))
    info = {"scale": round(float(np.sqrt(scale_x * scale_y)), 4), "scale_x": round(scale_x, 4), "scale_y": round(scale_y, 4),
            "dx": round(px - ox, 1), "dy": round(py - oy, 1), "score": round(score, 3),
            "gap": [round(v, 1) for v in (gap_l, gap_t, gap_r, gap_b)]}   # so viele Pixel fehlten je Seite
    if margin:
        # Dann gilt das Bild des Modells, wie gemalt. Beide zu mischen gab ein doppeltes Gesicht: FLUX vergrößert so ein Bild um
        # 6 bis 12 % und nicht auf beiden Achsen gleich. Ein zweiter Versuch hilft nicht, die schlechte Note kommt vom Rand.
        info = {**info, "gap": [0.0] * 4, "own_margin": True}
        return (result.convert("RGB").crop(box) if any((rl, rt, rr, rb)) else result.convert("RGB")), info

    shifts = _seam_shift(picture(aligned), orig, ox, oy, edges)
    if any(max(np.abs(dx).max(), np.abs(dy).max()) > 0.4 for _, dx, dy in shifts.values()):
        to_x, to_y = np.zeros((height, width), dtype=np.float32), np.zeros((height, width), dtype=np.float32)
        for side, (at, dx, dy) in shifts.items():
            along, across = (np.arange(height) - oy, np.arange(width) + 0.5) if side % 2 == 0 else (np.arange(width) - ox, np.arange(height) + 0.5)
            start, end = (ox, ox + w0) if side % 2 == 0 else (oy, oy + h0)
            out_there = start - across if side < 2 else across - end          # Abstand von der Naht nach außen
            # an der Naht ganz, nach außen in 260 px auf null, im Original gleich hinter dem Übergang
            fade = np.where(out_there > 0, out_there / 260, np.maximum(-out_there - BLEND, 0) / BLEND)
            fade = (0.5 + 0.5 * np.cos(np.pi * np.clip(fade, 0, 1))).astype(np.float32)
            for target, move in ((to_x, dx), (to_y, dy)):
                values = np.interp(along, at, move).astype(np.float32)
                target += values[:, None] * fade[None] if side % 2 == 0 else values[None] * fade[:, None]

        def held(pos: np.ndarray, move: np.ndarray, size: int) -> np.ndarray:
            """Nie über den Bildrand hinaus greifen, dort gäbe es nur wiederholte Pixel."""
            return pos + np.clip(move, -0.6 * (pos - 0.5), 0.6 * (size - 0.5 - pos))
        aligned = _sample_at(drawn, held(np.broadcast_to(xs[None], (height, width)), scale_x * to_x, width),
                             held(np.broadcast_to(ys[:, None], (height, width)), scale_y * to_y, height))

    o = np.asarray(orig, dtype=np.float32)[:height - oy, :width - ox]
    h1, w1 = o.shape[:2]
    a = aligned[oy:oy + h1, ox:ox + w1]
    apart = _blur(np.abs(o - a).mean(axis=2), 1.5)
    line_keep, tone_keep = np.ones((h1, w1), dtype=np.float32), np.ones((h1, w1), dtype=np.float32)
    along_seam = []
    for side in range(4):
        if not edges[side]:
            continue
        # Alles so drehen, dass die Naht oben liegt: Zeile = Tiefe im Original, Spalte = Stelle entlang der Naht
        view = [lambda m: m.T, lambda m: m, lambda m: m[:, ::-1].T, lambda m: m[::-1]][side]
        back = [lambda m: m.T, lambda m: m, lambda m: m.T[:, ::-1], lambda m: m[::-1]][side]
        cost = view(apart)
        deep = min(BLEND, max(2, cost.shape[0] // 3))
        d = np.arange(cost.shape[0], dtype=np.float32)[:, None] + 0.5
        path = _seam_path(cost[:deep] + SEAM_KEEP * d[:deep] + np.where(d[:deep] < SEAM_FEATHER / 2, 30.0, 0.0))
        along_seam.append(float(cost[path, np.arange(cost.shape[1])].mean()))
        path = np.convolve(np.pad(path.astype(np.float32), 4, mode="edge"), np.ones(9) / 9, mode="valid")
        k = np.clip((d - path[None]) / SEAM_FEATHER + 0.5, 0, 1)
        k = np.where(d >= BLEND, 1.0, k * k * (3 - 2 * k))
        line_keep = line_keep * back(k)
        tone_keep = tone_keep * back(np.broadcast_to(1 - (1 - np.clip(d / BLEND, 0, 1)) ** 2, cost.shape))
    # Ton und Licht weich von einem Bild zum anderen, die Zeichnung überall nur aus einem
    pad = 80
    tone_o = _blur(np.pad(o, ((pad, pad), (pad, pad), (0, 0)), mode="edge"), TONE_RADIUS)[pad:-pad, pad:-pad]
    tone_a = _blur(aligned, TONE_RADIUS)[oy:oy + h1, ox:ox + w1]
    tone = tone_keep[..., None] * tone_o + (1 - tone_keep[..., None]) * tone_a
    lines = line_keep[..., None] * (o - tone_o) + (1 - line_keep[..., None]) * (a - tone_a)
    out = aligned.copy()
    out[oy:oy + h1, ox:ox + w1] = np.where((np.minimum(line_keep, tone_keep) >= 1.0)[..., None], o, tone + lines)
    info["seam"] = round(max(along_seam), 1) if along_seam else 0.0
    image = picture(out)
    return (image.crop(box) if any((rl, rt, rr, rb)) else image), info


INPAINT_GREY = (128, 128, 128)           # wie ImagePadForOutpaint beim Erweitern
INPAINT_VEIL = 1.0                       # Deckkraft des Graus beim Füllen (1,0 = flach)
INPAINT_MARGIN = 0.35                    # Umgebung um die Maske, Anteil ihrer längeren Seite
INPAINT_SCALES = np.arange(0.92, 1.0901, 0.01)
INPAINT_GREY_TOL = 6                     # so nah am Grau (je Kanal) und dabei flach: stehengebliebenes Grau
INPAINT_TONE_RING = 3                    # Farbabgleich: Ring um die Fläche, so viele Säume breit
INPAINT_TONE_CLIP = 48.0                 # größter Unterschied je Pixel, der zählt (Ausrichtungsfehler an Kanten)


def _box_mean(a: np.ndarray, r: int) -> np.ndarray:
    """Mittel über ein Quadrat mit Radius r (Integralbild), gleiche Größe wie a."""
    pad = np.pad(a, r, mode="edge").astype(np.float64)
    c = pad.cumsum(0).cumsum(1)
    c = np.pad(c, ((1, 0), (1, 0)))
    n = 2 * r + 1
    h, w = a.shape
    return (c[n:n + h, n:n + w] - c[:h, n:n + w] - c[n:n + h, :w] + c[:h, :w]) / (n * n)


def grey_left(img: Image.Image, marked: Image.Image) -> float:
    """Anteil der markierten Fläche, die nach dem Füllen noch flach grau ist (Music Clip 10.12.2026: mit einem
    Porträt als zweiter Referenz ließ FLUX 3 eine von zwei Maskenflächen grau stehen, 1 von 2)."""
    a = np.asarray(img.convert("RGB"), dtype=np.float32)
    m = np.asarray(marked, dtype=np.uint8) > 127
    if not m.any():
        return 0.0
    near = (np.abs(a - np.array(INPAINT_GREY, dtype=np.float32)) <= INPAINT_GREY_TOL).all(axis=2)
    g = a.mean(axis=2)
    var = _box_mean(g * g, 4) - _box_mean(g, 4) ** 2
    flat = var < 4.0
    return float((near & flat & m).sum()) / float(m.sum())


def _membrane(values: np.ndarray, known: np.ndarray, iters: int) -> np.ndarray:
    """Glatteste Fläche (Laplace, Jacobi-Schritte mit Randwerten wie am Rand): an `known` fest die Werte, dazwischen
    das Mittel der Nachbarn. values: H × W × C, known: H × W."""
    f = values.copy()
    f[~known] = values[known].mean(axis=0)
    free = ~known
    for _ in range(iters):
        q = np.pad(f, ((1, 1), (1, 1), (0, 0)), mode="edge")
        avg = 0.25 * (q[:-2, 1:-1] + q[2:, 1:-1] + q[1:-1, :-2] + q[1:-1, 2:])
        f[free] = avg[free]
    return f


def tone_field(orig: np.ndarray, aligned: np.ndarray, marked: np.ndarray, grow: int) -> np.ndarray:
    """Glattes Feld (H × W × 3), um das das Ergebnis angehoben wird, damit es am Rand der Fläche die Farbe des
    Originals trifft (seit 1.9.2). FLUX verschiebt im neu gemalten Ausschnitt Helligkeit und Farbe leicht, und nicht
    überall gleich; auf glatten Flächen blieb so ein Rechteck sichtbar (Test 10.12.2026, Himmel hinter einer
    eingesetzten Figur: oben innen 17 Stufen dunkler, links 14 heller). Gemessen wird Original − Ergebnis in einem Ring
    um die Fläche, wo das Modell das Original sah; ruhige Stellen zählen, Kanten nicht (dort stecken
    Ausrichtungsfehler). Auf einem groben Raster wird daraus eine Membran: am Ring dessen Unterschied, in der Fläche
    glatt dazwischen (wie beim Produktdruck), dann weich auf volle Größe gebracht. Ein großes Weichzeichnen mischte
    oben und links und traf keine Seite."""
    m = marked > 127
    if not m.any():
        return np.zeros_like(orig)
    h, w = m.shape
    ring = (_box_mean(m.astype(np.float32), INPAINT_TONE_RING * grow) > 1e-6) & ~m
    g = orig.mean(axis=2)
    gy, gx = np.gradient(g)
    weight = (ring * np.exp(-(gx * gx + gy * gy) / 36.0)).astype(np.float32)
    if weight.sum() < 50:
        return np.zeros_like(orig)
    diff = np.clip(orig - aligned, -INPAINT_TONE_CLIP, INPAINT_TONE_CLIP).astype(np.float32)
    cell = max(4, round(grow / 2))
    gh, gw = -(-h // cell), -(-w // cell)
    pad_w = np.zeros((gh * cell, gw * cell), np.float32)
    pad_w[:h, :w] = weight
    pad_d = np.zeros((gh * cell, gw * cell, 3), np.float32)
    pad_d[:h, :w] = diff * weight[..., None]
    sw = pad_w.reshape(gh, cell, gw, cell).sum(axis=(1, 3))
    sd = pad_d.reshape(gh, cell, gw, cell, 3).sum(axis=(1, 3))
    known = sw > 0.25 * cell * cell
    if known.sum() < 4:
        return np.zeros_like(orig)
    coarse = np.zeros((gh, gw, 3), np.float32)
    coarse[known] = sd[known] / sw[known][:, None]
    field = _membrane(coarse, known, iters=max(200, 2 * (gh + gw) * 4))
    out = np.empty((h, w, 3), np.float32)
    for c in range(3):
        big = Image.fromarray(field[..., c], mode="F").resize((gw * cell, gh * cell), Image.BILINEAR)
        out[..., c] = np.asarray(big, dtype=np.float32)[:h, :w]
    return out


def _inpaint_masks(mask: Image.Image, size: tuple[int, int]) -> tuple[Image.Image, int]:
    """(markierter Bereich, Saum in Pixeln) in Bildgröße.

    Markiert wird etwas mehr als die Maske, damit das Modell Platz für den Übergang hat. Beim
    Einsetzen zählt der ganze markierte Bereich; nur nach außen läuft ein weicher Saum.
    """
    grow = max(8, round(0.012 * max(size)))
    hard = mask.convert("L").resize(size, Image.BILINEAR).point(lambda v: 255 if v > 127 else 0)
    marked = hard.filter(ImageFilter.GaussianBlur(grow / 4)).point(lambda v: 255 if v > 8 else 0)
    return marked, grow


def inpaint_box(mask: Image.Image, size: tuple[int, int]) -> tuple[int, int, int, int]:
    """Ausschnitt um die Maske mit Umgebung (wie „Füllen“ im PhotoCraft-Add-on). Das Modell sieht
    nur ihn: So bekommt der Bereich genug Pixel, und die Umgebung gibt Licht und Maßstab vor."""
    hard = mask.convert("L").resize(size, Image.BILINEAR).point(lambda v: 255 if v > 127 else 0)
    bbox = hard.getbbox()
    if bbox is None:
        raise ValueError("Die Maske ist leer (kein weißer Bereich).")
    x0, y0, x1, y1 = bbox
    pad = max(32, round(INPAINT_MARGIN * max(x1 - x0, y1 - y0)))
    return max(0, x0 - pad), max(0, y0 - pad), min(size[0], x1 + pad), min(size[1], y1 + pad)


def inpaint_prepare(image: Image.Image, mask: Image.Image, veil: float = INPAINT_VEIL) -> tuple[Image.Image, tuple]:
    """(Referenz, Ausschnitt): der Ausschnitt um die Maske, der Maskenbereich grau. ``veil`` unter 1
    ließe den alten Inhalt durchscheinen; dann hielt FLUX ihn im Test aber einfach fest."""
    img = image.convert("RGB")
    full_mask = mask.convert("L").resize(img.size, Image.BILINEAR)
    box = inpaint_box(full_mask, img.size)
    crop = img.crop(box)
    marked, _ = _inpaint_masks(full_mask.crop(box), crop.size)
    grey = Image.blend(crop, Image.new("RGB", crop.size, INPAINT_GREY), veil)
    return Image.composite(grey, crop, marked), box


def line_up(res: Image.Image, orig: Image.Image, keep: Image.Image | None) -> tuple[Image.Image, tuple[float, float, float, float, float]]:
    """Ein bearbeitetes Bild (gleich groß wie das Original) deckungsgleich rücken; verglichen wird, wo `keep` weiß ist.
    Zurück: das gerückte Bild und (Maßstab x, y, Versatz x, y, Note)."""
    s, px, py, score = measure(res, orig, 0, 0, weight=keep, scales=INPAINT_SCALES)
    s, px, py, score = refine(res, orig, s, px, py, weight=keep)
    # Je Achse (seit 1.12.4): in 7 von 22 Läufen lag der Rand der Fläche sonst 5 bis 20 px daneben
    sx, sy, px, py = axes(res, orig, s, px, py, weight=keep)
    pad = 128
    src = np.pad(np.asarray(res), ((pad, pad), (pad, pad), (0, 0)), mode="edge")
    aligned = Image.fromarray(src).transform(orig.size, Image.AFFINE,
                                             (sx, 0, px + pad, 0, sy, py + pad), resample=Image.BICUBIC)
    # Hat das Modell hineingezoomt, fehlt am Rand echter Inhalt; statt Randpixel-Streifen
    # (gemessen bei Maske am unteren Rand) dort das unverschobene Ergebnis nehmen.
    valid = Image.new("L", res.size, 255).transform(orig.size, Image.AFFINE, (sx, 0, px, 0, sy, py),
                                                    resample=Image.NEAREST, fillcolor=0)
    return Image.composite(aligned, res, valid.filter(ImageFilter.GaussianBlur(4))), (sx, sy, px, py, score)


def _lay(aligned: Image.Image, orig: Image.Image, marked: Image.Image, grow: int) -> tuple[Image.Image, np.ndarray]:
    """Das ausgerichtete Bild in den markierten Bereich des Originals setzen: (Bild, Farbabgleich)"""
    # Gewicht: im markierten Bereich ganz das Ergebnis (sonst schnitte der Saum neuen Inhalt an,
    # gemessen: Schild mit unscharfem, angeschnittenem Rand), nach außen weich aufs Original.
    outer = marked.filter(ImageFilter.GaussianBlur(grow / 4)).point(lambda v: 255 if v > 8 else 0)
    soft = np.asarray(outer.filter(ImageFilter.GaussianBlur(grow / 4)), dtype=np.float32) / 255.0
    k = np.maximum(np.asarray(marked, dtype=np.float32) / 255.0, soft)
    o = np.asarray(orig, dtype=np.float32)
    a = np.asarray(aligned, dtype=np.float32)
    # Farbabgleich (seit 1.9.2): das Ergebnis am Rand der Fläche auf die Farbe des Originals bringen
    tone = tone_field(o, a, np.asarray(marked), grow)
    out = k[..., None] * (a + tone) + (1 - k[..., None]) * o
    return Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8)), tone


def lay_in(aligned: Image.Image, orig: Image.Image, mask: Image.Image) -> Image.Image:
    """Wie beim Füllen, aber ohne Ausschnitt: `aligned` liegt schon deckungsgleich (line_up)."""
    marked, grow = _inpaint_masks(mask, orig.size)
    return _lay(aligned, orig, marked, grow)[0]


def inpaint_composite(result: Image.Image, original: Image.Image, mask: Image.Image) -> tuple[Image.Image, dict]:
    """Ergebnis für den Ausschnitt ausrichten, nur den markierten Bereich einsetzen und den Ausschnitt
    ins ganze Bild zurücklegen. Außerhalb des Saums bleibt das Bild pixelgleich."""
    full = original.convert("RGB")
    full_mask = mask.convert("L").resize(full.size, Image.BILINEAR)
    box = inpaint_box(full_mask, full.size)
    orig = full.crop(box)
    marked, grow = _inpaint_masks(full_mask.crop(box), orig.size)
    res = result.convert("RGB")
    if res.size != orig.size:
        res = res.resize(orig.size, Image.LANCZOS)
    # Verglichen wird nur, was das Modell unmarkiert sehen konnte.
    aligned, (sx, sy, px, py, score) = line_up(res, orig, marked.point(lambda v: 255 - v))
    laid, tone = _lay(aligned, orig, marked, grow)
    full.paste(laid, box[:2])
    inside = np.asarray(marked) > 127
    info = {"scale": round(float(np.sqrt(sx * sy)), 4), "scale_x": round(sx, 4), "scale_y": round(sy, 4),
            "dx": round(px, 1), "dy": round(py, 1), "score": round(score, 3), "box": list(box),
            "grey_left": round(grey_left(aligned, marked), 3),
            "tone": round(float(np.abs(tone[inside]).mean()), 2) if inside.any() else 0.0}
    return full, info


def _open(path: str) -> Image.Image:
    """Bild aufrecht laden: Handyfotos tragen die Drehung oft nur als EXIF-Angabe; ComfyUI und der Browser wenden sie
    an, also hier auch."""
    return ImageOps.exif_transpose(Image.open(path))


def main() -> None:
    if sys.argv[1] == "--inpaint-prepare":
        veil = float(sys.argv[5]) if len(sys.argv) > 5 else INPAINT_VEIL
        ref, box = inpaint_prepare(_open(sys.argv[2]), _open(sys.argv[3]), veil)
        ref.save(sys.argv[4])
        print(json.dumps({"box": list(box), "size": list(ref.size)}))
        return
    if sys.argv[1] == "--inpaint":
        out, info = inpaint_composite(_open(sys.argv[2]), _open(sys.argv[3]), _open(sys.argv[4]))
        out.save(sys.argv[5])
        print(json.dumps(info))
        return
    result, original = _open(sys.argv[1]), _open(sys.argv[2])
    edges = [int(v) for v in sys.argv[3:7]]
    reserve = [int(v) for v in sys.argv[8:12]] if len(sys.argv) >= 12 else None
    out, info = composite(result, original, edges, reserve)
    if len(sys.argv) >= 14:
        out = out.resize((int(sys.argv[12]), int(sys.argv[13])), Image.LANCZOS)
    out.save(sys.argv[7])
    print(json.dumps(info))


if __name__ == "__main__":
    main()
