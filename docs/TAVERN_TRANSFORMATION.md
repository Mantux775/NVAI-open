# The tavern transformation: seven shots from one prompt

[Deutsch](de/VERWANDLUNG_TAVERNE.md)

A woman in a maid outfit steps out of a medieval tavern and into a patch of black ink. The ink climbs up her clothes and
closes into a cocoon, a blade cuts it open, and the same woman steps out in a goth outfit. Seven shots with
sound, 15 seconds in one piece, from one prompt and one character sheet.

<p align="center">
  <a href="https://www.youtube.com/watch?v=AN57bXN5twg"><img src="images/tavern.webp" width="640" alt="A woman in a maid outfit steps out of a tavern into black ink, a cocoon closes around her, and she steps out in a goth outfit with a sword"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=AN57bXN5twg"><b>Watch it with sound on YouTube</b></a> (15 s), or read on how it was made.</sub></p>

The scene is a rebuild. The prompt comes from [Yukiwqno on X](https://x.com/Yukiwqno/status/2138996591281455593).
u/ArjanDoge showed on r/StableDiffusion that it runs on a graphics card with 16 GB, and shared the text and the settings.
The character sheet was not in the post, so it had to be made.

The idea, the choice of the sheet and every approval came from a person. Claude Code operated NVAI-open. Everything was
made locally on one graphics card (RTX 5060 Ti 16 GB).

| Step | Tool | Time |
|---|---|---|
| Four character sheets to choose from | FLUX 3 Image Klein, 1920 × 1280, small faces recomputed | 6:38 min |
| Corrections on the chosen sheet | a script by Claude Code, processor only | a few seconds to run |
| The scene, 15.1 s at 1280 × 704 | MiniMax H3 Reference, 20 steps, Spark, step cache | 24:20 min |

Loading the model and reading the prompt took just under a minute, the 20 steps 22 minutes, decoding and saving 1:22 min. One
step takes 78 s, and the step cache skipped three of the 20. The card ran at 179 W and at most 80 °C. Its memory peaked at
15.2 of 16 GB during the first steps and then stayed flat; decoding needed less than 10 GB.

<sub>Core i7-14700K, 64 GB DDR4-3600, RTX 5060 Ti 16 GB (PCIe 5.0 x8), Windows 11, driver 621.47, ComfyUI 0.50.0, PyTorch
2.14.1, NVAI-open 1.19.0.</sub>

## 1. The character sheet

![Four character sheets of the same description: a large portrait and four full-body views each](images/tavern-sheets.jpg)

The description comes from the prompt: a 26-year-old woman, cream-blonde hair, pale blue-grey eyes, a short sword on her
left hip. On the sheet she wears plain clothes, because both outfits are described in the prompt. Number 4 was chosen for
its face. Three things on it were wrong:

![The chosen sheet before and after the corrections, with the three flaws numbered](images/tavern-sheet-fix.jpg)

1. The curved strand on her crown, which the prompt asks for, floated in the air as a loose arc.
2. The portrait touched the first view, and two scabbards crossed.
3. The sword hung on her right hip in the profile and from behind, although the description says left. That was so on all
   four sheets.

The arcs were removed, every view got its own space, and the profile and the back view were mirrored, so the sword
hangs on her left hip everywhere. The large face stayed as it was. NVAI-open has no button for this yet, Claude Code wrote a
script for it.

**Worth checking on every sheet:** things that sit on one side only (a sword, a bag, a scar) in every view, and a clear
gap between the portrait and the views.

## 2. The prompt

It went in unchanged, 14,223 characters. It is worth reading for its structure:

- First the woman, bound to `<Picture 1>`, then both outfits, each with the list of shots it appears in.
- One line says what is kept from the sheet (face, hair, build) and what is replaced (clothes, background, expression).
- Every shot names its framing and its lens, and from the second one on the time of the cut: "[Shot 2] At 00:02.800, the
  camera cuts to a low close-up at ground level on an 85mm lens". After that one action, step by step.
- The sounds have a field of their own, from the creaking door to the flapping cloth. Music is set to "N/A".

## 3. The run

In the Studio this is one scene: model MiniMax H3 Reference, 15 s, 1280 × 704, the sheet as the reference image.
Everything else was left at NVAI-open's presets. A first run was stopped after five steps, because the sword on the sheet was
still on the wrong side.

## 4. The result

![Eight moments of the clip: the smile at the tavern door, the boots in the ink, the fright, the ink on her face, the new boots, the blade in the cocoon, the hand on the headband, the last look](images/tavern-shots.jpg)

The seven shots come in the right order, and every cut is within a quarter of a second of the time in the prompt. It is one
woman with one face throughout, and her eyes and hands hold up in every shot. The clothes follow the text closely: the
slate blue-grey dress, the brown laced boots, later the crescent-shaped buckles and the high-necked black lace.

What it missed:

- **The hair.** The prompt asks for hip length. From the third shot on it only reaches her shoulders.
- **The blade** should pierce the cocoon from inside. It comes in from the side, as in the clip on Reddit.
- **The first wink** closes both eyes.
- **The tavern sign** got made-up letters under the painted jug.

## Licenses

MiniMax H3 needs a separate license from MiniMax in the EU, the UK, South Korea and the USA, private use included.
Video model: MiniMax H3. FLUX 3 Image Klein: FLUX Kommunity License. The prompt is by Yukiwqno.
