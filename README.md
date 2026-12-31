<h1 align="center">NVAI-open</h1>

<p align="center"><b>Privacy first: a studio for films, images, voices, music and 3D models<br>that runs on your own computer.</b></p>

<p align="center">What you make stays with you: no cloud, no subscription, no credits. Your own graphics card does the work. The interface feels familiar, like a video editor you already know: media on the left, preview in the middle, timeline below. It was built with <a href="docs/AGENTS_MCP.md">AI agents</a> in mind from the very start, and the Studio stands on an MCP core.</p>

<p align="center">I vibe-coded it for my own projects, now it's yours too: free and open source (MIT), for NVIDIA, AMD Radeon, Intel Arc and Mac.</p>

<p align="center"><a href="#download"><b>Download</b></a> · <a href="docs/tutorials/README.md">Tutorials</a>&nbsp;<a href="docs/tutorials/README.md"><img src="docs/images/tutorials-new.svg" height="16" alt="18" title="18 tutorials"></a> · <a href="#what-you-can-do">What it does</a> · <a href="#whats-new">What's new</a> · <a href="#more">Docs</a> · <a href="#videos">Videos</a> · <a href="#deutsch">Deutsch</a></p>

**Version 1.14.0 is here, for Windows and Mac:** write one sentence about your idea, and the assistant fills in the scenes and writes out what moves in them. **ComfyUI 0.50 is a huge step:** MiniMax H3 takes **43% less time** than in ComfyUI 0.46 and makes much longer clips, **10 seconds in one piece** on a card with 16 GB. LongCat and LTX-2.5 now use Spark by themselves: LongCat takes **over 40% less time**, LTX-2.5 in 1080p **10 to 13% less** for 5 seconds. For 8 seconds in one piece it takes **6 instead of 24 minutes**, because without Spark they don't fit into 16 GB (my times on an RTX 5060 Ti, [release notes](https://github.com/Mantux775/NVAI-open/releases/tag/v1.14.0)).

## Download

