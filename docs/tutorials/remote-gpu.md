# Rent a strong graphics card

*Deutsch: [../de/tutorials/remote-gpu.md](../de/tutorials/remote-gpu.md) · [All tutorials](README.md)*

Sometimes a project is bigger than your graphics card. You don't have to buy a new one for that. You can rent one for an evening: the
computing happens there, and your project stays at home.

> [!WARNING]
> **Renting costs real money. Please read this before you rent anything.**
>
> - **The clock runs as long as the server runs**, overnight too, and even when nothing computes. NVAI-open reminds you, but it never
>   stops the server by itself.
> - **Stopped doesn't mean free.** Your models stay on its disk, and many providers charge for that. The costs only end when you cancel the
>   server, and then everything on it is gone.
> - **Stopping and starting all the time can get you blocked.** Do your work in one go, and read the provider's rules first.
> - **The price per hour is often not everything.** Tax, a setup fee, storage or a minimum term can come on top, and credit you don't use may
>   be lost.
> - **Your pictures, voices and texts lie on somebody else's computer** while it computes.
>
> **How to estimate the costs: all the hours the server is on × the price per hour, plus what it costs while it is stopped.** With our test
> server (€0.64 an hour), eight scenes with four tries each are about an hour and a half of computing. With setting up, start images and
> looking at everything it becomes four to five hours, so **about €3**. The same server, forgotten for a week, costs **€108**.
>
> **We take no liability** for costs, lost data or trouble with a provider. The contract is yours, and prices and rules change.
>
> **Be sure to talk it through with a chatbot first**, for example Claude, ChatGPT or Gemini. Give it the provider's prices and terms, and ask:
>
> ```text
> I want to rent a Linux server with an NVIDIA graphics card by the hour to make AI videos.
> Here are the provider's prices and terms: ...
> What do five hours cost me in total?
> What does the server cost while it is stopped, and when does the billing really end?
> What could get me blocked? What happens to my data and to credit I don't use?
> Show me everything that could get expensive.
> ```
>
> A chatbot can be wrong, too. Check what it says about prices on the provider's page.

<p align="center">
  <a href="https://www.youtube.com/watch?v=bhqxoSbUvAc"><img src="../images/tutorial-remote-gpu-video.jpg" width="640" alt="YouTube: Rent a strong graphics card"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=bhqxoSbUvAc"><b>Watch the tutorial on YouTube</b></a> (under 2 minutes, in English), or follow it step by step below.</sub></p>

## What you need

- **A project that waits for something stronger.** Eight scenes in full HD, for example, while your PC wants to go to sleep.
- **A rented server.** Linux with an NVIDIA card, best with 24 or 32 GB of graphics memory, 32 GB of RAM and 150 GB of disk. You need full
  access by SSH, and it should be one you can cancel any day.
- **A few euros or dollars.** The server we tested with, an RTX 4080 SUPER with 32 GB, cost €0.64 an hour in December 2026.
- **Half an hour the first time.** Our server needed about 20 minutes to get ready, and it did that alone.

## 1. First: is the provider private enough for you?

![The section "Remote GPU" under Models with the opened note about privacy](../images/tutorial-remote-gpu-note.jpg)

1. Open **Models** and click **Remote GPU**.
2. Please read the yellow note before anything else.

On your PC everything stays with you. On a rented server it doesn't: your sentences, your pictures and your recordings travel to a
computer that belongs to somebody else. Find out who that is, in which country it stands, and what the privacy policy says. Photos and
voices of other people only go there if these people agree.

## 2. Find a provider

![The list of providers: Trooper.AI, Verda, Hetzner, RunPod and Vast.ai, each with one line about place, price and login](../images/tutorial-remote-gpu-providers.jpg)

Click **See providers**. The list is a starting point, and nobody pays me for it. Prices change, so look at the provider's page.

Rent and start the server there. Under "SSH" the provider shows a command that looks like `ssh name@connect01.example.com -p 22001`. Copy it.

## 3. Register your server

