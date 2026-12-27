# Old photos: repair them, color them, put them in your film

*Deutsch: [../de/tutorials/alte-fotos.md](../de/tutorials/alte-fotos.md) · [All tutorials](README.md)*

Grandma didn't only bring cookies. She also found an old photo in a drawer: creased, scratched, one corner torn off. Today we bring it
back, give it its colors and let it be part of our film.

<p align="center">
  <a href="https://www.youtube.com/watch?v=phnoj4Hh854"><img src="../images/tutorial-old-photos-video.jpg" width="640" alt="YouTube: Old photos"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=phnoj4Hh854"><b>Watch the tutorial on YouTube</b></a> (1½ minutes, in English), or follow it step by step below.</sub></p>

## What you need

- **The photo as a file.** Scan it, or photograph it straight from above in daylight, without flash. The larger, the better.
- **Two models:** FLUX 3 Image Klein repairs and colors, SeedVR2 sharpens. [Your graphics card and the right models](hardware.md) shows
  how to load them.
- **A few minutes.** On an RTX 5060 Ti with 16 GB two versions with all three steps took 3 minutes 40 seconds.

The photo in this tutorial is an example picture that we made ourselves and aged. Your real ones stay with you: everything is computed on your
own computer.

## 1. Choose the photo

![The page "Restore" with the tile and the chosen photo](../images/tutorial-old-photos-restore.jpg)

1. Open **Generate** and click the tile **Restore**.
2. Click your photo in the list. If it isn't there yet, get it with **Upload image**.

Under **Save to** you choose the project the result belongs to.

## 2. Three steps, each with its own switch

![The three steps with their check boxes, "Automatic" is chosen](../images/tutorial-old-photos-steps.jpg)

1. **Remove damage:** scratches, creases, dust, torn corners. It is already switched on. Leave it on **Automatic**: NVAI-open looks at the photo and
   decides how much has to be repaired. If you want to decide yourself:

   | | When |
   |---|---|
   | **Gentle** | dust, scratches, creases on an otherwise good photo: only these spots are replaced, the faces stay as they are |
   | **Thorough** | water stains, fine cracks everywhere, a faded photo: the whole picture is drawn anew |

2. **Colorize:** a black and white photo gets colors. Only the color is new, light and shadow come from your photo.
3. **Sharpen and enlarge:** 2× is a good choice.

## 3. Help with the colors

![The box for hints with Grandma's sentence, two variants and the green button](../images/tutorial-old-photos-colors.jpg)

1. Nobody can see from a gray dress that it was blue. But somebody in your family may still know. Write it down:
   *her dress is light blue with a white collar, the cookies are golden brown*. In our tests such hints made the colors clearly more
   accurate.
2. Click **+** until it says **2 variants**.
3. Click **Restore photo**. The button tells you how long it takes.

## 4. Look at the faces

![The same face three times: in the old photo and in the two versions](../images/tutorial-old-photos-faces.jpg)

Click **Compare** above the results. Both versions and the original now lie on top of each other, and with **1**, **2** and **3** you switch between
them. A click on a face makes it large.

This is the most important step. The model draws what the scratches have covered, and sometimes it draws a face that looks like somebody else.
**It should still be her.** If it isn't, take the other version or run it again. Look at lettering, too: a small sign can get lost.

Your original stays as it is. The restored photo is a new file next to it.

![The photo before and after](../images/tutorial-old-photos-before-after.jpg)

## 5. Into the film

![The photo is dragged from the media on the left to the end of the film](../images/tutorial-old-photos-drag.jpg)

1. Go to the Studio. The photo is waiting in the media on the left.
2. Drag it into the timeline, right behind the last clip. A photo stays five seconds; pull its edge if you want it longer.

## 6. Let it come a little closer

![The section "Scale" with the two keyframes](../images/tutorial-old-photos-scale.jpg)

A still picture feels alive when it moves a tiny bit.

1. Click the photo in the timeline and put the red line at its beginning.
2. On the right, under **Scale**, click **◆ Set keyframe**. That's how it starts.
3. Put the line at the end of the photo and type **125** into the box. The second point sets itself.

Now it comes closer, slowly, all by itself. Less is more: 110 to 125 percent is enough.

## Good to know

- **Two people in the picture?** Compare every face, not only the one in front.
- **Only the colors are wrong?** Write another hint and run it again.
- **Already in color, just dusty?** Leave **Colorize** off.
- **A very small photo** gains the most from **Sharpen and enlarge**. The model fills in what is missing, so look twice.

## Go on from here

Have a look in your drawers. You might find a story there.

- [Generate, and how it works with the Studio](generate.md)
- [The timeline](timeline.md): dissolves, titles, sound
- [All tutorials](README.md)
