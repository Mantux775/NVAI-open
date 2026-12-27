# Wenn ein Clip nicht gelingt

*English: [../../tutorials/clip-goes-wrong.md](../../tutorials/clip-goes-wrong.md) · [Alle Tutorials](README.md)*

Nicht jeder Clip gelingt beim ersten Versuch. Meine auch nicht. Diese Seite zeigt, wo ich zuerst hinschaue und welcher kleine Schritt wann hilft.

<p align="center">
  <a href="https://www.youtube.com/watch?v=smOeazFuHh8"><img src="../../images/tutorial-clip-goes-wrong-video.jpg" width="640" alt="YouTube: Wenn ein Clip nicht gelingt"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=smOeazFuHh8"><b>Das Tutorial auf YouTube ansehen</b></a> (1½ Minuten, auf Englisch) oder unten Schritt für Schritt nachmachen.</sub></p>

## Was du brauchst

- Ein Projekt mit ein, zwei Szenen, zum Beispiel aus [Studio, erste Schritte](erste-schritte.md).
- Eine Charakterkarte für jeden, der im Bild ist, damit das Gesicht gleich bleibt: [Charakterkarten](charakterkarten.md).
- LTX-2.5 für die Clips und FLUX 3 Image Klein für Startbilder und Gesichter.

## 1. Zuerst das Startbild ansehen

![Das Startbild füllt das Fenster, und Lena sitzt zweimal am Tisch](../../images/tutorial-clip-goes-wrong-eyes-de.jpg)

Klick rechts auf das Startbild. Es öffnet sich so groß wie dein Fenster. Schau dir Augen und Hände an und zähl nach: Sind so viele Personen da,
wie es sein sollen? In unserem sitzt Lena zweimal am Tisch.

Bleib nicht bei den Augen stehen. Sieh dir den ganzen Kopf an: ein Scheitel, zwei Ohren, die Haare so wie auf der Karte.

**Was hier falsch ist, bleibt im ganzen Clip falsch.** Das Videomodell führt das Bild weiter, es repariert nichts. Aus so einem Bild also lieber
keinen Clip rechnen.

## 2. Näher ran

![Der neue Text, zwei neue Vorschläge, einer ist gewählt](../../images/tutorial-clip-goes-wrong-closer-de.jpg)

1. Schreib, was groß im Bild sein soll: *Medium close-up: Lena sits at the kitchen table and holds a big cup of hot cocoa in both hands.*
2. Klick auf **Startbild erzeugen**. Zwei Vorschläge kommen zurück, hier nach rund zwei Minuten.
3. Klick auf den besseren.

Ein Gesicht braucht Platz. Wenige Personen, groß im Bild, das klappt am besten. Wer gern misst: In einem Film mit 1080p sollten die Augen etwa
70 Pixel oder mehr auseinanderliegen.

## 3. Der Clip macht, was er will? Schreib, was sich bewegt

![Der Text der Szene, jetzt mit allem, was sich bewegt](../../images/tutorial-clip-goes-wrong-text-de.jpg)

Unser erster Text war *Lena sits at the table.* Alles andere überlässt das dem Modell: Sie hebt die Tasse, stellt sie ab und hebt sie wieder, und der Vorhang hängt still.

Schreib, was sich bewegt, eins nach dem anderen. Englisch verstehen die Modelle am besten:

| | Zum Beispiel |
|---|---|
| was sie tut | *blows on the hot cocoa, takes a small sip and looks up with a happy smile* |
| was sich um sie herum bewegt | *the white curtain sways in the wind, steam curls up from the cup, snowflakes drift past the window* |
| was die Kamera macht | *the camera holds still* |
| was man hört | *a crackling stove, a soft sip* |

Keine Lust zu schreiben? **Prompt ausbauen** macht aus ein paar Wörtern eine ganze Beschreibung.

## 4. Noch einmal, dann vergleichen

![Zwei Takes der Szene und der Knopf „Vergleichen“](../../images/tutorial-clip-goes-wrong-compare-de.jpg)

