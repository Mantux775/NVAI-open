"""Produktdruck wiederherstellen (Product Text Restore, seit 2.12.2026) im ComfyUI-venv (OpenCV, numpy, PyAV).

Video lesen, den Druck der Vorlage verfolgen und auf die eigene Fläche des Clips legen (ptr_core), das Ergebnis mit dem
Originalton schreiben, dazu eine kleine Vorschau der Verfolgung (grüne Umrandung = gefunden, orange = unsicher).
Fortschritt als JSON-Zeilen {"progress": 0..1} und {"log": "..."}, am Ende {"result": {...}} oder {"error": "..."}.

Aufruf: python -I ptr_tools.py run <einstellungen.json>
"""
from __future__ import annotations

import json
import re
import sys
import time
from fractions import Fraction
from pathlib import Path

import av
import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I lässt den eigenen Ordner weg; ptr_core liegt hier
import ptr_core as core  # noqa: E402
import upright as up  # noqa: E402
import video_color as vc  # noqa: E402

# Die Bilder liegen als 8 Bit im Speicher (ein 4K-Clip mit 121 Bildern: 3 GB), verfolgt wird auf einer Kopie mit
# höchstens TRACK_PIXELS (rund 1080p), eingesetzt in voller Größe.
MAX_PIXELS = 8_900_000           # bis 4096 × 2160
TRACK_PIXELS = 2_100_000
PREVIEW_WIDTH = 640


def emit(**kw: object) -> None:
    print(json.dumps(kw), flush=True)


def _imread(path: str, flags: int) -> np.ndarray | None:
    """Wie cv2.imread, auch für Pfade mit Umlauten und Sonderzeichen (OpenCV öffnet sie unter Windows nicht; Studio-
    Projekte wie „Music Clip – Hanging Eleven“ brachen sonst ab, 7.12.2026)."""
    try:
        data = np.fromfile(path, dtype=np.uint8)
    except OSError:
        return None
    return cv2.imdecode(data, flags) if data.size else None


