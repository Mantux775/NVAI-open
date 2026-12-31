# Installing NVAI-open

*Deutsch: [de/INSTALL.md](de/INSTALL.md)*

NVAI-open generates media locally on your own hardware:

- **Windows:** images, video with sound, music, 3D models and restored photos on your graphics card, with the Studio
  for whole videos, a web interface and an MCP server for Claude Code.
- **macOS:** a native app for Apple Silicon with images, video, music, photo restoration and the Studio.

Both offer the same REST API at `http://127.0.0.1:8100`.

- [Windows: install with the setup](#windows-install-with-the-setup)
- [macOS: install from the DMG](#macos-install-from-the-dmg)
- [Building from source](#building-from-source)
- [Optional: PhotoCraft add-on](#optional-photocraft-add-on)

---

## Windows: install with the setup

`NVAI-open-Setup-<version>.exe` needs neither Python nor git. It brings its own copy of uv and installs Python, ComfyUI
and PyTorch in the tested versions. It installs for the current user only, without administrator rights.

### Requirements

| | |
|---|---|
| **Windows** | Windows 10 (version 2004 or later) or Windows 11, 64-bit |
| **Graphics card** | NVIDIA, AMD Radeon or Intel Arc (both experimental, see below); 8 GB of VRAM is workable, 12–16 GB is comfortable |
| **Driver** | NVIDIA 580.88 or newer (needed by PyTorch with CUDA 13): https://www.nvidia.com/drivers. AMD: Adrenalin 26.2.2 or newer |
| **Internet** | about 3 GB during setup (mostly PyTorch), plus 5–40 GB per model |
| **Disk** | about 10 GB for the program, plus room for the models |

The setup checks the graphics card and the driver and warns if it finds no suitable card or the driver is too old.

### AMD Radeon and several graphics cards (experimental)

- **AMD Radeon:** if the setup finds a Radeon and no NVIDIA card, it installs PyTorch with ROCm 10 from AMD's packages,
  checks it with a small computation on the card and falls back to ROCm 7.2.1 if that fails. Under "Models", "For your
  GPU" shows the matching versions: FP8 and bf16 on a Radeon RX 9000 with 16 GB, INT8 on other Radeons. 3D needs
  NVIDIA. Reported so far from an RX 9060 XT 16 GB: LTX-2.5 with sound, 5 s at 1280 × 704, in 409 s and Wan 2.2 A14B,
  5 s at 1280 × 720, in 489 s. Nothing is known from an RX 6000 or 7000 yet, so feedback in
  [#2](https://github.com/Mantux775/NVAI-open/issues/2) helps a lot; a real RX 5700 XT runs through Vulkan, see below. `install-runtime.ps1 -Gpu amd|nvidia` or `-Rocm 10.0|7.2`
  forces a choice. Radeons with 8 GB also get the GGUF models of the Vulkan cards (FLUX.2 Klein 4B, Z-Image Turbo,
  FLUX 3 Klein, LTX-2.5 with sound, Wan 2.2 TI2V), because the INT8 versions do not fit into their memory; those few run through Vulkan, everything else
  stays with ROCm. NVAI-open starts ComfyUI on a Radeon without pinned memory and without its model compiler, both
  caused errors in [#5](https://github.com/Mantux775/NVAI-open/issues/5). Further start options for tests go into
  `comfy_start.json` in the data folder, for example `{"args": ["--disable-dynamic-vram"]}`. LTX-2.5 is preselected in
  1280 × 704 on a Radeon (5 seconds take about 7 minutes on an RX 9060 XT); 1080p stays selectable. To find the
  fastest settings for your card, run
  [`scripts/amd_measure.py`](https://github.com/Mantux775/NVAI-open/blob/main/scripts/amd_measure.py): it times the
  same short jobs with several start configurations, writes a table and puts your own file back.
- **Radeon RX 5000 and RX 6500/6400** (since 0.5.38, experimental): AMD now offers PyTorch with ROCm for these cards
  too. The setup installs it, checks it with a small computation on the card and also sets up Vulkan (see below).
  Images and videos compute through Vulkan by default, because ROCm is not measured on these cards yet; users of
  other programs report weak performance on the RX 5000. Under "Models" → "Your hardware" (or with a click on the
  memory display), **ComfyUI (ROCm, experimental)** computes every model that fits into the card's memory, and
  **Auto** goes back to Vulkan. If the check fails, the card stays on Vulkan as before. In
  [issue #3](https://github.com/Mantux775/NVAI-open/issues/3) NVAI-open runs on a real RX 5700 XT (8 GB): Stable Audio 3
  was fast through Vulkan, and after more tries Vulkan was the best of the ways tested there (DirectML, processor), so
  far without timings. ROCm and video have not been tried on that card yet, so reports help a lot.
  ![The choice at the memory display on a Radeon RX 5700 XT: ComfyUI (ROCm, experimental)](images/rocm-choice.jpg)
- **Older Radeons and Intel cards** (Vega, Radeon VII, Polaris RX 400/500 and older; Intel Arc) work with neither CUDA nor
  ROCm. Since 0.5.35 the setup gives them Vulkan instead (experimental):
  stable-diffusion.cpp computes images and videos, audio.cpp sound and the narrator voice, the top bar says "Vulkan
  (experimental)", and Generate and the Studio pick the models that run on the card. Details and measurements:
  [DIRECTML.md](DIRECTML.md). If Vulkan does not see a card of its own (only integrated graphics, for example),
  NVAI-open computes on the processor and warns at the top of the window ("Running on the CPU", the tooltip explains
  it): images take very long, the narrator voice and 3D do not work, Studio editing and export work normally. With a
  supported card or a current driver, "Repair NVAI-open" sets up the graphics card again.
- **Several cards:** everything runs on the strongest card, or on the one you choose under "Which card should compute?" (menu
  of the memory display, "Models" → "Your hardware" and the setup assistant; since 1.9.15 also between a GeForce, a Radeon
  and an Arc in the same computer, [details](CARDS.md#another-card-or-several)). With several cards of one maker, "Models" →
  "Graphics cards" can give image models, language models and 3D a card of their own. In our test with two cards, splitting
  the work brought no gain ([issue #1](https://github.com/Mantux775/NVAI-open/issues/1#issuecomment-6373776729)).
- **Another card later:** since 1.9.15 NVAI-open notices it at the next start and offers to set itself up for it; a new
  installation is not needed ([details](CARDS.md#another-card-or-several)).

### Windows SmartScreen

The setup is not code-signed, so Windows may show **"Windows protected your PC"**. Click **More info**, then
**Run anyway**.

### Installing

1. Run `NVAI-open-Setup-<version>.exe`.
2. Choose the program folder (default `%LOCALAPPDATA%\Programs\NV-AI`).
3. Choose the folders for data (images, settings, logs; default `%LOCALAPPDATA%\NV-AI`) and for models (default
   `%LOCALAPPDATA%\NV-AI\models`). A model has 5 to 40 GB, so a large drive makes sense. Both folders must be outside
   the program folder, so that your models and images survive an uninstall.
4. Choose the installation type. **Full installation** adds the 3D component (TripoSG; the model itself, 7.4 GB, is
   downloaded later) and the PhotoCraft add-on. **NVAI-open only** covers images, audio and video. **Custom** lets you
   pick.
5. The setup then installs Python, ComfyUI and PyTorch (about 3 GB) in a console window that closes by itself. This
   takes 5 to 20 minutes.

If the last step fails, the setup shows the path of `install.log`. You can retry later with **Repair NVAI-open** in
the Start menu.

### First steps

1. Open **NVAI-open** from the Start menu. Your browser shows the app at `http://127.0.0.1:8100`. It starts in
   English; the list at the top right switches to Deutsch, 简体中文, Français or Türkçe.
2. Pick what you want to make, and NVAI-open downloads the models for it. Later, **Set up …** in the menu of the memory display at the top (click the
   bar) checks your computer (also how fast the drive of your models is) and sets up the models for other tasks
   ([setup assistant](MODELS.md#setup-assistant-since-150)). Every model is also under **Models**, marked
   *recommended* if it suits your graphics card.
3. Under **Generate**, enter a prompt. The first job after a start takes 30 to 60 seconds longer while the model loads.

**Quit NVAI-open** in the Start menu shuts everything down and frees the graphics card. To use NVAI-open from Claude
Code or another AI agent (WorkBuddy, Cursor): "Models → AI agents (MCP)" shows the address and entries to copy,
details in [AGENTS_MCP.md](AGENTS_MCP.md).

![The Generate tab in Chinese, with the language list at the top right](images/languages-zh.jpg)

!["Models → AI agents (MCP)": the address and entries for Claude Code, Codex, Gemini CLI and Cursor](images/mcp-agents.jpg)

### FLUX 3 and LTX-2.5 (Hugging Face access)

Black Forest Labs (FLUX 3 Image Klein) and Lightricks (LTX-2.5) ask you to accept their license first. With a free
account at https://huggingface.co:

1. Accept the license at https://huggingface.co/black-forest-labs/flux-3-image-klein-comfy and
   https://huggingface.co/Lightricks/LTX-2.5.
2. Create a token with read access at https://huggingface.co/settings/tokens.
3. Enter the token in NVAI-open under **Models**, in the "Hugging Face" box. The model card then shows whether access
   works.

Step by step with pictures: [HUGGINGFACE.md](HUGGINGFACE.md). Licenses: FLUX 3 commercially only below US$5 million
annual revenue, and every image must be reviewed before it is published; LTX-2.5 free below US$10 million.

### Models

No models are included; together they weigh several hundred gigabytes. Download them under **Models**, where each one
shows its size, memory needs and license. NVAI-open marks the right versions for your card as *recommended*:

| Graphics card | Images | Video | Photos (sharpen) |
|---|---|---|---|
| RTX 50 | Qwen-Image-2512, FLUX 3 Image Klein and Krea 2 in NVFP4, MOSS-Image INT8 | LTX-2.5 NVFP4 | SeedVR2 7B NVFP4 |
| RTX 20, 30, 40 | the same in INT8, plus Z-Image INT8 | LTX-2.5 W4A8 on RTX 30/40 with up to 16 GB, otherwise INT8 | SeedVR2 7B INT8 |
| Radeon RX 9000 with 16 GB | FP8 and bf16 versions | LTX-2.5 INT8 | SeedVR2 7B FP8 |
| Other Radeons from the RX 6600 | INT8 versions; with 8 GB also the GGUF models of the next row | LTX-2.5 INT8 | SeedVR2 7B INT8 |
| Older Radeons, Intel Arc, GeForce GTX 900 and 1000 (Vulkan) | FLUX.2 Klein 4B and Z-Image Turbo (GGUF), SDXL; from 15 GB also FLUX 3 Klein (GGUF) | LTX-2.5 with sound (GGUF, from 32 GB of system memory), Wan 2.2 TI2V 5B (GGUF) | not yet |
| GeForce GTX 16 | the same GGUF models through Vulkan | the same | SeedVR2 7B INT8 |

For 3D the full installation includes TripoSG. TRELLIS.2 (with textures) needs an installation from source (see
[Optional: 3D workers](#optional-3d-workers)).

A model that is larger than the graphics memory still runs: ComfyUI streams parts from system memory. On a normal
connection that cost little (Krea 2 INT8 with 8 GB: 13.0 instead of 12.2 s), on a slow one such as a riser a lot. Every
image and video model is labeled *uncensored*, *partly censored* or *censored*, with the source in the tooltip.

### LoRAs (Hugging Face and Civitai)

"Models" → "Search models and LoRAs" also finds LoRAs, on Hugging Face and on Civitai. Before downloading, NVAI-open
reads the file header and tells which model a LoRA fits. Civitai needs your own API key for most downloads
(civitai.com → Settings → API Keys). A LoRA file you trained yourself goes in with "Models" → "Add your own files".

On the Generate page each matching LoRA appears under the selected model: tick it, set the strength (0.6–1.0 is usual)
and add its trigger words with "+ trigger". Wan 2.2 A14B LoRAs usually come as a high-noise and a low-noise file:
download both. Which models take LoRAs, the tested ones and the REST calls: [LORAS.md](LORAS.md).

Licenses and content of LoRAs are stated only on their pages; check them there before you publish anything.

### Storage locations

"Models" → "Storage locations" shows the data folder and the models folder with the free space. "Browse …" picks a new
folder, "Restart NVAI-open now" applies it. Existing files stay where they are: to take them along, quit NVAI-open,
move them and start it again. Keep the models on an internal SSD: on a USB drive or a hard disk, loading a large model
takes minutes. The setup assistant (**Set up …** in the menu of the memory display at the top) measures the drive.

### Cancelling

Every download and every generation can be cancelled, also while it waits in the queue: in the download bar, on the
Models and Generate pages, or with "Stop" in the header. A cancelled download keeps its finished files, and "Resume"
under "Models" downloads only what is missing. REST: `POST /api/jobs/{id}/cancel`.

### Reporting a problem

"Report a problem" at the top right: describe in a sentence what happened, and NVAI-open writes a report with the
version, Windows, graphics card, driver, installed models, the recent jobs and the ends of the logs. You see it before
passing it on. It is anonymized: names, paths, e-mail, IP and MAC addresses and tokens are replaced, and prompts and
images are left out. "Report on GitHub" opens a prefilled issue; drag the saved file into it.

### Logs and repair

The logs are in the data folder (default `%LOCALAPPDATA%\NV-AI`): `install.log` (setup), `nvai-server.log` (server)
and `comfyui.log` (generation). **Repair NVAI-open** in the Start menu installs Python, ComfyUI and PyTorch again. The
settings are in the registry under `HKCU\Software\NV-AI`; if another program uses port 8100, enter a different `Port`
there.

### Updating and uninstalling

- **Update:** run the newer setup. It stops a running NVAI-open first and keeps your data and model folders. (Up to
  0.5.7 the app was called NV-AI; folders and settings kept that name.) After an update the setup assistant opens
  once and shows what is newly recommended for your computer.
- **New version:** when there is one, a blue "!" appears next to the logo; a click opens the release page with the
  setup. For this NVAI-open asks GitHub at most twice a day, without any details about your computer. To turn it off,
  put `{"update_check": false}` into the file `ui.json` in the data folder (default `%LOCALAPPDATA%\NV-AI\ui.json`).

  ![The blue "!" next to the logo when a new version is out](images/update-badge.jpg)
- **Uninstall:** **Settings → Apps → NVAI-open**. It removes the program folder and then asks separately whether to
  delete your images, videos and projects and whether to delete the downloaded models; **No** is the default for both.
  If the models lie in the same folder as the data, they stay when you only delete the data. Before anything is
  deleted it asks once more and names the folders.

---

## macOS: install from the DMG

NVAI-open for Mac is a native app for Apple Silicon. It offers the same REST API as on Windows, so the PhotoCraft add-on
and Claude Code work with it the same way.

### Requirements

| | |
|---|---|
| **Mac** | Apple Silicon, macOS 15 or later (LTX-2.3 and LTX-2.5 need macOS 26.3) |
| **Memory** | 8 GB for images and short videos, 16 GB or more is comfortable |
| **Disk** | about 1 GB for the app, plus about 10 GB for FLUX.2 Klein |

### Installing

The DMG is signed and notarized by Apple.

1. Open `NVAI-open-<version>.dmg` and drag **NVAI-open** into your Applications folder; for PhotoCraft also the add-on
   app **NVAI-open für PhotoCraft**.
2. Open NVAI-open. Under **Models**, download FLUX.2 Klein (about 10 GB, once): the 8-bit version from 24 GB of memory,
   below that the 4-bit version.
3. Under **Generate**, enter a prompt. The first image takes longer while the model loads.

The server starts with the app, independently of the window, and listens only on `127.0.0.1:8100`.

**New version** (since Mac 1.4.0): when a newer DMG is out, a blue "!" appears in the status bar at the bottom right,
next to the version; a click opens its release page. To update, drag the new app over the old one. Turn the check off
under **Settings → This Mac**.

### What runs on the Mac

| What | Models | Memory |
|---|---|---|
| Images | FLUX.2 Klein 4B (generate, edit, fill, extend, up to 3 reference images), Z-Image Turbo, Stable Diffusion as Core ML | from 8 GB |
| Video | LTX-Video 2B from text or a start image, no sound | from 8 GB, up to 768 × 512 × 97 frames |
| | LTX-Video 13B | from 16 GB (4 bit) or 24 GB (8 bit) |
| | LTX-2.3 and LTX-2.5 with sound | from 32 and 64 GB, macOS 26.3 |
| Music and sounds | Stable Audio 3 | from 8 GB |
| Narrator voice | Qwen3-TTS: VoiceDesign 1.7B in 4 bit (from a description), Base 0.6B in 8 bit (from a recording) | from 8 GB |
| Audio forensics | Whisper large-v3 (Core ML) for speech, Qwen3.5 for the translation (9B from 16 GB, otherwise 4B) | from 8 GB |
| Old photos | FLUX.2 Klein, "Automatic" with Qwen3.5 4B, sharpening with SeedVR2 3B | from 8 GB |
| Expand prompt | the Qwen3-4B text encoder of FLUX.2 Klein, no extra download | from 8 GB |
| With a [rented server](REMOTE_GPU.md#on-the-mac) | FLUX 3, LTX-2.5 with sound, LongCat and the other models of a Windows PC with an NVIDIA card | from 8 GB; the models are on the server |

Only what fits a Mac mini M1 with 8 GB is measured: a 512 × 512 image with FLUX.2 Klein 4-bit in about 40 s, 30 s of
music in about 13 s, 2 s of video at 768 × 512 in about 95 s. The bigger video models are recommended by memory from
their authors' figures, not measured.

Qwen-Image and FLUX 3 do not run on the Mac itself, there are no native, free ports for them yet; on a
[rented server](REMOTE_GPU.md#on-the-mac) they do. Core ML models have a fixed
size; other sizes are stretched.

### Files and feedback

- Data: `~/Library/Application Support/NV-AI`. Log: `~/Library/Logs/NV-AI/nvai.log`.
- **Settings → "Report a problem"** writes an anonymized report like on Windows and opens a prefilled issue.

---

## Building from source

### Windows development setup

| | |
|---|---|
| **NVIDIA graphics card** | 8 GB of VRAM is workable, 12–16 GB is comfortable; driver 580.88 or newer |
| **Windows 10/11** | the scripts are PowerShell |
| **git** | https://git-scm.com/download/win |
| **uv** | `winget install astral-sh.uv`, creates the Python environments |
| **Node.js** | `npm` builds the web interface |
| **Disk** | 30 GB for the installation, plus 5–40 GB per model |

```powershell
git clone https://github.com/Mantux775/NVAI-open.git
cd NVAI-open
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
```

The script fetches ComfyUI at the tested version, creates two Python environments (the server, and the GPU backend with
PyTorch for CUDA 13), builds the web interface and lists the models that fit your card. Expect 10–20 minutes.

```powershell
scripts\start.ps1     # then open http://127.0.0.1:8100
scripts\stop.ps1      # stops NVAI-open and ComfyUI
```

ComfyUI starts with the first job (about 30 s, once). If port 8100 is busy, `start.ps1` names the process instead of
starting a second server.

**Access from other devices:** `scripts\start.ps1 -Lan` also listens on the network. Other devices then send a token in
the `X-NVAI-Token` header (from `$env:NVAI_TOKEN` or `data\api_token`, which `-Lan` creates if needed). The connection
is plain HTTP, so from outside use a VPN.

**Claude Code:**

```powershell
claude mcp add --scope user --transport http nvai http://127.0.0.1:8100/mcp
```

That needs the running server; without it, the stdio server works too:
`claude mcp add --scope user nvai -- "<repository folder>\server\.venv\Scripts\python.exe" -m nvai.mcp_server`.
Other agents (Codex, Gemini CLI, WorkBuddy, Cursor, Claude Desktop): [docs/AGENTS_MCP.md](AGENTS_MCP.md#setup).

#### Optional: 3D workers

```powershell
scripts\setup_triposg.ps1     # geometry, MIT license
scripts\setup_trellis2.ps1    # geometry and PBR textures, needs a C++ compiler
```

Clone the upstream repository into `external\triposg` or `external\trellis2` first. TRELLIS.2 compiles a CUDA extension
and needs the Visual Studio 2022 Build Tools with the C++ tools.

#### Repository layout

```
server/             server (FastAPI), MCP server, 3D workers (server/workers)
frontend/           web interface (React/Vite), built into frontend/dist/
scripts/            setup, start, stop
packaging/windows/  Windows setup (Inno Setup)
packaging/tools/    release helpers
mac/NVAIMac/        NVAI-open for Mac (SwiftUI)
photocraft-addon/   PhotoCraft add-on
docs/               documentation
```

### Building the Windows setup

```powershell
cd frontend; npm install; npm run build; cd ..
packaging\windows\build-setup.ps1 [-Addon <folder> | -WithoutAddon]
```

You need Inno Setup 6 (`winget install JRSoftware.InnoSetup --scope user`), uv and Python 3 on the `PATH`, and the
built web interface. The script collects the server code, the web interface, ComfyUI and TripoSG at pinned versions,
uv and the locked package lists from `packaging\windows\locks`, then runs Inno Setup. The result is
`packaging\windows\build\NVAI-open-Setup-<version>.exe`; the version comes from `server\nvai\__init__.py`.

- The PhotoCraft add-on becomes an optional component if a built add-on folder is found (`-Addon`, `$env:NVAI_ADDON_DIR`
  or `photocraft-addon\dist\addon`).
- On the target PC the setup installs exactly the package versions in `locks\`, checked by their hashes.
- The bundled `.ps1` scripts must be pure ASCII (Windows PowerShell 5.1 reads them as ANSI); the build script checks it.

### Building the Mac app

You need a Mac with Apple Silicon, Xcode with the Metal Toolchain (`xcodebuild -downloadComponent MetalToolchain`,
once) and XcodeGen. Build with **xcodebuild**, not `swift build`: only Xcode compiles MLX's Metal shaders.
`project.yml` is the XcodeGen spec, package versions are pinned in `Package.resolved`.

The scripts in `mac/NVAIMac/scripts` expect the project in `~/NVAIMac` on the Mac:

| Script | What it does |
|---|---|
| `sync.sh` | From Windows (Git Bash): copies the sources over SSH to `~/NVAIMac` on your Mac, its name in `MAC_HOST` (`MAC_HOST=my-mac bash scripts/sync.sh`), and runs `xcodegen generate` there |
| `make-remote.py` | Packs the program for a rented server from `server/` into `Remote/build/`; run it before building when `server/` has changed |
| `build.sh` | builds `~/NVAIMac/dd/Build/Products/Release/NVAI-open.app` (Release, arm64, ad-hoc signed) |
| `release.sh` | builds the DMG |

Working directly on a Mac: copy `mac/NVAIMac` to `~/NVAIMac`, run `xcodegen generate` there and copy `Package.resolved`
to `NVAIMac.xcodeproj/project.xcworkspace/xcshareddata/swiftpm/`. Then `zsh ~/NVAIMac/scripts/build.sh`.

A test run with its own port: `open -n ~/NVAIMac/dd/Build/Products/Release/NVAI-open.app --args -serverPort 8110`.
`NVAI-open --snapshot <png> [--tab studio|generate|history|models|settings] --quit` saves a picture of the window
without a screen.

#### Release DMG

`zsh ~/NVAIMac/scripts/release.sh` builds `~/NVAIMac/release/NVAI-open-<version>.dmg` with the app, the PhotoCraft
add-on (if the environment variable `ADDON_DIR` points to the folder with its `build-app.sh`) and a getting-started
text. With a "Developer ID Application"
certificate the apps and the DMG are signed, notarized and stapled (an App Store Connect API key is needed for
`notarytool`); without one the DMG is only ad-hoc signed, for internal tests. In an SSH session with a locked keychain,
pipe the password in and add `--unlock-from-stdin`.

---

## Optional: PhotoCraft add-on

**NVAI-open for PhotoCraft** connects PhotoCraft to a local NVAI-open. It needs PhotoCraft itself (tested with 0.23.1):
https://github.com/storytold/photocraft/releases/latest

- **Windows:** part of the full installation. If PhotoCraft is missing, the setup offers its download page and
  installs the WebView2 runtime if needed. Start the add-on from the Start menu (**NVAI-open for PhotoCraft**); it
  starts NVAI-open when needed.
- **macOS:** in the DMG as **NVAI-open für PhotoCraft**. It also starts NVAI-open by itself.

The add-on talks to NVAI-open over the REST API at `http://127.0.0.1:8100`, so it works the same on Windows and on the
Mac. Its source code is in [`photocraft-addon/`](../photocraft-addon/).
