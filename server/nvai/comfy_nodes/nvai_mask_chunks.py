"""NVAI-open: maskierte Attention in Stücken (seit 1.9.8, für Radeons).

LTX-2.5 mit Endbild oder Schleife setzt Start- und Endbild per LTXVAddGuide mit Stärke 0,7 ein; jede Stärke ungleich 1
baut eine Guide-Maske, und `_attention_with_guide_mask` (comfy/ldm/lightricks/model.py) ruft die Attention dann mit
additiver Maske über alle Video-Token als Abfragen und alle Video- plus Guide-Token als Schlüssel auf. PyTorch-SDPA
erweitert die Maske logisch auf (Batch, Köpfe, Abfragen, Schlüssel): bei 704 x 1280 und 193 Bildern 32 x 22 000 x
23 760 = 16,7 Mrd. Elemente, mehr als 2^31. Auf einer RX 9060 XT (ROCm) brach genau dieser Aufruf mit „CUDA error:
invalid argument“ ab (GitHub-Issue #5, Schleife 1024², 121 Bilder: 9,7 Mrd.); der Weg ohne Endbild hat keine Maske und
lief. Vermutung: 32-Bit-Indizes im maskierten Kern des ROCm-Baus.

Dieser Knoten teilt nur maskierte Aufrufe über der Grenze entlang der Abfragen in Stücke (jede Zeile der Attention hängt
nur von ihrer eigenen Abfrage ab, das Ergebnis ist dasselbe) und reicht alles andere unverändert weiter, auch an einen
vorher gesetzten Ersatz wie den zählenden INT8-Knoten (nvai_attention.py). NVAI-open setzt ihn auf Radeons in Graphen
mit Guide-Maske ein (comfy.chunk_masked_attention).
"""
import logging

import torch

LIMIT = 2**30  # Elemente je Aufruf (Batch x Köpfe x Abfragen x Schlüssel), mit Abstand unter 2^31


class NVAIMaskedAttentionChunks:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "model": ("MODEL",),
            "max_elements": ("INT", {"default": LIMIT, "min": 2**20, "max": 2**40}),
        }}

    RETURN_TYPES = ("MODEL",)
    FUNCTION = "patch"
    CATEGORY = "NVAI"
    DESCRIPTION = "Splits masked attention calls along the queries so no call exceeds max_elements (ROCm guide masks)."

    def patch(self, model, max_elements=LIMIT):
        m = model.clone()
        opts = m.model_options.setdefault("transformer_options", {})
        prev = opts.get("optimized_attention_override")
        stats = {"split_calls": 0, "pieces": 0}

        def run(func, args, kwargs):
            return prev(func, *args, **kwargs) if prev is not None else func(*args, **kwargs)

        def override(func, *args, **kwargs):
            mask = kwargs.get("mask")
            if mask is None or kwargs.get("skip_reshape") or len(args) < 4 or not torch.is_tensor(args[0]):
                return run(func, args, kwargs)
            q, k, heads = args[0], args[1], int(args[3])
            if q.ndim != 3 or k.ndim != 3:
                return run(func, args, kwargs)
            b, lq, lk = q.shape[0], q.shape[1], k.shape[1]
            if b * heads * lq * lk <= max_elements:
                return run(func, args, kwargs)
            step = max(1, max_elements // (b * heads * lk))
            rows = mask.shape[-2] if mask.ndim >= 2 else 1
            outs = []
            for i in range(0, lq, step):
                part = mask[..., i:i + step, :] if rows == lq and rows > 1 else mask
                outs.append(run(func, (q[:, i:i + step], *args[1:]), {**kwargs, "mask": part}))
            if stats["split_calls"] == 0:
                logging.info("[NVAI] masked attention split: %d x %d x %d x %d into %d pieces", b, heads, lq, lk,
                             len(outs))
            stats["split_calls"] += 1
            stats["pieces"] += len(outs)
            return torch.cat(outs, dim=1)

        opts["optimized_attention_override"] = override
        return (m,)


NODE_CLASS_MAPPINGS = {"NVAIMaskedAttentionChunks": NVAIMaskedAttentionChunks}
NODE_DISPLAY_NAME_MAPPINGS = {"NVAIMaskedAttentionChunks": "NVAI Masked Attention Chunks"}
