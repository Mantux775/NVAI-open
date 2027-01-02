"""MCP-Bruecke: macht NVAI-open in Claude Code als Werkzeug verfuegbar.

Bewusst ein duenner Client des REST-Servers -- keine eigene GPU-Logik. Damit
verhalten sich Frontend und Claude Code identisch und teilen dieselbe Queue.

Registrieren:
    claude mcp add nvai -- <repo>/server/.venv/Scripts/python.exe -m nvai.mcp_server
"""
from __future__ import annotations

import asyncio
import inspect
import json
import math
import os
import re
import time
from functools import partial
from pathlib import Path
from typing import Annotated, Any, get_type_hints

import httpx
# mcp>=2.0: FastMCP heisst jetzt MCPServer (gleiche Decorator-API).
from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.resources import FunctionResource
from mcp.types import CallToolResult, TextContent, ToolAnnotations
from pydantic import Field

from . import config

# Gleicher Port wie der Server -- bei der installierten Fassung aus der Registry (config).
API = os.getenv("NVAI_API_URL") or f"http://127.0.0.1:{config.API_PORT}"
POLL_INTERVAL = 1.0

# Clients schneiden lange Anleitungen ab: Claude Code zeigt einem Agenten 4096 Zeichen davon und 16 384 je Werkzeug
# (gemessen am 23.12.2026; bis 1.9.15 war die Anleitung 33 688 Zeichen lang, alles ab „THE PROMPT DECIDES“ sah kein Agent).
# Deshalb steht hier nur, was jeder Agent wissen muss, der Rest kommt aus guide("overview") (OVERVIEW unten).
INSTRUCTIONS = """\
NVAI-open makes images, video with sound, music, speech, 3D and whole films (studio_*) on the user's own graphics card. \
Call guide('overview') before your first job: models, prompt rules, times, licenses. guide('topics') lists the library, \
one topic per call.

START
1. health(): which card computes, is it free? gpu_busy free=false (a game, another AI tool): tell the user and ask, never \
end their programs; ignore_busy_gpu=True only after a yes.
2. recommend(task): the measured best way on this computer (model, settings, limits, time). Take the version list_models \
marks as recommended for this card: -nvfp4 only on RTX 50, -int8/-w4a8 on RTX 20-40, -fp8/-bf16/-int8 on a Radeon with \
ROCm, -gguf through Vulkan on Intel Arc and older cards. Leave size, steps and quality empty: the card's measured presets \
fill them.
3. Read the guide of the task first: images, video, studio, minimax, music_video, greenscreen, audio, best.

TIME
Tell the user the time from estimate() or studio_estimate() before anything longer than a minute. generate_* blocks until \
done. Long videos: generate_video(wait=False), then job_status(job_id, wait_s=600). pending=true: still running, never \
submit again. resumable=true: resume_job(job_id).

QUALITY
- Quality before speed. Final videos at the preselected size; never offer upscaling as the way to 1080p, it invents detail.
- Check every result with view_asset before you build on it: faces, eyes, hands, counts, direction, lettering.
- Two or more versions of anything (start images before every video run, takes, voices, before and after): \
ask_user_choice opens a comparison window, choice_result reads the answer. Never pick yourself. You cannot hear: the user \
judges voices and music.
- Video of a person: first a start image the user approved, medium shot or closer (eyes under about 70 px apart at 1080p \
fall apart in motion). Everything the clip is about must be whole in the start image.
- Prompts in English. Images: whole sentences, style first, construction and counts named, lettering in quotation marks. \
LTX-2.5: one present-tense paragraph of 4-8 sentences: shot, place and light, action, moving background, camera, sound. \
Never name what must not appear (subtitles, text), not even negated. expand_prompt builds up a few words.

FILM FROM AN IDEA (studio_*)
Ask only what changes the plan (length, format, look, who speaks), plan one scene of 3-5 s per shot and show the plan. \
People who return get a character card (cast_generate; one style for all cards and scenes). studio_start_image makes the \
start images from the cards, the user picks, studio_generate renders, view_asset checks, edit.conform lays the takes into \
the edit. A project at video_quality "draft" renders only the first stage of each clip; studio_generate(final=True) finishes them.

ONLY THE USER
- Downloads of several GB: ask first, with size and license. Gated models (FLUX 3, LTX-2.5) need the user's own Hugging \
Face license and token.
- MiniMax H3 and H3-Image: not licensed in the EU, the UK, South Korea and the USA without an own license from MiniMax. \
Say so before you use them; only the user ticks that box.
- Commercial use: FLUX 3 below US$5M annual revenue, LTX-2.5 US$10M, Krea 2 and Stable Audio US$1M. Free: Qwen-Image-2512, \
MOSS-Image, Wan, TripoSG, TRELLIS.2. list_models shows license and commercial_ok.
- A rented server (health().remote) is the user's: only they rent, stop or delete it, and it costs money until they stop \
it. Never freeze it: Trooper.AI blocks a server for twelve hours after three starts from frozen within three hours. No port \
scans, no deleting to get around a block. Run your jobs there in one go; read guide('remote_gpu') first.
- Voices and faces of real people only with their consent.
- Deleting, clearing the history and exporting only when the user asks.
"""

# Die ausführliche Fassung, von guide("overview") geliefert
OVERVIEW = (
        "Local asset generation on the user's own GPU (NVIDIA; AMD Radeon experimental). "
        "Before a MiniMax H3 clip read guide('minimax'): there the prompt decides the quality. "
        "Before you build a video in the Studio from an idea, read guide('studio') and guide('video'), and "
        "guide('images') before making start images: they hold the measured rules behind every recommendation. "
        "Check every image or video you generate with view_asset before you build on it, and tell the user the "
        "time from studio_estimate before a long run. As soon as there are two or more versions of something (start "
        "images before every video run, drafts, takes, another seed, setting or model, before and after a change, "
        "voices), show them with ask_user_choice instead of sending file paths: it opens a window in NVAI-open that "
        "puts pictures and videos on top of each other, switched with the number keys at the same spot and the same "
        "moment, up to 200 %. Read the answer with choice_result(round_id, wait_s=600); do not pick yourself. "
        "To judge time and quality before you generate: health().hardware names the card that computes, how it "
        "computes (NVFP4 or INT8 on NVIDIA from RTX 20, ROCm on a Radeon RX 6600 to 9000, the Vulkan engine on older "
        "Radeon and GeForce cards and on Intel Arc) and "
        "how reliable times are there. estimate(kind, params) gives the seconds for exactly the planned call on "
        "this card, the source of the figure (history = measured on this computer, estimate = a reference "
        "measurement scaled to this card, rough = extrapolated, as on every Radeon and on the Vulkan engine) and a "
        "quality block: the model's recommended settings on this card, where the call deviates from them and what "
        "that costs. list_models rows carry typical_s for this card. Tell the "
        "user the time before anything longer than a minute and say so when a figure is rough. "
        "All generate_* tools "
        "block until done and return absolute file paths that can be used directly in "
        "Unity or Blender. A call that runs too long (video: 65 min of render time, others 30 min; "
        "queue time does not count) returns pending=true with a job_id instead: the job keeps "
        "running, never submit it again, call job_status(job_id, wait_s=600) until it is done. For "
        "long video renders (1080p dfr: 4-9 min) or several clips in a row, use "
        "generate_video(wait=False) and job_status. A job that was stopped, crashed or cut off by a restart comes "
        "back with resumable=true: resume_job(job_id) continues long videos after the last saved stage (LTX-2.5, "
        "Wan 2.2 A14B, MiniMax H3 refine) and reruns anything else with the same settings and seed, instead of a new job. "
        "Graphics memory: before a long video on a card with up to 16 GB, NVAI-open stops idle voice and 3D workers "
        "and frees the memory of models that ran before (since 1.9.11; otherwise Windows moves graphics memory into "
        "system RAM and the clip crawls). "
        "health().gpu_now shows load and power right now: swapping=true (full load at low power) means the running "
        "job crawls; finished jobs carry meta.gpu_swap_s. Call free_vram() before a long run you start after other "
        "work on the card. "
        "IS THE GPU FREE? Before any GPU work look at health().gpu_busy (checked fresh by health): free=false lists "
        "other programs computing on the card or holding much of its memory (a game, a browser with video, another AI "
        "tool); tell the user and ask before you start anything, never end those programs yourself. Long video and "
        "Studio runs answer gpu_busy=true then; pass ignore_busy_gpu=True only after the user agreed (since 1.9.11). "
        "MiniMax H3 computes in ComfyUI on RTX 50 with more than 32 GB of system RAM, with tela on RTX 30/40 "
        "(compute_engine(minimax_engine=...)). Best picture "
        "since 1.9.15: quality='refine', preselected where features.refine is true: motion and sound at 1280x704, then "
        "NVIDIA's refiner at 1920x1056, 5.2 s in about 6:30 min on an RTX 5060 Ti (features.missing.refine: offer its two extra "
        "files, 4.5 GB). RTX 30/40 with 32 GB of system RAM or less: optional file tela_int4 (not measured). A take the "
        "user approved: finalize_video(asset_id), finer skin, hair and fabric with the same motion, lips and sound, about "
        "4:45 min. "
        "DRAFT, THEN FINAL (since 1.10.0, where features.draft_stage is true: LTX-2.5, MiniMax H3 with 'refine'): "
        "generate_video(draft=True) computes only the first stage of the finished clip, a soft picture with the real motion, "
        "framing and sound; finalize_video(asset_id) goes on from exactly there. Both together take hardly longer than the "
        "direct way (RTX 5060 Ti: LTX-2.5, 5 s at 1920x1088 with DFR: draft 38 s, final 82 s, direct 107 s; MiniMax H3, 5.2 s at "
        "1920x1056: 303, 161, 418 s), so render "
        "several drafts, let the user choose, finish only the chosen one. "
        "MiniMax H3 suits calm shots with large faces "
        "(about 200 px and up) and speech; its prompt goes out in MiniMax's own format (integrated_multimodal_description "
        "with [Shot 1], speakers as (S1), spoken words in <d>[English] ...</d>, overall_soundscape, non_diegetic_music): "
        "since 1.9.14 generate_video converts a plain prompt by itself (minimax_format); that gave sharper faces at no extra "
        "time. THE PROMPT DECIDES THE QUALITY (MiniMax calls its preparation critical): write it yourself, 200 to 350 words: "
        "first the start image as it is (style, shot size, people, objects, positions, counts, light), then what happens in "
        "time order; a still camera gets the last sentence, a move is tied to the action ('The camera pushes in with small "
        "amplitude at slow speed as she lifts her gaze'). Name only what the start image shows completely (a person on a truck that the image "
        "showed cut off made the camera pull back and invent the person), in a calm shot fix the framing ('stays the same "
        "size in the same place for the whole shot'), for a lively one describe the acting and let the camera shake, or use "
        "LTX-2.5, which moves two to five times as much; negate nothing (CFG 1). expand_prompt(target='minimax', reference_asset_ids=[start "
        "image]) does it from an idea and looks at the image. Dense attention, more steps, CFG above 1, the FP16 VAE and the "
        "full model brought nothing visible. "
        "When you plan a job, call recommend(task) first (since 1.9.14): it names the measured best way for the task "
        "on this computer (model, settings, limits, what to avoid, time on this card) and the alternatives. "
        "Call health() first: it shows the backend, the "
        "active models and the queue (short jobs such as images, sound, voice and 3D move ahead of queued videos "
        "since 1.9.2). On a computer you have not used before, system_check() also shows the "
        "card, driver, system RAM and how fast the model drive is, with findings to pass on and the model per task. "
        "On an AMD Radeon the -nvfp4 ids below are the wrong choice: use the "
        "versions list_models marks as recommended (FP8 or bf16 on a Radeon RX 9000, INT8 "
        "on other Radeons; older Radeons such as the RX 580 or RX 5700 XT and Intel cards run flux2-klein-4b-gguf "
        "(fast, reference images), zimage-turbo-gguf, flux3-klein-gguf (slow below 15 GB, recommended from 15 GB), the "
        "SDXL models, wan21-t2v-1.3b and "
        "wan22-ti2v-5b-gguf (start image; video is slow) and ltx25-distilled-gguf (video with sound, about 26 GB of system "
        "RAM, gated text encoder) through the Vulkan engine, and sound (stable-audio-3-small-sfx-gguf, "
        "stable-audio-3-medium-gguf) and the narrator voice through audio.cpp; health shows vulkan_engine and "
        "vulkan_audio; on the RX 5000 and RX 6500/6400 the user can switch to ComfyUI with ROCm, experimental: "
        "compute_engine() shows rocm_optional; Radeons with ROCm and 8 GB also get the five -gguf image and video models, "
        "which then compute through Vulkan while everything else stays with ROCm; GeForce GTX 900/1000 compute through "
        "Vulkan as well, a GTX 16 does images and video that way and sound with CUDA). The user can also let stable-diffusion.cpp (CUDA or Vulkan) compute the SDXL models and "
        "wan21-t2v-1.3b on an NVIDIA card (Models -> Your hardware, or compute_engine()); health().engine shows what "
        "computes, and jobs with features sd.cpp lacks (ControlNet, reference images, video LoRAs) still run in "
        "ComfyUI. "
        "FLUX 3 and LTX-2.5 need the license accepted on Hugging Face and "
        "a stored token; if download_model reports 'No access ... gated', send the user to "
        "the illustrated guide in the error message instead of retrying.\n\n"
        "IMAGE MODELS -- the four recommended ones (times measured on an RTX 5060 Ti 16 GB):\n"
        "1. qwen-image-2512-nvfp4 (Qwen-Image-2512, 50 steps, cfg 4, Apache-2.0, ~53 s "
        "at 1024x1024): for final assets, text in the image (letter-perfect) and structural "
        "details. Prompt in full English sentences: medium and style, then the subject with "
        "material, color and condition, construction stated explicitly ('rope handles pass "
        "through drilled holes'), then lighting and background. Text in quotation marks. "
        "The negative prompt works; empty = Qwen's recommended one.\n"
        "2. flux3-klein-nvfp4 (FLUX 3 Image Klein, 16 steps, ~20 s for a new prompt, "
        "~8 s for a known one): editing and combining with up to 10 reference images "
        "(reference_asset_ids), keeping characters consistent across several images, "
        "placement by bounding box. An upsampler first expands the prompt into a full image "
        "description (returned as 'caption') -- a short, complete description is enough, "
        "but name the STYLE FIRST (otherwise it becomes a photo) and specify everything "
        "that has to be right (clothing, fastenings) explicitly: whatever is left open, the "
        "upsampler invents. When construction, counts or gaze must be exact, pass "
        "upsample_prompt=False with a full prompt in whole sentences: the upsampler added a "
        "second fishing line in 4 of 6 images, without it 0 of 2 (same seed). The negative "
        "prompt has no effect. LICENSE: FLUX Kommunity "
        "License -- images may be used commercially only below US$5M annual revenue, and "
        "every image must be reviewed before publishing; point this out for final assets.\n"
        "3. krea2-turbo-nvfp4 (Krea 2 Turbo, 8 steps, ~11 s at 1 MP, 21 s at 2 MP): the most "
        "photographic of the three, natural hands and faces, letter-perfect text; reference "
        "images set only a style (with a style LoRA), not a person. State the framing explicitly ('medium shot from the waist up, his whole head "
        "inside the frame'): without it the head of a man mending a net was cut off in three of "
        "three images, with it in none of two. The negative prompt has no effect. LICENSE: Krea 2 "
        "Community License -- commercial use only below US$1M annual revenue, every image must be "
        "reviewed by hand (or a content filter used), Krea can terminate with 30 days' notice; "
        "point this out for final assets.\n"
        "4. moss-image-sft-int8 (MOSS-Image by OpenMOSS, 50 steps, cfg 3, Apache-2.0, ~51 s at 1 MP, "
        "28 s with steps=25): text and layout in the image (posters, signs, graphics), free to sell "
        "without a revenue limit. Text came out letter-perfect in every test. Describe what the "
        "finished image looks like (medium and subject, setting and composition, light and colors), "
        "text in quotation marks with position and typeface. Short prompts are first expanded by "
        "MOSS's own text encoder (returned as 'caption', upsample_prompt=False switches it off); a "
        "JSON with 'summary' and 'items' as the prompt sets the layout. The negative prompt works. "
        "Text to image only: no reference images, no mask (an existing character came out as a "
        "different person). Not available on the Mac.\n"
        "DRAFTS: jeveration (Jeveration, Apache-2.0, NVIDIA RTX 30 or newer with 16 GB, not on the "
        "Mac) writes a whole 512x512 picture in one pass of a language model: batch_size=8 gives "
        "eight drafts in ~2.5 s (0.15 s each, plus ~30 s loading the first time). Text only, no "
        "lettering, no references, mask or LoRAs. To finish a draft, call generate_image with "
        "qwen-image-2512-nvfp4, image_asset_id=<draft>, denoise=0.55, the same prompt and 1024x1024 "
        "(with the Wuli Turbo LoRA steps=4, cfg=1, ~22 s, 8 s when Qwen is still loaded): layout and "
        "light stayed, the angle in 4 of 6 images, 'SUPPLIES' was right in 5 of 6; at 0.70 a lid went "
        "missing, from 0.85 the angle changed.\n"
        "START IMAGES WHERE DIRECTION AND CONSTRUCTION MATTER: minimax-h3-image-nvfp4 (MiniMax H3-Image, "
        "since 1.9.2; LICENSE like MiniMax H3: prohibited in the EU, the UK, South Korea and the USA "
        "without a separate license from MiniMax, private use and publishing its pictures included "
        "without one; the user ticks 'I have obtained permission', never you). Up to 16 "
        "reference_asset_ids, named <Picture 1>, <Picture 2> ... in the prompt (not 'the first "
        "image'); 6 steps, cfg 1, no negative prompt; one picture per pass (batch_size works, the "
        "pictures come one after another); working range 4-20 MP, up to 6272 px per side, 1920x1088 "
        "was as accurate and not faster. On two music-video start images with four references it "
        "kept the driving direction and the construction in 8 of 8 pictures, FLUX 3 in 1 of 4; both "
        "matched the characters; two pictures 149-165 s against 116-119 s on 16 GB (about 7 GB spill), "
        "stronger colors and contrast. Character swap: loras=[{'model_id': "
        "'minimax-h3-image-character-swap-v1', 'strength': 1.0}], the picture as <Picture 1>, the "
        "character as <Picture 2>, about 1 MP (1344x768), prompt 'Replace the <person> in <Picture 1> "
        "with the character from <Picture 2>. Keep his position, pose and ... Preserve the background "
        "and everyone else.': face and costume came from the card, pose, light and camera angle stayed.\n"
        "list_models(kind='image', detailed=True) returns 'features' for each model: which "
        "parameters have an effect, recommended sizes (sizes) and a prompt hint.\n\n"
        "SHORT PROMPTS: expand_prompt(prompt, width, height) turns a few words into a full "
        "image description for ANY image model (FLUX 3's upsampler, Apache-2.0, ~15 s). "
        "Measured: 'a medieval blacksmith' with Qwen-Image-2512 gave a warrior portrait; "
        "with the expanded text a whole forge with hearth, anvil, tongs and sparks. Read "
        "the result and remove invented details before generating (it gave the smith a "
        "helmet). Not needed for flux3-klein-* and moss-image-sft-int8: they expand internally.\n\n"
        "VIDEO -- the recommended model is LTX-2.5 (ltx25-distilled-nvfp4 on RTX 50, ltx25-distilled-w4a8 on "
        "RTX 30/40 with up to 16 GB, ltx25-distilled-int8 on RTX 20 and with 24 GB; list_models marks the right "
        "one as recommended): picture and sound in one pass, 5 s at 1280x704 "
        "in ~76 s, at 1920x1088 in ~160 s on an RTX 5060 Ti. FACES (measured): LTX has no "
        "identity lock and works on 32-px cells, so keep a person's face large (medium shot or "
        "closer; faces of 100-200 px and running extras melted; measured as the distance between the eyes at 1080 "
        "rows, under 40 px the face fell apart as soon as the head moved (34 px: 2 of 2) and from about 70 px it held "
        "even while singing and shouting: view_asset reports it for every image, and recomputing a face under 30 px "
        "made it crooked, so generate the shot again closer instead), make the start image with "
        "flux3-klein-* from a frontal, sharp reference, hold framing and face with an end image "
        "edited from the start image ('static camera' alone still pushed in, 3 of 3; for an action "
        "with objects fill only its result into the start image with a mask), never "
        "extend a clip whose face matters, and stay within features.mp_frames (1080p with dfr: 20 s on 16 GB, 10 s on 8 GB; longer "
        "clips crawl). VOICES: LTX-2.5 invents a new voice per clip (measured for a real person: 0.76 "
        "similarity, a line an octave too low). For a REAL person, speak the lines first with "
        "generate_speech(voice_asset_id=<recording of them>, language=...) (Chatterbox, 0.92-0.96) or use their own "
        "recording, let the user pick a take, then pass it as audio_asset_id: the lips follow it. Otherwise let "
        "people speak only with their face in the shot and the same voice description, and offer 2-3 variants per "
        "line to listen to. Never write subtitles, captions, text or music into an LTX prompt, not even negated "
        "('No subtitles' made LTX burn misspelled subtitles into the picture; at CFG 1 the negative prompt does "
        "nothing). "
        "Details in generate_video. Prompt as one present-tense "
        "paragraph of 4-8 sentences (a prompt grown to 14 sentences about a person made him move "
        "38-49 % more than 8 sentences; say stillness in one positive sentence, rewrite instead of "
        "appending corrections, never name a forbidden action, not even negated): shot, setting and "
        "light, the action with verbs, camera movement, then the sound; spoken lines in "
        "quotation marks; name loud sound sources explicitly (sounds described as soft came out "
        "very quiet; NVAI-open raises video sound quieter than -23 LUFS to -23 LUFS). generate_video takes, for LTX-2.5 only: a start image, end_image_asset_id "
        "or loop=True (seamless loop; keep the camera still; both freeze whatever is the same in "
        "both images: water and smoke stood as still as the shore, so for a moving background "
        "give only a start image), quality='dfr' (more detail, "
        "slower; temporal_upscale for 48 fps), auto_duration, audio_asset_id (the picture "
        "follows a given sound, e.g. "
        "music from generate_audio; since 1.11.0 the lips are aligned to it) and motion_speed (slow motion with the Slow Motion LoRA). "
        "Several shots in one clip: write the cuts out in prose (expand_prompt "
        "target='video_multishot'). list_models(kind='lora') marks LoRAs recommended for "
        "LTX-2.5 in features.recommended_for. The Cinemagraph LoRA (trigger CINEMAGRAPH_MOTION) "
        "only works with a start image and loop=True. A person from a photo in a video: first "
        "generate_image with flux3-klein-*, the photo (cropped to head and shoulders) in "
        "reference_asset_ids, batch_size=4, in the video size, prompt 'Cinematic film still. The "
        "person from the first image, with exactly the same face, eyes, nose, mouth and hair "
        "color: <role>. Medium shot from the waist up, the face clearly visible.'; pick the most "
        "similar face at full resolution, then generate_video with image_asset_id. Keep the "
        "person facing the camera; turned away, the face is redrawn and looks less alike. If the "
        "face drifted from the photo or the eyes lost their pupils (small faces), recompute_face "
        "with the original photo redraws it in every frame (not for clips with speech: the mouth "
        "stays still). Mushy teeth or a restless mouth in a clip with speech: recompute_face with "
        "method='video' (LTX-2.5 redraws the mouth to the clip's own sound, skin, beard and eyes stay; ~2.5 min "
        "for 5 s at 1080p; show the user both versions, every run turns out differently).\n"
        "MELTED PRODUCT PRINT (MiniMax H3 product replacement, LTX, Wan melt small letters): "
        "restore_product_text with a sharp, straight-on picture of the same product side puts the real "
        "print back, as soft as the clip around it (a photo needs a mask over the label). CPU only, "
        "videos up to 4K.\n"
        "BODIES IN FAST MOTION (dance, sport, acrobatics): wan22-t2v-a14b, or wan22-i2v-a14b with a start "
        "image; leave size, length, steps and int8_attention empty (1280x720, 5 s, Lightning 4 steps, INT8 "
        "attention, ~290 s, no sound), name the number of people ('exactly one dancer', otherwise two came), "
        "In a gymnastics test the body stayed anatomically right where LTX-2.5 smeared it.\n"
        "Prefer the higher quality and say so: final videos at 1920x1088 (5 s in ~81 s, about "
        "twice 720p), start images in that size too, and quality='dfr' when the model's "
        "features.dfr is true (detail stays sharp over the whole clip, about 33% more time: ~107 s; not "
        "with an end image or loop). On an AMD Radeon keep what features.recommended says instead (LTX-2.5 "
        "in 1280x704 without dfr: 5 s take about 6 minutes on an RX 9060 XT, a 1080p run crashed Windows "
        "there). If the face has to stay recognizable "
        "after a zoom out or a big move, give an end image made with flux3-klein-* and the same "
        "references (the last frame then matches it; a wider end image comes from outpaint, "
        "FLUX ignored 'wider shot' when editing). Somebody walks in: start image without the "
        "person, end image with them, 73 frames (with 97 everybody stood still halfway), then the "
        "scene that starts with that end image; a straight cut makes a new person pop up. Measured prompt traps: 'shouts' gives "
        "grimaces ('says firmly in a rough, deep voice' is calmer); a gesture that may 'rise out "
        "of the frame' makes the camera follow it; for a fixed frame write 'Static camera, a "
        "locked-off medium shot; the framing stays exactly as in the first frame.' (it still "
        "pushed in 3 of 3 times at 1920x832; an end image holds the framing); 'calm, "
        "proud expression' became a grin ('stern, determined, does not smile'). Thin props "
        "(rifles, flag poles) that cross people in the start image morph into each other.\n"
        "MINIMAX H3 (minimax-h3-fl2va-int8, minimax-h3-ref2va-int8 with up to 9 reference_asset_ids, "
        "minimax-h3-fasth3-8step-int8): picture and stereo sound, 24 fps, 5-15 s. LICENSE: prohibited in the EU, "
        "the UK, South Korea and the USA without a separate license from MiniMax, private use included, and "
        "nothing made with it may be published; tell the user before using it unless the model shows "
        "license_confirmed=true. Leave width, height, frames and fps empty to get the model's own values; the "
        "measured settings are applied by default: with its two extra files quality='refine' (two passes, 5.2 s at "
        "1920x1056 in about 6:30 min, 10.1 s in 13:39 min; other formats than 16:9 or 9:16 are not measured), otherwise one pass at "
        "1344x768 (5.2 s in 4 to 5 min). Longer clips or a guide video: 1344x768 (one take up "
        "to 13.7 s with tela on 16 GB; 8 s with a guide video in ComfyUI 31 min); never render a long clip at 1920x1088 in "
        "one pass on 16 GB, and do not upscale the take (on a fast-moving H3 clip RelayVSR rounded and "
        "oversharpened edges and invented content). H3 clips are calmer than LTX-2.5 clips of the same scene and keep faces "
        "cleaner; LTX-2.5 moves more but smears fast hands. Do not add a turbo LoRA: at 1080p it lost side action and "
        "much of the sound. It tends to slow motion: describe the pace of every movement. Derivatives under the same license: the Pika H3 Flex adapter for minimax-h3-fl2va-int8 "
        "(loras=[{'model_id': 'minimax-h3-pika-flex-fl2va-v1'}]: 6 fixed steps, motion in real time; 5.2 s at "
        "864x480 in 100 s) and minimax-h3-tiny-17b-fewstep-ref2va (pruned to 17B, 6 fixed steps, reference images "
        "like the Ref2VA version, no LoRAs; 5.2 s at 864x480 in 140 s).\n"
        "PAN 2 (pan2-int8, Apache-2.0): a world model that simulates what happens after an action, from text or a "
        "start image, 24 fps, up to 20 s, no sound. Most precise with a JSON world-state caption (video_style, "
        "lighting, perspective_view, subjects_lifecycle, events) as the prompt. 50 steps on 29B parameters: slow on "
        "16 GB, warn the user and start with short clips.\n\n"
        "OLD PHOTOS: restore_image(image_path or image_asset_id) removes damage (repair), colorizes "
        "(colorize) and sharpens with SeedVR2 (sharpen). repair_mode='auto' (default) lets FLUX 3's upsampler "
        "look at the photo first and asks whether it has water stains or crack networks: yes -> 'thorough' "
        "(redraws the whole picture; cracks, scratches, water stains and fading go, faces can change slightly "
        "per seed, so keep batch_size=2 and compare), no -> 'gentle' (only replaces detected damage, keeps the "
        "photo's sharpness, faces and detail exactly). It matched the expected mode on 20 of 21 test photos. "
        "Set the mode yourself only when you know better: overall aging (water stains, crack networks, grain, "
        "fading) -> thorough, where gentle left the damage and a user found the result 'only colorized, worse "
        "than before'; separate damage on an otherwise good photo (dust, scratches, tears, light leaks, "
        "writing) -> gentle, where thorough came out softer on real glass plates. The result's "
        "meta.repair.auto says what auto chose. "
        "Colorizing takes only the color from FLUX 3 and keeps the photo's brightness and detail; known "
        "colors in `notes` cut the measured color error by 40 %.\n\n"
        "UPSCALE VIDEO: upscale_video(asset_id) doubles width and height of a finished video with RelayVSR "
        "(Apache-2.0, list_models(kind='video_upscale'), 5.3 GB, ComfyUI 0.45+); sound and frame rate stay. "
        "Measured: 5 s 1920x1088 -> 4K in 104 s, 1024x576 -> 2048x1152 in 38 s; on a calm clip four times as sharp "
        "as plain enlarging. NOT recommended: on a clip with fast motion it rounded edges, oversharpened them, "
        "blurred objects and invented content (plants on rubble). Do not suggest it as the way to 1080p; generate "
        "at 1080p directly (LTX-2.5 renders it in two stages itself). Run it only when the user asks for it. Input "
        "at most 1920x1088, 1080p clips at most 5 s per run. In the Studio POST "
        "/api/studio/projects/{pid}/upscale with {scene_id} makes the upscaled version the chosen take (the old "
        "one stays).\n\n"
        "NARRATOR VOICE: generate_speech picks the model by language and voice. A described voice (voice='a calm, deep "
        "male voice, about fifty ...') comes from Qwen3-TTS (Apache-2.0, 10 languages incl. German and English); it "
        "differs per seed: make the first line, then use its asset id and text as voice_asset_id/voice_text for the "
        "others. A voice from a RECORDING of a real person (voice_asset_id + language) comes from Chatterbox "
        "Multilingual (MIT, since 1.9.8, 19 languages incl. Turkish, Dutch, Polish, Arabic, Hindi): measured 0.90-0.96 "
        "similar where Qwen3-TTS gave 0.47-0.95; it finds the best 10 s of the recording, renders 3 takes and returns "
        "them ranked (right words first, then similarity). You cannot listen: say so, let the user (a native speaker "
        "for a foreign language) pick among the first two takes. The user records their own voice in the app (since "
        "1.10.1): Generate -> Speech, a voice scene, a character or the assistant -> 'record it yourself': spoken language, "
        "microphone, a text to read; you cannot record for them. Every voice they keep stands under 'My voices' for all "
        "projects (since 1.11.0): list_assets(kind='voice') lists them with name, language and the words read; pass the id "
        "as voice_asset_id, the words go along by themselves. "
        "accent='keep' (default) keeps the accent of such a recording if it is in the language of the text "
        "(then Qwen3-TTS speaks with its words, 0.93-0.97 similar), 'remove' drops it (Chatterbox). Only take voices over "
        "from recordings whose speakers agreed; Chatterbox marks every output with an inaudible watermark.\n\n"
        "SPEAKING VIDEO (since 1.12.0): for a person who speaks a given recording, LongCat-Video-Avatar 1.6 "
        "(longcat-avatar-1.6-int8) follows the words most exactly: generate_video(model_id=..., image_asset_id=<one "
        "person, face from the front>, audio_asset_id=<clear speech without music, at most 20 s>, prompt=<who speaks, "
        "posture, gaze, hands, fixed camera; never the spoken words>). About 10.5 min for 6 s on an RTX 5060 Ti; LTX-2.5 with "
        "the same audio_asset_id is faster and less exact. recommend('speaks_recording') compares them for this card.\n\n"
        "TALKING PHOTO: talking_photo(image_asset_id, text=..., voice=...) or with audio_asset_id makes a portrait "
        "speak (TalkingHead through audio.cpp/Vulkan, any card, Apache-2.0): lips, head and blinking, the face put "
        "back into the photo, 25 fps with the sound. One face from the front, mouth closed; at most 30 s; 7.8 s of "
        "speech in 42 s (quality 'full') or 17 s ('fast') on an RTX 5060 Ti. Trained on English and Nepali; with "
        "other languages let the user judge the lips. Longer than 30 s is cut after 30 s.\n\n"
        "SINGING (since 1.11.0): sing_with_voice(song_asset_id, voice_asset_id) sings an existing song again with the voice from "
        "a recording, a spoken one is enough; melody, lyrics and backing stay. Try 30 s first (start_s, end_s), let the user "
        "listen; loudness and room change afterwards within seconds. It writes no songs and needs one lead voice.\n\n"
        "ANIMATED FILM FROM PHOTOS (since 1.9.16): each person gets a character card with one of twelve styles "
        "(guide('studio') lists them; the project setting style covers the scenes too), cast_generate draws the main image "
        "from the photo and the views from the main image, studio_start_image puts several cards into one picture. A project "
        "at video_quality 'draft' renders only the first stage of every clip; studio_generate(final=True) finishes the "
        "approved ones from there, the same motion and sound in full quality, and swaps them into the edit.\n\n"
        "STUDIO: studio_* tools build a whole video in a project with two timelines: a composition of scenes "
        "(prompt, model, duration on the lanes video/voice/music/sfx) with markers, and an edit with real clips "
        "on V1/V2/A1/A2. From an idea: ask only what changes the plan (length, format, look, who speaks, music), "
        "plan one scene of 4-5 s per shot (up to 20 s at 1080p fit into 16 GB, 10 s into 8 GB) and show the plan; make start images first for people and recurring looks "
        "(FLUX 3 or Krea 2, batch_size=4, the same person via reference_asset_ids; photo-real ones end with 'The "
        "picture fills the whole frame from edge to edge.'), or put the project's character cards on the scene "
        "(params.characters, params.cast_views) and call studio_start_image, which picks the model that keeps them "
        "(their LoRA in Qwen-Image-2512, or their views as references in FLUX 3) "
        "and keeps the variant with the clean face; only the people the shot needs (every extra person costs face "
        "size), constructions named and then checked (a harness hanging next to a person is not 'strapped in'), and "
        "let the user choose; video scenes get "
        "params.image_asset_id and a one-paragraph present-tense prompt that names the motion, every moving background "
        "element and loud sounds; chain_from joins shots that continue each other. Then studio_estimate, "
        "studio_generate (wait=False for long runs, poll studio_get), check every take with view_asset and the "
        "take_checks in studio_get (motion and face size, since 1.9.0; slow_start since 1.9.1: the start stands still "
        "from the in-point, begin later in the edit; since 1.9.2 LTX-2.5 scenes with a start image get a lead-in of "
        "about 1.4 s that the edit skips, project setting lead_in_s) and regenerate "
        "misses with a new seed, edit.conform; export only when the user asks, many cut themselves; versions for TikTok, Instagram and Facebook with a post text: "
        "studio_social_package (nothing is posted, only the user approves; subtitles from the spoken lines and the platforms' safe areas included, "
        "or studio_command text.subtitles alone). Voice scenes: the prompt is the spoken text, params voice (description), voice_from (a "
        "scene id: same voice as its take; that scene is generated first), voice_asset_id/voice_text, accent (keep|remove, with a "
        "recording, since 1.10.1), language (code: 'en', 'de' ...); "
        "a voice scene takes the length of its take. Characters (studio_command character.add): a LoRA for the look "
        "(from_lora=<LoRA id> makes one from a LoRA the user trained or added, with its picture, description and "
        "strength; variant={of: <card id>, ...} makes one from another card: the same person in other clothes, the same "
        "car in another color, or a matching new one, see cast_generate; since 1.10.0 from_card={project, id} copies a finished "
        "card of another project with its pictures, LoRAs and voice, voice_card={project, id} only its voice, ids from "
        "studio_get of that project) plus a voice; image/video scenes list them in "
        "params.characters, voice scenes speak with params.character, and a video scene with params.audio_from "
        "(a voice scene) speaks that line with the character's voice while LTX-2.5 moves the lips. "
        "A scene added without model_id gets the best downloaded model of its lane (LTX-2.5, Qwen3-TTS, Stable "
        "Audio 3, Stable Audio Open), and studio_get lists 'hints' per scene (too long for this card's memory, "
        "a character without a start image, a prompt not in English, a voice line under a video with its own "
        "sound): follow them before generating. "
        "Markers of kind 'ai' that are not done are tasks from the user: do them and mark them "
        "done. Ten minutes made only of LTX-2.5 clips take about 3 hours at 720p on an RTX 5060 Ti; still images "
        "(about 20 s each) are much cheaper for narrated explainer videos.\n\n"
        "MUSIC VIDEO to the user's own song (read guide('music_video') first, the full recipe from a finished "
        "clip): studio_song(action='add', project_id=..., path=<the user's audio file>) uploads the song, lays it on "
        "A1, measures tempo, bars and the cut grid and starts splitting off the vocals; put every scene on whole grid "
        "units of 2-4 s (the 1.4 s lead-in is rendered on top). Scenes where someone sings with "
        "the mouth visible get params.song_sync=true (LTX-2.5 receives that part of the song plus the 1.4 s lead-in "
        "as its sound, lips, breath and head follow it; plan the face large: close-up or medium, eyes 70 px apart or "
        "more at 1080 rows); band, dance and action scenes get params.song_sync='backing' (the same excerpt without "
        "vocals, with a lead-in of 2.7 s so the hands are in time when the edit steps in; no other visible mouth sings "
        "along). Project setting music_first=true keeps "
        "effects under the music. After edit.conform the song-synced clips land muted under the song on A1 and fit. If the "
        "song is moved later, run studio_command('edit.song_sync'): it measures every clip's own sound against the song and "
        "shifts the in-point (a clip made for the song scores about 0.99; an in-point set by "
        "hand stays unless you pass clips=[id]). It compares sound, not the picture: when somebody drums out of time, "
        "generate that scene again with another seed. With a start image the Studio renders 1.4 s more (the lead-in "
        "the edit skips); the scene hints say when a scene is too long for the graphics memory (features.mp_frames: 16 GB "
        "hold 20 s at 1080p with DFR, 8 GB 10 s). On an AMD Radeon (health().hardware) make the project 1280x720 with video_quality 'standard' (the "
        "assistant does both; 5 s at 720p took about 6 minutes on an RX 9060 XT, a 1080p run crashed Windows) and keep "
        "the same scene lengths; estimate() is rough there, tell the user. Up to 1.9.4 song clips were rendered 1.33 s "
        "too long (the lead-in twice), which cost Radeons the most time. Use only songs "
        "the user may use; there is no model that sings, so the vocals always come from the user's song.\n\n"
        "WHOLE IN THE START IMAGE: everything the clip is about must be whole inside the start image; an object cut "
        "off by the frame edge gets invented by the video model as soon as it moves into view.\n\n"
        "START IMAGES WITH CARDS: give a scene only the cards of what is whole in the shot; for a close shot of a "
        "wheel, a hood, a window or a footwell a whole-vehicle card got pasted in as a miniature, and without it the "
        "vehicle was invented wrongly, so cut such start images from an approved picture or edit one with it as a "
        "reference. Write seat sides and directions as picture sides ('in the right half of the windscreen as seen "
        "from the camera'). For another format of an approved project (9:16 Shorts), cut a strip in the new aspect "
        "ratio around the subject from each approved start image and sharpen it with restore_image(sharpen only, "
        "scale 2) instead of generating anew; extending a close-up up and down repeated the subject. The other way "
        "round, a portrait photo for a wide film: studio_extend_image (since 1.11.0) keeps the photo and paints the "
        "sides that are missing.\n\n"
        "STRUCTURE FROM A TEMPLATE (since 1.11.0): when words do not give the pose, the composition, the driving "
        "direction or the shape of a vehicle, pass a sketch, a photo or a depth map from Blender as "
        "controlnet_image_asset_id (generate_image, or params of a Studio scene). Qwen-Image-2512 follows it; it takes no "
        "reference pictures beside it, so a face from a card is not kept: describe the person, or put the approved "
        "person in afterwards with FLUX 3 (fill an area with the card as reference). Needs the add-on "
        "qwen-image-2512-controlnet (3.5 GB). Leave controlnet_strength empty: 0.5 for a sketch, 0.8 for the others; a "
        "sketch at 0.8 comes out flat. About 2 minutes per image on an RTX 5060 Ti, 40 % more than without.\n\n"
        "GREEN SCREEN (since 1.9.3; settings and tips in guide('greenscreen')): for people the user filmed in front "
        "of green (or blue), greenscreen(...) keys "
        "them out and puts them on a background (generated from background_prompt with the active image model, or an "
        "own picture or video) with the light matched; CPU only, no AI touches the face. output='image' gives a start "
        "image (for LTX-2.5 with the original recording as audio_asset_id, lips follow it); output='video' keys the "
        "whole clip and keeps its sound (the real performance, 0.3 to 1 s per frame at 1080p, CPU). Describe the background with "
        "the same light and eye level as the recording; check the result with view_asset (hair edges, feet). Green "
        "clothes in front of green get keyed out too. With MiniMax H3 and its Pika Flex and Ripple LoRAs installed, "
        "output='ripple' (since 1.9.4) carries the composite of the frame at time_s over 3-5 s of the clip: the "
        "scene's light on the person, motion, timing and sound kept; H3 computes the picture anew at 1 MP (fine "
        "detail softer), about 11 min per 5 s on an RTX 5060 Ti; the H3 license applies (not in the EU, UK, South "
        "Korea or USA without a license of one's own), so ask the user first.\n\n"
        "SUBTITLES FROM A RECORDING (since 1.9.3): when the user brings their own dialogue or narration (any "
        "language, for example Turkish), lay the recording on an audio track (or use a video clip with sound) and call "
        "studio_transcribe(project_id, clip_id, language='tr' or 'auto'): Whisper large-v3 from the Audio area "
        "recognises it, every sentence goes with its own timing onto a subtitle text track (burned in on export) and "
        "into the SRT next to the export; the sound itself stays unchanged. Whisper can mishear names and rare words: "
        "show the lines to the user and fix them with text.update; corrections survive text.subtitles (rebuild after "
        "moving clips) and go into the SRT. For lip sync to such a recording, give LTX-2.5 the recording as "
        "audio_asset_id (the video follows the given sound, up to 20 s per clip).\n\n"
        "MODELS NOT IN THE CATALOG: add_model(source) looks at a folder or file on this computer or searches Hugging Face "
        "('krea 2', 'owner/repo') and says per file whether it runs here; add=True links a local file or downloads one "
        "(size and license to the user first). Catalog models are set up and tested, so prefer them.\n\n"
        "OWN LORAS: for a LoRA file the user trained or got elsewhere, add_lora(path) checks the .safetensors header "
        "(which model family it was trained on), copies the file into the model folder and assigns it, so it shows "
        "up for every model whose lora_bases contain its family; then pass it as loras=[{\"model_id\": ..., "
        "\"strength\": 0.8}] and put its trigger words into the prompt. If the header is not recognised, ask the "
        "user which model it was trained for and pass base=. update_lora changes the assignment (base, trigger, "
        "name, for Wan 2.2 A14B the expert).\n\n"
        "Always: choose the size to match the silhouette (standing figure portrait, vehicle "
        "landscape), use batch_size=4 when a choice is wanted, look at results at full "
        "resolution and check that every part is sensibly attached before passing them on."
)

