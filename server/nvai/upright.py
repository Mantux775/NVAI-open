"""Aufrechte Bilder aus Handyvideos (seit 1.9.16): Viele Handys speichern Hochformat quer und legen die Drehung nur als
Anzeigematrix in die Datei. Browser und ffmpeg drehen beim Abspielen, PyAV liefert die Bilder ungedreht: Export, letztes
Bild, Greenscreen und Rückwärts lagen quer. Läuft in den Video-Werkzeugen unter ComfyUIs Python (braucht av, numpy).

Dazu der Anfang der Zeitachse (seit 1.10.0, start): Camcorder- und TS-Aufnahmen beginnen selten bei 0."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Iterator

import av
import numpy as np


# MP4 und WebM spielt der Browser selbst und zeigt sie in der Zeit der Datei; erst ab diesem Versatz bekommen sie eine
# Vorschau, die bei 0 beginnt (studio.make_preview). Alle übrigen Formate haben immer eine.
PLAYED_BY_BROWSER = (".mp4", ".m4v", ".webm")
OFFSET_MIN_S = 0.5


def start(container: Any) -> float:
    """Die Sekunde, bei der die Zeitachse der Datei beginnt: das erste Bild, ohne Bild der erste Klang. Schnitt, Länge und
    Vorschau zählen ab dort, wer nach der Zeit eines Bildes oder Tons fragt, zieht das hier ab. Bis 1.9.16 zeigte der Export
    bei einer .mts, die bei 3600 s beginnt, nur das erste Bild und ließ den Ton weg, und eine MP3 lag 25 ms zu spät (so viel
    Vorlauf ihres Encoders lässt FFmpeg weg). 0.0 bei Dateien ab null und bei negativem Anfang."""
    begin = float(container.start_time / av.time_base) if container.start_time else 0.0
    if container.streams.video:
        s = container.streams.video[0]
        if s.start_time is not None and s.time_base:
            begin = float(s.start_time * s.time_base)
    small = OFFSET_MIN_S if Path(str(container.name)).suffix.lower() in PLAYED_BY_BROWSER else 0.0
    return begin if begin > small else 0.0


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
