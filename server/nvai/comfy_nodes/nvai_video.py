"""NVAI-opens eigene ComfyUI-Knoten fuer Video. NVAI-open kopiert diese Datei beim Start von ComfyUI nach
custom_nodes/ (comfy._install_nodes); ComfyUI laedt sie wie jede andere Erweiterung. video_tools.py und
studio_render.py nutzen MasterWriter auch direkt (ComfyUI-venv, PyAV).

NVAISaveMaster: speichert die Bilder eines erzeugten Videos zusaetzlich verlustfrei, als FFV1 in MKV (8 Bit RGB,
jedes Bild ein Schluesselbild) mit dem Ton als 32-Bit-Float-PCM. Das MP4 von SaveVideo (H.264, Farbe 4:2:0) bleibt
fuer Vorschau, Browser und Unity; das Studio schneidet und exportiert aus dem Master, und das Startbild eines
Anschlusses kommt daraus, damit sich Kompressionsfehler nicht von Clip zu Clip fortpflanzen (Nutzer 26.10.2026:
„dass die ki erstellten videos unkomprimiert sind, wegen dem qualitaets verlust“). Pixelgleich mit dem, was das
Modell ausgibt, nach der Rundung auf 8 Bit, die jedes Video braucht; gemessen: Rundreise bild- und probengleich,
1080p mit 76 Bildern/s geschrieben.
"""
from __future__ import annotations

import asyncio
import collections
import json
import math
import os
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction

import av
import numpy as np

try:  # ComfyUI stellt beides bereit; MasterWriter geht auch ohne
    import folder_paths
    import torch
except ImportError:  # pragma: no cover
    folder_paths = None
    torch = None

WORKERS = 4  # Farbumrechnung nebeneinander; mehr bringt nichts, dann wartet alles auf den Kodierer
MASTER_OPTIONS = {"level": "3", "slices": "16", "slicecrc": "1", "g": "1"}
AUDIO_CHUNK = 4096


def frame_bytes(frame) -> np.ndarray:
    """Ein Bild (H, W, 3) als uint8, gerundet statt abgeschnitten."""
    if torch is not None and isinstance(frame, torch.Tensor):
        return (frame.float() * 255.0).round().clamp(0, 255).to(torch.uint8).cpu().numpy()
    arr = np.asarray(frame)
    if arr.dtype == np.uint8:
        return arr
    return np.clip(np.round(arr.astype(np.float32) * 255.0), 0, 255).astype(np.uint8)


def _bgr0(rgb: np.ndarray):
    """RGB nach BGR0, bytegleich mit swscale, aber auf mehreren Kernen (3,8 statt 7,6 ms je Bild in 1080p)"""
    if torch is None:
        return av.VideoFrame.from_ndarray(np.ascontiguousarray(rgb), format="rgb24").reformat(format="bgr0")
    h, w = rgb.shape[:2]
    frame = av.VideoFrame(w, h, "bgr0")
    plane = frame.planes[0]
    out = np.zeros((h, plane.line_size), dtype=np.uint8)
    pixels = torch.from_numpy(out)[:, :w * 4].reshape(h, w, 4)
    pixels[..., :3] = torch.from_numpy(np.ascontiguousarray(rgb)).flip(-1)
    pixels[..., 3] = 255
    plane.update(out)
    return frame


def in_order(work, count: int):
    """work(0), work(1), … auf mehreren Kernen gerechnet, der Reihe nach ausgegeben, höchstens zwei je Kern im Voraus"""
    with ThreadPoolExecutor(WORKERS) as pool:
        waiting: collections.deque = collections.deque()
        for i in range(count):
            waiting.append(pool.submit(work, i))
            if len(waiting) >= 2 * WORKERS:
                yield waiting.popleft().result()
        while waiting:
            yield waiting.popleft().result()


