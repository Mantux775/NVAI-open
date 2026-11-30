# Jeveration: an image in one pass of a language model

[Deutsch](de/JEVERATION.md)

Image models usually remove noise over 4 to 50 steps. [Jeveration](https://github.com/Carol-lyh/Jeveration) (National
University of Singapore, [paper](https://huggingface.co/papers/2611.24738)) takes another way: a frozen Qwen3.5-4B reads
the prompt and writes all 128 tokens of the image in a single forward pass, and a decoder turns them into a picture of
512 × 512 pixels. The paper measured 78 ms per image on an H200. The same checkpoint also turns edge maps, depth maps and
grey photos into pictures, restyles photos, and estimates depth, surface normals and segments of indoor rooms. Code and
weights are Apache-2.0, like Qwen3.5-4B.

Since 1.2.0 Jeveration is **built into NVAI-open** as a draft step (Windows, NVIDIA RTX 30 or newer with 16 GB). The
sections after "In NVAI-open" are the test that led there, run with the project's own code on an RTX 5060 Ti (16 GB, 64 GB of DDR4-3600 RAM,
Windows 11). Without NVAI-open, the small app [Jeveration-Test](https://github.com/Mantux775/ComfyUI-and-side-Projects/tree/main/Jeveration-Test) does the same on its own.

## In NVAI-open

Generate → Image → model **Jeveration**, write the prompt, "Create 8 images". Click the best draft and press
**"⇧ Finish"**: Qwen-Image-2512 takes it as the start image (image to image, denoise 0.55, same prompt) and draws it at
1024 × 1024; with the Wuli Turbo LoRA in 4 steps. Lettering only comes in this step.

![Two Jeveration drafts with letter salad, and the finished images from Qwen-Image-2512 reading "WELCOME" and "SUPPLIES"](images/jeveration-draft-to-final.jpg)

| RTX 5060 Ti, 16 GB | Time |
|---|---|
| 8 drafts, model loaded | 2.2 to 2.6 s (135 to 170 ms per image) |
| 8 drafts, first job after a start | 30 to 47 s (loading), right after installing up to 70 s |
| Finish, after drafts | about 22 s; 8 s when Qwen is still loaded; 43 to 59 s when ComfyUI has to start |
| Drafts again after a finish | 4 to 6 s for 4 to 8 drafts |

- **Layout and light stay, lettering comes:** at denoise 0.55 the angle stayed in 4 of 6 finished images, and
  "SUPPLIES" was right in 5 of 6 (once a second, misspelled word came along). At 0.70 a lid went missing, from 0.85 the
  angle changes.
- **Response time and graphics memory:** a draft takes about 0.15 s, eight about 2.5 s with saving (the paper: 78 ms
  per image on an H200). Jeveration takes about 10 GB with Qwen's word table on the card and about 9 GB with the table
  in system RAM, which leaves room for the desktop and the browser; how, see
  [bfloat16 instead of float32](#lighter-and-faster-bfloat16-instead-of-float32). Another model on the card waits in
  system RAM meanwhile (back in about 2.5 s), and if the memory is still short, NVAI-open closes an idle ComfyUI.
- **Download:** 17.9 GB (Jeveration, Qwen3.5-4B, TA-TiTok and the CLIP text tower), all Apache-2.0 or MIT. "⇧ Finish"
  needs Qwen-Image-2512, ideally with the Wuli Turbo LoRA (under "Models").
- **Only text to image:** no start image, reference images, mask or LoRAs, only 512 × 512.
- **REST and MCP:** `generate_image` with `model_id="jeveration"` and `batch_size=8`. To finish: `generate_image` with
  `model_id="qwen-image-2512-nvfp4"`, `image_asset_id=<draft>`, `denoise=0.55`, the same prompt, 1024 × 1024, and the Wuli
  Turbo LoRA with `steps=4`, `cfg=1`.

### Lighter and faster: bfloat16 instead of float32

Jeveration computes under `autocast(bfloat16)`, but the project's pipeline keeps several parts in float32 on the card:
they take twice the memory, and every image converts them again. NVAI-open stores them in bfloat16 from the start (1.2.0)
and folds the LoRA adapters into the backbone (1.2.1):

| Part | Project pipeline | NVAI-open | Measured on the RTX 5060 Ti |
|---|---|---|---|
| Image head (453 M parameters) and TA-TiTok decoder (302 M) | float32 weights, computed in bfloat16 anyway | linear layers in bfloat16 when loading (1.2.0) | 8 of 8 seeds pixel for pixel the same; at most 12.1 instead of 13.9 GB; moving out of the way for another model 2.1 instead of 4.8 s |
| Qwen's word table (1.18 GB) | on the card | in system RAM, a copy on the card when 0.6 GB stay free (1.2.0) | pixel for pixel the same; from system RAM about 20 ms more per draft |
| LoRA adapters of rank 256 on all 200 linear layers of the Qwen backbone (1.82 GB) | kept apart in float32 and computed for every image | added to the weights once when loading, W′ = W + B·A in bfloat16 (1.2.1) | 197 → 146 ms per draft, 12.05 → 9.84 GB |
| Rest of the decoder (convolutions, attention, embeddings) and the CLIP text tower | float32 | bfloat16, the norm layers stay float32 (1.2.1) | decoding alone 50 to 56 dB PSNR against float32 |

Together that is the "about 2 GB less graphics memory and 0.15 instead of 0.2 s per draft" of 1.2.1. Since then the
drafts are no longer bit for bit those of the project's pipeline: the probabilities of the image tokens differ slightly
(KL divergence 0.0024 to 0.0067), the most likely token is the same in 87 to 94 %, and the same seed gives the same
composition. On the installed setup eight drafts took 2.5 s (140 to 148 ms each), the worker with the word table on the
card 10.1 GB.

![Four drafts with the same seeds and prompts: top as in 1.2.0, bottom with the adapters folded in (1.2.1)](images/jeveration-lighter.jpg)

## Text to image

Four prompts, the first image of each way, nothing picked:

![Four prompts (harbor, blacksmith, potion icon, crate), each from Jeveration at 512 × 512, Krea 2 Turbo at 512 × 512 and 1024 × 1024, and Qwen-Image-2512 with the Wuli Turbo LoRA at 1024 × 1024](images/jeveration-compare.jpg)

| | Jeveration | Krea 2 Turbo | Krea 2 Turbo | Qwen-Image-2512 + Wuli Turbo |
|---|---|---|---|---|
| Size | 512 × 512 | 512 × 512 | 1024 × 1024 | 1024 × 1024 |
| Steps | 1 forward pass | 8 | 8 | 4 |
| Per image, in a batch of 4 | **0.12 s** | 3.8 s | 15.6 s | 5.9 s |

A single Jeveration image took 0.2 s. Its times run from the prompt to the finished pixels without saving the file;
NVAI-open's include the job and saving the PNG files.

- **Composition and light work.** The harbor at sunrise with a red boat in front and a row of separate sailing boats
  behind it came out with all four seeds (twice the boat got a cabin), and the blacksmith stood in the frame from head
  to boots four times out of four.
- **No lettering.** Instead of "SUPPLIES" the crate got letter salad with every seed. Krea 2 Turbo wrote the word
  correctly in all eight images, even at 512 × 512, and Qwen in all four.
- **Fewer details.** The rope handles through drilled holes were missing (Krea 2 Turbo and Qwen had them every time),
  the smith mostly had no hammer, and at 512 × 512 faces and hands stay rough.

So Jeveration sketches composition and light about 30 times faster than Krea 2 Turbo at the same size, but for
lettering, exact construction and final assets it is no replacement. Of the ways tested here, Qwen-Image-2512 with the
Wuli Turbo LoRA was the fastest to a full 1024 × 1024 image.

## Image to image, depth and segments

![Edge map and the puppy made from it, depth map and pancakes, a grey photo colorized, a photo restyled like Ghibli](images/jeveration-image-to-image.jpg)

Edge and depth maps are followed closely, and colorizing a grey photo looked natural; watercolor, Ghibli and anime
restyle a photo. Each took 0.27 to 0.31 s. Depth, surface normals and segments of a room come in 1.0 s together, but
depth and normals are blurry, and the model only learned indoor rooms. The source images are the examples of the
Jeveration repository.

## 16 GB: load only one decoder

The Python example and the Gradio app of the project load the language model and both decoders at once: 15.1 GB. On a
16 GB card under Windows the driver then moves part of it into shared system memory. The card showed 100 % load at only
38 W (about 180 W when it really computes), and one image took 3.6 s instead of 0.2 s. So load only the decoder a task
needs: `decoder` for text to image, `source_decoder` for image to image, neither for depth, normals and segments. With
one decoder 13.9 GB are taken, at most 14.2 GB. The command-line scripts of the project already load only one.

## Setup on Windows

In Git Bash with [uv](https://docs.astral.sh/uv/). On Windows, `pip install -r requirements.txt` brings torch without
CUDA and no Triton, so step by step:

```bash
git clone https://github.com/Carol-lyh/Jeveration
cd Jeveration
uv venv --python 3.12 .venv
PY=.venv/Scripts/python.exe
# torch and torchvision together from the CUDA 12.8 index (runs on an RTX 50 too), then hold them
uv pip install --python $PY torch==2.7.1 torchvision==0.22.1 --index-url https://download.pytorch.org/whl/cu128
printf 'torch==2.7.1\ntorchvision==0.22.1\n' > constraints.txt
grep -vE '^(torch|flash-linear-attention)==' requirements.txt > req_rest.txt
uv pip install --python $PY -r req_rest.txt --constraint constraints.txt
# flash-linear-attention needs Triton, on Windows triton-windows
uv pip install --python $PY "triton-windows>=3.3,<3.4" --constraint constraints.txt
uv pip install --python $PY flash-linear-attention==0.5.2 --constraint constraints.txt
.venv/Scripts/hf download linlinlinlinsdada/Jeveration --local-dir weights
```

Without the constraint, open_clip pulled a newer torchvision, and that replaced torch with the build without CUDA. At the
first start the pipeline downloads Qwen3.5-4B, TA-TiTok and the CLIP text tower from Hugging Face; with the 6.5 GB of
weights it comes to about 19 GB. transformers then warns that causal-conv1d is missing: only a small convolution runs in
plain PyTorch, and the times above already include that.

```python
from PIL import Image
from jeveration import JeverationPipeline

pipe = JeverationPipeline("weights/jeveration.pt", decoder="weights/decoder512.pt")   # one decoder only
images = pipe.text_to_image(["A stone cottage with a thatched roof and a flower garden in the countryside."],
                            pipe.generator(0))
Image.fromarray(images[0]).save("cottage.png")
```

Loading takes about 17 s, the first image about 18 s more, because Triton compiles its kernels.

<details><summary>All measurements</summary>

| RTX 5060 Ti, 16 GB | Time |
|---|---|
| Loading (language model and one decoder) | 16.6 s |
| First image (Triton compiles) | 18.1 s |
| Text to image, warm, median of 5 | 205 ms (language model 157 ms, decoder 47 ms) |
| Batch of 4 | 460 ms |
| Image to image (edges, depth, colorize, styles) | 267 to 307 ms |
| Depth map from a photo (Depth Anything V2 Small) | 0.57 s |
| Depth, normals and segments of one room | 1.04 s |
| Switching the decoder | 1.8 s |
| Both decoders loaded (15.1 GB): text to image, image to image, depth | 3.6 s, 7.6 s, 37.7 s |

The same seed gave the same image twice in a row. One kernel of flash-linear-attention keeps its autotuning on this card,
so a seed can come out slightly differently in another process.

Jeveration ran on Windows 11 with torch 2.7.1 (CUDA 12.8), flash-linear-attention 0.5.2 and triton-windows 3.3.1, warm
after two images. Krea 2 Turbo and Qwen-Image-2512 ran in NVAI-open 1.1.0 with their default settings (the Wuli Turbo
LoRA with 4 steps and CFG 1), seed 42, each model warmed up with one image first.

</details>
