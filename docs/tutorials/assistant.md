# The assistant and its helpers: from one idea to a little film

*Deutsch: [../de/tutorials/assistent.md](../de/tutorials/assistent.md) · [All tutorials](README.md)*

You have an idea, but no plan? Then let the assistant make the plan. You tell it one sentence, it suggests the scenes, the voice and the
music, and you only decide. After that we meet the helpers that wait for you all over the Studio.

<p align="center">
  <a href="https://www.youtube.com/watch?v=34enk1_kNP0"><img src="../images/tutorial-assistant-video.jpg" width="640" alt="YouTube: The assistant and its helpers"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=34enk1_kNP0"><b>Watch the tutorial on YouTube</b></a> (under 2 minutes, in English), or follow it step by step below.</sub></p>

## What you need

- **One model for pictures, one for videos, one for voices and one for music.** We use FLUX 3 Image Klein, LTX-2.5, Qwen3-TTS and Stable
  Audio 3. [Your graphics card and the right models](hardware.md) shows how to load them. Something missing? The assistant tells you, and
  loads it if you like.
- **About ten minutes for the deciding, and a longer coffee break.** On an RTX 5060 Ti with 16 GB our film of three scenes took two
  minutes for the start images and about 17 minutes for the clips. In the video the waiting is shortened.

## 1. Choose a way

![The assistant with its nine ways, "With a narrator" is chosen](../images/tutorial-assistant-ways.jpg)

1. Click **Assistant** in the Studio.
2. Choose what kind of film it should be. There are nine ways: a short story, a music video, a product with its real print, one long shot
   and more. We take **With a narrator**.

## 2. Your idea

![The step "Idea": one sentence, twelve looks and five moods](../images/tutorial-assistant-idea.jpg)

1. Write your idea in your own words, in any language: *A butterfly made of light leaves its book and flies to the moon.*
2. Pick a **look**. It is the same for all scenes, so everything fits together.
3. Pick a **mood**. It sets the light, and later the music.

In the next step you choose whether somebody plays in your film. Our butterfly manages without people.

## 3. The scenes

![The button "Suggest the scenes", below it three finished scenes, each with a picture and a sentence for the narrator](../images/tutorial-assistant-scenes.jpg)

1. Click **Suggest the scenes**. A language model on your own computer thinks something up. That takes two to ten seconds.
2. Read it and change what you like. We gave the narrator a nicer first sentence. It is still your story.

You don't like it at all? **Suggest again**, or write everything yourself.

## 4. The voice and the music

![The step "Sound": "My voices", a finished sample and the suggestions for the music](../images/tutorial-assistant-sound.jpg)

1. Choose who tells the story. You can take a ready voice, describe one, or use your own: **Record it yourself** saves it under **My
   voices**.
2. **Hear a sample** speaks the first sentence, before anything else is made. The first time takes about half a minute.
3. The music already fits the mood you picked. Click another one if you like.

## 5. How long will it take?

![The step "Models": a list with the time for pictures, voice, music and videos, and the total](../images/tutorial-assistant-models.jpg)

The assistant picks the best models for your card. The **total** (1) tells you how long your card will work, so you can plan your coffee.

Below that you choose how the clips are made. **Finished right away** looks best. With **Fast drafts, then finalize** you first see
small versions, and only the good ones are finished.

## 6. Two pictures for every scene

![Three rows with two pictures each, the chosen ones have a green frame, below them "Generate the videos"](../images/tutorial-assistant-pictures.jpg)

Click **Set up the project and make the start images**. After about two minutes there are two pictures for every scene.

1. Click the better one, it gets the green frame. Don't like either? **New** makes two more.
2. Then **Generate the videos**.

Look closely here. What is wrong in the start image stays wrong in the film.

## 7. Time for that coffee

![The list of jobs with three videos, next to it the card "What happens next"](../images/tutorial-assistant-jobs.jpg)

First the assistant writes for every scene what moves in it, because a picture without motion stays a still picture. Then voice, music and
clips are made, one after the other. The list at the bottom right shows how far they are, and the card next to it tells you what comes
afterwards.

Everything is a normal project now: change scenes, move them, make them again, just as in [Studio, first steps](first-steps.md). When the
clips are ready, the green button puts them into the edit.

## The helpers

They are there in every project, with or without the assistant.

### Expand prompt

![A few words, and next to them the long description that became of them](../images/tutorial-assistant-expand.jpg)

You add a scene of your own and only have a few words? **Expand prompt** (1) makes a good description of them. Read it once and change what
you don't want.

### Compare

![The same scene twice: in take A the butterfly sits on the book, in take B it flies above it](../images/tutorial-assistant-compare.jpg)

A scene has two versions? Click **Compare** above the takes. They lie on top of each other and run at the same time.

- The keys **1** and **2** switch between them.
- **Space** plays and stops.
- **Choose this take** decides.

### The mark on a take

![A take with a small warning sign, below it the reason: the picture barely moves](../images/tutorial-assistant-check.jpg)

Every new clip is measured. If there is something to look at, the take gets a small mark (1), and the reason stands below it (2): a face is
too small, the picture barely moves, or it freezes for a moment. It is a hint and not a verdict, you decide.

### Extend picture

![The picture in a larger frame, the hatched area around it is painted new; on the right the result](../images/tutorial-assistant-extend.jpg)

Is a picture too tight? **Extend picture** paints what is missing around it. Drag your picture to where it should sit, then click the
green button (1). On our card this takes about two minutes.

### An AI agent that works with you

![The section "AI agents (MCP)" under Models with the address and the lines to copy](../images/tutorial-assistant-agents.jpg)

If you like, an AI agent such as Claude Code works in your Studio with you: it writes scenes, starts jobs and looks at the results. You
find the lines to copy under **Models**, **AI agents (MCP)**. How it goes from there is described in [NVAI-open for AI
agents](../CLAUDE_CODE.md).

## Good to know

- **Close the assistant whenever you like.** It keeps your answers and goes on where you stopped.
- **The times get better.** At first they are estimates. After your first film the assistant uses the times of your own card.
- **Short sentences sound better.** One sentence for the narrator per scene is enough.

## Go on from here

- [Character cards](character-cards.md): people who look the same in every scene
- [The timeline](timeline.md): cut, shorten, dissolve, add a title
- [The Studio](../STUDIO.md): the whole manual
- [All tutorials](README.md)