class MasterWriter:
    """Schreibt einen Master Bild fuer Bild und Ton blockweise, ohne das ganze Video im Speicher zu halten."""

    def __init__(self, path: str, width: int, height: int, fps: float | Fraction, sample_rate: int = 0,
                 channels: int = 0):
        self.rate = Fraction(fps).limit_denominator(1001)
        self.out = av.open(path, "w", format="matroska")
        self.video = self.out.add_stream("ffv1", rate=self.rate)
        self.video.width, self.video.height, self.video.pix_fmt = width, height, "bgr0"
        self.video.options = dict(MASTER_OPTIONS)
        self.video.thread_type = "SLICE"
        self.sound = None
        if sample_rate and channels:
            layout = {1: "mono", 2: "stereo"}.get(channels, "stereo")
            self.sound = self.out.add_stream("pcm_f32le", rate=sample_rate, layout=layout)
        self.frames = 0
        self.samples = 0

    def add_frame(self, rgb: np.ndarray) -> None:
        self.add_ready(_bgr0(rgb))

    def add_ready(self, frame) -> None:
        frame.pts = self.frames
        frame.time_base = 1 / self.rate
        self.out.mux(self.video.encode(frame))
        self.frames += 1

    def add_audio(self, wave: np.ndarray) -> None:
        """wave: [Kanaele, Proben] float32."""
        if self.sound is None:
            return
        channels = self.sound.layout.nb_channels
        if wave.shape[0] != channels:  # Mono auf Stereo und umgekehrt
            wave = np.repeat(wave[:1], channels, axis=0) if wave.shape[0] == 1 else wave[:channels]
        for start in range(0, wave.shape[1], AUDIO_CHUNK):
            part = wave[:, start:start + AUDIO_CHUNK]
            frame = av.AudioFrame.from_ndarray(np.ascontiguousarray(part.T.reshape(1, -1), dtype=np.float32),
                                               format="flt", layout=self.sound.layout.name)
            frame.sample_rate = self.sound.rate
            frame.pts = self.samples
            frame.time_base = Fraction(1, self.sound.rate)
            self.out.mux(self.sound.encode(frame))
            self.samples += part.shape[1]

    def close(self) -> None:
        self.out.mux(self.video.encode(None))
        if self.sound is not None:
            self.out.mux(self.sound.encode(None))
        self.out.close()

    def __enter__(self) -> "MasterWriter":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def write_master(path: str, frames, fps: float, audio: dict | None = None) -> dict:
    """frames ([N, H, W, 3], 0..1 oder uint8), fps und optional audio ({"waveform": [B, C, S], "sample_rate": int})
    als MKV. Der Ton wird wie bei ComfyUIs SaveVideo auf die Laenge des Bildes gekuerzt."""
    n, h, w = int(frames.shape[0]), int(frames.shape[1]), int(frames.shape[2])
    wave, sr = None, 0
    if audio is not None:
        sr = int(audio["sample_rate"])
        wave = audio["waveform"][0]
        wave = wave.float().cpu().numpy() if torch is not None and isinstance(wave, torch.Tensor) else np.asarray(wave)
        wave = wave[:, :math.ceil(sr / float(Fraction(fps).limit_denominator(1001)) * n)].astype(np.float32)
    with MasterWriter(path, w, h, fps, sr, wave.shape[0] if wave is not None else 0) as writer:
        for frame in in_order(lambda i: _bgr0(frame_bytes(frames[i])), n):
            writer.add_ready(frame)
        if wave is not None:
            writer.add_audio(wave)
    return {"frames": n, "bytes": os.path.getsize(path)}


_WRITING = ThreadPoolExecutor(max_workers=4, thread_name_prefix="nvai-save")


async def _write(work, path: str, later: bool, *args) -> dict:
    """work(Datei, *args) neben der Schleife von ComfyUI ausführen. later (seit 1.16.0): sofort weitermachen und im Hintergrund
    schreiben, damit der nächste Clip schon rechnet. Unter ihrem Namen steht die Datei erst, wenn sie fertig ist; ging es schief,
    liegt daneben <Datei>.error mit dem Grund. NVAI-open wartet auf eines von beiden (comfy._written)."""
    if not later:
        await asyncio.to_thread(work, path, *args)
        return {}
    base, ext = os.path.splitext(path)
    part = f"{base}part{ext}"

    def run():
        try:
            work(part, *args)
            os.replace(part, path)
        except BaseException as exc:  # noqa: BLE001 - der Grund gehört in den Auftrag, hier läuft niemand mehr, der ihn meldet
            with open(path + ".error", "w", encoding="utf-8") as f:
                f.write(f"{type(exc).__name__}: {exc}")
    _WRITING.submit(run)
    return {"later": True}


