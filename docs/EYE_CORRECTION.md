# Eyes in small faces

When a person is small in the picture (a whole figure, or framed from the knees up), video models often draw the eyes
as blurry, shapeless holes: the pupils are missing, and they change from frame to frame. The start image can be
perfectly clean; the damage starts in the first frame of the video.

## Why it happens

Video models do not compute every pixel. They first compress the picture into a much smaller grid and generate that
grid. MiniMax H3 combines 32 × 32 pixels into one unit (its model card: 16-fold compression, then 2 × 2 cells per
token); LTX-2.5 compresses about as strongly. At 1344 × 768 a face from the knees up is about 105 px tall, which is
only about three units; one eye is smaller than a single unit. The model has no room for a pupil and invents one, a
little differently in every frame. Another seed does not change that.

Measured with a man walking toward the camera, face about 105 px at 1344 × 768:

| Version | Eyes |
|---|---|
| Start image (1920 × 1088, face 147 px) | clean |
| The same start image scaled down to 1344 × 768 | still recognizable |
| First frame of the video at 1344 × 768 | gray, pupils missing |
| First frames of the video at 1920 × 1088 (face about 150 px) | pupils present |
| 1344 × 768 with the face recomputed (see below) | clean in every frame |

## What helps

1. **Closer framing.** From the waist up or closer, the face gets 250 px and more; then the model has enough units
   for the eyes. This is the most reliable fix when the shot allows it. NVAI-open measures the distance between the eyes
   in every new image and warns below 40 px: such a face fell apart in the video as soon as the head moved, from about
   70 px it held even while singing. Make such an image again closer, recomputing it does not help.
2. **Draft, then final.** "Draft first" computes only the first stage of a clip, so you soon see motion, camera and sound.
   "⇧ Final" (under the video in Generate, at the scene in the Studio) then finishes exactly this clip. Judge the eyes
   only there, faces and fine detail become sharp in the final. On an RTX 5060 Ti with 16 GB: LTX-2.5 at 1920 × 1088 with
   best quality (DFR), 5 s, draft in about 85 s, final in under 4 minutes; MiniMax H3 "Best picture" at 1920 × 1056, 5.2 s,
   draft in 4:30, final in 3:15 minutes.
3. **Recompute the face.** Under a finished image or video "☺ Recompute face" (Generate), or under the takes of a
   scene (Studio, field "original photo of the person"). One frame of the clip is redrawn with FLUX 3 and the original
   photo; the facial features of the clip are blurred first, so the face comes from the photo and does not drift with
   the clip. Head pose, headgear, light and background stay. In a video a tracker lays this face onto the moving head
   in every frame and matches the light frame by frame. The eyes are the same, clean ones in every frame; when the clip
   blinks, its own eyelids stay, and so does the outline of the face. The result is a new take; the old one stays.
   NVAI-open usually finds the photo by itself (from "Person from a photo", back through start image and still);
   otherwise drag one into the field. About 1 minute for an image, 2 to 5 minutes for 6 seconds of video.

   Where the camera moves in or the head turns, one redrawn face does not fit the whole clip. Since 1.12.4 NVAI-open then
   draws it again at up to three more places, about 40 seconds each, and changes from one to the next during a blink
   if there is one. Where no face can be found (the head is turned away), the original stays.

   Limit: the mouth comes from the redrawn face and no longer moves. So this is for clips without speech; with speech
   rather frame closer, use "⇧ Final" or the next way.

   ![A woman at 2.5 s: on the left eyes without pupils, on the right recomputed from a sharp portrait of her](images/face-photo-eyes.jpg)
   ![Before and after: a small face from a 1280 × 704 video by LTX-2.5, recomputed from the photo (invented person)](images/face-recompute.jpg)
4. **Recompute the face with sound** (since 1.8.7). Under a finished video "☺ Recompute face with sound" (Generate), or
   in the scene section "Recompute face" the way "With sound" (Studio). No photo is needed: LTX-2.5 redraws the mouth in
   an enlarged, steady crop of the face, and the clip's own sound keeps the lips on the words. So it also works for clips
   with speech. For large faces (150 px and more) lips, teeth and the inside of the mouth are new, skin, beard and eyes
   stay as they were; smaller faces get the whole face, gently. Tested on four speaking people (faces of 190 to 372 px):
   mushy or merged teeth became clean rows of teeth. You get a new result next to the original; compare both. Every run
   turns out differently, so if a tooth looks wrong, run it again. Whatever is in front of the mouth (a microphone, a
   hand) is redrawn too. About 2.5 minutes for 5 seconds of video.

   Limit: it does not repair broken eyes. Without a sharp model of the face the video model draws blurry eyes as
   half-closed lids (tested on a face of 89 to 124 px). For eyes without pupils use way 3, with the original photo.

## What does not help

- **Another seed:** the eyes are lost in the compression, every seed loses them.
- **Upscaling the finished video** (RelayVSR, SeedVR2 and similar): they sharpen what is there, a blurry hole
  becomes a sharp hole. With small faces RelayVSR can also give a painted look.
- **Face restorers that work frame by frame** (GFPGAN, CodeFormer and others): they redraw the eyes, but differently
  in every frame, so the face flickers. Several of them may not be used commercially.

## Guide: one person in five roles

A person walks toward the camera and changes role about every second, say firefighter, emergency doctor, police
officer, plumber, construction worker. The crossfade looks like a morph because face, posture, street and light stay and
only the clothes and the tool change. Everything works in the NVAI-open interface.

