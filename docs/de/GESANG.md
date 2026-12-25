# Ein Lied mit deiner eigenen Stimme

*English: [../SINGING.md](../SINGING.md)*

Gib NVAI-open ein Lied und eine kurze Aufnahme deiner Stimme, und du singst es: Melodie, Text, Betonung und Begleitung
bleiben, wie sie waren, nur die Stimme wechselt. Singen können musst du nicht, eine gesprochene Aufnahme reicht. Lied
und Stimme bleiben auf deinem Rechner.

![Der Reiter Gesang: ein Lied, ein Abschnitt von 30 Sekunden, deine Stimme, die Tonlage und die Mischung](../images/singing-tab-de.jpg)

Lieder schreibt es nicht. Es braucht ein Lied, in dem schon gesungen wird, zum Beispiel ein eigenes oder eines, dessen
Rechte du hast.

## Schritt für Schritt

1. **Generieren → Gesang.** Beim ersten Mal bietet der Reiter das Modell an, 2,1 GB in einem Download: den Teil, der singt,
   und den, der Gesang und Begleitung trennt.
2. **Lied:** aus dem Verlauf wählen oder hochladen. Zum Ausprobieren „Nur ein Abschnitt“ einschalten und 30 Sekunden
   nehmen, in denen gesungen wird.
3. **Wer singt:** eine von „Meine Stimmen“, eine neue Aufnahme mit dem Mikrofon oder eine Datei. 10 bis 20 Sekunden, eine
   Person, ein ruhiger Raum.
4. **Tonlage:** „Wie im Lied“ behält die ursprüngliche Lage. Liegt das Lied weit weg von deiner Stimme, eine Oktave tiefer
   oder höher probieren; „Automatisch“ sucht die nächste.
5. **Singen lassen.** Danach zwischen der neuen Fassung und dem Original umschalten; der Schalter bleibt an derselben
   Stelle im Lied.
6. **Mischung:** Stimme zu leise, zu viel Echo? „Stimme lauter oder leiser“ und „Raum und Echo“ ändern und noch einmal
   „Singen lassen“. Die Stimme wird dabei nicht neu gerechnet, das dauert nur Sekunden.

![Das Ergebnis: die neue Fassung, der Vergleich mit dem Original und das Herunterladen](../images/singing-result-de.jpg)

## Tipps

- **Eine führende Stimme** klappt am besten. Chöre, zweite Stimmen und starke Effekte auf der Stimme werden unsauber.
- **Eine Zeile klingt seltsam:** die andere Tonlage probieren. Tiefe Enden leiden, wenn das Lied weit unter deiner Stimme
  liegt, hohe Töne, wenn es weit darüber liegt.
- **Die Datei ist schon reiner Gesang:** „Die Datei ist schon reiner Gesang, ohne Musik“ anhaken; dann wird nichts getrennt, und
  das Ergebnis hat keine Begleitung.
- **Selbst mischen:** „Stimme und Begleitung zusätzlich einzeln ablegen“ gibt dir beides als Dateien.
- **Im Studio:** ein Projekt wählen, dann liegt das Lied in seinem Ordner. Es kommt wie jeder andere Ton auf eine
  Tonspur, auch als Song eines [Musikvideos](MUSIKVIDEO.md); mit einer Figur, die dir ähnlich sieht, folgen die Lippen
  deiner Stimme.

## Zeit und Grafikkarte

Gemessen auf einer RTX 5060 Ti 16 GB:

| Was | Zeit |
|---|---|
| 30 Sekunden eines Lieds | rund 110 s |
| 2:33 min, ein ganzes Lied | rund 6,5 min |
| dasselbe mit „Schnell anhören“ (ein Durchgang statt sechs) | gut 2 min |
| andere Stimme für die 30 Sekunden (die Trennung bleibt) | rund 85 s |
| nur Lautstärke oder Raum geändert, 30 Sekunden | rund 8 s |

Alles rechnet über Vulkan auf jeder Karte, die NVAI-open unterstützt, NVIDIA, AMD Radeon und Intel, und braucht rund 3 GB
freien Grafikspeicher für 30 Sekunden und 5 GB für 2,5 Minuten; bei weniger schneidet NVAI-open das Lied an leisen Stellen
und setzt es wieder zusammen.

## So funktioniert es

1. Mel-Band RoFormer trennt Gesang und Begleitung.
2. Hall und Echo gehen aus dem Gesang heraus, sonst sänge die neue Stimme sie mit.
3. SoulX-Singer gibt dem Gesang den Klang deiner Stimme, sechsmal mit verschiedenen Seeds.
4. Für jede Zeile behält NVAI-open den Durchgang, der der Melodie am saubersten folgt.
5. Die neue Stimme wird mit der Begleitung gemischt und bekommt etwas Raum; das Lied ist am Ende so laut wie vorher.

Geprüft mit einem englischen Lied. Der Hersteller von SoulX-Singer nennt Chinesisch, Englisch und Kantonesisch; andere
Sprachen können gehen, das Ergebnis anhören.

## Rechte

Nimm nur deine eigene Stimme oder die von jemandem, der zugestimmt hat. Veröffentlichen darfst du das Ergebnis nur mit den
Rechten am Lied, und es gehört als KI-Musik gekennzeichnet.

## Für Agenten und Programme

MCP: `sing_with_voice(song_asset_id, voice_asset_id, start_s=…, end_s=…)`, mit `song_path` und `voice_path` für lokale
Dateien. REST:

```bash
curl -X POST http://127.0.0.1:8100/api/generate/singing -H "Content-Type: application/json" -d '{
  "song_asset_id": "<Lied>", "voice_asset_id": "<Aufnahme>", "start_s": 60, "end_s": 90}'
```

Weitere Angaben: `pitch` („original“, „octave_down“, „octave_up“, „auto“), `quality` („best“ oder „fast“), `voice_db` (−9 bis 9),
`room` (0 bis 2), `vocals_only`, `stems`, `project_id`. `GET /api/singing` nennt, was noch fehlt, `POST /api/singing/setup`
lädt es.

## Lizenzen

SoulX-Singer von Soul AI Lab (Apache-2.0), gerechnet über audio.cpp (Apache-2.0); Mel-Band RoFormer von Kimberley Jensen
(MIT).
