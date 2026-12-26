# Share your film

*Deutsch: [../de/tutorials/teilen.md](../de/tutorials/teilen.md) · [All tutorials](README.md)*

The film is finished, but so far only your computer knows it. Let's bring it to the people it was made for: as a video for YouTube, as an
upright version for phones, and with the spoken lines as subtitles for everybody who watches without sound.

<p align="center">
  <a href="https://www.youtube.com/watch?v=QYdmJrYLmRo"><img src="../images/tutorial-share-video.jpg" width="640" alt="YouTube: Share your film"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=QYdmJrYLmRo"><b>Watch the tutorial on YouTube</b></a> (1½ minutes, in English), or follow it step by step below.</sub></p>

## What you need

- **A finished edit.** The clips have to lie in the lower half of the timeline. [The timeline](timeline.md) shows how they get there.
- **A few minutes.** Our film is 37 seconds long. On an RTX 5060 Ti the YouTube version took about 26 seconds, the
  one for phones about a minute.

## 1. Export

![The list with the formats, next to it the button "Export" and the green one in the step bar](../images/tutorial-share-export.jpg)

1. Choose what the film is for. **YouTube 1080p** is already set, and for most films that is right.
2. Click **Export**. A bar shows how far it is, and you can keep working in the meantime.

The sound is set to the loudness YouTube plays at, so your film is neither quieter nor louder than the others.

| You want to … | Take |
|---|---|
| upload it to YouTube, or watch it on a TV | **YouTube 1080p** |
| send a small file | **AV1 1080p** |
| keep it for good, or work on it somewhere else | **Lossless master** or **ProRes 4444** |

## 2. The film and its subtitles

![The finished export: the link to the film and the link "Subtitles (SRT)"](../images/tutorial-share-done.jpg)

1. **Done – view** opens the film. The file also lies in the project folder.
2. **Subtitles (SRT)** is a small text file with every spoken line and its time. YouTube takes it as it is: open the video in YouTube
   Studio, then **Subtitles**, **Upload file**, **With timing**.

## 3. Versions for phones

![The window "For social media" with the platforms, the choice for the vertical frame and the tick for the subtitles](../images/tutorial-share-social.jpg)

Click **Social …** at the top.

1. Tick the places where the film should go. Platforms with the same format share one file.
2. Our film is wide, a phone is tall. **Whole picture, blurred background** keeps everything: the film sits in the middle, and above and
   below it lies a soft enlargement of the same picture. **Fill from the middle** cuts off a lot on both sides, so take it only if what
   matters is in the middle.
3. **Show the spoken lines as subtitles** puts them into the picture. Many people watch without sound.

## 4. A few words to go with it

![The text field with the suggested text and the sentence we added](../images/tutorial-share-text.jpg)

1. **Suggest** writes a first line, one or two sentences and a few hashtags. That happens on your own computer. The first time it
   takes about 20 seconds, after that a few.
2. Read it, and change it until it sounds like you. We added a question at the end, because people like to answer those.

## 5. Create the package

![The finished package with the version for phones, the text and the button "Approve"](../images/tutorial-share-package.jpg)

Click **Create package**. NVAI-open makes the versions and puts them into the project folder together with the text. Our three platforms
all want 1080 × 1920, so there is one file for all of them.

1. Click the version and watch it once from beginning to end. Is every subtitle easy to read?
2. **Approve** is a note for yourself: this one is ready. **Nothing is posted by itself.** You upload the files, with your own account.

## 6. A film that really stands upright

![The menu with "Version in another format", and the crop of a start image in the new project](../images/tutorial-share-format.jpg)

The blurred background is quick and never cuts anything off. But on a phone the film is small that way. If you want it to fill the whole
screen, make a version of its own:

1. **+** → **Version in another format** → **Portrait 9:16**. A second project appears, with the same characters, lines and lengths. The
   first one stays as it is.
2. For every scene NVAI-open cuts a new start image out of the old one, **faces first**. If a scene has an end image, it comes along. Click
   through the scenes and look at every crop. With the slider below it you can move it, then click **Cut here**.
3. Do you like them all? Then generate the scenes. They are computed anew, so plan as much time as for the first version.

## 7. The same scene, twice

![Two scenes on the phone, each once as the wide film on a blurred background and once as an upright crop](../images/tutorial-share-phone.jpg)

Which way is better depends on the scene. Grandma stands alone in the door, so the crop is wonderful: she fills the whole phone. The two
children sit side by side, and the crop cuts the girl in half. There the blurred background is the better choice. You can also decide
scene by scene: move the crop onto the boy, and give the girl a scene of her own.

## Before you upload

- **Say that it was made with AI.** The licenses of FLUX 3 and LTX-2.5 want it, so a short line in the description belongs to every film.
  If a film looks real, YouTube also asks for it in the details of the video; a clearly animated one like ours is
  [exempt there](https://support.google.com/youtube/answer/14328491).
- **Is somebody in it whom you know?** Ask them first. That goes for faces and for voices.
- **Do you earn money with it?** Then have a look at the license of each model. It stands on the page **Models**, and
  [the guide to the models](../MODELS.md) explains it.

## Go on from here

- [Let the assistant make a film for phones from the start](assistant.md): choose **Portrait** there, and nothing has to be cut
- [Compute the upright version on a rented card](remote-gpu.md)
- [All tutorials](README.md)