def read_rgb(path: str) -> np.ndarray:
    img = _imread(path, cv2.IMREAD_COLOR)
    if img is None:
        raise RuntimeError(f"cannot read {path}")
    return cv2.cvtColor(img, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0


def read_video(path: str) -> tuple[np.ndarray, Fraction, list]:
    """Alle Bilder als uint8 RGB in einem Feld, dazu Bildrate und Tonspur."""
    w, h = up.size(path)
    with av.open(path) as c:
        vs = c.streams.video[0]
        rate = vs.average_rate or Fraction(24)
        n_hint = vs.frames or 0
        if w * h > MAX_PIXELS:
            raise RuntimeError(f"too large: {w} x {h}")
        frames = np.empty((max(n_hint, 1), h, w, 3), np.uint8)
        n = 0
        for fr in up.frames(c):
            if n >= len(frames):
                frames = np.concatenate([frames, np.empty((max(16, n // 4), h, w, 3), np.uint8)])
            frames[n] = fr.to_ndarray(format="rgb24")
            n += 1
    with av.open(path) as c:
        audio = list(c.decode(audio=0)) if c.streams.audio else []
    return frames[:n], rate, audio


COPY_AUDIO = ("aac", "mp3")   # passt unverändert ins MP4 und spielt im Browser


def write_video(path: str, frames: np.ndarray, rate: Fraction, audio: list, crf: str = "12",
                audio_src: str | None = None) -> None:
    """Bild als H.264. Ton: die Pakete der Quelle unverändert (keine zweite Kodierung, gleiche Länge), wenn MP4 sie
    trägt; sonst neu als AAC und so gekürzt, dass er nicht über das letzte Bild hinausreicht. Ein längerer Ton machte
    den Clip im Studio um 8-30 ms länger als sein letztes Bild."""
    n, h, w = frames.shape[:3]
    seconds = n / float(rate)
    out = av.open(path, "w", options={"movflags": "+faststart"})
    src = av.open(audio_src) if audio_src else None
    try:
        vs = out.add_stream("libx264", rate=rate)
        vs.width, vs.height, vs.pix_fmt = w, h, "yuv420p"
        vs.options = {"crf": crf, "preset": "medium"}
        yuv = vc.Yuv709(vs)
        a_in = src.streams.audio[0] if src is not None and src.streams.audio else None
        copy = a_in is not None and a_in.codec_context.name in COPY_AUDIO
        if copy:
            ast = out.add_stream_from_template(a_in)                     # vor dem ersten Paket anlegen
        else:
            ast = out.add_stream("aac", rate=audio[0].sample_rate) if audio else None
        for t in range(n):
            vf = av.VideoFrame.from_ndarray(np.ascontiguousarray(frames[t]), format="rgb24")
            for pkt in vs.encode(yuv(vf)):
                out.mux(pkt)
        for pkt in vs.encode():
            out.mux(pkt)
        if copy:
            for pkt in src.demux(a_in):
                if pkt.dts is None:
                    continue
                if pkt.pts is not None and float(pkt.pts * a_in.time_base) >= seconds:
                    break                                                # nichts nach dem letzten Bild
                pkt.stream = ast
                out.mux(pkt)
        elif ast is not None:
            sr = audio[0].sample_rate
            budget = int(seconds * sr) - 1024                            # AAC füllt am Ende bis zu 1024 Werte auf
            used = 0
            for af in audio:
                if used + af.samples > budget:
                    break
                used += af.samples
                af.pts = None
                for pkt in ast.encode(af):
                    out.mux(pkt)
            for pkt in ast.encode():
                out.mux(pkt)
    finally:
        out.close()
        if src is not None:
            src.close()


def write_preview(path: str, frames: np.ndarray, trk: dict, rate: Fraction, boxes: dict | None = None) -> None:
    n, h, w = frames.shape[:3]
    pw = min(PREVIEW_WIDTH, w) // 2 * 2
    ph = max(2, round(h * pw / w / 2) * 2)
    out = av.open(path, "w", options={"movflags": "+faststart"})
    vs = out.add_stream("libx264", rate=rate)
    vs.width, vs.height, vs.pix_fmt = pw, ph, "yuv420p"
    vs.options = {"crf": "23", "preset": "veryfast"}
    yuv = vc.Yuv709(vs)
    # die Lage in die Größe der Vorschau umrechnen
    pv = np.diag([pw / w, ph / h, 1.0])
    ptrk = {**trk, "H": [None if H is None else pv @ H for H in trk["H"]]}
    # die Suchbereiche hellblau, in der Einstellung, für die sie gelten (wie im ComfyUI-Knoten)
    shot_box: dict[int, tuple] = {}
    for s0, s1 in trk.get("shots", [(0, n)]):
        f = next((f for f in sorted(boxes or {}) if s0 <= f < s1), None)
        if f is None:
            continue
        b = boxes[f]
        corners = ((int(round(b[0] * pw / w)), int(round(b[1] * ph / h))),
                   (int(round(b[2] * pw / w)), int(round(b[3] * ph / h))))
        for t in range(s0, s1):
            shot_box[t] = corners
    for t in range(n):
        small = cv2.resize(frames[t], (pw, ph), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
        img = core.draw_track_frame(small, ptrk, t)
        if t in shot_box:
            img = np.ascontiguousarray(img)
            cv2.rectangle(img, shot_box[t][0], shot_box[t][1], (0.0, 0.85, 1.0), 2)
        for pkt in vs.encode(yuv(av.VideoFrame.from_ndarray(core._u8(img), format="rgb24"))):
            out.mux(pkt)
    for pkt in vs.encode():
        out.mux(pkt)
    out.close()


def run(cfg: dict) -> dict:
    logs: list[str] = []

    def log(msg: str) -> None:
        logs.append(str(msg))
        emit(log=str(msg))

    emit(progress=0.0)
    frames, rate, audio = read_video(cfg["video"])
    n, h, w = frames.shape[:3]
    ref = read_rgb(cfg["reference"])
    mask = None
    if cfg.get("mask"):
        m = _imread(cfg["mask"], cv2.IMREAD_GRAYSCALE)
        if m is None:
            raise RuntimeError(f"cannot read {cfg['mask']}")
        if m.shape[:2] != ref.shape[:2]:
            m = cv2.resize(m, (ref.shape[1], ref.shape[0]), interpolation=cv2.INTER_LINEAR)
        mask = (m > 127).astype(np.float32)
        if mask.sum() < 64:
            mask = None
    emit(progress=0.02)

    t0 = time.time()
    # verfolgen auf einer verkleinerten Gleitkomma-Kopie, die Lage danach auf die volle Größe hochrechnen
    k = min(1.0, (TRACK_PIXELS / float(w * h)) ** 0.5)
    tw, th = max(16, round(w * k / 2) * 2), max(16, round(h * k / 2) * 2)
    small = np.empty((n, th, tw, 3), np.float32)
    for t in range(n):
        small[t] = (cv2.resize(frames[t], (tw, th), interpolation=cv2.INTER_AREA) if k < 1.0 else frames[t]) / 255.0
    # Suchbereiche je Einstellung (Bild -> [x0, y0, x1, y1] in Pixeln des Videos), auf die Verfolgungsgröße
    boxes_px = {int(f_): [float(v) for v in b_] for f_, b_ in (cfg.get("search_boxes") or {}).items()}
    regions = {f_: (b_[0] * tw / w, b_[1] * th / h, b_[2] * tw / w, b_[3] * th / h) for f_, b_ in boxes_px.items()}
    trk = core.track(small, ref, track_mask=mask, smooth=float(cfg.get("smooth", 1.0)),
                     min_confidence=float(cfg.get("min_fit", 0.35)),
                     progress=lambda d, tot: emit(progress=0.02 + 0.58 * d / max(tot, 1)), log=log,
                     regions=regions or None)
    del small
    up = np.diag([w / tw, h / th, 1.0])
    trk["H"] = [None if H is None else up @ H for H in trk["H"]]
    trk["frame_shape"] = (h, w)
    t1 = time.time()
    found = sum(1 for H in trk["H"] if H is not None)
    stats: dict = {}
    core.render(frames, ref, trk, restore_mask=mask, soften=float(cfg.get("soften", 1.0)),
                progress=lambda d, tot: emit(progress=0.60 + 0.30 * d / max(tot, 1)), log=log,
                inplace=True, keep_alphas=False, stats=stats, area=str(cfg.get("area", "label")))
    restored = int(stats.get("restored", 0))
    t2 = time.time()
    emit(progress=0.92)
    write_video(cfg["out"], frames, rate, audio, audio_src=cfg["video"])
    if cfg.get("preview"):
        emit(progress=0.97)
        write_preview(cfg["preview"], frames, trk, rate, boxes_px)
    # je Einstellung: wo der Druck gefunden wurde, welche der Clip schon richtig zeichnet (bleibt), wo ein
    # Suchbereich lag; die Oberfläche zeigt daraus, wo noch einer fehlt
    kept = set()
    for line in logs:
        m = re.search(r"frames (\d+)-(\d+): the clip already draws the print right", line)
        if m:
            kept.add((int(m.group(1)), int(m.group(2)) + 1))
    shot_list = [{"a": int(a), "b": int(b), "found": sum(1 for t in range(a, b) if trk["H"][t] is not None),
                  "kept": (int(a), int(b)) in kept, "box": any(a <= f_ < b for f_ in boxes_px)}
                 for a, b in trk["shots"]]
    return {"frames": n, "width": w, "height": h, "fps": float(rate), "shots": len(trk["shots"]),
            "found": found, "restored": restored, "track_s": round(t1 - t0, 1), "apply_s": round(t2 - t1, 1),
            "shot_list": shot_list, "log": logs[-30:]}


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] != "run":
        emit(error="usage: ptr_tools.py run <settings.json>")
        return 2
    cfg = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    try:
        emit(result=run(cfg))
        return 0
    except (RuntimeError, ValueError, av.error.FFmpegError) as e:
        emit(error=str(e))
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
