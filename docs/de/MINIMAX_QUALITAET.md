# MiniMax H3: Bildqualität auf 16 GB

Welche Einstellungen geben mit MiniMax H3 auf einer Grafikkarte mit 16 GB die schärfsten Bilder und sauberen
Gesichter, und was kosten sie an Zeit? Gemessen mit NVAI-open auf einer RTX 5060 Ti, über tela und über ComfyUI, mit
kurzen Clips von 2,3 s, damit viele Varianten in kurzer Zeit laufen. Jede Stufe ändert eine Einstellung nach der
anderen, alles andere bleibt gleich. Die langen Clips stehen in [MINIMAX_LANGE_CLIPS.md](MINIMAX_LANGE_CLIPS.md).

> **Lizenz:** MiniMax H3 darf in der EU, in Großbritannien, Südkorea und den USA nur mit einer eigenen Lizenz von
> MiniMax genutzt werden, auch privat und für die Ergebnisse. Einzelheiten in [MODELLE.md](MODELLE.md). Alle Bilder auf
> dieser Seite: Quelle MiniMax H3.

Für Agenten steht unten eine Übersicht „Was ist gut wofür“; über MCP liefert sie `guide("minimax")`.

## Bestes Bild: Startbild und zwei Durchgänge

Die klarsten Gesichter und Strukturen kamen aus einem **scharfen Startbild** zusammen mit **zwei Durchgängen** in tela
0.5.26. Ohne Startbild muss das Modell das Gesicht erfinden, und keine der übrigen Einstellungen auf dieser Seite
veränderte das Bild sichtbar.

| 5,2 s (124 Bilder) auf der RTX 5060 Ti | Weg | Zeit |
|---|---|---|
| **MiniMax H3, Startbild, zwei Durchgänge** | Durchgang 1 in 1280 × 704 aus dem Startbild, 20 Schritte; Latent-Upscaler ×1,5; Durchgang 2 in 1920 × 1056 mit der Turbo-LoRA, 4 Schritte, Denoise 0,3 | **6:24 min** (zwei tela-Aufrufe: 4:02 und 2:05) |
| LTX-2.5 DFR 1080p, dasselbe Startbild | Vorwahl von NVAI-open | 6:45 min |
| MiniMax H3 in 1920 × 1088 in einem Durchgang, ohne Startbild | tela INT8, 20 Schritte | 12:32 min |

- **Startbild:** ein Standbild mit großem Gesicht (Krea 2 Turbo in 1920 × 1088, rund 40 s). Der Prompt im Format von
  MiniMax beginnt mit der festen Zeile für ein Startbild: `For the target video, at 0.00 seconds into the target video,
  <Picture 1> (from [Shot 1]) is fully referenced.`
- **Länge:** 5,2 s (124 Bilder) oder mehr. MiniMax H3 ist auf 124 bis 362 Bilder trainiert; die 2,3-s-Clips weiter
  unten sind kürzer.
- **Ohne Startbild kein sichtbarer Gewinn** durch zwei Durchgänge allein, mehr Schritte im zweiten Durchgang, ein
  feinabgestimmtes Modell (Singularity v1.3: härteres Licht), die Turbo-LoRA (nur schneller) oder einen
  selbstkorrigierenden Sampler (weicher, blasser).
- **Spitzenlast:** 14,2 GB Grafikspeicher, 30 GB Arbeitsspeicher, 421 GB über PCIe.
- **Noch nicht in NVAI-open,** das tela 0.5.25 mitbringt: Mehrere Schritte im zweiten Durchgang und die Übergabe als
  Latent-Datei brauchen tela 0.5.26 auf der Kommandozeile. Dateien: der Latent-Upscaler
  `minimax_h3_latent_upscaler_3d_conv_v1_bf16` (LBH-123-AI, Apache-2.0) in `latent_upscale_models/`, die Turbo-LoRA
  `minimax_h3_fl2v_turbo_8step_v1.1_768p_comfyui_bf16` (lightx2v, im Katalog von NVAI-open) in `loras/`.

