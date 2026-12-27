# Music and sounds for your film

*Deutsch: [../de/tutorials/musik-und-klang.md](../de/tutorials/musik-und-klang.md) · [All tutorials](README.md)*

A film without sound is like cookies without sugar. Today our storybook gets its own film music, exactly as long as the film, and a small magical
shimmer for the moment when the pages begin to glow. Your computer composes both.

<p align="center">
  <a href="https://www.youtube.com/watch?v=-zWQE0z76NQ"><img src="../images/tutorial-music-video.jpg" width="640" alt="YouTube: Music and sounds for your film"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=-zWQE0z76NQ"><b>Watch the tutorial on YouTube</b></a> (2 minutes, in English), or follow it step by step below.</sub></p>

## What you need

- **Two models:** Stable Audio 3 Medium for the music (10.4 GB) and Stable Audio Open for the sounds (5.4 GB). Both are free, and
  [Your graphics card and the right models](hardware.md) shows how to load them.
- **A few seconds.** On an RTX 5060 Ti the music took 5 to 7 seconds and the shimmer 8 seconds.
- **A project with a film in it.** You don't have one yet? [Studio, first steps](first-steps.md) or [the assistant](assistant.md) get you there.

## 1. As long as the film

![The music scene on the lane "Music" reaches to the end of the film, on the right is the text field](../images/tutorial-music-length.jpg)

1. Click the scene on the lane **Music**. There is none yet? Right-click the lane and choose **New scene here**.
2. Drag its right edge to the end of the film (1).

The music is composed for exactly this length, with a beginning and a real ending. You never have to cut it off in the middle.

## 2. Say what you want to hear

Write one sentence into the text field (2). Four things belong in it:

| What | In our film |
|---|---|
| The style | *Fairy-tale film music* |
| The instruments | *with celesta, harp and soft strings* |
| The mood | *quiet and magical at first, then warm and cheerful, with a cozy ending* |
| The tempo | *BPM: 84.* |

BPM means beats per minute: around 70 is calm, around 100 is cheerful, from 120 on people start tapping their feet.

English works best. If only a few words come to mind, type them and click **Expand prompt**, and NVAI-open writes the sentence for you.

## 3. Let it write three

![Three new versions of the music in the list of takes, the second one is chosen](../images/tutorial-music-takes.jpg)

1. Click **Generate**. Then click it again, twice. The sentence stays the same, the music is new every time.
2. Double-click a take to hear it. The arrow keys → and ← jump to the next and the previous one.
3. The one you like best? **Choose this take**.

Take your time here, because the music carries the whole film. We took the second one: it begins so quietly that you can hear the first sentence.

## 4. A sound at the right second

![A right-click on the lane "Sound", right below the glowing book, opens the menu with "New scene here"](../images/tutorial-music-sound.jpg)

1. Right-click the lane **Sound**, right below the picture where you want to hear something (1), and choose **New scene here** (2).
2. Describe what it **sounds like**. Our sentence was: *"A soft magical shimmer of tiny glass bells, bright and gentle, slowly rising, close and clean
   recording."*
3. Click **Generate** and listen to it with a double-click.

"Magic" alone doesn't help the model, because magic has no sound. Tiny glass bells do. Sounds differ a lot from one run to the next, so try a few.

A new sound is four seconds long. For rain or a crackling fire simply drag its edge further, up to 47 seconds.

## 5. Into the edit

![After "Conform" the music lies on track A2 and the shimmer on a track of its own](../images/tutorial-music-conform.jpg)

Click **Conform** at the top. The new music replaces the old one (1), and the shimmer gets a track of its own, **Sounds** (2).

In version 1.12.3 the music may stop where the old one ended. Then drag the right edge of its clip to the end of the film. From 1.12.4 on this happens by
itself.

## 6. Not too loud

![The slider "Volume" of the shimmer stands at minus 6 dB](../images/tutorial-music-volume.jpg)

- **The narrator always comes first.** In the finished film, the music gets quieter by itself whenever somebody speaks, and afterwards it comes back.
  You find the switch in the project settings under **Sound in the export**. The preview in the Studio doesn't do that yet, so don't be
  surprised if the music seems too loud there.
- **Every clip has its own volume.** Click the clip in the edit and move the slider **Volume**. We made our shimmer 6 dB quieter.
- **The videos bring their own sounds**, like the knock on the door. They belong to the clip and stay where they are. If one of them bothers you,
  click the clip and turn it down, or tick **Muted**.

## Good to know

- **Nobody sings.** This model makes music without voices. If you want a song in your own voice, look at **Singing** on the Generate page.
- **Whose music is it?** Yours to use, also for money, as long as you earn less than one million US dollars a year (Stability AI Community
  License). According to Stability AI the music model learned from licensed recordings only.
- **Without a film** the same thing works on the page **Generate** under **Audio**.
- **Sound that has to match a movement**, like a knock or a clap, is better made the other way round: first the sound, then the video that
  follows it. [Generate](generate.md) shows how.

## Go on from here

- [Your own voice tells the story](your-voice.md): the third part of the sound
- [The timeline: from clips to a film](timeline.md): move, cut and mute
- [Share your film](share.md)
- [All tutorials](README.md)
