# Character cards: the same person in every scene

*Deutsch: [../de/tutorials/charakterkarten.md](../de/tutorials/charakterkarten.md) · [All tutorials](README.md)*

Today Grandma comes to visit our fairy tale, and she should look the same in every scene. That's what character cards are for: you
make a person once, and from then on one click puts them into any scene.

<p align="center">
  <a href="https://www.youtube.com/watch?v=xSUUx9k5Dz8"><img src="../images/tutorial-cards-video.jpg" width="640" alt="YouTube: Character cards: the same person in every scene"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=xSUUx9k5Dz8"><b>Watch the tutorial on YouTube</b></a> (under 2 minutes, in English), or follow it step by step below.</sub></p>

## What you need

- **A model that understands reference pictures.** We use FLUX 3 Image Klein for the pictures and LTX-2.5 for the clip. [Your graphics
  card and the right models](hardware.md) shows how to load them.
- **A project in the Studio.** [Studio, first steps](first-steps.md) shows how to make one. Ours is "The Storybook", which has [its own
  guide](../ANIMATED_FILM.md).
- **About twenty minutes**, most of it waiting. On an RTX 5060 Ti with 16 GB a picture takes about a minute and the clip six. In the
  video the waiting is shortened.

## 1. The cards of your project

![The section "Character cards" on the right in the Studio with Ben, Lena, Mom and Dad, below it the button "Open character sheets"](../images/tutorial-cards-project.jpg)

1. When nothing is selected, the Studio shows the project on the right, with its **Character cards**. All four of our family have one.
2. **Open character sheets** takes you to where cards are made. That's in **Generate**: the same project, just another room.

## 2. A new card

![A new card: the button "Character", the name Grandma, and human, female, 70 years](../images/tutorial-cards-new.jpg)

1. Click **＋ Character**.
2. Give the card a **name**.
3. Fill in **Being**, **Gender** and **Age**. That matters, because otherwise the model has to guess.

Vehicles, props and whole groups get their cards the same way.

## 3. Describe the person

![The description of Grandma, below it the button "Upload photo"](../images/tutorial-cards-text.jpg)

1. Write down what the person looks like: *silver hair in a bun, round glasses, kind blue eyes with laugh lines, a red knitted
   cardigan over a cream blouse, a long grey skirt, a warm smile.* Name trousers or skirt and the shoes too, with their colors.
   Otherwise they look different in every view.
2. A **photo** works as well, if the person is fine with it. [Which photos work best](../CHARACTER_CARD_PHOTOS.md)

## 4. The main image

![Two suggestions for the main image of Grandma, the left one has a green frame](../images/tutorial-cards-main.jpg)

Click the green button at **Main image**. You get two suggestions. Look at both in large with **⤢**: eyes, hands, glasses. Then click the
one you like, it gets the green frame.

Take your time here. All the other pictures are made from this one, so a mistake in it comes back everywhere.

## 5. All the other views

![The finished sheet: Grandma close up, from the front, at an angle, in profile and from behind](../images/tutorial-cards-sheet.jpg)

Now work your way down: close-up, front, at an angle, profile, back. Every view is made from the main image, so Grandma stays the same
person from every side. **Compose sheet** puts them all on one page.

You don't need every view right away. The main image and the close-up are enough to start with, the others help when someone is seen from
the side or from behind.

## 6. Another coat, the same face

![The form "Variant of Grandma" with "a dark green winter coat", below it the two suggestions with the coat](../images/tutorial-cards-variant.jpg)

It's cold outside. **Variant …** makes a second card from the first one:

1. Write down what is different: *a dark green winter coat*.
2. Click **Create variant** and pick the better of the two pictures again.

The face stays, and so does the old card: now you have Grandma for indoors and Grandma for outdoors.

## 7. A voice

![The voice of the card: "describe", and below it "A warm, gentle old lady, calm and a little raspy"](../images/tutorial-cards-voice.jpg)

Back in the Studio Grandma is already there. Click her card and describe her **voice**, or take one from a recording. From then on she
always speaks with it.

## 8. Into the scene

![Three steps in the scene: the sentence, the click on Grandma's card, and the start image with its two suggestions](../images/tutorial-cards-scene.jpg)

1. Add a new video scene and write what happens: *Grandma stands at the front door with a plate of cookies.*
2. Click her **card**. The scene now knows what she looks like.
3. Click **Generate start image** …
4. … and pick the better one.

Then **Expand prompt**, so the description also says what moves, and the green button at the bottom makes the video.

## 9. The family is growing

![The finished scene in the monitor and at the end of the timeline](../images/tutorial-cards-edit.jpg)

**Put everything into the edit**, and Grandma stands in the door. Only the knock is still missing. We make it in the next tutorial:
[Generate, and how it works with the Studio](generate.md).

## Good to know

- **Several people in one picture?** Click all of their cards. But only the ones you really see: every extra person makes the faces
  smaller.
- **Eyes not quite right?** ☺ below a picture draws the face again.
- **Deleted a card by mistake?** It waits in the **History** for one day, and **Restore card** brings it back.
- **The same person in the next film:** **+ From another project …** brings the card along, with pictures and voice.

## Go on from here

- [Generate, and how it works with the Studio](generate.md): the knock at the door, and cookies for everybody
- [Scenes: add a new scene to your film](scenes.md): how Dad came into the story
- [Character cards](../CHARACTER_CARDS.md): everything in detail, with what went wrong and what helped
- [All tutorials](README.md)
