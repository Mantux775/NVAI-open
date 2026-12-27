# Change things in a finished clip

*Deutsch: [../de/tutorials/tauschen.md](../de/tutorials/tauschen.md) · [All tutorials](README.md)*

Dad is dancing, and everything about this clip is right, except for his plain gray sweater. Making it again would give us a different dance. So
we keep this one and swap nothing but the sweater. After that, Grandma dances exactly the same dance.

<p align="center">
  <a href="https://www.youtube.com/watch?v=lQwyp9UBOI0"><img src="../images/tutorial-swap-video.jpg" width="640" alt="YouTube: Change things in a finished clip"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=lQwyp9UBOI0"><b>Watch the tutorial on YouTube</b></a> (under 2 minutes, in English), or follow it step by step below.</sub></p>

## What you need

- **NVAI-open 1.12.4 or newer.** Older versions refuse a normal Studio scene of 5 seconds in 1080p.
- **LTX-2.5 and FLUX 3 Image Klein.** Swapping needs two small extra files of LTX-2.5 (2.7 GB). If they are missing, download LTX-2.5 again under
  **Models**: it only fetches what isn't there yet.
- **A finished video scene** of up to 5 seconds.
- **A little patience:** eight to nine minutes per swap on an RTX 5060 Ti, for 5 seconds in 1080p.

## 1. Open "Swap in the video"

![The scene on the right with the open section "Swap in the video": the three ways, the sentence, the button](../images/tutorial-swap-section.jpg)

Click the scene and open the section **Swap in the video** on the right. There are three ways (1):

- **Change the look:** clothes, objects, colors. The movement stays.
- **Change the pose:** the same person does something else. The movement is new.
- **Take over the movement:** somebody else does the same movement.

Your clip stays as it is in all three. The result is a new take next to it.

## 2. A new sweater

1. Choose **Change the look**.
2. Write one sentence in English (2) about what is new. Ours was: *the man wears a red knitted Christmas sweater with a big white reindeer on the
   chest*.
3. Click **⇄ Change the look** (3).

Describe the new thing as exactly as you can: material, color, pattern, and where it sits. Everything you don't mention stays, so you don't have
to describe the room or the person.

## 3. What happens now

![The first picture of the clip before and after: the same pose, the same room, a new sweater](../images/tutorial-swap-first.jpg)

First FLUX 3 changes the first picture of your clip. Then NVAI-open looks at what is new in it, here the sweater, the arms and the hands. LTX-2.5
makes only this part again and follows the old clip frame by frame: every step, every arm. Everything around it stays your real clip: the room, the
lights, his smile. The sound stays the same, too.

Look at that first picture early. It lies in the media as soon as it is ready. If the sweater is wrong there, it will be wrong in the clip, and you
can stop the job and try another sentence.

## 4. Compare the two

![The same moment in both clips: gray sweater and red sweater](../images/tutorial-swap-compare.jpg)

Click **Compare** above the takes and switch between them with the keys 1 and 2. Both show the same moment.

You don't have to look for mistakes in the room, because it is the real one. Look at the new part instead: does the sweater move with him, are the
hands clean, does the collar sit well on the neck?

## 5. Let him wave

Choose **Change the pose** and write what he does instead. We wrote *he raises his right hand and waves, looking at the camera with big bright green
eyes*. The person, the room and the light stay, the movement starts from the new pose. This takes about five minutes.

This way draws the whole clip anew, the face too. So say where the person looks, and name what makes them recognizable. In our first tries we left
Dad's eyes out of the sentence, and his green eyes came out almost black.

## 6. Grandma dances, too

![Grandma's picture in the field "Person (photo)", below it the button "Take over the movement"](../images/tutorial-swap-person.jpg)

1. Copy the scene with **Ctrl+C**, move the playhead behind it and press **Ctrl+V**. Now there are two scenes, and Dad keeps his dance.
2. In the new scene choose **Take over the movement**.
3. Drag a picture of the person from the media into the field **Person (photo)** (1).
4. Click **⇄ Take over the movement** (2).

The picture also decides where she dances, because the place, the light and the colors come from it. Ours shows Grandma in the living room, about as
large as Dad in the clip. How she stands in it doesn't matter: NVAI-open first puts her into the pose Dad starts with.
We made it on the page **Generate** with FLUX 3 from two pictures: the room with Dad and [Grandma's card](character-cards.md).

## Good to know

- **Short clips stay closest to the original.** Up to 5 seconds work in 1080p. If yours is longer, cut it first.
- **Calm movements look best.** Hands that already blur in your clip blur in the new one, too.
- **One person in the picture works best.** NVAI-open follows the movement of one.
- **Does the whole picture change,** for example from day to night? Then the whole clip is made again, and small things in the room may differ.
- **One thing at a time.** A new sweater and a new hat in one sentence can work, but you see faster what went wrong with one.
- **The face changed a little** after a new pose or with another person? [Recompute face](clip-goes-wrong.md) with the person's card puts it right.
  Take a picture in which they hold their head straight, otherwise the new face sits a little crooked.
- **Into the film:** click **Conform**, and the chosen take replaces the old one in the edit.
- **It works outside the Studio, too:** on the page **Generate**, the button **⇄ Swap in the video** is below every finished video.

## Go on from here

- [When a clip goes wrong](clip-goes-wrong.md)
- [Lettering that stays readable](lettering.md)
- [Swap in the video: all details and measured times](../VIDEO_SWAP.md)
