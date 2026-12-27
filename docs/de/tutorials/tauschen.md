# Etwas im fertigen Clip tauschen

*English: [../../tutorials/swap.md](../../tutorials/swap.md) · [Alle Tutorials](README.md)*

Papa tanzt, und an diesem Clip stimmt alles, nur der graue Pulli ist etwas langweilig. Ein neuer Clip gäbe einen anderen Tanz. Also behalten wir
diesen und tauschen nichts als den Pulli. Und danach tanzt Oma genau denselben Tanz.

<p align="center">
  <a href="https://www.youtube.com/watch?v=lQwyp9UBOI0"><img src="../../images/tutorial-swap-video.jpg" width="640" alt="YouTube: Etwas im fertigen Clip tauschen"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=lQwyp9UBOI0"><b>Das Tutorial auf YouTube ansehen</b></a> (knapp 2 Minuten, auf Englisch) oder unten Schritt für Schritt nachmachen.</sub></p>

## Was du brauchst

- **NVAI-open 1.12.4 oder neuer.** Ältere Fassungen lehnen eine übliche Studio-Szene von 5 Sekunden in 1080p ab.
- **LTX-2.5 und FLUX 3 Image Klein.** Zum Tauschen gehören zwei kleine Zusatzdateien von LTX-2.5 (2,7 GB). Fehlen sie, lade LTX-2.5 unter **Modelle**
  noch einmal: Es holt nur, was noch nicht da ist.
- **Eine fertige Videoszene** von höchstens 5 Sekunden.
- **Etwas Geduld:** je Tausch acht bis neun Minuten auf einer RTX 5060 Ti, für 5 Sekunden in 1080p.

## 1. „Im Video tauschen“ öffnen

![Rechts die Szene mit dem offenen Abschnitt „Im Video tauschen“: die drei Wege, der Satz, der Knopf](../../images/tutorial-swap-section-de.jpg)

Klick die Szene an und öffne rechts den Abschnitt **Im Video tauschen**. Es gibt drei Wege (1):

- **Aussehen ändern:** Kleidung, Objekte, Farben. Die Bewegung bleibt.
- **Haltung ändern:** Dieselbe Person tut etwas anderes. Die Bewegung ist neu.
- **Bewegung übernehmen:** Jemand anderes macht dieselbe Bewegung.

Dein Clip bleibt bei allen dreien, wie er ist. Das Ergebnis ist ein neuer Take daneben.

## 2. Ein neuer Pulli

1. Wähl **Aussehen ändern**.
2. Schreib einen englischen Satz (2) über das, was neu ist. Unserer hieß: *the man wears a red knitted Christmas sweater with a big white reindeer on
   the chest*, also ein roter Strickpulli mit einem großen weißen Rentier auf der Brust.
3. Klick auf **⇄ Aussehen ändern** (3).

Beschreib das Neue so genau, wie du kannst: Material, Farbe, Muster und wo es sitzt. Was du nicht nennst, bleibt. Den Raum und die Person musst du
also nicht beschreiben.

## 3. Was jetzt passiert

![Das erste Bild des Clips vorher und nachher: gleiche Haltung, gleicher Raum, neuer Pulli](../../images/tutorial-swap-first.jpg)

Zuerst ändert FLUX 3 das erste Bild deines Clips. Dann sieht NVAI-open nach, was darin neu ist, hier der Pulli, die Arme und die Hände. Nur diesen
Teil macht LTX-2.5 neu und folgt dabei dem alten Clip Bild für Bild: jedem Schritt, jedem Arm. Alles drumherum bleibt dein echter Clip: der Raum, die
Lichter, sein Lächeln. Auch der Ton bleibt derselbe.

Sieh dir dieses erste Bild früh an. Es liegt im Material, sobald es fertig ist. Stimmt der Pulli dort nicht, stimmt er auch im Clip nicht, und du
kannst den Auftrag abbrechen und es mit einem anderen Satz versuchen.

## 4. Beide vergleichen

