# Faltende Stadt: eine Filmszene aus einem grauen Blocking

[English](../FOLDING_CITY.md)

Eine Szene von 8 Sekunden im Geist der faltenden Pariser Straße aus *Inception*: Ein Paar geht eine Straße entlang,
weit vorn rollt sich die Straße in den Himmel, und am Ende hängt die Stadt kopfüber über den beiden. Die Methode stammt
aus einem Beitrag von u/Decent-Regret4159 auf r/StableDiffusion: Text allein verfehlte die Szene acht von acht Mal, ein
graues 3D-Blocking mit einem Charakterblatt je Person traf sie.

<p align="center">
  <img src="../images/folding-city.webp" width="640" alt="Links das graue Blocking aus Blender, rechts MiniMax H3: Ein Paar geht eine Pariser Straße entlang, die sich hochrollt und kopfüber über ihnen hängt">
</p>
<p align="center"><sub>Links das graue Blocking, rechts MiniMax H3, 8 s</sub></p>

Die Idee, die Wahl des Vorbilds und jede Abnahme kamen von einem Menschen. Claude Code schrieb das Blender-Skript und die
Prompts und bediente NVAI-open. Jedes Bild und Video entstand lokal auf einer Grafikkarte (RTX 5060 Ti 16 GB). Die
Methode für sich, mit den Dateien: [Vom grauen Blocking zur Filmszene](BLOCKING.md).

| Schritt | Werkzeug | Zeit |
|---|---|---|
| Blocking, vier Fassungen mit je 192 Bildern | Blender 5.1, ein Python-Skript, Workbench | rund 1 min je Render |
| Charakterblätter, vier je Person | FLUX 3 Image Klein, 1920 × 1280 | rund 30 s je Blatt |
| Augen in den kleinen Ansichten, drei je Blatt | FLUX 3, wie „Gesicht nachrechnen“ | 38–47 s je Gesicht |
| Die Szene, 8 s in 1344 × 768, zwei Läufe | MiniMax H3 Referenz, 20 Schritte, sol-attn, INT8-Attention | 31,0 und 30,8 min |
| Hochskalieren ×2 auf 2688 × 1536 | RelayVSR | rund 2 min je Clip |

## 1. Das Blocking

![Oben das erste Blocking: ein Scharnier bei 105° und Kapseln. Unten das endgültige: ein runder Bogen, der sich überschlägt, Gliederpuppen, drei Häuserreihen je Seite](../images/folding-city-blocking-versions.jpg)

Das erste Blocking (oben) klappte die ferne Stadt an einem Scharnier hoch, mit zwei Kapseln als Personen. MiniMax folgte
ihm, aber das Ergebnis wirkte wie eine Rampe und am Ende wie ein Blick hinab auf eine Stadt. Das Blocking des Vorbilds
war runder und überschlug sich ganz. Fassung 3 (unten) macht es ebenso:

- **Ein runder Bogen statt eines Scharniers**, Radius 60 m. Die Häuser bleiben senkrecht zur Straße, die Straße
  überschlägt sich bis 180°, und die ferne Hälfte der Stadt hängt kopfüber über dem Paar.
- **Flach anfangen.** In einem ersten Entwurf von Fassung 3 war die Straße schon im ersten Bild gebogen; das wirkte wie
  Kulisse.
- **Gliederpuppen, die gehen**, links dunkelgrau (er), rechts rot (sie).
- **Genug Stadt.** Drei Häuserreihen je Seite mit Gassen und Querstraßen, damit die hängende Stadt von unten wie Blöcke
  wirkt. Eine Querstraße direkt neben der Kamera wirkte wie ein Loch in der Wand und fiel weg.
- **Glatte Kurven.** Die Kamera bewegt sich ab dem ersten Bild und schwenkt weich nach oben. Die Faltung ruckelte erst:
  Blender blendete weich zwischen Formschlüsseln alle sechs Bilder, die Bewegung bremste also viermal pro Sekunde. Ein
  Formschlüssel je Bild behob es.