class NVAISaveMaster:
    """Verlustfreier Master neben dem MP4 (siehe Moduldoku)."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "images": ("IMAGE",),
                "fps": ("FLOAT", {"default": 24.0, "min": 1.0, "max": 120.0, "step": 0.001}),
                "filename_prefix": ("STRING", {"default": "nvai_master"}),
            },
            "optional": {"audio": ("AUDIO",), "later": ("BOOLEAN", {"default": False})},
        }

    RETURN_TYPES = ()
    OUTPUT_NODE = True
    FUNCTION = "save"
    CATEGORY = "video/NVAI-open"
    DESCRIPTION = "Speichert das Video zusaetzlich verlustfrei (FFV1/MKV, Ton als Float-PCM) fuer Schnitt und Export."

    async def save(self, images, fps, filename_prefix, audio=None, later=False):
        h, w = int(images.shape[1]), int(images.shape[2])
        folder, name, counter, subfolder, _ = folder_paths.get_save_image_path(
            filename_prefix, folder_paths.get_output_directory(), w, h)
        file = f"{name}_{counter:05}_.mkv"
        # ComfyUI schreibt währenddessen das MP4: Beides zusammen dauert so lange wie das Längere (1080p, 5 s: rund 5 statt 10 s)
        note = await _write(write_master, os.path.join(folder, file), later, images, fps, audio)
        # Eigener Schluessel: NVAI-open haengt den Master an das MP4-Asset, statt ein zweites anzulegen
        return {"ui": {"nvai_master": [{"filename": file, "subfolder": subfolder, "type": "output", **note}]}}


def write_mp4(path: str, video, crf: float | None, metadata: dict | None) -> None:
    """Wie VideoFromComponents.save_to in ComfyUI 0.50 (H.264, 8 Bit, 4:2:0, BT.709, AAC), Bild für Bild gleich; nur rechnen
    mehrere Kerne die Farben um (1080p, 121 Bilder: 2,3 statt 4,6 s). Alles andere schreibt ComfyUI selbst."""
    from comfy_api.latest import Types
    from comfy_api.latest._input_impl import video_types as own
    mp4, h264 = Types.VideoContainer.MP4, Types.VideoCodec.H264
    parts = video.get_components() if isinstance(video, own.VideoFromComponents) else None
    if (parts is None or parts.alpha is not None or parts.images.shape[-1] != 3 or video.get_bit_depth() != 8
            or video.get_color_space() != "sRGB" or video.get_chroma_subsampling() not in (None, "420")):
        video.save_to(path, format=mp4, codec=h264, metadata=metadata, crf=crf)
        return
    images, audio, rate = parts.images, parts.audio, Fraction(round(parts.frame_rate * 1000), 1000)

    def convert(i: int):
        rgb = (images[i] * 255).clamp(0, 255).byte().cpu().numpy()
        frame = av.VideoFrame.from_ndarray(rgb, format="rgb24").reformat(format="yuv420p", dst_colorspace=own.BT709_NCL)
        own.set_video_color_properties(frame, "sRGB")
        return frame
    options, _, codec = own.video_output_config(path, mp4, h264)
    with av.open(path, **options) as out:
        for key, value in (metadata or {}).items():
            out.metadata[key] = json.dumps(value)
        stream = out.add_stream(own.VIDEO_ENCODERS[codec], rate=rate)
        stream.width, stream.height, stream.pix_fmt = int(images.shape[2]), int(images.shape[1]), "yuv420p"
        stream.options = own.video_encoder_options(codec, crf, None, "yuv420p")
        own.set_video_color_properties(stream.codec_context, "sRGB")
        sound = None
        if audio:
            hz = int(audio["sample_rate"])
            wave = audio["waveform"][0, :, :math.ceil(hz / rate * images.shape[0])]
            layout = {1: "mono", 2: "stereo", 6: "5.1"}.get(wave.shape[0], "stereo")
            sound = out.add_stream("aac", rate=hz, layout=layout)
        for frame in in_order(convert, int(images.shape[0])):
            out.mux(stream.encode(frame))
        out.mux(stream.encode(None))
        if sound is not None:
            block = av.AudioFrame.from_ndarray(wave.float().cpu().contiguous().numpy(), format="fltp", layout=layout)
            block.sample_rate, block.pts = hz, 0
            out.mux(sound.encode(block))
            out.mux(sound.encode(None))


class NVAISaveVideo:
    """ComfyUIs SaveVideo für MP4 mit H.264, schneller (write_mp4). comfy.quick_save setzt ihn kurz vor dem Senden ein; die
    Graphen selbst nennen weiter SaveVideo."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"video": ("VIDEO",), "filename_prefix": ("STRING", {"default": "nvai_video"}),
                         "crf": ("FLOAT", {"default": 18.0, "min": 0.0, "max": 51.0, "step": 1.0})},
            "optional": {"later": ("BOOLEAN", {"default": False})},
            "hidden": {"prompt": "PROMPT", "extra_pnginfo": "EXTRA_PNGINFO"},
        }

    RETURN_TYPES = ()
    OUTPUT_NODE = True
    FUNCTION = "save"
    CATEGORY = "video/NVAI-open"
    DESCRIPTION = "Speichert ein Video als MP4 (H.264), Farbumrechnung auf mehreren Kernen."

    async def save(self, video, filename_prefix, crf, later=False, prompt=None, extra_pnginfo=None):
        from comfy.cli_args import args
        width, height = video.get_dimensions()
        folder, name, counter, subfolder, _ = folder_paths.get_save_image_path(
            filename_prefix, folder_paths.get_output_directory(), width, height)
        file = f"{name}_{counter:05}_.mp4"
        metadata = None if args.disable_metadata else {**(extra_pnginfo or {}), **({"prompt": prompt} if prompt is not None else {})}
        note = await _write(write_mp4, os.path.join(folder, file), later, video, crf, metadata or None)
        return {"ui": {"images": [{"filename": file, "subfolder": subfolder, "type": "output", **note}], "animated": (True,)}}