def _client_name(ctx: Context | None) -> str:
    """Wie sich das Programm des Agenten meldet, klein geschrieben: „claude-code“, „codex-mcp-client“ …; sonst leer."""
    try:
        params = ctx.session.client_params if ctx else None
    except (AttributeError, ValueError):
        params = None
    info = getattr(params, "client_info", None) or getattr(params, "clientInfo", None)
    return str(getattr(info, "name", "") or "").lower()


class _Server(MCPServer):
    """Antwortet Codex so, dass sein Modell alles sieht (gemessen am 31.12.2026 mit Codex 0.180): Codex gibt die Regeln eines
    Servers (INSTRUCTIONS) nicht weiter, nur ihre ersten rund 250 Zeichen stehen in seiner Werkzeugliste. Und es zeigt den Text
    und structured_content, also jede Antwort doppelt, und kürzt sie dann ab rund 40 000 Bytes in der Mitte. Deshalb kommen die
    Regeln dort mit der ersten Antwort einer Verbindung, und jede Antwort kommt nur einmal."""

    async def call_tool(self, name: str, arguments: dict[str, Any], context: Context | None = None) -> Any:
        result = await super().call_tool(name, arguments, context)
        if "codex" not in _client_name(context) or not isinstance(result, CallToolResult) or result.is_error:
            return result
        state = getattr(getattr(context.session, "_connection", None), "state", {})
        first = not state.get("nvai_rules")
        state["nvai_rules"] = True
        content, data = list(result.content), result.structured_content
        if isinstance(data, dict) and all(isinstance(c, TextContent) for c in content):
            content = [TextContent(type="text", text="The answer is in structuredContent.")]
            data = {"read_first": INSTRUCTIONS, **data} if first else data
        elif first:
            content.insert(0, TextContent(type="text", text=f"Read first, the rules of this server:\n\n{INSTRUCTIONS}"))
        return result.model_copy(update={"content": content, "structured_content": data})


server = _Server("nvai", version="0.2.0", instructions=INSTRUCTIONS)


def _arg_texts(doc: str) -> tuple[str, dict[str, str]]:
    """Beschreibung ohne den Abschnitt „Args:“, dazu der Text je Parameter („width, height: …“ gilt für beide)."""
    lines = inspect.cleandoc(doc).split("\n")
    at = next((i for i, line in enumerate(lines) if line.strip() == "Args:"), None)
    if at is None:
        return "\n".join(lines), {}
    base = len(lines[at]) - len(lines[at].lstrip())
    texts: dict[str, list[str]] = {}
    names: list[str] = []
    end = at + 1
    for line in lines[at + 1:]:
        indent = len(line) - len(line.lstrip())
        if line.strip() and indent <= base:
            break  # „Returns:“ oder weiterer Text gehört wieder zur Beschreibung
        end += 1
        head = re.match(r"([a-z_0-9]+(?:(?:, | / )[a-z_0-9]+)*):\s*(.*)", line.strip()) if indent == base + 4 else None
        if head:
            names = re.split(r", | / ", head[1])
            for name in names:
                texts[name] = [head[2]]
        elif line.strip():
            for name in names:
                texts[name].append(line.strip())
    rest = "\n".join(lines[:at] + lines[end:]).strip()
    return rest, {name: " ".join(x for x in parts if x) for name, parts in texts.items()}


# Parameter, die in vielen Werkzeugen gleich sind und in der Beschreibung nicht einzeln stehen
_COMMON_ARGS = {
    "ignore_busy_gpu": "True only after the user agreed although another program uses the graphics card.",
    "seed": "For reproducible results; empty = random.",
    "wait": "False = return at once with pending=true and the job_id, then job_status(job_id, wait_s=600).",
    "project_id": "The Studio project, from studio_projects() or studio_create().",
    "scene_id": "The scene, from studio_get().",
    "character_id": "The character card, from studio_get() (characters).",
}


def _tool(reads: bool = False, plain: bool = False) -> Any:
    """Wie server.tool(), nur stehen die Texte unter „Args:“ beim jeweiligen Parameter im Schema statt am Ende der
    Beschreibung (seit 1.9.16): Dort schnitt Claude Code bei generate_video ab, und chain_asset_id, guide_asset_id, wait
    und fünf weitere Parameter hatten für den Agenten keine Erklärung. reads: Das Werkzeug liest nur; ohne diese Angabe fragt
    Codex vor jedem Aufruf nach. plain: Die Antwort ist Text und kommt nicht noch einmal als structured_content."""
    def register(fn: Any) -> Any:
        text, args = _arg_texts(fn.__doc__ or "")
        hints = get_type_hints(fn)
        for name, help_ in {**_COMMON_ARGS, **args}.items():
            if name in hints:
                fn.__annotations__[name] = Annotated[hints[name], Field(description=help_)]
        hints_ = ToolAnnotations(read_only_hint=True, open_world_hint=False) if reads else None
        return server.tool(description=text, annotations=hints_, structured_output=False if plain else None)(fn)
    return register


NOT_RUNNING = ("NVAI-open is not running: nothing answers at {url}. Ask the user to start it (Start menu: NVAI-open), then "
               "call this tool again. No tool can start it.")
_found = False  # Adresse des Servers geprüft? Nach einem Verbindungsfehler wieder False.


class _Client(httpx.AsyncClient):
    """httpx.AsyncClient, der bei nicht laufendem Server sagt, was zu tun ist. Bis 1.9.16 las ein Agent nur „All connection
    attempts failed“ und wusste nicht, dass NVAI-open aus ist."""

    async def send(self, request: httpx.Request, **kw: Any) -> httpx.Response:
        global _found
        try:
            return await super().send(request, **kw)
        except httpx.ConnectError as e:
            _found = False
            raise httpx.ConnectError(NOT_RUNNING.format(url=API), request=request) from e


async def _answers(url: str) -> bool:
    try:
        async with httpx.AsyncClient(timeout=3.0) as c:
            r = await c.get(f"{url}/api/version")
        return r.status_code == 200 and r.json().get("name") == "NV-AI"
    except (httpx.HTTPError, ValueError, AttributeError):
        return False


async def _find_server() -> None:
    """Aus dem Repo gestartet, und auf dem eigenen Port läuft nichts: die installierte Fassung auf diesem Rechner nehmen.
    Der eigene Port geht vor, ebenso NVAI_API_URL und NVAI_PORT. Beide Ports zugleich fragen: Windows braucht für einen Port,
    an dem nichts läuft, zwei Sekunden."""
    global API, _found, _server_asset_dir
    other = None if IN_SERVER or os.getenv("NVAI_API_URL") or os.getenv("NVAI_PORT") else config.other_port()
    if other is not None:
        urls = [f"http://127.0.0.1:{config.API_PORT}", f"http://127.0.0.1:{other}"]
        found = await asyncio.gather(*(_answers(u) for u in urls))
        url = next((u for u, ok in zip(urls, found) if ok), urls[0])
        if url != API:
            API, _server_asset_dir = url, None
    _found = True


async def _client() -> httpx.AsyncClient:
    if not _found:
        await _find_server()
    return _Client(base_url=API, timeout=60.0)


# Wie lange ein blockierender Aufruf wartet (seit 28.10.2026). Die Uhr fuer die Rechenzeit laeuft ab dem Start
# des Auftrags (started_at), nicht ab dem Absenden: Vorher zaehlte die Schlange mit, und nach 30 min gab das Werkzeug
# auf, obwohl der Server einem Videolauf 60 min laesst (jobs.py) und weiterrechnete. Wird es zu lang, kommt kein
# Fehler mehr, sondern der laufende Auftrag mit job_id zurueck (_pending), und job_status holt spaeter das Ergebnis.
RUN_LIMIT = 1800.0
RUN_LIMIT_VIDEO = 3600.0 + 300.0  # Zeitgrenze des Servers fuer ComfyUI plus Laden, Speichern, Anhaengen
QUEUE_LIMIT = 3600.0
FINISHED = ("done", "error", "cancelled")

# Manche Agenten geben ein Werkzeug selbst auf: Codex nach 300 s, die Gemini CLI nach 600 s (ihre Vorgaben im Dezember 2026).
# Kurz davor kommt dort der laufende Auftrag zurueck (_pending) statt eines Abbruchs, auf den hin der Agent neu absetzt.
CLIENT_LIMIT = (("codex", 270.0), ("gemini", 570.0))
# So viele Bytes einer Antwort kommen dort sicher ganz an: Codex kürzt ab 10 000 Tokens (rund 40 000 Bytes) in der Mitte, die
# Gemini CLI ab 40 000 Zeichen (gemessen bzw. nachgelesen am 31.12.2026). Lange Themen von guide() kommen dort in Teilen.
CLIENT_BYTES = (("codex", 30_000), ("gemini", 34_000))


def _limit(ctx: Context | None, table: tuple[tuple[str, float], ...]) -> float:
    name = _client_name(ctx)
    return next((limit for key, limit in table if key in name), math.inf)


def _patience(ctx: Context | None) -> float:
    """Wie lange das Programm des Agenten auf ein Werkzeug wartet, in Sekunden; inf ohne bekannte Grenze."""
    return _limit(ctx, CLIENT_LIMIT)


async def _get_job(c: httpx.AsyncClient, job_id: str) -> dict[str, Any]:
    """Der Auftrag vom Server. Gibt es ihn nicht mehr (im Verlauf geloescht), ein beendeter Auftrag mit Meldung, damit
    das Werkzeug sagt, was passiert ist, statt an einem fehlenden Feld zu scheitern."""
    r = await c.get(f"/api/jobs/{job_id}")
    if r.status_code == 404:
        return {"id": job_id, "status": "error", "progress": 0.0, "stage": "",
                "error": "The job no longer exists (deleted from the history)."}
    r.raise_for_status()
    return r.json()


def _detail(r: httpx.Response) -> str:
    """Die Meldung einer Fehlerantwort des Servers (FastAPI: {"detail": …})."""
    try:
        detail = r.json().get("detail")
    except ValueError:
        detail = None
    return str(detail or f"HTTP {r.status_code}")


async def _wait_for_job(job_id: str, ctx: Context | None = None, run_limit: float = RUN_LIMIT,
                        queue_limit: float = QUEUE_LIMIT) -> dict[str, Any]:
    """Wartet, bis der Auftrag fertig ist. Laeuft er laenger als run_limit oder wartet er laenger als queue_limit
    in der Schlange, kommt der unfertige Auftrag zurueck (status queued/running); der Server rechnet weiter."""
    loop = asyncio.get_running_loop()
    begin, patience = loop.time(), _patience(ctx)
    last_progress = -1.0
    async with await _client() as c:
        while True:
            job = await _get_job(c, job_id)
            if ctx and job["progress"] != last_progress:
                last_progress = job["progress"]
                await ctx.report_progress(job["progress"], 1.0)
            if job["status"] in FINISHED or loop.time() - begin > patience:
                return job
            if job.get("started_at"):
                if time.time() - job["started_at"] > run_limit:
                    return job
            elif loop.time() - begin > queue_limit:
                return job
            await asyncio.sleep(POLL_INTERVAL)


def _pending(job: dict[str, Any]) -> dict[str, Any]:
    """Antwort fuer einen Auftrag, der noch laeuft oder wartet: kein Fehler, damit Claude ihn nicht neu absetzt."""
    started = job.get("started_at")
    return {
        "ok": True,
        "pending": True,
        "job_id": job["id"],
        "status": job["status"],
        "progress": round(job.get("progress") or 0.0, 3),
        "stage": job.get("stage", ""),
        "elapsed_s": round(time.time() - started) if started else 0,
        "hint": "Not finished yet; it keeps running on the server and its result lands in the history. Do not "
                "submit it again: call job_status(job_id) (wait_s up to 600) until status is done.",
    }


# Asset-Ordner des Servers: Ein über stdio gestartetes MCP kann einen anderen Datenordner haben als der Server (aus dem
# Repo gestartet, während die Installation oder ein Testserver mit NVAI_DATA_DIR rechnet); Pfade aus dem eigenen
# config.ASSET_DIR zeigten dann ins Leere. Deshalb einmal beim Server nachfragen (GET /api/settings/folders, dieselbe
# Angabe wie „Modelle → Speicherorte“). Das MCP über HTTP läuft im Server selbst (main._McpHttp setzt IN_SERVER) und
# nimmt wie bisher config.ASSET_DIR.
IN_SERVER = False
_server_asset_dir: Path | None = None


async def _asset_dir() -> Path:
    """Wo der Server seine Dateien ablegt; antwortet er nicht, der eigene Ordner (und beim nächsten Mal neu gefragt)."""
    global _server_asset_dir
    if IN_SERVER:
        return config.ASSET_DIR
    if _server_asset_dir is None:
        try:
            async with await _client() as c:
                r = await c.get("/api/settings/folders")
            info = r.json() if r.status_code == 200 else {}
            found = info.get("assets_dir") or (str(Path(info["data_dir"]) / "assets") if info.get("data_dir") else "")
            if found:
                _server_asset_dir = Path(found)
        except (httpx.HTTPError, ValueError, AttributeError):
            pass
    return _server_asset_dir or config.ASSET_DIR


async def _asset_paths(assets: list[dict[str, Any]]) -> list[str]:
    base = await _asset_dir()
    return [str(base / a["filename"]) for a in assets]


async def _model_family(kind: str, model_id: str | None) -> str | None:
    """Familie des gewählten, sonst des aktiven Modells (für die Prompt-Hinweise); None, wenn sie sich nicht klären lässt."""
    try:
        async with await _client() as c:
            if not model_id:
                model_id = ((await c.get("/api/health")).json().get("active_models") or {}).get(kind)
            models = (await c.get("/api/models", params={"kind": kind})).json() if model_id else []
        return next((m.get("family") for m in models if m["id"] == model_id), None)
    except Exception:  # noqa: BLE001 -- nur ein Hinweis, der Clip ist schon fertig
        return None


def _gpu_busy(r: httpx.Response) -> dict[str, Any] | None:
    """409 gpu_busy (seit 1.9.11): ein fremdes Programm belegt die GPU. Der Agent soll den Nutzer fragen, nicht selbst
    entscheiden."""
    if r.status_code != 409:
        return None
    try:
        detail = r.json().get("detail")
    except ValueError:
        return None
    if not isinstance(detail, dict) or detail.get("code") != "gpu_busy":
        return None
    return {"ok": False, "gpu_busy": True, "error": detail.get("message"), "busy": detail.get("busy") or [],
            "hint": "Tell the user which program uses the GPU (name, PID, load, memory) and ask whether to close it "
                    "or to compute anyway. Only after the user agrees call again with ignore_busy_gpu=True. Never "
                    "end other programs yourself."}


async def _generate(path: str, payload: dict[str, Any], ctx: Context | None, wait: bool = True,
                    ignore_busy_gpu: bool = False) -> dict[str, Any]:
    """Job absetzen, auf das Ende warten, Ergebnispfade zurueckgeben.
    Gemeinsamer Kern von generate_image / _audio / _video. wait=False gibt gleich die job_id zurueck."""
    async with await _client() as c:
        r = await c.post(path, json=payload, params={"ignore_busy_gpu": "true"} if ignore_busy_gpu else None)
        busy = _gpu_busy(r)
        if busy is not None:
            return busy
        if r.status_code >= 400:
            return {"ok": False, "error": r.text[:500]}
        job = r.json()
    if not wait:
        return await _with_eta(_pending(job), job)

    run_limit = RUN_LIMIT_VIDEO if path.endswith("/video") else RUN_LIMIT
    return await _job_output(await _wait_for_job(job["id"], ctx, run_limit))


async def _job_output(job: dict[str, Any]) -> dict[str, Any]:
    """Ergebnis eines Auftrags wie bei den generate_*-Werkzeugen: Pfade, IDs, Seed, Beschreibung."""
    if job["status"] not in FINISHED:
        return await _with_eta(_pending(job), job)
    if job["status"] != "done":
        out = {"ok": False, "job_id": job["id"], "error": job.get("error") or job["status"]}
        state = job.get("resume") or {}
        if state.get("retry"):
            # Seit 1.6.0: abgebrochen, abgestürzt oder fehlgeschlagen -> resume_job statt neu abschicken
            out["resumable"] = True
            out["saved_stages"] = state.get("stages") or []
            if job.get("interrupted"):
                out["interrupted"] = True
            out["hint"] = ("call resume_job(job_id): it continues after the last saved stage" if state.get("stages")
                           else "call resume_job(job_id) to run it again with the same settings and seed")
        return out

    async with await _client() as c:
        assets = (await c.get(f"/api/jobs/{job['id']}/assets")).json()

    first = assets[0] if assets else {}
    meta = first.get("meta", {})
    out = {
        "ok": True,
        "job_id": job["id"],
        "files": await _asset_paths(assets),
        "asset_ids": [a["id"] for a in assets],
        "urls": [f"{API}{a['url']}" for a in assets],
        "kind": first.get("kind"),
        "folder": first.get("folder", ""),
        "seed": meta.get("seed"),
        "model_id": first.get("model_id"),
    }
    # Verlustfreie Kopien der Videos (FFV1/MKV, meta.master): Ausgangsmaterial fuer Schnitt und Export
    masters = [a["meta"]["master"] for a in assets if (a.get("meta") or {}).get("master")]
    if masters:
        base = await _asset_dir()
        out["lossless_files"] = [str(base / name) for name in masters]
    # FLUX 3: die Bildbeschreibung, die der Upsampler aus dem Prompt gemacht hat. Stimmt
    # am Bild etwas nicht, zeigt sie, ob es schon in der Beschreibung fehlte.
    if meta.get("caption"):
        out["caption"] = meta["caption"]
    if meta.get("singing"):  # Gesang (seit 1.11.0): Tonlage, Zeilen und wie sauber sie sitzen
        out["singing"] = {k: meta["singing"].get(k) for k in ("song", "voice", "shift", "passes", "lines", "mark", "voice_db", "room")}
    if meta.get("ignored"):  # seit 1.9.16: Angaben, die dieses Modell nicht umsetzt (list_models: features.fixed)
        out["ignored"] = meta["ignored"]
    # INT8-Attention mit Beleg (seit 1.8.3): ran, int8_calls (Aufrufe des Kerns), pytorch_calls, errors, error
    if meta.get("int8_attention_check"):
        out["int8_attention"] = meta["int8_attention_check"]
    if meta.get("own_kernels"):  # seit 1.19.0: rechneten die eigenen Rechenkerne (Triton)? steps, decode, why oder off
        out["own_kernels"] = meta["own_kernels"]
    # Bewertete Takes (Chatterbox, seit 1.9.8): der beste zuerst, mit Stimmähnlichkeit und Wortprüfung
    if meta.get("rank") is not None:
        paths = out["files"]
        ranked = sorted(zip(assets, paths), key=lambda ap: (ap[0].get("meta") or {}).get("rank") or 99)
        out["takes"] = [{"asset_id": a["id"], "file": f, **{k: (a.get("meta") or {}).get(k) for k in (
            "rank", "similarity", "words_ok", "heard", "seconds", "seed")}} for a, f in ranked]
        if meta.get("voice_reference"):
            out["voice_reference"] = meta["voice_reference"]
        if meta.get("computed_on"):  # seit 1.9.10: die Karte konnte einen Schritt nicht rechnen
            out["computed_on"], out["computed_on_reason"] = meta["computed_on"], meta.get("computed_on_reason")
        out["hint"] = ("takes[0] measured best (right words first, then the most similar voice); let the user listen "
                       "to the first two before using one")
    # Mehrere Fassungen: der Nutzer wählt im Vergleichsfenster (seit 1.9.15; Nutzer 22.12.2026: „es soll auch für die mcp
    # agents vorgeschlagen werden“); eine nachbearbeitete Fassung gegen ihr Original
    seen = [a for a in assets if a.get("kind") in ("image", "video") and not (a.get("meta") or {}).get("cutout_for")]
    if len(seen) > 1:
        out["hint"] = ("several versions: look at each with view_asset, then let the user compare and choose with "
                       "ask_user_choice(title, groups=asset_ids) before you build on one")
    elif seen and meta.get("source_asset_id") and "hint" not in out:
        out["hint"] = (f"let the user compare it with the version before: ask_user_choice(title, groups=[{{'candidates': "
                       f"['{seen[0]['id']}'], 'compare': ['{meta['source_asset_id']}']}}])")
    return out


# Wofür eine typische Zeit gilt (hardware.MODEL_REF, estimate._TASK), in Worten für die Antworten des MCP
_TASK_LABEL = {
    "image_1024": "one image at 1024x1024", "image_1mp": "one image at 1 MP", "image_512": "one draft at 512x512",
    "video_5s_1080": "a 5 s clip at 1920x1088", "video_5s_560": "a 5 s clip at 1280x560",
    "video_5s_720": "a 5 s clip at 1280x720", "video_5s_768": "a 5.2 s clip at 1344x768",
    "video_5s_480": "a 5 s clip at 864x480", "video_2s_480": "a 2 s clip at 832x480",
    "sfx_6s": "a 6 s sound", "music_60s": "60 s of music", "song_30s": "30 s of a song", "line": "one spoken line", "mesh": "one 3D model",
    "upscale_5s": "a 5 s video doubled from 1024x576",
}
# Aufträge, die estimate.py schätzen kann (Art des Auftrags wie in /api/jobs)
_JOB_KIND = {"image": "txt2img", "video": "txt2video", "audio": "txt2audio", "speech": "tts", "3d": "img23d",
             "restore": "restore", "upscale_video": "video_upscale", "expand_prompt": "expand_prompt",
             "talking_photo": "talking_photo", "recompute_face": "face_fix", "edit_video": "video_edit",
             "finalize_video": "video_finalize", "singing": "singing"}
_SOURCE_NOTE = {
    "history": "measured on this computer (median of comparable runs of this model)",
    "estimate": "a reference measurement on an RTX 5060 Ti 16 GB, scaled to this card with its data-sheet throughput",
    "rough": "extrapolated from another setting or card class: it can be off by half, say so",
    "unknown": "no figure for this model or card",
}


def _hardware_brief(dev: dict[str, Any]) -> dict[str, Any]:
    """Die rechnende Karte für Agenten: wie sie rechnet und worauf die Zeiten dort beruhen (hardware.profile)."""
    path = dev.get("path")
    how = {"fp4": "NVIDIA, NVFP4 in hardware (RTX 50): use the -nvfp4 versions",
           "int8": "NVIDIA, INT8 (RTX 20 to 40): use the -int8 versions; LTX-2.5 on RTX 30/40 with up to 16 GB as "
                   "-w4a8 (list_models marks it)",
           "fp16": "NVIDIA, FP16",
           "fp32": "NVIDIA without tensor cores (GTX 16): images and video with the GGUF models through the Vulkan "
                   "engine, audio and speech with CUDA; the INT8 models would take an hour per image",
           "amd": "AMD Radeon through ROCm (experimental): use the versions list_models marks as recommended",
           "vulkan": "Vulkan engine (stable-diffusion.cpp), no CUDA or ROCm: use the models list_models marks as "
                     "recommended; rows with unusable=true do not run on this card",
           "apple": "Apple silicon"}.get(path or "")
    if dev.get("cpu_mode") and path != "vulkan":
        how = "no card PyTorch can compute on: everything would run on the processor"
    if not dev.get("name"):
        basis, note = "none", "No graphics card detected: there are no time estimates."
    elif dev.get("cpu_mode") and path != "vulkan":
        basis, note = "none", "No time estimates on the processor."
    elif path == "vulkan":
        basis = "rough"
        note = ("Times come from measurements per card class times a factor for this card: rough. Expect minutes "
                "per image and far longer per video.")
    elif dev.get("catalog_id") == "rtx-5060-ti-16":
        basis, note = "measured", "Times were measured on this card model."
    elif dev.get("vendor") == "amd":
        basis = "rough"
        note = ("Times are reference measurements (RTX 5060 Ti 16 GB) scaled with the data sheet and an allowance "
                "for ROCm: rough, they can be off by half. After two runs of a model, estimate() answers from "
                "this computer's own runs (source 'history').")
    elif dev.get("speed") and not dev.get("uncertain"):
        basis = "scaled"
        note = ("Times are reference measurements (RTX 5060 Ti 16 GB) scaled with this card's data-sheet "
                "throughput. After two runs of a model, estimate() answers from this computer's own runs.")
    else:
        basis = "rough"
        note = "This card is not in the hardware catalog (or its figures are uncertain): times are rough."
    return {"name": dev.get("name"), "vendor": dev.get("vendor"), "vram_gb": dev.get("vram_gb"), "computes": how,
            "speed_vs_reference": dev.get("speed"), "reference": dev.get("reference"),
            "int8_attention": bool(dev.get("int8_attention")), "time_basis": basis, "time_note": note}


