"""Lippen und Augen eines MiniMax-Clips in seine finalisierte Fassung einsetzen (seit 1.9.15, finalize.py), nur CPU.

NVIDIAs Refiner zeichnet mit den vollen Stufen am schärfsten, hält dabei aber Mund und Lider fast still. Der Clip selbst
(„Bestes Bild“, sanfte Stufen) stammt aus demselben ersten Durchgang und bewegt sie richtig. Beide Fassungen liegen fast
deckungsgleich; der Kopf sitzt stellenweise bis 0,13 Augenabstände versetzt. Deshalb legt der dichte optische Fluss (DIS)
die neue Fassung je Bild an den Kopf des Clips an, und Mund mit Kinn und beide Augen kommen unverändert aus dem Clip. Im
Mund- und Augenbereich, wo sich beide Fassungen wirklich unterscheiden, wird der Fluss aus der Umgebung ergänzt. Gemischt
wird mit einer Laplace-Pyramide: grobe Helligkeit geht weich über, feine Zeichnung auf kurzem Weg.

Gemessen an zwei Clips (5,2 s, 1920 × 1056): Mund und Augen wandern gegen die Haut daneben im Mittel um 0,1 bis 0,3 % des
Augenabstands (umgekehrt angelegt waren es 2 bis 4 %), rund 30 s je Clip.

    python -I lips_tool.py <neue Fassung> <Clip> <Ausgabe.mkv>

Läuft im ComfyUI-venv (OpenCV, PyAV) als eigener Prozess: Fortschritt als Zeilen „P 0.42“, zuletzt eine JSON-Zeile. Ohne
Gesicht schreibt es nichts (faces = 0).
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Iterator

import av
import cv2
import numpy as np

YUNET = Path(__file__).with_name("face_detection_yunet_2023mar.onnx")
WORKERS = max(2, min(4, (os.cpu_count() or 4) // 2))
WORK_EYES = 110.0        # Augenabstand in Pixeln, bei dem der Fluss gerechnet wird
MIN_EYES = 12.0          # kleinere Gesichter bleiben, wie die neue Fassung sie zeichnet
MAX_FACES = 6
MIN_FRAMES = 8           # so lange muss ein Gesicht zu sehen sein
GAP = 10                 # so viele Bilder ohne Treffer überbrückt eine Spur
FADE = 4                 # Bilder zum Ein- und Ausblenden, wenn ein Gesicht mitten im Clip kommt oder geht
KEEP = 4                 # der geglättete Fluss reicht in einem Viertel seiner Rechengröße
NEAR = (0.30, 0.65)      # bis hier (Augenabstände neben Mund und Augen) gilt der feine Fluss, danach nur noch der ruhige


def frames(path: str) -> Iterator[np.ndarray]:
    """Bilder als BGR, wie finish-tela sie liest (dieselbe Farbumrechnung für beide Fassungen)."""
    with av.open(path) as c:
        s = c.streams.video[0]
        s.thread_type = "AUTO"
        for f in c.decode(s):
            yield f.to_ndarray(format="bgr24")


# ------------------------------------------------------------------------------------------------------- Gesichter

def _eyes(p: np.ndarray) -> float:
    """Augenabstand; im Profil rücken die Augen zusammen, dann zählt die Breite des Gesichts."""
    return max(float(np.linalg.norm(p[4:6] - p[6:8])), 0.34 * float(p[2]))


def tracks(path: str) -> tuple[list[dict[str, Any]], int, tuple[int, int]]:
    """Gesichter des Clips als Spuren: je Spur Punkte (YuNet: Kasten, Augen, Nase, Mundwinkel) und Gewicht je Bild."""
    det, open_, done, n, size = None, [], [], 0, (0, 0)
    for f in frames(path):
        h, w = f.shape[:2]
        if det is None:
            size = (w, h)
            det = cv2.FaceDetectorYN.create(str(YUNET), "", (w // 2, h // 2), 0.6)
        _, found = det.detect(cv2.resize(f, (w // 2, h // 2), interpolation=cv2.INTER_AREA))
        faces = sorted((r[:14] * 2 for r in (found if found is not None else [])), key=lambda r: -r[2] * r[3])
        for r in faces:
            mid = r[:2] + r[2:4] / 2
            best, dist = None, 1e9
            for t in open_:
                i, q = t["last"]
                if i == n:
                    continue
                d = float(np.linalg.norm(q[:2] + q[2:4] / 2 - mid))
                if d < dist and d < 0.6 * max(q[2], r[2]) and 0.55 < r[2] / max(q[2], 1e-3) < 1.8:
                    best, dist = t, d
            if best is None:
                best = {"at": [], "p": []}
                open_.append(best)
            best["at"].append(n)
            best["p"].append(r)
            best["last"] = (n, r)
        done += [t for t in open_ if n - t["last"][0] > GAP]
        open_ = [t for t in open_ if n - t["last"][0] <= GAP]
        n += 1
    out = []
    kernel = cv2.getGaussianKernel(5, 1.0).ravel()   # Zittern der Punkte dämpfen, Bewegung halten
    for t in done + open_:
        if len(t["at"]) < min(MIN_FRAMES, max(1, n // 3)):
            continue
        at, a = np.array(t["at"]), np.array(t["p"], dtype=np.float64)
        # Fast der ganze Clip: bis zu den Rändern verlängern; sonst gilt die Spur, solange das Gesicht zu sehen ist
        lo = 0 if at[0] <= GAP else int(at[0])
        hi = n - 1 if at[-1] >= n - 1 - GAP else int(at[-1])
        full = np.stack([np.interp(np.arange(lo, hi + 1), at, a[:, k]) for k in range(14)], 1)
        pad = np.pad(full, ((2, 2), (0, 0)), mode="edge")
        pts = np.stack([np.convolve(pad[:, k], kernel, "valid") for k in range(14)], 1)
        eyes = float(np.median([_eyes(p) for p in pts]))
        if eyes < MIN_EYES:
            continue
        idx = np.arange(lo, hi + 1)
        gew = np.ones(len(idx), np.float32)
        if lo > 0:
            gew = np.minimum(gew, (idx - lo + 1) / (FADE + 1))
        if hi < n - 1:
            gew = np.minimum(gew, (hi - idx + 1) / (FADE + 1))
        out.append({"lo": lo, "hi": hi, "p": pts, "w": gew, "eyes": eyes})
    out.sort(key=lambda t: -t["eyes"] * (t["hi"] - t["lo"] + 1))
    return out[:MAX_FACES], n, size


# ------------------------------------------------------------------------------------------------------- Mischen

def crop(p: np.ndarray, w: int, h: int, wide: tuple[float, float] = (3.4, 3.8)) -> tuple[int, int, int, int, float]:
    """Kopf samt Rand; Seiten als Vielfache von 8."""
    n, e = p[8:10], _eyes(p)
    x0, x1 = max(0, int(n[0] - wide[0] * e)), min(w, int(n[0] + wide[0] * e))
    y0, y1 = max(0, int(n[1] - wide[1] * e)), min(h, int(n[1] + wide[1] * e))
    return x0, y0, x0 + (x1 - x0) // 8 * 8, y0 + (y1 - y0) // 8 * 8, e


def mask(shape: tuple[int, int], p: np.ndarray) -> np.ndarray:
    """1 = Clip. Mund samt Kinn als Ellipse in der Achse Augenmitte -> Mundmitte, dazu beide Augen."""
    h, w = shape
    er, el, _, mr, ml = [p[4 + 2 * i:6 + 2 * i] for i in range(5)]
    e = _eyes(p)
    mid = (mr + ml) / 2
    ax = mid - (er + el) / 2
    ang = float(np.degrees(np.arctan2(ax[1], ax[0])) - 90)
    m = np.zeros((h, w), np.float32)
    c = mid + ax / (np.linalg.norm(ax) + 1e-6) * 0.30 * e      # samt Kieferrand, sonst bliebe der Kiefer stehen
    cv2.ellipse(m, (tuple(map(float, c)), (float(2.05 * e), float(1.75 * e)), ang), 1.0, -1, cv2.LINE_AA)
    for q in (er, el):
        cv2.ellipse(m, (tuple(map(float, q)), (float(0.78 * e), float(0.46 * e)), ang), 1.0, -1, cv2.LINE_AA)
    return m


def flow(s: np.ndarray, b: np.ndarray, p: np.ndarray) -> tuple[tuple[int, int, int, int, float], np.ndarray] | None:
    """Geglätteter Fluss Clip (s) -> neue Fassung (b) im Kopfausschnitt, in vollen Pixeln, verkleinert abgelegt. Mund und
    Augen zählen nicht mit, dort ergänzt ihn die Umgebung; wo die Fassungen nicht zueinander passen, zählt er kaum. Fein
    folgt er nur der Haut neben Mund und Augen (dort säße sonst eine Naht). Im Haar zeichnen beide Fassungen andere
    Strähnen, der Fluss sprang dort zwischen ihnen und drehte sie zu Wirbeln wie Astlöchern: Dort zählt der ruhige Fluss,
    aus dem Ausreißer herausfallen."""
    h, w = s.shape[:2]
    x0, y0, x1, y1, e = box = crop(p, w, h)
    if x1 - x0 < 48 or y1 - y0 < 48:
        return None
    k = min(1.0, WORK_EYES / e)
    m = mask((h, w), p)[y0:y1, x0:x1]
    cs, cb = (cv2.resize(cv2.cvtColor(v[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY), None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
              for v in (s, b))
    ch, cw = cs.shape
    f = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM).calc(cs, cb, None)
    e *= k
    m = cv2.resize(m, (cw, ch), interpolation=cv2.INTER_AREA)
    away = cv2.distanceTransform((m < 0.5).astype(np.uint8), cv2.DIST_L2, 3) / e    # Abstand zu Mund und Augen
    near = np.clip((NEAR[1] - away) / (NEAR[1] - NEAR[0]), 0, 1)
    g = (1 - cv2.dilate(m, None, iterations=max(1, int(0.06 * e)))).clip(0, 1)
    yy, xx = np.mgrid[0:ch, 0:cw].astype(np.float32)
    fits = cv2.remap(cb, xx + f[..., 0], yy + f[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    miss = cv2.GaussianBlur(np.abs(fits.astype(np.float32) - cs.astype(np.float32)), (0, 0), 3)
    g = g * np.exp(-(miss / 14.0) ** 2) + 1e-4
    lay = np.dstack([f[..., 0] * g, f[..., 1] * g, g])
    fine = cv2.GaussianBlur(lay, (0, 0), max(0.8, 0.10 * e))   # fein auf der Haut, grob als Ergänzung unter Mund und Augen
    sw, sh = max(2, cw // KEEP), max(2, ch // KEEP)
    low, wide = cv2.resize(lay, (sw, sh), interpolation=cv2.INTER_AREA), max(0.8, 0.42 * e / KEEP)
    calm = None
    for _ in range(3):      # Mittel über die Umgebung, danach ohne alles, was stark davon abweicht
        keep = low if calm is None else low * np.exp(-(np.linalg.norm(
            low[..., :2] / low[..., 2:] - calm, axis=2, keepdims=True) / (0.03 * e)) ** 2) + 1e-6
        mean = cv2.GaussianBlur(keep, (0, 0), wide)
        calm = mean[..., :2] / np.maximum(mean[..., 2:], 1e-6)
    fine = cv2.resize(fine, (sw, sh), interpolation=cv2.INTER_AREA)
    v = np.clip(fine[..., 2:] / 0.35, 0, 1) * cv2.resize(near, (sw, sh), interpolation=cv2.INTER_AREA)[..., None]
    fine = fine[..., :2] / fine[..., 2:]
    # Eine Hand am Gesicht, Haar vor der Wange: auch nah zählt der feine Fluss nur, solange er zum ruhigen passt
    v = v * np.exp(-(np.linalg.norm(fine - calm, axis=2, keepdims=True) / (0.05 * e)) ** 2)
    v = cv2.GaussianBlur(v, (0, 0), max(0.8, 0.08 * e / KEEP))[..., None]
    out = v * fine + (1 - v) * calm
    return box, (out / k).astype(np.float32)


def blend(base: np.ndarray, clip: np.ndarray, m: np.ndarray, e: float, levels: int = 5) -> np.ndarray:
    """Laplace-Mischung im Ausschnitt um das Gesicht: m = 1 nimmt den Clip."""
    ys, xs = np.where(m > 0)
    if not len(ys):
        return base
    r, f = int(e * 1.2) + 8, 2 ** levels
    y0, y1 = max(0, ys.min() - r), min(m.shape[0], ys.max() + r)
    x0, x1 = max(0, xs.min() - r), min(m.shape[1], xs.max() + r)
    while levels > 1 and min(y1 - y0, x1 - x0) < 2 * f:
        levels, f = levels - 1, f // 2
    hh, ww = (y1 - y0) // f * f, (x1 - x0) // f * f
    if hh < f or ww < f:
        return base
    a, b = (v[y0:y0 + hh, x0:x0 + ww].astype(np.float32) for v in (base, clip))
    g = cv2.GaussianBlur(m[y0:y0 + hh, x0:x0 + ww], (0, 0), max(1.5, e * 0.05))
    ga, gb, gm = [a], [b], [g]
    for _ in range(levels):
        ga.append(cv2.pyrDown(ga[-1]))
        gb.append(cv2.pyrDown(gb[-1]))
        gm.append(cv2.pyrDown(gm[-1]))
    out = ga[-1] * (1 - gm[-1][..., None]) + gb[-1] * gm[-1][..., None]
    for i in range(levels - 1, -1, -1):
        s = (ga[i].shape[1], ga[i].shape[0])
        la, lb = ga[i] - cv2.pyrUp(ga[i + 1], dstsize=s), gb[i] - cv2.pyrUp(gb[i + 1], dstsize=s)
        out = cv2.pyrUp(out, dstsize=s) + la * (1 - gm[i][..., None]) + lb * gm[i][..., None]
    base[y0:y0 + hh, x0:x0 + ww] = np.clip(out, 0, 255).astype(np.uint8)
    return base


def _edge(box: tuple[int, int, int, int, float], w: int, h: int) -> np.ndarray:
    """Am Rand des Ausschnitts läuft der Versatz aus, nicht am Bildrand."""
    x0, y0, x1, y1, e = box
    ch, cw = y1 - y0, x1 - x0
    r = max(8, int(0.5 * e))
    rx, ry = np.minimum(np.arange(cw), np.arange(cw)[::-1]), np.minimum(np.arange(ch), np.arange(ch)[::-1])
    if x0 == 0:
        rx[: cw // 2] = r
    if y0 == 0:
        ry[: ch // 2] = r
    if x1 >= w - 8:
        rx[cw // 2:] = r
    if y1 >= h - 8:
        ry[ch // 2:] = r
    t = np.minimum.outer(np.clip(ry / r, 0, 1), np.clip(rx / r, 0, 1)).astype(np.float32)
    return t * t * (3 - 2 * t)


def compose(b: np.ndarray, s: np.ndarray, faces: list[dict[str, Any]]) -> np.ndarray:
    """Ein Bild: neue Fassung an die Köpfe des Clips anlegen, dann Mund und Augen des Clips einsetzen. `faces`: je Gesicht
    Punkte p, Gewicht w und die Flüsse der Nachbarbilder (leicht über die Zeit geglättet, auf gemeinsamer Fläche)."""
    h, w = b.shape[:2]
    if not faces:
        return b
    boxes = [f["box"] for f in faces]
    X0, Y0 = min(q[0] for q in boxes), min(q[1] for q in boxes)
    X1, Y1 = max(q[2] for q in boxes), max(q[3] for q in boxes)
    move, total = np.zeros((Y1 - Y0, X1 - X0, 2), np.float32), np.zeros((Y1 - Y0, X1 - X0), np.float32)
    for f in faces:
        x0, y0, x1, y1, _ = f["box"]
        mix, sumw = np.zeros((y1 - y0, x1 - x0, 2), np.float32), np.zeros((y1 - y0, x1 - x0), np.float32)
        for g, near in zip((0.25, 0.5, 0.25), f["near"]):
            if near is None:
                continue
            (a0, c0, a1, c1, _e), small = near
            full = cv2.resize(small, (a1 - a0, c1 - c0), interpolation=cv2.INTER_CUBIC)
            u0, v0, u1, v1 = max(x0, a0), max(y0, c0), min(x1, a1), min(y1, c1)
            if u1 <= u0 or v1 <= v0:
                continue
            mix[v0 - y0:v1 - y0, u0 - x0:u1 - x0] += g * full[v0 - c0:v1 - c0, u0 - a0:u1 - a0]
            sumw[v0 - y0:v1 - y0, u0 - x0:u1 - x0] += g
        t = _edge(f["box"], w, h) * f["w"]
        sl = (slice(y0 - Y0, y1 - Y0), slice(x0 - X0, x1 - X0))
        move[sl] += mix / np.maximum(sumw, 1e-6)[..., None] * t[..., None]
        total[sl] += t
    move /= np.maximum(total, 1.0)[..., None]          # überlappende Köpfe teilen sich den Versatz
    yy, xx = np.mgrid[Y0:Y1, X0:X1].astype(np.float32)
    res = b.copy()
    res[Y0:Y1, X0:X1] = cv2.remap(b, xx + move[..., 0], yy + move[..., 1], cv2.INTER_LANCZOS4,
                                  borderMode=cv2.BORDER_REPLICATE)
    for f in faces:
        res = blend(res, s, mask((h, w), f["p"]) * f["w"], f["box"][4])
    return res


# ------------------------------------------------------------------------------------------------------- Ablauf

def run(new: str, clip: str, out: str) -> dict[str, Any]:
    sys.path.insert(0, str(Path(__file__).resolve().parent / "comfy_nodes"))
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import nvai_video
    import video_tools

    t0 = time.time()
    found, n, size = tracks(clip)
    if not found:
        return {"faces": 0, "frames": n, "seconds": round(time.time() - t0, 1)}
    print("P 0.15", flush=True)
    with av.open(new) as c:
        v = c.streams.video[0]
        rate = v.average_rate or v.guessed_rate or 24
        if (v.codec_context.width, v.codec_context.height) != size:
            raise SystemExit(f"size {v.codec_context.width}x{v.codec_context.height} != {size[0]}x{size[1]}")
    audio = video_tools._audio_all(new, 48000)

    def flows(i: int, b: np.ndarray, s: np.ndarray) -> list[Any]:
        return [flow(s, b, t["p"][i - t["lo"]]) if t["lo"] <= i <= t["hi"] else None for t in found]

    def finish(i: int, b: np.ndarray, s: np.ndarray, before: Any, here: list[Any], after: Any) -> np.ndarray:
        faces = []
        for k, t in enumerate(found):
            if here[k] is None:
                continue
            j = i - t["lo"]
            faces.append({"p": t["p"][j], "w": float(t["w"][j]), "box": here[k][0],
                          "near": (before[k] if before else None, here[k], after[k] if after else None)})
        return compose(b, s, faces)

    done = 0
    with nvai_video.MasterWriter(out, size[0], size[1], rate, 48000 if audio is not None else 0,
                                 2 if audio is not None else 0) as writer, ThreadPoolExecutor(WORKERS) as pool:
        jobs: deque = deque()      # (Bild, neue Fassung, Clip, Fluss als Future), in Reihenfolge
        ready: deque = deque()     # fertige Bilder als Future
        before = None

        def step(last: bool) -> None:
            nonlocal before
            i, b, s, fl = jobs.popleft()
            here = fl.result()
            after = None if last else jobs[0][3].result()
            ready.append(pool.submit(finish, i, b, s, before, here, after))
            before = here

        def write(limit: int) -> None:
            nonlocal done
            while len(ready) > limit:
                writer.add_frame(cv2.cvtColor(ready.popleft().result(), cv2.COLOR_BGR2RGB))
                done += 1
                if done % 6 == 0:
                    print(f"P {0.15 + 0.85 * done / max(n, 1):.3f}", flush=True)

        for i, (b, s) in enumerate(zip(frames(new), frames(clip))):
            jobs.append((i, b, s, pool.submit(flows, i, b, s)))
            if len(jobs) > WORKERS + 1:
                step(False)
            write(WORKERS)
        while jobs:
            step(len(jobs) == 1)
            write(WORKERS)
        write(0)
        if audio is not None:
            writer.add_audio(np.ascontiguousarray(audio[:, : int(round(done / float(rate) * 48000))], dtype=np.float32))
    return {"faces": len(found), "frames": done, "eyes_px": [round(t["eyes"]) for t in found],
            "seconds": round(time.time() - t0, 1)}


if __name__ == "__main__":
    cv2.setNumThreads(2)
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    print(json.dumps(run(sys.argv[1], sys.argv[2], sys.argv[3])))
