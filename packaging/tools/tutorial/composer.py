"""Builds the clips of a tutorial from still pictures of the app: calm camera moves, a drawn pointer, soft changes.

The recorder takes pictures at 3840 x 2160 of a 1600 x 900 page. All positions here are in points of that page. A clip is a
list of pictures with the second at which each one appears, plus points for the pointer and the camera:

    c = Clip(8.5)
    c.show(0, Shot("start"))
    c.pointer(0.3, 700, 620).pointer(w("Studio"), *spot("studio"), click=True)
    c.show(w("Studio") + 0.05, Shot("studio"))

Output: 2560 x 1440, 48 frames per second. The Studio cuts the clips and exports the film.
"""
from __future__ import annotations

import bisect
import json
import math
from fractions import Fraction
from pathlib import Path

import av
import cv2
import numpy as np

W, H, FPS = 2560, 1440, 48
VW, VH = 1600, 900                                       # the page the recorder looks at
FULL = (VW / 2, VH / 2, 1.0)                             # camera: the whole app
TAIL = 0.35                                              # seconds rendered beyond the end, for the dissolve into the next clip
BACKGROUND = (17, 16, 11)                                # dark background of the app (BGR)

SHOTS = Path("shots")                                    # set by tutorial.py
# The same area in every picture, for example the memory display at the top, which changes from picture to picture:
# (beginnings of the shot names, shot to take it from, (x, y, width, height))
SAME: list[tuple[tuple[str, ...], str, tuple[float, float, float, float]]] = []

_cache: dict[str, np.ndarray] = {}
_same: dict[str, np.ndarray] = {}


def use(folder: str | Path) -> None:
    """Take the pictures from this folder."""
    global SHOTS
    SHOTS = Path(folder)
    _cache.clear()
    _same.clear()


def _read(path: Path) -> np.ndarray:
    data = np.fromfile(str(path), np.uint8)
    picture = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if picture is None:
        raise SystemExit(f"This is not a picture: {path}")
    return picture


def load(name: str) -> np.ndarray:
    """A shot by its name, or any picture by its path."""
    if name not in _cache:
        if len(_cache) > 14:
            _cache.pop(next(iter(_cache)))
        own = Path(name).suffix != ""
        path = Path(name) if own else SHOTS / f"{name}.jpg"
        if not path.exists():
            raise SystemExit(f"Missing picture: {path}. Take it first with: tutorial.py record")
        b = _read(path)
        if not own:
            for starts, source, (x, y, w, h) in SAME:
                if name.startswith(starts) and name != source:
                    if source not in _same:
                        _same[source] = _read(SHOTS / f"{source}.jpg")
                    if b.shape != _same[source].shape:   # a picture of a part of the page
                        continue
                    k = b.shape[1] / VW
                    x0, y0, x1, y1 = (round(v * k) for v in (x, y, x + w, y + h))
                    b[y0:y1, x0:x1] = _same[source][y0:y1, x0:x1]
        _cache[name] = b
    return _cache[name]


def last_shot(pattern: str) -> int:
    """The highest number of a row of pictures."""
    n = 0
    while (SHOTS / f"{pattern.format(n + 1)}.jpg").exists():
        n += 1
    return n


def spot(name: str) -> tuple[float, float]:
    """Where the recorder found an element it clicked or pointed at (shots/spots.json)."""
    spots = json.loads((SHOTS / "spots.json").read_text(encoding="utf-8"))
    if name not in spots:
        raise SystemExit(f"No spot named {name!r}. Known: {', '.join(sorted(spots)) or 'none'}")
    return spots[name][0], spots[name][1]


def box(name: str) -> tuple[float, float, float, float]:
    """The same element as x, y, width, height."""
    return tuple(json.loads((SHOTS / "spots.json").read_text(encoding="utf-8"))[name][2:6])


def ease(x: float) -> float:
    """Start and stop without a jerk (minimum jerk)."""
    x = min(1.0, max(0.0, x))
    return x * x * x * (10 - 15 * x + 6 * x * x)


# ----------------------------------------------------------------------------------------------- pictures

class Shot:
    """One picture of the app."""
    full = False                                         # True: fills the frame by itself, the camera does not move over it

    def __init__(self, name: str):
        self.name = name

    def __call__(self, t: float) -> np.ndarray:
        return load(self.name)

    def key(self, t: float):
        return self.name


