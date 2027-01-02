"""Pydantic-Schemas fuer die REST-API. Werden vom MCP-Server wiederverwendet."""
from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

JobStatus = Literal["queued", "running", "done", "error", "cancelled"]
JobKind = Literal["txt2img", "img2img", "txt2audio", "txt2video", "img2video", "img23d", "download",
                  "expand_prompt", "restore", "studio_export", "vhs", "vhs_clean", "tts", "video_upscale",
                  # Gesicht nachrechnen (seit 28.11.2026, face_fix.py), Charakterblatt (seit 1.8.5, character_sheet.py)
                  "face_fix", "character_sheet",
                  # Im Video tauschen (seit 1.8.7, video_edit.py), MiniMax-Clip finalisieren (seit 1.9.15, finalize.py)
                  "video_edit", "video_finalize",
                  # Produktdruck wiederherstellen (seit 2.12.2026, text_restore.py, nur CPU)
                  "text_restore",
                  # Startbild aus Greenscreen (seit 1.9.3, greenscreen.py, nur CPU)
                  "greenscreen",
                  # H3 Ripple: bearbeitete Bilder auf den ganzen Clip übertragen (seit 1.9.4, jobs._ripple)
                  "ripple",
                  # LoRA erstellen/Bearbeiten (seit 0.5.29, lora_train.py)
                  "lora_train", "lora_test", "lora_dataset", "lora_setup",
                  # Bereich „Audio“ (seit 17.11.2026, audio_lab.py)
                  "audio_prepare", "audio_dsp", "audio_ai", "audio_export", "audio_setup", "audio_learn", "audio_scan",
                  # Ton-Forensik (seit 17.11.2026 abends, audio_forensic.py)
                  "audio_spectro", "audio_vad", "audio_transcribe", "audio_align", "audio_hash", "audio_mix", "audio_vexport", "audio_render", "audio_package",
                  # VDR-Aufzeichnungen im Bereich „Audio“ (seit 17.11.2026, audio_vdr.py)
                  "audio_vdr_import", "audio_vdr_verify",
                  # Sprechendes Foto (seit 1.8.0, talkinghead.py), Gesang mit deiner Stimme (seit 1.11.0, singing.py)
                  "talking_photo", "singing"]
AssetKind = Literal["image", "audio", "video", "mesh", "upload"]
# "controlnet" ist ein Zusatzmodell, kein eigenstaendiger Generator -- es taucht
# deshalb nicht als eigener Modus auf, sondern nur als Auswahl beim Bild. Ebenso "upscale"
# (SeedVR2): es schaerft beim Restaurieren, erzeugt aber selbst nichts.
ModelKind = Literal["image", "audio", "speech", "video", "3d", "controlnet", "lora", "upscale", "interpolate",
                    "video_upscale", "talking_photo", "singing"]


class LoraRef(BaseModel):
    model_id: str = Field(..., description="LoRA aus list_models(kind='lora')")
    strength: float = Field(1.0, ge=-2.0, le=3.0, description="Staerke; 0,6-1,0 ist ueblich")


# ------------------------------------------------------------ Anfragen

class GenerateImageRequest(BaseModel):
    prompt: str = Field(..., description="Positiver Prompt")
    negative_prompt: str = Field(
        "", description="Negativer Prompt. Wirkt nur bei Modellen mit CFG > 1 -- "
                        "features.negative_prompt in /api/models sagt es je Modell"
    )
    model_id: str | None = Field(None, description="Modell aus der Registry; None = aktives")
    # Bis 6272 je Seite (MiniMax-H3-Image, Arbeitsbereich 4 bis 20 MP); die Grenze je Modell prüft jobs._txt2img
    # (features.max_side, sonst 2560 wie bisher)
    # Leer (seit 1.9.16, preselect.py): die Vorwahl des Modells, mit image_asset_id im Seitenverhältnis dieses Bildes
    width: int | None = Field(None, ge=256, le=6272, multiple_of=8)
    height: int | None = Field(None, ge=256, le=6272, multiple_of=8)
    steps: int | None = Field(None, ge=1, le=150)
    cfg: float | None = Field(None, ge=0.0, le=30.0)
    seed: int | None = None
    batch_size: int = Field(1, ge=1, le=8)
    sampler: str | None = None
    scheduler: str | None = None

    # --- Bild als Ausgangspunkt (img2img) ---
    image_asset_id: str | None = Field(
        None, description="Vorhandenes Bild als Ausgangspunkt statt Rauschen"
    )
    denoise: float = Field(
        1.0, ge=0.0, le=1.0,
        description="Nur mit image_asset_id: wie stark ueberarbeitet wird. "
                    "0.3 = behutsam, 0.6 = deutlich, 1.0 = das Bild wird verworfen",
    )
    mask_asset_id: str | None = Field(
        None,
        description="Nur mit image_asset_id: Maske, weiss = neu erzeugen, schwarz = behalten. "
                    "Graustufen gehen stufenlos ueber. Macht aus Bild-zu-Bild ein Inpainting; "
                    "mit denoise 1.0 entsteht im weissen Bereich voellig neuer Inhalt",
    )
    outpaint: list[Annotated[int, Field(ge=0, le=2048)]] | None = Field(
        None, min_length=4, max_length=4,
        description="Nur mit image_asset_id: Bild ueber den Rand hinaus erweitern (Outpainting), "
                    "[links, oben, rechts, unten] in Pixeln, je 0-2048. Breite und Hoehe ergeben "
                    "sich aus Bild plus Rand; den Rest setzt der Server. Der Prompt beschreibt das "
                    "ganze erweiterte Bild. Nahtlos mit Modellen mit Referenzbildern (FLUX 3); "
                    "Maskenmodelle (Qwen-Image-2512) lassen oft eine Kante am alten Bildrand",
    )

    outpaint_fit: list[Annotated[int, Field(ge=64, le=2560)]] | None = Field(
        None, min_length=2, max_length=2,
        description="Nur mit outpaint (seit 1.11.0): das Ausgangsbild vorher auf [Breite, Hoehe] bringen; der Rand zaehlt "
                    "dann in dieser Groesse. Ohne Angabe verkleinert der Server von selbst, wenn das erweiterte Bild "
                    "sonst ueber 2560 Pixel je Seite kaeme (grosses Handyfoto)",
    )

    # --- Ohne Wirkung seit 1.9.16 (galten nur für SD 3.5, das es hier nicht mehr gibt); sie stehen noch im API-Vertrag, damit
    # ältere Clients keinen Fehler bekommen, und gehen nicht mit in den Auftrag ---
    slg: bool = Field(False, deprecated=True, exclude=True, description="Ohne Wirkung seit 1.9.16 (galt nur für SD 3.5)")
    slg_scale: float = Field(3.0, ge=0.0, le=10.0, deprecated=True, exclude=True)
    slg_layers: str = Field("7, 8, 9", deprecated=True, exclude=True)
    slg_start: float = Field(0.01, ge=0.0, le=1.0, deprecated=True, exclude=True)
    slg_end: float = Field(0.15, ge=0.0, le=1.0, deprecated=True, exclude=True)

    # --- FLUX 3: Prompt-Upsampler und Referenzbilder ---
    upsample_prompt: bool | None = Field(
        None, description="Nur FLUX 3: den Prompt vorher vom mitgelieferten Upsampler zur vollen "
                          "Bildbeschreibung ausbauen lassen. None = Modellstandard (an)"
    )
    own_kernels: bool | None = Field(
        None, description="Seit 1.19.0, nur Modelle mit features.own_kernels: False = diesen Auftrag ohne die eigenen Rechenkerne "
                          "(Triton) rechnen, Schritte und Dekodieren macht dann ComfyUI auf seinem Weg: gleich genau, langsamer, "
                          "mehr Grafikspeicher. None = an. Wer gerechnet hat, steht danach in meta.own_kernels")
    reference_megapixels: float | None = Field(
        None, gt=0.05, le=4.0, description="FLUX 3: Groesse je Referenzbild in Megapixeln (seit 1.9.2). Leer = Vorwahl "
                                            "des Modells: 0.5 fuer neue Bilder aus Referenzen (1920 x 1088 mit drei "
                                            "Referenzen 49 statt 86 s, praktisch gleiches Bild), 1.0 beim Bearbeiten, "
                                            "Fuellen und Erweitern")
    reference_asset_ids: list[str] = Field(
        default_factory=list, max_length=16,
        description="Bild-Assets als Referenz, hoechstens so viele, wie features.references des Modells nennt (FLUX 3 und "
                    "Qwen-Image 2.1: 10, MiniMax-H3-Image: 16) -- zum Bearbeiten, fuer gleichbleibende Figuren oder zum "
                    "Kombinieren. Im Prompt als 'the first image', 'the second image' ansprechen (Qwen-Image 2.1: "
                    "'<image1>', '<image2>'; MiniMax-H3-Image: '<Picture 1>'). Mit image_asset_id ist das Ausgangsbild "
                    "das erste",
    )

    # --- Zweiter Durchgang (Hires-Fix) ---
    hires: bool = Field(
        False, description="Zweiter Sampling-Durchgang auf hochskaliertem Latent. "
                           "Rechnet Haende, Gesichter und Details neu"
    )
    hires_scale: float = Field(
        1.25, ge=1.05, le=2.0,
        description="Vergroesserungsfaktor. 1.25 ist auf 16 GB die sichere Stufe",
    )
    hires_denoise: float = Field(0.45, ge=0.1, le=1.0, description="Staerke des zweiten Durchgangs")
    hires_steps: int | None = Field(
        None, ge=1, le=150, description="Schritte im zweiten Durchgang; None = die Haelfte"
    )

    # --- Aufbau nach Vorlage (ControlNet, seit 1.11.0 mit Qwen-Image-2512): Umrisse, Haltung, Skizze oder Tiefe eines Bildes
    # geben die Form vor, der Prompt den Inhalt. features.controlnet des Bildmodells nennt das passende ControlNet ---
    controlnet_model_id: str | None = Field(
        None, description="ControlNet aus dem Katalog; leer = das zum Bildmodell passende (features.controlnet.model_id)"
    )
    controlnet_image_asset_id: str | None = Field(
        None, description="Vorlage fuer den Aufbau: Foto, Zeichnung, Blockout oder Tiefenkarte"
    )
    controlnet_strength: float | None = Field(
        None, ge=0.0, le=2.0, description="Wie streng die Vorlage gilt; leer = Vorwahl: 0.5 bei einer Skizze, sonst 0.8 (gemessen)"
    )
    controlnet_start: float = Field(0.0, ge=0.0, le=1.0)
    controlnet_end: float = Field(
        1.0, ge=0.0, le=1.0,
        description="Bis zu welchem Anteil der Schritte die Vorlage gilt. Frueher loslassen = mehr Freiheit im Detail",
    )
    controlnet_preprocess: Literal["none", "canny", "pose", "sketch"] = Field(
        "canny",
        description="Was die Vorlage vorgibt. canny = Umrisse eines Fotos oder einer Zeichnung, pose = Haltung der Personen "
                    "(Strichfiguren, per SDPose), sketch = eigene Skizze mit dunklen Strichen auf hellem Grund, none = das Bild "
                    "ist schon eine fertige Vorlage: Tiefenkarte (nah = hell), weisse Linien auf Schwarz, Strichfiguren, "
                    "Graubild",
    )
    controlnet_canny_low: float = Field(0.4, ge=0.01, le=0.99)
    controlnet_canny_high: float = Field(0.8, ge=0.01, le=0.99)

    loras: list[LoraRef] = Field(
        default_factory=list, max_length=8,
        description="LoRAs (kind 'lora' in list_models), die zum Modell passen; je mit Staerke",
    )
    project_id: str | None = Field(
        None, description="Studio-Projekt (seit 0.5.15): Die Ergebnisse kommen gleich in seinen Ordner "
                          "(assets/Studio/<Name>) statt in den Verlauf, etwa Start- oder Referenzbilder fuer das Projekt")


