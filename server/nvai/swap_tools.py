"""„Im Video tauschen“, Aussehen ändern (seit 1.12.4): Was wird neu gerechnet, was bleibt vom Original stehen?

Bis 1.12.3 rechnete LTX den ganzen Clip neu, nur das Skelett der Person führte. Gemessen am 27.12.2026 (Wohnzimmer, stehende
Kamera, 5 s in 1080p): Der Raum rückte um bis zu 180 px weg, das Gesicht lächelte anders als im Original. Jetzt sagen die
Körperpunkte und das geänderte erste Bild, welche Teile der Person sich ändern; nur sie mit einem Rand werden neu gerechnet
(comfy_nodes/nvai_keep.py), alles andere bleibt der Originalclip.

    python swap_tools.py area <video> <pose.json> <erstes Bild geändert> <Breite> <Höhe der Rechnung> <bereich.mkv> <start.png>
                              [--text "<Anweisung>"]
        → bereich.mkv (weiß = neu, 8 Pixel der Rechnung je Punkt), start.png (erstes Bild: Original mit dem Neuen darin);
          JSON mit keep (false: der ganze Clip muss neu gerechnet werden), parts, share
    python swap_tools.py lay <video> <neuer Clip> <bereich.mkv> <aus.mp4> <Ton|->
        → der neue Clip im Bereich, sonst das Original
    python swap_tools.py camera <video>
        → JSON mit still: steht die Kamera? (für „Bewegung übernehmen“, null = nicht zu sagen)
Läuft wie face_pass_tools.py im Python von ComfyUI (OpenCV, NumPy)."""
import json
import re
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

# läuft mit python -I, der eigene Ordner fehlt dort im Suchpfad; hinten anhängen, nichts verdecken
sys.path.append(str(Path(__file__).resolve().parent))
import face_pass_tools as clips  # noqa: E402
import outpaint_align as align  # noqa: E402

GRID = 8              # Pixel der Rechnung je Punkt der Bereichsmaske; ein Feld hat in Stufe 1 acht, in Stufe 2 vier Punkte je Seite
STEP = 8              # Bilder je Latent-Bild (das erste steht für sich)
SCORE = 0.3           # darunter gilt ein Körperpunkt als nicht gefunden (wie beim Zeichnen des Skeletts)
REACH = 0.32          # Rand um Arme, Rumpf und Beine in Rumpflängen (gut 15 cm): Ärmel, Falten; was weiter reicht, wird gemessen
FAR = 0.8             # reicht das Neue weiter hinaus (Schirm, Ballkleid), wird der ganze Clip gerechnet
TIGHT = 0.12          # so dicht (in Rumpflängen) an Schultern und Armen gehört alles zur Kleidung
CHANGED = 14.0        # Farbabstand (Lab, über 9 px weich), ab dem eine Stelle als geändert gilt; FLUX malt sonst bis 10 daneben
PART = 0.12           # so viel eines Körperteils muss sich geändert haben
SPOT, STRONG = 0.003, 22.0   # abseits der Person zählt ein Fleck erst ab diesem Anteil des Bildes und diesem mittleren Farbabstand
EDGE = 0.02           # Bildrand, den das Zurechtrücken verfälscht: zählt abseits der Person nicht
STILL = 9.0           # so wenig (0 bis 255) darf sich die Stelle im Clip bewegen, damit sie als fester Bereich dazukommt
TONE = 14.0           # verschiebt sich die Farbe des ganzen Bildes weiter (Nacht, anderer Stil), wird der ganze Clip gerechnet
WIDE_SPOT = 0.25      # ebenso, wenn sich abseits der Person mehr als dieser Anteil geändert hat
LOST = 0.25           # fehlt die Person in mehr Bildern, wird der ganze Clip gerechnet
JUMP = 0.7            # so weit (in Rumpflängen) rückt niemand von einem Bild zum nächsten: andere Person gefunden oder Schnitt
HAIR = 1.35           # so viel breiter als das Gesicht bleibt der Kopf samt Ohren und Haaren stehen
STAND = 0.006         # so wenig der Breite darf eine Bildecke wandern, damit die Kamera als ruhig gilt (11 px in 1080p)
GAP = 8               # so viele Bilder ohne einen Körperpunkt werden aus den Nachbarn ergänzt

# Wörter für Kleines am Kopf, das man im weichen Farbabstand kaum sieht (dünne Brille, Ohrringe): Dort rechnet dieser Teil neu, auch
# wenn der Unterschied klein ist. Mütze, Kapuze und Haare sieht man dem ersten Bild an
_TOP = r"(?:earrings?|headband|hairpins?|barrettes?|tiara|hair\s?clips?|ohrringe?|stirnband|haarspangen?|haarreif\w*)"
_FACE = (r"(?:glasses|sunglasses|goggles|mask|beard\w*|mustache|moustache|shaven?|faces?|facial|eyes?|eyebrows?|lips?|lipstick|mouth|"
         r"teeth|nose|cheeks?|makeup|make-up|freckles|wrinkles|smil\w*|laugh\w*|cry\w*|angry|sad|younger|older|brille|sonnenbrille|"
         r"maske|bart|gesicht|augen?|lippen|mund|zähne|nase|schminke|lächel\w*|lach\w*|jünger|älter)")
