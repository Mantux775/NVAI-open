# Generieren und das Studio

*English: [../../tutorials/generate.md](../../tutorials/generate.md) · [Alle Tutorials](README.md)*

Oma klopft an die Tür, aber in unserer Szene hört man es nicht, und sie sieht aus wie eine Fremde. Heute machen wir also drei Dinge, die
zusammengehören: ein Geräusch, ein Bild und ein Video, das auf das Geräusch hört. Alles landet gleich in unserem Film, und du musst nie eine
Datei suchen.

<p align="center">
  <a href="https://www.youtube.com/watch?v=umGTBNpHDSI"><img src="../../images/tutorial-generate-video.jpg" width="640" alt="YouTube: Generieren und das Studio"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=umGTBNpHDSI"><b>Das Tutorial auf YouTube ansehen</b></a> (2 Minuten, auf Englisch) oder unten Schritt für Schritt nachmachen.</sub></p>

## Was du brauchst

- **Je ein Modell für Bilder, Geräusche und Videos.** Wir nehmen FLUX 3 Image Klein, Stable Audio Open und LTX-2.5. Wie du sie lädst, zeigt
  [Deine Grafikkarte und die richtigen Modelle](hardware.md).
- **Ein Projekt im Studio**, wenn die Stücke zu einem Film gehören. Unseres heißt „Das Märchenbuch“. Wie du eins anlegst, steht in
  [Studio, erste Schritte](erste-schritte.md).
- **Eine Charakterkarte**, wenn dieselbe Person wiederkommen soll. Wie du eine machst, zeigt [Charakterkarten](charakterkarten.md).
- **Ein paar Minuten.** Auf einer RTX 5060 Ti mit 16 GB dauerte das Klopfen 12 Sekunden, zwei Bilder von Oma eine Minute und das Video vier
  Minuten.

## 1. Zehn Kacheln

![Die zehn Kacheln auf der Seite „Generieren“](../../images/tutorial-generate-tiles-de.jpg)

Klick auf eine Kachel, und die Seite zeigt, was dazugehört.

| Kachel | Was du damit machst |
|---|---|
| **Bild** | ein Bild aus einem Satz oder eine Änderung an einem vorhandenen |
| **Video** | einen kurzen Clip mit Ton |
| **Audio** | Geräusche und Musik |
| **Sprache** | gesprochene Sätze, auch mit deiner eigenen Stimme |
| **3D** | ein Objekt, das du drehen kannst, aus einem Bild |
| **Charakterblätter** | Personen, die überall gleich aussehen: [Charakterkarten](charakterkarten.md) |
| **Blocking** | deine eigene Kamerafahrt, geplant mit einfachen grauen Formen: [Anleitung](../BLOCKING.md) |
| **Greenscreen** | Personen aus deiner Aufnahme an einem neuen Ort: [Anleitung](../GREENSCREEN.md) |
| **Restaurieren** | alte Fotos, ausgebessert und in Farbe |
| **Gesang** | ein Lied, gesungen mit deiner Stimme: [Anleitung](../GESANG.md) |

## 2. „Ablegen in“: wo deine Stücke landen

![Die Zeile „Ablegen in“ mit dem Projekt „Das Märchenbuch“, darunter die Charakterkarten des Projekts](../../images/tutorial-generate-save-de.jpg)

1. Roll nach unten zu **Ablegen in** und wähle dein Projekt. Ab jetzt landet alles, was du hier machst, in seinem Ordner.
2. Bei Bildern erscheinen darunter die **Charakterkarten** des Projekts. Ein Klick, und Mama oder Papa ist im Bild.

NVAI-open merkt sich deine Wahl. Gehört ein Stück zu keinem Projekt, nimm **Verlauf**.

## 3. Zuerst das Geräusch

![Die Seite „Audio“ mit dem Satz zum Klopfen, der Länge, dem grünen Knopf und rechts dem fertigen Geräusch](../../images/tutorial-generate-sound-de.jpg)

Macht etwas in deiner Szene ein Geräusch, fang mit dem Geräusch an. Das Video richtet sich später danach, nie umgekehrt.

