import type { ModelInfo } from '../api'
import { t } from '../i18n'

export type RecommendationMode = 'image' | 'audio' | 'speech' | 'video' | '3d' | 'restore' | 'vhs' | 'lora' | 'audiolab'

// Empfohlene Einstellungen je Reiter (seit 0.5.11, Nutzerwunsch): nur Gemessenes, Zahlen von einer RTX 5060 Ti.
// Quelle und Belege: CLAUDE.md bzw. docs/AGENTS_MCP.md ("Recommended settings at a glance") -- beide
// zusammen mit dieser Liste pflegen.
type Tip = { head: string; text: string }

const TIPS: Record<RecommendationMode, Tip[]> = {
  image: [
    {
      head: t('Modell nach Aufgabe', 'Model by task'),
      text: t(
        'Qwen-Image-2512 (volle Fassung) für Endassets, Schrift im Bild und Konstruktion, rund 53 s. '
          + 'FLUX 3 zum Bearbeiten und mit Referenzbildern, 8–20 s. Krea 2 für Fotos mit wenig KI-Look, rund 11 s. '
          + 'MOSS-Image für Plakate, Schilder und Grafiken mit Schrift, rund 51 s.',
        'Qwen-Image-2512 (full version) for final assets, text in the image and construction, about 53 s. '
          + 'FLUX 3 for editing and reference images, 8–20 s. Krea 2 for photos with little AI look, about 11 s. '
          + 'MOSS-Image for posters, signs and graphics with text, about 51 s.',
      ),
    },
    {
      head: t('Jeveration: erst Entwürfe, dann fertigstellen', 'Jeveration: drafts first, then finish'),
      text: t(
        'Acht Entwürfe in 512 × 512 in rund 2 s (0,15 s je Bild); Schrift gelingt dabei nicht. „⇧ Fertigstellen“ gibt den '
          + 'gewählten mit Änderungsgrad 0,55 an Qwen-Image-2512, mit der Wuli-Turbo-LoRA in 4 Schritten (rund 22 s): '
          + 'Anordnung und Licht blieben, der Blickwinkel in 4 von 6 Bildern, „SUPPLIES“ stand in 5 von 6 richtig. Bei 0,70 '
          + 'fehlte ein Deckel, ab 0,85 kippt der Blickwinkel.',
        'Eight drafts at 512 × 512 in about 2 s (0.15 s per image); lettering does not work there. “⇧ Finish” hands the '
          + 'picked one to Qwen-Image-2512 at denoise 0.55, with the Wuli Turbo LoRA in 4 steps (about 22 s): layout and '
          + 'light stayed, the angle in 4 of 6 images, “SUPPLIES” was right in 5 of 6. At 0.70 a lid went missing, from 0.85 '
          + 'the angle changes.',
      ),
    },
    {
      head: t('MOSS-Image: das fertige Bild beschreiben', 'MOSS-Image: describe the finished picture'),
      text: t(
        'Schrift wörtlich in Anführungszeichen mit Ort und Schriftart. Bei 50 Schritten lassen: Die Kistenseile liefen '
          + 'dann in drei von drei Bildern durch Bohrungen, mit 25 Schritten (28 s) in zwei von drei.',
        'Text word for word in quotation marks with position and typeface. Leave it at 50 steps: the crate ropes then '
          + 'passed through drilled holes in three of three images, with 25 steps (28 s) in two of three.',
      ),
    },
    {
      head: t('Format nach Silhouette', 'Size by silhouette'),
      text: t(
        'Stehende Figur 832 × 1216, Fahrzeug 1216 × 832, Objekt 1024 × 1024. Im Quadrat verlieren Figuren eher die Füße.',
        'Standing figure 832 × 1216, vehicle 1216 × 832, object 1024 × 1024. In a square, figures tend to lose their feet.',
      ),
    },
    {
      head: t('Prompt in ganzen englischen Sätzen', 'Prompt in full English sentences'),
      text: t(
        'Erst Stil, dann Motiv mit Material und Zustand, dann Licht und Hintergrund. Schrift in Anführungszeichen, '
          + 'Konstruktion ausdrücklich („rope handles pass through drilled holes“). Keine (wort:1.3)-Klammern.',
        'Style first, then the subject with material and condition, then light and background. Text in quotation '
          + 'marks, construction spelled out (“rope handles pass through drilled holes”). No (word:1.3) brackets.',
      ),
    },
    {
      head: t('FLUX 3: genaue Bauweise ohne Ausbauer', 'FLUX 3: exact construction without the upsampler'),
      text: t(
        'Müssen Bauweise, Anzahl oder Blickrichtung genau stimmen, „Prompt ausbauen lassen“ abschalten und den Prompt in '
          + 'ganzen Sätzen schreiben: Mit Ausbauer bekam eine Angelrute in 4 von 6 Bildern eine zweite Schnur, ohne ihn '
          + 'in 0 von 2.',
        'If construction, counts or gaze must be exact, switch off “Expand the prompt” and write the prompt in whole '
          + 'sentences: with the upsampler a fishing rod got a second line in 4 of 6 images, without it in 0 of 2.',
      ),
    },
    {
      // seit 1.11.0, gemessen 25.12.2026 mit zwei Skizzen, einer Haltung, Umrissen und einer Tiefenkarte (notizen/bilder.md)
      head: t('Aufbau nach Vorlage: Skizze mit 50 %', 'Structure from a template: a sketch at 50 %'),
      text: t(
        'Soll etwas genau an seinem Platz stehen, gib eine Skizze, ein Foto oder eine Tiefenkarte vor; Qwen-Image-2512 rechnet das. '
          + 'Lass „Wie streng“ auf der Vorwahl: Skizzen mit 80 % wurden flach wie ausgeschnitten, mit 50 % stand alles am selben '
          + 'Platz und hatte Licht und Tiefe. Rund 40 % mehr Zeit.',
        'If things must stand exactly in their place, give a sketch, a photo or a depth map; Qwen-Image-2512 computes it. Leave '
          + '“How strict” at the preselection: sketches at 80 % came out flat as if cut out, at 50 % everything stood in the same '
          + 'place and had light and depth. About 40 % more time.',
      ),
    },
    {
      // Gemessen an zwei Startbildern eines Musikvideos gegen FLUX 3 (vier Referenzen, gleiche Prompts und Seeds)
      head: t('MiniMax H3-Image: Richtung und Bauweise', 'MiniMax H3-Image: direction and construction'),
      text: t(
        'In EU, UK, Südkorea und USA nur mit eigener Lizenz. Bei zwei Startbildern mit vier Referenzen stimmten '
          + 'Fahrtrichtung und Bauweise (Truck folgt, Gurtgeschirr im Rahmen) in 8 von 8 Bildern, bei FLUX 3 in 1 von 4; '
          + 'Figuren trafen beide. Zwei Bilder 149–165 s statt 116–119 s, Farben kräftiger. Referenzen heißen '
          + '<Picture 1>, <Picture 2> …; die Character-Swap-LoRA tauscht eine Person gegen eine Karte (rund 1 MP).',
        'In the EU, UK, South Korea and USA only with a separate license. On two start images with four references, '
          + 'driving direction and construction (the truck follows, a harness in the frame) were right in 8 of 8 '
          + 'pictures, with FLUX 3 in 1 of 4; both matched the characters. Two pictures 149–165 s instead of 116–119 s, '
          + 'stronger colors. References are <Picture 1>, <Picture 2> …; the Character Swap LoRA replaces a person '
          + 'with a card (about 1 MP).',
      ),
    },
    {
      head: t('Krea 2: Bildausschnitt nennen', 'Krea 2: state the framing'),
      text: t(
        'Ohne „medium shot from the waist up, his whole head inside the frame“ fehlte der Kopf in drei von drei '
          + 'Bildern, mit dem Satz in keinem von zwei.',
        'Without “medium shot from the waist up, his whole head inside the frame” the head was cut off in three '
          + 'of three images, with it in none of two.',
      ),
    },
    {
      head: t('Z-Image Turbo (Vulkan): Platz über dem Kopf', 'Z-Image Turbo (Vulkan): space above the head'),
      text: t(
        'Mit „medium shot from the waist up, his whole head inside the frame with space above it“ war der Kopf in vier '
          + 'von vier Bildern ganz drin, ohne den Satz in keinem, auch nicht im Hochformat.',
        'With “medium shot from the waist up, his whole head inside the frame with space above it” the whole head '
          + 'was in four of four images, without it in none, not even in portrait format.',
      ),
    },
    {
      head: t('Kleine Gesichter: Augen prüfen', 'Small faces: check the eyes'),
      text: t(
        'Bei ganzen Figuren in 1920 × 1088 ist der Kopf rund 100 px groß; FLUX 3 malte die Augen dann schief oder '
          + 'ungleich (alle Kandidaten zweier Reihen). Ab den Knien oder näher zeigen und die Augen in voller Größe prüfen. '
          + 'NVAI misst den Augenabstand jedes Bildes (bei 1080 Zeilen): Unter 40 px zerfiel das Gesicht im Video, sobald '
          + 'sich der Kopf bewegte (34 px: 2 von 2), ab etwa 70 px hielt es auch beim Singen und Brüllen. Dann näher neu '
          + 'erzeugen, nur mit den Personen, die es braucht; Nachrechnen unter 30 px machte das Gesicht schief.',
        'With whole figures in 1920 × 1088 the head is about 100 px; FLUX 3 then drew uneven or crooked eyes (every '
          + 'candidate in two batches). Show people from the knees up or closer and check the eyes at full size. '
          + 'NVAI measures the distance between the eyes in every image (at 1080 rows): under 40 px the face fell apart in '
          + 'the video as soon as the head moved (34 px: 2 of 2), from about 70 px it held even while singing and '
          + 'shouting. Then make the shot again closer, with only the people it needs; recomputing under 30 px made the '
          + 'face crooked.',
      ),
    },
    {
      // seit 1.9.16 (Stile, gemessen 23.12.2026 mit FLUX 3 Klein)
      head: t('Person aus einem Foto als Trickfilmfigur', 'A person from a photo as an animated character'),
      text: t(
        'Im Studio unter Projekt → Aussehen einen Stil wählen, dann unter „Charakterblätter“ eine Karte mit dem Foto. „Aus '
          + 'dem Foto beschreiben“ nennt die ganze Kleidung bis zu den Schuhen, sonst sieht sie in jeder Ansicht anders aus. '
          + 'Erst das Hauptbild, dann die Ansichten, rund 30 s je Bild (FLUX 3 Klein). Zwei Testkinder blieben in allen '
          + 'Ansichten und zusammen in einer Szene erkennbar. Den Stil nicht in die Prompts schreiben, er kommt von selbst.',
        'In the Studio choose a style under Project → Look, then make a card with the photo under “Character sheets”. '
          + '“Describe from the photo” names the whole outfit down to the shoes, otherwise it looks different in every view. '
          + 'Main image first, then the views, about 30 s per picture (FLUX 3 Klein). Two test children stayed recognizable '
          + 'in all views and in a scene together. Leave the style out of the prompts, it is added by itself.',
      ),
    },
    {
      head: t('FLUX 3 bearbeiten: Ausschnitt halten', 'FLUX 3 edits: keep the framing'),
      text: t(
        'Nur das Bild selbst als Referenz, den Ausschnitt nennen („framed from the knees up, exactly as large as in the '
          + 'image“) und nichts außerhalb erwähnen: Mit „black boots“ zoomte FLUX auf den ganzen Körper heraus (2 von 2), '
          + 'ein zweites Referenzbild gab seinen eigenen Ausschnitt vor.',
        'Only the image itself as reference, name the framing (“framed from the knees up, exactly as large as in the '
          + 'image”) and mention nothing outside it: with “black boots” FLUX zoomed out to the whole body (2 of 2), a '
          + 'second reference image imposed its own framing.',
      ),
    },
    {
      head: t('Etwas aus einem fertigen Bild entfernen', 'Removing something from a finished picture'),
      text: t(
        'Nennen, was dahinter sichtbar wird („the driver sits at the wheel“), sonst bleiben die Sitze leer. Die Kanten '
          + 'des Entfernten in voller Größe ansehen: Drähte, eine Strebe und ein Rautenmuster blieben in 4 von 20 Bildern; '
          + 'Reste mit einer Maske füllen (außen bleibt das Bild pixelgleich), das gelang 4 von 4.',
        'Name what becomes visible behind it (“the driver sits at the wheel”), otherwise the seats stay empty. Look at '
          + 'the edges of the removed part at full size: wires, a strut and a diamond pattern stayed in 4 of 20 pictures; '
          + 'fill leftovers with a mask (everything outside stays pixel for pixel), that worked 4 of 4.',
      ),
    },
    {
      head: t('Mit einer Maske füllen (FLUX 3)', 'Filling with a mask (FLUX 3)'),
      text: t(
        'Im Prompt nur beschreiben, was in die Fläche gehört (Material, Form, was dahinter liegt), nicht das ganze Bild: '
          + 'ein Prompt fürs ganze Bild kam 2 von 2 Mal als ganze Szene im Kleinen in der Fläche zurück, nur die Fläche '
          + 'beschrieben war 2 von 2 sauber. Die Maske eng halten, aber mit Platz für das Neue (eine stehende Person: bis '
          + 'über den Kopf, sonst wird er abgeschnitten). Eine Person einsetzen: ihr Porträt als Referenz dazu („the man '
          + 'from the second image …“), unter Generieren → Bild per „Fläche füllen (Rechteck)“ und Karte aus dem Projekt; '
          + 'nur in Worten beschrieben kam 2 von 2 ein fremdes Gesicht.',
        'Describe only what belongs in the area (material, shape, what lies behind it), not the whole picture: a prompt '
          + 'for the whole picture came back as the entire scene in miniature inside the area 2 of 2 times, describing '
          + 'the area alone was clean 2 of 2. Keep the mask tight, but leave room for what comes in (a standing person: '
          + 'up to above the head, otherwise it gets cut off). To put a person in, add their portrait as a reference (“the '
          + 'man from the second image …”), under Generate → Image with “Fill an area (rectangle)” and a card from the '
          + 'project; described in words only, the face was a stranger’s 2 of 2 times.',
      ),
    },
    {
      head: t('Gegenlicht tief setzen', 'Put the backlight low'),
      text: t(
        'Ein Licht auf Kopfhöhe im Dunst hinter der Person leuchtete durch Haar und Helm. „the floodlight is low, close '
          + 'to the ground behind him … the haze around his head stays dark“ hielt den Kopf klar (4 von 4).',
        'A light at head height in haze behind the person glowed through hair and helmet. “the floodlight is low, '
          + 'close to the ground behind him … the haze around his head stays dark” kept the head clear (4 of 4).',
      ),
    },
    {
      head: t('Mehrere Kandidaten', 'Several candidates'),
      text: t(
        'Zum Auswählen 4 Bilder in einem Auftrag statt vier einzeln (einmal Modell laden) und in voller Größe '
          + 'vergleichen, nicht an Vorschaubildern.',
        'To choose, make 4 images in one job instead of four separate ones (the model loads once) and compare '
          + 'them at full size, not as thumbnails.',
      ),
    },
    {
      head: t('Lizenz', 'License'),
      text: t(
        'Qwen-Image-2512 und MOSS-Image sind frei (Apache-2.0). FLUX 3 kommerziell nur unter 5 Mio. US-$ '
          + 'Jahresumsatz, Krea 2 unter 1 Mio. US-$, jedes Bild vor dem Veröffentlichen prüfen.',
        'Qwen-Image-2512 and MOSS-Image are free (Apache-2.0). FLUX 3 commercially only below US$5M annual revenue, '
          + 'Krea 2 below US$1M; review every image before publishing.',
      ),
    },
  ],
  speech: [
    {
      head: t('Deine eigene Stimme: selbst aufnehmen', 'Your own voice: record it yourself'),
      text: t(
        'Den vorgeschlagenen Text im normalen Ton bis zum Ende vorlesen (rund 10 s), in der Sprache, in der die Stimme später '
          + 'spricht. Danach steht sie in jedem Projekt unter „Meine Stimmen“. „Akzent oder Dialekt“: Behalten klingt wie du (Qwen3-TTS, gemessen 0,93–0,97 ähnlich), entfernen lässt '
          + 'nur den Klang deiner Stimme übrig (Chatterbox, 0,79–0,88). Mach von beidem eine Probe und hör sie dir an. Länger aufnehmen '
          + 'macht nicht ähnlicher (4,5 bis 26 s: 0,93–0,94), aber gleichmäßiger von Satz zu Satz.',
        'Read the suggested text aloud to the end in your normal tone (about 10 s), in the language the voice will speak '
          + 'later. It then stands under “My voices” in every project. “Accent or dialect”: keep it sounds like you (Qwen3-TTS, measured 0.93–0.97 similar), remove it leaves '
          + 'only the sound of your voice (Chatterbox, 0.79–0.88). Make a sample of both and listen. A longer recording is not more '
          + 'similar (4.5 to 26 s: 0.93–0.94), but steadier from sentence to sentence.',
      ),
    },
    {
      head: t('Stimme einer echten Person: Chatterbox', 'A real person\'s voice: Chatterbox'),
      text: t(
        '„aus einer Aufnahme“ und die Sprache wählen (auch Türkisch und 18 weitere): Chatterbox sucht das beste 10-s-Stück '
          + 'selbst, rechnet drei Takes und legt den besten nach vorn. Gemessen: 0,90–0,96 Ähnlichkeit zum echten '
          + 'Sprecher, Qwen3-TTS 0,47–0,95; falsche Wörter (oft Namen) rutschen nach hinten. Am besten 8–10 s '
          + 'durchgehend gesprochen, ohne Musik. Ausdruck „angespannt“ für laute Sätze.',
        'Choose “from a recording” and the language (Turkish and 18 more too): Chatterbox finds the best 10 s itself, '
          + 'renders three takes and puts the best first. Measured: 0.90–0.96 similarity to the real speaker, Qwen3-TTS '
          + '0.47–0.95; wrong words (often names) move to the back. Ideally 8–10 s of continuous speech, no music. '
          + 'Expression “tense” for loud lines.',
      ),
    },
    {
      head: t('Für Videos mit echten Personen', 'For videos with real people'),
      text: t(
        'LTX-2.5 erfindet jede Stimme neu (gemessen 0,76 zu einem echten Sprecher). Erst den Satz hier sprechen, den '
          + 'besten Take wählen, dann unter Video „Ton vorgeben“: Die Lippen folgen ihm. LTX bewegt sie von sich aus bis zu 0,25 s '
          + 'zu früh, NVAI gleicht das seit 1.11.0 aus.',
        'LTX-2.5 invents every voice anew (measured 0.76 to a real speaker). Speak the line here first, pick the best '
          + 'take, then use it under Video as “Given sound”: the lips follow it. On its own LTX moves them up to 0.25 s too '
          + 'early, NVAI corrects that since 1.11.0.',
      ),
    },
    {
      head: t('Stimme beschreiben: Qwen3-TTS', 'Describe the voice: Qwen3-TTS'),
      text: t(
        'Ein Satz mit Geschlecht, Alter, Tonlage, Tempo und Stimmung („eine ruhige, tiefe Männerstimme, etwa fünfzig, '
          + 'warm und leicht rau“). Gemessen: 5,8 s deutsche Sprache in 2,3 s, Whisper erkannte jedes Wort.',
        'One sentence with gender, age, pitch, pace and mood (“a calm, deep male voice, about fifty, warm and slightly '
          + 'rough”). Measured: 5.8 s of German speech in 2.3 s, Whisper recognized every word.',
      ),
    },
    {
      head: t('Eine Stimme für viele Sätze', 'One voice for many sentences'),
      text: t(
        'Jeder Seed klingt anders. Die beste Probe als Aufnahme wählen, mit ihrem Text; dann klingen alle weiteren Sätze '
          + 'gleich. Im Studio heißt das „Gleiche Stimme wie“.',
        'Every seed sounds different. Choose the best take as the recording, with its text; then all further '
          + 'sentences sound the same. In the Studio this is “Same voice as”.',
      ),
    },
    {
      head: t('Ein Foto spricht (TalkingHead)', 'A photo speaks (TalkingHead)'),
      text: t(
        'Ein Foto unter „Foto, das spricht“: Erst entsteht die Stimme, dann bewegt TalkingHead Lippen, Kopf und Lider. '
          + 'Ein Gesicht von vorn, Mund geschlossen. Gemessen: 7,8 s Sprache in 42 s („Genau“) bzw. 17 s („Schnell“). '
          + 'Trainiert auf Englisch und Nepali; bei anderen Sprachen das Ergebnis ansehen. Höchstens 30 s.',
        'A photo under “Photo that speaks”: first the voice is made, then TalkingHead moves lips, head and eyelids. One '
          + 'face from the front, mouth closed. Measured: 7.8 s of speech in 42 s (“Exact”) or 17 s (“Fast”). Trained '
          + 'on English and Nepali; with other languages, check the result. At most 30 s.',
      ),
    },
    {
      head: t('Jemand spricht im Video: LongCat', 'Someone speaks in a video: LongCat'),
      text: t(
        'Unter „Video“ mit Startbild und Aufnahme: Lippen, Zähne, Mimik und Hände folgen dem Ton. Gemessen gegen den '
          + 'gefilmten Mund des Sprechers: Übereinstimmung 0,94, LTX-2.5 0,81 bis 0,86. 4 s in 1280 × 704 in rund 6,5 Minuten '
          + 'auf einer RTX 5060 Ti mit 16 GB.',
        'Under “Video” with a start image and a recording: lips, teeth, expression and hands follow the sound. Measured '
          + 'against the filmed mouth of the speaker: 0.94 correlation, LTX-2.5 0.81 to 0.86. 4 s at 1280 × 704 in about 6.5 minutes '
          + 'on an RTX 5060 Ti with 16 GB.',
      ),
    },
    {
      head: t('Lizenz', 'License'),
      text: t(
        'Apache-2.0, kommerziell ohne Umsatzgrenze. Stimmen nur aus Aufnahmen übernehmen, deren Sprecher zugestimmt '
          + 'haben.',
        'Apache-2.0, commercial use without a revenue cap. Only take voices over from recordings whose speakers '
          + 'agreed.',
      ),
    },
  ],
  audio: [
    {
      head: t('Soundeffekte: Stable Audio Open', 'Sound effects: Stable Audio Open'),
      text: t(
        'Den Klang beschreiben, nicht die Musik („heavy metal sword clash, single impact, dry studio recording“), '
          + '3–8 s, rund 12 s Rechenzeit. Sag, was womit zusammenstößt und wie es aufgenommen ist („knuckles on wood, close '
          + 'recording in a quiet room“): Ein Klopfen gelang so in 9 von 24 statt in 10 von 74 Fassungen. Genau zählen kann '
          + 'das Modell nicht, also mehrere machen.',
        'Describe the sound, not music (“heavy metal sword clash, single impact, dry studio recording”), 3–8 s, '
          + 'about 12 s to compute. Say what touches what and how it was recorded (“knuckles on wood, close recording in a '
          + 'quiet room”): a knock came out well in 9 of 24 versions that way instead of 10 of 74. The model cannot count, so '
          + 'make several.',
      ),
    },
    {
      head: t('Instrumental bis 5 Minuten: Stable Audio 3', 'Instrumentals up to 5 minutes: Stable Audio 3'),
      text: t(
        'Ein Satz mit Gattung, Instrumenten und Stimmung, dann „BPM: 100.“; kein Gesang. 60 s in rund 10 s.',
        'One sentence with genre, instruments and mood, then “BPM: 100.”; no vocals. 60 s in about 10 s.',
      ),
    },
    {
      head: t('Ein Lied mit deiner Stimme: Werkzeug „Gesang“', 'A song in your voice: the “Singing” tool'),
      text: t(
        'Ein vorhandenes Lied, neu gesungen mit deiner Stimme; gesprochen aufnehmen reicht. Erst 30 s probieren (rund 110 s), dann '
          + 'das ganze Lied (2:33 min in rund 6,5 min). Eine führende Stimme, keine Chöre.',
        'An existing song, sung again in your voice; a spoken recording is enough. Try 30 s first (about 110 s), then the whole '
          + 'song (2:33 min in about 6.5 min). One lead voice, no choirs.',
      ),
    },
    {
      head: t('Lautheit', 'Loudness'),
      text: t(
        'Ergebnisse liegen bei −12 bis −17 LUFS mit Limiter. Für ein Video auf −14 LUFS normalisieren.',
        'Results come out at −12 to −17 LUFS with a limiter. Normalize to −14 LUFS for a video.',
      ),
    },
  ],
  video: [
    {
      head: t('LTX-2.5 auf RTX 30/40 bis 16 GB: W4A8', 'LTX-2.5 on RTX 30/40 with up to 16 GB: W4A8'),
      text: t(
        'Dort passt INT8 nicht in den Grafikspeicher; die W4A8-Fassung (12,5 GB) ist vorgewählt. Gemessen auf einer RTX 5060 Ti: '
          + 'so schnell wie NVFP4 (720p 60 statt 62 s), gleichwertiges Bild, 4,5 GB weniger Arbeitsspeicher.',
        'INT8 does not fit into the graphics memory there; the W4A8 version (12.5 GB) is preselected. Measured on an RTX 5060 '
          + 'Ti: as fast as NVFP4 (720p 60 instead of 62 s), an equivalent picture, 4.5 GB less system memory.',
      ),
    },
    {
      head: t('LTX-2.5: Bild und Ton in einem Durchgang', 'LTX-2.5: picture and sound in one pass'),
      text: t(
        '5 s in 1920 × 1088 in höchster Qualität (DFR, vorgewählt) dauern auf einer RTX 5060 Ti rund 107 s, 8 s rund 172 s, 15 s rund 6:15 min. Am '
          + 'Stück gehen auf NVIDIA-Karten ab RTX 30 bis 20 s mit 16 GB und 10 s mit 8 GB. Der erste Clip braucht rund 25 s länger, bis das Modell geladen ist. '
          + 'Mit „Entwurf zuerst“ steht die Bewegung nach rund 38 s, „⇧ Final“ rechnet genau diesen Clip fertig.',
        '5 s at 1920 × 1088 at the best quality (DFR, preselected) take about 107 s on an RTX 5060 Ti, 8 s about 172 s, 15 s about 6:15 min. In '
          + 'one go, NVIDIA cards from the RTX 30 on hold up to 20 s with 16 GB and 10 s with 8 GB. The first clip takes about 25 s longer, until the model is loaded. '
          + 'With “Draft first” you see the motion after about 38 s, and “⇧ Final” finishes exactly this clip.',
      ),
    },
    {
      head: t('Jemand spricht deine Aufnahme: LongCat', 'Someone speaks your recording: LongCat'),
      text: t(
        'Startbild mit einer Person von vorn, dazu klare Sprache ohne Musik, höchstens 20 s. Im Prompt Haltung, Blick, Hände und '
          + 'eine ruhige Kamera nennen, nicht den Satz. Die Lippen sitzen genauer als bei LTX-2.5, dafür rechnet es '
          + 'länger: in 1280 × 704 mit Spark (vorgewählt) 4 s in rund 6,5 und 6 s in rund 10,5 Minuten auf einer RTX 5060 Ti.',
        'A start image with one person from the front, plus clear speech without music, at most 20 s. In the prompt name posture, '
          + 'gaze, hands and a calm camera, not the line. The lips are more exact than with LTX-2.5, but it computes '
          + 'longer: at 1280 × 704 with Spark (preselected) 4 s take about 6.5 and 6 s about 10.5 minutes on an RTX 5060 Ti.',
      ),
    },
    {
      head: t('LTX-2.5: Startbild-Kompression 33', 'LTX-2.5: start image compression 33'),
      text: t(
        'Je mehr sich bewegen soll (Fahrzeuge, Staub, Hintergrund), desto mehr hilft eine stärkere Kompression des '
          + 'Startbilds: Mit 33 statt 18 bewegte sich das Bild an drei Fahrzeug-Einstellungen 1,3- bis 2,7-mal so stark, '
          + 'der Hintergrund bis 3,5-mal, Gesichter blieben gleich stabil. Vorgabe seit 1.9.2, unter „Feineinstellung“ '
          + 'änderbar; 0 hält sich am engsten an das Startbild.',
        'The more should move (vehicles, dust, background), the more a stronger compression of the start image helps: '
          + 'with 33 instead of 18 the picture moved 1.3 to 2.7 times as much on three vehicle shots, the background up '
          + 'to 3.5 times, faces stayed equally stable. Default since 1.9.2, adjustable under “Advanced settings”; 0 '
          + 'stays closest to the start image.',
      ),
    },
    {
      // Gemessen 11.12.2026 (notizen/gpu.md): derselbe 1080p-DFR-Clip 164 s ohne, 328 s mit 3–5 GB Browser-Last
      head: t('Grafikspeicher: Video-Tabs zu', 'Video memory: close video tabs'),
      text: t(
        'Während langer Videoläufe keine Browser-Tabs offen halten, die viele Videos zeigen oder abspielen: Derselbe '
          + '1080p-Clip brauchte bei freier Karte 164 s, 328 s, solange der Browser 3–5 GB hielt. Studio und Verlauf '
          + 'zeigen seit 1.9.2 Standbilder statt Video-Vorschauen (vorher rund 32 MB je Vorschau).',
        'Keep browser tabs that show or play many videos closed during long video renders: the same 1080p clip took '
          + '164 s with the card free and 328 s while the browser held 3–5 GB. Since 1.9.2 the Studio and History show '
          + 'still pictures instead of video previews (before: about 32 MB per preview).',
      ),
    },
    {
      head: t('LTX-2.5: Anlauf nach dem Startbild', 'LTX-2.5: the ramp after the start image'),
      text: t(
        'Nach dem Startbild steht das Bild 0,6–1,2 s, bevor es sich bewegt (gemessen an 21 Clips). Das Studio erzeugt '
          + 'Szenen mit Startbild deshalb 1,4 s länger und steigt im Schnitt danach ein (Projekt: „Vorlauf nach dem '
          + 'Startbild“); die Handlung als schon laufend beschreiben („is singing“), nicht „starts to“. Der Prüfschritt '
          + 'meldet, was ab dem Einstieg noch steht.',
        'After the start image the picture stands for 0.6–1.2 s before it moves (measured on 21 clips). The Studio '
          + 'therefore generates scenes with a start image 1.4 s longer and starts the clip after that (project: '
          + '“Lead-in after the start image”); write the action as already going (“is singing”), not “starts to”. The '
          + 'take check reports what still stands from the in-point.',
      ),
    },
    {
      // Musikvideo (seit 1.9.3; gemessen am Music Clip: 59 s, 43 Einstellungen)
      head: t('Musikvideo: Lippen zum echten Song', 'Music video: lips to the real song'),
      text: t(
        'Song auf A1, dann je Szene „♪ Zum Song“: „Lippensynchron“ nur, wo jemand mit sichtbarem Mund singt (mit Gesang '
          + 'im Ton singt jeder sichtbare Mund mit), sonst „Nur Begleitung“ (Song ohne Gesang, 2,7 s Vorlauf: So waren Hände '
          + 'in 8 von 12 Entwürfen im Takt, vorher in keinem von 5). Trifft ein Take den Takt nicht, hilft ein anderer Seed. '
          + 'Song später verschoben: „Alle Clips an den Song angleichen“. Klare Augen beim Singen: '
          + 'kein Rütteln im Prompt, Kamera fest, „His eyes stay wide open and he looks straight into the camera.“ (7 von 7 '
          + 'Nahaufnahmen); Startbild-Kompression 18 statt 33 half dabei nicht.',
        'Song on A1, then per scene “♪ To the song”: “Lip sync” only where someone sings with the mouth visible (with '
          + 'vocals in the sound every visible mouth sings along), otherwise “Backing only” (the song without vocals, a '
          + '2.7 s lead-in: hands kept the beat in 8 of 12 drafts, before in none of 5). If a take misses the beat, another '
          + 'seed helps. Song moved later: “Align all clips to the song”. Clear '
          + 'eyes while singing: no shaking in the prompt, the camera fixed, “His eyes stay wide open and he looks straight '
          + 'into the camera.” (7 of 7 close-ups); start image compression 18 instead of 33 did not help.',
      ),
    },
    {
      // Gemessen 12.12.2026 (notizen/gpu.md, Musikvideo-Shorts in 1088 × 1920 mit DFR): 5,7 s 12,8–16,0 min, bis 5 s
      // 2,8–4,8 min; der doppelte Vorlauf der Song-Clips (bis 1.9.4) machte 4-s-Bestellungen zu 5,7 s. Seit 1.10.0
      // (ohne Auslagern, LTX_MP_FRAMES) hielt DFR auf 16 GB 8,5 s, seit 1.16.0 20 s (LTX_MP_FRAMES_OWN); Vorlauf der Musiker: f728
      head: t('Musikvideo auf 16 GB: Länge samt Vorlauf', 'Music video on 16 GB: length with the lead-in'),
      text: t(
        'Szenen mit Startbild rechnet das Studio 1,4 s länger, wer zum Lied spielt, 2,7 s (den Vorlauf überspringt der '
          + 'Schnitt). In 1080p mit höchster Qualität tragen 16 GB 20 s am Stück, 8 GB 10 s (NVIDIA ab RTX 30): auf der RTX 5060 Ti '
          + '5 s in 1:47 min, 8 s in 2:52, 15 s in 6:15 min; Längeres lagert aus und kriecht. Bis 1.9.4 bekamen Song-Clips den Vorlauf doppelt (seit 1.9.5 behoben; „An den Song angleichen“ findet auch '
          + 'die alten).',
        'The Studio renders scenes with a start image 1.4 s longer, players in a music video 2.7 s (the edit skips the '
          + 'lead-in). At 1080p with the best quality 16 GB hold 20 s in one go, 8 GB 10 s (NVIDIA from RTX 30): on the RTX 5060 Ti '
          + '5 s took 1:47 min, 8 s 2:52, 15 s 6:15 min; anything longer spills over and crawls. Up to 1.9.4 song clips got the lead-in twice (fixed in 1.9.5; “Align to the song” finds the old ones too).',
      ),
    },
    {
      head: t('Prompt als ein Absatz im Präsens', 'Prompt as one paragraph in the present tense'),
      text: t(
        'Einstellung, Ort und Licht, Handlung, Kamera, dann der Ton; Gesprochenes in Anführungszeichen. Laute '
          + 'Geräuschquellen ausdrücklich nennen: leise beschriebene Umgebung kam fast unhörbar (−41 bis −52 LUFS); '
          + 'solchen Ton hebt NVAI-open auf −23 LUFS an.',
        'Shot, place and light, action, camera, then the sound; spoken lines in quotation marks. Name loud sound '
          + 'sources explicitly: surroundings described as soft came out almost inaudible (−41 to −52 LUFS); '
          + 'NVAI-open raises such sound to −23 LUFS.',
      ),
    },
    {
      head: t('Bewegung im Hintergrund nennen', 'Name the motion in the background'),
      text: t(
        'Es bewegt sich, was der Prompt nennt. Nur mit Startbild und beschriebener Bewegung zogen Wasser und Rauch; '
          + 'eine Nachtstraße mit fester Kamera und ohne einen solchen Satz stand still. Dunst, Regen, Lichter in '
          + 'Pfützen oder eine langsame Kamerafahrt ausdrücklich beschreiben. Ein kleines Motiv blieb mit ein paar '
          + 'Worten sitzen; mit „Prompt ausbauen“ flog derselbe Schmetterling los (0,13 gegen 0,83 px je Bild). '
          + 'Endbild und Schleife halten den Hintergrund trotzdem fest.',
        'Only what the prompt names moves. With just a start image and the motion described, water and smoke moved; '
          + 'a night street with a locked-off camera and no such sentence stood still. Describe haze, rain, lights in '
          + 'puddles or a slow camera move explicitly. With only a few words, a small subject stayed put; with '
          + '“Expand prompt” the same butterfly took off (0.13 against 0.83 px per frame). An end image or a loop '
          + 'still freezes the background.',
      ),
    },
    {
      head: t('Feste Einstellung', 'Fixed framing'),
      text: t(
        '„Static camera, a locked-off medium shot; the framing stays exactly as in the first frame.“ hielt den '
          + 'Ausschnitt; mit „stays still“ fuhr die Kamera bis zur Nahaufnahme heran.',
        '“Static camera, a locked-off medium shot; the framing stays exactly as in the first frame.” kept the '
          + 'framing; with “stays still” the camera pushed in to an extreme close-up.',
      ),
    },
    {
      head: t('Dieselbe Person in mehreren Szenen', 'The same person in several shots'),
      text: t(
        'LTX-2.5 erfindet ohne Startbild jedes Mal ein neues Gesicht. Startbilder mit FLUX 3 in Videogröße, weitere '
          + 'Einstellungen mit dem ersten als Referenzbild: 4 von 4 behielten Gesicht, Brille, Haar und Kleidung.',
        'Without a start image, LTX-2.5 invents a new face every time. Start images with FLUX 3 in the video size, '
          + 'further shots with the first one as a reference image: 4 of 4 kept face, glasses, hair and clothing.',
      ),
    },
    {
      head: t('Gesprochener Satz: rund 2 Wörter je Sekunde', 'Spoken line: about 2 words per second'),
      text: t(
        '15 Wörter liefen in einer 6-s-Szene bis ins letzte Bild und brachen mitten im Wort ab, 11 endeten 0,3 s '
          + 'vor Schluss. Nach dem Satz eine kleine Handlung vorgeben („Then she smiles and nods once.“).',
        '15 words ran into the last frame of a 6 s shot and were cut off mid-word, 11 ended 0.3 s before the end. '
          + 'Give the person a small action after the line (“Then she smiles and nods once.”).',
      ),
    },
    {
      head: t('Keine Gesten beim Sprechen', 'No gestures while speaking'),
      text: t(
        '„A single quick wave“ dauerte trotzdem 2,5 s, davon 1,4 s stumm. Mit „her hands stay resting on the desk“ '
          + 'sprach sie ab 0,6 s. Komma statt Ausrufezeichen: nach „Hi!“ 0,6 s Pause, nach „Hi there,“ 0,3 s.',
        '“A single quick wave” still lasted 2.5 s, 1.4 s of it silent. With “her hands stay resting on the desk” '
          + 'she spoke from 0.6 s. Commas, not exclamation marks: after “Hi!” a 0.6 s pause, after “Hi there,” 0.3 s.',
      ),
    },
    {
      head: t('Zeit im Prompt ausschreiben', 'Write the timing into the prompt'),
      text: t(
        '„For the first two seconds nothing happens: …, then …“ gab 1,3 s ruhigen Vorlauf; ohne kam der Knall nach '
          + '0,2 s, und die Pointe ging unter.',
        '“For the first two seconds nothing happens: …, then …” gave 1.3 s of calm build-up; without it the bang '
          + 'came after 0.2 s and the joke got lost.',
      ),
    },
    {
      head: t('Gesicht groß und sauber im Startbild', 'A large, clean face in the start image'),
      text: t(
        'LTX rechnet in Zellen von 32 px: Gesichter unter rund 200 px und rennende Nebenfiguren zerliefen. Halbnah '
          + 'oder näher; Startbild mit FLUX 3 und einer frontalen, geschärften Vorlage (mit Seitenblick kamen schiefe '
          + 'Augen).',
        'LTX works in cells of 32 px: faces under about 200 px and running extras melted. Medium shot or closer; '
          + 'start image from FLUX 3 with a frontal, sharpened reference (a sideways glance gave crooked eyes).',
      ),
    },
    {
      head: t('Augen bei kleinen Gesichtern', 'Eyes in small faces'),
      text: t(
        'Videomodelle rechnen das Bild in Einheiten von rund 32 × 32 Pixeln. Ein Gesicht unter ~150 px (ab den Knien in '
          + '768p rund 105 px) bekam defekte Augen, die Pupillen fehlten schon ab dem ersten Bild, mit jedem Seed. Näher '
          + 'heran zeigen oder erst als Entwurf prüfen und dann „⇧ Final“ in 1920 × 1088 rechnen: Dort blieben die '
          + 'Pupillen. Schneller: „☺ Gesicht nachrechnen“ mit dem Originalfoto, saubere Pupillen in jedem Bild (3 s in '
          + 'rund 75 s), nur für Clips ohne Sprechen. Hochskalieren hilft nicht.',
        'Video models compute the picture in units of about 32 × 32 pixels. A face under ~150 px (from the knees up at '
          + '768p about 105 px) got defective eyes, the pupils were missing from the first frame on, with every seed. '
          + 'Show people closer, or check a draft first and then render “⇧ Final” at 1920 × 1088: there the pupils '
          + 'stayed. Faster: “☺ Recompute face” with the original photo, clean pupils in every frame (3 s in about '
          + '75 s), only for clips without speech. Upscaling does not help.',
      ),
    },
    {
      head: t('Kleidung oder Haltung im fertigen Clip', 'Clothes or posture in a finished clip'),
      text: t(
        '„⇄ Im Video tauschen“ → „Aussehen ändern“ rechnet nur neu, was sich ändert: Raum, Kamera und Gesicht bleiben '
          + 'die aus deinem Clip. Gemessen: gelbe Regenjacke statt Pullover, 3 s in 196 s; Weihnachtspulli in 1080p, '
          + '5 s in 466 s. Winken als neue Haltung: 96 s. Nur die Änderung beschreiben, ein englischer Satz.',
        '“⇄ Swap in the video” → “Change the look” recomputes only what changes: room, camera and face stay those of '
          + 'your clip. Measured: a yellow raincoat instead of a sweater, 3 s in 196 s; a Christmas sweater in 1080p, '
          + '5 s in 466 s. Waving as a new posture: 96 s. Describe only the change, one English sentence.',
      ),
    },
    {
      head: t('Zähne und Mund beim Sprechen', 'Teeth and mouth while speaking'),
      text: t(
        'Breiige Zähne oder ein unruhiger Mund: „☺ Gesicht mit Ton nachrechnen“. LTX-2.5 zeichnet den Mund mit dem Ton '
          + 'des Clips neu, die Lippen bleiben auf den Worten; Haut, Bart und Augen bleiben (ab 150 px Gesicht). An vier '
          + 'sprechenden Gesichtern wurden aus Brei saubere Zahnreihen. 5 s in 1080p rund 2,5 min. Mit dem Original '
          + 'vergleichen; stimmt ein Zahn nicht, noch einmal: Jeder Lauf wird anders.',
        'Mushy teeth or a restless mouth: “☺ Recompute face with sound”. LTX-2.5 redraws the mouth to the clip’s sound, '
          + 'the lips stay on the words; skin, beard and eyes stay (from a face of 150 px). On four speaking faces the '
          + 'mush became clean rows of teeth. 5 s at 1080p in about 2.5 min. Compare with the original; if a tooth looks '
          + 'wrong, run it again: every run turns out differently.',
      ),
    },
    {
      head: t('Rollenwechsel als Morph: eine Kette', 'Changing roles as a morph: a chain'),
      text: t(
        'Keine Endbilder aus dem nächsten Startbild bauen (Helm, Kleidung und Straße wechseln dann mitten im Clip). '
          + 'Besser: das Bild am Schnitt von Clip 1 nehmen, nur die Kleidung mit FLUX 3 tauschen, als Startbild von '
          + 'Clip 2 setzen und kurz überblenden. Geht die Person auf die Kamera zu, je Rolle nur etwa 1,25 s nehmen '
          + '(sonst ist sie bei der fünften zu nah) und Clip 2 erst nach seinem Anlauf einsetzen (MiniMax: etwa 7 '
          + 'Bilder), sonst laufen die Köpfe in der Überblendung auseinander und die Augen doppeln sich.',
        'Do not build end images from the next start image (helmet, clothing and street then change mid-clip). '
          + 'Instead take the frame of clip 1 at the cut, change only the outfit with FLUX 3, use it as the start '
          + 'image of clip 2 and crossfade briefly. If the person walks toward the camera, take only about 1.25 s per '
          + 'role (or they are too close by the fifth) and start clip 2 after its slow start (MiniMax: about 7 '
          + 'frames), or the heads drift apart in the crossfade and the eyes double.',
      ),
    },
    {
      head: t('Schild animieren', 'Animating a sign'),
      text: t(
        'Nur Startbild: Die Schrift einer Werbetafel blieb scharf, auch beim Heranfahren über 5 s. Regen oder Schnee '
          + 'ab dem ersten Bild gehören schon ins Startbild (das Video übernimmt das erste Bild genau; ohne Regen darin '
          + 'kam er erst nach einigen Bildern, und eine Schleife endete wieder trocken): mit FLUX 3 hineinsetzen, die '
          + 'Schrift wörtlich im Prompt nennen (4 von 4 buchstabengenau), dann ohne Schleife animieren.',
        'Start image only: the lettering of a billboard stayed sharp, even while the camera pushed in for 5 s. Rain or '
          + 'snow from the first frame belongs in the start image (the video keeps the first frame exactly; without '
          + 'rain in it, the rain only came after a few frames, and a loop ended dry again): add it with FLUX 3, quote '
          + 'the lettering in the prompt (4 of 4 letter-perfect), then animate without a loop.',
      ),
    },
    {
      head: t('Doppelte Augen in der Überblendung', 'Double eyes in a crossfade'),
      text: t(
        'Laufen die Köpfe zweier Clips derselben Person in der Überblendung auseinander, doppeln sich die Augen, auch '
          + 'bei gleicher Größe. Im Studio: Rechtsklick auf den einlaufenden Clip → „Köpfe in der Überblendung '
          + 'angleichen“. Das misst die Augen beider Clips und zoomt den auslaufenden nur während der Überblendung so, '
          + 'dass sein Kopf mitwandert. Gemessen: Augenmitten 22 → 3 px auseinander.',
        'If the heads of two clips of the same person drift apart in the crossfade, the eyes double, even at the same '
          + 'size. In the Studio: right-click the incoming clip → “Align heads in the crossfade”. It measures the eyes '
          + 'in both clips and zooms the outgoing one only during the crossfade so that its head moves along. '
          + 'Measured: eye centres 22 → 3 px apart.',
      ),
    },
    {
      head: t('Kamera mit Endbild festhalten', 'Hold the camera with an end image'),
      text: t(
        '„Static camera“ im Prompt fuhr in einer halbnahen Einstellung trotzdem heran (3 von 3); in einer Halbtotalen '
          + 'von der Seite stand die Kamera ohne Endbild meist (14 von 18). Mit einem Endbild, das FLUX 3 aus dem '
          + 'Startbild bearbeitet (gleiches Gesicht, gleicher Ausschnitt), stand sie, und das Gesicht war am Ende '
          + 'wieder dasselbe.',
        '“Static camera” in the prompt still pushed in on a medium close shot (3 of 3); on a medium-wide side view '
          + 'the camera mostly stayed put without an end image (14 of 18). With an end image that FLUX 3 edits from the '
          + 'start image (same face, same framing), it stayed put and the face was the same again at the end.',
      ),
    },
    {
      head: t('Endbild und Schleife halten auch den Hintergrund fest',
        'End image and loop also freeze the background'),
      text: t(
        'Was in Start- und Endbild gleich ist, bleibt dazwischen stehen: In der Schleife änderten sich Wasser und '
          + 'Rauch so wenig wie das Ufer (0,3–2 von 255 je halbe Sekunde), auch mit einem Satz im Prompt, der sie '
          + 'bewegen sollte; mit Endbild vor und nach dem Ereignis meist ebenso. Dieselbe Szene nur mit Startbild: '
          + 'Wasser 1–9, Rauch 1–12. Es bewegt sich nur, was der Prompt als Ereignis verlangt. Für bewegten '
          + 'Hintergrund ohne Endbild und ohne Schleife.',
        'Whatever is the same in the start and end image stays put in between: in a loop, water and smoke changed '
          + 'as little as the shore (0.3–2 out of 255 per half second), even with a sentence in the prompt that asked '
          + 'them to move; with an end image mostly the same before and after the event. The same scene with only a '
          + 'start image: water 1–9, smoke 1–12. Only what the prompt asks for as an event moves. For a moving '
          + 'background, use neither an end image nor a loop.',
      ),
    },
    {
      head: t('Jemand greift zu: die Hand gehört ins Startbild', 'Somebody reaches for something: the hand belongs in the start image'),
      text: t(
        'Kommt die Hand erst im Clip dazu, erfindet das Modell eine fremde. Besser liegt die eigene Hand der Figur schon '
          + 'im Startbild auf dem Keks (FLUX 3: das Bild und die Charakterkarte als Referenzen). Danach jeden Schritt der '
          + 'Reihe nach beschreiben, ohne Endbild, denn das ließ den Dampf stehen. Drei oder vier Takes rechnen und die '
          + 'Dinge zählen: Einer von drei Entwürfen hatte die richtige Zahl. LTX-2.5 dreht das Ding dabei gern in den Fingern; '
          + 'MiniMax H3 hielt Hand und Keks im ersten Versuch in Form (nur, wo deine Lizenz es erlaubt).',
        'If the hand only comes in during the clip, the model invents a stranger’s. Better: the character’s own hand '
          + 'is already on the cookie in the start image (FLUX 3: the picture and the character card as references). '
          + 'Then describe every step in order, without an end image, because that froze the steam. Make three or four '
          + 'takes and count the things: one of three drafts had the right count. LTX-2.5 tends to turn the thing between '
          + 'the fingers; MiniMax H3 kept hand and cookie in shape at the first try (only where your license allows it).',
      ),
    },
    {
      head: t('Erkennbare Person: Startbild auch als Endbild', 'Recognizable person: start image as end image too'),
      text: t(
        'Nahaufnahme aus einem Porträt mit Blick ins Objektiv: Mit „Schleife“ blieb das Gesicht 5 s lang erkennbar '
          + '(Ähnlichkeit 0,80–1,0), nur mit Startbild fuhr die Kamera nach 1 s heran, und das Gesicht änderte sich '
          + '(0,3–0,4). Ein echtes Foto mit „Vorhandenes Bild erweitern“ aufs Videoformat bringen: Es bleibt pixelgleich.',
        'A close-up from a portrait looking into the lens: with “Loop” the face stayed recognizable for 5 s '
          + '(similarity 0.80–1.0); with the start image alone the camera pushed in after 1 s and the face changed '
          + '(0.3–0.4). Bring a real photo to the video format with “Extend an existing image”: it stays pixel for pixel.',
      ),
    },
    {
      head: t('Handlung über das Endbild festlegen', 'Pin down the action with the end image'),
      text: t(
        'Endbild = Startbild, in dem per Maske nur das Ergebnis ergänzt ist (Fisch im Eimer): Gesicht und Rest bleiben '
          + 'pixelgleich, LTX spielt die Handlung dazwischen nach dem Prompt (2 von 2: ein Fisch mit einer Schwanzflosse). '
          + 'Sagen, was die Hände nicht tun („does not touch the bucket“), und Requisiten einfach halten (Rute ohne Rolle).',
        'End image = the start image with only the result filled in by a mask (a fish in the bucket): the face and the '
          + 'rest stay pixel for pixel, LTX plays the action in between from the prompt (2 of 2: one fish with one tail). '
          + 'Say what the hands do not do (“does not touch the bucket”) and keep props simple (a rod without a reel).',
      ),
    },
    {
      head: t('Jemand kommt herein: Startbild ohne, Endbild mit der Person', 'Somebody walks in: start image without, end image with the person'),
      text: t(
        'Drei Sekunden (73 Bilder) reichen: Die Person kam mit ihrem richtigen Gesicht herein, und der Clip endete genau im '
          + 'Endbild. Mit 97 Bildern standen ab der Mitte alle still. Danach kommt die Szene, die mit diesem Endbild beginnt. Direkt '
          + 'aneinandergeschnitten taucht eine neue Person aus dem Nichts auf.',
        'Three seconds (73 frames) are enough: the person walked in with the right face, and the clip ended exactly on the end '
          + 'image. With 97 frames everybody stood still from the middle on. Then comes the scene that starts with that end image. '
          + 'With a straight cut, a new person pops up out of nowhere.',
      ),
    },
    {
      head: t('Ruhige Figur: kurzer Prompt', 'A still person: a short prompt'),
      text: t(
        'Über viele Korrekturen war der Prompt auf 14 Sätze gewachsen, fast alle über die Figur, und sie bewegte sich '
          + 'zu viel. Mit 8 Sätzen in Lightricks’ Reihenfolge und der Stille in einem Satz („sits perfectly still like a '
          + 'statue … through everything that happens“) bewegte sie sich bei gleichem Seed 38–49 % weniger. Ohne Endbild '
          + 'wirkten Verbote nicht („does not reach into the bucket“): beschreiben, was sie tut. Korrekturen '
          + 'einarbeiten, nicht anhängen.',
        'Over many corrections the prompt had grown to 14 sentences, nearly all about the person, and the person moved '
          + 'too much. With 8 sentences in Lightricks’ order and the stillness in one sentence (“sits perfectly still '
          + 'like a statue … through everything that happens”) the person moved 38–49 % less with the same seed. '
          + 'Without an end image, bans did not work (“does not reach into the bucket”): describe what the person does. '
          + 'Work corrections in instead of appending them.',
      ),
    },
    {
      head: t('Gleiche Stimme in mehreren Clips', 'The same voice across clips'),
      text: t(
        'LTX erfindet die Stimme in jedem Clip neu. Sie passte, wenn das Gesicht im Bild war und die Beschreibung '
          + 'wortgleich blieb; aus dem Off und von hinten klang sie anders. Je Satz 2–3 Varianten machen und nach Gehör '
          + 'wählen.',
        'LTX makes up the voice anew in every clip. It matched when the face was in the picture and the description '
          + 'stayed word for word the same; off-screen and from behind it sounded different. Make 2–3 variants per line '
          + 'and pick by ear.',
      ),
    },
    {
      head: t('Gesichter: kurze Abschnitte, höchstens 6 s', 'Faces: short parts, 6 s at most'),
      text: t(
        'Längere Szenen aus Abschnitten bauen: mit „Anschluss an“ ohne sichtbare Naht, oder je Abschnitt ein eigenes '
          + 'Startbild mit großem Gesicht und ein Schnitt. 8 s in 1920 × 832 mit DFR passen nicht in 16 GB (20–60 statt '
          + '6,5 min).',
        'Build longer scenes from parts: with “Chain to” without a visible seam, or with a start image of its own (large '
          + 'face) and a cut for every part. 8 s at 1920 × 832 with DFR does not fit in 16 GB (20–60 instead of 6.5 min).',
      ),
    },
    {
      head: t('Zwei Clips nahtlos: Verlängern oder Anschluss', 'Two clips without a seam: extend or chain'),
      text: t(
        'Mit dem letzten Bild als Startbild sprang das Bild an der Naht (der Bildschritt dort 1,9–2,5-fach so groß wie '
          + 'seine Nachbarn). „Video verlängern“ und der Anschluss im Studio übernehmen seit 0.5.17 die letzte Sekunde '
          + 'fest und blenden über diese Bilder: höchstens 1,4–1,6-fach, wie normale Bewegung. Ein Anschluss rechnet '
          + 'dafür eine Sekunde mehr.',
        'With the last frame as the start image, the picture jumped at the seam (the frame step there 1.9–2.5 times '
          + 'its neighbours). Since 0.5.17 “Extend a video” and the Studio chain pin the last second and crossfade over '
          + 'it: at most 1.4–1.6 times, like ordinary motion. A chained clip renders one second more for that.',
      ),
    },
    {
      head: t('Schleife nur mit ruhiger Kamera', 'Loop only with a still camera'),
      text: t(
        'Mit Heranfahren zerfiel die Schleife in den letzten Frames. Wasser und Rauch stehen mit Schleife still.',
        'With a push-in, the loop fell apart in the last frames. Water and smoke stand still in a loop.',
      ),
    },
    {
      head: t('Höchste Qualität (DFR)', 'Best quality (DFR)'),
      text: t(
        'Details bleiben über die ganze Länge, dauert rund 33 % länger (1080p, 5 s: rund 107 statt 81 s).',
        'Detail holds over the whole length, takes about 33% longer (1080p, 5 s: about 107 instead of 81 s).',
      ),
    },
    {
      head: t('Körper in schneller Bewegung: Wan 2.2 A14B', 'Bodies in fast motion: Wan 2.2 A14B'),
      text: t(
        'Tanz, Sport, Akrobatik: Wan 2.2 A14B (aus Text oder Startbild) mit Lightning und INT8-Attention, vorgewählt '
          + '720p und 5 s (rund 5 min). Beim Turnen blieb der Körper in jedem Bild anatomisch '
          + 'richtig, wo LTX-2.5 ihn verschmierte; ohne Ton. Die Zahl der Personen nennen („exactly one dancer“).',
        'Dance, sport, acrobatics: Wan 2.2 A14B (from text or a start image) with Lightning and INT8 attention, '
          + 'preselected 720p and 5 s (about 5 min). In a gymnastics test the body stayed anatomically right '
          + 'in every frame, where LTX-2.5 smeared it; no sound. Name the number of people (“exactly one dancer”).',
      ),
    },
    {
      head: t('INT8-Attention: schneller, gleich gut', 'INT8 attention: faster, just as good'),
      text: t(
        'Vorgewählt auf NVIDIA ab RTX 20. Gemessen 1080p 5 s: 168 statt 209 s, DFR 300 statt 404 s, Schleife 78 statt '
          + '94 s; dieselben Gesichter, derselbe Bildaufbau, gleich scharf.',
        'Preselected on NVIDIA from the RTX 20 series. Measured 1080p 5 s: 168 instead of 209 s, DFR 300 instead of '
          + '404 s, a loop 78 instead of 94 s; the same faces, the same framing, just as sharp.',
      ),
    },
    {
      head: t('Schnell dekodieren für Entwürfe', 'Fast decoding for drafts'),
      text: t(
        '„Dekodieren: schnell“ unter den Zusätzen nimmt das Faltungs-VAE (1,45 GB): 5 s in 1080p dekodiert in 20 s. '
          + 'Auf NVIDIA-Karten ab der RTX 30 lohnt es sich kaum, „genau“ braucht dort nur 23 s; auf anderen Karten spart es rund '
          + 'zwei Drittel der Dekodierzeit. Das Bild wird etwas kontrastreicher und farbiger, ohne Nähte.',
        '“Decoding: fast” under the extras uses the convolutional VAE (1.45 GB): 5 s at 1080p decoded in 20 s. '
          + 'On NVIDIA cards from the RTX 30 on it hardly pays off, “exact” needs only 23 s there; on other cards it saves about '
          + 'two thirds of the decoding time. The picture gets a little more contrast and colour, without seams.',
      ),
    },
    {
      head: t('1080p direkt erzeugen, nicht hochskalieren', 'Generate 1080p directly, do not upscale'),
      text: t(
        'Für 1080p gleich in 1080p erzeugen: LTX-2.5 rechnet dafür selbst in zwei Stufen (erst halbe Größe, dann die '
          + 'volle) und zeichnet die Details im Modell. „⤡ Hochskalieren“ (RelayVSR) gibt es weiter, empfohlen ist es '
          + 'nicht: an einem Clip mit schneller Bewegung rundete es Kanten, schärfte sie zu stark nach, machte Objekte '
          + 'unscharf und erfand Inhalte (Pflanzen auf Schutt).',
        'For 1080p, generate at 1080p directly: LTX-2.5 computes it in two stages itself (half size first, then full '
          + 'size) and draws the details in the model. “⤡ Upscale” (RelayVSR) is still there, but it is not '
          + 'recommended: on a clip with fast motion it rounded edges, oversharpened them, blurred objects and invented '
          + 'content (plants on rubble).',
      ),
    },
    {
      head: t('Radeon: 1280 × 704', 'Radeon: 1280 × 704'),
      text: t(
        'Auf Radeons mit ROCm ist LTX-2.5 auf 1280 × 704 im Standardweg vorgewählt: Auf einer '
          + 'RX 9060 XT 16 GB brauchten 5 s mit Ton rund 6 min, ein 1080p-Lauf endete mit einem Absturz von Windows. '
          + 'Generieren warnt, sobald ein größeres Format gewählt ist. Auf RDNA 3 und 4 macht der Schalter „INT8-Attention“ '
          + 'im Klappmenü der Speicher-Anzeige Videos schneller (experimentell; auf NVIDIA rechnet LTX-2.5 damit 1,3-mal so schnell).',
        'On Radeons with ROCm, LTX-2.5 is preselected at 1280 × 704 in the standard way: on an '
          + 'RX 9060 XT 16 GB, 5 s with sound took about 6 min, and a 1080p run ended in a Windows crash. Generate warns '
          + 'as soon as a larger size is chosen. On RDNA 3 and 4 the switch “INT8 attention” in the menu of the memory '
          + 'display makes videos faster (experimental; on NVIDIA it makes LTX-2.5 1.3 times as fast).',
      ),
    },
    {
      head: t('Zerlaufener Produktdruck', 'Melted product print'),
      text: t(
        'Videomodelle lassen kleinen Druck auf Produkten zerlaufen (MiniMax H3 beim Produktersatz, LTX, Wan). „🏷️ Druck '
          + 'wiederherstellen“ legt den echten Druck aus einem scharfen Bild derselben Produktseite zurück aufs Video, so '
          + 'weich wie das Video ringsum; bei einem Foto das Etikett als Rechteck aufziehen. Erst ohne Suchbereich '
          + 'rechnen, dann nur in Einstellungen, in denen der Druck nicht gefunden wurde, ein grobes Rechteck um das '
          + 'Produkt ziehen. Kleine Produkte neben einem Gesicht findet die Suche am sichersten, wenn dasselbe Produkt '
          + 'in einer anderen Einstellung groß zu sehen ist. Nur CPU, 5 s in 720p in rund 1 min.',
        'Video models melt small print on products (MiniMax H3 product replacement, LTX, Wan). “🏷️ Restore print” puts '
          + 'the real print from a sharp picture of the same product side back onto the video, as soft as the video '
          + 'around it; for a photo, drag a rectangle over the label. Run it without a search box first, then drag a '
          + 'rough rectangle around the product only in shots where the print was not found. Small products next to a '
          + 'face are found most reliably when the same product is seen large in another shot. CPU only, 5 s at 720p '
          + 'in about 1 min.',
      ),
    },
    {
      head: t('Kamera und Bewegung aus einem Layout', 'Camera and motion from a layout'),
      text: t(
        'Bei LTX-2.5 unter „Layout/Blocking“ eine graue Klötzchen-Animation (24 fps) wählen und als Startbild ein Bild, '
          + 'das FLUX 3 aus ihrem ersten Bild gemalt hat (das graue Bild als Referenz). 57 Bilder in 1280 × 704 in '
          + '101 s: Der Ball rollte, wo die graue Kugel rollte, der Look des Startbilds blieb.',
        'With LTX-2.5 pick a grey blocky animation (24 fps) under “Layout/Blocking” and as the start image a picture '
          + 'FLUX 3 painted from its first frame (the grey frame as reference). 57 frames at 1280 × 704 in 101 s: '
          + 'the ball rolled where the grey sphere rolled, the look of the start image held.',
      ),
    },
    {
      head: t('Verlustfreie Kopie anlassen', 'Keep the lossless copy on'),
      text: t(
        'Der YouTube-Export im Studio hatte daraus 42,3 statt 37,7 dB PSNR (aus dem MP4), Anschluss-Startbilder '
          + 'sind pixelgenau. Kostet rund 32 MB je Sekunde bei 1080p.',
        'The Studio’s YouTube export reached 42.3 instead of 37.7 dB PSNR from it (from the MP4), chain start '
          + 'images are pixel-exact. Costs about 32 MB per second at 1080p.',
      ),
    },
    {
      head: t('Studio: Musik unter Sprache leiser', 'Studio: music lower under speech'),
      text: t(
        'Projekteinstellung „Musik unter Sprache leiser (Ducking)“, in neuen Projekten an: Im Export und in der Vorschau wird die Musik unter jedem Satz der Spur '
          + '„Stimme“ um 10 dB leiser, eine Viertelsekunde vorher und weich zurück; Stimme und Geräusche bleiben. Nach '
          + 'dem Export steht, welcher Encoder lief (NVIDIA, AMD, Intel oder Software).',
        'Project setting “Music lower under speech (ducking)”, on in new projects: in the export and in the preview the music drops by 10 dB under every line on '
          + 'the “Voice” track, a quarter of a second ahead and softly back; voice and sound effects stay. After the '
          + 'export it says which encoder ran (NVIDIA, AMD, Intel or software).',
      ),
    },
    {
      head: t('Endbild', 'End image'),
      text: t(
        'Wenn das Gesicht am Schluss stimmen muss (Herauszoomen, Ende im Stand). Für Bewegung von Anfang an und für '
          + 'bewegten Hintergrund (Wasser, Rauch) ohne Endbild.',
        'When the face has to be right at the end (zoom out, ending at rest). For motion from the start and a moving '
          + 'background (water, smoke), leave it out.',
      ),
    },
    {
      head: t('MiniMax H3: Lizenz, Tempo, Zeitlupe', 'MiniMax H3: license, speed, slow motion'),
      text: t(
        'In der EU, Großbritannien, Südkorea und den USA nur mit eigener Lizenz von MiniMax erlaubt, auch privat und samt der Ergebnisse. Auf RTX 50 '
          + 'rechnet es in ComfyUI, auf RTX 30/40 mit tela (einmal rund 600 MB laden), wählbar unter Modelle → Deine '
          + 'Hardware. „Bestes Bild“ braucht für 5,2 s auf einer RTX 5060 Ti mit beiden rund 6,5 min. '
          + 'Vorgewählt sind 20 Schritte. Von den '
          + 'Turbo-LoRAs wird abgeraten: In 1080p fehlten '
          + 'damit Nebenhandlung (kein Dampf) und viel vom Ton. Es neigt zu Zeitlupe (24 fps, aber halb so viel Bewegung '
          + 'wie LTX-2.5): Tempo in den Prompt hob die Explosion um 30–55 %; FastH3 bewegt sich fast wie LTX.',
        'In the EU, the UK, South Korea and the USA only allowed with a license of your own from MiniMax, private use and the results included. On RTX 50 '
          + 'it computes in ComfyUI, on RTX 30/40 with tela (downloads about 600 MB once), selectable under Models → Your '
          + 'hardware. “Best picture” takes about 6.5 min for 5.2 s on an RTX 5060 Ti with either. '
          + 'Preselected are 20 steps. The turbo LoRAs are not recommended: at 1080p '
          + 'they lost side action (no steam) and much of the sound. It tends to slow motion (24 fps, but half the motion '
          + 'of LTX-2.5): pace in the prompt raised the explosion by 30–55 %; FastH3 moves almost like LTX.',
      ),
    },
    {
      head: t('MiniMax H3: Bestes Bild und Finalisieren', 'MiniMax H3: best picture and finalizing'),
      text: t(
        'MiniMax H3 (FL2VA) rechnet in zwei Durchgängen: Bewegung und Ton in 1280 × 704, danach zeichnet NVIDIAs '
          + 'Refiner in 1920 × 1056 nach. 5,2 s in 6:26 min, 10,1 s am Stück in 13:39 min (RTX 5060 Ti, ComfyUI), Bart, Haut, Zähne und Stoffe deutlich feiner als '
          + 'in einem Durchgang, Lippen und Blinzeln bleiben. Dafür die zwei Zusatzdateien laden (4,5 GB, Knopf unter den '
          + 'Einstellungen oder unter „Modelle“); ab 40 GB Arbeitsspeicher ist es vorgewählt. Mit einem scharfen Startbild '
          + 'anfangen, das ein großes Gesicht zeigt. Zum Ausprobieren „Entwurf zuerst“ (rund 4:10 min): Bewegung, Lippen und Ton '
          + 'stehen, „⇧ Final“ macht daraus in rund 3:15 min genau diesen Clip in scharf. Den besten danach „Finalisieren“ '
          + '(rund 4:45 min): Haut, Haare und Stoffe werden noch feiner, Mund, Augen und Ton kommen aus '
          + 'dem Clip. Gemessen bis 10,1 s in 16:9.',
        'MiniMax H3 (FL2VA) renders in two passes: motion and sound at 1280 × 704, then NVIDIA’s refiner redraws '
          + 'at 1920 × 1056. 5.2 s in 6:26 min, 10.1 s in one take in 13:39 min (RTX 5060 Ti, ComfyUI), beard, skin, teeth and fabric clearly finer than in one pass, lips '
          + 'and blinks stay. Download the two extra files for it (4.5 GB, button below the settings or under “Models”); with 40 GB '
          + 'of system RAM or more it is preselected. Begin with a sharp start image that shows a large face. To try things out '
          + 'use “Draft first” (about 4:10 min): motion, lips and sound are set, and “⇧ Final” turns exactly this clip sharp in '
          + 'about 3:15 min. Then “Finalize” the best one (about 4:45 min): skin, hair and fabric get '
          + 'finer still, mouth, eyes and sound come from the clip. Measured up to 10.1 s at 16:9.',
      ),
    },
    {
      head: t('MiniMax H3: Bildqualität', 'MiniMax H3: picture quality'),
      text: t(
        'Am meisten bringt das Prompt-Format von MiniMax (drei Felder, Sprecher als (S1), Gesprochenes in '
          + '<d>[English] …</d>): Schärfe im Gesicht +14 bis +32 %, ohne Mehrzeit. Seit 1.9.14 wandelt NVAI-open einen '
          + 'Fließtext selbst um (Schalter „Prompt im MiniMax-Format senden“), „Prompt ausbauen“ schreibt es aus einer '
          + 'Idee und liest dabei Startbild und Endbild mit. Nur nennen, was im Startbild ganz zu sehen ist (sonst '
          + 'fährt die Kamera zurück und MiniMax erfindet den Rest), in ruhigen Szenen die Kamera festlegen („stays the '
          + 'same size in the same place for the whole shot“), nichts verneinen. Für lebhafte Szenen LTX-2.5 nehmen: '
          + 'MiniMax bewegte Kopf, Körper und Gesicht nur 21 bis 47 % so stark. '
          + 'Gesichter ab rund 200 px, schnelle Bewegung meiden. Ohne sichtbaren Gewinn blieben INT8 statt NVFP4, '
          + 'ohne Spark/LiteCa, mehr Schritte, CFG über 1, der fp16-VAE und das volle Modell. 2,3 s in 1920 × 1088: '
          + '3:28 min (NVFP4) bzw. 4:14 min (INT8).',
        'MiniMax’s prompt format helps most (three fields, speakers as (S1), spoken words in <d>[English] …</d>): '
          + 'face sharpness +14 to +32 %, no extra time. Since 1.9.14 NVAI-open converts plain prose by itself (switch '
          + '“Send the prompt in the MiniMax format”), “Expand prompt” writes it from an idea and reads the start and end '
          + 'image. Name only what the start image shows completely (otherwise the camera pulls back and MiniMax invents '
          + 'the rest), in calm scenes fix the camera (“stays the same size in the same place for the whole shot”), '
          + 'negate nothing. For lively scenes take LTX-2.5: MiniMax moved head, body and face only 21 to 47 % as much. '
          + 'Keep faces about 200 px '
          + 'or larger, avoid fast motion. No visible gain from INT8 instead of NVFP4, leaving out Spark/LiteCa, more steps, CFG '
          + 'above 1, the fp16 VAE or the full model. 2.3 s at 1920 × 1088: 3:28 min (NVFP4) or 4:14 min (INT8).',
      ),
    },
    {
      head: t('MiniMax H3 Referenz: Blocking und Charakterblätter', 'MiniMax H3 Reference: blocking and character sheets'),
      text: t(
        'Ein graues Blocking (Weg „Layout/Blocking“, im Prompt <Video 1>) gibt Kamera und Bewegung vor, je Person ein '
          + 'Charakterblatt („＋ Charakterblatt erstellen“, kleine Gesichter automatisch nachgerechnet) die Figur. Jede '
          + 'Person an eine Puppenfarbe binden („the woman from <Picture 1> is the red figure in <Video 1>“) und '
          + '„exactly two people“ sagen. Das Blocking rechnet mit und braucht gut doppelt so lange wie ein Clip ohne.',
        'A grey blocking (path “Layout/Blocking”, <Video 1> in the prompt) sets camera and motion, a character sheet per '
          + 'person (“＋ Create character sheet”, small faces recomputed automatically) the character. Bind each person '
          + 'to a mannequin color (“the woman from <Picture 1> is the red figure in <Video 1>”) and say “exactly two '
          + 'people”. The blocking is computed along and takes a good twice as long as a clip without it.',
      ),
    },
    {
      // seit 1.9.14 (Standbilder aus einem Video, gemessen 21.12.2026 auf 16 GB über tela)
      head: t('MiniMax H3 Referenz: Aussehen aus einem Video', 'MiniMax H3 Reference: the look from a video'),
      text: t(
        '„＋ Standbilder aus einem Video“ unter den Referenzbildern zieht scharfe Bilder der Person aus einem Clip; alle '
          + 'im Prompt als dieselbe Person ansprechen, die Bewegung beschreibt der Prompt. Gemessen: Vier Standbilder aus '
          + 'einem Clip bis zur Hüfte gaben einen Gang in ganzer Figur, 5,2 s in 768 × 1344 in 5 min (tela, NVFP4). Was '
          + 'die Person in den Standbildern hält, nimmt sie mit: sagen, was die Hände tun.',
        '“＋ Stills from a video” below the reference images pulls sharp frames of the person out of a clip; address them '
          + 'all as the same person, the prompt describes the motion. Measured: four stills from a waist-up clip gave a '
          + 'full-body walk, 5.2 s at 768 × 1344 in 5 min (tela, NVFP4). What the person holds in the stills comes along: '
          + 'say what the hands do.',
      ),
    },
    {
      head: t('Kandinsky 6: Ton getrennt, Lizenz', 'Kandinsky 6: separate sound, license'),
      text: t(
        'Pro hielt im Test Handlung und Gesicht, rund 9 min für 5 s in 864 × 480 (mit der vorgewählten INT8-Attention); '
          + 'Lite (rund 5 min) nur für Entwürfe. '
          + 'Bild in den Prompt, Gesprochenes als <S>…<E>, den Klang ins Feld „Ton“ und laute Quellen ausdrücklich '
          + 'nennen. Ohne Startbild setzte Pro schwarze Balken oben und unten, mit Startbild (im Videoformat) nicht. Der '
          + 'Ton ist nicht kommerziell nutzbar (Ton-VAE CC BY-NC), die Video-VAE gilt nicht in der EU.',
        'Pro kept action and face in the test, about 9 min for 5 s at 864 × 480 (with the preselected INT8 attention); '
          + 'Lite (about 5 min) only for drafts. '
          + 'The picture goes into the prompt, spoken words as <S>…<E>, the sound into the “Sound” field with loud '
          + 'sources named explicitly. Without a start image Pro added black bars top and bottom, with one (in the video '
          + 'format) it did not. The sound may not be used commercially (audio VAE CC BY-NC), the video VAE is not '
          + 'licensed in the EU.',
      ),
    },
  ],
  '3d': [
    {
      head: t('Quellbild', 'Source image'),
      text: t(
        'Genau ein Objekt, ganz im Bild, einfarbiger Hintergrund, kein Boden und kein Schlagschatten. Boden und '
          + 'Schatten werden sonst zur Platte unter dem Mesh. Ein Sockel, der zum Objekt gehört, darf bleiben.',
        'Exactly one object, fully in the frame, plain background, no floor and no cast shadow. Otherwise floor '
          + 'and shadow turn into a plate under the mesh. A base that belongs to the object may stay.',
      ),
    },
    {
      head: t('Freistellen mit BiRefNet', 'Background removal with BiRefNet'),
      text: t(
        'Die Vorgabe, mit deutlich saubereren Kanten als die Randfarben-Füllung, die an weichen Verläufen scheitert.',
        'The default, with much cleaner edges than the edge color fill, which fails on soft gradients.',
      ),
    },
    {
      head: t('Flächen', 'Faces'),
      text: t(
        '10.000–40.000 für Spiele; −1 behält das volle Mesh mit rund 200.000.',
        '10,000–40,000 for games; −1 keeps the full mesh at about 200,000.',
      ),
    },
    {
      head: t('Schrift und Aufkleber', 'Lettering and decals'),
      text: t(
        '„Vorderseite aus dem Bild übernehmen“ einschalten. TripoSG baut gemalte Schrift sonst als verzerrtes Relief.',
        'Switch on “Take the front from the image”. Otherwise TripoSG builds painted lettering as a distorted relief.',
      ),
    },
    {
      head: t('Vor dem Spiel', 'Before the game'),
      text: t(
        'Meshes sind nicht garantiert wasserdicht; vor dem Einsatz Retopo.',
        'Meshes are not guaranteed to be watertight; retopologize before use.',
      ),
    },
  ],
  restore: [
    {
      head: t('Automatisch (Vorgabe)', 'Automatic (default)'),
      text: t(
        'Das Bildmodell sieht sich das Foto an und beantwortet, ob es Wasserflecken oder Rissnetze hat: ja → '
          + 'gründlich, nein → schonend. Bei 20 von 21 Testfotos traf das die bessere Wahl, rund 2,5 s. Was gewählt '
          + 'wurde, steht im Verlauf („gründlich restauriert“ bzw. „schonend restauriert“).',
        'The image model looks at the photo and answers whether it has water stains or crack networks: yes → '
          + 'thorough, no → gentle. That was the better choice on 20 of 21 test photos, about 2.5 s. The history '
          + 'shows what was chosen (“restored thoroughly” or “restored gently”).',
      ),
    },
    {
      head: t('Gründlich bei flächiger Alterung', 'Thorough for overall aging'),
      text: t(
        'Wasserflecken, Craquelé, Korn, Ausbleichen: Gründlich rechnet das ganze Foto neu. Ähnlichkeit zur '
          + 'unbeschädigten Vorlage an stark gealterten Testfotos: unbearbeitet 0,60, schonend 0,65, gründlich 0,69. '
          + 'Schonend ließ dort Risse und Wasserränder stehen, eingefärbt sah es nur bunt aus.',
        'Water stains, crack networks, grain, fading: Thorough redraws the whole photo. Similarity to the undamaged '
          + 'original on heavily aged test photos: untouched 0.60, gentle 0.65, thorough 0.69. Gentle left cracks '
          + 'and water stains there, and colorized it only looked tinted.',
      ),
    },
    {
      head: t('Schonend bei einzelnen Schäden', 'Gentle for separate damage'),
      text: t(
        'Staub, Kratzer, Streifen, Risse, Lichteinfall oder Schrift auf einem sonst guten Foto: Schonend ersetzt nur '
          + 'diese Stellen. Bei echten Glasplatten (1911, 1925) und Iwo Jima 1945 blieben so Schärfe und Gesichter, '
          + 'gründlich wurde weicher; an leicht beschädigten Testfotos 0,93 gegen 0,91.',
        'Dust, scratches, stripes, tears, light leaks or writing on an otherwise good photo: Gentle replaces just '
          + 'those spots. On real glass plates (1911, 1925) and Iwo Jima 1945 it kept the sharpness and the faces, '
          + 'thorough came out softer; on lightly damaged test photos 0.93 vs 0.91.',
      ),
    },
    {
      head: t('2 Varianten', '2 variants'),
      text: t(
        'Gesichter fallen je Variante etwas anders aus; ein Porträt von 1911 bekam in einer von zwei ein breiteres '
          + 'Gesicht. In voller Größe vergleichen und die ähnlichere nehmen.',
        'Faces come out a little different in each variant; a 1911 portrait got a wider face in one of two. '
          + 'Compare them at full size and keep the closer one.',
      ),
    },
    {
      head: t('Bekannte Farben als Hinweis', 'Known colors as hints'),
      text: t(
        'Auf Englisch, etwa „his suit is dark brown, her dress is dark red“: Die Farbabweichung sank damit um 40 %. '
          + 'Ohne Hinweis rät FLUX, ein brauner Anzug wurde blau.',
        'In English, for example “his suit is dark brown, her dress is dark red”: the color error fell by 40 %. '
          + 'Without hints FLUX guesses; a brown suit came out blue.',
      ),
    },
    {
      head: t('Schärfen', 'Sharpen'),
      text: t(
        'SeedVR2 mit 2× für Druck und große Bildschirme, 6–20 s. Schon mit 1× nahm es im Test grobes Korn heraus und '
          + 'zeichnete das Gesicht klarer, aber auch etwas anders; feines Rauschen in ruhigen Flächen blieb. Bei '
          + 'starker Vergrößerung erfindet es Feindetail.',
        'SeedVR2 at 2× for prints and large screens, 6–20 s. Even at 1× it removed coarse grain in the test and drew '
          + 'the face more clearly, but also a little differently; fine noise in calm areas stayed. At strong '
          + 'enlargement it invents fine detail.',
      ),
    },
    {
      head: t('Schrift prüfen', 'Check lettering'),
      text: t(
        'Kleine Zeichen, die FLUX weglässt (Bindestrich, Komma), fehlen danach in beiden Arten.',
        'Small marks that FLUX leaves out (a hyphen, a comma) are missing afterwards in both modes.',
      ),
    },
  ],
  vhs: [
    {
      head: t('Erst die Vorschau', 'Preview first'),
      text: t(
        '10 s an einer typischen Stelle aufwerten und vorher/nachher vergleichen, dann das ganze Video. Die Schätzung '
          + 'neben dem Knopf rechnet mit den Messwerten unten.',
        'Enhance 10 s at a typical spot and compare before/after, then the whole video. The estimate next to the '
          + 'button uses the measurements below.',
      ),
    },
    {
      head: t('Klassisch ist schnell, die KI ist langsam', 'Classic is fast, the AI is slow'),
      text: t(
        'Gemessen auf einer RTX 5060 Ti: Entflechten und leichtes Entrauschen rund 700 Bilder/s, mittleres '
          + 'Entrauschen rund 46, Stabilisieren rund 90. SeedVR2 7B rund 1,1 s je Bild in 720p und 1,9 s in 1080p: '
          + 'Eine Stunde Band mit 25 Bildern/s braucht in 720p rund 26 h. Die KI deshalb für die besten Stellen nehmen '
          + 'oder über Nacht laufen lassen; ein abgebrochener Lauf setzt mit denselben Einstellungen fort.',
        'Measured on an RTX 5060 Ti: deinterlacing and light denoising about 700 frames/s, medium denoising about 46, '
          + 'stabilizing about 90. SeedVR2 7B about 1.1 s per frame at 720p and 1.9 s at 1080p: an hour of tape at 25 '
          + 'frames/s takes about 26 h at 720p. Use the AI for the best parts or let it run overnight; a stopped run '
          + 'continues with the same settings.',
      ),
    },
    {
      head: t('Vor der KI entrauschen', 'Denoise before the AI'),
      text: t(
        'SeedVR2 holte im Test Krone, Gesicht und Stoff heraus, ließ aber buntes Farbrauschen stehen. „Leicht“ oder '
          + '„mittel“ entrauschen vorher; 720p reicht für VHS (rund 250 Zeilen echte Auflösung), 1080p kostet das '
          + 'Doppelte.',
        'In the test SeedVR2 brought out crown, face and fabric but left colored noise in place. Denoise “light” or '
          + '“medium” first; 720p is enough for VHS (about 250 lines of real resolution), 1080p costs twice the time.',
      ),
    },
    {
      head: t('Weiche Aufnahme: erst nachschärfen', 'Soft recording: sharpen first'),
      text: t(
        'Die KI malte am echten Band in eine unscharfe weite Einstellung kantige Splitter; besser gefiel klassisch mit Farbfilter und '
          + '50 Bilder/s. „Nachschärfen“ verstärkt nur vorhandene Kanten: Gesichtsschärfe 49 → 92 (leicht), 129 (mittel), '
          + '188 (stark), stark wird etwas körnig.',
        'On a real tape the AI painted angular shards into a blurry wide shot; classic with color filter and '
          + '50 fps looked better. “Sharpen” only strengthens existing edges: face sharpness 49 → 92 (light), 129 (medium), '
          + '188 (strong), strong gets a little grainy.',
      ),
    },
    {
      head: t('Farbflecken mindern', 'Reduce color blotches'),
      text: t(
        'Glättet nur die Farbe: über die Zeit nur dort, wo das Bild ruht, und an die Kanten der Helligkeit gelegt. Am echten '
          + 'Band Farbunruhe 1,27 → 0,18 ohne Nachziehen. Der frühere Filter mittelte auch bei Bewegung, die Farbe zog nach: '
          + 'das waren Schlieren. Dazu „Blockkanten glätten“ bei Aufnahmen mit sichtbaren Kompressionsblöcken.',
        'Smooths only the color: over time only where the picture is still, and aligned to the brightness edges. On a real '
          + 'tape color unrest 1.27 → 0.18 without trailing. The earlier filter also averaged during motion, the color trailed: '
          + 'those were smears. Add “Smooth block edges” for recordings with visible compression blocks.',
      ),
    },
    {
      head: t('Aufnahmen vom Wandler (720p, 30 Bilder/s)', 'Captures from a converter (720p, 30 fps)'),
      text: t(
        'Gemessen an zwei echten Bändern: Der Wandler hatte das 4:3-Bild auf 16:9 gezogen (runde Gegenstände 1,3- bis '
          + '1,5-mal breiter als hoch), dann „4:3 entzerren“ (960 × 720). Er nahm das 50-Hz-Band mit 30 Bildern/s auf, '
          + 'Schwenks ruckeln deshalb leicht. „Takt glätten“ rechnet mit RIFE die fehlenden Zwischenbilder (50 Bilder/s, gemessen: Schwenkschritte 1,29 / 1,40 / 0,48 → 0,48–0,62 px). Beim nächsten Band besser gleich am Wandler 4:3 und in der Aufnahme 50 oder 25 Bilder/s '
          + 'einstellen. Volle Helligkeitsskala wird jetzt richtig umgerechnet.',
        'Measured on two real tapes: the converter had stretched the 4:3 picture to 16:9 (round objects 1.3 to 1.5 times '
          + 'wider than high), so use “correct to 4:3” (960 × 720). It recorded the 50 Hz tape at 30 fps, so pans judder '
          + 'slightly. “Smooth cadence” computes the missing in-between frames with RIFE (50 fps, measured: pan steps 1.29 / 1.40 / 0.48 → '
          + '0.48–0.62 px). For the next tape better set the converter to 4:3 and record at 50 or 25 fps. Full-range brightness is '
          + 'converted correctly now.',
      ),
    },
  ],
  // LoRA erstellen/Bearbeiten (seit 0.5.29): gemessen an den drei Somi-LoRAs vom 15./16.11.2026 (notizen/loras.md)
  lora: [
    {
      head: t('Datensatz', 'Dataset'),
      text: t(
        '24 Bilder derselben Figur in verschiedenen Haltungen, Ausschnitten und Hintergründen. Aus einer Skizze macht '
          + 'Qwen-Image-Edit-2511 sie in rund 44 s je Bild. Was gleich bleiben muss (Farben, Gesichtsausdruck), '
          + 'ausdrücklich ins Feld unter der Vorlage schreiben: Ohne das kippte bei Somi Depri der Ausdruck ins '
          + 'Mürrische, und die Farben der Ohren wanderten.',
        '24 images of the same character in different poses, framings and backgrounds. From a sketch, '
          + 'Qwen-Image-Edit-2511 makes them in about 44 s per image. Write what has to stay the same (colors, facial '
          + 'expression) explicitly into the field below the template: without it, Somi Depri\'s expression tipped '
          + 'into grumpy and the ear colors drifted.',
      ),
    },
    {
      head: t('Aussortieren', 'Sorting out'),
      text: t(
        'Jedes Bild in voller Größe ansehen und alles aussortieren, was nicht zur Figur passt: Fehler lernt die LoRA '
          + 'mit. Ersatz kommt in derselben Haltung mit neuem Seed.',
        'Look at every image at full size and reject everything that does not fit the character: the LoRA learns '
          + 'mistakes too. Replacements come in the same pose with a new seed.',
      ),
    },
    {
      head: t('Training', 'Training'),
      text: t(
        '24 Bilder × 20 Epochen sind 480 Schritte: auf einer RTX 5060 Ti rund 2 h 10 min samt Text-Encoder '
          + '(13–16 s je Schritt, höchstens 14,3 GB Grafikspeicher). Mit Lernrate 2e-4 und Alpha 16 trafen unsere '
          + 'Somi-LoRAs die Figur ab Epoche 15 bei Stärke 1 (mit 1e-4 erst bei 2,5). Farben wie Ohren und Nase im '
          + 'Prompt nennen, sonst kamen die Ohren oft rosa.',
        '24 images × 20 epochs are 480 steps: on an RTX 5060 Ti about 2 h 10 min including the text encoder (13–16 s '
          + 'per step, at most 14.3 GB graphics memory). With learning rate 2e-4 and alpha 16 our Somi LoRAs matched the '
          + 'character at strength 1 from epoch 15 on (with 1e-4 only at 2.5). Name colors such as ears and nose in the '
          + 'prompt, otherwise the ears often came out pink.',
      ),
    },
    {
      head: t('Lizenz', 'License'),
      text: t(
        'Keine Bilder aus FLUX 3: Dessen Lizenz verbietet in 4(b), damit ein anderes Bildmodell zu trainieren; die App '
          + 'lehnt sie ab. Qwen-Image-Edit-2511, Qwen-Image-2512 und musubi-tuner stehen unter Apache-2.0.',
        'No images from FLUX 3: its license forbids in 4(b) training another image model with them; the app refuses '
          + 'them. Qwen-Image-Edit-2511, Qwen-Image-2512 and musubi-tuner are under Apache-2.0.',
      ),
    },
  ],
  // Bereich „Audio“ (seit 17.11.2026), Messwerte notizen/audio-bereich.md
  audiolab: [
    {
      head: t('Erst eine Auswahl', 'A selection first'),
      text: t(
        'Eine Auswahl von 30 bis 60 s als Vorschau rechnen und anhören, dann die ganze Spur. KI-Schritte laufen in '
          + 'Abschnitten: Anhalten behält das Fertige, Fortsetzen macht dort weiter.',
        'Render a 30-60 s selection as a preview and listen, then the whole track. AI steps run in sections: pausing '
          + 'keeps what is finished, resuming continues there.',
      ),
    },
    {
      head: t('Welches Modell', 'Which model'),
      text: t(
        'Stimme über Musik: Mel-RoFormer. Gespräche mit Geräuschen oder Publikum: Bandit v2 (rund 8 s je Minute Ton). '
          + 'Rauschen aus Sprache: MossFormer2 (rund 1 s je Minute). DeepFilterNet3 läuft auf dem Prozessor, entfernt '
          + 'aber auch Musik (in Musikpausen 25 bis 45 dB).',
        'Voice over music: Mel-RoFormer. Talk with noise or an audience: Bandit v2 (about 8 s per minute of audio). '
          + 'Noise in speech: MossFormer2 (about 1 s per minute). DeepFilterNet3 runs on the CPU but also removes music '
          + '(25 to 45 dB in music passages).',
      ),
    },
    {
      head: t('Ein Geräusch entfernen', 'Removing one sound'),
      text: t(
        '4 bis 10 Beispiele markieren, gern mit Gespräch darüber; „Alarme und Piepser suchen“ findet gleichbleibende '
          + 'Töne. Im Test war ein Zweiton-Alarm an nicht markierten Stellen 20 bis 22 dB leiser, die Sprache änderte '
          + 'sich um −0,04 dB.',
        'Mark 4 to 10 examples, talking over them is fine; “Find alarms and beeps” finds steady tones. In the test a '
          + 'two-tone alarm was 20 to 22 dB quieter at unmarked places, and speech changed by −0.04 dB.',
      ),
    },
    {
      head: t('Lange Aufnahmen', 'Long recordings'),
      text: t(
        'Einlesen braucht rund 2 s je Minute Ton (12 h in rund 15 min). Als Ergebnis eher MP3, M4A oder FLAC: WAV wird '
          + 'ab rund 3 h größer als 4 GB (dann RF64). Für Sprache reicht mono.',
        'Reading takes about 2 s per minute of audio (12 h in about 15 min). Prefer MP3, M4A or FLAC for results: WAV '
          + 'exceeds 4 GB beyond about 3 h (then RF64). Mono is enough for speech.',
      ),
    },
  ],
}

