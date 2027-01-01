# Von Fotos zum Trickfilm

*English: [../ANIMATED_FILM.md](../ANIMATED_FILM.md)*

Ein Foto je Person genügt: NVAI-open macht aus Menschen 3D-Trickfiguren, die man noch erkennt, und lässt sie in einem
kleinen Film mit Erzählstimme und Musik auftreten. Alles rechnet auf deinem eigenen Computer, die Fotos bleiben also
dort.

Das Beispiel heißt „Das Märchenbuch“ und dauert 14 Sekunden: Eine Mutter liest ihren zwei Kindern vor, und das alte Buch
beginnt zu leuchten. **Produktionszeit: 1 Stunde 10 Minuten** auf einer RTX 5060 Ti mit 16 GB, vom ersten Foto bis zum
fertigen Film ([Schritt für Schritt](#produktionszeit)).

![Drei Fotos, die drei Figuren daraus und vier Bilder aus dem Film](../images/animated-film-chain-de.jpg)

<p align="center"><img src="../images/animated-film.gif" width="480" alt="Der Film: Die Mutter liest vor, das Buch leuchtet, ein Schloss aus Licht, alle drei schlafen"></p>
<p align="center"><sub>Der Film als GIF, ohne Ton. <a href="../videos/animated-film-de.mp4">MP4 mit Erzählstimme und Musik</a>.</sub></p>

Auch die drei Fotos sind mit NVAI-open erzeugt: Diese Familie gibt es nicht. Nur Fotos von Menschen verwenden, die damit
einverstanden sind; bei Kindern entscheiden die Eltern.

**Der Weg in einer Zeile:** Stil → eine Karte je Person → Szenen → Startbilder → Erzählstimme und Musik → Entwurf → fertiger Film.

## Was du brauchst

NVAI-open ab 1.10.0 und vier Modelle, zusammen rund 64 GB:

| Modell | Aufgabe hier | Download |
|---|---|---|
| FLUX 3 Image Klein | macht aus den Fotos die Figuren und die Startbilder | 17,8 GB (INT8) |
| LTX-2.5 | macht aus den Startbildern die Clips, mit Ton | 26,5 GB (W4A8) |
| Qwen3-TTS 1.7B | die Erzählstimme | 9,1 GB |
| Stable Audio 3 Medium | die Musik | 10,4 GB |

Das sind die Fassungen für eine RTX 30 oder 40 mit 16 GB Grafikspeicher; NVAI-open wählt die richtigen für deine Karte
von selbst. FLUX 3 und LTX-2.5 brauchen ein kostenloses Konto bei Hugging Face, das ihre Lizenzen angenommen hat:
[fünf Minuten, einmalig](HUGGINGFACE.md).

**So lange dauert es**

| Schritt | RTX 5060 Ti, 16 GB (gemessen) | RTX 3080 Laptop, 16 GB (geschätzt) |
|---|---|---|
| Eine Figur: Beschreibung, zwei Hauptbilder, zwei Nahaufnahmen | 1:15 min | rund 1:30 min |
| Zwei Startbilder für eine Szene | 2 bis 3:15 min | 2 bis 4 min |
| Entwurf eines Clips | rund 1:25 min | rund 2 min |
| „⇧ Final“ in 1080p aus dem Entwurf | rund 4 min | 5 bis 6 min |
| Ein Satz der Erzählstimme / 14 s Musik | 3 bis 9 s / 8 s | 5 bis 15 s |
| **Das ganze Beispiel** (3 Figuren, 4 Szenen), reine Rechenzeit | rund 40 min | rund 50 min |

„Geschätzt“ heißt: aus den gemessenen Zeiten und der Geschwindigkeit der Karte gerechnet. Der erste Auftrag nach dem
Start dauert rund eine Minute länger, weil das Modell erst geladen wird. Du hast so einen Laptop? Lies die
[Tipps dafür](#ein-laptop-mit-16-gb-grafikspeicher-und-32-gb-arbeitsspeicher), bevor du anfängst.

<a name="produktionszeit"></a>
**Produktionszeit des Beispiels** (RTX 5060 Ti, gemessen mit 1.9.16; seit 1.10.0 dauert ein fertiger Clip rund 4 statt
5:15 Minuten)

| Was | Rechenzeit |
|---|---|
| 3 Figuren: Beschreibung, je zwei Hauptbilder, Nahaufnahmen und Ansichten von hinten | 5 min |
| 4 Szenen, je zwei Startbilder zur Auswahl | 10:30 min |
| 4 Sätze Erzählstimme und die Musik | 1 min |
| 4 Entwürfe | 6:30 min |
| 4 fertige Clips in 1080p | 21 min |
| Export | 0:30 min |
| **Rechenzeit zusammen** | **45 min** |
| Neu gemacht: Startbilder für zwei Szenen und ein fertiger Clip | 10 min |
| Schreiben, Ansehen, Auswählen, während die Karte wartete | 15 min |
| **Vom ersten Foto bis zum fertigen Film** | **1 h 10 min** |

Texte und Auswahl kamen hier von einem KI-Agenten, der dieser Anleitung folgte; ein Mensch braucht dafür länger. Die
Hälfte der Rechenzeit steckt in den fertigen Clips, und dabei muss niemand zusehen.

## Schritt 1: die Modelle einrichten

Klicke oben auf die Speicheranzeige („1.2 / 16 GB“) und dann auf **Einrichten …**. Der Assistent prüft deinen Rechner und
schlägt vor, was passt. Für diesen Film genügen vier Haken: **Video mit Ton**, **Startbilder für Videos**, **Musik** und
**Sprecherstimme**. Dann auf **Laden und einrichten** klicken; die Downloads laufen im Hintergrund.

![Einrichtungsassistent mit vier Haken](../images/animated-film-setup-de.jpg)

## Schritt 2: ein Projekt mit einem Stil

1. Öffne das **Studio**, klicke auf **+ ▾** und **Neues Projekt**. Bietet NVAI-open an, dich zu führen, antworte „Nein,
   danke“: Diese Anleitung geht die Schritte von Hand.
2. Gib dem Projekt rechts einen Namen und öffne dort **Aussehen**.
3. Klicke einen Stil an. Das Beispiel nimmt **3D-Märchen**; **3D-Trickfilm** ist der Allrounder.

![Projektbereich mit den Stilkacheln, „3D-Märchen“ ist gewählt](../images/animated-film-style-de.jpg)

Ab jetzt bekommen jede Figur, jedes Startbild und jeder Clip diesen Stil. Schreibe ihn nicht in deine Prompts.

## Schritt 3: eine Karte je Person

Klicke im selben Bereich unter **Charakterkarten** auf **Charakterblätter öffnen →**. Für jede Person:

1. Klicke auf **＋ Figur** und trage den Namen ein.
2. Wähle **Geschlecht** und **Alter in Jahren**. Beides geht in jeden Prompt ein; ohne die Angaben rät das Modell, und in
   Trickfilmstilen wird aus einem Vater leicht ein Junge.
3. Klicke auf **Foto hochladen …**. Gut ist ein scharfes Foto von vorn in gleichmäßigem Licht, beide Augen sichtbar, nur
   diese eine Person darauf.
4. Klicke auf **Aus dem Foto beschreiben**. Ein paar Sekunden später steht die Beschreibung da. Lies sie: Was das Foto
   nicht zeigt, meist Hose und Schuhe, ist passend ergänzt. Ändere es, wenn du willst; danach bleibt die Kleidung im
   ganzen Film gleich.

![Charakterkarte mit dem Foto und der Beschreibung](../images/animated-film-card-de.jpg)

## Schritt 4: aus der Person wird eine Figur

1. Klicke bei **Hauptbild** auf **Erzeugen (2)**. Du bekommst zwei Vorschläge. Ein Doppelklick zeigt einen groß, ein
   Klick wählt ihn. Nimm den, in dem du die Person sofort erkennst; ist keiner dabei, klicke auf **Neu erzeugen (2)**.
2. Klicke auch bei **Nahaufnahme** auf **Erzeugen (2)**. Hauptbild und Nahaufnahme tragen das Gesicht in den Film.
3. Die übrigen Ansichten brauchst du nur, wenn eine Szene die Person so zeigt. Das Beispiel braucht **Rücken** für eine
   Szene.

![Hauptbild mit zwei Vorschlägen, der erste ist gewählt, und die Nahaufnahme](../images/animated-film-views-de.jpg)

Mach das für alle, bevor du weitergehst, und vergleiche dann die Hauptbilder: Köpfe und Augen sollten ungefähr gleich
groß sein.

Eine Figur braucht für eine Szene andere Kleidung, etwa einen Schlafanzug? **Variante …** an ihrer Karte macht daraus eine
zweite Karte mit demselben Gesicht; die erste bleibt, wie sie ist
([so geht es](CHARAKTERKARTEN.md#eine-neue-karte-aus-einer-vorhandenen)).

## Schritt 5: die Szenen schreiben

Zurück im **Studio**, für jede Szene:

1. Klicke auf **+ Szene** und schreibe in ein, zwei Sätzen, was geschieht, in jeder Sprache.
2. Klicke unter dem Prompt die **Karten** aller an, die zu sehen sind. Gesicht, Haare und Kleidung kommen von dort. Für
   eine Szene von hinten wählst du die Ansicht **Rücken** und schaltest die anderen ab.
3. Klicke auf **Prompt ausbauen**. Ein paar Sekunden später steht deine Idee auf Englisch und in der richtigen
   Reihenfolge da. Lies sie, bessere nach und streiche, was du nicht willst.
4. Öffne **Feineinstellung** und stelle **Dauer (s)** auf **3,5**.

Du kannst den ganzen Text auch selbst schreiben. So sieht die zweite Szene des Beispiels aus:

> Close-up of a boy on the left and a girl on the right, sitting cheek to cheek on a big beige sofa with a large open
> storybook across their laps, its glowing pages are visible at the bottom edge of the picture. They look down at the
> pages with curious eyes and their lips closed. Golden light from the book shines on their faces from below. Behind
> them, out of focus, are the backrest of the sofa, a small lamp with warm light and a tall window with stars. Two small
> glowing golden butterflies hover at the left and right edge of the picture. **Then** their eyes grow wide, they smile
> in amazement and the butterflies fly upwards. **The camera** stays still. **Sound:** soft magical chimes and the light
> flutter of tiny wings, no speech.

Die Reihenfolge zählt, weil derselbe Text das Startbild und den Clip macht:

| Teil | Was dorthin gehört | Gilt für |
|---|---|---|
| der Anfang | was vom ersten Moment an zu sehen ist: Ausschnitt, wer wo ist, Ort, Licht | Startbild und Clip |
| „Then …“ | was erst später geschieht | Clip |
| „The camera …“ | wie sich die Kamera bewegt | Clip |
| „Sound: …, no speech.“ | was zu hören ist; „no speech“, weil die Erzählstimme spricht | Clip |

![Eine Szene mit ihrem Prompt und den gewählten Karten](../images/animated-film-scene-de.jpg)

Was im Beispiel geholfen hat:

- Bei allen sagen, wo sie sind: „in the middle“, „on the left side of the picture“.
- Den Ort in jeder Szene mit denselben Worten beschreiben.
- Große Köpfe und höchstens drei Personen. Weite Bilder von hinten zeigen.
- Eine ruhige Handlung je Szene, Hände, die auf etwas liegen.
- Bewegt sich die Kamera, sagen, was sie zeigen wird: „The camera rises slowly and shows the dark wooden ceiling above
  the castle.“ Sonst denkt sich das Modell etwas aus.

## Schritt 6: die Startbilder

Klicke auf **Startbild erzeugen**. Es entstehen zwei Varianten, die bessere ist gewählt; gefällt dir die andere besser,
klicke sie an. Dieses Bild entscheidet, wie der Clip aussieht, also nimm dir Zeit: Gesichter, Hände, Kleidung, wer wo
sitzt. Stimmt etwas nicht, ändere den Prompt und erzeuge neu. Das dauert drei Minuten, ein fertiger Clip länger.

![Zwei Startbilder zur Auswahl](../images/animated-film-start-de.jpg)

## Schritt 7: Erzählstimme und Musik

Die Zeitleiste hat unter den Bildern für beides eine eigene Bahn.

1. Klicke mit der rechten Maustaste unter der ersten Szene auf die Bahn **Sprecher** und wähle **Neue Szene hier**.
   Schreibe den Satz und beschreibe die Stimme einmal: „A warm, calm storyteller, a woman of about fifty, gentle and
   clear, as if reading a bedtime story.“ Klicke auf **Erzeugen** und hör sie dir an. Dieselbe Beschreibung klingt jedes
   Mal anders, wiederhole es also, bis dir die Stimme gefällt. Oder erzähl selbst: Unter **Stimme** wählst du **selbst
   aufnehmen**, liest den vorgeschlagenen Text ins Mikrofon und übernimmst ihn; dann sprechen alle Sätze mit deiner Stimme.
   Unter **Meine Stimmen** steht sie auch für deinen nächsten Film bereit.
2. Lege auf demselben Weg je Szene einen Satz an. Unter **Stimme** wählst du **gleich wie Szene …** und den ersten Satz. In
   3,5 Sekunden passen rund zehn Wörter.
3. Klicke mit der rechten Maustaste auf die Bahn **Musik** und wähle **Neue Szene hier**; sie wird so lang wie der Film. Ein
   Satz genügt: „Gentle orchestral fairy-tale music with celesta, harp and soft strings, warm and magical, a quiet
   ending. BPM: 72.“

![Ein Satz der Erzählstimme und ihre Stimme](../images/animated-film-voice-de.jpg)

## Schritt 8: der ganze Film als Entwurf

1. Klicke in der Zeitleiste auf eine leere Stelle. Rechts im Projektbereich stellst du **Qualität der Videoszenen** auf
   **Entwurf**. Jeder Clip rechnet dann nur seine erste Stufe, in einem Drittel der Zeit: Bewegung, Kamera und Ton sind
   schon die des fertigen Films, nur das Bild ist noch weich.
2. Klicke oben auf den grünen Knopf. Er kennt immer den nächsten Schritt: erst **… Szenen erzeugen**, das macht alle
   Clips und alles, was noch fehlt, dann **Alles in den Schnitt legen**.
3. Drücke die Leertaste und sieh dir den Film an. Passt die Handlung, schauen alle dorthin, wohin sie sollen, stimmt der
   Ton? Klappt eine Szene nicht, klicke sie an, ändere den Prompt und klicke auf **Neu erzeugen**; die anderen bleiben, wie
   sie sind. Gesichter und feine Details beurteile noch nicht, sie werden erst im nächsten Schritt scharf.

![Der grüne Knopf nach dem Entwurf: „4 Entwürfe fertig rechnen“](../images/animated-film-draft-de.jpg)

## Schritt 9: die fertigen Bilder und der Export

1. Ist der Entwurf gut, klicke wieder auf den grünen Knopf: **… Entwürfe fertig rechnen**. Jeder Clip rechnet aus seinem
   Entwurf weiter: dieselbe Bewegung, dieselbe Kamera, derselbe Ton, jetzt scharf in 1080p. Im Schnitt nimmt er den Platz
   seines Entwurfs ein. Sieh dir jeden Clip noch einmal an, vor allem die Gesichter.
2. Hat ein Clip einen Fehler? Klicke die Szene an, passe den Prompt an und klicke auf **Neu erzeugen**. Dann beim besseren
   auf **Take … behalten** und oben auf **In den Schnitt legen** klicken.
3. Der grüne Knopf heißt jetzt **Exportieren · YouTube 1080p**. Eine halbe Minute später ist der Film als MP4 fertig, die
   Untertitel liegen als SRT-Datei daneben. Die Lautstärke wird ausgeglichen, und die Musik wird leiser, solange die
   Erzählstimme spricht.

![Der fertige Film im Schnitt](../images/animated-film-edit-de.jpg)

**Der nächste Film mit denselben Figuren:** **+ ▾** → **Projekt exportieren** → **Mit Material**, dann **Projekt importieren …**
mit derselben Datei. Die Kopie hat alle Karten mit ihren Bildern; lösche ihre Szenen und schreibe neue.

**Ein längerer Film:** Schreibe die Geschichte zuerst als Liste von Bildern, ein Satz je Szene und so wenige Orte wie
möglich. Auf einem Laptop wie unten braucht eine Szene von 3,5 Sekunden rund 10 Minuten vom Startbild bis zum fertigen
Clip, eine Minute Film also rund drei Stunden. Das meiste davon ist Warten; die fertigen Clips können über Nacht
rechnen.

## Ein Laptop mit 16 GB Grafikspeicher und 32 GB Arbeitsspeicher

Diese Tipps gelten für einen Rechner wie eine RTX 3080 Laptop GPU mit 16 GB und 32 GB Arbeitsspeicher. Der
Einrichtungsassistent wählt dort schon die richtigen Fassungen: INT8 bei FLUX 3 und W4A8 bei LTX-2.5. Die
NVFP4-Fassungen sind für die RTX 50.

- **Strom und Kühlung:** Netzteil anschließen, in den Windows-Energieeinstellungen „Beste Leistung“ wählen und den Laptop
  auf eine harte, ebene Fläche stellen. Dieselbe Laptop-Karte läuft je nachdem sehr verschieden schnell.
- **Erst Speicher freimachen:** Spiele, Browser-Tabs mit Videos und andere große Programme schließen. In 1080p brauchte
  LTX-2.5 auf einem Testrechner mit 64 GB rund 34 GB Arbeitsspeicher. Mit 32 GB lagert Windows einen Teil in die
  Auslagerungsdatei aus; das geht, kostet aber Zeit, wie viel, ist noch nicht gemessen. Die Auslagerungsdatei auf
  „automatisch“ lassen, auf einer SSD mit 50 GB freiem Platz.
- **Szenen bis 18 Sekunden:** Mit Startbild rechnet das Studio 1,4 Sekunden Vorlauf dazu, und 16 GB Grafikspeicher tragen in
  1080p 20 Sekunden am Stück (NVIDIA ab RTX 30, 8 GB tragen 10). Zwei kurze Einstellungen erzählen ohnehin mehr als eine lange.
- **Erst der Entwurf, die fertigen Clips über Nacht:** Vier fertige Clips dauern rund 20 bis 25 Minuten. Windows bleibt
  wach, solange NVAI-open rechnet; den Deckel offen lassen.
- **Wenn ein fertiger Clip kriecht oder mit einem Speicherfehler abbricht:** andere Programme schließen, die die Grafikkarte
  nutzen, die Szene kürzen oder die Qualität auf **Schneller** statt **Beste** stellen: 1080p ohne den zusätzlichen
  Durchgang für Details, in rund zwei Dritteln der Zeit.

## Wenn etwas nicht stimmt

| Was du siehst | Was hilft |
|---|---|
| Die Figur sieht der Person nicht ähnlich | Erst neu erzeugen, dann ein anderes Foto probieren. In die Beschreibung schreiben, was das Gesicht besonders macht: Sommersprossen, Grübchen, runde Brille. |
| Das Hauptbild sieht noch wie ein Foto aus | Den anderen Vorschlag nehmen oder neu erzeugen. |
| Die Figuren passen nicht zueinander | Das Hauptbild der abweichenden neu erzeugen, bis Kopf und Augen zu den anderen passen. |
| Die Kleidung wechselt zwischen Szenen | Sie auf der Karte von Kopf bis Schuh beschreiben, nicht in der Szene. |
| Etwas ist schon zu früh im Startbild | In einen Satz verschieben, der mit „Then …“ beginnt. |
| Etwas Wichtiges ist verdeckt | Sagen, wo es ist: „floats above their heads, completely visible“. |
| Beim Kameraschwenk taucht etwas auf, das niemand bestellt hat | Sagen, was die Kamera zeigen wird, oder sie stehen lassen. |
| Ein Gesicht am Hinterkopf | Für diese Szene nur die Ansicht „Rücken“ wählen. |
| Kleine Gesichter wirken verschmiert | Näher heran oder weniger Personen, oder sie von hinten zeigen. |
| Hände verschmieren | Langsamere, ruhigere Handlung; Hände, die etwas halten oder berühren. |
| Der Clip redet von selbst | Den Satz „Sound: …“ mit „no speech“ beenden. |

Für einen privaten Film brauchst du nichts weiter. Wer ihn veröffentlicht oder verkauft, sieht vorher in die Lizenzen
der Modelle: Sie stehen unter „Modelle“ und in [MODELLE.md](MODELLE.md).

Mehr über [Charakterkarten](CHARAKTERKARTEN.md), das [Studio](STUDIO.md) und die
[besten Einstellungen je Aufgabe](EINSTELLUNGEN.md).
