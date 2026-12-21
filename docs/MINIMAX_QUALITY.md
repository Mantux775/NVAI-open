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

The clearest faces and textures came from a **sharp start image** combined with **two passes** in tela 0.5.26. Without a
start image the model has to invent the face, and none of the other settings on this page changed the picture visibly.

| 5.2 s (124 frames) on the RTX 5060 Ti | Way | Time |
|---|---|---|
| **MiniMax H3, start image, two passes** | pass 1 at 1280 × 704 from the start image, 20 steps; latent upscaler ×1.5; pass 2 at 1920 × 1056 with the turbo LoRA, 4 steps, denoise 0.3 | **6:24 min** (two tela calls: 4:02 and 2:05) |
| LTX-2.5 DFR 1080p, same start image | NVAI-open's preselection | 6:45 min |
| MiniMax H3 at 1920 × 1088 in one pass, no start image | tela INT8, 20 steps | 12:32 min |

- **Start image:** a still with a large face (Krea 2 Turbo at 1920 × 1088, about 40 s). The prompt in MiniMax's format
  begins with the fixed line for a start image: `For the target video, at 0.00 seconds into the target video,
  <Picture 1> (from [Shot 1]) is fully referenced.`
- **Length:** 5.2 s (124 frames) or more. MiniMax H3 was trained on 124 to 362 frames; the 2.3 s clips further down
  are shorter than that.
- **Without a start image no visible gain** from two passes alone, more steps in the second pass, a fine-tuned
  checkpoint (Singularity v1.3: harder light), the turbo LoRA (only faster) or a self-refining sampler (softer, paler).
- **Peak load:** 14.2 GB of graphics memory, 30 GB of system RAM, 421 GB over PCIe.
- **Not yet in NVAI-open,** which ships tela 0.5.25: several steps in the second pass and the hand-over as a latent
  file need tela 0.5.26 on the command line. Files: the latent upscaler `minimax_h3_latent_upscaler_3d_conv_v1_bf16`
  (LBH-123-AI, Apache-2.0) in `latent_upscale_models/`, the turbo LoRA
  `minimax_h3_fl2v_turbo_8step_v1.1_768p_comfyui_bf16` (lightx2v, in NVAI-open's catalog) in `loras/`.

```bash
# Pass 1: start image, 1280 × 704, 20 steps, latents lifted ×1.5, saved without decoding
tela render --checkpoint minimax_h3_fl2va_pruned_int8_convrot.safetensors --quant dit=int8 --cfg 1.0 --shift 12/3 \
  --spark on --step-cache liteca --sampler res_multistep --steps 20 --seed 42 --prompt @prompt.txt \
  --first-frame start.png --size 1280x704 --frames 124 --audio generate \
  --latent-upscaler minimax_h3_latent_upscaler_3d_conv_v1_bf16.safetensors:size=1920x1056 --decode=off -o pass1.safetensors
# Pass 2: 1920 × 1056, turbo LoRA, 4 steps, denoise 0.3
tela render --checkpoint minimax_h3_fl2va_pruned_int8_convrot.safetensors --quant dit=int8 --cfg 1.0 --shift 12/3 \
  --spark on --sampler res_multistep --steps 4 --seed 42 --prompt @prompt.txt \
  --lora minimax_h3_fl2v_turbo_8step_v1.1_768p_comfyui_bf16.safetensors:1.0:fold \
  --first-frame start.png --canvas pass1.safetensors --denoise 0.3 --audio generate -o clip.mp4
```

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
- **ComfyUI instead of tela:** same file, same picture level, 6:55 against 4:14 min (C1, T2).
- **Full model (33B parameters) in ComfyUI:** 6:55 min against 6:55 min with the pruned version (C2 against C1); sharpness 30.8 against 28.2, face sharpness 52 against 54: almost the same scene, no visible gain. It moves three times as much over PCIe (979 instead of 329 GB) and needs about 10 GB more system RAM. tela turns the full model into the pruned form on load anyway (AdaLN at rank 8).
- **Recommendation on 16 GB:** tela with Spark and LiteCa, res_multistep 20, shift 12/3, CFG 1, prompt in the MiniMax
  format; NVFP4 on RTX 50 (3:28 min for 2.3 s at 1080p), otherwise INT8 (4:14 min). Keep
  faces large (about 200 px and up), avoid fast motion.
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
| ComfyUI instead of tela | renders long clips in one pass without window jumps | slower: 6:55 against 4:14 min (C1, T2), 20:07 against 11:12 min (A, F) |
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
| Best picture, a calm shot with a face, 5 s or more | a start image with a large face + MiniMax H3 FL2VA in two passes with tela 0.5.26 (command line, see [Best picture](#best-picture-start-image-and-two-passes)) | 5.2 s at 1920 × 1056 in 6:24 min; not yet over MCP; otherwise LTX-2.5 DFR from the same start image (6:45 min) |
| Calm close-up with speech, 2 to 7 s, final version | MiniMax H3 FL2VA at 1920 × 1088, prompt in the MiniMax format | face about 200 px wide or more (medium close-up or closer); 2.3 s in 3:28 min (NVFP4) or 4:14 min (INT8) |
| The same as a draft or up to 13.7 s in one pass | MiniMax H3 at 1344 × 768 | 2.3 s in 1:32 min |
| Two speakers in the picture | MiniMax H3, speakers `(S1)` and `(S2)` | not measured |
| Wide shot with small faces, chase | not MiniMax on 16 GB | below about 150 px head height the eyes go wrong with every model; plan closer, cut into shots |
| Fast body motion (dance, sport) | Wan 2.2 A14B, see `guide("best")` | MiniMax smears fast turns |
| One shot longer than 7.3 s (1080p) or 13.7 s (768p) | cuts instead of one long shot | beyond that tela renders in windows and the picture jumps at 5.9 s ([long clips](MINIMAX_LONG_CLIPS.md)) |

**Settings: keep NVAI-open's preselection.**

| Item | Use | Measured |
|---|---|---|
| Engine | tela (Auto) | same picture as ComfyUI, 1.6 times faster |
| DiT | NVFP4 on RTX 50, otherwise INT8 | no consistent quality difference |
| Accelerators | Spark + LiteCa | without them twice the time, nothing visible |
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
- Turbo LoRAs with the MiniMax format, clips longer than 2.3 s with the MiniMax format, moving scenes with small faces,
  start images and Ref2VA.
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
