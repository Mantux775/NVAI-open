# Older Radeons, older GeForce cards and Intel cards: Vulkan (experimental)

[Deutsch](de/DIRECTML.md)

AMD's PyTorch for Windows (ROCm) does not support Vega, Radeon VII or Polaris (RX 400/500) and has supported the Radeon
RX 5000 only recently; for Intel Arc there is a PyTorch of its own (XPU), which NVAI-open does not use yet. Since 0.5.35
NVAI-open computes on these cards through **Vulkan**, which all of them speak: images and videos with **stable-diffusion.cpp**,
sound and the narrator voice with **audio.cpp**. Both are small programs without PyTorch. On the RX 5000 and
RX 6500/6400, ComfyUI with ROCm can be chosen instead since 0.5.38
([details](INSTALL.md#amd-radeon-and-several-graphics-cards-experimental)). This is experimental: the timings below come from an NVIDIA
card limited to what an 8 GB card gets, partly with its matrix units switched off like on an RX 5700 XT; only the
DirectML row comes from a real RX 5700 XT. On that card Vulkan has run in
[issue #3](https://github.com/Mantux775/NVAI-open/issues/3) since 0.5.37, the best way in the tests so far, without
timings yet. Reports there help a lot.

Since 1.9.16 GeForce GTX 900 and 1000 (and Titan X, Xp and V) take the same way, because today's PyTorch no longer
supports them, and a GTX 16 computes images and videos through Vulkan, sound and speech with CUDA. That has only been
recreated so far, not tried on a real card.

## Why DirectML is gone

0.5.33 and 0.5.34 computed images and sound through DirectML. On a real RX 5700 XT, the reporter of issue #3 measured
an image with Pony Diffusion V6 XL, a LoRA, 1344 × 768 and the second pass: 5 min 40 s to 6 min 7 s per image, five
times in a row. The same job on the comparison card:

| Same job (SDXL, 1344 × 768, 28 steps, second pass) | Time |
|---|---|
| RX 5700 XT, DirectML (issue #3) | 5:40 to 6:07 min |
| Comparison card, DirectML | 166 s |
| Comparison card, Vulkan without matrix units | 100 s |
| Comparison card, Vulkan | 40 s |

On the RX 5700 XT that suggests about 3.5 minutes instead of 6 through Vulkan. Vulkan now runs on the card from issue
#3 and was fast there, Stable Audio 3 especially; timings are still missing.
Besides that, DirectML could not do video at all, needed a second Python environment with the old PyTorch 2.4.1 and
patches inside ComfyUI that any ComfyUI update could break. Vulkan is two programs with pinned checksums, and it brings
Intel cards along instead of leaving them on the processor.

## Setup

Install NVAI-open as usual, also over an older version. The setup recognises the card, downloads stable-diffusion.cpp
(28 MB) and audio.cpp (58 MB), and checks that Vulkan sees a graphics card of its own; integrated graphics stay on the
processor. The DirectML environment of 0.5.33 and 0.5.34 is removed. The top bar then says "Vulkan (experimental)", and
hovering over it explains what that means.

![The top bar with "Vulkan (experimental)" and its explanation](images/vulkan-bar.jpg)

If Vulkan does not see the card, NVAI-open computes on the processor as before; the top bar then says "Running on the
CPU". "Repair NVAI-open" in the Start menu sets everything up again.

The setups of 0.5.34 to 0.5.36 never set up the Vulkan engines, whatever the card: Windows PowerShell 5.1 stopped at the
first line of the device list, so everything computed on the processor. Since 0.5.37 the setup reads the list properly.
If it still cannot set the engines up (no connection, say), NVAI-open downloads them itself on the next start, checks the
card the same way and shows the progress under Models → Your hardware.

## Which models

Generate and the Studio pick the models that run on the card by themselves, with sizes that fit the card. Under
"Models" they are marked as recommended, and every other model says why it does not run.

- **Images:** FLUX.2 Klein 4B (fast, text, reference images: so also "a person from a photo") and Z-Image Turbo (the
  most photorealistic, text), both Apache-2.0; also FLUX 3 Image Klein (the most detail; recommended from 15 GB of graphics memory, slow on smaller cards) and the SDXL models
  (Juggernaut XL v9, RealVisXL V5.0, SDXL base, Pony V6 XL, Illustrious XL, NoobAI XL). The three new ones come as GGUF and so fit cards
  without FP16 and without 8-bit units. SDXL takes LoRAs, a start image, masks, extending and the second pass, the FLUX
  models take reference images; masks and extending do not work with them yet.
- **Video:** LTX-2.5 with sound (GGUF, from 32 GB of system memory, text encoder from a gated repository: [guide](HUGGINGFACE.md)), 2 s in about 2.5 min with the limits of an RX 580, the fastest video model on these cards. Wan 2.1 T2V 1.3B, preset to 832 × 480 and 2 s, marked as slow. Wan 2.2 TI2V 5B (GGUF) takes a start image
  and is even faster; with flow shift 8 moving figures stay sharp. Since 0.5.36 also Wan 2.1 VACE 1.3B, which puts the
  character of a reference image into the scene of the prompt.
- **Sound:** Stable Audio 3 Small SFX (Vulkan) for sound effects, Stable Audio 3 Medium (Vulkan) for music.
- **Narrator voice:** Qwen3-TTS, from a description or from a recording, with the same model as on NVIDIA.
- **Not yet:** Qwen-Image, Krea 2 and MOSS-Image (their versions here need NVIDIA's or ROCm's kernels), restoring photos, "Recompute face" and "Expand prompt" (all three run through ComfyUI) and 3D, which needs an NVIDIA card.

![Models page: Juggernaut XL and Stable Audio 3 (Vulkan) recommended, Qwen-Image not for this card](images/vulkan-models.jpg)

## Video through Vulkan

DirectML's plugin for PyTorch only handled tensors with up to five dimensions, and video models need more in a few
places: Wan 2.1 rebuilds its frames in eight. stable-diffusion.cpp computes directly through Vulkan, with the same model
files as ComfyUI (Wan 2.1 T2V 1.3B with its text encoder and VAE). How much of it stays on the card depends on the free
graphics memory: NVAI-open works out a limit before every video, and you can set your own
([Graphics memory through Vulkan](CARDS.md#graphics-memory-through-vulkan)). What does not fit waits in system RAM. Wan 2.1 VACE 1.3B (since 0.5.36) takes a reference image as well; it encodes its context in
tiles, otherwise the VAE would need about 10 GB for it.

The video model computes its attention with flash attention. Without it, the attention of a 2-second clip at 832 × 480
alone needs about 9 GB, more than an 8 GB card has, and stable-diffusion.cpp moves that part to the processor.

![Somi grins with shark teeth in a moonlit graveyard, black ink with blue ears](images/vulkan-somi.gif)

<sub>Somi, the rabbit from our short film, in a moonlit graveyard: Wan 2.1 VACE 1.3B through Vulkan with Somi from his
own dataset as the reference image, 3 s at 832 × 480 in 7 minutes on the comparison card.</sub>

## Measured on the same card

An RTX 5060 Ti 16 GB, limited to the memory Windows gives an 8 GB card (7.7 GB); "without matrix units" switches off the
units an RX 5700 XT does not have. Times per job, including loading the model. All models per card class, from the
RX 580 to 4 GB cards, and how they were tested: [CARDS.md](CARDS.md).

| Job | CUDA | DirectML (until 0.5.34) | Vulkan | Vulkan without matrix units |
|---|---|---|---|---|
| SDXL (Juggernaut XL v9), 1024 × 1024, 28 steps | 16 s | 83 s | 22 s | 57 s |
| SDXL, 1344 × 768, second pass | – | 166 s | 40 s | 100 s |
| Wan 2.1 T2V 1.3B, 832 × 480, 33 frames (2 s) | 117 s | stops | 194 s | 975 s, also without FP16 like an RX 580 |
| Sound effect, 6 s (Stable Audio 3 Small SFX) | – | – | – | 8 s |
| Music, 30 s (Stable Audio 3 Medium) | 6 s | 16 s | – | 8 s |
| Narrator voice, about 7 s (Qwen3-TTS) | – | – | – | 21 s |

![Somi with his shark grin in an endless banquet hall, and waving from a moonlit graveyard, black ink with blue ears](images/vulkan-somi-sdxl.jpg)

<sub>Somi from his own dataset stays exactly as he is; through Vulkan, Juggernaut XL paints only the scene around him,
with a mask: a banquet hall for one and a graveyard by moonlight, about 30 s each on the comparison card.</sub>

## stable-diffusion.cpp on NVIDIA too

Since 0.5.35 you choose what computes images and videos, under **Models → Your hardware** or with a click on the
memory bar at the top. **Auto** keeps the fastest way for the card: ComfyUI on NVIDIA and on Radeons with ROCm,
stable-diffusion.cpp through Vulkan on the cards above. On an NVIDIA card stable-diffusion.cpp can compute as well,
through CUDA or Vulkan. It then takes the SDXL models and Wan 2.1 T2V 1.3B; everything else, and jobs with ControlNet,
reference images or video LoRAs, stay with ComfyUI. The program downloads on the first switch: 30 MB for Vulkan, about
1 GB for CUDA with its runtime. Only what runs on the card is offered: no CUDA on a Radeon, no ComfyUI on a card without
CUDA or ROCm.

![The memory bar opens the engine choice: Auto, ComfyUI or stable-diffusion.cpp, and CUDA or Vulkan](images/engine-choice.jpg)

| Job (RTX 5060 Ti 16 GB, model loading included) | ComfyUI | sd.cpp CUDA | sd.cpp Vulkan |
|---|---|---|---|
| SDXL (Juggernaut XL v9), 1024 × 1024, 28 steps | 14–16 s | 23 s | 21 s |
| Wan 2.1 T2V 1.3B, 832 × 480, 33 frames (2 s) | 122–128 s | 168 s | 145 s |

<sub>Vulkan measured again with 1.9.15 (before: 23–24 and 182 s), CUDA with 0.5.35.</sub>

On NVIDIA, ComfyUI stays the fastest. stable-diffusion.cpp is there to compare, and through Vulkan an NVIDIA card shows
how a job runs on a Radeon or Intel card.

## How it works

- Each image or video is one run of stable-diffusion.cpp (`external\sdcpp\sd-cli.exe`) with the model files from the
  model list. Large images decode in one piece when the card has room for it, otherwise in tiles: 1728 × 960 takes 5 GB and
  1.4 s in one piece, 3.1 s in tiles.
- Videos are saved as MP4 plus a lossless copy for editing, like on NVIDIA. **NVAI-open 1.9.9 to 1.9.14 needed an `ffmpeg` in
  the search path for LTX-2.5 with sound**; without it the job stopped at the very end with "WebM audio encoding requires
  FFmpeg". Since 1.9.15 no `ffmpeg` is needed, and the picture is
  saved more sharply: 41 instead of 39 dB in the MP4, and the copy is almost what the engine computed (50 dB).
- Sound and voice are one run of audio.cpp (`external\audiocpp\audiocpp_cli.exe`). Music and sound effects go into the
  history as MP3 with peaks at most −1 dB, like on NVIDIA.
- ComfyUI stays on the processor for prompt expansion and the audio tools.
- On a machine with integrated graphics plus a card, both engines compute only on the card.
- The logs are `sdcpp.log` and `audiocpp.log` in the data folder, and "Report a problem" includes them.
- The environment variables `NVAI_SDCPP_ENGINE=0` and `NVAI_AUDIOCPP_ENGINE=0` switch the engines off.
