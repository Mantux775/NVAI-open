"""Greenscreen (seit 1.9.3; ein Tester filmt Schauspieler vor Grün und will sie in erzeugte Szenen setzen): freistellen,
auf einen Hintergrund setzen, Licht angleichen. Nur CPU, ohne Modelle (OpenCV, numpy, PyAV im ComfyUI-venv): läuft auf
jeder Karte, auch auf Radeons. Am Gesicht rechnet keine KI, die Person bleibt die echte.

    python -I greenscreen_tools.py preview <settings.json>   # ein Bild, verkleinert (Vorschau beim Einstellen)
    python -I greenscreen_tools.py run <settings.json>       # Startbild (output "image") oder ganzes Video ("video")

settings: source, time_s, background (Bild oder Video, sonst color "#rrggbb"), width, height, key {color ("auto" oder
"#rrggbb"), tolerance, softness, spill (0-1), choke (0-1, Rand verkleinern bis 2 % der Bildgröße), clean (bool), crop
[links, oben, rechts, unten] (Anteile)}, place
{scale, x, y}, light (0-1), out, view ("composite" | "matte"), max_side (nur preview), output, crf.
Ausgabe: JSON-Zeilen progress, am Ende result oder error.

Verfahren: Schirmfarbe aus dem Bildrand (Median der kräftig gefärbten Randpixel in CrCb), Matte nach Abstand in CrCb
(wie der Chroma-Key von OBS, Schwelle aus der Streuung des Schirms), kleine Inseln (Markierungskreuze) und kleine Löcher
weg, Farbüberstrahlung am Rand zurücknehmen, Licht und Farbstich des Hintergrunds übernehmen (Lab-Mittelwerte, Teil-
angleich), Lichtsaum vom unscharfen Hintergrund an den Kanten. Die Person behält ihre Höhe im Bild und steht unten mittig;
scale/x/y verschieben sie.
"""
from __future__ import annotations

import json
import math
import sys
import time
from fractions import Fraction
from pathlib import Path
from typing import Any

import av
import cv2
import numpy as np

sys.path.append(str(Path(__file__).resolve().parent))   # -I lässt den eigenen Ordner weg; upright liegt hier
import upright as up  # noqa: E402
import video_color as vc  # noqa: E402

VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mxf", ".mts"}


def emit(**kw: Any) -> None:
    print(json.dumps(kw), flush=True)


def is_video(path: str | None) -> bool:
    return bool(path) and Path(path).suffix.lower() in VIDEO_EXT


def read_image(path: str) -> np.ndarray:
    """RGB uint8; Pfade mit Umlauten, 16 Bit und Alpha (wird ignoriert)."""
    img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    if img is None:
        raise ValueError(f"cannot read {path}")
    if img.dtype == np.uint16:
        img = (img >> 8).astype(np.uint8)
    if img.ndim == 2:
        return cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
    if img.shape[2] == 4:
        return cv2.cvtColor(img, cv2.COLOR_BGRA2RGB)
    return cv2.cvtColor(img, cv2.COLOR_BGR2RGB)


def write_png(path: str, rgb: np.ndarray) -> None:
    ok, buf = cv2.imencode(".png", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
    if not ok:
        raise ValueError("png")
    buf.tofile(path)


def write_jpg(path: str, rgb: np.ndarray) -> None:
    ok, buf = cv2.imencode(".jpg", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 88])
    if not ok:
        raise ValueError("jpg")
    buf.tofile(path)


def video_frame(path: str, t: float) -> tuple[np.ndarray, float]:
    """Das Bild zur Zeit t (s) und die Länge des Videos."""
    with av.open(path) as c:
        s = c.streams.video[0]
        dur = float(c.duration / av.time_base) if c.duration else 0.0
        t = up.start(c) + max(0.0, min(float(t), max(0.0, dur - 0.05)))
        if t > 0.05:
            c.seek(int(t * av.time_base), any_frame=False, backward=True)
        last = None
        for f in c.decode(s):
            last = f
            if f.time is not None and f.time >= t - 0.5 / float(s.average_rate or 24):
                break
        if last is None:
            raise ValueError("video without frames")
        return up.upright(last).to_ndarray(format="rgb24"), dur


def hex_rgb(value: str) -> tuple[int, int, int]:
    v = value.strip().lstrip("#")
    return int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16)


