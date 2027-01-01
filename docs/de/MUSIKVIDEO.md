# Musikvideo zu deinem eigenen Song

[English](../MUSIC_VIDEO.md)

Dein Song läuft unverändert von vorn bis hinten. Wer im Bild singt, bewegt die Lippen zum echten Gesang, Band und
Action laufen im Takt mit, und jeder Schnitt sitzt auf dem Takt-Raster des Songs. Kein Modell singt: Der Gesang kommt
immer aus deinem Song. Nimm deshalb nur Songs, die du verwenden darfst (eigene oder mit Lizenz für Videos).

Alles hier stammt aus einem Musikvideo von 59 Sekunden mit 43 Einstellungen, gebaut im Studio auf einer
RTX 5060 Ti mit 16 GB. Die Zahlen in dieser Anleitung sind daran gemessen.

- [Der kurze Weg: der Assistent](#der-kurze-weg-der-assistent)
- [Schritt für Schritt im Studio](#schritt-für-schritt-im-studio)
- [Lippensynchron: wie es funktioniert](#lippensynchron-wie-es-funktioniert)
- [Prompts für Gesangs- und Bandszenen](#prompts-für-gesangs--und-bandszenen)
- [Augen und Münder](#augen-und-münder)
- [Einstellungen, die gehalten haben](#einstellungen-die-gehalten-haben)
- [Für Agenten: alles über MCP](#für-agenten-alles-über-mcp)

## Der kurze Weg: der Assistent

Studio → **✨ Assistent** → **Musikvideo zu deinem Song** (die erste Karte).

1. **Idee:** Song wählen. NVAI-open misst gleich Tempo und Schnittraster (ein, zwei Sekunden) und trennt im
   Hintergrund den Gesang ab (rund eine halbe Minute). Dann die Idee in ein, zwei Sätzen, Stil, Stimmung und Format.
2. **Figur:** die Sängerin oder der Sänger, oder wer sonst in jeder Einstellung gleich aussehen soll. Vier Entwürfe,
   du wählst einen.
3. **Szenen:** Die Längen gehen in Schritten des Song-Rasters, 2 bis 4 s. **♪ singt** ankreuzen, wo jemand mit sichtbarem Mund
   singt; diese Einstellungen beginnen als Nahaufnahme.
4. **Ton:** zeigt, was jede Szene bekommt: Gesangsszenen ihren Abschnitt des Songs, alle übrigen die Begleitung (den
   Song ohne Gesang).
5. **Modelle und Zeit**, dann **Startbilder** (zwei je Szene, du wählst), dann **Videos erzeugen**.

Nach den Videos: im Studio ins Leere klicken → Projekteinstellungen → **♪ Musikvideo** → **Alle Clips an den Song
angleichen** (siehe [Schritt 9](#9-an-den-song-angleichen)).

## Schritt für Schritt im Studio

![Das Studio mit der Hochformat-Fassung des Musikvideos: die Schrittleiste mit 43 von 43 Startbildern und Videos, die Szenenkarten und rechts der Bereich „♪ Musikvideo“ mit dem Song auf A1, 11 lippensynchronen Szenen und 29 mit der Begleitung](../images/music-video-studio-de.jpg)

### 1. Song auf A1

Song in die Medien laden und auf **A1** ziehen, Start bei 0 s. Sobald ein Song auf einer Tonspur liegt, zeigen die
Projekteinstellungen (ins Leere klicken) oben den Bereich **♪ Musikvideo**, und jede Videoszene mit LTX-2.5 zeigt
gleich unter ihrem Weg **♪ Zum Song**.

### 2. Tempo und Takte

![Der Bereich „♪ Musikvideo“ in den Projekteinstellungen: Song, Szenen mit Lippensynchron und mit Begleitung, „Tempo und Takte messen“, die Begleitung ohne Gesang bereit, „Alle Clips an den Song angleichen“](../images/music-video-settings-de.jpg)

**Tempo und Takte messen** im Bereich liefert Tempo, Taktlänge, erste Eins und das **Schnittraster**: ein Takt oder
ein halber, zwischen 1 und 2,2 s. Rock wird oft im halben Tempo erkannt; beide Werte stehen da (etwa 90 BPM oder
180). Szenen auf Linien des Rasters beginnen lassen und ganze Einheiten lang machen, 2 bis 4 s. Das Studio rechnet den
Vorlauf von 1,4 s dazu, auf 16 GB darf eine Szene mit Startbild in 1080p also bis rund 7 s lang sein (siehe Schritt 7).
Schnitte sitzen am besten auf einer Eins oder einen Schlag vor einem Gesangseinsatz.

### 3. Gesang trennen (einmal)

**Gesang trennen** zerlegt den Song mit Mel-RoFormer aus dem Bereich „Audio“ (MIT-Lizenz, rund 30 s für einen Song
von 2,5 Minuten). Die Begleitung landet im Projektordner und bleibt mit dem Song verbunden. Dafür braucht es die
Audio-Umgebung und das Modell **Stimme trennen** aus dem Bereich „Audio“; der Knopf sagt, was fehlt.

### 4. Zuerst die Figuren

Personen und wiederkehrende Fahrzeuge zuerst als Charakterkarten anlegen (Generieren → Charakterblätter): ein großes
Hauptbild, du wählst, dann jede Ansicht einzeln aus dieser Wahl. Nie alle Ansichten in einem Bild. Jedes Gesicht und
jede Hand vergrößert prüfen, bevor eine Karte Vorlage der Startbilder wird. Die Karten dieses Videos im Einzelnen:
[CHARAKTERKARTEN.md](CHARAKTERKARTEN.md).

### 5. Startbilder

- **Gesichter groß:** Wer singt, sollte bei 1080 Zeilen mindestens 70 px Augenabstand haben (Nahaufnahme oder
  halbnah). Unter 40 px zerfällt das Gesicht, sobald sich der Kopf bewegt.
- **Der Moment vor der Handlung:** die Flamme noch nicht da, der Fuß über dem Pedal. Sonst kann sie im Clip nur
  abklingen und wirkt rückwärts oder eingefroren.
- **Nur die Personen, die die Einstellung braucht**, das Bild randvoll, die Fahrtrichtung genannt.
- **Was der Clip zeigt, ganz ins Startbild:** Einen vom Bildrand angeschnittenen Gegenstand (einen Haken im
  Hochformat-Streifen) erfindet das Videomodell, sobald er ins Bild kommt.
- Wer singt: Mund leicht offen, Augen offen.

### 6. Szenen: ♪ Zum Song

![„♪ Zum Song“ in einer Szene: Aus, „Lippensynchron (Gesang)“ gewählt, „Nur Begleitung (Band, Action)“, darunter, welchen Teil des Songs LTX-2.5 als Ton bekommt](../images/music-video-to-the-song-de.jpg)

Jede Videoszene mit LTX-2.5 hat gleich unter ihrem Weg **♪ Zum Song**:

| Wahl | Für | Was LTX-2.5 als Ton bekommt |
|---|---|---|
| **Lippensynchron (Gesang)** | wer mit sichtbarem Mund singt | den Song an dieser Stelle, dazu 1,4 s davor |
| **Nur Begleitung (Band, Action)** | Band, Tanz, Verfolgung, Explosionen, Details | den Song ohne Gesang, dazu bis zu 2,7 s davor |
| Aus | Intro mit eigenem Ton, Einstellungen ohne Musik | nichts, LTX macht seinen Ton selbst |

Mit Gesang im Ton **singt jeder sichtbare Mund mit**: Den ganzen Song bekommen nur Einstellungen, in denen man die
Sängerin oder den Sänger singen sieht. Schlagzeuger und Gitarristen treffen den Takt auch mit der Begleitung.

Die 1,4 s vor der Szene sind der Vorlauf: LTX-2.5 steht nach dem Startbild oft 0,6 bis 1,2 s still. Jede Szene wird
deshalb so viel länger gerechnet, und der Schnitt steigt erst danach ein. Wer mitspielt, bekommt 2,7 s: So lange dauert es
ungefähr, bis die Hände im Takt sind. Bei der ersten Szene des Songs und bei Szenen, die sonst nicht mehr in den
Grafikspeicher passen, bleibt es bei 1,4 s.

### 7. Erzeugen und prüfen

Szene für Szene oder alle auf einmal erzeugen (Videos mit Startbild zuerst). Jeden Take prüfen, bevor du ihn wählst:
die Prüfung unter dem Take (Bewegung, Gesichtsgröße, stehender Anfang), die Augen vergrößert, jede sichtbare Hand.

**Auf einer Karte mit 16 GB oder weniger auf die Länge samt Vorlauf achten.** Eine Szene mit Startbild rechnet 1,4 s
länger (den Vorlauf überspringt der Schnitt). In 1080p mit höchster Qualität tragen 16 GB 20 s am Stück und 8 GB 10 s
(NVIDIA ab RTX 30, seit 1.16.0; andere Karten mit 16 GB rund 8,5 s). Auf einer RTX 5060 Ti brauchen 5 s 1:47 Minuten,
8 s 2:52, 12 s 4:36 und 15 s 6:15. Was nicht mehr passt, kriecht, weil der Grafiktreiber Speicher auslagert; das Studio
warnt an jeder solchen Szene und bietet an, sie zu kürzen. Clips aus der Zeit bis 1.9.4, die dem Song folgen, können den Vorlauf doppelt enthalten; „An den Song
angleichen“ findet sie.

### 8. Übernehmen

**Übernehmen** legt die gewählten Takes in den Schnitt. Szenen, die dem Song folgen, liegen dort **stumm**: Es spielt
der Song auf A1, die Clips tragen nur das Bild.

### 9. An den Song angleichen

Clips, die für den Song entstanden sind, passen gleich nach dem Übernehmen. Dieser Schritt ist für alles, was sich danach
ändert: Der Song wurde verschoben, ein Clip von Hand geschnitten, oder er stammt aus einer älteren Fassung. Der Ton eines
Clips ist der Song, für den er entstanden ist (Treffer rund 0,99 gegen das Original).
**Alle Clips an den Song angleichen** im Bereich, oder Rechtsklick auf einen Clip → **An den Song angleichen**, misst
den eigenen Ton jedes Clips gegen den Song auf A1 und rückt den Einstieg des Clips, bis beide wieder gleich laufen.
Start und Länge im Schnitt bleiben; Strg+Z nimmt es zurück. „Alle Clips“ lässt einen Clip stehen, dessen Einstieg du
von Hand gesetzt hast (etwa eine Einstellung ohne Gesang, die bei der Handlung beginnt statt nach dem Vorlauf); per
Rechtsklick auf diesen Clip wird er trotzdem angeglichen. Verglichen wird Ton mit Ton: Trommelt jemand im Bild neben dem
Takt, erzeug die Szene mit einem anderen Startwert noch einmal.

### 10. Mischen und exportieren

**Effekte unter der Musik halten** (Projekteinstellungen, setzt der Assistent) hält den Ton der Videos und die Effekte
mindestens 6 dB unter der Musik. Der Song selbst bleibt unangetastet. Exportieren wie immer; viele schneiden die
letzten Feinheiten vorher selbst.

## Lippensynchron: wie es funktioniert

LTX-2.5 nimmt eine Tondatei als Vorgabe und baut das Bild dazu: Lippen, Atem, Kopf und Hände folgen dem Ton. Den
Song-Ausschnitt schneidet das Studio für jede Szene selbst (aus dem Song-Clip unter der Szene, 1,4 s früher, so lang
wie der gerechnete Clip). So folgen die Lippen genau dem Teil des Songs, der im Schnitt unter der Szene läuft. Die
Begleitung geht genauso, nur ohne Gesang.

Was darüber entscheidet, ob es stimmt:

- **Das Gesicht groß und ruhig im Bild.** Die Augen hielten in Einstellungen, in denen sich das Gesicht im Bild wenig
  bewegte.
- **Nur Gesangsszenen bekommen den Gesang.** Sonst singen Münder von Schlagzeugern, Verfolgern oder Passanten mit.
- **Neu angleichen, wenn der Song rückt.** Ein Klick, und alle Bilder folgen ihm.

## Prompts für Gesangs- und Bandszenen

Ein Absatz im Präsens, 4 bis 8 Sätze: Einstellung, Ort und Licht, Handlung mit Verben, Personen über ihre Merkmale,
Kamera, Ton.

- **Singen:** „… sings the chorus with full force, his lips moving with the words. His eyes stay wide open and he
  looks straight into the camera.“ Offene Augen und Blick ausdrücklich genannt hielten die Augen klar (7 von 7
  Nahaufnahmen, siehe [Augen und Münder](#augen-und-münder)). Rütteln und Hüpfen aus Gesangs-Nahaufnahmen weglassen.
- **Das Gesicht mit einer festen Kamera an seinem Platz halten:** „a camera bolted to the hood of the car … moves
  rigidly with it, so the driver stays the same size in the same place for the whole shot“. „The camera travels
  alongside at the same speed“ hielt das Fahrzeug nicht.
- **Jede Bewegung im Hintergrund nennen** (Staub, Rauch, Flammen, die vorbeiziehende Wüste), sonst steht der
  Hintergrund. „Everything is already in motion in the first frame“ hilft gegen den stehenden Anfang.
- **Fahrtrichtung:** sagen, wohin das Fahrzeug fährt und wohin die Kamera schaut. Sonst wählt LTX zufällig; ein
  falsch herum fahrendes Fahrzeug braucht ein neues Startbild, rückwärts abspielen half nicht.
- **Schreien:** „shouts“ wird zur Grimasse; „sings with full force“ ist ruhiger.
- **Jemand spielt ein Instrument:** „The movements are small and even and land on the beat of the music. The camera
  holds steady.“ Mit fahrender Kamera und „everything is already in motion“ lösten sich Kochlöffel in den Händen auf.
  Es hält, was groß, fest und undurchsichtig ist, am besten in beiden Händen: ein Topf unter flachen Händen, ein Besen,
  eine Keksdose, ein Nudelholz. Auch bei stiller Kamera zerfällt: dünne Stöcke, die von Topf zu Topf springen, ein
  Kochlöffel, der schnell auf eine Pfanne schlägt, zwei blanke Deckel, die zusammenschlagen, ein Glas (sein Deckel kam und ging).
  Mit 2,7 s Vorlauf bleiben Hände häufiger im Takt, aber nicht in jedem Take: jeden mit Ton ansehen und bei Bedarf neu erzeugen.
- **Den Blick nennen.** Eine Trommlerin, die auf ihren Topf schaute, schielte den ganzen Clip über; mit „She looks straight
  into the camera with a small smile.“ blieben die Augen in 5 von 5 Clips gerade und klar. Vorsicht mit Redewendungen:
  „holds her head up“ legte ihr beide Hände an den Kopf.

## Augen und Münder

- **Verschwommene Augen kamen von Bewegung des Gesichts im Bild, nicht von der Entfernung.** Gegenüber dem Startbild
  verloren die Augen ihre Zeichnung dort, wo sich das Gesicht 6 bis 16 px je Bild bewegte (Kamera wackelt mit dem
  Wagen, der Wagen hüpft) und wo die Figur die Augen im grellen Licht zusammenkniff; bei ruhigem Gesicht (rund 7 px je
  Bild) blieben sie so scharf wie im Startbild.
- **Was geholfen hat:** dieselbe Einstellung mit gleichem Seed und Startbild, die Kamera fest am Fahrzeug, Rütteln und
  Hüpfen aus dem Prompt genommen und den Blick genannt („His eyes stay wide open and he looks straight into the
  camera.“). In 7 von 7 Nahaufnahmen blieben die Augen dann in jedem geprüften Bild offen, mit Iris und Pupille, bis
  2,5-mal so scharf, und das Gesicht bewegte sich bis halb so viel. Wo das Rütteln selbst die Bewegung der Einstellung
  war, bewegte sich der Hintergrund 20 bis 40 % weniger; in den übrigen so wie vorher. Bei Gesangs-Nahaufnahmen zählen
  die Augen mehr; Einstellungen, die von Tempo leben, dürfen rütteln.
- **Die Startbild-Kompression ist nicht die Ursache.** Fünf Gesangs-Nahaufnahmen mit Kompression 18 statt 33
  gerechnet, gleicher Seed und gleiches Startbild: Die Augen waren nicht schärfer (Median 0,97×), aber Gesichter und
  Hintergrund bewegten sich rund ein Drittel weniger, und der Anfang stand bis zu 1 s länger. 33 behalten.
- **Gesicht nachrechnen** (Szene → Gesicht nachrechnen) aus einem Foto hilft bei ruhigen, frontalen Gesichtern mit
  geschlossenem Mund; es schließt offene Münder, also nicht für Gesangsszenen.
- **Mund:** Nur der Gesang bewegt einen Mund. Ein verlaufener Mund in einer Bandszene heißt meist, dass sie den
  ganzen Song bekommen hat.

## Einstellungen, die gehalten haben

| Was | Einstellung |
|---|---|
| Videomodell | LTX-2.5 distilled, 1920 × 1088, DFR, 24 fps |
| Startbild-Kompression | 33 (die Vorgabe) |
| Vorlauf | 1,4 s (Projekteinstellung, die Vorgabe) |
| Länge einer Einstellung | ganze Einheiten des Rasters, 2 bis 4 s (im Testclip 2 bis 4 s; mit Vorlauf höchstens rund 5,5 s gerechnet) |
| Gesichtsgröße | ab 70 px Augenabstand bei 1080 Zeilen für Gesang; unter 40 px zerfällt es |
| Ton je Einstellung | Gesang: Song; Band und Action: Begleitung; Intro: eigener Ton |
| Mischung | Song auf A1 unangetastet, Clips stumm, Effekte unter der Musik |
| Karte mit 16 GB in 1080p | Szenen mit Startbild bis rund 18 s (mit 1,4 s Vorlauf höchstens 20 s gerechnet), mit 8 GB bis rund 8 s |
| AMD Radeon (ROCm) | Projekt 1280 × 720 in Standardqualität, ohne DFR (wählt der Assistent): 5 s brauchten auf einer RX 9060 XT rund 6 min, 1080p stürzte ab; Szenen mit Startbild bis rund 3,6 s |

## Für Agenten: alles über MCP

Zuerst `guide('music_video')` lesen (die englische Fassung dieser Seite). Der Ablauf:

```text
health()
studio_create(name="…")                                     → project_id
studio_song(action="add", project_id=…, path="C:/…/song.mp3")
    → song_asset_id, analysis (bpm, grid_s, first_downbeat_s, duration_s), separation (running)
studio_song(asset_id=song, action="separation")             bis status == "done"
Charakterkarten und Startbilder (guide('images')), mit view_asset prüfen
studio_command(project_id, "scene.add", {"lane": "video", "kind": "video",
    "model_id": "ltx25-distilled-nvfp4", "title": "3 ♪ Nah", "prompt": "…",
    "start_s": 5.333, "duration_s": 4.0,
    "params": {"image_asset_id": "…", "song_sync": true}})      Gesang, Mund sichtbar
    … "song_sync": "backing"                                    Band, Tanz, Action
studio_estimate(project_id)                                  dem Nutzer die Zeit sagen
studio_generate(project_id, wait=False), studio_get(project_id) bis fertig
view_asset(take) für jeden Take, take_checks in studio_get
studio_command(project_id, "edit.conform", {})
studio_command(project_id, "edit.song_sync", {})              Lippen und Schläge auf den Song
```

- Szenenanfänge: Die erste Linie des Rasters ist `first_downbeat_s`; beginnt das Video bei Sekunde 0 des Songs, ist
  die erste Szene so viel länger, und jeder spätere Schnitt liegt auf einem ganzen Vielfachen von `grid_s`.
- `edit.song_sync` antwortet je Clip mit dem Versatz in Millisekunden und ob es den Clip gerückt hat (ab 21 ms, bei
  einem Treffer von mindestens 0,8). Ohne `clips` gleicht es jeden Clip an, dessen Einstieg noch vom Übernehmen stammt
  oder den es schon angeglichen hat; ein von Hand gesetzter Einstieg bleibt (`skip: "own_in_point"`),
  `{"clips": [id]}` gleicht ihn trotzdem an. Rückwärts oder mit anderem Tempo laufende Clips bleiben, wie sie sind.
- Eine Szene mit `song_sync` und `audio_from` (gesprochener Satz) wird abgelehnt: ein Ton je Szene.
- `studio_song(asset_id, "analyze")` liefert dieselbe Analyse noch einmal; `"separate"` startet die Trennung allein.
