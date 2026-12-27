# Generate, and how it works with the Studio

*Deutsch: [../de/tutorials/generieren.md](../de/tutorials/generieren.md) · [All tutorials](README.md)*

Grandma knocks at the door, but in our scene nobody hears it, and she looks like a stranger. So today we make three things that belong
together: a sound, a picture and a video that listens to the sound. They all land right in our film, and you never have to look for a file.

<p align="center">
  <a href="https://www.youtube.com/watch?v=umGTBNpHDSI"><img src="../images/tutorial-generate-video.jpg" width="640" alt="YouTube: Generate, and how it works with the Studio"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=umGTBNpHDSI"><b>Watch the tutorial on YouTube</b></a> (2 minutes, in English), or follow it step by step below.</sub></p>

## What you need

- **One model each for pictures, sounds and videos.** We use FLUX 3 Image Klein, Stable Audio Open and LTX-2.5. [Your graphics card and
  the right models](hardware.md) shows how to load them.
- **A project in the Studio**, if the pieces belong to a film. Ours is "The Storybook". [Studio, first steps](first-steps.md) shows how
  to make one.
- **A character card**, if the same person should come back. [Character cards](character-cards.md) shows how to make one.
- **A few minutes.** On an RTX 5060 Ti with 16 GB the knock took 12 seconds, two pictures of Grandma one minute and the video four minutes.

## 1. Ten tiles

![The ten tiles on the page "Generate"](../images/tutorial-generate-tiles.jpg)

Click a tile, and the page shows what belongs to it.

| Tile | What you make with it |
|---|---|
| **Image** | a picture from one sentence, or a change to a picture you have |
| **Video** | a short clip with sound |
| **Audio** | sounds and music |
| **Speech** | spoken sentences, also in your own voice |
| **3D** | an object you can turn around, made from a picture |
| **Character sheets** | people who look the same everywhere: [Character cards](character-cards.md) |
| **Blocking** | your own camera move, planned with simple grey shapes: [guide](../BLOCKING.md) |
| **Green screen** | people from your footage in a new place: [guide](../GREENSCREEN.md) |
| **Restore** | old photos, repaired and in color |
| **Singing** | a song, sung in your voice: [guide](../SINGING.md) |

## 2. "Save to": where your pieces land

![The line "Save to" with the project The Storybook, below it the character cards of the project](../images/tutorial-generate-save.jpg)

1. Scroll down to **Save to** and choose your project. From now on everything you make here lands in its folder.
2. For pictures the project's **character cards** appear below it. One click, and Mom or Dad is in the picture.

NVAI-open remembers your choice. If a piece doesn't belong to any project, choose **History**.

## 3. First the sound

![The page "Audio" with the sentence about the knock, the length, the green button, and the finished sound on the right](../images/tutorial-generate-sound.jpg)

When something in your scene makes a noise, start with the noise. The video follows it later, never the other way round.

1. Click **Audio**.
2. Describe what you want to hear: *three slow, gentle knocks on a heavy wooden door, a short pause between the knocks, knuckles on wood,
   close recording in a quiet room*. Say what touches what, and how it was recorded.
3. Four seconds are plenty for a knock. The video gets just as long.
4. Click **Create sound**.
5. Listen to it with **▶**. If it isn't right, click again: it sounds different every time. The model can't count, so three knocks
   may turn out to be two or five. Ours was clean after a few tries.

For sounds we use Stable Audio Open, for music Stable Audio 3 Medium. You switch under **Model**.

## 4. Then the person, from her card

