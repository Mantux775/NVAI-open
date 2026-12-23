"""LTX-2.x: die Zeitwerte der Bildfelder einmal je Wert statt einmal je Feld halten (seit 1.10.0).

Das Modell bekommt für jedes Feld (Token) des Videos seinen Rauschpegel und macht daraus Stellwerte für jeden Block, bei
LTX-2.5 rund 57 000 Zahlen je Feld. ComfyUI hält sie sonst nur einmal je Einzelbild (`CompressedTimestep`), aber nicht,
sobald die Maske innerhalb eines Bildes verschieden ist: bei jeder Führung in halber Größe (DFR, Union-Control, Layout),
beim Füllen und Erweitern. Gemessen bei 1920 × 1088, 121 Bildern und DFR: 51 000 Felder mit nur zwei, drei verschiedenen
Pegeln belegten 5,8 GB, die auf 16 GB den Gewichten fehlten; alles wurde je Schritt neu aus dem Arbeitsspeicher geholt.

Der Knoten lässt ComfyUI dieselbe Rechnung nur für die verschiedenen Pegel machen und ordnet das Ergebnis den Feldern zu.
Das Bild bleibt dasselbe. Passt etwas nicht (anderes Modell, zu viele Pegel, ComfyUI hat den Teil geändert), rechnet
ComfyUI wie bisher."""
from __future__ import annotations

import logging

import torch

LEVELS_MAX = 512  # mehr verschiedene Pegel (weiche Masken) lohnen nicht


def _indexed(base):
    """Zeitwerte je Pegel mit der Zuordnung Feld → Pegel; verhält sich wie ComfyUIs CompressedTimestep."""
    class IndexedTimestep(base):
        def __init__(self, values, index):
            super().__init__(values, None)
            self.index = index

        def expand(self):
            return self.data.index_select(1, self.index)

        def expand_for_computation(self, scale_shift_table, batch_size, indices=slice(None, None)):
            n = scale_shift_table.shape[0]
            rows = self.data.reshape(batch_size, self.data.shape[1], n, -1)[:, :, indices, :]
            table = scale_shift_table[indices][None, None].to(device=self.data.device, dtype=self.data.dtype)
            return tuple(v.index_select(1, self.index) for v in (table + rows).unbind(dim=2))
    return IndexedTimestep


def shared_timesteps(original, base):
    """Ersatz für LTXAVModel._prepare_timestep: gleiche Rechnung, aber nur für die verschiedenen Pegel."""
    kind = _indexed(base)
    note = {"told": False}

    def prepare(timestep, batch_size, hidden_dtype, **kwargs):
        def usual():
            return original(timestep, batch_size, hidden_dtype, **kwargs)

        # [Bilder im Stapel, Felder] oder, wie ComfyUI sie übergibt, [Stapel, Felder, 1]
        ndim = getattr(timestep, "ndim", 0)
        if not kwargs.get("has_spatial_mask") or kwargs.get("a_timestep") is None \
                or not (ndim == 2 or ndim == 3 and timestep.shape[-1] == 1):
            return usual()
        grid = kwargs.get("grid_mask")
        per_token = (timestep[:, grid] if grid is not None else timestep).flatten(1)
        if per_token.shape[0] > 1 and not bool((per_token == per_token[:1]).all()):
            return usual()
        levels, index = torch.unique(per_token[0], return_inverse=True)
        if levels.numel() > min(LEVELS_MAX, per_token.shape[1] // 4):
            return usual()
        few = levels[None].expand(per_token.shape[0], -1)
        if ndim == 3:
            few = few[..., None]
        times, embedded, prompt = original(few, batch_size, hidden_dtype, **{**kwargs, "grid_mask": None})

        def spread(v):
            if isinstance(v, base) and v.patches_per_frame == 1 and v.data.shape[1] == levels.numel():
                return kind(v.data, index)
            return v

        times = [[spread(x) for x in v] if isinstance(v, list) else spread(v) for v in times]
        embedded = [spread(v) for v in embedded]
        if not (isinstance(times[0], kind) and isinstance(embedded[0], kind)):
            return usual()
        if not note["told"]:
            note["told"] = True
            logging.info("NVAI: LTX time values for %d tokens kept as %d levels", index.numel(), levels.numel())
        return times, embedded, prompt
    return prepare


class NVAILTXTimesteps:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"model": ("MODEL",)}}

    RETURN_TYPES = ("MODEL",)
    FUNCTION = "patch"
    CATEGORY = "NVAI"
    DESCRIPTION = "LTX-2.x: keeps the time values once per noise level instead of once per token (same picture, up to 6 GB less)."

    def patch(self, model):
        key = "diffusion_model._prepare_timestep"
        try:
            from comfy.ldm.lightricks.av_model import CompressedTimestep, LTXAVModel
            if not isinstance(model.get_model_object("diffusion_model"), LTXAVModel):
                return (model,)
            original = model.get_model_object(key)
        except Exception as exc:  # noqa: BLE001 — anderes Modell oder eine ComfyUI-Fassung ohne diesen Teil
            logging.info("NVAI: LTX time values stay as they are (%s)", exc)
            return (model,)
        m = model.clone()
        m.add_object_patch(key, shared_timesteps(original, CompressedTimestep))
        return (m,)


NODE_CLASS_MAPPINGS = {"NVAILTXTimesteps": NVAILTXTimesteps}
NODE_DISPLAY_NAME_MAPPINGS = {"NVAILTXTimesteps": "LTX time values per level (NVAI)"}
