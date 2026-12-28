"""Videowerkzeuge für „Video verlängern“ (seit 0.5.10), laufen im ComfyUI-venv (PyAV, Pillow) wie
outpaint_align.py: den letzten Frame herauslösen und zwei Clips samt Ton aneinanderhängen. Gestreamt Bild
für Bild, damit auch lange 1080p-Videos keinen zweistelligen Gigabyte-Bedarf an Arbeitsspeicher haben.
Kein ffmpeg-Programm nötig; PyAV bringt ComfyUI für SaveVideo ohnehin mit. Ausgabe: eine JSON-Zeile.

    python video_tools.py info <video>
    python video_tools.py probe <datei>            (Video oder reiner Ton, fürs Studio)
    python video_tools.py last-frame <video> <bild.png>
    python video_tools.py concat <erster.mp4> <zweiter.mp4> <ziel.mp4> <crf> [<frames_ueberspringen>]
    python video_tools.py concat-master <erster.mkv> <zweiter.mkv> <ziel.mkv> [<frames_ueberspringen>]
    python video_tools.py last-frames <video> <ziel.mp4> <anzahl>   (die letzten Bilder verlustfrei, seit 0.5.17)
    python video_tools.py retime <video> <ziel.mp4> <fps>   (andere Bildrate, je Bild das nächste, seit 1.8.5)
    python video_tools.py concat-xfade <erster> <zweiter> <ziel.mp4> <crf> <bilder>
    python video_tools.py concat-xfade-master <erster.mkv> <zweiter.mkv> <ziel.mkv> <bilder>
    python video_tools.py preview <video> <vorschau.mp4>   (H.264 für den Browser, höchstens 1920 breit)
    python video_tools.py pad-audio <ton> <ziel.wav> <sekunden> [<vorlauf>]   (mit Stille verlängern, seit 0.5.26;
        <vorlauf> Sekunden Stille davor seit 1.9.2)
    python video_tools.py seam <vorlage> <anschluss> <bilder> [<kettenanfang>]   (Übergang prüfen, seit 1.6.0)
    python video_tools.py portrait <foto> <ziel.png> <max_pixel>   (Foto fürs sprechende Foto, seit 1.8.0)
    python video_tools.py rgb-video <ordner> <breite> <höhe> <fps> <ton> <ziel.mp4> <ziel.mkv|""> <crf>
    python video_tools.py transform <video> <ziel> <rückwärts 0|1> <spiegeln 0|1> <crf> <mp4|master>   (seit 1.9.0)
    python video_tools.py compose-sheet <{Ansicht: Bild} als JSON> <Art> <ziel.png> <breite> <höhe>   (seit 1.9.0)
    python video_tools.py finish-tela <roh.mp4> <ziel.mp4> <ziel.mkv> <crf> <decke_db> <min_lufs> <max_hub_db> [<fps>]
        (Ausgabe von tela zu MP4 und Master wie im ComfyUI-Weg, seit 1.9.11; seit 1.9.15 auch die von sd.cpp:
        WebP mit gleichnamigem WAV, dann mit <fps>)

Beim Anhängen fällt der erste Frame des zweiten Clips weg (er ist der letzte des ersten, das Startbild), samt
dem Ton dieser Bilddauer, damit Bild und Ton synchron bleiben. Kodiert wird wie SaveVideo: H.264, CRF, AAC;
concat-master hängt die verlustfreien Master (FFV1/MKV, comfy_nodes/nvai_video.py) genauso verlustfrei aneinander.

Latent-Kette (seit 0.5.17): Der zweite Clip beginnt mit den letzten <bilder> Bildern des ersten (fest übernommen,
last-frames liefert sie). concat-xfade blendet diese Überlappung linear über, der Ton wechselt mit 40 ms gleich lauter
Überblendung (cos/sin) an der Stelle, an der der zweite Clip neue Bilder zeigt; Bild und Ton bleiben gleich lang.
"""
from __future__ import annotations

import json
import math
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

import av
import numpy as np

sys.path.append(str(Path(__file__).resolve().parent))   # -I lässt den eigenen Ordner weg; upright liegt hier
import upright as up  # noqa: E402
import video_color as vc  # noqa: E402


def info(path: str) -> dict[str, Any]:
    width, height = up.size(path)
    with av.open(path) as c:
        v = c.streams.video[0]
        fps = float(v.average_rate or v.guessed_rate or 24)
        seconds = float(c.duration / av.time_base) if c.duration else None
        return {"width": width, "height": height, "fps": round(fps, 3),
                "frames": int(v.frames or 0), "seconds": round(seconds, 3) if seconds else None,
                "audio": bool(c.streams.audio)}


def probe(path: str) -> dict[str, Any]:
    """Wie info, aber auch für reine Tondateien (Musik, Klänge im Studio): Dauer, Bild- und Tonspur."""
    with av.open(path) as c:
        seconds = float(c.duration / av.time_base) if c.duration else None
        out: dict[str, Any] = {"seconds": round(seconds, 4) if seconds else None, "video": bool(c.streams.video),
                               "audio": bool(c.streams.audio)}
        if zero := up.start(c):
            out["start"] = round(zero, 3)  # die Zeitachse beginnt später: Vorschau ab 0 nötig (studio.make_preview)
        elif c.streams.video and (first := c.streams.video[0].start_time):
            # MP4 ohne Schnittliste: Das erste Bild steht ein, zwei Bilder nach null, davor hielt der Export es an
            if (first_s := float(first * c.streams.video[0].time_base)) > 0.001:
                out["first"] = round(first_s, 5)
        if c.streams.video:
            v = c.streams.video[0]
            rate = v.average_rate or v.guessed_rate or Fraction(24)
            width, height = up.size(path)
            out.update(width=width, height=height,
                       fps=[int(Fraction(rate).limit_denominator(1001).numerator),
                            int(Fraction(rate).limit_denominator(1001).denominator)],
                       frames=int(v.frames or 0))
        if c.streams.audio:
            out["sample_rate"] = c.streams.audio[0].codec_context.sample_rate
        return out


def last_frame(path: str, out: str) -> dict[str, Any]:
    n = 0
    with av.open(path) as c:
        last = None
        for frame in c.decode(video=0):
            last = frame
            n += 1
        if last is None:
            raise SystemExit("Video ohne Bild")
        last = up.upright(last)
        last.to_image().save(out)
        return {"frames": n, "width": last.width, "height": last.height}


def frame_at(path: str, out: str, seconds: float) -> dict[str, Any]:
    """Das Bild zur Medienzeit `seconds` (das erste, das dort beginnt; sonst das letzte) als PNG: „Standbild hier“ im
    Studio, etwa das Bild am Schnittpunkt als Vorlage für den nächsten Clip (Rollenwechsel, seit 27.11.2026)."""
    with av.open(path) as c:
        stream = c.streams.video[0]
        fps, zero = float(stream.average_rate or 24), up.start(c)
        pick, n = None, 0
        for frame in c.decode(video=0):
            pick = frame
            if frame.time is not None and frame.time - zero >= seconds - 0.5 / fps:
                break
            n += 1
        if pick is None:
            raise SystemExit("Video ohne Bild")
        pick = up.upright(pick)
        pick.to_image().save(out)
        return {"frame": n, "time": pick.time, "width": pick.width, "height": pick.height}


