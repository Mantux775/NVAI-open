# MiniMax H3: lange Clips auf 16 GB, tela gegen ComfyUI

Wie kommt man mit MiniMax H3 auf einer Grafikkarte mit 16 GB am schnellsten zu 1080p, wie lang kann ein einzelner Clip
werden, und ist es egal, ob tela oder ComfyUI rechnet? Gemessen mit NVAI-open auf einer RTX 5060 Ti.

> **Lizenz:** MiniMax H3 darf in der EU, in Großbritannien, Südkorea und den USA nur mit einer eigenen Lizenz von
> MiniMax genutzt werden, auch privat und für die Ergebnisse. Einzelheiten in [MODELLE.md](MODELLE.md).

## Kurz gesagt

- **Empfohlen: zwei Durchgänge in ComfyUI 0.50.** Der erste rechnet die Einstellung in 1280 × 704, der zweite zeichnet sie
  mit NVIDIAs Refiner in 1920 × 1056 nach. 5,2 s dauern **6:26 min** (tela 6:35 min); ein nativer Durchgang in 1920 × 1088
  braucht im besten Fall 11:12 min und gab kein besseres Gesicht. In NVAI-open heißt das
  [Bestes Bild](MINIMAX_QUALITAET.md#bestes-bild-startbild-und-zwei-durchgänge); es braucht ein Startbild.
- **10 s am Stück:** Auf demselben Weg dauern 10,1 s **13:39 min**, ohne Schnitt und ohne Sprung. Vorher brauchte ein Clip von
  10 s in 1080p 36 min, und mit tela sprang mittendrin das Bild.
- **ComfyUI 0.50 ist für MiniMax H3 klar besser als 0.46**, denn es kann Spark und einen Schritt-Cache nutzen: 11:22 statt
  20:07 min für einen nativen Durchgang. Bei Bildern ändert es nichts ([Vergleich](#comfyui-050-gegen-046)).
- **In NVAI-open:** Bis Version 1.12.4 installiert es ComfyUI 0.46 und rechnet MiniMax H3 mit tela; spätere Versionen nehmen
  ComfyUI 0.50.
- **1280 × 704 ist die richtige erste Größe.** Ein erster Durchgang in 1344 × 768 dauerte 16 % länger, und von der feinen
  Zeichnung des Startbilds blieb weniger.
- **Der längste Clip am Stück** ist mit tela 13,7 s in 1344 × 768 und 7,3 s in 1920 × 1088. Darüber teilt tela ihn in
  Fenster, und an deren Grenzen kann das Bild springen. ComfyUI kennt keine Fenster; in 1920 × 1056 ist es bis 10,1 s gemessen.
- **MiniMax H3 eignet sich auf 16 GB für ruhige Nahaufnahmen.** In einer schnellen Verfolgung mit Totalen blieben die
  Gesichter klein und weich, meist 11 bis 80 px breit. Saubere Augen brauchen rund 200 px.

## Welcher Weg zu 1080p

| Weg | Länge | Zeit | je Sekunde Film |
|---|---|---|---|
| **Zwei Durchgänge, 1280 × 704, dann 1920 × 1056** (Bestes Bild), ComfyUI 0.50 INT8, Spark + Forecast Cache | 5,2 s | **6:26 min** | **75 s** |
| **Dasselbe, 10,1 s am Stück** | 10,1 s | **13:39 min** | **81 s** |
| Dieselben zwei Durchgänge mit tela INT8 | 5,2 s | 6:35 min | 76 s |
| Ein Durchgang in 1920 × 1088, tela NVFP4 | 5,2 s | 11:12 min | 130 s |
| Ein Durchgang in 1920 × 1088, ComfyUI 0.50 INT8, Spark + Forecast Cache | 5,2 s | 11:22 min | 132 s |
| Ein Durchgang in 1920 × 1088, tela INT8 | 5,2 s | 12:32 min | 146 s |
| Ein Durchgang in 1920 × 1088, ComfyUI 0.46 INT8 | 5,2 s | 20:07 min | 234 s |
| Zwei Fenster in 1920 × 1088, tela NVFP4 | 10,1 s | 36:14 min | 215 s |
| Ein Durchgang in 1920 × 1088, ComfyUI 0.46 INT8, Turbo-LoRA mit 8 Schritten | 10,1 s | 36:37 min | 217 s |

Reicht 768p, dauert ein Durchgang in 1344 × 768 mit tela NVFP4 4:26 min für 5,2 s, 11:16 min für 10,1 s und 25:18 min für
15,1 s (vier Fenster). Alle Zeiten sind ganze Aufträge, vom Start bis zur fertigen Datei, bei ComfyUI 0.50 ohne den Start von
ComfyUI selbst. Die zwei Durchgänge und die Läufe mit ComfyUI 0.50 begannen mit einem Startbild, die anderen nativen Läufe
mit Text.

- **Warum zwei Durchgänge schneller sind:** Alle 20 Schritte laufen in der kleinen Größe, für die große bleiben nur zwei.
- **Warum 1280 × 704 und nicht 1344 × 768 für den ersten Durchgang:** In zwei Szenen dauerte es mit 1344 × 768 7:25 statt
  6:22 min, und von der feinsten Zeichnung des Startbilds blieben 29 statt 54 % und 23 statt 34 %. Starre Teile lagen um bis
  zu 4 px daneben statt um 0,4 px. Ein Grund: Von 1280 × 704 aus ist die Vergrößerung genau 1,5-fach, von 1344 × 768 auf
  1920 × 1088 ist sie ungleich.
- **In einem echten Film** mit 39 solchen Clips dauerte einer 6:24 min (Median, zwischen 6:12 und 6:38 min).
- **Erst aussuchen, dann fertig rechnen:** Als [Entwurf](MINIMAX_QUALITAET.md#bestes-bild-startbild-und-zwei-durchgänge)
  läuft nur der erste Durchgang, in ComfyUI 0.50 samt Vorschau und Start von ComfyUI 4:32 min. Den zweiten, 3:17 min, bekommen
  nur die Takes, die bleiben. Heraus kommt genau der Clip, den es auch am Stück gibt: Alle 16 verglichenen Bilder waren
  gleich. Mit tela sind es rund 5:00 und 2:40 min.
- **Nötig sind** ein Startbild, eine RTX 30, 40 oder 50, ab 40 GB Arbeitsspeicher und zwei Zusatzdateien von zusammen
  4,5 GB.
- **Für eine einzelne Einstellung ohne Schnitt über 5 s:** „Bestes Bild“ bis 10,1 s in ComfyUI 0.50. Belegt waren dabei 44 GB
  Arbeitsspeicher (55 GB samt Auslagerungsdatei) und 15,5 GB Grafikspeicher. Eine längere Szene besser in mehrere
  Einstellungen schneiden.

## tela und ComfyUI mit denselben Techniken

Zwei Techniken sparen die meiste Zeit, und inzwischen haben beide Programme sie. **Spark** rechnet nur den wichtigsten Teil
der Attention, hier 20 %. Ein **Schritt-Cache** sagt einen Teil der Schritte voraus, statt sie zu rechnen.

| 5,2 s in 1344 × 768, gleiches Startbild und gleicher Prompt, 20 Schritte | Zeit | gerechnete Schritte |
|---|---|---|
| ComfyUI 0.46.0 INT8, sol-attn + INT8-Attention (installiert NVAI-open bis 1.12.4) | 8:52 min | 20 von 20 |
| ComfyUI 0.50.0 INT8, Spark + INT8-Attention | 7:05 min | 20 von 20 |
| **ComfyUI 0.50.0 INT8, Spark + INT8-Attention + Forecast Cache** | **4:19 min** | 11 von 20 |
| tela 0.5.25 INT8, ohne Beschleuniger | 10:07 min | 20 von 20 |
| **tela 0.5.25 INT8, Spark + LiteCa** | **5:06 min** | 12 von 20 |
| tela 0.5.25 NVFP4, Spark + LiteCa | 4:26 min | 12 von 20 |

- **Woher die 47 s zwischen den beiden fetten Zeilen kommen:** tela rechnet die ersten vier Schritte ohne Spark, 30 statt
  19 s je Schritt. Der Knoten in ComfyUI nutzt es ab dem ersten Schritt.
- **Bild:** in dieser Szene gleichwertig, eine Frau kommt aus der Ferne auf die Kamera zu. Ihr kleines Gesicht bleibt in
  beiden sauber, eine Schraffur gibt es nicht. Der Cache änderte ComfyUIs Clip kaum (33 dB PSNR gegen den Lauf ohne ihn).
- **In 1920 × 1088** brauchte ComfyUI 0.50 mit denselben Einstellungen 11:22 min für 5,2 s, in einer anderen Szene, einer
  ruhigen Nahaufnahme. Der Cache sagte 8 der 20 Schritte voraus, ein gerechneter dauerte rund 50 s. Belegt waren 15,3 GB
  Grafikspeicher und 34 GB Arbeitsspeicher, ausgelagert wurde nichts, und das Gesicht blieb in jedem geprüften Bild sauber.
- **Die zwei Durchgänge in ComfyUI 0.50:** 6:26 min für 5,2 s, davon 2:55 min für die 20 Schritte des ersten
  Durchgangs. Dazwischen vergrößert der Latent-Hochskalierer auf das 1,5-Fache; der zweite Durchgang rechnet mit der
  Refiner-LoRA (Stärke 0,8) zwei Euler-Schritte ab Rauschstärke 0,6 und 0,4. Belegt waren 37 GB Arbeitsspeicher. Bei 10,1 s
  dauerte der erste Durchgang rund 6 min und jeder der zwei Schritte des zweiten 2:22 min. Der Clip hat kein schwarzes Bild und
  keinen Sprung, und die Lippen passen bis zum Schluss.
- **Einstellungen in ComfyUI 0.50:** „Model Attention Backend“ auf comfy kitchen attention, danach „Model Sparse Attention“
  auf spark-attn mit keep_percent 20 von Anfang bis Ende, danach „Forecast Cache“ mit seinen Vorgaben (0.2, 0.15 bis 0.9,
  max_skip 2). Sampler res_multistep, Shift 12/3, CFG 1.
- **Wie sicher ist das?** Eine Szene und ein Lauf je Zeile. Die Zeiten enthalten das Laden des Modells, aber nicht den Start
  von ComfyUI selbst.
- **Was NVAI-open nach 1.12.4 von selbst nimmt:** ComfyUI auf einer RTX 50 mit mindestens 40 GB Arbeitsspeicher.
  Auf einer RTX 30 oder 40 und mit weniger Speicher bleibt es bei tela, das in den 10-s-Läufen unten mit 23 statt 44 GB
  auskam. Ein weiterer Grund ist eine Meldung über [schwarze Bilder mit INT8-Modellen](https://github.com/Comfy-Org/ComfyUI/issues/18121)
  in ComfyUI auf einer RTX 4070 Ti SUPER, die auch mit 0.50 noch offen ist. Auf der RTX 5060 Ti war in 21 Clips und
  11 Einzelbildern keines schwarz. Den Rechenweg kannst du unter Modelle → Deine Hardware selbst wählen.

### ComfyUI 0.50 gegen 0.46

| | ComfyUI 0.46 | ComfyUI 0.50 |
|---|---|---|
| MiniMax H3, 5,2 s nativ in 1920 × 1088, INT8 | 20:07 min | **11:22 min** |
| MiniMax H3, 5,2 s in zwei Durchgängen in 1920 × 1056 | nicht eingebaut (tela 6:35 min) | **6:26 min** |
| MiniMax H3, 10,1 s am Stück in 1080p | 36:37 min, Turbo-LoRA mit 8 Schritten | **13:39 min**, zwei Durchgänge, alle Schritte |
| Krea 2, Qwen-Image-2512, FLUX 3, MOSS-Image | | gleiche Zeit, gleiche Bilder |
| LTX-2.5, 5 s in 1920 × 1088 aus einem Startbild | | ohne Spark gleiche Zeit und gleiche Bilder (3:26 min in Standardqualität, 4:09 min mit mehr Detail); mit Spark 3:12 und **3:37 min**, das Bild in der einen gemessenen Szene gleichwertig. Der Forecast Cache bringt bei den wenigen Schritten nichts |
| Schwarze Bilder mit INT8-Modellen (Meldung oben) | offen | weiter offen, hier nie gesehen |

Beide auf der RTX 5060 Ti mit PyTorch 2.14.1 + cu130. Alles andere, was NVAI-open in ComfyUI rechnet, lief mit 0.50 ohne
Fehler, in 22 kurzen Tests und vier weiteren mit MiniMax H3.

**Radeon mit ROCm:** nicht gemessen. Der Forecast Cache ist reines PyTorch, sollte also auch dort Schritte sparen, und
NVAI-open nach 1.12.4 schaltet ihn ein. Für Spark bringt ComfyUI 0.50 Kernel ab RDNA 3 mit (RX 7000 und RX 9000); NVAI-open bietet Spark
und „Bestes Bild“ bisher nur auf NVIDIA an.

## Clips, die nicht am Stück passen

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

Bei 5,9 s, wo das zweite Fenster beginnt, sprang das Bild im 15-s-Lauf in 768p und im 10-s-Lauf in 1080p; dort trägt der Dieb
danach andere Kleidung. ComfyUI rechnet 10 s in 1080p am Stück und ohne Sprung. Dafür belegt es bis 44 GB Arbeitsspeicher
(Commit 57 GB) und schob in diesem nativen Lauf geschätzt rund 7 TB über PCIe; mit 32 GB Arbeitsspeicher ist das nicht
machbar.

## Die Messreihe mit der Verfolgung

Die Fenster, die 10-s- und die 15-s-Läufe stammen aus einer Verfolgung, die als durchgehende Einstellung ohne Schnitt geplant
war. Nach 10 s in 1080p endete die Reihe: Für schnelle Szenen mit vielen kleinen Figuren reicht das Bild auf 16 GB nicht.

<details>
<summary>Szene, Rechner, Software, Zeiten, Speicher und Vorgehen</summary>

### Die Szene

- Ein Taschendieb schnappt eine Handtasche von einem Cafétisch, ein Polizist zu Fuß verfolgt ihn. Text zu Video ohne
  Startbild, damit nur das Videomodell rechnet. Seed 42, 24 fps, Ton erzeugt.
- **10 s (243 Bilder)** in drei Fassungen: tela in 1344 × 768 (am Stück), tela in 1920 × 1088 (2 Fenster) und ComfyUI
  in 1920 × 1088 (am Stück). Für 1080p steht die Kamera etwas näher, die Figuren von den Knien aufwärts.
- **Kontrolllauf 15 s (362 Bilder)** in 1344 × 768 mit einem Prompt für den ganzen Clip.
- MiniMax H3 ist auf 5 bis 15 s trainiert (124 bis 362 Bilder). Die Prompts stehen unten zum Aufklappen.

### Testsystem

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

### Software und Dateien beider Seiten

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

### Zeiten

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

### Speicher, PCIe und Platte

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

### So wurde gemessen

Ein Skript startet jeden Lauf über die REST-Schnittstelle der Installation (`POST /api/generate/video`) und schreibt
dabei mit: ein GPU-Monitor (jede Sekunde VRAM, „shared“, Last und Leistung je Prozess), `nvidia-smi dmon -s pucmt`
(Leistung, Takt, Speicher, PCIe rx/tx je Sekunde), psutil (Arbeitsspeicher, privater Speicher und Plattenverkehr je
Prozess) und den Commit des Systems. Die Zeiten der Schritte stehen im Protokoll von tela (`<Daten>\tela.log`) bzw. von
ComfyUI (`<Daten>\comfyui.log`). Sprünge findet ein Vergleich der mittleren Bildänderung von Bild zu Bild mit ihrem
gleitenden Median; Gesichter misst YuNet wie der Prüfschritt des Studios.

</details>

## Nicht gemessen

- „Bestes Bild“ mit Clips über 10,1 s, und 10,1 s in einer lebhaften Szene (gemessen ist eine ruhige Nahaufnahme).
- ComfyUI ganz ohne Beschleuniger.
- 15, 20 und 30 s mit Abschnitten je Fenster, dazu telas `--window-blend warmup` (laut tela kleinere Sprünge an den Grenzen;
  NVAI-open setzt es nicht).
- Andere Karten (RTX 30/40, mehr als 16 GB) und die Fassung mit Referenzbildern (Ref2VA).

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
