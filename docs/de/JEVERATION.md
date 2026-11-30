# Jeveration: ein Bild in einem Durchlauf eines Sprachmodells

[English](../JEVERATION.md)

Bildmodelle entfernen sonst über 4 bis 50 Schritte Rauschen. [Jeveration](https://github.com/Carol-lyh/Jeveration)
(National University of Singapore, [Paper](https://huggingface.co/papers/2611.24738)) geht einen anderen Weg: Ein
eingefrorenes Qwen3.5-4B liest den Prompt und schreibt alle 128 Token des Bildes in einem einzigen Durchlauf, ein Decoder
macht daraus ein Bild mit 512 × 512 Pixeln. Im Paper waren es 78 ms je Bild auf einer H200. Derselbe Checkpoint macht
auch aus Kanten- und Tiefenkarten und grauen Fotos Bilder, gibt Fotos einen anderen Stil und schätzt Tiefe,
Oberflächennormalen und Segmente von Innenräumen. Code und Gewichte stehen unter Apache-2.0, wie Qwen3.5-4B.

Seit 1.2.0 ist Jeveration **in NVAI-open eingebaut**, als Entwurfsschritt (Windows, NVIDIA ab RTX 30 mit 16 GB). Die
Abschnitte nach „In NVAI-open“ sind der Test, der dahin führte, mit dem Code des Projekts auf einer RTX 5060 Ti (16 GB, 64 GB Arbeitsspeicher DDR4-3600,
Windows 11). Ohne NVAI-open macht die kleine App [Jeveration-Test](https://github.com/Mantux775/ComfyUI-and-side-Projects/tree/main/Jeveration-Test) dasselbe für sich.

## In NVAI-open

Generieren → Bild → Modell **Jeveration**, den Prompt schreiben, „8 Bilder erzeugen“. Den besten Entwurf anklicken und
**„⇧ Fertigstellen“**: Qwen-Image-2512 nimmt ihn als Startbild (Bild zu Bild, Änderungsgrad 0,55, gleicher Prompt) und
zeichnet ihn in 1024 × 1024; mit der Wuli-Turbo-LoRA in 4 Schritten. Schrift kommt erst in diesem Schritt.

![Zwei Jeveration-Entwürfe mit Buchstabensalat und die fertigen Bilder von Qwen-Image-2512 mit „WELCOME“ und „SUPPLIES“](../images/jeveration-draft-to-final.jpg)

| RTX 5060 Ti, 16 GB | Zeit |
|---|---|
| 8 Entwürfe, Modell geladen | 2,2 bis 2,6 s (135 bis 170 ms je Bild) |
| 8 Entwürfe, erster Auftrag nach dem Start | 30 bis 47 s (Laden), direkt nach der Installation bis 70 s |
| Fertigstellen nach Entwürfen | rund 22 s; 8 s, wenn Qwen noch geladen ist; 43 bis 59 s, wenn ComfyUI erst startet |
| Wieder Entwürfe nach dem Fertigstellen | 4 bis 6 s für 4 bis 8 Entwürfe |

- **Anordnung und Licht bleiben, Schrift kommt:** Bei Änderungsgrad 0,55 blieb der Blickwinkel in 4 von 6 fertigen
  Bildern, und „SUPPLIES“ stand in 5 von 6 richtig (einmal kam ein zweites, falsch geschriebenes Wort dazu). Bei 0,70
  fehlte ein Deckel, ab 0,85 kippt der Blickwinkel.
- **Antwortzeit und Grafikspeicher:** Ein Entwurf braucht rund 0,15 s, acht samt Speichern rund 2,5 s (im Paper 78 ms
  je Bild auf einer H200). Jeveration belegt mit Qwens Worttabelle auf der Karte rund 10 GB, mit der Tabelle im
  Arbeitsspeicher rund 9 GB, sodass Platz für Desktop und Browser bleibt; wie, steht unter
  [bfloat16 statt float32](#leichter-und-schneller-bfloat16-statt-float32). Ein anderes Modell auf der Karte wartet
  solange im Arbeitsspeicher (zurück in rund 2,5 s), und reicht der Speicher trotzdem nicht, beendet NVAI-open ein
  untätiges ComfyUI.
- **Download:** 17,9 GB (Jeveration, Qwen3.5-4B, TA-TiTok und der CLIP-Textturm), alles Apache-2.0 oder MIT.
  „⇧ Fertigstellen“ braucht Qwen-Image-2512, am besten mit der Wuli-Turbo-LoRA (unter „Modelle“).
- **Nur Text zu Bild:** kein Startbild, keine Referenzbilder, keine Maske und keine LoRAs, nur 512 × 512.
- **REST und MCP:** `generate_image` mit `model_id="jeveration"` und `batch_size=8`. Fertigstellen: `generate_image` mit
  `model_id="qwen-image-2512-nvfp4"`, `image_asset_id=<Entwurf>`, `denoise=0.55`, gleichem Prompt, 1024 × 1024 und der
  Wuli-Turbo-LoRA mit `steps=4`, `cfg=1`.

### Leichter und schneller: bfloat16 statt float32

Jeveration rechnet unter `autocast(bfloat16)`, die Projekt-Pipeline hält aber mehrere Teile in float32 auf der Karte:
Sie brauchen doppelt so viel Speicher, und jedes Bild wandelt sie erneut um. NVAI-open legt sie gleich in bfloat16 ab
(1.2.0) und rechnet die LoRA-Adapter ins Rückgrat ein (1.2.1):

| Teil | Projekt-Pipeline | NVAI-open | Gemessen auf der RTX 5060 Ti |
|---|---|---|---|
| Bildkopf (453 Mio. Parameter) und TA-TiTok-Decoder (302 Mio.) | Gewichte in float32, gerechnet ohnehin in bfloat16 | Linear-Schichten beim Laden in bfloat16 (1.2.0) | 8 von 8 Seeds Pixel für Pixel gleich; höchstens 12,1 statt 13,9 GB; Platz machen für ein anderes Modell 2,1 statt 4,8 s |
| Qwens Worttabelle (1,18 GB) | auf der Karte | im Arbeitsspeicher, eine Kopie auf der Karte, wenn 0,6 GB frei bleiben (1.2.0) | Pixel für Pixel gleich; aus dem Arbeitsspeicher rund 20 ms mehr je Entwurf |
| LoRA-Adapter mit Rang 256 an allen 200 Linear-Schichten des Qwen-Rückgrats (1,82 GB) | getrennt in float32 gehalten und bei jedem Bild mitgerechnet | beim Laden einmal in die Gewichte eingerechnet, W′ = W + B·A in bfloat16 (1.2.1) | 197 → 146 ms je Entwurf, 12,05 → 9,84 GB |
| Rest des Decoders (Faltungen, Attention, Einbettungen) und CLIP-Textturm | float32 | bfloat16, die Normierungsschichten bleiben float32 (1.2.1) | das Entschlüsseln allein 50 bis 56 dB PSNR gegenüber float32 |

Zusammen sind das die „rund 2 GB weniger Grafikspeicher und 0,15 statt 0,2 s je Entwurf“ aus 1.2.1. Seitdem sind die
Entwürfe nicht mehr Bit für Bit die der Projekt-Pipeline: Die Wahrscheinlichkeiten der Bild-Token weichen leicht ab
(KL-Divergenz 0,0024 bis 0,0067), das wahrscheinlichste Token stimmt in 87 bis 94 % überein, und derselbe Seed ergibt
denselben Bildaufbau. Am installierten Setup dauerten acht Entwürfe 2,5 s (je 140 bis 148 ms), der Worker belegte mit
der Worttabelle auf der Karte 10,1 GB.

![Vier Entwürfe mit gleichen Seeds und Prompts: oben wie in 1.2.0, unten mit eingerechneten Adaptern (1.2.1)](../images/jeveration-lighter.jpg)

## Text zu Bild

Vier Prompts, von jedem Weg das erste Bild, nichts ausgesucht:

![Vier Prompts (Hafen, Schmied, Trank-Icon, Kiste), je aus Jeveration in 512 × 512, Krea 2 Turbo in 512 × 512 und 1024 × 1024 und Qwen-Image-2512 mit der Wuli-Turbo-LoRA in 1024 × 1024](../images/jeveration-compare.jpg)

| | Jeveration | Krea 2 Turbo | Krea 2 Turbo | Qwen-Image-2512 + Wuli Turbo |
|---|---|---|---|---|
| Größe | 512 × 512 | 512 × 512 | 1024 × 1024 | 1024 × 1024 |
| Schritte | 1 Durchlauf | 8 | 8 | 4 |
| Je Bild, im Stapel zu 4 | **0,12 s** | 3,8 s | 15,6 s | 5,9 s |

Ein einzelnes Jeveration-Bild brauchte 0,2 s. Seine Zeiten reichen vom Prompt bis zu den fertigen Pixeln, ohne die Datei
zu speichern; die von NVAI-open enthalten den Auftrag und das Speichern der PNG-Dateien.

- **Anordnung und Licht gelingen.** Der Hafen bei Sonnenaufgang mit dem roten Boot vorn und einer Reihe einzelner
  Segelboote dahinter kam mit allen vier Seeds (zweimal bekam das Boot eine Kajüte), und der Schmied stand viermal von
  vier von Kopf bis Stiefel im Bild.
- **Keine Schrift.** Statt „SUPPLIES“ bekam die Kiste mit jedem Seed Buchstabensalat. Krea 2 Turbo schrieb das Wort
  in allen acht Bildern richtig, schon in 512 × 512, und Qwen in allen vier.
- **Weniger Details.** Die Seilgriffe durch Bohrungen fehlten (Krea 2 Turbo und Qwen hatten sie jedes Mal), der Schmied
  hatte meist keinen Hammer, und in 512 × 512 bleiben Gesichter und Hände grob.

Jeveration skizziert Anordnung und Licht also rund 30-mal schneller als Krea 2 Turbo in derselben Größe, für Schrift,
genaue Bauweise und Endassets ist es aber kein Ersatz. Von den hier getesteten Wegen kam Qwen-Image-2512 mit der
Wuli-Turbo-LoRA am schnellsten zu einem vollen Bild in 1024 × 1024.

## Bild zu Bild, Tiefe und Segmente

![Kantenbild und der Welpe daraus, Tiefenkarte und Pfannkuchen, ein graues Foto eingefärbt, ein Foto im Ghibli-Stil](../images/jeveration-image-to-image.jpg)

Kanten- und Tiefenkarten hält es genau ein, und ein graues Foto wirkte eingefärbt natürlich; Aquarell, Ghibli und Anime
geben einem Foto einen anderen Stil. Jedes brauchte 0,27 bis 0,31 s. Tiefe, Oberflächennormalen und Segmente eines Raums
kommen zusammen in 1,0 s, aber Tiefe und Normalen sind verwaschen, und das Modell kennt nur Innenräume. Die Ausgangsbilder
sind die Beispiele aus dem Jeveration-Repository.

## 16 GB: nur einen Decoder laden

Das Python-Beispiel und die Gradio-App des Projekts laden Sprachmodell und beide Decoder zugleich: 15,1 GB. Auf einer
16-GB-Karte unter Windows lagert der Treiber dann einen Teil in den geteilten Arbeitsspeicher aus. Die Karte zeigte
100 % Last bei nur 38 W (rund 180 W, wenn sie wirklich rechnet), und ein Bild brauchte 3,6 s statt 0,2 s. Deshalb nur
den Decoder laden, den eine Aufgabe braucht: `decoder` für Text zu Bild, `source_decoder` für Bild zu Bild, keinen für
Tiefe, Normalen und Segmente. Mit einem Decoder sind 13,9 GB belegt, höchstens 14,2 GB. Die Kommandozeilen-Skripte des
Projekts laden ohnehin nur einen.

## Einrichtung unter Windows

In Git Bash mit [uv](https://docs.astral.sh/uv/). Unter Windows bringt `pip install -r requirements.txt` torch ohne CUDA
und kein Triton, deshalb Schritt für Schritt:

```bash
git clone https://github.com/Carol-lyh/Jeveration
cd Jeveration
uv venv --python 3.12 .venv
PY=.venv/Scripts/python.exe
# torch und torchvision zusammen aus dem Index für CUDA 12.8 (läuft auch auf einer RTX 50), danach festhalten
uv pip install --python $PY torch==2.7.1 torchvision==0.22.1 --index-url https://download.pytorch.org/whl/cu128
printf 'torch==2.7.1\ntorchvision==0.22.1\n' > constraints.txt
grep -vE '^(torch|flash-linear-attention)==' requirements.txt > req_rest.txt
uv pip install --python $PY -r req_rest.txt --constraint constraints.txt
# flash-linear-attention braucht Triton, unter Windows triton-windows
uv pip install --python $PY "triton-windows>=3.3,<3.4" --constraint constraints.txt
uv pip install --python $PY flash-linear-attention==0.5.2 --constraint constraints.txt
.venv/Scripts/hf download linlinlinlinsdada/Jeveration --local-dir weights
```

Ohne die Festlegung zog open_clip ein neueres torchvision nach, und das ersetzte torch durch die Fassung ohne CUDA. Beim
ersten Start lädt die Pipeline Qwen3.5-4B, TA-TiTok und den CLIP-Textteil von Hugging Face; mit den 6,5 GB Gewichten
kommen rund 19 GB zusammen. transformers warnt dann, dass causal-conv1d fehlt: Nur eine kleine Faltung rechnet in reinem
PyTorch, und die Zeiten oben enthalten das schon.

```python
from PIL import Image
from jeveration import JeverationPipeline

pipe = JeverationPipeline("weights/jeveration.pt", decoder="weights/decoder512.pt")   # nur ein Decoder
images = pipe.text_to_image(["A stone cottage with a thatched roof and a flower garden in the countryside."],
                            pipe.generator(0))
Image.fromarray(images[0]).save("cottage.png")
```

Das Laden dauert rund 17 s, das erste Bild rund 18 s mehr, weil Triton seine Kernel übersetzt.

<details><summary>Alle Messungen</summary>

| RTX 5060 Ti, 16 GB | Zeit |
|---|---|
| Laden (Sprachmodell und ein Decoder) | 16,6 s |
| Erstes Bild (Triton übersetzt) | 18,1 s |
| Text zu Bild, warm, Median aus 5 | 205 ms (Sprachmodell 157 ms, Decoder 47 ms) |
| Stapel zu 4 | 460 ms |
| Bild zu Bild (Kanten, Tiefe, Einfärben, Stile) | 267 bis 307 ms |
| Tiefenkarte aus einem Foto (Depth Anything V2 Small) | 0,57 s |
| Tiefe, Normalen und Segmente eines Raums | 1,04 s |
| Decoder wechseln | 1,8 s |
| Beide Decoder geladen (15,1 GB): Text zu Bild, Bild zu Bild, Tiefe | 3,6 s, 7,6 s, 37,7 s |

Derselbe Seed gab zweimal hintereinander dasselbe Bild. Ein Kernel von flash-linear-attention behält auf dieser Karte
sein Autotuning, deshalb kann ein Seed in einem anderen Prozess leicht anders ausfallen.

Jeveration lief unter Windows 11 mit torch 2.7.1 (CUDA 12.8), flash-linear-attention 0.5.2 und triton-windows 3.3.1, warm
nach zwei Bildern. Krea 2 Turbo und Qwen-Image-2512 liefen in NVAI-open 1.1.0 mit ihren Vorgaben (die Wuli-Turbo-LoRA
mit 4 Schritten und CFG 1), Seed 42, jedes Modell vorher mit einem Bild aufgewärmt.

</details>
