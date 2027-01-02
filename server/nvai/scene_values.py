"""Werte einer Szene prüfen, bevor sie im Projekt landen (seit 1.9.16).

Einstellungen kommen aus der Oberfläche, von Agenten über MCP, aus REST-Aufrufen und aus Projektdateien anderer Rechner. Bis
1.9.15 nahm das Studio jeden Wert an: Eine LoRA ohne Modell machte danach die ganze Studio-Seite leer, und eine Liste an
Stelle eines Textes ließ das Projekt gar nicht mehr aufgehen. `param` und `text` lehnen solche Werte mit einem lesbaren Satz
ab, `heal` räumt sie aus Projekten, in denen sie schon stehen. Was hier nicht aufgeführt ist, geht unverändert durch."""
from __future__ import annotations

import math
from typing import Any

from .i18n import t

MAX_S = 24 * 3600  # länger ist kein Film: Meist stehen dann Ticks oder Millisekunden im Feld für Sekunden
KINDS = ("video", "image", "audio")

IDS = ("image_asset_id", "end_image_asset_id", "guide_asset_id", "audio_asset_id", "voice_asset_id", "extend_asset_id",
       "face_ref_asset_id", "print_ref_asset_id", "print_mask_asset_id", "edit_person_asset_id", "character", "audio_from",
       "voice_from", "take_ok", "seam_keep")
TEXTS = ("voice", "voice_text", "language", "style", "quality", "way", "audio_prompt", "negative_prompt", "edit_instruction",
         "edit_mode", "face_method", "print_replace")
LISTS = ("reference_asset_ids", "characters", "loras_off")
NUMBERS = ("width", "height", "frames", "fps", "steps", "cfg", "seed", "motion_speed", "img_compression", "exaggeration",
           "cfg_weight", "print_soften", "face_from_left", "lead_in_s", "voice_start_s", "voice_end_s")
FLAGS = ("loop", "temporal_upscale", "fast_decode", "auto_duration", "int8_attention", "step_cache", "own_kernels", "edit_match_pose", "edit_keep_audio",
         "print_auto", "same_place")
GROUPS = ("cast_views", "way_kept", "model_kept", "take_kept", "reframe", "chain_keep", "print_boxes")
# Alles, was eine Szene in params versteht (seit 1.10.0): die geprüften Felder von oben und die, die unverändert an den Auftrag
# oder an die Oberfläche gehen. Andere Namen haben keine Wirkung, das meldet der Befehl (studio._note_ignored).
KNOWN = frozenset((*IDS, *TEXTS, *LISTS, *NUMBERS, *FLAGS, *GROUPS, "loras", "song_sync", "minimax_clip", "audio_from_kept",
                   "kind_kept", "bpm", "key_scale", "time_signature", "takes", "crf", "reference_megapixels", "sparse_attention",
                   "recommended", "minimax_format"))


class BadValue(ValueError):
    """Ein Wert passt nicht zu seinem Feld; der Text nennt beide."""


def _shown(value: Any) -> str:
    text = str(value)
    return text if len(text) <= 60 else text[:57] + "…"


def text(value: Any, key: str, limit: int = 20_000) -> str:
    """Textfeld: leer für null, Zahlen als Text; Listen und Objekte kann die Oberfläche nicht zeigen."""
    if value is None:
        return ""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise BadValue(t(f"{key}: Text erwartet, bekommen {_shown(value)}", f"{key}: text is expected, got {_shown(value)}"))
    return str(value)[:limit]


def number(value: Any, key: str) -> int | float:
    """Zahl, auch als Text („5“); nie NaN oder unendlich, das könnte der Browser nicht mehr lesen."""
    out = value
    if isinstance(value, str):
        try:
            out = float(value)
            out = int(value) if value.strip().lstrip("+-").isdigit() else out
        except ValueError:
            out = None
    if isinstance(out, bool) or not isinstance(out, (int, float)) or not math.isfinite(out):
        raise BadValue(t(f"{key}: Zahl erwartet, bekommen „{_shown(value)}“",
                         f"{key}: a number is expected, got “{_shown(value)}”"))
    return out