```bash
# Durchgang 1: Startbild, 1280 × 704, 20 Schritte, Latents ×1,5 gehoben, ohne Dekodieren gespeichert
tela render --checkpoint minimax_h3_fl2va_pruned_int8_convrot.safetensors --quant dit=int8 --cfg 1.0 --shift 12/3 \
  --spark on --step-cache liteca --sampler res_multistep --steps 20 --seed 42 --prompt @prompt.txt \
  --first-frame start.png --size 1280x704 --frames 124 --audio generate \
  --latent-upscaler minimax_h3_latent_upscaler_3d_conv_v1_bf16.safetensors:size=1920x1056 --decode=off -o pass1.safetensors
# Durchgang 2: 1920 × 1056, Turbo-LoRA, 4 Schritte, Denoise 0,3
tela render --checkpoint minimax_h3_fl2va_pruned_int8_convrot.safetensors --quant dit=int8 --cfg 1.0 --shift 12/3 \
  --spark on --sampler res_multistep --steps 4 --seed 42 --prompt @prompt.txt \
  --lora minimax_h3_fl2v_turbo_8step_v1.1_768p_comfyui_bf16.safetensors:1.0:fold \
  --first-frame start.png --canvas pass1.safetensors --denoise 0.3 --audio generate -o clip.mp4
```

## Kurz gesagt

<!-- kurz -->
- **Das Prompt-Format von MiniMax hilft, ohne Mehrzeit.** Derselbe Inhalt in drei Feldern, Sprecher als `(S1)`,
  Gesprochenes in `<d>[English] …</d>`, statt als Fließtext: Schärfe im Gesicht in 768p 46 → 60
  (S0 → S1), in 1080p 43 → 49 (T0 → T1), das Bild wird kontrastreicher; die Rechenzeit bleibt gleich.
  **Seit 1.9.14 wandelt NVAI-open einen Fließtext selbst um** (Schalter `minimax_format`, Vorgabe an): S6 ist S0 nach
  der Umwandlung, Schärfe im Gesicht 58 statt 46, ebenfalls ohne Mehrzeit.
- **Ruhige Nahaufnahmen sind in 1080p mit jeder getesteten Fassung sauber:** Gesichter 220 bis 260 px breit, Haut,
  Falten und Augen bei 100 % mit Zeichnung. Unförmige und weiche Gesichter früherer Clips kamen von kleinen Gesichtern
  und schneller Bewegung ([lange Clips](MINIMAX_LANGE_CLIPS.md), A bei der schnellen Drehung).
- **Kein klarer Gewinn** (je eine Änderung): INT8 statt NVFP4 (+16 % Zeit in 768p,
  +22 % in 1080p; Schärfe im Gesicht uneinheitlich: in 768p 60 → 49, in 1080p 49 → 60), ohne Spark und LiteCa mit SwiGLU-Quant aus
  (+99 %), euler 32 Schritte mit Shift 6/3 (+209 %, Hintergrund
  weicher), CFG 4,5 (keine Wirkung, die Gewichte sind CFG-destilliert).
- **fp16-VAE:** Bei gleichen Latents (T2, T3) liegen INT8- und FP16-Decoder 44 dB PSNR auseinander, zu sehen ist kein
  Unterschied; Dekodieren 33 statt 12 s.
- **ComfyUI statt tela:** gleiche Datei, gleiches Bildniveau, 6:55 gegen 4:14 min (C1, T2).
- **Volles Modell (33 Mrd. Parameter) in ComfyUI:** 6:55 min gegen 6:55 min mit der beschnittenen Fassung (C2 gegen C1); Schärfe 30,8 gegen 28,2, Schärfe im Gesicht 52 gegen 54: fast dieselbe Szene, kein sichtbarer Gewinn. Es schiebt dreimal so viel über PCIe (979 statt 329 GB) und braucht rund 10 GB mehr Arbeitsspeicher. tela bringt das volle Modell beim Laden ohnehin auf die beschnittene Form (AdaLN auf Rang 8).
- **Empfehlung auf 16 GB:** tela mit Spark und LiteCa, res_multistep 20, Shift 12/3, CFG 1, Prompt im MiniMax-Format;
  NVFP4 auf RTX 50 (3:28 min für 2,3 s in 1080p), sonst INT8 (4:14 min). Gesichter groß
  halten (ab rund 200 px), schnelle Bewegung meiden.
<!-- /kurz -->

## Ergebnisse auf einen Blick

![Stufe 1: Rechenzeit und Schärfe, 2,3 s in 1344 × 768](../images/minimax-quality-stage1-de.png)

![Stufe 2: Rechenzeit und Schärfe, 2,3 s in 1920 × 1088](../images/minimax-quality-stage2-de.png)

