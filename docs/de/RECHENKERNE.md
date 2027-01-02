[English](../KERNELS.md) · **Deutsch**

# Rechenkerne für LTX-2.5: technische Anleitung

Wie die Kerne arbeiten, mit denen LTX-2.5 in einem Drittel der Zeit dekodiert, wie du sie in einem ComfyUI ohne NVAI-open benutzt, und worauf du achten
musst, wenn du selbst welche schreibst. Ein Rechenkern ist ein kleines Programm, das direkt auf der Grafikkarte läuft, tausendfach nebeneinander. Erst mit
Bildern: [dasselbe in 12 einfachen Folien](https://mantux775.github.io/NVAI-open/decoder/de/).

**Der Code** (MIT-Lizenz):

- [nvai_ltx_decode.py](../../server/nvai/comfy_nodes/nvai_ltx_decode.py): der Decoder von LTX-2.5, um ihn geht es hier
- [nvai_ltx_fast.py](../../server/nvai/comfy_nodes/nvai_ltx_fast.py): die Rechenschritte von LTX-2.5
- [nvai_image_fast.py](../../server/nvai/comfy_nodes/nvai_image_fast.py): die Rechenschritte von Krea 2, Qwen-Image und FLUX 3

**Testrechner:** Core i7-14700K, 64 GB DDR4-3200 (3600 bei den Zeiten ohne NVAI-open), GeForce RTX 5060 Ti 16 GB (PCIe 5.0 x8), GeForce RTX 4060 8 GB (PCIe 4.0 x4), Windows 11,
Treiber 621.47, ComfyUI 0.50.0, PyTorch 2.14.1 mit CUDA 13.0, Triton 3.8.0.

Auf dieser Seite: [In einem ComfyUI ohne NVAI-open](#in-einem-comfyui-ohne-nvai-open) · [Was der Decoder tut](#was-der-decoder-tut) ·
[Die vier Kerne](#die-vier-kerne) · [Ergebnis](#ergebnis) · [Wie sie sich selbst prüfen](#wie-sie-sich-selbst-prüfen) · [Auf einer Radeon](#auf-einer-radeon) ·
[Wenn du selbst Kerne schreibst](#wenn-du-selbst-kerne-schreibst)

## In einem ComfyUI ohne NVAI-open

Es sind normale ComfyUI-Knoten, sonst brauchen sie nichts aus diesem Repository. Ich habe diese Schritte in einem leeren ComfyUI nachgemacht, bevor ich sie
aufgeschrieben habe.

**Das brauchst du:**

| | |
|---|---|
| Grafikkarte | NVIDIA ab RTX 30. Getestet habe ich eine RTX 5060 Ti und eine RTX 4060, dazu gibt es [eine Rückmeldung von einer RTX 3050](#eine-rückmeldung-von-einer-rtx-3050). Radeons stehen [weiter unten](#auf-einer-radeon) |
| ComfyUI | 0.50 mit PyTorch 2.14 und CUDA 13.0. Beide Versionen schreibt ComfyUI beim Start in sein Protokoll |
| System | getestet unter Windows 11, nicht unter Linux |
| Arbeitsspeicher | 64 GB in meinem Rechner, mit weniger habe ich nicht getestet |

### Schritt 1: Triton

Triton übersetzt die Kerne für deine Karte (53 MB, MIT-Lizenz).

| Dein ComfyUI | Befehl |
|---|---|
| Portabel, im Ordner `ComfyUI_windows_portable` | `.\python_embeded\python.exe -m pip install triton-windows==3.8.0.post29` |
| Desktop-App, Reiter **Terminal** deiner Installation | `pip install triton-windows==3.8.0.post29` |
| Eigenes venv, eingeschaltet | `pip install triton-windows==3.8.0.post29` |
| Linux | nichts, Triton kommt mit PyTorch |

**Nur bei der portablen Fassung:** Ihrem Python fehlen zwei Ordner, die Triton braucht. Lade [python_3.13.2_include_libs.zip](https://github.com/woct0rdho/triton-windows/releases/download/v3.0.0-windows.post1/python_3.13.2_include_libs.zip) (0,6 MB) von der Seite von
triton-windows und entpacke `include` und `libs` nach `python_embeded`. Das passt zu Python 3.13, das die portable Fassung mitbringt. Für ein anderes Python
nimm [die Datei mit seiner Nummer](https://github.com/woct0rdho/triton-windows/releases/tag/v3.0.0-windows.post1).

Die Triton-Version muss zu PyTorch passen: 3.8 gehört zu PyTorch 2.14, 3.7 zu 2.12 und 2.13, 3.9 zu 2.15. Getestet habe ich 3.8 mit 2.14.1.

### Schritt 2: der Code

Diese Dateien kommen nach `ComfyUI/custom_nodes`, direkt, ohne eigenen Ordner:

| Datei | Wofür | Braucht |
|---|---|---|
| [nvai_ltx_decode.py](../../server/nvai/comfy_nodes/nvai_ltx_decode.py) | LTX-2.5, Dekodieren | nichts weiter |
| [nvai_ltx_fast.py](../../server/nvai/comfy_nodes/nvai_ltx_fast.py) | LTX-2.5, die Rechenschritte | nichts weiter |
| [nvai_image_fast.py](../../server/nvai/comfy_nodes/nvai_image_fast.py) | Krea 2, Qwen-Image, FLUX 3 | `nvai_ltx_fast.py` im selben Ordner |

Öffne eine Datei und klick auf **Download raw file** (der Pfeil oben rechts). Oder du überlässt es der Kommandozeile, im Ordner `ComfyUI\custom_nodes`:

```
curl.exe -L -O https://raw.githubusercontent.com/Mantux775/NVAI-open/main/server/nvai/comfy_nodes/nvai_ltx_decode.py
curl.exe -L -O https://raw.githubusercontent.com/Mantux775/NVAI-open/main/server/nvai/comfy_nodes/nvai_ltx_fast.py
curl.exe -L -O https://raw.githubusercontent.com/Mantux775/NVAI-open/main/server/nvai/comfy_nodes/nvai_image_fast.py
```

### Schritt 3: die Modelle

Läuft LTX-2.5 schon in deinem ComfyUI, hast du alles. Sonst kommen diese Dateien nach `ComfyUI/models`:

| Ordner | Datei | Größe |
|---|---|---|
| `diffusion_models` | RTX 50: [ltx-2.5-22b-distilled-transformer-nvfp4](https://huggingface.co/Lightricks/LTX-2.5/resolve/main/diffusion_models/ltx-2.5-22b-distilled-transformer-nvfp4.safetensors) | 18,7 GB |
| | RTX 30 und 40: [ltx-2.5-22b-distilled-transformer-comfy-int8-convrot](https://huggingface.co/Lightricks/LTX-2.5/resolve/main/diffusion_models/ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors) | 21,5 GB |
| | oder kleiner: [ltx-2.5-22b-distilled-transformer-w4a8](https://huggingface.co/neuregex/LTX-2.5-w4a8-comfy/resolve/main/diffusion_models/ltx-2.5-22b-distilled-transformer-w4a8.safetensors) | 12,5 GB |
| `text_encoders` | [gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot](https://huggingface.co/Lightricks/LTX-2.5/resolve/main/text_encoders/gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors) | 15,4 GB |
| `vae` | [ltx-2.5-video-vae-bf16](https://huggingface.co/Lightricks/LTX-2.5/resolve/main/vae/ltx-2.5-video-vae-bf16.safetensors), für diese Datei sind die Kerne des Decoders gemacht | 1,5 GB |
| `vae` | [ltx-2.5-audio-vae-bf16](https://huggingface.co/Lightricks/LTX-2.5/resolve/main/vae/ltx-2.5-audio-vae-bf16.safetensors) | 0,4 GB |
| `latent_upscale_models` | [ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0](https://huggingface.co/Lightricks/LTX-2.5/resolve/main/latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors), für den zweiten Durchgang | 1,0 GB |

LTX-2.5 ist unter 10 Millionen Dollar Umsatz im Jahr kostenlos. Die meisten Dateien liegen hinter einer Anmeldung: Leg dir ein Konto bei Hugging Face an und
stimme zuerst auf [der Seite von LTX-2.5](https://huggingface.co/Lightricks/LTX-2.5) der Lizenz zu.

<details>
<summary><b>Dateien für Bilder: Krea 2, Qwen-Image-2512 und FLUX 3</b></summary>

`NVAIImageFast` bringt am meisten mit NVFP4-Dateien auf einer RTX 50. INT8-Dateien von Krea 2 und Qwen-Image gehen auch ab RTX 30. Bei FP8-Dateien ist wenig zu
holen: Qwen-Image-Edit 2511 brauchte auf der RTX 5060 Ti 1,80 statt 1,92 s je Schritt. ComfyUIs Vorlage für Krea 2 lädt eine FP8-Datei, wähl dort also eine andere.

| Modell | `diffusion_models` | `text_encoders` | `vae` |
|---|---|---|---|
| Krea 2 Turbo | [krea2_turbo_nvfp4](https://huggingface.co/Comfy-Org/Krea-2/resolve/main/diffusion_models/krea2_turbo_nvfp4.safetensors) (7,7 GB) oder [krea2_turbo_int8_convrot](https://huggingface.co/Comfy-Org/Krea-2/resolve/main/diffusion_models/krea2_turbo_int8_convrot.safetensors) (13,5 GB) | [qwen3vl_4b_int8_convrot](https://huggingface.co/Comfy-Org/Krea-2/resolve/main/text_encoders/qwen3vl_4b_int8_convrot.safetensors) (4,9 GB) | [qwen_image_vae](https://huggingface.co/Comfy-Org/Krea-2/resolve/main/vae/qwen_image_vae.safetensors) (0,3 GB) |
| Qwen-Image-2512 | [qwen-image-2512-nvfp4-v2](https://huggingface.co/Hippotes/Qwen-Image-2512-quants/resolve/main/qwen-image-2512-nvfp4-v2.safetensors) (14,9 GB) oder [qwen-image-2512-int8-tensorwise](https://huggingface.co/LAXMAYDAY/Qwen-Image-2512-int8-tensorwise/resolve/main/qwen-image-2512-int8-tensorwise.safetensors) (20,6 GB) | [qwen_2.5_vl_7b_fp8_scaled](https://huggingface.co/Comfy-Org/Qwen-Image_ComfyUI/resolve/main/split_files/text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors) (9,4 GB) | [qwen_image_vae](https://huggingface.co/Comfy-Org/Qwen-Image_ComfyUI/resolve/main/split_files/vae/qwen_image_vae.safetensors) (0,3 GB) |
| FLUX 3 Image Klein | `flux3-image-klein-nvfp4` (5,3 GB) von [seiner Seite](https://huggingface.co/black-forest-labs/flux-3-image-klein-comfy), mit Anmeldung | `qwen3vl_4b_int8_convrot` (4,9 GB), gleiche Seite | `flux2-vae` (0,3 GB), gleiche Seite |

Krea 2 ist unter 1 Million Dollar Umsatz im Jahr kostenlos, FLUX 3 Klein unter 5 Millionen, Qwen-Image steht unter Apache-2.0.

</details>

### Schritt 4: ausprobieren

1. ComfyUI neu starten.
2. Den Beispiel-Ablauf [ltx25_kernels.json](../workflows/ltx25_kernels.json) genauso herunterladen und die Datei ins Fenster von ComfyUI ziehen. Er macht
   5 Sekunden mit Ton in 1280 × 704, die Kerne sind die zwei grünen Knoten.
3. Auf einer RTX 30 oder 40 unter „Load Diffusion Model“ deine Datei wählen. Dann auf **Run** klicken.

[![Der Beispiel-Ablauf in ComfyUI, die zwei Knoten mit den Kernen sind grün](../images/kernels-workflow.jpg)](../images/kernels-workflow.jpg)

Ob die Kerne rechnen, steht im Protokoll von ComfyUI:

| Im Protokoll | Heißt |
|---|---|
| `NVAILTXFast: Probe fp4 … 42.1 dB` | die Rechenschritte haben den Vergleich mit ComfyUI bestanden |
| `NVAILTXDecode: Probe 65.3 dB` | der Decoder hat ihn bestanden |
| `NVAILTXDecode: 121 Bilder 1280x704, schneller Weg` | diesen Clip rechnen die Kerne des Decoders |
| `NVAILTXFast: 3520 Punkte, ComfyUI rechnet wie bisher` | normal: Der erste Durchgang eines kleinen Clips bleibt bei ComfyUI, weil er dort genauso schnell ist |

Der allererste Clip dauert etwa 15 Sekunden länger, weil Triton die Kerne übersetzt. Danach liegen sie bereit.

### Schritt 5: in deinen eigenen Ablauf setzen

| Knoten | Wohin | Wofür |
|---|---|---|
| `NVAILTXDecode` | statt „VAE Decode“ oder „VAE Decode (Tiled)“, mit `ltx-2.5-video-vae-bf16.safetensors`; seine Werte lassen, wie sie sind (768, 128, 0) | LTX-2.5 |
| `NVAILTXFast` | hinter die LoRAs, als letzter vor dem Guider | LTX-2.5 |
| `NVAIImageFast` | hinter die LoRAs, als letzter vor dem Sampler oder Guider | Krea 2, Qwen-Image, FLUX 3 |

Du findest sie mit einem Doppelklick auf eine leere Stelle, dann den Namen tippen. Die Liste zeigt längere Namen, zum Beispiel „LTX blocks with fewer trips to
memory“.

In ComfyUIs eigener Vorlage „Text to Video (LTX-2.5)“ steckt alles in einem Knoten: Öffne ihn mit einem Doppelklick, führe „Load Diffusion Model“ durch
`NVAILTXFast` zu **beiden** Guidern und setz `NVAILTXDecode` an die Stelle von „VAE Decode (Tiled)“.

Zwei Knoten, die ComfyUI 0.50 schon mitbringt, helfen zusätzlich. Beide gehören zwischen den Modell-Lader und die LoRAs, im Beispiel sind sie schon drin:

| Knoten | Einstellung | Was er tut |
|---|---|---|
| `ModelAttentionBackend` | „comfy kitchen attention“ | Aufmerksamkeit in INT8 |
| `BlockSparseAttention` | „spark-attn“, 20 % | lässt Aufmerksamkeit weg, die kaum zählt, ab 12.288 Punkten |

So gemessen, ohne den Rest von NVAI-open (RTX 5060 Ti, DDR4-3600, NVFP4-Dateien, Modell schon geladen):

| | ohne | mit den Kernen | dazu beide Aufmerksamkeits-Knoten |
|---|---|---|---|
| LTX-2.5, 1280 × 704, 5 s mit Ton, zwei Durchgänge | 65,9 s | 50,3 s | **36,6 s** |
| Krea 2 Turbo, 1024 × 1024, 8 Schritte | 15,2 s | **9,6 s** | nicht gemessen |

#### Eine Rückmeldung von einer RTX 3050

Aus einer Zuschrift, nicht von mir gemessen: eine RTX 3050 mit 8 GB und 64 GB RAM, LTX-2.3 mit den VAEs und dem Upscaler von LTX-2.5, ein Clip
von 28 Sekunden in 1280 × 720 mit 24 Bildern pro Sekunde.

| | Zeit |
|---|---|
| Erster Durchgang, 8 Schritte | 5 min |
| Zweiter Durchgang, hoch auf 1280 × 720 | 4:30 min |
| Dekodieren | 2:10 min |
| Alle drei | rund 12 min |
| Derselbe Ablauf vorher, ohne die Kerne | 30 min, das meiste im zweiten Durchgang |

Es ist die erste Rückmeldung von einer RTX 30 und die erste mit LTX-2.3. Selbst getestet habe ich nur LTX-2.5.

### Wenn es nicht geht

Passt etwas nicht, rechnet ComfyUI wie gewohnt, deinen Clip bekommst du also immer. Den Grund nennt das Protokoll:

| Im Protokoll | Grund | Was hilft |
|---|---|---|
| `Triton fehlt` | kein Triton in diesem Python | Schritt 1, mit dem Python deines ComfyUI |
| `CalledProcessError … tcc.exe` | die Ordner `include` und `libs` fehlen | Schritt 1, der Teil für die portable Fassung |
| `nur auf NVIDIA ab RTX 30` | die Karte ist zu alt oder nicht von NVIDIA | |
| `kein LTX-2.x mit Ton` | `NVAILTXFast` bekam ein anderes Modell | hinter den Lader von LTX-2.5 setzen |
| `Speicher reichte für den schnellen Weg nicht` | zu wenig freier Grafikspeicher. Er versucht es noch einmal in kleineren Stücken, dann übernimmt ComfyUI | andere Programme schließen, die die Karte benutzen |
| gar nichts mit `NVAI` | die Dateien liegen nicht in `custom_nodes`, oder die Knoten fehlen im Ablauf | Schritte 2 und 5 |

**Langsamer als in der Tabelle?** Viele Intel-Prozessoren der 12. bis 14. Generation haben große und kleine Kerne, und Windows legt ComfyUI manchmal auf die
kleinen. Mit meinem i7-14700K braucht das Beispiel dann 45 statt etwa 37 s. Öffne den Task-Manager, Reiter **Details**, Rechtsklick auf `python.exe`,
**Zugehörigkeit festlegen**, und lass nur die großen Kerne angehakt: CPU 0 bis 15 bei 8 großen Kernen, CPU 0 bis 11 bei 6. Das gilt, bis du ComfyUI schließt.

**Mit und ohne:** `NVAILTXFast` oder `NVAIImageFast` auswählen und mit Strg+B überspringen, in `NVAILTXDecode` den Schalter `own_kernels` ausmachen. Oder ComfyUI mit der
Umgebungsvariable `NVAI_LTX_FAST=0` (Decoder), `NVAI_LTX_BLOCKS=0` (Rechenschritte von LTX-2.5) oder `NVAI_IMAGE_FAST=0` (Bilder) starten. Zum Entfernen die drei
Dateien löschen. In NVAI-open ist es ein Haken in der Feineinstellung: „Eigene Rechenkerne (Triton)“.

## Was der Decoder tut

Dekodieren macht aus den zusammengefassten Zahlen des Modells die Bildpunkte. Bei 5 Sekunden in 1080p dauerte das 70 von 188 Sekunden, so lange wie der
ganze zweite Durchgang.

Der Decoder von LTX-2.5 ist selbst ein kleines Diffusionsmodell. Die Stufen 1 bis 4 vergrößern das zusammengefasste Video Schritt für Schritt, Stufe 5 malt
das Bild. Sie hat 8 Blöcke und 16 Millionen Punkte (ein Punkt sind 4 × 4 Bildpunkte), und jeder Punkt sieht sich seine 11 × 11 × 11 Nachbarn in Raum und Zeit
an, das sind 1.331. Stufe 5 brauchte 95 % der Zeit, deshalb habe ich nur sie neu geschrieben.

Ein Block tut fünf Dinge:

1. die Karte aus Stufe 4 zu x addieren
2. x normieren, Query, Key und Value berechnen, Query und Key nach ihrer Lage drehen
3. Aufmerksamkeit über die 1.331 Nachbarn
4. eine Matrix, das Ergebnis zu x addieren
5. normieren, ein MLP mit Tor, das innen viermal so breit ist, das Ergebnis zu x addieren

ComfyUI rechnet das in vielen einzelnen Schritten. Jeder liest seinen Eingang aus dem Grafikspeicher und schreibt sein Ergebnis dorthin zurück.

## Die vier Kerne

Sie sind in [Triton](https://github.com/triton-lang/triton) geschrieben, rund 140 Zeilen Python, und rechnen dasselbe wie der Block von ComfyUI:

| Kern | Was er in einem Durchgang tut |
|---|---|
| `fast_add` | Matrix, Bias, zu x addieren |
| `fast_head` | normieren, strecken, verschieben, Matrix, je Kopf normieren, drehen |
| `fast_attention` | die Aufmerksamkeit von 64 Punkten auf einmal |
| `fast_mlp` | normieren, beide Tor-Matrizen, SiLU, Matrix zurück, zu x addieren |

`fast_add` ist der einfachste und zeigt das Prinzip schon:

```python
@triton.jit
def fast_add(a_ptr, w_ptr, b_ptr, x_ptr, N, D: tl.constexpr, A: tl.constexpr, KS: tl.constexpr, M: tl.constexpr):
    """x += a @ W + b, jede Gruppe rechnet M Punkte und A Ausgänge"""
    r = tl.program_id(0).to(tl.int64) * M + tl.arange(0, M)      # die Punkte dieser Gruppe
    inside = (r < N)[:, None]
    j = tl.program_id(1) * A + tl.arange(0, A)                   # ihre Ausgänge
    e = tl.arange(0, KS)
    y = tl.zeros((M, A), dtype=tl.float32)                       # die Summe, in FP32
    for ks in range(0, D, KS):                                   # je KS Eingänge auf einmal
        a = tl.load(a_ptr + r[:, None] * D + ks + e[None, :], mask=inside, other=0.0).to(tl.float32).to(tl.float16)
        w = tl.load(w_ptr + (ks + e[:, None]) * D + j[None, :])
        y += tl.dot(a, w, out_dtype=tl.float16).to(tl.float32)   # 64 Produkte in FP16, dann in die FP32-Summe
    p = x_ptr + r[:, None] * D + j[None, :]
    x = tl.load(p, mask=inside, other=0.0).to(tl.float32) + y + tl.load(b_ptr + j)[None, :]
    tl.store(p, x.to(x_ptr.dtype.element_ty), mask=inside)       # x wird einmal gelesen und einmal geschrieben

fast_add[(N // 64 + 1, D // 256)](a, weight, bias, x, N, D=256, A=256, KS=64, M=64, num_warps=8)
```

ComfyUI schreibt das Ergebnis der Matrix in den Grafikspeicher und liest es wieder, um es zu x zu addieren. Hier verlässt es den Chip nicht. Hinter der
gesparten Zeit stecken vier Ideen:

**1. Gemeinsam holen.** 64 Punkte in einem Würfel von 4 × 4 × 4 haben fast dieselben Nachbarn. Einzeln würden sie 64 × 1.331 = 85.184 davon lesen, zusammen
lesen sie einen Kasten von 14 × 14 × 14 = 2.744. Das ist 31-mal weniger. Eine Maske sorgt dafür, dass jeder Punkt trotzdem nur seine eigenen 1.331 benutzt,
deshalb bleibt das Ergebnis gleich.

**2. Auf dem Chip behalten.** Im MLP ist jeder Punkt 1.024 Werte breit. Für den ganzen Clip sind das 32 GB je Block, nur zum Schreiben und Wiederlesen. In
`fast_mlp` rechnet eine Gruppe von 128 Punkten diese Schicht Stück für Stück. Die Aufmerksamkeit macht es genauso: Sie führt für den Softmax das Maximum
laufend mit, die große Tabelle der Gewichte wird nie gespeichert.

**3. In FP16 aufsummieren, aber mit Vorsicht.** GeForce-Karten summieren Produkte in FP16 etwa doppelt so schnell wie in FP32 (RTX 5060 Ti 95 statt 47 bis
51 TFLOPS). FP16 endet aber bei 65.504 und ist ungenauer. Deshalb werden die Eingänge erst normiert, höchstens 64 Produkte in FP16 summiert und diese
Teile dann in FP32.

**4. In Scheiben arbeiten.** Query, Key und Value liegen nur für 8 Bilder und ihre Nachbarn bereit (18 Bilder in einem Ring), nicht für alle 121. Das halbiert
den Speicher. Die Kacheln dürfen größer sein, und an ihren Rändern wird weniger doppelt gerechnet.

`NVAILTXDecode` dekodiert den Clip außerdem zeitlich am Stück. „VAE Decode (Tiled)“ teilt ihn in der Vorgabe in Blöcke von 64 Bildern, und an diesen
Schnitten springen Gesichter und feine Einzelheiten ein wenig.

## Ergebnis

Nur der Decoder, 121 Bilder in 1920 × 1088:

| | ComfyUI 0.50 | mit den Kernen | Grafikspeicher |
|---|---|---|---|
| RTX 5060 Ti, 16 GB | 69,1 s | **23,4 s** | 12,8 GB |
| RTX 4060, 8 GB | 130,5 s | **44,1 s** | 6,3 GB |

**Genauigkeit:** Gegen eine genaue Rechnung in FP32 an drei Stücken eines Clips erreicht ComfyUI 62,3, 64,0 und 63,4 dB, die Kerne 63,3, 64,0 und 64,3 dB. Der
größte Unterschied in einem Farbwert ist 3 von 255.

Die Rechenschritte der Modelle sind genauso behandelt. Wie das geht, und alle Messungen: [Was NVAI-open schnell macht](TEMPO.md#die-blöcke-von-ltx-25).

## Wie sie sich selbst prüfen

- Der erste Clip nach einem Start dekodiert ein kleines Stück auf beiden Wegen. Stimmen sie nicht auf mindestens 45 dB überein, rechnet ComfyUI.
- Jede Kachel wird auf unendliche Zahlen geprüft.
- Wird der Grafikspeicher knapp, werden die Kacheln kleiner. Reicht auch das nicht, rechnet ComfyUI.

## Auf einer Radeon

Die vier Kerne gibt es auch für die RX 7000 und RX 9000 (RDNA 3 und 4). Ich habe keine Radeon: Sie sind für diese Karten übersetzt und in einem Emulator
nachgerechnet, auf einer echten Karte hat sie noch niemand gemessen. Zwei Dinge sind anders als auf einer GeForce:

- Eine Gruppe hat 64 KB gemeinsamen Speicher statt rund 100 KB, deshalb sind die Kerne kleiner zugeschnitten.
- Windows setzt den Grafiktreiber zurück, wenn ein einzelner Start zu lange rechnet, deshalb bleibt jeder Start kurz.

Dort rechnet der Knoten erst nach einer Prüfung auf der Karte selbst: [radeon_kernels.py](../../server/workers/radeon_kernels.py) startet jeden Kern, vergleicht
ihn mit dem genauen Ergebnis, sucht den schnellsten Zuschnitt und schreibt ihn auf. Ohne diese Datei rechnet ComfyUI. NVAI-open macht die Prüfung von selbst
vor dem ersten LTX-2.5-Clip ([so geht das, samt Schalter](KARTEN.md#eigene-rechenkerne-radeon)), für ein ComfyUI ohne NVAI-open gibt es noch keinen fertigen Weg.

Hast du so eine Karte, helfen deine Zeiten mit und ohne die Kerne sehr, [hier als Issue](https://github.com/Mantux775/NVAI-open/issues).

## Wenn du selbst Kerne schreibst

- **Erst messen**, bis zum einzelnen Schritt (`torch.profiler`). In den Blöcken von LTX-2.5 ging nur gut die Hälfte der Zeit in Matrizen und Aufmerksamkeit,
  der Rest waren kleine Schritte dazwischen.
- **Probe-Eingänge reichen nicht.** Meine aufgezeichneten Eingänge kamen nie über die Grenze von FP16, das erste echte Bild schon. Nimm die größten Werte aus den
  Gewichten und verkleinere die Eingänge vor dem Summieren.
- **Jeden Schritt prüfen.** Ein Bild aus einer ganzen Reihe kam schwarz heraus, obwohl die Prüfung am Anfang bestanden war. Es brach in Schritt 49 von 50.
- **Triton 3.8 packt 4-Bit-Werte falsch**, bei manchen Kachelgrößen und ohne Fehlermeldung. Vergleiche jeden Kern in jedem Zuschnitt mit FP32.
- **Namen:** Triton findet Hilfsfunktionen über ihren Namen im Modul. Gib nie einer normalen Funktion denselben.
- **Windows:** vor jeder Kachel den Zwischenspeicher freigeben. Sonst schiebt Windows Grafikspeicher in den Arbeitsspeicher, und alles kriecht.
- **Der erste Clip nach einem Start** dauert rund 3 Sekunden länger, weil Triton die Kerne dann übersetzt.