Skript, .blend und das gerenderte Blocking: [BLOCKING.md](BLOCKING.md#1-das-blocking-in-blender).

## 2. Charakterblätter

![Die zwei Charakterblätter: sie mit langen kupferroten Haaren und rotem Mantel, er im dunkelgrauen Mantel](../images/folding-city-sheets.jpg)

Ein Blatt je Person: eine große Nahaufnahme und vier Ansichten der ganzen Figur (vorn, Dreiviertel, Profil, Rücken),
von FLUX 3 aus einer kurzen englischen Beschreibung gemalt. Je Person entstanden vier, gewählt wurde jeweils eins.

Die Augen der kleinen Ansichten waren auf allen acht Blättern defekt. Die Köpfe sind dort nur 90 bis 140 px hoch, unter
rund 150 px fehlen die Pupillen. Jedes kleine Gesicht wurde in vierfacher Größe ausgeschnitten, weichgezeichnet, von
FLUX 3 mit der Nahaufnahme als Vorlage neu gemalt und deckungsgleich zurückgesetzt:

![Ein Charakterblatt; darunter die drei kleinen Köpfe vorher und nachher (je Paar links vorher, rechts nachher)](../images/character-sheet.jpg)

In NVAI-open 1.8.5 wurde daraus ein Knopf: **＋ Charakterblatt erstellen** unter den Referenzbildern. Er malt das Blatt
und rechnet die kleinen Gesichter selbst nach, das Profil eingeschlossen.

![Generieren → Video: das Formular für Charakterblätter unter den Referenzbildern, mit Beschreibung, zwei Blättern und rund 6 min](../images/folding-city-sheet-maker-de.jpg)

## 3. MiniMax H3 mit dem Blocking als `<Video 1>`

![Generieren → Video mit MiniMax H3 Referenz auf dem Weg „Layout-Video“: das Blocking, die zwei Blätter als Picture 1 und 2, der Prompt und 31 min am Knopf](../images/folding-city-generate-de.jpg)

Die Referenz-Fassung von MiniMax H3 nimmt Referenzvideos neben Referenzbildern. In NVAI-open 1.8.5 heißt der Weg
„Layout-Video“: Das Blocking wird `<Video 1>`, die Blätter `<Picture 1>` und `<Picture 2>`. Der Prompt folgt den
Lehren des Vorbilds:

- jede Person an eine Puppenfarbe gebunden („the woman from `<Picture 1>` … who is the red figure in `<Video 1>`“);
- „exactly two people“;
- die hängende Stadt bekommt Boden: Dächer, Straßen und parkende Autos, nach unten gewandt;
- Tiefenschärfe;
- eine Zeile hält den grauen Look heraus: „Follow only the camera path, the timing and the motion of `<Video 1>`, never
  its look.“

Den vollständigen Prompt zeigt die [englische Methodenseite](../BLOCKING.md#3-minimax-h3-with-the-blocking-as-video-1).
Das Blocking geht in halber Größe ein (672 × 384): In voller Größe wäre die Sequenz fast doppelt so lang und bräuchte auf
16 GB deutlich über eine Stunde. Der zweite Lauf wurde aus dem Studio gestartet, wo die Charakterblätter gleich unter dem
Weg stehen:

![Das Studio mit der Szene: das Layout-Video, die zwei Charakterblätter als Picture 1 und 2, der Prompt und das Ergebnis im Monitor](../images/studio-character-sheets-de.jpg)

## 4. Zwei Läufe

![Oben das endgültige Blocking, unten MiniMax H3, fünf Momente der 8 s](../images/minimax-blocking.jpg)

Das Ergebnis folgt dem Blocking Bild für Bild: Das Paar geht, die Straße steigt in der Ferne, die Kamera kippt nach oben,
und über den beiden hängt die Stadt mit Blöcken, Innenhöfen, Querstraßen und parkenden Autos.

![Beide Läufe bei 6,9 s: links das erste Blocking, die Kamera schaut hinab auf eine Stadt; rechts das endgültige, die Stadt hängt über den beiden, gerahmt von den Häusern neben dem Paar](../images/folding-city-run1-run2.jpg)

Der erste Lauf (links) zeigt, was das Scharnier bewirkte: Die Kamera schaut hinab auf eine Stadt. Mit der überschlagenen
Straße (rechts) hängt die Stadt über den beiden, gerahmt von den Häusern neben dem Paar.

## Lizenzen

MiniMax H3 braucht in der EU, in Großbritannien, Südkorea und den USA eine eigene Lizenz von MiniMax, auch privat.
Videomodell: MiniMax H3. FLUX 3 Image Klein: FLUX Kommunity License. Das Blender-Skript steht unter MIT, wie
NVAI-open.
