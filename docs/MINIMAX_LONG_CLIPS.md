# MiniMax H3: long clips on 16 GB, tela vs. ComfyUI

How long can a single MiniMax H3 clip be on a 16 GB graphics card, how long does it take, and what does the compute
engine change? Measured with NVAI-open on an RTX 5060 Ti with a chase scene planned as one continuous shot without
cuts, through tela and through ComfyUI.

> **License:** MiniMax H3 may be used in the EU, the UK, South Korea and the USA only with a separate license from
> MiniMax, private use and its results included. Details in [MODELS.md](MODELS.md).

## In short

- **In one pass** tela renders on 16 GB (budget 13.5 GiB) up to 328 frames (13.7 s) at 1344 × 768 and up to 175
  frames (7.3 s) at 1920 × 1088. Beyond that it splits the clip into windows of 141 frames by itself.
- **The picture jumps at window borders:** in the control run (15 s, 768p, one prompt for all windows) at 5.9 s, and
  likewise at 10 s in 1080p with a separate prompt section per window; there the thief wears different clothes
  afterwards. Sections per window (` || `) do not prevent the jump.
- **ComfyUI renders in one pass, without a jump:** 10 s at 1080p with the turbo LoRA (8 steps) in 36:37 min, as long as
  tela (36:14 min, 2 windows × 20 steps). For that it takes up to 44 GB of system RAM (commit 57 GB) and moves an
  estimated 7 TB or so over PCIe; with 32 GB of RAM it is not possible.
- **Image quality:** in the chase with wide shots the faces stayed small and soft, mostly 11 to 80 px wide and only in
  medium-shot moments 83 to 230 px. Clean eyes need about 200 px. On top comes motion blur from running and the
  handheld camera. For fast scenes with many small figures the quality on 16 GB is not sufficient; here MiniMax H3
  suits calm close-ups.
- The series therefore ended after 10 s; 15, 20 and 30 s with sections per window were not rendered.

## The scene

- A pickpocket snatches a handbag from a café table, a police officer on foot chases him. Text to video without a
  start image, so only the video model computes. Seed 42, 24 fps, sound generated.
- **10 s (243 frames)** in three versions: tela at 1344 × 768 (one pass), tela at 1920 × 1088 (2 windows) and ComfyUI
  at 1920 × 1088 (one pass). For 1080p the camera is a little closer, the figures seen from the knees up.
- **Control run 15 s (362 frames)** at 1344 × 768 with one prompt for the whole clip.
- MiniMax H3 was trained on 5 to 15 s (124 to 362 frames). The prompts are at the bottom to fold out.

## Windows and prompt sections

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

## Test system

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

## Software and files on both sides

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

## Times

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

## Memory, PCIe and disk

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

## How it was measured

A script starts every run through the installation's REST interface (`POST /api/generate/video`) and records along:
the GPU monitor (every second VRAM, "shared", load and power per process), `nvidia-smi dmon -s pucmt` (power,
clocks, memory, PCIe rx/tx per second), psutil (RAM, private memory and disk traffic per process) and the system
commit. Step times are in tela's log (`<data>\tela.log`) or ComfyUI's (`<data>\comfyui.log`). Jumps are found by
comparing the mean change from frame to frame with its moving median; faces are measured with YuNet like the Studio's
check step.

## Not measured

- 15, 20 and 30 s with sections per window; tela's `--window-blend warmup` mode (smaller jumps at borders according to
  tela; NVAI-open does not set it).
- ComfyUI without the turbo LoRA (20 steps) at 1080p, a run without accelerators on both sides, tela with INT8 instead
  of NVFP4.
- ComfyUI 0.48 or later with Spark attention and other step caches (Spectrum, EasyCache).
- Other cards (RTX 30/40, more than 16 GB), the Ref2VA path (reference images) and tela 0.5.26.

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