1. **Photo.** A frontal, sharp portrait: a photo of your own (with the person's consent) or one made under Generate →
   Image.
2. **Start image of the first role.** Generate → Image, "Person from a photo": crop the photo to head and shoulders,
   FLUX 3, size 1920 × 1088. In the prompt: role, clothes and tool, "walks toward the camera down the middle of a dark
   street at night", the framing ("framed from the knees up, his head near the top edge") and light from the front
   ("a soft, bright light from the front keeps his face and eyes clearly lit"), backlight low behind the legs, never at
   head height. Render four variants and check the eyes at full size.
3. **Studio project.** 1920 × 1080, five video scenes side by side, one per role. Model MiniMax H3 (mind its license) or
   LTX-2.5, path "With start image"; scene 1 gets the start image.
4. **Prompt per scene,** the same except for the role, for example:

   > Realistic live-action cinematic look. The firefighter from the first frame, in full turnout gear and helmet,
   > strides toward the camera down the middle of a dark, hazy street at night, a red fire extinguisher hanging from
   > his right hand. He walks at a natural, confident pace, one step after another, and comes closer with every step.
   > His face stays exactly as in the first frame. He looks straight into the camera with a calm, serious but friendly
   > expression, his mouth closed. A soft, bright light from the front keeps his face and eyes clearly lit; behind him
   > a warm light glows low on the wet asphalt, thin haze drifts through the street and the lights shimmer and ripple
   > in the puddles. The camera at waist height slowly glides backward down the street ahead of him, a little slower
   > than he walks, so the wet street, the lights and the buildings move past on both sides while he still comes
   > closer. His boots splash softly on the wet asphalt.

   Name what should move in the background, or the street stands still. 3 seconds are enough (MiniMax: 73 frames);
   each role uses a little more than one second.
5. **Generate scene 1** at the draft size (MiniMax 1344 × 768) and check it: walk, face, motion. If the take fits,
   "☺ Recompute face" under the takes, with the photo from step 1 (the field usually fills itself). The new take has
   clean eyes and the face of the photo. Put the take into the edit. (Instead of recomputing, "⇧ Final" with the
   same seed also works, but takes several minutes instead of 1 to 2.)
6. **Cut point.** Trim the clip in the edit to its length, about 1.0 s. If the person comes toward the camera fast,
   rather shorter, or they are too close by the last role. Right-click the last frame of the clip → "Still image here
   into the media".
7. **Dress the next role.** Under Generate open the still → "✎ Rework" (FLUX 3, size 1920 × 1088). In the prompt say
   in two sentences what goes and what is new:

   > Edit the image: change only his clothes and what he carries. He no longer wears the firefighter turnout gear and
   > the black firefighter helmet. He now wears a red emergency doctor jacket with yellow and silver reflective stripes,
   > dark trousers and a plain white rescue helmet. He now has a plain red emergency medical case hanging from his right
   > hand; it is the only thing in his hands, and his shoulders are free. Keep everything else exactly unchanged: his
   > face, his body position and stride, his position and size in the frame (framed from the knees up, his head near
   > the top edge, exactly as large as in the image), the camera framing, the light, the street and the background.

   Do not write "Replace A with B": if the description of A itself contains a "with", the old clothes can stay. Do not
   name the old tool at all, not even as gone: a plunger carried over the shoulder stayed in every picture otherwise;
   with "it is the only thing in his hands, and his shoulders are free" it was gone. Do not name anything outside the
   frame (shoes), or the picture zooms out. Of four variants take the one whose size and position match the still and
   whose eyes are clean.
8. **Start image of the next scene.** Drag the chosen image from the media onto "Start image" of scene 2, generate
   scene 2, check it and recompute the face as in step 5. That way the face stays the one of the photo through all
   roles and does not drift further from clip to clip.
9. **Crossfade.** Put clip 2 right after clip 1, transition at the start: dissolve 0.4 s. The outgoing clip keeps
   playing past its end. MiniMax stands almost still for about six frames at the start of a clip while the previous one
   walks on: trim a few frames off the start of clip 2 until the heads lie on top of each other during the crossfade.
   Check frame by frame; if they sit side by side, the eyes double.
10. **Repeat** for the other roles. From the fourth on the person is so close that a tool carried low slides out of the
    bottom of the frame: then have it carried high ("carried over his right shoulder").
11. **Music.** Generate it with Stable Audio 3 a few seconds longer than the video; in the edit move only its start
    until the full entry falls on the first role change and the ending on the end of the video.
12. **Export**, for example YouTube 1080p.

Times on a 16 GB card: start images with FLUX 3 about 45 s each, a MiniMax draft of 3 s about 7 minutes, recomputing
the face about 75 s (a final of 3 s at 1080p takes about 11 minutes).

## Notes

- Others solve the same problem with a face pass of the video model itself: the face is tracked, cut out large,
  computed again at low strength and blended back (for MiniMax H3 the ComfyUI extension "H3-FaceRefine"). The
  tracking box has to sit still on a moving person, or the face "boils".
- Results of MiniMax H3 are subject to its license: without a separate permission from MiniMax they must not be used
  in the EU, the UK, South Korea or the USA, private use included.
- Measured on an RTX 5060 Ti with 16 GB. On the Mac, a face from the photo is recomputed on the Mac
  itself (a Mac mini M1 with 8 GB took almost 14 minutes for 5 seconds in 1080p); redrawing a mouth to its sound needs a
  [rented server](REMOTE_GPU.md#on-the-mac).
