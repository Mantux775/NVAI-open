# Szenen: eine neue Szene für deinen Film

*English: [../../tutorials/scenes.md](../../tutorials/scenes.md) · [Alle Tutorials](README.md)*

Unser kleines Märchen endet damit, dass alle auf dem Sofa schlafen. Nur einer fehlt: Papa. In diesem Tutorial bekommt er
seine eigene Szene. Er kommt mit einer Decke herein und deckt seine Tochter sanft zu.

![Papa kommt mit einer blauen Decke herein, legt sie um seine Tochter und lehnt den Kopf an den der Mutter](../../images/tutorial-scenes-result.jpg)

<p align="center">
  <a href="https://www.youtube.com/watch?v=FlT0-Pr_qVE"><img src="../../images/tutorial-scenes-video.jpg" width="640" alt="Das Tutorial als Video auf YouTube: Papa deckt seine Tochter zu, die Mutter und die beiden Kinder schlafen auf dem Sofa"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=FlT0-Pr_qVE"><b>Das Tutorial auf YouTube ansehen</b></a> (2 Minuten, auf Englisch) oder unten Schritt für Schritt nachmachen.</sub></p>

Du brauchst dafür ein paar Klicks und ein, zwei Sätze. Eine RTX 5060 Ti mit 16 GB rechnet rund zwölf Minuten, alles auf
deinem eigenen Computer.

## Was du brauchst

- **NVAI-open ab 1.10.1.** Zum ersten Mal hier? [Der kleine Rundgang](rundgang.md) zeigt dir zuerst alles.
- **Einen Film im Studio** mit mindestens einer Szene. Noch keinen? [Von Fotos zum Trickfilm](../TRICKFILM.md) zeigt, wie
  dieser hier entstanden ist.
- **Die Modelle** FLUX 3 Image Klein für das Startbild, LTX-2.5 für die Clips, Qwen3-TTS für die Stimme und Stable Audio 3 für
  die Musik. Klicke oben auf die Speicheranzeige und dann auf **Einrichten …**: Der Assistent lädt die Fassungen, die zu
  deiner Karte passen.
- **Ein Mikrofon**, wenn du selbst erzählen willst.

## 1. Jeder hat eine Karte

Jeder im Film hat eine Charakterkarte: Gesicht, Kleidung, von vorn, von der Seite und von hinten. Deshalb sehen alle in
jeder Szene gleich aus. Bei uns sind es vier. Papa ist schon dabei, er hatte nur noch keine Szene.

![Die vier Charakterkarten des Projekts, daneben die Karte von Papa mit Name, Geschlecht und Alter](../../images/tutorial-scenes-cards-de.jpg)

Jemand Neues kommt in deinen Film? Klicke auf **Charakterblätter öffnen →** und dann auf **＋ Figur**. Mehr dazu steht in
[Charakterkarten](../CHARAKTERKARTEN.md).

## 2. Die Szene anlegen

1. Klicke mit der rechten Maustaste auf die Bahn **Bild/Video**, gleich hinter die letzte Szene.
2. Wähle **Neue Videoszene hier**.

![Rechtsklick hinter die letzte Szene, das Menü zeigt „Neue Videoszene hier“](../../images/tutorial-scenes-new-de.jpg)

Die neue Szene beginnt genau dort, wo die letzte aufhört. Rechts stehen ihre Einstellungen.

## 3. Sagen, was passiert

1. Schreibe es mit deinen eigenen Worten, in jeder Sprache:
   > Papa bringt eine Decke und deckt seine Tochter sanft zu. Mama, Ben und Lena schlafen auf dem Sofa, das geschlossene
   > Märchenbuch liegt auf Mamas Schoß.
2. Geh nach unten zu **Charakterkarten** und klicke alle an, die im Bild sind.
3. Klicke auf **Prompt ausbauen**. Aus deinen Sätzen wird eine volle Beschreibung auf Englisch.

![Der Satz, Papas Karte in der Szene und der ausgebaute Text](../../images/tutorial-scenes-text-de.jpg)

Lies den Text und ändere, was dir nicht gefällt. Im Video wird so aus „a folded blanket“ ein „a soft blue blanket“.

**Zwei Sätze sind besser als einer:** erst, was passiert, dann, wer wo ist. Mit dem ersten Satz allein legte das Modell die
Familie in ein Bett.

## 4. Das Startbild erzeugen

1. Setze den Haken bei **Gleicher Ort wie in Szene 4**. Das neue Bild übernimmt dann Raum, Licht und Personen aus dem letzten
   Bild der Szene davor.
