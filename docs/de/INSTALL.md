# NVAI-open installieren

*English: [../INSTALL.md](../INSTALL.md)*

NVAI-open erzeugt Medien lokal auf deiner eigenen Hardware:

- **Windows:** Bilder, Video mit Ton, Musik, 3D-Modelle und restaurierte Fotos auf deiner Grafikkarte, dazu das Studio
  für ganze Videos, eine Weboberfläche und ein MCP-Server für Claude Code.
- **macOS:** eine native App für Apple Silicon mit Bildern, Video, Musik, Fotorestaurierung und dem Studio.

Beide bieten dieselbe REST-API unter `http://127.0.0.1:8100`.

- [Windows: Installation mit dem Setup](#windows-installation-mit-dem-setup)
- [macOS: Installation aus der DMG](#macos-installation-aus-der-dmg)
- [Aus dem Quelltext bauen](#aus-dem-quelltext-bauen)
- [Optional: PhotoCraft-Add-on](#optional-photocraft-add-on)

---

## Windows: Installation mit dem Setup

`NVAI-open-Setup-<Version>.exe` braucht weder Python noch git. Es bringt eine eigene Kopie von uv mit und installiert
damit Python, ComfyUI und PyTorch in den getesteten Versionen. Es installiert nur für den aktuellen Benutzer, ohne
Administratorrechte.

### Voraussetzungen

| | |
|---|---|
| **Windows** | Windows 10 (ab Version 2004) oder Windows 11, 64 Bit |
| **Grafikkarte** | NVIDIA, AMD Radeon oder Intel Arc (beide experimentell, siehe unten); 8 GB VRAM gehen, 12–16 GB sind bequem |
| **Treiber** | NVIDIA ab 580.88 (nötig für PyTorch mit CUDA 13): https://www.nvidia.com/drivers. AMD: Adrenalin ab 26.2.2 |
| **Internet** | rund 3 GB beim Einrichten (vor allem PyTorch), dazu 5–40 GB pro Modell |
| **Platte** | rund 10 GB für das Programm, dazu Platz für die Modelle |

Das Setup prüft Grafikkarte und Treiber und warnt, wenn es keine passende Karte findet oder der Treiber zu alt ist.

### AMD Radeon und mehrere Grafikkarten (experimentell)

- **AMD Radeon:** Findet das Setup eine Radeon und keine NVIDIA-Karte, installiert es PyTorch mit ROCm 10 aus AMDs
  Paketen, prüft das mit einer kleinen Rechnung auf der Karte und nimmt ROCm 7.2.1, wenn das scheitert. Unter
  „Modelle“ zeigt „Für deine Karte“ die passenden Fassungen: FP8 und bf16 auf einer Radeon RX 9000 mit 16 GB,
  INT8 auf anderen Radeons. 3D braucht NVIDIA. Berichtet ist bisher eine RX 9060 XT 16 GB: LTX-2.5 mit Ton, 5 s in
  1280 × 704, in 409 s und Wan 2.2 A14B, 5 s in 1280 × 720, in 489 s. Von einer RX 6000 oder 7000 ist noch nichts bekannt,
  Rückmeldungen in [#2](https://github.com/Mantux775/NVAI-open/issues/2) helfen deshalb sehr; eine echte RX 5700 XT läuft über Vulkan,
  siehe unten. `install-runtime.ps1 -Gpu amd|nvidia` oder `-Rocm 10.0|7.2` erzwingt eine Wahl. Radeons mit 8 GB
  bekommen zusätzlich die GGUF-Modelle der Vulkan-Karten (FLUX.2 Klein 4B, Z-Image Turbo, FLUX 3 Klein,
  LTX-2.5 mit Ton, Wan 2.2 TI2V), weil die
  INT8-Fassungen nicht in ihren Speicher passen; diese wenigen rechnen über Vulkan, alles andere bleibt bei ROCm.
  NVAI-open startet ComfyUI auf einer Radeon ohne gepinnten Speicher und ohne seinen Modell-Compiler, beides machte in
  [#5](https://github.com/Mantux775/NVAI-open/issues/5) Fehler. Weitere Startoptionen zum Testen gehören in
  `comfy_start.json` im Datenordner, etwa `{"args": ["--disable-dynamic-vram"]}`. LTX-2.5 ist auf einer Radeon in
  1280 × 704 vorgewählt (5 Sekunden dauern auf einer RX 9060 XT rund 7 Minuten); 1080p bleibt wählbar. Die
  schnellsten Einstellungen für die eigene Karte findet
  [`scripts/amd_measure.py`](https://github.com/Mantux775/NVAI-open/blob/main/scripts/amd_measure.py): Es misst
  dieselben kurzen Aufträge mit mehreren Startkonfigurationen, schreibt eine Tabelle und legt die eigene Datei zurück.
- **Radeon RX 5000 und RX 6500/6400** (seit 0.5.38, experimentell): AMD bietet PyTorch mit ROCm inzwischen auch für
  diese Karten an. Das Setup installiert es, prüft es mit einer kleinen Rechnung auf der Karte und richtet zusätzlich
  Vulkan ein (siehe unten). Bilder und Videos rechnen zunächst über Vulkan, weil ROCm auf diesen Karten noch nicht
  gemessen ist; auf der RX 5000 berichten Nutzer anderer Programme von schwacher Leistung. Unter „Modelle“ →
  „Deine Hardware“ (oder per Klick auf die Speicher-Anzeige) rechnet **ComfyUI (ROCm, experimentell)** jedes Modell,
  das in den Grafikspeicher passt, und **Auto** geht zurück zu Vulkan. Scheitert die Prüfung, bleibt die Karte wie
  bisher bei Vulkan. In [Issue #3](https://github.com/Mantux775/NVAI-open/issues/3) läuft NVAI-open auf einer echten
  RX 5700 XT (8 GB): Stable Audio 3 war über Vulkan schnell, und nach weiteren Versuchen war Vulkan dort der beste der
  getesteten Wege (DirectML, Prozessor), bisher ohne Zeiten. ROCm und Video sind auf dieser Karte noch nicht
  ausprobiert, Berichte helfen deshalb sehr.
  ![Die Wahl an der Speicher-Anzeige auf einer Radeon RX 5700 XT: ComfyUI (ROCm, experimentell)](../images/rocm-choice-de.jpg)
- **Ältere Radeons und Intel-Karten** (Vega, Radeon VII, Polaris RX 400/500 und älter; Intel Arc) rechnen weder mit CUDA
  noch mit ROCm. Seit 0.5.35 richtet das Setup für sie Vulkan ein (experimentell):
  stable-diffusion.cpp rechnet Bilder und Videos, audio.cpp Ton und Sprecherstimme, oben steht „Vulkan
  (experimentell)“, und Generieren und Studio wählen die Modelle, die auf der Karte laufen. Einzelheiten und Messungen:
  [DIRECTML.md](DIRECTML.md). Sieht Vulkan keine eigene Grafikkarte (etwa nur eine Prozessorgrafik), rechnet NVAI-open
  auf dem Prozessor und warnt oben im Fenster („Rechnet auf dem Prozessor“, der Tooltip erklärt es): Bilder dauern sehr
  lange, Sprecherstimme und 3D gehen nicht, Studio-Schnitt und Export laufen normal.
  Mit einer unterstützten Karte oder einem aktuellen Treiber richtet „NVAI-open reparieren“ die Grafikkarte wieder ein.
- **Mehrere Karten:** Alles rechnet auf der stärksten Karte oder auf der, die du unter „Auf welcher Karte rechnen?“ wählst
  (Menü der Speicher-Anzeige, „Modelle“ → „Deine Hardware“ und Einrichtungsassistent; seit 1.9.15 auch zwischen GeForce,
  Radeon und Arc im selben Rechner, [Einzelheiten](KARTEN.md#andere-karte-oder-mehrere)). Bei mehreren Karten eines
  Herstellers bekommen Bildmodelle, Sprachmodelle und 3D unter „Modelle“ → „Grafikkarten“ auf Wunsch eine eigene Karte. In
  unserem Test mit zwei Karten brachte das Aufteilen keinen Gewinn
  ([Issue #1](https://github.com/Mantux775/NVAI-open/issues/1#issuecomment-6373776729)).
- **Später eine andere Karte:** Seit 1.9.15 merkt NVAI-open das beim nächsten Start und bietet an, sich dafür umzustellen;
  eine Neuinstallation ist nicht nötig ([Einzelheiten](KARTEN.md#andere-karte-oder-mehrere)).

### Windows SmartScreen

Das Setup ist nicht signiert. Windows zeigt deshalb eventuell **„Der Computer wurde durch Windows geschützt“**: auf
**„Weitere Informationen“** und dann auf **„Trotzdem ausführen“** klicken.

### Installieren

1. `NVAI-open-Setup-<Version>.exe` starten.
2. Den Programmordner wählen (Vorgabe `%LOCALAPPDATA%\Programs\NV-AI`).
3. Die Ordner für Daten (Bilder, Einstellungen, Protokolle; Vorgabe `%LOCALAPPDATA%\NV-AI`) und Modelle (Vorgabe
   `%LOCALAPPDATA%\NV-AI\models`) wählen. Ein Modell hat 5 bis 40 GB, eine große Platte lohnt sich. Beide Ordner müssen
   außerhalb des Programmordners liegen, damit Modelle und Bilder eine Deinstallation überstehen.
4. Die Installationsart wählen. **Vollständige Installation** bringt die 3D-Komponente (TripoSG; das Modell selbst,
   7,4 GB, lädst du später) und das PhotoCraft-Add-on mit. **Nur NVAI-open** deckt Bilder, Ton und Video ab.
   **Benutzerdefiniert** lässt dich auswählen.
5. Danach installiert das Setup Python, ComfyUI und PyTorch (rund 3 GB) in einem Konsolenfenster, das sich am Ende
   selbst schließt. Das dauert 5 bis 20 Minuten.

Scheitert der letzte Schritt, zeigt das Setup den Pfad zu `install.log`. Später lässt er sich mit
**„NVAI-open reparieren“** im Startmenü wiederholen.

### Erste Schritte

1. **NVAI-open** im Startmenü öffnen. Der Browser zeigt die App unter `http://127.0.0.1:8100`. Sie startet auf
   Englisch; die Liste oben rechts stellt auf Deutsch, 简体中文, Français oder Türkçe um.
2. Wählen, was du machen möchtest; NVAI-open lädt die Modelle dafür. Später prüft **„Einrichten …“** im Klappmenü der
   Speicher-Anzeige oben (auf den Balken klicken) deinen Rechner
   (auch, wie schnell das Laufwerk deiner Modelle ist) und richtet die Modelle für weitere Aufgaben ein
   ([Einrichtungsassistent](MODELLE.md#einrichtungsassistent-seit-150)). Alle Modelle stehen auch unter **„Modelle“**,
   als *empfohlen* markiert, wenn sie zu deiner Grafikkarte passen.
3. Unter **„Generieren“** einen Prompt eingeben. Der erste Auftrag nach dem Start dauert 30 bis 60 Sekunden länger,
   weil das Modell lädt.

**„NVAI-open beenden“** im Startmenü fährt alles herunter und gibt die Grafikkarte frei. NVAI-open aus Claude Code
oder einem anderen KI-Agenten (WorkBuddy, Cursor) nutzen: unter „Modelle → KI-Agenten (MCP)“ stehen Adresse und
Einträge zum Kopieren, Einzelheiten in [CLAUDE_CODE.md](../CLAUDE_CODE.md) (englisch).

![Der Reiter „Generieren“ auf Französisch, mit der Sprachliste oben rechts](../images/languages-fr.jpg)

![„Modelle → KI-Agenten (MCP)“: Adresse und Einträge für Claude Code, Codex, Gemini CLI und Cursor](../images/mcp-agents-de.jpg)

### FLUX 3 und LTX-2.5 (Zugang zu Hugging Face)

Black Forest Labs (FLUX 3 Image Klein) und Lightricks (LTX-2.5) verlangen, dass du ihre Lizenz vorher annimmst. Mit
einem kostenlosen Konto auf https://huggingface.co:

1. Die Lizenz annehmen unter https://huggingface.co/black-forest-labs/flux-3-image-klein-comfy und
   https://huggingface.co/Lightricks/LTX-2.5.
2. Einen Token mit Leserecht anlegen unter https://huggingface.co/settings/tokens.
3. Den Token in NVAI-open unter **„Modelle“** im Kasten „Hugging Face“ eintragen. Die Modellkarte zeigt danach, ob der
   Zugriff klappt.

Schritt für Schritt mit Bildern: [HUGGINGFACE.md](HUGGINGFACE.md). Lizenzen: FLUX 3 kommerziell nur unter 5 Mio. US-$
Jahresumsatz, und jedes Bild muss vor der Veröffentlichung geprüft werden; LTX-2.5 kostenlos unter 10 Mio. US-$.

### Modelle

NVAI-open enthält keine Modelle; zusammen wären es mehrere hundert Gigabyte. Du lädst sie unter **„Modelle“**, wo jedes
seine Größe, seinen Speicherbedarf und seine Lizenz zeigt. Die richtigen Fassungen für deine Karte sind als *empfohlen*
markiert:

| Grafikkarte | Bilder | Video | Fotos (schärfen) |
|---|---|---|---|
| RTX 50 | Qwen-Image-2512, FLUX 3 Image Klein und Krea 2 in NVFP4, MOSS-Image INT8 | LTX-2.5 NVFP4 | SeedVR2 7B NVFP4 |
| RTX 20, 30, 40 | dieselben in INT8, dazu Z-Image INT8 | LTX-2.5 W4A8 auf RTX 30/40 bis 16 GB, sonst INT8 | SeedVR2 7B INT8 |
| Radeon RX 9000 mit 16 GB | FP8- und bf16-Fassungen | LTX-2.5 INT8 | SeedVR2 7B FP8 |
| Andere Radeons ab der RX 6600 | INT8-Fassungen; mit 8 GB auch die GGUF-Modelle der nächsten Zeile | LTX-2.5 INT8 | SeedVR2 7B INT8 |
| Ältere Radeons, Intel Arc, GeForce GTX 900 und 1000 (Vulkan) | FLUX.2 Klein 4B und Z-Image Turbo (GGUF), SDXL; ab 15 GB auch FLUX 3 Klein (GGUF) | LTX-2.5 mit Ton (GGUF, ab 32 GB Arbeitsspeicher), Wan 2.2 TI2V 5B (GGUF) | noch nicht |
| GeForce GTX 16 | dieselben GGUF-Modelle über Vulkan | dieselben | SeedVR2 7B INT8 |

Für 3D bringt die vollständige Installation TripoSG mit. TRELLIS.2 (mit Texturen) braucht eine Installation aus dem
Quelltext (siehe [Optional: 3D-Worker](#optional-3d-worker)).

Ein Modell, das größer ist als der Grafikspeicher, läuft trotzdem: ComfyUI lädt Teile aus dem Arbeitsspeicher nach. An
einem normalen Anschluss kostete das wenig (Krea 2 INT8 mit 8 GB: 13,0 statt 12,2 s), an einem langsamen wie einem
Riser viel. Jedes Bild- und Videomodell ist als *unzensiert*, *teilweise zensiert* oder *zensiert* gekennzeichnet, die
Quelle steht im Tooltip.

### LoRAs (Hugging Face und Civitai)

„Modelle“ → „Modelle und LoRAs suchen“ findet auch LoRAs, auf Hugging Face und auf Civitai. Vor dem Download liest
NVAI-open den Dateikopf und sagt, zu welchem Modell eine LoRA passt. Civitai verlangt für die meisten Downloads einen
eigenen API-Schlüssel (civitai.com → Settings → API Keys). Eine selbst trainierte LoRA-Datei kommt über „Modelle“ →
„LoRA-Datei hinzufügen“ dazu.

Auf der Seite „Generieren“ steht jede passende LoRA unter dem gewählten Modell: anhaken, Stärke wählen (0,6–1,0 ist
üblich) und die Trigger-Wörter mit „+ Trigger“ in den Prompt holen. LoRAs für Wan 2.2 A14B kommen meist als High- und
Low-Noise-Datei: beide laden. Welche Modelle LoRAs nehmen, die getesteten und die REST-Aufrufe:
[LORAS.md](LORAS.md).

Lizenz und Inhalt einer LoRA stehen nur auf ihrer Seite; dort prüfen, bevor du etwas veröffentlichst.

### Speicherorte

„Modelle“ → „Speicherorte“ zeigt den Datenordner und den Modellordner mit dem freien Platz. „Durchsuchen …“ wählt
einen neuen Ordner, „NVAI-open jetzt neu starten“ übernimmt ihn. Vorhandene Dateien bleiben, wo sie sind: Zum
Mitnehmen NVAI-open beenden, die Dateien verschieben und wieder starten. Die Modelle gehören auf eine interne SSD: Auf
einem USB-Laufwerk oder einer Festplatte dauert das Laden eines großen Modells Minuten. Der Einrichtungsassistent
(**„Einrichten …“** im Klappmenü der Speicher-Anzeige oben) misst das Laufwerk.

### Abbrechen

Jeder Download und jede Generierung lässt sich abbrechen, auch solange sie in der Warteschlange stehen: in der
Download-Leiste, auf den Seiten „Modelle“ und „Generieren“ oder mit „Stopp“ in der Kopfzeile. Ein abgebrochener
Download behält seine fertigen Dateien, „Fortsetzen“ unter „Modelle“ lädt nur, was fehlt. REST:
`POST /api/jobs/{id}/cancel`.

### Problem melden

„Problem melden“ oben rechts: In einem Satz beschreiben, was passiert ist, und NVAI-open schreibt einen Bericht mit
Version, Windows, Grafikkarte, Treiber, installierten Modellen, den letzten Aufträgen und den Enden der Protokolle. Du
siehst ihn, bevor du ihn weitergibst. Er ist anonymisiert: Namen, Pfade, E-Mail-, IP- und MAC-Adressen und Tokens sind
ersetzt, Prompts und Bilder fehlen. „Auf GitHub melden“ öffnet ein vorausgefülltes Issue; die gespeicherte Datei dort
hineinziehen.

### Protokolle und Reparatur

Die Protokolle liegen im Datenordner (Vorgabe `%LOCALAPPDATA%\NV-AI`): `install.log` (Setup), `nvai-server.log`
(Server) und `comfyui.log` (Generierung). **„NVAI-open reparieren“** im Startmenü installiert Python, ComfyUI und
PyTorch neu. Die Einstellungen stehen in der Registry unter `HKCU\Software\NV-AI`; belegt ein anderes Programm Port
8100, dort einen anderen `Port` eintragen.

### Aktualisieren und deinstallieren

- **Aktualisieren:** das neuere Setup starten. Es beendet ein laufendes NVAI-open und behält deine Daten- und
  Modellordner. (Bis 0.5.7 hieß die App NV-AI; Ordner und Einstellungen behielten den Namen.) Nach einem Update
  öffnet sich einmal der Einrichtungsassistent und zeigt, was für deinen Rechner neu empfohlen ist.
- **Neue Version:** Gibt es eine, steht ein blaues „!“ neben dem Logo; ein Klick öffnet die Release-Seite mit dem
  Setup. Dafür fragt NVAI-open GitHub höchstens zweimal am Tag, ohne Angaben über deinen Rechner. Abschalten mit
  `{"update_check": false}` in der Datei `ui.json` im Datenordner (Vorgabe `%LOCALAPPDATA%\NV-AI\ui.json`).

  ![Das blaue „!“ neben dem Logo, wenn es eine neue Version gibt](../images/update-badge-de.jpg)
- **Deinstallieren:** **Einstellungen → Apps → NVAI-open**. Das entfernt den Programmordner und fragt dann getrennt,
  ob deine Bilder, Videos und Projekte und ob die geladenen Modelle gelöscht werden sollen; Vorgabe ist bei beiden
  **„Nein“**. Liegen die Modelle im selben Ordner wie die Daten, bleiben sie, wenn du nur die Daten löschst. Vor dem
  Löschen fragt es noch einmal und nennt die Ordner.

---

## macOS: Installation aus der DMG

NVAI-open für Mac ist eine native App für Apple Silicon. Sie bietet dieselbe REST-API wie unter Windows, das
PhotoCraft-Add-on und Claude Code arbeiten also genauso mit ihr.

### Voraussetzungen

| | |
|---|---|
| **Mac** | Apple Silicon, macOS 15 oder neuer (LTX-2.3 und LTX-2.5 brauchen macOS 26.3) |
| **Arbeitsspeicher** | 8 GB für Bilder und kurze Videos, ab 16 GB bequem |
| **Platte** | rund 1 GB für die App, dazu etwa 10 GB für FLUX.2 Klein |

### Installieren

Die DMG ist von Apple signiert und notarisiert.

1. `NVAI-open-<Version>.dmg` öffnen und **NVAI-open** in den Ordner „Programme“ ziehen; für PhotoCraft auch die
   Add-on-App **NVAI-open für PhotoCraft**.
2. NVAI-open öffnen. Unter **„Modelle“** FLUX.2 Klein laden (rund 10 GB, einmalig): ab 24 GB Arbeitsspeicher die
   8-Bit-Fassung, darunter die 4-Bit-Fassung.
3. Unter **„Generieren“** einen Prompt eingeben. Das erste Bild dauert länger, weil das Modell lädt.

Der Server startet mit der App, unabhängig vom Fenster, und lauscht nur auf `127.0.0.1:8100`.

**Neue Version** (seit Mac 1.4.0): Gibt es eine neuere DMG, steht unten rechts in der Statusleiste neben der Version ein
blaues „!“; ein Klick öffnet ihre Release-Seite. Zum Aktualisieren die neue App über die alte ziehen. Abschalten unter
**„Einstellungen → Dieser Mac“**.

### Was auf dem Mac läuft

| Was | Modelle | Speicher |
|---|---|---|
| Bilder | FLUX.2 Klein 4B (generieren, überarbeiten, füllen, erweitern, bis zu 3 Referenzbilder), Z-Image Turbo, Stable Diffusion als Core ML | ab 8 GB |
| Video | LTX-Video 2B aus Text oder einem Startbild, ohne Ton | ab 8 GB, bis 768 × 512 × 97 Bilder |
| | LTX-Video 13B | ab 16 GB (4 Bit) oder 24 GB (8 Bit) |
| | LTX-2.3 und LTX-2.5 mit Ton | ab 32 bzw. 64 GB, macOS 26.3 |
| Musik und Klänge | Stable Audio 3 | ab 8 GB |
| Sprecherstimme | Qwen3-TTS: VoiceDesign 1.7B in 4 Bit (aus einer Beschreibung), Base 0.6B in 8 Bit (aus einer Aufnahme) | ab 8 GB |
| Ton-Forensik | Whisper large-v3 (Core ML) für die Sprache, Qwen3.5 für die Übersetzung (9B ab 16 GB, sonst 4B) | ab 8 GB |
| Alte Fotos | FLUX.2 Klein, „Automatisch“ mit Qwen3.5 4B, Schärfen mit SeedVR2 3B | ab 8 GB |
| Prompt ausbauen | der Qwen3-4B-Text-Encoder von FLUX.2 Klein, ohne eigenen Download | ab 8 GB |
| Mit einem [gemieteten Server](REMOTE_GPU.md#auf-dem-mac) | FLUX 3, LTX-2.5 mit Ton, LongCat und die übrigen Modelle eines Windows-PCs mit NVIDIA-Karte | ab 8 GB; die Modelle liegen auf dem Server |

Gemessen ist nur, was auf einen Mac mini M1 mit 8 GB passt: ein 512 × 512-Bild mit FLUX.2 Klein in 4 Bit in rund
40 s, 30 s Musik in rund 13 s, 2 s Video in 768 × 512 in rund 95 s. Die größeren Videomodelle sind nach den Angaben
ihrer Autoren je Speicher empfohlen, nicht gemessen.

Qwen-Image und FLUX 3 laufen nicht auf dem Mac selbst, native, freie Portierungen gibt es dafür noch nicht; auf einem
[gemieteten Server](REMOTE_GPU.md#auf-dem-mac) schon. Core-ML-Modelle
haben eine feste Größe; andere Größen werden gestreckt.

### Dateien und Rückmeldung

- Daten: `~/Library/Application Support/NV-AI`. Protokoll: `~/Library/Logs/NV-AI/nvai.log`.
- **Einstellungen → „Problem melden“** schreibt einen anonymisierten Bericht wie unter Windows und öffnet ein
  vorausgefülltes Issue.

---

## Aus dem Quelltext bauen

### Windows: Entwicklungsumgebung

| | |
|---|---|
| **NVIDIA-Grafikkarte** | 8 GB VRAM gehen, 12–16 GB sind bequem; Treiber ab 580.88 |
| **Windows 10/11** | die Skripte sind PowerShell |
| **git** | https://git-scm.com/download/win |
| **uv** | `winget install astral-sh.uv`, legt die Python-Umgebungen an |
| **Node.js** | `npm` baut die Weboberfläche |
| **Platte** | 30 GB für die Installation, dazu 5–40 GB pro Modell |

```powershell
git clone https://github.com/Mantux775/NVAI-open.git
cd NVAI-open
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
```

Das Skript holt ComfyUI in der getesteten Version, legt zwei Python-Umgebungen an (den Server und das GPU-Backend mit
PyTorch für CUDA 13), baut die Weboberfläche und listet die Modelle, die zu deiner Karte passen. Rechne mit 10–20
Minuten.

```powershell
scripts\start.ps1     # danach http://127.0.0.1:8100 öffnen
scripts\stop.ps1      # beendet NVAI-open und ComfyUI
```

ComfyUI startet mit dem ersten Auftrag (rund 30 s, einmalig). Ist Port 8100 belegt, nennt `start.ps1` den Prozess,
statt einen zweiten Server zu starten.

**Zugriff von anderen Geräten:** `scripts\start.ps1 -Lan` lauscht auch im Netz. Andere Geräte schicken dann einen
Token im Header `X-NVAI-Token` (aus `$env:NVAI_TOKEN` oder `data\api_token`, das `-Lan` bei Bedarf anlegt). Die
Verbindung ist einfaches HTTP, von außen also über ein VPN.

**Claude Code:**

```powershell
claude mcp add --scope user --transport http nvai http://127.0.0.1:8100/mcp
```

Das braucht den laufenden Server; ohne ihn geht auch der stdio-Server:
`claude mcp add --scope user nvai -- "<Repository-Ordner>\server\.venv\Scripts\python.exe" -m nvai.mcp_server`.
Andere Agenten (Codex, Gemini CLI, WorkBuddy, Cursor, Claude Desktop): [docs/CLAUDE_CODE.md](../CLAUDE_CODE.md#setup) (englisch).

#### Optional: 3D-Worker

```powershell
scripts\setup_triposg.ps1     # Geometrie, MIT-Lizenz
scripts\setup_trellis2.ps1    # Geometrie und PBR-Texturen, braucht einen C++-Compiler
```

Vorher das Original-Repository nach `external\triposg` bzw. `external\trellis2` klonen. TRELLIS.2 kompiliert eine
CUDA-Erweiterung und braucht die Visual Studio 2022 Build Tools mit den C++-Werkzeugen.

#### Was wo liegt

```
server/             Server (FastAPI), MCP-Server, 3D-Worker (server/workers)
frontend/           Weboberfläche (React/Vite), gebaut nach frontend/dist/
scripts/            Einrichten, Starten, Beenden
packaging/windows/  Windows-Setup (Inno Setup)
packaging/tools/    Helfer für Releases
mac/NVAIMac/        NVAI-open für Mac (SwiftUI)
photocraft-addon/   PhotoCraft-Add-on
docs/               Dokumentation
```

### Das Windows-Setup bauen

```powershell
cd frontend; npm install; npm run build; cd ..
packaging\windows\build-setup.ps1 [-Addon <Ordner> | -WithoutAddon]
```

Dazu braucht es Inno Setup 6 (`winget install JRSoftware.InnoSetup --scope user`), uv und Python 3 im `PATH` und die
gebaute Weboberfläche. Das Skript sammelt den Servercode, die Weboberfläche, ComfyUI und TripoSG in festen Versionen,
uv und die gesperrten Paketlisten aus `packaging\windows\locks` und ruft dann Inno Setup auf. Ergebnis ist
`packaging\windows\build\NVAI-open-Setup-<Version>.exe`; die Version kommt aus `server\nvai\__init__.py`.

- Das PhotoCraft-Add-on wird zur wählbaren Komponente, wenn ein gebauter Add-on-Ordner da ist (`-Addon`,
  `$env:NVAI_ADDON_DIR` oder `photocraft-addon\dist\addon`).
- Auf dem Ziel-PC installiert das Setup genau die Paketversionen aus `locks\`, geprüft über ihre Prüfsummen.
- Die mitgelieferten `.ps1`-Skripte müssen reines ASCII sein (Windows PowerShell 5.1 liest sie als ANSI); das
  Bauskript prüft das.

### Die Mac-App bauen

Du brauchst einen Mac mit Apple Silicon, Xcode mit der Metal Toolchain (`xcodebuild -downloadComponent MetalToolchain`,
einmalig) und XcodeGen. Gebaut wird mit **xcodebuild**, nicht mit `swift build`: Nur Xcode übersetzt die Metal-Shader
von MLX. `project.yml` ist die XcodeGen-Vorlage, die Paketversionen stehen fest in `Package.resolved`.

Die Skripte in `mac/NVAIMac/scripts` erwarten das Projekt unter `~/NVAIMac` auf dem Mac:

| Skript | Was es tut |
|---|---|
| `sync.sh` | Von Windows (Git Bash): kopiert die Quellen per SSH nach `~/NVAIMac` auf deinen Mac, sein Name steht in `MAC_HOST` (`MAC_HOST=mein-mac bash scripts/sync.sh`), und ruft dort `xcodegen generate` auf |
| `make-remote.py` | Packt das Programm für einen gemieteten Server aus `server/` nach `Remote/build/`; vor dem Bauen ausführen, wenn sich `server/` geändert hat |
| `build.sh` | baut `~/NVAIMac/dd/Build/Products/Release/NVAI-open.app` (Release, arm64, ad hoc signiert) |
| `release.sh` | baut die DMG |

Direkt auf einem Mac: `mac/NVAIMac` nach `~/NVAIMac` kopieren, dort `xcodegen generate` ausführen und
`Package.resolved` nach `NVAIMac.xcodeproj/project.xcworkspace/xcshareddata/swiftpm/` kopieren. Danach
`zsh ~/NVAIMac/scripts/build.sh`.

Ein Testlauf mit eigenem Port: `open -n ~/NVAIMac/dd/Build/Products/Release/NVAI-open.app --args -serverPort 8110`.
`NVAI-open --snapshot <png> [--tab studio|generate|history|models|settings] --quit` speichert ein Bild des Fensters,
auch ohne Bildschirm.

#### Die DMG bauen

`zsh ~/NVAIMac/scripts/release.sh` baut `~/NVAIMac/release/NVAI-open-<Version>.dmg` mit der App, dem PhotoCraft-Add-on
(wenn die Umgebungsvariable `ADDON_DIR` auf den Ordner mit dessen `build-app.sh` zeigt) und einer Kurzanleitung. Mit
einem Zertifikat „Developer ID Application“ werden die Apps und die DMG signiert, notarisiert und mit dem
Notarisierungsticket versehen (für `notarytool` braucht es einen API-Schlüssel von App Store Connect); ohne Zertifikat
ist die DMG nur ad hoc signiert, für interne Tests. In einer SSH-Sitzung mit gesperrtem Schlüsselbund das Kennwort
über stdin übergeben und `--unlock-from-stdin` anhängen.

---

## Optional: PhotoCraft-Add-on

**NVAI-open für PhotoCraft** verbindet PhotoCraft mit einem lokalen NVAI-open. Es braucht PhotoCraft selbst (getestet mit 0.23.1):
https://github.com/storytold/photocraft/releases/latest

- **Windows:** Teil der vollständigen Installation. Fehlt PhotoCraft, bietet das Setup die Download-Seite an und
  installiert bei Bedarf die WebView2-Laufzeit. Das Add-on startet aus dem Startmenü (**NVAI-open für PhotoCraft**) und
  startet NVAI-open bei Bedarf mit.
- **macOS:** in der DMG als **NVAI-open für PhotoCraft**. Es startet NVAI-open ebenfalls selbst.

Das Add-on spricht über die REST-API unter `http://127.0.0.1:8100` mit NVAI-open und arbeitet deshalb unter Windows und
auf dem Mac gleich. Sein Quelltext liegt in [`photocraft-addon/`](../../photocraft-addon/).