/** Aufklappbarer Kasten „Empfohlene Einstellungen“ für den gewählten Reiter, zugeklappt wie die übrigen Hinweise. */
export function Recommendations({ mode }: { mode: RecommendationMode }) {
  const tips = TIPS[mode]
  if (!tips.length) return null
  return (
    <details className="recommend" key={mode}>
      <summary>{t('Empfohlene Einstellungen', 'Recommended settings')}</summary>
      <ul>
        {tips.map((tip) => (
          <li key={tip.head}>
            <strong>{tip.head}:</strong> {tip.text}
          </li>
        ))}
      </ul>
    </details>
  )
}

// Kurzer Tipp unter der Modellwahl, immer sichtbar (Nutzer 31.10.2026: „im generieren berreich soll es immer "Hints"
// geben, was am besten funktioniert. kurz und klar.“ / „bei fotos auch.“). Ein bis zwei Sätze, nur Gemessenes (RTX 5060 Ti);
// je Modell, sonst je Modellfamilie, sonst je Reiter. Was vorgewählt ist, steht in features.recommended und hängt von Karte und
// Fassung ab: Bis 1.9.15 stand überall „1080p mit DFR“ oder „1328²“, auch auf Radeons und bei Fassungen ohne Vorwahl. Zeiten
// nennt der Knopf „Generieren“ für diese Karte. Ausführlich steht es im Kasten „Empfohlene Einstellungen“.
type TipModel = Pick<ModelInfo, 'id' | 'family' | 'gpu_note' | 'features'>
type TipText = string | ((m: TipModel) => string)
const rec = (m: TipModel) => m.features?.recommended
/** Format der Vorwahl: „1328²“ oder „1920 × 1088“; leer = keine */
const presetSize = (m: TipModel) => {
  const s = rec(m)?.size
  return !s ? '' : s[0] === s[1] ? `${s[0]}²` : `${s[0]} × ${s[1]}`
}
/** Bildmodelle mit gemessener Vorwahl um 2 MP, sonst dasselbe als Rat */
const twoMp = (m: TipModel, side: string) => (presetSize(m)
  ? t(`Vorgewählt: 2 MP (${presetSize(m)}, feinere Details als 1 MP bei doppelter Zeit).`,
    `Preselected: 2 MP (${presetSize(m)}, finer detail than 1 MP at twice the time).`)
  : t(`Bis 2 MP (${side}²) gibt es feinere Details als mit 1 MP, bei doppelter Zeit.`,
    `Up to 2 MP (${side}²) gives finer detail than 1 MP, at twice the time.`))