def crcb(img: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    ycc = cv2.cvtColor(img, cv2.COLOR_RGB2YCrCb)
    return ycc[..., 1].astype(np.float32) - 128.0, ycc[..., 2].astype(np.float32) - 128.0


def calibrate(img: np.ndarray, key: dict[str, Any]) -> dict[str, float]:
    """Schirmfarbe (Cr, Cb) und ihre Streuung aus dem Bildrand; key.color "#rrggbb" legt die Farbe fest."""
    cr, cb = crcb(img)
    h, w = cr.shape
    m = max(4, int(round(min(h, w) * 0.04)))
    ring = np.zeros((h, w), bool)
    ring[:m] = ring[-m:] = True
    ring[:, :m] = ring[:, -m:] = True
    bcr, bcb = cr[ring], cb[ring]
    sat = np.hypot(bcr, bcb)
    sel = sat >= np.percentile(sat, 35)  # Füße, Ständer und Markierungen am Rand nicht mitzählen
    color = str(key.get("color") or "auto")
    if color.startswith("#") and len(color) == 7:
        k = cv2.cvtColor(np.uint8([[hex_rgb(color)]]), cv2.COLOR_RGB2YCrCb)[0, 0].astype(np.float32)
        kcr, kcb = float(k[1]) - 128.0, float(k[2]) - 128.0
        d0 = np.hypot(bcr - kcr, bcb - kcb)
        sel = d0 <= np.percentile(d0, 60)
    else:
        kcr, kcb = float(np.median(bcr[sel])), float(np.median(bcb[sel]))
    d = np.hypot(bcr[sel] - kcr, bcb[sel] - kcb)
    rgb = np.median(img[ring][sel].astype(np.float32), axis=0) / 255.0  # Schirmfarbe für das Entgrünen
    if color.startswith("#") and len(color) == 7:
        rgb = np.array(hex_rgb(color), np.float32) / 255.0
    return {"cr": kcr, "cb": kcb, "spread": max(2.0, float(np.percentile(d, 90))), "chroma": math.hypot(kcr, kcb),
            "green": bool(kcr < 0 and kcb < 0), "rgb": [float(x) for x in rgb]}


def matte(img: np.ndarray, cal: dict[str, float], key: dict[str, Any], ref: tuple[Any, Any] | None = None,
          spread: float | None = None) -> np.ndarray:
    """Matte nach Abstand in CrCb zur Schirmfarbe: global (cal) oder je Pixel (ref, die lokale Schirmfarbe)."""
    cr, cb = crcb(img)
    kcr, kcb = ref if ref is not None else (cal["cr"], cal["cb"])
    d = np.hypot(cr - kcr, cb - kcb)
    tol = float(key.get("tolerance", 0.5))
    soft = float(key.get("softness", 0.5))
    inner = (spread if spread is not None else cal["spread"]) * (0.8 + 1.6 * tol)
    width = max(3.0, cal["chroma"] * (0.08 + 0.4 * soft))
    a = np.clip((d - inner) / width, 0.0, 1.0).astype(np.float32)
    crop = key.get("crop") or [0, 0, 0, 0]
    h, w = a.shape
    l, t_, r, b = (max(0.0, min(0.45, float(x))) for x in (list(crop) + [0, 0, 0, 0])[:4])
    if l:
        a[:, : int(w * l)] = 0
    if r:
        a[:, w - int(w * r):] = 0
    if t_:
        a[: int(h * t_)] = 0
    if b:
        a[h - int(h * b):] = 0
    return a


def clean(a: np.ndarray) -> np.ndarray:
    """Inseln unter 0,3 % des Bilds (Markierungskreuze, Staub) weg, kleine Löcher im Motiv zu."""
    h, w = a.shape
    fg = (a > 0.5).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
    if n <= 1:
        return a
    areas = stats[1:, cv2.CC_STAT_AREA]
    keep_ids = 1 + np.where(areas >= max(0.003 * h * w, 0.05 * float(areas.max())))[0]
    keep = np.isin(lab, keep_ids).astype(np.uint8)
    holes = (1 - keep).astype(np.uint8)
    n2, lab2, st2, _ = cv2.connectedComponentsWithStats(holes, connectivity=4)
    # nur Rauschen im Motiv füllen; echte Lücken (Schirm zwischen Haarsträhnen, zwischen Arm und Körper) sind im Mittel
    # fast ganz durchsichtig und bleiben offen
    mean_a = np.bincount(lab2.ravel(), weights=a.ravel(), minlength=n2) / np.maximum(np.bincount(lab2.ravel(), minlength=n2), 1)
    small = []
    for i in range(1, n2):
        x, y, bw, bh, area = st2[i]
        if area < 0.0008 * h * w and x > 0 and y > 0 and x + bw < w and y + bh < h and mean_a[i] > 0.15:
            small.append(i)
    filled = np.isin(lab2, small) if small else np.zeros_like(keep, bool)
    k = max(3, int(round(min(h, w) * 0.008)) | 1)
    region = cv2.dilate(keep, np.ones((k, k), np.uint8)).astype(np.float32)
    out = a * region
    out[filled] = 1.0
    return out


LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)


