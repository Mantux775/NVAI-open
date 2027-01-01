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

import copy
import inspect
import logging

import torch

LEVELS_MAX = 512  # mehr verschiedene Pegel (weiche Masken) lohnen nicht
STRIPE = 4096     # so viele Felder auf einmal am Ausgang des Modells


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


# So rechnet ComfyUI den Ausgang für das Bild; steht dort etwas anderes, bleibt es bei ComfyUIs Weg
KNOWN_OUTPUT = ("self.scale_shift_table[None, None].to(device=x.device, dtype=x.dtype) + embedded_timestep[:, :, None]",
                "shift, scale = scale_shift_values[:, :, 0], scale_shift_values[:, :, 1]",
                "x = self.norm_out(x)\n        x = x * (1 + scale) + shift\n        x = self.proj_out(x)\n")


def lean_output(net, original, base):
    """Ersatz für LTXAVModel._process_output: Norm, Maß und Ausgangsmatrix des Bildes in Stücken (seit 1.16.0). Am Stück brauchte das Ende jedes
    Schritts bei 5 s in 1080p mit DFR 2,3 GB, und die blieben bis zum Ende der Stufe belegt. Den Rest (Führungsbilder abschneiden, Felder zu
    Bildern, Ton) macht weiter ComfyUI: auf einer flachen Kopie des Modells, deren drei Teile hier schon gerechnet sind."""
    def output(x, embedded_timestep, keyframe_idxs, **kwargs):
        vx, time = x[0], embedded_timestep[0]
        known = isinstance(time, base)  # je Pegel oder je Einzelbild, sonst einer für alle oder je Feld
        rows, values, index = vx.shape[1], time.data if known else time, getattr(time, "index", None) if known else None
        if rows <= STRIPE or values.ndim != 3:
            return original(x, embedded_timestep, keyframe_idxs, **kwargs)
        if index is None and values.shape[1] not in (1, rows):
            per = time.patches_per_frame if known else None
            if not per or per * values.shape[1] != rows:
                return original(x, embedded_timestep, keyframe_idxs, **kwargs)
            index = torch.arange(rows, device=vx.device) // per
        table, out = net.scale_shift_table[None, None].to(device=vx.device, dtype=vx.dtype), None
        for a in range(0, rows, STRIPE):
            level = values if values.shape[1] == 1 else values[:, a:a + STRIPE] if index is None else values.index_select(1, index[a:a + STRIPE])
            both = table + level[:, :, None]
            part = net.norm_out(vx[:, a:a + STRIPE])
            part = net.proj_out(part * (1 + both[:, :, 1]) + both[:, :, 0])
            if out is None:
                out = part.new_empty(part.shape[0], rows, part.shape[2])
            out[:, a:a + STRIPE] = part
        none, done = out.new_zeros(1, 1, 1), copy.copy(net)
        done._modules = {**net._modules, "norm_out": torch.nn.Identity(), "proj_out": torch.nn.Identity()}
        done._parameters = {k: v for k, v in net._parameters.items() if k != "scale_shift_table"}
        done.__dict__["scale_shift_table"] = out.new_zeros(2, 1)
        return type(net)._process_output(done, [out, *x[1:]], [none, *embedded_timestep[1:]], keyframe_idxs, **kwargs)
    return output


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
            net = model.get_model_object("diffusion_model")
            if not isinstance(net, LTXAVModel):
                return (model,)
            original = model.get_model_object(key)
        except Exception as exc:  # noqa: BLE001 — anderes Modell oder eine ComfyUI-Fassung ohne diesen Teil
            logging.info("NVAI: LTX time values stay as they are (%s)", exc)
            return (model,)
        m = model.clone()
        m.add_object_patch(key, shared_timesteps(original, CompressedTimestep))
        try:
            source = inspect.getsource(super(LTXAVModel, net)._process_output)
            if type(net) is LTXAVModel and all(part in source for part in KNOWN_OUTPUT):
                key = "diffusion_model._process_output"
                m.add_object_patch(key, lean_output(net, model.get_model_object(key), CompressedTimestep))
            else:
                logging.info("NVAI: LTX output stays as it is (ComfyUI changed it)")
        except Exception as exc:  # noqa: BLE001 — dann bleibt ComfyUIs Ausgang
            logging.info("NVAI: LTX output stays as it is (%s)", exc)
        return (m,)


NODE_CLASS_MAPPINGS = {"NVAILTXTimesteps": NVAILTXTimesteps}
NODE_DISPLAY_NAME_MAPPINGS = {"NVAILTXTimesteps": "LTX time values per level (NVAI)"}