class Shots(Shot):
    """A row of pictures, for example while typing or scrolling: Shots("type_{:03d}", 0, None, fps=24). last=None: to the last one.

    on=(shot, x, y): the pictures show only a part and are put there. times: the real second of every picture instead of a
    fixed rate, speed stretches or shortens them.
    """

    def __init__(self, pattern: str, first: int, last: int | None, fps: float = 24, start: float = 0.0,
                 on: tuple[str, float, float] | None = None, times: list[float] | None = None, speed: float = 1.0):
        last = last_shot(pattern) if last is None else last
        self.pattern, self.first, self.last, self.fps, self.start = pattern, first, last, fps, start
        self.on, self.times, self.speed = on, times, speed
        self.step = 1 if last >= first else -1
        self._made: tuple = (None, None)

    def key(self, t: float):
        if self.times is not None:
            u = self.times[self.first] + max(0.0, t - self.start) * self.speed
            return self.pattern.format(min(max(bisect.bisect_right(self.times, u) - 1, self.first), self.last))
        i = int(max(0.0, t - self.start) * self.fps + 1e-6)
        return self.pattern.format(self.first + self.step * min(i, abs(self.last - self.first)))

    def __call__(self, t: float) -> np.ndarray:
        n = self.key(t)
        if self.on is None:
            return load(n)
        if self._made[0] != n:
            base, x, y = self.on
            b, part = load(base).copy(), load(n)
            k = b.shape[1] / VW
            x0, y0 = round(x * k), round(y * k)
            b[y0:y0 + part.shape[0], x0:x0 + part.shape[1]] = part[:b.shape[0] - y0, :b.shape[1] - x0]
            self._made = (n, b)
        return self._made[1]


class Drag(Shot):
    """Pictures taken while dragging (0 ... last): they follow the same curve as the drawn pointer."""

    def __init__(self, pattern: str, last: int | None, seconds: float):
        self.pattern, self.last, self.seconds = pattern, last_shot(pattern) if last is None else last, seconds

    def key(self, t: float):
        return self.pattern.format(round(self.last * ease(t / self.seconds)))

    def __call__(self, t: float) -> np.ndarray:
        return load(self.key(t))