![The form with address, port, user, password and price, below it the button "Connect and check"](../images/tutorial-remote-gpu-form.jpg)

1. Paste the command into the first field. Address, port and user fill themselves in.
2. Enter the **password**. NVAI-open uses it once to add its own key, and never stores it.
3. Enter the **price per hour** if you like. Then NVAI-open tells you what the server has cost so far.
4. Click **Connect and check**.

Your provider wants an SSH key instead of a password? Open the line below the fields and copy the key from there.

## 4. One button does the rest

![Choose what you want to make, below it the button "Set everything up automatically" and the running steps](../images/tutorial-remote-gpu-setup.jpg)

1. Tick what you want to make there. Videos and start images are ticked already.
2. Click **Set everything up automatically**.

These steps now run by themselves:

| Step | How long it took on our server |
|---|---|
| Programs | 1:16 min |
| Models for videos and start images, 58 GB | about 18 min |
| Test image | 29 s |

The server downloads everything itself, so your own internet stays free. You can close the window and make some tea.

![Done: the test picture of a lighthouse](../images/tutorial-remote-gpu-done.jpg)

When the lighthouse appears, everything works.

## 5. Decide where to compute

![The menu of the memory display with "This PC" and "Rented server"](../images/tutorial-remote-gpu-where.jpg)

Click the memory display at the top.

1. **This PC**: everything as before.
2. **Your server**: pictures and videos compute there from now on.

While the server computes, the display says **Remote**. You can switch as often as you like, just not in the middle of a job.

## 6. Work as usual

![Grandma's clip in the edit, and on the right the line that says it was made on the server](../images/tutorial-remote-gpu-mark.jpg)

In the Studio nothing else changes. Click the green button, and the clips come back to your project.

1. Click a clip …
2. … and on the right you read how it was made, also on which computer: **Remote: Rented server**.

Make all start images first and the videos after that. Then the server doesn't have to change the model in between. If you press the green
button for the whole project, NVAI-open does it in this order.

## 7. Keep an eye on the clock

![The costs so far in the menu, below it the reminder that nothing has computed for 26 minutes](../images/tutorial-remote-gpu-clock.jpg)

The server costs money as long as it runs, even when it does nothing.

1. In the menu you see how long it has been running and what that cost.
2. When nothing has computed there for a while, NVAI-open reminds you at the top.

When you are done, stop the server **at the provider**. Look up what a stopped server costs there, because it's often not zero: your
models stay on its disk. If you won't need it again, cancel it.

At Trooper.AI you can do that without leaving NVAI-open: enter your API key once under **Costs under control** below the server. Then
**Stop now** is close at hand, and the next job starts the server again. NVAI-open never stops it by itself, and it asks you first: a server
that stops and starts all the time can get blocked, so in a short break better let it run.

## Your project stays at home

Only the job travels: the sentence, the pictures it needs, and back comes the finished clip. After every job these files are deleted on the
server. Your project, your cards, your voice and the edit are on your PC the whole time. Voices, singing, 3D and the export compute there,
too.

## Good to know

- **The connection breaks?** The server keeps computing. NVAI-open connects again and fetches the result.
- **How much faster is it?** A clip of 5 seconds in full HD took 108 seconds there and 160 seconds on an RTX 5060 Ti at home. With 32 GB you
  also get longer clips, and people who speak your recording. [All measured times](../REMOTE_GPU.md#how-fast-is-it)
- **Every provider has rules.** Trooper.AI, for example, blocks a server for twelve hours when it was frozen and started again three times
  within three hours, and forbids port scans. So do your work in one go, and stop the server instead of freezing it.
  [The rules we know](../REMOTE_GPU.md#every-provider-has-rules)
- **Two computers can share a server**, both with NVAI-open 1.12.3 or newer. Their jobs wait for each other. Stopping the server ends everything
  on it, so NVAI-open tells you when somebody else is computing there.

## Go on from here

- [The complete guide to the remote GPU](../REMOTE_GPU.md), with everything about security
- [Your graphics card and the right models](hardware.md): what your own card can do
- [All tutorials](README.md)
