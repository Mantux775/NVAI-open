# Ein altes Foto wird lebendig

*English: [../../tutorials/photo-alive.md](../../tutorials/photo-alive.md) · [Alle Tutorials](README.md)*

In [Alte Fotos](alte-fotos.md) haben wir das Foto ausgebessert, das Oma in einer Schublade gefunden hatte, und es hat schon seinen Platz in
unserem Film. Heute bewegt es sich: Die Spitzengardine weht, und die junge Oma schaut von ihren Keksen auf und lächelt dich an.

<p align="center">
  <a href="https://www.youtube.com/watch?v=6DK2TCygtzU"><img src="../../images/tutorial-photo-alive-video.jpg" width="640" alt="YouTube: Ein altes Foto wird lebendig"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=6DK2TCygtzU"><b>Das Tutorial auf YouTube ansehen</b></a> (knapp 2 Minuten, auf Englisch) oder unten Schritt für Schritt nachmachen.</sub></p>

## Was du brauchst

- **Das Foto als Datei.** Ausgebessert und eingefärbt wirkt es am schönsten, aber jedes gute Foto geht.
- **Zwei Modelle:** FLUX 3 Image Klein ergänzt, was an den Seiten fehlt, LTX-2.5 macht den Clip, gleich mit Ton. Wie du sie lädst, zeigt
  [Deine Grafikkarte und die richtigen Modelle](hardware.md).
- **Ein paar Minuten.** Auf einer RTX 5060 Ti mit 16 GB dauerte das Verbreitern des Fotos gut eine Minute und der Clip von fünf Sekunden rund
  fünf Minuten.

**Eine Bitte vorab:** Nimm nur Fotos von Menschen, die damit einverstanden sind, oder frag vorher die Familie. Was die Person im Clip tut, ist
nie passiert, das denkt sich das Modell aus. Wenn du den Clip anderen zeigst, sag es dazu.

Die Frau in diesem Tutorial gibt es nicht. Das Foto haben wir selbst gemacht und gealtert.

## 1. Das Foto wird das Startbild

![Das Foto wird aus dem Material links auf das Startbild der neuen Szene rechts gezogen](../../images/tutorial-photo-alive-drag-de.jpg)

1. Klick im Studio mit der rechten Maustaste auf die Bahn **Bild/Video**, gleich hinter deiner letzten Szene, und wähle **Neue Videoszene hier**.
2. Zieh das Foto (1) aus dem Material auf das Startbild (2) rechts.

Der Clip beginnt mit genau diesem Bild, nimm also die beste Fassung, die du hast.

**Hat dein Foto einen weißen Papierrand?** Schneide ihn vorher ab, zum Beispiel mit der Fotos-App von Windows, und lade die neue Datei mit
dem Knopf **⭱** über dem Material. Sonst wird im nächsten Schritt das ganze Bild neu gemalt, auch ihr Gesicht.

## 2. Den Rahmen füllen

![Der Dialog „Bild erweitern“: das Foto in der Mitte, schraffierte Flächen links und rechts](../../images/tutorial-photo-alive-extend-de.jpg)

Ein altes Foto ist schmaler als ein Film. Klick unter dem Startbild auf **Erweitern**. Die schraffierten Flächen (1) kommen dazu. Oben und unten
stößt das Foto schon an, du kannst also alles lassen, wie es ist. Klick auf **Erweitern** (2).

Dein Foto selbst bleibt unverändert. Sieh dir danach die beiden Nahtstellen groß an. Geht ein Regal nicht richtig weiter, lass es einfach noch
einmal rechnen.

## 3. Aufschreiben, was sich bewegt

![Der Text der Szene, darüber der Weg „Schleife“](../../images/tutorial-photo-alive-text-de.jpg)

Wenig. Je weniger passiert, desto mehr bleibt es das alte Foto. Das ist unser Text (1), zum Kopieren. Er ist auf Englisch, das versteht das Modell am
besten:

