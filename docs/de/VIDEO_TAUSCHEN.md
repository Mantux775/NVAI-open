# Im Video tauschen

*English: [../VIDEO_SWAP.md](../VIDEO_SWAP.md)*

Ändern, was ein fertiger Clip zeigt, ohne seine Bewegung zu verlieren: andere Kleidung oder Farben, ein anderes Objekt,
eine andere Haltung, oder die Bewegung eines Clips von einer anderen Person ausgeführt. Unter jedem fertigen Video in
Generieren der Schritt „⇄ Im Video tauschen“, im Studio der Abschnitt „Im Video tauschen“ einer Videoszene. Das Ergebnis
ist ein neues Video (im Studio ein neuer Take) in Größe, Länge und mit dem Ton des Originals; das Original bleibt.

## Drei Wege

| Weg | Was du angibst | Was passiert |
|---|---|---|
| **Aussehen ändern** | ein englischer Satz, was sich ändert („the man wears a bright yellow hooded raincoat“) | FLUX 3 ändert das erste Bild, LTX-2.5 rechnet nur neu, was sich ändert, und folgt dabei Bild für Bild den Posen des Originals. Gesten, Schritte, Raum und Kamera bleiben die aus deinem Clip, das Gesicht ebenso, wenn dein Satz nicht von ihm handelt. |
| **Haltung ändern** | ein englischer Satz zur neuen Haltung („she raises her right hand and waves“) | FLUX 3 ändert die Haltung im ersten Bild, LTX-2.5 rechnet den Clip daraus neu. Die Bewegung danach ist neu. |
| **Bewegung übernehmen** | ein Foto (oder Video) einer Person | Diese Person macht die Bewegung des Clips nach. FLUX 3 stellt sie zuerst in die erste Pose und den Bildausschnitt des Clips. |

Mit „Ton des Originals behalten“ (vorgewählt) bleibt der Ton des Clips im Modell eingefroren, die Lippen folgen den
Worten.

### Aussehen ändern: Kleidung, Objekte, Farben

„the man wears a bright yellow hooded raincoat instead of his dark sweater“: Die Regenjacke ist ab dem ersten Bild da,
Kopfdrehung, Schritt nach rechts und Kameraschwenk kommen aus dem Original. Boote, Häuser, Mütze und Gesicht sind die echten
Pixel deines Clips, gerechnet sind nur die Jacke und die Hände.

![Links das Original, rechts mit gelber Regenjacke, bei 0,2 s und 2,9 s](../images/video-swap-look-de.jpg)

### Haltung ändern

„the man raises his right hand to shoulder height and waves at the camera“: FLUX 3 hebt im ersten Bild die Hand, LTX-2.5
lässt ihn den ganzen Clip über winken. Gesicht, Mütze und Hafen bleiben.

Hier wird der ganze Clip neu gezeichnet, auch das Gesicht. Schreib dazu, wohin die Person sieht und welche Farbe ihre Augen haben („…, looking at the
camera with big bright green eyes“). Ohne das wurden die hellgrünen Augen einer Trickfigur in 3 von 3 Läufen fast schwarz.

![Original, dann der winkende Mann bei 0,8, 1,6 und 2,8 s](../images/video-swap-pose-de.jpg)

### Bewegung übernehmen

Die Bäckerin aus einem Foto macht die Bewegung des Mannes auf dem Kai nach: Sie dreht sich und geht nach rechts, in ihrer
eigenen Bäckerei.

![Foto der Bäckerin, der Originalclip und das Ergebnis bei 1,0 und 2,9 s](../images/video-swap-motion-de.jpg)

## So funktioniert es

1. **Erstes Bild:** FLUX 3 Image Klein bearbeitet das erste Bild („Edit the first image: … Keep everything else exactly
   unchanged“). Das bearbeitete Bild bleibt als eigenes Bild im Verlauf, man sieht also, womit das Video beginnt.
2. **Posen:** SDPose (in ComfyUI eingebaut, MIT) liest Körper, Hände, Gesicht und Füße in jedem Bild des Originals und
   zeichnet sie als Skelett-Video.
3. **Clip:** LTX-2.5 rechnet den Clip in zwei Stufen aus dem bearbeiteten ersten Bild, geführt vom Skelett über
   Lightricks' Union-Control-IC-LoRA (derselbe Aufbau wie Lightricks' Union-Control-Workflow für LTX-2.5). Der Ton des
   Originals wird kodiert und eingefroren.
   - **Aussehen ändern:** Körperpunkte und bearbeitetes erstes Bild sagen, welche Teile der Person neu sind (bei einem
     Pullover Rumpf, Arme und Hände). Nur dieser Bereich ist im Modell frei, der Rest deines Clips steht fest darum herum,
     und am Ende kommt der Bereich zurück ins Original, in dessen Licht. Ein Kragen oder eine Kapuze, die etwas von der
     Wange verdeckt, geht mit dem Kopf mit, der Rest des Gesichts bleibt. Ändert sich das ganze Bild (Nacht statt Tag, ein
     anderer Stil), wird alles neu gerechnet.
   - **Die Beschreibung:** Der Text deines alten Clips wird passend zur Änderung umgeschrieben, bevor das Videomodell ihn
     liest. Steht dort noch „beide Hände an den Hüften“, geht die gehobene Hand gleich wieder herunter. Das macht das
     Sprachmodell auf deinem Rechner in wenigen Sekunden.
   - **Bewegung übernehmen:** Das Sprachmodell fasst die Haltung aus dem ersten Bild deines Clips in Worte, damit FLUX 3 die
     neue Person wirklich so hinstellt, und schreibt dann sie und ihren Ort in die Beschreibung. Ob die Kamera stillsteht,
     wird in deinem Clip gemessen.
