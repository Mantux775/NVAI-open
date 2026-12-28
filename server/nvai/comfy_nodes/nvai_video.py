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

import json
import math
import os
from fractions import Fraction

import av
import numpy as np

try:  # ComfyUI stellt beides bereit; MasterWriter geht auch ohne
    import folder_paths
    import torch
except ImportError:  # pragma: no cover
    folder_paths = None
    torch = None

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
        frame = av.VideoFrame.from_ndarray(np.ascontiguousarray(rgb), format="rgb24").reformat(format="bgr0")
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
        for i in range(n):
            writer.add_frame(frame_bytes(frames[i]))
        if wave is not None:
            writer.add_audio(wave)
    return {"frames": n, "bytes": os.path.getsize(path)}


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
            "optional": {"audio": ("AUDIO",)},
        }

    RETURN_TYPES = ()
    OUTPUT_NODE = True
    FUNCTION = "save"
    CATEGORY = "video/NVAI-open"
    DESCRIPTION = "Speichert das Video zusaetzlich verlustfrei (FFV1/MKV, Ton als Float-PCM) fuer Schnitt und Export."

    def save(self, images, fps, filename_prefix, audio=None):
        h, w = int(images.shape[1]), int(images.shape[2])
        folder, name, counter, subfolder, _ = folder_paths.get_save_image_path(
            filename_prefix, folder_paths.get_output_directory(), w, h)
        file = f"{name}_{counter:05}_.mkv"
        write_master(os.path.join(folder, file), images, fps, audio)
        # Eigener Schluessel: NVAI-open haengt den Master an das MP4-Asset, statt ein zweites anzulegen
        return {"ui": {"nvai_master": [{"filename": file, "subfolder": subfolder, "type": "output"}]}}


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


NODE_CLASS_MAPPINGS = {"NVAISaveMaster": NVAISaveMaster, "NVAIFullNoiseMask": NVAIFullNoiseMask,
                       "NVAIVaceStartEnd": NVAIVaceStartEnd, "NVAILatentCheckpoint": NVAILatentCheckpoint,
                       "NVAILoadLatentCheckpoint": NVAILoadLatentCheckpoint}
NODE_DISPLAY_NAME_MAPPINGS = {"NVAISaveMaster": "NVAI-open Save Lossless Master",
                              "NVAIFullNoiseMask": "NVAI-open Full Noise Mask",
                              "NVAIVaceStartEnd": "NVAI-open VACE Start/End Frames",
                              "NVAILatentCheckpoint": "NVAI-open Save Stage Checkpoint",
                              "NVAILoadLatentCheckpoint": "NVAI-open Load Stage Checkpoint"}
