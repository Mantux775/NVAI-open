"""Product Text Restore, core (copy of ComfyUI-and-side-Projects/Product Text Restore/ComfyUI-ProductTextRestore/
ptr_core.py, MIT: change it there and copy it here; runs in the ComfyUI venv through ptr_tools.py).
Follow a printed product surface through a clip and put the real print from a reference
image back onto it, with the clip's own lighting. numpy + OpenCV only (no ComfyUI imports), so it can be tested alone.

Coordinates: a homography H maps reference pixels (x, y, 1) to frame pixels. Images are float32 RGB in 0..1.
"""
import math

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
    m = (np.linalg.norm((lab - bg) * wgt, axis=2) > tol * 100.0).astype(np.uint8)
    k = max(3, round(0.006 * max(h, w))) | 1
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((k, k), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    if n <= 1:
        return np.ones((h, w), np.float32)
    m = (lab == 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))).astype(np.uint8)
    ff = cv2.copyMakeBorder(m, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0)
    cv2.floodFill(ff, None, (0, 0), 2)
    m[ff[1:-1, 1:-1] == 0] = 1          # holes inside the product
    if m.mean() > 0.97:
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
        self._levels = {}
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


def detect(ref, frame_gray_u8, search_mask=None, ratio=0.8, enough=40):
    """Find the reference in a frame with SIFT + RANSAC, from fine to coarse (full, half and a third of the frame size
    against the reference at three sizes). Returns the plausible candidates [(inliers, H)], best first."""
    found = []
    sift = cv2.SIFT_create(nfeatures=8000, contrastThreshold=0.02)
    matcher = cv2.BFMatcher(cv2.NORM_L2)
    fh, fw = frame_gray_u8.shape[:2]
    for f in (1.0, 0.5, 0.33):
        fg = frame_gray_u8 if f == 1.0 else cv2.resize(frame_gray_u8, (round(fw * f), round(fh * f)),
                                                         interpolation=cv2.INTER_AREA)
        sm = None if search_mask is None else cv2.resize(search_mask, (fg.shape[1], fg.shape[0]),
                                                          interpolation=cv2.INTER_NEAREST)
        kp, desc = sift.detectAndCompute(fg, sm)
        if desc is None or len(kp) < 8:
            continue
        for s, rkp, rdesc in ref.sift:
            pairs = matcher.knnMatch(rdesc, desc, k=2)
            good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < ratio * p[1].distance]
            if len(good) < 8:
                continue
            src = np.float32([rkp[g.queryIdx].pt for g in good]) / s
            dst = np.float32([kp[g.trainIdx].pt for g in good]) / f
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


def _in_front(tpl_rgb, rect_rgb, msk, sigma, threshold=28.0):
    """Mask without what is in front of the print (a hand, a finger): judged by colour at a coarse blur, where melted
    and sharp letters average out to the same thing. Text and edges stay in, they are what the alignment needs."""
    inside = msk > 0
    if inside.sum() < 64:
        return msk
    a = cv2.cvtColor(cv2.GaussianBlur(tpl_rgb, (0, 0), sigma), cv2.COLOR_RGB2Lab)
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
    m = _in_front(tpl_rgb, rect, msk, max(2.0, 0.012 * math.sqrt(msk.sum()))) > 0
    size = math.sqrt(float(msk.sum()))
    s1, s2 = max(0.8, 0.008 * size), max(2.5, 0.035 * size)

    def dog(img, extra=0.0):
        return cv2.GaussianBlur(img, (0, 0), math.hypot(s1, extra)) - cv2.GaussianBlur(img, (0, 0), math.hypot(s2, extra))
    br = dog(rg)
    e_r = float((br[m] ** 2).mean())
    best = -1.0
    for extra in (0.0, 1.5, 3.0, 5.0):
        bt = dog(tpl, extra)
        a, b = bt[m] - bt[m].mean(), br[m] - br[m].mean()
        best = max(best, float((a * b).sum() / (math.sqrt((a * a).sum() * (b * b).sum()) + 1e-9)))
        if float((bt[m] ** 2).mean()) <= 1.5 * e_r:
            break
    return best


# A weak fit has to be backed by print, not just by a surface whose few soft folds happen to line up with the layout:
# in a montage a plain white bathrobe reached a layout fit of 0.35-0.39 with only 1.1-1.7 times the fine detail of the
# print blurred 5 px more; real print had 8 to 170 times. A heavily melted print can have as little as 2.1-2.8 (fit
# 0.59-0.72), so only fits below PRESENT_FIT are checked. The second look (the product as the clip draws it, as soft
# as the clip) checks every find: a cheek fitted 0.64 but had 2.1 against it, the real bottles 60-107.
PRESENT_MIN = 3.0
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


def _colour_ok(ref, frame_rgb, H):
    if getattr(ref, "_chroma", None) is None:
        ref._chroma = _chroma(None, None, ref)
    c = _chroma(frame_rgb, H, ref)
    if ref._chroma is None or c is None:
        return True
    return float(np.hypot(*(c - ref._chroma))) <= CHROMA_MAX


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
    m = _in_front(tpl_rgb, rect, msk, max(2.0, 0.012 * math.sqrt(msk.sum()))) > 0
    if m.sum() < 64:
        return 0.0
    size = math.sqrt(float(msk.sum()))
    s1, s2 = max(0.8, 0.008 * size), max(2.5, 0.035 * size)

    def dog(img, extra=0.0):
        return cv2.GaussianBlur(img, (0, 0), math.hypot(s1, extra)) - cv2.GaussianBlur(img, (0, 0), math.hypot(s2, extra))
    e_r = float((dog(_gray(rect))[m] ** 2).mean())
    e_t = float((dog(tpl, 5.0)[m] ** 2).mean())
    return e_r / max(e_t, 1e-12)


def refine_layout(ref, frame_rgb, H, evals=90, start=(0.03, 0.03, 3.0, 0.04, 0.03, 0.03)):
    """When ECC cannot work (very soft pictures): pattern search over shift, angle, size, then aspect and shear,
    maximizing verify() directly. Returns (H, verify value)."""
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
    best_v = verify(ref, frame_rgb, H)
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
                    v = verify(ref, frame_rgb, Hn)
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
        m = _in_front(tpl_rgb, rect, msk, max(2.0, 0.012 * math.sqrt(msk.sum())))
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


def coarse_search(ref, frame_rgb, keep=4, tiny=False):
    """Last resort when SIFT finds nothing (print melted and the frame blurred): slide the blurred print over a small
    copy of the frame at many sizes and angles (normalized correlation). Small products (a bottle held next to a face)
    are searched on a larger copy, so the print still has some 50 to 110 pixels there; tiny=True also searches labels
    of 2-4 % of the frame (a bottle of 57 px in a 1932 px frame fell through all the other sizes). Returns
    [(score, H, side)], best first: the best `keep` of each size range (their scores are not comparable)."""
    out = []
    levels = [(220.0, np.geomspace(0.25, 1.3, 12), 5.0, (1.0,)),
              (440.0, np.geomspace(0.125, 0.25, 4)[:-1], 7.5, (1.0, 0.75)),
              (880.0, np.geomspace(0.05, 0.125, 5)[:-1], 7.5, (1.0, 0.75))]
    if tiny:
        levels.append((1760.0, np.geomspace(0.02, 0.05, 5)[:-1], 7.5, (1.0, 0.75)))
    for side, fracs, step, aspects in levels:
        out += [(sc, H, side) for sc, H in _coarse_level(ref, frame_rgb, side, fracs, step, aspects)[:keep]]
    out.sort(key=lambda c: -c[0])
    return out