class NVAIFullNoiseMask:
    """Rauschmaske 1 auf jedem Bild eines Video-Latents: nichts eingefroren, so wie ComfyUI ein Latent ohne Maske
    ohnehin entrauscht. Fuer DFR aus Text: LTXVLatentUpsampler wirft die Maske weg, und ohne Maske haelt
    LTXVAddGeneratedKeyframes (ComfyUI 0.46) jedes Bild eines nicht leeren Latents fuer belegt ("Every candidate
    detailing-keyframe pixel already has an image keyframe or a guide"). Mit Startbild setzt LTXVImgToVideoInplace
    die Maske neu, dort braucht es den Knoten nicht."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"latent": ("LATENT",)}}

    RETURN_TYPES = ("LATENT",)
    FUNCTION = "apply"
    CATEGORY = "video/NVAI-open"
    DESCRIPTION = "Setzt die Rauschmaske eines Video-Latents auf 1 (jedes Bild wird entrauscht)."

    def apply(self, latent):
        samples = latent["samples"]
        if not isinstance(samples, torch.Tensor) or samples.ndim != 5:
            raise ValueError("NVAIFullNoiseMask expects a plain 5D video latent (split AV latents first).")
        out = latent.copy()
        out["noise_mask"] = torch.ones((samples.shape[0], 1, samples.shape[2], 1, 1), dtype=torch.float32,
                                       device=samples.device)
        return (out,)


class NVAIVaceStartEnd:
    """Steuervideo und Masken fuer VACE (WanVaceToVideo) aus Start- und/oder Endbild (seit 1.2.3, fuer Wan 2.2 Rapid AIO
    Mega): `length` Bilder in Grau (0,5), das Startbild als erstes, das Endbild als letztes; die Maske ist 0, wo ein Bild
    vorgegeben ist (behalten), sonst 1 (erzeugen). Wie „WanVideoVACEStartToEndFrame“ aus Kijais WanVideoWrapper, den der
    Mega-Ablauf der Modellkarte nutzt, ohne das ganze Knotenpaket. Die Bilder werden auf width x height gebracht
    (Seitenverhaeltnis halten, mittig beschneiden)."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "length": ("INT", {"default": 81, "min": 1, "max": 10000, "step": 4}),
                "width": ("INT", {"default": 1280, "min": 16, "max": 8192, "step": 16}),
                "height": ("INT", {"default": 720, "min": 16, "max": 8192, "step": 16}),
                "empty_level": ("FLOAT", {"default": 0.5, "min": 0.0, "max": 1.0, "step": 0.01}),
            },
            "optional": {"start_image": ("IMAGE",), "end_image": ("IMAGE",)},
        }

    RETURN_TYPES = ("IMAGE", "MASK")
    RETURN_NAMES = ("control_video", "control_masks")
    FUNCTION = "build"
    CATEGORY = "video/NVAI-open"
    DESCRIPTION = "Start-/Endbild als VACE-Steuervideo mit Masken (grau dazwischen)."

    @staticmethod
    def _fit(image, width, height):
        import comfy.utils
        img = image[:1].movedim(-1, 1)  # B, C, H, W
        h, w = img.shape[2], img.shape[3]
        scale = max(width / w, height / h)
        nw, nh = max(width, round(w * scale)), max(height, round(h * scale))
        img = comfy.utils.common_upscale(img, nw, nh, "lanczos", "disabled")
        top, left = (nh - height) // 2, (nw - width) // 2
        return img[:, :3, top:top + height, left:left + width].movedim(1, -1)

    def build(self, length, width, height, empty_level, start_image=None, end_image=None):
        if start_image is None and end_image is None:
            raise ValueError("NVAIVaceStartEnd needs a start image, an end image or both.")
        video = torch.ones((length, height, width, 3), dtype=torch.float32) * float(empty_level)
        masks = torch.ones((length, height, width), dtype=torch.float32)
        if start_image is not None:
            video[0] = self._fit(start_image, width, height)[0].float().cpu()
            masks[0] = 0.0
        if end_image is not None:
            video[length - 1] = self._fit(end_image, width, height)[0].float().cpu()
            masks[length - 1] = 0.0
        return (video, masks)


