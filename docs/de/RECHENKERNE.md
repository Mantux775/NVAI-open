[English](../KERNELS.md) · **Deutsch**

# Rechenkerne für LTX-2.5: technische Anleitung

Wie die Kerne arbeiten, mit denen LTX-2.5 in einem Drittel der Zeit dekodiert, wie du sie in einem ComfyUI ohne NVAI-open benutzt, und worauf du achten
musst, wenn du selbst welche schreibst. Ein Rechenkern ist ein kleines Programm, das direkt auf der Grafikkarte läuft, tausendfach nebeneinander. Erst mit
Bildern: [dasselbe in 12 einfachen Folien](https://mantux775.github.io/NVAI-open/decoder/de/).

**Der Code** (MIT-Lizenz):

- [nvai_ltx_decode.py](../../server/nvai/comfy_nodes/nvai_ltx_decode.py): der Decoder von LTX-2.5, um ihn geht es hier
- [nvai_ltx_fast.py](../../server/nvai/comfy_nodes/nvai_ltx_fast.py): die Rechenschritte von LTX-2.5
- [nvai_image_fast.py](../../server/nvai/comfy_nodes/nvai_image_fast.py): die Rechenschritte von Krea 2, Qwen-Image und FLUX 3

**Testrechner:** Core i7-14700K, 64 GB DDR4-3200, GeForce RTX 5060 Ti 16 GB (PCIe 5.0 x8), GeForce RTX 4060 8 GB (PCIe 4.0 x4), Windows 11,
Treiber 621.47, ComfyUI 0.50.0, PyTorch 2.14.1 mit CUDA 13.0, Triton 3.8.0.

Auf dieser Seite: [In einem ComfyUI ohne NVAI-open](#in-einem-comfyui-ohne-nvai-open) · [Was der Decoder tut](#was-der-decoder-tut) ·
[Die vier Kerne](#die-vier-kerne) · [Ergebnis](#ergebnis) · [Wie sie sich selbst prüfen](#wie-sie-sich-selbst-prüfen) · [Auf einer Radeon](#auf-einer-radeon) ·
[Wenn du selbst Kerne schreibst](#wenn-du-selbst-kerne-schreibst)

## In einem ComfyUI ohne NVAI-open

Es sind normale ComfyUI-Knoten, sonst brauchen sie nichts aus diesem Repository. Nötig sind eine NVIDIA-Karte ab RTX 30 und ComfyUI 0.50. Getestet habe ich
unter Windows 11 mit den beiden Karten oben, nicht unter Linux. Radeons stehen [weiter unten](#auf-einer-radeon).

1. Triton in das Python von ComfyUI installieren: `pip install triton-windows==3.8.0.post29` (53 MB, MIT-Lizenz). In der portablen Fassung heißt das
   `python_embeded\python.exe -m pip install triton-windows==3.8.0.post29`. Unter Linux kommt Triton mit PyTorch.
2. Die drei Dateien von oben nach `ComfyUI/custom_nodes` kopieren und ComfyUI neu starten.
3. Die Knoten in den Ablauf setzen:

| Knoten | Wohin | Wofür |
|---|---|---|
| `NVAILTXDecode` | statt „VAE Decode“ oder „VAE Decode (Tiled)“, mit `ltx-2.5-video-vae-bf16.safetensors`; seine Werte lassen, wie sie sind (768, 128, 0) | LTX-2.5 |
| `NVAILTXFast` | hinter die LoRAs, als letzter vor dem Guider | LTX-2.5 |
| `NVAIImageFast` | hinter die LoRAs, als letzter vor dem Sampler oder Guider | Krea 2, Qwen-Image, FLUX 3 |

Zwei Knoten, die ComfyUI 0.50 schon mitbringt, helfen zusätzlich. Beide gehören zwischen den Modell-Lader und die LoRAs:

| Knoten | Einstellung | Was er tut |
|---|---|---|
| `ModelAttentionBackend` | „comfy kitchen attention“ | Aufmerksamkeit in INT8 |
| `BlockSparseAttention` | „spark-attn“, 20 % | lässt Aufmerksamkeit weg, die kaum zählt, ab 12.288 Punkten |

So gemessen, ohne den Rest von NVAI-open (RTX 5060 Ti, NVFP4-Dateien, Modell schon geladen):

| | ohne | mit den Kernen | dazu beide Aufmerksamkeits-Knoten |
|---|---|---|---|
| LTX-2.5, 1280 × 704, 5 s mit Ton, zwei Durchgänge | 65,9 s | 50,3 s | **36,6 s** |
| Krea 2 Turbo, 1024 × 1024, 8 Schritte | 15,2 s | **9,6 s** | nicht gemessen |

**Rechnen sie?** Das steht im Protokoll von ComfyUI: `NVAILTXDecode: Probe 62.8 dB` ist der Vergleich mit ComfyUI, danach folgt `schneller Weg`. Passt etwas
nicht (ältere Karte, kein Triton, anderes VAE), rechnet ComfyUI wie gewohnt, und das Protokoll nennt den Grund.

**Mit und ohne:** ComfyUI mit der Umgebungsvariable `NVAI_LTX_FAST=0` (Decoder), `NVAI_LTX_BLOCKS=0` (Rechenschritte von LTX-2.5) oder
`NVAI_IMAGE_FAST=0` (Bilder) starten, dann sind die Kerne aus.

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