# a product found only by the coarse search on a large copy (small in the frame) must fit at least this well: in
# a busy frame hair, a wall or a neck reach a layout fit of 0.5
SMALL_FIT = 0.6


def _coarse_level(ref, frame_rgb, side, fracs, step, aspects=(1.0,)):
    fh, fw = frame_rgb.shape[:2]
    f = min(1.0, side / max(fh, fw))

    def band(img):   # text blocks and lines, not the slow light and colour of the surface
        return cv2.GaussianBlur(img, (0, 0), 0.8) - cv2.GaussianBlur(img, (0, 0), 3.5)

    small = band(cv2.resize(_gray(frame_rgb), (round(fw * f), round(fh * f)), interpolation=cv2.INTER_AREA))
    x0, y0 = [int(v) for v in ref.quad[0]]
    x1, y1 = [int(v) for v in ref.quad[2]]
    crop, cmask = ref.gray[y0:y1, x0:x1], ref.mask[y0:y1, x0:x1]
    ch, cw = crop.shape
    found = []
    for frac, asp in [(fr_, as_) for fr_ in fracs for as_ in aspects]:
        s = frac * max(small.shape) / math.hypot(cw, ch)
        tw, th = max(8, round(cw * s * asp)), max(8, round(ch * s))   # asp < 1: a bottle turned a little
        if math.hypot(tw, th) < 24:                 # too few pixels to say anything
            continue
        t0 = band(cv2.resize(crop, (tw, th), interpolation=cv2.INTER_AREA))
        m0 = cv2.resize(cmask, (tw, th), interpolation=cv2.INTER_AREA)
        for ang in np.arange(-60.0, 60.1, step):
            R = cv2.getRotationMatrix2D((tw / 2, th / 2), ang, 1.0)
            c, si = abs(R[0, 0]), abs(R[0, 1])
            W2, H2 = int(th * si + tw * c) + 2, int(th * c + tw * si) + 2
            R[0, 2] += W2 / 2 - tw / 2
            R[1, 2] += H2 / 2 - th / 2
            if W2 >= small.shape[1] or H2 >= small.shape[0]:
                continue
            tr = cv2.warpAffine(t0, R, (W2, H2), flags=cv2.INTER_LINEAR)
            mr = (cv2.warpAffine(m0, R, (W2, H2), flags=cv2.INTER_LINEAR) > 0.5).astype(np.float32)
            if mr.sum() < 30:
                continue
            try:
                res = cv2.matchTemplate(small, tr, cv2.TM_CCOEFF_NORMED, mask=mr)
            except cv2.error:
                continue
            res = np.nan_to_num(res, nan=-1.0, posinf=-1.0, neginf=-1.0)
            _, mx, _, loc = cv2.minMaxLoc(res)
            A = np.array([[1, 0, -x0], [0, 1, -y0], [0, 0, 1]], np.float64)
            S = np.diag([tw / cw, th / ch, 1.0])
            Rm = np.vstack([R, [0, 0, 1]])
            T = np.array([[1, 0, loc[0]], [0, 1, loc[1]], [0, 0, 1]], np.float64)
            F = np.diag([1 / f, 1 / f, 1.0])
            found.append((float(mx), _norm(F @ T @ Rm @ S @ A)))
    found.sort(key=lambda c: -c[0])
    # one candidate per place: neighbouring sizes and angles find the same spot
    kept = []
    for sc, H in found:
        q = _project(H, ref.quad)
        c, r = q.mean(0), 0.35 * math.sqrt(max(cv2.contourArea(q.astype(np.float32)), 1.0))
        if all(np.linalg.norm(c - c2) > max(r, r2) for _, _, c2, r2 in kept):
            kept.append((sc, H, c, r))
    return [(sc, H) for sc, H, _, _ in kept]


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
    small = [cv2.resize(_gray(f), size, interpolation=cv2.INTER_AREA) for f in frames]
    diff = [0.0] + [float(np.abs(small[t] - small[t - 1]).mean()) for t in range(1, n)]
    cuts = [t for t in range(1, n) if diff[t] > threshold]
    edges = [0] + cuts + [n]
    dup_of = list(range(n))
    for t in range(1, n):
        if diff[t] < same:
            dup_of[t] = dup_of[t - 1]
    return [(a, b) for a, b in zip(edges[:-1], edges[1:]) if b > a], dup_of


def track(frames, ref_img, track_mask=None, product_masks=None, start_corners="", start_frame=0, smooth=1.0,
          min_confidence=0.35, split_shots=True, progress=None, log=print, follow="anchor", regions=None):
    """Follow the reference print through the clip, shot by shot. Returns a dict for render()."""
    n, fh, fw = frames.shape[:3]
    auto = track_mask is None
    if auto:
        track_mask = product_mask(ref_img)
    ref = Reference(ref_img, track_mask)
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
    done = [0]
    missing = []
    regions = {int(k): tuple(float(x) for x in v) for k, v in (regions or {}).items()}
    for s0, s1 in parts:
        corners = start_corners if start_corners.strip() and s0 <= start_frame < s1 else ""
        box = next((regions[f] for f in sorted(regions) if s0 <= f < s1), None)
        try:
            _track_shot(frames, ref, s0, s1, product_masks, corners, start_frame, min_confidence, Hs, conf, done,
                        progress, log, rel, region=box)
        except LookupError:
            if len(parts) == 1:
                raise RuntimeError("The reference was not found in the clip. Check that the reference shows the same "
                                   "product side, or connect product_masks (e.g. from SAM) or give start_corners "
                                   "(four corners of the print in the first frame: top-left, top-right, "
                                   "bottom-right, bottom-left).")
            missing.append((s0, s1))
    # Second look at the shots where it was not found (a small bottle next to a face): with the product as this clip
    # draws it, taken from the shots where it was found, melted and tinted the same way.
    # A shot found this way joins the sources at once: a bottle next to a face is most like another one next to a
    # face (smallest products first), not like the close-ups found by the first look.
    remaining = list(missing)
    while remaining:
        clip_refs = _clip_references(frames, ref, Hs, conf, parts, remaining, track_mask)
        hit = None
        for s0, s1 in remaining:
            for rc, src in clip_refs:
                try:
                    _track_shot(frames, rc, s0, s1, product_masks, "", start_frame, min_confidence, Hs, conf, done,
                                progress, lambda *_: None, rel, strict=True)
                except LookupError:
                    continue
                log(f"Product Text Restore: frames {s0}-{s1 - 1}: found with the product as the clip draws it "
                    f"(from frame {src}), fit {max(conf[s0:s1]):.2f}")
                hit = (s0, s1)
                break
            if hit:
                break
        if hit is None:
            break
        remaining.remove(hit)
    for s0, s1 in remaining:
        log(f"Product Text Restore: frames {s0}-{s1 - 1}: print not found, left as they are")
    for t in range(n):                             # a repeated frame keeps exactly the pose of the one it repeats
        if dup_of[t] != t:
            Hs[t], conf[t] = Hs[dup_of[t]], conf[dup_of[t]]
    trk = _finish(Hs, conf, ref, parts, smooth, min_confidence, (fh, fw), track_mask, log, dup_of, rel)
    trk["track_mask_auto"] = auto
    trk["motion"] = rel
    trk["dup_of"] = dup_of
    if follow == "anchor":
        trk = _anchor_follow(frames, trk, log, ref=ref)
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