TOP_WORDS, FACE_WORDS = (re.compile(rf"\b{w}\b", re.IGNORECASE) for w in (_TOP, _FACE))
# „the man with the dark beard wears …“ sagt nur, wer gemeint ist
WHO = re.compile(rf"\b(?:with|mit)\s+(?:the|his|her|their|dem|der|den|seinem|ihrem|seiner|ihrer|seinen|ihren)\s+(?:[\w-]+\s+){{0,2}}"
                 rf"(?:{_TOP}|{_FACE})\b", re.IGNORECASE)


def named(text: str) -> set[str]:
    """Teile des Kopfes, die die Anweisung nennt: head (Haare, Kopfbedeckung), face"""
    rest = WHO.sub(" ", text or "")
    return ({"face", "head"} if FACE_WORDS.search(rest) else set()) | ({"head"} if TOP_WORDS.search(rest) else set())


# ----------------------------------------------------------------------------- Körperteile

def _points(flat: list | None, n: int, k: float) -> np.ndarray:
    """[x, y] je Punkt im Raster der Maske, NaN, wo nichts gefunden wurde"""
    a = np.full((n, 3), -1.0) if not flat else np.asarray(flat, dtype=np.float64).reshape(-1, 3)[:n]
    a = np.concatenate([a, np.full((n - len(a), 3), -1.0)]) if len(a) < n else a
    return np.where((a[:, 2:] >= SCORE) & (a[:, :1] > 0) & (a[:, 1:2] > 0), a[:, :2] * k, np.nan)


