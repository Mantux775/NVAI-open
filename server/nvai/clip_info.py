"""Womit ein Clip gerechnet ist (seit 1.10.1): Qualität, Modell und die wichtigsten Einstellungen für die Klammer neben dem
Clip-Namen in den Eigenschaften des Studios.

Quelle ist meta, wie es der Auftrag beim Speichern einträgt. Eine Nachbearbeitung (Produktdruck, Gesicht, Hochskalieren) nennt
das Video, aus dem sie stammt, und sich selbst. Was ein anderes Programm gerechnet hat und hochgeladen ist, kennt die App nicht:
Dafür nimmt das Hochladen die Angaben im Feld „made“ mit (clean), nachtragen lassen sie sich über /api/assets/{id}/made.
"""
from __future__ import annotations

import re
from typing import Any

from . import db, registry

# Nachbearbeitung: Schlüssel in meta, die sie hinterlässt → Kennung für die Oberfläche
EDITS = {"text_restore": "print", "face_fix": "face", "upscale": "upscale", "ripple": "ripple", "greenscreen": "greenscreen",
         "restore": "restore", "video_edit": "swap"}
# Diese rechnen das Bild nicht neu: Modell, Schritte und Seed sind die der Quelle
_KEEPS_SOURCE = ("text_restore", "face_fix", "upscale", "greenscreen", "restore")
QUALITIES = ("draft", "standard", "dfr", "one", "refine", "full")
_TAIL = re.compile(r"\s*(?:\([^()]*\)|—.*)\s*$")


def short(name: str) -> str:
    """„LTX-2.5 (NVFP4, destilliert, mit Ton)“ → „LTX-2.5“."""
    name = str(name or "").strip()
    while (cut := _TAIL.sub("", name).strip()) and cut != name:
        name = cut
    return name


def _model(model_id: str | None, fallback: str | None) -> dict[str, str]:
    entry = registry.get_entry(model_id) if model_id else None
    full = registry.display_name(entry) if entry else str(fallback or "")
    return {"model": short(full), "model_full": full} if full else {}


def _loras(items: Any) -> list[dict[str, Any]]:
    out = []
    for lo in items if isinstance(items, list) else []:
        if not isinstance(lo, dict):
            continue
        name = _model(lo.get("model_id"), lo.get("name") or lo.get("model_id")).get("model")
        if name:
            out.append({"name": name, **({"strength": round(float(lo["strength"]), 2)} if _number(lo.get("strength")) else {})})
    return out