def loras(value: Any, key: str = "loras") -> list[dict[str, Any]]:
    """[{model_id, strength}]; eine einzelne Kennung gilt als LoRA in Vorgabestärke."""
    out = []
    for item in [value] if isinstance(value, (str, dict)) else value if isinstance(value, (list, tuple)) else [None]:
        item = {"model_id": item} if isinstance(item, str) else item
        if not isinstance(item, dict) or not isinstance(item.get("model_id"), str) or not item["model_id"]:
            raise BadValue(t(f"{key}: [{{model_id, strength}}] erwartet, bekommen {_shown(item)}",
                             f"{key}: [{{model_id, strength}}] is expected, got {_shown(item)}"))
        strength = item.get("strength")
        out.append({**item, "strength": 0.8 if strength is None else number(strength, f"{key}.strength")})
    return out


def _ids(value: Any, key: str) -> list[str]:
    items = [value] if isinstance(value, str) else value
    if not isinstance(items, (list, tuple)) or not all(isinstance(x, str) for x in items):
        raise BadValue(t(f"{key}: Liste von Kennungen erwartet, bekommen {_shown(value)}",
                         f"{key}: a list of ids is expected, got {_shown(value)}"))
    return [x for x in items if x]


def param(key: str, value: Any) -> Any:
    """Ein Eintrag aus params; null nimmt die Einstellung zurück."""
    if value is None:
        return None
    if key == "loras":
        return loras(value)
    if key in LISTS:
        return _ids(value, key)
    if key in IDS:
        return text(value, key) or None
    if key in TEXTS:
        return text(value, key)
    if key in NUMBERS:
        return None if value == "" else number(value, key)
    if key in FLAGS:
        if not isinstance(value, bool) and value not in (0, 1):
            raise BadValue(t(f"{key}: true oder false erwartet, bekommen {_shown(value)}",
                             f"{key}: true or false is expected, got {_shown(value)}"))
        return bool(value)
    if key in GROUPS:
        if not isinstance(value, dict):
            raise BadValue(t(f"{key}: ein Objekt {{Name: Wert}} erwartet, bekommen {_shown(value)}",
                             f"{key}: an object {{name: value}} is expected, got {_shown(value)}"))
        return {str(k): _ids(v, f"{key}.{k}") for k, v in value.items()} if key == "cast_views" else value
    return value


def params(raw: Any) -> dict[str, Any]:
    """params einer Szene, jeder Eintrag geprüft."""
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise BadValue(t(f"params: ein Objekt {{Name: Wert}} erwartet, bekommen {_shown(raw)}",
                         f"params: an object {{name: value}} is expected, got {_shown(raw)}"))
    return {str(k): param(str(k), v) for k, v in raw.items()}


def field(key: str, value: Any) -> Any:
    """title, prompt, lyrics, kind, model_id, chain_from, lane einer Szene."""
    if key in ("title", "prompt", "lyrics"):
        return text(value, key)
    if key == "kind":
        if value not in KINDS:
            raise BadValue(t("kind ist video, image oder audio.", "kind is video, image or audio."))
        return value
    return text(value, key) or None


def heal(p: dict[str, Any]) -> dict[str, Any]:
    """Ein geladenes Projekt von Werten befreien, die niemand anzeigen kann: aus Ständen bis 1.9.15 oder fremden Dateien. Was
    nicht passt, fällt weg, der Rest der Szene bleibt."""
    for s in p.get("scenes") or []:
        for key in ("title", "prompt", "lyrics"):
            if not isinstance(s.get(key), str):
                s[key] = "" if s.get(key) is None or isinstance(s.get(key), (list, dict)) else str(s[key])
        if s.get("kind") not in KINDS:
            s["kind"] = "video" if s.get("lane") == "video" else "audio"
        given = s.get("params") if isinstance(s.get("params"), dict) else {}
        kept: dict[str, Any] = {}
        for key, value in given.items():
            try:
                kept[key] = param(key, value)
            except BadValue:
                if key in LISTS and isinstance(value, list):  # die gültigen Einträge behalten
                    kept[key] = [x for x in value if isinstance(x, str) and x]
                elif key == "loras" and isinstance(value, list):
                    kept[key] = [x for x in value if isinstance(x, dict) and isinstance(x.get("model_id"), str)
                                 and x["model_id"] and isinstance(x.get("strength", 1), (int, float))]
        s["params"] = kept
    for m in p.get("markers") or []:
        for key in ("name", "comment", "color"):
            if not isinstance(m.get(key), str):
                m[key] = "" if m.get(key) is None or isinstance(m.get(key), (list, dict)) else str(m[key])
        if not isinstance(m.get("params"), dict):
            m["params"] = {}
    return p
