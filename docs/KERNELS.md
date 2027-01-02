**English** · [Deutsch](de/RECHENKERNE.md)

# Compute kernels for LTX-2.5: technical guide

How the kernels work that decode LTX-2.5 in a third of the time, how to use them in a plain ComfyUI, and what to watch out for when you write your
own. A kernel is a small program that runs directly on the graphics card, thousands of times in parallel. If you would like to see it in pictures first:
[the same in 12 simple slides](https://mantux775.github.io/NVAI-open/decoder/).

**The code** (MIT license):

- [nvai_ltx_decode.py](../server/nvai/comfy_nodes/nvai_ltx_decode.py): the decoder of LTX-2.5, which this guide is about
- [nvai_ltx_fast.py](../server/nvai/comfy_nodes/nvai_ltx_fast.py): the steps of LTX-2.5
- [nvai_image_fast.py](../server/nvai/comfy_nodes/nvai_image_fast.py): the steps of Krea 2, Qwen-Image and FLUX 3

**Test computer:** Core i7-14700K, 64 GB DDR4-3200, GeForce RTX 5060 Ti 16 GB (PCIe 5.0 x8), GeForce RTX 4060 8 GB (PCIe 4.0 x4), Windows 11,
driver 621.47, ComfyUI 0.50.0, PyTorch 2.14.1 with CUDA 13.0, Triton 3.8.0.

On this page: [Use them in a plain ComfyUI](#use-them-in-a-plain-comfyui) · [What the decoder does](#what-the-decoder-does) ·
[The four kernels](#the-four-kernels) · [Results](#results) · [How it checks itself](#how-it-checks-itself) · [On a Radeon](#on-a-radeon) ·
[If you write your own](#if-you-write-your-own)

## Use them in a plain ComfyUI

They are normal ComfyUI nodes and need nothing else from this repository. You need an NVIDIA card from RTX 30 on and ComfyUI 0.50. I tested on Windows 11
with the two cards above, not on Linux. Radeons are [further below](#on-a-radeon).

1. Install Triton in the Python of ComfyUI: `pip install triton-windows==3.8.0.post29` (53 MB, MIT license). In the portable version that is
   `python_embeded\python.exe -m pip install triton-windows==3.8.0.post29`. On Linux Triton comes with PyTorch.
2. Copy the three files from above into `ComfyUI/custom_nodes` and restart ComfyUI.
3. Put the nodes into your workflow:

| Node | Where it goes | For |
|---|---|---|
| `NVAILTXDecode` | instead of "VAE Decode" or "VAE Decode (Tiled)", with `ltx-2.5-video-vae-bf16.safetensors`; leave its settings as they are (768, 128, 0) | LTX-2.5 |
| `NVAILTXFast` | after the LoRAs, the last one before the guider | LTX-2.5 |
| `NVAIImageFast` | after the LoRAs, the last one before the sampler or guider | Krea 2, Qwen-Image, FLUX 3 |

Two nodes that are already part of ComfyUI 0.50 help on top. Both belong between the model loader and the LoRAs:

| Node | Setting | What it does |
|---|---|---|
| `ModelAttentionBackend` | "comfy kitchen attention" | attention in INT8 |
| `BlockSparseAttention` | "spark-attn", 20 % | leaves out attention that hardly counts, from 12,288 points on |

Measured that way, without the rest of NVAI-open (RTX 5060 Ti, NVFP4 files, model already loaded):

| | plain | with the kernels | plus both attention nodes |
|---|---|---|---|
| LTX-2.5, 1280 × 704, 5 s with sound, two passes | 65.9 s | 50.3 s | **36.6 s** |
| Krea 2 Turbo, 1024 × 1024, 8 steps | 15.2 s | **9.6 s** | not measured |

**Is it on?** The log of ComfyUI tells you, partly in German: `NVAILTXDecode: Probe 62.8 dB` is the check against ComfyUI, `schneller Weg` means "fast way".
If something doesn't fit (older card, no Triton, another VAE), ComfyUI computes as usual, and the log names the reason.

**With and without:** start ComfyUI with the environment variable `NVAI_LTX_FAST=0` (decoder), `NVAI_LTX_BLOCKS=0` (steps of LTX-2.5) or
`NVAI_IMAGE_FAST=0` (images) to switch the kernels off.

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
