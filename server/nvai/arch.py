"""Aufbau eines Diffusionsmodells aus den Tensor-Namen seiner Datei lesen und das Katalogmodell mit demselben Aufbau finden
(seit 1.15.0).

Nutzer 31.12.2026 zur Modellsuche: „bei den meisten modellen kommt ‚Unbekannte Architektur – nicht unterstützt‘“. Eine Datei
aus dem Netz oder von der Platte enthält meist nur das Diffusionsmodell. Rechnen kann es trotzdem, wenn im Katalog ein Modell
mit demselben Aufbau steht: Text-Encoder, VAE und Ablauf kommen dann von dort. Verglichen werden die Namen der Bausteine
(Blocknummern und Quantisierung zählen nicht) und die Formen der Schichten am Eingang; die Vorlagen stehen in
arch_templates.json, geschrieben von packaging/tools/arch_templates.py aus den Dateiköpfen des Katalogs."""
from __future__ import annotations

import functools
import json
import re
import struct
from pathlib import Path
from typing import Any

# Abläufe, die ihre Diffusionsdatei nur über den Katalogeintrag finden (workflows._file_by_target): Mit ihnen rechnet auch eine
# fremde Datei desselben Aufbaus. Nicht dabei: MiniMax (eigene Lizenz, eigene Engine), LongCat, Kandinsky 6, PAN 2 und MAGI-2
# mit ihren festen Dateien.
WORKFLOWS = {"zimage", "qwen_image", "qwen_image21", "qwen_image_edit", "flux3_klein", "flux3_klein_base", "krea2_turbo", "moss_image",
             "longcat", "chroma", "boogu", "boogu_turbo", "ltx25", "wan_t2v", "wan_i2v", "wan_vace", "wan22_ti2v", "wan22_t2v", "wan22_i2v",
             "kandinsky5_t2v", "kandinsky5_t2v_distilled", "kandinsky5_i2v", "mochi"}
HEADER_LIMIT = 64 * 1024 * 1024  # größter plausibler safetensors-Kopf

PREFIXES = ("model.diffusion_model.", "diffusion_model.", "transformer.", "model.", "net.")
# Was eine Quantisierung hinzufügt oder umbenennt; der Aufbau bleibt derselbe
_QUANT = re.compile(r"\.(comfy_quant|comfy_attention|scale_weight|scale_input|scaled_fp8|weight_(scale(_2|_wt)?|offset|format|zp|codebook|"
                    r"s_channel|s_rel|q|index)|input_scale|output_scale|smooth_scale|lora_(up|down|A|B)|quant_state|absmax|quant_map|"
                    r"nested_absmax|scale_wt|awq_scale|lut|codebook|w_scale|image_index_embedding|__index_timestep_zero__)(\..*)?$")
# Dieselbe Schicht unter zwei Namen: q, k und v zusammengefasst (ComfyUI schreibt sie für die INT8-Attention so)
_MERGED = re.compile(r"\.(qkv|qkv_proj|[qkv]_proj|to_[qkv])(?=\.|$)")
_LEAF = re.compile(r"\.(weight|bias|lora_A|lora_B|gamma|alpha|beta)$")
_NUM = re.compile(r"(?<=\.)\d+(?=\.|$)")


def _prefix(keys: list[str]) -> str:
    """Der Vorsatz des Diffusionsteils. In einem vollständigen Checkpoint trägt ihn nur ein Teil der Tensoren."""
    for p in PREFIXES[:2]:
        if any(k.startswith(p) for k in keys):
            return p
    for p in PREFIXES[2:]:
        if sum(k.startswith(p) for k in keys) > 0.6 * len(keys):
            return p
    return ""


def signature(tensors: dict[str, list[int] | None]) -> dict[str, Any]:
    """Name -> Form eines Dateikopfs auf den Aufbau verkürzt: Bausteine, Zahl der Blöcke, Formen außerhalb der Blöcke"""
    p = _prefix(list(tensors))
    mods, blocks, outer = set(), {}, {}
    for key, shape in tensors.items():
        if p and not key.startswith(p):
            continue  # Text-Encoder und VAE eines vollständigen Checkpoints
        name = key[len(p):]
        if _QUANT.search("." + name) or name == "scaled_fp8":
            continue
        nums = _NUM.findall("." + name)
        pattern = _NUM.sub("#", "." + name)[1:]
        mods.add(_MERGED.sub(".qkv", _LEAF.sub("", re.sub(r"\.q_weight$", ".weight", pattern))))
        if nums:
            root = name[:re.search(r"(^|\.)\d+(\.|$)", name).start()]
            blocks[root] = max(blocks.get(root, 0), int(nums[0]) + 1)
        elif shape:
            outer[name] = shape
    return {"mods": sorted(mods), "blocks": blocks, "outer": outer}