1. Klick auf **Audio**.
2. Beschreib auf Englisch, was du hören willst: *three slow, gentle knocks on a heavy wooden door, a short pause between the knocks, knuckles
   on wood, close recording in a quiet room*, also drei langsame, sanfte Schläge an eine schwere Holztür, mit kurzer Pause dazwischen,
   Fingerknöchel auf Holz, nah aufgenommen in einem ruhigen Raum. Sag, was womit zusammenstößt und wie es aufgenommen ist.
3. Vier Sekunden reichen für ein Klopfen. Genauso lang wird das Video.
4. Klick auf **Ton erzeugen**.
5. Hör es dir mit **▶** an. Passt es nicht, klick noch einmal: Es klingt jedes Mal anders. Zählen kann das Modell nicht, aus drei
   Schlägen werden auch mal zwei oder fünf. Unseres war nach ein paar Versuchen sauber.

Für Geräusche nehmen wir Stable Audio Open, für Musik Stable Audio 3 Medium. Du wechselst unter **Modell**.

## 4. Dann die Person, von ihrer Karte

![Auf der Seite „Bild“ ist Omas Charakterkarte gewählt, ihre Beschreibung steht im Satz](../../images/tutorial-generate-card-pick-de.jpg)

Ein Satz allein gibt dir immer jemand Neues. Die Charakterkarte zeigt dem Modell, wer Oma ist.

1. Klick auf **Bild** und roll nach unten zu den Figuren deines Projekts.
2. Klick auf **Oma (2)**, die Karte mit ihrem Wintermantel. Ihr Bild geht als Referenz mit.
3. **In den Prompt** schreibt hinein, wie sie aussieht, und dazu den Stil deines Films. Ergänze auf Englisch, was passiert: *A winter morning
   outside the house, medium shot. She knocks on the closed wooden front door on the right: her raised hand is a loose fist, and the knuckles
   touch the wood. On her other hand she carries a white plate piled high with round, plain golden cookies.* (Ein Wintermorgen vor dem Haus,
   halbnah. Sie klopft rechts an die geschlossene Haustür, die Hand ist eine lockere Faust, die Knöchel berühren das Holz. Auf der anderen
   Hand trägt sie einen weißen Teller mit einem Berg runder, schlichter goldener Kekse.)
4. Klick auf **+** und mach zwei auf einmal.

![Zwei Bilder von Oma an der Tür, eins davon groß](../../images/tutorial-generate-grandma.jpg)

Sieh sie dir groß an: Ist es ihr Gesicht? Stimmen Augen und Hand? Sind es dieselben Kekse wie in der nächsten Szene? Was auf diesem Bild
falsch ist, bleibt im ganzen Video falsch. Nimm also lieber ein neues als ein schlechtes.

## 5. Das Video hört auf den Ton

![Die Seite „Video“ mit dem Startbild, dem Satz zur Bewegung und dem Klopfen unter „Ton vorgeben“](../../images/tutorial-generate-video-step-de.jpg)

1. Klick unter dem Bild auf **Video daraus**. Es wird zum Startbild.
2. Wähl unter **Ton vorgeben** das Klopfen. Es bleibt genau so, wie es ist, und das Bild folgt ihm.
3. Schreib nur, was sich bewegt: *Grandma knocks three times on the wooden front door with her knuckles. Each time her hand swings back a little
   and taps the wood again. Then she lowers her hand, looks at the door and waits with a happy smile.* (Oma klopft dreimal mit den Knöcheln an
   die Haustür. Jedes Mal schwingt ihre Hand ein wenig zurück und tippt wieder ans Holz. Dann senkt sie die Hand, sieht zur Tür und wartet
   mit einem frohen Lächeln.)
4. Klick auf **Video erzeugen**.

![Sechs Bilder hintereinander: Immer wenn es klopft, berührt ihre Hand die Tür](../../images/tutorial-generate-sync.jpg)

Immer wenn es klopft, berührt ihre Hand die Tür. Kommt ein Clip ein wenig zu spät, mach noch einen: Jeder Versuch bewegt sich anders. Genauso
geht es mit Schritten, einer Klingel, einer Trommel oder einem Satz, den jemand spricht.

## 6. Vier Bilder auf einmal

![Die Seite „Bild“ mit dem Satz zu den Keksen, dem Knopf für vier Bilder und rechts den vier Ergebnissen](../../images/tutorial-generate-four-de.jpg)

