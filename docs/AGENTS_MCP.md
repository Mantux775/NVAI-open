# NVAI-open for AI agents (MCP)

NVAI-open began as an MCP server without an interface, and the Studio still stands on it. Connect Claude Code, ChatGPT
(through Codex), the Gemini CLI or another agent, and it makes images, video with sound, music, speech, 3D meshes,
restored photos and whole videos in the Studio, on the user's own graphics card. The MCP server, `nvai`, is a thin client
of the NVAI-open REST server, so the web interface and the agent share the same job queue and history.

This guide covers the setup, the tools and what we measured about models, prompts and settings, on an RTX 5060 Ti with
16 GB. Copy the parts you need into your project's instructions: `CLAUDE.md` for Claude Code, `AGENTS.md` for Codex,
`GEMINI.md` for the Gemini CLI.

## Setup

**The server must be running.** All tools talk to `http://127.0.0.1:8100`; without it every tool fails. With the
Windows setup, the Start menu entry **NVAI-open** starts it and **Quit NVAI-open** stops it; in a source checkout use
`scripts\start.ps1` and `scripts\stop.ps1`. The GPU backend (ComfyUI) starts with the first job, which takes about 30 s
once; that is not an error.

**On a computer you don't know**, call `system_check` first (since 1.5.0): it is what the setup assistant in the app
checks (graphics card and how it computes, driver, PyTorch, system RAM, the drive of the model folder with a read
test) with findings and recommendations, and the model this card should use per task. Tell the user about every finding
that is not `ok`, for example a model folder on a USB drive or a hard disk.

**Register the MCP server** once, then it is there in every project. Since 0.5.39 the running NVAI-open serves it itself
at `/mcp` (MCP over HTTP). The address is the one of the web interface plus `/mcp`; "Models → AI agents (MCP)" in the app
shows it with entries to copy. Without a token only this computer gets in; other devices send the token in the
`X-NVAI-Token` header.

![Models → AI agents (MCP): the address and entries for Claude Code, Codex, Gemini CLI and Cursor](images/mcp-agents.jpg)

### Claude Code

```
claude mcp add --scope user --transport http nvai http://127.0.0.1:8100/mcp
```

`/mcp` shows the server and connects it again after an update of NVAI-open, which also loads the new tool descriptions.

### ChatGPT (Codex)

