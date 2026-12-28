"""Studio-Export (studio.render_plan → MP4). Läuft im ComfyUI-venv wie video_tools.py: PyAV 18 bringt NVENC,
AMF und QSV mit (gemessen 26.10.2026 auf der RTX 5060 Ti: h264/hevc/av1_nvenc 1080p mit 84–97 fps), NumPy und SciPy
für Bild und Ton. Ausgabe: JSON-Zeilen mit Fortschritt, zuletzt {"done": true, …}.

    python studio_render.py <plan.json> <ziel> [<vorschau.mp4>]

Wie bei FilmCraft ist der Hardware-Encoder ein Angebot mit geprüftem Rückfall: Er wird an einem Probebild geöffnet;
klappt das nicht (keine NVIDIA-, AMD- oder Intel-Grafik, alter Treiber), kodiert die Software (libx264/x265/SVT-AV1).
Zum Weiterverarbeiten ohne Qualitätsverlust: FFV1 in MKV (verlustfrei, Ton als Float-PCM) und ProRes 4444 in MOV
(Ton 24 Bit). Gelesen wird aus den verlustfreien Mastern der erzeugten Videos (studio.render_plan), so komprimiert
nur der Export selbst.

Einpassen: Weicht das Seitenverhältnis höchstens 5 % ab, füllt das Bild den Rahmen und der Rand wird abgeschnitten
(LTX-2.5 rechnet 1080p als 1920 × 1088: 8 Zeilen weg statt das ganze Bild um 0,7 % zu verkleinern und
schwarze Ränder); sonst passt es mit schwarzen Rändern hinein. Seit 1.9.1 wählt der Plan die Art ("fit"): "fit" wie
eben, "fill" füllt immer und schneidet ab (waagerechte Lage "fit_anchor_x", 0 links bis 1 rechts), "blur" zeigt das
ganze Bild vor einer unscharfen, abgedunkelten Vergrößerung desselben Bildes statt schwarzer Balken (Social-Paket:
16:9-Film im Hochformat).

Bild: V1 unten, V2, V3 … darüber (deckend, ins Format eingepasst); ausgeblendete Spuren fehlen im Plan. Ein Übergang
am Anfang eines Clips mischt ihn mit dem vorherigen Clip derselben Spur (ohne den mit dem Bild darunter bzw. Schwarz);
der vorige läuft dafür über sein Ende hinaus weiter, so weit sein Material reicht, sonst steht sein letztes Bild.
Arten: Überblendung, Abblende über Schwarz bzw. Weiß (erste Hälfte ab-, zweite aufblenden), Wischblende von links mit
weicher Kante. Geschwindigkeit: Medienzeit = In + Zeit im Clip × Geschwindigkeit (Bilder werden wiederholt oder
übersprungen), der Ton wird mit atempo gedehnt und behält seine Tonhöhe wie die Vorschau im Browser.
Ton: alle Clips mit Ton (auch die Tonspur der Videos), Lautstärke je Clip, Übergänge als Ein- und Ausblenden; danach
integrierte Lautheit nach ITU-R BS.1770 auf −14 LUFS und der Limiter von NVAI-open (comfy_nodes/nvai_audio.py) auf
−2,5 dBFS, weil AAC bis knapp 2 dB überschwingt (gemessen 24.10.).
"""
from __future__ import annotations

import io
import json
import sys
import time
from fractions import Fraction
from pathlib import Path
from typing import Any

import av
import numpy as np
from PIL import Image, ImageFilter, ImageOps
from scipy.signal import lfilter

sys.path.insert(0, str(Path(__file__).resolve().parent / "comfy_nodes"))
sys.path.append(str(Path(__file__).resolve().parent))   # -I lässt den eigenen Ordner weg; upright liegt hier
import upright as up  # noqa: E402
import video_color as vc  # noqa: E402
import nvai_audio  # noqa: E402  (Limiter, gleiche Kurve wie beim Erzeugen)

ENCODERS = {
    "h264": ["h264_nvenc", "h264_amf", "h264_qsv", "libx264"],
    "hevc": ["hevc_nvenc", "hevc_amf", "hevc_qsv", "libx265"],
    "av1": ["av1_nvenc", "av1_amf", "av1_qsv", "libsvtav1"],
    "ffv1": ["ffv1"],
    "prores": ["prores_ks"],
}
# Abweichend von MP4 mit 4:2:0 und AAC
PIX_FMT = {"ffv1": "bgr0", "prores": "yuv444p10le"}
CONTAINER = {"ffv1": "matroska", "prores": "mov"}
AUDIO_CODEC = {"ffv1": "pcm_f32le", "prores": "pcm_s24le"}
COVER_TOLERANCE = 0.05
PREVIEW_BITRATE = 8_000_000  # H.264-Vorschau neben MKV/ProRes, nur zum Ansehen im Browser
TIME_SLACK = 0.001  # s; kürzer als jedes Bild (120 fps: 8,3 ms)


LANG = "en"  # Sprache der Stufen und Meldungen; main setzt sie aus dem Plan (Sprache des Auftrags)


def L(de: str, en: str) -> str:
    return de if LANG == "de" else en


def emit(**msg: Any) -> None:
    print(json.dumps(msg), flush=True)


# --------------------------------------------------------------------------------------------- Encoder

def _encoder_options(name: str, bitrate: int | None) -> dict[str, str]:
    if name == "ffv1":
        return {"level": "3", "slices": "16", "slicecrc": "1", "g": "1"}
    if name == "prores_ks":
        return {"profile": "4", "vendor": "apl0"}  # 4444
    if name.endswith("_nvenc"):
        opts = {"preset": "p5", "tune": "hq", "rc": "vbr"}
    elif name.endswith("_amf"):
        opts = {"quality": "quality", "rc": "vbr_peak"}
    elif name.endswith("_qsv"):
        opts = {"preset": "slow"}
    elif name == "libsvtav1":
        opts = {"preset": "8"}
    else:
        opts = {"preset": "medium"}
    if not bitrate and name in ("libx264", "libx265"):
        opts["crf"] = "18"
    return opts


def pick_encoder(codec: str, width: int, height: int, fps: Fraction, bitrate: int | None) -> str:
    """Erster Encoder, der ein Probebild in dieser Größe kodiert."""
    tried = []
    for name in ENCODERS[codec]:
        if name not in av.codecs_available:
            continue
        try:
            with av.open(io.BytesIO(), "w", format=CONTAINER.get(codec, "mp4")) as probe:
                s = probe.add_stream(name, rate=fps)
                s.width, s.height, s.pix_fmt = width, height, PIX_FMT.get(codec, "yuv420p")
                if bitrate:
                    s.bit_rate = bitrate
                s.options = _encoder_options(name, bitrate)
                frame = av.VideoFrame.from_ndarray(np.zeros((height, width, 3), np.uint8), format="rgb24")
                for pkt in s.encode(frame):
                    probe.mux(pkt)
                for pkt in s.encode():
                    probe.mux(pkt)
            return name
        except Exception as exc:  # noqa: BLE001 - nächster Encoder
            tried.append(f"{name}: {str(exc)[:80]}")
    raise SystemExit(L("Kein Encoder für ", "No encoder for ") + codec + L(" verfügbar: ", " available: ")
                     + "; ".join(tried))