def concat(first: str, second: str, out: str, crf: float, skip: int = 1) -> dict[str, Any]:
    a, b = info(first), info(second)
    fps = Fraction(a["fps"]).limit_denominator(1001)
    width, height = a["width"], a["height"]
    with_audio = a["audio"] and b["audio"]
    vcount = acount = 0
    with av.open(out, "w", options={"movflags": "+faststart"}) as dst:
        vs = dst.add_stream("libx264", rate=fps)
        vs.width, vs.height, vs.pix_fmt = width, height, "yuv420p"
        vs.options = {"crf": f"{crf:g}", "preset": "medium"}
        yuv = vc.Yuv709(vs)
        rate = 0
        if with_audio:
            with av.open(first) as c:
                rate = c.streams.audio[0].codec_context.sample_rate or 48000
            ast = dst.add_stream("aac", rate=rate, layout="stereo")
            resampler = av.AudioResampler(format="fltp", layout="stereo", rate=rate)

        def put_audio(frames: list[av.AudioFrame]) -> None:
            nonlocal acount
            for af in frames:
                af.pts = acount
                af.time_base = Fraction(1, rate)
                acount += af.samples
                for packet in ast.encode(af):
                    dst.mux(packet)

        for idx, src in enumerate((first, second)):
            drop_frames = skip if idx == 1 else 0
            drop_samples = int(round(rate * drop_frames / float(fps))) if with_audio else 0
            with av.open(src) as c:
                streams = [c.streams.video[0]] + ([c.streams.audio[0]] if with_audio else [])
                for packet in c.demux(*streams):
                    for frame in packet.decode():
                        if isinstance(frame, av.VideoFrame):
                            if drop_frames:
                                drop_frames -= 1
                                continue
                            frame = yuv(up.upright(frame))
                            frame.pts = vcount
                            frame.time_base = 1 / fps
                            vcount += 1
                            for p in vs.encode(frame):
                                dst.mux(p)
                        elif with_audio:
                            out_frames = resampler.resample(frame)
                            if drop_samples:
                                kept = []
                                for af in out_frames:
                                    if drop_samples >= af.samples:
                                        drop_samples -= af.samples
                                        continue
                                    if drop_samples:
                                        arr = af.to_ndarray()[:, drop_samples:]
                                        af = av.AudioFrame.from_ndarray(np.ascontiguousarray(arr), format="fltp",
                                                                        layout="stereo")
                                        af.sample_rate = rate
                                        drop_samples = 0
                                    kept.append(af)
                                out_frames = kept
                            put_audio(out_frames)
        for p in vs.encode(None):
            dst.mux(p)
        if with_audio:
            put_audio(resampler.resample(None))
            for p in ast.encode(None):
                dst.mux(p)
    return {"frames": vcount, "fps": float(fps), "seconds": round(vcount / float(fps), 3),
            "width": width, "height": height, "audio": with_audio, "skipped": skip}


def concat_master(first: str, second: str, out: str, skip: int = 1) -> dict[str, Any]:
    """Wie concat, aber verlustfrei: zwei Master zu einem neuen Master, Ton als Float-PCM."""
    sys.path.insert(0, str(Path(__file__).resolve().parent / "comfy_nodes"))
    import nvai_video

    a, b = info(first), info(second)
    fps = Fraction(a["fps"]).limit_denominator(1001)
    width, height = a["width"], a["height"]
    with_audio = a["audio"] and b["audio"]
    rate = 0
    if with_audio:
        with av.open(first) as c:
            rate = c.streams.audio[0].codec_context.sample_rate or 48000
    with nvai_video.MasterWriter(out, width, height, fps, rate, 2 if with_audio else 0) as writer:
        for idx, src in enumerate((first, second)):
            drop_frames = skip if idx == 1 else 0
            drop_samples = int(round(rate * drop_frames / float(fps))) if with_audio else 0
            resampler = av.AudioResampler(format="fltp", layout="stereo", rate=rate) if with_audio else None
            with av.open(src) as c:
                streams = [c.streams.video[0]] + ([c.streams.audio[0]] if with_audio else [])
                for packet in c.demux(*streams):
                    for frame in packet.decode():
                        if isinstance(frame, av.VideoFrame):
                            if drop_frames:
                                drop_frames -= 1
                                continue
                            frame = up.upright(frame)
                            if frame.width != width or frame.height != height:
                                frame = frame.reformat(width=width, height=height)
                            writer.add_frame(frame.to_ndarray(format="rgb24"))
                        elif resampler is not None:
                            for af in resampler.resample(frame):
                                arr = af.to_ndarray()
                                if drop_samples:
                                    cut = min(drop_samples, arr.shape[1])
                                    arr, drop_samples = arr[:, cut:], drop_samples - cut
                                if arr.shape[1]:
                                    writer.add_audio(arr.astype(np.float32))
            if resampler is not None:
                for af in resampler.resample(None):
                    writer.add_audio(af.to_ndarray().astype(np.float32))
        frames = writer.frames
    return {"frames": frames, "fps": float(fps), "seconds": round(frames / float(fps), 3), "width": width,
            "height": height, "audio": with_audio, "skipped": skip}


def last_frames(path: str, out: str, n: int) -> dict[str, Any]:
    """Die letzten n Bilder als verlustfreies MP4 (H.264 qp 0 in 4:4:4) mit der Bildrate des Videos: der Übertrag einer
    Latent-Kette, den ComfyUIs LoadVideo liest (MKV listet es nicht als Video)."""
    from collections import deque

    a = info(path)
    fps = Fraction(a["fps"]).limit_denominator(1001)
    held: deque = deque(maxlen=max(1, int(n)))
    with av.open(path) as c:
        for frame in up.frames(c):
            held.append(frame)  # erst die letzten umwandeln: Bei einem langen Film dauerte das länger als das Lesen
        tail = [frame.to_ndarray(format="rgb24") for frame in held]
    if not tail:
        raise SystemExit("Video ohne Bild")
    height, width = tail[0].shape[:2]
    with av.open(out, "w") as dst:
        vs = dst.add_stream("libx264", rate=fps)
        vs.width, vs.height, vs.pix_fmt = width, height, "yuv444p"
        vs.options = {"qp": "0", "preset": "medium"}
        yuv = vc.Yuv709(vs)
        for i, rgb in enumerate(tail):
            vf = yuv(av.VideoFrame.from_ndarray(rgb, format="rgb24"))
            vf.pts, vf.time_base = i, 1 / fps
            for p in vs.encode(vf):
                dst.mux(p)
        for p in vs.encode(None):
            dst.mux(p)
    return {"frames": len(tail), "width": width, "height": height, "fps": float(fps)}


def retime(path: str, out: str, rate: float) -> dict[str, Any]:
    """Auf eine andere Bildrate umrechnen, je Zielbild das zeitlich nächste (keine Zwischenbilder), verlustfrei wie
    last-frames (seit 1.8.5): fürs Vorlagenvideo der MiniMax-Referenz-Fassung, die mit 24 fps rechnet."""
    src = float(info(path)["fps"]) or float(rate)
    fps = Fraction(rate).limit_denominator(1001)
    step = src / float(fps)
    count, width, height = 0, 0, 0
    with av.open(path) as c, av.open(out, "w") as dst:
        vs = None
        for j, frame in enumerate(up.frames(c)):
            rgb = None
            while round(count * step) == j:
                if rgb is None:
                    rgb = frame.to_ndarray(format="rgb24")
                if vs is None:
                    height, width = rgb.shape[:2]
                    vs = dst.add_stream("libx264", rate=fps)
                    vs.width, vs.height, vs.pix_fmt = width, height, "yuv444p"
                    vs.options = {"qp": "0", "preset": "medium"}
                    yuv = vc.Yuv709(vs)
                vf = yuv(av.VideoFrame.from_ndarray(rgb, format="rgb24"))
                vf.pts, vf.time_base = count, 1 / fps
                for p in vs.encode(vf):
                    dst.mux(p)
                count += 1
        if vs is None:
            raise SystemExit("Video ohne Bild")
        for p in vs.encode(None):
            dst.mux(p)
    return {"frames": count, "fps": float(fps), "seconds": round(count / float(fps), 3), "width": width,
            "height": height}


def _audio_all(path: str, rate: int) -> np.ndarray | None:
    """Der ganze Ton als float32 [2, Proben] mit der gewünschten Rate (für die Überblendung; Clips sind kurz)."""
    with av.open(path) as c:
        if not c.streams.audio:
            return None
        resampler = av.AudioResampler(format="fltp", layout="stereo", rate=rate)
        parts = []
        for frame in c.decode(audio=0):
            parts += [af.to_ndarray() for af in resampler.resample(frame)]
        parts += [af.to_ndarray() for af in resampler.resample(None)]
    return np.concatenate(parts, axis=1).astype(np.float32) if parts else None


def _xfade_audio(first: np.ndarray, second: np.ndarray, overlap_s: float, rate: int) -> np.ndarray:
    """Ton des ersten Clips bis zu seinem Ende, dann der des zweiten ab der Stelle, an der er neue Bilder zeigt
    (overlap_s); die letzten 40 ms des ersten gehen gleich laut (cos/sin) in die 40 ms davor des zweiten über.
    Länge = erster + zweiter − Überlappung, wie das Bild."""
    s1, s2 = first.shape[1], min(second.shape[1], int(round(overlap_s * rate)))
    fade = max(1, min(int(0.04 * rate), s1, s2))
    k = np.linspace(0.0, np.pi / 2, fade, dtype=np.float32)
    mixed = first[:, s1 - fade:] * np.cos(k) + second[:, s2 - fade:s2] * np.sin(k)
    return np.concatenate([first[:, :s1 - fade], mixed, second[:, s2:]], axis=1)


