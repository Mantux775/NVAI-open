# MiniMax H3: lange Clips auf 16 GB, tela gegen ComfyUI

Wie lang kann ein einzelner MiniMax-H3-Clip am Stück auf einer Grafikkarte mit 16 GB werden, wie lange rechnet er, und
was ändert der Rechenweg? Gemessen mit NVAI-open auf einer RTX 5060 Ti an einer Verfolgungsszene, die als durchgehende
Einstellung ohne Schnitt geplant war, über tela und über ComfyUI.

> **Lizenz:** MiniMax H3 darf in der EU, in Großbritannien, Südkorea und den USA nur mit einer eigenen Lizenz von
> MiniMax genutzt werden, auch privat und für die Ergebnisse. Einzelheiten in [MODELLE.md](MODELLE.md).

## Kurz gesagt

- **Am Stück** rechnet tela auf 16 GB (Budget 13,5 GiB) in 1344 × 768 bis 328 Bilder (13,7 s) und in 1920 × 1088 bis
  175 Bilder (7,3 s). Darüber teilt es den Clip selbst in Fenster von 141 Bildern.
- **An den Fenstergrenzen springt das Bild:** im Kontrolllauf (15 s, 768p, ein Prompt für alle Fenster) bei 5,9 s,
  ebenso bei 10 s in 1080p mit einem eigenen Prompt-Abschnitt je Fenster; dort trägt der Dieb danach andere Kleidung.
  Abschnitte je Fenster (` || `) verhindern den Sprung nicht.
- **ComfyUI rechnet am Stück, ohne Sprung:** 10 s in 1080p mit dem Turbo-LoRA (8 Schritte) in 36:37 min, so lange wie
  tela (36:14 min, 2 Fenster × 20 Schritte). Dafür belegt es bis 44 GB Arbeitsspeicher (Commit 57 GB) und schiebt
  geschätzt rund 7 TB über PCIe; mit 32 GB Arbeitsspeicher ist das nicht machbar.
- **Bildqualität:** In der Verfolgung mit Totalen blieben die Gesichter klein und weich, meist 11 bis 80 px breit, nur
  in halbnahen Momenten 83 bis 230 px. Saubere Augen brauchen rund 200 px. Dazu kommt Bewegungsunschärfe
  durch Rennen und Handkamera. Für schnelle Szenen mit vielen kleinen Figuren reicht die Qualität auf 16 GB nicht;
  MiniMax H3 eignet sich hier für ruhige Nahaufnahmen.
- Die Reihe endete deshalb nach 10 s; 15, 20 und 30 s mit Abschnitten je Fenster wurden nicht gerechnet.

## Die Szene

- Ein Taschendieb schnappt eine Handtasche von einem Cafétisch, ein Polizist zu Fuß verfolgt ihn. Text zu Video ohne
  Startbild, damit nur das Videomodell rechnet. Seed 42, 24 fps, Ton erzeugt.
- **10 s (243 Bilder)** in drei Fassungen: tela in 1344 × 768 (am Stück), tela in 1920 × 1088 (2 Fenster) und ComfyUI
  in 1920 × 1088 (am Stück). Für 1080p steht die Kamera etwas näher, die Figuren von den Knien aufwärts.
- **Kontrolllauf 15 s (362 Bilder)** in 1344 × 768 mit einem Prompt für den ganzen Clip.
- MiniMax H3 ist auf 5 bis 15 s trainiert (124 bis 362 Bilder). Die Prompts stehen unten zum Aufklappen.

## Fenster und Abschnitte im Prompt

Passt ein Clip nicht am Stück in den Grafikspeicher („single-pass needs ~23.3 GiB > 13.5 GiB VRAM budget“ beim
Kontrolllauf), rechnet tela in zeitlichen Fenstern. Es wählt das größte Fenster, das passt; hier waren es in beiden
Auflösungen 42 Zeitschritte des Latents (141 Bilder, 5,9 s) im Abstand von 30 Zeitschritten (102 Bilder, 4,25 s). Bei
Text zu Video übernimmt jedes Fenster die überlappenden Bilder des vorigen unverändert (`--window-blend pin`) und
rechnet nur die neuen.

