# From photos to an animated film

*Deutsch: [de/TRICKFILM.md](de/TRICKFILM.md)*

One photo per person is enough: NVAI-open turns people into 3D animated characters that you still recognize and lets
them act in a small film with a narrator and music. Everything is computed on your own computer, so the photos stay
there.

The example is "The Storybook", 14 seconds long: a mother reads to her two children, and the old book begins to glow.
**Production time: 1 hour 10 minutes** on an RTX 5060 Ti with 16 GB, from the first photo to the finished film
([step by step](#production-time)).

![Three photos, the three characters made from them and four pictures of the film](images/animated-film-chain.jpg)

<p align="center"><img src="images/animated-film.gif" width="480" alt="The film: the mother reads, the book glows, a castle of light, all three asleep"></p>
<p align="center"><sub>The film as a GIF, without sound. <a href="videos/animated-film.mp4">MP4 with narrator and music</a>.</sub></p>

The three photos were made with NVAI-open as well: this family does not exist. Use only photos of people who agreed to
it; for children, their parents decide.

**The way in one line:** style → one card per person → scenes → start images → narrator and music → draft → final film.

## What you need

NVAI-open 1.10.0 or later and four models, about 64 GB together:

| Model | Its job here | Download |
|---|---|---|
| FLUX 3 Image Klein | turns the photos into characters and makes the start images | 17.8 GB (INT8) |
| LTX-2.5 | makes the clips from the start images, with sound | 26.5 GB (W4A8) |
| Qwen3-TTS 1.7B | the narrator | 9.1 GB |
| Stable Audio 3 Medium | the music | 10.4 GB |

These are the versions for an RTX 30 or 40 with 16 GB of graphics memory; NVAI-open picks the right ones for your card
by itself. FLUX 3 and LTX-2.5 need a free Hugging Face account that has accepted their licenses:
[five minutes, once](HUGGINGFACE.md).

**How long it takes**

| Step | RTX 5060 Ti, 16 GB (measured) | RTX 3080 Laptop, 16 GB (estimated) |
|---|---|---|
| One character: description, two main images, two close-ups | 1:15 min | about 1:30 min |
| Two start images for a scene | 2 to 3:15 min | 2 to 4 min |
| Draft of a clip | about 1:25 min | about 2 min |
| "⇧ Final" in 1080p from the draft | about 4 min | 5 to 6 min |
| One sentence of the narrator / 14 s of music | 3 to 9 s / 8 s | 5 to 15 s |
| **The whole example** (3 characters, 4 scenes), computing only | about 40 min | about 50 min |

"Estimated" means calculated from the measured times and the speed of the card. The first job after a start takes about
a minute longer, because the model has to be loaded first. You have a laptop like that? Read the
[tips for it](#a-laptop-with-16-gb-of-graphics-memory-and-32-gb-of-ram) before you start.

<a name="production-time"></a>
**Production time of the example** (RTX 5060 Ti, measured with 1.9.16; since 1.10.0 a final clip takes about 4 instead of
5:15 minutes)

| What | Computing time |
|---|---|
| 3 characters: description, two main images, close-ups and views from behind each | 5 min |
| 4 scenes, two start images each to choose from | 10:30 min |
| 4 sentences of the narrator and the music | 1 min |
| 4 drafts | 6:30 min |
| 4 final clips in 1080p | 21 min |
| Export | 0:30 min |
| **Computing time in all** | **45 min** |
| Made again: start images for two scenes and one final clip | 10 min |
| Writing, looking and choosing while the card was waiting | 15 min |
| **From the first photo to the finished film** | **1 h 10 min** |

The writing and choosing was done here by an AI agent following this guide; a person takes longer. Half of the computing
time goes into the final clips, and nobody has to watch those being made.

## Step 1: set up the models

Click the memory display at the top ("1.2 / 16 GB") and then **Set up …**. The assistant checks your computer and
suggests what fits. For this film four ticks are enough: **Video with sound**, **Start images for videos**, **Music**
and **Narrator voice**. Then click **Download and set up**; the downloads run in the background.

![Setup assistant with four ticks](images/animated-film-setup.jpg)

## Step 2: a project with a style

1. Open the **Studio**, click **+ ▾** and **New project**. If NVAI-open offers to guide you, answer "No, thanks": this
   guide goes through the steps by hand.
2. Give the project a name in the panel on the right and open **Look** there.
3. Click a style. The example uses **3D fairy tale**; **3D animated film** is the all-rounder.

![Project panel with the style tiles, "3D fairy tale" is chosen](images/animated-film-style.jpg)

From now on every character, every start image and every clip gets this style. Do not write it into your prompts.

## Step 3: one card per person

In the same panel, click **Open character sheets →** under **Character cards**. For each person:

1. Click **＋ Character** and enter the name.
2. Choose **Gender** and enter the **Age in years**. Both go into every prompt; without them the model guesses, and in
   animated styles a father easily becomes a boy.
3. Click **Upload photo …**. Good is a sharp photo from the front with even light, both eyes visible, only this one
   person in it.
4. Click **Describe from the photo**. A few seconds later the description is there. Read it: what the photo does not
   show, mostly trousers and shoes, is made up to match. Correct it if you like; the clothes then stay the same in the
   whole film.

![Character card with the photo and the description](images/animated-film-card.jpg)

## Step 4: the person becomes a character

1. At **Main image**, click **Generate (2)**. You get two suggestions. Double-click one to see it large, click it to
   choose it. Take the one in which you recognize the person at once; if there is none, click **Generate again (2)**.
2. At **Close-up**, click **Generate (2)** as well. The main image and the close-up carry the face into the film.
3. The other views are only needed when a scene shows the person that way. The example needs **Back view** for one scene.

![Main image with two suggestions, the first is chosen, and the close-up](images/animated-film-views.jpg)

Do this for everybody before you go on, then compare the main images: heads and eyes should have about the same size.

A character needs other clothes for one scene, such as pajamas? **Variant …** on its card makes a second card with the
same face; the first one stays as it is ([how it works](CHARACTER_CARDS.md#a-new-card-from-an-existing-one)).

## Step 5: write the scenes

Back in the **Studio**, for each scene:

1. Click **+ Scene** and write in one or two sentences what happens, in any language.
2. Below the prompt, click the **cards** of everybody who is seen. Face, hair and clothes come from there. For a shot
   from behind, choose the view **Back view** and switch the others off.
3. Click **Expand prompt**. A few seconds later your idea stands there in English and in the right order. Read it,
   correct it and take out what you do not want.
4. Open **Advanced settings** and set **Duration (s)** to **3.5**.

You can also write the whole text yourself. This is the second scene of the example:

> Close-up of a boy on the left and a girl on the right, sitting cheek to cheek on a big beige sofa with a large open
> storybook across their laps, its glowing pages are visible at the bottom edge of the picture. They look down at the
> pages with curious eyes and their lips closed. Golden light from the book shines on their faces from below. Behind
> them, out of focus, are the backrest of the sofa, a small lamp with warm light and a tall window with stars. Two small
> glowing golden butterflies hover at the left and right edge of the picture. **Then** their eyes grow wide, they smile
> in amazement and the butterflies fly upwards. **The camera** stays still. **Sound:** soft magical chimes and the light
> flutter of tiny wings, no speech.

The order matters, because the same text makes the start image and the clip:

| Part | What belongs there | Used for |
|---|---|---|
| the beginning | what is seen from the first moment: shot size, who is where, place, light | start image and clip |
| "Then …" | what happens only later | clip |
| "The camera …" | how the camera moves | clip |
| "Sound: …, no speech." | what is heard; "no speech" because the narrator speaks | clip |

![A scene with its prompt and the chosen cards](images/animated-film-scene.jpg)

What helped in the example:

- Say for everybody where they are: "in the middle", "on the left side of the picture".
- Describe the place with the same words in every scene.
- Large heads and at most three people. Show wide shots from behind.
- One calm action per scene, hands that rest on something.
- If the camera moves, say what it will show: "The camera rises slowly and shows the dark wooden ceiling above the
  castle." Otherwise the model makes something up.

## Step 6: start images

Click **Generate start image**. Two variants come out and the better one is chosen; click the other one if you prefer
it. This picture decides what the clip looks like, so take your time: faces, hands, clothes, who sits where. If
something is wrong, change the prompt and generate again. That takes three minutes, a final clip takes longer.

![Two start images to choose from](images/animated-film-start.jpg)

## Step 7: narrator and music

The timeline has a lane for each below the pictures.

1. Right-click the lane **Voice** below the first scene and choose **New scene here**. Type the sentence and describe the
   voice once: "A warm, calm storyteller, a woman of about fifty, gentle and clear, as if reading a bedtime story."
   Click **Generate** and listen. The same description sounds different every time, so repeat it until you like the
   voice. Or tell the story yourself: under **Voice** choose **record it yourself**, read the suggested text into the
   microphone and accept it; all sentences are then spoken in your voice. It stays under **My voices** for your next film.
2. Add one sentence per scene the same way. Under **Voice** choose **same as scene …** and the first sentence. 3.5 seconds
   carry about ten words.
3. Right-click the lane **Music** and choose **New scene here**; it gets as long as the film. One sentence is enough:
   "Gentle orchestral fairy-tale music with celesta, harp and soft strings, warm and magical, a quiet ending. BPM: 72."

![A sentence of the narrator and its voice](images/animated-film-voice.jpg)

## Step 8: the whole film as a draft

1. Click an empty spot in the timeline. In the project panel on the right, set **Quality of the video scenes** to
   **Draft**. Every clip then computes only its first stage, in a third of the time: motion, camera and sound are already
   those of the finished film, only the picture is still soft.
2. Click the green button at the top. It always knows the next step: first **Generate … scenes**, which makes all clips
   and everything that is still missing, then **Put everything into the edit**.
3. Press the space bar and watch the film. Does the action fit, does everybody look where they should, does it sound
   right? If a scene does not work, click it, change the prompt and click **Generate again**; the others stay as they are.
   Do not judge faces and fine detail yet, they only become sharp in the next step.

![The green button after the draft: "Finalize 4 drafts"](images/animated-film-draft.jpg)

## Step 9: final pictures and export

1. If the draft is right, click the green button again: **Finalize … drafts**. Every clip continues from its draft: the
   same motion, the same camera, the same sound, now sharp in 1080p. It takes the place of its draft in the edit. Watch
   every clip once more, above all the faces.
2. A clip has a flaw? Click the scene, adjust the prompt and click **Generate again**. Then click **Keep take …** at the
   better one and **Put into the edit** at the top.
3. The green button now says **Export · YouTube 1080p**. Half a minute later the film is ready as an MP4, with the
   subtitles as an SRT file next to it. The volume is evened out, and the music gets quieter while the narrator speaks.

![The finished film in the edit](images/animated-film-edit.jpg)

**The next film with the same characters:** **+ ▾** → **Export project** → **With media**, then **Import project …** with
the same file. The copy has all cards with their pictures; delete its scenes and write new ones.

**A longer film:** first write the story as a list of pictures, one sentence per scene and as few places as possible. On
a laptop like the one below, a scene of 3.5 seconds takes about 10 minutes from the start image to the final clip, a
minute of film about three hours. Most of that is waiting; the final clips can run overnight.

## A laptop with 16 GB of graphics memory and 32 GB of RAM

These tips are for a computer like an RTX 3080 Laptop GPU with 16 GB and 32 GB of RAM. The setup assistant already
picks the right versions there: INT8 for FLUX 3 and W4A8 for LTX-2.5. The NVFP4 versions are for the RTX 50.

- **Power and cooling:** plug in the power supply, choose "Best performance" in the Windows power settings and put the
  laptop on a hard, flat surface. The same laptop card runs at very different speeds depending on both.
- **Free memory first:** close games, browser tabs with videos and other large programs. In 1080p, LTX-2.5 needed about
  34 GB of RAM on a test computer with 64 GB. With 32 GB, Windows moves a part to the page file, which works but takes
  time; how much has not been measured yet. Leave the page file on "automatic", on an SSD with 50 GB of free space.
- **Scenes of up to 18 seconds:** with a start image, the Studio computes 1.4 seconds of lead-in on top, and in 1080p 16 GB
  of graphics memory hold 20 seconds in one go (NVIDIA from RTX 30, 8 GB hold 10). Two short shots tell more than one long one
  anyway.
- **Draft first, final overnight:** four final clips take about 20 to 25 minutes. Windows stays awake while NVAI-open
  computes; leave the lid open.
- **If a final clip crawls or stops with a memory error:** close other programs that use the graphics card, shorten the
  scene or set the quality to **Faster** instead of **Best**: 1080p without the extra detail pass, in about two thirds of
  the time.

## When something does not look right

| What you see | What helps |
|---|---|
| The character does not look like the person | Generate again first, then try another photo. Write what makes the face special into the description: freckles, dimples, round glasses. |
| The main image still looks like a photo | Take the other suggestion or generate again. |
| The characters do not match each other | Generate the main image of the odd one again until head and eyes fit the others. |
| Clothes change between scenes | Describe them in the card from head to shoes, not in the scene. |
| Something is in the start image too early | Move it into a sentence that starts with "Then …". |
| Something important is covered | Say where it is: "floats above their heads, completely visible". |
| Something appears that nobody ordered when the camera moves | Say what the camera will show, or let it stay still. |
| A face on the back of the head | Choose only the view "Back view" for this scene. |
| Small faces look smeared | Closer shot or fewer people, or show them from behind. |
| Hands smear | Slower, calmer action; hands that hold or touch something. |
| The clip talks by itself | End the "Sound: …" sentence with "no speech". |

For a private film you need nothing else. If you publish or sell it, look at the licenses of the models first: they are
listed under "Models" and in [MODELS.md](MODELS.md).

More about [character cards](CHARACTER_CARDS.md), the [Studio](STUDIO.md) and the
[best settings per task](SETTINGS.md).
