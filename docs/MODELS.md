# The models in NVAI-open

*Deutsch: [de/MODELLE.md](de/MODELLE.md)*

What each model can do, how to address it, how long it takes and where it fails. It applies to the app, to Claude
Code with the `nvai` MCP server and to your own programs using the REST API. Everything was measured on an RTX 5060 Ti
with 16 GB unless stated otherwise; what comes from a vendor is marked as such. The four image models side by side,
with the same prompts and seeds: [MODEL_COMPARISON.md](MODEL_COMPARISON.md).

- [Images](#images): Qwen-Image-2512, FLUX 3 Image Klein, Krea 2, MOSS-Image, Kromoss, RealVisXL, MiniMax H3-Image
- [Video](#video): LTX-2.5, MiniMax H3, others
- [Sound](#sound), [3D](#3d), [Old photos](#old-photos)
- [Censored or uncensored](#censored-or-uncensored), [On the Mac](#on-the-mac), [For programs](#for-programs)

## At a glance

| | **Qwen-Image-2512** | **FLUX 3 Image Klein** | **Krea 2 Turbo** | **MOSS-Image** |
|---|---|---|---|---|
| Model ID | `qwen-image-2512-nvfp4` | `flux3-klein-nvfp4` | `krea2-turbo-nvfp4` | `moss-image-sft-int8` |
| Vendor | Alibaba (Qwen) | Black Forest Labs | Krea.ai | OpenMOSS |
| Steps / CFG | 50 / 4 | 16 / 1 | 8 / 1 | 50 / 3 |
| Negative prompt | works | no effect | no effect | works |
| Reference images | – | up to 10 | 1–2 as a style template | – |
| Text in the image | letter-perfect | correct in 3 of 3 | letter-perfect | letter-perfect, the cleanest |
| Time per 1024² image | ~100 s | ~30 s, 13–16 s for a known prompt | ~20 s | ~51 s |
| License | Apache-2.0 | FLUX Kommunity License: below US$5M revenue, review every image | Krea 2 Community License: below US$1M revenue, review every image | Apache-2.0 |
| Best for | final assets, construction, text | editing, the same character in several images, layout | photographic look, hands and faces | posters, signs, layout |

**Parts with their own license (since 1.8.3):** besides the model, NVAI-open loads parts from other makers (text
encoder, VAE, LoRA). Under "Models" every model shows those whose license differs or that are not commercial
everywhere, and `list_models` names them as `license_parts`. Here: FLUX 3 Klein and Krea 2 use Qwen3-VL as text
encoder and a VAE under Apache-2.0, more permissive than the model; the model's license decides. For commercial work
watch out for the Gemma Terms of Use (text encoder of LTX-2.3 and Stable Audio 3) and Kandinsky's VAEs (Tencent: not
in the EU, the UK and South Korea; the Kandinsky 6 sound VAE: non-commercial). LTX-2.5's text encoder is Gemma 4
(Apache-2.0), every part of Wan 2.2 is Apache-2.0.

## Which model for what

| Task | Model |
|---|---|
| Final asset: object, figure, icon, scene | **Qwen-Image-2512** |
| Lettering, signs, posters, layout with a lot of text | **MOSS-Image** or Qwen-Image-2512 |
| Construction must be right (fastenings, hinges, handles) | **Qwen-Image-2512** |
| A photo with little AI look, natural hands and faces | **Krea 2**, name the framing |
| Change part of an existing image, keep the rest | **FLUX 3** with the image as a reference |
| The same character or object in several images | **FLUX 3** with a reference image |
| Several objects at fixed positions | **FLUX 3** with bounding boxes |
| Start images where direction and construction must be right (vehicles in a chase, a figure strapped into a frame) | **MiniMax H3-Image** (separate license in the EU, UK, South Korea and USA), the cards as `<Picture n>` |
| Quick drafts | **Jeveration** (8 drafts in ~2.5 s, NVIDIA 16 GB, then "⇧ Finish"), FLUX 3 (~8 s), Krea 2 (~11 s) or `qwen-image-2512-lightning` (~17 s) |
| Only a few words of prompt | first **✨ Expand prompt**, then any model |
| Video with sound | **LTX-2.5** |
| Video with sound for private projects, when you have time | **MAGI-2** (non-commercial only, 134 GB, about 15 minutes for 5 s) |
| Instrumental music / sound effects | **Stable Audio 3** / **Stable Audio Open** |
| Narrator voice, dialogue lines | **Qwen3-TTS** (described voice), **Chatterbox** (a real person's voice from a recording, Turkish and 18 more languages) |
| 3D model from an image | **TripoSG** (shape) or **TRELLIS.2** (with textures) |
| Restore or colorize an old photo | the **Restore** tab: FLUX 3 and SeedVR2 |
| Historically accurate vehicles (Panzer IV, Kübelwagen …) | **none**, see [Known pitfalls](#known-pitfalls) |

Without a `model_id`, NVAI-open uses the active model of the kind. Every model starts with its measured best settings,
and a short tip under the model choice says what to watch for.

---

## Images

### Qwen-Image-2512 (`qwen-image-2512-nvfp4`)

20B parameters, in NVFP4 14.9 GB (RTX 50 computes this format in hardware); text encoder Qwen2.5-VL-7B, 24.5 GB
download in all. 50 steps, CFG 4, Apache-2.0.

- **Letter-perfect text** as written in quotation marks in the prompt.
- **Construction:** the rope handles of a crate ran through drilled holes; the distilled Lightning version laid them
  on the wood without any hold.
- **The negative prompt works.** Left empty, NVAI-open uses the one from Qwen's model card (low resolution, deformed
  hands, waxy or AI look, distorted text).
- **Refine instead of reroll:** `image_asset_id` with `denoise` (0.3 gentle, 0.5 clear), with any seed except the source
  image's: the same noise twice made the sky grainy. Since 1.10.0 NVAI-open changes it by itself then. `hires=True` adds
  a second pass for hands, faces and fine technical detail.
- **Native sizes give more detail** (trained at about 1.76 MP), at twice the time:

| Native size | Use for |
|---|---|
| 1328 × 1328 | objects, icons |
| 1056 × 1584 | standing figures |
| 1584 × 1056 | vehicles, scenes |
| 928 × 1664 / 1664 × 928 | panoramas |

Times: 1024² about 100 s, 1328² about 200 s, Lightning (8 steps) about 17 s; the first job after a start adds 15–30 s.

Prompt in whole English sentences: medium and style first, then the subject with material, color, condition and
construction, then light and background; text verbatim in quotation marks.

```
Studio product photograph of a weathered wooden ammunition crate. Black stenciled letters on
the front read "MUNITION 7,92". Rope handles pass through drilled holes in the side boards.
Plain light grey background, soft even light.
```

State the construction (whatever is not written down gets invented), name exactly one view, describe people's origin
as region plus features ("with pale northern European features"), and leave out weighting brackets such as
`(full body:1.2)`: that is CLIP syntax and has no effect here.

**INT8 for RTX 20/30/40** (`qwen-image-2512-int8`, 20.6 GB): computed in hardware from the RTX 20 on. On the RTX
5060 Ti 119 s instead of 101 s, the same quality; on an RTX 4060 with 8 GB 653 instead of 1095 s with NVFP4.

### FLUX 3 Image Klein (`flux3-klein-nvfp4`)

Black Forest Labs, 5.6B parameters, official NVFP4 version (5.3 GB), text encoder Qwen3-VL-4B and a prompt upsampler
(Qwen3.5-9B), 20.2 GB download in all. 16 steps without guidance. The repository is gated: accept the license on
Hugging Face and store a token ([HUGGINGFACE.md](HUGGINGFACE.md)).

**The upsampler.** FLUX 3 is trained on long descriptions written by its own upsampler, and BFL advises against using it
without one. So the upsampler first turns your request into a description of 100 to 350 words, the image is made from
that, and the description comes back as **`caption`**. The same prompt always gives the same description, so a new seed
only costs the image time. The upsampler fills every gap by itself: it draped a greatcoat over soldiers like a cape and
gave them lace-up shoes. So put everything that must be right into the prompt, the **style first** (without one it
plans a photo), and if the image is wrong, read `caption` before rerolling. `upsample_prompt=False` switches it off;
do that when construction, counts or gaze must be exact (it added a second fishing line in 4 of 6 images, without it
0 of 2), and write a full description yourself.

**Reference images:** `reference_asset_ids` takes up to ten images; in the prompt they are "the first image", "the
second image" and so on. To edit, say what changes and what stays:

```
generate_image(
  prompt="Replace the rope handles with forged iron handles bolted to the side boards; "
         "keep everything else unchanged.",
  model_id="flux3-klein-nvfp4",
  reference_asset_ids=["ast_b2e2b512098a"],
)
```

Only the handles changed; boards, lettering and battens stayed. Several references combine subjects ("put the soldier
from the first image into the trench from the second image"). A single `image_asset_id` becomes the first reference.
References fix the content, not the shape: a blueprint does not make an invented vehicle true to scale.

**Placement with boxes:** append a JSON list; each box is `[top, left, bottom, right]` on a grid from 0 to 1000.

```
Studio product photograph of three separate weathered wooden ammunition crates standing side
by side on a plain light grey background, soft even light.
[{"id": "crate_1", "bbox": [430, 30, 820, 320], "desc": "a small crate with a hinged lid"},
 {"id": "crate_2", "bbox": [250, 350, 820, 650], "desc": "a tall crate with rope handles"},
 {"id": "crate_3", "bbox": [560, 680, 820, 970], "desc": "a flat, wide crate"}]
```

All three crates stood at their boxes. Do not cite the ids in the text as `<crate_1>`: the text then counts as a
finished description and skips the upsampler.

**Sizes and times:** multiples of 16, up to 2048 × 2048; a larger size gives more detail (1440² 26 s), there is no
second pass. New prompt at 1024² about 30 s, the same prompt with a new seed 13–16 s, four images 37 s, editing with a
reference about 45 s.

**INT8 for RTX 20/30/40** (`flux3-klein-int8`, BFL's official version with a smaller upsampler); according to BFL it
runs on 8 GB cards. The undistilled **Base** version (50 steps, negative prompt) brought no visible gain.

**License (FLUX Kommunity License v1.0, not legal advice):** commercial use of the images only below US$5 million annual
revenue including affiliated companies; a content filter **or** a review of every image before publishing; AI labeling
where the law requires it; BFL can terminate the license by notice; the images must not train another image model. No
EU exclusion. Without these conditions: Qwen-Image-2512.

### Krea 2 Turbo (`krea2-turbo-nvfp4`)

Krea.ai, 12B parameters, 8 steps without guidance. The text encoder is byte for byte the one of FLUX 3 and the VAE the
one of Qwen-Image, so with either installed only 7.7 GB remain to download. The files come from Comfy-Org and are not
gated. 1 to 2 MP; no negative prompt, no mask, no second pass.

| Same prompt and seed | Qwen-Image-2512 | FLUX 3 | Krea 2 Turbo |
|---|---|---|---|
| Fisherman mending a net, 1024² (with loading) | 160 s | 36 s | 41 s |
| Crate with lettering, 1024² | 109 s | 31 s | 21 s |
| Explorer in full body, 832 × 1216 | 113 s | 32 s | 20 s |

![Explorer in full body, same prompt and seed: Qwen-Image-2512, FLUX 3 and Krea 2 Turbo](images/compare-krea2.jpg)

The most photographic of the three: natural hands and faces, texture instead of a smooth AI look, lettering exact.
**Name the framing:** the fisherman's head was cut off in 3 of 3 images; with "Medium shot from the waist up, his whole
head and face inside the frame" it was in the frame in 2 of 2. Krea 2 is trained on detailed descriptions, so expand a
few words with ✨ Expand prompt first. 2 MP (1408²) takes 37 s.

**Style template:** with ostris' style LoRA (0.46 GB, under "Models" → "Download extras") Krea 2 takes one or two
images in `reference_asset_ids` as a template: the way of painting, colors and light come from the image, the content
from the prompt. Describe only the content; light and colors come from the template even where the prompt says
otherwise, and with two templates the first one wins.

![Templates made with FLUX 3, Krea 2 without and with a style template](images/krea2-style-reference.jpg)

| Run (1024², a lighthouse in a storm) | Time | Result |
|---|---|---|
| without a template | 24 s | photographic, dark storm clouds |
| watercolor template | 48 s | watercolor in the template's pastel evening light |
| woodcut template | 41 s | woodcut in black, red and cream |

**License (Krea 2 Community License):** commercial use only below US$1 million annual revenue including affiliated
companies; a content filter or a review of every image; AI labeling where required; Krea can terminate with 30 days'
notice.

**INT8 for RTX 20/30/40** (`krea2-turbo-int8`, 13.5 GB): on a normal connection faster than NVFP4 on a card without
FP4 units (12–13 instead of 25 s).

### MOSS-Image (`moss-image-sft-int8`)

OpenMOSS, 5B parameters in INT8, Apache-2.0: text and layout without a revenue limit. Its text encoder (Qwen3.5-9B)
expands short prompts into a full description by itself, returned as `caption` (`upsample_prompt=False` switches it
off); according to OpenMOSS a JSON with "summary" and "items" sets the layout. 50 steps, cfg 3: 51 s per 1 MP image,
the first expansion about 11 s more. Text came out letter-perfect in every image; the crate's rope handles passed
through drilled holes in 3 of 3 images with 50 steps, in 2 of 3 with 25. Describe what the finished picture looks
like, with text in quotation marks and its position and typeface. Text to image only, no references or mask; an
existing character came out as a different person.

![MOSS-Image: a poster with lettering, a crate with 25 and with 50 steps](images/moss-image-en.jpg)

### Kromoss (`kromoss-int8`, since 1.10.0)

MOSS-Image, fully retrained by lodestones, who also made Chroma; Apache-2.0. Architecture, text encoder and VAE are
MOSS-Image's own, so with that installed only 5.4 GB remain to download. `kromoss-bf16` is the version for Radeons.
Trained at 1024 pixels: use 1 MP, not the 2 MP of MOSS-Image. 50 steps, cfg 3: about 45 s per image. Tested with a
carpenter at the plane, two seeds each, against MOSS-Image: Kromoss kept the whole head in the frame as asked,
MOSS-Image cut it off at the top both times; hands and tool were cleaner with MOSS-Image. A storybook drawing came out
as real ink and watercolor. Otherwise as with MOSS-Image: describe the finished picture, `upsample_prompt=False` if the
prompt should be taken literally, text to image only. Without a negative prompt of your own the one from MOSS-Image
applies, and it contains "nsfw".

### RealVisXL V5.0 (`realvisxl-v5`, since 1.10.0)

SDXL fine-tune by SG161222 for photos of people: 6.5 GB, runs on every card from 8 GB, also through Vulkan on older
Radeons, GeForce GTX and Intel Arc. Start with "photo of …", then person, clothing, place, light and lens, below about
55 words. LoRAs for SDXL, start image, mask, extending and the second pass work. The preselected 50 steps are worth it;
the same prompt (an old fisherman mending a net, 832 × 1216) with three seeds each:

| Steps | Time (RTX 5060 Ti) | Hands |
|---|---|---|
| **50, DPM++ 2M Karras** (preselected) | 21 s, through Vulkan 38 s | clean in 3 of 3 |
| 28, DPM++ 2M Karras | 13 s | one deformed in 1 of 3 |
| 30, DPM++ SDE Karras | 28 s | clean in 3 of 3 |

### Jeveration (`jeveration`, since 1.2.0)

Not a diffusion model: a frozen Qwen3.5-4B with adapters writes all 128 image tokens in one pass, a decoder makes
512 × 512 pixels of them (National University of Singapore, Apache-2.0). Eight drafts in about 2.5 s, 135 to 170 ms
per image on an RTX 5060 Ti; composition and light work, lettering does not, construction and faces stay rough. Under the
results, "⇧ Finish" gives the picked draft to Qwen-Image-2512 as the start image (denoise 0.55, Wuli Turbo LoRA, 4
steps, about 22 s): layout and light stayed, the angle in 4 of 6 images, "SUPPLIES" was right in 5 of 6. Only text to
image at 512 × 512, no references, mask or LoRAs. Windows with an NVIDIA RTX 30 or newer and 16 GB (about 9 to 10 GB in use);
17.9 GB download. Measurements and the test before: [JEVERATION.md](JEVERATION.md).

```json
POST /api/generate/image
{"model_id": "jeveration", "prompt": "Photograph of a weathered wooden supply crate …", "batch_size": 8}

POST /api/generate/image
{"model_id": "qwen-image-2512-nvfp4", "prompt": "<the same prompt>", "image_asset_id": "<draft>", "denoise": 0.55,
 "width": 1024, "height": 1024, "steps": 4, "cfg": 1,
 "loras": [{"model_id": "lora-qwen-image-2512-turbo-lora-wuli-qwen-image-2512-turbo-lora-4steps-v3.0-bf16", "strength": 1.0}]}
```

### MiniMax H3-Image (`minimax-h3-image-nvfp4`, since 1.9.2)

> **⚠️ Not allowed in the EU, the UK, South Korea or the USA without a separate license from MiniMax.** Like the video
> model, the MiniMax H3 Image Community License excludes these territories, private use and the images included;
> without such a license, do not publish its images. The image model has its own request form (MiniMax account required):
> <https://platform.minimax.io/console/license>. The app marks the model and every result in red until the box
> "I have obtained permission" is ticked under "Models". NVAI-open filters nothing.

The image model derived from the H3 video model (MiniMax, 33B parameters; built in is Comfy-Org's pruned NVFP4
version, 12.5 GB, for RTX 50; the 15.7 GB text encoder is the same file as for the H3 video model). Text to image and
new pictures from up to 16 reference images, named `<Picture 1>`, `<Picture 2>` … in the prompt; 6 steps, CFG 1,
euler/simple, the negative prompt has no effect; graph after ComfyUI's templates without the prompt expander. Working
range 4 to 20 MP according to the template (best around 16 MP); NVAI-open accepts up to 6272 pixels per side for it
(other models 2560). It renders one picture per pass: `batch_size` works, the pictures are made one after another from
the same conditioning.

Measured on an RTX 5060 Ti 16 GB against FLUX 3 Klein on two start images of a music video (the same four references,
prompts and seeds, two pictures each): the driving direction (a truck following a pickup) and the construction (a
guitarist strapped into a steel frame with a harness) were right in 8 of 8 pictures, with FLUX 3 in 1 of 4; both
matched the characters and their poses, FLUX 3 the face a touch more closely. Colors and contrast come out stronger,
with sharpening halos, also at 8 MP. Two pictures took 149–165 s at 1920 × 1088 (FLUX 3: 116–119 s), about the same at
2560 × 1440: about 7 GB spill into shared memory either way, since text encoder and model do not fit into 16 GB together.

![The same start image with four references, prompt and seed: with FLUX 3 Klein the red truck drives towards the pickup in both pictures, with MiniMax H3-Image it follows it in both](images/h3-image-direction.jpg)

**Character Swap LoRA** (`minimax-h3-image-character-swap-v1`, by akatz-ai, 155 MB): `<Picture 1>` is the scene,
`<Picture 2>` the character; strength 1.0, about 1 MP in the scene's aspect ratio. In the test it replaced a guitarist
with a different character from a card: face, mask and armor came from the card, pose, guitar, vehicle, light and
camera angle stayed (two pictures in about 90 s at 1344 × 768). Its card says it was tested on the INT8 version; on
NVFP4 it worked.

```json
POST /api/generate/image
{"model_id": "minimax-h3-image-nvfp4", "width": 2880, "height": 1632, "batch_size": 2,
 "reference_asset_ids": ["<pickup>", "<drummer>"],
 "prompt": "A cinematic film still in harsh afternoon sunlight: the faded blue pickup from <Picture 1> races towards the camera across orange desert sand; on its cargo bed the man from <Picture 2> plays the drums …"}

POST /api/generate/image
{"model_id": "minimax-h3-image-nvfp4", "width": 1344, "height": 768,
 "reference_asset_ids": ["<scene>", "<character>"],
 "loras": [{"model_id": "minimax-h3-image-character-swap-v1", "strength": 1.0}],
 "prompt": "Replace the man on the front bumper in <Picture 1> with the character from <Picture 2>. Keep his position, his pose and the guitar in his hands. Preserve the background and everything else in the scene."}
```

### Fill and extend

- **Fill** (`mask_asset_id`, white = new, black = keep, with `image_asset_id` and `denoise=1.0`): Qwen-Image-2512 turned
  "MUNITION 7,92" on a crate into "FLAK 88" in the same stencil font; outside the mask the image stayed as it was.
  FLUX 3 fills through a reference: NVAI-open greys the area, FLUX paints it, and only the area goes back in place. Good
  for removing and adding (crates removed, a seagull added, 60–70 s). To rewrite something that is already there, such
  as a sign, edit with a reference instead.
- **Fill in the app** (since 1.9.2): Generate → Image → "Fill an area (rectangle)", choose the source image and drag
  one or more rectangles on it. With FLUX 3 a character from the project's cards goes along as a further reference
  ("the man from the second image …"): a wrong guitarist in a finished start image was replaced by the one from the
  card, face and war paint included, the rest of the picture pixel for pixel unchanged. Leave room for what comes in:
  a standing person needs space above the head, a tight box cut it off. The inserted area is matched to the colours
  around it (in the test the repainted sky was 5.6 levels off on average without it, 1.7 with it).
- **Extend** (`outpaint=[left, top, right, bottom]` in pixels): use FLUX 3. It continues the scene on a grey border;
  because it never returns the picture exactly in place (it zoomed in by 25–42 % with a border on all sides),
  NVAI-open extends one axis at a time, measures the offset, moves the result back and puts the original in pixel for
  pixel. Qwen-Image-2512 extends through a mask, but painted the border as a separate scene with a hard edge. With
  `outpaint_fit=[width, height]` (since 1.11.0) the picture is scaled first, so a portrait photo becomes a wide picture
  of exactly the size you need. In the Studio, "⤢ Extend picture" does this for the project's format
  ([manual](STUDIO.md#extend-a-picture)).

### Structure from a template

Since 1.11.0 a picture can set where things are while the prompt says what they are: the pose of a person, the
outline of a vehicle, the arrangement from your own sketch or a depth map from Blender. Tick **Structure from a
template** under Generate → Image, or open the section of the same name on a still or start image in the Studio.

| Kind | Template | Good for |
|---|---|---|
| Outlines (`canny`) | photo or drawing | vehicles, buildings, objects: shape, position and size |
| Pose (`pose`) | photo with people | only the pose, hands and direction of the head included |
| Sketch (`sketch`) | dark strokes on a light background | your own idea, rough is enough |
| Finished template (`none`) | depth map (near = bright), white lines on black, stick figures, a grey picture | scenes blocked out in Blender |

It works with Qwen-Image-2512 and its add-on **Qwen-Image-2512 ControlNet** (Alibaba PAI, Apache-2.0, 3.5 GB; "Pose" also
needs SDPose, 2 GB, which you already have if you use "Swap in the video"). NVAI-open switches to that model by itself.
"How strict" stands at the value measured for each kind: 50 % for a sketch, 80 % for the others. A sketch at 80 % follows every
stroke, but the picture looks flat and cut out; below 40 % things start to move. Write a detailed prompt. An RTX 5060 Ti takes
about two minutes for 1216 × 832, some 40 % more than without a template. Qwen-Image-2512 takes no reference
pictures, so a character card is only known by its description: for the exact face, put the person in afterwards with
FLUX 3 ("Fill an area" with the card).

```jsonc
// POST /api/generate/image
{"model_id": "qwen-image-2512-nvfp4", "width": 1584, "height": 1056,
 "controlnet_image_asset_id": "<sketch or photo>", "controlnet_preprocess": "sketch",
 "prompt": "A photograph of a red delivery van seen from the side, parked in front of a brick warehouse at noon …"}
```

### Expand prompt

**✨ Expand prompt** (MCP `expand_prompt`, REST `POST /api/prompt/expand`) writes the full description from a few
words in any language. It works for every tab: images, video (motion, camera, setting, light; with LTX-2.5 also the
sound; with a start image only the motion), several shots, sound effects, music for Stable Audio 3 and 3D. With "a
medieval blacksmith", Qwen-Image-2512 painted a warrior in leather armor; with the expanded text a working forge with
anvil, tongs and sparks. It also gave the smith a helmet: read the text and delete what you don't want.

Images, sound and 3D are written by FLUX 3's upsampler (13–16 s, FLUX 3 has to be downloaded). Videos are written since
1.9.16 by a plain language model in 2 to 7 s: Qwen3.5-9B, which comes with MOSS-Image, otherwise Qwen3-VL-4B, which comes
with FLUX 3 and Krea 2. The upsampler describes a still picture in about 200 words there as well, and shortening the text
cut away the action. A **scene in the Studio** gets one text for the start image and the clip (`target: "scene"`): first
what is seen, then "Then …" for what happens later, the camera and the sound. Spoken words in quotation marks stay letter
by letter and in their language, and nobody gets words you did not write.

![Qwen-Image-2512 with "a medieval blacksmith" and with the expanded prompt](images/expand-prompt.jpg)

### More models: the search and your own files

**"Models" → "Search models and LoRAs"** looks on Hugging Face. NVAI-open reads the header of the best file of each hit
(a few kilobytes) and puts what runs here first, with size and license; the rest is folded away with the reason. A name,
an `owner/repo` or the address of a Hugging Face page all work.

**"Models" → "Add your own files"** links models and LoRAs that are already on this computer, for example those of
ComfyUI: choose a folder, NVAI-open says what each file is, one click links it. The files stay where they are, nothing is
copied, moved or deleted; "Take off the list" removes only the entry.

What runs:

- **A diffusion model on its own** (a fine-tune or a merge). NVAI-open compares its structure with the catalog and
  computes it like the catalog model built the same way, with that model's text encoder, VAE and settings; missing parts
  are downloaded with it. That covers Qwen-Image, FLUX 3, Krea 2, MOSS-Image, Z-Image, Chroma, Wan 2.1 and 2.2 and
  LTX-2.5.
- **Complete SDXL and SD 1.5 checkpoints** (Pony, Illustrious, Juggernaut …).
- **LoRAs** for every model that takes them, FLUX 3, Krea 2 and MOSS-Image included.
- **Wan 2.2 A14B** as a pair: NVAI-open finds the second file (high and low noise) by its name.

What doesn't: GGUF files (those come only from the catalog), the folder layout of diffusers, split files, and structures
the catalog has no model for.

Two things to check on the model's page: **steps and CFG** (they come from the catalog model; a version with "4steps" or
"lightning" in its name gets its own, for a "raw" or "base" version enter the values from its page) and the **license**: a
fine-tune stays bound to the license of the model it was made from.

A linked file runs on a [rented server](REMOTE_GPU.md) too; "Send to the server" on its card copies it there.

### Your own LoRAs

A LoRA you trained yourself (ai-toolkit, kohya_ss, OneTrainer, musubi-tuner …) or got elsewhere: "Models" → "Add your
own files". NVAI-open reads the file header first, shows which models the LoRA fits and lets you change the assignment
later. Which models take LoRAs, the steps, the tested LoRAs and the REST calls: [LORAS.md](LORAS.md).

### Your hardware

Under "Models", **Your hardware** shows which graphics card NVAI-open computes on, how it computes (NVFP4 on RTX 50,
INT8 on older NVIDIA cards and most Radeons, FP8 or bf16 on a Radeon RX 9000 with 16 GB, Vulkan on older cards) and roughly how fast it is compared with the RTX 5060 Ti 16 GB all
times were measured on. Every model then shows the typical time for one job on your card, and so does the model
choice in the Generate tab and the Studio's assistant.

![Under "Models": your graphics card from the hardware catalog, and the time for one job on every model](images/models-hardware.jpg)

Behind it is a hardware catalog with 176 graphics cards and chips: NVIDIA GTX 900 to RTX 50 including laptops and
workstation cards, AMD Radeon RX 5000 to 9000, and Apple M1 to M6, each with memory, bandwidth and dense compute per
precision, with sources (`server/nvai/hardware.json`). The speed is an estimate from those figures: an RTX 50 is compared
by its FP4 throughput, an RTX 20, 30 or 40 by its INT8 throughput, a Radeon by FP8 or INT8 with a discount for ROCm. On
the same card INT8 runs almost as fast as NVFP4 (measured with four models, about a tenth slower). Cards that are not in
the catalog get a cautious value for their generation. Once you have run a few jobs, the assistant uses your real times
instead.

**Older Radeons and Intel cards** (RX 5000, Vega, Polaris, Intel Arc) compute through Vulkan since 0.5.35: FLUX.2
Klein 4B, Z-Image Turbo, FLUX 3 Image Klein (all three as GGUF) and the SDXL models for images, LTX-2.5 with sound
(GGUF, from 32 GB of system memory), Wan 2.1 T2V 1.3B and Wan 2.2 TI2V 5B (start image) for video, Stable Audio 3 (Vulkan) for sound and Qwen3-TTS for the voice; Generate and
the Studio pick them by themselves. How much graphics memory they may use follows the free memory of the card, adjustable
since 1.9.15 ([CARDS.md](CARDS.md#graphics-memory-through-vulkan)). On the RTX 5060 Ti limited to an 8 GB card and without its matrix
units, like an RX 5700 XT: SDXL 1024² with 28 steps in 57 s (CUDA 16 s, DirectML until 0.5.34: 83 s), 30 s of music in
8 s. Details: [DIRECTML.md](DIRECTML.md). On the RX 5000 and RX 6500/6400, ComfyUI with ROCm can be chosen instead
since 0.5.38 (experimental, [INSTALL.md](INSTALL.md#amd-radeon-and-several-graphics-cards-experimental)); then the
recommendations of the other Radeons apply. Radeons with ROCm and 8 GB (RX 6600, RX 7600 and the like) also get the
GGUF models, because the INT8 versions do not fit into their memory; those few compute through Vulkan.

On these cards the time on every model is a rough estimate: the measurement of the card class from
[CARDS.md](CARDS.md), scaled by the card's compute power (an RX 580 about 3.8 times, an RX 5700 XT about 2.4 times
the measured time). After two runs of your own, your real times count.

### Same configuration, new CPU and PCIe 5.0

On 31 December 2026 our test computer got a new board and processor. The graphics card, its driver, ComfyUI 0.50, the models,
settings and seeds stayed the same, and both columns ran the same build of the program (the one after 1.15.0).

| Minutes per job, RTX 5060 Ti 16 GB alone | Ryzen 7 5700X, PCIe 4.0 | Core i7-14700K, PCIe 5.0 | saved |
|---|---|---|---|
| LTX-2.5, 1920 × 1088 with DFR, 5 s: first clip, loading included | 3:57 | 3:41 | 7 % |
| LTX-2.5, the same: every further clip | 3:24 | 3:08 | 8 % |
| LTX-2.5, the same with a start image, loading included | 4:06 | 3:32 | 14 % |
| LTX-2.5, the same with fast decoding, loading included | 3:07 | 2:52 | 8 % |
| LTX-2.5, 1280 × 704, 5 s | 1:16 | 1:03 | 17 % |
| LTX-2.5, 1280 × 704, 5 s, fast decoding | 0:56 | 0:54 | 3 % |
| MiniMax H3 "Best picture", 1920 × 1056, 5.2 s, loading included | 5:55 | 5:37 | 5 % |
| MAGI-2, 1920 × 1088, 2 s, loading included | 6:56 | 6:49 | 2 % |
| Swap in the video, 1920 × 1088, 5 s | 6:57 | 6:11 | 11 % |
| Recompute a face, 1920 × 1088, 5 s | 2:18 | 2:04 | 11 % |

- **To the card:** 22 to 23 GB/s instead of 14 GB/s (measured, eight lanes each). System memory: 64 GB of DDR4, 3600 before, 3200 now.
- **What it brings:** 2 to 17 % less time, most for LTX-2.5 at 1280 × 704 and with a start image, least for MAGI-2. Board, processor and case changed together, and in the new case the card ran cooler (78 to 80 °C instead of 84 °C in a row of clips), so these runs cannot tell the shares apart. Each row is one run, the row of clips three.
- All other times on this page come from the first computer.

### Setup assistant (since 1.5.0)

**Set up …** in the menu of the memory display at the top (click the bar, below the compute engine) opens the setup
assistant; after an update it opens once by itself.
It works by fixed rules, without an AI model, in three steps:

1. **Your computer:** system, processor, system RAM, graphics card with driver, PyTorch, and the drive of the model
   folder. It reads a piece of the largest model past the Windows cache and warns when the drive is slow (below
   200 MB/s, a USB drive or a hard disk) or nearly full (below 80 GB), with a faster internal SSD as a suggestion if
   there is one. Measured here: about 5,400 MB/s on an NVMe SSD, about 545 MB/s on a SATA SSD. With two graphics cards it
   first asks whether to test both: one paints a picture while the other speaks a sentence.
2. **Set up:** per task (video with sound, start images, images, music, sound effects, narrator voice, old photos) the
   model for this card, with size and the typical time. *Automatic* takes the recommended ones, *Choose yourself*
   offers the alternatives. If the first choice would take more than five minutes per image on this card, it takes
   the fastest recommended one instead. Downloads run in the background; the models become active once they are there.
3. **Test and start:** one test image shows that everything works and how long it took next to the estimate.

![The setup assistant: the computer with a measured model drive, then the models per task](images/setup-assistant.jpg)

REST: `GET /api/setup` (`?analyze=false` without the check), `PUT /api/setup {mode, tasks}`; MCP: `system_check`.

### NVFP4 or INT8

Only RTX 50 computes NVFP4 in hardware; RTX 20, 30 and 40 compute INT8. NVAI-open marks the right version as
`recommended` and explains other ones in `gpu_note`. A model larger than the graphics memory still runs, because
ComfyUI streams parts from system memory: on a normal connection that cost little (Krea 2 INT8 with 8 GB 13.0 instead
of 12.2 s). Only on a slow connection such as a riser (PCIe 3.0 x4) was NVFP4 ahead where only it fit into the memory.

| First / next image, 1024² | Krea 2 NVFP4 | Krea 2 INT8 | Qwen NVFP4 | Qwen INT8 |
|---|---|---|---|---|
| without FP4 units, 16 GB, PCIe 4.0 x8 | 29.8 / 25.0 s | 17.5 / 12.2 s | 226.9 / 214.0 s | 127.2 / 118.6 s |
| RTX 4060, 8 GB, riser | 46 s | 193 / 82 s | 1095 s | 653 s |

**INT8 attention for images (since 1.6.0, a switch):** in the menu of the memory display at the top, "INT8 attention
for images too" computes the attention of Qwen-Image-2512, FLUX 3 Klein and Krea 2 in INT8, like LTX-2.5 and Wan already
do. Measured on the RTX 5060 Ti with 1.16.0, 1024 × 1024, warm: Qwen 50 steps 46 instead of 53 s, FLUX 3 12 % and
Krea 2 5 % less time. The same seed gives a different picture (the lettering was right in all eight pictures
with lettering, one rope handle sat wrong), so it is off by default. It appears on NVIDIA from RTX 20 and on Radeons with
the RDNA switch on.

---

## Video

### LTX-2.5

`ltx25-distilled-nvfp4` (RTX 50) or `-int8`: picture and sound in one pass, MP4 at 24 fps. LTX-2.x Community License
([text](https://github.com/Lightricks/LTX-2/blob/main/LICENSE-2_x)): free below US$10 million annual revenue, affiliated companies included; label what you publish as AI-generated;
the repository is gated. Sizes are multiples of 64 (1280 × 704, 1920 × 1088), lengths
8n+1 frames (97 = 4 s, 121 = 5 s), up to 20 s. On 16 GB keep a clip at 1920 × 832 to 6 s at most; longer scenes are
made of several clips.

**W4A8 (`ltx25-distilled-w4a8`, since 1.8.0):** transformer and text encoder with 4-bit weights, computed with INT8
kernels (quantized by neuregex in ComfyUI's own format, same license): 12.5 instead of 21.5 GB and 10.6 instead of
15.4 GB, 26.5 GB to download in all. Measured on an RTX 5060 Ti (5 s from text, INT8 attention): as fast as NVFP4
(720p 60 instead of 62 s, the first job 88 instead of 96 s; 1080p 170 instead of 172 s), an equivalent picture (one
scene, faces clean, slightly sharper) and a peak of 11.3 instead of 15.8 GB of system memory in the first job. NVAI-open
recommends it on RTX 30 and 40 cards whose graphics memory cannot hold the INT8 transformer (up to 16 GB; by neuregex's
measurement on an L40S limited to 16 GB 70 instead of 232 s with the INT8 files). With 24 GB INT8 stays, on RTX 20
too (it would unpack W4A8 layer by layer), on RTX 50 NVFP4.

![LTX-2.5, the same prompt and seed at 1920 × 1088, frame 60: NVFP4 in 172 s and W4A8 in 170 s, both with the baker, the steam and the customer](images/ltx-w4a8.jpg)

| Way | Parameter | Measured |
|---|---|---|
| Text to video | – | 5 s at 1280 × 704 in 36 s, 1920 × 1088 in about 81 s |
| Start image | `image_asset_id` | 5 s at 1280 × 704 in 41 s |
| Start and end image | `end_image_asset_id` | 5 s at 1280 × 704 in 55 s, 5 s at 1920 × 1088 in about 115 s; first and last frame match the two images |
| Loop | `loop=True` | 4 s at 1280 × 704 in 40 s, 5 s at 1920 × 1088 in 111 s; only with a still camera, otherwise the last frames fall apart |
| Given sound | `audio_asset_id` | 20 s of brass band → a 20 s clip at 1024 × 576 in 270 s, the sound unchanged. LTX-2.5 moves the lips 0.09–0.25 s too early; since 1.11.0 that is corrected (`lip_delay_ms`) |
| Several shots | `expand_prompt(target="video_multishot")` | 8 s at 1280 × 704 in 113 s, two shots with a clean cut, the same person |
| Extend | `extend_asset_id` | 5 s + 4 s at 1920 × 1088 in 212 s, no visible seam |
| Chain | `chain_asset_id` | the new clip takes over the last second of the given one and continues its motion |
| Automatic length | `auto_duration=True` | a door that opens slowly: 3 s |
| Layout to render (since 0.5.36) | `guide_asset_id` | a grey blocking animation, 57 frames at 1280 × 704, in 101 s |
| Faster attention (preselected) | `int8_attention` | NVIDIA from the RTX 20 series: 1080p 5 s in 168 instead of 209 s, DFR from a start image 300 instead of 404 s, 720p 5 s in 76 instead of 93 s, a loop 78 instead of 94 s; the same faces and sharpness |
| Spark, sparse attention (preselected since 1.14.0) | `sparse_attention`, `"off"` computes without it | RTX 30 and newer, 1080p with DFR: 5 s in 107 instead of 140 s, 8 s in 172 s, 15 s in 375 s. The longer the clip, the more it saves; since 1.16.0 also with an end image, a loop and 48 fps |
| Own compute kernels (Triton, preselected) | `own_kernels`, `false` computes without them (since 1.19.0) | steps and decoding, RTX 30 and newer: 5 s at 1080p with DFR in 107 instead of 188 s, [as accurate as ComfyUI's way](PERFORMANCE.md). The result names them in `meta.own_kernels`. The same field works for Qwen-Image, FLUX 3 and Krea 2 (`features.own_kernels`) |
| Seamless decoding (since 1.6.1) | automatic | ComfyUI's tiled decoding gave the LTX-2.5 decoder fresh noise for every block of 64 frames: in a 5 s clip the frames at 2.3 and 4.7 s were a blend of two versions, a quarter less sharp, and the face changed after them. NVAI-open's own node decodes the clip in one piece over time, since 1.16.0 with its own kernels: 5 s at 1080p in 23 instead of 69 s on NVIDIA cards from the RTX 30 on ([how](PERFORMANCE.md#the-decoder-of-ltx-25)). Its tiles overlap by 128 pixels and leave out their outer edge, where the decoder is up to 42 of 255 levels off: no steps in brightness or colour where two tiles meet |

![The face at 2.25 to 2.42 s of a 5 s clip, decoded from the same latent: up to 1.6.0 frame 56 is a blend and the face changes after it, in 1.6.1 it stays the same](images/ltx-decode-161.jpg)

**Fast decoding (since 1.7.0, `fast_decode`):** under the video extras, "Decoding: fast" uses LTX-2.5's convolutional VAE (1.45 GB, "Download extras") instead of the diffusion decoder, in one piece over time like the other one and, on an NVIDIA card, without tiles. 5 s at 1080p are decoded in 20 s, at 720p in 8 s. The exact decoder needs 23 and 10 s on an NVIDIA card from the RTX 30 on since 1.16.0, so the fast one hardly pays off there; on other cards it saves about two thirds of the decoding time. The decoder needs at most 5.5 GB, so an 8 GB card can do it too. The picture gets a little more contrast and colour (34 dB to the exact decoder), no seams. Good for drafts and long runs; the exact decoder stays the default.

![The same 720p clip at frame 60: left the exact diffusion decoder, right the fast convolutional VAE](images/ltx-fast-decode.jpg)

- **Best quality (DFR)** (`quality="dfr"`): the default once Lightricks' detail LoRA is installed. Faces and fabric
  stay sharp over the whole clip (edge sharpness after 2 s 625 instead of 211), in about 33% more time
  (5 s at 1080p: about 107 instead of 81 s). Not with an end image or a loop.

![The face after 2 s at full resolution: DFR in 0.5.8, the standard path and DFR in 0.5.9](images/dfr-before-after.jpg)

- **End image and loop hold the face and the framing** (similarity to the start image 0.80–1.0 over 5 s instead of
  0.3–0.4). The price: whatever is the same in both images stands still in between, water and smoke included, even if
  the prompt asks them to move. For a moving background give only a start image.
- **Sound:** describe it as loud as it should be. Speech and a forge came out at −14 to −18 LUFS, a campfire that
  "crackles softly" at −41 to −52. Every video's sound goes through a limiter at −2.5 dBFS; a track quieter
  than −23 LUFS is first raised as a whole to −23 LUFS (at most +36 dB, without compression), so quiet scenes stay
  audible.
- **LoRAs** ("Recommended LoRAs" under the video model): Cinemagraph only together with "Loop" (6 % of the picture
  moved, the face stood still); Slow Motion gives real slow motion (spray fell over 5 s instead of 1.5 s);
  `motion_speed` alone does not. Fantasy Anime and Painterly change the look clearly, Paper Cut-Out at strength 1.5.
- **48 fps** with `temporal_upscale`, **bitrate** CRF 12 (about 16 Mbit/s at 1080p; the softness comes from the
  model, not from the encoder).
- **Layout to render** (since 0.5.36): a rough grey animation, a clay render or a blocky playblast from Blender, sets
  the camera, the motion and where things sit; an image painted from its first frame (not the grey frame itself) sets the
  look, light and materials. Upload the layout on the path "Layout/Blocking", pick the painted image as the start image. Lightricks'
  Layout-To-Render IC-LoRA does the work; the first job downloads its two nodes from GitHub (LTX-2 Community License, not
  shipped with NVAI-open). No sound, at most as long as the layout.

  ![A grey blocking layout, the start image painted from its first frame, and the result where the red ball rolls like the grey sphere](images/layout-to-render.jpg)
- **Person from a photo:** FLUX 3 keeps the face from a photo and makes four start images in a role you describe
  (95–98 s), which LTX-2.5 brings to life: [PHOTO_TO_VIDEO.md](PHOTO_TO_VIDEO.md). The voice is never the person's real
  one.

**Writing the prompt** (after Lightricks): one paragraph in the present tense, 4–8 sentences: shot → place and light →
action with verbs → people by features, not feelings → camera → sound. Spoken words in quotation marks with the voice.
Keep it short: with 8 instead of 14 sentences the person moved 38–49 % less. Say stillness positively ("sits perfectly
still like a statue") and do not name what should not happen, not even negated. Traps we saw: "shouts" gives grimaces
("says firmly in a rough, deep voice" is calmer); "proud, calm expression" became a grin ("stern … does not smile" did
not); "static camera" alone still pushed in ("Static camera, a locked-off medium shot; the framing stays exactly as in
the first frame." held); thin props such as rifles that cross people morph into each other.

### LongCat-Video-Avatar 1.6: someone speaks your recording

`longcat-avatar-1.6-int8` (Meituan, weights MIT, 26.5 GB) turns a start image and a speech recording into a video in which the
person says exactly that. Lips, teeth and expression follow the sound, posture and hands follow the prompt. The recording can be
your own, a line of the narrator voice or a dialogue; the language does not matter.

- **Where:** Generate → Video, model "LongCat-Video-Avatar 1.6", with a start image and a "Recording". Under a spoken line the next
  step "Have it spoken in a video" takes that line along. In the Studio choose it in a video scene that speaks. Over MCP
  `generate_video(model_id="longcat-avatar-1.6-int8", image_asset_id=…, audio_asset_id=…)`.
- **Length and size:** as long as the recording, up to 20 s; 1280 × 704, 704 × 1280, 960 × 960, or 832 × 480 for a quicker, softer
  version. Up to 4 s come in one piece, longer clips in two or more that carry the last half second over.
- **Spark** computes only the most important parts of the attention exactly and is preselected (NVIDIA from RTX 30). It takes a
  third less time, and the face stayed the same with both people I tested, one animated and one photographic.
- **Prompt:** who speaks and how: posture, small gestures, gaze, light, camera. Not the line itself: the model paints quoted
  sentences into the picture as subtitles, so NVAI-open takes them out.
- **Recording:** clear speech without music. With music underneath the mouth stops following.
- **Which card:** NVIDIA with 16 GB or more. On smaller cards and on Radeons NVAI-open recommends LTX-2.5 with the recording as its
  sound; on a Radeon the first run after a start of ComfyUI can crash, according to an
  [open report](https://github.com/Comfy-Org/ComfyUI/issues/18055).
- **The ComfyUI nodes** (GPL-3.0) are not part of NVAI-open; it loads one fixed version from GitHub the first time.

Measured on the same scene with the same recording (704 × 1280, 4.8 s), the opening of the mouth compared with a film of the real
speaker, 1 = identical:

| | LongCat 1.6 | LTX-2.5 with the recording as sound |
|---|---|---|
| Mouth like the real one | 0.94 | 0.81 to 0.86 |
| Teeth and lips | stay clear | partly smeared |
| Time on an RTX 4080 SUPER 32 GB, 1280 × 704, with Spark | 4 s in 3.5 min, 6 s in 5.1 min | about 1.5 min |
| Time on an RTX 5060 Ti 16 GB, 1280 × 704, with Spark | 4 s in 6.5 min, 6 s in 10.5 min | about 1.7 min |
| Weakness | blinks four to six times in 4.8 s, the real person once | |

NVAI-open lets the model hear the sound 100 ms later, because its lips came that much too early; the sound in the video stays where
it is.

### MAGI-2 (since 1.15.0)

[MAGI-2](https://github.com/SandAI-org/MAGI-2) by Sand.ai makes picture and sound in one pass. It has 482 billion parameters, of
which about 27 billion compute for each piece of the picture; the rest waits on the SSD and comes onto the card when it is needed.
That is how a model of 105 GB runs on a card with 16 GB, and why it takes its time. NVAI-open uses the
[1.5-bit version by Alissonerdx](https://huggingface.co/Alissonerdx/MAGI-2-ComfyUI) with the LoRA for eight steps. First comes a
small clip (896 × 512, 12.5 frames per second), then the refiner turns it into 1920 × 1088 at 25, all in one job.

- **Where:** Generate → Video, model "MAGI-2", and in any video scene of the Studio. Over MCP
  `generate_video(model_id="magi2-qtip15-mix", …, wait=False)`.
- **What goes in:** text alone, a start image, or a sound of yours (speech, music, noise). The sound stays as it is, and the
  picture is made for it.
- **Length and size:** 2 to 8 s, 1920 × 1088 or 1088 × 1920. There is no smaller size on purpose: from an even smaller first clip it
  took about half the time, but bent thin lines such as a railing and a window frame.
- **Prompt:** whole sentences in this order: style and place, action, camera, sound. Spoken words literally in quotation marks. If
  nobody should talk, end with "No music or speech."
- **Your computer:** NVIDIA from RTX 30 with 12 GB of video memory or more (that limit is the node makers'; here a clip of 5 s took
  14 GB of my card and one of 8 s nearly all 16), 134 GB on a fast SSD, and a lot of system memory: I measured with 64 GB, the
  makers say 32 GB work but take longer. A clip of 5 s reads about 700 GB from the SSD; reading does not wear it out.
- **License: non-commercial only, and that includes the videos.** Advertising, games you sell or client work need a written
  license from Sand.ai (opensource@sand.ai). Real people only with their consent, and the results must not train other AI models.
  The author of the LoRA that brings the refiner down to one step names no license for it. The ComfyUI nodes stand under the
  model's license too, so they are not part of NVAI-open; it loads one fixed version from GitHub the first time.

Measured on an RTX 5060 Ti 16 GB with 64 GB of memory and ComfyUI 0.50:

| Clip | Time |
|---|---|
| 5.2 s at 1920 × 1088 with a start image and a spoken line | 15:00 min |
| 5.2 s at 1920 × 1088 with a start image, to a given sound | 14:48 min |
| 8.1 s at 1088 × 1920 from text | 24:12 min |
| 2 s at 1920 × 1088 from text | 6:56 min |

In my test clips faces, eyes, teeth and hands stayed clean, also while somebody speaks, hair, steam and sea moved naturally, and a
given sound came back unchanged. LTX-2.5 with the same start image and prompt was clean as well; MAGI-2 drew eyes and beard a little
more crisply, but took 15 minutes instead of 4. With a given line the lips close about a tenth of a second ahead of the sound, as with
LTX-2.5, which is hardly visible; when they have to fit exactly, take LongCat-Video-Avatar.

<details>
<summary>How NVAI-open makes it faster</summary>

PyTorch for Windows comes without FlashAttention, so the nodes compute the attention the slow way there. NVAI-open gives them the
dense INT8 attention of comfy-kitchen instead: one step of the 5-second clip takes 70 instead of 190 s, the refiner 166 instead of
201 s, with the same picture (46 dB between the two). Spark, the approximation that speeds up LTX-2.5 and MiniMax H3, brought
nothing on top (69 to 71 s per step), so MAGI-2 computes every step in full and has no switch for it.

</details>

### MiniMax H3 (since 0.5.18)

> **⚠️ Not allowed in the EU, the UK, South Korea or the USA without a separate license from MiniMax.** The MiniMax H3
> Community License excludes these territories (sections I.3 and I.5) and prohibits any use of the weights and their
> outputs there, private use included (section V.4). **Without such a license, videos and images from it must not be
> published**, stills and screenshots included. License request, also as a private person (required
> company field, e.g. "Private"): <https://platform.minimax.io/h3-license>. The app marks the model and every result in red ("Do not publish") until
> the box "I have obtained permission" is ticked under "Models". Anyone who offers third parties a tool for
> generating with MiniMax must prevent prohibited content under the license (section V.5); NVAI-open filters nothing.

Three versions, all with picture and stereo sound, 24 fps, 5 to 15 s, up to 768p: **start image** (text and optionally
a start image), **reference** (up to 9 reference images, in the prompt `<Picture 1>`, `<Picture 2>` …) and **FastH3**
(fixed 8 steps, hardly any slow motion), plus the turbo LoRAs by lightx2v.

**Character sheets (since 1.8.5):** under Generate → Video, below the reference images, and at a Studio scene with the reference version, "＋ Create character sheet" paints a sheet per person from a short description (optionally with a photo for the face): a large close-up and four full-body views (front, three-quarter, profile, back) with FLUX 3 at 1920 × 1280. The heads of the small views are only 90–140 px tall, and below about 150 px the pupils go missing, so NVAI-open then recomputes those faces from the close-up (like "Recompute face"). About 170 s per sheet on 16 GB.

**Guide video (since 1.8.5):** the reference version also takes a video that sets the camera, the timing and the
motion, for example a grey blocking from Blender with simple mannequins (path "Layout/Blocking", REST and MCP
`guide_asset_id`). The prompt calls it `<Video 1>`. Bind each person to a mannequin color ("the woman from
`<Picture 1>` is the red figure in `<Video 1>`") and say "exactly two people" when there are two. Without `<Video 1>`
in the prompt NVAI-open appends "Follow only the camera path, the timing and the motion of `<Video 1>`, never its
look." Other frame rates are converted to 24 fps, and the clip is at most as long as the video. The video goes in at
half size (672 × 384 for a 768p blocking), because at full size it would almost double the sequence. Measured on
16 GB: 8 s at 1344 × 768 with two character sheets and the blocking in 31 min (in ComfyUI, about 84 s per step instead of 19 s
without the video; tela has not been measured with a blocking yet). In the test the camera path, the couple walking away and the folded city followed the blocking, and the couple matched their character sheets (seen from behind).

**Stills from a video (since 1.9.14):** to take only the look of a person from a clip and let the prompt set the new motion, "＋ Stills from a video" below the reference images (Generate → Video and at a Studio scene; REST `POST /api/video/reference-stills`, MCP `reference_stills`) pulls sharp frames with a clearly visible face out of the video, different in time, head turn and framing, the best frontal one first, and adds them as references (CPU only, a few seconds). Address them all as the same person; "Add the sentence to the prompt" writes "The person in `<Picture 1>` … is one and the same person seen at different moments; keep exactly their face, hair and clothes." Measured on 16 GB: four stills from a 2 s waist-up clip at 768 × 432 gave a full-body walk of 5.2 s at 768 × 1344 in 300 s (tela, NVFP4): two steps toward the camera with head and shoes in frame throughout, the face like in the stills, on the street from the prompt instead of the bakery of the clip. What the person holds in the stills comes along (here a tray of bread rolls): say in the prompt what the hands do. Check every still and deselect ones with a hand in front of the face, closed eyes or a cut-off head. The guide video works the other way round: it hands over camera and motion.

**Long clips on 16 GB:** the fastest way to 1080p is two passes from a start image (Best picture, 5.2 s in 6:26 min instead of 11:22 min natively, both in ComfyUI 0.50). In ComfyUI 0.50 it renders 10.1 s in one piece (13:39 min, 44 GB of system RAM); cut a longer scene into shots. tela renders in one piece up to 13.7 s at 1344 × 768 and 7.3 s at 1920 × 1088; longer clips run in windows, and the picture can jump at their borders. In a fast chase with wide shots the faces stayed small and soft; MiniMax H3 suits calm close-ups on 16 GB. Measurements: [MINIMAX_LONG_CLIPS.md](MINIMAX_LONG_CLIPS.md).

**Prompt format and picture quality (since 1.9.14):** MiniMax H3 expects its prompt in three fields (`integrated_multimodal_description: [Shot 1] …`, `overall_soundscape:`, `non_diegetic_music:`), speakers as `(S1)`, spoken words in `<d>[English] …</d>`. NVAI-open converts a plain prompt by itself before rendering (switch "Send the prompt in the MiniMax format", REST and MCP `minimax_format`, on by default; the sent form is in `meta.prompt_sent`), and "Expand prompt" writes the format from an idea and reads the start image for it (`expand_prompt(target="minimax")`, best with the optional file "Prompt preparation", Qwen3.5-9B, 7.3 GB). The prompt decides more than any other setting: [how to write it](MINIMAX_QUALITY.md#writing-the-prompt). Measured: +14 to +32 % face sharpness at no extra time; INT8 instead of NVFP4, no Spark/LiteCa, more steps, CFG above 1, the FP16 VAE and the full model brought nothing visible. Measurements, face sheets and what is good for what: [MINIMAX_QUALITY.md](MINIMAX_QUALITY.md).

**Preselected** are 20 steps with Spark (sparse attention), the step cache and INT8 attention, with a start image as two
passes ("Best picture", needs its two extra files), otherwise at 1344 × 768; the turbo LoRAs are no longer recommended (see
below). The app, the Studio and MCP use it unless a job says otherwise. On cards older than RTX 30 Spark drops
out, older than RTX 20 also INT8 attention, and on AMD both; the step cache stays.

In a first test (the same scene as with LTX-2.5, 9.4 s) MiniMax followed the description more closely, and the face
from the reference images stayed the same through the whole clip. It tends to slow motion: it moves about half as much
as LTX-2.5, so describe the pace of every movement (that made the explosion 30–55 % stronger).

| Same scene, 9.4 s at 1344 × 576 | Start image version | Reference version |
|---|---|---|
| 20 steps, no speed-up | 37.3 min | 37.1 min |
| Turbo 8 v1.1 + sol-attn + INT8 (no longer recommended) | 6.9 min | 6.6 min |
| Fastest: turbo 4 + sol-attn | 4.5 min | 4.8 min |
| Little slow motion: FastH3 | 7.9 min | – |
| Not recommended: Veda at this size | image jump near the end | image jump near the end |

Measured on an RTX 5060 Ti 16 GB with the earlier preselection in ComfyUI 0.46 (20 steps, sol-attn, INT8 attention): 5.2 s at the native 1344 × 768 in 483 s, 3 s at 1920 × 1088 in 672 s. The turbo LoRA (8 steps) took 269 and 356 s, but at 1080p the clip lost side action (no steam from the coffee machine) and much of the sound, so it is no longer recommended. 16 instead of 20 steps saved 20 % with practically the same video at 1080p (one scene). A third-party NVFP4 version of the transformer (12.5 GB) rendered 20 steps at 768p in 407 instead of 483 s with an equivalent video, but with the turbo LoRA the figure stood still and the sound became quieter; NVAI-open does not use it.

![MiniMax H3, the same 3 s clip at 1920 × 1088, frame 48: with 20 and with 16 steps steam rises from the coffee machine, with the turbo LoRA (8 steps) it does not](images/minimax-steps.jpg)

Attention is the bottleneck, not memory: sol-attn and INT8 attention each halve the time. The download is about 37 GB
for the start image version and another 19.5 GB for the reference version; while rendering 14.9 GB of graphics memory
were in use and free system memory stayed above 31.8 GB of 64, so less than 64 GB of RAM is tight. MiniMax is not part
of NVAI-open for Mac.

**Compute engine: ComfyUI 0.50 or tela (since 1.13.0).** Auto takes ComfyUI 0.50 on an RTX 50 with 40 GB of system
memory or more: with Spark and its Forecast Cache it is as fast as tela and renders longer clips in one piece. RTX 30 and 40
and computers with less memory stay with tela, because black pictures with INT8 models were reported for an RTX 4070 Ti SUPER
in ComfyUI ([#18121](https://github.com/Comfy-Org/ComfyUI/issues/18121), open; none in 21 clips on our RTX 5060 Ti) and tela
needs less system memory. Measurements: [MINIMAX_LONG_CLIPS.md](MINIMAX_LONG_CLIPS.md#comfyui-050-against-046).

[tela](https://github.com/sfumato-ai/tela) (since 1.9.11) is a C++/CUDA program for RTX 30, 40 and 50 that plans the graphics
memory itself (on 16 GB it keeps 19 to 27 of the 50 blocks on the card and streams the rest, without Windows swapping).
NVAI-open downloads it once on the first job that needs it (about 600 MB including ffmpeg) and uses the model files you
already have (on an RTX 50 its own NVFP4 version, see below). With the preselection it computes with Spark sparse attention and the LiteCa step cache; without
speed-ups it computes dense. Choose under Models → Your hardware ("MiniMax H3": Auto, tela, ComfyUI) or with
`compute_engine(minimax_engine=…)`. The program is under BUSL-1.1: free for private use and for individuals or
companies below USD 1M in revenue, and each release becomes Apache-2.0 four years later; the MiniMax license above
stays as it is. Ripple, Veda, FastH3, H3-Tiny and H3-Image stay in ComfyUI (tela cannot read the ComfyUI NVFP4 file
of H3-Image). On its first start tela writes a repacked text
encoder of 15 GB to its cache in the data folder. Measured on an RTX 5060 Ti only; RTX 30 and 40 are unmeasured.

On an RTX 50 tela uses its own recalibrated **NVFP4 version** when it is downloaded (recommended; 12.8 GB per
MiniMax version, offered only on RTX 50: Models → Your hardware, "Download NVFP4"); otherwise INT8. ComfyUI always
computes INT8.

On an RTX 30 or 40 with 32 GB of system memory or less (and less than 24 GB of graphics memory) tela uses its **INT4
version** (W4A8, 11.8 instead of 21 GB per MiniMax version; Models → Your hardware, "Download INT4"): on Windows tela
pins at most half of the system memory, so INT8 does not fit entirely. Not measured; with more memory INT8 stays the
quality reference.

| A far face (45 px) and a near one, 5.2 s at 1344 × 768, start image, 20 steps, RTX 5060 Ti 16 GB, GPU checked free before each run | Time |
|---|---|
| ComfyUI 0.46 with sol-attn + INT8 attention (preselection until 1.9.10) | 532 s |
| **ComfyUI 0.50 with Spark + INT8 attention + Forecast Cache, INT8 (preselection since 1.13.0 on RTX 50)** | **259 s** |
| tela INT8, dense | 607 s |
| tela INT8, Spark + LiteCa | 306 s |
| tela NVFP4 (A8 activations), Spark + LiteCa | 343 s |
| tela NVFP4, Spark + LiteCa | 266 s |

NVFP4 does not quite fit into 16 GB together with the
working memory of a 5 s clip either: tela still streams 20 of the 50 blocks, so it is 13 % faster than INT8 rather than
twice as fast. The two programs draw their noise differently, so the same seed gives different clips.

<details>
<summary>The full test series (23 runs)</summary>

<!-- messreihe -->
| Run | Version | Speed-up | Steps | Render time | Sound (dBFS RMS) |
|---|---|---|---|---|---|
| Run 1 | start image | no LoRA | 20 | 37.3 min | wind from the start (−14 dBFS), explosion −4.8 at 2.5 s, no tail slap of its own |
| Run 2 | reference | no LoRA | 20 | 37.1 min | quiet start (−38), whistle, explosion −5.8, tail slap at 6.5 s (−18.8), then silence |
| Test 1 | start image | turbo 8 v1.0 (544p, shift 12/3, res_multistep like ComfyUI's template) | 8 | 15.8 min (2.4× faster) | loud from the start (−6 to −9), explosion −5.2, small peak at 6.75 s (+4 dB) |
| Test 2 | reference | turbo 8 v1.1 768p (shift 12/3, euler, "match") | 8 | 16.8 min (2.2× faster) | sampling 15:01 (113 s/step); quiet start (−37), whistle and explosion 1.25–2.5 s (−6.0), impact 3.75 s (−23), silence from 5.5 s, tail slap 6.5 s (−20.2), then silence |
| Test 3 | reference | like test 2 + sol-attn (tau 1.3 from 20 %) | 8 | 8.3 min (4.5× faster) | sampling 7:15 (dense 113, sparse ~34 s/step); start −30, explosion 1.25–2.5 s (−6.2), impact 3.5 s, silence from 5.5 s, tail slap 6.75 s (−19.9) |
| Test 4 | start image | turbo 8 v1.1 768p (shift 6/3, euler) | 8 | 15.8 min (2.4× faster) | sampling 14:25; loud from the start (−7 to −9), explosion 2.25–3 s (−7.2), decay to −40, small peak 7.0 s (+3.5 dB) |
| Test 5 | start image | like test 4 + sol-attn | 8 | 8.2 min (4.5× faster) | sampling 7:22; loud from the start (−7), explosion 2.25–2.5 s (−7.7), tail slap peak 6.75–7.0 s (+5 dB) |
| Test 6 | reference | turbo 4 v1.0 768p (shift 12/3, euler, "match") | 4 | 8.5 min (4.4× faster) | sampling 7:25 (112 s/step); quiet start (−42), explosion 1.25–2.0 s (−6.7), silence from 5 s, tail slap 6.5 s (−21.6), then silence |
| Test 7 | start image | turbo 4 v1.2 768p (shift 6/3, euler) | 4 | 8.7 min (4.3× faster) | sampling 6:53 (103 s/step; first run after a restart, cold start in the total); loud from the start (−7), explosion 1.25–2.5 s (−5.6), tail slap peak 6.75 s (+6 dB) |
| Test 8 | reference | like test 6 + sol-attn | 4 | 4.8 min (7.7× faster) | sampling 2:39 (dense 112, sparse ~16 s/step); quiet start (−40), explosion 1.25–2.0 s (−6.4), noise 5.75–6.5 s (−29), tail slap 6.75 s (−22.3), then silence |
| Test 9 | start image | like test 7 + sol-attn | 4 | 4.5 min (8.3× faster) | sampling 2:29; loud from the start (−8), explosion from 1.25 s (−5.3), peaks 6.5 and 7.0 s (−27), noise 7.75–8.25 s |
| Test 10 | reference | turbo 8 v1.0 768p (shift 12/3, euler, "match") | 8 | 15.7 min (2.4× faster) | sampling 14:21 (109 s/step; model switch in the total); start −33, explosion 1.25–2.5 s (−6.0), silence from 5 s, tail slap 6.5 s (−20.5), then silence |
| Test 11 | reference | like test 3 + INT8 attention | 8 | 6.6 min (5.6× faster) | sampling 5:38; start −27, explosion 1.25–2.5 s (−6.4), impact 3.5 s, silence from 5.5 s, tail slap 6.75 s (−20.7), then silence |
| Test 12 | reference | like test 2 + INT8 attention | 8 | 8.3 min (4.5× faster) | sampling 7:09 (without INT8 15:01); quiet start (−39), explosion 1.25–2.5 s (−5.8), impact 3.75 s, silence from 5.5 s, tail slap 6.5 s (−19.9), then silence |
| Test 13 | reference | like test 3, sol-attn tau 1.5 | 8 | 8.2 min (4.5× faster) | sampling 7:08 (tau 1.3: 7:15); start −28, explosion 1.25–2.5 s (−6.0), impact 3.5 s, silence from 5.5 s, tail slap 6.75 s (−19.4), then silence |
| Test 14 | reference | like test 2 + Veda (32 tiles) | 8 | 6.7 min (5.5× faster) | sampling 5:15 (R2VA predictor; cold start and compile in the total); motion 1–4 s 2.34 instead of 1.78 (test 2), but image jump at 7.75 s (5.1); sound: silence (−49), explosion 1.25–2.0 s (−5.4), tail slap 6.5 s (−19.8), then silence |
| Test 15 | start image | FastH3 8 steps (VSA, shift 10/3, fixed) | 8 | 7.9 min (4.7× faster) | sampling 6:50 (loading the new checkpoint in the total); motion 1–4 s 4.21 (other MiniMax 1.8–2.8, LTX 5.1), explosion 8.7 at 2.5 s (LTX 7.5); sound loud from the start (−6), explosion 2.25–3.0 s (−3.6), tail slap 7.0 s (+20 dB), then silence |
| Test 16 | start image | like test 4 + Veda (32 tiles) | 8 | 6.1 min (6.1× faster) | sampling 5:05 (38 s/step, including the one-off Triton kernel compile); loud from the start (−11), explosion 1.25–2.25 s (−5.7), tail slap peak 6.75 s (+6 dB), then silence (−40); Veda: 28 % padding tiles at 1344 × 576; image jump at 7.75 s (13.2) |
| Test 17 | reference | like test 14 + INT8 attention | 8 | 6.3 min (5.9× faster) | sampling 5:13; motion and sound identical to test 14: next to Veda, INT8 has no effect |
| Test 18 | start image | like test 4 + INT8 attention | 8 | 8.0 min (4.7× faster) | sampling 6:46 (without INT8 14:25); loud from the start (−8), explosion 1.25–2.5 s (−6.3), tail slap peak 6.75 s (+5 dB) |
| Test 19 | start image | like test 9, prompt with tempo (real time, fast, energetic) | 4 | 4.6 min (8.1× faster) | sampling 2:29; motion 1–4 s 2.48 instead of 2.19 (test 9), explosion 6.6 instead of 4.3 (LTX 5.1/7.5); sound loud from the start, explosion 1.25 s (−4.3), tail slap 7.0 s (+11 dB) |
| Test 20 | start image | like test 16, prompt with tempo | 8 | 6.1 min (6.1× faster) | sampling 5:05; motion 1–4 s 2.80 instead of 2.75 (test 16); again an image jump at the end (9.0 s, 10.1); sound loud from the start, explosion 1.25 s (−4.8), tail slap 6.75–7.0 s (+9 dB) |
| Test 21 | reference | like test 8, prompt with tempo | 4 | 4.8 min (7.7× faster) | sampling 2:33; motion 1–4 s 1.78 instead of 1.76 (test 8), explosion 3.7 instead of 2.8; sound: louder start (−24 instead of −40), explosion 1.5 s (−6.7), tail slap 6.75 s (−26.6), then silence |
| Test 22 | reference | like test 14, prompt with tempo | 8 | 6.3 min (5.9× faster) | sampling 5:14; motion 1–4 s 2.41 (test 14: 2.34), image jump at 9.0 s (6.1); sound: start −34, explosion 1.25–2.0 s (−5.0), tail slap 6.5 s (−21.5), then silence |
| Test 23 | start image | like test 5 + INT8 attention (default candidate) | 8 | 6.9 min (5.4× faster) | sampling 5:21 (test 5 without INT8: 7:22); motion: explosion 2.25 s (4.43), tail slap 7.0–7.25 s (2.0–2.3); sound: explosion from 1.25 s (−5.6), tail slap 7.0 s (−29.0), then silence (−40) |
<!-- /messreihe -->

Other hardware (from sources, not measured): RTX 30/40 run sol-attn and INT8 attention, RTX 20 only INT8 attention;
by Veda's measurement H3 also runs on an RTX 5070 with 12 GB. On AMD sol-attn is untested, so NVAI-open offers neither
switch there.

</details>

<details>
<summary>The preselection test (one scene, start image, seed 42)</summary>

A baker walks towards the locked-off camera, steam rises from the coffee machine, a customer reads a newspaper in the
background. Start image version in INT8 with sol-attn and INT8 attention on an RTX 5060 Ti 16 GB; times for the whole
job.

| Run | Steps | Time | Result |
|---|---|---|---|
| 1344 × 768, 5.2 s, preselection | 20 | 483 s | camera stays put, face and eyes clean throughout; sound −41 LUFS |
| 16 steps | 16 | 402 s | like 20 steps (camera, face, eyes), with a different course (SSIM 0.90) |
| 16 steps, sparse attention from step 0 | 16 | 347 s | rejected: camera and room wander, a different room from frame 80 |
| Turbo LoRA v1.0 | 8 | 245 s | the camera pulls back, the room changes, softer, sound louder |
| Turbo LoRA v1.1 768p | 8 | 269 s | camera and room stay, 4 % less sharp; sound −38 LUFS |
| EasyCache 0.2 | 20 (11 skipped) | 268 s | rejected: hatching and blotches all over the picture, eyes destroyed |
| 1920 × 1088, 3 s, preselection | 20 | 672 s | 15.1 GB of graphics memory, no offloading, eyes clean; sound −26 LUFS |
| 16 steps | 16 | 525 s | practically the same video (PSNR 36.5 dB, SSIM 0.98) |
| Turbo LoRA v1.1 768p | 8 | 356 s | camera stays, equally sharp; no steam from the coffee machine, sound −51 LUFS |
| NVFP4 transformer (third party, 12.5 GB), 1344 × 768 | 20 | 407 s | equivalent to INT8, with a different course |
| NVFP4 transformer + turbo LoRA v1.1 | 8 | 222 s | unusable: the baker stands still, no steam, 21 % less sharp, sound −45.5 instead of −38 LUFS |

INT8 attention matters with 20 steps too: runs of the same size without it took 653–683 s at 1344 × 768 and 1090 s at
1920 × 1088. Where the time goes: a sparse step takes 19 s, about 14 s of it in the linear layers and about 2 s in
sol-attn; decoding takes 18–23 s. With a LoRA every sparse step costs 22.4 instead of 19 s.

</details>

**Derivatives (since 0.5.35), under the same license:** the **Pika H3 Flex** adapter by Pika Labs for the start-image
version: pick it as a LoRA next to MiniMax H3; it runs 6 fixed steps and moves in real time instead of slow motion
(5.2 s at 864 × 480 in 100 s with sol-attn and INT8 attention). **H3-Tiny** (`minimax-h3-tiny-17b-fewstep-ref2va`) is
the reference version pruned to 17 billion parameters and distilled to 6 fixed steps: reference images as above, no
LoRAs, 34 GB in bf16 (5.2 s at 864 × 480 with one reference in 140 s). It brings its own two ComfyUI nodes (Apache-2.0),
which NVAI-open installs. The **Ripple** LoRA by WepeNerd (`minimax-h3-ripple-v1`, since 1.9.4) carries one or two
edited frames over the whole clip, together with the Pika H3 Flex LoRA and WepeNerd's Ripple nodes (MIT), which
NVAI-open sets up: in Generate → Green screen as "Carry over with H3" ([Green screen](GREENSCREEN.md)), REST
`POST /api/generate/ripple`; 5.2 s at 1 MP (1332 × 750) in about 11 min.

```
curl -X POST http://127.0.0.1:8100/api/generate/video -H "Content-Type: application/json" -d '{"model_id": "minimax-h3-fl2va-int8", "prompt": "...", "fps": 24, "loras": [{"model_id": "minimax-h3-pika-flex-fl2va-v1", "strength": 1.0}]}'
```

### Other video models

| Model | Use for | Measured | License |
|---|---|---|---|
| Wan 2.2 TI2V 5B, Wan 2.1 T2V 1.3B | text to video; 832 × 480 is the cheap standard, describe the motion explicitly | | Apache-2.0 |
| Wan 2.2 T2V and I2V A14B (`wan22-t2v-a14b`, `wan22-i2v-a14b`) | bodies in fast motion (dance, sport, acrobatics) from text or a start image; 16 fps, no sound | 5 s at 1280 × 720 in about 290 s (start image 308 s) with the Lightning LoRAs and INT8 attention, both preselected; in a gymnastics test (a cartwheel in the prompt) the body stayed anatomically right in every frame, where LTX-2.5 smeared it. Name the number of people ("exactly one dancer"), otherwise two came | Apache-2.0 |
| Wan 2.2 Rapid AIO Mega v12 by Phr00t (`wan22-rapid-mega-v12`, since 1.2.3) | one file with model, text encoder and VAE for text to video, a start image or start and end image (VACE), 4 steps with cfg 1; 16 fps, no sound; no longer maintained by its author | 5 s at 1280 × 720 from text in about 440 s, from a start image in 479 s, from a start and end image in 479 s, INT8 attention preselected; a whole cartwheel came out anatomically right. Plain fp8 with VACE (16.5 GB), so slower than A14B; the dpmpp_sde its card names for v12 took 849 s, so euler_ancestral is the default | Apache-2.0 as stated on the repo; the merged parts name no license of their own |
| Wan 2.2 Rapid AIO Mega v12.2 NSFW (`wan22-rapid-mega-v12-nsfw`, since 1.2.3) | the same merge with NSFW LoRAs mixed in at low strength, uncensored according to its model card | tested only with non-explicit scenes; as fast as Mega v12 | as Mega v12 |
| Wan 2.2 T2V and I2V A14B at fp16 (`wan22-t2v-a14b-fp16`, `wan22-i2v-a14b-fp16`, since 1.2.3) | the A14B models at full precision for cards with 24 GB or more (each expert 28.6 GB; on 24 GB ComfyUI offloads part of it, without offloading from 32 GB) | untested (there is no 24 GB card here): please test; if you have any issues, please send a report with "Report a problem", I will be glad to fix it | Apache-2.0 |
| LTX-2.3 (`ltx23-nvfp4`) | the base most community LTX LoRAs are made for | 4 s at 1280 × 704 in 101 s | LTX-2 Community |
| Mochi 1 preview | text to video with smooth motion | 49 frames at 848 × 480 in 351 s | Apache-2.0 |
| Kandinsky 5.0 Video Lite | small video model, 5 s | 768 × 512 in about 300 s (distilled) | MIT, VAE under Tencent's license |
| Wan 2.1 VACE 1.3B (`wan21-vace-1.3b`, since 0.5.36) | a character from one reference image in the scene of the prompt, 832 × 480, 16 fps; runs on 8 GB cards and through Vulkan | 2 s in 207 s with ComfyUI, in 276 s through Vulkan | Apache-2.0 |
| PAN 2 (`pan2-int8`, since 0.5.35) | world model: what happens after an action, from text or a start image, 1248 × 704, 24 fps, up to 20 s, no sound | 1 s in 280 s (50 steps) | Apache-2.0 |
| Kandinsky 6 Pro / Lite, distilled (since 0.5.25) | picture and sound in one pass, 5 s at 864 × 480, from text or a start image; Pro when LTX-2.5 misses the action | Pro about 9 min, Lite about 5 min for 5 s | MIT; sound non-commercial, video VAE not licensed in the EU |

![The same prompt (a gymnast doing a cartwheel) and seed: top LTX-2.5 at 1080p, the body smears and bends; bottom Wan 2.2 A14B at 720p with Lightning and INT8 attention, sharp and anatomically right in every frame](images/wan-body-motion.jpg)

![Wan 2.2 Rapid AIO Mega v12 from text at 720p: a whole cartwheel, from the hands on the mat over the split to the landing](images/mega-cartwheel.jpg)

**Kandinsky 6** (NVIDIA only) runs through the ComfyUI nodes Kandinsky T8, which the setup brings along. Describe the
picture in the prompt with spoken words as `<S>…<E>`, and what can be heard in the separate "Sound" field
(`audio_prompt`), loud sources named explicitly. Steps are fixed at 10 with CFG 1, so the negative prompt has no effect.
Without a start image Pro put black bars at the top and bottom (2 of 2 clips), with a start image in the video format
it did not. Pro kept action and face in the test, Lite let objects fall apart (a
blacksmith held the glowing iron with his bare hand). The sound may not be used commercially (audio VAE CC BY-NC), and
the video VAE (Tencent) is not licensed in the EU, the UK and South Korea.

**PAN 2** by MBZUAI simulates how a scene changes after an action. It follows a structured world-state caption most
closely, a JSON with `video_style`, `lighting`, `perspective_view`, `subjects_lifecycle` and `events` with times, as on
its model card; free text works, less precisely. 29 billion parameters and 50 steps make it slow on 16 GB: start with
short clips.

Tested and not included: the **LTX-2.5 IC-LoRAs Restore and Ingredients** (neither kept a real person recognizable).

### Upscaling a video: RelayVSR (since 0.5.23)

| Model | Use for | Measured | License |
|---|---|---|---|
| RelayVSR ×2 (`relayvsr-x2-int8`, 5.3 GB) | doubling a finished video, only on request (not recommended, see below) | 5 s: 1024 × 576 → 2048 × 1152 in 38 s, 1920 × 1088 → 4K in 104 s (up to 14.5 GB); about four times as sharp as plain enlarging, faces unchanged | Apache-2.0 |

A Wan 2.2 model computes every 15th frame in one step, a small decoder fills in the frames in between; sound and frame
rate stay. Generated directly at 1080p, LTX-2.5 was still a little finer, and still surfaces twitch slightly every 15
frames. Input at most 1920 × 1088, per run at most 4K × 121 frames (1080p: 5 s). In the web interface: **Upscale ×2**
under a video in the History; the result lands next to the original. Not recommended: on a clip with fast motion it rounded edges, oversharpened them, blurred objects and invented content (plants on rubble);
for 1080p, generate at 1080p directly. Generate and the Studio no longer suggest it. Needs ComfyUI 0.45 or newer (the setup brings
v0.50.0). The ×2 version comes from LightX2V, whose model page states no license of its own; the RelayVSR project and
Comfy-Org's package are Apache-2.0.

![The same crop of a 720p clip: left plainly enlarged, right doubled with RelayVSR to 1440p, with sharper eyebrows, rhinestones and edges](images/upscale-720p.jpg)

```bash
curl -X POST http://127.0.0.1:8100/api/video/upscale -H "Content-Type: application/json" -d '{"asset_id": "ast_…"}'
```

### Restoring melted product print (since 1.3.0)

[Tutorial with video](tutorials/lettering.md)

Video models keep a product's shape and colour but melt its small print (MiniMax H3 product replacement, LTX, Wan).
**🏷 Restore print** under a video in Generate and in a Studio scene does not generate letters: it follows the printed
surface through the clip and lays the print from a sharp picture of the same product side onto the clip's own
surface, as soft as the clip around it, without jumping or edges. A hand in front stays in front, and close-ups in
which the video already draws the print right stay as they are. CPU only, next to the graphics card: 5 s at 720p in
about 1 minute. The result is a new video, in the Studio a new take; the old one stays.

- The reference: a packshot on a plain background works as it is; for a photo, drag a rectangle around all the print.
- Run it once without a search box. The bar above the video then shows per shot whether the print was found. Only where
  it was not (red), pick a frame of that shot and drag a rough rectangle around the product, at most about six times
  the size of the label ("⤢ Draw large" helps with small products), and run it again.
- A small product next to a face is found most reliably when the same product is seen large in another shot of the
  clip: the search then looks for it the way the video draws it. Without such a shot, draw a search box right away.
- "View tracking" shows in green where the print sits, in orange where it was unsure, in light blue the search boxes.
- A label that turns by more than about 30 degrees needs a reference of that side.

![A clip from r/comfyui made with MiniMax H3: the melted print on the bottle, and the same frames with the real print](images/product-print-before-after.jpg)

*Clip and reference frame from the [r/comfyui post](https://www.reddit.com/r/comfyui/comments/1ya3usy/) by u/DasonLe
(MiniMax H3 product replacement). The same nodes for ComfyUI:
[Product Text Restore](https://github.com/Mantux775/ComfyUI-and-side-Projects/tree/main/Product%20Text%20Restore).*

```bash
curl -X POST http://127.0.0.1:8100/api/generate/text-restore -H "Content-Type: application/json" -d '{"asset_id": "ast_…", "reference_asset_id": "ast_…", "search_boxes": {"30": [400, 880, 600, 1110]}}'
```

---

## Sound

| Model | Use for | Measured | License |
|---|---|---|---|
| Stable Audio Open | sound effects and ambience up to 47 s | 6 s in about 12 s | Stability AI Community (below US$1M revenue) |
| Stable Audio 3 Medium | instrumental music up to 5 minutes, no singing | 60 s in 9–12 s, 300 s in 64 s | Stability AI Community (below US$1M revenue) |

- **Sound effects:** describe the sound, not the scene: "heavy metal sword clash, single impact, bright metallic ring,
  dry studio recording"; short effects 3–8 s.
- **Music:** one sentence with genre and instruments, percussion and mood, then "BPM: 100."; ✨ Expand prompt writes
  this form. NVAI-open adds the length itself. There is no model that writes songs with
  vocals; an existing song can be [sung again in your voice](#singing-a-song-in-your-own-voice).
- Every audio output goes through NVAI-open's limiter (−1 dBFS) before it is saved.

---

## Speech

| Model | Use for | Measured | License |
|---|---|---|---|
| Qwen3-TTS 1.7B (`qwen3-tts-1.7b`) | a voice from a description; 10 languages, including English and German | 5.8 s of speech in 2.3 s; a voice taken over in 2 s | Apache-2.0 |
| Chatterbox Multilingual V3 (`chatterbox-multilingual-v3`, since 1.9.8) | a voice from a recording of a real person; 19 languages, among them Turkish, Dutch, Polish, Swedish, Danish, Norwegian, Finnish, Greek, Arabic, Hindi, Malay, Swahili | 3 s of speech in about 5 s per take; similarity to the real speaker 0.90–0.96 | MIT (the rating model WavLM-SV: CC BY-SA 3.0) |

**Which one?** NVAI-open picks it for you by language and voice: a described voice → Qwen3-TTS; a recording of a real
person with a language → Chatterbox; your own recording in the language of the text, if its accent stays → Qwen3-TTS; a language only Chatterbox speaks (Turkish …) → Chatterbox. Measured: the same real
voice speaking English and German came out 0.90–0.96 similar with Chatterbox and 0.47–0.95 with Qwen3-TTS, and
Chatterbox kept the speaker's pitch (139–162 Hz for a speaker at 152 Hz; Qwen3-TTS in German 200–218 Hz).

**Chatterbox** picks the best 10 s of the recording itself (a video with sound works too), renders three takes, rates
each for voice similarity and, if the Audio area has Whisper large-v3, for the right words, and shows the best first;
takes with a wrong word (often a name) move to the back. "Expression": calm, lively or tense. It cannot make a voice
from a description, and every output carries an inaudible watermark (Perth) marking it as AI-generated. On a Radeon
with ROCm it needs NVAI-open 1.9.10 or later (before, it stopped with `miopenStatusUnknownError`); times there are not
measured yet.

**Your own voice:** "record it yourself" takes it up in the browser: choose the language you speak and the microphone,
read the suggested text aloud to the end (about ten seconds), listen and accept. It then stands under "My voices" in
every project (since 1.11.0), where you can also rename or delete it. "Accent or dialect" decides how it speaks later,
for example in English lines:

- **keep it:** sounds the way you speak in the recording. Qwen3-TTS speaks, guided by the text you read aloud, so record in
  the language of your lines. In a test with four strong accents the accent stayed, and the voice was 0.93–0.97 similar to
  the recording.
- **remove it:** the sound of your voice, pronounced like a native speaker. Chatterbox speaks; the accent was almost gone in
  the test, the similarity 0.79–0.88, because an accent is part of a voice.

From an uploaded file and in languages that only Chatterbox speaks, a strong accent gets weaker even with "keep it".

**Qwen3-TTS:** the voice comes from a description or from a recording:

- **Describe it** in one sentence: gender, age, pitch, pace and mood, for example "a calm, deep male voice, about fifty,
  warm and slightly rough". The same description sounds different with every seed: in our test the deep male voice
  came out between 102 and 175 Hz. Listen to a few takes and keep the best one.
- **Take it over** from a recording (audio, video or upload, the first 20 s; three seconds are enough). With the exact
  words of the recording the model also copies the way of speaking, without them only the sound of the voice. Lines
  taken over from one reference stayed at a similarity of 0.99 to it; a different seed of the same description reached
  0.97–0.98 and a young female voice 0.96. Only take voices over from recordings whose speakers agreed.
- **One speaker for many lines:** make the first line from a description, then use it as the recording for all others.
  In the Studio this is "Same voice as" on the voice lane.
- Whisper understood every word of our German and English test lines (0 errors in 166 words). Punctuation sets the
  pauses; a voice taken over from a German line can also speak English. No singing.
- The first job of a session takes 20 to 65 s longer (loading), later ones only the time above. Qwen3-TTS runs in its own
  process with faster-qwen3-tts (MIT) and needs about 5 GB of graphics memory.

```bash
curl -X POST http://127.0.0.1:8100/api/generate/speech -H "Content-Type: application/json" -d '{
  "text": "Welcome to the old mill. Grain used to be ground here, today it tells stories.",
  "voice": "a calm, deep male voice, about fifty, warm and slightly rough", "language": "en", "seed": 7}'
# same voice for the next line: the asset id and the exact text of the first line
curl -X POST http://127.0.0.1:8100/api/generate/speech -H "Content-Type: application/json" -d '{
  "text": "Tomorrow morning we go on to the cellar.", "voice_asset_id": "<asset id of the first line>",
  "voice_text": "Welcome to the old mill. Grain used to be ground here, today it tells stories.", "language": "en"}'
# a real person's voice from a recording (video or audio), Turkish, three rated takes, the best first
curl -X POST http://127.0.0.1:8100/api/generate/speech -H "Content-Type: application/json" -d '{
  "text": "Bunu bir daha asla yapma!", "voice_asset_id": "ast_...", "language": "tr", "exaggeration": 0.7, "cfg_weight": 0.3}'
```

From Claude Code the same works with the MCP tool `generate_speech`.

### Talking photo (since 1.8.0)

TalkingHead by Ampixa (`talkinghead-ampixa`, Apache-2.0, 0.4 GB) makes a portrait speak: from a photo and a speech
recording it makes a video with matching lips, a slight head movement and blinking. The face goes back into the
original photo, 25 frames per second with the sound of the recording. It is a distilled version of Ditto with the
LivePortrait renderer and runs through audio.cpp and Vulkan on every card, without ComfyUI; on NVIDIA audio.cpp
(58 MB) loads itself the first time. Step by step with screenshots: [TALKING_PHOTO.md](TALKING_PHOTO.md)

- **Where:** Generate → Speech: put a photo into "Photo that speaks", write the text and choose the voice as usual; the
  voice is made first, then the face moves. Under every image there is the next step "🗣 Make it speak", under a voice
  line "🗣 Make a photo speak it". Over MCP `talking_photo`, over REST `/api/generate/talking-photo`.
- **The photo:** one face, from the front, mouth closed, not tiny in the picture. Larger photos are reduced to 2 MP.
- **Language:** trained on English and Nepali. German works; watch the lips in the result.
- **Quality:** "Exact" (default) or "Fast" (a smaller renderer, a little softer).
- **Measured** on an RTX 5060 Ti, photo 1920 × 1088, loading included: 7.8 s of German speech in 42 s (exact) or 17 s
  (fast), 5 s of English in 24 or 12 s; the MP4 and the lossless copy for the Studio take about 6 s per 5 s more. At
  most 30 s per job.
- DITTO, which audio.cpp can also run, is not used: it needs InsightFace, whose models are for research only.

![TalkingHead: a generated photo and four moments of it speaking a line of the narrator voice, the mouth opens and closes with the words](images/talking-photo.jpg)

```bash
curl -X POST http://127.0.0.1:8100/api/generate/talking-photo -H "Content-Type: application/json" -d '{
  "image_asset_id": "<photo>", "text": "Good morning! The rolls are fresh from the oven.",
  "voice": "a warm, friendly female voice in her forties", "language": "en"}'
# an existing recording instead of a text: "audio_asset_id": "<voice line>"
```

### Singing: a song in your own voice

SoulX-Singer SVC by Soul AI Lab (`soulx-singer-svc`, Apache-2.0, since 1.11.0) sings an existing song again with the
voice from a recording, a spoken one is enough: melody, lyrics, phrasing and backing stay. NVAI-open separates the
vocals (Mel-Band RoFormer, MIT), takes reverb and echo off, renders six passes, keeps the cleanest one for every line and
mixes the song again. Both models come in one download of 2.1 GB and run through audio.cpp and Vulkan on any card. Step by
step with screenshots: [SINGING.md](SINGING.md)

- **Where:** Generate → Singing. Over MCP `sing_with_voice`, over REST `/api/generate/singing`.
- **The song:** one lead voice; choirs and second voices come out unclean. At most 10 minutes per job, a section is possible.
- **The voice:** 10 to 20 s, spoken or sung, one person, a quiet room; only with that person's consent.
- **Measured** on an RTX 5060 Ti: 30 s of a song in about 110 s, a song of 2:33 min in about 6.5 min, with one pass a
  good 2 min; another loudness or room afterwards in seconds. About 3 GB of graphics memory for 30 s, 5 GB for 2.5 min.
- **Checked** with one English song: a speech recognizer got as many words out of the new mix as out of the original (word
  error rate 0.55 to 0.61, the original 0.64; without the dry vocals and the choice per line it understood none), and the
  likeness to the recorded voice was 0.86 in the original pitch, 0.97 an octave lower.

```bash
curl -X POST http://127.0.0.1:8100/api/generate/singing -H "Content-Type: application/json" -d '{
  "song_asset_id": "<song>", "voice_asset_id": "<recording>", "start_s": 60, "end_s": 90}'
```

---

## 3D

Two steps: first an image of the object, then `image_to_3d` (or `text_to_3d`, which does both). What is in the image
ends up in the mesh: floor, table and cast shadows become plates, two objects merge. So: one closed object on a plain
background, without floor or shadow ("plain flat background, no cast shadow, not standing on a floor or table").

| Model | What | Time | License |
|---|---|---|---|
| TripoSG | geometry only, part of the setup | about 60 s warm, 180 s cold | MIT |
| TRELLIS.2 4B | geometry with PBR textures (2048²); only with an installation from source | about 75 s warm | MIT |

**Front from the image** (`project_front=True`): lettering does not survive the mesh stage; this puts the cut-out
source image onto the faces that point to the camera, so "HAFEN" on a direction sign became readable (under a second on
top of the 66 s). Both models give meshes that are not guaranteed watertight; retopologize before using them in a game.

![A direction sign from TripoSG: the source image, the plain mesh, with the front from the image, and its back](images/front-projection.jpg)

---

## Old photos

The **Restore** tab ([tutorial with video](tutorials/old-photos.md); `POST /api/image/restore`, MCP `restore_image`, also in
the PhotoCraft add-on), three optional steps:

| Step | What happens | Measured |
|---|---|---|
| Remove damage | FLUX 3 removes scratches, dust, tears, stains and fading; the result is aligned with the photo. **Automatic** (default) asks FLUX's upsampler whether the photo shows water stains or crack networks: yes → **Thorough** (the whole picture from FLUX, for overall aging), no → **Gentle** (only the damage is replaced, sharpness and faces stay at full resolution, for dust, scratches, tears and light leaks). It chose right on 20 of 21 test photos | 2 variants at the 2 MP working size: 150 s |
| Colorize | FLUX 3 colorizes, but only the color is taken over; brightness, detail and faces stay the photo's | about 40 s per variant |
| Color hints | known colors in "Hints" ("her dress is red with white dots") | color error −40 % |
| Sharpen | SeedVR2 7B sharpens and enlarges up to 4× (at most 16 MP) | 1024 → 2048 in 6 s |

Choose by the kind of damage, not its amount. Faces can change slightly from variant to variant, so compare both at
full size; small marks such as a hyphen can disappear, so check lettering; color can bleed across edges of equal
brightness. What FLUX 3 computes falls under the FLUX Kommunity License.

![Face: original, FLUX 3 alone, NVAI-open with only the color taken over](images/restore-face.jpg)

![Grayscale, colorized, colorized with color hints, ground truth](images/colorize-hints.jpg)

---

## Censored or uncensored

Every image and video model in the list carries a label, with the evidence and source in the tooltip (also in
`GET /api/models` as `content`, `content_note`, `content_source`). NVAI-open itself filters nothing. Under **Models**
the filter **Uncensored** lists every model labeled uncensored and below them, as a group of their own, the partly
censored ones (since 1.10.0).

| Label | Models |
|---|---|
| uncensored | Chroma1-HD, Pony Diffusion V6 XL, NoobAI-XL, Illustrious XL, Wan 2.2 Rapid AIO Mega v12.2 NSFW |
| partly censored | FLUX 3 Image Klein, SDXL, RealVisXL V5.0, Z-Image, MOSS-Image, Kromoss, Wan 2.1 / 2.2 (also Rapid AIO Mega v12 and the fp16 versions) |
| censored | Qwen-Image-2512, Krea 2, FLUX.1 schnell |
| filtering unknown | all others, such as Juggernaut XL, Qwen-Image 2.1, LongCat-Image, LTX-2.5, MiniMax H3 |

**Check the license before you use a picture commercially:** NoobAI-XL forbids any commercial use, pictures included, and
Pony Diffusion V6 XL has a modified license with conditions of its own. Each model shows its license in the list.

Removed from the catalog (installed files stay): SD 3.5, FLUX.1 dev, Chroma v37 and HunyuanVideo 1.5, whose license
excludes the EU.

---

## On the Mac

NVAI-open for Mac runs its own native models on Apple Silicon (MLX). Measured on a Mac mini M1 with 8 GB:

| Model | What | Measured |
|---|---|---|
| FLUX.2 Klein 4B | images: generate, edit, fill, extend, up to 3 references; LoRAs (pixel art, sprite sheet, anime …) | 512² in 40.5 s |
| Z-Image Turbo | photographic images and lettering, 8 steps | 512² in 101 s, 1 MP in 399 s |
| LTX-Video 2B | video from text or a start image, 24 fps, no sound | 4 s at 768 × 512 in 174 s |
| Stable Audio 3 Medium | music and sounds up to 60 s on 8 GB | 30 s in 13 s |
| Qwen3-TTS (VoiceDesign 1.7B 4-bit, Base 0.6B 8-bit), since Mac 0.5.3 | narrator voice from a description or a recording | 0.9 times real time, at most 3.9 GB |
| Qwen3.5 4B, SeedVR2 3B | "Automatic" when restoring; sharpening | Automatic about 20 s; 1024 × 738 → 2× in 9 min |

FLUX.2 Klein removes less damage from old photos than FLUX 3 on Windows, and SeedVR2 3B smooths faces slightly more
than the 7B. Upscaling a video with RelayVSR needs a rented server on the Mac.

With a [rented server](REMOTE_GPU.md#on-the-mac) the Mac also offers the models of the server's card (FLUX 3, LTX-2.5, LongCat
and others). They carry the name of the server in every model list.

Your own LoRA files (since Mac 0.5.5): "Models" → "Add LoRA file" works much as on Windows, for LoRAs made for FLUX.2 Klein
4B, the only Mac model that loads LoRAs. LoRAs for the 9B model and the kohya format are refused with a message,
because they would not take effect ([LORAS.md](LORAS.md#on-the-mac)).

A face in a new scene (Mac 0.5.9): give the photo as a reference image, not as a start image. A start image keeps the
photo's layout (since 0.5.8 it is cropped around the center instead of stretched). Say in the prompt who it is (woman
or man, age, hair) and describe the new scene: with only "the person from the first image" a woman came back as a man.
"Keep … exactly as in the first image" keeps the photo's clothes and framing. The assistant's "A face from a photo" asks
who is in the photo.

![The same face sharpened to twice the size: original, SeedVR2 7B on Windows, SeedVR2 3B on the Mac](images/mac-sharpen-seedvr2.jpg)

<a name="new-in-nvai-open-for-mac-050"></a>

### Video models by memory

| Unified memory | Recommended | Sound | Status |
|---|---|---|---|
| below 16 GB | LTX-Video 2B | no | measured |
| 16–23 GB | LTX-Video 13B, 4-bit | no | checked block by block against ComfyUI, not run whole |
| 24–31 GB | LTX-Video 13B, 8-bit | no | as above |
| 32–63 GB | LTX-2.3 distilled, 4-bit | yes | built in, not run; macOS 26.3 |
| 64 GB and more | LTX-2.5 distilled, 8-bit | yes | built in, not run; macOS 26.3, gated |

Below its minimum memory a model cannot be downloaded. In the Studio, video scenes use the model chosen under
"Generate → Video". Reports from Macs with more memory are welcome as an
[issue](https://github.com/Mantux775/NVAI-open/issues).

---

## For programs

The server listens on `http://127.0.0.1:8100`; the GPU backend starts with the first job (about 30 s once). From
Claude Code, use the MCP server ([AGENTS_MCP.md](AGENTS_MCP.md)). Over REST:

| Method and path | Purpose |
|---|---|
| `GET /api/health` | status, active models, queue |
| `GET /api/version` | versions, contract (`api`) and supported extensions (`features`) |
| `GET /api/models/search?q=krea 2`, `GET /api/models/inspect?repo=…&file=…` | more models on Hugging Face, and whether one of their files runs here |
| `POST /api/models/own/look`, `POST /api/models/own/add` with `{"path": "…"}` | look at a file or folder on this computer and link a file (only from this computer) |
| `GET /api/models?kind=image` | models with `features`, `recommended` and `gpu_note` |
| `POST /api/generate/image` (`/video`, `/audio`, `/speech`) | create a job; the answer has its `id` |
| `GET /api/jobs/{id}` | `status` (`queued`, `running`, `done`, `error`, `cancelled`), `progress` 0–1, `stage` |
| `GET /api/jobs/{id}/assets` | the results with `id`, `filename`, `url`, `meta` (seed, settings, `caption`) |
| `POST /api/upload` | upload your own image, video or sound (multipart, field `file`), e.g. as a reference |
| `GET /files/{filename}` | the file |

```python
import json, time, urllib.request

API = "http://127.0.0.1:8100"

def call(method, path, body=None):
    req = urllib.request.Request(API + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())

job = call("POST", "/api/generate/image", {
    "model_id": "qwen-image-2512-nvfp4",
    "prompt": "Studio product photograph of a weathered wooden ammunition crate. ...",
    "width": 1024, "height": 1024, "seed": 42,
})
while (j := call("GET", f"/api/jobs/{job['id']}"))["status"] not in ("done", "error", "cancelled"):
    time.sleep(2)
for asset in call("GET", f"/api/jobs/{job['id']}/assets"):
    print(asset["id"], asset["url"])
```

Values you leave out are filled in the way the web interface does it: with the model's measured settings on this card
(size, length, quality, speed-ups), and a start image brings its own shape. `POST /api/estimate` with
`{"items": [{"kind": "txt2video", "params": {…}}]}` names them under `filled`, together with the time.
For a video `"recommended": false` takes the call literally. A value that does not fit is answered with 422 and a
sentence that says which one.

GPU jobs run one after another; a `queued` job waits for the one in front of it. From another device (server started
with `scripts\start.ps1 -Lan`) every request needs the `X-NVAI-Token` header. The API is specified in
`server/openapi.json`.

### `generate_image` parameters

| Parameter | Qwen-Image-2512 | FLUX 3 | Note |
|---|---|---|---|
| `prompt` | detailed, whole sentences | short and complete, style first | |
| `negative_prompt` | works; empty = model card default | no effect | ~10 terms, no style bans |
| `width`, `height` | multiples of 8, native ~1.76 MP | multiples of 16, up to 2048 | size by silhouette |
| `steps`, `cfg` | 50 / 4 | 16 / 1 | empty = model default |
| `seed`, `batch_size` | ✓ | ✓ (4 images ~37 s) | one model load for several images |
| `hires` | ✓ | – | |
| `image_asset_id` + `denoise` | refine an image | becomes the first reference | |
| `mask_asset_id` | fill with a mask | fill through a reference | white = new, black = keep |
| `outpaint` | via mask, often a hard edge | seamless | `[left, top, right, bottom]`; `outpaint_fit` `[width, height]` scales the picture first |
| `controlnet_image_asset_id` | structure from a template, with the ControlNet add-on | – | with `controlnet_preprocess`, `controlnet_strength`, `controlnet_end` |
| `reference_asset_ids` | – | up to 10 | |
| `upsample_prompt` | – | on by default | |

Size by silhouette: a standing figure 832 × 1216, a vehicle in landscape 1216 × 832, an object or icon 1024 × 1024.

### The `features` field

`GET /api/models` and `list_models(detailed=True)` return `features` for each model, so a program can adapt its
controls, as the web interface does: `steps` and `cfg` (defaults), `negative_prompt` (does it work?),
`default_negative`, `upsampler`, `references` (maximum number), `bbox`, `img2img`, `mask` (true or `"reference"`),
`outpaint` (`"mask"`, `"reference"`), `controlnet` (`{model_id, installed, pose}`: takes a template), `hires`, `text_rendering`, `sizes` (recommended sizes), `recommended` (the measured
best settings), `prompt_hint` and `placeholder`, and `missing` for optional files that are not downloaded yet.

---

## Known pitfalls

- **Historical vehicles:** no model knows the silhouette of a Panzer IV or a Kübelwagen; more seeds only give other
  fantasy vehicles. The shape has to come from a photo or drawing: [structure from a template](#structure-from-a-template).
- **The FLUX 3 upsampler fills gaps with inventions:** write what matters into the prompt and check `caption`.
- **Negative prompt with FLUX 3, Krea 2 and Lightning:** it has no effect. Phrase exclusions positively ("plain light
  grey background" instead of "no background").
- **NVFP4 needs PyTorch with cu130:** with cu128 everything becomes three to five times slower. The setup installs
  cu130.
- **Check results at full resolution:** downscaled previews hide exactly the errors that matter, such as a rope handle
  without a hole.

## For maintainers

| What | Where |
|---|---|
| Catalog entries, `features`, texts | `server/nvai/catalog.py`, English texts `catalog_en.py` |
| ComfyUI graphs | `server/nvai/workflows.py` (modeled on ComfyUI's templates) |
| Upsampler, box logic, cache | `server/nvai/flux3_prompt.py` (based on BFL's reference code, Apache-2.0) |
| MiniMax H3 | `server/nvai/minimax.py` |
| Job flow | `server/nvai/jobs.py` |
| MCP instructions and tool texts | `server/nvai/mcp_server.py` |
