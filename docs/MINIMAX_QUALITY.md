# MiniMax H3: picture quality on 16 GB

Which settings give MiniMax H3 the sharpest pictures and clean faces on a graphics card with 16 GB, and what do they
cost in time? Measured with NVAI-open on an RTX 5060 Ti, through tela and through ComfyUI, with short clips of 2.3 s
so that many variants run in little time. Each stage changes one setting after another and keeps everything else the
same. Long clips are covered in [MINIMAX_LONG_CLIPS.md](MINIMAX_LONG_CLIPS.md).

> **License:** In the EU, the UK, South Korea and the USA, MiniMax H3 may only be used with a license of your own from
> MiniMax, privately too and for the results. Details in [MODELS.md](MODELS.md). All pictures on this page: source
> MiniMax H3.

For agents there is an overview “what is good for what” below; over MCP, `guide("minimax")` returns it.

## Best picture: start image and two passes

The clearest faces and textures came from a **sharp start image** combined with **two passes**: the first makes the shot
at 1280 × 704, the second redraws the enlarged result at 1920 × 1056 with NVIDIA's refiner LoRA for MiniMax H3. Without a
start image the model has to invent the face, and none of the other settings on this page changed the picture visibly.

**In NVAI-open** (since 1.9.15) this is the preselection of MiniMax H3 FL2VA on an NVIDIA RTX 30, 40 or 50 with 40 GB of
system RAM or more, once its two extra files are there (4.5 GB; the download button is next to the model). Up to 1.12.4 tela
computes it, later versions use **[ComfyUI 0.50](MINIMAX_LONG_CLIPS.md#comfyui-050-against-046)** on an RTX 50, the recommended
way now: the same picture quality, 5.2 s in 6:26 min and up to 10.1 s in one piece.

| Step | Where |
|---|---|
| **Best picture**, two passes | Generate: Quality → Best picture · Studio: the switch on the scene, or “Best quality” for the whole project · MCP and REST: `quality="refine"` |
| **Draft**, only the first pass (since 1.10.0) | Generate: “Draft first” · Studio: quality “Draft” · MCP and REST: `draft=true` with `quality="refine"`. Shown at 1920 × 1056 after about 4:30 min in ComfyUI 0.50 (tela 5:00 min): motion, lips and sound are final, the picture is soft |
| **⇧ Final** from the draft | “⇧ Final” under the draft · MCP `finalize_video` · `POST /api/video/finalize`. Adds the second pass in about 3:15 min in ComfyUI 0.50 (tela 2:40 min): exactly this clip, sharp. Works with drafts from either program |
| **One pass** at 1344 × 768 | Quality → One pass · `width=1344, height=768`; without the two extra files; with tela also for single clips up to 13.7 s |
| **Finalize**, for the clip you keep | “Finalize” under the clip, in the History and on the Studio scene · MCP `finalize_video` · `POST /api/video/finalize` |

| Second pass at 1920 × 1056 | Time for 5.2 s | Picture |
|---|---|---|
| **Refiner, gentle (recommended):** LoRA at 0.8, start 0.6, 2 steps | **6:26 min** in ComfyUI 0.50, 6:35 min with tela (4:14 + 2:21) | beard, pores, teeth and fabric finer than with the turbo LoRA, pink and greenish patches on beard and clothing gone; lips and blinks as in the first pass |
| The same with 3 steps | 7:58 min | no visible difference |
| **Refiner as released:** LoRA at 1.0, start 0.91, 3 steps | 8:02 min | the sharpest, but it redraws the face: a singing mouth stays half closed and a blink disappears; for shots in which nobody speaks or sings |
| **Finalize:** as released, with mouth and eyes from the gentle version | about 4:20 min on top of a finished clip, 4:45 min in ComfyUI 0.50 | skin, hair, fabric and background as released; lips and blinks are back, mouth, beard and eyes only as sharp as in the gentle version |
| Turbo LoRA at 1.0, start 0.84, 4 steps | 8:39 min | finer than one step, not sharper than the gentle refiner |
| Turbo LoRA at 1.0, `--steps 4 --denoise 0.3` (one step, see below) | 6:24 min | softer |
| For comparison: LTX-2.5 DFR at 1920 × 1088, same start image | 6:45 min (about 4:00 min since 1.10.0) | more movement and expression; the mouth distorts in places while singing |
| For comparison: MiniMax H3 at 1920 × 1088 in one pass, no start image | 12:32 min | no better face |

RTX 5060 Ti, 124 frames, from the start to the finished file including loading, with tela unless noted. The first three full times and the one with
4 steps are the mean of two shots, a calm close-up and a person singing; the others are the close-up alone.

![The same face at the same moment: one pass at 1344 × 768 and the best picture at 1920 × 1056](images/minimax-best-picture.jpg)

- **Start image:** a still with a large face (Krea 2 Turbo at 1920 × 1088, about 40 s). The prompt in MiniMax's format
  begins with the fixed line for a start image: `For the target video, at 0.00 seconds into the target video,
  <Picture 1> (from [Shot 1]) is fully referenced.`
- **Length:** 5.2 s (124 frames) or more, in ComfyUI 0.50 measured up to 10.1 s in one piece (13:39 min). MiniMax H3 was trained on 124 to 362 frames; the 2.3 s clips further down
  are shorter than that.
- **“Denoise” means something else in tela than in ComfyUI.** tela cuts the schedule off at that value: with `--steps 4`
  and shift 12 the steps start at 1.0, 0.973, 0.923 and 0.8, so `--denoise 0.3` leaves a single step. ComfyUI's
  “denoise 0.30” with 4 steps means the last 4 of 13 steps and starts at 0.842. In tela that is
  `--denoise 0.842105 --knots 1.0,0.782609,0.685714,0.5,0.0`; `--knots` sets the levels directly.
- **`--spark-warmup 0`** lets the first step use sparse attention as well: 45 instead of 88 s for that step.
- **How Finalize keeps the lips:** both versions come from the same first pass and nearly coincide. For every frame the
  gentle one is aligned to the face of the released one, finely only on the skin next to mouth and eyes, then the mouth
  with the chin and both eyes are blended in with a Laplacian pyramid (about 26 s on the CPU). Mouth and eyes drift by 0.1
  to 0.3 % of the distance between the eyes on average.
- **What stays on disk:** the enlarged latent of the first pass (28 MB for 5.2 s) next to the clip, so that Finalize works
  later. It goes when the clip is deleted.
- **Sound:** the first pass makes it, the second keeps it bit for bit (`--audio forced`).
- **Without a start image no visible gain** from two passes alone, more steps in the second pass, a fine-tuned
  checkpoint (Singularity v1.3: harder light), the turbo LoRA (only faster) or a self-refining sampler (softer, paler).
- **Peak load:** 15.3 GB of graphics memory including the desktop, 32 GB of system RAM, 343 GB over PCIe with tela. ComfyUI
  0.50 took 37 GB of system RAM for 5.2 s and 44 GB for 10.1 s.
- **Files:** the latent upscaler `minimax_h3_latent_upscaler_3d_conv_v1_bf16` (LBH-123-AI, Apache-2.0) in
  `latent_upscale_models/`; the refiner `open_h3_regenerate_2k_r256pp_bf16` (3.8 GB) in `loras/`, a
  [smaller version](https://huggingface.co/sandpies/ComfyUI-H3-Video-Upsampler) of NVIDIA's
  [Open-H3-Regenerate-2K](https://huggingface.co/Efficient-Large-Model/Open-H3-Regenerate-2K).
- **License of the refiner:** MiniMax H3 Community License. NVIDIA merged two more LoRAs into it (LightX2V Turbo and LMS
  Sharp) that follow licenses of their own; check them before commercial use.
- **Limits:** measured up to 5.2 s with tela and 10.1 s in ComfyUI 0.50, at 16:9 and with INT8 in both passes. Portrait (1056 × 1920) works,
  Finalize included, but was only tried with a 2.3 s clip. Other formats keep about 2 megapixels in their own aspect ratio,
  unmeasured. With less than 40 GB of system RAM one pass stays preselected.

<details>
<summary>The same with tela 0.5.26 on the command line</summary>

```bash
# Pass 1: start image, 1280 × 704, 20 steps, latents lifted ×1.5, saved without decoding
tela render --checkpoint minimax_h3_fl2va_pruned_int8_convrot.safetensors --quant dit=int8 --cfg 1.0 --shift 12/3 \
  --spark on --step-cache liteca --sampler res_multistep --steps 20 --seed 42 --prompt @prompt.txt \
  --first-frame start.png --size 1280x704 --frames 124 --audio sound.wav \
  --latent-upscaler minimax_h3_latent_upscaler_3d_conv_v1_bf16.safetensors:size=1920x1056 --decode=off -o pass1.safetensors
# Pass 2: 1920 × 1056, NVIDIA's refiner, gentle: start 0.6, 2 steps, LoRA at 0.8
tela render --checkpoint minimax_h3_fl2va_pruned_int8_convrot.safetensors --quant dit=int8 --cfg 1.0 --shift 12/3 \
  --spark on --spark-warmup 0 --sampler euler --denoise 0.6 --knots 1.0,0.4,0.0 --seed 42 --prompt @prompt.txt \
  --lora open_h3_regenerate_2k_r256pp_bf16.safetensors:0.8:fold \
  --first-frame start.png --canvas pass1.safetensors --audio sound.wav -o clip.mp4
# As released: LoRA at 1.0, no --spark-warmup,
#   --denoise 0.909375 --knots 1.0,0.857143,0.666667,0.0
```

</details>

## Writing the prompt

The prompt decides more than any other setting here. MiniMax calls its own preparation critical to the quality and does
not release it; it publishes a [guide](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/docs/VIDEO_PROMPT_WRITING_GUIDE_base_en.md)
instead. The published examples describe the picture in detail before anything moves. A short prompt that NVAI-open only
sorts into the three fields has the right form but not that detail.

**Order inside `integrated_multimodal_description`**, 200 to 350 words for 5 s:

1. **The start image as it is:** visual style, shot size, where the camera stands, every person (age, hair, clothing,
   pose, gaze, position), the important objects (material, colour, left or right, foreground or background), how many
   there are, the place, the light and its direction.
2. **What happens, in time order:** one verb, a direction and a pace per sentence, from the first movement to the last
   moment; also what moves in the background.
3. **The camera:** if it stands still or is mounted on a vehicle, the last sentence says so and holds the framing. If it
   moves, MiniMax writes the movement into the action, by type and, if needed, amplitude and speed (`The camera pushes in
   with small amplitude at slow speed as she lifts her gaze from the letter.`).

| Rule | What happened otherwise |
|---|---|
| Name only what the start image shows completely; numbers and directions as in the image | the prompt named a person on a truck that the image showed cut off and without that person: the camera pulled back although the prompt mounted it on the car, and MiniMax invented the person and changed parts of the car |
| In a calm shot hold the framing: `the driver stays the same size in the same place for the whole shot` | in 7 of 7 clips the face was as tall at the end as at the start (91 to 106 %); in the clip above, which only said `stays in the same place` and also named the person outside the picture, it shrank to 47 % |
| In a lively shot describe the acting (head, brows, mouth, shoulders, from the first frame on) and let the camera shake; MiniMax's guide has `Shake Slightly` and `Shake Strongly` for it | six shots whose prompts held the framing and hardly described the acting moved far less than LTX-2.5 from the same start images: head 32 %, body 21 %, face 47 % (median). tela's accelerators did not dampen the movement. Whether a livelier prompt closes the gap is not measured |
| Explosions `burst` and `turn into black smoke` | `orange fireballs rise far away` gave a red smear hanging in the air; with the same start image `two explosions burst out of focus` ignited, grew and turned into smoke |
| Write out every word that is spoken or sung, in quotation marks | `she talks to the camera` without words gives unintelligible speech according to tela's documentation. MiniMax lists 11 languages as stable: Arabic, Chinese, English, French, German, Italian, Japanese, Korean, Portuguese, Russian and Spanish; others work to varying degrees |
| Negate nothing | the weights run at CFG 1 without a negative prompt, whatever is named tends to appear |
| Give every movement a pace | MiniMax tends to slow motion |
| At most two to three spoken words per second, so 10 to 15 words in 5 s | tela's documentation gives this limit; not measured here |

Measured with clips of 5.2 s at 1920 × 1056, one start image each.

```text
For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced.

integrated_multimodal_description: [Shot 1] Live-action, cinematic, photorealistic with natural lighting. A medium
close-up from the front frames an old fisherman in his seventies with a short white beard, deep wrinkles and a navy
wool cap. He wears a yellow oilskin jacket over a grey sweater and sits on an upturned crate in the centre of the frame,
a green net across his knees, his eyes on the camera. Behind him on the left the white hull of one moored boat, on the
right a stack of three orange buoys, both out of focus. Low morning sun comes from the right and draws a warm edge along
his cheek. He pulls the net tight with both hands and ties a quick knot. His gaze drops to the knot, then rises to the
camera again, and one corner of his mouth lifts. Steam drifts to the left from a tin cup beside him, the boat rocks
gently at natural speed and small waves glitter behind it. The camera holds a static shot, so he stays the same size in
the same place for the whole shot.

overall_soundscape: Water laps against the hull, rope creaks, the net rustles in his hands and gulls call in the distance.

non_diegetic_music: N/A
```

**“Expand prompt” does this for you** (5 to 18 s in the test): it reads the start image, for a transition also the end
image, and writes the three fields. Words in quotation marks stay verbatim in their language, dialogue and music that the
idea does not name are left out. It uses Qwen3.5-9B (Apache-2.0, 7.3 GB, comes with MOSS-Image or as the optional file
“Prompt preparation” of MiniMax H3); without it the FLUX 3 upsampler steps in, which keeps the form less reliably. Over
MCP: `expand_prompt(prompt, target="minimax", reference_asset_ids=[start image])`. An agent that writes well does better by
writing the prompt itself after this section, because it knows what the scene is about.

## In short

<!-- kurz -->
- **MiniMax's prompt format helps at no extra time.** The same content in three fields, speakers as `(S1)`, spoken
  words in `<d>[English] …</d>`, instead of plain prose: face sharpness at 768p 46 → 60 (S0 → S1), at
  1080p 43 → 49 (T0 → T1), and the picture gains contrast; render time stays the same.
  **Since 1.9.14 NVAI-open converts plain prose itself** (switch `minimax_format`, on by default): S6 is S0 after the
  conversion, face sharpness 58 instead of 46, also at no extra time.
- **Calm close-ups are clean at 1080p with every version tested:** faces 220 to 260 px wide, skin, wrinkles and eyes
  with detail at 100 %. Misshapen and soft faces in earlier clips came from small faces and fast motion
  ([long clips](MINIMAX_LONG_CLIPS.md), A during the fast turn).
- **No clear gain** (one change each): INT8 instead of NVFP4 (+16 % time at 768p,
  +22 % at 1080p; face sharpness mixed: at 768p 60 → 49, at 1080p 49 → 60), no Spark and LiteCa with SwiGLU quant off
  (+99 %), euler 32 steps with shift 6/3 (+209 %, softer
  background), CFG 4.5 (no effect, the weights are CFG-distilled).
- **fp16 VAE:** With identical latents (T2, T3) the INT8 and FP16 decoders are 44 dB PSNR apart, no visible
  difference; decoding 33 instead of 12 s.
- **ComfyUI 0.46 instead of tela:** same file, same picture level, 6:55 against 4:14 min (C1, T2). ComfyUI 0.50 is as fast as
  tela ([comparison](MINIMAX_LONG_CLIPS.md#tela-and-comfyui-with-the-same-techniques)).
- **Full model (33B parameters) in ComfyUI:** 6:55 min against 6:55 min with the pruned version (C2 against C1); sharpness 30.8 against 28.2, face sharpness 52 against 54: almost the same scene, no visible gain. It moves three times as much over PCIe (979 instead of 329 GB) and needs about 10 GB more system RAM. tela turns the full model into the pruned form on load anyway (AdaLN at rank 8).
- **Recommendation on 16 GB:** a start image and [two passes](#best-picture-start-image-and-two-passes), in ComfyUI 0.50 with
  Spark and the Forecast Cache or in tela with Spark and LiteCa; res_multistep 20, shift 12/3, CFG 1, prompt in the MiniMax
  format. Keep faces large (about 200 px and up), avoid fast motion.
<!-- /kurz -->

## Results at a glance

![Stage 1: render time and sharpness, 2.3 s at 1344 × 768](images/minimax-quality-stage1.png)

![Stage 2: render time and sharpness, 2.3 s at 1920 × 1088](images/minimax-quality-stage2.png)

“Face sharpness” is the Laplacian variance in the face crop, brought to 256 × 256 pixels and therefore comparable
across resolutions. “Overall sharpness” measures the whole frame at its original size: only clips of the same
resolution are comparable, and even there the value depends on the picture (different settings give slightly different
pictures with the same seed, for example a softer background). Both are the median over every sixth frame. Small
differences therefore say little; the face sheets below show what can be seen.

<!-- procontra -->
| Setting | Pro | Con |
|---|---|---|
| **Prompt in the MiniMax format** | sharper faces (768p +32 %, 1080p +14 %), more contrast, no extra time | three fields by hand; NVAI-open converts by itself since 1.9.14 (S6: +26 %) |
| tela NVFP4 (sfumato-ai) | fastest version, 12.8 GB, faces as good | RTX 50 only |
| tela INT8 (Comfy-Org) | full fidelity according to tela, on RTX 30/40/50; sharper faces at 1080p (49 → 60) | +22 % time at 1080p; the other way round at 768p (60 → 49) |
| no Spark and LiteCa | computed without shortcuts | +99 % time, no visible gain |
| euler 32, shift 6/3 | value from tela's table | +209 % time, softer background |
| CFG 4.5 | – | no effect (CFG-distilled) |
| fp16 VAE | – | 5.2 GB, decoding +21 s, no difference |
| full model (33B, ComfyUI) | unpruned AdaLN layers | 34 GB, three times the PCIe traffic, +10 GB system RAM, no visible gain |
| native 1080p instead of 768p | more detail in skin, eyes, background | +127 % time |
| latent upscaler 960 → 1080p (C) | fast: 5:55 min for 5.2 s | about 30 % softer than native (A) |
| ComfyUI 0.46 instead of tela | renders long clips in one pass without window jumps | slower: 6:55 against 4:14 min (C1, T2), 20:07 against 11:12 min (A, F) |
| **ComfyUI 0.50** | as fast as tela, 10.1 s in one piece without window jumps | 37 to 44 GB of system RAM |
<!-- /procontra -->

## Face sheets

Face crops at the same moments (0.2 · 0.8 · 1.4 · 2.0 · 2.3 s), one run per row. A washed-out tile means face
detection found no face there (head turned away) and cropped something else.

**Stage 1 (1344 × 768):**

![Faces stage 1](images/minimax-quality-faces-stage1.jpg)

**Stage 2 (1920 × 1088):**

![Faces stage 2](images/minimax-quality-faces-stage2.jpg)

## The scene

- A woman in her forties sits at a street café on a sunny old-town square, talks on the phone, says one sentence and
  turns her head briefly to the side and back. Medium close-up, calm handheld camera. Text to video without a start
  image, seed 42, 56 frames (2.3 s) at 24 fps, sound generated.
- **Stage 1** at 1344 × 768, the resolution the open weights are made for (short side 768). **Stage 2** at
  1920 × 1088 with the best of stage 1.
- For comparison three earlier 1080p clips of 5.2 s (A, C, F) with a theft scene, prompt as plain prose.

## MiniMax's prompt format

MiniMax writes in the model card that its own prompt preprocessing (H3-Context-IR) is critical to the quality and
recommends writing prompts after its [guide](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/docs/VIDEO_PROMPT_WRITING_GUIDE_base_en.md).
For text to video these are three fields:

```text
integrated_multimodal_description: [Shot 1] Live-action, cinematic, a medium close-up frames ... The woman with a
calm, warm voice (S1) says into the phone: <d>[English] Yes, I'm already here.</d> She then turns her head ...

overall_soundscape: Soft café ambience with distant chatter and clinking cups ...

non_diegetic_music: N/A
```

- Picture, action, camera and speech go into the first field in time order, every shot as `[Shot n]`, from the
  second one with a cut time (`At 00:03.500, the camera cuts to …`).
- Speakers get a fixed ID `(S1)`, spoken words go verbatim into `<d>[English] …</d>`.
- `overall_soundscape` sums up the sounds, `non_diegetic_music` the music only the audience hears (`N/A` without).
- With a start or end image a fixed first line comes before them (see the guide).

Both prompts of the measurement are below to expand.

![Faces: plain prose (S0), MiniMax format by hand (S1), plain prose converted by NVAI-open (S6)](images/minimax-quality-format-faces.jpg)

<sub>Rows: S0 plain prose, S1 the MiniMax format written by hand, S6 the same plain prose converted by NVAI-open. Source: MiniMax H3.</sub>

## Test system

<!-- tabelle:system -->
| | |
|---|---|
| Graphics card | NVIDIA GeForce RTX 5060 Ti, 16311 MiB, 180.00 W |
| PCIe | PCIe 4.0 ×8 |
| Driver | 621.47 (CUDA 13.5) |
| CPU | AMD Ryzen 7 5700X 8-Core Processor, 8 cores / 16 Threads |
| System RAM | 64 GB DDR4-3600 |
| Model drive | Sandisk Optimus GX Pro 850X 2TB (NVMe, PCIe 4.0) |
| Software | NVAI-open 1.9.13, tela 0.5.25, ComfyUI 0.46.0, PyTorch 2.14.1+cu130 |
| Text encoder | qwen3vl_32b_minimax_h3_nvfp4_awq (15.7 GB) |
<!-- /tabelle:system -->

Before every run the graphics memory was emptied and a GPU monitor that shows every process checked per process that nothing else was computing
(allowed: desktop and browsers below 10 % load).

## Times

<!-- tabelle:zeiten -->
| Run | Length (frames), resolution | Engine | DiT | VAE decoder | Accelerators | Sampler | Prompt | Total | of which DiT | Decode | s per video second |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A · ComfyUI, preselection | 5.2 s (124), 1920 × 1088 | ComfyUI 0.46 | INT8, pruned | INT8 | sol-attn + INT8-Attention | res_multistep 20, Shift 12/3 | plain prose | 20:07 min | – | – | 231 |
| C · tela, latent upscaler | 5.2 s (124), 960 × 544 → 1920 × 1088 | tela 0.5.25 | NVFP4 | INT8 | Spark | res_multistep 15 + 5, Shift 12/3 | plain prose | 5:55 min | 5:05 min | 25.8 s | 67 |
| F · tela, preselection | 5.2 s (124), 1920 × 1088 | tela 0.5.25 | NVFP4 | INT8 | Spark + LiteCa | res_multistep 20, Shift 12/3 | plain prose | 11:12 min | 10:25 min | 25.3 s | 127 |
| S0 · preselection, plain prose | 2.3 s (56), 1344 × 768 | tela 0.5.25 | NVFP4 | INT8 | Spark + LiteCa | res_multistep 20, Shift 12/3 | plain prose | 1:32 min | 1:11 min | 6.3 s | 37 |
| S1 · as S0, MiniMax format | 2.3 s (56), 1344 × 768 | tela 0.5.25 | NVFP4 | INT8 | Spark + LiteCa | res_multistep 20, Shift 12/3 | MiniMax format | 1:32 min | 1:11 min | 6.1 s | 37 |
| S2 · + INT8 | 2.3 s (56), 1344 × 768 | tela 0.5.25 | INT8, pruned | INT8 | Spark + LiteCa | res_multistep 20, Shift 12/3 | MiniMax format | 1:46 min | 1:28 min | 6.1 s | 43 |
| S3 · + no accelerators | 2.3 s (56), 1344 × 768 | tela 0.5.25 | INT8, pruned | INT8 | none, SwiGLU quant off | res_multistep 20, Shift 12/3 | MiniMax format | 3:02 min | 2:44 min | 6.1 s | 76 |
| S4 · + euler 32, shift 6/3 | 2.3 s (56), 1344 × 768 | tela 0.5.25 | INT8, pruned | INT8 | none, SwiGLU quant off | euler 32, Shift 6/3 | MiniMax format | 4:42 min | 4:24 min | 6.3 s | 118 |
| S5 · + CFG 4.5 | 2.3 s (56), 1344 × 768 | tela 0.5.25 | INT8, pruned | INT8 | none, SwiGLU quant off | euler 32, Shift 6/3, CFG 4.5 | MiniMax format | 4:48 min | 4:25 min | 6.1 s | 121 |
| S6 · as S0, converted automatically | 2.3 s (56), 1344 × 768 | tela 0.5.25 | NVFP4 | INT8 | Spark + LiteCa | res_multistep 20, Shift 12/3 | plain prose, converted by NVAI-open | 1:32 min | 1:10 min | 6.2 s | 37 |
| T0 · NVFP4, plain prose | 2.3 s (56), 1920 × 1088 | tela 0.5.25 | NVFP4 | INT8 | Spark + LiteCa | res_multistep 20, Shift 12/3 | plain prose | 3:34 min | 3:10 min | 11.5 s | 88 |
| T1 · NVFP4, VAE INT8 | 2.3 s (56), 1920 × 1088 | tela 0.5.25 | NVFP4 | INT8 | Spark + LiteCa | res_multistep 20, Shift 12/3 | MiniMax format | 3:28 min | 3:06 min | 11.1 s | 86 |
| T2 · INT8, VAE INT8 | 2.3 s (56), 1920 × 1088 | tela 0.5.25 | INT8, pruned | INT8 | Spark + LiteCa | res_multistep 20, Shift 12/3 | MiniMax format | 4:14 min | 3:45 min | 11.5 s | 105 |
| T3 · INT8, VAE FP16 | 2.3 s (56), 1920 × 1088 | tela 0.5.25 | INT8, pruned | FP16 | Spark + LiteCa | res_multistep 20, Shift 12/3 | MiniMax format | 4:33 min | 3:44 min | 33.0 s | 113 |
| T4 · NVFP4, VAE FP16 | 2.3 s (56), 1920 × 1088 | tela 0.5.25 | NVFP4 | FP16 | Spark + LiteCa | res_multistep 20, Shift 12/3 | MiniMax format | 3:58 min | 3:10 min | 32.5 s | 97 |
| C1 · ComfyUI, pruned | 2.3 s (56), 1920 × 1088 | ComfyUI 0.46 | INT8, pruned | INT8 | sol-attn + INT8-Attention | res_multistep 20, Shift 12/3 | MiniMax format | 6:55 min | – | – | 178 |
| C2 · ComfyUI, full model | 2.3 s (56), 1920 × 1088 | ComfyUI 0.46 | INT8, full (33B) | INT8 | sol-attn + INT8-Attention | res_multistep 20, Shift 12/3 | MiniMax format | 6:55 min | – | – | 178 |
<!-- /tabelle:zeiten -->

“Total” is the time from the start to the finished video (for A the whole NVAI-open job including the lossless copy,
for tela the `tela render` call, for C1 and C2 the graph in ComfyUI). tela reports DiT and decoding itself.

## Picture quality, measured

<!-- tabelle:qualitaet -->
| Run | Face found | Face width (median) | Eye distance (median) | Face sharpness | Overall sharpness |
|---|---|---|---|---|---|
| A · ComfyUI, preselection | 20/21 | 232 px | 90 px | 57.6 | 70.3 |
| C · tela, latent upscaler | 21/21 | 218 px | 70 px | 40.4 | 47.7 |
| F · tela, preselection | 16/21 | 80 px | 37 px | 3.4 | 49.6 |
| S0 · preselection, plain prose | 7/10 | 200 px | 89 px | 45.6 | 32.9 |
| S1 · as S0, MiniMax format | 9/10 | 210 px | 85 px | 60.0 | 78.8 |
| S2 · + INT8 | 7/10 | 214 px | 83 px | 49.2 | 61.3 |
| S3 · + no accelerators | 8/10 | 208 px | 77 px | 39.1 | 57.8 |
| S4 · + euler 32, shift 6/3 | 8/10 | 209 px | 77 px | 35.1 | 44.5 |
| S5 · + CFG 4.5 | 9/10 | 203 px | 72 px | 30.9 | 41.4 |
| S6 · as S0, converted automatically | 8/10 | 206 px | 90 px | 57.6 | 35.1 |
| T0 · NVFP4, plain prose | 8/10 | 257 px | 104 px | 42.7 | 22.5 |
| T1 · NVFP4, VAE INT8 | 8/10 | 224 px | 94 px | 48.8 | 35.0 |
| T2 · INT8, VAE INT8 | 7/10 | 254 px | 105 px | 59.6 | 31.2 |
| T3 · INT8, VAE FP16 | 7/10 | 252 px | 104 px | 58.2 | 31.2 |
| T4 · NVFP4, VAE FP16 | 8/10 | 224 px | 95 px | 50.9 | 35.1 |
| C1 · ComfyUI, pruned | 10/10 | 240 px | 115 px | 53.7 | 28.2 |
| C2 · ComfyUI, full model | 10/10 | 253 px | 116 px | 51.8 | 30.8 |
| Reference · LTX-2.5 DFR 1080p (other scene) | 0/21 | – px | – px | – | 187.7 |
<!-- /tabelle:qualitaet -->

Faces are measured by YuNet (as in the Studio's check step) in every sixth frame; “found” counts in how many of them a
face was detected (turned away: none). “Face sharpness” is the Laplacian variance in the face crop at 256 × 256 pixels,
“overall sharpness” that of the whole frame at its original size (comparable only at the same resolution).

## Memory and PCIe

<!-- tabelle:hardware -->
| Run | VRAM peak | PCIe to GPU total | System RAM peak | Commit peak | Power mean | Streamed blocks |
|---|---|---|---|---|---|---|
| A · ComfyUI, preselection | 13.29 GB | 547 GB | 37.1 GB | 48.7 GB | 166 W | – |
| C · tela, latent upscaler | 14.91 GB | 98 GB | 25.0 GB | 37.8 GB | 162 W | 18/50 |
| F · tela, preselection | 15.27 GB | 274 GB | 30.4 GB | 51.5 GB | 164 W | 43/50 |
| S0 · preselection, plain prose | 15.25 GB | 107 GB | 24.4 GB | 40.9 GB | 151 W | 11/50 |
| S1 · as S0, MiniMax format | 15.31 GB | 140 GB | 24.5 GB | 38.3 GB | 152 W | 10/50 |
| S2 · + INT8 | 15.04 GB | 305 GB | 24.7 GB | 45.6 GB | 158 W | 23/50 |
| S3 · + no accelerators | 15.41 GB | 242 GB | 21.8 GB | 43.1 GB | 168 W | 18/50 |
| S4 · + euler 32, shift 6/3 | 15.30 GB | 416 GB | 22.9 GB | 44.1 GB | 170 W | 21/50 |
| S5 · + CFG 4.5 | 15.16 GB | 395 GB | 23.7 GB | 42.4 GB | 168 W | 18/50 |
| S6 · as S0, converted automatically | 15.25 GB | 115 GB | 24.6 GB | 39.6 GB | 151 W | 11/50 |
| T0 · NVFP4, plain prose | 15.40 GB | 136 GB | 22.6 GB | 43.7 GB | 160 W | 20/50 |
| T1 · NVFP4, VAE INT8 | 14.75 GB | 106 GB | 19.8 GB | 40.3 GB | 165 W | 19/50 |
| T2 · INT8, VAE INT8 | 15.51 GB | 451 GB | 59.4 GB | 82.6 GB | 162 W | 28/50 |
| T3 · INT8, VAE FP16 | 15.21 GB | 286 GB | 30.5 GB | 53.0 GB | 160 W | 29/50 |
| T4 · NVFP4, VAE FP16 | 15.37 GB | 158 GB | 23.4 GB | 45.0 GB | 159 W | 19/50 |
| C1 · ComfyUI, pruned | 13.45 GB | 329 GB | 33.1 GB | 49.4 GB | 170 W | – |
| C2 · ComfyUI, full model | 13.67 GB | 979 GB | 42.7 GB | 59.8 GB | 171 W | – |
<!-- /tabelle:hardware -->

## How it was measured

- tela runs directly with `tela render` from the installation (the same files and values NVAI-open passes), ComfyUI
  runs with the graph NVAI-open builds for MiniMax, only with a different DiT or VAE file.
- Output lossless (CRF 0, 4:4:4), converted to H.264 at CRF 12 for the Studio; measured on the same MP4.
- Recorded: a GPU monitor per process, `nvidia-smi dmon` (power, PCIe), psutil (system RAM, commit).

## For agents (MCP): what is good for what

Agents get this section with `guide("minimax")`; `recommend("talking_closeup")` gives the best way on the agent's own computer with the time there. Values measured on an RTX 5060 Ti with 16 GB and 64 GB of system RAM;
on other cards `estimate()` gives the time.

| Task | Use | Notes |
|---|---|---|
| Best picture, a calm shot with a face, 5 s | a start image with a large face + `generate_video(model_id="minimax-h3-fl2va-int8", image_asset_id=…)`; `quality="refine"` is preselected where `features.refine` is true ([Best picture](#best-picture-start-image-and-two-passes)) | 5.2 s at 1920 × 1056 in about 6:30 min, 10.1 s in one piece in 13:39 min (ComfyUI 0.50); `features.missing.refine`: offer the user the two extra files (4.5 GB) |
| The take the user approved | `finalize_video(asset_id)` | about 4:45 min for 5.2 s (tela 4:20 min): finer skin, hair and fabric, same motion, lips and sound; the clip stays |
| Lively shot: shouting, big gestures, a shaking car | LTX-2.5 DFR from the start image | MiniMax moved head, body and face 21 to 47 % as much in six shots |
| Calm close-up with speech, without the two extra files | MiniMax H3 FL2VA at 1920 × 1088 in one pass, `quality="standard"` | face about 200 px wide or more (medium close-up or closer); 2.3 s in 3:28 min (NVFP4) or 4:14 min (INT8) |
| Several takes to choose from, then the best one sharp | `draft=True`, then `finalize_video` for the chosen one | 5.2 s: about 4:30 min each, then about 3:15 min (tela 5:00 and 2:40 min) |
| Several clips on a computer with two NVIDIA cards (since 1.16.0) | submit them all at once and leave `seed` empty | the second card computes whole clips of up to 5 s with tela ([details](CARDS.md#two-nvidia-cards)): three in 11:02 instead of about 16 min; with a `seed` a clip stays with the first card |
| Up to 10.1 s in one piece | the same with `quality="refine"` in ComfyUI 0.50 | 13:39 min, 44 GB of system RAM; `features.draft_final.final_max_frames` names the limit |
| Two speakers in the picture | MiniMax H3, speakers `(S1)` and `(S2)` | not measured |
| Wide shot with small faces, chase | not MiniMax on 16 GB | below about 150 px head height the eyes go wrong with every model; plan closer, cut into shots |
| Fast body motion (dance, sport) | Wan 2.2 A14B, see `guide("best")` | MiniMax smears fast turns |
| One shot longer than 10.1 s (ComfyUI 0.50) or 7.3 s (tela) at 1080p | cuts instead of one long shot | beyond that ComfyUI is not measured, and tela renders in windows with a jump at 5.9 s ([long clips](MINIMAX_LONG_CLIPS.md)) |

**Settings: keep NVAI-open's preselection.**

| Item | Use | Measured |
|---|---|---|
| Engine | Auto: ComfyUI 0.50 on an RTX 50, otherwise tela | same picture and about the same time; ComfyUI 0.46 was 1.6 times slower |
| DiT | NVFP4 on RTX 50, otherwise INT8 | no consistent quality difference |
| Accelerators | Spark + step cache (ComfyUI: Forecast Cache, tela: LiteCa) | without them twice the time, nothing visible |
| Sampler | res_multistep, 20 steps, shift 12/3, CFG 1 | euler 32 / shift 6/3: three times the time, softer; CFG above 1 has no effect |
| VAE decoder | INT8 (default) | FP16: same picture, +21 s |
| Model file | pruned (default) | full model: same picture, three times the PCIe traffic, +10 GB system RAM |
| Prompt | MiniMax format | face sharpness +14 to +32 %, no extra time |

**Prompt skeleton.** Since 1.9.14 NVAI-open converts plain prose into this form by itself (`minimax_format`, on by default, measured +26 % face sharpness, S6); `expand_prompt(target="minimax")` writes it from a short idea. If you write it yourself:

```text
integrated_multimodal_description: [Shot 1] Live-action, cinematic, a medium close-up frames <person: age, hair, eyes,
clothing> <place, light, time of day>. The camera <motion>. The <person> with a <voice> (S1) says:
<d>[English] <exact sentence></d> <action afterwards>.

overall_soundscape: <ambient and action sounds in 1 to 4 sentences>

non_diegetic_music: <music only the audience hears, or N/A>
```

- Every shot is a `[Shot n]`; from the second one it begins with `At 00:03.500, the camera cuts to …`.
- Every speaker keeps their ID `(S1)`, `(S2)`; spoken words verbatim in `<d>[language] …</d>`.
- With a start image, the line `For the target video, at 0.00 seconds into the target video, <Picture 1> (from
  [Shot 1]) is fully referenced.` and a blank line come first.

**After every take:** look at it with `view_asset`; face width (the Studio's check step) about 200 px or more; check
fast turns, eyes and hands; if a face is misshapen, plan closer instead of turning the settings up.

## Not measured

<!-- nicht -->
- BF16 DiT weights (40 or 66 GB) and the text encoder in INT8 (27 GB) instead of NVFP4-AWQ.
- tela's `--facefix` (face re-rendered at a higher resolution) and MiniMax's 2K pass (only through their API).
- The refiner on shots without a face, on clips longer than 10.1 s, in other formats than 16:9 and with NVFP4 in the first
  pass.
- Livelier prompts for action shots, clips longer than 5.2 s with the MiniMax format, moving scenes with small faces,
  Ref2VA.
<!-- /nicht -->

<details>
<summary>Prompts</summary>

<!-- prompts -->
**Plain prose (S0; A, C, F with other content):**

```text
Realistic live-action footage, a sunny afternoon at a café table on an old-town square in a European city. Medium close-up of a woman in her forties with shoulder-length blond hair, light blue-grey eyes, fine laugh lines and a navy blue wool coat over a cream blouse, holding a black smartphone to her right ear, her face clearly in view. She says into the phone in a calm, warm voice: "Yes, I'm already here." Then she turns her head slightly to the left toward the square and back, with a small smile. The camera stays close and steady with a slight handheld sway; a stone fountain and passers-by are softly out of focus behind her. We hear soft café chatter, clinking cups and her voice. Everything moves in real time, at natural speed.
```

**MiniMax format (S1 to S5, T1 to T4, C1, C2):**

```text
integrated_multimodal_description: [Shot 1] Live-action, cinematic, a medium close-up frames a woman in her forties seated at a café table on a sunny old-town square in a European city, with warm afternoon sunlight falling on her face from the left. She has shoulder-length blond hair, light blue-grey eyes, fine laugh lines and a navy blue wool coat over a cream blouse, and she holds a black smartphone to her right ear, her face clearly in view in the center of the frame. Behind her, a stone fountain and a few passers-by stay softly out of focus. The camera holds steady with a slight handheld sway as the woman with a calm, warm voice (S1) says into the phone: <d>[English] Yes, I'm already here.</d> She then turns her head slightly to the left toward the square and back again, a small smile forming at the corners of her mouth.

overall_soundscape: Soft café ambience with distant chatter and clinking cups continues throughout, with the gentle splash of the fountain in the background.

non_diegetic_music: N/A
```
<!-- /prompts -->

</details>