# -------------------------------------------------------------------------------------------- Bilder

FIT_MODE = "fit"     # Art des Einpassens aus dem Plan (siehe Moduldoku)
FIT_ANCHOR_X = 0.5   # bei "fill": waagerechte Lage des Ausschnitts
PROJECT_SIZE = (0, 0)  # Format des Projekts: Texte laufen in seinem Bildbereich mit (Social-Paket, seit 1.9.1)
SAFE_AREA = (0.0, 0.0, 0.0, 0.0)  # oben, rechts, unten, links: Texte bleiben dort heraus (Social-Paket, seit 1.9.1)


def content_rect(w: int, h: int) -> tuple[float, float, float, float]:
    """Wo ein Bild im Projektformat im Ausgabebild landet (wie fit): links, oben, Breite, Höhe. Texte der Textspur
    werden darin gezeichnet, damit sie im Hoch- oder Feedformat so groß und so platziert sind wie im Film selbst."""
    pw, ph = PROJECT_SIZE
    if not pw or not ph:
        return 0.0, 0.0, float(w), float(h)
    cover = FIT_MODE == "fill" or abs((pw / ph) / (w / h) - 1.0) <= COVER_TOLERANCE
    s = (max if cover else min)(w / pw, h / ph)
    nw, nh = pw * s, ph * s
    x = (w - nw) / 2 if nw <= w else -(nw - w) * FIT_ANCHOR_X
    return x, (h - nh) / 2, nw, nh


def text_frame(w: int, h: int) -> tuple[tuple[float, float, float, float], float]:
    """Wohin Texte gezeichnet werden: Rahmen für die Lage (links, oben, Breite, Höhe) und die Bezugshöhe für ihre
    Größe. Sonst der Bildbereich des Projekts (content_rect); bei „fill“ mit anderem Seitenverhältnis der sichtbare
    Ausschnitt in der Größe wie bei „blur“, damit Titel nicht links und rechts abgeschnitten werden."""
    pw, ph = PROJECT_SIZE
    if pw and ph and FIT_MODE == "fill" and abs((pw / ph) / (w / h) - 1.0) > COVER_TOLERANCE:
        rect, ref = (0.0, 0.0, float(w), float(h)), ph * min(w / pw, h / ph)
    else:
        rect = content_rect(w, h)
        ref = rect[3]
    return safe_rect(rect, w, h), ref


def safe_rect(rect: tuple[float, float, float, float], w: int, h: int) -> tuple[float, float, float, float]:
    """Textrahmen auf die Sicherheitsränder (SAFE_AREA) beschneiden: Die Lage der Texte bezieht sich dann auf den
    sicheren Teil, ihre Größe bleibt. Liegt der Rahmen ganz außerhalb, bleibt er unverändert."""
    top, right, bottom, left = SAFE_AREA
    if not any(SAFE_AREA):
        return rect
    x0, y0 = max(rect[0], w * left), max(rect[1], h * top)
    x1, y1 = min(rect[0] + rect[2], w * (1 - right)), min(rect[1] + rect[3], h * (1 - bottom))
    if x1 - x0 < 8 or y1 - y0 < 8:
        return rect
    return x0, y0, x1 - x0, y1 - y0


def target_size(w: int, h: int, width: int, height: int) -> tuple[int, int]:
    """Größe, auf die ein Bild für das Ausgabeformat skaliert wird: füllend bei fast gleichem Seitenverhältnis
    (oder immer bei "fill"), sonst einpassend (siehe Moduldoku)."""
    cover = FIT_MODE == "fill" or abs((w / h) / (width / height) - 1.0) <= COVER_TOLERANCE
    scale = (max if cover else min)(width / w, height / h)
    return max(2, int(round(w * scale))), max(2, int(round(h * scale)))


def fit(img: np.ndarray, width: int, height: int) -> np.ndarray:
    """Ins Ausgabeformat bringen: skalieren (Lanczos), mittig abschneiden oder mit schwarzen Rändern auffüllen."""
    h, w = img.shape[:2]
    if (w, h) == (width, height):
        return img
    nw, nh = target_size(w, h, width, height)
    if (nw, nh) != (w, h):
        img = np.asarray(Image.fromarray(img).resize((nw, nh), Image.LANCZOS))
    canvas = (blur_background(img, width, height) if FIT_MODE == "blur" and (nw < width or nh < height)
              else np.zeros((height, width, 3), np.uint8))
    x = (width - nw) // 2 if nw <= width else -int(round((nw - width) * FIT_ANCHOR_X))
    y = (height - nh) // 2
    sx, sy, dx, dy = max(0, -x), max(0, -y), max(0, x), max(0, y)
    cw, ch = min(nw - sx, width - dx), min(nh - sy, height - dy)
    canvas[dy:dy + ch, dx:dx + cw] = img[sy:sy + ch, sx:sx + cw]
    return canvas