class GenerateAudioRequest(BaseModel):
    prompt: str = Field(..., description="Klangbeschreibung (SFX) oder ein Satz zur Musik (Stable Audio 3)")
    negative_prompt: str = Field("", description="Was vermieden werden soll")
    lyrics: str = Field("", description="Ohne Wirkung seit 0.5.13; bleibt für ältere Clients")
    model_id: str | None = None
    seconds: float | None = Field(None, gt=0, le=300, description="Laenge in Sekunden; leer = Vorwahl des Modells "
                                                                  "(seit 1.9.16), sonst 10")
    steps: int | None = Field(None, ge=1, le=200)
    cfg: float | None = Field(None, ge=0.0, le=30.0)
    seed: int | None = None
    # Ohne Wirkung seit 0.5.13; bleiben für ältere Clients
    bpm: int | None = Field(None, ge=40, le=240)
    time_signature: Literal["2", "3", "4", "6"] | None = Field(
        None, description="Time signature: 2 = 2/4, 3 = 3/4, 4 = 4/4, 6 = 6/8. Empty = 4/4")
    key_scale: str | None = Field(
        None, pattern=r"^(C|C#|Db|D|D#|Eb|E|F|F#|Gb|G|G#|Ab|A|A#|Bb|B) (major|minor)$",
        description='Key, e.g. "Bb major". Empty = C major')
    language: str = "en"
    project_id: str | None = Field(
        None, description="Studio-Projekt (seit 0.5.15): Die Ergebnisse kommen gleich in seinen Ordner "
                          "(assets/Studio/<Name>) statt in den Verlauf, etwa Start- oder Referenzbilder fuer das Projekt")


# Qwen3-TTS: auto, de, en, fr, es, it, pt, ru, zh, ja, ko; Chatterbox (seit 1.9.8) dazu ar, da, el, fi, hi, ms, nl, no,
# pl, sv, sw, tr (registry.pick_speech_model wählt das Modell, das die Sprache spricht)
SpeechLanguage = Literal["auto", "de", "en", "fr", "es", "it", "pt", "ru", "zh", "ja", "ko", "ar", "da", "el", "fi", "hi",
                         "ms", "nl", "no", "pl", "sv", "sw", "tr"]


class GenerateSpeechRequest(BaseModel):
    """Sprecherstimme (seit 0.5.21, Qwen3-TTS): Text zu Sprache, die Stimme aus einer Beschreibung (voice) oder aus
    einer Aufnahme (voice_asset_id). Beides leer: das Modell waehlt selbst eine Stimme."""
    text: str = Field(..., min_length=1, max_length=1500, description="Was gesprochen wird")
    voice: str = Field("", max_length=600, description=(
        "Beschreibung der Stimme, etwa 'eine ruhige, tiefe Männerstimme, etwa fünfzig, warm und leicht rau' "
        "(Geschlecht, Alter, Tonlage, Tempo, Stimmung); gilt nur ohne voice_asset_id"))
    voice_asset_id: str | None = Field(None, description=(
        "Stimme aus einer Aufnahme übernehmen: ein Ton-, Video- oder hochgeladenes Asset; genutzt werden die "
        "ersten 20 s. Nur Aufnahmen, deren Sprecher zugestimmt haben"))
    voice_text: str = Field("", max_length=2000, description=(
        "Was in der Aufnahme gesagt wird, wortgenau: dann übernimmt das Modell auch Sprechweise und Betonung. "
        "Leer: nur der Stimmklang (eine Aufnahme aus dem Rekorder der App kennt ihren Text selbst)"))
    accent: Literal["keep", "remove"] = Field("keep", description=(
        "Mit einer Aufnahme (seit 1.10.1): Akzent oder Dialekt daraus behalten (keep, Vorgabe: klingt wie die Person) oder "
        "entfernen (remove: ihr Stimmklang, Aussprache wie ein Muttersprachler)"))
    language: SpeechLanguage = Field("auto", description=(
        "Sprache des Textes; auto erkennt sie selbst (nur Qwen3-TTS). Mit einer Aufnahme und einer Sprache wählt "
        "NVAI-open Chatterbox, für Türkisch u. a. ebenso; eine eigene Aufnahme in dieser Sprache, deren Akzent bleibt, "
        "spricht Qwen3-TTS"))
    model_id: str | None = Field(None, description="Leer = das passende Modell für Sprache und Stimme")
    seed: int | None = None
    project_id: str | None = Field(
        None, description="Studio-Projekt: Die Aufnahme kommt gleich in seinen Ordner statt in den Verlauf")
    # Chatterbox (seit 1.9.8)
    takes: int | None = Field(None, ge=1, le=6, description=(
        "Chatterbox: so viele Takes (Seed, Seed+1 ...), gemessen auf Stimmähnlichkeit und richtige Wörter, der beste "
        "zuerst. Leer = 3 mit einer Aufnahme, sonst 1"))
    exaggeration: float | None = Field(None, ge=0.25, le=2.0, description=(
        "Chatterbox: Ausdruck, 0,5 ruhig (Vorgabe), 0,7 angespannt oder laut"))
    cfg_weight: float | None = Field(None, ge=0.0, le=1.0, description=(
        "Chatterbox: Bindung an Stimmprobe und Tempo, 0,5 (Vorgabe); mit mehr Ausdruck 0,3"))
    voice_start_s: float | None = Field(None, ge=0, description=(
        "Chatterbox: Ausschnitt der Aufnahme (Start in s); leer = NVAI-open sucht das beste 10-s-Stück"))
    voice_end_s: float | None = Field(None, ge=0, description="Chatterbox: Ende des Ausschnitts in s")