class Film:
    """Frames of a video, filling the frame. start: second in the video, stop: hold the picture after so many seconds,
    whole: show an upright or square video from edge to edge in the middle, on black, instead of cutting it."""
    full = True

    def __init__(self, path: str | Path, start: float = 0.0, stop: float | None = None, whole: bool = False):
        self.path, self.start, self.stop, self.whole = str(path), start, stop, whole
        self.last: tuple = (-1, None)
        self.file = None
        with av.open(self.path) as c:
            v = c.streams.video[0]
            self.fps = float(v.average_rate)
            self.length = v.frames / self.fps if v.frames else float(c.duration or 0) / av.time_base

    @property
    def moves(self) -> float:
        """So many seconds the video runs before its last picture stands still"""
        rest = max(0.0, self.length - self.start)
        return rest if self.stop is None else min(rest, self.stop)

    def _frame(self, t: float) -> int:
        return int((self.start + (min(t, self.stop) if self.stop is not None else t)) * self.fps + 1e-4)

    def key(self, t: float):
        return self.path, self._frame(t)

    def __call__(self, t: float) -> np.ndarray:
        n = self._frame(t)
        if self.file is None or n < self.last[0]:        # the first picture, or back to an earlier one
            self.file = av.open(self.path)
            stream = self.file.streams.video[0]
            stream.thread_type = "AUTO"
            self.frames, self.last = self.file.decode(stream), (-1, None)
        while self.last[0] < n:
            f = next(self.frames, None)
            if f is None:                                # past the end: hold the last picture
                break
            i = round(float(f.pts * f.time_base) * self.fps)
            self.last = (i, self._picture(f) if i >= n - 1 or self.last[1] is None else self.last[1])
        return self.last[1]

    def _picture(self, f) -> np.ndarray:
        a = f.to_ndarray(format="bgr24")
        h, w = a.shape[:2]
        if not self.whole or w * H >= h * W:
            return a
        a = cv2.resize(a, (round(w * H / h), H), interpolation=cv2.INTER_AREA if h > H else cv2.INTER_CUBIC)
        side = W - a.shape[1]
        return cv2.copyMakeBorder(a, 0, 0, side // 2, side - side // 2, cv2.BORDER_CONSTANT)


class Monitor(Shot):
    """The app with a video running in its preview. The video comes from the file, at full sharpness, not from the pictures.

    where: x, y, width and height of the preview in the page, corner: radius of its round corners.
    """

    def __init__(self, shot: Shot, film: Film, where: tuple[float, float, float, float], corner: float = 0):
        self.shot, self.film, self.where, self.corner = shot, film, where, corner

    def key(self, t: float):
        return self.shot.key(t), self.film.key(t)

    def __call__(self, t: float) -> np.ndarray:
        return self.shot(t)

    def insert(self, out: np.ndarray, view, t: float) -> None:
        x0, y0, s, d = view
        f = self.film(t)
        x, y, b, h = self.where
        px, py, pb = (x * d - x0) / s, (y * d - y0) / s, b * d / s
        k = f.shape[1] / pb                              # pixels of the video per pixel of the output
        ph = f.shape[0] / k
        if k > 1.04:
            f = cv2.GaussianBlur(f, (0, 0), 0.42 * math.sqrt(k * k - 1))
        a0, b0, a1, b1 = max(0, math.floor(px)), max(0, math.floor(py)), min(W, math.ceil(px + pb)), min(H, math.ceil(py + ph))
        if a1 <= a0 or b1 <= b0:
            return
        m = np.float32([[k, 0, (a0 - px) * k + (k - 1) / 2], [0, k, (b0 - py) * k + (k - 1) / 2]])
        new = cv2.warpAffine(f, m, (a1 - a0, b1 - b0), flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
        if self.corner:
            c = _round(b1 - b0, a1 - a0, round(self.corner * pb / b))[..., None]
            new = np.clip(out[b0:b1, a0:a1] * (1 - c) + new * c + 0.5, 0, 255).astype(np.uint8)
        out[b0:b1, a0:a1] = new


class Picture(Shot):
    """A picture that fills the frame. move=[(second, x, y, zoom), ...]: a slow camera move over it."""
    full = True

    def __init__(self, path: str | Path, move: list[tuple[float, float, float, float]] | None = None):
        super().__init__(str(path))
        if move:
            c = Clip(0)
            c.cam = list(move)
            self.move = c._camera


class Black(Shot):
    """A black frame, for the last sentence with the link."""
    full = True

    def __init__(self):
        self.name = "black"

    def __call__(self, t: float) -> np.ndarray:
        return np.zeros((H, W, 3), np.uint8)


class Compare:
    """Two full pictures or videos with a moving border: left of it b, right of it a. share(t) = part of the width b covers."""
    full = True

    def __init__(self, a, b, share):
        self.a, self.b, self.share = a, b, share

    def key(self, t: float):
        return self.a.key(t), self.b.key(t), round(self.share(t), 4)

    def __call__(self, t: float) -> np.ndarray:
        b = self.b(t)
        h, w = b.shape[:2]
        a = self.a(t)
        if a.shape[:2] != (h, w):
            a = cv2.resize(a, (w, h), interpolation=cv2.INTER_CUBIC)
        x = self.share(t) * w
        k = int(x)
        out = a.copy()
        if k > 0:
            out[:, :k] = b[:, :k]
        if 1 < x < w - 1:
            out[:, max(0, k - 1):k + 2] = 255
        return out


def _round(h: int, w: int, r: int) -> np.ndarray:
    """Coverage of a rectangle with round corners, 0 to 1."""
    m = np.zeros((h * 4, w * 4), np.uint8)
    q = r * 4
    cv2.rectangle(m, (q, 0), (w * 4 - q - 1, h * 4 - 1), 255, -1)
    cv2.rectangle(m, (0, q), (w * 4 - 1, h * 4 - q - 1), 255, -1)
    for x, y in ((q, q), (w * 4 - q - 1, q), (q, h * 4 - q - 1), (w * 4 - q - 1, h * 4 - q - 1)):
        cv2.circle(m, (x, y), q, 255, -1)
    return cv2.resize(m, (w, h), interpolation=cv2.INTER_AREA).astype(np.float32) / 255


# ------------------------------------------------------------------------------------------------ pointer

def _arrow(height: int = 58) -> tuple[np.ndarray, np.ndarray, float]:
    """The arrow, drawn large and scaled down: white with a dark rim. Returns color, coverage and rim width."""
    k = 8
    p = np.array([[0, 0], [0, 16.6], [3.9, 13.0], [6.5, 19.1], [9.3, 17.9], [6.7, 11.9], [11.9, 11.9]], np.float32)
    m = height / 20.0 * k
    rim = 1.15 * m
    q = (p * m + rim).astype(np.int32)
    g = int(20 * m + 2 * rim)
    outer = np.zeros((g, int(13 * m + 2 * rim)), np.uint8)
    cv2.fillPoly(outer, [q], 255, cv2.LINE_AA)
    outer = cv2.dilate(outer, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(1.1 * m) | 1,) * 2))
    inner = np.zeros_like(outer)
    cv2.fillPoly(inner, [q], 255, cv2.LINE_AA)
    n = (outer.shape[1] // k, outer.shape[0] // k)
    outer, inner = (cv2.resize(x, n, interpolation=cv2.INTER_AREA).astype(np.float32) / 255 for x in (outer, inner))
    color = inner[..., None] * np.array([255, 255, 255], np.float32) + (1 - inner[..., None]) * np.array([20, 20, 22], np.float32)
    return color, outer, rim / k


def _shadow(cover: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    r = 9
    d = cv2.copyMakeBorder(cover, r * 2, r * 2, r * 2, r * 2, cv2.BORDER_CONSTANT, value=0)
    d = cv2.GaussianBlur(d, (0, 0), 5) * 0.45
    return np.zeros((*d.shape, 3), np.float32), d


ARROW, ARROW_COVER, RIM = _arrow()
SHADOW, SHADOW_COVER = _shadow(ARROW_COVER)


def _lay(picture: np.ndarray, color: np.ndarray, cover: np.ndarray, x: float, y: float) -> None:
    """Puts a small picture with coverage at a position between pixels."""
    h, w = cover.shape
    x0, y0 = int(math.floor(x)), int(math.floor(y))
    m = np.float32([[1, 0, x - x0], [0, 1, y - y0]])
    d = cv2.warpAffine(cover, m, (w + 1, h + 1))
    f = cv2.warpAffine(color, m, (w + 1, h + 1), borderMode=cv2.BORDER_REPLICATE)
    a, b, c, e = max(0, x0), max(0, y0), min(W, x0 + w + 1), min(H, y0 + h + 1)
    if a >= c or b >= e:
        return
    d = d[b - y0:e - y0, a - x0:c - x0, None]
    f = f[b - y0:e - y0, a - x0:c - x0]
    z = picture[b:e, a:c].astype(np.float32)
    picture[b:e, a:c] = np.clip(z * (1 - d) + f * d + 0.5, 0, 255).astype(np.uint8)


# --------------------------------------------------------------------------------------------------- clip

class Clip:
    """What the film shows during one sentence.

    seconds: length in the film. voice: the second at which the sentence starts. dissolve: seconds of soft change from the clip
    before (0 = a hard cut).
    """

    def __init__(self, seconds: float, voice: float = 0.15, dissolve: float = 0.0):
        self.seconds, self.voice, self.dissolve = seconds, voice, dissolve
        self.layers: list[tuple[float, object, float]] = []
        self.cam: list[tuple[float, float, float, float]] = [(0.0, *FULL)]
        self.mouse: list[tuple[float, float, float]] = []
        self.clicks: list[float] = []
        self.away: list[tuple[float, float]] = []        # the pointer is hidden from ... to
        self.direct: list[tuple[float, float]] = []      # the pointer goes straight, without its small arc (while dragging)
        self.carried: list[tuple[float, float, str, tuple[float, float, float, float]]] = []
        self.dark: tuple[float, float] | None = None     # fade to black from ... to
        self.link: float | None = None                   # last clip: the second at which the link appears (None: right away)
        self.sounds: list[dict] = []

    # ---- building

    def show(self, t: float, source, fade: float = 0.0) -> "Clip":
        """From second t on: this picture (fade: soft change in so many seconds)."""
        self.layers.append((t, source, fade))
        return self

    def camera(self, t: float, x: float, y: float, zoom: float) -> "Clip":
        """At second t the camera looks at x, y. The same point twice = it stands still in between."""
        self.cam.append((t, x, y, zoom))
        return self

    def pointer(self, t: float, x: float, y: float, click: bool = False) -> "Clip":
        """At second t the pointer is at x, y."""
        self.mouse.append((t, x, y))
        if click:
            self.clicks.append(t)
        return self

    def hide_pointer(self, start: float, stop: float) -> "Clip":
        self.away.append((start, stop))
        return self

    def sound(self, t: float, file: str | Path, gain_db: float = 0.0, start: float = 0.0, seconds: float | None = None) -> "Clip":
        """From second t on you hear this file, on a track of its own (start: second in the file, seconds: how long)."""
        self.sounds.append({"t": t, "file": str(file), "gain_db": gain_db, "start": start, "seconds": seconds})
        return self

    def carry(self, start: float, stop: float, shot: str, tile: tuple[float, float, float, float]) -> "Clip":
        """While dragging: the tile (x, y, width, height in this shot) hangs at the pointer."""
        self.carried.append((start, stop, shot, tile))
        self.direct.append((start, stop))
        return self

    def fade_out(self, start: float, stop: float) -> "Clip":
        self.dark = (start, stop)
        return self

    def standing(self, limit: float = 0.5) -> list[tuple[float, float]]:
        """Where a video that fills the frame has ended and its last picture stands still, though the sentence goes on: (second, for how
        long). For the viewer that looks as if the film were frozen: a longer video, or let the camera move out of it in time."""
        out, order = [], sorted(self.layers, key=lambda x: x[0])
        for i, (t, source, _) in enumerate(order):
            if isinstance(source, Film):
                end = order[i + 1][0] if i + 1 < len(order) else self.seconds
                since = t + source.moves
                if end - since > limit and self._camera(since) == self._camera(end):
                    out.append((round(since, 2), round(end - since, 2)))
        return out

    # ---- one frame

    def _camera(self, t: float) -> tuple[float, float, float]:
        k = sorted(self.cam, key=lambda c: c[0])         # only by time: of two points at the same second the later line counts
        for (t0, x0, y0, z0), (t1, x1, y1, z1) in zip(k, k[1:]):
            if t0 <= t < t1:
                f = ease((t - t0) / (t1 - t0))
                z = math.exp(math.log(z0) * (1 - f) + math.log(z1) * f)
                g = f if abs(z1 - z0) < 1e-6 else (1 / z0 - 1 / z) / (1 / z0 - 1 / z1)   # a straight move instead of an arc
                return x0 + (x1 - x0) * g, y0 + (y1 - y0) * g, z
        return k[-1][1:] if t >= k[-1][0] else k[0][1:]

    def _where(self, t: float):
        m = self.mouse
        if not m or (t < m[0][0] - 1e-6 and len(m) == 1):
            return None
        for (t0, x0, y0), (t1, x1, y1) in zip(m, m[1:]):
            if t0 <= t < t1:
                f = ease((t - t0) / (t1 - t0))
                far = math.hypot(x1 - x0, y1 - y0)
                arc = 0.0 if any(a <= t < b for a, b in self.direct) else math.sin(math.pi * f) * min(26.0, 0.05 * far)
                far = far or 1.0
                return x0 + (x1 - x0) * f + arc * (y1 - y0) / far, y0 + (y1 - y0) * f - arc * (x1 - x0) / far
        return m[-1][1:] if t >= m[-1][0] else m[0][1:]

    def _draw(self, q, t: float, cam) -> np.ndarray:
        src = q(t)
        h, w = src.shape[:2]
        x, y, z = cam if not q.full else (VW / 2, VH / 2, 1.0)
        if q.full and getattr(q, "move", None):
            x, y, z = q.move(t)
        bw = w / z if not q.full else min(w, h * W / H) / z
        s = bw / W                                       # pixels of the source per pixel of the output
        cx, cy = x / VW * w, y / VH * h
        bh = bw * H / W
        cx, cy = min(max(cx, bw / 2), w - bw / 2), min(max(cy, bh / 2), h - bh / 2)
        key = (q.key(t), round(cx, 3), round(cy, 3), round(s, 5))
        if key == getattr(self, "_key", None):
            return self._out.copy()
        if s > 1.04:                                     # blur slightly before scaling down, otherwise fine lines flicker
            sk = round(s, 2)
            vk = (q.key(t), sk)
            if vk != getattr(self, "_soft_key", None):
                self._soft, self._soft_key = cv2.GaussianBlur(src, (0, 0), 0.42 * math.sqrt(sk * sk - 1)), vk
            src = self._soft
        m = np.float32([[s, 0, cx - bw / 2 + (s - 1) / 2], [0, s, cy - bh / 2 + (s - 1) / 2]])
        self._out = cv2.warpAffine(src, m, (W, H), flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
        self._key = key
        self._view = (cx - bw / 2, cy - bh / 2, s, w / VW)
        if isinstance(q, Monitor):
            q.insert(self._out, self._view, t)
        return self._out.copy()

    def _point(self, out: np.ndarray, view, t: float) -> None:
        """The pointer with its shadow and the ring of a click."""
        at = self._where(t)
        if not at or any(a <= t < b for a, b in self.away):
            return
        x0, y0, s, d = view
        px, py = (at[0] * d - x0) / s, (at[1] * d - y0) / s
        if not (-80 < px < W + 20 and -80 < py < H + 20):
            return
        for a, b, name, (gx, gy, gw, gh) in self.carried:
            if a <= t < b:
                q = load(name)
                k = q.shape[1] / VW
                tile = q[round(gy * k):round((gy + gh) * k), round(gx * k):round((gx + gw) * k)]
                n = (max(2, round(gw * d / s)), max(2, round(gh * d / s)))
                tile = cv2.resize(tile, n, interpolation=cv2.INTER_AREA if n[0] < tile.shape[1] else cv2.INTER_CUBIC).astype(np.float32)
                cover = _round(n[1], n[0], 8) * 0.82 * min(1.0, (t - a) / 0.1, (b - t) / 0.1)
                _lay(out, tile, cover, px - n[0] * 0.42, py - n[1] * 0.4)
        for k in self.clicks:
            if 0 <= t - k < 0.45:
                f = (t - k) / 0.45
                r = 16 + 34 * ease(f)
                part = out[max(0, int(py - 60)):max(0, int(py + 60)), max(0, int(px - 60)):max(0, int(px + 60))]
                if part.size:
                    o = part.copy()
                    cv2.circle(o, (int((px - max(0, int(px - 60))) * 16), int((py - max(0, int(py - 60))) * 16)), int(r * 16),
                               (255, 255, 255), 4, cv2.LINE_AA, 4)
                    cv2.addWeighted(o, 0.75 * (1 - f), part, 1 - 0.75 * (1 - f), 0, part)
        press = max((1 - abs((t - k) / 0.09) for k in self.clicks if abs(t - k) < 0.09), default=0.0)
        _lay(out, SHADOW, SHADOW_COVER, px - 18 - RIM + 5, py - 18 - RIM + 7)
        if press > 0:
            g = 1 - 0.12 * press
            f, a = (cv2.resize(v, None, fx=g, fy=g, interpolation=cv2.INTER_AREA) for v in (ARROW, ARROW_COVER))
            _lay(out, f, a, px - RIM * g, py - RIM * g)
        else:
            _lay(out, ARROW, ARROW_COVER, px - RIM, py - RIM)

    def frame(self, t: float) -> np.ndarray:
        now = [l for l in self.layers if l[0] <= t + 1e-9]
        if not now:
            raise SystemExit("A clip needs a picture at second 0: .show(0, ...)")
        t0, q, fade = now[-1]
        cam = self._camera(t)
        out = self._draw(q, t - t0, cam)
        if not q.full:
            self._point(out, self._view, t)
        if fade and t - t0 < fade and len(now) > 1:
            f = ease((t - t0) / fade)
            a0, qa, _ = now[-2]
            old = self._draw(qa, t - a0, cam)
            if not qa.full:
                self._point(old, self._view, t)
            out = cv2.addWeighted(old, 1 - f, out, f, 0)
        if self.dark and t > self.dark[0]:
            out = cv2.convertScaleAbs(out, alpha=max(0.0, 1 - ease((t - self.dark[0]) / (self.dark[1] - self.dark[0]))))
        return out

    # ---- files

    def render(self, target: str | Path) -> Path:
        """Writes the clip as H.264 in high quality, a little longer than it is used."""
        target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        with VideoWriter(target, W, H, Fraction(FPS)) as out:
            for i in range(round((self.seconds + TAIL) * FPS)):
                out.add(self.frame(i / FPS))
        return target

    def sheet(self, target: str | Path, count: int = 12, columns: int = 3, width: int = 640) -> Path:
        """Contact sheet: so many moments side by side, with their seconds."""
        times = [self.seconds * (i + 0.5) / count for i in range(count)]
        return contact_sheet([(t, self.frame(t)) for t in times], target, columns, width)


def contact_sheet(frames: list[tuple[float, np.ndarray]], target: str | Path, columns: int = 4, width: int = 480) -> Path:
    tiles = []
    for t, f in frames:
        b = cv2.resize(f, (width, width * f.shape[0] // f.shape[1]), interpolation=cv2.INTER_AREA)
        cv2.putText(b, f"{t:.2f}", (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2, cv2.LINE_AA)
        tiles.append(b)
    while len(tiles) % columns:
        tiles.append(np.zeros_like(tiles[0]))
    b = np.vstack([np.hstack(tiles[i:i + columns]) for i in range(0, len(tiles), columns)])
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    cv2.imencode(".jpg", b, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tofile(str(target))
    return target


# ------------------------------------------------------------------------------------------------- video

# The graphics card first, then software. (encoder, settings for an almost lossless clip, settings for a given bit rate)
ENCODERS = [
    ("h264_nvenc", {"preset": "p5", "rc": "constqp", "qp": "12", "bf": "0"},
     {"preset": "p6", "tune": "hq", "rc": "vbr", "bf": "2", "spatial-aq": "1", "temporal-aq": "1", "profile": "high"}),
    ("h264_amf", {"rc": "cqp", "qp_i": "12", "qp_p": "12", "quality": "quality"}, {"rc": "vbr_peak", "quality": "quality"}),
    ("h264_qsv", {"global_quality": "14", "preset": "slower"}, {"preset": "slower"}),
    ("libx264", {"crf": "10", "preset": "veryfast"}, {"preset": "slow"}),
]
_encoder: tuple | None = None


def encoder() -> tuple:
    """The first encoder of the list that works on this computer."""
    global _encoder
    if _encoder is None:
        for entry in ENCODERS:
            try:
                c = av.CodecContext.create(entry[0], "w")
                c.width, c.height, c.pix_fmt, c.time_base, c.framerate = 640, 360, "yuv420p", Fraction(1, 30), Fraction(30)
                c.options = entry[1]
                f = av.VideoFrame(640, 360, "yuv420p")
                f.pts = 0
                c.encode(f)
                c.encode(None)
                _encoder = entry
                break
            except Exception:  # noqa: BLE001 - this one is not available here
                continue
        else:
            raise SystemExit("No H.264 encoder works on this computer.")
    return _encoder


class VideoWriter:
    """H.264 file with correct colors (BT.709). bitrate: bits per second, without it almost lossless. sound: a sound stream of
    another file, copied as it is (add_sound for each of its packets)."""

    def __init__(self, target: Path, width: int, height: int, fps: Fraction, bitrate: int | None = None, sound=None):
        name, best, given = encoder()
        self.file = av.open(str(target), "w", options={"movflags": "+faststart"})
        s = self.stream = self.file.add_stream(name, rate=fps)
        s.width, s.height, s.pix_fmt, s.time_base = width, height, "yuv420p", 1 / fps
        s.options = {**(given if bitrate else best), "g": str(round(fps) * (2 if bitrate else 1))}
        if bitrate:
            s.bit_rate = bitrate
            s.options = {**s.options, "maxrate": str(round(bitrate * 1.7)), "bufsize": str(round(bitrate * 2.5))}
        c = s.codec_context
        c.color_range, c.colorspace, c.color_primaries, c.color_trc = 1, 1, 1, 1
        self.sound = self.file.add_stream_from_template(sound) if sound is not None else None
        self.count, self.time_base = 0, 1 / fps

    def __enter__(self) -> "VideoWriter":
        return self

    def add(self, picture: np.ndarray) -> None:
        f = av.VideoFrame.from_ndarray(picture, format="bgr24")
        self.add_frame(f.reformat(format="yuv420p", src_colorspace="ITU709", dst_colorspace="ITU709",
                                  src_color_range="JPEG", dst_color_range="MPEG"))

    def add_frame(self, f: av.VideoFrame) -> None:
        f.pts, f.time_base, f.pict_type = self.count, self.time_base, 0
        self.count += 1
        for p in self.stream.encode(f):
            self.file.mux(p)

    def add_sound(self, packet: av.Packet) -> None:
        packet.stream = self.sound
        self.file.mux(packet)

    def __exit__(self, *error) -> None:
        for p in self.stream.encode():
            self.file.mux(p)
        self.file.close()