def _scalar(value) -> bool:
    return value is None or isinstance(value, (bool, int, float, str))


def latent_to_file(latent: dict, path: str, info: dict) -> int:
    """Ein Latent (auch ein LTX-AV-Latent mit NestedTensor) als safetensors, ohne pickle. Tensoren gehen auf die CPU,
    Zahlen, Texte und Listen davon in die Metadaten (`info` dazu, darin die Kennung der Stufe). Erst in eine .tmp-Datei
    mit fsync, dann umbenannt: Ein Absturz mitten im Schreiben hinterlässt keine halbe Datei unter dem echten Namen."""
    from safetensors.torch import save as st_save

    tensors: dict = {}
    layout: dict = {}
    for key, value in latent.items():
        if isinstance(value, torch.Tensor):
            tensors[key] = value.detach().to("cpu").contiguous()
            layout[key] = {"t": "tensor"}
        elif getattr(value, "is_nested", False) and hasattr(value, "tensors"):
            for i, part in enumerate(value.tensors):
                tensors[f"{key}.{i}"] = part.detach().to("cpu").contiguous()
            layout[key] = {"t": "nested", "n": len(value.tensors)}
        elif _scalar(value) or (isinstance(value, (list, tuple)) and all(_scalar(x) for x in value)):
            layout[key] = {"t": "json", "v": list(value) if isinstance(value, tuple) else value}
        else:
            raise TypeError(f"latent key {key!r} of type {type(value).__name__} cannot be saved")
    data = st_save(tensors, metadata={"nvai": json.dumps({**info, "layout": layout})})
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    return len(data)


TELA_LATENT = "tela_av_latent_v1"  # erste Stufe von MiniMax H3 aus tela: dieselben Zahlen, ohne Stapel-Dimension