class GenerateVideoRequest(BaseModel):
    prompt: str
    negative_prompt: str = Field(
        "", description="Leer = modellspezifischer Standard-Negativprompt"
    )
    model_id: str | None = None
    # Bis 1920: LTX-2.5 rechnet 1080p (features.sizes des Modells); die anderen Modelle bleiben
    # bei ihren eigenen Formaten.
    # Leer (seit 1.9.16, preselect.py): die Vorwahl des Modells, mit Startbild in dessen Seitenverhältnis; bis 1.9.15 galten
    # für jedes Modell 832 × 480, 49 Bilder und 16 fps
    width: int | None = Field(None, ge=256, le=1920, multiple_of=16)
    height: int | None = Field(None, ge=256, le=1920, multiple_of=16)
    frames: int | None = Field(None, ge=9, le=481, description="Anzahl Frames; Wan 4n+1, LTX 8n+1 (481 = 20 s bei 24 fps); "
                                                               "leer = Vorwahl des Modells")
    fps: int | None = Field(None, ge=1, le=60, description="Bilder je Sekunde; leer = die des Modells")
    steps: int | None = Field(None, ge=1, le=100)
    cfg: float | None = Field(None, ge=0.0, le=30.0)
    seed: int | None = None
    image_asset_id: str | None = Field(
        None, description="Fuer Bild-zu-Video: Asset-ID des Startbilds"
    )
    reference_asset_ids: list[str] = Field(
        default_factory=list, max_length=9,
        description="Nur Videomodelle mit features.references: Bild-Assets als Referenz (Figur, Gesicht, Stil), "
                    "nicht als erstes Bild; wie sie im Prompt heissen, sagt features.prompt_hint",
    )
    sparse_attention: Literal["spark-attn", "sol-attn", "veda", "off"] | None = Field(
        None, description="Nur Videomodelle mit features.sparse_attention: spark-attn (Vorwahl) und sol-attn = Sparse Attention "
                          "ohne Training (ComfyUIs „Model Sparse Attention“), veda = gelernter Praediktor (Knotenpaket "
                          "Veda-on-ComfyUI); beide sparen Rechenzeit bei langen Clips. off (seit 1.14.0) = ohne, None = laut Empfehlung")
    sparse_tau: float | None = Field(
        None, ge=0.0, le=4.0, description="Schwelle fuer sol-attn: hoeher = mehr ausgelassen (ComfyUIs Vorgabe 1,3)")
    int8_attention: bool | None = Field(
        None, description="Nur Videomodelle mit features.int8_attention: dichte Attention in INT8 (comfy-kitchen, "
                          "ComfyUIs „Model Attention Backend“), mit Sparse Attention fuer deren dichte Teile; "
                          "None = laut Empfehlung")
    step_cache: bool | None = Field(
        None, description="Nur Modelle mit features.step_cache: Schritt-Cache (ComfyUIs „Forecast Cache“, in tela LiteCa) sagt "
                          "Schritte aus den letzten voraus, statt sie zu rechnen; ab 10 Schritten, ohne Turbo-LoRA. "
                          "None = laut Empfehlung")
    own_kernels: bool | None = Field(
        None, description="Seit 1.19.0, nur Modelle mit features.own_kernels: False = diesen Auftrag ohne die eigenen Rechenkerne "
                          "(Triton) rechnen, Schritte und Dekodieren macht dann ComfyUI auf seinem Weg: gleich genau, langsamer, "
                          "mehr Grafikspeicher. None = an. Wer gerechnet hat, steht danach in meta.own_kernels")
    minimax_format: bool | None = Field(
        None, description="Seit 1.9.14, nur MiniMax H3 FL2VA: Prompt vor dem Rechnen ins Format von MiniMax bringen (drei "
                          "Felder, Sprecher (S1), Gesprochenes in <d>[Sprache] ...</d>; gemessen schärfere Gesichter, keine "
                          "Mehrzeit). None = an; False = den Prompt genau so senden. Ein Prompt, der schon "
                          "integrated_multimodal_description enthält, bleibt immer, wie er ist")
    recommended: bool = Field(
        True, description="Empfohlene Einstellungen des Modells (features.recommended, auf die Grafikkarte "
                          "zugeschnitten) fuer alles, was der Auftrag offen laesst: LoRAs (nur ohne eigene LoRAs und "
                          "ohne steps), sparse_attention, int8_attention, step_cache. False = genau das, was der Auftrag sagt")
    ignore_busy_gpu: bool = Field(
        False, description="Seit 1.9.11: auch rechnen, wenn ein fremdes Programm die GPU belegt (sonst 409 mit "
                           "detail.code = gpu_busy und der Liste der Prozesse; erst nach Rückfrage beim Nutzer setzen)")

    loras: list[LoraRef] = Field(
        default_factory=list, max_length=8,
        description="LoRAs (kind 'lora' in list_models), die zum Modell passen; je mit Staerke",
    )
    audio_prompt: str = Field(
        "", max_length=2000,
        description="Nur Modelle mit features.audio_prompt (Kandinsky 6, seit 0.5.25): was zu hoeren ist (Klang, "
                    "Geraeusche, Musik, Art der Stimme); gesprochene Saetze stehen als <S>…<E> im Prompt. Leer = der "
                    "Prompt allein")

    # LTX-2.5 (features des Modells: end_image, loop, dfr, temporal_upscale, auto_duration,
    # audio_input, motion_speed). Andere Modelle lehnen die Felder mit einer Meldung ab.
    end_image_asset_id: str | None = Field(
        None, description="LTX-2.5: Endbild (letzter Frame); mit image_asset_id ein Uebergang")
    loop: bool = Field(False, description="LTX-2.5: Schleife -- das Startbild ist auch das Endbild")
    quality: Literal["standard", "full", "dfr", "refine"] | None = Field(
        None, description="LTX-2.5: dfr = Diffusion Fidelity Rendering, mehr Detail, langsamer; "
                          "full = Versuch, eine Stufe in voller Aufloesung (gemessen nicht "
                          "durchgehend schaerfer, 56 % laenger). MiniMax H3 (features.refine, seit 1.9.15): refine = "
                          "zwei Durchgaenge mit NVIDIAs Refiner, 1920 x 1056 bzw. 1056 x 1920. Ohne Angabe die Vorwahl des "
                          "Modells auf dieser Karte (LTX-2.5: dfr, wo es geht, seit 1.9.16 auch ueber REST; MiniMax: "
                          "refine, wenn width/height fehlen oder dazu passen); mit recommended=false standard")
    temporal_upscale: bool = Field(
        False, description="LTX-2.5 mit quality=dfr: doppelte Bildrate bei gleicher Dauer (24 -> 48 fps)")
    fast_decode: bool = Field(
        False, description="LTX-2.5: schnell dekodieren mit dem Faltungs-VAE (1080p 5 s rund 20 statt 72 s), "
                           "Bild etwas kontrastreicher; sonst der genauere Diffusions-Decoder")
    auto_duration: bool = Field(
        False, description="LTX-2.5: Laenge aus dem Prompt vorhersagen; frames gilt dann nicht")
    audio_asset_id: str | None = Field(
        None, description="LTX-2.5: Ton vorgeben (Asset-ID einer Audiodatei). Das Bild folgt dem Ton, "
                          "die Laenge auch (hoechstens 20 s; auf das Bildraster aufgerundet, der Rest ist Stille)")
    audio_pad: bool = Field(
        False, description="Mit audio_asset_id: Ist frames laenger als der Ton, das Video nicht auf den Ton kuerzen, "
                           "sondern den Ton mit Stille auffuellen (das Studio gibt so die Laenge der Szene vor)")
    lip_delay_ms: int | None = Field(
        None, ge=0, le=500, description="Mit audio_asset_id (seit 1.11.0): So viele Millisekunden spaeter hoert LTX-2.5 den "
                                        "Ton, weil es die Lippen sonst zu frueh bewegt; im Video bleibt der Ton, wie er ist. "
                                        "Leer = 130 (gemessen), 0 = aus. "
                                        "Kommen die Lippen noch zu frueh, mehr; hinken sie nach, weniger")
    img_compression: int | None = Field(
        None, ge=0, le=100, description="LTX-2.5: Kompression des Startbilds (LTXVPreprocess), leer = 33 (seit 1.9.2, "
                                        "vorher fest 18). Höher löst das Video stärker vom Startbild: mit 33 statt 18 "
                                        "gemessen 1,3- bis 2,7-mal mehr Bewegung; 0 hält sich am engsten an das Bild")
    lead_in_s: float = Field(
        0.0, ge=0.0, le=3.0, description="Vorlauf in Sekunden (seit 1.9.2): frames enthaelt ihn schon; ein "
                                         "vorgegebener Ton bekommt so viel Stille davor, und meta.lead_in_s sagt dem "
                                         "Studio, ab wo der Schnitt einsteigt (LTX-2.5 steht nach dem Startbild "
                                         "0,6-1,2 s still)")
    audio_lead_included: bool = Field(
        False, description="Mit audio_asset_id und lead_in_s: Der Ton enthaelt den Vorlauf schon (Songausschnitt des "
                           "Studios ab dem Vorlauf), also keine Stille davor und keine Verlaengerung (seit 1.9.5; bis "
                           "1.9.4 bekamen Song-Clips den Vorlauf doppelt: 1,33 s zu lang, der Song 1,33 s verschoben)")
    motion_speed: float = Field(
        1.0, gt=0.0, le=1.0, description="LTX-2.5: Zeitlupe, 1 = Echtzeit, 0.5 = 2x, 0.2 = 5x, 0.1 = 10x "
                                          "langsamer; verlaesslich mit der Slow-Motion-LoRA")
    crf: float | None = Field(
        None, ge=0.0, le=51.0, description="LTX-2.5: H.264-Qualitaet des MP4 (CRF), kleiner = besser und "
                                            "groessere Datei; leer = workflows.VIDEO_CRF")
    master: bool = Field(
        True, description="Zusaetzlich verlustfrei speichern (FFV1 in MKV, Ton als Float-PCM, meta.master am "
                          "Asset): Ausgangsmaterial fuer Schnitt und Studio-Export ohne Kompressionsverlust")
    guide_asset_id: str | None = Field(
        None, description="LTX-2.5 Layout-To-Render (seit 0.5.36): ein grobes Layout-Video (Ton- oder Kloetzchen-"
                          "Animation, z. B. aus Blender) gibt Kamera, Bewegung und Lage der Dinge vor, das Startbild "
                          "(aus dem ersten Bild des Layouts gemalt, nicht das graue Bild selbst) Look, Licht und "
                          "Material. Ohne Ton; Laenge hoechstens die des Layout-Videos. Der erste Auftrag laedt zwei "
                          "Knoten von Lightricks (LTX-2 Community License) von GitHub nach.")
    extend_asset_id: str | None = Field(
        None, description="LTX-2.5: ein vorhandenes Video fortsetzen (seit 0.5.10). Seit 0.5.17 als Latent-Kette: "
                          "Seine letzten 25 Bilder stehen fest am Anfang des neuen Stuecks, das mit einer "
                          "Ueberblendung ueber diese Bilder angehaengt wird (48-fps-Videos: wie zuvor das letzte "
                          "Bild als Startbild). Format und Bildrate kommen vom Video. Ergebnis: das verlaengerte "
                          "Video und das neue Stueck einzeln")
    chain_asset_id: str | None = Field(
        None, description="LTX-2.5 (seit 0.5.17): Latent-Kette ohne Anhaengen. Der neue Clip beginnt mit den letzten "
                          "25 Bildern dieses Videos, fest uebernommen, und setzt dessen Bewegung fort; frames zaehlt "
                          "die neuen Bilder, der Clip ist 24 Bilder laenger (meta.carry_frames). Zusammenfuegen mit "
                          "einer Ueberblendung ueber diese Bilder (das Studio macht das beim Uebernehmen). Nicht mit "
                          "Start- oder Endbild, Schleife, Ton, Verlaengern, 48 fps")
    draft: bool = Field(
        False, description="Entwurf (seit 1.10.0, nur Modelle mit features.draft_stage: LTX-2.5 und MiniMax H3 mit "
                           "quality=refine): nur die erste Stufe des fertigen Clips rechnen, als kleines Video. width, height "
                           "und quality bleiben die des fertigen Clips. Gefaellt der Entwurf, rechnet POST "
                           "/api/video/finalize mit seiner ID ab dort weiter: dieselbe Bewegung und derselbe Ton, nur "
                           "schaerfer; beides zusammen dauert kaum laenger als der direkte Weg")
    project_id: str | None = Field(
        None, description="Studio-Projekt (seit 0.5.15): Die Ergebnisse kommen gleich in seinen Ordner "
                          "(assets/Studio/<Name>) statt in den Verlauf, etwa Start- oder Referenzbilder fuer das Projekt")


