# Your graphics card and the right models

*Deutsch: [../de/tutorials/hardware.md](../de/tutorials/hardware.md) · [All tutorials](README.md)*

A model is like a craftsman: one paints, one films, one makes music. In this tutorial the assistant finds the right team for your
computer. You don't have to know anything about graphics cards.

<p align="center">
  <a href="https://www.youtube.com/watch?v=kEA7QoPs-Yc"><img src="../images/tutorial-hardware-video.jpg" width="640" alt="YouTube: Your graphics card and the right models"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=kEA7QoPs-Yc"><b>Watch the tutorial on YouTube</b></a> (under 2 minutes, in English), or follow it step by step below.</sub></p>

## Before you start

- **Install NVAI-open** and open it. [Here is the download](../../README.md#download).
- **Free space:** one model for pictures and one for videos take about 60 GB, all the recommended ones about 110 GB.
- **A little patience:** 60 GB take about an hour and a half at 100 Mbit/s. You can carry on with something else meanwhile.

## 1. Open the assistant

1. Click the memory display at the top. It shows how full the memory of your graphics card is.
2. Click **Set up …**.

![The memory display at the top, below it the menu with "Set up …"](../images/tutorial-hardware-open.jpg)

After the first start the assistant offers itself. You can open it again here at any time.

## 2. It looks at your computer

![Step 1 of the assistant: graphics card, memory and drive, each with a green check](../images/tutorial-hardware-check.jpg)

1. **Your graphics card:** it does the actual work.
2. **Your memory:** models that don't fit into the graphics card borrow from it.
3. **Your drive:** models are large, and a fast drive saves you a lot of waiting.

A green check means: all good. If something slows you down, such as a USB drive, the assistant says so and what helps. You can
move the models to a faster drive under **Models → Storage locations**.

## 3. Choose what you want to make

![Step 2: the tasks, "Automatic" and "Choose yourself", on the right the size and the time](../images/tutorial-hardware-tasks.jpg)

1. **Your tasks:** videos, pictures, music, sound effects, a voice. Uncheck what you don't need.
2. **Automatic** takes the best version for your card.
3. **Choose yourself** lets you pick another model for every task.
4. **Size and time:** how large the download is, and how long a typical job takes on your card.

## 4. The same craftsman, another toolbox

The same model comes in different packages. They are equally good, but each one suits other cards:

![The list of versions: LTX-2.5 as NVFP4, W4A8 and INT8](../images/tutorial-hardware-versions.jpg)

| Your card | The package for it |
|---|---|
| NVIDIA RTX 50 | **NVFP4** |
| NVIDIA RTX 20, 30 and 40 | **INT8**, for LTX-2.5 with up to 16 GB also **W4A8** |
| Radeon RX 7000 and 9000 | **FP8** or **bf16** for pictures, **INT8** for videos |
| Older Radeons and Intel Arc | **GGUF**, marked with "Vulkan" |

You don't have to remember that. **Automatic** knows it, and under **Models** the right version says *recommended*.

## 5. Start small

![Only videos and pictures are checked, the download shrinks from 107 to 62 GB](../images/tutorial-hardware-size.jpg)

Before anything is downloaded, you see how large it is. To start with, one model for pictures and one for videos is enough. Music
and voices can follow later, the assistant is always there.

Then click **Download and set up**. The downloads run in the background, a bar at the top shows how far they are.

## 6. Makers who ask first

Some makers want you to agree to their terms, for example those of LTX-2.5 and FLUX 3. The assistant writes **Hugging Face
account and license needed** next to these models.

You do that once, with a free account, and it takes about five minutes. [This guide](../HUGGINGFACE.md) shows every click.

You don't want an account? For pictures take **Qwen-Image-2512**, for videos **Wan 2.2 TI2V 5B**. Both download without one.

## 7. The test picture

![Step 3: the test run is finished, with the picture and the seconds it took](../images/tutorial-hardware-test.jpg)

At the end click **Start test run**. If the picture appears, everything works, and you see how long your card took.

## 8. Later: everyone in one place

Under **Models** you find the whole team again. **For your GPU** shows only those that suit your card.

![A model under "Models" with size, license, time and the buttons "Activate" and "Delete"](../images/tutorial-hardware-models.jpg)

1. **Time:** what a typical picture or clip takes on your card.
2. **Size** of the download.
3. **License:** a click opens it. It matters when you want to sell what you make.
4. **Activate** puts this model in front.
5. **Delete** gives you the space back. You can download it again at any time.

## 9. LoRAs: small add-ons

A LoRA teaches a model one more thing: a style, a camera move or one certain character. It is small, and you switch it on when you
need it.

![The same lighthouse twice, once in clay and once cut out of paper](../images/tutorial-hardware-loras.jpg)

You find them under **Models → LoRA**. More about it: [LoRAs explained](../LORAS.md).

## 10. A Radeon or an Intel card?

They work too, with the models that suit them. The assistant finds your card and offers only what runs on it.

![The same page on a Radeon and on an Intel Arc: other models are recommended there](../images/tutorial-hardware-cards.jpg)

Which card can do what, with measured times: [Which models on which card](../CARDS.md).

And if your card is too small for a project: in the **Remote GPU** box on the same page you connect a strong rented one for a few hours.
[Remote GPU](../REMOTE_GPU.md) shows how, and what stays private.

## 11. When a game needs the card

A game and a video at the same time make both slow. So NVAI-open looks first and asks before it starts:

![The question "The GPU is not free" with the name of the game](../images/tutorial-hardware-busy.jpg)

Close the game and click again, or choose **Compute anyway**.

## Go on from here

- [Studio, first steps](first-steps.md): your first little film, from one sentence
- [A quick tour: where is what](tour.md)
- [All models with their strengths](../MODELS.md) and [the best settings](../SETTINGS.md)
- [All tutorials](README.md)
