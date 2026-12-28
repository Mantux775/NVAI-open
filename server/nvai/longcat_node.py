"""NVAI-open: Knoten für LongCat-Video-Avatar 1.6 (seit 1.12.0).

nodepacks.ensure_longcat legt diese Datei als `__init__.py` neben die Dateien aus PedroMarinhoDevs ComfyUI-LongCat-Avatar
(GPL-3.0, von GitHub am festen Commit geladen, nie mitgeliefert). Von dort kommen das Modell, die Tonmerkmale und die
Bedingungen eines Stücks; der Ablauf hier ist derselbe wie in dessen Knoten „LongCat Avatar Video“ (8 Schritte: 4 mit der
DMD-, 4 mit der OPSD-LoRA, cfg 1; Stücke aus 93 Bildern, jedes weitere setzt die letzten 13 fort). Anders ist:

- Kein Zwischenspeicher für die festen Bilder: Er belegt bei 704 × 1280 rund 13 GB Arbeitsspeicher. Auf einem Server mit
  32 GB beendete das System ComfyUI mitten im Lauf; die Zeit dafür kommt ab dem zweiten Stück mit rund einem Fünftel zurück.
- Die Bilder kommen als IMAGE heraus statt als fertiges Video: So bekommt der Clip dieselbe Kompression, dieselbe
  verlustfreie Kopie und denselben Ton wie jeder andere aus NVAI-open.
- Die Bildrate ist frei: Das Modell ist auf 25 Bilder je Sekunde trainiert. Für 24 liest jedes Bild die Tonmerkmale an seiner
  wirklichen Stelle, der Mund bleibt auf dem Ton, und im Film mit 24 Bildern ruckelt nichts.
- lip_delay_ms: Das Modell bewegt den Mund eine Spur zu früh; so viel später hört es den Ton.
- Karten bis 20 GB: Vor dem Dekodieren verlässt das Modell den Grafikspeicher, dann geht es in Kacheln zu 768 Punkten, zeitlich
  am Stück: 36 s und 6 GB je Stück in 1280 × 704. Neben dem Modell lagerte eine 16-GB-Karte unter Windows aus (100 % Last
  bei 40 W, über sechs Minuten je Stück).
- Die Länge ist auf das Bild genau. Fehlen am Ende höchstens drei Bilder, bleibt das letzte stehen, statt ein ganzes Stück
  mehr zu rechnen.
"""
from __future__ import annotations

import logging
import time

import torch

import comfy.model_management
import comfy.sample
import comfy.samplers
import comfy.sd
import comfy.utils
import folder_paths
import latent_preview
import node_helpers
from comfy_api.latest import ComfyExtension, io

from .nodes import (AUDIO_FEATURES, COND_FRAMES, FPS, LENGTH, REF_INDEX, LongCatAvatarAudioEncode,
                    LongCatAvatarModelLoader, decode, release_sigmas, segment_conditioning, segment_count)

STEPS, SPLIT = 8, 4  # Schritte je Stück, davon die ersten mit der DMD-LoRA
SLACK = 3  # so viele Bilder am Ende darf das letzte Bild überbrücken (0,12 s)
ROOMY = 20 * 2 ** 30  # ab so viel Grafikspeicher bleibt das Modell beim Dekodieren liegen, und es geht am Stück
TILE, OVERLAP = 96, 8  # Kachel und Überlappung im Latent: 768 und 64 Punkte im Bild


def _guider(model, name: str) -> comfy.samplers.CFGGuider:
    weights = comfy.utils.load_torch_file(folder_paths.get_full_path_or_raise("loras", name), safe_load=True)
    return comfy.samplers.CFGGuider(comfy.sd.load_lora_for_models(model, None, weights, 1.0, 0)[0])


def _decode(vae, latent):
    """Ein Stück dekodieren. Auf kleineren Karten bekommt das VAE den Speicher für sich; das Modell lädt danach aus dem
    Arbeitsspeicher nach."""
    device = comfy.model_management.get_torch_device()
    if comfy.model_management.get_total_memory(device) >= ROOMY:
        return decode(vae, latent)
    started = time.perf_counter()
    comfy.model_management.unload_all_models()
    comfy.model_management.soft_empty_cache()
    images = vae.decode_tiled(latent, tile_x=TILE, tile_y=TILE, overlap=OVERLAP, tile_t=latent.shape[2], overlap_t=1)
    logging.info("NVAI LongCat: decoded %d frames in tiles, %.1f s", images.shape[1], time.perf_counter() - started)
    return images.reshape(-1, *images.shape[-3:])