async def _with_eta(out: dict[str, Any], job: dict[str, Any]) -> dict[str, Any]:
    """Zum wartenden oder laufenden Auftrag die geschätzte Rechenzeit (POST /api/estimate mit seinen Angaben):
    estimate_s, estimate_source und, sobald er rechnet, remaining_s. Ohne Schätzung bleibt die Antwort unverändert."""
    if job.get("kind") not in _JOB_KIND.values():
        return out
    try:
        async with await _client() as c:
            r = await c.post("/api/estimate", json={"items": [{"kind": job["kind"], "params": job.get("params") or {}}]})
        item = (r.json().get("items") or [{}])[0]
    except (httpx.HTTPError, ValueError, KeyError, IndexError):
        return out
    if item.get("seconds") is None:
        return out
    out["estimate_s"] = round(item["seconds"])
    out["estimate_source"] = item.get("source")
    if job.get("started_at"):
        out["remaining_s"] = max(0, round(item["seconds"] - (time.time() - job["started_at"])))
    return out


@_tool(reads=True)
async def health() -> dict[str, Any]:
    """NVAI-open status: is the GPU backend running, which model is active, how full is the queue. 'hardware' names
    the card that computes, how it computes (computes), its speed against the reference card the times were measured
    on (speed_vs_reference; 1 = the same), whether it has INT8 attention, and how reliable time figures are there
    (time_basis: measured, scaled, rough or none, with time_note). For the time of a planned call use estimate().
    'gpu_now' (since 1.9.11, NVIDIA): load, power and memory right now; swapping=true means full load at low power,
    i.e. Windows has moved graphics memory into system RAM and the running job crawls (see free_vram).
    'gpu_busy' (since 1.9.11, checked fresh here, about 3 s): is the GPU free? free=false lists other programs that
    compute on the card or hold much of its memory (busy: name, pid, load_pct, vram_mb); 'others' also lists smaller
    users. Check it FIRST before any GPU work and tell the user when it is not free; NVAI-open itself refuses long
    video and Studio runs then (gpu_busy) until the user says to compute anyway. With two cards only programs on the
    card that computes count (since 1.16.0).
    'second_job' (since 1.16.0): what a second NVIDIA card (8 GB or more) works on beside current_job: speech, images, sounds,
    decoding finished LTX-2.5 clips, MiniMax H3 clips up to 5.4 s, or its share of a MOSS-Image picture (then the same id). A
    waiting job goes there only when that ends sooner. What it takes over is the user's choice, see compute_engine(second_card).
    'card_setup' (since 1.9.15): not null = the graphics card is another one than NVAI-open was set up for (kind setup),
    is no longer found (missing), has no driver (driver) or is new and already works (new: other models may suit it
    better, see list_models recommended). Pass 'title' and 'text' on to the user before any GPU work: with setup and
    missing, ComfyUI does not start until the user presses "Switch now" in the web interface (setup assistant, GPU menu
    or Models > Your hardware). Only the user starts that; it downloads up to 2.5 GB and restarts NVAI-open.
    'remote' (since 1.12.0): not null = images, videos and music compute on a server the user rents by the hour (name,
    connected, asleep); hardware, gpu_now and list_models then mean that server, and gpu_busy does not hold jobs back.
    others above 0 (since 1.12.3): another NVAI-open computes on the same server, a second PC for example; your jobs wait for it.
    asleep=true: it is stopped, the next job starts it by itself (a few minutes more, not an error). Voices, singing,
    talking photo, 3D and export stay on this PC, music too while the server has no audio model. The server costs money as
    long as it runs, and NVAI-open never stops it by itself: tell the user when the work is done. Only the user rents,
    registers, switches, stops or deletes it (Models > Remote GPU). Providers have rules, read guide("remote_gpu") before
    your first job there: Trooper.AI blocks a server for twelve hours after three starts from frozen within three hours, so
    NVAI-open never freezes one (since 1.12.2) and you never do either; it forbids port scans and may suspend accounts that
    delete or reset servers often. Collect the jobs and run them in one go, never start or stop it to try something out,
    and after a refused start compute on this PC instead of asking again. Pictures and voices of other people go there only
    with their consent."""
    async with await _client() as c:
        out = (await c.get("/api/health", params={"gpu": 1}, timeout=40.0)).json()
        try:
            out["hardware"] = _hardware_brief(((await c.get("/api/hardware")).json()).get("device") or {})
        except (httpx.HTTPError, ValueError):
            pass
        return out


@_tool()
async def free_vram(restart: bool = False) -> dict[str, Any]:
    """Frees graphics memory like "Free VRAM" in the web interface: ComfyUI and the voice, 3D and Jeveration workers
    unload their models. restart=True (since 1.9.11) also ends ComfyUI and the worker processes, so the next job starts
    fresh; if a GPU job is running, that happens between it and the next one (restart = "after_current_job").

    NVAI-open frees the memory of earlier models and stops idle workers by itself before a long video on cards with up
    to 16 GB. Call it by hand before a long run you start after other work on the card, or when health().gpu_now shows
    swapping between your own jobs (a fresh process alone did not stop the swapping in our measurements).

    Args:
        restart: True also ends ComfyUI and the worker processes.
    """
    async with await _client() as c:
        r = await c.post("/api/backend/free", json={"restart": bool(restart)})
        r.raise_for_status()
        return r.json()


@_tool()
async def compute_engine(engine: str | None = None, sdcpp_backend: str | None = None,
                         minimax_engine: str | None = None, vulkan_vram_gb: float | None = None,
                         second_card: list[str] | None = None, install: str | None = None) -> dict[str, Any]:
    """Reads or sets what computes images and videos (since 0.5.35; the same choice as Models -> Your hardware and
    the memory bar in the web interface). Call it without arguments to read the state.

    Args:
        minimax_engine: what computes MiniMax H3 (since 1.9.11): "auto" (ComfyUI on RTX 50 with more than 32 GB of
            system RAM, tela on RTX 30/40), "tela" or "comfyui"; measured on an RTX 5060 Ti both take the same time and
            continue each other's drafts. tela (sfumato-ai/tela, BUSL-1.1: free for private use and below USD 1M)
            is a C++/CUDA program that plans the graphics memory itself; it downloads once on the first MiniMax job
            (about 600 MB with ffmpeg). Ripple, Veda, FastH3, H3-Tiny and H3-Image stay in ComfyUI. `minimax` in the state shows
            the choice and what computes; it is missing on cards where tela does not run.
        engine: "auto" (ComfyUI where PyTorch runs on the card, i.e. NVIDIA or a Radeon with ROCm, otherwise
            stable-diffusion.cpp through Vulkan), "comfyui" or "sdcpp". With "sdcpp" the SDXL models and
            wan21-t2v-1.3b compute in stable-diffusion.cpp; every other model, and jobs with ControlNet, reference
            images or video LoRAs, stay in ComfyUI. On a Radeon RX 5000 or RX 6500/6400 (rocm_optional: true, since
            0.5.38) auto stays Vulkan with ComfyUI on the processor, and "comfyui" computes everything with ROCm on
            the card (experimental, unmeasured on these cards; ComfyUI restarts on the switch).
        sdcpp_backend: "auto" (CUDA on NVIDIA, otherwise Vulkan), "cuda" or "vulkan".
        vulkan_vram_gb: how much graphics memory stable-diffusion.cpp may use through Vulkan (since 1.9.15). 0 = automatic,
            the default: `vulkan_vram.recommended_gb` in the state, worked out before every job from the card's memory minus
            what other programs hold minus a reserve. A smaller number leaves room for other programs and makes large or
            long videos slower. `vulkan_vram` is null on cards where nothing computes through Vulkan.
        second_card: what a second NVIDIA card (8 GB or more) takes off the strongest one (since 1.16.0), any of "clips"
            (decodes finished LTX-2.5 clips while the strongest card computes the next one, and computes MiniMax H3 clips
            with tela), "jobs" (images, sounds, music and prompt expansion beside a long video), "text" (its language
            model expands the prompts for FLUX 3 and MOSS-Image, the next one ahead) and, since 1.17.0, "voice" (speaks every
            line, also beside a running video) and "split" (computes half of every MOSS-Image step while it has nothing else
            to do). [] = the second card rests. All
            are on by default. `second` in the state shows the choice; `second.text.missing` names the model whose small
            language model is not installed yet (download_model, ask first), without it FLUX 3 prompts stay on the main card.
            `second.clips.missing`: the second card lacks tela for MiniMax clips.
        install: "tela" downloads tela for the second card (about 600 MB, ask first); the main card keeps what it uses.

    Only the options listed in `engines` and `backends` run on this card. A missing program downloads on the first
    switch (Vulkan 30 MB, CUDA about 1 GB with its runtime): `install` shows the progress and `ready` turns true when
    it is done; until then ComfyUI computes. Measured on an RTX 5060 Ti 16 GB: SDXL 1024² ComfyUI 14-16 s, sd.cpp CUDA
    23 s, Vulkan 21 s; Wan 2.1 1.3B, 2 s of video, ComfyUI 122-128 s, CUDA 168 s, Vulkan 145 s. Leave it on auto
    unless the user wants to compare; the choice is the user's, so ask before switching.
    """
    async with await _client() as c:
        body = {k: v for k, v in (("engine", engine), ("sdcpp_backend", sdcpp_backend),
                                  ("minimax_engine", minimax_engine), ("vulkan_vram_gb", vulkan_vram_gb),
                                  ("install", install)) if v is not None}
        if install is not None and len(body) > 1:
            return {"ok": False, "error": "install: call it on its own, without another choice"}
        if second_card is not None:
            uses = ("clips", "jobs", "text", "voice", "split")
            unknown = sorted(set(second_card) - set(uses))
            if unknown:
                return {"ok": False, "error": f"second_card: {', '.join(unknown)} (possible: {', '.join(uses)})"}
            r = await c.put("/api/gpus", json={"second": {u: u in second_card for u in uses}})
            if r.status_code >= 400:
                return {"ok": False, "error": r.json().get("detail", r.text)}
        r = await (c.put("/api/engine", json=body) if body else c.get("/api/engine"))
        if r.status_code >= 400:
            return {"ok": False, "error": r.json().get("detail", r.text)}
        second = (await c.get("/api/gpus")).json().get("second") or {}
        return {**({"ok": True} if body or second_card is not None else {}), **r.json(),
                **({"second": second} if second.get("available") else {})}


@_tool(reads=True)
async def job_status(job_id: str, wait_s: int = 0, ctx: Context | None = None) -> dict[str, Any]:
    """State of a job, for generate_video(wait=False) or any tool that came back with pending=true.

    Done: the same result as the generate_* tool (files, asset_ids, seed, caption, lossless_files). Still queued or
    running: pending=true with status, progress (0-1) and stage, e.g. 'Pass 2/3 · Step 4/8'; the progress counts
    sampling passes equally, not time. For the time there are estimate_s (computing time estimated for this job on
    this card, with estimate_source as in estimate()) and, once it runs, remaining_s (estimate minus elapsed; 0 means
    it is overdue, not finished). Error or cancelled: ok=false with the reason.

    Args:
        job_id: The job_id from the earlier call.
        wait_s: Wait up to this many seconds (at most 600) for the job to finish before answering; 0 = answer
            right away. Saves polling: for a long video, call it with 300-600 until it is done.
    """
    async with await _client() as c:
        r = await c.get(f"/api/jobs/{job_id}")
        if r.status_code >= 400:
            return {"ok": False, "error": f"unknown job: {job_id}"}
        job = r.json()
    if wait_s > 0 and job["status"] not in FINISHED:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + min(wait_s, 600, _patience(ctx))
        async with await _client() as c:
            while job["status"] not in FINISHED and loop.time() < deadline:
                await asyncio.sleep(POLL_INTERVAL)
                job = await _get_job(c, job_id)
                if ctx:
                    await ctx.report_progress(job["progress"], 1.0)
    return await _job_output(job)


@_tool()
async def resume_job(job_id: str, wait: bool = False) -> dict[str, Any]:
    """Run a cancelled, crashed or failed job again: the same job id, settings and seed (since 1.6.0).

    Long videos (LTX-2.5, Wan 2.2 A14B) save each finished stage; after a crash, a power cut or a stop, the job
    continues after the last saved stage instead of starting over. job_status shows resumable=true and
    saved_stages for such a job. A job interrupted by a restart of NVAI-open carries interrupted=true; nothing resumes
    by itself (a job that crashed the computer would crash it again), so ask the user before resuming one you did not
    start in this conversation.

    Args:
        job_id: The job to run again.
        wait: Block until it is done (like generate_*); False returns right away with pending=true.
    """
    async with await _client() as c:
        r = await c.post(f"/api/jobs/{job_id}/resume")
        if r.status_code >= 400:
            try:
                detail = r.json().get("detail")
            except ValueError:
                detail = r.text
            return {"ok": False, "job_id": job_id, "error": detail or f"HTTP {r.status_code}"}
        job = r.json()
    if wait:
        return await job_status(job_id, wait_s=600)
    return _pending(job)


_MODEL_SHORT = ("id", "kind", "installed", "recommended", "commercial_ok", "typical_s", "family", "uploaded")
# So viel sieht ein Agent in einer Antwort; darüber legt Claude Code sie nur in eine Datei (gemessen am 27.12.2026)
_ANSWER_CHARS = 42_000


def _short_model(row: dict[str, Any]) -> dict[str, Any]:
    return {k: row[k] for k in _MODEL_SHORT if k in row}


def _fit_models(rows: list[dict[str, Any]], limit: int = _ANSWER_CHARS) -> list[dict[str, Any]]:
    """Ausführlich, was auf diesem Rechner zählt (erst das Empfohlene, dann das Installierte); wird es zu lang, kommt der Rest kurz."""
    size = [len(json.dumps(r, ensure_ascii=False, indent=2)) for r in rows]
    short = [_short_model(r) | {"short": True} for r in rows]
    small = [len(json.dumps(r, ensure_ascii=False, indent=2)) for r in short]
    if sum(size) <= limit:
        return rows
    left, full = limit - sum(small), set()
    for i in sorted(range(len(rows)), key=lambda n: (not rows[n].get("recommended"), not rows[n].get("installed"), n)):
        if size[i] - small[i] <= left:
            full.add(i)
            left -= size[i] - small[i]
    return [r if i in full else short[i] for i, r in enumerate(rows)]


@_tool(reads=True)
async def list_models(kind: str | None = None, detailed: bool = False, model_id: str = "") -> list[dict[str, Any]]:
    """All known models with installation status, size, VRAM requirement and license. Without kind you get a short overview of
    everything (id, kind, installed, recommended, commercial_ok, typical_s; since 1.12.4); name the kind you need for the full rows.

    Args:
        kind: 'image', 'audio', 'video', '3d', 'lora', 'speech' (Qwen3-TTS and Chatterbox for generate_speech), 'talking_photo'
            (TalkingHead for talking_photo), 'singing' (SoulX-Singer for sing_with_voice), 'upscale' (SeedVR2 for restore_image) or 'video_upscale' (RelayVSR
            for upscale_video);
            None = all kinds, short rows. LoRAs carry their family (which models they fit) and 'trigger' words for the prompt;
            LoRA files added from this computer (add_lora) carry uploaded=true. Models carry fits_vram and, where
            a time is known, typical_s with typical_for (what was timed) and typical_basis (measured on this card
            model, scaled from the reference card, or rough): the time of a typical call with the model's
            recommended settings on this card. For a specific call use estimate().
            license_parts names the parts loaded with a model (text encoder, VAE, LoRA) whose license differs
            from the model's own, e.g. Gemma Terms of Use for the text encoder of LTX-2.3: for commercial work
            every one of them counts, not only the model's license.
        detailed: Also return the description, pros and cons, features, and components: every part from another maker
            with its license, commercial (true, false or "region"), a link and a note. Recommended and installed models come
            first; rows with short=true were cut to the overview so that the answer stays readable (since 1.12.4).
        model_id: Only this model, with everything detailed gives (since 1.12.4).
    """
    async with await _client() as c:
        models = (await c.get("/api/models", params={"kind": kind} if kind else None)).json()
        try:
            typical = ((await c.get("/api/hardware")).json()).get("estimates") or {}
        except (httpx.HTTPError, ValueError):
            typical = {}
    if model_id:
        models, detailed = [m for m in models if m["id"] == model_id], True
        if not models:
            raise RuntimeError(f"No model {model_id!r}. list_models() names all ids.")
    out = []
    for m in models:
        row = {
            "id": m["id"], "name": m["name"], "kind": m["kind"],
            "installed": m["installed"], "runnable": m["runnable"],
            "favorite": m.get("favorite", False),
            "size_gb": m["size_gb"], "vram_gb": m["vram_gb"],
            "license": m["license"], "commercial_ok": m["commercial_ok"],
            "best_for": m["best_for"],
        }
        # Passt es in den Grafikspeicher dieser Karte, und wie lange braucht ein typischer Auftrag hier (hardware.py)
        fits = {"ja": "yes", "knapp": "tight", "nein": "offloads (larger than the free memory: it runs with the same result, weights are streamed in at every step)"}.get(
            m.get("fits_vram") or "")
        if fits:
            row["fits_vram"] = fits
        est = typical.get(m["id"])
        if est and est.get("seconds") is not None:
            row["typical_s"] = est["seconds"]
            row["typical_for"] = _TASK_LABEL.get(est.get("task") or "", est.get("task") or "")
            row["typical_basis"] = ("rough" if est.get("rough") else "measured on this card model"
                                    if est.get("measured") else "scaled from the reference card")
        if m.get("warning"):
            row["warning"] = m["warning"]
        # Empfehlung fuer die erkannte Grafikkarte (RTX 50: NVFP4, aeltere: INT8) und der
        # Hinweis, wenn ein Format auf dieser Karte nicht in Hardware rechnet.
        if m.get("recommended"):
            row["recommended"] = True
        if m.get("gpu_note"):
            row["gpu_note"] = m["gpu_note"]
        if m.get("lora_bases"):
            row["lora_bases"] = m["lora_bases"]
        if m["kind"] == "lora":
            row |= {"family": m["family"], "trigger": m.get("trigger", ""),
                    "source_url": m.get("source_url", "")}
            if m.get("uploaded"):   # vom Rechner hinzugefuegt (add_lora)
                row["uploaded"] = True
            if m.get("expert"):     # Wan 14B: high, low oder both
                row["expert"] = m["expert"]
        # Lizenzen der mitgeladenen Teile (seit 1.8.3, components.py): kurz, wo ein Teil anders lizenziert ist
        comps = m.get("components") or []
        diff = [c for c in comps if c.get("differs") or c.get("commercial") is not True]
        if diff:
            row["license_parts"] = "; ".join(
                f"{c['part_label']} {c['name']}: {c['license']}"
                + (f" (only with the add-on {c['optional']})" if c.get("optional") else "") for c in diff)
        if detailed:
            row |= {"description": m["description"], "pros": m["pros"], "cons": m["cons"],
                    "features": m.get("features", {})}
            if comps:
                row["components"] = comps
        out.append(row)
    if kind or detailed:
        return _fit_models(out)
    # Alle Zeilen ausführlich sind rund 58 000 Zeichen: mehr, als ein Agent in einer Antwort bekommt (Claude Code legt sie dann nur
    # in eine Datei, 27.12.2026). Ohne kind deshalb die Übersicht
    return [_short_model(row) for row in out]


@_tool()
async def delete_model(model_id: str) -> dict[str, Any]:
    """Deletes a model's files from disk and frees the space.

    Files that another installed model still needs (such as a shared text
    encoder) are kept.

    Args:
        model_id: ID from list_models().
    """
    async with await _client() as c:
        r = await c.delete(f"/api/models/{model_id}")
        if r.status_code >= 400:
            return {"ok": False, "error": r.json().get("detail", r.text)}
        return {"ok": True, **r.json()}


@_tool()
async def download_model(model_id: str, ctx: Context) -> dict[str, Any]:
    """Downloads a model from the catalog to the local disk. Several GB, so this can take a while.

    Args:
        model_id: ID from list_models(), e.g. 'sdxl-base'.
    """
    async with await _client() as c:
        r = await c.post("/api/models/download", json={"model_id": model_id})
    if r.status_code >= 400:
        return {"ok": False, "model_id": model_id, "error": _detail(r)}
    result = await _wait_for_job(r.json()["id"], ctx, run_limit=3600.0)
    if result["status"] not in FINISHED:
        return {**_pending(result), "model_id": model_id}
    if result["status"] != "done":
        return {"ok": False, "error": result.get("error") or result["status"]}
    return {"ok": True, "model_id": model_id}


def _found_row(x: dict[str, Any], source: str) -> dict[str, Any]:
    """Eine geprüfte Datei für add_model: was sie ist, ob sie hier läuft und womit sie sich hinzufügen lässt"""
    row = {"source": source, "runs_here": bool(x.get("ok")), "what": x.get("verdict") or "", "kind": x.get("kind"), "size_gb": x.get("size_gb")}
    if x.get("based_on"):
        row |= {"workflow_of": x["based_on"], "also_downloads_gb": x.get("missing_gb") or 0}
    if x.get("added"):
        row["model_id"] = x["added"]
    return row


@_tool()
async def add_model(source: str, add: bool = False, loras: bool = False, ctx: Context = None) -> dict[str, Any]:
    """Finds and adds models or LoRAs that are not in the catalog: files on this computer, or from Hugging Face.

    Without add nothing is loaded or changed; it only reads file headers and says which files run here. A diffusion model on
    its own (a fine-tune of Qwen-Image, FLUX 3, Krea 2, MOSS-Image, Z-Image, Chroma, Wan, LTX-2.5) runs with the text
    encoder, VAE and settings of the catalog model built the same way; complete SDXL and SD 1.5 checkpoints run as they are.
    Prefer the catalog (list_models): those models are set up and tested.

    Args:
        source: One of
            - a folder or .safetensors file on this computer (full path): files stay where they are, nothing is copied;
            - search words, 'owner/repo' or a huggingface.co address: the best file of each repo is checked;
            - 'owner/repo/file.safetensors' as listed in a result.
        add: True adds this one file: links a local file, downloads one from Hugging Face. Several GB: tell the user size and
            license first and wait for a yes.
        loras: Search for LoRAs instead of models.

    Returns:
        files (source, runs_here, what, kind, size_gb, workflow_of) and in_catalog (catalog models that match, better than any
        file here), or with add ok and model_id for generate_*.
    """
    s = source.strip().strip('"')
    local = bool(re.match(r"^([a-zA-Z]:[\\/]|[\\/])", s))
    async with await _client() as c:
        if local:
            r = await c.post("/api/models/own/look", json={"path": s}, timeout=120)
            if r.status_code >= 400:
                return {"ok": False, "error": _detail(r)}
            files = r.json()["files"]
            if not add:
                return {"ok": True, "files": [_found_row(x, x["path"]) for x in files]}
            r = await c.post("/api/models/own/add", json={"path": s}, timeout=120)
            if r.status_code >= 400:
                return {"ok": False, "error": _detail(r)}
            got = r.json()
            if not got["installed"]:  # Text-Encoder oder VAE fehlen noch
                return await download_model(got["model_id"], ctx) | {"name": got["name"]}
            return {"ok": True, "model_id": got["model_id"], "name": got["name"]}
        parts = s.split("/")
        if s.lower().endswith(".safetensors") and len(parts) >= 3 and "huggingface.co" not in s:
            repo, file = "/".join(parts[:2]), "/".join(parts[2:])
            r = await c.get("/api/models/inspect", params={"repo": repo, "file": file}, timeout=60)
            if r.status_code >= 400:
                return {"ok": False, "error": _detail(r)}
            x = r.json()
            if not add:
                return {"ok": True, "files": [_found_row(x, s)]}
            if not x["ok"]:
                return {"ok": False, "error": x["verdict"]}
            info = (await c.get("/api/models/search", params={"q": repo, "limit": 1}, timeout=60)).json()
            body = {k: x.get(k) for k in ("repo", "file", "family", "workflow", "size_gb", "based_on", "second", "trigger")}
            body |= {"target": x.get("target") or "checkpoints", "kind": x.get("kind") or "image", "license": (info[0]["license"] if info else "") or None}
            r = await c.post("/api/models/download", json={k: v for k, v in body.items() if v is not None})
            if r.status_code >= 400:
                return {"ok": False, "error": _detail(r)}
            job = r.json()
        else:
            if add:
                return {"ok": False, "error": "add=True needs one file: 'owner/repo/file.safetensors' or a local path. Call it without add to list them."}
            r = await c.get("/api/models/search", params={"q": s, "limit": 20, **({"kind": "lora"} if loras else {})}, timeout=60)
            if r.status_code >= 400:
                return {"ok": False, "error": _detail(r)}
            found = [x for x in r.json() if loras or x["kind"] != "lora" or len(r.json()) == 1][:12]
            gate = asyncio.Semaphore(4)

            async def look(x: dict[str, Any]) -> dict[str, Any]:
                head = {"repo": x["repo"], "license": x["license"], "downloads": x["downloads"]}
                if x["catalog"]:
                    return head | {"in_catalog": [y["id"] for y in x["catalog"]], "runs_here": True}
                if not x["check"]:
                    return head | {"runs_here": False, "what": x["note"]}
                async with gate:
                    y = await c.get("/api/models/inspect", params={"repo": x["repo"], "file": x["check"]}, timeout=60)
                if y.status_code >= 400:
                    return head | {"runs_here": False, "what": _detail(y)}
                more = [f for f in x["files"] + [p["file"] for p in x["parts"] if p["kind"] in ("diffusion", "lora")] if f != x["check"]]
                return head | _found_row(y.json(), f"{x['repo']}/{x['check']}") | ({"other_files": more[:8]} if more else {})
            rows = list(await asyncio.gather(*(look(x) for x in found)))
            words = [w for w in re.split(r"[^a-z0-9.]+", s.lower()) if w]
            have = [x for x in (await c.get("/api/models")).json() if (x["kind"] == "lora") == loras and not x.get("custom")
                    and all(w in f"{x['id']} {x['name']}".lower() for w in words)]
            return {"ok": True, **({"in_catalog": [{"model_id": x["id"], "installed": x["installed"]} for x in have[:6]]} if have else {}),
                    "files": sorted(rows, key=lambda x: not x["runs_here"])}
    result = await _wait_for_job(job["id"], ctx, run_limit=3600.0)
    mid = (job.get("params") or {}).get("model_id") or ((job.get("params") or {}).get("entry") or {}).get("id")
    if result["status"] not in FINISHED:
        return {**_pending(result), "model_id": mid}
    if result["status"] != "done":
        return {"ok": False, "error": result.get("error") or result["status"]}
    return {"ok": True, "model_id": mid}


def _lora_row(m: dict[str, Any]) -> dict[str, Any]:
    row = {k: m.get(k) for k in ("id", "name", "family", "trigger", "best_for", "installed", "uploaded")}
    if m.get("expert"):
        row["expert"] = m["expert"]
    return row


@_tool()
async def add_lora(
    path: str,
    base: str | None = None,
    name: str = "",
    trigger: str = "",
    expert: str | None = None,
) -> dict[str, Any]:
    """Adds a LoRA file from this computer (e.g. one the user trained) and assigns it to its models.

    The file's header is checked first (only .safetensors; the header shows which model family it was trained
    on), then the file is copied into the model folder. Afterwards it is listed in list_models(kind='lora') and
    works with every image or video model whose lora_bases contain its family:
    generate_image(..., loras=[{"model_id": <id>, "strength": 0.8}]) with the trigger words in the prompt.
    Adding the same file again makes no second copy; it only gets the new details.

    Args:
        path: The local .safetensors file.
        base: LoRA family = which models take it: sdxl, sd15, qwenimage, zimage, flux1, wan-1.3b, wan-5b, wan-14b,
            ltx2, ltxv. None = as detected from the header. Needed when the header is not recognised (the
            answer then carries 'check' with a suggestion); ask the user what the LoRA was trained for. A family
            that no model here takes (e.g. FLUX.2 Klein on Windows) is refused.
        name: Display name; empty = the file name.
        trigger: Trigger words for the prompt; empty = from the file's metadata, if it has any.
        expert: Wan 2.2 A14B only: 'high', 'low' or 'both' (which expert gets it); None = from the file name.

    Returns:
        ok, model (id, name, family, trigger), existing (the same file was already there), check (what the
        header showed, models it runs with), warning (base differs from the header).
    """
    import struct

    p = Path(path)
    if not p.is_file():
        return {"ok": False, "error": f"file not found: {path}"}
    if p.suffix.lower() != ".safetensors":
        return {"ok": False, "error": "only .safetensors files can be added as a LoRA"}
    # Erst nur den Kopf pruefen lassen (wie die Weboberflaeche): eine falsche Datei wird gar nicht erst kopiert.
    with p.open("rb") as fh:
        first = fh.read(8)
        n = struct.unpack("<Q", first)[0] if len(first) == 8 else 0
        head = first + (fh.read(n) if 0 < n <= 64 * 1024 * 1024 else b"")
    async with await _client() as c:
        r = await c.post("/api/loras/inspect", params={"file_name": p.name}, content=head,
                         headers={"Content-Type": "application/octet-stream"})
        if r.status_code >= 400:
            return {"ok": False, "error": _detail(r)}
        check = r.json()
        if not check["lora"]:
            return {"ok": False, "error": check["verdict"], "check": check}
        if not base and not check["family"]:
            return {"ok": False, "check": check, "error": (
                f"{check['verdict']} Ask the user which model the LoRA was trained for and pass base= "
                f"(suggestion from the file's metadata: {check['suggested'] or 'none'}).")}
        if not base and not check["ok"]:
            # Erkannt, aber kein Modell nimmt diese Basis: gar nicht erst hochladen
            return {"ok": False, "check": check, "error": check["verdict"]}

        async def chunks():
            with p.open("rb") as fh:
                while block := await asyncio.to_thread(fh.read, 8 * 1024 * 1024):
                    yield block

        params = {"file_name": p.name, "family": base or "", "name": name, "trigger": trigger,
                  "expert": expert or ""}
        r = await c.post("/api/loras/upload", params=params, content=chunks(), timeout=None,
                         headers={"Content-Type": "application/octet-stream",
                                  "Content-Length": str(p.stat().st_size)})
    if r.status_code >= 400:
        return {"ok": False, "error": _detail(r), "check": check}
    data = r.json()
    out = {"ok": True, "model": _lora_row(data["model"]), "existing": data["existing"],
           "check": {k: check[k] for k in ("family", "verdict", "catalog")}}
    if data.get("warning"):
        out["warning"] = data["warning"]
    return out


@_tool()
async def update_lora(
    model_id: str,
    base: str | None = None,
    trigger: str | None = None,
    name: str | None = None,
    expert: str | None = None,
) -> dict[str, Any]:
    """Changes the assignment of a LoRA that was added by hand (add_lora) or from the search.

    The fixed catalog LoRAs keep their tested assignment. None leaves a field as it is.

    Args:
        model_id: The LoRA's id from list_models(kind='lora').
        base: LoRA family = which models take it (see add_lora).
        trigger: Trigger words for the prompt.
        name: Display name.
        expert: Wan 2.2 A14B only: 'high', 'low', 'both', or '' = from the file name.
    """
    body = {"family": base, "trigger": trigger, "name": name, "expert": expert}
    async with await _client() as c:
        r = await c.put(f"/api/loras/{model_id}", json=body)
    if r.status_code >= 400:
        return {"ok": False, "error": _detail(r)}
    return {"ok": True, "model": _lora_row(r.json())}


@_tool()
async def set_active_model(model_id: str) -> dict[str, Any]:
    """Sets the default model of its category.

    The category follows from the model: an image model becomes the default
    for generate_image, an audio model for generate_audio, and so on.

    Args:
        model_id: The model's id from list_models().
    """
    async with await _client() as c:
        r = await c.post("/api/models/active", json={"model_id": model_id})
        if r.status_code >= 400:
            return {"ok": False, "error": r.json().get("detail", r.text)}
        return {"ok": True, **r.json()}


