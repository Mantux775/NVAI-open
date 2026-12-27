# Alte Fotos: ausbessern, einfärben, in den Film holen

*English: [../../tutorials/old-photos.md](../../tutorials/old-photos.md) · [Alle Tutorials](README.md)*

Oma hat nicht nur Kekse mitgebracht. In einer Schublade hat sie auch ein altes Foto gefunden: geknickt, zerkratzt, eine Ecke abgerissen.
Heute holen wir es zurück, geben ihm seine Farben und lassen es in unserem Film mitspielen.

<p align="center">
  <a href="https://www.youtube.com/watch?v=phnoj4Hh854"><img src="../../images/tutorial-old-photos-video.jpg" width="640" alt="YouTube: Alte Fotos"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=phnoj4Hh854"><b>Das Tutorial auf YouTube ansehen</b></a> (1½ Minuten, auf Englisch) oder unten Schritt für Schritt nachmachen.</sub></p>

## Was du brauchst

- **Das Foto als Datei.** Scanne es ein, oder fotografiere es gerade von oben bei Tageslicht, ohne Blitz. Je größer, desto besser.
- **Zwei Modelle:** FLUX 3 Image Klein bessert aus und färbt ein, SeedVR2 schärft. Wie du sie lädst, zeigt [Deine Grafikkarte und die
  richtigen Modelle](hardware.md).
- **Ein paar Minuten.** Auf einer RTX 5060 Ti mit 16 GB dauerten zwei Fassungen mit allen drei Schritten 3 Minuten 40.

Das Foto in diesem Tutorial ist ein Beispielbild, das wir selbst gemacht und gealtert haben. Deine echten bleiben bei dir: Alles wird auf
deinem eigenen Rechner gerechnet.

## 1. Das Foto wählen

![Die Seite „Restaurieren“ mit der Kachel und dem gewählten Foto](../../images/tutorial-old-photos-restore-de.jpg)

1. Öffne **Generieren** und klick auf die Kachel **Restaurieren**.
2. Klick in der Liste auf dein Foto. Ist es noch nicht da, hol es mit **Bild hochladen**.

Unter **Ablegen in** wählst du das Projekt, zu dem das Ergebnis gehört.

## 2. Drei Schritte, jeder mit eigenem Haken

![Die drei Schritte mit ihren Haken, „Automatisch“ ist gewählt](../../images/tutorial-old-photos-steps-de.jpg)

1. **Schäden entfernen:** Kratzer, Knicke, Staub, abgerissene Ecken. Der Haken sitzt schon. Lass ihn auf **Automatisch**: NVAI-open sieht sich das Foto
   an und entscheidet, wie viel ausgebessert werden muss. Wenn du selbst entscheiden willst:

   | | Wann |
   |---|---|
   | **Schonend** | Staub, Kratzer, Knicke auf einem sonst guten Foto: Nur diese Stellen werden ersetzt, die Gesichter bleiben, wie sie sind |
   | **Gründlich** | Wasserflecken, feine Risse überall, ein ausgeblichenes Foto: Das ganze Bild wird neu gezeichnet |

2. **Einfärben:** Ein Schwarz-Weiß-Foto bekommt Farben. Neu ist nur die Farbe, Licht und Schatten kommen aus deinem Foto.
3. **Schärfen und vergrößern:** 2× ist eine gute Wahl.

## 3. Bei den Farben helfen

![Das Feld für Hinweise mit Omas Satz, zwei Varianten und der grüne Knopf](../../images/tutorial-old-photos-colors-de.jpg)

1. Einem grauen Kleid sieht niemand an, dass es blau war. Aber vielleicht weiß es noch jemand in deiner Familie. Schreib es auf, am besten auf
   Englisch: *her dress is light blue with a white collar, the cookies are golden brown*. In unseren Tests lagen die Farben mit solchen
   Hinweisen deutlich näher am Original.
2. Klick auf **+**, bis dort **2 Varianten** steht.
3. Klick auf **Foto restaurieren**. Auf dem Knopf steht, wie lange es dauert.

## 4. Die Gesichter ansehen

![Dreimal dasselbe Gesicht: im alten Foto und in den beiden Fassungen](../../images/tutorial-old-photos-faces.jpg)

Klick über den Ergebnissen auf **Vergleichen**. Beide Fassungen und das Original liegen jetzt übereinander, und mit **1**, **2** und **3** wechselst du
zwischen ihnen. Ein Klick auf ein Gesicht macht es groß.

Das ist der wichtigste Schritt. Das Modell zeichnet, was unter den Kratzern lag, und manchmal zeichnet es ein Gesicht, das nach jemand
anderem aussieht. **Es soll immer noch sie sein.** Wenn nicht, nimm die andere Fassung oder lass es noch einmal rechnen. Schau auch auf
Schrift: Ein kleines Zeichen kann verloren gehen.

Dein Original bleibt, wie es ist. Das restaurierte Foto liegt als neue Datei daneben.

![Das Foto vorher und nachher](../../images/tutorial-old-photos-before-after.jpg)

## 5. Ab in den Film

![Das Foto wird aus dem Material links ans Ende des Films gezogen](../../images/tutorial-old-photos-drag-de.jpg)

1. Geh ins Studio. Links im Material wartet das Foto schon.
2. Zieh es in die Zeitleiste, direkt hinter den letzten Clip. Ein Foto steht fünf Sekunden; zieh an seinem Rand, wenn es länger bleiben soll.

## 6. Ein wenig näher kommen

![Der Abschnitt „Skalieren“ mit den beiden Keyframes](../../images/tutorial-old-photos-scale-de.jpg)

Ein Standbild wirkt lebendig, sobald es sich ein kleines bisschen bewegt.

1. Klick in der Zeitleiste auf das Foto und setz die rote Linie an seinen Anfang.
2. Klick rechts unter **Skalieren** auf **◆ Keyframe setzen**. So fängt es an.
3. Setz die Linie ans Ende des Fotos und tippe **125** ins Feld. Der zweite Punkt setzt sich von selbst.

Jetzt kommt es langsam näher, ganz von allein. Weniger ist mehr: 110 bis 125 Prozent reichen.

## Gut zu wissen

- **Zwei Personen im Bild?** Vergleiche jedes Gesicht, nicht nur das vorderste.
- **Nur die Farben stimmen nicht?** Schreib einen anderen Hinweis und lass es noch einmal rechnen.
- **Schon farbig, nur verstaubt?** Lass **Einfärben** aus.
- **Ein sehr kleines Foto** gewinnt am meisten durch **Schärfen und vergrößern**. Was fehlt, ergänzt das Modell, also schau zweimal hin.

## Wie es weitergeht

Schau mal in deine Schubladen. Vielleicht liegt dort eine Geschichte.

- [Generieren und das Studio](generieren.md)
- [Die Zeitleiste](zeitleiste.md): Überblendungen, Titel, Ton
- [Alle Tutorials](README.md)