„Schärfe Gesicht“ ist die Laplace-Varianz im Gesichtsausschnitt, auf 256 × 256 Pixel gebracht und damit über
Auflösungen hinweg vergleichbar. „Schärfe gesamt“ misst das ganze Bild in Originalgröße: Vergleichbar sind nur Clips
derselben Auflösung, und auch dort hängt der Wert am Bildinhalt (Verschiedene Einstellungen ergeben bei gleichem Seed
etwas andere Bilder, etwa einen unschärferen Hintergrund). Beide sind der Median über jedes sechste Bild. Kleine
Unterschiede sagen deshalb wenig; die Bildbögen unten zeigen, was zu sehen ist.

<!-- procontra -->
| Einstellung | Pro | Contra |
|---|---|---|
| **Prompt im MiniMax-Format** | Gesicht schärfer (768p +32 %, 1080p +14 %), kontrastreicher, keine Mehrzeit | von Hand drei Felder; NVAI-open wandelt seit 1.9.14 selbst um (S6: +26 %) |
| tela NVFP4 (sfumato-ai) | schnellste Fassung, 12,8 GB, gleich gute Gesichter | nur RTX 50 |
| tela INT8 (Comfy-Org) | laut tela volle Genauigkeit, auf RTX 30/40/50; in 1080p schärfere Gesichter (49 → 60) | +22 % Zeit in 1080p; in 768p umgekehrt (60 → 49) |
| ohne Spark und LiteCa | ungekürzt gerechnet | +99 % Zeit, kein sichtbarer Gewinn |
| euler 32, Shift 6/3 | Wert aus telas Tabelle | +209 % Zeit, Hintergrund weicher |
| CFG 4,5 | – | keine Wirkung (CFG-destilliert) |
| fp16-VAE | – | 5,2 GB, Dekodieren +21 s, kein Unterschied |
| volles Modell (33 Mrd., ComfyUI) | ungekürzte AdaLN-Schichten | 34 GB, dreifacher PCIe-Verkehr, +10 GB Arbeitsspeicher, kein sichtbarer Gewinn |
| 1080p nativ statt 768p | mehr Detail in Haut, Augen, Hintergrund | +127 % Zeit |
| latenter Upscaler 960 → 1080p (C) | schnell: 5:55 min für 5,2 s | rund 30 % weicher als nativ (A) |
| ComfyUI statt tela | rechnet lange Clips am Stück ohne Fenstersprung | langsamer: 6:55 gegen 4:14 min (C1, T2), 20:07 gegen 11:12 min (A, F) |
<!-- /procontra -->

## Bildbögen

Gesichtsausschnitte derselben Zeitpunkte (0,2 · 0,8 · 1,4 · 2,0 · 2,3 s), je Zeile ein Lauf. Ein verwaschenes Feld
heißt: Dort fand die Gesichtserkennung kein Gesicht (Kopf abgewandt) und schnitt etwas anderes aus.

**Stufe 1 (1344 × 768):**

![Gesichter Stufe 1](../images/minimax-quality-faces-stage1-de.jpg)

**Stufe 2 (1920 × 1088):**

![Gesichter Stufe 2](../images/minimax-quality-faces-stage2-de.jpg)

## Die Szene

- Eine Frau um die vierzig sitzt in einem Straßencafé auf einem sonnigen Altstadtplatz, telefoniert, sagt einen Satz
  und dreht den Kopf kurz zur Seite und zurück. Halbnah, ruhige Handkamera. Text zu Video ohne Startbild, Seed 42,
  56 Bilder (2,3 s) bei 24 fps, Ton erzeugt.
- **Stufe 1** in 1344 × 768, der Auflösung, für die die offenen Gewichte ausgelegt sind (kurze Seite 768).
  **Stufe 2** in 1920 × 1088 mit dem Besten aus Stufe 1.
- Zum Vergleich drei frühere Clips von 5,2 s in 1080p (A, C, F) mit einer Diebstahlszene, Prompt als Fließtext.

## Das Prompt-Format von MiniMax

MiniMax schreibt in der Modellkarte, die eigene Prompt-Aufbereitung (H3-Context-IR) sei für die Qualität
entscheidend, und empfiehlt, Prompts nach dem [Leitfaden](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/docs/VIDEO_PROMPT_WRITING_GUIDE_base_en.md)
zu schreiben. Für Text zu Video sind das drei Felder:

```text
integrated_multimodal_description: [Shot 1] Live-action, cinematic, a medium close-up frames ... The woman with a
calm, warm voice (S1) says into the phone: <d>[English] Yes, I'm already here.</d> She then turns her head ...

overall_soundscape: Soft café ambience with distant chatter and clinking cups ...

non_diegetic_music: N/A
```

- Bild, Handlung, Kamera und Sprache stehen der Zeit nach im ersten Feld, jede Einstellung als `[Shot n]`, ab der
  zweiten mit Schnittzeit (`At 00:03.500, the camera cuts to …`).
- Sprecher bekommen eine feste Kennung `(S1)`, Gesprochenes steht wörtlich in `<d>[English] …</d>`.
- Geräusche fasst `overall_soundscape` zusammen, Musik, die nur das Publikum hört, `non_diegetic_music` (`N/A` ohne).
- Mit Startbild oder Endbild kommt eine feste erste Zeile davor (siehe Leitfaden).

Beide Prompts der Messung stehen unten zum Aufklappen.

![Gesichter: Fließtext (S0), MiniMax-Format von Hand (S1), Fließtext von NVAI-open umgewandelt (S6)](../images/minimax-quality-format-faces-de.jpg)

<sub>Zeilen: S0 Fließtext, S1 das MiniMax-Format von Hand, S6 derselbe Fließtext, von NVAI-open umgewandelt. Quelle: MiniMax H3.</sub>

## Testsystem

<!-- tabelle:system -->
| | |
|---|---|
| Grafikkarte | NVIDIA GeForce RTX 5060 Ti, 16311 MiB, 180.00 W |
| PCIe | PCIe 4.0 ×8 |
| Treiber | 621.47 (CUDA 13.5) |
| Prozessor | AMD Ryzen 7 5700X 8-Core Processor, 8 Kerne / 16 Threads |
| Arbeitsspeicher | 64 GB DDR4-3600 |
| Modelllaufwerk | Sandisk Optimus GX Pro 850X 2TB (NVMe, PCIe 4.0) |
| Software | NVAI-open 1.9.13, tela 0.5.25, ComfyUI 0.46.0, PyTorch 2.14.1+cu130 |
| Text-Encoder | qwen3vl_32b_minimax_h3_nvfp4_awq (15,7 GB) |
<!-- /tabelle:system -->

Vor jedem Lauf wurde der Grafikspeicher geleert und mit einem GPU-Monitor, der jeden Prozess zeigt, je Prozess geprüft, dass nichts anderes rechnet
(zugelassen: Desktop und Browser unter 10 % Last).

## Zeiten

