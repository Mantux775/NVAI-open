"""Gesichtsdurchgang mit dem Videomodell (seit 1.8.7): ein Gesicht verfolgen, einen ruhigen Ausschnitt schneiden, nach dem
Nachrechnen nur das Gesicht zurücksetzen. Läuft wie face_tools.py im Python von ComfyUI (OpenCV, NumPy); Gesichter findet
YuNet (face_detection_yunet_2023mar.onnx, MIT, Shiqi Yu). Übernommen aus dem H3-Gesichtsdurchgang des Nebenprojekts
(enge Maske Brauen bis Kinn, keine Ausrichtung je Bild, neues Detail über ±2 Bilder geglättet, eine Farbangleichung für den
ganzen Clip) und erweitert nach „Fixed FaceRefine when upscaling with regenerate“: Ausschnitt 3 × Gesichtsgröße auf
768 × 768, Deckkraft je Gesichtsgröße (1,0 bis 30 px, 0,6 ab 120 px).

    python face_pass_tools.py crop <video> <ordner> [--size 0] [--factor 0] [--face 0] [--region auto|mouth|face]
                                   [--max-side 1024] [--max-pf 0]
        → <ordner>/crops.mp4 (verlustfrei), track.json, audio.wav; JSON mit Gesichtsgröße, Bildzahl und gewählter
          Größe. auto: unter 150 px das ganze Gesicht (Faktor 3, 768), sonst nur der Mund. Der Mund wird seit 1.11.0 neu
          gezeichnet: Faktor 1,4, 1024 px (kleiner, wenn --max-side oder --max-pf es verlangen), dazu mask.mp4 mit weißem
          Mundbereich in den Abschnitten, in denen er sich bewegt; bewegt er sich nie, bleibt es beim alten Weg ohne Maske
    python face_pass_tools.py paste <video> <crops_neu.mp4> <track.json> <aus.mp4> [--region face|mouth]
                                    [--opacity auto|0.6 …] [--smoothing 1] [--no-chroma-gain] [--audio <datei>] [--match-lips]
        → das Video mit eingesetztem Gesicht bzw. Mund, Ton aus <video> oder --audio
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np

# läuft mit python -I, der eigene Ordner fehlt dort im Suchpfad (upright, video_color); hinten anhängen, nichts verdecken
sys.path.append(str(Path(__file__).resolve().parent))

YUNET = Path(__file__).with_name("face_detection_yunet_2023mar.onnx")


def read_frames(path: str) -> tuple[list[np.ndarray], float]:
    """Alle Bilder in RGB, aufrecht. Mit PyAV statt cv2.VideoCapture (seit 1.9.16): OpenCV übergeht die Farbangabe der
    Datei und las HD-Clips nach BT.601 (Abweichung bis 20 von 255)."""
    import av
    import upright as up
    with av.open(path) as c:
        stream = c.streams.video[0]
        stream.thread_type = "AUTO"
        fps = float(stream.average_rate or 24)
        out = [f.to_ndarray(format="rgb24") for f in up.frames(c)]
    if not out:
        raise SystemExit(f"keine Bilder in {path}")
    return out, float(fps)


def write_video(frames: list[np.ndarray], fps: float, out: str, lossless: bool, audio_from: str | None = None,
                crf: int = 12) -> None:
    """RGB-Bilder als H.264-MP4 über PyAV (seit 1.8.7 statt ffmpeg im Suchpfad, das nicht jeder Rechner hat);
    verlustfrei als yuv444p mit CRF 0. Ton aus `audio_from`: AAC und MP3 werden kopiert, alles andere zu AAC."""
    import av
    import video_color as vc
    from fractions import Fraction
    h, w = frames[0].shape[:2]
    w2, h2 = w - w % 2, h - h % 2
    opts = {} if lossless else {"movflags": "+faststart"}
    with av.open(out, "w", options=opts) as box:
        vs = box.add_stream("libx264", rate=Fraction(fps).limit_denominator(1001))
        vs.width, vs.height = w2, h2
        vs.pix_fmt = "yuv444p" if lossless else "yuv420p"
        vs.options = {"crf": "0" if lossless else str(crf), "preset": "veryfast" if lossless else "medium"}
        yuv = vc.Yuv709(vs)
        src = av.open(audio_from) if audio_from else None
        a_in = src.streams.audio[0] if src is not None and src.streams.audio else None
        a_out, resampler = None, None
        if a_in is not None:
            if a_in.codec_context.name in ("aac", "mp3"):
                a_out = box.add_stream_from_template(a_in)
            else:
                a_out = box.add_stream("aac", rate=48000)
                a_out.layout = "stereo"
                resampler = av.AudioResampler(format="fltp", layout="stereo", rate=48000)
        for f in frames:
            frame = av.VideoFrame.from_ndarray(np.ascontiguousarray(f[:h2, :w2]), format="rgb24")
            for pkt in vs.encode(yuv(frame)):
                box.mux(pkt)
        for pkt in vs.encode():
            box.mux(pkt)
        if a_in is not None:
            if resampler is None:
                for pkt in src.demux(a_in):
                    if pkt.dts is None:
                        continue
                    pkt.stream = a_out
                    box.mux(pkt)
            else:
                def resampled():
                    for frame in src.decode(a_in):
                        frame.pts = None
                        yield from resampler.resample(frame)
                    yield from resampler.resample(None)
                vc.mux_audio(box, a_out, resampled(), 48000)
        if src is not None:
            src.close()


def write_wav(video: str, out: str, rate: int = 48000, start: float = 0.0) -> bool:
    """Ton eines Videos ab Sekunde `start` als WAV (16 bit, Stereo) über PyAV; False ohne Tonspur."""
    import wave

    import av
    with av.open(video) as box:
        if not box.streams.audio:
            return False
        resampler = av.AudioResampler(format="s16", layout="stereo", rate=rate)
        chunks = []
        for frame in box.decode(box.streams.audio[0]):
            frame.pts = None
            for rf in resampler.resample(frame):
                chunks.append(rf.to_ndarray().reshape(-1))
        for rf in resampler.resample(None):
            chunks.append(rf.to_ndarray().reshape(-1))
    if not chunks:
        return False
    pcm = np.concatenate(chunks).astype("<i2")[2 * round(start * rate):]
    if not pcm.size:
        return False
    with wave.open(out, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(pcm.tobytes())
    return True


# ----------------------------------------------------------------------------- Finden und Verfolgen

def _detect_all(frames: list[np.ndarray], every: int = 3) -> list[list[dict]]:
    h, w = frames[0].shape[:2]
    up = 2 if max(w, h) <= 1400 else 1          # kleine Gesichter: auf doppelter Größe suchen
    # aus dem Puffer: OpenCV öffnet unter Windows keine Pfade mit Umlauten (Benutzerordner), siehe face_tools._imread
    det = cv2.FaceDetectorYN.create("onnx", np.fromfile(str(YUNET), dtype=np.uint8), np.empty(0, np.uint8),
                                    (w * up, h * up), 0.6, 0.3, 30)
    out = []
    for i, fr in enumerate(frames):
        if i % every and i != len(frames) - 1:
            out.append([])
            continue
        img = cv2.resize(cv2.cvtColor(fr, cv2.COLOR_RGB2BGR), (w * up, h * up), interpolation=cv2.INTER_CUBIC)
        _, faces = det.detect(img)
        res = []
        for f in faces if faces is not None else []:
            x, y, fw, fh = (f[:4] / up).tolist()
            res.append({"cx": x + fw / 2, "cy": y + fh / 2, "size": max(fw, fh), "lm": (f[4:14] / up).tolist()})
        out.append(res)
    return out


def _segments(frames: list[np.ndarray]) -> list[int]:
    """Schnitte: mittlere Bilddifferenz weit über dem Median. Gibt je Bild die Nummer der Einstellung."""
    small = [cv2.resize(f, (64, 36), interpolation=cv2.INTER_AREA).astype(np.float32) for f in frames]
    diffs = [float(np.abs(small[i] - small[i - 1]).mean()) for i in range(1, len(small))]
    med = float(np.median(diffs)) if diffs else 0.0
    seg, s = [0], 0
    for d in diffs:
        s += d > max(25.0, 4 * med)
        seg.append(s)
    return seg


def _link(dets: list[list[dict]], n: int, seg: list[int], every: int) -> list[dict]:
    tracks: list[dict] = []
    for i, res in enumerate(dets):
        used: set[int] = set()
        for tr in tracks:
            last_i = max(tr)
            if i - last_i > 12 * every or seg[i] != seg[last_i]:
                continue
            last = tr[last_i]
            best, bd = None, None
            for k, d in enumerate(res):
                if k in used:
                    continue
                dist = np.hypot(d["cx"] - last["cx"], d["cy"] - last["cy"]) / max(last["size"], 1)
                if dist < 0.9 and (bd is None or dist < bd):
                    best, bd = k, dist
            if best is not None:
                tr[i] = res[best]
                used.add(best)
        for k, d in enumerate(res):
            if k not in used:
                tracks.append({i: d})
    return [t for t in tracks if len(t) >= 0.35 * n / every]


def _ma(a: np.ndarray, r: int) -> np.ndarray:
    pad = np.pad(a, r, mode="edge")
    return np.convolve(pad, np.ones(2 * r + 1) / (2 * r + 1), mode="valid")


def _smooth(tr: dict, n: int, factor: float, seg: list[int], every: int) -> dict:
    idx = sorted(tr)
    cx, cy = (_ma(np.interp(range(n), idx, [tr[i][k] for i in idx]), 3) for k in ("cx", "cy"))
    size = _ma(np.interp(range(n), idx, [tr[i]["size"] for i in idx]), 7)
    boxes = []
    for i in range(n):
        s = int(round(size[i] * factor))
        boxes.append([int(round(cx[i] - s / 2)), int(round(cy[i] - s / 2 - 0.05 * s)), s])
    active = np.zeros(n, bool)                   # nur neben einer echten Erkennung einsetzen (Schnitt, Verdeckung)
    for j in idx:
        for k in range(max(0, j - every), min(n, j + every + 1)):
            if seg[k] == seg[j]:
                active[k] = True
    lms = np.stack([_ma(np.interp(range(n), idx, [tr[i]["lm"][k] for i in idx]), 2) for k in range(10)], axis=1)
    return {"boxes": boxes, "active": active.tolist(), "landmarks": lms.round(2).tolist(),
            "face_px": [float(size[active].min()), float(size[active].max())], "face_median": float(np.median(size))}


def _crop(frame: np.ndarray, box: list[int], side: int) -> np.ndarray:
    x, y, s = box
    big = cv2.copyMakeBorder(frame, s, s, s, s, cv2.BORDER_REPLICATE)
    return cv2.resize(big[y + s:y + 2 * s, x + s:x + 2 * s], (side, side),
                      interpolation=cv2.INTER_LANCZOS4 if side > s else cv2.INTER_AREA)


# ----------------------------------------------------------------------------- Einsetzen

def _face_mask(s: int, lm: list[float]) -> np.ndarray | None:
    """Weiche Maske nur übers Gesicht (Brauen bis Kinn, Wange bis Wange), mit dem Kopf gedreht."""
    p = np.array(lm, np.float32).reshape(5, 2)
    eye_mid, mouth_mid = (p[0] + p[1]) / 2, (p[3] + p[4]) / 2
    de, dm = float(np.linalg.norm(p[1] - p[0])), float(np.linalg.norm(mouth_mid - eye_mid))
    if de < 2 or dm < 2:
        return None
    angle = float(np.degrees(np.arctan2(p[1][1] - p[0][1], p[1][0] - p[0][0])))
    c = eye_mid + 0.55 * (mouth_mid - eye_mid)
    m = np.zeros((s, s), np.float32)
    cv2.ellipse(m, (int(round(c[0])), int(round(c[1]))), (max(1, int(1.05 * de)), max(1, int(1.25 * dm))),
                angle, 0, 360, 1.0, -1)
    k = max(3, int(0.5 * de) | 1)
    return cv2.GaussianBlur(m, (k, k), 0.15 * de)[..., None]


def _mouth_mask(s: int, lm: list[float]) -> np.ndarray | None:
    """Weiche Maske nur über den Mund (Lippen, Zähne, Mundhöhle), mit dem Kopf gedreht; Augen und Haut bleiben original.
    YuNet liefert nur die Mundwinkel: die Ellipse reicht nach unten, so weit ein offener Mund aufgeht."""
    p = np.array(lm, np.float32).reshape(5, 2)
    eye_mid, mouth_mid = (p[0] + p[1]) / 2, (p[3] + p[4]) / 2
    dw, dm = float(np.linalg.norm(p[4] - p[3])), float(np.linalg.norm(mouth_mid - eye_mid))
    if dw < 2 or dm < 2:
        return None
    angle = float(np.degrees(np.arctan2(p[4][1] - p[3][1], p[4][0] - p[3][0])))
    down = (mouth_mid - eye_mid) / dm
    c = mouth_mid + 0.18 * dm * down
    m = np.zeros((s, s), np.float32)
    cv2.ellipse(m, (int(round(c[0])), int(round(c[1]))), (max(1, int(0.8 * dw)), max(1, int(0.5 * dm))),
                angle, 0, 360, 1.0, -1)
    k = max(3, int(0.35 * dw) | 1)
    return cv2.GaussianBlur(m, (k, k), 0.12 * dw)[..., None]


def _mouth_geometry(lm: list[float]) -> tuple[np.ndarray, np.ndarray, float, float] | None:
    """Landmarken (5 × 2), Richtung von den Augen zum Mund, Abstand der Mundwinkel und Abstand Augen–Mund"""
    p = np.array(lm, np.float32).reshape(5, 2)
    eye_mid, mouth_mid = (p[0] + p[1]) / 2, (p[3] + p[4]) / 2
    dw, dm = float(np.linalg.norm(p[4] - p[3])), float(np.linalg.norm(mouth_mid - eye_mid))
    return None if dw < 2 or dm < 2 else (p, (mouth_mid - eye_mid) / dm, dw, dm)


def _oval(s: int, center: np.ndarray, half: tuple[float, float], angle: float) -> np.ndarray:
    m = np.zeros((s, s), np.uint8)
    cv2.ellipse(m, (int(center[0]), int(center[1])), (max(1, int(half[0])), max(1, int(half[1]))), angle, 0, 360, 255, -1)
    return m


# Ab dieser Bewegung (Graustufen, Mund minus übriges Gesicht, Mittel über drei Bilder) gilt der Mund als bewegt. Gemessen
# an Sprechenden 2 bis 25, an stillen Mündern -0,2 bis 0,4
MOUTH_MOVES = 1.2


def _mouth_motion(frames: list[np.ndarray], track: dict) -> np.ndarray:
    """Je Bild: wie viel mehr sich der Mund bewegt als der Rest des Gesichts (auf Augen und Mund ausgerichtet)"""
    small = []
    for i, f in enumerate(frames):
        p = np.array(track["landmarks"][i], np.float32).reshape(5, 2)
        a, v = (p[0] + p[1]) / 2, (p[3] + p[4]) / 2 - (p[0] + p[1]) / 2
        k = 66.0 / max(1.0, float(v @ v))
        c, s = v[1] * k, v[0] * k
        m = np.float32([[c, -s, 0], [s, c, 0]])
        m[:, 2] = np.float32([64, 22]) - m[:, :2] @ a
        g = cv2.cvtColor(cv2.warpAffine(f, m, (128, 128), flags=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY)
        small.append(cv2.GaussianBlur(g, (0, 0), 1.2).astype(np.float32))
    out = np.zeros(len(small))
    for i in range(2, len(small)):
        d = np.abs(small[i] - small[i - 2])
        out[i] = d[74:116, 38:90].mean() - d[40:66, 30:98].mean()
    return np.convolve(out, np.ones(3) / 3, "same")


def _speaking_cells(motion: np.ndarray, active: list[bool], total: int) -> list[bool]:
    """Je Zelle des Videomodells (Bild 0, dann je 8 Bilder), ob der Mund neu gezeichnet wird: wo er sich bewegt, samt einer
    Zelle davor und danach. Ruhige Stücke bleiben original, sonst spräche ein Zuhörer die Worte des anderen mit. Bild 0
    bleibt es immer: Von ihm übernimmt das Modell Bart, Lippen und Zähne (ohne es bekam ein Vollbart einen schmaleren
    Schnauzer)."""
    cells = [(0, 1)] + [(1 + 8 * k, 9 + 8 * k) for k in range((total - 1) // 8)]
    hit = [bool(any(active[a:b]) and motion[a:b].size and motion[a:b].max() > MOUTH_MOVES) for a, b in cells]
    wide = [any(hit[max(0, k - 1):k + 2]) for k in range(len(hit))]
    if np.mean(wide) > 0.8:                                          # fast durchgehend: ohne Lücken
        wide = [True] * len(wide)
    return [False, *wide[1:]]


def _redraw_masks(track: dict, side: int, total: int, cells: list[bool]) -> list[np.ndarray]:
    """Weiß = das Videomodell zeichnet neu: Lippen, Zähne, Mundhöhle, rund 9 % des Ausschnitts. Ein Bild je Zelle, die Vereinigung
    ihrer Bilder, damit der Mund beim Wackeln nie aus der Maske läuft. (ComfyUI streckt eine Maske gleichmäßig über die Zellen, die
    erste ist aber nur ein Bild lang: Mit einem Maskenbild je Videobild läge sie am Anfang bis sechs Bilder zu spät.)"""
    n, one = track["n"], []
    for i in range(total):
        geo = _mouth_geometry(_local_lm(track, min(i, n - 1), side))
        if geo is None:
            one.append(np.zeros((side, side), np.uint8))
            continue
        p, down, dw, dm = geo
        angle = float(np.degrees(np.arctan2(p[1][1] - p[0][1], p[1][0] - p[0][0])))
        one.append(_oval(side, (p[3] + p[4]) / 2 + 0.14 * dm * down, (0.95 * dw, 0.496 * dm), angle))
    out = []
    for k, on in enumerate(cells):
        part = one[0:1] if k == 0 else one[8 * k - 7:8 * k + 1]
        out.append(np.maximum.reduce(part) if on else np.zeros((side, side), np.uint8))
    return out


def _match_lips(new: list[np.ndarray], orig: list[np.ndarray], track: dict) -> list[float] | None:
    """Lippenfarbe des neuen Munds an den Clip angleichen (die neuen Lippen gerieten rosiger, Lab a bis 4 höher): ein Versatz
    für den ganzen Clip, also kein Flackern, weich nach Röte gewichtet; Zähne, Mundhöhle und Haut bleiben. Ändert `new`."""
    side = new[0].shape[0]

    def zone(i: int) -> tuple[np.ndarray, np.ndarray] | None:
        geo = _mouth_geometry(_local_lm(track, i, side))
        if geo is None:
            return None
        p, down, dw, dm = geo
        angle = float(np.degrees(np.arctan2(p[4][1] - p[3][1], p[4][0] - p[3][0])))
        c = (p[3] + p[4]) / 2 + 0.08 * dm * down
        lips = _oval(side, c, (0.68 * dw, 0.36 * dm), angle)
        k = max(3, side // 41 | 1)
        return lips, cv2.subtract(_oval(side, c, (1.0 * dw, 0.5 * dm), angle), cv2.dilate(lips, np.ones((k, k), np.uint8)))

    def measure(img: np.ndarray, lips: np.ndarray, ring: np.ndarray):
        lab = cv2.cvtColor(img, cv2.COLOR_RGB2LAB).astype(np.float32)
        if not (ring > 0).any():
            return lab, None, None
        skin = np.median(lab[ring > 0], 0)
        red = (lips > 0) & (lab[..., 1] - skin[1] > 7) & (lab[..., 0] > 45)
        return lab, skin, (np.median(lab[red], 0) - skin if red.sum() > 400 * (side / 1024) ** 2 else None)

    was, now = [], []
    for i in range(0, len(new), 2):
        z = zone(i) if track["active"][i] else None
        if z is None:
            continue
        a, b = measure(orig[i].astype(np.uint8), *z)[2], measure(new[i], *z)[2]
        if a is not None and b is not None:
            was.append(a), now.append(b)
    if len(was) < 5:                 # Lippen nicht zu erkennen (Bart, Schatten, geschminkt wie die Haut): so lassen
        return None
    a, b = np.median(was, 0), np.median(now, 0)
    shift = a - b
    for i in range(len(new)):
        z = zone(i) if track["active"][i] else None
        if z is None:
            continue
        lab, skin, _ = measure(new[i], *z)
        if skin is None:
            continue
        w = np.clip((lab[..., 1] - skin[1] - 3) / max(4.0, float(b[1]) - 3), 0, 1.15)
        w *= cv2.GaussianBlur(z[0], (0, 0), side / 64).astype(np.float32) / 255
        lab += cv2.GaussianBlur(w, (0, 0), side / 410)[..., None] * shift
        new[i] = cv2.cvtColor(np.clip(lab, 0, 255).astype(np.uint8), cv2.COLOR_LAB2RGB)
    return [round(float(v), 1) for v in shift]


def _local_lm(track: dict, i: int, side: int) -> list[float]:
    x, y, s = track["boxes"][i]
    return [(v - (x if k % 2 == 0 else y)) * side / s for k, v in enumerate(track["landmarks"][i])]


def _color_params(new: list[np.ndarray], orig: list[np.ndarray], track: dict):
    """Eine Lab-Korrektur für den ganzen Clip (kein Flackern je Bild), gemessen im Gesicht jedes 4. Bildes."""
    acc = []
    for i in range(0, len(new), 4):
        if not track["active"][i]:
            continue
        m = _face_mask(new[i].shape[0], _local_lm(track, i, new[i].shape[0]))
        if m is None:
            continue
        sel = m[..., 0] > 0.5
        if sel.sum() < 50:
            continue
        p = cv2.cvtColor(new[i], cv2.COLOR_RGB2LAB).astype(np.float32)[sel]
        r = cv2.cvtColor(orig[i].astype(np.uint8), cv2.COLOR_RGB2LAB).astype(np.float32)[sel]
        acc.append((p.mean(0), p.std(0) + 1e-3, r.mean(0), r.std(0) + 1e-3))
    if not acc:
        return None
    pm, ps, rm, rs = (np.median([a[k] for a in acc], axis=0) for k in range(4))
    gain = np.minimum(1.5, rs / ps)
    gain[0] = 1.0
    return pm, gain, rm


def _apply_color(img: np.ndarray, params) -> np.ndarray:
    pm, gain, rm = params
    lab = cv2.cvtColor(img, cv2.COLOR_RGB2LAB).astype(np.float32)
    return cv2.cvtColor(np.clip((lab - pm) * gain + rm, 0, 255).astype(np.uint8), cv2.COLOR_LAB2RGB)


def _smooth_details(imgs: list[np.ndarray], orig: list[np.ndarray], track: dict, radius: int) -> list[np.ndarray]:
    """Originalausschnitt + neues Detail (neu minus alt), gemittelt über ±radius Bilder: Bewegung vom Original, Augen und
    Lippen vom Videomodell, ohne das Flimmern eines frischen Durchgangs."""
    n = len(imgs)
    act = np.array(track["active"], np.float32)
    diff = np.stack([(imgs[i].astype(np.float32) - orig[i]) * act[i] for i in range(n)])
    csum = np.concatenate([np.zeros_like(diff[:1]), np.cumsum(diff, axis=0)])
    cnt = np.concatenate([[0.0], np.cumsum(act)])
    out = []
    for i in range(n):
        a, b = max(0, i - radius), min(n, i + radius + 1)
        c = cnt[b] - cnt[a]
        d = (csum[b] - csum[a]) / c if c > 0 else imgs[i].astype(np.float32) - orig[i]
        out.append(np.clip(orig[i] + d, 0, 255).astype(np.uint8))
    return out


def _fade_out(s: int) -> np.ndarray:
    """Eins im Ausschnitt, am Rand auf 5 % der Breite weich auf null. Kommt der Kopf nah an die Kamera, reicht die Maske des Munds
    unten über den Ausschnitt hinaus (31.12.2026: in 53 von 121 Bildern, bis 42 px); ohne das stand dort eine gerade Kante im Bart."""
    r = max(2.0, 0.05 * s)
    line = np.minimum(np.arange(s) + 0.5, s - 0.5 - np.arange(s)).astype(np.float32) / r
    line = np.clip(line, 0.0, 1.0)
    line = line * line * (3 - 2 * line)
    return np.minimum(line[:, None], line[None, :])[..., None]


def _paste(frame: np.ndarray, patch_rgb: np.ndarray, box: list[int], lm: list[float], opacity: float,
           region: str = "face") -> np.ndarray:
    x, y, s = box
    h, w = frame.shape[:2]
    patch = cv2.resize(patch_rgb, (s, s), interpolation=cv2.INTER_AREA if patch_rgb.shape[0] > s
                       else cv2.INTER_LANCZOS4).astype(np.float32)
    local = [v - (x if k % 2 == 0 else y) for k, v in enumerate(lm)]
    mask = _mouth_mask(s, local) if region == "mouth" else _face_mask(s, local)
    if mask is None:
        return frame
    mask = mask * opacity * _fade_out(s)
    x0, y0, x1, y1 = max(0, x), max(0, y), min(w, x + s), min(h, y + s)
    if x1 <= x0 or y1 <= y0:
        return frame
    px0, py0 = x0 - x, y0 - y
    region = frame[y0:y1, x0:x1].astype(np.float32)
    pm = mask[py0:py0 + (y1 - y0), px0:px0 + (x1 - x0)]
    pp = patch[py0:py0 + (y1 - y0), px0:px0 + (x1 - x0)]
    out = frame.copy()
    out[y0:y1, x0:x1] = np.clip(region * (1 - pm) + pp * pm, 0, 255).astype(np.uint8)
    return out


def opacity_for(face_px: float) -> float:
    """Deckkraft des neuen Gesichts nach Größe (wie FaceRefine): 1,0 bis 30 px, 0,6 ab 120 px, dazwischen linear."""
    return float(np.clip(1.0 - 0.4 * (face_px - 30.0) / 90.0, 0.6, 1.0))


# ----------------------------------------------------------------------------- Befehle

# Ab dieser Gesichtsgröße (YuNet, px) sind die Augen meist sauber: dann nur den Mund, sonst das ganze Gesicht. Gemessen am
# Kapitän (377 px in 1088p): das ganze Gesicht neu wirkte weich und „überschminkt“, nur der Mund behob die Zähne.
SMALL_FACE_PX = 150


# Mund neu zeichnen (seit 1.11.0): 1,4 × Gesichtsgröße auf 1024 px. Mit dem weiteren Ausschnitt (Faktor 2, 768 px) und zwei
# Schritten blieben verschmolzene Zähne, weil der Durchgang vom alten Mund ausging. Lange Clips und Karten mit weniger
# Speicher nehmen den nächstkleineren Ausschnitt.
MOUTH_FACTOR = 1.4
MOUTH_SIZES = (1024, 960, 896, 832, 768)


def auto_choice(face_px: float, region: str = "auto", total: int = 0, max_side: int = 0, max_pf: int = 0,
                redraw: bool = True) -> tuple[float, int, str]:
    """Faktor, Ausschnittgröße und Bereich nach Gesichtsgröße; `redraw` = Mund neu zeichnen statt nachrechnen."""
    if region not in ("mouth", "face"):
        region = "face" if face_px < SMALL_FACE_PX else "mouth"
    if region == "mouth" and redraw:
        fits = [s for s in MOUTH_SIZES if (not max_side or s <= max_side) and (not max_pf or s * s * total <= max_pf)]
        return MOUTH_FACTOR, (fits or MOUTH_SIZES[-1:])[0], region
    factor = 3.0 if face_px < SMALL_FACE_PX else 2.0
    size = 1024 if factor * face_px >= 700 and (not max_side or max_side >= 1024) else 768
    return factor, size, region


def _middle(track: dict) -> float:
    """Waagerechte Mitte eines Gesichts am Anfang seiner Spur (dort zählt der Nutzer von links)"""
    return float(np.median([track[i]["cx"] for i in sorted(track)[:3]]))


def cmd_crop(video: str, out_dir: str, size: int = 0, factor: float = 0.0, face: int = 0, every: int = 3,
             from_left: int | None = None, region: str = "auto", max_side: int = 0, max_pf: int = 0) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    frames, fps = read_frames(video)
    n = len(frames)
    seg = _segments(frames)
    tracks = _link(_detect_all(frames, every), n, seg, every)
    tracks.sort(key=lambda t: (len(t), np.median([d["size"] for d in t.values()])), reverse=True)
    if from_left is not None and tracks:
        # von links gezählt (seit 1.9.16): nur Gesichter, die einen guten Teil des Clips zu sehen sind; kurze Fehltreffer
        # im Hintergrund verschöben sonst die Zählung
        long = [t for t in tracks if len(t) * 3 >= len(tracks[0])]
        long.sort(key=_middle)
        tracks = [long[min(max(0, from_left), len(long) - 1)]]
        face = 0
    if face >= len(tracks):
        return {"error": "no_face", "faces": len(tracks)}
    median = float(np.median([d["size"] for d in tracks[face].values()]))
    # LTX rechnet 8n+1 Bilder: mit dem letzten Bild auffüllen, nach dem Durchgang wieder kürzen
    total = n if (n - 1) % 8 == 0 else n + (8 - (n - 1) % 8)
    if region not in ("mouth", "face"):
        region = "face" if median < SMALL_FACE_PX else "mouth"
    # Bewegt sich der Mund nie, gibt es nichts neu zu zeichnen (ein Lächeln, ein Zuhörer): sanft wie bis 1.10
    cells: list[bool] = []
    if region == "mouth":
        still = _smooth(tracks[face], n, MOUTH_FACTOR, seg, every)
        cells = _speaking_cells(_mouth_motion(frames, still), still["active"], total)
    redraw = any(cells)
    auto_factor, auto_size, region = auto_choice(median, region, total, max_side, max_pf, redraw)
    factor = factor or auto_factor
    size = size or auto_size
    track = _smooth(tracks[face], n, factor, seg, every)
    crops = [_crop(frames[i], track["boxes"][i], size) for i in range(n)]
    crops += [crops[-1]] * (total - n)
    write_video(crops, fps, str(out / "crops.mp4"), lossless=True)
    write_wav(video, str(out / "audio.wav"))
    if redraw:
        masks = _redraw_masks({**track, "n": n}, size, total, cells)
        write_video([cv2.cvtColor(m, cv2.COLOR_GRAY2RGB) for m in masks], fps, str(out / "mask.mp4"), lossless=True)
    track.update({"n": n, "frames": total, "fps": fps, "crop_size": size, "factor": factor, "cells": cells if redraw else [],
                  "width": frames[0].shape[1], "height": frames[0].shape[0]})
    (out / "track.json").write_text(json.dumps(track), encoding="utf-8")
    return {"frames": n, "padded": total, "fps": fps, "face_px": track["face_px"], "face_median": track["face_median"],
            "crop_size": size, "factor": factor, "region": region, "redraw": redraw,
            "speaks": round(float(np.mean(cells)), 2) if cells else None, "faces": len(tracks),
            "width": int(frames[0].shape[1]), "height": int(frames[0].shape[0]),
            "has_audio": (out / "audio.wav").exists() and (out / "audio.wav").stat().st_size > 1000}


def cmd_paste(video: str, crops_new: str, track_path: str, out: str, opacity: str = "auto",
              smoothing: int = 2, region: str = "face", chroma_gain: bool = True, audio: str | None = None,
              match_lips: bool = False) -> dict:
    track = json.loads(Path(track_path).read_text(encoding="utf-8"))
    frames, fps = read_frames(video)
    n = len(frames)
    new, _ = read_frames(crops_new)
    if len(new) < n:
        raise SystemExit(f"{crops_new}: {len(new)} Bilder, das Video hat {n}")
    new = new[:n]
    side = new[0].shape[0]
    orig = [_crop(frames[i], track["boxes"][i], side).astype(np.float32) for i in range(n)]
    lips = _match_lips(new, orig, track) if match_lips else None
    params = _color_params(new, orig, track)
    if params is not None and not chroma_gain:
        params = (params[0], np.ones(3, np.float32), params[2])   # nur verschieben, nicht kräftiger machen
    if params is not None:
        new = [_apply_color(im, params) if track["active"][i] else im for i, im in enumerate(new)]
    if smoothing > 0:
        new = _smooth_details(new, orig, track, smoothing)
    alpha = opacity_for(track["face_median"]) if opacity == "auto" else float(opacity)
    for i in range(n):
        if track["active"][i]:
            frames[i] = _paste(frames[i], new[i], track["boxes"][i], track["landmarks"][i], alpha, region)
    write_video(frames, fps, out, lossless=False, audio_from=audio or video)
    return {"frames": n, "opacity": round(alpha, 2), "color_match": params is not None, "region": region, "lips": lips}


def cmd_fit(video: str, width: int, height: int, audio_from: str | None, out: str, frames: int = 0) -> dict:
    """Ein erzeugtes Video auf die Größe des Originals bringen (skalieren, mittig zuschneiden, auf `frames` Bilder
    kürzen bzw. mit dem letzten auffüllen) und den Originalton anlegen (Im Video tauschen, seit 1.8.7)."""
    src, fps = read_frames(video)
    sh, sw = src[0].shape[:2]
    scale = max(width / sw, height / sh)
    nw, nh = max(width, round(sw * scale)), max(height, round(sh * scale))
    x0, y0 = (nw - width) // 2, (nh - height) // 2
    outs = []
    for f in src:
        g = cv2.resize(f, (nw, nh), interpolation=cv2.INTER_LANCZOS4 if scale > 1 else cv2.INTER_AREA)
        outs.append(g[y0:y0 + height, x0:x0 + width])
    if frames:
        outs = (outs + [outs[-1]] * frames)[:frames]
    write_video(outs, fps, out, lossless=False, audio_from=audio_from)
    return {"frames": len(outs), "fps": fps, "width": width, "height": height}


def cmd_cut(video: str, out: str, start: int) -> dict:
    """Die Bilder ab `start` verlustfrei und ohne Ton in eine eigene Datei (Im Video tauschen: der Vorlauf fällt weg)"""
    frames, fps = read_frames(video)
    frames = frames[min(start, len(frames) - 1):]
    write_video(frames, fps, out, lossless=True)
    return {"frames": len(frames), "fps": fps}


def cmd_probe(video: str) -> dict:
    """Bildzahl, Bildrate, Größe und Tonspur eines Videos (PyAV; die Bildzahl gezählt, wenn der Container keine nennt)."""
    import av
    with av.open(video) as box:
        vs = box.streams.video[0]
        frames = int(vs.frames or 0)
        if frames <= 0:
            frames = sum(1 for pkt in box.demux(vs) if pkt.size)
        return {"frames": frames, "fps": float(vs.average_rate or 24), "width": vs.codec_context.width,
                "height": vs.codec_context.height, "audio": bool(box.streams.audio)}


def main(argv: list[str]) -> None:
    import argparse
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("crop")
    c.add_argument("video"), c.add_argument("out_dir")
    c.add_argument("--size", type=int, default=0), c.add_argument("--factor", type=float, default=0.0)
    c.add_argument("--face", type=int, default=0), c.add_argument("--every", type=int, default=3)
    c.add_argument("--from-left", type=int, default=None)
    c.add_argument("--region", choices=["auto", "mouth", "face"], default="auto")
    c.add_argument("--max-side", type=int, default=0), c.add_argument("--max-pf", type=int, default=0)
    p = sub.add_parser("paste")
    p.add_argument("video"), p.add_argument("crops_new"), p.add_argument("track"), p.add_argument("out")
    p.add_argument("--opacity", default="auto"), p.add_argument("--smoothing", type=int, default=2)
    p.add_argument("--region", choices=["face", "mouth"], default="face")
    p.add_argument("--no-chroma-gain", action="store_true"), p.add_argument("--match-lips", action="store_true")
    p.add_argument("--audio", default=None)
    pr = sub.add_parser("probe")
    pr.add_argument("video")
    w = sub.add_parser("wav")
    w.add_argument("video"), w.add_argument("out"), w.add_argument("--start", type=float, default=0.0)
    cu = sub.add_parser("cut")
    cu.add_argument("video"), cu.add_argument("out"), cu.add_argument("--start", type=int, default=0)
    f = sub.add_parser("fit")
    f.add_argument("video"), f.add_argument("width", type=int), f.add_argument("height", type=int)
    f.add_argument("audio"), f.add_argument("out"), f.add_argument("--frames", type=int, default=0)
    a = ap.parse_args(argv)
    if a.cmd == "crop":
        res = cmd_crop(a.video, a.out_dir, a.size, a.factor, a.face, a.every, a.from_left, a.region, a.max_side, a.max_pf)
    elif a.cmd == "probe":
        res = cmd_probe(a.video)
    elif a.cmd == "wav":
        res = {"audio": write_wav(a.video, a.out, start=a.start)}
    elif a.cmd == "cut":
        res = cmd_cut(a.video, a.out, a.start)
    elif a.cmd == "fit":
        res = cmd_fit(a.video, a.width, a.height, None if a.audio == "-" else a.audio, a.out, a.frames)
    else:
        res = cmd_paste(a.video, a.crops_new, a.track, a.out, a.opacity, a.smoothing, a.region, not a.no_chroma_gain,
                        a.audio, a.match_lips)
    print(json.dumps(res))


if __name__ == "__main__":
    main(sys.argv[1:])
