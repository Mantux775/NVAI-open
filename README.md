<h1 align="center">NVAI-open</h1>

<p align="center"><b>Privacy first: a studio for films, images, voices, music and 3D models<br>that runs on your own computer.</b></p>

<p align="center">What you make stays with you: no cloud, no subscription, no credits. Your own graphics card does the work. The interface feels familiar, like a video editor you already know: media on the left, preview in the middle, timeline below. Your characters stay recognizable from scene to scene, and you always see how long a step takes. If you like, Claude Code or another AI agent does the clicking for you.</p>

<p align="center">I vibe-coded it for my own projects, now it's yours too: free and open source (MIT), for NVIDIA, AMD Radeon, Intel Arc and Mac.</p>

<p align="center">A 15-minute film costs about €4 of electricity here. <a href="docs/COSTS.md"><b>What would it cost with online providers?</b></a></p>

<p align="center"><a href="#download"><b>Download</b></a> · <a href="docs/tutorials/README.md">Tutorials</a>&nbsp;<a href="docs/tutorials/README.md"><img src="docs/images/tutorials-new.svg" height="16" alt="18" title="18 tutorials"></a> · <a href="#what-you-can-do">What it does</a> · <a href="#whats-new">What's new</a> · <a href="#tips">Tips</a> · <a href="#more">Docs</a> · <a href="#video">Videos</a> · <a href="#deutsch">Deutsch</a></p>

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
<td width="33%" valign="top"><a href="#images"><img src="docs/images/feature-images.jpg" width="280" alt="An astronaut, a travel poster of Lisbon and a hiker"></a><br><b><a href="#images">Images</a></b><br>FLUX 3, Qwen-Image-2512, Krea 2, MOSS-Image and many more, each with its best settings.</td>
<td width="33%" valign="top"><a href="#edit-pictures-extend-and-fill"><img src="docs/images/feature-extend.jpg" width="280" alt="A lion in the savanna; a frame shows the original picture, everything around it is new"></a><br><b><a href="#edit-pictures-extend-and-fill">Extend, fill, change</a></b><br>Show more of a picture, take something out, or say in one sentence what should be different.</td>
<td width="33%" valign="top"><a href="docs/tutorials/old-photos.md"><img src="docs/images/feature-old-photos.jpg" width="280" alt="An old scratched photo of a woman with cookies, and the restored one in color"></a><br><b><a href="docs/tutorials/old-photos.md">Old photos</a></b><br>Scratches, tears and stains go, and black and white turns into color.</td>
</tr>
<tr>
<td width="33%" valign="top"><a href="docs/tutorials/photo-alive.md"><img src="docs/images/feature-photo-alive.jpg" width="280" alt="A young woman in an old kitchen smiles and holds a plate of cookies"></a><br><b><a href="docs/tutorials/photo-alive.md">A photo comes to life</a></b><br>The curtain sways, she looks up and smiles: a few seconds from one single picture.</td>
<td width="33%" valign="top"><a href="docs/LORAS.md"><img src="docs/images/feature-loras.jpg" width="280" alt="The same lighthouse as a photo, a watercolor and a woodcut"></a><br><b><a href="docs/LORAS.md">Your own look</a></b><br>Add LoRAs from Hugging Face or Civitai, or train your own character or style.</td>
<td width="33%" valign="top"><a href="#3d-from-an-image-to-a-model"><img src="docs/images/feature-3d.jpg" width="280" alt="A picture of a wooden crate, next to it the 3D model"></a><br><b><a href="#3d-from-an-image-to-a-model">3D models</a></b><br>One picture becomes a GLB model for Unity, Blender or any engine, with textures through TRELLIS.2.</td>
</tr>
<tr><th colspan="3" align="left">Voice, music and sounds</th></tr>
<tr>
<td width="33%" valign="top"><a href="docs/tutorials/your-voice.md"><img src="docs/images/feature-voice.jpg" width="280" alt="A mother reads to her two children from an old book"></a><br><b><a href="docs/tutorials/your-voice.md">Your own voice</a></b><br>Read a short text aloud once, and every line of your film sounds like you, in 22 languages.</td>
<td width="33%" valign="top"><a href="docs/SINGING.md"><img src="docs/images/feature-singing.jpg" width="280" alt="A dad sings into a wooden spoon in the kitchen"></a><br><b><a href="docs/SINGING.md">Sing it yourself</a></b><br>A short spoken recording is enough, and the song is sung again in your voice.</td>
<td width="33%" valign="top"><a href="docs/tutorials/music-and-sounds.md"><img src="docs/images/feature-music.jpg" width="280" alt="Two children look into a glowing book, golden sparks rise"></a><br><b><a href="docs/tutorials/music-and-sounds.md">Music and sounds</a></b><br>One sentence gives you instrumental music up to five minutes long, or a door that creaks.</td>
</tr>
<tr><th colspan="3" align="left">The way you like it</th></tr>
<tr>
<td width="33%" valign="top"><a href="docs/CARDS.md"><img src="docs/images/feature-graphics-card.jpg" width="280" alt="A woman in a green hoodie next to her computer with green fans"></a><br><b><a href="docs/CARDS.md">Your graphics card</a></b><br>NVIDIA, AMD Radeon with ROCm, Intel Arc and older cards with Vulkan, and Macs. On RTX cards MiniMax H3 takes <a href="#tela-and-minimax-acceleration">about half the time</a>.</td>
<td width="33%" valign="top"><a href="docs/tutorials/remote-gpu.md"><img src="docs/images/feature-remote-gpu.jpg" width="280" alt="The menu with the choice between this PC and a rented server"></a><br><b><a href="docs/tutorials/remote-gpu.md">Remote GPU</a></b><br>For a project your own card cannot manage, rent one by the hour. The app and your projects stay on your PC.</td>
<td width="33%" valign="top"><a href="docs/tutorials/agent.md"><img src="docs/images/feature-agent.jpg" width="280" alt="A snowman with a red hat looks at a robin on his arm"></a><br><b><a href="docs/tutorials/agent.md">An AI agent at your side</a></b><br>Claude Code or another agent makes pictures, sounds or a whole little film for you.</td>
</tr>
</table>

