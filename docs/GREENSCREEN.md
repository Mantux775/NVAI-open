# Green screen: start images and keyed videos

Generate → **Green screen** (since 1.9.3) keys people filmed in front of green (or blue) and puts them into a scene. No
AI touches the face: the person stays the real one, with their lips and timing. It runs on the processor, so every
graphics card works, Radeons included.

![Left: two photos in front of a green screen. Right: the same people on an empty stage, keyed with the defaults, the light taken from the stage](images/greenscreen-before-after.jpg)

## Two results

- **Start image** (PNG): one frame of your recording in the new scene. Under Video, LTX-2.5 animates it; give it your
  recording as its sound ("Given sound") and the lips follow your original line. LTX-2.5 draws the face anew in every
  frame, so the likeness depends on the face size: plan a close-up.
- **The whole video keyed**: every frame on the background, the sound stays as recorded. The real performance with
  nothing generated on the person: the choice when the likeness matters most. It runs on the processor: a clip of
  6 seconds in 1080p takes about 50 seconds on an 8-core Ryzen 7, longer on smaller ones.

## Carried over with MiniMax H3 (Ripple)

For a video there is a third way (since 1.9.4): **Carry over with H3** turns the current frame into a start image and
lets MiniMax H3 carry it over the clip around it (3 or 5 s). The motion, timing and sound of the recording stay, and the
light of the scene lies on the person in every frame. Unlike the two results above, H3 computes the whole picture anew,
at 1 MP (16:9: 1332 × 750), so fine detail gets softer. In a test the face and both hands stayed as recorded and the
sound lay on the picture to within 10 ms; 5 s took about 11 min on an RTX 5060 Ti 16 GB (6 steps, sol-attn and INT8
attention, about 12 GB of graphics memory).

> **⚠️ Not allowed in the EU, the UK, South Korea or the USA without a separate license from MiniMax.** The MiniMax H3
> Community License covers this way and its results as well.

It needs MiniMax H3 (`minimax-h3-fl2va-int8`) with the Pika H3 Flex LoRA and the Ripple LoRA by WepeNerd (under
Models); the first run sets up WepeNerd's Ripple nodes (MIT) at a fixed version.

## Step by step

1. **Recording:** an image or a video from the history, or upload one. For a video, pause it where the start image
   should be.
2. **Background:** generate it (place, light, time of day and the eye level of your recording; two variants with your
   image model), take an image or a video from the history (a video runs along with the keyed clip), or a colour.
3. **Format:** 1088 × 1920 or 1920 × 1088 for LTX-2.5 at 1080p, 704 × 1280 or 1280 × 704 at 720p (Radeon cards). The
   person keeps their height in the picture and stands bottom centre.
4. **Keying:** the screen colour comes from the picture edge. The defaults fit most recordings; the preview shows the
   picture or the matte (white = person).
5. **Placement and light:** size and position, and how much of the background light the person takes on.
6. **Project** (optional): the results go into the folder of a Studio project.

## Settings

| Setting | Default | When to change |
|---|---|---|
| Tolerance | 50 % | Screen spots or shadows remain: higher. Parts of the person disappear: lower |
| Soft edge | 50 % | Hair or motion blur looks cut out: higher |
| Remove green from the edges | 60 % | Green cast on grey hair, skin or white: higher. Green clothes turn grey: lower |
| Shrink the edge | 20 % | A light ring around hair: higher |
| Take on the background light | 50 % | The person looks pasted in: higher |

What the keyer does: the screen colour per area (floor and wall each their own), edges from the mix of screen and
person (hair strands partly transparent), the screen light removed in the direction of the screen colour (grey hair
turns grey again, skin stays as it is), tracking marks and specks removed.

## Tips

- **Light the screen evenly** and keep the person a few steps in front of it: fewer shadows, less green on hair and
  shoulders.
- **No green clothes** in front of green: they are keyed out as well. For green clothes, use a blue screen.
- **The same light in the background:** describe the light of your recording and the eye level of the camera.
  Otherwise even a clean key looks pasted in.
- **Likeness:** the start image keeps the face exactly, LTX-2.5 redraws it in every frame. The whole keyed video keeps
  it completely.

## For agents

Over MCP `greenscreen(source_path=…, background_prompt=… or background_path=…, output="image", "video" or "ripple")`;
REST `POST /api/greenscreen/preview` (JPEG, no asset), `POST /api/generate/greenscreen` (job) and
`POST /api/generate/ripple` (`source_asset_id`, `anchors` with `asset_id` and `time_s`, `duration_s`). Deutsch:
[de/GREENSCREEN.md](de/GREENSCREEN.md)
