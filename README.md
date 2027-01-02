<h1 align="center">NVAI-open</h1>

<p align="center"><b>Privacy first: a studio for films, images, voices, music and 3D models<br>that runs on your own computer.</b></p>

<p align="center">What you make stays with you: no cloud, no subscription, no credits. Your own graphics card does the work. The interface feels familiar, like a video editor you already know: media on the left, preview in the middle, timeline below. It was built with <a href="docs/AGENTS_MCP.md">AI agents</a> in mind from the very start, and the Studio stands on an MCP core.</p>

<p align="center"><b>New:</b> better <a href="docs/AGENTS_MCP.md">ChatGPT (Codex)</a> support, better guides for AI agents, a <a href="docs/MODELS.md#more-models-the-search-and-your-own-files">new model search</a>. <a href="docs/MODELS.md#magi-2-since-1150">MAGI-2</a> has arrived, and it is optimized.</p>

<p align="center"><a href="#download"><b>Download</b></a> · <a href="docs/tutorials/README.md">Tutorials</a>&nbsp;<a href="docs/tutorials/README.md"><img src="docs/images/tutorials-new.svg" height="16" alt="18" title="18 tutorials"></a> · <a href="#what-you-can-do">What it does</a> · <a href="#whats-new">What's new</a> · <a href="#tips">Tips</a> · <a href="#more">Docs</a> · <a href="#videos">Videos</a> · <a href="#deutsch">Deutsch</a></p>