1. **Neu erzeugen** macht einen weiteren Take. Der erste bleibt, nichts geht verloren.
2. **Vergleichen** legt beide übereinander. Mit **1** und **2** schaltest du um, im selben Moment.
3. **Diesen Take wählen** nimmt den besseren.

Ein Clip von fünf Sekunden hat auf einer RTX 5060 Ti mit 16 GB in bester Qualität knapp sieben Minuten gebraucht.

## 5. Nur das Gesicht stimmt nicht

![Derselbe Moment zweimal: vorher und mit neu gezeichnetem Gesicht](../../images/tutorial-clip-goes-wrong-face.jpg)

Manchmal ist ein Clip richtig schön, die Bewegung, das Licht, alles, und nur das Gesicht ist weich. Dann brauchst du keinen neuen Clip.

1. Klick auf die Szene und öffne rechts **Gesicht nachrechnen**.
2. Hat die Szene eine Charakterkarte, liegt das richtige Gesicht schon da. Sonst zieh ein Foto der Person in das Feld.
3. Klick auf **☺ Gesicht nachrechnen**. Nach gut zwei Minuten ist ein neuer Take da, in dem nur das Gesicht neu ist.

Ab Version 1.12.4 können es vier Minuten werden, wenn die Kamera näher kommt, denn das Gesicht wird dann an mehreren Stellen gezeichnet. Und
blinzelt der Clip, blinzelt er danach immer noch.

Übrigens: In der besten Qualität (**Optionen → DFR**) werden so kleine Gesichter oft gleich klarer.

Das ist für Clips, in denen niemand spricht, denn der Mund bewegt sich danach nicht. Spricht jemand, nimm **Mit Ton**.

## 6. Eine schlechte Sekunde? Schneid sie weg

![Das Ende des letzten Clips wird nach links gezogen](../../images/tutorial-clip-goes-wrong-cut-de.jpg)

Oft ist ein Clip vier Sekunden lang gut, und dann passiert etwas Komisches. Fass ihn in der Zeitleiste am Rand an und zieh ihn kürzer. Gelöscht wird
dabei nichts, du kannst ihn jederzeit wieder aufziehen.

## 7. Wenn wirklich etwas nicht geht

![Das Fenster „Problem melden“ mit einem fertigen Bericht](../../images/tutorial-clip-goes-wrong-report-de.jpg)

1. Klick oben rechts auf **Problem melden** und schreib einen Satz dazu, was passiert ist.
2. Klick auf **Bericht erstellen**. Du siehst alles, was darin steht, bevor es jemand anderes sieht. Dein Name, deine Ordner, Adressen und
   Zugangsschlüssel sind ersetzt, deine Texte und Bilder sind nicht dabei.
3. **Bericht herunterladen** speichert die Datei, **Auf GitHub melden** öffnet ein neues Ticket. Zieh die Datei hinein, dann schauen wir nach.

## Welcher Schritt hilft wann

| Was du siehst | Was hilft |
|---|---|
| Augen, Hände oder der Kopf stimmen im Startbild nicht | ein neues Startbild, näher dran |
| Niemand bewegt sich | ein längerer Text: was sich bewegt, eins nach dem anderen |
| Die Kamera fährt, obwohl sie stehen soll | *the camera holds still* und dasselbe Bild als Start- und Endbild |
| Etwas ist da, das niemand bestellt hat | sein Name kommt nicht in den Text. Das Modell liest das Wort, nicht das „kein“ davor |
| Auf einmal sind es zwei Tassen | dazuschreiben, wie viele es sind: *exactly one cup* |
| Nur das Gesicht wird weich | **Gesicht nachrechnen** |
| Nur das Ende ist schlecht | wegschneiden |
| Alles stimmt, und gut ist es trotzdem nicht | **Neu erzeugen**, jeder Versuch wird anders |

## Wie es weitergeht

Ein misslungener Take ist kein Fehler, sondern ein Entwurf.

- [Charakterkarten](charakterkarten.md): damit jeder sein Gesicht behält
- [Die Zeitleiste](zeitleiste.md): schneiden, überblenden, Ton
- [Alle Tutorials](README.md)
