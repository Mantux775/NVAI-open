# Your own voice tells the story

*Deutsch: [../de/tutorials/eigene-stimme.md](../de/tutorials/eigene-stimme.md) · [All tutorials](README.md)*

So far a narrator from the computer told our story. Today you tell it yourself: you read a short text aloud once, and after that every
sentence of your film sounds like you. Even the ones you never said.

<p align="center">
  <a href="https://www.youtube.com/watch?v=QudjrfA-5as"><img src="../images/tutorial-your-voice-video.jpg" width="640" alt="YouTube: Your own voice tells the story"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=QudjrfA-5as"><b>Watch the tutorial on YouTube</b></a> (2 minutes, in English), or follow it step by step below.</sub></p>

## What you need

- **A microphone.** The one in a headset or a laptop is enough. A quiet room matters more than an expensive microphone.
- **The voice model Qwen3-TTS** (free, 10 languages including English and German). [Your graphics card and the right models](hardware.md) shows
  how to load it.
- **Two minutes.** On an RTX 5060 Ti the first sentence took between 7 and 23 seconds, because the voice has to load first. The other five took 13 seconds together.

**One request before you start:** only use voices of people who said yes. That goes for your own family too.

## 1. "Record it yourself"

![The first sentence is selected on the lane "Voice", on the right "record it yourself" is chosen under "Voice"](../images/tutorial-your-voice-choose.jpg)

1. In the Studio, click the first sentence on the lane **Voice** (1).
2. Choose **record it yourself** (2) under **Voice** on the right.

## 2. Read the text aloud

![The recorder: language, microphone, the text to read and the button "Start recording"](../images/tutorial-your-voice-record.jpg)

1. Under **I speak** choose the language you will speak, next to it your **microphone**. The browser asks once whether NVAI-open may use it.
2. Read the text (1) once quietly. Don't like it? **Another text** gives you a new one.
3. Click **Start recording** (2), wait for 3, 2, 1, and read it to the end. Then click **Done**.

Talk the way you always do, as if you told a friend about your day. If you read like a news anchor, the whole film will sound like one.

NVAI-open listens along and tells you if something isn't right: too quiet, too loud, noise in the background, or text left out.

## 3. Give your voice a name

![The finished recording with a player, a name and the button "Use it"](../images/tutorial-your-voice-name.jpg)

Listen to it once, type a name (1) and click **Use it** (2). From now on you find it under **My voices**: in every project, on the Generate page
and in the assistant. There you can rename or delete it too.

## 4. Your accent may stay

![The choice "Accent or dialect" is set to "keep it"](../images/tutorial-your-voice-accent.jpg)

Under **Accent or dialect** you decide how you sound later:

- **keep it:** you, with everything that belongs to you. That's what we use in all these tutorials.
- **remove it:** your voice, but spoken like somebody who grew up with the language. This needs the model Chatterbox, and it sounds a little
  less like you, because an accent is part of a voice.

It works best when you record in the language of your film.

## 5. Generate, first one, then all

![Five sentences are selected on the lane "Voice", on the right the button "Generate all"](../images/tutorial-your-voice-all.jpg)

1. Click **Generate** for the first sentence. A double-click on the new take plays it. Not quite right? Generate it again, every run sounds a
   little different.
2. Select the other sentences: click them one after the other while holding **Ctrl** (1). Then click **Generate all** (2).

In our film the other sentences are set to **same as scene …**, and below that to the first sentence. That's how the assistant creates them, so they
follow by themselves. If yours are set differently, choose your voice under **My voices** for each of them.

## 6. Change a word

You write *"But one evening"* and later prefer *"But one winter evening"*? Just type it and click **Generate**. No microphone, no second try, and
nobody hears that the sentence is new.

## 7. Into the film

![The timeline after "Conform": the new sentences lie on the track "Voice"](../images/tutorial-your-voice-conform.jpg)

Click **Conform** at the top. The new sentences take the place of the old ones on the track **Voice** (1), at the same spot. If a sentence got
longer, look whether it still fits under its picture.

## Good to know

- **Everything stays on your computer.** Your recording is a file in your own data folder. Nothing is uploaded.
- **Recording works only on the computer NVAI-open runs on.** Browsers don't open the microphone for other computers in the network. A finished
  file from your phone goes in with **from a recording**.
- **You already have a recording with exact words?** With **from a recording** you can type what is said in it, then the way of speaking comes
  along too.
- **In the video** NVAI-open itself reads the text into the microphone, with the voice of our narrator. The real recording belongs to a real person,
  so it stays at home.

## Go on from here

- Let your characters speak: Grandma gets her own voice, and her lips follow
- [The assistant: a film from a few sentences](assistant.md), there you can choose your voice right away
- [All tutorials](README.md)
