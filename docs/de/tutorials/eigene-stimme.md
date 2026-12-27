# Deine eigene Stimme erzählt

*English: [../../tutorials/your-voice.md](../../tutorials/your-voice.md) · [Alle Tutorials](README.md)*

Bisher hat ein Erzähler aus dem Computer unsere Geschichte erzählt. Heute machst du es selbst: Du liest einmal einen kurzen Text vor, und danach
klingt jeder Satz deines Films nach dir. Auch die, die du nie gesagt hast.

<p align="center">
  <a href="https://www.youtube.com/watch?v=QudjrfA-5as"><img src="../../images/tutorial-your-voice-video.jpg" width="640" alt="YouTube: Deine eigene Stimme erzählt"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=QudjrfA-5as"><b>Das Tutorial auf YouTube ansehen</b></a> (2 Minuten, auf Englisch) oder unten Schritt für Schritt nachmachen.</sub></p>

## Was du brauchst

- **Ein Mikrofon.** Das im Headset oder im Laptop reicht. Ein ruhiges Zimmer ist wichtiger als ein teures Mikrofon.
- **Das Sprachmodell Qwen3-TTS** (kostenlos, 10 Sprachen, auch Deutsch und Englisch). Wie du es lädst, zeigt
  [Deine Grafikkarte und die richtigen Modelle](hardware.md).
- **Zwei Minuten.** Auf einer RTX 5060 Ti brauchte der erste Satz zwischen 7 und 23 Sekunden, weil die Stimme erst laden muss. Die anderen fünf brauchten zusammen 13 Sekunden.

**Eine Bitte vorab:** Nimm nur Stimmen von Menschen, die Ja gesagt haben. Das gilt auch für die eigene Familie.

## 1. „Selbst aufnehmen“

![Der erste Satz ist auf der Bahn „Sprecher“ ausgewählt, rechts steht unter „Stimme“ „selbst aufnehmen“](../../images/tutorial-your-voice-choose-de.jpg)

1. Klick im Studio auf den ersten Satz auf der Bahn **Sprecher** (1).
2. Wähl rechts unter **Stimme** den Punkt **selbst aufnehmen** (2).

## 2. Den Text vorlesen

![Der Rekorder: Sprache, Mikrofon, der Text zum Vorlesen und der Knopf „Aufnahme starten“](../../images/tutorial-your-voice-record-de.jpg)

1. Wähl unter **Ich spreche** die Sprache, in der du sprichst, daneben dein **Mikrofon**. Der Browser fragt einmal, ob NVAI-open es benutzen darf.
2. Lies den Text (1) erst einmal leise. Gefällt er dir nicht, bringt **Anderer Text** einen neuen.
3. Klick auf **Aufnahme starten** (2), warte 3, 2, 1 ab und lies bis zum Ende. Dann **Fertig**.

Sprich so, wie du immer sprichst, als würdest du jemandem von deinem Tag erzählen. Liest du wie in den Nachrichten, klingt der ganze Film so.

NVAI-open hört mit und sagt dir, wenn etwas nicht stimmt: zu leise, zu laut, Geräusche im Hintergrund oder ausgelassener Text.

## 3. Gib deiner Stimme einen Namen

![Die fertige Aufnahme mit Player, Namen und dem Knopf „Übernehmen“](../../images/tutorial-your-voice-name-de.jpg)

Hör einmal rein, tipp einen Namen (1) und klick auf **Übernehmen** (2). Ab jetzt findest du sie unter **Meine Stimmen**: in jedem Projekt, beim
Generieren und im Assistenten. Dort kannst du sie auch umbenennen oder löschen.

## 4. Dein Akzent darf bleiben

![Die Auswahl „Akzent oder Dialekt“ steht auf „behalten“](../../images/tutorial-your-voice-accent-de.jpg)

Unter **Akzent oder Dialekt** entscheidest du, wie du später klingst:

- **behalten:** du, mit allem, was dazugehört. So machen wir es in allen Tutorials.
- **entfernen:** deine Stimme, aber gesprochen wie von jemandem, der mit der Sprache aufgewachsen ist. Dafür brauchst du das Modell Chatterbox,
  und es klingt etwas weniger nach dir, denn ein Akzent gehört zur Stimme.

Am besten klappt es, wenn du in der Sprache deines Films aufnimmst.

## 5. Erzeugen, erst einer, dann alle

![Fünf Sätze sind auf der Bahn „Sprecher“ ausgewählt, rechts der Knopf „Alle erzeugen“](../../images/tutorial-your-voice-all-de.jpg)

1. Klick beim ersten Satz auf **Erzeugen**. Ein Doppelklick auf den neuen Take spielt ihn ab. Noch nicht ganz richtig? Lass ihn noch einmal
   rechnen, jeder Lauf klingt ein wenig anders.
2. Wähl die anderen Sätze aus: nacheinander anklicken und dabei **Strg** halten (1). Dann **Alle erzeugen** (2).

In unserem Film stehen die anderen Sätze auf **gleich wie Szene …** und darunter auf dem ersten Satz. So legt der Assistent sie an, deshalb ziehen
sie von selbst nach. Steht bei dir etwas anderes, wähl bei jedem deine Stimme unter **Meine Stimmen**.

## 6. Ein Wort ändern

Du schreibst *„Doch eines Abends“*, und später gefällt dir *„Doch eines Winterabends“* besser? Tipp es einfach und klick auf **Erzeugen**. Kein
Mikrofon, kein zweiter Versuch, und niemand hört, dass der Satz neu ist.

## 7. In den Film

![Die Zeitleiste nach „Übernehmen“: Die neuen Sätze liegen auf der Spur „Sprecher“](../../images/tutorial-your-voice-conform-de.jpg)

Klick oben auf **Übernehmen**. Die neuen Sätze treten auf der Spur **Sprecher** (1) an die Stelle der alten. Ist ein Satz länger geworden, sieh nach,
ob er noch unter sein Bild passt.

## Gut zu wissen

- **Alles bleibt auf deinem Rechner.** Deine Aufnahme ist eine Datei in deinem eigenen Datenordner. Nichts wird hochgeladen.
- **Aufnehmen geht nur auf dem Rechner, auf dem NVAI-open läuft.** Für andere Rechner im Netz geben Browser das Mikrofon nicht frei. Eine fertige
  Datei vom Handy nimmst du über **aus einer Aufnahme**.
- **Du hast schon eine Aufnahme und kennst den genauen Wortlaut?** Bei **aus einer Aufnahme** kannst du eintippen, was darin gesagt wird, dann kommt
  auch die Sprechweise mit.
- **Im Video** liest NVAI-open selbst den Text ins Mikrofon, mit der Stimme unseres Erzählers. Die echte Aufnahme gehört einem echten Menschen und
  bleibt deshalb zu Hause.

## Wie es weitergeht

- Lass deine Figuren sprechen: Oma bekommt ihre eigene Stimme, und die Lippen folgen
- [Der Assistent: ein Film aus ein paar Sätzen](assistent.md), dort wählst du deine Stimme gleich am Anfang
- [Alle Tutorials](README.md)
