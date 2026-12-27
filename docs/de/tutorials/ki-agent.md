# Ein KI-Agent hilft im Studio

*English: [../../tutorials/agent.md](../../tutorials/agent.md) · [Alle Tutorials](README.md)*

Heute klickt jemand anderes. Ein KI-Agent wie Claude Code baut im Studio einen kleinen Film, und du bestimmst weiter alles.

<p align="center">
  <a href="https://www.youtube.com/watch?v=9u4W0gJ2H4E"><img src="../../images/tutorial-agent-video.jpg" width="640" alt="YouTube: Ein KI-Agent hilft im Studio"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=9u4W0gJ2H4E"><b>Das Tutorial auf YouTube ansehen</b></a> (2 Minuten, auf Englisch) oder unten Schritt für Schritt nachmachen.</sub></p>

## Was du brauchst

- Einen KI-Agenten, der MCP spricht. Ich nehme Claude Code; Cursor, WorkBuddy und andere gehen auch.
- FLUX 3 Image Klein für die Bilder, LTX-2.5 für die Clips und Stable Audio für die Musik.
- Etwa eine Stunde. Agent und Grafikkarte arbeiten, du antwortest ab und zu.

## 1. Verbinden, nur ein einziges Mal

![Modelle → KI-Agenten (MCP) mit der Zeile für Claude Code](../../images/tutorial-agent-connect-de.jpg)

1. Öffne **Modelle → KI-Agenten (MCP)**.
2. Klick bei *Claude Code* auf **Kopieren**.
3. Füg die Zeile in ein Terminal ein und drück Enter.

Das ist die ganze Einrichtung. Ab jetzt findet der Agent NVAI-open von selbst, solange NVAI-open läuft. Für Cursor, WorkBuddy und andere steht
gleich darunter ein eigener Eintrag. War dein Agent schon offen, starte ihn einmal neu.

## 2. Sagen, was du willst

![Der erste Satz im Terminal](../../images/tutorial-agent-ask-de.jpg)

Schreib es so, wie du es jemandem erzählen würdest. Das war meiner, auf Deutsch geht es genauso:

> Please make me a short film about a snowman who would love to have a hat. About 15 seconds, like a 3D fairy tale, with gentle music, nobody
> speaks. Show me your plan first.

Wie lang, welcher Look, welcher Ton: Je mehr du davon sagst, desto weniger muss er raten. Und *Zeig mir zuerst deinen Plan* ist viel wert, denn
am Plan etwas zu ändern kostet nichts.

## 3. Den Plan lesen

![Der Plan: drei Szenen, die Musik, die Dauer](../../images/tutorial-agent-plan-de.jpg)

Der Agent sieht zuerst nach, welche Karte und welche Modelle du hast. Dann schreibt er die Szenen auf, die Musik und wie lange das Rechnen
dauert. Sag ihm, was dir nicht gefällt, oder schreib einfach *Ja, los*.

Es lohnt sich dazuzuschreiben, wer was entscheidet. Bei mir war das: *Die Bilder möchte ich aussuchen, die Entwürfe prüfst du selbst.*

## 4. Die Bilder aussuchen

![Das Fenster mit den Vorschlägen; keins passt, mit einer Notiz](../../images/tutorial-agent-choose-de.jpg)

Gibt es etwas auszusuchen, öffnet sich in NVAI-open ein Fenster. Klick auf das Bild, das dir gefällt, und schick deine Wahl ab.

Noch nichts dabei? Setz den Haken bei **Keins passt, neu machen** und schreib dazu, warum. Bei uns war die Mütze viel zu klein, also schrieb ich,
sie soll so groß sein wie in Szene 2. Eine Minute später waren neue Bilder da, mit einer Mütze, die passt.

## 5. Ihn prüfen lassen

![Ein Entwurf, den der Agent verworfen hat: Dem Schneemann wächst ein Zweig aus dem Kopf](../../images/tutorial-agent-check-de.jpg)

Die Clips rechnet deine eigene Grafikkarte. Der Agent sieht sich jeden Entwurf an, bevor er weitermacht, und er ist streng: In diesem ersten wächst dem Schneemann ein
Zweig aus dem Kopf. Die Entwürfe aller drei Szenen machte er dreimal. Als sich die Mütze immer noch nicht so bewegte, wie sie sollte, malte er
zusätzlich ein Bild fürs Ende der Szene, damit die Bewegung ein Ziel hat. Sogar in einem fertigen Clip fand er noch eine zweite Bommel und
rechnete ihn neu.

Im Studio kannst du bei allem zusehen. Szenen, Bilder und Clips tauchen dort eins nach dem anderen auf.

## 6. Selbst weitermachen

![Der fertige Film in der Zeitleiste](../../images/tutorial-agent-timeline-de.jpg)

Am Ende hast du ein ganz normales Studio-Projekt. Schneide es, tausch einen Clip, schreib noch eine Szene oder lass den Agenten die nächste
machen. Zwischen beidem kannst du jederzeit wechseln.

## Was der Agent zu sehen bekommt

NVAI-open rechnet auf deinem PC. Claude Code selbst läuft im Internet: Was du ihm schreibst und die Bilder, die er prüft, gehen dorthin, zu
Anthropic. Bilder, die niemand sonst sehen soll, machst du besser ohne ihn.

Soll auch das zu Hause bleiben, geht es ebenso mit einer KI auf dem eigenen Rechner. [Strata](https://github.com/Niko1221/Strata) zum Beispiel
lässt Qwen 4 lokal laufen und schließt es an Claude Code und andere Agenten an. Die Grafikkarte teilt es sich dann mit NVAI-open.

## Sätze, die helfen

| Du willst | Schreib |
|---|---|
| erst sehen, was kommt | *Zeig mir zuerst deinen Plan.* |
| selbst aussuchen | *Die Bilder möchte ich aussuchen.* |
| dass er Fehler selbst findet | *Prüf jeden Entwurf selbst, bevor du ihn mir zeigst.* |
| dieselbe Figur noch einmal | *Nimm die Charakterkarte „Schneemann“.* |
| nur eine Sache ändern | *Lass alles, wie es ist, nur die Mütze größer.* |
| wissen, wie lange es dauert | *Wie lange dauert das auf meiner Karte?* |

<details><summary>Dieser Film in Zahlen (RTX 5060 Ti, 16 GB)</summary>

| Was | Wie viele | Rechenzeit |
|---|---|---|
| Bilder: Figuren, Start- und Endbilder (FLUX 3 Image Klein) | 34 | 15 min |
| Entwürfe der Clips (LTX-2.5) | 12 | 21 min |
| Fertige Clips, 1920 × 1080, je 5 s | 4, drei davon sind im Film | 21 min |
| Musik, je 18 s (Stable Audio 3) | 3 Vorschläge | 30 s |
| Export, YouTube 1080p | 1 | 13 s |

Von meinem ersten Satz bis zum fertigen Schnitt vergingen etwa 75 Minuten, 58 davon hat die Karte gerechnet. Der Agent war Claude Code mit
Claude Sonnet. Er hat die Werkzeuge von NVAI-open 121-mal benutzt, 51-mal davon, um sich ein Bild oder einen Clip anzusehen.

</details>

## Wie es weitergeht

Du hast die Ideen, und der Agent klickt.

- [Wenn ein Clip nicht gelingt](clip-retten.md): was hilft, wenn ein Entwurf nichts taugt
- [Die Zeitleiste](zeitleiste.md): den Film des Agenten selbst schneiden
- [Alle Werkzeuge und Einstellungen für Agenten](../../CLAUDE_CODE.md) (englisch)
- [Alle Tutorials](README.md)
