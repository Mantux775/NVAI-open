# Swap in the video

*Deutsch: [de/VIDEO_TAUSCHEN.md](de/VIDEO_TAUSCHEN.md)*

Change what a finished clip shows without losing its movement: other clothes or colors, another object, a different
posture, or the movement of one clip performed by another person. Under every finished video in Generate the step
"⇄ Swap in the video", in the Studio the section "Swap in the video" of a video scene. The result is a new video (in the
Studio a new take) in the size, length and with the sound of the original; the original stays.

## Three ways

| Way | What you give | What happens |
|---|---|---|
| **Change the look** | one English sentence about what changes ("the man wears a bright yellow hooded raincoat") | FLUX 3 changes the first frame, LTX-2.5 recomputes only what changes and follows the poses of the original frame by frame. Gestures, steps, room and camera stay those of your clip, and so does the face if your sentence is not about it. |
| **Change the pose** | one English sentence about the new posture ("she raises her right hand and waves") | FLUX 3 changes the posture in the first frame, LTX-2.5 recomputes the clip from it. The movement afterwards is new. |
| **Take over the movement** | a photo (or video) of a person | That person performs the movement of the clip. FLUX 3 first places them in the first pose and framing of the clip. |

With "Keep the original sound" (preset) the sound of the clip stays frozen in the model, so lips follow the words.

### Change the look: clothes, objects, colors

"the man wears a bright yellow hooded raincoat instead of his dark sweater": the raincoat is there from the first frame,
the head turn, the step to the right and the camera pan come from the original. The boats, the houses, his cap and his face
are the real pixels of your clip, only the raincoat and his hands were computed.

![Original on the left, yellow raincoat on the right, at 0.2 s and 2.9 s](images/video-swap-look.jpg)

### Change the pose

"the man raises his right hand to shoulder height and waves at the camera": FLUX 3 puts the hand up in the first frame,
LTX-2.5 lets him wave through the whole clip. Face, cap and harbour stay.

The whole clip is drawn anew here, the face too. Say where the person looks and name the color of their eyes ("…, looking at the camera with big
bright green eyes"). Without that, the bright green eyes of an animated figure came out almost black in 3 of 3 runs.

![Original, then the waving man at 0.8, 1.6 and 2.8 s](images/video-swap-pose.jpg)

### Take over the movement

The baker from a photo performs the movement of the man on the quay: she turns and steps to the right, in her own bakery.

![Photo of the baker, the original clip, and the result at 1.0 and 2.9 s](images/video-swap-motion.jpg)

## How it works

1. **First frame:** FLUX 3 Image Klein edits the first frame ("Edit the first image: … Keep everything else exactly
   unchanged"). The edited frame stays as its own image in the history, so you can see what the video starts from.
2. **Poses:** SDPose (built into ComfyUI, MIT) reads body, hands, face and feet in every frame of the original and draws
   them as a skeleton video.
3. **Clip:** LTX-2.5 renders the clip in two stages from the edited first frame, guided by the skeleton through
   Lightricks' Union-Control IC-LoRA (the same set-up as Lightricks' LTX-2.5 Union Control workflow). The original sound
   is encoded and frozen.
   - **Change the look:** the body points and the edited first frame tell which parts of the person are new (for a sweater
     the torso, the arms and the hands). Only that area is free in the model, the rest of your clip stands fixed around it,
     and at the end the area is laid back into the original, in its light. A collar or a hood that covers a bit of the cheek
     moves along with the head, the rest of the face stays. If the whole picture changes (night instead of day, another
     style), everything is recomputed.
   - **The description:** the text of your old clip is rewritten to fit the change before the video model reads it. A clip
     described as "both hands on his hips" would put the raised hand down again. The language model on your computer does
     that in a few seconds.
   - **Take over the movement:** the language model puts the pose of your clip's first frame into words, so FLUX 3 really
     places the new person in it, and then writes the new person and their place into the description. Whether the camera
     holds still is measured in your clip.
4. **Format:** Union-Control reads its guide at half resolution, so the clip is computed on a 128-pixel grid (1280 × 704
   becomes 1408 × 768) and then brought back to the size, length and frame rate of the original, with its sound.

## Tips

- Write the change, not the whole scene: "the man wears a bright yellow hooded raincoat instead of his dark sweater".
  Name what has to stay only if it matters. NVAI-open fits the rest of the description to it.
- "Change the look" leaves the room exactly as it is in your clip, and the face too, unless your sentence is about it
  (glasses, a beard, make-up). With a new hat or hood the face still stays the real one.
- With the other two ways the whole picture is new: boats, signs and small details can differ slightly from the original,
  and over a few seconds a face can drift a little. "☺ Recompute face" with the person's photo brings it back.
- One person in the picture works best: NVAI-open follows the movement of one.
- One run takes up to 5 seconds in 1920 × 1080 (longer in smaller sizes). Short clips stay closest to the original: in a
  test with 7 seconds the light got darker from the middle on, and the room behind the person changed. In the Studio the
  5 seconds you see count: the lead-in in front of a scene, which the edit skips, is left out if it does not fit.
- Large changes of shape (a coat over a T-shirt, a hat) work; the movement still comes from the original poses.

## Requirements

LTX-2.5 and, for "Change the look" and "Take over the movement", its optional files Union-Control (0.65 GB, LTX-2
Community License) and SDPose (2 GB, MIT). Download LTX-2.5 again under "Models"; it only fetches what is missing.
FLUX 3 Image Klein for the first frame. On the Mac this needs a [rented server](REMOTE_GPU.md#on-the-mac).

<details>
<summary>Measured on an RTX 5060 Ti 16 GB</summary>

| Clip | Way | Time |
|---|---|---|
| Harbour, 1280 × 704, 3 s | Change the look | 196 s (FLUX 3 21 s, LTX-2.5 120 s) |
| Harbour, 1280 × 704, 3 s | Change the pose | 96 s (FLUX 3 22 s, LTX-2.5 70 s) |
| Harbour → baker, 1280 × 704, 3 s | Take over the movement | 201 s (FLUX 3 43 s, LTX-2.5 142 s) |
| Animated film, he waves instead, 1920 × 1088, 5 s | Change the pose | 273 s (FLUX 3 60 s, LTX-2.5 193 s) |
| Animated film, Grandma dances his dance, 1920 × 1088, 5 s | Take over the movement | 490 s (FLUX 3 129 s, LTX-2.5 330 s) |
| Animated film, gray → Christmas sweater, 1920 × 1088, 5 s | Change the look | 466 s (FLUX 3 54 s, LTX-2.5 292 s) |
| Animated film, cookies → apples, 1920 × 1088, 5 s | Change the look | 457 s (FLUX 3 54 s, LTX-2.5 283 s) |

The rest of the time with "Change the look" goes into reading the movement, finding the area and laying it back.

</details>

Licenses: what FLUX 3 computes falls under the FLUX Kommunity License, the video under the LTX-2.x Community License
(free below 10 million US-$ revenue, label published clips as AI-generated).
