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

Die klarsten Gesichter und Strukturen kamen aus einem **scharfen Startbild** zusammen mit **zwei Durchgängen**: Der erste
rechnet die Einstellung in 1280 × 704, der zweite zeichnet das vergrößerte Ergebnis in 1920 × 1056 mit NVIDIAs
Refiner-LoRA für MiniMax H3 neu. Ohne Startbild muss das Modell das Gesicht erfinden, und keine der übrigen Einstellungen
auf dieser Seite veränderte das Bild sichtbar.

**In NVAI-open** ist das seit 1.9.15 die Vorwahl von MiniMax H3 FL2VA auf einer NVIDIA RTX 30, 40 oder 50 mit mindestens
40 GB Arbeitsspeicher, sobald seine zwei Zusatzdateien da sind (4,5 GB; der Knopf zum Laden steht beim Modell). Bis 1.12.4
rechnet tela es, spätere Versionen nehmen auf einer RTX 50 **[ComfyUI 0.50](MINIMAX_LANGE_CLIPS.md#comfyui-050-gegen-046)**,
den jetzt empfohlenen Weg: dieselbe Bildqualität, 5,2 s in 6:26 min und bis 10,1 s am Stück.

| Schritt | Wo |
|---|---|
| **Bestes Bild**, zwei Durchgänge | Generieren: Qualität → Bestes Bild · Studio: der Schalter an der Szene oder „Höchste Qualität“ für das ganze Projekt · MCP und REST: `quality="refine"` |
| **Entwurf**, nur der erste Durchgang (seit 1.10.0) | Generieren: „Entwurf zuerst“ · Studio: Qualität „Entwurf“ · MCP und REST: `draft=true` mit `quality="refine"`. Nach rund 4:30 min in ComfyUI 0.50 (tela 5:00 min) in 1920 × 1056 zu sehen: Bewegung, Lippen und Ton stehen, das Bild ist weich |
| **⇧ Final** aus dem Entwurf | „⇧ Final“ unter dem Entwurf · MCP `finalize_video` · `POST /api/video/finalize`. Rechnet den zweiten Durchgang in ComfyUI 0.50 in rund 3:15 min dazu (tela 2:40 min): genau dieser Clip, scharf. Geht mit Entwürfen aus beiden Programmen |
| **Ein Durchgang** in 1344 × 768 | Qualität → Ein Durchgang · `width=1344, height=768`; ohne die zwei Zusatzdateien; mit tela auch für einzelne Clips bis 13,7 s |
| **Finalisieren**, für den Clip, der bleibt | „Finalisieren“ unter dem Clip, im Verlauf und an der Studio-Szene · MCP `finalize_video` · `POST /api/video/finalize` |

| Zweiter Durchgang in 1920 × 1056 | Zeit für 5,2 s | Bild |
|---|---|---|
| **Refiner, sanft (empfohlen):** LoRA 0,8, Start 0,6, 2 Schritte | **6:26 min** in ComfyUI 0.50, 6:35 min mit tela (4:14 + 2:21) | Bart, Poren, Zähne und Stoff feiner als mit der Turbo-LoRA, rosa und grünliche Flecken auf Bart und Kleidung weg; Lippen und Blinzeln wie im ersten Durchgang |
| Dasselbe mit 3 Schritten | 7:58 min | kein sichtbarer Unterschied |
| **Refiner wie veröffentlicht:** LoRA 1,0, Start 0,91, 3 Schritte | 8:02 min | am schärfsten, zeichnet aber das Gesicht neu: Beim Singen bleibt der Mund halb geschlossen, ein Blinzeln verschwindet; für Einstellungen, in denen niemand spricht oder singt |
| **Finalisieren:** wie veröffentlicht, Mund und Augen aus der sanften Fassung | rund 4:20 min zusätzlich zum fertigen Clip, in ComfyUI 0.50 4:45 min | Haut, Haare, Stoff und Hintergrund wie veröffentlicht; Lippen und Blinzeln sind wieder da, Mund, Bart und Augen nur so scharf wie in der sanften Fassung |
| Turbo-LoRA 1,0, Start 0,84, 4 Schritte | 8:39 min | feiner als mit einem Schritt, nicht schärfer als der sanfte Refiner |
| Turbo-LoRA 1,0, `--steps 4 --denoise 0.3` (ein Schritt, siehe unten) | 6:24 min | weicher |
| Zum Vergleich: LTX-2.5 DFR in 1920 × 1088, dasselbe Startbild | 6:45 min (seit 1.10.0 rund 4:00 min) | mehr Bewegung und Ausdruck; beim Singen verzerrt sich der Mund stellenweise |
| Zum Vergleich: MiniMax H3 in 1920 × 1088 in einem Durchgang, ohne Startbild | 12:32 min | kein besseres Gesicht |

RTX 5060 Ti, 124 Bilder, vom Start bis zur fertigen Datei samt Laden, ohne andere Angabe mit tela. Die ersten drei vollen Zeiten und die mit 4 Schritten
sind das Mittel aus zwei Einstellungen, einer ruhigen Nahaufnahme und einer singenden Person; die übrigen gelten für die
Nahaufnahme allein.

![Dasselbe Gesicht im selben Moment: ein Durchgang in 1344 × 768 und das beste Bild in 1920 × 1056](../images/minimax-best-picture-de.jpg)

- **Startbild:** ein Standbild mit großem Gesicht (Krea 2 Turbo in 1920 × 1088, rund 40 s). Der Prompt im Format von
  MiniMax beginnt mit der festen Zeile für ein Startbild: `For the target video, at 0.00 seconds into the target video,
  <Picture 1> (from [Shot 1]) is fully referenced.`
- **Länge:** 5,2 s (124 Bilder) oder mehr, in ComfyUI 0.50 bis 10,1 s am Stück gemessen (13:39 min). MiniMax H3 ist auf 124 bis 362 Bilder trainiert; die 2,3-s-Clips weiter
  unten sind kürzer.
- **„Denoise“ bedeutet in tela etwas anderes als in ComfyUI.** tela schneidet den Stufenplan bei diesem Wert ab: Mit
  `--steps 4` und Shift 12 beginnen die Schritte bei 1,0, 0,973, 0,923 und 0,8, bei `--denoise 0.3` bleibt also ein
  einziger Schritt. „Denoise 0,30“ mit 4 Schritten heißt in ComfyUI: die letzten 4 von 13 Schritten, Start bei 0,842. In
  tela ist das `--denoise 0.842105 --knots 1.0,0.782609,0.685714,0.5,0.0`; `--knots` legt die Stufen direkt fest.
- **`--spark-warmup 0`** lässt auch den ersten Schritt mit sparsamer Attention rechnen: 45 statt 88 s für diesen Schritt.
- **So behält Finalisieren die Lippen:** Beide Fassungen stammen aus demselben ersten Durchgang und liegen fast
  deckungsgleich. Die sanfte wird je Bild an das Gesicht der anderen angepasst, fein nur auf der Haut neben Mund und Augen,
  danach werden der Mund samt Kinn und beide Augen mit einer Laplace-Pyramide eingesetzt (rund 26 s auf der CPU). Mund und
  Augen wandern im Mittel um 0,1 bis 0,3 % des Augenabstands.
- **Was auf der Platte bleibt:** das vergrößerte Latent des ersten Durchgangs (28 MB für 5,2 s) neben dem Clip, damit
  Finalisieren später geht. Es verschwindet mit dem Clip.
- **Ton:** Der erste Durchgang erzeugt ihn, der zweite behält ihn Bit für Bit (`--audio forced`).
- **Ohne Startbild kein sichtbarer Gewinn** durch zwei Durchgänge allein, mehr Schritte im zweiten Durchgang, ein
  feinabgestimmtes Modell (Singularity v1.3: härteres Licht), die Turbo-LoRA (nur schneller) oder einen
  selbstkorrigierenden Sampler (weicher, blasser).
- **Spitzenlast:** 15,3 GB Grafikspeicher samt Desktop, 32 GB Arbeitsspeicher, 343 GB über PCIe mit tela. ComfyUI 0.50
  belegte 37 GB Arbeitsspeicher bei 5,2 s und 44 GB bei 10,1 s.
- **Dateien:** der Latent-Upscaler `minimax_h3_latent_upscaler_3d_conv_v1_bf16` (LBH-123-AI, Apache-2.0) in
  `latent_upscale_models/`; der Refiner `open_h3_regenerate_2k_r256pp_bf16` (3,8 GB) in `loras/`, eine
  [kleinere Fassung](https://huggingface.co/sandpies/ComfyUI-H3-Video-Upsampler) von NVIDIAs
  [Open-H3-Regenerate-2K](https://huggingface.co/Efficient-Large-Model/Open-H3-Regenerate-2K).
- **Lizenz des Refiners:** MiniMax H3 Community License. NVIDIA hat zwei weitere LoRAs eingerechnet (LightX2V Turbo und
  LMS Sharp), die eigenen Lizenzen folgen; vor kommerziellem Einsatz prüfen.
- **Grenzen:** gemessen bis 5,2 s mit tela und 10,1 s in ComfyUI 0.50, in 16:9 und mit INT8 in beiden Durchgängen. Hochformat (1056 × 1920) läuft,
  auch „Finalisieren“, ausprobiert aber nur mit einem Clip von 2,3 s. Andere Formate behalten rund 2 Megapixel in ihrem
  Seitenverhältnis, ungemessen. Mit weniger als 40 GB Arbeitsspeicher bleibt ein Durchgang vorgewählt.

<details>
<summary>Dasselbe mit tela 0.5.26 auf der Kommandozeile</summary>

```bash
# Durchgang 1: Startbild, 1280 × 704, 20 Schritte, Latents ×1,5 gehoben, ohne Dekodieren gespeichert
tela render --checkpoint minimax_h3_fl2va_pruned_int8_convrot.safetensors --quant dit=int8 --cfg 1.0 --shift 12/3 \
  --spark on --step-cache liteca --sampler res_multistep --steps 20 --seed 42 --prompt @prompt.txt \
  --first-frame start.png --size 1280x704 --frames 124 --audio sound.wav \
  --latent-upscaler minimax_h3_latent_upscaler_3d_conv_v1_bf16.safetensors:size=1920x1056 --decode=off -o pass1.safetensors
# Durchgang 2: 1920 × 1056, NVIDIAs Refiner, sanft: Start 0,6, 2 Schritte, LoRA 0,8
tela render --checkpoint minimax_h3_fl2va_pruned_int8_convrot.safetensors --quant dit=int8 --cfg 1.0 --shift 12/3 \
  --spark on --spark-warmup 0 --sampler euler --denoise 0.6 --knots 1.0,0.4,0.0 --seed 42 --prompt @prompt.txt \
  --lora open_h3_regenerate_2k_r256pp_bf16.safetensors:0.8:fold \
  --first-frame start.png --canvas pass1.safetensors --audio sound.wav -o clip.mp4
# Wie veröffentlicht: LoRA 1,0, ohne --spark-warmup,
#   --denoise 0.909375 --knots 1.0,0.857143,0.666667,0.0
```

</details>

## Den Prompt schreiben

Der Prompt entscheidet mehr als jede andere Einstellung auf dieser Seite. MiniMax nennt die eigene Aufbereitung
entscheidend für die Qualität und gibt sie nicht heraus, veröffentlicht aber einen
[Leitfaden](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/docs/VIDEO_PROMPT_WRITING_GUIDE_base_en.md). Die Beispiele
dort beschreiben das Bild ausführlich, bevor sich etwas bewegt. Ein knapper Prompt, den NVAI-open nur in die drei Felder
sortiert, hat die richtige Form, aber nicht diese Einzelheiten.

**Reihenfolge in `integrated_multimodal_description`**, 200 bis 350 Wörter für 5 s:

1. **Das Startbild, wie es ist:** Bildstil, Einstellungsgröße, Standort der Kamera, jede Person (Alter, Haare, Kleidung,
   Haltung, Blick, Platz im Bild), die wichtigen Gegenstände (Material, Farbe, links oder rechts, vorn oder hinten),
   ihre Anzahl, der Ort, das Licht und seine Richtung.
2. **Was geschieht, der Zeit nach:** je Satz ein Verb, eine Richtung und ein Tempo, von der ersten Bewegung bis zum
   letzten Moment; auch, was sich im Hintergrund bewegt.
3. **Die Kamera:** Steht sie still oder ist sie an einem Fahrzeug befestigt, sagt das der letzte Satz und hält den
   Ausschnitt fest. Bewegt sie sich, schreibt MiniMax die Bewegung in die Handlung, mit Art und, wenn nötig, Weite und
   Tempo (`The camera pushes in with small amplitude at slow speed as she lifts her gaze from the letter.`).

| Regel | Was sonst geschah |
|---|---|
| Nur nennen, was das Startbild ganz zeigt; Anzahl und Richtungen wie im Bild | Der Prompt nannte eine Person auf einem Laster, den das Bild nur angeschnitten und ohne sie zeigte: Die Kamera fuhr zurück, obwohl sie laut Prompt am Auto befestigt war, MiniMax erfand die Person und veränderte Teile des Autos |
| In ruhigen Einstellungen den Ausschnitt halten: `the driver stays the same size in the same place for the whole shot` | In 7 von 7 Clips war das Gesicht am Ende so hoch wie am Anfang (91 bis 106 %); im Clip aus der Zeile darüber, der nur `stays in the same place` sagte und dazu die Person außerhalb des Bildes nannte, schrumpfte es auf 47 % |
| In lebhaften Einstellungen das Spiel beschreiben (Kopf, Brauen, Mund, Schultern, ab dem ersten Bild) und die Kamera rütteln lassen; der Leitfaden von MiniMax kennt dafür `Shake Slightly` und `Shake Strongly` | Sechs Einstellungen, deren Prompts den Ausschnitt festhielten und das Spiel kaum beschrieben, bewegten sich viel weniger als LTX-2.5 aus denselben Startbildern: Kopf 32 %, Körper 21 %, Gesicht 47 % (Median). Die Beschleuniger von tela dämpften die Bewegung nicht. Ob ein lebhafterer Prompt den Abstand schließt, ist nicht gemessen |
| Explosionen `burst` und `turn into black smoke` | `orange fireballs rise far away` gab einen roten Fleck, der in der Luft hing; mit demselben Startbild zündete `two explosions burst out of focus`, wuchs und wurde zu Rauch |
| Jedes gesprochene oder gesungene Wort in Anführungszeichen ausschreiben | `she talks to the camera` ohne Worte gibt laut der Anleitung von tela unverständliche Laute. MiniMax nennt 11 Sprachen als stabil: Arabisch, Chinesisch, Deutsch, Englisch, Französisch, Italienisch, Japanisch, Koreanisch, Portugiesisch, Russisch und Spanisch; andere gelingen unterschiedlich gut |
| Nichts verneinen | Die Gewichte rechnen bei CFG 1 ohne Negativprompt, Genanntes kommt eher ins Bild |
| Jeder Bewegung ein Tempo geben | MiniMax neigt zu Zeitlupe |
| Höchstens zwei bis drei gesprochene Wörter je Sekunde, also 10 bis 15 Wörter in 5 s | Diese Grenze nennt die Anleitung von tela, hier nicht gemessen |

Gemessen mit Clips von 5,2 s in 1920 × 1056, je ein Startbild.

```text
For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced.

integrated_multimodal_description: [Shot 1] Live-action, cinematic, photorealistic with natural lighting. A medium
close-up from the front frames an old fisherman in his seventies with a short white beard, deep wrinkles and a navy
wool cap. He wears a yellow oilskin jacket over a grey sweater and sits on an upturned crate in the centre of the frame,
a green net across his knees, his eyes on the camera. Behind him on the left the white hull of one moored boat, on the
right a stack of three orange buoys, both out of focus. Low morning sun comes from the right and draws a warm edge along
his cheek. He pulls the net tight with both hands and ties a quick knot. His gaze drops to the knot, then rises to the
camera again, and one corner of his mouth lifts. Steam drifts to the left from a tin cup beside him, the boat rocks
gently at natural speed and small waves glitter behind it. The camera holds a static shot, so he stays the same size in
the same place for the whole shot.

overall_soundscape: Water laps against the hull, rope creaks, the net rustles in his hands and gulls call in the distance.

non_diegetic_music: N/A
```

**„Prompt ausbauen“ nimmt dir das ab** (im Test 5 bis 18 s): Es liest das Startbild, für einen Übergang auch das
Endbild, und schreibt die drei Felder. Worte in Anführungszeichen bleiben wörtlich in ihrer Sprache, Dialoge und Musik, die
die Idee nicht nennt, bleiben weg. Es nutzt Qwen3.5-9B (Apache-2.0, 7,3 GB, kommt mit MOSS-Image oder als Zusatz
„Prompt-Aufbereitung“ von MiniMax H3); ohne es springt der Upsampler von FLUX 3 ein, der die Form weniger zuverlässig hält.
Über MCP: `expand_prompt(prompt, target="minimax", reference_asset_ids=[Startbild])`. Ein Agent, der gut schreibt, ist besser
beraten, den Prompt nach diesem Abschnitt selbst zu schreiben, denn er weiß, worum es in der Szene geht.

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
- **ComfyUI 0.46 statt tela:** gleiche Datei, gleiches Bildniveau, 6:55 gegen 4:14 min (C1, T2). ComfyUI 0.50 ist so schnell
  wie tela ([Vergleich](MINIMAX_LANGE_CLIPS.md#tela-und-comfyui-mit-denselben-techniken)).
- **Volles Modell (33 Mrd. Parameter) in ComfyUI:** 6:55 min gegen 6:55 min mit der beschnittenen Fassung (C2 gegen C1); Schärfe 30,8 gegen 28,2, Schärfe im Gesicht 52 gegen 54: fast dieselbe Szene, kein sichtbarer Gewinn. Es schiebt dreimal so viel über PCIe (979 statt 329 GB) und braucht rund 10 GB mehr Arbeitsspeicher. tela bringt das volle Modell beim Laden ohnehin auf die beschnittene Form (AdaLN auf Rang 8).
- **Empfehlung auf 16 GB:** ein Startbild und [zwei Durchgänge](#bestes-bild-startbild-und-zwei-durchgänge), in ComfyUI 0.50
  mit Spark und dem Forecast Cache oder in tela mit Spark und LiteCa; res_multistep 20, Shift 12/3, CFG 1, Prompt im
  MiniMax-Format. Gesichter groß halten (ab rund 200 px), schnelle Bewegung meiden.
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
| ComfyUI 0.46 statt tela | rechnet lange Clips am Stück ohne Fenstersprung | langsamer: 6:55 gegen 4:14 min (C1, T2), 20:07 gegen 11:12 min (A, F) |
| **ComfyUI 0.50** | so schnell wie tela, 10,1 s am Stück ohne Fenstersprung | 37 bis 44 GB Arbeitsspeicher |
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
| Bestes Bild, ruhige Einstellung mit Gesicht, 5 s | Startbild mit großem Gesicht + `generate_video(model_id="minimax-h3-fl2va-int8", image_asset_id=…)`; `quality="refine"` ist vorgewählt, wo `features.refine` wahr ist ([Bestes Bild](#bestes-bild-startbild-und-zwei-durchgänge)) | 5,2 s in 1920 × 1056 in rund 6:30 min, 10,1 s am Stück in 13:39 min (ComfyUI 0.50); `features.missing.refine`: dem Nutzer die zwei Zusatzdateien anbieten (4,5 GB) |
| Der Take, den der Nutzer abgenommen hat | `finalize_video(asset_id)` | rund 4:45 min für 5,2 s (tela 4:20 min): feinere Haut, Haare und Stoffe, gleiche Bewegung, Lippen und Ton; der Clip bleibt |
| Lebhafte Einstellung: Schreien, große Gesten, rüttelndes Auto | LTX-2.5 DFR aus dem Startbild | MiniMax bewegte Kopf, Körper und Gesicht in sechs Einstellungen nur 21 bis 47 % so stark |
| Ruhige Nahaufnahme mit Sprache, ohne die zwei Zusatzdateien | MiniMax H3 FL2VA in 1920 × 1088 in einem Durchgang, `quality="standard"` | Gesicht ab rund 200 px breit (halbnah oder näher); 2,3 s in 3:28 min (NVFP4) bzw. 4:14 min (INT8) |
| Mehrere Takes zur Auswahl, dann den besten scharf | `draft=True`, danach `finalize_video` für den gewählten | 5,2 s: je rund 4:30 min, dann rund 3:15 min (tela 5:00 und 2:40 min) |
| Mehrere Clips auf einem Rechner mit zwei NVIDIA-Karten (seit 1.16.0) | alle auf einmal absetzen und `seed` leer lassen | die zweite Karte rechnet mit tela ganze Clips bis 5 s ([Einzelheiten](KARTEN.md#zwei-nvidia-karten)): drei in 11:02 statt rund 16 min; mit `seed` bleibt ein Clip auf der ersten Karte |
| Bis 10,1 s am Stück | dasselbe mit `quality="refine"` in ComfyUI 0.50 | 13:39 min, 44 GB Arbeitsspeicher; die Grenze nennt `features.draft_final.final_max_frames` |
| Zwei Sprecher im Bild | MiniMax H3, Sprecher `(S1)` und `(S2)` | nicht gemessen |
| Weite Einstellung mit kleinen Gesichtern, Verfolgung | nicht MiniMax auf 16 GB | unter rund 150 px Kopfhöhe werden die Augen bei jedem Modell fehlerhaft; näher planen, in Einstellungen schneiden |
| Schnelle Körperbewegung (Tanz, Sport) | Wan 2.2 A14B, siehe `guide("best")` | MiniMax verwischt bei schnellen Drehungen |
| Eine Einstellung länger als 10,1 s (ComfyUI 0.50) bzw. 7,3 s (tela) in 1080p | Schnitte statt einer langen Einstellung | darüber ist ComfyUI nicht gemessen, und tela rechnet in Fenstern mit einem Sprung bei 5,9 s ([lange Clips](MINIMAX_LANGE_CLIPS.md)) |

**Einstellungen: die Vorwahl von NVAI-open lassen.**

| Punkt | Nimm | Gemessen |
|---|---|---|
| Rechenweg | Auto: ComfyUI 0.50 auf einer RTX 50, sonst tela | gleiches Bild und rund gleiche Zeit; ComfyUI 0.46 war 1,6-mal langsamer |
| DiT | NVFP4 auf RTX 50, sonst INT8 | kein einheitlicher Qualitätsunterschied |
| Beschleuniger | Spark + Schritt-Cache (ComfyUI: Forecast Cache, tela: LiteCa) | ohne sie doppelte Zeit, nichts Sichtbares |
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
- Der Refiner bei Einstellungen ohne Gesicht, bei Clips über 10,1 s, in anderen Formaten als 16:9 und mit NVFP4 im ersten
  Durchgang.
- Lebhaftere Prompts für Action, Clips über 5,2 s mit dem MiniMax-Format, bewegte Szenen mit kleinen Gesichtern, Ref2VA.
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