def blur_background(img: np.ndarray, width: int, height: int) -> np.ndarray:
    """Hintergrund für "blur": dasselbe Bild füllend, stark verkleinert, weichgezeichnet, wieder vergrößert und
    abgedunkelt (rund 3 ms je 1080 × 1920; die Rechnung läuft in 1/16 der Größe)."""
    h, w = img.shape[:2]
    s = max(width / w, height / h) / 16.0
    sw, sh = max(2, int(round(w * s))), max(2, int(round(h * s)))
    small = Image.fromarray(img).resize((sw, sh), Image.BILINEAR)
    cw, ch = min(sw, max(2, width // 16)), min(sh, max(2, height // 16))
    left, top = (sw - cw) // 2, (sh - ch) // 2
    small = small.crop((left, top, left + cw, top + ch)).filter(ImageFilter.GaussianBlur(1.5))
    big = np.asarray(small.resize((width, height), Image.BILINEAR), dtype=np.float32)
    return (big * 0.55).astype(np.uint8)


class VideoSource:
    """Liest ein Video vorwärts und liefert zu einer Medienzeit das zuletzt fällige Bild, schon eingepasst."""

    def __init__(self, path: str, width: int, height: int) -> None:
        self.path = path
        self._open()
        self.width, self.height = width, height
        self.frames = None
        self.current: np.ndarray | None = None
        self.current_t = -1.0
        self.next_frame = None
        self.position = None

    def _open(self) -> None:
        self.c = av.open(self.path)
        self.s = self.c.streams.video[0]
        self.s.thread_type = "AUTO"
        self.zero = up.start(self.c)  # Medienzeit zählt ab dem ersten Bild (seit 1.10.0)

    def _time(self, frame: av.VideoFrame) -> float:
        return float(frame.pts * self.s.time_base) - self.zero if frame.pts is not None else 0.0

    def _start(self, t: float) -> None:
        # MPEG-TS hat kein Verzeichnis: Ein Sprung landet dort oft erst beim Schlüsselbild hinter t. Dann weiter vorn
        # ansetzen, zuletzt am Anfang der Datei (seit 1.10.0); sonst reicht der erste Versuch
        for back in (0.5, 3.0, 12.0, None):
            if back is None:
                self.c.close()
                self._open()
            else:
                self.c.seek(int((self.zero + max(0.0, t - back)) / float(self.s.time_base)), stream=self.s, backward=True,
                            any_frame=False)
            self.frames = self.c.decode(self.s)
            self.next_frame = next(self.frames, None)
            if self.next_frame is not None and self._time(self.next_frame) <= t + TIME_SLACK:
                break
        self.current = None
        self.position = t

    def _convert(self, frame: av.VideoFrame) -> np.ndarray:
        frame = up.upright(frame)
        nw, nh = target_size(frame.width, frame.height, self.width, self.height)
        if (nw, nh) == (frame.width, frame.height):
            img = frame.to_ndarray(format="rgb24")  # nur abschneiden, kein Neuabtasten
        else:
            # Bicubic: gemessen 10,6 statt 71,8 ms je Bild (Lanczos), Unterschied 55 dB PSNR, also unsichtbar
            img = frame.reformat(width=nw, height=nh, format="rgb24", interpolation="BICUBIC").to_ndarray()
        return fit(img, self.width, self.height)

    def frame_at(self, t: float) -> np.ndarray | None:
        if self.frames is None or self.position is None or t < self.position - 1e-6 or t > self.position + 2.0:
            self._start(t)
        self.position = t
        raw = None  # erst das fällige Bild wird umgerechnet, nicht jedes übersprungene
        while True:
            if self.next_frame is None:
                try:
                    self.next_frame = next(self.frames)
                except StopIteration:
                    break  # Ende des Materials: letztes Bild steht
            ft = self._time(self.next_frame)
            # MKV zählt in Millisekunden: Bild 1 bei 24 fps steht auf 42 statt 41,67 ms. Ohne Spielraum kam gemessen
            # jedes dritte Bild aus dem Master eins zu spät.
            if ft <= t + TIME_SLACK:
                raw, self.current_t = self.next_frame, ft
                self.next_frame = None
                continue
            if raw is None and self.current is None:  # erstes Bild liegt hinter t
                raw, self.current_t = self.next_frame, ft
            break
        if raw is not None:
            self.current = self._convert(raw)
        return self.current

    def close(self) -> None:
        self.c.close()


class ImageSource:
    def __init__(self, path: str, width: int, height: int) -> None:
        # aufrecht wie im Monitor: Handyfotos tragen die Drehung oft nur als EXIF-Angabe
        self.img = fit(np.asarray(ImageOps.exif_transpose(Image.open(path)).convert("RGB")), width, height)

    def frame_at(self, t: float) -> np.ndarray:
        return self.img

    def close(self) -> None:
        pass


# ---------------------------------------------------------------------------------------------- Ton

def read_audio(path: str, start: float, end: float, rate: int) -> np.ndarray:
    """Ton von start bis end (Medienzeit) als float32 [2, n], neu abgetastet."""
    n = max(0, int(round((end - start) * rate)))
    out = np.zeros((2, n), np.float32)
    if n == 0:
        return out
    chunks: list[np.ndarray] = []
    first: float | None = None
    for back in (0.5, 3.0, None):  # wie VideoSource._start: Ein Sprung in MPEG-TS landet manchmal hinter der Stelle
        with av.open(path) as c:
            if not c.streams.audio:
                return out
            s = c.streams.audio[0]
            zero = up.start(c)
            if back is not None:
                c.seek(int((zero + max(0.0, start - back)) / float(s.time_base)), stream=s, backward=True)
            resampler = av.AudioResampler(format="fltp", layout="stereo", rate=rate)
            chunks, first = [], None
            for frame in c.decode(s):
                for rf in resampler.resample(frame):
                    if rf.pts is None:
                        continue
                    if first is None:
                        first = float(rf.pts * rf.time_base) - zero
                    chunks.append(rf.to_ndarray())
                if first is not None and back is not None and first > start + 0.001:
                    break  # hinter der Stelle gelandet: noch einmal weiter vorn
                if chunks and first is not None and first + sum(ch.shape[1] for ch in chunks) / rate > end + 0.1:
                    break
        if chunks and first is not None and first <= start + 0.001:
            break
    if chunks and first is not None:
        data = np.concatenate(chunks, axis=1)
        if data.shape[0] == 1:
            data = np.repeat(data, 2, axis=0)
        offset = int(round((start - first) * rate))
        if offset < 0:  # Material beginnt später: vorne Stille
            data = np.pad(data, ((0, 0), (-offset, 0)))
            offset = 0
        piece = data[:, offset:offset + n]
        out[:, :piece.shape[1]] = piece
    return out


def stretch(audio: np.ndarray, speed: float, rate: int, length: int) -> np.ndarray:
    """Ton auf `length` Proben bringen, die Tonhöhe bleibt (atempo; je Stufe 0,5 bis 2, deshalb verkettet).
    Gemessen 27.10. mit 440 Hz: 10 bis 1000 % treffen die Tonhöhe genau, die Länge auf etwa 2 %, der Rest wird
    aufgefüllt bzw. abgeschnitten."""
    if abs(speed - 1.0) < 1e-6 or audio.shape[1] == 0:
        out = audio
    else:
        graph = av.filter.Graph()
        src = graph.add_abuffer(format="fltp", sample_rate=rate, layout="stereo", time_base=Fraction(1, rate))
        steps, rest = [], speed
        while rest < 0.5:
            steps.append(0.5)
            rest /= 0.5
        while rest > 2.0:
            steps.append(2.0)
            rest /= 2.0
        steps.append(rest)
        nodes = ([src] + [graph.add("atempo", f"{s:.6f}") for s in steps]
                 + [graph.add("aformat", "sample_fmts=fltp:channel_layouts=stereo"), graph.add("abuffersink")])
        for a, b in zip(nodes, nodes[1:]):
            a.link_to(b)
        graph.configure()
        frame = av.AudioFrame.from_ndarray(np.ascontiguousarray(audio, dtype=np.float32), format="fltp",
                                           layout="stereo")
        frame.sample_rate, frame.pts, frame.time_base = rate, 0, Fraction(1, rate)
        graph.push(frame)
        graph.push(None)
        parts = []
        while True:
            try:
                parts.append(graph.pull().to_ndarray())
            except (av.BlockingIOError, av.EOFError):
                break
        out = np.concatenate(parts, axis=1) if parts else np.zeros((2, 0), np.float32)
    if out.shape[1] >= length:
        return out[:, :length]
    return np.pad(out, ((0, 0), (0, length - out.shape[1])))


def loudness(x: np.ndarray, rate: int) -> float:
    """Integrierte Lautheit nach ITU-R BS.1770-4 (K-Filter, 400-ms-Blöcke, Gates −70 LUFS und −10 LU)."""
    if rate != 48000:
        raise ValueError("K-Filter-Koeffizienten gelten für 48 kHz")
    y = lfilter([1.53512485958697, -2.69169618940638, 1.19839281085285],
                [1.0, -1.69065929318241, 0.73248077421585], x, axis=1)
    y = lfilter([1.0, -2.0, 1.0], [1.0, -1.99004745483398, 0.99007225036621], y, axis=1)
    block, step = int(0.4 * rate), int(0.1 * rate)
    if y.shape[1] < block:
        return -70.0
    sq = np.cumsum(np.pad(y.astype(np.float64) ** 2, ((0, 0), (1, 0))), axis=1)
    starts = np.arange(0, y.shape[1] - block + 1, step)
    z = (sq[:, starts + block] - sq[:, starts]) / block  # [Kanäle, Blöcke]
    power = z.sum(axis=0)
    lk = -0.691 + 10 * np.log10(np.maximum(power, 1e-12))
    gated = power[lk > -70.0]
    if gated.size == 0:
        return -70.0
    relative = -0.691 + 10 * np.log10(gated.mean()) - 10.0
    final = power[(lk > -70.0) & (lk > relative)]
    return float(-0.691 + 10 * np.log10(final.mean())) if final.size else -70.0


def speed_of(c: dict[str, Any]) -> float:
    return float(c.get("speed") or 1.0)


def length_of(c: dict[str, Any]) -> float:
    """Länge auf der Zeitleiste in Sekunden: Material durch die Geschwindigkeit."""
    return (c["out"] - c["in"]) / speed_of(c)


DUCK_DB = -10.0          # Musik unter Sprache: um 10 dB leiser
DUCK_THRESHOLD_DB = -40.0  # Sprache zählt ab −40 dBFS (Spitze je 20 ms)
DUCK_LEAD, DUCK_HOLD = 0.25, 0.35  # so viel früher absenken, so lange nach dem Satz halten (s)
DUCK_ATTACK, DUCK_RELEASE = 0.12, 0.6  # Zeitkonstanten der Absenkung und der Rückkehr (s)


# So kurze Lücken zwischen zwei Clips einer Spur sind nie gewollt (seit 1.9.16): Das letzte Bild bleibt stehen, statt ein
# schwarzes aufblitzen zu lassen, etwa bei einer 5,2-s-Szene mit den 124 Bildern (5,167 s) von MiniMax H3.
HOLD_S = 0.06


def end_frames(clips: list[dict[str, Any]], fps: Any) -> list[int]:
    """Bild, vor dem jeder Clip endet; über eine Lücke bis HOLD_S reicht er bis zum nächsten Clip seiner Spur."""
    out = []
    for c in clips:
        end = c["start"] + length_of(c)
        after = min((o["start"] for o in clips if o is not c and o["track"] == c["track"] and o["start"] > end - 1e-6),
                    default=None)
        out.append(round((after if after is not None and after - end <= HOLD_S else end) * fps))
    return out


def duck_gain(voice: np.ndarray, rate: int) -> np.ndarray:
    """Verstärkung (0..1) je Sample für die Musik: unter Sätzen der Spur „Stimme“ DUCK_DB leiser, mit Vorlauf, Halten
    und weichen Übergängen (Rundfunk-Ducking wie in Schnittprogrammen)."""
    hop = max(1, int(rate * 0.02))
    mono = np.abs(voice).max(axis=0)
    n = int(np.ceil(mono.shape[0] / hop))
    env = np.zeros(n * hop, np.float32)
    env[:mono.shape[0]] = mono
    active = env.reshape(n, hop).max(axis=1) > 10 ** (DUCK_THRESHOLD_DB / 20)
    lead, hold = int(DUCK_LEAD / 0.02), int(DUCK_HOLD / 0.02)
    on = np.zeros(n, bool)
    for i in np.flatnonzero(active):
        on[max(0, i - lead):min(n, i + hold + 1)] = True
    target = np.where(on, np.float32(10 ** (DUCK_DB / 20)), np.float32(1.0))
    g = np.empty(n, np.float32)
    cur = 1.0
    a_att, a_rel = 1 - np.exp(-0.02 / DUCK_ATTACK), 1 - np.exp(-0.02 / DUCK_RELEASE)
    for i in range(n):
        cur += (target[i] - cur) * (a_att if target[i] < cur else a_rel)
        g[i] = cur
    return np.interp(np.arange(mono.shape[0]) / hop, np.arange(n), g).astype(np.float32)


UNDER_MUSIC_DB = 6.0     # Effekte unter der Musik: ihr Kurzzeitpegel bleibt so viel unter dem der Musik
UNDER_MUSIC_MAX_DB = 24.0  # höchstens so weit absenken
UNDER_MUSIC_ON_DB = -45.0  # Musik zählt ab −45 dBFS (Kurzzeitpegel)


def under_music_gain(other: np.ndarray, music: np.ndarray, rate: int) -> np.ndarray:
    """Verstärkung (0..1) je Sample für den Ton der Videos und die Geräusche (seit 1.9.2; Nutzer 9.12.2026 zum Music
    Clip: „audio effekte dürfen die musik nicht überdecken“): Wo Musik läuft, bleibt ihr Kurzzeitpegel (RMS über
    400 ms, je 50 ms) mindestens UNDER_MUSIC_DB unter dem der Musik; mit 150 ms Vorschau, damit ein Knall nicht erst
    durchschlägt, und weicher Rückkehr. Ohne Musik und wo die Effekte ohnehin leiser sind: unverändert."""
    hop = max(1, int(rate * 0.05))
    n = int(np.ceil(other.shape[1] / hop))

    def level(x: np.ndarray) -> np.ndarray:
        power = np.zeros(n * hop, np.float32)
        m = min(x.shape[1], n * hop)
        power[:m] = (x[:, :m] ** 2).mean(axis=0)
        e = power.reshape(n, hop).mean(axis=1)
        return np.sqrt(np.convolve(e, np.ones(8, np.float32) / 8, mode="same")) + np.float32(1e-9)

    lo, lm = level(other), level(music)
    allowed = lm * np.float32(10 ** (-UNDER_MUSIC_DB / 20))
    on = (lm > 10 ** (UNDER_MUSIC_ON_DB / 20)) & (lo > allowed)
    target = np.where(on, np.maximum(allowed / lo, np.float32(10 ** (-UNDER_MUSIC_MAX_DB / 20))), np.float32(1.0))
    ahead = np.lib.stride_tricks.sliding_window_view(np.concatenate([target, np.ones(3, np.float32)]), 4).min(axis=1)
    g = np.empty(n, np.float32)
    cur = 1.0
    a_att, a_rel = 1 - np.exp(-0.05 / 0.05), 1 - np.exp(-0.05 / 0.5)
    for i in range(n):
        cur += (ahead[i] - cur) * (a_att if ahead[i] < cur else a_rel)
        g[i] = cur
    return np.interp(np.arange(other.shape[1]) / hop, np.arange(n), g).astype(np.float32)


def _buses(plan: dict[str, Any], rate: int) -> dict[str, np.ndarray]:
    """Stimme, Musik und der Rest je für sich gemischt, noch ohne Absenkung; ohne Ducking alles in „other“."""
    total = int(np.ceil(plan["duration"] * rate)) + 1
    under = bool(plan.get("music_first"))
    ducking = bool(plan.get("ducking")) or under
    # Mit Ducking getrennt mischen: Stimme, Musik, Rest; ohne alles in eine Summe wie bisher
    buses = {role: np.zeros((2, total), np.float32) for role in (("voice", "music", "other") if ducking else ("other",))}
    clips = [c for c in plan["clips"] if not c["muted"] and (c["media"] == "audio" or c["audio"])]
    for c in clips:
        mix = buses.get(c.get("role", "other"), buses["other"]) if ducking else buses["other"]
        n_len = int(round(length_of(c) * rate))
        audio = stretch(read_audio(c["path"], c["in"], c["out"], rate), speed_of(c), rate, n_len)
        audio *= np.float32(10 ** (c["gain_db"] / 20))
        tr = c.get("transition")
        if tr and tr["seconds"] > 0:  # einblenden
            n = min(audio.shape[1], int(tr["seconds"] * rate))
            audio[:, :n] *= np.linspace(0.0, 1.0, n, dtype=np.float32)
            # der vorherige Clip derselben Spur läuft über sein Ende hinaus aus
            prev = _previous(plan, c)
            if prev is not None and (prev["media"] == "audio" or prev["audio"]) and not prev["muted"]:
                k = speed_of(prev)
                tail = stretch(read_audio(prev["path"], prev["out"], prev["out"] + tr["seconds"] * k, rate), k, rate,
                               int(round(tr["seconds"] * rate)))
                tail *= np.float32(10 ** (prev["gain_db"] / 20)) * np.linspace(1.0, 0.0, tail.shape[1], dtype=np.float32)
                _add(mix, tail, int(round(c["start"] * rate)))
        _add(mix, audio, int(round(c["start"] * rate)))
    return buses


def _lowered(plan: dict[str, Any], buses: dict[str, np.ndarray], rate: int) -> dict[str, np.ndarray]:
    """Verstärkung (0..1) je Sample für die Teile, die der Export absenkt: Effekte unter der (vollen) Musik, Musik unter
    der Stimme."""
    out: dict[str, np.ndarray] = {}
    if "music" not in buses or not np.any(buses["music"]):
        return out
    if plan.get("music_first") and np.any(buses["other"]):
        out["other"] = under_music_gain(buses["other"], buses["music"], rate)
    if plan.get("ducking") and np.any(buses["voice"]):
        out["music"] = duck_gain(buses["voice"], rate)
    return out


def mix_audio(plan: dict[str, Any], rate: int) -> np.ndarray:
    buses = _buses(plan, rate)
    if "music" not in buses:
        return buses["other"]
    for role, gain in _lowered(plan, buses, rate).items():
        buses[role] *= gain
    return buses["voice"] + buses["music"] + buses["other"]


LEVEL_RATE, LEVEL_STEP = 8000, 0.05


def levels(plan: dict[str, Any]) -> dict[str, Any]:
    """Dieselbe Absenkung für die Vorschau im Browser: je 50 ms ein Wert (0..1) für „music“ und „other“; was nirgends
    leiser wird, fehlt. Für die Stimme reichen 8 kHz, das liest auch lange Filme schnell. Effekte unter der Musik brauchen
    die volle Rate: Regen und Rauschen liegen zum größten Teil über 4 kHz, mit 8 kHz blieben sie in der Vorschau zu laut."""
    rate = 48000 if plan.get("music_first") else LEVEL_RATE
    buses, hop = _buses(plan, rate), int(rate * LEVEL_STEP)
    curves = {role: g[::hop] for role, g in _lowered(plan, buses, rate).items() if float(g.min()) < 0.995}
    return {"step": LEVEL_STEP, **{role: [round(float(v), 3) for v in g] for role, g in curves.items()}} if curves else {}


def _add(mix: np.ndarray, part: np.ndarray, at: int) -> None:
    end = min(mix.shape[1], at + part.shape[1])
    if end > at >= 0:
        mix[:, at:end] += part[:, :end - at]


def _previous(plan: dict[str, Any], clip: dict[str, Any]) -> dict[str, Any] | None:
    before = [c for c in plan["clips"] if c["track"] == clip["track"] and c is not clip
              and abs((c["start"] + length_of(c)) - clip["start"]) < 1e-3]
    return before[0] if before else None


WIPE_EDGE = 0.04  # weiche Kante der Wischblende, Anteil der Bildbreite


def scale_of(c: dict[str, Any], media_t: float) -> float:
    """Skalierung zur Medienzeit (Sekunden): linear zwischen den Keyframes, davor und danach der erste bzw. letzte
    Wert, ohne Keyframes `scale` (wie studio.clip_scale_at und clipScaleAt im Monitor)."""
    keys = c.get("scale_keys") or []
    if not keys:
        return float(c.get("scale") or 1.0)
    if media_t <= keys[0]["t"]:
        return float(keys[0]["v"])
    for a, b in zip(keys, keys[1:]):
        if media_t <= b["t"]:
            f = (media_t - a["t"]) / max(1e-9, b["t"] - a["t"])
            return float(a["v"] + (b["v"] - a["v"]) * f)
    return float(keys[-1]["v"])


def place(img: np.ndarray, s: float, anchor: Any, under: np.ndarray) -> np.ndarray:
    """Skalieren um den Fokuspunkt wie transform-origin im Browser: Der Punkt (ax, ay) bleibt an seiner Stelle.
    Über 1 wird ein Ausschnitt vergrößert (Bicubic mit Bruchteil-Versatz, ruckelt beim Zoomen nicht), unter 1 liegt
    das verkleinerte Bild über dem Bild darunter (Bild im Bild)."""
    if abs(s - 1.0) < 1e-4:
        return img
    h, w = img.shape[:2]
    ax, ay = (float(v) for v in (anchor or (0.5, 0.5)))
    if s > 1.0:
        x0, y0 = ax * (w - w / s), ay * (h - h / s)
        out = Image.fromarray(img).transform((w, h), Image.AFFINE, (1 / s, 0, x0, 0, 1 / s, y0),
                                             resample=Image.BICUBIC)
        return np.asarray(out)
    nw, nh = max(2, int(round(w * s))), max(2, int(round(h * s)))
    small = np.asarray(Image.fromarray(img).resize((nw, nh), Image.BICUBIC))
    x, y = int(round(ax * (w - nw))), int(round(ay * (h - nh)))
    out = under.copy()
    out[y:y + nh, x:x + nw] = small
    return out


def blend(base: np.ndarray, img: np.ndarray, a: float, kind: str) -> np.ndarray:
    """Übergang bei Fortschritt a (0 → 1) von `base` (voriger Clip, Bild darunter oder Schwarz) zu `img`."""
    b, i = base.astype(np.float32), img.astype(np.float32)
    if kind in ("dip_black", "dip_white"):
        color = np.float32(0.0 if kind == "dip_black" else 255.0)
        out = b + (color - b) * (2 * a) if a < 0.5 else color + (i - color) * (2 * a - 1)
    elif kind == "wipe":
        width = img.shape[1]
        x = np.arange(width, dtype=np.float32) / width
        mask = np.clip((a * (1 + WIPE_EDGE) - x) / WIPE_EDGE, 0.0, 1.0)[None, :, None]
        out = b * (1 - mask) + i * mask
    else:
        out = b * (1 - a) + i * a
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


# --------------------------------------------------------------------------------------------- Ablauf

# ------------------------------------------------------------------------------- Textspur (seit 1.9.0)
# Dieselben Regeln wie die Vorschau im Browser (frontend/src/studio/textRender.ts): Maße als Anteile (x, y vom Bild,
# Schriftgröße von der Bildhöhe, Kontur/Schatten/Kasten von der Schriftgröße), Keys linear je Wert, Ein- und
# Ausblenden mit Abklingen (1 − (1 − p)³), Ebenen nach Spur (T1 unten).
_TEXT_FONTS: dict[tuple[str, int, int], Any] = {}


def _text_font(info: dict[str, Any] | None, px: int) -> Any:
    from PIL import ImageFont

    px = max(4, int(px))
    if not info:
        try:
            return ImageFont.load_default(size=px)
        except TypeError:  # altes Pillow
            return ImageFont.load_default()
    key = (str(info["path"]), int(info.get("index") or 0), px)
    font = _TEXT_FONTS.get(key)
    if font is None:
        if len(_TEXT_FONTS) > 256:
            _TEXT_FONTS.clear()
        font = _TEXT_FONTS[key] = ImageFont.truetype(key[0], px, index=key[1])
    return font


def _ease_out(p: float) -> float:
    p = min(1.0, max(0.0, p))
    return 1.0 - (1.0 - p) ** 3


def text_state(x: dict[str, Any], t: float) -> dict[str, Any] | None:
    """Lage, Größe, Deckkraft, Drehung und sichtbare Zeichen eines Textblocks zur Zeit t (None = nicht zu sehen)."""
    local = t - float(x["start"])
    if local < 0 or local >= float(x["duration"]):
        return None
    st: dict[str, Any] = {"x": float(x.get("x", 0.5)), "y": float(x.get("y", 0.5)), "scale": 1.0,
                          "opacity": float(x.get("opacity", 1.0)), "rotation": 0.0, "chars": None}
    keys = x.get("keys") or []
    for f in ("x", "y", "scale", "opacity", "rotation"):
        ks = [k for k in keys if k.get(f) is not None]
        if not ks:
            continue
        if local <= ks[0]["at"]:
            v = ks[0][f]
        elif local >= ks[-1]["at"]:
            v = ks[-1][f]
        else:
            v = ks[-1][f]
            for a, b in zip(ks, ks[1:]):
                if a["at"] <= local <= b["at"]:
                    u = (local - a["at"]) / max(1e-9, b["at"] - a["at"])
                    v = a[f] + (b[f] - a[f]) * u
                    break
        st[f] = float(v)
    n_chars = len(str(x.get("text") or ""))
    for which, amount in (("anim_in", local), ("anim_out", float(x["duration"]) - local)):
        an = x.get(which) or {}
        kind, sec = an.get("kind", "none"), float(an.get("seconds") or 0)
        if kind == "none" or sec <= 0 or amount >= sec:
            continue
        f = _ease_out(amount / sec)
        if kind == "type" and which == "anim_in":
            st["chars"] = int(round(n_chars * f))
            continue
        st["opacity"] *= f
        if kind == "slide_up":
            st["y"] += (1 - f) * 0.08
        elif kind == "slide_down":
            st["y"] -= (1 - f) * 0.08
        elif kind == "slide_left":
            st["x"] += (1 - f) * 0.12
        elif kind == "slide_right":
            st["x"] -= (1 - f) * 0.12
        elif kind == "zoom":
            st["scale"] *= 0.6 + 0.4 * f
        elif kind == "pop":
            st["scale"] *= 1 + 0.3 * (1 - f)
    return st


def _rgb(hex_color: str) -> tuple[int, int, int]:
    h = str(hex_color or "#ffffff").lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def render_text_block(x: dict[str, Any], frame_h: int, st: dict[str, Any]) -> Any:
    """Den Block als RGBA-Bild (PIL): Kasten, Schatten, Text mit Kontur; Mitte des Bilds = Mitte des Blocks."""
    import math

    from PIL import Image, ImageDraw, ImageFilter

    size = float(x.get("size") or 0.08) * frame_h * st["scale"]
    if size < 2:
        return None
    font = _text_font(x.get("font_path"), round(size))
    text = str(x.get("text") or "")
    if x.get("uppercase"):
        text = text.upper()
    if st["chars"] is not None:
        text = text[: st["chars"]]
    lines = text.split("\n")
    ls = float(x.get("letter_spacing") or 0.0) * size

    def width(line: str) -> float:
        if not ls:
            return float(font.getlength(line))
        return sum(float(font.getlength(ch)) for ch in line) + ls * max(0, len(line) - 1)

    ascent, descent = font.getmetrics()
    line_h = size * float(x.get("line_height") or 1.15)
    widths = [width(line) for line in lines]
    block_w, block_h = max(widths + [1.0]), line_h * len(lines)
    box = x.get("box") or {}
    pad = float(box.get("pad") or 0) * size if box.get("on") else 0.0
    stroke = x.get("stroke") or {}
    sw = int(round(float(stroke.get("width") or 0) * size))
    sh = x.get("shadow") or {}
    shadow_on = bool(sh.get("on")) and float(sh.get("opacity") or 0) > 0
    blur = float(sh.get("blur") or 0) * size if shadow_on else 0.0
    sdx = float(sh.get("dx") or 0) * size if shadow_on else 0.0
    sdy = float(sh.get("dy") or 0) * size if shadow_on else 0.0
    margin = int(math.ceil(sw + blur * 3 + max(abs(sdx), abs(sdy)) + 2))
    w_img = int(math.ceil(block_w + 2 * pad)) + 2 * margin
    h_img = int(math.ceil(block_h + 2 * pad)) + 2 * margin
    img = Image.new("RGBA", (w_img, h_img), (0, 0, 0, 0))
    align = x.get("align") or "center"

    def draw_lines(draw: Any, fill: tuple[int, ...], stroke_fill: tuple[int, ...] | None, ox: float = 0.0,
                   oy: float = 0.0) -> None:
        for i, line in enumerate(lines):
            w = widths[i]
            lx = margin + pad if align == "left" else w_img - margin - pad - w if align == "right" else (w_img - w) / 2
            ly = margin + pad + i * line_h + (line_h - (ascent + descent)) / 2
            if ls:
                cx = lx
                for ch in line:
                    draw.text((cx + ox, ly + oy), ch, font=font, fill=fill, stroke_width=sw, stroke_fill=stroke_fill)
                    cx += float(font.getlength(ch)) + ls
            else:
                draw.text((lx + ox, ly + oy), line, font=font, fill=fill, stroke_width=sw, stroke_fill=stroke_fill)

    if box.get("on") and float(box.get("opacity") or 0) > 0:
        layer = Image.new("RGBA", (w_img, h_img), (0, 0, 0, 0))
        ImageDraw.Draw(layer).rounded_rectangle(
            [margin, margin, w_img - margin - 1, h_img - margin - 1], radius=float(box.get("radius") or 0) * size,
            fill=_rgb(box.get("color", "#000000")) + (int(round(255 * float(box.get("opacity") or 0))),))
        img = Image.alpha_composite(img, layer)
    if shadow_on:
        shadow = Image.new("RGBA", (w_img, h_img), (0, 0, 0, 0))
        sc = _rgb(sh.get("color", "#000000")) + (int(round(255 * float(sh.get("opacity") or 0))),)
        draw_lines(ImageDraw.Draw(shadow), sc, sc if sw else None, sdx, sdy)
        if blur > 0:
            shadow = shadow.filter(ImageFilter.GaussianBlur(blur))
        img = Image.alpha_composite(img, shadow)
    txt = Image.new("RGBA", (w_img, h_img), (0, 0, 0, 0))
    draw_lines(ImageDraw.Draw(txt), _rgb(x.get("color", "#ffffff")) + (255,),
               _rgb(stroke.get("color", "#000000")) + (255,) if sw else None)
    return Image.alpha_composite(img, txt)


def draw_texts(canvas: np.ndarray, texts: list[dict[str, Any]], t: float) -> np.ndarray:
    """Alle zur Zeit t sichtbaren Textblöcke auf das Bild (Ebenen nach Spur: T1 unten)."""
    from PIL import Image

    active = [(x, st) for x in texts if (st := text_state(x, t)) is not None and st["opacity"] > 0.003]
    if not active:
        return canvas
    h, w = canvas.shape[:2]
    (rx, ry, rw, rh), size_h = text_frame(w, h)
    base = Image.fromarray(canvas).convert("RGBA")
    for x, st in sorted(active, key=lambda a: (int(a[0].get("layer") or 1), float(a[0]["start"]))):
        img = render_text_block(x, int(round(size_h)), st)
        if img is None:
            continue
        if st["rotation"]:
            img = img.rotate(-st["rotation"], resample=Image.BICUBIC, expand=True)
        op = min(1.0, st["opacity"])
        if op < 1.0:
            img.putalpha(img.getchannel("A").point(lambda v: int(v * op)))
        left = int(round(rx + st["x"] * rw - img.width / 2))
        top = int(round(ry + st["y"] * rh - img.height / 2))
        l0, t0 = max(0, -left), max(0, -top)
        r0, b0 = min(img.width, w - left), min(img.height, h - top)
        if r0 <= l0 or b0 <= t0:
            continue
        base.alpha_composite(img.crop((l0, t0, r0, b0)), dest=(left + l0, top + t0))
    return np.asarray(base.convert("RGB"))


def render(plan: dict[str, Any], out_path: str, preview_path: str | None = None) -> dict[str, Any]:
    width, height = int(plan["width"]) // 2 * 2, int(plan["height"]) // 2 * 2
    fps = Fraction(int(plan["fps"][0]), int(plan["fps"][1]))
    rate = int(plan.get("sample_rate", 48000))
    duration = float(plan["duration"])
    n_frames = max(1, int(np.ceil(duration * fps - 1e-9)))
    t0 = time.time()

    emit(progress=0.0, stage=L("Ton mischen", "mixing sound"))
    audio = mix_audio(plan, rate)
    measured = loudness(audio, rate)
    gain_db = 0.0
    if measured > -70.0:
        gain_db = float(plan.get("loudness", -14.0)) - measured
        audio *= np.float32(10 ** (gain_db / 20))
    audio *= nvai_audio.gain_curve(audio, rate, ceiling_db=float(plan.get("ceiling_db", -2.5)))
    peak = float(20 * np.log10(max(1e-9, float(np.abs(audio).max()))))

    encoder = pick_encoder(plan["codec"], width, height, fps, plan.get("bitrate"))
    emit(progress=0.02, stage=L(f"Bild 1 von {n_frames}", f"frame 1 of {n_frames}"), encoder=encoder)
    video_tracks = [tr for tr in reversed(plan["tracks"]) if tr.startswith("V")]  # V1 unten, V2 oben
    sources: dict[int, Any] = {}

    def source(i: int) -> Any:
        if i not in sources:
            c = plan["clips"][i]
            sources[i] = (ImageSource if c["media"] == "image" else VideoSource)(c["path"], width, height)
        return sources[i]

    ends = end_frames(plan["clips"], fps)

    def active(track: str, t: float) -> int | None:
        # bildgenau: Ein Clip deckt die Bilder round(start · fps) bis vor round(ende · fps). Ein Start, der nicht aufs
        # Bildraster fällt (clip.move start_s=2.96 hinter einem Clip, der bei Bild 71 = 2,958 s endet), gab vorher ein
        # schwarzes Bild
        n = round(t * fps)
        for i, c in enumerate(plan["clips"]):
            if c["track"] == track and round(c["start"] * fps) <= n < ends[i]:
                return i
        return None

    sinks = [Sink(out_path, plan["codec"], encoder, width, height, fps, rate, plan.get("bitrate"))]
    if preview_path:
        # Vorschau für den Browser (FFV1 und ProRes spielt keiner ab): dieselben Bilder, nur H.264
        pe = pick_encoder("h264", width, height, fps, PREVIEW_BITRATE)
        sinks.append(Sink(preview_path, "h264", pe, width, height, fps, rate, PREVIEW_BITRATE))

    black = np.zeros((height, width, 3), np.uint8)
    # Wie lange ein Clip nach seinem Ende noch gelesen werden kann: als Vorgänger in einer Überblendung
    max_tr = max((float((c.get("transition") or {}).get("seconds") or 0) for c in plan["clips"]), default=0.0)
    every = max(1, int(round(float(fps))))
    for f in range(n_frames):
        t = f / float(fps)
        if f % every == 0 and sources:
            # Quellen schließen, deren Clip samt möglicher Überblendung vorbei ist: Lange Projekte hielten sonst je
            # Clip einen Decoder mit Threads und Puffern bis zum Schluss offen. Wird einer doch wieder gebraucht,
            # öffnet source() ihn neu.
            for i in [i for i in sources if plan["clips"][i]["start"] + length_of(plan["clips"][i]) + max_tr + 1.0 < t]:
                sources.pop(i).close()
        canvas = None
        for track in video_tracks:
            i = active(track, t)
            if i is None:
                continue
            c = plan["clips"][i]
            local = max(0.0, t - c["start"])  # bis zu einem halben Bild vor einem krummen Start: erstes Bild
            media_t = c["in"] + local * speed_of(c)
            if local >= length_of(c):  # gehaltenes Bild (end_frames): nichts hinter dem Schnitt zeigen
                media_t = max(c["in"], c["out"] - 0.5 * speed_of(c) / float(fps))
            img = source(i).frame_at(media_t)
            if img is None:
                continue
            under = canvas if canvas is not None else black
            img = place(img, scale_of(c, media_t), c.get("anchor"), under)
            tr = c.get("transition")
            if tr and tr["seconds"] > 0 and local < tr["seconds"]:
                prev = _previous(plan, c)
                if prev is not None:
                    j = plan["clips"].index(prev)
                    prev_t = prev["out"] + local * speed_of(prev)
                    before = source(j).frame_at(prev_t)
                    base = place(before, scale_of(prev, prev_t), prev.get("anchor"), under) \
                        if before is not None else under
                else:
                    base = under
                img = blend(base, img, local / tr["seconds"], tr.get("kind", "dissolve"))
            canvas = img
        if plan.get("texts"):  # Textspur (seit 1.9.0): über allen Videospuren
            canvas = draw_texts(canvas if canvas is not None else black, plan["texts"], t)
        for sink in sinks:
            sink.video(canvas if canvas is not None else black, f)
            sink.mux_audio(audio, int((f + 1) / float(fps) * rate))
        if f % 12 == 0:
            emit(progress=round(0.02 + 0.96 * (f + 1) / n_frames, 4),
                 stage=L(f"Bild {f + 1} von {n_frames}", f"frame {f + 1} of {n_frames}"), frame=f + 1, frames=n_frames)
    # Abschließen (Encoder leeren, Ton anfügen, MP4 für schnelles Abspielen umschreiben) meldete keinen Fortschritt: Bei
    # 185 MB stand die Anzeige lange auf 97 % und sah abgestürzt aus (Nutzer 11.12.2026: „ist es abgestürzt?“)
    emit(progress=0.99, stage=L("Datei wird abgeschlossen …", "finishing the file …"))
    for sink in sinks:
        sink.finish(audio)
    for s in sources.values():
        s.close()
    took = time.time() - t0
    return {"done": True, "encoder": encoder, "seconds": round(duration, 3), "width": width, "height": height,
            "fps": [fps.numerator, fps.denominator], "frames": n_frames, "render_seconds": round(took, 1),
            "loudness_before": round(measured, 1), "gain_db": round(gain_db, 1), "peak_dbfs": round(peak, 2),
            "preview": bool(preview_path)}


class Sink:
    """Eine Ausgabedatei: Video-Encoder, Ton (AAC oder PCM) und Muxer. Der Ton geht blockweise hinter den Bildern
    her, damit die Datei verzahnt ist."""

    AAC_FRAME = 1024

    def __init__(self, path: str, codec: str, encoder: str, width: int, height: int, fps: Fraction, rate: int,
                 bitrate: int | None) -> None:
        container = CONTAINER.get(codec, "mp4")
        self.acodec = AUDIO_CODEC.get(codec, "aac")
        self.dst = av.open(path, "w", format=container,
                           options={"movflags": "+faststart"} if container in ("mp4", "mov") else {})
        self.vs = self.dst.add_stream(encoder, rate=fps)
        self.vs.width, self.vs.height, self.vs.pix_fmt = width, height, PIX_FMT.get(codec, "yuv420p")
        self.yuv = vc.Yuv709(self.vs) if self.vs.pix_fmt.startswith("yuv") else None  # FFV1 bleibt RGB
        if bitrate:
            self.vs.bit_rate = int(bitrate)
        self.vs.options = _encoder_options(encoder, bitrate)
        self.as_ = self.dst.add_stream(self.acodec, rate=rate)
        self.as_.layout = "stereo"
        if self.acodec == "aac":
            self.as_.bit_rate = 192_000
        self.fps, self.rate, self.audio_pos = fps, rate, 0

    def _audio_frame(self, chunk: np.ndarray) -> av.AudioFrame:
        if self.acodec == "aac":
            frame = av.AudioFrame.from_ndarray(np.ascontiguousarray(chunk), format="fltp", layout="stereo")
        elif self.acodec == "pcm_f32le":
            packed = np.ascontiguousarray(chunk.T.reshape(1, -1), dtype=np.float32)
            frame = av.AudioFrame.from_ndarray(packed, format="flt", layout="stereo")
        else:  # pcm_s24le: 24 Bit, geliefert als 32-Bit-Proben
            packed = np.clip(np.round(chunk.T.reshape(1, -1).astype(np.float64) * 2147483647.0),
                             -2147483648, 2147483647).astype(np.int32)
            frame = av.AudioFrame.from_ndarray(packed, format="s32", layout="stereo")
        frame.sample_rate = self.rate
        return frame

    def mux_audio(self, audio: np.ndarray, until_sample: int, final: bool = False) -> None:
        end = min(until_sample, audio.shape[1])
        while self.audio_pos < end:
            n = min(self.AAC_FRAME, end - self.audio_pos)
            if n < self.AAC_FRAME and not final:
                break
            frame = self._audio_frame(audio[:, self.audio_pos:self.audio_pos + n])
            frame.pts = self.audio_pos
            frame.time_base = Fraction(1, self.rate)
            for pkt in self.as_.encode(frame):
                self.dst.mux(pkt)
            self.audio_pos += n

    def video(self, rgb: np.ndarray, index: int) -> None:
        frame = av.VideoFrame.from_ndarray(rgb, format="rgb24")
        if self.yuv is not None:
            frame = self.yuv(frame)
        frame.pts = index
        frame.time_base = 1 / self.fps
        for pkt in self.vs.encode(frame):
            self.dst.mux(pkt)

    def finish(self, audio: np.ndarray) -> None:
        for pkt in self.vs.encode():
            self.dst.mux(pkt)
        # Rest des Tons; AAC braucht volle Blöcke, PCM nicht
        rest = audio.shape[1] - self.audio_pos
        if rest > 0 and self.acodec == "aac":
            audio = np.pad(audio, ((0, 0), (0, (-rest) % self.AAC_FRAME)))
        self.mux_audio(audio, audio.shape[1], final=True)
        for pkt in self.as_.encode():
            self.dst.mux(pkt)
        self.dst.close()


def main(argv: list[str]) -> None:
    if len(argv) == 2 and argv[0] == "--levels":
        print(json.dumps(levels(json.loads(Path(argv[1]).read_text(encoding="utf-8")))), flush=True)
        return
    if len(argv) not in (2, 3):
        raise SystemExit(__doc__)
    plan = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    global LANG, FIT_MODE, FIT_ANCHOR_X, PROJECT_SIZE, SAFE_AREA
    LANG = "de" if plan.get("lang") == "de" else "en"
    FIT_MODE = plan.get("fit") if plan.get("fit") in ("fit", "fill", "blur") else "fit"
    FIT_ANCHOR_X = min(1.0, max(0.0, float(plan.get("fit_anchor_x", 0.5))))
    PROJECT_SIZE = tuple(int(v) for v in (plan.get("project_size") or (0, 0)))[:2]
    safe = plan.get("safe_area") or (0, 0, 0, 0)
    SAFE_AREA = tuple(min(0.45, max(0.0, float(v))) for v in safe[:4]) if len(safe) >= 4 else (0.0, 0.0, 0.0, 0.0)
    emit(**render(plan, argv[1], argv[2] if len(argv) == 3 else None))


if __name__ == "__main__":
    main(sys.argv[1:])
