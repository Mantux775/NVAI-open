# Ein Tutorial-Video machen

*English: [README.md](README.md)*

Dieses Werkzeug macht aus ein paar Sätzen ein fertiges Tutorial über NVAI-open: scharfe Bilder der App, eine ruhige Kamera, ein
Mauszeiger, eine Erzählstimme und Musik. Alles entsteht auf deinem eigenen Computer, mit NVAI-open selbst. Der Film liegt am Ende
als normales Projekt in deinem Studio, du kannst ihn dort also von Hand weiterschneiden.

Es ist keine Bildschirmaufnahme. Das Werkzeug klickt sich in einem unsichtbaren Browser durch die App und fotografiert jeden
Schritt (3840 × 2160). Mauszeiger, Kamera und Zeiten kommen erst danach dazu und richten sich nach den gesprochenen Wörtern. Sagst
du einen Satz anders, folgt das Bild von allein. So ist auch das erste Tutorial entstanden:
[Szenen](../../../docs/de/tutorials/szenen.md).

## Was du brauchst

- NVAI-open ab 1.10.1 unter Windows, dazu Chrome oder Edge. Getestet mit Windows 11 und einer RTX 5060 Ti 16 GB, andere Karten sollten gehen,
  sind aber nicht getestet.
- Qwen3-TTS für die Stimme und Stable Audio 3 für die Musik, beide unter „Modelle“. Du kannst die Sätze auch selbst einlesen und
  die Musik weglassen, dann brauchst du keins von beiden.
- Rund 1 GB freien Platz je Minute Film.
- Diesen Ordner. Er gehört zum Quelltext: auf der Projektseite „Code“, dann „Download ZIP“.

## Das Beispiel ausprobieren

Starte NVAI-open, klicke mit rechts in diesen Ordner, wähle „In Terminal öffnen“ und tippe:

```
.\tutorial new    C:\Tutorials\erstes
.\tutorial record C:\Tutorials\erstes
.\tutorial speak  C:\Tutorials\erstes
.\tutorial clips  C:\Tutorials\erstes
.\tutorial film   C:\Tutorials\erstes
```

Nach drei bis vier Minuten liegt in `C:\Tutorials\erstes\film` ein Film von knapp 20 Sekunden, dazu Untertitel und Übersichtsbilder.

<details><summary>Gemessene Zeiten des Beispiels (RTX 5060 Ti 16 GB)</summary>

| Schritt | Zeit |
|---|---|
| `record`, 66 Bilder | 29 s |
| `speak`, 4 Sätze, Stimme aus einer Beschreibung (samt Laden des Modells) | 34 s |
| `speak`, deine eigene Stimme mit ihrem Akzent (Qwen3-TTS) | 38 s für den ersten Satz, dann je rund 3 s |
| `speak`, deine eigene Stimme ohne Akzent (Chatterbox): drei Versuche je Satz, der beste bleibt | 58 s für den ersten Satz, dann je 12 bis 17 s |
| `clips` | 11 s |
| `film`, mit neuer Musik | 1:50 min |

</details>

## Dein eigenes Tutorial, Schritt für Schritt

**1. Die Sätze.** Schreib sie in `tutorial.json`, je Zeile ein oder zwei kurze Sätze. Dort wählst du auch:

| Eintrag | Was er bewirkt |
|---|---|
| `"voice": {"description": "A calm, friendly narrator …"}` | eine Stimme aus einer Beschreibung; der erste Satz legt sie für alle anderen fest |
| `"voice": {"recording": "ich.wav", "text": "Wort für Wort, was darin gesagt wird", "accent": "keep"}` | deine eigene Stimme aus einer Aufnahme von 10 bis 20 Sekunden. `"keep"` klingt am meisten nach dir, `"remove"` nimmt den Akzent weg und braucht Chatterbox |
| `"voice": null` | du liest die Sätze selbst ein: `voice\01.wav`, `voice\02.wav` … |
| `"music"` | ein Satz für das Musikmodell, eine Datei im Arbeitsordner, oder leer |
| `"link"` | erscheint beim letzten Satz weiß auf schwarz, oder leer. `c.link = 5.6` in `clips.py` legt die Sekunde fest, dann kann der Satz mit einem Bild beginnen |
| `"private"`, `"allowed"` | Wörter, die nie im Bild sein dürfen, und Wörter, die es dürfen, siehe unten |
| `"say": {"NVAI-open": "NV AI open"}` | wie die Stimme ein Wort sagen soll, das sie sonst buchstabiert; Clips und Untertitel behalten deine Schreibweise |
| `"language"`, `"interface"` | Sprache der Stimme, und die der App, falls sie abweichen soll |
| `"microphone"` | eine Tondatei, die die App statt eines Mikrofons hört |

**2. Das Projekt.** Aufgenommen wird ein zweites NVAI-open, das am Anfang ganz leer ist. `.\tutorial open <Ordner>` öffnet es, damit du
ein Projekt von Hand vorbereiten oder ein Paket aus deinem Studio laden kannst („Projekt importieren …“).

**3. Die Bilder.** In `shots.py` steht, was angeklickt und wann fotografiert wird. Jede Funktion lässt sich einzeln wiederholen:
`.\tutorial record <Ordner> text`. Sieh dir die Bilder in `shots` an, bevor du weitermachst.