@_tool()
async def generate_image(
    prompt: str,
    ctx: Context,
    negative_prompt: str = "",
    width: int | None = None,
    height: int | None = None,
    model_id: str | None = None,
    steps: int | None = None,
    cfg: float | None = None,
    sampler: str | None = None,
    scheduler: str | None = None,
    seed: int | None = None,
    batch_size: int = 1,
    hires: bool = False,
    hires_scale: float = 1.25,
    hires_denoise: float = 0.45,
    image_asset_id: str | None = None,
    denoise: float = 1.0,
    mask_asset_id: str | None = None,
    outpaint: list[int] | None = None,
    outpaint_fit: list[int] | None = None,
    controlnet_image_asset_id: str | None = None,
    controlnet_preprocess: str = "canny",
    controlnet_strength: float | None = None,
    controlnet_end: float = 1.0,
    reference_asset_ids: list[str] | None = None,
    reference_megapixels: float | None = None,
    upsample_prompt: bool | None = None,
    own_kernels: bool | None = None,
    loras: list[dict[str, Any]] | None = None,
    project_id: str | None = None,
) -> dict[str, Any]:
    """Generates an image locally on the GPU and returns file paths and asset IDs.

    Blocks until the generation is finished. Which parameters have an effect with the
    chosen model is listed in list_models(kind="image", detailed=True) under 'features'.

    QUALITY -- what helps most, in this order:
    1. The right model (see the server instructions): qwen-image-2512-nvfp4 for
       final assets and text, flux3-klein-nvfp4 for editing with reference images.
    2. Size to match the silhouette: figures 832x1216, vehicles landscape 1216x832,
       objects 1024x1024. More detail: Qwen native (e.g. 1328x1328, 1056x1584), FLUX 3
       up to 2048x2048 -- costs correspondingly more time.
    3. Prompt in full sentences, construction stated explicitly ("rope handles pass
       through drilled holes in the side boards"), text in quotation marks.
    4. batch_size=4 and take the best -- errors are a failure rate.

    Args:
        prompt: What should be created, in full English sentences. For FLUX 3 a short,
            complete request is enough -- the upsampler writes the long version.
            For Qwen, be detailed yourself: medium, subject, material, lighting, background.
        negative_prompt: Only has an effect with CFG > 1 (Qwen 50 steps, FLUX 3 Base), NOT
            with flux3-klein-nvfp4 and Lightning. Empty = model default (for Qwen the one
            from its model card). Style bans flatten the look.
        width, height: Resolution, a multiple of 16 (FLUX 3) or 8. Empty = the model's preselection for the best
            result (features.recommended.size: Qwen-Image-2512 native 1328x1328, FLUX 3 1440x1440, Krea 2 and
            MOSS-Image 1408x1408, HiDream-O1 2048x2048), otherwise 1024x1024; with image_asset_id (edit, rework,
            fill) the same number of pixels in that picture's aspect ratio. Give the size for the subject when it
            matters (standing figures portrait, vehicles landscape: features.sizes).
        model_id: Force a model; otherwise the active one.
        steps, cfg, sampler, scheduler: None = model default. Only change them if you
            know why -- karras and exponential make deformations worse.
        seed: For reproducible results.
        batch_size: Variants in one run, one model load instead of four.
        hires: Second pass on an upscaled latent (Qwen and older models).
            With FLUX 3, choose a larger size directly instead.
        hires_scale, hires_denoise: 1.25 and 0.45 are the safe values.
        image_asset_id: Existing image as a starting point (img2img, with denoise). With
            FLUX 3 it becomes the first reference instead.
        denoise: Only with image_asset_id: 0.3 gentle, 0.6 noticeable, 1.0 discards everything.
            Leave the seed free then; the source image's own seed is counted on by 1000 (grain).
        mask_asset_id: Only with image_asset_id: mask (white = generate anew, black =
            keep) as an uploaded asset. With denoise=1.0 this is inpainting. With
            flux3-klein-nvfp4 the server marks the area grey, lets FLUX 3 fill it from the
            prompt and puts back only the masked area, aligned (measured: a replaced sign kept
            its position and perspective, Qwen-Image-2512 painted it flat and frontal). With
            Qwen use the full model -- Lightning mostly just continues the surroundings.
            The prompt describes only what belongs in the masked area (the server puts "Fill
            the flat grey area ... Fill it with:" in front): a prompt for the whole picture
            came back as the whole scene in miniature inside the area (2 of 2). Keep masks tight.
            To put a person (or an object) into the area, add their portrait in
            reference_asset_ids and call them "the man from the second image" (since 1.9.2):
            described in words only, an inserted driver got a stranger's face 2 of 2 times; with
            the portrait he was recognisable 2 of 2. A fill that leaves grey behind is redone
            once with another seed. Leave room in the mask for what comes in: a standing person
            needs space above the head, a tight box cut it off. Since 1.9.2 the inserted area is
            matched to the colours around it (a repainted sky: 5.6 levels off without, 1.7 with).
        outpaint: Only with image_asset_id: extend the image beyond its edges,
            [left, top, right, bottom] in pixels (0-1024 each). width/height follow from
            image plus border; the server sets everything else. The prompt describes the
            whole extended picture. Use flux3-klein-nvfp4 (or another model with
            reference images): measured seamless, and the original stays pixel for pixel.
            Qwen-Image-2512 works via a mask but often paints the border as a separate
            scene with a hard edge at the old image border.
        outpaint_fit: Only with outpaint (since 1.11.0): scale the picture to [width, height] first, then
            add the borders. That way a portrait photo becomes a full 1920x1072 start image: outpaint_fit
            [733, 1072] with outpaint [593, 0, 594, 0]. For a Studio scene use studio_extend_image, which
            works this out from the project's format.
        controlnet_image_asset_id: Structure from a template (since 1.11.0): this picture sets where things are,
            the prompt says what they are. Only Qwen-Image-2512 takes it, with the add-on
            qwen-image-2512-controlnet (3.5 GB, Apache-2.0; ask before downloading); features.controlnet of the
            model says whether it is there. Not together with references, image_asset_id, mask or outpaint.
            The way to an exact pose, composition, driving direction or vehicle shape that words do not give.
        controlnet_preprocess: How the template is read: canny (outlines of a photo or drawing: shape, position
            and size; vehicles, buildings, objects), pose (photo with people: only their pose, hands included),
            sketch (dark strokes on a light background), none (already a control picture: depth map with near =
            bright, white lines on black, stick figures, a grey picture; for example rendered in Blender).
        controlnet_strength: How strictly the template holds. Leave it empty: 0.5 for a sketch, 0.8 for the others
            (measured). A sketch at 0.8 follows every stroke but looks flat and cut out; below 0.4 things move.
        controlnet_end: Share of the steps the template steers (1.0 = all). Lower it (0.6-0.8) when the result
            sticks too closely to a rough sketch.
        reference_asset_ids: FLUX 3: up to 10 image assets. Refer to them in the
            prompt as "the first image", "the second image": "Put the soldier from the first
            image into the trench from the second image" or "Replace the rope handles with
            iron handles; keep everything else unchanged". Others (features.references says how many):
            MiniMax H3-Image up to 16 as <Picture 1>, <Picture 2>, Qwen-Image 2.1 up to 10 as <image1>, <image2>
            (non-commercial license), Qwen-Image-Edit 3, the 4B FLUX.2 Klein 4. Since 1.9.16 NVAI-open
            translates between these names, so a prompt keeps working when you change the model. To edit one picture
            you can also pass it as image_asset_id: with these models it becomes the first reference.
        reference_megapixels: FLUX 3: size of each reference image in megapixels. None = the model's
            preset: 0.5 for new images made from references (start images; measured at 1920x1088 with
            three references 49 instead of 86 s for practically the same picture), 1.0 when editing,
            filling or extending, where the source image itself is the first reference (since 1.9.2).
        upsample_prompt: FLUX 3 only. None/True = upsampler on (BFL's recommendation).
        own_kernels: False = without this app's own compute kernels (features.own_kernels): as accurate, slower. Empty = on.
            False only if the prompt already is a full image description of 100-350 words.
            Bounding boxes: append a table to the end of the prompt, e.g. [{"id": "crate_1",
            "bbox": [top, left, bottom, right] on 0-1000, "desc": "..."}]. Do NOT cite the
            ids in the text as <crate_1> -- the upsampler does that, and the boxes stay
            fixed. A text that cites all ids counts as a finished description and goes to
            the model without the upsampler.
        loras: LoRAs as [{"model_id": "...", "strength": 0.8}]. Only installed LoRAs whose
            family fits the model: list_models(kind="lora") lists them, and each image or
            video model names the LoRA families it takes in 'lora_bases'. Put the LoRA's
            'trigger' words into the prompt. 0.6-1.0 is the usual strength.
        project_id: A Studio project (studio_projects): the results go straight into its folder instead of the
            History, e.g. start or reference images made for that project. Unknown project: error.

    Returns:
        files, asset_ids, seed, model_id, folder; for FLUX 3 also 'caption' -- the description
        the image was actually generated from.
    """
    payload = {
        "prompt": prompt, "negative_prompt": negative_prompt,
        "width": width, "height": height, "model_id": model_id,  # None: der Server füllt es (preselect.py)
        "steps": steps, "cfg": cfg, "sampler": sampler, "scheduler": scheduler,
        "seed": seed, "batch_size": batch_size,
        "hires": hires, "hires_scale": hires_scale, "hires_denoise": hires_denoise,
        "image_asset_id": image_asset_id, "denoise": denoise,
        "mask_asset_id": mask_asset_id,
        "outpaint": outpaint, "outpaint_fit": outpaint_fit,
        "controlnet_image_asset_id": controlnet_image_asset_id, "controlnet_preprocess": controlnet_preprocess,
        "controlnet_end": controlnet_end,
        # nur wenn gesetzt: Server bis 1.10.1 kennen hier kein null und lehnten sonst jedes Bild ab
        **({} if controlnet_strength is None else {"controlnet_strength": controlnet_strength}),
        "reference_asset_ids": reference_asset_ids or [],
        "reference_megapixels": reference_megapixels,
        "upsample_prompt": upsample_prompt, "own_kernels": own_kernels,
        "loras": loras or [],
        "project_id": project_id,
    }
    return await _generate("/api/generate/image", payload, ctx)


@_tool()
async def restore_image(
    ctx: Context,
    image_asset_id: str | None = None,
    image_path: str | None = None,
    repair: bool = True,
    repair_mode: str = "auto",
    colorize: bool = False,
    sharpen: bool = False,
    scale: float = 2.0,
    notes: str = "",
    batch_size: int = 2,
    megapixels: float | None = None,
    model_id: str | None = None,
    seed: int | None = None,
    project_id: str | None = None,
) -> dict[str, Any]:
    """Restores an old photo: removes damage, colorizes, sharpens -- each step can be switched on or off.

    Blocks until done. Steps run in this order; times measured on an RTX 5060 Ti with FLUX 3 Klein NVFP4:
    1. repair: FLUX 3 removes scratches, dust, cracks, stains, creases, tears and emulsion damage.
       repair_mode='thorough' takes the whole picture from FLUX: cracks, fine scratches, water stains and
       fading go (film grain partly stays), but faces can change with the seed -- one of two variants of a
       1911 portrait got a wider face, so compare the variants. 'gentle' keeps the photo's detail and faces
       at full resolution and only puts in the damage NVAI-open detects, plus FLUX's contrast and fading
       correction. It depends on the kind of damage: overall aging (water stains, crack networks, grain,
       fading) -> thorough; separate damage on an otherwise good photo (dust, scratches, tears, light
       leaks) -> gentle. 'auto' (default) decides that by asking FLUX 3's upsampler, which sees the photo,
       whether it shows water stains or crack networks (about 2.5 s; 20 of 21 test photos as expected, the
       one miss was a sharp glass plate with dust that got thorough); meta.repair.auto holds the choice.
       Measured on test photos with a known original (similarity at a quarter of the size): heavily aged
       0.601 untouched, 0.648 gentle, 0.689 thorough; lightly aged 0.921, 0.932 gentle, 0.911 thorough
       (it drew faces in a group photo differently). On real glass
       plates and a 1945 photo with a light leak gentle kept the sharpness, thorough came out softer.
       Works at 2 MP (capped at the photo's size); a 2-variant job took 70 s at 1 MP and 150 s at 2 MP.
       Small faces in group photos need the 2 MP.
    2. colorize: FLUX 3 colorizes, but only the color is taken over -- brightness, detail and resolution
       stay those of the photo (FLUX alone smoothed the skin and changed a smile). Put known colors into
       `notes` in English ("her dress is dark red with white dots, the car is pale turquoise"): measured
       on a photo with known colors, the color error fell by 40 %. About 40 s per variant.
    3. sharpen: SeedVR2 (Apache-2.0, list_models(kind='upscale')) sharpens, removes coarse grain (in a test
       even at scale 1, which also redrew the face a little; fine noise in calm areas stayed) and enlarges to
       photo size x `scale` (at most 16 MP): 1200x864 -> 3840x2770 in 18.5 s. It invents fine detail at
       strong enlargement.

    Args:
        image_asset_id: The photo as an asset (from list_assets or a previous result).
        image_path: Or a local image file (PNG, JPEG, WebP); it is uploaded first.
        repair: Remove damage.
        repair_mode: 'auto' (default), 'thorough' or 'gentle', see above.
        colorize: Colorize a black-and-white or sepia photo.
        sharpen: Sharpen and enlarge with SeedVR2 at the end.
        scale: Only with sharpen: enlargement relative to the photo, 1-4.
        notes: Optional English hints: colors, what to keep or remove ("remove the handwritten numbers").
        batch_size: Variants (1-4). With repair, look at the faces at full resolution and pick.
        megapixels: Working size of FLUX for the repair (0.5-4); None = 2.
        model_id: Editing model; None = FLUX 3 Klein.
        seed: For reproducible results.
        project_id: A Studio project (studio_projects): the results go straight into its folder instead of the
            History, e.g. start images or a voice line made for that project. Unknown project: error.

    Returns:
        files, asset_ids, seed. LICENSE: FLUX 3 output (repair, colorize) falls under the FLUX Kommunity
        License -- review before publishing; SeedVR2 is Apache-2.0.
    """
    if not image_asset_id and not image_path:
        return {"ok": False, "error": "image_asset_id or image_path is required"}
    if image_path and not image_asset_id:
        path = Path(image_path)
        if not path.is_file():
            return {"ok": False, "error": f"file not found: {image_path}"}
        async with await _client() as c:
            r = await c.post("/api/upload", files={"file": (path.name, path.read_bytes())}, timeout=120.0)
            if r.status_code >= 400:
                return {"ok": False, "error": r.text[:500]}
            image_asset_id = r.json()["id"]
    payload = {
        "image_asset_id": image_asset_id, "repair": repair, "repair_mode": repair_mode,
        "colorize": colorize, "sharpen": sharpen, "scale": scale, "notes": notes,
        "batch_size": batch_size, "megapixels": megapixels, "model_id": model_id, "seed": seed,
        "project_id": project_id,
    }
    return await _generate("/api/image/restore", payload, ctx)


@_tool()
async def finalize_video(
    ctx: Context,
    asset_id: str,
    lips: bool = True,
    project_id: str | None = None,
    wait: bool = True,
    ignore_busy_gpu: bool = False,
) -> dict[str, Any]:
    """Finishes a draft, or refines a finished MiniMax H3 clip once more.

    1. A draft (since 1.10.0, generate_video(draft=True), meta.quality 'draft'; LTX-2.5 and MiniMax H3): goes on from the
    draft's first stage (meta.latent) to the finished clip in the size the draft was ordered for (meta.draft): the same
    motion, framing and sound, only sharp. Measured on an RTX 5060 Ti: LTX-2.5, 5 s at 1920x1088 with DFR, 232 s;
    MiniMax H3, 5.2 s at 1920x1056, 191 s. If
    the draft's latent is gone, the clip is computed anew with the same settings and seed, which takes longer.
    2. A finished MiniMax H3 clip made with quality='refine' (since 1.9.15): the best picture for a take that is already
    approved. Only the second pass runs again, with the full steps of NVIDIA's refiner: finer skin, hair, fabric and
    background than the default. Motion, timing and sound stay. The full steps nearly freeze the mouth and the eyelids,
    so both are taken from the clip itself (lips=True, CPU only). Measured on an RTX 5060 Ti, 5.2 s at 1920x1056:
    4:07 min for the pass and about 40 s for the lips.
    Workflow: render several drafts, let the user choose with ask_user_choice, finish only the chosen ones, then show the
    clip before and after the same way. Never finish a draft the user has not seen when they are there to look.

    Args:
        asset_id: The clip (a generate_video result, a Studio take). In the Studio use studio_generate(final=True) for
            drafts; scenes[].finalize tells whether a finished MiniMax take can be refined: POST
            /api/studio/projects/{pid}/finalize with {scene_id} makes the result the chosen take (the old one stays).
        lips: MiniMax H3, case 2: take mouth and eyes from the clip. False only for clips without a visible face.
        project_id: A Studio project: the result goes into its folder. Without it, it lands next to the clip.
        wait: False returns the job_id at once; then job_status(job_id, wait_s=600).
        ignore_busy_gpu: True only after the user agreed although another program uses the GPU.

    Returns:
        files (MP4), asset_ids; the source clip stays, the result carries meta.finalized_from. MiniMax H3, case 2:
        meta.refine.way is 'full'; meta.refine.lips_error names the reason if the lips could not be carried over (the
        picture is still finished).
    """
    return await _generate("/api/video/finalize", {"asset_id": asset_id, "lips": lips, "project_id": project_id,
                                                   "ignore_busy_gpu": ignore_busy_gpu}, ctx, wait=wait)


@_tool()
async def upscale_video(
    ctx: Context,
    asset_id: str | None = None,
    video_path: str | None = None,
    detail: float = 1.0,
    model_id: str | None = None,
    seed: int | None = None,
    project_id: str | None = None,
    wait: bool = True,
    ignore_busy_gpu: bool = False,
) -> dict[str, Any]:
    """Doubles the width and height of a finished video with RelayVSR (Apache-2.0); sound and frame rate stay.

    Needs relayvsr-x2-int8 (list_models(kind='video_upscale'), 5.3 GB, ask before downloading) and ComfyUI 0.45 or
    later. Reads the lossless copy of a generated video when there is one. Measured on an RTX 5060 Ti, 5 s at 24 fps:
    1024x576 -> 2048x1152 in 38 s, 1920x1088 -> 3840x2176 (4K) in 104 s at up to 14.5 GB of video memory. About four
    times as sharp as plain enlarging; LTX-2.5 generated directly at 1080p was still a little finer. A real person's
    face lost likeness (720p clip upscaled: 0.70 SFace similarity, plain enlarging 0.75, native 1080p 0.77): for
    recognizable people render natively, or enlarge plainly. Still surfaces can twitch slightly every 15 frames (the model computes every 15th frame).
    Not recommended: on a clip with fast motion it rounded edges, oversharpened them, blurred objects and invented
    content. Do not offer it as the way to 1080p (generate at 1080p directly); run it only when the user asks for it.
    Limits per run: input at most 1920x1088; output pixels x frames at most 4K x 121 (1080p: 5 s, 1024x576: 17 s);
    longer videos must be cut first (in the Studio: split the clip).

    Args:
        asset_id: The video as an asset (list_assets, a generate_video result, a Studio take).
        video_path: Or a local video file; it is uploaded first.
        detail: 1 (default, measured) keeps all the redrawn detail, lower values blend towards plain enlarging.
        model_id: None = the active model of kind 'video_upscale'.
        seed: For reproducible results (default 42).
        project_id: A Studio project: the result goes into its folder. Without it the result lands next to the
            source video (same folder).
        wait: False returns the job_id at once; then job_status(job_id, wait_s=600).

    Returns:
        files (MP4, H.264 CRF 12), asset_ids; meta.master is the lossless copy (FFV1) the Studio export reads.
    """
    if not asset_id and not video_path:
        return {"ok": False, "error": "asset_id or video_path is required"}
    if video_path and not asset_id:
        path = Path(video_path)
        if not path.is_file():
            return {"ok": False, "error": f"file not found: {video_path}"}
        async with await _client() as c:
            r = await c.post("/api/upload", files={"file": (path.name, path.read_bytes())}, timeout=600.0)
            if r.status_code >= 400:
                return {"ok": False, "error": r.text[:500]}
            asset_id = r.json()["id"]
    payload = {"asset_id": asset_id, "detail": detail, "model_id": model_id, "seed": seed, "project_id": project_id}
    return await _generate("/api/video/upscale", payload, ctx, wait=wait, ignore_busy_gpu=ignore_busy_gpu)


@_tool()
async def talking_photo(
    ctx: Context,
    image_asset_id: str | None = None,
    image_path: str | None = None,
    audio_asset_id: str | None = None,
    audio_path: str | None = None,
    text: str = "",
    voice: str = "",
    voice_asset_id: str | None = None,
    voice_text: str = "",
    language: str = "auto",
    quality: str = "full",
    emotion: str | None = None,
    head_motion: float | None = None,
    gestures: bool = False,
    seed: int | None = None,
    speech_model_id: str | None = None,
    model_id: str | None = None,
    project_id: str | None = None,
    wait: bool = True,
    ignore_busy_gpu: bool = False,
    accent: str = "keep",
) -> dict[str, Any]:
    """Makes a portrait photo speak: lips, a slight head movement and blinking matching a speech recording, the face put
    back into the original photo, 25 fps with the sound (TalkingHead by Ampixa through audio.cpp and Vulkan, Apache-2.0;
    runs on any card, no ComfyUI).

    Give the speech either as a recording (audio_asset_id or audio_path: a generate_speech result, a sound file, a video
    with sound; at most 30 s) or as text: then the narrator voice speaks it first (text with voice = a one-sentence
    voice description, or voice_asset_id + voice_text to keep a voice), in the same job; the voice line is a result too.
    Best: one face, from the front, mouth closed, the face not tiny. Trained on English and Nepali; with other
    languages check the result (the user judges the lip sync; you cannot hear it). Needs talkinghead-ampixa
    (list_models(kind='talking_photo'), 0.4 GB, ask before downloading); audio.cpp (58 MB) loads itself the first time.
    Measured on an RTX 5060 Ti, photo 1920x1088: 7.8 s of speech in 42 s (quality "full") or 17 s ("fast"), plus about
    6 s per 5 s for the MP4 and the lossless copy.

    Args:
        image_asset_id: The photo as an asset (list_assets, a generate_image result).
        image_path: Or a local image file; it is uploaded first.
        audio_asset_id: The recording to speak.
        audio_path: Or a local sound or video file; it is uploaded first.
        text: Without a recording: what the photo says.
        voice: With text: the voice in one sentence (as in generate_speech).
        voice_asset_id: With text: keep the voice of this recording instead (voice_text = its exact words).
        voice_text: The exact words of voice_asset_id.
        accent: With voice_asset_id: "keep" (default) or "remove" the accent of the recording (as in generate_speech).
        language: Language of the text (auto, de, en, fr, es, it, pt, ru, zh, ja, ko).
        quality: "full" (default, the larger renderer) or "fast" (two to two and a half times as fast, slightly
            softer).
        emotion: neutral, happy, sad, angry, surprise, fear, disgust or contempt; None = as trained.
        head_motion: 0 to 2, how much the head moves; None = 1.
        gestures: True adds nods and tilts from the stress of the recording.
        seed: For reproducible motion (default 42).
        speech_model_id: With text: the speech model (None = the right one for language and voice: Qwen3-TTS for a
            description, Chatterbox for a recording or Turkish & co.).
        model_id: The TalkingHead model (None = the active one).
        project_id: A Studio project: the result goes into its folder. Without it the video lands next to the photo.
        wait: False returns the job_id at once; then job_status(job_id, wait_s=600).

    Returns:
        files (MP4, H.264 CRF 12, 25 fps, with the sound), asset_ids (the video first, then the voice line if one was
        made); meta.master is the lossless copy (FFV1) the Studio export reads.
    """
    async def upload(path_str: str) -> tuple[str | None, str | None]:
        path = Path(path_str)
        if not path.is_file():
            return None, f"file not found: {path_str}"
        async with await _client() as c:
            r = await c.post("/api/upload", files={"file": (path.name, path.read_bytes())}, timeout=600.0)
            if r.status_code >= 400:
                return None, r.text[:500]
            return r.json()["id"], None

    if image_path and not image_asset_id:
        image_asset_id, err = await upload(image_path)
        if err:
            return {"ok": False, "error": err}
    if not image_asset_id:
        return {"ok": False, "error": "image_asset_id or image_path is required"}
    if audio_path and not audio_asset_id:
        audio_asset_id, err = await upload(audio_path)
        if err:
            return {"ok": False, "error": err}
    if not audio_asset_id and not text.strip():
        return {"ok": False, "error": "audio_asset_id, audio_path or text is required"}
    payload = {"image_asset_id": image_asset_id, "audio_asset_id": audio_asset_id, "text": text, "voice": voice,
               "voice_asset_id": voice_asset_id, "voice_text": voice_text, "accent": accent, "language": language, "quality": quality,
               "emotion": emotion, "head_motion": head_motion, "gestures": gestures, "seed": seed,
               "speech_model_id": speech_model_id, "model_id": model_id, "project_id": project_id}
    return await _generate("/api/generate/talking-photo", payload, ctx, wait=wait, ignore_busy_gpu=ignore_busy_gpu)


@_tool()
async def sing_with_voice(
    ctx: Context,
    song_asset_id: str | None = None,
    song_path: str | None = None,
    voice_asset_id: str | None = None,
    voice_path: str | None = None,
    start_s: float = 0.0,
    end_s: float | None = None,
    vocals_only: bool = False,
    pitch: str = "original",
    quality: str = "best",
    voice_db: float = 0.0,
    room: float = 1.0,
    stems: bool = False,
    project_id: str | None = None,
    download_missing: bool = False,
    wait: bool = True,
    ignore_busy_gpu: bool = False,
) -> dict[str, Any]:
    """Sings an existing song again with the voice from a recording (since 1.11.0): melody, lyrics, phrasing, timing and
    backing stay, only the voice changes. In one job NVAI-open separates vocals and backing, takes reverb and echo off the
    vocals, converts the voice (SoulX-Singer SVC through audio.cpp and Vulkan, Apache-2.0, any card), renders six passes and
    keeps the cleanest one for every line, and mixes the song again at its old loudness.

    It does not write songs: there must be a song with singing in it. Best with one lead voice; choirs and second voices
    come out unclean. The voice sample may be spoken: 10 to 20 s, quiet room, one person. Checked with one English song; the
    maker names Chinese, English and Cantonese. You cannot listen: give the user the file (and the original) and let them
    judge; if a line sounds odd or strained, offer an octave lower or higher. Use only voices whose owners agreed; publishing needs the rights to
    the song.

    First try a section of 30 s (start_s, end_s), then the whole song. Measured on an RTX 5060 Ti: 30 s of a song in about
    110 s, 153 s in about 6.5 min (quality "fast": about 2 min). Separation, voice passes and settings are kept: another
    voice_db or room afterwards takes seconds, another voice needs no new separation. estimate("singing", {...}) knows that.
    The first time it needs one download of 2.1 GB (voice and separation): the answer says so
    (needs_download); ask the user, then call again with download_missing=True, which returns the download jobs.

    Args:
        song_asset_id: The song: music, an upload or a video with sound (list_assets).
        song_path: Or a local audio or video file; it is uploaded first.
        voice_asset_id: Who sings: one of the user's own voices (list_assets(kind='voice')) or another recording.
        voice_path: Or a local recording; it is uploaded first.
        start_s: Only a section: its start in seconds.
        end_s: Its end; None = to the end of the song (at most 10 minutes per job).
        vocals_only: True if the file is a vocal track without music: nothing is separated, the result has no backing.
        pitch: "original" (default: as in the song), "octave_down", "octave_up" or "auto" (the octave closest to the voice).
            Other distances would not fit the backing.
        quality: "best" (default, six passes) or "fast" (one pass, to listen quickly).
        voice_db: Voice louder or quieter than the measured default, -9 to 9 dB.
        room: Room and echo on the voice, 0 (dry) to 2; 1 = default.
        stems: True also stores the new voice and the backing as separate files.
        project_id: A Studio project: the result goes into its folder (then clip.add on A1, or studio_song for a music
            video). Without it the file lands next to the song.
        download_missing: True only after the user agreed: loads what is missing and returns the jobs.
        wait: False returns the job_id at once; then job_status(job_id, wait_s=600).

    Returns:
        files (FLAC, 48 kHz, 24 bit; the mix first, then voice and backing with stems=True), asset_ids, and singing: shift
        (semitones), lines and mark (deviation of the chosen lines from the melody, smaller is cleaner; about 0.2 to 0.35 is
        normal).
    """
    async def upload(path_str: str) -> tuple[str | None, str | None]:
        path = Path(path_str)
        if not path.is_file():
            return None, f"file not found: {path_str}"
        async with await _client() as c:
            r = await c.post("/api/upload", files={"file": (path.name, path.read_bytes())}, timeout=600.0)
            if r.status_code >= 400:
                return None, r.text[:500]
            return r.json()["id"], None

    async with await _client() as c:
        state = (await c.get("/api/singing")).json()
        if not state["ready"]:
            if not download_missing:
                return {"ok": False, "needs_download": True, "missing_gb": state["missing_gb"],
                        "downloading": [{"job_id": j["id"], "progress": j["progress"]} for j in state["jobs"]],
                        "error": f"The singing needs its model first ({state['missing_gb']} GB). Ask the user, then call again with "
                                 "download_missing=True." if not state["jobs"] else
                                 "The model for the singing is still loading; job_status(job_id) shows how far."}
            r = await c.post("/api/singing/setup")
            if r.status_code >= 400:
                return {"ok": False, "error": r.text[:500]}
            return {"ok": True, "pending": True, "downloading": [{"job_id": j["id"], "kind": j["kind"]} for j in r.json()],
                    "hint": "Wait with job_status(job_id, wait_s=600) for every job, then call sing_with_voice again."}
    if song_path and not song_asset_id:
        song_asset_id, err = await upload(song_path)
        if err:
            return {"ok": False, "error": err}
    if voice_path and not voice_asset_id:
        voice_asset_id, err = await upload(voice_path)
        if err:
            return {"ok": False, "error": err}
    if not song_asset_id or not voice_asset_id:
        return {"ok": False, "error": "a song (song_asset_id or song_path) and a voice (voice_asset_id or voice_path) are required"}
    payload = {"song_asset_id": song_asset_id, "voice_asset_id": voice_asset_id, "start_s": start_s, "end_s": end_s,
               "vocals_only": vocals_only, "pitch": pitch, "quality": quality, "voice_db": voice_db, "room": room, "stems": stems,
               "project_id": project_id}
    return await _generate("/api/generate/singing", payload, ctx, wait=wait, ignore_busy_gpu=ignore_busy_gpu)


@_tool()
async def character_sheet(
    ctx: Context,
    description: str = "",
    photo_asset_id: str | None = None,
    count: int = 2,
    project_id: str | None = None,
    seed: int | None = None,
    wait: bool = True,
    ignore_busy_gpu: bool = False,
) -> dict[str, Any]:
    """Paints character sheets for a video (since 1.8.5): a large close-up of the face on the left, four full-body
    views on the right (front, three-quarter, profile, back) on a plain light grey background, with FLUX 3 Image Klein
    at 1920 x 1280. The small faces are then recomputed from the close-up (their heads are only 90-140 px tall, and
    below ~150 px the pupils go missing), like recompute_face. Use the sheets as reference_asset_ids for
    minimax-h3-ref2va-int8 (one sheet per person, <Picture 1>, <Picture 2> ... in the prompt) or for start images.
    Measured on an RTX 5060 Ti: about 29 s per sheet plus about 47 s per face (three per sheet), so about 3 min per
    sheet. Let the user choose between the sheets; check the faces at full size.

    Args:
        description: Who is seen, in English: age, origin with facial features, hair, clothing and shoes ("a woman in
            her late twenties with pale northern European features, light freckles, long straight copper-red hair,
            a knee-length red wool coat over a black turtleneck, slim black trousers, black ankle boots"). Empty
            only with photo_asset_id.
        photo_asset_id: Optional frontal, sharp photo of the person; the face comes from it.
        count: Sheets to choose from, 1 to 4.
        project_id: A Studio project: the sheets go into its folder.
        wait: False returns the job_id at once; then job_status(job_id, wait_s=600).
    """
    payload = {"description": description, "photo_asset_id": photo_asset_id, "count": count,
               "project_id": project_id, "seed": seed}
    return await _generate("/api/generate/character-sheet", payload, ctx, wait=wait, ignore_busy_gpu=ignore_busy_gpu)


@_tool()
async def cast_generate(
    ctx: Context,
    project_id: str,
    character_id: str,
    role: str = "main",
    count: int | None = None,
    model_id: str | None = None,
    seed: int | None = None,
    prompt: str | None = None,
    wait: bool = True,
) -> dict[str, Any]:
    """Character sheets as cards in a Studio project (since 1.9.0; Generate -> "Character sheets" in the app): makes
    the images of one view of a card. A card is a Studio character with a kind: create it with studio_command
    "character.add" {name, kind: person|vehicle|prop|group, facts, description (English: looks, construction, every
    feature)}. facts (since 1.10.0) go into every prompt of the card and of its scenes: person {being: human | animal |
    creature, gender: male | female, age: years; stage: young | adult | old for animals and creatures}, vehicle {type, era,
    color, condition: new | clean | used | worn | broken, drive: left | right (steering wheel)}, prop {type, size,
    material, color, condition}, group {count, who: men | women | mixed | children, ages: young | adult | old | mixed,
    role}. Always give a person's gender and age: without them a father came out as a boy. Optional refs [asset ids] (a photo of the person, the chosen main image of a prop card), or from_lora
    <LoRA id> (since 1.9.15): then the main image is made with that LoRA in the model it fits (Qwen-Image-2512) and the
    other views in FLUX 3 from it.
    A new card from an existing one (since 1.10.0): "character.add" {variant: {of: <card id>, mode, change, look}, facts,
    name}. mode "same" (default) keeps face, hair and body (vehicle, prop: shape and parts) and changes what you say: change
    = "a blue raincoat and yellow rubber boots" (English), or for things facts {color, material, condition}; look = another
    card id, or {project, id}, whose clothes (colors, materials, wear) are taken over, with the posture and hands of its
    picture (check them); for a person without change and look the model suggests an outfit. mode "match" makes somebody or
    something else in the same look: change and facts say who or what; send no prompt of your own, FLUX 3 expands this one,
    or the new person wears exactly the same clothes.
    The base card needs a chosen picture and stays as it is; use this instead of writing "same woman, other
    jacket" into a new card. Then role "main" and the views as for any card; the main image is made from the pictures of
    the cards (a model with reference images, FLUX 3 recommended).
    A drawn or 3D animated look (since 1.9.16) is the project's style, not prompt work: studio_command project.update
    {style: anim3d | fairytale3d | comedy3d | painted | anime | cartoon | comic | watercolor | stopmotion | cgi | ink |
    film, style_text: own words, optional}; one card can differ (style_id, style = own words). With a photo in refs the
    main image redesigns that person in the style and keeps the likeness, the views and every scene follow; do not write
    the style into prompts yourself. A person's description must name the whole outfit down to trousers and shoes with
    colors, or each view invents its own: expand_prompt(target="describe", reference_asset_ids=[photo]) writes it.
    Flow measured in a music video: role "main" first (several candidates, choose one with studio_command
    "character.image" {id, image_id: its asset id, chosen: true}); then each other view on its own with the chosen main image as the
    first reference, never all views in one picture (heads came out 90-140 px there and the eyes broke). Roles:
    person main, closeup, front, three_quarter (turned 45 degrees), profile, back (small faces in front/three_quarter are recomputed from
    the close-up automatically); vehicle main, side, front, rear, interior; prop main, side, detail; group main,
    closeup. Every image is stored in the card with its prompt and settings; studio_get lists the chosen image per
    view under characters[].chosen. cast_sheet then composes one sheet for reference video models (MiniMax H3).

    Args:
        project_id: The Studio project.
        character_id: The card (characters[].id from studio_get).
        role: The view, see above; views other than "main" need a chosen main image.
        count: Candidates (1-4); default the card's setting, else 2.
        model_id: Image model with reference images; default FLUX 3 Klein (recommended version on this card), for the
            main image of a card with a LoRA the model that takes the LoRA.
        seed: Fixed seed; default random.
        prompt: Own prompt for this run only; default the card's own prompt for the view or the template.
        wait: False returns the job_id at once; then job_status(job_id, wait_s=600).
    """
    body = {"role": role, "count": count, "model_id": model_id, "seed": seed, "prompt": prompt}
    async with await _client() as c:
        r = await c.post(f"/api/studio/projects/{project_id}/characters/{character_id}/generate",
                         json={k: v for k, v in body.items() if v is not None})
        if r.status_code >= 400:
            return {"ok": False, "error": r.text[:500]}
        sent = r.json()
    if not wait:
        return {"ok": True, "pending": True, "job_id": sent["job"], "prompt": sent["prompt"],
                "hint": "job_status(job_id, wait_s=600); the images then show up in the card (studio_get)"}
    out = await _job_output(await _wait_for_job(sent["job"], ctx, RUN_LIMIT))
    out["prompt"] = sent["prompt"]
    if out.get("pending"):
        return out
    out["hint"] = ("the images are in the card now; choose one with studio_command character.image "
                   "{id, image_id: one of these asset_ids, chosen: true}; until then the card keeps the one it had")
    return out


