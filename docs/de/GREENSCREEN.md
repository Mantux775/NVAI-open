# Greenscreen: Startbilder und freigestellte Videos

Generieren → **Greenscreen** (seit 1.9.3) stellt Personen frei, die vor Grün (oder Blau) gefilmt wurden, und setzt sie
in eine Szene. Am Gesicht rechnet keine KI: Die Person bleibt die echte, mit ihren Lippen und ihrem Timing. Es läuft
auf dem Prozessor, also mit jeder Grafikkarte, auch mit Radeons.

![Links: zwei Fotos vor einem Greenscreen. Rechts: dieselben Personen auf einer leeren Bühne, freigestellt mit den Vorgaben, das Licht von der Bühne übernommen](../images/greenscreen-before-after.jpg)

## Zwei Ergebnisse

- **Startbild** (PNG): ein Bild deiner Aufnahme in der neuen Szene. Unter Video belebt LTX-2.5 es; gib ihm deine
  Aufnahme als Ton („Ton vorgeben“), dann folgen die Lippen deinem Originalsatz. LTX-2.5 zeichnet das Gesicht in jedem
  Bild neu, die Ähnlichkeit hängt also an der Gesichtsgröße: eine Nahaufnahme planen.
- **Das ganze Video freigestellt:** jedes Bild auf dem Hintergrund, der Ton bleibt, wie er aufgenommen ist. Das echte
  Spiel, an der Person wird nichts erzeugt: die Wahl, wenn die Ähnlichkeit am meisten zählt. Gerechnet wird
  auf dem Prozessor: Ein Clip von 6 Sekunden in 1080p braucht auf einem Ryzen 7 mit acht Kernen rund 50 Sekunden, auf
  kleineren länger.

## Mit MiniMax H3 übertragen (Ripple)

Bei einem Video gibt es einen dritten Weg (seit 1.9.4): **Mit H3 übertragen** macht aus dem aktuellen Bild ein Startbild
und lässt MiniMax H3 es auf den Clip um dieses Bild übertragen (3 oder 5 s). Bewegung, Timing und Ton der Aufnahme
bleiben, und das Licht der Szene liegt in jedem Bild auf der Person. Anders als bei den beiden Ergebnissen oben rechnet
H3 das ganze Bild neu, mit 1 MP (16:9: 1332 × 750), feine Details werden also weicher. Im Test blieben Gesicht und beide
Hände wie aufgenommen, und der Ton lag auf 10 ms genau auf dem Bild; 5 s brauchten auf einer RTX 5060 Ti 16 GB rund
11 min (6 Schritte, sol-attn und INT8-Attention, rund 12 GB Grafikspeicher).

> **⚠️ In der EU, in Großbritannien, Südkorea und den USA ohne eigene Lizenz von MiniMax nicht erlaubt.** Die MiniMax H3
> Community License gilt auch für diesen Weg und seine Ergebnisse.

Er braucht MiniMax H3 (`minimax-h3-fl2va-int8`) mit der Pika-H3-Flex-LoRA und der Ripple-LoRA von WepeNerd (unter
„Modelle“); der erste Lauf richtet WepeNerds Ripple-Knoten (MIT) in einer festen Fassung ein.

## Schritt für Schritt

1. **Aufnahme:** ein Bild oder Video aus dem Verlauf oder hochladen. Bei einem Video dort anhalten, wo das Startbild
   sein soll.
2. **Hintergrund:** erzeugen (Ort, Licht, Tageszeit und die Augenhöhe deiner Aufnahme; zwei Varianten mit deinem
   Bildmodell), ein Bild oder Video aus dem Verlauf nehmen (ein Video läuft mit dem freigestellten Clip mit) oder eine
   Farbe.
3. **Format:** 1088 × 1920 oder 1920 × 1088 für LTX-2.5 in 1080p, 704 × 1280 oder 1280 × 704 in 720p (Radeon-Karten).
   Die Person behält ihre Höhe im Bild und steht unten mittig.
4. **Freistellen:** Die Schirmfarbe kommt vom Bildrand. Die Vorgaben passen für die meisten Aufnahmen; die Vorschau
   zeigt das Bild oder die Matte (weiß = Person).
5. **Platzierung und Licht:** Größe und Lage und wie viel vom Licht des Hintergrunds die Person übernimmt.
6. **Projekt** (wahlweise): Die Ergebnisse kommen in den Ordner eines Studio-Projekts.

## Einstellungen

| Einstellung | Vorgabe | Wann ändern |
|---|---|---|
| Toleranz | 50 % | Schirmflecken oder Schatten bleiben: höher. Teile der Person verschwinden: niedriger |
| Weiche Kante | 50 % | Haare oder Bewegungsunschärfe wirken ausgeschnitten: höher |
| Grün aus den Kanten nehmen | 60 % | Grünstich auf grauen Haaren, Haut oder Weiß: höher. Grüne Kleidung wird grau: niedriger |
| Rand verkleinern | 20 % | Ein heller Ring um die Haare: höher |
| Licht des Hintergrunds übernehmen | 50 % | Die Person wirkt eingeklebt: höher |

Was der Keyer tut: die Schirmfarbe je Bereich (Boden und Wand je ihre eigene), Kanten aus der Mischung von Schirm und
Person (Haarsträhnen teils durchsichtig), das Schirmlicht in Richtung der Schirmfarbe herausgenommen (graue Haare
werden wieder grau, Haut bleibt, wie sie ist), Markierungskreuze und Flecken entfernt.

## Tipps

- **Den Schirm gleichmäßig ausleuchten** und die Person ein paar Schritte davor stellen: weniger Schatten, weniger Grün
  auf Haaren und Schultern.
- **Keine grüne Kleidung** vor Grün: Sie wird mit freigestellt. Für grüne Kleidung einen blauen Schirm nehmen.
- **Dasselbe Licht im Hintergrund:** das Licht deiner Aufnahme und die Augenhöhe der Kamera beschreiben. Sonst wirkt
  auch eine saubere Freistellung eingeklebt.
- **Ähnlichkeit:** Das Startbild hält das Gesicht genau, LTX-2.5 zeichnet es in jedem Bild neu. Das ganze freigestellte
  Video hält es vollständig.

## Für Agenten

Über MCP `greenscreen(source_path=…, background_prompt=… oder background_path=…, output="image", "video" oder
"ripple")`; REST `POST /api/greenscreen/preview` (JPEG, ohne Asset), `POST /api/generate/greenscreen` (Auftrag) und
`POST /api/generate/ripple` (`source_asset_id`, `anchors` mit `asset_id` und `time_s`, `duration_s`). English:
[../GREENSCREEN.md](../GREENSCREEN.md)
