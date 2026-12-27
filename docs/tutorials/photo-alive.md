# An old photo comes to life

*Deutsch: [../de/tutorials/foto-lebendig.md](../de/tutorials/foto-lebendig.md) · [All tutorials](README.md)*

In [Old photos](old-photos.md) we repaired the photo that Grandma had found in a drawer, and it already has a place in our film. Today it
moves: the lace curtain sways, and young Grandma looks up from her cookies and smiles at you.

<p align="center">
  <a href="https://www.youtube.com/watch?v=6DK2TCygtzU"><img src="../images/tutorial-photo-alive-video.jpg" width="640" alt="YouTube: An old photo comes to life"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=6DK2TCygtzU"><b>Watch the tutorial on YouTube</b></a> (under 2 minutes, in English), or follow it step by step below.</sub></p>

## What you need

- **The photo as a file.** Repaired and colored it works best, but any good photo will do.
- **Two models:** FLUX 3 Image Klein adds what is missing at the sides, LTX-2.5 makes the clip, together with its sound.
  [Your graphics card and the right models](hardware.md) shows how to load them.
- **A few minutes.** On an RTX 5060 Ti with 16 GB, widening the photo took just over a minute and the five-second clip about five minutes.

**One request before you start:** only use photos of people who are fine with it, or ask the family first. What the person does in the
clip never happened, the model makes it up. If you show the clip to others, tell them so.

The woman in this tutorial doesn't exist. We made the photo ourselves and aged it.

## 1. The photo becomes the start image

![The photo is dragged from the media on the left to the start image of the new scene on the right](../images/tutorial-photo-alive-drag.jpg)

1. In the Studio, right-click the lane **Picture** just behind your last scene and choose **New video scene here**.
2. Drag the photo (1) from the media onto the start image (2) on the right.

The clip begins with exactly this picture, so take the best version you have.

**Does your photo have a white paper edge?** Cut it off first, for example with the Photos app in Windows, and load the new file with the
button **⭱** above the media. Otherwise the whole picture is painted anew in the next step, her face too.

## 2. Fill the frame

![The dialog "Extend the image": the photo in the middle, hatched areas left and right](../images/tutorial-photo-alive-extend.jpg)

An old photo is narrower than a film. Click **Extend picture** below the start image. The hatched areas (1) are what will be added. The photo
already touches the top and the bottom, so you can leave everything as it is. Click **Extend picture** (2).

Your photo itself isn't changed. Take a look at the two seams afterwards, large. If a shelf doesn't continue properly, simply run it again.

## 3. Write what moves

![The text of the scene, and above it the way "Loop"](../images/tutorial-photo-alive-text.jpg)

Not much. The less happens, the more it still looks like the old photo. This is our text (1), ready to copy:

```text
The young woman in the light blue dress stands in the old kitchen and smiles warmly into the camera the whole time, holding the plate of cookies in both hands. She breathes calmly, blinks gently and tilts her head a little. The lace curtain at the window sways softly in the breeze, and behind the glass the green leaves move in the sunlight. The camera holds completely still. Sound: birds chirp outside, an old clock ticks softly in the kitchen.
```

What we learned while trying:

- **Let something around her move.** For us it was the curtain. The blurred leaves outside stayed still although they are in the text: whatever is
  small or out of focus often doesn't move.
- **Say how she looks the whole time.** With *"her smile grows a little warmer"* she first became serious. With *"smiles warmly into the camera
  the whole time"* she kept her smile.
- **"The camera holds completely still."** That's what makes it a photo.
- **Write down what you want to hear.** The birds and the clock come with the picture, in the same run.

## 4. Choose "Loop"

This is the trick for the face. A video model doesn't know your grandma. It only has this one picture, and the further it moves away from
it, the more it has to guess. With **Loop** (2) the clip ends with the same picture it began with, so it never gets far.

![Three times the same woman: in the photo, in the clip with "Loop", and in the clip without it, where she looks like somebody else](../images/tutorial-photo-alive-loop.jpg)

On the left the photo, in the middle the clip with **Loop**, on the right the same text without it. After a few seconds the camera has crept
closer, and a different woman looks at us.

## 5. Generate, and look at her closely

Click **Generate** (3). While you wait, the curtain gets its breeze.

Then the most important step: **Is it still her?** Look at the eyes, the mouth and the hands, large, at the beginning, in the middle and at the
end. If you have two versions, **Compare** puts them on top of each other.

## 6. The picture starts to breathe

![The timeline: the still photo, and right behind it the clip with a soft dissolve](../images/tutorial-photo-alive-dissolve.jpg)

1. Click **Into the edit**. The clip now lies right behind the still photo.
2. Click the clip (1) and press **Ctrl + D**. That gives you a dissolve of half a second.

It is loveliest when nobody notices the cut. For that, the still photo has to be exactly as large at its end as it is in the clip. Ours comes
closer slowly, as in [Old photos, step 6](old-photos.md#6-let-it-come-a-little-closer), up to 112 percent. To find your number, put the line on
the last picture of the photo, then on the first one of the clip, back and forth, until she no longer jumps.

## Good to know

- **Start with one person who is large in the picture.** The smaller a face is, the less the model knows about it.
- **She turns her head and an ear appears that nobody ever photographed?** That part is invented. With small movements there is less of it.
- **Your original stays as it is.** The wide photo and the clip are new files next to it.

## Go on from here

- [Old photos: repair them, color them, put them in your film](old-photos.md)
- [Share your film](share.md): upright versions, subtitles, a text for your post
- [All tutorials](README.md)
