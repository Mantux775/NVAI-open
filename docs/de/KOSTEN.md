# Was würde es bei anderen kosten?

*English: [../COSTS.md](../COSTS.md)*

Ein 15-Minuten-Film kostet mit NVAI-open auf deiner eigenen Grafikkarte rund 4 € Strom, auf einer gemieteten rund 15 €. Bei den
großen Online-Diensten kostet dieselbe Menge Video etwa 100 bis 800 $.

Ich wollte es selbst wissen und habe nachgerechnet. Die Preise stehen auf den Seiten der Anbieter, Stand 27. Dezember 2026. Die
Rechenzeiten sind gemessen.

<p align="center">
  <a href="https://www.youtube.com/watch?v=9743pyhYDO0"><img src="../images/costs-video.jpg" width="640" alt="YouTube: Was 15 Minuten KI-Film kosten, online und zu Hause"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=9743pyhYDO0"><b>Auf YouTube ansehen</b></a> (gut eine Minute, auf Englisch) oder weiterlesen.</sub></p>

## So habe ich gerechnet

- Der Film ist 15 Minuten lang. Das sind 900 Sekunden oder 180 Clips zu je 5 Sekunden.
- Den ersten Versuch behält man selten. Ich rechne mit drei Versuchen je Clip, insgesamt also 540 Clips. 540 × 5 Sekunden sind
  45 Minuten Rohmaterial, ein Drittel davon landet im Film.
- US-Preise bei monatlicher Zahlung, ohne Steuer. Ich zähle nur die Credits, die der Film braucht; ein Abo berechnet den Rest des
  letzten Monats trotzdem.

## Der Vergleich

| Wo | Du zahlst | Reicht für | 15-Minuten-Film |
|---|---|---|---|
| **NVAI-open, deine eigene RTX 5060 Ti**<br>LTX-2.5, 1080p | Strom | so viel du willst | **rund 4 €**<br>38 Stunden Rechenzeit |
| **NVAI-open, gemietete RTX 4080 SUPER**<br>LTX-2.5, 1080p | 0,64 € je Stunde | 23 Clips je Stunde | **rund 15 €**<br>24 Stunden Rechenzeit |
| Google Flow<br>Omni Flash 1.2, 720p | AI Ultra, 100 $ im Monat | rund 55 Minuten im Monat | 100 $<br>ein Monat |
| Runway<br>Gen-4.5 | Max, 95 $ im Monat | rund 13 Minuten im Monat | rund 325 $<br>3,4 Monate |
| Higgsfield<br>Kling 4.0, 1080p | Ultra, 375 $ im Monat | rund 37 Minuten im Monat | rund 450 $<br>1,2 Monate |
| Runway<br>Kling 4.0, 1080p | Max, 95 $ im Monat | rund 7 Minuten im Monat | rund 635 $<br>6,7 Monate |
| Higgsfield<br>Seedance 2.5, 720p | Ultra, 375 $ im Monat | rund 21 Minuten im Monat | rund 790 $<br>2,1 Monate |

„Reicht für“ meint das Rohmaterial; etwa ein Drittel davon landet in deinem Film. Startbilder, Stimmen und Musik kommen überall
dazu. Mit NVAI-open kosten sie nur Rechenzeit.

## Was ein misslungener Versuch kostet

Das ist der größte Unterschied, und man übersieht ihn leicht. Ein Clip von 5 Sekunden, der nichts geworden ist, kostet dich

- zu Hause weniger als einen Cent Strom,
- auf der gemieteten Karte rund 3 Cent,
- bei den Diensten oben 15 Cent bis 1,50 $, und zwar jedes Mal.

Hier kannst du also probieren, bis es passt.

