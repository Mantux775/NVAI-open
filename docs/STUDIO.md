# Studio: whole videos from scenes

*Deutsch: [de/STUDIO.md](de/STUDIO.md)*

The Studio is the first tab when NVAI-open starts and fills the whole window. At the top you compose: scenes with a
prompt on lanes for picture, voice, music and sound, and markers that say what goes where. At the bottom you edit the
real clips. When the edit is done, the Studio exports with your graphics card's video encoder. It aims at high-quality
1080p: video scenes are generated in the best quality, every AI video is also kept losslessly, and only the export
compresses. Claude Code can do all of it too, and NVAI-open for Mac has the Studio as well ([On the Mac](#on-the-mac)).

**New here?** The tutorial [First steps in the Studio](tutorials/first-steps.md) shows the whole window in a little over two minutes.

![The Studio: the step bar with the next step and the scene cards on top, media on the left, the monitor in the middle, the selected scene on the right, the composition and the edit below](images/studio.jpg)

## The two timelines

**Composition** (top): every scene is a prompt, a model and a length on one of four lanes.

| Lane | What it makes |
|---|---|
| Picture | Video clips with sound (LTX-2.5) or still images (any image model) |
| Voice | Spoken lines with a voice you describe (Qwen3-TTS) or take from a recording (Chatterbox), see [Narrator voice](#narrator-voice) |
| Music | Instrumental music up to 5 minutes (Stable Audio 3) |
| Sound | Sound effects and ambience (Stable Audio Open) |

**Edit** (bottom): the clips of the finished video on the tracks V1, V2 (above V1) … and A1, A2 …. Every clip has an
in and an out point, a speed, a volume and optionally a transition at its start.

**Conform** puts the chosen takes into the edit. A clip stays linked to its scene: generate the scene again, conform,
and the clip gets the new material while your cut stays.

## The assistant

New to the Studio? **✨ Assistant** next to "Conform" guides you through a whole video in seven short steps, and the
Studio asks once when it starts and for every new project ("Don't show again" switches that off; the button stays).

![The assistant's first step: nine paths, from a music video to an animation](images/studio-wizard.jpg)

1. **Path:** a music video for your song, one continuous shot, a product with its real print, a short story in
   scenes, a long video from a scenario, with a narrator, a character speaks, a face from a photo, or animation.
   **A music video for your song** loads your song, measures tempo and bars, lays the scenes on its grid and makes the
   singing shots lip-synced to the real vocals: [MUSIC_VIDEO.md](MUSIC_VIDEO.md).
2. **Idea:** one or two sentences, the place, one of the twelve [styles](#styles-one-look-for-characters-and-film)
   with a preview picture, a mood (it sets the light and the music) and the format (YouTube or Shorts).
3. **Characters:** as many as play a part, each looks the same in every scene.
   - **+ New character:** describe it and pick one of four drafts, optionally with your own sketch or picture as the
     template. While the drafts are made you can already describe the next one.
   - **+ Card …:** a finished character, vehicle or prop from any of your projects, with its pictures, LoRAs and voice.
   - **+ Character from LoRA …:** one you trained; name, strength and trigger word come from the LoRA.
   - **Without characters** for places, things and nature: the start images come straight from your scenes, and a narrator
     off screen reads the lines. With "a face from a photo" you load a portrait instead and say which role the person
     plays.
4. **Scenes:** how many (three suggestions with the film length and the computing time, or a number of your own up
   to 20), what happens in each shot, the framing, 4 to 6 seconds, and a line. A name in the text puts that character
   into the picture; the buttons under the text change who is seen. Next to the line you choose who speaks it: one of the
   characters or a narrator off screen. **✨ Suggest the scenes** (since 1.12.1) writes a first version for you: the
   language model on your computer turns the idea into framing, action and line for every scene, in the language of your
   idea and within a few seconds. Read it and change what you like; "Suggest again" brings another course of the story,
   and your own text from before comes back with one click.
5. **Sound:** the language of the lines and a voice for everyone who speaks: a ready one, one in your own words, your own
   voice through the microphone, a recording (a file or something from the history) or the voice of a card. "▶ Hear a
   sample" speaks the first line before anything else is computed, and the sample you choose sets the voice. For the music 22 suggestions
   (the mood picks one) and a prompt field to change it or write your own.
6. **Models:** the best models for your graphics card are preselected, with the expected time from the
   [hardware catalog](MODELS.md#your-hardware); you can pick another one for each task. If a model is missing, the
   assistant asks whether to download it. Below you choose how the videos are made, each way with its time on your card:
   - **Finished right away,** in the best quality.
   - **Fast drafts, then finalize:** every scene computes only its first stage. What you like becomes the finished clip
     with "⇧ Final", with the same motion and sound, only sharp. Drafts and finals together take about a tenth to a third
     longer than the direct way; it pays as soon as you would redo a scene or two.
   - **Faster,** with less detail.

   MiniMax H3 is offered too once you have confirmed its license under Models; it makes its own sound, but the lips do not
   follow spoken lines, which stay on the "Voice" track.
7. **Go:** the assistant sets up a normal Studio project, makes two start images per scene to choose from, and then
   the videos. A small card says what comes next (check the takes, Conform, Export).

![Step 3: three characters taken from the cards of a finished project](images/studio-wizard-characters.jpg)

<table><tr>
<td><img src="images/studio-wizard-models.jpg" alt="Step 6: the best models for this graphics card and three ways to make the videos, each with its time"></td>
<td><img src="images/studio-wizard-board.jpg" alt="Step 7: two start images per scene, the chosen ones are marked"></td>
</tr></table>

The characters come from the [animated film](ANIMATED_FILM.md). The start images of step 7 are from another run: Somi, the
rabbit from the [short film](SHORT_FILM.md), on the decks, in the "Ink" style and the "Cool" mood, three scenes and one
line.

The assistant writes the prompts from fixed English building blocks and your words. Your descriptions are translated
into English first, because the image and video models understand English best; spoken lines stay as you wrote them.
Every speaker keeps one voice: the chosen sample or the first line sets it, all further lines take it over.

Before the videos, the assistant looks at the start image you chose for each scene and writes out what moves in it (since
1.12.1, with LTX-2.5): with only a few words, a small subject often just sat there. The text is in the scene afterwards, so
you can read and change it. In your own scenes, "Expand prompt" writes the movement out as well.

![The same start image, the same seed and the same moment: with a few words the butterfly stays on the book, with the movement written out it takes off](images/assistant-motion.jpg)

With **a product with its real print**, step 3 asks for a photo of the product instead of a character: a packshot on
a plain background, or a photo in which you drag a rectangle around all the print. The start images are made with it
as the reference. After every finished clip the Studio puts the real print back on by itself (see "🏷 Restore print"
below), and the clip with the print becomes the chosen take. Then check the bar above the video: green means found,
orange unsure, red not found; on red, drag a rough search box around the product at the take and run it again. Keep
the product large, the label towards the camera and the movement calm.

With **a long video from a scenario**, you write the whole story and the length, up to five minutes. The local
language model splits it into shots of 3 to 5 seconds: each one is either a cut with its own start image or a
continuation of the shot before, whose last frames carry over. After at most four continuations comes a cut with a new
start image, so faces and colours do not drift away. You can change every shot before anything is rendered. Every
finished clip stays in the project; after a crash or a restart, "Generate" renders only what is missing, and a clip
that was cut off continues after its last saved stage (see "Interrupted jobs" below). After each continuation the
Studio measures the seam and marks the scene when the picture jumps visibly where the carried frames end: render it
again or keep it. The export puts the spoken lines next to the film as subtitles (SRT). A right-click on a lane of
the composition offers "Scenario here …": the assistant starts on this path and puts the shots into the open project
from that point, keeping its name, format and quality.

With **a face from a photo**, every start image is made from the portrait, and every clip ends in its start image
again so that the face holds through the whole clip. A moving background (water, smoke) then stays rather still. The
photo stays on your computer.

## The step bar

Above the workspace a bar shows where the project stands: Idea, Scenes, Start images, Videos, Edit, Export, each with a
short count such as "3 of 4". The green button next to it takes the next step and says how long it takes on your
hardware, for example "Generate start images for scenes 1 and 2 ≈ 5:00" or "Put everything into the edit · 2 clips".
Below it, a row of scene cards shows the state of each scene: start image missing, waiting for scene 3, running with
the time left, choose a take, done, or **outdated**: a chained scene whose source got a new take still begins with the
old ending, and its properties offer "Render again" or "Keep as is". Right-click or × removes a card (Ctrl+Z brings it
back), dragging reorders the scenes of a lane. The fold button (⌄) behind "Export" folds the whole bar away; the card row
starts folded.

While jobs run, the job list at the bottom right of every tab shows what runs, what waits and what is done, with the
time left; "Show" jumps to the result.

**Full screen (since 1.9.5):** "⛶ Full screen" next to "Takes (n)" in the scene, or a double-click on a take, shows the
takes large, playing in a loop with sound; ← and → page through them, Enter chooses the one on screen, Esc closes. A
single click on a take still chooses it. A click on the start image in the properties shows it large the same way,
together with the variants "Generate start image" made; Enter makes the one on screen the start image. In the list
under "Choose or upload …", a double-click or ⛶ in the corner of a picture shows it large, ← → page through the list.
Takes, variants and the list show each picture whole in the project's format, upright in a portrait project. While a
large view is open, the keys only act there: Esc no longer deselects the scene, ← → leave the playhead alone.

**Compare (since 1.9.15):** "⇄ Compare" next to the takes puts them on top of each other. The number keys switch between
them at the same spot and the same moment, Space plays, ← → go frame by frame, Z goes through fit, 100 % and 200 %, a
click enlarges the spot, Enter takes the version on screen. The same window opens for several results under Generate, in
the History (across jobs too, with "⇄ Mark") and for clips you select in the edit ("⇄ Compare" on the right or in the
right-click menu).

## Step by step

1. **New project:** "+" next to the project list at the top left, then "New project". It starts at 1920 × 1080 and
   24 fps. Name, format and the quality of the video scenes are in the properties on the right; a click into empty
   space shows them.
2. **Add scenes:** double-click a lane and write the prompt in the properties. Drag a scene to move it, drag its right
   edge to change its length. A new scene starts like one from the assistant (since 0.5.30, Mac 0.5.11): with the best
   downloaded model of its lane (LTX-2.5 for video, Qwen3-TTS for voices, Stable Audio 3 for music, Stable Audio Open
   for sound effects), a video scene 5 s long, in a gap only up to the next scene, music as long as the film, sound
   effects 4 s. "Expand prompt" turns your idea, in any language, into the English text of the scene: first what is seen, then "Then …" for what happens later, the
   camera and the sound; the chosen character cards are called "the boy" or "the mother" in it, their looks come from the
   cards (since 1.9.16). Notes under the properties name what often goes wrong: a clip too long for the graphics memory
   of the card, a character without a start image, a prompt not in English, a voice line under a video that makes
   its own sound. A video scene can begin with a **start image** (since 0.5.27, Mac 0.5.6): drag an image
   from the media list onto the field in the properties, or pick one with "Choose or upload …" (since 1.9.4 also
   from other folders, by a search or as an upload into the project folder). A picture in another format than the project
   gets cropped for the clip; [extend it](#extend-a-picture) instead. Switching the scene to "Text only", a loop
   or a connection keeps it: back on "Start image" it is there again (since 1.9.15).
   "Generate start image" makes two from the prompt as the assistant does (with the characters of the scene, without
   black bars); the better one becomes the start image, the other stays one click away. It shows the beginning of the
   clip: what happens only later goes into a sentence that starts with "Then …", which the picture leaves out (since
   1.9.16), like the sentences about the camera and the sound. That keeps a character or a
   place the same across shots. If the story goes on in the same room, tick **Same place as in Scene …** (since 1.10.1):
   the start image is then made from the last frame of the scene before, with the same room, camera and light, and only
   people who are not in it yet are added from their cards ([tutorial with pictures](tutorials/scenes.md)). So that somebody new
   does not pop up at the cut, let them [walk in with a short scene of their own](tutorials/scenes.md#6-let-him-walk-in). Everything the clip is about belongs whole inside the start image: an object cut
   off by the frame edge gets invented by the video model as it moves into view. Camera sentences of the video prompt ("the camera is mounted on a steel arm …") stay
   out of the picture since 1.9.5, because FLUX drew the mount. For a shot that shows only part of a vehicle (a wheel,
   the hood, the window, the footwell), a card with the whole vehicle was pasted in as a miniature, and without the card
   the vehicle came out wrong (width, glass, driving side): cut such start images from an approved picture or edit one
   with it as a reference instead. Describe the seat side as seen in the picture ("the driver in the right half of the
   windscreen as seen from the camera" for a left-hand drive car coming toward the camera). Since 1.9.5 the scene
   hints warn when a scene with a vehicle card and no start image is a close shot of a vehicle part. The start image of a scene
   follows its chosen take, and the photo for "Recompute face" comes from the first person card of the scene (since
   1.9.5). A chain comes first: then the clip begins with the end of the scene
   before. An image dropped onto the scene itself still becomes a take. The path and "Advanced settings" below it
   offer what the chosen model can do, as under Generate: **reference images** (FLUX 3, Qwen-Image-Edit, Krea 2 as a
   style template, Wan VACE), an **end image** or a loop and a **layout video** with LTX-2.5 or (since 1.8.5) MiniMax H3
   Reference, where it is `<Video 1>` in the prompt, a sound description with
   Kandinsky 6. Since 0.5.41 also the quality, 48 fps and slow motion of an LTX-2.5 scene, its LoRAs and its seed.
   Since 1.19.0 you can switch NVAI-open's own compute kernels (Triton) off there for a comparison; the chosen take says what computed it.
   Drag them from the media list or pick them from the project folder; a click removes one. On the Mac
   (since 0.5.15) still images offer reference images with FLUX.2 Klein. With MiniMax H3 Reference (since 1.8.5)
   the **character sheets** sit right below the path, as `<Picture 1>`, `<Picture 2>` … in the prompt; "＋ Create
   character sheet" there paints one from a description and puts it into the project folder, with the small faces
   recomputed from the close-up. "＋ Stills from a video" (since 1.9.14) takes sharp frames of a person from a video
   as references instead: the look from the video, the motion from the prompt. Since 1.8.6 every video scene has the
   fold **Blocking**: it selects MiniMax H3
   Reference (or offers to download it), takes the example blocking or saves the Blender script, and inserts a prompt
   template, with the tips; the same guide as Generate → Blocking.

   ![Reference images and extras of a scene with FLUX 3](images/studio-extras.jpg)

3. **Set markers:** double-click the marker row, or press M for a note at the playhead.
4. **Generate scenes:** makes every scene that has no take yet. Sound and still images come first, then the videos; a
   chained scene waits for the one before it, a voice scene for the voice it
   takes over. While it runs, the bar next to "Conform" shows the scene being made,
   its percentage and how many are done (for example "Far view 63 % · 2/5"). "✕ Cancel" (click twice) stops every
   running and queued job of the project; finished takes stay. To make a scene again, select it: the button then reads
   "Generate selected", and the scene's properties offer "Generate again". Every take stays under "Takes" in the
   properties; a click there picks the one that Conform puts into the edit. Every new video take is checked first
   (since 1.9.0): a mark on the take shows ⚠ when the picture stands still in a third of the clip, freezes, or a face
   is so small that eyes and mouth often break; ⓘ marks things to look at, such as a background that stands still or
   the direction it moves in (to compare with the driving direction in the prompt); the tooltip and the line below
   the takes say what was found. Older takes get "Check takes". For a person whose face drifted from the
   photo or got eyes without pupils (small faces), "☺ Recompute face" in the scene properties redraws the face from
   the original photo as a new take; the photo is usually found by itself ([EYE_CORRECTION.md](EYE_CORRECTION.md); for
   clips without speech, the mouth no longer moves afterwards). With several people in the picture, first click whose
   face it is. For mushy teeth or a restless mouth in a speaking take,
   the same section offers "With sound": LTX-2.5 redraws the mouth to the take's own sound, no photo needed.
   "Swap in the video" changes clothes, objects or the posture of a take, or lets another person perform its movement
   ([VIDEO_SWAP.md](VIDEO_SWAP.md)); the result is a new take. Where the video model melted the small print
   on a product, "🏷 Restore print" puts the real print from a sharp picture of the same product side back as a new
   take (drag a picture of the product from the media onto the field; for a photo, drag a rectangle over the label;
   where a small product was not found, drag a rough search box around it on the video,
   [details](MODELS.md#restoring-melted-product-print-since-130)). It runs on the CPU only, next to the graphics card.
   The properties of a scene or clip show what you need most; references and characters,
   options, "Recompute face", "Restore print" and the advanced settings (for a clip: trim and speed, transition,
   scale) are folded, each with a one-line summary, and what you open stays open. Next to the name of a clip, in
   brackets, stands what it was rendered with (since 1.10.1): size, quality, model, steps, seed and LoRAs.
5. **Conform**, then **edit:** with Selection (V) drag clips and their edges, with the Razor (C) click to cut; Ctrl+K
   cuts at the playhead. A right-click anywhere shows what you can do.
6. **Export:** pick a format and click "Export". The video also lands in the History.

![While scenes are generated: next to "Conform" the scene being made with its percentage, and Cancel](images/studio-progress.jpg)

Every change is saved at once, and undo goes back up to 100 steps. "Delete" next to the project moves it into the
Studio's trash folder (`studio\papierkorb` in the data folder).

## Extend a picture

Since 1.11.0 a picture that does not have the format of your film can be filled up instead of cropped: a portrait photo
becomes a wide start image. "⤢ Extend picture" stands next to the start image of a video scene and below the takes of a still. A
frame in the format of the project opens with your picture in it, and the hatched area gets painted in addition.

- Drag the picture to where it should sit, or use the two position sliders.
- "Size in the frame" makes it smaller. Then there is room on all sides, and the figure moves away from the camera.
- If you like, say in English what is to be seen outside ("tall pine trees on both sides"). Empty, the scene simply goes on.

FLUX 3 paints the new area; your picture itself stays as it is. A video scene takes the result as its start image, a still
gets it as a new take, and the old picture stays one click away. Do not extend a close-up upwards and downwards: in our test
the subject came a second time. Crop it instead ([version in another format](#version-in-another-format)).

Only a picture with a margin of its own, such as white paper around a watercolor or a frame, gets painted anew as a whole,
faces too. The dialog tells you beforehand. Crop the margin off first if the picture should stay as it is.

### Structure from a template

Sometimes words do not give the pose, the arrangement or the shape you have in mind. The section "Structure from a
template" on a still or a start image takes a picture for that: a photo (outlines or only the pose), your own sketch, or a
depth map from Blender. It sets where things are, the prompt says what they are. "How strict" stands at 50 % for a sketch and 80 % for the others, as measured.

Qwen-Image-2512 makes these pictures, the Studio switches to it by itself. It takes no reference pictures, so it knows your
character cards only by their descriptions. The add-on for it has 3.5 GB; the Studio offers the download right there. Which
kind of template is good for what: [MODELS.md](MODELS.md#structure-from-a-template).

## Media

The list on the left shows your media, newest first, as a list or as tiles, with a filter and a search across all
folders. ◆ marks a video with a lossless copy, ● media that lies in the edit. Drag the line next to the list to make it
wider; the properties on the right can be dragged the same way, and a double-click resets them. Since 0.5.40 (Mac
0.5.15) both go as far as the monitor keeps 200 pixels, and the other column makes room; a wide list shows several
columns. The capsule button (since 1.9.3; in the media header right before "List", in the properties always in the top
right corner) lets the media or the properties run all the way down: the timelines move aside and the column gets the
full height. Click it again to put the timeline back underneath.

If the file of a take or clip was deleted or moved outside NVAI-open, the Studio says so: the clip turns red in the
timeline, the scene shows "take missing", and the export names the clips it cannot find. Choose another take, make the
scene again or delete the clip.

**Every project has its own folder** under `assets\Studio\<project name>` in the data folder. Takes, exports, the
last frames for chains and your uploads land there. In the Generate tab, "Save to" above the Generate button sends
images, videos and sound straight into a project's folder. The folder button next to the upload button shows the
folders; ".." goes up one level. "Clear history" leaves project folders alone, and a deleted project keeps its folder.
A deleted character card stays at the top of the History for one day: restore it there or delete it for good.

![The media list with folders: on the top level the project folders, inside a project folder ".." goes up](images/studio-folders.jpg)

**Click** a file to play it in the monitor; Esc goes back to the edit. The properties show its file name (one click
selects it, "Copy" puts it on the clipboard), its details, a download of the lossless copy, "Insert at the playhead"
and "Delete". The search above the list also finds files by name. Drag a file onto a track to make a clip, or onto a
scene to add it as a take. A file that lies in the edit can only be deleted after its clip.

![Clicked in the media list: the clip plays in the source monitor, the properties show its file name with Copy and its details](images/studio-source.jpg)

Lossless files and uploaded MKV, MOV or AVI files do not play in a browser, so NVAI-open makes an H.264 preview for
watching. The export and the download use the original.

## Narrator voice

[Tutorial with video](tutorials/your-voice.md): your own voice tells the story.

Voice scenes speak their text with Qwen3-TTS (Apache-2.0, 10 languages including English and German) or, for a voice
from a recording, with Chatterbox (MIT, 19 languages, since 1.9.8). Write the text into the field where other scenes have
their prompt; punctuation sets the pauses. Under "Voice" choose where the voice
comes from:

- **describe:** one sentence with gender, age, pitch, pace and mood, for example "a calm, deep male voice, about
  fifty, warm and slightly rough". Every seed sounds a little different, so listen to a few takes of the first line.
- **same as scene …:** speaks with the voice of another voice scene and waits until that one has a take. If that scene
  speaks from a recording, the recording itself is the reference; with a described voice it is the scene's take, together
  with its text. This keeps one speaker over many lines: in our test the lines stayed at a similarity of 0.99 to their
  reference.
- **record it yourself:** your own voice through the microphone. Choose the language you speak and the microphone, read
  the suggested text aloud to the end (about ten seconds), listen, give the voice a name and accept. "Accent or dialect"
  keeps your way of speaking or removes the accent ([how](MODELS.md)). The microphone works in the browser on the
  computer NVAI-open runs on.
- **My voices** (since 1.11.0): every voice you recorded or kept, by name, in every project, in Generate and in the
  assistant. Below the choice you listen to it, rename it or delete it. A project gets its own copy, so it still sounds
  the same after you delete a voice or move the project to another computer.
- **from a recording:** an audio or video file of the project and the language. Chatterbox finds the best 10 seconds
  itself, makes three takes and puts the best one first. Without Chatterbox, Qwen3-TTS uses the first 20 s (three seconds
  are enough), and with the exact words of the recording it copies the way of speaking too. "Keep in 'My voices'" makes
  the file available in every project. Only use recordings whose speakers agreed.

A voice scene takes the length of its take, so conforming never cuts off the end of a sentence. Conform puts the lines
on their own audio track "Voice" (on the Mac since 0.5.4), which it adds the first time; remove it like any other track, and the next conform
brings it back. Sound effects get their own track "Sounds" the same way (since 0.5.31, Mac 0.5.12; before, they shared
A2 with the music and cut a hole into it). The export brings the mix to −14 LUFS. In our test three lines took 30 s including loading the model.

## Project settings

A click on an empty spot shows the project on the right. What is set here is the default for all scenes; a single scene
can deviate under "Options".

- **Quality of the video scenes:** "Best" or "Faster", for the video models that have both ways. The panel names the ones
  your scenes use: LTX-2.5 with or without DFR, MiniMax H3 in two passes at 1080p or in one pass at 1344 × 768 as a
  draft. Models without this choice, such as Wan or Kandinsky, always compute the same way.
- **"Draft",** the third step beside them, is for long films and slower cards: every clip computes only its first stage
  at first, soft but with the real motion, camera and sound (LTX-2.5 in about a third of the time). Look at them, redo
  what is wrong, put them into the edit and watch the whole film. Then the green button at the top finishes the drafts; a
  single scene does the same with "⇧ Final". Since 1.10.0 this goes on from the first stage of the draft: it becomes the
  same clip, only sharp, and draft plus final take little longer than the direct way. In the edit, every final takes the
  place of its draft by itself, and your cuts stay. Scenes with an end image, a loop or a layout have no first stage of
  their own: their draft is a small clip, and the final comes out similar, not identical.
- **Style (since 1.9.16):** how the whole film is drawn, from live action through 3D animation, anime and comic book to
  stop motion. Cards, start images and clips get it by themselves, see
  [Styles](#styles-one-look-for-characters-and-film).
- **Look (LoRAs), since 1.9.15:** LoRAs that give the whole film one style. Each one works in every image and video scene
  whose model takes it, and in the start images; its trigger words go in front of the prompt by themselves. A LoRA for
  LTX-2 styles the clips, one for Qwen-Image the pictures, so a film often needs one of each. A scene switches a look off
  under "Options", and a LoRA the scene has itself keeps its own strength. Scenes with character cards get their start
  image from the model that keeps the cards (their LoRA or their pictures, see [Characters](#characters)); a look for
  another model has no effect there. At most 8 LoRAs work in one scene.
- **Character cards:** characters, vehicles, props and groups with picture, LoRA and voice, see below.
- **Blocking:** the scenes that follow a grey animation, and the way to [Blocking](BLOCKING.md) under Generate.
- **Sound in the export:** music under the lines, music in front of the sounds.

## Characters

A character bundles a look and a voice, for example a person you trained as a LoRA. Click an empty spot to see the
project settings; under "Character cards", "+ Card" adds one, "+ From another project …" takes over a finished one with
pictures, LoRAs and voice, "+ Character from LoRA …" makes one from a LoRA, and a click on a card opens it:

- **From a LoRA (since 1.9.15):** choose the LoRA and the character is there. A LoRA trained in NVAI-open brings its
  name, a picture from its training set as the main image, a description and the fitting strength (1, or 2.5 for older
  ones with alpha 1). For any other LoRA write the description yourself and name the colors in it: whatever is missing
  there, the LoRA guesses. The same list sits in every scene under "Character cards" and puts the new character into
  that scene right away, and under Generate → Character sheets.
- **Look:** one or more LoRAs (add your own under "Models" → "Add your own files", see [LORAS.md](LORAS.md)). Each
  scene uses the ones that fit its model, so a character can have one LoRA for still images (Qwen-Image) and one for
  clips (LTX-2); the trigger words go in front of the prompt by themselves.
- **Voice:** as with a voice scene: describe it, take it over from the take of a voice scene, or from a recording.
  Once a line sounds right, choose it as the reference, so every further line keeps that voice.

![The Studio with a character: Somi with a described voice; in the monitor the close-up in which he speaks his line](images/studio-characters.jpg)

Then assign the character in the scenes:

- **Picture and video scenes:** click its card under "Character cards". A line on the card says what keeps the look: its
  LoRA, its pictures, or only the description. In the last case a picture scene offers the model that knows the
  character. The check mark "LoRA: …" switches the LoRA off for this scene; the start image then follows the pictures.
- **Voice scenes:** under "Voice" choose "of a character …"; the line is spoken with the character's voice.
- **Video scenes that speak (LTX-2.5):** "Sound from voice scene" takes that line as the clip's sound. The line is made
  first, the video follows it with the lips and fills the scene (if the line is longer than the scene, the clip gets
  the line's length). Conform does not lay the line on the voice track a second time.

  For the most exact lips and teeth, "Use LongCat" below it switches the scene to
  [LongCat-Video-Avatar](MODELS.md#longcat-video-avatar-16-someone-speaks-your-recording); the button names the time on your card (6 s in about 10.5 min on an
  RTX 5060 Ti). The scene needs no text then: the model lets the person speak the line.

![A video scene that speaks: the character in the picture and the voice line as its sound](images/studio-character-scene.jpg)

Claude Code does the same over MCP (`character.add`, `params.characters`, `params.character`, `params.audio_from`).

<a name="character-sheets-since-190"></a>

### Character sheets: characters, vehicles, props, groups

Generate → **Character sheets** (next to Video) makes and manages the cast of a project. Every card is one of the
characters above, so LoRA and voice stay where they are; it adds a kind (character, vehicle, prop, group), details
(for a character gender and age, for a vehicle type, era, color, condition …; they go into every prompt), a description
and pictures. All of it is saved in the project, every picture with the prompt and settings it was made with (ⓘ under the
picture), and the files land in the project folder.

1. **Main image first:** several candidates from the description (and references such as a photo of the person or a
   prop card); click one to choose it.
2. **Then each view on its own** with the chosen main image as the reference: characters a close-up, front, angled
   (45°), profile and back; vehicles side, front, rear and interior; props side and detail. Never all views in one
   picture: there the heads came out 90 to 140 px tall and lost their pupils. Small faces in "Front" and "Angled (45°)"
   are recomputed from the close-up by themselves (☺ does it by hand).
3. **Compose sheet** puts the chosen pictures side by side without AI, all about equally large, as one reference for
   video models that learn a character from a single picture (MiniMax H3, `<Picture 1>`).

**Variant …** on a card makes a second one from it: the same character in other clothes, the same car in another color, or
somebody matching in the same look ([how it works](CHARACTER_CARDS.md#a-new-card-from-an-existing-one)).

Put every feature into the description (steering wheel side, a mesh guard, a scoop on the hood …): whatever is missing
there, the model invents anew in every view, for people often the trousers and shoes. What went wrong and what held with the 19 cards of a music video, and
LoRAs as the alternative: [CHARACTER_CARDS.md](CHARACTER_CARDS.md). Under "Prompt" each view shows the prompt it will use; you can keep
your own. Over MCP: `cast_generate`, `cast_sheet` and `character.image`.

**Start images with the cards:** under Generate → **Image**, pick the project under "Save to"; "Characters from the
project" then lists its cards. Click the characters, vehicles and props the start image needs and, per card, the views
that go along (a person brings close-up and main image, a vehicle its main image; add the side view for a side shot).
They come first among the reference images and keep their numbers, a block of sentences ("The person from the first
image: …") goes into the prompt with one click, with the project's style in front, and the LoRAs of the cards come
along. With the project chosen, its
video format shows up as a size (1920 × 1088 for 1080p, models with 2 MP such as FLUX 3), and the prompt then ends on
"The picture fills the whole frame from edge to edge." "Recompute face" afterwards takes the close-up of the card.

**Character cards in the scene (since 1.9.1):** select a picture or video scene; **Character cards** sits below the
prompt, just before "Recompute face". Click the cards seen in the shot (point at a picture for a large preview next to the
settings). Per chosen card the small pictures are its views; the marked ones go into "Generate start image" as
reference images (a person: close-up and main image; for a side shot mark the side). The cards' descriptions come
before the prompt, their LoRAs along. "Open card" and "Open character sheets" switch to Generate → Character sheets
with this project. Choose only who is seen: every extra person costs face size.

**Which model paints the start image (since 1.9.15):** the one that keeps most of the chosen cards. Characters from a
LoRA for Qwen-Image come from Qwen-Image-2512 with the LoRA, cards with pictures only from FLUX 3 with the pictures as
references. With both kinds in one shot, or with two characters from two different LoRAs, FLUX 3 takes over and draws them
from their pictures, so give every LoRA character pictures as well. The reason: two LoRAs in one picture mixed the features
of both characters in 2 of 2 test pictures, while FLUX 3 drew both right in 2 of 2, in 100 instead of 465 s. One LoRA
character alone was right in 2 of 2. Without pictures the scene tells you what is missing.

**Faces in start images are measured (since 1.9.1):** NVAI measures the faces in every new image (the distance between
the eyes, converted to 1080 rows). Under 40 px the face fell apart in the video as soon as the head moved, from about
70 px it held even while singing and shouting, and recomputing a face under 30 px made it crooked. The scene then says
"face too small" (under 40 px) or "on the small side" (under 70 px), and of the two variants from "Generate start image" the
Studio takes the one with the larger face. Create such a shot again closer (a medium shot or closer) instead of
recomputing it; "☺ Recompute face" refuses faces that small in images.

### Styles: one look for characters and film

A style says how the film is drawn (since 1.9.16): live action, 3D animated film, 3D fairy tale, 3D comedy, hand-painted
film, anime, cartoon, comic book, watercolor, stop motion, semi-realistic CGI or ink. Choose it once in the project
settings under "Look"; the assistant asks for it at the start. Every character card, every start image and every clip
gets it by itself, so leave it out of your prompts. One card can have a style of its own, and a scene can take another one
or none under "Style".

- **Your own words** add to a tile ("Pastel colors, soft morning light") or stand alone ("A pencil sketch on yellow
  paper.").
- **Style from a picture …** puts the way a picture is drawn into words you can edit (about 10 s, needs FLUX 3 Image Klein
  with its prompt upsampler). Do not add a picture of another person as a reference for the style: in 3 of 3 tests that
  person came out.

**A person from a photo as an animated character:**

1. Choose the style in the project, for example "3D animated film".
2. Generate → Character sheets: a new card "Character" with one sharp photo, face from the front and uncovered.
3. "Describe from the photo" writes the description with the whole outfit. What the photo does not show, mostly trousers
   and shoes, it adds to match: read the text and correct it.
4. Make the main image and choose the best likeness, then the close-up and the other views. They follow the main image.
5. Choose the cards in the scenes, "Generate start image", then the video.

Measured on an RTX 5060 Ti with FLUX 3 Image Klein and photos of two invented children: about 30 s per picture, and both
stayed recognizable in all five views and together in one scene. The whole way from three photos to a finished film with
narrator and music, step by step with screenshots: [From photos to an animated film](ANIMATED_FILM.md).

## Tools, right-click and tracks

- **Selection (V):** drag to move and trim, drag a box to select several; Shift- or Ctrl-click adds or removes one.
- **Razor (C):** a click cuts the clip, with Shift on all tracks.
- **Scale (Z):** zoom in the monitor, see below.
- **Magnet (S):** clips, scenes and markers dock to edges, markers and the playhead. When it is off, hold Shift to dock.

**Right-click** works everywhere: on clips (cut, copy, transition, speed, mute, delete …), transitions, empty spots,
track names (add, hide, mute or remove a track), scenes, markers, media and the monitor. On a video clip, "Still image here into the
media" saves the frame under the mouse as an image, for example as the start of the next scene.

![Right-click on a clip, with the speed submenu open](images/studio-menu.jpg)

Ctrl+C and Ctrl+V copy and paste at the playhead. The eye hides a video track, the speaker mutes a track; both apply to
the preview and the export.

**Detaching and linking sound:** "Detach audio" on a video clip puts its sound as a clip of its own on the first free
audio track and mutes the video; then you cut, move and mix the sound on its own. Select a video clip and a few sound
clips and choose "Link" (Ctrl+L): they become one unit that you select, move, cut and delete together, marked with 🔗.
Alt-click takes a single clip out of the unit, "Unlink" separates them again.

**Monitor in full screen:** ⛶ below the picture, the F key or a double-click into the picture shows the preview on the
whole screen, for the edit as well as for media you clicked, video and image alike. A bar with play and a time bar sits
at the bottom; while playing it fades out with the mouse pointer until the mouse moves. Esc or F brings you back.
Right-clicking the picture, also in full screen, offers play, full screen, go to (start, previous and next cut, end) and
what concerns the clip in the picture: select it, cut at the playhead, still image into the media, detach audio, scale,
marker and folder.

![Right-click into the preview, and the preview in full screen with the same menu, a play button and a time bar](images/studio-preview.jpg)

## Speed and transitions

**Speed** goes from 10 to 1000 % (in the clip's properties or with a right-click), and the sound keeps its pitch. If a
slower clip would run into the next one, the Studio asks whether to stop at the next clip, push the later clips back or
cover them.

**Transitions:** cross dissolve, dip to black, dip to white and wipe, computed without AI; the preview and the export
look the same. Add one with a right-click on the clip, with Ctrl+D or with a transition marker, and drag its edge to
change the length. The previous clip runs on past its end; if its material runs out, its last frame holds. So leave
every clip about half a second of spare material at its end.

**Double eyes in a crossfade:** when two clips of the same person cross-dissolve and the heads drift apart, the eyes
show twice. Right-click the incoming clip (or the transition) → "Align heads in the crossfade": the Studio measures the
eyes in both clips and zooms the outgoing clip only during the crossfade, anchored at the frame edge, so that its head
moves along (in the test 18.8 → 7.3 px apart on average). Ctrl+Z undoes it.

**Reverse and mirror:** right-click a video clip → "Play in reverse" or "Mirror". Reverse plays picture and sound
backwards over the same stretch of material, mirror swaps left and right. Reverse suits motion that looks natural
backwards too (a camera move, a pan, someone turning around). With vehicles in sand or dust, with smoke and flames the
dust, spray and fire visibly run backwards: there, make the scene again with a new start image and the driving
direction in the prompt. Mirroring also flips writing and the steering wheel, so check signs and the driver's side. Both compute a new file once, the lossless copy included (a
few seconds per clip); the export reads it like any other clip, and a new take of the scene plays the same way. Click
again to switch it off.

<a name="scale-and-zoom-with-keyframes-since-0516"></a>

## Scale and zoom with keyframes

![The Scale tool: the clip zooms in around the focus point, keyframes as diamonds on the clip](images/studio-scale.jpg)

Every video clip can be scaled from 10 to 800 % around a **focus point**, so a zoom goes towards the face instead of
the middle. Below 100 % the clip becomes a picture in picture over the track below.

With the **Scale tool (Z)** drag up or down in the monitor; letting go sets a **keyframe** at the playhead. A click
sets the focus point, the mouse wheel scales finely. Between two keyframes the scale changes evenly. Keyframes show as
diamonds on the clip and stick to the material: cut the clip or change its speed, and the zoom stays on the same
moment.

The slider on the right shows the scale as a number you can type; ↺ next to it goes back to 100 %. Since 1.9.15 every
slider in NVAI-open works this way.

## Text: titles, captions, credits

Text lies on its own **text tracks** (T1, T2 …) at the top of the edit, above every video track. Add one with a
right-click on a track head, "Add text track". The first text block creates it by itself.

- **Place:** pick the **Text tool (T)** and click into the monitor. A block appears there at the playhead, 3 s long,
  and the text field in the properties is ready for typing. A double-click on a text track adds one at that spot,
  too.
- **Move:** drag a block in the monitor. It snaps to the centre of the picture (Shift moves freely); while dragging,
  the title-safe frame shows. On the timeline drag blocks in time or onto another text track, and trim their edges.
- **Properties:** text (Shift+Enter for a new line), presets (Clean, Title, Subtitle, Lower third, Credits, Typewriter; Clean brings back the look of a new text),
  your own presets ("＋ Preset" saves all settings of the block with position and keys under a name of your choice, for
  every project; right-click one to rename, overwrite or delete it), every installed font with bold, italic and upper case, size as a share of the picture height, colour, alignment, line
  height and tracking. Under "Outline, shadow, box" sit the outline, a soft shadow and a box behind the text.
- **In and out:** fade, slide in from any side, zoom, pop, and typewriter (letter by letter) for the start, each with
  its own length.
- **Keys:** under "Position and animation (keys)" set position, scale, opacity and rotation at the playhead. Without
  keys the position holds for the whole block; as soon as there are keys, dragging in the monitor sets a key at the
  playhead, and the value glides evenly between keys. Keys show as diamonds on the block: a click jumps there, a
  double-click deletes.

The export draws the text with the same arithmetic as the preview: position, height and animation match exactly, the
width within 0.3 % (the export rounds the font size to whole pixels). Blocks on a hidden text track are left out of
both.

## Markers

| Marker | What it does |
|---|---|
| Place | On conform, the chosen scene goes here, on the chosen track |
| Transition | The clip that starts here gets this transition |
| Chain | The video scene that starts here continues the one before it (see below) |
| Audio from here | On conform, the chosen audio scene starts here |
| AI task | A task for Claude: it reads it over MCP, does it and ticks it off |
| Note | Just a note |

**Chain:** with LTX-2.5 the chained scene takes over the last second (25 frames) of the scene before it and continues
its motion. Conform dissolves over exactly those frames, so the two shots join without a jump. With an end image, a
loop, a given sound or another model it starts from the last frame only. Measured with a sailboat: with only the last
frame, the motion at the seam dropped by more than half; with the last second carried over, it went on.

![Change per frame where two clips meet: with the latent chain the motion goes on, with only the last frame it drops by more than half at the seam](images/latent-chain.png)

## Conform without surprises

If conforming would cover or change something, "Conform" shows a list first: new clips (with a warning if one would
cover an existing clip) and clips whose scene has a new take. Preselected is only what leaves your own cuts alone: a
clip that is still as long as its scene gets the new take, a shortened or split one only if you tick it. If the new
take is longer or shorter, the list names the new length, and it warns when the next clip would cut off its end.

![Before conforming again: an unchanged clip that gets its scene's new take (ticked); the spoken line already sounds in its video](images/studio-conform.jpg)

## Passing projects on

"+" → "Export project" packs the project with all its media into a ZIP file, on request with the lossless copies
(about 32 MB per second at 1080p). "Import project" opens such a package or a project file (.json), also on another
computer, NVAI-open for Mac included. The package holds every start image made for a scene, not only the chosen one, so
you can still pick another one there.

**Check and repair:** right after the import, and any time under "+" → "Check project …", NVAI-open lists what does
not compute on this computer or points to nothing, with a suggestion for each: a model from the other platform (a
Windows project with MiniMax H3 on the Mac, LTX-Video 2B from the Mac under Windows) becomes the active model here,
and the settings that belonged to it (steps, INT8, size) go; options only Windows has (end image, loop) go on the
Mac; references to missing media, missing takes and clips without media are tidied up. "Repair" applies the ticked
ones in one step, Ctrl+Z (⌘Z) takes it all back. On the Mac the model of a video scene can now also be changed when
only one video model is downloaded.

## Version in another format

![Under the start image of a 9:16 version: the approved landscape picture with the green 9:16 crop around the whole car, the slider and the buttons "Cut here" and "Automatic"](images/reformat-en.jpg)

"+" → "Version in another format" turns an approved project into a 9:16 (Shorts, Reels, TikTok), 4:5, 1:1 or 16:9
version (since 1.9.5). The new project gets the character cards, the scenes with their timing, prompts and settings
(♪ To the song included), the sound on the audio tracks, the texts (sizes adjusted to the new picture) and the markers.
Every video scene gets a crop of its approved picture as the new start image: the start image of its chosen take,
otherwise a frame of the take. The end image of a "Start and end" scene is cut at the same place. SeedVR2 sharpens and enlarges the crop to the new size in the background. Nothing is
invented: new start images in the other format made vehicles up anew, and extending a close-up repeated the subject.

The Studio places each crop itself (faces first, otherwise the spot with the most detail). Check every one before you
generate: under the start image in the properties you see the approved picture with the frame; the slider and "Cut
here" move it, "Automatic" lets the Studio choose again. A warning appears when a lot of picture sits on the edge of
the crop or no face is whole in it, because the video model invents whatever is cut off as soon as it moves in. If the
subject is wider than the new format, cut it so it stays whole and make that one start image anew if needed. The new
project renders nothing by itself; generate the scenes when the crops are right.

## Quality

- **Best quality (DFR):** with the detail IC-LoRA installed, LTX-2.5 scenes keep their detail over the whole clip, at
  about 33% more time (5 s at 1080p: about 107 instead of 81 s). The project setting "Quality of the
  video scenes" switches to "Faster" or "Draft".
- **Lossless copy:** every AI video is also stored without compression, and the Studio cuts and exports from it. A
  YouTube export made from it reached 42.3 instead of 37.7 dB PSNR. It costs about 32 MB per second at 1080p; "Lossless
  copy for editing" under "Generate → Video" turns it off.
- **Same colors:** a finished clip and the exported film show the colors of the picture they were made from. Clips from
  NVAI-open 1.9.15 and older carry no color mark and look slightly different in the preview; an export made from them
  comes out right.
- **No needless rescaling:** clips within 5 % of the project's aspect ratio fill the frame (LTX-2.5 renders 1080p as
  1920 × 1088, and the export cuts off the 8 extra rows), others get black bars.
- **Take check (since 1.9.0):** every new video take is measured right after it is made, and a mark at the take says
  what it found: a picture that barely moves (one small thing moving in front of a calm background is enough to count
  as motion), frozen frame changes, a background that stands still, small faces, and since 1.9.1 a start that stands
  still. After the start image LTX-2.5 stood still for 0.6–1.2 s before it moved
  (measured on 21 clips). Since 1.9.2 the Studio generates scenes with a start image about 1.4 s longer and starts
  their clips after that (project setting "Lead-in after the start image", "Off" turns it off; a given sound gets
  silence before it); the check counts from there. Describe the action as already going ("is singing", not
  "starts to").

## Keyboard

| Key | |
|---|---|
| Space | Play and pause, also a media file you clicked |
| V / C / Z / T | Selection / Razor / Scale / Text tool |
| S | Magnet on and off |
| Shift (⇧) while dragging | Dock, also without the magnet |
| Ctrl+K | Cut at the playhead (with clips selected, only on their tracks) |
| Ctrl+L | Link the selected clips, or unlink them |
| Alt-click | One clip of a linked unit on its own |
| Ctrl+C / Ctrl+X / Ctrl+V | Copy / cut / paste at the playhead |
| Ctrl+D | Dissolve on the selected clips or at the cut near the playhead |
| Ctrl+A | Select all clips |
| M | Note marker at the playhead |
| Del / Shift+Del | Delete the selection / delete clips and close the gap |
| Ctrl+Z / Ctrl+Y | Undo / redo |
| ← → | One frame; with Shift one second |
| Home / End | To the start / to the end |
| ↑ ↓ | To the previous / next cut |
| F | Monitor in full screen and back (also a double-click into the picture) |
| + / −, Ctrl+mouse wheel | Zoom the timeline |
| Esc | Cancel a drag, back to Selection, clear the selection, from the source monitor back to the edit |

"Full screen" at the top right hides everything but the Studio, F shows only the monitor.

## Export

| Format | |
|---|---|
| YouTube 1080p (H.264) | 1920 × 1080, 24 Mbit/s |
| YouTube 4K (H.265) | 3840 × 2160, 40 Mbit/s |
| Vertical 1080 × 1920 (Shorts, Reels, TikTok) | H.264, 10 Mbit/s |
| Feed 1080 × 1350 (4:5, Instagram, Facebook) | H.264, 10 Mbit/s (since 1.9.1) |
| Square 1080 × 1080 (1:1) | H.264, 10 Mbit/s (since 1.9.1) |
| AV1 1080p (small) | 6 Mbit/s |
| Project format (H.264) | in the size of the project |
| Lossless master (MKV, FFV1) | pixel-exact, for archiving and further work |
| ProRes 4444 (MOV) | for other editing software |

The export uses your card's video encoder (NVENC, AMF or Quick Sync, otherwise software; since 1.7.0 the line after
the export says which one ran), mixes the sound to −14 LUFS, the loudness YouTube plays at, and runs in its own queue,
so you can keep generating. While it runs, a bar next to "Export" shows the percentage, the time left and the frame it is
at (since 1.11.0); "Cancel" stops it. More than 24 Mbit/s hardly helps at 1080p: 12, 24 and 40 Mbit/s measured 42.3, 42.8
and 43.0 dB.

**A landscape film in a vertical or feed format (since 1.9.1):** the whole picture over a blurred, darkened copy of
itself instead of black bars. Over REST and MCP `fit` also chooses `fill` (fill the frame from the middle, cuts a lot off
left and right) or `fit` (black bars as before). Text blocks of the text tracks stay with the film: as large and
in the same place as in the film's own picture, and with `fill` inside the visible frame at the same size, so titles
are not cut off.

**For social media (since 1.9.1, [tutorial with video](tutorials/share.md)):** "Social …" next to Export opens versions for TikTok, Instagram Reels, Instagram
Feed, Facebook Reels and Facebook Feed. Formats that platforms share are rendered once (TikTok, Reels: 1080 × 1920;
both feeds: 1080 × 1350). Choose how the landscape film goes into the vertical frame and the language of the post
text; "Suggest" lets the local language model write a hook line, one or two sentences and 4 to 6 hashtags from the
project's title and its story (about 20 s the first time, then a few seconds), which you can edit. "Create package" exports the versions and puts the text
as "Social <date>.txt" into the project folder. Each package shows its progress, the videos, the text and "Approve".
Nothing is posted: the platforms only accept uploads through their own reviewed developer apps, so you upload the
package yourself; an edit longer than a platform allows is flagged. "Facebook Video 16:9" adds a landscape version
(1920 × 1080). Texts stay inside each version's safe area: in 9:16 clear of the buttons on the right and the account
and caption at the bottom, in the other formats a narrow margin. "Show the spoken lines as subtitles" (preselected as
soon as someone speaks) first puts every spoken line on a text track of its own, so you can change them there.

**Subtitles from the spoken lines (since 1.9.1):** many people watch without sound. Every line of a narrator scene and
every line a video speaks (the quoted text in its prompt, `says "…"`) becomes a subtitle block with the "subtitle"
preset, wrapped to the width of the picture; a long line runs as several subtitles in a row, at most two rows each.
Running it again replaces the subtitles made that way and leaves your own text blocks alone. In the Social dialog, or
for agents `text.subtitles` (optional `size`, `y`). The SRT file next to every export stays as before.

**Subtitles from the original recording (since 1.9.3):** for dialogue or narration you recorded yourself, in any
language Whisper knows (Turkish, German, English, Arabic …). Select the clip with the recording (an audio clip or a video
with sound), open "Subtitles from the sound" in its properties, choose the language or "Detect automatically" and click
"Recognise subtitles". Whisper large-v3 from the "Audio" area listens to it (about 30 s for a short clip, the model loads
once); every sentence goes onto the subtitle track with its own timing, is burned in on export and is in the SRT. The
sound stays exactly as recorded. Whisper sometimes mishears names and rare words: check the text on the text track and
correct it there; corrections stay when the subtitles are rebuilt after moving clips, and the SRT takes the text as it
appears in the picture. Needs the audio environment and "Whisper large-v3" from the "Audio" area. For agents
`studio_transcribe`.

**From an idea to a social video:** the assistant with a narrated or scenario path in "Portrait 9:16 (Shorts, TikTok,
Reels)", generate, "Conform", then "Social …" with subtitles: versions per platform, post text, your approval.

**Music lower under speech (ducking, since 1.7.0):** a project setting on the right (project panel, below the video
scenes). In the export and in the preview the music, that is every sound clip on an audio track without a lane, drops
by 10 dB under each line on the "Voice" track: a quarter of a second before the line, back over about half a second after it. The voice,
sound effects and the sound of the videos stay as they are. Measured in an export with test tones: the music under a
line exactly 10 dB lower, before it unchanged. On in new projects since 1.9.16; older ones keep their setting. Agents:
`project.update` with `ducking: true` or `false`.

**Keep effects under the music (since 1.9.2, for music videos):** the project setting below it. In the export and
in the preview the sound of the videos and the sound effects stay at least 6 dB under the music wherever music plays (short-term level over
0.4 s); only louder parts are lowered, with 0.15 s look-ahead so a bang does not punch through first, and a soft
return. Without music nothing changes. Measured with test tones: bangs 14 dB above the music came out exactly 6 dB
under it, also in their first 50 ms; the same bang without music unchanged. Agents: `project.update` with
`music_first: true`.

When the edit contains spoken lines (voice clips, or videos that speak a line), the export also writes them as
subtitles: an SRT file with the same name next to the film, linked after the export ("Subtitles (SRT)"). YouTube and
most players take it as it is.

## Interrupted jobs

Long videos save each finished stage: LTX-2.5 after its first and second pass (DFR after each of its passes), Wan 2.2
A14B after each expert, MiniMax H3 at "Best picture" after the first of its two passes. If the computer crashes, the power goes or NVAI-open is closed in the middle of a job, the job
list shows it as interrupted after the next start, with "↻ Resume": it continues after the last saved stage with the
same settings and seed, so the result is the same as without the interruption. Nothing resumes by itself (a job that
crashed the computer would crash it again). Jobs without a saved stage, and every other stopped or failed job, offer
"↻ Restart" with the same prompt, seed and settings; the history has the same button. In the Studio, "Generate"
continues an interrupted clip instead of starting it again when the scene has not changed. "✕" discards the saved
stages.

While a job computes, the computer does not go to sleep. If the page loses the server (a restart, an update), a notice
at the top says so, and what you changed in the Studio meanwhile is saved as soon as the server is back.

## With Claude Code

The MCP server has 13 Studio tools: `studio_projects`, `studio_create`, `studio_get`, `studio_command`,
`studio_start_image`, `studio_estimate`, `studio_generate` and `studio_export`, and for special jobs
`studio_plan_scenario`, `studio_song`, `studio_transcribe`, `studio_reformat` and `studio_social_package`. Ask Claude for a story, and it writes the scenes, generates them, conforms,
cuts and exports while the Studio shows every change live. An "AI task" marker leaves Claude a note right in the
timeline. Since 1.5.0 an agent on another computer gets what it needs over MCP as well: `guide` reads the guide of the
app, `view_asset` shows it its own images and video frames, `studio_estimate` the time before generating. A separate
Claude agent with nothing but this connection made the film below from a three-sentence idea: start images with FLUX 3
(it picked the best of four), the keeper kept the same with a reference image, his line spoken with the lips following,
one failed scene generated again, everything conformed into the edit, in 53 minutes. Details:
[AGENTS_MCP.md](AGENTS_MCP.md#from-an-idea-to-a-project)

**Choosing what the agent made (since 1.9.11):** when Claude has made candidates (start images, takes, voices), it does
not pick for you. NVAI-open opens a window with every group side by side: click a picture to choose it, hover for a
magnifier at full resolution, "Large" for full size, a note per group, or "None fits, make it again". "Send choice"
enters the picks (start images straight into the scenes) and Claude carries on; "Later" keeps the round open behind the
"Choice open" chip in the header.

![Three scenes of the lighthouse film a separate agent made over MCP, two frames each](images/agent-film.jpg)

## Times

Measured on an RTX 5060 Ti 16 GB:

| | |
|---|---|
| LTX-2.5 clip, 5 s at 1920 × 1088, standard / best quality (DFR, with Spark) | 81 s / 107 s |
| Still image with Krea 2 / 20 s of music with Stable Audio 3 | 25 s / about 7 s |
| Export of 5 s at 1080p for YouTube | 4 s |

Ten minutes made only of generated clips are 120 clips of 5 s: about 2.5 hours at 1080p, about 3.5 hours with DFR. Still
images with music and voice are much cheaper.

<a name="on-the-mac-nvai-open-for-mac-049"></a>

## On the Mac

NVAI-open for Mac has the Studio too, natively on Apple Silicon, with the same tools, keys and menus, the progress and
cancel next to "Conform", and the same project format.

![The Studio in NVAI-open for Mac](images/studio-mac.jpg)

The same as on Windows: character cards with views and variants, twelve styles with pictures, the project
look, the assistant with "✨ Suggest the scenes", the check of new takes, the same place as in an earlier scene, text blocks
with presets and animation, subtitles from the spoken lines with an SRT file next to the film, your own voices ("My voices"),
playing a clip backwards and mirroring it, music that steps back under speech, versions laid on top of each other, takes in full
view, sliders with a number you can type, and the export bar with the remaining time. Since Mac 1.12.4 also a version in another
format with its crops, upright exports with a blurred background, and "Social …" with subtitles and a text for your post.

What the Mac does differently:

- **Models:** on the Mac itself, video scenes use the model that fits its memory: LTX-Video 2B, from 16 GB LTX-Video 13B, from
  32 GB LTX-2.3 and from 64 GB LTX-2.5 with sound. On 8 GB a clip stays within 768 × 512 × 97 frames, for example 4 s at
  768 × 512. Still images come from FLUX.2 Klein or Z-Image Turbo, music and sound from Stable Audio 3, voices from Qwen3-TTS.
- **With a [rented server](REMOTE_GPU.md#on-the-mac)** the scenes use FLUX 3, LTX-2.5 with sound and LongCat, and everything
  that needs them works as on Windows: end image, loop, carrying the last second over, draft and final, extending a
  picture, building it on a sketch, a pose or a photo, a person who speaks a recording, swapping something in a finished video, restoring a
  product print, redrawing a mouth to its sound. Every scene can still use a model of your Mac.
- **Without a server** a chained scene starts from the last frame, and "Sound from voice scene" has no effect: Conform lays the
  line on the voice track.
- **Assistant:** seven ways; "Music video" and "Product with its real print" are not there yet.
- **Your own voice:** "keep the accent" works as on Windows; "remove the accent" uses the smaller Qwen3-TTS model without
  the words of the recording, because Chatterbox runs on Windows only.
- **"Recompute face" from the photo** runs on the Mac itself, with FLUX.2 Klein. On a Mac mini M1 with 8 GB a clip of 5 seconds in
  1080p took almost 14 minutes, because the camera came closer and the face was drawn at four places.
- **The text for your post** comes from Qwen3.5 4B (3.1 GB, the model that also looks at old photos) or from a rented server. With
  FLUX.2 Klein alone it is English only.
- **Not on the Mac yet:** a film cut to your own song, green screen, subtitles from a recording, aligning heads in a crossfade. A project that uses them opens on the Mac all the same, and nothing in
  it is lost.
- **Export** with the Mac's own encoder: YouTube 1080p and 4K, Shorts, project format and ProRes 4444. Clips from a server
  bring a lossless copy (ProRes), and the export uses it. There is no AV1 and no MKV master.
- **REST:** the same `/api/studio/*` as on Windows, at `http://127.0.0.1:8100`.
- **Keys** (since Mac 1.4.0): ⌘ instead of Ctrl (⌘L links clips), ⌥-click instead of Alt-click. The preview in full
  screen (F) opens a window of its own.

Measured on a Mac mini M1 with 8 GB: three test scenes (a 2-second video, a still image, 6 s of music) took 320 s,
exporting 9 seconds at 1080p took 2 s. The assistant run from this guide (Somi, three scenes of 4 s, a line and music)
took 38 minutes on the same Mac: four drafts 14 min, six start images 15 min, three clips 8.5 min.

![The assistant on the Mac: the times for this Mac from the hardware catalog](images/studio-mac-wizard.jpg)

## Not there yet

Panning, waveforms, export as image sequence or WAV, and exchange with other editing software.

## Making of

A music video to your own song, with lip sync, the backing track for band shots and every setting that held:
[MUSIC_VIDEO.md](MUSIC_VIDEO.md).
How the Studio's own video was made, from the request in Claude Code to the export: [MAKING_OF.md](MAKING_OF.md).
A short film with a drawn character, from the hand sketch to the export, step by step:
[SHORT_FILM.md](SHORT_FILM.md).
