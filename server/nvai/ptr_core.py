"""Product Text Restore, core (copy of ComfyUI-and-side-Projects/Product Text Restore/ComfyUI-ProductTextRestore/
ptr_core.py, MIT: change it there and copy it here; runs in the ComfyUI venv through ptr_tools.py).
Follow a printed product surface through a clip and put the real print from a reference
image back onto it, with the clip's own lighting. numpy + OpenCV only (no ComfyUI imports), so it can be tested alone.

Coordinates: a homography H maps reference pixels (x, y, 1) to frame pixels. Images are float32 RGB in 0..1.
"""
import math
import os
import threading
from concurrent.futures import ThreadPoolExecutor, wait

import cv2
import numpy as np


# ------------------------------------------------------------------------------------------------ small helpers
def _u8(img):
    return np.clip(img * 255.0 + 0.5, 0, 255).astype(np.uint8)


def _gray(img):
    return cv2.cvtColor(np.ascontiguousarray(img, dtype=np.float32), cv2.COLOR_RGB2GRAY)


def _blur(img, sigma):
    """Gaussian blur; large radii are computed on a smaller copy (same result for smooth light, much faster)."""
    if sigma <= 0.3:
        return img
    if sigma < 6:
        return cv2.GaussianBlur(img, (0, 0), sigma)
    f = sigma / 3.0
    h, w = img.shape[:2]
    small = cv2.resize(img, (max(1, round(w / f)), max(1, round(h / f))), interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(small, (0, 0), 3.0)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)


def _masked_blur(img, mask, sigma):
    """Blur that only averages pixels inside the mask, so the background does not bleed into the edge."""
    m = mask.astype(np.float32)
    if img.ndim == 3:
        return _blur(img * m[..., None], sigma) / np.maximum(_blur(m, sigma), 1e-4)[..., None]
    return _blur(img * m, sigma) / np.maximum(_blur(m, sigma), 1e-4)


def _project(H, pts):
    return cv2.perspectiveTransform(np.asarray(pts, np.float64).reshape(-1, 1, 2), H).reshape(-1, 2)


def _norm(H):
    return H / H[2, 2]


# ------------------------------------------------------------------------------------------------ the reference
def product_mask(ref, tol=0.09):
    """Where the product is in a packshot on a plain background: everything that differs from the border colour (the
    largest connected part, holes filled). The whole image when there is no plain border (a flat label scan)."""
    h, w = ref.shape[:2]
    lab = cv2.cvtColor(np.ascontiguousarray(ref, np.float32), cv2.COLOR_RGB2Lab)
    border = np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])
    bg = np.median(border, axis=0)
    wgt = np.float32([0.35, 1.0, 1.0])       # brightness counts less: a grey shadow on the table is not the product
    if np.median(np.linalg.norm((border - bg) * wgt, axis=1)) > 4.0:
        return np.ones((h, w), np.float32)
    far = np.linalg.norm((lab - bg) * wgt, axis=2)
    k = max(3, round(0.006 * max(h, w))) | 1

    def largest(limit):
        m = cv2.morphologyEx((far > limit).astype(np.uint8), cv2.MORPH_OPEN, np.ones((k, k), np.uint8))
        n, parts, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
        if n <= 1:
            return np.zeros((h, w), np.uint8), 0.0
        m = (parts == 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))).astype(np.uint8)
        ff = cv2.copyMakeBorder(m, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0)
        cv2.floodFill(ff, None, (0, 0), 2)
        m[ff[1:-1, 1:-1] == 0] = 1          # holes inside the product
        return m, float(np.concatenate([m[0], m[-1], m[:, 0], m[:, -1]]).mean())
    m, at_edge = largest(tol * 100.0)
    # A light product on a light background: only its dark parts stand out as clearly (of a cream tin on grey the red
    # lid alone was taken for the product, and nothing was found in the clip). A lower limit counts where it finds a
    # much larger product that does not run out into the background.
    for lower in (0.78, 0.6):
        m2, edge2 = largest(tol * 100.0 * lower)
        if m2.sum() > 1.3 * m.sum() and edge2 <= at_edge + 0.02 and m2.mean() < 0.9:
            m, at_edge = m2, edge2
    # White on white: the product cannot be seen, its print can. Then the print as a whole is what to look for, not its
    # largest letter: the hull around everything that stands out (specks aside), with room for the inset of render().
    c = max(3, round(0.02 * max(h, w))) | 1
    near = cv2.morphologyEx((far > tol * 100.0).astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    joined = cv2.morphologyEx(near, cv2.MORPH_CLOSE, np.ones((c, c), np.uint8))
    n, parts = cv2.connectedComponents(joined, connectivity=8)
    much = np.bincount(parts[near > 0], minlength=n).astype(np.float64)
    much[0] = 0.0
    ys, xs = np.nonzero((much >= 0.02 * max(much.sum(), 1.0))[parts] & (near > 0))
    if len(xs) > 200:
        hull = np.zeros((h, w), np.uint8)
        cv2.fillConvexPoly(hull, cv2.convexHull(np.stack([xs, ys], 1).astype(np.int32)), 1)
        hull = _grow(hull, 0.1 * math.sqrt(float(hull.sum()))).astype(np.uint8)
        if hull.sum() > 3.0 * m.sum() and hull.mean() < 0.9 and at_edge < 0.02:
            m = hull
    if not m.any() or m.mean() > 0.97:
        return np.ones((h, w), np.float32)
    return m.astype(np.float32)


def usable_mask(mask, shape):
    """A MASK input that really marks something (LoadImage gives 64 x 64 zeros for an image without alpha)."""
    if mask is None:
        return None
    m = np.asarray(mask, np.float32)
    if m.ndim == 3:
        m = m[0]
    if m.max() <= 0.01:
        return None
    if m.shape != shape:
        m = cv2.resize(m, (shape[1], shape[0]), interpolation=cv2.INTER_LINEAR)
    return (m > 0.5).astype(np.float32)


def _bbox_quad(mask):
    ys, xs = np.nonzero(mask > 0.5)
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    return np.float32([[x0, y0], [x1, y0], [x1, y1], [x0, y1]])


class Reference:
    """The reference print at several sizes (for alignment) with SIFT features (for finding it)."""

    def __init__(self, ref, track_mask):
        self.img = np.ascontiguousarray(ref, np.float32)
        self.mask = track_mask
        self.h, self.w = ref.shape[:2]
        self.quad = _bbox_quad(track_mask)
        self.area = float(track_mask.sum())
        self.gray = _gray(self.img)
        self._levels, self._kept = {}, {}
        # SIFT features at three sizes: the fine ones find a clean print, the coarse ones (box, picture, colour blocks)
        # still find it when the letters have melted
        self.sift = []
        for side in (1400, 600, 300):
            s = min(1.0, side / max(self.h, self.w))
            if any(abs(s - o[0]) < 1e-6 for o in self.sift):
                continue
            g = cv2.resize(_u8(self.gray), (round(self.w * s), round(self.h * s)), interpolation=cv2.INTER_AREA)
            m = cv2.resize(_u8(track_mask), (g.shape[1], g.shape[0]), interpolation=cv2.INTER_NEAREST)
            kp, desc = cv2.SIFT_create(nfeatures=6000, contrastThreshold=0.02).detectAndCompute(g, m)
            if desc is not None and len(kp) >= 8:
                self.sift.append((s, kp, desc))

    def level(self, scale):
        """Grey and colour print and inner mask at `scale` (quantized, cached) for ECC."""
        q = float(min(1.0, max(0.03, 2 ** (round(math.log2(scale) * 4) / 4))))
        if q not in self._levels:
            size = (max(8, round(self.w * q)), max(8, round(self.h * q)))
            g = cv2.resize(self.gray, size, interpolation=cv2.INTER_AREA)
            c = cv2.resize(self.img, size, interpolation=cv2.INTER_AREA)
            m = cv2.resize(self.mask, size, interpolation=cv2.INTER_AREA)
            k = max(1, round(0.02 * math.sqrt(self.area) * q))    # stay off the edge: the background differs there
            m = cv2.erode((m > 0.5).astype(np.uint8), np.ones((2 * k + 1, 2 * k + 1), np.uint8))
            self._levels[q] = (q, g, c, m)
        return self._levels[q]

    def kept(self, key, make):
        """What every look at a pose needs again of the reference itself (its blurred copies): made once."""
        have = self._kept.get(key)
        if have is None:
            if len(self._kept) > 160:
                self._kept.clear()
            have = self._kept[key] = make()
        return have

    def lab(self, q, sigma):
        return self.kept(("lab", q, round(sigma, 2)), lambda: cv2.cvtColor(
            cv2.GaussianBlur(self._levels[q][2], (0, 0), sigma), cv2.COLOR_RGB2Lab))

    def band(self, q, s1, s2, extra):
        return self.kept(("band", q, round(s1, 2), round(s2, 2), extra),
                         lambda: _dog(self._levels[q][1], s1, s2, extra))


def _dog(img, s1, s2, extra=0.0):
    return cv2.GaussianBlur(img, (0, 0), math.hypot(s1, extra)) - cv2.GaussianBlur(img, (0, 0), math.hypot(s2, extra))


# ------------------------------------------------------------------------------------------------ finding and following
def plausible(H, ref, frame_shape):
    if H is None or not np.all(np.isfinite(H)):
        return False
    q = _project(H, ref.quad).astype(np.float32)
    if not np.all(np.isfinite(q)) or np.abs(q).max() > 1e5:
        return False
    fh, fw = frame_shape[:2]
    area = cv2.contourArea(q, oriented=True)
    if area <= 0.0005 * fw * fh or area > 6.0 * fw * fh:      # tiny, huge or mirrored
        return False
    if not cv2.isContourConvex(q.reshape(-1, 1, 2)):
        return False
    sides = [np.linalg.norm(q[i] - q[(i + 1) % 4]) for i in range(4)]
    return min(sides) >= 4 and max(sides) / min(sides) < 15


def _features(frame_gray_u8, search_mask, f):
    """SIFT features of a frame at `f` of its size: (points in pixels of the frame, descriptors), or None."""
    fh, fw = frame_gray_u8.shape[:2]
    fg = frame_gray_u8 if f == 1.0 else cv2.resize(frame_gray_u8, (round(fw * f), round(fh * f)),
                                                   interpolation=cv2.INTER_AREA)
    sm = None if search_mask is None else cv2.resize(search_mask, (fg.shape[1], fg.shape[0]),
                                                     interpolation=cv2.INTER_NEAREST)
    kp, desc = cv2.SIFT_create(nfeatures=8000, contrastThreshold=0.02).detectAndCompute(fg, sm)
    if desc is None or len(kp) < 8:
        return None
    return np.float32([k.pt for k in kp]) / f, desc.astype(np.uint8)       # whole numbers: a quarter of the memory


def detect(ref, frame_gray_u8, search_mask=None, ratio=0.8, enough=40, features=None):
    """Find the reference in a frame with SIFT + RANSAC, from fine to coarse (full, half and a third of the frame size
    against the reference at three sizes). Returns the plausible candidates [(inliers, H)], best first. features: a
    function f -> the frame's features at that size, when they are kept for more than one reference."""
    found = []
    matcher = cv2.BFMatcher(cv2.NORM_L2)
    fh, fw = frame_gray_u8.shape[:2]
    for f in (1.0, 0.5, 0.33):
        have = features(f) if features else _features(frame_gray_u8, search_mask, f)
        if have is None:
            continue
        pts, desc = have[0], have[1].astype(np.float32)
        for s, rkp, rdesc in ref.sift:
            pairs = matcher.knnMatch(rdesc, desc, k=2)
            good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < ratio * p[1].distance]
            if len(good) < 8:
                continue
            src = np.float32([rkp[g.queryIdx].pt for g in good]) / s
            dst = pts[[g.trainIdx for g in good]]
            H, inl = cv2.findHomography(src, dst, cv2.RANSAC, 4.0, maxIters=5000, confidence=0.999)
            if H is not None and plausible(_norm(H), ref, (fh, fw)):
                found.append((int(inl.sum()), _norm(H)))
        if found and max(c[0] for c in found) >= enough:
            break
    found.sort(key=lambda c: -c[0])
    return found


def _scale_of(H, ref):
    q = _project(H, ref.quad).astype(np.float32)
    return math.sqrt(max(cv2.contourArea(q), 1.0) / max(cv2.contourArea(ref.quad), 1.0))


def _in_front(tpl_rgb, rect_rgb, msk, sigma, threshold=28.0, tpl_lab=None):
    """Mask without what is in front of the print (a hand, a finger): judged by colour at a coarse blur, where melted
    and sharp letters average out to the same thing. Text and edges stay in, they are what the alignment needs."""
    inside = msk > 0
    if inside.sum() < 64:
        return msk
    a = tpl_lab if tpl_lab is not None else cv2.cvtColor(cv2.GaussianBlur(tpl_rgb, (0, 0), sigma), cv2.COLOR_RGB2Lab)
    b = cv2.cvtColor(cv2.GaussianBlur(rect_rgb, (0, 0), sigma), cv2.COLOR_RGB2Lab)
    d = b - a
    d -= np.median(d[inside], axis=0)              # the clip's light and colour cast is not "in front"
    de = np.sqrt((0.4 * d[..., 0]) ** 2 + d[..., 1] ** 2 + d[..., 2] ** 2)
    front = cv2.dilate((de > threshold).astype(np.uint8), np.ones((5, 5), np.uint8))
    m = (inside & (front == 0)).astype(np.uint8)
    return m if m.sum() >= 0.3 * inside.sum() else msk


def _band_energy(img, msk):
    b = cv2.GaussianBlur(img, (0, 0), 0.7) - cv2.GaussianBlur(img, (0, 0), 2.5)
    return float((b[msk > 0] ** 2).mean()) if msk.any() else 0.0


def _ecc(t_b, r_b, m, motion, W, crit):
    try:
        cc, W = cv2.findTransformECC(t_b, r_b, W, motion, crit, m, 3)
        return float(cc), (W if W.shape[0] == 3 else np.vstack([W, [0, 0, 1]]).astype(np.float32))
    except cv2.error:
        return None, None


def quad_ok(H, ref, H_start=None, max_dev=None):
    """Shape check: corner angles 50-130 degrees; with H_start, the corners moved at most max_dev x size."""
    q = _project(H, ref.quad)
    for i in range(4):
        a, b = q[i - 1] - q[i], q[(i + 1) % 4] - q[i]
        cos = float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))
        if abs(cos) > 0.643:                       # 50-130 degrees
            return False
    if H_start is not None and max_dev:
        q0 = _project(H_start, ref.quad)
        size = math.sqrt(max(cv2.contourArea(q0.astype(np.float32)), 1.0))
        if np.abs(q - q0).max() > max_dev * size:
            return False
    return True


