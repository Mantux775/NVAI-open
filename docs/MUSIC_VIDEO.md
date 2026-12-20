# Music video to your own song

[Deutsch](de/MUSIKVIDEO.md)

Your song plays unchanged from start to end. Whoever sings in the picture moves their lips to the real vocals,
band and action move in time with the music, and every cut sits on the song's bar grid. No model sings: the vocals
always come from your song, so use only songs you may use (your own, or licensed for videos).

Everything here was worked out on a 59-second music video with 43 shots, made in the Studio on an RTX 5060 Ti with
16 GB. The figures in this guide were measured on it.

- [The short way: the assistant](#the-short-way-the-assistant)
- [Step by step in the Studio](#step-by-step-in-the-studio)
- [Lip sync: how it works](#lip-sync-how-it-works)
- [Prompts for singing and band shots](#prompts-for-singing-and-band-shots)
- [Eyes and mouths](#eyes-and-mouths)
- [Settings that held](#settings-that-held)
- [For agents: the whole thing over MCP](#for-agents-the-whole-thing-over-mcp)

## The short way: the assistant

Studio → **✨ Assistant** → **A music video for your song** (the first card).

1. **Idea:** choose your song. NVAI-open measures its tempo and the cut grid right away (a second or two) and
   starts separating the vocals in the background (about half a minute). Then the idea in one or two sentences,
   style, mood and format.
2. **Character:** the singer, or anyone who should look the same in every shot. Four drafts, you pick one.
3. **Scenes:** lengths come in steps of the song's grid, 2 to 4 s. Tick **♪ sings** where someone sings with the mouth
   visible; those shots start as a close-up.
4. **Sound:** shows what each scene gets: singing shots their part of the song, all others the backing track (the
   song without vocals).
5. **Models and time**, then **start images** (two per scene, you choose), then **Generate the videos**.

After the videos: click an empty spot in the Studio → project settings → **♪ Music video** → **Align all clips to
the song** (see [step 9](#9-align-to-the-song)).

## Step by step in the Studio

![The Studio with the portrait version of the music video: the step bar with 43 of 43 start images and videos, the scene cards, and on the right the "♪ Music video" section with the song on A1, 11 lip-synced scenes and 29 with the backing](images/music-video-studio-en.jpg)

### 1. Song on A1

Load the song into the media and drag it onto **A1**, starting at 0 s. As soon as a song lies on a sound track, the
project settings (click an empty spot) show the **♪ Music video** panel at the top and every LTX-2.5 video scene
shows **♪ To the song** right under its path.

### 2. Tempo and bars

![The "♪ Music video" section in the project settings: song, scenes with lip sync and with the backing, "Measure tempo and bars", the backing track ready, "Align all clips to the song"](images/music-video-settings-en.jpg)

**Measure tempo and bars** in the panel gives the tempo, the bar length, the first downbeat and the **cut grid**: one
bar or half a bar, between 1 and 2.2 s. Rock is often found at half tempo; both values are shown (for example
90 BPM or 180). Put scene starts on grid lines and give scenes whole grid units of 2 to 4 s. The Studio renders the 1.4 s lead-in on top, and on 16 GB a 1080p clip longer than about 5 s runs out of graphics memory and takes several times as long, so keep scenes with a start image to about 3.6 s there (see step 7). Cuts work best on a
downbeat or one beat before a vocal entry.

### 3. Separate the vocals (once)

**Separate the vocals** splits the song with Mel-RoFormer from the Audio area (MIT license, about 30 s for a 2.5-minute
song). The backing track lands in the project folder and stays attached to the song. It needs the audio environment
and the model **Separate voice** from the Audio area; the button says what is missing.

### 4. Characters first

Make the people and recurring vehicles as character cards first (Generate → Character sheets): a large main picture,
you choose, then every view on its own from that choice. Never all views in one picture. Check every face and hand
enlarged before a card becomes the reference of the start images. The cards of this video in detail:
[CHARACTER_CARDS.md](CHARACTER_CARDS.md).

### 5. Start images

- **Faces large:** whoever sings should have the eyes at least 70 px apart at 1080 rows (close-up or medium shot).
  Under 40 px the face falls apart as soon as the head moves.
- **The moment before the action:** a flame not yet burning, a foot above the pedal. Otherwise it can only fade
  in the clip and looks reversed or frozen.
- **Only the people the shot needs**, the picture filling the frame, direction of travel named.
- **Whatever the clip shows, whole in the start image:** an object cut off by the frame edge (a hook in a 9:16
  strip) gets invented by the video model as soon as it moves into view.
- A singer with the mouth slightly open and the eyes open.

### 6. Scenes: ♪ To the song

!["♪ To the song" in a scene: Off, "Lip sync (vocals)" chosen, "Backing only (band, action)", below it which part of the song LTX-2.5 gets as its sound](images/music-video-to-the-song-en.jpg)

Every LTX-2.5 video scene has **♪ To the song** right under its path:

| Choice | For | What LTX-2.5 gets as sound |
|---|---|---|
| **Lip sync (vocals)** | whoever sings with the mouth visible | the song at this point, plus 1.4 s before it |
| **Backing only (band, action)** | band, dance, chases, explosions, details | the same excerpt without vocals |
| Off | intro with its own sound, shots without music | nothing, LTX makes its own sound |

With vocals in the sound, **every visible mouth sings along**: give the full song only to shots where the singer is
seen singing. Drummers and guitarists still hit the beat with the backing track.

The 1.4 s before the scene is the lead-in: LTX-2.5 often stands still for 0.6 to 1.2 s after the start image, so each
scene is rendered that much longer and the edit starts after it.

### 7. Generate and check

Generate scene by scene or all at once (videos with start images first). Check every take before you choose it: the
take checks under the take (motion, face size, slow start), the eyes enlarged, every visible hand.

**On a 16 GB card, mind the length with the lead-in.** A scene with a start image is rendered 1.4 s longer (the
lead-in the edit skips), and at 1080p 16 GB hold about 5 s: clips of 5.7 s took 13 to 16 minutes at full load and
only 43 W, because the graphics driver moved memory out, clips up to 5 s took 3 to 5 minutes. So keep scenes with a
start image to about 3.6 s at 1080p on 16 GB; the Studio warns at each longer one. Up to 1.9.4 clips that follow the
song got the lead-in twice (1.33 s too long, the song in them 1.33 s late); 1.9.5 fixes it, and "Align to the song"
finds clips made before too. The **Memory headroom** switch in the menu of the memory display helps a lot of DFR up
to 5 s (5 s in 311–352 instead of 431 s, see [Settings](SETTINGS.md)), not clips over 5 s (5.7 s took 16.0 instead of
12.8 minutes with it).

### 8. Conform

**Conform** lays the chosen takes into the edit. Scenes that follow the song land **muted**: the song on A1 plays,
the clips carry only the picture.

### 9. Align to the song

LTX-2.5 rebuilds the song it was given in its own sound (a match of about 0.99 against the original). **Align all
clips to the song** in the panel, or right-click a clip → **Align to the song**, measures each clip's own sound
against the song on A1 and shifts the clip's in-point until lips and beats line up. Start and length in the edit stay;
Ctrl+Z undoes it. "All clips" leaves a clip alone whose in-point you set by hand (for example a shot without singing
that starts at the action instead of at the lead-in); right-click that clip to align it anyway. In the test clip two clips were 0.29 and 0.42 s off after conforming, and short pieces under 1.5 s
up to 0.9 s; they are measured over the whole take.

### 10. Mix and export

**Keep effects under the music** (project settings, set by the assistant) holds the sound of the videos and the
effects at least 6 dB under the music. The song itself stays untouched. Export as usual; many people cut the last
details themselves first.

## Lip sync: how it works

LTX-2.5 can take a sound file as input and builds the picture to it: lips, breath, head and hands follow the sound.
The Studio cuts the song excerpt for each scene itself (from the song clip under the scene, 1.4 s earlier, as long as
the rendered clip), so the lips follow exactly the part of the song that plays under the scene in the edit. The
backing track works the same way without vocals.

What decides whether it looks right:

- **The face large and calm in the frame.** The eyes held in shots where the face moved little in the picture.
- **Only singing shots get the vocals.** Otherwise mouths of drummers, raiders or passers-by sing along.
- **Aligning after conforming.** Without it, single clips sat a few hundred milliseconds off.

## Prompts for singing and band shots

One paragraph in the present tense, 4 to 8 sentences: shot, place and light, action with verbs, people by their
features, camera, sound.

- **Singing:** "… sings the chorus with full force, his lips moving with the words. His eyes stay wide open and he
  looks straight into the camera." Naming the open eyes and the gaze kept them clear (7 of 7 close-ups, see
  [Eyes and mouths](#eyes-and-mouths)). Leave shaking and bouncing out of singing close-ups.
- **Keep the face in place with a mounted camera:** "a camera bolted to the hood of the car … moves rigidly with
  it, so the driver stays the same size in the same place for the whole shot". "The camera travels alongside at the
  same speed" did not hold the vehicle.
- **Name every moving background element** (dust, smoke, flames, the desert streaming past), or the background
  stands still. "Everything is already in motion in the first frame" helps against the still start.
- **Direction of travel:** say which way the vehicle drives and where the camera looks. LTX picks one by chance
  otherwise; a vehicle driving the wrong way needs a new start image, playing the clip backwards did not fix it.
- **Shouting:** "shouts" turns into a grimace; "sings with full force" is calmer.

## Eyes and mouths

- **Blurry eyes came from motion of the face in the picture, not from the distance.** Compared with the start image
  the eyes lost their detail in shots where the face moved 6 to 16 px per frame (camera shaking with the car, the car
  bouncing) and where the singer squinted in the harsh light; with a calm face (about 7 px per frame) they stayed as
  sharp as in the start image.
- **What fixed it:** the same shot with the same seed and start image, the camera bolted to the vehicle, the shaking
  and bouncing taken out of the prompt and the gaze named ("His eyes stay wide open and he looks straight into the
  camera."). In 7 of 7 close-ups the eyes then stayed open with iris and pupil in every checked frame, up to 2.5 times
  as sharp, and the face moved up to half as much. Where the shaking itself was the motion of the shot, the background
  moved 20 to 40 % less; in the other shots it moved as before. For singing close-ups the eyes matter more; shots that
  live from speed can keep the shaking.
- **Start image compression is not the cause.** Five singing close-ups rendered with compression 18 instead of 33,
  same seed and start image: the eyes were not sharper (median 0.97×), but faces and background moved about a third
  less and the start stood still up to 1 s longer. Keep 33.
- **Recompute face** (scene → Recompute face) with a photo helps calm, frontal faces with the mouth closed; it closes
  open mouths, so not for singing shots.
- **Mouth:** only the vocals move a mouth. A smeared mouth in a band shot usually means it got the full song.

## Settings that held

| What | Setting |
|---|---|
| Video model | LTX-2.5 distilled, 1920 × 1088, DFR, 24 fps |
| Start image compression | 33 (the default) |
| Lead-in | 1.4 s (project setting, the default) |
| Shot length | whole grid units, 2 to 4 s (the test clip: 2 to 4 s; with the lead-in at most about 5.5 s rendered) |
| Face size | eyes 70 px apart or more at 1080 rows for singing; under 40 px it falls apart |
| Sound per shot | singer: song; band and action: backing; intro: own sound |
| Mix | song on A1 untouched, clips muted, effects under the music |
| 16 GB card at 1080p | scenes with a start image up to about 3.6 s (with the 1.4 s lead-in at most 5 s rendered; 5.7 s took 13–16 min) |
| AMD Radeon (ROCm) | project 1280 × 720 with Standard quality, no DFR (the assistant picks both): 5 s took about 6 min on an RX 9060 XT, 1080p crashed; the same scene lengths |

## For agents: the whole thing over MCP

Read `guide('music_video')` (this page) first. The sequence:

```text
health()
studio_create(name="…")                                     → project_id
studio_song(action="add", project_id=…, path="C:/…/song.mp3")
    → song_asset_id, analysis (bpm, grid_s, first_downbeat_s, duration_s), separation (running)
studio_song(asset_id=song, action="separation")             until status == "done"
make character cards and start images (guide('images')), check them with view_asset
studio_command(project_id, "scene.add", {"lane": "video", "kind": "video",
    "model_id": "ltx25-distilled-nvfp4", "title": "3 ♪ close-up", "prompt": "…",
    "start_s": 5.333, "duration_s": 4.0,
    "params": {"image_asset_id": "…", "song_sync": true}})      singer, mouth visible
    … "song_sync": "backing"                                    band, dance, action
studio_estimate(project_id)                                  tell the user the time
studio_generate(project_id, wait=False), studio_get(project_id) until done
view_asset(take) for every take, take_checks in studio_get
studio_command(project_id, "edit.conform", {})
studio_command(project_id, "edit.song_sync", {})              lips and beats on the song
```

- Scene starts: the first grid line is `first_downbeat_s`; with the video starting at song second 0, the first scene is
  that much longer and every later cut is a whole multiple of `grid_s`.
- `edit.song_sync` answers per clip with the offset in milliseconds and whether it moved the clip (from 21 ms, with
  a match score of at least 0.8). Without `clips` it aligns every clip whose in-point still comes from conforming or
  that it aligned before; a hand-set in-point stays (`skip: "own_in_point"`), `{"clips": [id]}` aligns it anyway.
  Clips running backwards or at another speed are left alone.
- A scene with `song_sync` and `audio_from` (a spoken line) is refused: one sound per scene.
- `studio_song(asset_id, "analyze")` gives the same analysis again; `"separate"` starts the separation on its own.
