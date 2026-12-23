# From a grey blocking to a film shot

A rough grey animation sets the camera and the motion, one character sheet per person sets who is seen, and
MiniMax H3 turns it into the shot. The method follows a post by u/Decent-Regret4159 on r/StableDiffusion: text alone
missed eight times out of eight, a grey blocking with character sheets got there. Everything here ran in NVAI-open 1.8.5
on one RTX 5060 Ti with 16 GB. How this example was made, step by step: [Folding City](FOLDING_CITY.md). Deutsch:
[de/BLOCKING.md](de/BLOCKING.md).

![At 2.5 s: left the grey blocking from Blender with two mannequins on a street that starts to rise, right MiniMax H3 with the same shot, a couple on a Paris street that curls upward](images/blocking-to-film.jpg)

> **License:** MiniMax H3 needs a separate license from MiniMax in the EU, the UK, South Korea and the USA, private use
> included. Without it, do not publish what it makes. See [MODELS.md](MODELS.md#minimax-h3-since-0518).

## 1. The blocking in Blender

The example scene folds a Paris street over the heads of two people, like in *Inception*:

- a grey block city with three rows of buildings per side, lanes, cross streets and parked cars;
- two jointed mannequins that walk away from the camera: charcoal grey is him, red is her;
- far ahead the street bends upward on a round arc and rolls over until the far half of the city hangs upside down
  above them;
- the camera follows, tilts up smoothly and glides along under the hanging city.

8 s at 24 fps, 1344 × 768 (MiniMax H3's own size), rendered with Workbench in about a minute.

- [`blocking/fold_blocking_v3.py`](blocking/fold_blocking_v3.py) builds and renders the scene:
  `blender --background --factory-startup --python fold_blocking_v3.py -- <output folder>`, then join the PNG frames
  into a video, for example `ffmpeg -framerate 24 -i f_%04d.png -c:v libx264 -pix_fmt yuv420p blocking.mp4`.
- [`blocking/fold_blocking_v3.blend`](blocking/fold_blocking_v3.blend) is the finished scene. The fold is one shape key
  per frame, so it plays in Blender without the script.
- [`blocking/blocking_v3.mp4`](blocking/blocking_v3.mp4) is the render that went into MiniMax.

What mattered, from four versions:
- **Start flat.** A street that is already bent in the first frame reads as a set, not as an event.
- **A round arc, not a hinge.** A hinge read as a ramp; on an arc the buildings stay perpendicular to the road.
- **Enough city.** One row of buildings per side left empty ground in the sky. Three rows with lanes and cross streets
  read as city blocks from below.
- **Smooth curves.** The camera starts moving at once and tilts up gently. A shape key only every six frames made the
  fold pulse four times a second; one key per frame fixed it.
- **Colors as names.** Each mannequin has one strong color, so the prompt can say who is who.

## 2. Character sheets

Under Generate → Blocking (or Video), below the reference images, and at a Studio scene with MiniMax H3 Reference,
**＋ Create character sheet** paints one sheet per person from a short description: a large close-up on the left, four
full-body views on the right (front, angled, profile, back), FLUX 3 at 1920 × 1280. Describe age, origin with facial
features, hair, clothing and shoes, in English.

The heads of the small views are only 90 to 140 px tall, and below about 150 px the pupils go missing. NVAI-open
therefore finds the small faces (also in profile), recomputes each one from the close-up and puts it back exactly in
place. About 3 min per sheet; make two and pick one.

For a person who comes back in several shots a [character card](CHARACTER_CARDS.md) is better: every view is painted on its
own from the chosen main picture, and "Compose sheet" puts them side by side, all about equally large.

![A character sheet; below, the three small heads before and after (left of each pair before, right after)](images/character-sheet.jpg)

## 3. MiniMax H3 with the blocking as `<Video 1>`

Generate → **Blocking** picks MiniMax H3 Reference, the path **Layout/Blocking** and 1344 × 768 by itself. Above it a
guide leads through four steps: download the model if it is missing, take the example blocking or the Blender
script, make the character sheets, insert a prompt template, with the tips below. The blocking is `<Video 1>`, the
sheets are `<Picture 1>`, `<Picture 2>` in their order. In the Studio every video scene has the same guide as the
fold **Blocking**, with the character sheets right below the path.

![The Studio with the scene: layout video, the two character sheets as Picture 1 and 2, the prompt, and the result in the monitor](images/studio-character-sheets.jpg)

The prompt:
- bind each person to a mannequin color: "the woman from `<Picture 1>` … who is the red figure in `<Video 1>`";
- say "exactly two people" when there are two;
- give the hanging city ground: roofs, streets and parked cars facing down;
- ask for deep focus;
- one line keeps the grey look out: "Follow only the camera path, the timing and the motion of `<Video 1>`, never its
  look." NVAI-open adds it when the prompt does not mention `<Video 1>`.

Settings: 1344 × 768, 192 frames (8 s), the preselected 20 steps with sol-attn and INT8 attention. The blocking goes in
at half size (672 × 384); at full size it would almost double the sequence. **31 min on 16 GB**, measured in
ComfyUI (tela, the default on RTX 30/40/50, has not been measured with a blocking yet). "⤡ Upscale" would double it to
2688 × 1536 in about 2 min, but on a fast-moving clip it rounded edges and invented content.

![Top the grey blocking, bottom MiniMax H3 with the blocking as Video 1 and two character sheets, five moments of the 8 s shot](images/minimax-blocking.jpg)

<details><summary>The full prompt</summary>

```text
Realistic live-action cinematic look, shot on 35 mm film in deep focus, everything sharp from the couple to the far end
of the street. A long, straight Parisian street on a clear, bright afternoon: tall cream limestone Haussmann buildings
with wrought-iron balconies and grey zinc mansard roofs, café awnings with small tables on the sidewalks, and parked
cars along both curbs. Exactly two people walk side by side away from the camera at a brisk, natural pace, seen from
behind: on the left the man from <Picture 2>, with exactly his face, dark hair and charcoal grey overcoat, who is the
charcoal grey figure in <Video 1>; on the right the woman from <Picture 1>, with exactly her face, long copper-red hair
and red wool coat, who is the red figure in <Video 1>. Far ahead the street bends upward in a smooth curve: the road,
the buildings and the parked cars roll up into the sky and over the top in one continuous movement, until the far half
of the city hangs upside down high above them, its roofs, streets and parked cars facing down. The camera follows the
couple from behind, then tilts smoothly upward until it looks straight up at the upside-down city overhead and glides
along beneath it. Follow only the camera path, the timing and the motion of <Video 1>, never its look. Audio: brisk
footsteps on stone, distant city traffic, and a deep groaning rumble of stone and steel as the city folds.
```

</details>

LTX-2.5 takes a blocking too (path "Layout/Blocking" with the Layout-To-Render LoRA, a start image painted from its first
frame for the look); see [MODELS.md](MODELS.md#ltx-25).
