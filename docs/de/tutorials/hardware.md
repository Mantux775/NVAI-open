# Deine Grafikkarte und die richtigen Modelle

*English: [../../tutorials/hardware.md](../../tutorials/hardware.md) · [Alle Tutorials](README.md)*

Ein Modell ist wie ein Handwerker: Eins malt, eins filmt, eins macht Musik. In diesem Tutorial findet der Assistent das richtige
Team für deinen Rechner. Über Grafikkarten musst du nichts wissen.

<p align="center">
  <a href="https://www.youtube.com/watch?v=kEA7QoPs-Yc"><img src="../../images/tutorial-hardware-video.jpg" width="640" alt="YouTube: Deine Grafikkarte und die richtigen Modelle"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=kEA7QoPs-Yc"><b>Das Tutorial auf YouTube ansehen</b></a> (knapp 2 Minuten, auf Englisch) oder unten Schritt für Schritt nachmachen.</sub></p>

## Bevor es losgeht

- **NVAI-open installieren** und öffnen. [Hier geht es zum Download](../../../README.md#download).
- **Freier Platz:** Ein Modell für Bilder und eins für Videos brauchen rund 60 GB, alle empfohlenen zusammen rund 110 GB.
- **Etwas Geduld:** 60 GB dauern bei 100 MBit/s etwa anderthalb Stunden. Du kannst nebenbei etwas anderes machen.

## 1. Den Assistenten öffnen

1. Klick oben auf die Speicheranzeige. Sie zeigt, wie voll der Speicher deiner Grafikkarte ist.
2. Klick auf **Einrichten …**.

![Die Speicheranzeige oben, darunter das Menü mit „Einrichten …“](../../images/tutorial-hardware-open-de.jpg)

Nach dem ersten Start meldet sich der Assistent von selbst. Hier öffnest du ihn jederzeit wieder.

## 2. Er schaut sich deinen Rechner an

![Schritt 1 des Assistenten: Grafikkarte, Arbeitsspeicher und Laufwerk, jeweils mit grünem Haken](../../images/tutorial-hardware-check-de.jpg)

1. **Deine Grafikkarte:** Sie macht die eigentliche Arbeit.
2. **Dein Arbeitsspeicher:** Modelle, die nicht ganz auf die Grafikkarte passen, leihen sich hier Platz.
3. **Dein Laufwerk:** Modelle sind groß, ein schnelles Laufwerk spart dir viel Warten.

Ein grüner Haken heißt: alles gut. Bremst dich etwas aus, zum Beispiel ein USB-Laufwerk, sagt es der Assistent und auch, was
hilft. Unter **Modelle → Speicherorte** kannst du die Modelle auf ein schnelleres Laufwerk legen.

## 3. Was möchtest du machen?

![Schritt 2: die Aufgaben, „Automatisch“ und „Selbst wählen“, rechts Größe und Zeit](../../images/tutorial-hardware-tasks-de.jpg)

1. **Deine Aufgaben:** Videos, Bilder, Musik, Geräusche, eine Stimme. Was du nicht brauchst, hakst du ab.
2. **Automatisch** nimmt die beste Fassung für deine Karte.
3. **Selbst wählen** lässt dich je Aufgabe ein anderes Modell nehmen.
4. **Größe und Zeit:** wie groß der Download ist und wie lange ein typischer Auftrag auf deiner Karte dauert.

## 4. Derselbe Handwerker, ein anderer Werkzeugkasten

Dasselbe Modell gibt es in verschiedenen Paketen. Sie sind gleich gut, aber jedes passt zu anderen Karten:

![Die Liste der Fassungen: LTX-2.5 als NVFP4, W4A8 und INT8](../../images/tutorial-hardware-versions-de.jpg)

| Deine Karte | Das Paket dafür |
|---|---|
| NVIDIA RTX 50 | **NVFP4** |
| NVIDIA RTX 20, 30 und 40 | **INT8**, bei LTX-2.5 mit bis zu 16 GB auch **W4A8** |
| Radeon RX 7000 und 9000 | **FP8** oder **bf16** für Bilder, **INT8** für Videos |
| Ältere Radeons und Intel Arc | **GGUF**, erkennbar am Zusatz „Vulkan“ |

Merken musst du dir das nicht. **Automatisch** weiß es, und unter **Modelle** steht an der richtigen Fassung *empfohlen*.

## 5. Klein anfangen

![Nur Videos und Bilder sind angehakt, der Download schrumpft von 107 auf 62 GB](../../images/tutorial-hardware-size-de.jpg)

Bevor etwas geladen wird, siehst du, wie groß es ist. Für den Anfang reichen ein Modell für Bilder und eins für Videos. Musik und
Stimmen können später dazukommen, der Assistent ist immer da.

Dann klickst du auf **Laden und einrichten**. Die Downloads laufen im Hintergrund, oben zeigt eine Leiste, wie weit sie sind.

## 6. Hersteller, die vorher fragen

Manche Hersteller möchten, dass du ihren Bedingungen zustimmst, zum Beispiel die von LTX-2.5 und FLUX 3. An diesen Modellen
schreibt der Assistent **Hugging-Face-Konto und Lizenz nötig**.

Das machst du einmal, mit einem kostenlosen Konto, und es dauert etwa fünf Minuten. [Diese Anleitung](../HUGGINGFACE.md) zeigt
jeden Klick.

Du möchtest kein Konto? Dann nimm für Bilder **Qwen-Image-2512** und für Videos **Wan 2.2 TI2V 5B**. Beide laden ohne.

## 7. Das Testbild

![Schritt 3: Der Testlauf ist fertig, daneben das Bild und die Sekunden](../../images/tutorial-hardware-test-de.jpg)

Am Ende klickst du auf **Testlauf starten**. Erscheint das Bild, läuft alles, und du siehst, wie lange deine Karte gebraucht hat.

## 8. Später: alle an einem Ort

Unter **Modelle** findest du das ganze Team wieder. **Für deine Karte** zeigt nur die, die zu deiner Karte passen.

![Ein Modell unter „Modelle“ mit Größe, Lizenz, Zeit und den Knöpfen „Aktivieren“ und „Löschen“](../../images/tutorial-hardware-models-de.jpg)

1. **Zeit:** wie lange ein typisches Bild oder ein Clip auf deiner Karte dauert.
2. **Größe** des Downloads.
3. **Lizenz:** Ein Klick öffnet sie. Wichtig wird sie, wenn du verkaufen möchtest, was du machst.
4. **Aktivieren** stellt dieses Modell nach vorn.
5. **Löschen** gibt dir den Platz zurück. Du kannst es jederzeit neu laden.

## 9. LoRAs: kleine Zusätze

Eine LoRA bringt einem Modell noch etwas bei: einen Stil, eine Kamerafahrt oder eine bestimmte Figur. Sie ist klein, und du
schaltest sie ein, wenn du sie brauchst.

![Derselbe Leuchtturm zweimal, einmal aus Knete und einmal als Scherenschnitt](../../images/tutorial-hardware-loras.jpg)

Du findest sie unter **Modelle → LoRA**. Mehr dazu: [LoRAs erklärt](../LORAS.md).

## 10. Eine Radeon oder eine Intel-Karte?

Die gehen auch, mit den Modellen, die zu ihnen passen. Der Assistent erkennt deine Karte und bietet nur an, was darauf läuft.

![Dieselbe Seite auf einer Radeon und einer Intel Arc: Dort sind andere Modelle empfohlen](../../images/tutorial-hardware-cards-de.jpg)

Welche Karte was kann, mit gemessenen Zeiten: [Welche Modelle auf welcher Karte](../KARTEN.md).

Und wenn deine Karte für ein Projekt zu klein ist: Im Kasten **Remote-GPU** auf derselben Seite verbindest du für ein paar Stunden eine
starke gemietete. [Remote-GPU](../REMOTE_GPU.md) zeigt, wie es geht und was dabei privat bleibt.

## 11. Wenn ein Spiel die Karte braucht

Ein Spiel und ein Video gleichzeitig machen beides langsam. Deshalb schaut NVAI-open erst nach und fragt, bevor es loslegt:

![Die Frage „Die GPU ist nicht frei“ mit dem Namen des Spiels](../../images/tutorial-hardware-busy-de.jpg)

Beende das Spiel und klick noch einmal, oder wähle **Trotzdem rechnen**.

## Wie es weitergeht

- [Studio, erste Schritte](erste-schritte.md): Dein erster kleiner Film aus einem Satz
- [Rundgang: Wo ist was](rundgang.md)
- [Alle Modelle mit ihren Stärken](../MODELLE.md) und [die besten Einstellungen](../EINSTELLUNGEN.md)
- [Alle Tutorials](README.md)
