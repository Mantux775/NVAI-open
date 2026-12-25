"""Farben geschriebener Videos (seit 1.9.16). MP4 speichert Bilder als YUV; zurückrechnen lässt sich das nach zwei Normen,
BT.601 (SD) und BT.709 (HD). swscale rechnet ohne Angabe nach BT.601 und schreibt nichts dazu, Browser und Abspieler nehmen
für HD ohne Angabe BT.709: Exportierte Filme und MiniMax-Clips zeigten im Browser andere Farben als das Bild, aus dem sie
entstanden (Farbfelder in Chrome gemessen: Haut +5/+3/-3 von 255, Rot bis +17; mit Angabe höchstens 1). Läuft in den
Video-Werkzeugen unter ComfyUIs Python (braucht av)."""
from __future__ import annotations

from typing import Any

from av.video.reformatter import Interpolation, VideoReformatter

# Kennzahlen nach ITU-T H.273, dieselben wie bei ComfyUIs SaveVideo: Farbraum und Matrix BT.709, Tonwerte sRGB, Umfang 16-235
PRIMARIES, TRANSFER, MATRIX, LIMITED = 1, 13, 1, 1
TRANSFER_PRORES = 1  # ProRes kennt sRGB nicht, Schnittprogramme erwarten BT.709
# Gemessen an 8160 Farbfeldern: alte Clips (BT.601) im Mittel 0,8 statt 2,9 von 255 daneben, 1-3 ms je 1080p-Bild
EXACT = Interpolation.BILINEAR | Interpolation.ACCURATE_RND | Interpolation.FULL_CHR_H_INT


class Yuv709:
    """Kennzeichnet eine Videospur als BT.709 und bringt jedes Bild in ihre Größe und ihr Format. Nach width, height und
    pix_fmt der Spur anlegen, dann `spur.encode(yuv(bild))`. YUV-Bilder ohne Angabe gelten als BT.601: So schrieb NVAI-open
    selbst bis 1.9.15, und so rechnet auch ffmpeg."""

    def __init__(self, stream: Any) -> None:
        ctx = stream.codec_context
        self.transfer = TRANSFER_PRORES if ctx.name.startswith("prores") else TRANSFER
        ctx.color_primaries, ctx.color_trc, ctx.colorspace, ctx.color_range = PRIMARIES, self.transfer, MATRIX, LIMITED
        self.size, self.format = (ctx.width, ctx.height), ctx.pix_fmt
        self._scaler = VideoReformatter()

    def __call__(self, frame: Any) -> Any:
        if not (frame.format.name == self.format and (frame.width, frame.height) == self.size
                and int(frame.colorspace) == MATRIX and int(frame.color_range) in (0, LIMITED)):
            frame = self._scaler.reformat(frame, *self.size, self.format, dst_colorspace=MATRIX, dst_color_range=LIMITED,
                                          interpolation=EXACT)
        frame.color_primaries, frame.color_trc = PRIMARIES, self.transfer  # ProRes liest sie am Bild, nicht an der Spur
        return frame


def copy_tags(source: Any, stream: Any) -> None:
    """Farbangaben einer fremden Aufnahme übernehmen, ohne umzurechnen: neu kodiert sieht sie aus wie zuvor. Bilder in
    yuv420p haben immer den Umfang 16-235."""
    a, b = source.codec_context, stream.codec_context
    b.color_primaries, b.color_trc, b.colorspace, b.color_range = a.color_primaries, a.color_trc, a.colorspace, LIMITED


def mux_audio(box, stream, frames, rate: int) -> None:
    """Ton neu kodieren, ohne dass er rutscht: Nur mit Zeitstempeln weist die Datei den Vorlauf des AAC-Kodierers aus (1024 Werte).
    Ohne sie lag er 21 ms zu spät (48 kHz), nach jedem Durchgang ein Stück mehr."""
    from fractions import Fraction
    pos = 0
    for frame in frames:
        frame.pts, frame.time_base = pos, Fraction(1, rate)
        pos += frame.samples
        for packet in stream.encode(frame):
            box.mux(packet)
    for packet in stream.encode(None):
        box.mux(packet)
