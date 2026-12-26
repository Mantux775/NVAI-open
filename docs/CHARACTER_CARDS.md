# Character cards: the same people and vehicles in every shot

*Deutsch: [de/CHARAKTERKARTEN.md](de/CHARAKTERKARTEN.md)*

Video models draw every clip anew. Without a fixed reference the singer gets a different nose in the next shot, the car
loses a wheel, the guitar changes its tape. A **character card** is that reference: one main picture and every view
painted on its own from it, saved in the Studio project, and every start image is built from the cards of what is in
the shot. A **LoRA** is the alternative when a character has to come back across many projects (below).

**Rather watch it first?** The [tutorial](tutorials/character-cards.md) makes a card from start to finish in a minute and a half.

Your characters are real people and the film is to be animated? That way has its own guide with screenshots:
[From photos to an animated film](ANIMATED_FILM.md).

The example on this page is the music video **"Hanging Eleven"**: 59 seconds, 43 shots, made in the Studio on one
RTX 5060 Ti with **19 cards** (6 people, 4 props, 9 vehicles) and no LoRA. [Watch it on YouTube](https://www.youtube.com/watch?v=El3eQ-veftU);
how the whole video is made: [Making-of: a music video to your song](MUSIC_VIDEO.md).

![The character card of the singer from the music video: close-up, front, angled, profile and back view side by side, all the same size](images/character-card-singer.jpg)

## How a card is made

Generate → **Character sheets** (next to Video) holds the cast of a project; it opens with the project you have open in
the Studio. A card has a kind (character, vehicle, prop, group), a few details, a description and pictures; every picture
keeps the prompt and settings it was made with. A card is also one of the Studio's [characters](STUDIO.md#characters),
so a LoRA and a voice can sit on it.

1. **Name, kind and details.** The details go into every prompt, so nothing important is left to chance:

   | Kind | What it asks |
   |---|---|
   | Character | human, animal or creature; gender; age in years (or young, adult, old) |
   | Vehicle | type, era, color, condition, side of the steering wheel |
   | Prop | what it is, size, material, color, condition |
   | Group | number, who (men, women, mixed, children), age, role |

   Gender and age matter most. Without them a father in an animated style easily comes out as a boy.
2. **A photo, if you have one** ([how to take good ones](CHARACTER_CARD_PHOTOS.md)), and "Describe from the photo": the
   model writes down face, hair and the whole outfit (about 10 s). Without a photo describe it yourself, every feature once.
3. **Style:** a card follows the style of the project (Studio → project → Look), or gets one of its own.
4. **Main picture first, large:** several candidates (a person from the thighs up with a large face, a vehicle from the
   front at an angle). Choose one.
5. **Then each view on its own,** with the chosen picture as the reference: for a person close-up, front, angled (45°),
   profile and back; for a vehicle side, front, rear and interior; for a prop side and detail; for a group the faces up
   close. Small faces in "Front" and "Angled (45°)" are recomputed from the close-up by themselves (☺ does it by hand).
6. **Compose sheet** puts the chosen pictures side by side without AI, for models that learn a person from one picture
   (MiniMax H3, `<Picture 1>`). All views are about equally large there, up to 2560 × 2880, so that patterns, buttons and
   shoes stay readable next to the face.

Each view shows the prompt it is made from; you can change it, and "Back to the template" undoes that.

## A new card from an existing one

**Variant …** on a card (under Character sheets and in the Studio's project settings) makes a second card from the
first one, which stays as it is:

- **Same character, other clothes:** face, hair and body stay. Write what the character wears now, or choose another
  card whose clothes it gets, also one from another project. Leave both empty and the model suggests outfits. A text that
  only names a scarf, a hat or boots adds or swaps that one piece. Voice and LoRAs come along. With the clothes of
  another card its posture and hands come along too: a woman in an old man's coat also got his hands, whatever the
  prompt said. Look at the hands before you choose.
- **Same vehicle or prop, changed:** shape and parts stay; color, material, condition or attachments are new, such as
  the same car years later, rusty and with a roof rack.
- **Matching new character, vehicle or piece:** somebody or something else in the same look, with a face or shape of
  its own: a second member of the crew, a car of the same convoy. For a new person FLUX 3 expands the prompt by itself
  (about 15 s more); without that they wore exactly the same coat and sweater as the first one.

Suggestions for the main image start right away; choose one, then make the views as for any card. They come from the
pictures of the cards, so the base card needs a main image, and a model that takes reference images has to be installed
(FLUX 3 Image Klein recommended). The description of the new card only holds what is true for it: with the old jacket
still in it, every view and every start image would put it back on. Cards of children always get complete,
age-appropriate clothing.

## What went wrong first in "Hanging Eleven", and what held

- **Never all views in one picture.** The first round painted the five views of each card into one 1920 × 1280
  picture. The heads came out 90 to 140 px tall and the faces fell apart, recomputed too; worse, the views did not know
  each other: a tire vanished, the bumper changed from view to view. The whole round was rejected. From round two on
  each view was its own picture with the chosen main picture as the reference, and the faces, clothes and parts held.
- **Full-body views need their faces recomputed.** At 1152 × 1728 the heads were about 180 px tall, and the eyes were
  still defective in every full-body picture. Recomputed from the portrait (about 48 s per picture) they were clear and
  even. For full bodies from a portrait add the proportions, or the heads sit too low and come out too big: "Natural
  adult proportions: his head is about one eighth of his body height and sits on a clearly visible neck between the
  chin and the collar."
- **Props get cards of their own.** The two guitars (with a fixed pattern of gaffer tape) and a tank became cards and
  the second reference of every view. Without them the guitar pipe, the jacket buttons and the canteen changed in
  every view; with them the guitars kept shape and pattern.
- **What a view hides is only described, not given as a reference.** With the tank card as a reference, the front
  view put the tank on the drummer's belly in two of two pictures. Described instead ("the tank is strapped flat to
  the middle of his back, so it stays behind his body in this front view"), and the card only for profile and back,
  it stayed on his back.
- **Put every feature into the description once,** for a vehicle the side of the steering wheel, a mesh guard, a scoop,
  "exactly four identical tires, all four on the ground", for a person the whole outfit down to trousers and shoes with
  their colors (the main image ends at the thighs), the bumper as "one single heavy, straight, horizontal steel
  beam with five spikes". Whatever is missing there, the model invents anew in every view. The band car has no glass
  at all, so "no glass" went into every prompt, and when FLUX still painted a windscreen behind the grille, the card
  was made again with every window open.
- **The front view does not help as a second reference.** It kept trousers and shoes, but the angled view then stayed
  frontal and the trouser fly ended up on the back (3 of 3, also with only its lower half). The words in the description
  do the job without freezing the pose.
- **"Turned three-quarters" is not enough for the angled view.** It often came out almost frontal, above all in drawn
  styles. What worked in 8 of 8 test pictures says where the body points: "Chest, hips and both feet point diagonally to
  the lower left corner of the image, the left shoulder is in front …". The template has said it this way since 1.10.0.
- **Nothing in the prompt that is not part of the character.** A canteen I added to one prompt ended up stuck through
  the clothing.
- **Rear views say what faces the camera:** "the open flatbed with its tailgate, rear lights and dual rear wheels
  faces the camera, the spiked front bumper is hidden behind the truck". Otherwise the "rear view" came out as the
  front at an angle. Parts at the rear are changed by editing only where the template shows them there: asked to put
  a spare tire on the trunk lid, FLUX put it on the hood in two of three cars.
- **Extras as single portraits, not as one group picture.** A group card with five pursuers had broken eyes and
  costumes that looked like fancy dress. Twelve raiders, each first as a portrait with practical clothing (variety
  through color, cut and headgear), then in full body, were all usable.
- **Check every face and hand enlarged** before a card becomes a reference. Every round went to a selection page, and
  only chosen pictures became references.

## Cards in the Studio

- **In the project:** Studio → project → **Character cards** lists them all. "+ From another project …" takes over a
  finished card with pictures, LoRAs and voice, "+ Character from LoRA …" makes one from a LoRA, "Variant …" a new one
  from an existing one. The voice of a character is set here too: described, from a recording, or the same as on another
  card.
- **In a scene:** the cards sit below the prompt. Click who is seen; the marked views go into the start image as
  references. A card with a LoRA works with its LoRA, switched off it comes from its pictures.
- **In the assistant:** every story way takes characters you describe there, finished cards from any project and LoRA
  characters, each with a voice of its own.
- **Deleting a card:** the card in the project and the one under Generate → Character sheets are the same card. "Delete
  card" says so before it happens and names the scenes that would lose it. Its pictures stay. For one day the card waits
  at the top of the **History**: "Restore card" puts it back into its project and its scenes, "Delete for good" removes it
  right away, on request with the pictures made for it.

## From the card to the start image

1. In the scene click the cards of what is whole in the shot and the views that fit the camera (a person brings close-up
   and main picture, a vehicle its main picture, add the side view for a side shot), then "Generate start image". The
   Studio puts the names and looks before the prompt and chooses the model that holds most of the cards. Under Generate →
   **Image** the same sits below "Save to" as "Characters from the project"; there one click puts "The person from the
   first image: …" into the prompt.
2. **Describe the shot:** the moment just before the action, the direction of travel, which side is seen, the
   ground. Choose only who is seen: every extra person costs face size.
3. **Faces are measured** in every start image: at least 70 px between the eyes at 1080 rows for a face that moves;
   under 40 px it falls apart as soon as the head turns. Too small: frame closer, or "Recompute face" with the card's
   close-up.
4. **Choose before any video.** In "Hanging Eleven" every start image was picked on a selection page first.

Most start images came from FLUX 3 Image Klein, three from Qwen-Image-2512, two from **MiniMax H3-Image**, which held
direction and construction with four references in 8 of 8 pictures where FLUX 3 managed 1 of 4 (it needs its own
license in the EU, the UK, South Korea and the USA, see [MODELS.md](MODELS.md#minimax-h3-image-minimax-h3-image-nvfp4-since-192)):

![The same start image with four references, prompt and seed: with FLUX 3 Klein the red truck drives towards the pickup in both pictures, with MiniMax H3-Image it follows it in both](images/h3-image-direction.jpg)

## In the video

- **LTX-2.5** carries the person from the start image: the card's work is done once the start image is right. All 42
  video shots of "Hanging Eleven" are LTX-2.5 at 1920 × 1088 with DFR.
- **MiniMax H3** (reference version) takes the composed sheet as `<Picture 1>` and keeps the face over the whole clip,
  also with a grey blocking as `<Video 1>` ([BLOCKING.md](BLOCKING.md)).
- **Small faces stay the weak point** with every model: under a head height of about 150 px the eyes come out
  defective in FLUX 3, LTX-2.5 and MiniMax H3 alike. Frame people closer, or recompute the face afterwards
  ([EYE_CORRECTION.md](EYE_CORRECTION.md)). The take check measures faces in every new clip before you choose.

## LoRAs as the alternative

A LoRA teaches the model the character itself, so it appears from the trigger word alone, without reference images.
NVAI-open trains LoRAs for Qwen-Image-2512 on your own PC (Create/Edit LoRA, [LORAS.md](LORAS.md#training-your-own-lora)),
and a Studio character can bundle LoRAs with a voice. For video the LoRA works through the start image: Qwen-Image-2512
with the LoRA paints the start image, LTX-2.5 animates it.

| | Character cards | LoRA |
|---|---|---|
| Time | about a minute per picture on an RTX 5060 Ti (a view 50–70 s, a recomputed face about 48 s) | about 2 h 10 min per character (24 images, 20 epochs, RTX 5060 Ti), graphics card busy |
| Setup | nothing extra | the trainer (about 6.5 GB) and Qwen-Image-2512 in bf16 for training (57.5 GB) |
| Works with | every model that takes reference images (FLUX 3, MiniMax H3-Image, Qwen-Image-Edit) | the model it was trained for (Qwen-Image-2512); clips via the start image |
| Reuse | copy the card into any project; another style needs new pictures | in every project, also in other styles |
| Best for | one video with many realistic people, vehicles and props | a recurring character (a series, a mascot), unusual designs that reference editing does not keep |

**Licenses decide the dataset:** pictures from FLUX 3 must not train another image model (FLUX Kommunity License
4(b)), and results of MiniMax H3 must not improve other AI models (MiniMax H3 Community License V.3). Cards made with
them are fine as references, not as training data. Train from Qwen-Image-Edit-2511 drawings of your template, from your
own photos or drawings: the rabbit Somi of the [short film](SHORT_FILM.md) started again from a hand sketch for that
reason ([how the Somi LoRAs were made](LORAS.md#how-the-somi-loras-were-made)).

**A LoRA as a card (since 1.9.15):** "+ Character from LoRA …" (in the project settings, in a scene, or under Generate →
Character sheets) makes a card from a LoRA, with name, main image, description and strength if it was trained in
NVAI-open. Its main image comes from Qwen-Image-2512 with the LoRA, the other views from FLUX 3 with that image as the
reference. So both kinds sit side by side in one project, and with pictures on the card FLUX 3 keeps the character too,
for example next to vehicles and props that only have pictures.

## For agents over MCP

`studio_command` with `character.add` (kind, `facts` such as `{"gender": "male", "age": 42}` and an English description
with every feature; or `from_card` `{project, id}` for a card from another project; or `from_lora` with the id of a LoRA,
and `scene` to put the character into a scene at once; or `variant` `{of, mode, change, look}` for a new card from an
existing one), then `cast_generate` role `main`, let the user choose (`ask_user_choice`), then each view; `cast_sheet`
composes the sheet for MiniMax H3.
Start images take the chosen views as `reference_asset_ids`. Details: [CLAUDE_CODE.md](CLAUDE_CODE.md).

## On the Mac

The cards work the same way there (since Mac 1.12.2). Without a [rented server](REMOTE_GPU.md#on-the-mac) FLUX.2 Klein 4B draws
them: on a Mac mini M1 with 8 GB two main pictures took 134 s, a close-up 128 s and the view from the front 129 s.

---

Music in the example: "Hanging Eleven" by echo_orbit (ccmixter.org/files/echo_orbit/65668), remix of "Hanging Eleven"
by Kara Square feat. Blue Wave Theory, licensed under CC BY 3.0.