def verify(ref, frame_rgb, H, max_px=60000):
    """How well the print's layout (text blocks, lines) sits at H: correlation of band-passed pictures inside the
    print, the reference blurred as much as the clip is soft. Independent of ECC's own score (which stays high on
    very blurred pictures even when the fit is wrong). About 0.3 and more = found."""
    s = min(1.0, _scale_of(H, ref), math.sqrt(max_px / max(ref.area, 1.0)))
    q, tpl, tpl_rgb, msk = ref.level(s)
    if msk.sum() < 64:
        return 0.0
    M = H @ np.linalg.inv(np.diag([q, q, 1.0]))
    rect = cv2.warpPerspective(frame_rgb, M, (tpl.shape[1], tpl.shape[0]),
                               flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
    rg = _gray(rect)
    size = math.sqrt(float(msk.sum()))
    front = max(2.0, 0.012 * size)
    m = _in_front(tpl_rgb, rect, msk, front, tpl_lab=ref.lab(q, front)) > 0
    s1, s2 = max(0.8, 0.008 * size), max(2.5, 0.035 * size)
    b = _dog(rg, s1, s2)[m]
    e_r = float((b ** 2).mean())
    b = b - b.mean()
    b_b, best = float((b * b).sum()), -1.0
    for extra in (0.0, 1.5, 3.0, 5.0):
        a = ref.band(q, s1, s2, extra)[m]
        e_t = float((a ** 2).mean())
        a = a - a.mean()
        best = max(best, float((a * b).sum() / (math.sqrt(float((a * a).sum()) * b_b) + 1e-9)))
        if e_t <= 1.5 * e_r:
            break
    return best


# A weak fit has to be backed by print, not just by a surface whose few soft folds happen to line up with the layout:
# in a montage a plain white bathrobe reached a layout fit of 0.35-0.39 with only 1.1-1.7 times the fine detail of the
# print blurred 5 px more; real print had 8 to 170 times. A heavily melted print can have as little as 2.1-2.8 (fit
# 0.59-0.72), so only fits below PRESENT_FIT are checked. The second look (the product as the clip draws it, as soft
# as the clip) checks every find: skin and cloth of the right colour fitted up to 0.76 but had 1.8 to 9 against it, the
# real bottles 60 to 128.
PRESENT_MIN = 3.0
PRESENT_CLIP = 15.0                            # with the product as the clip draws it (as soft as the clip)
PRESENT_FIT = 0.5


# The second look searches with the product as this clip draws it, so the colour must match too: in an H3 montage the
# bottle's label differed from it by 0.8 in a/b, a wall that the search fitted by 16.8-17.5, a cheek by 29.8 (lightness
# is left out: it changes from shot to shot).
CHROMA_MAX = 10.0


def _chroma(img, H, ref, px=40000):
    """Median a/b (Lab) of the print area of `img` seen through pose H (reference -> img), or of the reference itself
    with H None."""
    s = min(1.0, math.sqrt(px / max(ref.area, 1.0)))
    S = np.diag([s, s, 1.0])
    size = (max(8, round(ref.w * s)), max(8, round(ref.h * s)))
    m = cv2.warpPerspective(ref.mask.astype(np.float32), S, size, flags=cv2.INTER_AREA) > 0.5
    m = cv2.erode(m.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    if H is None:
        rect = cv2.resize(ref.img, size, interpolation=cv2.INTER_AREA)
    else:
        rect = cv2.warpPerspective(img, S @ np.linalg.inv(H), size, flags=cv2.INTER_AREA,
                                   borderMode=cv2.BORDER_REPLICATE)
    if m.sum() < 20:
        return None
    lab = cv2.cvtColor(np.clip(rect, 0, 1).astype(np.float32), cv2.COLOR_RGB2LAB)[m]
    return np.median(lab[:, 1:], axis=0)


def _ground(ref):
    """The label's own colour (median a/b) and about 400 points of the reference inside its mask to compare it at."""
    if getattr(ref, "_ground", None) is None:
        s = min(1.0, math.sqrt(40000 / max(ref.area, 1.0)))
        m = cv2.warpPerspective(ref.mask.astype(np.float32), np.diag([s, s, 1.0]),
                                (max(8, round(ref.w * s)), max(8, round(ref.h * s))), flags=cv2.INTER_AREA) > 0.5
        y, x = np.nonzero(cv2.erode(m.astype(np.uint8), np.ones((5, 5), np.uint8)))
        step = max(1, len(x) // 400)
        pts = np.float32(np.stack([x[::step], y[::step]], 1) / s).reshape(-1, 1, 2)
        ref._ground = (_chroma(None, None, ref) if len(x) >= 20 else None, pts)
    return ref._ground


def _colour_ok(ref, frame_rgb, H, room=1.0):
    want, c = _ground(ref)[0], _chroma(frame_rgb, H, ref)
    return want is None or c is None or float(np.hypot(*(c - want))) <= CHROMA_MAX * room


def _colour_pattern(ref, frame_rgb, H, side=160.0):
    """The print's colours (a blue bar, gold letters) at their places inside the label: (correlation of a/b with the
    reference, share of its strength), or None for a print without colours. Independent of how soft the picture is,
    so it proves a print that has hardly any fine detail left: in two montages 0.50 to 1.00 at the right places, at most
    0.30 on hair, skin and cloth whose folds fitted the layout by up to 0.78."""
    s = side / math.sqrt(max(ref.area, 1.0))
    D, size = np.diag([s, s, 1.0]), (max(8, round(ref.w * s)), max(8, round(ref.h * s)))

    def bands(img):
        ab = cv2.cvtColor(np.clip(img, 0, 1).astype(np.float32), cv2.COLOR_RGB2LAB)[..., 1:]
        wide = cv2.GaussianBlur(ab, (0, 0), 18.0)
        return [cv2.GaussianBlur(ab, (0, 0), sg) - wide for sg in (1.5, 3.0, 5.0)]
    have = getattr(ref, "_pattern", None)
    if have is None:
        m = cv2.resize(ref.mask.astype(np.float32), size, interpolation=cv2.INTER_AREA) > 0.5
        m = cv2.erode(m.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        have = ref._pattern = (m, [b[m] - b[m].mean(0) for b in bands(cv2.resize(ref.img, size,
                                                                                  interpolation=cv2.INTER_AREA))])
    m, own = have
    if m.sum() < 200 or math.sqrt(float((own[0] ** 2).sum(1).mean())) < 2.0:
        return None
    best = (-1.0, 0.0)
    there = cv2.warpPerspective(frame_rgb, D @ np.linalg.inv(H), size, flags=cv2.INTER_AREA,
                                borderMode=cv2.BORDER_REPLICATE)
    for a, b in zip(own, bands(there)):
        b = b[m] - b[m].mean(0)
        ab, aa = float((a * b).sum()), float((a * a).sum())
        best = max(best, (ab / math.sqrt(aa * float((b * b).sum()) + 1e-9), ab / max(aa, 1e-9)))
    return best


def print_present(ref, frame_rgb, H, max_px=60000):
    """Fine detail inside the print at H, relative to the reference print blurred 5 px more (same band as verify).
    A flat surface (cloth, a wall, skin) has about as little as that blurred print; real print, even melted, far more."""
    s = min(1.0, _scale_of(H, ref), math.sqrt(max_px / max(ref.area, 1.0)))
    q, tpl, tpl_rgb, msk = ref.level(s)
    if msk.sum() < 64:
        return 0.0
    M = H @ np.linalg.inv(np.diag([q, q, 1.0]))
    rect = cv2.warpPerspective(frame_rgb, M, (tpl.shape[1], tpl.shape[0]),
                               flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
    size = math.sqrt(float(msk.sum()))
    front = max(2.0, 0.012 * size)
    m = _in_front(tpl_rgb, rect, msk, front, tpl_lab=ref.lab(q, front)) > 0
    if m.sum() < 64:
        return 0.0
    s1, s2 = max(0.8, 0.008 * size), max(2.5, 0.035 * size)
    e_r = float((_dog(_gray(rect), s1, s2)[m] ** 2).mean())
    e_t = float((ref.band(q, s1, s2, 5.0)[m] ** 2).mean())
    return e_r / max(e_t, 1e-12)


def refine_layout(ref, frame_rgb, H, evals=90, start=(0.03, 0.03, 3.0, 0.04, 0.03, 0.03), value=None):
    """When ECC cannot work (very soft pictures): pattern search over shift, angle, size, then aspect and shear,
    maximizing verify() directly (or value(H)). Returns (H, that value)."""
    value = value or (lambda Hx: verify(ref, frame_rgb, Hx))
    q = _project(H, ref.quad)
    c = q.mean(0)
    size = math.sqrt(max(cv2.contourArea(q.astype(np.float32)), 1.0))

    def make(p):
        dx, dy, ang, ls, la, sh = p
        a = math.radians(ang)
        s, ax = math.exp(ls), math.exp(la)
        R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
        A = R @ np.diag([s * ax, s / ax]) @ np.array([[1.0, sh], [0.0, 1.0]])
        M = np.eye(3)
        M[:2, :2] = A
        T1 = np.array([[1, 0, -c[0]], [0, 1, -c[1]], [0, 0, 1]], np.float64)
        T2 = np.array([[1, 0, c[0] + dx * size], [0, 1, c[1] + dy * size], [0, 0, 1]], np.float64)
        return _norm(T2 @ M @ T1 @ H)

    best_p = np.zeros(6)
    best_v = value(H)
    steps = np.array(start, np.float64)
    n = 0
    for active in ((0, 1, 2, 3), (0, 1, 2, 3, 4, 5)):
        st = steps.copy()
        while n < evals and st[list(active)].max() > 1e-3 * max(1.0, st.max()):
            moved = False
            for k in active:
                for sgn in (1, -1):
                    p = best_p.copy()
                    p[k] += sgn * st[k]
                    Hn = make(p)
                    if not (plausible(Hn, ref, frame_rgb.shape) and quad_ok(Hn, ref)):
                        continue
                    v = value(Hn)
                    n += 1
                    if v > best_v + 1e-4:
                        best_v, best_p, moved = v, p, True
                        break
                if moved:
                    break
            if not moved:
                st[list(active)] *= 0.5
                if st[2] < 0.2:
                    break
    return make(best_p), best_v


def ecc_refine(ref, frame_rgb, H, levels=(0.5, 1.0), blur=(2.0, 1.2), iters=30, max_px=80000, eps=2e-4,
               max_dev=None):
    """Align the blurred print: the frame is rectified into reference space with H, ECC finds the rest.
    Blurring makes melted letters and real letters look alike, so the layout (blocks, logo, edges) decides; when the
    clip is softer than the reference, the reference is blurred to match. Per level first affine (stable on soft
    pictures), then the full perspective if it fits at least as well. What is in front of the print (a hand) is left
    out. A level that fails keeps the result of the one before."""
    base = min(1.0, _scale_of(H, ref), math.sqrt(max_px / max(ref.area, 1.0)))
    cc_out = 0.0
    crit = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, iters, eps)
    H_start = H

    def ok(Hx):
        return plausible(Hx, ref, frame_rgb.shape) and quad_ok(Hx, ref, H_start, max_dev)
    for lv, bl in zip(levels, blur):
        q, tpl, tpl_rgb, msk = ref.level(base * lv)
        if msk.sum() < 64:
            continue
        S = np.diag([q, q, 1.0])
        M = H @ np.linalg.inv(S)                    # small reference -> frame
        rect = cv2.warpPerspective(frame_rgb, M, (tpl.shape[1], tpl.shape[0]),
                                   flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
        rg = _gray(rect)
        front = max(2.0, 0.012 * math.sqrt(msk.sum()))
        m = _in_front(tpl_rgb, rect, msk, front, tpl_lab=ref.lab(q, front))
        # as soft as the clip: extra blur on the reference until its fine detail matches the frame's
        e_r, extra = _band_energy(rg, m), 0.0
        for x in (0.0, 1.0, 2.0, 3.5, 5.5):
            if _band_energy(cv2.GaussianBlur(tpl, (0, 0), x) if x else tpl, m) <= 1.5 * e_r:
                extra = x
                break
            extra = x
        t_b = cv2.GaussianBlur(tpl, (0, 0), math.hypot(bl, extra))
        r_b = cv2.GaussianBlur(rg, (0, 0), bl)
        cc_a, Wa = _ecc(t_b, r_b, m, cv2.MOTION_AFFINE, np.eye(2, 3, dtype=np.float32), crit)
        best = None
        if cc_a is not None:
            Ha = _norm(M @ Wa.astype(np.float64) @ S)
            if ok(Ha):
                best = (cc_a, Ha)
            else:
                Wa = None
        cc_h, Wh = _ecc(t_b, r_b, m, cv2.MOTION_HOMOGRAPHY, Wa if Wa is not None else np.eye(3, dtype=np.float32), crit)
        if cc_h is not None:
            Hh = _norm(M @ Wh.astype(np.float64) @ S)
            if ok(Hh) and (best is None or cc_h >= best[0] - 0.005):
                best = (cc_h, Hh)
        if best is not None:
            cc_out, H = best
    return H, float(cc_out)


def _quad_mask(H, ref, shape, shrink=0.1):
    q = _project(H, ref.quad)
    c = q.mean(0)
    q = c + (q - c) * (1 - shrink)
    m = np.zeros(shape[:2], np.uint8)
    cv2.fillConvexPoly(m, np.round(q).astype(np.int32), 1)
    return m


def lk_delta(prev_u8, cur_u8, mask):
    """How the surface moved from one frame to the next (optical flow on corners, forward-backward checked)."""
    pts = cv2.goodFeaturesToTrack(prev_u8, 400, 0.01, 5, mask=mask, blockSize=7)
    if pts is None or len(pts) < 8:
        return None
    lk = dict(winSize=(21, 21), maxLevel=4, criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.01))
    nxt, st, _ = cv2.calcOpticalFlowPyrLK(prev_u8, cur_u8, pts, None, **lk)
    back, st2, _ = cv2.calcOpticalFlowPyrLK(cur_u8, prev_u8, nxt, None, **lk)
    ok = (st.ravel() == 1) & (st2.ravel() == 1) & (np.linalg.norm((back - pts).reshape(-1, 2), axis=1) < 1.0)
    if ok.sum() < 8:
        return None
    Hd, _ = cv2.findHomography(pts[ok], nxt[ok], cv2.RANSAC, 2.0)
    return None if Hd is None else _norm(Hd)


def frame_motion(prev_u8, cur_u8, mask, init=None, max_side=320):
    """How the printed surface moved from one frame to the next, measured on all its pixels (ECC, affine, on the
    clip itself: melted print against the same melted print one frame later, which matches far better than any
    frame against the sharp reference). Returns a 3x3 matrix prev -> cur, or None."""
    ys, xs = np.nonzero(mask)
    if len(xs) < 200:
        return None
    fh, fw = prev_u8.shape[:2]
    pad = int(0.05 * max(xs.max() - xs.min(), ys.max() - ys.min())) + 4
    x0, y0 = max(0, xs.min() - pad), max(0, ys.min() - pad)
    x1, y1 = min(fw, xs.max() + pad + 1), min(fh, ys.max() + pad + 1)
    f = min(1.0, max_side / max(x1 - x0, y1 - y0))
    size = (max(8, round((x1 - x0) * f)), max(8, round((y1 - y0) * f)))

    def prep(img):
        c = cv2.resize(img[y0:y1, x0:x1].astype(np.float32) / 255.0, size, interpolation=cv2.INTER_AREA)
        return cv2.GaussianBlur(c, (0, 0), 1.0)
    p, c = prep(prev_u8), prep(cur_u8)
    m = (cv2.resize(mask[y0:y1, x0:x1].astype(np.float32), size, interpolation=cv2.INTER_AREA) > 0.5).astype(np.uint8)
    S = np.array([[f, 0, -f * x0], [0, f, -f * y0], [0, 0, 1]], np.float64)     # full frame -> small crop
    # start: only the shift (a full motion from a few points can be far off), first on a quarter, then on the crop
    W = np.eye(3)
    if init is not None:
        W[:2, 2] = (S @ init @ np.linalg.inv(S))[:2, 2]
    crit = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 60, 1e-5)
    cc = None
    for k in (4, 1):
        if k > 1:
            sz = (max(8, size[0] // k), max(8, size[1] // k))
            pk, ck = cv2.resize(p, sz, interpolation=cv2.INTER_AREA), cv2.resize(c, sz, interpolation=cv2.INTER_AREA)
            mk = (cv2.resize(m.astype(np.float32), sz, interpolation=cv2.INTER_AREA) > 0.5).astype(np.uint8)
            Kk = np.diag([1.0 / k, 1.0 / k, 1.0])
        else:
            pk, ck, mk, Kk = p, c, m, np.eye(3)
        Wk = (Kk @ W @ np.linalg.inv(Kk))[:2].astype(np.float32)
        cc_k, Wn = _ecc(pk, ck, mk, cv2.MOTION_AFFINE, Wk, crit)
        if Wn is None:
            if k > 1:
                continue
            return None
        W, cc = np.linalg.inv(Kk) @ Wn.astype(np.float64) @ Kk, cc_k
    if cc is None or cc < 0.5:
        return None
    return _norm(np.linalg.inv(S) @ W @ S)


def _band(img):
    """Text blocks and lines, without the slow light and colour of the surface."""
    return cv2.GaussianBlur(img, (0, 0), 0.8) - cv2.GaussianBlur(img, (0, 0), 3.5)


class _Level:
    """One frame at one size, and the reference's print to slide over it."""

    def __init__(self, ref, frame_rgb, side):
        fh, fw = frame_rgb.shape[:2]
        self.f = min(1.0, side / max(fh, fw))
        self.pic = _band(cv2.resize(_gray(frame_rgb), (max(8, round(fw * self.f)), max(8, round(fh * self.f))),
                                    interpolation=cv2.INTER_AREA))
        self.x0, self.y0 = [int(v) for v in ref.quad[0]]
        x1, y1 = [int(v) for v in ref.quad[2]]
        self.crop, self.mask = ref.gray[self.y0:y1, self.x0:x1], ref.mask[self.y0:y1, self.x0:x1]
        self._cut, self._spec = {}, None
        self.ref, self.frame, self._ab = ref, frame_rgb, None

    def right_colour(self, H, room):
        """Could the label at H be the product by its own colour? Like _colour_ok, but at 400 points of the small copy:
        for the hundreds of places of a search."""
        want, pts = _ground(self.ref)
        if want is None:
            return True
        h, w = self.pic.shape
        if self._ab is None:
            small = cv2.resize(self.frame, (w, h), interpolation=cv2.INTER_AREA)
            small = small.astype(np.float32) / (255.0 if small.dtype == np.uint8 else 1.0)
            self._ab = cv2.cvtColor(np.clip(small, 0.0, 1.0), cv2.COLOR_RGB2LAB)[..., 1:]
        x, y = np.rint(cv2.perspectiveTransform(pts, np.diag([self.f, self.f, 1.0]) @ H)[:, 0]).astype(np.int64).T
        ok = (x >= 0) & (y >= 0) & (x < w) & (y < h)
        if 2 * ok.sum() < len(ok):
            return False
        return float(np.hypot(*(np.median(self._ab[y[ok], x[ok]], axis=0) - want))) <= CHROMA_MAX * room

    def _everywhere(self, tr, mr):
        """cv2.matchTemplate(picture, tr, TM_CCOEFF_NORMED, mask=mr) over the whole picture, with the picture's spectra
        computed only once: hundreds of sizes and angles are slid over the same picture."""
        ph, pw = self.pic.shape
        size = (cv2.getOptimalDFTSize(ph), cv2.getOptimalDFTSize(pw))

        def spectrum(a):
            big = np.zeros(size, np.float32)
            big[:a.shape[0], :a.shape[1]] = a
            return cv2.dft(big, nonzeroRows=a.shape[0])
        if self._spec is None:
            mid = self.pic - float(self.pic.mean())
            self._spec = spectrum(mid), spectrum(mid * mid)
        if tr is None:
            return None
        n = float(mr.sum())
        t = (tr - float((tr * mr).sum()) / n) * mr
        T, M = spectrum(t), spectrum(mr)
        h, w = ph - tr.shape[0] + 1, pw - tr.shape[1] + 1
        a, b, c = [cv2.idft(cv2.mulSpectrums(P, Q, 0, conjB=True), flags=cv2.DFT_SCALE | cv2.DFT_REAL_OUTPUT)[:h, :w]
                   for P, Q in ((self._spec[0], T), (self._spec[0], M), (self._spec[1], M))]
        var = c - b * b / n
        return a / np.sqrt(np.maximum(var, 1e-9) * max(float((t * t).sum()), 1e-9)) * (var > 1e-6 * max(var.max(), 1e-9))

    def slide(self, frac, asp, ang, peaks=1, near=None, least=24):
        """The print at `frac` of the picture's longer side, its width times `asp`, turned by `ang` degrees:
        [(score, H, (x, y) of its middle in the picture)], the best `peaks` places. near: (x, y, radius) to look."""
        ch, cw = self.crop.shape
        s = frac * max(self.pic.shape) / math.hypot(cw, ch)
        tw, th = max(8, round(cw * s * asp)), max(8, round(ch * s))    # asp < 1: a bottle turned a little
        if math.hypot(tw, th) < least:              # too few pixels to say anything
            return []
        if (tw, th) not in self._cut:
            self._cut[(tw, th)] = (_band(cv2.resize(self.crop, (tw, th), interpolation=cv2.INTER_AREA)),
                                   cv2.resize(self.mask, (tw, th), interpolation=cv2.INTER_AREA))
        t0, m0 = self._cut[(tw, th)]
        R = cv2.getRotationMatrix2D((tw / 2, th / 2), ang, 1.0)
        c, si = abs(R[0, 0]), abs(R[0, 1])
        W2, H2 = int(th * si + tw * c) + 2, int(th * c + tw * si) + 2
        R[0, 2] += W2 / 2 - tw / 2
        R[1, 2] += H2 / 2 - th / 2
        ox, oy, pic = 0, 0, self.pic
        if near is not None:
            ox, oy = max(0, int(near[0] - W2 / 2 - near[2])), max(0, int(near[1] - H2 / 2 - near[2]))
            pic = pic[oy:int(near[1] + H2 / 2 + near[2]) + 2, ox:int(near[0] + W2 / 2 + near[2]) + 2]
        if W2 >= pic.shape[1] or H2 >= pic.shape[0]:
            return []
        tr = cv2.warpAffine(t0, R, (W2, H2), flags=cv2.INTER_LINEAR)
        mr = (cv2.warpAffine(m0, R, (W2, H2), flags=cv2.INTER_LINEAR) > 0.5).astype(np.float32)
        if mr.sum() < 30:
            return []
        try:
            res = self._everywhere(tr, mr) if near is None else cv2.matchTemplate(pic, tr, cv2.TM_CCOEFF_NORMED, mask=mr)
        except cv2.error:
            return []
        res = np.nan_to_num(res, nan=-1.0, posinf=-1.0, neginf=-1.0)
        A = np.array([[1, 0, -self.x0], [0, 1, -self.y0], [0, 0, 1]], np.float64)
        F = np.diag([1 / self.f, 1 / self.f, 1.0]) @ np.eye(3)
        turn = np.vstack([R, [0, 0, 1]]) @ np.diag([tw / cw, th / ch, 1.0]) @ A
        out = []
        for _ in range(peaks):
            _, mx, _, (lx, ly) = cv2.minMaxLoc(res)
            if mx <= 0.0:
                break
            T = np.array([[1, 0, lx + ox], [0, 1, ly + oy], [0, 0, 1]], np.float64)
            out.append((float(mx), _norm(F @ T @ turn), (lx + ox + W2 / 2, ly + oy + H2 / 2)))
            r = max(2, int(0.35 * min(W2, H2)))
            res[max(0, ly - r):ly + r + 1, max(0, lx - r):lx + r + 1] = -1.0
        return out


def _one_per_place(found, ref, most=None):
    """Neighbouring sizes and angles find the same spot: only the best one of each place. found: (score, H, ...)."""
    kept, places = [], []
    for c in sorted(found, key=lambda c: -c[0]):
        q = _project(c[1], ref.quad)
        m, r = q.mean(0), 0.35 * math.sqrt(max(cv2.contourArea(q.astype(np.float32)), 1.0))
        if all(np.linalg.norm(m - m2) > max(r, r2) for m2, r2 in places):
            kept.append(c)
            places.append((m, r))
            if most and len(kept) >= most:
                break
    return kept


def _in_turn(f, xs):
    return [f(x) for x in xs]


def _coarse_level(ref, frame_rgb, side, fracs, step, aspects=(1.0,), twice=False, room=None, each=_in_turn):
    """All sizes, widths and angles over the frame at `side` pixels. twice: first on a smaller copy with several places
    each, then only around the best 60 places at full size. Smaller by half at most, and never so small that the
    label's diagonal falls below 42 px: seven labels of 78 to 137 px in a frame of 1932 px came 1st to 3rd of about 100
    places that way, at 30 px four of them came 10th or later. room: leaves out what has another colour. each: maps a
    function over a list, several at a time."""
    level = _Level(ref, frame_rgb, side)
    tries = [(fr_, as_, an_) for fr_ in fracs for as_ in aspects for an_ in np.arange(-60.0, 60.1, step)]
    if not twice:
        level._everywhere(None, None)              # the picture's spectra first, once for all
        found = [c + ((),) for cs in each(lambda tr: level.slide(*tr), tries) for c in cs]
        return [(sc, H) for sc, H, *_ in _one_per_place(found, ref)]
    firsts = {fr_: _Level(ref, frame_rgb, min(side, max(side / 2, 42.0 / fr_))) for fr_ in fracs}
    for first in firsts.values():
        first._everywhere(None, None)
        first.right_colour(np.eye(3), 1.0)

    def places(tr):
        first = firsts[tr[0]]
        return [c + (tr, level.f / first.f) for c in first.slide(*tr, peaks=3, least=16)
                if room is None or first.right_colour(c[1], room)]

    def closer(place):
        _, _, (x, y), (fr_, as_, an_), up = place
        return [c for ds in (0.93, 1.0, 1.07) for da in (-step / 2, 0.0, step / 2)
                for c in level.slide(fr_ * ds, as_, an_ + da, near=(x * up, y * up, 5.0 * up))]
    found = [c for cs in each(places, tries) for c in cs]
    fine = [c for cs in each(closer, _one_per_place(found, ref, 60)) for c in cs]
    return [(sc, H) for sc, H, *_ in _one_per_place(fine, ref)]


# Picture side for the search, sizes of the print (its diagonal as a share of the longer side), steps in degrees, widths,
# in two steps? Big products first. The last level (a bottle of 57 px in a 1932 px frame) only with the product as
# the clip draws it: the sharp reference finds hair and walls there. Sizes 12 % apart: 26 % apart, a size in between
# lost a fifth of its score and came 50th.
_SEARCH = ((220.0, np.geomspace(0.25, 1.3, 12), 5.0, (1.0,), False),
           (440.0, np.geomspace(0.125, 0.25, 7)[:-1], 7.5, (1.0, 0.75), False),
           (880.0, np.geomspace(0.05, 0.125, 9)[:-1], 7.5, (1.0, 0.75), True),
           (1760.0, np.geomspace(0.03, 0.05, 5)[:-1], 7.5, (1.0, 0.75), True))


def coarse_search(ref, frame_rgb, keep=4, tiny=False, sizes=None, room=None, each=_in_turn):
    """When SIFT finds nothing (print melted, the frame blurred): slide the blurred print over a small copy of the
    frame at many sizes and angles (normalized correlation), small products on a larger copy. sizes: the label's
    smallest and largest size in pixels (known from a search box). room: only places of the product's own colour. Yields
    (side, [(score, H)]) from big to small products, the best `keep` places each (the scores of different sides are not
    comparable)."""
    x0, y0, x1, y1 = [float(v) for v in (*ref.quad[0], *ref.quad[2])]
    per = math.sqrt((x1 - x0) * (y1 - y0)) / math.hypot(x1 - x0, y1 - y0) * max(frame_rgb.shape[:2])
    for side, fracs, step, aspects, twice in _SEARCH[:4 if tiny else 3]:
        if sizes is not None:
            fracs = [f for f in fracs if 0.8 * sizes[0] <= f * per <= 1.2 * sizes[1]]
        if len(fracs):
            yield side, _coarse_level(ref, frame_rgb, side, fracs, step, aspects, twice, room, each)[:keep]


# a product found only by the coarse search on a large copy (small in the frame) must fit at least this well: in
# a busy frame hair, a wall or a neck reach a layout fit of 0.5
SMALL_FIT = 0.6


def _from_mask(mask, ref):
    """A first guess from a product mask: the reference outline onto the mask's rotated rectangle."""
    m = _u8(np.asarray(mask) > 0.5)
    cnts, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cnts:
        return None
    box = cv2.boxPoints(cv2.minAreaRect(max(cnts, key=cv2.contourArea))).astype(np.float32)
    s, d = box.sum(1), np.diff(box, axis=1).ravel()
    dst = np.float32([box[np.argmin(s)], box[np.argmin(d)], box[np.argmax(s)], box[np.argmax(d)]])
    return _norm(cv2.getPerspectiveTransform(ref.quad, dst).astype(np.float64))


def parse_corners(text):
    """'x,y x,y x,y x,y' (top-left, top-right, bottom-right, bottom-left of the reference print in the frame)."""
    nums = [float(v) for v in text.replace(";", " ").replace(",", " ").split()]
    if len(nums) != 8:
        raise ValueError("start_corners needs four points: 'x,y x,y x,y x,y' (top-left, top-right, bottom-right, "
                         "bottom-left)")
    return np.float32(nums).reshape(4, 2)


def shots(frames, threshold=0.045, same=0.0004):
    """Where the clip cuts (a montage): mean difference of small grey frames above `threshold`. Also which frames
    only repeat the one before (a screen recording at 30 fps of a 24 fps video repeats every 4th or 5th frame):
    those must get exactly the same pose, or the print slides while the picture stands. Returns (shots, dup_of)."""
    n, fh, fw = frames.shape[:3]
    size = (256, max(8, round(256 * fh / fw)))
    unit = 255.0 if frames.dtype == np.uint8 else 1.0
    small = [_gray(cv2.resize(f, size, interpolation=cv2.INTER_AREA).astype(np.float32) / unit) for f in frames]
    diff = [0.0] + [float(np.abs(small[t] - small[t - 1]).mean()) for t in range(1, n)]
    cuts = [t for t in range(1, n) if diff[t] > threshold]
    edges = [0] + cuts + [n]
    dup_of = list(range(n))
    for t in range(1, n):
        if diff[t] < same:
            dup_of[t] = dup_of[t - 1]
    return [(a, b) for a, b in zip(edges[:-1], edges[1:]) if b > a], dup_of


# A find in a shot is only sure from this fit on. Below it the find is a first guess that has to stand up to the
# product as the clip itself draws it (fit, print, colour): in an H3 montage a wall fitted 0.47 and hair 0.39 inside
# a rough search box, while the small bottle next to them was the right place.
SURE = 0.6
# From this fit on a shot found by the sharp print's details is a yardstick for the others. A weaker one (a soft little
# label, a handful of matching points) is itself judged by the product as the clear shots draw it: as a yardstick, one
# such shot sat 3 % beside the clip's print and took all the other small ones 3-5 % along with it.
SOLID = 0.7


class NotFound(RuntimeError):
    """The reference was found in no shot of the clip."""


class _Stopped(Exception):
    """Raised inside a worker when the caller has stopped the run."""


def _side_by_side(jobs, workers, tick, stop):
    """Run the jobs next to each other (OpenCV works outside Python's lock) and return their results in order.
    tick() is called in the caller's own thread meanwhile: progress bars and "cancel" belong to that thread."""
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        fs = [pool.submit(j) for j in jobs]
        try:
            while True:
                left = wait(fs, timeout=0.25)[1]
                tick()
                if not left or any(f.done() and f.exception() is not None for f in fs):
                    break
        except BaseException:
            stop.set()
            raise
        finally:
            if stop.is_set() or any(f.done() and not f.cancelled() and f.exception() is not None for f in fs):
                stop.set()
                for f in fs:
                    f.cancel()
    for f in fs:                                   # the real error first, not a worker that was only told to stop
        if not f.cancelled() and f.exception() is not None and not isinstance(f.exception(), _Stopped):
            raise f.exception()
    return [f.result() for f in fs]


def _workers(n_jobs, workers):
    if workers:
        return max(1, min(int(workers), n_jobs))
    return max(1, min(n_jobs, (os.cpu_count() or 4) // 2, 8))


class Frames:
    """The clip for the search: float pictures of at most `pixels`, made one by one when they are asked for. A clip of
    1440 x 2560 with 243 frames took 11 GB as floats; as 8-bit frames it takes 2.7 GB, and this adds next to nothing."""

    def __init__(self, frames, pixels=0):
        n, h, w = frames.shape[:3]
        k = min(1.0, math.sqrt(pixels / float(w * h))) if pixels else 1.0
        self.size = (max(16, round(w * k / 2) * 2), max(16, round(h * k / 2) * 2)) if k < 1.0 else (w, h)
        self.shape = (n, self.size[1], self.size[0], 3)
        self.scale = (self.size[0] / w, self.size[1] / h)
        self._frames, self._mine = frames, threading.local()
        self.features = {}                                     # (frame, size, box) -> SIFT features, see _Shot.matches

    def __len__(self):
        return self.shape[0]

    def __getitem__(self, t):
        if t < 0 or t >= self.shape[0]:
            raise IndexError(t)
        have = self._mine.__dict__.setdefault("have", {})      # each thread keeps its last three
        if t not in have:
            f = self._frames[t]
            if self.size != (f.shape[1], f.shape[0]):
                f = cv2.resize(f, self.size, interpolation=cv2.INTER_AREA)
            f = f.astype(np.float32) / 255.0 if f.dtype == np.uint8 else np.ascontiguousarray(f, np.float32)
            while len(have) >= 3:
                have.pop(next(iter(have)))
            have[t] = f
        return have[t]


class _Shot:
    """One shot of the clip and one reference: finds the print in it and follows it from there."""

    def __init__(self, frames, ref, s0, s1, masks=None, box=None, stop=None, at=None, each=_in_turn):
        """box: the user's rough box, drawn in frame `at`. each: maps a function over a list, several at a time."""
        self.frames, self.ref, self.s0, self.s1, self.at = frames, ref, s0, s1, at
        self.fh, self.fw = frames.shape[1:3]
        self.masks, self.user_box, self.stop, self.each = masks, box, stop, each
        self._g, self._boxes = {}, {}

    def look(self):
        if self.stop is not None and self.stop.is_set():
            raise _Stopped()

    def g8(self, t):
        if t not in self._g:
            self._g[t] = _u8(_gray(self.frames[t]))
        return self._g[t]

    def mask(self, t):
        if self.masks is None:
            return None
        m = np.asarray(self.masks[min(t, len(self.masks) - 1)]) > 0.5
        if not m.any():
            return None
        if m.shape != (self.fh, self.fw):
            m = cv2.resize(m.astype(np.uint8), (self.fw, self.fh), interpolation=cv2.INTER_NEAREST) > 0
        return m

    def box(self, t):
        """Where to look in frame t: (x0, y0, x1, y1, size of the box, smallest, largest label in it), or None = the
        whole frame. The user's rough box, a quarter larger on every side; without one the product mask's box."""
        if t not in self._boxes:
            b = None
            if self.user_box is not None:
                x0, y0, x1, y1 = self.user_box
                size, lo, hi, room = math.sqrt(max((x1 - x0) * (y1 - y0), 1.0)), 0.15, 2.5, 0.25
            else:
                m = self.mask(t)
                if m is None:
                    self._boxes[t] = None
                    return None
                ys, xs = np.nonzero(m)
                x0, y0, x1, y1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
                size, lo, hi, room = math.sqrt(float(m.sum())), 0.2, 1.4, 0.1
            gx, gy = room * (x1 - x0), room * (y1 - y0)
            b = (max(0, int(x0 - gx)), max(0, int(y0 - gy)), min(self.fw, int(x1 + gx)), min(self.fh, int(y1 + gy)))
            self._boxes[t] = b + (size, lo, hi) if b[2] - b[0] >= 16 and b[3] - b[1] >= 16 else None
        return self._boxes[t]

    def small(self, t, H):
        """Much smaller than the user's box. A box drawn generously around bottle, cap and hand had labels of 0.22 to
        0.27 of its size, but a tiny copy of the whole print on a piece of the label (the logo) can fit too (0.70):
        a small find has to fit clearly, and only counts where nothing bigger does."""
        b = self.box(t) if self.user_box is not None else None
        return b is not None and cv2.contourArea(_project(H, self.ref.quad).astype(np.float32)) < (0.3 * b[4]) ** 2

    def in_box(self, t, H):
        """Inside the box, and of a size that goes with it."""
        b = self.box(t)
        if b is None:
            return True
        q = _project(H, self.ref.quad)
        c, size = q.mean(0), math.sqrt(max(cv2.contourArea(q.astype(np.float32)), 1.0))
        return b[0] <= c[0] <= b[2] and b[1] <= c[1] <= b[3] and b[5] * b[4] <= size <= b[6] * b[4]

    def search_mask(self, t):
        b = self.box(t)
        if self.user_box is not None and b is not None:
            m = np.zeros((self.fh, self.fw), np.uint8)
            m[b[1]:b[3], b[0]:b[2]] = 1
            return m
        m = self.mask(t)
        return None if m is None else cv2.dilate(m.astype(np.uint8), np.ones((25, 25), np.uint8))

    def matches(self, t):
        """detect() in frame t. The frame's own features are kept: every other reference looks at them again."""
        box = self.box(t) if self.user_box is not None else None

        def features(f):
            key = (t, f, box)
            if key not in self.frames.features:
                self.frames.features[key] = _features(self.g8(t), self.search_mask(t), f)
            return self.frames.features[key]
        return detect(self.ref, self.g8(t), features=features)

    def settle(self, t, H, deep=False):
        """Best pose near H in frame t: ECC (fast, precise on normal pictures), checked with verify(); on soft
        pictures, where ECC fails or makes it worse, the direct pattern search. Returns (H, fit)."""
        self.look()
        ref, frame = self.ref, self.frames[t]
        v0 = verify(ref, frame, H)
        Hr, c = ecc_refine(ref, frame, H, max_dev=0.25)
        v = verify(ref, frame, Hr) if c > 0 else -1.0
        if v0 >= v:
            Hr, v = H, v0
        if v < 0.6 or deep:
            Hs_, vs = refine_layout(ref, frame, Hr, evals=90 if deep else 40)
            if vs > v:
                Hr, v = Hs_, vs
        return Hr, v

    def looks_right(self, t, H, fit):
        """Print and colour like the reference's (used with the product as the clip draws it as the reference). A shot
        much softer than the others has hardly any fine detail left (1.0 to 1.8 where a sharp one has 60 to 128, less
        than skin and cloth): there the print's own colours prove it, and without colours a clear fit on a big label
        (what fits by chance is small: 39 to 59 px in frames of 1932). Returns 0 = no, 1 = yes, 2 = proved by colours."""
        frame = self.frames[t]
        if not _colour_ok(self.ref, frame, H):
            return 0
        there, colours = print_present(self.ref, frame, H), _colour_pattern(self.ref, frame, H)
        if there >= 0.8 and colours is not None and colours[0] >= 0.45 and colours[1] >= 0.15:
            return 2
        if there >= PRESENT_CLIP:
            return int(colours is None or colours[0] >= 0.35)
        size = math.sqrt(max(cv2.contourArea(_project(H, self.ref.quad).astype(np.float32)), 1.0))
        return int(there >= 0.8 and colours is None and fit >= 0.75 and size >= 0.15 * math.sqrt(self.fw * self.fh))

    def coarse(self, t, strict):
        """Candidates of the coarse search in frame t, size by size: yields (small product?, [(score, H)]). Inside a
        box small means small for the box, however few pixels it has."""
        b, frame = self.box(t), self.frames[t]
        if b is None:
            for side, found in coarse_search(self.ref, frame, keep=6 if strict else 3, tiny=strict,
                                             room=1.5 if strict else None, each=self.each):
                yield side > 220.0, found
            return
        T = np.array([[1, 0, b[0]], [0, 1, b[1]], [0, 0, 1.0]])
        crop = np.ascontiguousarray(frame[b[1]:b[3], b[0]:b[2]])
        for _, found in coarse_search(self.ref, crop, keep=6, tiny=True, sizes=(b[5] * b[4], b[6] * b[4]),
                                      each=self.each):
            found = [(sc, _norm(T @ H)) for sc, H in found]
            for is_small in (False, True):
                yield is_small, [f for f in found if self.small(t, f[1]) == is_small]

    def find(self, min_confidence, strict=False, quick=False, again=False):
        """Where the print is found best in this shot: (fit, frame, H, how), or None. Candidates from several frames
        (SIFT, else a coarse search over sizes and angles, else the product mask), each settled; the best fit wins.
        quick: SIFT only. again: SIFT has found nothing here before, only the rest."""
        ref, frames, s0, s1 = self.ref, self.frames, self.s0, self.s1
        self.proved = False                        # found, and its colours prove it: nothing more to look for
        best = (-1.0, None, None, "")

        def in_turn(ts):                           # the frame the box was drawn in first: there it is right
            return ([] if self.at is None else [self.at]) + [t for t in sorted(set(ts)) if t != self.at]
        look_at = [] if again else in_turn([s0, s1 - 1] + list(range(s0, s1, max(1, (s1 - s0) // 8))))
        seen = {}
        for i, t in enumerate(look_at):
            if t not in seen:                      # the first one alone (often enough), then two, then all the others
                more = look_at[i:i + max(1, 2 * i)]
                seen.update(zip(more, self.each(self.matches, more)))
            near = seen[t][:3]
            for (inl, _), (Hr, v) in zip(near, self.each(lambda c: self.settle(t, c[1]), near)):
                if v > best[0] and self.in_box(t, Hr) and (v >= SMALL_FIT or not self.small(t, Hr)):
                    proof = self.looks_right(t, Hr, v) if strict else 1
                    if proof:
                        best = (v, t, Hr, f"SIFT, {inl} matching points")
                        self.proved |= proof == 2 and v >= SURE
            if best[0] >= SURE:
                break
        if not quick and (best[0] < min_confidence or (strict and best[0] < SURE)):
            big, small = (-1.0, None, None, ""), (-1.0, None, None, "")
            for t in in_turn([s0, (s0 + s1) // 2, s1 - 1]):
                for is_small, found in self.coarse(t, strict):
                    found = [(score, H) for score, H in found
                             if plausible(H, ref, (self.fh, self.fw)) and self.in_box(t, H)
                             and not (strict and not _colour_ok(ref, frames[t], H, 1.5))]     # not the product's colour
                    settled = self.each(lambda c: self.settle(t, c[1], deep=True), found)
                    for (score, _), (Hr, v) in zip(found, settled):
                        if v < min_confidence or not self.in_box(t, Hr):
                            continue
                        proof = self.looks_right(t, Hr, v) if strict else 1
                        if not proof:
                            continue                # the clip's own product has its print and colour: not a wall
                        if v < PRESENT_FIT and print_present(ref, frames[t], Hr) < PRESENT_MIN:
                            continue                # a flat surface (cloth, wall, a cheek) that only lines up
                        if not is_small:
                            if v > big[0]:
                                big = (v, t, Hr, f"coarse search {score:.2f}")
                        elif v >= max(min_confidence, 0.5 if strict else SMALL_FIT) and v > small[0]:
                            # small in a busy frame: a clear fit (the second look also checks print and colour)
                            small = (v, t, Hr, f"coarse search {score:.2f}, small")
                        self.proved |= proof == 2 and v >= SURE
                    if big[0] >= 0.75 or small[0] >= 0.75 or self.proved:       # clear: no need to look for smaller ones
                        break
                if big[0] >= (0.75 if strict else SURE) or small[0] >= 0.75 or self.proved:
                    break
            # A big product that fits comes first: a small match only wins where nothing big fits, or by a clear
            # margin (in a soft close-up some small detail can fit about as well as the blurred print itself).
            pick = big if big[0] >= min_confidence and small[0] < big[0] + 0.15 else max(small, big, key=lambda c: c[0])
            if pick[0] > best[0]:
                best = pick
        if not quick and best[0] < min_confidence and self.masks is not None:
            areas = [0.0 if self.mask(t) is None else float(self.mask(t).sum()) for t in range(s0, s1)]
            t = s0 + int(np.argmax(areas))
            Hm = _from_mask(self.mask(t), ref) if max(areas) > 0 else None
            if Hm is not None and plausible(Hm, ref, (self.fh, self.fw)):
                Hr, v = self.settle(t, Hm, deep=True)
                if v > best[0] and (self.looks_right(t, Hr, v) if strict else
                                    v >= PRESENT_FIT or print_present(ref, frames[t], Hr) >= PRESENT_MIN):
                    best = (v, t, Hr, "product mask")
        return best if best[1] is not None and best[0] >= min_confidence else None

    def follow(self, anchor, H0, c0, min_confidence, Hs, conf, rel, count, ways=(1, -1)):
        """From the anchor frame to the ends of the shot (ways: 1 = its last frame, -1 = its first). The print moves as
        the picture does (measured, 0.2 to 0.3 px of noise per frame); every fifth frame, and any that fits worse, is
        fitted to the reference again. The exact poses come later (_anchor_follow). Returns the frame where the print
        turned out to be somewhere else than followed so far (and fits clearly better there), or None."""
        ref, size = self.ref, (self.fh, self.fw)
        Hs[anchor], conf[anchor] = H0, c0
        count()
        moved = None
        for step in ways:
            H, t, fitted = H0, anchor + step, c0
            while self.s0 <= t < self.s1:
                self.look()
                prev, cur = self.g8(t - step), self.g8(t)
                qm = _quad_mask(H, ref, size)
                Hd = lk_delta(prev, cur, qm)
                Hp = _norm(Hd @ H) if Hd is not None else H
                if not plausible(Hp, ref, size):
                    Hp = H
                Md = frame_motion(prev, cur, qm, Hd)    # how the picture moved, kept as frame t-1 -> t
                if Md is not None:
                    rel[t if step == 1 else t + 1] = Md if step == 1 else _norm(np.linalg.inv(Md))
                    if abs(t - anchor) % 5:
                        Hq = _norm(Md @ H)
                        c = verify(ref, self.frames[t], Hq)
                        if c >= max(0.5, fitted - 0.04) and plausible(Hq, ref, size):
                            Hs[t], conf[t], H = Hq, c, Hq
                            count()
                            t += step
                            continue
                Hr, c = self.settle(t, Hp)
                # a hand moving over the print can drag the flow estimate along: also start from the last position
                if c < 0.6 and np.abs(_project(Hp, ref.quad) - _project(H, ref.quad)).max() > 2.0:
                    Hr2, c2 = self.settle(t, H)
                    if c2 > c:
                        Hr, c = Hr2, c2
                # look again with SIFT now and then and whenever the fit drops: following frame by frame can slowly
                # slide into a wrong pose that still fits halfway (a shear keeps horizontal lines of text in place)
                if c < 0.5 or abs(t - anchor) % 10 == 0:
                    sm = cv2.dilate(_quad_mask(Hp, ref, size, shrink=-0.6), np.ones((31, 31), np.uint8))
                    for _, Hn in detect(ref, cur, sm)[:2]:     # its own mask each time: nothing to keep
                        Hn, cn = self.settle(t, Hn)
                        if cn > c + 0.02:
                            qn, qo = _project(Hn, ref.quad), _project(Hr, ref.quad)
                            gap = np.linalg.norm(qn.mean(0) - qo.mean(0))
                            if cn >= SURE and cn > c0 + 0.1 and \
                                    gap > 0.3 * math.sqrt(max(cv2.contourArea(qn.astype(np.float32)), 1.0)):
                                moved = t
                            Hr, c = Hn, cn
                if not plausible(Hr, ref, size):
                    Hr, c = Hp, 0.0
                Hs[t], conf[t], fitted = Hr, c, c
                H = Hr if c >= min_confidence else Hp
                count()
                t += step
        return moved


def track(frames, ref_img, track_mask=None, product_masks=None, start_corners="", start_frame=0, smooth=1.0,
          min_confidence=0.35, split_shots=True, progress=None, log=print, follow="anchor", regions=None, workers=0,
          pixels=2_100_000, before=None):
    """Follow the reference print through the clip, shot by shot. Returns a dict for render().
    frames: uint8 or float32 0..1. pixels: the search works on pictures of at most this size (about 1080p); boxes,
    corners and the poses returned are in pixels of the clip. workers: threads (0 = half the processor's, at most 8), shared by
    the shots and by the small steps inside a shot, so a clip of one single shot uses them all as well. before: the
    result of an earlier run on the same clip, reference and settings: the shots it found stay as they are unless their
    search box has changed, so one more box takes seconds, not minutes.

    The order matters. First the shots where the sharp reference is recognised by its details. From those the product
    as this clip draws it (as soft, as melted, in the clip's colours) is the reference for all the others, and a find
    there has to have its print and its colour: in an H3 montage a wall, hair and a bathrobe fitted the sharp
    reference by 0.39 to 0.62 while the small bottle next to them was the right place."""
    with ThreadPoolExecutor(max_workers=_workers(10 ** 6, workers)) as helpers:
        return _track(helpers, frames, ref_img, track_mask, product_masks, start_corners, start_frame, smooth,
                      min_confidence, split_shots, progress, log, follow, regions, workers, pixels, before)


def _track(helpers, frames, ref_img, track_mask, product_masks, start_corners, start_frame, smooth, min_confidence,
           split_shots, progress, log, follow, regions, workers, pixels, before):
    n, fh, fw = frames.shape[:3]
    auto = track_mask is None
    if auto:
        track_mask = product_mask(ref_img)
    ref = Reference(ref_img, track_mask)
    clip = Frames(frames, pixels)
    kx, ky = clip.scale
    parts, dup_of = shots(frames)
    if not split_shots:
        parts = [(0, n)]
    if len(parts) > 1:
        log(f"Product Text Restore: {len(parts)} shots (cuts at frames {', '.join(str(a) for a, _ in parts[1:])})")
    n_dup = sum(1 for t in range(n) if dup_of[t] != t)
    if n_dup:
        log(f"Product Text Restore: {n_dup} frames repeat the one before (they keep its pose)")
    Hs, conf = [None] * n, [0.0] * n
    rel = [None] * n                               # how the picture moved from frame t-1 to t
    done, stop, lock = [0], threading.Event(), threading.Lock()
    regions = {int(k): tuple(float(x) for x in v) for k, v in (regions or {}).items()}
    at_of = {(s0, s1): next((f for f in sorted(regions) if s0 <= f < s1), None) for s0, s1 in parts}
    boxes = {p: regions.get(f) for p, f in at_of.items()}
    box_of = {p: b and (b[0] * kx, b[1] * ky, b[2] * kx, b[3] * ky) for p, b in boxes.items()}
    kept, vain, tried = {}, set(), set()           # shots taken over; searched in vain before, with these frames
    if before is not None and [tuple(p) for p in before["shots"]] == parts and "boxes" in before:
        tried = set(before["sources"])
        for p, rep in zip(parts, before["report"]):
            if before["boxes"][p] == boxes[p]:
                if rep["found"]:
                    kept[p] = rep
                else:
                    vain.add(p)
        if len(kept) + len(vain) == len(parts):
            return before
        for a, b in kept:
            for t in range(a, b):
                H = before["H"][t]
                Hs[t] = None if H is None else _norm(np.diag([kx, ky, 1.0]) @ H)
                conf[t], rel[t] = before["conf"][t], before["motion"][t]
            done[0] += b - a
        log(f"Product Text Restore: {len(kept)} of {len(parts)} shots taken over from the last run")
    todo = [p for p in parts if p not in kept]
    how_of = {}                                    # shot -> (fit, frame, how it was found)

    def count():
        with lock:
            done[0] += 1

    def tick():
        if progress:
            progress(min(done[0], n), n)

    def run(job, todo):
        return _side_by_side([lambda p=p: job(p) for p in todo], _workers(len(todo), workers), tick, stop)

    def each(f, xs):
        def one(x):
            if stop.is_set():
                raise _Stopped()
            return f(x)
        return list(helpers.map(one, xs)) if len(xs) > 1 else [f(x) for x in xs]

    def shot(part, r):
        return _Shot(clip, r, part[0], part[1], product_masks, box_of[part], stop, at_of[part], each)

    def by_details(part):
        s0, s1 = part
        if start_corners.strip() and s0 <= start_frame < s1:
            t = int(min(max(start_frame, s0), s1 - 1))
            q = parse_corners(start_corners) * np.float32([kx, ky])
            H, c = shot(part, ref).settle(t, _norm(cv2.getPerspectiveTransform(ref.quad, q)), deep=True)
            return c, t, H, "start_corners"
        return shot(part, ref).find(min_confidence, quick=True)

    def by_search(part):                           # by_details has looked at its details already
        if finds[part] is not None and finds[part][3] != "start_corners":
            return finds[part]
        return shot(part, ref).find(min_confidence, again=finds[part] is None)

    def sure_ones():
        return [p for p in todo if finds[p] is not None and (finds[p][0] >= SURE or finds[p][3] == "start_corners")]

    def follow_shots(items, tell=count):
        def way(job):                              # a shot's two ways do not need each other
            (part, (c, t, H, _), r), step = job
            return shot(part, r).follow(t, H, c, min_confidence, Hs, conf, rel, tell, (step,))
        moved = run(way, [(item, step) for item in items for step in (1, -1)])
        again = []
        for item, up, down in zip(items, moved[::2], moved[1::2]):
            t = up if down is None else down
            if t is not None:                      # found somewhere else on the way: from there again, both ways
                again.append((item[0], (conf[t], t, Hs[t], ""), item[2]))
        if again and tell is count:
            follow_shots(again, lambda: None)

    finds = dict(zip(todo, run(by_details, todo)))
    for f in finds.values():
        if f is not None and f[3] == "start_corners" and f[0] < min_confidence:
            log(f"Product Text Restore: start_corners fit only {f[0]:.2f}; check the corner order (top-left, "
                f"top-right, bottom-right, bottom-left of the print)")
    searched = False
    if not sure_ones() and not kept:               # nothing recognised by its details: search sizes and angles
        rest = [p for p in todo if finds[p] is None or finds[p][0] < SURE]
        for p, f in zip(rest, run(by_search, rest)):
            if f is not None and (finds[p] is None or f[0] > finds[p][0]):
                finds[p] = f
        searched = True
    if not any(finds.values()) and not kept:
        raise NotFound("The reference was not found in the clip. Check that the reference shows the same product "
                       "side, or give a rough box around the product (search_boxes), masks of the product "
                       "(product_masks, e.g. from SAM) or start_corners (the four corners of the print in one "
                       "frame: top-left, top-right, bottom-right, bottom-left).")
    sure = sure_ones()
    if not sure and not kept:                      # a print melted everywhere: no yardstick in this clip to check with
        sure = [p for p in todo if finds[p] is not None]
        log(f"Product Text Restore: no clear fit in this clip, the best is {max(finds[p][0] for p in sure):.2f}: "
            f"check the tracking preview")
    solid = [p for p in sure if finds[p][0] >= SOLID or finds[p][3] == "start_corners"]
    weak = [p for p in sure if p not in solid] if solid or kept else []

    def take_own(ps):
        follow_shots([(p, finds[p], ref) for p in ps])
        for p in ps:
            c, t, _, how = finds[p]
            how_of[p] = (c, t, how)
            log(f"Product Text Restore: frames {p[0]}-{p[1] - 1}: anchor frame {t} ({how}), fit {c:.2f}")
    sure = [p for p in sure if p not in weak]
    take_own(sure)
    # All the others with the product as this clip draws it: the average of the shots found so far (every new one joins
    # it), then single ones, at the very end also with the sharp reference.
    open_, known = [p for p in todo if p not in sure], []
    ways = ["average", "single"] + ([] if searched else ["sharp"])
    left = list(ways)
    while open_ and left:
        use_sharp = left[0] == "sharp"
        clip_refs = [] if use_sharp else _clip_references(clip, ref, Hs, conf, parts, open_, track_mask,
                                                          {src for _, src in known}, left[0] == "average")
        known += clip_refs

        def second_look(part):
            best = None
            if use_sharp and part in vain:
                return None
            for rc, src in clip_refs:
                if part in vain and src in tried:
                    continue
                sh = shot(part, rc)
                f = sh.find(min_confidence, strict=True)
                if f is not None and (best is None or f[0] > best[0][0]):
                    best = (f, rc, src)
                if best is not None and (best[0][0] >= 0.75 or sh.proved):
                    break
            guess = by_search(part) if use_sharp else finds[part]
            if guess is not None:                   # the sharp reference's own find, judged by the same measure
                for rc, src in known:
                    v = verify(rc, clip[guess[1]], guess[2])
                    if v >= PRESENT_FIT and (best is None or v > best[0][0] + 0.05) and \
                            shot(part, rc).looks_right(guess[1], guess[2], v):
                        best = ((v, guess[1], guess[2], guess[3]), rc, src)
            return best
        got = {p: b for p, b in zip(open_, run(second_look, open_)) if b is not None} if clip_refs or use_sharp else {}
        if not got:
            left.pop(0)
            continue
        left = list(ways)
        top = max(b[0][0] for b in got.values())
        take = [p for p, b in got.items() if b[0][0] >= min(SURE, top)]
        follow_shots([(p, got[p][0], got[p][1]) for p in take])
        for k in [k for k in clip.features if any(a <= k[0] < b for a, b in take)]:
            del clip.features[k]                   # found: nobody looks for it there again
        for p in take:
            f, _, src = got[p]
            name = ("frame " if len(src) == 1 else "the average of frames ") + ", ".join(map(str, src))
            how_of[p] = (f[0], f[1], f"with the product from {name}")
            log(f"Product Text Restore: frames {p[0]}-{p[1] - 1}: found with the product as the clip draws it "
                f"(from {name}), anchor frame {f[1]} ({f[3]}), fit {f[0]:.2f}")
            open_.remove(p)
    take_own([p for p in open_ if p in weak])      # nothing better there: the weak find stands
    for p in [p for p in open_ if p not in weak]:
        log(f"Product Text Restore: frames {p[0]}-{p[1] - 1}: print not found, left as they are" +
            ("" if box_of[p] else "; if the product is there, a search box around it helps"))
    clip.features.clear()
    for t in range(n):                             # a repeated frame keeps exactly the pose of the one it repeats
        if dup_of[t] != t:
            Hs[t], conf[t] = Hs[dup_of[t]], conf[dup_of[t]]
    trk = _finish(Hs, conf, ref, todo, smooth, min_confidence, clip.shape[1:3], track_mask, log, dup_of, rel)
    trk["track_mask_auto"] = auto
    trk["motion"] = rel
    trk["dup_of"] = dup_of
    if follow == "anchor":
        trk = _anchor_follow(clip, trk, log, ref=ref, run=run)
        trk = _seat(clip, trk, ref, sure, log, run, done=kept)
    trk["shots"] = parts
    if clip.scale != (1.0, 1.0):
        up = np.diag([1.0 / kx, 1.0 / ky, 1.0])
        trk["H"] = [None if H is None else _norm(up @ H) for H in trk["H"]]
        trk["frame_shape"] = (fh, fw)
    for a, b in kept:
        trk["H"][a:b], trk["conf"][a:b] = before["H"][a:b], before["conf"][a:b]
    trk["boxes"], trk["sources"] = boxes, sorted(tried | {src for _, src in known})
    trk["report"] = [kept.get((a, b)) or
                     {"a": a, "b": b, "found": sum(trk["H"][t] is not None for t in range(a, b)),
                      "fit": round(float(max(how_of[(a, b)][0], trk.get("fits", {}).get((a, b), 0.0))), 2)
                      if (a, b) in how_of else None,
                      "box": box_of[(a, b)] is not None} for a, b in parts]
    return trk


def _anchor_band(img):
    g = _gray(img).astype(np.float32)
    return cv2.GaussianBlur(g, (0, 0), 1.0) - cv2.GaussianBlur(g, (0, 0), 8.0)


def _register_to_anchor(T, Tm, frame, H_init, S, size, iters=60):
    """The pose of `frame` that straightens it like the shot's anchor frame T (band-passed, in reference space): a shift
    from phase correlation as the start (ECC alone does not reach 10-20 px), then ECC homography coarse to fine, the
    second time without the pixels that do not match (a finger, letters that boil). Returns (H, ecc) or (None, 0)."""
    R = _anchor_band(cv2.warpPerspective(frame, S @ np.linalg.inv(H_init), size, flags=cv2.INTER_LINEAR,
                                         borderMode=cv2.BORDER_REPLICATE))
    W = np.eye(3, dtype=np.float32)
    win = cv2.createHanningWindow(size, cv2.CV_32F)

    def wide(x):
        return (cv2.GaussianBlur(x, (0, 0), 1.5) - cv2.GaussianBlur(x, (0, 0), 12.0)) * win
    (dx, dy), resp = cv2.phaseCorrelate(wide(T), wide(R))
    if resp > 0.1 and abs(dx) < size[0] / 4 and abs(dy) < size[1] / 4:
        W[0, 2], W[1, 2] = dx, dy
    crit = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, iters, 1e-5)
    m = Tm.copy()
    cc = 0.0
    for rnd in range(2):
        try:
            for lv in (0.25, 0.5, 1.0):
                if lv < 1.0:
                    Sc = np.diag([lv, lv, 1.0]).astype(np.float32)
                    cc, Wl = cv2.findTransformECC(
                        cv2.resize(T, None, fx=lv, fy=lv, interpolation=cv2.INTER_AREA),
                        cv2.resize(R, None, fx=lv, fy=lv, interpolation=cv2.INTER_AREA),
                        (Sc @ W @ np.linalg.inv(Sc)).astype(np.float32), cv2.MOTION_HOMOGRAPHY, crit,
                        (cv2.resize(m, None, fx=lv, fy=lv, interpolation=cv2.INTER_NEAREST) > 0).astype(np.uint8), 3)
                    W = (np.linalg.inv(Sc) @ Wl @ Sc).astype(np.float32)
                else:
                    cc, W = cv2.findTransformECC(T, R, W, cv2.MOTION_HOMOGRAPHY, crit, m, 3)
        except cv2.error:
            return None, 0.0
        if rnd == 0:
            res = np.abs(cv2.warpPerspective(R, W, size, flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP) - T)
            thr = 3.0 * float(np.median(res[Tm > 0])) + 1e-4
            m = ((Tm > 0) & (cv2.GaussianBlur(res, (0, 0), 3) < thr)).astype(np.uint8)
            if m.sum() < 0.4 * Tm.sum():
                m = Tm.copy()
    H = H_init @ np.linalg.inv(S) @ W.astype(np.float64) @ S
    return _norm(H), float(cc)


def _anchor_follow(frames, trk, log, W=360, ref=None, run=None):
    """Every frame of a shot straightened onto the shot's best-fitting frame directly (nothing chained, so nothing
    drifts; the idea of WOFT, without its network): the anchor frame has the clip's own softness and melted letters,
    so it fits far better than the sharp reference. Not smoothed afterwards: a video model's picture can jerk by
    10-20 px from one frame to the next, and the print has to jerk along. Measured on three 3-4 s clips of an H3
    montage (frames straightened and compared with the next one): close-ups 2.8-5.2 px mean, up to 20 px before;
    0.1-0.2 px now. The poses found before are only the start of each search."""
    q = np.asarray(trk["quad"], np.float64)
    x0, y0 = q[:, 0].min(), q[:, 1].min()
    x1, y1 = q[:, 0].max(), q[:, 1].max()
    mx, my = (x1 - x0) * 0.04, (y1 - y0) * 0.04
    x0, y0, x1, y1 = x0 - mx, y0 - my, x1 + mx, y1 + my
    sc = W / (x1 - x0)
    S = np.array([[sc, 0, -x0 * sc], [0, sc, -y0 * sc], [0, 0, 1.0]])
    size = (W, int(round((y1 - y0) * sc)))
    Tm = cv2.erode((cv2.warpPerspective(trk["track_mask"].astype(np.float32), S, size) > 0.5).astype(np.uint8),
                   np.ones((5, 5), np.uint8))
    if Tm.sum() < 500:
        return trk
    Hs, conf = list(trk["H"]), list(trk["conf"])
    dup_of = trk.get("dup_of") or list(range(len(Hs)))

    side = run or (lambda job, todo: [job(x) for x in todo])

    def anchor_of(part):
        """The shot's best frame, fitted to the reference as closely as possible, straightened: (frame, picture)."""
        ts = [t for t in range(*part) if Hs[t] is not None and dup_of[t] == t]
        if not ts:
            return None
        anchor = max(ts, key=lambda t: conf[t])
        qa = _project(Hs[anchor], trk["quad"])
        size_a = math.sqrt(max(cv2.contourArea(qa.astype(np.float32)), 1.0))
        if ref is not None and size_a >= 200:   # a small label holds too little detail to fit the sharp print finely
            # the whole shot inherits the anchor's pose (the one found before was smoothed, and a few pixels off over a
            # whole close-up)
            v0 = verify(ref, frames[anchor], Hs[anchor])
            Hb, vb = Hs[anchor], v0
            Hr, c = ecc_refine(ref, frames[anchor], Hs[anchor], max_dev=0.1)
            if c > 0:
                vr = verify(ref, frames[anchor], Hr)
                if vr > vb:
                    Hb, vb = Hr, vr
            Hl, vl = refine_layout(ref, frames[anchor], Hb, evals=90)
            if vl > vb:
                Hb, vb = Hl, vl
            moved = float(np.abs(_project(Hb, trk["quad"]) - qa).max())
            if vb > v0 + 0.01 and moved <= 0.04 * size_a and quad_ok(Hb, ref):
                Hs[anchor] = Hb
                conf[anchor] = max(conf[anchor], vb)
        return anchor, _anchor_band(cv2.warpPerspective(frames[anchor], S @ np.linalg.inv(Hs[anchor]), size,
                                                        flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE))

    def chain(T, ts, prev=None, H_prev=None):
        """The frames ts one after the other, each starting from the one before (prev: its neighbour in the chain).
        Returns {frame: (pose, match or None = as found before)}; ends early where a lost print does not come back."""
        got = {}
        for t in ts:
            known = Hs[t] is not None
            if not known and prev is None:
                break
            if known and prev is not None and Hs[prev] is not None:
                guess = H_prev @ np.linalg.inv(Hs[prev]) @ Hs[t]
            else:
                guess = Hs[t] if prev is None else H_prev
            Hn, cc = _register_to_anchor(T, Tm, frames[t], guess, S, size)
            if not known:                          # lost before (often a shot's last frames): on from the neighbour
                if Hn is None or cc < 0.6:
                    break
            elif Hn is None or cc < 0.3:
                if prev is not None:
                    Hn2, cc2 = _register_to_anchor(T, Tm, frames[t], Hs[t], S, size)
                    if Hn2 is not None and cc2 > cc:
                        Hn, cc = Hn2, cc2
                if Hn is None or cc < 0.3:
                    Hn, cc = Hs[t], None
            got[t] = (Hn, cc)
            prev, H_prev = t, Hn
        return got

    anchors = dict(zip(trk["shots"], side(anchor_of, trk["shots"])))
    # each way out from the anchor frame in stretches side by side, every stretch starting from the pose found before
    ways = []
    for part, a in anchors.items():
        if a is None:
            continue
        for ts in (range(a[0] + 1, part[1]), range(a[0] - 1, part[0] - 1, -1)):
            ts = [t for t in ts if dup_of[t] == t]
            cut = next((i for i, t in enumerate(ts) if Hs[t] is None), len(ts))
            pieces = [ts[i:min(i + 14, cut)] for i in range(0, cut, 14)]    # only frames where it was found
            ways.append((part, a, pieces, ts[cut:]))
    first = [(a[1], x) for _, a, pieces, _ in ways for x in pieces]
    done = iter(side(lambda job: chain(job[0], job[1]), first))
    ways = [(part, a, pieces, rest, [next(done) for _ in pieces]) for part, a, pieces, rest in ways]

    def join(way):
        """A stretch that began badly once more from its neighbour's end; then the frames where the print was lost."""
        part, (anchor, T), pieces, rest, got = way
        out, prev, H_prev = {}, anchor, Hs[anchor]
        for ts, g in zip(pieces, got):
            before = out[prev][1] if prev in out and out[prev][1] is not None else 1.0
            if (g[ts[0]][1] or 0.0) < min(0.6, 0.8 * before):
                g2 = chain(T, ts, prev, H_prev)
                if sum(c or 0.0 for _, c in g2.values()) > sum(c or 0.0 for _, c in g.values()):
                    g = g2
            out.update(g)
            prev = ts[-1]
            H_prev = out[prev][0]
        if rest:
            out.update(chain(T, rest, prev, H_prev))
        return out
    joined = list(zip(ways, side(join, ways)))
    for part, a in anchors.items():
        if a is None:
            continue
        anchor, ccs, kept = a[0], [], 0
        for way, out in joined:
            if way[0] != part:
                continue
            for t, (H, cc) in out.items():
                Hs[t] = H
                conf[t] = max(conf[t], 0.0)
                ccs.append(cc or 0.0)
                kept += cc is None
                # how sure each frame is: as sure as the anchor where it matches the anchor frame clearly (the poses
                # found before can be weak at a shot's end, which faded the print out there)
                if cc is not None and cc >= 0.6:
                    conf[t] = max(conf[t], min(conf[anchor], conf[anchor] * (cc - 0.3) / 0.6))
        log(f"Product Text Restore: frames {part[0]}-{part[1] - 1}: every frame aligned to frame {anchor}, "
            f"match {np.median(ccs) if ccs else 1.0:.2f}" + (f", {kept} kept as found" if kept else ""))
    for t in range(len(Hs)):
        if dup_of[t] != t:
            Hs[t], conf[t] = Hs[dup_of[t]], conf[dup_of[t]]
    out = dict(trk)
    out["H"], out["conf"] = Hs, conf
    return out


def _shot_picture(frames, Hs, ts, anchor, quad, room=0.45, most=15, side=360.0):
    """The label of one shot as it stands in its anchor frame: the median of up to `most` frames laid onto that one, so
    letters that boil and a finger passing by drop out. Returns (picture, frame -> picture)."""
    q = _project(Hs[anchor], quad)
    fh, fw = frames[anchor].shape[:2]
    c, r = (q.min(0) + q.max(0)) / 2, (0.5 + room) * np.ptp(q, axis=0).max()
    x0, y0 = max(0.0, c[0] - r), max(0.0, c[1] - r)
    x1, y1 = min(float(fw), c[0] + r), min(float(fh), c[1] + r)
    k = min(1.0, side / max(np.linalg.norm(q[0] - q[2]), np.linalg.norm(q[1] - q[3])))
    T = np.array([[k, 0, -x0 * k], [0, k, -y0 * k], [0, 0, 1.0]])
    size = (max(16, round((x1 - x0) * k)), max(16, round((y1 - y0) * k)))
    ts = sorted(ts, key=lambda t: abs(t - anchor))
    ts = ts[::max(1, len(ts) // most)][:most]
    pics = [cv2.warpPerspective(frames[t], T @ Hs[anchor] @ np.linalg.inv(Hs[t]), size, flags=cv2.INTER_AREA,
                                borderMode=cv2.BORDER_REPLICATE) for t in ts]
    return np.median(np.stack(pics), axis=0).astype(np.float32), T


def _best_seat(refs, pic, H, evals=60):
    """The print's best place near H: sizes, widths and angles around it slid over the picture, the best of them and H
    itself refined, all judged by the mean fit to `refs`. The first find that is good enough can be one letter height
    off or a tenth too big: in an H3 montage it sat 17 % of the label's size beside the clip's print with a fit of
    0.62, the right place had 0.84. Returns (H, fit, fit before)."""
    ref = refs[0]

    def value(Hx):
        return float(np.mean([verify(rf, pic, Hx) for rf in refs]))
    q = _project(H, ref.quad)
    mid = ref.quad.mean(0)
    p = _project(H, np.float32([mid, mid + [10, 0], mid + [0, 10]]))
    turn = -math.degrees(math.atan2(p[1][1] - p[0][1], p[1][0] - p[0][0]))
    asp = np.linalg.norm(p[1] - p[0]) / max(np.linalg.norm(p[2] - p[0]), 1e-6)
    size = math.sqrt(max(cv2.contourArea(q.astype(np.float32)), 1.0))
    rw, rh = np.ptp(ref.quad, axis=0)
    tall = size / math.sqrt(max(asp * rw * rh, 1e-6))                    # reference -> picture, along its height
    level = _Level(ref, pic, min(max(pic.shape[:2]), 260.0 * max(pic.shape[:2]) / max(np.ptp(q, axis=0).max(), 1.0)))
    near = (*(q.mean(0) * level.f), 0.22 * size * level.f)
    frac = tall * math.hypot(rw, rh) * level.f / max(level.pic.shape)
    tries = []
    for ds in np.geomspace(0.84, 1.19, 9):
        got = [g for da in (0.93, 1.0, 1.08) for d in range(-8, 9, 2)
               for g in level.slide(frac * ds, asp * da, turn + d, near=near)]
        if got:
            tries.append(max(got, key=lambda g: g[0]))
    v0 = value(H)
    best, ends = (v0, H), []
    for Hs_ in [g[1] for g in sorted(tries, key=lambda g: -g[0])[:3]] + [H]:
        Hr, c = ecc_refine(ref, pic, Hs_, max_dev=0.25)
        if c > 0 and value(Hr) > value(Hs_):
            Hs_ = Hr
        Hl, v = refine_layout(ref, pic, Hs_, evals=evals, value=value)
        ends.append(v)
        if v > best[0]:
            best = (v, Hl)
        if len(ends) > 1 and sorted(ends)[-2] > best[0] - 0.004:         # two ways lead to the same place
            break
    Hl, v = refine_layout(ref, pic, best[1], evals=evals, start=(0.008, 0.008, 0.8, 0.012, 0.01, 0.01), value=value)
    return (Hl, v, v0) if v > best[0] else (best[1], best[0], v0)


def _seat(frames, trk, ref, own, log, run=None, clear=0.88, done=()):
    """Put the print where the clip has its own, shot by shot: all frames of a shot are aligned to each other already
    (_anchor_follow), so one correction moves them together. First the shots found by the sharp print's details
    (`own`), against that; the others against the product as those shots draw it, which fits far better. done: shots
    seated in an earlier run."""
    Hs, conf = list(trk["H"]), list(trk["conf"])
    dup_of = trk.get("dup_of") or list(range(len(Hs)))
    fits, moved = {}, {}

    def one_shot(part, refs):
        ts = [t for t in range(*part) if Hs[t] is not None and dup_of[t] == t]
        if not ts:
            return
        anchor = max(ts, key=lambda t: conf[t])
        pic, T = _shot_picture(frames, Hs, ts, anchor, ref.quad)
        Ha = _norm(T @ Hs[anchor])
        fits[part] = float(np.mean([verify(rf, pic, Ha) for rf in refs]))
        if fits[part] >= clear:
            return
        Hn, v, v0 = _best_seat(refs, pic, Ha)
        q0, q1 = _project(Ha, ref.quad), _project(Hn, ref.quad)
        far = float(np.linalg.norm(q1 - q0, axis=1).max()) / math.sqrt(max(cv2.contourArea(q0.astype(np.float32)), 1.0))
        if v < v0 + 0.01 or far > 0.4 or not (plausible(Hn, ref, pic.shape) and quad_ok(Hn, ref)):
            return
        D = np.linalg.inv(Ha) @ Hn                   # in the reference's own plane: the same for every frame
        for t in range(*part):
            if Hs[t] is not None:
                Hs[t] = _norm(Hs[t] @ D)
                conf[t] = max(conf[t], min(v, conf[t] + v - v0))
        fits[part], moved[part] = v, (far, v0)

    def all_of(parts, refs):
        parts = [p for p in parts if any(Hs[t] is not None for t in range(*p))]
        jobs = lambda p: one_shot(p, refs)                                                        # noqa: E731
        run(jobs, parts) if run else [jobs(p) for p in parts]
    all_of([p for p in trk["shots"] if p in own], [ref])
    rest = [p for p in trk["shots"] if p not in own]
    if rest:
        src = _clip_references(frames, ref, Hs, conf, trk["shots"] + list(done), rest, trk["track_mask"], solid=True)
        all_of(rest, [r for r, _ in src] or [ref])
    for part, (far, v0) in sorted(moved.items()):
        log(f"Product Text Restore: frames {part[0]}-{part[1] - 1}: seat corrected by {100 * far:.0f} % of the "
            f"label's size, fit {v0:.2f} -> {fits[part]:.2f}")
    out = dict(trk)
    out["H"], out["conf"], out["fits"] = Hs, conf, fits
    return out


def _clip_references(frames, ref, Hs, conf, parts, missing, track_mask, known=(), average=False, solid=False):
    """The product as this clip draws it, from the shots where it was found: the best-fitting frame of a shot
    straightened into the reference's place (same corners, so poses found with it hold for the reference too).
    average: all of them together, at the same light and contrast. What they have in common is the print; a shadow or a
    reflection is in one of them only (the right place of seven small labels: 1st to 3rd with the average of three
    close-ups, 10th to never with each of the three alone). Otherwise two single ones, those with the least fine detail
    first, small or soft: most like the ones still missing (a clear print would have been recognised by its details).
    known: what was used already. solid: clear finds only, where there are any (to judge where the others sit exactly).
    Returns [(Reference, the frames it comes from)]."""
    kq, tpl, _, msk = ref.level(min(1.0, math.sqrt(60000 / max(ref.area, 1.0))))
    size = math.sqrt(max(float(msk.sum()), 1.0))
    cands = []
    for s0, s1 in parts:
        if (s0, s1) in missing:
            continue
        ts = [t for t in range(s0, s1) if Hs[t] is not None]
        if not ts:
            continue
        t = max(ts, key=lambda k: conf[k])
        if conf[t] < SURE or (not average and (t,) in known):
            continue
        flat = cv2.warpPerspective(frames[t], Hs[t] @ np.linalg.inv(np.diag([kq, kq, 1.0])), tpl.shape[1::-1],
                                   flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
        fine = _dog(_gray(flat), max(0.8, 0.008 * size), max(2.5, 0.035 * size))[msk > 0]
        cands.append((float((fine ** 2).mean()), t))
    if solid:
        cands = [c for c in cands if conf[c[1]] >= SOLID] or cands
    def straight(t):
        return cv2.warpPerspective(frames[t], np.linalg.inv(Hs[t]), (ref.w, ref.h), flags=cv2.INTER_LINEAR,
                                   borderMode=cv2.BORDER_REPLICATE)
    if not average:
        return [(Reference(straight(t), track_mask), (t,)) for _, t in sorted(cands)[:2]]
    src = tuple(sorted(t for _, t in cands))
    if not src or src in known:
        return []
    total, mid, span = 0.0, [], []
    for t in src:
        rect = straight(t)
        px = rect[ref.mask > 0.5]
        mid.append(px.mean(0))
        span.append(px.std(0) + 1e-4)
        total = total + (rect - mid[-1]) / span[-1]
    rect = np.clip(total / len(src) * np.mean(span, 0) + np.mean(mid, 0), 0.0, 1.0).astype(np.float32)
    return [(Reference(rect, track_mask), src)]


def _lsmooth(V, valid, sig):
    """Local quadratic fit over the neighbours (Gaussian weights), per column of V (frames x values): takes out the
    noise but follows curves and speeding up, and does not drag at the start and end of a shot like a plain average.
    Left-out frames are filled from their neighbours."""
    r = max(2, int(math.ceil(3 * sig)))
    m = len(V)
    Vz, out = np.nan_to_num(V), V.copy()
    for i in range(m):
        a, b = max(0, i - r), min(m, i + r + 1)
        x = np.arange(a, b, dtype=np.float64) - i
        w = np.exp(-0.5 * (x / sig) ** 2) * valid[a:b]
        ok = w > 1e-6
        if not ok.any():
            continue
        # a curve only with neighbours on both sides: at the start and end of a shot it would swing out
        left, right = int((ok & (x < 0)).sum()), int((ok & (x > 0)).sum())
        deg = 2 if min(left, right) >= 2 and ok.sum() >= 6 else (1 if ok.sum() >= 3 else 0)
        A = np.vander(x[ok], deg + 1, increasing=True)
        Aw = A * w[ok][:, None]
        out[i] = np.linalg.lstsq(Aw.T @ A, Aw.T @ Vz[a:b][ok], rcond=None)[0][0]
    return out


def _rnoise(V):
    """Noise of a path (frames x values): robust spread of its second differences, per frame."""
    d2 = V[2:] - 2 * V[1:-1] + V[:-2]
    d2 = np.abs(d2[np.all(np.isfinite(d2), axis=1)])
    return float(1.4826 * np.median(d2) / math.sqrt(6)) if d2.size else 0.0


# how strongly each part of the pose is smoothed: (base, gain on its noise, least, most), in frames x `smooth`
_SMOOTH_PARTS = {"position": (1.5, 2.0, 1.5, 9.0), "size and turn": (2.0, 3.0, 3.0, 12.0),
                 "shape": (3.0, 3.0, 6.0, 24.0)}


def _smooth_parts(Pu, quad, smooth):
    """Smooth one shot's path of corners (frames that really change; NaN = not found), split into parts that move
    differently: where the print is, how big and turned it is (similarity to the reference), and its shape (tilt,
    perspective). A hand moves the position quickly; size, turn and shape change slowly, and that is where poses
    found on soft frames are noisiest. Each part is smoothed as strongly as its own noise needs; poses far off the
    smooth path are left out and filled from their neighbours. Returns (path, noise per part, frames per part)."""
    zq = np.asarray(quad, np.float64)[:, 0] + 1j * np.asarray(quad, np.float64)[:, 1]
    z0 = zq - zq.mean()
    valid = np.isfinite(Pu[:, 0, 0]).astype(np.float64)
    vb = valid > 0
    if vb.sum() == 0:
        return Pu.copy(), {}, {}
    z = Pu[..., 0] + 1j * Pu[..., 1]
    c = z.mean(1)
    zc = z - c[:, None]
    a = (np.conj(z0)[None] * zc).sum(1) / (np.abs(z0) ** 2).sum()
    R = float(np.sqrt(np.mean(np.abs(zc[vb]) ** 2)))   # corner radius in the frame: values in px
    sa = float(np.median(np.abs(a[vb])))
    ang = np.full(len(a), np.nan)
    ang[vb] = np.unwrap(np.angle(a[vb]))
    with np.errstate(divide="ignore", invalid="ignore"):
        N = zc / a[:, None]
        G = {"position": np.stack([c.real, c.imag], 1),
             "size and turn": np.stack([np.log(np.abs(a)) * R, ang * R], 1),
             "shape": np.concatenate([N.real, N.imag], 1) * sa}
    sig, noise = {}, {}
    for k, V in G.items():
        noise[k] = _rnoise(V[vb])
        f, g, lo, hi = _SMOOTH_PARTS[k]
        sig[k] = float(np.clip(smooth * f * (1.0 + g * noise[k]), lo * smooth, hi * smooth))

    def run(keep):
        S = {k: _lsmooth(np.where(keep[:, None] > 0, V, np.nan), keep, sig[k]) for k, V in G.items()}
        cs = S["position"][:, 0] + 1j * S["position"][:, 1]
        as_ = np.exp(S["size and turn"][:, 0] / R + 1j * S["size and turn"][:, 1] / R)
        Ns = (S["shape"][:, :4] + 1j * S["shape"][:, 4:]) / sa
        zs = cs[:, None] + as_[:, None] * Ns
        return np.stack([zs.real, zs.imag], -1)

    Pm = run(valid)
    corner_noise = _rnoise(Pu.reshape(len(Pu), 8)[vb])
    res = np.nanmax(np.linalg.norm(Pu - Pm, axis=2), axis=1)
    keep = valid * (np.nan_to_num(res, nan=1e9) <= 4.0 * max(corner_noise, 0.5))
    if 0 < keep.sum() < valid.sum():
        Pm = run(keep)
    Pm[~vb] = np.nan                                # frames that were never found stay unrestored
    return Pm, noise, sig


def smooth_corners(P, parts, dup_of, quad, smooth, log=print, rel=None):
    """Smooth the found corners (frames x 4 x 2, NaN = not found) over time within each shot, over the frames that
    really change (repeated frames keep the pose of the one they repeat).
    With the clip's own motion from frame to frame (rel[t]: frame t-1 -> t), the path first follows that motion and
    the found poses only correct its drift as far as they scatter (see _fuse): on soft, melted frames the poses found
    against the reference swim by several pixels, and smoothing them alone leaves that swimming, in depth most of
    all. Then the path is smoothed by its parts (_smooth_parts), and its tilt only changes slowly (_calm_tilt)."""
    Ps = P.copy()
    if smooth <= 0:
        return Ps
    for s0, s1 in parts:
        uniq = [t for t in range(s0, s1) if dup_of[t] == t]
        if not uniq:
            continue
        Pu = P[uniq]
        found = np.isfinite(Pu[:, 0, 0])
        if not found.any():
            continue
        msg = ""
        if rel is not None:
            F = [None]
            for i in range(1, len(uniq)):
                Fi = np.eye(3)
                for t in range(uniq[i - 1] + 1, uniq[i] + 1):
                    if rel[t] is None:
                        Fi = None
                        break
                    Fi = rel[t] @ Fi
                F.append(None if Fi is None else _norm(Fi))
            X, lam, sa, sr = _fuse(Pu, F)
            # only worth it where the poses found really swim (soft, melted frames) and the motion is clearly surer;
            # on clean frames the found poses are good and smoothing them alone is better
            fused = sa >= 1.5 and lam >= 9.0
            if fused:
                X[~found] = np.nan
                msg = (f"poses found scatter {sa:.1f} px, the picture's own motion only {sr:.2f} px: the print "
                       f"follows that motion; ")
            else:
                X = Pu
        else:
            X, fused = Pu, False
        Pm, noise, sig = _smooth_parts(X, quad, smooth)
        if fused:                                   # the tilt as calm as the found poses' tilt is noisy
            tn = _tilt_noise(Pu, quad)
            Pm = _calm_tilt(Pm, quad, float(np.clip(3.0 * (1.0 + 3.0 * tn), 4.0, 20.0)) * smooth)
            Pm[~found] = np.nan
        if len(uniq) > 2 and noise:
            log(f"Product Text Restore: frames {s0}-{s1 - 1}: " + msg + "noise left " +
                ", ".join(f"{k} {noise[k]:.2f} px" for k in noise) + "; smoothed over " +
                "/".join(f"{sig[k]:.0f}" for k in sig) + " frames")
        for i, t in enumerate(uniq):
            Ps[t] = Pm[i]
        for t in range(s0, s1):
            if dup_of[t] != t:
                Ps[t] = Ps[dup_of[t]]
    return Ps


def _tilt_noise(X, quad):
    """Frame-to-frame noise of the tilt (see _calm_tilt) of a path of corners, px."""
    m = len(X)
    ok = np.all(np.isfinite(X.reshape(m, 8)), axis=1)
    if ok.sum() < 4:
        return 0.0
    q0 = np.asarray(quad, np.float64)
    Q = np.hstack([q0 - q0.mean(0), np.ones((4, 1))])
    Xo = X[ok]
    tilt = (Xo - np.einsum("ij,mjk->mik", Q, np.einsum("ij,mjk->mik", np.linalg.pinv(Q), Xo))).reshape(len(Xo), 8)
    return _rnoise(tilt)


def _calm_tilt(X, quad, sig):
    """The tilt of a pose (what is left after the best affine fit of the corners: how far the top leans back
    against the bottom) is what soft, melted frames measure worst, and the motion from frame to frame does not carry
    it. A hand turns a product slowly: the tilt is smoothed over `sig` frames, everything else stays."""
    m = len(X)
    ok = np.all(np.isfinite(X.reshape(m, 8)), axis=1)
    if ok.sum() < 3 or sig <= 0:
        return X
    q0 = np.asarray(quad, np.float64)
    Q = np.hstack([q0 - q0.mean(0), np.ones((4, 1))])
    aff = np.einsum("ij,mjk->mik", np.linalg.pinv(Q), np.nan_to_num(X))
    fit = np.einsum("ij,mjk->mik", Q, aff)
    tilt = np.where(ok[:, None], (X - fit).reshape(m, 8), np.nan)
    out = X.copy()
    out[ok] = fit[ok] + _lsmooth(tilt, ok.astype(np.float64), sig)[ok].reshape(-1, 4, 2)
    return out


def _fuse(A, F, log=None):
    """One path of corners through a shot from two kinds of measurement: A (frames x 4 x 2, NaN = none) where the
    print was found against the reference in each frame (right on average, but noisy on soft, melted frames), and
    F[i] how the picture moved from frame i-1 to i (homography from optical flow; precise from frame to frame, but
    it drifts when chained). The path follows the clip's own motion closely and the found poses only slowly, as far
    as they are noisy: least squares, repeated with lower weights for poses and motions far off."""
    m = len(A)
    valid = np.isfinite(A[:, 0, 0])
    if valid.sum() < 3:
        return A.copy(), 0.0, 0.0, 0.0
    A8 = A.reshape(m, 8)
    link = np.array([i > 0 and F[i] is not None for i in range(m)])
    # How far to trust each, from the data alone: the found poses jitter from frame to frame (second differences)
    # and, worse, swim around a smooth path; the motion's steps are compared with the found poses' steps (those
    # carry the found poses' frame-to-frame noise twice).
    s_hf = max(0.2, _rnoise(A8[valid]))
    As = _lsmooth(A8, valid.astype(np.float64), 4.0)
    s_a = max(s_hf, 1.4826 * float(np.median(np.linalg.norm((A8[valid] - As[valid]).reshape(-1, 4, 2), axis=2))))
    e = [((A[i] - A[i - 1]) - (_project(F[i], A[i - 1]) - A[i - 1])).ravel()
         for i in range(1, m) if link[i] and valid[i] and valid[i - 1]]
    if len(e) >= 3:
        s_e = 1.4826 * float(np.median(np.abs(np.concatenate(e))))
        s_r = math.sqrt(max(s_e ** 2 - 2 * s_hf ** 2, (0.25 * s_hf) ** 2, 0.05 ** 2))
    else:
        s_r = 10.0 * s_a
    lam = float(np.clip((s_a / s_r) ** 2, 0.01, 1000.0))
    sig_a, sig_r = s_a, s_r
    X = As.reshape(m, 4, 2).copy()                 # start: the found poses smoothed, gaps filled
    A0 = np.nan_to_num(A).reshape(m, 8)
    eye = np.eye(8)
    for it in range(4):
        D = np.zeros((m, 4, 2))
        for i in range(1, m):
            if link[i]:
                D[i] = _project(F[i], X[i - 1]) - X[i - 1]
        # The found poses correct where the print is, how big and turned (a similarity); its shape (shear, tilt)
        # they hardly touch: on soft frames that is what they get worst (the corners far from the print swing by
        # many pixels), and the motion from frame to frame carries it well.
        Psim = [_sim_projector(X[i]) for i in range(m)]
        ra = np.array([np.linalg.norm(Psim[i] @ (X[i].reshape(8) - A0[i])) / 2.0 if valid[i] else 0.0
                       for i in range(m)])
        rr = np.where(link, np.linalg.norm((X - np.roll(X, 1, axis=0)) - D, axis=2).max(1), 0.0)
        wa = valid / (1.0 + (ra / (2.5 * sig_a)) ** 2)
        wr = lam * link / (1.0 + (rr / (3.0 * sig_r)) ** 2)
        # where the motion is unknown, keep the speed of the neighbours, weakly
        for i in np.nonzero(~link[1:])[0] + 1:
            nb = [j for j in (i - 1, i + 1) if 0 < j < m and link[j]]
            if nb:
                D[i] = np.mean([D[j] for j in nb], axis=0)
                wr[i] = 0.25 * lam
        Dv = D.reshape(m, 8)
        Dg = [wa[i] * (Psim[i] + _SHAPE_PULL * (eye - Psim[i])) + 1e-6 * eye for i in range(m)]
        R = [Dg[i] @ A0[i] for i in range(m)]
        for i in range(1, m):
            Dg[i] = Dg[i] + wr[i] * eye
            Dg[i - 1] = Dg[i - 1] + wr[i] * eye
            R[i] = R[i] + wr[i] * Dv[i]
            R[i - 1] = R[i - 1] - wr[i] * Dv[i]
        X = _block_tridiag(Dg, [-wr[i] for i in range(m)], R).reshape(m, 4, 2)
    return X, lam, sig_a, sig_r


_SHAPE_PULL = 0.02                             # how much the found poses may correct the shape


def _sim_projector(Xi):
    """8 x 8 projector onto the corner movements a similarity (shift, turn, size) makes at the pose Xi (4 x 2)."""
    r = Xi - Xi.mean(0)
    B = np.stack([np.tile([1.0, 0.0], 4), np.tile([0.0, 1.0], 4), r.reshape(8),
                  np.stack([-r[:, 1], r[:, 0]], 1).reshape(8)], 1)
    Q, _ = np.linalg.qr(B)
    return Q @ Q.T


def _block_tridiag(Dg, off, R):
    """Solve the symmetric block-tridiagonal system with 8 x 8 diagonal blocks Dg[i], off-diagonal blocks off[i] x I
    between i-1 and i, right-hand sides R[i] (Thomas algorithm for blocks)."""
    m = len(Dg)
    C, d = [None] * m, [None] * m
    Mi = np.linalg.inv(Dg[0])
    C[0] = Mi * (off[1] if m > 1 else 0.0)
    d[0] = Mi @ R[0]
    for i in range(1, m):
        Mi = np.linalg.inv(Dg[i] - off[i] * C[i - 1])
        C[i] = Mi * (off[i + 1] if i + 1 < m else 0.0)
        d[i] = Mi @ (R[i] - off[i] * d[i - 1])
    x = [None] * m
    x[m - 1] = d[m - 1]
    for i in range(m - 2, -1, -1):
        x[i] = d[i] - C[i] @ x[i + 1]
    return np.array(x)


def _finish(Hs, conf, ref, parts, smooth, min_confidence, frame_shape, track_mask, log, dup_of=None, rel=None):
    """Smooth the corners over time within each shot (centred, no lag) over the frames that really change (repeated
    frames keep the pose of the one they repeat); unsure frames do not pull the others."""
    n = len(Hs)
    dup_of = dup_of or list(range(n))
    quad = ref.quad
    P = np.full((n, 4, 2), np.nan)
    for t in range(n):
        if Hs[t] is not None and conf[t] >= min_confidence:
            P[t] = _project(Hs[t], quad)
    Ps = smooth_corners(P, parts, dup_of, quad, smooth, log, rel)
    Hsm = [None] * n
    for t in range(n):
        if np.all(np.isfinite(Ps[t])):
            Hsm[t] = _norm(cv2.getPerspectiveTransform(quad, Ps[t].astype(np.float32)).astype(np.float64))
    good = sum(1 for t in range(n) if Hsm[t] is not None)
    log(f"Product Text Restore: print followed in {good} of {n} frames, mean alignment "
        f"{np.mean([c for c in conf if c > 0]) if any(c > 0 for c in conf) else 0:.2f}")
    return {"H": Hsm, "conf": conf, "quad": quad, "ref_shape": (ref.h, ref.w), "frame_shape": frame_shape,
            "shots": parts, "min_confidence": min_confidence, "track_mask": track_mask, "corners_found": P,
            "corners_placed": Ps}


# ------------------------------------------------------------------------------------------------ putting the print back
def _pictures(img, prt, dif, thr, size, inside):
    """Where the print is a picture and not lettering in one ink: a drawing, a photo, a seal, wide and of several tones.
    All of it is print there, its dark tones on a dark box too (taken for the box's own surface they turned a brown
    bird green). prt: the print of one polarity, dif: distance of every pixel to the reference's surface (Lab), thr: from
    where on it counts as print, inside: the label. Returns how much picture every pixel holds (0..1) or None."""
    def disc(r):
        return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    r1, r2 = max(1, round(0.012 * size)), max(2, round(0.02 * size))
    wide = cv2.morphologyEx(cv2.morphologyEx(prt, cv2.MORPH_CLOSE, disc(r1)), cv2.MORPH_OPEN, disc(r2))
    n, lab = cv2.connectedComponents(wide, connectivity=8)
    flat = cv2.erode(prt, np.ones((3, 3), np.uint8)) > 0       # without the mixed pixels at its edges
    colours, tones = _lab(img), np.zeros(n, bool)
    for k in range(1, n):
        v = colours[(lab == k) & flat]
        if len(v) >= (0.04 * size) ** 2:
            tones[k] = np.linalg.norm(np.percentile(v, 90, axis=0) - np.percentile(v, 10, axis=0)) > 25.0
    if not tones.any():
        return None
    region = _grow(tones[lab], r1)
    # A drawing wider than the window that takes letters away is surface in its own middle: of three cookies on a tin
    # only the rims counted as print, their golden middles stayed behind as a pale veil. What such a drawing encloses
    # and what has another colour than the label around it is the drawing, too.
    shut = cv2.morphologyEx(prt, cv2.MORPH_CLOSE, disc(r1))
    n_s, lab_s = cv2.connectedComponents(shut, connectivity=8)
    mine = np.zeros(n_s, bool)
    mine[np.unique(lab_s[tones[lab]])] = True
    mine[0] = False
    outline = mine[lab_s].astype(np.uint8)
    n_h, lab_h = cv2.connectedComponents(1 - outline, connectivity=4)
    edge = np.unique(np.concatenate([lab_h[0], lab_h[-1], lab_h[:, 0], lab_h[:, -1]]))
    held = (outline == 0) & ~np.isin(lab_h, edge)
    if held.any():
        clean = inside & (_grow(held | (prt > 0), r1) == 0)
        if clean.sum() > 100:
            far = np.linalg.norm(colours - _lab(_fill(img, clean, max(2.0, 0.025 * size))), axis=2)
            more = cv2.morphologyEx((held & (far > 2.0 * thr)).astype(np.uint8), cv2.MORPH_OPEN, disc(r2)) > 0
            if more.any():
                far = far * inside
                _, lab_d = cv2.connectedComponents((far > thr).astype(np.uint8), connectivity=8)
                region |= np.isin(lab_d, np.setdiff1d(lab_d[more], [0]))
                dif = np.where(_grow(region, r2), far, dif)
    return (region * np.clip((dif - thr) / thr, 0.0, 1.0)).astype(np.float32)


def _picture_light(plate, refw, sr_w, picture, scw):
    """The light a drawing on the label stands in, per colour channel, as a factor on what the label's surface shows
    (golden cookies out of a neutral packshot lay pale and greenish on a tin in candlelight). The clip's surface alone
    does not tell: a model often draws it in another shade. Light is what the clip's surface and its own drawing have in
    common, each against the reference: the smaller change of the two, none where they disagree. Returns three
    factors or None (a dark surface says nothing about colours)."""
    Q, (Lw, Lh), M, bgM = plate[:4]
    A = Q @ np.diag([1.0 / scw, 1.0 / scw, 1.0])
    m = cv2.warpPerspective(picture, A, (Lw, Lh), flags=cv2.INTER_LINEAR) > 0.95
    if m.sum() < 100:
        return None
    real, ground = (np.maximum(cv2.warpPerspective(x, A, (Lw, Lh), flags=cv2.INTER_LINEAR)[m].mean(0), 1e-3)
                    for x in (refw, sr_w))
    if ground.min() < 0.25:
        return None
    of_ground, of_drawing = bgM[m].mean(0) / ground, M[m].mean(0) / real
    a, b = of_ground - 1.0, of_drawing - 1.0
    light = 1.0 + np.where(a * b <= 0, 0.0, np.where(np.abs(a) < np.abs(b), a, b))
    return (light / np.maximum(of_ground, 1e-3)).astype(np.float32)


def _shades(img, prt, dif, half):
    """Parts of `prt` that are a shade in the reference's glass, not print: thick, pale and with edges far softer than the
    print's own (under the edge of the liquid in a bottle: 34 px thick, a quarter of the letters' contrast, its edge
    twice as wide as theirs; it came along as a dark spot beside the print). Thin faint strokes are small print. dif:
    distance to the surface, half: distance of each print pixel to its stroke's edge. Returns a mask."""
    lab = _lab(img)
    slope = np.sqrt(sum(cv2.Sobel(lab[..., c], cv2.CV_32F, dx, 1 - dx, ksize=3, scale=0.125) ** 2
                        for c in range(3) for dx in (0, 1)))
    k3 = np.ones((3, 3), np.uint8)
    rim = cv2.dilate(prt - cv2.erode(prt, k3), k3) > 0
    n, parts, st, _ = cv2.connectedComponentsWithStats(prt, connectivity=8)
    seen = []
    for k in range(1, n):
        x, y, w, h, a = st[k]
        if a < 6:
            continue
        at = (slice(max(0, y - 1), y + h + 1), slice(max(0, x - 1), x + w + 1))
        m = parts[at] == k
        edge = rim[at] & (cv2.dilate(m.astype(np.uint8), k3) > 0)
        far = float(np.percentile(dif[at][m], 85))
        seen.append((k, a, far, far / max(float(np.percentile(slope[at][edge], 70)), 1e-3), 2.0 * float(half[at][m].max())))
    out = np.zeros(prt.shape, bool)
    if len(seen) < 4:
        return out
    order = sorted(seen, key=lambda z: z[3])
    typical = order[int(np.searchsorted(np.cumsum([z[1] for z in order]), 0.5 * sum(z[1] for z in order)))]
    for k, a, far, wide, thick in seen:
        if wide > 1.7 * typical[3] and thick > 3.0 * typical[3] and far < 0.5 * typical[2]:
            out |= parts == k
    return out


def _pure_inks(img, surf, prt, half, floor, typ):
    """The print unmixed into its few pure inks. In a photo of a label a thin stroke is never the pure ink, it is
    already mixed with the glass or board around it; taken as an ink of its own (lighter), thin lines all but vanished
    on the clip's darker glass: half the contrast they have in the reference beside the bold line. The pure inks are
    the colours in the middle of the thickest strokes; a stroke whose colour lies on the way from the surface to one of
    them is that ink, thinner. half: distance of each print pixel to its stroke's edge. floor: how much the reference's
    bare surface varies (Lab), typ: how far its print is from it (Lab; what stands out less is a reflection, not an
    ink). Returns (share of ink, its colour, where that explains the picture) or None."""
    ridge = half[(prt > 0) & (half >= cv2.dilate(half, np.ones((3, 3), np.uint8)) - 1e-3)]
    if len(ridge) < 20:
        return None
    lab, surf_lab = _lab(img), _lab(surf)
    core = (prt > 0) & (half >= max(2.0, 0.8 * float(np.percentile(ridge, 85)))) & \
        (np.linalg.norm(lab - surf_lab, axis=2) >= 0.8 * typ)
    if core.sum() < 40:
        return None
    pts = lab[core].astype(np.float32)
    if len(pts) > 6000:
        pts = pts[:: len(pts) // 6000 + 1]
    crit = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.2)
    k = min(5, len(pts))
    cv2.setRNGSeed(1)
    _, which, mids = cv2.kmeans(pts, k, None, crit, 3, cv2.KMEANS_PP_CENTERS)
    inks = [mids[i] for i in np.argsort(-np.bincount(which.ravel(), minlength=k))
            if (which == i).sum() >= max(12, 0.02 * len(pts))]
    if not inks:
        return None
    rgb = cv2.cvtColor(np.float32(inks)[None], cv2.COLOR_LAB2RGB)[0]
    D = surf - img
    far_off = np.linalg.norm(lab - surf_lab, axis=2)
    share, colour = np.zeros(prt.shape, np.float32), np.zeros_like(img)
    best = np.zeros(prt.shape, np.float32)
    at = cv2.dilate(prt, np.ones((5, 5), np.uint8)) > 0
    for ink, lab_i in zip(rgb, inks):
        V = surf - ink
        far = np.linalg.norm(V, axis=2)
        c = (D * V).sum(2) / np.maximum(far ** 2, 1e-4)
        off = np.linalg.norm(_lab(np.clip(surf - np.clip(c, 0.0, 1.0)[..., None] * V, 0.0, 1.0)) - lab, axis=2)
        t = np.clip(floor / np.maximum(np.linalg.norm(surf_lab - lab_i, axis=2), 1.0), 0.0, 0.4)
        # the purest ink whose mix with the surface has the stroke's colour (gold is no thin cream)
        ok = at & (off <= np.maximum(4.0, 0.15 * far_off)) & (c > 0) & (far > best)
        share[ok] = np.clip((c - t) / (1.0 - t), 0.0, 1.0)[ok]
        colour[ok], best[ok] = ink, far[ok]
    return share, colour, best > 0


def _grad2(gray):
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3) / 8.0
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3) / 8.0
    return gx * gx + gy * gy


def softness(gray, region, reblur=1.5):
    """How soft the picture is around the print: Gaussian sigma (px) of its strongest edges. Reblur method: an edge
    of softness s keeps the share s / sqrt(s^2 + r^2) of its gradient energy when blurred once more by r, so sharp
    edges lose much, soft ones little. Measured on the strongest edges only. None if there are too few."""
    sel = region > 0
    if sel.sum() < 200:
        return None
    g0 = _grad2(gray)
    if not (g0[sel] > 1e-6).any():
        return None
    thr = np.percentile(g0[sel], 85)
    m = cv2.dilate(((g0 >= thr) & sel).astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
    m &= sel
    e0 = float(g0[m].sum())
    e1 = float(_grad2(cv2.GaussianBlur(gray, (0, 0), reblur))[m].sum())
    if e0 <= 1e-9:
        return None
    r = min(max(e1 / e0, 1e-3), 0.995)
    return float(reblur * r / math.sqrt(1 - r * r))


def _surface(img, mask, win):
    """The surface without its letters: a median over `win` pixels removes strokes of either polarity (dark print on
    glass, light print on a dark box); outside the mask the nearest inside colour is used, so the edge stays clean."""
    m = mask > 0.5
    if not m.any():
        return img
    src = img.copy()
    if not m.all():
        # fill outside with the mask's own colours (pushed outwards), not with the background around the product
        dist, idx = cv2.distanceTransformWithLabels(_u8(~m), cv2.DIST_L2, 3, labelType=cv2.DIST_LABEL_PIXEL)
        ys, xs = np.nonzero(m)
        lab_at = np.zeros(idx.max() + 1, np.int64)
        inside_idx = idx[m]
        lab_at[inside_idx] = np.arange(len(ys))
        nearest = lab_at[idx]
        src = img[ys[nearest], xs[nearest]].reshape(img.shape)
        src[m] = img[m]
    u = _u8(src)
    k = int(min(255, max(3, win | 1)))
    scale = 1.0
    if k > 61:                                     # big windows on a smaller copy (same result for a smooth surface)
        scale = 61.0 / k
        u = cv2.resize(u, (max(1, round(u.shape[1] * scale)), max(1, round(u.shape[0] * scale))),
                       interpolation=cv2.INTER_AREA)
        k = 61
    med = cv2.medianBlur(u, k).astype(np.float32) / 255.0
    med = cv2.GaussianBlur(med, (0, 0), max(1.0, k / 6.0))
    if scale != 1.0:
        med = cv2.resize(med, (img.shape[1], img.shape[0]), interpolation=cv2.INTER_LINEAR)
    return med


def _fill(img, valid, sigma):
    """Smooth surface from the valid pixels only (normalized convolution); holes (where the print is) are filled from
    further away, doubling the radius until everything is covered. The radii blend softly into each other: a hard
    switch leaves seams that show as patches behind the print."""
    v = valid.astype(np.float32)
    if v.sum() < 1:
        return np.broadcast_to(img.reshape(-1, img.shape[-1]).mean(0), img.shape).astype(np.float32).copy()
    ests, wts = [], []
    s = sigma
    for _ in range(7):
        den = _blur(v, s)
        ests.append(_blur(img * v[..., None], s) / np.maximum(den, 1e-4)[..., None])
        wts.append(np.clip((den - 0.03) / 0.12, 0.0, 1.0))
        if (den > 0.15).all():
            break
        s *= 2
    out = ests[-1]
    for est, w in zip(reversed(ests[:-1]), reversed(wts[:-1])):
        out = est * w[..., None] + out * (1.0 - w[..., None])
    return out


def _lab(img):
    return cv2.cvtColor(np.ascontiguousarray(img, np.float32), cv2.COLOR_RGB2Lab)


def _surface_fit(img, valid, light, iters=5):
    """A smooth surface through the valid pixels: per colour channel a quadratic in x and y, fitted again and again
    without the pixels that look like ink (darker than the fit by more than its own scatter; light print: lighter).
    Returns (surface, scatter of the surface pixels in L units) or (None, 0) with too few pixels."""
    h, w = img.shape[:2]
    ys, xs = np.nonzero(valid)
    if len(xs) < 60:
        return None, 0.0
    if len(xs) > 20000:
        pick = np.random.default_rng(0).choice(len(xs), 20000, replace=False)
        ys, xs = ys[pick], xs[pick]
    u, v = xs / max(w - 1, 1) - 0.5, ys / max(h - 1, 1) - 0.5
    A = np.stack([np.ones_like(u), u, v, u * u, u * v, v * v], 1)
    V = img[ys, xs].astype(np.float64)
    lumw = np.array([0.299, 0.587, 0.114])
    keep = np.ones(len(xs), bool)
    coef = None
    for _ in range(iters):
        if keep.sum() < 30:
            break
        coef = np.linalg.lstsq(A[keep], V[keep], rcond=None)[0]
        s = ((V - A @ coef) @ lumw) * 100.0          # + = lighter than the fit
        s = s if light else -s                       # + = looks like ink
        med = float(np.median(s[keep]))
        mad = 1.4826 * float(np.median(np.abs(s[keep] - med))) + 1e-6
        keep = s <= med + 2.5 * mad
    if coef is None:
        return None, 0.0
    gy, gx = np.mgrid[0:h, 0:w]
    gu, gv = gx / max(w - 1, 1) - 0.5, gy / max(h - 1, 1) - 0.5
    G = np.stack([np.ones_like(gu), gu, gv, gu * gu, gu * gv, gv * gv], -1)
    surf = np.clip(G @ coef, 0.0, 1.0).astype(np.float32)
    return surf, float(mad)


def _membrane(img, known, iters=40):
    """The unknown pixels as the smoothest surface through the known ones (a membrane: every unknown pixel the mean of
    its four neighbours), solved from coarse to fine. It meets the known pixels exactly and has no streaks, wedges or
    round spots (a fill propagating from the rim drew wedges, averaging down and up a pyramid left round spots)."""
    levels = [(img.astype(np.float32), known.astype(np.float32))]
    while min(levels[-1][1].shape) > 16:
        im, kn = levels[-1]
        acc, wt = cv2.pyrDown(im * kn[..., None]), cv2.pyrDown(kn)
        levels.append((acc / np.maximum(wt, 1e-6)[..., None], (wt > 0.5).astype(np.float32)))
    k4 = np.float32([[0.0, 0.25, 0.0], [0.25, 0.0, 0.25], [0.0, 0.25, 0.0]])
    est = None
    for im, kn in reversed(levels):
        fixed = kn[..., None] > 0
        if est is None:
            start = im[kn > 0].mean(0) if (kn > 0).any() else im.reshape(-1, im.shape[2]).mean(0)
            est = np.where(fixed, im, start[None, None, :]).astype(np.float32)
        else:
            est = np.where(fixed, im, cv2.pyrUp(est, dstsize=(im.shape[1], im.shape[0]))).astype(np.float32)
        for _ in range(iters):
            est = np.where(fixed, est, cv2.filter2D(est, -1, k4, borderType=cv2.BORDER_REPLICATE))
    return est.astype(np.float32)


EDGE = 0.03                                    # the restored print fades out over this share of the label's size at the area's edge
BEYOND = 0.08                                  # melted print is removed up to this share of the label's size outside it


def _grow(mask, r):
    """The mask grown by r pixels (by distance: quick for any r); r < 0 shrinks it."""
    m = (np.asarray(mask) > 0).astype(np.uint8)
    if r >= 0:
        return cv2.distanceTransform(1 - m, cv2.DIST_L2, 5) <= r if m.any() else m > 0
    return cv2.distanceTransform(m, cv2.DIST_L2, 5) > -r if not m.all() else m > 0


def _splines(n, k):
    """k cubic splines spread evenly over n pixels: (n, k)."""
    x = (np.arange(n) + 0.5) / n * (k - 3)
    u = np.abs(x[:, None] - (np.arange(k)[None, :] - 1))
    return np.where(u < 1, 2 / 3 - u * u + u ** 3 / 2, np.where(u < 2, (2 - u) ** 3 / 6, 0.0))


def _sheet(img, w, light, p=0.01, knots=10, stiff=0.02, rounds=14):
    """The surface behind print as one smooth sheet: cubic splines on a coarse grid, too few to follow letters. The fit
    lies on the clean pixels and, where print may be, on the lightest ones (light print: the darkest); darker pixels
    there count next to nothing. w: 1 = surface, 0 = leave out, between = there may be print. Returns the sheet in
    the picture's colours and how closely it follows the clean surface (0..1)."""
    h, wd = img.shape[:2]
    lum = np.float32([0.299, 0.587, 0.114])
    step = max(1, math.ceil(max(h, wd) / 320))         # a big label: every nth pixel (not averaged: gaps stay clean)
    im, ws = img[::step, ::step].astype(np.float64), w[::step, ::step]
    g = im @ lum * (-1.0 if light else 1.0)
    ky, kx = (max(4, min(knots, n // 4) + 3) for n in im.shape[:2])
    By, Bx = _splines(im.shape[0], ky), _splines(im.shape[1], kx)
    mul = lambda a, b, f=0: cv2.gemm(a, b, 1.0, None, 0.0, flags=f)    # one thread each: many shots at a time
    T1 = cv2.GEMM_1_T
    Gy = (By[:, :, None] * By[:, None, :]).reshape(len(By), -1)        # products of two splines along each axis
    Gx = (Bx[:, :, None] * Bx[:, None, :]).reshape(len(Bx), -1)
    Dy, Dx = np.diff(np.eye(ky), 2, axis=0), np.diff(np.eye(kx), 2, axis=0)
    bend = np.kron(Dy.T @ Dy, np.eye(kx)) + np.kron(np.eye(ky), Dx.T @ Dx)
    surely, maybe = ws >= 0.999, (ws > 0) & (ws < 0.999)
    ww = np.where(surely, 1.0, np.where(maybe, p, 0.0))
    s, coef = 0.01, None
    for r in range(rounds):
        N = mul(mul(Gy, ww, T1), Gx).reshape(ky, ky, kx, kx).transpose(0, 2, 1, 3).reshape(ky * kx, ky * kx)
        lam = stiff * max(float(ww.sum()), 1.0) / (ky * kx)
        rhs = np.stack([mul(mul(By, ww * im[..., c], T1), Bx).ravel() for c in range(3)], 1)
        ok, coef = cv2.solve(N + lam * (bend + 1e-6 * np.eye(ky * kx)), rhs, flags=cv2.DECOMP_CHOLESKY)
        if not ok:
            coef = cv2.solve(N + lam * (bend + 1e-3 * np.eye(ky * kx)), rhs, flags=cv2.DECOMP_SVD)[1]
        g_s = sum(mul(mul(By, coef[:, c].reshape(ky, kx)), Bx, cv2.GEMM_2_T) * float(lum[c]) for c in range(3))
        d = g - g_s * (-1.0 if light else 1.0)               # below 0: darker than the sheet
        if surely.sum() > 50:
            s = min(max(1.4826 * float(np.median(np.abs(d[surely]))), 0.004), 0.03)
        new = np.where(surely, 1.0 / (1.0 + (d / (4.0 * s)) ** 2) ** 2, 0.0)     # a finger at the edge: an outlier
        new = np.where(maybe, np.where(d > -s, 1.0, np.maximum(p, np.exp(-((d + s) / s) ** 2))), new)
        if r and float(np.abs(new - ww).mean()) < 1e-3:
            break
        ww = new
    fy, fx = _splines(h, ky), _splines(wd, kx)
    return np.dstack([mul(mul(fy, coef[:, c].reshape(ky, kx)), fx, cv2.GEMM_2_T) for c in range(3)]).astype(np.float32), s


def _label_surface(img, area, near, blocks, stroke_px, light, keep_out=None):
    """The label's own surface without its (melted) print. Between and beside the letters the clip shows its clean
    glass or board: a smooth sheet through that (_sheet) is the ground. What is darker than it near the print (light
    print: lighter) is melted print, wherever the model drew it. There, and on the print's blocks, the sheet takes
    over, moved by the small difference it has to the clean pixels around, so it meets them exactly. (Filled in from
    the hole's rim instead, flat wedges of beige, blue and grey ran across a glass bottle, and small print melted
    into a band left a grey box.) keep_out: something in front. Returns (surface, what was filled in)."""
    lum = np.float32([0.299, 0.587, 0.114])
    size, sign = math.sqrt(max(float(area.sum()), 1.0)), -1.0 if light else 1.0
    free = np.ones(area.shape, bool) if keep_out is None else ~keep_out
    # beyond the given area too: melted letters do not end at its edge
    room = _grow(area, BEYOND * size) & free
    near = near & room
    own = _grow(blocks, max(1.0, 0.8 * stroke_px))
    sheet, s = _sheet(img, np.where(near, 0.5, 1.0) * (room & _grow(area, 0.05 * size)), light)
    # the clip itself without anything as narrow as strokes (thick strokes: on a smaller copy)
    f = min(1.0, 4.0 / stroke_px)
    broad = cv2.resize(img, None, fx=f, fy=f, interpolation=cv2.INTER_AREA) if f < 1.0 else img
    k = 2 * max(2, int(round(2.5 * stroke_px * f))) + 1
    broad = cv2.morphologyEx(broad, cv2.MORPH_OPEN if light else cv2.MORPH_CLOSE,
                             cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    broad = cv2.resize(broad, img.shape[1::-1], interpolation=cv2.INTER_LINEAR) if f < 1.0 else broad
    # A clear shade or a light edge that runs on out of the print's surroundings (a bottle's shoulder, a finger) is the
    # clip's own, and the reference can have print on it. The sheet knows nothing of it and laid a pale cloud over
    # it: there the clip without its strokes is the ground. (Only a clear one: beside a reflection the glass can be 0.1
    # darker than the sheet, and melted letters touching it stayed as a grey smudge.)
    outside, clear = free & ~near, max(0.16, 8.0 * s)
    edge = np.zeros(area.shape, np.uint8)
    for off in ((sheet - broad) @ lum * sign > clear, (img - sheet) @ lum * sign > clear):
        off = cv2.morphologyEx((off & free).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        n_o, lab_o = cv2.connectedComponents(off, connectivity=4)
        runs = np.bincount(lab_o[outside], minlength=n_o) > (0.05 * size) ** 2
        runs[0] = False
        edge |= runs[lab_o]
    if edge.any():
        w = cv2.GaussianBlur((edge.astype(bool) & _grow(outside, 0.15 * size)).astype(np.float32), (0, 0),
                             max(1.0, 0.5 * stroke_px))[..., None]
        sheet = sheet * (1.0 - w) + broad * w
    # beside the print's own places only narrow dark shapes count (letters and lines drawn bolder or a little off):
    # the shade along a bottle's edge is broad
    thr = float(np.clip(1.5 * s, 0.012, 0.03))
    melted = ((sheet - img) @ lum * sign > thr) & near & (own | ((broad - img) @ lum * sign > thr))
    melted = cv2.morphologyEx(melted.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    # melted print hangs together with the print's blocks; a shadow or an edge that only starts nearby and runs on out
    # of the print's surroundings is the clip's own
    n_c, lab_c, st_c, _ = cv2.connectedComponentsWithStats(melted, connectivity=8)
    rim = near & (cv2.erode(near.astype(np.uint8), np.ones((3, 3), np.uint8)) == 0)
    total = np.maximum(st_c[:, cv2.CC_STAT_AREA], 1).astype(np.float64)
    touch = np.bincount(lab_c[own], minlength=n_c)
    out = np.bincount(lab_c[rim], minlength=n_c)
    keep = (touch >= 0.5 * total) | ((touch > 0) & (out <= 0.15 * np.sqrt(total) + 2))
    keep[0] = False
    fill = _grow((own & room) | keep[lab_c], 0.5 * stroke_px + 1)                # its soft rim as well
    fill = _grow(_grow(fill, max(1.0, 0.8 * stroke_px)), -max(1.0, 0.8 * stroke_px)).astype(np.uint8)
    n_h, lab_h, st_h, _ = cv2.connectedComponentsWithStats(1 - fill, connectivity=4)
    small = st_h[:, cv2.CC_STAT_AREA] < (0.12 * size) ** 2    # no islands of the clip left between the letters
    small[0] = False
    fill = ((fill > 0) | small[lab_h]) & room
    err = img - sheet
    lim = max(0.03, 5.0 * s)
    # The sheet is moved to meet the clip all around: beside a reflection the glass can get 0.1 darker within the width of
    # a line of print, and with only a small move allowed the new surface ended there in a light corner with a hard edge.
    far = max(0.15, lim)
    near_enough = free & (np.abs(err).max(2) < far)            # the clip's surface, not a finger

    def meet(hole):
        known = near_enough & ~hole
        if known.sum() < 50:
            return np.zeros_like(err)
        return np.clip(_membrane(err, known, 40 if known.size < 4e5 else 12), -far, far)
    # In a soft shot the letters' blur reaches further than what was found (up to 7 px with 3 px of blur): a thin dark
    # seam stayed around each block of print. The surface runs out as wide as the clip is soft; what differs there and
    # runs on beyond it (an edge, a finger) is not touched.
    rim = 2.2 * (softness(img @ lum, near.astype(np.uint8)) or 0.7)
    seam = _grow(fill, rim) & room
    left = (np.abs(err - meet(seam)).max(2) >= lim) & ~fill
    n_r, lab_r = cv2.connectedComponents(left.astype(np.uint8), connectivity=8)
    whole = np.maximum(np.bincount(lab_r.ravel(), minlength=n_r), 1)
    own_rest = np.bincount(lab_r[seam], minlength=n_r) > 0.7 * whole
    own_rest[0] = True
    fill |= seam & own_rest[lab_r]
    move = meet(fill)
    dist = cv2.distanceTransform(fill.astype(np.uint8), cv2.DIST_L2, 3)
    beta = np.clip(dist / max(1.5, 0.5 * stroke_px, rim), 0.0, 1.0)[..., None]
    return np.clip(img * (1.0 - beta) + (sheet + move) * beta, 0.0, 1.0).astype(np.float32), fill.astype(np.uint8)


def _shot_plate(fget, trk, shot, restore_mask, region_quad, block_w, scw, stroke_ref, light, ramp, dup_of,
                ref_gray=None, side=lambda job, todo: [job(x) for x in todo]):
    """The label of one shot as the clip draws it, every frame straightened onto it and the median taken (a finger
    passing by and letters that boil drop out), at about the size the label has in the frames. The clip's own melted
    print is removed once, on that one picture: the fill is then the same in every frame and cannot shimmer (filled
    per frame, the small print's block flickered by 6-10 grey levels from frame to frame). Returns (reference ->
    label, size, label, surface, what was filled in, the clip already draws the print right?) or None."""
    size_ref = math.sqrt(max(float(restore_mask.sum()), 1.0))
    ys, xs = np.nonzero(restore_mask > 0.5)
    if len(xs) == 0:
        return None
    pad = (BEYOND + 0.02) * size_ref
    bx0, by0, bx1, by1 = xs.min() - pad, ys.min() - pad, xs.max() + 1 + pad, ys.max() + 1 + pad
    s0, s1 = shot
    ts = [t for t in range(s0, s1) if trk["H"][t] is not None and ramp[t] > 0 and dup_of[t] == t]
    if len(ts) < 2:
        return None
    sizes = [math.sqrt(max(cv2.contourArea(_project(trk["H"][t], region_quad).astype(np.float32)), 1.0))
             for t in ts]
    q = float(np.median(sizes)) / max(1e-6, math.sqrt(max(cv2.contourArea(region_quad.astype(np.float32)), 1.0)))
    q = min(q, 1.0, math.sqrt(3.0e6 / max((bx1 - bx0) * (by1 - by0), 1.0)))
    Lw, Lh = max(8, int(math.ceil((bx1 - bx0) * q))), max(8, int(math.ceil((by1 - by0) * q)))
    Q = np.array([[q, 0, -bx0 * q], [0, q, -by0 * q], [0, 0, 1.0]])         # reference -> label space
    pick = ts if len(ts) <= 48 else [ts[i] for i in np.linspace(0, len(ts) - 1, 48).round().astype(int)]
    stack = np.empty((len(pick), Lh, Lw, 3), np.uint8)      # 8 bit: a big label 48 times over

    def straight(i):
        stack[i] = _u8(cv2.warpPerspective(fget(pick[i]), Q @ np.linalg.inv(trk["H"][pick[i]]), (Lw, Lh),
                                           flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE))
    side(straight, range(len(pick)))
    M = np.empty((Lh, Lw, 3), np.float32)

    def middle(y):
        M[y:y + 64] = np.median(stack[:, y:y + 64], axis=0) / 255.0
    side(middle, range(0, Lh, 64))
    del stack
    area_l = cv2.warpPerspective(restore_mask.astype(np.float32), Q, (Lw, Lh), flags=cv2.INTER_LINEAR) > 0.5
    Qw = Q @ np.diag([1.0 / scw, 1.0 / scw, 1.0])
    Qw_ref = (Q, (Lw, Lh))
    blocks_l = cv2.warpPerspective(block_w.astype(np.float32), Qw, (Lw, Lh), flags=cv2.INTER_LINEAR) > 0.5
    size_l = size_ref * q
    reach = max(3, round(0.1 * size_l))
    near_l = cv2.dilate(blocks_l.astype(np.uint8),
                        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * reach + 1, 2 * reach + 1))) > 0
    bgM, fillM = _label_surface(M, area_l, near_l, blocks_l, max(1.0, stroke_ref * q), light)
    _, kept, _ = _keep_good_print(M, ref_gray, Qw_ref, blocks_l, size_l, max(1.0, stroke_ref * q))
    crisp = None if kept else _clip_blur(M, ref_gray, Qw_ref, blocks_l, size_l)
    return Q, (Lw, Lh), M, bgM, fillM.astype(np.float32), bool(kept), crisp


def _clip_blur(M, ref_gray, Qs, blocks_l, size_l):
    """How much softer than the reference the clip itself draws this print: a Gaussian sigma in label pixels, or None.
    Read off the shot's median, at the part of the print the clip still draws right (a line, a logo, a big letter): each
    larger part is compared with the reference at growing blur. A part drawn right agrees best at little blur, a melted
    one only with a strongly blurred reference; so the sharpest part that agrees well shows how sharp the clip is here.
    The edges beside the print (a bottle's outline, a hand) are softer than a printed line and made small print pale."""
    if ref_gray is None:
        return None
    Q, size = Qs
    gM = _gray(M).astype(np.float32)
    gR = cv2.warpPerspective(cv2.GaussianBlur(ref_gray, (0, 0), max(0.3, 0.45 / Q[0, 0])), Q, size,
                             flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    n_c, lab_c, st_c, _ = cv2.connectedComponentsWithStats(blocks_l.astype(np.uint8), connectivity=8)
    big = [k for k in range(1, n_c) if st_c[k, cv2.CC_STAT_AREA] >= max(150, 0.01 * size_l ** 2)]
    steps = np.float32([0.0, 0.3, 0.5, 0.7, 0.9, 1.1, 1.4, 1.7, 2.1, 2.6, 3.2, 4.0])
    r = max(2, int(round(0.015 * size_l)))
    best = None
    for k in sorted(big, key=lambda k: -st_c[k, cv2.CC_STAT_AREA])[:8]:
        x, y, w, h = st_c[k, :4]
        pad = r + 14
        x0, y0, x1, y1 = max(0, x - pad), max(0, y - pad), min(size[0], x + w + pad), min(size[1], y + h + pad)
        m = cv2.dilate((lab_c[y0:y1, x0:x1] == k).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
        a = gM[y0:y1, x0:x1][m]
        a = a - a.mean()
        na = float((a * a).sum())
        if na < 1e-9:
            continue

        def like(B, dx, dy):
            b = cv2.warpAffine(B, np.float32([[1, 0, dx], [0, 1, dy]]), (B.shape[1], B.shape[0]), flags=cv2.INTER_CUBIC,
                               borderMode=cv2.BORDER_REPLICATE)[m]
            b = b - b.mean()
            return float((a * b).sum()) / math.sqrt(na * float((b * b).sum()) + 1e-12)
        R = gR[y0:y1, x0:x1]
        soft = [cv2.GaussianBlur(R, (0, 0), float(s)) if s else R for s in steps]
        at, step = (0.0, 0.0), max(1.0, r / 2.0)
        top = like(soft[6], 0, 0)
        while step >= 0.25:                       # where the part sits exactly
            moved = False
            for dx, dy in ((step, 0), (-step, 0), (0, step), (0, -step)):
                c = like(soft[6], at[0] + dx, at[1] + dy)
                if c > top and max(abs(at[0] + dx), abs(at[1] + dy)) <= 2 * r:
                    top, at, moved = c, (at[0] + dx, at[1] + dy), True
            if not moved:
                step /= 2
        cs = np.array([max(like(B, at[0] + dx, at[1] + dy) for dx, dy in ((0, 0), (.4, 0), (-.4, 0), (0, .4), (0, -.4)))
                       for B in soft])
        i = int(np.argmax(cs))
        if cs[i] < 0.8 or cs[i] - cs[-1] < 0.01:
            continue
        s = float(steps[i])
        if 0 < i < len(steps) - 1:                # between the steps
            xs, ys = steps[i - 1:i + 2].astype(np.float64), cs[i - 1:i + 2]
            A2 = np.polyfit(xs, ys, 2)
            if A2[0] < 0:
                s = float(np.clip(-A2[1] / (2 * A2[0]), xs[0], xs[2]))
        best = s if best is None else min(best, s)
    return None if best is None else max(best, 0.5)   # below that the median's own resampling decides


def _keep_good_print(M, ref_gray, Qs, blocks_l, size_l, stroke_l, good=0.75):
    """A shot whose print the clip already draws right (a close-up where the model kept even the small print) stays
    as it is: replacing it only made the small print softer and tinted. Per block of the reference's print, on the
    shot's median: correlation of the fine structure with the reference (a few pixels of room for a curved bottle),
    made as soft as the clip; the shot is kept when the median and the mean by area reach `good`. Measured (median, mean):
    three sharp close-ups of an H3 montage 0.84-0.98, 0.77-0.95 (kept; single small blocks at the curved sides down to
    0.27 although right); a box whose big print H3 kept but whose picture and small print it changed 0.77, 0.71
    (replaced). Small labels (120-250 pixels, clips of 268 to 1080 pixels width): right ones 0.86-0.97, 0.85-0.97, melted
    ones 0.54-0.71, 0.61-0.72; below 60 pixels melted ones reach 0.9 as well. One decision for the whole shot: kept and replaced blocks side by side did not fit
    together. Returns (keep mask, 1 if kept, blocks)."""
    Lh, Lw = M.shape[:2]
    keep = np.zeros((Lh, Lw), np.float32)
    if ref_gray is None:
        return keep, 0, 0
    Q, size = Qs
    gR = cv2.warpPerspective(ref_gray, Q, size, flags=cv2.INTER_AREA)
    gM = _gray(M).astype(np.float32)
    n_c, lab_c, st_c, _ = cv2.connectedComponentsWithStats(blocks_l.astype(np.uint8), connectivity=8)
    comps = [k for k in range(1, n_c) if st_c[k, cv2.CC_STAT_AREA] >= max(30, 0.0005 * Lw * Lh)]
    if not comps:
        return keep, 0, 0
    inside = lab_c > 0

    def band_e(g):
        b = cv2.GaussianBlur(g, (0, 0), 0.8) - cv2.GaussianBlur(g, (0, 0), 2.5)
        return float((b[inside] ** 2).mean())
    e_m = band_e(gM)
    extra = 0.0
    for x in (0.0, 0.7, 1.4, 2.1, 3.0, 4.0):
        extra = x
        if band_e(cv2.GaussianBlur(gR, (0, 0), x) if x else gR) <= 1.2 * e_m:
            break
    if size_l < 120 or extra > 1.0:
        # letters not resolved (a tiny or soft label): blurred blobs match whatever they say, so nothing is kept
        return keep, 0, len(comps)
    if size_l < 250:                              # a small label has to be right more clearly
        good = max(good, 0.80)
    if extra:
        gR = cv2.GaussianBlur(gR, (0, 0), extra)
    s2 = max(2.5, 0.03 * size_l)
    bM = cv2.GaussianBlur(gM, (0, 0), 0.8) - cv2.GaussianBlur(gM, (0, 0), s2)
    bR = cv2.GaussianBlur(gR, (0, 0), 0.8) - cv2.GaussianBlur(gR, (0, 0), s2)
    vals, areas = [], []
    sh = max(1, int(round(0.006 * size_l)))       # a little room: a curved bottle is not quite a plane at its sides
    for k in comps:
        m = lab_c == k
        best = -1.0
        for dy in (-2 * sh, -sh, 0, sh, 2 * sh):
            for dx in (-2 * sh, -sh, 0, sh, 2 * sh):
                bRs = np.roll(np.roll(bR, dy, axis=0), dx, axis=1)
                a, b = bM[m] - bM[m].mean(), bRs[m] - bRs[m].mean()
                best = max(best, float((a * b).sum() / math.sqrt((a * a).sum() * (b * b).sum() + 1e-12)))
        vals.append(best)
        areas.append(float(m.sum()))
    order = np.argsort(vals)
    cum = np.cumsum(np.asarray(areas)[order])
    wmed = float(np.asarray(vals)[order][np.searchsorted(cum, 0.5 * cum[-1])])
    v, share = np.asarray(vals), np.asarray(areas) / max(sum(areas), 1e-9)
    # the print as a whole clearly right, and no part of it melted (a big name can be right above melted small print)
    if wmed >= good and float((v * share).sum()) >= good and float(share[v < 0.4].sum()) <= 0.08:
        keep[:] = 1.0
        return keep, 1, len(comps)
    return keep, 0, len(comps)


def _from_plate(plate, fr, H, x0, y0, area, keep_out):
    """The shot's cleaned label laid into one frame: where the plate filled in melted print, its fill, elsewhere the
    frame itself. The fill follows this frame's light: as a whole (per colour channel) and from place to place, since a
    sheen wanders over a box that is being turned while the median stands still (a dark ring stood around the letters,
    up to 25 grey levels). What the frame differs by beside the print is carried in, widely averaged so that it
    cannot flicker. Returns (surface, filled mask)."""
    Q, (Lw, Lh), M, bgM, fillM = plate[:5]
    rh, rw = fr.shape[:2]
    A = np.array([[1, 0, -x0], [0, 1, -y0], [0, 0, 1.0]]) @ H @ np.linalg.inv(Q)  # label space -> this ROI
    bgw = cv2.warpPerspective(bgM, A, (rw, rh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    Mw = cv2.warpPerspective(M, A, (rw, rh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    fw = cv2.warpPerspective(fillM, A, (rw, rh), flags=cv2.INTER_LINEAR, borderValue=0)
    clean = area & (fw < 0.05) & ~keep_out
    gain = np.ones(3, np.float32)
    if clean.sum() > 50:
        gain = np.clip(np.median(fr[clean] / np.maximum(Mw[clean], 1e-3), axis=0), 0.7, 1.4).astype(np.float32)
        size = math.sqrt(max(float(area.sum()), 1.0))
        # edges count little: a frame line half a pixel off is no light
        gx, gy = (cv2.Sobel(_gray(Mw), cv2.CV_32F, dx, 1 - dx, ksize=3, scale=0.125) for dx in (1, 0))
        w = (clean & ~keep_out).astype(np.float32) / (1.0 + (gx * gx + gy * gy) / 0.01 ** 2)
        f = min(1.0, 160.0 / size)                 # on a small copy: only the wide course of the light is wanted
        small = (max(4, round(rw * f)), max(4, round(rh * f)))
        ws = cv2.resize(w, small, interpolation=cv2.INTER_AREA)
        ds = cv2.resize(np.clip(fr - Mw * gain, -0.2, 0.2) * w[..., None], small, interpolation=cv2.INTER_AREA)
        light, sure = np.zeros_like(ds), np.zeros(ws.shape, np.float32)
        for wide in (0.03, 0.08, 0.2):             # near where there is enough clean surface, else from further away
            sg = max(1.0, wide * size * f)
            have = cv2.GaussianBlur(ws, (0, 0), sg)
            take = np.clip(have / 0.15, 0.0, 1.0) * (1.0 - sure)
            light += cv2.GaussianBlur(ds, (0, 0), sg) / np.maximum(have, 1e-4)[..., None] * take[..., None]
            sure += take
        bgw = bgw * gain + cv2.resize(light, (rw, rh), interpolation=cv2.INTER_CUBIC)
    soft = cv2.GaussianBlur(fw, (0, 0), 1.0)[..., None]
    sf = fr * (1.0 - soft) + np.clip(bgw, 0.0, 1.0) * soft
    return sf.astype(np.float32), (fw > 0.5).astype(np.uint8)


def _global_map(src, dst, m, iters=3, trim=0.2, gain=False):
    """dst ~ a * src + b per channel over the mask, the worst-fitting share left out each round (a hand in front):
    the reference in the clip's colours as a whole. gain=True also returns the brightness gain."""
    w = m.copy()
    a, b = np.ones(3, np.float32), np.zeros(3, np.float32)
    for _ in range(iters):
        if w.sum() < 50:
            break
        for c in range(3):
            x, y = src[..., c][w], dst[..., c][w]
            vx = float(x.var())
            a[c] = float(np.clip(((x - x.mean()) * (y - y.mean())).mean() / max(vx, 1e-6), 0.3, 3.0)) if vx > 1e-6 else 1.0
            b[c] = float(y.mean() - a[c] * x.mean())
        res = np.abs(src * a + b - dst).sum(-1)
        w = m & (res <= np.percentile(res[m], 100 * (1 - trim)))
    if gain:
        return np.clip(src * a + b, 0, 1), float(np.float32([0.299, 0.587, 0.114]) @ a)
    return np.clip(src * a + b, 0, 1)


def _pyramid(img, mask):
    levels = [(img, mask)]
    while min(levels[-1][0].shape[:2]) > 64:
        i, m = levels[-1]
        size = (max(1, i.shape[1] // 2), max(1, i.shape[0] // 2))
        levels.append((cv2.resize(i, size, interpolation=cv2.INTER_AREA), cv2.resize(m, size, interpolation=cv2.INTER_AREA)))
    return levels


def _fine_fit(wimg, wmsk, fr, inside, size, strength):
    """Video models move edges and lines a little (a box drawn a bit wider, a line a bit lower). A smooth, capped
    optical-flow correction on the blurred layout moves the print there; letters stay rigid (the flow is smoothed
    over 12 % of the print's size). Off by default: on thin frame lines it can bend them."""
    m = inside > 0
    if m.sum() < 64:
        return wimg, wmsk
    s = max(1.0, 0.012 * size)

    def norm(img):
        g = cv2.GaussianBlur(_gray(img), (0, 0), s)
        mu, sd = g[m].mean(), g[m].std() + 1e-6
        return np.clip((g - mu) / sd * 40.0 + 128.0, 0, 255).astype(np.uint8)
    flow = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM).calc(norm(wimg), norm(fr), None)
    sig = max(2.0, 0.12 * size)
    fx = _masked_blur(flow[..., 0], inside, sig)
    fy = _masked_blur(flow[..., 1], inside, sig)
    mag = np.sqrt(fx * fx + fy * fy)
    k = np.minimum(1.0, 0.03 * size / (mag + 1e-6)) * strength
    h, w = inside.shape
    gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    mx, my = (gx - fx * k).astype(np.float32), (gy - fy * k).astype(np.float32)
    return (cv2.remap(wimg, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE),
            cv2.remap(wmsk, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0))


def render(frames, ref_img, trk, restore_mask=None, occluders=None, strength=1.0, lighting="light", print_size=0.05,
           margin=0.0, soften=1.0, fine_fit=0.0, area="label", edge_margin=2.0, feather=2.0, occlusion="auto",
           occlusion_threshold=20.0, progress=None, log=print, debug=None, inplace=False, keep_alphas=True,
           stats=None, workers=0):
    """Put the reference print onto the clip's own surface. Returns (frames, alpha masks, occlusion masks).
    frames: float32 0..1, or uint8 (a long or 4K clip: each frame is turned into floats only while it is worked on).
    inplace: write the result into `frames` (saves a second copy of the clip in memory). keep_alphas=False: no masks
    kept (None, None returned; saves 5 bytes per pixel and frame). stats: a dict that gets {"restored": frames,
    "kept": [(first, last + 1) of the shots whose print the clip already draws right], "front": frames with
    something in front}. workers: shots worked on at the same time (0 = half the processor's threads, at most 8).
    print_size: strokes up to this fraction of the print's size count as print (the median window).
    margin: + enlarges, - shrinks the area by this fraction of the print's size; 0 = automatic: an automatic product
    mask is pulled in by 7 % (the clip keeps its own product edges, frame lines, corners and a lid seen from above;
    models keep those, it is the small print that melts), a given mask is enlarged by 3 % (cleans up melted letters
    just outside the reference print).
    soften: the print is made as soft as the clip around it (1 = exactly, 0 = leave it sharp), at most as soft as
    the clip draws the part of this print that it got right.
    fine_fit: smooth non-rigid correction towards the clip's layout (0 = off).
    area: "label" (default) = the whole print area, the clip's melted print removed once per shot on the median of its
    straightened frames, shots the clip already prints right left alone; "print only" = the older patches around the
    reference's print; "whole area" = the whole masked area."""
    n, fh, fw = frames.shape[:3]
    auto = restore_mask is None and trk.get("track_mask_auto", False)
    if restore_mask is None:
        restore_mask = trk["track_mask"]
    if margin == 0:
        margin = -0.07 if auto else 0.03
    if margin != 0:
        g = max(1, round(abs(margin) * math.sqrt(float(restore_mask.sum()))))
        kern = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * g + 1, 2 * g + 1))
        restore_mask = (cv2.dilate if margin > 0 else cv2.erode)(restore_mask.astype(np.float32), kern)
        restore_mask = np.minimum(restore_mask, 1.0)
    light_blur = print_size
    ref = np.ascontiguousarray(ref_img, np.float32)
    pyr = _pyramid(ref, restore_mask.astype(np.float32))
    region_quad = _bbox_quad(restore_mask)
    ss = 2                                         # render at twice the size, then shrink: no moire on small letters
    dup_of = trk.get("dup_of") or list(range(n))
    out = frames if inplace else np.empty_like(frames)   # in place: frame t is only read again before it is written
    alphas = np.zeros((n, fh, fw), np.float32) if keep_alphas else None
    u8 = frames.dtype == np.uint8

    def fget(t, ys=slice(None), xs=slice(None)):  # one frame (or a part) as float32 0..1
        f = frames[t, ys, xs]
        return f.astype(np.float32) / 255.0 if u8 else f
    fronts = np.zeros((n, fh, fw), np.uint8) if keep_alphas else None    # what is really kept free
    shot_list = trk.get("shots", [(0, n)])
    conf = np.array([c if trk["H"][t] is not None else 0.0 for t, c in enumerate(trk["conf"])], np.float64)
    mc = trk["min_confidence"]
    # confidence ramp, smoothed over +-2 frames of the same shot so the print fades instead of popping (never across
    # a cut: next to a shot without the print its first frames showed the melted letters through); never on an
    # unsure frame
    ramp = np.clip((conf - mc) / 0.08, 0, 1)
    for s0, s1 in shot_list:
        ramp[s0:s1] = np.convolve(np.pad(ramp[s0:s1], 2, mode="edge"), np.ones(5) / 5, mode="valid")
    ramp[conf < mc] = 0.0

    def roi_of(t):
        H = trk["H"][t]
        q = _project(H, region_quad)
        size = math.sqrt(max(cv2.contourArea(q.astype(np.float32)), 1.0))
        pad = int(6 + 3 * feather + edge_margin + (BEYOND * size if area == "label" else 0.0))
        x0, y0 = np.floor(q.min(0)).astype(int) - pad
        x1, y1 = np.ceil(q.max(0)).astype(int) + pad
        return size, max(0, x0), max(0, y0), min(fw, x1), min(fh, y1)

    # how soft the clip is around the print (its strongest edges outside the print), smoothed over +-4 frames
    soft = np.full(n, np.nan)

    calm = np.full(n, np.nan)                       # the same for the shot as a whole

    def measure_softness(s0, s1, side):
        lowest = pyr[-1][1]

        def one(t):
            size, x0, y0, x1, y1 = roi_of(t)
            e = round(0.12 * size)                  # look a bit further around the print than the paste area
            x0, y0, x1, y1 = max(0, x0 - e), max(0, y0 - e), min(fw, x1 + e), min(fh, y1 + e)
            if x1 - x0 < 8 or y1 - y0 < 8:
                return
            kk = len(pyr) - 1
            D = np.diag([2.0 ** kk, 2.0 ** kk, 1.0])
            Tm = np.array([[1, 0, -x0], [0, 1, -y0], [0, 0, 1]], np.float64)
            pm = cv2.warpPerspective(lowest, Tm @ trk["H"][t] @ D, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR)
            d = max(3, round(0.04 * size))
            ring = cv2.dilate((pm > 0.5).astype(np.uint8), np.ones((2 * d + 1, 2 * d + 1), np.uint8)) == 0
            # a wider window than the ROI pad: take the frame around it too
            soft[t] = softness(_gray(fget(t, slice(y0, y1), slice(x0, x1))), ring.astype(np.uint8)) or np.nan
        side(one, [t for t in range(s0, s1) if trk["H"][t] is not None and ramp[t] > 0 and dup_of[t] == t])
        v = soft[s0:s1].copy()
        for t in range(s0, s1):
            w = soft[max(s0, t - 4):min(s1, t + 5)]
            w = w[np.isfinite(w)]
            v[t - s0] = np.median(w) if len(w) else np.nan
        soft[s0:s1] = v
        if np.isfinite(v).any():
            calm[s0:s1] = np.nanmedian(v)

    # The reference side once, in the reference (stable over time; per frame it is only warped along): where the
    # print is (pixels that clearly differ from the reference's wide surroundings), blocks of small text closed into
    # solid areas, the reference's surface without the print, and how much print each pixel holds.
    size_ref = math.sqrt(max(float(restore_mask.sum()), 1.0))
    scw = min(1.0, 700.0 / size_ref)
    wsz = (max(8, round(ref.shape[1] * scw)), max(8, round(ref.shape[0] * scw)))
    refw = cv2.resize(ref, wsz, interpolation=cv2.INTER_AREA)
    mw = (cv2.resize(restore_mask.astype(np.float32), wsz, interpolation=cv2.INTER_AREA) > 0.5).astype(np.float32)
    szw = size_ref * scw
    wide = _surface(refw, mw, max(5, int(3 * light_blur * szw) | 1))
    dif0 = np.linalg.norm(_lab(refw) - _lab(wide), axis=2)
    p95 = float(np.percentile(dif0[mw > 0], 95)) if (mw > 0).any() else 30.0
    # threshold from the reference's own contrast (a soft reference has faint small print)
    thr_w = float(np.clip(0.3 * p95, 5.0, 10.0))
    looks = dif0 > thr_w                            # looks like print, beyond the area's edge as well
    # one polarity: ink on glass is darker than its surface; a highlight in the reference's glass is lighter and is
    # not print (unless strongly coloured, like a blue line). Light print on a dark box: the other way round.
    lab_w, lab_s = _lab(refw), _lab(wide)
    dl = lab_w[..., 0] - lab_s[..., 0]
    chroma = np.linalg.norm(lab_w[..., 1:] - lab_s[..., 1:], axis=2)
    strong = (dif0 > 0.6 * p95) & (mw > 0)
    if strong.sum() > 50:
        light_share = float((dl[strong] > 0).mean())
        if light_share < 0.25:
            looks &= (dl < 0) | (chroma > 32)
        elif light_share > 0.75:
            looks &= (dl > 0) | (chroma > 32)
    prt_w = (looks & (mw > 0)).astype(np.uint8)
    picture = _pictures(refw, prt_w, dif0 * (mw > 0), thr_w, szw, mw > 0)
    alone = prt_w if picture is None else prt_w * (picture == 0).astype(np.uint8)
    shade = _shades(refw, alone, dif0, cv2.distanceTransform(alone, cv2.DIST_L2, 3))
    if shade.any():
        shade = _grow(shade, 0.01 * szw + 2) & ((alone == 0) | shade)
        prt_w = np.where(shade, 0, prt_w).astype(np.uint8)
    if picture is not None:
        prt_w = np.maximum(prt_w, picture > 0).astype(np.uint8)
    clw = max(3, round(0.025 * szw)) | 1
    block_w = cv2.morphologyEx(prt_w, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (clw, clw)))
    # the print's typical stroke width (reference pixels): twice the distance to the stroke edge on its centre lines
    dt_w = cv2.distanceTransform(prt_w, cv2.DIST_L2, 3)
    ridge = (dt_w > 0) & (dt_w >= cv2.dilate(dt_w, np.ones((3, 3), np.uint8)) - 1e-3)
    stroke_ref = (2.0 * float(np.median(dt_w[ridge])) / scw) if ridge.any() else 0.01 * size_ref
    sr_w = _fill(refw, (mw > 0) & (cv2.dilate(block_w, np.ones((3, 3), np.uint8)) == 0), max(2.0, light_blur * szw * 0.5))
    dist_w = np.linalg.norm(_lab(refw) - _lab(sr_w), axis=2)
    typ = max(8.0, float(np.percentile(dist_w[prt_w > 0], 60)) if prt_w.any() else 30.0)
    # how much the reference's own surface varies away from its print (glass with a hand and lights behind it):
    # differences up to that are not print and must not travel along onto the clip's surface as patches
    surf_px = (mw > 0) & (cv2.dilate(block_w, np.ones((5, 5), np.uint8)) == 0)
    t0 = min(float(np.percentile(dist_w[surf_px], 80)) if surf_px.sum() > 100 else 0.0, 0.4 * typ)
    cover_w = np.clip((dist_w - t0) / max(typ - t0, 1.0), 0.0, 1.0)
    inks = _pure_inks(refw, sr_w, prt_w if picture is None else prt_w * (picture == 0).astype(np.uint8), dt_w, t0, typ)
    if inks is not None:                            # else (a photo printed on the box, one flat colour): as it was
        cover_w = np.where(inks[2], inks[0], cover_w).astype(np.float32)
    if picture is not None:
        cover_w = np.where(picture > 0, picture, cover_w).astype(np.float32)
    cover_w = np.where(shade, 0.0, cover_w).astype(np.float32)
    if area == "label":
        # Print that lies in the outer strip where the restored print fades out (a frame line along a box's edge) stays
        # the clip's own: it would be taken out of the clip and come back half transparent.
        fade = np.clip(cv2.distanceTransform((mw > 0.5).astype(np.uint8), cv2.DIST_L2, 3) / max(1.0, EDGE * szw), 0.0, 1.0)
        n_b, lab_b = cv2.connectedComponents(block_w, connectivity=8)
        on = prt_w > 0
        weight = np.bincount(lab_b[on], fade[on], minlength=n_b) / np.maximum(np.bincount(lab_b[on], minlength=n_b), 1)
        faded = weight < 0.6
        faded[0] = False
        # A line that the area's edge cuts through counts as a whole (the frame on a tin: taken out of the clip all
        # around, it came back in pieces, two corners were missing).
        n_l, lab_l = cv2.connectedComponents((looks & _grow(mw, 2.0 * BEYOND * szw)).astype(np.uint8), connectivity=8)
        there = np.maximum(np.bincount(lab_l.ravel(), minlength=n_l), 1)
        cut = (np.bincount(lab_l[mw <= 0], minlength=n_l) > 0.02 * there) & \
            (np.bincount(lab_l.ravel(), (fade * (mw > 0)).ravel(), minlength=n_l) < 0.85 * there)
        cut[0] = False
        cut = cut[lab_l] & on
        if faded.any() or cut.any():
            off = faded[lab_b] | _grow(cut, 0.01 * szw + 1) & ((prt_w == 0) | cut)
            block_w, prt_w = np.where(off, 0, block_w).astype(np.uint8), np.where(off, 0, prt_w).astype(np.uint8)
            cover_w = np.where(_grow(off, 0.01 * szw + 2) & (block_w == 0), 0.0, cover_w).astype(np.float32)
    maps_a = np.ascontiguousarray(sr_w, np.float32)
    maps_b = np.ascontiguousarray(np.dstack([cover_w, block_w, prt_w] + ([] if picture is None else [picture])), np.float32)
    maps = [(maps_a, maps_b)]                       # half, quarter ... for small labels (thin strokes flicker without)
    while min(maps[-1][0].shape[:2]) > 64:
        maps.append(tuple(cv2.pyrDown(x) for x in maps[-1]))
    # The ink's colour: unmixing a thin stroke from the reference's surface (cover x ink + (1 - cover) x surface) tints
    # it with whatever lies behind (a pink hand behind the glass gave pink small print). Every print pixel takes the
    # colour of the nearest solid ink pixel instead, a thin stroke without a solid core the shot's typical ink colour.
    solid = (cover_w > 0.85) & (prt_w > 0)
    of_ink = refw
    if inks is not None:                            # explained strokes: their pure ink, thin ones too
        solid |= inks[2] & (cover_w > 0.3) & (prt_w > 0)
        of_ink = np.where(inks[2][..., None], inks[1], refw)
    ink_col_w = None
    typical = None
    if solid.sum() > 20:
        typical = np.median(of_ink[solid], axis=0).astype(np.float32)
        dist, lab_n = cv2.distanceTransformWithLabels((~solid).astype(np.uint8), cv2.DIST_L2, 5,
                                                      labelType=cv2.DIST_LABEL_PIXEL)
        cols = of_ink[solid]                        # zero pixels are labelled 1..N in raster order
        ink_col_w = cols[np.clip(lab_n - 1, 0, len(cols) - 1)].astype(np.float32)
        far = dist > max(2.0, 0.012 * szw)
        ink_col_w[far] = typical
        if picture is not None:
            ink_col_w[picture > 0] = refw[picture > 0]
        ink_col_w = np.ascontiguousarray(ink_col_w, np.float32)
    S_w_inv = np.linalg.inv(np.diag([scw, scw, 1.0]))
    lum = np.float32([0.299, 0.587, 0.114])
    light_print = bool(prt_w.any() and np.median((refw @ lum)[prt_w > 0]) > np.median((sr_w @ lum)[prt_w > 0]) + 0.05)

    ref_gray = _gray(ref).astype(np.float32)

    def work(t, plate, k_now, only_k=False):
        """The print for frame t: (x0, y0, x1, y1, picture, mask, sure in front, maybe in front) or None. Nothing is
        written yet: what is in front is decided together with the frames around it. k_now: the brightness of light
        print. only_k: return just this frame's own value for that."""
        H = trk["H"][t]
        if H is None or ramp[t] <= 0:
            return None
        size, x0, y0, x1, y1 = roi_of(t)
        if x1 - x0 < 4 or y1 - y0 < 4:
            return None
        rw, rh = x1 - x0, y1 - y0
        T = np.array([[ss, 0, -x0 * ss], [0, ss, -y0 * ss], [0, 0, 1]], np.float64)
        Hroi = T @ H                                # reference -> supersampled region of interest
        scale = ss * size / math.sqrt(max(float(restore_mask.sum()), 1.0))
        k = int(min(len(pyr) - 1, max(0, math.floor(math.log2(1.0 / max(scale, 1e-6))))))
        lvl_img, lvl_msk = pyr[k]
        D = np.diag([2.0 ** k, 2.0 ** k, 1.0])
        M = Hroi @ D
        wimg = cv2.warpPerspective(lvl_img, M, (rw * ss, rh * ss), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        wmsk = cv2.warpPerspective(lvl_msk, M, (rw * ss, rh * ss), flags=cv2.INTER_LINEAR, borderValue=0)
        wimg = cv2.resize(wimg, (rw, rh), interpolation=cv2.INTER_AREA)
        wmsk = cv2.resize(wmsk, (rw, rh), interpolation=cv2.INTER_AREA)
        fr = fget(t, slice(y0, y1), slice(x0, x1))
        inside = (wmsk > 0.5).astype(np.float32)
        if inside.sum() < 16:
            return None
        # the reference-side maps, warped like the print
        Mw = Hroi @ S_w_inv
        kw = int(min(len(maps) - 1, max(0, math.floor(math.log2(max(szw / (ss * size), 1e-6))))))
        lvl_a, lvl_b = maps[kw]
        Ml = Mw @ np.diag([2.0 ** kw, 2.0 ** kw, 1.0])
        sr = cv2.resize(cv2.warpPerspective(lvl_a, Ml, (rw * ss, rh * ss), flags=cv2.INTER_LINEAR,
                                            borderMode=cv2.BORDER_REPLICATE), (rw, rh), interpolation=cv2.INTER_AREA)
        mb = cv2.resize(cv2.warpPerspective(lvl_b, Ml, (rw * ss, rh * ss), flags=cv2.INTER_LINEAR, borderValue=0),
                        (rw, rh), interpolation=cv2.INTER_AREA)
        cover, block, prt = mb[..., 0], (mb[..., 1] > 0.5).astype(np.uint8), (mb[..., 2] > 0.5).astype(np.uint8)
        drawn = mb[..., 3:] if mb.shape[2] > 3 else None
        ink_col = None
        if ink_col_w is not None:
            ink_col = cv2.resize(cv2.warpPerspective(ink_col_w, Mw, (rw * ss, rh * ss), flags=cv2.INTER_NEAREST,
                                                     borderMode=cv2.BORDER_REPLICATE), (rw, rh),
                                 interpolation=cv2.INTER_AREA)
        if soften > 0 and np.isfinite(soft[t]):
            own = softness(_gray(wimg), (inside > 0).astype(np.uint8)) or 0.7
            extra = math.sqrt(max(soft[t] ** 2 - own ** 2, 0.0))
            if plate is not None and plate[6] is not None:
                # no softer than the clip draws the best part of this print itself; more in a frame blurred by motion
                here = plate[6] * size / max(size_ref * plate[0][0, 0], 1.0)
                extra = min(extra, math.sqrt(here ** 2 + max(soft[t] ** 2 - calm[t] ** 2, 0.0)))
            extra *= soften
            if extra > 0.3:                         # the print and its coverage equally soft
                wimg = cv2.GaussianBlur(wimg, (0, 0), extra)
                cover = cv2.GaussianBlur(cover, (0, 0), extra)
        if fine_fit > 0:
            wimg, wmsk = _fine_fit(wimg, wmsk, fr, inside, size, fine_fit)
            inside = (wmsk > 0.5).astype(np.float32)
            if inside.sum() < 16:
                return None
        cover = cover[..., None]
        # Only the print moves over: the clip keeps its own surface (colour, light, glass, blur) and only its melted
        # letters are swapped. The clip's surface = the picture without the print, filled in from the pixels around
        # it, the print area generously enlarged (melted or slightly shifted letters are left out too). Twice: the
        # second time also without what turned out to be in front (a hand), so it does not tint the surface.
        so = max(1.5, 0.015 * size)
        occ = np.zeros((rh, rw), np.uint8)
        dd = max(2, round(0.02 * size))
        ell = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * dd + 1, 2 * dd + 1))
        hole = cv2.dilate(block, ell)
        sig_s = max(2.0, light_blur * size * 0.5)
        if only_k:
            near = (hole > 0) & (inside > 0)
            if not near.any() or not prt.any():
                return None
            pf, pw = np.percentile((fr @ lum)[near], 97), np.percentile((wimg @ lum)[prt > 0], 97)
            return float(np.clip(pf / max(pw, 0.05), 0.6, 1.4))
        # In front of the print (a hand): compared with the reference itself, matched once to the clip's colours as
        # a whole (not with the clip's own surface estimate, which a hand reaching over the edge would colour). It
        # only counts where it hides the print: there the clip has none of the print's structure, while melted
        # letters keep their lines in the right places (a transparent bottle in front of a hand is skin-coloured
        # everywhere, and its melted print differs from the real one, but it is still print to be replaced).
        # Start: skin or a very strong difference over hidden print; from there it grows as far as the clip keeps
        # differing (a finger reaching out over the surface).
        occ = np.zeros((rh, rw), np.uint8)
        d = max(1, round(0.01 * size))
        cand_d = np.zeros((rh, rw), np.uint8)
        if occlusion == "auto":
            fb = _masked_blur(fr, inside, so).astype(np.float32)
            expected, gain = _global_map(_masked_blur(wimg, inside, so).astype(np.float32), fb, inside > 0, gain=True)
            de = np.linalg.norm(_lab(fb) - _lab(expected), axis=2)
            ycc = cv2.cvtColor(_u8(fb), cv2.COLOR_RGB2YCrCb)
            skin = ((ycc[..., 1] >= 133) & (ycc[..., 1] <= 180) & (ycc[..., 2] >= 77) & (ycc[..., 2] <= 135) &
                    (ycc[..., 0] > 50))
            raw = ((de > occlusion_threshold) & (inside > 0)).astype(np.uint8)
            weak = ((de > 0.5 * occlusion_threshold) & (inside > 0)).astype(np.uint8)
            # the print's lines (letters blur into lines at this scale, so melted ones still line up)
            s1, s2, sw = max(1.0, 0.01 * size), max(3.0, 0.04 * size), max(3.0, 0.05 * size)
            gc, gr = fr @ lum, wimg @ lum
            hc = cv2.GaussianBlur(gc, (0, 0), s1) - cv2.GaussianBlur(gc, (0, 0), s2)
            hr = cv2.GaussianBlur(gr, (0, 0), s1) - cv2.GaussianBlur(gr, (0, 0), s2)
            ec, er = _masked_blur(hc * hc, inside, sw), _masked_blur(hr * hr, inside, sw)
            ncc = _masked_blur(hc * hr, inside, sw) / np.sqrt(np.maximum(ec * er, 1e-12))
            ratio = np.sqrt(np.maximum(ec, 0) / np.maximum(er * max(abs(gain), 0.2) ** 2, 1e-12))
            pa = np.zeros((rh, rw), bool)
            if block.any():
                pa = (hole > 0) & (inside > 0) & (er > 0.1 * float(np.percentile(er[block > 0], 75)))
            # hidden = the print's fine structure is gone (a finger in front). Letters that are only different (melted,
            # or drawn mirrored by the model) still have their structure: skin shining through a glass bottle behind
            # such letters made a third of the print "covered" in a whole shot.
            hidden = pa & ((ratio < 0.3) | ((ncc < 0.2) & (ratio < 0.6)))

            def big_parts(m, min_side):
                m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
                n_s, lab_s, st_s, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
                big = [k for k in range(1, n_s) if st_s[k, cv2.CC_STAT_AREA] >= (min_side * size) ** 2]
                return np.isin(lab_s, big).astype(np.uint8) if big else np.zeros_like(m)
            # candidates: everything skin-coloured or strongly different, grown; sure: the candidates that hide the
            # print. A candidate is used where sure ones are found in neighbouring frames too (the gate can miss a
            # frame, a false alarm on a melted print is never sure).
            cseed = big_parts((raw * (skin | (de > 2.2 * occlusion_threshold))).astype(np.uint8), 0.03)
            cand = np.zeros((rh, rw), np.uint8)
            if cseed.any():
                n_lab, lab_weak = cv2.connectedComponents(weak, connectivity=8)
                for kq in np.unique(lab_weak[cseed > 0]):
                    if kq == 0:
                        continue
                    comp = lab_weak == kq
                    cand[comp] = 1
                    over = int((comp & pa).sum())
                    # mostly hidden where it lies over the print; otherwise it ran on into visible (melted) letters
                    if over > 0 and (comp & hidden).sum() >= max(0.5 * over, (0.03 * size) ** 2):
                        occ[comp] = 1
            occ = cv2.dilate(occ, np.ones((2 * d + 1, 2 * d + 1), np.uint8))
            cand_d = cv2.dilate(cand, np.ones((2 * d + 1, 2 * d + 1), np.uint8))
            if debug is not None:
                debug[t] = {"de_max": float(de[inside > 0].max()), "raw": int(raw.sum()), "pa": int(pa.sum()),
                            "hidden": int(hidden.sum()), "cand": int(cand.sum()), "occ": int(occ.sum()),
                            "inside": int(inside.sum()), "size": round(size, 1)}
        # The clip's surface behind the print: a smooth (quadratic) surface through the area's pixels with melted
        # print as outliers, plus the local deviations of clean pixels next to it, limited. Filling from whatever
        # pixels are left between melted letters spread single dark spots into round smudges behind the letters.
        occ_d = cv2.dilate(occ, np.ones((2 * d + 1, 2 * d + 1), np.uint8))
        use = inside * (1 - occ_d)
        if area == "label":
            reach = max(3, round(0.1 * size))
            near_print = cv2.dilate(block, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * reach + 1, 2 * reach + 1)))
            stroke_px = max(1.0, stroke_ref * size / size_ref)
            if plate is not None:
                sf, ink = _from_plate(plate, fr, H, x0, y0, inside > 0, occ_d > 0)
            else:
                sf, ink = _label_surface(fr, inside > 0, near_print > 0, block > 0, stroke_px, light_print, occ_d > 0)
            ink = ink.astype(np.float32)
        else:
            sf = None
        base, spread = _surface_fit(fr, (use > 0) & (hole == 0), light_print) if sf is None else (sf, 1.0)
        if base is None:
            base, spread = _fill(fr, (use > 0) & (hole == 0), sig_s), 2.0
        l_base = _lab(base)[..., 0]
        l_clip = _lab(cv2.GaussianBlur(fr, (0, 0), 1.0))[..., 0]
        depth = (l_clip - l_base) if light_print else (l_base - l_clip)
        # The clip's own melted print often runs wider than the real one (bolder letters, small text drawn as dark
        # bars, a line a little off). Near the real print it is swapped for the clip's surface too; otherwise it
        # stays as smudges around the restored letters. Melted print = clearly darker (light print: lighter) than
        # the surface, measured against how deep the clip's print is.
        if sf is None:
            reach = max(3, round(0.1 * size))
            near_print = cv2.dilate(block, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * reach + 1, 2 * reach + 1)))
        sel = (prt > 0) & (inside > 0)
        typ_c = float(np.percentile(depth[sel], 90)) if sel.sum() > 20 else 10.0
        thr_i = float(np.clip(0.3 * typ_c, max(3.0, 2.5 * spread), 12.0))
        if sf is None:
            ink = np.clip((depth - 0.4 * thr_i) / (0.6 * thr_i), 0.0, 1.0)
            ink *= ((inside > 0) & (near_print > 0) & (occ_d == 0))
            if light_print:                         # a finger on a dark box is lighter than it too: not ink
                ink *= (cand_d == 0)
            ink = cv2.morphologyEx(ink.astype(np.float32), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
            ink = cv2.dilate(ink, np.ones((2 * d + 1, 2 * d + 1), np.uint8))   # its soft rim as well
            clean = (use > 0) & (hole == 0) & (ink < 0.05) & (np.abs(depth) <= max(2.5 * spread, 2.0))
            dev = _fill(fr - base, clean, 2.0 * sig_s) if clean.any() else np.zeros_like(fr)
            lim = max(1.5 * spread, 1.5) / 100.0   # L units -> 0..1
            sf = np.clip(base + np.clip(dev, -lim, lim), 0.0, 1.0)
        else:
            clean = ink < 0.05
        if lighting == "add":                       # the difference to the reference surface, on the clip's surface
            relit = sf + (wimg - sr)
        else:
            # the print in its own colours, the rest the clip's surface (models often draw the surface in a different
            # shade, which says nothing about the light). The print's brightness follows the clip's own (melted)
            # print: for light print its brightest values against the reference's, smoothed over the shot; dark ink
            # stays as it is. Unmixing: a reference pixel is cover x ink + (1 - cover) x its surface; that surface
            # share is swapped for the clip's (no pink of a hand behind the reference's glass on the clip's bottle).
            # Where the reference has (almost) no print, nothing of it comes along: its ink is taken only where the
            # cover is clear, so the reference's own glass, shadows and lights between the letters stay behind.
            ink_ref = np.clip((wimg - (1 - cover) * sr) / np.maximum(cover, 0.3), 0.0, 1.0)
            if ink_col is not None:                 # solid strokes keep their own pixels, thin ones the ink colour
                solid_w = np.clip((cover - 0.6) / 0.3, 0.0, 1.0)   # cover already has its channel axis
                ink_ref = solid_w * ink_ref + (1.0 - solid_w) * ink_col
            if not light_print:                     # where the clip's product is darker, its ink is darker as well
                wide_s = max(2.0, 0.08 * size)
                shade = _masked_blur(sf @ lum, inside, wide_s) / np.maximum(_masked_blur(sr @ lum, inside, wide_s), 0.05)
                shade = np.clip(shade, 0.55, 1.0)[..., None]
                if drawn is not None and plate is not None and plate[7] is not None:
                    tint = _masked_blur(sf, inside, wide_s) / np.maximum(_masked_blur(sr, inside, wide_s), 0.05) * plate[7]
                    shade = shade + drawn * (np.clip(tint, 0.35, 1.3) - shade)
                ink_ref = ink_ref * shade
            relit = cover * ink_ref * k_now + (1 - cover) * sf
        relit = np.clip(relit, 0, 1)
        if debug is not None and t in debug.get("maps_for", ()):
            debug.setdefault("maps", {})[t] = {"roi": (x0, y0, x1, y1), "sf": sf.copy(), "relit": relit.copy(),
                                               "cover": cover[..., 0].copy(), "ink": ink.copy(), "wimg": wimg.copy(),
                                               "hole": hole.copy(), "clean": clean.astype(np.float32),
                                               "depth": depth.copy(), "thr": thr_i, "base": base.copy()}
        if occlusion == "auto" and occ.sum() > 0.6 * inside.sum():   # mostly "covered": rather a bad fit than a hand
            return None
        if area == "print only":
            # only where the reference has print (plus a margin for the melted strokes around it): elsewhere the clip
            # stays exactly as it is, so the edge of the area cannot cut through the clip's own lines and shimmer.
            # Within the outer 3 % of the area nothing is replaced: frame lines along the edge stay as the clip drew
            # them (a reference line next to the clip's own, a little apart, reads as a second, reddish line).
            pm = cv2.dilate(block.astype(np.float32) * (wmsk > 0.95), ell)
            pm = np.maximum(pm, ink * (wmsk > 0.95))                 # and the clip's melted print around it
            pm = cv2.GaussianBlur(pm, (0, 0), max(1.5, dd * 0.9))   # a wide, soft transition: no visible patch edge
            dist = cv2.distanceTransform((wmsk > 0.5).astype(np.uint8), cv2.DIST_L2, 3)
            band = np.clip(dist / max(1.0, 0.03 * size), 0.0, 1.0)
            wmsk = wmsk * pm * band
        elif area == "label":
            # the whole print area: outside the strokes the surface is the clip itself, so there is no patch edge;
            # the outer 3 % fade out (frame lines along the edge stay as the clip drew them)
            dist = cv2.distanceTransform((wmsk > 0.5).astype(np.uint8), cv2.DIST_L2, 3)
            wmsk = wmsk * np.clip(dist / max(1.0, EDGE * size), 0.0, 1.0)
            # melted print that runs on beyond the area's edge goes too: there the cleaned surface alone
            relit = relit * wmsk[..., None] + sf * (1.0 - wmsk[..., None])
            wmsk = np.maximum(wmsk, _grow(ink > 0, math.ceil(edge_margin + 2 * feather) + 1))
            if cand_d.any():                        # a finger over the area's edge goes on beyond it
                z = np.ones((2 * int(BEYOND * size) + 5,) * 2, np.uint8)
                occ, cand_d = (np.where(inside > 0, m, cv2.dilate(m, z)) for m in (occ, cand_d))
        return (x0, y0, x1, y1, relit.astype(np.float32), wmsk.astype(np.float32), occ, cand_d)

    def lay_on(t, near):
        """Write frame t. near: the results of the frames around it (itself included). Returns something in front?"""
        x0, y0, x1, y1, relit, wmsk, _, cand = near[t]
        a = wmsk.copy()
        if edge_margin > 0:
            e = max(1, round(edge_margin))
            a = cv2.erode(a, np.ones((2 * e + 1, 2 * e + 1), np.uint8))
        if feather > 0:
            a = cv2.GaussianBlur(a, (0, 0), feather)
        # "in front" has its shape from this frame; frames close by only have to be sure of something in front near
        # the same place (a hand moves, so not on the same pixels), and at least 2 of the 5 (a hand stays a while, a
        # false alarm on a soft frame comes alone)
        occ = np.zeros(cand.shape, np.float32)
        if cand.any():
            kk = max(3, round(0.04 * math.sqrt((x1 - x0) * (y1 - y0))))
            ker = np.ones((2 * kk + 1, 2 * kk + 1), np.uint8)
            votes = np.zeros(cand.shape, np.float32)
            for p in near.values():
                if p is None:
                    continue
                here = np.zeros(cand.shape, np.uint8)      # that frame's own window, moved into this one
                ax0, ay0, ax1, ay1 = max(x0, p[0]), max(y0, p[1]), min(x1, p[2]), min(y1, p[3])
                if ax1 > ax0 and ay1 > ay0:
                    here[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0] = p[6][ay0 - p[1]:ay1 - p[1], ax0 - p[0]:ax1 - p[0]]
                votes += cv2.dilate(here, ker) > 0
            occ = ((cand > 0) & (votes >= min(2, len(near)))).astype(np.float32)
        if occluders is not None:
            om = np.asarray(occluders[min(t, len(occluders) - 1)])
            if om.shape != (fh, fw):
                om = cv2.resize(om.astype(np.float32), (fw, fh), interpolation=cv2.INTER_LINEAR)
            occ = np.maximum(occ, (om[y0:y1, x0:x1] > 0.5).astype(np.float32))
        front = bool(occ.any())
        if fronts is not None:
            fronts[t, y0:y1, x0:x1] = occ > 0
        if front:
            # a soft edge, a little wider than the paste edge: no hard rim of melted print around a finger
            occ = cv2.GaussianBlur(occ, (0, 0), max(1.5, feather, 0.006 * math.sqrt((x1 - x0) * (y1 - y0))))
            a = a * (1.0 - np.clip(occ * 1.5, 0, 1))
        a = np.clip(a * strength * ramp[t], 0, 1)
        here = fget(t, slice(y0, y1), slice(x0, x1))
        here = here * (1 - a[..., None]) + relit * a[..., None]
        out[t, y0:y1, x0:x1] = _u8(here) if out.dtype == np.uint8 else here
        if alphas is not None:
            alphas[t, y0:y1, x0:x1] = a
        return front

    done, stop, lock = [0], threading.Event(), threading.Lock()

    total = _workers(10 ** 6, workers)              # shots side by side; with few shots the frames of each as well
    shots_at_once = _workers(len(shot_list), total)
    inner = max(1, total // shots_at_once)

    def one_shot(part):
        with ThreadPoolExecutor(max_workers=inner) as pool:
            return insert(part, pool)

    def insert(part, pool):
        s0, s1 = part
        uniq = [t for t in range(s0, s1) if dup_of[t] == t]

        def side(job, todo):
            return [job(x) for x in todo] if inner == 1 else list(pool.map(job, todo))
        if not inplace:
            out[s0:s1] = frames[s0:s1]
        line, used, front, plate = None, set(), set(), None
        if any(trk["H"][t] is not None and ramp[t] > 0 for t in uniq):
            if soften > 0:
                measure_softness(s0, s1, side)
            if area == "label":
                plate = _shot_plate(fget, trk, part, restore_mask, region_quad, block_w, scw, stroke_ref, light_print,
                                    ramp, dup_of, ref_gray, side)
                if plate is not None:
                    plate += (None if picture is None or light_print else _picture_light(plate, refw, sr_w, picture, scw),)
            if plate is not None and plate[5]:
                line = "the clip already draws the print right, left as it is"
                uniq = []
            light = np.ones(len(uniq))              # how bright light print is in this shot, calm over time
            if light_print and uniq:
                some = sorted({*range(0, len(uniq), 4), len(uniq) - 1})
                got = [(i, k) for i, k in zip(some, side(lambda i: work(uniq[i], plate, 1.0, True), some)) if k is not None]
                if got:
                    light = np.interp(np.arange(len(uniq)), [i for i, _ in got], [k for _, k in got])
                    e = min(6, len(uniq) - 1)
                    light = np.convolve(np.pad(light, e, mode="edge"), np.ones(2 * e + 1) / (2 * e + 1), mode="valid")
            near, ahead = {}, {}
            for i, t in enumerate(uniq + [None, None]):     # two more turns: the last two frames
                if stop.is_set():
                    raise _Stopped()
                if t is not None:
                    if inner == 1:
                        near[t] = work(t, plate, light[i])
                    else:                           # the next frames are already worked on meanwhile
                        for j in range(i, min(len(uniq), i + 2 * inner)):
                            if j not in ahead:
                                ahead[j] = pool.submit(work, uniq[j], plate, light[j])
                        near[t] = ahead[i].result()
                        ahead[i] = None
                    with lock:
                        done[0] += 1
                if i >= 2 and near.get(uniq[i - 2]) is not None:
                    c = uniq[i - 2]
                    used.add(c)
                    if lay_on(c, {j: near[j] for j in uniq[max(0, i - 4):i + 1]}):
                        front.add(c)
                if i >= 4:
                    del near[uniq[i - 4]]
            for t in range(s0, s1):                         # exactly the result of the frame it repeats
                c = dup_of[t]
                if c != t and c in used:
                    out[t] = out[c]
                    if alphas is not None:
                        alphas[t], fronts[t] = alphas[c], fronts[c]
                    used.add(t)
                    if c in front:
                        front.add(t)
        return line, used, front, plate is not None

    res = _side_by_side([lambda p=p: one_shot(p) for p in shot_list], shots_at_once,
                        lambda: progress(min(done[0], n), n) if progress else None, stop)
    kept = [p for p, r in zip(shot_list, res) if r[0]]
    for (s0, s1), r in zip(shot_list, res):
        if r[0]:
            log(f"Product Text Restore: frames {s0}-{s1 - 1}: {r[0]}")
    if np.isfinite(soft).any():
        log(f"Product Text Restore: softness of the clip around the print {np.nanmin(soft):.1f}-"
            f"{np.nanmax(soft):.1f} px (median {np.nanmedian(soft):.1f})")
    used, front = sum(len(r[1]) for r in res), sum(len(r[2]) for r in res)
    if stats is not None:
        stats.update(restored=used, kept=kept, front=front)
    log(f"Product Text Restore: print restored in {used} of {n} frames" +
        (f", {sum(b - a for a, b in kept)} left as they are" if kept else "") +
        (f", something in front of it in {front}" if front else ""))
    return out, alphas, fronts


# ------------------------------------------------------------------------------------------------ pictures to check
def draw_track_frame(frame, trk, t):
    """The followed outline on one frame: green = sure, orange = unsure, nothing = lost."""
    img = _u8(frame).copy()
    H, c = trk["H"][t], trk["conf"][t]
    if H is not None:
        q = np.round(_project(H, trk["quad"])).astype(np.int32)
        col = (40, 220, 60) if c >= trk["min_confidence"] + 0.05 else (255, 160, 0)
        cv2.polylines(img, [q.reshape(-1, 1, 2)], True, col, 2, cv2.LINE_AA)
    cv2.putText(img, f"{t}  fit {c:.2f}", (12, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2, cv2.LINE_AA)
    return img.astype(np.float32) / 255.0


def draw_track(frames, trk):
    return np.stack([draw_track_frame(frames[t], trk, t) for t in range(len(frames))])


def draw_restore_frame(frame, alpha, occ):
    """Where the print went (green tint) and what was left alone as being in front of it (red tint)."""
    a = alpha[..., None]
    g = a * np.float32([0.0, 0.35, 0.0])
    r = (occ[..., None] > 0) * np.float32([0.45, 0.0, 0.0])
    return np.clip(frame * (1 - 0.35 * a) + g + r * (a < 0.5), 0, 1)


def draw_restore(frames, alphas, occ):
    return np.stack([draw_restore_frame(frames[t], alphas[t], occ[t]) for t in range(len(frames))])