const KROMOSS_TIP = t(
  'Vorgewählt: 1 MP, damit ist es trainiert. Das fertige Bild beschreiben; soll der Prompt wörtlich gelten, den Ausbau '
    + 'abschalten.',
  'Preselected: 1 MP, what it was trained at. Describe the finished picture; switch the expansion off if the prompt should '
    + 'be taken literally.')
const TIP_BY_ID: Record<string, TipText> = {
  'qwen-image-2512-lightning': t(
    'Nur für Entwürfe (8 Schritte). Endassets mit der vollen Fassung und 50 Schritten.',
    'For drafts only (8 steps). Final assets with the full version and 50 steps.'),
  // Kromoss (seit 1.10.0): die Familie moss_image nennt sonst die 2 MP von MOSS-Image
  'kromoss-int8': KROMOSS_TIP,
  'kromoss-bf16': KROMOSS_TIP,
  // Kandinsky 6 (seit 0.5.25): Pro gemessen 5.12.2026 mit INT8-Attention, Lite 12.11.
  'kandinsky6-pro-distill-int8': t(
    'Für Szenen, bei denen LTX-2.5 die Handlung nicht trifft, deutlich langsamer. Sätze als <S>…<E> in den Prompt, '
      + 'den Klang ins Feld „Ton“. Mit Startbild (im Videoformat), sonst setzt Pro schwarze Balken oben und unten.',
    'For scenes where LTX-2.5 misses the action, clearly slower. Spoken lines as <S>…<E> in the prompt, the '
      + 'sound in the “Sound” field. Use a start image (in the video format), otherwise Pro adds black bars top and '
      + 'bottom.'),
  'kandinsky6-lite-distill-int8': t(
    'Nur für Entwürfe: Im Test hielt der Schmied das glühende Eisen mit bloßer Hand. Das Ergebnis mit Kandinsky 6 Pro rechnen.',
    'For drafts only: in the test the blacksmith held the glowing iron with his bare hand. Render the result with '
      + 'Kandinsky 6 Pro.'),
  'wan21-t2v-1.3b': t(
    'Klein und leicht, nur aus Text und ohne Ton. Die Bewegung ausdrücklich beschreiben.',
    'Small and light, from text only and without sound. Describe the motion explicitly.'),
  'wan22-ti2v-5b': t(
    'Kleiner als Wan 2.2 A14B: aus Text oder mit Startbild, ohne Ton. Die Bewegung ausdrücklich beschreiben; für Körper in '
      + 'schneller Bewegung ist A14B besser.',
    'Smaller than Wan 2.2 A14B: from text or with a start image, without sound. Describe the motion explicitly; for bodies '
      + 'in fast motion A14B is better.'),
}
const TIP_BY_FAMILY: Record<string, TipText> = {
  jeveration: t(
    'Acht Entwürfe in 512 × 512 in wenigen Sekunden. Den besten anklicken, dann „⇧ Fertigstellen“: Qwen-Image-2512 zeichnet '
      + 'ihn in 1024² neu, Anordnung und Licht bleiben, Schrift kommt erst dabei.',
    'Eight drafts at 512 × 512 in a few seconds. Click the best one, then “⇧ Finish”: Qwen-Image-2512 redraws it at 1024², '
      + 'layout and light stay, lettering only comes then.'),
  qwenimage: (m) => `${presetSize(m)
    ? t(`Vorgewählt: natives ${presetSize(m)} mit 50 Schritten (feinere Details als 1024² bei doppelter Zeit).`,
      `Preselected: native ${presetSize(m)} with 50 steps (finer detail than 1024² at twice the time).`)
    : t('Am besten im nativen 1328² mit 50 Schritten (feinere Details als 1024² bei doppelter Zeit).',
      'Best at the native 1328² with 50 steps (finer detail than 1024² at twice the time).')} ${t(
    'Stehende Figuren 1056 × 1584, Schrift in Anführungszeichen.', 'Standing figures 1056 × 1584, text in quotation marks.')}`,
  qwenimage21: t(
    'Nur nicht kommerziell. Bis zehn Referenzen, im Prompt als <image1>, <image2> … ansprechen.',
    'Non-commercial only. Up to ten references, addressed in the prompt as <image1>, <image2> …'),
  flux3: (m) => `${twoMp(m, '1440')} ${t(
    'Bearbeiten und Figuren halten mit Referenzbild; Stil zuerst nennen, müssen Anzahl oder Bauweise stimmen, „Prompt '
      + 'ausbauen“ abschalten.',
    'Editing and keeping characters with a reference image; name the style first, if counts or construction must be exact, '
      + 'switch off “Expand the prompt”.')}`,
  krea2: (m) => `${twoMp(m, '1408')} ${t(
    'Fotografisch mit wenig KI-Look; Bildausschnitt nennen („medium shot from the waist up“), sonst fehlt oft der Kopf.',
    'Photographic with little AI look; state the framing (“medium shot from the waist up”), otherwise the head is often cut '
      + 'off.')}`,
  moss_image: (m) => `${twoMp(m, '1408')} ${t(
    'Plakate und Schilder: das fertige Bild beschreiben, Schrift wörtlich in Anführungszeichen mit Ort und Schriftart.',
    'Posters and signs: describe the finished picture, text word for word in quotation marks with position and typeface.')}`,
  // Vulkan-Engine (ältere Radeons und GeForce, Intel Arc)
  flux3_gguf: t(
    'Die feinsten Details auf dieser Karte, bis vier Referenzbilder. Ganze Sätze schreiben: Ein eigener Ausbau des Prompts '
      + 'läuft hier nicht mit.',
    'The finest detail on this card, up to four reference images. Write full sentences: the prompt is not expanded by '
      + 'itself here.'),
  flux2_klein: t(
    'Schnell, nimmt bis vier Referenzbilder. Ganze Sätze schreiben.',
    'Fast, takes up to four reference images. Write full sentences.'),
  zimage_turbo: t(
    'Für Bilder mit Schrift: den Text in Anführungszeichen mit Ort und Art nennen. Nur aus Text, ohne Referenzbilder.',
    'For images with lettering: give the text in quotation marks with place and kind. From text only, no reference images.'),
  ltx25: (m) => {
    const best = m.features?.dfr && rec(m)?.quality !== 'standard'
    const first = best
      ? t('Vorgewählt: 1080p mit DFR, 5 s (Details über die ganze Länge, rund anderthalbfache Zeit).',
        'Preselected: 1080p with DFR, 5 s (detail over the whole clip, about 1.5 times the time).')
      : m.features?.dfr_caution
        ? t(`Vorgewählt: ${presetSize(m)} ohne DFR, 5 s; DFR in 1080p braucht ${m.features.dfr_needs_gb ?? 10} GB Grafikspeicher.`,
          `Preselected: ${presetSize(m)} without DFR, 5 s; DFR at 1080p needs ${m.features.dfr_needs_gb ?? 10} GB of graphics memory.`)
        : rec(m)?.quality === 'standard'
          ? t(`Vorgewählt: ${presetSize(m)} ohne DFR, 5 s; größer lief auf Radeons noch nicht sicher.`,
            `Preselected: ${presetSize(m)} without DFR, 5 s; larger has not run safely on Radeons yet.`)
          : ''
    return `${first} ${t(
      'Ein Absatz mit 4–8 Sätzen, laute Geräusche ausdrücklich nennen; ein Endbild hält Gesicht und Kamera.',
      'One paragraph of 4–8 sentences, name loud sounds explicitly; an end image holds face and camera.')}`.trim()
  },
  longcat_avatar: t(
    'Startbild halbnah, dazu klare Sprache ohne Musik. Im Prompt Haltung, Gestik und Licht beschreiben, nicht den Satz.',
    'A start image from the waist up, plus clear speech without music. In the prompt describe posture, gestures and light, not '
      + 'the line.'),
  magi2: t(
    'Nur nicht kommerziell, auch die Videos. 5 s dauern auf einer RTX 5060 Ti rund 15 Minuten. Ganze Sätze: Stil und Ort, Handlung, Kamera, Ton.',
    'Non-commercial only, videos included. 5 s take about 15 minutes on an RTX 5060 Ti. Whole sentences: style and place, action, camera, sound.'),
  ltx25_gguf: (m) => `${presetSize(m) ? t(`Vorgewählt: ${presetSize(m)}, kurze Clips.`, `Preselected: ${presetSize(m)}, short clips.`) : ''} ${t(
    'Mit Ton, aus Text oder mit Startbild; ohne DFR, Endbild und Anschluss. Laute Geräusche und die Bewegung im Hintergrund '
      + 'ausdrücklich nennen.',
    'With sound, from text or with a start image; no DFR, end image or chain. Name loud sounds and the motion in the '
      + 'background explicitly.')}`.trim(),
  minimax_h3: (m) => `${m.features?.refine
    ? rec(m)?.quality === 'refine'
      ? t('Vorgewählt: „Bestes Bild“, zwei Durchgänge in 1080p. „Entwurf zuerst“ rechnet nur den ersten, „⇧ Final“ den zweiten.',
        'Preselected: “Best picture”, two passes at 1080p. “Draft first” computes only the first one, “⇧ Final” the second.')
      : t('Vorgewählt: ein Durchgang in 1344 × 768. „Bestes Bild“ (zwei Durchgänge in 1080p) braucht viel Arbeitsspeicher.',
        'Preselected: one pass at 1344 × 768. “Best picture” (two passes at 1080p) needs a lot of system RAM.')
    : m.features?.missing?.refine
      ? t('Für „Bestes Bild“ (zwei Durchgänge in 1080p) fehlen zwei Zusatzdateien, oben „Zusätze laden“.',
        'For “Best picture” (two passes at 1080p) two extra files are missing, see “Download extras” above.')
      : t('Vorgewählt: ein Durchgang in 1344 × 768.', 'Preselected: one pass at 1344 × 768.')} ${t(
    'Der Prompt entscheidet: erst das Startbild beschreiben, dann die Handlung mit Tempo, dann die Kamera.',
    'The prompt decides: describe the start image first, then the action with its pace, then the camera.')}`,
  minimax_h3_ref2va: (m) => {
    const extras = [rec(m)?.sparse_attention === 'spark-attn' ? 'Spark' : rec(m)?.sparse_attention, rec(m)?.int8_attention ? 'INT8' : '',
      rec(m)?.step_cache ? t('Schritt-Cache', 'step cache') : ''].filter(Boolean).join(' + ')
    return `${extras ? t(`Vorgewählt: 20 Schritte + ${extras}.`, `Preselected: 20 steps + ${extras}.`) : ''} ${t(
      'Referenzen als <Picture 1> … ansprechen, Bewegung mit Tempo beschreiben. Ein Layout-Video (<Video 1>) braucht gut '
        + 'doppelt so lange.',
      'Address references as <Picture 1> …, describe the pace of every movement. A layout video (<Video 1>) takes a good '
        + 'twice as long.')}`.trim()
  },
  minimax_h3_fast: t(
    'Fest 8 Schritte und kaum Zeitlupe: bewegt sich fast wie LTX-2.5. Nur Text und Startbild.',
    'Fixed 8 steps and hardly any slow motion: moves almost like LTX-2.5. Text and start image only.'),
  wan: t(
    'Bewegung ausdrücklich beschreiben, ohne Ton. LTX-2.5 ist der schnellere Weg mit Ton.',
    'Describe the motion explicitly, no sound. LTX-2.5 is the faster way, with sound.'),
  wan22: (m) => `${rec(m)?.size
    ? rec(m)?.int8_attention
      ? t('Vorgewählt: 720p, 5 s mit INT8-Attention.', 'Preselected: 720p, 5 s with INT8 attention.')
      : t('Vorgewählt: 720p, 5 s.', 'Preselected: 720p, 5 s.')
    : ''} ${t(
    'Für Körper in schneller Bewegung, ohne Ton: die Bewegung Schritt für Schritt beschreiben, Personen zählen.',
    'For bodies in fast motion, without sound: describe the motion step by step, count the people.')}`.trim(),
  wan22_gguf: t(
    'Aus Text oder mit Startbild, ohne Ton. Die Bewegung ausdrücklich beschreiben.',
    'From text or with a start image, without sound. Describe the motion explicitly.'),
  stable_audio: t(
    'Kurze Effekte 3–8 s. Den Klang beschreiben („heavy metal sword clash, single impact, dry“).',
    'Short effects 3–8 s. Describe the sound (“heavy metal sword clash, single impact, dry”).'),
  stable_audio3: (m) => `${rec(m)?.seconds ? t(`Vorgewählt: ${rec(m)?.seconds} s.`, `Preselected: ${rec(m)?.seconds} s.`) : ''} ${t(
    'Musik ohne Gesang: ein Satz mit Gattung, Instrumenten und Stimmung, dann „BPM: 100.“',
    'Music without vocals: one sentence with genre, instruments and mood, then “BPM: 100.”')}`.trim(),
  qwen3_tts: t(
    'Stimme in einem Satz beschreiben. Für dieselbe Stimme über viele Sätze eine gelungene Probe als Aufnahme wählen.',
    'Describe the voice in one sentence. For the same voice over many sentences, choose a good take as the recording.'),
  triposg: t(
    'Freigestelltes Objekt ohne Boden und Schatten. Nur Geometrie; vor dem Einsatz im Spiel retopologisieren.',
    'Cut-out object without floor and shadow. Geometry only; retopologize before using it in a game.'),
  trellis2: t(
    'Freigestelltes Objekt ohne Boden und Schatten. Mit PBR-Texturen; gemalte Schrift wird nicht lesbar.',
    'Cut-out object without floor and shadow. With PBR textures; painted text does not become readable.'),
}
const TIP_BY_MODE: Partial<Record<RecommendationMode, string>> = {
  image: t(
    'Endassets mit Qwen-Image-2512, Bearbeiten mit FLUX 3, Fotos mit Krea 2, Schrift und Plakate mit MOSS-Image.',
    'Final assets with Qwen-Image-2512, editing with FLUX 3, photos with Krea 2, text and posters with MOSS-Image.'),
  video: t('Erste Wahl LTX-2.5: Bild und Ton in einem Durchgang. Spricht jemand eine Aufnahme: LongCat-Video-Avatar.',
    'First choice LTX-2.5: picture and sound in one pass. If someone speaks a recording: LongCat-Video-Avatar.'),
  audio: t('Effekte mit Stable Audio Open, Musik mit Stable Audio 3.', 'Effects with Stable Audio Open, music with Stable Audio 3.'),
  speech: t('Stimme beschreiben mit Qwen3-TTS, Stimme einer echten Person aus einer Aufnahme mit Chatterbox (auch Türkisch).',
    'Describe a voice with Qwen3-TTS, a real person\'s voice from a recording with Chatterbox (Turkish too).'),
  '3d': t(
    'Erst ein freigestelltes Bild ohne Boden und Schatten, dann das Mesh.',
    'First a cut-out image without floor and shadow, then the mesh.'),
  restore: t(
    '„Automatisch“ erkennt Wasserflecken und Risse (20 von 21 Fotos richtig) und wählt gründlich oder schonend. Zwei '
      + 'Varianten in voller Größe vergleichen; Farbhinweise senken Farbfehler um rund 40 %.',
    '“Automatic” detects water stains and cracks (20 of 21 photos right) and picks thorough or gentle. Compare two '
      + 'variants at full size; color hints cut color errors by about 40 %.'),
}
const tipText = (x: TipText | undefined, m: TipModel) => (typeof x === 'function' ? x(m) : x)

