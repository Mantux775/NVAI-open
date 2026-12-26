# A photo that speaks

*Deutsch: [de/SPRECHENDES_FOTO.md](de/SPRECHENDES_FOTO.md)*

Give NVAI-open a portrait and a sentence, and the person in the photo says it: the narrator voice speaks the line,
then TalkingHead moves lips, head and eyelids to the voice. The face goes back into the original photo, so the rest of
the picture stays exactly as it was.

<p align="center"><img src="images/talking-photo.webp" width="420" alt="A generated photo of a baker speaks a line; lips, head and eyelids move with the voice"></p>
<p align="center"><sub>The example as a GIF, without sound. MP4 with sound: <a href="videos/talking-photo-en.mp4">English</a> (1 MB) · <a href="videos/talking-photo-de.mp4">German</a> (1 MB).</sub></p>

![The photo and four moments of it speaking: the mouth opens and closes with the words](images/talking-photo.jpg)

The photo in this example was generated with NVAI-open (Krea 2): this baker does not exist. Use only photos of people
who agreed to it, and only take voices over from recordings whose speakers agreed.

## What you need

| | |
|---|---|
| TalkingHead (`talkinghead-ampixa`) | moves the face; 0.4 GB download under "Models", Apache-2.0 |
| Qwen3-TTS (narrator voice) | speaks the text; not needed if you bring a recording |
| audio.cpp | runs TalkingHead through Vulkan; 58 MB, loads itself the first time |
| Time | measured on an RTX 5060 Ti: a 6.4-second line in 41 s, voice included; the first job of a session takes longer (loading) |

It runs on every graphics card NVAI-open supports, NVIDIA, AMD Radeon and Intel, without ComfyUI.

**Photo that speaks or LongCat?** TalkingHead moves only the face, is quick and runs on every card. If the upper body and the hands
should move too and the lips have to be as exact as possible, use
[LongCat-Video-Avatar](MODELS.md#longcat-video-avatar-16-someone-speaks-your-recording): Generate → Video, with the photo as start
image and the line as the recording. It needs an NVIDIA card with 16 GB or a [rented one](REMOTE_GPU.md) and took 8.5 minutes for
4.8 seconds on an RTX 4080 SUPER. The button for it is right below the photo. On the Mac there is only LongCat, on a rented server.

## Step by step

1. **Generate → Speech.** Under "Photo that speaks", click "Choose" and pick one of your images, drag one in, or use
   "Upload image". Under every image result there is also the next step "🗣 Make it speak", which does the same.
2. **Text and voice.** Write what the person says. Describe the voice in one sentence (gender, age, pitch, pace,
   mood) or take it over from a recording. Choose the language.
3. **Quality.** "Exact" (the default) uses the larger renderer; "Fast" is two to two and a half times as fast and
   a little softer, good for trying.
4. **Make the photo speak.** The button shows the expected time. First the voice line is made, then the face moves.

![The Speech tab with a photo under "Photo that speaks", the text and the voice description](images/talking-photo-ui-input.jpg)

5. **The result** is a video in the size of the photo (larger photos are reduced to 2 megapixels), 25 frames per
   second, with the sound; the voice line comes along as a second result. Below it: "⤡ Upscale" (RelayVSR, twice the
   size) and "➜ To the Studio".

![The result: the talking video, the voice line and the next steps](images/talking-photo-ui-result.jpg)

### With a recording you already have

Under a voice line, the next step "🗣 Make a photo speak it" takes that recording as it is: choose the photo, then
"Make the photo speak". Over MCP and REST any recording works (a sound file, a video with sound, an upload), at most
30 s per job; a longer recording or text is cut after 30 s (the interface warns from about 420 characters).

## What makes a good photo

- **One face, from the front,** not turned away and not tiny in the picture: head and shoulders or a medium shot.
- **Mouth closed** in the photo: TalkingHead opens it with the words.
- Sharp and evenly lit. Hands or objects in front of the face get in the way.

## Language

TalkingHead was trained on English and Nepali. Other languages work; watch the lips in the result. The narrator voice
(Qwen3-TTS) speaks ten languages, among them English and German.

## For agents and programs

MCP: `talking_photo(image_asset_id, text=…, voice=…)`, or with `audio_asset_id` for a recording. REST:

```bash
curl -X POST http://127.0.0.1:8100/api/generate/talking-photo -H "Content-Type: application/json" -d '{
  "image_asset_id": "<photo>", "text": "Good morning! The rolls are fresh from the oven.",
  "voice": "a warm, friendly female voice in her forties", "language": "en"}'
```

Further options: `quality` ("full" or "fast"), `emotion` (neutral, happy, sad, angry, surprise, fear, disgust,
contempt), `head_motion` (0 to 2, default 1), `gestures: true` (nods and tilts from the stress of the voice), `seed`.

## Background and license

TalkingHead by Ampixa (Apache-2.0) is a distilled version of Ditto (Ant Group, Apache-2.0) with the LivePortrait
renderer (MIT); the face is found with MediaPipe (Apache-2.0). NVAI-open runs it through audio.cpp (Apache-2.0).
audio.cpp can also run DITTO; NVAI-open does not use it, because it needs InsightFace, whose models are for research
only. Measurements and details: [MODELS.md](MODELS.md#talking-photo-since-180).