class StartImageRequest(BaseModel):
    """„Startbild erzeugen“ mit fertigem Bild-Prompt (Assistent, seit 1.9.16); ohne Angaben baut der Server ihn aus Prompt
    und Figuren der Szene."""
    prompt: str | None = None
    model_id: str | None = None
    width: int | None = Field(default=None, ge=256, le=4096)
    height: int | None = Field(default=None, ge=256, le=4096)
    reference_asset_ids: list[str] | None = None
    # prompt ist nur der Text der Szene; ihre Karten kommen als Referenzbilder und Sätze davor (seit 1.10.0)
    cast: bool = False
    upsample_prompt: bool | None = None
    batch_size: int = Field(default=2, ge=1, le=4)


class ExtendImageRequest(BaseModel):
    """Studio: das Bild einer Szene über seine Ränder hinaus weitermalen, bis es das Format des Projekts füllt (seit 1.11.0)."""
    asset_id: str | None = Field(None, description="Leer = das Startbild der Videoszene bzw. der gewählte Take des Standbilds")
    scale: float = Field(1.0, ge=0.3, le=1.0, description="Größe des Bilds im Rahmen; 1 = es stößt an, darunter kommt rundum "
                                                          "etwas dazu")
    x: float = Field(0.5, ge=0.0, le=1.0, description="Lage im Rahmen: 0 links, 1 rechts")
    y: float = Field(0.5, ge=0.0, le=1.0, description="0 oben, 1 unten")
    prompt: str = Field("", max_length=2000, description="Was außen zu sehen sein soll (englisch); leer = die Szene geht weiter")
    dry: bool = Field(False, description="Nur ausrechnen: Modell, Größe, Ränder und Zeit")


class RestoreImageRequest(BaseModel):
    """Foto restaurieren und einfaerben (seit 0.5.11): Schaeden entfernen, einfaerben, schaerfen --
    in dieser Reihenfolge, jeder Schritt einzeln schaltbar (jobs._restore)."""
    image_asset_id: str = Field(..., description="Das Foto: ein hochgeladenes Bild (POST /api/upload) "
                                                 "oder ein Bild-Asset")
    repair: bool = Field(
        True, description="Schaeden entfernen: Kratzer, Staub, Risse, Flecken, Knicke und Emulsionsschaeden. "
                          "Ein Bearbeitungsmodell (FLUX 3) rechnet das Foto neu; das Ergebnis wird am "
                          "Original ausgerichtet und deckt sich mit ihm")
    repair_mode: Literal["auto", "thorough", "gentle"] = Field(
        "auto", description="auto (Vorgabe): der Upsampler von FLUX 3 sieht das Foto und beantwortet, ob es "
                            "Wasserflecken oder Rissnetze hat; ja -> gruendlich, nein -> schonend (an 21 Testfotos "
                            "20 wie erwartet). thorough (gruendlich) fuer flaechige Alterung (Wasserflecken, "
                            "Craquele, Korn, Ausbleichen): das ganze Bild kommt vom Bearbeitungsmodell; Gesichter "
                            "koennen sich je Seed leicht veraendern, deshalb mehrere Varianten. gentle (schonend) "
                            "fuer einzelne Schaeden auf einem sonst guten Foto (Staub, Kratzer, Risse, "
                            "Lichteinfall): nur die gefundenen Schaeden werden ersetzt, Schaerfe, Gesichter und "
                            "Feinzeichnung bleiben die des Fotos in voller Aufloesung")
    colorize: bool = Field(
        False, description="Einfaerben. Uebernommen wird nur die Farbe des Bearbeitungsmodells; Helligkeit, "
                           "Schaerfe, Gesichter und Aufloesung bleiben die des Fotos (bzw. des restaurierten)")
    sharpen: bool = Field(
        False, description="Zum Schluss mit SeedVR2 schaerfen, entrauschen und vergroessern (Modell der Art "
                           "'upscale' in /api/models)")
    scale: float = Field(2.0, ge=1.0, le=4.0,
                         description="Nur mit sharpen: Vergroesserung gegenueber dem Foto, 1 = gleiche Groesse")
    notes: str = Field(
        "", max_length=2000,
        description="Optional, am besten englisch: Hinweise an das Bearbeitungsmodell, etwa Farben "
                    "('her dress is dark red, the car is dark green') oder was bleiben bzw. weg soll")
    model_id: str | None = Field(
        None, description="Bearbeitungsmodell fuer Schaeden und Farbe (features.references > 0); None = FLUX 3")
    upscale_model_id: str | None = Field(None, description="SeedVR2-Fassung; None = die aktive der Art 'upscale'")
    megapixels: float | None = Field(
        None, ge=0.5, le=4.0, description="Arbeitsgroesse des Bearbeitungsmodells in Megapixeln; "
                                          "None = Vorgabe (jobs.RESTORE_MEGAPIXELS)")
    upsample_prompt: bool | None = Field(
        None, description="Nur FLUX 3: die Anweisung vorher vom Upsampler ausbauen lassen; None = an")
    batch_size: int = Field(1, ge=1, le=4, description="Varianten; beim Restaurieren schwankt die Treue "
                                                       "der Gesichter je Seed, mehrere zur Auswahl lohnen")
    seed: int | None = None
    project_id: str | None = Field(
        None, description="Studio-Projekt (seit 0.5.15): Die Ergebnisse kommen gleich in seinen Ordner "
                          "(assets/Studio/<Name>) statt in den Verlauf, etwa Start- oder Referenzbilder fuer das Projekt")


class FaceFixRequest(BaseModel):
    """Gesicht nachrechnen (seit 28.11.2026, face_fix.py): das Gesicht einer Person in einem Bild oder Video aus einem
    Originalfoto neu malen (FLUX 3), im Video in jedem Bild auf den laufenden Kopf gelegt. Für kleine Gesichter
    (unter ~150 px: Pupillen fehlen) und Gesichter, die vom Original abweichen."""
    asset_id: str = Field(..., description="Bild oder Video mit der Person")
    reference_asset_id: str | None = Field(None, description="Originalfoto der Person (frontal, scharf); None = über die "
                                           "Herkunft gesucht (Person aus einem Foto, Startbild, Standbild)")
    face_index: int = Field(0, ge=0, description="Welches Gesicht (0 = das sicherste); vorerst eins je Auftrag")
    face_from_left: int | None = Field(None, ge=0, le=19, description="Bei mehreren Personen im Bild (seit 1.9.16): das "
                                       "Gesicht von links gezählt, 0 = ganz links; geht vor face_index")
    key_seconds: float | None = Field(None, ge=0.0, description="Video: Zeit des Schlüsselbilds (Vorgabe 0,5 s)")
    drawn: bool | None = Field(None, description="Gezeichnete oder animierte Figur (seit 1.12.1): das Gesicht im Stil des Bildes "
                                                 "statt fotorealistisch; None = an Karte und Prompt erkannt")
    model_id: str | None = Field(None, description="Bearbeitungsmodell; None = FLUX 3")
    seed: int | None = None
    project_id: str | None = Field(None, description="Studio-Projekt: Das Ergebnis kommt in seinen Ordner")
    method: Literal["photo", "video"] = Field(
        "photo", description="photo (Vorgabe): Gesicht aus dem Originalfoto (FLUX 3), im Video ohne Mundbewegung danach. "
                             "video (seit 1.8.7): nur Videos; LTX-2.5 zeichnet den Mund in einem Ausschnitt des Gesichts "
                             "neu, der Ton des Clips führt die Lippen; ohne Foto, auch für Clips mit Sprechen")
    region: Literal["auto", "mouth", "face"] = Field(
        "auto", description="Nur mit method=video: auto = nach Gesichtsgröße (ab 150 px der Mund, darunter das ganze "
                            "Gesicht); mouth = Lippen, Zähne, Mundhöhle ganz neu gezeichnet (seit 1.11.0), alles andere "
                            "bleibt; face = Brauen bis Kinn, sanft nachgerechnet")


class VideoEditRequest(BaseModel):
    """Im Video tauschen (seit 1.8.7, video_edit.py): Kleidung, Objekte oder Aussehen ändern, die Haltung ändern oder
    eine Bewegung übernehmen. FLUX 3 baut das erste Bild um, LTX-2.5 rechnet den Clip daraus neu (bei restyle und motion
    den Posen des Videos folgend); Ergebnis in Größe, Länge und mit Ton des Originals."""
    asset_id: str = Field(..., description="Das Video (bei motion: das Video, dessen Bewegung übernommen wird)")
    mode: Literal["restyle", "pose_edit", "motion"] = Field(
        "restyle", description="restyle = Kleidung/Objekte/Aussehen ändern, Bewegung bleibt; pose_edit = Haltung im "
                               "ersten Bild ändern, Clip daraus neu; motion = Person aus image_asset_id macht die "
                               "Bewegung aus asset_id")
    instruction: str = Field("", max_length=1000, description="restyle, pose_edit: was sich ändert, ein englischer Satz "
                             "(„the man wears a bright yellow raincoat“, „she raises her right hand to wave“)")
    image_asset_id: str | None = Field(None, description="motion: Foto oder Video der Person")
    match_pose: bool = Field(True, description="motion: die Person mit FLUX 3 erst in die erste Pose der Vorlage stellen")
    prompt: str = Field("", max_length=2000, description="Optional: Beschreibung des Clips für LTX-2.5 (sonst der des "
                        "Originals)")
    keep_audio: bool = Field(True, description="Ton des Originals behalten (eingefroren; die Lippen folgen ihm)")
    seed: int | None = None
    project_id: str | None = Field(None, description="Studio-Projekt: Das Ergebnis kommt in seinen Ordner")