1. Klick auf **Bild** und schreib einen Satz: *a plate of warm cookies on a wooden table*, ein Teller warmer Kekse auf einem Holztisch.
   Gehört das Bild zu einem Film, nenn zuerst seinen Stil und alles, was zu den Szenen daneben passen muss. Unserer heißt: *3D animated
   fairy tale film, close-up, cozy winter morning light, a snowy garden outside the window: a white plate of warm, flat, round, plain
   golden homemade cookies with a bumpy surface on a wooden table*. Oma kam durch den Schnee, also liegt draußen Schnee. Und es sind
   dieselben schlichten Kekse wie auf ihrem Teller, ohne Schokolade.
2. Klick auf **+**, bis dort vier Bilder stehen.
3. Klick auf **4 Bilder erzeugen**, sieh sie dir mit einem Klick groß an und nimm das, das dich hungrig macht.

Als **Größe** haben wir das Format des Projekts gewählt. So füllt das Bild später den ganzen Film.

## 7. Der Tipp und die Zeit

![Der Tipp unter dem Modell und der grüne Knopf mit der Zeit](../../images/tutorial-generate-tip-de.jpg)

1. Unter jedem Modell steht ein kurzer **Tipp**: was es am besten kann und was in deinem Satz stehen sollte.
2. Der **Knopf** sagt dir, wie lange deine Karte braucht. Nach ein paar Läufen kennt NVAI-open deine Karte, und die Zeit wird genauer.

## 8. Der neue Clip kommt in den Film

![Der neue Clip wird aus dem Material links auf die alte Szene gezogen](../../images/tutorial-generate-drag-de.jpg)

Geh zurück ins Studio. Alles wartet schon links.

1. Nimm den neuen Clip …
2. … und leg ihn auf die alte Szene. Er wird ihr neuer Take, der alte bleibt auch da.
3. Klick auf **Übernehmen**. Im Schnitt liegt noch der alte Clip, deshalb fragt das Studio einmal nach. **Übernehmen (1)** legt den neuen samt Ton an seine Stelle.

## 9. Ein Bild wird zur Szene

![Das Bild mit den Keksen landet im Feld „Startbild“ der neuen Szene](../../images/tutorial-generate-start-de.jpg)

1. Klick in der Zeile **Bild/Video** mit rechts auf eine freie Stelle und wähle **Neue Videoszene hier**.
2. Zieh das Bild mit den Keksen in das Feld **Startbild**.

Jetzt schreib, was sich bewegt: Eine Hand nimmt einen Keks. **Prompt ausbauen** macht daraus eine volle Beschreibung, und der grüne Knopf
macht den Clip. **Übernehmen** legt ihn in den Schnitt.

**Wie viel Dampf?** Was im Startbild dampft, dampft auch im Clip, und jedes Wort darüber macht es mehr. Mit *steam rises the whole time* (die
ganze Zeit steigt Dampf auf) qualmten unsere Kekse wie ein Schornstein. *A barely visible wisp of warm air* (ein kaum sichtbarer Hauch warmer
Luft) hat gereicht.

**Wessen Hand ist das?** Papa ist auf dem Bild noch nicht zu sehen. Das Modell denkt sich also eine Hand aus, und das kann die eines Fremden
sein. Darum kommt Papas eigene Hand gleich ins Startbild:

1. Klick in **Generieren** unter dem Bild mit den Keksen auf **Überarbeiten** und nimm ein Bild von Papas Charakterkarte als zweite Referenz
   dazu. Schreib auf Englisch, was neu ist: *Keep the first image exactly as it is. From the right the hand of the man from the second image
   reaches in, in his light grey sweater. It holds the round cookie on the right side of the plate. The others lie where they were.*
   (Das erste Bild bleibt genau so. Von rechts kommt die Hand des Mannes aus dem zweiten Bild, in seinem hellgrauen Pullover. Sie hält den
   runden Keks auf der rechten Seite des Tellers. Die anderen liegen, wo sie waren.)
