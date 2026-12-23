# Vom grauen Blocking zur Filmszene

Eine grobe graue Animation gibt Kamera und Bewegung vor, je Person ein Charakterblatt, wer zu sehen ist, und MiniMax H3
macht daraus die Szene. Die Methode stammt aus einem Beitrag von u/Decent-Regret4159 auf r/StableDiffusion: Text allein
verfehlte die Szene acht von acht Mal, ein graues Blocking mit Charakterblättern traf sie. Alles hier lief in NVAI-open
1.8.5 auf einer RTX 5060 Ti mit 16 GB. Wie das Beispiel entstand, Schritt für Schritt: [Faltende
Stadt](FALTENDE_STADT.md). English: [../BLOCKING.md](../BLOCKING.md).

![Bei 2,5 s: links das graue Blocking aus Blender mit zwei Puppen auf einer Straße, die anzusteigen beginnt, rechts MiniMax H3 mit derselben Einstellung, ein Paar auf einer Pariser Straße, die sich nach oben biegt](../images/blocking-to-film.jpg)

> **Lizenz:** MiniMax H3 braucht in der EU, in Großbritannien, Südkorea und den USA eine eigene Lizenz von MiniMax, auch
> privat. Ohne sie nichts damit Erzeugtes veröffentlichen. Siehe [MODELLE.md](MODELLE.md#minimax-h3-seit-0518).

## 1. Das Blocking in Blender

Die Beispielszene faltet eine Pariser Straße über die Köpfe zweier Menschen, wie in *Inception*:

- eine graue Klötzchenstadt mit drei Häuserreihen je Seite, Gassen, Querstraßen und parkenden Autos;
- zwei Gliederpuppen, die von der Kamera weggehen: dunkelgrau ist er, rot ist sie;
- weit vorn biegt sich die Straße auf einem runden Bogen nach oben und überschlägt sich, bis die ferne Hälfte der Stadt
  kopfüber über ihnen hängt;
- die Kamera geht mit, schwenkt weich nach oben und gleitet unter der hängenden Stadt entlang.

8 s mit 24 fps, 1344 × 768 (das eigene Format von MiniMax H3), mit Workbench in rund einer Minute gerendert.

- [`blocking/fold_blocking_v3.py`](../blocking/fold_blocking_v3.py) baut und rendert die Szene:
  `blender --background --factory-startup --python fold_blocking_v3.py -- <Ausgabeordner>`, danach die PNG-Bilder zu
  einem Video fügen, etwa `ffmpeg -framerate 24 -i f_%04d.png -c:v libx264 -pix_fmt yuv420p blocking.mp4`.
- [`blocking/fold_blocking_v3.blend`](../blocking/fold_blocking_v3.blend) ist die fertige Szene. Die Faltung ist ein
  Formschlüssel je Bild, sie spielt in Blender also ohne Skript ab.
- [`blocking/blocking_v3.mp4`](../blocking/blocking_v3.mp4) ist der Render, der in MiniMax ging.

Was zählte, aus vier Fassungen:
- **Flach anfangen.** Eine Straße, die schon im ersten Bild gebogen ist, wirkt wie Kulisse, nicht wie ein Ereignis.
- **Ein runder Bogen, kein Scharnier.** Ein Scharnier wirkte wie eine Rampe; auf einem Bogen bleiben die Häuser
  senkrecht zur Straße.
- **Genug Stadt.** Eine Häuserreihe je Seite ließ leeren Boden im Himmel. Drei Reihen mit Gassen und Querstraßen wirken
  von unten wie Häuserblöcke.
- **Glatte Kurven.** Die Kamera bewegt sich sofort und schwenkt weich nach oben. Ein Formschlüssel nur alle sechs Bilder
  ließ die Faltung viermal pro Sekunde pulsieren; einer je Bild behob es.
- **Farben als Namen.** Jede Puppe hat eine kräftige Farbe, damit der Prompt sagen kann, wer wer ist.

## 2. Charakterblätter

Unter Generieren → Blocking (oder Video), unter den Referenzbildern, und an einer Studio-Szene mit MiniMax H3 Referenz malt
**＋ Charakterblatt erstellen** aus einer kurzen Beschreibung ein Blatt je Person: links eine große Nahaufnahme, rechts
vier Ansichten der ganzen Figur (vorn, schräg, Profil, Rücken), FLUX 3 in 1920 × 1280. Alter, Herkunft mit
Gesichtszügen, Haare, Kleidung und Schuhe beschreiben, auf Englisch.

Die Köpfe der kleinen Ansichten sind nur 90 bis 140 px hoch, unter rund 150 px fehlen die Pupillen. NVAI-open findet
deshalb die kleinen Gesichter (auch im Profil), rechnet jedes mit der Nahaufnahme nach und setzt es deckungsgleich
zurück. Rund 3 min je Blatt; zwei machen und eins wählen.

Für eine Person, die in mehreren Einstellungen wiederkommt, ist eine [Charakterkarte](CHARAKTERKARTEN.md) besser: Jede
Ansicht entsteht einzeln aus dem gewählten Hauptbild, und „Blatt zusammensetzen“ legt sie nebeneinander, alle etwa gleich
groß.

![Ein Charakterblatt; darunter die drei kleinen Köpfe vorher und nachher (je Paar links vorher, rechts nachher)](../images/character-sheet.jpg)

## 3. MiniMax H3 mit dem Blocking als `<Video 1>`

Generieren → **Blocking** wählt MiniMax H3 Referenz, den Weg **Layout/Blocking** und 1344 × 768 von selbst. Darüber führt
eine Hilfe durch vier Schritte: das Modell laden, falls es fehlt, das Beispiel-Blocking oder das Blender-Skript
nehmen, die Charakterblätter machen, eine Prompt-Vorlage einsetzen, darunter die Tipps. Das Blocking ist
`<Video 1>`, die Blätter sind `<Picture 1>`, `<Picture 2>` in ihrer Reihenfolge. Im Studio hat jede Videoszene
dieselbe Hilfe als Klappmenü **Blocking**, die Charakterblätter gleich unter dem Weg.

![Das Studio mit der Szene: Layout-Video, die zwei Charakterblätter als Picture 1 und 2, der Prompt und das Ergebnis im Monitor](../images/studio-character-sheets-de.jpg)

Der Prompt:
- jede Person an eine Puppenfarbe binden: „the woman from `<Picture 1>` … who is the red figure in `<Video 1>`“;
- bei zweien „exactly two people“ sagen;
- der hängenden Stadt Boden geben: Dächer, Straßen und parkende Autos, nach unten gewandt;
- Tiefenschärfe verlangen;
- eine Zeile hält den grauen Look heraus: „Follow only the camera path, the timing and the motion of `<Video 1>`, never
  its look.“ NVAI-open hängt sie an, wenn der Prompt `<Video 1>` nicht nennt.

Einstellungen: 1344 × 768, 192 Bilder (8 s), die vorgewählten 20 Schritte mit sol-attn und INT8-Attention. Das Blocking
geht in halber Größe ein (672 × 384); in voller Größe wäre die Sequenz fast doppelt so lang. **31 min auf 16 GB**,
gemessen in ComfyUI (tela, die Vorgabe auf RTX 30/40/50, ist mit Blocking noch nicht gemessen). „⤡ Hochskalieren“ würde
auf 2688 × 1536 verdoppeln (rund 2 min), rundete an einem schnell bewegten Clip aber Kanten und erfand Inhalte.

![Oben das graue Blocking, unten MiniMax H3 mit dem Blocking als Video 1 und zwei Charakterblättern, fünf Momente der 8 s](../images/minimax-blocking.jpg)

Den vollständigen Prompt (englisch) zeigt [BLOCKING.md](../BLOCKING.md#3-minimax-h3-with-the-blocking-as-video-1).

LTX-2.5 nimmt ebenfalls ein Blocking (Weg „Layout/Blocking“ mit der Layout-To-Render-LoRA, dazu ein aus dem ersten Bild
gemaltes Startbild für den Look); siehe [MODELLE.md](MODELLE.md#ltx-25).