<!-- tabelle:zeiten -->
| Lauf | Länge (Bilder), Auflösung | Rechenweg | DiT | VAE-Decoder | Beschleuniger | Sampler | Prompt | gesamt | davon DiT | Dekodieren | s je Videosekunde |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A · ComfyUI, Vorwahl | 5,2 s (124), 1920 × 1088 | ComfyUI 0.46 | INT8, beschnitten | INT8 | sol-attn + INT8-Attention | res_multistep 20, Shift 12/3 | Fließtext | 20:07 min | – | – | 231 |
| C · tela, latenter Upscaler | 5,2 s (124), 960 × 544 → 1920 × 1088 | tela 0.5.25 | NVFP4 | INT8 | Spark | res_multistep 15 + 5, Shift 12/3 | Fließtext | 5:55 min | 5:05 min | 25,8 s | 67 |
| F · tela, Vorwahl | 5,2 s (124), 1920 × 1088 | tela 0.5.25 | NVFP4 | INT8 | Spark + LiteCa | res_multistep 20, Shift 12/3 | Fließtext | 11:12 min | 10:25 min | 25,3 s | 127 |
| S0 · Vorwahl, Fließtext | 2,3 s (56), 1344 × 768 | tela 0.5.25 | NVFP4 | INT8 | Spark + LiteCa | res_multistep 20, Shift 12/3 | Fließtext | 1:32 min | 1:11 min | 6,3 s | 37 |
| S1 · wie S0, MiniMax-Format | 2,3 s (56), 1344 × 768 | tela 0.5.25 | NVFP4 | INT8 | Spark + LiteCa | res_multistep 20, Shift 12/3 | MiniMax-Format | 1:32 min | 1:11 min | 6,1 s | 37 |
| S2 · + INT8 | 2,3 s (56), 1344 × 768 | tela 0.5.25 | INT8, beschnitten | INT8 | Spark + LiteCa | res_multistep 20, Shift 12/3 | MiniMax-Format | 1:46 min | 1:28 min | 6,1 s | 43 |
| S3 · + ohne Beschleuniger | 2,3 s (56), 1344 × 768 | tela 0.5.25 | INT8, beschnitten | INT8 | keine, SwiGLU-Quant aus | res_multistep 20, Shift 12/3 | MiniMax-Format | 3:02 min | 2:44 min | 6,1 s | 76 |
| S4 · + euler 32, Shift 6/3 | 2,3 s (56), 1344 × 768 | tela 0.5.25 | INT8, beschnitten | INT8 | keine, SwiGLU-Quant aus | euler 32, Shift 6/3 | MiniMax-Format | 4:42 min | 4:24 min | 6,3 s | 118 |
| S5 · + CFG 4,5 | 2,3 s (56), 1344 × 768 | tela 0.5.25 | INT8, beschnitten | INT8 | keine, SwiGLU-Quant aus | euler 32, Shift 6/3, CFG 4,5 | MiniMax-Format | 4:48 min | 4:25 min | 6,1 s | 121 |
| S6 · wie S0, automatisch umgewandelt | 2,3 s (56), 1344 × 768 | tela 0.5.25 | NVFP4 | INT8 | Spark + LiteCa | res_multistep 20, Shift 12/3 | Fließtext, von NVAI-open umgewandelt | 1:32 min | 1:10 min | 6,2 s | 37 |
| T0 · NVFP4, Fließtext | 2,3 s (56), 1920 × 1088 | tela 0.5.25 | NVFP4 | INT8 | Spark + LiteCa | res_multistep 20, Shift 12/3 | Fließtext | 3:34 min | 3:10 min | 11,5 s | 88 |
| T1 · NVFP4, VAE INT8 | 2,3 s (56), 1920 × 1088 | tela 0.5.25 | NVFP4 | INT8 | Spark + LiteCa | res_multistep 20, Shift 12/3 | MiniMax-Format | 3:28 min | 3:06 min | 11,1 s | 86 |
| T2 · INT8, VAE INT8 | 2,3 s (56), 1920 × 1088 | tela 0.5.25 | INT8, beschnitten | INT8 | Spark + LiteCa | res_multistep 20, Shift 12/3 | MiniMax-Format | 4:14 min | 3:45 min | 11,5 s | 105 |
| T3 · INT8, VAE FP16 | 2,3 s (56), 1920 × 1088 | tela 0.5.25 | INT8, beschnitten | FP16 | Spark + LiteCa | res_multistep 20, Shift 12/3 | MiniMax-Format | 4:33 min | 3:44 min | 33,0 s | 113 |
| T4 · NVFP4, VAE FP16 | 2,3 s (56), 1920 × 1088 | tela 0.5.25 | NVFP4 | FP16 | Spark + LiteCa | res_multistep 20, Shift 12/3 | MiniMax-Format | 3:58 min | 3:10 min | 32,5 s | 97 |
| C1 · ComfyUI, beschnitten | 2,3 s (56), 1920 × 1088 | ComfyUI 0.46 | INT8, beschnitten | INT8 | sol-attn + INT8-Attention | res_multistep 20, Shift 12/3 | MiniMax-Format | 6:55 min | – | – | 178 |
| C2 · ComfyUI, volles Modell | 2,3 s (56), 1920 × 1088 | ComfyUI 0.46 | INT8, voll (33 Mrd.) | INT8 | sol-attn + INT8-Attention | res_multistep 20, Shift 12/3 | MiniMax-Format | 6:55 min | – | – | 178 |
<!-- /tabelle:zeiten -->

„Gesamt“ ist die Zeit vom Start bis zum fertigen Video (bei A der ganze NVAI-Auftrag samt verlustfreier Kopie, bei
tela der Aufruf von `tela render`, bei C1 und C2 der Graph in ComfyUI). tela meldet DiT und Dekodieren selbst.

## Bildqualität gemessen