![Grandma's character card is chosen on the page "Image", her description is in the sentence](../images/tutorial-generate-card-pick.jpg)

A sentence alone always gives you somebody new. The character card shows the model who Grandma is.

1. Click **Image** and scroll down to the characters of your project.
2. Click **Grandma (2)**, the card with her winter coat. Her picture goes along as a reference.
3. **Into the prompt** writes down what she looks like and the style of your film. Add what happens: *A winter morning outside the house,
   medium shot. She knocks on the closed wooden front door on the right: her raised hand is a loose fist, and the knuckles touch the wood.
   On her other hand she carries a white plate piled high with round, plain golden cookies.*
4. Click **+** and make two at once.

![Two pictures of Grandma at the door, one of them in large](../images/tutorial-generate-grandma.jpg)

Look at them in large: Is it her face? Are the eyes and the hand right? Are they the same cookies as in the next scene? What is wrong in this
picture stays wrong in the whole video, so take a new one rather than a bad one.

## 5. The video listens to the sound

![The page "Video" with the start image, the sentence about the movement and the knock under "Given sound"](../images/tutorial-generate-video-step.jpg)

1. Click **Video from it** under the picture. It becomes the start image.
2. Under **Given sound** choose the knock. It stays exactly as it is, and the picture follows it.
3. Write only what moves: *Grandma knocks three times on the wooden front door with her knuckles. Each time her hand swings back a little and
   taps the wood again. Then she lowers her hand, looks at the door and waits with a happy smile.*
4. Click **Create video**.

![Six frames in a row: whenever it knocks, her hand touches the door](../images/tutorial-generate-sync.jpg)

Whenever it knocks, her hand touches the door. If a clip comes a little late, make another one: every try moves differently. The same way works
for footsteps, a doorbell, a drum, or a sentence somebody speaks.

## 6. Four pictures at once

![The page "Image" with the sentence about the cookies, the button for four pictures, and the four results on the right](../images/tutorial-generate-four.jpg)

1. Click **Image** and write one sentence: *a plate of warm cookies on a wooden table*. If the picture belongs to a film, name its style
   first, and what must match the scenes around it. Ours reads: *3D animated fairy tale film, close-up, cozy winter morning light, a snowy
   garden outside the window: a white plate of warm, flat, round, plain golden homemade cookies with a bumpy surface on a wooden table*. Grandma
   came through the snow, so there is snow outside. And they are the same plain cookies as on her plate, without chocolate.
2. Click **+** until it says four images.
3. Click **Create 4 images**, look at them in large with a click, and take the one that makes you hungry.

As **size** we chose the project's format, so the picture fills the whole frame later.

## 7. The tip and the time

![The tip below the model, and the green button with the time](../images/tutorial-generate-tip.jpg)

1. Below every model there is a short **tip**: what it does best and what your sentence should mention.
2. The **button** tells you how long your card needs. After a few runs NVAI-open knows your card, and the time gets more exact.

## 8. The new clip goes into the film

![The new clip is dragged from the media on the left onto the old scene](../images/tutorial-generate-drag.jpg)

Go back to the Studio. Everything is already waiting on the left.

1. Take hold of the new clip …
2. … and drop it on the old scene. It becomes the scene's new take, the old one stays, too.
3. Click **Conform**. The old clip is still in the edit, so the Studio asks once. **Conform (1)** puts the new one in its place, with its sound.

## 9. A picture becomes a scene

![The picture of the cookies is dropped into the box "Start image" of the new scene](../images/tutorial-generate-start.jpg)

1. Right-click an empty spot in the **Picture** row and choose **New video scene here**.
2. Drag the picture of the cookies into the box **Start image**.

Now write what moves: a hand takes a cookie. **Expand prompt** turns that into a full description, and the green button makes the clip.
**Conform** puts it into the edit.

**How much steam?** What steams in the start image also steams in the clip, and every word about it adds more. With *steam rises the whole
time* our cookies smoked like a chimney. *A barely visible wisp of warm air* was enough.

**Whose hand is that?** Dad isn't in the picture yet, so the model makes up a hand, and it may be the hand of a stranger. So we put Dad's own
hand into the start image:

1. In **Generate** click **Rework** under the picture of the cookies and add a picture from Dad's character card as the second reference.
   Write what is new: *Keep the first image exactly as it is. From the right the hand of the man from the second image reaches in, in his
   light grey sweater. It holds the round cookie on the right side of the plate. The others lie where they were.*
2. Under **Extras**, untick **Expand the prompt**. Then the picture stays closer to yours.
3. Count the cookies. If one is missing or there is one too many, make another one. With us, every second picture was right.
4. Drag the new picture into the box **Start image**. It takes the place of the first one.

Now it is Dad's hand from the first moment on, and it stays his when it comes back. What a clip is about belongs into its start image. The model
has to invent everything that only turns up later.

**Two cookies, one clip.** Dad takes a cookie, his hand goes away, comes back and takes another one. Tell it in this order, one short sentence
for each step: *At normal, lively speed the hand picks up this one cookie and carries it straight out of the picture to the right. The plate
now has an empty spot on the right. Then the same hand comes back quickly from the right, empty this time, picks up the cookie at the front
right in the same way and carries it out of the picture as well.* Afterwards count the cookies and look closely at the quick moments.

A hand that picks up something small is hard for a video model. With LTX-2.5 the cookie kept changing its shape between the fingers. MiniMax H3
got it right at the first try, so this clip in our film comes from there. On an RTX 5060 Ti the draft took a good 5 minutes and the final
picture another 2½.

> In the EU, the UK, South Korea and the USA you may only use MiniMax H3 with your own license from MiniMax, even privately. Without one, stay
> with LTX-2.5: make three or four takes and keep the one where the cookie stays a cookie. Before that, click an empty spot in the timeline and
> set **Lead-in after the start image** to **Off** in the project settings, because Dad grabs right away. Afterwards set it back to the default.

**Start and end** takes a second picture for the last moment of the clip, an open door for example. Steam and water stand still then, so we did
without it here.

## 10. The other way round: a picture out of the film

![The menu of a clip with "Still image here into the media"](../images/tutorial-generate-still.jpg)

Right-click a clip and choose **Still image here into the media**. The frame under the pointer becomes a picture of its own. You can use it
as the start image of the next scene, or as the preview picture of your film.

## Generate or Studio?

| You want … | Take |
|---|---|
| one picture, one sound, one voice | **Generate** |
| to try out an idea or compare two models | **Generate** |
| several scenes that belong together | the **Studio** |
| a person who comes back | the **Studio** with [character cards](character-cards.md) |

## Good to know

- **The Studio makes sounds and music, too.** Right-click in the **Sound** or **Music** row and describe what should be heard.
- **Nothing gets lost.** Everything you make is in the **History**, no matter where you saved it.
- **Just one word is wrong?** Change that one word and leave the rest. Then you see what it does.

## Go on from here

That was the tour. Now it's your turn.

- [The assistant and its helpers](assistant.md): from one idea to a little film with a narrator
- [The best settings for each task](../SETTINGS.md)
- [All tutorials](README.md)
