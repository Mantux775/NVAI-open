# Eine starke Karte mieten

*English: [../../tutorials/remote-gpu.md](../../tutorials/remote-gpu.md) · [Alle Tutorials](README.md)*

Manchmal ist ein Projekt größer als deine Grafikkarte. Dafür musst du keine neue kaufen. Du kannst dir eine für einen Abend mieten:
Gerechnet wird dort, und dein Projekt bleibt zu Hause.

> [!WARNING]
> **Mieten kostet echtes Geld. Lies das bitte, bevor du etwas mietest.**
>
> - **Die Uhr läuft, solange der Server läuft**, auch nachts und auch, wenn er nichts rechnet. NVAI-open erinnert dich, hält ihn aber nie von
>   selbst an.
> - **Angehalten heißt nicht kostenlos.** Deine Modelle bleiben auf seiner Platte, und viele Anbieter berechnen das. Erst mit der Kündigung
>   enden die Kosten, und dann ist dort alles gelöscht.
> - **Wer ständig anhält und startet, kann gesperrt werden.** Erledige deine Arbeit in einem Zug und lies vorher die Regeln des Anbieters.
> - **Der Preis je Stunde ist oft nicht alles.** Mehrwertsteuer, Einrichtungsgebühr, Speicherplatz oder eine Mindestlaufzeit können
>   dazukommen, und übriges Guthaben ist vielleicht verloren.
> - **Deine Bilder, Stimmen und Texte liegen auf einem fremden Computer**, solange dort gerechnet wird.
>
> **So schätzt du die Kosten: alle Stunden, die der Server an ist, × Preis je Stunde, dazu das, was er angehalten kostet.** Mit unserem
> Testserver (0,64 € je Stunde) sind acht Szenen mit je vier Versuchen etwa anderthalb Stunden Rechnen. Mit Einrichten, Startbildern und
> Ansehen werden daraus vier bis fünf Stunden, also **rund 3 €**. Derselbe Server, eine Woche lang vergessen, kostet **108 €**.
>
> **Wir übernehmen keine Haftung** für Kosten, verlorene Daten oder Ärger mit einem Anbieter. Den Vertrag schließt du selbst, und Preise und
> Regeln ändern sich.
>
> **Sprich unbedingt vorher mit einem Chatbot darüber**, zum Beispiel mit Claude, ChatGPT oder Gemini. Gib ihm die Preise und die Bedingungen
> des Anbieters und frag:
>
> ```text
> Ich möchte stundenweise einen Linux-Server mit NVIDIA-Grafikkarte mieten, um KI-Videos zu rechnen.
> Hier sind die Preise und die Bedingungen des Anbieters: ...
> Was kosten mich fünf Stunden insgesamt?
> Was kostet der Server, wenn er angehalten ist, und wann endet die Abrechnung wirklich?
> Wofür kann ich gesperrt werden? Was passiert mit meinen Daten und mit Guthaben, das übrig bleibt?
> Zeig mir alles, was teuer werden kann.
> ```
>
> Auch ein Chatbot irrt sich. Was er über Preise sagt, prüfst du auf der Seite des Anbieters.

<p align="center">
  <a href="https://www.youtube.com/watch?v=bhqxoSbUvAc"><img src="../../images/tutorial-remote-gpu-video.jpg" width="640" alt="YouTube: Eine starke Karte mieten"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=bhqxoSbUvAc"><b>Das Tutorial auf YouTube ansehen</b></a> (knapp 2 Minuten, auf Englisch) oder unten Schritt für Schritt nachmachen.</sub></p>

## Was du brauchst

- **Ein Projekt, das auf etwas Stärkeres wartet.** Zum Beispiel acht Szenen in Full HD, und dein PC möchte eigentlich ins Bett.
- **Einen gemieteten Server.** Linux mit einer NVIDIA-Karte, am besten mit 24 oder 32 GB Grafikspeicher, 32 GB Arbeitsspeicher und 150 GB
  Platz. Du brauchst vollen Zugang per SSH, und er sollte jeden Tag kündbar sein.
