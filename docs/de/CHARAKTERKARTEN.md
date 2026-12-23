# Charakterkarten: dieselben Figuren und Fahrzeuge in jeder Einstellung

*English: [../CHARACTER_CARDS.md](../CHARACTER_CARDS.md)*

Videomodelle zeichnen jeden Clip neu. Ohne feste Vorlage bekommt der Sänger in der nächsten Einstellung eine andere
Nase, das Auto verliert ein Rad, die Gitarre wechselt ihr Klebeband. Eine **Charakterkarte** ist diese Vorlage: ein
Hauptbild und jede Ansicht einzeln daraus gemalt, gespeichert im Studio-Projekt, und jedes Startbild entsteht aus den
Karten dessen, was im Bild ist. Eine **LoRA** ist die Alternative, wenn eine Figur über viele Projekte wiederkommen soll
(weiter unten).

Deine Figuren sind echte Menschen, und der Film soll gezeichnet sein? Dafür gibt es eine eigene Anleitung mit Bildern:
[Von Fotos zum Trickfilm](TRICKFILM.md).

Das Beispiel auf dieser Seite ist das Musikvideo **„Hanging Eleven“**: 59 Sekunden, 43 Einstellungen, im Studio auf
einer RTX 5060 Ti gemacht, mit **19 Karten** (6 Personen, 4 Requisiten, 9 Fahrzeuge) und ohne LoRA.
[Auf YouTube ansehen](https://www.youtube.com/watch?v=El3eQ-veftU); wie das ganze Video entsteht:
[Making-of: ein Musikvideo zu deinem Song](MUSIKVIDEO.md).

![Die Charakterkarte des Sängers aus dem Musikvideo: Nahaufnahme, Vorderansicht, Dreiviertel, Profil und Rückansicht nebeneinander, alle gleich groß](../images/character-card-singer-de.jpg)

## So entsteht eine Karte

Generieren → **Charakterblätter** (neben Video) verwaltet die Besetzung eines Projekts. Jede Karte hat eine Art (Figur,
Fahrzeug, Requisit, Gruppe), eine englische Beschreibung und Bilder; jedes Bild behält den Prompt und die Einstellungen,
mit denen es entstand. Eine Karte ist zugleich eine der [Figuren](STUDIO.md#figuren) des Studios, LoRA und Stimme
können also an ihr hängen.

1. **Zuerst das Hauptbild, groß:** mehrere Kandidaten aus der Beschreibung (eine Person als Porträt, in dem der Kopf das
   Bild füllt, ein Fahrzeug schräg von vorn). Eins wählen.
2. **Dann jede Ansicht einzeln,** mit dem gewählten Bild als Vorlage: bei Personen Nahaufnahme, Vorderansicht,
   Dreiviertel, Profil und Rücken; bei Fahrzeugen Seite, Front, Heck und Innenraum; bei Requisiten Seite und Detail. Die
   Vorderansicht wird danach zur zweiten Vorlage der übrigen.
3. **Gesichter in Ganzkörperansichten werden nachgerechnet,** aus der Nahaufnahme, von selbst (☺ macht es von Hand).
4. **Blatt zusammensetzen** legt die gewählten Bilder ohne KI nebeneinander, für Modelle, die eine Person aus einem
   einzigen Bild lernen (MiniMax H3, `<Picture 1>`).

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
- **Die Vorderansicht hilft nicht als zweite Vorlage.** Hose und Schuhe blieben damit gleich, aber die Dreiviertelansicht
  stand dann frontal, und der Hosenschlitz saß auf dem Rücken (3 von 3, auch nur mit ihrer unteren Hälfte). Die Worte in
  der Beschreibung leisten dasselbe, ohne die Haltung festzuhalten.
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

## Von der Karte zum Startbild

1. Generieren → **Bild**, unter „Speichern in“ das Projekt: „Figuren aus dem Projekt“ listet seine Karten. Die Karten
   dessen anklicken, was ganz im Bild ist, und die Ansichten, die zur Kamera passen (eine Person bringt Nahaufnahme und
   Hauptbild mit, ein Fahrzeug sein Hauptbild, für eine Seitenansicht die Seite dazu). Sie kommen als erste
   Referenzbilder hinein, und ein Klick setzt „The person from the first image: …“ in den Prompt. Im Studio sitzt
   dasselbe unter dem Prompt einer Szene als **Charakterkarten**.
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
| Wiederverwendung | je Projekt | in jedem Projekt, auch in anderen Stilen |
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

`studio_command` mit `character.add` (Art und eine englische Beschreibung mit jedem Merkmal; oder `from_lora` mit der ID
einer LoRA, dazu `scene`, um die Figur gleich in eine Szene zu setzen), dann `cast_generate` mit
Rolle `main`, den Nutzer wählen lassen (`ask_user_choice`), dann jede Ansicht; `cast_sheet` setzt das Blatt für MiniMax H3
zusammen. Startbilder nehmen die gewählten Ansichten als `reference_asset_ids`. Einzelheiten:
[CLAUDE_CODE.md](../CLAUDE_CODE.md) (englisch).

---

Musik im Beispiel: „Hanging Eleven“ von echo_orbit (ccmixter.org/files/echo_orbit/65668), Remix von „Hanging Eleven“
von Kara Square feat. Blue Wave Theory, lizenziert unter CC BY 3.0.