4. **Format:** Union-Control liest seine Führung in halber Auflösung, deshalb rechnet LTX auf einem 128-Pixel-Raster
   (aus 1280 × 704 wird 1408 × 768) und bringt das Ergebnis danach auf Größe, Länge und Bildrate des Originals, mit
   dessen Ton.

## Tipps

- Die Änderung beschreiben, nicht die ganze Szene: „the man wears a bright yellow hooded raincoat instead of his dark
  sweater“. Was bleiben muss, nur nennen, wenn es darauf ankommt. Den Rest der Beschreibung passt NVAI-open selbst an.
- „Aussehen ändern“ lässt den Raum genau so, wie er in deinem Clip ist, und das Gesicht auch, solange dein Satz nicht von ihm
  handelt (Brille, Bart, Schminke). Unter einer neuen Mütze oder Kapuze bleibt das Gesicht trotzdem das echte.
- Bei den anderen beiden Wegen ist das ganze Bild neu: Boote, Schilder und kleine Details können leicht vom Original
  abweichen, und über einige Sekunden kann ein Gesicht etwas abdriften. „☺ Gesicht nachrechnen“ mit dem Foto der Person holt es
  zurück.
- Am besten geht es mit einer Person im Bild: NVAI-open folgt der Bewegung von einer.
- Ein Lauf nimmt bis zu 5 Sekunden in 1920 × 1080 (in kleineren Größen mehr). Kurze Clips bleiben am nächsten am
  Original: In einem Test mit 7 Sekunden wurde das Licht ab der Mitte dunkler, und der Raum hinter der Person veränderte sich.
  Im Studio zählen die 5 Sekunden, die man sieht: Der Vorlauf einer Szene, den der Schnitt überspringt, fällt weg, wenn er nicht mehr
  hineinpasst.
- Große Formänderungen (ein Mantel über dem T-Shirt, ein Hut) gehen; die Bewegung kommt trotzdem aus den Posen des
  Originals.

## Voraussetzungen

LTX-2.5 und für „Aussehen ändern“ und „Bewegung übernehmen“ seine Zusatzdateien Union-Control (0,65 GB, LTX-2 Community
License) und SDPose (2 GB, MIT). LTX-2.5 unter „Modelle“ erneut laden; es holt nur, was fehlt. FLUX 3 Image Klein für
das erste Bild. Auf dem Mac braucht das einen [gemieteten Server](REMOTE_GPU.md#auf-dem-mac).

<details>
<summary>Gemessen auf einer RTX 5060 Ti 16 GB</summary>

| Clip | Weg | Zeit |
|---|---|---|
| Hafen, 1280 × 704, 3 s | Aussehen ändern | 196 s (FLUX 3 21 s, LTX-2.5 120 s) |
| Hafen, 1280 × 704, 3 s | Haltung ändern | 96 s (FLUX 3 22 s, LTX-2.5 70 s) |
| Hafen → Bäckerin, 1280 × 704, 3 s | Bewegung übernehmen | 201 s (FLUX 3 43 s, LTX-2.5 142 s) |
| Trickfilm, er winkt stattdessen, 1920 × 1088, 5 s | Haltung ändern | 273 s (FLUX 3 60 s, LTX-2.5 193 s) |
| Trickfilm, Oma tanzt seinen Tanz, 1920 × 1088, 5 s | Bewegung übernehmen | 490 s (FLUX 3 129 s, LTX-2.5 330 s) |
| Trickfilm, grauer → Weihnachtspulli, 1920 × 1088, 5 s | Aussehen ändern | 466 s (FLUX 3 54 s, LTX-2.5 292 s) |
| Trickfilm, Kekse → Äpfel, 1920 × 1088, 5 s | Aussehen ändern | 457 s (FLUX 3 54 s, LTX-2.5 283 s) |

Die übrige Zeit braucht „Aussehen ändern“, um die Bewegung zu lesen, den Bereich zu finden und ihn wieder einzusetzen.

</details>

Lizenzen: Was FLUX 3 berechnet, fällt unter die FLUX Kommunity License, das Video unter die LTX-2.x Community License
(kostenlos unter 10 Mio. US-$ Umsatz, veröffentlichte Clips als KI-erzeugt kennzeichnen).