@_tool()
async def cast_sheet(project_id: str, character_id: str) -> dict[str, Any]:
    """Composes one sheet from the chosen images of a card (since 1.9.0, no AI; since 1.10.0 every image at about the
    same size, up to 2560 x 2880, so patterns and seams of the outfit stay visible). Use it as a reference_asset_ids
    entry for reference video models such as minimax-h3-ref2va-int8 (<Picture 1> in the prompt). The sheet becomes the
    card's view "sheet"."""
    async with await _client() as c:
        r = await c.post(f"/api/studio/projects/{project_id}/characters/{character_id}/sheet")
        if r.status_code >= 400:
            return {"ok": False, "error": r.text[:500]}
        return {"ok": True, **r.json()}


@_tool()
async def recompute_face(
    ctx: Context,
    asset_id: str,
    reference_asset_id: str | None = None,
    face_index: int = 0,
    face_from_left: int | None = None,
    project_id: str | None = None,
    seed: int | None = None,
    method: str = "photo",
    region: str = "auto",
    drawn: bool | None = None,
    wait: bool = True,
    ignore_busy_gpu: bool = False,
) -> dict[str, Any]:
    """Redraws the face of a person in an image or video from an original photo (FLUX 3), in a video placed onto the
    moving head in every frame. A new result; the source stays.

    method="video" (since 1.8.7, videos only, no photo needed): LTX-2.5 itself works on a steady, enlarged crop of the
    face with the clip's own soundtrack frozen into the latent, so the lips keep following the words; for clips with
    speech. region "auto": faces of 150 px and more get a new mouth (since 1.11.0 lips, teeth and the inside of the
    mouth are redrawn with all steps behind a mask that opens only while the mouth moves; skin, beard and eyes stay
    original), smaller ones the whole face (brows to chin), gently; "mouth" or "face" forces it. Measured on an RTX
    5060 Ti on four speaking faces of 190 to 372 px: mushy or merged teeth became clean rows, 5 s in about 2.5 min.
    Something in front of the mouth (a microphone, a hand) is redrawn too. Every run turns out differently: look at
    the teeth in twelve frames in a row, run it again if one is off, and show the user both versions.

    Use it when a face is small (video models work in units of about 32 x 32 px: under ~150 px the pupils went
    missing from the first frame, with every seed) or drifts from the person's photo. The face features of the source
    are blurred before FLUX sees them, so the face comes from the photo; head position, headgear, light and background
    stay. Video: one key frame at 0.5 s (videos narrower than 1920 are enlarged to 1920), that face is placed onto the
    head in every frame (tracked with ECC): it follows the head, but eyes and mouth stay as in the key frame, no
    blinking, no speaking. So in a video only for clips without speech or changing expression in which the head stays
    turned toward the camera (walking, looking). Since 1.8.8 the face is aligned by its eyes, nose and mouth, and
    where the head turns away (ECC agreement under 0.9) it fades back to the original instead of being stretched. Measured on an RTX 5060 Ti: image 54 s, a 3 s video 75 s (warm). Needs FLUX 3 Image Klein; OpenCV is
    set up on first use (about 40 MB). One face per call (the most certain one, or face_index).

    Args:
        asset_id: The image or video with the person (a result, a Studio take, an upload).
        reference_asset_id: A frontal, sharp photo of the person (list_assets / upload). None = found from the origin
            of the asset (the photo behind "Person from a photo", a start image, a Studio still); error if none.
        face_index: Which detected face (0 = the most certain).
        face_from_left: Several people in the picture (since 1.9.16): the face counted from the left, 0 = far left; it
            goes before face_index. Always set it then, otherwise the photo lands on the most certain face.
        project_id: A Studio project: the result goes into its folder.
        method: "photo" (FLUX 3 from the photo, default) or "video" (LTX-2.5 with the clip's sound, videos only).
        region: With method="video": "auto", "mouth" or "face".
        drawn: True for a drawn or animated character: the face stays in the style of the picture instead of becoming
            photographic. None = recognized by its card or prompt.
        wait: False returns the job_id at once; then job_status(job_id, wait_s=600).
    """
    payload = {"asset_id": asset_id, "reference_asset_id": reference_asset_id, "face_index": face_index,
               "face_from_left": face_from_left, "drawn": drawn,
               "project_id": project_id, "seed": seed, "method": method, "region": region}
    return await _generate("/api/generate/face-fix", payload, ctx, wait=wait, ignore_busy_gpu=ignore_busy_gpu)


@_tool()
async def edit_video(
    ctx: Context,
    asset_id: str,
    mode: str = "restyle",
    instruction: str = "",
    image_asset_id: str | None = None,
    match_pose: bool = True,
    prompt: str = "",
    keep_audio: bool = True,
    project_id: str | None = None,
    seed: int | None = None,
    wait: bool = True,
    ignore_busy_gpu: bool = False,
) -> dict[str, Any]:
    """Swaps something in a finished video (since 1.8.7): clothes, objects or the look, the pose, or the whole movement.
    A new video in the size, length and with the sound of the original; the original stays.

    FLUX 3 rebuilds the first frame, then LTX-2.5 recomputes the clip from it:
    - mode="restyle": clothes, objects, colors ("the man wears a bright yellow hooded raincoat"). LTX-2.5 follows the
      poses of the original frame by frame (SDPose + the Union-Control IC-LoRA) and recomputes only what changes (since
      1.12.4): room, camera and an unchanged face stay the original clip. A change of the whole picture (night, another
      style) recomputes everything; meta.video_edit.kept tells which way it went. One person per clip works best.
    - mode="pose_edit": a different posture in the first frame ("she raises her right hand to wave"), the clip is
      recomputed from it (start image, sound frozen); the movement is new.
    - mode="motion": the person in image_asset_id (photo or video) performs the movement of asset_id. With
      match_pose=True FLUX 3 first places the person in the pose and framing of the first frame of asset_id.
    Length: up to 5 s at 1920 x 1088, about 13 s at 1280 x 704 (longer clips got darker in our tests); a Studio scene's
    hidden lead-in does not count, above 60 fps is refused. RTX 5060 Ti: 5 s in 1080p take about 8 min, pose_edit 5 min.
    keep_audio keeps the original sound frozen in the latent (the lips follow it). Needs LTX-2.5 and, for restyle and
    motion, its optional files Union-Control and SDPose (download_model with the LTX-2.5 id fetches what is missing).
    Write instructions as one English sentence about what changes; name what stays only if it matters.

    Args:
        asset_id: The video (for motion: the video whose movement is taken over).
        mode: "restyle", "pose_edit" or "motion".
        instruction: restyle, pose_edit: what changes, one English sentence.
        image_asset_id: motion: a photo or video of the person.
        match_pose: motion: put the person into the first pose of the template first (default).
        prompt: Optional description of the clip for LTX-2.5 (otherwise the original's prompt).
        keep_audio: Keep the original sound (default).
        project_id: A Studio project: the result goes into its folder.
        wait: False returns the job_id at once; then job_status(job_id, wait_s=600).
    """
    payload = {"asset_id": asset_id, "mode": mode, "instruction": instruction, "image_asset_id": image_asset_id,
               "match_pose": match_pose, "prompt": prompt, "keep_audio": keep_audio, "project_id": project_id,
               "seed": seed}
    return await _generate("/api/generate/video-edit", payload, ctx, wait=wait, ignore_busy_gpu=ignore_busy_gpu)


@_tool()
async def reference_stills(
    asset_id: str | None = None,
    video_path: str | None = None,
    count: int = 4,
    project_id: str | None = None,
) -> dict[str, Any]:
    """Takes stills of a person out of a video to use as reference images (since 1.9.14), so the appearance comes from
    the video while the motion comes new from the prompt. CPU only, a few seconds.

    Picks frames with a clearly visible, sharp face, as large as possible and different in time, head turn and framing
    (close: the face, wide: the clothes); the best frontal one comes first, the rest in time order. Without any face:
    the sharpest frames spread over the video. Check every still with view_asset and drop ones with a hand or an
    object in front of the face, a blink or a cut-off head before you use them.

    Main use: MiniMax H3 Reference (generate_video with reference_asset_ids). Address all stills in the prompt as the
    same person ("the man from <Picture 1>, <Picture 2> and <Picture 3>, the same man seen at different moments, with
    exactly his face and clothes"), then describe the new scene and motion. A sharp portrait photo of the person works
    best as <Picture 1> before the stills. The guide video (guide_asset_id, <Video 1>) is the other way round: it
    hands over camera and motion. Stills also work as references for image models such as FLUX 3.

    Args:
        asset_id: The video as an asset (list_assets, a generate_video result, an upload).
        video_path: Or a local video file; it is uploaded first.
        count: How many stills, 1 to 9 (default 4). MiniMax H3 Reference takes nine references in all.
        project_id: A Studio project: the stills go into its folder.

    Returns:
        asset_ids and files of the new images, with time (s), eye distance (px) and head turn per still.
    """
    if not asset_id and not video_path:
        return {"ok": False, "error": "asset_id or video_path is required"}
    async with await _client() as c:
        if video_path and not asset_id:
            path = Path(video_path)
            if not path.is_file():
                return {"ok": False, "error": f"file not found: {video_path}"}
            r = await c.post("/api/upload", files={"file": (path.name, path.read_bytes())}, timeout=600.0)
            if r.status_code >= 400:
                return {"ok": False, "error": r.text[:500]}
            asset_id = r.json()["id"]
        r = await c.post("/api/video/reference-stills",
                         json={"asset_id": asset_id, "count": count, "project_id": project_id}, timeout=900.0)
        if r.status_code >= 400:
            return {"ok": False, "error": _detail(r)}
        d = r.json()
    files = await _asset_paths(d.get("assets") or [])
    return {"ok": True, "asset_ids": [a["id"] for a in d.get("assets") or []], "files": files,
            "stills": d.get("stills") or [], "with_face": d.get("with_face"), "video_asset_id": asset_id,
            "hint": "Address all stills as the same person; check each with view_asset first."}


@_tool()
async def greenscreen(
    ctx: Context,
    source_asset_id: str | None = None,
    source_path: str | None = None,
    time_s: float = 0.0,
    background_prompt: str | None = None,
    background_asset_id: str | None = None,
    background_path: str | None = None,
    width: int = 1088,
    height: int = 1920,
    output: str = "image",
    duration_s: float = 5.0,
    light: float = 0.5,
    tolerance: float = 0.5,
    choke: float = 0.2,
    scale: float = 1.0,
    x: float = 0.0,
    y: float = 0.0,
    project_id: str | None = None,
    ignore_busy_gpu: bool = False,
) -> dict[str, Any]:
    """Start image from a green screen recording (since 1.9.3): key the person out (green or blue screen, found at the
    picture edge), put them on a background, match the light. CPU only, no models; no AI touches the face.

    Typical: the user filmed an actor in front of green and wants a music video or a dialogue scene. output='image'
    gives a start image for generate_video (LTX-2.5) with the original recording as audio_asset_id; output='video'
    keys the whole clip on the background and keeps its sound. Check the result with view_asset.

    Args:
        source_asset_id / source_path: the recording (image or video; a local file is uploaded first).
        time_s: for a video, the frame used as the start image.
        background_prompt: generate the background first with the active image model (2 MP, nearest format); name
            the place, light, time of day and eye level as in the recording. Or background_asset_id /
            background_path (image or video). Without any: a dark grey.
        background_asset_id / background_path: an own background (image or video) instead of background_prompt.
        width, height: the size; 1088 x 1920 portrait or 1920 x 1088 landscape for LTX-2.5 at 1080p, 704 x 1280 /
            1280 x 704 at 720p (Radeon cards).
        output: 'image' (PNG start image), 'video' (the whole clip keyed, sound kept) or 'ripple' (MiniMax H3:
            the composite of the frame at time_s carried over the clip around it, duration_s long, with the scene's
            light on the person; motion, timing and sound stay, the person is computed anew; needs
            minimax-h3-fl2va-int8, minimax-h3-pika-flex-fl2va-v1 and minimax-h3-ripple-v1, H3 license applies;
            several minutes on the graphics card).
        duration_s: for 'ripple', the length of the window (H3 grid of 17k+5 frames at 24 fps).
        light: 0-1, how much of the background light and colour cast the person takes on.
        tolerance: 0-1, higher keys more of the screen (also shadows).
        choke: 0-1, shrinks the edge (removes a green glow around hair).
        scale, x, y: the person's size (1 = as tall as in the recording) and shift (fractions of width/height;
            0, 0 = bottom centre).
        project_id: Studio project: results go into its folder.
    """
    async with await _client() as c:
        folder = ""
        if project_id:
            pr = await c.get(f"/api/studio/projects/{project_id}")
            if pr.status_code >= 400:
                return {"ok": False, "error": pr.text[:300]}
            folder = pr.json().get("folder") or ""

        async def up(path: str) -> str | None:
            f = Path(path)
            if not f.is_file():
                return None
            r = await c.post("/api/upload", files={"file": (f.name, f.read_bytes())}, data={"folder": folder},
                             timeout=600.0)
            return r.json()["id"] if r.status_code < 400 else None

        if not source_asset_id and source_path:
            source_asset_id = await up(source_path)
        if not source_asset_id:
            return {"ok": False, "error": "source_asset_id or an existing source_path is required"}
        if not background_asset_id and background_path:
            background_asset_id = await up(background_path)
            if not background_asset_id:
                return {"ok": False, "error": f"background file not found: {background_path}"}
    background = None
    if not background_asset_id and background_prompt:
        made = await _generate("/api/generate/image", {
            "prompt": background_prompt.strip().rstrip(".") + ". The place is empty, seen at eye level.",
            "width": width if width >= height else 1152, "height": height if height > width else 1152,
            "batch_size": 1, "project_id": project_id}, ctx)
        if not made.get("ok", True) or not made.get("asset_ids"):
            return {"ok": False, "error": "background generation failed", "background": made}
        background_asset_id = made["asset_ids"][0]
        background = made
    if output == "ripple":
        # die Montage in der Größe der Aufnahme (passt genau auf das Bild im Clip), dann H3 Ripple
        made = await _generate("/api/generate/greenscreen", {
            "source_asset_id": source_asset_id, "time_s": time_s, "background_asset_id": background_asset_id,
            "width": 0, "height": 0, "output": "image", "light": light, "key": {"tolerance": tolerance, "choke": choke},
            "place": {"scale": scale, "x": x, "y": y}, "project_id": project_id}, ctx)
        if not made.get("ok", True) or not made.get("asset_ids"):
            return {"ok": False, "error": "composite failed", "composite": made}
        out = await _generate("/api/generate/ripple", {
            "source_asset_id": source_asset_id, "anchors": [{"asset_id": made["asset_ids"][0], "time_s": time_s}],
            "duration_s": duration_s, "megapixels": 1.0, "project_id": project_id}, ctx, ignore_busy_gpu=ignore_busy_gpu)
        out["composite"] = {"asset_ids": made.get("asset_ids"), "files": made.get("files")}
        if background:
            out["background"] = {"asset_ids": background.get("asset_ids"), "files": background.get("files")}
        return out
    payload = {"source_asset_id": source_asset_id, "time_s": time_s, "background_asset_id": background_asset_id,
               "width": width, "height": height, "output": "video" if output == "video" else "image",
               "light": light, "key": {"tolerance": tolerance, "choke": choke},
               "place": {"scale": scale, "x": x, "y": y}, "project_id": project_id}
    out = await _generate("/api/generate/greenscreen", payload, ctx)
    if background:
        out["background"] = {"asset_ids": background.get("asset_ids"), "files": background.get("files")}
    return out


@_tool()
async def restore_product_text(
    ctx: Context,
    asset_id: str,
    reference_asset_id: str,
    mask_asset_id: str | None = None,
    soften: float = 1.0,
    project_id: str | None = None,
    wait: bool = True,
    search_boxes: str = "",
    replace: str = "label",
) -> dict[str, Any]:
    """Puts the real print of a product back onto a video in which the video model melted it (MiniMax H3 product
    replacement, LTX, Wan: the video VAE packs 16 x 16 px into one cell, so small letters cannot survive). No letters
    are generated: the printed surface is followed through the clip and the print from a sharp reference is laid onto
    the clip's own surface, as soft as the clip around it; a hand in front stays in front. A new video; the source
    stays. CPU only, no models (runs next to GPU jobs); measured 1344 x 768, 124 frames in about 1 min, 1440 x 2560 with
    243 frames in ten shots in about 2 min. Videos up to 4K (frames kept as 8 bit, followed on a copy of about 1080p,
    the print laid on at full size).

    Args:
        asset_id: The video (a result, a Studio take, an upload).
        reference_asset_id: A sharp, straight-on picture of the same product side. A packshot on a plain background
            works as it is; for a photo, also give mask_asset_id.
        mask_asset_id: A mask the size of the reference, white over the label with the print.
        soften: 1 = the print as soft as the clip around it (natural), 0 = sharp.
        project_id: A Studio project: the result goes into its folder.
        wait: False returns the job_id at once; then job_status(job_id, wait_s=600).
        search_boxes: Leave it empty first: small products are looked for the way the clip draws them in its other
            shots. Only for shots the search missed or mistook: a rough box around the product, one per shot, "frame:
            x0,y0,x1,y1" in pixels of the video, at most about six times the size of the label, several separated by ";",
            e.g. "30: 400,880,600,1110; 200: 300,1000,480,1300". The result's meta.text_restore.shot_list says per shot
            whether the print was found ({a, b, found, fit, kept, box}); a shot with found 0 and no box needs one, a
            fit under 0.6 is unsure: look at that shot.
        replace: "label" (default, recommended) replaces the whole print area once per shot: no shimmer, no edges;
            "print only" lays patches around the print (the older way); "whole area" the whole marked area.
    """
    boxes: dict[int, list[float]] = {}
    for part in (search_boxes or "").replace("\n", ";").split(";"):
        if ":" in part:
            f, box = part.split(":", 1)
            v = [float(x) for x in box.replace(" ", ",").split(",") if x.strip()]
            if len(v) == 4:
                boxes[int(f.strip())] = v
    payload = {"asset_id": asset_id, "reference_asset_id": reference_asset_id, "mask_asset_id": mask_asset_id,
               "soften": soften, "project_id": project_id, "search_boxes": boxes or None,
               "replace": replace if replace in ("label", "print only", "whole area") else "label"}
    return await _generate("/api/generate/text-restore", payload, ctx, wait=wait)


@_tool()
async def expand_prompt(
    prompt: str,
    width: int = 1024,
    height: int = 1024,
    reference_asset_ids: list[str] | None = None,
    target: str = "image",
    style: str = "",
    people: str = "",
) -> dict[str, Any]:
    """Expands a short prompt into a full prompt -- for images, video, sound or 3D.

    Uses the prompt upsampler that comes with FLUX 3 Image Klein (Qwen3.5-9B,
    Apache-2.0), for video prompts a plain language model that comes with FLUX 3 or Krea 2 (Qwen3-VL-4B) or MOSS-Image
    (Qwen3.5-9B) -- one of them has to be downloaded. 3 to 15 s on an RTX 5060 Ti, longer
    if a generation is running (it waits in the GPU queue). Only text, no image.

    Use it when the user gives just a few words ("a medieval blacksmith") and the
    image model is Qwen, SDXL, Chroma or another one without its own upsampler. Then
    pass 'expanded' as the prompt to generate_image. Whatever the short prompt left
    open, the upsampler invents (in a test it put a helmet on a blacksmith): read
    'expanded' and remove or correct such details first. Not needed for flux3-klein-*
    models, which expand internally (upsample_prompt).

    Args:
        prompt: The short prompt, preferably in English.
        width, height: The planned image size -- the upsampler composes for it.
        reference_asset_ids: Optional images the upsampler looks at (FLUX 3 editing,
            the start image with target 'video_start' or 'minimax', for 'minimax' also the end image as the second one).
        target: 'image' (default), 'scene' (since 1.9.16, for a Studio video scene without a start image yet: ONE text for
            the start image and the clip: what is seen first, then "Then ..." for what happens later, "The camera ...",
            "Sound: ..., no speech."; the start image is made only from the sentences before "Then"; 'scene_silent' for
            models without sound), 'video' (Wan, LTX-Video: motion and camera),
            'video_sound' (LTX-2.5: also describes the sound), 'video_multishot' (LTX-2.5:
            2-4 shots in one clip, every cut written out, sound across the cuts), 'video_start' (image to
            video: motion only, reads the start image), 'sfx' (Stable Audio: sound
            tags), 'music_sa3' (Stable Audio 3: one
            sentence plus BPM, wordless choir at most; the length is added on generating)
            '3d' (an image prompt for one object without floor or shadow, then
            image_to_3d) or 'minimax' (MiniMax H3: its own three fields integrated_multimodal_description,
            overall_soundscape, non_diegetic_music, speakers as (S1), spoken words in <d>[English] ...</d>. Pass the start
            image: it is described first, then the action in time order, then the camera; quoted words stay verbatim in
            their language, dialogue and music the idea does not name are left out. Since 1.9.14
            generate_video also converts a plain MiniMax prompt by itself unless minimax_format=False, but that only
            sorts the sentences and adds no detail). Measured 3-16 s each. Two targets put an image into words (since
            1.9.16, pass one image): 'describe' (prompt "the person", "the vehicle" or "the object": the description for
            a character card, with the whole outfit) and 'style' (its art style without the people in it, as style_text of
            a project or style of a card; a picture of another person as a reference brings that person along).
        style: The art style the finished image or clip gets anyway (in the Studio the project's style), so that the
            expanded prompt does not contradict it.
        people: Only for 'scene': the character cards of the scene as "Ben = a boy around seven; Lena = a girl". The text
            then says "the boy" and "the girl" and leaves out their looks, which come from the cards.

    Returns:
        prompt (as given), expanded (the full description), seconds.
    """
    async with await _client() as c:
        r = await c.post("/api/prompt/expand", timeout=960.0, json={
            "prompt": prompt, "width": width, "height": height,
            "reference_asset_ids": reference_asset_ids or [], "target": target, "style": style, "people": people,
        })
        if r.status_code != 200:
            return {"ok": False, "error": r.json().get("detail", r.text)}
        return {"ok": True, **r.json()}


@_tool()
async def generate_audio(
    prompt: str,
    ctx: Context,
    seconds: float | None = None,
    negative_prompt: str = "",
    model_id: str | None = None,
    seed: int | None = None,
    project_id: str | None = None,
) -> dict[str, Any]:
    """Generates audio locally on the GPU and returns the file paths.

    Depending on the active model: Stable Audio Open for sound effects and ambience
    (describe the sound, what touches what and how it was recorded, e.g. "footsteps on gravel, close mic"; it
    cannot count, so make several versions and let the user listen), stable-audio-3-medium for
    instrumental music up to 5 minutes (no vocals; one sentence: genre with main instruments,
    layers and percussion creating a mood, then "BPM: 100."; the length is added). NVAI-open
    has no model that sings: for a music video the user brings the song (studio_song).

    Args:
        prompt: Sound description (SFX) or one descriptive sentence (Stable Audio 3).
        seconds: Length in seconds. Stable Audio Open can do up to 47 s, Stable Audio 3 up to 300 s; for a longer piece
            without model_id NVAI-open takes the downloaded model that can do it. Empty = the
            model's preselection (Stable Audio 3: 60 s of music, Stable Audio Open: 6 s effect), otherwise 10.
        negative_prompt: What to avoid.
        model_id: Force a model; otherwise the active audio model.
        seed: For reproducible results.
        project_id: A Studio project (studio_projects): the results go straight into its folder instead of the
            History, e.g. start images or a voice line made for that project. Unknown project: error.
    """
    payload = {
        "prompt": prompt, "negative_prompt": negative_prompt,
        "seconds": seconds, "model_id": model_id, "seed": seed, "project_id": project_id,
    }
    return await _generate("/api/generate/audio", payload, ctx)


@_tool()
async def generate_speech(
    text: str,
    ctx: Context,
    voice: str = "",
    voice_asset_id: str | None = None,
    voice_text: str = "",
    language: str = "auto",
    model_id: str | None = None,
    seed: int | None = None,
    project_id: str | None = None,
    takes: int | None = None,
    exaggeration: float | None = None,
    cfg_weight: float | None = None,
    voice_start_s: float | None = None,
    voice_end_s: float | None = None,
    accent: str = "keep",
) -> dict[str, Any]:
    """Speaks a text and returns the path of the WAV file(s). Two models, picked for you by language and voice:

    - Qwen3-TTS (Apache-2.0): a voice from a description (`voice`); de, en, fr, es, it, pt, ru, zh, ja, ko. A described
      voice comes out differently with every seed: generate the first line, let the user listen, then pass its asset id
      as voice_asset_id and its text as voice_text for every further line (Qwen3-TTS then keeps it).
    - Chatterbox Multilingual V3 (MIT, since 1.9.8): a voice from a RECORDING (voice_asset_id: audio or video of the
      person) in 19 languages, among them the ones Qwen lacks: ar, da, el, fi, hi, ms, nl, no, pl, sv, sw, tr (Turkish),
      plus de, en, es, fr, it, ko, pt. Picked automatically for a real recording with a language, and for Turkish & co.
      Measured: a real Turkish voice 0.92-0.96 similar (his own recordings among each other 0.93-0.99; the voice LTX-2.5
      invents 0.76); the same voice in English and German 0.90-0.96 with Chatterbox, 0.47-0.95 with Qwen3-TTS.
      It finds the best 10 s of the recording itself, renders `takes` takes (default 3 with a recording), measures each
      for voice similarity and, if the Audio area has Whisper large-v3, for the right words, and returns the best first
      (result `takes`: rank, similarity, words_ok, heard). Takes with wrong words (names!) move to the back. Every output
      carries an inaudible AI watermark (Perth). About 5 s per take on an RTX 5060 Ti, 11 s to load once. If the card
      cannot compute a step or has too little free memory, the job finishes on the processor (same model, 20-30 s per
      take): the result then has computed_on="cpu" with the reason; tell the user and suggest "Report a problem".

    Best results: for a real person, pass a recording of them (8-10 s of continuous speech, no music) plus `language`;
    let the user listen to takes[0] and takes[1] (you cannot hear: the user judges pronunciation and intonation, a
    native speaker for a foreign language). Then lock the chosen line into a video with generate_video(audio_asset_id=...)
    instead of letting LTX-2.5 invent a voice. Clone only voices whose speakers agreed. No singing.

    Args:
        text: What is said (Qwen3-TTS up to 1500 characters, Chatterbox up to 300 per line: one or two sentences per
            call), written as it should be spoken; punctuation sets the pauses.
        voice: Qwen3-TTS: the voice in one sentence: gender, age, pitch, pace and mood, e.g. "a calm, deep male voice,
            about fifty, warm and slightly rough". Ignored with voice_asset_id. Chatterbox ignores it.
        voice_asset_id: Take the voice over from a recording: an audio, video or uploaded asset. Only recordings whose
            speakers agreed.
        voice_text: Qwen3-TTS: what is said in that recording, word for word (then the way of speaking is taken over
            too). If the words do not match, only the sound of the voice is used and the take says so
            (meta.voice_reference starts with "klang (Wortlaut"). Chatterbox does not need it.
        language: The language of the text: auto (Qwen3-TTS only), de, en, fr, es, it, pt, ru, zh, ja, ko, ar, da, el,
            fi, hi, ms, nl, no, pl, sv, sw, tr. Always give it with a recording: it selects the model that matches the
            voice best (Chatterbox; Qwen3-TTS to keep the accent of a recording the user made in the app).
        model_id: Force a model (qwen3-tts-1.7b, chatterbox-multilingual-v3); empty = the right one for language and
            voice.
        seed: For reproducible results (Chatterbox: takes use seed, seed+1, ...).
        project_id: A Studio project: the recording goes straight into its folder instead of the History.
        takes: Chatterbox: number of takes, 1-6 (default 3 with a recording).
        exaggeration: Chatterbox: expression, 0.5 calm (default), 0.7 tense or loud (then cfg_weight 0.3).
        cfg_weight: Chatterbox: how closely it follows the sample and its pace, 0.5 (default), 0.3 with more expression.
        voice_start_s, voice_end_s: Chatterbox: use this excerpt of the recording instead of the automatically found
            best 10 s (e.g. a calm passage for a calm line).
        accent: With voice_asset_id (since 1.10.1): "keep" (default) sounds the way the person speaks in the recording
            (fully with one made in the app in the language of the text, weaker from an uploaded file), "remove" keeps
            the sound of their voice and pronounces the text like a native speaker. For someone whose
            English has an accent: ask which one they want, or make both and let them choose (ask_user_choice).
    """
    payload = {
        "text": text, "voice": voice, "voice_asset_id": voice_asset_id, "voice_text": voice_text,
        "language": language, "model_id": model_id, "seed": seed, "project_id": project_id, "takes": takes,
        "exaggeration": exaggeration, "cfg_weight": cfg_weight, "voice_start_s": voice_start_s,
        "voice_end_s": voice_end_s, "accent": accent,
    }
    return await _generate("/api/generate/speech", payload, ctx)