2. Nimm unter **Zusätze** den Haken bei **Prompt ausbauen lassen** weg. Dann bleibt das Bild näher an deinem.
3. Zähl die Kekse. Fehlt einer oder ist einer zu viel, mach noch ein Bild. Bei uns stimmte jedes zweite.
4. Zieh das neue Bild in das Feld **Startbild**. Es löst das erste ab.

Jetzt ist es vom ersten Moment an Papas Hand, und sie bleibt es auch, wenn sie wiederkommt. Worum es im Clip geht, gehört ins Startbild. Was
erst später auftaucht, muss das Modell erfinden.

**Zwei Kekse, ein Clip.** Papa nimmt einen Keks, die Hand geht weg, kommt zurück und holt noch einen. Erzähl es in dieser Reihenfolge, ein
kurzer Satz für jeden Schritt: *At normal, lively speed the hand picks up this one cookie and carries it straight out of the picture to the
right. The plate now has an empty spot on the right. Then the same hand comes back quickly from the right, empty this time, picks up the
cookie at the front right in the same way and carries it out of the picture as well.* (In normalem, flottem Tempo nimmt die Hand diesen einen
Keks und trägt ihn nach rechts aus dem Bild. Auf dem Teller ist rechts jetzt eine leere Stelle. Dann kommt dieselbe Hand schnell von rechts
zurück, diesmal leer, nimmt genauso den Keks vorn rechts und trägt auch ihn aus dem Bild.) Zähl danach die Kekse und sieh dir die schnellen
Stellen genau an.

Eine Hand, die etwas Kleines greift, ist für ein Videomodell schwer. Mit LTX-2.5 änderte der Keks zwischen den Fingern immer wieder seine Form.
MiniMax H3 traf es beim ersten Versuch, deshalb kommt dieser Clip in unserem Film von dort. Auf einer RTX 5060 Ti dauerte der Entwurf gut
5 Minuten und das fertige Bild noch einmal 2½.

> In der EU, in Großbritannien, Südkorea und den USA darfst du MiniMax H3 nur mit einer eigenen Lizenz von MiniMax nutzen, auch privat. Ohne sie
> bleib bei LTX-2.5: Mach drei oder vier Takes und nimm den, in dem der Keks ein Keks bleibt. Klick vorher auf eine leere Stelle der Zeitleiste
> und stell in den Projekteinstellungen **Vorlauf nach dem Startbild** auf **Aus**, denn Papa greift sofort zu. Danach stellst du ihn auf die
> Vorgabe zurück.

**Start und Ende** nimmt ein zweites Bild für den letzten Moment des Clips, zum Beispiel eine offene Tür. Dampf und Wasser stehen dann aber
still, deshalb haben wir es hier weggelassen.

## 10. Andersherum: ein Bild aus dem Film

![Das Menü eines Clips mit „Standbild hier ins Material“](../../images/tutorial-generate-still-de.jpg)

Klick mit rechts auf einen Clip und wähle **Standbild hier ins Material**. Das Bild unter dem Zeiger wird zum Bild für sich. Du kannst es
als Startbild der nächsten Szene nehmen oder als Vorschaubild für deinen Film.

## Generieren oder Studio?

| Du willst … | Nimm |
|---|---|
| ein Bild, ein Geräusch, eine Stimme | **Generieren** |
| eine Idee ausprobieren oder zwei Modelle vergleichen | **Generieren** |
| mehrere Szenen, die zusammengehören | das **Studio** |
| eine Person, die wiederkommt | das **Studio** mit [Charakterkarten](charakterkarten.md) |

## Gut zu wissen

- **Auch das Studio macht Geräusche und Musik.** Klick mit rechts in die Zeile **Klang** oder **Musik** und beschreib, was zu hören sein
  soll.
- **Nichts geht verloren.** Alles, was du machst, steht im **Verlauf**, egal, wo du es abgelegt hast.
- **Nur ein Wort stimmt nicht?** Ändere dieses eine Wort und lass den Rest stehen. Dann siehst du, was es bewirkt.

## Wie es weitergeht

Das war der Rundgang. Jetzt bist du dran.

- [Der Assistent und seine Helfer](assistent.md): von einer Idee zu einem kleinen Film mit Sprecher
- [Die besten Einstellungen je Aufgabe](../EINSTELLUNGEN.md)
- [Alle Tutorials](README.md)