def _anchor_follow(frames, trk, log, W=360, ref=None):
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
    for s0, s1 in trk["shots"]:
        ts = [t for t in range(s0, s1) if Hs[t] is not None and dup_of[t] == t]
        if len(ts) < 1:
            continue
        anchor = max(ts, key=lambda t: conf[t])
        qa = _project(Hs[anchor], trk["quad"])
        size_a = math.sqrt(max(cv2.contourArea(qa.astype(np.float32)), 1.0))
        if ref is not None and size_a >= 200:   # a small label holds too little detail to fit the sharp print finely
            # the whole shot inherits the anchor's pose: fit it to the real reference as closely as possible (the
            # pose found before was smoothed, and a few pixels off over a whole close-up)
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
        T = _anchor_band(cv2.warpPerspective(frames[anchor], S @ np.linalg.inv(Hs[anchor]), size,
                                             flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE))
        new, ccs, kept, got_cc = {anchor: Hs[anchor]}, [], 0, {}
        for step in (1, -1):
            t, prev = anchor + step, anchor
            while s0 <= t < s1:
                if dup_of[t] != t:
                    t += step
                    continue
                if Hs[t] is None:
                    # the search lost the print here (often the last frames of a shot): go on from the neighbour
                    Hn, cc = _register_to_anchor(T, Tm, frames[t], new[prev], S, size)
                    if Hn is None or cc < 0.6:
                        break
                    new[t], got_cc[t] = Hn, cc
                    conf[t] = max(conf[t], 0.0)
                    ccs.append(cc)
                    prev = t
                    t += step
                    continue
                guess = (new[prev] @ np.linalg.inv(Hs[prev]) @ Hs[t]) if Hs[prev] is not None else new[prev]
                Hn, cc = _register_to_anchor(T, Tm, frames[t], guess, S, size)
                if Hn is None or cc < 0.3:
                    Hn2, cc2 = _register_to_anchor(T, Tm, frames[t], Hs[t], S, size)
                    if Hn2 is not None and cc2 > cc:
                        Hn, cc = Hn2, cc2
                if Hn is None or cc < 0.3:
                    Hn, kept = Hs[t], kept + 1        # keep the pose found before
                else:
                    got_cc[t] = cc
                new[t] = Hn
                ccs.append(cc)
                prev = t
                t += step
        for t, H in new.items():
            Hs[t] = H
        # how sure each frame is: as sure as the anchor where it matches the anchor frame clearly (the poses found
        # before can be weak at a shot's end, which faded the print out there)
        for t, cc in got_cc.items():
            if cc >= 0.6:
                conf[t] = max(conf[t], min(conf[anchor], conf[anchor] * (cc - 0.3) / 0.6))
        log(f"Product Text Restore: frames {s0}-{s1 - 1}: every frame aligned to frame {anchor}, "
            f"match {np.median(ccs) if ccs else 1.0:.2f}" + (f", {kept} kept as found" if kept else ""))
    for t in range(len(Hs)):
        if dup_of[t] != t:
            Hs[t], conf[t] = Hs[dup_of[t]], conf[dup_of[t]]
    out = dict(trk)
    out["H"], out["conf"] = Hs, conf
    return out


def _clip_references(frames, ref, Hs, conf, parts, missing, track_mask, most=2):
    """The product as this clip draws it, from the shots where it was found: the best-fitting frame of a shot
    straightened into the reference's place (same corners, so poses found with it hold for the reference too).
    The smallest products first: most like those still missing. Returns [(Reference, frame)]."""
    cands = []
    for s0, s1 in parts:
        if (s0, s1) in missing:
            continue
        ts = [t for t in range(s0, s1) if Hs[t] is not None]
        if not ts:
            continue
        t = max(ts, key=lambda k: conf[k])
        if conf[t] < 0.6:
            continue
        q = _project(Hs[t], ref.quad).astype(np.float32)
        cands.append((math.sqrt(max(cv2.contourArea(q), 1.0)), t))
    out = []
    for _, t in sorted(cands)[:most]:
        rect = cv2.warpPerspective(frames[t], np.linalg.inv(Hs[t]), (ref.w, ref.h), flags=cv2.INTER_LINEAR,
                                   borderMode=cv2.BORDER_REPLICATE)
        out.append((Reference(rect, track_mask), t))
    return out