<!-- tabelle:qualitaet -->
| Lauf | Gesicht gefunden | Gesichtsbreite (Median) | Augenabstand (Median) | Schärfe Gesicht | Schärfe gesamt |
|---|---|---|---|---|---|
| A · ComfyUI, Vorwahl | 20/21 | 232 px | 90 px | 57,6 | 70,3 |
| C · tela, latenter Upscaler | 21/21 | 218 px | 70 px | 40,4 | 47,7 |
| F · tela, Vorwahl | 16/21 | 80 px | 37 px | 3,4 | 49,6 |
| S0 · Vorwahl, Fließtext | 7/10 | 200 px | 89 px | 45,6 | 32,9 |
| S1 · wie S0, MiniMax-Format | 9/10 | 210 px | 85 px | 60,0 | 78,8 |
| S2 · + INT8 | 7/10 | 214 px | 83 px | 49,2 | 61,3 |
| S3 · + ohne Beschleuniger | 8/10 | 208 px | 77 px | 39,1 | 57,8 |
| S4 · + euler 32, Shift 6/3 | 8/10 | 209 px | 77 px | 35,1 | 44,5 |
| S5 · + CFG 4,5 | 9/10 | 203 px | 72 px | 30,9 | 41,4 |
| S6 · wie S0, automatisch umgewandelt | 8/10 | 206 px | 90 px | 57,6 | 35,1 |
| T0 · NVFP4, Fließtext | 8/10 | 257 px | 104 px | 42,7 | 22,5 |
| T1 · NVFP4, VAE INT8 | 8/10 | 224 px | 94 px | 48,8 | 35,0 |
| T2 · INT8, VAE INT8 | 7/10 | 254 px | 105 px | 59,6 | 31,2 |
| T3 · INT8, VAE FP16 | 7/10 | 252 px | 104 px | 58,2 | 31,2 |
| T4 · NVFP4, VAE FP16 | 8/10 | 224 px | 95 px | 50,9 | 35,1 |
| C1 · ComfyUI, beschnitten | 10/10 | 240 px | 115 px | 53,7 | 28,2 |
| C2 · ComfyUI, volles Modell | 10/10 | 253 px | 116 px | 51,8 | 30,8 |
| Bezug · LTX-2.5 DFR 1080p (anderes Motiv) | 0/21 | – px | – px | – | 187,7 |
<!-- /tabelle:qualitaet -->

Gesichter misst YuNet (wie der Prüfschritt des Studios) in jedem sechsten Bild; „gefunden“ zählt, in wie vielen davon
ein Gesicht erkannt wurde (abgewandt: keins). „Schärfe Gesicht“ ist die Laplace-Varianz im Gesichtsausschnitt auf
256 × 256 Pixel, „Schärfe gesamt“ die des ganzen Bildes in Originalgröße (nur bei gleicher Auflösung vergleichbar).

## Speicher und PCIe

<!-- tabelle:hardware -->
| Lauf | VRAM Spitze | PCIe zur GPU gesamt | Arbeitsspeicher Spitze | Commit Spitze | Leistung Mittel | gestreamte Blöcke |
|---|---|---|---|---|---|---|
| A · ComfyUI, Vorwahl | 13,29 GB | 547 GB | 37,1 GB | 48,7 GB | 166 W | – |
| C · tela, latenter Upscaler | 14,91 GB | 98 GB | 25,0 GB | 37,8 GB | 162 W | 18/50 |
| F · tela, Vorwahl | 15,27 GB | 274 GB | 30,4 GB | 51,5 GB | 164 W | 43/50 |
| S0 · Vorwahl, Fließtext | 15,25 GB | 107 GB | 24,4 GB | 40,9 GB | 151 W | 11/50 |
| S1 · wie S0, MiniMax-Format | 15,31 GB | 140 GB | 24,5 GB | 38,3 GB | 152 W | 10/50 |
| S2 · + INT8 | 15,04 GB | 305 GB | 24,7 GB | 45,6 GB | 158 W | 23/50 |
| S3 · + ohne Beschleuniger | 15,41 GB | 242 GB | 21,8 GB | 43,1 GB | 168 W | 18/50 |
| S4 · + euler 32, Shift 6/3 | 15,30 GB | 416 GB | 22,9 GB | 44,1 GB | 170 W | 21/50 |
| S5 · + CFG 4,5 | 15,16 GB | 395 GB | 23,7 GB | 42,4 GB | 168 W | 18/50 |
| S6 · wie S0, automatisch umgewandelt | 15,25 GB | 115 GB | 24,6 GB | 39,6 GB | 151 W | 11/50 |
| T0 · NVFP4, Fließtext | 15,40 GB | 136 GB | 22,6 GB | 43,7 GB | 160 W | 20/50 |
| T1 · NVFP4, VAE INT8 | 14,75 GB | 106 GB | 19,8 GB | 40,3 GB | 165 W | 19/50 |
| T2 · INT8, VAE INT8 | 15,51 GB | 451 GB | 59,4 GB | 82,6 GB | 162 W | 28/50 |
| T3 · INT8, VAE FP16 | 15,21 GB | 286 GB | 30,5 GB | 53,0 GB | 160 W | 29/50 |
| T4 · NVFP4, VAE FP16 | 15,37 GB | 158 GB | 23,4 GB | 45,0 GB | 159 W | 19/50 |
| C1 · ComfyUI, beschnitten | 13,45 GB | 329 GB | 33,1 GB | 49,4 GB | 170 W | – |
| C2 · ComfyUI, volles Modell | 13,67 GB | 979 GB | 42,7 GB | 59,8 GB | 171 W | – |
<!-- /tabelle:hardware -->

