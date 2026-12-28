# MiniMax H3: long clips on 16 GB, tela vs. ComfyUI

What is the fastest way to 1080p with MiniMax H3 on a 16 GB graphics card, how long can a single clip be, and does it
matter whether tela or ComfyUI computes it? Measured with NVAI-open on an RTX 5060 Ti.

> **License:** MiniMax H3 may be used in the EU, the UK, South Korea and the USA only with a separate license from
> MiniMax, private use and its results included. Details in [MODELS.md](MODELS.md).

## In short

- **Recommended: two passes in ComfyUI 0.50.** The first pass computes the shot at 1280 × 704, the second redraws it at
  1920 × 1056 with NVIDIA's refiner. 5.2 s take **6:26 min** (tela 6:35 min); one native pass at 1920 × 1088 takes 11:12 min
  at best and gave no better face. In NVAI-open this is
  [Best picture](MINIMAX_QUALITY.md#best-picture-start-image-and-two-passes); it needs a start image.
- **10 s in one piece:** the same way computes 10.1 s in **13:39 min**, without a cut and without a jump. Before that a
  10 s clip at 1080p took 36 min, and with tela the picture jumped in the middle.
- **ComfyUI 0.50 is clearly better than 0.46 for MiniMax H3**, because it can use Spark and a step cache: 11:22 instead of
  20:07 min for a native pass. For images it changes nothing ([comparison](#comfyui-050-against-046)).
- **In NVAI-open:** since version 1.13.0 it brings ComfyUI 0.50. Up to 1.12.4 it installed ComfyUI 0.46 and computed MiniMax H3
  with tela.
- **1280 × 704 is the right first size.** A first pass at 1344 × 768 took 16 % longer and kept less of the start image's fine
  detail.
- **The longest clip in one pass** with tela is 13.7 s at 1344 × 768 and 7.3 s at 1920 × 1088. Beyond that tela splits it
  into windows, and at their borders the picture can jump. ComfyUI has no windows; at 1920 × 1056 it is measured up to 10.1 s.
- **MiniMax H3 suits calm close-ups on 16 GB.** In a fast chase with wide shots the faces stayed small and soft, mostly 11
  to 80 px wide. Clean eyes need about 200 px.

## Which way to 1080p

| Way | Length | Time | Per second of film |
|---|---|---|---|
| **Two passes, 1280 × 704, then 1920 × 1056** (Best picture), ComfyUI 0.50 INT8, Spark + Forecast Cache | 5.2 s | **6:26 min** | **75 s** |
| **The same, 10.1 s in one piece** | 10.1 s | **13:39 min** | **81 s** |
| The same two passes with tela INT8 | 5.2 s | 6:35 min | 76 s |
| One pass at 1920 × 1088, tela NVFP4 | 5.2 s | 11:12 min | 130 s |
| One pass at 1920 × 1088, ComfyUI 0.50 INT8, Spark + Forecast Cache | 5.2 s | 11:22 min | 132 s |
| One pass at 1920 × 1088, tela INT8 | 5.2 s | 12:32 min | 146 s |
| One pass at 1920 × 1088, ComfyUI 0.46 INT8 | 5.2 s | 20:07 min | 234 s |
| Two windows at 1920 × 1088, tela NVFP4 | 10.1 s | 36:14 min | 215 s |
| One pass at 1920 × 1088, ComfyUI 0.46 INT8, turbo LoRA with 8 steps | 10.1 s | 36:37 min | 217 s |

If 768p is enough, one pass at 1344 × 768 with tela NVFP4 takes 4:26 min for 5.2 s, 11:16 min for 10.1 s and 25:18 min for
15.1 s (four windows). All times are whole jobs, from the start to the finished file, those of ComfyUI 0.50 without starting
ComfyUI itself. The two passes and the runs with ComfyUI 0.50 started from an image, the other native runs from text.

- **Why two passes are faster:** all 20 steps run at the small size, and only two are left for the large one.
- **Why 1280 × 704 and not 1344 × 768 for the first pass:** in two scenes 1344 × 768 took 7:25 instead of 6:22 min and kept
  29 instead of 54 % and 23 instead of 34 % of the start image's finest detail. Rigid parts were out of place by up to 4 px
  instead of 0.4 px. One reason: from 1280 × 704 the enlargement is exactly 1.5×, from 1344 × 768 to 1920 × 1088 it is uneven.
- **In a real film** with 39 such clips one took 6:24 min (median, between 6:12 and 6:38 min).
- **Choose first, then finish:** as a [draft](MINIMAX_QUALITY.md#best-picture-start-image-and-two-passes) only the first
  pass runs, 4:32 min in ComfyUI 0.50 with its preview and the start of ComfyUI. The second one, 3:17 min, you only spend on
  the takes you keep. The result is exactly the clip you get in one go: all 16 frames compared were identical. With tela it is
  about 5:00 and 2:40 min.
- **It needs** a start image, an RTX 30, 40 or 50, 40 GB of system RAM or more and two extra files of 4.5 GB together.
- **For a single shot longer than 5 s without a cut:** Best picture up to 10.1 s in ComfyUI 0.50. That took 44 GB of system
  RAM (55 GB with the page file) and 15.5 GB of video memory. A longer scene is better cut into several shots.

## tela and ComfyUI with the same techniques

Two techniques save most of the time, and by now both programs have them. **Spark** computes only the most important part of
the attention, here 20 %. A **step cache** predicts some of the steps instead of computing them.

| 5.2 s at 1344 × 768, same start image and prompt, 20 steps | Time | Steps computed |
|---|---|---|
| ComfyUI 0.46.0 INT8, sol-attn + INT8 attention (what NVAI-open installed up to 1.12.4) | 8:52 min | 20 of 20 |
| ComfyUI 0.50.0 INT8, Spark + INT8 attention | 7:05 min | 20 of 20 |
| **ComfyUI 0.50.0 INT8, Spark + INT8 attention + Forecast Cache** | **4:19 min** | 11 of 20 |
| tela 0.5.25 INT8, no speed-ups | 10:07 min | 20 of 20 |
| **tela 0.5.25 INT8, Spark + LiteCa** | **5:06 min** | 12 of 20 |
| tela 0.5.25 NVFP4, Spark + LiteCa | 4:26 min | 12 of 20 |

- **Where the 47 s between the two bold rows come from:** tela computes the first four steps without Spark, 30 instead of
  19 s each. ComfyUI's node uses it from the first step on.
- **Picture:** equivalent in this scene, a woman walking toward the camera from far away. Her small face stays clean in both,
  and there is no hatching. The cache hardly changed ComfyUI's clip (33 dB PSNR against the run without it).
- **At 1920 × 1088** ComfyUI 0.50 needed 11:22 min for 5.2 s with the same settings, in another scene, a calm close-up. The
  cache predicted 8 of the 20 steps, a computed one took about 50 s. 15.3 GB of video memory and 34 GB of system RAM were in
  use, nothing was swapped out, and the face stayed clean in every frame checked.
- **The two passes in ComfyUI 0.50:** 6:26 min for 5.2 s, 2:55 min of it for the 20 steps of the first pass.
  Between the passes the latents go through the latent upscaler (×1.5); the second pass runs the refiner LoRA at 0.8 with two
  Euler steps from noise level 0.6 and 0.4. It used 37 GB of system RAM. For 10.1 s the first pass took about 6 min and the two
  steps of the second 2:22 min each. The clip has no black frame and no jump, and the lips fit to the end.
- **Settings in ComfyUI 0.50:** "Model Attention Backend" on comfy kitchen attention, then "Model Sparse Attention" on
  spark-attn with keep_percent 20 from start to end, then "Forecast Cache" with its defaults (0.2, 0.15 to 0.9, max_skip 2).
  Sampler res_multistep, shift 12/3, CFG 1.
- **How sure is it?** One scene and one run per row. The times include loading the model, but not starting ComfyUI itself.
- **What NVAI-open takes by itself** since 1.13.0: ComfyUI on an RTX 50 with 40 GB of system RAM or more. On an
  RTX 30 or 40 and with less memory it stays with tela, which got by with 23 instead of 44 GB in the 10 s runs below. Another
  reason is a report about [black pictures with INT8 models](https://github.com/Comfy-Org/ComfyUI/issues/18121) in ComfyUI on
  an RTX 4070 Ti SUPER, still open in 0.50. On the RTX 5060 Ti none of 21 clips and 11 pictures had one. You can choose the
  engine yourself under Models → Your hardware.

### ComfyUI 0.50 against 0.46

| | ComfyUI 0.46 | ComfyUI 0.50 |
|---|---|---|
| MiniMax H3, 5.2 s natively at 1920 × 1088, INT8 | 20:07 min | **11:22 min** |
| MiniMax H3, 5.2 s in two passes at 1920 × 1056 | not built in (tela 6:35 min) | **6:26 min** |
| MiniMax H3, 10.1 s in one piece at 1080p | 36:37 min, turbo LoRA with 8 steps | **13:39 min**, two passes, all steps |
| Krea 2, Qwen-Image-2512, FLUX 3, MOSS-Image | | same time, same pictures |
| LTX-2.5, 5 s at 1920 × 1088 from a start image | | without Spark the same time and pictures (3:26 min in standard quality, 4:09 min with more detail); with Spark 3:12 and **3:37 min**, the picture equivalent in the one scene measured. The Forecast Cache has no effect on its few steps |
| Black pictures with INT8 models (issue above) | open | still open, never seen here |

Both on the RTX 5060 Ti with PyTorch 2.14.1 + cu130. Everything else NVAI-open computes in ComfyUI ran with 0.50 without an
error, in 22 short tests and four more with MiniMax H3.

**Radeon with ROCm:** not measured. The Forecast Cache is plain PyTorch, so it should save steps there too, and
NVAI-open switches it on since 1.13.0. For Spark ComfyUI 0.50 brings kernels from RDNA 3 on (RX 7000 and RX 9000); NVAI-open offers Spark and Best
picture only on NVIDIA so far.

## Clips longer than one pass

If a clip does not fit into video memory in one pass ("single-pass needs ~23.3 GiB > 13.5 GiB VRAM budget" in the
control run), tela renders in temporal windows. It picks the largest window that fits; here it was 42 latent time steps
(141 frames, 5.9 s) spaced 30 time steps apart (102 frames, 4.25 s) at both resolutions. For text to video each window
keeps the overlapping frames of the previous one unchanged (`--window-blend pin`) and only computes the new ones.

| Length | 1344 × 768 | 1920 × 1088 | new frames per window from |
|---|---|---|---|
| 7.3 s (175 frames) | one pass | one pass | – |
| 10 s (243) | one pass | 2 windows | 0 · 5.9 s |
| 13.7 s (328) | one pass | – | – |
| 15 s (362) | 4 windows | 4 windows | 0 · 5.9 · 10.1 · 14.4 s |
| 20 s (481) | – | 5 windows | 0 · 5.9 · 10.1 · 14.4 · 18.6 s |

Found with short probe runs (tela reports the number of steps, 20 per window). Without further input every window gets
the whole prompt. tela takes a separate section per window, separated by ` || ` (` | ` also separates; with more
windows than sections the last one repeats). In the 1080p run every window had its own section; the second one still
started a new shot. ComfyUI got the same content as one paragraph.

At 5.9 s, where the second window starts, the picture jumped in the 15 s run at 768p and in the 10 s run at 1080p; there the
thief wears different clothes afterwards. ComfyUI renders 10 s at 1080p in one pass, without a jump. For that it takes up to
44 GB of system RAM (commit 57 GB) and in this native run moved an estimated 7 TB or so over PCIe; with 32 GB of RAM it is not
possible.

## The series with the chase

The windows, the 10 s and the 15 s runs come from a chase planned as one continuous shot without cuts. After 10 s at 1080p the
series ended: for fast scenes with many small figures the picture on 16 GB isn't good enough.

<details>
<summary>Scene, computer, software, times, memory and method</summary>

### The scene

- A pickpocket snatches a handbag from a café table, a police officer on foot chases him. Text to video without a
  start image, so only the video model computes. Seed 42, 24 fps, sound generated.
- **10 s (243 frames)** in three versions: tela at 1344 × 768 (one pass), tela at 1920 × 1088 (2 windows) and ComfyUI
  at 1920 × 1088 (one pass). For 1080p the camera is a little closer, the figures seen from the knees up.
- **Control run 15 s (362 frames)** at 1344 × 768 with one prompt for the whole clip.
- MiniMax H3 was trained on 5 to 15 s (124 to 362 frames). The prompts are at the bottom to fold out.

### Test system

<!-- tabelle:system -->
| | |
|---|---|
| Graphics card | NVIDIA GeForce RTX 5060 Ti, 16311 MiB, 180.00 W |
| PCIe | PCIe 4.0 ×8 (card ×8, B550 board: Gen 4) |
| Driver | 621.47 (CUDA 13.5) |
| CPU | AMD Ryzen 7 5700X 8-Core Processor, 8 cores / 16 Threads |
| System RAM | 64 GB DDR4-3600, page file 4 GB |
| Model drive | Sandisk Optimus GX Pro 850X 2TB (NVMe, PCIe 4.0) |
| OS | Microsoft Windows 11 Pro (Build 26200) |
<!-- /tabelle:system -->

### Software and files on both sides

<!-- tabelle:software -->
| | tela | ComfyUI |
|---|---|---|
| NVAI-open | 1.9.13 | 1.9.13 |
| Engine | tela 0.5.25 (cu134, abi v5) | ComfyUI 0.46.0 |
| PyTorch / CUDA | – (C++/CUDA, own kernels) | 2.14.1+cu130 / CUDA 13.0 |
| Other | – | comfy-kitchen 0.2.41, triton-windows 3.8.0.post29 |
| DiT | minimax-h3-fl2va-nvfp4 (sfumato-ai, 12.8 GB) or minimax_h3_fl2va_pruned_int8_convrot (Comfy-Org, 21.0 GB) | minimax_h3_fl2va_pruned_int8_convrot (Comfy-Org, 21.0 GB) |
| Text encoder | qwen3vl_32b_minimax_h3_nvfp4_awq (15.7 GB) | qwen3vl_32b_minimax_h3_nvfp4_awq (15.7 GB) |
| Video VAE | minimax_h3_video_vae_int8_convrot (2.8 GB) | minimax_h3_video_vae_int8_convrot (2.8 GB) |
| Audio VAE | minimax_h3_audio_vae_fp32 (0.6 GB) | minimax_h3_audio_vae_fp32 (0.6 GB) |
| Accelerators (preselection) | Spark (sparse attention) + LiteCa (step cache) | sol-attn (sparse attention) + INT8 attention (comfy-kitchen) |
| Turbo-LoRA | – | minimax_h3_fl2v_turbo_8step_v1.1_768p_comfyui_bf16 (lightx2v, 2.0 GB, strength 1.0) |
| Steps, sampler, shift, CFG | 20 per window, res_multistep, 12/3, 1.0 | 8 (turbo), euler/simple, 6/3, 1.0 |
| Renders | in one pass up to 13.7 s (768p) or 7.3 s (1080p), beyond that in windows | in one pass |
<!-- /tabelle:software -->

Before every run the video memory was emptied (`POST /api/backend/free`) and a GPU monitor that shows every process checked per process that nothing
else was computing (allowed: the desktop and a browser below 10 % load).

### Times

<!-- tabelle:zeiten -->
| Length (frames), resolution | Engine | DiT | Accelerators | Result | Whole job | Engine | DiT | Text encoder | Decode | s per video second |
|---|---|---|---|---|---|---|---|---|---|---|
| 10.1 s (243), 1920 × 1088 | ComfyUI | INT8 + Turbo-LoRA | sol-attn + INT8-Attention + turbo v1.1, 8 steps | done | 36:37 min | 36:21 min | – | – s | – s | 215.9 |
| 10.1 s (243), 1920 × 1088 | tela | NVFP4 | Spark + LiteCa | done | 36:14 min | 35:21 min | 34:18 min | 6.7 s | 49.9 s | 210.0 |
| 10.1 s (243), 1344 × 768 | tela | NVFP4 | Spark + LiteCa | done | 11:16 min | 10:35 min | 9:57 min | 4.4 s | 26.8 s | 62.9 |
| 15.1 s (362), 1344 × 768, control: one prompt for all windows | tela | NVFP4 | Spark + LiteCa | done | 25:18 min | 24:18 min | 23:25 min | 4.6 s | 42.1 s | 96.6 |
<!-- /tabelle:zeiten -->

"Whole job" is the NVAI job from its start to the finished MP4 including the lossless copy. "Engine" is what tela
reports itself (DiT, text encoder, decode, other) or ComfyUI ("Prompt executed in"). The runs differ in more than the
engine (steps, turbo LoRA, windows); the table "Software and files" above lists everything that was compared.

### Memory, PCIe and disk

<!-- tabelle:hardware -->
| Run | VRAM peak | “shared” mean / peak | PCIe to GPU total | PCIe to GPU mean / peak | PCIe link under load | System RAM peak | Commit peak | Process private peak | Disk read | Power mean | Streamed blocks |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 10 s · ComfyUI turbo, 1080p | 15.55 GB | 21.69 GB / 24.69 GB | 7050 GB | 3.43 / 24.19 GB/s | Gen 4 ×8 | 43.5 GB | 57.4 GB | 44.4 GB | 36.3 GB | 129 W | – |
| 10 s · tela, 1080p | 14.75 GB | 4.89 GB / 5.40 GB | 442 GB | 0.21 / 21.34 GB/s | Gen 4 ×8 | 23.3 GB | 33.9 GB | 23.1 GB | 28.3 GB | 163 W | 20/50 |
| 10 s · tela, 768p | 15.47 GB | 13.38 GB / 15.28 GB | 351 GB | 0.55 / 22.24 GB/s | Gen 4 ×8 | 30.3 GB | 46.7 GB | 32.2 GB | 20.7 GB | 157 W | 40/50 |
| 15 s · tela, 768p (control) (from 365 s) | 15.44 GB | 2.33 GB / 2.60 GB | 212 GB | 0.20 / 20.72 GB/s | Gen 4 ×8 | 16.5 GB | 33.0 GB | 19.2 GB | 0.0 GB | 166 W | 9/50 |
<!-- /tabelle:hardware -->

- **PCIe to GPU** (`nvidia-smi dmon -s t`, column `rxpci`): data from system RAM to the card. NVML measures a 20 ms
  window per sample; the total is extrapolated from samples one second apart, so it is an estimate. Single peaks above
  the limit of PCIe 4.0 ×8 (just under 16 GB/s) show that peak values are not reliable.
- **"shared"** (GPU monitor): shared GPU memory in system RAM. tela deliberately keeps weights there (streamed blocks);
  an overflow shows instead as 100 % load at about 40 W.
- **Commit** (`GetPerformanceInfo`): memory committed by all processes, limited by RAM plus page file. **Process
  private:** private memory of the computing process (tela or ComfyUI).
- **Disk read** (psutil): bytes read by the computing process, including reads served from the Windows file cache.

### How it was measured

A script starts every run through the installation's REST interface (`POST /api/generate/video`) and records along:
the GPU monitor (every second VRAM, "shared", load and power per process), `nvidia-smi dmon -s pucmt` (power,
clocks, memory, PCIe rx/tx per second), psutil (RAM, private memory and disk traffic per process) and the system
commit. Step times are in tela's log (`<data>\tela.log`) or ComfyUI's (`<data>\comfyui.log`). Jumps are found by
comparing the mean change from frame to frame with its moving median; faces are measured with YuNet like the Studio's
check step.

</details>

## Not measured

- Best picture with clips longer than 10.1 s, and 10.1 s in a lively scene (the measured one is a calm close-up).
- ComfyUI without any speed-ups.
- 15, 20 and 30 s with prompt sections per window, and tela's `--window-blend warmup` (smaller jumps at the borders according
  to tela; NVAI-open does not set it).
- Other cards (RTX 30/40, more than 16 GB) and the version with reference images (Ref2VA).

<details>
<summary>Prompts of the runs</summary>

<!-- prompts -->
**10 s · tela, 768p: two sections**

```text
Realistic live-action footage, one continuous handheld shot, a sunny afternoon in a European old town. On a busy old-town square with cafés and market stalls around a stone fountain, a woman in her forties with shoulder-length blond hair and a navy blue coat sits at a café table talking on her phone, her brown leather handbag on the chair beside her. A lean young man in his twenties with short dark hair, a grey hooded sweatshirt, black jeans and white sneakers walks past, snatches the handbag in one quick move and sprints off across the square, and she jumps up and shouts "Stop! My bag!" The camera starts close on the café table and whips around to follow the thief as he runs off. We hear café chatter, her shout and fast footsteps on the cobblestones. Everything moves in real time, at natural speed.
||
Realistic live-action footage, one continuous handheld shot, a sunny afternoon in a European old town. On the busy old-town square, a police officer in a dark blue uniform with a cap and a yellow high-visibility vest standing by the stone fountain blows his whistle and runs after a lean young man in his twenties with short dark hair, a grey hooded sweatshirt, black jeans and white sneakers, who sprints away with a brown leather handbag under his arm, weaving between café tables and passers-by. The camera picks up the officer and tracks alongside him at running speed. We hear the whistle, running footsteps and the officer shouting "Police! Stop!" Everything moves in real time, at natural speed.
```

**10 s · tela, 1080p: two sections, camera closer**

```text
Realistic live-action footage, one continuous handheld shot, a sunny afternoon in a European old town. On a busy old-town square with cafés and market stalls around a stone fountain, a woman in her forties with shoulder-length blond hair and a navy blue coat sits at a café table talking on her phone, her brown leather handbag on the chair beside her. A lean young man in his twenties with short dark hair, a grey hooded sweatshirt, black jeans and white sneakers walks past, snatches the handbag in one quick move and sprints off across the square, and she jumps up and shouts "Stop! My bag!" The camera starts on the woman at the café table, close enough to see her face, and whips around to follow the thief from a few steps behind as he runs off. We hear café chatter, her shout and fast footsteps on the cobblestones. Medium-wide framing, a little closer than a wide shot: the people are seen from the knees up and fill much of the frame, with less of the open square around them. Everything moves in real time, at natural speed.
||
Realistic live-action footage, one continuous handheld shot, a sunny afternoon in a European old town. On the busy old-town square, a police officer in a dark blue uniform with a cap and a yellow high-visibility vest standing by the stone fountain blows his whistle and runs after a lean young man in his twenties with short dark hair, a grey hooded sweatshirt, black jeans and white sneakers, who sprints away with a brown leather handbag under his arm, weaving between café tables and passers-by. The camera picks up the officer and tracks alongside him at running speed, a few steps away, his face and upper body clearly in view. We hear the whistle, running footsteps and the officer shouting "Police! Stop!" Medium-wide framing, a little closer than a wide shot: the people are seen from the knees up and fill much of the frame, with less of the open square around them. Everything moves in real time, at natural speed.
```

**10 s · ComfyUI, 1080p: one paragraph**

```text
Realistic live-action footage, one continuous handheld shot, a sunny afternoon in a European old town. On a busy old-town square with cafés and market stalls around a stone fountain, a woman in her forties with shoulder-length blond hair and a navy blue coat sits at a café table talking on her phone, her brown leather handbag on the chair beside her. A lean young man in his twenties with short dark hair, a grey hooded sweatshirt, black jeans and white sneakers walks past, snatches the handbag in one quick move and sprints off across the square, and she jumps up and shouts "Stop! My bag!" A police officer in a dark blue uniform with a cap and a yellow high-visibility vest standing by the stone fountain blows his whistle and runs after the thief, weaving between café tables and passers-by. The camera starts on the woman at the café table, close enough to see her face, whips around to follow the thief from a few steps behind as he runs off, then picks up the officer and tracks alongside him at running speed, a few steps away, his face and upper body clearly in view. We hear café chatter, her shout, the whistle, running footsteps and the officer shouting "Police! Stop!" Medium-wide framing, a little closer than a wide shot: the people are seen from the knees up and fill much of the frame, with less of the open square around them. Everything moves in real time, at natural speed.
```

**15 s · control run, 768p: one prompt**

```text
Realistic live-action footage. The same sunny old-town square in a European city. A police officer in a dark blue uniform with a cap and a yellow high-visibility vest stands near a stone fountain and hears a shout. He sees a lean young man in his twenties with short dark hair, a grey hooded sweatshirt, black jeans and white sneakers running across the square with a brown leather handbag under his arm, blows his whistle and runs after him at full speed. A police car with flashing blue lights turns into the square behind them and follows. Pigeons fly up as the two men run past. The camera tracks the chase from the side at running speed. We hear the whistle, the police siren getting louder, running footsteps and the officer calling "Police! Stop!" Everything moves in real time, at natural speed.
```
<!-- /prompts -->

</details>
