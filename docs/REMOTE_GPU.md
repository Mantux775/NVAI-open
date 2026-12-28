*[Deutsche Fassung](de/REMOTE_GPU.md)*

# Compute on a rented server (remote GPU)

When your graphics card is not enough, NVAI-open can compute images, videos and music on a Linux server with an NVIDIA card
that you rent by the hour. NVAI-open itself, your projects and all results stay on your PC; only the computing runs there.

It is meant for the big project your PC cannot manage, for a deadline, or for a PC without a strong card: rent a card for a few
hours, finish the film, give it back. You keep control all the time: you choose the provider, the card and the models, and
there is no NVAI-open service in between.

**Rather watch it first?** The [tutorial](tutorials/remote-gpu.md) shows the whole way in under two minutes.

This is optional. Without a registered server everything stays on your computer, as before.

!["Models" → "Remote GPU" after the automatic setup: the server has computed a test image](images/remote-gpu.jpg)

## First: is the provider private enough for you?

On your PC everything stays with you. On a rented server it no longer does: the prompts, pictures, recordings and own LoRAs
of a job go there, and whoever runs the machine can technically get at them. So find out before you rent:

- Who owns the machine, a company or a private person?
- Which country is it in, and which law applies?
- What does the privacy policy say, and is there a data processing agreement (DPA)?

Upload photos and voices of other people only if they agree.

## What the server needs

- **Linux on x86-64.** Tested with Ubuntu 24.04.
- **An NVIDIA card with driver 580 or newer.** 24 to 32 GB of graphics memory are worth the rent; NVAI-open picks the model
  versions for the card itself, INT8 on an RTX 30 or 40, NVFP4 on an RTX 50.
- **32 GB of RAM or more.** Below 60 GB NVAI-open lets ComfyUI read the models from the disk instead of keeping them in
  memory, so 32 GB are enough for LTX-2.5 at full HD.
- **Full SSH access**, with a password or with an SSH key.
- **At least 60 GB of free disk space**, better 120 GB: the setup takes 6.5 GB, FLUX 3 for start images 18 GB and LTX-2.5 for
  videos 40 GB, LongCat for people who speak a recording 27 GB.

## Providers

None of them sponsors NVAI-open, and this is a starting point, not a guarantee. Read on the providers' pages on
25 December 2026; prices change.