class Person:
    """Eine Person in einem Bild: ihre Teile als Flächen im Raster der Maske"""

    def __init__(self, raw: dict, k: float, size: tuple[int, int]) -> None:
        self.w, self.h = size
        self.body, self.face = _points(raw.get("pose_keypoints_2d"), 18, k), _points(raw.get("face_keypoints_2d"), 70, k)
        self.hands = [_points(raw.get(f"hand_{s}_keypoints_2d"), 21, k) for s in ("right", "left")]
        self.feet = _points(raw.get("foot_keypoints_2d"), 6, k)

    def there(self) -> bool:
        return bool(np.isfinite(self.body[[2, 5], 0]).any())

    def _length(self, a: int, b: int) -> float:
        return float(np.linalg.norm(self.body[a] - self.body[b]))

    def scale(self) -> float:
        """Rumpflänge; ohne Hüfte im Bild aus Schulterbreite oder Gesicht geschätzt"""
        seen = [v for v in (self._length(2, 8), self._length(5, 11)) if np.isfinite(v)]
        wide = self._length(2, 5)
        known = self.face[np.isfinite(self.face[:, 0])]
        face = float(np.ptp(known[:, 1])) if len(known) > 20 else np.nan
        guess = [v for v in (float(np.mean(seen)) if seen else np.nan, 1.3 * wide, 1.3 * face) if np.isfinite(v)]
        return max(guess) if guess else np.nan

    def _lines(self, pairs: list[tuple[np.ndarray, np.ndarray]], width: float) -> np.ndarray:
        out = np.zeros((self.h, self.w), np.uint8)
        t = max(1, round(2 * width))
        for a, b in pairs:
            if np.isfinite(a).all() and np.isfinite(b).all():
                cv2.line(out, tuple(np.round(a).astype(int)), tuple(np.round(b).astype(int)), 1, t)
        return out > 0

    def _hull(self, pts: np.ndarray, grow: float = 0.0) -> np.ndarray:
        out = np.zeros((self.h, self.w), np.uint8)
        pts = pts[np.isfinite(pts[:, 0])]
        if len(pts) > 2:
            hull = cv2.convexHull(np.round(pts).astype(np.int32))
            cv2.fillConvexPoly(out, hull, 1)
            if grow >= 0.5:
                cv2.polylines(out, [hull], True, 1, max(1, round(2 * grow)))
        return out > 0

    def torso(self, grow: float) -> np.ndarray:
        """Rumpf; ohne gefundene Hüfte (nah dran) von den Schultern bis zum unteren Bildrand"""
        up, low = self.body[[2, 5]], self.body[[8, 11]].copy()
        for i in (0, 1):   # eine Hüfte fehlt: aus der anderen und der Lage der Schultern
            if not np.isfinite(low[i]).all() and np.isfinite(low[1 - i]).all() and np.isfinite(up).all():
                low[i] = low[1 - i] + 0.7 * (up[i] - up[1 - i])
        low = np.where(np.isfinite(low), low, np.column_stack([up[:, 0], np.full(2, self.h + grow)]))
        return self._hull(np.concatenate([up, low]), grow)

    def below(self) -> np.ndarray:
        """Je Punkt, wie weit er unter der Hüfte liegt (in Rumpflängen, entlang des Rumpfs; darüber negativ)"""
        up, low = self.body[[2, 5]], self.body[[8, 11]]
        top = np.nanmean(up, axis=0)
        hip = np.nanmean(low, axis=0) if np.isfinite(low).any() else np.array([top[0], self.h + 0.3 * self.scale()])
        axis = (hip - top) / (float(np.linalg.norm(hip - top)) or 1.0)
        y, x = np.mgrid[0:self.h, 0:self.w]
        return ((x + 0.5 - hip[0]) * axis[0] + (y + 0.5 - hip[1]) * axis[1]) / self.scale()

    def arms(self, width: float) -> np.ndarray:
        b = self.body
        return self._lines([(b[2], b[3]), (b[3], b[4]), (b[5], b[6]), (b[6], b[7])], width)

    def legs(self, width: float) -> np.ndarray:
        b = self.body
        return self._lines([(b[8], b[9]), (b[9], b[10]), (b[11], b[12]), (b[12], b[13]), (b[8], b[11])], width)

    def shoes(self, width: float) -> np.ndarray:
        b, f = self.body, self.feet
        return self._lines([(b[13], f[0]), (b[13], f[2]), (b[10], f[3]), (b[10], f[5]), (f[0], f[2]), (f[3], f[5])], width)

    def palms(self, grow: float) -> np.ndarray:
        return self._hull(self.hands[0], grow) | self._hull(self.hands[1], grow)

    def _face_axes(self) -> tuple | None:
        """(Kinn, Richtung nach oben, zur Seite, Höhe Kinn bis Brauen, gefundene Punkte)"""
        pts = self.face[np.isfinite(self.face[:, 0])]
        if len(pts) < 20:
            return None
        low = self.face[8] if np.isfinite(self.face[8, 0]) else pts[pts[:, 1].argmax()]
        brows = self.face[17:27][np.isfinite(self.face[17:27, 0])]
        up = (brows.mean(axis=0) if len(brows) else pts[pts[:, 1].argmin()]) - low
        tall = float(np.linalg.norm(up)) or 1.0
        up = up / tall
        return low, up, np.array([-up[1], up[0]]), tall, pts

    def height(self) -> np.ndarray:
        """Je Punkt die Höhe über dem Kinn (1 = Brauen)"""
        got = self._face_axes()
        if got is None:
            return np.full((self.h, self.w), np.inf)
        low, up, _, tall, _ = got
        y, x = np.mgrid[0:self.h, 0:self.w]
        return ((x + 0.5 - low[0]) * up[0] + (y + 0.5 - low[1]) * up[1]) / tall

    def core(self) -> np.ndarray:
        """Augen, Nase und Mund ohne den Rand des Gesichts"""
        got = self._face_axes()
        if got is None:
            return np.zeros((self.h, self.w), bool)
        low, up, side, tall, pts = got
        middle = low + 0.6 * tall * up + side * float((((pts - low) @ side).min() + ((pts - low) @ side).max()) / 2)
        return self._hull(middle + 0.65 * (pts - middle))

    def head(self, grow: float = 0.0, hair: float = 0.0, wide: float = 1.0) -> np.ndarray:
        """Gesicht (Kinnlinie bis Brauen). `hair` verlängert um so viele Gesichtshöhen zum Scheitel, `wide` verbreitert oberhalb des
        Mundes (Ohren, Haare); gedreht mit dem Kopf"""
        got = self._face_axes()
        if got is None:
            return np.zeros((self.h, self.w), bool)
        low, up, side, tall, pts = got
        along, across = (pts - low) @ up, (pts - low) @ side
        mid = float(across.min() + across.max()) / 2
        above = along > 0.35 * tall
        spread = mid + (across - mid) * np.where(above, wide, 1.0)
        out = [low + a * up + c * side for a, c in zip(along, spread)]
        if hair and above.any():
            top, half = float(along.max()) + hair * tall, 0.92 * wide * float(np.abs(across[above] - mid).max())
            out += [low + (top - 0.25 * hair * tall) * up + (mid + c * half) * side for c in (-1, 1)]
            out += [low + top * up + (mid + c * 0.6 * half) * side for c in (-1, 1)]
        return self._hull(np.array(out), grow)


def _fill(points: list[np.ndarray]) -> None:
    """Einzelne Bilder ohne einen Punkt aus den Bildern davor und danach ergänzen (an Ort und Stelle)"""
    a = np.stack(points)
    t = np.arange(len(a))
    for k in range(a.shape[1]):
        seen = np.flatnonzero(np.isfinite(a[:, k, 0]))
        for u, v in zip(seen[:-1], seen[1:]):
            if 1 < v - u <= GAP + 1:
                for c in (0, 1):
                    a[u + 1:v, k, c] = np.interp(t[u + 1:v], (u, v), (a[u, k, c], a[v, k, c]))
        if len(seen):   # am Anfang und am Ende gibt es nur einen Nachbarn
            u, v = seen[0], seen[-1]
            a[max(0, u - GAP):u, k], a[v + 1:v + 1 + GAP, k] = a[u, k], a[v, k]
    for p, q in zip(points, a):
        p[:] = q


def _parts_of(p: Person) -> list[np.ndarray]:
    return [p.body, p.face, p.feet, *p.hands]


