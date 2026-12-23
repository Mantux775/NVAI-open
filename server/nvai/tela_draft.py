"""Erster Durchgang von „Bestes Bild“ als Entwurf (seit 1.10.0): Vorschau und Latent aus einem Lauf.

Das Programm tela schreibt je Lauf entweder ein Video oder das Latent. Ein Entwurf (drafts.py) braucht beides: das Video zum
Ansehen und das Latent, aus dem „⇧ Final“ weiterrechnet. Die Bibliothek tela.dll gibt beides zurück. Dieses Skript ruft sie
mit denselben Angaben auf wie das Programm und meldet Schritte und Zeiten so, wie tela._run sie liest.

Läuft in ComfyUIs Python (PyAV, numpy), nie im Server:

    python -I tela_draft.py <tela.dll> <vorschau.mkv> render --checkpoint … -o <latent.safetensors>
"""
from __future__ import annotations

import ctypes as C
import json
import os
import struct
import sys
import time
from fractions import Fraction
from pathlib import Path

ABI = 5  # engine.h, TELA_ABI_VERSION
SAMPLE_START, BLOCK, STEP_X0, DECODE_START = 2, 3, 4, 5
# Was das Programm selbst auswertet (render.cpp, parse_args); alles andere geht als „schlüssel=wert“ an die Engine
_OWN = {"prompt", "prompt-neg", "size", "frames", "seed", "cfg", "crf", "pix-fmt", "metadata"}
# decode=off gäbe nur das Latent zurück, die Fortschrittsbilder braucht hier niemand
_DROP = {"decode", "preview"}


class Inputs(C.Structure):
    _fields_ = [
        ("guide", C.c_void_p), ("guide_frames", C.c_int), ("guide_width", C.c_int), ("guide_height", C.c_int),
        ("guide_fps", C.c_float), ("sheet", C.c_void_p), ("sheet_width", C.c_int), ("sheet_height", C.c_int),
        ("prompt", C.c_char_p), ("audio", C.c_void_p), ("audio_samples", C.c_int), ("audio_rate", C.c_int),
        ("audio_channels", C.c_int), ("width", C.c_int), ("height", C.c_int), ("frames", C.c_int), ("seed", C.c_uint64),
        ("request", C.c_char_p), ("sheets", C.c_void_p), ("sheet_count", C.c_int), ("prompt_neg", C.c_char_p),
        ("cfg_scale", C.c_float), ("guides", C.c_void_p), ("guide_count", C.c_int), ("audio_refs", C.c_void_p),
        ("audio_ref_count", C.c_int)]


class Outputs(C.Structure):
    _fields_ = [
        ("frames", C.POINTER(C.c_uint8)), ("frame_count", C.c_int), ("width", C.c_int), ("height", C.c_int),
        ("audio", C.POINTER(C.c_float)), ("audio_samples", C.c_int), ("audio_rate", C.c_int),
        ("latent", C.POINTER(C.c_float)), ("latent_floats", C.c_size_t), ("is_cache_hit", C.c_int),
        ("encode_ms", C.c_double), ("pack_ms", C.c_double), ("sample_ms", C.c_double), ("decode_ms", C.c_double),
        ("restore_ms", C.c_double), ("step_ms", C.POINTER(C.c_double)), ("steps", C.c_int), ("peak_bytes", C.c_size_t)]


class OutputSpec(C.Structure):
    _fields_ = [("fps", C.c_float), ("latent_c", C.c_int), ("latent_t", C.c_int), ("latent_h", C.c_int),
                ("latent_w", C.c_int), ("family", C.c_char_p)]


class Event(C.Structure):
    _fields_ = [
        ("stage", C.c_int), ("step", C.c_int), ("steps", C.c_int), ("block", C.c_int), ("blocks", C.c_int),
        ("frames", C.c_int), ("width", C.c_int), ("height", C.c_int), ("video_t", C.c_int), ("video_h", C.c_int),
        ("video_w", C.c_int), ("packed_rows", C.c_int), ("resident_blocks", C.c_int), ("total_blocks", C.c_int),
        ("is_spark", C.c_int), ("spark_topk", C.c_float), ("cc", C.c_int), ("gpu_name", C.c_char_p), ("quant", C.c_char_p),
        ("vram_budget", C.c_size_t), ("stream_bytes", C.c_size_t), ("stage_ms", C.c_double), ("encode_ms", C.c_double),
        ("dit_ms", C.c_double), ("decode_ms", C.c_double), ("denoised", C.c_void_p), ("is_device", C.c_int),
        ("cuda_stream", C.c_void_p), ("label", C.c_char_p), ("decoded_rgb", C.c_void_p), ("decoded_w", C.c_int),
        ("decoded_h", C.c_int), ("latent_channels", C.c_int), ("step_tflops", C.c_double)]


PROGRESS = C.CFUNCTYPE(None, C.c_void_p, C.POINTER(Event))


