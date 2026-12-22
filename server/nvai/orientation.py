"""Orientierung für Agenten (seit 1.9.14, Aufgabe 1s; Nutzer: „wir müssen ein orientierungsystem für mcp agents und
usen in der nvai integrieren, was die möglichst beste quallität auf vorhandener hardware empfehlt, mit noch akzeptabler
Zeit“): je Aufgabe die gemessenen Wege in der Reihenfolge der Qualität, mit Einstellungen, Grenzen und Fallen.

`pick` wählt daraus den besten Weg, der auf dieser Karte geht: Modellfamilie vorhanden oder ladbar, Lizenz bestätigt,
Rechenweg verfügbar (tela nur auf NVIDIA RTX 30/40/50). Die Zeit für genau diesen Aufruf liefert danach estimate.one,
damit sie auf jeder Karte stimmt. Alle Texte hier sind gemessen (notizen/, docs/SETTINGS.md, docs/MINIMAX_QUALITY.md);
was ungemessen ist, sagt der Text. Die Ausgabe geht an Agenten, darum englisch.
"""
from __future__ import annotations

from typing import Any

# path: family (Modellfamilie im Katalog), kind, tool (MCP-Werkzeug), params (Vorschlag für den Aufruf), settings, measured
# (Bezug RTX 5060 Ti 16 GB), limits; needs_license (Lizenz des Modells muss bestätigt sein), nvidia (nur NVIDIA, Rechenweg
# tela bzw. NVFP4/INT8-Kerne).
TASKS: dict[str, dict[str, Any]] = {
    "talking_closeup": {
        "title": "Calm close-up or medium shot with speech and sound, 2 to 7 s",
        "aliases": ("closeup", "close_up", "talking", "dialogue", "interview", "speech_video", "talking_head"),
        "paths": [
            {"family": "minimax_h3", "kind": "video", "tool": "generate_video", "needs_license": True, "nvidia": True,
             "params": {"width": 1344, "height": 768, "seconds": 5},
             "refine": {"params": {"width": 1920, "height": 1056, "seconds": 5, "quality": "refine"},
                        "measured": "RTX 5060 Ti 16 GB, 5.2 s: two passes at 1920 x 1056 in 6:35 min (one pass at 1344 x 768 "
                                    "4:26 min with NVFP4, 5:06 min with INT8), then finalize_video for the approved take "
                                    "about 4:20 min. Skin, beard, teeth and fabric clearly finer than in one pass."},
             "settings": "Keep the preselection: tela (Auto), quality='refine' where features.refine is true (two passes "
                         "with NVIDIA's refiner), Spark + LiteCa, 20 steps, CFG 1. The prompt decides the quality: write MiniMax's three fields yourself, first the "
                         "start image as it is, then the action in time order, then the camera (guide('minimax')), or let "
                         "expand_prompt(target='minimax', reference_asset_ids=[start image]) do it. "
                         "Frame the face at about 200 px wide or more (medium close-up or closer).",
             "measured": "RTX 5060 Ti 16 GB, 5.2 s at 1344 x 768: 4:26 min (NVFP4), 5:06 min (INT8), 8:52 min in ComfyUI. "
                         "With the two extra files of quality='refine' (features.missing.refine, 4.5 GB) sharper at 1080p "
                         "in 6:35 min: offer the download.",
             "limits": "quality='refine' is measured up to 5.2 s. One take on 16 GB up to 13.7 s at 768p; longer clips run "
                       "in windows and the picture jumps at the borders."},
            {"family": "ltx25", "kind": "video", "tool": "generate_video",
             "params": {"width": 1920, "height": 1088, "seconds": 5, "quality": "dfr"},
             "settings": "LTX-2.5 with sound, DFR at 1920 x 1088 (INT8 attention preselected). Prompt: one paragraph, "
                         "shot, place and light, action, people, camera, then the sound; spoken words in quotes.",
             "measured": "RTX 5060 Ti 16 GB, 5 s at 1920 x 1088: standard about 160 s, DFR about 330 s.",
             "limits": "On 16 GB up to 5 s at 1080p or 6 s at 1920 x 832 per clip; join clips with chain_asset_id."},
        ],
        "avoid": ["faces below about 150 to 200 px (eyes go wrong with every model): plan closer",
                  "fast head turns and jumping cameras (eyes smear)",
                  "upscaling a 768p clip as the way to 1080p: quality='refine' (MiniMax) or DFR (LTX-2.5)",
                  "turning up steps, dense attention, CFG, the FP16 VAE or the full MiniMax model: no visible gain"],
        "guide": "minimax",
    },
    "scene_with_people": {
        "title": "Realistic scene with people and moderate motion, with sound",
        "aliases": ("scene", "realistic_scene", "people", "film_shot", "video"),
        "paths": [
            {"family": "ltx25", "kind": "video", "tool": "generate_video",
             "params": {"width": 1920, "height": 1088, "seconds": 5, "quality": "dfr"},
             "settings": "LTX-2.5 DFR at 1920 x 1088 with a start image that already shows everything the clip shows "
                         "(make it with flux3 or qwenimage, let the user choose). Name loud sound sources and the "
                         "background motion (water, smoke, people), otherwise it stands still.",
             "measured": "RTX 5060 Ti 16 GB: 5 s at 1080p DFR about 330 s; with a start image about 242 s at 1920 x 832.",
             "limits": "Per clip on 16 GB 5 s at 1080p or 6 s at 1920 x 832; chain clips for longer action."},
            {"family": "minimax_h3", "kind": "video", "tool": "generate_video", "needs_license": True, "nvidia": True,
             "params": {"width": 1344, "height": 768, "seconds": 5},
             "refine": {"params": {"width": 1920, "height": 1056, "seconds": 5, "quality": "refine"},
                        "measured": "RTX 5060 Ti 16 GB, 5.2 s at 1920 x 1056 in two passes in 6:35 min."},
             "settings": "Only for calm shots with large faces; describe the start image first, name only what it shows "
                         "completely and fix the camera (guide('minimax')).",
             "measured": "RTX 5060 Ti 16 GB, 5.2 s at 1344 x 768 in 4:26 min (NVFP4).",
             "limits": "Small faces and fast motion stayed soft in a chase test on 16 GB."},
        ],
        "avoid": ["small faces in wide shots", "thin objects crossing people (they merge)",
                  "flags and rifles moving at the same time"],
        "guide": "video",
    },
    "fast_body_motion": {
        "title": "Bodies in fast motion: dance, sport, acrobatics",
        "aliases": ("dance", "sport", "action", "acrobatics", "gymnastics", "motion"),
        "paths": [
            {"family": "wan22", "ids": ("wan22-t2v-a14b", "wan22-i2v-a14b", "wan22-t2v-a14b-fp16"), "kind": "video",
             "tool": "generate_video", "params": {"width": 1280, "height": 720, "seconds": 5},
             "settings": "Wan 2.2 A14B (T2V, or I2V with a start image), Lightning 4 steps and INT8 attention "
                         "preselected, 720p, no sound. Count the people (\"exactly one dancer\").",
             "measured": "RTX 5060 Ti 16 GB, 5 s at 1280 x 720: about 290 s from text, about 310 s with a start "
                         "image; in a gymnastics test the body stayed anatomically right where LTX-2.5 smeared it.",
             "limits": "No sound; 720p (upscaling softens, prefer it only when 720p is not enough)."},
            {"family": "ltx25", "kind": "video", "tool": "generate_video",
             "params": {"width": 1920, "height": 1088, "seconds": 5, "quality": "dfr"},
             "settings": "Fallback with sound; keep the motion moderate.",
             "measured": "Smeared bodies in fast gymnastics in the test.", "limits": ""},
        ],
        "avoid": ["MiniMax H3 for fast turns (slow-motion tendency, smearing)"],
        "guide": "video",
    },
    "long_take": {
        "title": "One continuous shot longer than a clip",
        "aliases": ("long", "long_clip", "long_shot", "continuous", "oner"),
        "paths": [
            {"family": "ltx25", "kind": "video", "tool": "studio_command", "clip_s": 5,
             "params": {"width": 1920, "height": 1088, "seconds": 5, "quality": "dfr"},
             "settings": "Plan several shots in the Studio and join them with chain (chain_asset_id: the last 25 "
                         "frames of clip 1 carry over, no jump at the seam).",
             "measured": "Seamless chains measured with LTX-2.5; each clip 5 s at 1080p on 16 GB.",
             "limits": ""},
            {"family": "minimax_h3", "kind": "video", "tool": "generate_video", "needs_license": True, "nvidia": True,
             "params": {"width": 1344, "height": 768, "seconds": 10},
             "settings": "One pass up to 13.7 s at 1344 x 768 (16 GB); calm shots only.",
             "measured": "10 s at 1344 x 768 in one pass in 11:16 min (tela NVFP4); 10 s at 1080p ran in two windows "
                         "and jumped at 5.9 s.",
             "limits": "Beyond the one-pass length the picture jumps at the window borders."},
        ],
        "avoid": ["one long MiniMax take at 1080p in one pass on 16 GB (window jump from 5.9 s)"],
        "guide": "studio",
    },
    "image_final": {
        "title": "Final image asset, construction details",
        "aliases": ("image", "asset", "final_image", "picture"),
        "paths": [
            {"family": "qwenimage", "kind": "image", "tool": "generate_image", "params": {"width": 1328, "height": 1328},
             "settings": "Qwen-Image-2512, 50 steps, CFG 4; native formats (1328 x 1328, 1056 x 1584, 1584 x 1056); "
                         "name construction explicitly; hires=True for hands and faces.",
             "measured": "RTX 5060 Ti: 1024 x 1024 about 98 s, 1328 x 1328 about 197 s.", "limits": "Apache-2.0."},
        ],
        "avoid": ["weight brackets (no CLIP model)", "counting objects instead of arranging them"],
        "guide": "images",
    },
    "image_text": {
        "title": "Lettering and layout in an image (sign, poster)",
        "aliases": ("text", "lettering", "poster", "sign", "typography"),
        "paths": [
            {"family": "qwenimage", "kind": "image", "tool": "generate_image", "params": {"width": 1328, "height": 1328},
             "settings": "Text in quotation marks with place and kind; letter-exact.",
             "measured": "Letter-exact lettering in the tests.", "limits": ""},
            {"family": "moss_image", "kind": "image", "tool": "generate_image", "params": {"width": 1024, "height": 1024},
             "settings": "Posters and layouts; describe the finished picture, set line breaks yourself.",
             "measured": "1 MP in about 51 s.", "limits": "Text to image only."},
        ],
        "avoid": [], "guide": "images",
    },
    "image_photo": {
        "title": "Photographic image with little AI look (people, hands)",
        "aliases": ("photo", "photoreal", "portrait", "realistic_image"),
        "paths": [
            {"family": "krea2", "kind": "image", "tool": "generate_image", "params": {"width": 1024, "height": 1024},
             "settings": "Krea 2 Turbo, 8 steps; name the framing (\"medium shot from the waist up, the whole head "
                         "inside the frame\").",
             "measured": "1024 x 1024 in about 20 s; natural hands and faces in the tests.",
             "limits": "License: commercial only below 1 million USD revenue, check every image."},
            {"family": "qwenimage", "kind": "image", "tool": "generate_image", "params": {"width": 1328, "height": 1328},
             "settings": "With hires=True for people.", "measured": "about 197 s at 1328 x 1328.", "limits": ""},
        ],
        "avoid": ["leaving the framing open (the head was cut off in 3 of 3)"], "guide": "images",
    },
    "image_edit": {
        "title": "Edit an image or keep a person across images (references)",
        "aliases": ("edit", "reference", "consistency", "character"),
        "paths": [
            {"family": "flux3", "kind": "image", "tool": "generate_image", "params": {"width": 1024, "height": 1024},
             "settings": "FLUX 3 Klein with reference_asset_ids; say what changes and what stays.",
             "measured": "Editing with a reference about 45 s at 1 MP.",
             "limits": "License: commercial only below 5 million USD revenue, check every image."},
        ],
        "avoid": ["results as the template for the next image: always the original photo"], "guide": "images",
    },
    "sound_effect": {
        "title": "Sound effect or ambience",
        "aliases": ("sfx", "sound", "ambience", "foley"),
        "paths": [
            {"family": "stable_audio", "kind": "audio", "tool": "generate_audio", "params": {"seconds": 6},
             "settings": "Describe the sound itself; short effects 3 to 8 s.", "measured": "6 s in about 12 s.",
             "limits": "Stability Community License (below 1 million USD)."},
        ],
        "avoid": [], "guide": "audio",
    },
    "music": {
        "title": "Instrumental music",
        "aliases": ("score", "soundtrack", "song_instrumental"),
        "paths": [
            {"family": "stable_audio3", "kind": "audio", "tool": "generate_audio", "params": {"seconds": 60},
             "settings": "One sentence with genre, instruments, drums, mood, then \"BPM: 100.\" "
                         "(expand_prompt target music_sa3).",
             "measured": "60 s in about 9 to 12 s.", "limits": "No vocals; Stability Community License."},
        ],
        "avoid": [], "guide": "audio",
    },
    "voice": {
        "title": "A voice speaking a line",
        "aliases": ("speech", "narration", "voiceover", "tts"),
        "paths": [
            {"family": "chatterbox", "kind": "speech", "tool": "generate_speech", "params": {},
             "settings": "A voice from a real recording (19 languages); three takes checked for likeness and words.",
             "measured": "Likeness 0.90 to 0.96.", "limits": ""},
            {"family": "qwen3_tts", "kind": "speech", "tool": "generate_speech", "params": {},
             "settings": "A voice described in one sentence; keep the best take as the template for all lines.",
             "measured": "5.8 s of speech in about 2.3 s.", "limits": ""},
        ],
        "avoid": ["judging voices yourself: the user listens"], "guide": "audio",
    },
    "mesh": {
        "title": "3D model from an image",
        "aliases": ("3d", "model", "glb"),
        "paths": [
            {"family": "trellis2", "kind": "3d", "tool": "image_to_3d", "params": {},
             "settings": "Geometry and PBR textures; the image shows one object without floor or cast shadow.",
             "measured": "about 75 s warm, about 14 GB.", "limits": "Not watertight; retopology before a game."},
            {"family": "triposg", "kind": "3d", "tool": "image_to_3d", "params": {},
             "settings": "Geometry only; plain background.", "measured": "about 60 s warm, about 10 GB.", "limits": ""},
        ],
        "avoid": ["floors, tables and shadows in the image (they become a slab)"], "guide": "3d",
    },
}


