# When a clip goes wrong

*Deutsch: [../de/tutorials/clip-retten.md](../de/tutorials/clip-retten.md) · [All tutorials](README.md)*

Not every clip is good at the first try. Mine aren't either. This page shows where I look first, and which small step helps when.

<p align="center">
  <a href="https://www.youtube.com/watch?v=smOeazFuHh8"><img src="../images/tutorial-clip-goes-wrong-video.jpg" width="640" alt="YouTube: When a clip goes wrong"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=smOeazFuHh8"><b>Watch the tutorial on YouTube</b></a> (1½ minutes, in English), or follow it step by step below.</sub></p>

## What you need

- A project with a scene or two, for example from [The Studio, first steps](first-steps.md).
- A character card for whoever is in the picture, so that the face stays the same: [Character cards](character-cards.md).
- LTX-2.5 for the clips and FLUX 3 Image Klein for start images and faces.

## 1. Look at the start image first

![The start image fills the window, and Lena sits at the table twice](../images/tutorial-clip-goes-wrong-eyes.jpg)

Click the start image on the right. It opens as large as your window. Look at the eyes and the hands, and count: are there as many people as
there should be? In ours Lena sits at the table twice.

And don't stop at the eyes. Look at the whole head: one parting, two ears, the hair the way it is on the card.

**What is wrong here stays wrong in the whole clip.** The video model carries the picture on, it doesn't repair it. So don't compute a clip
from a picture like this one.

## 2. Go closer

![The new text, two new suggestions, one of them chosen](../images/tutorial-clip-goes-wrong-closer.jpg)

1. Write what should be large in the picture: *Medium close-up: Lena sits at the kitchen table and holds a big cup of hot cocoa in both hands.*
2. Click **Generate start image**. Two suggestions come back, here after about two minutes.
3. Click the better one.

A face needs room. Few people, large in the picture, that works best. If you like to measure: in a 1080p film the eyes should be about 70 pixels
apart or more.

## 3. The clip does whatever it likes? Write what moves

![The text of the scene, now with everything that moves](../images/tutorial-clip-goes-wrong-text.jpg)

Our first text was *Lena sits at the table.* That leaves everything else to the model: she lifts the cup, puts it down and lifts it again, and the curtain hangs still.

Write what moves, one thing after the other:

| | For example |
|---|---|
| what she does | *blows on the hot cocoa, takes a small sip and looks up with a happy smile* |
| what moves around her | *the white curtain sways in the wind, steam curls up from the cup, snowflakes drift past the window* |
| what the camera does | *the camera holds still* |
| what you hear | *a crackling stove, a soft sip* |

You don't feel like writing? **Expand prompt** makes a whole description out of a few words.

## 4. Try again, then compare

![Two takes of the scene and the button "Compare"](../images/tutorial-clip-goes-wrong-compare.jpg)

1. **Generate again** makes another take. The first one stays, nothing gets lost.
2. **Compare** puts both on top of each other. With **1** and **2** you switch between them, at the very same moment.
3. **Choose this take** takes the better one.

A clip of five seconds took just under seven minutes on an RTX 5060 Ti with 16 GB, in the best quality.

## 5. Only the face is wrong

![The same moment twice: before, and after the face was drawn again](../images/tutorial-clip-goes-wrong-face.jpg)

Sometimes a clip is lovely, the movement, the light, everything, and only the face is soft. Then you don't need a new clip.

1. Click the scene and open **Recompute face** on the right.
2. If the scene has a character card, the right face is already there. Otherwise drag a photo of the person into the box.
3. Click **☺ Recompute face**. After a good two minutes there is a new take in which only the face is new.

From version 1.12.4 on it can take four minutes when the camera comes closer, because the face is then drawn at several places. And when the clip
blinks, it still blinks afterwards.

By the way, small faces like this one often come out clearer right away in the best quality (**Options → DFR**).

This is for clips in which nobody speaks, because the mouth doesn't move afterwards. When somebody speaks, choose **With sound**.

## 6. One bad second? Cut it off

![The end of the last clip is pulled to the left](../images/tutorial-clip-goes-wrong-cut.jpg)

Often a clip is good for four seconds, and then something odd happens. Take its edge in the timeline and pull it in. Nothing is deleted, you can
pull it out again at any time.

## 7. If something really doesn't work

![The window "Report a problem" with a finished report](../images/tutorial-clip-goes-wrong-report.jpg)

1. Click **Report a problem** at the top right and write a sentence about what happened.
2. Click **Create report**. You see everything in it before anybody else does. Your name, your folders, addresses and access keys are taken out, and
   your texts and pictures are not in it.
3. **Download report** saves the file, **Report on GitHub** opens a new ticket. Drag the file into it, and we can have a look.

## Which step helps when

| What you see | What helps |
|---|---|
| Eyes, hands or the head are wrong in the start image | a new start image, closer |
| Nobody moves | a longer text: what moves, one thing after the other |
| The camera moves although it should stand still | *the camera holds still*, and the same picture as start and end image |
| Something is there that nobody ordered | leave its name out of the text. The model reads the word, not the "no" in front of it |
| There are suddenly two cups | say how many there are: *exactly one cup* |
| Only the face gets soft | **Recompute face** |
| Only the end is bad | cut it off |
| Everything is right, and it still isn't good | **Generate again**, every try turns out different |

## Go on from here

A bad take is not a mistake, it's a draft.

- [Character cards](character-cards.md): so that everybody keeps their face
- [The timeline](timeline.md): cut, dissolve, sound
- [All tutorials](README.md)