| Provider | Where, and what to know |
|---|---|
| [Trooper.AI](https://www.trooper.ai/) | Germany, data centers in Germany, the Netherlands and France. A machine of your own, billed by the hour, login with a password. Frozen it still costs 10 %, stopped 35 %. |
| [Verda](https://verda.com/) | Finland (formerly DataCrunch), data centers in Helsinki and Hamburg. 32 GB from about US$1 per hour, login with an SSH key. A shut-down server keeps costing money until you delete it. |
| [Hetzner](https://www.hetzner.com/dedicated-rootserver/matrix-gpu/) | Germany; the GPU server with 24 GB (GEX45) is in Helsinki. A machine of your own, about €214 per month plus €209 setup once, without VAT. Rather for constant use. |
| [RunPod](https://www.runpod.io/) | USA, billed by the second. Take "Secure Cloud", those machines are in data centers; in the "Community Cloud" they belong to other people. Login with an SSH key. |
| [Vast.ai](https://vast.ai/) | USA, a marketplace: the machines belong to companies and private people. For anything personal, choose "Secure Cloud" only. Login with an SSH key; the storage costs money even when stopped. |

## Register it, step by step

1. **Rent and start the server** at the provider. Under "SSH" it shows a command such as
   `ssh name@connect01.example.com -p 22001`. Copy it.
2. **Open "Models" → "Remote GPU".** The button **Register a remote GPU …** in the menu of the memory display at the top right
   leads there too.
3. **Paste the command** into the first field; address, port and user fill themselves in. Enter the password and, if you
   like, the price per hour: NVAI-open then shows what the server has cost so far. **Connect and check**.
   - The password is needed only this once. NVAI-open uses it to add its own SSH key and does not store it.
   - Your provider wants an SSH key instead of a password? Open the line below the fields: it shows the key of your
     NVAI-open to copy. Then leave the password empty.
4. **Choose what you want to make on the server.** For each task NVAI-open names the model that fits the server's card best, with
   size, license and estimated time; video with sound and start images are ticked.
5. **Set everything up automatically.** One button, then these steps run by themselves:
   - ComfyUI and PyTorch go into a folder of their own there (`~/nvai-remote`); everything else on the server stays as it is.
     That took 76 seconds in a data center.
   - The server downloads the models itself, not through your connection. For models that need your Hugging Face token, your PC
     only passes on a link to the file that expires; the token never leaves your PC.
   - NVAI-open switches to the server and computes a test image, so you see that everything works.

   You can close the window meanwhile. If something fails, the reason stands there, and **Continue** goes on from that step.
6. **Choose where to compute:** under **Server** or, for a quick switch, in the menu of the memory display. While the server
   computes, the display at the top says **Remote** and shows its memory.

![What do you want to make on the server? Tasks with model, size and time, below them the button "Set everything up automatically"](images/remote-gpu-setup.jpg)

After that you work as usual, in Generate and in the Studio. So that you always see where something computes, the project, the
model of every scene, the model choice in Generate and finished clips carry the mark **Remote: name of your server**. If a project names
a model in a version the server does not have, for example NVFP4 for your RTX 50 while INT8 lies on the server, the scene uses
the version there and says so.

![The menu of the memory display with the choice](images/remote-gpu-menu.jpg)

## Models and storage on the server

![Models and storage: how full the server is, what takes up the space, and models to download](images/remote-gpu-models.jpg)

- **The bar** shows how full the server's disk is: models, NVAI-open's ComfyUI and PyTorch, everything else, free space.
- **Below it is every model with its size,** to delete one by one. Files several models share are listed separately. Cancelled
  downloads are under "Without a complete model".
- **Downloads work while your PC computes,** you do not have to switch to the server first. A model that no longer fits says
  so before you start.

## How fast is it?

Measured on a rented server with an RTX 4080 SUPER (32 GB, INT8 versions, 4 CPU cores, 32 GB of RAM), next to an RTX 5060 Ti
with 16 GB at home (NVFP4 versions). All times include sending the inputs and fetching the result:

| Job | Rented RTX 4080 SUPER 32 GB | RTX 5060 Ti 16 GB |
|---|---|---|
| Image 1024 × 1024, FLUX 3, new prompt / same prompt, new seed | 24 s / 5 s | 30 s / 13 to 16 s |
| Edit an image with a reference, FLUX 3 | 28 s | 45 s |
| Video 1280 × 704, 5 s with sound, LTX-2.5 | 48 s | 76 s |
| Video 1920 × 1088, 5 s, standard / best quality (DFR) | 108 s / 142 s | 160 s / 217 s |
| Video 1920 × 1088, best quality, 10 s / 15 s in one piece | 4:06 min / 6:07 min | does not fit |
| A person speaks a recording, 1280 × 704, LongCat with Spark, 4 s / 6 s | 3.5 min / 5.1 min | 6.5 min / 10.5 min |

The first video after an image takes about 40 s longer, because the server loads the other model first. So make all start images
first, then all videos; the Studio does that by itself. (25 December 2026 with ComfyUI 0.46; best quality, the long clips and LongCat 28 December 2026 with ComfyUI 0.50.)

## What computes where

| On the server | On your PC |
|---|---|
| images and start images, videos with sound, people who speak a recording (LongCat), music and sound effects | voices, singing, talking photo, 3D models, editing and export, LoRA training, audio tools |

Music and sound effects need an audio model on the server. As long as there is none, but one on your PC, they compute on your PC;
they only take a few seconds there.

For a job NVAI-open copies the files it needs to the server, fetches the result and deletes both there. Only ComfyUI and the
models stay. The connection is encrypted (SSH).

If the connection breaks, the server keeps computing: NVAI-open connects again and fetches the result. If the server itself
stops, **Resume** in the history continues LTX-2.5 and Wan 2.2 videos after the last finished pass.

Two computers may share a server, a Windows PC and a Mac too. Each job waits for the one before it, and NVAI-open tells you while
yours is waiting. When one of you switches away or closes NVAI-open, the other one's job goes on, and a cancel only ends your own.
Both need 1.12.3 or newer: with an older version, switching away also ends the other one's job. Stopping the server ends everything
on it, so NVAI-open looks first and tells you when somebody else is computing there.

## On the Mac

NVAI-open for Mac has all of this too, in the same place and with the same buttons. Two things are different:

- **NVAI-open's own job program runs on the server as well.** The Mac app is a native app without Python, so it hands over the
  whole job: the program that computes on a Windows PC is installed next to ComfyUI, in `~/nvai-remote/app`. It listens
  only on the server itself, answers only with a key that is new at every start, and ends by itself after 15 minutes without
  work. When a job is done, the Mac fetches the result and deletes everything that belongs to the job there. A job that broke off and
  can be resumed keeps its files there; once you delete it from the history, the next job tidies them up. If you let it clean
  up when you unregister, the program and the key go, and the models and ComfyUI too, unless another computer uses them as well.
- **What computes where:** on the server images and videos with sound, people who speak a recording, restoring and sharpening
  photos, expanding a prompt, the tools for a finished video, restoring a product print, and music and sound effects once there
  is an audio model. On your Mac: voices, editing and export, the check of new takes, audio forensics, and everything with
  the models of your Mac, which you can still choose.

## Keep your server closed

A rented server is on the internet, and people look for open ones all day. NVAI-open's own ComfyUI is not reachable from
outside: it only listens on the server itself, and your PC talks to it through the SSH connection. The rest is up to you:

- **Leave your provider's firewall on.** NVAI-open only needs the SSH access and no other open port. There is no need to
  limit it to your own address; on many connections that changes every night. Some providers ask you not to set up another
  firewall on the server itself, because you could lock yourself out.
- **Never leave a preinstalled ComfyUI or Jupyter running without a password.** Set one or switch it off. Anyone who reaches
  it computes at your expense and can get at your files. **Security** in the same section shows what NVAI-open finds on the
  server. It looks when you open the section, when you switch to the server and on **Check now**; an open one is also marked in
  the menu of the memory display.
- **Do you use that ComfyUI yourself?** Let it listen only on the server (`--listen 127.0.0.1`) and open it through the SSH
  connection: `ssh -L 18188:127.0.0.1:8188 name@connect01.example.com -p 22001`, then http://127.0.0.1:18188 in your browser.
  Put in the port your ComfyUI really uses.
- **An SSH key is safer than a password.** NVAI-open adds its own when you register. If your provider lets you switch off
  password login, you can do that afterwards; but keep a second way in, for example its web console. After a new installation
  of Windows NVAI-open has a new key.
- **Never pass on the provider's password or API key.** With the key, servers can be rented on your bill. If you enter it
  under **Costs under control**, it stays encrypted on your PC and goes only to that provider.

## What it costs

The server costs money as long as it runs, even when nothing computes. NVAI-open never stops it by itself, not even when you
close it. It helps you to keep an eye on it:

- **It reminds you.** When nothing has computed there for 20 minutes, a bar at the top says so, with what the time has cost. If
  you quit NVAI-open while the server is running, a message tells you that, too.
- **You stop it right here,** so far at Trooper.AI. Under **Costs under control** enter your API key once (READ + WRITE, the
  link to create one is next to it). Then you find **Stop now** and **Start** there. Before it stops the server it asks once and
  tells you how often you have done that lately, because too much stopping and starting can annoy a provider. The next job starts a stopped server by
  itself. NVAI-open rents and cancels nothing with the key, and it never freezes the server (why is explained below).
- **At other providers** you stop it there; the link is under **Server** if NVAI-open knows the provider.

![Costs under control: the reminder, the start for a job, the rules of the provider and the button to stop](images/remote-gpu-costs.jpg)

Many providers charge for a stopped server too, because your data stays on the disk and often the card stays reserved for you. At
Trooper.AI it is 35 % when billed by the hour. If you only need the server now and then, look at that price first. If you will not
need it for days, cancelling it is cheaper; your models there are gone then and load again next time.

## Every provider has rules

Read your provider's terms before you rent, and keep to them. Otherwise it can block your server or even your account. This is
what we learned at Trooper.AI:

- **Do not freeze it.** Frozen, a server costs less than stopped (10 instead of 35 %), so it looks tempting. But after three starts
  from frozen within three hours, or nine within twelve, it stays blocked for twelve hours. That is not in the documentation; we ran
  into it with our own tests. So NVAI-open never freezes your server and has no button for it. Do it in the provider's dashboard
  only if you will not need the server for a longer time.
- **For a pause, stop it.** The card [stays reserved for you](https://www.trooper.ai/docs/blibs/status) and the server starts again quickly.
  After six days in a row the provider may freeze a stopped server itself ([terms](https://www.trooper.ai/terms), 4.8).
- **But do not stop it too often.** We know no number for that, only the one for freezing. The provider can take a server that stops
  and starts all the time for misuse, though. In a short break, just let it run: an hour at €0.64 costs less than a blocked evening.
- **No port scans, and no poking at the provider's technology.** The [terms](https://www.trooper.ai/terms) (4.3 to 4.6) forbid both.
  NVAI-open looks only at your own programs on the server, through your own login, never from outside.
- **Do not delete the server to get around a block.** Deleting or resetting servers often can be taken for an analysis of the
  infrastructure, and that can cost you your account. Your models would be gone, too.

NVAI-open counts the starts from frozen that it sees, warns you before it gets tight, and tells you when a start is blocked and from when on it
works again. Meanwhile it does not keep asking. Until then your own card can compute: choose **This PC** in the memory display at
the top. AI agents that work with NVAI-open get these rules as well.

## When something changes

- **New address or port,** for example after it was frozen: with your API key NVAI-open takes it over by itself, otherwise
  **Change address or price …** under **Server**. NVAI-open checks that it is really the same server.
- **After an update of NVAI-open** the server gets the matching version at the next job; your models there stay. If two
  computers share it, update NVAI-open on both, otherwise each sets it up its own way again.
- **The server refuses your password?** Then it answers, so address and port are right. Copy the password from the provider again
  instead of from a chat message, where characters easily get lost. It also works without one: open "Does your provider want an SSH
  key instead of a password?" below the fields and add that line at the provider.
- **Taking a break from it?** **Unregister …** only makes NVAI-open forget the server. The models and the access stay there, so when you
  register it again you go on right away, without a password.
- **Done with it?** Tick **Clean up on the server first** when you unregister: that deletes NVAI-open's folder with all models there and
  removes the key. Then cancel the server at the provider: until you do, it keeps costing money.
- **Something does not work?** "Report a problem" at the top adds the server's log, without address and user name.