2. Klicke auf **Startbild erzeugen**. Nach rund anderthalb Minuten stehen zwei Vorschläge da.
3. Klicke den an, der dir besser gefällt.

![Der Haken bei „Gleicher Ort wie in Szene 4“ und die zwei Vorschläge](../../images/tutorial-scenes-start-de.jpg)

**Jetzt genau hinsehen.** Mit ⛶ siehst du das Bild groß. Prüfe Gesichter, Augen und Hände: Der Clip wird nur so gut wie
dieses Bild.

![Das Startbild und drei vergrößerte Stellen: die Gesichter, Papas Augen, seine Hände mit der Decke](../../images/tutorial-scenes-check.jpg)

Etwas stimmt nicht? Klicke noch einmal auf **Startbild erzeugen**. Ein neues Bild dauert anderthalb Minuten, ein neuer Clip
viel länger.

## 5. Erst der Entwurf, dann der fertige Clip

1. Öffne **Optionen** und klicke auf **Entwurf zuerst**.
2. Klicke auf **Erzeugen**. Der Entwurf zeigt schon die echte Bewegung, er ist nur weicher.
3. Er gefällt dir? Klicke auf **⇧ Final**. Derselbe Clip wird scharf, in Full HD.

![Links die Option „Entwurf zuerst“ und der Knopf „Erzeugen“, rechts der fertige Entwurf mit dem Knopf „⇧ Final“](../../images/tutorial-scenes-draft-de.jpg)

![Derselbe Moment als Entwurf und als fertiger Clip: Haare, Strick und Decke werden scharf](../../images/tutorial-scenes-sharp-de.jpg)

Die Bewegung ist nicht so, wie du sie dir gedacht hast? Ändere den Text und klicke auf **Neu erzeugen**. Ein Entwurf kostet
dich anderthalb Minuten, nicht fünf.

## 6. Papa hereinkommen lassen

In seiner Szene ist Papa vom ersten Bild an da, in der Szene davor noch nicht. Direkt hintereinander taucht er aus dem
Nichts auf. Eine kurze Szene dazwischen löst das: Sie beginnt mit dem letzten Bild ohne ihn und endet mit dem ersten Bild
mit ihm.

**Zuerst die zwei Bilder.** Das ohne ihn liegt schon im Material: Der Haken bei **Gleicher Ort wie in Szene 4** hat es dort
abgelegt. Und so bekommst du das mit ihm:

1. Klicke unter Papas Szene auf **In den Schnitt**, dann unten im Schnitt auf seinen Clip.
2. Spring mit den Pfeiltasten **↑** und **↓** auf sein erstes Bild. Sie gehen von Schnitt zu Schnitt.
3. Klicke mit der rechten Maustaste ins Bild und wähle **Standbild hier ins Material**.
4. Drücke **Entf**. Der Clip verschwindet erst einmal aus dem Schnitt und kommt in Schritt 8 an der richtigen Stelle wieder.

![Rechtsklick auf Papas erstes Bild, das Menü zeigt „Standbild hier ins Material“](../../images/tutorial-scenes-still-de.jpg)

**Dann die Szene dazwischen.** Zieh Papas Szene drei Sekunden nach rechts.

1. Klicke mit der rechten Maustaste auf den Anfang der Lücke und wähle **Neue Videoszene hier**. Die neue Szene füllt die
   Lücke von selbst.
2. Wähle **Start und Ende**.
3. Zieh das Bild ohne Papa aus dem Material auf **Startbild**.
4. Zieh das Bild mit ihm auf **Endbild**.

![Die Lücke mit dem Menü „Neue Videoszene hier“, darunter die neue Szene, rechts „Start und Ende“ mit beiden Bildern](../../images/tutorial-scenes-walkin-de.jpg)

Schreibe jetzt, was passiert, klicke auf **Prompt ausbauen** und dann auf **Erzeugen**:

> Papa kommt leise von rechts mit einer blauen Decke herein und legt sie über seine Tochter. Mama, Ben und Lena schlafen
> weiter.

Dieser Clip kommt gleich fertig heraus, einen Entwurf gibt es hier nicht. Drei Sekunden reichen: Bei vier standen am Ende
alle still.

**Gut zu wissen für jeden Film:** Niemand sollte aus dem Nichts auftauchen. Lass die Leute hereinkommen oder zeig die nächste
Szene von einer anderen Seite.

## 7. Selbst erzählen