@_tool()
async def generate_video(
    prompt: str,
    ctx: Context,
    width: int | None = None,
    height: int | None = None,
    frames: int | None = None,
    fps: int | None = None,
    negative_prompt: str = "",
    model_id: str | None = None,
    seed: int | None = None,
    image_asset_id: str | None = None,
    reference_asset_ids: list[str] | None = None,
    loras: list[dict[str, Any]] | None = None,
    sparse_attention: str | None = None,
    int8_attention: bool | None = None,
    step_cache: bool | None = None,
    own_kernels: bool | None = None,
    minimax_format: bool | None = None,
    recommended: bool = True,
    end_image_asset_id: str | None = None,
    loop: bool = False,
    quality: str | None = None,
    temporal_upscale: bool = False,
    fast_decode: bool = False,
    auto_duration: bool = False,
    audio_asset_id: str | None = None,
    lip_delay_ms: int | None = None,
    motion_speed: float = 1.0,
    img_compression: int | None = None,
    crf: float | None = None,
    extend_asset_id: str | None = None,
    guide_asset_id: str | None = None,
    chain_asset_id: str | None = None,
    master: bool = True,
    project_id: str | None = None,
    audio_prompt: str = "",
    draft: bool = False,
    wait: bool = True,
    ignore_busy_gpu: bool = False,
) -> dict[str, Any]:
    """Generates a short video locally on the GPU and returns the file paths.

    Since 1.9.11 the server first checks whether the GPU is free: if another program computes on it or holds a lot of
    graphics memory, the call returns gpu_busy=true with the programs instead of starting. Tell the user and ask;
    ignore_busy_gpu=True computes anyway (only after the user agreed).

    Takes one to several minutes, depending on the model. The frame count is rounded to the
    grid the model requires (Wan 4n+1, LTX 8n+1). Blocks until done (up to 65 min of render time;
    queue time does not count). Long renders -- 1080p with quality='dfr' takes ~2 min for 5 s and ~6 min for 15 s on
    an RTX 5060 Ti 16 GB (since 1.16.0) -- or several clips in a row: pass wait=False, which returns the
    job_id at once, then call job_status(job_id, wait_s=600) until done. A blocking call that runs
    out of time also returns pending=true with the job_id instead of an error; never submit again.

    RECOMMENDED: LTX-2.5 (ltx25-distilled-nvfp4 on RTX 50, ltx25-distilled-w4a8 on RTX 30/40 with up to 16 GB,
    ltx25-distilled-int8 on RTX 20 and with 24 GB; list_models marks the right one as recommended):
    picture and sound in one pass, MP4. Use fps=24, sizes from its features.sizes: 1920x1088
    (1080p) for final videos; for a first look use draft=True, finalize_video finishes the same clip.
    Frames 97 = 4 s, 121 = 5 s, up to 481 = 20 s.

    FACES, VOICES AND CHARACTERS (LTX-2.5, measured): there is no identity lock and no voice input --
    the start image is only the first frame, the voice is drawn anew for every clip from the voice
    description, the visible face and the seed, and the model works on 32x32 px cells (the first
    stage at half resolution). Faces of 100-200 px and running extras melted (eyes, rifles turned
    into sticks); faces of 260-300 px stayed clean.
    Voice: let a person speak only where their face is in the picture, and keep the voice description
    word for word the same in every clip ("in a warm, cheerful, clear female voice"). An off-screen
    voice, a speaker seen from behind and a separate helper clip all came out as a different voice.
    Make 2-3 variants per spoken line and let the user listen (pitch did not predict the user's
    choice). Once a line is approved, lock it: pass it as audio_asset_id (an uploaded WAV) for any new
    clip with that line, e.g. a vertical version; the voice is then identical and the lips follow it.
    For a shot without the face, leave it silent or cut the chosen line out of a variant with the
    face and lay it on an audio track (studio_command clip.add, track A1).
    Start image without a face (from behind, over the shoulder): when the person turns around, LTX
    invents a different face. Keep them turned away ("keeps facing the monitor and never turns
    around"), or give an end image with the face, or start in profile, or cut to a separate shot.
    For a person who must stay recognizable:
      - medium shot or closer, few extras and those far in the back;
      - start image from flux3-klein-* with a frontal, unobstructed, sharpened reference (a
        sideways-glancing reference came back as crooked eyes; moss-image-* takes no reference and
        drew a different man in 4 of 4);
      - 'Static camera, a locked-off ...' still pushed in (3 of 3) and the face was redrawn on the
        way. To hold framing and face, pass an end image that flux3-klein-* edits from the start
        image (start image as the first reference, face as the second, "Change only this: ...,
        keep his face ... the framing and everything else exactly as in the first image"): the
        camera stayed put and the last frame matched (similarity to the starting face 0.98);
      - an action with objects (a fish landing in a bucket): make the end image by filling only the
        result into the start image with a mask (generate_image with flux3-klein-*, image_asset_id,
        mask_asset_id, denoise=1.0; keep edges that must not change, like the front rim of the
        bucket, outside the mask). Face and everything else stay pixel for pixel, and LTX still
        played the whole action in between (2 of 2 seeds, one fish with one tail). Say what the
        hands must not do ("his hands stay on the fishing pole ... he does not touch the bucket or
        the fish"); keep props simple (a cane pole without a reel kept one straight line). If the
        pose changes in the end image (bent over the bucket), edit with references instead (the
        image with the result first, the face second): a mask cannot take a face reference. The
        price of the end image: whatever is the same in start and end image stays put, water and
        smoke stood as still as the shore although the prompt asked them to move. Join a second part
        with chain_asset_id (latent chain, see there) and a crossfade over the carried frames: with
        the last frame as a start image the seam jumped (first frame 2.4-6.4/255 off its start
        image, neighbouring frames 0.3-0.4), with the chain it no longer stood out;
      - without an end image the hands still reached into the bucket despite "does not reach into
        the bucket": describe what the person does, never name the forbidden action; keep the prompt
        at 4-8 sentences (a 14-sentence prompt about him made him move 38-49 % more);
      - what must be seen (an incoming shell) only appears when described with size and place; say
        where the person does not look, and pin down counts ("exactly one fish ... there is no
        second fish"). LTX exaggerates reactions: "he flinches briefly, his head and shoulders jerk
        back" looked like a sneeze, so describe them small and physical;
      - no extend_asset_id (see there); keep explosions, flying dirt and hands away from the face;
      - in 1920x1088 with quality='dfr' at most 20 s (481 frames) on a 16 GB card and 10 s (241) on 8 GB (NVIDIA
        from RTX 30, others 8 s on 16 GB): longer ones leave the graphics memory and crawl. Build longer scenes from parts.

    MINIMAX H3: see the instructions (license!). Leave width, height, frames and fps empty: they then come from
    the model (features.sizes[0], features.default_frames, 24 fps; frames on the 17k+5 grid, 124 = 5.2 s, up to
    362). recommended=True (the default) adds the measured best settings the call leaves open.

    KANDINSKY 6 (kandinsky6-pro-distill-int8, kandinsky6-lite-distill-int8; NVIDIA only): picture and sound in one
    pass, 5 s at 864x480 and 24 fps (frames 49-121 on the 4n+1 grid), from text or a start image, fixed 10 steps
    with CFG 1 (the negative prompt has no effect). The prompt describes the picture; spoken words go into it as
    <S>...<E> at the moment they are said; what can be heard goes into audio_prompt, loud sources named explicitly.
    Pro takes about 9 min for 5 s on an RTX 5060 Ti 16 GB with INT8 attention (preselected; about 16 min without
    it) and kept action and face in the tests, Lite about 5 min with artifacts (the
    blacksmith held the glowing iron with his bare hand). Without a start image Pro put black bars at the top and
    bottom (2 of 2 clips, with and without "cinematic"); with a start image in the video format it did not.
    License: the sound may not be used commercially (audio VAE CC BY-NC), the video VAE (Tencent) is not
    licensed in the EU, UK and South Korea.

    MAGI-2 (magi2-qtip15-mix; NVIDIA from RTX 30): picture and sound in one pass at 1920x1088 or 1088x1920 and 25 fps, from
    text, a start image or a given sound (audio_asset_id: it stays as it is, the picture is made for it), 2-8 s (frames 8n+2,
    at most 202), fixed 8 steps with CFG 1 (no negative prompt), no Spark, no draft. For a single clip that may take its time; for a series or anything commercial use LTX-2.5. It takes about 15 minutes for
    5 s and about 24 minutes for 8 s on an RTX 5060 Ti and reads from the SSD all the time: tell the user first, use wait=False.
    Prompt: style and place, the action in order, camera, sound last; spoken words in quotation marks; without speech end with
    "No music or speech." NON-COMMERCIAL ONLY, the videos included; real people only with their consent.

    Image-to-video: with `image_asset_id`, an existing image is brought to life instead
    of generating one from nothing. The models wan22-i2v-a14b, wan21-i2v-480p-14b and
    kandinsky5-lite-i2v require it. The asset ID comes from
    list_assets(kind="image") or from the return value of generate_image.

    Args:
        prompt: What should be visible -- describe it in detail, including motion.
            For image-to-video, describe only the motion; don't retell the image (MiniMax H3 is the
            exception: first the start image as it is, then the action, see guide('minimax')). Name what moves
            in the background too (water, smoke, rain, haze, lights; the street on a camera move):
            only what the prompt names moves, a night street with a locked-off camera stood still.
            LTX-2.5: one present-tense paragraph of 4-8 sentences (see the instructions:
            longer prompts about a person made him move more) -- shot, setting and light, the action with
            verbs, camera movement, last the sound; dialogue in quotation marks. Several
            shots: write each cut out in prose ("A hard cut transitions to a close-up of
            ..."), 2-4 shots; expand_prompt(target='video_multishot') writes that form.
        width, height: Resolution. Empty = the model's preselection for the best result (LTX-2.5: 1920x1088;
            MiniMax H3: 1920x1056 with quality='refine' where available), otherwise 832x480, the cheapest Wan
            default; with a start image in that picture's aspect ratio (a portrait start image gives a portrait
            clip). A size of your own should match the start image too, otherwise it is cropped.
            With draft=True give the size of the FINISHED clip. Only for ways without a first stage of their own (LTX-2.5
            with an end image, a loop or a layout; models without features.draft_stage) check a take at the small size of
            features.draft_final and render the best one again with the same seed at its final size: similar, not
            identical (MiniMax H3 clips with a guide video stay at 1344x768, do not upscale them).
            Faces under ~150 px lose their pupils at 768p (32 px per token); the final size keeps them,
            or recompute_face with the original photo (3 s in ~75 s; clips without speech only); with speech
            recompute_face(method="video") (mouth and teeth, the clip's sound guides the lips).
        frames: Number of frames. Empty = the model's preselection (LTX-2.5: 121 = 5 s; MiniMax H3: 124),
            otherwise 49 (at 16 fps just over 3 seconds).
        fps: Frame rate of the output file. Empty = the model's own (LTX-2.5 and MiniMax H3: 24), otherwise 16.
        negative_prompt: Empty = sensible default. No effect where list_models shows features.negative_prompt false
            (LTX-2.5, MiniMax H3 and every model at CFG 1).
        model_id: Force a model; otherwise the active video model.
        seed: For reproducible results.
        image_asset_id: Asset ID of the start image for image-to-video.
        reference_asset_ids: Only for models with features.references (minimax-h3-ref2va-int8: up to 9,
            wan21-vace-1.3b: one; it puts the character of the reference into the scene of the prompt):
            image assets that set a character, a face or a style, not the first frame; address them in the
            prompt as <Picture 1>, <Picture 2> ... in this order.
        sparse_attention: 'spark-attn', 'sol-attn' (or 'veda' where listed) for models with
            features.sparse_attention; empty = the model's recommendation, 'off' = none.
        int8_attention: INT8 attention for models with features.int8_attention; empty = the recommendation.
        step_cache: Predict steps instead of computing them (features.step_cache); empty = the recommendation.
        own_kernels: False = without this app's own compute kernels (features.own_kernels): as accurate, slower. Empty = on.
        minimax_format: MiniMax H3 FL2VA only (since 1.9.14): bring a plain prompt into MiniMax's own format before
            rendering (three fields, speaker (S1), spoken words in <d>[English] ...</d>; measured sharper faces at no
            extra time). Empty = on; False = send the prompt exactly as written. A prompt that already contains
            integrated_multimodal_description is never changed; the sent form is in meta.prompt_sent.
        recommended: True (default) fills what the call leaves open with the model's measured recommendation
            (features.recommended; its LoRAs only when no loras are given, and only downloaded ones). False = exactly what the call says. The result's meta.recommended lists what was added.
        loras: LoRAs as [{"model_id": "...", "strength": 0.8}]. Only installed LoRAs whose
            family fits the model: list_models(kind="lora") lists them, and each image or
            video model names the LoRA families it takes in 'lora_bases'. Put the LoRA's
            'trigger' words into the prompt. 0.6-1.0 is the usual strength.
            Wan 2.2 A14B LoRAs often come as a high-noise and a low-noise file: load
            both, each is applied to its own expert automatically.
            LoRAs recommended for LTX-2.5 carry features.recommended_for=['ltx25'] and a
            recommended features.strength (download them with download_model). The Cinemagraph
            LoRA only works with a start image and loop=True: measured 6 % of the picture moving
            with a still face, 82-84 % without loop.
        end_image_asset_id: LTX-2.5: last frame. With image_asset_id the clip moves from
            the start image to the end image (transition); without it, it ends on it. Whatever
            is the same in both images stays put in between: in a loop water and smoke changed
            0.3-2.0/255 per half second like the static shore, with an end image mostly the same
            before and after the event, even with a sentence asking them to move. The same scene
            with only a start image: water 1-9, smoke 1-12, and the camera of that medium-wide side
            view stayed put in 14 of 18. For a moving background, leave it out.
        loop: LTX-2.5: the start image is also the end image -- a seamless loop. Keep the
            camera still; with a camera move the last frames fell apart in the test. Only the
            described action moves, water and smoke stand still (see end_image_asset_id).
            It also holds a person's face:
            a close-up from a portrait kept similarity 0.80-1.0 to the start image over 5 s; with
            the start image alone the camera pushed in after ~1 s and the face changed (0.3-0.4).
        quality: LTX-2.5: 'standard' or 'dfr' (Diffusion Fidelity Rendering: detail
            keyframes plus a detail IC-LoRA). Measured at 1080p: faces and fabric stay sharp over
            the whole clip (face 2.5 to 3 times the edge sharpness of 'standard' after 2 s), at
            about 1.5 times the time (5 s: about 240 instead of 160 s). Empty = 'dfr' when the model preselects
            it and features.dfr is true, else 'standard'; tell the user the time. Not with an end image, a
            loop or guide_asset_id (empty then means 'standard').
            MiniMax H3 FL2VA: 'refine' (since 1.9.15, features.refine; "Best picture"): two passes, motion
            and sound at 1280x704, then NVIDIA's refiner at about 2 MP (width/height only set the aspect ratio).
            Measured on an RTX 5060 Ti: 5.2 s at 1920x1056 in about 6:30 min, clearly sharper faces, hair and fabric than
            one pass at 1080p (11:22 min). Empty = 'refine' when the model preselects it and no
            smaller size is given; 'standard' = one pass; draft=True = only the first pass. Needs two extra files (features.missing.refine,
            about 4.5 GB, ask first). Then finalize_video for the chosen take.
        temporal_upscale: LTX-2.5 with quality='dfr': double frame rate at the same
            duration (24 -> 48 fps).
        fast_decode: LTX-2.5: decode with the convolutional VAE (features.fast_decode), measured 5 s at 1080p in
            about 20 instead of 72 s; the picture is a little more contrasty, no seams. Default off: the
            diffusion decoder is the more faithful one; use it for drafts and long runs.
        auto_duration: LTX-2.5: the model picks the length from the described action
            (1-20 s); `frames` is ignored. Write pauses ("a beat of silence") into the
            prompt if the clip should hold.
        audio_asset_id: LTX-2.5, or LongCat (features.needs_sound: required, clear speech): a sound the picture follows (e.g. music from
            generate_audio, or an uploaded WAV). The clip gets its length (at most 20 s, rounded up to the
            frame grid with silence after the sound, so a spoken line is never cut), the
            original sound ends up in the MP4. Keeps a voice identical across clips: cut a line the
            user already approved out of an earlier take, upload it as WAV and pass it here; the
            clip's sound then matched the given line exactly (correlation 1.000) and the lips moved
            to it. Give it a little extra tail if the clip needs material after the cut.
        lip_delay_ms: Leave it empty. With a given sound LTX-2.5 moves the lips 90-250 ms too early; since 1.11.0 it hears
            a copy 130 ms later while the clip keeps the original sound, which kept every measured clip in the range
            nobody notices. Only if the user still sees the lips early take more, if they lag take less; 0 turns it off.
        img_compression: LTX-2.5 with a start image: compression of the start image before generating
            (0-100). None = 33 (since 1.9.2, before fixed 18). Higher detaches the video more from the
            still: with 33 instead of 18, measured on three vehicle shots with the same seeds, motion was
            1.3-2.7 times and the background 1.4-3.5 times larger, faces equally stable, same time.
            Lower it only if the video must stay very close to the start image.
        motion_speed: LTX-2.5: slow motion, 1 = real time, 0.5 = 2x, 0.2 = 5x, 0.1 = 10x
            slower at the same playback fps. Reliable together with the Slow Motion
            Control LoRA and a start image: measured at 1920x1088 and 0.2, a wave's spray fell
            over 5 s instead of 1.5 s with sharp droplets; without the LoRA it froze into a milky
            veil.
        crf: LTX-2.5: H.264 quality of the MP4 (CRF, lower = better and larger). Empty =
            12; ComfyUI's own default of 18 gave only 6 to 13 Mbit/s at 1080p.
        guide_asset_id: MiniMax H3 Ref2VA (minimax-h3-ref2va-int8, since 1.8.5): a guide video, e.g. a grey Blender
            blocking, passed as <Video 1>; it sets the camera, timing and motion, reference_asset_ids set the
            characters and the look. Bind the characters to the colors of the mannequins ("the woman from
            <Picture 1> is the red figure in <Video 1>"). Converted to 24 fps; the clip is at most as long as the
            video; without <Video 1> in the prompt a sentence is added that only camera, timing and motion come
            from it.
            LTX-2.5 Layout-To-Render (since 0.5.36): asset ID of a rough layout video (a grey clay
            render or a blocky playblast of simple shapes, e.g. from Blender; 24 fps, sides divisible by 64). It
            sets the camera, the motion and where things sit; pass an image painted from the layout's first frame
            as image_asset_id for the look (never the grey frame itself). No sound; the clip is at most as long as
            the layout. Not with an end image, loop, given sound, extending or quality="dfr". The first job
            downloads two nodes by Lightricks (LTX-2 Community License) from GitHub.
        extend_asset_id: LTX-2.5: continue an existing video (asset ID of a video). Since 0.5.17 as a
            latent chain: its last 25 frames are pinned at the start of the new part (1 s of motion
            instead of one still frame), and the new part is appended with a crossfade over those
            frames and a 40 ms sound crossfade (48 fps videos: the old way, last frame as start
            image). Size and frame rate come from the video; the prompt describes what happens next,
            frames/seconds the length of the new part. The result lists the extended video first,
            then the new part on its own. Not together with image_asset_id, loop or audio_asset_id.
            Measured 30.10.: the seam stood out 1.4-1.6x from the neighbouring frame steps instead of
            1.9-2.5x. A face can still drift over a long extension.
        chain_asset_id: LTX-2.5 (since 0.5.17): latent chain without appending. The new clip starts
            with the last 25 frames of this video, pinned, and continues its motion; frames/seconds
            count the new part, the clip is 24 frames longer (meta.carry_frames). Join the two with
            a crossfade over those frames (studio_command edit.conform does that for chained scenes).
            Not together with a start or end image, loop, sound, extend_asset_id or 48 fps.
        draft: True (since 1.10.0) computes only the first stage of the finished clip (LTX-2.5 38 instead of 107 s for
            5 s in 1080p, MiniMax H3 'refine' 303 instead of 418 s): soft, with the real motion, faces and sound.
            finalize_video(asset_id) then finishes exactly
            this clip. Models with features.draft_stage; not with an end image, a loop, a layout or an extension.
        master: Also store the video losslessly (FFV1 in MKV, sound as float PCM); its path comes back
            in 'lossless_files'. Use it for editing and exporting: measured, a YouTube export made from it
            reached 42.3 instead of 37.7 dB PSNR. Costs about 32 MB per second at 1080p, 16 MB at 720p;
            False saves the space when only the MP4 is needed (e.g. straight into Unity).
        project_id: A Studio project (studio_projects): the results go straight into its folder instead of the
            History, e.g. start images or a voice line made for that project. Unknown project: error.
        audio_prompt: Only models with features.audio_prompt (Kandinsky 6): what can be heard (sounds, music,
            the kind of voice), not the spoken words (those go into the prompt as <S>...<E>). Other models
            refuse it; describe their sound in the prompt.
        wait: False = return right away with pending=true and the job_id; job_status(job_id) gives progress
            and, once done, the same result as a blocking call.
    """
    payload = {
        "prompt": prompt, "negative_prompt": negative_prompt,
        "width": width, "height": height, "frames": frames, "fps": fps,  # None: der Server füllt es (preselect.py)
        "model_id": model_id, "seed": seed, "image_asset_id": image_asset_id,
        "reference_asset_ids": reference_asset_ids or [], "sparse_attention": sparse_attention,
        "int8_attention": int8_attention, "step_cache": step_cache, "own_kernels": own_kernels, "minimax_format": minimax_format, "recommended": recommended,
        "loras": loras or [], "end_image_asset_id": end_image_asset_id, "loop": loop,
        "quality": quality, "temporal_upscale": temporal_upscale, "fast_decode": fast_decode,
        "auto_duration": auto_duration, "audio_asset_id": audio_asset_id,
        "motion_speed": motion_speed, "crf": crf, "extend_asset_id": extend_asset_id,
        "img_compression": img_compression,
        "guide_asset_id": guide_asset_id,
        "chain_asset_id": chain_asset_id, "master": master,
        "project_id": project_id, "audio_prompt": audio_prompt, "ignore_busy_gpu": ignore_busy_gpu,
        **({"draft": True} if draft else {}),
        **({} if lip_delay_ms is None else {"lip_delay_ms": lip_delay_ms}),  # ältere Server kennen das Feld nicht
    }
    out = await _generate("/api/generate/video", payload, ctx, wait=wait)
    # Seit 1.9.8: Prompt-Fallen (Untertitel, verneinte Musik/Schnitte) melden, damit der nächste Take sie nicht hat; für
    # MiniMax H3 eigene Hinweise (Verneintes, fehlende Kamera, knappe Beschreibung)
    from .prompt_check import warnings_payload
    return {**out, **warnings_payload(prompt, await _model_family("video", model_id))}


# Zusaetze, die ein Bild fuer die 3D-Rekonstruktion brauchbar machen. Ohne sie
# landen Boden, Schatten und Umgebung als Geometrie im Mesh.
#
# Wichtig: Ein Sockel, der zum Objekt GEHOERT (Statue auf ihrer Steinplatte),
# soll erhalten bleiben. Ausgeschlossen wird nur, worauf das Objekt zusaetzlich
# gestellt wird -- Boden, Tisch, Schlagschatten. Deshalb steht hier weder
# "no base" noch "pedestal" im Negativ.
#
# In ganzen Saetzen und positiv formuliert: Qwen und FLUX 3 lesen den Prompt mit einem
# Sprachmodell, und bei cfg-1-Modellen (FLUX 3 destilliert) wirkt der Negativprompt nicht
# -- "schwebt vor leerem Grund" traegt dort, "no floor" nicht.
MESH_PROMPT_SUFFIX = (
    "Show the complete object, including any base or plinth that belongs to it, as a "
    "single subject, centered and fully visible. It floats in empty space against a "
    "plain, flat light grey background, lit by even, diffuse, shadowless studio light. "
    "Product shot."
)
MESH_NEGATIVE = (
    "cast shadow, drop shadow, floor, ground plane, table surface, room, landscape, "
    "environment, background objects, multiple objects, cropped, text, watermark"
)


@_tool()
async def image_to_3d(
    image_asset_id: str,
    ctx: Context,
    faces: int = 100_000,
    seed: int | None = None,
    texture_size: int = 2048,
    background_mode: str = "birefnet",
    clean_specks: bool = True,
    steps: int = 50,
    project_front: bool = False,
) -> dict[str, Any]:
    """Creates a 3D mesh (GLB) from an existing image asset and returns its path.

    Uses the active 3D model: TRELLIS.2 delivers geometry WITH PBR textures,
    TripoSG geometry only. Both work purely from the image -- there is no
    text prompt for this stage. Whatever is in the image ends up in the mesh.

    The source image determines the quality: a single, free-standing object
    without floor or shadow. For text-to-mesh in one step, use text_to_3d
    instead.

    Args:
        image_asset_id: Asset ID of an image from list_assets() or of an upload.
        faces: Target triangle count after reduction. For game assets 10,000-100,000.
        seed: For reproducible results.
        texture_size: TRELLIS.2 only: texture resolution 1024/2048/4096.
        background_mode: TRELLIS.2: 'birefnet' (cleanest edges, recommended), 'flood' (fast,
            only with a calm background) or 'alpha' (the image brings its own alpha). TripoSG
            always cuts out by flood fill from the borders ('alpha' keeps the image's own alpha),
            so give it a plain background.
        clean_specks: TRELLIS.2 only: remove loose mesh fragments -- the typical floating
            strands and pillars.
        steps: TripoSG only: sampling steps.
        project_front: Put the source image onto the visible front of the mesh (planar
            projection) so lettering and stickers stay readable; TRELLIS.2 otherwise paints
            text as gibberish. The rest keeps its texture (TRELLIS.2) or gets colors from the
            blurred image (TripoSG). Best for objects with a clear front (signs, crates).
    """
    payload = {
        "image_asset_id": image_asset_id, "steps": steps, "faces": faces,
        "seed": seed, "texture_size": texture_size,
        "background_mode": background_mode, "clean_specks": clean_specks,
        "remove_background": background_mode != "alpha", "project_front": project_front,
    }
    return await _generate("/api/generate/3d", payload, ctx)


@_tool()
async def text_to_3d(
    prompt: str,
    ctx: Context,
    faces: int = 100_000,
    seed: int | None = None,
    texture_size: int = 2048,
    image_model_id: str | None = None,
    negative_prompt: str = "",
    auto_prompt: bool = True,
    project_front: bool = False,
) -> dict[str, Any]:
    """Text to 3D mesh in one pass: first an image, then the mesh from it.

    The 3D models themselves don't understand text -- the prompt affects the image,
    and the image determines the mesh. That's why this tool automatically appends
    what the reconstruction needs: a single free-standing object, no floor, no
    shadow, a calm background. That is exactly where most attempts fail otherwise
    -- an image with floor contact yields a mesh with a ground plate grown onto
    it.

    Takes as long as both steps together, typically two to four minutes.

    Args:
        prompt: What kind of object to create, e.g. "a weathered stone gargoyle".
        faces: Target triangle count of the finished mesh.
        seed: Affects the image; same seed and prompt = same result.
        texture_size: Texture resolution with TRELLIS.2.
        image_model_id: Force an image model; otherwise the active one.
        negative_prompt: Additional exclusions (no effect with cfg-1 models).
        auto_prompt: Append the 3D-friendly additions. Only turn this off if you
            have already written the prompt fully for this purpose.
        project_front: Put the generated image onto the visible front of the mesh, so
            lettering stays readable (see image_to_3d).
    """
    full_prompt = f"{prompt.rstrip(' .,')}. {MESH_PROMPT_SUFFIX}" if auto_prompt else prompt
    full_negative = (
        f"{negative_prompt}, {MESH_NEGATIVE}".strip(", ") if auto_prompt else negative_prompt
    )

    image = await _generate("/api/generate/image", {
        "prompt": full_prompt, "negative_prompt": full_negative,
        "width": 1024, "height": 1024, "model_id": image_model_id,
        "steps": None, "seed": seed, "batch_size": 1,
    }, ctx)
    if image.get("pending"):
        # Das Bild ist noch nicht fertig: dann image_to_3d mit seinem Asset, sobald job_status es liefert
        return {**image, "stage": "image",
                "hint": image["hint"] + " Then run image_to_3d on its asset_ids[0]."}
    if not image.get("ok"):
        return {"ok": False, "stage": "image", "error": image.get("error")}

    async with await _client() as c:
        assets = (await c.get(f"/api/jobs/{image['job_id']}/assets")).json()
    if not assets:
        return {"ok": False, "stage": "image", "error": "no image asset was generated"}

    mesh = await _generate("/api/generate/3d", {
        "image_asset_id": assets[0]["id"], "faces": faces, "seed": seed,
        "texture_size": texture_size, "background_mode": "birefnet",
        "clean_specks": True, "remove_background": True, "steps": 50,
        "project_front": project_front,
    }, ctx)
    if mesh.get("pending"):
        return {**mesh, "stage": "mesh", "image": image.get("files")}
    if not mesh.get("ok"):
        return {"ok": False, "stage": "mesh", "error": mesh.get("error"),
                "image": image.get("files")}

    return {
        "ok": True,
        "mesh": mesh.get("files"),
        "image": image.get("files"),
        "image_asset_id": assets[0]["id"],
        "prompt_used": full_prompt,
        "model_id": mesh.get("model_id"),
    }


@_tool(reads=True)
async def list_assets(kind: str | None = None, limit: int = 20, folder: str | None = None) -> list[dict[str, Any]]:
    """Most recently generated assets with prompt, path and model.

    Material of a Studio project lives in its own folder (assets/Studio/<project name>, see studio_get 'folder'):
    takes, exports, last frames for chains and uploads made there; generate_* and restore_image put their results
    there with project_id. The web UI's history shows it with its folder name.

    Args:
        kind: 'image', 'video', 'audio', 'mesh' or 'upload'; 'voice' (since 1.11.0) = the user's own voices ("My voices",
            for every project): id for voice_asset_id, name, language, said (the words read), seconds, path;
            None = everything.
        limit: Number of entries.
        folder: Only this folder: '' = the general history, 'Studio/<project name>' = a project's folder;
            None = everything.
    """
    if kind == "voice":
        async with await _client() as c:
            r = await c.get("/api/voices")
        base = await _asset_dir()
        return [] if r.status_code >= 400 else [
            {"id": v["id"], "kind": "voice", "name": v["name"], "language": v["language"], "said": v["said"],
             "seconds": v["seconds"], "path": str(base / v["filename"]), "created_at": v["created_at"]}
            for v in r.json()[:limit]
        ]
    params: dict[str, Any] = {"limit": limit, "present": True}
    if kind:
        params["kind"] = kind
    if folder is not None:
        params["folder"] = folder
    async with await _client() as c:
        assets = (await c.get("/api/assets", params=params)).json()
    base = await _asset_dir()
    return [
        {
            "id": a["id"], "kind": a["kind"], "prompt": a["prompt"], "model_id": a["model_id"],
            "path": str(base / a["filename"]), "folder": a.get("folder", ""),
            "created_at": a["created_at"],
        }
        for a in assets
    ]


@_tool()
async def delete_asset(asset_id: str) -> dict[str, Any]:
    """Deletes a single asset, including its file, from the history. It stays in the trash for one day: trash('restore')
    brings it back.

    Args:
        asset_id: ID from list_assets().
    """
    async with await _client() as c:
        r = await c.delete(f"/api/assets/{asset_id}")
        if r.status_code >= 400:
            return {"ok": False, "error": r.text[:300]}
        return r.json()


@_tool()
async def clear_history(kind: str | None = None, confirm: bool = False) -> dict[str, Any]:
    """Clears the generation history and deletes the associated files. They stay in the trash for one day: trash('restore')
    brings them back.

    Models are not affected, only generated assets. Studio project folders stay, and so does anything a Studio project
    uses (clips, takes, start images).

    Args:
        kind: 'image', 'audio' or 'video'; None = everything.
        confirm: Must be explicitly true, otherwise nothing happens.
    """
    if not confirm:
        return {"ok": False, "error": "confirm=true required -- this deletes the whole history (one day in the trash)."}
    async with await _client() as c:
        r = await c.delete("/api/history", params={"kind": kind} if kind else None)
        if r.status_code >= 400:
            return {"ok": False, "error": r.json().get("detail", r.text)}
        return r.json()


@_tool()
async def trash(action: str = "list", asset_ids: list[str] | None = None, confirm: bool = False) -> dict[str, Any]:
    """The trash of the history: what was deleted in the last 24 hours.

    Args:
        action: 'list', 'restore' (back into the history with prompt and settings) or 'empty' (delete for good, only when the
            user asks for it).
        asset_ids: IDs from the list; None = everything in the trash.
        confirm: Must be explicitly true for 'empty': this cannot be undone.
    """
    if action not in ("list", "restore", "empty"):
        return {"ok": False, "error": "action must be 'list', 'restore' or 'empty'."}
    if action == "empty" and not confirm:
        return {"ok": False, "error": "confirm=true required -- the files are gone for good after this."}
    async with await _client() as c:
        r = await (c.get("/api/trash") if action == "list" else c.post(f"/api/trash/{action}", json={"ids": asset_ids}))
        if r.status_code >= 400:
            return {"ok": False, "error": r.json().get("detail", r.text)}
        return r.json()


@_tool()
async def copy_asset(asset_id: str, destination: str) -> dict[str, Any]:
    """Copies an asset to any path, e.g. into Assets/Generated/ of a Unity project.

    Args:
        asset_id: ID from list_assets().
        destination: Target folder or full target file path.
    """
    import shutil

    async with await _client() as c:
        r = await c.get(f"/api/assets/{asset_id}")
        if r.status_code >= 400:
            return {"ok": False, "error": "Asset not found"}
        asset = r.json()

    src = (await _asset_dir()) / asset["filename"]
    dest = Path(destination)
    if dest.is_dir() or not dest.suffix:
        dest.mkdir(parents=True, exist_ok=True)
        dest = dest / Path(asset["filename"]).name  # ohne den Projektordner (Studio/<Projekt>/…)
    else:
        dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    return {"ok": True, "path": str(dest)}


# ------------------------------------------------------------------------------------------- Studio


# Die ausführliche Anleitung für Agenten (docs/AGENTS_MCP.md, seit 1.5.0 mit dem Setup ausgeliefert, Nutzer 3.12.2026:
# „stelle sicher dass ein agent auf einem anderem pc das studio anhand von mcp leitfaden und dokumentation bedienen
# kann“). Thema -> Überschriften (## …), deren Abschnitte samt Unterabschnitten zurückkommen, oder eine eigene Seite in docs/.
GUIDE_TOPICS: dict[str, tuple[str, ...] | str] = {
    "studio": ("Studio: whole videos from scenes",),
    "video": ("Video",),
    "images": ("Images",),
    "settings": ("Recommended settings at a glance",),
    "best": "SETTINGS.md",
    "minimax": "MINIMAX_QUALITY.md",  # seit 1.9.14, Nutzer: „dieses dokument soll am ende auch hilfe für die MCP Bots bieten“
    "music_video": "MUSIC_VIDEO.md",
    "greenscreen": "GREENSCREEN.md",
    "audio": ("Audio",),
    "photos": ("Old photos: restore, colorize, sharpen",),
    "3d": ("Image to 3D",),
    "workflow": ("Workflow", "Run times"),
    "hardware": ("VRAM: one card, one model", "Remote GPU: a rented server computes"),
    "remote_gpu": ("Remote GPU: a rented server computes",),
    "performance": "PERFORMANCE.md",
    "licenses": ("Licenses",),
    "errors": ("Reading errors correctly",),
}
# Was in einem Thema steht: für guide("topics") und die Liste der MCP-Ressourcen
GUIDE_ABOUT = {
    "rules": "the short rules of this server: order of a job, time, quality, what only the user decides",
    "overview": "every model with its strengths, prompt rules, measured times and licenses on one page",
    "studio": "whole films in the Studio: from an idea to a project, all commands, takes, edit, export",
    "video": "video models, prompts, start images, faces and voices over several clips",
    "images": "image models, prompts, editing, filling and extending pictures",
    "settings": "the measured settings at a glance, with the evidence",
    "best": "the best settings by task in short tables: images, video, sound, Studio, hardware",
    "minimax": "MiniMax H3: what it is good for, its prompt format, measured settings and times",
    "music_video": "a music video to the user's own song: lip sync, backing track, bar grid, eyes, with the MCP calls",
    "greenscreen": "keying people filmed in front of green: settings and tips",
    "audio": "sound effects, music, voices and singing",
    "photos": "repairing, colorizing and sharpening old photos",
    "3d": "from an image to a 3D model",
    "workflow": "the order of a job and the run times",
    "hardware": "graphics cards, their memory, and rented servers",
    "remote_gpu": "the rules for jobs on a rented server",
    "performance": "what makes it fast: where the seconds of a clip go, every option with its measured gain, two graphics cards, what was tried and dropped",
    "licenses": "licenses and commercial use",
    "errors": "what the error messages mean",
}
GUIDE_NAMES = {"musicvideo": "music_video", "music": "music_video", "green_screen": "greenscreen", "keying": "greenscreen",
               "speed": "performance", "fast": "performance", "optimization": "performance", "minimax_h3": "minimax", "minimax_quality": "minimax", "h3": "minimax", "instructions": "rules"}
RESOURCE_BYTES = 30_000  # ein Teil einer MCP-Ressource; dort ist das Programm des Agenten nicht bekannt


