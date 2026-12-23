"""Was ein Auftrag offen lässt (seit 1.9.16): Größe, Länge, Bildrate und Qualität nach Modell und Karte, an einer Stelle
für REST, MCP, Zeitschätzung und Studio.

Bis 1.9.15 füllte jeder Weg für sich: das Schema mit 1024², 10 s und 832 × 480 bei 16 fps, der MCP-Server mit der Vorwahl des
Modells, die Zeitschätzung mit 1024² und 10 s. LTX-2.5 rechnete über REST ohne Größe 3 s in 832 × 480 statt 5 s in 1080p,
und ein hochkantes Startbild ohne Größe wurde quer beschnitten.
"""

from __future__ import annotations

import math
from typing import Any

from . import config, db, imagesize, registry

IMAGE_PIXELS = 1024 * 1024  # ohne Vorwahl des Modells
IMAGE_MAX_SIDE = 2048  # Zwilling: flow/studio/logic.ts imageSize
VIDEO_SIZE = (832, 480)
AUDIO_SECONDS = 10.0
_KINDS = {"txt2img": "image", "txt2video": "video", "txt2audio": "audio"}


def picture_size(asset_id: str | None) -> tuple[int, int] | None:
    """Breite und Höhe eines Bildes oder Videos aus dem Verlauf, aufrecht: aus der Datei, sonst aus den Angaben am Asset."""
    asset = db.get_asset(asset_id) if asset_id else None
    if asset is None:
        return None
    try:
        dims = imagesize.size(config.ASSET_DIR / asset.filename)
    except OSError:
        dims = None
    if dims:
        return dims
    try:
        w, h = int((asset.meta or {}).get("width") or 0), int((asset.meta or {}).get("height") or 0)
    except (TypeError, ValueError):
        return None
    return (w, h) if w > 0 and h > 0 else None


def fit_size(w: int, h: int, best: tuple[int, int], grid: int) -> dict[str, int]:
    """Videogröße im Seitenverhältnis w:h (seit 1.9.16): höchstens so viele Bildpunkte wie das Format `best` des Modells,
    keine Seite länger als dessen lange und nicht größer als w × h, auf dem Raster `grid`. Passt `best` selbst (16:9, 9:16),
    bleibt es dabei. Bis 1.9.15 rechneten Studio-Projekte in 1:1, 4:5 und 2,31:1 in 16:9 bzw. 9:16: Das Startbild wurde
    beschnitten (4:5 um 31 % der Breite), und im Schnitt standen Balken."""
    a, b = max(best), min(best)
    long_p, short_p = max(w, h), min(w, h)
    ratio = long_p / short_p
    if abs(ratio / (a / b) - 1) < 0.06:
        long_side, short_side = a, b
    else:
        k = min(1.0, a / long_p, math.sqrt(a * b / (long_p * short_p)))
        near = [{int(f(x * k / grid)) * grid for f in (math.floor, math.ceil)} for x in (long_p, short_p)]
        fits = [(x, y) for x in near[0] for y in near[1] if x <= a and y >= 256 and x * y <= a * b * 1.03]
        long_side, short_side = min(fits or [(a, b)], key=lambda s: (round(abs(s[0] / s[1] / ratio - 1), 3), -s[0] * s[1]))
    return {"width": long_side, "height": short_side} if w >= h else {"width": short_side, "height": long_side}


