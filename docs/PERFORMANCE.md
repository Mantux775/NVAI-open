**English** · [Deutsch](de/TEMPO.md)

# What makes NVAI-open fast

Where the seconds of a clip go, what every option brings, what it does to the picture, and what was tried and dropped. The numbers come
from one computer, so take them as proportions for yours. If you build your own ComfyUI workflows, you find everything here that you need
to repeat it.

**Test computer:** Core i7-14700K, 64 GB DDR4-3200, GeForce RTX 5060 Ti 16 GB (PCIe 5.0 x8), GeForce RTX 4060 8 GB (PCIe 4.0 x4), Windows 11,
driver 621.47, ComfyUI 0.50.0, PyTorch 2.14.1 with CUDA 13.0, comfy-kitchen 0.2.45, Triton 3.8.0.

On this page: [At a glance](#at-a-glance) · [The work behind it](#the-work-behind-it) · [Where the time goes](#where-the-time-goes) ·
[What is built in](#what-is-built-in) · [Two graphics cards](#two-graphics-cards) · [Tried and dropped](#tried-and-dropped) ·
[What could come next](#what-could-come-next) · [Check it yourself](#check-it-yourself)

## At a glance

LTX-2.5 with sound, 5 seconds, RTX 5060 Ti, always in full quality:

| | before (1.15.0) | now |
|---|---|---|
| 1920 × 1088, "Highest quality (DFR)", first clip with loading | 221 s | **131 s** |
| every further clip | 188 s | **107 s** |
| 1280 × 704, every further clip | 58 s | **36 s** |
| four clips in 1080p, one after the other | 13:05 min | **7:31 min** |
| four clips in 1080p, an RTX 4060 helping | 9:17 min | **6:18 min** |
| RTX 4060 (8 GB) alone, 1280 × 704, W4A8 file, first clip with loading | 128 s | **88 s**, every further one 64 s |

Where it comes from:

| Option | What it brings | What it does to the picture | Where it works |
|---|---|---|---|
| [New decoder for LTX-2.5](#the-decoder-of-ltx-25) | 1080p, 5 s: 69 → **23 s** (RTX 5060 Ti), 131 → **44 s** (RTX 4060) | nothing visible: as close to the exact result as before | NVIDIA from RTX 30, measured on an RTX 4060 and an RTX 5060 Ti; Radeon RX 7000 and 9000 [experimental, not measured](#kernels-on-radeons) |
| [New blocks for LTX-2.5](#the-blocks-of-ltx-25) | each step in 1080p about 17 % shorter | same accuracy; the same seed shows the same scene with other details | NVIDIA from RTX 30; 7 to 8 % with the W4A8 and INT8 files of RTX 30 and 40; Radeon RX 7000 and 9000 [experimental, not measured](#kernels-on-radeons) |
| [LoRA beside the weights](#a-lora-beside-the-weights) | a step with DFR 38 % shorter, nothing is loaded again between the stages | closer to the exact result | NVIDIA from RTX 30; 21 to 30 % with the W4A8 and INT8 files |
| [Longer clips in the same memory](#longer-clips-in-the-same-memory) | 1080p in one piece: about 8.5 → **20 s** with 16 GB, not possible → **10 s** with 8 GB | nothing | NVIDIA from RTX 30 |
| [Guide images at full attention](#guide-images-at-full-attention) | end image and loop, 1080p, 5 s: 193 → **111 s**; 48 frames per second: 586 → **269 s** | both images are met a little more exactly | every card, most from RTX 30 |
| [New blocks for the image models](#the-blocks-of-the-image-models) | one image: Qwen-Image-2512 169 → **112 s**, Krea 2 Turbo 15.3 → **10.5 s**, FLUX 3 Klein 9.5 → **7.5 s** | same accuracy; the same seed gives another picture of the same scene | NVIDIA from RTX 30; most on RTX 50 (NVFP4) |
| [Saving in one go](#saving) | 7.8 → **3.4 s** per 1080p clip | nothing: the files are the same byte for byte | every video model, every card |
| [No waiting between two clips](#between-two-clips) | the card stands still for 1.0 instead of 11.4 s | nothing | every card |
| [Spark attention](#attention) | LTX-2.5 in 1080p, 5 s, DFR: 249 → 217 s; more on longer clips | finest details can differ | from RTX 30 |
| [INT8 attention](#attention) | LTX-2.5 in 1080p, 5 s: 209 → 159 s, with DFR 786 → 251 s | nothing visible | from RTX 20 |
| [Step cache for MiniMax H3](#attention) | together with Spark about half the time | nothing visible with the preset | from RTX 30 |
| [Second card](#two-graphics-cards) | four LTX-2.5 clips in 1080p: 7:31 → **6:18 min** | nothing | two NVIDIA cards |

All of it switches itself on where it works. Whether the own kernels compute is visible since 1.19.0: "Triton" stands next to the running step, and the
finished clip or picture says what computed it.

## The work behind it

For this page every second of a clip was taken apart, down to steps of a few thousandths of a second, and what cost time without need was written anew:

- **22 computing kernels of its own**, about 2,400 lines, each checked against an exact calculation in FP32, **356 single checks** in all. One of them computed nonsense at certain tile sizes without any error message: a bug in Triton 3.8. Another one passed every check and overflowed at the first real picture. That is why
  your installation, too, checks the decoder and the first block of each kind against ComfyUI before it trusts the new way.
- **246 clips and 225 images** computed for the measurements alone, 11.8 hours of computing.
- **14 ways to a clip and 17 ways to an image**, each computed the old and the new way and compared picture by picture.
- **Six models** measured step by step. What did not pay off is listed [below](#tried-and-dropped).

## Where the time goes

### In a clip with LTX-2.5

A further clip in a series, 1920 × 1088, 121 frames with sound, DFR:

| Step | before | now |
|---|---|---|
| first stage, 8 steps in half size | 33 s | **30 s** |
| second stage, 3 steps in full size with the detail LoRA | 70 s | **50 s** |
| decoding | 70 s | **25 s** |
| saving, and everything between two clips | 9 s | **3 s**, the next clip computes meanwhile |

A new prompt adds about 4 s for reading it. It used to be about 7: the negative prompt was read too, although LTX-2.5 does not use it at all (it computes with
CFG 1).

The second stage computes 51,000 points at once and takes most of the time. Three quarters of the time in the blocks now go into matrices and attention, which is what the card
really has to compute. Without a smaller model there is not much left to gain.

### In the other models

One block of each model was timed step by step (RTX 5060 Ti). It shows where own kernels pay off: where a lot of time lies between the matrices.

| Model | matrices | attention | steps in between | what own kernels bring |
|---|---|---|---|---|
| Qwen-Image-2512, 1328 × 1328 (NVFP4) | 18 % | 46 % | 35 % | [built in](#the-blocks-of-the-image-models): 34 % less time |
| FLUX 3 Klein, 1024 × 1024 (NVFP4) | 30 % | 48 % | 22 % | built in: 21 % less time |
| Krea 2 Turbo, 1024 × 1024 (NVFP4) | 61 %, most of it in full precision by the makers' choice | 15 % | 24 % | built in: 31 % less time |
| MOSS-Image, 1024 × 1024 (INT8) | 68 % | 20 % | 12 % | little |
| MiniMax H3, first pass (INT8) | 62 % | 30 % | 8 % | little, ComfyUI has already joined these steps |
| MiniMax H3, second pass (INT8) | 42 % | 36 % | 22 %, 17 % of it for adding the refiner LoRA into the weights | 2 to 3 % of a clip |

A clip with MiniMax H3 in "Best picture" (5.2 s, 322 s) splits up like this: first pass 162 s, second 91 s, decoding 39 s, start image, enlarging, loading and saving 30 s. Its decoder
is a large network that spends almost 90 % of its time in matrices and attention.

## What is built in

### The decoder of LTX-2.5

LTX-2.5 has a decoder that works like a small diffusion model. Its last stage looks at 16 million points, each with its 11 × 11 × 11 neighbors, and
took 95 % of the decoding time. ComfyUI computes it point by point through general steps, which write every intermediate result to the graphics memory and
read it again.

NVAI-open brings its own kernels for this stage, written in [Triton](https://github.com/triton-lang/triton). How they work step by step, with code, and how to use
them in a plain ComfyUI, is in the [technical guide](KERNELS.md). In short:

- A group of 4 × 4 × 4 points shares one box of neighbors. Most of the reading happens once instead of 64 times.
- The matrices are summed up in FP16, which GeForce cards compute twice as fast as FP32 sums.
- Intermediate results stay in the registers of the card instead of going through its memory.
- Queries, keys and values are only kept for eight frames at a time. That halves the memory, the tiles can be larger, and with fewer tiles less is computed
  twice at their edges.

| 1920 × 1088, 121 frames | ComfyUI | new | graphics memory |
|---|---|---|---|
| RTX 5060 Ti | 69.1 s | **23.4 s** | 12.8 GB |
| RTX 4060 | 130.5 s | **44.1 s** | 6.3 GB |

Since 1.18.0 the simplest of the four kernels works in larger pieces. Compared directly, that saves another 2 to 5 % (RTX 5060 Ti 24.7 → 23.5 s, RTX 4060 45.2 → 44.1 s,
on another test bench than in the table), and the pictures are identical bit by bit.

**Accuracy:** compared with an exact calculation in FP32 on three pieces of a clip, ComfyUI's way reaches 62.3, 64.0 and 63.4 dB, the new one 63.3, 64.0 and
64.3 dB. The largest difference in a color value is 3 of 255.

With the first clip after a start NVAI-open decodes a small piece both ways and compares. If they do not agree to at least 45 dB, or something goes
wrong, ComfyUI's way decodes. That takes less than a second.

The very first clip after a start takes about 3 s longer, because Triton compiles the kernels then. "Fast decoding" (the smaller
convolution decoder, 19 s) is hardly quicker any more, so there is little reason left to use it on an NVIDIA card.

### The blocks of LTX-2.5

LTX-2.5 consists of 48 blocks. On an RTX 50 the model computes in NVFP4, a 4-bit format, and the matrices themselves are quick. A
look into one block (51,000 points) showed: only a good half of the time went into matrices and attention. The rest went into small steps in between:
normalizing, scaling, shifting, activating, converting to 4 bits, multiplying by a gate. Each of them reads 400 MB from the graphics memory
and writes 400 MB back.

The new kernels do each group of such steps in one pass:

| Step in a block | ComfyUI | new |
|---|---|---|
| add the result times its gate, and measure the size for the next norm | 8.0 ms | 3.2 ms |
| normalize, scale, shift, convert to NVFP4 | 8.3 ms | 1.4 ms |
| activate (GELU) and convert to NVFP4 | 31.7 ms | 5.5 ms |
| gate per head and convert to NVFP4 | 6.8 ms | 1.5 ms |
| normalize and rotate queries and keys | 6.4 ms | 2.2 ms |
| 16-bit matrix 4096 × 4096 (the last six blocks) | 36.3 ms | 25.1 ms, and more exact |

| Whole block, 51,000 points | ComfyUI | new | peak memory |
|---|---|---|---|
| NVFP4 block | 329 ms | **250 ms** | 5.2 → 1.8 GB |
| 16-bit block | 799 ms | **586 ms** | 4.3 → 2.2 GB |

RTX 30 and 40 cards compute LTX-2.5 from the W4A8 or the INT8 file. ComfyUI keeps computing the matrices there, and the own kernels do everything around them:

| One block on the RTX 4060, 14,280 points (720p) | ComfyUI | new | with the detail LoRA: ComfyUI | new |
|---|---|---|---|---|
| W4A8 file | 145 ms | **133 ms** | 206 ms | **144 ms** |
| INT8 file | 145 ms | **132 ms** | 179 ms | **140 ms** |

**Accuracy:** measured against an exact calculation, both ways have the same error (9.97 dB for the picture, 19.4 dB for the sound; the 4-bit format itself sets the limit).
**The same seed** gives the same scene, but details such as a fold or a post in the background can look different from clips made with 1.15.0. ComfyUI
updates do that now and then too. Two clips with the same seed on the same computer are identical, also the first one after a start. At first it was not: the sparse
attention scales its numbers by what it measured in the call before, and for the very first clip that was the self-check. Now every call measures for itself, which costs no time.

Before the new way takes over, NVAI-open lets the first block of each kind run through ComfyUI as well and compares. If the results do not match, or a
kernel fails, ComfyUI computes everything as before, and the log names the reason. Below 6,000 points (the first stage in 720p) ComfyUI's way is just as fast, so it stays there.

### Kernels on Radeons

Since 1.18.0 the decoder and the blocks also exist for the Radeon RX 7000 and RX 9000, experimentally. I have no Radeon: every kernel is compiled for these cards
and recomputed in an emulator (at least 67 dB from the exact calculation), and the whole path ran on an RTX 5060 Ti. Nobody knows yet how
fast they are there. Two things differ from a GeForce:

- A compute group has 64 KB of shared memory instead of about 100 KB, and Windows resets the graphics driver when a single launch computes for too long. So the kernels work
  in smaller pieces and short launches. The decoder comes in several shapes, and the card takes the fastest one.
- ComfyUI keeps computing the matrices of the blocks, as on RTX 30 and 40. There are no own blocks for the image models there: their gain comes from NVFP4 and from FP16 sums, which
  GeForce cards compute twice as fast.

Before they may compute, the card checks every kernel itself, and the first clip times both ways. If one is wrong or not faster, ComfyUI keeps computing
([how it works, and the switch](CARDS.md#own-kernels-radeon)).

### Longer clips in the same memory

How long a clip can be depends on the fullest moment of a step. I went through a whole step and found five places that held more than they needed:

- **The middle layer** is four times as wide between its two matrices. It now takes 16,384 points at a time.
- **The attention** held queries, keys and values of all points at once in 16 bits. The sparse attention now gets them in pieces of 4,096 points.
  ComfyUI has an interface for that, its own LTX model does not use it yet.
- **The rotation that tells the model where a point is** came as a finished table: 1.3 GB for 5 seconds, 3 GB for 12, held for the whole step.
  My kernel works it out itself from place and frequency. That is also faster than reading the table (6.7 → 3.4 ms per call on
  the RTX 4060) and more exact (55.6 instead of 53.4 dB).
- **The output layer** needed 2.3 GB at the end of each step, and that space stayed taken. It runs in pieces of 4,096 points.
- **My own self-check** was the worst of all. It computed the first block both ways with the whole clip, and ComfyUI remembers the fullest moment
  of a step and keeps that much memory until the end of the stage. The check now works with 16,384 points, half from the start and half from the end
  of the clip, which is enough to compare.

| 1920 × 1088, 5 s with DFR (51,000 points) | ComfyUI | new |
|---|---|---|
| Fullest moment in one NVFP4 block | 5.2 GB | **1.8 GB** |
| in one 16-bit block | 4.3 GB | **2.2 GB** |
| in one W4A8 block | 4.3 GB | **2.1 GB** |
| What ComfyUI keeps for the second stage | 6.0 GB | **2.5 GB** |

So clips that used to spill over into the computer's memory now run at full speed in one piece:

| 1920 × 1088 with DFR and sound, one piece | 16 GB (RTX 5060 Ti) | 8 GB (RTX 4060) |
|---|---|---|
| 5 s | 107 s | 187 s |
| 8 s | 172 s | 300 s |
| 10 s | 224 s | 397 s |
| 12 s | 276 s | too long |
| 15 s | 375 s | too long |
| 20 s | 547 s | too long |

These are further clips with the card free. With 1.5 GB taken by other programs, 20 seconds took 566 s on the RTX 5060 Ti including the loading of the model, and with 1.2 GB taken, 10 seconds took 418 s on the RTX 4060. With 5 GB blocked, as on a card with 12 GB, 15 seconds took 398 s. That is where the limits come from that NVAI-open works with now: 20 seconds with 16 GB, 15 with 12 GB, 10 with 8 GB. In standard quality a clip needs about a third less memory: 15 seconds ran on the RTX 4060 too (479 s).

**What went wrong on the way.** A clip of 15 seconds ended ComfyUI's whole process, without an error that Python could have caught. The cause was tiny: a
small object that held on to itself. Python clears such things away at some later moment, and memory from ComfyUI's plan must be freed in the block that
asked for it. Freed in another block, the plan counts as broken, and the next ordinary release ends the program. Four tensors of 8 MB are enough to show
it. The object no longer holds on to itself, and my test looks for such cycles.

### A LoRA beside the weights

"Highest quality (DFR)" uses a LoRA in the second stage. ComfyUI adds a LoRA into the weights. If the model does not quite fit on the
card, the weights come from the main memory in every step, so this adding repeats in every step too: 480 matrices from 4 to
16 bits, add, back to 4 bits. And because the weights differ between the stages, the model is loaded again in between.

NVAI-open leaves the weights alone and computes the LoRA beside them: result = input × weight + (input × down) × up.

| Block 10 with the detail LoRA (rank 32), 51,000 points | time | distance to the exact result |
|---|---|---|
| ComfyUI, LoRA in the weights | 465 ms | 9.2 dB |
| new, LoRA beside the weights | **272 ms** | **10.1 dB** (more exact) |

It is more exact because the LoRA is no longer rounded to 4 bits. Your own LoRAs up to a total rank of 256 go the same way; anything special (DoRA, LoKr, a LoRA for
only part of a matrix) stays with ComfyUI.

### The blocks of the image models

Qwen-Image-2512, FLUX 3 and Krea 2 got the same treatment for their NVFP4 files. In a block of Qwen-Image the matrices took 5 of 29 ms, the rest went into attention and over a
hundred small steps. Now one kernel each normalizes, scales and converts to FP4 in a single pass, and the attention sums up in FP16, which GeForce cards compute twice as fast.
Krea 2 has three matrices per block that its makers want computed without compression, half of its time. They now add up 64 values at a time in FP16 and the parts in FP32: a third less time, and
closer to the exact result than before (55 instead of 51 dB). An RTX 30 or 40 has no units for FP4 and computes the same files uncompressed; there every matrix gets this kernel.

| One block | RTX 5060 Ti: ComfyUI | new | distance to the exact result, ComfyUI / new | RTX 4060: ComfyUI | new |
|---|---|---|---|---|---|
| Qwen-Image-2512, 1328 × 1328 | 28.2 ms | **17.5 ms** | 20.6 / 20.6 dB | 80.2 ms | 59.3 ms |
| Krea 2 Turbo, 1024 × 1024 | 61.1 ms | **39.9 ms** | 24.6 / 24.5 dB | 143.5 ms | 103.0 ms |
| FLUX 3 Klein, 1024 × 1024 | 12.0 ms | **9.5 ms** | 28.9 / 27.7 dB | 46.3 ms | 35.5 ms |

| One image, RTX 5060 Ti, model loaded, prompt already read | ComfyUI's blocks | new |
|---|---|---|
| Qwen-Image-2512, 1328 × 1328, 50 steps | 169.3 s | **111.8 s** (−34 %) |
| Krea 2 Turbo, 1024 × 1024, 8 steps | 15.3 s | **10.5 s** (−31 %) |
| FLUX 3 Klein, 1024 × 1024, 16 steps, prompt already expanded | 9.5 s | **7.5 s** (−21 %) |

**The same seed** gives another picture of the same scene than in 1.15.0, often arranged a little differently: rounding to 4 bits falls differently now, as after some ComfyUI updates too.
Hands, faces and lettering were equally good in all pairs. LoRAs are computed beside the weights here too. ControlNet, a start image, two passes and
references work as before. Below 2,000 points (about 700 × 700 pixels) ComfyUI's blocks compute, because the card would only wait for the processor there.

With the INT8 files recommended for RTX 20 to 40, ComfyUI keeps computing the matrices, and from the RTX 30 on the own kernels do the rest. One block on the RTX 4060 takes 56 instead of 65 ms
(Qwen-Image) and 72 instead of 88 ms (Krea 2), measured with weights converted in memory. FLUX 3 in INT8 stays with ComfyUI's blocks: it rounds the input of several matrices only once and is quicker there.

**What went wrong on the way.** FP16 ends at 65,504, and three times a sum ran past it.

- In the first block of Qwen-Image, queries times keys can reach 441,000. The recorded test inputs never got that far, the first real picture did. The comparison with ComfyUI saw invalid numbers, and ComfyUI
  computed the picture. Now the kernel reads the largest learned scales first and shrinks the queries by a power of two.
- With a LoRA for 4 steps the sums beside the weights grew too large, and the first picture was black. The two halves of a LoRA are now brought to a common size before they are used.
- The third one got past the comparison, because that looks at the first step only: of 90 pictures one came out completely black, broken in step 49 of 50. The values that attention adds up reach 18,000 there, and over an
  even background hundreds of points count the same. Now the largest value of every head is measured first, and all of them shrink by a power of two. The inputs of uncompressed matrices carry such a scale for every piece of 32 × 128 values.

So these sums fit into FP16 whatever the prompt is, and the blocks are as fast as before. A second net checks every single step for infinite numbers: if there are any, ComfyUI computes that step again and the rest of the picture or clip,
and the next one starts with the own blocks again. The decoder checks every tile the same way. I tried both with numbers broken on purpose.

### Saving

Every clip is written twice, as an MP4 and as a lossless copy for the export in the Studio. That ran one after the other on one core: 7.8 s for a clip in 1080p.
Now both are made at the same time, and four cores convert the colors: **3.4 s**. The MP4 is byte for byte the same as ComfyUI's, and the
lossless copy holds the same pixels. That helps every video model on every card.

### Between two clips

Between two clips the card had nothing to do for 11.4 s. Before every video NVAI-open first asked whether another program needs the card (4 to 6 s), then asked five
helper programs one after the other whether they are running (1.3 s), and waited until the last clip was saved. Now the question runs beside the computing, the helper programs answer
all at once, and saving happens while the next clip already computes: **1.0 s**. Every image starts about a second earlier too.

### Attention

These were there before, and they switch themselves on:

- **INT8 attention** (comfy-kitchen, from RTX 20): LTX-2.5 in 1080p 159 instead of 209 s, with DFR 251 instead of 786 s.
- **Spark** leaves out parts of the attention that hardly count (from RTX 30). It works from about 12,000 points, so in the second stage, and saves more on longer clips:
  LTX-2.5 with DFR 217 instead of 249 s for 5 seconds; with 8 seconds and more it saves the most, because full attention grows with the square of the length.
- **Step cache** (MiniMax H3): steps that hardly change anything are predicted instead of computed, 8 of 20 with the preset. Together with Spark a clip takes about half the time.
- **Lightning LoRAs** for Wan 2.2 and Qwen-Image: 4 steps instead of 20 to 50. For Qwen-Image only for drafts, because fine construction suffers.

**What full attention costs, and how exact it is.** One call each, measured on the RTX 4060. The distance is the one to an exact calculation, more is better:

| Model and size | PyTorch | own kernel, sums in FP16 | INT8 (comfy-kitchen) |
|---|---|---|---|
| Qwen-Image, 7,100 points | 20.1 ms, 52.8 dB | **15.0 ms**, 52.7 dB | 8.6 ms, 40.6 dB |
| FLUX 3, 4,608 points | 8.4 ms, 53.0 dB | **6.2 ms**, 53.0 dB | 3.9 ms, 40.8 dB |
| Krea 2, 4,400 points | 16.1 ms, 51.4 dB | **10.9 ms**, 50.8 dB | 6.7 ms, 38.5 dB |
| SDXL, 4,096 points | 3.0 ms, 50.8 dB | **2.1 ms**, 50.2 dB | 1.5 ms, 38.8 dB |

**Spark or sol-attn?** ComfyUI 0.50 offers both. Measured with MiniMax H3 "Best picture", 5.2 s with a start image, INT8, on an RTX 5060 Ti 16 GB with 64 GB DDR4-3600 and ComfyUI 0.50.0.
The times are the steps alone, without loading and decoding:

| Pass | Spark, 20 % | sol-attn, tau 1.3 | neither |
|---|---|---|---|
| First: 1280 × 704, 20 steps with the step cache | **167 s**, 11 steps computed | 181 s, 13 steps computed | not measured |
| Second: 1920 × 1056, 2 steps | 107 s | **96 s** | 174 s |
| Second: distance to the full calculation | **41.0 dB** | 38.1 dB | |

One step is about 10 % faster with sol-attn. The first pass still takes longer, because the step cache can skip fewer steps. Side by side, face, teeth and beard look the same. So Spark stays
preselected, and sol-attn remains there to choose (`sparse_attention="sol-attn"`).

**Why summing in FP16 pays off.** GeForce cards add up matrix products in FP16 twice as fast as in FP32, and PyTorch always takes FP32 for the sums. So summing in FP16 is 1.35 times as fast and just as exact. INT8 is 2.3 times as fast,
but the same seed then gives another picture. That is why it is a switch for images and preselected only for videos, where nothing of it is visible.

### Guide images at full attention

Clips at 48 frames per second, clips with an end image and loops carry finished pictures along as guides. Each guide has a strength, 0.95 or 0.7. In the [model makers' own pipeline](https://github.com/Lightricks/LTX-2)
it only says how much noise a guide gets, so how far it may still adapt. ComfyUI also weakens the attention between clip and guide by it. That takes a mask, and with a mask neither Spark nor INT8 attention computes. At
1080p the mask alone was almost 2 GB, and on the card with 8 GB the third stage ended with an error. Now the guides stay at full attention, like in the original. Both columns
with everything else on this page, only the mask is gone:

| | with the mask | now |
|---|---|---|
| 48 fps, 1080p, 5 s, RTX 5060 Ti | 586 s | **269 s** |
| 48 fps, 1280 × 704, 4 s, RTX 4060 | 208 s | **149 s** |
| Loop, 1080p, 5 s, RTX 5060 Ti | 193 s | **111 s** |
| Start and end image, 1280 × 704, 4 s, RTX 4060 | 94 s | **73 s** |

With an end image both pictures are met a little more exactly than before (28.4 and 24.5 dB instead of 27.9 and 24.1).

**Half a recipe is worse than none.** For everything above 30 frames per second the makers tell the model 60, because it never learned 48: with 48 it bunches the motion at the borders of its blocks of eight
frames. At first I took over only that, and in a calm scene 30 of 192 frames repeated the one before, like a film converted to 60. It went away only with the makers' sampler as well (Euler Ancestral at half the
noise): 1 of 192. Now the motion of a tracking shot is spread more evenly over the frames than before: the largest step is 1.02 times the smallest, it was 1.12 times.

## Two graphics cards

### What a second card can bring at most

Two cards never work faster than their computing power together. In these jobs the RTX 4060 reaches 0.53 of an RTX 5060 Ti, so 1.5 times the speed is the
limit here, and only if both are busy all the time. Their memory does not add up either: every card needs what it computes with in its own memory.

### What NVAI-open does with it

A single clip does not get faster, a series does. The second card decodes finished clips while the first already computes the next one, computes clips of MiniMax H3
as a whole, takes images and sounds out of the queue, holds the language model, or speaks the voices (since 1.17.0). One kind of job does get faster by itself: a picture of
MOSS-Image, on both cards at once. [The switches and the measured series](CARDS.md#two-nvidia-cards)

| All in the queue at once | RTX 5060 Ti alone | with the RTX 4060 |
|---|---|---|
| four LTX-2.5 clips, 1920 × 1088, 5 s, DFR | 7:31 min | **6:18 min** |
| three MiniMax H3 clips, "Best picture", 5.2 s | 16:07 min | **11:02 min** |
| one LTX clip and four images (first image after 154 / 52 s) | 3:17 min | **2:38 min** |

With LTX-2.5 the second card takes about 25 of 107 s per clip off the first one in a long series. So the faster the first card gets by itself, the smaller the second one's
share, but both together are faster than ever.

**Who gets what decides about the gain.** In the first version one clip and four images took 248 s with both cards and 197 s with the RTX 5060 Ti alone. The program had trusted
the progress bar for the time left on the first card. The bar knows nothing about loading a model, so it promised 212 s where 64 were left, and an image with a new prompt went to the
RTX 4060, which needs 138 instead of 28 s for it. The finished clip then waited 74 s for its turn there. Now NVAI-open compares the measured times of both cards and hands a job over only if
the whole queue is finished sooner that way: 158 s for the same series. If you spread work over unequal cards yourself, compare the end of the queue, not the next free card.

### What ComfyUI brings

ComfyUI 0.50 has nodes for several cards: "MultiGPU CFG Split" and "Select Model / CLIP / VAE Device". On Windows ComfyUI only sees the second card when it starts with
`--cuda-device 0,1`.

**CFG Split** computes the two halves of a step (with and without the prompt) on two cards. That only helps models that need both halves:

| 1 image | RTX 5060 Ti alone | split with the RTX 4060 |
|---|---|---|
| MOSS-Image, 1024 × 1024, 20 steps, in ComfyUI | 16.6 s | **12.7 s** |
| MOSS-Image, 1024 × 1024, 50 steps, in NVAI-open 1.17.0 | 42.5 s | **33.7 s** |
| MOSS-Image, 1408 × 1408, 50 steps, in NVAI-open 1.17.0 | 89.2 s | **69.4 s** |
| Qwen-Image-2512, 1328 × 1328, 10 steps | **34.5 s** | 58.3 s, because the model does not fit into 8 GB |

LTX-2.5, MiniMax H3, FLUX 3 Klein, Krea 2 and Wan with Lightning compute without the second half (CFG 1), so there is nothing to split. With two equal cards from 16 GB the
split would pay off for Qwen-Image, MOSS-Image, SDXL and Chroma.

**Since 1.17.0 NVAI-open splits MOSS-Image by itself** when the second card has nothing else to do. A third ComfyUI that sees both cards does it; it stays ready for the next
MOSS-Image picture and ends before any other job. Starting it and loading the model there once more took 13.7 s, so NVAI-open only moves when the waiting pictures make up for
that: at 1408 × 1408 from the first picture, at 1024 × 1024 from the second. Each half is computed by another generation of graphics card, and they round differently: with the same
seed the picture keeps its composition, small details differ (25 to 33 dB between both versions).

### What tela brings

[tela](https://github.com/sfumato-ai/tela) computes on one card per process. Spreading one clip over several cards is planned there, but not built. For MiniMax H3
NVAI-open runs one tela on each card: both at the same time 1.57 times the first card alone.

## Tried and dropped

| Tried | Result | Why it is not built in |
|---|---|---|
| An end image in two stages, as in the makers' pipeline (half resolution first) | 82 instead of 111 s at 1080p | between the two pictures the face gets softer and changes, and keeping the face is what end image and loop are for |
| Decoding one clip on both cards at once | 69 → 51 s with the old decoder, no visible seam | the new decoder needs 23 s on one card |
| Splitting CFG over two cards for Qwen-Image | 1.7 times slower | the model does not fit into 8 GB as a whole; MOSS-Image does, and is built in |
| The second card computes the first stage of the next LTX clip | worked out: 77 instead of 82 s per clip in a long series | a large rebuild for 6 %, and it would need another version of the model: the same seed would show another scene |
| [ComfyUI-LTX-Fast-DiffVAE](https://github.com/WhatDreamsCost/ComfyUI-LTX-Fast-DiffVAE), a community pack with a fast decoder | its authors name about twice the speed | GPL license, which does not go with NVAI-open's MIT license; the own kernels are faster |
| The last six blocks of LTX-2.5 in INT8 instead of 16 bits | worked out: about 5 s per clip | the makers keep these blocks in 16 bits on purpose |
| New blocks for small formats (below 6,000 points) | no gain | ComfyUI's way stays there |
| Own kernels for MiniMax H3 | worked out: 5 to 7 % at most | too little for the work |
| [Raylight](https://github.com/komikndr/raylight), one clip spread over several equal cards | others measured 1.6 to 1.8 times the speed with two equal cards | needs Linux (NCCL), and the second card here hangs on four PCIe 4.0 lanes |

## What could come next

| Idea | What it could bring | Work | Catch |
|---|---|---|---|
| MiniMax H3 in NVFP4 through ComfyUI (RTX 50) | about 18 % less time per clip | medium | the 4-bit file made for tela has to be converted once (half-bytes swapped, scales in another order, a small correction computed beside); whether the picture stays the same has to be checked first |
| One pass for the input of an INT8 matrix (FLUX 3 on RTX 20 to 40) | about a fifth of a FLUX 3 block in INT8 goes into rounding the input of every matrix in several small steps | medium | none known |
| Sparse attention of MiniMax H3 measures its numbers in every step | nothing in time, perhaps a little in accuracy at the large jumps between steps | small | with LTX-2.5 there was nothing to gain |
| Reading the next prompt ahead on the second card | about 4 s per clip with a new prompt | small | needs memory on the second card |
| Step cache for Qwen-Image and MOSS-Image | not measured yet | small | changes the picture, so only as a choice |

## Check it yourself

For one clip or picture, untick "Own compute kernels (Triton)" in the advanced settings, under Generate or in the scene (since 1.19.0; REST and MCP:
`own_kernels: false`). ComfyUI then computes the steps and the decoding its own way.

![Left the running step with "Triton" next to it, right the tick box in the advanced settings of a scene](images/own-kernels.jpg)

For everything at once there are environment variables, set before NVAI-open starts. That is how the comparisons on this page were made.

| Variable | Effect |
|---|---|
| `NVAI_LTX_FAST=0` | ComfyUI's decoder for LTX-2.5 |
| `NVAI_LTX_BLOCKS=0` | ComfyUI's blocks, LoRA in the weights |
| `NVAI_LTX_LEAST=6000` | from this many points on the new blocks compute |
| `NVAI_IMAGE_FAST=0` | ComfyUI's blocks for Qwen-Image, FLUX 3 and Krea 2 |
| `NVAI_SAVE=0` | ComfyUI's node for saving the MP4 |

What the log (`comfyui.log`, shown by "Report a problem") says about it: `NVAILTXDecode: … schneller Weg`, `NVAILTXFast: Probe fp4 … dB`, `NVAIImageFast: Probe Qwen … dB`.

<details><summary><b>All measuring series</b></summary>

**How to read dB:** it says how close a result is to the one it is compared with, and more is closer. For finished pictures the eye sees hardly any difference
from about 40 dB on. Values inside a model are much lower by nature; there only the comparison counts.

**Steps of a whole clip with LTX-2.5** (5 s, RTX 5060 Ti, NVFP4, Spark):

| Stage | points | ComfyUI's blocks | new |
|---|---|---|---|
| 1920 × 1088, standard, first stage | 8,160 | 3.4 to 3.6 s | 2.5 to 2.8 s |
| 1920 × 1088, standard, second stage | 32,640 | 11.6 to 12.0 s | 9.8 to 10.1 s |
| 1920 × 1088, DFR, second stage with the detail LoRA | 51,000 | 23.2 s | 16.5 s |
| 1280 × 704, second stage | 14,080 | 4.1 s | 3.5 s |

**Every way to a clip, computed with ComfyUI's blocks and with the new ones** (same seed; the lower the number, the more the details differ; the picture was
checked by eye in every case):

| Way (2 s, unless noted) | distance | sharpness | motion |
|---|---|---|---|
| from text, 1280 × 704 | 32.2 dB | −1% | −2% |
| from text, upright, 704 × 1280 | 31.6 dB | 0% | 0% |
| from text, 1920 × 1088 with DFR | 23.3 dB | −5% | −1% |
| the same with 8 s | 24.4 dB | 0% | −1% |
| start image, 1280 × 704 | 38.6 dB | 0% | 0% |
| the same, another seed | 39.2 dB | 0% | +1% |
| start image, 1920 × 1088 with DFR | 27.0 dB | +4% | −25% |
| the same, second seed | 36.2 dB | +3% | −2% |
| the same, third seed | 35.6 dB | +2% | −4% |
| extended by the last second | 34.6 dB | 0% | −1% |
| follow-up clip | 34.4 dB | 0% | −1% |
| end image and loop (guides still damped) | 35.7 dB | 0% | +12% |
| 48 frames per second with DFR (now with the makers' sampler) | 24.6 dB | +3% | −7% |
| one LoRA | 18.8 dB | +20% | +14% |
| two LoRAs with DFR | 14.1 dB | −2% | +4% |

The ones with LoRAs differ most, because the LoRA is computed more exactly now. In the first 1080p clip with a start image the camera drifted less than before, waves and face moved about as
much. Four more clips with a start image (4 s, 720p, four seeds, RTX 4060) came out alike: on average 38.5 dB, motion 0.99 instead of 0.98, sharpness 3.30 instead of 3.31. So the new blocks
keep sharpness and motion, and details go their own way, as with another seed.

**Several LoRAs at once, against the exact calculation** (four 16-bit blocks with real input from a clip with three LoRAs): ComfyUI 17.3, 26.3, 30.6 and
33.6 dB, new 17.1, 25.4, 28.4 and 33.6 dB.

**The decoder in other sizes** (RTX 5060 Ti, compared with ComfyUI's decoder):

| Size | frames | distance | time |
|---|---|---|---|
| 1280 × 704 | 1 / 9 | 61.4 / 61.2 dB | |
| 512 × 512 | 17 | 63.8 dB | |
| 704 × 1088 | 41 | 60.6 dB | 7.4 → 4.4 s |
| 1920 × 1088 | 33 | 58.7 dB | 19.0 → 6.5 s |

**A series of images, 1024 × 1024** (each with a new prompt; besides the computing itself every image costs 0.75 s):

| Model | first image, with loading | every further image |
|---|---|---|
| FLUX 3 Klein, 16 steps (first image with the prompt expansion) | 23.4 s | 9.0 s |
| Krea 2 Turbo, 8 steps | 27.2 s | 15.1 s |
| Qwen-Image-2512, 6 steps (measurement only) | 17.9 s | 11.2 s |
| MOSS-Image, 6 steps (measurement only) | 14.5 s | 6.1 s |

</details>