| | |
|---|---|
| Windows 10/11, NVIDIA, AMD Radeon or Intel | [NVAI-open-Setup-1.14.0.exe](https://github.com/Mantux775/NVAI-open/releases/download/v1.14.0/NVAI-open-Setup-1.14.0.exe) |
| macOS 15+ on Apple Silicon, signed and notarized | [NVAI-open-1.14.0.dmg](https://github.com/Mantux775/NVAI-open/releases/download/v1.14.0/NVAI-open-1.14.0.dmg) |

### New here? The [tutorials](docs/tutorials/README.md) show you every step, with short videos and many pictures.

The Windows setup is not code-signed: if Windows shows "Windows protected your PC", click "More info", then "Run anyway". [Installation details](docs/INSTALL.md) · [Requirements](#requirements) · [All releases](https://github.com/Mantux775/NVAI-open/releases)

## What you can do

![The Studio with the animated film "The Storybook": media on the left, the monitor in the middle, on the right the project with its style and the character cards, below the composition and the edit](docs/images/studio-animated-film.jpg)

<p align="center"><b><a href="docs/ANIMATED_FILM.md">Guide: from photos to an animated film</a> · <a href="docs/videos/animated-film.mp4">Watch the film</a></b> (14 s, with narrator and music)</p>
<p align="center"><sub>The Studio with a film made from three photos. NVAI-open guides you from the idea to the finished file: every button names the next step and how long it takes.</sub></p>

<details><summary><kbd>&nbsp;Features&nbsp;▾&nbsp;</kbd></summary>

Everything here runs on your own computer, and most of it has a [tutorial](docs/tutorials/README.md) with a short video.

<table>
<tr><th colspan="3" align="left">Your film</th></tr>
<tr>
<td width="33%" valign="top"><a href="docs/tutorials/assistant.md"><img src="docs/images/feature-assistant.jpg" width="280" alt="A butterfly made of light flies out of an old open book"></a><br><b><a href="docs/tutorials/assistant.md">From one sentence to a film</a></b><br>You write one sentence, the assistant suggests the scenes, the voice and the music. You decide.</td>
<td width="33%" valign="top"><a href="docs/CHARACTER_CARDS.md"><img src="docs/images/feature-cards.jpg" width="280" alt="The character card of a grandmother in a red cardigan: close-up, front and back"></a><br><b><a href="docs/CHARACTER_CARDS.md">The same person in every scene</a></b><br>A character card keeps the face, the clothes and every view, so people look the same from shot to shot.</td>
<td width="33%" valign="top"><a href="docs/ANIMATED_FILM.md"><img src="docs/images/feature-photos.jpg" width="280" alt="A photo of a girl, the same girl as an animated character, and in the film"></a><br><b><a href="docs/ANIMATED_FILM.md">Your photos as an animated film</a></b><br>One photo per person, twelve styles, and your family plays the story.</td>
</tr>
<tr>
<td width="33%" valign="top"><a href="docs/MUSIC_VIDEO.md"><img src="docs/images/feature-music-video.jpg" width="280" alt="A rusty car races through the desert, a convoy behind it"></a><br><b><a href="docs/MUSIC_VIDEO.md">A music video to your song</a></b><br>The cuts sit on the beat, and the singer's lips follow the real vocals.</td>
<td width="33%" valign="top"><a href="docs/BLOCKING.md"><img src="docs/images/feature-blocking.jpg" width="280" alt="Grey figures in a grey street from Blender, next to it the finished film shot"></a><br><b><a href="docs/BLOCKING.md">The camera from Blender</a></b><br>A grey animation sets the camera and the motion, MiniMax H3 turns it into the shot.</td>
<td width="33%" valign="top"><a href="docs/tutorials/share.md"><img src="docs/images/feature-share.jpg" width="280" alt="Three upright versions of an animated film, as on a phone"></a><br><b><a href="docs/tutorials/share.md">Ready to share</a></b><br>Upright versions for TikTok, Instagram and Facebook, with subtitles and a text for the post.</td>
</tr>
<tr><th colspan="3" align="left">Your clips</th></tr>
<tr>
<td width="33%" valign="top"><a href="docs/PHOTO_TO_VIDEO.md"><img src="docs/images/feature-video.jpg" width="280" alt="A ship captain in a storm calls out his line"></a><br><b><a href="docs/PHOTO_TO_VIDEO.md">Video with sound</a></b><br>LTX-2.5 makes picture, speech and sounds in one go, in 1080p. MiniMax H3 and Wan 2.2 are there too.</td>
<td width="33%" valign="top"><a href="docs/TALKING_PHOTO.md"><img src="docs/images/feature-speak.jpg" width="280" alt="A baker in a white apron speaks into the camera"></a><br><b><a href="docs/TALKING_PHOTO.md">Someone speaks your line</a></b><br>A picture and a recording are enough: LongCat moves lips, face and hands to the voice.</td>
<td width="33%" valign="top"><a href="docs/VIDEO_SWAP.md"><img src="docs/images/feature-swap.jpg" width="280" alt="The same dance twice: a dad in a grey sweater, then in a red one with a reindeer"></a><br><b><a href="docs/VIDEO_SWAP.md">Change a finished clip</a></b><br>Another sweater, another pose, another person. The movement, the camera and the sound stay.</td>
</tr>
<tr>
<td width="33%" valign="top"><a href="docs/tutorials/clip-goes-wrong.md"><img src="docs/images/feature-fix.jpg" width="280" alt="The face of a girl, soft on the left, clear on the right"></a><br><b><a href="docs/tutorials/clip-goes-wrong.md">When a clip goes wrong</a></b><br>The Studio checks every new clip, and you fix it right there: a new face, a wider picture, a new take.</td>
<td width="33%" valign="top"><a href="docs/tutorials/lettering.md"><img src="docs/images/feature-lettering.jpg" width="280" alt="A cookie tin with clearly readable lettering"></a><br><b><a href="docs/tutorials/lettering.md">Lettering that stays readable</a></b><br>The real print of your package goes back into the video, even when the camera moves.</td>
<td width="33%" valign="top"><a href="docs/GREENSCREEN.md"><img src="docs/images/feature-green-screen.jpg" width="280" alt="A singer in front of a green screen, and on a stage"></a><br><b><a href="docs/GREENSCREEN.md">Green screen</a></b><br>You stand wherever you like, in the light of that place. No AI touches the face.</td>
</tr>
<tr><th colspan="3" align="left">Pictures and 3D</th></tr>
<tr>
<td width="33%" valign="top"><a href="docs/MODELS.md#images"><img src="docs/images/feature-images.jpg" width="280" alt="An astronaut, a travel poster of Lisbon and a hiker"></a><br><b><a href="docs/MODELS.md#images">Images</a></b><br>FLUX 3, Qwen-Image-2512, Krea 2, MOSS-Image and many more, each with its best settings.</td>
<td width="33%" valign="top"><a href="docs/MODELS.md#fill-and-extend"><img src="docs/images/feature-extend.jpg" width="280" alt="A lion in the savanna; a frame shows the original picture, everything around it is new"></a><br><b><a href="docs/MODELS.md#fill-and-extend">Extend, fill, change</a></b><br>Show more of a picture, take something out, or say in one sentence what should be different.</td>
<td width="33%" valign="top"><a href="docs/tutorials/old-photos.md"><img src="docs/images/feature-old-photos.jpg" width="280" alt="An old scratched photo of a woman with cookies, and the restored one in color"></a><br><b><a href="docs/tutorials/old-photos.md">Old photos</a></b><br>Scratches, tears and stains go, and black and white turns into color.</td>
</tr>
<tr>
<td width="33%" valign="top"><a href="docs/tutorials/photo-alive.md"><img src="docs/images/feature-photo-alive.jpg" width="280" alt="A young woman in an old kitchen smiles and holds a plate of cookies"></a><br><b><a href="docs/tutorials/photo-alive.md">A photo comes to life</a></b><br>The curtain sways, she looks up and smiles: a few seconds from one single picture.</td>
<td width="33%" valign="top"><a href="docs/LORAS.md"><img src="docs/images/feature-loras.jpg" width="280" alt="The same lighthouse as a photo, a watercolor and a woodcut"></a><br><b><a href="docs/LORAS.md">Your own look</a></b><br>Add LoRAs from Hugging Face or Civitai, or train your own character or style.</td>
<td width="33%" valign="top"><a href="docs/MODELS.md#3d"><img src="docs/images/feature-3d.jpg" width="280" alt="A picture of a wooden crate, next to it the 3D model"></a><br><b><a href="docs/MODELS.md#3d">3D models</a></b><br>One picture becomes a GLB model for Unity, Blender or any engine, with textures through TRELLIS.2.</td>
</tr>
<tr><th colspan="3" align="left">Voice, music and sounds</th></tr>
<tr>
<td width="33%" valign="top"><a href="docs/tutorials/your-voice.md"><img src="docs/images/feature-voice.jpg" width="280" alt="A mother reads to her two children from an old book"></a><br><b><a href="docs/tutorials/your-voice.md">Your own voice</a></b><br>Read a short text aloud once, and every line of your film sounds like you, in 22 languages.</td>
<td width="33%" valign="top"><a href="docs/SINGING.md"><img src="docs/images/feature-singing.jpg" width="280" alt="A dad sings into a wooden spoon in the kitchen"></a><br><b><a href="docs/SINGING.md">Sing it yourself</a></b><br>A short spoken recording is enough, and the song is sung again in your voice.</td>
<td width="33%" valign="top"><a href="docs/tutorials/music-and-sounds.md"><img src="docs/images/feature-music.jpg" width="280" alt="Two children look into a glowing book, golden sparks rise"></a><br><b><a href="docs/tutorials/music-and-sounds.md">Music and sounds</a></b><br>One sentence gives you instrumental music up to five minutes long, or a door that creaks.</td>
</tr>
<tr><th colspan="3" align="left">The way you like it</th></tr>
<tr>
<td width="33%" valign="top"><a href="docs/CARDS.md"><img src="docs/images/feature-graphics-card.jpg" width="280" alt="A woman in a green hoodie next to her computer with green fans"></a><br><b><a href="docs/CARDS.md">Your graphics card</a></b><br>NVIDIA, AMD Radeon with ROCm, Intel Arc and older cards with Vulkan, and Macs. On RTX cards MiniMax H3 takes <a href="docs/MINIMAX_QUALITY.md">about half the time</a>.</td>
<td width="33%" valign="top"><a href="docs/tutorials/remote-gpu.md"><img src="docs/images/feature-remote-gpu.jpg" width="280" alt="The menu with the choice between this PC and a rented server"></a><br><b><a href="docs/tutorials/remote-gpu.md">Remote GPU</a></b><br>For a project your own card cannot manage, rent one by the hour. The app and your projects stay on your PC.</td>
<td width="33%" valign="top"><a href="docs/tutorials/agent.md"><img src="docs/images/feature-agent.jpg" width="280" alt="A snowman with a red hat looks at a robin on his arm"></a><br><b><a href="docs/tutorials/agent.md">An AI agent at your side</a></b><br>Claude Code or another agent makes pictures, sounds or a whole little film for you.</td>
</tr>
</table>

Also inside: [audio clean-up and audio forensics](docs/AUDIO.md) for recordings of many hours, an [add-on for the photo editor PhotoCraft](#mac-app-photocraft-add-on), [uncensored models without a filter of its own](#graphics-cards-and-uncensored-models) (you are responsible for what you make), and an interface in five languages.

</details>

### From a portrait to a video

<p align="center"><img src="docs/images/photo-to-video-captain.webp" width="420" alt="A generated photo becomes a ship captain in a storm who says his line"></p>
<p align="center"><sub>Made with NVAI-open: a generated photo becomes a ship captain who speaks in a storm. <a href="docs/videos/photo-to-video-captain.mp4">With sound</a></sub></p>

![A photo, the start image from FLUX 3 and two frames of the video from LTX-2.5](docs/images/photo-to-video-captain.jpg)

<details><summary><kbd>&nbsp;How it works&nbsp;▾&nbsp;</kbd></summary>

1. **Generate → Image:** create a portrait, or use a photo of someone who agreed to it.
2. **Video from it:** under the finished portrait, "▶ Video from it" makes it the start image of a video.
3. **Person from a photo:** crop the photo to head and shoulders ("Crop" shows an outline), describe the role. FLUX 3 keeps the face and makes four start images; pick the one that looks most alike. New attempts always start from the photo.
4. **Prompt:** describe what moves, what the camera does and what the person says. LTX-2.5 makes the video with speech and sound.
5. **Keep the face:** since 1.6.1 the face no longer jumps in the middle of the clip, and in the captain test (1920 × 1088, three seeds) it stayed the same with the start image alone. If the camera must not move at all, choose the way "Loop" (still camera) or "Start and end"; the price: water and smoke stand still too.

</details>

Step by step with screenshots: [docs/PHOTO_TO_VIDEO.md](docs/PHOTO_TO_VIDEO.md)

### From photos to an animated film

One photo per person becomes a 3D animated character you still recognize, and the characters act in a small film with a narrator and music. In "The Storybook" a mother reads to her two children, and the old book begins to glow.

![Three photos, the three characters made from them and four pictures of the film](docs/images/animated-film-chain.jpg)

<p align="center"><img src="docs/images/animated-film.gif" width="480" alt="The film: the mother reads, the book glows, a castle of light, all three asleep"></p>
<p align="center"><sub>14 seconds, production time 1 hour 10 minutes in the Studio on an RTX 5060 Ti: <a href="docs/videos/animated-film.mp4">with narrator and music</a>. The photos are generated too, this family does not exist.</sub></p>

Choose one of twelve styles for the project, make a card per person from a photo, write the scenes, check everything as a draft, then render it in 1080p. Step by step with screenshots, times and tips for a laptop: [docs/ANIMATED_FILM.md](docs/ANIMATED_FILM.md)

### From a grey blocking to a film shot

A rough grey animation from Blender sets the camera and the motion, one character sheet per person sets who is seen, and MiniMax H3 turns it into the shot. The blocking on the left, the result on the right.

<p align="center"><img src="docs/images/folding-city.webp" width="100%" alt="Left the grey blocking from Blender, right MiniMax H3: a couple walks down a Paris street that rolls up and hangs upside down above them"></p>

Choose Generate → Blocking: it sets up MiniMax H3 Reference and leads through the model, the blocking (an example and a Blender script are included), the character sheets and the prompt; in the Studio the same guide is the fold "Blocking" of every video scene. "＋ Create character sheet" paints the people with clean eyes in every view. MiniMax H3 needs its own license in the EU, the UK, South Korea and the USA. The Blender script and file, the prompt and the times: [From a grey blocking to a film shot](docs/BLOCKING.md); how the example was made: [Folding City](docs/FOLDING_CITY.md).

### A music video, made in the Studio

<p align="center"><a href="https://www.youtube.com/watch?v=lEfmMvQorj8"><img src="docs/images/hanging-eleven.webp" width="100%" alt="Seconds 15 to 21 of the music video Hanging Eleven: a rusty car flees from a pack of vehicles through the desert, something explodes behind it, the driver leans out of the window and sings while his scarf flutters, two pursuers shout on a truck bed next to a burning barrel"></a></p>
<p align="center"><sub>Seconds 15 to 21, clips made with MiniMax H3 · <a href="https://www.youtube.com/watch?v=lEfmMvQorj8">watch the whole preview on YouTube</a> (work in progress)</sub></p>

"Hanging Eleven" is a 59-second music video I'm building in the Studio, all of it on my own PC with an RTX 5060 Ti: 43 shots cut to the bars of the song, the lips of the singer follow the vocals, and every person and vehicle stays the same from shot to shot because each one has a character sheet. The preview on YouTube is still work in progress. How it is made, step by step: [Making-of: a music video to your song](docs/MUSIC_VIDEO.md).

<details><summary><kbd>&nbsp;How it was made&nbsp;▾&nbsp;</kbd></summary>

- **Two versions:** the points below and the moving picture above are version 1 with LTX-2.5. Version 2, the one behind the link, keeps the cut and most of the start images; its video comes from MiniMax H3 with tela in two passes (1280 × 704, then NVIDIA's refiner at 1920 × 1056), about 6:24 minutes per 5-second clip on the RTX 5060 Ti.
- **Song and grid:** the song lies on A1, the Studio measured tempo and bars and separated the vocals once; every shot starts on the bar grid.
- **Character sheets first:** 19 cards (6 people, 4 props, 9 vehicles). Every start image is built from the cards of what is whole in the shot, and I picked each one on a selection page before any video was made.
- **Lip sync:** "♪ To the song" gives LTX-2.5 the song at the place of the scene; lips, hands and motion follow it.
- **Video:** LTX-2.5 in DFR at 1920 × 1088, start image compression 33, a lead-in the edit skips; faces with at least 70 px between the eyes, "Recompute face" where they came out small.
- **Models:** LTX-2.5 for all 42 video shots with sound; start images from FLUX 3 Image Klein (most), Qwen-Image-2512 (three) and MiniMax H3-Image (two); SeedVR2 for sharpening.
- **Next:** a 9:16 version for Shorts, cut from the approved start images instead of making them anew.

Music: "Hanging Eleven" by echo_orbit (ccmixter.org/files/echo_orbit/65668), remix of "Hanging Eleven" by Kara Square feat. Blue Wave Theory, licensed under CC BY 3.0.

</details>

### Consistency with character sheets

The quickest way to good videos with the same people and vehicles in every shot: make a character sheet first, then build every start image from it.

<p align="center"><img src="docs/images/character-card-singer.jpg" width="100%" alt="The character card of the singer from the music video: close-up, front, three-quarter, profile and back view side by side, all the same size"></p>
<p align="center"><sub>The card of the singer in the music video I'm building right now: close-up, three-quarter, profile and back, each view painted on its own from the chosen main image.</sub></p>

<details><summary><kbd>&nbsp;How it works&nbsp;▾&nbsp;</kbd></summary>

1. **Generate → Character sheets:** one card per character, vehicle or prop in your Studio project. Put every feature into the description once (for a vehicle the side of the steering wheel, a mesh guard, a scoop …). Choose the main image, then each view is painted on its own with it as the reference; small faces are recomputed from the close-up by themselves.
2. **Generate → Image:** choose the project under "Save to", then click the cards in "Characters from the project" and the views that fit the camera. They go in first as reference images, one click puts "The person from the first image: …" into the prompt, and the project's video format is ready as a size. Then describe the shot: the moment just before the action, the driving direction, which side is seen.
3. **▶ Video from it:** LTX-2.5 makes the shot with sound, and the take check measures motion and faces before you choose. MiniMax H3 takes the composed sheet as `<Picture 1>`.

</details>

Never paint all views in one picture: there the heads came out 90 to 140 px tall and lost their pupils. Details, with the music video as the example and LoRAs as the alternative: [Character cards](docs/CHARACTER_CARDS.md).

### Remote GPU

<p align="center"><img src="docs/images/remote-gpu.jpg" width="100%" alt="Remote GPU in NVAI-open: at the top the choice between this PC and a rented server, below it the test image the server has just computed"></p>
<p align="center"><sub>Models → Remote GPU: one button sets up the rented server, downloads the models and computes a test image.</sub></p>

Your own computer does the work, and that stays the default. But sometimes a project grows bigger than your graphics card. Then you rent a strong one for a few hours and finish your film after all. It also helps if your PC has no strong card, and you still keep full control: you choose the provider, the card and the models, and you work in the same Studio as always.

**Why it is still private:** there is no NVAI-open cloud in between, and nothing goes to me. Your PC talks through an encrypted connection to a server that you rented yourself. The app, your projects and all results stay on your PC; the server only gets what a job needs, and after the job it is deleted there. What remains is the provider: whoever runs the machine could technically look inside. So the app tells you what to check before you rent.

**What it costs:** I tested it with an RTX 4080 SUPER for €0.64 per hour; 5 seconds of 1080p video with sound took 108 seconds there. NVAI-open shows the costs and reminds you when nothing computes there; at Trooper.AI you start and stop the server with one click. No provider sponsors this.

[Tutorial with video](docs/tutorials/remote-gpu.md) · every detail with screenshots: [docs/REMOTE_GPU.md](docs/REMOTE_GPU.md)

## What's new

December 2026: NVAI-open 1.14.0 for Windows and Mac ([release notes](https://github.com/Mantux775/NVAI-open/releases/tag/v1.14.0))

- **Less waiting** (1.14.0): LTX-2.5 and LongCat use Spark by themselves. On an RTX 5060 Ti 8 seconds in 1080p take 6:13 instead of 24 minutes, 6 seconds of speech about 10 instead of 18. [Settings](docs/SETTINGS.md#video)
- **Music videos in time** (1.14.0): whoever plays along to your song is on the beat much more often, in 8 of 12 drafts instead of none of 5. [Music video](docs/MUSIC_VIDEO.md)
- **10 seconds in one piece** (1.13.0): a calm close-up from MiniMax H3 runs up to 10 seconds in 1080p, without a cut and without a jump. An RTX 5060 Ti takes under 14 minutes. [How it works](docs/MINIMAX_QUALITY.md#best-picture-start-image-and-two-passes)
- **Change things in a finished clip** (1.12.4): give somebody a new sweater, and the room, the camera and the face stay your real clip, up to 5 seconds in 1080p. A new pose now holds to the end. [How it works](docs/VIDEO_SWAP.md)
<details><summary><kbd>&nbsp;Read more&nbsp;▾&nbsp;</kbd></summary>

- **The preview sounds like the film** (1.14.0): in the Studio the music now drops under the voice while you listen, and effects stay under the music, just like in the exported film. [Studio](docs/STUDIO.md#project-settings)
- **The assistant suggests the scenes** (1.12.1): one idea is enough. Before the videos it looks at your start images and writes out what moves in them, so small subjects no longer just sit there. [Tutorial with video](docs/tutorials/assistant.md)
- **Rent a stronger card** (1.12.0): for the big project a rented server computes, the app and your projects stay on your PC. One button sets it up, and since 1.12.3 two computers can share it. Stopping it is always your click. [Remote GPU](docs/REMOTE_GPU.md)
- **Someone speaks your recording** (1.12.0): LongCat moves lips, face and hands to a voice. In my test the mouth was closer to the filmed one than with LTX-2.5. Since 1.14.0 it no longer misses the first word. [How it works](docs/MODELS.md#longcat-video-avatar-16-someone-speaks-your-recording)
- **Codex and Gemini as well** (1.13.0): "Models → AI agents (MCP)" has the command for Claude Code, Codex and Gemini CLI, ready to copy. [For AI agents](docs/AGENTS_MCP.md)
- **Cleaner faces, pictures and labels** (1.12.4): "Recompute face" follows blinking and a camera that comes closer, "Extend picture" no longer doubles heads at the seam, "Restore print" finds a light product by itself. [Eyes and mouths](docs/EYE_CORRECTION.md)
- **A song in your own voice** (1.11.0): choose a song and a short recording of you speaking; melody, lyrics and backing stay. 30 seconds take about two minutes. [Step by step](docs/SINGING.md)
- **Better speaking faces** (1.11.0): the lips follow the sound you give more closely, and "Recompute face with sound" draws the mouth anew, with clean teeth. [Eyes and mouths](docs/EYE_CORRECTION.md)
- **Pictures in the shape you need** (1.11.0): "Extend picture" fills a portrait photo up to the format of your film, "Structure from a template" takes over a pose, a sketch or a depth map. [Studio](docs/STUDIO.md#extend-a-picture)
- **Your voices and cards stay with you** (1.11.0): recorded voices stand under "My voices" in every project, and a deleted character card can be brought back for a day. [Character cards](docs/CHARACTER_CARDS.md)
- **Your own voice as the narrator** (1.10.1): "record it yourself" shows you a text to read aloud, in 22 languages. After that every line sounds like you, with your accent or without it. [Tutorial with video](docs/tutorials/your-voice.md)
- **The next scene in the same room** (1.10.1): one tick, and the start image goes on from the last picture. Room, people and light stay, only who is new joins them. [Tutorial with video](docs/tutorials/scenes.md)
- **The real print back on a product** (1.10.1): label and logo sit right in all ten shots of our test clip, after under 2 instead of 13 minutes, on the processor alone. [Tutorial with video](docs/tutorials/lettering.md)
- **Tutorials:** eighteen short videos, each with a page full of pictures. New: sound, picture and video on Generate, saving a clip, changing a finished one, readable lettering, a photo that moves, your own voice, music, and an AI agent. More will follow. [Start here](docs/tutorials/README.md)
- **The draft becomes the clip** (1.10.0): "⇧ Final" goes on from the draft, so motion, lips and sound stay the same and only the picture gets sharp. LTX-2.5 and MiniMax H3. [Studio](docs/STUDIO.md#project-settings)

Older ones: [all releases](https://github.com/Mantux775/NVAI-open/releases)

</details>

**Deutsch:** [Was gibt's Neues?](#was-gibts-neues) (Neuigkeiten im deutschen Teil)

---

<a name="english"></a>

## About this project

Hi! I vibe-coded this app because I needed it myself: images, sounds and 3D models for my game projects, without paying per picture or sending everything to the cloud.

It started without any interface. It was only an MCP server, so that an AI agent could make game assets for me on my own graphics card. Bit by bit the MCP server got its workflows for ComfyUI, and with them my measurements of what really works. Then came an interface of its own, and after that the Studio. All of it still stands on the MCP server and on being steered by agents: almost everything you can click, an agent can do too.

Now I'm sharing it. Everything runs on your own graphics card, and nothing leaves your computer.

It is tested on my own hardware: Windows with an RTX 5060 Ti (16 GB) and 64 GB of DDR4-3600 RAM, and a Mac mini M1 (8 GB). AMD testing is coming along: reports from Radeon RX 580, RX 5700 XT and RX 9060 XT owners led to fixes, and [which models run on which card](docs/CARDS.md) shows what I measured for Radeon and Intel cards. Feedback is very welcome as an [issue](https://github.com/Mantux775/NVAI-open/issues), easiest with "Report a problem" in the app, which attaches an anonymized report. I have a full-time job, so answers can take a while. All apps are in English and German, the Windows interface also in Chinese, French and Turkish.

### Eyes in small faces

When a person is small in the picture (from the knees up or a whole figure), video models draw the eyes as blurry holes: MiniMax H3 turns 32 × 32 pixels into one unit, so in 1344 × 768 a face of about 105 px is only three units tall and an eye smaller than one. The pupils were gone from the first frame on, with every seed.

1. **Closer framing:** from the waist up the face has 250 px and more. NVAI measures the distance between the eyes in every new image and warns below 40 px: such a face fell apart in the video as soon as the head moved, from about 70 px it held even while singing; such a still is better made again closer than recomputed.
2. **Judge eyes at the final size:** at 1920 × 1088 the pupils stayed in our test. "Draft first" shows the motion quickly, "⇧ Final" then turns the same clip into 1080p; faces only become sharp there.
3. **Recompute the face:** "☺ Recompute face" under a result (Generate) or under the takes of a scene (Studio) redraws the face from the original photo with FLUX 3 and lays it onto the moving head in every frame, about 75 s for 3 s of video. For clips without speech: mouth and eyelids no longer move afterwards. With speech, "☺ Recompute face with sound" redraws only the mouth to the clip's own sound, against mushy teeth: about 2.5 min for 5 s.

![Before and after: a small face from a 1280 × 704 video by LTX-2.5, recomputed from the photo (invented person, RTX 5060 Ti)](docs/images/face-recompute.jpg)

Upscaling or another seed does not help. More, with a step-by-step guide for a video in which one person changes roles: [docs/EYE_CORRECTION.md](docs/EYE_CORRECTION.md)

### Claude Code and other AI agents: your assets on request

[Tutorial with video](docs/tutorials/agent.md): an agent builds a small film from one sentence.

NVAI-open comes with an MCP server at `http://127.0.0.1:8100/mcp`. While NVAI-open is running, register it once in Claude Code:

```
claude mcp add --scope user --transport http nvai http://127.0.0.1:8100/mcp
```

In Codex or the Gemini CLI:

```
codex mcp add nvai --url http://127.0.0.1:8100/mcp
gemini mcp add --scope user --transport http nvai http://127.0.0.1:8100/mcp
```

WorkBuddy, Cursor and other agents that take an address get the same one in their `mcp.json`:

```json
{"mcpServers": {"nvai": {"type": "http", "url": "http://127.0.0.1:8100/mcp"}}}
```

Then just ask your agent: "Make a weathered wooden barrel as a 3D model and put it into Assets/Generated/Meshes". Claude, for example, picks a model, asks before a download, generates, and copies the result into your project. "Models → AI agents (MCP)" in the app shows your address with entries to copy. Setup and all tools: [docs/AGENTS_MCP.md](docs/AGENTS_MCP.md)

Good to know: NVAI-open computes everything on your PC, but Claude Code itself runs at Anthropic. Your messages and the pictures it looks at go there. If you want that part to stay at home as well, an AI on your own computer is possible too: [Strata](https://github.com/Niko1221/Strata), for example, runs Qwen 4 locally and connects it to Claude Code, OpenCode and other agents. It then shares the graphics card with NVAI-open.

### Graphics cards and uncensored models

NVAI-open picks the right model versions for your card: NVFP4 on an RTX 50, INT8 on RTX 20, 30 and 40. With several cards it uses the strongest one or the one you choose, also across makers, and when you put in another card it offers to switch over ([details](docs/CARDS.md#another-card-or-several)). Radeon cards work experimentally: from the RX 6600 up with ROCm, the RX 5000, RX 6500/6400 and older Radeons through Vulkan (on the RX 5000 and RX 6500/6400 ROCm can be chosen instead). Intel Arc cards also run through Vulkan. Which models each card gets, with measurements: [docs/CARDS.md](docs/CARDS.md). Testers are very welcome in [#2](https://github.com/Mantux775/NVAI-open/issues/2). Details: [docs/INSTALL.md](docs/INSTALL.md)

NVAI-open has no content filter of its own. The model list marks every model as censored, partly censored or uncensored, and more models and LoRAs from Hugging Face and Civitai are under "Models" → "Search models and LoRAs". Respect the law and each model's license; the FLUX 3 license, for example, requires a review of every image before it is published. Overview: [docs/MODELS.md](docs/MODELS.md#censored-or-uncensored)

### Mac app, PhotoCraft add-on

- **Mac:** a native app for Apple Silicon. Images with FLUX.2 Klein and Z-Image Turbo (generate, edit, fill, reference images, LoRAs), character cards, restoring old photos, music and sounds with Stable Audio 3, a narrator voice with Qwen3-TTS, short videos with LTX-Video (bigger video models from 16 GB of memory, with sound from 32 GB), the Studio with its assistant, and audio forensics with review packages. When your Mac is too small for the big models, it can compute with FLUX 3, LTX-2.5 and LongCat on a [rented server](docs/REMOTE_GPU.md#on-the-mac). It guides you the same way as on Windows, with the step bar, the time on every button and the job list. On a Mac mini M1 with 8 GB, 30 seconds of music take about 13 seconds and 2 seconds of video about 95 seconds.
- **[PhotoCraft](https://github.com/storytold/photocraft) add-on:** select an area in this great open-source photo editor, fill it, rework it or restore it, and the result comes back as a layer. Tested with PhotoCraft 0.23.1. Thanks to the PhotoCraft developers for such a well-scriptable editor.

### Requirements

| | Windows | macOS |
|---|---|---|
| System | Windows 10 (2004+) or 11, 64-bit | macOS 15 or newer, Apple Silicon |
| Graphics / memory | 12 GB+ VRAM recommended (8 GB works with the INT8 models, 4 GB with the GGUF models through Vulkan). NVIDIA: driver 580.88+. AMD Radeon RX 7000/9000 (RX 5000 and RX 6000 experimental): driver 26.2.2+; older Radeons and Intel cards through Vulkan (experimental) | 16 GB RAM or more recommended (8 GB works for images and short videos; for the big models a rented server) |
| Disk | about 10 GB for the program, plus 5 to 40 GB per model | about 1 GB for the app, plus about 10 GB for FLUX.2 Klein |
| Internet | for setup (about 3 GB) and model downloads | for model downloads |

### Licenses

The code is under the [MIT License](LICENSE): do whatever you want with it. Third-party components keep their own licenses, see [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt); ComfyUI (GPL-3.0) is shipped as a separate program with its full source. Models are not part of this repository; each has its own license, shown in the model list, together with the parts it loads from other makers (text encoder, VAE) where their license differs.

### More

- [docs/INSTALL.md](docs/INSTALL.md): installing, building from source, the PhotoCraft add-on
- [docs/CARDS.md](docs/CARDS.md): which models run on which card, with measurements
- [docs/DIRECTML.md](docs/DIRECTML.md): older Radeons and Intel cards through Vulkan
- [docs/SETTINGS.md](docs/SETTINGS.md): the best settings for each task, measured, also for AI agents
- [docs/MODELS.md](docs/MODELS.md): the models in detail, prompt tips, test results
- [docs/PHOTO_TO_VIDEO.md](docs/PHOTO_TO_VIDEO.md): from a photo to a video, step by step
- [docs/CHARACTER_CARD_PHOTOS.md](docs/CHARACTER_CARD_PHOTOS.md): how to take the photos for a character card
- [docs/tutorials/README.md](docs/tutorials/README.md): tutorials with short videos and many pictures, the best place to start
- [docs/ANIMATED_FILM.md](docs/ANIMATED_FILM.md): from photos of people to a small animated film, step by step with screenshots
- [docs/COSTS.md](docs/COSTS.md): what a 15-minute film costs here and with online services
- [docs/REMOTE_GPU.md](docs/REMOTE_GPU.md): computing on a rented server, step by step with screenshots
- [docs/TALKING_PHOTO.md](docs/TALKING_PHOTO.md): someone speaks your recording, step by step
- [docs/SINGING.md](docs/SINGING.md): a song in your own voice, step by step
- [docs/STUDIO.md](docs/STUDIO.md): the Studio, whole videos from scenes
- [docs/AGENTS_MCP.md](docs/AGENTS_MCP.md): using NVAI-open from Claude Code, ChatGPT (Codex), Gemini CLI and other AI agents
- [docs/MINIMAX_QUALITY.md](docs/MINIMAX_QUALITY.md): MiniMax H3, the best picture, with ComfyUI and tela, all measurements
- [docs/MAKING_OF.md](docs/MAKING_OF.md): how Claude built a video in the Studio
- [docs/SHORT_FILM.md](docs/SHORT_FILM.md): a short film from a hand sketch, step by step with screenshots
- [docs/FOLDING_CITY.md](docs/FOLDING_CITY.md): a film shot from a grey Blender blocking with MiniMax H3, step by step
- [docs/DOCK_ORGANIZER_VIDEO.md](docs/DOCK_ORGANIZER_VIDEO.md): a promo video for a Mac app, with automated screen recordings
- [docs/JEVERATION.md](docs/JEVERATION.md): Jeveration, an image in one pass of a language model (drafts in the app since 1.2.0)
- [photocraft-addon/](photocraft-addon/): source of the PhotoCraft add-on

---

<a name="video"></a>

## Videos

<p align="center">
  <a href="https://www.youtube.com/watch?v=lEfmMvQorj8"><img src="https://i.ytimg.com/vi/lEfmMvQorj8/maxresdefault.jpg" width="480" alt="YouTube: Hanging Eleven, a music video made in the NVAI Studio, a guitarist with goggles plays a red guitar on the front of a rusty truck in the desert"></a>
</p>

<p align="center">Hanging Eleven: preview of a 59-second music video, 43 shots cut to the song in the Studio, all made on one RTX 5060 Ti, on YouTube (<a href="docs/MUSIC_VIDEO.md">how it is made</a>).<br>
Hanging Eleven: Vorschau eines Musikvideos von 59 Sekunden, 43 Einstellungen im Studio zum Song geschnitten, alles auf einer RTX 5060 Ti gemacht, auf YouTube (<a href="docs/de/MUSIKVIDEO.md">wie es entsteht</a>).<br>
<a href="https://www.youtube.com/watch?v=lEfmMvQorj8">youtube.com/watch?v=lEfmMvQorj8</a></p>

<p align="center">
  <a href="https://www.youtube.com/watch?v=HyuW71ixwss"><img src="https://i.ytimg.com/vi/HyuW71ixwss/maxresdefault.jpg" width="480" alt="YouTube: NVAI-open Studio v1, one man from one photo in five roles, made in the NVAI Studio"></a>
</p>

<p align="center">NVAI-open Studio v1: one man from one photo in five roles, the clips from MiniMax H3, cut in the Studio, on YouTube (<a href="docs/EYE_CORRECTION.md#guide-one-person-in-five-roles">the guide: one person in five roles</a>).<br>
NVAI-open Studio v1: ein Mann aus einem Foto in fünf Rollen, die Clips von MiniMax H3, geschnitten im Studio, auf YouTube (<a href="docs/de/AUGENKORREKTUR.md#leitfaden-eine-person-in-fünf-rollen">Leitfaden: eine Person in fünf Rollen</a>).<br>
<a href="https://www.youtube.com/watch?v=HyuW71ixwss">youtube.com/watch?v=HyuW71ixwss</a></p>

<p align="center">
  <a href="https://www.youtube.com/watch?v=t4dyqInjm1M"><img src="https://i.ytimg.com/vi/t4dyqInjm1M/maxresdefault.jpg" width="480" alt="YouTube: Dock Organizer for macOS, a promo video made with NVAI-open"></a>
</p>

<p align="center">A promo video for the Mac app Dock Organizer: music from Stable Audio 3, cut in the Studio, on YouTube (<a href="docs/DOCK_ORGANIZER_VIDEO.md">how it was made</a>).<br>
Ein Werbevideo für die Mac-App Dock Organizer: Musik von Stable Audio 3, geschnitten im Studio, auf YouTube (<a href="docs/de/DOCK_ORGANIZER_VIDEO.md">wie es entstand</a>).<br>
<a href="https://www.youtube.com/watch?v=t4dyqInjm1M">youtube.com/watch?v=t4dyqInjm1M</a></p>

<p align="center">
  <a href="https://www.youtube.com/watch?v=cDhmiLMU6WQ"><img src="https://i.ytimg.com/vi/cDhmiLMU6WQ/maxresdefault.jpg" width="480" alt="YouTube: a short film with the rabbit Somi, made in the NVAI Studio"></a>
</p>

<p align="center">A short film with the rabbit Somi, from a hand sketch to the export in the Studio, on YouTube (<a href="docs/SHORT_FILM.md">how it was made</a>).<br>
Ein Kurzfilm mit dem Hasen Somi, von der Handskizze bis zum Export im Studio, auf YouTube (<a href="docs/de/KURZFILM.md">wie er entstand</a>).<br>
<a href="https://www.youtube.com/watch?v=cDhmiLMU6WQ">youtube.com/watch?v=cDhmiLMU6WQ</a></p>

<p align="center">
  <a href="https://www.youtube.com/shorts/e9jSTwgwnrI"><img src="docs/images/video-short.jpg" width="320" alt="YouTube Short: NVAI-open and the PhotoCraft add-on"></a>
</p>

<p align="center">NVAI-open and the PhotoCraft add-on in action, a short on YouTube.<br>
NVAI-open und das PhotoCraft-Add-on in Aktion, ein kurzes Video auf YouTube.<br>
<a href="https://www.youtube.com/shorts/e9jSTwgwnrI">youtube.com/shorts/e9jSTwgwnrI</a></p>

<p align="center">
  <a href="https://www.youtube.com/watch?v=UYrT4YY8gDo"><img src="https://i.ytimg.com/vi/UYrT4YY8gDo/maxresdefault.jpg" width="480" alt="YouTube: a tutorial made completely on a local GPU with the NVAI Studio"></a>
</p>

<p align="center">The Studio in action: a tutorial made completely on a local GPU, on YouTube.<br>
Das Studio in Aktion: ein Tutorial, komplett auf der eigenen Grafikkarte gemacht, auf YouTube.<br>
<a href="https://www.youtube.com/watch?v=UYrT4YY8gDo">youtube.com/watch?v=UYrT4YY8gDo</a></p>

<p align="center">
  <a href="https://www.youtube.com/watch?v=xseQ42CFneY"><img src="https://i.ytimg.com/vi/xseQ42CFneY/maxresdefault.jpg" width="480" alt="YouTube: NVAI update, the Studio for Mac with new local AI models"></a>
</p>

<p align="center">The update: the Studio for Mac and new local AI models, on YouTube.<br>
Das Update: das Studio für den Mac und neue lokale KI-Modelle, auf YouTube.<br>
<a href="https://www.youtube.com/watch?v=xseQ42CFneY">youtube.com/watch?v=xseQ42CFneY</a></p>

---

<a name="deutsch"></a>

## Über dieses Projekt

<p align="center"><b>Privatsphäre zuerst: ein Studio für Filme, Bilder, Stimmen, Musik und 3D-Modelle,<br>das auf deinem eigenen Rechner läuft.</b></p>

<p align="center">Was du machst, bleibt bei dir: keine Cloud, kein Abo, keine Credits. Es rechnet deine eigene Grafikkarte. Die Oberfläche fühlt sich vertraut an, wie ein Schnittprogramm, das du schon kennst: links das Material, in der Mitte die Vorschau, unten die Zeitleiste. Es ist von Anfang an für <a href="docs/AGENTS_MCP.md">KI-Agenten</a> gedacht, und das Studio steht auf einem MCP-Kern.</p>

<p align="center">Ich habe es für meine eigenen Projekte „vibegecodet“, jetzt gehört es auch dir: kostenlos und Open Source (MIT), für NVIDIA, AMD Radeon, Intel Arc und Mac.</p>

Hallo! Ich habe diese App „vibegecodet“, weil ich sie selbst brauchte: Bilder, Klänge und 3D-Modelle für meine Spieleprojekte, ohne pro Bild zu bezahlen und ohne alles in die Cloud zu schicken.

Angefangen hat sie ganz ohne Oberfläche. Es war nur ein MCP-Server, über den ein KI-Agent auf meiner eigenen Grafikkarte Game-Assets für mich machen konnte. Nach und nach bekam der MCP-Server seine Workflows für ComfyUI und dazu meine Messungen, was wirklich funktioniert. Dann kam eine eigene Oberfläche und danach das Studio. Alles steht bis heute auf dem MCP-Server und auf der Steuerung durch Agenten: Fast alles, was du anklicken kannst, kann auch ein Agent.

Jetzt teile ich sie. Alles rechnet auf deiner eigenen Grafikkarte, und nichts verlässt deinen Rechner.

Getestet ist NVAI-open auf meiner eigenen Hardware: Windows mit RTX 5060 Ti (16 GB) und 64 GB Arbeitsspeicher (DDR4-3600) und ein Mac mini M1 (8 GB). Das Testen auf AMD kommt voran: Berichte von Besitzern einer Radeon RX 580, RX 5700 XT und RX 9060 XT haben zu Korrekturen geführt, und [welche Modelle auf welcher Karte laufen](docs/de/KARTEN.md) zeigt, was ich für Radeon- und Intel-Karten gemessen habe. Über Feedback als [Issue](https://github.com/Mantux775/NVAI-open/issues) freue ich mich sehr, am einfachsten mit „Problem melden“ in der App, das hängt einen anonymisierten Bericht an. Ich habe einen Vollzeitjob, Antworten können also dauern. Alle Apps gibt es auf Deutsch und Englisch, die Windows-Oberfläche auch auf Chinesisch, Französisch und Türkisch.

### Herunterladen und loslegen

Die Downloads für Windows und Mac stehen [oben](#download). Das Windows-Setup ist nicht signiert: Zeigt Windows „Der Computer wurde durch Windows geschützt“, auf „Weitere Informationen“ und dann „Trotzdem ausführen“ klicken. [Installation im Detail](docs/de/INSTALL.md) · [Voraussetzungen](#voraussetzungen)

### Neu hier? Die [Tutorials](docs/de/tutorials/README.md)&nbsp;<a href="docs/de/tutorials/README.md"><img src="docs/images/tutorials-new.svg" height="18" alt="18" title="18 Tutorials"></a> zeigen dir jeden Schritt, mit kurzen Videos und vielen Bildern.

### Was geht damit?

![Das Studio mit dem Trickfilm „Das Märchenbuch“: links das Material, in der Mitte der Monitor, rechts das Projekt mit seinem Stil und den Charakterkarten, unten Komposition und Schnitt](docs/images/studio-animated-film-de.jpg)

<p align="center"><b><a href="docs/de/TRICKFILM.md">Anleitung: Von Fotos zum Trickfilm</a> · <a href="docs/videos/animated-film-de.mp4">Film ansehen</a></b> (14 s, mit Erzählstimme und Musik)</p>
<p align="center"><sub>Das Studio mit einem Film aus drei Fotos. NVAI-open führt dich von der Idee bis zur fertigen Datei: Jeder Knopf nennt den nächsten Schritt und wie lange er dauert.</sub></p>

<details><summary><kbd>&nbsp;Funktionen&nbsp;▾&nbsp;</kbd></summary>

Alles hier läuft auf deinem eigenen Rechner, und zum meisten gibt es ein [Tutorial](docs/de/tutorials/README.md) mit kurzem Video.

<table>
<tr><th colspan="3" align="left">Dein Film</th></tr>
<tr>
<td width="33%" valign="top"><a href="docs/de/tutorials/assistent.md"><img src="docs/images/feature-assistant.jpg" width="280" alt="Ein Schmetterling aus Licht fliegt aus einem alten, offenen Buch"></a><br><b><a href="docs/de/tutorials/assistent.md">Aus einem Satz ein Film</a></b><br>Du schreibst einen Satz, der Assistent schlägt die Szenen, die Stimme und die Musik vor. Du entscheidest.</td>
<td width="33%" valign="top"><a href="docs/de/CHARAKTERKARTEN.md"><img src="docs/images/feature-cards.jpg" width="280" alt="Die Charakterkarte einer Oma in roter Strickjacke: nah, von vorn und von hinten"></a><br><b><a href="docs/de/CHARAKTERKARTEN.md">Dieselbe Person in jeder Szene</a></b><br>Eine Charakterkarte hält Gesicht, Kleidung und jede Ansicht fest, damit alle von Szene zu Szene gleich aussehen.</td>
<td width="33%" valign="top"><a href="docs/de/TRICKFILM.md"><img src="docs/images/feature-photos.jpg" width="280" alt="Das Foto eines Mädchens, dasselbe Mädchen als Trickfigur und im Film"></a><br><b><a href="docs/de/TRICKFILM.md">Deine Fotos als Trickfilm</a></b><br>Ein Foto je Person, zwölf Stile, und deine Familie spielt die Geschichte.</td>
</tr>
<tr>
<td width="33%" valign="top"><a href="docs/de/MUSIKVIDEO.md"><img src="docs/images/feature-music-video.jpg" width="280" alt="Ein rostiges Auto rast durch die Wüste, dahinter ein Konvoi"></a><br><b><a href="docs/de/MUSIKVIDEO.md">Ein Musikvideo zu deinem Lied</a></b><br>Die Schnitte sitzen auf dem Takt, und die Lippen folgen dem echten Gesang.</td>
<td width="33%" valign="top"><a href="docs/de/BLOCKING.md"><img src="docs/images/feature-blocking.jpg" width="280" alt="Graue Figuren in einer grauen Straße aus Blender, daneben die fertige Filmszene"></a><br><b><a href="docs/de/BLOCKING.md">Die Kamera aus Blender</a></b><br>Eine graue Animation gibt Kamera und Bewegung vor, MiniMax H3 macht daraus die Szene.</td>
<td width="33%" valign="top"><a href="docs/de/tutorials/teilen.md"><img src="docs/images/feature-share.jpg" width="280" alt="Drei Hochkant-Fassungen eines Trickfilms, wie auf dem Handy"></a><br><b><a href="docs/de/tutorials/teilen.md">Fertig zum Teilen</a></b><br>Hochkant für TikTok, Instagram und Facebook, mit Untertiteln und einem Text für den Beitrag.</td>
</tr>
<tr><th colspan="3" align="left">Deine Clips</th></tr>
<tr>
<td width="33%" valign="top"><a href="docs/de/FOTO_ZU_VIDEO.md"><img src="docs/images/feature-video.jpg" width="280" alt="Ein Schiffskapitän ruft im Sturm seinen Satz"></a><br><b><a href="docs/de/FOTO_ZU_VIDEO.md">Video mit Ton</a></b><br>LTX-2.5 macht Bild, Sprache und Geräusche in einem Zug, in 1080p. MiniMax H3 und Wan 2.2 sind auch dabei.</td>
<td width="33%" valign="top"><a href="docs/de/SPRECHENDES_FOTO.md"><img src="docs/images/feature-speak.jpg" width="280" alt="Eine Bäckerin mit weißer Schürze spricht in die Kamera"></a><br><b><a href="docs/de/SPRECHENDES_FOTO.md">Jemand spricht deinen Satz</a></b><br>Ein Bild und eine Aufnahme reichen: LongCat bewegt Lippen, Gesicht und Hände zur Stimme.</td>
<td width="33%" valign="top"><a href="docs/de/VIDEO_TAUSCHEN.md"><img src="docs/images/feature-swap.jpg" width="280" alt="Derselbe Tanz zweimal: ein Vater im grauen Pullover, dann im roten mit Rentier"></a><br><b><a href="docs/de/VIDEO_TAUSCHEN.md">Einen fertigen Clip ändern</a></b><br>Ein anderer Pullover, eine andere Haltung, eine andere Person. Bewegung, Kamera und Ton bleiben.</td>
</tr>
<tr>
<td width="33%" valign="top"><a href="docs/de/tutorials/clip-retten.md"><img src="docs/images/feature-fix.jpg" width="280" alt="Das Gesicht eines Mädchens, links weich, rechts klar"></a><br><b><a href="docs/de/tutorials/clip-retten.md">Wenn ein Clip danebengeht</a></b><br>Das Studio prüft jeden neuen Clip, und du hilfst ihm gleich dort: mit neuem Gesicht, größerem Ausschnitt oder neuer Fassung.</td>
<td width="33%" valign="top"><a href="docs/de/tutorials/schrift.md"><img src="docs/images/feature-lettering.jpg" width="280" alt="Eine Keksdose mit gut lesbarer Schrift"></a><br><b><a href="docs/de/tutorials/schrift.md">Schrift, die lesbar bleibt</a></b><br>Der echte Druck deiner Packung kommt zurück ins Video, auch wenn sich die Kamera bewegt.</td>
<td width="33%" valign="top"><a href="docs/de/GREENSCREEN.md"><img src="docs/images/feature-green-screen.jpg" width="280" alt="Eine Sängerin vor dem Greenscreen und auf einer Bühne"></a><br><b><a href="docs/de/GREENSCREEN.md">Greenscreen</a></b><br>Du stehst, wo du willst, im Licht dieses Ortes. Das Gesicht rührt keine KI an.</td>
</tr>
<tr><th colspan="3" align="left">Bilder und 3D</th></tr>
<tr>
<td width="33%" valign="top"><a href="docs/de/MODELLE.md#bilder"><img src="docs/images/feature-images.jpg" width="280" alt="Eine Astronautin, ein Reiseplakat von Lissabon und eine Wanderin"></a><br><b><a href="docs/de/MODELLE.md#bilder">Bilder</a></b><br>FLUX 3, Qwen-Image-2512, Krea 2, MOSS-Image und viele mehr, jedes mit seinen besten Einstellungen.</td>
<td width="33%" valign="top"><a href="docs/de/MODELLE.md#füllen-und-erweitern"><img src="docs/images/feature-extend.jpg" width="280" alt="Ein Löwe in der Savanne; ein Rahmen zeigt das ursprüngliche Bild, alles darum herum ist neu"></a><br><b><a href="docs/de/MODELLE.md#füllen-und-erweitern">Erweitern, füllen, ändern</a></b><br>Zeig mehr von einem Bild, nimm etwas heraus oder sag in einem Satz, was anders sein soll.</td>
<td width="33%" valign="top"><a href="docs/de/tutorials/alte-fotos.md"><img src="docs/images/feature-old-photos.jpg" width="280" alt="Ein altes, zerkratztes Foto einer Frau mit Keksen, daneben restauriert und in Farbe"></a><br><b><a href="docs/de/tutorials/alte-fotos.md">Alte Fotos</a></b><br>Kratzer, Risse und Flecken verschwinden, und aus Schwarzweiß wird Farbe.</td>
</tr>
<tr>
<td width="33%" valign="top"><a href="docs/de/tutorials/foto-lebendig.md"><img src="docs/images/feature-photo-alive.jpg" width="280" alt="Eine junge Frau in einer alten Küche lächelt und hält einen Teller mit Keksen"></a><br><b><a href="docs/de/tutorials/foto-lebendig.md">Ein Foto wird lebendig</a></b><br>Der Vorhang weht, sie schaut auf und lächelt: ein paar Sekunden aus einem einzigen Bild.</td>
<td width="33%" valign="top"><a href="docs/de/LORAS.md"><img src="docs/images/feature-loras.jpg" width="280" alt="Derselbe Leuchtturm als Foto, als Aquarell und als Holzschnitt"></a><br><b><a href="docs/de/LORAS.md">Dein eigener Look</a></b><br>Nimm LoRAs von Hugging Face oder Civitai oder trainiere deine eigene Figur oder deinen Stil.</td>
<td width="33%" valign="top"><a href="docs/de/MODELLE.md#3d"><img src="docs/images/feature-3d.jpg" width="280" alt="Das Bild einer Holzkiste, daneben das 3D-Modell"></a><br><b><a href="docs/de/MODELLE.md#3d">3D-Modelle</a></b><br>Aus einem Bild wird ein GLB-Modell für Unity, Blender oder jede Engine, mit Texturen über TRELLIS.2.</td>
</tr>
<tr><th colspan="3" align="left">Stimme, Musik und Klang</th></tr>
<tr>
<td width="33%" valign="top"><a href="docs/de/tutorials/eigene-stimme.md"><img src="docs/images/feature-voice.jpg" width="280" alt="Eine Mutter liest ihren zwei Kindern aus einem alten Buch vor"></a><br><b><a href="docs/de/tutorials/eigene-stimme.md">Deine eigene Stimme</a></b><br>Lies einmal einen kurzen Text vor, und jeder Satz deines Films klingt nach dir, in 22 Sprachen.</td>
<td width="33%" valign="top"><a href="docs/de/GESANG.md"><img src="docs/images/feature-singing.jpg" width="280" alt="Ein Vater singt in der Küche in einen Holzlöffel"></a><br><b><a href="docs/de/GESANG.md">Sing es selbst</a></b><br>Eine kurze gesprochene Aufnahme reicht, und das Lied wird mit deiner Stimme neu gesungen.</td>
<td width="33%" valign="top"><a href="docs/de/tutorials/musik-und-klang.md"><img src="docs/images/feature-music.jpg" width="280" alt="Zwei Kinder schauen in ein leuchtendes Buch, goldene Funken steigen auf"></a><br><b><a href="docs/de/tutorials/musik-und-klang.md">Musik und Klang</a></b><br>Ein Satz gibt dir Instrumentalmusik bis fünf Minuten oder eine Tür, die knarrt.</td>
</tr>
<tr><th colspan="3" align="left">So, wie du es magst</th></tr>
<tr>
<td width="33%" valign="top"><a href="docs/de/KARTEN.md"><img src="docs/images/feature-graphics-card.jpg" width="280" alt="Eine Frau im grünen Kapuzenpullover neben ihrem Rechner mit grünen Lüftern"></a><br><b><a href="docs/de/KARTEN.md">Deine Grafikkarte</a></b><br>NVIDIA, AMD Radeon mit ROCm, Intel Arc und ältere Karten mit Vulkan, dazu Macs. Auf RTX-Karten braucht MiniMax H3 <a href="docs/de/MINIMAX_QUALITAET.md">rund die halbe Zeit</a>.</td>
<td width="33%" valign="top"><a href="docs/de/tutorials/remote-gpu.md"><img src="docs/images/feature-remote-gpu-de.jpg" width="280" alt="Das Menü mit der Wahl zwischen diesem PC und einem gemieteten Server"></a><br><b><a href="docs/de/tutorials/remote-gpu.md">Remote-GPU</a></b><br>Für ein Projekt, das deine Karte nicht schafft, mietest du stundenweise eine. Die App und deine Projekte bleiben auf deinem PC.</td>
<td width="33%" valign="top"><a href="docs/de/tutorials/ki-agent.md"><img src="docs/images/feature-agent.jpg" width="280" alt="Ein Schneemann mit roter Mütze schaut zu einem Rotkehlchen auf seinem Arm"></a><br><b><a href="docs/de/tutorials/ki-agent.md">Ein KI-Agent hilft dir</a></b><br>Claude Code oder ein anderer Agent macht Bilder, Klänge oder einen ganzen kleinen Film für dich.</td>
</tr>
</table>

Auch dabei: [Ton aufräumen und Ton-Forensik](docs/de/AUDIO.md) für Aufnahmen von vielen Stunden, ein [Add-on für den Bildeditor PhotoCraft](#mac-app-photocraft-add-on-1), [unzensierte Modelle ohne eigenen Filter](#grafikkarten-und-unzensierte-modelle) (für das, was du erzeugst, bist du selbst verantwortlich) und eine Oberfläche in fünf Sprachen.

</details>

### Vom Porträt zum Video

<p align="center"><img src="docs/images/photo-to-video-captain.webp" width="420" alt="Ein erzeugtes Foto wird zum Schiffskapitän im Sturm, der seinen Satz sagt"></p>
<p align="center"><sub>Mit NVAI-open gemacht: Aus einem erzeugten Foto wird ein Schiffskapitän, der im Sturm spricht. <a href="docs/videos/photo-to-video-captain.mp4">Mit Ton</a></sub></p>

![Ein Foto, das Startbild von FLUX 3 und zwei Bilder aus dem Video von LTX-2.5](docs/images/photo-to-video-captain-de.jpg)

<details><summary><kbd>&nbsp;So geht's&nbsp;▾&nbsp;</kbd></summary>

1. **Generieren → Bild:** ein Porträt erzeugen oder das Foto eines Menschen nehmen, der damit einverstanden ist.
2. **Video daraus:** unter dem fertigen Porträt macht „▶ Video daraus“ es zum Startbild eines Videos.
3. **Person aus einem Foto:** das Foto auf Kopf und Schultern zuschneiden („Zuschneiden“ zeigt eine Kontur), die Rolle beschreiben. FLUX 3 übernimmt das Gesicht und macht vier Startbilder; das ähnlichste auswählen. Neue Versuche gehen immer vom Foto aus.
4. **Prompt:** beschreiben, was sich bewegt, was die Kamera macht und was die Person sagt. LTX-2.5 macht daraus das Video mit Sprache und Ton.
5. **Gesicht halten:** Seit 1.6.1 springt das Gesicht nicht mehr mitten im Clip, und im Kapitän-Test (1920 × 1088, drei Seeds) blieb es mit dem Startbild allein gleich. Darf sich die Kamera gar nicht bewegen, den Weg „Schleife“ (ruhige Kamera) oder „Start und Ende“ wählen; der Preis: Wasser und Rauch stehen dann auch still.

</details>

Schritt für Schritt mit Screenshots: [docs/de/FOTO_ZU_VIDEO.md](docs/de/FOTO_ZU_VIDEO.md)

### Von Fotos zum Trickfilm

Aus einem Foto je Person wird eine 3D-Trickfigur, in der man den Menschen wiedererkennt, und die Figuren spielen in einem kleinen Film mit Erzählstimme und Musik. In „Das Märchenbuch“ liest eine Mutter ihren zwei Kindern vor, und das alte Buch beginnt zu leuchten.

![Drei Fotos, die drei Figuren daraus und vier Bilder des Films](docs/images/animated-film-chain-de.jpg)

<p align="center"><img src="docs/images/animated-film.gif" width="480" alt="Der Film: Die Mutter liest vor, das Buch leuchtet, ein Schloss aus Licht, alle drei schlafen"></p>
<p align="center"><sub>14 Sekunden, Produktionszeit 1 Stunde 10 Minuten im Studio auf einer RTX 5060 Ti: <a href="docs/videos/animated-film-de.mp4">mit Erzählstimme und Musik</a>. Auch die Fotos sind erzeugt, diese Familie gibt es nicht.</sub></p>

Einen von zwölf Stilen fürs Projekt wählen, je Person aus einem Foto eine Karte machen, die Szenen schreiben, alles als Entwurf ansehen, dann in 1080p rechnen. Schritt für Schritt mit Screenshots, Zeiten und Tipps für einen Laptop: [docs/de/TRICKFILM.md](docs/de/TRICKFILM.md)

### Vom grauen Blocking zur Filmszene

Eine grobe graue Animation aus Blender gibt Kamera und Bewegung vor, je Person ein Charakterblatt, wer zu sehen ist, und MiniMax H3 macht daraus die Szene. Links das Blocking, rechts das Ergebnis.

<p align="center"><img src="docs/images/folding-city.webp" width="100%" alt="Links das graue Blocking aus Blender, rechts MiniMax H3: Ein Paar geht eine Pariser Straße entlang, die sich hochrollt und kopfüber über ihnen hängt"></p>

Generieren → Blocking wählen: Es stellt MiniMax H3 Referenz ein und führt durch Modell, Blocking (ein Beispiel und ein Blender-Skript sind dabei), Charakterblätter und Prompt; im Studio ist dieselbe Hilfe das Klappmenü „Blocking“ jeder Videoszene. „＋ Charakterblatt erstellen“ malt die Personen mit sauberen Augen in jeder Ansicht. MiniMax H3 braucht in der EU, in Großbritannien, Südkorea und den USA eine eigene Lizenz. Blender-Skript und -Datei, Prompt und Zeiten: [Vom grauen Blocking zur Filmszene](docs/de/BLOCKING.md); wie das Beispiel entstand: [Faltende Stadt](docs/de/FALTENDE_STADT.md).

### Ein Musikvideo aus dem Studio

<p align="center"><a href="https://www.youtube.com/watch?v=lEfmMvQorj8"><img src="docs/images/hanging-eleven.webp" width="100%" alt="Sekunde 15 bis 21 des Musikvideos Hanging Eleven: Ein rostiges Auto flieht vor einer Meute von Fahrzeugen durch die Wüste, hinter ihm explodiert etwas, der Fahrer lehnt sich aus dem Fenster und singt, sein Halstuch flattert, zwei Verfolger schreien auf einer Ladefläche neben einem brennenden Fass"></a></p>
<p align="center"><sub>Sekunde 15 bis 21, Clips mit MiniMax H3 gerechnet · <a href="https://www.youtube.com/watch?v=lEfmMvQorj8">die ganze Vorschau auf YouTube</a> (noch in Arbeit)</sub></p>

„Hanging Eleven“ ist ein Musikvideo von 59 Sekunden, das ich gerade im Studio baue, komplett auf meinem eigenen PC mit einer RTX 5060 Ti: 43 Einstellungen im Takt des Songs geschnitten, die Lippen des Sängers folgen dem Gesang, und jede Person und jedes Fahrzeug bleibt von Einstellung zu Einstellung gleich, weil jede ein eigenes Charakterblatt hat. Die Vorschau auf YouTube ist noch in Arbeit. Wie es entsteht, Schritt für Schritt: [Making-of: Musikvideo zu deinem Song](docs/de/MUSIKVIDEO.md).

<details><summary><kbd>&nbsp;So entstand es&nbsp;▾&nbsp;</kbd></summary>

- **Zwei Fassungen:** Die Punkte hier und das bewegte Bild oben gehören zu Fassung 1 mit LTX-2.5. Fassung 2, die hinter dem Link, behält den Schnitt und die meisten Startbilder; ihr Video kommt aus MiniMax H3 mit tela in zwei Durchgängen (1280 × 704, dann NVIDIAs Refiner in 1920 × 1056), rund 6:24 min je 5-Sekunden-Clip auf der RTX 5060 Ti.
- **Song und Raster:** Der Song liegt auf A1, das Studio hat Tempo und Takte gemessen und den Gesang einmal getrennt; jede Einstellung beginnt auf dem Taktraster.
- **Zuerst die Charakterblätter:** 19 Karten (6 Personen, 4 Requisiten, 9 Fahrzeuge). Jedes Startbild entsteht aus den Karten dessen, was ganz im Bild ist, und ich habe jedes auf einer Auswahlseite gewählt, bevor ein Video entstand.
- **Lippensynchron:** „♪ Zum Song“ gibt LTX-2.5 den Song an der Stelle der Szene; Lippen, Hände und Bewegung folgen ihm.
- **Video:** LTX-2.5 als DFR in 1920 × 1088, Startbild-Kompression 33, ein Vorlauf, den der Schnitt überspringt; Gesichter mit mindestens 70 px Augenabstand, „Gesicht nachrechnen“, wo sie klein gerieten.
- **Modelle:** LTX-2.5 für alle 42 Videoeinstellungen samt Ton; Startbilder aus FLUX 3 Image Klein (die meisten), Qwen-Image-2512 (drei) und MiniMax H3-Image (zwei); SeedVR2 zum Schärfen.
- **Als Nächstes:** eine Fassung in 9:16 für Shorts, aus den abgenommenen Startbildern geschnitten statt neu erzeugt.

Musik: „Hanging Eleven“ von echo_orbit (ccmixter.org/files/echo_orbit/65668), Remix von „Hanging Eleven“ von Kara Square feat. Blue Wave Theory, lizenziert unter CC BY 3.0.

</details>

### Konsistenz mit Charakterblättern

Der schnellste Weg zu guten Videos mit denselben Personen und Fahrzeugen in jeder Einstellung: zuerst ein Charakterblatt, dann jedes Startbild daraus.

<p align="center"><img src="docs/images/character-card-singer-de.jpg" width="100%" alt="Die Charakterkarte des Sängers aus dem Musikvideo: Nahaufnahme, Vorne, Dreiviertel, Profil und Hinten nebeneinander, alle gleich groß"></p>
<p align="center"><sub>Die Karte des Sängers im Musikvideo, das ich gerade baue: Nahaufnahme, Dreiviertel, Profil und Rücken, jede Ansicht einzeln aus dem gewählten Hauptbild gemalt.</sub></p>

<details><summary><kbd>&nbsp;So geht's&nbsp;▾&nbsp;</kbd></summary>

1. **Generieren → Charakterblätter:** eine Karte je Figur, Fahrzeug oder Requisite im Studio-Projekt. Jedes Merkmal einmal in die Beschreibung (bei einem Fahrzeug die Seite des Lenkrads, ein Gitter vor der Scheibe, eine Hutze …). Das Hauptbild wählen, dann malt die App jede Ansicht einzeln mit ihm als Vorlage; kleine Gesichter rechnet sie selbst aus der Nahaufnahme nach.
2. **Generieren → Bild:** oben bei „Ablegen in“ das Projekt wählen, dann unter „Figuren aus dem Projekt“ die Karten anklicken und die Ansichten, die zur Kamera passen. Sie gehen als erste Referenzbilder mit, ein Klick setzt „The person from the first image: …“ in den Prompt, und das Videoformat des Projekts steht als Größe bereit. Dann die Einstellung beschreiben: den Moment kurz vor der Handlung, die Fahrtrichtung, welche Seite zu sehen ist.
3. **▶ Video daraus:** LTX-2.5 macht die Einstellung mit Ton, und der Prüfschritt misst Bewegung und Gesichter, bevor du wählst. MiniMax H3 nimmt das zusammengesetzte Blatt als `<Picture 1>`.

</details>

Nie alle Ansichten in einem Bild: Dort wurden die Köpfe nur 90 bis 140 px groß und verloren ihre Pupillen. Einzelheiten, mit dem Musikvideo als Beispiel und LoRAs als Alternative: [Charakterkarten](docs/de/CHARAKTERKARTEN.md).

### Remote-GPU

<p align="center"><img src="docs/images/remote-gpu-de.jpg" width="100%" alt="Remote-GPU in NVAI-open: oben die Wahl zwischen diesem PC und einem gemieteten Server, darunter das Probebild, das der Server gerade gerechnet hat"></p>
<p align="center"><sub>Modelle → Remote-GPU: Ein Knopf richtet den gemieteten Server ein, lädt die Modelle und rechnet ein Probebild.</sub></p>

Es rechnet dein eigener Computer, und dabei bleibt es auch. Manchmal wird ein Projekt aber größer, als deine Grafikkarte schafft. Dann mietest du für ein paar Stunden eine starke und bringst deinen Film doch noch zu Ende. Das hilft auch, wenn in deinem PC keine starke Karte steckt, und die volle Kontrolle behältst du trotzdem: Du wählst Anbieter, Karte und Modelle und arbeitest im selben Studio wie immer.

**Warum es trotzdem privat bleibt:** Dazwischen sitzt keine NVAI-open-Cloud, und zu mir geht auch nichts. Dein PC spricht über eine verschlüsselte Verbindung mit einem Server, den du selbst gemietet hast. Die App, deine Projekte und alle Ergebnisse bleiben auf deinem PC; der Server bekommt nur, was ein Auftrag braucht, und nach dem Auftrag wird es dort gelöscht. Bleibt der Anbieter: Wer den Rechner betreibt, könnte technisch hineinsehen. Deshalb sagt dir die App vor dem Mieten, worauf du achten solltest.

**Was es kostet:** Getestet habe ich mit einer RTX 4080 SUPER für 0,64 € je Stunde; 5 Sekunden Video mit Ton in 1080p dauerten dort 108 Sekunden. NVAI-open zeigt die Kosten und erinnert dich, wenn dort nichts mehr rechnet; bei Trooper.AI startest du den Server mit einem Klick und hältst ihn genauso wieder an. Kein Anbieter sponsert das.

[Tutorial mit Video](docs/de/tutorials/remote-gpu.md) · alle Einzelheiten mit Screenshots: [docs/de/REMOTE_GPU.md](docs/de/REMOTE_GPU.md)

### Was gibt's Neues?

Dezember 2026: NVAI-open 1.14.0 für Windows und Mac ([Release-Notizen](https://github.com/Mantux775/NVAI-open/releases/tag/v1.14.0)). **ComfyUI 0.50 ist ein Riesenschritt:** MiniMax H3 braucht **43 % weniger Zeit** als mit ComfyUI 0.46 und macht viel längere Clips, **10 Sekunden am Stück** auf einer Karte mit 16 GB. LongCat und LTX-2.5 rechnen jetzt von selbst mit Spark: LongCat braucht **über 40 % weniger Zeit**, LTX-2.5 in 1080p **10 bis 13 % weniger** für 5 Sekunden. Für 8 Sekunden am Stück sind es **6 statt 24 Minuten**, weil sie ohne Spark nicht in 16 GB passen (meine Zeiten auf einer RTX 5060 Ti).

- **Weniger warten** (1.14.0): LTX-2.5 und LongCat rechnen von selbst mit Spark. Auf einer RTX 5060 Ti dauern 8 Sekunden in 1080p 6:13 statt 24 Minuten, 6 Sekunden Sprache rund 10 statt 18. [Einstellungen](docs/de/EINSTELLUNGEN.md#video)
- **Musikvideos im Takt** (1.14.0): Wer zu deinem Lied spielt, trifft den Takt viel öfter, in 8 von 12 Entwürfen statt in keinem von 5. [Musikvideo](docs/de/MUSIKVIDEO.md)
- **10 Sekunden am Stück** (1.13.0): Ruhige Nahaufnahmen von MiniMax H3 laufen bis zu 10 Sekunden in 1080p, ohne Schnitt oder Sprung. Eine RTX 5060 Ti braucht unter 14 Minuten. [So geht’s](docs/de/MINIMAX_QUALITAET.md#bestes-bild-startbild-und-zwei-durchgänge)
- **Etwas im fertigen Clip tauschen** (1.12.4): Jemand bekommt einen neuen Pulli, und Raum, Kamera und Gesicht bleiben dein echter Clip, bis 5 Sekunden in 1080p. Eine neue Haltung hält jetzt bis zum Schluss. [So geht’s](docs/de/VIDEO_TAUSCHEN.md)
<details><summary><kbd>&nbsp;Weiterlesen&nbsp;▾&nbsp;</kbd></summary>

- **Die Vorschau klingt wie der Film** (1.14.0): Im Studio wird die Musik unter der Stimme schon beim Anhören leiser, und Geräusche bleiben unter der Musik, genau wie im fertigen Film. [Studio](docs/de/STUDIO.md#projekteinstellungen)
- **Der Assistent schlägt die Szenen vor** (1.12.1): Eine Idee genügt. Vor den Videos sieht er sich deine Startbilder an und schreibt aus, was sich darin bewegt, so sitzen kleine Motive nicht mehr nur da. [Tutorial mit Video](docs/de/tutorials/assistent.md)
- **Eine stärkere Karte mieten** (1.12.0): Fürs große Projekt rechnet ein gemieteter Server, App und Projekte bleiben auf deinem PC. Ein Knopf richtet ihn ein, seit 1.12.3 auch für zwei Rechner. Anhalten tust nur du. [Remote-GPU](docs/de/REMOTE_GPU.md)
- **Jemand spricht deine Aufnahme** (1.12.0): LongCat bewegt Lippen, Gesicht und Hände zu einer Stimme. In meinem Test war der Mund näher am gefilmten als mit LTX-2.5. Seit 1.14.0 verpasst es das erste Wort nicht mehr. [So geht’s](docs/de/MODELLE.md#longcat-video-avatar-16-jemand-spricht-deine-aufnahme)
- **Codex und Gemini auch** (1.13.0): Unter „Modelle → KI-Agenten (MCP)“ steht der Befehl für Claude Code, Codex und Gemini CLI zum Kopieren. [Für KI-Agenten](docs/AGENTS_MCP.md) (englisch)
- **Sauberere Gesichter, Bilder und Etiketten** (1.12.4): „Gesicht nachrechnen“ folgt Blinzeln und Kamerafahrten, „Erweitern“ verdoppelt an der Naht keine Köpfe mehr, „Druck wiederherstellen“ findet ein helles Produkt von selbst. [Augen und Mund](docs/de/AUGENKORREKTUR.md)
- **Ein Lied mit deiner eigenen Stimme** (1.11.0): ein Lied wählen, dazu eine kurze gesprochene Aufnahme von dir; Melodie, Text und Begleitung bleiben. 30 Sekunden dauern rund zwei Minuten. [Schritt für Schritt](docs/de/GESANG.md)
- **Bessere sprechende Gesichter** (1.11.0): Die Lippen folgen dem vorgegebenen Ton genauer, und „Gesicht mit Ton nachrechnen“ zeichnet den Mund neu, mit sauberen Zähnen. [Augen und Mund](docs/de/AUGENKORREKTUR.md)
- **Bilder in der Form, die du brauchst** (1.11.0): „Erweitern“ füllt ein Hochkantfoto bis zum Format deines Films auf, „Aufbau nach Vorlage“ übernimmt eine Haltung, eine Skizze oder eine Tiefenkarte. [Studio](docs/de/STUDIO.md#ein-bild-erweitern)
- **Deine Stimmen und Karten bleiben dir** (1.11.0): Aufgenommene Stimmen stehen in jedem Projekt unter „Meine Stimmen“, und eine gelöschte Charakterkarte lässt sich einen Tag lang zurückholen. [Charakterkarten](docs/de/CHARAKTERKARTEN.md)
- **Deine eigene Stimme als Erzähler** (1.10.1): „selbst aufnehmen“ zeigt dir einen Text zum Vorlesen, in 22 Sprachen. Danach klingt jeder Satz nach dir, mit deinem Akzent oder ohne. [Tutorial mit Video](docs/de/tutorials/eigene-stimme.md)
- **Die nächste Szene im selben Raum** (1.10.1): ein Haken, und das Startbild geht vom letzten Bild aus weiter. Raum, Personen und Licht bleiben, nur wer neu ist, kommt dazu. [Tutorial mit Video](docs/de/tutorials/szenen.md)
- **Der echte Druck zurück aufs Produkt** (1.10.1): Etikett und Logo sitzen in allen zehn Einstellungen unseres Testclips, nach unter 2 statt 13 Minuten. [Tutorial mit Video](docs/de/tutorials/schrift.md)
- **Tutorials:** achtzehn kurze Videos, jedes mit einer Seite voller Bilder. Neu: Ton, Bild und Video unter Generieren, einen Clip retten, im fertigen Clip tauschen, lesbare Schrift, ein Foto, das sich bewegt, deine eigene Stimme, Musik und ein KI-Agent. Weitere folgen. [Hier anfangen](docs/de/tutorials/README.md)
- **Der Entwurf wird der Clip** (1.10.0): „⇧ Final“ rechnet am Entwurf weiter, Bewegung, Lippen und Ton bleiben gleich, nur das Bild wird scharf. LTX-2.5 und MiniMax H3. [Studio](docs/de/STUDIO.md#projekteinstellungen)

Ältere: [alle Releases](https://github.com/Mantux775/NVAI-open/releases)

</details>

### Augen bei kleinen Gesichtern

Ist eine Person klein im Bild (ab den Knien oder ganz), malen Videomodelle die Augen als verschwommene Löcher: MiniMax H3 fasst je 32 × 32 Pixel zu einer Einheit zusammen, in 1344 × 768 ist ein Gesicht von rund 105 px nur drei Einheiten hoch und ein Auge kleiner als eine. Die Pupillen fehlten schon ab dem ersten Bild, mit jedem Seed.

1. **Näher heran:** ab der Hüfte hat das Gesicht 250 px und mehr. NVAI misst in jedem neuen Bild den Augenabstand und warnt unter 40 px: So ein Gesicht zerfiel im Video, sobald sich der Kopf bewegte, ab etwa 70 px hielt es auch beim Singen; ein solches Standbild besser näher neu erzeugen als nachrechnen.
2. **Augen erst im Finalformat beurteilen:** In 1920 × 1088 blieben die Pupillen im Test. „Entwurf zuerst“ zeigt schnell die Bewegung, „⇧ Final“ macht denselben Clip danach in 1080p; Gesichter werden erst dort scharf.
3. **Gesicht nachrechnen:** „☺ Gesicht nachrechnen“ unter einem Ergebnis (Generieren) oder unter den Takes einer Szene (Studio) malt das Gesicht mit FLUX 3 aus dem Originalfoto neu und legt es in jedem Bild auf den laufenden Kopf, rund 75 s für 3 s Video. Für Clips ohne Sprechen: Mund und Lider bewegen sich danach nicht. Mit Sprechen zeichnet „☺ Gesicht mit Ton nachrechnen“ nur den Mund nach dem eigenen Ton des Clips neu, gegen breiige Zähne: rund 2,5 min für 5 s.

![Vorher und nachher: ein kleines Gesicht aus einem Video von LTX-2.5 in 1280 × 704, aus dem Foto nachgerechnet (erfundene Person, RTX 5060 Ti)](docs/images/face-recompute-de.jpg)

Hochskalieren oder ein anderer Seed helfen nicht. Mehr, mit einem Leitfaden Schritt für Schritt für ein Video, in dem eine Person die Rollen wechselt: [docs/de/AUGENKORREKTUR.md](docs/de/AUGENKORREKTUR.md)

### Claude Code und andere KI-Agenten: Assets auf Zuruf

[Tutorial mit Video](docs/de/tutorials/ki-agent.md): Ein Agent baut aus einem Satz einen kleinen Film.

NVAI-open bringt einen MCP-Server unter `http://127.0.0.1:8100/mcp` mit. Während NVAI-open läuft, in Claude Code einmal eintragen:

```
claude mcp add --scope user --transport http nvai http://127.0.0.1:8100/mcp
```

In Codex oder der Gemini CLI:

```
codex mcp add nvai --url http://127.0.0.1:8100/mcp
gemini mcp add --scope user --transport http nvai http://127.0.0.1:8100/mcp
```

WorkBuddy, Cursor und andere Agenten, die eine Adresse nehmen, bekommen dieselbe Adresse in ihrer `mcp.json`:

```json
{"mcpServers": {"nvai": {"type": "http", "url": "http://127.0.0.1:8100/mcp"}}}
```

Dann einfach deinem Agenten sagen: „Mach ein verwittertes Holzfass als 3D-Modell und leg es nach Assets/Generated/Meshes“. Claude zum Beispiel wählt ein Modell, fragt vor einem Download, generiert und kopiert das Ergebnis ins Projekt. „Modelle → KI-Agenten (MCP)“ in der App zeigt deine Adresse mit Einträgen zum Kopieren. Einrichtung und alle Werkzeuge: [docs/AGENTS_MCP.md](docs/AGENTS_MCP.md) (englisch)

Gut zu wissen: NVAI-open rechnet alles auf deinem PC, Claude Code selbst läuft aber bei Anthropic. Deine Nachrichten und die Bilder, die es sich ansieht, gehen dorthin. Soll auch das zu Hause bleiben, geht es ebenso mit einer KI auf dem eigenen Rechner: [Strata](https://github.com/Niko1221/Strata) zum Beispiel lässt Qwen 4 lokal laufen und schließt es an Claude Code, OpenCode und andere Agenten an. Die Grafikkarte teilt es sich dann mit NVAI-open.

### Grafikkarten und unzensierte Modelle

NVAI-open wählt die passenden Modellfassungen für deine Karte: NVFP4 auf einer RTX 50, INT8 auf RTX 20, 30 und 40. Mit mehreren Karten rechnet die stärkste oder die, die du wählst, auch über Hersteller hinweg, und nach dem Einbau einer anderen Karte bietet NVAI-open das Umstellen an ([Einzelheiten](docs/de/KARTEN.md#andere-karte-oder-mehrere)). Radeon-Karten laufen experimentell: ab der RX 6600 mit ROCm, die RX 5000, RX 6500/6400 und ältere Radeons über Vulkan (auf der RX 5000 und RX 6500/6400 lässt sich stattdessen ROCm wählen). Auch Intel-Arc-Karten rechnen über Vulkan. Welche Karte welche Modelle bekommt, mit Messungen: [docs/de/KARTEN.md](docs/de/KARTEN.md). Tester sind in [#2](https://github.com/Mantux775/NVAI-open/issues/2) sehr willkommen. Details: [docs/de/INSTALL.md](docs/de/INSTALL.md)

NVAI-open hat keinen eigenen Inhaltsfilter. Die Modellliste kennzeichnet jedes Modell als zensiert, teilweise zensiert oder unzensiert, und weitere Modelle und LoRAs von Hugging Face und Civitai gibt es unter „Modelle“ → „Modelle und LoRAs suchen“. Gesetze und die Lizenz des Modells gelten; die FLUX-3-Lizenz etwa verlangt, jedes Bild vor der Veröffentlichung zu prüfen. Überblick: [docs/de/MODELLE.md](docs/de/MODELLE.md#zensiert-oder-unzensiert)

### Mac-App, PhotoCraft-Add-on

- **Mac:** eine native App für Apple Silicon. Bilder mit FLUX.2 Klein und Z-Image Turbo (generieren, überarbeiten, füllen, Referenzbilder, LoRAs), Charakterkarten, alte Fotos restaurieren, Musik und Klänge mit Stable Audio 3, eine Sprecherstimme mit Qwen3-TTS, kurze Videos mit LTX-Video (größere Videomodelle ab 16 GB Speicher, mit Ton ab 32 GB), das Studio mit seinem Assistenten und Ton-Forensik mit Prüfpaketen. Ist dein Mac für die großen Modelle zu klein, rechnet er mit FLUX 3, LTX-2.5 und LongCat auf einem [gemieteten Server](docs/de/REMOTE_GPU.md#auf-dem-mac). Sie führt genauso wie unter Windows, mit der Schrittleiste, der Zeit auf jedem Knopf und der Auftragsleiste. Auf einem Mac mini M1 mit 8 GB dauern 30 Sekunden Musik rund 13 Sekunden und 2 Sekunden Video rund 95 Sekunden.
- **Add-on für [PhotoCraft](https://github.com/storytold/photocraft):** in diesem tollen Open-Source-Bildeditor einen Bereich auswählen, füllen, überarbeiten oder restaurieren, das Ergebnis kommt als Ebene zurück. Getestet mit PhotoCraft 0.23.1. Danke an die PhotoCraft-Entwickler für einen so gut steuerbaren Editor.

### Voraussetzungen

| | Windows | macOS |
|---|---|---|
| System | Windows 10 (ab 2004) oder 11, 64 Bit | macOS 15 oder neuer, Apple Silicon |
| Grafik / Speicher | empfohlen ab 12 GB VRAM (8 GB gehen mit den INT8-Modellen, 4 GB mit den GGUF-Modellen über Vulkan). NVIDIA: Treiber ab 580.88. AMD Radeon RX 7000/9000 (RX 5000 und RX 6000 experimentell): Treiber ab 26.2.2; ältere Radeons und Intel-Karten über Vulkan (experimentell) | empfohlen ab 16 GB RAM (8 GB reichen für Bilder und kurze Videos; für die großen Modelle ein gemieteter Server) |
| Platte | rund 10 GB für das Programm, dazu 5 bis 40 GB pro Modell | rund 1 GB für die App, dazu etwa 10 GB für FLUX.2 Klein |
| Internet | fürs Einrichten (rund 3 GB) und die Modelle | für die Modelle |

### Lizenzen

Der Code steht unter der [MIT-Lizenz](LICENSE): Jeder darf damit machen, was er will. Fremde Komponenten behalten ihre eigenen Lizenzen, siehe [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt); ComfyUI (GPL-3.0) wird als eigenständiges Programm mit vollständigem Quelltext mitgeliefert. Modelle sind nicht Teil dieses Repos; jedes hat seine eigene Lizenz, die die Modellliste anzeigt, samt den Teilen anderer Hersteller (Text-Encoder, VAE), wo deren Lizenz abweicht.

### Weiterlesen

- [docs/de/INSTALL.md](docs/de/INSTALL.md): Installation, Bauen aus dem Quelltext, PhotoCraft-Add-on
- [docs/de/KARTEN.md](docs/de/KARTEN.md): welche Modelle auf welcher Karte laufen, mit Messungen
- [docs/de/DIRECTML.md](docs/de/DIRECTML.md): ältere Radeons und Intel-Karten über Vulkan
- [docs/de/EINSTELLUNGEN.md](docs/de/EINSTELLUNGEN.md): die besten Einstellungen je Aufgabe, gemessen, auch für KI-Agenten
- [docs/de/MODELLE.md](docs/de/MODELLE.md): die Modelle im Detail, Prompt-Tipps, Testergebnisse
- [docs/de/FOTO_ZU_VIDEO.md](docs/de/FOTO_ZU_VIDEO.md): vom Foto zum Video, Schritt für Schritt
- [docs/de/CHARAKTERKARTE_FOTOS.md](docs/de/CHARAKTERKARTE_FOTOS.md): wie die Fotos für eine Charakterkarte gelingen
- [docs/de/tutorials/README.md](docs/de/tutorials/README.md): Tutorials mit kurzen Videos und vielen Bildern, der beste Einstieg
- [docs/de/TRICKFILM.md](docs/de/TRICKFILM.md): von Fotos zum kleinen Trickfilm, Schritt für Schritt mit Bildern
- [docs/de/KOSTEN.md](docs/de/KOSTEN.md): was ein 15-Minuten-Film hier und bei Online-Diensten kostet
- [docs/de/REMOTE_GPU.md](docs/de/REMOTE_GPU.md): auf einem gemieteten Server rechnen, Schritt für Schritt mit Bildern
- [docs/de/SPRECHENDES_FOTO.md](docs/de/SPRECHENDES_FOTO.md): jemand spricht deine Aufnahme, Schritt für Schritt
- [docs/de/GESANG.md](docs/de/GESANG.md): ein Lied mit deiner eigenen Stimme, Schritt für Schritt
- [docs/de/STUDIO.md](docs/de/STUDIO.md): das Studio, ganze Videos aus Szenen
- [docs/AGENTS_MCP.md](docs/AGENTS_MCP.md): NVAI-open aus Claude Code, ChatGPT (Codex), der Gemini CLI und anderen KI-Agenten nutzen (englisch)
- [docs/de/MINIMAX_QUALITAET.md](docs/de/MINIMAX_QUALITAET.md): MiniMax H3, das beste Bild, mit ComfyUI und tela, alle Messungen
- [docs/de/MAKING_OF.md](docs/de/MAKING_OF.md): wie Claude ein Video im Studio gebaut hat
- [docs/de/KURZFILM.md](docs/de/KURZFILM.md): ein Kurzfilm von der Handskizze an, Schritt für Schritt mit Bildern
- [docs/de/FALTENDE_STADT.md](docs/de/FALTENDE_STADT.md): eine Filmszene aus einem grauen Blender-Blocking mit MiniMax H3, Schritt für Schritt
- [docs/de/DOCK_ORGANIZER_VIDEO.md](docs/de/DOCK_ORGANIZER_VIDEO.md): ein Werbevideo für eine Mac-App, mit automatischen Bildschirmaufnahmen
- [docs/de/JEVERATION.md](docs/de/JEVERATION.md): Jeveration, ein Bild in einem Durchlauf eines Sprachmodells (Entwürfe in der App seit 1.2.0)
- [photocraft-addon/](photocraft-addon/): Quelltext des PhotoCraft-Add-ons

[![As seen on Open Source Alternatives](https://www.opensourcealternatives.to/badge-osa.svg)](https://www.opensourcealternatives.to)
