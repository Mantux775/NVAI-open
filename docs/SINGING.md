# A song in your own voice

*Deutsch: [de/GESANG.md](de/GESANG.md)*

Give NVAI-open a song and a short recording of your voice, and you sing it: melody, lyrics, phrasing and backing stay
as they were, only the voice changes. You do not have to be able to sing, a spoken recording is enough. Song and voice
stay on your computer.

![The Singing tab: a song, a section of 30 seconds, your voice, the pitch and the mix](images/singing-tab.jpg)

It does not write songs. There has to be a song with singing in it, for example one of your own or one whose rights you
have.

## Step by step

1. **Generate → Singing.** The first time the tab offers the model, 2.1 GB in one download: the part that sings and the
   part that separates vocals and backing.
2. **Song:** choose it from the history or upload it. For a first try switch on "Only a section" and take 30 seconds
   with singing in them.
3. **Who sings:** one of "My voices", a new recording through the microphone, or a file. 10 to 20 seconds, one person, a
   quiet room.
4. **Voice pitch:** "As in the song" keeps the original pitch. If the song is far from your voice, try an octave lower or
   higher; "Automatic" picks the closest one.
5. **Sing it.** Afterwards switch between the new version and the original; the switch stays at the same place in the
   song.
6. **Mix:** voice too quiet, too much echo? Change "Voice louder or quieter" and "Room and echo" and press "Sing it"
   again. The voice is not rendered anew, so this takes seconds.

![The result: the new version, the comparison with the original and the download](images/singing-result.jpg)

## Tips

- **One lead voice** works best. Choirs, second voices and heavy effects on the voice come out unclean.
- **A line sounds odd:** try the other pitch. Low endings suffer when a song is far below your voice, high notes when it
  is far above.
- **The file is vocals only:** tick "The file is vocals only, without music"; nothing is separated then, and the result
  has no backing.
- **Your own mix:** "Also store voice and backing separately" gives you both as files.
- **In the Studio:** choose a project and the song lands in its folder. It goes onto a sound track like any other, also as
  the song of a [music video](MUSIC_VIDEO.md); with a character in your likeness the lips follow your voice.

## Time and graphics card

Measured on an RTX 5060 Ti 16 GB:

| What | Time |
|---|---|
| 30 seconds of a song | about 110 s |
| 2:33 min, a whole song | about 6.5 min |
| the same with "Quick listen" (one pass instead of six) | a good 2 min |
| another voice for the 30 seconds (separation is kept) | about 85 s |
| only loudness or room changed, 30 seconds | about 8 s |

Everything runs through Vulkan on every card NVAI-open supports, NVIDIA, AMD Radeon and Intel, and needs about 3 GB of
free graphics memory for 30 seconds and 5 GB for 2.5 minutes; with less, NVAI-open cuts the song at quiet places and
joins it again.

## How it works

1. Mel-Band RoFormer separates vocals and backing.
2. Reverb and echo come off the vocals, otherwise the new voice would sing them too.
3. SoulX-Singer gives the vocals the sound of your voice, six times with different seeds.
4. For every line NVAI-open keeps the pass that follows the melody most cleanly.
5. The new voice is mixed with the backing and gets some room; the song ends up as loud as before.

Checked with one English song. The maker of SoulX-Singer names Chinese, English and Cantonese; other languages may work,
listen to the result.

## Rights

Use only your own voice or that of someone who agreed. You may publish the result only with the rights to the song, and
label it as made with AI.

## For agents and programs

MCP: `sing_with_voice(song_asset_id, voice_asset_id, start_s=…, end_s=…)`, with `song_path` and `voice_path` for local
files. REST:

```bash
curl -X POST http://127.0.0.1:8100/api/generate/singing -H "Content-Type: application/json" -d '{
  "song_asset_id": "<song>", "voice_asset_id": "<recording>", "start_s": 60, "end_s": 90}'
```

Further options: `pitch` ("original", "octave_down", "octave_up", "auto"), `quality` ("best" or "fast"), `voice_db` (−9 to 9),
`room` (0 to 2), `vocals_only`, `stems`, `project_id`. `GET /api/singing` says what is still missing, `POST
/api/singing/setup` loads it.

## Licenses

SoulX-Singer by Soul AI Lab (Apache-2.0), run through audio.cpp (Apache-2.0); Mel-Band RoFormer by Kimberley Jensen (MIT).