def _number(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _size(x: Any) -> list[int] | None:
    return [int(x[0]), int(x[1])] if isinstance(x, (list, tuple)) and len(x) == 2 and all(_number(v) and v > 0 for v in x) else None


def _quality(meta: dict[str, Any], family: str) -> str | None:
    """Qualitätsstufe, soweit das Modell eine kennt: LTX-2.5 (Entwurf, Standard, DFR) und MiniMax H3 (Entwurf, ein Durchgang,
    „Bestes Bild“, finalisiert). Für die übrigen Modelle trägt der Auftrag immer „standard“ ein, das sagt nichts."""
    q = meta.get("quality")
    if q == "draft" or meta.get("draft"):
        return "draft"
    if family.startswith("minimax_h3"):
        if q == "refine":
            return "full" if (meta.get("refine") or {}).get("way") == "full" else "refine"
        return "one" if q == "standard" else None
    return q if family.startswith("ltx2") and q in ("standard", "dfr") else None


def timing_meta(asset: Any, keys: tuple[str, ...] = ("lead_in_s",)) -> dict[str, Any]:
    """Angaben zur Zeitleiste eines Clips (Asset oder ID): seine Meta, oder bei einer Nachbearbeitung ohne eigenen Vorlauf (Gesicht
    nachrechnen, Produktdruck, Hochskalieren) die der Herkunft, solange die Bildzahl gleich bleibt."""
    asset = db.get_asset(asset) if isinstance(asset, str) else asset
    meta = (asset.meta if asset is not None else None) or {}
    for _ in range(4):
        if all(meta.get(k) for k in keys) or not meta.get("source_asset_id"):
            break
        src = db.get_asset(meta["source_asset_id"])
        sm = (src.meta if src is not None else None) or {}
        if meta.get("frames") and sm.get("frames") and int(meta["frames"]) != int(sm["frames"]):
            break
        meta = sm
    return meta


def lead_in(asset: Any) -> float:
    """Vorlauf eines Clips in Sekunden (meta.lead_in_s): So viel überspringt der Schnitt am Anfang. Seit 1.12.4 überall hiermit: Der
    Prüfhinweis und das Vergleichsfenster lasen nur die eigene Meta. Ein Take mit wiederhergestelltem Druck begann dort 1,33 s
    früher als sein Original und bekam den Hinweis, er stehe am Anfang still."""
    lead = timing_meta(asset).get("lead_in_s")
    return max(0.0, float(lead)) if isinstance(lead, (int, float)) and not isinstance(lead, bool) else 0.0


def keep_timing(meta: dict[str, Any] | None, frames: int | None = None) -> dict[str, Any]:
    """Was eine Nachbearbeitung mit gleich vielen Bildern von ihrer Quelle übernimmt (seit 1.12.4 alle, bis dahin nur das Gesicht)"""
    meta = meta or {}
    if not meta.get("lead_in_s") or (frames and meta.get("frames") and int(frames) != int(meta["frames"])):
        return {}
    return {"lead_in_s": meta["lead_in_s"]}


def info(asset: Any) -> dict[str, Any]:
    """Angaben zu einem Asset; nur, was bekannt ist. Der Seed ist Text: JavaScript rundet Zahlen über 2^53."""
    edits: list[str] = []
    meta = dict(asset.meta or {})
    for _ in range(6):  # Quelle einer Nachbearbeitung, Kette begrenzt
        edits += [name for key, name in EDITS.items() if meta.get(key) and name not in edits]
        link = meta.get("source_asset_id") if any(meta.get(k) for k in _KEEPS_SOURCE) else meta.get("segment_asset")
        source = db.get_asset(str(link)) if link else None
        if source is None:
            break
        asset, meta = source, dict(source.meta or {})
    out: dict[str, Any] = {}
    made = meta.get("made")
    if isinstance(made, dict) and made:
        out = clean(made)
        out |= _model(out.pop("model_id", None), out.get("model"))
        out["loras"] = _loras(out.get("loras"))
    else:
        entry = registry.get_entry(asset.model_id) if asset.model_id else None
        out = _model(asset.model_id, meta.get("model_name"))
        family = str((entry or {}).get("family") or "")
        refine = meta.get("refine") if isinstance(meta.get("refine"), dict) else {}
        out |= {"quality": _quality(meta, family), "first": _size(refine.get("draft")), "steps": meta.get("steps"), "cfg": meta.get("cfg"),
                "steps2": refine.get("steps"), "seed": meta.get("seed"), "loras": _loras(meta.get("loras")), "engine": meta.get("engine"),
                "own_kernels": meta.get("own_kernels") if isinstance(meta.get("own_kernels"), dict) else None,  # eigene Rechenkerne (seit 1.19.0)
                "hires": bool(meta.get("hires")), "final": bool(meta.get("finalized_from")),
                "remote": meta.get("remote_server") or meta.get("remote_gpu"), "remote_gpu": meta.get("remote_gpu")}
        if out.get("quality") == "draft":
            out["steps2"] = None
        if asset.kind == "upload":
            out["upload"] = True
    if out.get("seed") is not None:
        out["seed"] = str(out["seed"])
    if edits:
        out["edits"] = edits
    return {k: v for k, v in out.items() if v not in (None, "", [], False)}


def clean(raw: Any) -> dict[str, Any]:
    """Angaben zu einem Clip aus einem anderen Programm: nur Bekanntes, in erwarteter Form und Länge. ValueError, wenn es kein
    Objekt ist."""
    if not isinstance(raw, dict):
        raise ValueError("made")
    out: dict[str, Any] = {}
    for key, limit in (("model", 120), ("model_id", 120), ("engine", 60)):
        if isinstance(raw.get(key), str) and raw[key].strip():
            out[key] = raw[key].strip()[:limit]
    if raw.get("quality") in QUALITIES:
        out["quality"] = raw["quality"]
    if first := _size(raw.get("first")):
        out["first"] = first
    for key in ("steps", "steps2"):
        if _number(raw.get(key)) and 0 < raw[key] < 1000:
            out[key] = int(raw[key])
    if _number(raw.get("cfg")) and 0 <= raw["cfg"] < 100:
        out["cfg"] = round(float(raw["cfg"]), 2)
    if (isinstance(raw.get("seed"), int) and not isinstance(raw["seed"], bool)) or (isinstance(raw.get("seed"), str) and raw["seed"].strip().isdigit()):
        out["seed"] = int(raw["seed"])
    loras = [{k: v for k, v in (("model_id", lo.get("model_id")), ("name", lo.get("name")), ("strength", lo.get("strength")))
              if (isinstance(v, str) and v.strip()) or (k == "strength" and _number(v))} for lo in (raw.get("loras") or []) if isinstance(lo, dict)]
    if loras := [lo for lo in loras if lo.get("model_id") or lo.get("name")][:8]:
        out["loras"] = loras
    return out