def likeness(a: dict[str, Any], b: dict[str, Any]) -> float:
    """Anteil gemeinsamer Bausteine, 0 bis 1"""
    x, y = set(a["mods"]), set(b["mods"])
    return len(x & y) / max(1, len(x | y))


def shapes(header: dict[str, Any]) -> dict[str, list[int] | None]:
    return {k: v.get("shape") for k, v in header.items() if k != "__metadata__" and isinstance(v, dict)}


def read_file(path: Path) -> dict[str, Any]:
    """Kopf einer safetensors-Datei auf diesem PC. ValueError, wenn es keine ist."""
    with open(path, "rb") as f:
        raw = f.read(8)
        n = struct.unpack("<Q", raw)[0] if len(raw) == 8 else 0
        if not 0 < n <= HEADER_LIMIT:
            raise ValueError(path.name)
        header = json.loads(f.read(n))
    if not isinstance(header, dict):
        raise ValueError(path.name)
    return header


def same_edges(a: dict[str, list[int]], b: dict[str, list[int]]) -> bool:
    """Passen Ein- und Ausgang zusammen? Dieselben Schichten außerhalb der Blöcke müssen dieselbe Form haben, sonst gehören
    Text-Encoder oder VAE zu einem anderen Modell (Wan 2.2 5B nimmt 48 Kanäle, Wan 2.1 16). Eindimensionales zählt nicht mit:
    Quantisierte Fassungen legen dort eigene Werte ab."""
    both = [k for k in a.keys() & b.keys() if len(a[k]) == len(b[k]) >= 2]
    return bool(both) and all(a[k] == b[k] for k in both)


@functools.lru_cache(maxsize=1)
def templates() -> list[dict[str, Any]]:
    try:
        return json.loads(Path(__file__).with_name("arch_templates.json").read_text(encoding="utf-8"))["templates"]
    except (OSError, ValueError, KeyError):
        return []


def match(header: dict[str, Any]) -> dict[str, Any] | None:
    """Das Katalogmodell mit demselben Aufbau: {ids, blocks: (hier, dort) bei anderer Blockzahl, sonst None}, oder None.
    Eine andere Blockzahl ist eine verkleinerte Fassung; ComfyUI zählt die Blöcke selbst, sie rechnet trotzdem."""
    sig = signature(shapes(header))
    if len(sig["mods"]) < 8:
        return None
    best: tuple[float, int, dict[str, Any]] | None = None
    for x in templates():
        like = likeness(x, sig)
        if like >= 0.9 and same_edges(x["outer"], sig["outer"]):
            rank = (like, x["blocks"] == sig["blocks"], x)
            if best is None or rank[:2] > best[:2]:
                best = rank
    if best is None:
        return None
    x = best[2]
    root = max(x["blocks"], key=lambda k: x["blocks"][k])
    here, there = sig["blocks"].get(root, 0), x["blocks"][root]
    return {"ids": x["ids"], "blocks": None if here == there else (here, there)}


def precision(header: dict[str, Any]) -> str:
    """Rechenformat aus dem Dateikopf: nvfp4, int8, w4a8, fp8, bf16, fp16 oder fp32"""
    keys = [k for k in header if k != "__metadata__"]
    if any(k.endswith((".weight_scale_2", ".awq_scale")) for k in keys):
        return "nvfp4"
    if any(k.endswith(".weight_codebook") for k in keys):
        return "w4a8"
    size: dict[str, int] = {}
    for k in keys:
        d = header[k]
        n = 1
        for x in d.get("shape") or [0]:
            n *= x
        size[str(d.get("dtype"))] = size.get(str(d.get("dtype")), 0) + n
    top = max(size, key=lambda k: size[k]) if size else ""
    return {"I8": "int8", "U8": "int8", "F8_E4M3": "fp8", "F8_E5M2": "fp8", "BF16": "bf16", "F16": "fp16"}.get(top, "fp32")


def by_name(name: str) -> str:
    """Rechenformat nach dem Dateinamen, leer = steht nicht darin"""
    low = name.lower()
    return next((x for x in ("nvfp4", "w4a8", "int8", "fp8", "bf16", "fp16") if x in low), "")