class CharacterSheetRequest(BaseModel):
    """Charakterblatt (seit 1.8.5, character_sheet.py): große Nahaufnahme und vier Ansichten einer Figur, als Referenz
    fürs Video (MiniMax H3 Referenz u. a.); die kleinen Gesichter rechnet der Auftrag mit der Nahaufnahme nach."""
    description: str = Field("", description="Wer zu sehen ist: Aussehen, Alter, Herkunft, Haare, Kleidung (Englisch "
                             "wirkt am besten); leer nur mit Foto")
    photo_asset_id: str | None = Field(None, description="Foto der Person als Vorlage fürs Gesicht (frontal, scharf)")
    count: int = Field(2, ge=1, le=4, description="Wie viele Blätter zur Auswahl")
    face_fix: bool = Field(True, description="Kleine Gesichter nachrechnen (Vorgabe; unter ~150 px fehlen Pupillen)")
    model_id: str | None = Field(None, description="Bildmodell mit Referenzen; None = FLUX 3")
    seed: int | None = None
    project_id: str | None = Field(None, description="Studio-Projekt: Die Blätter kommen in seinen Ordner")


class GreenscreenRequest(BaseModel):
    """Startbild aus Greenscreen (seit 1.9.3, greenscreen.py): Aufnahme vor Grün (oder Blau) freistellen, auf einen
    Hintergrund setzen, Licht angleichen. Nur CPU, keine Modelle; am Gesicht rechnet keine KI."""
    source_asset_id: str = Field(..., description="Die Aufnahme vor dem Greenscreen: Bild oder Video")
    time_s: float = Field(0.0, ge=0.0, description="Bei einem Video: das Bild zu dieser Zeit (Startbild, Einstellung)")
    background_asset_id: str | None = Field(None, description="Hintergrund: Bild oder Video (erzeugt oder eigenes); "
                                            "ohne: color")
    color: str = Field("#202226", description="Hintergrundfarbe ohne background_asset_id")
    width: int = Field(0, ge=0, le=4096, description="Bildgröße (0: wie der Hintergrund bzw. die Aufnahme); für "
                       "LTX-2.5 Vielfache von 64, etwa 1088 × 1920")
    height: int = Field(0, ge=0, le=4096)
    key: dict[str, Any] = Field(default_factory=dict, description="Freistellen: color (\"auto\" oder \"#rrggbb\"), "
                                "tolerance, softness, spill, choke (0-1), clean (bool), crop [links, oben, rechts, "
                                "unten] (Anteile)")
    place: dict[str, float] = Field(default_factory=dict, description="Platzierung: scale (1 = Höhe wie in der "
                                    "Aufnahme), x, y (Anteile der Bildbreite/-höhe; unten mittig ist 0, 0)")
    light: float = Field(0.5, ge=0.0, le=1.0, description="Licht und Farbstich des Hintergrunds übernehmen")
    output: Literal["image", "video"] = Field("image", description="image = Startbild (PNG); video = das ganze Video "
                                              "freigestellt, Ton bleibt")
    project_id: str | None = Field(None, description="Studio-Projekt: Ergebnis in dessen Ordner")


class RippleAnchor(BaseModel):
    asset_id: str = Field(..., description="Das bearbeitete Bild (etwa die Greenscreen-Montage dieses Bildes)")
    time_s: float = Field(0.0, ge=0.0, description="Zeit dieses Bildes im Quellvideo")


class RippleRequest(BaseModel):
    """H3 Ripple (seit 1.9.4): bearbeitete Bilder eines Clips auf den ganzen Clip übertragen (MiniMax H3 FL2VA mit
    Pika-Flex- und Ripple-LoRA). Bewegung, Timing und Ton bleiben; die rote H3-Lizenzmarke gilt auch hier."""
    source_asset_id: str = Field(..., description="Das Quellvideo")
    anchors: list[RippleAnchor] = Field(..., min_length=1, max_length=16)
    start_s: float | None = Field(None, ge=0.0, description="Fensteranfang im Quellvideo; ohne: mittig um die Anker")
    duration_s: float = Field(5.0, gt=0.0, le=20.0, description="Länge des Fensters (H3-Raster 17k+5 Bilder bei 24 fps)")
    megapixels: float = Field(1.0, ge=0.1, le=4.0, description="Bildfläche der Rechnung")
    seed: int | None = None
    project_id: str | None = Field(None, description="Studio-Projekt: Ergebnis in dessen Ordner")


class TextRestoreRequest(BaseModel):
    """Produktdruck wiederherstellen (seit 2.12.2026, text_restore.py): den echten Druck eines Produkts aus einer
    scharfen Vorlage zurück auf ein Video legen, in dem das Videomodell ihn zerlaufen ließ (MiniMax H3 beim
    Produktersatz, LTX, Wan). Keine erfundenen Buchstaben, nur CPU, keine Modelle; neues Video neben dem alten."""
    asset_id: str = Field(..., description="Das Video (Ergebnis, Studio-Take oder hochgeladen)")
    reference_asset_id: str = Field(..., description="Scharfes Bild derselben Produktseite, gerade von vorn: Packshot "
                                    "auf schlichtem Grund (geht ohne Maske) oder Foto (dann mask_asset_id)")
    mask_asset_id: str | None = Field(None, description="Maske zur Vorlage (weiß = Etikett mit Druck), gleiche Größe "
                                      "wie die Vorlage; ohne Maske beim Packshot das ganze Produkt")
    soften: float = Field(1.0, ge=0.0, le=1.5, description="1 = der Druck so weich wie der Clip ringsum (natürlich), "
                          "0 = scharf")
    search_boxes: dict[int, list[float]] | None = Field(
        None, description="Suchbereiche, je Einstellung einer: Bildnummer -> [x0, y0, x1, y1] in Pixeln des Videos, "
                          "ein grobes Rechteck um das Produkt, höchstens etwa sechsmal so groß wie das Etikett (für "
                          "kleine Produkte neben einem Gesicht, die die Suche nicht oder falsch findet)")
    replace: Literal["label", "print only", "whole area"] = Field(
        "label", description="label = die ganze Druckfläche (empfohlen: kein Schimmern, keine Kanten); print only = nur "
                             "der Druck mit Flicken drumherum (ältere Art); whole area = die ganze markierte Fläche")
    project_id: str | None = Field(None, description="Studio-Projekt: Das Ergebnis kommt in seinen Ordner. Ohne Angabe "
                                   "liegt es im Ordner des Quellvideos")


class FinalizeVideoRequest(BaseModel):
    """Clip fertig rechnen (finalize.py). Ein Entwurf (seit 1.10.0, draft=true, meta.quality „draft“) wird ab seiner ersten Stufe
    (meta.latent) zum fertigen Clip: dieselbe Bewegung, derselbe Ton. Ein fertiger Clip von MiniMax H3 aus „Bestes Bild“
    (quality=refine, seit 1.9.15) bekommt nur den zweiten Durchgang neu, mit den vollen Stufen von NVIDIAs Refiner: schaerfer, aber
    Mund und Lider bewegen sich weniger. Deshalb kommen Lippen und Augen dann aus dem Clip selbst."""
    asset_id: str = Field(..., description="Der Clip: ein Entwurf oder ein Clip aus „Bestes Bild“ mit meta.latent")
    lips: bool = Field(True, description="Nur fertige MiniMax-Clips: Mund und Augen aus dem Clip uebernehmen (nur CPU, rund 30 s "
                                         "je 5 s). False = alles aus dem neuen Durchgang, etwa ohne Gesicht oder ohne Sprache")
    project_id: str | None = Field(
        None, description="Studio-Projekt: Das Ergebnis kommt in seinen Ordner. Ohne Angabe liegt es im Ordner des Clips")
    ignore_busy_gpu: bool = Field(False, description="Auch rechnen, wenn ein fremdes Programm die GPU belegt")


class UpscaleVideoRequest(BaseModel):
    """Video hochskalieren (seit 0.5.23): RelayVSR verdoppelt Breite und Hoehe eines fertigen Videos, Ton und
    Bildrate bleiben (jobs._video_upscale). Gelesen wird die verlustfreie Kopie, wenn das Video eine hat."""
    asset_id: str = Field(..., description="Das Video: ein Video-Asset oder ein hochgeladenes Video (POST /api/upload)")
    model_id: str | None = Field(None, description="Modell der Art 'video_upscale'; None = das aktive (RelayVSR x2)")
    detail: float = Field(1.0, ge=0.0, le=1.0,
                          description="Wie viel des nachgezeichneten Feindetails bleibt: 1 = alles (Vorgabe, gemessen), "
                                      "0 = nur weich vergroessert")
    seed: int | None = None
    project_id: str | None = Field(
        None, description="Studio-Projekt: Das Ergebnis kommt in seinen Ordner. Ohne Angabe liegt es im Ordner des "
                          "Quellvideos")


