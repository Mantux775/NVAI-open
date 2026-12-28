"""NVAI-open: Knoten für LongCat-Video-Avatar 1.6 (seit 1.12.0).

nodepacks.ensure_longcat legt diese Datei als `__init__.py` neben die Dateien aus PedroMarinhoDevs ComfyUI-LongCat-Avatar
(GPL-3.0, von GitHub am festen Commit geladen, nie mitgeliefert). Von dort kommen das Modell, die Tonmerkmale und die
Bedingungen eines Stücks; der Ablauf hier ist derselbe wie in dessen Knoten „LongCat Avatar Video“ (8 Schritte: 4 mit der
DMD-, 4 mit der OPSD-LoRA, cfg 1; Stücke aus höchstens 93 Bildern, jedes weitere setzt die letzten 13 fort). Anders ist:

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
- lead_frames: So viele Bilder rechnet das Modell vor dem ersten Wort, sie fehlen im Ergebnis. Aus dem Startbild mit geschlossenem
  Mund kam er sonst erst nach einer Drittelsekunde in Gang, und das erste Wort blieb stumm („Good morning“, 28.12.2026).
- Stücke nur so lang wie nötig: Die Attention wächst mit dem Quadrat der Länge. 4 s mit Anlauf rechnen als zwei Stücke zu 61
  Bildern kaum länger als ein volles.
- keep_percent: Spark-Attention wie bei MiniMax H3 und LTX-2.5, siehe _sparse.
"""
from __future__ import annotations

import logging
import math
import time

import comfy_kitchen as ck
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

from .nodes import (AUDIO_FEATURES, COND_FRAMES, FPS, REF_INDEX, LongCatAvatarAudioEncode, LongCatAvatarModelLoader, decode,
                    release_sigmas, segment_conditioning)

STEPS, SPLIT = 8, 4  # Schritte je Stück, davon die ersten mit der DMD-LoRA
SLACK = 3  # so viele Bilder am Ende darf das letzte Bild überbrücken (0,12 s)
SHORTEST, LONGEST = 57, 105  # Bilder je Stück; trainiert ist LongCat auf 93, bis 105 spart es bei 4 s eine Naht mitten im Satz
ROOMY = 20 * 2 ** 30  # ab so viel Grafikspeicher bleibt das Modell beim Dekodieren liegen, und es geht am Stück
TILE, OVERLAP = 96, 8  # Kachel und Überlappung im Latent: 768 und 64 Punkte im Bild
SPARSE_FROM, BLOCK = 12288, 64  # Spark lohnt ab so vielen Tokens (wie ComfyUIs BlockSparseAttention); Blockgröße des Kerns