```text
The young woman in the light blue dress stands in the old kitchen and smiles warmly into the camera the whole time, holding the plate of cookies in both hands. She breathes calmly, blinks gently and tilts her head a little. The lace curtain at the window sways softly in the breeze, and behind the glass the green leaves move in the sunlight. The camera holds completely still. Sound: birds chirp outside, an old clock ticks softly in the kitchen.
```

Was wir beim Ausprobieren gelernt haben:

- **Lass um sie herum etwas geschehen.** Bei uns war es die Gardine. Die unscharfen Blätter draußen blieben still, obwohl sie im Text stehen: Was klein
  oder unscharf ist, bewegt sich oft nicht.
- **Schreib, wie sie die ganze Zeit schaut.** Bei *„her smile grows a little warmer“* wurde sie erst einmal ernst. Bei *„smiles warmly into the camera
  the whole time“* behielt sie ihr Lächeln.
- **„The camera holds completely still.“** Erst dadurch bleibt es ein Foto.
- **Schreib dazu, was man hören soll.** Die Vögel und die Uhr entstehen im selben Lauf wie das Bild.

## 4. „Schleife“ wählen

Das ist der Trick für das Gesicht. Ein Videomodell kennt deine Oma nicht. Es hat nur dieses eine Bild, und je weiter es sich davon entfernt, desto
mehr muss es raten. Mit **Schleife** (2) endet der Clip mit demselben Bild, mit dem er begonnen hat, und kommt nie weit weg.

![Dreimal dieselbe Frau: im Foto, im Clip mit „Schleife“ und im Clip ohne, dort sieht sie aus wie jemand anderes](../../images/tutorial-photo-alive-loop.jpg)

Links das Foto, in der Mitte der Clip mit **Schleife**, rechts derselbe Text ohne. Nach ein paar Sekunden ist die Kamera näher gekrochen, und uns
schaut eine andere Frau an.

## 5. Erzeugen und genau hinsehen

Klick auf **Erzeugen** (3). Während du wartest, bekommt die Gardine ihren Wind.

Dann der wichtigste Schritt: **Ist sie es noch?** Sieh dir Augen, Mund und Hände groß an, am Anfang, in der Mitte und am Ende. Hast du zwei
Fassungen, legt **Vergleichen** sie übereinander.

## 6. Das Bild fängt an zu atmen

![Die Zeitleiste: das stehende Foto, direkt dahinter der Clip mit einer weichen Überblendung](../../images/tutorial-photo-alive-dissolve-de.jpg)

1. Klick auf **In den Schnitt**. Der Clip liegt jetzt direkt hinter dem stehenden Foto.
2. Klick auf den Clip (1) und drück **Strg + D**. Das ergibt eine Überblendung von einer halben Sekunde.

Am schönsten ist es, wenn niemand den Schnitt bemerkt. Dafür muss das stehende Foto an seinem Ende genau so groß sein wie im Clip. Unseres kommt
langsam näher, wie in [Alte Fotos, Schritt 6](alte-fotos.md#6-ein-wenig-näher-kommen), bis 112 Prozent. Deine Zahl findest du so: Setz die Linie auf
das letzte Bild des Fotos, dann auf das erste des Clips, hin und her, bis sie nicht mehr springt.

## Gut zu wissen

- **Fang mit einer Person an, die groß im Bild ist.** Je kleiner ein Gesicht, desto weniger weiß das Modell darüber.
- **Sie dreht den Kopf, und ein Ohr erscheint, das nie jemand fotografiert hat?** Das ist erfunden. Bei kleinen Bewegungen kommt weniger davon vor.
- **Dein Original bleibt, wie es ist.** Das breite Foto und der Clip liegen als neue Dateien daneben.

## Wie es weitergeht

- [Alte Fotos: ausbessern, einfärben, in den Film holen](alte-fotos.md)
- [Den Film teilen](teilen.md): hochkant, Untertitel, ein Text für deinen Beitrag
- [Alle Tutorials](README.md)
