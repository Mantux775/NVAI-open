# Lettering that stays readable

*Deutsch: [../de/tutorials/schrift.md](../de/tutorials/schrift.md) · [All tutorials](README.md)*

Grandma left her cookie tin on the table, and suddenly it says "Please shave" instead of "Please share". Video models do that with small
letters. Today we give the tin its real words back, from a picture that you already have.

<p align="center">
  <a href="https://www.youtube.com/watch?v=loG5B4s_QWU"><img src="../images/tutorial-lettering-video.jpg" width="640" alt="YouTube: Lettering that stays readable"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=loG5B4s_QWU"><b>Watch the tutorial on YouTube</b></a> (under 2 minutes, in English), or follow it step by step below.</sub></p>

## What you need

- **NVAI-open.** The film already shows the next version, 1.12.4, which finds a light product on a light background by itself. In version 1.12.3, drag a
  box around the print in your picture (step 3); small drawings on a label can come out pale there.
- **A video scene with a label in it:** a tin, a bottle, a book, a sign on a wall.
- **A sharp picture of the same side.** A photo from your phone is enough, or the product picture from the shop.
- **No additional model.** This step only uses the processor, so your graphics card stays free. Our clip of 6 seconds in 1080p took not quite
  two minutes on a Ryzen 7 5700X.

## 1. Why small letters melt

![The same spot in the clip: on top the video model's letters, "Bahed every Sonday since 1942", below them the real print from the picture](../images/tutorial-lettering-melt.jpg)

A video model paints everything new in every frame, letters too. Large ones usually stay right. Small ones hold as long as nothing moves, and
melt as soon as the camera moves. A better prompt hardly changes that, and a second try rarely does.

So don't look for the lucky clip. Take one in which everything else is right, and put the real print back afterwards.

## 2. Your picture of the product

This picture decides everything, because every letter comes from it:

- **Sharp:** you can read the smallest line in it.
- **Straight from the front,** and the same side that the video shows.
- **On a plain background** if possible. Then NVAI-open finds the product by itself, even a light one on a light background.

Is it a photo with a kitchen around it? That works, too: you draw a box around the print in a moment.

You don't have a real product, because the tin only exists in your story? We made ours with *Krea 2 Turbo*, with every line of text in quotation
marks. It wrote all of them correctly, four times out of four.

## 3. Put the print back

![The scene on the right with the open section "Restore print": the picture of the tin in the reference field, below it the button](../images/tutorial-lettering-section.jpg)

1. Click the scene and open the section **Restore print** on the right.
2. Drag your picture from the media (1) into the field **Reference** (2). Is it still on your computer? **Choose or upload …** gets it.
3. For a photo with something around it: drag a rectangle around all the print, right in the small picture.
4. Click **Restore print** (3).

You can keep working in the meantime, also on the graphics card. Then a new take lies next to the old one, and nothing is lost.

## 4. Look closely

Hold the two takes against each other: click **Compare**, switch between them with the keys 1 and 2, and click the picture to enlarge a spot.
Read every line, letter by letter.

The words move with the tin and are exactly as soft as the picture around them. That is on purpose: letters sharper than the rest would look
glued on.

## 5. When the label isn't found

![Large picture of the scene with a rectangle drawn around the tin, at the top right the button "Done"](../images/tutorial-lettering-box.jpg)

Above the field you can read whether the print was found, for example *Print found in 1 of 1 shots*. If one is missing, for instance because the
product is small in the picture:

1. Open **Search boxes** and click **⤢ Draw large**.
2. Drag a rough rectangle around the product, a bit larger than the product itself.
3. Click **Done**, then **Restore print** again.

Try it without a box first. NVAI-open finds most labels by itself.

## 6. Into the film

Click **Conform**, confirm with **Conform (1)**, and the take with the right letters is in the edit, exactly where the old one was.

## A whole film about a product

![The assistant's ways, "A product with its real print" is chosen](../images/tutorial-lettering-assistant.jpg)

For an advertising clip or a film in which the product keeps returning, the [assistant](assistant.md) has a way of its own: **A product with its real
print**. You give it the picture once. After every finished clip it puts the real print back on by itself.

## Good to know

- **The product turns?** From about 30° on, the other side needs a picture of its own.
- **Check the start image first.** The shape of the label and the large letters have to be right there; the small ones can be put right afterwards.
- **Something in front of it,** like a hand or a glass, stays in front.
- **Close-ups that are already right** stay as they are.
- **It works outside the Studio, too:** on the page **Generate**, the button **Restore print** is below every finished video.
- **Any language, any writing:** nothing is read or translated, the picture itself is laid on the label.

## Go on from here

- [When a clip goes wrong](clip-goes-wrong.md): draft, start image and face put right in the same way
- [An old photo comes to life](photo-alive.md)
- [Share your film](share.md)
- [All settings of "Restore print"](../STUDIO.md)