| Länge | 1344 × 768 | 1920 × 1088 | neue Bilder je Fenster ab |
|---|---|---|---|
| 7,3 s (175 Bilder) | am Stück | am Stück | – |
| 10 s (243) | am Stück | 2 Fenster | 0 · 5,9 s |
| 13,7 s (328) | am Stück | – | – |
| 15 s (362) | 4 Fenster | 4 Fenster | 0 · 5,9 · 10,1 · 14,4 s |
| 20 s (481) | – | 5 Fenster | 0 · 5,9 · 10,1 · 14,4 · 18,6 s |

Ermittelt mit kurzen Probeläufen (tela meldet die Zahl der Schritte, 20 je Fenster). Ohne weitere Angabe bekommt jedes
Fenster den ganzen Prompt. tela nimmt je Fenster einen eigenen Abschnitt, getrennt durch ` || ` (auch ` | ` trennt; hat
ein Clip mehr Fenster als Abschnitte, wiederholt sich der letzte). Im 1080p-Lauf hatte jedes Fenster seinen Abschnitt;
das zweite begann trotzdem eine neue Einstellung. ComfyUI bekam denselben Inhalt als einen Absatz.

## Testsystem

<!-- tabelle:system -->
| | |
|---|---|
| Grafikkarte | NVIDIA GeForce RTX 5060 Ti, 16311 MiB, 180.00 W |
| PCIe | PCIe 4.0 ×8 (Karte ×8, Mainboard mit B550: Gen 4) |
| Treiber | 621.47 (CUDA 13.5) |
| Prozessor | AMD Ryzen 7 5700X 8-Core Processor, 8 Kerne / 16 Threads |
| Arbeitsspeicher | 64 GB DDR4-3600, Auslagerungsdatei 4 GB |
| Modelllaufwerk | Sandisk Optimus GX Pro 850X 2TB (NVMe, PCIe 4.0) |
| Betriebssystem | Microsoft Windows 11 Pro (Build 26200) |
<!-- /tabelle:system -->

## Software und Dateien beider Seiten

<!-- tabelle:software -->
| | tela | ComfyUI |
|---|---|---|
| NVAI-open | 1.9.13 | 1.9.13 |
| Rechenweg | tela 0.5.25 (cu134, abi v5) | ComfyUI 0.46.0 |
| PyTorch / CUDA | – (C++/CUDA, eigene Kernel) | 2.14.1+cu130 / CUDA 13.0 |
| Weitere | – | comfy-kitchen 0.2.41, triton-windows 3.8.0.post29 |
| DiT | minimax-h3-fl2va-nvfp4 (sfumato-ai, 12,8 GB) oder minimax_h3_fl2va_pruned_int8_convrot (Comfy-Org, 21,0 GB) | minimax_h3_fl2va_pruned_int8_convrot (Comfy-Org, 21,0 GB) |
| Text-Encoder | qwen3vl_32b_minimax_h3_nvfp4_awq (15,7 GB) | qwen3vl_32b_minimax_h3_nvfp4_awq (15,7 GB) |
| Video-VAE | minimax_h3_video_vae_int8_convrot (2,8 GB) | minimax_h3_video_vae_int8_convrot (2,8 GB) |
| Audio-VAE | minimax_h3_audio_vae_fp32 (0,6 GB) | minimax_h3_audio_vae_fp32 (0,6 GB) |
| Beschleuniger (Vorwahl) | Spark (sparse attention) + LiteCa (Schritt-Cache) | sol-attn (sparse attention) + INT8-Attention (comfy-kitchen) |
| Turbo-LoRA | – | minimax_h3_fl2v_turbo_8step_v1.1_768p_comfyui_bf16 (lightx2v, 2,0 GB, Stärke 1,0) |
| Schritte, Sampler, Shift, CFG | 20 je Fenster, res_multistep, 12/3, 1,0 | 8 (Turbo), euler/simple, 6/3, 1,0 |
| Rechnet | am Stück bis 13,7 s (768p) bzw. 7,3 s (1080p), darüber in Fenstern | am Stück |
<!-- /tabelle:software -->

