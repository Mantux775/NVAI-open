# Make a tutorial video

*Deutsch: [README.de.md](README.de.md)*

This tool turns a few sentences into a finished tutorial about NVAI-open: sharp pictures of the app, a calm camera, a pointer, a
narrator and music. Everything is made on your own computer, by NVAI-open itself. The film ends up as a normal project in your
Studio, so you can cut it by hand afterwards.

It is not a screen recording. The tool clicks through the app in an invisible browser and takes a photo of every step
(3840 × 2160). Pointer, camera and timing are added later and follow the spoken words. Say a sentence differently, and the picture
follows by itself. The first tutorial, [Scenes](../../../docs/tutorials/scenes.md), was made this way.

## What you need

- NVAI-open 1.10.1 or newer on Windows, plus Chrome or Edge. Tested on Windows 11 with an RTX 5060 Ti 16 GB, other cards should work but are untested.
- Qwen3-TTS for the narrator and Stable Audio 3 for the music, both under "Models". You can also read the lines yourself and leave
  the music out, then you need neither.
- About 1 GB of free disk space per minute of film.
- This folder. It is part of the source code: on the project page "Code", then "Download ZIP".

## Try the example

Start NVAI-open, right-click into this folder, choose "Open in Terminal" and type:

```
.\tutorial new    C:\Tutorials\first
.\tutorial record C:\Tutorials\first
.\tutorial speak  C:\Tutorials\first
.\tutorial clips  C:\Tutorials\first
.\tutorial film   C:\Tutorials\first
```

After three to four minutes a film of just under 20 seconds lies in `C:\Tutorials\first\film`, together with its subtitles and contact sheets.

<details><summary>Measured times of the example (RTX 5060 Ti 16 GB)</summary>

| Step | Time |
|---|---|
| `record`, 66 pictures | 29 s |
| `speak`, 4 lines, voice from a description (with loading the model) | 34 s |
| `speak`, your own voice with its accent (Qwen3-TTS) | 38 s for the first line, then about 3 s each |
| `speak`, your own voice without the accent (Chatterbox): three attempts per line, the best one is kept | 58 s for the first line, then 12 to 17 s each |
| `clips` | 11 s |
| `film`, with new music | 1:50 min |

</details>

## Your own tutorial, step by step

**1. The lines.** Write them into `tutorial.json`, one short sentence or two per line. There you also choose:

| Entry | What it does |
|---|---|
| `"voice": {"description": "A calm, friendly narrator …"}` | a voice from a description; the first line sets it for all others |
| `"voice": {"recording": "me.wav", "text": "word for word what is said in it", "accent": "keep"}` | your own voice from a recording of 10 to 20 seconds. `"keep"` sounds most like you, `"remove"` takes the accent away and needs Chatterbox |
| `"voice": null` | you read the lines yourself: `voice\01.wav`, `voice\02.wav` … |
| `"music"` | a sentence for the music model, a file in the work folder, or empty |
| `"link"` | appears in white on black during the last line, or empty. `c.link = 5.6` in `clips.py` sets the second, so the line can begin with a picture |
| `"private"`, `"allowed"` | words that must never be in a picture, and words that may be, see below |
| `"say": {"NVAI-open": "NV AI open"}` | how the voice should say a word that it otherwise spells out; clips and subtitles keep your spelling |
| `"language"`, `"interface"` | language of the voice, and of the app if it should differ |
| `"microphone"` | a sound file the app hears instead of a microphone |

**2. The project.** The tool records a second NVAI-open that is completely empty at first. `.\tutorial open <folder>` opens it, so
you can prepare a project by hand, or load a package from your own Studio ("Import project …").

**3. The pictures.** `shots.py` says what is clicked and when a picture is taken. Every function can be repeated alone:
`.\tutorial record <folder> text`. Look at the pictures in `shots` before you go on.

**4. The voice.** `.\tutorial speak <folder>` puts every line into your Studio as a scene. Listen to them there. Not happy with line 3?
`.\tutorial speak <folder> 3`, or choose another take in the Studio and run `speak` once more.

**5. The clips.** `clips.py` says what is seen during each line. `line.at("write")` is the second at which the narrator says
"write". `.\tutorial clips <folder> 3 --sheet` shows line 3 as a contact sheet within a second or two. If the film itself should make a
sound, a knock at the door for example: `c.sound(line.at("door"), "knock.wav", gain_db=-6)`.

**6. The film.** `.\tutorial film <folder>` lays clips, voice, music and link into the edit, makes every line equally loud and exports.
In the end it makes contact sheets of the whole film and of every joint. Look at them, and listen to the film once. If you change
the cut in the Studio afterwards, export it there: `film` would start it over, and says so before it does.

For a written guide, `.\tutorial pictures <folder>` makes cut-outs with green numbers from the same pictures (`pictures.py`), and
`check_labels.py` finds buttons that are called differently in the app.

## Privacy

A tutorial goes out into the world, so the tool is careful by itself:

- **Your own NVAI-open is never recorded.** The second one gets an empty data folder inside the work folder. Your projects, history,
  character cards and recordings are not in there; it only uses the same program and models. If the address it needs already
  belongs to another NVAI-open, the tool stops.
- **The browser is a fresh one**, without accounts, bookmarks or history. It cannot reach the internet, and its profile is deleted at
  the end.
- **Every picture is checked first.** If your Windows user name, the name of your computer, a folder of your account, an e-mail
  address, an address in your home network, an access token, the name of a LoRA you added yourself or a word from your `"private"`
  list is visible, no picture is taken, and the tool tells you what and where. Is your user name an everyday word? Put it into
  `"allowed"`.
- **The finished file is checked too**, with its hidden details and the subtitles.
- **Keep the work folder to yourself.** It holds the data of the copy and your voice. The tool does not accept a folder inside the
  program, so it cannot end up in a repository by accident.

No program can judge faces, pictures and voices for you. Only show and use people who agreed to it, and look at the contact sheets
before you upload anything.

## What makes a tutorial pleasant

- Show the whole app while you explain how something is built, so everybody knows where you are. Move in once, slowly, then let
  the picture rest.
- Show a thing at the moment you name it.
- One thing per sentence. Short sentences also sound better.
- No captions and arrows: pointer and voice are enough.
- Hard cuts between scenes of a film. Soft ones mix two pictures into a blurry one.

## When something does not work

| Message | What helps |
|---|---|
| `Not found in the app: '…'` | The button is called differently or is not visible yet. Take a picture just before and look at it. |
| `No picture '…', this must not be in it` | Close or hide what is named there: `await b.hide("…")` |
| `Line 3 has no word '…'` | The word in `clips.py` is no longer in the sentence. |
| `Port 8122 belongs to another NVAI-open` | A second one is still running. Close it first. |
| `The second NVAI-open did not start` | The reason is at the end of `server.log` in the work folder. |

<details><summary>How it knows when a word is spoken</summary>

It compares the pauses of the recording with the full stops and commas of the sentence and shares the time in between by the length
of the words. This needs no speech model. Against an exact alignment of twelve lines (330 English words) it was 0.07 seconds off
on average, 96 % of the words within 0.2 seconds, never more than 0.34. It works for languages that put spaces between their words.

</details>