**Version 1.19.0 is here for Windows:** you now see when my own compute kernels are at work, "Triton" stands next to the running step and at the finished clip, and one tick switches them off for a comparison ([how they work, in 12 simple slides](https://mantux775.github.io/NVAI-open/decoder/)). With them, 5 seconds of LTX-2.5 in 1080p with sound take **107 instead of 188 seconds** on my RTX 5060 Ti ([what makes it fast](docs/PERFORMANCE.md)).

## Download

| | |
|---|---|
| Windows 10/11, NVIDIA, AMD Radeon or Intel | [NVAI-open-Setup-1.19.0.exe](https://github.com/Mantux775/NVAI-open/releases/download/v1.19.0/NVAI-open-Setup-1.19.0.exe) |
| macOS 15+ on Apple Silicon, signed and notarized | [NVAI-open-1.15.0.dmg](https://github.com/Mantux775/NVAI-open/releases/download/v1.15.0/NVAI-open-1.15.0.dmg) |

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
<td width="33%" valign="top"><a href="docs/PHOTO_TO_VIDEO.md"><img src="docs/images/feature-video.jpg" width="280" alt="A ship captain in a storm calls out his line"></a><br><b><a href="docs/PHOTO_TO_VIDEO.md">Video with sound</a></b><br>LTX-2.5 makes picture, speech and sounds in one go, in 1080p. MiniMax H3, MAGI-2 and Wan 2.2 are there too.</td>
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

### My own compute kernels, for NVIDIA and AMD

<p align="center"><a href="https://mantux775.github.io/NVAI-open/decoder/"><img src="docs/images/decoder-kernels.jpg" width="100%" alt="Decoding 5 seconds of LTX-2.5 in 1080p: 69 seconds become 23. Left the colored fields of the model's shorthand, right the finished picture of a man at the sea"></a></p>
<p align="center"><b><a href="https://mantux775.github.io/NVAI-open/decoder/">Open the presentation</a></b> (12 slides, also on the phone) · <a href="docs/KERNELS.md">Technical guide, also for a plain ComfyUI</a> · <a href="docs/PERFORMANCE.md#the-decoder-of-ltx-25">All measurements</a></p>

LTX-2.5 writes its video in a shorthand, and turning that back into pixels took more than a third of the time of a clip. So I wrote my own compute kernels for it: 5 seconds in 1080p now decode in **23 instead of 69 seconds** on my RTX 5060 Ti, and the picture stays the same. The presentation explains in simple words how that works, with pictures from a real run.

The same kernels are there for NVIDIA cards from RTX 30 on and, since 1.18.0, for the AMD Radeon RX 7000 and RX 9000. I don't have a Radeon: there they are checked in an emulator, and nobody has timed them yet. If you have one, I would love to see [your numbers](docs/CARDS.md#own-kernels-radeon).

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

### One prompt, seven shots

A woman steps out of a tavern into a patch of black ink, and the ink turns her maid outfit into a goth outfit. Seven shots with sound, 15 seconds in one piece, from one prompt and one character sheet.

<p align="center"><a href="https://www.youtube.com/watch?v=AN57bXN5twg"><img src="docs/images/tavern.webp" width="100%" alt="A woman in a maid outfit steps out of a tavern into black ink, a cocoon closes around her, and she steps out in a goth outfit with a sword"></a></p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=AN57bXN5twg">Watch it with sound on YouTube</a></sub></p>

MiniMax H3 Reference took 24 minutes for it on an RTX 5060 Ti with 16 GB. The prompt is by Yukiwqno, and u/ArjanDoge showed that it runs on 16 GB. How it was made, with all times and what was wrong on the character sheet: [The tavern transformation](docs/TAVERN_TRANSFORMATION.md). MiniMax H3 needs its own license in the EU, the UK, South Korea and the USA.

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

January 2027: NVAI-open 1.19.0 for Windows ([release notes](https://github.com/Mantux775/NVAI-open/releases/tag/v1.19.0)), 1.15.0 for Mac

- **See the own compute kernels at work** (1.19.0): "Triton" at the running step and at the finished clip shows that they compute. One tick in the advanced settings switches them off for a comparison. [Check it yourself](docs/PERFORMANCE.md#check-it-yourself)
- **Own compute kernels for Radeons** (1.18.0, experimental): LTX-2.5 can now use them on the RX 7000 and RX 9000 as well. Every card checks them itself first; nobody has timed them there yet. [Kernels on Radeons](docs/CARDS.md#own-kernels-radeon)
- **Two graphics cards share the work** (1.17.1): the second NVIDIA card finishes clips, makes images and speaks the voices; on both, a MOSS-Image picture takes 69 instead of 89 s. New: a short test. [Two NVIDIA cards](docs/CARDS.md#two-nvidia-cards)
- **LTX-2.5 much faster** (1.16.0): 5 seconds in 1080p with sound in 107 instead of 188 s, thanks to 22 compute kernels written for it, and up to 20 seconds in one piece. Images gain up to 34%. [What makes it fast](docs/PERFORMANCE.md)
<details><summary><kbd>&nbsp;Read more&nbsp;▾&nbsp;</kbd></summary>

- **MAGI-2 has arrived** (1.15.0): a model with 482 billion parameters makes Full HD clips with sound on a card with 16 GB. 5 seconds take about 15 minutes on my RTX 5060 Ti. Non-commercial use only, videos included. [MAGI-2](docs/MODELS.md#magi-2-since-1150)
- **A new model search** (1.15.0): it reads how a model is built and tells you whether it runs here. Models that are already on your PC can join in as well. [How it works](docs/MODELS.md#more-models-the-search-and-your-own-files)
- **Better with ChatGPT (Codex)** (1.15.0): Codex now gets the rules and the guides by itself and in full. Before, most of them were cut off on the way. [For AI agents](docs/AGENTS_MCP.md)
- **Deleted by mistake?** (1.15.0): the trash in the History keeps what you delete for a day, and one click brings it back. [Studio](docs/STUDIO.md)
- **Music videos in time** (1.14.0): whoever plays along to your song is on the beat much more often, in 8 of 12 drafts instead of none of 5. [Music video](docs/MUSIC_VIDEO.md)
- **10 seconds in one piece** (1.13.0): with ComfyUI 0.50, MiniMax H3 takes 43% less time, and a calm close-up runs up to 10 seconds in 1080p, without a cut and without a jump. An RTX 5060 Ti takes under 14 minutes. [How it works](docs/MINIMAX_QUALITY.md#best-picture-start-image-and-two-passes)
- **Change things in a finished clip** (1.12.4): give somebody a new sweater, and the room, the camera and the face stay your real clip, up to 5 seconds in 1080p. A new pose now holds to the end. [How it works](docs/VIDEO_SWAP.md)
- **The preview sounds like the film** (1.14.0): in the Studio the music now drops under the voice while you listen, and effects stay under the music, just like in the exported film. [Studio](docs/STUDIO.md#project-settings)
- **The assistant suggests the scenes** (1.12.1): one idea is enough. Before the videos it looks at your start images and writes out what moves in them, so small subjects no longer just sit there. [Tutorial with video](docs/tutorials/assistant.md)
- **Rent a stronger card** (1.12.0): for the big project a rented server computes, the app and your projects stay on your PC. One button sets it up, and since 1.12.3 two computers can share it. Stopping it is always your click. [Remote GPU](docs/REMOTE_GPU.md)
- **Someone speaks your recording** (1.12.0): LongCat moves lips, face and hands to a voice. In my test the mouth was closer to the filmed one than with LTX-2.5. Since 1.14.0 it takes little more than half the time and catches the first word. [How it works](docs/MODELS.md#longcat-video-avatar-16-someone-speaks-your-recording)
- **Cleaner faces, pictures and labels** (1.12.4): "Recompute face" follows blinking and a camera that comes closer, "Extend picture" no longer doubles heads at the seam, "Restore print" finds a light product by itself. [Eyes and mouths](docs/EYE_CORRECTION.md)
- **A song in your own voice** (1.11.0): choose a song and a short recording of you speaking; melody, lyrics and backing stay. 30 seconds take about two minutes. [Step by step](docs/SINGING.md)
- **Pictures in the shape you need** (1.11.0): "Extend picture" fills a portrait photo up to the format of your film, "Structure from a template" takes over a pose, a sketch or a depth map. [Studio](docs/STUDIO.md#extend-a-picture)
- **Tutorials:** eighteen short videos, each with a page full of pictures. New: sound, picture and video on Generate, saving a clip, changing a finished one, readable lettering, a photo that moves, your own voice, music, and an AI agent. More will follow. [Start here](docs/tutorials/README.md)

Older ones: [all releases](https://github.com/Mantux775/NVAI-open/releases)

</details>

**Deutsch:** [Was gibt's Neues?](#was-gibts-neues) (Neuigkeiten im deutschen Teil)

---

<a name="english"></a>

## About this project

Hi! I vibe-coded this app because I needed it myself: images, sounds and 3D models for my game projects, without paying per picture or sending everything to the cloud.

It started without any interface. It was only an MCP server, so that an AI agent could make game assets for me on my own graphics card. Bit by bit the MCP server got its workflows for ComfyUI, and with them my measurements of what really works. Then came an interface of its own, and after that the Studio. All of it still stands on the MCP server and on being steered by agents: almost everything you can click, an agent can do too.

Now I'm sharing it. Everything runs on your own graphics card, and nothing leaves your computer.

It is tested on my own hardware: Windows with an RTX 5060 Ti (16 GB), an RTX 4060 (8 GB) and 64 GB of RAM, and a Mac mini M1 (8 GB). AMD testing is coming along: reports from Radeon RX 580, RX 5700 XT and RX 9060 XT owners led to fixes, and [which models run on which card](docs/CARDS.md) shows what I measured for Radeon and Intel cards. Feedback is very welcome as an [issue](https://github.com/Mantux775/NVAI-open/issues), easiest with "Report a problem" in the app, which attaches an anonymized report. I have a full-time job, so answers can take a while. All apps are in English and German, the Windows interface also in Chinese, French and Turkish.

### Tips

The best settings are preselected, and every tab has a **Recommended settings** box with what we measured. What helps most beyond that:

<details><summary><b>Getting started</b></summary>

- **Begin with one sentence:** the [assistant](docs/tutorials/assistant.md) in the Studio turns an idea into scenes, writes out what moves in them and suggests a voice and music. You decide and change.
- **Follow the green button:** in Generate and in the Studio it names the next step and how long it takes on your card. The first job after a start also loads the model (about a minute); after that only the computing time counts.
- **Models on an internal SSD:** on a USB drive or a hard disk a large model takes minutes to load. "Set up …" in the menu of the memory display at the top measures the drive of your models and suggests a faster one.
- **FLUX 3 and LTX-2.5:** accept the license on Hugging Face and store a read token under "Models" ([step by step](docs/HUGGINGFACE.md)).
- **Keep the card free:** close games and browser tabs that show or play many videos before a long run. The same 1080p clip took 164 s with the card free and 328 s while the browser held 3 to 5 GB. NVAI-open asks before long video runs when another program computes on the card.
- **Two NVIDIA cards:** put the whole series into the queue at once. The second card helps as soon as something is waiting; a single clip does not get faster, a MOSS-Image picture does.
- **Let an agent do the clicking:** Claude Code, ChatGPT (Codex) or the Gemini CLI; [one line connects them](docs/AGENTS_MCP.md#setup).

</details>

<details><summary><b>Images</b></summary>

- **Which model:** Qwen-Image-2512 for final pictures and lettering, FLUX 3 for editing and for the same character in several pictures, Krea 2 for a photographic look, MOSS-Image for posters and signs, Jeveration for eight quick drafts.
- **Format before prompt:** the best size is preselected; portrait for a standing figure, landscape for a vehicle, square for objects. The format decides more than the prompt.
- **Whole English sentences:** style first, then the subject with material, color and condition, then light and background. Name the time of day, or it turns into dusk. "Expand prompt" makes a full description from a few words.
- **Arrange, don't count:** "the front truck …, behind it a line of separate trucks, each with its own cab". Without "separate", equal objects melt into one.
- **Lettering** goes into quotation marks with position and kind ("black stencilled letters on the front read …").
- **Make 4 images** and judge them at full size, not as thumbnails: eyes, hands, lettering.
- **A given pose or shape:** "Structure from a template" follows a sketch, a photo or a depth map (Qwen-Image-2512). Leave "How strict" at the preselection.
- **Fill with a mask:** describe only what belongs in the masked area. A prompt for the whole picture came back as the whole scene in miniature.
- **Jeveration:** eight drafts in about 2.5 seconds, then "⇧ Finish" on the best one. Lettering only comes with the finish; layout and light stay.
- **FLUX 3:** name the style first, or it becomes a photo. Switch off "Expand the prompt" when construction or counts must be exact (it added a second fishing line in 4 of 6 images).
- **Krea 2 and Z-Image Turbo:** name the framing ("medium shot from the waist up, his whole head inside the frame"), or the head may be cut off; Z-Image also needs "with space above it".

</details>

<details><summary><b>Video: quality, time and length</b></summary>

- **The way first:** text only, start image, start and end, loop, layout video or extend; only what fits the way is offered.
- **Draft first:** the draft shows motion, camera and sound of a 1080p clip after about 85 s, and "⇧ Final" finishes exactly this clip. In the Studio the project setting "Draft" does it for all scenes.
- **1080p directly, not upscaled:** LTX-2.5 with best quality (DFR) takes about 107 seconds for 5 s and about 176 for 8 s (RTX 5060 Ti). "⤡ Upscale" is still there but not recommended: with fast motion it rounded edges and invented content.
- **Length:** in 1080p at the best quality a 16 GB card holds 20 s in one go and an 8 GB card 10 s (NVIDIA from RTX 30). A Studio scene with a start image gets 1.4 s of lead-in on top. Make longer scenes from several clips.
- **Bodies in fast motion** (dance, sport, acrobatics): Wan 2.2 A14B, 720p, 5 s in about 5 minutes. In a gymnastics test the body stayed anatomically right in every frame, where LTX-2.5 smeared it. Name the number of people ("exactly one dancer").
- **MiniMax H3 for calm close-ups:** a sharp start image with a large face, "Best picture" and 5 to 10 s in one piece (5 s in about 6.5 minutes, 10 s in about 14 on an RTX 5060 Ti). The prompt decides most: first the start image as it is, then the action with its pace, the camera last ([how to write it](docs/MINIMAX_QUALITY.md#writing-the-prompt)). For lively shots take LTX-2.5. In the EU, the UK, South Korea and the USA only with a license of your own from MiniMax, private use and the results included.
- **On a Radeon:** LTX-2.5 starts at 1280 × 704; 1080p has not run safely there yet, and Generate warns when you pick it. On the RX 7000 and RX 9000 the first clip takes one to two minutes longer: your card checks NVAI-open's own compute kernels.
- **Change a finished clip:** "⇄ Swap in the video" gives somebody other clothes or replaces a thing; room, camera and motion stay ([tutorial](docs/tutorials/swap.md)).
- **Melted print on a product:** "🏷 Restore print" puts the real print from a sharp picture of the same product side back onto the video. For a photo, drag a rectangle over the label. It runs on the processor.
- **Green screen:** for the likeness, key the whole video: the real performance with its own sound, nothing generated on the person ([Green screen](docs/GREENSCREEN.md)).
- **Your own photos as an animated film:** choose a style for the project, make a character card from one sharp photo per person, then start images and clips ([step by step](docs/ANIMATED_FILM.md)).
- **Camera and motion from a blocking:** a grey animation from Blender as the layout video ([example](docs/BLOCKING.md)).

</details>

<details><summary><b>Video: prompt and motion</b></summary>

- **A short prompt:** 4 to 8 sentences in the present tense: shot, place and light, action, people, camera, sound. Name loud sounds explicitly; sounds described as soft come out quiet.
- **Only what the prompt names moves:** water, smoke, rain, lights in puddles, a slow camera move. A night street with a locked-off camera and nothing named stood still.
- **Write the action as already going** ("is singing", not "starts to"): after the start image LTX-2.5 stands still for up to 1.2 s. The Studio generates 1.4 s more and starts the clip after that.
- **Show everything whole in the start image:** what is cut off there, the model invents as soon as it comes into view.
- **Rain from the first frame:** put rain or snow into the start image first (FLUX 3 edit), then animate without a loop.
- **How freely the picture moves:** "Start image compression" in the advanced settings is preselected at 33; on three vehicle shots the picture moved 1.3 to 2.7 times as much as with 18. 0 stays closest to the start image.
- **Stillness in one positive sentence** ("sits perfectly still like a statue"): with a short prompt the figure moved 38 to 49 % less. Don't mention what should not happen, not even negated.
- **Calm voices:** "shouts" turns into a grimace, "says firmly in a rough, deep voice" stays calm.
- **Two clips without a seam:** "Chain to" in the Studio or "Extend"; the second clip takes over the last second of the first.
- **Same person, a new outfit in each clip:** take the frame where you cut a clip, change only the outfit with FLUX 3 and use it as the start image of the next clip. A short crossfade then looks like a morph ([step by step](docs/EYE_CORRECTION.md#guide-one-person-in-five-roles)).

</details>

<details><summary><b>Faces and eyes</b></summary>

- **Faces need pixels:** show people from the knees up or closer. With a whole figure in 1080p the head is only about 100 px, and the eyes come out uneven. NVAI-open measures the distance between the eyes in every new image and warns when it is too small ([why, and what helps](docs/EYE_CORRECTION.md)).
- **The start image decides:** make it with FLUX 3 from a sharp frontal photo and check eyes, teeth and hands at full size. What is broken there stays broken in the clip.
- **A camera that must not move:** "Loop" (still camera) or "Start and end"; the price: water and smoke stand still too.
- **Somebody speaks:** only with the face in the shot, about 2 words per second. Pick from a few variants by ear.
- **Clear eyes while singing:** keep shaking and bouncing out of the prompt, fix the camera to the vehicle and name the gaze ("His eyes stay wide open and he looks straight into the camera."). This kept the eyes open and sharp in 7 of 7 close-ups.
- **Repair a clip:** "☺ Recompute face" redraws the face from the photo, for clips without speech; "☺ Recompute face with sound" redraws only the mouth, against mushy teeth.
- **Double eyes in a crossfade:** right-click the incoming clip in the Studio → "Align heads in the crossfade".
- **Backlight:** put a light in haze low behind the legs; at head height it glows through hair and helmet.

</details>

<details><summary><b>Studio and sound</b></summary>

- **Cut it yourself:** "Conform" only puts the chosen takes into the edit; trim and arrange them, then export. For clean cross dissolves every outgoing clip needs half a second of its own material.
- **Subtitles from your own recording:** select the clip, "Subtitles from the sound", choose the language or let Whisper detect it. Correct mishearings on the text track, the corrections stay.
- **Music video to your own song:** the assistant's way "A music video for your song", or the song on A1 and "♪ To the song" per scene: "Lip sync" only where someone sings with the mouth visible, "Backing only" for band and action ([step by step](docs/MUSIC_VIDEO.md)).
- **Sound effects:** describe the sound, not the scene ("heavy metal sword clash, single impact, bright metallic ring"), and what touches what ("knuckles on wood"); 3 to 8 seconds are enough. Make several and listen.
- **Music:** one sentence with genre, instruments, drums and mood, then "BPM: 100."; there are no vocals.
- **Narrator voice:** describe gender, age, pitch, pace and mood in one sentence. The same description sounds different with every seed, so pick the best take and use it as the recording for all further lines.
- **Your own voice:** "record it yourself" and read the suggested text aloud to the end (about ten seconds), in the language of your lines if you can. It stays under "My voices" for every project ([tutorial](docs/tutorials/your-voice.md)).
- **A real person's voice, with their consent:** "from a recording" plus the language. Chatterbox finds the best 10 seconds itself, renders three takes and puts the best first. For a video, speak the line first and give it to LTX-2.5 as its sound: LTX invents a new voice otherwise.
- **Singing in your voice:** a song with one lead voice; try 30 seconds first. Too quiet or too much echo: change the mix and press "Sing it" again, that takes seconds.
- **Someone speaks your recording:** for the most exact lips choose LongCat under "Video" (NVIDIA with 16 GB, 4 s in about 6.5 minutes), with a picture from the waist up and clear speech without music; describe posture and gaze in the prompt, not the line. "Photo that speaks" is much quicker and moves only the face.

</details>

<details><summary><b>More</b></summary>

- **Your own LoRA:** the assistant under "Create/Edit LoRA" leads through it; 24 images of the character in different poses and settings, every one checked at full size. 20 epochs take about 2 h 10 min on an RTX 5060 Ti. No images from FLUX 3, its license forbids training other models with them. [How it works](docs/LORAS.md#training-your-own-lora)
- **3D:** one object on a plain background, without floor or shadow; both would end up in the mesh.
- **Old photos:** leave it on "Automatic", put known colors into the hints ("his suit is dark brown") and compare both variants at full size.
- **A face in a new scene on the Mac:** put the photo under "Reference images", not "Start image", say who it is (woman or man, age, hair) and describe the new scene.

</details>

With all measurements: [best settings by task](docs/SETTINGS.md), and written for AI agents [docs/AGENTS_MCP.md](docs/AGENTS_MCP.md#recommended-settings-at-a-glance).

<a name="claude-code-and-other-ai-agents-your-assets-on-request"></a>

### Claude Code, ChatGPT Codex and other AI agents: your assets on request

[Tutorial with video](docs/tutorials/agent.md): an agent builds a small film from one sentence.

NVAI-open comes with an MCP server at `http://127.0.0.1:8100/mcp`. While NVAI-open is running, register it once. In Claude Code:

```
claude mcp add --scope user --transport http nvai http://127.0.0.1:8100/mcp
```

In ChatGPT Codex (the command line, the extension for VS Code and the ChatGPT desktop app share this entry):

```
codex mcp add nvai --url http://127.0.0.1:8100/mcp
```

In the Gemini CLI:

```
gemini mcp add --scope user --transport http nvai http://127.0.0.1:8100/mcp
```

WorkBuddy, Cursor and other agents that take an address get the same one in their `mcp.json`:

```json
{"mcpServers": {"nvai": {"type": "http", "url": "http://127.0.0.1:8100/mcp"}}}
```

Then just ask your agent: "Make a weathered wooden barrel as a 3D model and put it into Assets/Generated/Meshes". It picks a model, asks before a download, generates, and copies the result into your project. "Models → AI agents (MCP)" in the app shows your address with entries to copy. Setup and all tools: [docs/AGENTS_MCP.md](docs/AGENTS_MCP.md)

Good to know: NVAI-open computes everything on your PC, but the agent itself runs at its maker: Claude Code at Anthropic, Codex at OpenAI, the Gemini CLI at Google. Your messages and the pictures it looks at go there. If you want that part to stay at home as well, an AI on your own computer is possible too: [Strata](https://github.com/Niko1221/Strata), for example, runs Qwen 4 locally and connects it to Claude Code, OpenCode and other agents. It then shares the graphics card with NVAI-open.

### Graphics cards and uncensored models

NVAI-open picks the right model versions for your card: NVFP4 on an RTX 50, INT8 on RTX 20, 30 and 40. With several cards the strongest one computes, or the one you choose, also across makers; [a second NVIDIA card](docs/CARDS.md#two-nvidia-cards) takes work off the first. When you put in another card, NVAI-open offers to switch over ([details](docs/CARDS.md#another-card-or-several)). Radeon cards work experimentally: from the RX 6600 up with ROCm, the RX 5000, RX 6500/6400 and older Radeons through Vulkan (on the RX 5000 and RX 6500/6400 ROCm can be chosen instead). Intel Arc cards also run through Vulkan. Which models each card gets, with measurements: [docs/CARDS.md](docs/CARDS.md). Testers are very welcome in [#2](https://github.com/Mantux775/NVAI-open/issues/2). Details: [docs/INSTALL.md](docs/INSTALL.md)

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
- [docs/PERFORMANCE.md](docs/PERFORMANCE.md): what makes NVAI-open fast, every option measured, including the ones that were dropped
- [docs/KERNELS.md](docs/KERNELS.md): technical guide to the compute kernels for LTX-2.5, also for a plain ComfyUI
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
- [docs/TAVERN_TRANSFORMATION.md](docs/TAVERN_TRANSFORMATION.md): seven shots and 15 seconds from one prompt with MiniMax H3, with all times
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
  <a href="https://www.youtube.com/watch?v=AN57bXN5twg"><img src="https://i.ytimg.com/vi/AN57bXN5twg/maxresdefault.jpg" width="480" alt="YouTube: the tavern transformation, a woman in a maid outfit stares in fright at black ink spreading over her apron"></a>
</p>

<p align="center">The tavern transformation: seven shots and 15 seconds in one piece from one prompt, made with MiniMax H3 on one RTX 5060 Ti, on YouTube (<a href="docs/TAVERN_TRANSFORMATION.md">how it was made</a>).<br>
Die Verwandlung vor der Taverne: sieben Einstellungen und 15 Sekunden am Stück aus einem Prompt, mit MiniMax H3 auf einer RTX 5060 Ti gerechnet, auf YouTube (<a href="docs/de/VERWANDLUNG_TAVERNE.md">wie sie entstand</a>).<br>
<a href="https://www.youtube.com/watch?v=AN57bXN5twg">youtube.com/watch?v=AN57bXN5twg</a></p>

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

<p align="center"><b>Neu:</b> <a href="docs/AGENTS_MCP.md">ChatGPT (Codex)</a> wird besser unterstützt, dazu bessere Anleitungen für KI-Agenten und eine <a href="docs/de/MODELLE.md#weitere-modelle-die-suche-und-eigene-dateien">neue Modellsuche</a>. <a href="docs/de/MODELLE.md#magi-2-seit-1150">MAGI-2</a> ist da, und es ist optimiert.</p>

Hallo! Ich habe diese App „vibegecodet“, weil ich sie selbst brauchte: Bilder, Klänge und 3D-Modelle für meine Spieleprojekte, ohne pro Bild zu bezahlen und ohne alles in die Cloud zu schicken.

Angefangen hat sie ganz ohne Oberfläche. Es war nur ein MCP-Server, über den ein KI-Agent auf meiner eigenen Grafikkarte Game-Assets für mich machen konnte. Nach und nach bekam der MCP-Server seine Workflows für ComfyUI und dazu meine Messungen, was wirklich funktioniert. Dann kam eine eigene Oberfläche und danach das Studio. Alles steht bis heute auf dem MCP-Server und auf der Steuerung durch Agenten: Fast alles, was du anklicken kannst, kann auch ein Agent.

Jetzt teile ich sie. Alles rechnet auf deiner eigenen Grafikkarte, und nichts verlässt deinen Rechner.

Getestet ist NVAI-open auf meiner eigenen Hardware: Windows mit RTX 5060 Ti (16 GB), RTX 4060 (8 GB) und 64 GB Arbeitsspeicher und ein Mac mini M1 (8 GB). Das Testen auf AMD kommt voran: Berichte von Besitzern einer Radeon RX 580, RX 5700 XT und RX 9060 XT haben zu Korrekturen geführt, und [welche Modelle auf welcher Karte laufen](docs/de/KARTEN.md) zeigt, was ich für Radeon- und Intel-Karten gemessen habe. Über Feedback als [Issue](https://github.com/Mantux775/NVAI-open/issues) freue ich mich sehr, am einfachsten mit „Problem melden“ in der App, das hängt einen anonymisierten Bericht an. Ich habe einen Vollzeitjob, Antworten können also dauern. Alle Apps gibt es auf Deutsch und Englisch, die Windows-Oberfläche auch auf Chinesisch, Französisch und Türkisch.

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
<td width="33%" valign="top"><a href="docs/de/FOTO_ZU_VIDEO.md"><img src="docs/images/feature-video.jpg" width="280" alt="Ein Schiffskapitän ruft im Sturm seinen Satz"></a><br><b><a href="docs/de/FOTO_ZU_VIDEO.md">Video mit Ton</a></b><br>LTX-2.5 macht Bild, Sprache und Geräusche in einem Zug, in 1080p. MiniMax H3, MAGI-2 und Wan 2.2 sind auch dabei.</td>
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

### Eigene Rechenkerne, für NVIDIA und AMD

<p align="center"><a href="https://mantux775.github.io/NVAI-open/decoder/de/"><img src="docs/images/decoder-kernels-de.jpg" width="100%" alt="5 Sekunden LTX-2.5 in 1080p dekodieren: Aus 69 Sekunden werden 23. Links die bunten Felder der Kurzschrift, rechts das fertige Bild eines Mannes am Meer"></a></p>
<p align="center"><b><a href="https://mantux775.github.io/NVAI-open/decoder/de/">Präsentation öffnen</a></b> (12 Folien, auch auf dem Handy) · <a href="docs/de/RECHENKERNE.md">Technische Anleitung, auch für ein ComfyUI ohne NVAI-open</a> · <a href="docs/de/TEMPO.md#der-decoder-von-ltx-25">Alle Messungen</a></p>

LTX-2.5 schreibt sein Video in einer Kurzschrift auf, und die wieder in Bildpunkte zu übersetzen, kostete mehr als ein Drittel der Zeit eines Clips. Dafür habe ich eigene Rechenkerne geschrieben: 5 Sekunden in 1080p sind auf meiner RTX 5060 Ti jetzt in **23 statt 69 Sekunden** dekodiert, und das Bild bleibt gleich. Die Präsentation erklärt einfach und mit Bildern aus einem echten Lauf, wie das geht.

Dieselben Kerne gibt es für NVIDIA-Karten ab RTX 30 und seit 1.18.0 für die AMD Radeon RX 7000 und RX 9000. Ich habe keine Radeon: Dort sind sie in einem Emulator geprüft, gemessen hat sie noch niemand. Hast du eine, freue ich mich über [deine Zeiten](docs/de/KARTEN.md#eigene-rechenkerne-radeon).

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

### Ein Prompt, sieben Einstellungen

Eine Frau tritt vor einer Taverne in einen Fleck schwarzer Tinte, und die Tinte macht aus ihrem Dienstmädchenkleid ein Gothic-Kleid. Sieben Einstellungen mit Ton, 15 Sekunden am Stück, aus einem Prompt und einem Charakterblatt.

<p align="center"><a href="https://www.youtube.com/watch?v=AN57bXN5twg"><img src="docs/images/tavern.webp" width="100%" alt="Eine Frau im Dienstmädchenkleid tritt aus einer Taverne in schwarze Tinte, ein Kokon schließt sich um sie, und sie kommt im Gothic-Kleid mit Schwert heraus"></a></p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=AN57bXN5twg">Mit Ton auf YouTube ansehen</a></sub></p>

MiniMax H3 Referenz brauchte dafür 24 Minuten auf einer RTX 5060 Ti mit 16 GB. Der Prompt ist von Yukiwqno, und u/ArjanDoge hat gezeigt, dass er auf 16 GB läuft. Wie es entstand, mit allen Zeiten und den Fehlern auf dem Charakterblatt: [Die Verwandlung vor der Taverne](docs/de/VERWANDLUNG_TAVERNE.md). MiniMax H3 braucht in der EU, in Großbritannien, Südkorea und den USA eine eigene Lizenz.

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

Januar 2027: NVAI-open 1.19.0 für Windows ([Release-Notizen](https://github.com/Mantux775/NVAI-open/releases/tag/v1.19.0)), 1.15.0 für den Mac. Du siehst jetzt, wann meine eigenen Rechenkerne rechnen: „Triton“ steht neben dem laufenden Schritt und am fertigen Clip, und ein Haken schaltet sie zum Vergleichen ab ([so arbeiten sie, in 12 einfachen Folien](https://mantux775.github.io/NVAI-open/decoder/de/)). Mit ihnen dauern 5 Sekunden LTX-2.5 in 1080p mit Ton auf meiner RTX 5060 Ti **107 statt 188 Sekunden** ([was es schnell macht](docs/de/TEMPO.md)).

- **Den eigenen Rechenkernen zusehen** (1.19.0): „Triton“ am laufenden Schritt und am fertigen Clip zeigt, dass sie rechnen. Ein Haken in der Feineinstellung schaltet sie zum Vergleichen ab. [Selbst nachprüfen](docs/de/TEMPO.md#selbst-nachprüfen)
- **Eigene Rechenkerne für Radeons** (1.18.0, experimentell): LTX-2.5 kann sie jetzt auch auf der RX 7000 und RX 9000 nutzen. Jede Karte prüft sie zuerst selbst, gemessen hat sie dort niemand. [Kerne auf Radeons](docs/de/KARTEN.md#eigene-rechenkerne-radeon)
- **Zwei Grafikkarten teilen sich die Arbeit** (1.17.1): Die zweite NVIDIA-Karte macht Clips fertig, rechnet Bilder und spricht; mit beiden braucht MOSS-Image 69 statt 89 s. Neu: ein kurzer Test. [Zwei NVIDIA-Karten](docs/de/KARTEN.md#zwei-nvidia-karten)
- **LTX-2.5 viel schneller** (1.16.0): 5 Sekunden in 1080p mit Ton in 107 statt 188 s, dank 22 eigens dafür geschriebener Rechenkerne, und bis 20 Sekunden am Stück. Bilder brauchen bis zu 34 % weniger. [Was es schnell macht](docs/de/TEMPO.md)
<details><summary><kbd>&nbsp;Weiterlesen&nbsp;▾&nbsp;</kbd></summary>

- **MAGI-2 ist da** (1.15.0): Ein Modell mit 482 Mrd. Parametern macht Full-HD-Clips mit Ton auf einer Karte mit 16 GB. 5 Sekunden dauern auf meiner RTX 5060 Ti rund 15 Minuten. Nicht kommerziell, auch die Videos. [MAGI-2](docs/de/MODELLE.md#magi-2-seit-1150)
- **Eine neue Modellsuche** (1.15.0): Sie liest, wie ein Modell aufgebaut ist, und sagt dir, ob es hier läuft. Modelle, die schon auf deinem PC liegen, können auch mitmachen. [So geht’s](docs/de/MODELLE.md#weitere-modelle-die-suche-und-eigene-dateien)
- **Besser mit ChatGPT (Codex)** (1.15.0): Codex bekommt die Regeln und Anleitungen jetzt von selbst und vollständig. Vorher ging unterwegs das meiste verloren. [Für KI-Agenten](docs/AGENTS_MCP.md) (englisch)
- **Aus Versehen gelöscht?** (1.15.0): Der Papierkorb im Verlauf hebt Gelöschtes einen Tag lang auf, ein Klick holt es zurück. [Studio](docs/de/STUDIO.md)
- **Musikvideos im Takt** (1.14.0): Wer zu deinem Lied spielt, trifft den Takt viel öfter, in 8 von 12 Entwürfen statt in keinem von 5. [Musikvideo](docs/de/MUSIKVIDEO.md)
- **10 Sekunden am Stück** (1.13.0): Mit ComfyUI 0.50 braucht MiniMax H3 43 % weniger Zeit, und ruhige Nahaufnahmen laufen bis zu 10 Sekunden in 1080p, ohne Schnitt oder Sprung. Eine RTX 5060 Ti braucht unter 14 Minuten. [So geht’s](docs/de/MINIMAX_QUALITAET.md#bestes-bild-startbild-und-zwei-durchgänge)
- **Etwas im fertigen Clip tauschen** (1.12.4): Jemand bekommt einen neuen Pulli, und Raum, Kamera und Gesicht bleiben dein echter Clip, bis 5 Sekunden in 1080p. Eine neue Haltung hält jetzt bis zum Schluss. [So geht’s](docs/de/VIDEO_TAUSCHEN.md)
- **Die Vorschau klingt wie der Film** (1.14.0): Im Studio wird die Musik unter der Stimme schon beim Anhören leiser, und Geräusche bleiben unter der Musik, genau wie im fertigen Film. [Studio](docs/de/STUDIO.md#projekteinstellungen)
- **Der Assistent schlägt die Szenen vor** (1.12.1): Eine Idee genügt. Vor den Videos sieht er sich deine Startbilder an und schreibt aus, was sich darin bewegt, so sitzen kleine Motive nicht mehr nur da. [Tutorial mit Video](docs/de/tutorials/assistent.md)
- **Eine stärkere Karte mieten** (1.12.0): Fürs große Projekt rechnet ein gemieteter Server, App und Projekte bleiben auf deinem PC. Ein Knopf richtet ihn ein, seit 1.12.3 auch für zwei Rechner. Anhalten tust nur du. [Remote-GPU](docs/de/REMOTE_GPU.md)
- **Jemand spricht deine Aufnahme** (1.12.0): LongCat bewegt Lippen, Gesicht und Hände zu einer Stimme. In meinem Test war der Mund näher am gefilmten als mit LTX-2.5. Seit 1.14.0 braucht es gut die Hälfte der Zeit und verpasst das erste Wort nicht mehr. [So geht’s](docs/de/MODELLE.md#longcat-video-avatar-16-jemand-spricht-deine-aufnahme)
- **Sauberere Gesichter, Bilder und Etiketten** (1.12.4): „Gesicht nachrechnen“ folgt Blinzeln und Kamerafahrten, „Erweitern“ verdoppelt an der Naht keine Köpfe mehr, „Druck wiederherstellen“ findet ein helles Produkt von selbst. [Augen und Mund](docs/de/AUGENKORREKTUR.md)
- **Ein Lied mit deiner eigenen Stimme** (1.11.0): ein Lied wählen, dazu eine kurze gesprochene Aufnahme von dir; Melodie, Text und Begleitung bleiben. 30 Sekunden dauern rund zwei Minuten. [Schritt für Schritt](docs/de/GESANG.md)
- **Bilder in der Form, die du brauchst** (1.11.0): „Erweitern“ füllt ein Hochkantfoto bis zum Format deines Films auf, „Aufbau nach Vorlage“ übernimmt eine Haltung, eine Skizze oder eine Tiefenkarte. [Studio](docs/de/STUDIO.md#ein-bild-erweitern)
- **Tutorials:** achtzehn kurze Videos, jedes mit einer Seite voller Bilder. Neu: Ton, Bild und Video unter Generieren, einen Clip retten, im fertigen Clip tauschen, lesbare Schrift, ein Foto, das sich bewegt, deine eigene Stimme, Musik und ein KI-Agent. Weitere folgen. [Hier anfangen](docs/de/tutorials/README.md)

Ältere: [alle Releases](https://github.com/Mantux775/NVAI-open/releases)

</details>

### Tipps

Die besten Einstellungen sind vorgewählt, und in jedem Reiter steht unter **Empfohlene Einstellungen**, was wir gemessen haben. Was darüber hinaus am meisten hilft:

<details><summary><b>Loslegen</b></summary>

- **Mit einem Satz anfangen:** Der [Assistent](docs/de/tutorials/assistent.md) im Studio macht aus einer Idee Szenen, schreibt aus, was sich darin bewegt, und schlägt Stimme und Musik vor. Du entscheidest und änderst.
- **Dem grünen Knopf folgen:** Unter Generieren und im Studio nennt er den nächsten Schritt und wie lange er auf deiner Karte dauert. Der erste Auftrag nach dem Start lädt zusätzlich das Modell (rund eine Minute), danach zählt nur die Rechenzeit.
- **Modelle auf eine interne SSD:** Auf einem USB-Laufwerk oder einer Festplatte dauert das Laden eines großen Modells Minuten. „Einrichten …“ im Klappmenü der Speicher-Anzeige oben misst das Laufwerk deiner Modelle und schlägt ein schnelleres vor.
- **FLUX 3 und LTX-2.5:** die Lizenz auf Hugging Face annehmen und unter „Modelle“ einen Token mit Leserecht eintragen ([Schritt für Schritt](docs/de/HUGGINGFACE.md)).
- **Die Karte frei halten:** vor einem langen Lauf Spiele schließen und Browser-Tabs, die viele Videos zeigen oder abspielen. Derselbe 1080p-Clip brauchte bei freier Karte 164 s, 328 s, solange der Browser 3 bis 5 GB hielt. NVAI-open fragt vor langen Video-Läufen nach, wenn ein anderes Programm auf der Karte rechnet.
- **Zwei NVIDIA-Karten:** die ganze Reihe auf einmal in die Schlange legen. Die zweite Karte hilft, sobald etwas wartet; ein einzelner Clip wird nicht schneller, ein Bild von MOSS-Image schon.
- **Einen Agenten klicken lassen:** Claude Code, ChatGPT (Codex) oder die Gemini CLI; [eine Zeile verbindet sie](docs/AGENTS_MCP.md#setup) (englisch).

</details>

<details><summary><b>Bilder</b></summary>

- **Welches Modell:** Qwen-Image-2512 für fertige Bilder und Schrift, FLUX 3 zum Bearbeiten und für dieselbe Figur in mehreren Bildern, Krea 2 für einen fotografischen Look, MOSS-Image für Plakate und Schilder, Jeveration für acht schnelle Entwürfe.
- **Format vor Prompt:** Das beste Format ist vorgewählt; Hochformat für eine stehende Figur, Querformat für ein Fahrzeug, quadratisch für Gegenstände. Das Format entscheidet mehr als der Prompt.
- **Ganze englische Sätze:** zuerst der Stil, dann das Motiv mit Material, Farbe und Zustand, dann Licht und Hintergrund. Die Tageszeit nennen, sonst wird es Dämmerung. „Prompt ausbauen“ macht aus ein paar Worten eine volle Beschreibung.
- **Ordnen statt zählen:** „the front truck …, behind it a line of separate trucks, each with its own cab“. Ohne „separate“ verschmelzen gleiche Dinge zu einem.
- **Schrift** in Anführungszeichen, mit Ort und Art („black stencilled letters on the front read …“).
- **4 Bilder machen** und in voller Größe beurteilen, nicht als Vorschaubild: Augen, Hände, Schrift.
- **Eine bestimmte Haltung oder Form:** „Aufbau nach Vorlage“ folgt einer Skizze, einem Foto oder einer Tiefenkarte (Qwen-Image-2512). „Wie streng“ auf der Vorwahl lassen.
- **Mit einer Maske füllen:** nur beschreiben, was in die Maske gehört. Ein Prompt fürs ganze Bild kam als verkleinerte ganze Szene zurück.
- **Jeveration:** acht Entwürfe in rund 2,5 Sekunden, dann „⇧ Fertigstellen“ beim besten. Schrift kommt erst beim Fertigstellen; Anordnung und Licht bleiben.
- **FLUX 3:** zuerst den Stil nennen, sonst wird es ein Foto. „Prompt ausbauen lassen“ abschalten, wenn Bauweise oder Anzahl genau stimmen müssen (sonst kam in 4 von 6 Bildern eine zweite Angelschnur dazu).
- **Krea 2 und Z-Image Turbo:** den Bildausschnitt nennen („medium shot from the waist up, his whole head inside the frame“), sonst fehlt womöglich der Kopf; Z-Image braucht dazu „with space above it“.

</details>

<details><summary><b>Video: Qualität, Zeit und Länge</b></summary>

- **Zuerst der Weg:** nur Text, Startbild, Start und Ende, Schleife, Layout-Video oder Verlängern; angeboten wird nur, was zum Weg passt.
- **Entwurf zuerst:** Der Entwurf zeigt Bewegung, Kamera und Ton eines 1080p-Clips nach rund 85 s, und „⇧ Final“ rechnet genau diesen Clip fertig. Im Studio macht das die Projekteinstellung „Entwurf“ für alle Szenen.
- **1080p direkt, nicht hochskaliert:** LTX-2.5 braucht in höchster Qualität (DFR) rund 107 Sekunden für 5 s und rund 176 für 8 s (RTX 5060 Ti). „⤡ Hochskalieren“ gibt es weiter, empfohlen ist es nicht: Bei schneller Bewegung rundete es Kanten und erfand Inhalte.
- **Länge:** In 1080p mit höchster Qualität trägt eine Karte mit 16 GB 20 s am Stück und eine mit 8 GB 10 s (NVIDIA ab RTX 30). Bei einer Studio-Szene mit Startbild kommen 1,4 s Vorlauf dazu. Längere Szenen aus mehreren Clips bauen.
- **Körper in schneller Bewegung** (Tanz, Sport, Akrobatik): Wan 2.2 A14B in 720p, 5 s in rund 5 Minuten. Beim Turnen blieb der Körper in jedem Bild anatomisch richtig, wo LTX-2.5 ihn verschmierte. Die Zahl der Personen nennen („exactly one dancer“).
- **MiniMax H3 für ruhige Nahaufnahmen:** ein scharfes Startbild mit großem Gesicht, „Bestes Bild“ und 5 bis 10 s am Stück (5 s in rund 6,5 Minuten, 10 s in rund 14 auf einer RTX 5060 Ti). Der Prompt entscheidet am meisten: erst das Startbild, wie es ist, dann die Handlung mit Tempo, zuletzt die Kamera ([so schreibst du ihn](docs/de/MINIMAX_QUALITAET.md#den-prompt-schreiben)). Für lebhafte Szenen LTX-2.5 nehmen. In der EU, in Großbritannien, Südkorea und den USA nur mit eigener Lizenz von MiniMax, auch privat und samt der Ergebnisse.
- **Auf einer Radeon:** LTX-2.5 startet mit 1280 × 704; 1080p lief dort noch nicht sicher durch, Generieren warnt bei dieser Wahl. Auf der RX 7000 und RX 9000 dauert der erste Clip ein bis zwei Minuten länger: Deine Karte prüft NVAI-opens eigene Rechenkerne.
- **Einen fertigen Clip ändern:** „⇄ Im Video tauschen“ zieht jemandem etwas anderes an oder ersetzt einen Gegenstand; Raum, Kamera und Bewegung bleiben ([Tutorial](docs/de/tutorials/tauschen.md)).
- **Zerlaufener Produktdruck:** „🏷 Druck wiederherstellen“ legt den echten Druck aus einem scharfen Bild derselben Produktseite zurück aufs Video. Bei einem Foto das Etikett als Rechteck aufziehen. Das rechnet der Prozessor.
- **Greenscreen:** für die Ähnlichkeit das ganze Video freistellen: das echte Spiel mit seinem Ton, an der Person wird nichts erzeugt ([Greenscreen](docs/de/GREENSCREEN.md)).
- **Eigene Fotos als Trickfilm:** im Projekt einen Stil wählen, je Person aus einem scharfen Foto eine Charakterkarte machen, dann Startbilder und Clips ([Schritt für Schritt](docs/de/TRICKFILM.md)).
- **Kamera und Bewegung aus einem Blocking:** eine graue Animation aus Blender als Layout-Video ([Beispiel](docs/de/BLOCKING.md)).

</details>

<details><summary><b>Video: Prompt und Bewegung</b></summary>

- **Ein kurzer Prompt:** 4 bis 8 Sätze im Präsens: Einstellung, Ort und Licht, Handlung, Personen, Kamera, Ton. Laute Geräusche ausdrücklich nennen; leise beschriebene kommen leise.
- **Es bewegt sich nur, was der Prompt nennt:** Wasser, Rauch, Regen, Lichter in Pfützen, eine langsame Kamerafahrt. Eine Nachtstraße mit fester Kamera und ohne einen solchen Satz stand still.
- **Die Handlung als schon laufend schreiben** („is singing“, nicht „starts to“): Nach dem Startbild steht LTX-2.5 bis 1,2 s. Das Studio erzeugt 1,4 s mehr und steigt im Schnitt danach ein.
- **Alles ganz ins Startbild:** Was dort angeschnitten ist, erfindet das Modell, sobald es ins Bild kommt.
- **Regen ab dem ersten Bild:** Regen oder Schnee erst ins Startbild setzen (Bearbeiten mit FLUX 3), dann ohne Schleife animieren.
- **Wie frei sich das Bild bewegt:** „Startbild-Kompression“ unter „Feineinstellung“ ist mit 33 vorgewählt; an drei Fahrzeug-Einstellungen bewegte sich das Bild 1,3- bis 2,7-mal so stark wie mit 18. 0 hält sich am engsten an das Startbild.
- **Stillstand in einem positiven Satz** („sits perfectly still like a statue“): Mit kurzem Prompt bewegte sich die Figur 38 bis 49 % weniger. Was nicht passieren soll, gar nicht nennen, auch nicht verneint.
- **Ruhige Stimmen:** „shouts“ wird zur Grimasse, „says firmly in a rough, deep voice“ bleibt ruhig.
- **Zwei Clips ohne Naht:** „Anschluss an“ im Studio oder „Verlängern“; der zweite Clip übernimmt die letzte Sekunde des ersten.
- **Gleiche Person, neue Kleidung je Clip:** das Bild nehmen, an dem ein Clip geschnitten wird, darin mit FLUX 3 nur die Kleidung ändern und es als Startbild des nächsten Clips setzen. Eine kurze Überblendung wirkt dann wie ein Morph ([Schritt für Schritt](docs/de/AUGENKORREKTUR.md#leitfaden-eine-person-in-fünf-rollen)).

</details>

<details><summary><b>Gesichter und Augen</b></summary>

- **Gesichter brauchen Pixel:** Personen ab den Knien oder näher zeigen. Bei einer ganzen Figur in 1080p ist der Kopf nur rund 100 px groß, und die Augen werden ungleich. NVAI-open misst in jedem neuen Bild den Augenabstand und warnt, wenn er zu klein ist ([warum, und was hilft](docs/de/AUGENKORREKTUR.md)).
- **Das Startbild entscheidet:** mit FLUX 3 aus einem scharfen, frontalen Foto machen und Augen, Zähne und Hände in voller Größe prüfen. Was dort defekt ist, bleibt im Clip defekt.
- **Eine Kamera, die sich nicht bewegen darf:** „Schleife“ (ruhige Kamera) oder „Start und Ende“; der Preis: Wasser und Rauch stehen dann auch still.
- **Jemand spricht:** nur mit dem Gesicht im Bild, rund 2 Wörter je Sekunde. Aus ein paar Varianten nach Gehör wählen.
- **Klare Augen beim Singen:** Rütteln und Hüpfen aus dem Prompt lassen, die Kamera fest ans Fahrzeug und den Blick nennen („His eyes stay wide open and he looks straight into the camera.“). So blieben die Augen in 7 von 7 Nahaufnahmen offen und scharf.
- **Einen Clip reparieren:** „☺ Gesicht nachrechnen“ zeichnet das Gesicht aus dem Foto neu, für Clips ohne Sprechen; „☺ Gesicht mit Ton nachrechnen“ zeichnet nur den Mund neu, gegen breiige Zähne.
- **Doppelte Augen in der Überblendung:** im Studio Rechtsklick auf den einlaufenden Clip → „Köpfe in der Überblendung angleichen“.
- **Gegenlicht:** Licht im Dunst tief hinter die Beine setzen; auf Kopfhöhe leuchtet es durch Haar und Helm.

</details>

<details><summary><b>Studio und Ton</b></summary>

- **Selbst schneiden:** „Übernehmen“ legt nur die gewählten Takes in den Schnitt; kürzen und anordnen, dann exportieren. Für saubere Überblendungen braucht jeder auslaufende Clip eine halbe Sekunde eigenes Material.
- **Untertitel aus deiner eigenen Aufnahme:** den Clip wählen, „Untertitel aus dem Ton“, die Sprache wählen oder Whisper erkennen lassen. Verhörer auf der Textspur korrigieren, die Korrekturen bleiben.
- **Musikvideo zu deinem eigenen Song:** im Assistenten der Weg „Musikvideo zu deinem Song“, oder den Song auf A1 und je Szene „♪ Zum Song“: „Lippensynchron“ nur, wo jemand mit sichtbarem Mund singt, „Nur Begleitung“ für Band und Action ([Schritt für Schritt](docs/de/MUSIKVIDEO.md)).
- **Soundeffekte:** den Klang beschreiben, nicht die Szene („heavy metal sword clash, single impact, bright metallic ring“), und was womit zusammenstößt („knuckles on wood“); 3 bis 8 Sekunden reichen. Mehrere machen und anhören.
- **Musik:** ein Satz mit Gattung, Instrumenten, Schlagwerk und Stimmung, dann „BPM: 100.“; Gesang gibt es nicht.
- **Sprecherstimme:** Geschlecht, Alter, Tonlage, Tempo und Stimmung in einem Satz beschreiben. Dieselbe Beschreibung klingt mit jedem Seed anders, also die beste Probe wählen und sie als Aufnahme für alle weiteren Zeilen nehmen.
- **Deine eigene Stimme:** „selbst aufnehmen“ und den vorgeschlagenen Text bis zum Ende vorlesen (rund zehn Sekunden), wenn möglich in der Sprache deiner Sätze. Sie steht danach in jedem Projekt unter „Meine Stimmen“ ([Tutorial](docs/de/tutorials/eigene-stimme.md)).
- **Stimme einer echten Person, mit ihrer Zustimmung:** „aus einer Aufnahme“ und die Sprache wählen. Chatterbox sucht die besten 10 Sekunden selbst, rechnet drei Takes und legt den besten nach vorn. Für ein Video den Satz zuerst sprechen und LTX-2.5 als Ton geben: Sonst erfindet LTX eine neue Stimme.
- **Gesang mit deiner Stimme:** ein Lied mit einer führenden Stimme; erst 30 Sekunden probieren. Zu leise oder zu viel Echo: die Mischung ändern und noch einmal „Singen lassen“, das dauert Sekunden.
- **Jemand spricht deine Aufnahme:** Für die genauesten Lippen unter „Video“ LongCat wählen (NVIDIA mit 16 GB, 4 s in rund 6,5 Minuten), mit einem Bild ab der Hüfte und klarer Sprache ohne Musik; im Prompt Haltung und Blick beschreiben, nicht den Satz. „Foto, das spricht“ ist viel schneller und bewegt nur das Gesicht.

</details>

<details><summary><b>Weiteres</b></summary>

- **Eigene LoRA:** Der Assistent unter „LoRA erstellen/Bearbeiten“ führt hindurch; 24 Bilder der Figur in verschiedenen Haltungen und Umgebungen, jedes in voller Größe geprüft. 20 Epochen dauern auf einer RTX 5060 Ti rund 2 h 10 min. Keine Bilder aus FLUX 3, dessen Lizenz verbietet, damit andere Modelle zu trainieren. [So geht's](docs/de/LORAS.md#eigene-lora-trainieren)
- **3D:** ein Objekt vor schlichtem Hintergrund, ohne Boden und Schatten; beides landet sonst im Mesh.
- **Alte Fotos:** auf „Automatisch“ lassen, bekannte Farben in die Hinweise schreiben („his suit is dark brown“) und die zwei Varianten in voller Größe vergleichen.
- **Gesicht in neuer Szene auf dem Mac:** das Foto unter „Referenzbilder“ legen, nicht als „Ausgangsbild“, sagen, wer es ist (Frau oder Mann, Alter, Haare), und die neue Szene beschreiben.

</details>

Mit allen Messwerten: [beste Einstellungen je Aufgabe](docs/de/EINSTELLUNGEN.md), und für KI-Agenten geschrieben [docs/AGENTS_MCP.md](docs/AGENTS_MCP.md#recommended-settings-at-a-glance) (englisch).

<a name="claude-code-und-andere-ki-agenten-assets-auf-zuruf"></a>

### Claude Code, ChatGPT Codex und andere KI-Agenten: Assets auf Zuruf

[Tutorial mit Video](docs/de/tutorials/ki-agent.md): Ein Agent baut aus einem Satz einen kleinen Film.

NVAI-open bringt einen MCP-Server unter `http://127.0.0.1:8100/mcp` mit. Während NVAI-open läuft, einmal eintragen. In Claude Code:

```
claude mcp add --scope user --transport http nvai http://127.0.0.1:8100/mcp
```

In ChatGPT Codex (die Kommandozeile, die Erweiterung für VS Code und die ChatGPT-Desktop-App teilen sich diesen Eintrag):

```
codex mcp add nvai --url http://127.0.0.1:8100/mcp
```

In der Gemini CLI:

```
gemini mcp add --scope user --transport http nvai http://127.0.0.1:8100/mcp
```

WorkBuddy, Cursor und andere Agenten, die eine Adresse nehmen, bekommen dieselbe Adresse in ihrer `mcp.json`:

```json
{"mcpServers": {"nvai": {"type": "http", "url": "http://127.0.0.1:8100/mcp"}}}
```

Dann einfach deinem Agenten sagen: „Mach ein verwittertes Holzfass als 3D-Modell und leg es nach Assets/Generated/Meshes“. Er wählt ein Modell, fragt vor einem Download, generiert und kopiert das Ergebnis ins Projekt. „Modelle → KI-Agenten (MCP)“ in der App zeigt deine Adresse mit Einträgen zum Kopieren. Einrichtung und alle Werkzeuge: [docs/AGENTS_MCP.md](docs/AGENTS_MCP.md) (englisch)

Gut zu wissen: NVAI-open rechnet alles auf deinem PC, der Agent selbst läuft aber bei seinem Anbieter: Claude Code bei Anthropic, Codex bei OpenAI, die Gemini CLI bei Google. Deine Nachrichten und die Bilder, die er sich ansieht, gehen dorthin. Soll auch das zu Hause bleiben, geht es ebenso mit einer KI auf dem eigenen Rechner: [Strata](https://github.com/Niko1221/Strata) zum Beispiel lässt Qwen 4 lokal laufen und schließt es an Claude Code, OpenCode und andere Agenten an. Die Grafikkarte teilt es sich dann mit NVAI-open.

### Grafikkarten und unzensierte Modelle

NVAI-open wählt die passenden Modellfassungen für deine Karte: NVFP4 auf einer RTX 50, INT8 auf RTX 20, 30 und 40. Mit mehreren Karten rechnet die stärkste oder die, die du wählst, auch über Hersteller hinweg; [eine zweite NVIDIA-Karte](docs/de/KARTEN.md#zwei-nvidia-karten) nimmt der ersten Arbeit ab. Nach dem Einbau einer anderen Karte bietet NVAI-open das Umstellen an ([Einzelheiten](docs/de/KARTEN.md#andere-karte-oder-mehrere)). Radeon-Karten laufen experimentell: ab der RX 6600 mit ROCm, die RX 5000, RX 6500/6400 und ältere Radeons über Vulkan (auf der RX 5000 und RX 6500/6400 lässt sich stattdessen ROCm wählen). Auch Intel-Arc-Karten rechnen über Vulkan. Welche Karte welche Modelle bekommt, mit Messungen: [docs/de/KARTEN.md](docs/de/KARTEN.md). Tester sind in [#2](https://github.com/Mantux775/NVAI-open/issues/2) sehr willkommen. Details: [docs/de/INSTALL.md](docs/de/INSTALL.md)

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
- [docs/de/TEMPO.md](docs/de/TEMPO.md): was NVAI-open schnell macht, jede Option gemessen, auch die verworfenen
- [docs/de/RECHENKERNE.md](docs/de/RECHENKERNE.md): technische Anleitung zu den Rechenkernen für LTX-2.5, auch für ein ComfyUI ohne NVAI-open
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
- [docs/de/VERWANDLUNG_TAVERNE.md](docs/de/VERWANDLUNG_TAVERNE.md): sieben Einstellungen und 15 Sekunden aus einem Prompt mit MiniMax H3, mit allen Zeiten
- [docs/de/DOCK_ORGANIZER_VIDEO.md](docs/de/DOCK_ORGANIZER_VIDEO.md): ein Werbevideo für eine Mac-App, mit automatischen Bildschirmaufnahmen
- [docs/de/JEVERATION.md](docs/de/JEVERATION.md): Jeveration, ein Bild in einem Durchlauf eines Sprachmodells (Entwürfe in der App seit 1.2.0)
- [photocraft-addon/](photocraft-addon/): Quelltext des PhotoCraft-Add-ons

[![As seen on Open Source Alternatives](https://www.opensourcealternatives.to/badge-osa.svg)](https://www.opensourcealternatives.to)