def _xfade_frames(first: str, second: str, n: int):
    """Bilder (rgb24) von erstem + zweitem Clip, die n überlappenden linear überblendet; gestreamt bis auf die n Bilder
    am Ende des ersten. Liefert (Anzahl Überblendbilder, Generator)."""
    from collections import deque

    n = max(1, min(int(n), info(first)["frames"] or n, info(second)["frames"] or n))

    def gen():
        held: deque = deque()
        with av.open(first) as c:
            for frame in up.frames(c):
                held.append(frame.to_ndarray(format="rgb24"))
                if len(held) > n:
                    yield held.popleft()
        with av.open(second) as c:
            for i, frame in enumerate(up.frames(c)):
                rgb = frame.to_ndarray(format="rgb24")
                if held:
                    if rgb.shape != held[0].shape:
                        rgb = frame.reformat(width=held[0].shape[1], height=held[0].shape[0]).to_ndarray(format="rgb24")
                    w = (i + 1) / (n + 1)
                    rgb = np.clip(held.popleft().astype(np.float32) * (1 - w) + rgb.astype(np.float32) * w + 0.5,
                                  0, 255).astype(np.uint8)
                yield rgb
        while held:  # zweiter Clip kürzer als die Überlappung
            yield held.popleft()

    return n, gen()


def concat_xfade(first: str, second: str, out: str, crf: float, n: int) -> dict[str, Any]:
    """Latent-Kette anhängen: die n Bilder, die der zweite Clip vom ersten übernommen hat, überblenden statt doppeln."""
    a, b = info(first), info(second)
    fps = Fraction(a["fps"]).limit_denominator(1001)
    width, height = a["width"], a["height"]
    n, frames = _xfade_frames(first, second, n)
    rate, audio = 0, None
    if a["audio"] and b["audio"]:
        with av.open(first) as c:
            rate = c.streams.audio[0].codec_context.sample_rate or 48000
        one, two = _audio_all(first, rate), _audio_all(second, rate)
        if one is not None and two is not None:
            audio = _xfade_audio(one, two, n / float(fps), rate)
    count = 0
    with av.open(out, "w", options={"movflags": "+faststart"}) as dst:
        vs = dst.add_stream("libx264", rate=fps)
        vs.width, vs.height, vs.pix_fmt = width, height, "yuv420p"
        vs.options = {"crf": f"{crf:g}", "preset": "medium"}
        yuv = vc.Yuv709(vs)
        ast = dst.add_stream("aac", rate=rate, layout="stereo") if audio is not None else None
        for rgb in frames:
            vf = yuv(av.VideoFrame.from_ndarray(rgb, format="rgb24"))
            vf.pts, vf.time_base = count, 1 / fps
            count += 1
            for p in vs.encode(vf):
                dst.mux(p)
        for p in vs.encode(None):
            dst.mux(p)
        if ast is not None:
            for start in range(0, audio.shape[1], 1024):
                af = av.AudioFrame.from_ndarray(np.ascontiguousarray(audio[:, start:start + 1024]), format="fltp",
                                                layout="stereo")
                af.sample_rate, af.pts, af.time_base = rate, start, Fraction(1, rate)
                for p in ast.encode(af):
                    dst.mux(p)
            for p in ast.encode(None):
                dst.mux(p)
    return {"frames": count, "fps": float(fps), "seconds": round(count / float(fps), 3), "width": width,
            "height": height, "audio": audio is not None, "xfade": n}


def concat_xfade_master(first: str, second: str, out: str, n: int) -> dict[str, Any]:
    """Wie concat_xfade, aber verlustfrei: zwei Master zu einem neuen Master, Ton als Float-PCM."""
    sys.path.insert(0, str(Path(__file__).resolve().parent / "comfy_nodes"))
    import nvai_video

    a, b = info(first), info(second)
    fps = Fraction(a["fps"]).limit_denominator(1001)
    n, frames = _xfade_frames(first, second, n)
    rate, audio = 0, None
    if a["audio"] and b["audio"]:
        with av.open(first) as c:
            rate = c.streams.audio[0].codec_context.sample_rate or 48000
        one, two = _audio_all(first, rate), _audio_all(second, rate)
        if one is not None and two is not None:
            audio = _xfade_audio(one, two, n / float(fps), rate)
    with nvai_video.MasterWriter(out, a["width"], a["height"], fps, rate, 2 if audio is not None else 0) as writer:
        for rgb in frames:
            writer.add_frame(rgb)
        if audio is not None:
            writer.add_audio(audio)
        count = writer.frames
    return {"frames": count, "fps": float(fps), "seconds": round(count / float(fps), 3), "width": a["width"],
            "height": a["height"], "audio": audio is not None, "xfade": n}


def preview(src: str, out: str) -> dict[str, Any]:
    """Vorschau zum Ansehen im Browser für Dateien, die er nicht abspielt (FFV1, ProRes, MKV/AVI mit fremden Codecs):
    H.264 mit CRF 20, höchstens 1920 Bildpunkte breit, Ton als AAC. Bild und Ton liegen nach ihrer Zeit (seit 1.10.0), wie der
    Export sie liest: ab dem Anfang der Datei, bei wechselnder Bildrate steht ein Bild länger. Bis 1.9.16 zählten die Bilder
    durch, und bei Handyvideos lief der Ton davon."""
    a = info(src)
    fps = Fraction(a["fps"] or 24).limit_denominator(1001)
    width, height = a["width"], a["height"]
    if width > 1920:
        width, height = 1920, int(round(height * 1920 / width / 2)) * 2
    width, height = width // 2 * 2, height // 2 * 2
    count = 0
    with av.open(src) as c, av.open(out, "w", options={"movflags": "+faststart"}) as dst:
        vs = dst.add_stream("libx264", rate=fps)
        vs.width, vs.height, vs.pix_fmt = width, height, "yuv420p"
        vs.options = {"crf": "20", "preset": "veryfast"}
        yuv = vc.Yuv709(vs)
        streams = [c.streams.video[0]]
        ast = resampler = None
        apos, zero, shown, silent = 0, up.start(c), None, True

        def show(frame: Any) -> None:
            nonlocal count
            frame.pts, frame.time_base = count, 1 / fps
            count += 1
            for p in vs.encode(frame):
                dst.mux(p)

        if c.streams.audio:
            rate = c.streams.audio[0].codec_context.sample_rate or 48000
            ast = dst.add_stream("aac", rate=rate, layout="stereo")
            resampler = av.AudioResampler(format="fltp", layout="stereo", rate=rate)
            streams.append(c.streams.audio[0])
        for packet in c.demux(*streams):
            for frame in packet.decode():
                if isinstance(frame, av.VideoFrame):
                    # Ab welchem Bild der Vorschau dieses gilt (1 ms Spielraum wie im Export, studio_render.TIME_SLACK)
                    due = (count + (shown is not None) if frame.time is None
                           else math.ceil((frame.time - zero - 0.001) * float(fps)))
                    frame = yuv(up.upright(frame))
                    if shown is None:
                        shown = frame  # vor dem ersten Bild steht es schon
                    while count < due:
                        show(shown)
                    shown = frame
                elif resampler is not None:
                    if silent and frame.time is not None and frame.time - zero > 0.002:
                        # Der Ton beginnt später als das Bild: vorne Stille (höchstens eine Minute, kaputte Zeitangaben)
                        gap = int(round(min(60.0, frame.time - zero) * rate))
                        quiet = av.AudioFrame.from_ndarray(np.zeros((2, gap), np.float32), format="fltp", layout="stereo")
                        quiet.sample_rate, quiet.pts, quiet.time_base = rate, 0, Fraction(1, rate)
                        apos = gap
                        for p in ast.encode(quiet):
                            dst.mux(p)
                    silent = False
                    for af in resampler.resample(frame):
                        af.pts, af.time_base = apos, Fraction(1, af.sample_rate)
                        apos += af.samples
                        for p in ast.encode(af):
                            dst.mux(p)
        if shown is not None:
            show(shown)
        for p in vs.encode(None):
            dst.mux(p)
        if ast is not None:
            for af in resampler.resample(None):
                af.pts, af.time_base = apos, Fraction(1, af.sample_rate)
                apos += af.samples
                for p in ast.encode(af):
                    dst.mux(p)
            for p in ast.encode(None):
                dst.mux(p)
    return {"frames": count, "width": width, "height": height}