def _doc(name: str) -> str:
    """Eine Seite aus docs/: im Programmordner der Installation oder im Repo, sonst leer."""
    for path in (config.ROOT / "docs" / name, Path(__file__).resolve().parents[2] / "docs" / name):
        if path.exists():
            return path.read_text(encoding="utf-8")
    return ""


def _guide_sections(text: str, headings: tuple[str, ...]) -> str:
    out, keep = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            keep = line[3:].strip() in headings
        if keep:
            out.append(line)
    return "\n".join(out).strip()


def _guide_page(topic: str) -> str:
    """Der ganze Text zu einem Thema, leer, wenn seine Seite in dieser Installation fehlt."""
    if topic == "rules":
        return INSTRUCTIONS.strip()
    if topic == "overview":
        return OVERVIEW.strip()
    what = GUIDE_TOPICS[topic]
    return _doc(what).strip() if isinstance(what, str) else _guide_sections(_doc("AGENTS_MCP.md"), what)


def _guide_parts(text: str, limit: float) -> list[str]:
    """Teilt einen Text in Stücke von höchstens limit Bytes: an einer Überschrift, sonst an einem Absatz oder einer Zeile."""
    parts = []
    while len(text.encode("utf-8")) > limit:
        head = text.encode("utf-8")[:int(limit)].decode("utf-8", "ignore")
        cut = max(head.rfind(f"\n{'#' * n} ") for n in (2, 3, 4))
        for mark in ("\n\n", "\n"):
            if cut < len(head) * 0.6:
                cut = max(cut, head.rfind(mark))
        cut = cut if cut > 0 else len(head)
        parts.append(text[:cut].strip())
        text = text[cut:].strip()
    return [*parts, text]


def _guide_part(topic: str, part: int, limit: float) -> str:
    parts = _guide_parts(_guide_page(topic), limit)
    n = min(max(part, 1), len(parts))
    if len(parts) == 1:
        return parts[0]
    more = (f'The guide goes on: call guide("{topic}", part={n + 1}).' if n < len(parts) else "This was the last part.")
    return f"[{topic}, part {n} of {len(parts)}]\n\n{parts[n - 1]}\n\n[Part {n} of {len(parts)}. {more}]"


@_tool(reads=True, plain=True)
async def guide(topic: str = "overview", part: int = 1, ctx: Context | None = None) -> str:
    """The library of NVAI-open for agents: the rules and measurements behind every recommendation (the same text as
    docs/AGENTS_MCP.md on GitHub). Start with guide("overview"): every model with its strengths, the prompt rules,
    measured times and licenses, one page. Read guide("studio") and guide("video") before you build a Studio project from an
    idea, guide("images") before start images or other pictures, guide("settings") for the measured settings at a
    glance, guide("best") for the best settings by task (images, video, sound, Studio, hardware) in short tables,
    guide("minimax") before a MiniMax H3 clip (what it is good for, its prompt format, measured settings and times),
    guide("remote_gpu") before your first job on a rented server (its provider has rules that can cost the user the account).
    Read one topic per call.

    Args:
        topic: overview, studio, music_video, greenscreen, minimax, video, images, settings, best, workflow, audio, photos, 3d,
            hardware, remote_gpu, licenses, errors; "topics" lists the library with what is in each, "rules" repeats the short
            rules of this server. music_video is the whole recipe for a music video to the user's own song (lip sync, backing
            track, bar grid, eyes), with the MCP calls; greenscreen the settings and tips for keying people filmed in front
            of green.
        part: Long topics come in parts for programs that cut long answers; the last line of a part says how to go on.
    """
    key = (topic or "overview").strip().lower().replace("-", "_").replace(" ", "_")
    key = GUIDE_NAMES.get(key, key)
    if key not in GUIDE_ABOUT:
        return "The library of NVAI-open, one topic per call:\n" + "\n".join(f'- guide("{k}"): {v}' for k, v in GUIDE_ABOUT.items())
    return _guide_part(key, part, _limit(ctx, CLIENT_BYTES)) or f"The page for {key!r} is missing from this installation (folder docs)."


def _publish_library() -> None:
    """Die Themen auch als MCP-Ressourcen: Dort sucht ein Agent, wenn der Nutzer von der Bibliothek oder der Dokumentation
    spricht. Bis 1.14.0 war die Liste leer, und Codex meldete am 30.12.2026, es gebe keine."""
    for topic, about in GUIDE_ABOUT.items():
        count = len(_guide_parts(_guide_page(topic), RESOURCE_BYTES)) if _guide_page(topic) else 0
        for n in range(1, count + 1):
            server.add_resource(FunctionResource(
                uri=f"nvai://guide/{topic}" + (f"/{n}" if n > 1 else ""), mime_type="text/markdown",
                name=f"guide_{topic}" + (f"_{n}" if n > 1 else ""),
                title=f"NVAI-open guide: {topic}" + (f", part {n} of {count}" if count > 1 else ""),
                description=about[0].upper() + about[1:] + ".", fn=partial(_guide_part, topic, n, RESOURCE_BYTES)))


_publish_library()


@_tool()
async def ask_user_choice(title: str, groups: list[dict[str, Any] | str], intro: str = "",
                          project_id: str | None = None) -> dict[str, Any]:
    """Lets the user compare and choose between versions you made (since 1.9.11): NVAI-open opens a window with every
    group side by side, a magnifier at full resolution, a large view, a note per group and "None fits". "Compare" (since
    1.9.15) puts pictures or videos on top of each other: number keys switch at the same spot and, for videos, at the
    same moment, at 100 or 200 % -- the way to judge drafts, takes and settings.

    Use it whenever there are two or more versions of something: start and end images before every video run, drafts,
    takes, the same clip with another seed, setting or model, before and after a change (put the old version into
    "compare"), character pictures, voices, music. Do not send the user a list of file paths or a page of your own
    instead. Picks made by an agent alone often missed what the user had in mind (crossed eyes, wrong details), so do
    not choose yourself; look at the candidates with view_asset first and put what you noticed into each note. For a
    fair comparison change one thing at a time and name it in the label ("seed 7", "with start image", "refine").

    Then call choice_result(round_id, wait_s=600) until status is "answered" (the user may take a while; keep
    waiting, do not ask again). The answer lists per group the chosen asset ids, the user's note and whether the group
    should be made again ("redo": then change the prompt or seed as the note says and offer a new round).

    Args:
        title: Heading of the window, e.g. "Arctic storm, round 1: start images".
        groups: One per decision: {"id": "s1", "title": "Scene 1 · Calm before the storm", "text": optional hint,
            "candidates": [asset ids, or {"asset_id", "label", "note"}], "compare": optional pictures or clips shown for
            comparison only (the current start image, the version before), "multi": true to allow several picks,
            "scene_id" + "apply": "start_image" (set the pick as the scene's start image) or "take" (choose the pick as
            the scene's take) to enter the pick in the Studio project right away}. For a single decision a plain list
            of asset ids is enough (since 1.9.15).
        intro: A few sentences above the groups: what to choose and what happens next.
        project_id: The Studio project, needed for "apply".
    """
    async with await _client() as c:
        r = await c.post("/api/selection", json={"title": title, "groups": groups, "intro": intro,
                                                 "project_id": project_id})
        if r.status_code >= 400:
            return {"ok": False, "error": (r.json() or {}).get("detail") if r.headers.get("content-type", "").startswith(
                "application/json") else r.text}
        rnd = r.json()
    return {"ok": True, "round_id": rnd["id"], "url": f"{API}/#auswahl={rnd['id']}",
            "groups": [{"id": g["id"], "candidates": [x.get("filename") for x in g["candidates"]]} for g in rnd["groups"]],
            "hint": "NVAI-open shows the round as a window; the user can also open the url. Wait with "
                    "choice_result(round_id, wait_s=600)."}


@_tool(reads=True)
async def choice_result(round_id: str, wait_s: int = 0, ctx: Context | None = None) -> dict[str, Any]:
    """The user's answer to ask_user_choice (since 1.9.11). status "open" means not answered yet: call again with
    wait_s (at most 600). For each group: picks (asset ids with their file names), note, redo. With "apply" the picks
    are already in the Studio project (applied).

    Args:
        round_id: From ask_user_choice.
        wait_s: Wait up to this many seconds (at most 600) for the answer; 0 = answer at once.
    """
    loop = asyncio.get_running_loop()
    deadline = loop.time() + min(max(wait_s, 0), 600, _patience(ctx))
    async with await _client() as c:
        while True:
            r = await c.get(f"/api/selection/{round_id}")
            if r.status_code == 404:
                return {"ok": False, "error": f"unknown round: {round_id}"}
            rnd = r.json()
            if rnd["status"] != "open" or loop.time() >= deadline:
                break
            await asyncio.sleep(POLL_INTERVAL)
    out: dict[str, Any] = {"ok": True, "round_id": round_id, "status": rnd["status"]}
    ans = rnd.get("answer") or {}
    if rnd["status"] == "answered":
        names = {x["asset_id"]: x.get("filename") for g in rnd["groups"] for x in g["candidates"]}
        out["groups"] = [{"id": g["id"], "title": g["title"],
                          "picks": [{"asset_id": a, "filename": names.get(a)} for a in (ans.get("picks") or {}).get(
                              g["id"], [])],
                          "note": (ans.get("notes") or {}).get(g["id"], ""),
                          "redo": g["id"] in (ans.get("redo") or [])} for g in rnd["groups"]]
        out["applied"] = rnd.get("applied") or {}
    return out


@_tool(reads=True)
async def view_asset(asset_id: str, frames: int = 3, max_side: int = 1280) -> Any:
    """Shows an image, or frames spread over a video (start, middle, end), as pictures in this reply, so you can
    check a result yourself before you pass it on or build on it: faces and eyes, hands, lettering, whether the
    action happened, whether the start image was kept, black bars. For images the text also gives the measured face
    sizes (distance between the eyes at 1080 rows) with a verdict: under ~40 px the face falls apart in a video as
    soon as the head moves (recomputing under 30 px makes it crooked), so generate the shot again closer instead
    (medium shot or closer, only the people it needs); from about 70 px it held even while singing and shouting. The text
    also warns of black bars and names the lead-in of a Studio take that the edit skips (since 1.13.0). Works over a
    remote MCP connection too. Sound cannot be checked this way: ask the user to
    listen to speech, music and sound effects.

    Args:
        asset_id: From generate_*, studio_get (a scene's take) or list_assets.
        frames: For videos, 1 to 6 frames spread over the clip (default 3).
        max_side: Longest side of each picture in pixels, 512 to 1920; 1280 keeps faces and lettering judgeable.
    """
    from mcp.server.mcpserver import Image
    from . import sdcpp
    import tempfile
    async with await _client() as c:
        r = await c.get(f"/api/assets/{asset_id}")
        if r.status_code >= 400:
            return f"Asset not found: {asset_id}"
        a = r.json()
    # Hochgeladene Dateien (Art "upload", etwa das Foto des Nutzers als Vorlage) nach der Endung: Bild oder Video
    suffix = Path(a.get("filename") or "").suffix.lower()
    shown = a.get("kind")
    if shown == "upload":
        shown = ("image" if suffix in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff")
                 else "video" if suffix in (".mp4", ".webm", ".mov", ".mkv", ".m4v", ".avi") else "upload")
    if shown not in ("image", "video"):
        return f"{asset_id} is a {a.get('kind')} asset; only images and videos can be shown."
    src = (await _asset_dir()) / a["filename"]
    if not src.exists():
        return f"File missing: {src}"
    side = max(512, min(1920, int(max_side)))
    with tempfile.TemporaryDirectory(prefix="nvai-look-") as tmp:
        try:
            info = await asyncio.to_thread(sdcpp._tool, "look", str(src), tmp, str(max(1, min(6, int(frames)))),
                                           str(side))
        except RuntimeError as exc:
            return f"Could not read {a['filename']}: {exc}"
        times = [f["time"] for f in info.get("frames", [])]
        head = (f"{shown} {asset_id} ({a['filename']}), {info.get('width')} × {info.get('height')}"
                + (f", {info.get('duration')} s, frames at {times} s" if shown == "video" else "")
                + f". Prompt: {(a.get('prompt') or '')[:300]}")
        head += _picture_notes(a, info, times if shown == "video" else [])
        if shown == "image":  # gemessene Gesichtsgrößen (seit 1.9.1), damit zu kleine Gesichter auffallen
            head += await _faces_note(asset_id)
        return [head] + [Image(data=Path(f["path"]).read_bytes(), format="jpeg") for f in info.get("frames", [])]


def _picture_notes(a: dict[str, Any], info: dict[str, Any], times: list[float]) -> str:
    """Was an den gezeigten Bildern allein leicht untergeht (seit 1.13.0): der Vorlauf, den der Schnitt überspringt, und schwarze
    Balken. Anlass: Ein Agent nahm einen Clip ab, dessen Sprung ganz im Vorlauf lag, und einen mit Balken im Kinoformat."""
    out = ""
    lead = (a.get("meta") or {}).get("lead_in_s")
    if times and isinstance(lead, (int, float)) and not isinstance(lead, bool) and lead > 0:
        gone = [x for x in times if x < lead]
        out += (f" Lead-in: the Studio's edit starts this clip at {lead:.2f} s"
                + (f", so the frame{'s' if len(gone) > 1 else ''} at {', '.join(f'{x:g}' for x in gone)} s "
                   f"{'are' if len(gone) > 1 else 'is'} not in the film" if gone else "")
                + ". If the action is over by then, lay the clip in from its beginning (clip.add with in_s 0 at the same "
                  "start_s), or set the project's lead_in_s to 0 and generate the scene again.")
    bars = info.get("bars") or {}
    if bars:
        where = " and ".join(f"{side} {px} px" for side, px in bars.items())
        w = (info.get("width") or 0) - bars.get("left", 0) - bars.get("right", 0)
        h = (info.get("height") or 0) - bars.get("top", 0) - bars.get("bottom", 0)
        out += (f" WARNING: black bars ({where}); the picture itself is only {w} × {h}. Unless the user asked for that look, "
                "generate it again: videos from a start image in the video format, and start images with the last sentence "
                "\"The picture fills the whole frame from edge to edge.\"")
    return out


async def _faces_note(asset_id: str) -> str:
    """Satz zu den Gesichtern eines Bildes für view_asset (GET /api/assets/{id}/faces); leer, wenn die Messung fehlt."""
    try:
        async with await _client() as c:
            r = await c.get(f"/api/assets/{asset_id}/faces", timeout=120.0)
        if r.status_code >= 400:
            return ""
        d = r.json()
    except Exception:  # noqa: BLE001 - ohne Messung nur das Bild
        return ""
    fs = d.get("faces") or []
    if not fs:
        return " Faces: none found (no people, turned away, or too small to detect)."
    sizes = ", ".join(f"{round(f['eyes_1080'])} px" for f in fs[:4])
    flags = {f["code"]: f for f in d.get("flags") or []}
    small = (d.get("limits") or {}).get("small", 40)
    tight = (d.get("limits") or {}).get("tight", 70)
    if "small_face" in flags:
        verdict = (f" WARNING: the main face is too small ({round(flags['small_face']['value'])} px; under {small} px "
                   f"faces fell apart in a video as soon as the head moved, from about {tight} px they held while "
                   "singing and shouting). Generate the shot again closer (medium shot or closer, only the people it "
                   "needs) instead of fixing it.")
    elif "tight_face" in flags:
        verdict = (f" The main face is on the small side: it holds while the head stays calm; for singing, shouting or "
                   f"head movement go closer (from about {tight} px).")
    elif "side_faces" in flags:
        verdict = (f" {flags['side_faces']['count']} small faces besides the main one: their eyes often break in a "
                   "video; fewer people, further away and turned away, or closer.")
    else:
        verdict = " Size ok for a start image."
    return f" Faces (distance between the eyes at 1080 rows, largest first): {sizes}.{verdict}"


@_tool(reads=True)
async def system_check() -> dict[str, Any]:
    """Checks this computer the way the setup assistant in the app does (rule-based): graphics card and how it computes
    (NVFP4, INT8, ROCm or Vulkan), driver, PyTorch, system RAM, processor, the drive of the model folder with its bus,
    type and measured read speed, and findings with recommendations (for example a slow USB drive or little free
    space). Also the model this card should use per task (video, start images, images, music, voice, photos). Takes a
    few seconds because it measures the drive. Tell the user about every finding that is not 'ok'."""
    async with await _client() as c:
        r = await c.get("/api/setup", timeout=120.0)
        if r.status_code >= 400:
            return {"ok": False, "error": r.text[:300]}
        data = r.json()
    a = data.get("analysis") or {}
    return {"ok": True, "os": a.get("os"), "gpu": {k: (a.get("gpu") or {}).get(k) for k in
                                                     ("name", "vram_gb", "arch", "path", "driver")},
            "cpu": a.get("cpu"), "ram_gb": a.get("ram_gb"), "torch": a.get("torch"), "comfyui": a.get("comfyui"),
            "models_drive": a.get("models_drive"), "findings": a.get("findings"),
            "models_per_task": {x["task"]: (x.get("model") or {}).get("id") for x in (data.get("plan") or {}).get("tasks", [])}}