def _jumps(people: list[Person]) -> list[int]:
    """Bilder, in denen die Person gegenüber dem letzten Fund weiter gerückt ist, als sich jemand bewegt"""
    out, last = [], None
    for i, p in enumerate(people):
        if not p.there():
            continue
        c, s = np.nanmean(p.body[[2, 5]], axis=0), p.scale()
        if last is not None and i - last[0] <= GAP and np.linalg.norm(c - last[1]) > JUMP * max(s, last[2]) * (i - last[0]) ** 0.5:
            out.append(i)
        last = (i, c, s)
    return out


def read_pose(path: str, width: int, height: int) -> tuple[list[Person | None], int]:
    """(die Person je Bild im Raster der Maske, None ohne Fund; wie oft sie auf eine andere Stelle springt)"""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    size = (width // GRID, height // GRID)
    all_ = [Person((f["people"] or [{}])[0], size[0] / f["canvas_width"], size) for f in raw]
    jumps = _jumps(all_)
    for i in jumps:   # Ausreißer in einem einzelnen Bild: hin und gleich wieder zurück
        if i + 1 in jumps:
            for a in _parts_of(all_[i]):
                a[:] = np.nan
    for k in range(5):
        _fill([_parts_of(p)[k] for p in all_])
    return [p if p.there() else None for p in all_], len(_jumps(all_))


# ----------------------------------------------------------------------------- was sich geändert hat

def difference(a: np.ndarray, b: np.ndarray, sigma: float = 9.0) -> tuple[np.ndarray, float]:
    """(Farbabstand zweier Bilder in Lab, Verschiebung des ganzen Bildes). Vorher weich gemacht: Nur Flächen zählen, nicht die feine
    Zeichnung"""
    x, y = (cv2.GaussianBlur(cv2.cvtColor(i, cv2.COLOR_RGB2LAB).astype(np.float32), (0, 0), sigma) for i in (a, b))
    d = x - y
    tone = np.median(d.reshape(-1, 3), axis=0)   # FLUX verschiebt gern alles um denselben Ton
    return np.linalg.norm(d - tone, axis=2), float(np.linalg.norm(tone))


def _shrink(d: np.ndarray, w: int, h: int) -> np.ndarray:
    return cv2.resize(d, (w, h), interpolation=cv2.INTER_AREA)


def changed_parts(d: np.ndarray, p: Person, text: str = "") -> dict[str, float]:
    """Anteil je Körperteil, der sich im ersten Bild geändert hat. d: Farbabstand im Raster der Maske"""
    s = p.scale()
    zones = {"torso": p.torso(0.05 * s), "arms": p.arms(0.1 * s), "legs": p.legs(0.12 * s) & ~p.torso(0.1 * s),
             "shoes": p.shoes(0.08 * s), "hands": p.palms(0.0), "face": p.head(0.0),
             "head": p.head(0.05 * s, hair=0.8, wide=1.2) & ~p.head(0.0) & (p.height() > 0.5)}   # darunter liegt oft die Schulter
    out = {k: round(float((d[z] > CHANGED).mean()), 3) for k, z in zones.items() if z.any()}
    core = p.core()        # Augen, Nase, Mund: Ein Kragen oder eine Kapuze an der Wange ist noch kein neues Gesicht
    if core.any():
        out["face"] = round(float(((d > CHANGED) & ~covered(d, p))[core].mean()), 3)
    return out | {k: 1.0 for k in named(text) & set(out)}


def layers(depth: np.ndarray, zone: np.ndarray, new: np.ndarray, step: float, share: float) -> float:
    """Schicht für Schicht ab 0, solange sich mindestens `share` davon geändert hat: wie tief das Neue reicht"""
    t = 0.0
    while t < 1.5:
        ring = zone & (depth >= t) & (depth < t + step)
        if not ring.any() or float(new[ring].mean()) < share:
            break
        t += step
    return t


def covered(d: np.ndarray, p: Person, clothes: np.ndarray | None = None) -> np.ndarray:
    """Was im ersten Bild Neues über den Rand des Kopfes ragt: Kragen, Kapuze, Mütze. Flecken mitten im Gesicht zählen nicht, und mit
    `clothes` auch keine, die mit der neuen Kleidung nicht zusammenhängen (FLUX malt eine Mütze gern etwas heller nach)"""
    n, marks = cv2.connectedComponents((d > CHANGED).astype(np.uint8), connectivity=8)
    face, out = p.head(0.0), np.zeros((p.h, p.w), bool)
    for k in range(1, n):
        one = marks == k
        if (one & ~face).sum() >= 0.3 * one.sum() and (clothes is None or (one & clothes).any()):
            out |= one
    return out


def follow(old: np.ndarray, now: np.ndarray) -> np.ndarray | None:
    """Affine Abbildung vom Gesicht des ersten Bildes auf dieses"""
    both = np.isfinite(old[:, 0]) & np.isfinite(now[:, 0])
    if both.sum() < 12:
        return None
    a = np.concatenate([old[both], np.ones((int(both.sum()), 1))], axis=1)
    if np.linalg.matrix_rank(a, tol=1e-3) < 3:
        return None
    return np.linalg.lstsq(a, now[both], rcond=None)[0].T.astype(np.float32)


def body(p: Person, parts: set[str], r: float) -> np.ndarray:
    """Die geänderten Teile mit einem Rand von `r` Punkten"""
    out = np.zeros((p.h, p.w), bool)
    if "torso" in parts:
        out |= p.torso(r)
    if parts & {"arms", "hands"}:
        out |= p.arms(r) | p.palms(0.6 * r)
    if "legs" in parts:
        out |= p.legs(r)
    if parts & {"shoes", "legs"}:
        out |= p.shoes(0.7 * r)
    if parts & {"head", "face"}:
        out |= p.head(0.9 * r, hair=0.9 if "head" in parts else 0.0)
    return out


class Reach:
    """Aus dem ersten Bild gemessen: wie weit das Neue über den Körper hinausreicht (weiter Mantel) und wo es zu Teilen hin
    aufhört, die gleich bleiben. Alles in Rumpflängen. new: was sich an der Person geändert hat"""

    def __init__(self, d: np.ndarray, new: np.ndarray, p: Person, parts: set[str]) -> None:
        s, down = p.scale(), p.below()
        self.face = p.face.copy()
        known = p.face[np.isfinite(p.face[:, 0])]
        rim = int(round(0.05 * float(np.ptp(known[:, 0])))) if len(known) else 0     # der Stoff liegt im neuen Clip nie genau gleich
        self.over = cv2.dilate(covered(d, p, body(p, parts - {"face"}, 0.05 * s)).astype(np.uint8), np.ones((2 * rim + 1,) * 2, np.uint8))
        self.hem = 0.1 + max(0.06, layers(down, p.legs(0.15 * s), new, 0.05, 0.5))       # Pullover über der Hose
        self.waist = 0.1 + max(0.06, layers(-down, p.torso(0.0), new, 0.05, 0.5))        # Hose unter dem Pullover
        far = cv2.distanceTransform((~body(p, parts, 0.02 * s)).astype(np.uint8), cv2.DIST_L2, 5)[new & ~still(p, parts, self)]
        self.out = max(REACH, 0.1 + (float(np.percentile(far, 98)) / s if far.size else 0.0))

    def hides(self, p: Person) -> np.ndarray:
        """Wo das Neue in diesem Bild den Kopf verdeckt: die Stellen des ersten Bildes, mit dem Gesicht mitgeführt"""
        m = follow(self.face, p.face)
        if m is None:
            return np.zeros((p.h, p.w), bool)
        m[:, 2] += m[:, :2] @ np.array([0.5, 0.5], np.float32) - 0.5       # Punkte zählen ab der Ecke, Bildpunkte ab der Mitte
        return cv2.warpAffine(self.over, m, (p.w, p.h), flags=cv2.INTER_NEAREST) > 0


def still(p: Person, parts: set[str], reach: Reach) -> np.ndarray:
    """Was von der Person stehen bleibt: der Kopf samt Ohren und Haaren (unter einer neuen Mütze nur das Gesicht), die Beine unter dem
    Saum, der Rumpf über dem Bund"""
    s, out = p.scale(), np.zeros((p.h, p.w), bool)
    if "face" not in parts:
        out |= (p.head(0.0) if "head" in parts else p.head(0.0, hair=1.2, wide=HAIR)) & ~reach.hides(p)
    if "torso" in parts and not parts & {"legs", "shoes"}:
        out |= (p.legs(0.22 * s) | p.shoes(0.2 * s)) & (p.below() > reach.hem)
    if "legs" in parts and "torso" not in parts:
        out |= p.torso(0.1 * s) & (p.below() < -reach.waist)
    return out


def region(p: Person, parts: set[str], reach: Reach) -> tuple[np.ndarray, np.ndarray]:
    """(Bereich, der für diese Person neu gerechnet wird, was von ihr stehen bleibt). Was dicht an der neuen Kleidung liegt, geht
    vor, außer dem Gesicht selbst."""
    s = p.scale()
    near = body(p, parts, reach.out * s)
    if "face" not in parts:
        near |= reach.hides(p) & p.head(0.05 * s, hair=1.2, wide=HAIR)
    if "torso" in parts and not parts & {"legs", "shoes"}:       # unter dem Saum nur noch, was zu den Armen gehört
        near &= (p.below() < reach.hem) | body(p, parts & {"arms", "hands"}, 0.5 * reach.out * s)
    if "legs" in parts and "torso" not in parts:
        near &= p.below() > -reach.waist
    kept = still(p, parts, reach)
    close = np.zeros_like(near)
    if "torso" in parts:
        close |= p.torso(TIGHT * s) & (p.below() < reach.hem) & ~(p.head(0.0) & ~reach.hides(p))
    if parts & {"arms", "hands"}:
        close |= p.arms(TIGHT * s) | p.palms(0.0)
    return (near & ~kept) | close, kept & ~close


def groups(m: np.ndarray, heads: np.ndarray) -> np.ndarray:
    """Je Latent-Bild (1 Bild, dann je STEP Bilder) die Vereinigung samt der beiden Nachbarn, wieder auf die Bilder verteilt. Was nur
    ein Nachbar braucht, darf den Kopf dieses Latent-Bilds nicht wegnehmen."""
    def each(x: np.ndarray) -> np.ndarray:
        return np.stack([x[0]] + [x[i:i + STEP].any(axis=0) for i in range(1, len(x), STEP)])
    own, head = each(m), each(heads)
    wide = own.copy()
    wide[1:] |= own[:-1] & ~head[1:]
    wide[:-1] |= own[1:] & ~head[:-1]
    return np.concatenate([wide[:1], np.repeat(wide[1:], STEP, axis=0)])[:len(m)]


def _cells(m: np.ndarray, side: int) -> np.ndarray:
    """Auf Felder zu `side` × `side` Punkten aufgerundet"""
    n, h, w = m.shape
    c = m[:, :h // side * side, :w // side * side].reshape(n, h // side, side, w // side, side).any(axis=(2, 4))
    return np.repeat(np.repeat(c, side, axis=1), side, axis=2)


def sort_changes(d: np.ndarray, p: Person | None) -> tuple[np.ndarray, np.ndarray]:
    """Geänderte Stellen, getrennt nach (hängt mit der Person zusammen, liegt woanders)"""
    h, w = d.shape
    n, label, stats, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx((d > CHANGED).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)))
    mine, other = np.zeros((h, w), bool), np.zeros((h, w), bool)
    figure = np.zeros((h, w), bool)
    if p is not None:
        r = 0.1 * p.scale()
        figure = p.torso(r) | p.arms(r) | p.legs(r) | p.shoes(r) | p.palms(r) | p.head(r, hair=0.9)
    inside = np.zeros((h, w), bool)
    e = max(1, round(EDGE * w))
    inside[e:-e, e:-e] = True
    for i in range(1, n):
        spot = label == i
        if (spot & figure).any():
            mine |= spot
        elif (spot & inside).mean() >= SPOT and float(d[spot].mean()) >= STRONG:
            other |= spot
    return mine, other


