# Die Verwandlung vor der Taverne: sieben Einstellungen aus einem Prompt

[English](../TAVERN_TRANSFORMATION.md)

Eine Frau im Dienstmädchenkleid tritt aus einer mittelalterlichen Taverne und in einen Fleck schwarzer Tinte. Die Tinte
steigt an ihrer Kleidung hoch und schließt sich zu einem Kokon, eine Klinge schneidet ihn auf, und dieselbe Frau
kommt im Gothic-Kleid heraus. Sieben Einstellungen mit Ton, 15 Sekunden am Stück, aus einem Prompt und einem
Charakterblatt.

<p align="center">
  <a href="https://www.youtube.com/watch?v=AN57bXN5twg"><img src="../images/tavern.webp" width="640" alt="Eine Frau im Dienstmädchenkleid tritt aus einer Taverne in schwarze Tinte, ein Kokon schließt sich um sie, und sie kommt im Gothic-Kleid mit Schwert heraus"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=AN57bXN5twg"><b>Mit Ton auf YouTube ansehen</b></a> (15 s) oder hier lesen, wie es entstand.</sub></p>

Die Szene ist nachgebaut. Der Prompt stammt von
[Yukiwqno auf X](https://x.com/Yukiwqno/status/2138996591281455593). u/ArjanDoge hat auf r/StableDiffusion gezeigt, dass er
auf einer Grafikkarte mit 16 GB läuft, und Text und Einstellungen geteilt. Das Charakterblatt fehlte im Beitrag und musste
erst entstehen.

Idee, Wahl des Blatts und jede Abnahme kamen von einem Menschen. Claude Code hat NVAI-open bedient. Alles entstand lokal
auf einer Grafikkarte (RTX 5060 Ti 16 GB).

| Schritt | Werkzeug | Zeit |
|---|---|---|
| Vier Charakterblätter zur Auswahl | FLUX 3 Image Klein, 1920 × 1280, kleine Gesichter neu berechnet | 6:38 min |
| Korrekturen am gewählten Blatt | ein Skript von Claude Code, nur Prozessor | wenige Sekunden je Durchlauf |
| Die Szene, 15,1 s in 1280 × 704 | MiniMax H3 Referenz, 20 Schritte, Spark, Schritt-Cache | 24:20 min |

Modell laden und Prompt lesen dauerte knapp eine Minute, die 20 Schritte 22 Minuten, Dekodieren und Speichern 1:22 min. Ein
Schritt braucht 78 s, und der Schritt-Cache hat drei der 20 übersprungen. Die Karte lief mit 179 W und höchstens 80 °C. Ihr
Speicher kam in den ersten Schritten auf 15,2 von 16 GB und blieb danach gleich; das Dekodieren brauchte weniger als 10 GB.

<sub>Core i7-14700K, 64 GB DDR4-3600, RTX 5060 Ti 16 GB (PCIe 5.0 x8), Windows 11, Treiber 621.47, ComfyUI 0.50.0, PyTorch
2.14.1, NVAI-open 1.19.0.</sub>

## 1. Das Charakterblatt

![Vier Charakterblätter zur selben Beschreibung: je ein großes Porträt und vier Ganzkörperansichten](../images/tavern-sheets.jpg)

Die Beschreibung kommt aus dem Prompt: eine Frau, 26 Jahre alt, cremeblondes Haar, helle blaugraue Augen, ein kurzes
Schwert an der linken Hüfte. Auf dem Blatt trägt sie schlichte Kleidung, weil beide Kostüme im Prompt beschrieben sind.
Nummer 4 wurde wegen des Gesichts gewählt. Drei Dinge daran waren falsch:

![Das gewählte Blatt vor und nach den Korrekturen, die drei Fehler sind nummeriert](../images/tavern-sheet-fix.jpg)

1. Die gebogene Strähne auf dem Scheitel, die der Prompt verlangt, schwebte als loser Bogen in der Luft.
2. Das Porträt berührte die erste Ansicht, und zwei Schwertscheiden kreuzten sich.
3. Im Profil und von hinten hing das Schwert an der rechten Hüfte, obwohl die Beschreibung links sagt. Das war auf allen
   vier Blättern so.

Die Bögen kamen weg, jede Ansicht bekam ihren eigenen Platz, und Profil und Rückenansicht wurden gespiegelt. Damit hängt
das Schwert überall an der linken Hüfte. Das große Gesicht blieb, wie es war. Einen Knopf dafür hat NVAI-open
noch nicht, Claude Code hat dafür ein Skript geschrieben.

**Lohnt sich bei jedem Blatt:** Was nur auf einer Seite sitzt (Schwert, Tasche, Narbe), in jeder Ansicht prüfen, und auf
einen klaren Abstand zwischen Porträt und Ansichten achten.

## 2. Der Prompt

Er ging unverändert hinein, 14.223 Zeichen. Lesenswert ist sein Aufbau:

- Zuerst die Frau, an `<Picture 1>` gebunden, dann beide Kostüme, jedes mit der Liste seiner Einstellungen.
- Eine Zeile sagt, was vom Blatt bleibt (Gesicht, Haar, Statur) und was ersetzt wird (Kleidung, Hintergrund, Ausdruck).
- Jede Einstellung nennt Ausschnitt und Objektiv, ab der zweiten auch die Zeit des Schnitts: „[Shot 2] At 00:02.800, the
  camera cuts to a low close-up at ground level on an 85mm lens“. Danach eine Handlung, Schritt für Schritt.
- Die Geräusche haben ein eigenes Feld, von der knarrenden Tür bis zum flatternden Stoff. Bei Musik steht „N/A“.

## 3. Der Lauf

Im Studio ist das eine einzige Szene: Modell MiniMax H3 Referenz, 15 s, 1280 × 704, das Blatt als Referenzbild. Alles
andere blieb auf den Vorgaben von NVAI-open. Ein erster Lauf wurde nach fünf Schritten abgebrochen, weil das Schwert auf dem
Blatt noch auf der falschen Seite saß.

## 4. Das Ergebnis

![Acht Momente aus dem Clip: das Lächeln an der Tavernentür, die Stiefel in der Tinte, der Schreck, die Tinte im Gesicht, die neuen Stiefel, die Klinge im Kokon, die Hand am Haarband, der letzte Blick](../images/tavern-shots.jpg)

Die sieben Einstellungen kommen in der richtigen Reihenfolge, und jeder Schnitt liegt höchstens eine Viertelsekunde neben
der Zeit im Prompt. Es ist durchgehend eine Frau mit einem Gesicht, und Augen und Hände halten in jeder Einstellung. Die
Kleidung folgt dem Text genau: das blaugraue Kleid, die braunen Schnürstiefel, später die Schnallen in Sichelform und die
hochgeschlossene schwarze Spitze.

Was nicht getroffen wurde:

- **Das Haar.** Der Prompt verlangt hüftlanges Haar. Ab der dritten Einstellung reicht es nur bis zu den Schultern.
- **Die Klinge** soll den Kokon von innen durchstoßen. Sie kommt von der Seite, wie im Clip auf Reddit.
- **Das erste Zwinkern** schließt beide Augen.
- **Auf dem Tavernenschild** steht unter dem gemalten Krug Fantasieschrift.

## Lizenzen

MiniMax H3 braucht in der EU, in Großbritannien, Südkorea und den USA eine eigene Lizenz von MiniMax, auch für private
Nutzung. Videomodell: MiniMax H3. FLUX 3 Image Klein: FLUX Kommunity License. Der Prompt ist von Yukiwqno.
