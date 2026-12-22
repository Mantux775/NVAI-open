# Beste Einstellungen je Aufgabe

Was für welche Aufgabe am besten funktioniert hat, gemessen auf einer RTX 5060 Ti mit 16 GB (Windows, NVAI-open 1.7.0).
Das meiste wählt NVAI-open selbst vor (`features.recommended`); diese Seite sagt, warum, und was man ändert, wenn die
Vorgabe nicht passt. Zeiten auf deiner Karte: der grüne Knopf in der App oder `estimate` über MCP. English:
[../SETTINGS.md](../SETTINGS.md). Einzelheiten und Messreihen: [MODELLE.md](MODELLE.md), das Studio: [STUDIO.md](STUDIO.md),
für Agenten: [CLAUDE_CODE.md](../CLAUDE_CODE.md#recommended-settings-at-a-glance).

## Bilder

| Ziel | Modell und Einstellungen | Gemessen |
|---|---|---|
| Endasset, Schrift im Bild | `qwen-image-2512-nvfp4`, 50 Schritte, cfg 4; ganze englische Sätze, Schrift in Anführungszeichen mit Ort und Art | Schrift buchstabengenau; 1024² in rund 100 s, das native 1328² in rund 200 s mit feinerem Detail |
| Erst viele Entwürfe | Jeveration (acht Entwürfe in 512² in rund 2,5 s), dann „⇧ Fertigstellen“ am besten | Aufbau und Licht bleiben, die Schrift kommt mit dem Fertigstellen (rund 22 s) |
| Bild bearbeiten, Figur halten, Vorlagen kombinieren | `flux3-klein-nvfp4` mit Referenzbildern; sagen, was sich ändert und was bleibt | 13–30 s; für genaue Anzahl, Bauweise oder Blickrichtung „Prompt ausbauen“ aus (mit ihm eine zweite Angelschnur in 4 von 6 Bildern, ohne in 0 von 2) |
| Fläche mit Maske füllen (FLUX 3) | nur beschreiben, was in die Fläche gehört (Material, Form, was dahinter liegt); Maske eng halten | ein Prompt fürs ganze Bild kam als ganze Szene im Kleinen in der Fläche zurück (2 von 2), nur die Fläche beschrieben war sauber (2 von 2) |
| Fotografischer Look, natürliche Hände und Gesichter | `krea2-turbo-nvfp4`, Bildausschnitt nennen („medium shot from the waist up, his whole head inside the frame“) | rund 20 s; ohne Ausschnitt fehlte der Kopf in 3 von 3 Bildern |
| Plakat oder Schild, frei verkäuflich | `moss-image-sft-int8` (Apache-2.0), 50 Schritte; das fertige Bild beschreiben | in jedem Test buchstabengenau, rund 51 s |
| Personen | Hochformat für stehende Figuren (832 × 1216), bei Qwen `hires`, bei FLUX 3 ein größeres Format; Herkunft als Region plus Merkmale | im Quadrat fehlen Figuren öfter die Füße |
| Schnellere Bilder auf NVIDIA | Schalter „INT8-Attention für Bilder“ im Klappmenü der Speicher-Anzeige | Qwen 50 Schritte 73,5 statt 88,7 s, FLUX 3 −15 %, Krea 2 −7 %; derselbe Seed gibt ein anderes Bild, deshalb aus |
| Altes Foto | „Restaurieren“ mit automatischer Reparatur, zwei Varianten, bekannte Farben als Hinweis | die Automatik traf 20 von 21 Testfotos; Farbhinweise senken die Farbabweichung um 40 % |

## Video

| Ziel | Modell und Einstellungen | Gemessen |
|---|---|---|
| Höchste Qualität | LTX-2.5 in 1920 × 1088 mit „Höchste Qualität (DFR)“; NVFP4 auf RTX 50, INT8 auf RTX 20–40 | 5 s in rund 330 s, Gesichter und Stoffe über den ganzen Clip scharf |
| Schnelleres 1080p | LTX-2.5 Standard in 1920 × 1088 (INT8-Attention ist auf NVIDIA vorgewählt) | 5 s in rund 160 s |
| Volle Geschwindigkeit mit 16 GB | während der Rechnung keine Browser-Tabs, die viele Videos zeigen oder abspielen | derselbe Clip brauchte bei freier Karte 164 s, 328 s, solange der Browser 3–5 GB hielt |
| Entwurf | LTX-2.5 in 1280 × 704, das Finale in 1920 × 1088 | 5 s in rund 76 s; Hochskalieren ersetzt das Finale nicht (bei schneller Bewegung rundete es Kanten und erfand Inhalte) |
| Schneller dekodieren | „Schnell dekodieren“ (Faltungs-VAE) unter den Video-Zusätzen | 5 s in 1080p in 33 statt 77 s dekodiert, in 720p ein ganzer Auftrag 74 statt 87 s; etwas mehr Kontrast und Farbe, keine Nähte |
| Prompt | ein Absatz mit 4–8 Sätzen im Präsens: Einstellung, Ort und Licht, Handlung, Figuren, Kamera, Ton; laute Geräuschquellen und die Bewegung im Hintergrund nennen | leise beschriebene Geräusche kamen mit −41 bis −52 LUFS (NVAI-open hebt solche Spuren auf −23 LUFS an); ein nicht genannter Hintergrund stand still |
| Ein Video mit vielen bewegten Dingen (Fahrzeuge, Staub, Hintergrund) | Startbild-Kompression 33 (Vorgabe seit 1.9.2, Feineinstellung) | mit 33 statt 18 bewegte sich das Bild 1,3- bis 2,7-mal so stark, der Hintergrund bis 3,5-mal, Gesichter gleich stabil; bei fünf Gesangs-Nahaufnahmen gab 18 keine schärferen Augen (Median 0,97×), nur ein Drittel weniger Bewegung |
| Startbilder aus mehreren Referenzen (FLUX 3) | Referenzen mit 0,5 MP (Vorwahl seit 1.9.2) | 49 statt 86 s in 1920 × 1088 mit drei Referenzen, praktisch gleiches Bild |
| Startbilder, in denen Richtung und Bauweise stimmen müssen (MiniMax H3-Image; in EU, UK, Südkorea und USA eigene Lizenz nötig) | `minimax-h3-image-nvfp4`, die Karten als `<Picture 1>`, `<Picture 2>` …, 1920 × 1088 oder 2880 × 1632 | Richtung und Bauweise in 8 von 8 Bildern richtig, bei FLUX 3 in 1 von 4; zwei Bilder in 149–165 s statt 116–119 s; kräftigere Farben und mehr Kontrast |
| Eine Person gegen die Figur einer Karte tauschen (MiniMax H3-Image) | die Character-Swap-LoRA mit Stärke 1,0, das Bild als `<Picture 1>`, die Figur als `<Picture 2>`, rund 1 MP | Gesicht und Kostüm aus der Karte, Haltung, Licht und Kamerawinkel blieben (zwei Bilder in rund 90 s) |
| Ein Clip, der vom ersten Bild an läuft | Vorlauf 1,4 s: das Studio erzeugt ihn und steigt danach ein (seit 1.9.2, Projekteinstellung), sonst so viel länger erzeugen und danach einsteigen; die Handlung als schon laufend schreiben („is singing“, nicht „starts to“) | nach dem Startbild stand LTX-2.5 0,6–1,2 s; mit 1,4 s Vorlauf liefen 10 von 10 Clips ab dem Einstieg (höchstens 0,08 s Stillstand); der Prüfschritt meldet einen stehenden Anfang |
| Gesicht halten | ein Startbild (FLUX 3 aus einem scharfen Frontalfoto), Gesicht ab 250 px; mit ruhiger Kamera auch ein Endbild oder eine Schleife | Gesichtsähnlichkeit 0,80–1,0 mit Start = Endbild, 0,29–0,44 nur mit Startbild |
| Eine echte Person vor Grün gefilmt, Ähnlichkeit genau | Generieren → Greenscreen (seit 1.9.3), „Ganzes Video freistellen“: das echte Spiel auf einem erzeugten Hintergrund, der Ton wie aufgenommen; ein Startbild daraus plus die Aufnahme als Ton von LTX-2.5 gibt Lippen, die dem Satz folgen, aber ein neu gezeichnetes Gesicht | rund 1 s je Bild in 1080p auf dem Prozessor; Lockenränder teils durchsichtig, graue Haare ohne Grün, Farben im Inneren unverändert ([Greenscreen](GREENSCREEN.md)) |
| Kleine Gesichter | näher heran, Augenabstand ab etwa 70 px bei 1080 Zeilen, wenn die Person singt oder den Kopf bewegt, nie unter 40 px (NVAI misst jedes Bild); im Video das Finalformat mit demselben Seed oder „☺ Gesicht nachrechnen“ | bei 34 px zerfiel ein Gesicht, sobald sich der Kopf bewegte (2 von 2), ab 72 px hielt es in 9 von 9 Gesangs-Clips; bei 105 px verlor ein Gesicht einmal die Pupillen, im Video nachgerechnet waren sie in jedem Bild sauber; Standbilder unter 30 px saßen nachgerechnet schief, also näher neu |
| Andere Kleidung oder Objekte in einem fertigen Clip | „⇄ Im Video tauschen“ → „Aussehen ändern“, ein englischer Satz zur Änderung | Hafenclip: gelbe Regenjacke statt Pullover, gleiche Kopfdrehung, Schritt und Schwenk, Ton bleibt; 3 s in 1280 × 704 in 177 s |
| Breiige Zähne in einem Clip mit Sprechen | „☺ Gesicht mit Ton nachrechnen“ (automatisch: ab 150 px nur der Mund) | Kapitän mit 377 px: saubere Zähne, Augen und Haut unverändert; das ganze Gesicht neu wirkte weich; 5 s in rund 2 min |
| Zwei Clips ohne Naht | eine Kette (Studio: Anschluss-Marker; Generieren: Clip fortsetzen) | die letzten 25 Bilder tragen die Bewegung weiter |
| Körper in schneller Bewegung | Wan 2.2 A14B (Lightning und INT8 vorgewählt, 720p) | 5 s in rund 290 s, der Körper blieb anatomisch richtig, wo LTX-2.5 ihn verschmierte |
| Zerlaufener Druck auf einem Produkt | „🏷 Druck wiederherstellen“ mit einem scharfen Bild derselben Produktseite | rund 2 min je 5 s in 720p, nur Prozessor |
| Viele DFR-Läufe auf einer Karte mit 16 GB | **Speicherreserve** im Klappmenü der Speicher-Anzeige (seit 1.9.5; vorher `{"args": ["--vram-headroom", "2"]}` in `comfy_start.json` im Datenordner) | DFR 1080p 5 s in 311–352 statt 431 s, bildgleich; Qwen-Image-2512 9 % langsamer, also nur, wenn vor allem DFR gerechnet wird; hilft nicht bei Clips über 5 s |
| Szenen mit Startbild in 1080p auf einer Karte mit 16 GB | höchstens rund 3,6 s: Das Studio rechnet 1,4 s Vorlauf dazu | 5,7 s gerechnet brauchten 13–16 min, bis 5 s 3–5 min |
| Musikvideo auf einer AMD Radeon (ROCm) | Projekt 1280 × 720 in Standardqualität, ohne DFR (wählt der Assistent) | LTX-2.5 5 s in 720p rund 6 min auf einer RX 9060 XT, 1080p stürzte ab |
| MiniMax H3 (in EU, UK, Südkorea und USA eigene Lizenz nötig) | bestes Bild: Startbild plus „Bestes Bild“ (seit 1.9.15: zwei Durchgänge, der zweite mit NVIDIAs Refiner; mit seinen zwei Zusatzdateien, 4,5 GB, vorgewählt), 5,2 s, danach „Finalisieren“ für den Clip, der bleibt ([MINIMAX_QUALITAET.md](MINIMAX_QUALITAET.md#bestes-bild-startbild-und-zwei-durchgänge)); sonst und als Entwurf 1344 × 768 (dafür ist H3 gebaut), 20 Schritte, keine Turbo-LoRA; auf NVIDIA RTX 30/40/50 Rechenweg tela (Auto, seit 1.9.11) mit Spark und LiteCa, auf RTX 50 mit tela's NVFP4-Fassung (Modelle → Deine Hardware, „NVFP4 laden“), auf RTX 30/40 mit höchstens 32 GB Arbeitsspeicher mit seiner INT4-Fassung („INT4 laden“, ungemessen), sonst ComfyUI mit sol-attn und INT8-Attention; der Prompt entscheidet am meisten: erst das Startbild, wie es ist, dann die Handlung mit Tempo, zuletzt die Kamera, 200 bis 350 Wörter ([so schreibst du ihn](MINIMAX_QUALITAET.md#den-prompt-schreiben); „Prompt ausbauen“ macht das aus einer Idee), im Format von MiniMax (seit 1.9.14 automatisch umgewandelt, `minimax_format`); ruhige Einstellungen mit Gesichtern ab rund 200 px (für lebhafte LTX-2.5); das Tempo jeder Bewegung beschreiben | 5,2 s: Bestes Bild in 1920 × 1056 395 s, Finalisieren rund 260 s dazu; in 1344 × 768 tela NVFP4 266 s, tela INT8 306 s, ComfyUI 532 s; 2,3 s in 1920 × 1088: tela NVFP4 208 s, tela INT8 254 s, ComfyUI 415 s; das Format brachte +14 bis +32 % Schärfe im Gesicht ohne Mehrzeit ([MINIMAX_QUALITAET.md](MINIMAX_QUALITAET.md)); von der Turbo-LoRA (8 Schritte) wird abgeraten: In 1080p fehlten Nebenhandlung und viel vom Ton |
| Vor jedem langen Lauf | die GPU frei: Spiele und Browser-Tabs mit laufendem Video schließen; NVAI-open fragt vor langen Video- und Studio-Läufen nach, wenn ein anderes Programm auf der Karte rechnet (seit 1.9.11) | ein Browser-Tab mit Video genügte, um LTX-2.5 zu halbieren (164 statt 328 s mit freier Karte) |
| Charakterblätter fürs Video | Generieren → Charakterblätter (seit 1.9.0): je Figur, Fahrzeug oder Requisit eine Karte; erst das Hauptbild (zwei zur Auswahl), dann jede Ansicht einzeln mit ihm als Vorlage; jedes Merkmal in die englische Beschreibung | alle Ansichten in einem Bild gaben Köpfe von 90–140 px mit kaputten Augen; einzeln hielten Gesichter und die Bauweise der Fahrzeuge; kleine Gesichter werden mit der Nahaufnahme automatisch nachgerechnet |
| Kamera und Bewegung aus einem grauen Blocking (MiniMax H3) | Generieren → Blocking (stellt es ein), `minimax-h3-ref2va-int8`, Weg „Layout/Blocking“: das Blocking als `<Video 1>`, je Person ein Charakterblatt, jede Person an eine Puppenfarbe gebunden, „exactly two people“ | 8 s in 1344 × 768 in 31 min; 1920 × 1088 nur für rund 3 s (15,1 von 16 GB); nicht hochskalieren (an einem schnell bewegten Clip rundete RelayVSR Kanten und erfand Inhalte). Im Test folgten Kamerafahrt, das Paar und die hochgeklappte Stadt dem Blocking, und das Paar sah aus wie auf den Charakterblättern (von hinten gesehen). |
| Kandinsky 6 Pro (NVIDIA; Ton nicht kommerziell) | wenn LTX-2.5 die Handlung nicht trifft; ein Startbild im Videoformat | 5 s in 864 × 480 in rund 9 min mit der vorgewählten INT8-Attention |

## Ton

| Ziel | Modell und Einstellungen | Gemessen |
|---|---|---|
| Soundeffekt | Stable Audio Open; den Klang selbst beschreiben („heavy metal sword clash, single impact, bright metallic ring“), 3–8 s | rund 12 s für 6 s |
| Musik | Stable Audio 3 Medium; ein Satz mit Gattung, Instrumenten, Stimmung, dann „BPM: 100.“; 30–120 s; kein Gesang | 60 s in rund 9–12 s |
| Sprecherstimme über viele Sätze | Qwen3-TTS: die Stimme in einem Satz beschreiben, den besten Satz behalten und als Vorlage für die übrigen nehmen | übernommene Sätze blieben bei 0,99 Ähnlichkeit |
| Stimme einer echten Person (auch Türkisch und 18 weitere Sprachen) | Chatterbox: eine Aufnahme der Person (8–10 s Sprache, ein Video geht) und die Sprache; Ausdruck ruhig, bei lauten Sätzen angespannt; drei Takes, die ersten zwei anhören | 0,90–0,96 Ähnlichkeit zum echten Sprecher (Qwen3-TTS 0,47–0,95); falsche Wörter nach hinten |
| Echte Person spricht im Video | LTX-2.5: ein echtes Einzelbild der Person als Startbild und ein zweites als Endbild (halbnah, Augenabstand mindestens 70 px in der Videogröße), der gewählte Satz als Ton (`audio_asset_id`); nie „subtitles“ oder „no music“ in den Prompt | Gesichtsähnlichkeit 0,77 im Mittel und 0,84 am Ende statt 0,34 im Ganzkörperbild; „No cuts, music, or subtitles.“ gab eingebrannte Untertitel mit Fehlern |
| Ein Foto, das spricht | Reiter Sprache: ein Foto unter „Foto, das spricht“, ein Gesicht von vorn mit geschlossenem Mund; „Genau“ für das Ergebnis, „Schnell“ zum Ausprobieren | 7,8 s Sprache in 42 s (Genau) bzw. 17 s (Schnell); trainiert auf Englisch und Nepali; bei Deutsch die Lippen ansehen |

## Studio

| Ziel | Einstellung | Gemessen |
|---|---|---|
| Musik unter Sprache | Projekteinstellung „Musik unter Sprache leiser (Ducking)“ | die Musik wird unter jedem Satz der Spur „Stimme“ um 10 dB leiser, mit kurzem Vorlauf und weichem Übergang |
| Klare Augen in Gesangs-Nahaufnahmen | kein Rütteln und Hüpfen im Prompt, die Kamera fest am Fahrzeug, den Blick nennen („His eyes stay wide open and he looks straight into the camera.“) | gleicher Seed und gleiches Startbild: 7 von 7 Nahaufnahmen mit offenen, scharfen Augen (bis 2,5×); der Hintergrund bewegte sich nur dort 20–40 % weniger, wo das Rütteln die Bewegung war |
| Musikvideo zu deinem eigenen Song | erster Weg im Assistenten, oder: Song auf A1, „♪ Zum Song“ je Szene (Lippensynchron für wer singt, nur Begleitung für Band und Action), nach dem Übernehmen „Alle Clips an den Song angleichen“ ([MUSIKVIDEO.md](MUSIKVIDEO.md)) | LTX-2.5 baute den vorgegebenen Song in seinem Ton nach (Treffer rund 0,99); Clips lagen vor dem Angleichen bis 0,9 s daneben; mit dem ganzen Song singt jeder sichtbare Mund mit |
| Musikvideo mit Geräuschen | Projekteinstellung „Effekte unter der Musik halten“ (seit 1.9.2) | Ton der Videos und Geräusche bleiben mindestens 6 dB unter der Musik, abgesenkt wird nur Lauteres |
| Beste Exportqualität | die verlustfreie Kopie eingeschaltet lassen (Vorgabe), YouTube 1080p mit 24 Mbit/s | Export aus der verlustfreien Kopie 42,3 statt 37,7 dB aus dem MP4 |
| Welcher Encoder lief | steht nach dem Export (NVIDIA, AMD, Intel Quick Sync oder Software) | NVENC, AMF und Quick Sync werden in dieser Reihenfolge probiert, der Prozessor zuletzt |
| Langer Film aus einer Geschichte | Weg „Langes Video aus einem Szenario“ im Assistenten: höchstens vier Anschlüsse, dann ein Schnitt mit neuem Startbild | der Schnitt mit neuem Startbild verhindert, dass Gesichter und Farben wegdriften |

## Hardware

| Karte | Was NVAI-open macht | Hinweis |
|---|---|---|
| RTX 50 | NVFP4-Fassungen, INT8-Attention für Video | die Referenzkarte aller Zeiten hier |
| RTX 20, 30, 40 | INT8-Fassungen, INT8-Attention für Video; LTX-2.5 auf RTX 30/40 bis 16 GB als W4A8 (seit 1.8.0) | NVFP4 würde Schicht für Schicht entpackt, viel langsamer; W4A8 passt in 16 GB und rechnete auf einer RTX 50 so schnell wie NVFP4 |
| Radeon RX 7000/9000 (ROCm, experimentell) | LTX-2.5 mit 1280 × 704 vorgewählt; Generieren warnt über diesem Format; INT8-Attention für Video als Schalter auf RDNA 3 und 4 | ein 1080p-Lauf endete auf einer RX 9060 XT mit einem Absturz von Windows (der Rechner war damals übertaktet und läuft seitdem ohne stabil; 1080p nicht erneut getestet); [KARTEN.md](KARTEN.md) |
| Ältere Radeons und Intel Arc (Vulkan) | GGUF-Modelle über stable-diffusion.cpp; „Grafikspeicher für Vulkan“ auf Automatik lassen (seit 1.9.15); Intel: Treiber 32.0.101.8974 oder neuer | mit der ermittelten Grenze brauchten 2 s LTX-2.5 59 statt 86 s; [KARTEN.md](KARTEN.md#grafikspeicher-über-vulkan) |
| Jede Karte, Agenten | `estimate(kind, params)` vor einem langen Auftrag; `health().hardware` sagt, wie verlässlich Zeiten auf dieser Karte sind | auf der Referenzkarte trafen die Schätzungen die gemessenen Zeiten bis auf wenige Prozent |