def split_args(argv: list[str]) -> tuple[dict[str, str], list[str], str]:
    """Die Befehlszeile des Programms in eigene Angaben, Engine-Optionen und den Pfad des Latents teilen."""
    own: dict[str, str] = {}
    options: list[str] = []
    latent = ""
    i = 0
    while i < len(argv):
        key, eq, value = argv[i].partition("=")
        i += 1
        if not key.startswith("-"):
            raise SystemExit(f"unexpected argument {key}")
        if not eq:
            if i >= len(argv):
                raise SystemExit(f"{key} needs a value")
            value = argv[i]
            i += 1
        name = key.lstrip("-").lower().replace("_", "-")
        if name == "o":
            latent = value
        elif name in _OWN:
            own[name] = value
        elif name in ("ref", "input", "guide", "sheet"):
            raise SystemExit("references are not part of a draft")
        elif name not in _DROP:
            options.append(f"{name}={value}")
    return own, options + ["one-shot=on"], latent


def tokenizer(dll: str) -> list[str]:
    """Der Tokenizer aus dem Paket von tela. Die Bibliothek sucht ihn neben dem laufenden Programm; das ist hier Python."""
    folder = Path(dll).resolve().parent.parent / "assets" / "qwen2-tokenizer"
    return [f"tokenizer={folder}"] if folder.is_dir() else []


def text(value: str | None) -> bytes | None:
    if value is None:
        return None
    return (Path(value[1:]).read_text(encoding="utf-8") if value.startswith("@") else value).encode("utf-8")


def load(path: str) -> C.CDLL:
    if hasattr(os, "add_dll_directory"):
        os.add_dll_directory(str(Path(path).resolve().parent))
    lib = C.CDLL(str(Path(path).resolve()))
    for name in ("tela_inputs_bytes", "tela_outputs_bytes", "tela_progress_event_bytes", "tela_output_spec_bytes"):
        getattr(lib, name).restype = C.c_size_t
    lib.tela_abi_version.restype = C.c_uint32
    found = {"abi": lib.tela_abi_version(), "inputs": lib.tela_inputs_bytes(), "outputs": lib.tela_outputs_bytes(),
             "event": lib.tela_progress_event_bytes(), "spec": lib.tela_output_spec_bytes()}
    want = {"abi": ABI, "inputs": C.sizeof(Inputs), "outputs": C.sizeof(Outputs), "event": C.sizeof(Event),
            "spec": C.sizeof(OutputSpec)}
    if found != want:
        raise SystemExit(f"this tela library does not fit: {found} instead of {want}")
    lib.tela_open_ex.argtypes = [C.POINTER(C.c_char_p), C.c_int, PROGRESS, C.c_void_p]
    lib.tela_open_ex.restype = C.c_void_p
    lib.tela_set_progress.argtypes = [C.c_void_p, PROGRESS, C.c_void_p]
    lib.tela_set_progress.restype = None
    lib.tela_render.argtypes = [C.c_void_p, C.POINTER(Inputs), C.POINTER(Outputs)]
    lib.tela_render.restype = C.c_int
    lib.tela_error.argtypes = [C.c_void_p]
    lib.tela_error.restype = C.c_char_p
    lib.tela_close.argtypes = [C.c_void_p]
    lib.tela_close.restype = None
    lib.tela_get_output_spec.argtypes = [C.c_void_p, C.POINTER(OutputSpec)]
    lib.tela_get_output_spec.restype = C.c_int
    lib.tela_get_audio_latent.argtypes = [C.c_void_p, C.POINTER(C.POINTER(C.c_float)), C.POINTER(C.c_size_t),
                                          C.POINTER(C.c_int * 4), C.POINTER(C.c_int)]
    lib.tela_get_audio_latent.restype = C.c_int
    return lib


def write_latent(dst: Path, family: bytes | None, tensors: list[tuple[str, list[int], object]]) -> None:
    """Wie das Programm (render.cpp, write_latent_output): safetensors, Format tela_av_latent_v1. Erst neben das Ziel, damit
    ein Abbruch keine halbe Datei hinterlässt."""
    header: dict[str, object] = {"__metadata__": {"format": "tela_av_latent_v1", **(
        {"family": family.decode("utf-8", "replace")} if family else {})}}
    at = 0
    for name, shape, data in tensors:
        header[name] = {"dtype": "F32", "shape": shape, "data_offsets": [at, at + data.nbytes]}
        at += data.nbytes
    head = json.dumps(header, separators=(",", ":")).encode("utf-8")
    head += b" " * (-len(head) % 8)
    tmp = dst.with_name(dst.name + ".part")
    with tmp.open("wb") as f:
        f.write(struct.pack("<Q", len(head)))
        f.write(head)
        for _, _, data in tensors:
            f.write(memoryview(data).cast("B"))
    tmp.replace(dst)