def despill(fg: np.ndarray, a: np.ndarray, cal: dict[str, Any], amount: float) -> np.ndarray:
    """Schirmlicht aus der Person nehmen, in Richtung der Schirmfarbe und bei gleicher Helligkeit: Jedes Pixel verliert
    den Anteil, der in die Farbrichtung des Schirms zeigt (ein türkisgrüner Schirm macht graue Haare blaugrün und Haut
    zu wenig rot). Haut, Rot, Gelb liegen auf der anderen Seite dieser Richtung und bleiben, Weiß und Schwarz haben
    keinen Anteil; grüne Kleidung vor Grün wird grauer (dann weniger einstellen)."""
    if amount <= 0:
        return fg
    screen = np.array(cal.get("rgb") or ([0.25, 0.75, 0.35] if cal.get("green") else [0.2, 0.35, 0.8]), np.float32)
    d = screen - float(screen @ LUMA)  # Farbrichtung des Schirms ohne Helligkeit
    dd = float(d @ d)
    if dd < 1e-6:
        return fg
    chroma = fg - (fg @ LUMA)[..., None]
    share = np.clip((chroma @ d) / dd, 0.0, None)
    out = fg - (share * min(1.0, amount * 1.6))[..., None] * d
    return np.clip(out, 0.0, 1.0)