Also inside: [audio clean-up and audio forensics](docs/AUDIO.md) for recordings of many hours, an [add-on for the photo editor PhotoCraft](#mac-app-photocraft-add-on-ios), [uncensored models without a filter of its own](#graphics-cards-and-uncensored-models) (you are responsible for what you make), and an interface in five languages.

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
- **Codex and Gemini as well** (1.13.0): "Models → AI agents (MCP)" has the command for Claude Code, Codex and Gemini CLI, ready to copy. [For AI agents](docs/CLAUDE_CODE.md)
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

## Tela and MiniMax acceleration

MiniMax H3 makes picture and sound in one go. On an RTX 50 with 40 GB of system RAM or more NVAI-open computes it in ComfyUI 0.50, on an RTX 30 or 40 and with less memory with [tela](https://github.com/sfumato-ai/tela), which needs less of it. Both leave out work the picture doesn't need, with Spark (sparse attention) and a step cache, and take about half the time of ComfyUI 0.46. You can choose for yourself under Models → Your hardware. Measured in ComfyUI 0.50 on an RTX 5060 Ti with 16 GB, a clip of 5.2 s, loading included:

| Step | Size | Time | What for |
|---|---|---|---|
| **Draft first**, the first of two passes | 1920&nbsp;×&nbsp;1056, soft | about 4:30 min | choose a take: motion, lips and sound are final |
| **⇧ Final** from the draft | 1920&nbsp;×&nbsp;1056 | about 3:15 min more | exactly this clip, sharp |
| **Best picture**, both passes in one go | 1920&nbsp;×&nbsp;1056 | 6:26 min | the finished shot: finer skin, teeth, hair and fabric |
| **Best picture, 10.1 s** in one piece | 1920&nbsp;×&nbsp;1056 | 13:39 min | a longer line or a calm shot without a cut |
| **Finalize** | 1920&nbsp;×&nbsp;1056 | about 4:45 min more | the clip you keep: finer still, lips and sound stay |

![The same face at the same moment: on the left a single pass at 1344 × 768, on the right the best picture at 1920 × 1056](docs/images/minimax-best-picture.jpg)

**The start image matters most:** a sharp one with a large face. Settings cannot make up for it: more steps, CFG or the full 33B model brought nothing visible.

<details><summary><kbd>&nbsp;Good to know&nbsp;▾&nbsp;</kbd></summary>

- **Prompt:** NVAI-open sends it in MiniMax's own format, which gave 14 to 32 % sharper faces at no extra time.
- **Best picture** needs two extra files (4.5 GB, "Download extras"). Once they are there, it is preselected with 40 GB of system RAM or more.
- **Suits** speech and calm shots with faces of about 200 px and up. For lively scenes take LTX-2.5: 5 s in DFR at 1920 × 1088 from a start image in about 4 min, with more movement.
- **Length on 16 GB:** the best picture is measured up to 10.1 s in one piece in ComfyUI, with 44 GB of system RAM in use. With tela a single pass at 1080p makes up to 7.3 s without a jump.
- **Where the speed comes from:** a single pass of 5.2 s at 1920 × 1088 takes 11:22 min in ComfyUI 0.50, 12:32 min with tela and 20:07 min in ComfyUI 0.46, which knows neither Spark nor a step cache (all with the INT8 version; with NVFP4 tela takes 11:12 min). [The same with and without these techniques](docs/MINIMAX_LONG_CLIPS.md#tela-and-comfyui-with-the-same-techniques). RTX 30/40 are not measured yet.

</details>

[Best picture in detail](docs/MINIMAX_QUALITY.md#best-picture-start-image-and-two-passes) · [All measurements](docs/MINIMAX_QUALITY.md) · [Long clips](docs/MINIMAX_LONG_CLIPS.md) · [Speed comparison](docs/MODELS.md#minimax-h3-since-0518). MiniMax H3 needs a [license of your own](docs/MODELS.md#minimax-h3-since-0518) in the EU, the UK, South Korea and the USA.

---

## English

### Hi

I vibe-coded this app because I needed it myself: images, sounds and 3D models for my game projects, without paying per picture or sending everything to the cloud. Now I'm sharing it. Everything runs on your own graphics card, and nothing leaves your computer.

It is tested on my own hardware: Windows with an RTX 5060 Ti (16 GB) and 64 GB of DDR4-3600 RAM, and a Mac mini M1 (8 GB). AMD testing is coming along: reports from Radeon RX 580, RX 5700 XT and RX 9060 XT owners led to fixes, and [which models run on which card](docs/CARDS.md) shows what I measured for Radeon and Intel cards. Feedback is very welcome as an [issue](https://github.com/Mantux775/NVAI-open/issues), easiest with "Report a problem" in the app, which attaches an anonymized report. I have a full-time job, so answers can take a while. All apps are in English and German, the Windows interface also in Chinese, French and Turkish.

### Studio: whole videos from scenes

The Studio is the first tab when NVAI-open starts. At the top you compose: scenes with a prompt on lanes for picture, voice, music and sound, plus markers that say what goes where. At the bottom you edit the real clips. A step bar shows where the project stands, from the idea to the export, and one button takes the next step with the time it needs. The export uses your graphics card's video encoder at YouTube loudness.

<details><summary><kbd>&nbsp;All features&nbsp;▾&nbsp;</kbd></summary>

- **Assistant:** new to it? "✨ Assistant" walks you through a whole video in seven steps, with the best models for your hardware and the expected time.
- **Scene states:** every scene says what is missing, waiting or running. If the scene it continues got a new take, it is marked "outdated", with "Render again" or "Keep as is". Right-click or × removes a scene card, dragging reorders it.
- **Editing:** selection, razor and magnet with their keys, right-click menus, speed in percent, cross dissolve, dips and wipes, zoom with keyframes, video and audio tracks with eye and mute.
- **Seamless shots:** "Chain to" makes a clip continue the one before it, so two shots join without a jump.
- **References and extras:** depending on the model, a scene takes reference images, an end image or a loop, a rough layout video for camera and motion, or a description of the sound.
- **Voices and characters:** voice scenes speak their text with Qwen3-TTS, a voice from a recording with Chatterbox (19 languages), and one speaker keeps the same voice over all lines. A character bundles a look from a LoRA (also one you trained) and a voice; a video scene can speak a line with its lips.
- **Media and quality:** every project has its own folder and can be packed into a ZIP file for another computer. Video scenes are also kept losslessly, only the export compresses (42.3 instead of 37.7 dB PSNR for a YouTube export).
- **Export:** YouTube 1080p and 4K, Shorts, AV1, a lossless master (MKV) or ProRes 4444 for other editing software.
- **Claude Code** can build the whole video for you over MCP while you watch. NVAI-open for Mac has the Studio too, with the same project format.

</details>

Step by step: [docs/STUDIO.md](docs/STUDIO.md)

**The short film with the rabbit:** Somi began as a quick hand sketch. FLUX 3 made a character of it and, as an edit, gave him a tired mood; each shot got a start image, Qwen3-TTS spoke his line, Stable Audio 3 made the music, and LTX-2.5 animated the shots in the Studio, the line with his lips. Claude Code operated the app over MCP, every decision was made by a person, and the 30 seconds took about 50 minutes on one graphics card. [Step by step with screenshots](docs/SHORT_FILM.md) · [The film on YouTube](https://www.youtube.com/watch?v=cDhmiLMU6WQ)

![The short film in the Studio: the shots on the Picture lane, the voice line below shot 4, the music across the whole film; below, the edit with the chosen takes](docs/images/short-film-studio.jpg)

### Eyes in small faces

When a person is small in the picture (from the knees up or a whole figure), video models draw the eyes as blurry holes: MiniMax H3 turns 32 × 32 pixels into one unit, so in 1344 × 768 a face of about 105 px is only three units tall and an eye smaller than one. The pupils were gone from the first frame on, with every seed.

1. **Closer framing:** from the waist up the face has 250 px and more. NVAI measures the distance between the eyes in every new image and warns below 40 px: such a face fell apart in the video as soon as the head moved, from about 70 px it held even while singing; such a still is better made again closer than recomputed.
2. **Judge eyes at the final size:** at 1920 × 1088 the pupils stayed in our test. "Draft first" shows the motion quickly, "⇧ Final" then turns the same clip into 1080p; faces only become sharp there.
3. **Recompute the face:** "☺ Recompute face" under a result (Generate) or under the takes of a scene (Studio) redraws the face from the original photo with FLUX 3 and lays it onto the moving head in every frame, about 75 s for 3 s of video. For clips without speech: mouth and eyelids no longer move afterwards. With speech, "☺ Recompute face with sound" redraws only the mouth to the clip's own sound, against mushy teeth: about 2.5 min for 5 s.

![Before and after: a small face from a 1280 × 704 video by LTX-2.5, recomputed from the photo (invented person, RTX 5060 Ti)](docs/images/face-recompute.jpg)

Upscaling or another seed does not help. More, with a step-by-step guide for a video in which one person changes roles: [docs/EYE_CORRECTION.md](docs/EYE_CORRECTION.md)

### 3D: from an image to a model

Generate an image of an object and turn it into a GLB model. TripoSG, which the setup brings along, builds the shape. TRELLIS.2 paints the textures too, but needs an installation from source ([details](docs/INSTALL.md#optional-3d-workers)).

<p align="center">
  <img src="docs/images/image-to-3d-source.jpg" width="400" alt="Weathered wooden crate with iron handles, generated with FLUX 3">
  <img src="docs/images/image-to-3d-turntable.webp" width="400" alt="The same crate as a textured 3D model, turning">
</p>

Lettering gets lost on the way to the mesh. "Take the front from the image" puts the source image onto the front of the model:

![A direction sign: source image, TripoSG mesh, with the front from the image, and its back](docs/images/front-projection.jpg)

### Images

Four models are recommended, each for something else. **Krea 2** looks the most like a photo (about 18 s per image). **MOSS-Image** is strongest at lettering and layout (about 57 s, Apache-2.0). **Qwen-Image-2512** gets details and construction right (about 100 s, Apache-2.0). **FLUX 3 Image Klein** edits a picture and keeps the rest intact (about 28 s). Same prompt and seed, one image each:

![An astronaut with a mission patch: Qwen-Image-2512, FLUX 3, Krea 2 and MOSS-Image, same prompt and seed](docs/images/compare-astronaut.jpg)

The patch should read "ARES VII": MOSS-Image wrote it the cleanest, Krea 2 wrote "ARES VIII".

<details><summary><kbd>&nbsp;More examples&nbsp;▾&nbsp;</kbd></summary>

**Jeveration** only sketches, but fast: a language model writes the whole picture in one pass, eight 512 × 512 drafts in about two seconds (NVIDIA RTX 30 or newer with 16 GB). Pick the best one and press "⇧ Finish": Qwen-Image-2512 redraws it at 1024 × 1024 in about 22 s, with the lettering right. Drafts on the left, finished on the right:

![Two Jeveration drafts with letter salad, and the finished images from Qwen-Image-2512 reading "WELCOME" and "SUPPLIES"](docs/images/jeveration-draft-to-final.jpg)

How it works, measurements and limits: [docs/JEVERATION.md](docs/JEVERATION.md).

Krea 2 also takes an image as a style template: the lighthouse keeps its content and becomes a watercolor or a woodcut.

![Two templates made with FLUX 3, Krea 2 without and with a style template](docs/images/krea2-style-reference.jpg)

MOSS-Image writes posters and signs letter-perfect. With its 50 steps the crate's rope handles pass through drilled holes; with 25 they hung without a hold in one of three images:

![MOSS-Image: a poster with lettering, a crate with 25 and with 50 steps](docs/images/moss-image-en.jpg)

Editing with FLUX 3: "replace the rope handles with iron handles, keep everything else unchanged".

![Editing with a reference image in FLUX 3](docs/images/flux3-edit.jpg)

LoRAs teach a model a style, for example a more photographic look:

![Portrait without LoRA, with Boreal and with Lenovo UltraReal](docs/images/lora-realism.jpg)

Which models take LoRAs, adding one you trained yourself and the LoRAs we tested: [docs/LORAS.md](docs/LORAS.md).

</details>

The four models side by side, with prompts and times: [docs/MODEL_COMPARISON.md](docs/MODEL_COMPARISON.md). More comparisons and prompt tips: [docs/MODELS.md](docs/MODELS.md). All images in this README were made with NVAI-open.

### Edit pictures: extend and fill

Make a picture wider or taller, and NVAI-open paints the new border to match. Or mark an area and fill it: remove things, add new ones. The rest of the picture stays as it was. Drag a rectangle right in the app and pick a character from your project's cards: they go in with their own face.

![Outpainting all around: original, NVAI-open 0.5.4 and 0.5.5](docs/images/outpaint-before-after.jpg)

![Fill with FLUX 3: crates removed, a seagull added](docs/images/fill-flux3.jpg)

### Restore old photos

Scratches, dust, tears, stains and fading go away, the photo gets color if you like, and SeedVR2 sharpens and enlarges it. "Automatic" looks at the photo and decides how much to redraw: the whole picture for overall aging such as water stains, only the damaged spots for dust and scratches on an otherwise good photo. It chose right on 20 of 21 test photos. Colorizing only adds color; brightness and detail stay the photo's own. NVAI-open for Mac does all of it natively. [Tutorial with video](docs/tutorials/old-photos.md) · [Details](docs/MODELS.md#old-photos)

![An aged test photo, restored and colorized by NVAI-open, next to the color original it was aged from](docs/images/restore-car.jpg)

### Tips

Every tab has a **Recommended settings** box with what we measured. The most important points:

<details><summary><b>Getting started</b></summary>

- **Follow the green button:** in Generate and in the Studio it names the next step and how long it takes on your card. The first job after a start also starts the engine and loads the model (about a minute); after that only the computing time counts.
- **Models on an internal SSD:** on a USB drive or a hard disk a large model takes minutes to load. "Set up …" in the menu of the memory display at the top measures the drive of your models and suggests a faster one.
- **FLUX 3 and LTX-2.5:** accept the license on Hugging Face and store a read token under "Models". Step by step: [docs/HUGGINGFACE.md](docs/HUGGINGFACE.md)

</details>

<details><summary><b>Images</b></summary>

- **Format before prompt:** the best size is preselected; portrait for a standing figure, landscape for a vehicle, square for objects. The format decides more than the prompt.
- **Whole English sentences:** style first, then the subject with material, color and condition, then light and background. Name the time of day, or it turns into dusk.
- **Arrange, don't count:** "the front truck …, behind it a line of separate trucks, each with its own cab". Without "separate", equal objects melt into one.
- **Lettering** goes into quotation marks with position and kind ("black stencilled letters on the front read …").
- **Make 4 images** and judge them at full size, not as thumbnails.
- **Jeveration:** eight drafts in two seconds, then "⇧ Finish" on the best one. Lettering only comes with the finish; layout and light stay.
- **FLUX 3:** name the style first, or it becomes a photo. Switch off "Expand the prompt" when construction or counts must be exact (it added a second fishing line in 4 of 6 images).
- **Krea 2 and Z-Image Turbo:** name the framing ("medium shot from the waist up, his whole head inside the frame"), or the head may be cut off; Z-Image also needs "with space above it".
- **MOSS-Image:** describe the finished picture, put the text in quotation marks with position and typeface, and leave it at 50 steps.

</details>

<details><summary><b>Video</b></summary>

- **The way first:** text only, start image, start and end, loop, layout video or extend; only what fits the way is offered.
- **Your own photos as an animated film:** choose a style such as "3D animated film" for the project, make a character card from one sharp photo per person, then start images and clips; the style comes along by itself. Step by step with screenshots: [docs/ANIMATED_FILM.md](docs/ANIMATED_FILM.md)
- **MiniMax H3 picture quality:** the prompt decides most: first the start image as it is, then the action with its pace, the camera last ([how to write it](docs/MINIMAX_QUALITY.md#writing-the-prompt)); "Expand prompt" does it from an idea. Start from a sharp start image with a large face and render 5 s or more. "Best picture" renders two passes, the second with NVIDIA's refiner; "Finalize" the clip you keep. For lively shots take LTX-2.5. [What is good for what](docs/MINIMAX_QUALITY.md#for-agents-mcp-what-is-good-for-what)
- **Bodies in fast motion** (dance, sport, acrobatics): Wan 2.2 A14B, 720p. In a gymnastics test the body stayed anatomically right in every frame, where LTX-2.5 smeared it; 5 s in about 5 minutes. Name the number of people ("exactly one dancer").
- **1080p is faster now:** on NVIDIA (RTX 20 and newer) LTX-2.5 computes its attention in INT8, preselected: 5 s in 1080p in about 160 instead of 209 s, the same faces and sharpness. Best quality (DFR) takes about 240 s since 1.10.0. "Draft first" shows the motion after about 85 s, and "⇧ Final" finishes exactly this clip.
- **More motion from a start image:** LTX-2.5 compresses the start image like a frame of a video, since 1.9.2 at 33 instead of 18: on three vehicle shots the picture moved 1.3 to 2.7 times as much, faces stayed as stable. The more should move, the more it helps; adjustable under "Advanced settings", 0 stays closest to the start image. Going back to 18 did not make eyes sharper (five singing close-ups, median 0.97×), it only took a third of the motion.
- **Green screen:** Generate → Green screen keys a person filmed in front of green and puts them into a generated scene. For the likeness, key the whole video: the real performance with its own sound, nothing generated on the person. A start image for LTX-2.5 with your recording as its sound gives lips that follow the line, but a face drawn anew. [Green screen](docs/GREENSCREEN.md)
- **Video memory during long renders:** keep browser tabs that show or play many videos closed. The same 1080p clip took 164 s with the card free and 328 s while the browser held 3 to 5 GB. Since 1.9.2 the Studio and History show still pictures instead of video previews.
- **Is the GPU free?** Before long video and Studio runs NVAI-open checks whether another program computes on the card (a game, a browser playing video, another AI tool) and asks before it starts. Close it first for full speed.
- **MiniMax H3, ComfyUI or tela:** Auto takes ComfyUI 0.50 on an RTX 50 with 40 GB of system RAM or more, otherwise tela (about 600 MB, downloaded once). They are about equally fast: 5.2 s of the best picture in about 6.5 minutes on an RTX 5060 Ti. Your own choice: Models → Your hardware.
- **A start that stands still:** after the start image LTX-2.5 stands still for up to 1.2 s. The Studio generates 1.4 s more and starts the clip after that (project setting "Lead-in after the start image"); write the action as already going ("is singing", not "starts to").
- **1080p directly, not upscaled:** for 1080p, generate at 1080p (LTX-2.5 renders it in two stages itself). "⤡ Upscale" (RelayVSR) is still there but not recommended: with fast motion it rounded and oversharpened edges and invented content.
- **On a Radeon:** LTX-2.5 starts at 1280 × 704; 1080p has not run safely there yet, and Generate warns when you pick it.
- **Melted print on a product** (MiniMax H3 product replacement, LTX, Wan): "🏷 Restore print" puts the real print from a sharp picture of the same product side back onto the video, as soft as the video around it; for a photo, drag a rectangle over the label. Where a shot is not found (a small product next to a face), drag a rough box around the product on that shot. CPU only.
- **A short prompt:** 4 to 8 sentences in the present tense: shot, place and light, action, people, camera, sound. Name loud sounds explicitly; sounds described as soft come out quiet (NVAI-open raises them to −23 LUFS).
- **Stillness in one positive sentence** ("sits perfectly still like a statue"): with a short prompt the figure moved 38 to 49 % less. Don't mention what should not happen, not even negated.
- **Calm voices:** "shouts" turns into a grimace, "says firmly in a rough, deep voice" stays calm.
- **Faces:** keep the face large and make the start image with FLUX 3 from a frontal photo. For a camera that must not move, choose "Loop" (still camera) or "Start and end"; the price: water and smoke stand still too. Let people speak only with their face in the shot, about 2 words per second, and pick from a few variants by ear.
- **Clear eyes while singing:** keep shaking and bouncing out of the prompt, fix the camera to the vehicle and name the gaze ("His eyes stay wide open and he looks straight into the camera."). With the same seed this kept the eyes open and sharp in 7 of 7 close-ups; start image compression 18 did not help.
- **Moving background:** only what the prompt names moves. Describe water, smoke, rain, lights in puddles or a slow camera move explicitly; a night street with a locked-off camera and nothing named stood still.
- **Rain from the first frame:** the video keeps the start image exactly, so put rain or snow into the start image first (FLUX 3 edit), then animate without a loop.
- **Double eyes in a crossfade:** right-click the incoming clip in the Studio → "Align heads in the crossfade".
- **Two clips without a seam:** "Chain to" in the Studio or "Extend"; the second clip takes over the last second of the first. If a scene shows "outdated", the scene before it got a new take: render it again or keep it.
- **Faces need pixels:** with a whole figure in 1080p the head is only about 100 px and the eyes come out uneven, in images and in video. Show people from the knees up or closer and check the eyes at full size. For a walking person, render several seeds with best quality (DFR) and keep the cleanest: the eyes vary strongly from seed to seed.
- **Backlight:** put a light in haze low behind the legs; at head height it glows through hair and helmet.
- **Same person, a new outfit in each clip:** take the frame where you cut a clip, change only the outfit (edit it with FLUX 3 and name the framing) and use it as the start image of the next clip; a short crossfade then looks like a morph. Start the next clip a few frames in, after its slow start, or the eyes double in the crossfade. If the person walks toward the camera, cut each clip early (about 1.25 s), or they come too close by the last outfit. End images made from the next clip's start image change the helmet and the street in the middle of a clip.
- **Length:** a 16 GB card holds about 8.5 seconds of 1080p at the best quality in one go (8 seconds took just under 9 minutes); make longer scenes from several clips.
- **MiniMax H3:** in the EU, the UK, South Korea and the USA only with a license of your own from MiniMax, private use and the results included. It tends to slow motion, so describe the pace of every movement. Keep the preselected 20 steps (16 save a fifth); with the turbo LoRA side action and sound went missing.
- **Camera and motion from a blocking:** a grey animation from Blender as the layout video (LTX-2.5, or MiniMax H3 Reference as `<Video 1>`); with MiniMax one character sheet per person, each bound to a mannequin color. [Example](docs/BLOCKING.md)

</details>

<details><summary><b>Studio and sound</b></summary>

- **Subtitles from your own recording:** select the clip, "Subtitles from the sound", choose the language (Turkish, German, Arabic …) or let Whisper detect it. Each sentence gets its own timing, is burned in and goes into the SRT; the sound stays untouched. Correct mishearings on the text track, the corrections stay. [Studio](docs/STUDIO.md)
- **Music video to your own song:** the assistant's first path, or the song on A1 and "♪ To the song" per scene: "Lip sync" only where someone sings with the mouth visible (with vocals in the sound every visible mouth sings along), "Backing only" for band and action. After conforming, "Align all clips to the song" (clips were up to 0.9 s off before). Step by step: [docs/MUSIC_VIDEO.md](docs/MUSIC_VIDEO.md)
- **Cut it yourself:** "Conform" only puts the chosen takes into the edit; trim and arrange them, then export. For clean cross dissolves every outgoing clip needs half a second of its own material.
- **Sound effects:** describe the sound, not the scene ("heavy metal sword clash, single impact, bright metallic ring"), and what touches what ("knuckles on wood"); 3 to 8 seconds are enough. Make several and listen.
- **Music:** one sentence with genre, instruments, drums and mood, then "BPM: 100."; there are no vocals.
- **Narrator voice:** describe gender, age, pitch, pace and mood in one sentence. The same description sounds different with every seed, so pick the best take and use it as the recording for all further lines.
- **Your own voice:** "record it yourself", read the suggested text aloud to the end (about ten seconds), in the language of your lines if you can. It stays under "My voices" for every project. "Accent or dialect" keeps your way of speaking or drops the accent.
- **A real person's voice:** "from a recording" plus the language. Chatterbox finds the best 10 seconds itself, renders three takes and puts the best first; it matched a real speaker at 0.90 to 0.96, Qwen3-TTS at 0.47 to 0.95. It also speaks Turkish and 18 more languages. For a video, speak the line first and give it to LTX-2.5 as its sound: LTX invents a new voice otherwise.
- **Singing in your voice:** a song with one lead voice; try 30 seconds first. Too quiet or too much echo: change the mix and press "Sing it" again, that takes seconds.
- **Someone speaks your recording:** for the most exact lips choose LongCat under "Video", with a picture from the waist up and clear speech without music; describe posture and gaze in the prompt, not the line. "Photo that speaks" is much quicker and moves only the face.

</details>

<details><summary><b>More</b></summary>

- **Your own LoRA:** the assistant under "Create/Edit LoRA" leads through it; 24 images of the character in different poses and settings, every one checked at full size; 20 epochs take about 2 h 10 min on an RTX 5060 Ti, and with the preset our characters showed at strength 1. Name colors such as ears and nose in the prompt. No images from FLUX 3, its license forbids training other models with them. [How it works](docs/LORAS.md#training-your-own-lora)
- **3D:** one object on a plain background, without floor or shadow; both would end up in the mesh.
- **Old photos:** leave it on "Automatic", put known colors into the hints ("his suit is dark brown") and compare both variants at full size.
- **A face in a new scene on the Mac:** put the photo under "Reference images", not "Start image", say who it is (woman or man, age, hair) and describe the new scene. The assistant's "A face from a photo" asks for this.

</details>

The same list with the measurements, written for Claude Code: [docs/CLAUDE_CODE.md](docs/CLAUDE_CODE.md#recommended-settings-at-a-glance)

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

Then just ask your agent: "Make a weathered wooden barrel as a 3D model and put it into Assets/Generated/Meshes". Claude, for example, picks a model, asks before a download, generates, and copies the result into your project. "Models → AI agents (MCP)" in the app shows your address with entries to copy. Setup and all tools: [docs/CLAUDE_CODE.md](docs/CLAUDE_CODE.md)

Good to know: NVAI-open computes everything on your PC, but Claude Code itself runs at Anthropic. Your messages and the pictures it looks at go there. If you want that part to stay at home as well, an AI on your own computer is possible too: [Strata](https://github.com/Niko1221/Strata), for example, runs Qwen 4 locally and connects it to Claude Code, OpenCode and other agents. It then shares the graphics card with NVAI-open.

### Graphics cards and uncensored models

NVAI-open picks the right model versions for your card: NVFP4 on an RTX 50, INT8 on RTX 20, 30 and 40. With several cards it uses the strongest one or the one you choose, also across makers, and when you put in another card it offers to switch over ([details](docs/CARDS.md#another-card-or-several)). Radeon cards work experimentally: from the RX 6600 up with ROCm, the RX 5000, RX 6500/6400 and older Radeons through Vulkan (on the RX 5000 and RX 6500/6400 ROCm can be chosen instead). Intel Arc cards also run through Vulkan. Which models each card gets, with measurements: [docs/CARDS.md](docs/CARDS.md). Testers are very welcome in [#2](https://github.com/Mantux775/NVAI-open/issues/2). Details: [docs/INSTALL.md](docs/INSTALL.md)

NVAI-open has no content filter of its own. The model list marks every model as censored, partly censored or uncensored, and more models and LoRAs from Hugging Face and Civitai are under "Models" → "Search models and LoRAs". Respect the law and each model's license; the FLUX 3 license, for example, requires a review of every image before it is published. Overview: [docs/MODELS.md](docs/MODELS.md#censored-or-uncensored)

### Mac app, PhotoCraft add-on, iOS

- **Mac:** a native app for Apple Silicon. Images with FLUX.2 Klein and Z-Image Turbo (generate, edit, fill, reference images, LoRAs), character cards, restoring old photos, music and sounds with Stable Audio 3, a narrator voice with Qwen3-TTS, short videos with LTX-Video (bigger video models from 16 GB of memory, with sound from 32 GB), the Studio with its assistant, and audio forensics with review packages. When your Mac is too small for the big models, it can compute with FLUX 3, LTX-2.5 and LongCat on a [rented server](docs/REMOTE_GPU.md#on-the-mac). It guides you the same way as on Windows, with the step bar, the time on every button and the job list. On a Mac mini M1 with 8 GB, 30 seconds of music take about 13 seconds and 2 seconds of video about 95 seconds.
- **[PhotoCraft](https://github.com/storytold/photocraft) add-on:** select an area in this great open-source photo editor, fill it, rework it or restore it, and the result comes back as a layer. Tested with PhotoCraft 0.23.1. Thanks to the PhotoCraft developers for such a well-scriptable editor.
- **iOS (closed beta):** a 3D scanner that turns photos of real objects into models. Tell me in an issue if you would use it.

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
- [docs/CLAUDE_CODE.md](docs/CLAUDE_CODE.md): using NVAI-open from Claude Code and other AI agents
- [docs/MAKING_OF.md](docs/MAKING_OF.md): how Claude built a video in the Studio
- [docs/SHORT_FILM.md](docs/SHORT_FILM.md): a short film from a hand sketch, step by step with screenshots
- [docs/FOLDING_CITY.md](docs/FOLDING_CITY.md): a film shot from a grey Blender blocking with MiniMax H3, step by step
- [docs/DOCK_ORGANIZER_VIDEO.md](docs/DOCK_ORGANIZER_VIDEO.md): a promo video for a Mac app, with automated screen recordings
- [docs/JEVERATION.md](docs/JEVERATION.md): Jeveration, an image in one pass of a language model (drafts in the app since 1.2.0)
- [photocraft-addon/](photocraft-addon/): source of the PhotoCraft add-on

---

## Video

<p align="center">
  <a href="https://www.youtube.com/watch?v=n_5TX-D3pu0"><img src="docs/images/tutorial-tour-video.jpg" width="160" alt="YouTube: tutorial, a quick tour through NVAI-open"></a>
  <a href="https://www.youtube.com/watch?v=kEA7QoPs-Yc"><img src="docs/images/tutorial-hardware-video.jpg" width="160" alt="YouTube: tutorial, your graphics card and the right models"></a>
  <a href="https://www.youtube.com/watch?v=7WPE_Ceu0p4"><img src="docs/images/tutorial-first-steps-video.jpg" width="160" alt="YouTube: tutorial, first steps in the NVAI Studio"></a>
  <a href="https://www.youtube.com/watch?v=v7fml0cvu4U"><img src="docs/images/tutorial-timeline-video.jpg" width="160" alt="YouTube: tutorial, the timeline of the NVAI Studio"></a>
  <a href="https://www.youtube.com/watch?v=FlT0-Pr_qVE"><img src="docs/images/tutorial-scenes-video.jpg" width="160" alt="YouTube: tutorial, add a new scene to your film in the NVAI Studio"></a>
  <a href="https://www.youtube.com/watch?v=34enk1_kNP0"><img src="docs/images/tutorial-assistant-video.jpg" width="160" alt="YouTube: tutorial, the assistant and its helpers"></a>
  <a href="https://www.youtube.com/watch?v=xSUUx9k5Dz8"><img src="docs/images/tutorial-cards-video.jpg" width="160" alt="YouTube: tutorial, character cards, people who stay the same in every scene"></a>
  <a href="https://www.youtube.com/watch?v=umGTBNpHDSI"><img src="docs/images/tutorial-generate-video.jpg" width="160" alt="YouTube: tutorial, Generate, a sound, a picture and a video that listens to the sound"></a>
  <a href="https://www.youtube.com/watch?v=smOeazFuHh8"><img src="docs/images/tutorial-clip-goes-wrong-video.jpg" width="160" alt="YouTube: tutorial, when a clip goes wrong, where to look and what helps"></a>
  <a href="https://www.youtube.com/watch?v=loG5B4s_QWU"><img src="docs/images/tutorial-lettering-video.jpg" width="160" alt="YouTube: tutorial, lettering that stays readable on a product in the video"></a>
  <a href="https://www.youtube.com/watch?v=phnoj4Hh854"><img src="docs/images/tutorial-old-photos-video.jpg" width="160" alt="YouTube: tutorial, old photos, repaired, colored and put into your film"></a>
  <a href="https://www.youtube.com/watch?v=6DK2TCygtzU"><img src="docs/images/tutorial-photo-alive-video.jpg" width="160" alt="YouTube: tutorial, an old photo comes to life"></a>
  <a href="https://www.youtube.com/watch?v=QudjrfA-5as"><img src="docs/images/tutorial-your-voice-video.jpg" width="160" alt="YouTube: tutorial, your own voice tells the story"></a>
  <a href="https://www.youtube.com/watch?v=-zWQE0z76NQ"><img src="docs/images/tutorial-music-video.jpg" width="160" alt="YouTube: tutorial, music and sounds for your film"></a>
  <a href="https://www.youtube.com/watch?v=QYdmJrYLmRo"><img src="docs/images/tutorial-share-video.jpg" width="160" alt="YouTube: tutorial, share your film, wide or upright for phones"></a>
  <a href="https://www.youtube.com/watch?v=bhqxoSbUvAc"><img src="docs/images/tutorial-remote-gpu-video.jpg" width="160" alt="YouTube: tutorial, rent a strong graphics card"></a>
  <a href="https://www.youtube.com/watch?v=9u4W0gJ2H4E"><img src="docs/images/tutorial-agent-video.jpg" width="160" alt="YouTube: tutorial, an AI agent builds a small film in the NVAI Studio"></a>
</p>

<p align="center">Tutorials on YouTube, told in the maker's own voice. Each has a <a href="docs/tutorials/README.md">page with every step in pictures</a>: from the quick tour and the first steps in the Studio to your own narrator voice, music, old photos that move, and an AI agent that builds a small film.<br>
Tutorials auf YouTube, erzählt mit der eigenen Stimme. Zu jedem gibt es eine <a href="docs/de/tutorials/README.md">Seite mit jedem Schritt in Bildern</a>: vom Rundgang und den ersten Schritten im Studio bis zur eigenen Erzählstimme, Musik, alten Fotos, die sich bewegen, und einem KI-Agenten, der einen kleinen Film baut.</p>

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

## Deutsch

<p align="center"><b>Privatsphäre zuerst: ein Studio für Filme, Bilder, Stimmen, Musik und 3D-Modelle,<br>das auf deinem eigenen Rechner läuft.</b></p>

<p align="center">Was du machst, bleibt bei dir: keine Cloud, kein Abo, keine Credits. Es rechnet deine eigene Grafikkarte. Die Oberfläche fühlt sich vertraut an, wie ein Schnittprogramm, das du schon kennst: links das Material, in der Mitte die Vorschau, unten die Zeitleiste. Deine Figuren bleiben von Szene zu Szene erkennbar, und du siehst immer, wie lange ein Schritt dauert. Wenn du magst, übernimmt Claude Code oder ein anderer KI-Agent das Klicken für dich.</p>

<p align="center">Ich habe es für meine eigenen Projekte „vibegecodet“, jetzt gehört es auch dir: kostenlos und Open Source (MIT), für NVIDIA, AMD Radeon, Intel Arc und Mac.</p>

<p align="center">Ein 15-Minuten-Film kostet hier rund 4 € Strom. <a href="docs/de/KOSTEN.md"><b>Was würde es bei Online-Anbietern kosten?</b></a></p>

### Hallo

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
<td width="33%" valign="top"><a href="#bilder"><img src="docs/images/feature-images.jpg" width="280" alt="Eine Astronautin, ein Reiseplakat von Lissabon und eine Wanderin"></a><br><b><a href="#bilder">Bilder</a></b><br>FLUX 3, Qwen-Image-2512, Krea 2, MOSS-Image und viele mehr, jedes mit seinen besten Einstellungen.</td>
<td width="33%" valign="top"><a href="#bilder-bearbeiten-erweitern-und-füllen"><img src="docs/images/feature-extend.jpg" width="280" alt="Ein Löwe in der Savanne; ein Rahmen zeigt das ursprüngliche Bild, alles darum herum ist neu"></a><br><b><a href="#bilder-bearbeiten-erweitern-und-füllen">Erweitern, füllen, ändern</a></b><br>Zeig mehr von einem Bild, nimm etwas heraus oder sag in einem Satz, was anders sein soll.</td>
<td width="33%" valign="top"><a href="docs/de/tutorials/alte-fotos.md"><img src="docs/images/feature-old-photos.jpg" width="280" alt="Ein altes, zerkratztes Foto einer Frau mit Keksen, daneben restauriert und in Farbe"></a><br><b><a href="docs/de/tutorials/alte-fotos.md">Alte Fotos</a></b><br>Kratzer, Risse und Flecken verschwinden, und aus Schwarzweiß wird Farbe.</td>
</tr>
<tr>
<td width="33%" valign="top"><a href="docs/de/tutorials/foto-lebendig.md"><img src="docs/images/feature-photo-alive.jpg" width="280" alt="Eine junge Frau in einer alten Küche lächelt und hält einen Teller mit Keksen"></a><br><b><a href="docs/de/tutorials/foto-lebendig.md">Ein Foto wird lebendig</a></b><br>Der Vorhang weht, sie schaut auf und lächelt: ein paar Sekunden aus einem einzigen Bild.</td>
<td width="33%" valign="top"><a href="docs/de/LORAS.md"><img src="docs/images/feature-loras.jpg" width="280" alt="Derselbe Leuchtturm als Foto, als Aquarell und als Holzschnitt"></a><br><b><a href="docs/de/LORAS.md">Dein eigener Look</a></b><br>Nimm LoRAs von Hugging Face oder Civitai oder trainiere deine eigene Figur oder deinen Stil.</td>
<td width="33%" valign="top"><a href="#3d-vom-bild-zum-modell"><img src="docs/images/feature-3d.jpg" width="280" alt="Das Bild einer Holzkiste, daneben das 3D-Modell"></a><br><b><a href="#3d-vom-bild-zum-modell">3D-Modelle</a></b><br>Aus einem Bild wird ein GLB-Modell für Unity, Blender oder jede Engine, mit Texturen über TRELLIS.2.</td>
</tr>
<tr><th colspan="3" align="left">Stimme, Musik und Klang</th></tr>
<tr>
<td width="33%" valign="top"><a href="docs/de/tutorials/eigene-stimme.md"><img src="docs/images/feature-voice.jpg" width="280" alt="Eine Mutter liest ihren zwei Kindern aus einem alten Buch vor"></a><br><b><a href="docs/de/tutorials/eigene-stimme.md">Deine eigene Stimme</a></b><br>Lies einmal einen kurzen Text vor, und jeder Satz deines Films klingt nach dir, in 22 Sprachen.</td>
<td width="33%" valign="top"><a href="docs/de/GESANG.md"><img src="docs/images/feature-singing.jpg" width="280" alt="Ein Vater singt in der Küche in einen Holzlöffel"></a><br><b><a href="docs/de/GESANG.md">Sing es selbst</a></b><br>Eine kurze gesprochene Aufnahme reicht, und das Lied wird mit deiner Stimme neu gesungen.</td>
<td width="33%" valign="top"><a href="docs/de/tutorials/musik-und-klang.md"><img src="docs/images/feature-music.jpg" width="280" alt="Zwei Kinder schauen in ein leuchtendes Buch, goldene Funken steigen auf"></a><br><b><a href="docs/de/tutorials/musik-und-klang.md">Musik und Klang</a></b><br>Ein Satz gibt dir Instrumentalmusik bis fünf Minuten oder eine Tür, die knarrt.</td>
</tr>
<tr><th colspan="3" align="left">So, wie du es magst</th></tr>
<tr>
<td width="33%" valign="top"><a href="docs/de/KARTEN.md"><img src="docs/images/feature-graphics-card.jpg" width="280" alt="Eine Frau im grünen Kapuzenpullover neben ihrem Rechner mit grünen Lüftern"></a><br><b><a href="docs/de/KARTEN.md">Deine Grafikkarte</a></b><br>NVIDIA, AMD Radeon mit ROCm, Intel Arc und ältere Karten mit Vulkan, dazu Macs. Auf RTX-Karten braucht MiniMax H3 <a href="#tela-und-minimax-beschleunigung">rund die halbe Zeit</a>.</td>
<td width="33%" valign="top"><a href="docs/de/tutorials/remote-gpu.md"><img src="docs/images/feature-remote-gpu-de.jpg" width="280" alt="Das Menü mit der Wahl zwischen diesem PC und einem gemieteten Server"></a><br><b><a href="docs/de/tutorials/remote-gpu.md">Remote-GPU</a></b><br>Für ein Projekt, das deine Karte nicht schafft, mietest du stundenweise eine. Die App und deine Projekte bleiben auf deinem PC.</td>
<td width="33%" valign="top"><a href="docs/de/tutorials/ki-agent.md"><img src="docs/images/feature-agent.jpg" width="280" alt="Ein Schneemann mit roter Mütze schaut zu einem Rotkehlchen auf seinem Arm"></a><br><b><a href="docs/de/tutorials/ki-agent.md">Ein KI-Agent hilft dir</a></b><br>Claude Code oder ein anderer Agent macht Bilder, Klänge oder einen ganzen kleinen Film für dich.</td>
</tr>
</table>

Auch dabei: [Ton aufräumen und Ton-Forensik](docs/de/AUDIO.md) für Aufnahmen von vielen Stunden, ein [Add-on für den Bildeditor PhotoCraft](#mac-app-photocraft-add-on-ios-1), [unzensierte Modelle ohne eigenen Filter](#grafikkarten-und-unzensierte-modelle) (für das, was du erzeugst, bist du selbst verantwortlich) und eine Oberfläche in fünf Sprachen.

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
- **Codex und Gemini auch** (1.13.0): Unter „Modelle → KI-Agenten (MCP)“ steht der Befehl für Claude Code, Codex und Gemini CLI zum Kopieren. [Für KI-Agenten](docs/CLAUDE_CODE.md) (englisch)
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

### Tela und MiniMax: Beschleunigung

MiniMax H3 macht Bild und Ton in einem. Auf einer RTX 50 mit mindestens 40 GB Arbeitsspeicher rechnet NVAI-open es in ComfyUI 0.50, auf einer RTX 30 oder 40 und mit weniger Speicher mit [tela](https://github.com/sfumato-ai/tela), das weniger davon braucht. Beide lassen weg, was das Bild nicht braucht, mit Spark (dünn besetzte Attention) und einem Schritt-Cache, und brauchen rund die halbe Zeit von ComfyUI 0.46. Selbst wählen kannst du unter „Modelle → Deine Hardware“. Gemessen in ComfyUI 0.50 auf einer RTX 5060 Ti mit 16 GB, ein Clip von 5,2 s, samt Laden:

| Schritt | Größe | Zeit | Wofür |
|---|---|---|---|
| **Entwurf zuerst**, der erste von zwei Durchgängen | 1920&nbsp;×&nbsp;1056, weich | rund 4:30 min | einen Take aussuchen: Bewegung, Lippen und Ton stehen |
| **⇧ Final** aus dem Entwurf | 1920&nbsp;×&nbsp;1056 | rund 3:15 min dazu | genau dieser Clip, scharf |
| **Bestes Bild**, beide Durchgänge in einem | 1920&nbsp;×&nbsp;1056 | 6:26 min | die fertige Einstellung: feinere Haut, Zähne, Haare und Stoffe |
| **Bestes Bild, 10,1 s** am Stück | 1920&nbsp;×&nbsp;1056 | 13:39 min | ein längerer Satz oder eine ruhige Einstellung ohne Schnitt |
| **Finalisieren** | 1920&nbsp;×&nbsp;1056 | rund 4:45 min dazu | der Clip, den du behältst: noch feiner, Lippen und Ton bleiben |

![Dasselbe Gesicht im selben Moment: links ein einzelner Durchgang in 1344 × 768, rechts das beste Bild in 1920 × 1056](docs/images/minimax-best-picture-de.jpg)

**Am wichtigsten ist das Startbild:** scharf und mit großem Gesicht. Einstellungen ersetzen es nicht: Mehr Schritte, CFG oder das volle 33-Mrd.-Modell brachten nichts Sichtbares.

<details><summary><kbd>&nbsp;Gut zu wissen&nbsp;▾&nbsp;</kbd></summary>

- **Prompt:** NVAI-open schickt ihn im Format von MiniMax, das gab 14 bis 32 % schärfere Gesichter ohne Mehrzeit.
- **„Bestes Bild“** braucht zwei Zusatzdateien (4,5 GB, „Zusätze laden“). Sind sie da, ist es ab 40 GB Arbeitsspeicher vorgewählt.
- **Geeignet für** Sprache und ruhige Einstellungen mit Gesichtern ab rund 200 px. Für lebhafte Szenen LTX-2.5 nehmen: 5 s mit DFR in 1920 × 1088 aus einem Startbild in rund 4 min, mit mehr Bewegung.
- **Länge auf 16 GB:** „Bestes Bild“ ist in ComfyUI bis 10,1 s am Stück gemessen, dabei waren 44 GB Arbeitsspeicher belegt. Mit tela schafft ein einzelner Durchgang in 1080p bis 7,3 s ohne Sprung.
- **Woher das Tempo kommt:** Ein einzelner Durchgang von 5,2 s in 1920 × 1088 dauert in ComfyUI 0.50 11:22 min, mit tela 12:32 min und in ComfyUI 0.46, das weder Spark noch einen Schritt-Cache kennt, 20:07 min (alle mit der INT8-Fassung; mit NVFP4 braucht tela 11:12 min). [Dasselbe mit und ohne diese Techniken](docs/de/MINIMAX_LANGE_CLIPS.md#tela-und-comfyui-mit-denselben-techniken). RTX 30/40 sind noch nicht gemessen.

</details>

[Bestes Bild im Einzelnen](docs/de/MINIMAX_QUALITAET.md#bestes-bild-startbild-und-zwei-durchgänge) · [Alle Messungen](docs/de/MINIMAX_QUALITAET.md) · [Lange Clips](docs/de/MINIMAX_LANGE_CLIPS.md) · [Tempo-Vergleich](docs/de/MODELLE.md#minimax-h3-seit-0518). MiniMax H3 braucht in der EU, in Großbritannien, Südkorea und den USA eine [eigene Lizenz](docs/de/MODELLE.md#minimax-h3-seit-0518).

### Studio: ganze Videos aus Szenen

Das Studio ist der erste Reiter, wenn NVAI-open startet. Oben komponierst du: Szenen mit Prompt auf Bahnen für Bild, Sprecher, Musik und Klang, dazu Marker, die sagen, was wohin kommt. Unten schneidest du die echten Clips. Eine Schrittleiste zeigt, wo das Projekt steht, von der Idee bis zum Export, und ein Knopf macht den nächsten Schritt samt der Zeit, die er braucht. Der Export nutzt den Video-Encoder deiner Grafikkarte, in der Lautheit von YouTube.

<details><summary><kbd>&nbsp;Alle Funktionen&nbsp;▾&nbsp;</kbd></summary>

- **Assistent:** neu im Studio? „✨ Assistent“ führt dich in sieben Schritten durch ein ganzes Video, mit den besten Modellen für deine Hardware und der zu erwartenden Zeit.
- **Zustand je Szene:** Jede Szene sagt, was fehlt, wartet oder rechnet. Bekam die Szene, an die sie anschließt, einen neuen Take, steht sie auf „veraltet“, mit „Neu rechnen“ oder „So lassen“. Rechtsklick oder × entfernt eine Szenenkarte, Ziehen sortiert um.
- **Schneiden:** Auswahl, Schneiden und Magnet mit ihren Tasten, Rechtsklick-Menüs, Geschwindigkeit in Prozent, Überblendung, Abblende und Wischblende, Zoomen mit Keyframes, Video- und Tonspuren mit Auge und Stummschalter.
- **Nahtlose Einstellungen:** „Anschluss an“ lässt einen Clip den vorigen fortsetzen, so gehen zwei Einstellungen ohne Sprung ineinander über.
- **Vorlagen und Zusätze:** Je nach Modell nimmt eine Szene Referenzbilder, ein Endbild oder eine Schleife, ein grobes Layout-Video für Kamera und Bewegung oder eine Beschreibung des Tons.
- **Stimmen und Figuren:** Sprecher-Szenen sprechen ihren Text mit Qwen3-TTS, eine Stimme aus einer Aufnahme mit Chatterbox (19 Sprachen), und ein Sprecher behält über alle Zeilen dieselbe Stimme. Eine Figur bündelt Aussehen aus einer LoRA (auch einer selbst trainierten) und Stimme; eine Videoszene spricht einen Satz mit den Lippen.
- **Material und Qualität:** Jedes Projekt hat einen eigenen Ordner und lässt sich als ZIP-Datei für einen anderen Rechner packen. Videoszenen werden zusätzlich verlustfrei aufbewahrt, komprimiert wird erst beim Export (42,3 statt 37,7 dB PSNR bei einem YouTube-Export).
- **Export:** YouTube 1080p und 4K, Shorts, AV1, ein verlustfreier Master (MKV) oder ProRes 4444 für andere Schnittprogramme.
- **Claude Code** baut dir auf Wunsch das ganze Video per MCP, während du zusiehst. NVAI-open für Mac hat das Studio auch, mit demselben Projektformat.

</details>

Schritt für Schritt: [docs/de/STUDIO.md](docs/de/STUDIO.md)

**Der Kurzfilm mit dem Hasen:** Somi begann als schnelle Handskizze. FLUX 3 machte daraus eine Figur und gab ihr als Bearbeitung eine müde Stimmung; jede Einstellung bekam ein Startbild, Qwen3-TTS sprach seinen Satz, Stable Audio 3 machte die Musik, und LTX-2.5 bewegte die Einstellungen im Studio, den Satz mit seinen Lippen. Claude Code bediente die App über MCP, die Entscheidungen traf ein Mensch, und die 30 Sekunden brauchten rund 50 Minuten auf einer Grafikkarte. [Schritt für Schritt mit Bildern](docs/de/KURZFILM.md) · [Der Film auf YouTube](https://www.youtube.com/watch?v=cDhmiLMU6WQ)

![Der Kurzfilm im Studio: die Einstellungen in der Bahn Bild/Video, der Satz unter Einstellung 4, die Musik über den ganzen Film; darunter der Schnitt mit den gewählten Takes](docs/images/short-film-studio-de.jpg)

### Augen bei kleinen Gesichtern

Ist eine Person klein im Bild (ab den Knien oder ganz), malen Videomodelle die Augen als verschwommene Löcher: MiniMax H3 fasst je 32 × 32 Pixel zu einer Einheit zusammen, in 1344 × 768 ist ein Gesicht von rund 105 px nur drei Einheiten hoch und ein Auge kleiner als eine. Die Pupillen fehlten schon ab dem ersten Bild, mit jedem Seed.

1. **Näher heran:** ab der Hüfte hat das Gesicht 250 px und mehr. NVAI misst in jedem neuen Bild den Augenabstand und warnt unter 40 px: So ein Gesicht zerfiel im Video, sobald sich der Kopf bewegte, ab etwa 70 px hielt es auch beim Singen; ein solches Standbild besser näher neu erzeugen als nachrechnen.
2. **Augen erst im Finalformat beurteilen:** In 1920 × 1088 blieben die Pupillen im Test. „Entwurf zuerst“ zeigt schnell die Bewegung, „⇧ Final“ macht denselben Clip danach in 1080p; Gesichter werden erst dort scharf.
3. **Gesicht nachrechnen:** „☺ Gesicht nachrechnen“ unter einem Ergebnis (Generieren) oder unter den Takes einer Szene (Studio) malt das Gesicht mit FLUX 3 aus dem Originalfoto neu und legt es in jedem Bild auf den laufenden Kopf, rund 75 s für 3 s Video. Für Clips ohne Sprechen: Mund und Lider bewegen sich danach nicht. Mit Sprechen zeichnet „☺ Gesicht mit Ton nachrechnen“ nur den Mund nach dem eigenen Ton des Clips neu, gegen breiige Zähne: rund 2,5 min für 5 s.

![Vorher und nachher: ein kleines Gesicht aus einem Video von LTX-2.5 in 1280 × 704, aus dem Foto nachgerechnet (erfundene Person, RTX 5060 Ti)](docs/images/face-recompute-de.jpg)

Hochskalieren oder ein anderer Seed helfen nicht. Mehr, mit einem Leitfaden Schritt für Schritt für ein Video, in dem eine Person die Rollen wechselt: [docs/de/AUGENKORREKTUR.md](docs/de/AUGENKORREKTUR.md)

### 3D: vom Bild zum Modell

Ein Bild eines Objekts erzeugen und daraus ein GLB-Modell machen. TripoSG, das das Setup mitbringt, baut die Form. TRELLIS.2 malt die Texturen gleich mit, braucht aber eine Installation aus dem Quelltext ([Einzelheiten](docs/de/INSTALL.md#optional-3d-worker)).

<p align="center">
  <img src="docs/images/image-to-3d-source.jpg" width="400" alt="Verwitterte Holzkiste mit Eisengriffen, erzeugt mit FLUX 3">
  <img src="docs/images/image-to-3d-turntable.webp" width="400" alt="Dieselbe Kiste als texturiertes 3D-Modell, drehend">
</p>

Schrift geht auf dem Weg zum Mesh verloren. „Vorderseite aus dem Bild übernehmen“ legt das Quellbild auf die Vorderseite des Modells:

![Ein Wegweiser: Quellbild, Mesh von TripoSG, mit der Vorderseite aus dem Bild und von hinten](docs/images/front-projection-de.jpg)

### Bilder

Vier Modelle sind empfohlen, jedes für etwas anderes. **Krea 2** wirkt am ehesten wie ein Foto (rund 18 s je Bild). **MOSS-Image** ist am stärksten bei Schrift und Layout (rund 57 s, Apache-2.0). **Qwen-Image-2512** trifft Details und Konstruktion (rund 100 s, Apache-2.0). **FLUX 3 Image Klein** bearbeitet ein Bild und lässt den Rest, wie er ist (rund 28 s). Gleicher Prompt und Seed, je ein Bild:

![Eine Astronautin mit Aufnäher: Qwen-Image-2512, FLUX 3, Krea 2 und MOSS-Image, gleicher Prompt und Seed](docs/images/compare-astronaut-de.jpg)

Auf dem Aufnäher soll „ARES VII“ stehen: MOSS-Image schrieb es am saubersten, Krea 2 schrieb „ARES VIII“.

<details><summary><kbd>&nbsp;Weitere Beispiele&nbsp;▾&nbsp;</kbd></summary>

**Jeveration** skizziert nur, aber schnell: Ein Sprachmodell schreibt das ganze Bild in einem Durchlauf, acht Entwürfe in 512 × 512 in rund zwei Sekunden (NVIDIA ab RTX 30 mit 16 GB). Den besten anklicken und „⇧ Fertigstellen“: Qwen-Image-2512 zeichnet ihn in 1024 × 1024 in rund 22 s neu, mit richtiger Schrift. Links die Entwürfe, rechts fertig:

![Zwei Jeveration-Entwürfe mit Buchstabensalat und die fertigen Bilder von Qwen-Image-2512 mit „WELCOME“ und „SUPPLIES“](docs/images/jeveration-draft-to-final.jpg)

Wie es funktioniert, Messungen und Grenzen: [docs/de/JEVERATION.md](docs/de/JEVERATION.md).

Krea 2 nimmt auch ein Bild als Stilvorlage: Der Leuchtturm behält seinen Inhalt und wird zum Aquarell oder zum Holzschnitt.

![Zwei Vorlagen von FLUX 3, Krea 2 ohne und mit Stilvorlage](docs/images/krea2-style-reference-de.jpg)

MOSS-Image schreibt Plakate und Schilder buchstabengenau. Mit seinen 50 Schritten laufen die Seilgriffe der Kiste durch Bohrungen; mit 25 hingen sie in einem von drei Bildern ohne Halt:

![MOSS-Image: Plakat mit Schrift, Kiste mit 25 und mit 50 Schritten](docs/images/moss-image-de.jpg)

Bearbeiten mit FLUX 3: „replace the rope handles with iron handles, keep everything else unchanged“.

![Bearbeiten mit Referenzbild in FLUX 3](docs/images/flux3-edit.jpg)

LoRAs bringen einem Modell einen Stil bei, zum Beispiel einen fotografischeren Look:

![Porträt ohne LoRA, mit Boreal und mit Lenovo UltraReal](docs/images/lora-realism.jpg)

Welche Modelle LoRAs nehmen, eine selbst trainierte hinzufügen und die getesteten LoRAs: [docs/de/LORAS.md](docs/de/LORAS.md).

</details>

Die vier Modelle nebeneinander, mit Prompts und Zeiten (englisch): [docs/MODEL_COMPARISON.md](docs/MODEL_COMPARISON.md). Weitere Vergleiche und Prompt-Tipps: [docs/de/MODELLE.md](docs/de/MODELLE.md). Alle Bilder in diesem README hat NVAI-open erzeugt.

### Bilder bearbeiten: erweitern und füllen

Ein Bild breiter oder höher machen, und NVAI-open malt den neuen Rand passend dazu. Oder einen Bereich markieren und füllen: Dinge entfernen, neue hinzufügen. Der Rest des Bildes bleibt, wie er war. Das Rechteck zieht man direkt in der App, dazu lässt sich eine Figur aus den Karten des Projekts wählen: Sie kommt mit ihrem eigenen Gesicht hinein.

![Rundum erweitert: Original, NVAI-open 0.5.4 und 0.5.5](docs/images/outpaint-before-after.jpg)

![Füllen mit FLUX 3: Kisten entfernt, Möwe hinzugefügt](docs/images/fill-flux3.jpg)

### Alte Fotos restaurieren

Kratzer, Staub, Risse, Flecken und Ausbleichen verschwinden, auf Wunsch bekommt das Foto Farbe, und SeedVR2 schärft und vergrößert es. „Automatisch“ sieht sich das Foto an und entscheidet, wie viel neu gemalt wird: das ganze Bild bei flächiger Alterung wie Wasserflecken, nur die beschädigten Stellen bei Staub und Kratzern auf einem sonst guten Foto. Bei 20 von 21 Testfotos lag es richtig. Beim Einfärben kommt nur die Farbe dazu, Helligkeit und Detail bleiben die des Fotos. NVAI-open für Mac kann alles davon nativ. [Tutorial mit Video](docs/de/tutorials/alte-fotos.md) · [Mehr dazu](docs/de/MODELLE.md#alte-fotos)

![Ein gealtertes Testfoto, von NVAI-open restauriert und eingefärbt, neben der Farbvorlage, aus der es gealtert wurde](docs/images/restore-car-de.jpg)

### Tipps

In jedem Reiter steht unter **Empfohlene Einstellungen**, was wir gemessen haben. Das Wichtigste:

<details><summary><b>Loslegen</b></summary>

- **Dem grünen Knopf folgen:** Unter Generieren und im Studio nennt er den nächsten Schritt und wie lange er auf deiner Karte dauert. Der erste Auftrag nach dem Start startet zusätzlich den Rechner und lädt das Modell (rund eine Minute), danach zählt nur die Rechenzeit.
- **Modelle auf eine interne SSD:** Auf einem USB-Laufwerk oder einer Festplatte dauert das Laden eines großen Modells Minuten. „Einrichten …“ im Klappmenü der Speicher-Anzeige oben misst das Laufwerk deiner Modelle und schlägt ein schnelleres vor.
- **FLUX 3 und LTX-2.5:** die Lizenz auf Hugging Face annehmen und unter „Modelle“ einen Token mit Leserecht eintragen. Schritt für Schritt: [docs/de/HUGGINGFACE.md](docs/de/HUGGINGFACE.md)

</details>

<details><summary><b>Bilder</b></summary>

- **Format vor Prompt:** Das beste Format ist vorgewählt; Hochformat für eine stehende Figur, Querformat für ein Fahrzeug, quadratisch für Gegenstände. Das Format entscheidet mehr als der Prompt.
- **Ganze englische Sätze:** zuerst der Stil, dann das Motiv mit Material, Farbe und Zustand, dann Licht und Hintergrund. Die Tageszeit nennen, sonst wird es Dämmerung.
- **Ordnen statt zählen:** „the front truck …, behind it a line of separate trucks, each with its own cab“. Ohne „separate“ verschmelzen gleiche Dinge zu einem.
- **Schrift** in Anführungszeichen, mit Ort und Art („black stencilled letters on the front read …“).
- **4 Bilder machen** und in voller Größe beurteilen, nicht als Vorschaubild.
- **Jeveration:** acht Entwürfe in zwei Sekunden, dann „⇧ Fertigstellen“ beim besten. Schrift kommt erst beim Fertigstellen; Anordnung und Licht bleiben.
- **FLUX 3:** zuerst den Stil nennen, sonst wird es ein Foto. „Prompt ausbauen lassen“ abschalten, wenn Bauweise oder Anzahl genau stimmen müssen (sonst kam in 4 von 6 Bildern eine zweite Angelschnur dazu).
- **Krea 2 und Z-Image Turbo:** den Bildausschnitt nennen („medium shot from the waist up, his whole head inside the frame“), sonst fehlt womöglich der Kopf; Z-Image braucht dazu „with space above it“.
- **MOSS-Image:** das fertige Bild beschreiben, die Schrift in Anführungszeichen mit Ort und Schriftart angeben und bei 50 Schritten lassen.

</details>

<details><summary><b>Video</b></summary>

- **Zuerst der Weg:** nur Text, Startbild, Start und Ende, Schleife, Layout-Video oder Verlängern; angeboten wird nur, was zum Weg passt.
- **Eigene Fotos als Trickfilm:** im Projekt einen Stil wie „3D-Trickfilm“ wählen, je Person aus einem scharfen Foto eine Charakterkarte machen, dann Startbilder und Clips; der Stil geht von selbst mit. Schritt für Schritt mit Bildern: [docs/de/TRICKFILM.md](docs/de/TRICKFILM.md)
- **MiniMax H3, Bildqualität:** Der Prompt entscheidet am meisten: erst das Startbild, wie es ist, dann die Handlung mit Tempo, zuletzt die Kamera ([so schreibst du ihn](docs/de/MINIMAX_QUALITAET.md#den-prompt-schreiben)); „Prompt ausbauen“ macht das aus einer Idee. Von einem scharfen Startbild mit großem Gesicht ausgehen und 5 s oder länger rechnen. „Bestes Bild“ rechnet zwei Durchgänge, der zweite mit NVIDIAs Refiner; den Clip, der bleibt, „Finalisieren“. Für lebhafte Szenen LTX-2.5 nehmen. [Was ist gut wofür](docs/de/MINIMAX_QUALITAET.md#für-agenten-mcp-was-ist-gut-wofür)
- **Körper in schneller Bewegung** (Tanz, Sport, Akrobatik): Wan 2.2 A14B in 720p. Beim Turnen blieb der Körper in jedem Bild anatomisch richtig, wo LTX-2.5 ihn verschmierte; 5 s in rund 5 Minuten. Die Zahl der Personen nennen („exactly one dancer“).
- **1080p ist schneller:** Auf NVIDIA (ab RTX 20) rechnet LTX-2.5 die Attention vorgewählt in INT8: 5 s in 1080p in rund 160 statt 209 s, dieselben Gesichter, gleich scharf. Höchste Qualität (DFR) dauert seit 1.10.0 rund 240 s. „Entwurf zuerst“ zeigt die Bewegung nach rund 85 s, und „⇧ Final“ rechnet genau diesen Clip fertig.
- **Mehr Bewegung aus einem Startbild:** LTX-2.5 komprimiert das Startbild wie ein Videobild, seit 1.9.2 mit 33 statt 18: An drei Fahrzeug-Einstellungen bewegte sich das Bild 1,3- bis 2,7-mal so stark, Gesichter blieben gleich stabil. Je mehr sich bewegen soll, desto mehr hilft es; unter „Feineinstellung“ änderbar, 0 hält sich am engsten an das Startbild. Zurück auf 18 machte die Augen nicht schärfer (fünf Gesangs-Nahaufnahmen, Median 0,97×), es nahm nur ein Drittel der Bewegung.
- **Greenscreen:** Generieren → Greenscreen stellt eine vor Grün gefilmte Person frei und setzt sie in eine erzeugte Szene. Für die Ähnlichkeit das ganze Video freistellen: das echte Spiel mit seinem Ton, an der Person wird nichts erzeugt. Ein Startbild für LTX-2.5 mit deiner Aufnahme als Ton gibt Lippen, die dem Satz folgen, aber ein neu gezeichnetes Gesicht. [Greenscreen](docs/de/GREENSCREEN.md)
- **Grafikspeicher bei langen Läufen:** Browser-Tabs schließen, die viele Videos zeigen oder abspielen. Derselbe 1080p-Clip brauchte bei freier Karte 164 s, 328 s, solange der Browser 3 bis 5 GB hielt. Studio und Verlauf zeigen seit 1.9.2 Standbilder statt Video-Vorschauen.
- **Ist die GPU frei?** Vor langen Video- und Studio-Läufen prüft NVAI-open, ob ein anderes Programm auf der Karte rechnet (ein Spiel, ein Browser mit laufendem Video, ein anderes KI-Werkzeug), und fragt vor dem Start nach. Für volles Tempo das Programm vorher schließen.
- **MiniMax H3, ComfyUI oder tela:** Auto nimmt ComfyUI 0.50 auf einer RTX 50 mit mindestens 40 GB Arbeitsspeicher, sonst tela (einmal rund 600 MB laden). Beide sind etwa gleich schnell: 5,2 s in „Bestes Bild“ in rund 6,5 Minuten auf einer RTX 5060 Ti. Selbst wählen: „Modelle → Deine Hardware“.
- **Ein Anfang, der steht:** Nach dem Startbild steht LTX-2.5 bis 1,2 s. Das Studio erzeugt 1,4 s mehr und steigt im Schnitt danach ein (Projekteinstellung „Vorlauf nach dem Startbild“); die Handlung als schon laufend schreiben („is singing“, nicht „starts to“).
- **1080p direkt, nicht hochskaliert:** für 1080p gleich in 1080p erzeugen (LTX-2.5 rechnet dafür selbst in zwei Stufen). „⤡ Hochskalieren“ (RelayVSR) gibt es weiter, empfohlen ist es nicht: bei schneller Bewegung rundete es Kanten, schärfte sie zu stark und erfand Inhalte.
- **Auf einer Radeon:** LTX-2.5 startet mit 1280 × 704; 1080p lief dort noch nicht sicher durch, Generieren warnt bei dieser Wahl.
- **Zerlaufener Produktdruck** (MiniMax H3 beim Produktersatz, LTX, Wan): „🏷 Druck wiederherstellen“ legt den echten Druck aus einem scharfen Bild derselben Produktseite zurück aufs Video, so weich wie das Video ringsum; bei einem Foto das Etikett als Rechteck aufziehen. Wird eine Einstellung nicht gefunden (kleines Produkt neben einem Gesicht), dort ein grobes Rechteck um das Produkt ziehen. Nur CPU.
- **Ein kurzer Prompt:** 4 bis 8 Sätze im Präsens: Einstellung, Ort und Licht, Handlung, Personen, Kamera, Ton. Laute Geräusche ausdrücklich nennen; leise beschriebene kommen leise (NVAI-open hebt sie auf −23 LUFS an).
- **Stillstand in einem positiven Satz** („sits perfectly still like a statue“): Mit kurzem Prompt bewegte sich die Figur 38 bis 49 % weniger. Was nicht passieren soll, gar nicht nennen, auch nicht verneint.
- **Ruhige Stimmen:** „shouts“ wird zur Grimasse, „says firmly in a rough, deep voice“ bleibt ruhig.
- **Gesichter:** das Gesicht groß halten und das Startbild mit FLUX 3 aus einem frontalen Foto machen. Darf sich die Kamera nicht bewegen, „Schleife“ (ruhige Kamera) oder „Start und Ende“ wählen; der Preis: Wasser und Rauch stehen dann auch still. Personen nur mit Gesicht im Bild sprechen lassen, rund 2 Wörter je Sekunde, und aus ein paar Varianten nach Gehör wählen.
- **Klare Augen beim Singen:** Rütteln und Hüpfen aus dem Prompt lassen, die Kamera fest ans Fahrzeug und den Blick nennen („His eyes stay wide open and he looks straight into the camera.“). Mit gleichem Seed blieben die Augen so in 7 von 7 Nahaufnahmen offen und scharf; Startbild-Kompression 18 half nicht.
- **Bewegung im Hintergrund:** Es bewegt sich nur, was der Prompt nennt. Wasser, Rauch, Regen, Lichter in Pfützen oder eine langsame Kamerafahrt ausdrücklich beschreiben; eine Nachtstraße mit fester Kamera und ohne einen solchen Satz stand still.
- **Regen ab dem ersten Bild:** Das Video übernimmt das Startbild genau, also Regen oder Schnee erst ins Startbild setzen (Bearbeiten mit FLUX 3), dann ohne Schleife animieren.
- **Doppelte Augen in der Überblendung:** im Studio Rechtsklick auf den einlaufenden Clip → „Köpfe in der Überblendung angleichen“.
- **Zwei Clips ohne Naht:** „Anschluss an“ im Studio oder „Verlängern“; der zweite Clip übernimmt die letzte Sekunde des ersten. Steht eine Szene auf „veraltet“, bekam die Szene davor einen neuen Take: neu rechnen oder so lassen.
- **Gesichter brauchen Pixel:** Bei einer ganzen Figur in 1080p ist der Kopf nur rund 100 px groß, und die Augen werden ungleich, im Bild wie im Video. Personen ab den Knien oder näher zeigen und die Augen in voller Größe prüfen. Geht die Person, mehrere Seeds in höchster Qualität (DFR) rechnen und den saubersten nehmen: Die Augen schwanken je Seed stark.
- **Gegenlicht:** Licht im Dunst tief hinter die Beine setzen; auf Kopfhöhe leuchtet es durch Haar und Helm.
- **Gleiche Person, neue Kleidung je Clip:** das Bild nehmen, an dem ein Clip geschnitten wird, darin nur die Kleidung ändern (mit FLUX 3 bearbeiten, den Bildausschnitt nennen) und als Startbild des nächsten Clips setzen; eine kurze Überblendung wirkt dann wie ein Morph. Den nächsten Clip erst einige Bilder nach seinem Anlauf einsetzen, sonst doppeln sich in der Überblendung die Augen. Geht die Person auf die Kamera zu, jeden Clip früh schneiden (nach etwa 1,25 s), sonst ist sie bei der letzten Kleidung zu nah. Endbilder aus dem Startbild des nächsten Clips ändern Helm und Straße mitten im Clip.
- **Länge:** Eine Karte mit 16 GB trägt in 1080p mit höchster Qualität rund 8,5 Sekunden am Stück (8 Sekunden brauchten knapp 9 Minuten); längere Szenen aus mehreren Clips bauen.
- **MiniMax H3:** in der EU, in Großbritannien, Südkorea und den USA nur mit eigener Lizenz von MiniMax, auch privat und samt der Ergebnisse. Es neigt zu Zeitlupe, also jede Bewegung mit Tempo beschreiben. Bei den vorgewählten 20 Schritten bleiben (16 sparen ein Fünftel); mit der Turbo-LoRA fehlten Nebenhandlung und Ton.
- **Kamera und Bewegung aus einem Blocking:** eine graue Animation aus Blender als Layout-Video (LTX-2.5, oder MiniMax H3 Referenz als `<Video 1>`); bei MiniMax je Person ein Charakterblatt, jede an eine Puppenfarbe gebunden. [Beispiel](docs/de/BLOCKING.md)

</details>

<details><summary><b>Studio und Ton</b></summary>

- **Untertitel aus deiner eigenen Aufnahme:** den Clip wählen, „Untertitel aus dem Ton“, die Sprache wählen (Türkisch, Deutsch, Arabisch …) oder Whisper erkennen lassen. Jeder Satz bekommt seine eigene Zeit, wird eingebrannt und steht im SRT; der Ton bleibt unberührt. Verhörer auf der Textspur korrigieren, die Korrekturen bleiben. [Studio](docs/de/STUDIO.md)
- **Musikvideo zu deinem eigenen Song:** der erste Weg im Assistenten, oder den Song auf A1 und je Szene „♪ Zum Song“: „Lippensynchron“ nur, wo jemand mit sichtbarem Mund singt (mit Gesang im Ton singt jeder sichtbare Mund mit), „Nur Begleitung“ für Band und Action. Nach dem Übernehmen „Alle Clips an den Song angleichen“ (vorher lagen Clips bis 0,9 s daneben). Schritt für Schritt: [docs/de/MUSIKVIDEO.md](docs/de/MUSIKVIDEO.md)
- **Selbst schneiden:** „Übernehmen“ legt nur die gewählten Takes in den Schnitt; kürzen und anordnen, dann exportieren. Für saubere Überblendungen braucht jeder auslaufende Clip eine halbe Sekunde eigenes Material.
- **Soundeffekte:** den Klang beschreiben, nicht die Szene („heavy metal sword clash, single impact, bright metallic ring“), und was womit zusammenstößt („knuckles on wood“); 3 bis 8 Sekunden reichen. Mehrere machen und anhören.
- **Musik:** ein Satz mit Gattung, Instrumenten, Schlagwerk und Stimmung, dann „BPM: 100.“; Gesang gibt es nicht.
- **Sprecherstimme:** Geschlecht, Alter, Tonlage, Tempo und Stimmung in einem Satz beschreiben. Dieselbe Beschreibung klingt mit jedem Seed anders, also die beste Probe wählen und sie als Aufnahme für alle weiteren Zeilen nehmen.
- **Deine eigene Stimme:** „selbst aufnehmen“ und den vorgeschlagenen Text bis zum Ende vorlesen (rund zehn Sekunden), wenn möglich in der Sprache deiner Sätze. Sie steht danach in jedem Projekt unter „Meine Stimmen“. „Akzent oder Dialekt“ behält deine Sprechweise oder entfernt den Akzent.
- **Stimme einer echten Person:** „aus einer Aufnahme“ und die Sprache wählen. Chatterbox sucht die besten 10 Sekunden selbst, rechnet drei Takes und legt den besten nach vorn; es traf einen echten Sprecher mit 0,90 bis 0,96, Qwen3-TTS mit 0,47 bis 0,95. Es spricht auch Türkisch und 18 weitere Sprachen. Für ein Video den Satz zuerst sprechen und LTX-2.5 als Ton geben: Sonst erfindet LTX eine neue Stimme.
- **Gesang mit deiner Stimme:** ein Lied mit einer führenden Stimme; erst 30 Sekunden probieren. Zu leise oder zu viel Echo: die Mischung ändern und noch einmal „Singen lassen“, das dauert Sekunden.
- **Jemand spricht deine Aufnahme:** Für die genauesten Lippen unter „Video“ LongCat wählen, mit einem Bild ab der Hüfte und klarer Sprache ohne Musik; im Prompt Haltung und Blick beschreiben, nicht den Satz. „Foto, das spricht“ ist viel schneller und bewegt nur das Gesicht.

</details>

<details><summary><b>Weiteres</b></summary>

- **Eigene LoRA:** Der Assistent unter „LoRA erstellen/Bearbeiten“ führt hindurch; 24 Bilder der Figur in verschiedenen Haltungen und Umgebungen, jedes in voller Größe geprüft; 20 Epochen dauern auf einer RTX 5060 Ti rund 2 h 10 min, und mit der Vorgabe zeigten sich unsere Figuren bei Stärke 1. Farben wie Ohren und Nase im Prompt nennen. Keine Bilder aus FLUX 3, dessen Lizenz verbietet, damit andere Modelle zu trainieren. [So geht's](docs/de/LORAS.md#eigene-lora-trainieren)
- **3D:** ein Objekt vor schlichtem Hintergrund, ohne Boden und Schatten; beides landet sonst im Mesh.
- **Alte Fotos:** auf „Automatisch“ lassen, bekannte Farben in die Hinweise schreiben („his suit is dark brown“) und die zwei Varianten in voller Größe vergleichen.
- **Gesicht in neuer Szene auf dem Mac:** das Foto unter „Referenzbilder“ legen, nicht als „Ausgangsbild“, sagen, wer es ist (Frau oder Mann, Alter, Haare), und die neue Szene beschreiben. Der Assistent fragt im Weg „Gesicht aus einem Foto“ danach.

</details>

Dieselbe Liste mit den Messwerten, geschrieben für Claude Code: [docs/CLAUDE_CODE.md](docs/CLAUDE_CODE.md#recommended-settings-at-a-glance) (englisch)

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

Dann einfach deinem Agenten sagen: „Mach ein verwittertes Holzfass als 3D-Modell und leg es nach Assets/Generated/Meshes“. Claude zum Beispiel wählt ein Modell, fragt vor einem Download, generiert und kopiert das Ergebnis ins Projekt. „Modelle → KI-Agenten (MCP)“ in der App zeigt deine Adresse mit Einträgen zum Kopieren. Einrichtung und alle Werkzeuge: [docs/CLAUDE_CODE.md](docs/CLAUDE_CODE.md) (englisch)

Gut zu wissen: NVAI-open rechnet alles auf deinem PC, Claude Code selbst läuft aber bei Anthropic. Deine Nachrichten und die Bilder, die es sich ansieht, gehen dorthin. Soll auch das zu Hause bleiben, geht es ebenso mit einer KI auf dem eigenen Rechner: [Strata](https://github.com/Niko1221/Strata) zum Beispiel lässt Qwen 4 lokal laufen und schließt es an Claude Code, OpenCode und andere Agenten an. Die Grafikkarte teilt es sich dann mit NVAI-open.

### Grafikkarten und unzensierte Modelle

NVAI-open wählt die passenden Modellfassungen für deine Karte: NVFP4 auf einer RTX 50, INT8 auf RTX 20, 30 und 40. Mit mehreren Karten rechnet die stärkste oder die, die du wählst, auch über Hersteller hinweg, und nach dem Einbau einer anderen Karte bietet NVAI-open das Umstellen an ([Einzelheiten](docs/de/KARTEN.md#andere-karte-oder-mehrere)). Radeon-Karten laufen experimentell: ab der RX 6600 mit ROCm, die RX 5000, RX 6500/6400 und ältere Radeons über Vulkan (auf der RX 5000 und RX 6500/6400 lässt sich stattdessen ROCm wählen). Auch Intel-Arc-Karten rechnen über Vulkan. Welche Karte welche Modelle bekommt, mit Messungen: [docs/de/KARTEN.md](docs/de/KARTEN.md). Tester sind in [#2](https://github.com/Mantux775/NVAI-open/issues/2) sehr willkommen. Details: [docs/de/INSTALL.md](docs/de/INSTALL.md)

NVAI-open hat keinen eigenen Inhaltsfilter. Die Modellliste kennzeichnet jedes Modell als zensiert, teilweise zensiert oder unzensiert, und weitere Modelle und LoRAs von Hugging Face und Civitai gibt es unter „Modelle“ → „Modelle und LoRAs suchen“. Gesetze und die Lizenz des Modells gelten; die FLUX-3-Lizenz etwa verlangt, jedes Bild vor der Veröffentlichung zu prüfen. Überblick: [docs/de/MODELLE.md](docs/de/MODELLE.md#zensiert-oder-unzensiert)

### Mac-App, PhotoCraft-Add-on, iOS

- **Mac:** eine native App für Apple Silicon. Bilder mit FLUX.2 Klein und Z-Image Turbo (generieren, überarbeiten, füllen, Referenzbilder, LoRAs), Charakterkarten, alte Fotos restaurieren, Musik und Klänge mit Stable Audio 3, eine Sprecherstimme mit Qwen3-TTS, kurze Videos mit LTX-Video (größere Videomodelle ab 16 GB Speicher, mit Ton ab 32 GB), das Studio mit seinem Assistenten und Ton-Forensik mit Prüfpaketen. Ist dein Mac für die großen Modelle zu klein, rechnet er mit FLUX 3, LTX-2.5 und LongCat auf einem [gemieteten Server](docs/de/REMOTE_GPU.md#auf-dem-mac). Sie führt genauso wie unter Windows, mit der Schrittleiste, der Zeit auf jedem Knopf und der Auftragsleiste. Auf einem Mac mini M1 mit 8 GB dauern 30 Sekunden Musik rund 13 Sekunden und 2 Sekunden Video rund 95 Sekunden.
- **Add-on für [PhotoCraft](https://github.com/storytold/photocraft):** in diesem tollen Open-Source-Bildeditor einen Bereich auswählen, füllen, überarbeiten oder restaurieren, das Ergebnis kommt als Ebene zurück. Getestet mit PhotoCraft 0.23.1. Danke an die PhotoCraft-Entwickler für einen so gut steuerbaren Editor.
- **iOS (geschlossene Beta):** ein 3D-Scanner, der aus Fotos echter Gegenstände Modelle macht. Schreibt mir gern in einem Issue, wenn ihr ihn nutzen würdet.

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
- [docs/CLAUDE_CODE.md](docs/CLAUDE_CODE.md): NVAI-open aus Claude Code und anderen KI-Agenten nutzen (englisch)
- [docs/de/MAKING_OF.md](docs/de/MAKING_OF.md): wie Claude ein Video im Studio gebaut hat
- [docs/de/KURZFILM.md](docs/de/KURZFILM.md): ein Kurzfilm von der Handskizze an, Schritt für Schritt mit Bildern
- [docs/de/FALTENDE_STADT.md](docs/de/FALTENDE_STADT.md): eine Filmszene aus einem grauen Blender-Blocking mit MiniMax H3, Schritt für Schritt
- [docs/de/DOCK_ORGANIZER_VIDEO.md](docs/de/DOCK_ORGANIZER_VIDEO.md): ein Werbevideo für eine Mac-App, mit automatischen Bildschirmaufnahmen
- [docs/de/JEVERATION.md](docs/de/JEVERATION.md): Jeveration, ein Bild in einem Durchlauf eines Sprachmodells (Entwürfe in der App seit 1.2.0)
- [photocraft-addon/](photocraft-addon/): Quelltext des PhotoCraft-Add-ons

[![As seen on Open Source Alternatives](https://www.opensourcealternatives.to/badge-osa.svg)](https://www.opensourcealternatives.to)