def write_video(dst: str, frames, fps: float, audio, rate: int) -> None:
    """Verlustfrei (FFV1 in RGB, Ton als Float-PCM); das MP4 mit Farbangaben und Lautheit macht daraus finish-tela."""
    import av
    import numpy as np
    n, h, w, _ = frames.shape
    speed = Fraction(fps).limit_denominator(1001)
    with av.open(dst, "w") as out:
        vs = out.add_stream("ffv1", rate=speed)
        vs.width, vs.height, vs.pix_fmt = w, h, "bgr0"
        vs.options = {"level": "3", "slices": "16", "g": "1"}
        vs.thread_type = "AUTO"
        ast = out.add_stream("pcm_f32le", rate=rate, layout="stereo") if audio is not None else None
        for i in range(n):
            frame = av.VideoFrame.from_ndarray(frames[i], format="rgb24")
            frame.pts, frame.time_base = i, 1 / speed
            for packet in vs.encode(frame):
                out.mux(packet)
        for packet in vs.encode(None):
            out.mux(packet)
        if ast is not None:
            for start in range(0, audio.shape[0], 4096):
                part = np.ascontiguousarray(audio[start:start + 4096].reshape(1, -1))
                af = av.AudioFrame.from_ndarray(part, format="flt", layout="stereo")
                af.sample_rate, af.pts, af.time_base = rate, start, Fraction(1, rate)
                for packet in ast.encode(af):
                    out.mux(packet)
            for packet in ast.encode(None):
                out.mux(packet)


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    import numpy as np
    dll, video, command, *rest = argv
    if command != "render":
        raise SystemExit("only render")
    own, options, latent = split_args(rest)
    if not any(o.startswith("tokenizer=") for o in options):
        options += tokenizer(dll)
    width, height = (int(x) for x in own["size"].lower().split("x"))
    lib = load(dll)
    t0 = time.monotonic()
    last = {"step": 0, "resident": ""}

    def progress(_ctx: object, event: object) -> None:
        try:
            e = event.contents
            if e.stage in (SAMPLE_START, BLOCK, STEP_X0) and e.steps > 0:
                step = min(e.steps, e.step + 1)
                if step != last["step"]:
                    last["step"] = step
                    print(f"step {step}/{e.steps}")
                if e.total_blocks > 0 and not last["resident"]:
                    last["resident"] = f"{e.resident_blocks}/{e.total_blocks}"
                    print(f"resident={last['resident']}")
            elif e.stage == DECODE_START:
                print("decoding")
        except Exception:  # noqa: BLE001 - eine Anzeige darf den Lauf nie beenden
            pass

    hook = PROGRESS(progress)
    pairs = (C.c_char_p * len(options))(*[o.encode("utf-8") for o in options])
    engine = lib.tela_open_ex(pairs, len(options), hook, None)
    if not engine:
        print((lib.tela_error(None) or b"tela could not open the model").decode("utf-8", "replace"))
        return 1
    try:
        lib.tela_set_progress(engine, hook, None)
        spec = OutputSpec()
        inputs = Inputs(prompt=text(own.get("prompt")) or b"", prompt_neg=text(own.get("prompt-neg")), width=width,
                        height=height, frames=int(own["frames"]), seed=int(own["seed"]) & 0xFFFFFFFFFFFFFFFF,
                        cfg_scale=float(own.get("cfg") or 0.0))
        out = Outputs()
        if lib.tela_render(engine, C.byref(inputs), C.byref(out)):
            print((lib.tela_error(engine) or b"tela could not render").decode("utf-8", "replace"))
            return 1
        lib.tela_get_output_spec(engine, C.byref(spec))
        shape = [spec.latent_c, spec.latent_t, spec.latent_h, spec.latent_w]
        if not out.latent or int(np.prod(shape)) != out.latent_floats:
            print(f"tela returned no latent ({shape}, {out.latent_floats} values)")
            return 1
        if not out.frames or out.frame_count <= 0:
            print("tela returned no frames")
            return 1
        tensors: list[tuple[str, list[int], object]] = [
            ("video", shape, np.ctypeslib.as_array(out.latent, shape=(out.latent_floats,)))]
        data, floats, dims, ndim = C.POINTER(C.c_float)(), C.c_size_t(), (C.c_int * 4)(), C.c_int()
        if lib.tela_get_audio_latent(engine, C.byref(data), C.byref(floats), C.byref(dims), C.byref(ndim)) == 0 \
                and data and floats.value and ndim.value > 0:
            tensors.append(("audio", list(dims[:ndim.value]), np.ctypeslib.as_array(data, shape=(floats.value,))))
        write_latent(Path(latent), spec.family, tensors)
        frames = np.ctypeslib.as_array(out.frames, shape=(out.frame_count, out.height, out.width, 3))
        audio = np.ctypeslib.as_array(out.audio, shape=(out.audio_samples, 2)) if out.audio and out.audio_samples else None
        write_video(video, frames, spec.fps or 24.0, audio, out.audio_rate or 48000)
        print(f"render {time.monotonic() - t0:.1f} s (DiT {out.sample_ms / 1000:.1f} · encode {out.encode_ms / 1000:.1f} · "
              f"decode {out.decode_ms / 1000:.1f}) {out.width}x{out.height} {out.frame_count} frames")
        return 0
    finally:
        lib.tela_set_progress(engine, PROGRESS(), None)
        lib.tela_close(engine)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
