"""Verlustfreie Kopie (FFV1 in MKV) als ProRes 422 HQ mit Ton: prores.py <Quelle> <Ziel.mov>. Läuft im Python von ComfyUI (PyAV)."""
import sys

import av

src, dst = sys.argv[1:3]
with av.open(src) as a, av.open(dst, "w") as b:
    v = a.streams.video[0]
    v.thread_type = "AUTO"
    out = b.add_stream("prores_ks", rate=v.average_rate)
    out.width, out.height, out.pix_fmt, out.time_base = v.width, v.height, "yuv422p10le", v.time_base
    out.options = {"profile": "3", "vendor": "apl0"}
    out.codec_context.thread_type = "AUTO"
    ctx = out.codec_context
    ctx.color_primaries, ctx.color_trc, ctx.colorspace, ctx.color_range = 1, 1, 1, 1  # BT.709, wie die Vorschau im MP4
    snd = a.streams.audio[0] if a.streams.audio else None
    pcm = b.add_stream("pcm_s24le", rate=snd.rate, layout=snd.layout.name) if snd is not None else None
    for packet in a.demux([s for s in (v, snd) if s is not None]):
        for frame in packet.decode():
            if packet.stream is v:
                frame = frame.reformat(format="yuv422p10le", dst_colorspace="ITU709", dst_color_range="MPEG")
                b.mux(out.encode(frame))
            else:
                b.mux(pcm.encode(frame))
    b.mux(out.encode(None))
    if pcm is not None:
        b.mux(pcm.encode(None))
