# Die Modelle in NVAI-open

*English: [../MODELS.md](../MODELS.md)*

Was jedes Modell kann, wie man es anspricht, wie lange es braucht und wo es scheitert. Das gilt für die App, für Claude
Code mit dem MCP-Server `nvai` und für eigene Programme über die REST-API. Gemessen ist alles auf einer RTX 5060 Ti mit
16 GB, wenn nichts anderes dasteht; was vom Hersteller stammt, ist so gekennzeichnet. Die vier Bildmodelle
nebeneinander, mit denselben Prompts und Seeds: [MODEL_COMPARISON.md](../MODEL_COMPARISON.md) (englisch).

- [Bilder](#bilder): Qwen-Image-2512, FLUX 3 Image Klein, Krea 2, MOSS-Image, Kromoss, RealVisXL, MiniMax H3-Image
- [Video](#video): LTX-2.5, MiniMax H3, weitere
- [Ton](#ton), [3D](#3d), [Alte Fotos](#alte-fotos)
- [Zensiert oder unzensiert](#zensiert-oder-unzensiert), [Auf dem Mac](#auf-dem-mac), [Für Programme](#für-programme)

## Auf einen Blick

| | **Qwen-Image-2512** | **FLUX 3 Image Klein** | **Krea 2 Turbo** | **MOSS-Image** |
|---|---|---|---|---|
| Modell-ID | `qwen-image-2512-nvfp4` | `flux3-klein-nvfp4` | `krea2-turbo-nvfp4` | `moss-image-sft-int8` |
| Hersteller | Alibaba (Qwen) | Black Forest Labs | Krea.ai | OpenMOSS |
| Schritte / CFG | 50 / 4 | 16 / 1 | 8 / 1 | 50 / 3 |
| Negativprompt | wirkt | wirkungslos | wirkungslos | wirkt |
| Referenzbilder | – | bis zu 10 | 1–2 als Stilvorlage | – |
| Schrift im Bild | buchstabengenau | 3 von 3 fehlerfrei | buchstabengenau | buchstabengenau, am saubersten |
| Zeit je Bild 1024² | ~100 s | ~30 s, 13–16 s bei bekanntem Prompt | ~20 s | ~51 s |
| Lizenz | Apache-2.0 | FLUX Kommunity License: unter 5 Mio. US-$ Umsatz, jedes Bild prüfen | Krea 2 Community License: unter 1 Mio. US-$ Umsatz, jedes Bild prüfen | Apache-2.0 |
| Stark bei | Endassets, Konstruktion, Schrift | Bearbeiten, dieselbe Figur in mehreren Bildern, Layout | Foto-Look, Hände und Gesichter | Plakate, Schilder, Layout |

**Teile mit eigener Lizenz (seit 1.8.3):** Außer dem Modell lädt NVAI-open Teile anderer Hersteller (Text-Encoder,
VAE, LoRA). Unter „Modelle“ zeigt jedes Modell die, deren Lizenz abweicht oder die nicht überall kommerziell sind, und
`list_models` nennt sie als `license_parts`. Hier: FLUX 3 Klein und Krea 2 nehmen Qwen3-VL als Text-Encoder und ein
VAE unter Apache-2.0, freier als das Modell; es entscheidet die Lizenz des Modells. Für kommerzielle Arbeit zählen die
Gemma Terms of Use (Text-Encoder von LTX-2.3 und Stable Audio 3) und die VAEs von Kandinsky (Tencent: nicht in der EU,
in Großbritannien und Südkorea; das Ton-VAE von Kandinsky 6: nicht kommerziell). Der Text-Encoder von LTX-2.5 ist
Gemma 4 (Apache-2.0), alle Teile von Wan 2.2 stehen unter Apache-2.0.

## Welches Modell wofür

| Aufgabe | Modell |
|---|---|
| Endasset: Objekt, Figur, Icon, Szene | **Qwen-Image-2512** |
| Beschriftung, Schilder, Plakate, Layout mit viel Text | **MOSS-Image** oder Qwen-Image-2512 |
| Konstruktion muss stimmen (Befestigungen, Scharniere, Griffe) | **Qwen-Image-2512** |
| Ein Foto mit wenig KI-Look, natürliche Hände und Gesichter | **Krea 2**, Bildausschnitt nennen |
| Einen Teil eines vorhandenen Bildes ändern, den Rest behalten | **FLUX 3** mit dem Bild als Referenz |
| Dieselbe Figur oder dasselbe Objekt in mehreren Bildern | **FLUX 3** mit Referenzbild |
| Mehrere Objekte an festen Positionen | **FLUX 3** mit Bounding-Boxen |
| Startbilder, in denen Richtung und Bauweise stimmen müssen (Fahrzeuge in einer Verfolgung, eine Figur in einem Rahmen) | **MiniMax H3-Image** (in EU, UK, Südkorea und USA eigene Lizenz nötig), die Karten als `<Picture n>` |
| Schnelle Entwürfe | **Jeveration** (8 Entwürfe in ~2,5 s, NVIDIA 16 GB, dann „⇧ Fertigstellen“), FLUX 3 (~8 s), Krea 2 (~11 s) oder `qwen-image-2512-lightning` (~17 s) |
| Nur ein paar Worte Prompt | erst **✨ Prompt ausbauen**, dann jedes Modell |
| Video mit Ton | **LTX-2.5** |
| Video mit Ton für private Projekte, wenn du Zeit hast | **MAGI-2** (nur nicht kommerziell, 134 GB, rund 15 Minuten für 5 s) |
| Instrumentalmusik / Soundeffekte | **Stable Audio 3** / **Stable Audio Open** |
| Sprecherstimme, Dialogzeilen | **Qwen3-TTS** (beschriebene Stimme), **Chatterbox** (Stimme einer echten Person aus einer Aufnahme, Türkisch und 18 weitere Sprachen) |
| 3D-Modell aus einem Bild | **TripoSG** (Form) oder **TRELLIS.2** (mit Texturen) |
| Altes Foto restaurieren oder einfärben | Reiter **„Restaurieren“**: FLUX 3 und SeedVR2 |
| Historisch genaue Fahrzeuge (Panzer IV, Kübelwagen …) | **keins**, siehe [Bekannte Fallen](#bekannte-fallen) |

Ohne `model_id` nimmt NVAI-open das aktive Modell der Art. Jedes Modell startet mit seinen gemessenen Bestwerten, und
ein kurzer Tipp unter der Modellwahl sagt, worauf es ankommt.

---

## Bilder

### Qwen-Image-2512 (`qwen-image-2512-nvfp4`)

20 Mrd. Parameter, in NVFP4 14,9 GB (RTX 50 rechnet das Format in Hardware); Text-Encoder Qwen2.5-VL-7B, zusammen
24,5 GB Download. 50 Schritte, CFG 4, Apache-2.0.

- **Buchstabengenaue Schrift**, so wie sie im Prompt in Anführungszeichen steht.
- **Konstruktion:** Die Seilgriffe einer Kiste liefen durch Bohrungen; die destillierte Lightning-Fassung legte sie ohne
  Halt aufs Holz.
- **Der Negativprompt wirkt.** Leer nimmt NVAI-open den aus Qwens Modellkarte (geringe Auflösung, verformte Hände,
  Wachs- oder KI-Look, verzerrte Schrift).
- **Verfeinern statt neu würfeln:** `image_asset_id` mit `denoise` (0,3 behutsam, 0,5 deutlich), mit jedem Seed außer dem
  des Ausgangsbilds: Zweimal dasselbe Rauschen machte den Himmel körnig. Seit 1.10.0 ändert NVAI-open ihn dann von selbst.
  `hires=True` rechnet einen zweiten Durchgang für Hände, Gesichter und feine Technik.
- **Native Formate geben mehr Detail** (trainiert auf rund 1,76 MP), bei doppelter Zeit:

| Natives Format | Für |
|---|---|
| 1328 × 1328 | Objekte, Icons |
| 1056 × 1584 | stehende Figuren |
| 1584 × 1056 | Fahrzeuge, Szenen |
| 928 × 1664 / 1664 × 928 | Panoramen |

Zeiten: 1024² rund 100 s, 1328² rund 200 s, Lightning (8 Schritte) rund 17 s; der erste Auftrag nach dem Start dauert
15–30 s länger.

Prompt in ganzen englischen Sätzen: erst Medium und Stil, dann das Motiv mit Material, Farbe, Zustand und Konstruktion,
dann Licht und Hintergrund; Schrift wörtlich in Anführungszeichen.

```
Studio product photograph of a weathered wooden ammunition crate. Black stenciled letters on
the front read "MUNITION 7,92". Rope handles pass through drilled holes in the side boards.
Plain light grey background, soft even light.
```

Konstruktion ausschreiben (was nicht dasteht, wird erfunden), genau eine Ansicht nennen, die Herkunft von Personen als
Region plus Merkmale angeben („with pale northern European features“) und Gewichtungsklammern wie `(full body:1.2)`
weglassen: Das ist CLIP-Syntax und wirkt hier nicht.

**INT8 für RTX 20/30/40** (`qwen-image-2512-int8`, 20,6 GB): ab RTX 20 in Hardware gerechnet. Auf der RTX 5060 Ti 119
statt 101 s bei gleicher Qualität; auf einer RTX 4060 mit 8 GB 653 statt 1095 s mit NVFP4.

### FLUX 3 Image Klein (`flux3-klein-nvfp4`)

Black Forest Labs, 5,6 Mrd. Parameter, offizielle NVFP4-Fassung (5,3 GB), Text-Encoder Qwen3-VL-4B und ein
Prompt-Upsampler (Qwen3.5-9B), zusammen 20,2 GB Download. 16 Schritte ohne Guidance. Das Repository ist gesperrt: die
Lizenz auf Hugging Face annehmen und einen Token eintragen ([HUGGINGFACE.md](HUGGINGFACE.md)).

**Der Upsampler.** FLUX 3 ist auf lange Beschreibungen trainiert, die sein eigener Upsampler schreibt, und BFL rät von
der Nutzung ohne ab. Der Upsampler macht deshalb aus deiner Anfrage erst eine Beschreibung mit 100 bis 350 Wörtern,
daraus entsteht das Bild, und die Beschreibung kommt als **`caption`** zurück. Derselbe Prompt gibt immer dieselbe
Beschreibung, ein neuer Seed kostet also nur die Bildzeit. Der Upsampler füllt jede Lücke selbst: Er hängte Soldaten
den Mantel wie ein Cape um und gab ihnen Schnürschuhe. Alles, was stimmen muss, gehört deshalb in den Prompt, der
**Stil zuerst** (ohne plant er ein Foto), und stimmt das Bild nicht, zuerst `caption` lesen statt neu zu würfeln.
`upsample_prompt=False` schaltet ihn ab; das lohnt sich, wenn Bauweise, Anzahl oder Blickrichtung genau stimmen müssen
(er setzte in 4 von 6 Bildern eine zweite Angelschnur dazu, ohne ihn 0 von 2), dann die volle Beschreibung selbst
schreiben.

**Referenzbilder:** `reference_asset_ids` nimmt bis zu zehn Bilder; im Prompt heißen sie „the first image“, „the second
image“ und so weiter. Zum Bearbeiten sagen, was sich ändert und was bleibt:

```
generate_image(
  prompt="Replace the rope handles with forged iron handles bolted to the side boards; "
         "keep everything else unchanged.",
  model_id="flux3-klein-nvfp4",
  reference_asset_ids=["ast_b2e2b512098a"],
)
```

Nur die Griffe änderten sich; Bretter, Schrift und Leisten blieben. Mehrere Referenzen kombinieren Motive („put the
soldier from the first image into the trench from the second image“). Ein einzelnes `image_asset_id` wird zur ersten
Referenz. Referenzen legen den Inhalt fest, nicht die Form: Eine Bauzeichnung macht ein erfundenes Fahrzeug nicht
maßstabsgetreu.

**Platzierung mit Boxen:** eine JSON-Liste anhängen; jede Box ist `[oben, links, unten, rechts]` auf einem Raster von 0
bis 1000.

```
Studio product photograph of three separate weathered wooden ammunition crates standing side
by side on a plain light grey background, soft even light.
[{"id": "crate_1", "bbox": [430, 30, 820, 320], "desc": "a small crate with a hinged lid"},
 {"id": "crate_2", "bbox": [250, 350, 820, 650], "desc": "a tall crate with rope handles"},
 {"id": "crate_3", "bbox": [560, 680, 820, 970], "desc": "a flat, wide crate"}]
```

Alle drei Kisten standen in ihren Boxen. Die ids nicht als `<crate_1>` im Text zitieren: Der Text gilt dann als fertige
Beschreibung und geht am Upsampler vorbei.

**Formate und Zeiten:** Vielfache von 16, bis 2048 × 2048; ein größeres Format gibt mehr Detail (1440² 26 s), einen
zweiten Durchgang gibt es nicht. Neuer Prompt in 1024² rund 30 s, derselbe Prompt mit neuem Seed 13–16 s, vier Bilder
37 s, Bearbeiten mit Referenz rund 45 s.

**INT8 für RTX 20/30/40** (`flux3-klein-int8`, die offizielle Fassung von BFL mit kleinerem Upsampler); laut BFL läuft
sie auf Karten mit 8 GB. Die nicht destillierte **Base**-Fassung (50 Schritte, Negativprompt) brachte keinen sichtbaren
Gewinn.

**Lizenz (FLUX Kommunity License v1.0, keine Rechtsberatung):** Bilder kommerziell nur unter 5 Mio. US-$ Jahresumsatz
samt verbundenen Unternehmen; ein Inhaltsfilter **oder** jedes Bild vor der Veröffentlichung prüfen; KI-Kennzeichnung,
wo das Gesetz sie verlangt; BFL kann die Lizenz per Mitteilung kündigen; die Bilder dürfen kein anderes Bildmodell
trainieren. Keine EU-Sperre. Ohne diese Bedingungen: Qwen-Image-2512.

### Krea 2 Turbo (`krea2-turbo-nvfp4`)

Krea.ai, 12 Mrd. Parameter, 8 Schritte ohne Guidance. Der Text-Encoder ist Byte für Byte der von FLUX 3, der VAE der
von Qwen-Image; ist eines davon installiert, bleiben 7,7 GB zu laden. Die Dateien kommen von Comfy-Org und sind nicht
gesperrt. 1 bis 2 MP; kein Negativprompt, keine Maske, kein zweiter Durchgang.

| Gleicher Prompt und Seed | Qwen-Image-2512 | FLUX 3 | Krea 2 Turbo |
|---|---|---|---|
| Fischer flickt ein Netz, 1024² (mit Laden) | 160 s | 36 s | 41 s |
| Kiste mit Schrift, 1024² | 109 s | 31 s | 21 s |
| Entdeckerin in ganzer Figur, 832 × 1216 | 113 s | 32 s | 20 s |

![Entdeckerin in ganzer Figur, gleicher Prompt und Seed: Qwen-Image-2512, FLUX 3 und Krea 2 Turbo](../images/compare-krea2.jpg)

Das fotografischste der drei: natürliche Hände und Gesichter, Struktur statt glattem KI-Look, Schrift genau. **Den
Bildausschnitt nennen:** Dem Fischer fehlte in 3 von 3 Bildern der Kopf; mit „Medium shot from the waist up, his whole
head and face inside the frame“ war er in 2 von 2 im Bild. Krea 2 ist auf ausführliche Beschreibungen trainiert, ein
paar Worte also erst mit ✨ Prompt ausbauen erweitern. 2 MP (1408²) dauern 37 s.

**Stilvorlage:** Mit der Stil-LoRA von ostris (0,46 GB, unter „Modelle“ → „Zusätze laden“) nimmt Krea 2 ein oder zwei
Bilder in `reference_asset_ids` als Vorlage: Malweise, Farben und Licht kommen aus dem Bild, der Inhalt aus dem Prompt.
Im Prompt nur den Inhalt beschreiben; Licht und Farben kommen aus der Vorlage, auch wo der Prompt anderes sagt, und mit
zwei Vorlagen gewinnt die erste.

![Vorlagen von FLUX 3, Krea 2 ohne und mit Stilvorlage](../images/krea2-style-reference-de.jpg)

| Lauf (1024², ein Leuchtturm im Sturm) | Zeit | Ergebnis |
|---|---|---|
| ohne Vorlage | 24 s | fotografisch, dunkle Sturmwolken |
| Aquarell-Vorlage | 48 s | Aquarell im pastelligen Abendlicht der Vorlage |
| Holzschnitt-Vorlage | 41 s | Holzschnitt in Schwarz, Rot und Creme |

**Lizenz (Krea 2 Community License):** kommerziell nur unter 1 Mio. US-$ Jahresumsatz samt verbundenen Unternehmen; ein
Inhaltsfilter oder jedes Bild von Hand prüfen; KI-Kennzeichnung, wo verlangt; Krea kann mit 30 Tagen Frist kündigen.

**INT8 für RTX 20/30/40** (`krea2-turbo-int8`, 13,5 GB): an einem normalen Anschluss schneller als NVFP4 auf einer
Karte ohne FP4-Einheiten (12–13 statt 25 s).

### MOSS-Image (`moss-image-sft-int8`)

OpenMOSS, 5 Mrd. Parameter in INT8, Apache-2.0: Schrift und Layout ohne Umsatzgrenze. Sein Text-Encoder (Qwen3.5-9B)
baut kurze Prompts selbst zur vollen Beschreibung aus, die als `caption` zurückkommt (`upsample_prompt=False` schaltet
das ab); laut OpenMOSS legt ein JSON mit „summary“ und „items“ das Layout fest. 50 Schritte, cfg 3: 51 s je Bild mit
1 MP, das erste Ausbauen rund 11 s mehr. Die Schrift war in jedem Bild buchstabengenau; die Seilgriffe der Kiste liefen
mit 50 Schritten in 3 von 3 Bildern durch Bohrungen, mit 25 in 2 von 3. Beschreiben, wie das fertige Bild aussieht,
die Schrift in Anführungszeichen mit Ort und Schriftart. Nur Text zu Bild, keine Referenzen oder Maske; eine
vorhandene Figur kam als andere Person heraus.

![MOSS-Image: Plakat mit Schrift, Kiste mit 25 und mit 50 Schritten](../images/moss-image-de.jpg)

### Kromoss (`kromoss-int8`, seit 1.10.0)

MOSS-Image, vollständig nachtrainiert von lodestones, wo auch Chroma entstanden ist; Apache-2.0. Bauweise, Text-Encoder
und VAE sind die von MOSS-Image, mit ihm installiert fehlen nur 5,4 GB. `kromoss-bf16` ist die Fassung für Radeons.
Trainiert mit 1024 Pixeln: 1 MP nehmen, nicht die 2 MP von MOSS-Image. 50 Schritte, cfg 3: rund 45 s je Bild. Getestet
mit einem Tischler am Hobel, je zwei Seeds, gegen MOSS-Image: Kromoss ließ den Kopf wie verlangt ganz im Bild,
MOSS-Image schnitt ihn beide Male oben an; Hände und Werkzeug gelangen MOSS-Image besser. Eine Bilderbuchzeichnung kam
als echte Tusche mit Aquarell heraus. Sonst wie bei MOSS-Image: das fertige Bild beschreiben, `upsample_prompt=False`,
wenn der Prompt wörtlich gelten soll, nur Text zu Bild. Ohne eigenen Negativprompt gilt der von MOSS-Image, und der
enthält „nsfw“.

### RealVisXL V5.0 (`realvisxl-v5`, seit 1.10.0)

SDXL-Feintuning von SG161222 für Fotos von Menschen: 6,5 GB, läuft auf jeder Karte ab 8 GB, auch über Vulkan auf älteren
Radeons, GeForce GTX und Intel Arc. Mit „photo of …“ beginnen, dann Person, Kleidung, Ort, Licht und Objektiv, unter rund
55 Wörtern. LoRAs für SDXL, Startbild, Maske, Erweitern und der zweite Durchgang gehen. Die vorgewählten 50 Schritte
lohnen sich; derselbe Prompt (ein alter Fischer flickt ein Netz, 832 × 1216) mit je drei Seeds:

| Schritte | Zeit (RTX 5060 Ti) | Hände |
|---|---|---|
| **50, DPM++ 2M Karras** (vorgewählt) | 21 s, über Vulkan 38 s | sauber in 3 von 3 |
| 28, DPM++ 2M Karras | 13 s | eine verformt in 1 von 3 |
| 30, DPM++ SDE Karras | 28 s | sauber in 3 von 3 |

### Jeveration (`jeveration`, seit 1.2.0)

Kein Diffusionsmodell: Ein eingefrorenes Qwen3.5-4B mit Adaptern schreibt alle 128 Bild-Token in einem Durchlauf, ein
Decoder macht daraus 512 × 512 Pixel (National University of Singapore, Apache-2.0). Acht Entwürfe in rund 2,5 s, 135
bis 170 ms je Bild auf einer RTX 5060 Ti; Anordnung und Licht gelingen, Schrift nicht, Konstruktion und Gesichter bleiben
grob. Unter den Ergebnissen gibt „⇧ Fertigstellen“ den gewählten Entwurf als Startbild an Qwen-Image-2512
(Änderungsgrad 0,55, Wuli-Turbo-LoRA, 4 Schritte, rund 22 s): Anordnung und Licht blieben, der Blickwinkel in 4 von 6
Bildern, „SUPPLIES“ stand in 5 von 6 richtig. Nur Text zu Bild in 512 × 512, keine Referenzen, Maske oder LoRAs.
Windows mit NVIDIA ab RTX 30 und 16 GB (rund 9 bis 10 GB belegt); 17,9 GB Download. Messungen und der Test davor:
[JEVERATION.md](JEVERATION.md).

```json
POST /api/generate/image
{"model_id": "jeveration", "prompt": "Photograph of a weathered wooden supply crate …", "batch_size": 8}

POST /api/generate/image
{"model_id": "qwen-image-2512-nvfp4", "prompt": "<derselbe Prompt>", "image_asset_id": "<Entwurf>", "denoise": 0.55,
 "width": 1024, "height": 1024, "steps": 4, "cfg": 1,
 "loras": [{"model_id": "lora-qwen-image-2512-turbo-lora-wuli-qwen-image-2512-turbo-lora-4steps-v3.0-bf16", "strength": 1.0}]}
```

### MiniMax H3-Image (`minimax-h3-image-nvfp4`, seit 1.9.2)

> **⚠️ Ohne eigene Lizenz von MiniMax in der EU, in Großbritannien, Südkorea und den USA nicht erlaubt.** Wie beim
> Videomodell schließt die MiniMax H3 Image Community License diese Gebiete aus, auch für private Nutzung und die
> Bilder; ohne eine solche Lizenz die Bilder nicht veröffentlichen. Das Bildmodell hat ein eigenes Antragsformular (Konto
> bei MiniMax nötig): <https://platform.minimax.io/console/license>. Die App markiert das Modell und jedes Ergebnis rot,
> bis unter „Modelle“ der Haken „Genehmigung erworben“ gesetzt ist. NVAI-open filtert nichts.

Das Bildmodell aus dem H3-Video (MiniMax, 33 Mrd. Parameter; eingebaut ist die beschnittene NVFP4-Fassung von
Comfy-Org, 12,5 GB, für RTX 50; der Text-Encoder mit 15,7 GB ist dieselbe Datei wie beim H3-Video). Text zu Bild und
neue Bilder aus bis zu 16 Referenzbildern, im Prompt `<Picture 1>`, `<Picture 2>` …; 6 Schritte, CFG 1, euler/simple,
der Negativprompt wirkt nicht; Graph nach den ComfyUI-Vorlagen ohne Prompt-Ausbauer. Arbeitsbereich laut Vorlage 4 bis
20 MP (am besten um 16 MP); NVAI-open nimmt dafür bis 6272 Pixel je Seite (andere Modelle 2560). Es rechnet ein Bild je
Durchgang: `batch_size` geht, die Bilder entstehen nacheinander aus derselben Bedingung.

Gemessen auf einer RTX 5060 Ti mit 16 GB gegen FLUX 3 Klein an zwei Startbildern eines Musikvideos (dieselben vier
Referenzen, Prompts und Seeds, je zwei Bilder): Fahrtrichtung (ein Truck folgt einem Pickup) und Bauweise (ein Gitarrist
mit Gurtgeschirr in einem Stahlrahmen) stimmten in 8 von 8 Bildern, bei FLUX 3 in 1 von 4; Figuren und Haltung trafen
beide, das Gesicht FLUX 3 eine Spur genauer. Farben und Kontrast fallen kräftiger aus, mit Schärfesäumen, auch in 8 MP.
Zwei Bilder brauchten in 1920 × 1088 149–165 s (FLUX 3: 116–119 s), in 2560 × 1440 etwa gleich lang: Rund 7 GB weichen
ohnehin in den geteilten Speicher aus, weil Text-Encoder und Modell zusammen nicht in 16 GB passen.

![Dasselbe Startbild mit vier Referenzen, Prompt und Seed: Mit FLUX 3 Klein fährt der rote Laster dem Pickup in beiden Bildern entgegen, mit MiniMax H3-Image folgt er ihm in beiden](../images/h3-image-direction-de.jpg)

**Character-Swap-LoRA** (`minimax-h3-image-character-swap-v1`, von akatz-ai, 155 MB): `<Picture 1>` ist die Szene,
`<Picture 2>` die Figur; Stärke 1,0, rund 1 MP im Seitenverhältnis der Szene. Im Test ersetzte sie einen Gitarristen
durch eine andere Figur aus einer Karte: Gesicht, Maske und Rüstung kamen aus der Karte, Haltung, Gitarre, Fahrzeug,
Licht und Kamerawinkel blieben (zwei Bilder in rund 90 s bei 1344 × 768). Laut ihrer Karte nur mit der INT8-Fassung
getestet; mit NVFP4 lief sie.

```json
POST /api/generate/image
{"model_id": "minimax-h3-image-nvfp4", "width": 2880, "height": 1632, "batch_size": 2,
 "reference_asset_ids": ["<pickup>", "<drummer>"],
 "prompt": "A cinematic film still in harsh afternoon sunlight: the faded blue pickup from <Picture 1> races towards the camera across orange desert sand; on its cargo bed the man from <Picture 2> plays the drums …"}

POST /api/generate/image
{"model_id": "minimax-h3-image-nvfp4", "width": 1344, "height": 768,
 "reference_asset_ids": ["<scene>", "<character>"],
 "loras": [{"model_id": "minimax-h3-image-character-swap-v1", "strength": 1.0}],
 "prompt": "Replace the man on the front bumper in <Picture 1> with the character from <Picture 2>. Keep his position, his pose and the guitar in his hands. Preserve the background and everything else in the scene."}
```

### Füllen und erweitern

- **Füllen** (`mask_asset_id`, weiß = neu, schwarz = behalten, mit `image_asset_id` und `denoise=1.0`): Qwen-Image-2512
  machte aus „MUNITION 7,92“ auf einer Kiste „FLAK 88“ in derselben Schablonenschrift; außerhalb der Maske blieb das
  Bild, wie es war. FLUX 3 füllt über eine Referenz: NVAI-open graut den Bereich, FLUX malt ihn, und nur der Bereich
  kommt deckungsgleich zurück. Gut zum Entfernen und Hinzufügen (Kisten weg, eine Möwe dazu, 60–70 s). Um Vorhandenes
  umzuschreiben, etwa ein Schild, stattdessen mit Referenz bearbeiten.
- **Füllen in der App** (seit 1.9.2): Generieren → Bild → „Fläche füllen (Rechteck)“, Ausgangsbild wählen und ein oder
  mehrere Rechtecke darauf ziehen. Mit FLUX 3 geht eine Figur aus den Karten des Projekts als weitere Referenz mit
  („the man from the second image …“): Ein falscher Gitarrist in einem fertigen Startbild wurde durch den der Karte
  ersetzt, samt Gesicht und Bemalung, der Rest des Bildes pixelgleich. Platz für das Neue lassen: Eine stehende
  Person braucht Luft über dem Kopf, ein knappes Rechteck schnitt ihn ab. Die eingesetzte Fläche wird an die Farben
  ringsum angeglichen (im Test wich der neu gemalte Himmel ohne das im Mittel 5,6 Stufen ab, mit 1,7).
- **Erweitern** (`outpaint=[links, oben, rechts, unten]` in Pixeln): FLUX 3 nehmen. Es setzt die Szene auf einem grauen
  Rand fort; weil es das Bild nie genau an derselben Stelle zurückgibt (mit Rand rundum zoomte es um 25–42 %),
  erweitert NVAI-open eine Achse nach der anderen, misst den Versatz, schiebt zurück und setzt das Original pixelgenau
  ein. Qwen-Image-2512 erweitert über eine Maske, malte den Rand aber als eigene Szene mit harter Kante. Mit
  `outpaint_fit=[breite, höhe]` (seit 1.11.0) kommt das Bild vorher auf diese Größe: So wird aus einem Hochkantfoto ein
  breites Bild in genau dem Format, das du brauchst. Im Studio macht das „⤢ Erweitern“ für das Format des Projekts
  ([Anleitung](STUDIO.md#ein-bild-erweitern)).

### Aufbau nach Vorlage

Seit 1.11.0 kann ein Bild vorgeben, wo etwas steht, während der Prompt sagt, was es ist: die Haltung einer Person, den
Umriss eines Fahrzeugs, die Anordnung aus deiner Skizze oder eine Tiefenkarte aus Blender. Unter Generieren → Bild den
Haken **Aufbau nach Vorlage** setzen, oder im Studio den gleichnamigen Abschnitt an einem Standbild oder Startbild öffnen.

| Art | Vorlage | Gut für |
|---|---|---|
| Umrisse (`canny`) | Foto oder Zeichnung | Fahrzeuge, Gebäude, Gegenstände: Form, Lage und Größe |
| Haltung (`pose`) | Foto mit Personen | nur die Haltung, samt Händen und Blickrichtung |
| Skizze (`sketch`) | dunkle Striche auf hellem Grund | die eigene Idee, grob genügt |
| Fertige Vorlage (`none`) | Tiefenkarte (nah = hell), weiße Linien auf Schwarz, Strichfiguren, ein Graubild | in Blender gestellte Szenen |

Es geht mit Qwen-Image-2512 und seinem Zusatz **Qwen-Image-2512 ControlNet** (Alibaba PAI, Apache-2.0, 3,5 GB; „Haltung“
braucht dazu SDPose, 2 GB, das du schon hast, wenn du „Im Video tauschen“ nutzt). NVAI-open wechselt von selbst auf
dieses Modell. „Wie streng“ steht je Art auf dem gemessenen Wert: 50 % bei einer Skizze, sonst 80 %. Eine Skizze mit 80 %
folgt jedem Strich, das Bild wirkt dann aber flach und ausgeschnitten; unter 40 % verrutscht etwas. Schreib einen genauen
Prompt. Eine RTX 5060 Ti braucht für 1216 × 832 rund zwei Minuten, etwa 40 % mehr als ohne Vorlage.
Qwen-Image-2512 nimmt keine Referenzbilder, eine Charakterkarte kennt es deshalb nur aus ihrer Beschreibung: Für das
genaue Gesicht setzt du die Person danach mit FLUX 3 ein („Fläche füllen“ mit der Karte).

```jsonc
// POST /api/generate/image
{"model_id": "qwen-image-2512-nvfp4", "width": 1584, "height": 1056,
 "controlnet_image_asset_id": "<Skizze oder Foto>", "controlnet_preprocess": "sketch",
 "prompt": "A photograph of a red delivery van seen from the side, parked in front of a brick warehouse at noon …"}
```

### Prompt ausbauen

**✨ Prompt ausbauen** (MCP `expand_prompt`, REST `POST /api/prompt/expand`) schreibt aus ein paar Worten in jeder
Sprache die volle Beschreibung. Es geht in jedem Reiter: Bilder, Video (Bewegung, Kamera, Ort, Licht; bei LTX-2.5 auch
der Ton; mit Startbild nur die Bewegung), mehrere Einstellungen, Soundeffekte, Musik für Stable Audio 3 und 3D. Mit „a
medieval blacksmith“ malte Qwen-Image-2512 einen Krieger in Lederrüstung, mit dem ausgebauten Text eine Schmiede mit
Amboss, Zange und Funken. Dem Schmied gab es dabei einen Helm: den Text lesen und streichen, was nicht passt.

Bilder, Ton und 3D schreibt der Upsampler von FLUX 3 (13–16 s, FLUX 3 muss geladen sein). Videos schreibt seit 1.9.16 ein
unverändertes Sprachmodell in 2 bis 7 s: Qwen3.5-9B, das mit MOSS-Image kommt, sonst Qwen3-VL-4B aus FLUX 3 und Krea 2.
Der Upsampler beschreibt auch dort ein Standbild in rund 200 Wörtern, und beim Kürzen fiel die Handlung weg. Eine **Szene
im Studio** bekommt einen Text für Startbild und Clip (`target: "scene"`): erst was zu sehen ist, dann „Then …“ für das,
was später geschieht, die Kamera und der Ton. Gesprochenes in Anführungszeichen bleibt wörtlich und in seiner Sprache,
und niemand bekommt Worte, die du nicht geschrieben hast.

![Qwen-Image-2512 mit „a medieval blacksmith“ und mit ausgebautem Prompt](../images/expand-prompt.jpg)

### Weitere Modelle: die Suche und eigene Dateien

**„Modelle“ → „Modelle und LoRAs suchen“** sucht auf Hugging Face. NVAI-open liest den Kopf der besten Datei jedes
Treffers (ein paar Kilobyte) und stellt voran, was hier läuft, mit Größe und Lizenz; der Rest ist eingeklappt, mit dem
Grund. Ein Name, ein `owner/repo` oder die Adresse einer Hugging-Face-Seite genügen.

**„Modelle“ → „Eigene Dateien einbinden“** nimmt Modelle und LoRAs auf, die schon auf diesem Rechner liegen, etwa die von
ComfyUI: Ordner wählen, NVAI-open sagt zu jeder Datei, was sie ist, ein Klick bindet sie ein. Die Dateien bleiben, wo sie
sind, nichts wird kopiert, verschoben oder gelöscht; „Aus der Liste“ entfernt nur den Eintrag.

Das läuft:

- **Ein Diffusionsmodell für sich** (eine Feinabstimmung oder ein Merge). NVAI-open vergleicht seinen Aufbau mit dem
  Katalog und rechnet es wie das gleich gebaute Katalogmodell, mit dessen Text-Encoder, VAE und Einstellungen; Fehlendes
  lädt es dazu. Das gilt für Qwen-Image, FLUX 3, Krea 2, MOSS-Image, Z-Image, Chroma, Wan 2.1 und 2.2 und LTX-2.5.
- **Ganze Checkpoints von SDXL und SD 1.5** (Pony, Illustrious, Juggernaut …).
- **LoRAs** für jedes Modell, das welche nimmt, auch für FLUX 3, Krea 2 und MOSS-Image.
- **Wan 2.2 A14B** als Paar: Die zweite Datei (High und Low Noise) findet NVAI-open am Namen.

Das läuft nicht: GGUF-Dateien (die kommen nur aus dem Katalog), die Ordner von diffusers, geteilte Dateien und Aufbauten,
für die der Katalog kein Modell hat.

Zwei Dinge auf der Seite des Modells nachsehen: **Schritte und CFG** (sie kommen vom Katalogmodell; steht „4steps“ oder
„lightning“ im Namen, gelten dessen eigene, für eine „raw“- oder „base“-Fassung die Werte von ihrer Seite eintragen) und
die **Lizenz**: Eine Feinabstimmung bleibt an die Lizenz des Modells gebunden, aus dem sie entstand.

Eine eingebundene Datei rechnet auch auf einem [gemieteten Server](REMOTE_GPU.md); „Auf den Server laden“ an ihrer Karte
kopiert sie dorthin.

### Eigene LoRAs

Eine selbst trainierte LoRA (ai-toolkit, kohya_ss, OneTrainer, musubi-tuner …) oder eine von anderswo: „Modelle“ →
„Eigene Dateien einbinden“. NVAI-open liest zuerst den Dateikopf, zeigt, zu welchen Modellen die LoRA passt, und lässt die
Zuordnung später ändern. Welche Modelle LoRAs nehmen, die Schritte, die getesteten LoRAs und die REST-Aufrufe:
[LORAS.md](LORAS.md).

### Deine Hardware

Unter „Modelle“ zeigt **Deine Hardware**, auf welcher Grafikkarte NVAI-open rechnet, wie sie rechnet (NVFP4 auf RTX 50,
INT8 auf älteren NVIDIA-Karten und den meisten Radeons, FP8 oder bf16 auf einer Radeon RX 9000 mit 16 GB, Vulkan auf
älteren Karten) und wie schnell sie ungefähr ist, verglichen mit der RTX 5060 Ti 16 GB, auf der alle Zeiten gemessen sind. Jedes Modell zeigt dann die typische Zeit für einen Auftrag auf deiner
Karte, ebenso die Modellwahl im Reiter Generieren und der Assistent im Studio.

![Unter „Modelle“: deine Grafikkarte aus dem Hardware-Katalog und die Zeit für einen Auftrag an jedem Modell](../images/models-hardware-de.jpg)

Dahinter steht ein Hardware-Katalog mit 176 Grafikkarten und Chips: NVIDIA GTX 900 bis RTX 50 samt Laptops und
Workstation-Karten, AMD Radeon RX 5000 bis 9000 sowie Apple M1 bis M6, jeweils mit Speicher, Bandbreite und dichtem
Rechendurchsatz je Genauigkeit, mit Quellen (`server/nvai/hardware.json`). Die Geschwindigkeit ist eine Schätzung aus
diesen Werten: Eine RTX 50 wird am FP4-Durchsatz gemessen, eine RTX 20, 30 oder 40 am INT8-Durchsatz, eine Radeon an FP8
oder INT8 mit Abschlag für ROCm. Auf derselben Karte rechnet INT8 fast so schnell wie NVFP4 (an vier Modellen gemessen,
rund ein Zehntel langsamer). Karten, die nicht im Katalog stehen, bekommen einen vorsichtigen Wert für ihre Bauart.
Sobald du ein paar Aufträge gerechnet hast, nimmt der Assistent deine echten Zeiten.

**Ältere Radeons und Intel-Karten** (RX 5000, Vega, Polaris, Intel Arc) rechnen seit 0.5.35 über Vulkan: FLUX.2 Klein
4B, Z-Image Turbo, FLUX 3 Image Klein (alle drei als GGUF) und SDXL-Modelle für Bilder, LTX-2.5 mit Ton (GGUF, ab
32 GB Arbeitsspeicher), Wan 2.1 T2V 1.3B und Wan 2.2 TI2V 5B (Startbild) für Video, Stable Audio 3 (Vulkan) für Ton und Qwen3-TTS für die Stimme; Generieren und Studio
wählen sie von selbst. Wie viel Grafikspeicher sie nehmen dürfen, richtet sich nach dem freien Speicher der Karte,
seit 1.9.15 einstellbar ([KARTEN.md](KARTEN.md#grafikspeicher-über-vulkan)). Auf der RTX 5060 Ti mit dem Speicher einer 8-GB-Karte und ohne ihre Matrix-Einheiten,
wie bei einer RX 5700 XT: SDXL 1024² mit 28 Schritten in 57 s (CUDA 16 s, DirectML bis 0.5.34: 83 s), 30 s Musik in
8 s. Einzelheiten: [DIRECTML.md](DIRECTML.md). Auf der RX 5000 und RX 6500/6400 lässt sich seit 0.5.38 stattdessen
ComfyUI mit ROCm wählen (experimentell, [INSTALL.md](INSTALL.md#amd-radeon-und-mehrere-grafikkarten-experimentell));
dann gelten die Empfehlungen der übrigen Radeons. Radeons mit ROCm und 8 GB (RX 6600, RX 7600 und ähnliche) bekommen
zusätzlich die GGUF-Modelle, weil die INT8-Fassungen nicht in ihren Speicher passen; diese wenigen rechnen über Vulkan.

Auf diesen Karten ist die Zeit an jedem Modell grob geschätzt: die Messung der Kartenklasse aus
[KARTEN.md](KARTEN.md), umgerechnet mit der Rechenleistung der Karte (eine RX 580 rund 3,8-mal, eine RX 5700 XT rund
2,4-mal die gemessene Zeit). Nach zwei eigenen Läufen zählen deine echten Zeiten.

### Gleiche Konfiguration, neuer Prozessor und PCIe 5.0

Am 31. Dezember 2026 bekam unser Testrechner ein neues Board und einen neuen Prozessor. Grafikkarte, Treiber, ComfyUI 0.50, Modelle,
Einstellungen und Seeds blieben gleich, und beide Spalten liefen mit demselben Programmstand (dem nach 1.15.0).

| Minuten je Auftrag, RTX 5060 Ti 16 GB allein | Ryzen 7 5700X, PCIe 4.0 | Core i7-14700K, PCIe 5.0 | gespart |
|---|---|---|---|
| LTX-2.5, 1920 × 1088 mit DFR, 5 s: erster Clip samt Laden | 3:57 | 3:41 | 7 % |
| LTX-2.5, ebenso: jeder weitere Clip | 3:24 | 3:08 | 8 % |
| LTX-2.5, ebenso mit Startbild, samt Laden | 4:06 | 3:32 | 14 % |
| LTX-2.5, ebenso mit „Schnell dekodieren“, samt Laden | 3:07 | 2:52 | 8 % |
| LTX-2.5, 1280 × 704, 5 s | 1:16 | 1:03 | 17 % |
| LTX-2.5, 1280 × 704, 5 s, „Schnell dekodieren“ | 0:56 | 0:54 | 3 % |
| MiniMax H3 „Bestes Bild“, 1920 × 1056, 5,2 s, samt Laden | 5:55 | 5:37 | 5 % |
| MAGI-2, 1920 × 1088, 2 s, samt Laden | 6:56 | 6:49 | 2 % |
| Im Video tauschen, 1920 × 1088, 5 s | 6:57 | 6:11 | 11 % |
| Gesicht nachrechnen, 1920 × 1088, 5 s | 2:18 | 2:04 | 11 % |

- **Zur Karte:** 22 bis 23 statt 14 GB/s (gemessen, jeweils acht Leitungen). Arbeitsspeicher: 64 GB DDR4, vorher 3600, jetzt 3200.
- **Was es bringt:** 2 bis 17 % weniger Zeit, am meisten bei LTX-2.5 in 1280 × 704 und mit Startbild, am wenigsten bei MAGI-2. Board, Prozessor und Gehäuse wurden zusammen getauscht, und im neuen Gehäuse lief die Karte kühler (78 bis 80 statt 84 °C in einer Reihe aus Clips); welchen Anteil was hat, zeigen diese Läufe deshalb nicht. Jede Zeile ist ein Lauf, die Reihe aus Clips drei.
- Alle anderen Zeiten auf dieser Seite stammen vom ersten Rechner.

### Einrichtungsassistent (seit 1.5.0)

**„Einrichten …“** im Klappmenü der Speicher-Anzeige oben (auf den Balken klicken, unter dem Rechenweg) öffnet den
Einrichtungsassistenten; nach einem Update öffnet er sich einmal von selbst. Er arbeitet nach festen Regeln, ohne KI-Modell, in drei Schritten:

1. **Dein Rechner:** System, Prozessor, Arbeitsspeicher, Grafikkarte mit Treiber, PyTorch und das Laufwerk des
   Modellordners. Er liest ein Stück des größten Modells am Windows-Cache vorbei und warnt, wenn das Laufwerk langsam
   ist (unter 200 MB/s, ein USB-Laufwerk oder eine Festplatte) oder fast voll (unter 80 GB), mit einer schnelleren
   internen SSD als Vorschlag, wenn es eine gibt. Gemessen hier: rund 5400 MB/s auf einer NVMe-SSD, rund 545 MB/s auf einer
   SATA-SSD. Mit zwei Grafikkarten fragt er zuerst, ob beide zusammen getestet werden sollen: Die eine malt ein Bild, und
   gleichzeitig spricht die andere einen Satz.
2. **Einrichten:** je Aufgabe (Video mit Ton, Startbilder, Bilder, Musik, Geräusche, Sprecherstimme, alte Fotos) das
   Modell für diese Karte, mit Größe und typischer Zeit. *Automatisch* nimmt die empfohlenen, *Selbst wählen* bietet die
   Alternativen an. Bräuchte die erste Wahl auf dieser Karte mehr als fünf Minuten je Bild, nimmt er stattdessen das
   schnellste empfohlene. Die Downloads laufen im Hintergrund; die Modelle sind ausgewählt, sobald sie da sind.
3. **Testen und loslegen:** ein Testbild zeigt, dass alles läuft und wie lange es neben der Schätzung gedauert hat.

![Der Einrichtungsassistent: der Rechner mit gemessenem Modell-Laufwerk, danach die Modelle je Aufgabe](../images/setup-assistant-de.jpg)

REST: `GET /api/setup` (`?analyze=false` ohne Prüfung), `PUT /api/setup {mode, tasks}`; MCP: `system_check`.

### NVFP4 oder INT8

Nur RTX 50 rechnet NVFP4 in Hardware; RTX 20, 30 und 40 rechnen INT8. NVAI-open markiert die passende Fassung als
`recommended` und erklärt andere in `gpu_note`. Ein Modell, das größer ist als der Grafikspeicher, läuft trotzdem, weil
ComfyUI Teile aus dem Arbeitsspeicher nachlädt: an einem normalen Anschluss kostete das wenig (Krea 2 INT8 mit 8 GB
13,0 statt 12,2 s). Nur an einem langsamen Anschluss wie einem Riser (PCIe 3.0 x4) lag NVFP4 vorn, wo nur es in den
Speicher passte.

| Erstes / nächstes Bild, 1024² | Krea 2 NVFP4 | Krea 2 INT8 | Qwen NVFP4 | Qwen INT8 |
|---|---|---|---|---|
| ohne FP4-Einheiten, 16 GB, PCIe 4.0 x8 | 29,8 / 25,0 s | 17,5 / 12,2 s | 226,9 / 214,0 s | 127,2 / 118,6 s |
| RTX 4060, 8 GB, Riser | 46 s | 193 / 82 s | 1095 s | 653 s |

**INT8-Attention für Bilder (seit 1.6.0, ein Schalter):** Im Klappmenü der Speicher-Anzeige oben rechnet „INT8-Attention
auch für Bilder“ die Attention von Qwen-Image-2512, FLUX 3 Klein und Krea 2 in INT8, wie es LTX-2.5 und Wan schon tun.
Gemessen auf der RTX 5060 Ti mit 1.16.0, 1024 × 1024, warm: Qwen 50 Schritte 46 statt 53 s, FLUX 3 12 % und Krea 2
5 % weniger Zeit. Bei gleichem Seed entsteht ein anderes Bild (die Schrift stimmte in allen acht Bildern mit Schrift,
ein Seilgriff saß falsch), deshalb ist er aus. Er erscheint auf NVIDIA ab RTX 20 und auf Radeons mit eingeschaltetem
RDNA-Schalter.

---

## Video

### LTX-2.5

`ltx25-distilled-nvfp4` (RTX 50) bzw. `-int8`: Bild und Ton in einem Durchgang, MP4 mit 24 fps. LTX-2.x Community
License ([Text](https://github.com/Lightricks/LTX-2/blob/main/LICENSE-2_x)): kostenlos unter 10 Mio. US-$ Jahresumsatz, verbundene Unternehmen zählen mit; Veröffentlichtes als KI-erzeugt kennzeichnen;
das Repository ist gesperrt. Formate in Vielfachen von 64 (1280 × 704,
1920 × 1088), Längen 8n+1 Bilder (97 = 4 s, 121 = 5 s), bis 20 s. Mit 16 GB einen Clip in 1920 × 832 höchstens 6 s lang
machen; längere Szenen entstehen aus mehreren Clips.

**W4A8 (`ltx25-distilled-w4a8`, seit 1.8.0):** Transformer und Text-Encoder mit 4-Bit-Gewichten, gerechnet mit
INT8-Kernen (quantisiert von neuregex in ComfyUIs eigenem Format, gleiche Lizenz): 12,5 statt 21,5 GB und 10,6 statt
15,4 GB, insgesamt 26,5 GB Download. Gemessen auf einer RTX 5060 Ti (5 s aus Text, INT8-Attention): so schnell wie NVFP4
(720p 60 statt 62 s, der erste Auftrag 88 statt 96 s; 1080p 170 statt 172 s), ein gleichwertiges Bild (eine Szene,
Gesichter sauber, etwas schärfer) und im ersten Auftrag höchstens 11,3 statt 15,8 GB Arbeitsspeicher. NVAI-open empfiehlt
sie auf RTX-30- und RTX-40-Karten, deren Grafikspeicher den INT8-Transformer nicht fasst (bis 16 GB; laut Messung von
neuregex auf einer auf 16 GB begrenzten L40S 70 statt 232 s mit den INT8-Dateien). Mit 24 GB bleibt INT8, ebenso auf
RTX 20 (sie entpackte W4A8 Schicht für Schicht), auf RTX 50 NVFP4.

![LTX-2.5, derselbe Prompt und Seed in 1920 × 1088, Bild 60: NVFP4 in 172 s und W4A8 in 170 s, beide mit der Bäckerin, dem Dampf und dem Kunden](../images/ltx-w4a8-de.jpg)

| Weg | Parameter | Gemessen |
|---|---|---|
| Text zu Video | – | 5 s in 1280 × 704 in 36 s, 1920 × 1088 in rund 81 s |
| Startbild | `image_asset_id` | 5 s in 1280 × 704 in 41 s |
| Start- und Endbild | `end_image_asset_id` | 5 s in 1280 × 704 in 55 s, 5 s in 1920 × 1088 in rund 115 s; erstes und letztes Bild treffen die zwei Bilder |
| Schleife | `loop=True` | 4 s in 1280 × 704 in 40 s, 5 s in 1920 × 1088 in 111 s; nur mit ruhiger Kamera, sonst zerfallen die letzten Bilder |
| Vorgegebener Ton | `audio_asset_id` | 20 s Blasmusik → ein Clip von 20 s in 1024 × 576 in 270 s, der Ton unverändert. LTX-2.5 bewegt die Lippen 0,09 bis 0,25 s zu früh; seit 1.11.0 wird das ausgeglichen (`lip_delay_ms`) |
| Mehrere Einstellungen | `expand_prompt(target="video_multishot")` | 8 s in 1280 × 704 in 113 s, zwei Einstellungen mit sauberem Schnitt, dieselbe Person |
| Verlängern | `extend_asset_id` | 5 s + 4 s in 1920 × 1088 in 212 s, keine sichtbare Naht |
| Anschluss | `chain_asset_id` | der neue Clip übernimmt die letzte Sekunde des angegebenen und setzt dessen Bewegung fort |
| Länge automatisch | `auto_duration=True` | eine Tür, die langsam aufgeht: 3 s |
| Layout to Render (seit 0.5.36) | `guide_asset_id` | eine graue Blocking-Animation, 57 Bilder in 1280 × 704, in 101 s |
| Schnellere Attention (vorgewählt) | `int8_attention` | NVIDIA ab RTX 20: 1080p 5 s in 168 statt 209 s, DFR mit Startbild 300 statt 404 s, 720p 5 s in 76 statt 93 s, Schleife 78 statt 94 s; dieselben Gesichter, gleich scharf |
| Spark, Sparse Attention (vorgewählt seit 1.14.0) | `sparse_attention`, `"off"` rechnet ohne | Ab RTX 30, 1080p mit DFR: 5 s in 107 statt 140 s, 8 s in 172 s, 15 s in 375 s. Je länger der Clip, desto mehr spart es; seit 1.16.0 auch mit Endbild, Schleife und 48 B/s |
| Eigene Rechenkerne (Triton, vorgewählt) | `own_kernels`, `false` rechnet ohne sie (seit 1.19.0) | Schritte und Dekodieren, ab RTX 30: 5 s in 1080p mit DFR in 107 statt 188 s, [so genau wie ComfyUIs Weg](TEMPO.md). Das Ergebnis nennt sie in `meta.own_kernels`. Dasselbe Feld gilt für Qwen-Image, FLUX 3 und Krea 2 (`features.own_kernels`) |
| Nahtloses Dekodieren (seit 1.6.1) | automatisch | ComfyUIs gekacheltes Dekodieren gab dem Decoder von LTX-2.5 je Block von 64 Bildern neues Rauschen: In einem 5-s-Clip waren die Bilder bei 2,3 und 4,7 s eine Überlagerung zweier Fassungen, ein Viertel weniger scharf, und danach änderte sich das Gesicht. NVAI-opens eigener Knoten dekodiert den Clip zeitlich in einem Stück, seit 1.16.0 mit eigenen Rechenkernen: 5 s in 1080p in 23 statt 69 s auf NVIDIA-Karten ab der RTX 30 ([wie](TEMPO.md#der-decoder-von-ltx-25)). Seine Kacheln überlappen um 128 Pixel und lassen den äußeren Rand weg, wo der Decoder um bis zu 42 von 255 Stufen danebenliegt: keine Stufen in Helligkeit oder Farbe, wo zwei Kacheln aneinanderstoßen |

![Das Gesicht bei 2,25 bis 2,42 s eines 5-s-Clips, aus demselben Latent dekodiert: bis 1.6.0 ist Bild 56 eine Überlagerung und danach ändert sich das Gesicht, in 1.6.1 bleibt es gleich](../images/ltx-decode-161-de.jpg)

**Schnell dekodieren (seit 1.7.0, `fast_decode`):** Unter den Video-Zusätzen nimmt „Dekodieren: schnell“ das Faltungs-VAE von LTX-2.5 (1,45 GB, „Zusätze laden“) statt des Diffusions-Decoders, ebenfalls zeitlich am Stück und auf einer NVIDIA-Karte ohne Kacheln. 5 s in 1080p sind in 20 s dekodiert, in 720p in 8 s. Der genaue Decoder braucht auf einer NVIDIA-Karte ab der RTX 30 seit 1.16.0 nur 23 und 10 s, dort lohnt sich der schnelle also kaum; auf anderen Karten spart er rund zwei Drittel der Dekodierzeit. Der Decoder braucht höchstens 5,5 GB, das schafft auch eine Karte mit 8 GB. Das Bild wird etwas kontrastreicher und farbiger (34 dB zum genauen Decoder), keine Nähte. Gut für Entwürfe und lange Läufe; der genaue Decoder bleibt die Vorgabe.

![Derselbe 720p-Clip bei Bild 60: links der genaue Diffusions-Decoder, rechts das schnelle Faltungs-VAE](../images/ltx-fast-decode-de.jpg)

- **Höchste Qualität (DFR)** (`quality="dfr"`): Vorgabe, sobald das Detail-LoRA von Lightricks installiert ist.
  Gesichter und Stoffe bleiben über den ganzen Clip scharf (Kantenschärfe nach 2 s 625 statt 211), in rund
  33 % mehr Zeit (5 s in 1080p: rund 107 statt 81 s). Nicht mit Endbild oder Schleife.

![Das Gesicht nach 2 s in voller Auflösung: DFR in 0.5.8, der Standardweg und DFR in 0.5.9](../images/dfr-before-after-de.jpg)

- **Endbild und Schleife halten Gesicht und Ausschnitt** (Ähnlichkeit zum Startbild 0,80–1,0 über 5 s statt 0,3–0,4).
  Der Preis: Was in beiden Bildern gleich ist, steht dazwischen still, auch Wasser und Rauch, selbst wenn der Prompt sie
  bewegen will. Für bewegten Hintergrund nur ein Startbild geben.
- **Ton:** so laut beschreiben, wie er sein soll. Sprache und eine Schmiede kamen mit −14 bis −18 LUFS, ein Lagerfeuer,
  das „leise knistert“, mit −41 bis −52. Der Ton jedes Videos läuft durch einen Limiter bei −2,5 dBFS; ist er leiser als −23 LUFS,
  hebt NVAI-open ihn vorher als Ganzes auf −23 LUFS an (höchstens +36 dB, ohne Kompression), damit leise Szenen
  hörbar bleiben.
- **LoRAs** („Empfohlene LoRAs“ unter dem Videomodell): Cinemagraph nur zusammen mit „Schleife“ (6 % des Bildes
  bewegten sich, das Gesicht stand still); Slow Motion gibt echte Zeitlupe (Gischt fiel über 5 statt 1,5 s);
  `motion_speed` allein tut das nicht. Fantasy Anime und Painterly ändern den Look deutlich, Paper Cut-Out mit Stärke 1,5.
- **48 fps** mit `temporal_upscale`, **Bitrate** CRF 12 (rund 16 Mbit/s bei 1080p; das Weiche kommt aus dem Modell,
  nicht vom Encoder).
- **Layout to Render** (seit 0.5.36): Eine grobe graue Animation, ein Ton-Render oder ein Klötzchen-Playblast aus
  Blender, gibt Kamera, Bewegung und Lage der Dinge vor; ein aus ihrem ersten Bild gemaltes Bild (nicht das graue Bild
  selbst) gibt Look, Licht und Material. Das Layout auf dem Weg „Layout/Blocking“ hochladen, das gemalte Bild als Startbild wählen.
  Die Arbeit macht Lightricks' IC-LoRA Layout-To-Render; der erste Auftrag lädt seine zwei Knoten von GitHub (LTX-2
  Community License, nicht im Lieferumfang von NVAI-open). Ohne Ton, höchstens so lang wie das Layout.

  ![Ein graues Blocking-Layout, das aus seinem ersten Bild gemalte Startbild und das Ergebnis, in dem der rote Ball wie die graue Kugel rollt](../images/layout-to-render-de.jpg)
- **Person aus einem Foto:** FLUX 3 übernimmt das Gesicht aus einem Foto und macht vier Startbilder in einer Rolle, die
  du beschreibst (95–98 s), und LTX-2.5 erweckt sie zum Leben: [FOTO_ZU_VIDEO.md](FOTO_ZU_VIDEO.md). Die Stimme ist nie die
  echte.

**Prompt schreiben** (nach Lightricks): ein Absatz im Präsens, 4–8 Sätze: Einstellung → Ort und Licht → Handlung mit
Verben → Personen über Merkmale statt Gefühle → Kamera → Ton. Gesprochenes in Anführungszeichen mit der Stimme. Kurz
halten: Mit 8 statt 14 Sätzen bewegte sich die Person 38–49 % weniger. Ruhe positiv sagen („sits perfectly still like a
statue“) und nicht nennen, was nicht passieren soll, auch nicht verneint. Fallen aus den Tests: „shouts“ gibt Grimassen
(„says firmly in a rough, deep voice“ ist ruhiger); „proud, calm expression“ wurde ein Grinsen („stern … does not smile“
nicht); „static camera“ allein fuhr trotzdem heran („Static camera, a locked-off medium shot; the framing stays exactly
as in the first frame.“ hielt); dünne Gegenstände wie Gewehre, die Personen kreuzen, verschmelzen.

### LongCat-Video-Avatar 1.6: Jemand spricht deine Aufnahme

`longcat-avatar-1.6-int8` (Meituan, Gewichte MIT, 26,5 GB) macht aus einem Startbild und einer Sprachaufnahme ein Video, in dem die
Person genau das sagt. Lippen, Zähne und Mimik folgen dem Ton, Haltung und Hände dem Prompt. Die Aufnahme kann deine eigene sein,
ein Satz der Sprecherstimme oder ein Dialog; die Sprache ist egal.

- **Wo:** Generieren → Video, Modell „LongCat-Video-Avatar 1.6“, mit Startbild und „Aufnahme“. Unter einem gesprochenen Satz nimmt
  der nächste Schritt „Im Video sprechen lassen“ diesen Satz mit. Im Studio wählst du es in einer Videoszene, die spricht. Über MCP
  `generate_video(model_id="longcat-avatar-1.6-int8", image_asset_id=…, audio_asset_id=…)`.
- **Länge und Größe:** so lang wie die Aufnahme, bis 20 s; 1280 × 704, 704 × 1280, 960 × 960 oder 832 × 480 für eine schnellere,
  weichere Fassung. Bis 4 s kommen aus einem Stück, längere Clips aus zwei oder mehr, die die letzte halbe Sekunde mitnehmen.
- **Spark** rechnet nur die wichtigsten Teile der Attention genau und ist vorgewählt (NVIDIA ab RTX 30). Das spart ein
  Drittel der Zeit, und das Gesicht blieb bei beiden getesteten Personen gleich, einer gezeichneten und einer fotografischen.
- **Prompt:** wer spricht und wie: Haltung, kleine Gesten, Blick, Licht, Kamera. Nicht den Satz selbst: Zitierte Sätze malt das
  Modell als Untertitel ins Bild, NVAI-open nimmt sie deshalb heraus.
- **Aufnahme:** klare Sprache ohne Musik. Mit Musik darunter folgt der Mund nicht mehr.
- **Welche Karte:** NVIDIA ab 16 GB. Auf kleineren Karten und auf Radeons empfiehlt NVAI-open LTX-2.5 mit der Aufnahme als Ton; auf
  einer Radeon kann der erste Lauf nach dem Start von ComfyUI laut einem
  [offenen Bericht](https://github.com/Comfy-Org/ComfyUI/issues/18055) abstürzen.
- **Die ComfyUI-Knoten** (GPL-3.0) gehören nicht zu NVAI-open; es lädt beim ersten Mal eine feste Fassung von GitHub.

Gemessen an derselben Szene mit derselben Aufnahme (704 × 1280, 4,8 s), die Öffnung des Mundes verglichen mit einem Film des echten
Sprechers, 1 = gleich:

| | LongCat 1.6 | LTX-2.5 mit der Aufnahme als Ton |
|---|---|---|
| Mund wie der echte | 0,94 | 0,81 bis 0,86 |
| Zähne und Lippen | bleiben klar | teils verwischt |
| Zeit auf einer RTX 4080 SUPER 32 GB, 1280 × 704, mit Spark | 4 s in 3,5 min, 6 s in 5,1 min | rund 1,5 min |
| Zeit auf einer RTX 5060 Ti 16 GB, 1280 × 704, mit Spark | 4 s in 6,5 min, 6 s in 10,5 min | rund 1,7 min |
| Schwäche | blinzelt in 4,8 s vier- bis sechsmal, der echte Mensch einmal | |

NVAI-open lässt das Modell den Ton 100 ms später hören, weil seine Lippen so viel zu früh kamen; der Ton im Video bleibt, wo er ist.

### MAGI-2 (seit 1.15.0)

[MAGI-2](https://github.com/SandAI-org/MAGI-2) von Sand.ai macht Bild und Ton in einem Durchgang. Es hat 482 Milliarden Parameter,
von denen für jedes Bildstück rund 27 Milliarden rechnen; der Rest wartet auf der SSD und kommt auf die Karte, wenn er dran ist. So
läuft ein Modell von 105 GB auf einer Karte mit 16 GB, und deshalb braucht es seine Zeit. NVAI-open nutzt die
[1,5-Bit-Fassung von Alissonerdx](https://huggingface.co/Alissonerdx/MAGI-2-ComfyUI) mit der LoRA für acht Schritte. Zuerst entsteht
ein kleiner Clip (896 × 512, 12,5 Bilder je Sekunde), dann macht der Refiner daraus 1920 × 1088 mit 25, alles in einem Auftrag.

- **Wo:** Generieren → Video, Modell „MAGI-2“, und in jeder Videoszene des Studios. Über MCP
  `generate_video(model_id="magi2-qtip15-mix", …, wait=False)`.
- **Was hineingeht:** nur Text, ein Startbild oder ein eigener Ton (Sprache, Musik, Geräusch). Der Ton bleibt, wie er ist, und das
  Bild entsteht dazu.
- **Länge und Größe:** 2 bis 8 s, 1920 × 1088 oder 1088 × 1920. Eine kleinere Größe gibt es mit Absicht nicht: Aus einem noch
  kleineren ersten Clip dauerte es rund halb so lang, aber feine Linien wie ein Geländer und ein Fensterrahmen verzogen sich.
- **Prompt:** ganze englische Sätze in dieser Reihenfolge: Stil und Ort, Handlung, Kamera, Ton. Gesprochenes wörtlich in
  Anführungszeichen. Soll niemand reden, ans Ende „No music or speech.“
- **Dein Rechner:** NVIDIA ab RTX 30 mit 12 GB Grafikspeicher oder mehr (die Grenze nennen die Autoren der Knoten; hier belegte ein
  Clip von 5 s 14 GB meiner Karte, einer von 8 s fast alle 16), 134 GB auf einer schnellen SSD und viel Arbeitsspeicher: Gemessen
  habe ich mit 64 GB, laut den Autoren gehen auch 32 GB, dann dauert es länger. Ein Clip von 5 s liest rund 700 GB von der SSD; Lesen nutzt sie nicht ab.
- **Lizenz: nur nicht kommerziell, und das gilt auch für die Videos.** Werbung, verkaufte Spiele oder Aufträge brauchen eine
  schriftliche Lizenz von Sand.ai (opensource@sand.ai). Echte Personen nur mit ihrer Zustimmung, und die Ergebnisse dürfen keine
  anderen KI-Modelle trainieren. Für die LoRA, die den Refiner auf einen Schritt bringt, nennt ihr Autor keine Lizenz. Auch die
  ComfyUI-Knoten stehen unter der Lizenz des Modells und gehören deshalb nicht zu NVAI-open; beim ersten Mal lädt es eine feste
  Fassung von GitHub.

Gemessen auf einer RTX 5060 Ti 16 GB mit 64 GB Arbeitsspeicher und ComfyUI 0.50:

| Clip | Dauer |
|---|---|
| 5,2 s in 1920 × 1088 mit Startbild und einem gesprochenen Satz | 15:00 min |
| 5,2 s in 1920 × 1088 mit Startbild, zu einem vorgegebenen Ton | 14:48 min |
| 8,1 s in 1088 × 1920 aus Text | 24:12 min |
| 2 s in 1920 × 1088 aus Text | 6:56 min |

In meinen Testclips blieben Gesichter, Augen, Zähne und Hände sauber, auch wenn jemand spricht, Haare, Dampf und Meer bewegten sich
natürlich, und ein vorgegebener Ton kam unverändert zurück. LTX-2.5 war mit gleichem Startbild und Prompt ebenfalls sauber; MAGI-2
zeichnete Augen und Bart etwas schärfer, brauchte aber 15 statt 4 Minuten. Bei einem vorgegebenen Satz schließen sich die Lippen rund
eine Zehntelsekunde vor dem Ton, wie bei LTX-2.5; das fällt kaum auf. Müssen sie genau sitzen, nimm LongCat-Video-Avatar.

<details>
<summary>Wie NVAI-open es schneller macht</summary>

PyTorch für Windows kommt ohne FlashAttention, die Knoten rechnen die Attention dort deshalb auf dem langsamen Weg. NVAI-open gibt
ihnen stattdessen die dichte INT8-Attention von comfy-kitchen: Ein Schritt des 5-Sekunden-Clips dauert 70 statt 190 s, der Refiner
166 statt 201 s, bei gleichem Bild (46 dB zwischen beiden). Spark, die Näherung, die LTX-2.5 und MiniMax H3 schneller macht,
brachte darüber hinaus nichts (69 bis 71 s je Schritt); MAGI-2 rechnet deshalb jeden Schritt vollständig und hat keinen Schalter
dafür.

</details>

### MiniMax H3 (seit 0.5.18)

> **⚠️ Ohne eigene Lizenz von MiniMax in der EU, in Großbritannien, Südkorea und den USA nicht erlaubt.** Die
> MiniMax H3 Community License schließt diese Gebiete aus (Abschnitt I.3 und I.5) und verbietet dort jede Nutzung der
> Gewichte und ihrer Ergebnisse, auch privat (Abschnitt V.4). **Ohne eine solche Lizenz dürfen Videos und Bilder
> daraus nicht veröffentlicht werden**, auch keine Standbilder oder Screenshots. Lizenzanfrage, auch als Privatperson
> (Pflichtfeld Firma z. B. „Private“): <https://platform.minimax.io/h3-license>. Die App markiert das Modell und jedes Ergebnis rot („Nicht
> veröffentlichen“), bis unter „Modelle“ der Haken „Ich habe eine Genehmigung erworben“ gesetzt ist. Wer Dritten ein
> Werkzeug zum Erzeugen mit MiniMax anbietet, muss laut Lizenz (Abschnitt V.5) verbotene Inhalte verhindern; NVAI-open
> filtert nichts.

Drei Fassungen, alle mit Bild und Stereoton, 24 fps, 5 bis 15 s, bis 768p: **Startbild** (Text und auf Wunsch ein
Startbild), **Referenz** (bis zu 9 Referenzbilder, im Prompt `<Picture 1>`, `<Picture 2>` …) und **FastH3** (fest 8
Schritte, kaum Zeitlupe), dazu die Turbo-LoRAs von lightx2v.

**Charakterblätter (seit 1.8.5):** Unter Generieren → Video unter den Referenzbildern und an einer Studio-Szene mit der Referenz-Fassung malt „＋ Charakterblatt erstellen“ aus einer kurzen Beschreibung (auf Wunsch mit einem Foto fürs Gesicht) ein Blatt je Person: eine große Nahaufnahme und vier Ansichten der ganzen Figur (vorn, Dreiviertel, Profil, Rücken) mit FLUX 3 in 1920 × 1280. Die Köpfe der kleinen Ansichten sind nur 90–140 px hoch, unter rund 150 px fehlen die Pupillen; deshalb rechnet NVAI-open diese Gesichter danach mit der Nahaufnahme nach (wie „Gesicht nachrechnen“). Rund 170 s je Blatt auf 16 GB.

**Vorlagenvideo (seit 1.8.5):** Die Referenz-Fassung nimmt dazu ein Video, das Kamera, Timing und Bewegung vorgibt,
etwa ein graues Blocking aus Blender mit einfachen Puppen (Weg „Layout/Blocking“, REST und MCP `guide_asset_id`). Im
Prompt heißt es `<Video 1>`. Jede Person an eine Puppenfarbe binden („the woman from `<Picture 1>` is the red figure
in `<Video 1>`“), bei zweien „exactly two people“ sagen. Fehlt `<Video 1>` im Prompt, hängt NVAI-open „Follow only the
camera path, the timing and the motion of `<Video 1>`, never its look.“ an. Andere Bildraten rechnet es auf 24 fps um,
der Clip ist höchstens so lang wie das Video. Das Video geht in halber Größe ein (672 × 384 bei einem 768p-Blocking),
in voller Größe wäre die Sequenz fast doppelt so lang. Gemessen auf 16 GB: 8 s in 1344 × 768 mit zwei
Charakterblättern und dem Blocking in 31 min (in ComfyUI, rund 84 s je Schritt statt 19 s ohne Video; tela, die Vorgabe auf RTX 30/40/50, ist mit Blocking noch nicht gemessen). Im Test folgten Kamerafahrt, das Paar und die hochgeklappte Stadt dem Blocking, und das Paar sah aus wie auf den Charakterblättern (von hinten gesehen).

**Standbilder aus einem Video (seit 1.9.14):** Soll aus einem Clip nur das Aussehen einer Person kommen und der Prompt die neue Bewegung bestimmen, zieht „＋ Standbilder aus einem Video“ unter den Referenzbildern (Generieren → Video und an einer Studio-Szene; REST `POST /api/video/reference-stills`, MCP `reference_stills`) scharfe Bilder mit gut sichtbarem Gesicht aus dem Video, verschieden in Zeit, Kopfhaltung und Ausschnitt, das beste frontale zuerst, und legt sie als Referenzen an (nur CPU, wenige Sekunden). Alle als dieselbe Person ansprechen; „Satz in den Prompt“ schreibt „The person in `<Picture 1>` … is one and the same person seen at different moments; keep exactly their face, hair and clothes.“ Gemessen auf 16 GB: Vier Standbilder aus einem Clip bis zur Hüfte (2 s, 768 × 432) gaben einen Gang in ganzer Figur, 5,2 s in 768 × 1344 in 300 s (tela, NVFP4): zwei Schritte auf die Kamera zu, Kopf und Schuhe die ganze Zeit im Bild, das Gesicht wie in den Standbildern, auf der Straße aus dem Prompt statt in der Bäckerei des Clips. Was die Person in den Standbildern hält, nimmt sie mit (hier ein Brett mit Brötchen): im Prompt sagen, was die Hände tun. Jedes Standbild prüfen und solche mit Hand vor dem Gesicht, geschlossenen Augen oder angeschnittenem Kopf abwählen. Das Vorlagenvideo wirkt umgekehrt: Es gibt Kamera und Bewegung vor.

**Lange Clips auf 16 GB:** Am schnellsten zu 1080p geht es in zwei Durchgängen aus einem Startbild („Bestes Bild“, 5,2 s in 6:26 min statt nativ 11:22 min, beides in ComfyUI 0.50). In ComfyUI 0.50 gehen 10,1 s am Stück (13:39 min, 44 GB Arbeitsspeicher); eine längere Szene in Einstellungen teilen. tela rechnet am Stück bis 13,7 s in 1344 × 768 und 7,3 s in 1920 × 1088; längere Clips laufen in Fenstern, und an deren Grenzen kann das Bild springen. In einer schnellen Verfolgung mit Totalen blieben die Gesichter klein und weich; MiniMax H3 eignet sich auf 16 GB für ruhige Nahaufnahmen. Messungen: [MINIMAX_LANGE_CLIPS.md](MINIMAX_LANGE_CLIPS.md).

**Prompt-Format und Bildqualität (seit 1.9.14):** MiniMax H3 erwartet seinen Prompt in drei Feldern (`integrated_multimodal_description: [Shot 1] …`, `overall_soundscape:`, `non_diegetic_music:`), Sprecher als `(S1)`, Gesprochenes in `<d>[English] …</d>`. NVAI-open wandelt einen normalen Prompt vor dem Rechnen selbst um (Schalter „Prompt im MiniMax-Format senden“, REST und MCP `minimax_format`, Vorgabe an; die gesendete Form steht in `meta.prompt_sent`), und „Prompt ausbauen“ schreibt das Format aus einer Idee und liest dafür das Startbild (`expand_prompt(target="minimax")`, am besten mit der optionalen Datei „Prompt-Aufbereitung“, Qwen3.5-9B, 7,3 GB). Der Prompt entscheidet mehr als jede andere Einstellung: [so schreibst du ihn](MINIMAX_QUALITAET.md#den-prompt-schreiben). Gemessen: +14 bis +32 % Schärfe im Gesicht ohne Mehrzeit; INT8 statt NVFP4, ohne Spark/LiteCa, mehr Schritte, CFG über 1, der FP16-VAE und das volle Modell brachten nichts Sichtbares. Messungen, Gesichtsbögen und was wofür gut ist: [MINIMAX_QUALITAET.md](MINIMAX_QUALITAET.md).

**Vorgewählt** sind 20 Schritte mit Spark (Sparse Attention), Schritt-Cache und INT8-Attention, mit Startbild in zwei
Durchgängen („Bestes Bild“, braucht seine zwei Zusatzdateien), sonst in 1344 × 768; die Turbo-LoRAs werden nicht mehr empfohlen
(siehe unten). App, Studio und MCP nehmen das, solange ein Auftrag nichts anderes sagt. Auf Karten älter als RTX 30
fällt Spark weg, älter als RTX 20 auch die INT8-Attention, auf AMD beides; der Schritt-Cache bleibt.

Im ersten Test (dieselbe Szene wie mit LTX-2.5, 9,4 s) folgte MiniMax der Beschreibung genauer, und das Gesicht aus den
Referenzbildern blieb über den ganzen Clip gleich. Es neigt zu Zeitlupe: Es bewegt sich etwa halb so stark wie LTX-2.5,
also jede Bewegung mit Tempo beschreiben (das machte die Explosion um 30–55 % heftiger).

| Dieselbe Szene, 9,4 s in 1344 × 576 | Startbild-Fassung | Referenz-Fassung |
|---|---|---|
| 20 Schritte, ohne Beschleuniger | 37,3 min | 37,1 min |
| Turbo 8 v1.1 + sol-attn + INT8 (nicht mehr empfohlen) | 6,9 min | 6,6 min |
| Am schnellsten: Turbo 4 + sol-attn | 4,5 min | 4,8 min |
| Wenig Zeitlupe: FastH3 | 7,9 min | – |
| Nicht empfohlen: Veda bei diesem Format | Bildsprung gegen Ende | Bildsprung gegen Ende |

Gemessen auf einer RTX 5060 Ti 16 GB mit der früheren Vorwahl in ComfyUI 0.46 (20 Schritte, sol-attn, INT8-Attention): 5,2 s im nativen 1344 × 768 in 483 s, 3 s in 1920 × 1088 in 672 s. Die Turbo-LoRA (8 Schritte) brauchte 269 und 356 s, aber in 1080p fehlten Nebenhandlung (kein Dampf aus der Kaffeemaschine) und viel vom Ton; deshalb wird sie nicht mehr empfohlen. 16 statt 20 Schritte sparten 20 % bei praktisch demselben Video in 1080p (eine Szene). Eine NVFP4-Fassung des Transformers von Dritten (12,5 GB) rechnete 20 Schritte in 768p in 407 statt 483 s mit gleichwertigem Video, mit der Turbo-LoRA aber blieb die Figur stehen und der Ton wurde leiser; NVAI-open nutzt sie nicht.

![MiniMax H3, derselbe 3-s-Clip in 1920 × 1088, Bild 48: mit 20 und mit 16 Schritten steigt Dampf aus der Kaffeemaschine, mit der Turbo-LoRA (8 Schritte) nicht](../images/minimax-steps-de.jpg)

Die Attention bremst, nicht der Speicher: sol-attn und INT8-Attention halbieren jeweils die Zeit. Der Download hat rund
37 GB für die Startbild-Fassung und weitere 19,5 GB für die Referenz-Fassung; beim Rechnen waren 14,9 GB Grafikspeicher
belegt, und der freie Arbeitsspeicher blieb über 31,8 von 64 GB, weniger als 64 GB RAM ist also knapp. In NVAI-open für
Mac gibt es MiniMax nicht.

**Rechenweg: ComfyUI 0.50 oder tela (seit 1.13.0).** Auto nimmt ComfyUI 0.50 auf einer RTX 50 mit mindestens 40 GB
Arbeitsspeicher: Mit Spark und dem Forecast Cache ist es so schnell wie tela und rechnet längere Clips am Stück. RTX 30 und 40
und Rechner mit weniger Speicher bleiben bei tela, weil für eine RTX 4070 Ti SUPER schwarze Bilder mit INT8-Modellen in ComfyUI
gemeldet sind ([#18121](https://github.com/Comfy-Org/ComfyUI/issues/18121), offen; auf unserer RTX 5060 Ti in 21 Clips keines)
und tela weniger Arbeitsspeicher braucht. Messungen: [MINIMAX_LANGE_CLIPS.md](MINIMAX_LANGE_CLIPS.md#comfyui-050-gegen-046).

[tela](https://github.com/sfumato-ai/tela) (seit 1.9.11) ist ein C++/CUDA-Programm für RTX 30, 40 und 50, das den Grafikspeicher selbst
einteilt (auf 16 GB bleiben 19 bis 27 der 50 Blöcke auf der Karte, den Rest streamt es, ohne dass Windows auslagert).
NVAI-open lädt es beim ersten Auftrag, der es braucht, einmal (rund 600 MB samt ffmpeg) und nimmt die vorhandenen Modelldateien.
Mit der Vorwahl rechnet es mit Spark (Sparse Attention) und dem Schritt-Cache LiteCa, ohne Beschleuniger dicht; auf einer RTX 50 mit seiner NVFP4-Fassung (siehe unten). Wählbar
unter Modelle → Deine Hardware („MiniMax H3“: Auto, tela, ComfyUI) oder mit `compute_engine(minimax_engine=…)`. Das
Programm steht unter BUSL-1.1: frei für private Nutzung und für Einzelpersonen oder Firmen unter 1 Mio. US-$ Umsatz,
jede Fassung wird vier Jahre später Apache-2.0; die MiniMax-Lizenz oben gilt unverändert. Ripple, Veda, FastH3,
H3-Tiny und H3-Image bleiben bei ComfyUI (die ComfyUI-NVFP4-Datei von H3-Image liest tela nicht). Beim ersten Start legt tela einen umgepackten Textencoder von 15 GB im Datenordner ab.
Gemessen nur auf einer RTX 5060 Ti; RTX 30 und 40 sind ungemessen.

Auf einer RTX 50 nimmt tela seine eigene, nachkalibrierte **NVFP4-Fassung**, wenn sie geladen ist (empfohlen;
12,8 GB je MiniMax-Fassung, angeboten nur auf RTX 50: Modelle → Deine Hardware, „NVFP4 laden“), sonst INT8. ComfyUI
rechnet immer INT8.

Auf einer RTX 30 oder 40 mit höchstens 32 GB Arbeitsspeicher (und weniger als 24 GB Grafikspeicher) nimmt tela seine
**INT4-Fassung** (W4A8, 11,8 statt 21 GB je MiniMax-Fassung; Modelle → Deine Hardware, „INT4 laden“): tela hält unter
Windows höchstens die Hälfte des Arbeitsspeichers fest, INT8 passt dann nicht ganz hinein. Ungemessen; mit mehr
Arbeitsspeicher bleibt INT8 die Qualitätsreferenz.

| Ein fernes Gesicht (45 px) und ein nahes, 5,2 s in 1344 × 768, Startbild, 20 Schritte, RTX 5060 Ti 16 GB, GPU vor jedem Lauf geprüft frei | Zeit |
|---|---|
| ComfyUI 0.46 mit sol-attn + INT8-Attention (Vorwahl bis 1.9.10) | 532 s |
| **ComfyUI 0.50 mit Spark + INT8-Attention + Forecast Cache, INT8 (Vorwahl seit 1.13.0 auf RTX 50)** | **259 s** |
| tela INT8, dicht | 607 s |
| tela INT8, Spark + LiteCa | 306 s |
| tela NVFP4 (A8-Aktivierungen), Spark + LiteCa | 343 s |
| tela NVFP4, Spark + LiteCa | 266 s |

Auch NVFP4 passt mit den Zwischenwerten eines 5-s-Clips nicht
ganz in 16 GB: tela streamt weiter 20 der 50 Blöcke, darum ist es 13 % schneller als INT8 und nicht doppelt so schnell.
Beide Programme erzeugen ihr Rauschen verschieden, gleicher Seed gibt also verschiedene Clips.

<details>
<summary>Die ganze Messreihe (23 Läufe)</summary>

<!-- messreihe -->
| Lauf | Fassung | Beschleunigung | Schritte | Rechenzeit | Ton (dBFS RMS) |
|---|---|---|---|---|---|
| Messung 1 | Startbild | ohne LoRA | 20 | 37,3 min | Wind von Anfang an (−14 dBFS), Explosion −4,8 bei 2,5 s, kein eigener Flossenschlag |
| Messung 2 | Referenz | ohne LoRA | 20 | 37,1 min | leiser Anfang (−38), Pfiff, Explosion −5,8, Flossenschlag 6,5 s (−18,8), danach Stille |
| Test 1 | Startbild | Turbo 8 v1.0 (544p, Shift 12/3, res_multistep wie ComfyUI-Vorlage) | 8 | 15,8 min (2,4-mal so schnell) | laut ab Beginn (−6 bis −9), Explosion −5,2, kleine Spitze bei 6,75 s (+4 dB) |
| Test 2 | Referenz | Turbo 8 v1.1 768p (Shift 12/3, euler, „match“) | 8 | 16,8 min (2,2-mal so schnell) | Sampling 15:01 (113 s/Schritt); leiser Anfang (−37), Pfiff und Explosion 1,25–2,5 s (−6,0), Aufprall 3,75 s (−23), Stille ab 5,5 s, Flossenschlag 6,5 s (−20,2), danach Stille |
| Test 3 | Referenz | wie Test 2 + sol-attn (tau 1,3 ab 20 %) | 8 | 8,3 min (4,5-mal so schnell) | Sampling 7:15 (dicht 113, dünn ~34 s/Schritt); Anfang −30, Explosion 1,25–2,5 s (−6,2), Aufprall 3,5 s, Stille ab 5,5 s, Flossenschlag 6,75 s (−19,9) |
| Test 4 | Startbild | Turbo 8 v1.1 768p (Shift 6/3, euler) | 8 | 15,8 min (2,4-mal so schnell) | Sampling 14:25; laut ab Beginn (−7 bis −9), Explosion 2,25–3 s (−7,2), Abklingen bis −40, kleine Spitze 7,0 s (+3,5 dB) |
| Test 5 | Startbild | wie Test 4 + sol-attn | 8 | 8,2 min (4,5-mal so schnell) | Sampling 7:22; laut ab Beginn (−7), Explosion 2,25–2,5 s (−7,7), Flossenschlag-Spitze 6,75–7,0 s (+5 dB) |
| Test 6 | Referenz | Turbo 4 v1.0 768p (Shift 12/3, euler, „match“) | 4 | 8,5 min (4,4-mal so schnell) | Sampling 7:25 (112 s/Schritt); leiser Anfang (−42), Explosion 1,25–2,0 s (−6,7), Stille ab 5 s, Flossenschlag 6,5 s (−21,6), danach Stille |
| Test 7 | Startbild | Turbo 4 v1.2 768p (Shift 6/3, euler) | 4 | 8,7 min (4,3-mal so schnell) | Sampling 6:53 (103 s/Schritt; erster Lauf nach Neustart, Kaltstart im Gesamtwert); laut ab Beginn (−7), Explosion 1,25–2,5 s (−5,6), Flossenschlag-Spitze 6,75 s (+6 dB) |
| Test 8 | Referenz | wie Test 6 + sol-attn | 4 | 4,8 min (7,7-mal so schnell) | Sampling 2:39 (dicht 112, dünn ~16 s/Schritt); leiser Anfang (−40), Explosion 1,25–2,0 s (−6,4), Geräusch 5,75–6,5 s (−29), Flossenschlag 6,75 s (−22,3), danach Stille |
| Test 9 | Startbild | wie Test 7 + sol-attn | 4 | 4,5 min (8,3-mal so schnell) | Sampling 2:29; laut ab Beginn (−8), Explosion ab 1,25 s (−5,3), Spitzen 6,5 und 7,0 s (−27), Geräusch 7,75–8,25 s |
| Test 10 | Referenz | Turbo 8 v1.0 768p (Shift 12/3, euler, „match“) | 8 | 15,7 min (2,4-mal so schnell) | Sampling 14:21 (109 s/Schritt; samt Modellwechsel im Gesamtwert); Anfang −33, Explosion 1,25–2,5 s (−6,0), Stille ab 5 s, Flossenschlag 6,5 s (−20,5), danach Stille |
| Test 11 | Referenz | wie Test 3 + INT8-Attention | 8 | 6,6 min (5,6-mal so schnell) | Sampling 5:38; Anfang −27, Explosion 1,25–2,5 s (−6,4), Aufprall 3,5 s, Stille ab 5,5 s, Flossenschlag 6,75 s (−20,7), danach Stille |
| Test 12 | Referenz | wie Test 2 + INT8-Attention | 8 | 8,3 min (4,5-mal so schnell) | Sampling 7:09 (ohne INT8 15:01); leiser Anfang (−39), Explosion 1,25–2,5 s (−5,8), Aufprall 3,75 s, Stille ab 5,5 s, Flossenschlag 6,5 s (−19,9), danach Stille |
| Test 13 | Referenz | wie Test 3, sol-attn tau 1,5 | 8 | 8,2 min (4,5-mal so schnell) | Sampling 7:08 (tau 1,3: 7:15); Anfang −28, Explosion 1,25–2,5 s (−6,0), Aufprall 3,5 s, Stille ab 5,5 s, Flossenschlag 6,75 s (−19,4), danach Stille |
| Test 14 | Referenz | wie Test 2 + Veda (32 Kacheln) | 8 | 6,7 min (5,5-mal so schnell) | Sampling 5:15 (R2VA-Prädiktor; Kaltstart und Kompilieren im Gesamtwert); Bewegung 1–4 s 2,34 statt 1,78 (Test 2), aber Bildsprung bei 7,75 s (5,1); Ton: Stille (−49), Explosion 1,25–2,0 s (−5,4), Flossenschlag 6,5 s (−19,8), danach Stille |
| Test 15 | Startbild | FastH3 8 Schritte (VSA, Shift 10/3, fest) | 8 | 7,9 min (4,7-mal so schnell) | Sampling 6:50 (Laden des neuen Checkpoints im Gesamtwert); Bewegung 1–4 s 4,21 (andere MiniMax 1,8–2,8, LTX 5,1), Explosion 8,7 bei 2,5 s (LTX 7,5); Ton laut ab Beginn (−6), Explosion 2,25–3,0 s (−3,6), Flossenschlag 7,0 s (+20 dB), danach Stille |
| Test 16 | Startbild | wie Test 4 + Veda (32 Kacheln) | 8 | 6,1 min (6,1-mal so schnell) | Sampling 5:05 (38 s/Schritt, samt einmaligem Kompilieren der Triton-Kernel); laut ab Beginn (−11), Explosion 1,25–2,25 s (−5,7), Flossenschlag-Spitze 6,75 s (+6 dB), danach Stille (−40); Veda: 28 % Polster-Kacheln bei 1344 × 576; Bildsprung bei 7,75 s (13,2) |
| Test 17 | Referenz | wie Test 14 + INT8-Attention | 8 | 6,3 min (5,9-mal so schnell) | Sampling 5:13; in Bewegung und Ton identisch mit Test 14: neben Veda wirkt INT8 nicht |
| Test 18 | Startbild | wie Test 4 + INT8-Attention | 8 | 8,0 min (4,7-mal so schnell) | Sampling 6:46 (ohne INT8 14:25); laut ab Beginn (−8), Explosion 1,25–2,5 s (−6,3), Flossenschlag-Spitze 6,75 s (+5 dB) |
| Test 19 | Startbild | wie Test 9, Prompt mit Tempo (Echtzeit, schnell, energisch) | 4 | 4,6 min (8,1-mal so schnell) | Sampling 2:29; Bewegung 1–4 s 2,48 statt 2,19 (Test 9), Explosion 6,6 statt 4,3 (LTX 5,1/7,5); Ton laut ab Beginn, Explosion 1,25 s (−4,3), Flossenschlag 7,0 s (+11 dB) |
| Test 20 | Startbild | wie Test 16, Prompt mit Tempo | 8 | 6,1 min (6,1-mal so schnell) | Sampling 5:05; Bewegung 1–4 s 2,80 statt 2,75 (Test 16); wieder ein Bildsprung am Ende (9,0 s, 10,1); Ton laut ab Beginn, Explosion 1,25 s (−4,8), Flossenschlag 6,75–7,0 s (+9 dB) |
| Test 21 | Referenz | wie Test 8, Prompt mit Tempo | 4 | 4,8 min (7,7-mal so schnell) | Sampling 2:33; Bewegung 1–4 s 1,78 statt 1,76 (Test 8), Explosion 3,7 statt 2,8; Ton: Anfang lauter (−24 statt −40), Explosion 1,5 s (−6,7), Flossenschlag 6,75 s (−26,6), danach Stille |
| Test 22 | Referenz | wie Test 14, Prompt mit Tempo | 8 | 6,3 min (5,9-mal so schnell) | Sampling 5:14; Bewegung 1–4 s 2,41 (Test 14: 2,34), Bildsprung bei 9,0 s (6,1); Ton: Anfang −34, Explosion 1,25–2,0 s (−5,0), Flossenschlag 6,5 s (−21,5), danach Stille |
| Test 23 | Startbild | wie Test 5 + INT8-Attention (Vorgabe-Kandidat) | 8 | 6,9 min (5,4-mal so schnell) | Sampling 5:21 (Test 5 ohne INT8: 7:22); Bewegung: Explosion 2,25 s (4,43), Flossenschlag 7,0–7,25 s (2,0–2,3); Ton: Explosion ab 1,25 s (−5,6), Flossenschlag 7,0 s (−29,0), danach Stille (−40) |
<!-- /messreihe -->

Andere Hardware (laut Quellen, nicht gemessen): RTX 30/40 rechnen sol-attn und INT8-Attention, RTX 20 nur die
INT8-Attention; laut Veda-Messung läuft H3 auch auf einer RTX 5070 mit 12 GB. Auf AMD ist sol-attn ungeprüft, deshalb
bietet NVAI-open dort keinen der beiden Schalter an.

</details>

<details>
<summary>Der Test der Vorwahl (eine Szene, Startbild, Seed 42)</summary>

Eine Bäckerin geht auf die feste Kamera zu, aus der Kaffeemaschine steigt Dampf, hinten liest eine Kundin Zeitung.
Startbild-Fassung in INT8 mit sol-attn und INT8-Attention auf einer RTX 5060 Ti 16 GB; Zeiten für den ganzen Auftrag.

| Lauf | Schritte | Zeit | Ergebnis |
|---|---|---|---|
| 1344 × 768, 5,2 s, Vorwahl | 20 | 483 s | Kamera steht, Gesicht und Augen durchgehend sauber; Ton −41 LUFS |
| 16 Schritte | 16 | 402 s | wie 20 Schritte (Kamera, Gesicht, Augen), mit anderem Verlauf (SSIM 0,90) |
| 16 Schritte, Sparse Attention ab Schritt 0 | 16 | 347 s | verworfen: Kamera und Raum wandern, ab Bild 80 ein anderer Raum |
| Turbo-LoRA v1.0 | 8 | 245 s | die Kamera fährt zurück, der Raum ändert sich, weicher, Ton lauter |
| Turbo-LoRA v1.1 768p | 8 | 269 s | Kamera und Raum bleiben, 4 % weniger scharf; Ton −38 LUFS |
| EasyCache 0,2 | 20 (11 übersprungen) | 268 s | verworfen: Schraffuren und Flecken im ganzen Bild, Augen zerstört |
| 1920 × 1088, 3 s, Vorwahl | 20 | 672 s | 15,1 GB Grafikspeicher, kein Auslagern, Augen sauber; Ton −26 LUFS |
| 16 Schritte | 16 | 525 s | praktisch dasselbe Video (PSNR 36,5 dB, SSIM 0,98) |
| Turbo-LoRA v1.1 768p | 8 | 356 s | Kamera steht, gleich scharf; kein Dampf aus der Kaffeemaschine, Ton −51 LUFS |
| NVFP4-Transformer (von Dritten, 12,5 GB), 1344 × 768 | 20 | 407 s | gleichwertig zu INT8, mit anderem Verlauf |
| NVFP4-Transformer + Turbo-LoRA v1.1 | 8 | 222 s | unbrauchbar: Die Bäckerin bleibt stehen, kein Dampf, 21 % weniger scharf, Ton −45,5 statt −38 LUFS |

Die INT8-Attention zählt auch mit 20 Schritten: Läufe derselben Größe ohne sie brauchten 653–683 s in 1344 × 768 und
1090 s in 1920 × 1088. Wohin die Zeit geht: Ein dünner Schritt braucht 19 s, davon rund 14 s die linearen Schichten und
rund 2 s sol-attn; das Dekodieren 18–23 s. Mit LoRA kostet jeder dünne Schritt 22,4 statt 19 s.

</details>

**Ableger (seit 0.5.35), unter derselben Lizenz:** der Adapter **Pika H3 Flex** von Pika Labs für die Startbild-Fassung:
neben MiniMax H3 als LoRA wählen; er rechnet fest 6 Schritte und bewegt sich in Echtzeit statt in Zeitlupe (5,2 s in
864 × 480 in 100 s mit sol-attn und INT8-Attention). **H3-Tiny** (`minimax-h3-tiny-17b-fewstep-ref2va`) ist die
Referenz-Fassung, auf 17 Milliarden Parameter beschnitten und auf fest 6 Schritte destilliert: Referenzbilder wie oben,
keine LoRAs, 34 GB in bf16 (5,2 s in 864 × 480 mit einer Referenz in 140 s). Es bringt zwei eigene ComfyUI-Knoten mit
(Apache-2.0), die NVAI-open einrichtet. Die **Ripple**-LoRA von WepeNerd (`minimax-h3-ripple-v1`, seit 1.9.4) überträgt
ein oder zwei bearbeitete Bilder auf den ganzen Clip, zusammen mit der Pika-H3-Flex-LoRA und WepeNerds Ripple-Knoten
(MIT), die NVAI-open einrichtet: unter Generieren → Greenscreen als „Mit H3 übertragen“ ([Greenscreen](GREENSCREEN.md)),
REST `POST /api/generate/ripple`; 5,2 s in 1 MP (1332 × 750) in rund 11 min.

```
curl -X POST http://127.0.0.1:8100/api/generate/video -H "Content-Type: application/json" -d '{"model_id": "minimax-h3-fl2va-int8", "prompt": "...", "fps": 24, "loras": [{"model_id": "minimax-h3-pika-flex-fl2va-v1", "strength": 1.0}]}'
```

### Weitere Videomodelle

| Modell | Wofür | Gemessen | Lizenz |
|---|---|---|---|
| Wan 2.2 TI2V 5B, Wan 2.1 T2V 1.3B | Text zu Video; 832 × 480 ist der günstige Standard, Bewegung ausdrücklich beschreiben | | Apache-2.0 |
| Wan 2.2 T2V und I2V A14B (`wan22-t2v-a14b`, `wan22-i2v-a14b`) | Körper in schneller Bewegung (Tanz, Sport, Akrobatik) aus Text oder einem Startbild; 16 fps, ohne Ton | 5 s in 1280 × 720 in rund 290 s (mit Startbild 308 s) mit den Lightning-LoRAs und INT8-Attention, beides vorgewählt; beim Turnen (ein Rad im Prompt) blieb der Körper in jedem Bild anatomisch richtig, wo LTX-2.5 ihn verschmierte. Die Zahl der Personen nennen („exactly one dancer“), sonst kamen zwei | Apache-2.0 |
| Wan 2.2 Rapid AIO Mega v12 von Phr00t (`wan22-rapid-mega-v12`, seit 1.2.3) | eine Datei mit Modell, Text-Encoder und VAE für Text zu Video, ein Startbild oder Start- und Endbild (VACE), 4 Schritte mit cfg 1; 16 fps, ohne Ton; vom Autor nicht mehr gepflegt | 5 s in 1280 × 720 aus Text in rund 440 s, mit Startbild in 479 s, mit Start- und Endbild in 479 s, INT8-Attention vorgewählt; ein ganzes Rad kam anatomisch richtig. Reines fp8 mit VACE (16,5 GB), deshalb langsamer als A14B; das dpmpp_sde aus seiner Karte für v12 brauchte 849 s, Vorgabe ist deshalb euler_ancestral | Apache-2.0 laut Angabe am Repo; die eingemischten Teile nennen keine eigene Lizenz |
| Wan 2.2 Rapid AIO Mega v12.2 NSFW (`wan22-rapid-mega-v12-nsfw`, seit 1.2.3) | dieselbe Mischung mit NSFW-LoRAs in geringer Stärke, laut Modellkarte unzensiert | nur mit nicht expliziten Szenen getestet; so schnell wie Mega v12 | wie Mega v12 |
| Wan 2.2 T2V und I2V A14B in fp16 (`wan22-t2v-a14b-fp16`, `wan22-i2v-a14b-fp16`, seit 1.2.3) | die A14B-Modelle in voller Genauigkeit für Karten ab 24 GB (jeder Experte 28,6 GB; auf 24 GB lagert ComfyUI teilweise aus, ohne Auslagern ab 32 GB) | nicht getestet (hier gibt es keine Karte mit 24 GB): bitte testen; bei Problemen über „Problem melden“ einen Bericht schicken, ich behebe es gern | Apache-2.0 |
| LTX-2.3 (`ltx23-nvfp4`) | die Basis, für die die meisten Community-LoRAs für LTX gemacht sind | 4 s in 1280 × 704 in 101 s | LTX-2 Community |
| Mochi 1 preview | Text zu Video mit weicher Bewegung | 49 Bilder in 848 × 480 in 351 s | Apache-2.0 |
| Kandinsky 5.0 Video Lite | kleines Videomodell, 5 s | 768 × 512 in rund 300 s (destilliert) | MIT, VAE unter Tencents Lizenz |
| Wan 2.1 VACE 1.3B (`wan21-vace-1.3b`, seit 0.5.36) | eine Figur aus einem Referenzbild in der Szene des Prompts, 832 × 480, 16 fps; läuft auf 8-GB-Karten und über Vulkan | 2 s in 207 s mit ComfyUI, in 276 s über Vulkan | Apache-2.0 |
| PAN 2 (`pan2-int8`, seit 0.5.35) | Weltmodell: was nach einer Handlung passiert, aus Text oder Startbild, 1248 × 704, 24 fps, bis 20 s, ohne Ton | 1 s in 280 s (50 Schritte) | Apache-2.0 |
| Kandinsky 6 Pro / Lite, destilliert (seit 0.5.25) | Bild und Ton in einem Durchgang, 5 s in 864 × 480, aus Text oder Startbild; Pro, wenn LTX-2.5 die Handlung nicht trifft | Pro rund 9 min, Lite rund 5 min für 5 s | MIT; Ton nicht kommerziell, Video-VAE in der EU nicht lizenziert |

![Derselbe Prompt (eine Turnerin schlägt ein Rad) und Seed: oben LTX-2.5 in 1080p, der Körper verschmiert und verbiegt sich; unten Wan 2.2 A14B in 720p mit Lightning und INT8-Attention, in jedem Bild scharf und anatomisch richtig](../images/wan-body-motion.jpg)

![Wan 2.2 Rapid AIO Mega v12 aus Text in 720p: ein ganzes Rad, von den Händen auf der Matte über den Spagat bis zur Landung](../images/mega-cartwheel.jpg)

**Kandinsky 6** (nur NVIDIA) läuft über die ComfyUI-Knoten Kandinsky T8, die das Setup mitbringt. Im Prompt das Bild
beschreiben, Gesprochenes als `<S>…<E>`, und was zu hören ist, im eigenen Feld „Ton“ (`audio_prompt`), laute Quellen
ausdrücklich. Die Schritte stehen fest auf 10 mit CFG 1, der Negativprompt wirkt also nicht. Ohne Startbild setzte
Pro schwarze Balken oben und unten (2 von 2 Clips), mit Startbild im Videoformat nicht. Pro hielt im Test Handlung und Gesicht, bei Lite zerfielen Gegenstände (ein Schmied hielt das
glühende Eisen mit bloßer Hand). Der Ton ist nicht kommerziell nutzbar (Ton-VAE CC BY-NC), die Video-VAE (Tencent) gilt
nicht in der EU, in Großbritannien und Südkorea.

**PAN 2** von MBZUAI simuliert, wie sich eine Szene nach einer Handlung verändert. Am genauesten folgt es einer
strukturierten Zustandsbeschreibung, einem JSON mit `video_style`, `lighting`, `perspective_view`, `subjects_lifecycle`
und `events` mit Zeiten, wie in seiner Modellkarte; freier Text geht, trifft aber weniger genau. 29 Milliarden Parameter
und 50 Schritte machen es auf 16 GB langsam: mit kurzen Clips anfangen.

Getestet und nicht aufgenommen: die **IC-LoRAs Restore und Ingredients für LTX-2.5** (keines hielt eine echte Person
erkennbar).

### Video hochskalieren: RelayVSR (seit 0.5.23)

| Modell | Wofür | Gemessen | Lizenz |
|---|---|---|---|
| RelayVSR ×2 (`relayvsr-x2-int8`, 5,3 GB) | fertige Videos verdoppeln, nur auf Wunsch (nicht empfohlen, siehe unten) | 5 s: 1024 × 576 → 2048 × 1152 in 38 s, 1920 × 1088 → 4K in 104 s (bis 14,5 GB); rund viermal so scharf wie einfaches Vergrößern, Gesichter unverändert | Apache-2.0 |

Ein Wan-2.2-Modell rechnet in einem Schritt jedes 15. Bild, ein kleiner Decoder füllt die Bilder dazwischen; Ton und
Bildrate bleiben. Direkt in 1080p erzeugt war LTX-2.5 noch etwas feiner, und ruhige Flächen zucken leicht alle 15
Bilder. Eingang höchstens 1920 × 1088, je Durchgang höchstens 4K × 121 Bilder (1080p: 5 s). In der Weboberfläche:
**Hochskalieren ×2** unter einem Video im Verlauf; das Ergebnis liegt neben dem Original. Nicht empfohlen: an einem Clip mit schneller Bewegung rundete es Kanten, schärfte sie zu stark nach, machte Objekte unscharf und erfand Inhalte (Pflanzen auf Schutt); für 1080p gleich in 1080p erzeugen. Generieren und Studio schlagen es nicht mehr vor. Braucht ComfyUI 0.45 oder
neuer (das Setup bringt v0.50.0 mit). Die ×2-Fassung stammt von LightX2V, deren Modellseite selbst keine Lizenz nennt;
das RelayVSR-Projekt und Comfy-Orgs Paket stehen unter Apache-2.0.

![Derselbe Ausschnitt eines 720p-Clips: links einfach vergrößert, rechts mit RelayVSR auf 1440p verdoppelt, mit schärferen Brauen, Strasssteinen und Kanten](../images/upscale-720p.jpg)

```bash
curl -X POST http://127.0.0.1:8100/api/video/upscale -H "Content-Type: application/json" -d '{"asset_id": "ast_…"}'
```

### Zerlaufenen Produktdruck wiederherstellen (seit 1.3.0)

[Tutorial mit Video](tutorials/schrift.md)

Videomodelle behalten Form und Farbe eines Produkts, lassen aber seinen kleinen Druck zerlaufen (MiniMax H3 beim
Produktersatz, LTX, Wan). **🏷 Druck wiederherstellen** unter einem Video in „Generieren“ und an einer Szene im Studio
erfindet keine Buchstaben: Es verfolgt die bedruckte Fläche durch den Clip und legt den Druck aus einem scharfen Bild
derselben Produktseite auf die eigene Fläche des Clips, so weich wie der Clip ringsum, ohne Springen und ohne Kanten.
Eine Hand davor bleibt davor, und Nahaufnahmen, in denen das Video den Druck schon richtig zeichnet, bleiben
unverändert. Nur CPU, neben der Grafikkarte: 5 s in 720p in rund 1 Minute. Das Ergebnis ist ein neues Video, im Studio
ein neuer Take; das alte bleibt.

- Die Vorlage: Ein Packshot auf schlichtem Grund geht, wie er ist; bei einem Foto ein Rechteck um allen Druck ziehen.
- Zuerst ohne Suchbereich rechnen. Danach zeigt die Leiste über dem Video je Einstellung, ob der Druck gefunden wurde.
  Nur wo nicht (rot), ein Bild dieser Einstellung wählen und ein grobes Rechteck um das Produkt ziehen, höchstens etwa
  sechsmal so groß wie das Etikett („⤢ Groß ziehen“ hilft bei kleinen Produkten), und neu rechnen.
- Ein kleines Produkt neben einem Gesicht findet die Suche am sichersten, wenn dasselbe Produkt in einer anderen
  Einstellung des Clips groß zu sehen ist: Dann sucht sie es so, wie das Video es zeichnet. Ohne eine solche
  Einstellung gleich einen Suchbereich ziehen.
- „Verfolgung ansehen“ zeigt grün, wo der Druck sitzt, orange, wo es unsicher war, hellblau die Suchbereiche.
- Dreht sich das Etikett um mehr als etwa 30 Grad, braucht diese Seite eine eigene
  Vorlage.

![Ein Clip aus r/comfyui, gemacht mit MiniMax H3: der zerlaufene Druck auf der Flasche und dieselben Bilder mit dem echten Druck](../images/product-print-before-after-de.jpg)

*Clip und Vorlage aus dem [Beitrag auf r/comfyui](https://www.reddit.com/r/comfyui/comments/1ya3usy/) von u/DasonLe
(Produktersatz mit MiniMax H3). Dieselben Knoten für ComfyUI:
[Product Text Restore](https://github.com/Mantux775/ComfyUI-and-side-Projects/tree/main/Product%20Text%20Restore).*

```bash
curl -X POST http://127.0.0.1:8100/api/generate/text-restore -H "Content-Type: application/json" -d '{"asset_id": "ast_…", "reference_asset_id": "ast_…", "search_boxes": {"30": [400, 880, 600, 1110]}}'
```

---

## Ton

| Modell | Wofür | Gemessen | Lizenz |
|---|---|---|---|
| Stable Audio Open | Soundeffekte und Atmosphäre bis 47 s | 6 s in rund 12 s | Stability AI Community (unter 1 Mio. US-$ Umsatz) |
| Stable Audio 3 Medium | Instrumentalmusik bis 5 Minuten, kein Gesang | 60 s in 9–12 s, 300 s in 64 s | Stability AI Community (unter 1 Mio. US-$ Umsatz) |

- **Soundeffekte:** den Klang beschreiben, nicht die Szene: „heavy metal sword clash, single impact, bright metallic
  ring, dry studio recording“; kurze Effekte 3–8 s.
- **Musik:** ein Satz mit Gattung und Instrumenten, Schlagwerk und Stimmung, dann „BPM: 100.“; ✨ Prompt ausbauen
  schreibt diese Form. Die Länge hängt NVAI-open selbst an. Ein Modell, das Lieder mit Gesang
  schreibt, ist nicht dabei; ein vorhandenes Lied lässt sich [mit deiner Stimme neu singen](#gesang-ein-lied-mit-deiner-eigenen-stimme).
- Jede Tonausgabe läuft vor dem Speichern durch den Limiter von NVAI-open (−1 dBFS).

---

## Sprache

| Modell | Wofür | Gemessen | Lizenz |
|---|---|---|---|
| Qwen3-TTS 1.7B (`qwen3-tts-1.7b`) | eine Stimme aus einer Beschreibung; 10 Sprachen, darunter Deutsch und Englisch | 5,8 s Sprache in 2,3 s; eine übernommene Stimme in 2 s | Apache-2.0 |
| Chatterbox Multilingual V3 (`chatterbox-multilingual-v3`, seit 1.9.8) | eine Stimme aus der Aufnahme einer echten Person; 19 Sprachen, darunter Türkisch, Niederländisch, Polnisch, Schwedisch, Dänisch, Norwegisch, Finnisch, Griechisch, Arabisch, Hindi, Malaiisch, Suaheli | 3 s Sprache in rund 5 s je Take; Ähnlichkeit zum echten Sprecher 0,90–0,96 | MIT (Bewertungsmodell WavLM-SV: CC BY-SA 3.0) |

**Welches?** NVAI-open wählt selbst nach Sprache und Stimme: beschriebene Stimme → Qwen3-TTS; Aufnahme einer echten
Person mit Sprache → Chatterbox; deine eigene Aufnahme in der Sprache des Textes, wenn ihr Akzent bleibt → Qwen3-TTS; eine Sprache, die nur Chatterbox spricht (Türkisch …) → Chatterbox. Gemessen: Dieselbe
echte Stimme auf Englisch und Deutsch kam mit Chatterbox auf 0,90–0,96 Ähnlichkeit, mit Qwen3-TTS auf 0,47–0,95, und
Chatterbox traf die Tonlage (139–162 Hz bei einem Sprecher mit 152 Hz; Qwen3-TTS auf Deutsch 200–218 Hz).

**Chatterbox** sucht sich das beste 10-s-Stück der Aufnahme selbst (ein Video mit Ton geht auch), rechnet drei Takes,
bewertet jeden auf Stimmähnlichkeit und, wenn der Bereich „Audio“ Whisper large-v3 hat, auf die richtigen Wörter, und
zeigt den besten zuerst; Takes mit einem falschen Wort (oft ein Name) rutschen nach hinten. „Ausdruck“: ruhig,
lebhaft oder angespannt. Eine Stimme aus einer Beschreibung kann es nicht, und jede Ausgabe trägt ein unhörbares
Wasserzeichen (Perth), das sie als KI-Stimme ausweist. Auf einer Radeon mit ROCm braucht es NVAI-open 1.9.10 oder neuer
(vorher brach es mit `miopenStatusUnknownError` ab); Zeiten dort sind noch nicht gemessen.

**Deine eigene Stimme:** „selbst aufnehmen“ nimmt sie im Browser auf: die Sprache wählen, die du sprichst, dazu das
Mikrofon, den vorgeschlagenen Text bis zum Ende vorlesen (rund zehn Sekunden), anhören, übernehmen. Danach steht sie in
jedem Projekt unter „Meine Stimmen“ (seit 1.11.0), dort lässt sie sich auch umbenennen und löschen. „Akzent oder Dialekt“
entscheidet, wie sie später spricht, etwa bei englischen Sätzen:

- **behalten:** klingt so, wie du in der Aufnahme sprichst. Es spricht Qwen3-TTS, geführt vom vorgelesenen Text; nimm
  deshalb in der Sprache deiner Sätze auf. Im Test mit vier starken Akzenten blieb der Akzent, die Stimme war der Aufnahme
  0,93–0,97 ähnlich.
- **entfernen:** der Klang deiner Stimme, ausgesprochen wie von einem Muttersprachler. Es spricht Chatterbox; der Akzent war im
  Test fast weg, die Ähnlichkeit 0,79–0,88, denn ein Akzent gehört zur Stimme.

Aus einer hochgeladenen Datei und in Sprachen, die nur Chatterbox spricht, wird ein starker Akzent auch mit „behalten“
schwächer.

**Qwen3-TTS:** Die Stimme kommt aus einer Beschreibung oder aus einer Aufnahme:

- **Beschreiben** in einem Satz: Geschlecht, Alter, Tonlage, Tempo und Stimmung, etwa „eine ruhige, tiefe
  Männerstimme, etwa fünfzig, warm und leicht rau“. Dieselbe Beschreibung klingt mit jedem Seed anders: Im Test lag die
  tiefe Männerstimme zwischen 102 und 175 Hz. Ein paar Proben anhören und die beste behalten.
- **Übernehmen** aus einer Aufnahme (Ton, Video oder Upload, die ersten 20 s; drei Sekunden reichen). Mit dem genauen
  Wortlaut der Aufnahme übernimmt das Modell auch die Sprechweise, ohne ihn nur den Stimmklang. Zeilen aus einer
  Vorlage lagen bei einer Ähnlichkeit von 0,99 zu ihr; ein anderer Seed derselben Beschreibung kam auf 0,97–0,98, eine
  junge Frauenstimme auf 0,96. Stimmen nur aus Aufnahmen übernehmen, deren Sprecher zugestimmt haben.
- **Ein Sprecher für viele Zeilen:** die erste Zeile aus einer Beschreibung erzeugen, dann sie als Aufnahme für alle
  weiteren nehmen. Im Studio heißt das „Gleiche Stimme wie“ auf der Sprecher-Bahn.
- Whisper verstand jedes Wort unserer deutschen und englischen Testzeilen (0 Fehler in 166 Wörtern). Satzzeichen setzen
  die Pausen; eine aus einer deutschen Zeile übernommene Stimme spricht auch Englisch. Kein Gesang.
- Der erste Auftrag einer Sitzung braucht 20 bis 65 s länger (Laden), die weiteren nur die Zeit oben. Qwen3-TTS rechnet in einem
  eigenen Prozess mit faster-qwen3-tts (MIT) und braucht rund 5 GB Grafikspeicher.

```bash
curl -X POST http://127.0.0.1:8100/api/generate/speech -H "Content-Type: application/json" -d '{
  "text": "Willkommen in der alten Mühle. Hier wurde früher Korn gemahlen, heute erzählt sie Geschichten.",
  "voice": "eine ruhige, tiefe Männerstimme, etwa fünfzig, warm und leicht rau", "language": "de", "seed": 7}'
# gleiche Stimme für die nächste Zeile: Asset-ID und genauer Text der ersten
curl -X POST http://127.0.0.1:8100/api/generate/speech -H "Content-Type: application/json" -d '{
  "text": "Morgen früh geht es weiter, dann zeige ich euch den Keller.", "voice_asset_id": "<Asset-ID der ersten Zeile>",
  "voice_text": "Willkommen in der alten Mühle. Hier wurde früher Korn gemahlen, heute erzählt sie Geschichten.", "language": "de"}'
# Stimme einer echten Person aus einer Aufnahme (Video oder Ton), Türkisch, drei bewertete Takes, der beste zuerst
curl -X POST http://127.0.0.1:8100/api/generate/speech -H "Content-Type: application/json" -d '{
  "text": "Bunu bir daha asla yapma!", "voice_asset_id": "ast_...", "language": "tr", "exaggeration": 0.7, "cfg_weight": 0.3}'
```

Aus Claude Code geht dasselbe mit dem MCP-Werkzeug `generate_speech`.

### Sprechendes Foto (seit 1.8.0)

TalkingHead von Ampixa (`talkinghead-ampixa`, Apache-2.0, 0,4 GB) lässt ein Porträt sprechen: Aus einem Foto und einer
Sprachaufnahme entsteht ein Video mit passenden Lippen, leichter Kopfbewegung und Blinzeln. Das Gesicht kommt zurück ins
Originalfoto, 25 Bilder je Sekunde mit dem Ton der Aufnahme. Es ist eine destillierte Fassung von Ditto mit dem Renderer
von LivePortrait und rechnet über audio.cpp und Vulkan auf jeder Karte, ohne ComfyUI; auf NVIDIA lädt sich audio.cpp
(58 MB) beim ersten Mal selbst. Schritt für Schritt mit Screenshots: [SPRECHENDES_FOTO.md](SPRECHENDES_FOTO.md)

- **Wo:** Generieren → Sprache: ein Foto in „Foto, das spricht“ legen, Text und Stimme wie gewohnt; erst entsteht die
  Stimme, dann bewegt sich das Gesicht. Unter jedem Bild steht der nächste Schritt „🗣 Sprechen lassen“, unter einer
  Sprachaufnahme „🗣 Foto sprechen lassen“. Über MCP `talking_photo`, über REST `/api/generate/talking-photo`.
- **Das Foto:** ein Gesicht, von vorn, Mund geschlossen, nicht winzig im Bild. Größere Fotos werden auf 2 MP verkleinert.
- **Sprache:** trainiert auf Englisch und Nepali. Deutsch geht; die Lippen im Ergebnis ansehen.
- **Qualität:** „Genau“ (Vorgabe) oder „Schnell“ (kleinerer Renderer, etwas weicher).
- **Gemessen** auf einer RTX 5060 Ti, Foto 1920 × 1088, samt Laden: 7,8 s deutsche Sprache in 42 s (Genau) bzw. 17 s
  (Schnell), 5 s Englisch in 24 bzw. 12 s; MP4 und verlustfreie Kopie fürs Studio brauchen rund 6 s je 5 s dazu.
  Höchstens 30 s je Auftrag.
- DITTO, das audio.cpp ebenfalls kann, bleibt draußen: Es braucht InsightFace, dessen Modelle nur für die Forschung
  freigegeben sind.

![TalkingHead: ein erzeugtes Foto und vier Momente, in denen es einen Satz der Sprecherstimme spricht; der Mund öffnet und schließt sich mit den Worten](../images/talking-photo-de.jpg)

```bash
curl -X POST http://127.0.0.1:8100/api/generate/talking-photo -H "Content-Type: application/json" -d '{
  "image_asset_id": "<Foto>", "text": "Guten Morgen! Die Brötchen sind frisch aus dem Ofen.",
  "voice": "eine warme, freundliche Frauenstimme, etwa vierzig", "language": "de"}'
# statt eines Textes eine vorhandene Aufnahme: "audio_asset_id": "<Sprachaufnahme>"
```

### Gesang: ein Lied mit deiner eigenen Stimme

SoulX-Singer SVC von Soul AI Lab (`soulx-singer-svc`, Apache-2.0, seit 1.11.0) singt ein vorhandenes Lied neu, mit der
Stimme aus einer Aufnahme, gesprochen reicht: Melodie, Text, Betonung und Begleitung bleiben. NVAI-open trennt den Gesang
(Mel-Band RoFormer, MIT), nimmt Hall und Echo weg, rechnet sechs Durchgänge, behält je Zeile den saubersten und mischt das
Lied neu. Beide Modelle kommen in einem Download von 2,1 GB und rechnen über audio.cpp und Vulkan auf jeder Karte. Schritt
für Schritt mit Screenshots: [GESANG.md](GESANG.md)

- **Wo:** Generieren → Gesang. Über MCP `sing_with_voice`, über REST `/api/generate/singing`.
- **Das Lied:** eine führende Stimme; Chöre und zweite Stimmen werden unsauber. Höchstens 10 Minuten je Auftrag, ein Abschnitt
  geht auch.
- **Die Stimme:** 10 bis 20 s, gesprochen oder gesungen, eine Person, ein ruhiger Raum; nur mit Zustimmung dieser Person.
- **Gemessen** auf einer RTX 5060 Ti: 30 s eines Lieds in rund 110 s, ein Lied von 2:33 min in rund 6,5 min, mit einem
  Durchgang gut 2 min; andere Lautstärke oder anderer Raum danach in Sekunden. Rund 3 GB Grafikspeicher für 30 s, 5 GB für
  2,5 min.
- **Geprüft** mit einem englischen Lied: Eine Spracherkennung verstand in der neuen Mischung so viele Wörter wie im Original
  (Wortfehler 0,55 bis 0,61, im Original 0,64; ohne den trockenen Gesang und die Auswahl je Zeile verstand sie keines), und die
  Ähnlichkeit zur aufgenommenen Stimme lag bei 0,86 in der Originallage und 0,97 eine Oktave tiefer.

```bash
curl -X POST http://127.0.0.1:8100/api/generate/singing -H "Content-Type: application/json" -d '{
  "song_asset_id": "<Lied>", "voice_asset_id": "<Aufnahme>", "start_s": 60, "end_s": 90}'
```

---

## 3D

Zwei Schritte: erst ein Bild des Objekts, dann `image_to_3d` (oder `text_to_3d`, das beides macht). Was im Bild steht,
landet im Mesh: Boden, Tisch und Schlagschatten werden zu Platten, zwei Objekte verschmelzen. Also: ein geschlossenes
Objekt vor schlichtem Hintergrund, ohne Boden und Schatten („plain flat background, no cast shadow, not standing on a
floor or table“).

| Modell | Was | Zeit | Lizenz |
|---|---|---|---|
| TripoSG | nur Geometrie, Teil des Setups | rund 60 s warm, 180 s kalt | MIT |
| TRELLIS.2 4B | Geometrie mit PBR-Texturen (2048²); nur mit einer Installation aus dem Quelltext | rund 75 s warm | MIT |

**Vorderseite aus dem Bild** (`project_front=True`): Schrift übersteht den Weg zum Mesh nicht; das legt das
freigestellte Quellbild auf die Flächen, die zur Kamera zeigen, so wurde „HAFEN“ auf einem Wegweiser lesbar (unter einer
Sekunde zusätzlich zu den 66 s). Beide Modelle liefern Meshes, die nicht sicher wasserdicht sind; vor dem Einsatz im
Spiel ein Retopo machen.

![Ein Wegweiser von TripoSG: das Quellbild, das schlichte Mesh, mit der Vorderseite aus dem Bild und von hinten](../images/front-projection-de.jpg)

---

## Alte Fotos

Der Reiter **„Restaurieren“** ([Tutorial mit Video](tutorials/alte-fotos.md); `POST /api/image/restore`, MCP
`restore_image`, auch im PhotoCraft-Add-on), drei schaltbare Schritte:

| Schritt | Was passiert | Gemessen |
|---|---|---|
| Schäden entfernen | FLUX 3 entfernt Kratzer, Staub, Risse, Flecken und Ausbleichen; das Ergebnis wird deckungsgleich ausgerichtet. **Automatisch** (Vorgabe) fragt den Upsampler von FLUX, ob das Foto Wasserflecken oder Rissnetze zeigt: ja → **Gründlich** (das ganze Bild von FLUX, für flächige Alterung), nein → **Schonend** (nur die Schäden werden ersetzt, Schärfe und Gesichter bleiben in voller Auflösung, für Staub, Kratzer, Risse und Lichteinfall). Bei 20 von 21 Testfotos lag es richtig | 2 Varianten in der Arbeitsgröße 2 MP: 150 s |
| Einfärben | FLUX 3 färbt ein, übernommen wird aber nur die Farbe; Helligkeit, Detail und Gesichter bleiben die des Fotos | rund 40 s je Variante |
| Farbhinweise | bekannte Farben unter „Hinweise“ („her dress is red with white dots“) | Farbfehler −40 % |
| Schärfen | SeedVR2 7B schärft und vergrößert bis 4× (höchstens 16 MP) | 1024 → 2048 in 6 s |

Nach der Art des Schadens wählen, nicht nach der Menge. Gesichter können sich von Variante zu Variante leicht ändern,
also beide in voller Größe vergleichen; kleine Zeichen wie ein Bindestrich können fehlen, also Schrift prüfen; an gleich
hellen Kanten kann Farbe überlaufen. Was FLUX 3 rechnet, fällt unter die FLUX Kommunity License.

![Gesicht: Original, FLUX 3 allein, NVAI-open mit nur übernommener Farbe](../images/restore-face-de.jpg)

![Graustufen, eingefärbt, eingefärbt mit Farbhinweisen, Original](../images/colorize-hints-de.jpg)

---

## Zensiert oder unzensiert

Jedes Bild- und Videomodell in der Liste trägt ein Etikett, mit Beleg und Quelle im Tooltip (auch in `GET /api/models`
als `content`, `content_note`, `content_source`). NVAI-open selbst filtert nichts. Unter **Modelle** zeigt der Filter
**Unzensiert** alle Modelle mit dieser Einstufung und darunter, als eigene Gruppe, die teilweise zensierten (seit
1.10.0).

| Etikett | Modelle |
|---|---|
| unzensiert | Chroma1-HD, Pony Diffusion V6 XL, NoobAI-XL, Illustrious XL, Wan 2.2 Rapid AIO Mega v12.2 NSFW |
| teilweise zensiert | FLUX 3 Image Klein, SDXL, RealVisXL V5.0, Z-Image, MOSS-Image, Kromoss, Wan 2.1 / 2.2 (auch Rapid AIO Mega v12 und die fp16-Fassungen) |
| zensiert | Qwen-Image-2512, Krea 2, FLUX.1 schnell |
| Filterung unbekannt | alle übrigen, etwa Juggernaut XL, Qwen-Image 2.1, LongCat-Image, LTX-2.5, MiniMax H3 |

**Vor einer kommerziellen Nutzung die Lizenz prüfen:** NoobAI-XL verbietet jede Vermarktung, auch der Bilder, und Pony
Diffusion V6 XL hat eine geänderte Lizenz mit eigenen Bedingungen. Jedes Modell zeigt seine Lizenz in der Liste.

Aus dem Katalog genommen (installierte Dateien bleiben): SD 3.5, FLUX.1 dev, Chroma v37 und HunyuanVideo 1.5, dessen
Lizenz die EU ausschließt.

---

## Auf dem Mac

NVAI-open für Mac rechnet mit eigenen, nativen Modellen auf Apple Silicon (MLX). Gemessen auf einem Mac mini M1 mit
8 GB:

| Modell | Was | Gemessen |
|---|---|---|
| FLUX.2 Klein 4B | Bilder: generieren, überarbeiten, füllen, erweitern, bis zu 3 Referenzen; LoRAs (Pixel-Art, Sprite-Sheet, Anime …) | 512² in 40,5 s |
| Z-Image Turbo | fotografische Bilder und Schrift, 8 Schritte | 512² in 101 s, 1 MP in 399 s |
| LTX-Video 2B | Video aus Text oder einem Startbild, 24 fps, ohne Ton | 4 s in 768 × 512 in 174 s |
| Stable Audio 3 Medium | Musik und Klänge bis 60 s bei 8 GB | 30 s in 13 s |
| Qwen3-TTS (VoiceDesign 1.7B 4 Bit, Base 0.6B 8 Bit), ab Mac 0.5.3 | Sprecherstimme aus einer Beschreibung oder Aufnahme | 0,9-fache Echtzeit, höchstens 3,9 GB |
| Qwen3.5 4B, SeedVR2 3B | „Automatisch“ beim Restaurieren; Schärfen | Automatisch rund 20 s; 1024 × 738 → 2× in 9 min |

FLUX.2 Klein entfernt bei alten Fotos weniger Schäden als FLUX 3 unter Windows, und SeedVR2 3B glättet Gesichter etwas
mehr als der 7B. Video hochskalieren mit RelayVSR braucht auf dem Mac einen gemieteten Server.

Mit einem [gemieteten Server](REMOTE_GPU.md#auf-dem-mac) bietet der Mac auch die Modelle für dessen Karte an (FLUX 3, LTX-2.5,
LongCat und weitere). In jeder Modellwahl steht der Name des Servers dabei.

Eigene LoRA-Dateien (seit Mac 0.5.5): „Modelle“ → „LoRA-Datei hinzufügen“ geht ähnlich wie unter Windows, für LoRAs, die für
FLUX.2 Klein 4B gemacht sind, das einzige Mac-Modell, das LoRAs lädt. LoRAs für das 9B-Modell und das kohya-Format
lehnt die Prüfung mit einem Hinweis ab, weil sie nicht wirken würden ([LORAS.md](LORAS.md#auf-dem-mac)).

Ein Gesicht in einer neuen Szene (Mac 0.5.9): das Foto als Referenzbild geben, nicht als Ausgangsbild. Ein Ausgangsbild
behält die Bildaufteilung des Fotos (seit 0.5.8 mittig zugeschnitten statt gestreckt). Im Prompt sagen, wer es ist (Frau
oder Mann, Alter, Haare), und die neue Szene beschreiben: Mit nur „the person from the first image“ kam eine Frau als
Mann zurück. „Keep … exactly as in the first image“ behält Kleidung und Ausschnitt des Fotos. Der Assistent fragt im Weg
„Gesicht aus einem Foto“, wer auf dem Foto ist.

![Dasselbe Gesicht auf doppelte Größe geschärft: Original, SeedVR2 7B unter Windows, SeedVR2 3B auf dem Mac](../images/mac-sharpen-seedvr2-de.jpg)

<a name="neu-in-nvai-open-für-mac-050"></a>

### Videomodelle je Arbeitsspeicher

| Arbeitsspeicher | Empfohlen | Ton | Stand |
|---|---|---|---|
| unter 16 GB | LTX-Video 2B | nein | gemessen |
| 16–23 GB | LTX-Video 13B, 4 Bit | nein | Block für Block gegen ComfyUI geprüft, nicht ganz gerechnet |
| 24–31 GB | LTX-Video 13B, 8 Bit | nein | wie oben |
| 32–63 GB | LTX-2.3 distilled, 4 Bit | ja | eingebaut, nicht gerechnet; macOS 26.3 |
| ab 64 GB | LTX-2.5 distilled, 8 Bit | ja | eingebaut, nicht gerechnet; macOS 26.3, gesperrt |

Unter seinem Mindestspeicher lässt sich ein Modell nicht laden. Im Studio rechnen Videoszenen mit dem Modell, das unter
„Generieren → Video“ gewählt ist. Berichte von Macs mit mehr Speicher sind als
[Issue](https://github.com/Mantux775/NVAI-open/issues) willkommen.

---

## Für Programme

Der Server lauscht auf `http://127.0.0.1:8100`; das GPU-Backend startet mit dem ersten Auftrag (einmalig rund 30 s).
Aus Claude Code geht es über den MCP-Server ([AGENTS_MCP.md](../AGENTS_MCP.md), englisch). Per REST:

| Methode und Pfad | Zweck |
|---|---|
| `GET /api/health` | Zustand, aktive Modelle, Warteschlange |
| `GET /api/version` | Versionen, Vertrag (`api`) und unterstützte Erweiterungen (`features`) |
| `GET /api/models/search?q=krea 2`, `GET /api/models/inspect?repo=…&file=…` | weitere Modelle auf Hugging Face, und ob eine ihrer Dateien hier läuft |
| `POST /api/models/own/look`, `POST /api/models/own/add` mit `{"path": "…"}` | Datei oder Ordner auf diesem Rechner ansehen und eine Datei einbinden (nur von diesem Rechner aus) |
| `GET /api/models?kind=image` | Modelle mit `features`, `recommended` und `gpu_note` |
| `POST /api/generate/image` (`/video`, `/audio`, `/speech`) | Auftrag anlegen; die Antwort hat seine `id` |
| `GET /api/jobs/{id}` | `status` (`queued`, `running`, `done`, `error`, `cancelled`), `progress` 0–1, `stage` |
| `GET /api/jobs/{id}/assets` | die Ergebnisse mit `id`, `filename`, `url`, `meta` (Seed, Einstellungen, `caption`) |
| `POST /api/upload` | eigenes Bild, Video oder eigenen Ton hochladen (multipart, Feld `file`), etwa als Referenz |
| `GET /files/{filename}` | die Datei |

```python
import json, time, urllib.request

API = "http://127.0.0.1:8100"

def call(method, path, body=None):
    req = urllib.request.Request(API + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())

job = call("POST", "/api/generate/image", {
    "model_id": "qwen-image-2512-nvfp4",
    "prompt": "Studio product photograph of a weathered wooden ammunition crate. ...",
    "width": 1024, "height": 1024, "seed": 42,
})
while (j := call("GET", f"/api/jobs/{job['id']}"))["status"] not in ("done", "error", "cancelled"):
    time.sleep(2)
for asset in call("GET", f"/api/jobs/{job['id']}/assets"):
    print(asset["id"], asset["url"])
```

Was du weglässt, füllt der Server wie die Oberfläche: mit den gemessenen Einstellungen des Modells auf dieser Karte
(Größe, Länge, Qualität, Beschleuniger), und ein Startbild bringt seine Form mit. `POST /api/estimate` mit
`{"items": [{"kind": "txt2video", "params": {…}}]}` nennt sie unter `filled`, dazu die Dauer.
Bei einem Video nimmt `"recommended": false` den Aufruf wörtlich. Auf einen Wert, der nicht passt, antwortet der
Server mit 422 und einem Satz, der sagt, welcher es ist.

GPU-Aufträge laufen nacheinander; ein Auftrag in `queued` wartet auf den vor ihm. Von einem anderen Gerät (Server mit
`scripts\start.ps1 -Lan` gestartet) braucht jede Anfrage den Header `X-NVAI-Token`. Die API steht in
`server/openapi.json`.

### Parameter von `generate_image`

| Parameter | Qwen-Image-2512 | FLUX 3 | Hinweis |
|---|---|---|---|
| `prompt` | ausführlich, ganze Sätze | kurz und vollständig, Stil zuerst | |
| `negative_prompt` | wirkt; leer = Vorgabe der Modellkarte | wirkungslos | ~10 Begriffe, keine Stilverbote |
| `width`, `height` | Vielfache von 8, nativ ~1,76 MP | Vielfache von 16, bis 2048 | Format nach Silhouette |
| `steps`, `cfg` | 50 / 4 | 16 / 1 | leer = Vorgabe des Modells |
| `seed`, `batch_size` | ✓ | ✓ (4 Bilder ~37 s) | ein Modell-Laden für mehrere Bilder |
| `hires` | ✓ | – | |
| `image_asset_id` + `denoise` | Bild verfeinern | wird zur ersten Referenz | |
| `mask_asset_id` | Füllen mit Maske | Füllen über eine Referenz | weiß = neu, schwarz = behalten |
| `outpaint` | über Maske, oft harte Kante | nahtlos | `[links, oben, rechts, unten]`; `outpaint_fit` `[breite, höhe]` bringt das Bild vorher auf diese Größe |
| `controlnet_image_asset_id` | Aufbau nach Vorlage, mit dem Zusatz ControlNet | – | dazu `controlnet_preprocess`, `controlnet_strength`, `controlnet_end` |
| `reference_asset_ids` | – | bis zu 10 | |
| `upsample_prompt` | – | an als Vorgabe | |

Format nach Silhouette: stehende Figur 832 × 1216, Fahrzeug im Querformat 1216 × 832, Objekt oder Icon 1024 × 1024.

### Das Feld `features`

`GET /api/models` und `list_models(detailed=True)` liefern für jedes Modell `features`, damit ein Programm seine
Bedienelemente anpassen kann wie die Weboberfläche: `steps` und `cfg` (Vorgaben), `negative_prompt` (wirkt er?),
`default_negative`, `upsampler`, `references` (Höchstzahl), `bbox`, `img2img`, `mask` (true oder `"reference"`),
`outpaint` (`"mask"`, `"reference"`), `controlnet` (`{model_id, installed, pose}`: nimmt eine Vorlage), `hires`, `text_rendering`, `sizes` (empfohlene Formate), `recommended` (die
gemessenen Bestwerte), `prompt_hint` und `placeholder`, dazu `missing` für optionale Dateien, die noch fehlen.

---

## Bekannte Fallen

- **Historische Fahrzeuge:** Kein Modell kennt die Silhouette eines Panzer IV oder Kübelwagens; mehr Seeds geben nur
  andere Fantasiefahrzeuge. Die Form muss aus einem Foto oder einer Zeichnung kommen: [Aufbau nach
  Vorlage](#aufbau-nach-vorlage).
- **Der Upsampler von FLUX 3 füllt Lücken mit Erfundenem:** was zählt, in den Prompt schreiben und `caption` prüfen.
- **Negativprompt bei FLUX 3, Krea 2 und Lightning:** wirkt nicht. Ausschlüsse positiv formulieren („plain light grey
  background“ statt „no background“).
- **NVFP4 braucht PyTorch mit cu130:** Mit cu128 wird alles drei- bis fünfmal langsamer. Das Setup installiert cu130.
- **Ergebnisse in voller Auflösung prüfen:** Verkleinerte Vorschauen verstecken genau die Fehler, auf die es ankommt,
  etwa einen Seilgriff ohne Loch.

## Für die Wartung

| Was | Wo |
|---|---|
| Katalogeinträge, `features`, Texte | `server/nvai/catalog.py`, englische Texte `catalog_en.py` |
| ComfyUI-Graphen | `server/nvai/workflows.py` (nach ComfyUIs Vorlagen) |
| Upsampler, Box-Logik, Cache | `server/nvai/flux3_prompt.py` (nach BFLs Referenzcode, Apache-2.0) |
| MiniMax H3 | `server/nvai/minimax.py` |
| Ablauf der Aufträge | `server/nvai/jobs.py` |
| MCP-Anleitung und Werkzeugtexte | `server/nvai/mcp_server.py` |
