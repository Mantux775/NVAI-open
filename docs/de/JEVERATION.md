# Jeveration: ein Bild in einem Durchlauf eines Sprachmodells (experimentell)

[English](../JEVERATION.md)

Bildmodelle entfernen sonst über 4 bis 50 Schritte Rauschen. [Jeveration](https://github.com/Carol-lyh/Jeveration)
(National University of Singapore, [Paper](https://huggingface.co/papers/2611.24738)) geht einen anderen Weg: Ein
eingefrorenes Qwen3.5-4B liest den Prompt und schreibt alle 128 Token des Bildes in einem einzigen Durchlauf, ein Decoder
macht daraus ein Bild mit 512 × 512 Pixeln. Im Paper waren es 78 ms je Bild auf einer H200. Derselbe Checkpoint macht
auch aus Kanten- und Tiefenkarten und grauen Fotos Bilder, gibt Fotos einen anderen Stil und schätzt Tiefe,
Oberflächennormalen und Segmente von Innenräumen. Code und Gewichte stehen unter Apache-2.0, wie Qwen3.5-4B.

Jeveration ist **nicht Teil von NVAI-open**. Ich habe es in einer eigenen Python-Umgebung auf einer RTX 5060 Ti (16 GB,
Windows 11) getestet, um zu sehen, ob es als Sofort-Entwurf taugt.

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
