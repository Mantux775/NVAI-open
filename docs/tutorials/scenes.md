# Scenes: add a new scene to your film

*Deutsch: [../de/tutorials/szenen.md](../de/tutorials/szenen.md) · [All tutorials](README.md)*

Our little fairy tale ends with everybody asleep on the sofa. Only one is missing: Dad. In this tutorial he gets a scene
of his own. He comes in with a blanket and gently tucks his daughter in.

![Dad comes in with a blue blanket, lays it around his daughter and leans his head against the mother's](../images/tutorial-scenes-result.jpg)

<p align="center">
  <a href="https://www.youtube.com/watch?v=FlT0-Pr_qVE"><img src="../images/tutorial-scenes-video.jpg" width="640" alt="The tutorial as a video on YouTube: Dad tucks his daughter in, the mother and the two children are asleep on the sofa"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=FlT0-Pr_qVE"><b>Watch the tutorial on YouTube</b></a> (2 minutes, in English), or follow it step by step below.</sub></p>

You need a few clicks and one or two sentences. An RTX 5060 Ti with 16 GB computes for about twelve minutes, everything on
your own computer.

## What you need

- **NVAI-open 1.10.1** or later. New here? [The quick tour](tour.md) shows you around first.
- **A film in the Studio** with at least one scene. None yet? [From photos to an animated film](../ANIMATED_FILM.md) shows
  how this one was made.
- **The models** FLUX 3 Image Klein for the start image, LTX-2.5 for the clips, Qwen3-TTS for the voice and Stable Audio 3
  for the music. Click the memory display at the top, then **Set up …**: the assistant loads the versions that fit your card.
- **A microphone**, if you want to tell the story yourself.

## 1. Everyone has a card

Everyone in the film has a character card: face, clothes, front, side and back. That is why they look the same in every
scene. Ours has four. Dad is one of them, he just had no scene yet.

![The four character cards of the project, next to them Dad's card with name, gender and age](../images/tutorial-scenes-cards.jpg)

Somebody new joins your film? Click **Open character sheets →** and then **＋ Character**. More about it in
[Character cards](../CHARACTER_CARDS.md).

## 2. Add the scene

1. Right-click the lane **Picture**, right behind the last scene.
2. Choose **New video scene here**.

![Right-click behind the last scene, the menu shows "New video scene here"](../images/tutorial-scenes-new.jpg)

The new scene starts exactly where the last one ends. Its settings are on the right.

## 3. Say what happens

1. Write it in your own words, in any language:
   > Dad brings a blanket and gently tucks his daughter in. Mom, Ben and Lena are asleep on the sofa, the closed
   > storybook on Mom's lap.
2. Scroll down to **Character cards** and click everybody who is in the picture.
3. Click **Expand prompt**. Your sentences become a full description in English.

![The sentence, Dad's card in the scene and the expanded text](../images/tutorial-scenes-text.jpg)

Read the text and change what you like. In ours, "a folded blanket" became "a soft blue blanket".

**Two sentences work better than one:** first what happens, then who is where. With the first sentence alone, the model put
the family into a bed.

## 4. Make the start image

1. Tick **Same place as in Scene 4**. The new picture then takes over the room, the light and the people from the last frame
   of the scene before.
2. Click **Generate start image**. You get two suggestions after about a minute and a half.
3. Click the one you like better.

![The tick "Same place as in Scene 4" and the two suggestions](../images/tutorial-scenes-start.jpg)

**Now look closely.** Click ⛶ to see the picture large, and check faces, eyes and hands: the clip can only be as good as
this picture.

![The start image and three enlarged parts: the faces, Dad's eyes, his hands with the blanket](../images/tutorial-scenes-check.jpg)

Something is wrong? Click **Generate start image** again. A new picture takes a minute and a half, a new clip a lot longer.

## 5. First a draft, then the finished clip

1. Open **Options** and click **Draft first**.
2. Click **Generate**. The draft already shows the real movement, it is only softer.
3. You like it? Click **⇧ Final**. The same clip becomes sharp, in full HD.

![Left the option "Draft first" and the button "Generate", right the finished draft with the button "⇧ Final"](../images/tutorial-scenes-draft.jpg)

![The same moment as a draft and as the finished clip: hair, knitwear and blanket become sharp](../images/tutorial-scenes-sharp.jpg)

The movement is not what you had in mind? Change the text and click **Generate again**. A draft costs you a minute and a
half, not five.

## 6. Let him walk in

Dad is there from the very first picture of his scene, but not in the scene before. Put one straight after the other, and
he pops up out of nowhere. A short scene in between solves that: it starts with the last picture without him and ends with
the first picture with him.

**First the two pictures.** The one without him is already in the media: the tick **Same place as in Scene 4** put it there.
And this is how you get the one with him:

1. Click **Into the edit** below Dad's scene, then click his clip in the edit at the bottom.
2. Jump to its first picture with the arrow keys **↑** and **↓**. They go from cut to cut.
3. Right-click the picture and choose **Still image here into the media**.
4. Press **Del**. The clip leaves the edit for now and comes back in step 8, in the right place.

![Right-click Dad's first picture, the menu shows "Still image here into the media"](../images/tutorial-scenes-still.jpg)

**Then the scene in between.** Drag Dad's scene three seconds to the right.

1. Right-click the beginning of the gap and choose **New video scene here**. The new scene fills the gap by itself.
2. Choose **Start and end**.
3. Drag the picture without Dad from the media to **Start image**.
4. Drag the picture with him to **End image**.

![The gap with the menu "New video scene here", below it the new scene, on the right "Start and end" with both pictures](../images/tutorial-scenes-walkin.jpg)

Now write what happens, click **Expand prompt** and then **Generate**:

> Dad comes in quietly from the right with a blue blanket and lays it over his daughter. Mom, Ben and Lena keep sleeping.

This clip comes out finished, there is no draft here. Three seconds are enough: when we tried four, everybody stood still at
the end.

**Good to know for every film:** nobody should pop up out of nowhere. Let people walk in, or show the next scene from another
side.

## 7. Tell the story yourself

Right-click the lane **Voice** where Dad comes in, choose **New scene here** and write the sentence:

> And when everyone was asleep, Dad came in very quietly and tucked them all in.

1. Under **Voice**, choose **record it yourself**. Set your language and your microphone.
2. Click **Start recording**, read the short text aloud and click **Done**.
3. Have a quick listen and click **Use it**.

![Three steps: choose "record it yourself", read the text aloud, use the recording](../images/tutorial-scenes-voice.jpg)

Now click **Generate**, and your sentence is spoken in your voice. For the next sentence, choose **same as scene …**; you do
not have to record again.

- **Speak the way you want it to sound.** A lively recording gives a lively storyteller, a tired one a tired storyteller.
- **Your accent stays**, unless you choose something else under **Accent or dialect**.
- **The recording stays in your project folder.** Record only yourself, or people who agreed to it.

No microphone at hand? Choose **describe** and say in one sentence how the storyteller should sound.

## 8. Into the edit, and done

1. Your film is longer now, and the music has to keep up: drag the right end of the music scene to the end of the last scene
   and click **Generate again**.
2. Click **Conform ↓**. A window shows what goes into the edit: the two clips, your sentence and the longer music. Confirm it.
3. Click **Export**.

![The finished edit with six scenes, the buttons "Conform" and "Export" at the top](../images/tutorial-scenes-edit.jpg)

The music gets quieter by itself while somebody speaks. The finished film is in the project folder and in the **History**.

**Softer joints:** click a clip in the edit, open **Transition** and tick **Transition from the previous clip**. We took 0.2
seconds before Dad's entrance and 0.4 seconds after it.

## How long it took

Measured on an RTX 5060 Ti with 16 GB:

| Step | Time |
|---|---|
| Two start images | 1:37 min |
| Draft of Dad's scene | 1:39 min |
| Finished clip, 5 seconds in 1920 × 1088 | 4:34 min |
| Dad's entrance, 3 seconds in 1920 × 1088 | 2:58 min |
| The sentence, with loading the model | 24 s |
| The longer music | 9 s |
| Export of the film, 22 seconds long | 30 s |
| **Together** | **about 12 min** |

On another card, look at the buttons: they show how long a step takes on yours.

## If something does not look right

| What you see | What helps |
|---|---|
| The room looks different | Tick **Same place as in Scene …** before you generate the start image. |
| Somebody pops up out of nowhere | Let them walk in with a short scene of their own, see step 6. |
| Somebody is missing in the start image | Name everybody in the first two sentences and click their cards. What follows after "Then …" only happens in the clip. |
| Eyes or hands are not right | Generate the start image again. A clip does not repair them. |
| Too much happens at once | One calm action per scene, and "The camera stays still." |

## Go on from here

- [From photos to an animated film](../ANIMATED_FILM.md): how the whole fairy tale was made
- [Character cards](../CHARACTER_CARDS.md): people, animals and things that stay the same
- [The Studio](../STUDIO.md): everything it can do
- [All tutorials](README.md)
