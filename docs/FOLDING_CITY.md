# Folding City: a film shot from a grey blocking

[Deutsch](de/FALTENDE_STADT.md)

An 8-second shot in the spirit of the folding Paris street from *Inception*: a couple walks down a street, far ahead the
street rolls up into the sky, and at the end the city hangs upside down above them. The method follows a post by
u/Decent-Regret4159 on r/StableDiffusion: text alone missed the shot eight times out of eight, but a grey 3D blocking
with one character sheet per person got there.

<p align="center">
  <img src="images/folding-city.webp" width="640" alt="Left the grey blocking from Blender, right MiniMax H3: a couple walks down a Paris street that rolls up and hangs upside down above them">
</p>
<p align="center"><sub>Left the grey blocking, right MiniMax H3, 8 s</sub></p>

The idea, the choice of the original and every approval came from a person. Claude Code wrote the Blender script and
the prompts and operated NVAI-open. Every image and video was made locally on one graphics card (RTX 5060 Ti 16 GB).
The method on its own, with the files: [From a grey blocking to a film shot](BLOCKING.md).

| Step | Tool | Time |
|---|---|---|
| Blocking, four versions of 192 frames | Blender 5.1, one Python script, Workbench | about 1 min per render |
| Character sheets, four per person | FLUX 3 Image Klein, 1920 × 1280 | about 30 s each |
| Eyes in the small views, three per sheet | FLUX 3, like "Recompute face" | 38–47 s per face |
| The shot, 8 s at 1344 × 768, two runs | MiniMax H3 Reference, 20 steps, sol-attn, INT8 attention | 31.0 and 30.8 min |
| Upscale ×2 to 2688 × 1536 | RelayVSR | about 2 min per clip |

## 1. The blocking

![Top the first blocking: a hinge at 105° and capsules. Bottom the final one: a round arc that rolls over, jointed mannequins, three rows of buildings per side](images/folding-city-blocking-versions.jpg)

The first blocking (top) folded the far city up on a hinge, with two capsules as the people. MiniMax followed it, but
the result read as a ramp and, at the end, as a view down onto a city. The original's blocking was rounder and rolled
over completely. Version 3 (bottom) does the same:

- **A round arc instead of a hinge**, radius 60 m. The buildings stay perpendicular to the road, the street rolls over to
  180°, and the far half of the city hangs upside down above the couple.
- **Start flat.** In a first draft of version 3 the street was already bent in the first frame; it read as a set.
- **Jointed mannequins that walk**, charcoal grey on the left (him), red on the right (her).
- **Enough city.** Three rows of buildings per side with lanes and cross streets, so the hanging city reads as blocks
  from below. A cross street right next to the camera looked like a hole in the wall and went.
- **Smooth curves.** The camera moves from the first frame and tilts up gently. The fold first stuttered: Blender eased
  between shape keys placed every six frames, so the motion braked four times a second. One shape key per frame fixed it.

Script, .blend and the rendered blocking: [BLOCKING.md](BLOCKING.md#1-the-blocking-in-blender).

## 2. Character sheets

![The two character sheets: her with long copper-red hair and a red coat, him in a charcoal grey overcoat](images/folding-city-sheets.jpg)

One sheet per person: a large close-up and four full-body views (front, three-quarter, profile, back), painted by
FLUX 3 from a short description in English. Four were made per person and one was chosen each.

The eyes of the small views were broken on all eight sheets. Their heads are only 90 to 140 px tall, and below about
150 px the pupils go missing. Each small face was cut out at four times the size, its features blurred, repainted by
FLUX 3 with the close-up as the reference, and put back exactly in place:

![A character sheet; below, the three small heads before and after (left of each pair before, right after)](images/character-sheet.jpg)

In NVAI-open 1.8.5 this became a button: **＋ Create character sheet** below the reference images. It paints the sheet
and recomputes the small faces by itself, profile included.

![Generate → Video: the character sheet form below the reference images, with a description, two sheets and about 6 min](images/folding-city-sheet-maker.jpg)

## 3. MiniMax H3 with the blocking as `<Video 1>`

![Generate → Video with MiniMax H3 Reference on the path "Layout video": the blocking, the two sheets as Picture 1 and 2, the prompt and 31 min on the button](images/folding-city-generate.jpg)

The reference version of MiniMax H3 takes reference videos next to reference images. In NVAI-open 1.8.5 the path is
called "Layout video": the blocking becomes `<Video 1>`, the sheets `<Picture 1>` and `<Picture 2>`. The prompt follows
the lessons of the original post:

- each person is bound to a mannequin color ("the woman from `<Picture 1>` … who is the red figure in `<Video 1>`");
- "exactly two people";
- the hanging city gets ground: roofs, streets and parked cars facing down;
- deep focus;
- one line keeps the grey look out: "Follow only the camera path, the timing and the motion of `<Video 1>`, never its
  look."

The full prompt is on the [method page](BLOCKING.md#3-minimax-h3-with-the-blocking-as-video-1). The blocking goes in at
half size (672 × 384): at full size it would almost double the sequence and take well over an hour on 16 GB. The second
run was started from the Studio, where the character sheets sit right below the path:

![The Studio with the scene: the layout video, the two character sheets as Picture 1 and 2, the prompt and the result in the monitor](images/studio-character-sheets.jpg)

## 4. Two runs

![Top the final blocking, bottom MiniMax H3, five moments of the 8 s shot](images/minimax-blocking.jpg)

The result follows the blocking frame by frame: the couple walks, the street rises in the distance, the camera tilts up,
and the city hangs above them with blocks, courtyards, cross streets and parked cars.

![Both runs at 6.9 s: left the first blocking, the camera looks down onto a city; right the final one, the city hangs overhead, framed by the buildings next to the couple](images/folding-city-run1-run2.jpg)

The first run (left) shows what the hinge did: the camera looks down onto a city. With the rolled-over street (right)
the city hangs overhead, framed by the buildings next to the couple.

## Licenses

MiniMax H3 needs a separate license from MiniMax in the EU, the UK, South Korea and the USA, private use included.
Video model: MiniMax H3. FLUX 3 Image Klein: FLUX Kommunity License. The Blender script is MIT, like NVAI-open.
