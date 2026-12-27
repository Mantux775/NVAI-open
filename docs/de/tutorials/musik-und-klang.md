# Musik und Geräusche für deinen Film

*English: [../../tutorials/music-and-sounds.md](../../tutorials/music-and-sounds.md) · [Alle Tutorials](README.md)*

Ein Film ohne Ton ist wie Kekse ohne Zucker. Heute bekommt unser Märchenbuch eigene Filmmusik, genau so lang wie der Film, und einen kleinen
Zauberschimmer für den Moment, in dem die Seiten zu leuchten beginnen. Beides komponiert dein Computer.

<p align="center">
  <a href="https://www.youtube.com/watch?v=-zWQE0z76NQ"><img src="../../images/tutorial-music-video.jpg" width="640" alt="YouTube: Musik und Geräusche für deinen Film"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=-zWQE0z76NQ"><b>Das Tutorial auf YouTube ansehen</b></a> (2 Minuten, auf Englisch) oder unten Schritt für Schritt nachmachen.</sub></p>

## Was du brauchst

- **Zwei Modelle:** Stable Audio 3 Medium für die Musik (10,4 GB) und Stable Audio Open für die Geräusche (5,4 GB). Beide sind kostenlos, und
  [Deine Grafikkarte und die richtigen Modelle](hardware.md) zeigt, wie du sie lädst.
- **Ein paar Sekunden.** Auf einer RTX 5060 Ti brauchte die Musik 5 bis 7 Sekunden und der Schimmer 8 Sekunden.
- **Ein Projekt mit einem Film darin.** Du hast noch keins? Mit [Studio, erste Schritte](erste-schritte.md) oder [dem Assistenten](assistent.md)
  kommst du hin.

## 1. So lang wie der Film

![Die Musikszene auf der Bahn „Musik“ reicht bis zum Ende des Films, rechts steht das Textfeld](../../images/tutorial-music-length-de.jpg)

1. Klick auf die Szene auf der Bahn **Musik**. Es gibt noch keine? Rechtsklick auf die Bahn und **Neue Szene hier**.
2. Zieh ihre rechte Kante bis ans Ende des Films (1).

Die Musik wird genau für diese Länge komponiert, mit einem Anfang und einem richtigen Schluss. Du musst sie nie mittendrin abschneiden.

## 2. Sag, was du hören möchtest

Schreib einen Satz ins Textfeld (2). Vier Dinge gehören hinein:

| Was | In unserem Film |
|---|---|
| Der Stil | *Fairy-tale film music* (märchenhafte Filmmusik) |
| Die Instrumente | *with celesta, harp and soft strings* (Celesta, Harfe, sanfte Streicher) |
| Die Stimmung | *quiet and magical at first, then warm and cheerful, with a cozy ending* (erst leise und zauberhaft, dann warm und fröhlich, gemütlicher Schluss) |
| Das Tempo | *BPM: 84.* |

BPM heißt Schläge pro Minute: Um 70 ist es ruhig, um 100 fröhlich, ab 120 wippen die Füße mit.

Am besten klappt es auf Englisch. Fallen dir nur ein paar Worte ein, schreib sie hin und klick auf **Prompt ausbauen**, dann schreibt NVAI-open den Satz
für dich.

## 3. Lass dir drei schreiben

![Drei neue Fassungen der Musik in der Liste der Takes, die zweite ist gewählt](../../images/tutorial-music-takes-de.jpg)

1. Klick auf **Erzeugen**. Dann noch zweimal. Der Satz bleibt gleich, die Musik ist jedes Mal neu.
2. Mit einem Doppelklick hörst du einen Take. Die Pfeiltasten → und ← springen zum nächsten und zurück.
3. Welcher gefällt dir am besten? **Diesen Take wählen**.

Nimm dir dafür Zeit, denn die Musik trägt den ganzen Film. Wir haben die zweite genommen: Sie fängt so leise an, dass man den ersten Satz gut versteht.

