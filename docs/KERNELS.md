**English** · [Deutsch](de/RECHENKERNE.md)

# Compute kernels for LTX-2.5: technical guide

How the kernels work that decode LTX-2.5 in a third of the time, how to use them in a plain ComfyUI, and what to watch out for when you write your
own. A kernel is a small program that runs directly on the graphics card, thousands of times in parallel. If you would like to see it in pictures first:
[the same in 12 simple slides](https://mantux775.github.io/NVAI-open/decoder/).

**The code** (MIT license):

- [nvai_ltx_decode.py](../server/nvai/comfy_nodes/nvai_ltx_decode.py): the decoder of LTX-2.5, which this guide is about
- [nvai_ltx_fast.py](../server/nvai/comfy_nodes/nvai_ltx_fast.py): the steps of LTX-2.5
- [nvai_image_fast.py](../server/nvai/comfy_nodes/nvai_image_fast.py): the steps of Krea 2, Qwen-Image and FLUX 3

**Test computer:** Core i7-14700K, 64 GB DDR4-3200 (3600 for the times in the plain ComfyUI), GeForce RTX 5060 Ti 16 GB (PCIe 5.0 x8), GeForce RTX 4060 8 GB (PCIe 4.0 x4), Windows 11,
driver 621.47, ComfyUI 0.50.0, PyTorch 2.14.1 with CUDA 13.0, Triton 3.8.0.

On this page: [Use them in a plain ComfyUI](#use-them-in-a-plain-comfyui) · [What the decoder does](#what-the-decoder-does) ·
[The four kernels](#the-four-kernels) · [Results](#results) · [How it checks itself](#how-it-checks-itself) · [On a Radeon](#on-a-radeon) ·
[If you write your own](#if-you-write-your-own)

## Use them in a plain ComfyUI

They are normal ComfyUI nodes and need nothing else from this repository. I followed these steps in an empty ComfyUI before I wrote them down.

**You need:**

| | |
|---|---|
| Graphics card | NVIDIA from RTX 30 on. I tested an RTX 5060 Ti and an RTX 4060, and there is [a report from an RTX 3050](#a-report-from-an-rtx-3050). Radeons are [further below](#on-a-radeon) |
| ComfyUI | 0.50 with PyTorch 2.14 and CUDA 13.0. ComfyUI writes both versions into its log when it starts |
| System | tested on Windows 11, not on Linux |
| Memory | 64 GB in my computer, I didn't test less |

### Step 1: Triton

Triton translates the kernels for your card (53 MB, MIT license).

| Your ComfyUI | Command |
|---|---|
| Portable, in the folder `ComfyUI_windows_portable` | `.\python_embeded\python.exe -m pip install triton-windows==3.8.0.post29` |
| Desktop app, tab **Terminal** of your build | `pip install triton-windows==3.8.0.post29` |
| Your own venv, switched on | `pip install triton-windows==3.8.0.post29` |
| Linux | nothing, Triton comes with PyTorch |

**Portable only:** its Python lacks two folders that Triton needs. Download [python_3.13.2_include_libs.zip](https://github.com/woct0rdho/triton-windows/releases/download/v3.0.0-windows.post1/python_3.13.2_include_libs.zip) (0.6 MB) from the page of triton-windows and
unpack `include` and `libs` into `python_embeded`. That fits Python 3.13, which the portable version has. For another Python take
[the file with its number](https://github.com/woct0rdho/triton-windows/releases/tag/v3.0.0-windows.post1).

The Triton version has to match PyTorch: 3.8 belongs to PyTorch 2.14, 3.7 to 2.12 and 2.13, 3.9 to 2.15. I tested 3.8 with 2.14.1.

### Step 2: the code

Put these files into `ComfyUI/custom_nodes`, directly, without a folder of their own:

| File | For | Needs |
|---|---|---|
| [nvai_ltx_decode.py](../server/nvai/comfy_nodes/nvai_ltx_decode.py) | LTX-2.5, decoding | nothing else |
| [nvai_ltx_fast.py](../server/nvai/comfy_nodes/nvai_ltx_fast.py) | LTX-2.5, the steps | nothing else |
| [nvai_image_fast.py](../server/nvai/comfy_nodes/nvai_image_fast.py) | Krea 2, Qwen-Image, FLUX 3 | `nvai_ltx_fast.py` in the same folder |

Open a file and click **Download raw file** (the arrow at the top right). Or let the command line do it, in the folder `ComfyUI\custom_nodes`:

```
curl.exe -L -O https://raw.githubusercontent.com/Mantux775/NVAI-open/main/server/nvai/comfy_nodes/nvai_ltx_decode.py
curl.exe -L -O https://raw.githubusercontent.com/Mantux775/NVAI-open/main/server/nvai/comfy_nodes/nvai_ltx_fast.py
curl.exe -L -O https://raw.githubusercontent.com/Mantux775/NVAI-open/main/server/nvai/comfy_nodes/nvai_image_fast.py
```

### Step 3: the models

If LTX-2.5 already runs in your ComfyUI, you have everything. Otherwise these files go into `ComfyUI/models`:

| Folder | File | Size |
|---|---|---|
| `diffusion_models` | RTX 50: [ltx-2.5-22b-distilled-transformer-nvfp4](https://huggingface.co/Lightricks/LTX-2.5/resolve/main/diffusion_models/ltx-2.5-22b-distilled-transformer-nvfp4.safetensors) | 18.7 GB |
| | RTX 30 and 40: [ltx-2.5-22b-distilled-transformer-comfy-int8-convrot](https://huggingface.co/Lightricks/LTX-2.5/resolve/main/diffusion_models/ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors) | 21.5 GB |
| | or smaller: [ltx-2.5-22b-distilled-transformer-w4a8](https://huggingface.co/neuregex/LTX-2.5-w4a8-comfy/resolve/main/diffusion_models/ltx-2.5-22b-distilled-transformer-w4a8.safetensors) | 12.5 GB |
| `text_encoders` | [gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot](https://huggingface.co/Lightricks/LTX-2.5/resolve/main/text_encoders/gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors) | 15.4 GB |
| `vae` | [ltx-2.5-video-vae-bf16](https://huggingface.co/Lightricks/LTX-2.5/resolve/main/vae/ltx-2.5-video-vae-bf16.safetensors), the decoder kernels are made for this file | 1.5 GB |
| `vae` | [ltx-2.5-audio-vae-bf16](https://huggingface.co/Lightricks/LTX-2.5/resolve/main/vae/ltx-2.5-audio-vae-bf16.safetensors) | 0.4 GB |
| `latent_upscale_models` | [ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0](https://huggingface.co/Lightricks/LTX-2.5/resolve/main/latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors), for the second pass | 1.0 GB |

LTX-2.5 is free below 10 million dollars of revenue a year. Most of its files are behind a login: make an account at Hugging Face and accept the license on
[the page of LTX-2.5](https://huggingface.co/Lightricks/LTX-2.5) first.

<details>
<summary><b>Files for pictures: Krea 2, Qwen-Image-2512 and FLUX 3</b></summary>

`NVAIImageFast` gains most with NVFP4 files on an RTX 50. INT8 files of Krea 2 and Qwen-Image also work from RTX 30 on. With FP8 files there is little to gain:
Qwen-Image-Edit 2511 took 1.80 instead of 1.92 s per step on the RTX 5060 Ti. ComfyUI's template for Krea 2 loads an FP8 file, so pick another one there.

| Model | `diffusion_models` | `text_encoders` | `vae` |
|---|---|---|---|
| Krea 2 Turbo | [krea2_turbo_nvfp4](https://huggingface.co/Comfy-Org/Krea-2/resolve/main/diffusion_models/krea2_turbo_nvfp4.safetensors) (7.7 GB) or [krea2_turbo_int8_convrot](https://huggingface.co/Comfy-Org/Krea-2/resolve/main/diffusion_models/krea2_turbo_int8_convrot.safetensors) (13.5 GB) | [qwen3vl_4b_int8_convrot](https://huggingface.co/Comfy-Org/Krea-2/resolve/main/text_encoders/qwen3vl_4b_int8_convrot.safetensors) (4.9 GB) | [qwen_image_vae](https://huggingface.co/Comfy-Org/Krea-2/resolve/main/vae/qwen_image_vae.safetensors) (0.3 GB) |
| Qwen-Image-2512 | [qwen-image-2512-nvfp4-v2](https://huggingface.co/Hippotes/Qwen-Image-2512-quants/resolve/main/qwen-image-2512-nvfp4-v2.safetensors) (14.9 GB) or [qwen-image-2512-int8-tensorwise](https://huggingface.co/LAXMAYDAY/Qwen-Image-2512-int8-tensorwise/resolve/main/qwen-image-2512-int8-tensorwise.safetensors) (20.6 GB) | [qwen_2.5_vl_7b_fp8_scaled](https://huggingface.co/Comfy-Org/Qwen-Image_ComfyUI/resolve/main/split_files/text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors) (9.4 GB) | [qwen_image_vae](https://huggingface.co/Comfy-Org/Qwen-Image_ComfyUI/resolve/main/split_files/vae/qwen_image_vae.safetensors) (0.3 GB) |
| FLUX 3 Image Klein | `flux3-image-klein-nvfp4` (5.3 GB) from [its page](https://huggingface.co/black-forest-labs/flux-3-image-klein-comfy), with login | `qwen3vl_4b_int8_convrot` (4.9 GB), same page | `flux2-vae` (0.3 GB), same page |

Krea 2 is free below 1 million dollars of revenue a year, FLUX 3 Klein below 5 million, Qwen-Image is Apache-2.0.

</details>

### Step 4: try it

1. Restart ComfyUI.
2. Download the example workflow [ltx25_kernels.json](workflows/ltx25_kernels.json) the same way and drag the file into the ComfyUI window. It makes 5 seconds
   with sound in 1280 × 704, the kernels are the two green nodes.
3. On an RTX 30 or 40 pick your file under "Load Diffusion Model". Then press **Run**.

[![The example workflow in ComfyUI with the two kernel nodes in green](images/kernels-workflow.jpg)](images/kernels-workflow.jpg)

The log of ComfyUI tells you whether the kernels compute. It is partly in German:

| In the log | Means |
|---|---|
| `NVAILTXFast: Probe fp4 … 42.1 dB` | the steps passed their check against ComfyUI |
| `NVAILTXDecode: Probe 65.3 dB` | the decoder passed its check |
| `NVAILTXDecode: 121 Bilder 1280x704, schneller Weg` | the decoder kernels compute this clip ("fast way") |
| `NVAILTXFast: 3520 Punkte, ComfyUI rechnet wie bisher` | normal: the first pass of a small clip stays with ComfyUI, because it is as fast there |

The very first clip takes about 15 seconds longer, because Triton translates the kernels. After that they are ready.

### Step 5: put them into your own workflow

| Node | Where it goes | For |
|---|---|---|
| `NVAILTXDecode` | instead of "VAE Decode" or "VAE Decode (Tiled)", with `ltx-2.5-video-vae-bf16.safetensors`; leave its settings as they are (768, 128, 0) | LTX-2.5 |
| `NVAILTXFast` | after the LoRAs, the last one before the guider | LTX-2.5 |
| `NVAIImageFast` | after the LoRAs, the last one before the sampler or guider | Krea 2, Qwen-Image, FLUX 3 |

Double-click an empty spot and type the name to find them. The list shows longer names, for example "LTX blocks with fewer trips to memory".

In ComfyUI's own template "Text to Video (LTX-2.5)" everything sits inside one node: open it with a double-click, lead "Load Diffusion Model" through
`NVAILTXFast` to **both** guiders, and put `NVAILTXDecode` in place of "VAE Decode (Tiled)".

Two nodes that are already part of ComfyUI 0.50 help on top. Both belong between the model loader and the LoRAs, and the example has them too:

| Node | Setting | What it does |
|---|---|---|
| `ModelAttentionBackend` | "comfy kitchen attention" | attention in INT8 |
| `BlockSparseAttention` | "spark-attn", 20 % | leaves out attention that hardly counts, from 12,288 points on |

Measured that way, without the rest of NVAI-open (RTX 5060 Ti, DDR4-3600, NVFP4 files, model already loaded):

| | plain | with the kernels | plus both attention nodes |
|---|---|---|---|
| LTX-2.5, 1280 × 704, 5 s with sound, two passes | 65.9 s | 50.3 s | **36.6 s** |
| Krea 2 Turbo, 1024 × 1024, 8 steps | 15.2 s | **9.6 s** | not measured |

#### A report from an RTX 3050

Sent in by a user, not measured by me: an RTX 3050 with 8 GB and 64 GB of RAM, LTX-2.3 with the VAEs and the upscaler of LTX-2.5, a clip of 28 seconds
in 1280 × 720 at 24 frames per second.

| | Time |
|---|---|
| First stage, 8 steps | 5 min |
| Second stage, up to 1280 × 720 | 4:30 min |
| Decoding | 2:10 min |
| All three | about 12 min |
| The same workflow before, without the kernels | 30 min, most of it in the second stage |

It is the first report from an RTX 30, and the first with LTX-2.3. I only tested LTX-2.5 myself.

### If it doesn't work

If something doesn't fit, ComfyUI computes as usual, so you always get your clip. The log names the reason:

| In the log | Reason | What helps |
|---|---|---|
| `Triton fehlt` | no Triton in this Python | step 1, with the Python of your ComfyUI |
| `CalledProcessError … tcc.exe` | the folders `include` and `libs` are missing | step 1, the part for the portable version |
| `nur auf NVIDIA ab RTX 30` | the card is too old or not from NVIDIA | |
| `kein LTX-2.x mit Ton` | `NVAILTXFast` got another model | put it behind the LTX-2.5 loader |
| `Speicher reichte für den schnellen Weg nicht` | not enough free graphics memory. It tries once more in smaller pieces, then ComfyUI takes over | close other programs that use the card |
| nothing with `NVAI` at all | the files are not in `custom_nodes`, or the nodes are not in the workflow | steps 2 and 5 |

**Slower than in the table?** Many Intel processors of the 12th to 14th generation have big and small cores, and Windows sometimes puts ComfyUI on the small
ones. With my i7-14700K the example then takes 45 instead of about 37 s. Open the Task Manager, tab **Details**, right-click `python.exe`, **Set affinity**,
and leave only the big cores ticked: CPU 0 to 15 with 8 big cores, CPU 0 to 11 with 6. It lasts until you close ComfyUI.

**With and without:** select `NVAILTXFast` or `NVAIImageFast` and press Ctrl+B to skip it, and switch `own_kernels` off in `NVAILTXDecode`. Or start
ComfyUI with the environment variable `NVAI_LTX_FAST=0` (decoder), `NVAI_LTX_BLOCKS=0` (steps of LTX-2.5) or `NVAI_IMAGE_FAST=0` (pictures). To remove the
kernels, delete the three files. In NVAI-open it is one tick in the advanced settings: "Own compute kernels (Triton)".

## What the decoder does

Decoding turns the compressed numbers of the model into pixels. In a clip of 5 seconds in 1080p it took 70 of 188 seconds, as long as the whole second
pass.

The decoder of LTX-2.5 is a small diffusion model of its own. Stages 1 to 4 enlarge the compressed video step by step, stage 5 paints the picture. It has
8 blocks and 16 million points (one point is 4 × 4 pixels), and every point looks at its 11 × 11 × 11 neighbors in space and time, that is 1,331. Stage 5
took 95 % of the decoding time, so it is the only one I wrote anew.

One block does five things:

1. add the map from stage 4 to x
2. normalize x, compute query, key and value, rotate query and key by position
3. attention over the 1,331 neighbors
4. one matrix, add the result to x
5. normalize, a gated MLP that is four times as wide inside, add the result to x

ComfyUI runs this as many separate operations. Each of them reads its input from the graphics memory and writes its result back.

## The four kernels

They are written in [Triton](https://github.com/triton-lang/triton), about 140 lines of Python, and compute the same as ComfyUI's block:

| Kernel | What it does in one pass |
|---|---|
| `fast_add` | matrix, bias, add to x |
| `fast_head` | normalize, scale, shift, matrix, normalize per head, rotate |
| `fast_attention` | the attention of 64 points at once |
| `fast_mlp` | normalize, both gate matrices, SiLU, matrix back, add to x |

`fast_add` is the simplest one and already shows the principle:

```python
@triton.jit
def fast_add(a_ptr, w_ptr, b_ptr, x_ptr, N, D: tl.constexpr, A: tl.constexpr, KS: tl.constexpr, M: tl.constexpr):
    """x += a @ W + b, each group computes M points and A outputs"""
    r = tl.program_id(0).to(tl.int64) * M + tl.arange(0, M)      # the points of this group
    inside = (r < N)[:, None]
    j = tl.program_id(1) * A + tl.arange(0, A)                   # its outputs
    e = tl.arange(0, KS)
    y = tl.zeros((M, A), dtype=tl.float32)                       # the sum, in FP32
    for ks in range(0, D, KS):                                   # KS inputs at a time
        a = tl.load(a_ptr + r[:, None] * D + ks + e[None, :], mask=inside, other=0.0).to(tl.float32).to(tl.float16)
        w = tl.load(w_ptr + (ks + e[:, None]) * D + j[None, :])
        y += tl.dot(a, w, out_dtype=tl.float16).to(tl.float32)   # 64 products in FP16, then into the FP32 sum
    p = x_ptr + r[:, None] * D + j[None, :]
    x = tl.load(p, mask=inside, other=0.0).to(tl.float32) + y + tl.load(b_ptr + j)[None, :]
    tl.store(p, x.to(x_ptr.dtype.element_ty), mask=inside)       # x is read and written once

fast_add[(N // 64 + 1, D // 256)](a, weight, bias, x, N, D=256, A=256, KS=64, M=64, num_warps=8)
```

ComfyUI writes the result of the matrix to the graphics memory and reads it again to add it to x. Here it never leaves the chip. Four ideas are behind the
time the kernels save:

**1. Fetch together.** 64 points in a cube of 4 × 4 × 4 have almost the same neighbors. One by one they would read 64 × 1,331 = 85,184 of them, together they
read one box of 14 × 14 × 14 = 2,744. That is 31 times less. A mask makes sure that every point still uses only its own 1,331, so the result stays the same.

**2. Keep it on the chip.** Inside the MLP every point is 1,024 values wide. For the whole clip that is 32 GB per block, only to be written and read again. In
`fast_mlp` a group of 128 points computes this layer piece by piece. The attention does the same: it keeps a running maximum for the softmax, so the large
table of weights is never stored.

**3. Add up in FP16, but carefully.** GeForce cards add up products in FP16 about twice as fast as in FP32 (95 instead of 47 to 51 TFLOPS on the RTX 5060 Ti).
But FP16 ends at 65,504 and is less exact. So the inputs are normalized first, at most 64 products are added up in FP16, and these parts in FP32.

**4. Work in slices.** Query, key and value are only kept for 8 frames and their neighbors (18 frames in a ring), not for all 121. That halves the memory. The
tiles can be larger, and less is computed twice at their edges.

`NVAILTXDecode` also decodes the clip in one piece over time. "VAE Decode (Tiled)" cuts it into blocks of 64 frames by default, and at these cuts faces and
fine details jump a little.

## Results

The decoder alone, 121 frames in 1920 × 1088:

| | ComfyUI 0.50 | with the kernels | graphics memory |
|---|---|---|---|
| RTX 5060 Ti, 16 GB | 69.1 s | **23.4 s** | 12.8 GB |
| RTX 4060, 8 GB | 130.5 s | **44.1 s** | 6.3 GB |

**Accuracy:** compared with an exact calculation in FP32 on three pieces of a clip, ComfyUI reaches 62.3, 64.0 and 63.4 dB, the kernels 63.3, 64.0 and
64.3 dB. The largest difference in a color value is 3 of 255.

The steps of the models got the same treatment. How that works, and all the measurements: [What makes NVAI-open fast](PERFORMANCE.md#the-blocks-of-ltx-25).

## How it checks itself

- The first clip after a start decodes a small piece both ways. If they don't agree to at least 45 dB, ComfyUI's way takes over.
- Every tile is checked for infinite numbers.
- If the graphics memory runs short, the tiles get smaller. If that isn't enough either, ComfyUI's way computes.

## On a Radeon

The four kernels also exist for the RX 7000 and RX 9000 (RDNA 3 and 4). I have no Radeon: they are compiled for these cards and recomputed in an emulator,
and nobody has timed them on a real card yet. Two things differ from a GeForce:

- A group has 64 KB of shared memory instead of about 100 KB, so the kernels come in smaller shapes.
- Windows resets the graphics driver when a single launch computes for too long, so every launch stays short.

There the node only starts after a check on the card itself: [radeon_kernels.py](../server/workers/radeon_kernels.py) runs every kernel, compares it with the
exact result, looks for the fastest shape and writes that down. Without this file ComfyUI's way computes. NVAI-open runs the check by itself before the first
LTX-2.5 clip ([how it works, and the switch](CARDS.md#own-kernels-radeon)), for a plain ComfyUI there is no finished way yet.

If you have such a card, your times with and without the kernels would help a lot, [here as an issue](https://github.com/Mantux775/NVAI-open/issues).

## If you write your own

- **Measure first**, down to the single operation (`torch.profiler`). In the blocks of LTX-2.5 only a good half of the time went into matrices and attention,
  the rest was small steps in between.
- **Test inputs are not enough.** My recorded inputs never went over the limit of FP16, the first real picture did. Take the largest values from the weights and
  shrink the inputs before adding up.
- **Check every step.** One picture of a whole series came out black although the check at the start was fine. It broke in step 49 of 50.
- **Triton 3.8 packs 4-bit values wrong** at some tile sizes, without any error. Compare every kernel in every shape with FP32.
- **Names:** Triton finds helper functions by their name in the module. Never give a normal function the same name.
- **Windows:** free the cache before every tile. Otherwise Windows moves graphics memory into the main memory, and everything crawls.
- **The first clip after a start** takes about 3 seconds longer, because Triton compiles the kernels then.
