# Photos for a character card

*Deutsch: [de/CHARAKTERKARTE_FOTOS.md](de/CHARAKTERKARTE_FOTOS.md) · Türkçe: [tr/KARAKTER_KARTI_FOTOGRAFLARI.md](tr/KARAKTER_KARTI_FOTOGRAFLARI.md)*

A [character card](CHARACTER_CARDS.md) keeps a person the same in every scene. It is only as good as the photo it starts
from: the face in every picture and every video comes from there. A phone, a window and ten minutes are enough. Everything
is computed on your own computer, so the photos stay there.

![Four photos of the same woman: front, half side, side and whole body](images/character-card-photos.jpg)

The woman on this page does not exist, her photos were made with NVAI-open as well. Use only photos of people who agreed
to it.

## The four photos

| | Photo | What the card takes from it |
|---|---|---|
| 1 | **From the front, head and shoulders** | the face; this is the one that matters most |
| 2 | Half side, turned about 45° | the shape of nose, cheeks and chin |
| 3 | From the side | profile, ear, hair |
| 4 | The whole body from the front, with shoes | clothes and build |

Photo 1 alone is enough for a card. Everything it does not show, the model makes up: the profile, the trousers, the shoes.
From photo 1 alone this woman got light blue jeans. With all four she wears her own dark ones, with the rolled-up legs and
the green shoes from photo 4.

## How to take them

- **Light:** daylight from a window, without direct sun. The person looks toward the window, you stand with your back to
  it. No flash, no lamp from above.
- **Camera:** the back camera of the phone, upright, at eye level. Stand about 2 m away and zoom in twice instead of
  going close, otherwise the nose gets too big.
- **Focus:** wipe the lens, tap on the eyes, hold still. Take three or four of each and look at them enlarged: you should
  see single eyelashes.
- **Frame:** for photos 1 to 3 head and shoulders, the whole head with a little space above it, nothing else.
- **Face:** mouth closed, relaxed, both eyes open and looking into the lens. No hair over the eyes, no sunglasses, no cap.
  Normal glasses stay on if the person wears them in the film; turn the head a little until they do not reflect.
- **Background:** a plain wall, the person one or two steps in front of it. No green screen, it colors skin and hair green.
- **Clothes:** what the person wears in the film, the same in all four photos.
- **No beauty filter and no AI sharpening:** both change the face. Take the original file, not a screenshot.

![Four photos that do not work](images/character-card-photos-mistakes.jpg)

Not like this: out of focus (1), too close with a big nose (2), eyes covered (3), face too small (4).

## What makes the difference

![The photo of the woman and three cards made from different photos of her](images/character-card-photos-compare.jpg)

1 is the photo. 2 is the main image of the card made from it. 3 comes from the same photo, slightly out of focus, 4 from a
whole-body photo alone.

- **The face has to be large.** From the whole-body photo alone (4) she turned into a relative: the likeness fell from 0.90
  to 0.69 (mean of four pictures, measured with a face recognition model, 1.0 is the same picture). NVAI scales every photo
  down before the model sees it, so what counts is how much of the picture the face fills, not how many megapixels the
  camera has. Since 1.11.0 the model gets a sharper copy and reaches 0.80 from the whole-body photo; the close photo is
  still better.
- **Out of focus costs the details.** The face stayed (0.89), but freckles and small lines are gone, and she looks younger
  (3).

## Make the card

1. Generate → **Character sheets**, choose or create a project, **＋ Character**. Enter name, **Gender** and **Age in years**.
2. **Upload photo …**: photo 1 first, then the others. The order matters: NVAI writes the description from the first photo
   and takes the face for "Recompute face" from it.
3. **Describe from the photo** writes down face, hair and clothes. Read it and correct trousers and shoes: the first photo
   does not show them.
4. **Main image**: generate, look at the suggestions enlarged and choose the one that looks most like the person. Not
   there yet? Generate again, that costs less than a bad card.
5. **Close-up** next, then the views your scenes need.

![The card made from the four photos: main image, close-up, front and profile](images/character-card-photos-card.jpg)

The finished card. The hair clip is only in photo 3, the shoes only in photo 4, and both came over.

In a scene click the card, and its close-up and main image go into the start image by themselves:
[From the card to the start image](CHARACTER_CARDS.md#from-the-card-to-the-start-image).

## Only old photos?

Choose the sharpest one from the front and crop it to head and shoulders.

Only one shot of the person in the film? Then the photo itself is the best start image, without a card:
[From a photo to a video](PHOTO_TO_VIDEO.md).

## For agents over MCP

`studio_command` `character.add` with `kind: "person"`, `facts: {gender, age}` and the photos as `refs`, the front one
first; then `cast_generate` with role `main`, let the user choose with `ask_user_choice`, then `closeup` and the other
views. Compare every picture with the photo, enlarged, before it becomes a reference.