**4. Die Stimme.** `.\tutorial speak <Ordner>` legt jeden Satz als Szene in dein Studio. Hör sie dir dort an. Satz 3 gefällt dir nicht?
`.\tutorial speak <Ordner> 3`, oder du wählst im Studio einen anderen Take und startest `speak` noch einmal.

**5. Die Clips.** In `clips.py` steht, was bei jedem Satz zu sehen ist. `line.at("write")` ist die Sekunde, in der die Stimme „write“
sagt. `.\tutorial clips <Ordner> 3 --sheet` zeigt Satz 3 in ein, zwei Sekunden als Übersichtsbild. Soll im Film selbst etwas zu
hören sein, etwa ein Klopfen an der Tür: `c.sound(line.at("door"), "knock.wav", gain_db=-6)`.

**6. Der Film.** `.\tutorial film <Ordner>` legt Clips, Stimme, Musik und Link in den Schnitt, macht alle Sätze gleich laut und
exportiert. Am Ende entstehen Übersichtsbilder vom ganzen Film und von jeder Nahtstelle. Sieh sie dir an, und hör den Film einmal
ganz. Änderst du den Schnitt danach im Studio, dann exportiere ihn auch dort: `film` würde ihn neu beginnen und sagt das vorher.

Für eine geschriebene Anleitung macht `.\tutorial pictures <Ordner>` aus denselben Aufnahmen Ausschnitte mit grünen Nummern
(`pictures.py`), und `check_labels.py` findet Knöpfe, die in der App anders heißen.

## Datenschutz

Ein Tutorial geht hinaus in die Welt, deshalb passt das Werkzeug von allein auf:

- **Dein eigenes NVAI-open wird nie aufgenommen.** Das zweite bekommt einen leeren Datenordner im Arbeitsordner. Deine Projekte, dein
  Verlauf, deine Charakterkarten und Aufnahmen sind dort nicht drin; es nutzt nur dasselbe Programm und dieselben Modelle. Gehört
  die Adresse, die es braucht, schon einem anderen NVAI-open, hört das Werkzeug auf.
- **Der Browser ist ganz frisch**, ohne Konten, Lesezeichen und Verlauf. Er kommt nicht ins Internet, und sein Profil wird am Ende
  gelöscht.
- **Jedes Bild wird vorher geprüft.** Ist dein Windows-Benutzername, der Name deines Computers, ein Ordner deines Kontos, eine
  E-Mail-Adresse, eine Adresse aus deinem Heimnetz, ein Zugangsschlüssel, der Name einer selbst hinzugefügten LoRA oder ein Wort
  aus deiner Liste `"private"` zu sehen, entsteht kein Bild, und das Werkzeug sagt dir, was wo steht. Ist dein Benutzername ein
  Alltagswort? Dann schreib ihn in `"allowed"`.
- **Auch die fertige Datei wird geprüft**, samt ihren versteckten Angaben und den Untertiteln.
- **Behalte den Arbeitsordner für dich.** Darin liegen die Daten der Kopie und deine Stimme. Einen Ordner innerhalb des Programms
  nimmt das Werkzeug nicht an, so gerät er nicht aus Versehen in ein Repository.

Gesichter, Bilder und Stimmen kann kein Programm für dich beurteilen. Zeig und nutze nur Menschen, die einverstanden sind, und sieh
dir die Übersichtsbilder an, bevor du etwas hochlädst.

## Was ein Tutorial angenehm macht

- Zeig die ganze App, während du erklärst, wie etwas gebaut wird, dann weiß jeder, wo du gerade bist. Fahr einmal langsam heran und
  lass das Bild dann stehen.
- Zeig eine Sache in dem Moment, in dem du sie nennst.
- Eine Sache je Satz. Kurze Sätze klingen auch besser.
- Keine Einblendungen und Pfeile: Mauszeiger und Stimme reichen.
- Harte Schnitte zwischen den Szenen eines Films. Weiche mischen zwei Bilder zu einem unscharfen.

## Wenn etwas nicht klappt

| Meldung | Was hilft |
|---|---|
| `Not found in the app: '…'` | Der Knopf heißt anders oder ist noch nicht zu sehen. Mach kurz davor ein Bild und sieh es dir an. |
| `No picture '…', this must not be in it` | Schließ oder verstecke, was dort genannt wird: `await b.hide("…")` |
| `Line 3 has no word '…'` | Das Wort aus `clips.py` kommt im Satz nicht mehr vor. |
| `Port 8122 belongs to another NVAI-open` | Es läuft noch ein zweites. Schließ es zuerst. |
| `The second NVAI-open did not start` | Der Grund steht am Ende von `server.log` im Arbeitsordner. |

<details><summary>Woher es weiß, wann ein Wort gesprochen wird</summary>

Es vergleicht die Pausen der Aufnahme mit den Punkten und Kommas des Satzes und verteilt die Zeit dazwischen nach der Länge der
Wörter. Ein Sprachmodell braucht es dafür nicht. Gegen eine genaue Ausrichtung von zwölf Sätzen (330 englische Wörter) lag es im
Schnitt 0,07 Sekunden daneben, 96 % der Wörter innerhalb von 0,2 Sekunden, nie mehr als 0,34. Es funktioniert für Sprachen, die
zwischen den Wörtern Leerzeichen setzen.

</details>