def latent_from_file(path: str) -> dict:
    from safetensors import safe_open
    from comfy.nested_tensor import NestedTensor

    with safe_open(path, framework="pt", device="cpu") as f:
        head = f.metadata() or {}
        meta = json.loads(head.get("nvai") or "{}")
        tensors = {k: f.get_tensor(k) for k in f.keys()}
    if head.get("format") == TELA_LATENT:
        return {"samples": NestedTensor([tensors["video"][None], tensors["audio"][None]])}
    out: dict = {}
    for key, spec in (meta.get("layout") or {}).items():
        if spec.get("t") == "tensor":
            out[key] = tensors[key]
        elif spec.get("t") == "nested":
            out[key] = NestedTensor([tensors[f"{key}.{i}"] for i in range(int(spec["n"]))])
        else:
            out[key] = spec.get("v")
    if "samples" not in out:
        raise ValueError(f"no latent in {path}")
    return out


class NVAILatentCheckpoint:
    """Zwischenstand nach einer Stufe (seit NVAI-open 1.6.0): reicht das Latent unverändert durch und sichert es in
    `path`. Nach einem Absturz, Stromausfall oder Stopp setzt NVAI-open denselben Auftrag ab hier fort
    (NVAILoadLatentCheckpoint statt der fertigen Stufen). Ein Fehler beim Sichern bricht den Auftrag nie ab."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"latent": ("LATENT",), "path": ("STRING", {"default": ""}),
                             "tag": ("STRING", {"default": ""}), "label": ("STRING", {"default": ""})}}

    RETURN_TYPES = ("LATENT",)
    FUNCTION = "save"
    OUTPUT_NODE = True  # seit 1.16.0: Ein Graph darf hier enden, das Dekodieren übernimmt dann die zweite Karte
    CATEGORY = "video/NVAI-open"
    DESCRIPTION = "Sichert das Latent nach einer Stufe, damit ein abgebrochener Auftrag hier fortsetzen kann."

    def save(self, latent, path, tag, label):
        if path:
            try:
                latent_to_file(latent, path, {"tag": tag, "label": label})
            except Exception as exc:  # noqa: BLE001 - ohne Zwischenstand geht es weiter wie bisher
                print(f"[NVAI-open] checkpoint not saved ({path}): {type(exc).__name__}: {exc}")
        return (latent,)


class NVAILoadLatentCheckpoint:
    """Lädt einen Zwischenstand von NVAILatentCheckpoint (seit NVAI-open 1.6.0)."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"path": ("STRING", {"default": ""})}}

    RETURN_TYPES = ("LATENT",)
    FUNCTION = "load"
    CATEGORY = "video/NVAI-open"
    DESCRIPTION = "Lädt das gesicherte Latent einer fertigen Stufe."

    @classmethod
    def IS_CHANGED(cls, path):
        try:
            return os.path.getmtime(path)
        except OSError:
            return float("nan")

    def load(self, path):
        return (latent_from_file(path),)


def _whole_guides(cond):
    key = "guide_attention_entries"
    return [[c, {**d, key: [{**e, "strength": 1.0} for e in d[key]]} if d.get(key) else d] for c, d in cond]