class TalkingPhotoRequest(BaseModel):
    """Sprechendes Foto (seit 1.8.0): ein Porträt spricht eine Aufnahme, Lippen, Kopf und Blinzeln passend dazu
    (TalkingHead über audio.cpp, jobs._talking_photo). Ohne audio_asset_id entsteht die Stimme vorher aus text, wie bei
    /api/generate/speech und im selben Auftrag; die Aufnahme kommt dann mit in den Verlauf."""
    image_asset_id: str = Field(..., description="Das Foto: am besten von vorn, ein Gesicht, Mund geschlossen")
    audio_asset_id: str | None = Field(None, description=(
        "Was das Foto spricht: eine Sprecherstimme, eine Tonaufnahme, ein Video mit Ton oder ein Upload; höchstens 30 s"))
    text: str = Field("", max_length=1500, description="Ohne audio_asset_id: was das Foto sagt (Sprecherstimme)")
    voice: str = Field("", max_length=600, description="Stimme in einem Satz, wie bei der Sprecherstimme")
    voice_asset_id: str | None = Field(None, description="Oder die Stimme einer Aufnahme übernehmen (Sprecherstimme)")
    voice_text: str = Field("", max_length=2000, description="Wortgenauer Text der Stimmaufnahme (voice_asset_id)")
    accent: Literal["keep", "remove"] = Field("keep", description=(
        "Mit einer Aufnahme (seit 1.10.1): Akzent oder Dialekt daraus behalten (keep, Vorgabe: klingt wie die Person) oder "
        "entfernen (remove: ihr Stimmklang, Aussprache wie ein Muttersprachler)"))
    language: SpeechLanguage = Field("auto", description="Sprache des Textes")
    speech_model_id: str | None = Field(None, description="Sprecherstimme; None = die aktive")
    model_id: str | None = Field(None, description="Modell der Art 'talking_photo'; None = TalkingHead")
    quality: Literal["full", "fast"] = Field(
        "full", description="full = genauer Renderer (Vorgabe), fast = kleinerer Renderer, rund 2,5-mal so schnell")
    emotion: Literal["neutral", "happy", "sad", "angry", "surprise", "fear", "disgust", "contempt"] | None = Field(
        None, description="Ausdruck; None = wie das Modell es gelernt hat")
    head_motion: float | None = Field(None, ge=0.0, le=2.0, description="Kopfbewegung; None = 1 (wie trainiert)")
    gestures: bool = Field(False, description="Nicken und Kopfneigen aus der Betonung der Aufnahme")
    seed: int | None = None
    project_id: str | None = Field(
        None, description="Studio-Projekt: Das Ergebnis kommt in seinen Ordner. Ohne Angabe liegt es beim Foto")


class SingingRequest(BaseModel):
    """Gesang mit deiner Stimme (seit 1.11.0, singing.py): ein Lied, neu gesungen mit der Stimme einer Aufnahme. Melodie, Text,
    Takt und Begleitung bleiben. Trennen, umwandeln und mischen laufen in einem Auftrag."""
    song_asset_id: str = Field(..., description="Das Lied: Musik, Upload oder ein Video mit Ton")
    voice_asset_id: str = Field(..., description=(
        "Wer singt: eine eigene Stimme (GET /api/voices) oder eine andere Aufnahme; gesprochen reicht, am besten 10 bis 20 s"))
    start_s: float = Field(0.0, ge=0.0, description="Nur ein Abschnitt: Anfang in Sekunden")
    end_s: float | None = Field(None, gt=0.0, description="Ende in Sekunden; None = bis zum Schluss (höchstens 10 Minuten)")
    vocals_only: bool = Field(False, description=(
        "Die Datei ist schon eine reine Gesangsspur ohne Musik: nichts trennen, das Ergebnis hat keine Begleitung"))
    pitch: Literal["auto", "original", "octave_down", "octave_up"] = Field("original", description=(
        "Tonlage: original = wie im Lied (Vorgabe), octave_down und octave_up = eine Oktave tiefer oder höher, auto = die Oktave, "
        "die der Stimme am nächsten liegt. Andere Abstände passen nicht zur Begleitung"))
    quality: Literal["best", "fast"] = Field("best", description=(
        "best = sechs Durchgänge, je Gesangszeile der sauberste (Vorgabe); fast = ein Durchgang zum Anhören"))
    voice_db: float = Field(0.0, ge=-9.0, le=9.0, description="Stimme lauter oder leiser als die Vorgabe (dB)")
    room: float = Field(1.0, ge=0.0, le=2.0, description="Raum und Echo auf der Stimme: 0 = trocken, 1 = Vorgabe")
    stems: bool = Field(False, description="Stimme und Begleitung zusätzlich einzeln ablegen (für den eigenen Schnitt)")
    model_id: str | None = Field(None, description="Modell der Art 'singing'; None = SoulX-Singer")
    project_id: str | None = Field(
        None, description="Studio-Projekt: Das Ergebnis kommt in seinen Ordner. Ohne Angabe liegt es beim Lied")


class VhsAnalyzeRequest(BaseModel):
    asset_id: str = Field(..., description="Das digitalisierte Video (POST /api/upload oder ein Video-Asset)")


class VhsRequest(BaseModel):
    """VHS-Video aufwerten (seit 0.5.16, vhs.py): klassisch (entflechten, beschneiden, entrauschen, Farbe,
    stabilisieren, Ton) und auf Wunsch mit KI (SeedVR2) in Abschnitten. Vorgaben aus POST /api/vhs/analyze."""
    asset_id: str = Field(..., description="Das digitalisierte Video")
    preview: bool = Field(False, description="Nur ein Abschnitt (duration, Vorgabe 10 s) ab start, dazu derselbe "
                                             "Abschnitt nur entflochten zum Vergleich (meta.vhs_before)")
    start: float = Field(0.0, ge=0.0, description="Beginn in Sekunden")
    duration: float | None = Field(None, gt=0.0, description="Laenge in Sekunden; None = bis zum Ende")
    deinterlace: Literal["auto", "double", "single", "off"] = Field(
        "auto", description="double = jedes Halbbild ein Bild (50 bzw. 60 Bilder/s, fluessig wie das Original), "
                            "single = 25 bzw. 30 Bilder/s, halbe Rechenzeit fuer die KI; auto nach der Analyse")
    parity: Literal["auto", "tff", "bff"] = Field("auto", description="Halbbild-Reihenfolge; auto nach der Analyse")
    crop: list[int] | None = Field(None, min_length=4, max_length=4,
                                   description="[links, oben, rechts, unten] in Pixeln der Quelle; None = Vorschlag "
                                               "der Analyse (Kopfumschalt-Stoerung unten, schwarze Raender)")
    aspect: Literal["auto", "source", "4:3", "16:9"] = Field(
        "auto", description="Seitenverhaeltnis des Ergebnisses: source = wie die Datei (bzw. der Ausschnitt), 4:3 = eine "
                            "vom Wandler auf 16:9 gezogene Aufnahme entzerren, 16:9 = anamorph; auto nach der Analyse")
    denoise: Literal["off", "light", "medium", "strong"] = Field(
        "light", description="light: zeitlich, staerker in der Farbe (schnell); medium: dazu FFT (rund 50 Bilder/s); "
                             "strong: Non-local Means (rund 20 Bilder/s)")
    chroma_denoise: bool | Literal["off", "clean", "strong"] = Field(False, description="Farbflecken mindern: clean (auch true) = die Farbe zeitlich nur dort glaetten, wo die "
                                                    "Helligkeit ruht (kein Nachziehen), und per Guided Filter an die "
                                                    "Helligkeitskanten legen, rund 35 Bilder/s in 960 x 720; strong = der Filter vom "
                                                    "28.10. nachmittags (15 Bilder + chromanr), glaetter, zieht in Bewegung nach")
    deblock: bool = Field(False, description="Blockkanten der Kompression glaetten (deblock, im Raster der Aufnahme); "
                                             "Vorschlag der Analyse, wenn blocky")
    sharpen: Literal["off", "light", "medium", "strong"] = Field(
        "off", description="Nachschaerfen ohne KI (unsharp, stark mit CAS), nur Helligkeit, nach dem Entrauschen; "
                           "erfindet nichts dazu, anders als die KI")
    chroma_shift: int = Field(0, ge=-8, le=8, description="Farbversatz in Pixeln waagerecht ausgleichen")
    levels: bool = Field(False, description="Helligkeit und Kontrast automatisch strecken")
    deflicker: bool = Field(False, description="Helligkeitsflackern mindern")
    stabilize: bool = Field(False, description="Verwackeln mindern (deshake, rund 90 Bilder/s)")
    smooth: bool = Field(False, description="Takt glaetten: Aufnahmen, die ein 50-Hz-Band mit 30 Bildern/s aufnehmen "
                                            "(Analyse cadence.kind = 50to30), mit RIFE-Zwischenbildern auf 50 Bilder/s; "
                                            "braucht rife-4.26 (Art 'interpolate') und laeuft in der GPU-Warteschlange")
    ai: bool = Field(False, description="Mit SeedVR2 aufbessern (Modellart 'upscale'); rund 1,2 s je Bild in 720p, "
                                        "2 s in 1080p auf einer RTX 5060 Ti")
    ai_size: Literal["720", "1080", "original"] = Field("720", description="Zielhoehe der KI im Seitenverhaeltnis")
    upscale_model_id: str | None = Field(None, description="SeedVR2-Fassung; None = 7B, wenn installiert")
    frames_per_chunk: int = Field(1, ge=1, le=97, description="Bilder je SeedVR2-Stueck (4n+1); 1 = Einzelbild")
    audio_denoise: bool = Field(True, description="Bandrauschen im Ton mindern (afftdn)")
    loudnorm: bool = Field(True, description="Ton auf -16 LUFS bringen, Grenze -1 dBFS")
    codec: Literal["h264", "hevc"] = Field("h264", description="Kodierung des Ergebnisses (NVENC, sonst Software)")
    seed: int | None = None
    project_id: str | None = Field(None, description="Studio-Projekt: Ergebnis gleich in seinen Ordner")


ExpandTarget = Literal["image", "video", "video_sound", "video_multishot", "video_start", "scene", "scene_silent", "sfx",
                       "music", "music_sa3", "3d", "translate", "storyboard", "outline", "social", "minimax", "describe", "style"]


class CastDraftRequest(BaseModel):
    """Prompt für das Hauptbild einer Figur, bevor es die Karte gibt (seit 1.9.16, Entwürfe des Assistenten)."""
    kind: Literal["person", "vehicle", "prop", "group"] = "person"
    facts: dict[str, Any] = Field(default_factory=dict, description="Angaben der Karte (seit 1.10.0), etwa {gender, age}; "
                                                                    "Felder je Art: GET /api/studio/cast → facts")
    description: str = Field("", max_length=4000, description="Aussehen, englisch; mit Foto freiwillig")
    style: str = Field("", max_length=40, description="Stil aus GET /api/studio/cast (styles[].id), leer = Studiofoto")
    style_text: str = Field("", max_length=2000, description="Stil in eigenen Worten: ergänzt style oder ist der Stil")
    photo: bool = Field(False, description="Ein Foto der Figur geht als erstes Bild mit")