Vor jedem Lauf wurde der Grafikspeicher geleert (`POST /api/backend/free`) und mit einem GPU-Monitor, der jeden Prozess zeigt, je Prozess geprüft, dass
nichts anderes rechnet (zugelassen: Desktop und Browser unter 10 % Last).

## Zeiten

<!-- tabelle:zeiten -->
| Länge (Bilder), Auflösung | Rechenweg | DiT | Beschleuniger | Ergebnis | Auftrag gesamt | davon Rechenweg | DiT | Text-Encoder | Dekodieren | s je Videosekunde |
|---|---|---|---|---|---|---|---|---|---|---|
| 10,1 s (243), 1920 × 1088 | ComfyUI | INT8 + Turbo-LoRA | sol-attn + INT8-Attention + Turbo v1.1, 8 Schritte | fertig | 36:37 min | 36:21 min | – | – s | – s | 215,9 |
| 10,1 s (243), 1920 × 1088 | tela | NVFP4 | Spark + LiteCa | fertig | 36:14 min | 35:21 min | 34:18 min | 6,7 s | 49,9 s | 210,0 |
| 10,1 s (243), 1344 × 768 | tela | NVFP4 | Spark + LiteCa | fertig | 11:16 min | 10:35 min | 9:57 min | 4,4 s | 26,8 s | 62,9 |
| 15,1 s (362), 1344 × 768, Kontrolle: ein Prompt für alle Fenster | tela | NVFP4 | Spark + LiteCa | fertig | 25:18 min | 24:18 min | 23:25 min | 4,6 s | 42,1 s | 96,6 |
<!-- /tabelle:zeiten -->

„Auftrag gesamt“ ist die Zeit des NVAI-Auftrags vom Start bis zum fertigen MP4 samt verlustfreier Kopie. „Davon
Rechenweg“ meldet tela selbst (DiT, Text-Encoder, Dekodieren, Rest) bzw. ComfyUI („Prompt executed in“). Die Läufe
unterscheiden sich in mehr als dem Rechenweg (Schritte, Turbo-LoRA, Fenster); die Tabelle oben „Software und Dateien“
nennt alles, was verglichen wurde.

## Speicher, PCIe und Platte

<!-- tabelle:hardware -->
| Lauf | VRAM Spitze | „shared“ Mittel / Spitze | PCIe zur GPU gesamt | PCIe zur GPU Mittel / Spitze | PCIe-Verbindung unter Last | Arbeitsspeicher Spitze | Commit Spitze | Prozess privat Spitze | Plattenlesen | Leistung Mittel | gestreamte Blöcke |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 10 s · ComfyUI Turbo, 1080p | 15,55 GB | 21,69 GB / 24,69 GB | 7050 GB | 3,43 / 24,19 GB/s | Gen 4 ×8 | 43,5 GB | 57,4 GB | 44,4 GB | 36,3 GB | 129 W | – |
| 10 s · tela, 1080p | 14,75 GB | 4,89 GB / 5,40 GB | 442 GB | 0,21 / 21,34 GB/s | Gen 4 ×8 | 23,3 GB | 33,9 GB | 23,1 GB | 28,3 GB | 163 W | 20/50 |
| 10 s · tela, 768p | 15,47 GB | 13,38 GB / 15,28 GB | 351 GB | 0,55 / 22,24 GB/s | Gen 4 ×8 | 30,3 GB | 46,7 GB | 32,2 GB | 20,7 GB | 157 W | 40/50 |
| 15 s · tela, 768p (Kontrolle) (ab 365 s) | 15,44 GB | 2,33 GB / 2,60 GB | 212 GB | 0,20 / 20,72 GB/s | Gen 4 ×8 | 16,5 GB | 33,0 GB | 19,2 GB | 0,0 GB | 166 W | 9/50 |
<!-- /tabelle:hardware -->

