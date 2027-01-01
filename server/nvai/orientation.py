"""Orientierung für Agenten (seit 1.9.14, Aufgabe 1s; Nutzer: „wir müssen ein orientierungsystem für mcp agents und
usen in der nvai integrieren, was die möglichst beste quallität auf vorhandener hardware empfehlt, mit noch akzeptabler
Zeit“): je Aufgabe die gemessenen Wege in der Reihenfolge der Qualität, mit Einstellungen, Grenzen und Fallen.

`pick` wählt daraus den besten Weg, der auf dieser Karte geht: Modellfamilie vorhanden oder ladbar, Lizenz bestätigt,
Rechenweg verfügbar (MiniMax nur auf NVIDIA RTX 30/40/50). Größe, Länge und Qualität kommen aus der Vorwahl des Modells für
diese Karte (features.recommended, seit 1.9.16; vorher nannte sie auch einer Radeon 1080p mit DFR). Die Zeit für genau
diesen Aufruf liefert danach estimate.one, damit sie auf jeder Karte stimmt. Alle Texte hier sind gemessen (notizen/,
docs/SETTINGS.md, docs/MINIMAX_QUALITY.md); was ungemessen ist, sagt der Text. Die Ausgabe geht an Agenten, darum
englisch.
"""
from __future__ import annotations

from typing import Any

# path: family (Modellfamilie im Katalog), kind, tool (MCP-Werkzeug), params (Vorschlag für den Aufruf), settings, measured
# (Bezug RTX 5060 Ti 16 GB), limits; needs_license (Lizenz des Modells muss bestätigt sein), nvidia (nur RTX 30/40/50,
# mit ComfyUI ab 0.50 oder tela); vulkan (seit 1.9.16: Weg für Karten ohne CUDA und ROCm; wo es das Modell nicht gibt, fällt er weg, und
# vorn steht er nur, wenn es auf der Karte empfohlen ist).
_VK_LTX = {"family": "ltx25_gguf", "vulkan": True, "kind": "video", "tool": "generate_video",
           "params": {"width": 832, "height": 480, "seconds": 2},
           "settings": "LTX-2.5 with sound through the Vulkan engine, for cards without CUDA or ROCm: from text or a start "
                       "image; no DFR, no end image, no chain. suggested_params hold the preselection for this card. Name "
                       "loud sound sources and the background motion.",
           "measured": "RTX 5060 Ti through Vulkan: 2 s at 832 x 480 in 56 s; other cards see estimate.",
           "limits": "Needs about 26 GB of system RAM."}
_VK_WAN22 = {"family": "wan22_gguf", "vulkan": True, "kind": "video", "tool": "generate_video",
             "params": {"width": 832, "height": 480, "seconds": 2},
             "settings": "Wan 2.2 TI2V 5B through the Vulkan engine, from text or a start image, without sound. Describe the "
                         "motion explicitly.",
             "measured": "RTX 5060 Ti through Vulkan: 2 s at 832 x 480 with 8 steps in 50 s; the default steps take "
                         "longer, see estimate.", "limits": "No sound."}
_VK_WAN = {"family": "wan", "ids": ("wan21-t2v-1.3b",), "vulkan": True, "kind": "video", "tool": "generate_video",
           "params": {"width": 832, "height": 480, "seconds": 2},
           "settings": "Wan 2.1 T2V 1.3B through the Vulkan engine: small and light, text only.",
           "measured": "RTX 5060 Ti through Vulkan: 2 s at 832 x 480 in about 3 min.", "limits": "No start image, no sound."}
_VK_FLUX3 = {"family": "flux3_gguf", "vulkan": True, "kind": "image", "tool": "generate_image",
             "params": {"width": 1024, "height": 1024},
             "settings": "FLUX 3 Klein through the Vulkan engine: the most detail on these cards, up to four reference "
                         "images. No prompt upsampler here: write full sentences.",
             "measured": "Comparison card without matrix units and FP16: 1024 x 1024 in 91 s, with a reference in 4 min.",
             "limits": "License: commercial only below 5 million USD revenue, check every image."}
_VK_FLUX2 = {"family": "flux2_klein", "vulkan": True, "kind": "image", "tool": "generate_image",
             "params": {"width": 1024, "height": 1024},
             "settings": "FLUX.2 Klein 4B through the Vulkan engine: fast, takes reference images. Full sentences.",
             "measured": "Comparison card without matrix units and FP16: 1024 x 1024 in 20 s, with a reference in 38 s.",
             "limits": ""}
