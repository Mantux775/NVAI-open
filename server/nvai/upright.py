"""Aufrechte Bilder aus Handyvideos (seit 1.9.16): Viele Handys speichern Hochformat quer und legen die Drehung nur als
Anzeigematrix in die Datei. Browser und ffmpeg drehen beim Abspielen, PyAV liefert die Bilder ungedreht: Export, letztes
Bild, Greenscreen und Rückwärts lagen quer. Läuft in den Video-Werkzeugen unter ComfyUIs Python (braucht av, numpy)."""
from __future__ import annotations

from typing import Any, Iterator

import av
import numpy as np


def turns(frame: Any) -> int:
    """Vierteldrehungen gegen den Uhrzeigersinn (np.rot90), bis das Bild aufrecht steht. PyAV liefert die Anzeigematrix
    als rotation in Grad (av_display_rotation_get)."""
    return int(round(float(getattr(frame, "rotation", 0) or 0) / 90.0)) % 4


def upright(frame: Any) -> Any:
    """Das Bild aufrecht, mit seiner Zeit; ungedrehte Bilder kommen unverändert zurück."""
    k = turns(frame)
    if not k:
        return frame
    rgb = np.ascontiguousarray(np.rot90(frame.to_ndarray(format="rgb24"), k))
    out = av.VideoFrame.from_ndarray(rgb, format="rgb24")
    out.pts, out.time_base = frame.pts, frame.time_base
    return out


def frames(container: Any) -> Iterator[Any]:
    """Alle Bilder der ersten Videospur ab der aktuellen Stelle, aufrecht."""
    for frame in container.decode(container.streams.video[0]):
        yield upright(frame)


def size(path: str) -> tuple[int, int]:
    """Breite und Höhe, wie das Video angezeigt wird."""
    with av.open(path) as c:
        ctx = c.streams.video[0].codec_context
        width, height = ctx.width, ctx.height
        for frame in c.decode(video=0):
            return (height, width) if turns(frame) % 2 else (width, height)
    return width, height