- **Ein paar Euro.** Unser Testserver, eine RTX 4080 SUPER mit 32 GB, kostete im Dezember 2026 0,64 € die Stunde.
- **Beim ersten Mal eine halbe Stunde.** Unser Server brauchte etwa 20 Minuten, bis er bereit war, und das ganz allein.

## 1. Zuerst: Ist dir der Anbieter privat genug?

![Der Abschnitt „Remote-GPU“ unter Modelle mit dem aufgeklappten Hinweis zur Privatsphäre](../../images/tutorial-remote-gpu-note-de.jpg)

1. Öffne **Modelle** und klick auf **Remote-GPU**.
2. Lies bitte zuerst den gelben Hinweis.

Auf deinem PC bleibt alles bei dir. Auf einem gemieteten Server nicht: Deine Sätze, Bilder und Aufnahmen reisen zu einem Computer, der
jemand anderem gehört. Finde heraus, wem, in welchem Land er steht und was in der Datenschutzerklärung steht. Fotos und Stimmen anderer
Leute gehen nur dorthin, wenn diese Leute einverstanden sind.

## 2. Einen Anbieter finden

![Die Liste der Anbieter: Trooper.AI, Verda, Hetzner, RunPod und Vast.ai, je eine Zeile zu Ort, Preis und Anmeldung](../../images/tutorial-remote-gpu-providers-de.jpg)

Klick auf **Anbieter ansehen**. Die Liste ist ein Startpunkt, und niemand bezahlt mich dafür. Preise ändern sich, schau also auf die Seite
des Anbieters.

Miete und starte den Server dort. Unter „SSH“ zeigt der Anbieter einen Befehl wie `ssh name@connect01.example.com -p 22001`. Kopiere ihn.

## 3. Den Server anmelden

![Das Formular mit Adresse, Port, Benutzer, Passwort und Preis, darunter der Knopf „Verbinden und prüfen“](../../images/tutorial-remote-gpu-form-de.jpg)

1. Füge den Befehl ins erste Feld ein. Adresse, Port und Benutzer füllen sich von selbst.
2. Trage das **Passwort** ein. NVAI-open benutzt es einmal, um seinen eigenen Schlüssel zu hinterlegen, und speichert es nie.
3. Trage den **Preis je Stunde** ein, wenn du magst. Dann sagt dir NVAI-open, was der Server bisher gekostet hat.
4. Klick auf **Verbinden und prüfen**.

Dein Anbieter will statt des Passworts einen SSH-Schlüssel? Klapp die Zeile unter den Feldern auf und kopiere den Schlüssel von dort.

## 4. Ein Knopf macht den Rest

![Auswählen, was du machen willst, darunter der Knopf „Alles automatisch einrichten“ und die laufenden Schritte](../../images/tutorial-remote-gpu-setup-de.jpg)

1. Hake an, was du dort machen willst. Videos und Startbilder sind schon angehakt.
2. Klick auf **Alles automatisch einrichten**.

Diese Schritte laufen jetzt von selbst:

| Schritt | So lange dauerte es auf unserem Server |
|---|---|
| Programme | 1:16 min |
| Modelle für Videos und Startbilder, 58 GB | etwa 18 min |
| Probebild | 29 s |

Der Server lädt alles selbst, deine eigene Leitung bleibt also frei. Du kannst das Fenster schließen und Tee kochen.

![Fertig: das Probebild mit dem Leuchtturm](../../images/tutorial-remote-gpu-done-de.jpg)

Wenn der Leuchtturm erscheint, läuft alles.

## 5. Entscheiden, wo gerechnet wird

![Das Menü der Speicheranzeige mit „Dieser PC“ und „Gemieteter Server“](../../images/tutorial-remote-gpu-where-de.jpg)

Klick oben auf die Speicheranzeige.

1. **Dieser PC**: alles wie bisher.
2. **Dein Server**: Bilder und Videos rechnen ab jetzt dort.

Solange der Server rechnet, steht in der Anzeige **Remote**. Du kannst so oft wechseln, wie du magst, nur nicht mitten in einem Auftrag.