## So wurde gemessen

- tela-Läufe direkt mit `tela render` aus der Installation (dieselben Dateien und Werte, die NVAI-open übergibt),
  ComfyUI-Läufe mit dem Graphen, den NVAI-open für MiniMax baut, nur mit anderer DiT- bzw. VAE-Datei.
- Ausgabe verlustfrei (CRF 0, 4:4:4), für das Studio mit CRF 12 in H.264 umgewandelt; gemessen am selben MP4.
- Mitgeschrieben: ein GPU-Monitor je Prozess, `nvidia-smi dmon` (Leistung, PCIe), psutil (Arbeitsspeicher, Commit).

## Für Agenten (MCP): Was ist gut wofür

Diesen Abschnitt bekommen Agenten mit `guide("minimax")`; `recommend("talking_closeup")` nennt den besten Weg auf ihrem Rechner samt Zeit dort. Werte gemessen auf einer RTX 5060 Ti mit 16 GB und 64 GB
Arbeitsspeicher; auf anderen Karten nennt `estimate()` die Zeit.

| Aufgabe | Nimm | Hinweise |
|---|---|---|
| Bestes Bild, ruhige Einstellung mit Gesicht, 5 s oder länger | Startbild mit großem Gesicht + MiniMax H3 FL2VA in zwei Durchgängen mit tela 0.5.26 (Kommandozeile, siehe [Bestes Bild](#bestes-bild-startbild-und-zwei-durchgänge)) | 5,2 s in 1920 × 1056 in 6:24 min; noch nicht über MCP; sonst LTX-2.5 DFR aus demselben Startbild (6:45 min) |
| Ruhige Nahaufnahme mit Sprache, 2 bis 7 s, Endfassung | MiniMax H3 FL2VA in 1920 × 1088, Prompt im MiniMax-Format | Gesicht ab rund 200 px breit (halbnah oder näher); 2,3 s in 3:28 min (NVFP4) bzw. 4:14 min (INT8) |
| Dasselbe als Entwurf oder bis 13,7 s am Stück | MiniMax H3 in 1344 × 768 | 2,3 s in 1:32 min |
| Zwei Sprecher im Bild | MiniMax H3, Sprecher `(S1)` und `(S2)` | nicht gemessen |
| Weite Einstellung mit kleinen Gesichtern, Verfolgung | nicht MiniMax auf 16 GB | unter rund 150 px Kopfhöhe werden die Augen bei jedem Modell fehlerhaft; näher planen, in Einstellungen schneiden |
| Schnelle Körperbewegung (Tanz, Sport) | Wan 2.2 A14B, siehe `guide("best")` | MiniMax verwischt bei schnellen Drehungen |
| Eine Einstellung länger als 7,3 s (1080p) bzw. 13,7 s (768p) | Schnitte statt einer langen Einstellung | tela rechnet darüber in Fenstern, das Bild springt bei 5,9 s ([lange Clips](MINIMAX_LANGE_CLIPS.md)) |

**Einstellungen: die Vorwahl von NVAI-open lassen.**

| Punkt | Nimm | Gemessen |
|---|---|---|
| Rechenweg | tela (Auto) | gleiches Bild wie ComfyUI, 1,6-mal schneller |
| DiT | NVFP4 auf RTX 50, sonst INT8 | kein einheitlicher Qualitätsunterschied |
| Beschleuniger | Spark + LiteCa | ohne sie doppelte Zeit, nichts Sichtbares |
| Sampler | res_multistep, 20 Schritte, Shift 12/3, CFG 1 | euler 32 / Shift 6/3: dreifache Zeit, weicher; CFG über 1 wirkt nicht |
| VAE-Decoder | INT8 (Vorgabe) | FP16: gleiches Bild, +21 s |
| Modelldatei | beschnitten (Vorgabe) | volles Modell: gleiches Bild, dreifacher PCIe-Verkehr, +10 GB Arbeitsspeicher |
| Prompt | MiniMax-Format | Schärfe im Gesicht +14 bis +32 %, keine Mehrzeit |

**Prompt-Gerüst.** NVAI-open wandelt einen Fließtext seit 1.9.14 selbst in diese Form (`minimax_format`, Vorgabe an, gemessen +26 % Schärfe im Gesicht, S6); `expand_prompt(target="minimax")` schreibt sie aus einer knappen Idee. Wer selbst schreibt:

```text
integrated_multimodal_description: [Shot 1] Live-action, cinematic, a medium close-up frames <Person: Alter, Haare,
Augen, Kleidung> <Ort, Licht, Tageszeit>. The camera <Bewegung>. The <Person> with a <Stimme> (S1) says:
<d>[English] <wörtlicher Satz></d> <Handlung danach>.

overall_soundscape: <Umgebungs- und Handlungsgeräusche in 1 bis 4 Sätzen>

non_diegetic_music: <Musik, die nur das Publikum hört, oder N/A>
```

- Jede Einstellung ein `[Shot n]`; ab der zweiten beginnt sie mit `At 00:03.500, the camera cuts to …`.
- Jeder Sprecher behält seine Kennung `(S1)`, `(S2)`; Gesprochenes wörtlich in `<d>[Sprache] …</d>`.
- Mit Startbild steht davor die Zeile `For the target video, at 0.00 seconds into the target video, <Picture 1> (from
  [Shot 1]) is fully referenced.` und eine Leerzeile.

**Nach jedem Take:** mit `view_asset` ansehen; Gesichtsbreite (Prüfschritt des Studios) ab rund 200 px; schnelle
Drehungen, Augen und Hände prüfen; bei unförmigem Gesicht näher planen statt die Einstellungen hochzudrehen.

## Nicht gemessen

<!-- nicht -->
- BF16-Gewichte des DiT (40 bzw. 66 GB) und der Text-Encoder in INT8 (27 GB) statt NVFP4-AWQ.
- telas `--facefix` (Gesicht in höherer Auflösung neu gerechnet) und der 2K-Durchgang von MiniMax (nur über deren API).
- Turbo-LoRAs mit dem MiniMax-Format, Clips über 2,3 s mit dem MiniMax-Format, bewegte Szenen mit kleinen Gesichtern,
  Startbild und Ref2VA.
<!-- /nicht -->

<details>
<summary>Prompts</summary>

<!-- prompts -->
**Fließtext (S0, A, C, F mit anderem Inhalt):**

```text
Realistic live-action footage, a sunny afternoon at a café table on an old-town square in a European city. Medium close-up of a woman in her forties with shoulder-length blond hair, light blue-grey eyes, fine laugh lines and a navy blue wool coat over a cream blouse, holding a black smartphone to her right ear, her face clearly in view. She says into the phone in a calm, warm voice: "Yes, I'm already here." Then she turns her head slightly to the left toward the square and back, with a small smile. The camera stays close and steady with a slight handheld sway; a stone fountain and passers-by are softly out of focus behind her. We hear soft café chatter, clinking cups and her voice. Everything moves in real time, at natural speed.
```

**MiniMax-Format (S1 bis S5, T1 bis T4, C1, C2):**

```text
integrated_multimodal_description: [Shot 1] Live-action, cinematic, a medium close-up frames a woman in her forties seated at a café table on a sunny old-town square in a European city, with warm afternoon sunlight falling on her face from the left. She has shoulder-length blond hair, light blue-grey eyes, fine laugh lines and a navy blue wool coat over a cream blouse, and she holds a black smartphone to her right ear, her face clearly in view in the center of the frame. Behind her, a stone fountain and a few passers-by stay softly out of focus. The camera holds steady with a slight handheld sway as the woman with a calm, warm voice (S1) says into the phone: <d>[English] Yes, I'm already here.</d> She then turns her head slightly to the left toward the square and back again, a small smile forming at the corners of her mouth.

overall_soundscape: Soft café ambience with distant chatter and clinking cups continues throughout, with the gentle splash of the fountain in the background.

non_diegetic_music: N/A
```
<!-- /prompts -->

</details>