def _at_rate(features: torch.Tensor, fps: float, delay_s: float = 0.0) -> torch.Tensor:
    """Tonmerkmale (Bilder × 5 × Breite, 25 je Sekunde) auf eine andere Bildrate, linear zwischen den Nachbarn; mit `delay_s`
    liest jedes Bild den Ton von so viel früher, die Lippen kommen also so viel später."""
    if abs(fps - FPS) < 0.01 and not delay_s:
        return features
    last = features.shape[0] - 1
    at = (torch.arange(max(1, round(features.shape[0] * fps / FPS)), dtype=torch.float64) * FPS / fps
          - delay_s * FPS).clamp(min=0, max=last)
    low = at.floor().long()
    share = (at - low).to(features).view(-1, 1, 1)
    return features[low] * (1 - share) + features[(low + 1).clamp(max=last)] * share


class NVAILongCatAvatar(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        loras = folder_paths.get_filename_list("loras")
        return io.Schema(
            node_id="NVAILongCatAvatar",
            display_name="LongCat Avatar (NVAI-open)",
            category="NVAI",
            inputs=[
                io.Model.Input("model"),
                io.Conditioning.Input("positive"),
                io.Vae.Input("vae"),
                AUDIO_FEATURES.Input("audio_features"),
                io.Image.Input("start_image"),
                io.Combo.Input("dmd_lora", options=loras),
                io.Combo.Input("opsd_lora", options=loras),
                io.Int.Input("seed", default=0, min=0, max=0xffffffffffffffff),
                io.Int.Input("width", default=1280, min=256, max=2048, step=16),
                io.Int.Input("height", default=704, min=256, max=2048, step=16),
                io.Int.Input("frames", default=121, min=9, max=100000),
                io.Float.Input("fps", default=24.0, min=20.0, max=30.0, step=0.001),
                io.Int.Input("lip_delay_ms", default=0, min=-500, max=500),
            ],
            outputs=[io.Image.Output()],
        )

    @classmethod
    def execute(cls, model, positive, vae, audio_features, start_image, dmd_lora, opsd_lora, seed, width, height, frames, fps,
                lip_delay_ms=0):
        audio_features = {**audio_features, "features": _at_rate(audio_features["features"], fps, lip_delay_ms / 1000)}
        sigmas = release_sigmas(model, STEPS, "distilled")
        sampler = comfy.samplers.sampler_object("euler")
        phases = [(_guider(model, dmd_lora), sigmas[:SPLIT + 1], 0), (_guider(model, opsd_lora), sigmas[SPLIT:], SPLIT)]
        pieces = segment_count(max(1, frames - SLACK))
        total = pieces * STEPS
        preview = latent_preview.prepare_callback(model, total)
        logging.info("NVAI LongCat: %d frames at %dx%d in %d piece(s)", frames, width, height, pieces)
        out = torch.empty((frames, height, width, 3), dtype=torch.float32)
        done, tail, reference = 0, None, None
        for piece in range(pieces):
            values, latent, trim = segment_conditioning(vae, audio_features, width, height, LENGTH, piece, COND_FRAMES,
                                                        REF_INDEX, start_image, tail, reference)
            reference = values.get("longcat_ref_latent", reference)
            conds = node_helpers.conditioning_set_values(positive, values)
            noise = comfy.sample.prepare_noise(latent, seed + piece)
            for guider, part, offset in phases:
                guider.inner_set_conds({"positive": conds})

                def callback(step, x0, x, _steps, before=piece * STEPS + offset):
                    preview(before + step, x0, x, total)

                latent = guider.sample(noise, latent, sampler, part, callback=callback, disable_pbar=True, seed=seed + piece)
                noise = torch.zeros_like(noise)  # die zweite Hälfte rechnet ohne neues Rauschen weiter
            images = _decode(vae, latent.to(comfy.model_management.intermediate_device()))
            take = images[trim:trim + frames - done]
            out[done:done + take.shape[0]] = take
            done += take.shape[0]
            tail = images[-COND_FRAMES:].clone()
        if done < frames:
            out[done:] = out[done - 1]
        return io.NodeOutput(out)


class NVAILongCatExtension(ComfyExtension):
    async def get_node_list(self) -> list[type[io.ComfyNode]]:
        return [LongCatAvatarModelLoader, LongCatAvatarAudioEncode, NVAILongCatAvatar]


async def comfy_entrypoint() -> NVAILongCatExtension:
    return NVAILongCatExtension()
