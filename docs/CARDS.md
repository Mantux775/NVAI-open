*[Deutsche Fassung](de/KARTEN.md)*

# Which models on which card

NVAI-open picks the models that run on your card by itself and marks them as recommended under "Models". This page
shows which ones those are and the measurements behind them, above all for cards without CUDA and ROCm: older Radeons
and Intel Arc. Status: December 2026.

## Tickets that led here

- **[#3](https://github.com/Mantux775/NVAI-open/issues/3), Radeon RX 5700 XT:** AMD's PyTorch for Windows does not know
  this card, everything ran on the processor. Since then such cards compute images, video, sound and the narrator voice
  through Vulkan (stable-diffusion.cpp and audio.cpp, since 0.5.35); since 0.5.38 the RX 5000 and RX 6500/6400 can choose
  ComfyUI with ROCm instead. The reporter: Vulkan "works quite fast".
- **[#5](https://github.com/Mantux775/NVAI-open/issues/5), Radeon RX 9060 XT with ROCm 10:** Wan 2.2 A14B stopped when
  switching to the second expert, LTX-2.5 with a memory error from ComfyUI. NVAI-open now starts ComfyUI on AMD with
  `--disable-pinned-memory`. Measured there later by the tester (models on an internal NVMe, still with 1.2.3 and own
  start options): LTX-2.5 INT8 at 1280 × 704, 5 s with sound and a start image, about 6 minutes including loading; Wan 2.2
  I2V A14B at 720p, 5 s, about 24 minutes. A 1080p clip ended in a Windows crash (the PC was overclocked then and has
  run stably since without it; 1080p not retested). Since 1.6.0 LTX-2.5 on a Radeon
  therefore starts at 1280 × 704 in the standard quality (1080p stays
  selectable), and the time estimates no longer count on INT8 attention there. Since 1.6.2 Generate warns below the
  size when a larger one is chosen on a Radeon and offers to switch back:

  ![On a Radeon, Generate warns below the size when 1920 × 1088 is chosen and offers 1280 × 704](images/radeon-hint.jpg)
- **[#6](https://github.com/Mantux775/NVAI-open/issues/6), Radeon RX 580:** video through Vulkan computed on the
  processor (GPU 1 %, 8 % after four hours). stable-diffusion.cpp had left flash attention off, and without it the
  attention of a 2-second clip alone needs about 9 GB. It is now always on for the video models, and four new models fit
  such cards.

- **[#10](https://github.com/Mantux775/NVAI-open/issues/10), a Radeon replaced by an Intel Arc:** NVAI-open kept showing the
  old card and went on with its setup. Since 1.9.15 it notices the change and offers to switch
  ([below](#another-card-or-several)); with several cards you choose the one that computes.

## Another card, or several

Since 1.9.15 NVAI-open checks at every start whether the card it was set up for is still the one in the computer.

- **Another card is installed:** the setup assistant opens and says what has to be loaded for it. **Switch now** opens a
  window with the progress: NVAI-open closes, loads PyTorch or the Vulkan engines for this card (about 2.5 GB for NVIDIA,
  1.3 GB for a Radeon with ROCm, 0.3 GB for Vulkan) and starts again. Projects, models, images and settings stay. Until then
  the note is also in the menu of the memory display at the top and under "Models" → "Your hardware".
- **The new card needs no other setup** (an RTX 3060 replaced by an RTX 5090): nothing has to be loaded; the assistant opens
  once and shows the models for it.
- **Your projects go on** (since 1.9.16): a scene or character card that names a model of the old card takes the model of the new
  one and says so; its own choice stays stored.
- **The card is missing or has no driver:** NVAI-open says so instead of quietly computing on the processor, with a link to
  the maker's driver page.
- **Several cards:** "Which card should compute?" in the same three places lists every card with its memory and the way it
  computes (CUDA, ROCm or Vulkan), also when they come from different makers, such as a GeForce next to an Arc. Two cards of
  one maker each have a display of their own at the top, with "Compute on this card" in its menu (since 1.17.0). If the setup
  already fits, one click switches at once, otherwise NVAI-open asks before it loads anything. Without your own choice an
  NVIDIA card comes first, then a Radeon with ROCm, then an Arc, then older Radeons; graphics inside the processor never
  comes before a card of its own. The choice is stored in `gpus.json` in the data folder, and updates and "Repair NVAI-open"
  keep it.
- **A new installation** follows the same order.

NVAI-open always computes on cards of one maker. Two NVIDIA cards share the work ([below](#two-nvidia-cards)).

![Which card should compute? A GeForce next to an Intel Arc, before switching (recreated computer)](images/card-choice.jpg)

## Two NVIDIA cards

With two NVIDIA cards (since 1.16.0, the second one with 8 GB or more) the stronger one computes, and the second takes work off it by
itself. What it takes, you choose in the second card's own menu at the top of the window or under "Models" → "Your hardware". A change
applies at once, also while a job is running:

| Switch | What the second card does |
|---|---|
| **Compute clips in parallel** | decodes finished LTX-2.5 clips while the first card already computes the next one, and computes whole MiniMax H3 clips of up to 5 seconds |
| **Images and sound alongside** | takes images, music, sounds and "Expand prompt" out of the queue while a long video is running, but only what is finished sooner there |
| **Language model on the second card** | expands the prompts for FLUX 3 and MOSS-Image, already the next one too; the image model stays loaded on the first card |
| **Voices on the second card** (since 1.17.0) | speaks every line of Qwen3-TTS and Chatterbox, even while the first card computes a video; the model there stays loaded |
| **MOSS-Image on both cards** (since 1.17.0) | computes its part of every step of a MOSS-Image picture, as long as it has nothing else to do |

![The menus of both cards: left the main card, right the second one with its five switches](images/card-menus.jpg)

A single clip does not get faster, a series does: put all jobs into the queue at once. Measured with an RTX 5060 Ti 16 GB (PCIe 5.0 x8)
and an RTX 4060 8 GB (PCIe 4.0 x4), Core i7-14700K, 64 GB of RAM:

| All in the queue at once | RTX 5060 Ti alone | with the RTX 4060 |
|---|---|---|
| four LTX-2.5 clips, 1920 × 1088, 5 s, DFR | 7:31 min | **6:18 min** |
| three MiniMax H3 clips, "Best picture", 5.2 s | 16:07 min (worked out from single clips) | **11:02 min** |
| one such LTX clip, then two FLUX 3 and two Krea 2 images | 3:17 min, first image after 2:34 min | **2:38 min**, first image after **52 s** |
| five MOSS-Image pictures, each with a new prompt (1.16.0) | 4:17 min | **4:05 min** |
| four spoken lines (Qwen3-TTS) while an LTX clip is running | after the clip | **at once**, about 3 s each |

**One picture on both cards:** MOSS-Image computes every step twice, with and without the prompt, and each card takes one half. A picture at the preset size
(1408 × 1408, 50 steps) takes **69 instead of 89 seconds**, one at 1024 × 1024 34 instead of 43. The first one takes about 14 seconds longer, because a ComfyUI of its
own starts for it; NVAI-open only moves when that pays off. With the same seed small details can turn out differently. The other image models gain nothing from it: they compute
only one half anyway, or do not fit into 8 GB.

The same job on each of the two cards:

| Job | RTX 5060 Ti | RTX 4060 |
|---|---|---|
| FLUX 3 Klein, 1024 × 1024, known prompt | 8 s | 19 s |
| Krea 2 Turbo, 1024 × 1024 | 11 s | 26 s |
| MOSS-Image, 1024 × 1024, 50 steps | 44 s | 78 s with loading |
| LTX-2.5 with sound, 1280 × 704, 5 s | 36 s | 64 s |
| MiniMax H3, "Best picture", 5.2 s | 5:37 min with loading | 8:12 min with loading, next to the first card |

- **RAM:** the second card needs its own share of main memory and page file: 11 GB for decoding a 5-second clip in 1080p, 12 to 15 GB for speaking, and MOSS-Image on
  both cards up to 30 GB. Where it is short, NVAI-open leaves the work with the first card.
- **MiniMax H3** is computed on the second card by the program [tela](https://github.com/sfumato-ai/tela), from the main memory and with little graphics memory. If it is
  missing, NVAI-open offers it right below the switch (605 MB). The second card then uses another version of the model than an RTX 50, so the
  same seed shows another scene there: a clip with a seed you entered yourself stays with the first card.
- **FLUX 3** needs a smaller version of its language model for a card with 8 GB (6.7 GB, from the makers). NVAI-open offers it right
  below the switches.
- **Try both:** "Models" → "Your hardware" has a short test (since 1.17.1). The first card paints a picture while the second one speaks a
  sentence, about 80 s here the first time, with loading. The setup assistant asks for it right at the start.

  ![The button "Automatic" below the table, and the finished test of both cards](images/two-cards-test.jpg)

- **A fixed card for a kind of task:** the table "Assign tasks permanently" above this test can give image models, language models and 3D a card of
  their own. The second one then no longer helps out, until you choose "Automatic" below the table again.
- **Heat:** with both cards at work the first one reached 84 °C here instead of 80 °C. Leave a slot free between them if you can.

Two cards do not pool their memory for one model, so a larger model does not fit because of them. What a second card can bring at most, what ComfyUI and tela offer
for several cards, and what was tried: [What makes NVAI-open fast](PERFORMANCE.md#two-graphics-cards).

## Graphics memory through Vulkan

On cards that compute through Vulkan, NVAI-open works out before every video how much graphics memory the job may use (since
1.9.15): the memory of the card, minus what other programs hold right now, minus 1 GB. Until 1.9.14 every video got 7 GB,
even on a card with 32 GB.

The menu of the memory display at the top and "Models" → "Your hardware" show the limit as **Graphics memory for Vulkan**.
The recommended value is marked; you can drag, type a number or go back to automatic with ↺. Your own limit applies to
images and videos. Less leaves room for other programs and takes longer. More than recommended makes Windows move memory
into system RAM, and the job crawls.

| Video on the RTX 5060 Ti through Vulkan | 7 GB (until 1.9.14) | worked out (13.4 GB) | 5 GB |
|---|---|---|---|
| LTX-2.5, 2 s at 832 × 480 with sound | 86 s | 59 s | 67 s |
| Wan 2.1 T2V 1.3B, 2 s, 8 steps | 72 s | 49 s | 61 s |
| Wan 2.2 TI2V 5B, 2 s, 8 steps | 81 s | 50 s | 97 s |

The old limit was a workaround. With Resizable BAR, Windows moved large blocks of the engine's memory into system RAM
although the card had 8 GB free, and decoding stood still at 100 % load and 38 W. NVAI-open now asks for graphics memory that
only the card can reach, so everything stays on the card. That alone took LTX-2.5 from 86 to 66 s. The rest comes from the
larger limit: Wan decodes in one piece instead of nine tiles. The table times the engine with the old way of saving. In
NVAI-open 1.9.15, from the click to the finished video, 2 s of LTX-2.5 took 56 s and 5 s at 1280 × 704 took 3:50 min.

**Intel Arc: use driver 32.0.101.8974 or newer.** Up to 32.0.101.8864 a single block of data on the card may be 1 GB large, since
then 4 GB, as on other cards. What is larger would compute on the processor: with that limit recreated, a 4-second LTX-2.5 clip was
not finished after 100 s of decoding, SDXL decoded in 13 s, FLUX.2 Klein crashed at 1024 × 1024 and so did Wan 2.2 TI2V. With an
older driver NVAI-open therefore decodes such images and all Wan videos in tiles and such LTX-2.5 clips in pieces of time (the same
clip then took 7 s, without a visible seam). FLUX.2 Klein then took 8 s, and the setup assistant links to the new driver.

## Which card gets which models

| Card | Computes with | Images | Video |
|---|---|---|---|
| NVIDIA RTX 50 | ComfyUI (CUDA) | Qwen-Image-2512, FLUX 3 Klein, Krea 2 Turbo, MOSS-Image (NVFP4) | LTX-2.5 with sound, Wan 2.2 A14B for fast movement |
| NVIDIA RTX 20 to 40 | ComfyUI (CUDA) | the same as INT8 | the same; LTX-2.5 as W4A8 on RTX 30/40 with up to 16 GB, otherwise INT8 |
| Radeon RX 9000 with 16 GB | ComfyUI (ROCm 10) | Qwen-Image (FP8), FLUX 3 Klein (bf16), Krea 2 (FP8), MOSS-Image (bf16), Z-Image (bf16) | LTX-2.5 (INT8) |
| Radeon RX 9000 with 8 GB, RX 7000, RX 6600 to 6950 | ComfyUI (ROCm) | the INT8 versions; with 8 GB also the GGUF models of the Vulkan cards | LTX-2.5 (INT8); with 8 GB also the Vulkan video models |
| Radeon RX 5000, RX 6500/6400 | Vulkan, ROCm as a choice | **FLUX.2 Klein 4B**, **Z-Image Turbo**, SDXL; FLUX 3 Klein on request (slow) | **LTX-2.5** with sound (from 32 GB of system memory), Wan 2.1 T2V 1.3B, **Wan 2.2 TI2V 5B** (start image), Wan 2.1 VACE 1.3B |
| Radeon Vega, RX 400/500 (Polaris), Intel Arc | Vulkan | the same; from 15 GB (Arc A770, Arc Pro B70) FLUX 3 Klein is recommended (since 1.9.16) | the same |
| GeForce GTX 900 and 1000, Titan X/Xp/V (since 1.9.16) | Vulkan, because PyTorch no longer supports them | the same | the same |
| GeForce GTX 16 (since 1.9.16) | images and videos through Vulkan, sound and speech with CUDA | the same | the same |

Bold: new for these cards, as GGUF through stable-diffusion.cpp. Sound and the narrator voice run on every card, on the
Vulkan cards through audio.cpp. 3D needs NVIDIA, restoring photos and "Recompute face" need CUDA or ROCm. Apart from the
two times above, nothing has been measured on real hardware for Radeons with ROCm.

**INT8 attention on Radeon RDNA 3 and 4 (since 1.6.0, experimental):** ComfyUI's comfy-kitchen brings its own INT8
attention kernel for Radeons with matrix cores. On NVIDIA it makes LTX-2.5 1.3 times and Wan 2.2 A14B 1.75 to 1.85 times
as fast with an equivalent picture; on an RX 9060 XT both ran through with it, but nobody has compared on and off on a
Radeon yet. On such cards the menu of the
memory display at the top shows a switch "INT8 attention · RDNA 4" (or RDNA 3); switch it off again if errors appear.
Testers can time the start options of their card with [scripts/amd_measure.py](../scripts/amd_measure.py): it runs the
same short jobs with each configuration, writes a table (`results.md`, without prompts or names) and puts the own
`comfy_start.json` back at the end.

<a name="own-kernels-radeon"></a>**Own compute kernels for LTX-2.5 on Radeon RDNA 3 and 4 (since 1.18.0, experimental):** on GeForce cards LTX-2.5
decodes in a third of the time with [NVAI-open's own kernels](PERFORMANCE.md#the-decoder-of-ltx-25), and the steps get 7 % shorter in 1080p, with a
LoRA up to 30 %. The same kernels now exist for the RX 7000 and RX 9000. Nobody has measured how fast they are there, because I
have no Radeon: they are compiled for both series and recomputed number by number in an emulator, and the whole path ran
on an RTX 5060 Ti. So your card decides for itself:

![The switch in the menu of the card, here after a passed check on a simulated Radeon](images/radeon-kernels.jpg)

- Before the first LTX-2.5 clip NVAI-open checks every kernel once on the card, in a program of its own (one to two
  minutes; again after a new driver). If one computes wrongly or crashes, everything stays as before.
- The first clip after each start computes a small piece both ways. If ComfyUI's way is faster, it stays with that.
- The menu of the memory display has the switch "Own compute kernels for LTX-2.5" and says below it how the check went.
  "Report a problem" takes its log along. Times with and without are very welcome; the script above takes them with
  `--plan kernels --frames 121` (four clips).

They do not exist on the fallback ROCm 7.2.1: the package that compiles them (Triton) is missing there.

## How it was tested

I have no Radeon, so I recreated the cards on my RTX 5060 Ti:

- **The same program:** stable-diffusion.cpp computed through Vulkan, the same build NVAI-open sets up on Radeons, with
  exactly the calls of the app.
- **Features switched off:** environment variables of ggml switch off what the card class lacks: FP16
  (`GGML_VK_DISABLE_F16`), BF16, matrix units (`GGML_VK_DISABLE_COOPMAT`, `…_COOPMAT2`), 8-bit units
  (`GGML_VK_DISABLE_INTEGER_DOT_PRODUCT`, `…_DOT2`) and Resizable BAR (`GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM`). The log
  confirms it, for example "fp16: 0 | int dot: 0 | matrix cores: none" as on an RX 580.
- **Memory limited:** `--max-vram` frees only as much graphics memory as the card has with the Windows desktop running:
  6.8 GiB for 8 GB cards, 5.3 for 6 GB, 3.5 for 4 GB.
- **The app as a Radeon:** `NVAI_SIMULATE_GPU` (until 1.9.14 `NVAI_SIMULATE_AMD`) reports an RX 580 with 8 GB to the app, with
  the setup note. That way I could check which models it shows, recommends and preselects. The change of cards and the choice
  between several were tested the same way (an Arc Pro B70, a GeForce next to an Arc, two GeForce cards), with real clicks but
  without a real Arc.

For every run I measured the time, the load and power of the card and the graphics memory of the process (with a GPU
monitor that shows each process), system memory and CPU load, plus the memory plan stable-diffusion.cpp logs: what sits on the
card and what in system memory. I looked at every image and video.

What cannot be recreated is AMD's driver, its shader compiler and the compute power. The times are those of the
RTX 5060 Ti; a real card takes longer, roughly in proportion to its compute power: an RX 580 about four times as long,
an RX 5700 XT or Vega 64 about twice as long (estimated).

<details>
<summary>The tests in detail</summary>

1. **The bug from #6 recreated:** Wan 2.1 1.3B with the limits of an RX 580, once without flash attention (as for the
   reporter), once with the fix.
2. **SDXL** at 1024 × 1024 and with a second pass (1344 × 768), each without and with flash attention.
3. **New models:** Z-Image Turbo, FLUX.2 Klein 4B and FLUX 3 Klein at 1024 × 1024, the FLUX models also with a
   reference image (the fisherman from the Z-Image picture in a new scene); Wan 2.2 TI2V 5B with a start image.
4. **Series per class:** Polaris 8 GB and 4 GB (without FP16), RX 5000/Vega 8 GB, 6 GB and 4 GB (with FP16); for video
   8 steps, scaled to 30.
5. **The app itself, offline:** 31 checks on a simulated RX 580 and on NVIDIA: which models are visible, recommended
   and preselected, their features, the stable-diffusion.cpp calls, that restoring and "Recompute face" never take these
   models, and the message when the Vulkan engine is missing.
6. **Start flag from #5:** six card setups (one and two Radeons, no HIP number, CPU mode, NVIDIA, simulation);
   ComfyUI 0.50.0 accepts `--disable-pinned-memory`.

</details>

## Results

- **The bug from #6:** without flash attention, stable-diffusion.cpp put a 9.3 GB compute buffer into system memory,
  the GPU ran at 0–4 %, and no step finished in 8 minutes. With the fix: a 670 MB buffer on the card, GPU at 99 %, a
  2-second video in 16 min.
- **Everything fits:** every recommended model ran entirely on the card in every class, also with 4 GB. When memory is
  tight, stable-diffusion.cpp keeps the weights in system memory and moves them to the card for each step; with the fast
  models and their 4 to 8 steps that costs hardly any time.
- **SDXL** fits even without flash attention; with it, it is 9–15 % faster.
- **The fastest** is FLUX.2 Klein 4B: an image in about 20 s, with a reference image in 32–38 s.
- **Video with sound:** LTX-2.5 runs through Vulkan too. With the limits of an RX 580, 2 seconds at 832 × 480 with sound took 2.5 min, Wan 2.2 TI2V 10 min without sound. It needs about 26 GB of system memory, and its text encoder comes from a gated repository on Hugging Face ([guide](HUGGINGFACE.md)).
- **LTX-2.5 follows the prompt better since 1.9.9:** with stable-diffusion.cpp master-1247 (it scales the timesteps of the
  attention between picture and sound correctly, among other fixes) the same prompt and seed gave one red fox trotting
  through the snow instead of a coyote-like animal with small foxes around it; the sound got distinct crunches in the
  rhythm of the steps and a call, where it was mostly hiss before (seen in the spectrogram). All other models give the
  same pictures as before, pixel for pixel, and are as fast or faster.

  ![LTX-2.5 through Vulkan, same prompt and seed: before a coyote-like animal with small foxes, now one red fox](images/ltx-vulkan-1247-en.jpg)

Times on the RTX 5060 Ti with the limits of the class, per job including the program start, images at 1024 × 1024,
video 2 s at 832 × 480:

| Model | Polaris 8 GB (RX 580) | RX 5000/Vega 8 GB | 6 GB (RX 5600 XT) | 4 GB (RX 5500 XT, 6500 XT) | Polaris 4 GB |
|---|---|---|---|---|---|
| FLUX.2 Klein 4B | 22 s | 21 s | 18 s | 19 s | 22 s |
| with a reference image | 40 s | 32 s | – | – | – |
| Z-Image Turbo | 60 s | 46 s | 43 s | 54 s | 61 s |
| FLUX 3 Klein | 92 s | 65 s | – | – | – |
| with a reference image | 4 min | – | – | – | – |
| SDXL (28 steps) | 60 s | 60 s | 66 s | 65 s | – |
| Wan 2.1 T2V 1.3B (33 frames, 16 fps) | 16 min | 14 min | 13.5 min | 13.5 min | 20.5 min |
| Wan 2.2 TI2V 5B with a start image (49 frames, 24 fps) | 10 min | 12 min | 11.5 min | 11.5 min | – |
| LTX-2.5 with sound (49 frames, 24 fps) | 2.5 min | 2 min | – | – | – |

– not measured. With FP16 (RX 5000, Vega, RX 6500), about half of the video time goes into decoding (see "What can
still get better"); that is why Wan 2.2 TI2V is fastest with the limits of an RX 580. On smaller cards
stable-diffusion.cpp keeps the model in system memory and moves it to the card for each step; with 4 to 8 steps that
costs hardly any time, for video on a Polaris with 4 GB about a quarter more.

![The same limits as an RX 580: SDXL, Z-Image Turbo, FLUX.2 Klein 4B and FLUX 3 Klein, the FLUX models also with a reference image, and Wan 2.2 TI2V 5B](images/cards-compare.jpg)

<details>
<summary>Measurements per run</summary>

Video measured with 8 steps and scaled to 30, except Polaris 8 GB (full runs). "Model sits": where stable-diffusion.cpp kept the weights of the diffusion model; graphics memory: highest value of the process; GPU load: average over the run.

| Class | Model | Steps | total | per step | decoding | model sits | graphics memory | GPU load |
|---|---|---|---|---|---|---|---|---|
| Polaris 8 GB | SDXL | 28 | 60 s | 1.9 s | 4 s | system memory | 5.7 GB | 83 % |
| Polaris 8 GB | FLUX.2 Klein 4B | 4 | 22 s | 4.2 s | 2 s | card | 7.2 GB | 76 % |
| Polaris 8 GB | FLUX.2 Klein 4B + reference | 4 | 40 s | 8.4 s | 2 s | card | 7.2 GB | 88 % |
| Polaris 8 GB | Z-Image Turbo | 8 | 60 s | 6.5 s | 2 s | card | 6.8 GB | 82 % |
| Polaris 8 GB | FLUX 3 Klein | 16 | 92 s | 5.5 s | 2 s | card | 4.5 GB | 95 % |
| Polaris 8 GB | FLUX 3 Klein + reference | 16 | 236 s | 14.4 s | 2 s | card | 6.4 GB | 98 % |
| Polaris 8 GB | Wan 2.1 1.3B | 30 | 975 s | 30.5 s | 51 s | card | 4.7 GB | 94 % |
| Polaris 8 GB | Wan 2.2 TI2V 5B | 30 | 589 s | 16.0 s | 94 s | system memory | 6.5 GB | 96 % |
| Polaris 8 GB | LTX-2.5 with sound | 8 | 147 s | 10.6 s | 7 s | system memory | 7.2 GB | – |
| RX 5000/Vega 8 GB | SDXL | 28 | 60 s | 1.7 s | 6 s | system memory | 6.2 GB | 71 % |
| RX 5000/Vega 8 GB | FLUX.2 Klein 4B | 4 | 21 s | 3.4 s | 3 s | card | 5.2 GB | 64 % |
| RX 5000/Vega 8 GB | FLUX.2 Klein 4B + reference | 4 | 32 s | 6.3 s | 3 s | card | 6.0 GB | 87 % |
| RX 5000/Vega 8 GB | Z-Image Turbo | 8 | 46 s | 4.9 s | 3 s | card | 4.5 GB | 85 % |
| RX 5000/Vega 8 GB | FLUX 3 Klein | 16 | 65 s | 3.7 s | 3 s | card | 3.9 GB | 93 % |
| RX 5000/Vega 8 GB | Wan 2.1 1.3B | 8 | 388 s (→ 30 steps ≈ 14.2 min) | 21.1 s | 206 s | card | 6.8 GB | 93 % |
| RX 5000/Vega 8 GB | Wan 2.2 TI2V 5B | 8 | 478 s (→ 30 steps ≈ 11.9 min) | 10.7 s | 375 s | system memory | 6.4 GB | 94 % |
| RX 5000/Vega 8 GB | LTX-2.5 with sound | 8 | 125 s | 7.6 s | 7 s | system memory | 7.4 GB | – |
| 6 GB | FLUX.2 Klein 4B | 4 | 18 s | 2.9 s | 3 s | system memory | 5.2 GB | 78 % |
| 6 GB | Z-Image Turbo | 8 | 43 s | 4.6 s | 3 s | system memory | 4.5 GB | 92 % |
| 6 GB | SDXL | 28 | 66 s | 2.1 s | 4 s | system memory | 5.3 GB | 76 % |
| 6 GB | Wan 2.1 1.3B | 8 | 371 s (→ 30 steps ≈ 13.6 min) | 20.2 s | 197 s | system memory | 5.6 GB | 92 % |
| 6 GB | Wan 2.2 TI2V 5B | 8 | 444 s (→ 30 steps ≈ 11.3 min) | 10.7 s | 344 s | system memory | 5.6 GB | 95 % |
| 4 GB | FLUX.2 Klein 4B | 4 | 19 s | 3.2 s | 3 s | system memory | 3.8 GB | 71 % |
| 4 GB | Z-Image Turbo | 8 | 54 s | 6.0 s | 3 s | system memory | 3.8 GB | 82 % |
| 4 GB | SDXL | 28 | 65 s | 2.1 s | 3 s | system memory | 3.9 GB | 77 % |
| 4 GB | Wan 2.1 1.3B | 8 | 368 s (→ 30 steps ≈ 13.6 min) | 20.3 s | 194 s | system memory | 3.8 GB | 94 % |
| 4 GB | Wan 2.2 TI2V 5B | 8 | 429 s (→ 30 steps ≈ 11.4 min) | 11.7 s | 321 s | system memory | 3.9 GB | 93 % |
| Polaris 4 GB | FLUX.2 Klein 4B | 4 | 22 s | 4.3 s | 2 s | system memory | 3.9 GB | 74 % |
| Polaris 4 GB | Z-Image Turbo | 8 | 61 s | 7.0 s | 2 s | system memory | 3.8 GB | 84 % |
| Polaris 4 GB | Wan 2.1 1.3B | 8 | 546 s (→ 30 steps ≈ 20.4 min) | 30.9 s | 287 s | system memory | 3.7 GB | 96 % |

</details>

## What can still get better

These points came up in the tests. Most of them are solved now; the rest follows.

| Point | Status |
|---|---|
| Video decoding with FP16 (RX 5000, Vega) 3 to 6 times slower: the fast convolution of stable-diffusion.cpp fails its own check there, it takes a slower path | solved: NVAI-open now switches the fast convolution on for video. With the limits of an RX 5000, decoding took 48 instead of 201 s and the picture stayed the same (PSNR 44 dB). If a real card shows broken pictures, please report it |
| Wan 2.2 TI2V turns moving figures blurry, even with calm motion (832 × 480) | solved: it now computes with flow shift 8 like ComfyUI's template, and a running dog stayed sharp (with the old value 3 its legs smeared). The trained size 1280 × 704 looks a little more natural but takes 2.6 times as long |
| Z-Image Turbo cuts off heads | solved: name the framing and ask for space above the head ("medium shot from the waist up, his whole head inside the frame with space above it"). With it the whole head was in 4 of 4 images, without it in none; the portrait format alone did not help. The tip is under the model choice |
| FLUX 3 Klein with a reference image takes 4 min | not possible for now: stable-diffusion.cpp brings every reference to about 1 MP by itself, a smaller one too, and setting it differently is no longer offered there. The fast choice with a reference image stays FLUX.2 Klein 4B (40 s) |
| SDXL with flash attention always on (9–15 % faster) | waiting for numbers from a real Radeon |
| The text encoder for Wan takes 6.4 GB of system memory | solved: Wan 2.2 TI2V now loads it as GGUF (Q4_K_M, 3.7 GB), and Wan 2.1 uses it too once it is there. In a test with Wan 2.1 the system memory went down from 7.2 to 4.4 GB at the same speed, and the videos were just as good |
| Cards with 4 GB fetch the weights from system memory for each step | not needed: per the measurements above they lose hardly any time (FLUX.2 Klein 4B 19 instead of 21 s, Wan 2.1 13.6 instead of 14.2 min) |
| Radeons with ROCm and 8 GB (RX 6600, RX 7600): the INT8 models do not fit into graphics memory | solved: they also get the GGUF models, which compute through Vulkan; everything else stays with ROCm |
| Restoring, "Recompute face", masks and extending with the new models | planned |
| Time estimates on these cards only after the first own run | solved: a rough time from the measurements above, scaled by the card's compute power, until your own runs count |
| RX 9060 XT with ROCm, measured by a tester (NVAI-open 1.8.1, INT8 attention on): LTX-2.5 at 1280 × 704, 5 s with sound, 409 s per job (in ComfyUI 349 s: sampling about 73 s, decoding about 212 s); Wan 2.2 A14B at 1280 × 720, 5 s, 489 s; no crash | since 1.8.3 the time estimates for this card use these numbers (before: LTX-2.5 235 s, Wan about 890 s) |
| Decoding LTX-2.5 takes half of the job on RDNA 4: ComfyUI's flash attention check fails there, so the diffusion decoder uses slower attention | since 1.18.0 with [own compute kernels](#own-kernels-radeon) that do without this attention; not measured on a Radeon yet, numbers are welcome |
| Voices from a recording (Chatterbox) and most of the Audio area stop on a Radeon with ROCm: `miopenStatusUnknownError` or `hipErrorInvalidValue` | solved in 1.9.10: these parts now compute without MIOpen, and without flash attention where it fails. If a card still cannot do a step, the voice is computed on the processor (20–30 s per take instead of about 5 s on an RTX 5060 Ti). Numbers from a Radeon are welcome |
| INT8 attention on a Radeon: no proof that the kernel ran | solved in 1.8.3: every result counts the kernel's calls (`int8_attention_check`); if the kernel fails, the job continues with PyTorch attention and names the reason |
| 1080p on a 16 GB Radeon | not safe yet (one run crashed Windows at 66 %, the PC was overclocked then); if you try: Fast decoding, Standard instead of DFR, at most 4 s, save your work first |
| A video through Vulkan got 7 GB of graphics memory, even on a card with 32 GB | solved in 1.9.15: the limit follows the free memory and can be set by hand ([Graphics memory through Vulkan](#graphics-memory-through-vulkan)) |
| LTX-2.5 with sound through Vulkan stopped at the very end with "WebM audio encoding requires FFmpeg" (1.9.9 to 1.9.14, on computers without `ffmpeg`) | solved in 1.9.15: NVAI-open saves the video itself. Until you update, installing ffmpeg helps |
| Intel Arc: the engine's fast attention kernel for Intel only works with a mask, and image and video models compute without one, so attention runs through a slow general kernel | open: it has to be solved in the engine. PyTorch for Intel (XPU) would be faster; it is not built in yet |
| Real cards: RX 580, RX 5700 XT, RX 9060 XT, Intel Arc | reports welcome, easiest with "Report a problem" in the app |

Two of the solved points, before and after (RX 580 limits on the RTX 5060 Ti):

![Wan 2.2 TI2V through Vulkan, the same running dog: flow shift 3 up to 1.4.0, flow shift 8 since 1.5.0](images/ti2v-shift.jpg)

![Z-Image Turbo: without the framing the head is cut off, with framing and space above the head it is whole](images/zimage-framing.jpg)
