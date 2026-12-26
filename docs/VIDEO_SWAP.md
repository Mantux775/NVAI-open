# Swap in the video

*Deutsch: [de/VIDEO_TAUSCHEN.md](de/VIDEO_TAUSCHEN.md)*

Change what a finished clip shows without losing its movement: other clothes or colors, another object, a different
posture, or the movement of one clip performed by another person. Under every finished video in Generate the step
"⇄ Swap in the video", in the Studio the section "Swap in the video" of a video scene. The result is a new video (in the
Studio a new take) in the size, length and with the sound of the original; the original stays.

## Three ways

| Way | What you give | What happens |
|---|---|---|
| **Change the look** | one English sentence about what changes ("the man wears a bright yellow hooded raincoat") | FLUX 3 changes the first frame, LTX-2.5 recomputes the clip from it and follows the poses of the original frame by frame. Gestures, steps and camera stay. |
| **Change the pose** | one English sentence about the new posture ("she raises her right hand and waves") | FLUX 3 changes the posture in the first frame, LTX-2.5 recomputes the clip from it. The movement afterwards is new. |
| **Take over the movement** | a photo (or video) of a person | That person performs the movement of the clip. FLUX 3 first places them in the first pose and framing of the clip. |

With "Keep the original sound" (preset) the sound of the clip stays frozen in the model, so lips follow the words.

### Change the look: clothes, objects, colors

"the man wears a bright yellow hooded raincoat instead of his dark sweater": the raincoat is there from the first frame,
the head turn, the step to the right and the camera pan come from the original.

![Original on the left, yellow raincoat on the right, at 0.2 s and 2.9 s](images/video-swap-look.jpg)

### Change the pose

"the man raises his right hand to shoulder height and waves at the camera": FLUX 3 puts the hand up in the first frame,
LTX-2.5 lets him wave through the whole clip. Face, cap and harbour stay.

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
4. **Format:** Union-Control reads its guide at half resolution, so the clip is computed on a 128-pixel grid (1280 × 704
   becomes 1408 × 768) and then brought back to the size, length and frame rate of the original, with its sound.

## Tips

- Write the change, not the whole scene: "the man wears a bright yellow hooded raincoat instead of his dark sweater".
  Name what has to stay only if it matters.
- The background is recomputed, not copied: boats, signs and small details can differ slightly from the original.
- Over a few seconds a face can drift a little. "☺ Recompute face" with the person's photo brings it back.
- Large changes of shape (a coat over a T-shirt, a hat) work; the movement still comes from the original poses.

## Requirements

LTX-2.5 and, for "Change the look" and "Take over the movement", its optional files Union-Control (0.65 GB, LTX-2
Community License) and SDPose (2 GB, MIT). Download LTX-2.5 again under "Models"; it only fetches what is missing.
FLUX 3 Image Klein for the first frame. On the Mac this needs a [rented server](REMOTE_GPU.md#on-the-mac).

<details>
<summary>Measured on an RTX 5060 Ti 16 GB</summary>

| Clip | Way | Time |
|---|---|---|
| Harbour, 1280 × 704, 3 s | Change the look | 177 s (FLUX 3 22 s, LTX-2.5 150 s) |
| Harbour, 1280 × 704, 3 s | Change the pose | 96 s (FLUX 3 22 s, LTX-2.5 70 s) |
| Harbour → baker, 1280 × 704, 3 s | Take over the movement | 155 s (FLUX 3 34 s, LTX-2.5 117 s) |

</details>

Licenses: what FLUX 3 computes falls under the FLUX Kommunity License, the video under the LTX-2.x Community License
(free below 10 million US-$ revenue, label published clips as AI-generated).
