"""Pictures for the written guide: cut-outs from the shots, side by side, with green numbers where to click.

    row([cut("menu_hover", 0, 552, 700, 250, marks=[(1, *spot("row")), (2, *beside("new_scene"))])], "new-scene.jpg")

In pictures.py of the work folder, started with `tutorial pictures <folder>`. Positions are points of the 1600 x 900 page.
"""
from __future__ import annotations

from pathlib import Path

import cv2
from PIL import Image, ImageDraw, ImageFont

import composer

BACKGROUND, GREEN = (13, 17, 21), (118, 185, 0)
TARGET = Path("pictures")                                # set by tutorial.py


def _font(size: int) -> ImageFont.FreeTypeFont:
    for name in ("segoeuib.ttf", "Arial Bold.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def _corners(p: Image.Image, r: int = 14) -> Image.Image:
    m = Image.new("L", (p.width * 2, p.height * 2), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, p.width * 2 - 1, p.height * 2 - 1), r * 2, fill=255)
    return m.resize(p.size, Image.LANCZOS)


def number(p: Image.Image, x: float, y: float, n: int, size: int = 34) -> None:
    """A green circle with a number, its center at x, y of this picture."""
    k = size * 4
    g = Image.new("RGBA", (k, k), (0, 0, 0, 0))
    d = ImageDraw.Draw(g)
    d.ellipse((4, 4, k - 5, k - 5), fill=(*GREEN, 255), outline=(255, 255, 255, 255), width=8)
    d.text((k // 2, k // 2 - 4), str(n), font=_font(k * 6 // 10), fill=(10, 14, 8, 255), anchor="mm")
    g = g.resize((size, size), Image.LANCZOS)
    p.paste(g, (int(x - size / 2), int(y - size / 2)), g)


def beside(name: str) -> tuple[float, float]:
    """Right next to an element the recorder found, so the number does not cover its text."""
    x, y, w, h = composer.box(name)
    return x + w + 16, y + h / 2


def cut(shot: str, x: float, y: float, w: float, h: float, scale: float = 1.5, marks=(), size: int = 34) -> Image.Image:
    """This part of a shot. marks: (number, x, y) in points of the page."""
    b = composer.load(shot)
    k = b.shape[1] / composer.VW
    p = Image.fromarray(cv2.cvtColor(b, cv2.COLOR_BGR2RGB)).crop(tuple(round(v * k) for v in (x, y, x + w, y + h)))
    p = p.resize((round(w * scale), round(h * scale)), Image.LANCZOS)
    for n, mx, my in marks:
        number(p, (mx - x) * scale, (my - y) * scale, n, size)
    return p


def stack(parts: list[Image.Image], gap: int = 14) -> Image.Image:
    """Pictures below one another, as one part of a row."""
    b = Image.new("RGB", (max(p.width for p in parts), sum(p.height for p in parts) + gap * (len(parts) - 1)), BACKGROUND)
    y = 0
    for p in parts:
        b.paste(p, (0, y), _corners(p))
        y += p.height + gap
    return b


def row(parts: list[Image.Image], name: str, gap: int = 22, margin: int = 22, quality: int = 88) -> Path:
    """Pictures side by side, saved as pictures/<name>."""
    b = Image.new("RGB", (sum(p.width for p in parts) + gap * (len(parts) - 1) + 2 * margin,
                          max(p.height for p in parts) + 2 * margin), BACKGROUND)
    x = margin
    for p in parts:
        b.paste(p, (x, margin), _corners(p))
        x += p.width + gap
    TARGET.mkdir(parents=True, exist_ok=True)
    b.save(TARGET / name, quality=quality, optimize=True, progressive=True)
    print(TARGET / name, b.size, f"{(TARGET / name).stat().st_size / 1000:.0f} kB")
    return TARGET / name