def image_size(w: int, h: int, pixels: int = IMAGE_PIXELS, max_side: int = IMAGE_MAX_SIDE) -> dict[str, int]:
    """Bildgröße im Seitenverhältnis w:h mit rund `pixels` Bildpunkten: Vielfache von 16, die lange Seite höchstens
    `max_side`. Beide Seiten werden gemeinsam gekürzt (bis 1.9.15 jede für sich: aus 16:9 mit 4 MP wurden 2048 × 1536)."""
    scale = min((pixels / (w * h)) ** 0.5, max_side / max(w, h))
    return {"width": max(256, int(w * scale + 1e-6) // 16 * 16), "height": max(256, int(h * scale + 1e-6) // 16 * 16)}


def video_box(entry: dict[str, Any] | None, feats: dict[str, Any]) -> tuple[tuple[int, int], int]:
    """Bestes Format des Modells auf dieser Karte (lange, kurze Seite) und das Raster seiner Seiten: die Vorwahl
    (features.recommended.size), bei Modellen mit eigenem Bilderraster ohne Vorwahl in einem Durchgang (MiniMax H3) der
    Entwurf (features.draft_final) bzw. ihr größtes Format, sonst 832 × 480."""
    rec = feats.get("recommended") or {}
    sizes = feats.get("sizes") or []
    size = rec.get("size") if rec.get("quality") != "refine" else None  # die Größe von „Bestes Bild“ braucht zwei Durchgänge
    if not size and feats.get("frame_rule"):
        draft = (feats.get("draft_final") or {}).get("draft")
        base = [draft] if draft else sizes
        if base:
            size = (max(max(s["w"], s["h"]) for s in base), max(min(s["w"], s["h"]) for s in base))
    best = (int(max(size)), int(min(size))) if size else VIDEO_SIZE
    if (entry or {}).get("family") == "ltx25" and (entry or {}).get("engine") != "sdcpp":
        return best, 64  # zwei Stufen, die erste in halber Größe auf Vielfachen von 32
    if feats.get("frame_rule"):
        return best, 32
    # Raster aus den Formaten, die das Modell nennt (Wan 2.2 A14B: 16, LTX-2.5 über Vulkan: 32)
    sides = [x for s in sizes for x in (s["w"], s["h"])]
    return best, min(64, math.gcd(*sides)) if sides else 32


def clip_size(w: int, h: int, entry: dict[str, Any] | None = None) -> tuple[int, int]:
    """Format des neuen Stücks beim Verlängern und Anschließen (LTX-2.5): das des Videos auf dem nächsten Vielfachen von 64,
    ein größeres (4K) verkleinert auf das, was das Modell auf dieser Karte rechnet. Bis 1.9.15 abgerundet: Aus 1920 × 1080
    (jeder exportierte Film) wurden 1920 × 1024, beschnitten und beim Anfügen gestreckt, das Bild sprang an der Naht."""
    best, grid = video_box(entry, registry.features_for(entry)) if entry else ((1920, 1088), 64)
    a, b = max(best[0], 1024), max(best[1], 576)
    k = min(1.0, a / max(w, h), math.sqrt(a * b * 1.03 / (w * h)))

    def snap(x: float) -> int:
        return max(256, int(x / grid + 0.5) * grid)

    # Das Stück wird beim Anfügen auf das Format des Videos zurückskaliert; bis 3,5 % andere Seiten sieht man dabei nicht.
    # Sonst ein etwas größeres Format, das besser passt (832 × 480 rechnet als 896 × 512)
    tries: list[tuple[float, int, int]] = []
    for step in range(5):
        x = snap(w * k) + step * grid
        y = snap(x * h / w)
        if step and (x > w * k * 1.25 or max(x, y) > a or x * y > a * b * 1.03):
            break
        off = abs(x * h / (y * w) - 1)
        if off < 0.035:
            return x, y
        tries.append((off, x, y))
    return min(tries)[1:]


def refine_size(w: int, h: int) -> dict[str, int]:
    """„Bestes Bild“ von MiniMax H3 (seit 1.9.15) im Seitenverhältnis w:h, rund 2 MP (16:9: 1920 × 1056). Eine Anfrage nimmt
    höchstens 1920 je Seite; der Auftrag rechnet daraus wieder dieselbe Größe (tela.refine_sizes)."""
    from . import tela
    a, b = tela.refine_sizes(w, h)[1]
    k = min(1.0, 1920 / max(a, b))
    return {"width": int(a * k) // 16 * 16, "height": int(b * k) // 16 * 16}


def _sides(p: dict[str, Any], base: tuple[int, int], grid: int) -> dict[str, int]:
    """Breite und Höhe; nennt der Auftrag nur eine Seite, die andere im selben Seitenverhältnis dazu."""
    w, h = p.get("width"), p.get("height")
    if w and not h:
        return {"height": max(256, round(int(w) * base[1] / base[0] / grid) * grid)}
    if h and not w:
        return {"width": max(256, round(int(h) * base[0] / base[1] / grid) * grid)}
    return {} if w else {"width": base[0], "height": base[1]}


def _image(p: dict[str, Any], feats: dict[str, Any]) -> dict[str, Any]:
    rec = (feats.get("recommended") or {}).get("size")
    base = (int(rec[0]), int(rec[1])) if rec else (1024, 1024)
    # Überarbeiten, Bearbeiten, Füllen und ControlNet: das Format der Vorlage, sonst fiele ein Teil des Bildes weg
    src = picture_size(p.get("image_asset_id")) or picture_size(p.get("controlnet_image_asset_id"))
    if src:
        s = image_size(*src, base[0] * base[1])
        base = (s["width"], s["height"])
    return _sides(p, base, 16)


def _video(p: dict[str, Any], entry: dict[str, Any], feats: dict[str, Any]) -> dict[str, Any]:
    rec = feats.get("recommended") or {}
    best = p.get("recommended") is not False
    out: dict[str, Any] = {}
    # Die Qualität zuerst, sie bestimmt das Format mit
    quality = p.get("quality")
    if quality is None and entry.get("family") == "ltx25":
        plain = any(p.get(k) for k in ("end_image_asset_id", "loop", "guide_asset_id"))  # diese Wege kennen kein DFR
        quality = out["quality"] = ("dfr" if best and rec.get("quality") == "dfr" and feats.get("dfr") and not plain
                                    else "standard")
    asked = max(int(p.get("width") or 0), int(p.get("height") or 0))
    refine = bool(feats.get("refine")) and (quality == "refine" or (
        quality is None and best and rec.get("quality") == "refine" and not p.get("ripple") and not 0 < asked <= 1344))
    if refine and quality is None:
        out["quality"] = "refine"
    # Format: das des Clips, der weitergeht; sonst im Seitenverhältnis des Start-, End- oder Layoutbilds das beste des
    # Modells
    box, grid = video_box(entry, feats)
    base = (1920, 1056) if refine else box
    clip = picture_size(p.get("extend_asset_id")) or picture_size(p.get("chain_asset_id"))
    src = next((d for k in ("image_asset_id", "end_image_asset_id", "guide_asset_id") if (d := picture_size(p.get(k)))), None)
    if clip:
        base = clip_size(*clip, entry)  # wie jobs._prepare_extension
    elif src:
        k = max(1.0, 4096 / max(src))  # fit_size vergrößert nicht; ein kleines Bild rechnet trotzdem im Format des Modells
        s = refine_size(*src) if refine else fit_size(round(src[0] * k), round(src[1] * k), box, grid)
        base = (s["width"], s["height"])
    out.update(_sides(p, base, grid))
    fps = int(p.get("fps") or feats.get("fps") or 16)
    secs = rec.get("seconds") if best else None
    out["fps"] = fps
    out["frames"] = int(round(float(secs) * fps)) + 1 if secs else int(feats.get("default_frames") or 49)
    return out


def fill(kind: str, p: dict[str, Any], entry: dict[str, Any] | None = None) -> dict[str, Any]:
    """Setzt in `p`, was ein Bild-, Video- oder Tonauftrag offen lässt (fehlt oder None), und gibt nur das Gesetzte zurück.
    Ausdrückliches bleibt immer, wie es ist. LoRAs, Sparse und INT8-Attention setzt weiter jobs._apply_recommended."""
    art = _KINDS.get(kind)
    if art is None:
        return {}
    if entry is None:
        entry = registry.get_entry(p.get("model_id") or registry.get_active_model(art) or "")
    feats = registry.features_for(entry) if entry else {}
    if kind == "txt2img":
        found = _image(p, feats)
    elif kind == "txt2video":
        found = _video(p, entry or {}, feats)
    else:
        found = {"seconds": float((feats.get("recommended") or {}).get("seconds") or AUDIO_SECONDS)}
    done = {k: v for k, v in found.items() if p.get(k) is None}
    p.update(done)
    return done