def pad_audio(src: str, out: str, seconds: float, lead: float = 0.0) -> dict[str, Any]:
    """Ton auf `seconds` Sekunden mit Stille verlängern (seit 0.5.26), als WAV mit 16 bit, Rate und Kanälen der Quelle
    (mono bleibt mono, alles darüber wird Stereo). Ein vorgegebener Ton (audio_asset_id) bestimmt die Länge eines
    LTX-Videos; das 8n+1-Raster rundet jetzt auf, die Lücke bis zum Ende des Videos ist Stille. Ist der Ton schon so
    lang, bleibt er unverändert (nur umgewandelt). `lead` (seit 1.9.2): so viele Sekunden Stille davor, für den
    Vorlauf, den das Studio nach dem Startbild rechnet und im Schnitt überspringt."""
    import wave
    with av.open(src) as c:
        if not c.streams.audio:
            raise SystemExit(f"kein Ton in {src}")
        cc = c.streams.audio[0].codec_context
        rate = cc.sample_rate or 48000
        layout = "mono" if len(cc.layout.channels) == 1 else "stereo"
        resampler = av.AudioResampler(format="s16", layout=layout, rate=rate)
        parts = []
        for frame in c.decode(audio=0):
            parts += [af.to_ndarray().reshape(-1) for af in resampler.resample(frame)]
        parts += [af.to_ndarray().reshape(-1) for af in resampler.resample(None)]
    channels = 1 if layout == "mono" else 2
    data = np.concatenate(parts).astype("<i2") if parts else np.zeros(0, "<i2")  # s16 ist verschränkt: L R L R …
    quiet = quiet_start(data, rate * channels)
    if lead > 0:
        data = np.concatenate([np.zeros(int(round(lead * rate)) * channels, "<i2"), data])
    have = data.size // channels
    want = max(have, int(round(seconds * rate)))
    data = np.concatenate([data, np.zeros((want - have) * channels, "<i2")])
    with wave.open(out, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(data.tobytes())
    return {"seconds": round(want / rate, 4), "padded": round((want - have) / rate, 4), "rate": rate,
            "channels": channels, "quiet": quiet}


def quiet_start(data: np.ndarray, per_second: int) -> float:
    """So viele Sekunden Stille stehen am Anfang (LongCats Anlauf, longcat.lead_frames): bis zum ersten Fenster von 20 ms, das
    lauter ist als −45 dBFS und höchstens 35 dB unter dem lautesten liegt."""
    size = max(1, per_second // 50)
    n = data.size // size
    if not n:
        return 0.0
    level = 20 * np.log10(np.sqrt(np.mean((data[:n * size].reshape(n, size) / 32768.0) ** 2, axis=1)) + 1e-9)
    loud = np.flatnonzero(level > max(-45.0, float(level.max()) - 35.0))
    return round(float(loud[0] if loud.size else n) / 50, 3)


def fit_image(src: str, out: str, width: int, height: int, mode: str) -> dict[str, Any]:
    """Bild auf die Zielgroesse wie ImageScale im ComfyUI-Weg (mittig beschnitten, Lanczos), fuer die Vulkan-Engine
    (Start- und Maskenbild; Pillow gibt es nur im ComfyUI-venv)."""
    from PIL import Image, ImageOps
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im).convert(mode)
        ImageOps.fit(im, (int(width), int(height)), Image.LANCZOS).save(out)
    return {"width": int(width), "height": int(height)}


def outpaint_image(src: str, img_out: str, mask_out: str, width: int, height: int, left: int, top: int, right: int,
                   bottom: int, feather: int) -> dict[str, Any]:
    """Erweitern fuer die Vulkan-Engine wie ImagePadForOutpaint: Rand ergaenzen (grob mit der Farbe des Bildes), Maske
    weiss im neuen Rand mit weichem Uebergang ins Bild, dann auf die Zielgroesse (ohne Beschnitt)."""
    from PIL import Image, ImageFilter, ImageOps
    left, top, right, bottom = (max(0, int(v)) for v in (left, top, right, bottom))
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        w, h = im.size
        canvas = Image.new("RGB", (w + left + right, h + top + bottom))
        canvas.paste(im.resize(canvas.size, Image.BILINEAR))
        canvas.paste(im, (left, top))
    mask = Image.new("L", canvas.size, 255)
    mask.paste(0, (left, top, left + w, top + h))
    mask = mask.filter(ImageFilter.GaussianBlur(max(1, int(feather)) / 2))
    for box in ((0, 0, canvas.width, top), (0, top + h, canvas.width, canvas.height), (0, 0, left, canvas.height),
                (left + w, 0, canvas.width, canvas.height)):
        if box[2] > box[0] and box[3] > box[1]:
            mask.paste(255, box)
    canvas.resize((int(width), int(height)), Image.LANCZOS).save(img_out)
    mask.resize((int(width), int(height)), Image.BILINEAR).save(mask_out)
    return {"width": int(width), "height": int(height)}


def to_wav(src: str, out: str, seconds: float) -> dict[str, Any]:
    """Ton als WAV (16 bit, mono, 24 kHz) fuer audio.cpp: Stimmvorlagen aus MP3, MP4 usw., die ersten `seconds`."""
    import wave
    audio = _audio_all(src, 24000)
    if audio is None:
        raise SystemExit("no audio stream")
    mono = audio.mean(axis=0)[: int(float(seconds) * 24000)]
    pcm = (np.clip(mono, -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(pcm.tobytes())
    # source_seconds (seit 1.8.1): wie lang die Aufnahme war; das sprechende Foto meldet damit, dass es abschnitt
    return {"seconds": round(len(mono) / 24000, 3), "source_seconds": round(audio.shape[-1] / 24000, 3)}


def finish_audio(src: str, out: str, ceiling_db: float) -> dict[str, Any]:
    """Ton von audio.cpp wie im ComfyUI-Weg in den Verlauf: Spitzen hoechstens `ceiling_db` (ganzes Stueck leiser,
    keine Kompression), MP3 mit 320 kbit/s, 44,1 kHz Stereo."""
    rate = 44100
    audio = _audio_all(src, rate)
    if audio is None:
        raise SystemExit("no audio stream")
    peak = float(np.max(np.abs(audio))) if audio.size else 0.0
    limit = 10 ** (float(ceiling_db) / 20)
    if peak > limit:
        audio = audio * (limit / peak)
    with av.open(out, "w", format="mp3") as c:
        stream = c.add_stream("mp3", rate=rate)
        stream.bit_rate = 320000
        stream.layout = "stereo"
        frame = av.AudioFrame.from_ndarray(np.ascontiguousarray(audio.astype(np.float32)), format="fltp",
                                           layout="stereo")
        frame.sample_rate = rate
        for packet in stream.encode(frame):
            c.mux(packet)
        for packet in stream.encode(None):
            c.mux(packet)
    return {"seconds": round(audio.shape[1] / rate, 3),
            "peak_db": round(20 * float(np.log10(max(peak, 1e-9))), 2)}


BAR_DARK = 26  # hellster Bildpunkt einer Zeile, die noch als Balken gilt (0 bis 255; das Rauschen der Kompression bleibt darunter)
BAR_EDGE = 0.3  # so viel der Kante ist gleich hinter dem Balken heller: echte Balken 0,76 und 0,94, Motive vor schwarzem Grund höchstens 0,16


def black_bars(grays: list[np.ndarray]) -> dict[str, int] | None:
    """Schwarze Balken oben und unten bzw. links und rechts in Pixeln (seit 1.13.0): Zeilen, die in keinem der Bilder heller als
    BAR_DARK werden, mindestens 3 % der Kante, auf beiden Seiten gleich breit und mit gerader Kante (BAR_EDGE). Ein dunkler Himmel
    oder ein Motiv vor schwarzem Grund zählt so nicht (762 Bilder und Clips durchgesehen)."""
    whole = np.maximum.reduce(grays)
    bars: dict[str, int] = {}
    for rows, names in ((whole, ("top", "bottom")), (whole.T, ("left", "right"))):
        n = len(rows)
        bright = np.flatnonzero(rows.max(axis=1) > BAR_DARK)
        if not len(bright):
            return None  # ganz schwarz
        a, b, deep = int(bright[0]), int(n - 1 - bright[-1]), max(4, n // 100)
        if min(a, b) < 0.03 * n or abs(a - b) > max(4, 0.01 * n):
            continue
        behind = (rows[a:a + deep], rows[n - b - deep:n - b])  # die ersten Zeilen im Bild
        if all((part.max(axis=0) > BAR_DARK).mean() >= BAR_EDGE for part in behind):
            bars.update(zip(names, (a, b)))
    return bars or None


def look(src: str, outdir: str, n: int, max_side: int) -> dict[str, Any]:
    """Ein Bild bzw. `n` Einzelbilder über ein Video verteilt (Anfang, Mitte, Ende) als JPEG mit höchstens `max_side`
    Pixeln an der langen Seite, für view_asset (MCP, seit 1.5.0): So sieht ein Agent die Ergebnisse selbst, auch über
    eine MCP-Verbindung von einem anderen Rechner aus."""
    from PIL import Image
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)

    def save(img: Any, name: str) -> str:
        img = img.convert("RGB")
        w, h = img.size
        f = min(1.0, float(max_side) / max(w, h))
        if f < 1.0:
            img = img.resize((max(1, round(w * f)), max(1, round(h * f))), Image.LANCZOS)
        path = out / name
        img.save(path, quality=88)
        return str(path)

    if Path(src).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"):
        with Image.open(src) as im:
            size = im.size
            return {"width": size[0], "height": size[1], "bars": black_bars([np.asarray(im.convert("L"))]),
                    "frames": [{"path": save(im, "0.jpg"), "time": None}]}
    with av.open(src) as c:
        stream = c.streams.video[0]
        if stream.duration and stream.time_base:
            duration = float(stream.duration * stream.time_base)
        else:
            duration = float(c.duration or 0) / 1e6
        n = max(1, min(6, int(n)))
        targets = [duration * (0.5 if n == 1 else 0.08 + 0.84 * i / (n - 1)) for i in range(n)]
        frames: list[dict[str, Any]] = []
        grays: list[np.ndarray] = []
        width = height = 0
        zero = up.start(c)
        for i, t in enumerate(targets):
            c.seek(int((zero + max(0.0, t - 0.5)) / float(stream.time_base)), stream=stream, backward=True)
            pick = None
            for frame in c.decode(stream):
                pick = frame
                if frame.time is not None and frame.time - zero >= t:
                    break
            if pick is None:
                continue
            pick = up.upright(pick)
            width, height = pick.width, pick.height
            img = pick.to_image()
            grays.append(np.asarray(img.convert("L")))
            frames.append({"path": save(img, f"{i}.jpg"),
                           "time": round(float((pick.time or zero) - zero), 2)})
    return {"width": width, "height": height, "duration": round(duration, 2), "bars": black_bars(grays) if grays else None,
            "frames": frames}


def finish_video(src: str, out: str, ceiling_db: float, min_lufs: float | None = None,
                 max_lift_db: float = 36.0) -> dict[str, Any]:
    """Video von stable-diffusion.cpp mit Ton (LTX-2.5 über Vulkan, seit 1.5.0): das Bild unverändert übernehmen, den
    Ton (PCM im WebM, das Browser nicht abspielen) wie im ComfyUI-Weg behandeln und als Opus mit 192 kbit/s in eine
    neue WebM-Datei legen: mit `min_lufs` leise Stücke als Ganzes auf diese Mindestlautheit heben (NVAIAudioLift,
    höchstens `max_lift_db`, Spitzen bis `ceiling_db`), dann Spitzen höchstens `ceiling_db` (ganzes Stück leiser,
    keine Kompression)."""
    rate = 48000
    audio = _audio_all(src, rate)
    peak = 0.0
    lift_db, lufs = 0.0, None
    if min_lufs is not None and audio is not None and audio.size:
        sys.path.insert(0, str(Path(__file__).resolve().parent / "comfy_nodes"))
        import nvai_audio
        audio, lift_db, lufs = nvai_audio.lift_quiet(audio, rate, float(min_lufs), float(ceiling_db),
                                                     float(max_lift_db))
    with av.open(src) as inp, av.open(out, "w", format="webm") as c:
        vin = inp.streams.video[0]
        vout = c.add_stream_from_template(vin)
        aout = None
        if audio is not None and audio.size:
            peak = float(np.max(np.abs(audio)))
            limit = 10 ** (float(ceiling_db) / 20)
            if peak > limit:
                audio = audio * (limit / peak)
            aout = c.add_stream("libopus", rate=rate)
            aout.bit_rate = 192000
            aout.layout = "stereo"
        for packet in inp.demux(vin):
            if packet.dts is None:
                continue
            packet.stream = vout
            c.mux(packet)
        if aout is not None:
            frame = av.AudioFrame.from_ndarray(np.ascontiguousarray(audio.astype(np.float32)), format="fltp",
                                               layout="stereo")
            frame.sample_rate = rate
            frame.pts = 0
            for packet in aout.encode(frame):
                c.mux(packet)
            for packet in aout.encode(None):
                c.mux(packet)
    return {"audio": aout is not None, "peak_db": round(20 * float(np.log10(max(peak, 1e-9))), 2),
            "lift_db": round(lift_db, 2), "lufs": round(lufs, 1) if lufs is not None else None}


SEAM_SIZE = (96, 54)  # klein genug, dass Rauschen und Kompression kaum zählen; groß genug für Formen und Farbe


def _small_frames(path: str, n: int, tail: bool) -> list[np.ndarray]:
    """Die ersten oder letzten n Bilder eines Videos, verkleinert auf SEAM_SIZE (RGB, uint8)."""
    out: list[np.ndarray] = []
    with av.open(path) as c:
        stream = c.streams.video[0]
        stream.thread_type = "AUTO"
        for frame in up.frames(c):
            out.append(frame.to_ndarray(format="rgb24", width=SEAM_SIZE[0], height=SEAM_SIZE[1]))
            if not tail and len(out) >= n:
                break
            if tail and len(out) > n:
                out.pop(0)
    return out


def _color(frame: np.ndarray) -> dict[str, Any]:
    f = frame.astype(np.float32)
    luma = f @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    return {"mean": [round(float(x), 2) for x in f.reshape(-1, 3).mean(axis=0)], "contrast": round(float(luma.std()), 2)}


def seam(first: str, second: str, n: int, head: str | None = None) -> dict[str, Any]:
    """Übergang einer Latent-Kette (seit 1.6.0, Studio „Übergänge prüfen“). Die ersten n Bilder des Anschlusses sind
    die letzten n der Vorlage, fest übernommen; `carry` (Prozent des Tonwertumfangs) zeigt, ob das hielt. Sichtbar
    springt es erst danach, wo das Modell frei weiterrechnet: `jump` ist der Bildwechsel vom letzten übernommenen zum
    ersten neuen Bild, geteilt durch den üblichen Bildwechsel im Rest des Clips (Median; 1 = wie jede andere Bewegung).
    Gemessen an neun Ketten aus dem Studio (Dezember 2026): carry 0,5-0,7 %. Mit `head` (erster Clip der Kette) dazu
    Farbe und Kontrast des letzten Bilds gegen dessen erstes, nur als Angabe: Abblenden und Ortswechsel sind gewollt."""
    n = max(1, int(n))
    a = _small_frames(first, n, tail=True)
    b = _small_frames(second, 10 ** 6, tail=False)
    m = min(len(a), len(b))
    if not m:
        return {"frames": 0}
    diff = lambda x, y: float(np.abs(x.astype(np.int16) - y.astype(np.int16)).mean()) / 2.55  # noqa: E731
    carried = [diff(a[len(a) - m + k], b[k]) for k in range(m)]
    out: dict[str, Any] = {"frames": m, "carry": round(sum(carried) / m, 2)}
    steps = [diff(b[k], b[k + 1]) for k in range(len(b) - 1)]
    if len(steps) > n + 2:
        at = steps[n - 1]
        typical = float(np.median(steps[n:]))
        out.update(step=round(at, 2), typical=round(typical, 2), jump=round(at / max(typical, 0.25), 2))
    if head:
        start = _small_frames(head, 1, tail=False)
        if start and b:
            c0, c1 = _color(start[0]), _color(b[-1])
            dist = float(np.linalg.norm(np.array(c1["mean"]) - np.array(c0["mean"]))) / 2.55
            out.update(drift=round(dist, 2), contrast=round(c1["contrast"] / max(c0["contrast"], 1e-3), 3))
    return out


def portrait(src: str, out: str, max_pixels: int) -> dict[str, Any]:
    """Foto für das sprechende Foto (TalkingHead, seit 1.8.0): EXIF-Drehung anwenden, höchstens max_pixels und gerade
    Seitenlängen (H.264 in yuv420p braucht sie), sonst unverändert; das Gesicht wird später an diese Stelle gesetzt."""
    from PIL import Image, ImageOps
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        w, h = im.size
        scale = min(1.0, (int(max_pixels) / float(w * h)) ** 0.5)
        tw, th = max(2, int(w * scale) // 2 * 2), max(2, int(h * scale) // 2 * 2)
        if (tw, th) != (w, h):
            im = im.resize((tw, th), Image.LANCZOS)
        im.save(out)
    return {"width": tw, "height": th, "source": [w, h]}


def rgb_video(frames_dir: str, width: int, height: int, fps: float, audio_src: str, out_mp4: str, out_master: str,
              crf: float) -> dict[str, Any]:
    """Rohbilder (RGB24, ein Bild je Datei, wie audio.cpp TalkingHead sie schreibt) mit dem Ton aus audio_src zu MP4
    (H.264, AAC) und zur verlustfreien Kopie (FFV1 in MKV, Ton als Float-PCM, wie NVAISaveMaster). Jedes Rohbild wird
    nach dem Lesen gelöscht, damit der Platzbedarf nicht doppelt anfällt. out_master leer = ohne Kopie."""
    sys.path.insert(0, str(Path(__file__).resolve().parent / "comfy_nodes"))
    import nvai_video

    files = sorted(Path(frames_dir).glob("*.rgb"))
    if not files:
        raise SystemExit("no frames")
    w, h = int(width), int(height)
    ew, eh = w - w % 2, h - h % 2
    rate = Fraction(fps).limit_denominator(1001)
    n = len(files)
    seconds = n / float(rate)
    audio = _audio_all(audio_src, 48000) if audio_src else None
    if audio is not None:
        audio = audio[:, : int(round(seconds * 48000))]
        audio = np.repeat(audio[:1], 2, axis=0) if audio.shape[0] == 1 else audio[:2]
        audio = np.ascontiguousarray(audio, dtype=np.float32)
        if audio.shape[1] < int(round(seconds * 48000)):  # Ton kürzer als das Bild: mit Stille auffüllen
            audio = np.pad(audio, ((0, 0), (0, int(round(seconds * 48000)) - audio.shape[1])))
    master = (nvai_video.MasterWriter(out_master, ew, eh, rate, 48000 if audio is not None else 0,
                                      2 if audio is not None else 0) if out_master else None)
    done_samples = 0
    with av.open(out_mp4, "w", options={"movflags": "+faststart"}) as dst:
        vs = dst.add_stream("libx264", rate=rate)
        vs.width, vs.height, vs.pix_fmt = ew, eh, "yuv420p"
        vs.options = {"crf": f"{float(crf):g}", "preset": "medium"}
        yuv = vc.Yuv709(vs)
        ast = dst.add_stream("aac", rate=48000, layout="stereo") if audio is not None else None

        def put_audio(upto: int) -> None:
            nonlocal done_samples
            while ast is not None and done_samples < upto:
                part = np.ascontiguousarray(audio[:, done_samples:min(upto, done_samples + 1024)])
                af = av.AudioFrame.from_ndarray(part, format="fltp", layout="stereo")
                af.sample_rate = 48000
                af.pts = done_samples
                af.time_base = Fraction(1, 48000)
                done_samples += part.shape[1]
                for packet in ast.encode(af):
                    dst.mux(packet)

        for i, f in enumerate(files):
            raw = np.frombuffer(f.read_bytes(), np.uint8)
            if raw.size != w * h * 3:
                raise SystemExit(f"{f.name}: {raw.size} bytes, expected {w * h * 3}")
            rgb = np.ascontiguousarray(raw.reshape(h, w, 3)[:eh, :ew])
            if master is not None:
                master.add_frame(rgb)
            frame = yuv(av.VideoFrame.from_ndarray(rgb, format="rgb24"))
            frame.pts = i
            frame.time_base = 1 / rate
            for packet in vs.encode(frame):
                dst.mux(packet)
            if audio is not None:  # Ton im Gleichschritt, damit die Datei verschachtelt bleibt
                put_audio(min(audio.shape[1], int(round((i + 1) / float(rate) * 48000))))
            f.unlink()
        for packet in vs.encode(None):
            dst.mux(packet)
        if audio is not None:
            put_audio(audio.shape[1])
            for packet in ast.encode(None):
                dst.mux(packet)
    if master is not None:
        if audio is not None:
            master.add_audio(audio)
        master.close()
    return {"frames": n, "fps": float(rate), "seconds": round(seconds, 3), "width": ew, "height": eh,
            "audio": audio is not None, "master": master is not None}


def _webp_frames(src: str, rate: Fraction) -> Any:
    """Bilder eines animierten WebP von sd.cpp (RGB). libwebp fasst gleiche Bilder hintereinander zu einem mit laengerer
    Dauer zusammen; jedes kommt so oft, wie seine Zeitspanne Bilder der Bildrate enthaelt (Zeiten auf Millisekunden
    gerundet wie in encode_animated_webp)."""
    from PIL import Image, ImageSequence
    i = 0
    with Image.open(src) as img:
        for frame in ImageSequence.Iterator(img):
            rgb = np.asarray(frame.convert("RGB"))
            end = frame.info.get("timestamp", 0) + frame.info.get("duration", 0)
            while int(i * 1000 / rate + Fraction(1, 2)) < end:
                yield rgb
                i += 1


def finish_tela(src: str, out_mp4: str, out_master: str, crf: float, ceiling_db: float, min_lufs: float,
                max_lift_db: float, fps: float | None = None) -> dict[str, Any]:
    """Ausgabe von tela (seit 1.9.11; H.264 verlustfrei in 4:4:4 mit dem Ton des Modells) wie im ComfyUI-Weg: leise
    Szenen als Ganzes auf `min_lufs` heben (NVAIAudioLift), Master als FFV1/MKV mit diesem Ton als Float-PCM
    (NVAISaveMaster nimmt ihn vor dem Limiter), MP4 mit H.264 (CRF `crf`, 4:2:0) und AAC, Spitzen höchstens
    `ceiling_db` (ganzes Stück leiser, keine Kompression). Bild für Bild gestreamt. Seit 1.9.15 auch für sd.cpp:
    animiertes WebP mit dem Ton als WAV daneben (`fps`: WebP kennt nur Millisekunden) oder AVI."""
    sys.path.insert(0, str(Path(__file__).resolve().parent / "comfy_nodes"))
    import nvai_audio
    import nvai_video

    rate_a = 48000
    webp = src.lower().endswith(".webp")
    if webp:
        from PIL import Image
        with Image.open(src) as img:
            w, h = img.size
            n_frames = getattr(img, "n_frames", 1)
        rate = Fraction(fps or 24).limit_denominator(1001)
        wav = Path(src).with_suffix(".wav")
        audio = _audio_all(str(wav), rate_a) if wav.exists() else None
    else:
        with av.open(src) as probe_c:
            vin = probe_c.streams.video[0]
            rate = Fraction(vin.average_rate or vin.guessed_rate or 24).limit_denominator(1001)
            w, h = vin.codec_context.width, vin.codec_context.height
            n_frames = vin.frames or 0
        audio = _audio_all(src, rate_a)

    def frames() -> Any:
        if webp:
            yield from _webp_frames(src, rate)
            return
        with av.open(src) as inp:
            stream = inp.streams.video[0]
            stream.thread_type = "AUTO"
            for frame in inp.decode(stream):
                yield frame.to_ndarray(format="rgb24")
    lift_db, lufs, peak = 0.0, None, 0.0
    if audio is not None and audio.size:
        audio, lift_db, lufs = nvai_audio.lift_quiet(audio, rate_a, float(min_lufs), float(ceiling_db),
                                                     float(max_lift_db))
        audio = np.ascontiguousarray(audio, dtype=np.float32)
        peak = float(np.max(np.abs(audio)))
        limit = 10 ** (float(ceiling_db) / 20)
        limited = audio * (limit / peak) if peak > limit else audio
    else:
        audio = limited = None
    ew, eh = w - w % 2, h - h % 2
    master = nvai_video.MasterWriter(out_master, ew, eh, rate, rate_a if audio is not None else 0,
                                     2 if audio is not None else 0) if out_master else None
    done_samples, i = 0, 0
    with av.open(out_mp4, "w", options={"movflags": "+faststart"}) as dst:
        vs = dst.add_stream("libx264", rate=rate)
        vs.width, vs.height, vs.pix_fmt = ew, eh, "yuv420p"
        vs.options = {"crf": f"{float(crf):g}", "preset": "medium"}
        yuv = vc.Yuv709(vs)
        ast = dst.add_stream("aac", rate=rate_a, layout="stereo") if limited is not None else None

        def put_audio(upto: int) -> None:
            nonlocal done_samples
            while ast is not None and done_samples < upto:
                part = np.ascontiguousarray(limited[:, done_samples:min(upto, done_samples + 1024)])
                af = av.AudioFrame.from_ndarray(part, format="fltp", layout="stereo")
                af.sample_rate = rate_a
                af.pts = done_samples
                af.time_base = Fraction(1, rate_a)
                done_samples += part.shape[1]
                for packet in ast.encode(af):
                    dst.mux(packet)

        for picture in frames():
            rgb = np.ascontiguousarray(picture[:eh, :ew])
            if master is not None:
                master.add_frame(rgb)
            out = yuv(av.VideoFrame.from_ndarray(rgb, format="rgb24"))
            out.pts = i
            out.time_base = 1 / rate
            for packet in vs.encode(out):
                dst.mux(packet)
            i += 1
            if limited is not None:
                put_audio(min(limited.shape[1], int(round(i / float(rate) * rate_a))))
        for packet in vs.encode(None):
            dst.mux(packet)
        if limited is not None:
            put_audio(limited.shape[1])
            for packet in ast.encode(None):
                dst.mux(packet)
    if master is not None:
        if audio is not None:
            master.add_audio(audio[:, : int(round(i / float(rate) * rate_a))])
        master.close()
    return {"frames": i or n_frames, "fps": float(rate), "width": ew, "height": eh, "audio": audio is not None,
            "peak_db": round(20 * float(np.log10(max(peak, 1e-9))), 2) if audio is not None else None,
            "lift_db": round(lift_db, 2), "lufs": round(lufs, 1) if lufs is not None else None,
            "master": master is not None}


def fonts() -> dict[str, Any]:
    """Installierte Schriften für die Textspur des Studios (seit 1.9.0, fonts.py): Familie und Schnitt aus der Datei
    (Pillow), Sammlungen (.ttc) je Schnitt mit index. Ordner von Windows, macOS und Linux."""
    import os

    from PIL import ImageFont

    home = Path.home()
    dirs = [Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts",
            home / "AppData" / "Local" / "Microsoft" / "Windows" / "Fonts",
            Path("/System/Library/Fonts"), Path("/Library/Fonts"), home / "Library" / "Fonts",
            Path("/usr/share/fonts"), Path("/usr/local/share/fonts"), home / ".fonts", home / ".local/share/fonts"]
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for d in dirs:
        if not d.is_dir():
            continue
        for f in sorted(d.rglob("*")):
            if f.suffix.lower() not in (".ttf", ".otf", ".ttc") or str(f).lower() in seen:
                continue
            seen.add(str(f).lower())
            for index in range(8 if f.suffix.lower() == ".ttc" else 1):
                try:
                    family, style = ImageFont.truetype(str(f), 12, index=index).getname()
                except (OSError, ValueError):
                    break
                if family:
                    out.append({"family": family, "style": style or "Regular", "path": str(f), "index": index})
    return {"fonts": out}


SHEET_ORDER = {"person": ["closeup", "main", "front", "three_quarter", "profile", "back"],
               "vehicle": ["main", "side", "front", "rear", "interior"], "prop": ["main", "side", "detail"],
               "group": ["main", "closeup"]}
SHEET_TURN = ("front", "three_quarter", "profile", "back")  # die ganze Figur rundum: nebeneinander und gleich groß
SHEET_PAD = 24
SHEET_RATIO = 4 / 3      # Breite zu Höhe, der das Blatt nahe kommen soll
SHEET_GROW = 1.4         # höchstens so weit über die eigene Größe hinaus, mehr zeigt nichts Neues


def _figure_only(img: Any) -> Any:
    """Leerer Studiogrund links und rechts der ganzen Figur weg, damit sie im Blatt größer wird. Jede Zeile wird mit ihren
    eigenen Rändern verglichen (der Grund läuft von oben nach unten heller oder dunkler); steht dort etwas anderes als
    leerer Grund, bleibt das Bild ganz."""
    small = img.resize((max(1, img.width // 4), max(1, img.height // 4)))
    a = np.asarray(small, dtype=np.int16)
    left, right = np.median(a[:, :3], axis=1), np.median(a[:, -3:], axis=1)
    if np.mean(np.abs(left - right).max(axis=1) > 40) > 0.1:
        return img
    found = (np.abs(a - ((left + right) / 2)[:, None, :]).max(axis=2) > 30).mean(axis=0) > 0.012
    if not found.any():
        return img
    cols = np.flatnonzero(found)
    margin = 0.05 * img.height
    x0, x1 = cols[0] * 4 - margin, (cols[-1] + 1) * 4 + margin
    want = max(x1 - x0, 0.42 * img.height)
    if want >= img.width * 0.95:
        return img
    x0 = min(max(0.0, (x0 + x1 - want) / 2), img.width - want)
    return img.crop((round(x0), 0, round(x0 + want), img.height))


def _sheet_rows(ratios: list[float], width: int, turn: list[bool]) -> tuple[list[list[int]], list[float]]:
    """Zeilen und ihre Höhen, sodass jede Zeile die Breite füllt, alle Bilder etwa gleich groß werden, das Blatt nicht zu
    hoch oder flach gerät und die Ansichten rundum in einer Zeile bleiben."""
    best: tuple[float, list[list[int]], list[float]] | None = None
    n = len(ratios)
    for cuts in range(1 << (n - 1)):
        rows: list[list[int]] = [[0]]
        for i in range(1, n):
            if cuts >> (i - 1) & 1:
                rows.append([])
            rows[-1].append(i)
        heights = [(width - SHEET_PAD * (len(r) + 1)) / sum(ratios[i] for i in r) for r in rows]
        areas = [ratios[i] * h * h for r, h in zip(rows, heights) for i in r]
        total = sum(heights) + SHEET_PAD * (len(rows) + 1)
        split = max(0, sum(any(turn[i] for i in r) for r in rows) - 1)
        cost = math.log(max(areas) / min(areas)) ** 2 + math.log(width / total / SHEET_RATIO) ** 2 + 0.5 * split \
            + 0.05 * len(rows)
        if best is None or cost < best[0]:
            best = (cost, rows, heights)
    assert best is not None
    return best[1], best[2]


def compose_sheet(images: dict[str, str], kind: str, out: str, width: int, height: int) -> dict[str, Any]:
    """Charakterblatt aus Einzelbildern (seit 1.9.0, cast.compose_sheet), auf hellgrauem Grund. Seit 1.10.0 alle Bilder etwa
    gleich groß in Zeilen (Nutzer 23.12.2026: die Ansichten „genau so gross … wie das gesicht oder nur gering kleiner, damit
    die details besser zu sehen sind“); bis dahin nahm die Nahaufnahme die halbe Fläche ein, und jede Ansicht war 230 px
    breit. width und height sind Obergrenzen, das Blatt wird so groß wie sein Inhalt."""
    from PIL import Image

    order = [r for r in SHEET_ORDER.get(kind, ["main"]) if r in images]
    if "main" not in images and not (kind == "person" and "closeup" in images):
        raise SystemExit("Hauptbild fehlt")
    pics = []
    for role in order:
        img = Image.open(images[role]).convert("RGB")
        pics.append(_figure_only(img) if kind == "person" and role in SHEET_TURN else img)
    rows, heights = _sheet_rows([p.width / p.height for p in pics], width, [r in SHEET_TURN for r in order])
    grow = max(h / pics[i].height for r, h in zip(rows, heights) for i in r)
    scale = min(1.0, SHEET_GROW / grow, (height - SHEET_PAD * (len(rows) + 1)) / sum(heights))
    sizes = [[(max(1, round(pics[i].width / pics[i].height * h * scale)), max(1, round(h * scale))) for i in r]
             for r, h in zip(rows, heights)]
    full_w = max(sum(w for w, _ in s) + SHEET_PAD * (len(s) + 1) for s in sizes)
    full_h = sum(s[0][1] for s in sizes) + SHEET_PAD * (len(sizes) + 1)
    sheet = Image.new("RGB", (full_w, full_h), (214, 214, 214))
    y = SHEET_PAD
    for r, s in zip(rows, sizes):
        x = (full_w - sum(w for w, _ in s) - SHEET_PAD * (len(s) - 1)) // 2
        for i, (w, h) in zip(r, s):
            sheet.paste(pics[i].resize((w, h), Image.LANCZOS), (x, y))
            x += w + SHEET_PAD
        y += s[0][1] + SHEET_PAD
    sheet.save(out)
    return {"roles": order, "width": full_w, "height": full_h}


TRANSFORM_CHUNK = 24  # Bilder je Block beim Rückwärtslesen (1080p RGB: rund 150 MB auf der Platte)


def transform(src: str, out: str, reverse: bool, mirror: bool, crf: float, master: bool) -> dict[str, Any]:
    """Rückwärts und/oder waagerecht gespiegelt (seit 1.9.0, Studio-Clips „Rückwärts“/„Spiegeln“; Anlass: Music Clip,
    Laster fuhr rückwärts, Flamme lief rückwärts). Ganzes Medium, damit In/Out des Clips gespiegelt weiterpassen.
    Rückwärts liest das Video einmal vorwärts in Blöcke von TRANSFORM_CHUNK Bildern (numpy auf der Platte neben dem
    Ziel) und schreibt sie von hinten; so bleibt der Speicherbedarf auch bei langen Clips klein. Ton wird mit
    umgedreht. master=True schreibt einen verlustfreien Master (FFV1/MKV wie comfy_nodes/nvai_video.py), sonst MP4
    (H.264 mit crf, AAC) wie SaveVideo."""
    import shutil
    import tempfile

    meta = info(src)
    fps = Fraction(meta["fps"]).limit_denominator(1001)
    width, height = meta["width"], meta["height"]
    rate, wave = 0, None
    if meta["audio"]:
        with av.open(src) as c:
            rate = c.streams.audio[0].codec_context.sample_rate or 48000
        wave = _audio_all(src, rate)
        if wave is not None and reverse:
            wave = np.ascontiguousarray(wave[:, ::-1])
    if wave is None:
        rate = 0

    def frames_forward():
        with av.open(src) as c:
            for frame in up.frames(c):
                if frame.width != width or frame.height != height:
                    frame = frame.reformat(width=width, height=height)
                yield frame.to_ndarray(format="rgb24")

    def frames_out():
        if not reverse:
            yield from frames_forward()
            return
        tmp = Path(tempfile.mkdtemp(prefix="nvai_rev_", dir=str(Path(out).parent)))
        try:
            chunks, block = [], []
            for rgb in frames_forward():
                block.append(rgb)
                if len(block) == TRANSFORM_CHUNK:
                    chunks.append(tmp / f"{len(chunks):05d}.npy")
                    np.save(chunks[-1], np.stack(block))
                    block = []
            if block:
                chunks.append(tmp / f"{len(chunks):05d}.npy")
                np.save(chunks[-1], np.stack(block))
            for path in reversed(chunks):
                for rgb in np.load(path)[::-1]:
                    yield rgb
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    count = 0
    if master:
        sys.path.insert(0, str(Path(__file__).resolve().parent / "comfy_nodes"))
        import nvai_video

        with nvai_video.MasterWriter(out, width, height, fps, rate, 2 if wave is not None else 0) as writer:
            for rgb in frames_out():
                writer.add_frame(rgb[:, ::-1] if mirror else rgb)
                count += 1
            if wave is not None:
                for i in range(0, wave.shape[1], 4096):
                    writer.add_audio(np.ascontiguousarray(wave[:, i:i + 4096]))
    else:
        with av.open(out, "w", options={"movflags": "+faststart"}) as dst:
            vs = dst.add_stream("libx264", rate=fps)
            vs.width, vs.height, vs.pix_fmt = width, height, "yuv420p"
            vs.options = {"crf": f"{crf:g}", "preset": "medium"}
            yuv = vc.Yuv709(vs)
            ast = dst.add_stream("aac", rate=rate, layout="stereo") if wave is not None else None
            for rgb in frames_out():
                vf = yuv(av.VideoFrame.from_ndarray(np.ascontiguousarray(rgb[:, ::-1] if mirror else rgb), format="rgb24"))
                vf.pts, vf.time_base = count, 1 / fps
                count += 1
                for p in vs.encode(vf):
                    dst.mux(p)
            for p in vs.encode(None):
                dst.mux(p)
            if ast is not None:
                for i in range(0, wave.shape[1], 1024):
                    af = av.AudioFrame.from_ndarray(np.ascontiguousarray(wave[:, i:i + 1024]), format="fltp",
                                                    layout="stereo")
                    af.sample_rate, af.pts, af.time_base = rate, i, Fraction(1, rate)
                    for p in ast.encode(af):
                        dst.mux(p)
                for p in ast.encode(None):
                    dst.mux(p)
    if not count:
        raise SystemExit("Video ohne Bild")
    return {"frames": count, "fps": float(fps), "seconds": round(count / float(fps), 3), "width": width,
            "height": height, "audio": wave is not None, "reverse": reverse, "mirror": mirror}


def main(argv: list[str]) -> None:
    cmd = argv[0] if argv else ""
    if cmd == "info" and len(argv) == 2:
        result = info(argv[1])
    elif cmd == "probe" and len(argv) == 2:
        result = probe(argv[1])
    elif cmd == "last-frame" and len(argv) == 3:
        result = last_frame(argv[1], argv[2])
    elif cmd == "frame-at" and len(argv) == 4:
        result = frame_at(argv[1], argv[2], float(argv[3]))
    elif cmd == "concat" and len(argv) in (5, 6):
        result = concat(argv[1], argv[2], argv[3], float(argv[4]), int(argv[5]) if len(argv) == 6 else 1)
    elif cmd == "preview" and len(argv) == 3:
        result = preview(argv[1], argv[2])
    elif cmd == "concat-master" and len(argv) in (4, 5):
        result = concat_master(argv[1], argv[2], argv[3], int(argv[4]) if len(argv) == 5 else 1)
    elif cmd == "last-frames" and len(argv) == 4:
        result = last_frames(argv[1], argv[2], int(argv[3]))
    elif cmd == "concat-xfade" and len(argv) == 6:
        result = concat_xfade(argv[1], argv[2], argv[3], float(argv[4]), int(argv[5]))
    elif cmd == "concat-xfade-master" and len(argv) == 5:
        result = concat_xfade_master(argv[1], argv[2], argv[3], int(argv[4]))
    elif cmd == "pad-audio" and len(argv) in (4, 5):
        result = pad_audio(argv[1], argv[2], float(argv[3]), float(argv[4]) if len(argv) == 5 else 0.0)
    elif cmd == "fit-image" and len(argv) == 6:
        result = fit_image(argv[1], argv[2], int(argv[3]), int(argv[4]), argv[5])
    elif cmd == "outpaint-image" and len(argv) == 11:
        result = outpaint_image(argv[1], argv[2], argv[3], int(argv[4]), int(argv[5]), int(argv[6]), int(argv[7]),
                                int(argv[8]), int(argv[9]), int(argv[10]))
    elif cmd == "to-wav" and len(argv) == 4:
        result = to_wav(argv[1], argv[2], float(argv[3]))
    elif cmd == "look" and len(argv) == 5:
        result = look(argv[1], argv[2], int(argv[3]), int(argv[4]))
    elif cmd == "finish-video" and len(argv) in (4, 6):
        result = finish_video(argv[1], argv[2], float(argv[3]), *(float(v) for v in argv[4:6]))
    elif cmd == "finish-tela" and len(argv) in (8, 9):
        result = finish_tela(argv[1], argv[2], argv[3], *(float(v) for v in argv[4:9]))
    elif cmd == "finish-audio" and len(argv) == 4:
        result = finish_audio(argv[1], argv[2], float(argv[3]))
    elif cmd == "portrait" and len(argv) == 4:
        result = portrait(argv[1], argv[2], int(argv[3]))
    elif cmd == "rgb-video" and len(argv) == 9:
        result = rgb_video(argv[1], int(argv[2]), int(argv[3]), float(argv[4]), argv[5], argv[6], argv[7],
                           float(argv[8]))
    elif cmd == "retime" and len(argv) == 4:
        result = retime(argv[1], argv[2], float(argv[3]))
    elif cmd == "seam" and len(argv) in (4, 5):
        result = seam(argv[1], argv[2], int(argv[3]), argv[4] if len(argv) == 5 else None)
    elif cmd == "fonts" and len(argv) == 1:
        result = fonts()
    elif cmd == "compose-sheet" and len(argv) == 6:
        result = compose_sheet(json.loads(argv[1]), argv[2], argv[3], int(argv[4]), int(argv[5]))
    elif cmd == "transform" and len(argv) == 7:
        result = transform(argv[1], argv[2], argv[3] == "1", argv[4] == "1", float(argv[5]), argv[6] == "master")
    else:
        raise SystemExit(__doc__)
    print(json.dumps(result))


if __name__ == "__main__":
    main(sys.argv[1:])