def local_color(img_f: np.ndarray, weight: np.ndarray, factor: int, sigma_frac: float) -> tuple[np.ndarray, np.ndarray]:
    """Farbe je Pixel aus der Umgebung: normierte Faltung über die Pixel mit Gewicht (verkleinert gerechnet). Dazu das
    Gewicht, wie viel davon in der Nähe liegt (fern davon nahe 0)."""
    h, w = weight.shape
    sw, sh = max(8, w // factor), max(8, h // factor)
    small_w = cv2.resize(weight, (sw, sh), interpolation=cv2.INTER_AREA)
    small_c = cv2.resize(img_f * weight[..., None], (sw, sh), interpolation=cv2.INTER_AREA)
    sigma = max(1.0, min(sw, sh) * sigma_frac)
    num = cv2.GaussianBlur(small_c, (0, 0), sigma)
    den = cv2.GaussianBlur(small_w, (0, 0), sigma)
    col = num / np.maximum(den[..., None], 1e-4)
    return (cv2.resize(col, (w, h), interpolation=cv2.INTER_LINEAR),
            cv2.resize(den, (w, h), interpolation=cv2.INTER_LINEAR))


def refine_edges(img_f: np.ndarray, a: np.ndarray, screen: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Weiche Kanten physikalisch: Jedes Pixel im Kantenband liegt auf der Linie zwischen lokaler Schirmfarbe und
    lokaler Personenfarbe; sein Anteil dazwischen ist die Deckkraft. Haarsträhnen werden so teildurchsichtig statt
    grün umrandet, echter Schirm am Haar durchsichtig. Zurück: Deckkraft, Kantenband und die lokale Personenfarbe
    (im Band die Farbe der Person, so bleibt dort weder Grün noch ein überkorrigierter Magenta-Rand)."""
    h, w = a.shape
    hard = (a > 0.5).astype(np.uint8)
    # nach innen breiter als nach außen: Mischpixel mit gut einem Drittel Haar gelten der Matte schon als deckend
    r_in = max(2, int(round(min(h, w) * 0.01)))
    r_out = max(2, int(round(min(h, w) * 0.01)))
    inner = cv2.erode(hard, np.ones((2 * r_in + 1, 2 * r_in + 1), np.uint8))
    band = (cv2.dilate(hard, np.ones((2 * r_out + 1, 2 * r_out + 1), np.uint8)) > 0) & (inner == 0)
    if not band.any() or not inner.any():
        return a, np.zeros_like(band), img_f
    person, near = local_color(img_f, inner.astype(np.float32), 4, 0.02)
    d = person - screen
    den = (d * d).sum(-1)
    tt = ((img_f - screen) * d).sum(-1) / np.maximum(den, 1e-4)
    proj = np.clip(tt, 0.0, 1.0)
    # nur wo das Pixel wirklich auf der Linie Schirm–Person liegt (sonst passt die Umgebungsfarbe nicht, etwa ein
    # dünner Finger vor der Jacke: dann bleibt die Matte)
    resid = np.sqrt(((img_f - screen - proj[..., None] * d) ** 2).sum(-1))
    ok = band & (den > 0.012) & (near > 0.02) & (resid < 0.09)
    out = a.copy()
    out[ok] = proj[ok]
    return out, ok, person


def unmix(img_f: np.ndarray, a: np.ndarray, screen: np.ndarray) -> np.ndarray:
    """Randpixel entmischen: beobachtet = a·Person + (1−a)·Schirm, also Person = (beobachtet − (1−a)·Schirm) / a. Nur
    ab halber Deckkraft: darunter verstärkte 1/a schon kleine Fehler der Schirmfarbe zu einem blassgrünen Saum (dort
    nimmt das Entgrünen den Schirm heraus)."""
    am = np.clip(a, 0.0, 1.0)[..., None]
    fg = np.clip((img_f - (1.0 - am) * screen) / np.maximum(am, 0.5), 0.0, 1.0)
    return np.where((am >= 0.5) & (am < 0.999), fg, img_f)


def fit_layer(img: np.ndarray, a: np.ndarray, width: int, height: int, place: dict[str, Any]) -> tuple[np.ndarray, np.ndarray]:
    """Person in die Bildgröße: behält ihre Höhe im Bild, unten mittig; scale, x (Anteil der Breite), y (der Höhe)."""
    sh, sw = a.shape
    s = height / sh * float(place.get("scale", 1.0))
    nw, nh = max(1, int(round(sw * s))), max(1, int(round(sh * s)))
    interp = cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC
    img2 = cv2.resize(img, (nw, nh), interpolation=interp)
    a2 = np.clip(cv2.resize(a, (nw, nh), interpolation=cv2.INTER_LINEAR), 0.0, 1.0)
    ox = int(round((width - nw) / 2 + float(place.get("x", 0.0)) * width))
    oy = int(round(height - nh + float(place.get("y", 0.0)) * height))
    layer = np.zeros((height, width, 3), np.float32)
    alpha = np.zeros((height, width), np.float32)
    x0, y0, x1, y1 = max(0, ox), max(0, oy), min(width, ox + nw), min(height, oy + nh)
    if x1 > x0 and y1 > y0:
        layer[y0:y1, x0:x1] = img2[y0 - oy:y1 - oy, x0 - ox:x1 - ox]
        alpha[y0:y1, x0:x1] = a2[y0 - oy:y1 - oy, x0 - ox:x1 - ox]
    return layer, alpha


def light_params(fg: np.ndarray, a: np.ndarray, bg: np.ndarray, strength: float) -> dict[str, float]:
    """Mittelwerte in Lab: wie viel heller/dunkler und welcher Farbstich die Person bekommt (einmal je Auftrag, damit
    ein Video nicht flackert)."""
    if strength <= 0 or (a > 0.95).sum() < 100:
        return {"gain": 1.0, "da": 0.0, "db": 0.0}
    lab_f = cv2.cvtColor(fg, cv2.COLOR_RGB2Lab)
    lab_b = cv2.cvtColor(bg, cv2.COLOR_RGB2Lab)
    m = a > 0.95
    lf, af, bf = (float(lab_f[..., i][m].mean()) for i in range(3))
    lb, ab, bb = (float(lab_b[..., i].mean()) for i in range(3))
    gain = float(np.clip((lb + 12.0) / (lf + 12.0), 0.7, 1.25)) ** (0.6 * strength)
    return {"gain": gain, "da": (ab - af) * 0.5 * strength, "db": (bb - bf) * 0.5 * strength}


def apply_light(fg: np.ndarray, lp: dict[str, float]) -> np.ndarray:
    if lp["gain"] == 1.0 and not lp["da"] and not lp["db"]:
        return fg
    lab = cv2.cvtColor(fg, cv2.COLOR_RGB2Lab)
    lab[..., 0] = np.clip(lab[..., 0] * lp["gain"], 0, 100)
    lab[..., 1] += lp["da"]
    lab[..., 2] += lp["db"]
    return np.clip(cv2.cvtColor(lab, cv2.COLOR_Lab2RGB), 0.0, 1.0)


def soft_background(bg: np.ndarray) -> np.ndarray:
    return cv2.GaussianBlur(bg, (0, 0), max(2.0, bg.shape[0] * 0.012))


def compose(layer: np.ndarray, alpha: np.ndarray, bg: np.ndarray, strength: float,
            bg_soft: np.ndarray | None = None) -> np.ndarray:
    """Person über den Hintergrund, mit Lichtsaum vom unscharfen Hintergrund an den Kanten."""
    h, w = alpha.shape
    if strength > 0:
        # nur ein schmaler Saum (bei 2,3 % der Höhe schien der helle Hintergrund durch schmale Beine)
        sigma = max(1.5, h * 0.005)
        if bg_soft is None:
            bg_soft = soft_background(bg)
        wrap = np.clip(cv2.GaussianBlur(1.0 - alpha, (0, 0), sigma) * alpha * alpha, 0.0, 1.0) * (0.45 * strength)
        layer = layer * (1.0 - wrap[..., None]) + bg_soft * wrap[..., None]
    out = layer * alpha[..., None] + bg * (1.0 - alpha[..., None])
    return np.clip(out, 0.0, 1.0)


def fit_background(bg: np.ndarray, width: int, height: int) -> np.ndarray:
    """Hintergrund füllend in die Bildgröße (mittig beschnitten)."""
    bh, bw = bg.shape[:2]
    s = max(width / bw, height / bh)
    nw, nh = max(width, int(round(bw * s))), max(height, int(round(bh * s)))
    r = cv2.resize(bg, (nw, nh), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
    x0, y0 = (nw - width) // 2, (nh - height) // 2
    return r[y0:y0 + height, x0:x0 + width]


def plain(color: str, width: int, height: int) -> np.ndarray:
    r, g, b = hex_rgb(color or "#202226")
    return np.tile(np.array([r, g, b], np.float32) / 255.0, (height, width, 1))


class Keyer:
    """Einmal einstellen (Schirmfarbe, Licht), dann je Bild anwenden."""

    def __init__(self, s: dict[str, Any], ref: np.ndarray, bg: np.ndarray, width: int, height: int):
        self.key = s.get("key") or {}
        self.place = s.get("place") or {}
        self.light = float(s.get("light", 0.5))
        self.width, self.height = width, height
        self.cal = calibrate(ref, self.key)
        self.spread_local: float | None = None
        # nur ein grüner oder blauer Rand ist ein Schirm (ein Foto mit orangem Rand ist keiner)
        green = self.cal["cr"] < -8 and self.cal["cb"] < 6
        blue = self.cal["cb"] > 8 and self.cal["cr"] < 6
        if not str(self.key.get("color") or "").startswith("#") and (self.cal["chroma"] < 12 or not (green or blue)):
            raise ValueError("no screen")
        layer, alpha = self.layer(ref)
        self.lp = light_params(layer, alpha, bg, self.light)
        self._bg: np.ndarray | None = None
        self._bg_soft: np.ndarray | None = None

    def cutout(self, img: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Person (Kantenfarbe aus der Person, entgrünt) und Matte in der Größe der Aufnahme."""
        img_f = img.astype(np.float32) / 255.0
        tidy = self.key.get("clean", True)
        h, w = img.shape[:2]
        k = max(3, int(round(min(h, w) * 0.006)) | 1)
        kernel = np.ones((k, k), np.uint8)

        def blend(near: np.ndarray, local: Any, other: Any) -> Any:
            wl = np.clip(near / 0.05, 0.0, 1.0)
            return wl * local[0] + (1.0 - wl) * other[0], wl * local[1] + (1.0 - wl) * other[1]

        # 1. global, 2. weiträumig lokal (Boden und Wand je ihre Farbe), 3. fein an den Kanten. Die ersten beiden
        # schätzen nur die Schirmfarbe: auf halber Größe (ein Viertel der Rechenzeit), die Matte selbst in voller
        half = min(h, w) > 900
        sm = cv2.resize(img, (w // 2, h // 2), interpolation=cv2.INTER_AREA) if half else img
        sm_f = sm.astype(np.float32) / 255.0
        hs, ws = sm.shape[:2]
        ks = max(3, int(round(min(hs, ws) * 0.006)) | 1)
        kernel_s = np.ones((ks, ks), np.uint8)

        def screen_ref_s(a: np.ndarray, factor: int, sigma: float) -> tuple[np.ndarray, Any, np.ndarray, np.ndarray]:
            safe = cv2.erode((a < 0.02).astype(np.uint8), kernel_s).astype(np.float32)
            screen, near = local_color(sm_f, safe, factor, sigma)
            scr, scb = crcb(np.clip(screen * 255.0 + 0.5, 0, 255).astype(np.uint8))
            return screen, (scr, scb), near, safe

        a0 = matte(sm, self.cal, self.key)
        if tidy:
            a0 = clean(a0)
        f1, f2 = (4, 2) if half else (8, 4)
        screen1, ref1, near1, safe1 = screen_ref_s(a0, f1, 0.06)
        ref1 = blend(near1, ref1, (self.cal["cr"], self.cal["cb"]))
        if self.spread_local is None:  # einmal je Auftrag: wie stark der Schirm um seine eigene Farbe streut
            cr, cb = crcb(sm)
            d = np.hypot(cr - ref1[0], cb - ref1[1])[safe1 > 0]
            self.spread_local = max(1.5, float(np.percentile(d, 90))) if d.size > 100 else self.cal["spread"]
        a1 = matte(sm, self.cal, self.key, ref1, self.spread_local)
        if tidy:
            a1 = clean(a1)
        screen2, ref2, near2, _ = screen_ref_s(a1, f2, 0.025)
        ref2 = blend(near2, ref2, ref1)
        wl = np.clip(near2 / 0.05, 0.0, 1.0)[..., None]
        screen = wl * screen2 + (1.0 - wl) * screen1
        if half:
            screen = cv2.resize(screen, (w, h), interpolation=cv2.INTER_LINEAR)
            ref2 = (cv2.resize(ref2[0], (w, h), interpolation=cv2.INTER_LINEAR),
                    cv2.resize(ref2[1], (w, h), interpolation=cv2.INTER_LINEAR))
        a = matte(img, self.cal, self.key, ref2, self.spread_local)
        if tidy:
            a = clean(a)
        a, _, _ = refine_edges(img_f, a, screen)
        a[a < 0.03] = 0.0
        # Farben im Inneren bleiben unberührt (Gesichter!); nur Kantenpixel werden entmischt und entgrünt, mit der
        # Matte vor dem Verkleinern (mit der verkleinerten rechnete das Entmischen aus deckender Haut Grün heraus: roter
        # Rand an Fingern und Wangen)
        fg = unmix(img_f, a, screen)
        fg = despill(fg, a, self.cal, float(self.key.get("spill", 0.6)))
        choke = float(self.key.get("choke", 0.2))
        if choke > 0:  # Rand verkleinern: nimmt den Gegenlicht-Schimmer um Haare und Kanten weg
            r = int(round(choke * 0.02 * min(h, w)))
            if r >= 1:
                a = cv2.erode(a, np.ones((2 * r + 1, 2 * r + 1), np.uint8))
                a = cv2.GaussianBlur(a, (0, 0), max(0.6, r * 0.5))
                a[a < 0.03] = 0.0
        return fg, a

    def layer(self, img: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        fg, a = self.cutout(img)
        return fit_layer(fg, a, self.width, self.height, self.place)

    def frame(self, img: np.ndarray, bg: np.ndarray) -> np.ndarray:
        layer, alpha = self.layer(img)
        layer = apply_light(layer, self.lp)
        # ein stehender Hintergrund wird nur einmal weichgezeichnet (Video: sonst je Bild)
        if self._bg is not bg:
            self._bg, self._bg_soft = bg, (soft_background(bg) if self.light > 0 else None)
        return compose(layer, alpha, bg, self.light, self._bg_soft)


def load_source(s: dict[str, Any]) -> tuple[np.ndarray, float]:
    src = s["source"]
    if is_video(src):
        return video_frame(src, float(s.get("time_s") or 0.0))
    return read_image(src), 0.0


def load_background(s: dict[str, Any], width: int, height: int, t: float = 0.0) -> np.ndarray:
    path = s.get("background")
    if path:
        img = video_frame(path, t)[0] if is_video(path) else read_image(path)
        return fit_background(img, width, height).astype(np.float32) / 255.0
    return plain(s.get("color") or "#202226", width, height)


def target_size(s: dict[str, Any], src: np.ndarray, scale_to: int | None = None) -> tuple[int, int]:
    w, h = int(s.get("width") or 0), int(s.get("height") or 0)
    if not (w and h):
        h, w = src.shape[:2]
    if scale_to and max(w, h) > scale_to:
        f = scale_to / max(w, h)
        w, h = int(round(w * f)), int(round(h * f))
    return max(2, w - w % 2), max(2, h - h % 2)


def preview(s: dict[str, Any]) -> dict[str, Any]:
    t0 = time.time()
    src, dur = load_source(s)
    width, height = target_size(s, src, int(s.get("max_side") or 0) or None)
    # Vorschau verkleinert rechnen: die Aufnahme auf ungefähr die Zielhöhe
    if src.shape[0] > height * 1.2:
        f = height * 1.2 / src.shape[0]
        src = cv2.resize(src, (int(src.shape[1] * f), int(src.shape[0] * f)), interpolation=cv2.INTER_AREA)
    bg = load_background(s, width, height)
    k = Keyer(s, src, bg, width, height)
    if s.get("view") == "matte":
        _, alpha = k.layer(src)
        out = np.repeat(alpha[..., None], 3, axis=2)
    else:
        out = k.frame(src, bg)
    rgb = (out * 255.0 + 0.5).astype(np.uint8)
    (write_png if str(s["out"]).lower().endswith(".png") else write_jpg)(s["out"], rgb)
    return {"width": width, "height": height, "duration_s": dur, "seconds": round(time.time() - t0, 2),
            "screen": "green" if k.cal["green"] else "blue", "key": [round(k.cal["cr"], 1), round(k.cal["cb"], 1)],
            "light": {k2: round(v, 3) for k2, v in k.lp.items()}}


def run_image(s: dict[str, Any]) -> dict[str, Any]:
    src, dur = load_source(s)
    width, height = target_size(s, src)
    bg = load_background(s, width, height)
    k = Keyer(s, src, bg, width, height)
    emit(progress=0.5)
    out = k.frame(src, bg)
    write_png(s["out"], (out * 255.0 + 0.5).astype(np.uint8))
    return {"width": width, "height": height, "duration_s": dur, "screen": "green" if k.cal["green"] else "blue",
            "light": k.lp}


_WORKER: Keyer | None = None
_BG: np.ndarray | None = None


def _init_worker(s: dict[str, Any], ref: np.ndarray, bg_ref: np.ndarray, width: int, height: int) -> None:
    """Jeder Prozess stellt denselben Keyer ein (Schirmfarbe, Licht: aus demselben Bild, also gleich) und hält einen
    stehenden Hintergrund selbst (sonst ginge er mit jedem Bild als 25-MB-Feld hinüber)."""
    global _WORKER, _BG
    cv2.setNumThreads(2)
    _WORKER = Keyer(s, ref, bg_ref, width, height)
    _BG = bg_ref


def _work(job: tuple[np.ndarray, np.ndarray | None]) -> np.ndarray:
    img, bg8 = job
    assert _WORKER is not None and _BG is not None
    bg = _BG if bg8 is None else bg8.astype(np.float32) / 255.0
    return (_WORKER.frame(img, bg) * 255.0 + 0.5).astype(np.uint8)


def run_video(s: dict[str, Any]) -> dict[str, Any]:
    """Ganzes Video freistellen und auf den Hintergrund setzen; Ton bleibt. Bilder in mehreren Prozessen (je Bild in
    2 MP rund 1,6 s auf einem Kern)."""
    import os
    from concurrent.futures import ProcessPoolExecutor
    src_path = s["source"]
    ref, dur = video_frame(src_path, float(s.get("time_s") or 0.0))
    width, height = target_size(s, ref)
    bg_path = s.get("background")
    bg_still = None if is_video(bg_path) else load_background(s, width, height)
    bg_ref = bg_still if bg_still is not None else load_background(s, width, height, 0.0)
    workers = max(1, min(6, (os.cpu_count() or 2) // 2))
    t0 = time.time()
    n = 0
    with av.open(src_path) as c, ProcessPoolExecutor(max_workers=workers, initializer=_init_worker,
                                                     initargs=(s, ref, bg_ref, width, height)) as pool:
        vin = c.streams.video[0]
        fps = Fraction(vin.average_rate or 24).limit_denominator(1001)
        total = int(vin.frames or round(dur * float(fps))) or 1
        ain = c.streams.audio[0] if c.streams.audio else None
        bgc = av.open(bg_path) if bg_still is None else None
        bg_iter = up.frames(bgc) if bgc is not None else None
        with av.open(s["out"], "w", options={"movflags": "+faststart"}) as dst:
            vs = dst.add_stream("libx264", rate=fps)
            vs.width, vs.height, vs.pix_fmt = width, height, "yuv420p"
            vs.options = {"crf": f"{float(s.get('crf', 12)):g}", "preset": "medium"}
            yuv = vc.Yuv709(vs)
            ast = resampler = None
            acount = 0
            rate = 48000
            if ain is not None:
                rate = ain.codec_context.sample_rate or 48000
                ast = dst.add_stream("aac", rate=rate, layout="stereo")
                try:
                    ast.codec_context.bit_rate = 256000
                except (AttributeError, ValueError):
                    pass
                resampler = av.AudioResampler(format="fltp", layout="stereo", rate=rate)
            last_bg: list[np.ndarray | None] = [None]

            def next_bg() -> np.ndarray | None:
                """None = der stehende Hintergrund der Arbeitsprozesse; sonst das nächste Bild des Hintergrund-Videos."""
                nonlocal bgc, bg_iter
                if bg_still is not None:
                    return None
                for _ in range(2):  # Hintergrund-Video läuft mit, ist es kürzer: von vorn
                    for f in bg_iter:
                        last_bg[0] = fit_background(f.to_ndarray(format="rgb24"), width, height)
                        return last_bg[0]
                    bgc.close()
                    bgc = av.open(bg_path)
                    bg_iter = up.frames(bgc)
                return last_bg[0]

            def put_audio(frames: list[Any]) -> None:
                nonlocal acount
                for af in frames:
                    af.pts = acount
                    af.time_base = Fraction(1, rate)
                    acount += af.samples
                    for p in ast.encode(af):
                        dst.mux(p)

            batch: list[tuple[np.ndarray, np.ndarray | None]] = []

            def flush() -> None:
                nonlocal n
                for out in pool.map(_work, batch):
                    vf = yuv(av.VideoFrame.from_ndarray(out, format="rgb24"))
                    vf.pts = n
                    vf.time_base = 1 / fps
                    n += 1
                    for p in vs.encode(vf):
                        dst.mux(p)
                batch.clear()
                emit(progress=min(0.98, n / total))

            streams = [vin] + ([ain] if ain is not None else [])
            for packet in c.demux(*streams):
                for frame in packet.decode():
                    if isinstance(frame, av.VideoFrame):
                        batch.append((up.upright(frame).to_ndarray(format="rgb24"), next_bg()))
                        if len(batch) >= workers * 3:
                            flush()
                    elif ast is not None:
                        put_audio(resampler.resample(frame))
            if batch:
                flush()
            for p in vs.encode(None):
                dst.mux(p)
            if ast is not None:
                put_audio(resampler.resample(None))
                for p in ast.encode(None):
                    dst.mux(p)
        if bgc is not None:
            bgc.close()
    return {"width": width, "height": height, "frames": n, "fps": float(fps), "audio": ain is not None,
            "duration_s": round(n / float(fps), 3), "seconds": round(time.time() - t0, 1), "workers": workers,
            "screen": "green" if calibrate(ref, s.get("key") or {})["green"] else "blue"}


def main() -> None:
    cmd, path = sys.argv[1], sys.argv[2]
    s = json.loads(Path(path).read_text(encoding="utf-8"))
    try:
        if cmd == "preview":
            emit(result=preview(s))
        elif cmd == "run":
            emit(result=run_video(s) if s.get("output") == "video" else run_image(s))
        else:
            raise ValueError(f"unknown command {cmd}")
    except Exception as e:  # noqa: BLE001 - der Server liest die Meldung
        emit(error=f"{type(e).__name__}: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