![Derselbe Moment in beiden Clips: grauer und roter Pulli](../../images/tutorial-swap-compare.jpg)

Klick über den Takes auf **Vergleichen** und wechsle mit den Tasten 1 und 2. Beide zeigen denselben Moment.

Im Raum musst du nicht nach Fehlern suchen, denn es ist der echte. Sieh dir lieber das Neue an: Geht der Pulli mit ihm mit, sind die Hände sauber,
sitzt der Kragen gut am Hals?

## 5. Er soll winken

Wähl **Haltung ändern** und schreib, was er stattdessen tut. Unser Satz: *he raises his right hand and waves, looking at the camera with big bright
green eyes*, also die rechte Hand heben, winken und mit großen, hellgrünen Augen in die Kamera sehen. Die Person, der Raum und das Licht bleiben, die
Bewegung beginnt aus der neuen Haltung. Das dauert rund fünf Minuten.

Dieser Weg zeichnet den ganzen Clip neu, auch das Gesicht. Schreib deshalb dazu, wohin die Person sieht und woran man sie erkennt. Bei unseren ersten
Versuchen standen Papas Augen nicht im Satz, und aus Grün wurde fast Schwarz.

## 6. Oma tanzt mit

![Omas Bild im Feld „Person (Foto)“, darunter der Knopf „Bewegung übernehmen“](../../images/tutorial-swap-person-de.jpg)

1. Kopier die Szene mit **Strg+C**, stell den Abspielkopf dahinter und drück **Strg+V**. Jetzt sind es zwei Szenen, und Papa behält seinen Tanz.
2. Wähl in der neuen Szene **Bewegung übernehmen**.
3. Zieh ein Bild der Person aus dem Material in das Feld **Person (Foto)** (1).
4. Klick auf **⇄ Bewegung übernehmen** (2).

Das Bild entscheidet auch, wo sie tanzt, denn Ort, Licht und Farben kommen aus ihm. Unseres zeigt Oma im Wohnzimmer, etwa so groß wie Papa im Clip.
Wie sie darauf steht, ist egal: NVAI-open bringt sie zuerst in die Haltung, mit der Papa anfängt.
Gemacht haben wir es auf der Seite **Generieren** mit FLUX 3 aus zwei Bildern: dem Raum mit Papa und [Omas Karte](charakterkarten.md).

## Gut zu wissen

- **Kurze Clips bleiben am nächsten am Original.** Bis 5 Sekunden gehen in 1080p. Ist deiner länger, schneide ihn erst.
- **Ruhige Bewegungen sehen am besten aus.** Hände, die in deinem Clip schon verwischen, verwischen auch im neuen.
- **Mit einer Person im Bild klappt es am besten.** NVAI-open folgt der Bewegung von einer.
- **Ändert sich das ganze Bild,** zum Beispiel vom Tag zur Nacht? Dann entsteht der ganze Clip neu, und Kleinigkeiten im Raum können anders sein.
- **Eins nach dem anderen.** Ein neuer Pulli und eine neue Mütze in einem Satz können klappen, aber mit einem siehst du schneller, was nicht stimmt.
- **Das Gesicht ist etwas anders,** nach einer neuen Haltung oder mit einer anderen Person? [Gesicht nachrechnen](clip-retten.md) mit der Karte der
  Person rückt es zurecht. Nimm ein Bild, auf dem sie den Kopf gerade hält, sonst sitzt das neue Gesicht etwas schief.
- **In den Film:** Klick auf **Übernehmen**, und der gewählte Take ersetzt den alten im Schnitt.
- **Es geht auch außerhalb des Studios:** Auf der Seite **Generieren** steht der Knopf **⇄ Im Video tauschen** unter jedem fertigen Video.

## Wie es weitergeht

- [Wenn ein Clip nicht gelingt](clip-retten.md)
- [Schrift, die lesbar bleibt](schrift.md)
- [Im Video tauschen: alle Einzelheiten und gemessene Zeiten](../VIDEO_TAUSCHEN.md)
