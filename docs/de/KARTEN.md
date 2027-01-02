*[English version](../CARDS.md)*

# Welche Modelle auf welcher Karte

NVAI-open wählt von selbst die Modelle, die auf deiner Karte laufen, und markiert sie unter „Modelle“ als empfohlen.
Diese Seite zeigt, welche das sind, und die Messungen dahinter, vor allem für Karten ohne CUDA und ROCm: ältere Radeons
und Intel Arc. Stand: Dezember 2026.

## Tickets, die dazu geführt haben

- **[#3](https://github.com/Mantux775/NVAI-open/issues/3), Radeon RX 5700 XT:** AMDs PyTorch für Windows kennt die Karte
  nicht, alles rechnete auf dem Prozessor. Seitdem rechnen solche Karten Bilder, Video, Ton und die Sprecherstimme über
  Vulkan (stable-diffusion.cpp und audio.cpp, seit 0.5.35); die RX 5000 und RX 6500/6400 können seit 0.5.38 stattdessen
  ComfyUI mit ROCm wählen. Der Melder: Vulkan „works quite fast“.
- **[#5](https://github.com/Mantux775/NVAI-open/issues/5), Radeon RX 9060 XT mit ROCm 10:** Wan 2.2 A14B brach beim
  Wechsel zum zweiten Experten ab, LTX-2.5 mit einem Speicherfehler von ComfyUI. Jetzt startet NVAI-open ComfyUI auf AMD
  mit `--disable-pinned-memory`. Später dort vom Tester gemessen (Modelle auf interner NVMe, noch mit 1.2.3 und eigenen
  Startoptionen): LTX-2.5 INT8 in 1280 × 704, 5 s mit Ton und Startbild, rund 6 Minuten samt Laden; Wan 2.2 I2V A14B in
  720p, 5 s, rund 24 Minuten. Ein 1080p-Clip endete in einem Windows-Absturz (der Rechner war damals übertaktet und läuft
  seitdem ohne stabil; 1080p nicht erneut getestet). Seit 1.6.0 startet LTX-2.5 auf einer Radeon
  deshalb mit 1280 × 704 in Standardqualität (1080p bleibt wählbar);
  die Zeitschätzung rechnet dort nicht mehr mit INT8-Attention. Seit 1.6.2 warnt Generieren unter der Formatwahl,
  sobald auf einer Radeon ein größeres Format gewählt ist, und bietet den Weg zurück an:

  ![Auf einer Radeon warnt Generieren unter der Formatwahl, wenn 1920 × 1088 gewählt ist, und bietet 1280 × 704 an](../images/radeon-hint-de.jpg)
- **[#6](https://github.com/Mantux775/NVAI-open/issues/6), Radeon RX 580:** Video über Vulkan rechnete auf dem
  Prozessor (GPU 1 %, nach vier Stunden 8 %). stable-diffusion.cpp hatte Flash Attention ausgelassen, und ohne sie
  braucht schon die Aufmerksamkeit eines 2-s-Clips rund 9 GB. Jetzt ist sie für die Videomodelle immer an, und vier
  neue Modelle passen auf solche Karten.

- **[#10](https://github.com/Mantux775/NVAI-open/issues/10), eine Radeon gegen eine Intel Arc getauscht:** NVAI-open zeigte
  weiter die alte Karte und blieb bei ihrer Einrichtung. Seit 1.9.15 merkt es den Wechsel und bietet das Umstellen an
  ([unten](#andere-karte-oder-mehrere)); bei mehreren Karten wählst du, welche rechnet.

## Andere Karte oder mehrere

Seit 1.9.15 prüft NVAI-open bei jedem Start, ob die Karte, für die es eingerichtet ist, noch im Rechner steckt.

- **Eine andere Karte steckt drin:** Der Einrichtungsassistent öffnet sich und sagt, was dafür zu laden ist. **Jetzt
  umstellen** öffnet ein Fenster mit dem Fortschritt: NVAI-open beendet sich, lädt PyTorch oder die Vulkan-Engines für diese
  Karte (rund 2,5 GB für NVIDIA, 1,3 GB für eine Radeon mit ROCm, 0,3 GB für Vulkan) und startet neu. Projekte, Modelle,
  Bilder und Einstellungen bleiben. Bis dahin steht der Hinweis auch im Menü der Speicher-Anzeige oben und unter „Modelle“ →
  „Deine Hardware“.
- **Die neue Karte braucht keine andere Einrichtung** (RTX 3060 gegen RTX 5090): Es ist nichts zu laden, der Assistent öffnet
  sich einmal und zeigt die Modelle für sie.
- **Deine Projekte gehen weiter** (seit 1.9.16): Eine Szene oder Charakterkarte mit einem Modell der alten Karte nimmt das
  Modell der neuen und sagt das dazu; ihre eigene Wahl bleibt gespeichert.
- **Die Karte fehlt oder hat keinen Treiber:** NVAI-open sagt das, statt still auf dem Prozessor zu rechnen, mit einem Link
  auf die Treiberseite des Herstellers.
- **Mehrere Karten:** „Auf welcher Karte rechnen?“ an denselben drei Stellen zeigt jede Karte mit ihrem Speicher und ihrem
  Rechenweg (CUDA, ROCm oder Vulkan), auch von verschiedenen Herstellern, etwa eine GeForce neben einer Arc. Zwei Karten
  eines Herstellers haben oben je eine eigene Anzeige, mit „Auf dieser Karte rechnen“ in ihrem Menü (seit 1.17.0). Passt die
  Einrichtung schon, wechselt ein Klick sofort, sonst fragt NVAI-open, bevor es etwas lädt. Ohne eigene Wahl kommt zuerst
  eine NVIDIA-Karte, dann eine Radeon mit ROCm, dann eine Arc, dann ältere Radeons; die Grafik im Prozessor kommt nie vor
  einer eigenen Karte. Die Wahl steht in `gpus.json` im Datenordner, Updates und „NVAI-open reparieren“ behalten sie.
- **Eine Neuinstallation** folgt derselben Reihenfolge.

NVAI-open rechnet immer auf Karten eines Herstellers. Zwei NVIDIA-Karten teilen sich die Arbeit ([unten](#zwei-nvidia-karten)).

![Auf welcher Karte rechnen? GeForce neben Intel Arc, vor dem Umstellen (nachgestellter Rechner)](../images/card-choice-de.jpg)

## Zwei NVIDIA-Karten

Stecken zwei NVIDIA-Karten im Rechner (seit 1.16.0, die zweite ab 8 GB), rechnet die stärkere, und die zweite nimmt ihr von selbst Arbeit
ab. Welche, wählst du oben im eigenen Menü der zweiten Karte oder unter „Modelle“ → „Deine Hardware“. Das gilt sofort, auch während ein
Auftrag läuft:

| Schalter | Was die zweite Karte macht |
|---|---|
| **Clips parallel rechnen** | dekodiert fertige LTX-2.5-Clips, während die erste Karte schon den nächsten rechnet, und rechnet Clips von MiniMax H3 bis 5 Sekunden ganz |
| **Bilder und Ton nebenher** | nimmt Bilder, Musik, Geräusche und „Prompt ausbauen“ aus der Schlange, solange ein langes Video rechnet, aber nur, was dort früher fertig ist |
| **Sprachmodell auf die zweite Karte** | baut die Prompts für FLUX 3 und MOSS-Image aus, auch schon den nächsten; das Bildmodell bleibt auf der ersten Karte geladen |
| **Sprecherstimmen auf der zweiten Karte** (seit 1.17.0) | spricht jede Zeile von Qwen3-TTS und Chatterbox, auch während die erste Karte ein Video rechnet; das Modell dort bleibt geladen |
| **MOSS-Image auf beiden Karten** (seit 1.17.0) | rechnet ihren Teil von jedem Schritt eines MOSS-Bildes, solange sie nichts anderes zu tun hat |

![Die Menüs beider Karten: links die Hauptkarte, rechts die zweite mit ihren fünf Schaltern](../images/card-menus-de.jpg)

Ein einzelner Clip wird dadurch nicht schneller, eine Reihe schon: Leg alle Aufträge auf einmal in die Schlange. Gemessen mit RTX 5060 Ti
16 GB (PCIe 5.0 x8) und RTX 4060 8 GB (PCIe 4.0 x4), Core i7-14700K, 64 GB Arbeitsspeicher:

| Alles auf einmal in der Schlange | nur RTX 5060 Ti | mit der RTX 4060 |
|---|---|---|
| vier LTX-2.5-Clips, 1920 × 1088, 5 s, DFR | 7:31 min | **6:18 min** |
| drei Clips von MiniMax H3, „Bestes Bild“, 5,2 s | 16:07 min (aus einzelnen Clips gerechnet) | **11:02 min** |
| ein solcher LTX-Clip, dann zwei Bilder von FLUX 3 und zwei von Krea 2 | 3:17 min, erstes Bild nach 2:34 min | **2:38 min**, erstes Bild nach **52 s** |
| fünf Bilder von MOSS-Image, jedes mit neuem Prompt (1.16.0) | 4:17 min | **4:05 min** |
| vier gesprochene Zeilen (Qwen3-TTS), während ein LTX-Clip rechnet | nach dem Clip | **sofort**, rund 3 s je Zeile |

**Ein Bild auf beiden Karten:** MOSS-Image rechnet jeden Schritt zweimal, mit dem Prompt und ohne, und jede Karte übernimmt eine Hälfte. Ein Bild in der vorgewählten Größe
(1408 × 1408, 50 Schritte) dauert **69 statt 89 Sekunden**, eines in 1024 × 1024 34 statt 43. Das erste dauert rund 14 Sekunden länger, weil dafür ein eigenes ComfyUI
startet; NVAI-open wechselt nur, wenn sich das lohnt. Bei gleichem Seed können Einzelheiten anders ausfallen. Die übrigen Bildmodelle haben nichts davon: Sie rechnen
ohnehin nur eine Hälfte oder passen nicht in 8 GB.

Derselbe Auftrag auf jeder der beiden Karten:

| Auftrag | RTX 5060 Ti | RTX 4060 |
|---|---|---|
| FLUX 3 Klein, 1024 × 1024, bekannter Prompt | 8 s | 19 s |
| Krea 2 Turbo, 1024 × 1024 | 11 s | 26 s |
| MOSS-Image, 1024 × 1024, 50 Schritte | 44 s | 78 s mit Laden |
| LTX-2.5 mit Ton, 1280 × 704, 5 s | 36 s | 64 s |
| MiniMax H3, „Bestes Bild“, 5,2 s | 5:37 min mit Laden | 8:12 min mit Laden, neben der ersten Karte |

- **Arbeitsspeicher:** Die zweite Karte braucht ihren eigenen Anteil an Arbeitsspeicher und Auslagerungsdatei: 11 GB fürs Dekodieren eines 5-s-Clips in 1080p, 12 bis
  15 GB fürs Sprechen, und MOSS-Image auf beiden Karten bis zu 30 GB. Reicht er nicht, lässt NVAI-open die Arbeit bei der ersten Karte.
- **MiniMax H3** rechnet auf der zweiten Karte das Programm [tela](https://github.com/sfumato-ai/tela), aus dem Arbeitsspeicher und mit wenig Grafikspeicher. Fehlt es,
  bietet NVAI-open es direkt unter dem Schalter an (605 MB). Die zweite Karte nimmt dabei eine andere Fassung des Modells als eine RTX 50,
  derselbe Seed zeigt dort also eine andere Szene: Ein Clip mit selbst eingetragenem Seed bleibt deshalb auf der ersten Karte.
- **FLUX 3** braucht für eine Karte mit 8 GB eine kleinere Fassung seines Sprachmodells (6,7 GB, vom Hersteller). NVAI-open bietet sie
  direkt unter den Schaltern an.
- **Beide ausprobieren:** Unter „Modelle“ → „Deine Hardware“ gibt es einen kurzen Test (seit 1.17.1). Die erste Karte malt ein Bild, und
  gleichzeitig spricht die zweite einen Satz, beim ersten Mal hier rund 80 s mit Laden. Der Einrichtungsassistent fragt gleich zu Beginn danach.

  ![Der Knopf „Automatisch“ unter der Tabelle und der fertige Test mit beiden Karten](../images/two-cards-test-de.jpg)

- **Feste Karte für eine Aufgabe:** In der Tabelle „Aufgaben fest zuordnen“ über diesem Test bekommen Bildmodelle, Sprachmodelle und 3D auf Wunsch eine
  eigene Karte. Die zweite rechnet dann nicht mehr mit, bis du unter der Tabelle wieder „Automatisch“ wählst.
- **Wärme:** Mit beiden Karten wurde die erste hier 84 °C warm statt 80 °C. Wenn es geht, lass zwischen ihnen einen Steckplatz frei.

Zwei Karten legen ihren Speicher nicht für ein Modell zusammen, ein größeres Modell passt dadurch also nicht. Was eine zweite Karte höchstens bringen kann, was ComfyUI
und tela für mehrere Karten bieten, und was ausprobiert wurde: [Was NVAI-open schnell macht](TEMPO.md#zwei-grafikkarten).

## Grafikspeicher über Vulkan

Auf Karten, die über Vulkan rechnen, ermittelt NVAI-open vor jedem Video, wie viel Grafikspeicher der Auftrag belegen darf (seit
1.9.15): der Speicher der Karte, abzüglich dessen, was andere Programme gerade belegen, abzüglich 1 GB. Bis 1.9.14 bekam jedes
Video 7 GB, auch auf einer Karte mit 32 GB.

Das Menü der Speicher-Anzeige oben und „Modelle“ → „Deine Hardware“ zeigen die Grenze als **Grafikspeicher für Vulkan**. Der
empfohlene Wert ist markiert; du kannst ziehen, eine Zahl eintippen oder mit ↺ zurück auf automatisch stellen. Eine eigene
Grenze gilt für Bilder und Videos. Weniger lässt Platz für andere Programme und dauert länger. Bei mehr als der Empfehlung
lagert Windows Speicher in den Arbeitsspeicher aus, und der Auftrag wird sehr viel langsamer.

| Video auf der RTX 5060 Ti über Vulkan | 7 GB (bis 1.9.14) | ermittelt (13,4 GB) | 5 GB |
|---|---|---|---|
| LTX-2.5, 2 s in 832 × 480 mit Ton | 86 s | 59 s | 67 s |
| Wan 2.1 T2V 1.3B, 2 s, 8 Schritte | 72 s | 49 s | 61 s |
| Wan 2.2 TI2V 5B, 2 s, 8 Schritte | 81 s | 50 s | 97 s |

Die alte Grenze war ein Notbehelf. Mit Resizable BAR schob Windows große Speicherblöcke der Engine in den Arbeitsspeicher,
obwohl auf der Karte 8 GB frei waren, und das Dekodieren stand bei 100 % Last und 38 W. NVAI-open verlangt jetzt Grafikspeicher,
den nur die Karte erreicht, damit bleibt alles auf ihr. Allein das brachte LTX-2.5 von 86 auf 66 s. Der Rest kommt von der
größeren Grenze: Wan dekodiert am Stück statt in neun Kacheln. Die Tabelle misst die Engine mit dem alten Speichern. In
NVAI-open 1.9.15, vom Klick bis zum fertigen Video, brauchten 2 s mit LTX-2.5 56 s und 5 s in 1280 × 704 3:50 min.

**Intel Arc: Treiber 32.0.101.8974 oder neuer nehmen.** Bis 32.0.101.8864 darf ein einzelner Datenblock auf der Karte 1 GB groß
sein, seitdem 4 GB wie auf anderen Karten. Was größer ist, würde auf dem Prozessor rechnen: Mit dieser Grenze nachgestellt war ein
4-Sekunden-Clip mit LTX-2.5 nach 100 s Dekodieren nicht fertig, SDXL dekodierte in 13 s, FLUX.2 Klein stürzte bei 1024 × 1024 ab
und Wan 2.2 TI2V ebenso. Mit einem älteren Treiber dekodiert NVAI-open solche Bilder und alle Wan-Videos deshalb in Kacheln und
solche LTX-2.5-Clips in Zeitstücken (derselbe Clip brauchte dann 7 s, ohne sichtbare Naht). FLUX.2 Klein brauchte so 8 s, und der
Einrichtungsassistent verlinkt den neuen Treiber.

## Welche Karte welche Modelle bekommt

| Karte | Rechnet mit | Bilder | Video |
|---|---|---|---|
| NVIDIA RTX 50 | ComfyUI (CUDA) | Qwen-Image-2512, FLUX 3 Klein, Krea 2 Turbo, MOSS-Image (NVFP4) | LTX-2.5 mit Ton, Wan 2.2 A14B für schnelle Bewegung |
| NVIDIA RTX 20 bis 40 | ComfyUI (CUDA) | dieselben als INT8 | dieselben; LTX-2.5 auf RTX 30/40 bis 16 GB als W4A8, sonst INT8 |
| Radeon RX 9000 mit 16 GB | ComfyUI (ROCm 10) | Qwen-Image (FP8), FLUX 3 Klein (bf16), Krea 2 (FP8), MOSS-Image (bf16), Z-Image (bf16) | LTX-2.5 (INT8) |
| Radeon RX 9000 mit 8 GB, RX 7000, RX 6600 bis 6950 | ComfyUI (ROCm) | die INT8-Fassungen; mit 8 GB auch die GGUF-Modelle der Vulkan-Karten | LTX-2.5 (INT8); mit 8 GB auch die Videomodelle der Vulkan-Karten |
| Radeon RX 5000, RX 6500/6400 | Vulkan, ROCm wählbar | **FLUX.2 Klein 4B**, **Z-Image Turbo**, SDXL; FLUX 3 Klein auf Wunsch (langsam) | **LTX-2.5** mit Ton (ab 32 GB Arbeitsspeicher), Wan 2.1 T2V 1.3B, **Wan 2.2 TI2V 5B** (Startbild), Wan 2.1 VACE 1.3B |
| Radeon Vega, RX 400/500 (Polaris), Intel Arc | Vulkan | dieselben; ab 15 GB (Arc A770, Arc Pro B70) ist FLUX 3 Klein empfohlen (seit 1.9.16) | dieselben |
| GeForce GTX 900 und 1000, Titan X/Xp/V (seit 1.9.16) | Vulkan, weil PyTorch sie nicht mehr unterstützt | dieselben | dieselben |
| GeForce GTX 16 (seit 1.9.16) | Bilder und Videos über Vulkan, Ton und Sprache mit CUDA | dieselben | dieselben |

Fett: neu für diese Karten, als GGUF über stable-diffusion.cpp. Ton und Sprecherstimme laufen auf allen Karten, auf den
Vulkan-Karten über audio.cpp. 3D braucht NVIDIA, Fotos restaurieren und „Gesicht nachrechnen“ brauchen CUDA oder ROCm.
Außer den zwei Zeiten oben ist auf Radeons mit ROCm nichts auf echter Hardware gemessen.

**INT8-Attention auf Radeon RDNA 3 und 4 (seit 1.6.0, experimentell):** ComfyUIs comfy-kitchen bringt einen eigenen
INT8-Attention-Kern für Radeons mit Matrix-Einheiten mit. Auf NVIDIA macht er LTX-2.5 1,3-mal und Wan 2.2 A14B 1,75- bis
1,85-mal so schnell bei gleichwertigem Bild; auf einer RX 9060 XT liefen beide damit durch, an und aus verglichen hat es
auf einer Radeon noch niemand. Auf solchen
Karten zeigt das Klappmenü der Speicher-Anzeige oben einen Schalter „INT8-Attention · RDNA 4“ (bzw. RDNA 3); treten
Fehler auf, wieder ausschalten. Tester können die Startoptionen ihrer Karte mit
[scripts/amd_measure.py](../../scripts/amd_measure.py) messen: Es rechnet dieselben kurzen Aufträge mit jeder Variante,
schreibt eine Tabelle (`results.md`, ohne Prompts und Namen) und legt am Ende die eigene `comfy_start.json` zurück.

<a name="eigene-rechenkerne-radeon"></a>**Eigene Rechenkerne für LTX-2.5 auf Radeon RDNA 3 und 4 (seit 1.18.0, experimentell):** Auf GeForce-Karten dekodiert
LTX-2.5 mit [NVAI-opens eigenen Kernen](TEMPO.md#der-decoder-von-ltx-25) in einem Drittel der Zeit, und die Rechenschritte werden in 1080p um 7 % kürzer,
mit einer LoRA um bis zu 30 %. Dieselben Kerne gibt es jetzt für die RX 7000 und RX 9000. Wie schnell sie dort sind, hat noch
niemand gemessen, denn ich habe keine Radeon: Sie sind für beide Reihen übersetzt und in einem Emulator Zahl für Zahl
nachgerechnet, der ganze Ablauf lief auf einer RTX 5060 Ti. Deshalb entscheidet deine Karte selbst:

![Der Schalter im Menü der Karte, hier nach bestandener Prüfung auf einer nachgestellten Radeon](../images/radeon-kernels-de.jpg)

- Vor dem ersten Clip mit LTX-2.5 prüft NVAI-open jeden Kern einmal auf der Karte, in einem eigenen Programm (ein bis zwei
  Minuten; nach einem neuen Treiber noch einmal). Rechnet einer falsch oder stürzt ab, bleibt alles wie bisher.
- Der erste Clip nach jedem Start rechnet ein kleines Stück auf beiden Wegen. Ist ComfyUIs Weg schneller, bleibt es bei ihm.
- Im Klappmenü der Speicher-Anzeige steht der Schalter „Eigene Rechenkerne für LTX-2.5“ und darunter, wie die Prüfung ausging.
  „Problem melden“ nimmt ihr Protokoll mit. Zeiten mit und ohne sind sehr willkommen, das Messskript oben nimmt sie mit
  `--plan kernels --frames 121` auf (vier Clips).

Auf dem Rückfall ROCm 7.2.1 gibt es sie nicht, dort fehlt das Paket (Triton), mit dem sie übersetzt werden.

## So wurde getestet

Ich habe keine Radeon, deshalb habe ich die Karten auf meiner RTX 5060 Ti nachgestellt:

- **Dasselbe Programm:** Gerechnet hat stable-diffusion.cpp über Vulkan, dieselbe Fassung, die NVAI-open auf Radeons
  einrichtet, mit genau den Aufrufen der App.
- **Fähigkeiten abgeschaltet:** Was der Kartenklasse fehlt, schalten Umgebungsvariablen von ggml ab: FP16
  (`GGML_VK_DISABLE_F16`), BF16, Matrix-Einheiten (`GGML_VK_DISABLE_COOPMAT`, `…_COOPMAT2`), 8-Bit-Rechenwerke
  (`GGML_VK_DISABLE_INTEGER_DOT_PRODUCT`, `…_DOT2`) und Resizable BAR (`GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM`). Das
  Protokoll bestätigt es, etwa „fp16: 0 | int dot: 0 | matrix cores: none“ wie auf einer RX 580.
- **Speicher begrenzt:** `--max-vram` gibt nur so viel Grafikspeicher frei, wie die Karte mit Windows-Desktop hat:
  6,8 GiB für 8-GB-Karten, 5,3 für 6 GB, 3,5 für 4 GB.
- **Die App als Radeon:** `NVAI_SIMULATE_GPU` (bis 1.9.14 `NVAI_SIMULATE_AMD`) meldet der App eine RX 580 mit 8 GB samt Setup-Vermerk. So ließ sich
  prüfen, welche Modelle sie zeigt, vorschlägt und vorwählt. Kartenwechsel und Kartenwahl sind genauso getestet (eine Arc Pro
  B70, eine GeForce neben einer Arc, zwei GeForce), mit echten Klicks, aber ohne echte Arc.

Gemessen habe ich je Lauf die Zeit, die Last und den Strom der Karte und den Grafikspeicher des Prozesses (mit einem
GPU-Monitor, der jeden Prozess zeigt), Arbeitsspeicher und Prozessorlast, dazu den Speicherplan, den stable-diffusion.cpp
protokolliert: was auf der Karte liegt, was im Arbeitsspeicher. Jedes Bild und Video habe ich angesehen.

Nicht nachstellen lassen sich der AMD-Treiber, sein Shader-Compiler und die Rechenleistung. Die Zeiten sind die der
RTX 5060 Ti; eine echte Karte braucht länger, grob im Verhältnis der Rechenleistung: eine RX 580 etwa viermal so lange,
eine RX 5700 XT oder Vega 64 etwa doppelt so lange (geschätzt).

<details>
<summary>Die Tests im Einzelnen</summary>

1. **Fehler aus #6 nachgestellt:** Wan 2.1 1.3B mit den Grenzen einer RX 580, einmal ohne Flash Attention (wie beim
   Melder), einmal mit der Korrektur.
2. **SDXL** in 1024 × 1024 und mit zweitem Durchgang (1344 × 768), jeweils ohne und mit Flash Attention.
3. **Neue Modelle:** Z-Image Turbo, FLUX.2 Klein 4B und FLUX 3 Klein in 1024 × 1024, die FLUX-Modelle auch mit einem
   Referenzbild (der Fischer aus dem Z-Image-Bild in einer neuen Szene); Wan 2.2 TI2V 5B mit Startbild.
4. **Messreihe je Klasse:** Polaris 8 GB und 4 GB (ohne FP16), RX 5000/Vega 8 GB, 6 GB und 4 GB (mit FP16); bei
   Video 8 Schritte, auf 30 hochgerechnet.
5. **Die App selbst, offline:** 31 Prüfungen auf einer simulierten RX 580 und auf NVIDIA: welche Modelle sichtbar,
   empfohlen und vorgewählt sind, ihre Fähigkeiten, die Aufrufe von stable-diffusion.cpp, dass Restaurieren und
   „Gesicht nachrechnen“ diese Modelle nie nehmen, und die Meldung, wenn die Vulkan-Engine fehlt.
6. **Startschalter aus #5:** sechs Kartenlagen (eine und zwei Radeons, ohne HIP-Nummer, CPU-Betrieb, NVIDIA,
   Simulation); ComfyUI 0.50.0 nimmt `--disable-pinned-memory` an.

</details>

## Ergebnisse

- **Der Fehler aus #6:** Ohne Flash Attention legte stable-diffusion.cpp 9,3 GB Rechenpuffer in den Arbeitsspeicher,
  die GPU lief mit 0–4 %, und in 8 Minuten wurde kein Schritt fertig. Mit der Korrektur: 670 MB Puffer auf der Karte,
  GPU 99 %, 2 s Video in 16 min.
- **Alles passt:** Jedes empfohlene Modell lief auf jeder Klasse ganz auf der Karte, auch mit 4 GB. Ist der Speicher
  knapp, lässt stable-diffusion.cpp die Gewichte im Arbeitsspeicher und holt sie je Schritt auf die Karte; bei den
  schnellen Modellen mit 4 bis 8 Schritten kostet das kaum Zeit.
- **SDXL** passt auch ohne Flash Attention, mit ihr ist es 9–15 % schneller.
- **Am schnellsten** ist FLUX.2 Klein 4B: ein Bild in rund 20 s, mit Referenzbild in 32–38 s.
- **Video mit Ton:** Auch LTX-2.5 läuft über Vulkan. Mit den Grenzen einer RX 580 brauchten 2 Sekunden in 832 × 480 mit Ton 2,5 min, Wan 2.2 TI2V 10 min ohne Ton. Es braucht rund 26 GB Arbeitsspeicher, und sein Text-Encoder kommt aus einem gesperrten Repo auf Hugging Face ([Anleitung](HUGGINGFACE.md)).
- **LTX-2.5 folgt dem Prompt seit 1.9.9 besser:** Mit stable-diffusion.cpp master-1247 (es skaliert unter anderem die
  Zeitschritte der Attention zwischen Bild und Ton richtig) ergaben derselbe Prompt und Seed einen roten Fuchs, der durch
  den Schnee trabt, statt eines kojotenartigen Tiers mit kleinen Füchsen drumherum; im Ton sind jetzt einzelne Knirscher
  im Takt der Schritte und ein Ruf, vorher vor allem Rauschen (im Spektrogramm gesehen). Alle anderen Modelle geben
  pixelgleich dieselben Bilder wie vorher und sind gleich schnell oder schneller.

  ![LTX-2.5 über Vulkan, gleicher Prompt und Seed: vorher ein kojotenartiges Tier mit kleinen Füchsen, jetzt ein roter Fuchs](../images/ltx-vulkan-1247-de.jpg)

Zeiten auf der RTX 5060 Ti mit den Grenzen der Klasse, je Auftrag samt Start des Programms, Bilder in 1024 × 1024,
Video 2 s in 832 × 480:

| Modell | Polaris 8 GB (RX 580) | RX 5000/Vega 8 GB | 6 GB (RX 5600 XT) | 4 GB (RX 5500 XT, 6500 XT) | Polaris 4 GB |
|---|---|---|---|---|---|
| FLUX.2 Klein 4B | 22 s | 21 s | 18 s | 19 s | 22 s |
| mit Referenzbild | 40 s | 32 s | – | – | – |
| Z-Image Turbo | 60 s | 46 s | 43 s | 54 s | 61 s |
| FLUX 3 Klein | 92 s | 65 s | – | – | – |
| mit Referenzbild | 4 min | – | – | – | – |
| SDXL (28 Schritte) | 60 s | 60 s | 66 s | 65 s | – |
| Wan 2.1 T2V 1.3B (33 Bilder, 16 fps) | 16 min | 14 min | 13,5 min | 13,5 min | 20,5 min |
| Wan 2.2 TI2V 5B mit Startbild (49 Bilder, 24 fps) | 10 min | 12 min | 11,5 min | 11,5 min | – |
| LTX-2.5 mit Ton (49 Bilder, 24 fps) | 2,5 min | 2 min | – | – | – |

– nicht gemessen. Mit FP16 (RX 5000, Vega, RX 6500) entfällt beim Video rund die Hälfte der Zeit aufs Dekodieren
(siehe „Was noch besser werden kann“); Wan 2.2 TI2V ist deshalb mit den Grenzen einer RX 580 am schnellsten. Auf
kleineren Karten lässt stable-diffusion.cpp das Modell im Arbeitsspeicher und holt es je Schritt auf die Karte; bei 4 bis
8 Schritten kostet das kaum Zeit, bei Video auf Polaris mit 4 GB rund ein Viertel mehr.

![Dieselben Grenzen wie eine RX 580: SDXL, Z-Image Turbo, FLUX.2 Klein 4B und FLUX 3 Klein, die FLUX-Modelle auch mit Referenzbild, und Wan 2.2 TI2V 5B](../images/cards-compare-de.jpg)

<details>
<summary>Messwerte je Lauf</summary>

Video mit 8 Schritten gemessen und auf 30 hochgerechnet, außer Polaris 8 GB (voll). „Modell liegt“: wo stable-diffusion.cpp die Gewichte des Diffusionsmodells hielt; Grafikspeicher: höchster Wert des Prozesses; GPU-Last: Mittel über den Lauf.

| Klasse | Modell | Schritte | gesamt | je Schritt | Dekodieren | Modell liegt | Grafikspeicher | GPU-Last |
|---|---|---|---|---|---|---|---|---|
| Polaris 8 GB | SDXL | 28 | 60 s | 1,9 s | 4 s | Arbeitsspeicher | 5,7 GB | 83 % |
| Polaris 8 GB | FLUX.2 Klein 4B | 4 | 22 s | 4,2 s | 2 s | Karte | 7,2 GB | 76 % |
| Polaris 8 GB | FLUX.2 Klein 4B + Referenz | 4 | 40 s | 8,4 s | 2 s | Karte | 7,2 GB | 88 % |
| Polaris 8 GB | Z-Image Turbo | 8 | 60 s | 6,5 s | 2 s | Karte | 6,8 GB | 82 % |
| Polaris 8 GB | FLUX 3 Klein | 16 | 92 s | 5,5 s | 2 s | Karte | 4,5 GB | 95 % |
| Polaris 8 GB | FLUX 3 Klein + Referenz | 16 | 236 s | 14,4 s | 2 s | Karte | 6,4 GB | 98 % |
| Polaris 8 GB | Wan 2.1 1.3B | 30 | 975 s | 30,5 s | 51 s | Karte | 4,7 GB | 94 % |
| Polaris 8 GB | Wan 2.2 TI2V 5B | 30 | 589 s | 16,0 s | 94 s | Arbeitsspeicher | 6,5 GB | 96 % |
| Polaris 8 GB | LTX-2.5 mit Ton | 8 | 147 s | 10,6 s | 7 s | Arbeitsspeicher | 7,2 GB | – |
| RX 5000/Vega 8 GB | SDXL | 28 | 60 s | 1,7 s | 6 s | Arbeitsspeicher | 6,2 GB | 71 % |
| RX 5000/Vega 8 GB | FLUX.2 Klein 4B | 4 | 21 s | 3,4 s | 3 s | Karte | 5,2 GB | 64 % |
| RX 5000/Vega 8 GB | FLUX.2 Klein 4B + Referenz | 4 | 32 s | 6,3 s | 3 s | Karte | 6,0 GB | 87 % |
| RX 5000/Vega 8 GB | Z-Image Turbo | 8 | 46 s | 4,9 s | 3 s | Karte | 4,5 GB | 85 % |
| RX 5000/Vega 8 GB | FLUX 3 Klein | 16 | 65 s | 3,7 s | 3 s | Karte | 3,9 GB | 93 % |
| RX 5000/Vega 8 GB | Wan 2.1 1.3B | 8 | 388 s (→ 30 Schritte ≈ 14,2 min) | 21,1 s | 206 s | Karte | 6,8 GB | 93 % |
| RX 5000/Vega 8 GB | Wan 2.2 TI2V 5B | 8 | 478 s (→ 30 Schritte ≈ 11,9 min) | 10,7 s | 375 s | Arbeitsspeicher | 6,4 GB | 94 % |
| RX 5000/Vega 8 GB | LTX-2.5 mit Ton | 8 | 125 s | 7,6 s | 7 s | Arbeitsspeicher | 7,4 GB | – |
| 6 GB | FLUX.2 Klein 4B | 4 | 18 s | 2,9 s | 3 s | Arbeitsspeicher | 5,2 GB | 78 % |
| 6 GB | Z-Image Turbo | 8 | 43 s | 4,6 s | 3 s | Arbeitsspeicher | 4,5 GB | 92 % |
| 6 GB | SDXL | 28 | 66 s | 2,1 s | 4 s | Arbeitsspeicher | 5,3 GB | 76 % |
| 6 GB | Wan 2.1 1.3B | 8 | 371 s (→ 30 Schritte ≈ 13,6 min) | 20,2 s | 197 s | Arbeitsspeicher | 5,6 GB | 92 % |
| 6 GB | Wan 2.2 TI2V 5B | 8 | 444 s (→ 30 Schritte ≈ 11,3 min) | 10,7 s | 344 s | Arbeitsspeicher | 5,6 GB | 95 % |
| 4 GB | FLUX.2 Klein 4B | 4 | 19 s | 3,2 s | 3 s | Arbeitsspeicher | 3,8 GB | 71 % |
| 4 GB | Z-Image Turbo | 8 | 54 s | 6,0 s | 3 s | Arbeitsspeicher | 3,8 GB | 82 % |
| 4 GB | SDXL | 28 | 65 s | 2,1 s | 3 s | Arbeitsspeicher | 3,9 GB | 77 % |
| 4 GB | Wan 2.1 1.3B | 8 | 368 s (→ 30 Schritte ≈ 13,6 min) | 20,3 s | 194 s | Arbeitsspeicher | 3,8 GB | 94 % |
| 4 GB | Wan 2.2 TI2V 5B | 8 | 429 s (→ 30 Schritte ≈ 11,4 min) | 11,7 s | 321 s | Arbeitsspeicher | 3,9 GB | 93 % |
| Polaris 4 GB | FLUX.2 Klein 4B | 4 | 22 s | 4,3 s | 2 s | Arbeitsspeicher | 3,9 GB | 74 % |
| Polaris 4 GB | Z-Image Turbo | 8 | 61 s | 7,0 s | 2 s | Arbeitsspeicher | 3,8 GB | 84 % |
| Polaris 4 GB | Wan 2.1 1.3B | 8 | 546 s (→ 30 Schritte ≈ 20,4 min) | 30,9 s | 287 s | Arbeitsspeicher | 3,7 GB | 96 % |

</details>

## Was noch besser werden kann

Diese Punkte kamen bei den Tests heraus. Die meisten sind inzwischen gelöst, der Rest folgt.

| Punkt | Stand |
|---|---|
| Video-Dekodieren mit FP16 (RX 5000, Vega) 3- bis 6-mal langsamer: die schnelle Faltung von stable-diffusion.cpp fällt dort durch ihre eigene Prüfung, es nimmt einen langsameren Weg | gelöst: NVAI-open schaltet die schnelle Faltung für Video jetzt ein. Mit den Grenzen einer RX 5000 dauerte das Dekodieren 48 statt 201 s, das Bild blieb gleich (PSNR 44 dB). Zeigt eine echte Karte kaputte Bilder, bitte melden |
| Wan 2.2 TI2V macht bewegte Figuren unscharf, auch bei ruhiger Bewegung (832 × 480) | gelöst: Es rechnet jetzt mit Flow-Shift 8 wie ComfyUIs Vorlage, ein laufender Hund blieb scharf (mit dem alten Wert 3 verschmierten die Beine). Das trainierte Format 1280 × 704 wirkt etwas natürlicher, braucht aber die 2,6-fache Zeit |
| Z-Image Turbo schneidet Köpfe an | gelöst: den Bildausschnitt nennen und Platz über dem Kopf verlangen („medium shot from the waist up, his whole head inside the frame with space above it“). Damit war der Kopf in 4 von 4 Bildern ganz drin, ohne in keinem; das Hochformat allein half nicht. Der Tipp steht unter der Modellwahl |
| FLUX 3 Klein mit Referenzbild braucht 4 min | vorerst nicht möglich: stable-diffusion.cpp bringt jede Referenz selbst auf rund 1 MP, auch eine kleinere, und anders einstellen lässt sich das dort nicht mehr. Die schnelle Wahl mit Referenzbild bleibt FLUX.2 Klein 4B (40 s) |
| SDXL mit fester Flash Attention (9–15 % schneller) | wartet auf Werte einer echten Radeon |
| Text-Encoder für Wan belegt 6,4 GB Arbeitsspeicher | gelöst: Wan 2.2 TI2V lädt ihn jetzt als GGUF (Q4_K_M, 3,7 GB), und Wan 2.1 nimmt ihn mit, sobald er da ist. Im Test mit Wan 2.1 sank der Arbeitsspeicher bei gleicher Zeit von 7,2 auf 4,4 GB, die Videos waren gleich gut |
| Karten mit 4 GB holen die Gewichte je Schritt aus dem Arbeitsspeicher | nicht nötig: Laut den Messungen oben verlieren sie kaum Zeit (FLUX.2 Klein 4B 19 statt 21 s, Wan 2.1 13,6 statt 14,2 min) |
| Radeons mit ROCm und 8 GB (RX 6600, RX 7600): die INT8-Modelle passen nicht in den Grafikspeicher | gelöst: Sie bekommen zusätzlich die GGUF-Modelle, die über Vulkan rechnen; alles andere bleibt bei ROCm |
| Restaurieren, „Gesicht nachrechnen“, Masken und Erweitern mit den neuen Modellen | geplant |
| Zeitschätzung auf diesen Karten erst nach dem ersten eigenen Lauf | gelöst: eine grobe Zeit aus den Messungen oben, umgerechnet mit der Rechenleistung der Karte, bis eigene Läufe zählen |
| RX 9060 XT mit ROCm, gemessen von einem Tester (NVAI-open 1.8.1, INT8-Attention an): LTX-2.5 in 1280 × 704, 5 s mit Ton, 409 s je Auftrag (in ComfyUI 349 s: Abtasten rund 73 s, Dekodieren rund 212 s); Wan 2.2 A14B in 1280 × 720, 5 s, 489 s; kein Absturz | seit 1.8.3 rechnen die Zeitschätzungen für diese Karte mit diesen Werten (vorher LTX-2.5 235 s, Wan rund 890 s) |
| Dekodieren von LTX-2.5 braucht auf RDNA 4 die halbe Zeit des Auftrags: ComfyUIs Prüfung der Flash Attention scheitert dort, der Diffusions-Decoder nimmt eine langsamere Attention | seit 1.18.0 mit [eigenen Rechenkernen](#eigene-rechenkerne-radeon), die ohne diese Attention auskommen; auf einer Radeon noch nicht gemessen, Werte sind willkommen |
| Stimmen aus einer Aufnahme (Chatterbox) und fast der ganze Bereich „Audio“ brechen auf einer Radeon mit ROCm ab: `miopenStatusUnknownError` oder `hipErrorInvalidValue` | gelöst in 1.9.10: Diese Teile rechnen jetzt ohne MIOpen, und ohne Flash-Attention, wo sie scheitert. Kann eine Karte trotzdem einen Schritt nicht, rechnet der Prozessor die Stimme (20–30 s je Take statt rund 5 s auf einer RTX 5060 Ti). Messwerte einer Radeon sind willkommen |
| INT8-Attention auf einer Radeon: kein Beleg, dass der Kern lief | gelöst in 1.8.3: Jedes Ergebnis zählt die Aufrufe des Kerns (`int8_attention_check`); scheitert er, rechnet der Auftrag mit PyTorch-Attention weiter und nennt den Grund |
| 1080p auf einer Radeon mit 16 GB | noch nicht sicher (ein Lauf brachte Windows bei 66 % zum Absturz, der Rechner war damals übertaktet); wer es versucht: Schnell dekodieren, Standard statt DFR, höchstens 4 s, vorher alles speichern |
| Ein Video über Vulkan bekam 7 GB Grafikspeicher, auch auf einer Karte mit 32 GB | gelöst in 1.9.15: Die Grenze richtet sich nach dem freien Speicher und lässt sich von Hand setzen ([Grafikspeicher über Vulkan](#grafikspeicher-über-vulkan)) |
| LTX-2.5 mit Ton brach über Vulkan ganz am Ende mit „WebM audio encoding requires FFmpeg“ ab (1.9.9 bis 1.9.14, auf Rechnern ohne `ffmpeg`) | gelöst in 1.9.15: NVAI-open speichert das Video selbst. Bis zum Update hilft es, ffmpeg zu installieren |
| Intel Arc: Der schnelle Attention-Kern der Engine für Intel geht nur mit einer Maske, Bild- und Videomodelle rechnen ohne, deshalb läuft die Attention über einen langsamen allgemeinen Kern | offen: Das muss die Engine lösen. PyTorch für Intel (XPU) wäre schneller, ist aber noch nicht eingebaut |
| Echte Karten: RX 580, RX 5700 XT, RX 9060 XT, Intel Arc | Berichte willkommen, am einfachsten mit „Problem melden“ in der App |

Zwei der gelösten Punkte, vorher und nachher (Grenzen einer RX 580 auf der RTX 5060 Ti):

![Wan 2.2 TI2V über Vulkan, derselbe laufende Hund: Flow-Shift 3 bis 1.4.0, Flow-Shift 8 seit 1.5.0](../images/ti2v-shift-de.jpg)

![Z-Image Turbo: ohne Bildausschnitt ist der Kopf angeschnitten, mit Bildausschnitt und Platz über dem Kopf ganz](../images/zimage-framing-de.jpg)