class ScenarioPlanRequest(BaseModel):
    """Langes Video aus einem Szenario (seit 1.6.0, scenario.py): Handlung und Länge -> Einstellungen von 3 bis 5 s."""
    scenario: str = Field(..., min_length=10, max_length=20000, description="Die ganze Handlung, in jeder Sprache")
    seconds: float = Field(60.0, ge=3.0, le=300.0, description="Gewünschte Länge des Films in Sekunden")
    style: str = Field("", max_length=3000, description="Bildstil und Licht für jede Einstellung (englisch), leer = offen")
    character: str = Field("", max_length=600, description="Aussehen der Hauptfigur, gleich in jeder Einstellung")


class WizardScenesRequest(BaseModel):
    """Szenen vorschlagen (seit 1.12.1, wizard.py): Idee -> je Szene Ausschnitt, Handlung und Satz zum Ändern."""
    idea: str = Field(..., min_length=3, max_length=4000, description="Worum es geht, in jeder Sprache; in ihr kommen auch die Szenen")
    scenes: list[dict[str, Any]] = Field(default_factory=list, max_length=48, description="Je Szene {framing, seconds, hint}: Vorgabe des "
                                         "Ausschnitts, Länge und wofür sie da ist; ihre Anzahl ist die Anzahl der Vorschläge")
    lines: Literal["none", "narration", "lipsync"] = Field("none", description="Gesprochenes: nichts, Sprecher aus dem Off, Figur im Bild")
    chain: bool = Field(False, description="Eine durchgehende Einstellung: Jede Szene setzt die davor fort")
    place: str = Field("", max_length=600, description="Ort für alle Szenen")
    mood: str = Field("", max_length=200, description="Stimmung in einem Wort oder Satz")
    people: str = Field("", max_length=3000, description="Je Zeile eine Figur, „Name: Aussehen“")
    note: str = Field("", max_length=600, description="Was für diesen Weg außerdem gilt (Produkt, Musikvideo)")
    again: int = Field(0, ge=0, le=99, description="Wie oft schon vorgeschlagen wurde; ab 1 kommt ein anderer Vorschlag")


class ExpandPromptRequest(BaseModel):
    prompt: str = Field(..., min_length=1, description="Knapper Prompt, der ausgebaut werden soll")
    target: ExpandTarget = Field(
        "image",
        description="Wofuer: image (Bildbeschreibung), video (Wan, LTX-Video), video_sound "
                    "(LTX-2.5, mit Ton), video_multishot (LTX-2.5, 2-4 Einstellungen mit Schnitten "
                    "und Ton), video_start (nur Bewegung, liest das Startbild in "
                    "reference_asset_ids mit), scene (seit 1.9.16, Studio: ein Text fuer Startbild und Clip, erst was zu "
                    "sehen ist, dann Then ..., The camera ..., Sound: ...), scene_silent (dasselbe ohne Ton), sfx (Stable Audio), music (wie music_sa3), "
                    "3d (Bild fuer ein Mesh: ein Objekt, kein Boden, kein Schatten), minimax (MiniMax H3: drei Felder "
                    "im Format von MiniMax, Sprecher (S1), Gesprochenes in <d>[Sprache] ...</d>; liest das Startbild "
                    "und ein Endbild in reference_asset_ids mit), describe (seit 1.9.16: das Motiv des Fotos in "
                    "reference_asset_ids beschreiben, prompt nennt es: the person, the vehicle, the object), style (den "
                    "Zeichenstil eines Bilds beschreiben, prompt beliebig)",
    )
    style: str = Field("", max_length=2000, description="Stil, der spaeter vor den Prompt kommt (seit 1.9.16, Studio): Der "
                       "ausgebaute Text passt dazu und wiederholt ihn nicht")
    people: str = Field("", max_length=1500, description="Nur scene: Karten der Szene, deren Aussehen ihre Bilder zeigen, "
                        "z. B. „Ben = a boy around seven; Lena = a girl around six“. Der Text nennt sie the boy, the girl "
                        "und beschreibt sie nicht")
    width: int = Field(1024, ge=256, le=6272, multiple_of=8,  # wie GenerateImageRequest (MiniMax-H3-Image bis 6272)
                       description="Geplantes Format -- der Upsampler richtet den Bildaufbau danach")
    height: int = Field(1024, ge=256, le=6272, multiple_of=8)
    reference_asset_ids: list[str] = Field(
        default_factory=list, max_length=16,
        description="Optional: Bilder, die der Upsampler mitliest, hoechstens die ersten 10 (Bearbeiten mit FLUX 3, "
                    "Startbild bei video_start, Startbild und Endbild bei minimax)",
    )


class ExpandPromptResult(BaseModel):
    prompt: str = Field(..., description="Der eingegebene Prompt")
    expanded: str = Field(..., description="Der ausgebaute Prompt, fuer jedes Modell des Ziels")
    seconds: float = Field(..., description="Dauer inklusive Warten auf die GPU")
    facts: dict[str, Any] = Field(default_factory=dict, description="Ziel describe: Geschlecht und Alter, die im Text stehen "
                                                                    "(für die Angaben der Charakterkarte, seit 1.10.0)")


class ProblemReportRequest(BaseModel):
    description: str = Field("", max_length=4000, description="Kurze Fehlerbeschreibung des Nutzers")


class ProblemReportSummary(BaseModel):
    version: str
    os: str
    graphics: str
    driver: str
    torch: str = "?"
    last_error: str | None = None
    time: str


class ProblemReport(BaseModel):
    filename: str = Field(..., description="Vorschlag fuer den Dateinamen, nvai-report-<Zeit>.txt")
    text: str = Field(..., description="Der anonymisierte Bericht")
    created_at: float
    summary: ProblemReportSummary
    issues_url: str = Field(..., description="Wo neue Issues angelegt werden (GitHub)")


# ------------------------------------------------------------ Ergebnis

class Generate3DRequest(BaseModel):
    image_asset_id: str = Field(..., description="Asset-ID des Quellbilds (Bild oder Upload)")
    model_id: str | None = None
    steps: int = Field(50, ge=1, le=200, description="Nur TripoSG")
    guidance: float = Field(7.0, ge=0.0, le=20.0, description="Nur TripoSG")
    seed: int | None = None
    faces: int = Field(
        -1, description="Zielanzahl Faces nach Reduktion; -1 = volles Mesh (nur TripoSG)"
    )
    remove_background: bool = Field(
        True, description="Hintergrund automatisch freistellen, wenn kein Alphakanal da ist"
    )
    project_front: bool = Field(
        False, description="Vorderseite aus dem Bild: das freigestellte Quellbild auf die zur Kamera "
                           "zeigenden, sichtbaren Flaechen projizieren, damit Schrift lesbar bleibt "
                           "(seit 0.5.10). Der Rest bekommt Farben aus dem weichgezeichneten Bild "
                           "(TripoSG) bzw. behaelt seine Textur (TRELLIS.2)"
    )
    # Nur TRELLIS.2
    resolution: int = Field(
        512, description="Voxel-Aufloesung. 1024 braucht deutlich mehr als 16 GB VRAM."
    )
    texture_size: int = Field(2048, ge=512, le=4096, description="Nur TRELLIS.2: Texturaufloesung")
    background_mode: Literal["birefnet", "flood", "alpha"] = Field(
        "birefnet",
        description="Wie TRELLIS.2 freistellt. birefnet = Segmentierungsmodell (sauberste "
                    "Kanten, verhindert Hintergrund-Artefakte im Mesh); flood = schneller "
                    "Randfarben-Fuellalgorithmus; alpha = Bild bringt Alphakanal mit. TripoSG "
                    "stellt immer per Flood-Fill frei (alpha behaelt den eigenen Alphakanal).",
    )
    clean_specks: bool = Field(
        True,
        description="Nur TRELLIS.2: die schwarzen Nadeln entfernen. Verworfen werden "
                    "kleine UND langgestreckte Teilkoerper; kompakte Kleinteile wie "
                    "Augen oder Beschlaege bleiben erhalten.",
    )
    speck_ratio: float = Field(
        0.02, ge=0.0, le=0.5,
        description="Ab welchem Flaechenanteil der groessten Komponente ein Teil als "
                    "'klein' gilt. Groesser = aggressiver.",
    )


class Job(BaseModel):
    id: str
    kind: JobKind
    status: JobStatus
    progress: float = 0.0
    stage: str = ""
    params: dict[str, Any] = {}
    asset_ids: list[str] = []
    error: str | None = None
    created_at: float
    started_at: float | None = None
    finished_at: float | None = None
    # Seit 1.6.0: von einem Absturz, Stromausfall oder Neustart unterbrochen (bis fortgesetzt oder verworfen)
    interrupted: bool = False
    # Seit 1.6.0, nur in Antworten: Fortsetzen oder neu starten? {"retry": bool, "stages": [...], "last": "s1",
    # "label": "1/2", "at": Zeit} (jobs.resume_state)
    resume: dict[str, Any] | None = None


class Asset(BaseModel):
    id: str
    job_id: str | None
    kind: AssetKind
    filename: str  # relativ zum Asset-Ordner; seit 0.5.15 auch in einem Unterordner (Studio/<Projekt>/…)
    folder: str = ""  # der Unterordner, '' = oberste Ebene (Verlauf)
    url: str
    thumb_url: str | None = None
    prompt: str = ""
    model_id: str = ""
    meta: dict[str, Any] = {}
    created_at: float
    missing: bool = False  # in Listen: Die Datei gibt es nicht mehr (im Explorer gelöscht oder verschoben, seit 1.9.16)


# -------------------------------------------------------------- Modelle

class ModelFile(BaseModel):
    repo: str
    file: str
    target: str
    installed: bool = False
    local_path: str | None = None
    size_gb: float | None = None
    # Name der Zusatzfunktion, die diese Datei freischaltet (z. B. "dfr"); None = Pflichtdatei
    optional: str | None = None