def task_key(task: str) -> str | None:
    key = (task or "").strip().lower().replace("-", "_").replace(" ", "_")
    if key in TASKS:
        return key
    for k, v in TASKS.items():
        if key in v["aliases"]:
            return k
    return None


def _best_in_family(models: list[dict[str, Any]], family: str, ids: tuple[str, ...] = ()) -> dict[str, Any] | None:
    """Die Fassung einer Familie für diese Karte: installiert und empfohlen, sonst empfohlen, sonst installiert. Nennt
    der Weg Modelle ausdrücklich (`ids`, etwa Wan 2.2 A14B statt einer Mischung derselben Familie), nur diese."""
    rows = [m for m in models if m.get("family") == family and m.get("kind") != "lora"]
    if ids:
        named = [m for i in ids for m in rows if m["id"] == i]
        rows = sorted(named, key=lambda m: not m.get("installed"))
    for test in (lambda m: m.get("installed") and m.get("recommended"), lambda m: m.get("recommended"),
                 lambda m: m.get("installed") and m.get("runnable", True), lambda m: m.get("usable", True)):
        hit = [m for m in rows if test(m)]
        if hit:
            return hit[0]
    return None


def pick(task: str, models: list[dict[str, Any]], device: dict[str, Any]) -> dict[str, Any]:
    """Bester gangbarer Weg für die Aufgabe, dazu die übrigen als Alternativen mit Grund, warum nicht zuerst."""
    key = task_key(task)
    if key is None:
        return {"ok": False, "error": f"unknown task: {task}",
                "tasks": {k: v["title"] for k, v in TASKS.items()}}
    spec = TASKS[key]
    nvidia = (device.get("vendor") or "").lower() == "nvidia"
    chosen: dict[str, Any] | None = None
    alternatives: list[dict[str, Any]] = []
    for path in spec["paths"]:
        model = _best_in_family(models, path["family"], tuple(path.get("ids") or ()))
        blocked = ""
        if model is None:
            blocked = "no model of this family in the catalog"
        elif path.get("nvidia") and not nvidia:
            blocked = "needs an NVIDIA RTX 30/40/50 for the measured engine (tela)"
        elif path.get("needs_license") and not model.get("license_confirmed"):
            blocked = "its license is not confirmed (only the user can confirm it under Models)"
        # MiniMax H3 mit den Dateien von „Bestes Bild“ (seit 1.9.15): dessen Format und Zeit statt des einen Durchgangs
        if path.get("refine") and ((model or {}).get("features") or {}).get("refine"):
            path = {**path, **path["refine"]}
        row = {"model_id": model["id"] if model else None, "name": model.get("name") if model else None,
               "installed": bool(model and model.get("installed")), "tool": path["tool"],
               "suggested_params": {**path["params"], **({"model_id": model["id"]} if model else {})},
               "settings": path["settings"], "measured": path["measured"], "limits": path.get("limits", ""),
               "kind": path["kind"], **({"clip_s": path["clip_s"]} if path.get("clip_s") else {})}
        if model and model.get("gpu_note"):
            row["gpu_note"] = model["gpu_note"]
        if chosen is None and not blocked:
            chosen = row
        else:
            alternatives.append({**row, **({"why_not_first": blocked} if blocked else {})})
    return {"ok": True, "task": key, "title": spec["title"], "best": chosen, "alternatives": alternatives,
            "avoid": spec["avoid"], "guide": spec["guide"],
            "card": {k: device.get(k) for k in ("name", "vendor", "vram_gb", "path")}}