## 4. Ein Geräusch zur richtigen Sekunde

![Ein Rechtsklick auf die Bahn „Klang“, genau unter dem leuchtenden Buch, öffnet das Menü mit „Neue Szene hier“](../../images/tutorial-music-sound-de.jpg)

1. Rechtsklick auf die Bahn **Klang**, genau unter dem Bild, zu dem man etwas hören soll (1), dann **Neue Szene hier** (2).
2. Beschreib, wie es **klingt**. Unser Satz war: *„A soft magical shimmer of tiny glass bells, bright and gentle, slowly rising, close and clean
   recording.“* (Ein sanfter, zauberhafter Schimmer winziger Glasglöckchen.)
3. Klick auf **Erzeugen** und hör es dir mit einem Doppelklick an.

„Magie“ allein hilft dem Modell nicht, denn Magie hat keinen Klang. Winzige Glasglöckchen schon. Geräusche fallen von Lauf zu Lauf sehr verschieden aus,
probier also ein paar.

Ein neues Geräusch ist vier Sekunden lang. Für Regen oder ein knisterndes Feuer ziehst du einfach seine Kante weiter, bis zu 47 Sekunden.

## 5. In den Schnitt

![Nach „Übernehmen“ liegt die Musik auf der Spur A2 und der Schimmer auf einer eigenen Spur](../../images/tutorial-music-conform-de.jpg)

Klick oben auf **Übernehmen**. Die neue Musik ersetzt die alte (1), und der Schimmer bekommt eine eigene Spur, **Klang** (2).

In Version 1.12.3 hört die Musik dort vielleicht auf, wo die alte endete. Dann zieh die rechte Kante ihres Clips bis ans Ende des Films. Ab 1.12.4
geschieht das von selbst.

## 6. Nicht zu laut

![Der Regler „Lautstärke“ des Schimmers steht auf minus 6 dB](../../images/tutorial-music-volume-de.jpg)

- **Der Erzähler geht immer vor.** Im fertigen Film wird die Musik von selbst leiser, sobald jemand spricht, und kommt danach zurück. Den Schalter findest
  du in den Projekteinstellungen unter **Ton im Export**. Die Vorschau im Studio macht das noch nicht, wundere dich also nicht, wenn die Musik dort zu
  laut wirkt.
- **Jeder Clip hat seine eigene Lautstärke.** Klick den Clip im Schnitt an und zieh den Regler **Lautstärke**. Unseren Schimmer haben wir 6 dB leiser
  gemacht.
- **Die Videos bringen eigene Geräusche mit**, etwa das Klopfen an der Tür. Sie gehören zum Clip und bleiben, wo sie sind. Stört dich eins, klick den Clip
  an und dreh ihn leiser oder setz den Haken bei **Stumm**.

## Gut zu wissen

- **Es singt niemand.** Dieses Modell macht Musik ohne Stimmen. Wenn du ein Lied mit deiner eigenen Stimme möchtest, schau dir **Gesang** auf der Seite
  „Generieren“ an.
- **Wem gehört die Musik?** Du darfst sie benutzen, auch um Geld zu verdienen, solange du im Jahr weniger als eine Million US-Dollar einnimmst
  (Stability AI Community License). Laut Stability AI hat das Musikmodell nur aus lizenzierten Aufnahmen gelernt.
- **Ohne Film** geht dasselbe auf der Seite **Generieren** unter **Audio**.
- **Ein Geräusch, das zu einer Bewegung passen muss**, etwa Klopfen oder Klatschen, machst du besser andersherum: erst das Geräusch, dann das Video,
  das ihm folgt. [Generieren](generieren.md) zeigt, wie.

## Wie es weitergeht

- [Deine eigene Stimme erzählt](eigene-stimme.md): der dritte Teil des Tons
- [Die Zeitleiste: Aus Clips wird ein Film](zeitleiste.md): verschieben, schneiden, stumm schalten
- [Deinen Film teilen](teilen.md)
- [Alle Tutorials](README.md)