class ModelInfo(BaseModel):
    id: str
    name: str
    kind: ModelKind
    family: str
    workflow: str | None = None
    files: list[ModelFile] = []
    size_gb: float
    vram_gb: float = 0
    license: str
    commercial_ok: bool
    # Mitgeladene Teile mit eigener Herkunft (seit 1.8.3, components.py): je Teil part, part_label, name, license,
    # commercial (true, false oder "region"), url, note, optional, differs (Lizenz weicht von der des Modells ab)
    components: list[dict[str, Any]] = []
    # Gesetzt, wenn vor dem Einsatz etwas zu beachten ist (z. B. Lizenzausschluss).
    # Das Frontend zeigt den Text als rotes Ausrufezeichen am Modell.
    warning: str = ""
    # Harte Lizenzgrenze (ganze Länder ausgeschlossen): kurzer Text als rote Marke am Modell, die Warnung steht dann
    # immer sichtbar daneben; output_badge markiert jedes Ergebnis des Modells im Verlauf und im Studio. Leer = keine.
    license_badge: str = ""
    output_badge: str = ""
    # Der Nutzer hat eine eigene Genehmigung für diese Lizenz bestätigt (Haken unter „Modelle“): Warnung und rote
    # Marken entfallen. Nur bei Modellen mit license_badge.
    license_confirmed: bool = False
    best_for: str = ""
    description: str = ""
    pros: list[str] = []
    cons: list[str] = []
    # Name der Remote-GPU, auf der dieses Modell gerade rechnet (seit 1.12.0); leer = dieser PC. installed meint dann sie.
    remote: str = ""
    # Fehlt es dort, liegt aber in einer anderen Fassung bereit (INT8 statt NVFP4, seit 1.12.1): deren Kennung. Szenen und
    # Aufträge, die dieses Modell nennen, rechnen damit (registry.version_there).
    instead: str = ""
    installed: bool = False
    partially_installed: bool = False
    disk_gb: float = 0
    runnable: bool = False
    favorite: bool = False
    # Passt das Modell auf die erkannte Karte? "ja" | "knapp" | "nein" | "unklar"
    fits_vram: str = "unklar"
    # Fuer diese Kartengeneration empfohlen (RTX 50: NVFP4, sonst INT8) -- registry.gpu_advice
    recommended: bool = False
    # Hinweis, wenn das Format auf dieser Karte nicht in Hardware rechnet; sonst leer
    gpu_note: str = ""
    # Rechnet das Modell auf dieser Karte ueberhaupt (seit 0.5.35)? Nein etwa auf Karten ohne CUDA/ROCm fuer alles, was
    # nicht ueber Vulkan oder den Prozessor geht, und fuer 3D auf AMD. Die Modellseite blendet es mit „Nur kompatible
    # anzeigen“ aus, Generieren bietet es nicht an.
    usable: bool = True
    # Rang je Zweck (catalog.PREFERRED: image, start_images, video, music, sfx, speech, 3d, photo), je kleiner, desto eher
    # nimmt NVAI-open das Modell von selbst; auto_for = die Zwecke, für die es das überhaupt tut (registry.set_ranks, seit
    # 1.9.16). Die Oberfläche sortiert danach, statt eine eigene Liste zu führen.
    rank: dict[str, int] = {}
    auto_for: list[str] = []
    # Zensiert oder nicht (Bild und Video): "uncensored" | "partial" | "censored", None = unbekannt.
    # Mit Beleg und Quelle -- siehe content.py
    content: str | None = None
    content_note: str = ""
    content_source: str = ""
    # Was das Modell beim Generieren kann und wie man es anspricht -- Grundlage fuer die
    # Bedienelemente im Frontend und fuer Claude ueber list_models. Siehe
    # registry.features_for.
    features: dict[str, Any] = {}
    # Generatoren: welche LoRA-Basen sie nehmen (leer = keine). LoRAs: ihre Basis steht in
    # family, dazu Trigger-Woerter und die Quelle.
    lora_bases: list[str] = []
    trigger: str = ""
    source_url: str = ""
    # Hugging-Face-Repos des Modells, deren Lizenz erst angenommen werden muss (catalog.GATED_REPOS), und je Repo,
    # ob der hinterlegte Token Zugriff hat: "granted" | "missing" | "no_token" | "unknown".
    gated_repos: list[str] = []
    gated_access: dict[str, str] = {}
    # Seit 0.5.24: Eintrag des Nutzer-Katalogs (Suche, Civitai, vom Rechner hinzugefuegt); bei LoRAs laesst sich
    # die Zuordnung mit PUT /api/loras/{id} aendern. uploaded: die Datei kam vom Rechner (kein Download moeglich).
    custom: bool = False
    uploaded: bool = False
    # Eigene Datei auf diesem PC (seit 1.15.0, own_models): bleibt an ihrem Platz, Löschen nimmt nur den Eintrag heraus
    local: bool = False
    # Eigenes Modell: Katalogmodell, dessen Text-Encoder, VAE, Ablauf und Einstellungen es nutzt
    based_on: str | None = None
    # Selbst trainiert im Bereich „LoRA erstellen/Bearbeiten“ (seit 0.5.29): Lauf, Zwischenstand, Epoche, Bilder,
    # Datensatz, Einstellungen
    trained: dict[str, Any] | None = None
    # LoRAs fuer Wan 14B: an welchen Experten sie gehen ("high", "low", "both"); bei anderen Basen leer
    expert: str = ""


class LoraCheck(BaseModel):
    """Pruefung einer LoRA-Datei vor dem Hochladen (POST /api/loras/inspect), aus ihrem safetensors-Kopf."""
    ok: bool = Field(description="LoRA mit erkannter Basis, fuer die es ein Modell im Katalog gibt")
    lora: bool = Field(description="ueberhaupt eine LoRA")
    family: str | None = Field(None, description="am Kopf erkannte LoRA-Basis; None = nicht erkannt")
    suggested: str | None = Field(None, description="erkannte Basis oder Vorschlag aus den Metadaten der Datei")
    catalog: list[str] = Field([], description="Katalogmodelle, die LoRAs dieser Basis nehmen")
    verdict: str = ""
    trigger: str = Field("", description="Trigger-Woerter aus den Metadaten der Datei")
    expert: str | None = Field(None, description='Wan 2.2 A14B: "high"/"low" laut Dateiname')
    name: str = Field("", description="Vorschlag fuer den Anzeigenamen (der Dateiname ohne Endung)")


class LoraUpdate(BaseModel):
    """Zuordnung einer LoRA aus dem Nutzer-Katalog aendern (PUT /api/loras/{id}); None laesst ein Feld, wie es ist."""
    family: str | None = Field(None, description="LoRA-Basis (welche Modelle sie nehmen), siehe lora_bases der Modelle")
    trigger: str | None = None
    name: str | None = None
    expert: str | None = Field(None, description='Wan 2.2 A14B: "high", "low", "both"; "" = nach dem Dateinamen')


class LoraUploadResult(BaseModel):
    model: ModelInfo
    existing: bool = Field(False, description="dieselbe Datei war schon da; sie bekam nur die neuen Angaben")
    warning: str = Field("", description="Zuordnung weicht vom Dateikopf ab")


class DownloadRequest(BaseModel):
    model_id: str | None = Field(None, description="Eintrag aus dem Katalog")
    server_id: str | None = Field(None, description="Remote-GPU, auf die geladen wird, auch wenn gerade dieser PC rechnet "
                                                    "(seit 1.12.0). Leer = der Rechner, der gerade rechnet")
    repo: str | None = Field(None, description="Freies HF-Repo, falls nicht im Katalog")
    file: str | None = None
    target: str = "checkpoints"
    kind: ModelKind = "image"
    family: str = "sdxl"
    workflow: str | None = "sdxl"
    # Aus der Pruefung (GET /api/models/inspect), damit der Katalog sie zeigt
    license: str | None = None
    size_gb: float | None = None
    # LoRAs: Trigger-Woerter und Herkunft (Hugging Face oder Civitai)
    trigger: str = ""
    source_url: str | None = None
    url: str | None = Field(None, description="Direkter Download (Civitai) statt repo+file")
    # Diffusionsmodell eines Repos mit den Teilen eines Katalogmodells (seit 1.15.0, aus GET /api/models/inspect)
    based_on: str | None = Field(None, description="Katalogmodell mit demselben Aufbau: stellt Text-Encoder, VAE und Ablauf")
    second: str | None = Field(None, description="Zweite Datei desselben Repos (Wan 2.2 A14B: der andere Experte)")
    clean: bool = Field(
        False, description="Alten/unvollstaendigen Stand vorher loeschen und frisch laden"
    )


class OwnModelRequest(BaseModel):
    path: str = Field(description="Datei oder Ordner auf diesem PC, vollständiger Pfad")


class TrashRequest(BaseModel):
    ids: list[str] | None = Field(None, description="Asset-IDs aus GET /api/trash; ohne alle")


class DeleteResult(BaseModel):
    model_id: str
    removed: list[str] = []
    freed_gb: float = 0
    failed: list[str] = []


class VersionInfo(BaseModel):
    """GET /api/version -- ohne Token abrufbar."""
    name: str
    version: str
    api: int = Field(description="Vertragsversion; steigt nur bei brechenden Aenderungen")
    features: list[str] = Field(
        description="Anfragefelder, die dieser Server kennt: mask, references, upsampler ..."
    )
    comfyui: str | None = Field(None, description="Installierte ComfyUI-Version")
    auth: Literal["token", "local"] = Field(
        description="token: andere Geraete brauchen X-NVAI-Token; local: nur dieser Rechner"
    )
    authorized: bool = Field(description="Kaeme diese Anfrage mit ihrem Token durch?")
    instance: str = Field(
        "", description="Kennung dieser Installation (Hash des Programmordners). Der Starter "
                        "erkennt daran, ob das NVAI-open auf dem Port sein eigenes ist."
    )
    ui: dict[str, bool] = Field(
        default_factory=dict,
        description="Bereiche der Oberfläche, die nur auf Wunsch erscheinen (seit 0.5.42): vhs = Reiter VHS",
    )