/** Der Tipp für dieses Modell auf dieser Karte, sonst der allgemeine des Reiters. Der nennt Modelle, die auf Karten ohne CUDA und
 *  ROCm nicht laufen: dort (gpu_note) nur der eigene Hinweis */
export const tipFor = (mode: RecommendationMode, model?: TipModel | null): string | undefined => (mode === 'restore' ? TIP_BY_MODE.restore
  : (model && tipText(TIP_BY_ID[model.id] ?? TIP_BY_FAMILY[model.family], model)) || (model?.gpu_note ? undefined : TIP_BY_MODE[mode]))

/** Kurzer Tipp, was am besten funktioniert, immer sichtbar unter der Modellwahl (beim Restaurieren immer der Fotos-Tipp). */
export function ModelTip({ mode, model }: {
  mode: RecommendationMode
  model?: TipModel | null
}) {
  const text = tipFor(mode, model)
  // Hinweis zur eigenen Karte (registry.gpu_advice): z. B. ältere Radeons „läuft über Vulkan, langsam“ oder
  // „Video nur mit Wan 2.1 1.3B“, Karten ohne FP4-Einheiten; steht so auch unter „Modelle“.
  const note = model?.gpu_note
  if (!text && !note) return null
  return (
    <>
      {text && (
        <p className="model-tip">
          <strong>{t('Tipp', 'Tip')}:</strong> {text}
        </p>
      )}
      {note && <p className="warn-text small">{note}</p>}
    </>
  )
}
