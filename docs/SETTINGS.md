# Best settings by task

What worked best for each job, measured on an RTX 5060 Ti with 16 GB (Windows). NVAI-open preselects
most of this by itself (`features.recommended`); this page says why, and what to change when the default does not fit.
Times on your card: the green button in the app, or `estimate` over MCP. Deutsch: [de/EINSTELLUNGEN.md](de/EINSTELLUNGEN.md).
Details and test series: [MODELS.md](MODELS.md), the Studio: [STUDIO.md](STUDIO.md), for agents:
[CLAUDE_CODE.md](CLAUDE_CODE.md#recommended-settings-at-a-glance).

## Images

| Goal | Model and settings | Measured |
|---|---|---|
| Final asset, text in the picture | `qwen-image-2512-nvfp4`, 50 steps, cfg 4; whole English sentences, text in quotation marks with position and kind | lettering letter-perfect; 1024² in about 100 s, the native 1328² in about 200 s with finer detail |
| Many drafts first | Jeveration (eight drafts at 512² in about 2.5 s), then "⇧ Finish" on the best one | layout and light stay, the lettering comes with the finish (about 22 s) |
| Edit a picture, keep a character, combine references | `flux3-klein-nvfp4` with reference images; say what changes and what stays | 13–30 s; for exact counts, construction or gaze switch off "Expand the prompt" (a second fishing line in 4 of 6 images with it, 0 of 2 without) |
| Fill an area with a mask (FLUX 3) | describe only what belongs in the masked area (material, shape, what lies behind it); keep the mask tight | a prompt for the whole picture came back as the whole scene in miniature inside the area (2 of 2), the area alone was clean (2 of 2) |
| Photographic look, natural hands and faces | `krea2-turbo-nvfp4`, name the framing ("medium shot from the waist up, his whole head inside the frame") | about 20 s; without the framing the head was cut off in 3 of 3 images |
| Poster or sign, free to sell | `moss-image-sft-int8` (Apache-2.0), 50 steps; describe the finished picture | letter-perfect in every test, about 51 s |
| People | portrait size for a standing figure (832 × 1216), `hires` with Qwen, a larger size with FLUX 3; origin as region plus features | in a square, figures lose their feet more often |
| Faster images on NVIDIA | the switch "INT8 attention for images" in the menu of the memory display | Qwen 50 steps 73.5 instead of 88.7 s, FLUX 3 −15 %, Krea 2 −7 %; the same seed gives a different picture, so it is off by default |
| Old photo | "Restore" with automatic repair, two variants, known colours as notes | the automatic choice was right on 20 of 21 test photos; colour hints cut the colour error by 40 % |

## Video

| Goal | Model and settings | Measured |
|---|---|---|
| Best quality | LTX-2.5 at 1920 × 1088 with "Best quality (DFR)" on cards with 10 GB or more; NVFP4 on RTX 50, W4A8 on RTX 30/40 with up to 16 GB, INT8 on RTX 20, 24 GB cards and Radeons | 5 s in about 240 s, 8 s in about 520 s on 16 GB; faces and fabric sharp over the whole clip |
| Faster 1080p | LTX-2.5 standard at 1920 × 1088 (INT8 attention is preselected on NVIDIA) | 5 s in about 160 s |
| LTX-2.5 on a GeForce card with 8 or 12 GB | leave the preselection (since 1.10.0): from 10 GB 1920 × 1088 with DFR, below that 1920 × 1088 in the standard quality, below 7.5 GB 1280 × 704 | 5 s with 12 GB of the RTX 5060 Ti's memory: DFR at 1080p in 263 s; with 8 GB 1080p standard in 193 s |
| Full speed on 16 GB | no browser tabs that play or show many videos during the render | the same clip took 164 s with the card free, 328 s while the browser held 3–5 GB |
| Draft | "Draft first", then "⇧ Final" (since 1.10.0): the draft is the first stage of the finished clip, so motion, camera and sound stay exactly the same and only the sharp picture is added; in the Studio the project setting "Draft" does it for all scenes | 5 s at 1080p with DFR: draft in about 85 s, "⇧ Final" in about 230 s more; in the standard quality 60 and 145 s; MiniMax H3 "Best picture" 5:00 and 2:40 min. Faces and fine detail only become sharp in the final |
| Decode faster | "Fast decoding" (convolutional VAE) under the video extras | 5 s at 1080p decoded in 33 instead of 77 s, at 720p a whole job 74 instead of 87 s; a little more contrast and colour, no seams |
| Prompt | one paragraph of 4–8 sentences in the present tense: shot, place and light, action, people, camera, sound; name loud sound sources and what moves in the background | sounds described as soft came out at −41 to −52 LUFS (NVAI-open raises such tracks to −23 LUFS); an unnamed background stood still |
| A video with many moving things (vehicles, dust, background) | start image compression 33 (default since 1.9.2, Advanced settings) | with 33 instead of 18 the picture moved 1.3–2.7 times as much, the background up to 3.5 times, faces equally stable; on five singing close-ups 18 gave no sharper eyes (median 0.97×), only a third less motion |
| Start images from several references (FLUX 3) | references at 0.5 MP (preset since 1.9.2) | 49 instead of 86 s at 1920 × 1088 with three references, practically the same picture |
| Start images where direction and construction must be right (MiniMax H3-Image; separate license in the EU, UK, South Korea and USA) | `minimax-h3-image-nvfp4`, the cards as `<Picture 1>`, `<Picture 2>` …, 1920 × 1088 or 2880 × 1632 | direction and construction right in 8 of 8 pictures, FLUX 3 in 1 of 4; two pictures in 149–165 s against 116–119 s; stronger colors and contrast |
| Replace a person with a card's character (MiniMax H3-Image) | the Character Swap LoRA at strength 1.0, the picture as `<Picture 1>`, the character as `<Picture 2>`, about 1 MP | face and costume from the card, pose, light and camera angle stayed (two pictures in about 90 s) |
| A clip that moves from its first frame | lead-in of 1.4 s: the Studio generates it and starts the clip after it (since 1.9.2, project setting), elsewhere generate that much longer and start after it; write the action as already going ("is singing", not "starts to") | after the start image LTX-2.5 stood still for 0.6–1.2 s; with a 1.4 s lead-in 10 of 10 clips moved from the cut on (at most 0.08 s still); the take check reports a still start |
| Keep a face | a start image (FLUX 3 from a sharp frontal photo), the face at 250 px or more; with a still camera also an end image or a loop | face similarity 0.80–1.0 with start = end image, 0.29–0.44 with the start image only |
| Somebody walks into the scene | start image without the person, end image with them, 73 frames (3 s), then the scene that starts with that end image ([step by step](tutorials/scenes.md#6-let-him-walk-in)) | right face, the clip ends exactly on the end image; with 97 frames everybody stood still from the middle on |
| A real person filmed in front of green, the likeness exact | Generate → Green screen (since 1.9.3), "Key the whole video": the real performance on a generated background, the sound as recorded; a start image of it plus the recording as LTX-2.5's sound gives lips that follow the line but a face drawn anew | about 1 s per frame at 1080p on the processor; edges of curly hair partly transparent, grey hair free of green, interior colours unchanged ([Green screen](GREENSCREEN.md)) |
| Small faces | closer framing, eyes about 70 px apart or more at 1080 rows when the person sings or moves the head, never under 40 px (NVAI measures every image); in a video the final size with the same seed or "☺ Recompute face" | at 34 px a face fell apart as soon as the head moved (2 of 2), from 72 px it held in 9 of 9 singing clips; at 105 px a face lost its pupils once, recomputed in the video they were clean in every frame; stills under 30 px sat crooked when recomputed, so make them again closer |
| Other clothes or objects in a finished clip | "⇄ Swap in the video" → "Change the look", one English sentence about the change | harbour clip: yellow raincoat instead of a sweater, same head turn, step and pan, sound kept; 3 s at 1280 × 704 in 177 s |
| Mushy teeth in a speaking clip | "☺ Recompute face with sound" (automatic: only the mouth from 150 px) | captain at 377 px: clean teeth, eyes and skin unchanged; the whole face recomputed looked soft; 5 s in about 2 min |
| Two clips without a seam | a chain (Studio: chain marker; Generate: continue a clip) | the last 25 frames carry the motion over |
| Bodies in fast motion | Wan 2.2 A14B (Lightning and INT8 preselected, 720p) | 5 s in about 290 s, the body stayed anatomically right where LTX-2.5 smeared it |
| Melted print on a product | "🏷 Restore print" with a sharp picture of the same product side | about 1 min per 5 s at 720p on the processor |
| Memory headroom (set up to 1.9.16) | switch it off in the menu of the memory display; since 1.10.0 LTX-2.5 no longer needs it | DFR 1080p 5 s in 262 s without, 271 s with it; Qwen-Image-2512 9 % slower with it |
| Length of a scene with a start image at 1080p on a 16 GB card | up to about 7 s with DFR: the Studio renders the 1.4 s lead-in on top, and 16 GB hold about 8.5 s in one go | 8 s in 522 s; 10 s did not fit and crawled |
| Music video on an AMD Radeon (ROCm) | project 1280 × 720 in Standard quality, no DFR (the assistant picks both) | LTX-2.5 5 s at 1280 × 704 in 409 s on an RX 9060 XT, 1080p crashed once |
| MiniMax H3 (separate license in the EU, UK, South Korea and USA) | best picture: a start image plus “Best picture” (since 1.9.15: two passes, the second with NVIDIA's refiner; preselected with its two extra files, 4.5 GB), 5.2 s, then “Finalize” for the clip you keep ([MINIMAX_QUALITY.md](MINIMAX_QUALITY.md#best-picture-start-image-and-two-passes)); otherwise and as a draft 1344 × 768 (what H3 is built for), 20 steps, no turbo LoRA; on NVIDIA RTX 30/40/50 compute engine tela (Auto, since 1.9.11) with Spark and LiteCa, on RTX 50 with tela's NVFP4 version (Models → Your hardware, "Download NVFP4"), on RTX 30/40 with 32 GB of system memory or less with its INT4 version ("Download INT4", unmeasured), otherwise ComfyUI with sol-attn and INT8 attention; the prompt decides most: first the start image as it is, then the action with its pace, the camera last, 200 to 350 words ([how to write it](MINIMAX_QUALITY.md#writing-the-prompt); "Expand prompt" does it from an idea), in MiniMax's own format (since 1.9.14 converted automatically, `minimax_format`); calm shots with faces of about 200 px and up (LTX-2.5 for lively ones); describe the pace of every movement | 5.2 s: best picture at 1920 × 1056 395 s, finalize about 260 s more; at 1344 × 768 tela NVFP4 266 s, tela INT8 306 s, ComfyUI 532 s; 2.3 s at 1920 × 1088: tela NVFP4 208 s, tela INT8 254 s, ComfyUI 415 s; the format gave +14 to +32 % face sharpness at no extra time ([MINIMAX_QUALITY.md](MINIMAX_QUALITY.md)); the turbo LoRA (8 steps) is not recommended: at 1080p it lost side action and much of the sound |
| Before any long run | the GPU free: close games and browser tabs playing video; NVAI-open asks before long video and Studio runs when another program computes on the card (since 1.9.11) | a browser tab playing video was enough to halve the speed of LTX-2.5 (328 s instead of 164 s with the card free) |
| Character sheets for a video | Generate → Character sheets (since 1.9.0): one card per character, vehicle or prop; main image first (two to choose from), then each view on its own with it as the reference; every feature in the English description | all views in one picture gave heads of 90–140 px with broken eyes; one by one the faces and the vehicle design held; small faces are recomputed from the close-up automatically |
| A person from a photo as a drawn or 3D animated character | Studio → Project → Look: choose the style once (since 1.9.16); then a character card with the photo, "Describe from the photo" (names the outfit down to the shoes), main image, views; leave the style out of the prompts; no picture of another person as a style reference | FLUX 3 Image Klein, about 30 s per picture; both test children stayed recognizable in all views and in a scene together; a style picture as a reference brought its own person in 3 of 3 |
| Camera and motion from a grey blocking (MiniMax H3) | Generate → Blocking (sets it up), `minimax-h3-ref2va-int8`, path "Layout/Blocking": the blocking as `<Video 1>`, one character sheet per person, each person bound to a mannequin color, "exactly two people" | 8 s at 1344 × 768 in 31 min in ComfyUI (tela not measured with a blocking yet); 1920 × 1088 only for about 3 s (15.1 GB of 16 GB); do not upscale (on a fast-moving clip RelayVSR rounded edges and invented content). In the test the camera path, the couple walking away and the folded city followed the blocking, and the couple matched their character sheets (seen from behind). |
| Kandinsky 6 Pro (NVIDIA; sound non-commercial) | when LTX-2.5 misses the action; a start image in the video format | 5 s at 864 × 480 in about 9 min with the preselected INT8 attention |

## Sound

| Goal | Model and settings | Measured |
|---|---|---|
| Sound effect | Stable Audio Open; describe the sound itself ("heavy metal sword clash, single impact, bright metallic ring"), 3–8 s | about 12 s for 6 s |
| Music | Stable Audio 3 Medium; one sentence with genre, instruments, mood, then "BPM: 100."; 30–120 s; no vocals | 60 s in about 9–12 s |
| Narrator voice over many lines | Qwen3-TTS: describe the voice in one sentence, keep the best line and use it as the reference for the rest | lines taken over stayed at 0.99 similarity |
| A real person's voice (also Turkish and 18 more languages) | Chatterbox: a recording of the person (8–10 s of speech, a video works) plus the language; expression calm, or tense for loud lines; three takes, listen to the first two | 0.90–0.96 similarity to the real speaker (Qwen3-TTS 0.47–0.95); wrong words moved to the back |
| A real person speaking in a video | LTX-2.5: a real frame of the person as start image and a second one as end image (medium shot, eyes at least 70 px apart at the video size), the chosen voice line as the sound (`audio_asset_id`); never write "subtitles" or "no music" into the prompt | face similarity 0.77 on average and 0.84 at the end instead of 0.34 for a full-body shot; "No cuts, music, or subtitles." got misspelled subtitles burned in |
| A photo that speaks | Speech tab: a photo under "Photo that speaks", one face from the front with the mouth closed; "Exact" for the final, "Fast" for trying | 7.8 s of speech in 42 s (exact) or 17 s (fast); trained on English and Nepali; with German, check the lips |

## Studio

| Goal | Setting | Measured |
|---|---|---|
| Music under narration | project setting "Music lower under speech (ducking)", on in new projects | the music drops by 10 dB under every line on the "Voice" track, with a short lead and a soft return |
| Clear eyes in singing close-ups | no shaking or bouncing in the prompt, the camera fixed to the vehicle, the gaze named ("His eyes stay wide open and he looks straight into the camera.") | same seed and start image: 7 of 7 close-ups with open, sharp eyes (up to 2.5×); the background moved 20–40 % less only where the shaking was the motion |
| Music video to your own song | the assistant's first path, or: song on A1, "♪ To the song" per scene (lip sync for whoever sings, backing only for band and action), after conforming "Align all clips to the song" ([MUSIC_VIDEO.md](MUSIC_VIDEO.md)) | LTX-2.5 rebuilt the given song in its sound (match about 0.99); clips were up to 0.9 s off before aligning; with the full song every visible mouth sings along |
| Music video with sound effects | project setting "Keep effects under the music" (since 1.9.2) | the sound of the videos and the effects stay at least 6 dB under the music, only louder parts are lowered |
| Best export quality | keep the lossless copy on (default), YouTube 1080p at 24 Mbit/s | the export from the lossless copy 42.3 instead of 37.7 dB from the MP4 |
| Which encoder ran | shown after the export (NVIDIA, AMD, Intel Quick Sync or software) | NVENC, AMF and Quick Sync are tried in this order, the processor last |
| A long film from a story | the assistant's path "A long video from a scenario": at most four continuations, then a cut with a new start image | the cut with a new start image stops faces and colours from drifting |

## Hardware

| Card | What NVAI-open does | Note |
|---|---|---|
| RTX 50 | NVFP4 versions, INT8 attention for video | the reference card for all times here |
| RTX 20, 30, 40 | INT8 versions, INT8 attention for video; LTX-2.5 on RTX 30/40 up to 16 GB as W4A8 (since 1.8.0) | NVFP4 would be unpacked layer by layer, much slower; W4A8 fits into 16 GB and computed as fast as NVFP4 on an RTX 50 |
| Radeon RX 6600 to 9000 (ROCm, experimental) | images as INT8, on RDNA 4 with 16 GB as FP8 or bf16; LTX-2.5 INT8 preselected at 1280 × 704; Generate warns above that size; INT8 attention for video as a switch on RDNA 3 and 4 | a 1080p run ended in a Windows crash on an RX 9060 XT (the PC was overclocked then and has run stably since without it; 1080p not retested); [CARDS.md](CARDS.md) |
| Older Radeons, Intel Arc, GeForce GTX 900 and 1000 (Vulkan) | GGUF models through stable-diffusion.cpp, FLUX 3 Klein recommended from 15 GB; leave "Graphics memory for Vulkan" on automatic (since 1.9.15); Intel: driver 32.0.101.8974 or newer | with the worked-out limit 2 s of LTX-2.5 took 59 instead of 86 s; [CARDS.md](CARDS.md#graphics-memory-through-vulkan) |
| GeForce GTX 16 | images and videos with the GGUF models through Vulkan, sound and speech with CUDA (since 1.9.16) | recreated, not tried on a real card yet |
| Any card, agents | `estimate(kind, params)` before a long job; `health().hardware` says how reliable times are on this card | on the reference card the estimates met the measured times within a few percent |
