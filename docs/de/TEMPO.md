[English](../PERFORMANCE.md) · **Deutsch**

# Was NVAI-open schnell macht

Wohin die Sekunden eines Clips gehen, was jede Möglichkeit bringt, was sie mit dem Bild macht, und was ausprobiert und verworfen wurde. Die Zahlen
stammen von einem Rechner, für deinen sind es also Verhältnisse. Wer eigene ComfyUI-Abläufe baut, findet hier alles, um es nachzumachen.

**Testrechner:** Core i7-14700K, 64 GB DDR4-3200, GeForce RTX 5060 Ti 16 GB (PCIe 5.0 x8), GeForce RTX 4060 8 GB (PCIe 4.0 x4), Windows 11,
Treiber 621.47, ComfyUI 0.50.0, PyTorch 2.14.1 mit CUDA 13.0, comfy-kitchen 0.2.45, Triton 3.8.0.

Auf dieser Seite: [Auf einen Blick](#auf-einen-blick) · [Der Aufwand dahinter](#der-aufwand-dahinter) · [Wohin die Zeit geht](#wohin-die-zeit-geht) ·
[Was eingebaut ist](#was-eingebaut-ist) · [Zwei Grafikkarten](#zwei-grafikkarten) · [Ausprobiert und verworfen](#ausprobiert-und-verworfen) ·
[Was als Nächstes käme](#was-als-nächstes-käme) · [Selbst nachprüfen](#selbst-nachprüfen)

## Auf einen Blick

LTX-2.5 mit Ton, 5 Sekunden, RTX 5060 Ti, jedes Mal in voller Qualität:

| | vorher (1.15.0) | jetzt |
|---|---|---|
| 1920 × 1088, „Höchste Qualität (DFR)“, erster Clip mit Laden | 221 s | **131 s** |
| jeder weitere Clip | 188 s | **107 s** |
| 1280 × 704, jeder weitere Clip | 58 s | **36 s** |
| vier Clips in 1080p nacheinander | 13:05 min | **7:31 min** |
| vier Clips in 1080p, eine RTX 4060 hilft | 9:17 min | **6:18 min** |
| RTX 4060 (8 GB) allein, 1280 × 704, W4A8-Datei, erster Clip mit Laden | 128 s | **88 s**, jeder weitere 64 s |

Woher es kommt:

| Möglichkeit | Was sie bringt | Was sie mit dem Bild macht | Wo sie geht |
|---|---|---|---|
| [Neuer Decoder für LTX-2.5](#der-decoder-von-ltx-25) | 1080p, 5 s: 69 → **23 s** (RTX 5060 Ti), 131 → **44 s** (RTX 4060) | nichts Sichtbares: so nah am exakten Ergebnis wie vorher | NVIDIA ab RTX 30, gemessen auf RTX 4060 und RTX 5060 Ti; Radeon RX 7000 und 9000 [experimentell, ungemessen](#kerne-auf-radeons) |
| [Neue Blöcke für LTX-2.5](#die-blöcke-von-ltx-25) | jeder Schritt in 1080p rund 17 % kürzer | gleiche Genauigkeit; derselbe Seed zeigt dieselbe Szene mit anderen Einzelheiten | NVIDIA ab RTX 30; 7 bis 8 % mit den W4A8- und INT8-Dateien der RTX 30 und 40; Radeon RX 7000 und 9000 [experimentell, ungemessen](#kerne-auf-radeons) |
| [LoRA neben den Gewichten](#eine-lora-neben-den-gewichten) | ein Schritt mit DFR 38 % kürzer, zwischen den Stufen wird nichts neu geladen | näher am exakten Ergebnis | NVIDIA ab RTX 30; 21 bis 30 % mit den W4A8- und INT8-Dateien |
| [Längere Clips im selben Speicher](#längere-clips-im-selben-speicher) | 1080p am Stück: rund 8,5 → **20 s** mit 16 GB, nicht möglich → **10 s** mit 8 GB | nichts | NVIDIA ab RTX 30 |
| [Führungsbilder voll in der Attention](#führungsbilder-voll-in-der-attention) | Endbild und Schleife, 1080p, 5 s: 193 → **111 s**; 48 Bilder je Sekunde: 586 → **269 s** | beide Bilder werden etwas genauer getroffen | jede Karte, am meisten ab RTX 30 |
| [Neue Blöcke für die Bildmodelle](#die-blöcke-der-bildmodelle) | ein Bild: Qwen-Image-2512 169 → **112 s**, Krea 2 Turbo 15,3 → **10,5 s**, FLUX 3 Klein 9,5 → **7,5 s** | gleich genau; derselbe Seed ergibt ein anderes Bild derselben Szene | NVIDIA ab RTX 30; am meisten auf RTX 50 (NVFP4) |
| [Speichern in einem Zug](#speichern) | 7,8 → **3,4 s** je Clip in 1080p | nichts: Die Dateien sind Byte für Byte gleich | jedes Videomodell, jede Karte |
| [Kein Warten zwischen zwei Clips](#zwischen-zwei-clips) | die Karte steht 1,0 statt 11,4 s | nichts | jede Karte |
| [Spark-Attention](#attention) | LTX-2.5 in 1080p, 5 s, DFR: 249 → 217 s; bei längeren Clips mehr | feinste Einzelheiten können abweichen | ab RTX 30 |
| [INT8-Attention](#attention) | LTX-2.5 in 1080p, 5 s: 209 → 159 s, mit DFR 786 → 251 s | nichts Sichtbares | ab RTX 20 |
| [Schritt-Cache für MiniMax H3](#attention) | mit Spark zusammen rund die halbe Zeit | in der Voreinstellung nichts Sichtbares | ab RTX 30 |
| [Zweite Karte](#zwei-grafikkarten) | vier LTX-2.5-Clips in 1080p: 7:31 → **6:18 min** | nichts | zwei NVIDIA-Karten |

Alles davon schaltet sich dort, wo es geht, von selbst ein. Ob die eigenen Rechenkerne rechnen, ist seit 1.19.0 zu sehen: „Triton“ steht neben dem
laufenden Schritt, und am fertigen Clip oder Bild steht, womit es gerechnet ist.

## Der Aufwand dahinter

Für diese Seite wurde jede Sekunde eines Clips zerlegt, bis auf Schritte von wenigen Tausendstelsekunden, und was ohne Not Zeit kostete, neu geschrieben:

- **22 eigene Rechenkerne**, rund 2.400 Zeilen, jeder gegen eine exakte Rechnung in FP32 geprüft, zusammen **356 Einzelprüfungen**. Einer davon rechnete bei bestimmten Kachelgrößen Unsinn, ohne jede Fehlermeldung: ein Fehler in Triton 3.8. Ein anderer bestand jede Prüfung und lief beim ersten echten Bild über. Deshalb
  prüft auch deine Installation den Decoder und den ersten Block jeder Art gegen ComfyUI, bevor sie dem neuen Weg vertraut.
- **246 Clips und 225 Bilder** allein für die Messungen, 11,8 Stunden Rechenzeit.
- **14 Wege zu einem Clip und 17 Wege zu einem Bild**, jeder alt und neu gerechnet und Bild für Bild verglichen.
- **Sechs Modelle** Schritt für Schritt vermessen. Was nichts brachte, steht [weiter unten](#ausprobiert-und-verworfen).

## Wohin die Zeit geht

### In einem Clip mit LTX-2.5

Ein weiterer Clip in einer Reihe, 1920 × 1088, 121 Bilder mit Ton, DFR:

| Schritt | vorher | jetzt |
|---|---|---|
| erste Stufe, 8 Schritte in halber Größe | 33 s | **30 s** |
| zweite Stufe, 3 Schritte in voller Größe mit der Detail-LoRA | 70 s | **50 s** |
| Dekodieren | 70 s | **25 s** |
| Speichern und alles zwischen zwei Clips | 9 s | **3 s**, der nächste Clip rechnet dabei schon |

Ist der Prompt neu, kommen rund 4 s fürs Einlesen dazu. Vorher waren es rund 7: Der Negativprompt wurde mit eingelesen, obwohl LTX-2.5 ihn gar nicht benutzt (es rechnet mit
CFG 1).

Die zweite Stufe rechnet 51.000 Punkte auf einmal und braucht die meiste Zeit. In den Blöcken gehen jetzt drei Viertel der Zeit in Matrizen und Attention, also in das, was die Karte
wirklich rechnen muss. Viel ist dort ohne ein kleineres Modell nicht mehr zu holen.

### In den anderen Modellen

Von jedem Modell wurde ein Block Schritt für Schritt vermessen (RTX 5060 Ti). So zeigt sich, wo eigene Kerne lohnen: dort, wo viel Zeit zwischen den Matrizen liegt.

| Modell | Matrizen | Attention | Schritte dazwischen | was eigene Kerne bringen |
|---|---|---|---|---|
| Qwen-Image-2512, 1328 × 1328 (NVFP4) | 18 % | 46 % | 35 % | [eingebaut](#die-blöcke-der-bildmodelle): 34 % weniger Zeit |
| FLUX 3 Klein, 1024 × 1024 (NVFP4) | 30 % | 48 % | 22 % | eingebaut: 21 % weniger Zeit |
| Krea 2 Turbo, 1024 × 1024 (NVFP4) | 61 %, das meiste nach Wahl der Hersteller in voller Genauigkeit | 15 % | 24 % | eingebaut: 31 % weniger Zeit |
| MOSS-Image, 1024 × 1024 (INT8) | 68 % | 20 % | 12 % | wenig |
| MiniMax H3, erster Durchgang (INT8) | 62 % | 30 % | 8 % | wenig, ComfyUI hat diese Schritte schon zusammengefasst |
| MiniMax H3, zweiter Durchgang (INT8) | 42 % | 36 % | 22 %, davon 17 % für das Einrechnen der Refiner-LoRA | 2 bis 3 % eines Clips |

Ein Clip mit MiniMax H3 in „Bestes Bild“ (5,2 s, 322 s) verteilt sich so: erster Durchgang 162 s, zweiter 91 s, Dekodieren 39 s, Startbild, Vergrößern, Laden und Speichern 30 s. Sein Decoder
ist ein großes Netz, dessen Zeit zu fast 90 % in Matrizen und Attention geht.

## Was eingebaut ist

### Der Decoder von LTX-2.5

LTX-2.5 hat einen Decoder, der wie ein kleines Diffusionsmodell arbeitet. Seine letzte Stufe betrachtet 16 Millionen Punkte, jeden mit seinen 11 × 11 × 11 Nachbarn,
und brauchte 95 % der Zeit beim Dekodieren. ComfyUI rechnet sie Punkt für Punkt über allgemeine Bausteine, die jedes Zwischenergebnis in den
Grafikspeicher schreiben und wieder lesen.

NVAI-open bringt für diese Stufe eigene Rechenkerne mit, geschrieben in [Triton](https://github.com/triton-lang/triton). Wie sie Schritt für Schritt arbeiten,
mit Code, und wie du sie in einem ComfyUI ohne NVAI-open benutzt, steht in der [technischen Anleitung](RECHENKERNE.md). Kurz:

- Eine Gruppe von 4 × 4 × 4 Punkten teilt sich einen Kasten von Nachbarn. Das meiste wird so einmal gelesen statt 64-mal.
- Die Matrizen werden in FP16 aufsummiert, das rechnen GeForce-Karten doppelt so schnell wie FP32-Summen.
- Zwischenergebnisse bleiben in den Registern der Karte, statt durch ihren Speicher zu gehen.
- Queries, Keys und Values liegen immer nur für acht Bilder bereit. Das halbiert den Speicher, die Kacheln dürfen größer sein, und mit weniger Kacheln wird an
  den Rändern weniger doppelt gerechnet.

| 1920 × 1088, 121 Bilder | ComfyUI | neu | Grafikspeicher |
|---|---|---|---|
| RTX 5060 Ti | 69,1 s | **23,4 s** | 12,8 GB |
| RTX 4060 | 130,5 s | **44,1 s** | 6,3 GB |

Seit 1.18.0 arbeitet der einfachste der vier Kerne in größeren Stücken. Im direkten Vergleich spart das noch einmal 2 bis 5 % (RTX 5060 Ti 24,7 → 23,5 s, RTX 4060 45,2 → 44,1 s,
ein anderer Prüfstand als in der Tabelle), und die Bilder sind bitgleich.

**Genauigkeit:** Verglichen mit einer exakten Rechnung in FP32 an drei Stücken eines Clips kommt ComfyUIs Weg auf 62,3, 64,0 und 63,4 dB, der neue auf 63,3, 64,0 und
64,3 dB. Der größte Unterschied in einem Farbwert ist 3 von 255.

Beim ersten Clip nach einem Start dekodiert NVAI-open einen kleinen Ausschnitt auf beiden Wegen und vergleicht. Stimmen sie nicht auf mindestens 45 dB überein oder geht etwas
schief, rechnet ComfyUIs Weg. Das kostet unter einer Sekunde.

Der allererste Clip nach einem Start braucht rund 3 s länger, weil Triton die Kerne dann übersetzt. „Schnell dekodieren“ (der kleinere
Faltungs-Decoder, 19 s) ist kaum noch schneller, auf einer NVIDIA-Karte gibt es dafür also wenig Grund.

### Die Blöcke von LTX-2.5

LTX-2.5 besteht aus 48 Blöcken. Auf einer RTX 50 rechnet das Modell in NVFP4, einem 4-Bit-Format, und die Matrizen selbst sind schnell. Ein
Blick in einen Block (51.000 Punkte) zeigte: Nur gut die Hälfte der Zeit ging in Matrizen und Attention. Der Rest ging in kleine Schritte dazwischen:
normieren, skalieren, verschieben, aktivieren, nach 4 Bit wandeln, mit einem Tor malnehmen. Jeder davon liest 400 MB aus dem Grafikspeicher
und schreibt 400 MB zurück.

Die neuen Kerne erledigen jede Gruppe solcher Schritte in einem Durchgang:

| Schritt in einem Block | ComfyUI | neu |
|---|---|---|
| Ergebnis mal Tor addieren und die Größe für die nächste Normierung messen | 8,0 ms | 3,2 ms |
| normieren, skalieren, verschieben, nach NVFP4 wandeln | 8,3 ms | 1,4 ms |
| aktivieren (GELU) und nach NVFP4 wandeln | 31,7 ms | 5,5 ms |
| Tor je Kopf und nach NVFP4 wandeln | 6,8 ms | 1,5 ms |
| Queries und Keys normieren und drehen | 6,4 ms | 2,2 ms |
| 16-Bit-Matrix 4096 × 4096 (die letzten sechs Blöcke) | 36,3 ms | 25,1 ms, und genauer |

| Ganzer Block, 51.000 Punkte | ComfyUI | neu | höchster Speicherbedarf |
|---|---|---|---|
| NVFP4-Block | 329 ms | **250 ms** | 5,2 → 1,8 GB |
| 16-Bit-Block | 799 ms | **586 ms** | 4,3 → 2,2 GB |

RTX 30 und 40 rechnen LTX-2.5 aus der W4A8- oder der INT8-Datei. Dort rechnet weiter ComfyUI die Matrizen, und die eigenen Kerne machen alles drum herum:

| Ein Block auf der RTX 4060, 14.280 Punkte (720p) | ComfyUI | neu | mit der Detail-LoRA: ComfyUI | neu |
|---|---|---|---|---|
| W4A8-Datei | 145 ms | **133 ms** | 206 ms | **144 ms** |
| INT8-Datei | 145 ms | **132 ms** | 179 ms | **140 ms** |

**Genauigkeit:** Gegen eine exakte Rechnung gemessen haben beide Wege denselben Fehler (9,97 dB beim Bild, 19,4 dB beim Ton; die Grenze setzt das 4-Bit-Format selbst).
**Derselbe Seed** gibt dieselbe Szene, aber Einzelheiten wie eine Falte oder ein Pfosten im Hintergrund können anders aussehen als in Clips aus 1.15.0. Bei
Updates von ComfyUI passiert das hin und wieder auch. Zwei Clips mit demselben Seed sind auf demselben Rechner gleich, auch der erste nach einem Start. Anfangs war er es nicht:
Die sparsame Attention skaliert ihre Zahlen nach dem, was sie im Aufruf davor gemessen hat, und beim allerersten Clip war das die Selbstprüfung. Jetzt misst jeder Aufruf selbst, das kostet keine Zeit.

Bevor der neue Weg übernimmt, lässt NVAI-open den ersten Block jeder Art auch durch ComfyUI laufen und vergleicht. Passen die Ergebnisse nicht zusammen oder geht ein
Kern schief, rechnet ComfyUI alles wie bisher, und das Protokoll nennt den Grund. Unter 6.000 Punkten (die erste Stufe in 720p) ist ComfyUIs Weg genauso schnell, dort bleibt er.

### Kerne auf Radeons

Seit 1.18.0 gibt es den Decoder und die Blöcke auch für Radeon RX 7000 und RX 9000, experimentell. Eine Radeon habe ich nicht: Jeder Kern ist für diese Karten übersetzt
und in einem Emulator nachgerechnet (mindestens 67 dB an der genauen Rechnung), der ganze Ablauf lief auf einer RTX 5060 Ti. Wie schnell sie
dort sind, weiß noch niemand. Zwei Dinge sind anders als auf einer GeForce:

- Eine Rechengruppe hat 64 KB gemeinsamen Speicher statt rund 100 KB, und Windows setzt den Grafiktreiber zurück, wenn ein einzelner Start zu lange rechnet. Die Kerne arbeiten
  deshalb in kleineren Stücken und kurzen Starts. Für den Decoder gibt es mehrere Zuschnitte, die Karte nimmt den schnellsten.
- Die Matrizen der Blöcke rechnet weiter ComfyUI, wie auf RTX 30 und 40. Für die Bildmodelle gibt es dort keine eigenen Blöcke: Ihr Gewinn kommt aus NVFP4 und aus FP16-Summen, die
  GeForce-Karten doppelt so schnell rechnen.

Bevor sie rechnen dürfen, prüft die Karte jeden Kern selbst, und der erste Clip misst beide Wege. Ist einer falsch oder nicht schneller, bleibt es bei ComfyUI
([Ablauf und Schalter](KARTEN.md#eigene-rechenkerne-radeon)).

### Längere Clips im selben Speicher

Wie lang ein Clip sein darf, entscheidet der vollste Moment eines Schritts. Ich bin einen ganzen Schritt durchgegangen und habe fünf Stellen gefunden,
die mehr festhielten als nötig:

- **Die Zwischenschicht** ist zwischen ihren beiden Matrizen viermal so breit. Sie nimmt jetzt 16.384 Punkte auf einmal.
- **Die Attention** hielt Abfragen, Schlüssel und Werte aller Punkte zugleich in 16 Bit. Die sparsame Attention bekommt sie jetzt in Stücken von
  4.096 Punkten. ComfyUI hat dafür eine Schnittstelle, sein eigenes LTX-Modell nutzt sie noch nicht.
- **Die Drehung, die dem Modell sagt, wo ein Punkt liegt,** kam als fertige Tabelle: 1,3 GB bei 5 Sekunden, 3 GB bei 12, den ganzen Schritt lang.
  Mein Kern rechnet sie aus Ort und Frequenz selbst aus. Das ist auch schneller, als die Tabelle zu lesen (6,7 → 3,4 ms je Aufruf
  auf der RTX 4060), und genauer (55,6 statt 53,4 dB).
- **Die Ausgangsschicht** brauchte am Ende jedes Schritts 2,3 GB, und der Platz blieb belegt. Sie rechnet in Stücken von 4.096 Punkten.
- **Meine eigene Selbstprüfung** war am schlimmsten. Sie rechnete den ersten Block auf beiden Wegen mit dem ganzen Clip, und ComfyUI merkt sich den
  vollsten Moment eines Schritts und hält so viel Speicher bis zum Ende der Stufe fest. Jetzt prüft sie mit 16.384 Punkten, halb vom Anfang und halb vom
  Ende des Clips, das reicht zum Vergleichen.

| 1920 × 1088, 5 s mit DFR (51.000 Punkte) | ComfyUI | neu |
|---|---|---|
| Vollster Moment in einem NVFP4-Block | 5,2 GB | **1,8 GB** |
| in einem 16-Bit-Block | 4,3 GB | **2,2 GB** |
| in einem W4A8-Block | 4,3 GB | **2,1 GB** |
| Was ComfyUI für die zweite Stufe festhält | 6,0 GB | **2,5 GB** |

Clips, die früher in den Arbeitsspeicher überliefen, rechnen damit am Stück bei voller Geschwindigkeit:

| 1920 × 1088 mit DFR und Ton, am Stück | 16 GB (RTX 5060 Ti) | 8 GB (RTX 4060) |
|---|---|---|
| 5 s | 107 s | 187 s |
| 8 s | 172 s | 300 s |
| 10 s | 224 s | 397 s |
| 12 s | 276 s | zu lang |
| 15 s | 375 s | zu lang |
| 20 s | 547 s | zu lang |

Das sind weitere Clips bei freier Karte. Mit 1,5 GB für andere Programme brauchten 20 Sekunden auf der RTX 5060 Ti samt Laden des Modells 566 s, mit 1,2 GB brauchten 10 Sekunden auf der RTX 4060 418 s. Mit 5 GB gesperrt, wie auf einer Karte mit 12 GB, dauerten 15 Sekunden 398 s. Daher kommen die Grenzen, mit denen NVAI-open jetzt rechnet: 20 Sekunden mit 16 GB, 15 mit 12 GB, 10 mit 8 GB. In Standardqualität braucht ein Clip rund ein Drittel weniger Speicher: 15 Sekunden liefen auch auf der RTX 4060 (479 s).

**Was unterwegs schiefging.** Ein Clip von 15 Sekunden beendete ComfyUIs ganzen Prozess, ohne einen Fehler, den Python hätte abfangen können. Die Ursache
war winzig: ein kleines Objekt, das sich selbst festhielt. So etwas räumt Python irgendwann später weg, und Speicher aus ComfyUIs Plan muss in dem Block
frei werden, der ihn angefordert hat. Wird er es in einem anderen, gilt der Plan als kaputt, und die nächste gewöhnliche Freigabe beendet das Programm.
Vier Tensoren zu 8 MB reichen, um es zu zeigen. Das Objekt hält sich nicht mehr selbst fest, und mein Test sucht nach solchen Ringen.

### Eine LoRA neben den Gewichten

„Höchste Qualität (DFR)“ nutzt in der zweiten Stufe eine LoRA. ComfyUI rechnet eine LoRA in die Gewichte hinein. Passt das Modell nicht ganz auf die
Karte, kommen die Gewichte in jedem Schritt aus dem Arbeitsspeicher, also wiederholt sich auch dieses Hineinrechnen in jedem Schritt: 480 Matrizen von 4 auf
16 Bit, addieren, zurück auf 4 Bit. Und weil die Gewichte sich zwischen den Stufen unterscheiden, wird das Modell dazwischen neu geladen.

NVAI-open lässt die Gewichte in Ruhe und rechnet die LoRA daneben: Ergebnis = Eingang × Gewicht + (Eingang × down) × up.

| Block 10 mit der Detail-LoRA (Rang 32), 51.000 Punkte | Zeit | Abstand zum exakten Ergebnis |
|---|---|---|
| ComfyUI, LoRA in den Gewichten | 465 ms | 9,2 dB |
| neu, LoRA neben den Gewichten | **272 ms** | **10,1 dB** (genauer) |

Genauer ist es, weil die LoRA nicht mehr auf 4 Bit gerundet wird. Deine eigenen LoRAs gehen bis zu einem Rang von zusammen 256 denselben Weg; alles Besondere (DoRA, LoKr, eine LoRA für
nur einen Teil einer Matrix) bleibt bei ComfyUI.

### Die Blöcke der Bildmodelle

Qwen-Image-2512, FLUX 3 und Krea 2 haben für ihre NVFP4-Dateien dieselbe Behandlung bekommen. In einem Block von Qwen-Image brauchten die Matrizen 5 von 29 ms, der Rest ging in die
Attention und über hundert kleine Schritte. Jetzt normiert, skaliert und wandelt je ein Kern in einem Durchgang nach FP4, und die Attention summiert in FP16, was GeForce-Karten doppelt so schnell rechnen.
Krea 2 hat je Block drei Matrizen, die seine Macher unkomprimiert gerechnet haben wollen, die Hälfte seiner Zeit. Sie zählen jetzt je 64 Werte in FP16 zusammen und die Teile in FP32: ein Drittel weniger Zeit, und
näher am exakten Ergebnis als vorher (55 statt 51 dB). Eine RTX 30 oder 40 hat keine Rechenwerke für FP4 und rechnet dieselben Dateien unkomprimiert; dort bekommt jede Matrix diesen Kern.

| Ein Block | RTX 5060 Ti: ComfyUI | neu | Abstand zum exakten Ergebnis, ComfyUI / neu | RTX 4060: ComfyUI | neu |
|---|---|---|---|---|---|
| Qwen-Image-2512, 1328 × 1328 | 28,2 ms | **17,5 ms** | 20,6 / 20,6 dB | 80,2 ms | 59,3 ms |
| Krea 2 Turbo, 1024 × 1024 | 61,1 ms | **39,9 ms** | 24,6 / 24,5 dB | 143,5 ms | 103,0 ms |
| FLUX 3 Klein, 1024 × 1024 | 12,0 ms | **9,5 ms** | 28,9 / 27,7 dB | 46,3 ms | 35,5 ms |

| Ein Bild, RTX 5060 Ti, Modell geladen, Prompt schon gelesen | ComfyUIs Blöcke | neu |
|---|---|---|
| Qwen-Image-2512, 1328 × 1328, 50 Schritte | 169,3 s | **111,8 s** (−34 %) |
| Krea 2 Turbo, 1024 × 1024, 8 Schritte | 15,3 s | **10,5 s** (−31 %) |
| FLUX 3 Klein, 1024 × 1024, 16 Schritte, Prompt schon ausgebaut | 9,5 s | **7,5 s** (−21 %) |

**Derselbe Seed** ergibt ein anderes Bild derselben Szene als in 1.15.0, oft etwas anders angeordnet: Das Runden auf 4 Bit fällt jetzt anders aus, wie nach manchen Updates von ComfyUI auch.
Hände, Gesichter und Schrift waren in allen Paaren gleich gut. LoRAs rechnen auch hier neben den Gewichten. ControlNet, ein Ausgangsbild, zwei Durchgänge und
Vorlagen gehen wie bisher. Unter 2.000 Punkten (etwa 700 × 700 Pixel) rechnen ComfyUIs Blöcke, weil die Karte dort nur auf den Prozessor warten würde.

Bei den INT8-Dateien, die für RTX 20 bis 40 empfohlen sind, rechnet weiter ComfyUI die Matrizen, und ab der RTX 30 machen die eigenen Kerne den Rest. Ein Block auf der RTX 4060 braucht 56 statt 65 ms
(Qwen-Image) und 72 statt 88 ms (Krea 2), gemessen mit im Speicher gewandelten Gewichten. FLUX 3 in INT8 bleibt bei ComfyUIs Blöcken: Dort wird der Eingang mehrerer Matrizen nur einmal gerundet, das ist schneller.

**Was unterwegs schiefging.** FP16 endet bei 65.504, und dreimal lief eine Summe darüber hinaus.

- Im ersten Block von Qwen-Image kann Query mal Key bis 441.000 reichen. Die aufgezeichneten Prüfeingänge kamen nie so weit, das erste echte Bild schon. Der Vergleich mit ComfyUI sah ungültige Zahlen, und ComfyUI
  rechnete das Bild. Jetzt liest der Kern zuerst die größten gelernten Maße und verkleinert die Queries um eine Zweierpotenz.
- Mit einer LoRA für 4 Schritte wurden die Summen neben den Gewichten zu groß, und das erste Bild war schwarz. Die beiden Hälften einer LoRA werden jetzt vorher auf ein gemeinsames Maß gebracht.
- Der dritte Fall kam am Vergleich vorbei, weil der nur den ersten Schritt ansieht: Von 90 Bildern war eines ganz schwarz, zerbrochen in Schritt 49 von 50. Die Werte, die die Attention dort zusammenzählt, reichen bis 18.000, und über einem
  gleichmäßigen Hintergrund zählen Hunderte Punkte gleich viel. Jetzt wird zuerst der größte Wert jedes Kopfes gemessen, und alle schrumpfen um eine Zweierpotenz. Die Eingänge unkomprimierter Matrizen tragen so ein Maß für jedes Stück aus 32 × 128 Werten.

Damit passen diese Summen bei jedem Prompt in FP16, und die Blöcke sind so schnell wie vorher. Ein zweites Netz prüft jeden einzelnen Schritt auf unendliche Zahlen: Gibt es welche, rechnet ComfyUI diesen Schritt noch einmal und den Rest des Bildes oder Clips,
und das nächste beginnt wieder mit den eigenen Blöcken. Der Decoder prüft jede Kachel genauso. Beides habe ich mit absichtlich zerstörten Zahlen ausprobiert.

### Speichern

Jeder Clip wird zweimal geschrieben, als MP4 und als verlustfreie Kopie für den Export im Studio. Das lief nacheinander auf einem Kern: 7,8 s für einen Clip in 1080p.
Jetzt entstehen beide zugleich, und vier Kerne wandeln die Farben um: **3,4 s**. Das MP4 ist Byte für Byte dasselbe wie das von ComfyUI, und die
verlustfreie Kopie enthält dieselben Bildpunkte. Das hilft jedem Videomodell auf jeder Karte.

### Zwischen zwei Clips

Zwischen zwei Clips hatte die Karte 11,4 s nichts zu tun. NVAI-open fragte vor jedem Video erst, ob ein anderes Programm die Karte braucht (4 bis 6 s), fragte dann fünf
Hilfsprogramme nacheinander, ob sie laufen (1,3 s), und wartete, bis der letzte Clip gespeichert war. Jetzt läuft die Frage neben dem Rechnen her, die Hilfsprogramme antworten
alle zugleich, und gespeichert wird, während der nächste Clip schon rechnet: **1,0 s**. Auch jedes Bild beginnt dadurch rund eine Sekunde früher.

### Attention

Das gab es schon vorher, und es schaltet sich von selbst ein:

- **INT8-Attention** (comfy-kitchen, ab RTX 20): LTX-2.5 in 1080p 159 statt 209 s, mit DFR 251 statt 786 s.
- **Spark** lässt Teile der Attention weg, die kaum zählen (ab RTX 30). Es greift ab rund 12.000 Punkten, also in der zweiten Stufe, und spart bei längeren Clips mehr:
  LTX-2.5 mit DFR 217 statt 249 s bei 5 Sekunden; ab 8 Sekunden spart es am meisten, weil volle Attention mit dem Quadrat der Länge wächst.
- **Schritt-Cache** (MiniMax H3): Schritte, die kaum etwas ändern, werden vorhergesagt statt gerechnet, in der Voreinstellung 8 von 20. Mit Spark zusammen braucht ein Clip rund die halbe Zeit.
- **Lightning-LoRAs** für Wan 2.2 und Qwen-Image: 4 Schritte statt 20 bis 50. Bei Qwen-Image nur für Entwürfe, weil feine Konstruktionen darunter leiden.

**Was volle Attention kostet, und wie genau sie ist.** Je ein Aufruf, gemessen auf der RTX 4060. Der Abstand ist der zu einer exakten Rechnung, mehr ist besser:

| Modell und Größe | PyTorch | eigener Kern, Summen in FP16 | INT8 (comfy-kitchen) |
|---|---|---|---|
| Qwen-Image, 7.100 Punkte | 20,1 ms, 52,8 dB | **15,0 ms**, 52,7 dB | 8,6 ms, 40,6 dB |
| FLUX 3, 4.608 Punkte | 8,4 ms, 53,0 dB | **6,2 ms**, 53,0 dB | 3,9 ms, 40,8 dB |
| Krea 2, 4.400 Punkte | 16,1 ms, 51,4 dB | **10,9 ms**, 50,8 dB | 6,7 ms, 38,5 dB |
| SDXL, 4.096 Punkte | 3,0 ms, 50,8 dB | **2,1 ms**, 50,2 dB | 1,5 ms, 38,8 dB |

**Spark oder sol-attn?** ComfyUI 0.50 bietet beides. Gemessen mit MiniMax H3 „Bestes Bild“, 5,2 s mit Startbild, INT8, auf einer RTX 5060 Ti 16 GB mit 64 GB DDR4-3600 und ComfyUI 0.50.0.
Die Zeiten sind nur die Schritte, ohne Laden und Dekodieren:

| Durchgang | Spark, 20 % | sol-attn, tau 1,3 | ohne beides |
|---|---|---|---|
| Erster: 1280 × 704, 20 Schritte mit Schritt-Cache | **167 s**, 11 Schritte gerechnet | 181 s, 13 Schritte gerechnet | nicht gemessen |
| Zweiter: 1920 × 1056, 2 Schritte | 107 s | **96 s** | 174 s |
| Zweiter: Abstand zur vollen Rechnung | **41,0 dB** | 38,1 dB | |

Ein Schritt ist mit sol-attn rund 10 % schneller. Der erste Durchgang dauert trotzdem länger, weil der Schritt-Cache weniger Schritte überspringen kann. Nebeneinander sehen Gesicht, Zähne
und Bart gleich aus. Vorgewählt bleibt deshalb Spark, sol-attn lässt sich weiter wählen (`sparse_attention="sol-attn"`).

**Warum sich Summen in FP16 lohnen.** GeForce-Karten summieren Matrizenprodukte in FP16 doppelt so schnell wie in FP32, und PyTorch nimmt für die Summen immer FP32. Summen in FP16 sind deshalb 1,35-mal so schnell und genauso genau. INT8 ist 2,3-mal so schnell,
aber derselbe Seed ergibt dann ein anderes Bild. Darum ist es für Bilder ein Schalter und nur für Videos vorgewählt, wo man nichts davon sieht.

### Führungsbilder voll in der Attention

Clips mit 48 Bildern je Sekunde, Clips mit Endbild und Schleifen führen fertige Bilder mit. Jedes davon hat eine Stärke, 0,95 oder 0,7. Im [eigenen Ablauf der Modellmacher](https://github.com/Lightricks/LTX-2) sagt
sie nur, wie viel Rauschen ein Führungsbild bekommt, also wie weit es sich noch einfügen darf. ComfyUI schwächt damit zusätzlich die Attention zwischen Clip und Bild. Dafür braucht es eine Maske, und mit einer Maske
rechnen weder Spark noch die INT8-Attention. In 1080p war allein die Maske fast 2 GB groß, und auf der Karte mit 8 GB endete die dritte Stufe mit einem Fehler. Jetzt bleiben die Führungsbilder voll in der
Attention, wie im Original. Beide Spalten mit allem anderen auf dieser Seite, nur die Maske fehlt:

| | mit Maske | jetzt |
|---|---|---|
| 48 B/s, 1080p, 5 s, RTX 5060 Ti | 586 s | **269 s** |
| 48 B/s, 1280 × 704, 4 s, RTX 4060 | 208 s | **149 s** |
| Schleife, 1080p, 5 s, RTX 5060 Ti | 193 s | **111 s** |
| Start- und Endbild, 1280 × 704, 4 s, RTX 4060 | 94 s | **73 s** |

Mit Endbild werden beide Bilder etwas genauer getroffen als vorher (28,4 und 24,5 dB statt 27,9 und 24,1).

**Ein halbes Rezept ist schlechter als keines.** Ab 30 Bildern je Sekunde nennen die Macher dem Modell immer 60, weil es 48 nie gelernt hat: Mit 48 staut es die Bewegung an den Grenzen seiner Blöcke aus je acht
Bildern. Zuerst hatte ich nur das übernommen, und in einer ruhigen Szene wiederholten 30 von 192 Bildern das vorige, wie in einem Film, den jemand auf 60 umgerechnet hat. Weg war das erst mit dem Abtaster der
Macher dazu (Euler Ancestral mit halbem Rauschen): 1 von 192. Jetzt verteilt sich die Bewegung einer Mitfahrt gleichmäßiger auf die Bilder als vorher: Der größte Schritt ist das 1,02-Fache des kleinsten, es war
das 1,12-Fache.

## Zwei Grafikkarten

### Was eine zweite Karte höchstens bringen kann

Zwei Karten arbeiten nie schneller als ihre Rechenleistung zusammen. Die RTX 4060 kommt bei diesen Aufgaben auf 0,53 einer RTX 5060 Ti, also ist hier das 1,5-Fache die
Grenze, und das nur, wenn beide die ganze Zeit zu tun haben. Auch ihr Speicher zählt nicht zusammen: Jede Karte braucht das, womit sie rechnet, im eigenen Speicher.

### Was NVAI-open damit macht

Ein einzelner Clip wird nicht schneller, eine Reihe schon. Die zweite Karte dekodiert fertige Clips, während die erste schon den nächsten rechnet, rechnet Clips von MiniMax H3
ganz, nimmt Bilder und Töne aus der Schlange, hält das Sprachmodell oder spricht die Stimmen (seit 1.17.0). Eine Aufgabe wird auch einzeln schneller: ein Bild von MOSS-Image, auf
beiden Karten zugleich. [Die Schalter und die gemessenen Reihen](KARTEN.md#zwei-nvidia-karten)

| Alles auf einmal in der Schlange | nur RTX 5060 Ti | mit der RTX 4060 |
|---|---|---|
| vier LTX-2.5-Clips, 1920 × 1088, 5 s, DFR | 7:31 min | **6:18 min** |
| drei Clips von MiniMax H3, „Bestes Bild“, 5,2 s | 16:07 min | **11:02 min** |
| ein LTX-Clip und vier Bilder (erstes Bild nach 154 / 52 s) | 3:17 min | **2:38 min** |

Bei LTX-2.5 nimmt die zweite Karte der ersten in einer langen Reihe rund 25 von 107 s je Clip ab. Je schneller die erste Karte selbst wird, desto kleiner ist also ihr
Anteil, aber beide zusammen sind schneller als je zuvor.

**Wer was bekommt, entscheidet über den Gewinn.** In der ersten Fassung brauchten ein Clip und vier Bilder mit beiden Karten 248 s, mit der RTX 5060 Ti allein 197 s. Das Programm hatte sich
für die Restzeit der ersten Karte auf den Fortschrittsbalken verlassen. Der weiß nichts vom Laden eines Modells: Er versprach 212 s, wo noch 64 übrig waren, und ein Bild mit neuem Prompt ging an
die RTX 4060, die dafür 138 statt 28 s braucht. Der fertige Clip wartete danach 74 s, bis er dort an der Reihe war. Jetzt vergleicht NVAI-open die gemessenen Zeiten beider Karten und gibt einen Auftrag
nur ab, wenn die ganze Schlange so früher fertig ist: 158 s für dieselbe Reihe. Wer selbst Arbeit auf ungleiche Karten verteilt, vergleicht am besten das Ende der Schlange, nicht die nächste freie Karte.

### Was ComfyUI mitbringt

ComfyUI 0.50 hat Knoten für mehrere Karten: „MultiGPU CFG Split“ und „Select Model / CLIP / VAE Device“. Unter Windows sieht ComfyUI die zweite Karte nur, wenn es mit
`--cuda-device 0,1` startet.

**CFG Split** rechnet die beiden Hälften eines Schritts (mit und ohne Prompt) auf zwei Karten. Das hilft nur Modellen, die beide Hälften brauchen:

| 1 Bild | RTX 5060 Ti allein | geteilt mit der RTX 4060 |
|---|---|---|
| MOSS-Image, 1024 × 1024, 20 Schritte, in ComfyUI | 16,6 s | **12,7 s** |
| MOSS-Image, 1024 × 1024, 50 Schritte, in NVAI-open 1.17.0 | 42,5 s | **33,7 s** |
| MOSS-Image, 1408 × 1408, 50 Schritte, in NVAI-open 1.17.0 | 89,2 s | **69,4 s** |
| Qwen-Image-2512, 1328 × 1328, 10 Schritte | **34,5 s** | 58,3 s, weil das Modell nicht in 8 GB passt |

LTX-2.5, MiniMax H3, FLUX 3 Klein, Krea 2 und Wan mit Lightning rechnen ohne die zweite Hälfte (CFG 1), da gibt es nichts zu teilen. Mit zwei gleichen Karten ab 16 GB würde sich das
Teilen für Qwen-Image, MOSS-Image, SDXL und Chroma lohnen.

**Seit 1.17.0 teilt NVAI-open MOSS-Image von selbst**, wenn die zweite Karte nichts anderes zu tun hat. Das macht ein drittes ComfyUI, das beide Karten sieht; es bleibt für das nächste
Bild von MOSS-Image bereit und endet vor jedem anderen Auftrag. Es zu starten und das Modell dort noch einmal zu laden dauerte 13,7 s, deshalb wechselt NVAI-open nur, wenn die wartenden
Bilder das wieder hereinholen: in 1408 × 1408 ab dem ersten Bild, in 1024 × 1024 ab dem zweiten. Jede Hälfte rechnet eine andere Generation von Grafikkarte, und die runden verschieden: Bei
gleichem Seed bleibt der Bildaufbau, Einzelheiten weichen ab (25 bis 33 dB zwischen beiden Fassungen).

### Was tela mitbringt

[tela](https://github.com/sfumato-ai/tela) rechnet je Prozess auf einer Karte. Einen Clip auf mehrere Karten zu verteilen ist dort geplant, aber nicht gebaut. NVAI-open lässt für
MiniMax H3 auf jeder Karte ein tela laufen: beide zugleich das 1,57-Fache der ersten Karte allein.

## Ausprobiert und verworfen

| Ausprobiert | Ergebnis | Warum es nicht eingebaut ist |
|---|---|---|
| Endbild in zwei Stufen wie im Original (erst in halber Auflösung) | 82 statt 111 s in 1080p | zwischen den beiden Bildern wird das Gesicht weicher und verändert sich, und gerade dafür nimmt man Endbild und Schleife |
| Einen Clip auf beiden Karten zugleich dekodieren | 69 → 51 s mit dem alten Decoder, keine sichtbare Naht | der neue Decoder braucht 23 s auf einer Karte |
| CFG auf zwei Karten teilen mit Qwen-Image | 1,7-mal langsamer | das Modell passt nicht ganz in 8 GB; MOSS-Image passt und ist eingebaut |
| Die zweite Karte rechnet die erste Stufe des nächsten LTX-Clips | gerechnet: 77 statt 82 s je Clip in einer langen Reihe | großer Umbau für 6 %, und sie bräuchte eine andere Fassung des Modells: Derselbe Seed zeigte eine andere Szene |
| [ComfyUI-LTX-Fast-DiffVAE](https://github.com/WhatDreamsCost/ComfyUI-LTX-Fast-DiffVAE), ein Paket aus der Community mit schnellem Decoder | seine Autoren nennen rund das doppelte Tempo | GPL-Lizenz, die nicht zur MIT-Lizenz von NVAI-open passt; die eigenen Kerne sind schneller |
| Die letzten sechs Blöcke von LTX-2.5 in INT8 statt 16 Bit | gerechnet: rund 5 s je Clip | die Hersteller lassen diese Blöcke absichtlich in 16 Bit |
| Neue Blöcke für kleine Formate (unter 6.000 Punkten) | kein Gewinn | dort bleibt ComfyUIs Weg |
| Eigene Kerne für MiniMax H3 | gerechnet: höchstens 5 bis 7 % | zu wenig für den Aufwand |
| [Raylight](https://github.com/komikndr/raylight), ein Clip verteilt auf mehrere gleiche Karten | andere maßen mit zwei gleichen Karten 1,6- bis 1,8-faches Tempo | braucht Linux (NCCL), und die zweite Karte hängt hier an vier PCIe-4.0-Leitungen |

## Was als Nächstes käme

| Idee | Was sie bringen könnte | Aufwand | Haken |
|---|---|---|---|
| MiniMax H3 in NVFP4 über ComfyUI (RTX 50) | rund 18 % weniger Zeit je Clip | mittel | die 4-Bit-Datei für tela muss einmal umgerechnet werden (Halbbytes getauscht, Skalen in anderer Reihenfolge, eine kleine Korrektur daneben gerechnet); ob das Bild gleich bleibt, muss erst geprüft werden |
| Ein Durchgang für den Eingang einer INT8-Matrix (FLUX 3 auf RTX 20 bis 40) | rund ein Fünftel eines FLUX-3-Blocks in INT8 geht ins Runden des Eingangs jeder Matrix in mehreren kleinen Schritten | mittel | keiner bekannt |
| Sparsame Attention von MiniMax H3 misst ihre Zahlen in jedem Schritt selbst | keine Zeit, vielleicht etwas Genauigkeit bei den großen Sprüngen zwischen den Schritten | klein | bei LTX-2.5 war damit nichts zu gewinnen |
| Den nächsten Prompt vorab auf der zweiten Karte einlesen | rund 4 s je Clip mit neuem Prompt | klein | braucht Speicher auf der zweiten Karte |
| Schritt-Cache für Qwen-Image und MOSS-Image | noch nicht gemessen | klein | ändert das Bild, also nur als Wahl |

## Selbst nachprüfen

Für einen einzelnen Clip oder ein Bild: in der Feineinstellung, unter „Generieren“ oder in der Szene, den Haken bei „Eigene Rechenkerne (Triton)“
wegnehmen (seit 1.19.0; REST und MCP: `own_kernels: false`). Dann rechnet ComfyUI Schritte und Dekodieren auf seinem Weg.

![Links der laufende Schritt mit „Triton“ daneben, rechts der Haken in der Feineinstellung einer Szene](../images/own-kernels-de.jpg)

Für alles auf einmal gibt es Umgebungsvariablen, gesetzt, bevor NVAI-open startet. So sind auch die Vergleiche auf dieser Seite entstanden.

| Variable | Wirkung |
|---|---|
| `NVAI_LTX_FAST=0` | ComfyUIs Decoder für LTX-2.5 |
| `NVAI_LTX_BLOCKS=0` | ComfyUIs Blöcke, LoRA in den Gewichten |
| `NVAI_LTX_LEAST=6000` | ab so vielen Punkten rechnen die neuen Blöcke |
| `NVAI_IMAGE_FAST=0` | ComfyUIs Blöcke für Qwen-Image, FLUX 3 und Krea 2 |
| `NVAI_SAVE=0` | ComfyUIs Knoten zum Speichern des MP4 |

Was das Protokoll (`comfyui.log`, zu sehen über „Problem melden“) dazu sagt: `NVAILTXDecode: … schneller Weg`, `NVAILTXFast: Probe fp4 … dB`, `NVAIImageFast: Probe Qwen … dB`.

<details><summary><b>Alle Messreihen</b></summary>

**So liest man dB:** Die Zahl sagt, wie nah ein Ergebnis an dem liegt, mit dem es verglichen wird; mehr ist näher. Bei fertigen Bildern sieht das Auge ab
etwa 40 dB kaum noch einen Unterschied. Werte innerhalb eines Modells liegen von Natur aus viel tiefer, dort zählt nur der Vergleich.

**Schritte eines ganzen Clips mit LTX-2.5** (5 s, RTX 5060 Ti, NVFP4, Spark):

| Stufe | Punkte | ComfyUIs Blöcke | neu |
|---|---|---|---|
| 1920 × 1088, Standard, erste Stufe | 8.160 | 3,4 bis 3,6 s | 2,5 bis 2,8 s |
| 1920 × 1088, Standard, zweite Stufe | 32.640 | 11,6 bis 12,0 s | 9,8 bis 10,1 s |
| 1920 × 1088, DFR, zweite Stufe mit der Detail-LoRA | 51.000 | 23,2 s | 16,5 s |
| 1280 × 704, zweite Stufe | 14.080 | 4,1 s | 3,5 s |

**Jeder Weg zu einem Clip, gerechnet mit ComfyUIs und mit den neuen Blöcken** (gleicher Seed; je kleiner die Zahl, desto mehr weichen Einzelheiten ab;
jedes Bild wurde angesehen):

| Weg (2 s, wenn nichts dabeisteht) | Abstand | Schärfe | Bewegung |
|---|---|---|---|
| aus Text, 1280 × 704 | 32,2 dB | −1 % | −2 % |
| aus Text, hochkant, 704 × 1280 | 31,6 dB | 0 % | 0 % |
| aus Text, 1920 × 1088 mit DFR | 23,3 dB | −5 % | −1 % |
| dasselbe mit 8 s | 24,4 dB | 0 % | −1 % |
| Startbild, 1280 × 704 | 38,6 dB | 0 % | 0 % |
| dasselbe, anderer Seed | 39,2 dB | 0 % | +1 % |
| Startbild, 1920 × 1088 mit DFR | 27,0 dB | +4 % | −25 % |
| dasselbe, zweiter Seed | 36,2 dB | +3 % | −2 % |
| dasselbe, dritter Seed | 35,6 dB | +2 % | −4 % |
| um die letzte Sekunde verlängert | 34,6 dB | 0 % | −1 % |
| Anschlussclip | 34,4 dB | 0 % | −1 % |
| Endbild und Schleife (Führungsbilder noch gedämpft) | 35,7 dB | 0 % | +12 % |
| 48 Bilder je Sekunde mit DFR (jetzt mit dem Abtaster der Modellbauer) | 24,6 dB | +3 % | −7 % |
| eine LoRA | 18,8 dB | +20 % | +14 % |
| zwei LoRAs mit DFR | 14,1 dB | −2 % | +4 % |

Die mit LoRAs weichen am meisten ab, weil die LoRA jetzt genauer gerechnet wird. Im ersten 1080p-Clip mit Startbild wanderte die Kamera weniger als vorher, Wellen und Gesicht bewegten sich etwa
gleich viel. Vier weitere Clips mit Startbild (4 s, 720p, vier Seeds, RTX 4060) kamen gleich heraus: im Mittel 38,5 dB, Bewegung 0,99 statt 0,98, Schärfe 3,30 statt 3,31. Die neuen Blöcke
behalten also Schärfe und Bewegung, und Einzelheiten gehen eigene Wege, wie mit einem anderen Seed.

**Mehrere LoRAs zugleich, gegen die exakte Rechnung** (vier 16-Bit-Blöcke mit echten Eingaben aus einem Clip mit drei LoRAs): ComfyUI 17,3, 26,3, 30,6 und
33,6 dB, neu 17,1, 25,4, 28,4 und 33,6 dB.

**Der Decoder in anderen Größen** (RTX 5060 Ti, verglichen mit ComfyUIs Decoder):

| Größe | Bilder | Abstand | Zeit |
|---|---|---|---|
| 1280 × 704 | 1 / 9 | 61,4 / 61,2 dB | |
| 512 × 512 | 17 | 63,8 dB | |
| 704 × 1088 | 41 | 60,6 dB | 7,4 → 4,4 s |
| 1920 × 1088 | 33 | 58,7 dB | 19,0 → 6,5 s |

**Eine Reihe Bilder, 1024 × 1024** (jedes mit neuem Prompt; neben dem Rechnen selbst kostet jedes Bild 0,75 s):

| Modell | erstes Bild, mit Laden | jedes weitere |
|---|---|---|
| FLUX 3 Klein, 16 Schritte (erstes Bild mit Prompt-Ausbau) | 23,4 s | 9,0 s |
| Krea 2 Turbo, 8 Schritte | 27,2 s | 15,1 s |
| Qwen-Image-2512, 6 Schritte (nur zum Messen) | 17,9 s | 11,2 s |
| MOSS-Image, 6 Schritte (nur zum Messen) | 14,5 s | 6,1 s |

</details>