**Schneller mit Entwürfen:** Wähle in den [Projekteinstellungen](STUDIO.md#projekteinstellungen) „Entwurf“. Dann sind die drei
Versuche schnelle Entwürfe, und nur der, den du behältst, wird fertig gerechnet. Das dauert auf einer RTX 5060 Ti rund 21 statt
38 Stunden.

**Entwürfe zu Hause, fertig auf einer gemieteten Karte:** Die 540 Entwürfe dauern auf einer RTX 5060 Ti rund 10,5 Stunden und
kosten rund 1 € Strom. Die 180 Clips, die du behältst, rechnet die gemietete RTX 4080 SUPER dann in höchstens 8 Stunden fertig,
für höchstens 5 €. Zusammen sind das rund 6 € statt 15 €. Dazu kommt die Zeit, in der der Server an ist, ohne zu rechnen, etwa
beim Einrichten und beim Laden der Modelle. Ich habe das aus den gemessenen Zeiten gerechnet und noch nicht mit einem ganzen Film
ausprobiert. Es geht mit LTX-2.5; Entwürfe von MiniMax H3 rechnet dein eigener PC fertig.

## Was die anderen besser machen

- Du brauchst dort keine Grafikkarte, und mehrere Clips rechnen gleichzeitig. Wenn es eilt, zählt das.
- Google ist günstig für das, was du bekommst. Das Video kommt in 720p, und Clips bis 10 Sekunden auf 1080p hochzurechnen kostet
  nichts.
- Die Modelle dort sind stark. Probier eine deiner Szenen in beidem aus, bevor du dich entscheidest.

## Was du hier bedenken solltest

- Hast du noch keine passende Grafikkarte, kostet auch die Geld, und eine kleinere rechnet länger.
  [Welche Karte welche Modelle schafft](KARTEN.md) · [Zeiten](EINSTELLUNGEN.md#video)
- Beim Strom habe ich 300 Watt für den ganzen Rechner und 35 Cent je Kilowattstunde angenommen, ein üblicher Preis in Deutschland.
- Ein gemieteter Server kostet auch dann, wenn gerade nichts rechnet. Lies bitte zuerst die
  [Fallen und Kosten](tutorials/remote-gpu.md).
- Lizenzen: LTX-2.5 darfst du unter 10 Millionen US-Dollar Jahresumsatz kostenlos nutzen, und du kennzeichnest den Film als mit
  KI gemacht. MiniMax H3 braucht in der EU, in Großbritannien, Südkorea und den USA eine eigene Lizenz.
  [Alle Modelle](MODELLE.md)
- Deine eigene Zeit steckt in keiner dieser Zahlen.

## Quellen

- Google: [Credits in Flow](https://support.google.com/flow/answer/16526234): Omni Flash 1.2 braucht 3 Credits je Sekunde in 720p,
  AI Ultra für 100 $ hat 10.000 Credits im Monat.
- Runway: [Abos und Credits je Modell](https://runway.com/pricing): Max hat 9.500 Credits im Monat, Gen-4.5 braucht 12 Credits je
  Sekunde und Kling 4.0 in 1080p 23,5.
- Higgsfield: [Abos](https://higgsfield.ai/pricing.md) mit 9.000 Credits im Monat für 375 $ und
  [Credits je Clip](https://higgsfield.ai/blog/how-much-does-ai-video-cost-2026) (Preise vom 30. Oktober 2026): 10 Sekunden
  brauchen 40 Credits mit Kling 4.0 in 1080p und 70 mit Seedance 2.5 in 720p.
- Nicht in der Tabelle: das eigene Abo von Kling. Eine offizielle Angabe, wie viele Credits ein Clip mit Kling 4.0 kostet, habe ich
  nicht gefunden.
- NVAI-open: LTX-2.5 in 1920 × 1088 in höchster Qualität (DFR), 5 Sekunden mit Startbild: 250 Sekunden auf einer RTX 5060 Ti mit
  16 GB, 157 Sekunden auf einer RTX 4080 SUPER mit 32 GB.

Preise ändern sich oft. Findest du eine falsche Zahl, sag es mir bitte in einem [Issue](https://github.com/Mantux775/NVAI-open/issues).
Kein Anbieter bezahlt mich dafür.