## 6. Arbeiten wie immer

![Omas Clip im Schnitt, rechts die Zeile, dass er auf dem Server entstand](../../images/tutorial-remote-gpu-mark-de.jpg)

Im Studio ändert sich sonst nichts. Klick auf den grünen Knopf, und die Clips kommen zurück in dein Projekt.

1. Klick einen Clip an …
2. … und rechts steht, wie er entstanden ist, auch auf welchem Rechner: **Remote: Gemieteter Server**.

Mach zuerst alle Startbilder und danach die Videos. Dann muss der Server zwischendurch nicht das Modell wechseln. Beim grünen Knopf fürs
ganze Projekt hält sich NVAI-open von selbst an diese Reihenfolge.

## 7. Die Uhr im Blick behalten

![Die bisherigen Kosten im Menü, darunter die Erinnerung, dass seit 26 Minuten nichts gerechnet wurde](../../images/tutorial-remote-gpu-clock-de.jpg)

Der Server kostet Geld, solange er läuft, auch wenn er nichts tut.

1. Im Menü siehst du, wie lange er schon läuft und was das gekostet hat.
2. Hat dort eine Weile nichts gerechnet, erinnert dich NVAI-open oben daran.

Wenn du fertig bist, halte den Server **beim Anbieter** an. Schau nach, was ein angehaltener Server dort kostet, denn umsonst ist er oft
nicht: Deine Modelle bleiben ja auf seiner Platte. Brauchst du ihn nicht mehr, kündige ihn.

Bei Trooper.AI geht das, ohne NVAI-open zu verlassen: Trag unter dem Server bei **Kosten im Griff** einmal deinen API-Schlüssel ein. Dann
hast du **Jetzt anhalten** gleich zur Hand, und der nächste Auftrag startet den Server wieder. Von selbst hält NVAI-open ihn nie an, und
vorher fragt es nach: Wer ständig anhält und startet, dem kann der Anbieter den Server sperren. In einer kurzen Pause lass ihn lieber laufen.

## Dein Projekt bleibt zu Hause

Nur der Auftrag reist: der Satz, die Bilder, die er braucht, und zurück kommt der fertige Clip. Nach jedem Auftrag werden diese Dateien auf
dem Server gelöscht. Dein Projekt, deine Karten, deine Stimme und der Schnitt liegen die ganze Zeit auf deinem PC. Stimmen, Gesang, 3D und
der Export rechnen auch dort.

## Gut zu wissen

- **Die Verbindung bricht ab?** Der Server rechnet weiter. NVAI-open verbindet sich neu und holt das Ergebnis.
- **Wie viel schneller ist das?** Ein Clip von 5 Sekunden in Full HD dauerte dort 108 Sekunden und auf einer RTX 5060 Ti zu Hause 160. Mit
  32 GB gehen außerdem längere Clips und Personen, die deine Aufnahme sprechen. [Alle gemessenen Zeiten](../REMOTE_GPU.md#wie-schnell-ist-das)
- **Jeder Anbieter hat Regeln.** Trooper.AI zum Beispiel sperrt einen Server für zwölf Stunden, wenn er in drei Stunden dreimal eingefroren
  und wieder gestartet wurde, und verbietet Port-Scans. Erledige deine Arbeit also in einem Zug und halte den Server an, statt ihn
  einzufrieren. [Die Regeln, die wir kennen](../REMOTE_GPU.md#jeder-anbieter-hat-regeln)
- **Zwei Computer dürfen sich einen Server teilen**, beide mit NVAI-open ab 1.12.3. Ihre Aufträge warten aufeinander. Wer den Server anhält,
  beendet dort alles, deshalb sagt dir NVAI-open, wenn gerade jemand anderes rechnet.

## Wie es weitergeht

- [Die ganze Anleitung zur Remote-GPU](../REMOTE_GPU.md), mit allem zur Sicherheit
- [Deine Grafikkarte und die richtigen Modelle](hardware.md): was deine eigene Karte kann
- [Alle Tutorials](README.md)