@_tool(reads=True)
async def estimate(kind: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """How long a planned call will take on this computer and what quality to expect, before you run it. Works on
    NVIDIA and on AMD Radeon; nothing is computed.

    Returns seconds (computing time once the job runs; null = unknown), cold (seconds that come on top now: 'start'
    of the GPU backend, 'load' of the model), total_s, source and source_note (how far to trust the figure:
    'history' = measured on this computer, 'estimate' = reference measurement scaled to this card, 'rough' =
    extrapolated, as on every Radeon and on the Vulkan engine), runs (own runs behind a 'history' figure), the
    settings the figure was computed for, hardware (the card, how it computes, time_basis) and quality:
    recommended (the model's measured best settings on this card), deviations (where this call differs from them and
    what that costs or saves), notes (measured
    remarks about the model, whether it fits into the card's memory). Tell the user the time before anything longer
    than a minute, and say so when the figure is rough.

    Args:
        kind: 'image', 'video', 'audio', 'speech', '3d', 'restore', 'upscale_video', 'expand_prompt', 'talking_photo',
            'singing' (song_asset_id, voice_asset_id), 'recompute_face', 'edit_video' or 'finalize_video' (these three are
            rough and take asset_id).
        params: The arguments you would pass to the matching tool (generate_image, generate_video, generate_audio,
            generate_speech, image_to_3d, restore_image, upscale_video, expand_prompt); the prompt is not needed.
            Leave out what you would leave out there: the active model and its recommended settings are filled in
            the same way. For a video you may give 'seconds' instead of 'frames'.
    """
    job_kind = _JOB_KIND.get(kind)
    if job_kind is None:
        return {"ok": False, "error": f"unknown kind: {kind}; one of {', '.join(_JOB_KIND)}"}
    p = {k: v for k, v in (params or {}).items() if v is not None and k != "prompt"}
    model_kind = kind if kind in ("image", "video", "audio", "speech", "3d") else None
    model: dict[str, Any] | None = None
    async with await _client() as c:
        dev = ((await c.get("/api/hardware")).json()).get("device") or {}
        if model_kind:
            model_id = p.get("model_id") or ((await c.get("/api/health")).json().get("active_models") or {}).get(model_kind)
            models = (await c.get("/api/models", params={"kind": model_kind})).json()
            model = next((m for m in models if m["id"] == model_id), None)
            if p.get("model_id") and model is None:
                return {"ok": False, "error": f"unknown {model_kind} model: {p['model_id']}"}
            if model is not None:
                p["model_id"] = model["id"]
    feats = (model or {}).get("features") or {}
    if kind == "video":
        if p.get("seconds") and not p.get("frames"):
            p["frames"] = int(round(float(p["seconds"]) * float(p.get("fps") or feats.get("fps") or 16))) + 1
        p.pop("seconds", None)
    async with await _client() as c:
        r = await c.post("/api/estimate", json={"items": [{"kind": job_kind, "params": p}]})
        if r.status_code >= 400:
            return {"ok": False, "error": r.text[:300]}
        item = (r.json().get("items") or [{}])[0]
    p.update(item.get("filled") or {})  # was der Server für diesen Auftrag einsetzt (preselect.py, seit 1.9.16)
    seconds, cold = item.get("seconds"), item.get("cold") or {}
    out: dict[str, Any] = {
        "ok": True, "kind": kind, "model_id": p.get("model_id"),
        "seconds": round(seconds) if seconds is not None else None, "cold": cold,
        "total_s": round(seconds + sum(cold.values())) if seconds is not None else None,
        "source": item.get("source"), "source_note": _SOURCE_NOTE.get(item.get("source") or "unknown", ""),
        "runs": item.get("runs", 0),
        "settings": {k: p[k] for k in ("width", "height", "frames", "fps", "quality", "steps", "batch_size",
                                       "seconds", "int8_attention", "sparse_attention", "step_cache", "own_kernels") if p.get(k) is not None},
        "hardware": _hardware_brief(dev),
    }
    if model is not None and not model.get("installed"):
        out["not_installed"] = True
    if item.get("unusable"):
        out["runs_here"] = False  # etwa 3D und Kandinsky 6 auf einer Radeon: der Grund steht in quality.notes
    quality: dict[str, Any] = {}
    notes: list[str] = []
    rec = feats.get("recommended") or {}
    if rec:
        quality["recommended"] = rec
    deviations: list[str] = []
    if p.get("own_kernels") is False and feats.get("own_kernels"):
        deviations.append("own_kernels off: the same accuracy, but slower" + (" and more graphics memory" if kind == "video" else ""))
    if kind == "video":
        w, h = int(p.get("width") or 0), int(p.get("height") or 0)
        if rec.get("size") and w and w * h < rec["size"][0] * rec["size"][1] * 0.9:  # 0,9: ein anderes Seitenverhältnis
            deviations.append(f"{w}x{h} is smaller than the recommended {rec['size'][0]}x{rec['size'][1]}: faster, "
                              "less detail (faces and small things suffer first)")
        fixed = p.get("end_image_asset_id") or p.get("loop") or p.get("guide_asset_id")
        if rec.get("quality") == "dfr" and feats.get("dfr") and p.get("quality") != "dfr" and not fixed:
            deviations.append("quality 'standard' instead of the recommended 'dfr': about two thirds of the time, less "
                              "detail held over the length of the clip")
        if rec.get("int8_attention") and p.get("int8_attention") is False:
            deviations.append("int8_attention off: slower, measured as an equivalent picture")
        vram, frames, fps = float(dev.get("vram_gb") or 0), int(p.get("frames") or 0), float(p.get("fps") or 24)
        most = int((feats.get("draft_final") or {}).get("final_max_frames") or 0)
        if p.get("quality") == "refine" and most and frames > most and 0 < vram < 23:
            deviations.append(f"longer than {most / fps:.1f} s in 'refine': "
                              + ("not measured on cards with up to 16 GB, the memory can run out; split it into several clips"
                                 if feats["draft_final"].get("final_beyond") == "unmeasured" else
                                 "on cards with up to 16 GB the picture can jump midway; split it into several clips or "
                                 "compute it at 768p"))
        fits = (p.get("own_kernels") is False and feats.get("mp_frames_plain") or feats.get("mp_frames") or {}).get("standard" if p.get("quality") != "dfr" else "dfr48" if p.get("temporal_upscale") else "dfr")
        if fits and w and w * h / 1e6 * frames > fits:
            deviations.append(f"too long for this card's graphics memory at {w}x{h}: up to {fits / (w * h / 1e6) / fps:.1f} s fit, "
                              "beyond that it takes many times longer; compute shorter clips, then extend_asset_id or "
                              "chain_asset_id")
    default_steps = feats.get("steps")
    if p.get("steps") and default_steps and int(p["steps"]) < int(default_steps) and not p.get("loras"):
        deviations.append(f"{p['steps']} steps instead of the model's {default_steps}: faster, softer (a draft)")
    if deviations:
        quality["deviations"] = deviations
    if feats.get("tested"):
        notes.append(str(feats["tested"]))
    if model is not None:
        if model.get("gpu_note"):
            notes.append(str(model["gpu_note"]))
        if model.get("fits_vram") == "nein":
            notes.append("Larger than this card's free memory: the weights are streamed in at every step. That "
                         "works, the result is the same, it only takes longer.")
        if model.get("warning"):
            quality["license_warning"] = model["warning"]
    if dev.get("vendor") == "amd" and not dev.get("cpu_mode"):
        notes.append("AMD Radeon through ROCm is experimental: the recommended settings above are already the ones "
                     "for this card (LTX-2.5 at 1280x704 in standard quality instead of 1080p with DFR); 3D needs "
                     "NVIDIA.")
    if dev.get("path") == "vulkan":
        notes.append("This card computes through the Vulkan engine: use the models marked as recommended; they come "
                     "without the extras of the larger models (DFR, end image, video LoRAs).")
    if notes:
        quality["notes"] = notes
    if quality:
        out["quality"] = quality
    return out



@_tool(reads=True)
async def recommend(task: str, seconds: float | None = None, max_minutes: float | None = None) -> dict[str, Any]:
    """Orientation before you plan a job (since 1.9.14): for a task, the measured best way on THIS computer with the
    best quality in an acceptable time, the alternatives with the reason they come second, what to avoid, and the time
    of each suggested call on this card (the same figure estimate() gives). Call it first when you plan images, video,
    sound, voices or 3D, follow 'best' unless the user wants otherwise, then read guide(<guide>) for the details.

    Args:
        task: talking_closeup (calm close-up with speech, MiniMax H3 when licensed), speaks_recording (a person speaks a
            given recording: LongCat, LTX-2.5), scene_with_people (LTX-2.5 with a start image), fast_body_motion (Wan 2.2 A14B), long_take (cuts and chains instead of one long take),
            image_final, image_text, image_photo, image_edit, sound_effect, music, voice, singing, mesh; an unknown task lists
            them all. Simple synonyms work (dialogue, dance, poster, sfx, 3d ...).
        seconds: Planned clip or sound length; the time estimates use it.
        max_minutes: Time budget per call. If the best way takes longer, within_budget names the best alternative
            that fits, and over_budget is true.

    Returns:
        best (model_id, name, installed, tool, suggested_params, settings, measured, limits, estimate), alternatives
        (the same, with why_not_first when a way is blocked on this computer: no license, no NVIDIA card),
        avoid, guide (the guide() topic to read), card.
    """
    from . import orientation
    async with await _client() as c:
        models = (await c.get("/api/models")).json()
        device = ((await c.get("/api/hardware")).json()).get("device") or {}
        out = orientation.pick(task, models, device)
        if not out.get("ok"):
            return out
        for row in [out["best"], *out["alternatives"]]:
            if not row or not row.get("model_id"):
                continue
            # Wege aus mehreren Clips (lange Einstellung): die Länge je Clip bleibt, gezählt werden die Clips
            clip = row.get("clip_s")
            p = {**row["suggested_params"], **({"seconds": seconds} if seconds and not clip and row["kind"] != "singing" else {})}
            row["suggested_params"] = p
            if row["kind"] == "singing":  # ohne Lied gibt es keine Länge: 3 Minuten, wenn niemand eine nennt
                p = {**p, "song_s": seconds or 180}
            kind = _JOB_KIND.get(row["kind"])
            try:
                r = await c.post("/api/estimate", json={"items": [{"kind": kind, "params": p}]})
                est = (r.json().get("items") or [{}])[0]
            except (httpx.HTTPError, ValueError, IndexError):
                est = {}
            row["estimate"] = {"seconds": est.get("seconds"), "source": est.get("source"), "cold": est.get("cold") or {}}
            if clip and seconds and est.get("seconds") is not None:
                n = max(1, -(-int(round(float(seconds) * 10)) // int(clip * 10)))
                row["estimate"].update({"clips": n, "per_clip_seconds": est["seconds"],
                                        "seconds": round(est["seconds"] * n, 1)})
    if max_minutes and out.get("best"):
        limit = float(max_minutes) * 60

        def secs(row: dict[str, Any]) -> float | None:
            return (row.get("estimate") or {}).get("seconds")

        if (secs(out["best"]) or 0) > limit:
            out["over_budget"] = True
            fits = [a for a in out["alternatives"] if not a.get("why_not_first") and secs(a) is not None
                    and secs(a) <= limit]
            if fits:
                out["within_budget"] = fits[0]
    if out.get("best") is None:
        out["note"] = "No way for this task works on this computer yet; see why_not_first in the alternatives."
    return out

@_tool()
async def studio_song(asset_id: str | None = None, action: str = "analyze", project_id: str | None = None,
                      path: str | None = None) -> dict[str, Any]:
    """Music video (since 1.9.3): the user's song in a Studio project. Read guide('music_video') first.

    action 'add' (start here): with project_id and either path (a local audio file, uploaded into the project
    folder) or asset_id, lays the song on A1 from 0 s, sets music_first (effects stay under the music), measures
    tempo and bars and starts separating the vocals. Returns song_asset_id, clip_id, the analysis and the
    separation state.
    action 'analyze': tempo (bpm, with bpm_double because rock is often found at half tempo), beat_s, bar_s,
    grid_s (the cut grid: one bar or half a bar, 1-2.2 s; give scenes whole multiples of it, 2-4 s),
    first_downbeat_s (the first grid line; if the video starts at song second 0, the first scene is that much
    longer), duration_s, downbeats_first.
    action 'separate': splits off the vocals (Mel-RoFormer from the Audio area, about 30 s for a 2.5 min song) and
    puts the backing track into the project folder; scenes with params.song_sync='backing' use it. Runs in the
    background: call action 'separation' until status is 'done'; 'missing' names what to set up in the Audio area.

    Args:
        asset_id: The song (an audio asset id); for 'add' alternatively path.
        action: add, analyze, separate or separation.
        project_id: Studio project ('add', 'separate').
        path: Local audio file for 'add' (MP3, WAV, FLAC, OGG, M4A). Use only songs the user may use.
    """
    async with await _client() as c:
        if action == "add":
            if not project_id:
                return {"ok": False, "error": "project_id is required for 'add'"}
            pr = await c.get(f"/api/studio/projects/{project_id}")
            if pr.status_code >= 400:
                return {"ok": False, "error": pr.text[:300]}
            folder = pr.json().get("folder") or ""
            if not asset_id:
                if not path or not Path(path).is_file():
                    return {"ok": False, "error": f"file not found: {path}"}
                f = Path(path)
                up = await c.post("/api/upload", files={"file": (f.name, f.read_bytes())}, data={"folder": folder},
                                  timeout=300.0)
                if up.status_code >= 400:
                    return {"ok": False, "error": up.text[:300]}
                asset_id = up.json()["id"]
            cmd = await c.post(f"/api/studio/projects/{project_id}/command", json={"command": "batch", "params": {
                "commands": [{"command": "clip.add", "params": {"track": "A1", "asset_id": asset_id, "start_s": 0,
                                                                "in_s": 0}},
                             {"command": "project.update", "params": {"music_first": True}}]}})
            if cmd.status_code >= 400:
                return {"ok": False, "error": cmd.text[:300]}
            res = cmd.json().get("result") or {}
            results = res.get("results") if isinstance(res, dict) else None
            clip_id = (results[0] or {}).get("id") if isinstance(results, list) and results else None
            an = await c.post("/api/studio/song/analyze", json={"asset_id": asset_id}, timeout=900)
            analysis = {k: v for k, v in an.json().items() if k not in ("beats", "downbeats")} \
                if an.status_code < 400 else {"error": an.text[:300]}
            if an.status_code < 400:
                analysis["downbeats_first"] = (an.json().get("downbeats") or [])[:16]
            sep = await c.post("/api/studio/song/separate", json={"asset_id": asset_id, "project_id": project_id})
            separation = sep.json() if sep.status_code < 400 else {"status": "none", "missing": sep.text[:300]}
            return {"ok": True, "song_asset_id": asset_id, "clip_id": clip_id, "analysis": analysis,
                    "separation": separation}
        if not asset_id:
            return {"ok": False, "error": "asset_id is required"}
        if action == "analyze":
            r = await c.post("/api/studio/song/analyze", json={"asset_id": asset_id}, timeout=900)
        elif action == "separate":
            r = await c.post("/api/studio/song/separate", json={"asset_id": asset_id, "project_id": project_id})
        elif action == "separation":
            r = await c.get("/api/studio/song/separate", params={"asset_id": asset_id})
        else:
            return {"ok": False, "error": "action must be add, analyze, separate or separation"}
        if r.status_code >= 400:
            return {"ok": False, "error": r.text[:300]}
        data = r.json()
    if action == "analyze":
        data = {k: v for k, v in data.items() if k not in ("beats", "downbeats")} | {
            "downbeats_first": (data.get("downbeats") or [])[:16]}
    return {"ok": True, **data}


@_tool()
async def studio_transcribe(project_id: str, clip_id: str, language: str = "auto", wait: bool = True) -> dict[str, Any]:
    """Subtitles from the original recording (since 1.9.3): Whisper large-v3 recognises the sound of one clip of the
    edit (an audio clip or a video clip with sound) and puts every sentence with its timing onto a subtitle text track
    (burned in on export) and into the SRT that the export writes next to the film. The sound stays unchanged.

    Use it for dialogue or narration the user recorded (any language Whisper knows, e.g. 'tr' for Turkish); scenes
    whose line is in the prompt already get subtitles from text.subtitles. Afterwards read the lines back
    (studio_get, texts with auto='subtitles') and let the user check them: Whisper can mishear names and rare words;
    fix a block with text.update, the correction survives a rebuild and goes into the SRT.

    Args:
        project_id: Studio project.
        clip_id: The clip whose sound is recognised (not one that plays backwards).
        language: 'auto' (Whisper detects it), or a code such as 'tr', 'de', 'en', 'fr', 'es', 'ar', 'fa', 'ru'.
        wait: True blocks until done (about 30 s for a short clip, the model loads once); False returns at once,
            then call again with wait=True or read status via studio_get.
    """
    async with await _client() as c:
        r = await c.post(f"/api/studio/projects/{project_id}/transcribe", json={"clip_id": clip_id, "language": language})
        if r.status_code >= 400:
            return {"ok": False, "error": r.text[:300]}
        st = r.json()
        waited = 0.0
        while wait and st.get("status") == "running" and waited < 1800:
            await asyncio.sleep(3)
            waited += 3
            g = await c.get(f"/api/studio/projects/{project_id}/transcribe", params={"clip_id": clip_id})
            if g.status_code >= 400:
                return {"ok": False, "error": g.text[:300]}
            st = g.json()
        if st.get("status") != "done":
            return {"ok": st.get("status") == "running", **st}
        pr = await c.get(f"/api/studio/projects/{project_id}")
        lines = ((pr.json().get("transcripts") or {}).get(clip_id) or {}).get("lines") if pr.status_code < 400 else None
    return {"ok": True, **st, "sentences": lines,
            "note": "Times are seconds in the clip's file; the subtitle blocks on the text track follow the clip. "
                    "Show the text to the user and correct mistakes with text.update."}


@_tool(reads=True)
async def studio_estimate(project_id: str, scene_ids: list[str] | None = None, final: bool = False) -> dict[str, Any]:
    """Estimated computing time per scene before you generate, built from the same requests as studio_generate:
    measured on this machine once a model has run twice ('history'), otherwise estimated from the hardware catalog
    ('estimate', 'rough'), plus the cold start of the engine and model loading. Tell the user the total before a long
    run and let them shorten it (fewer scenes, draft size, standard instead of DFR).

    Args:
        project_id: From studio_projects or studio_create.
        scene_ids: Only these scenes; default every scene without a take.
        final: Finishing the drafts, as studio_generate(final=True) would (since 1.9.16).
    """
    async with await _client() as c:
        r = await c.post(f"/api/studio/projects/{project_id}/estimate",
                         json={**({"scene_ids": scene_ids} if scene_ids else {}), **({"final": True} if final else {})})
        if r.status_code >= 400:
            return {"ok": False, "error": r.text[:300]}
        scenes = r.json().get("scenes") or {}
    known = [s.get("seconds") for s in scenes.values() if s.get("seconds") is not None]
    # Kaltstart einmal, Laden einmal je Modell (die Schlange ordnet nach Modell, studio.generate)
    start = max([(s.get("cold") or {}).get("start", 0.0) for s in scenes.values()] or [0.0])
    loads = {s.get("model_id"): (s.get("cold") or {}).get("load", 0.0) for s in scenes.values()}
    total = round(sum(known) + start + sum(loads.values())) if known else None
    return {"ok": True, "scenes": scenes, "total_s": total, "unknown": len(scenes) - len(known)}


@_tool(reads=True)
async def studio_projects() -> list[dict[str, Any]]:
    """Studio projects (newest first): id, name, number of scenes and clips, length of the edit in seconds."""
    async with await _client() as c:
        return (await c.get("/api/studio/projects")).json()


@_tool()
async def studio_create(name: str, width: int = 1920, height: int = 1080, fps: int = 24) -> dict[str, Any]:
    """Creates a Studio project and returns it in compact form (times in seconds).

    A project has two timelines. The COMPOSITION holds scenes (a prompt, a model, a duration) on four lanes:
    'video' (video clips or still images), 'voice', 'music', 'sfx', plus markers that say what goes where. The EDIT
    holds the real clips on tracks V1, V2 (above V1), A1, A2; track.add adds more. Typical flow: studio_create ->
    one scene.add per shot -> studio_generate(wait=True) -> check the takes -> edit.conform -> markers / cuts ->
    studio_export.

    Args:
        name: Project name.
        width, height: Frame size, e.g. 1920 x 1080 (YouTube) or 1080 x 1920 (Shorts).
        fps: Frame rate of the edit (24 matches LTX-2.5).
    """
    async with await _client() as c:
        r = await c.post("/api/studio/projects", json={"name": name, "width": width, "height": height, "fps": [fps, 1]})
        if r.status_code >= 400:
            return {"ok": False, "error": r.text[:300]}
        pid = r.json()["id"]
        return (await c.get(f"/api/studio/projects/{pid}", params={"format": "summary"})).json()


@_tool()
async def studio_plan_scenario(scenario: str, seconds: float = 60.0, style: str = "", character: str = "") -> dict[str, Any]:
    """Split a whole scenario into shots of 3 to 5 seconds for a long video (since 1.6.0), written by the local
    language model. Each shot: seconds, continues (true = no cut, chain it to the shot before with chain_from so its
    last frames carry over; false = a cut with its own start image), prompt (LTX-2.5 picture prompt in English),
    line (spoken words, empty when nobody speaks) and speaker. At most four continuations in a row, then a cut
    (reanchor=true) so face and colour do not drift. fallback=true means the model returned no readable storyboard and
    the sentences were spread evenly: check every shot. Blocks until done (about 1-3 min per minute of film).
    Build the project from it with studio_create and studio_command (scene.add with chain_from for continuing shots);
    the user can also use the Studio assistant's path 'A long video from a scenario', which does the same.

    Args:
        scenario: The whole story in any language.
        seconds: Wanted length of the film, 3-300.
        style: Visual style for every shot in English, e.g. 'A cinematic live-action shot with natural light.'
        character: The main character's look, repeated in every shot so it stays the same.
    """
    async with await _client() as c:
        r = await c.post("/api/studio/scenario/plan", timeout=1800.0,
                         json={"scenario": scenario, "seconds": seconds, "style": style, "character": character})
        if r.status_code >= 400:
            try:
                return {"ok": False, "error": r.json().get("detail")}
            except ValueError:
                return {"ok": False, "error": r.text[:400]}
        return {"ok": True, **r.json()}


@_tool(reads=True)
async def studio_get(project_id: str, conform_plan: bool = False) -> dict[str, Any]:
    """A Studio project in compact form: scenes (status empty/running/done/error, take, error, hints), markers (kind,
    name, comment, params, done), tracks (hidden, muted), clips (track, start_s, end_s, speed, transition) and the
    edit length. Finished generation jobs are already entered as takes. A scene with 'stale' continues an earlier
    scene but its take began from an older take of that scene (stale.reason says which): regenerate it with
    studio_generate, or, if the user wants to keep it, scene.update params.chain_keep = {take, source} with the take ids
    from 'stale' (studio_command). A scene with 'seam' (since 1.6.0) continues an earlier scene but its picture jumps
    visibly where the carried frames end (step: % change, jump: times the clip's usual motion): regenerate it, or keep
    it with scene.update params.seam_keep = <take id>. 'take_checks' (since 1.9.0) lists per take what the take
    check found (still, still_part, frozen, rim_still, small_face, tight_face): still frames do not show these, so
    read them before choosing a take; the driving direction it does not see. Exports of projects with spoken lines
    carry an SRT
    (meta.subtitles). Markers of kind 'ai' that are not done are
    tasks the user left for you: carry them out, then set them done with marker.update. 'folder' is the project's
    own folder on disk (assets/Studio/<name>, renamed with the project): its takes, exports and last frames land
    there, and list_assets(folder='Studio/<name>') lists them. Start or reference images for the project: pass
    project_id to generate_image (generate_video, generate_audio, restore_image) and they land there too.

    Args:
        project_id: The project.
        conform_plan: Also return what edit.conform would do (create / replace / same per scene, the clips a new
            clip would cover, takes already in the edit, clips the user has cut). Before conforming again into an
            edit the user has worked on, read it and pass scenes / overwrite instead of overwriting blindly.
    """
    async with await _client() as c:
        r = await c.get(f"/api/studio/projects/{project_id}", params={"format": "summary"})
        if r.status_code >= 400:
            return {"ok": False, "error": r.text[:300]}
        out = r.json()
        if conform_plan:
            out["conform_plan"] = (await c.get(f"/api/studio/projects/{project_id}/conform")).json()
        return out


@_tool()
async def studio_command(project_id: str, command: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Runs one Studio command (the same the web interface uses). Times as seconds with
    the suffix _s (start_s, duration_s, at_s, in_s, to_s) or in ticks (254 016 000 000 per second). Unknown fields
    change nothing, the answer lists them under ignored with the closest name.

    Commands:
      scene.add     lane (video|voice|music|sfx), prompt, title, kind (video|image|audio), model_id, start_s
                    (default: end of the lane), duration_s (default 5; voice: up to the end of the video
                    scene above it, music: to the end of the film, sfx 4), params (seed, width, height,
                    image_asset_id = start image of a video scene, quality = dfr|standard for LTX-2.5,
                    audio_asset_id = a given sound such as an approved spoken line, controlnet_image_asset_id = a
                    template for the structure, see generate_image ...)
      scene.update  id + any of title, prompt, kind, model_id, lane, chain_from (scene id this one continues:
                    LTX-2.5 carries its last 25 frames over, otherwise its last frame becomes the start image),
                    params (merged), start_s, duration_s. Options another model does not have stay in params, unused
      scene.delete  id
      scene.take    id, asset_id: choose a take or add any asset as a take
      marker.add    at_s, kind (place|transition|chain|audio|ai|note), name, comment, duration_s, params
                    (place: scene_id, track; transition: seconds; audio: scene_id)
      marker.update id + fields, done (true when an 'ai' task is finished); marker.delete id
                    A 'transition' marker (params seconds, transition) acts at once on a video clip starting there.
      edit.conform  puts the chosen takes into the edit, swaps regenerated media into linked clips, applies the
                    place/transition/audio markers. Optional scenes=[ids] (only these) and overwrite=[ids] (new
                    clips that would cover others); check first with studio_get(conform_plan=True)
      clip.add      track (V1, V2 ... A1, A2 ...), asset_id, start_s, in_s, duration_s or out_s, speed, gain_db
                    (overwrites what lies below)
      clip.move     id, start_s, track, or moves=[{id, start_s, track}] for a group (they keep their gaps)
      clip.trim     id + edge (start|end) + to_s, or in_s/out_s (media time)
      clip.razor    at_s, track (all tracks if omitted);  clip.delete ids, ripple
      clip.update   id, gain_db, muted, transition ({kind: dissolve|dip_black|dip_white|wipe, duration_s} or
                    null), speed (1.0 = 100 %, 0.1 to 10; in/out stay media time, the length changes; if the
                    longer clip runs into the next one, add overlap: clamp | ripple | overwrite); on video
                    tracks also scale (1.0 = 100 %, 0.1 to 8, used without keyframes), anchor [x, y] (focus
                    point 0 to 1 that stays in place, default center), scale_keys [{at_s (media time), value}],
                    reverse / mirror (true|false: play backwards with the sound, or swap left and right; computed
                    once as a derived file, in/out keep the same stretch, a new take of the scene plays the same way)
      clip.key      scale keyframe: id + at_s (timeline position) + value sets or replaces it, + delete=true
                    removes it, clear=true removes all; linear in between, below 1.0 the track below shows
                    (picture in picture). Keyframes stick to media time, so cuts and speed keep them in place
      clip.align_faces  id of the incoming clip with a dissolve: scales the outgoing clip a little (about
                    1.03) so the eyes of both clips meet; against double eyes in a crossfade of the same person.
                    Refuses already scaled clips
      text.add      text block on a text track (T1, T2 ... above all video tracks, made when needed): start_s, duration_s (default 3), track (else the first free one), preset (title |
                    subtitle | lower_third | credits | typewriter | clean = the look of a new text | the name of one of
                    the user's own presets; a preset sets the whole look), text (line breaks allowed), font (any installed
                    family, GET /api/studio/fonts), bold, italic, uppercase, size (share of the picture height,
                    0.08), color #rrggbb, opacity, align, line_height, letter_spacing, x/y (centre of the block,
                    share of width/height), stroke {width, color}, shadow {on, color, opacity, blur, dx, dy}, box
                    {on, color, opacity, pad, radius} (sizes as a share of the font size), anim_in/anim_out {kind:
                    none|fade|slide_up|slide_down|slide_left|slide_right|zoom|pop|type, seconds}
      text.update   id + the same fields, start_s, duration_s, track;  text.delete id or ids
      text.key      id + at_s (timeline position) + any of x, y, scale, opacity, rotation (degrees, clockwise):
                    sets or completes the key there; delete=true / clear=true. Linear between keys; without keys
                    the block's own x/y/opacity hold
      clip.detach_audio  id or ids of video clips with sound: the sound goes as a clip of its own onto the first
                    free audio track (same place, in/out, speed, volume), the video clip is muted
      clip.link     ids: one unit that clip.move, clip.razor and clip.delete take along (unlinked=true for
                    only the named clips); ids + unlink=true separates them again
      track.add     kind (video: new top track, audio: new bottom track); track.delete id (not V1/A1);
                    voice lines get their own audio track (lane "voice", named Voice/Stimme), added by the
                    first edit.conform and again after it was deleted
      track.update  id, hidden (video picture off), muted (sound off) -- both also apply to the export
      batch         commands=[{command, params}] as one undo step
      project.update name, width, height, fps, video_quality ("dfr" = best: LTX-2.5 with DFR, MiniMax H3 in two
                    passes at 1080p; "standard" = faster; "draft" = only the first stage of each clip (LTX-2.5 at half
                    size), soft, with the real motion and sound, then studio_generate(final=True) finishes the same
                    clips; a scene differs with params.quality, "draft" included), loras
                    [{model_id, strength}] = the look of the whole project (replaces the list): used by default in
                    every image and video scene whose model they fit, also in its start image; a scene switches one
                    off with params.loras_off [model_id]; style (id, see cast_generate) and style_text (own words) =
                    the art style of the whole film: cards, start images and clips get it by themselves,
                    a scene differs with params.style (an id, or "none")
      character.add name, kind, facts {gender, age, ...} (cast_generate lists them per kind; character.update
                    changes only the named ones, null removes one), description, style_id, refs,
                    loras [{model_id, strength}] (the character's look; per scene the LoRAs that fit the
                    scene's model are used and their trigger words go in front of the prompt), and a voice like a
                    voice scene: voice (description), voice_from (same voice as that voice scene),
                    voice_asset_id + voice_text (a recording), accent (keep|remove), language. Returns its id.
                    from_lora <LoRA id> makes the character from a LoRA: name, strength and, if it was
                    trained in NVAI-open, main image and description; add a description with the colors otherwise.
                    variant {of: card id, mode: "same" | "match", change, look: card id} makes it from
                    another card: other clothes, another color, or a matching new one (cast_generate explains it).
                    scene <scene id> puts it into that scene. A scene switches a card's LoRA off with
                    params.loras_off; the start image then follows the card's pictures. Two characters from two
                    LoRAs mix in one picture (2 of 2 measured): give both cards a main image, FLUX 3 then draws
                    them from the pictures.
                    character.update id + any of these (loras replaces the list); character.delete id
                    (the same card in the Studio and under Generate, gone in both; for one day character.restore id
                    brings it back)
                    Assign it: image/video scenes params.characters=[ids] (who is in the picture), voice scenes
                    params.character=id (who speaks, with the character's voice), video scenes
                    params.audio_from=<voice scene id>: that line becomes the clip's sound and LTX-2.5 moves the
                    lips to it, so the character speaks with its own voice (the voice scene is generated first,
                    and edit.conform does not lay the line a second time). A described voice differs per seed:
                    give the character voice_from or a recording once one line is approved.

    Args:
        project_id: From studio_projects or studio_create.
        command: One of the commands above.
        params: The command's parameters.
    """
    async with await _client() as c:
        r = await c.post(f"/api/studio/projects/{project_id}/command", params={"format": "summary"},
                         json={"command": command, "params": params or {}})
        if r.status_code >= 400:
            return {"ok": False, "error": r.text[:400]}
        body = r.json()
        return {"ok": True, "result": body["result"], "project": body["project"],
                **({"ignored": body["ignored"], "hint": "The command does not use these fields, they changed nothing. "
                    "The name in brackets is the closest one it knows."} if body.get("ignored") else {})}


@_tool()
async def studio_reformat(project_id: str, format: str = "9:16", name: str = "", scene_id: str | None = None,
                          center: float | None = None, wait: bool = True) -> dict[str, Any]:
    """Version of an approved Studio project in another aspect ratio (since 1.9.5): "9:16" (Shorts, Reels, TikTok),
    "4:5", "1:1" or "16:9". Copies the character cards, the scenes (timing, prompts, settings, ♪ To the song), the
    sound, the texts and the markers into a new project; every video scene gets a crop of its approved picture (the
    start image of its chosen take) as its new start image, sharpened and enlarged with SeedVR2 (an end image is cut at
    the same place), and stills get the crop as their take. Nothing is invented: new start images in the other format made the vehicles up anew and extending
    repeated the subject. It renders no videos. Check every crop with view_asset before you generate: the scene's
    params.reframe.cut says when a face or a busy edge sits on the border or no face is whole in the crop (the video
    model invents what is cut off as soon as it moves in); params.reframe.end.cut says it for the end image. Move such a crop with scene_id and center (0 = left or top,
    1 = right or bottom; leave center empty to let the Studio choose again). wait=True waits until all crops are in
    (a few seconds per scene).

    Args:
        project_id: The approved project; for moving a crop the new version.
        format: "9:16", "4:5", "1:1" or "16:9".
        name: Name of the new project; empty = the old name plus the format.
        scene_id: Only this scene: cut its start image again.
        center: Where the crop sits, 0 (left or top) to 1 (right or bottom); empty = the Studio chooses.
    """
    async with await _client() as c:
        if scene_id:
            r = await c.post(f"/api/studio/projects/{project_id}/scenes/{scene_id}/reframe", json={"center": center})
            return {"ok": r.status_code < 400, **(r.json() if r.status_code < 400 else {"error": _detail(r)})}
        r = await c.post(f"/api/studio/projects/{project_id}/reformat", json={"format": format, "name": name})
        if r.status_code >= 400:
            return {"ok": False, "error": _detail(r)}
        made = r.json()
        if not wait:
            return {"ok": True, **made, "hint": "Crops are being made; poll studio_get and look at params.reframe."}
        pid = made["project"]
        scenes: list[dict[str, Any]] = []
        for _ in range(240):  # bis 20 min: Zuschnitte sind schnell, SeedVR2 wartet hinter laufenden Videos
            await asyncio.sleep(5)
            pr = await c.get(f"/api/studio/projects/{pid}")
            if pr.status_code >= 400:
                break
            proj = pr.json()
            scenes = [s for s in proj["scenes"] if s.get("lane") == "video"]
            infos = [(s.get("params") or {}).get("reframe") or {} for s in scenes]
            pending = [i for x in infos for i in (x, x.get("end") or {})
                       if i.get("job") and not i.get("sharp") and not i.get("unsharp")]
            if (proj.get("reformat_of") or {}).get("crops_done") and not pending:
                break
        rows = []
        for s in scenes:
            info = (s.get("params") or {}).get("reframe") or {}
            rows.append({"scene_id": s["id"], "title": s.get("title", "")[:60],
                         "image": (s.get("params") or {}).get("image_asset_id") or s.get("take"),
                         **({"end_image": s["params"]["end_image_asset_id"]} if (s.get("params") or {}).get("end_image_asset_id") else {}),
                         "cut": {k: v for k, v in (info.get("cut") or {}).items() if v},
                         **({"end_cut": c} if (c := {k: v for k, v in ((info.get("end") or {}).get("cut") or {}).items() if v}) else {}),
                         "error": info.get("error"),
                         "skipped": bool(info.get("skipped")) or not info,
                         **({"not_sharpened": info["unsharp"]} if info.get("unsharp") else {})})
        return {"ok": True, **made, "scenes": rows,
                "hint": "Look at every crop with view_asset; move the flagged ones with scene_id and center."}


@_tool()
async def studio_start_image(project_id: str, scene_id: str, wait: bool = True,
                             ctx: Context | None = None) -> dict[str, Any]:
    """Makes the start image of a Studio video scene the way the app's "Generate start image" does (since 1.9.1): two
    variants in the project folder, with the image model that keeps most of the scene's character cards
    (params.characters): Qwen-Image-2512 for a card with a LoRA it takes, FLUX 3 with the pictures as references
    otherwise, also for two cards with different LoRAs, which would mix (params.cast_views {card id: [views]} picks the views, default close-up + main image for people). Their
    descriptions and trigger words go in front of the prompt. The image shows the beginning of the clip: sentences of the
    scene prompt that start with "Then ..." or "The camera ..." and those about sound stay out of it, so put what happens
    only later into a "Then ..." sentence. If the story goes on in the same room, set params.same_place = true first (since
    1.10.1): the image is made from the last frame of the scene before (same room, camera and light), and only cards that
    are not in it yet are added. When done, every variant is
    measured (distance between the eyes at 1080 rows) and the one with the clean, larger face becomes the scene's
    params.image_asset_id: the first, unless its main face is under 40 px. Check the result with view_asset. If every
    face is too small, write the prompt closer (medium shot or closer, only the people the shot needs) and run it
    again; never recompute faces that small (they come out crooked). wait=False returns the job_id at once; the scene
    takes the image by itself when the job is done (since 1.9.16), unless another one was chosen meanwhile.
    A given pose, composition or vehicle shape: params.controlnet_image_asset_id (a sketch, a photo or a Blender depth map,
    since 1.11.0; see generate_image). Qwen-Image-2512 then makes the image and knows the cards only by their
    descriptions. An image in another format than the project gets cropped for the clip: studio_extend_image fills it up.
    """
    async with await _client() as c:
        r = await c.post(f"/api/studio/projects/{project_id}/scenes/{scene_id}/start-image", json={})
        if r.status_code >= 400:
            return {"ok": False, "error": _detail(r)}
        job_id = r.json()["id"]
    if not wait:
        return {"ok": True, "job_id": job_id, "hint": "The scene takes the better variant as its start image when the "
                                                      "job is done; look at it with view_asset."}
    job = await _wait_for_job(job_id, ctx)
    if job["status"] != "done":
        return {"ok": job["status"] not in ("error", "cancelled"), "job_id": job_id, "status": job["status"],
                "error": job.get("error"), "pending": job["status"] in ("queued", "running")}
    variants = []
    async with await _client() as c:
        for asset_id in job.get("asset_ids") or []:
            fr = await c.get(f"/api/assets/{asset_id}/faces", timeout=120.0)
            d = fr.json() if fr.status_code < 400 else {}
            fs = d.get("faces") or []
            variants.append({"asset_id": asset_id, "faces_eyes_px": [f["eyes_1080"] for f in fs[:4]],
                             "flags": [f["code"] for f in d.get("flags") or []]})
        # welches davon jetzt das Startbild ist: gewählt hat der Server (studio._start_done)
        pr = await c.get(f"/api/studio/projects/{project_id}")
        sc = next((x for x in pr.json()["scenes"] if x["id"] == scene_id), None) if pr.status_code < 400 else None
        now = ((sc or {}).get("params") or {}).get("image_asset_id")
        chosen = now if any(v["asset_id"] == now for v in variants) else None
    main = lambda v: (v["faces_eyes_px"] or [None])[0]  # noqa: E731
    small = all(main(v) is not None and main(v) < 40 for v in variants) if variants else False
    return {"ok": True, "job_id": job_id, "variants": variants, "start_image": chosen,
            **({"hint": "Every face is too small for clean eyes: write the shot closer and run it again."}
               if small else {})}


@_tool()
async def studio_extend_image(project_id: str, scene_id: str, asset_id: str | None = None, scale: float = 1.0,
                              x: float = 0.5, y: float = 0.5, prompt: str = "", dry: bool = False,
                              wait: bool = True, ctx: Context | None = None) -> dict[str, Any]:
    """Extends the picture of a Studio scene beyond its edges until it fills the project's format (since 1.11.0), like
    "Extend picture" in the app: a portrait photo becomes a wide start image, a figure gets more room around it. The picture itself
    stays pixel for pixel (with FLUX 3); without this a start image in another format is cropped for the clip.

    A video scene takes the result as its start image, the old one stays next to it to choose; a still image scene gets a
    new, chosen take. Look at the seams with view_asset. Do not extend a close-up up and down: the subject was repeated.
    A picture with a margin of its own (white paper around a watercolor, a frame) is painted anew as a whole, faces too: crop the
    margin off first if it has to stay as it is.

    Args:
        asset_id: Which picture; empty = the start image of the video scene or the chosen take of the still.
        scale: Size of the picture in the frame, 0.3-1.0. 1.0 = it touches two edges; smaller = room on all sides, the
            figure moves away from the camera (0.8 if the picture already has the project's format).
        x, y: Where it sits in the frame: 0 left/top, 0.5 centre, 1 right/bottom.
        prompt: What is to be seen outside, in English; empty = the scene simply goes on.
        dry: Compute nothing, only return the plan (model, size, borders in pixels) and the time.
    """
    body = {"asset_id": asset_id, "scale": scale, "x": x, "y": y, "prompt": prompt, "dry": dry}
    async with await _client() as c:
        r = await c.post(f"/api/studio/projects/{project_id}/scenes/{scene_id}/extend", json=body)
        if r.status_code >= 400:
            return {"ok": False, "error": _detail(r)}
        answer = r.json()
    if dry:
        return {"ok": True, **answer}
    plan, job_id = answer["plan"], answer["job"]["id"]
    if not wait:
        return {"ok": True, "job_id": job_id, "plan": plan,
                "hint": "The scene takes the picture by itself when the job is done; look at it with view_asset."}
    job = await _wait_for_job(job_id, ctx)
    if job["status"] != "done":
        return {"ok": job["status"] not in ("error", "cancelled"), "job_id": job_id, "status": job["status"],
                "error": job.get("error"), "pending": job["status"] in ("queued", "running")}
    return {"ok": True, "job_id": job_id, "plan": plan, "asset_ids": job.get("asset_ids") or []}


@_tool()
async def studio_generate(project_id: str, scene_ids: list[str] | None = None, wait: bool = True,
                          ignore_busy_gpu: bool = False, final: bool = False,
                          ctx: Context | None = None) -> dict[str, Any]:
    """Generates scenes with their own model. scene.add preselects the best downloaded one per lane (video LTX-2.5,
    voice Qwen3-TTS or Chatterbox, music Stable Audio 3, sound Stable Audio Open); still images and scenes with model_id null use
    the active model of their kind. LTX-2.5: frames from the duration at 24 fps, 1280 x 704 or 1920 x 1088 depending
    on the project. Voice scenes: the prompt is the text, the voice comes from the scene's character or its params: a
    described voice (voice, voice_from) is spoken by Qwen3-TTS (10 languages), a voice taken from a recording
    (voice_asset_id + language) by Chatterbox (19 languages); the scene takes the length of its take. Without
    scene_ids it generates every scene without a take.
    A scene with chain_from (or behind a 'chain' marker) continues the earlier scene: with LTX-2.5 it starts with its
    last 25 frames (latent chain; edit.conform then lays the take 25 frames earlier and dissolves over them), with an
    end image, a loop or another model with its last frame. If the earlier scene is generated in the same run, the
    chained scene has status 'waiting' and follows automatically; so do voice scenes with voice_from and video scenes
    with audio_from. If that scene fails or is cancelled, the waiting one gets an error instead of a take.

    Args:
        project_id: The project.
        scene_ids: Scenes to generate (again); None = all without a take.
        wait: Block until all scenes are finished, chained ones included (video takes about 60-240 s per clip on an
            RTX 5060 Ti), for at most an hour; scenes still running then come back under 'pending'. For long runs
            (several dfr scenes) use wait=False and poll studio_get.
        ignore_busy_gpu: Since 1.9.11 the server first checks whether the GPU is free and answers gpu_busy=true with
            the programs on the card instead of starting. Ask the user; True computes anyway (only after they agreed).
        final: Finishes drafts (scenes that carry 'final' in studio_get; without scene_ids all of them). The way for
            slow cards and long films: project.update video_quality "draft", generate, look at the clips, conform and
            watch the draft cut, redo what is wrong, then studio_generate(final=True). The finals take the place of
            their drafts, in the edit too (trims stay). Since 1.10.0 a final goes on from the first stage of its draft:
            the same motion, framing and sound, only sharp (LTX-2.5, MiniMax H3 with 'refine'). Ways without a first
            stage (end image, loop, layout, other models) and drafts from 1.9.16 are rendered again at the final size
            with the same seed (scenes[].final.set): similar, not identical, look at every one. A chained scene waits
            until the clip before it is finished.
    """
    async with await _client() as c:
        body: dict[str, Any] = {"scene_ids": scene_ids} if scene_ids else {}
        if final:
            body["final"] = True
        if ignore_busy_gpu:
            body["ignore_busy_gpu"] = True
        r = await c.post(f"/api/studio/projects/{project_id}/generate", json=body)
        busy = _gpu_busy(r)
        if busy is not None:
            return busy
        if r.status_code >= 400:
            return {"ok": False, "error": r.text[:400]}
        out = r.json()
        ids = set(out["jobs"]) | set(out.get("waiting", {}))
        loop = asyncio.get_running_loop()
        deadline = loop.time() + min(3600.0, _patience(ctx))
        while True:
            pr = await c.get(f"/api/studio/projects/{project_id}", params={"format": "summary"})
            if pr.status_code >= 400:  # etwa in der Oberfläche gelöscht, während erzeugt wurde
                return {"ok": False, "jobs": out["jobs"], "error": _detail(pr)}
            project = pr.json()
            busy = [s for s in project["scenes"] if s["id"] in ids and s["status"] in ("running", "waiting")]
            if not wait or not busy or loop.time() > deadline:
                break
            if ctx:
                await ctx.report_progress(len(ids) - len(busy), len(ids))
            await asyncio.sleep(POLL_INTERVAL * 3)
    errors = dict(out["errors"])
    errors.update({s["id"]: s["error"] for s in project["scenes"] if s["id"] in ids and s["status"] == "error"})
    result = {"ok": not errors, "jobs": out["jobs"], "waiting": out.get("waiting", {}), "errors": errors,
              "project": project}
    if busy:
        # Nach einer Stunde (oder mit wait=False) laufen Szenen weiter: sagen, welche, statt still "ok"
        result["pending"] = [s["id"] for s in busy]
        result["hint"] = "These scenes are still generating; poll studio_get and conform once they have takes."
    return result


@_tool()
async def studio_social_package(project_id: str, platforms: list[str], fit: str = "blur", text: str = "",
                                language: str = "en", suggest_text: bool = True,
                                subtitles: bool = True) -> dict[str, Any]:
    """Versions of a finished Studio edit for social media (since 1.9.1), as a package for the user to review: one
    export per needed format (TikTok, Instagram Reels and Facebook Reels share 1080 x 1920; Instagram Feed and Facebook
    Feed share 1080 x 1350; Facebook Video is 1920 x 1080), a post text with hashtags and an approval flag. Texts stay
    inside each platform's safe area (in 9:16 away from the buttons on the right and the caption at the bottom).
    Nothing is ever posted: the platforms only accept uploads through their own reviewed developer apps, so the user
    uploads the package. Never approve a package yourself (studio_command social.update approved=true) unless the user
    explicitly tells you to.

    The whole way from an idea: build the project with the Studio wizard steps (a narrated or scenario video in
    portrait 9:16), generate it, conform it into the edit, then call this tool.

    Args:
        project_id: The Studio project with a finished edit.
        platforms: Any of tiktok, instagram_reels, instagram_feed, facebook_reels, facebook_feed, facebook_video.
        fit: How a film of another shape fills the frame: "blur" (whole picture over a blurred copy, default), "fill"
            (crop the middle), "fit" (black bars).
        text: The post text; empty with suggest_text=True lets the local language model write it (hook, one or two
            sentences, 4 to 6 hashtags) in `language` (de, en, tr, fr, zh, es, it). Show it to the user.
        language: Language of the post text and hashtags: de, en, tr, fr, zh, es or it.
        suggest_text: Write the text with the local model when `text` is empty (about 15 s).
        subtitles: Burn the spoken lines in as subtitles first (studio_command text.subtitles; replaces subtitles made
            that way before, the user's own text blocks stay). Many people watch without sound.
    """
    async with await _client() as c:
        if not text.strip() and suggest_text:
            r = await c.post(f"/api/studio/projects/{project_id}/social/text", json={"language": language},
                             timeout=700.0)
            if r.status_code >= 400:
                return {"ok": False, "error": _detail(r)}
            text = r.json().get("text") or ""
        r = await c.post(f"/api/studio/projects/{project_id}/social",
                         json={"platforms": platforms, "fit": fit, "text": text, "language": language,
                               "subtitles": subtitles}, timeout=120.0)
        if r.status_code >= 400:
            return {"ok": False, "error": _detail(r)}
        out = r.json()
    return {"ok": True, "package": out.get("id"), "exports": out.get("exports"), "text": text,
            "text_file": out.get("text_file"), "warnings": out.get("warnings"),
            "hint": "The exports run in the render queue; poll job_status for each job id, then show the user the "
                    "videos and the text. Approval and uploading are the user's."}


@_tool()
async def studio_export(project_id: str, preset: str = "youtube-1080p", ctx: Context | None = None) -> dict[str, Any]:
    """Renders the edit to a video file and returns its path. Uses the hardware encoder when there is one (NVENC on
    NVIDIA, AMF on AMD, QSV on Intel), software otherwise; the sound is mixed and set to -14 LUFS.

    Args:
        project_id: The project.
        preset: youtube-1080p (H.264, 24 Mbit/s), youtube-2160p (H.265), shorts-1080x1920 (vertical), av1-1080p,
            project (H.264 in the project's size), master (FFV1 in MKV, pixel-exact) or prores (ProRes 4444 in MOV,
            for other editing software).
    """
    async with await _client() as c:
        r = await c.post(f"/api/studio/projects/{project_id}/export", json={"preset": preset})
        if r.status_code >= 400:
            return {"ok": False, "error": r.text[:400]}
        job = r.json()
    result = await _wait_for_job(job["id"], ctx)
    if result["status"] not in FINISHED:
        return _pending(result)
    if result["status"] != "done":
        return {"ok": False, "error": result.get("error") or result["status"]}
    async with await _client() as c:
        assets = (await c.get(f"/api/jobs/{job['id']}/assets")).json()
    return {"ok": True, "files": await _asset_paths(assets), "asset_ids": [a["id"] for a in assets],
            "meta": assets[0].get("meta", {}) if assets else {}}

def main() -> None:
    server.run()


if __name__ == "__main__":
    main()