Klicke auf der Bahn **Sprecher** mit der rechten Maustaste dorthin, wo Papa hereinkommt, wähle **Neue Szene hier** und
schreibe den Satz:

> Und als alle schliefen, kam ganz leise Papa herein und deckte sie zu.

1. Wähle unter **Stimme** den Eintrag **selbst aufnehmen**. Stelle deine Sprache und dein Mikrofon ein.
2. Klicke auf **Aufnahme starten**, lies den kurzen Text vor und klicke auf **Fertig**.
3. Hör kurz rein und klicke auf **Übernehmen**.

![Drei Schritte: „selbst aufnehmen“ wählen, den Text vorlesen, die Aufnahme übernehmen](../../images/tutorial-scenes-voice-de.jpg)

Jetzt klickst du auf **Erzeugen**, und dein Satz wird mit deiner Stimme gesprochen. Beim nächsten Satz wählst du **gleich
wie Szene …**; neu aufnehmen musst du nicht.

- **Sprich so, wie es klingen soll.** Eine lebhafte Aufnahme gibt einen lebhaften Erzähler, eine müde einen müden.
- **Dein Akzent bleibt**, außer du wählst unter **Akzent oder Dialekt** etwas anderes.
- **Die Aufnahme bleibt in deinem Projektordner.** Nimm nur dich selbst auf oder Menschen, die damit einverstanden sind.

Kein Mikrofon zur Hand? Wähle **beschreiben** und sag in einem Satz, wie der Erzähler klingen soll.

## 8. In den Schnitt, und fertig

1. Dein Film ist jetzt länger, und die Musik muss mithalten: Zieh das rechte Ende der Musik bis zum Ende der letzten Szene und
   klicke auf **Neu erzeugen**.
2. Klicke auf **Übernehmen ↓**. Ein Fenster zeigt, was in den Schnitt kommt: die beiden Clips, dein Satz und die längere Musik.
   Bestätige es.
3. Klicke auf **Exportieren**.

![Der fertige Schnitt mit sechs Szenen, oben die Knöpfe „Übernehmen“ und „Exportieren“](../../images/tutorial-scenes-edit-de.jpg)

Die Musik wird von selbst leiser, solange jemand spricht. Der fertige Film liegt im Projektordner und steht im **Verlauf**.

**Weichere Nähte:** Klicke im Schnitt einen Clip an, öffne **Übergang** und setze den Haken bei **Übergang vom vorigen Clip**.
Wir haben 0,2 Sekunden vor Papas Auftritt genommen und 0,4 Sekunden danach.

## So lange hat es gedauert

Gemessen auf einer RTX 5060 Ti mit 16 GB:

| Schritt | Zeit |
|---|---|
| Zwei Startbilder | 1:37 min |
| Entwurf von Papas Szene | 1:39 min |
| Fertiger Clip, 5 Sekunden in 1920 × 1088 | 4:34 min |
| Papas Auftritt, 3 Sekunden in 1920 × 1088 | 2:58 min |
| Der Satz, samt Laden des Modells | 24 s |
| Die längere Musik | 9 s |
| Export des Films, 22 Sekunden lang | 30 s |
| **Zusammen** | **rund 12 min** |

Mit einer anderen Karte sieh auf die Knöpfe: Dort steht, wie lange ein Schritt bei dir dauert.

## Wenn etwas nicht stimmt

| Was du siehst | Was hilft |
|---|---|
| Der Raum sieht anders aus | Setze den Haken bei **Gleicher Ort wie in Szene …**, bevor du das Startbild erzeugst. |
| Jemand taucht aus dem Nichts auf | Lass ihn mit einer eigenen kurzen Szene hereinkommen, siehe Schritt 6. |
| Im Startbild fehlt jemand | Nenne alle in den ersten beiden Sätzen und klicke ihre Karten an. Was nach „Then …“ steht, passiert erst im Clip. |
| Augen oder Hände stimmen nicht | Erzeuge das Startbild noch einmal. Der Clip repariert sie nicht. |
| Es passiert zu viel auf einmal | Eine ruhige Handlung je Szene, dazu „The camera stays still.“ |

## Hier geht es weiter

- [Von Fotos zum Trickfilm](../TRICKFILM.md): So ist das ganze Märchen entstanden
- [Charakterkarten](../CHARAKTERKARTEN.md): Personen, Tiere und Dinge, die gleich bleiben
- [Das Studio](../STUDIO.md): alles, was es kann
- [Alle Tutorials](README.md)
