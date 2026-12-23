# Ältere Radeons, ältere GeForce-Karten und Intel-Karten: Vulkan (experimentell)

[English](../DIRECTML.md)

AMDs PyTorch für Windows (ROCm) kennt Vega, Radeon VII und Polaris (RX 400/500) nicht und die Radeon RX 5000 erst seit
Kurzem; für Intel Arc gibt es ein eigenes PyTorch (XPU), das NVAI-open noch nicht nutzt. Seit 0.5.35 rechnet NVAI-open auf
diesen Karten über **Vulkan**, das sie alle sprechen: Bilder und Videos mit **stable-diffusion.cpp**, Ton und Sprecherstimme
mit **audio.cpp**. Beides sind kleine Programme ohne PyTorch. Auf der RX 5000 und RX 6500/6400 lässt sich seit 0.5.38
stattdessen ComfyUI mit ROCm wählen ([Einzelheiten](INSTALL.md#amd-radeon-und-mehrere-grafikkarten-experimentell)). Das ist experimentell: Die Zeiten hier stammen von einer NVIDIA-Karte,
deren Speicher auf das begrenzt war, was eine 8-GB-Karte bekommt, teils mit abgeschalteten Matrix-Einheiten wie bei
einer RX 5700 XT; nur die DirectML-Zeile kommt von einer echten RX 5700 XT. Auf dieser Karte läuft in
[Issue #3](https://github.com/Mantux775/NVAI-open/issues/3) seit 0.5.37 Vulkan, nach den bisherigen Versuchen der
beste Weg, noch ohne Zeiten. Berichte dort helfen sehr.

Seit 1.9.16 gehen GeForce GTX 900 und 1000 (und Titan X, Xp und V) denselben Weg, weil das heutige PyTorch sie nicht mehr
unterstützt, und eine GTX 16 rechnet Bilder und Videos über Vulkan, Ton und Sprache mit CUDA. Das ist bisher nur
nachgestellt, nicht auf einer echten Karte ausprobiert.

## Warum DirectML raus ist

0.5.33 und 0.5.34 rechneten Bilder und Ton über DirectML. Auf einer echten RX 5700 XT hat der Melder von Issue #3 ein
Bild mit Pony Diffusion V6 XL, einer LoRA, 1344 × 768 und zweitem Durchgang gemessen: 5 min 40 s bis 6 min 7 s je
Bild, fünfmal hintereinander. Derselbe Auftrag auf der Vergleichskarte:

| Gleicher Auftrag (SDXL, 1344 × 768, 28 Schritte, zweiter Durchgang) | Zeit |
|---|---|
| RX 5700 XT, DirectML (Issue #3) | 5:40 bis 6:07 min |
| Vergleichskarte, DirectML | 166 s |
| Vergleichskarte, Vulkan ohne Matrix-Einheiten | 100 s |
| Vergleichskarte, Vulkan | 40 s |

Auf der RX 5700 XT lässt das über Vulkan rund 3,5 statt 6 Minuten erwarten. Auf der Karte aus Issue #3 läuft Vulkan
inzwischen und war dort schnell, vor allem Stable Audio 3; Zeiten fehlen noch.
Dazu kam: Video ging über DirectML gar nicht, es brauchte eine zweite Python-Umgebung mit dem alten PyTorch 2.4.1 und
Eingriffe in ComfyUI, die jedes ComfyUI-Update brechen konnte. Vulkan sind zwei Programme mit fester Prüfsumme, und es
nimmt Intel-Karten mit, statt sie auf dem Prozessor zu lassen.

## Einrichten

NVAI-open wie gewohnt installieren, auch über eine ältere Fassung. Das Setup erkennt die Karte, lädt
stable-diffusion.cpp (28 MB) und audio.cpp (58 MB) und prüft, ob Vulkan eine eigene Grafikkarte sieht; eine
Prozessorgrafik bleibt beim Prozessor. Die DirectML-Umgebung von 0.5.33 und 0.5.34 wird entfernt. Oben in der Leiste
steht dann „Vulkan (experimentell)“; mit der Maus darüber steht, was das bedeutet.

![Die Leiste oben mit „Vulkan (experimentell)“ und der Erklärung](../images/vulkan-bar-de.jpg)

Sieht Vulkan die Karte nicht, rechnet NVAI-open wie bisher auf dem Prozessor; oben steht dann „Rechnet auf dem
Prozessor“. „NVAI-open reparieren“ im Startmenü richtet alles neu ein.

Die Setups von 0.5.34 bis 0.5.36 richteten die Vulkan-Engines auf keiner Karte ein: Windows PowerShell 5.1 brach an der
ersten Zeile der Geräteliste ab, also rechnete alles auf dem Prozessor. Seit 0.5.37 liest das Setup die Liste richtig.
Kann es die Engines trotzdem nicht einrichten (etwa ohne Verbindung), lädt NVAI-open sie beim nächsten Start selbst,
prüft die Karte genauso und zeigt den Fortschritt unter Modelle → Deine Hardware.

## Welche Modelle

Generieren und Studio wählen von selbst die Modelle, die auf der Karte laufen, mit Formaten, die auf die Karte passen. Unter
„Modelle“ sind sie als empfohlen markiert, und jedes andere sagt, warum nicht.

- **Bilder:** FLUX.2 Klein 4B (schnell, Schrift, Referenzbilder: damit auch „Person aus einem Foto“) und Z-Image Turbo
  (am fotorealistischsten, Schrift), beide Apache-2.0; dazu FLUX 3 Image Klein (die meisten Details; ab 15 GB Grafikspeicher empfohlen, auf kleineren Karten langsam) und die
  SDXL-Modelle (Juggernaut XL v9, RealVisXL V5.0, SDXL base, Pony V6 XL, Illustrious XL, NoobAI XL). Die drei neuen kommen als GGUF und
  passen so auf Karten ohne FP16 und ohne 8-Bit-Rechenwerke. Bei SDXL gehen LoRAs, Startbild, Masken, Erweitern und der
  zweite Durchgang, bei den FLUX-Modellen Referenzbilder; Masken und Erweitern gehen dort noch nicht.
- **Video:** LTX-2.5 mit Ton (GGUF, ab 32 GB Arbeitsspeicher, Text-Encoder aus einem gesperrten Repo: [Anleitung](HUGGINGFACE.md)), 2 s in rund 2,5 min mit den Grenzen einer RX 580, das schnellste Videomodell auf diesen Karten. Wan 2.1 T2V 1.3B, vorgewählt mit 832 × 480 und 2 s, als langsam markiert. Wan 2.2 TI2V 5B (GGUF) nimmt
  ein Startbild und rechnet sogar schneller; mit Flow-Shift 8 bleiben bewegte Figuren scharf. Seit 0.5.36 auch Wan 2.1
  VACE 1.3B, das die Figur eines Referenzbilds in die Szene des Prompts bringt.
- **Ton:** Stable Audio 3 Small SFX (Vulkan) für Geräusche, Stable Audio 3 Medium (Vulkan) für Musik.
- **Sprecherstimme:** Qwen3-TTS, aus einer Beschreibung oder aus einer Aufnahme, mit demselben Modell wie auf NVIDIA.
- **Noch nicht:** Qwen-Image, Krea 2 und MOSS-Image (ihre Fassungen hier brauchen NVIDIA- oder ROCm-Kerne), Fotos restaurieren, „Gesicht nachrechnen“ und „Prompt ausbauen“ (alle drei laufen über
  ComfyUI) und 3D, das eine NVIDIA-Karte braucht.

![Modellseite: Juggernaut XL und Stable Audio 3 (Vulkan) empfohlen, Qwen-Image nicht für diese Karte](../images/vulkan-models-de.jpg)

## Video über Vulkan

Die DirectML-Erweiterung für PyTorch verarbeitete nur Tensoren mit höchstens fünf Dimensionen, und Videomodelle brauchen
an einigen Stellen mehr: Wan 2.1 setzt seine Bilder in acht zusammen. stable-diffusion.cpp rechnet direkt über Vulkan,
mit denselben Modelldateien wie ComfyUI (Wan 2.1 T2V 1.3B mit Text-Encoder und VAE). Wie viel davon auf der Karte bleibt,
hängt vom freien Grafikspeicher ab: NVAI-open ermittelt vor jedem Video eine Grenze, und du kannst eine eigene setzen
([Grafikspeicher über Vulkan](KARTEN.md#grafikspeicher-über-vulkan)). Was nicht passt, wartet im Arbeitsspeicher. Wan 2.1 VACE 1.3B (seit 0.5.36) nimmt zusätzlich ein
Referenzbild; seinen Kontext kodiert es in Kacheln, sonst bräuchte das VAE dafür rund 10 GB.

Das Videomodell rechnet seine Aufmerksamkeit mit Flash Attention. Ohne sie braucht schon die Aufmerksamkeit eines
2-s-Clips in 832 × 480 rund 9 GB, mehr als eine 8-GB-Karte hat, und stable-diffusion.cpp legt diesen Teil auf den
Prozessor.

![Somi grinst mit Haifischzähnen auf einem Friedhof im Mondlicht, schwarze Tusche mit blauen Ohren](../images/vulkan-somi.gif)

<sub>Somi, der Hase aus unserem Kurzfilm, auf einem Friedhof im Mondlicht: Wan 2.1 VACE 1.3B über Vulkan mit Somi aus
seinem eigenen Datensatz als Referenzbild, 3 s in 832 × 480 in 7 Minuten auf der Vergleichskarte.</sub>

## Gemessen auf derselben Karte

Eine RTX 5060 Ti 16 GB, begrenzt auf den Speicher, den Windows einer 8-GB-Karte gibt (7,7 GB); „ohne Matrix-Einheiten“
schaltet die Einheiten ab, die eine RX 5700 XT nicht hat. Zeiten je Auftrag, samt Laden des Modells. Alle Modelle je
Kartenklasse, von der RX 580 bis zu 4-GB-Karten, und wie getestet wurde: [KARTEN.md](KARTEN.md).

| Auftrag | CUDA | DirectML (bis 0.5.34) | Vulkan | Vulkan ohne Matrix-Einheiten |
|---|---|---|---|---|
| SDXL (Juggernaut XL v9), 1024 × 1024, 28 Schritte | 16 s | 83 s | 22 s | 57 s |
| SDXL, 1344 × 768, zweiter Durchgang | – | 166 s | 40 s | 100 s |
| Wan 2.1 T2V 1.3B, 832 × 480, 33 Bilder (2 s) | 117 s | Abbruch | 194 s | 975 s, auch ohne FP16 wie eine RX 580 |
| Geräusch, 6 s (Stable Audio 3 Small SFX) | – | – | – | 8 s |
| Musik, 30 s (Stable Audio 3 Medium) | 6 s | 16 s | – | 8 s |
| Sprecherstimme, rund 7 s (Qwen3-TTS) | – | – | – | 21 s |

![Somi mit seinem Haifischgrinsen in einem endlosen Bankettsaal und winkend auf einem Friedhof im Mondlicht, schwarze Tusche mit blauen Ohren](../images/vulkan-somi-sdxl.jpg)

<sub>Somi aus seinem eigenen Datensatz bleibt, wie er ist; über Vulkan malt Juggernaut XL per Maske nur die Szene um ihn
herum: ein Bankettsaal für einen und ein Friedhof im Mondlicht, je rund 30 s auf der Vergleichskarte.</sub>

## stable-diffusion.cpp auch auf NVIDIA

Seit 0.5.35 wählst du, was Bilder und Videos rechnet: unter **Modelle → Deine Hardware** oder mit einem Klick auf die
Speicher-Anzeige oben. **Auto** nimmt den schnellsten Weg für die Karte: ComfyUI auf NVIDIA und auf Radeons mit ROCm,
stable-diffusion.cpp über Vulkan auf den Karten oben. Auf einer NVIDIA-Karte kann auch stable-diffusion.cpp rechnen,
über CUDA oder Vulkan. Es übernimmt dann die SDXL-Modelle und Wan 2.1 T2V 1.3B; alles andere und Aufträge mit
ControlNet, Referenzbildern oder Video-LoRAs bleiben bei ComfyUI. Das Programm lädt beim ersten Wechsel: 30 MB für
Vulkan, rund 1 GB für CUDA samt Laufzeit. Zur Wahl steht nur, was auf der Karte läuft: kein CUDA auf einer Radeon, kein
ComfyUI auf einer Karte ohne CUDA oder ROCm.

![Die Speicher-Anzeige öffnet die Wahl des Rechenwegs: Auto, ComfyUI oder stable-diffusion.cpp, dazu CUDA oder Vulkan](../images/engine-choice-de.jpg)

| Auftrag (RTX 5060 Ti 16 GB, samt Laden des Modells) | ComfyUI | sd.cpp CUDA | sd.cpp Vulkan |
|---|---|---|---|
| SDXL (Juggernaut XL v9), 1024 × 1024, 28 Schritte | 14–16 s | 23 s | 21 s |
| Wan 2.1 T2V 1.3B, 832 × 480, 33 Bilder (2 s) | 122–128 s | 168 s | 145 s |

<sub>Vulkan neu gemessen mit 1.9.15 (vorher 23–24 und 182 s), CUDA mit 0.5.35.</sub>

Auf NVIDIA bleibt ComfyUI am schnellsten. stable-diffusion.cpp ist zum Vergleichen da, und über Vulkan zeigt eine
NVIDIA-Karte, wie ein Auftrag auf einer Radeon- oder Intel-Karte läuft.

## Wie es funktioniert

- Jedes Bild und jedes Video ist ein Lauf von stable-diffusion.cpp (`external\sdcpp\sd-cli.exe`) mit den Modelldateien
  aus der Modellliste. Große Bilder dekodieren am Stück, wenn der Grafikspeicher reicht, sonst in Kacheln: 1728 × 960
  braucht am Stück 5 GB und 1,4 s, in Kacheln 3,1 s.
- Videos werden wie auf NVIDIA als MP4 gespeichert, dazu eine verlustfreie Kopie für den Schnitt. **NVAI-open 1.9.9 bis 1.9.14
  brauchte für LTX-2.5 mit Ton ein `ffmpeg` im Suchpfad**; ohne brach der Auftrag ganz am Ende mit „WebM audio encoding
  requires FFmpeg“ ab. Seit 1.9.15 geht es ohne `ffmpeg`, und das Bild wird schärfer gespeichert: 41 statt
  39 dB im MP4, und die Kopie ist fast genau das, was die Engine gerechnet hat (50 dB).
- Ton und Stimme sind ein Lauf von audio.cpp (`external\audiocpp\audiocpp_cli.exe`). Musik und Geräusche kommen wie
  auf NVIDIA als MP3 mit Spitzen höchstens −1 dB in den Verlauf.
- ComfyUI bleibt für „Prompt ausbauen“ und die Audio-Werkzeuge auf dem Prozessor.
- Steckt neben der Karte eine Prozessorgrafik im Rechner, rechnen beide Engines nur auf der Karte.
- Die Protokolle `sdcpp.log` und `audiocpp.log` liegen im Datenordner, „Problem melden“ hängt sie an.
- Die Umgebungsvariablen `NVAI_SDCPP_ENGINE=0` und `NVAI_AUDIOCPP_ENGINE=0` schalten die Engines ab.