def _sparse(model, keep: float):
    """Spark-Attention für die verrauschten Bilder: Je Block von 64 Tokens zählen die `keep` wichtigsten Blöcke genau, der Rest
    zusammengefasst. ComfyUIs Knoten BlockSparseAttention lässt LongCat dicht: Die festen Bilder (Startbild, übernommene 13) sind
    hier nur als Schlüssel dabei, und der Kern braucht so viele Abfragen wie Schlüssel. Deshalb fragen die festen Bilder mit,
    ihr Ergebnis fällt weg. Als Schlüssel zählen sie für jede Abfrage genau: An ihnen hängt, dass die Person dieselbe bleibt.
    Alles andere (feste Bilder unter sich, Text, Ton) rechnet wie ohne Spark."""
    model = model.clone()
    options = model.model_options["transformer_options"] = {**model.model_options.get("transformer_options", {})}
    previous = options.get("optimized_attention_override")
    calls = {"sparse": 0, "dense": 0}

    def fits(q, k, heads, mask=None, attn_precision=None, skip_reshape=False, skip_output_reshape=False, **_) -> int:
        clean = k.shape[1] - q.shape[1]
        if (mask is not None or skip_reshape or skip_output_reshape or k.shape[1] < SPARSE_FROM or not 0 < clean < q.shape[1]
                or not ck.sol_attn_is_available(k.device, k.shape[2] // heads)):
            return 0
        return clean

    def sparse(q, k, v, heads, clean):
        b, n, width = k.shape
        if b == 1 and q.is_contiguous() and k.is_contiguous() and q.storage_offset() == clean * width:
            rows = q.as_strided(k.shape, k.stride(), 0)  # q ist der hintere Teil aller Abfragen (SelfAttention.forward): ohne Kopie
        else:
            rows = torch.cat([k[:, :clean], q], dim=1)
        first, last = clean // BLOCK, -(-clean // BLOCK)  # ein Block mit festen und verrauschten Zeilen rechnet ganz genau
        shape = (b, n, heads, width // heads)
        out = ck.sol_attn(rows.view(shape), k.reshape(shape), v.reshape(shape), sink_blocks=[0, last], sink_q=[first, last],
                          topk_ratio=keep, key_order_from=last * BLOCK)
        calls["sparse"] += 1
        return out.reshape(b, n, width)[:, clean:]

    def override(func, q, k, v, heads, *args, **kwargs):
        clean = fits(q, k, heads, *args, **kwargs)
        if clean:
            return sparse(q, k, v, heads, clean)
        calls["dense"] += k.shape[1] >= SPARSE_FROM
        return func(q, k, v, heads, *args, **kwargs) if previous is None else previous(func, q, k, v, heads, *args, **kwargs)

    inner = getattr(previous, "container_function", None)
    if inner is not None:
        def containers(q, k, v, heads, *args, **kwargs):
            clean = fits(q.peek(), k.peek(), heads, *args, **kwargs)
            if clean:
                return sparse(q.take(), k.take(), v.take(), heads, clean)
            calls["dense"] += k.peek().shape[1] >= SPARSE_FROM
            return inner(q, k, v, heads, *args, **kwargs)
        override.container_function = containers
    options["optimized_attention_override"] = override
    return model, calls


def _plan(frames: int) -> tuple[int, int]:
    """Stücke und Bilder je Stück (4n + 1): so wenige Stücke wie möglich, alle gleich lang und nicht länger als nötig."""
    need = max(1, frames - SLACK)
    pieces = 1 + math.ceil(max(0, need - LONGEST) / (LONGEST - COND_FRAMES))
    length = math.ceil((need + (pieces - 1) * COND_FRAMES) / pieces)
    return pieces, min(LONGEST, max(SHORTEST, math.ceil((length - 1) / 4) * 4 + 1))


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
                io.Int.Input("lead_frames", default=0, min=0, max=48, optional=True,
                             tooltip="Frames computed before the first word and left out of the result; the sound of audio_features "
                                     "needs that much silence in front."),
                io.Float.Input("keep_percent", default=0.0, min=0.0, max=95.0, step=0.5, optional=True,
                               tooltip="Spark attention: percent of key blocks kept exactly, 0 = dense."),
            ],
            outputs=[io.Image.Output()],
        )

    @classmethod
    def execute(cls, model, positive, vae, audio_features, start_image, dmd_lora, opsd_lora, seed, width, height, frames, fps,
                lip_delay_ms=0, lead_frames=0, keep_percent=0.0):
        calls = None
        if keep_percent > 0:
            model, calls = _sparse(model, keep_percent / 100)
        audio_features = {**audio_features, "features": _at_rate(audio_features["features"], fps, lip_delay_ms / 1000)}
        sigmas = release_sigmas(model, STEPS, "distilled")
        sampler = comfy.samplers.sampler_object("euler")
        phases = [(_guider(model, dmd_lora), sigmas[:SPLIT + 1], 0), (_guider(model, opsd_lora), sigmas[SPLIT:], SPLIT)]
        whole = lead_frames + frames  # gerechnet wird mit dem Anlauf
        pieces, length = _plan(whole)
        total = pieces * STEPS
        preview = latent_preview.prepare_callback(model, total)
        logging.info("NVAI LongCat: %d frames at %dx%d in %d piece(s) of %d", frames, width, height, pieces, length)
        out = torch.empty((frames, height, width, 3), dtype=torch.float32)
        done, tail, reference = 0, None, None
        for piece in range(pieces):
            values, latent, trim = segment_conditioning(vae, audio_features, width, height, length, piece, COND_FRAMES,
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
            take = images[trim:trim + whole - done]
            seen = take[max(0, lead_frames - done):]
            at = max(0, done - lead_frames)
            out[at:at + seen.shape[0]] = seen
            done += take.shape[0]
            tail = images[-COND_FRAMES:].clone()
        if done < whole:
            out[done - lead_frames:] = out[done - lead_frames - 1]
        if calls is not None:
            logging.info("NVAI LongCat: Spark attention in %d of %d large calls", calls["sparse"], calls["sparse"] + calls["dense"])
        return io.NodeOutput(out)


class NVAILongCatExtension(ComfyExtension):
    async def get_node_list(self) -> list[type[io.ComfyNode]]:
        return [LongCatAvatarModelLoader, LongCatAvatarAudioEncode, NVAILongCatAvatar]


async def comfy_entrypoint() -> NVAILongCatExtension:
    return NVAILongCatExtension()
