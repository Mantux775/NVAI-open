"""LTX-2.x: den Originalclip behalten und nur einen Bereich neu rechnen (seit 1.12.4, „Im Video tauschen“).

Das Startbild legt nur das erste Bild fest und das Skelett nur die Person; der Raum dahinter durfte wandern (gemessen am
27.12.2026: nach 3 s bis zu 180 px in 1080p, bei stehender Kamera). Der Knoten setzt den Originalclip als fertige Felder ins
Latent und gibt nur die markierten Felder zum Rechnen frei, so wie ein Startbild sein erstes Bild festhält."""
from __future__ import annotations

import json
import os

import torch
import torch.nn.functional as F

import comfy.utils
import folder_paths


def cells(redo: torch.Tensor, frames: int, step: int, height: int, width: int) -> torch.Tensor:
    """Bereich [Bilder, H, W] auf die Felder des Latents [1, 1, T, h, w]: ein Feld rechnet neu, sobald darin etwas markiert ist.
    Das erste Latent-Bild steht für ein Bild, jedes weitere für `step` Bilder."""
    m = F.adaptive_max_pool2d(redo[:frames, None].float(), (height, width))
    parts = [m[:1]] + ([m[1:].reshape(-1, step, 1, height, width).amax(dim=1)] if frames > 1 else [])
    return (torch.cat(parts)[None, :, 0][:, None] > 0.5).float()


class NVAIKeepClip:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"latent": ("LATENT",), "vae": ("VAE",), "frames": ("IMAGE",), "redo": ("IMAGE",)},
                "optional": {"image": ("IMAGE",)}}

    RETURN_TYPES = ("LATENT",)
    FUNCTION = "keep"
    CATEGORY = "NVAI"
    DESCRIPTION = "LTX-2.x: keeps the given clip and renders only the white area of `redo` anew; `image` fixes the first frame."

    def keep(self, latent, vae, frames, redo, image=None):
        given = latent["samples"]
        _, _, t, h, w = given.shape
        step, high, wide = vae.downscale_index_formula
        n = (t - 1) * step + 1
        if frames.shape[0] < n or redo.shape[0] < n:
            raise ValueError(f"NVAIKeepClip: {n} frames needed, got {frames.shape[0]} and {redo.shape[0]}")

        def sized(x):
            x = x[..., :3]
            if x.shape[1:3] != (h * high, w * wide):
                x = comfy.utils.common_upscale(x.movedim(-1, 1), w * wide, h * high, "bicubic", "disabled").movedim(1, -1)
            return x.clamp(0, 1)
        kept = vae.encode(sized(frames[:n])).to(given)
        free = cells(redo[..., 0], n, step, h, w).to(given)
        out = kept * (1 - free) + given * free
        if image is not None:
            out[:, :, :1] = vae.encode(sized(image[:1])).to(given)
            free[:, :, :1] = 0
        return ({**latent, "samples": out, "noise_mask": free},)


class NVAISavePose:
    """Körperpunkte (SDPoseKeypointExtractor) als JSON: Aus ihnen leitet swap_tools.py ab, welche Felder neu gerechnet werden."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"keypoints": ("POSE_KEYPOINT",), "filename_prefix": ("STRING", {"default": "nvai_pose"})}}

    RETURN_TYPES = ()
    OUTPUT_NODE = True
    FUNCTION = "save"
    CATEGORY = "NVAI"
    DESCRIPTION = "Writes OpenPose keypoints of every frame as JSON."

    def save(self, keypoints, filename_prefix):
        folder, name, counter, subfolder, _ = folder_paths.get_save_image_path(filename_prefix, folder_paths.get_output_directory())
        file = f"{name}_{counter:05}_.json"

        def plain(v):
            return [round(float(x), 2) for x in v] if hasattr(v, "__len__") and not isinstance(v, (str, dict)) else v
        with open(os.path.join(folder, file), "w", encoding="utf-8") as out:
            json.dump([{"canvas_width": int(f["canvas_width"]), "canvas_height": int(f["canvas_height"]),
                        "people": [{k: plain(v) for k, v in p.items()} for p in f["people"]]} for f in keypoints], out)
        # wie der verlustfreie Master: NVAI-open holt die Datei ab, legt aber kein Asset an
        return {"ui": {"nvai_master": [{"filename": file, "subfolder": subfolder, "type": "output"}]}}


NODE_CLASS_MAPPINGS = {"NVAIKeepClip": NVAIKeepClip, "NVAISavePose": NVAISavePose}
NODE_DISPLAY_NAME_MAPPINGS = {"NVAIKeepClip": "Keep the clip, render one area (NVAI)", "NVAISavePose": "Save keypoints (NVAI)"}