ChatGPT works on your computer through Codex. Its command line, the extension for VS Code and the ChatGPT desktop app
[share one configuration](https://learn.chatgpt.com/docs/extend/mcp), so one entry is enough:

```
codex mcp add nvai --url http://127.0.0.1:8100/mcp
```

Or by hand in `~/.codex/config.toml`:

```toml
[mcp_servers.nvai]
url = "http://127.0.0.1:8100/mcp"
```

`/mcp` in Codex shows the server.

- **Rules and guide:** Codex shows its model only the first lines of a server's rules and cuts every tool answer at about
  10,000 tokens. Since 1.15.0 NVAI-open therefore sends Codex the rules with the first answer of a session, and the guide
  comes in parts that fit. Nothing to set up, and no hint for the agent needed.
- **Long clips:** Codex gives up on a tool after 5 minutes. Since 1.13.0 NVAI-open hands back the running job shortly before
  that (`pending=true` with the `job_id`); it goes on with `job_status(job_id, wait_s=600)`.
- **ChatGPT in the browser or on the phone** can't reach a server on your computer. It takes a public HTTPS address or
  OpenAI's Secure MCP Tunnel, with a Business, Enterprise or Edu plan
  ([OpenAI](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)). Don't put NVAI-open on
  the open internet for that.

### Gemini CLI

```
gemini mcp add --scope user --transport http nvai http://127.0.0.1:8100/mcp
```

`/mcp` lists the server and its tools. The Gemini CLI gives its model the server's rules in full, waits 10 minutes for a tool
(NVAI-open hands back the running job shortly before that, too) and cuts an answer at 40,000 characters.

### Other agents

WorkBuddy, Cursor and others that take an address get this in their `mcp.json`:

```json
{"mcpServers": {"nvai": {"type": "http", "url": "http://127.0.0.1:8100/mcp"}}}
```

Agents that only start programs (Claude Desktop, for example) use the stdio server: copy their entry (`command`,
`args`, `env`) from "Models → AI agents (MCP)", or read it from `GET /api/mcp`. Claude Code with NVAI-open before
0.5.39 registers the stdio server like this:

```
claude mcp add --scope user nvai -e "NVAI_DATA_DIR=<data folder>" -- "<install folder>\server\.venv\Scripts\python.exe" -m nvai.mcp_server
```

`<install folder>` is the program folder of the setup (default `%LOCALAPPDATA%\Programs\NV-AI`) or the repository of a
source checkout. `NVAI_DATA_DIR` tells the MCP server where the files are, so the paths it returns are right (setup
default `%LOCALAPPDATA%\NV-AI`; a source checkout can leave it out). If NVAI-open listens on another port, add
`-e "NVAI_API_URL=http://127.0.0.1:8101"`. After an update, `/mcp` and reconnecting load the new tool descriptions.

## Tools

| Tool | Purpose |
|---|---|
| `health` | Always first: backend, active models, queues; `hardware` names the card that computes and how reliable time figures are on it |
| `estimate` | Time and quality of a planned call on this card before you start it: seconds, where the figure comes from (measured here, scaled from the reference card, or rough), the model's recommended settings and what a deviation costs (since 1.6.1) |
| `recommend` | Since 1.9.14: the measured best way for a task on this computer (talking close-up, scene with people, fast body motion, long take, images, sound, voice, 3D): model, suggested call, settings, limits, what to avoid, the time on this card, alternatives with the reason they come second, the `guide()` topic. Call it first when you plan a job. |
| `guide` | `guide("overview")` first (since 1.9.16: the long introduction; the server instructions themselves are only a short summary, because clients cut them off), then this guide by topic (`studio`, `video`, `images`, `settings`, `best` …): read `guide("studio")` and `guide("video")` before building a video from an idea. A topic too long for your program comes in parts (`part=2`), and every topic is also an MCP resource, `nvai://guide/<topic>` (both since 1.15.0) |
| `compute_engine` | Read or set what computes images and videos: ComfyUI or stable-diffusion.cpp through CUDA or Vulkan (since 0.5.35), how much graphics memory the Vulkan engine may use (since 1.9.15), and what a second NVIDIA card does next to the first (`second_card`, since 1.16.0) |
| `ask_user_choice` / `choice_result` | Let the user pick between candidates (start images, takes, drafts, voices) in a window of NVAI-open that also compares them on top of each other, then read the answer (since 1.9.11, see [Letting the user choose](#letting-the-user-choose)) |
| `free_vram` | Unload ComfyUI and the workers; `restart=True` also ends their processes so the next job starts fresh (since 1.9.11) |
| `list_models` | Catalog; without `kind=` a short overview of everything, with `kind="image"`, `"video"` … the full rows, `detailed=true` adds pros, cons and `features` (recommended and installed models first; rows with `short: true` were cut so that the answer stays readable), `model_id=` returns one model in full |
| `download_model` / `delete_model` / `set_active_model` | Model management |
| `add_model` | Models and LoRAs that are not in the catalog (since 1.15.0): `add_model("krea 2")` searches Hugging Face, `add_model("D:/ComfyUI/models")` looks through a folder on this computer; both say per file whether it runs here and why. `add=True` with one file links it or downloads it (size and license first, then the user's yes). See [More models](MODELS.md#more-models-the-search-and-your-own-files) |
| `add_lora` / `update_lora` | Copy a LoRA file from this computer (e.g. one the user trained) and assign it to its models; change the assignment (since 0.5.24) |
| `generate_image` | Image → file paths |
| `expand_prompt` | A few words → a full prompt; `target` = `image`, `scene` (since 1.9.16: one text for a Studio scene's start image and clip; `people="Ben = a boy around seven; Lena = a girl"` for its cards), `scene_silent`, `video`, `video_sound`, `video_start`, `video_multishot`, `minimax`, `sfx`, `music_sa3`, `3d`, or an image into words: `describe` (a person or object for a character card) and `style` (its art style) (images, sound and 3D need FLUX 3 downloaded; the video targets are written since 1.9.16 by a plain Qwen3.5-9B from MOSS-Image or Qwen3-VL-4B from FLUX 3 or Krea 2 in 2 to 7 s; `minimax` prefers Qwen3.5-9B, the optional file "Prompt preparation" of MiniMax H3, and reads the start image from `reference_asset_ids`) |
| `generate_audio` | Sound effect or music → file paths |
| `generate_speech` | Spoken text with a described voice (Qwen3-TTS) or a voice taken over from a recording (Chatterbox, 19 languages incl. Turkish, several rated takes, since 1.9.8) → WAV paths |
| `talking_photo` | Portrait photo + a recording or a text (spoken by the narrator voice first) → the photo speaks: lips, head and blinking with TalkingHead (since 1.8.0) |
| `sing_with_voice` | An existing song sung again with the voice from a recording (SoulX-Singer, any card, since 1.11.0): melody, lyrics and backing stay; a section or the whole song → FLAC |
| `generate_video` | Clip → file paths; `wait=False` returns the `job_id` at once |
| `finalize_video` | Finishes a draft into exactly this clip (since 1.10.0, `generate_video(draft=True)`; LTX-2.5, MiniMax H3). On a finished MiniMax "Best picture" clip: one finer second pass with NVIDIA's original settings (since 1.9.15; 5.2 s in about 4:20 min), for the takes the user keeps |
| `job_status` | State of a job; `wait_s` up to 600 waits for it; once done, the same result as the `generate_*` call |
| `resume_job` | A stopped, crashed or failed job again: same id, settings and seed; long videos continue after their last saved stage (since 1.6.0) |
| `image_to_3d` / `text_to_3d` | Image (or text → image) → GLB mesh |
| `restore_image` | Old photo → repaired, colorized and/or sharpened |
| `upscale_video` | Finished video → twice the width and height with RelayVSR (since 0.5.23) |
| `character_sheet` | A description (and optionally a photo) → character sheets for a video: a large close-up and four full-body views (FLUX 3, 1920 × 1280), the small faces recomputed from the close-up; about 170 s per sheet. Use one sheet per person as `reference_asset_ids` of `minimax-h3-ref2va-int8` (since 1.8.5) |
| `cast_generate` | Character sheets as cards in a Studio project (since 1.9.0, Generate → Character sheets): one view of a card (character, vehicle, prop, group). Main image first, then each view on its own with the chosen main image as the reference; every image is stored in the card with its prompt and settings, small faces in the front and angled (`three_quarter`) views are recomputed by themselves |
| `cast_sheet` | Composes one sheet from a card's chosen images without AI, all at about the same size, as a reference for MiniMax H3 (`<Picture 1>`) |
| `edit_video` | Video → clothes/objects/look changed (`mode="restyle"`), posture changed (`pose_edit`) or the movement performed by another person (`motion`, `image_asset_id`); FLUX 3 rebuilds frame 0, LTX-2.5 recomputes the clip following the original poses (SDPose + Union-Control), sound kept. `instruction` is only the change in one English sentence: the old clip's description is rewritten to fit it (leave `prompt` empty). With `pose_edit` the face is drawn anew too: say where the person looks and name the eye color. With `restyle` only what changes is computed: room, camera and an unchanged face stay the pixels of the original clip (`meta.video_edit.kept`: `parts`, or `reason` when the whole clip was computed) ([VIDEO_SWAP.md](VIDEO_SWAP.md)) |
| `reference_stills` | Video → stills of the person as reference images (since 1.9.14, CPU only): sharp frames with a clearly visible face, different in time, head turn and framing, the best frontal one first. For MiniMax H3 Reference the look then comes from the video and the motion from the prompt (a guide video, `<Video 1>`, hands over the motion instead); address all stills as the same person |
| `studio_start_image` | The start image of a Studio video scene like "Generate start image" (since 1.9.1): two variants; the scene's character cards (`params.characters`, `params.cast_views`) go in with their descriptions, painted by the model that keeps most of them: their LoRA in Qwen-Image-2512, or their pictures as references in FLUX 3 (since 1.9.15); the variant with the clean, larger face becomes `params.image_asset_id`, and every variant comes back with its measured face sizes. A scene that goes on in the same room: `params.same_place: true` (since 1.10.1) paints it from the last frame of the scene before (same room, camera and light) and adds only the cards not in it yet; two at 1920 × 1088 took ~100 s instead of ~240 s with eight card pictures (RTX 5060 Ti 16 GB) |
| `studio_extend_image` | The picture of a Studio scene beyond its edges until it fills the project's format (since 1.11.0): a portrait photo becomes a wide start image, the photo itself stays pixel for pixel (only a picture with a margin of its own, such as paper around a watercolor, is painted anew as a whole: crop it first). `scale`, `x`, `y` place it in the frame, `dry=True` returns the plan and the time |
| `greenscreen` | A recording in front of green or blue (image or video) keyed onto a background (generated from `background_prompt`, or an image or video) with the light matched; CPU only, no AI on the face (since 1.9.3). `output="image"`: a start image for LTX-2.5 with the recording as `audio_asset_id`; `output="video"`: the whole clip keyed, its sound kept (exact likeness); `output="ripple"` (MiniMax H3, since 1.9.4): the composite of the frame at `time_s` carried over 3 or 5 s of the clip (`duration_s`), the scene's light on the person, motion, timing and sound kept, 1 MP, about 11 min per 5 s on an RTX 5060 Ti, H3 license. Check hair edges with `view_asset` |
| `studio_transcribe` | Subtitles from the original recording of a Studio clip (since 1.9.3): Whisper large-v3 from the Audio area, any language (`"tr"`, `"auto"` …), every sentence with its own timing on the subtitle text track (burned in) and in the SRT; the sound stays unchanged; check and correct the text with the user |
| `studio_social_package` | Versions of a finished Studio edit for TikTok, Instagram and Facebook (since 1.9.1): one export per needed format (1080 × 1920, 1080 × 1350, 1920 × 1080 for `facebook_video`), `fit` blur/fill/fit for a film of another shape, texts inside each platform's safe area, `subtitles` puts the spoken lines on a text track first (`text.subtitles`), a post text with hashtags from the local language model in the chosen language, a package with an approval flag. Never posts; only the user approves |
| `recompute_face` | Image or video + the person's original photo → the face redrawn from the photo (FLUX 3), in a video tracked onto the head in every frame; for clips without speech. `method="video"` (1.8.7): LTX-2.5 redraws the mouth to the clip's own sound, for clips with speech, no photo |
| `restore_product_text` | Video + a sharp picture of the product → the melted product print replaced by the real one (CPU only, since 2 Dec 2026) |
| `list_assets` / `delete_asset` / `clear_history` | History; deleting moves things to the trash for a day (since 1.15.0) |
| `trash` | List, restore or empty what was deleted from the history within the last 24 hours (since 1.15.0) |
| `view_asset` | Shows an image or frames of a video as pictures in the reply: check every result yourself |
| `system_check` | Checks this computer like the setup assistant: card, whether a second card helps out, driver, PyTorch, RAM, model drive with a read test, findings, the model per task (since 1.5.0) |
| `copy_asset` | Copy an asset into a project, e.g. `Assets/Generated/` |
| `studio_*` | Studio projects: scenes, generating, conforming, cutting, export ([Studio](#studio-whole-videos-from-scenes)) |

`list_models(kind="lora")` lists downloaded LoRAs with family and trigger words; pass them as
`loras=[{"model_id": "…", "strength": 0.8}]` (a model's `lora_bases` says which fit). A LoRA file from this computer
(for example one the user trained) is added with `add_lora(path)`: its header shows the family, the file is copied
into the model folder, the same file twice makes no second copy; when the header is not recognised, ask the user what
it was trained for and pass `base=`. A family that no model here takes (FLUX.2 Klein on Windows) is refused. `update_lora` changes the assignment (base, trigger words, name, for Wan 2.2 A14B
the expert `high`/`low`/`both`) of every LoRA added by hand or from the search. REST: `POST /api/loras/inspect` (only
the header), `POST /api/loras/upload` (the file as the body, details in the query), `PUT /api/loras/{id}`; feature
`lora_upload`. Put the trigger words into the prompt: without them a pixel-art LoRA left the image almost unchanged.
Which families each model takes and the tested LoRAs with their settings: [LORAS.md](LORAS.md).

**Training a LoRA (since 0.5.29)** happens in the web area "Create/Edit LoRA" (REST `/api/lora-train/*`, feature
`lora_train`, no MCP tool): datasets of 20 to 30 captioned images (from the history, a kohya folder, or a template drawn
in 24 poses by Qwen-Image-Edit-2511), training of Qwen-Image-2512 with musubi-tuner (fp8 + block swap 40, text encoder
cached on the CPU), test images per checkpoint, then "Add as LoRA". Measured on 16 GB: 24 images x 20 epochs = 480 steps
in 2 h 7 min to 2 h 18 min, at most 14.3 GB. The preset (rank 16, alpha 16, learning rate 2e-4, 20 epochs) hit the
Somi characters at strength 1 from epoch 15 on; earlier runs with alpha 1 or learning rate 1e-4 needed 2 to 2.5
(characters in the Studio take up to 3). Name colors such as ears and nose in the prompt: without that sentence the ears
often came out pink, once the whole head blue. Images from FLUX 3 are refused (license 4(b)), also as an edit
template; to match a look from FLUX, describe its features to Qwen-Image-Edit-2511 in words. The web area has a
five-step assistant and a training monitor (loss curve, `POST /api/lora-train/runs/{id}/pause {mode: "epoch" | "now"}`,
`…/resume {epochs}` from the state saved after every epoch, `…/branch {checkpoint, epochs, lr}` for a new run from a
checkpoint with another learning rate, `…/quicktest {checkpoint, prompt, strengths}`, `GET …/log`); over REST: `POST …/datasets/{id}/sketch {asset_id}` sets a starting image, `POST …/drafts
{count}` draws frontal drafts from it and the dataset's `notes` (or from the notes alone), `POST …/template/pick
{file}` makes a draft the template, `generate` takes `sources` (dataset images used as the template in turn), and
`train` takes `start_at` (Unix seconds): the run waits as `scheduled` and starts at that time, also after a restart. Leave the training to the user; it blocks
the graphics card for hours.

All `generate_*` tools **block until done** and return absolute file paths. Limits: 65 minutes of render time for a
video, 30 for everything else, plus up to an hour in the queue. A call that runs past its limit does not fail: it
returns `pending: true` with the `job_id`, and the job keeps running and lands in the history. **Never submit it
again**; call `job_status(job_id, wait_s=600)` until it is done. For long renders (1080p with `quality="dfr"`: 5 s about
6 minutes, 6 s with a start image up to 25) use `generate_video(..., wait=False)` right away. `progress` counts
sampling passes, not time, so estimate from the [run times](#run-times).

**Interrupted jobs (since 1.6.0).** LTX-2.5 (both passes, every DFR pass), Wan 2.2 A14B (each expert) and MiniMax H3 at
"Best picture" (the first of its two passes, since 1.12.4) save every finished stage as a small safetensors file in `<data>/job_resume/<job_id>/`. A job cut off by a crash, a power cut or a
restart of NVAI-open comes back from `job_status` with `ok: false`, `resumable: true`, `interrupted: true` and
`saved_stages`; a job stopped on purpose or failed has `resumable: true` too. Call `resume_job(job_id)` instead of
submitting a new job: it runs the same job with the same seed and continues after the last saved stage, so the result
is the same as without the interruption (measured: same frames as an uninterrupted run). Nothing resumes by itself,
because a job that crashed the computer would crash it again: ask the user before resuming a job you did not start in
this conversation. REST: `POST /api/jobs/{id}/resume`, `POST /api/jobs/{id}/dismiss` (drop the saved stages),
`GET /api/jobs?interrupted=true`.

## Workflow

1. `health`: is everything running, is a model of the needed kind active? On a new computer also `system_check`.
2. If one is missing: `list_models(kind=...)` → `download_model` → `set_active_model`. **Don't guess**: `list_models`
   shows size, memory needs and license. Downloads are several GB, so ask the user first.
3. Generate. For video and 3D, tell the user up front how long it will take.
4. `copy_asset` into the target project, or pass the path straight on (for a mesh in Unity:
   `Unity_ImportExternalModel`).

## Recommended settings at a glance

The short version of everything below. The web interface shows the same per tab under **Recommended settings**; keep
both in step when a new finding comes in. The same by area for people, in English and German:
[SETTINGS.md](SETTINGS.md), [de/EINSTELLUNGEN.md](de/EINSTELLUNGEN.md); over MCP `guide("best")` returns the
English page (since 1.7.0).

| Task | Recommended | Why (measured) |
|---|---|---|
| Final image, text in the image | `qwen-image-2512-nvfp4`, 50 steps, whole English sentences, text in quotation marks | lettering letter-perfect; rope handles through drilled holes where Lightning laid them on the wood |
| Edit an image, keep a character | `flux3-klein-nvfp4` with `reference_asset_ids`; say what changes and what stays | only the handles changed, the rest stayed; 13–30 s |
| Exact construction, counts or gaze with FLUX 3 | `upsample_prompt=False` with a full prompt in whole sentences | a second fishing line in 4 of 6 images with the upsampler, in 0 of 2 without |
| Photographic look | `krea2-turbo-nvfp4`, state the framing ("medium shot from the waist up, his whole head inside the frame") | without it the head was cut off in 3 of 3 images, with it in 0 of 2; ~20 s |
| People on older Radeons, older GeForce and Intel cards (Vulkan) | `zimage-turbo-gguf`, state the framing and ask for space above the head ("medium shot from the waist up, his whole head inside the frame with space above it") | the whole head was in 4 of 4 images with it, in none without it, not even in portrait format |
| Poster, sign, graphic with text, free to sell | `moss-image-sft-int8` (Apache-2.0), 50 steps; describe the finished image, text in quotation marks with position and typeface | letter-perfect in every test; ~51 s |
| Many quick drafts, then one final image | `jeveration`, `batch_size=8` (512 × 512); then the picked draft as `image_asset_id` to `qwen-image-2512-nvfp4` with `denoise=0.55`, the same prompt, 1024², Wuli Turbo LoRA, `steps=4`, `cfg=1` | eight drafts in ~2.5 s; layout and light stayed, the angle in 4 of 6, "SUPPLIES" right in 5 of 6, ~22 s; at 0.70 a lid went missing, from 0.85 the angle changed |
| Best result without settings | leave size, length and quality empty: `features.recommended` fills them (Qwen-Image-2512 1328², FLUX 3 1440², Krea 2 and MOSS-Image 1408², LTX-2.5 1920 × 1088 for 5 s with `quality="dfr"`, Stable Audio 3 60 s) | Qwen native: finer detail at double the time; LTX-2.5 DFR keeps faces and fabric sharp (5 s: about 107 instead of 81 s) |
| Size | standing figure portrait (832 × 1216, Qwen 1056 × 1584), vehicle landscape (`features.sizes`) | in a square, figures lose their feet more often |
| 1080p video | generate at 1080p directly (LTX-2.5 1920 × 1088, it renders in two stages itself; MiniMax H3 with a start image and `quality="refine"`: 1280 × 704, then 1920 × 1056, 5.2 s in 6:35 min instead of 12:32 min in one native pass); do not upscale | `upscale_video` (RelayVSR ×2) is not recommended: on a clip with fast motion it rounded edges, oversharpened them, blurred objects and invented content (plants on rubble) |
| Melted print on a product (H3 product replacement, LTX, Wan) | `restore_product_text` with a sharp, straight-on picture of the same product side (a photo: plus a mask over the label); `search_boxes`, a rough box per shot, only where a shot was not found | the real letters back, as soft as the clip around them, without jumping (0.1-0.2 px) or a light outline; 1344 × 768, 124 frames in about 1 min on the CPU; 1440 × 2560, 243 frames in ten shots, a small bottle next to a face in five of them, in about 2 min without a box (before: 13 min) |
| Small faces (a whole figure in 1080p) | a medium shot or closer, only the people the shot needs; keep the distance between the eyes at about 70 px or more at 1080 rows when the person sings, shouts or moves the head (`view_asset` measures it); under 40 px make the shot again closer instead of recomputing the face; measure every start image, also one taken over from an earlier shot | at 34 px the face fell apart as soon as the head moved (2 of 2, a guitarist banging his head); from 72 px it held in 9 of 9 singing and shouting clips; recomputed stills under 30 px sat crooked |
| Eyes of a walking person (face 140–220 px) | LTX-2.5 with DFR, render several seeds and keep the cleanest; MiniMax H3 at 768p kept them clean over 5 s (mind its license) | the eyes varied strongly from seed to seed; the dev model with CFG and a single full-resolution stage, also with 20 steps, did not help |
| Distance in a still | extend the image to move a figure away, crop to move it closer | "fills about half of the frame height" was ignored: 12 of 12 whole figures came out the same size |
| LTX-2.5 videos from a start image with many moving things (vehicles, dust, background) | start image compression 33 (`img_compression`, the default since 1.9.2, before 18); 0 stays closest to the start image | measured on three vehicle shots with the same seeds: motion 1.3–2.7 times and background 1.4–3.5 times larger with 33 than with 18, faces equally stable, no new deformations, same time; on five singing close-ups 18 gave no sharper eyes (median 0.97×) but a third less motion and up to 1 s more standstill at the start |
| Singing close-ups with blurry eyes | keep shaking and bouncing out of the prompt, mount the camera on the vehicle ("moves rigidly with it"), and name the gaze: "His eyes stay wide open and he looks straight into the camera." | same seed and start image, only the prompt: 7 of 7 close-ups kept open eyes with iris and pupil, up to 2.5 times as sharp; the background moved 20–40 % less only where the shaking was the motion; start image compression 18 instead of 33 did not help (eyes 0.97×, a third less motion) |
| Music video: lip sync to the user's song | the song on A1, `params.song_sync=true` only for shots where someone sings with the mouth visible, `"backing"` (vocals separated off) for band and action, `edit.song_sync` after conforming; see `guide("music_video")` | with the full song in the sound every visible mouth sings along; clips fit right after conforming, `edit.song_sync` is for a song that was moved afterwards (it compares the clip's sound, not the picture); band scenes get a 2.7 s lead-in and a 65 ms sound delay by themselves: hands kept the beat in 8 of 12 drafts instead of 0 of 5, and the seed decides, a sentence about the tempo in the prompt did not help |
| FLUX 3 start images from several references | references at 0.5 MP (`reference_megapixels`, preset since 1.9.2 for new images; editing, filling and extending keep 1 MP) | 1920 × 1088 with three references: 49 instead of 86 s for practically the same picture; drafts at 1024 × 576: 22 s |
| Start images where direction and construction must be right (a chase, a figure strapped into a frame) | `minimax-h3-image-nvfp4` (only with a separate license in the EU, UK, South Korea and USA) with the card views as `<Picture 1>`, `<Picture 2>` …; 1920 × 1088 or 2880 × 1632; `batch_size` renders one picture after another | on two music-video shots direction and construction were right in 8 of 8 pictures, with FLUX 3 Klein in 1 of 4; faces and poses matched with both; two pictures in 149–165 s against 116–119 s (about 7 GB spill on 16 GB); colors and contrast stronger, with sharpening halos |
| Replace a person in a finished picture with a card's character | `minimax-h3-image-nvfp4` with `loras=[{"model_id": "minimax-h3-image-character-swap-v1", "strength": 1.0}]`, the picture as `<Picture 1>`, the character as `<Picture 2>`, about 1 MP (1344 × 768) | face, mask and armor came from the card; pose, guitar, vehicle, light and camera angle stayed (two pictures in about 90 s) |
| LTX-2.5 clip from a start image whose subject barely moves | write the motion out from the picture: `expand_prompt(target="video_start", reference_asset_ids=[start image])`, then add one sentence for the sound; the Studio's assistant does it by itself since 1.12.1 | same start image and seed, a butterfly made of light on a book: few words 0.13 px per frame (it stays put), "everything is already in motion" 0.28, the text written from the picture 1.48 (it takes off and flies) |
| LTX-2.5 clips that stand still at the start | the Studio does it since 1.9.2: scenes with a start image are generated about 1.4 s longer and the clip starts after that (project setting `lead_in_s`, 0 = off; given sound gets silence before it); outside the Studio generate that much longer yourself; write the action as already going ("is singing", "everything is already in motion in the first frame"), not "starts to" | after the start image LTX-2.5 took 0.6–1.2 s to move (measured frame by frame on 21 clips); with the old 0.5 s skip four singing close-ups stood still on screen for 0.3–0.7 s; the take check now reports `slow_start` |
| A jump, a fall, a throw: short action with a start image | draw the moment **before** it (about to push off, the ball still in the hand), or switch the lead-in off for the project (`lead_in_s` 0); check where the action happens with `view_asset`, which names the part the edit skips (since 1.13.0) | a start image in mid-leap: the man had landed after 0.6 s, the edit begins at 1.33 s, so the leap was not in the film at all |
| Black bars at the top and bottom | give the video a start image in the video format; `view_asset` warns of bars (since 1.13.0) | a "cinematic" LTX-2.5 clip from text alone came out as 2.35:1 inside 16:9; with a start image 0 of 60 clips had bars |
| Removing something from a finished picture (mesh, glass, smoke) | FLUX 3 edit with the picture as the first reference; name what becomes visible behind it; check the edges at full size and fix leftovers with a mask (`mask_asset_id`) instead of a new full edit | without naming him the driver was missing (drone shot, 4 of 4 rear views); leftovers in 4 of 20 pictures, mask fills removed them 4 of 4; a studio picture as the second reference came back unchanged 2 of 20 times |
| Filling an area with a mask (FLUX 3) | describe only what belongs in the masked area (material, shape, what lies behind it), nothing outside it; keep the mask tight | the server puts "Fill the flat grey area … Fill it with:" in front of the prompt: a prompt for the whole picture painted the whole scene in miniature into the area (2 of 2), a prompt for the area alone was clean (2 of 2); a large mask across several parts showed its edges in 1 of 2 |
| Editing with FLUX 3 without changing the framing | the image itself as the only reference, the framing named ("framed from the knees up, exactly as large as in the image"), nothing outside the frame mentioned | "black boots" made FLUX zoom out to the whole body (2 of 2); a second reference image imposed its own framing |
| Backlight in haze | the light low behind the legs ("the floodlight is low, close to the ground …; the haze around his head stays dark") | a light at head height glowed through hair and helmet |
| Text in an image | check every letter, even with Qwen-Image-2512 | one billboard of four read "NVAI,open", two added a full stop |
| Animating a sign | start image only, a locked-off camera | the lettering stayed sharp over 4 s; a cinemagraph loop barely moved the rain |
| Choosing | `batch_size=4`, compare at full resolution | one model load instead of four; anatomy errors are a failure rate |
| Video | LTX-2.5, one present-tense paragraph of 4–8 sentences, loud sound sources named | sounds described as soft came out at −41 to −52 LUFS; NVAI-open raises such tracks to −23 LUFS |
| Bodies in fast motion (dance, sport, acrobatics) | `wan22-t2v-a14b`, or `wan22-i2v-a14b` with a start image; leave size, length, steps and `int8_attention` empty (1280 × 720, 5 s, Lightning 4 steps, INT8); name the count ("exactly one dancer") | in a gymnastics test (a cartwheel in the prompt) the body stayed anatomically right in every frame, LTX-2.5 smeared it; ~290 s (start image ~310 s) |
| Faster LTX-2.5 decoding (drafts, long runs) | `fast_decode=True` when `features.fast_decode` is true (the convolutional VAE; missing: `features.missing.fast_decode`) | 5 s at 1080p decoded in 20 s. Leave it off on NVIDIA from the RTX 30 on: the exact decoder needs only 23 s there since 1.16.0. On other cards it saves about two thirds of the decoding time. A little more contrast and colour (34 dB to the exact decoder), no seams; off by default |
| Sound effects in a music video | `studio_command(pid, "project.update", {"music_first": true})` before the export (since 1.9.2) | the sound of the videos and the effects stay at least 6 dB under the music wherever it plays, with look-ahead; measured with test tones, bangs 14 dB above the music came out 6 dB under it |
| Music under narration in the Studio | `studio_command(pid, "project.update", {"ducking": true})` before the export; on in projects made with 1.9.16 or later | the music (sound clips on audio tracks without a lane) drops by 10 dB under every line on the "Voice" track, with a 0.25 s lead; voice and sound effects unchanged |
| Memory headroom (`--vram-headroom`) | leave it off, and switch it off where it is still set (`PUT /api/attention {"headroom": false}`; the menu of the memory display shows the switch only then) | since 1.10.0 LTX-2.5 keeps its time values small and no longer needs it: 1080p DFR 5 s in 262 s without, 271 s with 2 GB of headroom; Qwen-Image-2512 9 % slower with it |
| Length at 1080p | `features.mp_frames` (`dfr`, `standard`) is the limit in megapixels × frames. With DFR on NVIDIA from RTX 30 (since 1.16.0): 20 s on 16 GB, about 15 s on 12 GB, 10 s on 8 GB; on other 16 GB cards about 8.5 s (10 s in standard). The Studio renders 1.4 s of lead-in on top of a scene with a start image; the scene hint names the exact figure | RTX 5060 Ti with DFR at full load: 5 s in 107 s, 8 s in 172 s, 12 s in 276 s, 15 s in 375 s. RTX 4060 (8 GB): 5 s in 187 s, 8 s in 300 s, 10 s in 397 s. A clip that no longer fits crawls: 100% load at about 40 W |
| Music video on an AMD Radeon (ROCm) | project 1280 × 720, `video_quality` standard (the wizard picks both), scenes with a start image up to about 3.6 s | LTX-2.5 5 s at 720p about 6 min on an RX 9060 XT, 1080p crashed Windows; estimates on Radeons are rough |
| Time before a long job | `estimate(kind, params)`; `health().hardware.time_basis` says how far to trust it | on the reference card within a few percent (MiniMax at 1080p 14 % low); on Radeons and through Vulkan "rough" |
| LTX-2.5 on a GeForce card under 16 GB | leave size and quality empty: from 8 GB 1920 × 1088 with DFR (RTX 20: from 10 GB, below that 1920 × 1088 standard), below 7.5 GB 1280 × 704; `features.dfr_caution` = true: no `quality="dfr"` there | RTX 4060 with 8 GB: 5 s at 1080p with DFR in 187 s (223 s with loading), at 1280 × 704 in 64 s |
| LTX-2.5 on a Radeon | leave size and quality empty (1280 × 704 standard); `features.size_caution.max` names the largest size that ran safely; with an end image or a loop NVAI-open splits the masked attention (since 1.9.8, result meta `masked_attention_chunks`) | a 1080p run ended in a Windows crash on an RX 9060 XT (the PC was overclocked then and has run stably since without it; 1080p not retested); a loop there stopped with "CUDA error: invalid argument" in the masked attention (9.7 billion mask elements per call, over 2³¹); split into pieces under 2³⁰ it is the same result (checked against the unsplit call: bf16 rounding only), not yet measured on a Radeon |
| Faster video in 1080p | leave `int8_attention` empty: preselected for LTX-2.5 on NVIDIA cards from the RTX 20 series | 1080p 5 s in 168 instead of 209 s, a loop 78 instead of 94 s; same faces, framing, sharpness and motion |
| Faster still with LTX-2.5 (RTX 30 and newer) | leave `sparse_attention` empty: Spark is preselected since 1.14.0, `"off"` computes without it; since 1.16.0 also with an end image, a loop and 48 fps | 1080p on an RTX 5060 Ti, DFR: 5 s in 107 instead of 140 s, more on longer clips. On an RTX 4080 SUPER with 32 GB 10 s with DFR in 246 instead of 331 s, 15 s in one piece in 367 s. The picture was equivalent in six comparisons |
| Own compute kernels (Triton) for LTX-2.5, Qwen-Image, FLUX 3 and Krea 2 | nothing to set: on wherever `features.own_kernels` is true. The result says what ran (`own_kernels`: `steps`, `decode`, `why`). `own_kernels=False` computes without them, only for a comparison (since 1.19.0) | 5 s at 1080p in 107 instead of 188 s, a Krea 2 picture in 10.5 instead of 15.3 s, as accurate as ComfyUI's way; without them the same seed gives the same scene with other details, for images another picture of it |
| Video memory during a long render | keep browser tabs that play or show many videos closed (since 1.9.2 the Studio and History show still pictures instead of video previews) | the same 1080p DFR clip took 164 s with the card free and 328 s while a browser held 3–5 GB; one video preview held about 32 MB, 60 of them 2.4 GB |
| Long video render | `generate_video(wait=False)`, then `job_status(job_id, wait_s=600)` | 1080p DFR: 5 s about 5–7 min on 16 GB; a blocking call returns `pending`, never resubmit |
| Fixed framing | "Static camera, a locked-off medium shot; the framing stays exactly as in the first frame."; if it must hold, an end image too | "stays still" pushed in to an extreme close-up; the prompt alone pushed in 3 of 3 times |
| Loop or end image | only with a still camera, and only if the background may stand still | water and smoke stood as still as the shore, even when the prompt asked them to move |
| Somebody walks into the scene | start image without the person, end image with them, 73 frames (3 s), standard quality; then the scene that starts with that end image ([step by step](tutorials/scenes.md#6-let-him-walk-in)) | the person came in with the right face and the clip ended exactly on the end image; with 97 frames everybody stood still from frame 56 on; with a straight cut a new person pops up out of nowhere |
| Moving background (water, smoke, wind, rain, lights) | only a start image, and name what moves (on a camera move, the street too) | water and smoke kept moving; the camera of a medium-wide side view stayed put in 14 of 18 clips; a night street with a locked-off camera and nothing named stood still (MiniMax H3) |
| Two clips without a seam | `chain_asset_id=<clip 1>` (or `extend_asset_id` for one file, or a `chain` marker in the Studio), joined with a 25-frame crossfade | the last 25 frames carry the motion over; at a hard cut the frame step stood out 1.9–2.5×, with the chain at most 1.6× |
| Same person in a new outfit per clip (a morph) | chain the clips: frame of clip N at the cut (walking toward the camera: about 1.25 s), change only the outfit with FLUX 3 (one reference, name the framing, no shoes), start image of clip N+1; start clip N+1 after its slow start (MiniMax H3: about 7 frames); short crossfade | end images built from the next clip's start image changed helmet, clothing and street in the middle of each clip; starting the next MiniMax clip at frame 0 doubled the eyes in the crossfade |
| A person who should stay still | a short prompt (4–8 sentences), the stillness in one positive sentence ("sits perfectly still like a statue …"), the small reaction named exactly; rewrite instead of appending | 8 instead of 14 sentences: 38–49 % less motion with the same seeds |
| A small reaction (a start, a glance) | small and physical, say what does not move; avoid "fright", "flinch", "jerk" | "flinches briefly … jerk back" looked like a sneeze |
| A recognizable person in video | start image with FLUX 3 from a frontal, sharp reference, face 250 px or more, few extras, an end image or `loop=True`, no extending; most faithful: the real photo outpainted to the video size | face similarity 0.80–1.0 over 5 s with start = end image, 0.29–0.44 with the start image only |
| Hands in a video with an end image | keep the hands visible in start and end image (at the sides, clasped, holding something); no hands going into pockets during the clip | in a test with real start and end frames (LTX-2.5, 704 × 1280) the hand going into a trouser pocket left the trousers shifted and oddly creased |
| Somebody takes something, or takes two things one after the other | the person's own hand, already on the object, in the start image (FLUX 3 edit: the picture plus the character card as second reference, `upsample_prompt=False`), no end image; both steps in order, one short sentence each, then what keeps moving; no lead-in; three or four drafts (`draft=True`), count the things, `finalize_video` the best one | a hand that only came in later was a stranger's, and an end image froze the steam; with the hand in the start image one of three drafts (24 fps, DFR, about 70 s each) kept the count (8, 7, 6 cookies), finished in 219 s with clean fingers and living steam; the edit without the upsampler never added a cookie (0 of 4 pictures), with it 2 of 4 had one too many. LTX-2.5 turns the thing between the fingers while lifting it, its surface shimmers: look at every single frame of the grab enlarged. MiniMax H3 ("Best picture", same kind of start image, one try) kept hand and cookies in shape: draft 312 s, final pass 157 s on an RTX 5060 Ti; only where your license allows it |
| A small face in video (under ~150 px) | closer framing; or the final size at once (MiniMax H3 with a start image and `quality="refine"`, without one 1920 × 1088 in one pass; LTX-2.5 1080p DFR); or `recompute_face` with the original photo, for clips without speech ([EYE_CORRECTION.md](EYE_CORRECTION.md)) | at 1344 × 768 a 105 px face lost its pupils from the first frame on with every seed (32 px per token); at 1920 × 1088 they stayed; recomputed, the pupils were clean in every frame (3 s in 75 s); upscaling only sharpened the holes |
| Mushy or merged teeth in a clip with speech (face 150 px or more) | `recompute_face(asset_id, method="video")`: since 1.11.0 the mouth is redrawn completely; look at twelve frames in a row and run it again if a tooth is off | four speaking faces of 190–372 px: clean rows of teeth, beard, skin and eyes as before; about 2.5 min for 5 s; the gentle pass before 1.11.0 helped only a little |
| Rain, snow or smoke from the very first frame | put it into the start image first (FLUX 3 edit, quote the sign's text in the prompt), then animate without a loop; name it "from the first moment to the last" | LTX-2.5 keeps frame 0 exactly: with a dry start image the rain only built up after the first frames, and a loop ended on the dry image again; with rain in the start image it fell for all 5 s (2 of 2 seeds), the text stayed letter-perfect (4 of 4 edits) and sharp while the camera pushed in |
| Double eyes in a crossfade between two clips of the same person | Studio: right-click the incoming clip → "Align heads in the crossfade" (`clip.align_faces`); by hand: scale only the outgoing clip's tail (`scale_keys` after its end, 1.00 → ~1.03) with the anchor at the frame edge at eye height | the heads drifted apart in the 0.4 s dissolve (one +15 px right, the other −25 px left) while the size differed only ~4 %; eye centres 22 → 3 px apart. Measure sizes by the eye distance: face boxes said 26 % because of the caps |
| A face from a photo in a new scene on the Mac | FLUX.2 Klein 4B with the photo in `reference_asset_ids` (not `image_asset_id`); name gender, age and hair, describe the new scene, no "keep … exactly" | a woman as ship captain: a man in 2 of 2 without the description, herself in 12 of 12 with it |
| Video from several shots | Studio: one scene per shot, `chain` marker where shots must join, conform, export `youtube-1080p` | the chained clip went on with the same knight in the same pose |
| Character sheets for a video | Cards (since 1.9.0): `studio_command` `character.add` with `kind` and an English `description` (age, origin and facial features, hair, the whole outfit down to trousers and shoes with colors; for vehicles every feature), then `cast_generate` role `main` (let the user pick), then each view; `cast_sheet` for MiniMax. `character_sheet(description, count=2)` only for a quick all-in-one sheet | the heads of the four small views are only 90–140 px tall and lost their pupils on all of the first eight sheets; recomputed from the close-up they were clean (about 170 s per sheet) |
| A person from a photo as a drawn or 3D animated character | `studio_command` `project.update {style: "anim3d"}` (or `fairytale3d`, `comedy3d`, `painted`, `anime`, `cartoon`, `comic`, `watercolor`, `stopmotion`, `cgi`, `ink`; own words in `style_text`), then a card with `refs: [photo]` and the description from `expand_prompt(target="describe", reference_asset_ids=[photo])`, `cast_generate` main (let the user pick), then the views ([details](#characters-in-a-drawn-style)) | FLUX 3 Klein: about 30 s per picture on an RTX 5060 Ti; two children from photos stayed recognizable in all five views and in a scene together |
| Camera and motion from a grey blocking, characters from character sheets | `minimax-h3-ref2va-int8` with `guide_asset_id` (the blocking, `<Video 1>`) and one sheet per person in `reference_asset_ids`; bind each person to a mannequin color ("the woman from <Picture 1> is the red figure in <Video 1>"), "exactly two people" | 8 s at 1344 × 768 in 31 min on 16 GB in ComfyUI (the video goes in at half size; tela not measured with a guide video yet); stay at 1344 × 768 (the final 1920 × 1088 already took 15.1 GB for 3 s); do not upscale the take (on a fast-moving H3 clip RelayVSR rounded and oversharpened edges and invented content). In the test the camera path, the couple walking away and the folded city followed the blocking, and the couple matched their character sheets (seen from behind). |
| The look of a person from a video, new motion from the prompt | `reference_stills` (4 stills; check each with `view_asset`), then `minimax-h3-ref2va-int8` with them as `reference_asset_ids`, all addressed as one and the same person, the new motion described with its pace; say what the hands do | four stills from a 2 s waist-up clip gave a full-body walk, 5.2 s at 768 × 1344 in 300 s (tela, NVFP4), head and shoes in frame, the face like in the stills; the tray she held in the stills came along |
| Camera and motion from a rough 3D layout | LTX-2.5 with `guide_asset_id` (grey layout video, 24 fps) and as `image_asset_id` a picture FLUX 3 painted from its first frame (the grey frame as reference, `upsample_prompt=False`) | 57 frames at 1280 × 704 in 101 s; the red ball rolled where the grey sphere rolled, the look of the start image held |
| A character from one image on a small or non-NVIDIA card | `wan21-vace-1.3b` with one `reference_asset_ids` image, 832 × 480 | 2 s in 207 s with ComfyUI, 276 s through Vulkan; the rabbit from the reference kept his grin and blue nose |
| Zoom on a clip | `clip.update` with `anchor` [x, y] on the subject, then `clip.key` at the start (1.0) and the end (e.g. 1.5) | the focus point stayed within 0.5 px in the export |
| Quality through editing | leave `master` on (default); YouTube 1080p at 24 Mbit/s | export from the lossless copy 42.3 dB instead of 37.7 from the MP4 |
| MiniMax H3 (in the EU, the UK, South Korea and the USA only with a license of the user's own, private use and the results included) | the prompt decides most: MiniMax's order (start image as it is, action with its pace, camera last), 200 to 350 words, see `guide("minimax")`; best picture: a start image and `quality="refine"`, preselected where `features.refine` is true: two passes, the second with NVIDIA's refiner, 5.2 s at 1920 × 1056 in about 6:30 min, then `finalize_video` for the approved take (about 4:45 min); without its two extra files one pass at 1344 × 768. 20 steps + `sparse_attention="spark-attn"` + `step_cache=True` + `int8_attention=True` are preselected, no turbo LoRA. Since 1.13.0 ComfyUI 0.50 computes it on an RTX 50 with 40 GB of system RAM or more, in one piece up to 10.1 s; tela on RTX 30/40 and with less memory (with 32 GB or less its INT4 version `tela_int4`, unmeasured); describe the pace of every movement ([MINIMAX_QUALITY.md](MINIMAX_QUALITY.md#best-picture-start-image-and-two-passes)) | two passes, 5.2 s: 386 s in ComfyUI 0.50, 395 s with tela; 10.1 s in 819 s (ComfyUI 0.50); one pass at 1920 × 1088: 682 s, in ComfyUI 0.46 it was 1207 s; the turbo LoRA (8 steps, 269/356 s) lost side action and much of the sound at 1080p; it moves half as much as LTX-2.5 or less, so take LTX-2.5 for lively shots |
| Is the GPU free? | `health()` and its `gpu_busy` before any GPU work; tell the user about other programs and ask | a browser tab playing video (video decoder 4.7 %, 3D 4 %) was enough to halve LTX-2.5 earlier; a resting AI worker of another project held 0.23 GB during a comparison |
| MAGI-2 (`magi2-qtip15-mix`, NVIDIA from RTX 30, 134 GB on an SSD) | Single clips in Full HD with sound, when you have time; leave size and steps empty, always `wait=False`; say before the first clip that it is non-commercial only, videos included | 5 s at 1920 × 1088 in about 15 minutes on an RTX 5060 Ti with 64 GB of memory; LTX-2.5 makes the same clip in about 4 |
| Kandinsky 6 (NVIDIA; sound non-commercial, video VAE not licensed in the EU) | Pro when LTX-2.5 misses the action; picture in the prompt with spoken words as `<S>…<E>`, the sound in `audio_prompt` with loud sources named; a start image in the video format | Pro kept action and face, about 9 min for 5 s at 864 × 480 with the preselected INT8 attention, black bars without a start image; Lite about 5 min, objects fell apart |
| Sound effects / music | Stable Audio Open / Stable Audio 3 Medium | describe the sound for effects; music as one sentence with BPM, up to 5 minutes, no vocals |
| A song in the user's own voice | `sing_with_voice(song_asset_id, voice_asset_id, start_s=…, end_s=…)`: 30 s first, then the whole song; one lead voice, a spoken sample of 10–20 s, the pitch of the song (default); loudness and room (`voice_db`, `room`) afterwards | six passes, the cleanest per line: 30 s in ~110 s, 153 s in ~6.5 min on an RTX 5060 Ti; a speech recognizer got as many words out of the mix as out of the original |
| Narrator voice, one speaker over many lines | `generate_speech` with `voice` (one sentence: gender, age, pitch, pace, mood) for the first line, then that line as `voice_asset_id` with its exact text as `voice_text`; Studio: `voice_from` | lines taken over stayed at 0.99 similarity to the reference, another seed of the same description 0.97–0.98; the same "deep male voice" description gave 102–175 Hz depending on the seed |
| A real person's voice, any of 19 languages (Turkish, Dutch, Polish, Arabic, Hindi … and German, English) | `generate_speech(text, voice_asset_id=<a recording of the person: audio or video, ideally 8–10 s of continuous speech>, language=…)`; leave `model_id` empty (Chatterbox is picked), takes 3 (default), `exaggeration` 0.5 calm / 0.7 tense with `cfg_weight` 0.3; then the chosen take as `audio_asset_id` of the video | a real Turkish voice 0.92–0.96 similar (WavLM-SV; his own recordings among each other 0.93–0.99, the voice LTX-2.5 invented 0.76); the same voice in English and German 0.90–0.96 with Chatterbox, 0.47–0.95 with Qwen3-TTS; wrong words (names) caught by the Whisper check |
| Someone speaks a recording in a video (since 1.12.0) | `recommend("lip_sync")` first: on NVIDIA from 16 GB `generate_video(model_id="longcat-avatar-1.6-int8", image_asset_id=<waist up, face large>, audio_asset_id=<clear speech without music>, prompt=<posture, small gestures, gaze, camera; never the spoken line>, wait=False)`; length follows the recording, up to 20 s. In the Studio: a video scene with `image_asset_id` and `audio_from`, its text may stay empty | mouth like the real one 0.94, LTX-2.5 with the same recording 0.81 to 0.86; teeth stay clear; at 1280 × 704 4 s in about 6.5 min, 6 s in about 10.5 min on an RTX 5060 Ti (Spark preselected), so say the time first; 832 × 480 takes less than half of that; blinks more often than a real person |
| A photo that speaks | `talking_photo(image_asset_id, text=…, voice=…)` or with `audio_asset_id`; one face from the front, mouth closed; only the face moves, quick and on any card; `quality="fast"` for drafts | TalkingHead through audio.cpp/Vulkan on any card: 7.8 s of German speech in 42 s (exact) or 17 s (fast) on an RTX 5060 Ti; trained on English and Nepali; with other languages the user judges the lips |
| LTX-2.5 on RTX 30/40 with up to 16 GB | the model list marks `ltx25-distilled-w4a8` as recommended there (since 1.8.0); on RTX 50 `ltx25-distilled-nvfp4`, on RTX 20 and with 24 GB `ltx25-distilled-int8` | W4A8 on an RTX 5060 Ti: as fast as NVFP4 (720p 60 instead of 62 s), equivalent picture, 11.3 instead of 15.8 GB system memory; the INT8 transformer (21.5 GB) does not fit into 16 GB |
| 3D source image | one object, plain background, no floor, no cast shadow; `project_front=True` for lettering | floor and shadow become a plate; lettering became a distorted relief |
| Old photo | `restore_image` with `repair_mode="auto"` (default), `batch_size=2`, known colors in `notes` | auto chose right on 20 of 21 test photos; color hints cut the color error by 40 % |
| Your own character LoRA | the preset in "Create/Edit LoRA": rank 16, alpha 16, learning rate 2e-4, 20 epochs, 20–30 images checked at full size; name the colors in the prompt | the Somi characters at strength 1 from epoch 15 on; with alpha 1 or learning rate 1e-4 only at 2–2.5 |

## Run times

Measured on an RTX 5060 Ti 16 GB (PCIe 4.0 x8) with a Ryzen 7 5700X and 64 GB of DDR4-3600; the first job after a start costs another 15–30 s for loading.

| Task | Model | Time |
|---|---|---|
| Image 1024², 50 steps / 1328² native | Qwen-Image-2512 NVFP4 | ~53 s / ~112 s |
| Image 1024², 8 steps (draft) | Qwen-Image-2512 Lightning | ~17 s |
| Image 1024², new / known prompt; four images; editing with a reference | FLUX 3 Klein NVFP4 | ~20 s / ~8 s; ~29 s; ~23 s |
| Image 1024² / 1408²; with a style template | Krea 2 Turbo NVFP4 | ~11 s / ~21 s; up to 48 s |
| Image 1 MP, 50 steps | MOSS-Image INT8 | ~51 s (first expansion ~11 s extra) |
| 8 drafts 512² / first after a start / finish one at 1024² with Wuli Turbo | Jeveration → Qwen-Image-2512 NVFP4 | ~2.5 s / 30–58 s / ~22 s (8 s with Qwen still loaded) |
| Sound effect 6 s / music 60 s / 300 s | Stable Audio Open / Stable Audio 3 | ~12 s / 9–12 s / ~64 s |
| Speech 5.8 s / voice taken over 3 s (first job of a session +20–65 s loading) | Qwen3-TTS 1.7B | ~2.3 s / ~2 s |
| A line from a recording, per take (first job +11 s loading, Whisper check +~15 s once) | Chatterbox Multilingual V3 | ~5 s per 3 s of speech; 3 takes with rating ~60 s cold, ~20 s warm |
| A song sung in another voice: 30 s / 153 s (six passes) / 153 s with one pass / only loudness or room changed | SoulX-Singer SVC | ~110 s / ~6.5 min / ~2 min / ~8 s |
| Video with sound 1280 × 704, 5 s; with a start image | LTX-2.5 NVFP4 | ~36 s; ~41 s |
| Start and end image 5 s / loop 4 s, 1280 × 704 | LTX-2.5 NVFP4 | ~70 s / ~51 s |
| Video 1920 × 1088, 5 s, standard / DFR (first clip +25 s for loading) | LTX-2.5 NVFP4 | ~81 s / ~107 s |
| 1920 × 1088, DFR 8 s / 15 s / 20 s | LTX-2.5 NVFP4 | ~172 s / ~375 s / ~547 s |
| Draft of a 1080p clip, 5 s / "⇧ Final" from it | LTX-2.5 NVFP4 | ~38 s / ~82 s |
| "Best picture", 5.2 s at 1920 × 1056 / its draft / "⇧ Final" from it | MiniMax H3 INT8 in ComfyUI 0.50 (with tela) | ~386 s / ~270 s / ~195 s (~395 / ~300 / ~160 s) |
| "Best picture", 10.1 s in one piece at 1920 × 1056 | MiniMax H3 INT8 in ComfyUI 0.50 | ~819 s |
| Video 1920 × 1088, 5 s from text or a start image / 8 s | MAGI-2 | about 15 minutes / about 24 minutes |
| Extend a 1920 × 832 clip by 3 s, DFR (before 1.10.0) | LTX-2.5 NVFP4 | ~146–150 s |
| Video to a given sound, 20 s, 1024 × 576 | LTX-2.5 NVFP4 | ~270 s |
| Video 1280 × 720, 5 s, Lightning + INT8 attention: from text / from a start image | Wan 2.2 A14B fp8 | ~290 s / ~310 s |
| Mesh from an image | TripoSG | ~60 s warm, ~180 s cold |
| Restore a photo, 2 variants at 2 MP / with colorizing | FLUX 3 Klein NVFP4 | ~150 s / ~200 s |
| Sharpen 1024² → 2048² | SeedVR2 7B NVFP4 | ~6 s |
| Upscale a video ×2, 5 s: 1024 × 576 → 2048 × 1152 / 1080p → 4K | RelayVSR ×2 INT8 | ~38 s / ~104 s |
| Image 1024², 28 steps: CUDA / Vulkan / Vulkan without matrix units (same card, 8 GB budget) | SDXL (Juggernaut XL v9) | ~16 s / ~22 s / ~57 s |
| Sound effect 6 s / music 30 s through audio.cpp (Vulkan, without matrix units) | Stable Audio 3 Small SFX / Medium (GGUF) | ~8 s / ~8 s |
| Video 832 × 480, 33 frames, CUDA vs Vulkan (stable-diffusion.cpp, 8 GB budget) | Wan 2.1 T2V 1.3B | ~117 s vs ~194 s |
| Studio export, 5 s 1080p from the lossless copy | NVENC 24 Mbit/s | ~4 s |

## Images

### Model choice: the four recommended models

- **Qwen-Image-2512, `qwen-image-2512-nvfp4`** (50 steps, cfg 4, Apache-2.0): first choice for **final assets**,
  **text in the image** and **structural details**. Lettering comes out letter-perfect, and rope handles pass through
  drilled holes, where the Lightning version (`qwen-image-2512-lightning`, drafts only) laid them on the wood.
  `negative_prompt` works; left empty, the server inserts Qwen's recommended one. Its native sizes (1328², 1056 × 1584,
  1584 × 1056 …) give finer detail at twice the time.
- **FLUX 3 Image Klein, `flux3-klein-nvfp4`** (16 steps, cfg 1): when working with **reference images**: edit an image,
  keep a character consistent over several images, combine up to ten images, place things with bounding boxes. A
  bundled upsampler first expands every prompt into a full description and returns it as `caption`; whatever the prompt
  leaves open, it invents (a greatcoat worn as a cape, lace-up shoes instead of boots), and without a style it plans a
  photo. `negative_prompt` has no effect. **License:** commercial use only below US$5 million revenue, every image
  reviewed before publishing (see [Licenses](#licenses)). The Base version brought no visible gain.
- **Krea 2 Turbo, `krea2-turbo-nvfp4`** (8 steps, cfg 1, ~11 s): **photographic images with little AI look**, natural
  hands and faces, letter-perfect lettering. **Name the framing**, otherwise it moves what the prompt stresses into
  view: a fisherman with "weathered hands" lost his head at the top of the frame in 3 of 3 images. No upsampler of its
  own, so `expand_prompt` first. With the optional style LoRA it takes one or two images in `reference_asset_ids` as a
  style template (describe only the content; with two, the first one wins; `features.missing.style_reference` says if
  the LoRA is missing). **License:** commercial use only below US$1 million revenue.
- **MOSS-Image, `moss-image-sft-int8`** (50 steps, cfg 3, ~51 s, Apache-2.0): **text and layout** (posters, signs,
  graphics) with no revenue limit. It expands short prompts itself (`caption`, `upsample_prompt=False` switches it off),
  and a JSON with "summary" and "items" as the prompt sets the layout. Text letter-perfect in every test. Text to image
  only: no references, no mask; an existing character came out as a different person.

- **Jeveration, `jeveration`** (since 1.2.0, Apache-2.0, NVIDIA RTX 30 or newer with 16 GB): **drafts**. A frozen
  Qwen3.5-4B writes the whole 512 × 512 image in one pass, 135–170 ms per image; composition and light work, no
  lettering, rough construction and faces. Text to image only: no references, mask or LoRAs. Finish the picked draft
  with Qwen-Image-2512 as above (the web interface does that with "⇧ Finish"). It runs in its own worker next to
  ComfyUI and takes about 9 GB (about 10 GB with the word table on the card when there is room); the two take turns on a 16 GB
  card. Details: [JEVERATION.md](JEVERATION.md).

On RTX 20/30/40 use the INT8 versions (`…-int8`); `list_models` marks what suits the detected card as `recommended` and
explains other formats in `gpu_note`. NVFP4 needs PyTorch cu130 in the ComfyUI venv; with cu128 it is three to five
times slower. What a model can do is machine-readable in `list_models(kind="image", detailed=True)` under `features`.
More models (SDXL, Pony, Illustrious …) come from **Models → Search models and LoRAs** (Hugging Face and Civitai); ask
before downloading. Details and all test findings: [MODELS.md](MODELS.md).

### Prompts for Qwen, FLUX 3, Krea 2 and MOSS-Image

These read the prompt with a language model, not with CLIP, so the CLIP rules (77 tokens, `(word:1.3)`) do not apply.

- **Whole English sentences:** medium and style first, then the subject with material, color and condition, then light
  and background. Long prompts are fine.
- **State the construction**, otherwise it gets invented: "rope handles pass through drilled holes in the side boards".
- **Text in quotation marks**, verbatim, with position and kind: `black stenciled letters on the front read "MUNITION 7,92"`.
- **No weighting brackets:** noise for these encoders, and the FLUX 3 upsampler copies them into its text.
- **FLUX 3:** style first, then subject, count, arrangement, construction, text; specify clothing and fastenings. If the
  image is wrong, read `caption` first and extend the prompt instead of rerolling. **For exact construction, counts and
  gaze use `upsample_prompt=False`** with a full prompt: the upsampler added a second fishing line in 4 of 6 images,
  without it 0 of 2. Positive wording matters there too: a float that "floats on the water" hung in mid-air in 4 of 4,
  "lies on the surface … half under water, with small rings" lay on the water in 4 of 4.
- **FLUX 3 references:** "the first image", "the second image"; to edit, say what changes and what stays.
- **Removing something from a finished picture** (a wire mesh, glass, smoke): name what becomes visible behind it ("the
  driver sits at the wheel"), otherwise the seats stay empty. Look at the edges of the removed part at full size: thin
  wires, a strut and a diamond pattern on a jacket stayed behind in 4 of 20 edited pictures. Fix such leftovers with a
  mask (`mask_asset_id`, white = new; FLUX 3 fills by reference and keeps everything outside pixel for pixel) instead
  of another full edit; that worked in 4 of 4 cases. Compare the result with every reference: with a studio picture of
  the car as the second reference, FLUX returned that picture unchanged 2 of 20 times.
- **Mask prompts describe the masked area only.** The server puts "Fill the flat grey area … Fill it with:" in front of
  your prompt. Describe what belongs there ("the rounded closed back of a low rusty air scoop, above it the orange sand
  of the track"), not the whole picture: a whole-picture prompt came back as the entire scene in miniature inside the
  area, 2 of 2 times. Keep masks tight; one large mask across bumper, light and wheel showed its edges in 1 of 2.
- **Putting a person into a finished picture:** never describe them in words inside a mask: a driver described as
  "a weathered man with goggles and a red scarf" came back as a stranger 2 of 2 times. Since 1.9.2 a FLUX 3 fill takes
  further references: `image_asset_id` + `mask_asset_id` + the person's portrait in `reference_asset_ids` ("the man
  from the second image sits behind the wheel …"): recognisable 2 of 2, everything outside the mask unchanged. With
  the extra reference FLUX once left one of two mask areas grey; the server now measures leftover grey and redoes
  such a fill once with another seed. A plain edit with [picture, portrait] also brought the right face, but moved
  the framing closer in 3 of 4. In the web interface (since 1.9.2): Generate → Image → "Fill an area (rectangle)"
  with a card from the project; `POST /api/studio/projects/{id}/cast/start-refs` with `offset: 1` numbers the cards
  from "the second image". Leave room for what comes in: a standing person needs space above the head (a tight box
  cut it off). The composite matches the colours of the area to a ring around it (a membrane over the difference,
  `meta.inpaint_align[].tone`): without it a repainted sky stood out as a darker box, 5.6 levels off on average,
  with it 1.7.
- **A driver seen through the side windows from behind** landed on the near side in 5 of 6 attempts, even with "on the
  far side" and a mask that kept the near seat: a right-hand drive car for a left-hand drive one. Show such a shot from
  below (no view into the cabin) or from the driver's side.
- **FLUX 3 boxes:** append `[{"id": "crate_1", "bbox": [top, left, bottom, right], "desc": "…"}]` on a 0–1000 grid. Do
  not cite the ids in the text as `<crate_1>`: then the text counts as finished and skips the upsampler.
- **Krea 2:** like Qwen, plus the framing ("medium shot from the waist up", "full body, both boots inside the frame").
- **MOSS-Image:** describe what the finished image looks like; text with position, size and typeface, line breaks set
  yourself.

### Scenes and people

- **Never count, arrange.** "exactly one truck" has no effect. Instead: "the front tanker truck rolls through the
  barrier. Behind it a line of separate tanker trucks waits nose to tail, each with its own dark cab." Without
  "separate" and "each with its own", similar objects merge.
- **Style and light first**, said positively ("oil on canvas with visible brush strokes" instead of "not a photo"); one
  sentence per image element; **name the time of day**, otherwise it becomes dusk. With about eight conditions no model
  hits everything: make several candidates.
- **People need pixels.** As soon as people are recognizable, use `hires=True` (against missing feet and broken
  faces); with FLUX 3 choose a larger size instead, it has no second pass.
- **Faces are measured (since 1.9.1):** `view_asset` and `GET /api/assets/{id}/faces` give the distance between the
  eyes at 1080 rows for every image. Under 40 px the face fell apart in LTX-2.5 clips as soon as the head moved (34 px:
  2 of 2), from about 70 px it held even while singing and shouting (9 of 9); recomputing a face under 30 px made it
  crooked. Frame people as a medium shot or closer, with only the people the shot needs: with the whole
  truck in the prompt FLUX 3 drew the full figure anyway (eyes 35–55 px), "a medium close-up from the chest up" gave
  100–110 px.
- **Construction on the body:** say what the person wears and how it holds them ("He wears a black parachute harness:
  its two shoulder straps run from a buckle on his chest up to the top bar of the cage"). Straps described only on the
  cage hung loose next to him in 4 of 4 images; worn ones held him in 4 of 4.
- **Name people's origin** as region plus features ("two Central European dock workers with pale northern European
  features"); without it the faces vary.
- **Style bans in the negative prompt flatten the picture** ("sketch, loose brushwork …"); keep it to about ten terms.

### Characters in a drawn style

A style is a setting of the Studio project (since 1.9.16), not prompt work: `project.update {style, style_text}`. The server
puts it into the prompts of cards, start images and clips; written into a prompt as well, it counts double. A card differs
with `style_id` / `style` (own words), a scene with `params.style` (an id or `"none"`). `GET /api/studio/cast` lists the
styles.

- **From a photo:** a card with `refs: [photo]` redesigns the person in the style and names what must stay recognizable. A
  style sentence in front of an ordinary prompt left FLUX 3 at the photo.
- **The whole outfit in the description,** down to trousers and shoes with their colors. The main image ends at the thighs,
  and what is not named looked different in every view (shoes black in front, brown elsewhere).
  `expand_prompt("the person", target="describe", reference_asset_ids=[photo])` writes it in about 10 s; read it.
- **Never name what may not be there.** "The same glasses, freckles or beard if there are any" gave a boy without glasses a
  pair in 5 of 5 pictures.
- **The style of a picture in words, not as a reference:** `expand_prompt("the picture", target="style",
  reference_asset_ids=[picture])`, the result as `style_text`. As a second reference the picture brought its own person in
  3 of 3.
- **An animal belongs into the first sentence:** "Design of an animal character of a 3D animated fairy-tale
  musical: a small round robin with a bright orange-red breast … A full-length view of the whole animal, facing the camera,
  with space above and below it, its head sharp." The right animal came out in 42 of 42 pictures in nine styles. With the
  description further back, FLUX 3 painted a child's head on the robin in 4 of 4. Cards with `facts: {being: "animal"}` word
  it this way themselves (since 1.12.4); with `"creature"` (a snowman, a robot) they leave out what a style says about skin,
  nose and hair.
- **No names of studios, artists or films** in prompts; describe shapes, material and light.

### Size

The format decides more than the prompt: a standing figure in a square loses its feet more often.

| Size | Use for |
|---|---|
| **832 × 1216** (Qwen 1056 × 1584) | standing figures |
| **1024 × 1024** (Qwen 1328 × 1328) | objects, icons |
| **1216 × 832** (Qwen 1584 × 1056) | vehicles, buildings in side view |
| 1344 × 768 | wide scenes |
| 512 × 512 | sprites, tiles |

FLUX 3 works up to 2048 × 2048 (multiples of 16); older models (Chroma, SDXL) become incoherent above 1 MP.
`features.sizes` lists the sizes per model. Name exactly one view ("strict side view"), use common type names ("Panzer
IV") to call up a learned shape, plan hands out of the picture instead of describing them, and use `batch_size=4`
instead of four calls.

### Quality switches

| Parameter | When |
|---|---|
| Qwen's native sizes | final assets with Qwen; more detail at twice the time |
| `hires=True` | hands, faces, fine technical detail (not FLUX 3); about 50 % more time |
| `own_kernels=False` | only for a comparison (since 1.19.0): Qwen-Image, FLUX 3 and Krea 2 then compute without NVAI-open's own kernels (Triton), as accurate, in 1.3 to 1.5 times the time; the result's `own_kernels` says what ran |
| `reference_asset_ids` | FLUX 3: change an almost-right image in a targeted way |
| `image_asset_id` + `denoise` | other models: refine an almost-right image (0.3 gentle, 0.5 clear). Leave the seed free: the seed of the source image puts the same noise on it twice and gave a grainy sky and frayed edges, so since 1.10.0 NVAI-open then counts on by 1000 (`meta.seed` tells which was used) |
| `mask_asset_id` + `denoise=1.0` | regenerate one area (white = new). Qwen replaced lettering cleanly; FLUX 3 fills through a greyed reference (`features.mask == "reference"`): good for removing and adding, to change something already there edit with a reference instead |
| `outpaint=[left, top, right, bottom]` | extend an image: models with `features.outpaint == "reference"` (FLUX 3) first; the mask way of Qwen gave a hard edge. `outpaint_fit=[width, height]` (since 1.11.0) scales the picture first |
| `controlnet_image_asset_id` + `controlnet_preprocess` | structure from a template (since 1.11.0): `canny` (outlines), `pose`, `sketch`, `none` (depth map, lines, stick figures). Only Qwen-Image-2512 with the add-on `qwen-image-2512-controlnet` (3.5 GB); leave `controlnet_strength` empty: 0.5 for a sketch (at 0.8 it looks flat and cut out), 0.8 for the others, as measured; about 2 minutes on an RTX 5060 Ti; no reference pictures beside it |
| `batch_size=4` | whenever you want to choose |

**What doesn't help:** "bad anatomy, extra fingers" in the negative prompt, raising CFG (burnt colors, not better
shapes), the `karras` or `exponential` scheduler (more deformations), more steps than the model default (detail, not
structure).

**Historical vehicles:** no model knows the silhouette of a Panzer IV; two seeds gave two different invented vehicles.
More seeds do not help here, tell the user. The shape has to come from a photo or drawing of that vehicle
(`controlnet_image_asset_id`, since 1.11.0); reference images fix the content, not the shape.

**New in the catalog (since 1.10.0):** `realvisxl-v5` (photos of people on every card from 8 GB, also through Vulkan;
"photo of …", 50 steps preselected, ~21 s at 832 × 1216; with 28 steps one hand in three pictures was deformed) and
`kromoss-int8` (MOSS-Image, freely retrained, Apache-2.0; 1 MP, ~45 s; hands and tools less clean than with MOSS-Image).

**Other models in the catalog:** Chroma1-HD fp8 (painterly, atmospheric, unfiltered, `steps=16`), LongCat-Image (when
an action must be visible), FLUX.1 schnell (fast previews, no negative prompt), SDXL and Juggernaut (largest LoRA
ecosystem), Illustrious and NoobAI (Danbooru tags, not sentences), Pony V6 XL (`score_9, score_8_up, …`). For these CLIP
models weighting such as `(full body:1.2)` works, and prompts should stay under about 55 words.

## Old photos: restore, colorize, sharpen

`restore_image(image_path=...)` (or `image_asset_id`; REST `POST /api/image/restore`, the **Restore** tab) runs up to
three steps, each switchable:

1. **`repair`: remove damage.** FLUX 3 gets the photo as a reference with a fixed restore instruction (your `notes` are
   appended), works at 2 MP (at 1 MP a soldier in a group photo got a stranger's face) and the result is aligned with
   the photo.
   - `repair_mode="thorough"`: the whole picture from FLUX; cracks, crack networks, water stains and fading go, film
     grain partly stays.
   - `repair_mode="gentle"`: only the detected damage (dust, spots, scratches, tears, light leaks, writing) goes into
     the photo at full resolution; sharpness and faces stay the photo's.
   - **Choose by the kind of damage, not its amount:** overall aging → thorough, separate damage on an otherwise good
     photo → gentle. `repair_mode="auto"` (default) does this: the upsampler answers "Are there water stains, rings
     left by water, or crack networks (craquelure) in this photograph?" (about 2.5 s); "no" → gentle, anything else →
     thorough. It chose right on 20 of 21 test photos; `meta.repair.auto` holds the choice.
   - Faces vary with the seed: keep `batch_size=2` and compare at full resolution. Small marks such as a hyphen can
     disappear: check lettering. To keep a sepia tone, don't write "black and white" into `notes`.
2. **`colorize`:** FLUX 3 colorizes, but only the color is laid onto the photo's brightness, so faces stay. Known colors
   in `notes`, in English ("his suit is dark brown, her dress is dark red with white dots"), cut the color error by
   40 %; without them colors are guesses (a brown suit came out blue). Color can bleed across edges of equal brightness.
3. **`sharpen` with `scale` 1–4:** SeedVR2 7B sharpens and enlarges, at most 16 MP (1024² → 2048² in 6 s); at strong
   enlargement it invents fine detail.

What FLUX 3 computes falls under the FLUX Kommunity License; SeedVR2 output is free (Apache-2.0).

## Audio

- **Stable Audio Open** → sound effects and ambience, up to 47 s (short effects 3–8 s). Describe the **sound**:
  "heavy metal sword clash, single impact, bright metallic ring, dry studio recording", "footsteps on gravel, close
  mic, no music". Say **what touches what and how it was recorded**: "three gentle knocks on a heavy wooden door" gave a clean
  row of knocks in 10 of 74 versions, with "…, knuckles on wood, close recording in a quiet room" in 9 of 24. The model does
  not count (exactly three knocks: 4 of 74 and 4 of 24), so make several versions (about 6 s each for 4 s of sound) and let
  the user listen.
- **Stable Audio 3 Medium** → instrumental music up to 300 s (music 30–120 s), no vocals. **One sentence:** genre with
  the main instruments, layers and percussion, the mood, then "BPM: 100."; `expand_prompt(target="music_sa3")` writes
  this form, and NVAI-open appends the length.

```
"A dark orchestral war theme with low brass, taiko drums and a wordless male choir,
 slowly building tension over a steady march rhythm. BPM: 90."
```

Every audio output goes through NVAI-open's limiter (−1 dBFS; video sound −2.5 dBFS). There is no model that writes
songs with vocals (an existing song in another voice: see Singing). Normalize before putting a track into a video (−14 LUFS); the Studio export does that itself.

### Audio area: separate, denoise, remove one sound (since 17 Nov 2026)

The web area "Audio" (REST `/api/audio/*`, no MCP tool yet) works on recordings of any length, also many hours. A
project is one recording (`POST /api/audio/projects {asset_id | path}`; a path is read in place, not copied) with
tracks: the original and every result. Reading measures loudness, noise floor, peak and mains hum and returns
`suggestions`. Operations go to `POST /api/audio/projects/{id}/ops`:

- `{"kind": "classic", "track": "t_orig", "chain": [{"type": "hum"}, {"type": "highpass", "freq": 80},
  {"type": "linewhistle"}, {"type": "denoise", "strength": "light"}, {"type": "loudness", "target": -16}]}`
- `{"kind": "ai", "model": "melroformer_kim" | "bandit_v2" | "mossformer2_se48k" | "deepfilternet3", "track": …}`
  (voice/rest, speech/music/effects, clean/removed).
- `{"kind": "learned", "profile": …}` after `POST …/learn {name, steps}`, which trains a small mask network from the
  project's "noise" markers (`PUT …/markers`); `POST …/scan` finds steady tones (alarms, beeps) grouped by pitch.

Add `"region": [start_s, end_s]` for a preview track first. AI steps run in windows that are kept on disk: cancelling
the job pauses it, sending the same request again resumes. `POST …/export {tracks, format, into_video, mono}` mixes
into the History (WAV beyond 4 GB is written as RF64). Measured: a 12-hour video read in about 15 min; MossFormer2
about 1 s, Bandit v2 about 8 s per minute of audio; a learned two-tone alarm was 20–22 dB quieter at unmarked places
while speech changed by −0.04 dB. Do not install audio packages into the ComfyUI venv; the area has its own small venv
that borrows ComfyUI's PyTorch. Demucs weights are research-only.

### Audio forensics and review packages (since 0.5.29)

The same projects in the web area "Audio forensics": `POST /api/audio/projects/{id}/tracks/{tid}/spectro`
(spectrogram), `POST …/vad {tracks}` (Silero speech map), `POST …/scan` (steady tones such as alarms become events),
`POST …/transcribe {tracks, source_lang, target_lang, region, translate}` (Whisper large-v3 behind the Silero gate,
Qwen3.5-9B translates via English), `GET …/transcript` (blocks with `status` draft/checked, `note`, and `credits`:
models, licenses, graphics card, program), `PUT …/markers {"markers": [...]}` (notes are `kind: "note"`) and
`POST …/package {dest_dir, images, video, originals}`, which writes a review package: a folder with the review app
NVAI-Pruefer.html, the case, the original audio as bit-exact WAV and PRUEFSUMMEN.sha256. Data files of a voyage data
recorder (VDR import, Ship Blackbox) are read under `/api/audio/vdr/*`. Every block is a draft until a person checks it; never
present the translation as certified. Measured on a 95-second demo case: spectrogram 2 s, translation track with 15
blocks 34 s, review package 2 s.

`POST …/video/export {tracks, region, subtitles: "original"|"translation", burn}` puts the linked video together with
new sound; `burn: true` writes the subtitles into the picture (re-encoded, NVENC), otherwise the picture stays
bit-identical and the subtitles come as an SRT next to it. For the Windows Media Player burn them in: it shows no
subtitle track from an MP4 and rejects a whole SRT file when one line reaches 1024 characters, so subtitles are written
with at most two lines of 42 characters.

### Narrator voice (since 0.5.21)

`generate_speech` picks the model by language and voice (since 1.9.8; leave `model_id` empty):

| Voice | Model | Why |
|---|---|---|
| Described in `voice` (one sentence) | **Qwen3-TTS 1.7B** (Apache-2.0; `auto`, `de`, `en`, `fr`, `es`, `it`, `pt`, `ru`, `zh`, `ja`, `ko`) | Chatterbox cannot make a voice from a description |
| From a recording of a real person (`voice_asset_id`) with a `language` | **Chatterbox Multilingual V3** (MIT; `ar`, `da`, `de`, `el`, `en`, `es`, `fi`, `fr`, `hi`, `it`, `ko`, `ms`, `nl`, `no`, `pl`, `pt`, `sv`, `sw`, `tr`) | measured closer to the person and to their pitch (below) |
| The user's own recording made in the app (`meta.recorded`), in the language of the text, `accent="keep"` (since 1.10.1) | Qwen3-TTS with its words | keeps their accent, 0.93–0.97 similar; Chatterbox flattens a strong one |
| A language only Chatterbox speaks (Turkish …), even without a recording | Chatterbox | then its built-in voice speaks |
| A take of Qwen3-TTS as the reference (`voice_from` in the Studio) | Qwen3-TTS | it keeps its own voices at 0.99 |

**Chatterbox** finds the best 10 s of the recording itself (most speech, starting at a pause; `voice_start_s` /
`voice_end_s` pick an excerpt instead), renders `takes` takes (default 3 with a recording; seed, seed+1 …), measures
each for voice similarity to the sample (WavLM-base-plus-sv) and, if the Audio area has Whisper large-v3, for the right
words, and returns them best first: the result has `takes` with `rank`, `similarity`, `words_ok`, `heard`. Measured
on 14 Dec 2026 (RTX 5060 Ti): a real Turkish speaker 0.92–0.96 (his own recordings among each other 0.93–0.99, the
voice LTX-2.5 invented for him 0.76 with one line an octave too low); his voice speaking English and German 0.90–0.96
with Chatterbox and 0.47–0.95 with Qwen3-TTS, pitch 139–162 Hz (his 152 Hz) against 200–218 Hz for Qwen3-TTS in German;
in a test of three takes the one with a misread name was put last by the word check. `exaggeration` 0.5 for
calm lines, 0.7 with `cfg_weight` 0.3 for tense or loud ones. About 5 s per take, 3.6 GB (7 GB with the Whisper check),
11 s to load once. Every output carries Resemble's inaudible Perth watermark. On a Radeon (ROCm) it needs 1.9.10 or
later: before, the voice sample stopped there with `miopenStatusUnknownError` (see the AMD section below); times on a
real Radeon are not measured yet. If a card still cannot compute a step, or has too little free memory, the job finishes
on the processor (same model, 20–30 s per take) and the result carries `computed_on: "cpu"` with the reason in
`computed_on_reason`: tell the user, and suggest "Report a problem".
For a video of a real person, speak the lines first, let the user pick a take, then lock it with
`generate_video(audio_asset_id=…)`: LTX-2.5 has no voice input and invents a new voice per clip.

**Qwen3-TTS** gets a voice in two ways:

- **Describe it** in `voice`, one sentence: gender, age, pitch, pace, mood ("a calm, deep male voice, about fifty, warm
  and slightly rough"). The same description sounds different per seed: measured median pitch 102–132 Hz with seeds
  1–3 and 175 Hz with seed 7. Make a few takes and let the user pick.
- **Take it over** with `voice_asset_id` (audio, video or upload; 3 s are enough, up to 32 s count) and `voice_text` = the
  exact words of that recording; without `voice_text` only the sound of the voice is used (first 20 s). A longer sample is
  not more similar (4.5, 8.8, 13.8 and 26.3 s: 0.93–0.94 each), but steadier: the pitch varied 12, 9, 8 and 6 Hz between lines. Only recordings whose
  speakers agreed.
- **The words must match the recording** (checked once per recording since 1.10.1; before, words missing at the end of the
  recording were spoken in front of your line). `meta.voice_reference` of the take says what happened: `text` = they match;
  `text (gekuerzt)` = the recording ends before the words, NVAI-open shortened them by itself; `klang (Wortlaut passt
  nicht)` = they do not match or less than 40 % was read, so only the sound of the voice was used: ask the user to record
  again and to read to the end.

**The user's own voice** (since 1.10.1): Generate → Speech, a voice scene, a character and the assistant have "record it
yourself": spoken language, microphone, a suggested text to read. You cannot record for the user; ask them to do it there.
Every voice they keep stands under "My voices" for all projects (since 1.11.0; 1.10.1 kept it in the project):
`list_assets(kind="voice")` or `GET /api/voices` → `[{id, name, url, filename, said, language, seconds}]`. Pass the id as
`voice_asset_id`; `voice_text` is filled in by itself from `meta.recorded = {said, language}`, and a Studio project puts its
own copy into its folder. `POST /api/voices {asset_id, name, said, language}` keeps an uploaded recording or a take there,
`PATCH /api/voices/{id}` renames, `DELETE /api/voices/{id}` removes it (projects keep their copy); delete only when the
user asks. `accent` works on `generate_speech`, `talking_photo`, voice scenes (`params.accent`) and characters:

- `"keep"` (default): speaks the way they do in the recording. If the recording is in the language of the text, Qwen3-TTS
  speaks with its words (measured with four strong accents in English: the accent stays, 0.93–0.97 similar). Chatterbox
  flattens a strong accent even with "keep" (0.80–0.95), so uploaded files and languages only Chatterbox speaks keep less.
- `"remove"`: the sound of the voice with a native pronunciation, spoken by Chatterbox (0.79–0.88 similar, an accent is part
  of a voice).

Ask which one they want, or make both and let them choose with `ask_user_choice`. Voices that continue such a take
(`voice_from`) keep the choice by themselves: since 1.12.4 they speak from the same recording, not from the short take
(0.961 instead of 0.941 similar with Qwen3-TTS, 0.950 instead of 0.903 with Chatterbox). With `generate_speech`, give
every line the recording as `voice_asset_id`, never a line made from it.

For one speaker over several lines, generate the first line from a description, then pass its asset id and text for
every further line (in the Studio: `params.voice_from` = that scene's id; the scene waits for its take). Whisper
large-v3-turbo understood every word of 166 test words (German and English), and a German reference can speak
English. You cannot listen: say so and let the user judge the voice. Speed on an RTX 5060 Ti: 5.8 s of speech in
2.3 s; the first job of a session takes 20 to 65 s longer (process start and loading with CUDA graphs: 22 s right
after starting NVAI-open, 65 s after a long run of image and video jobs).

### Talking photo (since 1.8.0)

`talking_photo(image_asset_id, text=…, voice=…)` makes a portrait speak: the narrator voice speaks the text first
(same voice options as `generate_speech`), then TalkingHead by Ampixa (Apache-2.0, `talkinghead-ampixa`, 0.4 GB) moves
lips, head and eyelids to the voice and puts the face back into the original photo; 25 fps with the sound. With
`audio_asset_id` (a voice line, a sound file or a video with sound) it speaks that recording instead. It runs through
audio.cpp and Vulkan on every card, without ComfyUI; audio.cpp (58 MB) loads itself the first time.

- **The photo:** one face from the front, mouth closed, not tiny in the picture (head and shoulders or a medium
  shot); larger photos are reduced to 2 megapixels. PNG, JPEG or WebP.
- **Length:** at most 30 s per job; a longer recording or text is cut after 30 s (`meta.talking_photo.cut_from_s`).
- **Quality:** `quality="full"` (default) for the result, `"fast"` for drafts (two to two and a half times as fast,
  slightly softer).
- **Measured** on an RTX 5060 Ti: 7.8 s of German speech in 42 s (full) or 17 s (fast); through the interface a 6.4 s
  line in 41 s including the voice, the first job of a session longer (the voice starts).
- **Language:** trained on English and Nepali; with other languages, let the user judge the lip sync (you cannot
  hear it).
- Recompute face from the photo and print restore are not for talking videos: the face would come still from the
  photo. `recompute_face(method="video")` works there (the clip's sound guides the lips); not yet measured on talking
  photos, compare with the original.
  Step by step for people: [TALKING_PHOTO.md](TALKING_PHOTO.md).

### Singing: an existing song in another voice (since 1.11.0)

`sing_with_voice(song_asset_id, voice_asset_id)` (or `song_path`, `voice_path`) separates vocals and backing, takes reverb and
echo off the vocals, gives them the voice of the recording (SoulX-Singer SVC, Apache-2.0, through audio.cpp and Vulkan on any
card), renders six passes, keeps the cleanest one for every line and mixes the song again at its old loudness. Melody, lyrics,
phrasing and backing stay. It writes no songs.

- **Before the first run:** it needs one download of 2.1 GB (voice model and separation). Without it the answer is
  `needs_download`; ask the user, then call again with `download_missing=True` and wait for the jobs it returns.
- **Voice:** one of the user's own voices (`list_assets(kind="voice")`) or a recording, spoken is enough, 10 to 20 s, one
  person, a quiet room. Only voices whose owners agreed.
- **Order of work:** a section of 30 s with singing first (`start_s`, `end_s`), let the user compare it with the original (you
  cannot hear), then the whole song. Too quiet or too much echo: the same call with another `voice_db` or `room`; the passes are
  kept, so it takes about 8 s. A line sounds odd or strained: `pitch` `"octave_down"` or `"octave_up"` (default `"original"`; other
  distances would not fit the backing).
- **Limits:** one lead voice; choirs and second voices come out unclean. Checked with one English song; the maker names Chinese,
  English and Cantonese. At most 10 minutes per job.
- **Studio:** with `project_id` the song lands in the project folder; lay it on A1 like any song, or use it with `studio_song`
  for a music video. `stems=True` also gives the voice and the backing alone, for a cut of your own.
- **Measured** on an RTX 5060 Ti: 30 s in about 110 s, 153 s in about 6.5 min, one pass (`quality="fast"`) in a good 2 min;
  2.4 GB of graphics memory plus 0.018 GB per second of song, longer songs are cut at quiet places when the card has less.
  Without CUDA and ROCm the processor separates: 3.5 s per second of song, once per song.
- `singing.mark` in the answer: how far the chosen lines are from the melody, smaller is cleaner; about 0.2 to 0.35 is normal.
  Publishing needs the rights to the song, and it has to be labelled as AI-made.
  Step by step for people: [SINGING.md](SINGING.md).

## Video

### LTX-2.5, the first choice

`ltx25-distilled-nvfp4` (RTX 50), `ltx25-distilled-w4a8` (RTX 30/40 with up to 16 GB, since 1.8.0) or
`ltx25-distilled-int8` (RTX 20, and cards with 24 GB); `list_models` marks the right one as recommended. Picture and
sound in one pass, MP4. W4A8 keeps 4-bit weights and computes with INT8 kernels: on an RTX 5060 Ti as fast as NVFP4
(720p 60 instead of 62 s, 1080p 170 instead of 172 s) with an equivalent picture and 4.5 GB less system memory.
LTX-2.x Community License, free below US$10 million annual revenue; label published clips as AI-generated. `fps=24`, sizes from `features.sizes` (multiples of 64;
1280 × 704 is 720p, 1920 × 1088 is 1080p), frames 8n+1 (97 = 4 s, 121 = 5 s, up to 481 = 20 s). Prefer the higher
quality and say what it costs: 1920 × 1088 takes about twice as long as 1280 × 704, `quality="dfr"` about one and a half
times that. In one piece a 1080p clip with DFR may be up to 20 s long on 16 GB and 10 s on 8 GB (NVIDIA from RTX 30; on other 16 GB
cards about 8.5 s); `features.mp_frames` has the limit for every size, and longer scenes are built from parts.
Steps and decoding run on NVAI-open's own compute kernels (Triton) where `features.own_kernels` is true; the result's `own_kernels` says whether they did.
`own_kernels=False` switches them off for one clip: same accuracy, about 1.7 times the time, and less length fits (`features.mp_frames_plain`).

**Writing the prompt** (Lightricks' order): one paragraph in the present tense, 4–8 sentences: shot → setting and
light → the action with verbs → people by physical cues instead of emotion words → camera → sound. Spoken lines in
quotation marks with the voice; pacing and pauses written out ("For the first two seconds nothing happens: …"; timing
words are followed only roughly). **Name loud sound sources explicitly**: sounds described as soft came out at −41 to
−52 LUFS, speech and a forge at −14 to −18. NVAI-open raises generated video sound that is quieter than
−23 LUFS as a whole to −23 LUFS (at most +36 dB and only as far as the peaks stay below −2.5 dBFS, no compression),
through ComfyUI and stable-diffusion.cpp alike; louder tracks stay as they are. A fox in the snow came out at −35
to −56 LUFS on both ways before, a barking dog and a forge at −13 to −20. Keep it short and rewrite instead of appending corrections: 8 instead of 14
sentences gave 38–49 % less motion where a person should stay still. Say stillness in one positive sentence ("sits
perfectly still like a statue … through everything that happens") and don't name what must not happen, not even
negated: "does not reach into the bucket" was ignored twice.

`generate_video` options:

- `image_asset_id`: start image. Describe only the motion; match its aspect ratio.
- `end_image_asset_id`: last frame; `loop=True` uses the start image as the end image too (only with a still camera,
  otherwise the last frames fall apart).
- `quality="dfr"`: detail over the whole clip (edge sharpness of a face after 2 s 625 instead of 211), about twice
  the time; needs the detail IC-LoRA (gated); not with an end image or a loop. `temporal_upscale=True` gives
  48 fps (1080p, 5 s in about 4:30 min on an RTX 5060 Ti).
- `auto_duration=True`: the model picks the length from the action. `audio_asset_id`: the picture follows a given sound
  (at most 20 s), which stays unchanged in the MP4. The length is rounded up to the frame grid and the rest is
  silence, so a spoken line is never cut; in the Studio a speaking clip fills its whole scene. LTX-2.5 moves the lips
  0.09–0.25 s before a given sound, on every card and with every seed; since 1.11.0 it therefore hears a later copy
  (`lip_delay_ms`, leave it empty) while the clip keeps the original sound. Made with an older version? Move the sound
  5 frames earlier in the edit.
- `motion_speed` below 1: real slow motion only with the Slow Motion LoRA (spray fell over 5 s instead of 1.5 s).
- Several shots in one clip: write each cut out in prose ("A hard cut transitions to a close-up of …", 2–4 shots);
  `expand_prompt(target="video_multishot")` writes that form.
- **A Studio scene without a start image yet:** its prompt makes the start image and then the clip, so the order counts:
  what is seen, "Then …" for what happens later, "The camera …", "Sound: …, no speech." `expand_prompt(idea,
  target="scene", people="Ben = a boy around seven; Lena = a girl")` writes it in 2 to 7 s and says "the boy", "the
  girl"; their looks come from the cards. Checked with 14 ideas in German, English, Turkish and Chinese: right order in
  all, spoken words kept letter by letter. The FLUX 3 upsampler, which wrote these texts before 1.9.16, described a still
  picture in 180 to 220 words, and shortening them cut away the action. Read the result: small inventions happen.
- `chain_asset_id=<clip 1>`: the new clip starts with the last 25 frames of clip 1, carried in latent space, and
  continues its motion; it is `frames` + 24 frames long. Lay it 25 frames before the end of clip 1 and crossfade over
  those frames (the Studio's `edit.conform` does that). `extend_asset_id` does the same and joins both into one file.
  Not with a start or end image, a loop, a given sound, 48 fps or automatic length (then the last frame becomes the
  start image). At a hard cut the frame step stood out 1.9–2.5×, with the chain at most 1.6×, like ordinary motion.
- `crf` (default 12, about 16 Mbit/s at 1080p; the softness comes from the model, not the encoder).
- `int8_attention` (empty = preselected on NVIDIA from the RTX 20 series; on a Radeon only with the test switch
  described under "AMD Radeon"): the attention in INT8
  (comfy-kitchen), 2.9 times as fast per call as cuDNN; 1080p 5 s in 168 instead of 209 s, DFR 300 instead of
  404 s, same faces, framing and sharpness. `False` turns it off.
- `fast_decode` (since 1.7.0, `features.fast_decode`): the convolutional VAE instead of the diffusion decoder, also in
  one piece over time; 5 s at 1080p decoded in 20 s (the exact one: 23 s on NVIDIA from the RTX 30 on, 72 s elsewhere), with at most 5.5 GB of graphics memory, a little more contrast and colour. Off by default.
- Decoding: since 1.6.1 NVAI-open decodes the whole clip in one piece over time (its node `NVAILTXDecode`). Its
  tiles overlap by 128 pixels and leave out their outer 48, where the decoder is up to 42 of 255 levels off (measured
  against the same latent decoded without tiles): 56 to 59 dB instead of 46 to 50, no steps in brightness or colour.
  ComfyUI's tiled decoding gave the decoder fresh noise per 64 frames; clips of 3 s and longer made before have a
  soft, doubled frame at 2.3 s (and 4.7 s) and a slightly different face after it. Render such clips again.

If an optional file is missing (DFR, 48 fps, automatic length), `features.missing` names the Hugging Face page.

**End image and loop freeze the background.** Whatever is pixel for pixel the same in start and end image stands
still in between: water and smoke changed as little as the static shore (0.3–2 of 255 per half second), even with a
sentence asking them to move. With only a start image they kept moving (water 1–9, smoke 1–12), and the camera of a
medium-wide side view stayed put in 14 of 18 clips. So: end image or loop to hold a face or the framing, only a start
image for a moving background. Say this before rendering.

**Changing roles across clips (a morph):** to show the same person in a new outfit in each clip, do not build end
images from the next clip's start image: helmet, clothing and street then change in the middle of a clip. Chain the
clips instead: generate clip N from its start image only, take its last frame, change only the outfit with FLUX 3 (one
reference image, name the framing such as "framed from the knees up, exactly as large as in the image", do not mention
shoes or anything outside the frame), and use that as the start image of clip N+1. A short crossfade (4 to 8 frames)
then looks like a morph. With the outfit model as a second reference image, FLUX 3 took over the framing of that image.
If the person walks toward the camera, every role starts where the previous one was cut, so the figure comes closer
with each role: in a MiniMax H3 clip the face grew from 145 to 174 px in 2.5 s. Take about 1.25 s per role (the frame at
1.25 s becomes the next start), otherwise headgear and props leave the frame by the third role. A MiniMax H3 clip
barely moves in its first ~6 frames while the previous clip walks on: in a 0.4 s crossfade the heads drifted up to
21 px apart and the eyes doubled. Start the incoming clip after this slow start (find the face in every frame of both
clips and pick the in point where the head tracks overlap during the crossfade: 7 frames brought the gap from 17.5 to
3.7 px) and give the time this costs to the last role.

**Prompt traps:** "shouts" gives grimaces ("says firmly in a rough, deep voice" is calmer); a gesture that "may rise
out of the frame" makes the camera follow it; "The camera holds a medium close-up" pushed in to an extreme close-up,
while "Static camera, a locked-off medium shot; the framing stays exactly as in the first frame." held; "proud, calm
expression" became a grin ("stern, determined expression and does not smile" did not); a raised fist filling the frame
lost a finger; thin props that cross people (rifles, flag poles) morph into each other, so keep them apart in the start
image and don't move them all at once; "fairy-tale … elegant flowing shapes, golden glowing light" painted fairy wings and
glassy ribbons behind the people (3 of 4 clips), "soft rounded shapes, warm golden light" did not (0 of 12 drafts). The same
words in the prompt of a start image gave FLUX 3 golden scrollwork along the borders (4 of 4, with "soft rounded shapes" 0 of
6; "fills the whole frame from edge to edge" did not help). Somebody plays an instrument: "The movements are small and even and
land on the beat of the music. The camera holds steady.", and something large, solid and opaque, best in both hands (a pot
under flat palms, a broom, a tin, a rolling pin); thin sticks that jump between pots, a spoon swung fast with one hand, the lid
of a glass jar and the knobs of pepper mills dissolve. Name the gaze here too: a drummer looking down at her pot squinted through
the finished clip, with "She looks straight into the camera with a small smile." her eyes were straight in 5 of 5. LTX takes
figures of speech at their word: "holds her head up" put both hands to her head (2 of 2).

**Showing that a vehicle drives:** what passes by has to be in the picture. "The camera is mounted rigidly on the car"
or "flies backward in front of the truck at the same speed" gave parked-looking shots (0.3 px of motion per frame).
Inside a car, a start image with plain sand behind the window stayed still even with "the desert rushes past" in the
prompt; filling only the windows with motion-blurred desert (a mask, so the face stays pixel for pixel) made the
landscape stream past (1.5x the motion in the window). Outside, name the bumps, the ground rushing beneath the vehicle
and a camera that shakes with the ride. For a wheel, say where the sand goes ("a thin spray of sand flies backward
off its tread, behind the wheel"): a spray in front of the tyre reads as a wheel turning the wrong way.

**LoRAs** (`features.recommended_for` contains `ltx25`, `features.strength` is the suggested strength): Cinemagraph only
with a start image and `loop=True` (6 % of the picture moved, the face stood still); Slow Motion as above; Fantasy Anime
and Fantasy Painterly change the look clearly; Paper Cut-Out only at 1.5; Claymation and Transition hardly. Lightricks'
other IC-LoRAs need a source video; NVAI-open uses two of them itself: Layout to Render (`guide_asset_id`) and Union-Control
(`edit_video`).

### Person from a photo

Turn a portrait into a video: the face from the photo in a role, saying a line (web interface: Video tab → "Person
from a photo"; for pictures alone, without a video, the same section is in the Image tab).

1. **Start image with FLUX 3:** the photo as `reference_asset_ids=[photo]`, prompt "Cinematic film still. The person
   from the first image, with exactly the same face, eyes, nose, mouth and hair color: <role>. Medium shot from the
   waist up, the face clearly visible, free space above the head.", in the video size with `batch_size=4` (1280 × 704:
   95–98 s). Crop the photo to head and shoulders and name the clothing. FLUX makes faces a little slimmer and younger,
   so compare the four with the photo at full resolution.
   **Always reference the original photo, never a generated result:** every pass repaints the face, and over five
   rounds of result-from-result the skin, hair and eyes drifted visibly; three rounds from the photo stayed clean.
   Small video sizes get too few pixels for a face (864 × 480: the head about 150 px), so render the start images at
   about 0.9 MP or more in the same aspect ratio (864 × 480 → 1296 × 720); the video models scale the start image to
   their size. `qwen-image-edit-2511` (Apache-2.0) also takes the photo as a reference, but matched a real face less
   well than FLUX 3.
2. **Video with LTX-2.5** from the chosen image: motion only, the line in quotation marks with the voice, then the
   sounds; to keep the face, `loop=True` (still camera) or the same image as `end_image_asset_id`.

With a real photo, the photo itself is the most faithful start image: outpaint it to the video size with FLUX 3, the
face stays pixel for pixel. The voice is generated, never the person's real one.

**Recompute the face** when a face drifted from the photo or is too small for clean eyes (video models work in units
of about 32 × 32 px; under ~150 px the pupils went missing): `recompute_face(asset_id, reference_asset_id)` (REST
`POST /api/generate/face-fix`; in the Studio `POST /api/studio/projects/{id}/face-fix` with `scene_id`, the result
becomes a new, chosen take of the scene). One frame (video: at 0.5 s, or the nearest one with open eyes) is redrawn with FLUX 3 from [blurred crop of the
face, original photo]: blurring the clip's features first made the face come from the photo; without it, the face of
a later clip had drifted away from the photo. Head pose, headgear, light and background stay; in a video the redrawn
face is tracked onto the head in every frame (OpenCV ECC, light matched per frame). Measured on an RTX 5060 Ti: image
54 s, a 3 s video 75 s, 0 tracking misses. Since 1.12.4 the clip's own eyelids stay when it blinks, the new face is
stretched to the clip's outline (by at most 14 %; eyes, nose and mouth untouched), whatever moves in front of the
face in the clip (a hand, a collar, a lock of hair) stays in front, and where the face no longer fits (the camera moves in, the head turns) it is drawn again at up to three more places, about 40 s each;
where no face can be found, the original stays (`meta.face_fix`: `keys`, `lid_frames`, `faded_frames`). Limits: the mouth
comes from the redrawn frames, so only for clips without speech; one face per call. With several people in the picture always pass `face_from_left` (0 = far left), otherwise the
photo lands on the most certain face. Without `reference_asset_id` the server follows the asset's origin back to
the photo (Person from a photo, start image, Studio still); `GET /api/assets/{id}/face-photo` tells which one.

**Recompute the face with sound** (since 1.8.7) for mushy teeth and restless mouths in a clip with speech (it does
not repair broken eyes: tested on a face of 89 to 124 px, LTX-2.5 turned the blurry eyes into half-closed lids, also
at sigma 0.85 and full opacity; broken eyes need `recompute_face` with the original photo): `recompute_face(asset_id, method="video")` (REST the same with `"method": "video"`, Studio body
`{"scene_id", "method": "video", "region"}`), no photo. A steady crop of the face (tracked with YuNet, smoothed) is encoded
with the LTX-2.5 VAE, the clip's own sound is encoded and frozen next to it, so the lips stay on the words.
`region="auto"`: from a face of 150 px on **the mouth is redrawn** (since 1.11.0): a tight crop (1.4× the face, up to
1024 px, smaller for long clips and on cards below 16 GB), a mask over lips, teeth and the inside of the mouth (about 9 %
of the crop, open only while the mouth moves), and all eight steps from full noise with a short prompt that describes the
teeth and carries the spoken words; everything outside the mask stays original, the lips are matched to the clip's
color. Smaller faces get the whole face (brows to chin) with two steps from sigma 0.725, as before. Measured on four
speaking faces of 190 to 372 px: mushy or merged teeth became clean separate rows, beard, skin and eyes stayed; 5 s took
about 2.5 min (crop 10 s, LTX 115 s, paste 23 s), 6 s about 3 min. The gentle pass of 1.8.7 to 1.10.1 improved small mouths
only a little. The timing of the lips does not change. Something in front of the mouth (a microphone, a hand) is redrawn
too. Every run turns out differently: look at the teeth in twelve frames in a row, run it again if one is off, always
show the user both versions. Crop and track stay in `<data>/face_pass/<job>` for later use.

On the Mac (FLUX.2 Klein 4B, no prompt expander) the photo goes in `reference_asset_ids`, never as `image_asset_id`
with `denoise`: that keeps the photo's layout. Name gender, age and hair ("The person from the first image, a woman in
her forties with short curly red hair and freckles, with exactly the same face …: now a ship captain …"): with only "the
person" a woman came back as a man in 2 of 2 images, with the description she stayed in 12 of 12. "Keep … exactly as
in the first image" switches FLUX.2 to editing and keeps the photo's clothes and framing.

### Keeping faces, voices and characters over several clips

Measured with one character over many comedy clips and an explainer video:

1. **Face reference:** frontal, looking into the lens, nothing in front of it, sharpened with SeedVR2 (`restore_image`
   with only `sharpen`). A reference with a sideways glance came back from FLUX 3 as a crooked stare; with a good one,
   face and eyes were right in 4 of 4 images. Start images with FLUX 3; MOSS-Image draws a different person, and the
   Ingredients IC-LoRA (a reference sheet instead of a start image) never gave a recognizable face.
2. **Face size:** 250 px or more (medium shot or closer), only the people the shot needs. At 100–200 px eyes blurred
   and running extras melted; LTX works on 32-px cells, so a 30-px eye is a single cell. Measured as the distance
   between the eyes at 1080 rows: under 40 px the face fell apart as soon as the head moved (34 px, 2 of 2), from
   about 70 px it held even while singing and shouting (9 of 9); NVAI measures every image (`view_asset`), and the
   Studio takes the start image variant with the larger face. Do not recompute faces under 30 px in a still: the
   result sat crooked; make the shot again closer. A steep high angle with a 24 mm lens close to a figure on a vehicle
   kept the face large (about 90–115 px) with the body, instrument and vehicle in the picture.
3. **Hold camera and face with an end image** (edited from the start image with FLUX 3) or `loop=True`: similarity
   0.80–1.0 over 5 s, against 0.29–0.44 with the start image only. "Static camera" alone still pushed in (3 of 3).
   Bringing an old photo to life works the same way: crop off its paper edge, extend it to 16:9, `loop=True`. Name the
   expression for the whole clip ("smiles warmly into the camera the whole time"); with "her smile grows a little warmer"
   she turned serious first. Let something behind her move (curtain, leaves) and name the sounds.
4. **Extending** used to see only the last frame, and a different man appeared; since 0.5.17 it carries the last
   second, but face fidelity over long pieces is not measured. Build longer scenes from parts with clean start and end
   images; each seam still jumps slightly (the first frame is 2.4–6.4/255 off its start image).
5. **Nothing in front of the face:** an explosion right behind the person, flying dirt or darkness gave a different
   face a second later. A teacup in front of the mouth did no harm.
6. **Voice:** LTX-2.5 draws the voice anew for every clip from the description, the visible face and the seed. Let
   people speak only with their face in the picture, keep the voice description word for word the same, and make 2–3
   variants per line for the user to listen to (Claude cannot hear). To **lock a voice**, cut an approved line out of
   its take, upload it as WAV and pass it as `audio_asset_id`: four clips carried exactly her line and LTX moved the
   lips to it. The clip length then comes from the sound.
7. **Start image without a face** (from behind): when the person turns round, LTX invents a face. Keep them turned
   away, or give an end image with the face.
8. **Pin an action down through the end image:** the start image with only the result filled in by a mask (FLUX 3:
   a fish in the bucket, everything else pixel for pixel) as `end_image_asset_id`. The whole action played out, one
   fish with one tail, the hands stayed on the rod. If the pose changes, edit with references instead (result image
   first, face second). Simplify props (a rod without a reel).
9. **Small reactions:** describe them small and physical and say what does not move. "flinches briefly, his head and
   shoulders jerk back a little" looked like a sneeze; "his upper body twitches back" came with a lean forward first.
10. **Name what must be seen** with size and place (the incoming shell), say where the person does not look, and pin
    down counts ("exactly one fish … there is no second fish").

- **A real person speaking (since 1.9.8):** LTX-2.5 invents the voice (a real speaker measured 0.76 similar, a line an
  octave too low). Speak the lines first with `generate_speech(voice_asset_id=<recording of them>, language=…)` or use
  their own recording, then pass the chosen take as `audio_asset_id`; the lips follow it. Keep the face large (medium
  shot, eyes ≥ 70 px apart at the video size: a full-body shot had 51 px and similarity 0.34) and hold it with an end
  image made from a real frame (0.77 on average, 0.84 at the end; without end image 0.53–0.66 at the end).
- **Never name subtitles, captions, text, music or cuts in the prompt, not even negated:** a prompt ending in "No cuts,
  music, or subtitles." got misspelled subtitles burned into the picture; at CFG 1 the negative prompt does nothing.
  `generate_video` returns `prompt_warnings` when it finds such words; say positively what is heard ("Only his voice is
  heard in the quiet studio.").

### MiniMax H3

> **License:** The MiniMax H3 Community License excludes the EU, the UK, South Korea and the USA, private use and the
> generated videos included (sections I.3, I.5, V.4). Without a separate license from MiniMax
> (video: <https://platform.minimax.io/h3-license>, image model H3-Image: <https://platform.minimax.io/console/license>) it must not be used there, and nothing made with it may be published,
> stills and screenshots included. The web interface marks the model and every result in red until the user ticks "I
> have obtained permission" under Models; `list_models` shows `license_badge` and `license_confirmed`. Whatever is
> made from a result carries the mark too (upscaled clips, exports, last frames, edits with it as a reference:
> `meta.badge_model`), and the interface checks it against the current tick every time it shows it. The tick is stored
> per data folder, so a second server with its own data folder shows the marks until it is ticked there. Tell the user
> before using it unless `license_confirmed` is true. Anyone offering third parties a tool for generating with it must
> prevent prohibited content (section V.5); NVAI-open filters nothing.

- **Versions:** `minimax-h3-fl2va-int8` (text and an optional start image), `minimax-h3-ref2va-int8` (up to 9
  `reference_asset_ids`, in the prompt `<Picture 1>`, `<Picture 2>` … in their order; since 1.8.5 also a guide video
  `guide_asset_id`, `<Video 1>` in the prompt, for camera and motion; since 1.9.14 `reference_stills` turns a
  video into such references: the look from the video, the motion from the prompt), `minimax-h3-fasth3-8step-int8`
  (fixed 8 steps). Picture and stereo sound, 24 fps, frames on the 17k+5 grid (124 = 5.2 s, up to 362 = 15 s), natively
  768p, final 1080p.
- **Draft, then final:** with `quality="refine"` (two passes, 5.2 s in about 6:30 min) `draft=True` computes only the first
  pass and shows it at the final size (since 1.10.0; about 4:30 min in ComfyUI 0.50, 5:00 min with tela; motion, lips and
  sound are final, the picture is soft); `finalize_video(asset_id)` adds the second one (about 3:15 min, tela 2:40 min) and it
  is exactly the same clip, also from a draft of the other engine. Without the two extra files: check takes at 1344 × 768 (5.2 s
  in 259 s in ComfyUI 0.50, 306 s with tela), then render the best one again with the same seed at 1920 × 1088 in one pass
  (11:22 min in ComfyUI 0.50, tela INT8 12:32 min): similar, not identical. One pass at 1080p adds no detail of its own
  according to ComfyUI's guide, but it gives a small face more units (see below).
  The model works in units of 32 × 32 pixels: a face of about 105 px (from the knees up at 768p) lost its pupils from
  the first frame on with every seed; at 1080p they stayed. See [EYE_CORRECTION.md](EYE_CORRECTION.md).
- **Best picture on 16 GB (`quality="refine"`, since 1.9.15, measured):** a sharp start image with a large face plus two
  passes: pass 1 at 1280 × 704 from the start image (20 steps), latent upscaler ×1.5, pass 2 at 1920 × 1056 with
  NVIDIA's refiner LoRA, gentle (0.8, start 0.6, 2 steps): 5.2 s in 6:26 min in ComfyUI 0.50 (tela 6:35 min), finer than the
  turbo LoRA, lips and blinks stay. Preselected for MiniMax H3 FL2VA where `features.refine` is true (NVIDIA RTX 30/40/50, its two extra files, 4.5 GB,
  listed in `features.missing.refine`; 40 GB of system RAM or more); `quality="standard"` computes one pass. Without a
  start image no setting changed the picture visibly; render 5 to 10 s (trained on 124 to 362 frames; two
  passes are measured up to 10.1 s in ComfyUI 0.50, 13:39 min and 44 GB of system RAM; `features.draft_final.final_max_frames`
  names the limit on this card). For lively shots LTX-2.5 moves far more.
- **Finalize the approved take:** `finalize_video(asset_id)` (REST `POST /api/video/finalize`, Studio
  `POST /api/studio/projects/{id}/finalize`) computes only the second pass again, with the refiner's full steps (1.0, start
  0.91, 3 steps), and takes mouth and eyes from the clip, because the full steps keep a singing mouth half closed: about
  4:45 min for 5.2 s (tela 4:20 min), finer skin, hair and fabric, the same motion and sound. The clip stays. Details and the tela commands:
  [MINIMAX_QUALITY.md](MINIMAX_QUALITY.md#best-picture-start-image-and-two-passes).
- **Compute engine (since 1.13.0 ComfyUI 0.50 or tela):** Auto takes ComfyUI 0.50 on an RTX 50 with 40 GB of system RAM or
  more: as fast as tela, 10.1 s in one piece without window jumps. RTX 30 and 40 and computers with less memory stay with tela,
  because black pictures with INT8 models were reported for an RTX 4070 Ti SUPER in ComfyUI (#18121, open; none in 21 clips
  on an RTX 5060 Ti) and tela needs less system RAM. tela (sfumato-ai/tela, C++/CUDA, BUSL-1.1: free for private use and
  below USD 1M in revenue)
  downloads once on the first MiniMax job (about 600 MB with ffmpeg), uses the installed model files and plans the
  graphics memory itself. With the preselection it uses Spark and the LiteCa step cache, on an RTX 50 with its own
  recalibrated NVFP4 version when downloaded (optional file `tela_nvfp4`, 12.8 GB per version, offered only on RTX 50;
  on RTX 30/40 with 32 GB of system RAM or less and under 24 GB of VRAM its INT4 version `tela_int4`, 11.8 GB, because
  tela pins at most half of the RAM on Windows and INT8 then does not fit entirely; unmeasured):
  5.2 s at 1344 × 768 in 266 s (NVFP4) or 306 s (INT8) instead of 532 s in ComfyUI 0.46 on an RTX 5060 Ti 16 GB, GPU
  checked free before each run; without speed-ups it computes dense (607 s). ComfyUI 0.50 with Spark and its Forecast
  Cache needs 259 s (INT8). Ripple, Veda, FastH3, H3-Tiny and H3-Image stay in ComfyUI (tela cannot read the ComfyUI NVFP4 file of H3-Image). `compute_engine()` shows `minimax`
  (choice, what computes, installed); `compute_engine(minimax_engine="comfyui")` or `"tela"` switches, only on the user's
  wish. Results carry `meta.engine`. RTX 30/40 are unmeasured. For a scene longer than 10 s plan several shots with `quality="refine"`, each with its own start image. On 16 GB tela renders in one pass up to 13.7 s at 1344 × 768 and 7.3 s at 1920 × 1088; longer clips run in windows of 141 frames and the picture can jump at their borders (prompt sections with ` || ` did not prevent it), so keep single shots within these lengths and plan calm close-ups: in a fast chase with wide shots faces stayed mostly at 11–80 px ([MINIMAX_LONG_CLIPS.md](MINIMAX_LONG_CLIPS.md)). **Picture quality:** write MiniMax prompts in MiniMax's own format (`integrated_multimodal_description: [Shot 1] …`, speakers `(S1)`, spoken words in `<d>[English] …</d>`, `overall_soundscape:`, `non_diegetic_music:`): sharper faces at no extra time; INT8 instead of NVFP4, no Spark/LiteCa, euler 32, CFG above 1, the FP16 VAE and the full model brought nothing visible. Since 1.9.14 `generate_video` converts a plain MiniMax prompt into that format by itself (`minimax_format`, on by default; the sent form is in `meta.prompt_sent`), and `expand_prompt(target="minimax")` writes it from an idea. Keep faces about 200 px wide or more. Measurements, prompt skeleton and a table of what is good for what: [MINIMAX_QUALITY.md](MINIMAX_QUALITY.md), over MCP `guide("minimax")`.
- **Preselection:** 20 steps with `sparse_attention="spark-attn"`, `step_cache=True` and `int8_attention=True` (since 1.13.0;
  before that sol-attn without a cache, twice the time in ComfyUI); do not add a turbo LoRA (at 1080p it lost side action and much of the sound). Earlier preselection, for
  comparison: turbo LoRA 8 steps v1.1 with both switches, 9.4 s at
  1344 × 576 in 6.6–6.9 instead of 37 minutes. `recommended=True` (default) fills what a call leaves open,
  `recommended=False` takes the call literally. Fastest: turbo 4 + sol-attn (4.5–4.8 min).
- **End image and loop:** `end_image_asset_id` and `loop=True` work with a start image, in one pass and with
  `quality="refine"` (tela and ComfyUI, tested with 2.3 s clips): the clip ends on that picture.
- **Slow motion:** it moves about half as much as LTX-2.5; describe the pace of every movement ("bursts in a split
  second", "at full real-time speed"), which made an explosion 30–55 % stronger. FastH3 moves almost like LTX.
- **Prompt:** full English sentences in this order: style and shot size, the start image as it is (people, objects, how
  many, light), then what happens in time order with a pace per movement. A still camera gets the last sentence, a camera
  move is tied to the action (`The camera pushes in with small amplitude at slow speed as she lifts her gaze`). Name only what
  the start image shows completely, negate nothing, write spoken words word for word in quotation marks. Several shots
  as `[0s-3s] … [3s-5s] …`; NVAI-open turns that into MiniMax's cuts (`[Shot 2] At 00:03.000, the camera cuts to …`).
  `expand_prompt(target="minimax", reference_asset_ids=[start image])` writes it from an idea in 5 to 18 s. Rules with what
  went wrong otherwise: [MINIMAX_QUALITY.md](MINIMAX_QUALITY.md#writing-the-prompt).
- Test series and hardware advice: [MODELS.md](MODELS.md#minimax-h3-since-0518).
- **Derivatives** (since 0.5.35, the same license): the **Pika H3 Flex** adapter by Pika Labs for the FL2VA version
  (`loras=[{"model_id": "minimax-h3-pika-flex-fl2va-v1"}]` with `minimax-h3-fl2va-int8`): 6 fixed steps, motion in real
  time instead of slow motion; 5.2 s at 864 × 480 in 100 s with sol-attn and INT8 attention. **H3-Tiny**
  (`minimax-h3-tiny-17b-fewstep-ref2va`): Ref2VA pruned from 33 to 17 billion parameters and distilled to 6 fixed steps,
  reference images as above, no LoRAs, bf16 weights (34 GB) with offloading on 16 GB; 5.2 s at 864 × 480 with one
  reference, sol-attn and INT8 attention in 140 s. The **Ripple** LoRA by WepeNerd (`minimax-h3-ripple-v1`, since
  1.9.4) carries one or two edited frames over the whole clip with WepeNerd's Ripple nodes (MIT, set up by NVAI-open):
  REST `POST /api/generate/ripple` (`source_asset_id`, `anchors` [{`asset_id`, `time_s`}], `duration_s`, `megapixels`
  1), MCP `greenscreen(output="ripple")`; 5.2 s at 1 MP in about 11 min.

### Other video models

- **Wan:** describe the motion explicitly, or little happens. 832 × 480 is the cheap default, frames 4n+1.
  Wan 2.1 T2V 1.3B for fast tries, Wan 2.2 TI2V 5B for quality (13 GB VRAM). **Wan 2.2 A14B** (`wan22-t2v-a14b` from
  text, `wan22-i2v-a14b` from a start image; two experts loaded one after the other) is the choice for **bodies in fast
  motion**: with the Lightning LoRAs (4 steps, cfg 1) and INT8 attention, both preselected, 5 s at 1280 × 720 take about
  290 s (start image 308 s) on 16 GB, MP4 at 16 fps without sound. In a gymnastics test (a cartwheel in the prompt)
  the body stayed anatomically right in every frame, where LTX-2.5 smeared it; LTX-2.5 stays more natural in calm scenes and has sound. Name the number of people
  ("exactly one dancer"), otherwise two came. At 960 × 544 it takes 130 s, but the hard move did not come there.
- Text-to-video models take no start image; an image-to-video model without `image_asset_id` fails with a clear
  message.
- **Kandinsky 6** (since 0.5.25, `kandinsky6-pro-distill-int8` / `kandinsky6-lite-distill-int8`, NVIDIA only):
  picture and sound in one pass, 5 s at 864 × 480 and 24 fps, frames 49–121 (4n+1), text or start image, fixed
  10 steps with CFG 1 (no negative prompt). The prompt describes the picture with spoken words as `<S>…<E>`;
  `audio_prompt` describes what can be heard, loud sources named explicitly. Pro about 9 min for 5 s (INT8
  attention preselected), kept action
  and face in the tests; Lite about 5 min, objects fell apart. Use it when LTX-2.5 misses the action, and tell the user
  the license: the sound is non-commercial (audio VAE CC BY-NC), the video VAE is not licensed in the EU, UK and South
  Korea. Without a start image Pro put black bars at the top and bottom (2 of 2 clips, with and without
  "cinematic"); give it a start image in the video format.
- **MAGI-2** (since 1.15.0, `magi2-qtip15-mix`, NVIDIA from RTX 30, 134 GB on a fast SSD, 64 GB of memory recommended): picture and
  sound in one pass at 1920 × 1088 or 1088 × 1920 and 25 fps, from text, a start image or a given sound (`audio_asset_id`: it stays
  as it is, the picture is made for it), 2 to 8 s (frames 8n+2, up to 202), 8 fixed steps with CFG 1 (no negative prompt), no
  Spark and no draft. It takes about 15 minutes for 5 s and about 24 minutes for 8 s on an RTX 5060 Ti: tell the user first, use `wait=False`.
  **Non-commercial only, and that includes the videos**; real people only with their consent. Prompt: style and place, action in
  order, camera, sound last, spoken words in quotation marks; without speech end with "No music or speech." In the tests faces, teeth and
  hands stayed clean, a little crisper than LTX-2.5, which makes the same clip in about 4 minutes: take MAGI-2 for a single clip, not for a series.
- **Wan 2.1 VACE 1.3B** (since 0.5.36, `wan21-vace-1.3b`, Apache-2.0): one `reference_asset_ids` image sets the
  character, the prompt the scene; 832 × 480 at 16 fps, 2 s in 207 s with ComfyUI. It also runs through Vulkan on
  older Radeons and Intel cards (2 s in 276 s on the same card); there it encodes its context in tiles.
- **Layout to render** (since 0.5.36, LTX-2.5, `guide_asset_id`): a rough grey layout video (clay render or blocky
  playblast, 24 fps) sets the camera and the motion; pass an image painted from its first frame as `image_asset_id` for
  the look. No sound, at most as long as the layout; not with an end image, loop, given sound, extending or DFR. The
  first job downloads two nodes by Lightricks from GitHub (LTX-2 Community License) and restarts ComfyUI once.
- **PAN 2** (since 0.5.35, `pan2-int8`, Apache-2.0): a world model that simulates what happens after an action, from
  text or an optional start image, 1248 × 704 at 24 fps, up to 20 s, no sound. It follows a JSON world-state caption
  most closely (`video_style`, `lighting`, `perspective_view`, `subjects_lifecycle`, `events` with times); free text
  works less precisely. 50 steps with CFG 2.5 on 29 billion parameters: 1 s took about 5 minutes on 16 GB, so start
  short and warn the user.
- Tested and not built in: the **Restore** IC-LoRA (did not bring a changed face back and added artifacts) and
  **Ingredients** (see above). HunyuanVideo 1.5 is not an option in the EU.

### Upscaling a finished video (since 0.5.23)

`upscale_video(asset_id)` (REST `POST /api/video/upscale`; in the web interface the **Upscale ×2** button under a video
in the History) doubles the width and height with **RelayVSR ×2** (`relayvsr-x2-int8`, Apache-2.0, 5.3 GB, needs
ComfyUI 0.45 or newer; the setup brings v0.50.0): a Wan 2.2 model computes every 15th frame in one step, a small
decoder fills in the frames in between. Sound and frame rate stay, a generated video is read from its lossless copy,
and the result lands next to the source (a Studio take stays in its project folder) with a lossless copy of its own.

- Measured on the RTX 5060 Ti, 5 s at 24 fps: 1024 × 576 → 2048 × 1152 in 38 s, 1920 × 1088 → 3840 × 2176 in 104 s
  at up to 14.5 GB of video memory. About four times as sharp as plain enlarging (variance of the Laplacian 88 against
  22), the face stayed the same; LTX-2.5 generated directly at 1080p was still a little finer.
- Still surfaces twitch slightly every 15 frames (on a wooden post +0.9/255 at each key frame).
- Limits per run: input at most 1920 × 1088, output pixels × frames at most 4K × 121 (1080p: 5 s, 1024 × 576: about
  17 s). Cut longer clips first, in the Studio by splitting the clip.
- **Not recommended:** on a clip with fast motion it rounded edges, oversharpened them, blurred objects and invented content (plants on rubble). For 1080p, generate at 1080p directly (LTX-2.5
  renders it in two stages itself); offer `upscale_video` only when the user asks for it. The app no longer suggests
  it. `POST /api/studio/projects/{pid}/upscale` with `{"scene_id": …}` still makes the upscaled version the chosen
  take (the old one stays, chains treat both as the same take).

- For a recognizable person, measured on 14 Dec 2026: a 704 × 1280 clip upscaled with RelayVSR came out 0.70 similar to
  the real face (SFace), plainly enlarged 0.75, the same clip rendered natively at 1088 × 1920 0.77. RelayVSR sharpens
  wrinkles and skin into something new; render natively, or enlarge plainly where 1080p is not safe (Radeons).

### Restoring melted product print (since 2 Dec 2026)

Video models keep a product's shape and colour but melt its small print (MiniMax H3 product replacement, LTX, Wan: the
video VAE packs 16 × 16 pixels into one cell). `restore_product_text(asset_id, reference_asset_id, mask_asset_id)`
(REST `POST /api/generate/text-restore`; in the web interface **🏷 Restore print** under a video in Generate and at the
take of a Studio scene, `POST /api/studio/projects/{pid}/text-restore`) does not generate letters: it follows the
printed surface through the clip and lays the print of a sharp reference onto the clip's own surface, as soft as the
clip around it; a hand in front stays in front. A new video next to the source; the old one stays.

- The reference: a sharp, straight-on picture of the same product side. A packshot on a plain background works as it
  is; for a photo, give a mask the size of the reference, white over the label (in the web interface: drag a
  rectangle over the label).
- CPU only, no models; it runs next to GPU jobs. Measured on a Ryzen 7 5700X: 1344 × 768, 124 frames in about 1 min;
  1440 × 2560, 243 frames in ten shots, in about 2 min.
  Up to 4K: frames are kept as 8 bit, the print is followed on a copy of about 1080p and laid on at full size.
- Small products (a bottle next to a face, a label of about 60 px) are looked for the way the clip itself draws them:
  the print is first found where the product is large, and the average of those shots is the pattern for the others. So
  a clip in which the same product is also seen large needs no search boxes. A shot without a clear fit stays as it is.
  A weak find must also hold real print structure in the label's colours, so a cheek, a wall or a white bathrobe that
  only happens to line up with the layout is not taken for the label.
- For shots that were still not found pass `search_boxes`, a rough box around the product per shot (REST:
  `{"30": [400, 880, 600, 1110]}` in pixels of the video; MCP: `"30: 400,880,600,1110; 200: 300,1000,480,1300"`). Every
  frame is aligned onto the shot's best frame (no drift, not smoothed: the print jerks along with the video), then the
  whole shot is seated where the clip has its own print. The melted print is removed once per shot on the median of its
  frames (no shimmer, the tone kept, so no light outline), and shots whose print the clip already draws right (a sharp
  close-up) are left as they are.
- The box may be rough, but the label it finds has to be 0.15 to 2.5 times the box's size: at most about six times
  the label. Best practice: run once without boxes, then read `meta.text_restore.shot_list` of the result (per shot
  `{a, b, found, fit, kept, box}`, frames a to b-1; `fit` 1 = exact) and add a box only for shots with `found` 0 that are
  not `kept`; look at shots with a `fit` under 0.6. `meta.print_track` is a tracking video
  (green = found, orange = unsure, light blue = the search boxes).
- `replace`: `label` (default) replaces the whole print area once per shot; `print only` is the older way with patches
  around the print; `whole area` the whole marked area. `soften`: 1 = as soft as the clip (natural), 0 = sharp.
- In the web interface (since 3 Dec 2026) the boxes are drawn on the video: pick a frame with the slider and drag a
  rectangle, "⤢ Draw large" shows the video full size; a bar above it shows the last run per shot (green found, orange
  unsure, red not found, grey left as it is). In the Studio the scene keeps them per source video in `params.print_boxes`
  (`{source_asset_id: {frame: [x0, y0, x1, y1]}}`, a restored take is computed from its source), with
  `params.print_replace` and `params.print_soften`; the Studio endpoint also takes `search_boxes`, `soften` and
  `replace` in its body.
- Do not re-render the label with the video model afterwards (like the face pass): tested with pi-H3 on 2-3x crops,
  medium strength rewrote the real letters into wrong ones, light strength (0.30-0.45) kept them but added flicker and
  no measurable sharpness.
- The same nodes for ComfyUI: "Product Text Restore" in github.com/Mantux775/ComfyUI-and-side-Projects.

## Studio: whole videos from scenes

A Studio project has two timelines. The **composition** holds scenes (prompt, model, length) on four lanes, `video`
(video clips or still images), `voice`, `music` and `sfx`, plus markers that say what goes where. The **edit** holds
the real clips on the tracks V1, V2 (above V1) … and A1, A2 …, with in and out points, speed, gain, transitions and
zoom. `edit.conform` puts videos on V1, music on A2, voice lines on their own track "Voice" and sound effects on their
own track "Sounds" (both added the first time); a video scene that speaks a line (`params.audio_from`) keeps the length
of its take when the line is longer than the scene. The web interface uses the same commands as the MCP tools, so the
user sees every change live and can undo it.
User guide: [STUDIO.md](STUDIO.md). NVAI-open for Mac has the same Studio, REST interface (`/api/studio/*`) and project
format. There video scenes use the Mac's own video model, or FLUX 3, LTX-2.5 and LongCat on a rented server; without a
server a chain starts from the last frame. The Mac has no MCP access yet, agents use REST.

**Music video to the user's own song (since 1.9.3):** read `guide("music_video")` ([MUSIC_VIDEO.md](MUSIC_VIDEO.md))
first. In short: `studio_song(action="add", project_id=…, path=…)` lays the song on A1, measures tempo and the cut grid
and splits off the vocals; scenes on whole grid units of 2 to 4 s (plus the 1.4 s lead-in); `params.song_sync=true` for shots where someone sings
with the mouth visible (LTX-2.5 gets that part of the song plus the 1.4 s lead-in as its sound, the lips follow it),
`params.song_sync="backing"` for band, dance and action (the same excerpt without vocals, otherwise every visible
mouth sings along); after `edit.conform` those clips land muted over the song and fit. When the song is moved later, run
`edit.song_sync`: it measures each clip's own sound against the song and shifts the in-point. It compares sound only: if
somebody drums out of time in the picture, generate the scene again with another seed. There is
no singing model: the vocals always come from the user's song.

| Tool | Purpose |
|---|---|
| `studio_projects` | Projects, newest first |
| `studio_create(name, width, height, fps)` | New project, returned in compact form (times in seconds) |
| `studio_get(project_id, conform_plan=False)` | Scenes with status (`empty`, `waiting`, `running`, `done`, `error`) and take, markers, tracks, clips, the project `folder`; `conform_plan=True` adds what `edit.conform` would do |
| `studio_command(project_id, command, params)` | One command: `scene.add/update/delete/take`, `marker.add/update/delete`, `edit.conform`, `clip.add/move/trim/razor/delete/update/key/detach_audio/link`, `track.add/delete/update`, `batch`, `project.update` (the tool description lists the parameters). A field the command does not know changes nothing: the answer lists it under `ignored`, with the name that was probably meant (since 1.10.0) |
| `studio_generate(project_id, scene_ids=None, wait=True)` | Generates every scene without a take, or the given ones; `wait` blocks for at most an hour. For several DFR scenes use `wait=False` and poll `studio_get` |
| `studio_export(project_id, preset)` | Renders the edit, returns the file path |
| `studio_estimate(project_id, scene_ids=None)` | Estimated time per scene and in total before generating |
| `view_asset(asset_id, frames=3)` | Shows an image or frames of a video as pictures, also over a remote MCP connection |
| `ask_user_choice(title, groups, intro, project_id)` / `choice_result(round_id, wait_s)` | The user picks between candidates in a window of NVAI-open; with `scene_id` + `apply` the pick lands in the scene (since 1.9.11) |
| `guide(topic)` | This guide, by topic (`studio`, `video`, `images`, `settings` …), shipped with NVAI-open |

**Imported projects:** `POST /api/studio/import` returns the project with `issues`, and
`GET /api/studio/projects/{id}/check` lists them at any time: per scene or clip `problem`, `fix` and `can_fix`, for
example a model from the other platform (MiniMax H3 from Windows on the Mac, LTX-Video 2B from the Mac under
Windows), references to missing media, missing takes, clips without media. `studio_command(project_id,
"project.repair", {"ids": [...]})` applies them (without `ids`: every fixable one) as one undoable step; a
repaired scene computes with the active model of this computer. `GET /api/studio/projects/{id}/package/info` lists what a
package would hold and how large it gets, before you download it with `GET …/package?masters=true`.

For people, the web interface has an assistant (**✨ Assistant** next to "Conform") that builds a project in seven
steps. Its building blocks are a good model for your own prompts; `POST /api/studio/wizard/plan` returns the models it
would pick and the expected time (MiniMax H3 only once the user has confirmed its license; until then `license_hidden`
names an installed one), and `GET /api/hardware` the detected graphics card with the typical time per model
(estimated from the hardware catalog, or measured once jobs have run). Tell the user these times before long runs.
`POST /api/estimate` with `{"items": [{"kind": "txt2video", "params": {...}}]}` estimates any job with the parameters
you would send (`seconds`, `source` = `history` when measured on this machine, `cold` for starting the engine and
loading the model, and `filled`: the settings NVAI-open adds where you leave them open), and `POST /api/studio/projects/{id}/estimate` does the same per scene, built from the same request
as generating. Over MCP, `estimate(kind, params)` answers for one planned call with the seconds, their source and a
quality block (recommended settings on this card, deviations and their cost, also a clip too long for this card);
`health().hardware` says how reliable times are on this card, and waiting jobs carry `estimate_s` and, once they
run, `remaining_s`.

### A long video from a scenario (since 1.6.0)

`studio_plan_scenario(scenario, seconds, style, character)` lets the local language model split a whole story into
shots of 3 to 5 seconds: `seconds`, `continues` (no cut: give the scene `chain_from` = the scene before, its last 25
frames carry over), `prompt` (an LTX-2.5 picture prompt in English), `line` and `speaker`. After at most four
continuations comes a cut with a new start image (`reanchor: true`), because every chain drifts a little in face,
colour and sharpness. `fallback: true` means the model returned no readable storyboard and the sentences were spread
evenly: check every shot. Build the project with `scene.add` per shot (start images for the cuts, see below), then
`studio_generate`. Every finished clip is a take in the project, so after a crash `studio_generate` renders only what
is missing and continues a cut-off clip after its last saved stage.

After every continuation the Studio measures the seam (`video_tools.py seam`): the carried frames must match (measured
0.5–0.7 % on nine real chains) and the step from the last carried to the first new frame must not stand out. A scene
whose take jumps by at least 2.5 % of the tonal range and three times its usual motion carries `seam`
({step, jump}) in `studio_get`: regenerate it or keep it with `scene.update` `params.seam_keep = <take id>`.
`POST /api/studio/projects/{id}/seams` measures older takes. Colour drift towards the start of a chain is reported
(`meta.seam.drift`) but never flagged: fades and changes of place are wanted. Exports of a project with spoken lines
(voice clips, videos that speak a line, quoted speech in an LTX-2.5 prompt) get an SRT next to the film
(`meta.subtitles`).

**Product with its real print.** Scenes with `params.print_auto: true`, `print_ref_asset_id` (a sharp picture of the
product side) and optionally `print_mask_asset_id` get "Restore print" by themselves after every finished video take
(CPU only, next to the GPU); the restored clip becomes the chosen take. The assistant's path "A product with its real
print" sets this up; check `text_restore` in the take's meta afterwards (`shot_list`: found, kept, not found) and add
search boxes for shots that were not found.

### From an idea to a project

When the user describes an idea, work through these steps. They are the order that worked best in our own projects;
the measurements behind them are in the sections below and in [Video](#video).

1. **Ask only what changes the plan:** length, format (16:9 for YouTube, 9:16 for Shorts), look (photo-real film,
   animation, painting), who appears and whether anyone speaks, music or not. Decide the rest sensibly and say what you
   chose.
2. **Check the machine:** `health()` first, and look at `gpu_busy` before anything else: when `free` is false,
   another program computes on the card or holds much of its memory (a game, a browser playing video, another AI
   tool); name it to the user and ask before starting any GPU work, and never end it yourself (since 1.9.11 long video
   and Studio runs answer `gpu_busy=true` then; `ignore_busy_gpu=True` only after the user agreed). Then
   `list_models(kind="video")` and `kind="image"`, and take what is
   `recommended` and installed. Cards without CUDA and ROCm (older Radeons, Intel Arc) compute through Vulkan: video
   with `ltx25-distilled-gguf` (with sound, needs about 26 GB of system RAM) or `wan22-ti2v-5b-gguf` at 832 × 480,
   start images with `flux2-klein-4b-gguf`; there a 2 s clip takes 10 to 30 minutes. Before generating, call
   `studio_estimate` and tell the user the total.
3. **Plan the shots and show the plan:** one scene per shot, 4 to 5 s each (LTX-2.5 on 16 GB at 1080p with the best
   quality: 5 s take about 4 minutes, a scene with a start image may be up to about 7 s long),
   with what is seen, what moves and what is heard. Put every direction the user gave into the prompts, sentence by
   sentence; a dropped detail is the most common miss.
4. **Start images first** for every shot with a person or character and for every shot whose look has to match the
   others: image scenes on the video lane, or `generate_image(project_id=…)`, with FLUX 3 (style first, or `upsample_prompt=False` with a full prompt) or Krea 2 for
   photographs, `batch_size=4`. For the same person in more shots, pass the chosen image as `reference_asset_ids`.
   Photo-real start images end with "The picture fills the whole frame from edge to edge." (without it 4 of 12 had black
   bars). Whatever the shot is about (the joke, the product, the danger) must already be visible in the start image;
   the video only moves it. Check the candidates with `view_asset` and **let the user choose** with
   `ask_user_choice` (one group per scene, `scene_id` and `apply: "start_image"`), then wait with
   `choice_result(round_id, wait_s=600)`: picks made without asking often missed what the user had in mind.
5. **Video scenes** get the chosen picture as `params.image_asset_id`. Prompt as in [LTX-2.5](#ltx-25-the-first-choice):
   one paragraph in the present tense, 4 to 8 sentences: shot, place and light, the action with verbs, people, the
   camera, the sound last. Name loud sounds explicitly (soft ones came out barely audible; NVAI-open now raises them to −23 LUFS) and every moving background
   element: water, smoke, rain, lights, wind in trees, otherwise the background stands still. Say what stays still in
   one positive sentence and never mention what must not happen, not even negated. Spoken words in quotation marks with
   the voice, about 2 words per second.
6. **Join shots** that continue each other in the same place with `chain_from` (or a `chain` marker); leave hard cuts
   as they are.
7. **Voice and music:** narration as voice scenes (`params.voice` in one sentence: gender, age, pitch, pace, mood);
   once the user approves a line, give every further line `voice_from` that scene, because a described voice differs
   per seed. Music as one sentence with genre, instruments, drums and mood, ending with "BPM: 100.", a few seconds
   longer than the video.
8. **Generate:** `studio_generate(wait=False)` when it takes more than a few minutes, then poll `studio_get`. When you
   expect to choose between takes, set `project.update {"video_quality": "draft"}` first (since 1.10.0): every clip then
   computes only its first stage (LTX-2.5, 5 s in 1080p: 38 instead of 107 s; soft, but with the real motion, faces and
   sound), and `studio_generate(final=True)` finishes exactly the chosen ones. Check
   every take with `view_asset` (three frames of a video): faces and eyes, hands, lettering, whether the action happened.
   For a miss, set a new seed with `scene.update` and generate that scene again; the old take stays. You cannot hear:
   ask the user to listen to voices and sound.
9. **Conform, don't finish:** `edit.conform` puts the chosen takes into the edit. Export only when the user asks; many
   cut themselves. If the user has already worked on the edit, add only the new scenes (`studio_get(conform_plan=True)`
   shows new lengths as `new_length_s` and what would be cut off as `cut_s`;
   then `edit.conform` with `scenes`) instead of rebuilding it.
10. **No upscaling as a way to 1080p:** render the size you need (LTX-2.5 at 1920 × 1088); `upscale_video` rounded
    and oversharpened edges and invented content on fast motion, so run it only when the user asks.

Workflow:

1. `studio_create`, then one `scene.add` per shot, each video prompt written like for `generate_video`. Add
   `marker.add` with `kind="chain"` where two shots must join seamlessly and `kind="transition"` for dissolves.
   Without `model_id` a scene gets the best downloaded model of its lane (since 0.5.30), and `studio_get` lists
   `hints` per scene (too long for 16 GB at 1080p, a character without a start image, a prompt not in English, a
   voice line under a video that makes its own sound): resolve them before generating.
2. Tell the user how long it will take, then `studio_generate`. Look at three frames of every video take at full
   resolution; for a scene that missed, set a new seed with `scene.update` (`params.seed`) and run
   `studio_generate(scene_ids=[…])`. The old take stays, `scene.take` switches back.
3. `edit.conform`, cuts with `clip.razor`, `clip.trim`, `clip.delete`, then `studio_export`. If the user has already
   worked on the edit, read `studio_get(conform_plan=True)` first and pass `scenes` and `overwrite` instead of
   conforming blindly. Many users cut themselves: after new takes, conform them into the edit and let the user decide
   before exporting a final version.
4. Markers of kind `ai` that are not done are tasks the user left for you: carry them out, then `marker.update` with
   `done=true`.

Voice scenes (since 0.5.21): the prompt is the spoken text; `params.voice` describes the voice, `params.voice_from`
takes over the voice of another voice scene (the recording behind its chosen take, or that take with its text when the
voice was described; the scene waits for it), `params.voice_asset_id`
with `params.voice_text` takes it from a recording (`params.accent` keep or remove), `params.language` sets the language. A voice scene takes the length
of its take, so plan gaps between lines and move scenes after generating.

**Characters** (since 0.5.24, feature `studio_characters`): `character.add` with `name`, `loras` ([{model_id, strength}],
the look, for example a LoRA the user trained and added with `add_lora`) and a voice with the same fields as a voice
scene (`voice`, `voice_from`, `voice_asset_id` + `voice_text`, `language`); `character.update` / `character.delete`.
Since 1.11.0 (feature `card_trash`) a deleted card stays restorable for one day: `character.restore` with `id` puts it back
into the project and its scenes, `GET /api/studio/cards/deleted` lists what waits there, `DELETE
/api/studio/cards/deleted/{project_id}/{card_id}?pictures=true` removes it for good. A card is the same one in the Studio
and under Generate → Character sheets, so tell the user which scenes lose it before you delete one.
Assign them per scene: image and video scenes list who is seen in `params.characters` (each character's downloaded
LoRAs that fit the scene's model are added, their trigger words go in front of the prompt unless it has them, the
scene's own `params.loras` win); voice scenes speak with `params.character` (the character's voice replaces the scene's
own fields); a video scene with `params.audio_from` = a voice scene id takes that line's take as its sound, so LTX-2.5
moves the lips to the character's voice and the clip takes the line's length (the video waits for the line;
`edit.conform` does not lay that line a second time, the plan counts it in `spoken_in_video`). A described voice
differs per seed: once a line is approved, set it as the character's `voice_from`. A character may hold several LoRAs
(say Qwen-Image for stills and LTX-2 for clips); a scene whose model none of them fits runs without them.

**A new card from an existing one (since 1.10.0, feature `card_variants`):** `character.add` with `variant: {of: <card id>,
mode, change, look}`. `same` (default) keeps face, hair and body, for vehicles and props shape and parts, and changes what
`change` says (`"a blue raincoat and yellow rubber boots"`; only `"a red scarf"` adds that piece to the same clothes) or, for things, `facts` (`{"color": "dark green", "condition":
"worn"}`); `look` is another card, by id or `{project, id}`, whose clothes or colors and materials are taken over (posture
and hands come along from its picture, whatever the prompt says: check them). `match` makes somebody or something else in the
same look (`change` and `facts` say who or what); for a new person leave the prompt to `cast_generate`, it lets FLUX 3 expand
it, and without that they wore exactly the same clothes. Then `cast_generate` role `main`,
let the user choose, and the views. The base card needs a chosen picture and stays unchanged. Do not write "the same woman
in another jacket" into a card of its own: it knows nothing of the first one.

**A finished card from another project (since 1.10.0, feature `studio_cards`):** `character.add` with `from_card: {project,
id}` copies the card with its chosen pictures, details, LoRAs and voice; the original stays as it is. `voice_card: {project,
id}` takes only the voice. `GET /api/studio/cards` lists the cards of all projects, over MCP `studio_get` of the other project
shows them under `characters`. Look there before you make a character a second time.

**A character from a LoRA in one call (since 1.9.15):** `character.add` with `from_lora: <LoRA id>` takes name, trigger,
description, main image and strength from the LoRA (picture and description only if it was trained in NVAI-open), and
`scene: <scene id>` puts it into that scene. Without a description add one that names the colors. `params.loras_off:
[model_id]` switches the LoRA of a card off in one scene; the start image then follows the card's pictures. `studio_get`
lists a hint when the scene's image model knows a character only from its description, with the model to take instead. Two
characters from two different LoRAs mix in one picture (2 of 2 measured); with a main image on both cards FLUX 3 draws them
from the pictures instead (2 of 2 right, 100 instead of 465 s), so give LoRA characters pictures as well.
Switching a scene between text, start image, chain or loop keeps what it had in `params.way_kept` and brings it back.

To stop a run, `POST /api/studio/projects/{id}/cancel` (feature `studio_cancel`) cancels every queued and running job of
the project's scenes and releases waiting chained scenes; finished takes stay. Never cancel a run the user started
without asking.

**Times** are seconds with the suffix `_s` (`start_s`, `duration_s`, `at_s`, `in_s`) or ticks (254 016 000 000 per
second). Set clip starts in ticks when they follow other clips: rounded seconds (4.7917 + 4.5) left a 0.03 ms gap and a
black frame in the export.

**Music:** generate the track a few seconds longer than the video (24 s for a 20 s video) and move only its in point
until the track's own ending falls on the end of the video and its full entry on the key moment; no fade-out needed.

**Editing commands:**

- **Speed:** `clip.update` with `speed` (0.1 to 10); the sound keeps its pitch. If a slower clip would run into the
  next one, pass `overlap`: `clamp`, `ripple` or `overwrite`.
- **Transitions:** `transition={kind, duration_s}` with `dissolve`, `dip_black`, `dip_white` or `wipe`; a `transition`
  marker acts on the clip that starts at it. The outgoing clip runs on past its out point, so a clean dissolve needs
  about 0.5 s of its own material there; otherwise its last frame freezes.
- **Zoom:** `clip.update` with `scale` (0.1 to 8), `anchor` [x, y] (the focus point that stays in place) and
  `scale_keys`, or `clip.key` with `id`, `at_s` and `value` for one keyframe (`delete`, `clear`). Below 1.0 the clip
  becomes a picture in picture over the track below. Keyframes live in media time, so a cut or a speed change keeps
  them on the same moment.
- **Reverse and mirror (since 1.9.0):** `clip.update` with `reverse` and/or `mirror` (true/false) on a video clip.
  Reverse only where the motion looks natural backwards too (a camera move, a pan): on vehicles in sand, smoke and
  flames the user rejected it (dust and fire run backwards); make such a scene again with a new start image that shows
  the moment before the action and the driving direction in the prompt. The Studio computes the file once with its lossless copy, mirrors in/out so the same
  stretch plays, and keeps the original in `source_asset_id`. Mirroring also flips writing and the driver's side.
- **Start images with cards (since 1.9.0):** `POST /api/studio/projects/{id}/cast/start-refs` with
  `{picks: [{character_id, roles}], model_id, limit}` returns `reference_asset_ids` in order, a `prompt` block ("The
  person from the first image: <description>. The vehicle from the second image: …"), the cards' `loras` that fit the
  model, `faces` (close-up per person for `recompute_face`) and `style` (the sentence of the project's style, empty
  without one). Pass those to `generate_image`: `style`, then the block, then the scene; end start images in a video format with "The picture fills the whole frame from edge to edge."
- **Cards on a scene (since 1.9.1):** `params.characters` with card ids (cards with pictures) and
  `params.cast_views` `{card id: [roles]}`; `studio_start_image` (REST `POST …/scenes/{sid}/start-image`) then sends
  their views as reference images (FLUX 3; Krea 2 gets only the descriptions, its references are style only) with the
  description sentences before the prompt and keeps the variant with the larger face. The scene hints warn when the
  start image's main face is under 40 px, and say "on the small side" under 70 px.
- **Whole in the start image:** everything the clip is about must be whole inside the start image. An object cut
  off by the frame edge (a hook in a 9:16 strip) gets invented by the video model as soon as it moves into view, and
  it rarely matches the rest of the film.
- **Cards only for what is whole in the shot:** a vehicle card in a shot of a wheel, the hood, a window or the
  footwell came out as a pasted miniature; without the card the vehicle was invented wrongly (width, glass, side). For
  such shots cut the start image from an approved picture or edit one with it as a reference. Write the seat side and
  the driving direction as picture sides ("the driver in the right half of the windscreen as seen from the camera").
  The start image shows the beginning of the clip: since 1.9.16 it leaves out sentences that start with "Then …" (what
  happens only later; with the sentence in the picture two children laughed in it already), and since 1.9.5 the camera
  sentences of the video prompt (FLUX drew the steel arm), the scene's
  start image follows its chosen take, and the face photo comes from the first person card of the scene.
- **Another format of an approved project** (for example a 9:16 version for Shorts): new start images in the new
  format invented the vehicles again, and extending a close-up upward and downward repeated the subject (a second
  head). What works: cut a strip in the new aspect ratio around the subject from the approved start image of each take
  and sharpen and enlarge it with SeedVR2: nothing is invented. Since 1.9.5 `studio_reformat(project_id, format)` (REST
  `POST /api/studio/projects/{pid}/reformat`) does all of it: a new project with cards, scenes, sound, texts and
  markers, every video scene with a sharpened crop as its start image, and its end image, if it has one, cut at the same place. The placement is automatic (faces, then detail,
  pulled to the middle; measured against 41 hand-set strips: 116 px off on average, 9 over 200 px), so look at every
  crop; `params.reframe.cut` flags a busy edge or no face inside (`params.reframe.end.cut` for the end image), and `studio_reformat(project_id, scene_id=…,
  center=0…1)` moves one. Scenes with "backing" need "Separate the vocals" once for the song of the new project. If the main object is wider than the strip, cut wider and continue only the plain sky or ground
  above and below it, so the object stays whole.
- **Text (since 1.9.0):** text blocks lie on text tracks (T1, T2 …) above all video tracks: `text.add` with
  `start_s`, `duration_s`, `text`, a `preset` (`clean`, `title`, `subtitle`, `lower_third`, `credits`, `typewriter`, or the name of one of the user's own
  presets from `GET /api/studio/text-presets`) and any
  style field (`font`, `size` as a share of the picture height, `color`, `stroke`, `shadow`, `box`, `anim_in`/`anim_out`),
  `x`/`y` for the centre of the block. `text.key` with `at_s` animates `x`, `y`, `scale`, `opacity` and `rotation`
  linearly. Fonts: `GET /api/studio/fonts` (installed families, presets, defaults). The export draws with the same
  arithmetic as the preview (position and height exact, width within 0.3 %). Put a CC BY credit into a `credits` block
  rather than a separate image. `text.subtitles` (since 1.9.1) puts every spoken line of the edit (as in the SRT) on a
  text track of its own as `subtitle` blocks, wrapped to the picture width, long lines as several subtitles; running it
  again replaces only those.
- **Green screen (since 1.9.3):** for people the user filmed in front of green, `greenscreen(...)` keys them (screen
  colour from the picture edge, floor and wall separately, hair edges partly transparent, the screen light removed in
  the direction of the screen colour, interior colours unchanged) and puts them on a background with its light. For an
  exact likeness key the whole clip (`output="video"`, the sound stays); a start image plus the recording as
  `audio_asset_id` gives LTX-2.5 lips that follow the line, but LTX draws the face anew. Describe the background with
  the light and eye level of the recording. Green clothes in front of green are keyed out too. With MiniMax H3, the Pika
  Flex and the Ripple LoRA installed, `output="ripple"` (since 1.9.4) carries the composite of one frame over 3 or 5 s
  of the clip: the scene's light on the person in every frame, motion, timing and sound kept; H3 computes the picture
  anew at 1 MP (fine detail softer), about 11 min per 5 s; the H3 license applies, so check it with the user first.
  [GREENSCREEN.md](GREENSCREEN.md)
- **Subtitles from the original recording (since 1.9.3):** `studio_transcribe(project_id, clip_id, language)` lets
  Whisper large-v3 (Audio area) recognise the sound of one clip, for dialogue the user recorded in any language
  (`"tr"` for Turkish, `"auto"` detects it). Each sentence gets its own timing from the word timestamps and lands as a
  subtitle on the text track (burned in) and in the SRT; the sound stays untouched. Show the lines to the user and fix
  mishearings with `text.update`: corrections survive `text.subtitles` and go into the SRT, which follows the subtitle
  blocks as they appear in the picture. For lips that follow such a recording, give LTX-2.5 the recording as
  `audio_asset_id`.
- **Social media (since 1.9.1):** `studio_social_package` renders the versions per platform (9:16, 4:5, 16:9) with the
  texts inside each platform's safe area, optionally the subtitles first, and a post text from the local language
  model. It never posts; show the user the videos and the text, only the user approves. From an idea: a narrated or
  scenario project in portrait 1080 × 1920, generate, `edit.conform`, then the package.
- **Take check (since 1.9.0):** every new video take is measured right after it is made (optical flow per third,
  frozen frame changes, face size); `studio_get` lists `take_checks` per scene (`{take_id: [codes]}`), older takes
  get measured with `POST /api/studio/projects/{id}/check-takes`. Codes: `still`, `still_part` (a third barely
  moves; a small subject that moves in front of a calm background counts as motion since 1.12.1), `frozen` (≥ 15 % of frame changes without motion), `rim_still` (background stands, only the middle moves),
  `small_face` (eyes < 40 px apart at 1080 lines), `tight_face` (< 70 px; since 1.12.1 wheels, flowers and flames no
  longer count as faces), `slow_start` (since 1.9.1: the picture
  stands still for `value` seconds from the in-point; LTX-2.5 took 0.6–1.2 s in a music video, so clips cut at
  0.5 s stood still on screen; since 1.9.2 the Studio generates a lead-in of about 1.4 s, `meta.lead_in_s`, and
  starts the clip after it: start later in the edit or raise `settings.lead_in_s`, and write the action as
  already going, not "starts to"). Read them before you choose or present a
  take; still frames do not show these faults (in a 21-clip test a four-frame review missed 10 of 13 faults the user
  noted, the check caught every "stands still" and both broken small faces without a false alarm). It does not see
  the driving direction: compare `rim_dx` (the background's direction) with the prompt yourself.
- **Tracks:** `track.add` (`video` on top, `audio` at the bottom), `track.delete` (not V1/A1), `track.update` with
  `hidden` and `muted`; both apply to the export. Voice lines go to their own audio track (`lane: "voice"`, shown as
  "Voice"/"Stimme"), which `edit.conform` adds the first time and adds again after `track.delete`.
- **Groups:** `clip.move` with `moves=[{id, start_s, track}]`, and `batch` with `commands=[{command, params}]` as one
  undo step.
- **Sound and links (since 1.4.0):** `clip.detach_audio` (`id` or `ids`) puts the sound of a video clip on the first
  free audio track as a clip of its own and mutes the video; a muted clip or one without sound is refused.
  `clip.link` (`ids`, `unlink`) makes clips one unit: `clip.move`, `clip.razor` and `clip.delete` take the partners
  along unless `unlinked: true`.

**Project folders:** every project has its own folder `assets/Studio/<name>` (`folder` in `studio_get`). Takes,
exports, last frames and uploads land there; `list_assets(folder="Studio/<name>")` lists them. It names only files that
still exist; `GET /api/assets` marks the others with `missing: true` and leaves them out with `present=true`. Images, videos, sound
and restored photos made for a project outside its scenes go straight into its folder with `project_id` on
`generate_image`, `generate_video`, `generate_audio` and `restore_image`. `clear_history` leaves project folders alone.

**Clips rendered elsewhere (since 1.10.1, feature `upload_made`):** the Studio shows next to a clip's name what it was
rendered with. A clip from your own script or another program carries that along: `POST /api/upload` with `file`,
`folder` and `made`, a JSON object with any of `model_id` (from `list_models`) or `model` (a name), `quality` (`draft`,
`standard`, `dfr`, `one`, `refine`, `full`), `first` (`[1280, 704]`, the size of the first pass), `steps`, `steps2`,
`cfg`, `seed`, `loras` (`[{model_id or name, strength}]`) and `engine`. For a file that is already there:
`POST /api/assets/{id}/made` with the same object, `{}` takes it back.

**How a scene becomes a job:**

- **Video:** LTX-2.5 with frames = 8n+1 from the length, 1920 × 1088 for projects from 1900 px and 1280 × 704 below
  (turned for portrait), as "Best quality (DFR)" when the detail IC-LoRA is installed and the scene has no end image,
  loop or layout video. MiniMax H3 runs in two passes at 1920 × 1056 when its two extra files are installed (since
  1.9.15), otherwise in one pass. The project setting `video_quality` is the default for all scenes (`dfr` = best,
  `standard` = faster, for both models; `draft` = first only the first stage of every clip, since 1.10.0: then
  `studio_generate(final=True)` finishes every scene that carries `final` in `studio_get` from its draft, and every final
  takes the place of its draft in the edit by itself; scenes with an end image, a loop or a layout get a small clip and a
  final with the same seed); per scene `params.quality`: `dfr`, `refine` (MiniMax), `standard` or `draft`. `params` pass on `seed`, size, `image_asset_id` (start image), `end_image_asset_id` or `loop`, `audio_asset_id`,
  `reference_asset_ids` (models that take references, such as Wan VACE) and `loras`; since 0.5.40 also
  `guide_asset_id` (layout video, LTX-2.5, standard quality) and `audio_prompt` (Kandinsky 6), since 0.5.41
  `temporal_upscale` (48 fps, with DFR) and `motion_speed` (slow motion). A field set to `null` falls back to the
  model's default.
- **Look of the project (since 1.9.15):** `project.update` with `loras: [{model_id, strength}]` sets LoRAs for the whole
  project. Each works in every image and video scene, and in the start images, whose model takes it; trigger words are
  added by themselves. `params.loras_off: [model_id]` switches one off in a scene, `params.loras` with the same LoRA sets
  another strength there. At most 8 LoRAs per job, including those of the characters.
- **Still image:** the model's preset size in the project's aspect ratio (Qwen-Image-2512 about 1.76 MP, FLUX 3, Krea 2
  and MOSS-Image about 2 MP, other models about 1 MP; a title card with Qwen: `params` 1664 × 928). `params` pass on
  `seed`, `negative_prompt`, `reference_asset_ids` and `loras`.
- **Music and sound:** the scene's length, up to 300 s.
- **Voice:** Qwen3-TTS speaks the scene's text in a described voice, Chatterbox in a voice from a recording
  (`voice_asset_id` + `language`), taken from its params or its character (see above); a recorded
  audio file can also be added as a take (`scene.take` with `asset_id`).
- **Chain:** a video scene with `chain_from`, or starting at a `chain` marker, continues the earlier scene: with LTX-2.5
  it takes over the last 25 frames, and `edit.conform` lays the take exactly over them with a dissolve, so the edit
  keeps the length of the scenes. Otherwise the last frame becomes the start image. If the source is generated in the
  same run, the chained scene waits (`waiting`) and starts as soon as its source is done. A chained scene whose take
  began from an older take of its source carries `stale` with a reason: generate it again, or keep it with
  `scene.update` `params.chain_keep = {take, source}` from `stale` if the user wants to.
- **Order in the GPU queue:** sound, still images, videos grouped by model, chained scenes last, so LTX-2.5 is not
  unloaded in between.

**Export presets:** `youtube-1080p` (H.264, 24 Mbit/s), `youtube-2160p` (H.265, 40 Mbit/s), `shorts-1080x1920` (H.264,
10 Mbit/s), `av1-1080p`, `project` (H.264 in the project's size), `master` (FFV1 in MKV, pixel-exact) and `prores`
(ProRes 4444 in MOV). The encoder is found by trying one frame: NVENC, AMF, Quick Sync, then software. The sound of all
clips is mixed, set to −14 LUFS and limited at −2.5 dBFS; the export runs in its own queue next to generating. Clips
within 5 % of the project's aspect ratio fill the frame (LTX's 1920 × 1088 loses 8 rows), others are letterboxed.

Be honest about the cost: 10 minutes made only of LTX-2.5 clips are 120 clips of 5 s, about 2½ hours at 720p, 5½
hours at 1080p and 11 hours with DFR. Still images with music and voice are much cheaper.

### Letting the user choose

Since 1.9.11 the user picks between your candidates in a window of NVAI-open instead of you picking: before every
video run for start and end images, for drafts and whenever you made two or more versions of the same thing, and for
anything else that is a matter of taste (character pictures, takes, voices, music). Picks made by an agent alone often missed what the user had in mind (crossed eyes, a wrong detail).

1. Make the candidates (`batch_size=2` to `4`) and look at each with `view_asset` at full size: faces and eyes,
   hands, construction, lettering. Write what you noticed into the candidate's `note` ("face partly visible under the
   goggles", "built wrong: single spinning discs instead of a cup star"); the user reads it next to the picture.
2. `ask_user_choice(title, groups, intro, project_id)`: one group per decision, `candidates` as asset ids or
   `{"asset_id", "label", "note"}`, optional `compare` (pictures shown only for comparison, such as the shot before),
   `multi: true` for several picks. For a single decision `groups` can simply be the list of asset ids (since 1.9.15).
   With `scene_id` and `apply: "start_image"` (or `"take"`) the pick is entered in
   the Studio scene right away. NVAI-open opens the window by itself (header chip "Choice open"), with a magnifier at
   full resolution, a large view, a note per group and "None fits, make it again"; the returned `url`
   (`…/#auswahl=<id>`) opens it too.
   **Compare** in the window (since 1.9.15) puts the versions on top of each other: the number keys switch at the same
   spot, videos at the same moment, at fit, 100 % and 200 %. So offer versions that differ in one thing (another
   quality, another seed, before and after a rework) as one group and say in `label` what differs.
3. `choice_result(round_id, wait_s=600)` until `status` is `answered` (or `cancelled` when the user discarded it).
   Per group: `picks`, `note`, `redo`. For a group with `redo`, change the prompt or seed as the note says and offer a
   new round; carry out notes on chosen pictures before you build on them.

REST: `POST /api/selection` (create), `GET /api/selection?status=open`, `GET /api/selection/{id}`,
`POST /api/selection/{id}/answer` (`{picks: {group: [asset ids]}, notes, redo}`), `DELETE /api/selection/{id}`;
events `selection.created` and `selection.answered`.

### Recipe: an explainer video with a presenter

1. **Start images first.** LTX-2.5 invents a new face in every text-to-video scene, so a person who appears more than
   once needs start images: `flux3-klein-nvfp4` in the video size with `batch_size=4`, style first. For more shots of
   the same person pass the chosen image as `reference_asset_ids` ("The woman from the first image, with exactly the
   same face, glasses, curly hair and dark green hoodie, …"): 4 of 4 kept face, clothing and room. Give each scene its
   image as `params.image_asset_id`; the scene prompt then only describes motion, speech and sound.
2. **Speech:** the line in quotation marks with the voice, plus "Static camera, a locked-off shot; the framing stays
   exactly as in the first frame." Plan about 2 words per second (15 words ran past the end of a 6 s shot, 11 fit),
   give the person something to do after the line, leave gestures out (even "a single quick wave" lasted 2.5 s), use
   commas rather than exclamation marks (after "Hi!" a 0.6 s pause), and show product names on screen instead of
   having them spoken. You cannot hear the take: check that speech is there and ask the user to listen.
3. **Quality per scene:** `params.quality="dfr"` for shots with a face and speech, `"standard"` for the rest (5 s at
   1920 × 1088: about 240 and 160 s).
4. **Title cards** are image scenes with `qwen-image-2512-nvfp4` at 1664 × 928 and the text in quotation marks ("…
   nothing else written anywhere"): 3 of 3 letter-perfect.
5. **Music** is a scene on the `music` lane; after `edit.conform` it lies on A2, lower it under speech with `gain_db`
   (here −9 dB).
6. **Vertical for Shorts:** a new project at 1080 × 1920, start images from FLUX 3 at 1088 × 1920 with the landscape
   start image (layout) and the presenter (face) as references, spoken clips with the approved line as
   `audio_asset_id`, export `shorts-1080x1920`.

### Recipe: short comedy scenes with one character

1. **Keep the format of the original:** for a 1920 × 802 film, scenes at 1920 × 832 (the export crops 15 rows top and
   bottom); that also saves a quarter of the pixels.
2. **The face from the original** (frontal, looking into the lens, sharpened with SeedVR2) as the FLUX 3 reference,
   clothing written out, medium shot or closer, four variants per scene.
3. **The joke has to be in the start image.** A soldier holding a washing line in the air is not funny; FLUX tied the
   line to the gun barrel in 0 of 4 images. When a connection is missing, edit the best variant (it as the first
   reference, the face as the second, "Change only …, keep … exactly as in the first image"): 4 of 4 right.
4. **Write the timing into the prompt:** "For the first two seconds nothing happens: …, then the tank suddenly fires"
   gave 1.3 s of calm build-up; without it the shot came after 0.2 s. Deadpan: "his face completely still, his eyes
   fixed on the distance".
5. **Cutting it into an original film:** check it for pulldown first (a 30p file holding 24p repeats every fifth frame)
   and set the in points so that every original frame appears exactly once. Match the loudness: new scenes came out
   about 9 dB louder than the original and got `gain_db` −9; measure quiet scenes in their new place.

## Lossless copy of every video

Every video model also writes the frames losslessly (FFV1 in MKV, sound as float PCM taken before the limiter). The MP4
stays the file for previews, browsers and Unity; the copy is the source for editing. `generate_video` returns it in
`lossless_files`, `master=False` skips it. It costs about 32 MB per second at 1080p. The Studio's YouTube export from
the copy reached 42.3 instead of 37.7 dB PSNR at the same file size, and a chain start image from it is pixel-exact.
The MP4 is BT.709 and says so in the file, so players and browsers show the colors of the start image.

## Image to 3D

Two stages: an image, then `image_to_3d` on it. **There is no text prompt for the mesh stage**: the image fully
determines the mesh. `text_to_3d(prompt)` does both and adds what the reconstruction needs:

```
text_to_3d("a weathered stone gargoyle", faces=60000)
```

**What's in the image ends up in the mesh:** floor, table edges and cast shadows become plates under the object,
gradients and fog become floating strands, two objects fuse. A base that belongs to the object (a statue's pedestal)
is fine. So the image prompt includes "the complete object including any base that belongs to it, plain flat
background, no cast shadow, not standing on a floor or table", and the negative prompt "cast shadow, floor, ground
plane, table surface, environment" (not "pedestal" or "base"). With TRELLIS.2, `background_mode="birefnet"` (default)
gives clean edges and `clean_specks=True` (default) removes loose fragments; TripoSG always cuts out by flood fill from
the borders, so give it a plain background. `project_front=True` puts the source image onto the front so lettering
stays readable.

| | TripoSG | TRELLIS.2-4B |
|---|---|---|
| Output | geometry only | geometry + PBR textures (2048²) |
| Time | ~60 s warm | ~75 s warm, ~160 s with loading |
| VRAM | ~10 GB | ~14 GB |
| Faces | `faces=-1` full (~200k), otherwise 10,000–40,000 | `faces` (default 100,000), `texture_size` |
| Comes with | the setup | an installation from source |

Neither mesh is guaranteed to be watertight, and both need retopology before going into a game; tell the user.

## VRAM: one card, one model

16 GB holds one model; the server runs GPU jobs one after another. Before a model over 13 GB (Wan 2.2 I2V A14B) call
`POST /api/backend/free` ("Free VRAM" in the web interface). `image_to_3d` frees ComfyUI's memory before the mesh, so
make all images first and then all meshes. Downloads run in their own queue. Since 1.8.3 the server frees ComfyUI's
memory itself before a video model on computers with less than 48 GB of RAM when the previous and the next model do
not fit into RAM together (Wan 2.2 A14B after LTX-2.5 on 32 GB); with more RAM nothing changes.

**Two NVIDIA cards (since 1.16.0):** the stronger one computes, and the second one (8 GB or more) takes work off it by itself. It decodes
finished LTX-2.5 clips while the first card computes the next, computes whole MiniMax H3 clips of up to 5 seconds with tela, takes images, music, sounds and `expand_prompt` out of the queue next to a
long video when they are finished sooner there, and expands the prompts for FLUX 3 and MOSS-Image. Since 1.17.0 it also speaks every line (`generate_speech`, about 3 s per line
even while a video is running, so voices need not wait for it), and both cards compute a MOSS-Image picture together (69 instead of 89 s at the preset size; with the same seed small
details differ from a picture made on one card). **Otherwise it only helps when something is waiting: submit the whole series at once** (`generate_video(wait=False)`, `studio_generate` for all scenes) instead of one job after
the other. Four 5-second clips in 1080p took 6:18 instead of 7:31 minutes (RTX 5060 Ti with an RTX 4060). A job names the card in
`params.second_card`, `params.decode_card` or `params.both_cards`. `compute_engine()` → `second` shows the choice, `compute_engine(second_card=["clips", "jobs",
"text", "voice", "split"])` sets it and `[]` lets the second card rest, only when the user asks for it. `second.text.missing` names the small
language model FLUX 3 needs on a card with 8 GB (6.7 GB), `second.clips.missing` the program tela for MiniMax: ask before you download it,
tela then with `compute_engine(install="tela")` (about 600 MB). **Leave `seed` empty for a series with MiniMax:** the second card uses another
version of the model, the same seed would show another scene there, so a clip with a `seed` stays with the first card. Details and all times: [CARDS.md](CARDS.md#two-nvidia-cards).

**Several graphics cards:** without a choice, the strongest card computes. `PUT /api/gpus` can give images, language models and 3D a card of
their own; a second NVIDIA card then no longer helps out. Since 1.9.15 `GET /api/gpus` → `cards` lists every
card in the computer, also from different makers, with `compute` (cuda, rocm, vulkan), `active` and `ready`;
`PUT /api/gpus {"vendor": "intel", "index": 0}` moves everything there when `ready` is true. Otherwise NVAI-open has to be set
up for it first, which closes and restarts it: leave that to the user ("Which card should compute?" in the menu of the
memory display).

**Another graphics card than at setup (since 1.9.15):** `health` → `card_setup` says what is due (`kind`: setup, missing,
driver or new, with `title` and `text`), null when everything fits. Tell the user and let them start the switch themselves;
until then jobs that need ComfyUI are refused with the same text, unless the user chose "Later".

**AMD Radeon (experimental):** PyTorch with ROCm 10, falling back to 7.2.1. Do not use the `-nvfp4` ids there;
`list_models` marks the right versions as `recommended` (on a Radeon RX 9000 with 16 GB FP8 and bf16, on others INT8). 3D
needs NVIDIA. Older Radeons (RX 5000, Vega, Polaris) and Intel cards compute through Vulkan since 0.5.35, GeForce GTX 900
and 1000 since 1.9.16 (a GTX 16 does images and videos that way, sound and speech with CUDA) (`health` →
`vulkan_engine`, `vulkan_audio`): images with `flux2-klein-4b-gguf`, `zimage-turbo-gguf`, `flux3-klein-gguf` and the SDXL
models, video with `ltx25-distilled-gguf` (with sound), `wan22-ti2v-5b-gguf` and `wan21-t2v-1.3b` through
stable-diffusion.cpp, sound with `stable-audio-3-small-sfx-gguf` / `stable-audio-3-medium-gguf` and the narrator voice
through audio.cpp. `flux3-klein-gguf` is recommended from 15 GB of graphics memory (Arc A770, Arc Pro B70), slow below. "Expand prompt"
needs ComfyUI and does not work there yet. The server preselects these models and their sizes. Details: [DIRECTML.md](DIRECTML.md). On a
Radeon RX 5000 or RX 6500/6400 the setup also installs PyTorch with ROCm since 0.5.38 and checks it on the card; if
that worked, `compute_engine()` reports `rocm_optional: true`. Auto stays on Vulkan as above, and
`compute_engine(engine="comfyui")` computes everything with ROCm on the card (experimental and unmeasured on these
cards; ComfyUI restarts on the switch, so ask the user first). Radeons with ROCm and 8 GB (RX 6600, RX 7600) also get
the five `-gguf` image and video models, which compute through Vulkan while everything else stays with ROCm. On every Radeon with ROCm
NVAI-open starts ComfyUI without pinned memory and without its model compiler and, on Windows, with
`GPU_RESOURCE_CACHE_SIZE=64` (both fixes for errors and slowdowns reported on RDNA4); further ComfyUI options for a test
go into `comfy_start.json` in the data folder, for example `{"args": ["--disable-dynamic-vram"]}`. LTX-2.5 is
preselected there in 1280 × 704 without DFR (on an RX 9060 XT 5 s take about 7 minutes, and a 1080p run crashed
Windows); 1920 × 1088 stays selectable. `features.size_caution.max` names the largest size that ran safely there
([1280, 704], since 1.6.2): Generate warns above it, so tell the user before you render larger on a Radeon.
INT8 attention for video is an experimental switch on RDNA 3 and 4 (the menu of the
memory display, `GET`/`PUT /api/attention` with `radeon`; `{"int8_attention": true}` in `comfy_start.json` does the
same for a test), and `scripts/amd_measure.py` times the same short jobs with several start configurations
and puts your own file back afterwards.

**Own compute kernels on RDNA 3 and 4 (since 1.18.0, experimental, not measured on a real Radeon):** NVAI-open's kernels for
LTX-2.5, which decode in a third of the time on GeForce cards, also exist for the RX 7000 and RX 9000. Before the first
LTX-2.5 clip NVAI-open checks them once on the card (one to two minutes, the job's stage says so), then the first clip after
each start times both ways and keeps the faster one. Nothing to set. `GET /api/attention` shows `kernels` (`status`:
`pending`, `ok`, `failed` with `reason`, `off`; `blocks`: also the kernels of the sampling steps), `PUT /api/attention`
with `{"kernels": false}` switches them off, `true` checks again after a failure. Do not promise a speed: say that it is
unmeasured there, and ask for the times if the user wants to help.

The voices and the Audio area compute outside ComfyUI. Since 1.9.10 they avoid two errors of the ROCm packages for
Windows on every Radeon, as ComfyUI does for itself: MIOpen cannot build batch norm, LSTM and GRU there (a C++ header is
missing in the packages up to ROCm 10.0, PyTorch only says `miopenStatusUnknownError`,
[ROCm/MIOpen#3956](https://github.com/ROCm/MIOpen/issues/3956)), so PyTorch computes them with its own kernels; and
flash attention fails on some cards only once it runs (seen on an RX 9060 XT, `hipErrorInvalidValue`), so the voices do
without it there and the Audio area tries it out first. The log names both in one line starting with `Radeon:`. Checked with both errors
simulated on an RTX 5060 Ti: voices just as similar and about 10 % slower, separated tracks equal down to rounding, the
same transcript; only learning a noise from examples takes about seven times as long. "Report a problem" now includes the voice logs.

**Proof that INT8 attention ran (since 1.8.3):** every result computed with INT8 attention carries
`int8_attention_check` in its details, and `generate_*` and `job_status` return it as `int8_attention`: `ran`,
`int8_calls` (calls of the INT8 kernel), `pytorch_calls`, `errors`, `error`, `passes` and `sampling_s` (pure
sampling time; the rest of the job is loading, text encoder and decoding). If the kernel fails, the job continues
with PyTorch attention and `error` names the reason. ComfyUI's start warning "Could not run flash attention" on
RDNA 4 concerns its default attention (VAE, text encoder), not this kernel; it is also why decoding LTX-2.5 took half
of the job on an RX 9060 XT (409 s for 5 s at 1280 × 704, sampling about 73 s, decoding about 212 s; Wan 2.2 A14B
489 s, both measured by a tester, since 1.8.3 the basis of the estimates for that card). Since 1.18.0 the own kernels
decode there without that attention once the card has passed the check; `fast_decode=True` is the smaller decoder. If the user wants 1080p on a 16 GB Radeon: fast decoding, Standard
instead of DFR, at most 4 s, and tell them to save their work first (unmeasured, one 1080p run crashed Windows).

On these Vulkan cards: for people with `zimage-turbo-gguf`, name the framing and ask for space above the head
("medium shot from the waist up, his whole head inside the frame with space above it"): the whole head was in 4 of 4
images with it, in none without it. `wan22-ti2v-5b-gguf` computes with flow shift 8 (as in ComfyUI's template; with 3
moving figures smeared) and loads the Wan text encoder as GGUF (system memory 4.4 instead of 7.2 GB, same result).
Times on these cards are rough estimates from the class measurements until two runs of your own exist.

**Graphics memory on the Vulkan engine (since 1.9.15):** before every video NVAI-open works out a limit: the memory of the
card, minus what other programs hold right now, minus 1 GB (until 1.9.14: always 7 GB). `compute_engine()` returns it as
`vulkan_vram` (`total_gb`, `used_gb`, `recommended_gb`, `choice_gb`, `limit_gb`, `min_gb`; null where nothing computes through
Vulkan). `compute_engine(vulkan_vram_gb=12)` sets an own limit for images and videos, `0` goes back to automatic, and every
result names its limit in `meta.vram_limit_gb`. Leave it on automatic unless the user needs the memory for another program:
at 5 instead of 13.4 GB LTX-2.5 took 67 instead of 59 s, Wan 2.2 TI2V 97 instead of 50 s, because its decoder then works in
tiles. Whole jobs with 1.9.15 on an RTX 5060 Ti through Vulkan: LTX-2.5 56 s for 2 s at 832 × 480 and 230 s for 5 s at
1280 × 704, both with sound. A value above the recommendation makes Windows move memory into system RAM, and the job crawls. People find the
same slider in the menu of the memory display and under Models → Your hardware.

**Intel Arc:** ask for driver 32.0.101.8974 or newer (the setup assistant links to it). Older ones allow single blocks of 1 GB
only; NVAI-open then decodes images from 1024 × 1024 and Wan videos in tiles, LTX-2.5 clips from 84 frames at 832 × 480 in pieces of time,
otherwise that part would compute on the processor. `meta.cpu_fallback` in a result means a part did.

**Videos of this engine** are MP4 with a lossless copy (`meta.master`) since 1.9.15. In 1.9.9 to 1.9.14, LTX-2.5 with sound stopped at the
very end with "WebM audio encoding requires FFmpeg" on computers without `ffmpeg` in the search path: update, or install ffmpeg.

**Choosing the engine (since 0.5.35):** the user can let stable-diffusion.cpp compute the SDXL models and
`wan21-t2v-1.3b` on an NVIDIA card too, through CUDA or Vulkan (Models → Your hardware, or a click on the memory bar).
`compute_engine()` reads the choice, `compute_engine(engine="sdcpp", sdcpp_backend="cuda")` sets it (REST
`GET/PUT /api/engine`); only the options it lists run on the card. `health().engine` shows what computes. Jobs with
ControlNet, reference images or video LoRAs still run in ComfyUI. The first switch downloads the program (Vulkan 30 MB,
CUDA about 1 GB); until `ready` is true, ComfyUI computes.

| Job (RTX 5060 Ti 16 GB, model loading included) | ComfyUI | sd.cpp CUDA | sd.cpp Vulkan |
|---|---|---|---|
| SDXL 1024², 28 steps | 14–16 s | 23 s | 21 s |
| Wan 2.1 T2V 1.3B, 832 × 480, 33 frames | 122–128 s | 168 s | 145 s |

ComfyUI stays the fastest on NVIDIA, so leave it on `auto` unless the user wants to compare, and ask before switching.

## Remote GPU: a rented server computes

`health().remote` is not null when images, videos and music compute on a Linux server the user rents by the hour
([guide](REMOTE_GPU.md)). `hardware`, `gpu_now` and `list_models` then describe that server: take the version `list_models` marks as
recommended there, and download with `download_model` as usual, the files go straight to the server. Voices, singing, talking photo, 3D
and export stay on the PC, and so do music and sound effects as long as the server has no audio model but the PC has one (since 1.12.1). The user manages the server under "Models" → "Remote GPU": automatic setup, storage and models, security
check, switching, costs.
Projects, scenes and finished clips that compute there carry the mark "Remote: name of the server"; in the result's `meta` it is
`remote_server`. `health().remote.asleep` true: the server is stopped (or the user froze it at the provider); the next job starts it by itself
and takes a few minutes longer. `health().remote.others` above 0 (since 1.12.3): another NVAI-open is computing on the same server, for example
the user's second PC. Your jobs wait for it; cancelling or switching here leaves its run alone, only stopping the server ends it.
Pictures and voices of other people go there only with their consent; NVAI-open deletes inputs and results there after every job.

**It costs money as long as it runs, and NVAI-open never stops it by itself.** After 20 minutes without work it reminds the user. Say when
everything is done, so that they can stop the server, at Trooper.AI in NVAI-open, otherwise at the provider. Only the user rents,
registers, switches, stops or deletes a server. **Nobody freezes it from here:** since 1.12.2 NVAI-open cannot freeze a server any more, not
even with a button, because starting a frozen one too often gets it blocked.

**Providers have rules, and breaking them can cost the user the server or the account.** What we know about Trooper.AI:

| Rule | What it means for you |
|---|---|
| After three starts from frozen within three hours, or nine within twelve, thawing is blocked for twelve hours. That is what its own error message says; it is not in the documentation. | Never freeze the server, neither through the provider's API nor in its dashboard. For a pause the user stops it, but not again and again: NVAI-open asks before every stop and shows how many there were in the last three hours. Collect the jobs and run them in one go. Never start or stop the server to try something out, and never in a loop. |
| [Stopped](https://www.trooper.ai/docs/blibs/status), a server keeps its card, starts again quickly and [costs 35 %](https://www.trooper.ai/docs/blibs/payment) when billed by the hour. After six days in a row the provider may freeze it itself (terms, 4.8). | Tell the user what a pause costs. If they do not need it for days, cancelling is cheaper, but then the models there are gone. |
| After freezing the server rests for about 15 minutes. | If the user froze it there: a job waits by itself, do not submit it again. |
| [Port scans are forbidden](https://www.trooper.ai/terms) (4.5), and so is any research into the infrastructure (4.6): the server is terminated, the account suspended. | Never scan or probe the server or its neighbors, neither from inside nor from outside. |
| Deleting or resetting servers often may be read as such research (4.6.1). | Never suggest to delete the server and rent a new one to get around a block. All models on it would be gone, too. |

A refused start comes back with the code `limit` (HTTP 409) and names the time from which it works again. Do not try again before that. Tell the
user and offer to compute on their own card until then; they switch with "This PC" in the memory display at the top. If you build or test
something that starts and stops servers, do it against a simulated provider, never against the user's server. Other providers have
other rules: read their terms first.

## Licenses

Before assets go into a game that is sold. `list_models` returns `commercial_ok`. This is not legal advice; the license
text is authoritative.

**Parts with their own license (since 1.8.3):** a model also loads parts from other makers (text encoder, VAE,
LoRA). `list_models` names those whose license differs, or that are not commercial everywhere, as `license_parts`;
`list_models(detailed=True)` lists every part with `license`, `commercial` (true, false or "region"), a link and a
note. For commercial work each of them counts: the text encoder of LTX-2.3 (Gemma 3) and of Stable Audio 3 (T5Gemma)
fall under the Gemma Terms of Use (commercial use allowed, Google's Prohibited Use Policy has to be passed on);
Kandinsky's video VAE is Tencent's (not in the EU, the UK and South Korea) and the Kandinsky 6 sound VAE is MMAudio's
(CC BY-NC 4.0, non-commercial). LTX-2.5's text encoder is Gemma 4 (Apache-2.0), and every part of Wan 2.2 is
Apache-2.0.

- **FLUX Kommunity License** (FLUX 3 Image Klein): commercially only below US$5 million annual revenue including
  affiliated companies; a content filter **or** a review of every image before publishing; AI labeling where the law
  requires it; BFL can terminate by notice; the images must not train another image model. No EU exclusion.
- **Krea 2 Community License:** commercially only below US$1 million revenue, a filter or a review of every image, AI
  labeling where required, Krea can terminate with 30 days' notice.
- **Stability Community License** (Stable Audio Open, Stable Audio 3): commercially up to US$1 million revenue.
- **LTX-2.x Community License** (LTX-2.5; for LTX-2.3 the LTX-2 Community License with the same points): free below US$10 million annual revenue, affiliated companies included; label what you publish as AI-generated.
  LoRAs and fine-tunes may only be passed on under the same license, commercially the clips must not train another
  model, and nobody may be imitated without their consent. Read on 25 December 2026, version of 11 November 2026
  ([text](https://github.com/Lightricks/LTX-2/blob/main/LICENSE-2_x)).
- **MiniMax H3:** not allowed in the EU, UK, South Korea and USA without a separate license, private use and the results included.
- **MAGI Model Community License** (MAGI-2): non-commercial only, the model and its results; anything commercial needs a written license
  from Sand.ai. Real people only with their consent, no pornographic content, the results must not train other AI models.
- **Hunyuan3D:** not licensed in the EU, UK and South Korea; use TripoSG (MIT).
- Unproblematic: Qwen-Image-2512, MOSS-Image, SDXL, FLUX schnell, Wan, Chroma, TripoSG, TRELLIS.2, SeedVR2, SoulX-Singer.

Without the FLUX or Krea conditions, use Qwen-Image-2512 (Apache-2.0). `list_models` also returns `content`
(`uncensored`, `partial`, `censored`, null) with its source; NVAI-open itself filters nothing. When in doubt, point the
user to the license instead of generating silently.

## Reading errors correctly

The `error` of a failed job says in its first paragraph what happened and what helps; after a blank line comes the
program's own message, for a bug report. Tell the user the first paragraph.

- **422** → a value does not fit (unknown choice, wrong type, a time over 24 h) or a file it needs is gone; the sentence
  names the field or the file. Nothing was queued: correct the call.
- **404** → unknown project, scene, asset or job. **409** → not now: the job cannot be resumed (still running, or its
  input file is gone), the asset is in use, or another program uses the graphics card (`gpu_busy`).
- **3D does not start** → `health().mesh_workers.<name>.hint` says what is missing.
- **`clip input is invalid: None`** → the checkpoint has no text encoder; the model is missing files (`list_models`
  shows which). Don't tinker with the prompt.
- **`No <kind> model installed`** → `list_models(kind=...)`, then suggest a download.
- **`… is an image-to-video model: please provide a start image`** → pass `image_asset_id` or choose a text-to-video
  model.
- **Timeout while starting the backend** → `GET /api/backend/log` (or `?worker=triposg`) shows the real reason.
- **Job stays `queued`** → another GPU job is running. Downloads don't block. Since 1.9.2 short jobs (images, photo
  restoring, sound, voice, prompt expansion, 3D, character sheets) move ahead of queued videos and training; the running
  job is never interrupted, and within each group the order of arrival holds.
- **`No access to … the repo is gated`** → the license is not accepted yet, or with another account than the token's.
  Retrying does not help: point the user to [HUGGINGFACE.md](HUGGINGFACE.md).

## Getting assets into the game

```
copy_asset(asset_id, "C:/path/to/UnityProject/Assets/Generated/")
```

Unity imports it on its own; for meshes `Unity_ImportExternalModel` with the path from `image_to_3d` is more direct. A
sensible place: `Assets/Generated/Textures|Audio|Video|Meshes/`. Don't mix generated assets into existing folders
without asking.