def _track_shot(frames, ref, s0, s1, product_masks, start_corners, start_frame, min_confidence, Hs, conf, done,
                progress, log, rel=None, strict=False, region=None):
    n = frames.shape[0]
    fh, fw = frames.shape[1:3]
    grays = {}

    def g8(t):
        if t not in grays:
            grays[t] = _u8(_gray(frames[t]))
        return grays[t]

    box_size = 0.0
    if region is not None:                          # the user's rough box around the product, a little enlarged
        bx0, by0, bx1, by1 = region
        box_size = math.sqrt(max((bx1 - bx0) * (by1 - by0), 1.0))
        gx, gy = 0.25 * (bx1 - bx0), 0.25 * (by1 - by0)
        region = (max(0, int(bx0 - gx)), max(0, int(by0 - gy)), min(fw, int(bx1 + gx)), min(fh, int(by1 + gy)))

    def in_region(H):
        """Inside the box, and about as big as the box says: a tiny copy of the whole print on a piece of the label
        (the logo) fitted 0.70 in a box drawn around a big bottle."""
        if region is None:
            return True
        qq = _project(H, ref.quad)
        c = qq.mean(0)
        size = math.sqrt(max(cv2.contourArea(qq.astype(np.float32)), 1.0))
        return (region[0] <= c[0] <= region[2] and region[1] <= c[1] <= region[3]
                and 0.3 * box_size <= size <= 2.5 * box_size)

    def search(t):
        if region is not None:
            m = np.zeros((fh, fw), np.uint8)
            m[region[1]:region[3], region[0]:region[2]] = 1
            return m
        if product_masks is None:
            return None
        m = product_masks[min(t, len(product_masks) - 1)]
        return cv2.dilate(_u8(m > 0.5), np.ones((25, 25), np.uint8)) if m.max() > 0.5 else None

    def settle(t, H, deep=False):
        """Best pose near H in frame t: ECC (fast, precise on normal pictures), checked with verify(); on soft
        pictures, where ECC fails or makes it worse, the direct pattern search. Returns (H, fit)."""
        v0 = verify(ref, frames[t], H)
        Hr, c = ecc_refine(ref, frames[t], H, max_dev=0.25)
        v = verify(ref, frames[t], Hr) if c > 0 else -1.0
        if v0 >= v:
            Hr, v = H, v0
        if v < 0.6 or deep:
            Hs_, vs = refine_layout(ref, frames[t], Hr, evals=90 if deep else 40)
            if vs > v:
                Hr, v = Hs_, vs
        return Hr, v

    # 1. anchor: where the print is found best in this shot (or where the user put the corners)
    if start_corners.strip():
        anchor = int(min(max(start_frame, s0), s1 - 1))
        H0, c0 = settle(anchor, _norm(cv2.getPerspectiveTransform(ref.quad, parse_corners(start_corners))), deep=True)
        why = "start_corners"
        if c0 < min_confidence:
            log(f"Product Text Restore: start_corners fit only {c0:.2f}; check the corner order (top-left, top-right, "
                f"bottom-right, bottom-left of the print)")
    else:
        # candidates from several frames (SIFT, else a coarse search over sizes and angles, else the product mask),
        # each settled; the best layout fit wins
        m = s1 - s0
        cand = sorted(set([s0, s1 - 1] + list(range(s0, s1, max(1, m // 8)))))
        best = (-1.0, None, None, "")
        for t in cand:
            for inl, H in detect(ref, g8(t), search(t))[:3]:
                Hr, v = settle(t, H)
                if not in_region(Hr):
                    continue
                if strict and (print_present(ref, frames[t], Hr) < PRESENT_MIN or not _colour_ok(ref, frames[t], Hr)):
                    continue
                if v > best[0]:
                    best = (v, t, Hr, f"SIFT, {inl} matching points")
            if best[0] >= 0.6:
                break
        if best[0] < min_confidence:
            big, small = (-1.0, None, None, ""), (-1.0, None, None, "")
            for t in sorted(set([s0, (s0 + s1) // 2, s1 - 1])):
                if region is not None:                  # searched in the box: there the product is not small
                    x0r, y0r, x1r, y1r = region
                    Tr = np.array([[1, 0, x0r], [0, 1, y0r], [0, 0, 1.0]])
                    cands = [(sc_, _norm(Tr @ H_), sd_) for sc_, H_, sd_ in
                             coarse_search(ref, np.ascontiguousarray(frames[t][y0r:y1r, x0r:x1r]), keep=4)]
                else:
                    cands = coarse_search(ref, frames[t], keep=3, tiny=strict)
                for score, H, side in cands:
                    if not plausible(H, ref, (fh, fw)) or not in_region(H):
                        continue
                    if region is not None:
                        side = 220.0                    # found in the box: a product of normal size there
                    Hr, v = settle(t, H, deep=True)
                    if v >= min_confidence and (strict or v < PRESENT_FIT) and \
                            print_present(ref, frames[t], Hr) < PRESENT_MIN:
                        continue                   # a flat surface (cloth, wall, a cheek) that only lines up
                    if strict and v >= min_confidence and not _colour_ok(ref, frames[t], Hr):
                        continue                   # the clip's own product has its colour: not a wall or a cheek
                    if side <= 220.0:
                        if v > big[0]:
                            big = (v, t, Hr, f"coarse search {score:.2f}")
                    elif v >= max(min_confidence, 0.5 if strict else SMALL_FIT) and v > small[0]:
                        # small in a busy frame: a clear fit (the second look also checks print and colour)
                        small = (v, t, Hr, f"coarse search {score:.2f}, small")
                if big[0] >= 0.6 or small[0] >= 0.75:
                    break
            # A big product that fits comes first: a small match only wins where nothing big fits, or by a clear
            # margin (in a soft close-up some small detail can fit about as well as the blurred print itself).
            if big[0] >= min_confidence and small[0] < big[0] + 0.15:
                pick = big
            else:
                pick = small if small[0] > big[0] else big
            if pick[0] > best[0]:
                best = pick
        if best[0] < min_confidence and product_masks is not None:
            areas = [float((product_masks[min(t, len(product_masks) - 1)] > 0.5).sum()) for t in range(s0, s1)]
            t = s0 + int(np.argmax(areas))
            Hm = _from_mask(product_masks[min(t, len(product_masks) - 1)], ref)
            if Hm is not None and plausible(Hm, ref, (fh, fw)):
                Hr, v = settle(t, Hm, deep=True)
                if v > best[0] and ((v >= PRESENT_FIT and not strict) or print_present(ref, frames[t], Hr) >= PRESENT_MIN) \
                        and (not strict or _colour_ok(ref, frames[t], Hr)):
                    best = (v, t, Hr, "product mask")
        if best[1] is None or best[0] < min_confidence:
            raise LookupError("not found")
        c0, anchor, H0, why = best
    log(f"Product Text Restore: frames {s0}-{s1 - 1}: anchor frame {anchor} ({why}), fit {c0:.2f}")

    Hs[anchor], conf[anchor] = H0, c0
    done[0] += 1
    for step in (1, -1):
        H, t = H0, anchor + step
        while s0 <= t < s1:
            prev, cur = g8(t - step), g8(t)
            qm = _quad_mask(H, ref, (fh, fw))
            Hd = lk_delta(prev, cur, qm)
            Hp = _norm(Hd @ H) if Hd is not None else H
            if not plausible(Hp, ref, (fh, fw)):
                Hp = H
            if rel is not None:                     # how the picture moved, kept as frame t-1 -> t
                Md = frame_motion(prev, cur, qm, Hd)
                if Md is not None:
                    rel[t if step == 1 else t + 1] = Md if step == 1 else _norm(np.linalg.inv(Md))
            Hr, c = settle(t, Hp)
            # a hand moving over the print can drag the flow estimate along: also start from the last position
            if c < 0.6 and np.abs(_project(Hp, ref.quad) - _project(H, ref.quad)).max() > 2.0:
                Hr2, c2 = settle(t, H)
                if c2 > c:
                    Hr, c = Hr2, c2
            # look again with SIFT now and then and whenever the fit drops: following frame by frame can slowly slide
            # into a wrong pose that still fits halfway (a shear keeps horizontal lines of text in place)
            if c < 0.5 or abs(t - anchor) % 10 == 0:
                sm = cv2.dilate(_quad_mask(Hp, ref, (fh, fw), shrink=-0.6), np.ones((31, 31), np.uint8))
                for _, Hn in detect(ref, cur, sm)[:2]:
                    Hn, cn = settle(t, Hn)
                    if cn > c + 0.02:
                        Hr, c = Hn, cn
            if not plausible(Hr, ref, (fh, fw)):
                Hr, c = Hp, 0.0
            Hs[t], conf[t] = Hr, c
            H = Hr if c >= min_confidence else Hp
            done[0] += 1
            if progress:
                progress(done[0], n)
            t += step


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


def _clean_background(fr, area, near, stroke_px, light, keep_out, blocks=None, fill_all=False):
    """The clip's surface without its own (melted) print: strokes thinner than the print's own (a black top-hat; for
    light print a white one) are filled in from the pixels right around them. Everything else stays exactly as the
    clip drew it, glass and whatever shows through it (a face, hair, fingers), so the area has no edge of its own.
    Small print that melted into a band (wider than a stroke): a block of the reference's print that is still darker
    than its surroundings after that (lighter for light print) is filled in as a whole; fill_all=True fills every
    block (the shot's median: pale melted strokes in front of skin behind the glass stayed below the stroke threshold,
    and the real print goes on top anyway).
    Returns (surface, mask of what was filled in)."""
    lum_ = np.float32([0.299, 0.587, 0.114])
    g = (fr @ lum_).astype(np.float32)
    r = max(2, int(round(1.6 * stroke_px)))
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    th = (g - cv2.morphologyEx(g, cv2.MORPH_OPEN, ker)) if light else (cv2.morphologyEx(g, cv2.MORPH_CLOSE, ker) - g)
    sel = area & near & ~keep_out
    calm = area & ~near
    ref_vals = th[calm] if calm.sum() > 200 else th[area]
    med = float(np.median(ref_vals)) if ref_vals.size else 0.0
    noise = 1.4826 * float(np.median(np.abs(ref_vals - med))) if ref_vals.size else 0.01
    thr = max(0.03, med + 4.0 * noise)
    strokes = ((th > thr) & sel).astype(np.uint8)
    strokes = cv2.morphologyEx(strokes, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    strokes = cv2.dilate(strokes, np.ones((3, 3), np.uint8))          # their soft rim as well
    bg = (cv2.inpaint(_u8(fr), strokes, max(3, r), cv2.INPAINT_TELEA).astype(np.float32) / 255.0 if strokes.any()
          else fr.copy())
    if blocks is not None and blocks.any():
        gb = bg @ lum_
        comp_src = cv2.dilate(blocks.astype(np.uint8), np.ones((3, 3), np.uint8)) & area.astype(np.uint8)
        n_c, lab_c, st_c, _ = cv2.connectedComponentsWithStats(comp_src, connectivity=8)
        whole = np.zeros_like(strokes)
        for k in range(1, n_c):
            c = lab_c == k
            if st_c[k, cv2.CC_STAT_AREA] < 9:
                continue
            ring_w = max(3, r)
            ring = (cv2.dilate(c.astype(np.uint8), np.ones((2 * ring_w + 1, 2 * ring_w + 1), np.uint8)) > 0) & ~c
            ring &= area & (comp_src == 0) & (strokes == 0) & ~keep_out
            if ring.sum() < 12:
                continue
            gap = float(np.median(gb[ring]) - np.median(gb[c])) * (-1.0 if light else 1.0)
            if fill_all or gap > max(0.03, 3.0 * noise):    # (still) a dark band where the print is
                whole[c & ~keep_out] = 1
        if whole.any():
            # filled in from the clean glass around it: the hole starts a little outside the block (the clip's melted
            # print runs wider than the real one, so the pixels right at the block's edge are still grey) and the fill
            # meets the surrounding pixels exactly, so there is no edge (a smooth surface fitted to a ring a little
            # further out did not meet them and showed as flat grey boxes)
            rr = max(2, r)
            wd = cv2.dilate(whole, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (4 * rr + 1, 4 * rr + 1)))
            wd = (wd & area.astype(np.uint8)) | strokes
            bg = cv2.inpaint(_u8(fr), wd, 2 * rr, cv2.INPAINT_TELEA).astype(np.float32) / 255.0
            # deeper inside, that fill streaks: it drags the colours of the hole's rim inwards as wedges (on a big
            # close-up label all blocks merged into one hole, and the skin behind the glass at the label's edge
            # reached its middle as beige and grey patches). There the smoothest surface through the label's own
            # clean surface takes over (a membrane); near the rim the fill above, so the rim stays matched
            R = 2 * rr
            # over a short way the fill above carries the rim's texture on well; only deeper than ~64 px does it
            # streak (small labels, whose holes are at most 40-55 px deep, stay with it: there the membrane raised the
            # brightness step at the label's edge by 2-6 grey levels)
            D0 = max(0.5 * R, 64.0)
            dist_h = cv2.distanceTransform(wd, cv2.DIST_L2, 3)
            if float(dist_h.max()) > D0:
                # fixed everywhere outside the hole, also on the small islands of surface between the blocks:
                # the label there is often lighter than the glass around it, and left out they stood out as light
                # shapes in a darker fill
                known = wd == 0
                if known.sum() >= 50:
                    w_deep = np.clip((dist_h - D0) / max(R, D0), 0.0, 1.0)[..., None]
                    bg = bg * (1.0 - w_deep) + _membrane(fr, known) * w_deep
            strokes = wd
    if strokes.any():
        # blend from the clip into the fill over about 1.5 stroke widths inside the filled area: a hard rim of fill
        # read as a light outline around the new letters and beside the blue line
        ramp_w = max(1.5, 1.5 * stroke_px)
        dist = cv2.distanceTransform(strokes.astype(np.uint8), cv2.DIST_L2, 3)
        beta = np.clip(dist / ramp_w, 0.0, 1.0)[..., None]
        bg = fr * (1.0 - beta) + bg * beta
    return bg, strokes


def _shot_plates(fget, trk, restore_mask, region_quad, block_w, scw, stroke_ref, light, ramp, dup_of, log,
                 ref_gray=None, cover_w=None, ink_typ=None):
    """Per shot the label as the clip draws it, every frame straightened onto it and the median taken (a finger
    passing by and letters that boil drop out), at about the size the label has in the frames. The clip's own melted
    print is removed once, on that one picture: the fill is then the same in every frame and cannot shimmer (filled
    per frame, the small print's block flickered by 6-10 grey levels from frame to frame)."""
    plates = {}
    size_ref = math.sqrt(max(float(restore_mask.sum()), 1.0))
    ys, xs = np.nonzero(restore_mask > 0.5)
    if len(xs) == 0:
        return plates
    pad = 0.06 * size_ref
    bx0, by0, bx1, by1 = xs.min() - pad, ys.min() - pad, xs.max() + 1 + pad, ys.max() + 1 + pad
    for s0, s1 in trk.get("shots", [(0, len(trk["H"]))]):
        ts = [t for t in range(s0, s1) if trk["H"][t] is not None and ramp[t] > 0 and dup_of[t] == t]
        if len(ts) < 2:
            continue
        sizes = [math.sqrt(max(cv2.contourArea(_project(trk["H"][t], region_quad).astype(np.float32)), 1.0))
                 for t in ts]
        q = float(np.median(sizes)) / max(1e-6, math.sqrt(max(cv2.contourArea(region_quad.astype(np.float32)), 1.0)))
        q = min(q, 1.0, math.sqrt(3.0e6 / max((bx1 - bx0) * (by1 - by0), 1.0)))
        Lw, Lh = max(8, int(math.ceil((bx1 - bx0) * q))), max(8, int(math.ceil((by1 - by0) * q)))
        Q = np.array([[q, 0, -bx0 * q], [0, q, -by0 * q], [0, 0, 1.0]])         # reference -> label space
        pick = ts if len(ts) <= 48 else [ts[i] for i in np.linspace(0, len(ts) - 1, 48).round().astype(int)]
        stack = np.stack([cv2.warpPerspective(fget(t), Q @ np.linalg.inv(trk["H"][t]), (Lw, Lh),
                                              flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
                          for t in pick])
        M = np.median(stack, axis=0).astype(np.float32)
        del stack
        area_l = cv2.warpPerspective(restore_mask.astype(np.float32), Q, (Lw, Lh), flags=cv2.INTER_LINEAR) > 0.5
        Qw = Q @ np.diag([1.0 / scw, 1.0 / scw, 1.0])
        Qw_ref = (Q, (Lw, Lh))
        blocks_l = cv2.warpPerspective(block_w.astype(np.float32), Qw, (Lw, Lh), flags=cv2.INTER_LINEAR) > 0.5
        size_l = size_ref * q
        reach = max(3, round(0.1 * size_l))
        near_l = cv2.dilate(blocks_l.astype(np.uint8),
                            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * reach + 1, 2 * reach + 1))) > 0
        bgM, fillM = _clean_background(M, area_l, near_l, max(1.0, stroke_ref * q), light,
                                       np.zeros((Lh, Lw), bool), blocks_l, fill_all=True)
        if cover_w is not None and ink_typ is not None:
            cover_l = cv2.warpPerspective(cover_w.astype(np.float32), Qw, (Lw, Lh), flags=cv2.INTER_AREA)
            bgM = _tone_true_fill(M, bgM, fillM, cover_l, ink_typ, max(1.0, stroke_ref * q))
        keep_l, kept, total = _keep_good_print(M, ref_gray, Qw_ref, blocks_l, size_l, max(1.0, stroke_ref * q))
        if kept:
            fillM = fillM * 0.0
        plates[(s0, s1)] = (Q, (Lw, Lh), M, bgM, fillM.astype(np.float32), keep_l)
        if kept:
            log(f"Product Text Restore: frames {s0}-{s1 - 1}: the clip already draws the print right, left as it is")
    if plates:
        log(f"Product Text Restore: the clip's melted print removed once per shot ({len(plates)} shots), "
            f"on the median of its straightened frames")
    return plates


def _tone_true_fill(M, bg, fill, cover_l, ink, stroke_l):
    """Each filled region gets the ground that keeps it as light as the clip drew it once the real print is on it:
    mean(result) = (1 - c) x ground + c x ink = mean(clip), c = the real print's mean coverage there. Clean glass as
    ground made the region lighter than before (the real small print, as soft as the clip, darkens it only a little),
    and that showed as a light block or a light outline around the new letters."""
    n_c, lab_c = cv2.connectedComponents((fill > 0.5).astype(np.uint8), connectivity=8)
    out = bg.copy()
    sig = max(1.5, 2.0 * stroke_l)
    for k in range(1, n_c):
        m = lab_c == k
        if m.sum() < 20:
            continue
        c = float(np.clip(cover_l[m].mean(), 0.0, 1.0))
        if c > 0.6:                                  # almost all ink: the ground hardly shows
            continue
        target = (M[m].mean(0) - c * ink) / max(1.0 - c, 1e-3)
        delta = np.clip(target - bg[m].mean(0), -0.2, 0.2).astype(np.float32)
        soft = cv2.GaussianBlur(m.astype(np.float32), (0, 0), sig)[..., None]
        out = out + soft * delta
    return np.clip(out, 0.0, 1.0).astype(np.float32)


def _keep_good_print(M, ref_gray, Qs, blocks_l, size_l, stroke_l, good=0.75):
    """A shot whose print the clip already draws right (a close-up where the model kept even the small print) stays
    as it is: replacing it only made the small print softer and tinted. Per block of the reference's print, on the
    shot's median: correlation of the fine structure with the reference (a few pixels of room for a curved bottle),
    made as soft as the clip; the shot is kept when the area-weighted median reaches `good`. Measured: three sharp
    close-ups of an H3 montage 0.78-0.97 (kept; single blocks at the curved sides down to 0.27 although right, and
    replacing them made the small print pale and pink); a tea box whose big print H3 kept but whose small print it
    changed 0.63 (replaced). One decision for the whole shot: kept and replaced blocks side by side did not fit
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
    if size_l < 250 or extra > 1.0:
        # letters not resolved (a small or soft label): blurred blobs match whatever they say, so nothing is kept
        return keep, 0, len(comps)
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
    if wmed >= good:                                # the print as a whole clearly right
        keep[:] = 1.0
        return keep, 1, len(comps)
    return keep, 0, len(comps)


def _from_plate(plate, fr, H, x0, y0, area, keep_out):
    """The shot's cleaned label laid into one frame: where the plate filled in melted print, its fill (matched to this
    frame's brightness per colour channel), elsewhere the frame itself. Returns (surface, filled mask)."""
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
    soft = cv2.GaussianBlur(fw, (0, 0), 1.0)[..., None]
    sf = fr * (1.0 - soft) + np.clip(bgw * gain, 0.0, 1.0) * soft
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
           stats=None):
    """Put the reference print onto the clip's own surface. Returns (frames, alpha masks, occlusion masks).
    frames: float32 0..1, or uint8 (a long or 4K clip: each frame is turned into floats only while it is worked on).
    inplace: write the result into `frames` (saves a second copy of the clip in memory). keep_alphas=False: no alpha
    masks kept (None returned; saves n x height x width floats). stats: a dict that gets {"restored": frames}.
    print_size: strokes up to this fraction of the print's size count as print (the median window).
    margin: + enlarges, - shrinks the area by this fraction of the print's size; 0 = automatic: an automatic product
    mask is pulled in by 7 % (the clip keeps its own product edges, frame lines, corners and a lid seen from above;
    models keep those, it is the small print that melts), a given mask is enlarged by 3 % (cleans up melted letters
    just outside the reference print).
    soften: the print is made as soft as the clip around it (1 = exactly, 0 = leave it sharp).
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
    out = frames if inplace else np.empty_like(frames)   # in place: frame t is only read again before it is written
    alphas = np.zeros((n, fh, fw), np.float32) if keep_alphas else None
    u8 = frames.dtype == np.uint8

    def fget(t, ys=slice(None), xs=slice(None)):  # one frame (or a part) as float32 0..1
        f = frames[t, ys, xs]
        return f.astype(np.float32) / 255.0 if u8 else f
    occ_full = np.zeros((n, fh, fw), np.uint8)      # sure: in front and hiding the print
    cand_full = np.zeros((n, fh, fw), np.uint8)     # maybe in front; later what is really kept free
    parts = [None] * n
    conf = np.array([c if trk["H"][t] is not None else 0.0 for t, c in enumerate(trk["conf"])], np.float64)
    mc = trk["min_confidence"]
    # confidence ramp, smoothed over +-2 frames so the print fades instead of popping; never on an unsure frame
    ramp = np.clip((conf - mc) / 0.08, 0, 1)
    ramp = np.convolve(np.pad(ramp, 2, mode="edge"), np.ones(5) / 5, mode="valid")
    ramp[conf < mc] = 0.0

    def roi_of(t):
        H = trk["H"][t]
        q = _project(H, region_quad)
        size = math.sqrt(max(cv2.contourArea(q.astype(np.float32)), 1.0))
        pad = int(6 + 3 * feather + edge_margin)
        x0, y0 = np.floor(q.min(0)).astype(int) - pad
        x1, y1 = np.ceil(q.max(0)).astype(int) + pad
        return size, max(0, x0), max(0, y0), min(fw, x1), min(fh, y1)

    # how soft the clip is around the print (its strongest edges outside the print), smoothed over +-4 frames
    soft = np.full(n, np.nan)
    if soften > 0:
        lowest = pyr[-1][1]
        for t in range(n):
            if trk["H"][t] is None or ramp[t] <= 0:
                continue
            size, x0, y0, x1, y1 = roi_of(t)
            e = round(0.12 * size)                  # look a bit further around the print than the paste area
            x0, y0, x1, y1 = max(0, x0 - e), max(0, y0 - e), min(fw, x1 + e), min(fh, y1 + e)
            if x1 - x0 < 8 or y1 - y0 < 8:
                continue
            kk = len(pyr) - 1
            D = np.diag([2.0 ** kk, 2.0 ** kk, 1.0])
            Tm = np.array([[1, 0, -x0], [0, 1, -y0], [0, 0, 1]], np.float64)
            pm = cv2.warpPerspective(lowest, Tm @ trk["H"][t] @ D, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR)
            d = max(3, round(0.04 * size))
            ring = cv2.dilate((pm > 0.5).astype(np.uint8), np.ones((2 * d + 1, 2 * d + 1), np.uint8)) == 0
            # a wider window than the ROI pad: take the frame around it too
            soft[t] = softness(_gray(fget(t, slice(y0, y1), slice(x0, x1))), ring.astype(np.uint8)) or np.nan
        for s0, s1 in trk.get("shots", [(0, n)]):
            v = soft[s0:s1].copy()
            for t in range(s0, s1):
                w = soft[max(s0, t - 4):min(s1, t + 5)]
                w = w[np.isfinite(w)]
                v[t - s0] = np.median(w) if len(w) else np.nan
            soft[s0:s1] = v
        ok = np.isfinite(soft)
        if ok.any():
            log(f"Product Text Restore: softness of the clip around the print {np.nanmin(soft):.1f}-"
                f"{np.nanmax(soft):.1f} px (median {np.nanmedian(soft):.1f})")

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
    prt_w = ((dif0 > float(np.clip(0.3 * p95, 5.0, 10.0))) & (mw > 0)).astype(np.uint8)
    # one polarity: ink on glass is darker than its surface; a highlight in the reference's glass is lighter and is
    # not print (unless strongly coloured, like a blue line). Light print on a dark box: the other way round.
    lab_w, lab_s = _lab(refw), _lab(wide)
    dl = lab_w[..., 0] - lab_s[..., 0]
    chroma = np.linalg.norm(lab_w[..., 1:] - lab_s[..., 1:], axis=2)
    strong = (dif0 > 0.6 * p95) & (mw > 0)
    if strong.sum() > 50:
        light_share = float((dl[strong] > 0).mean())
        if light_share < 0.25:
            prt_w &= ((dl < 0) | (chroma > 32)).astype(np.uint8)
        elif light_share > 0.75:
            prt_w &= ((dl > 0) | (chroma > 32)).astype(np.uint8)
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
    maps_a = np.ascontiguousarray(sr_w, np.float32)
    maps_b = np.ascontiguousarray(np.dstack([cover_w, block_w, prt_w]), np.float32)
    # The ink's colour: unmixing a thin stroke from the reference's surface (cover x ink + (1 - cover) x surface) tints
    # it with whatever lies behind (a pink hand behind the glass gave pink small print). Every print pixel takes the
    # colour of the nearest solid ink pixel instead, a thin stroke without a solid core the shot's typical ink colour.
    solid = (cover_w > 0.85) & (prt_w > 0)
    ink_col_w = None
    typical = None
    if solid.sum() > 20:
        typical = np.median(refw[solid], axis=0).astype(np.float32)
        dist, lab_n = cv2.distanceTransformWithLabels((~solid).astype(np.uint8), cv2.DIST_L2, 5,
                                                      labelType=cv2.DIST_LABEL_PIXEL)
        cols = refw[solid]                          # zero pixels are labelled 1..N in raster order
        ink_col_w = cols[np.clip(lab_n - 1, 0, len(cols) - 1)].astype(np.float32)
        far = dist > max(2.0, 0.012 * szw)
        ink_col_w[far] = typical
        ink_col_w = np.ascontiguousarray(ink_col_w, np.float32)
    S_w_inv = np.linalg.inv(np.diag([scw, scw, 1.0]))
    lum = np.float32([0.299, 0.587, 0.114])
    light_print = bool(prt_w.any() and np.median((refw @ lum)[prt_w > 0]) > np.median((sr_w @ lum)[prt_w > 0]) + 0.05)

    dup_of = trk.get("dup_of") or list(range(n))
    plates = {}
    if area == "label":
        plates = _shot_plates(fget, trk, restore_mask, region_quad, block_w, scw, stroke_ref, light_print, ramp,
                              dup_of, log, ref_gray=_gray(ref).astype(np.float32), cover_w=cover_w, ink_typ=typical)
    k_state = [None, None]                         # print brightness, smoothed within a shot
    for t in range(n):
        H = trk["H"][t]
        if H is None or ramp[t] <= 0 or dup_of[t] != t:   # a repeated frame gets its predecessor's result
            continue
        size, x0, y0, x1, y1 = roi_of(t)
        if x1 - x0 < 4 or y1 - y0 < 4:
            continue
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
            continue
        # the reference-side maps, warped like the print
        Mw = Hroi @ S_w_inv
        sr = cv2.resize(cv2.warpPerspective(maps_a, Mw, (rw * ss, rh * ss), flags=cv2.INTER_LINEAR,
                                            borderMode=cv2.BORDER_REPLICATE), (rw, rh), interpolation=cv2.INTER_AREA)
        mb = cv2.resize(cv2.warpPerspective(maps_b, Mw, (rw * ss, rh * ss), flags=cv2.INTER_LINEAR, borderValue=0),
                        (rw, rh), interpolation=cv2.INTER_AREA)
        cover, block, prt = mb[..., 0], (mb[..., 1] > 0.5).astype(np.uint8), (mb[..., 2] > 0.5).astype(np.uint8)
        ink_col = None
        if ink_col_w is not None:
            ink_col = cv2.resize(cv2.warpPerspective(ink_col_w, Mw, (rw * ss, rh * ss), flags=cv2.INTER_NEAREST,
                                                     borderMode=cv2.BORDER_REPLICATE), (rw, rh),
                                 interpolation=cv2.INTER_AREA)
        if soften > 0 and np.isfinite(soft[t]):
            own = softness(_gray(wimg), (inside > 0).astype(np.uint8)) or 0.7
            extra = soften * math.sqrt(max(soft[t] ** 2 - own ** 2, 0.0))
            if extra > 0.3:                         # the print and its coverage equally soft
                wimg = cv2.GaussianBlur(wimg, (0, 0), extra)
                cover = cv2.GaussianBlur(cover, (0, 0), extra)
        if fine_fit > 0:
            wimg, wmsk = _fine_fit(wimg, wmsk, fr, inside, size, fine_fit)
            inside = (wmsk > 0.5).astype(np.float32)
            if inside.sum() < 16:
                continue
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
        k_raw = 1.0
        if light_print and prt.any():               # light print on a darker surface
            near = (hole > 0) & (inside > 0)
            if near.any():
                pf, pw = np.percentile((fr @ lum)[near], 97), np.percentile((wimg @ lum)[prt > 0], 97)
                k_raw = float(np.clip(pf / max(pw, 0.05), 0.6, 1.4))
        shot_t = next((i for i, (a_, b_) in enumerate(trk.get("shots", [(0, n)])) if a_ <= t < b_), 0)
        if k_state[0] is None or k_state[1] != shot_t:
            k_now = k_raw
        else:
            k_now = 0.85 * k_state[0] + 0.15 * k_raw
        k_state[0], k_state[1] = k_now, shot_t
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
            cand_full[t, y0:y1, x0:x1] = cand_d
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
            shot_key = next(((a_, b_) for a_, b_ in trk.get("shots", [(0, n)]) if a_ <= t < b_), None)
            plate = plates.get(shot_key)
            if plate is not None:
                sf, ink = _from_plate(plate, fr, H, x0, y0, inside > 0, occ_d > 0)
            else:
                sf, ink = _clean_background(fr, inside > 0, near_print > 0, stroke_px, light_print, occ_d > 0,
                                            block > 0)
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
            relit = cover * ink_ref * k_now + (1 - cover) * sf
        relit = np.clip(relit, 0, 1)
        if debug is not None and t in debug.get("maps_for", ()):
            debug.setdefault("maps", {})[t] = {"roi": (x0, y0, x1, y1), "sf": sf.copy(), "relit": relit.copy(),
                                               "cover": cover[..., 0].copy(), "ink": ink.copy(), "wimg": wimg.copy(),
                                               "hole": hole.copy(), "clean": clean.astype(np.float32),
                                               "depth": depth.copy(), "thr": thr_i, "base": base.copy()}
        if occlusion == "auto" and occ.sum() > 0.6 * inside.sum():   # mostly "covered": rather a bad fit than a hand
            ramp[t] = 0.0
            continue
        occ_full[t, y0:y1, x0:x1] = occ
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
            wmsk = wmsk * np.clip(dist / max(1.0, 0.03 * size), 0.0, 1.0)
            if plate is not None and plate[5].max() > 0:
                Q_, _, _, _, _, keep_l = plate
                A_ = np.array([[1, 0, -x0], [0, 1, -y0], [0, 0, 1.0]]) @ H @ np.linalg.inv(Q_)
                wmsk = wmsk * (1.0 - cv2.warpPerspective(keep_l, A_, (rw, rh), flags=cv2.INTER_LINEAR, borderValue=0))
        parts[t] = (x0, y0, x1, y1, relit.astype(np.float16), wmsk.astype(np.float16))
        if progress:
            progress(t + 1, 2 * n)

    # the frames that really change, per shot: "in front" has to be sure in at least 2 of 5 of them (a hand stays a
    # while, a false alarm on a soft frame comes alone)
    uniq_of_shot = {}
    for s0, s1 in trk.get("shots", [(0, n)]):
        u = [t for t in range(s0, s1) if dup_of[t] == t]
        for i, t in enumerate(u):
            uniq_of_shot[t] = (u, i)
    for t in range(n):
        if dup_of[t] != t:                          # exactly the result of the frame it repeats
            out[t] = out[dup_of[t]]
            if alphas is not None:
                alphas[t] = alphas[dup_of[t]]
            cand_full[t] = cand_full[dup_of[t]]
            continue
        frame = fget(t).copy() if not u8 else fget(t)
        p = parts[t]
        if p is not None and ramp[t] > 0:
            x0, y0, x1, y1, relit, wmsk = p
            relit, wmsk = relit.astype(np.float32), wmsk.astype(np.float32)
            a = wmsk.copy()
            if edge_margin > 0:
                e = max(1, round(edge_margin))
                a = cv2.erode(a, np.ones((2 * e + 1, 2 * e + 1), np.uint8))
            if feather > 0:
                a = cv2.GaussianBlur(a, (0, 0), feather)
            # "in front" has its shape from this frame; frames close by only have to be sure of something in front
            # near the same place (a hand moves, so not on the same pixels)
            u, i = uniq_of_shot.get(t, ([t], 0))
            near = u[max(0, i - 2):i + 3]
            cur = cand_full[t, y0:y1, x0:x1]
            occ = np.zeros(cur.shape, np.float32)
            if cur.any():
                kk = max(3, round(0.04 * math.sqrt((x1 - x0) * (y1 - y0))))
                ker = np.ones((2 * kk + 1, 2 * kk + 1), np.uint8)
                votes = sum((cv2.dilate(occ_full[j, y0:y1, x0:x1], ker) > 0).astype(np.float32) for j in near)
                occ = ((cur > 0) & (votes >= min(2, len(near)))).astype(np.float32)
            cand_full[t] = 0
            cand_full[t, y0:y1, x0:x1] = occ > 0
            if occluders is not None:
                om = occluders[min(t, len(occluders) - 1), y0:y1, x0:x1]
                occ = np.maximum(occ, (om > 0.5).astype(np.float32))
                cand_full[t, y0:y1, x0:x1] = occ > 0
            if occ.any():
                # a soft edge, a little wider than the paste edge: no hard rim of melted print around a finger
                occ = cv2.GaussianBlur(occ, (0, 0), max(1.5, feather, 0.006 * math.sqrt((x1 - x0) * (y1 - y0))))
                a = a * (1.0 - np.clip(occ * 1.5, 0, 1))
            a = np.clip(a * strength * ramp[t], 0, 1)
            frame[y0:y1, x0:x1] = frame[y0:y1, x0:x1] * (1 - a[..., None]) + relit * a[..., None]
            if alphas is not None:
                alphas[t, y0:y1, x0:x1] = a
        else:
            cand_full[t] = 0
        out[t] = _u8(frame) if out.dtype == np.uint8 else frame
        if progress:
            progress(n + t + 1, 2 * n)
    used = int(sum(1 for t in range(n) if parts[t] is not None and ramp[t] > 0))
    if stats is not None:
        stats["restored"] = used + sum(1 for t in range(n) if dup_of[t] != t and parts[dup_of[t]] is not None
                                         and ramp[dup_of[t]] > 0)
    kept = int(sum(1 for t in range(n) if cand_full[t].any()))
    log(f"Product Text Restore: print restored in {used} of {n} frames" +
        (f", something in front of it in {kept}" if kept else ""))
    return out, alphas, cand_full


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