- **PCIe zur GPU** (`nvidia-smi dmon -s t`, Spalte `rxpci`): Daten vom Arbeitsspeicher zur Karte. NVML misst je Probe
  ein Fenster von 20 ms; die Summe ist aus Proben im Sekundenabstand hochgerechnet, also eine Schätzung. Einzelne
  Spitzen über der Grenze von PCIe 4.0 ×8 (knapp 16 GB/s) zeigen, dass Spitzenwerte nicht verlässlich sind.
- **„shared“** (GPU-Monitor): geteilter Grafikspeicher im Arbeitsspeicher. tela lagert dorthin gezielt Gewichte aus
  (gestreamte Blöcke); ein Überlauf zeigt sich dagegen an 100 % Last bei rund 40 W.
- **Commit** (`GetPerformanceInfo`): zugesagter Speicher aller Prozesse, Grenze ist Arbeitsspeicher plus
  Auslagerungsdatei. **Prozess privat:** privater Speicher des rechnenden Prozesses (tela bzw. ComfyUI).
- **Plattenlesen** (psutil): vom rechnenden Prozess gelesene Bytes, auch aus dem Dateicache von Windows.

## So wurde gemessen

Ein Skript startet jeden Lauf über die REST-Schnittstelle der Installation (`POST /api/generate/video`) und schreibt
dabei mit: ein GPU-Monitor (jede Sekunde VRAM, „shared“, Last und Leistung je Prozess), `nvidia-smi dmon -s pucmt`
(Leistung, Takt, Speicher, PCIe rx/tx je Sekunde), psutil (Arbeitsspeicher, privater Speicher und Plattenverkehr je
Prozess) und den Commit des Systems. Die Zeiten der Schritte stehen im Protokoll von tela (`<Daten>\tela.log`) bzw. von
ComfyUI (`<Daten>\comfyui.log`). Sprünge findet ein Vergleich der mittleren Bildänderung von Bild zu Bild mit ihrem
gleitenden Median; Gesichter misst YuNet wie der Prüfschritt des Studios.

## Nicht gemessen

- 15, 20 und 30 s mit Abschnitten je Fenster; der tela-Modus `--window-blend warmup` (laut tela kleinere Sprünge an den
  Grenzen; NVAI-open setzt ihn nicht).
- ComfyUI ohne Turbo-LoRA (20 Schritte) in 1080p, ein Lauf ohne Beschleuniger auf beiden Seiten, tela mit INT8 statt
  NVFP4.
- ComfyUI ab 0.48 mit Spark-Attention und andere Schritt-Caches (Spectrum, EasyCache).
- Andere Karten (RTX 30/40, mehr als 16 GB), der Ref2VA-Weg (Referenzbilder) und tela 0.5.26.

<details>
<summary>Prompts der Läufe</summary>

<!-- prompts -->
**10 s · tela, 768p: zwei Abschnitte**

```text
Realistic live-action footage, one continuous handheld shot, a sunny afternoon in a European old town. On a busy old-town square with cafés and market stalls around a stone fountain, a woman in her forties with shoulder-length blond hair and a navy blue coat sits at a café table talking on her phone, her brown leather handbag on the chair beside her. A lean young man in his twenties with short dark hair, a grey hooded sweatshirt, black jeans and white sneakers walks past, snatches the handbag in one quick move and sprints off across the square, and she jumps up and shouts "Stop! My bag!" The camera starts close on the café table and whips around to follow the thief as he runs off. We hear café chatter, her shout and fast footsteps on the cobblestones. Everything moves in real time, at natural speed.
||
Realistic live-action footage, one continuous handheld shot, a sunny afternoon in a European old town. On the busy old-town square, a police officer in a dark blue uniform with a cap and a yellow high-visibility vest standing by the stone fountain blows his whistle and runs after a lean young man in his twenties with short dark hair, a grey hooded sweatshirt, black jeans and white sneakers, who sprints away with a brown leather handbag under his arm, weaving between café tables and passers-by. The camera picks up the officer and tracks alongside him at running speed. We hear the whistle, running footsteps and the officer shouting "Police! Stop!" Everything moves in real time, at natural speed.
```

