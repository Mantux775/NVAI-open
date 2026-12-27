# Schrift, die lesbar bleibt

*English: [../../tutorials/lettering.md](../../tutorials/lettering.md) · [Alle Tutorials](README.md)*

Oma hat ihre Keksdose auf dem Tisch stehen lassen, und auf einmal steht dort „Please shave“ statt „Please share“, also „bitte rasieren“ statt
„bitte teilen“. Videomodelle machen das mit kleinen Buchstaben. Heute bekommt die Dose ihre echten Worte zurück, aus einem Bild, das du schon hast.

<p align="center">
  <a href="https://www.youtube.com/watch?v=loG5B4s_QWU"><img src="../../images/tutorial-lettering-video.jpg" width="640" alt="YouTube: Schrift, die lesbar bleibt"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=loG5B4s_QWU"><b>Das Tutorial auf YouTube ansehen</b></a> (knapp 2 Minuten, auf Englisch) oder unten Schritt für Schritt nachmachen.</sub></p>

## Was du brauchst

- **NVAI-open.** Der Film zeigt schon die nächste Version 1.12.4, die ein helles Produkt auf hellem Hintergrund von selbst findet. In Version 1.12.3
  ziehst du in deinem Bild ein Rechteck um den Druck (Schritt 3); kleine Zeichnungen auf einem Etikett können dort blass werden.
- **Eine Videoszene mit einem Etikett darin:** eine Dose, eine Flasche, ein Buch, ein Schild an der Wand.
- **Ein scharfes Bild derselben Seite.** Ein Foto vom Handy reicht, oder das Produktbild aus dem Laden.
- **Kein weiteres Modell.** Dieser Schritt nutzt nur den Prozessor, deine Grafikkarte bleibt frei. Unser Clip von 6 Sekunden in 1080p brauchte auf
  einem Ryzen 7 5700X knapp zwei Minuten.

## 1. Warum kleine Schrift zerläuft

![Dieselbe Stelle im Clip: oben die Buchstaben des Videomodells, „Bahed every Sonday since 1942“, darunter der echte Druck aus dem Bild](../../images/tutorial-lettering-melt.jpg)

Ein Videomodell malt in jedem Bild alles neu, auch Buchstaben. Große bleiben meist richtig. Kleine halten, solange sich nichts bewegt, und
zerlaufen, sobald die Kamera fährt. Ein besserer Prompt ändert daran kaum etwas, ein zweiter Versuch nur selten.

Such also nicht nach dem Glückstreffer. Nimm einen Clip, in dem alles andere stimmt, und leg den echten Druck danach wieder auf.

## 2. Dein Bild vom Produkt

Dieses Bild entscheidet alles, denn aus ihm kommt jeder Buchstabe:

- **Scharf:** Die kleinste Zeile darin ist lesbar.
- **Gerade von vorn,** und dieselbe Seite, die auch das Video zeigt.
- **Vor schlichtem Hintergrund,** wenn es geht. Dann findet NVAI-open das Produkt von selbst, auch ein helles auf hellem Grund.

Es ist ein Foto mit der Küche drumherum? Das geht auch: Du ziehst gleich ein Rechteck um den Druck.

Es gibt kein echtes Produkt, weil die Dose nur in deiner Geschichte vorkommt? Unsere haben wir mit *Krea 2 Turbo* gemacht, jede Textzeile in
Anführungszeichen. Es schrieb alle richtig, viermal von vier.

## 3. Den Druck wieder auflegen

![Rechts die Szene mit dem aufgeklappten Abschnitt „Druck wiederherstellen“: das Bild der Dose im Feld für die Vorlage, darunter der Knopf](../../images/tutorial-lettering-section-de.jpg)

1. Klick die Szene an und klapp rechts den Abschnitt **Druck wiederherstellen** auf.
2. Zieh dein Bild aus dem Material (1) in das Feld **Vorlage** (2). Liegt es noch auf deinem Rechner? **Auswählen oder hochladen …** holt es.
3. Bei einem Foto mit etwas drumherum: Zieh im kleinen Bild ein Rechteck um allen Druck.
4. Klick **Druck wiederherstellen** (3).

Du kannst währenddessen weiterarbeiten, auch auf der Grafikkarte. Danach liegt ein neuer Take neben dem alten, verloren geht nichts.

## 4. Genau hinsehen

Halt die beiden Takes nebeneinander: Klick **Vergleichen**, wechsle mit den Tasten 1 und 2, und klick ins Bild, um eine Stelle zu vergrößern.
Lies jede Zeile, Buchstabe für Buchstabe.

Die Wörter bewegen sich mit der Dose und sind genau so weich wie das Bild drumherum. Das ist Absicht: Schärfere Buchstaben sähen aus wie
aufgeklebt.

## 5. Wenn das Etikett nicht gefunden wird

![Großes Bild der Szene mit einem Rechteck um die Dose, oben rechts der Knopf „Fertig“](../../images/tutorial-lettering-box-de.jpg)

Über dem Feld steht, ob der Druck gefunden wurde, zum Beispiel *Druck in 1 von 1 Einstellungen gefunden*. Fehlt eine, etwa weil das Produkt klein im
Bild ist:

1. Klapp **Suchbereiche** auf und klick **⤢ Groß ziehen**.
2. Zieh ein grobes Rechteck um das Produkt, etwas größer als das Produkt selbst.
3. Klick **Fertig** und dann noch einmal **Druck wiederherstellen**.

Versuch es zuerst ohne Rechteck. Die meisten Etiketten findet NVAI-open von selbst.

## 6. Ab in den Film

Klick **Übernehmen**, bestätige mit **Übernehmen (1)**, und der Take mit der richtigen Schrift liegt im Schnitt, genau da, wo der alte war.

## Ein ganzer Film über ein Produkt

![Die Wege des Assistenten, „Produkt mit echtem Druck“ ist gewählt](../../images/tutorial-lettering-assistant-de.jpg)

Für einen Werbeclip oder einen Film, in dem das Produkt immer wiederkommt, hat der [Assistent](assistent.md) einen eigenen Weg: **Produkt mit echtem
Druck**. Du gibst ihm das Bild einmal. Nach jedem fertigen Clip legt er den echten Druck von selbst wieder auf.

## Gut zu wissen

- **Das Produkt dreht sich?** Ab etwa 30° braucht die andere Seite ein eigenes Bild.
- **Schau zuerst ins Startbild.** Die Form des Etiketts und die großen Buchstaben müssen dort stimmen, die kleinen lassen sich danach berichtigen.
- **Etwas davor,** eine Hand oder ein Glas, bleibt davor.
- **Nahaufnahmen, in denen die Schrift schon stimmt,** bleiben, wie sie sind.
- **Es geht auch außerhalb des Studios:** Auf der Seite **Generieren** steht der Knopf **Druck wiederherstellen** unter jedem fertigen Video.
- **Jede Sprache, jede Schrift:** Nichts wird gelesen oder übersetzt, das Bild selbst kommt auf das Etikett.

## Wie es weitergeht

- [Wenn ein Clip nicht gelingt](clip-retten.md): Entwurf, Startbild und Gesicht genauso in Ordnung bringen
- [Ein altes Foto wird lebendig](foto-lebendig.md)
- [Deinen Film teilen](teilen.md)
- [Alle Einstellungen von „Druck wiederherstellen“](../STUDIO.md)
