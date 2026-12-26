# Charakterkarten: dieselben Figuren und Fahrzeuge in jeder Einstellung

*English: [../CHARACTER_CARDS.md](../CHARACTER_CARDS.md)*

Videomodelle zeichnen jeden Clip neu. Ohne feste Vorlage bekommt der Sänger in der nächsten Einstellung eine andere
Nase, das Auto verliert ein Rad, die Gitarre wechselt ihr Klebeband. Eine **Charakterkarte** ist diese Vorlage: ein
Hauptbild und jede Ansicht einzeln daraus gemalt, gespeichert im Studio-Projekt, und jedes Startbild entsteht aus den
Karten dessen, was im Bild ist. Eine **LoRA** ist die Alternative, wenn eine Figur über viele Projekte wiederkommen soll
(weiter unten).

**Lieber erst ansehen?** Das [Tutorial](tutorials/charakterkarten.md) macht in anderthalb Minuten eine Karte von Anfang bis Ende (Video auf Englisch).

Deine Figuren sind echte Menschen, und der Film soll gezeichnet sein? Dafür gibt es eine eigene Anleitung mit Bildern:
[Von Fotos zum Trickfilm](TRICKFILM.md).

Das Beispiel auf dieser Seite ist das Musikvideo **„Hanging Eleven“**: 59 Sekunden, 43 Einstellungen, im Studio auf
einer RTX 5060 Ti gemacht, mit **19 Karten** (6 Personen, 4 Requisiten, 9 Fahrzeuge) und ohne LoRA.
[Auf YouTube ansehen](https://www.youtube.com/watch?v=El3eQ-veftU); wie das ganze Video entsteht:
[Making-of: ein Musikvideo zu deinem Song](MUSIKVIDEO.md).

![Die Charakterkarte des Sängers aus dem Musikvideo: Nahaufnahme, Vorderansicht, Schrägansicht, Profil und Rückansicht nebeneinander, alle gleich groß](../images/character-card-singer-de.jpg)

## So entsteht eine Karte

Generieren → **Charakterblätter** (neben Video) verwaltet die Besetzung eines Projekts und öffnet sich mit dem Projekt,
das im Studio offen ist. Eine Karte hat eine Art (Figur, Fahrzeug, Requisit, Gruppe), ein paar Angaben, eine Beschreibung
und Bilder; jedes Bild behält den Prompt und die Einstellungen, mit denen es entstand. Eine Karte ist zugleich eine der
[Figuren](STUDIO.md#figuren) des Studios, LoRA und Stimme können also an ihr hängen.

1. **Name, Art und Angaben.** Die Angaben stehen in jedem Prompt, so bleibt nichts Wichtiges dem Zufall überlassen:

   | Art | Wonach sie fragt |
   |---|---|
   | Figur | Mensch, Tier oder Fantasiewesen; Geschlecht; Alter in Jahren (oder jung, erwachsen, alt) |
   | Fahrzeug | Typ, Baujahr, Farbe, Zustand, Seite des Lenkrads |
   | Requisit | was es ist, Größe, Material, Farbe, Zustand |
   | Gruppe | Anzahl, wer (Männer, Frauen, gemischt, Kinder), Alter, Rolle |

   Am wichtigsten sind Geschlecht und Alter. Ohne sie wird aus einem Vater im Trickstil leicht ein Junge.
2. **Ein Foto, wenn es eins gibt** ([so gelingen gute](CHARAKTERKARTE_FOTOS.md)), dazu „Aus dem Foto beschreiben“: Das
   Modell schreibt Gesicht, Haare und die ganze Kleidung auf (rund 10 s). Ohne Foto selbst beschreiben, jedes Merkmal einmal.
3. **Stil:** Eine Karte folgt dem Stil des Projekts (Studio → Projekt → Aussehen) oder bekommt einen eigenen.
4. **Zuerst das Hauptbild, groß:** mehrere Kandidaten (eine Person ab den Oberschenkeln mit großem Gesicht, ein Fahrzeug
   schräg von vorn). Eins wählen.
5. **Dann jede Ansicht einzeln,** mit dem gewählten Bild als Vorlage: bei Personen Nahaufnahme, Vorn, Schräg (45°),
   Profil und Rücken; bei Fahrzeugen Seite, Front, Heck und Innenraum; bei Requisiten Seite und Detail; bei Gruppen die
   Gesichter von nahem. Kleine Gesichter in „Vorn“ und „Schräg (45°)“ werden aus der Nahaufnahme von selbst nachgerechnet
   (☺ macht es von Hand).
6. **Blatt zusammensetzen** legt die gewählten Bilder ohne KI nebeneinander, für Modelle, die eine Person aus einem
   einzigen Bild lernen (MiniMax H3, `<Picture 1>`). Alle Ansichten sind darauf etwa gleich groß, zusammen bis
   2560 × 2880, damit Muster, Knöpfe und Schuhe neben dem Gesicht erkennbar bleiben.

Jede Ansicht zeigt den Prompt, aus dem sie entsteht; er lässt sich ändern, „Zurück zur Vorlage“ nimmt das zurück.

## Eine neue Karte aus einer vorhandenen

**Variante …** an einer Karte (unter Charakterblätter und in den Projekteinstellungen des Studios) macht aus ihr eine
zweite; die erste bleibt, wie sie ist:

- **Gleiche Figur, andere Kleidung:** Gesicht, Haare und Körper bleiben. Schreiben, was die Figur jetzt trägt, oder eine
  andere Karte wählen, deren Kleidung sie bekommt, auch aus einem anderen Projekt. Bleibt beides leer, schlägt das Modell
  etwas vor. Nennt der Text nur einen Schal, einen Hut oder Stiefel, kommt nur dieses Stück dazu oder wird ersetzt. Stimme
  und LoRAs kommen mit. Mit der Kleidung einer anderen Karte kommen auch deren Haltung und Hände: Eine Frau im Mantel eines
  alten Mannes bekam auch seine Hände, egal was im Prompt stand. Vor der Wahl die Hände ansehen.
- **Gleiches Fahrzeug oder Stück, verändert:** Form und Teile bleiben; Farbe, Material, Zustand oder Anbauten sind neu,
  etwa dasselbe Auto Jahre später, verrostet und mit Dachgepäckträger.
- **Passende neue Figur, passendes Fahrzeug oder Stück:** jemand oder etwas anderes im gleichen Look, mit eigenem Gesicht
  oder eigener Form: das zweite Mitglied der Mannschaft, noch ein Auto aus demselben Konvoi. Bei einer neuen Person baut
  FLUX 3 den Prompt selbst aus (rund 15 s mehr); ohne das trug sie genau denselben Mantel und Pullover wie die erste.

Die Vorschläge fürs Hauptbild rechnen gleich los; eins wählen, dann die Ansichten erzeugen wie bei jeder Karte. Sie
entstehen nach den Bildern der Karten, deshalb braucht die Ausgangskarte ein Hauptbild, und ein Modell mit Referenzbildern
muss installiert sein (am besten FLUX 3 Image Klein). In der Beschreibung der neuen Karte steht nur, was für sie gilt:
Stünde die alte Jacke noch darin, zöge jede Ansicht und jedes Startbild sie wieder an. Karten von Kindern bekommen immer
vollständige, altersgerechte Kleidung.

## Was bei „Hanging Eleven“ zuerst schiefging und was gehalten hat

- **Nie alle Ansichten in einem Bild.** Die erste Runde malte die fünf Ansichten jeder Karte in ein Bild von
  1920 × 1280. Die Köpfe wurden 90 bis 140 px groß, die Gesichter zerfielen, auch nachgerechnet; schlimmer noch, die
  Ansichten kannten einander nicht: Ein Reifen verschwand, die Stoßstange wechselte von Ansicht zu Ansicht. Die ganze
  Runde wurde verworfen. Ab Runde zwei war jede Ansicht ein eigenes Bild mit dem gewählten Hauptbild als Vorlage, und
  Gesichter, Kleidung und Bauteile hielten.
- **Ganzkörperansichten brauchen nachgerechnete Gesichter.** Bei 1152 × 1728 waren die Köpfe rund 180 px groß, und die
  Augen waren trotzdem in jedem Ganzkörperbild defekt. Aus dem Porträt nachgerechnet (rund 48 s je Bild) waren sie klar
  und gleich groß. Für den Ganzkörper aus einem Porträt die Proportionen mitgeben, sonst sitzen die Köpfe zu tief und
  werden zu groß: „Natural adult proportions: his head is about one eighth of his body height and sits on a clearly
  visible neck between the chin and the collar.“
- **Requisiten bekommen eigene Karten.** Die beiden Gitarren (mit festgelegtem Muster aus Gaffa-Band) und ein Tank
  wurden Karten und zweite Vorlage jeder Ansicht. Ohne sie wechselten Gitarrenrohr, Jackenknöpfe und Feldflasche in
  jeder Ansicht; mit ihnen behielten die Gitarren Form und Muster.
- **Was eine Ansicht verdeckt, wird nur beschrieben, nicht als Vorlage gegeben.** Mit der Tank-Karte als Vorlage setzte
  die Vorderansicht den Tank in zwei von zwei Bildern vorn auf den Bauch des Drummers. Beschrieben („the tank is
  strapped flat to the middle of his back, so it stays behind his body in this front view“) und die Karte erst für
  Profil und Rücken, blieb er auf dem Rücken.
- **Jedes Merkmal einmal in die Beschreibung,** beim Fahrzeug die Seite des Lenkrads, ein Gitterschutz, eine Hutze,
  „exactly four identical tires, all four on the ground“, bei einer Person die ganze Kleidung bis zu Hose und Schuhen mit
  Farbe (das Hauptbild endet an den Oberschenkeln), die Stoßstange als „one single heavy, straight, horizontal
  steel beam with five spikes“. Was dort fehlt, erfindet das Modell in jeder Ansicht neu. Das Bandauto hat gar keine
  Scheiben, also stand „no glass“ in jedem Prompt, und als FLUX trotzdem eine Frontscheibe hinter das Gitter malte, kam
  die Karte neu, mit allen Fenstern offen.
- **Die Vorderansicht hilft nicht als zweite Vorlage.** Hose und Schuhe blieben damit gleich, aber die Schrägansicht
  stand dann frontal, und der Hosenschlitz saß auf dem Rücken (3 von 3, auch nur mit ihrer unteren Hälfte). Die Worte in
  der Beschreibung leisten dasselbe, ohne die Haltung festzuhalten.
- **„Turned three-quarters“ reicht für die Schrägansicht nicht.** Sie blieb oft fast frontal, vor allem in gezeichneten
  Stilen. In 8 von 8 Testbildern klappte es mit der Angabe, wohin der Körper zeigt: „Chest, hips and both feet point
  diagonally to the lower left corner of the image, the left shoulder is in front …“. So steht es seit 1.10.0 in der
  Vorlage.
- **Nichts in den Prompt, was nicht zur Figur gehört.** Eine Feldflasche, die ich in einen Prompt geschrieben hatte,
  steckte am Ende quer durch die Kleidung.
- **Rückansichten sagen, was zur Kamera zeigt:** „the open flatbed with its tailgate, rear lights and dual rear wheels
  faces the camera, the spiked front bumper is hidden behind the truck“. Sonst kam die „Rückansicht“ als Front von
  schräg. Bauteile am Heck nur per Bearbeiten ändern, wo die Vorlage sie dort zeigt: Ein Reserverad sollte auf den
  Kofferraumdeckel, FLUX legte es bei zwei von drei Autos auf die Motorhaube.
- **Statisten einzeln als Porträt, nicht als ein Gruppenbild.** Eine Gruppenkarte mit fünf Verfolgern hatte defekte
  Augen und Kostüme wie zum Fasching. Zwölf Räuber, jeder erst als Porträt mit praktischer Kleidung (Vielfalt über
  Farbe, Schnitt und Kopfbedeckung), dann als Ganzkörper, waren alle brauchbar.
- **Jedes Gesicht und jede Hand vergrößert prüfen,** bevor eine Karte Vorlage wird. Jede Runde ging auf eine
  Auswahlseite, und nur gewählte Bilder wurden Vorlagen.

## Karten im Studio

- **Im Projekt:** Studio → Projekt → **Charakterkarten** listet alle. „+ Aus anderem Projekt …“ übernimmt eine fertige
  Karte mit Bildern, LoRAs und Stimme, „+ Figur aus LoRA …“ macht eine aus einer LoRA, „Variante …“ eine neue aus einer
  vorhandenen. Auch die Stimme einer Figur stellst du hier ein: beschrieben, aus einer Aufnahme oder dieselbe wie an einer
  anderen Karte.
- **In einer Szene:** Die Karten sitzen unter dem Prompt. Anklicken, wer zu sehen ist; die markierten Ansichten gehen als
  Vorlagen ins Startbild. Eine Karte mit LoRA wirkt über ihre LoRA, ausgeschaltet kommt sie aus ihren Bildern.
- **Im Assistenten:** Jeder Weg mit einer Geschichte nimmt Figuren, die du dort beschreibst, fertige Karten aus jedem
  Projekt und Figuren aus LoRAs, jede mit eigener Stimme.
- **Karte löschen:** Die Karte im Projekt und die unter Generieren → Charakterblätter ist dieselbe. „Karte löschen“ sagt
  das vorher und nennt die Szenen, die sie verlieren würden. Ihre Bilder bleiben. Einen Tag lang wartet die Karte ganz
  oben im **Verlauf**: „Wiederherstellen“ bringt sie zurück in ihr Projekt und ihre Szenen, „Endgültig löschen“ entfernt
  sie sofort, auf Wunsch samt den Bildern, die für sie entstanden sind.

## Von der Karte zum Startbild

1. In der Szene die Karten dessen anklicken, was ganz im Bild ist, und die Ansichten, die zur Kamera passen (eine Person
   bringt Nahaufnahme und Hauptbild mit, ein Fahrzeug sein Hauptbild, für eine Seitenansicht die Seite dazu), dann
   „Startbild erzeugen“. Das Studio setzt Namen und Aussehen vor den Prompt und nimmt das Modell, das die meisten Karten
   hält. Unter Generieren → **Bild** sitzt dasselbe unter „Speichern in“ als „Figuren aus dem Projekt“; dort setzt ein
   Klick „The person from the first image: …“ in den Prompt.
2. **Die Einstellung beschreiben:** den Moment kurz vor der Handlung, die Fahrtrichtung, welche Seite zu sehen ist, den
   Untergrund. Nur wählen, wer zu sehen ist: Jede Person mehr kostet Gesichtsgröße.
3. **Gesichter werden gemessen,** in jedem Startbild: mindestens 70 px zwischen den Augen bei 1080 Zeilen für ein
   Gesicht, das sich bewegt; unter 40 px zerfällt es, sobald sich der Kopf dreht. Zu klein: näher heran oder „Gesicht
   nachrechnen“ mit der Nahaufnahme der Karte.
4. **Vor jedem Video wählen.** Bei „Hanging Eleven“ wurde jedes Startbild zuerst auf einer Auswahlseite ausgesucht.

Die meisten Startbilder kamen von FLUX 3 Image Klein, drei von Qwen-Image-2512, zwei von **MiniMax H3-Image**, das mit
vier Referenzen Richtung und Bauweise in 8 von 8 Bildern hielt, wo FLUX 3 auf 1 von 4 kam (in EU, Großbritannien,
Südkorea und USA eigene Lizenz nötig, siehe [MODELLE.md](MODELLE.md#minimax-h3-image-minimax-h3-image-nvfp4-seit-192)):

![Dasselbe Startbild mit vier Referenzen, Prompt und Seed: Mit FLUX 3 Klein fährt der rote Laster in beiden Bildern auf den Pick-up zu, mit MiniMax H3-Image folgt er ihm in beiden](../images/h3-image-direction-de.jpg)

## Im Video

- **LTX-2.5** trägt die Person aus dem Startbild weiter: Stimmt das Startbild, ist die Arbeit der Karte getan. Alle 42
  Video-Einstellungen von „Hanging Eleven“ sind LTX-2.5 in 1920 × 1088 mit DFR.
- **MiniMax H3** (Referenz-Fassung) nimmt das zusammengestellte Blatt als `<Picture 1>` und hält das Gesicht über den
  ganzen Clip, auch mit einem grauen Blocking als `<Video 1>` ([BLOCKING.md](BLOCKING.md)).
- **Kleine Gesichter bleiben die Schwachstelle,** bei jedem Modell: Unter rund 150 px Kopfhöhe werden die Augen in
  FLUX 3, LTX-2.5 und MiniMax H3 gleichermaßen defekt. Personen näher heran nehmen oder das Gesicht nachträglich
  nachrechnen ([AUGENKORREKTUR.md](AUGENKORREKTUR.md)). Der Prüfschritt misst die Gesichter in jedem neuen Clip, bevor
  du wählst.

## LoRAs als Alternative

Eine LoRA bringt dem Modell die Figur selbst bei, sie erscheint dann allein über das Trigger-Wort, ohne Referenzbilder.
NVAI-open trainiert LoRAs für Qwen-Image-2512 auf dem eigenen PC (LoRA erstellen/Bearbeiten,
[LORAS.md](LORAS.md#eigene-lora-trainieren)), und eine Studio-Figur kann LoRAs mit einer Stimme bündeln. Fürs Video
wirkt die LoRA über das Startbild: Qwen-Image-2512 malt mit der LoRA das Startbild, LTX-2.5 bewegt es.

| | Charakterkarten | LoRA |
|---|---|---|
| Zeit | rund eine Minute je Bild auf einer RTX 5060 Ti (eine Ansicht 50–70 s, ein nachgerechnetes Gesicht rund 48 s) | rund 2 h 10 min je Figur (24 Bilder, 20 Epochen, RTX 5060 Ti), Grafikkarte belegt |
| Einrichtung | nichts zusätzlich | der Trainer (rund 6,5 GB) und Qwen-Image-2512 in bf16 fürs Training (57,5 GB) |
| Wirkt mit | jedem Modell, das Referenzbilder nimmt (FLUX 3, MiniMax H3-Image, Qwen-Image-Edit) | dem Modell, für das sie trainiert ist (Qwen-Image-2512); Clips über das Startbild |
| Wiederverwendung | Karte in jedes Projekt übernehmen; ein anderer Stil braucht neue Bilder | in jedem Projekt, auch in anderen Stilen |
| Am besten für | ein Video mit vielen realistischen Personen, Fahrzeugen und Requisiten | eine wiederkehrende Figur (Serie, Maskottchen), ungewöhnliche Entwürfe, die das Bearbeiten mit Referenz nicht hält |

**Die Lizenzen entscheiden über den Datensatz:** Bilder von FLUX 3 dürfen kein anderes Bildmodell trainieren (FLUX
Kommunity License 4(b)), und Ergebnisse von MiniMax H3 dürfen keine anderen KI-Modelle verbessern (MiniMax H3 Community
License V.3). Damit gemachte Karten taugen als Vorlage, nicht als Trainingsdaten. Trainieren aus Zeichnungen deiner
Vorlage von Qwen-Image-Edit-2511, aus eigenen Fotos oder Zeichnungen: Der Hase Somi aus dem [Kurzfilm](KURZFILM.md)
fing deshalb noch einmal bei der Handskizze an ([wie die Somi-LoRAs entstanden sind](LORAS.md#wie-die-somi-loras-entstanden-sind)).

**Eine LoRA als Karte (seit 1.9.15):** „+ Figur aus LoRA …“ (in den Projekteinstellungen, in einer Szene oder unter
Generieren → Charakterblätter) macht aus einer LoRA eine Karte, mit Name, Hauptbild, Beschreibung und Stärke, wenn sie in
NVAI-open trainiert wurde. Ihr Hauptbild kommt von Qwen-Image-2512 mit der LoRA, die übrigen Ansichten von FLUX 3 mit
diesem Bild als Vorlage. Beide Arten stehen so nebeneinander in einem Projekt, und mit Bildern an der Karte hält auch
FLUX 3 die Figur, etwa neben Fahrzeugen und Requisiten, die nur Bilder haben.

## Für Agenten über MCP

`studio_command` mit `character.add` (Art, `facts` wie `{"gender": "male", "age": 42}` und eine englische Beschreibung mit
jedem Merkmal; oder `from_card` `{project, id}` für eine Karte aus einem anderen Projekt; oder `from_lora` mit der ID einer
LoRA, dazu `scene`, um die Figur gleich in eine Szene zu setzen; oder `variant` `{of, mode, change, look}` für eine neue
Karte aus einer vorhandenen), dann `cast_generate` mit Rolle `main`, den Nutzer wählen lassen (`ask_user_choice`), dann jede
Ansicht; `cast_sheet` setzt das Blatt für MiniMax H3 zusammen. Startbilder nehmen die gewählten Ansichten als `reference_asset_ids`. Einzelheiten:
[CLAUDE_CODE.md](../CLAUDE_CODE.md) (englisch).

## Auf dem Mac

Dort gehen die Karten genauso (seit Mac 1.12.2). Ohne [gemieteten Server](REMOTE_GPU.md#auf-dem-mac) zeichnet sie FLUX.2 Klein 4B: Auf
einem Mac mini M1 mit 8 GB dauerten zwei Hauptbilder 134 s, eine Nahaufnahme 128 s und die Ansicht von vorn 129 s.

---

Musik im Beispiel: „Hanging Eleven“ von echo_orbit (ccmixter.org/files/echo_orbit/65668), Remix von „Hanging Eleven“
von Kara Square feat. Blue Wave Theory, lizenziert unter CC BY 3.0.