**10 s · tela, 1080p: zwei Abschnitte, Kamera näher**

```text
Realistic live-action footage, one continuous handheld shot, a sunny afternoon in a European old town. On a busy old-town square with cafés and market stalls around a stone fountain, a woman in her forties with shoulder-length blond hair and a navy blue coat sits at a café table talking on her phone, her brown leather handbag on the chair beside her. A lean young man in his twenties with short dark hair, a grey hooded sweatshirt, black jeans and white sneakers walks past, snatches the handbag in one quick move and sprints off across the square, and she jumps up and shouts "Stop! My bag!" The camera starts on the woman at the café table, close enough to see her face, and whips around to follow the thief from a few steps behind as he runs off. We hear café chatter, her shout and fast footsteps on the cobblestones. Medium-wide framing, a little closer than a wide shot: the people are seen from the knees up and fill much of the frame, with less of the open square around them. Everything moves in real time, at natural speed.
||
Realistic live-action footage, one continuous handheld shot, a sunny afternoon in a European old town. On the busy old-town square, a police officer in a dark blue uniform with a cap and a yellow high-visibility vest standing by the stone fountain blows his whistle and runs after a lean young man in his twenties with short dark hair, a grey hooded sweatshirt, black jeans and white sneakers, who sprints away with a brown leather handbag under his arm, weaving between café tables and passers-by. The camera picks up the officer and tracks alongside him at running speed, a few steps away, his face and upper body clearly in view. We hear the whistle, running footsteps and the officer shouting "Police! Stop!" Medium-wide framing, a little closer than a wide shot: the people are seen from the knees up and fill much of the frame, with less of the open square around them. Everything moves in real time, at natural speed.
```

**10 s · ComfyUI, 1080p: ein Absatz**

```text
Realistic live-action footage, one continuous handheld shot, a sunny afternoon in a European old town. On a busy old-town square with cafés and market stalls around a stone fountain, a woman in her forties with shoulder-length blond hair and a navy blue coat sits at a café table talking on her phone, her brown leather handbag on the chair beside her. A lean young man in his twenties with short dark hair, a grey hooded sweatshirt, black jeans and white sneakers walks past, snatches the handbag in one quick move and sprints off across the square, and she jumps up and shouts "Stop! My bag!" A police officer in a dark blue uniform with a cap and a yellow high-visibility vest standing by the stone fountain blows his whistle and runs after the thief, weaving between café tables and passers-by. The camera starts on the woman at the café table, close enough to see her face, whips around to follow the thief from a few steps behind as he runs off, then picks up the officer and tracks alongside him at running speed, a few steps away, his face and upper body clearly in view. We hear café chatter, her shout, the whistle, running footsteps and the officer shouting "Police! Stop!" Medium-wide framing, a little closer than a wide shot: the people are seen from the knees up and fill much of the frame, with less of the open square around them. Everything moves in real time, at natural speed.
```

**15 s · Kontrolllauf, 768p: ein Prompt**

```text
Realistic live-action footage. The same sunny old-town square in a European city. A police officer in a dark blue uniform with a cap and a yellow high-visibility vest stands near a stone fountain and hears a shout. He sees a lean young man in his twenties with short dark hair, a grey hooded sweatshirt, black jeans and white sneakers running across the square with a brown leather handbag under his arm, blows his whistle and runs after him at full speed. A police car with flashing blue lights turns into the square behind them and follows. Pigeons fly up as the two men run past. The camera tracks the chase from the side at running speed. We hear the whistle, the police siren getting louder, running footsteps and the officer calling "Police! Stop!" Everything moves in real time, at natural speed.
```
<!-- /prompts -->

</details>
