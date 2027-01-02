# Studio: ganze Videos aus Szenen

*English: [../STUDIO.md](../STUDIO.md)*

Das Studio ist der erste Reiter, wenn NVAI-open startet, und nimmt das ganze Fenster ein. Oben komponierst du: Szenen
mit Prompt auf Bahnen für Bild, Sprecher, Musik und Klang, dazu Marker, die sagen, was wohin kommt. Unten schneidest
du die echten Clips. Ist der Schnitt fertig, exportiert das Studio mit dem Video-Encoder deiner Grafikkarte. Es ist auf
hochwertiges 1080p ausgelegt: Videoszenen entstehen in höchster Qualität, jedes KI-Video wird zusätzlich verlustfrei
aufbewahrt, und komprimiert wird erst beim Export. Claude Code kann das alles genauso, und auch NVAI-open für Mac hat
das Studio ([Auf dem Mac](#auf-dem-mac)).

**Neu hier?** Das Tutorial [Erste Schritte im Studio](tutorials/erste-schritte.md) zeigt das ganze Fenster in gut zwei Minuten (Video auf Englisch).

![Das Studio: oben die Schrittleiste mit dem nächsten Schritt und die Szenenkarten, links das Material, in der Mitte der Monitor, rechts die gewählte Szene, unten Komposition und Schnitt](../images/studio-de.jpg)

## Die zwei Zeitleisten

**Komposition** (oben): Jede Szene ist ein Prompt, ein Modell und eine Länge auf einer von vier Bahnen.

| Bahn | Was sie erzeugt |
|---|---|
| Bild/Video | Videoclips mit Ton (LTX-2.5) oder Standbilder (jedes Bildmodell) |
| Sprecher | Gesprochene Zeilen mit einer beschriebenen Stimme (Qwen3-TTS) oder der aus einer Aufnahme (Chatterbox), siehe [Sprecherstimme](#sprecherstimme) |
| Musik | Instrumentalmusik bis 5 Minuten (Stable Audio 3) |
| Klang | Geräusche und Atmosphäre (Stable Audio Open) |

**Schnitt** (unten): die Clips des fertigen Videos auf den Spuren V1, V2 (über V1) … und A1, A2 …. Jeder Clip hat
einen Anfangs- und einen Endpunkt, eine Geschwindigkeit, eine Lautstärke und auf Wunsch einen Übergang am Anfang.

**Übernehmen** legt die gewählten Takes in den Schnitt. Ein Clip bleibt mit seiner Szene verbunden: Szene neu
erzeugen, übernehmen, und der Clip bekommt das neue Material, dein Schnitt bleibt.

## Der Assistent

Neu im Studio? **✨ Assistent** neben „Übernehmen“ führt in sieben kurzen Schritten durch ein ganzes Video. Das Studio
fragt einmal beim Start und bei jedem neuen Projekt („Nicht mehr anzeigen“ schaltet das ab, der Knopf bleibt).

![Der erste Schritt des Assistenten: neun Wege, vom Musikvideo bis zur Animation](../images/studio-wizard-de.jpg)

1. **Weg:** Musikvideo zu deinem Song, eine durchgehende Einstellung, ein Produkt mit echtem Druck, eine
   Kurzgeschichte in Szenen, ein langes Video aus einem Szenario, mit Sprecher, eine Figur spricht, ein Gesicht aus
   einem Foto oder Animation. **Musikvideo zu deinem Song** lädt deinen Song, misst Tempo und Takte, legt die Szenen
   auf sein Raster und macht die Gesangsszenen lippensynchron zum echten Gesang: [MUSIKVIDEO.md](MUSIKVIDEO.md).
2. **Idee:** ein, zwei Sätze, der Ort, einer der zwölf [Stile](#stile-ein-aussehen-für-figuren-und-film) mit
   Vorschaubild, eine Stimmung (sie bestimmt Licht und Musik) und das Format (YouTube oder Shorts).
3. **Figuren:** so viele, wie mitspielen; jede sieht in jeder Szene gleich aus.
   - **+ Neue Figur:** beschreiben und einen von vier Entwürfen wählen, auf Wunsch mit deiner Skizze oder einem Bild als
     Vorlage. Während die Entwürfe entstehen, kannst du schon die nächste beschreiben.
   - **+ Karte …:** eine fertige Figur, ein Fahrzeug oder ein Requisit aus einem deiner Projekte, mit Bildern, LoRAs und
     Stimme.
   - **+ Figur aus LoRA …:** eine selbst trainierte; Name, Stärke und Auslösewort kommen aus der LoRA.
   - **Ohne Figuren** für Orte, Dinge und Natur: Dann entstehen die Startbilder direkt aus deinen Szenen, und Sätze liest
     ein Sprecher aus dem Off. Bei „Gesicht aus einem Foto“ lädst du stattdessen ein Porträt und sagst, welche Rolle die
     Person spielt.
4. **Szenen:** wie viele (drei Vorschläge mit Filmlänge und Rechenzeit oder eine eigene Anzahl bis 20), was in jeder
   Einstellung passiert, der Bildausschnitt, 4 bis 6 Sekunden und ein Satz. Ein Name im Text holt die Figur ins Bild; die
   Knöpfe unter dem Text ändern, wer zu sehen ist. Neben dem Satz wählst du, wer ihn spricht: eine der Figuren oder ein
   Sprecher aus dem Off. **✨ Szenen vorschlagen** (seit 1.12.1) schreibt dir eine erste Fassung: Das Sprachmodell auf
   deinem Rechner macht aus der Idee je Szene Ausschnitt, Handlung und Satz, in der Sprache deiner Idee und in wenigen
   Sekunden. Lies sie und ändere, was du willst; „Neu vorschlagen“ bringt einen anderen Verlauf, und dein Text von
   davor kommt mit einem Klick zurück.
5. **Ton:** die Sprache der Sätze und eine Stimme für jeden, der spricht: eine fertige, eine in eigenen Worten, deine
   eigene über das Mikrofon, eine Aufnahme (Datei oder etwas aus dem Verlauf) oder die Stimme einer Karte. „▶ Probe anhören“ spricht den
   ersten Satz, bevor irgendetwas anderes rechnet, und die gewählte Probe gibt die Stimme vor. Für die Musik 22 Vorschläge
   (die Stimmung wählt einen vor) und ein Prompt-Feld, um ihn zu ändern oder einen eigenen zu schreiben.
6. **Modelle:** Vorgewählt sind die besten Modelle für deine Grafikkarte, mit der zu erwartenden Zeit aus dem
   [Hardware-Katalog](MODELLE.md#deine-hardware); je Aufgabe lässt sich ein anderes wählen. Fehlt ein Modell, fragt
   der Assistent, ob er es laden soll. Darunter wählst du, wie die Videos entstehen, jeder Weg mit seiner Zeit auf deiner
   Karte:
   - **Gleich fertig,** in bester Qualität.
   - **Schnelle Entwürfe, danach finalisieren:** Jede Szene rechnet erst nur ihre erste Stufe. Was gefällt, wird mit
     „⇧ Final“ der fertige Clip, mit derselben Bewegung und demselben Ton, nur scharf. Entwürfe und Finals zusammen
     brauchen rund ein Zehntel bis ein Drittel länger als der direkte Weg; das lohnt sich, sobald du ein, zwei Szenen neu
     machen würdest.
   - **Schneller,** mit weniger Detail.

   MiniMax H3 steht ebenfalls zur Wahl, sobald du seine Lizenz unter „Modelle“ bestätigt hast; es macht den Ton selbst, die
   Lippen folgen gesprochenen Sätzen aber nicht, die bleiben auf der Spur „Stimme“.
7. **Los:** Der Assistent legt ein normales Studio-Projekt an, erzeugt je Szene zwei Startbilder zur Auswahl und
   danach die Videos. Eine kleine Karte sagt, wie es weitergeht (Takes prüfen, Übernehmen, Exportieren).

![Schritt 3: drei Figuren aus den Karten eines fertigen Projekts](../images/studio-wizard-characters-de.jpg)

<table><tr>
<td><img src="../images/studio-wizard-models-de.jpg" alt="Schritt 6: die besten Modelle für diese Grafikkarte und drei Wege zu den Videos, jeder mit seiner Zeit"></td>
<td><img src="../images/studio-wizard-board-de.jpg" alt="Schritt 7: zwei Startbilder je Szene, die gewählten sind markiert"></td>
</tr></table>

Die Figuren stammen aus dem [Trickfilm](TRICKFILM.md). Die Startbilder in Schritt 7 sind aus einem anderen Lauf: Somi, der
Hase aus dem [Kurzfilm](KURZFILM.md), legt auf, im Stil „Tusche“ und in der Stimmung „Lässig“, drei Szenen und ein Satz.

Die Prompts baut der Assistent aus festen englischen Bausteinen und deinen Worten. Deine Beschreibungen werden vorher
ins Englische übertragen, weil Bild- und Videomodelle Englisch am besten verstehen; gesprochene Sätze bleiben, wie du
sie geschrieben hast. Jeder Sprecher behält seine Stimme: Die gewählte Probe oder der erste Satz gibt sie vor, alle weiteren übernehmen sie.

Vor den Videos sieht sich der Assistent das gewählte Startbild jeder Szene an und schreibt aus, was sich darin bewegt (seit
1.12.1, mit LTX-2.5): Mit ein paar Worten blieb ein kleines Motiv oft einfach stehen. Der Text steht danach in der Szene,
du kannst ihn lesen und ändern. In eigenen Szenen schreibt „Prompt ausbauen“ die Bewegung ebenfalls aus.

![Dasselbe Startbild, derselbe Seed und derselbe Moment: Mit ein paar Worten bleibt der Schmetterling auf dem Buch, mit der ausgeschriebenen Bewegung hebt er ab](../images/assistant-motion-de.jpg)

Bei **Produkt mit echtem Druck** fragt Schritt 3 statt nach einer Figur nach einem Foto des Produkts: ein Packshot auf
schlichtem Grund oder ein Foto, auf dem du ein Rechteck um allen Druck ziehst. Die Startbilder entstehen mit ihm als
Vorlage. Nach jedem fertigen Clip legt das Studio den echten Druck von selbst wieder auf (siehe „🏷 Druck
wiederherstellen“ unten), und der Clip mit Druck wird der gewählte Take. Danach die Leiste über dem Video prüfen: grün
heißt gefunden, orange unsicher, rot nicht gefunden; bei Rot am Take ein grobes Suchrechteck um das Produkt ziehen und
neu rechnen. Das Produkt groß im Bild, das Etikett zur Kamera, die Bewegung ruhig.

Bei **Langes Video aus einem Szenario** schreibst du die ganze Handlung und die Länge, bis fünf Minuten. Das lokale
Sprachmodell teilt sie in Einstellungen von 3 bis 5 Sekunden: jede ist entweder ein Schnitt mit eigenem Startbild oder
setzt die Einstellung davor fort, deren letzte Bilder mitgehen. Nach höchstens vier Anschlüssen kommt ein Schnitt mit
neuem Startbild, damit Gesichter und Farben nicht wegdriften. Jede Einstellung lässt sich ändern, bevor etwas rechnet.
Jeder fertige Clip bleibt im Projekt; nach einem Absturz oder Neustart rechnet „Erzeugen“ nur, was fehlt, und ein
abgebrochener Clip setzt nach seiner letzten gesicherten Stufe fort (siehe „Unterbrochene Aufträge“ unten). Nach jedem
Anschluss misst das Studio die Naht und markiert die Szene, wenn das Bild dort sichtbar springt, wo die übernommenen
Bilder enden: neu rechnen oder so lassen. Der Export legt die gesprochenen Sätze als Untertitel (SRT) neben den Film.
Ein Rechtsklick auf eine Bahn der Komposition bietet „Szenario hier …“ an: Der Assistent beginnt mit diesem Weg und
legt die Einstellungen ab dieser Stelle ins offene Projekt; Name, Format und Qualität des Projekts bleiben.

Bei **Gesicht aus einem Foto** entsteht jedes Startbild aus dem Porträt, und jeder Clip endet wieder in seinem
Startbild, damit das Gesicht über den ganzen Clip hält. Ein bewegter Hintergrund (Wasser, Rauch) steht dann eher
still. Das Foto bleibt auf deinem Rechner.

## Die Schrittleiste

Über der Arbeitsfläche zeigt eine Leiste, wo das Projekt steht: Idee, Szenen, Startbilder, Videos, Schnitt, Export, je
mit einer kurzen Zahl wie „3 von 4“. Der grüne Knopf daneben macht den nächsten Schritt und sagt, wie lange er auf
deiner Hardware dauert, etwa „Startbilder für Szene 1 und 2 erzeugen ≈ 5:00“ oder „Alles in den Schnitt legen ·
2 Clips“. Darunter zeigt eine Reihe Szenenkarten den Zustand jeder Szene: Startbild fehlt, wartet auf Szene 3, rechnet
mit Restzeit, Take wählen, fertig oder **veraltet**: Eine Anschluss-Szene, deren Vorlage einen neuen Take bekam,
beginnt noch mit dem alten Ende, und ihre Eigenschaften bieten „Neu rechnen“ oder „So lassen“. Rechtsklick oder ×
entfernt eine Karte (Strg+Z holt sie zurück), Ziehen sortiert die Szenen einer Bahn um. Der Klappknopf (⌄) hinter „Exportieren“
klappt die ganze Leiste weg; die Kartenreihe startet zugeklappt.

Während Aufträge laufen, zeigt die Auftragsleiste unten rechts in jedem Reiter, was läuft, was wartet und was fertig
ist, mit Restzeit; „Zeigen“ springt zum Ergebnis.

**Vollbild (seit 1.9.5):** „⛶ Vollbild“ neben „Takes (n)“ in der Szene oder ein Doppelklick auf einen Take zeigt die
Takes groß, in Schleife mit Ton; ← und → blättern, Enter wählt den gezeigten, Esc schließt. Ein einfacher Klick auf
einen Take wählt ihn wie bisher. Ein Klick auf das Startbild in den Eigenschaften zeigt es genauso groß, zusammen mit
den Varianten von „Startbild erzeugen“; Enter macht das gezeigte zum Startbild. In der Liste unter „Auswählen oder
hochladen …“ zeigt ein Doppelklick oder ⛶ in der Ecke ein Bild groß, ← → blättern durch die Liste. Takes, Varianten und
Liste zeigen jedes Bild ganz im Format des Projekts, im Hochformat-Projekt hochkant. Solange eine Großansicht offen ist,
wirken die Tasten nur dort: Esc wählt die Szene nicht mehr ab, ← → lassen den Abspielkopf stehen.

**Vergleichen (seit 1.9.15):** „⇄ Vergleichen“ neben den Takes legt sie übereinander. Die Zifferntasten schalten an
derselben Stelle und im selben Moment um, Leertaste spielt ab, ← → gehen Bild für Bild, Z wechselt zwischen Einpassen,
100 % und 200 %, ein Klick vergrößert die Stelle, Enter nimmt die gezeigte Fassung. Dasselbe Fenster öffnet sich bei
mehreren Ergebnissen unter „Generieren“, im Verlauf (mit „⇄ Vormerken“ auch über Aufträge hinweg) und für markierte
Clips im Schnitt („⇄ Vergleichen“ rechts oder im Rechtsklick-Menü).

## Schritt für Schritt

1. **Neues Projekt:** oben links „+“ neben der Projektauswahl, dann „Neues Projekt“. Es beginnt mit 1920 × 1080 und
   24 fps. Name, Format und die Qualität der Videoszenen stehen rechts in den Eigenschaften; ein Klick ins Leere zeigt
   sie.
2. **Szenen anlegen:** Doppelklick auf eine Bahn und in den Eigenschaften den Prompt schreiben. Eine Szene verschiebst
   du durch Ziehen, ihre Länge am rechten Rand. Eine neue Szene beginnt wie eine aus dem Assistenten (seit 0.5.30, Mac
   0.5.11): mit dem besten geladenen Modell ihrer Bahn (LTX-2.5 für Video, Qwen3-TTS für Stimmen, Stable Audio 3 für
   Musik, Stable Audio Open für Geräusche), eine Videoszene 5 s lang, in einer Lücke nur bis zur nächsten Szene, Musik
   so lang wie der Film, Geräusche 4 s. „Prompt ausbauen“ macht aus deiner Idee, in jeder Sprache, den englischen Text der Szene: erst was zu sehen ist, dann „Then …“ für das, was später
   geschieht, die Kamera und der Ton; gewählte Charakterkarten heißen darin „the boy“ oder „the mother“, ihr Aussehen
   kommt von den Karten (seit 1.9.16). Hinweise unter den Eigenschaften nennen, was oft schiefgeht: ein Clip,
   der für den Grafikspeicher der Karte zu lang ist, eine Figur ohne Startbild, ein Prompt nicht auf Englisch, ein
   Sprechersatz unter einem Video, das eigenen Ton macht. Eine Videoszene kann mit einem **Startbild** beginnen (seit
   0.5.27, Mac 0.5.6): ein Bild aus dem Material auf das Feld in den Eigenschaften ziehen oder mit „Auswählen oder
   hochladen …“ aussuchen (seit 1.9.4 auch aus anderen Ordnern, per Suche oder als Upload in den Projektordner). Ein Bild
   in einem anderen Format als das Projekt wird für den Clip beschnitten; [erweitere es](#ein-bild-erweitern) stattdessen. Beim Wechsel auf „Nur Text“, Schleife oder Anschluss bleibt es
   gemerkt und ist unter „Startbild“ wieder da (seit 1.9.15). „Startbild erzeugen“ macht wie der Assistent zwei aus dem Prompt (mit den Figuren
   der Szene, ohne schwarze Balken); das bessere wird das Startbild, das andere ist einen Klick entfernt. Es zeigt den
   Anfang des Clips: Was erst später geschieht, kommt in einen Satz, der mit „Then …“ beginnt; den lässt das Bild weg
   (seit 1.9.16), wie die Sätze über Kamera und Ton. So bleiben eine
   Figur oder ein Ort über mehrere Einstellungen gleich. Geht die Geschichte im selben Raum weiter, setze den Haken bei
   **Gleicher Ort wie in Szene …** (seit 1.10.1): Das Startbild entsteht dann aus dem letzten Bild der Szene davor, mit
   demselben Raum, derselben Kamera und demselben Licht, und nur wer dort noch fehlt, kommt von seiner Karte dazu
   ([Tutorial mit Bildern](tutorials/szenen.md)). Damit jemand Neues beim Schnitt nicht aus dem Nichts auftaucht, lass ihn
   [mit einer eigenen kurzen Szene hereinkommen](tutorials/szenen.md#6-papa-hereinkommen-lassen). Was der Clip zeigt, gehört ganz ins Startbild: Einen vom
   Bildrand angeschnittenen Gegenstand erfindet das Videomodell, sobald er ins Bild kommt. Kamerasätze des Video-Prompts („the camera is mounted on a
   steel arm …“) bleiben seit 1.9.5 aus dem Bild, weil FLUX die Halterung zeichnete. Zeigt eine Einstellung nur einen
   Teil eines Fahrzeugs (Rad, Haube, Fenster, Fußraum), setzte FLUX eine Karte mit dem ganzen Fahrzeug als Miniatur ein,
   und ohne Karte kam das Fahrzeug falsch heraus (Breite, Scheiben, Seite): Solche Startbilder aus einem abgenommenen
   Bild ausschneiden oder mit ihm als Vorlage bearbeiten. Die Sitzseite so beschreiben, wie sie im Bild liegt („the
   driver in the right half of the windscreen as seen from the camera“ bei einem Linkslenker, der auf die Kamera
   zufährt). Seit 1.9.5 warnen die Hinweise der Szene, wenn eine Szene mit Fahrzeugkarte und ohne Startbild eine
   Nahaufnahme eines Fahrzeugteils ist. Das Startbild einer Szene folgt ihrem gewählten Take, das Foto für „Gesicht nachrechnen“ kommt aus der
   ersten Personenkarte der Szene (seit 1.9.5). Ein Anschluss hat Vorrang: Dann
   beginnt der Clip mit dem Ende der Szene davor. Ein Bild, das du auf die Szene selbst ziehst, wird weiterhin ein Take.
   Der Weg und „Feineinstellung“ darunter bieten wie im Reiter „Generieren“ an, was das gewählte Modell kann:
   **Referenzbilder** (FLUX 3, Qwen-Image-Edit, Krea 2 als Stilvorlage, Wan VACE), **Endbild** oder Schleife und ein
   **Layout-Video** mit LTX-2.5 oder (seit 1.8.5) MiniMax H3 Referenz, dort im Prompt `<Video 1>`, eine
   Tonbeschreibung mit Kandinsky 6. Seit 0.5.41 auch Qualität, 48 fps und Zeitlupe
   einer LTX-2.5-Szene, ihre LoRAs und ihr Seed. Seit 1.19.0 lassen sich die eigenen Rechenkerne von NVAI-open (Triton) dort zum Vergleichen
   abwählen; am gewählten Take steht, womit er gerechnet ist. Aus dem Material ziehen oder aus dem Projektordner
   wählen; ein Klick entfernt sie. Auf dem Mac (seit 0.5.15) gibt es Referenzbilder für Standbilder mit FLUX.2 Klein.
   Bei MiniMax H3 Referenz (seit 1.8.5) stehen die **Charakterblätter** gleich unter dem Weg, im Prompt `<Picture 1>`,
   `<Picture 2>` …; „＋ Charakterblatt erstellen“ malt dort eins aus einer Beschreibung und legt es in den
   Projektordner, die kleinen Gesichter mit der Nahaufnahme nachgerechnet. „＋ Standbilder aus einem Video“ (seit
   1.9.14) nimmt stattdessen scharfe Bilder einer Person aus einem Video als Referenzen: das Aussehen aus dem Video,
   die Bewegung aus dem Prompt. Seit 1.8.6 hat jede Videoszene das
   Klappmenü **Blocking**: Es wählt MiniMax H3 Referenz (oder bietet das Laden an), nimmt das Beispiel-Blocking oder
   speichert das Blender-Skript und setzt eine Prompt-Vorlage ein, mit den Tipps; dieselbe Hilfe wie Generieren →
   Blocking.

   ![Referenzbilder und Zusätze einer Szene mit FLUX 3](../images/studio-extras-de.jpg)

3. **Marker setzen:** Doppelklick auf die Markerzeile oder M für eine Notiz am Abspielkopf.
4. **Szenen erzeugen:** erzeugt alle Szenen ohne Take. Ton und Standbilder kommen zuerst, dann die Videos; eine
   Anschluss-Szene wartet auf die Szene davor, eine Sprecher-Szene auf die Stimme, die sie übernimmt. Solange es läuft, zeigt die Leiste neben „Übernehmen“ die Szene, die
   gerade entsteht, mit Prozent und wie viele fertig sind (etwa „Far view 63 % · 2/5“). „✕ Abbrechen“ (zweimal
   klicken) beendet alle laufenden und wartenden Aufträge des Projekts; fertige Takes bleiben. Um eine Szene neu zu
   erzeugen, sie auswählen: Der Knopf heißt dann „Gewählte erzeugen“, und die Eigenschaften der Szene bieten
   „Neu erzeugen“. Jeder Take bleibt unter „Takes“ in den Eigenschaften; ein Klick dort wählt den, den Übernehmen in
   den Schnitt legt. Jeder neue Video-Take wird vorher geprüft (seit 1.9.0): Eine Marke am Take zeigt ⚠, wenn das
   Bild in einem Drittel des Clips stillsteht, einfriert oder ein Gesicht so klein ist, dass Augen und Mund oft
   kaputtgehen; ⓘ markiert, was man ansehen sollte, etwa einen stehenden Hintergrund oder seine Laufrichtung (zum
   Vergleich mit der Fahrtrichtung im Prompt). Tooltip und die Zeile unter den Takes nennen den Befund; ältere Takes
   prüft „Takes prüfen“. Weicht das Gesicht einer Person vom Foto ab oder fehlen bei kleinen Gesichtern die Pupillen, malt
   „☺ Gesicht nachrechnen“ in den Eigenschaften der Szene das Gesicht aus dem Originalfoto neu, als neuer Take; das
   Foto findet das
   Studio meist selbst ([AUGENKORREKTUR.md](AUGENKORREKTUR.md); nur für Clips ohne Sprechen, der Mund bewegt sich
   danach nicht). Bei mehreren Personen im Bild zuerst anklicken, wessen Gesicht gemeint ist.
   Bei breiigen Zähnen oder unruhigem Mund in einem Take mit Sprechen bietet derselbe Abschnitt „Mit
   Ton“: LTX-2.5 zeichnet den Mund nach dem eigenen Ton des Takes neu, ohne Foto. „Im Video tauschen“
   ändert Kleidung, Objekte oder die Haltung eines Takes oder lässt eine andere Person seine Bewegung ausführen
   ([VIDEO_TAUSCHEN.md](VIDEO_TAUSCHEN.md)); das Ergebnis ist ein neuer Take. Hat das Videomodell den kleinen Druck auf einem Produkt zerlaufen
   lassen, legt „🏷 Druck wiederherstellen“ den echten Druck aus einem scharfen Bild derselben Produktseite zurück, als
   neuer Take (ein Bild des Produkts aus dem Material aufs Feld ziehen; bei einem Foto ein Rechteck um das Etikett
   ziehen; wo ein kleines Produkt nicht gefunden wurde, einen groben Suchbereich auf dem Video ziehen,
   [Einzelheiten](MODELLE.md#zerlaufenen-produktdruck-wiederherstellen-seit-130)). Das rechnet nur auf der CPU, neben
   der Grafikkarte. Die Eigenschaften einer Szene oder eines Clips zeigen, was man
   meist braucht; Vorlagen und Figuren, Optionen, „Gesicht nachrechnen“, „Druck wiederherstellen“ und die
   Feineinstellung (beim Clip: Zuschnitt und Tempo, Übergang, Skalieren) sind zugeklappt, je mit einer Zeile Stand, und
   was man öffnet, bleibt offen. Neben dem Namen eines Clips steht in Klammern, womit er gerechnet ist (seit 1.10.1):
   Auflösung, Qualität, Modell, Schritte, Seed und LoRAs.
5. **Übernehmen**, dann **schneiden:** Mit der Auswahl (V) Clips und ihre Ränder ziehen, mit dem Schneidewerkzeug (C)
   per Klick teilen; Strg+K schneidet am Abspielkopf. Ein Rechtsklick zeigt überall, was geht.
6. **Exportieren:** Format wählen und „Exportieren“ klicken. Das Video steht danach auch im Verlauf.

![Während Szenen erzeugt werden: neben „Übernehmen“ die Szene, die gerade entsteht, mit Prozent, und Abbrechen](../images/studio-progress-de.jpg)

Das Studio speichert jede Änderung sofort, Rückgängig reicht 100 Schritte zurück. „Löschen“ neben dem Projekt
verschiebt es in den Papierkorb des Studios (`studio\papierkorb` im Datenordner).

## Ein Bild erweitern

Seit 1.11.0 lässt sich ein Bild, das nicht das Format deines Films hat, auffüllen statt beschneiden: Aus einem Hochkantfoto
wird ein breites Startbild. „⤢ Erweitern“ steht neben dem Startbild einer Videoszene und unter den Takes eines Standbilds.
Es öffnet sich ein Rahmen im Format des Projekts mit deinem Bild darin; die schraffierte Fläche wird dazu gemalt.

- Zieh das Bild an die Stelle, an der es sitzen soll, oder nimm die zwei Regler für die Lage.
- „Größe im Rahmen“ macht es kleiner. Dann ist rundum Platz, und die Figur rückt von der Kamera weg.
- Wenn du magst, schreib auf Englisch dazu, was außen zu sehen sein soll („tall pine trees on both sides“). Leer geht die
  Szene einfach weiter.

FLUX 3 malt die neue Fläche, dein Bild selbst bleibt, wie es ist. Eine Videoszene nimmt das Ergebnis als Startbild, ein
Standbild bekommt es als neuen Take, und das alte Bild bleibt einen Klick entfernt. Eine Nahaufnahme nicht nach oben und
unten erweitern: Im Test kam das Motiv ein zweites Mal. Dort besser zuschneiden
([Fassung in anderem Format](#fassung-in-anderem-format)).

Nur ein Bild mit eigenem Rand, etwa weißes Papier um ein Aquarell oder ein Rahmen, wird ganz neu gemalt, auch Gesichter.
Der Dialog sagt es vorher. Schneide den Rand vorher ab, wenn das Bild bleiben soll, wie es ist.

### Aufbau nach Vorlage

Manchmal geben Worte die Haltung, die Anordnung oder die Form nicht her, die du im Kopf hast. Der Abschnitt „Aufbau nach
Vorlage“ an einem Standbild oder Startbild nimmt dafür ein Bild: ein Foto (Umrisse oder nur die Haltung), deine eigene Skizze
oder eine Tiefenkarte aus Blender. Es gibt vor, wo etwas steht, der Prompt sagt, was es ist. „Wie streng“ steht bei einer Skizze auf 50 %, sonst auf 80 %, so gemessen.

Diese Bilder rechnet Qwen-Image-2512, das Studio wechselt von selbst dorthin. Es nimmt keine Referenzbilder und kennt deine
Charakterkarten deshalb nur aus ihren Beschreibungen. Der Zusatz dafür hat 3,5 GB; das Studio bietet den Download gleich dort
an. Welche Art von Vorlage wofür gut ist: [MODELLE.md](MODELLE.md#aufbau-nach-vorlage).

## Material

Die Liste links zeigt dein Material, neueste zuerst, als Liste oder als Kacheln, mit Filter und einer Suche über alle
Ordner. ◆ zeigt ein Video mit verlustfreier Kopie, ● Material, das im Schnitt liegt. Die Linie neben der Liste macht
sie breiter, wenn du sie ziehst; die Eigenschaften rechts lassen sich genauso ziehen, ein Doppelklick stellt sie
zurück. Seit 0.5.40 (Mac 0.5.15) gehen beide so weit, bis der Monitor noch 200 Pixel hat, die andere Spalte macht Platz;
eine breite Liste zeigt mehrere Spalten. Der Kapsel-Knopf (seit 1.9.3; im Material direkt vor „Liste“, in den
Eigenschaften immer ganz rechts oben) lässt Material bzw. Eigenschaften bis ganz nach unten reichen: Die Zeitleisten
rücken zur Seite, die Spalte bekommt die volle Höhe. Ein zweiter Klick legt die Zeitleiste wieder darunter.

Wurde die Datei eines Takes oder Clips außerhalb von NVAI-open gelöscht oder verschoben, sagt das Studio es: Der Clip
wird in der Zeitleiste rot, die Szene zeigt „Take fehlt“, und der Export nennt die Clips, die er nicht findet. Dann
einen anderen Take wählen, die Szene neu erzeugen oder den Clip löschen.

**Jedes Projekt hat seinen eigenen Ordner** unter `assets\Studio\<Projektname>` im Datenordner. Takes, Exporte, die
letzten Bilder für Anschlüsse und was du hochlädst, landen dort. Im Reiter „Generieren“ schickt „Ablegen in“ über dem
Generieren-Knopf Bilder, Videos und Ton direkt in den Ordner eines Projekts. Der Ordner-Knopf neben dem
Hochladen-Knopf blendet die Ordner ein; „..“ geht eine Ebene hoch. „Verlauf leeren“ lässt Projektordner in Ruhe, und
ein gelöschtes Projekt behält seinen Ordner. Eine gelöschte Charakterkarte steht einen Tag lang ganz oben im Verlauf:
Dort holst du sie zurück oder löschst sie endgültig.

![Das Material mit Ordnern: auf der obersten Ebene die Projektordner, im Projektordner führt „..“ eine Ebene hoch](../images/studio-folders-de.jpg)

**Anklicken** spielt eine Datei im Monitor ab; Esc führt zurück zum Schnitt. Die Eigenschaften zeigen ihren
Dateinamen (ein Klick markiert ihn, „Kopieren“ legt ihn in die Zwischenablage), ihre Angaben, den Download der
verlustfreien Kopie, „Am Abspielkopf einfügen“ und „Löschen“. Die Suche über der Liste findet Dateien auch über den
Namen. Auf eine Spur gezogen wird eine Datei zum Clip, auf eine Szene gezogen zum Take. Was im Schnitt liegt, lässt
sich erst nach seinem Clip löschen.

![Im Material angeklickt: Der Clip läuft im Quellmonitor, die Eigenschaften zeigen seinen Dateinamen mit „Kopieren“ und seine Angaben](../images/studio-source-de.jpg)

Verlustfreie Dateien und hochgeladene MKV-, MOV- oder AVI-Dateien spielt kein Browser ab, deshalb macht NVAI-open
dafür eine H.264-Vorschau zum Ansehen. Export und Download nehmen das Original.

## Sprecherstimme

[Tutorial mit Video](tutorials/eigene-stimme.md): Deine eigene Stimme erzählt.

Sprecher-Szenen sprechen ihren Text mit Qwen3-TTS (Apache-2.0, 10 Sprachen, darunter Deutsch und Englisch), eine Stimme
aus einer Aufnahme mit Chatterbox (MIT, 19 Sprachen, seit 1.9.8). Den Text schreibst du in das Feld, in dem andere Szenen ihren Prompt haben; Satzzeichen setzen die Pausen. Unter „Stimme“
wählst du, woher die Stimme kommt:

- **beschreiben:** ein Satz mit Geschlecht, Alter, Tonlage, Tempo und Stimmung, etwa „eine ruhige, tiefe
  Männerstimme, etwa fünfzig, warm und leicht rau“. Jeder Seed klingt etwas anders, deshalb von der ersten Zeile ein
  paar Takes anhören.
- **gleich wie Szene …:** spricht mit der Stimme einer anderen Sprecher-Szene und wartet, bis jene einen Take hat. Spricht
  sie aus einer Aufnahme, ist die Aufnahme selbst die Vorlage; bei einer beschriebenen Stimme ist es ihr Take samt Text.
  So bleibt ein Sprecher über viele Zeilen gleich: Im Test lagen die Zeilen bei einer Ähnlichkeit von 0,99 zu ihrer
  Vorlage.
- **selbst aufnehmen:** deine eigene Stimme über das Mikrofon. Wähle die Sprache, die du sprichst, und das Mikrofon, lies
  den vorgeschlagenen Text bis zum Ende vor (rund zehn Sekunden), hör rein, gib der Stimme einen Namen und übernimm sie.
  „Akzent oder Dialekt“ behält deine Sprechweise oder entfernt den Akzent ([wie](MODELLE.md)). Das Mikrofon geht im
  Browser auf dem Rechner, auf dem NVAI-open läuft.
- **Meine Stimmen** (seit 1.11.0): jede Stimme, die du aufgenommen oder behalten hast, mit Namen, in jedem Projekt, in
  „Generieren“ und im Assistenten. Unter der Auswahl hörst du sie an, benennst sie um oder löschst sie. Ein Projekt
  bekommt seine eigene Kopie: Es klingt also gleich, auch wenn du die Stimme löschst oder das Projekt auf einen anderen
  Rechner mitnimmst.
- **aus einer Aufnahme:** eine Ton- oder Videodatei des Projekts und die Sprache. Chatterbox sucht die besten 10
  Sekunden selbst, macht drei Takes und legt den besten nach vorn. Ohne Chatterbox nimmt Qwen3-TTS die ersten 20 s (drei
  Sekunden reichen) und übernimmt mit dem genauen Wortlaut der Aufnahme auch die Sprechweise. „In ‚Meine Stimmen‘
  behalten“ macht die Datei in jedem Projekt wählbar. Nur Aufnahmen nehmen, deren Sprecher zugestimmt haben.

Eine Sprecher-Szene wird so lang wie ihr Take, so schneidet Übernehmen nie das Satzende ab. Übernehmen legt die Zeilen
auf eine eigene Tonspur „Stimme“ (auf dem Mac ab 0.5.4), die es beim ersten Mal anlegt; sie lässt sich wie jede Spur entfernen, das nächste
Übernehmen legt sie wieder an. Geräusche bekommen ebenso eine eigene Spur „Klang“ (seit 0.5.31, Mac 0.5.12; vorher
teilten sie A2 mit der Musik und schnitten ein Loch hinein). Der Export bringt die Mischung auf −14 LUFS. Im Test brauchten drei Zeilen samt Laden
des Modells 30 s.

## Projekteinstellungen

Ein Klick ins Leere zeigt rechts das Projekt. Was hier steht, gilt als Vorgabe für alle Szenen; eine einzelne Szene kann
unter „Optionen“ davon abweichen.

- **Qualität der Videoszenen:** „Beste“ oder „Schneller“, für die Videomodelle, die beide Wege haben. Das Feld nennt die,
  die deine Szenen benutzen: LTX-2.5 mit oder ohne DFR, MiniMax H3 in zwei Durchgängen in 1080p oder als Entwurf in einem
  Durchgang in 1344 × 768. Modelle ohne diese Wahl, etwa Wan oder Kandinsky, rechnen immer gleich.
- **„Entwurf“,** die dritte Stufe daneben, ist für lange Filme und langsamere Karten: Jeder Clip rechnet zuerst nur seine
  erste Stufe, weich, aber schon mit der echten Bewegung, Kamera und dem Ton (LTX-2.5 in rund einem Drittel der Zeit).
  Ansehen, Misslungenes neu erzeugen, in den Schnitt legen und den ganzen Film anschauen. Dann rechnet der grüne Knopf
  oben die Entwürfe fertig; eine einzelne Szene macht das mit „⇧ Final“. Seit 1.10.0 geht das ab der ersten Stufe des
  Entwurfs weiter: Es wird derselbe Clip, nur scharf, und Entwurf plus Final dauern kaum länger als der direkte Weg. Im
  Schnitt tritt jedes Final von selbst an die Stelle seines Entwurfs, dein Schnitt bleibt. Szenen mit Endbild, Schleife
  oder Layout haben keine eigene erste Stufe: Ihr Entwurf ist ein kleiner Clip, das Final wird ähnlich, nicht gleich.
- **Stil (seit 1.9.16):** wie der ganze Film gezeichnet ist, vom Realfilm über 3D-Trickfilm, Anime und Comic bis
  Stop-Motion. Karten, Startbilder und Clips bekommen ihn von selbst, siehe
  [Stile](#stile-ein-aussehen-für-figuren-und-film).
- **Aussehen (LoRAs), seit 1.9.15:** LoRAs, die dem ganzen Film einen Stil geben. Jede wirkt in jeder Bild- und
  Videoszene, deren Modell sie nimmt, und in den Startbildern; ihre Trigger-Wörter kommen von selbst vorn in den Prompt.
  Eine LoRA für LTX-2 prägt die Clips, eine für Qwen-Image die Bilder, ein Film braucht also oft von beiden eine. Eine
  Szene schaltet ein Aussehen unter „Optionen“ ab, und eine LoRA, die die Szene selbst hat, behält ihre eigene Stärke.
  Szenen mit Charakterkarten bekommen ihr Startbild von dem Modell, das die Karten hält (über ihre LoRA oder ihre
  Bilder, siehe [Figuren](#figuren)); ein Aussehen für ein anderes Modell wirkt dort nicht. Je Szene gehen höchstens 8
  LoRAs.
- **Charakterkarten:** Figuren, Fahrzeuge, Requisiten und Gruppen mit Bild, LoRA und Stimme, siehe unten.
- **Blocking:** die Szenen, die einer grauen Animation folgen, und der Weg zu [Blocking](BLOCKING.md) unter „Generieren“.
- **Ton im Export:** Musik unter den Sätzen, Musik vor den Geräuschen.

## Figuren

Eine Figur bündelt Aussehen und Stimme, etwa eine Person, die du als LoRA trainiert hast. Ein Klick ins Leere zeigt die
Projekteinstellungen; unter „Charakterkarten“ legt „+ Karte“ eine an, „+ Aus anderem Projekt …“ übernimmt eine fertige mit
Bildern, LoRAs und Stimme, „+ Figur aus LoRA …“ macht eine aus einer LoRA, ein Klick auf eine Karte öffnet sie:

- **Aus einer LoRA (seit 1.9.15):** LoRA wählen, die Figur ist da. Eine in NVAI-open trainierte bringt ihren Namen, ein
  Bild aus ihrem Datensatz als Hauptbild, eine Beschreibung und die passende Stärke mit (1, bei älteren mit alpha 1
  sind es 2,5). Bei jeder anderen die Beschreibung selbst schreiben und die Farben nennen: Was dort fehlt, rät die
  LoRA. Dieselbe Liste steht in jeder Szene unter „Charakterkarten“ und setzt die neue Figur gleich in diese Szene, und
  unter Generieren → Charakterblätter.
- **Aussehen:** eine oder mehrere LoRAs (eigene unter „Modelle“ → „Eigene Dateien einbinden“, siehe
  [LORAS.md](LORAS.md)). Jede Szene nimmt die, die zu ihrem Modell passen; eine Figur kann also eine LoRA für
  Standbilder (Qwen-Image) und eine für Clips (LTX-2) haben. Die Trigger-Wörter kommen von selbst vorn in den Prompt.
- **Stimme:** wie bei einer Sprecher-Szene: beschreiben, vom Take einer Sprecher-Szene übernehmen oder aus einer
  Aufnahme. Klingt ein Satz richtig, ihn als Vorlage wählen, dann behalten alle weiteren Sätze diese Stimme.

![Das Studio mit einer Figur: Somi mit einer beschriebenen Stimme; im Monitor die Nahaufnahme, in der er seinen Satz spricht](../images/studio-characters-de.jpg)

Danach die Figur in den Szenen zuordnen:

- **Bild- und Videoszenen:** ihre Karte unter „Charakterkarten“ anklicken. Eine Zeile auf der Karte sagt, was das
  Aussehen hält: ihre LoRA, ihre Bilder oder nur die Beschreibung. Im letzten Fall bietet eine Bildszene das Modell an,
  das die Figur kennt. Der Haken „LoRA: …“ schaltet die LoRA für diese Szene ab; das Startbild richtet sich dann nach
  den Bildern.
- **Sprecher-Szenen:** unter „Stimme“ „einer Figur …“ wählen; der Satz wird mit der Stimme der Figur gesprochen.
- **Videoszenen, die sprechen (LTX-2.5):** „Ton aus Sprecher-Szene“ nimmt deren Satz als Ton des Clips. Der Satz
  entsteht zuerst, das Video folgt ihm mit den Lippen und füllt die Szene (ist der Satz länger als die Szene, wird der
  Clip so lang wie er). Übernehmen legt den Satz nicht noch einmal auf die Spur „Stimme“.

  Für die genauesten Lippen und Zähne stellt „LongCat nehmen“ darunter die Szene auf
  [LongCat-Video-Avatar](MODELLE.md#longcat-video-avatar-16-jemand-spricht-deine-aufnahme) um; die Zeit auf deiner Karte steht daneben
  (6 s in rund 10,5 min auf einer RTX 5060 Ti). Text braucht die Szene dann keinen: Das Modell lässt die Person den Satz sprechen.

![Eine Videoszene, die spricht: die Figur im Bild und der Satz als Ton](../images/studio-character-scene-de.jpg)

Claude Code macht dasselbe per MCP (`character.add`, `params.characters`, `params.character`, `params.audio_from`).

<a name="charakterblaetter-seit-190"></a>

### Charakterblätter: Figuren, Fahrzeuge, Requisiten, Gruppen

Generieren → **Charakterblätter** (neben Video) erstellt und verwaltet die Besetzung eines Projekts. Jede Karte ist
eine der Figuren oben, LoRA und Stimme bleiben also, wo sie sind; dazu kommen eine Art (Figur, Fahrzeug, Requisit,
Gruppe), Angaben (bei Figuren Geschlecht und Alter, bei Fahrzeugen Typ, Baujahr, Farbe, Zustand …; sie stehen in jedem
Prompt), eine Beschreibung und Bilder. Alles wird im Projekt gespeichert, jedes Bild mit dem Prompt und den Einstellungen,
mit denen es entstand (ⓘ unter dem Bild); die Dateien liegen im Projektordner.

1. **Erst das Hauptbild:** mehrere Kandidaten aus der Beschreibung (und Vorlagen wie einem Foto der Person oder einer
   Requisiten-Karte); ein Klick wählt eins.
2. **Dann jede Ansicht einzeln** mit dem gewählten Hauptbild als Vorlage: bei Figuren Nahaufnahme, vorn, schräg (45°),
   Profil und Rücken; bei Fahrzeugen Seite, vorn, hinten und Innenraum; bei Requisiten Seite und Detail. Nie alle
   Ansichten in einem Bild: Dort waren die Köpfe 90 bis 140 px hoch und verloren die Pupillen. Kleine Gesichter in
   „Vorn“ und „Schräg (45°)“ rechnet NVAI-open danach von selbst mit der Nahaufnahme nach (☺ von Hand).
3. **Blatt zusammensetzen** legt die gewählten Bilder ohne KI nebeneinander, alle etwa gleich groß, als eine Vorlage für
   Videomodelle, die eine Figur aus einem Bild lernen (MiniMax H3, `<Picture 1>`).

**Variante …** an einer Karte macht aus ihr eine zweite: dieselbe Figur in anderer Kleidung, dasselbe Auto in anderer
Farbe oder jemand Passendes im gleichen Look
([so geht es](CHARAKTERKARTEN.md#eine-neue-karte-aus-einer-vorhandenen)).

Jedes Merkmal gehört in die Beschreibung (Lenkradseite, Gitter vor der Scheibe, Hutze …): Was dort fehlt, erfindet das
Modell in jeder Ansicht neu, bei Personen oft Hose und Schuhe (was bei den 19 Karten eines Musikvideos schiefging und hielt, dazu LoRAs als Alternative:
[CHARAKTERKARTEN.md](CHARAKTERKARTEN.md)). Unter „Prompt“ zeigt jede Ansicht ihren Prompt; ein eigener lässt sich merken. Per MCP:
`cast_generate`, `cast_sheet` und `character.image`.

**Startbilder mit den Karten:** Unter Generieren → **Bild** oben bei „Ablegen in“ das Projekt wählen; „Figuren aus dem
Projekt“ zeigt dann seine Karten. Die Figuren, Fahrzeuge und Requisiten anklicken, die ins Startbild sollen, und je
Karte die Ansichten, die mitgehen (eine Person bringt Nahaufnahme und Hauptbild mit, ein Fahrzeug sein Hauptbild; für
eine Seitenaufnahme die Seite dazunehmen). Sie stehen vorn unter den Referenzbildern und behalten ihre Nummern, ein Block
Sätze („The person from the first image: …“) kommt mit einem Klick in den Prompt, vorn der Stil des Projekts, und die
LoRAs der Karten gehen mit. Mit
gewähltem Projekt steht sein Videoformat unter den Größen (1920 × 1088 für 1080p, bei Modellen mit 2 MP wie FLUX 3),
der Prompt endet dann auf „The picture fills the whole frame from edge to edge.“ „Gesicht nachrechnen“ nimmt danach die
Nahaufnahme der Karte.

**Charakterkarten in der Szene (seit 1.9.1):** Eine Bild- oder Videoszene wählen; **Charakterkarten** steht unter dem
Prompt, direkt vor „Gesicht nachrechnen“. Die Karten anklicken, die in der Einstellung zu sehen sind (beim Zeigen auf ein Bild
erscheint es groß neben den Einstellungen). Je gewählter Karte zeigen kleine Bilder ihre Ansichten; die markierten gehen
bei „Startbild erzeugen“ als Referenzbilder mit (eine Person: Nahaufnahme und Hauptbild; für eine Seitenaufnahme die
Seite markieren). Die Beschreibungen der Karten kommen vor den Prompt, ihre LoRAs gehen mit. „Karte öffnen“ und
„Charakterblätter öffnen“ wechseln zu Generieren → Charakterblätter mit diesem Projekt. Nur wählen, wer zu sehen ist:
Jede weitere Person kostet Gesichtsgröße.

**Welches Modell das Startbild malt (seit 1.9.15):** das, das die meisten der gewählten Karten hält. Figuren aus einer
LoRA für Qwen-Image kommen von Qwen-Image-2512 mit der LoRA, Karten nur mit Bildern von FLUX 3 mit den Bildern als
Referenz. Sind beide Arten im Bild oder zwei Figuren aus zwei verschiedenen LoRAs, übernimmt FLUX 3 und zeichnet sie nach
ihren Bildern, deshalb auch jeder LoRA-Figur Bilder geben. Der Grund: Zwei LoRAs in einem Bild vermischten die Merkmale
beider Figuren in 2 von 2 Testbildern, FLUX 3 traf beide in 2 von 2, in 100 statt 465 s. Eine LoRA-Figur allein stimmte in
2 von 2. Fehlen Bilder, sagt die Szene, was zu tun ist.

**Gesichter im Startbild werden gemessen (seit 1.9.1):** NVAI misst in jedem neuen Bild die Gesichter (Augenabstand,
umgerechnet auf 1080 Zeilen). Unter 40 px zerfiel das Gesicht im Video, sobald sich der Kopf bewegte, ab etwa 70 px
hielt es auch beim Singen und Brüllen, und Nachrechnen unter 30 px machte das Gesicht schief. Die Szene meldet dann
„Gesicht zu klein“ (unter 40 px) oder „knapp“ (unter 70 px), und von den zwei Varianten bei „Startbild erzeugen“
nimmt das Studio die mit dem größeren Gesicht. Solche Einstellungen näher neu erzeugen (halbnah oder näher), statt sie
nachzurechnen; „☺ Gesicht nachrechnen“ lehnt so kleine Gesichter in Bildern ab.

### Stile: ein Aussehen für Figuren und Film

Ein Stil legt fest, wie der Film gezeichnet ist (seit 1.9.16): Realfilm, 3D-Trickfilm, 3D-Märchen, 3D-Komödie, gemalter
Trickfilm, Anime, Zeichentrick, Comic, Aquarell, Stop-Motion, halb echte CGI oder Tusche. Er wird einmal in den
Projekteinstellungen unter „Aussehen“ gewählt; der Assistent fragt am Anfang danach. Jede Charakterkarte, jedes Startbild
und jeder Clip bekommt ihn von selbst, in die Prompts gehört er also nicht. Eine Karte kann ihren eigenen Stil haben, und
eine Szene nimmt unter „Stil“ einen anderen oder keinen.

- **Eigene Worte** ergänzen eine Kachel („Pastel colors, soft morning light“) oder gelten allein („A pencil sketch on
  yellow paper.“).
- **Stil aus einem Bild …** fasst in Worte, wie ein Bild gezeichnet ist, und der Text lässt sich ändern (rund 10 s,
  braucht FLUX 3 Image Klein mit Prompt-Upsampler). Ein Bild mit einer anderen Person nicht als Vorlage für den Stil
  dazugeben: In 3 von 3 Tests kam dann diese Person heraus.

**Eine Person aus einem Foto als Trickfilmfigur:**

1. Im Projekt den Stil wählen, zum Beispiel „3D-Trickfilm“.
2. Generieren → Charakterblätter: eine neue Karte „Figur“ mit einem scharfen Foto, Gesicht von vorn und unverdeckt.
3. „Aus dem Foto beschreiben“ schreibt die Beschreibung mit der ganzen Kleidung. Was das Foto nicht zeigt, meist Hose und
   Schuhe, ergänzt es passend: Text lesen und korrigieren.
4. Das Hauptbild erzeugen und die beste Ähnlichkeit wählen, dann die Nahaufnahme und die übrigen Ansichten. Sie richten
   sich nach dem Hauptbild.
5. In den Szenen die Karten wählen, „Startbild erzeugen“, dann das Video.

Gemessen auf einer RTX 5060 Ti mit FLUX 3 Image Klein und Fotos von zwei erfundenen Kindern: rund 30 s je Bild, und beide
blieben in allen fünf Ansichten und zusammen in einer Szene erkennbar. Der ganze Weg von drei Fotos zum fertigen Film mit
Erzählstimme und Musik, Schritt für Schritt mit Bildern: [Von Fotos zum Trickfilm](TRICKFILM.md).

## Werkzeuge, Rechtsklick und Spuren

- **Auswahl (V):** Ziehen verschiebt und trimmt, ein Rahmen wählt mehrere; Umschalt- oder Strg-Klick nimmt einzelne
  dazu oder heraus.
- **Schneiden (C):** Ein Klick teilt den Clip, mit Umschalt auf allen Spuren.
- **Skalieren (Z):** Zoomen im Monitor, siehe unten.
- **Magnet (S):** Clips, Szenen und Marker docken an Kanten, Markern und dem Abspielkopf an. Ist er aus, dockt an, wer
  die Umschalttaste hält.

Der **Rechtsklick** geht überall: auf Clips (ausschneiden, kopieren, Übergang, Geschwindigkeit, stumm, löschen …),
Übergänge, freie Stellen, Spurnamen (Spur hinzufügen, ausblenden, stumm schalten, entfernen), Szenen, Marker,
Material und den Monitor. An einem Videoclip legt „Standbild hier ins Material“ das Bild unter der Maus als Bild ab, etwa als Start der
nächsten Szene.

![Rechtsklick auf einen Clip, das Untermenü Geschwindigkeit ist offen](../images/studio-menu-de.jpg)

Strg+C und Strg+V kopieren und fügen am Abspielkopf ein. Das Auge blendet eine Videospur aus, der Lautsprecher
schaltet eine Spur stumm; beides gilt für Vorschau und Export.

**Ton trennen und verknüpfen:** „Ton trennen“ an einem Videoclip legt seinen Ton als eigenen Clip auf die erste freie
Tonspur und schaltet das Video stumm; danach schneidest, verschiebst und mischst du den Ton für sich. Einen Videoclip
und ein paar Tonclips auswählen und „Verknüpfen“ (Strg+L): Sie werden eine Einheit, die sich gemeinsam auswählen,
verschieben, schneiden und löschen lässt, markiert mit 🔗. Alt-Klick nimmt einen Clip allein aus der Einheit,
„Verknüpfung aufheben“ trennt sie wieder.

**Monitor im Vollbild:** ⛶ unter dem Bild, die Taste F oder ein Doppelklick ins Bild zeigt die Vorschau über den ganzen
Schirm, für den Schnitt wie für angeklicktes Material, Video wie Bild. Unten liegt dann eine Leiste mit Abspielen und
Zeitbalken; beim Abspielen blendet sie mit dem Mauszeiger aus, bis sich die Maus bewegt. Esc oder F führt zurück. Der
Rechtsklick ins Bild, auch im Vollbild, bietet Abspielen, Vollbild, Springen (Anfang, voriger und nächster Schnitt,
Ende) und was den Clip im Bild betrifft: auswählen, am Abspielkopf schneiden, Standbild ins Material, Ton trennen,
Skalieren, Marker und Speicherort.

![Rechtsklick in die Vorschau, und die Vorschau im Vollbild mit demselben Menü, Abspielknopf und Zeitbalken](../images/studio-preview-de.jpg)

## Geschwindigkeit und Übergänge

**Geschwindigkeit** geht von 10 bis 1000 % (in den Eigenschaften des Clips oder per Rechtsklick), der Ton behält seine
Tonhöhe. Würde ein langsamerer Clip in den nächsten laufen, fragt das Studio: bis zum nächsten Clip, die späteren
Clips nach hinten schieben oder sie überdecken.

**Übergänge:** Überblendung, Abblende über Schwarz, Abblende über Weiß und Wischblende, klassisch gerechnet ohne KI;
Vorschau und Export sehen gleich aus. Anlegen per Rechtsklick auf den Clip, mit Strg+D oder mit einem
Übergang-Marker, die Länge an der Kante ziehen. Der vorige Clip läuft dafür über sein Ende hinaus weiter; reicht sein
Material nicht, steht sein letztes Bild. Lass jedem Clip deshalb rund eine halbe Sekunde Material über sein Ende.

**Doppelte Augen in der Überblendung:** Überblenden zwei Clips derselben Person und laufen die Köpfe dabei
auseinander, sieht man die Augen doppelt. Rechtsklick auf den einlaufenden Clip (oder den Übergang) → „Köpfe in der
Überblendung angleichen“: Das Studio misst die Augen in beiden Clips und zoomt den auslaufenden nur während der
Überblendung, mit dem Anker am Bildrand, so dass sein Kopf mitwandert (im Test im Mittel 18,8 → 7,3 px auseinander).
Strg+Z nimmt es zurück.

**Rückwärts und Spiegeln:** Rechtsklick auf einen Videoclip → „Rückwärts abspielen“ oder „Spiegeln“. Rückwärts spielt
Bild und Ton umgekehrt und behält denselben Ausschnitt, Spiegeln tauscht links und rechts. Rückwärts passt zu
Bewegungen, die umgedreht natürlich aussehen (eine Kamerafahrt, ein Schwenk, jemand dreht sich um). Bei Fahrzeugen in
Sand oder Staub, bei Rauch und Flammen laufen Staub, Spritzer und Feuer dann sichtbar rückwärts: Dort besser die Szene
mit neuem Startbild und Fahrtrichtung im Prompt neu rechnen. Gespiegelt stehen auch Schrift und Lenkrad auf der
anderen Seite, also Schilder und Fahrerseite prüfen. Beides rechnet
einmal eine neue Datei samt verlustfreier Kopie (einige Sekunden je Clip); der Export liest sie wie jeden Clip, und ein
neuer Take der Szene läuft genauso. Ein zweiter Klick schaltet es wieder ab.

<a name="skalieren-und-zoomen-mit-keyframes-seit-0516"></a>

## Skalieren und zoomen mit Keyframes

![Das Werkzeug Skalieren: Der Clip zoomt um den Fokuspunkt heran, Keyframes als Rauten auf dem Clip](../images/studio-scale-de.jpg)

Jeder Videoclip lässt sich um einen **Fokuspunkt** von 10 bis 800 % skalieren, so geht ein Zoom auf das Gesicht zu
statt in die Mitte. Unter 100 % wird der Clip zum Bild im Bild über der Spur darunter.

Mit dem **Werkzeug Skalieren (Z)** im Monitor nach oben oder unten ziehen; beim Loslassen entsteht am Abspielkopf ein
**Keyframe**. Ein Klick setzt den Fokuspunkt, das Mausrad skaliert fein. Zwischen zwei Keyframes ändert sich die
Skalierung gleichmäßig. Keyframes stehen als Rauten auf dem Clip und hängen am Material: Schneidest du den Clip oder
änderst das Tempo, bleibt der Zoom an derselben Stelle.

Der Regler rechts zeigt die Skalierung als Zahl, die du eintippen kannst; ↺ daneben geht zurück auf 100 %. Seit 1.9.15
arbeitet jeder Regler in NVAI-open so.

## Text: Titel, Einblendungen, Abspann

Text liegt auf eigenen **Textspuren** (T1, T2 …) ganz oben im Schnitt, über allen Videospuren. Eine kommt per
Rechtsklick auf einen Spurkopf dazu, „Textspur hinzufügen“; der erste Textblock legt sie auch selbst an.

- **Setzen:** **Werkzeug Text (T)** wählen und in den Monitor klicken. Dort entsteht am Abspielkopf ein Block von 3 s,
  und das Textfeld in den Eigenschaften ist bereit zum Tippen. Ein Doppelklick auf eine Textspur setzt dort ebenfalls
  einen.
- **Verschieben:** einen Block im Monitor ziehen. Er rastet an der Bildmitte ein (mit Umschalt frei), beim Ziehen zeigt
  sich der titelsichere Rahmen. In der Zeitleiste Blöcke zeitlich oder auf eine andere Textspur ziehen und an den
  Kanten trimmen.
- **Eigenschaften:** Text (Umschalt+Enter für eine neue Zeile), Vorlagen (Clean, Titel, Untertitel, Bauchbinde, Abspann,
  Schreibmaschine; Clean gibt das Aussehen eines neuen Textes zurück), eigene Vorlagen („＋ Vorlage“ speichert alle
  Einstellungen des Blocks samt Lage und Keys unter einem Namen deiner Wahl, für alle Projekte; Rechtsklick darauf:
  umbenennen, überschreiben, löschen), jede installierte Schrift mit fett, kursiv und Großbuchstaben, Größe als Anteil der Bildhöhe, Farbe,
  Ausrichtung, Zeilenabstand und Laufweite. Unter „Kontur, Schatten, Kasten“ stehen die Kontur, ein weicher Schatten
  und ein Kasten hinter dem Text.
- **Ein- und Ausblenden:** Blende, Hereingleiten von jeder Seite, Zoom, Aufploppen und für den Anfang Schreibmaschine
  (Buchstabe für Buchstabe), je mit eigener Dauer.
- **Keys:** Unter „Lage und Animation (Keys)“ Lage, Skalierung, Deckkraft und Drehung am Abspielkopf setzen. Ohne Keys
  gilt die Lage für den ganzen Block; sobald es Keys gibt, setzt Ziehen im Monitor einen Key am Abspielkopf, und
  zwischen den Keys gleitet der Wert gleichmäßig. Keys stehen als Rauten auf dem Block: Klick springt hin, Doppelklick
  löscht.

Der Export zeichnet den Text mit derselben Rechnung wie die Vorschau: Lage, Höhe und Animation stimmen genau, die Breite
auf 0,3 % (der Export rundet die Schriftgröße auf ganze Pixel). Blöcke einer ausgeblendeten Textspur fehlen in beiden.

## Marker

| Marker | Was er bewirkt |
|---|---|
| Platzieren | Beim Übernehmen kommt die gewählte Szene an diese Stelle, auf die gewählte Spur |
| Übergang | Der Clip, der hier beginnt, bekommt diesen Übergang |
| Anschluss | Die Videoszene an dieser Stelle setzt die Szene davor fort (siehe unten) |
| Ton ab hier | Beim Übernehmen beginnt die gewählte Ton-Szene an dieser Stelle |
| KI-Auftrag | Ein Auftrag für Claude: Es liest ihn per MCP, arbeitet ihn ab und hakt ihn ab |
| Notiz | Nur eine Notiz |

**Anschluss:** Mit LTX-2.5 übernimmt die Anschluss-Szene die letzte Sekunde (25 Bilder) der Szene davor und setzt
deren Bewegung fort. Übernehmen blendet über genau diese Bilder, so gehen die zwei Einstellungen ohne Sprung
ineinander über. Mit Endbild, Schleife, vorgegebenem Ton oder einem anderen Modell beginnt sie nur mit dem letzten
Bild. Gemessen an einem Segelboot: Nur mit dem letzten Bild fiel die Bewegung an der Naht auf weniger als die Hälfte,
mit der übernommenen Sekunde lief sie weiter.

![Änderung je Bild, wo zwei Clips aneinanderstoßen: Mit der Latent-Kette läuft die Bewegung weiter, nur mit dem letzten Bild fällt sie an der Naht auf weniger als die Hälfte](../images/latent-chain-de.png)

## Übernehmen ohne Überraschungen

Würde Übernehmen etwas überdecken oder ändern, zeigt „Übernehmen“ vorher eine Liste: neue Clips (mit Warnung, wenn
einer einen vorhandenen überdecken würde) und Clips, deren Szene einen neuen Take hat. Vorgewählt ist nur, was deinen
eigenen Schnitt in Ruhe lässt: Ein Clip, der noch so lang ist wie seine Szene, bekommt den neuen Take, ein gekürzter
oder geteilter nur, wenn du ihn ankreuzt. Ist der neue Take länger oder kürzer, nennt die Liste die neue Länge, und sie
warnt, wenn der nächste Clip sein Ende abschneiden würde.

![Vor dem erneuten Übernehmen: ein unveränderter Clip, der den neuen Take seiner Szene bekommt (mit Häkchen); der Satz klingt schon in seinem Video](../images/studio-conform-de.jpg)

## Projekte weitergeben

„+“ → „Projekt exportieren“ packt das Projekt mit allem Material in eine ZIP-Datei, auf Wunsch mit den verlustfreien
Kopien (in 1080p rund 32 MB je Sekunde). „Projekt importieren“ öffnet so ein Paket oder eine Projektdatei (.json), auch
auf einem anderen Rechner, NVAI-open für Mac eingeschlossen. Im Paket liegen alle Startbilder, die für eine Szene
entstanden sind, nicht nur das gewählte; dort lässt sich also noch ein anderes nehmen.

**Prüfen und reparieren:** Gleich nach dem Import und jederzeit unter „+“ → „Projekt prüfen …“ listet NVAI-open, was
auf diesem Rechner nicht rechnet oder ins Leere zeigt, je mit Vorschlag: Ein Modell der anderen Plattform (ein
Windows-Projekt mit MiniMax H3 auf dem Mac, LTX-Video 2B vom Mac unter Windows) wird das hier aktive, und die
Einstellungen, die dazu gehörten (Schritte, INT8, Format), fallen weg; was es nur unter Windows gibt (Endbild,
Schleife), fällt auf dem Mac weg; Verweise auf fehlendes Material, fehlende Takes und Clips ohne Material werden
aufgeräumt. „Reparieren“ wendet die angehakten in einem Schritt an, Strg+Z (⌘Z) nimmt alles zurück. Auf dem Mac lässt
sich das Modell einer Videoszene jetzt auch ändern, wenn nur ein Videomodell geladen ist.

## Fassung in anderem Format

![Unter dem Startbild einer 9:16-Fassung: das abgenommene Querformat-Bild mit dem grünen 9:16-Ausschnitt um das ganze Auto, der Regler und die Knöpfe „Hier neu schneiden“ und „Automatisch“](../images/reformat-de.jpg)

„+“ → „Fassung in anderem Format“ macht aus einem abgenommenen Projekt eine Fassung in 9:16 (Shorts, Reels, TikTok),
4:5, 1:1 oder 16:9 (seit 1.9.5). Das neue Projekt bekommt die Charakterkarten, die Szenen mit Zeiten, Prompts und
Einstellungen (samt „♪ Zum Song“), den Ton auf den Tonspuren, die Texte (Größe ans neue Bild angepasst) und die Marker.
Jede Videoszene bekommt als neues Startbild einen Ausschnitt ihres abgenommenen Bildes: das Startbild ihres gewählten
Takes, sonst ein Bild aus dem Take. Das Endbild einer Szene mit „Start und Ende“ wird an derselben Stelle geschnitten. SeedVR2 schärft und vergrößert den Ausschnitt im Hintergrund auf das neue Format.
Erfunden wird nichts: Neu erzeugte Startbilder im anderen Format erfanden die Fahrzeuge neu, und Erweitern einer
Nahaufnahme wiederholte das Motiv.

Die Lage jedes Ausschnitts wählt das Studio selbst (zuerst Gesichter, sonst die Stelle mit den meisten Details). Prüfe
jeden, bevor du erzeugst: Unter dem Startbild in den Eigenschaften siehst du das abgenommene Bild mit dem Rahmen; der
Regler und „Hier neu schneiden“ verschieben ihn, „Automatisch“ lässt das Studio neu wählen. Eine Warnung erscheint, wenn
am Rand des Ausschnitts viel Bild liegt oder kein Gesicht ganz drin ist, denn Angeschnittenes erfindet das Videomodell,
sobald es ins Bild kommt. Ist das Motiv breiter als das neue Format, so schneiden, dass es ganz bleibt, und dieses eine
Startbild nötigenfalls neu machen. Das neue Projekt rechnet nichts von selbst; erzeuge die Szenen, wenn die Ausschnitte
stimmen.

## Qualität

- **Höchste Qualität (DFR):** Ist das Detail-IC-LoRA installiert, behalten LTX-2.5-Szenen ihre Details über den ganzen
  Clip, dafür in rund 33 % mehr Zeit (5 s in 1080p: rund 107 statt 81 s). Die Projekteinstellung „Qualität der
  Videoszenen“ stellt auf „Schneller“ oder „Entwurf“.
- **Verlustfreie Kopie:** Jedes KI-Video wird zusätzlich ohne Kompression gespeichert, und das Studio schneidet und
  exportiert daraus. Ein YouTube-Export daraus kam auf 42,3 statt 37,7 dB PSNR. Das kostet rund 32 MB je Sekunde bei
  1080p; „Verlustfreie Kopie für den Schnitt“ unter „Generieren → Video“ schaltet sie ab.
- **Gleiche Farben:** Ein fertiger Clip und der exportierte Film zeigen die Farben des Bildes, aus dem sie entstanden
  sind. Clips aus NVAI-open 1.9.15 und älter tragen keine Farbkennung und sehen in der Vorschau etwas anders aus; ein
  Export daraus stimmt.
- **Kein unnötiges Skalieren:** Clips, deren Seitenverhältnis höchstens 5 % vom Projekt abweicht, füllen den Rahmen
  (LTX-2.5 rechnet 1080p als 1920 × 1088, der Export schneidet die 8 Zeilen zu viel ab), andere bekommen schwarze
  Ränder.
- **Prüfschritt (seit 1.9.0):** Jeder neue Video-Take wird gleich nach dem Erzeugen gemessen, eine Marke am Take sagt,
  was gefunden wurde: ein Bild, das fast stillsteht (bewegt sich ein kleines Motiv vor ruhigem Grund, zählt das als
  Bewegung), starre Bildwechsel, ein stehender Hintergrund, kleine Gesichter
  und seit 1.9.1 ein Anfang, der steht. LTX-2.5 stand nach dem Startbild 0,6–1,2 s, bevor sich etwas bewegte (gemessen
  an 21 Clips). Seit 1.9.2 erzeugt das Studio Szenen mit Startbild rund 1,4 s länger und steigt im Schnitt danach ein
  (Projekteinstellung „Vorlauf nach dem Startbild“, „Aus“ schaltet ihn ab; ein vorgegebener Ton bekommt Stille
  davor); der Prüfschritt zählt ab dort. Die Handlung als schon laufend beschreiben („is singing“, nicht
  „starts to“).

## Tastatur

| Taste | |
|---|---|
| Leertaste | Abspielen und anhalten, auch angeklicktes Material |
| V / C / Z / T | Werkzeug Auswahl / Schneiden / Skalieren / Text |
| S | Magnet an und aus |
| Umschalt (⇧) beim Ziehen | Andocken, auch ohne Magnet |
| Strg+K | Am Abspielkopf schneiden (sind Clips gewählt, nur auf ihren Spuren) |
| Strg+L | Gewählte Clips verknüpfen oder die Verknüpfung aufheben |
| Alt-Klick | Einen Clip einer verknüpften Einheit allein |
| Strg+C / Strg+X / Strg+V | Kopieren / Ausschneiden / am Abspielkopf einfügen |
| Strg+D | Überblendung an die gewählten Clips oder an den Schnitt beim Abspielkopf |
| Strg+A | Alle Clips wählen |
| M | Notiz-Marker am Abspielkopf |
| Entf / Umschalt+Entf | Auswahl löschen / Clips löschen und Lücke schließen |
| Strg+Z / Strg+Y | Rückgängig / Wiederholen |
| ← → | Ein Bild; mit Umschalt eine Sekunde (im Schnitt wie im angeklickten Material) |
| Pos1 / Ende | An den Anfang / ans Ende |
| ↑ ↓ | Zum vorigen / nächsten Schnitt |
| F | Monitor im Vollbild und zurück (auch Doppelklick ins Bild) |
| + / −, Strg+Mausrad | Zeitleiste zoomen |
| Esc | Ziehen abbrechen, zurück zur Auswahl, Auswahl aufheben, vom Quellmonitor zurück zum Schnitt |

„Vollbild“ oben rechts blendet alles außer dem Studio aus, F zeigt nur den Monitor.

## Export

| Format | |
|---|---|
| YouTube 1080p (H.264) | 1920 × 1080, 24 Mbit/s |
| YouTube 4K (H.265) | 3840 × 2160, 40 Mbit/s |
| Hochformat 1080 × 1920 (Shorts, Reels, TikTok) | H.264, 10 Mbit/s |
| Feed 1080 × 1350 (4:5, Instagram, Facebook) | H.264, 10 Mbit/s (seit 1.9.1) |
| Quadratisch 1080 × 1080 (1:1) | H.264, 10 Mbit/s (seit 1.9.1) |
| AV1 1080p (klein) | 6 Mbit/s |
| Projektformat (H.264) | in der Größe des Projekts |
| Master verlustfrei (MKV, FFV1) | pixelgenau, zum Archivieren und Weiterverarbeiten |
| ProRes 4444 (MOV) | für andere Schnittprogramme |

Der Export nimmt den Video-Encoder deiner Karte (NVENC, AMF oder Quick Sync, sonst Software; seit 1.7.0 sagt die
Zeile nach dem Export, welcher lief), mischt den Ton auf −14 LUFS, die Lautheit, mit der YouTube abspielt, und läuft in
einer eigenen Warteschlange, du kannst also weiter erzeugen. Solange er läuft, zeigt ein Balken neben „Exportieren“
Prozent, Restzeit und das Bild, bei dem er ist (seit 1.11.0); „Abbrechen“ hält ihn an. Mehr als 24 Mbit/s bringt bei 1080p
kaum etwas: 12, 24 und 40 Mbit/s kamen auf 42,3, 42,8 und 43,0 dB.

**Ein Querformat-Film im Hoch- oder Feedformat (seit 1.9.1):** das ganze Bild vor einer unscharfen, abgedunkelten
Vergrößerung seiner selbst statt schwarzer Balken. Über REST und MCP wählt `fit` außerdem `fill` (füllt von der Mitte
aus, schneidet links und rechts viel ab) oder `fit` (schwarze Balken wie bisher). Textblöcke der Textspuren bleiben
beim Film: so groß und an derselben Stelle wie in seinem Bild, bei `fill` im sichtbaren Ausschnitt in derselben Größe,
damit Titel nicht abgeschnitten werden.

**Für soziale Netzwerke (seit 1.9.1, [Tutorial mit Video](tutorials/teilen.md)):** „Social …“ neben Exportieren öffnet Fassungen für TikTok, Instagram Reels,
Instagram Feed, Facebook Reels und Facebook Feed. Formate, die Plattformen teilen, entstehen nur einmal (TikTok, Reels:
1080 × 1920; beide Feeds: 1080 × 1350). Du wählst, wie der Querformat-Film ins Hochformat kommt, und die Sprache des
Begleittexts; „Vorschlagen“ lässt das lokale Sprachmodell aus Titel und Geschichte einen Aufhänger, ein, zwei Sätze und 4
bis 6 Hashtags schreiben (beim ersten Mal rund 20 s, danach wenige Sekunden), die du ändern kannst. „Paket erstellen“ exportiert die Fassungen und legt den Text
als „Social <Datum>.txt“ in den Projektordner. Jedes Paket zeigt Fortschritt, Videos, Text und „Freigeben“. Gepostet
wird nichts: Die Plattformen nehmen Videos nur über eigene, geprüfte Entwickler-Apps an, das Paket lädst du selbst
hoch; ist der Schnitt länger, als eine Plattform erlaubt, steht das dabei. „Facebook Video 16:9“ ergänzt eine
Querformat-Fassung (1920 × 1080). Texte bleiben in jeder Fassung im sicheren Bereich: im Hochformat frei von den Knöpfen
rechts und Konto und Begleittext unten, in den übrigen Formaten mit schmalem Rand. „Untertitel aus den gesprochenen
Sätzen einblenden“ (vorgewählt, sobald jemand spricht) legt vorher jeden gesprochenen Satz auf eine eigene Textspur, wo
du ihn ändern kannst.

**Untertitel aus den gesprochenen Sätzen (seit 1.9.1):** Viele schauen ohne Ton. Jeder Satz einer Sprecher-Szene und
jeder Satz, den ein Video spricht (der zitierte Text im Prompt, `says "…"`), wird ein Untertitel-Block mit der Vorlage
„subtitle“, umbrochen nach der Bildbreite; ein langer Satz läuft in mehreren Einblendungen nacheinander, je höchstens
zwei Zeilen. Ein neuer Lauf ersetzt die so angelegten Untertitel, eigene Textblöcke bleiben. Im Social-Dialog oder für
Agenten `text.subtitles` (wahlweise `size`, `y`). Die SRT-Datei neben jedem Export bleibt wie bisher.

**Untertitel aus der Originalaufnahme (seit 1.9.3):** für Dialog oder Sprechertext, den du selbst aufgenommen hast, in
jeder Sprache, die Whisper kennt (Türkisch, Deutsch, Englisch, Arabisch …). Den Clip mit der Aufnahme wählen (ein
Ton-Clip oder ein Video mit Ton), in seinen Eigenschaften „Untertitel aus dem Ton“ öffnen, die Sprache oder
„Automatisch erkennen“ wählen und „Untertitel erkennen“ klicken. Whisper large-v3 aus dem Bereich „Audio“ hört ihn ab
(rund 30 s für einen kurzen Clip, das Modell lädt einmal); jeder Satz kommt mit seiner Zeit auf die Untertitel-Spur, wird
im Export eingebrannt und steht im SRT. Der Ton bleibt genau so, wie er aufgenommen ist. Whisper verhört sich manchmal
bei Namen und seltenen Wörtern: Text auf der Textspur prüfen und dort korrigieren; Korrekturen bleiben, wenn die
Untertitel nach dem Verschieben von Clips neu angelegt werden, und das SRT übernimmt den Text so, wie er im Bild steht.
Braucht die Audio-Umgebung und „Whisper large-v3“ aus dem Bereich „Audio“. Für Agenten `studio_transcribe`.

**Von der Idee zum Social-Video:** der Assistent mit einem Weg mit Sprecher oder aus einem Szenario in „Hochkant 9:16
(Shorts, TikTok, Reels)“, erzeugen, „Übernehmen“, dann „Social …“ mit Untertiteln: Fassungen je Plattform,
Begleittext, deine Freigabe.

**Musik unter Sprache leiser (Ducking, seit 1.7.0):** eine Projekteinstellung rechts (Projektbereich, unter den
Videoszenen). Im Export und in der Vorschau wird die Musik, also jeder Tonclip auf einer Tonspur ohne Bahn, unter jedem Satz der Spur
„Stimme“ um 10 dB leiser: eine Viertelsekunde vor dem Satz, danach über rund eine halbe Sekunde wieder lauter. Stimme,
Geräusche und der Ton der Videos bleiben, wie sie sind. Gemessen in einem Export mit Testtönen: die Musik unter einem
Satz genau 10 dB leiser, davor unverändert. In neuen Projekten seit 1.9.16 an, ältere behalten ihre Einstellung.
Agenten: `project.update` mit `ducking: true` oder `false`.

**Effekte unter der Musik halten (seit 1.9.2, für Musikvideos):** die Projekteinstellung darunter. Im Export und in
der Vorschau bleiben der Ton der Videos und die Geräusche überall, wo Musik läuft, mindestens 6 dB unter der Musik
(Kurzzeitpegel über 0,4 s); abgesenkt wird nur Lauteres, mit 0,15 s Vorschau, damit ein Knall nicht erst
durchschlägt, und weicher Rückkehr. Ohne Musik ändert sich nichts. Gemessen mit Testtönen: Knalle 14 dB über der
Musik lagen danach genau 6 dB darunter, auch in ihren ersten 50 ms; derselbe Knall ohne Musik unverändert.
Agenten: `project.update` mit `music_first: true`.

Wird im Schnitt gesprochen (Clips der Stimme oder Videos, die einen Satz sprechen), schreibt der Export die Sätze auch
als Untertitel: eine SRT-Datei mit gleichem Namen neben dem Film, verlinkt nach dem Export („Untertitel (SRT)“). YouTube
und die meisten Player nehmen sie, wie sie ist.

## Unterbrochene Aufträge

Lange Videos sichern jede fertige Stufe: LTX-2.5 nach dem ersten und zweiten Durchgang (DFR nach jedem seiner
Durchgänge), Wan 2.2 A14B nach jedem Experten, MiniMax H3 mit „Bestes Bild“ nach dem ersten seiner zwei Durchgänge. Stürzt der Rechner ab, fällt der Strom aus oder wird NVAI-open mitten im
Auftrag beendet, zeigt die Auftragsleiste ihn beim nächsten Start als unterbrochen, mit „↻ Fortsetzen“: Er rechnet nach
der letzten gesicherten Stufe weiter, mit denselben Einstellungen und demselben Seed, das Ergebnis ist also dasselbe wie
ohne Unterbrechung. Nichts setzt von selbst fort (ein Auftrag, der den Rechner abstürzen ließ, täte es wieder).
Aufträge ohne gesicherte Stufe und jeder andere abgebrochene oder fehlgeschlagene Auftrag bieten „↻ Neu starten“ mit
gleichem Prompt, Seed und gleichen Einstellungen an; der Verlauf hat denselben Knopf. Im Studio setzt „Erzeugen“ einen
unterbrochenen Clip fort, statt ihn neu zu beginnen, wenn sich die Szene nicht geändert hat. „✕“ verwirft die
gesicherten Stufen.

Solange ein Auftrag rechnet, geht der Rechner nicht in den Ruhezustand. Verliert die Seite den Server (Neustart,
Update), steht oben ein Hinweis, und was du währenddessen im Studio geändert hast, wird gespeichert, sobald er wieder
da ist.

## Mit Claude Code

Der MCP-Server hat 13 Studio-Werkzeuge: `studio_projects`, `studio_create`, `studio_get`, `studio_command`,
`studio_start_image`, `studio_estimate`, `studio_generate` und `studio_export`, für besondere Aufgaben dazu
`studio_plan_scenario`, `studio_song`, `studio_transcribe`, `studio_reformat` und `studio_social_package`. Bitte Claude um eine Geschichte, und es schreibt die Szenen, erzeugt sie,
übernimmt, schneidet und exportiert, während das Studio jede Änderung live zeigt. Ein „KI-Auftrag“-Marker hinterlässt
Claude eine Notiz direkt in der Zeitleiste. Seit 1.5.0 bekommt auch ein Agent auf einem anderen Rechner per MCP, was er
braucht: `guide` liest die Anleitung der App, `view_asset` zeigt ihm seine eigenen Bilder und Videobilder,
`studio_estimate` die Zeit vor dem Erzeugen. Ein eigener Claude-Agent, der nur diese Verbindung hatte, machte aus einer
Idee in drei Sätzen den Film unten: Startbilder mit FLUX 3 (das beste von vier selbst gewählt), den Wärter per
Referenzbild gleich gehalten, seinen Satz mit passenden Lippen, eine misslungene Szene neu gerechnet, alles in den
Schnitt übernommen, in 53 Minuten. Einzelheiten (englisch):
[AGENTS_MCP.md](../AGENTS_MCP.md#from-an-idea-to-a-project)

**Auswählen, was der Agent gemacht hat (seit 1.9.11):** Hat Claude Kandidaten erzeugt (Startbilder, Takes, Stimmen),
wählt es nicht selbst. NVAI-open öffnet ein Fenster mit allen Gruppen nebeneinander: Klick auf ein Bild wählt es, mit der
Maus darüber zeigt eine Lupe die volle Auflösung, „Groß“ die volle Größe, dazu eine Anmerkung je Gruppe oder „Keins
passt, neu machen“. „Auswahl abschicken“ trägt die Wahl ein (Startbilder gleich in die Szenen), und Claude macht weiter;
„Später“ lässt die Runde hinter „Auswahl offen“ in der Kopfzeile stehen.

![Drei Szenen des Leuchtturm-Films, den ein eigener Agent per MCP gemacht hat, je zwei Bilder](../images/agent-film.jpg)

## Zeiten

Gemessen auf einer RTX 5060 Ti 16 GB:

| | |
|---|---|
| LTX-2.5-Clip, 5 s in 1920 × 1088, Standard / höchste Qualität (DFR, mit Spark) | 81 s / 107 s |
| Standbild mit Krea 2 / 20 s Musik mit Stable Audio 3 | 25 s / rund 7 s |
| Export von 5 s in 1080p für YouTube | 4 s |

Zehn Minuten nur aus erzeugten Clips sind 120 Clips à 5 s: in 1080p rund 2,5 Stunden, mit DFR rund 3,5 Stunden. Standbilder
mit Musik und Sprecher sind viel günstiger.

<a name="auf-dem-mac-nvai-open-für-mac-049"></a>

## Auf dem Mac

NVAI-open für Mac hat das Studio ebenfalls, nativ auf Apple Silicon, mit denselben Werkzeugen, Tasten und Menüs, dem
Fortschritt und Abbrechen neben „Übernehmen“ und demselben Projektformat.

![Das Studio in NVAI-open für Mac](../images/studio-mac-de.jpg)

Genauso wie unter Windows: Charakterkarten mit Ansichten und Varianten, zwölf Stile mit Bildern, der Look des
Projekts, der Assistent mit „✨ Szenen vorschlagen“, die Prüfung neuer Takes, derselbe Ort wie in einer früheren Szene,
Textblöcke mit Vorlagen und Animation, Untertitel aus den gesprochenen Sätzen samt SRT-Datei neben dem Film, eigene Stimmen
(„Meine Stimmen“), einen Clip rückwärts abspielen und spiegeln, Musik, die unter der Sprache leiser wird, Fassungen
übereinandergelegt, Takes im Vollbild, Regler mit einer Zahl zum Eintippen und der Export-Balken mit der Restzeit. Seit Mac 1.12.4
auch eine Fassung in anderem Format mit ihren Ausschnitten, Hochkant-Exporte mit weichem Hintergrund und „Social …“ mit
Untertiteln und einem Text für deinen Beitrag.

Was der Mac anders macht:

- **Modelle:** Auf dem Mac selbst rechnet das Videomodell, das zu seinem Speicher passt: LTX-Video 2B, ab 16 GB LTX-Video 13B,
  ab 32 GB LTX-2.3 und ab 64 GB LTX-2.5 mit Ton. Mit 8 GB bleibt ein Clip bei höchstens 768 × 512 × 97 Bildern, etwa 4 s in
  768 × 512. Standbilder kommen von FLUX.2 Klein oder Z-Image Turbo, Musik und Klang von Stable Audio 3, Stimmen von Qwen3-TTS.
- **Mit einem [gemieteten Server](REMOTE_GPU.md#auf-dem-mac)** rechnen die Szenen mit FLUX 3, LTX-2.5 mit Ton und LongCat, und
  alles, was sie braucht, geht wie unter Windows: Endbild, Schleife, die letzte Sekunde übernehmen, Entwurf und Final, ein Bild
  erweitern, es nach einer Skizze, einer Haltung oder einem Foto aufbauen, eine Person, die eine Aufnahme spricht, etwas im fertigen Video
  tauschen, Produktdruck wiederherstellen, einen Mund nach seinem Ton neu zeichnen. Jede Szene kann weiter ein Modell deines Macs nehmen.
- **Ohne Server** beginnt ein Anschluss mit dem letzten Bild, und „Ton aus Sprecher-Szene“ wirkt nicht: Übernehmen legt den
  Satz auf die Spur „Stimme“.
- **Assistent:** sieben Wege; „Musikvideo“ und „Produkt mit echtem Druck“ sind noch nicht dabei.
- **Eigene Stimme:** „Akzent behalten“ geht wie unter Windows; „Akzent entfernen“ nimmt das kleinere Qwen3-TTS ohne den
  Wortlaut der Aufnahme, denn Chatterbox läuft nur unter Windows.
- **„Gesicht nachrechnen“ aus dem Foto** läuft auf dem Mac selbst, mit FLUX.2 Klein. Auf einem Mac mini M1 mit 8 GB dauerte ein Clip
  von 5 Sekunden in 1080p knapp 14 Minuten, weil die Kamera näher kam und das Gesicht an vier Stellen gezeichnet wurde.
- **Den Text für deinen Beitrag** schreibt Qwen3.5 4B (3,1 GB, dasselbe Modell, das sich auch alte Fotos ansieht) oder ein gemieteter
  Server. Mit FLUX.2 Klein allein gibt es ihn nur auf Englisch.
- **Auf dem Mac noch nicht dabei:** ein Film zum eigenen Song, Greenscreen, Untertitel aus einer Aufnahme, Köpfe in der
  Überblendung angleichen. Ein Projekt, das davon etwas nutzt, öffnet der
  Mac trotzdem, und nichts darin geht verloren.
- **Export** mit dem Encoder des Macs: YouTube 1080p und 4K, Shorts, Projektformat und ProRes 4444. Clips vom Server bringen eine
  verlustfreie Kopie (ProRes) mit, und der Export nimmt sie. AV1 und den MKV-Master gibt es nicht.
- **REST:** dieselben `/api/studio/*` wie unter Windows, unter `http://127.0.0.1:8100`.
- **Tasten** (seit Mac 1.4.0): ⌘ statt Strg (⌘L verknüpft Clips), ⌥-Klick statt Alt-Klick. Die Vorschau im Vollbild
  (F) öffnet ein eigenes Fenster.

Gemessen auf einem Mac mini M1 mit 8 GB: Drei Testszenen (ein 2-Sekunden-Video, ein Standbild, 6 s Musik) brauchten
320 s, der Export von 9 Sekunden in 1080p 2 s. Der Lauf des Assistenten aus dieser Anleitung (Somi, drei Szenen zu
4 s, ein Satz und Musik) brauchte auf demselben Mac 38 Minuten: vier Entwürfe 14 min, sechs Startbilder 15 min, drei
Clips 8,5 min.

![Der Assistent auf dem Mac: die Zeiten für diesen Mac aus dem Hardware-Katalog](../images/studio-mac-wizard-de.jpg)

## Was noch fehlt

Schwenks, Wellenformen, Export als Einzelbilder oder WAV und der Austausch mit anderen Schnittprogrammen.

## Making of

Ein Musikvideo zu deinem eigenen Song, mit Lippensynchron, der Begleitung für Bandszenen und allen Einstellungen, die
gehalten haben: [MUSIKVIDEO.md](MUSIKVIDEO.md).
Wie das Video des Studios entstand, von der Anfrage in Claude Code bis zum Export: [MAKING_OF.md](MAKING_OF.md).
Ein Kurzfilm mit einer gezeichneten Figur, von der Handskizze bis zum Export, Schritt für Schritt:
[KURZFILM.md](KURZFILM.md).
