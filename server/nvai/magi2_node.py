"""MAGI-2 in ComfyUI (seit 1.15.0): liegt als __init__.py neben den Knoten von MAGI-2-ComfyUI (Alisson Pereira dos Anjos, MAGI
Model Community License v1.0, siehe LICENSE und NOTICE), die nodepacks.py bei Bedarf am festen Commit von GitHub lädt.

Angemeldet werden nur die Knoten, die NVAI-open benutzt; die Webseiten, der Berater und der Bauknoten des Pakets bleiben weg.
Zwei Bibliotheken braucht das Paket nur für Kleinigkeiten, sie kommen hier als Ersatz, statt ComfyUIs Umgebung zu verändern:
diffusers (drei Hilfsklassen für den Video-Decoder) und imageio_ffmpeg (der Pfad zu ffmpeg)."""
from __future__ import annotations

import importlib
import importlib.util
import inspect
import os
import shutil
import sys
import types

import torch


def _diffusers() -> dict[str, types.ModuleType]:
    """diffusers.configuration_utils und .models.modeling_utils, soweit TurboVAED sie nutzt"""

    class ConfigMixin:
        @classmethod
        def from_config(cls, config, **more):
            known = inspect.signature(cls.__init__).parameters
            return cls(**{k: v for k, v in {**config, **more}.items() if k in known})

    class ModelMixin(torch.nn.Module):
        @property
        def dtype(self):
            return next(self.parameters()).dtype

        @property
        def device(self):
            return next(self.parameters()).device

    root, conf = types.ModuleType("diffusers"), types.ModuleType("diffusers.configuration_utils")
    models, utils = types.ModuleType("diffusers.models"), types.ModuleType("diffusers.models.modeling_utils")
    root.__path__ = models.__path__ = []
    conf.ConfigMixin, conf.register_to_config, utils.ModelMixin = ConfigMixin, lambda init: init, ModelMixin
    root.configuration_utils, root.models, models.modeling_utils = conf, models, utils
    return {m.__name__: m for m in (root, conf, models, utils)}


def _ffmpeg() -> dict[str, types.ModuleType]:
    m = types.ModuleType("imageio_ffmpeg")
    m.get_ffmpeg_exe = lambda: os.environ.get("NVAI_FFMPEG") or shutil.which("ffmpeg") or "ffmpeg"
    return {"imageio_ffmpeg": m}


def _import(name: str):
    """Modul des Pakets laden; der Ersatz steht nur währenddessen in sys.modules, damit ihn sonst niemand für echt hält"""
    made: dict[str, types.ModuleType] = {}
    for lib, make in (("diffusers", _diffusers), ("imageio_ffmpeg", _ffmpeg)):
        if lib not in sys.modules and importlib.util.find_spec(lib) is None:
            made.update(make())
    sys.modules.update(made)
    try:
        return importlib.import_module(name, __package__)
    finally:
        for key, module in made.items():
            if sys.modules.get(key) is module:
                del sys.modules[key]


class _SafeTorch:
    """torch, nur dass load() ausschließlich Gewichte liest und keinen Programmcode aus der Datei ausführt"""

    def __getattr__(self, name):
        return getattr(torch, name)

    @staticmethod
    def load(*args, **kwargs):
        return torch.load(*args, **{**kwargs, "weights_only": True})


def _encoder(module):
    """Der Text-Encoder des Pakets rechnet auch mit der transformers-Fassung von ComfyUI (5.14): Dort baut der Bildteil seine
    Lage-Frequenzen aus dem Maß, das Paket übergibt wie ab 5.17 die Konfiguration."""

    class Encoder(module.W4A8JointTextEncoder):
        def __init__(self, *args, **kwargs):
            from transformers.models.qwen3_5 import modeling_qwen3_5 as qwen
            original = qwen.Qwen3_5VisionRotaryEmbedding
            if "dim" in inspect.signature(original.__init__).parameters:
                class Rope(original):
                    def __init__(self, dim, *more, **named):
                        super().__init__(dim if isinstance(dim, int) else dim.hidden_size // dim.num_heads // 2, *more, **named)
                qwen.Qwen3_5VisionRotaryEmbedding = Rope
            try:
                super().__init__(*args, **kwargs)
            finally:
                qwen.Qwen3_5VisionRotaryEmbedding = original

    return Encoder


def _dense_attention() -> None:
    """PyTorch für Windows bringt keine FlashAttention mit und rechnet dichte Attention mit dem langsamen, speichersparenden Weg:
    bei 896 × 512 und 5 s 190 statt 70 s je Schritt, der Refiner 201 statt 166 s (RTX 5060 Ti). comfy-kitchen rechnet dieselbe
    dichte Attention in INT8 auf der Karte (ab RTX 30); der Refiner lieferte damit dasselbe Bild (46 dB)."""
    import comfy_kitchen

    if (torch.backends.cuda.is_flash_attention_available() or not hasattr(comfy_kitchen, "int8_attention")
            or not torch.cuda.is_available() or torch.cuda.get_device_capability() < (8, 0)):
        return

    def fast(original):
        def mode(*args, **kwargs) -> str:
            found = original(*args, **kwargs)
            return "Kitchen Attention" if found in ("Default", "Flash H8") else found
        return mode

    module = _import(".backend.attention")
    module.exact_mode = fast(module.exact_mode)
    module.step_backend = fast(module.step_backend)  # pipeline.py holt sie erst beim Rechnen

    class Functional:
        def __getattr__(self, name):
            return getattr(torch.nn.functional, name)

        @staticmethod
        def scaled_dot_product_attention(q, k, v):
            return comfy_kitchen.int8_attention(q.contiguous(), k.contiguous(), v.contiguous())

    _import(".backend.refiner").F = Functional()


_dense_attention()
_import(".backend.native.turbo_vaed")
_import(".backend.native.references")
_text = _import(".backend.native.text_encoder")
_text.MIN_TRANSFORMERS = min(_text.MIN_TRANSFORMERS, (5, 14))  # rechnet mit ComfyUIs Fassung dasselbe (nachgerechnet, 31.12.2026)
_import(".backend.native.ear_vae").torch = _SafeTorch()
_qwen = _import(".backend.qwen_w4a8")
_qwen.W4A8JointTextEncoder = _encoder(_qwen)
_nodes = _import(".nodes")

NODES = ("MAGI2LoadModel", "MAGI2W4A8LoadLoRA", "MAGI2W4A8TextEncode", "MAGI2EmptyLatent", "MAGI2Sampler", "MAGI2Decode",
         "MAGI2Refiner", "MAGI2W4A8ReferenceMedia", "MAGI2W4A8EncodeReferences")
NODE_CLASS_MAPPINGS = {name: _nodes.NODE_CLASS_MAPPINGS[name] for name in NODES}
NODE_DISPLAY_NAME_MAPPINGS = {name: _nodes.NODE_DISPLAY_NAME_MAPPINGS.get(name, name) for name in NODES}