_VK_ZIMAGE = {"family": "zimage_turbo", "vulkan": True, "kind": "image", "tool": "generate_image",
              "params": {"width": 1024, "height": 1024},
              "settings": "Z-Image Turbo through the Vulkan engine: photographs and lettering. Text in quotation marks with "
                          "place and kind.",
              "measured": "Comparison card without matrix units and FP16: 1024 x 1024 in 59 s.",
              "limits": "Text to image only."}
_STYLED = {"kind": "image", "tool": "cast_generate", "params": {"role": "main", "count": 2}}
TASKS: dict[str, dict[str, Any]] = {
    "talking_closeup": {
        "title": "Calm close-up or medium shot with speech and sound, 2 to 7 s",
        "aliases": ("closeup", "close_up", "talking", "dialogue", "interview", "speech_video", "talking_head"),
        "paths": [
            {"family": "minimax_h3", "kind": "video", "tool": "generate_video", "needs_license": True, "nvidia": True,
             "params": {"width": 1344, "height": 768, "seconds": 5},
             "refine": {"params": {"width": 1920, "height": 1056, "seconds": 5, "quality": "refine"},
                        "measured": "RTX 5060 Ti 16 GB, 5.2 s: two passes at 1920 x 1056 in 6:26 min (ComfyUI 0.50) or 6:35 min "
                                    "(tela); one pass at that size 11:22 min. To choose between takes first: draft=True "
                                    "4:10 min, then finalize_video 3:15 min for exactly this clip. finalize_video on a finished take "
                                    "about 4:45 min. Skin, beard, teeth and fabric clearly finer than in one pass."},
             "settings": "Keep the preselection: engine Auto, quality='refine' where features.refine is true (two passes "
                         "with NVIDIA's refiner), Spark + step cache, 20 steps, CFG 1. The prompt decides the quality: write MiniMax's three fields yourself, first the "
                         "start image as it is, then the action in time order, then the camera (guide('minimax')), or let "
                         "expand_prompt(target='minimax', reference_asset_ids=[start image]) do it. "
                         "Frame the face at about 200 px wide or more (medium close-up or closer).",
             "measured": "RTX 5060 Ti 16 GB, 5.2 s at 1344 x 768: 4:26 min (NVFP4), 5:06 min (INT8), 4:19 min in ComfyUI. "
                         "With the two extra files of quality='refine' (features.missing.refine, 4.5 GB) sharper at 1080p "
                         "in about 6:30 min: offer the download.",
             "limits": "quality='refine' on 16 GB: one take up to 10.1 s in ComfyUI (13:39 min), 7.3 s with tela "
                       "(features.draft_final.final_max_frames); with tela longer clips run in windows and the picture jumps at the "
                       "borders. One pass at 768p up to 13.7 s."},
            {"family": "ltx25", "kind": "video", "tool": "generate_video",
             "params": {"width": 1920, "height": 1088, "seconds": 5, "quality": "dfr"},
             "settings": "LTX-2.5 with sound at the preselected size and quality (NVIDIA from 8 GB: 1920 x 1088 with DFR; "
                         "INT8 attention preselected). Prompt: one paragraph, "
                         "shot, place and light, action, people, camera, then the sound; spoken words in quotes.",
             "measured": "RTX 5060 Ti 16 GB, 1920 x 1088: 5 s standard about 81 s, DFR about 107 s; DFR 8 s 172 s, 15 s 375 s, 20 s 547 s.",
             "limits": "Per clip at 1080p with DFR up to 20 s on 16 GB, 10 s on 8 GB (features.mp_frames: megapixels times frames that fit "
                       "this card); join clips with chain_asset_id."},
            _VK_LTX,
        ],
        "avoid": ["faces below about 150 to 200 px (eyes go wrong with every model): plan closer",
                  "fast head turns and jumping cameras (eyes smear)",
                  "upscaling a 768p clip as the way to 1080p: quality='refine' (MiniMax) or DFR (LTX-2.5)",
                  "turning up steps, dense attention, CFG, the FP16 VAE or the full MiniMax model: no visible gain"],
        "guide": "minimax",
    },
    "speaks_recording": {
        "title": "A person on camera speaks a given recording or line, the lips follow it",
        "aliases": ("lip_sync", "lipsync", "speaking", "speaks", "spoken_line", "avatar", "talking_avatar", "recording",
                    "voice_clip", "presenter", "dubbing"),
        "paths": [
            {"family": "longcat_avatar", "kind": "video", "tool": "generate_video", "recommended_only": True,
             "params": {"width": 1280, "height": 704, "seconds": 5},
             "settings": "LongCat-Video-Avatar 1.6: start image (image_asset_id) with one person, face from the front and the "
                         "mouth visible, plus the recording (audio_asset_id): clear speech without music, at most 20 s. The "
                         "clip gets the recording's length. Prompt: who speaks, posture, gaze, hands, fixed camera; never the "
                         "spoken words (they came out as subtitles). Leave steps and CFG open.",
             "measured": "One real recording at 704 x 1280, compared with the filmed mouth of the person who spoke it: "
                         "correlation 0.94, LTX-2.5 0.81 to 0.86. RTX 5060 Ti 16 GB with Spark (preselected): 4 s "
                         "at 1280 x 704 in about 6.5 min, 6 s in about 10.5 min.",
             "limits": "Blinks more often than a person does. No sound of its own: the recording is the sound. Downloads "
                       "26.5 GB."},
            {"family": "ltx25", "kind": "video", "tool": "generate_video",
             "params": {"width": 1920, "height": 1088, "seconds": 5, "quality": "dfr"},
             "settings": "LTX-2.5 with the recording as audio_asset_id: much faster, 1080p, more movement in the scene. Medium "
                         "shot or closer; the lips are aligned to the sound by themselves (lip_delay_ms).",
             "measured": "RTX 5060 Ti 16 GB, 5 s at 1920 x 1088 with DFR in about 107 s.",
             "limits": "The mouth follows the words less exactly than with LongCat; teeth can smear in wide shots."},
            {"family": "talkinghead", "kind": "talking_photo", "tool": "talking_photo", "params": {},
             "settings": "Only the face of a photo moves, everything else stands still; any card, also through Vulkan.",
             "measured": "RTX 5060 Ti 16 GB: 7.8 s of speech in 42 s (full) or 17 s (fast).",
             "limits": "No hands, no body, no camera; trained on English and Nepali; at most 30 s."},
        ],
        "avoid": ["music or noise under the voice: the mouth stops following (separate the voice first)",
                  "the spoken words in LongCat's prompt",
                  "a face that is small or turned away in the start image"],
        "guide": "video",
    },
    "scene_with_people": {
        "title": "Realistic scene with people and moderate motion, with sound",
        "aliases": ("scene", "realistic_scene", "people", "film_shot", "video"),
        "paths": [
            {"family": "ltx25", "kind": "video", "tool": "generate_video",
             "params": {"width": 1920, "height": 1088, "seconds": 5, "quality": "dfr"},
             "settings": "LTX-2.5 at the preselected size and quality (NVIDIA from 8 GB: 1920 x 1088 with DFR) with a "
                         "start image that already shows everything the clip shows "
                         "(make it with flux3 or qwenimage, let the user choose). Name loud sound sources and the "
                         "background motion (water, smoke, people), otherwise it stands still.",
             "measured": "RTX 5060 Ti 16 GB: 5 s at 1080p with DFR and a start image about 113 s, 8 s 172 s.",
             "limits": "Per clip at 1080p with DFR up to 20 s on 16 GB, 10 s on 8 GB; chain clips for longer action."},
            {"family": "minimax_h3", "kind": "video", "tool": "generate_video", "needs_license": True, "nvidia": True,
             "params": {"width": 1344, "height": 768, "seconds": 5},
             "refine": {"params": {"width": 1920, "height": 1056, "seconds": 5, "quality": "refine"},
                        "measured": "RTX 5060 Ti 16 GB, 5.2 s at 1920 x 1056 in two passes in about 6:30 min."},
             "settings": "Only for calm shots with large faces; describe the start image first, name only what it shows "
                         "completely and fix the camera (guide('minimax')).",
             "measured": "RTX 5060 Ti 16 GB, 5.2 s at 1344 x 768 in 4:26 min (NVFP4).",
             "limits": "Small faces and fast motion stayed soft in a chase test on 16 GB."},
            _VK_LTX, _VK_WAN22, _VK_WAN,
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
            _VK_WAN22, _VK_LTX, _VK_WAN,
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
             "settings": "quality='refine' up to 10.1 s in ComfyUI, or one pass up to 13.7 s at 1344 x 768 (16 GB); calm shots only.",
             "measured": "10.1 s in one take on an RTX 5060 Ti: 1920 x 1056 with quality='refine' in 13:39 min (ComfyUI 0.50); "
                         "1344 x 768 in one pass in 11:16 min (tela). With tela 10 s at 1080p ran in two windows and jumped at 5.9 s.",
             "limits": "Beyond the one-take length tela computes in windows, and the picture jumps at the borders."},
            {**_VK_LTX, "settings": "Several clips cut together: the Vulkan engine has no chain (no frames carried over), so "
                                    "change the framing at every cut."},
        ],
        "avoid": ["a MiniMax take at 1080p beyond features.draft_final.final_max_frames on 16 GB (jumps)"],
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
            _VK_FLUX3, _VK_FLUX2, _VK_ZIMAGE,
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
            _VK_ZIMAGE, _VK_FLUX3,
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
            _VK_FLUX3, _VK_ZIMAGE, _VK_FLUX2,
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
            _VK_FLUX3, _VK_FLUX2,
        ],
        "avoid": ["results as the template for the next image: always the original photo"], "guide": "images",
    },
    "animated_character": {
        "title": "A person from a photo as a drawn or 3D animated character, one look in every view and scene of a film",
        "aliases": ("cartoon_character", "animated_film", "animation", "cartoon", "art_style", "style", "stylize"),
        "paths": [
            {"family": "flux3", **_STYLED,
             "settings": "In a Studio project: studio_command project.update {style: 'anim3d'} (ids: cast_generate), "
                         "character.add {name, kind: 'person', facts: {gender, age}, refs: [photo], description}, the description from "
                         "expand_prompt(target='describe', reference_asset_ids=[photo]). cast_generate role main (let the "
                         "user choose), then closeup, front, three_quarter, profile, back. Scenes: params.characters, "
                         "studio_start_image, then LTX-2.5; the style goes into every prompt by itself.",
             "measured": "RTX 5060 Ti 16 GB, FLUX 3 Klein NVFP4: about 30 s per picture; two children from photos stayed "
                         "recognizable in all five views and in a scene together (four references).",
             "limits": "License: commercial only below 5 million USD revenue, check every image."},
            {**_VK_FLUX3, **_STYLED},
        ],
        "avoid": ["a picture of another person as the style reference (3 of 3 came out as that person): put its style into "
                  "words with expand_prompt(target='style')",
                  "naming features that may not be there (glasses, beard): they get drawn",
                  "names of studios, artists or films in prompts"],
        "guide": "images",
    },
    "sound_effect": {
        "title": "Sound effect or ambience",
        "aliases": ("sfx", "sound", "ambience", "foley"),
        "paths": [
            {"family": "stable_audio", "kind": "audio", "tool": "generate_audio", "params": {"seconds": 6},
             "settings": "Describe the sound itself, what touches what and how it was recorded (\"knuckles on wood, close recording in a "
                         "quiet room\"); short effects 3 to 8 s; several versions, the user listens.", "measured": "6 s in about 12 s.",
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
    "singing": {
        "title": "An existing song sung with the voice from a recording",
        "aliases": ("sing", "song", "vocals", "cover", "voice_conversion", "svc"),
        "paths": [
            {"family": "soulx_singer", "kind": "singing", "tool": "sing_with_voice", "params": {},
             "settings": "One lead voice; a spoken sample of 10 to 20 s; try 30 s first, then the whole song; pitch as in the song.",
             "measured": "153 s of a song in about 6.5 min (six passes), about 2 min with quality fast.",
             "limits": "Writes no songs; choirs come out unclean; checked with one English song."},
        ],
        "avoid": ["judging the singing yourself: the user listens", "voices of people who did not agree"], "guide": "audio",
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


def _family_rows(models: list[dict[str, Any]], path: dict[str, Any]) -> list[dict[str, Any]]:
    """Die Modelle eines Weges. Nennt er welche ausdrücklich (`ids`, etwa Wan 2.2 A14B statt einer Mischung derselben
    Familie), nur diese, geladene zuerst."""
    rows = [m for m in models if m.get("family") == path["family"] and m.get("kind") != "lora"]
    ids = path.get("ids") or ()
    if ids:
        rows = sorted((m for i in ids for m in rows if m["id"] == i), key=lambda m: not m.get("installed"))
    return rows


def _best_in_family(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Die Fassung für diese Karte: installiert und empfohlen, sonst empfohlen, sonst installiert, sonst die erste; None,
    wenn hier keine rechnet."""
    rows = [m for m in rows if m.get("usable", True) is not False]
    for test in (lambda m: m.get("installed") and m.get("recommended"), lambda m: m.get("recommended"),
                 lambda m: m.get("installed") and m.get("runnable", True), lambda m: True):
        hit = [m for m in rows if test(m)]
        if hit:
            return hit[0]
    return None


def _preselected(path: dict[str, Any], model: dict[str, Any]) -> dict[str, Any]:
    """Größe, Länge und Qualität aus der Vorwahl des Modells für diese Karte statt der Werte der Tabelle."""
    feats = model.get("features") or {}
    rec = feats.get("recommended") or {}
    p = dict(path["params"])
    if rec.get("size") and "width" in p:
        p["width"], p["height"] = rec["size"]
    if path["kind"] == "video":
        if rec.get("quality") or not feats.get("dfr"):
            p.pop("quality", None)
        if rec.get("quality") and rec["quality"] != "standard":
            p["quality"] = rec["quality"]
        if rec.get("seconds"):
            p["seconds"] = rec["seconds"]
        elif feats.get("default_frames") and feats.get("fps"):
            p["seconds"] = round((feats["default_frames"] - 1) / feats["fps"], 1)
    return p


def _card_note(path: dict[str, Any], model: dict[str, Any]) -> str:
    """Warum die Vorwahl auf dieser Karte unter der Tabelle liegt (LTX-2.5 mit DFR in 1080p)."""
    feats = model.get("features") or {}
    p = path["params"]
    if path["family"] != "ltx25" or not p.get("width"):
        return ""
    size = f"{p['width']} x {p['height']}"
    if feats.get("size_caution"):
        return (f"This card: {size} in standard quality is the largest that ran safely on a Radeon; a 1080p run ended in a "
                "Windows crash. Leave size and quality open.")
    if feats.get("dfr_caution"):
        return (f"This card: {size} in standard quality. DFR at 1080p needs {feats.get('dfr_needs_gb', 10)} GB of graphics memory. Leave size and "
                "quality open.")
    return ""


def pick(task: str, models: list[dict[str, Any]], device: dict[str, Any]) -> dict[str, Any]:
    """Bester gangbarer Weg für die Aufgabe, dazu die übrigen als Alternativen mit Grund, warum nicht zuerst."""
    key = task_key(task)
    if key is None:
        return {"ok": False, "error": f"unknown task: {task}",
                "tasks": {k: v["title"] for k, v in TASKS.items()}}
    spec = TASKS[key]
    tela = device["tela"] if "tela" in device else (device.get("vendor") or "").lower() == "nvidia"
    vulkan = device.get("path") == "vulkan"
    chosen: dict[str, Any] | None = None
    alternatives: list[dict[str, Any]] = []
    for path in spec["paths"]:
        rows = _family_rows(models, path)
        model = _best_in_family(rows)
        # Vulkan-Wege nur, wo es ihre Modelle gibt; Wan 2.1 rechnet auf anderen Karten auch, ist dort aber kein Weg
        if path.get("vulkan") and (model is None or not (vulkan or model.get("workflow", "").endswith("_sdcpp"))):
            continue
        blocked = ""
        if model is None:
            note = (rows[0].get("gpu_note") or "") if rows else ""
            blocked = (note if "not compute" in note.lower() else f"does not compute on this card: {note}") if note else (
                "does not compute on this card" if rows else "no model of this family in the catalog")
        elif path.get("nvidia") and not tela:
            blocked = "needs an NVIDIA RTX 30/40/50 for the measured engines (tela, ComfyUI)"
        elif path.get("needs_license") and not model.get("license_confirmed"):
            blocked = "its license is not confirmed (only the user can confirm it under Models)"
        elif (path.get("vulkan") or path.get("recommended_only")) and not model.get("recommended"):
            blocked = "not recommended on this computer (see gpu_note)"
        # MiniMax H3 mit den Dateien von „Bestes Bild“ (seit 1.9.15): dessen Format und Zeit statt des einen Durchgangs
        if path.get("refine") and ((model or {}).get("features") or {}).get("refine"):
            path = {**path, **path["refine"]}
        elif model is not None and not path.get("nvidia"):
            path = {**path, "params": _preselected(path, model)}
        row = {"model_id": model["id"] if model else None, "name": model.get("name") if model else None,
               "installed": bool(model and model.get("installed")), "tool": path["tool"],
               "suggested_params": {**path["params"], **({"model_id": model["id"]} if model else {})},
               "settings": path["settings"], "measured": path["measured"], "limits": path.get("limits", ""),
               "kind": path["kind"], **({"clip_s": path["clip_s"]} if path.get("clip_s") else {})}
        if model and model.get("gpu_note"):
            row["gpu_note"] = model["gpu_note"]
        if model and (note := _card_note(path, model)):
            row["card_note"] = note
        if chosen is None and not blocked:
            chosen = row
        else:
            alternatives.append({**row, **({"why_not_first": blocked} if blocked else {})})
    return {"ok": True, "task": key, "title": spec["title"], "best": chosen, "alternatives": alternatives,
            "avoid": spec["avoid"], "guide": spec["guide"],
            "card": {k: device.get(k) for k in ("name", "vendor", "vram_gb", "path")}}