def fixed_area(spots: np.ndarray, frames: list[np.ndarray]) -> np.ndarray | None:
    """Der feste Bereich um geänderte Stellen abseits der Person; None, wenn die Stelle im Clip selbst wandert (Kamerafahrt)"""
    h, w = spots.shape
    if not spots.any():
        return spots
    round_ = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * max(2, w // 40) + 1,) * 2)
    area = cv2.dilate(spots.astype(np.uint8), round_) > 0
    rim = area & ~(cv2.erode(spots.astype(np.uint8), round_) > 0)   # Bewegung sieht man am Umriss, nicht in der einfarbigen Fläche
    small = [cv2.resize(cv2.cvtColor(f, cv2.COLOR_RGB2GRAY), (w, h), interpolation=cv2.INTER_AREA).astype(np.float32)
             for f in frames[::max(1, len(frames) // 12)]]
    return area if max(float(np.percentile(np.abs(s - small[0])[rim], 90)) for s in small) < STILL else None


def cmd_area(video: str, pose: str, edited: str, gw: int, gh: int, redo_out: str, start_out: str, text: str = "") -> dict:
    frames, fps = clips.read_frames(video)
    people, jumps = read_pose(pose, gw, gh)
    n = min(len(frames), len(people))
    n = (n - 1) // STEP * STEP + 1
    frames, people = frames[:n], people[:n]
    height, width = frames[0].shape[:2]
    w, h = gw // GRID, gh // GRID
    orig = Image.fromarray(frames[0])
    new = Image.open(edited).convert("RGB")
    new = new if new.size == orig.size else new.resize(orig.size, Image.LANCZOS)

    def whole(reason: str, **more) -> dict:
        return {"keep": False, "reason": reason, "frames": n, **more}
    first, lost = people[0], sum(1 for p in people if p is None) / n
    if first is not None and lost > LOST:
        return whole("person_lost", lost=round(lost, 2))
    if first is not None and jumps:
        return whole("person_jumps", jumps=jumps)

    # Das geänderte Bild deckungsgleich rücken (verglichen wird neben der Person) und nachsehen, was sich geändert hat
    near = np.zeros((h, w), bool)
    if first is not None:
        r = REACH * first.scale()
        near = first.torso(r) | first.arms(r) | first.legs(r) | first.head(r, hair=0.9) | first.palms(r) | first.shoes(r)
    beside = Image.fromarray((~near * 255).astype(np.uint8)).resize(orig.size, Image.NEAREST)
    lined, (sx, sy, px, py, score) = align.line_up(new, orig, beside if (~near).mean() > 0.1 else None)
    d, tone = difference(np.asarray(lined), frames[0])
    d = _shrink(d, w, h)
    mine, other = sort_changes(d, first)
    shares = changed_parts(d, first, text) if first is not None else {}
    parts = {k for k, v in shares.items() if v >= PART}
    info = {"line_up": [round(sx, 4), round(sy, 4), round(px, 1), round(py, 1), round(score, 3)], "frames": n,
            "shares": shares, "elsewhere": round(float(other.mean()), 4), "tone": round(tone, 1)}
    if tone > TONE or float(other.mean()) > WIDE_SPOT:
        return whole("everywhere", **info)
    fixed = fixed_area(other, frames)
    if fixed is None and parts and float(other.mean()) < 0.02:
        fixed = np.zeros((h, w), bool)      # eine kleine Zutat von FLUX, um die niemand gebeten hat: Dort bleibt das Original
    if fixed is None:
        return whole("elsewhere", **info)
    if not parts and not fixed.any():
        return whole("nothing_found", **info)
    reach = Reach(d, mine, first, parts) if parts else None
    if reach and reach.out > FAR:
        return whole("reaches_out", reach=round(reach.out, 2), **info)
    masks, heads = [], []
    for p in people:
        m, k = fixed.copy(), np.zeros((h, w), bool)
        if parts and p is not None:
            new_here, k = region(p, parts, reach)
            m |= new_here
        masks.append(m), heads.append(k & ~fixed)
    # Lücken (Person in einzelnen Bildern nicht gefunden) füllt der Bereich davor und danach
    for i, p in enumerate(people):
        if parts and p is None:
            before = next((masks[k] for k in range(i - 1, -1, -1) if people[k] is not None), None)
            after = next((masks[k] for k in range(i + 1, n) if people[k] is not None), None)
            for m in (before, after):
                if m is not None:
                    masks[i] = masks[i] | m
    redo = groups(np.stack(masks), np.stack(heads))
    # Rot: was neu gerechnet wird (liest der Knoten). Grün: wo im selben Bild das Neue ist, Blau: was von der Person stehen bleibt
    clips.write_video([np.stack([m, t, k], axis=2).astype(np.uint8) * 255 for m, t, k in zip(redo, masks, heads)], fps, redo_out,
                      lossless=True)
    # Das erste Bild: Original, darin nur das Neue. Der unveränderte Kopf bleibt auch hier der echte
    mask = Image.fromarray((masks[0] * 255).astype(np.uint8)).resize(orig.size, Image.BILINEAR)
    align.lay_in(lined, orig, mask).save(start_out)
    return {"keep": True, "parts": sorted(parts), "reach": {k: round(getattr(reach, k), 2) for k in ("hem", "waist", "out")} if reach else {},
            "share": round(float(_cells(redo, 4).mean()), 3), **info}


# ----------------------------------------------------------------------------- Einsetzen

def tone_shift(old: np.ndarray, new: np.ndarray, free: np.ndarray, near: np.ndarray, small: tuple[int, int]) -> np.ndarray:
    """Weicher Farbversatz des neuen Clips, gemessen in den festgehaltenen Feldern gleich neben dem Bereich (dort zeigen beide dasselbe)
    und nach innen fortgesetzt. Ohne ihn stand der Bereich im hellen Himmel als blasses Rechteck da (gemessen: 5 von 255 dunkler)."""
    d = cv2.resize(old.astype(np.float32), small, interpolation=cv2.INTER_AREA) - cv2.resize(new.astype(np.float32), small, interpolation=cv2.INTER_AREA)
    w = (near & ~free).astype(np.float32)
    w = w * (np.abs(d).max(axis=2) < 24)      # was sich dort wirklich unterscheidet (feine Kanten), zählt nicht
    out, total = np.zeros_like(d), np.zeros(d.shape[:2], np.float32)
    for sigma, k in ((2.0, 1.0), (6.0, 1e-2), (20.0, 1e-4), (80.0, 1e-6)):     # nah am Rand zählt der Rand, weiter innen das Mittel
        a = cv2.GaussianBlur(w, (0, 0), sigma, borderType=cv2.BORDER_REFLECT)
        out += k * cv2.GaussianBlur(d * w[..., None], (0, 0), sigma, borderType=cv2.BORDER_REFLECT)
        total += k * a
    return out / np.maximum(total, 1e-12)[..., None]


def cmd_lay(video: str, new: str, redo: str, out: str, audio: str | None) -> dict:
    """Der neue Clip dort, wo gerechnet wurde; der Saum liegt außerhalb davon, dort zeigen beide dasselbe."""
    frames, fps = clips.read_frames(video)
    fresh, _ = clips.read_frames(new)
    marks, _ = clips.read_frames(redo)
    n = min(len(frames), len(fresh), len(marks))
    height, width = frames[0].shape[:2]
    wide, now = (_cells(np.stack([k[..., c] > 127 for k in marks[:n]]), 4) for c in (0, 1))
    # Wo die Person ist, ganz das Neue. Ein Feld, das sie verlassen hat, blendet in den acht Bildern danach zum Original zurück,
    # eines, das sie gleich betritt, ebenso vorher: Sonst springt dort der neu gemalte Hintergrund
    a = now.astype(np.float32)
    for i in range(1, n):
        a[i] = np.maximum(a[i], a[i - 1] - 1 / STEP)
    for i in range(n - 2, -1, -1):
        a[i] = np.maximum(a[i], a[i + 1] - 1 / STEP)
    a *= wide
    # Kopf und Hose liegen am Rand mit in den gerechneten Feldern: Dort gilt trotzdem das Original, Bild für Bild
    stay = [cv2.GaussianBlur(cv2.resize(k[..., 2], (width, height), interpolation=cv2.INTER_LINEAR).astype(np.float32) / 255, (0, 0),
                             width / 480) for k in marks[:n]]
    seam = max(4, round(width / 110))
    round_ = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * seam + 1,) * 2)
    sized = [g if g.shape[:2] == (height, width) else cv2.resize(g, (width, height), interpolation=cv2.INTER_AREA) for g in fresh[:n]]
    small = marks[0].shape[1], marks[0].shape[0]
    by = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * max(3, small[0] // 24) + 1,) * 2)
    shift = [tone_shift(frames[i], sized[i], wide[i], cv2.dilate(wide[i].astype(np.uint8), by) > 0, small) for i in range(n)]
    shift = [np.mean(shift[max(0, i - 3):i + 4], axis=0) for i in range(n)]      # ruhig über die Zeit
    outs = []
    for i in range(n):
        # Der weiche Saum liegt außerhalb der gerechneten Felder: Dort zeigen beide Clips dasselbe
        k = cv2.dilate(cv2.resize(a[i], (width, height), interpolation=cv2.INTER_NEAREST), round_)
        k = (cv2.GaussianBlur(k, (0, 0), seam / 2.2) * (1 - stay[i]))[..., None]
        g = sized[i] + cv2.resize(shift[i], (width, height), interpolation=cv2.INTER_LINEAR)
        outs.append(np.clip(k * g + (1 - k) * frames[i] + 0.5, 0, 255).astype(np.uint8))
    clips.write_video(outs, fps, out, lossless=False, audio_from=audio)
    return {"frames": n, "fps": fps, "width": width, "height": height, "share": round(float(now.mean()), 3)}


def cmd_camera(video: str) -> dict:
    """Steht die Kamera? Feste Punkte aus dem ersten Bild in acht Stichproben wiedergefunden (die Person fällt als Ausreißer weg);
    `move` ist die größte Verschiebung einer Bildecke in Anteilen der Breite. Ohne genug Punkte bleibt `still` offen (null)."""
    src, _ = clips.read_frames(video)
    size = (640, max(2, round(640 * src[0].shape[0] / src[0].shape[1])))
    small = lambda f: cv2.cvtColor(cv2.resize(f, size, interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY)
    first = small(src[0])
    pts = cv2.goodFeaturesToTrack(first, 800, 0.01, 6)
    if pts is None or len(pts) < 40 or len(src) < 2:
        return {"still": None, "move": None}
    # Vor einer leeren Wand hat nur die Person Punkte: Ohne welche am Bildrand sagt ihre Bewegung nichts über die Kamera
    x, y = pts[:, 0, 0] / size[0], pts[:, 0, 1] / size[1]
    around = int(((x < 0.15) | (x > 0.85) | (y < 0.12)).sum())
    corners, most = np.float32([[[0, 0]], [[size[0], 0]], [[0, size[1]]], [[size[0], size[1]]]]), 0.0
    for i in sorted({round(x) for x in np.linspace(0, len(src) - 1, 9)[1:]}):
        now, found, _ = cv2.calcOpticalFlowPyrLK(first, small(src[i]), pts, None, winSize=(31, 31), maxLevel=4)
        good = found.ravel() == 1
        m, same = cv2.estimateAffinePartial2D(pts[good], now[good], ransacReprojThreshold=1.5) if good.sum() >= 30 else (None, None)
        # bei ruhiger Kamera blieben 27 bis 39 % der Punkte liegen (Schnee vor dem Fenster und die Person bewegen sich), bei Fahrten 1 bis 10 %
        if m is None or same.sum() < max(20, 0.15 * len(pts)):
            return {"still": False if around >= 20 else None, "move": None}
        most = max(most, float(np.linalg.norm(cv2.transform(corners, m) - corners, axis=2).max()))
    return {"still": most < STAND * size[0], "move": round(most / size[0], 4)}


def main(argv: list[str]) -> None:
    import argparse
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("area")
    for name in ("video", "pose", "edited"):
        a.add_argument(name)
    a.add_argument("width", type=int), a.add_argument("height", type=int)
    a.add_argument("redo"), a.add_argument("start"), a.add_argument("--text", default="")
    b = sub.add_parser("lay")
    for name in ("video", "new", "redo", "out", "audio"):
        b.add_argument(name)
    sub.add_parser("camera").add_argument("video")
    x = ap.parse_args(argv)
    if x.cmd == "area":
        res = cmd_area(x.video, x.pose, x.edited, x.width, x.height, x.redo, x.start, x.text)
    elif x.cmd == "camera":
        res = cmd_camera(x.video)
    else:
        res = cmd_lay(x.video, x.new, x.redo, x.out, None if x.audio == "-" else x.audio)
    print(json.dumps(res))


if __name__ == "__main__":
    main(sys.argv[1:])