class NVAIFullGuides:
    """Endbild und Schleife: Die Führungsbilder bleiben voll in der Attention, so wie in Lightricks' eigenem Ablauf (LTX-2, Dezember 2026).

    Die Stärke eines Führungsbilds (0,7) sagt dort nur, wie weit es sich noch einfügen darf, also wie viel Rauschen es bekommt. ComfyUI schwächt
    damit zusätzlich die Attention zwischen Clip und Bild, und mit dieser Maske rechnen weder Spark noch die INT8-Attention. Ohne sie dauerte ein
    Clip von 4 s in 1280 x 704 auf einer RTX 4060 73 statt 94 s, und beide Bilder wurden etwas genauer getroffen (28,4 und 24,5 statt 27,9 und
    24,1 dB)."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"positive": ("CONDITIONING",), "negative": ("CONDITIONING",)}}

    RETURN_TYPES = ("CONDITIONING", "CONDITIONING")
    RETURN_NAMES = ("positive", "negative")
    FUNCTION = "apply"
    CATEGORY = "video/NVAI-open"
    DESCRIPTION = "Keeps guide images at full attention; their strength then only decides how much noise they get."

    def apply(self, positive, negative):
        return _whole_guides(positive), _whole_guides(negative)


class NVAIDoubleRate:
    """Stufe mit der doppelten Bildrate (48 B/s) so, wie Lightricks sie rechnet (LTX-2, dfr_stages.py und dfr_helpers/ops.py, Oktober 2026).

    Die Bilder aus Stufe 2 liegen mit Stärke 0,95 als Führung dabei. Im Original heißt das: 5 % Rauschen, damit sie sich noch einfügen. ComfyUI
    dämpft damit auch die Attention zwischen Clip und Führung, und mit dieser Maske rechnen weder Spark noch die INT8-Attention; in 1080p belegte
    sie allein fast 2 GB. Hier bleibt die Führung in der Attention ganz.

    Und das Modell kennt Videos bis 30 B/s und mit 60. Mit 48 verteilt es die acht Bilder eines Latent-Bilds ungleich (Ruck an jeder Grenze,
    danach Stillstand). Der Graph nennt ihm deshalb 60; `speed` staucht den Ton, der hier nur zum Mithören dient, auf dieselbe Zeit.

    Der Graph nimmt dazu Euler Ancestral mit eta 0,5, auch das wie im Original: Mit reinem Euler und 60 wiederholte sich in einer ruhigen
    Szene jedes sechste Bild, so wie in Filmen, die jemand auf 60 B/s umgerechnet hat."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"positive": ("CONDITIONING",), "negative": ("CONDITIONING",), "audio": ("LATENT",),
                             "speed": ("FLOAT", {"default": 0.8, "min": 0.05, "max": 20.0, "step": 0.001})}}

    RETURN_TYPES = ("CONDITIONING", "CONDITIONING", "LATENT")
    RETURN_NAMES = ("positive", "negative", "audio")
    FUNCTION = "apply"
    CATEGORY = "video/NVAI-open"
    DESCRIPTION = "Guides at full attention and audio resampled to the model's frame rate, for the stage that doubles the frame rate."

    def apply(self, positive, negative, audio, speed):
        sound = audio["samples"]
        if not isinstance(sound, torch.Tensor) or sound.ndim != 4:
            raise ValueError("NVAIDoubleRate expects a plain 4D audio latent (split AV latents first).")
        old, new = sound.shape[2], max(1, round(sound.shape[2] * speed))
        out = {k: v for k, v in audio.items() if k != "noise_mask"}
        if new != old:
            at = (torch.arange(new, dtype=torch.float32, device=sound.device) * (old / new)).clamp(max=old - 1)
            low = at.long()
            part = (at - low).to(sound.dtype).view(1, 1, -1, 1)
            out["samples"] = sound[:, :, low] * (1 - part) + sound[:, :, (low + 1).clamp(max=old - 1)] * part
        return _whole_guides(positive), _whole_guides(negative), out


NODE_CLASS_MAPPINGS = {"NVAISaveVideo": NVAISaveVideo, "NVAISaveMaster": NVAISaveMaster,
                       "NVAIFullNoiseMask": NVAIFullNoiseMask, "NVAIDoubleRate": NVAIDoubleRate, "NVAIFullGuides": NVAIFullGuides,
                       "NVAIVaceStartEnd": NVAIVaceStartEnd, "NVAILatentCheckpoint": NVAILatentCheckpoint,
                       "NVAILoadLatentCheckpoint": NVAILoadLatentCheckpoint}
NODE_DISPLAY_NAME_MAPPINGS = {"NVAISaveVideo": "NVAI-open Save Video, fast",
                              "NVAISaveMaster": "NVAI-open Save Lossless Master",
                              "NVAIFullNoiseMask": "NVAI-open Full Noise Mask",
                              "NVAIDoubleRate": "NVAI-open Double Frame Rate",
                              "NVAIFullGuides": "NVAI-open Full Guide Images",
                              "NVAIVaceStartEnd": "NVAI-open VACE Start/End Frames",
                              "NVAILatentCheckpoint": "NVAI-open Save Stage Checkpoint",
                              "NVAILoadLatentCheckpoint": "NVAI-open Load Stage Checkpoint"}
