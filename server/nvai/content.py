"""Zensiert oder unzensiert? Einstufung der Bild- und Videomodelle im Katalog.

  uncensored  Hersteller oder Modellkarte sagen ausdruecklich: ohne Inhaltsfilter trainiert,
              bzw. ein Feintuning, das genau dafuer gemacht ist.
  partial     Trainingsdaten teilweise gefiltert, das Modell erzeugt nach Herstellerangaben
              oder vielfach belegt trotzdem Nacktheit.
  censored    Trainingsdaten fuer NSFW gefiltert oder Sicherheitsfilter laut Hersteller;
              Nacktheit und explizite Inhalte werden unterdrueckt.
  (fehlt)     unbekannt -- lieber keine Angabe als eine geratene.

Jeder Eintrag nennt seinen Beleg (deutsch, englisch) und die Quelle. Neue Modelle nur mit
Beleg eintragen; im Zweifel weglassen, dann zeigt die Oberflaeche "unbekannt".
"""
from __future__ import annotations

from typing import Any

from .i18n import t

LEVELS = ("uncensored", "partial", "censored")

_BFL = ("Black Forest Labs filtert laut seinen Modellkarten (FLUX.1 Kontext, FLUX.2) die Trainingsdaten auf "
        "NSFW; für dieses Modell selbst steht es nicht ausdrücklich da.",
        "Black Forest Labs filters training data for NSFW according to its model cards (FLUX.1 Kontext, "
        "FLUX.2); this model's own card does not say so explicitly.",
        "https://huggingface.co/black-forest-labs/FLUX.2-klein-4B")
_FLUX3 = ("Black Forest Labs filtert die Trainingsdaten laut früheren Modellkarten (FLUX.1 Kontext, FLUX.2) auf NSFW. In "
          "einem öffentlichen Test zeigte das unveränderte FLUX 3 Klein Nacktheit (Kunst, Strand, Aktzeichnen) trotzdem in "
          "8 von 10 Fällen.",
          "Black Forest Labs filters training data for NSFW according to earlier model cards (FLUX.1 Kontext, FLUX.2). In a "
          "public test, the unmodified FLUX 3 Klein still drew nudity (art, beach, life drawing) in 8 of 10 cases.",
          "https://huggingface.co/AtomicChat/FLUX-3-Image-Klein-GGUF#content-filtering")
_CHROMA = ("Laut Hersteller ohne Sicherheitsfilter trainiert („fully uncensored“), kann explizite Inhalte erzeugen.",
           "Trained without a safety filter according to the maker (\"fully uncensored\"); can generate explicit "
           "content.",
           "https://huggingface.co/lodestones/Chroma")
_QWEN = ("Der technische Bericht zu Qwen-Image nennt einen NSFW-Filter in der Datenaufbereitung; für 2512 gibt es "
         "keine eigene Angabe, es ist dieselbe Modelllinie.",
         "The Qwen-Image technical report lists an NSFW filter in data preparation; there is no separate "
         "statement for 2512, which is the same model line.",
         "https://arxiv.org/pdf/2508.02324")
_KREA2 = ("Laut Modellkarte wurden die Trainingsdaten vor dem Training auf schädliche Inhalte gefiltert und das "
          "Modell gezielt gegen sexuell explizite Inhalte nachtrainiert.",
          "According to the model card, training data was filtered for harmful content before training and the "
          "model was fine-tuned against sexually explicit content.",
          "https://huggingface.co/krea/Krea-2-Turbo")
_ZIMAGE = ("Die Datenaufbereitung vergibt NSFW-Werte (ohne genannte Schwelle); das Modell erzeugt laut vielen "
           "Berichten trotzdem Nacktheit.",
           "Data preparation assigns NSFW scores (no threshold given); according to many reports the model still "
           "produces nudity.",
           "https://arxiv.org/html/2511.22699")
_WAN = ("Der Wan-Bericht nennt eine Filterung nach NSFW-Werten in allen Trainingsdaten; teilweise Nacktheit kommt "
        "laut Nutzerberichten trotzdem durch.",
        "The Wan report describes filtering by NSFW scores in all training data; according to user reports some "
        "nudity still comes through.",
        "https://arxiv.org/html/2503.20314")
_MOSS = ("Laut technischem Bericht über Doppelte und KI-Bilder hinaus kein eigener Filter; einzelne Quellen waren schon "
         "vorher auf NSFW geprüft (ReLAION).",
         "According to the technical report no filtering of its own beyond duplicates and AI images; some sources had "
         "already been checked for NSFW (ReLAION).",
         "https://arxiv.org/html/2610.23374")
_KROMOSS = ("Die Modellkarte sagt nichts dazu; laut Nutzern in der Diskussion erzeugt es Nacktheit, deutlich weniger als "
            "Chroma. Das Grundmodell MOSS-Image ist ohne eigenen Inhaltsfilter trainiert.",
            "The model card does not address it; according to users in the discussion it produces nudity, far less than "
            "Chroma. The base model MOSS-Image was trained without a content filter of its own.",
            "https://huggingface.co/lodestones/Kromoss/discussions/14")

# id -> (Einstufung, Beleg deutsch, Beleg englisch, Quelle). Stand der Recherche: 2026-10-21.
# Fassungen desselben Modells nachgetragen und MOSS-Image: 2026-12-23.
CONTENT: dict[str, tuple[str, str, str, str]] = {
    "sdxl-base": ("partial",
                  "Stability nutzt nach eigener Aussage eine gefilterte Teilmenge von LAION-5B; schwache Nacktheit "
                  "ist möglich.",
                  "Stability says it uses a filtered subset of LAION-5B; weak nudity is possible.",
                  "https://decrypt.co/210461/stability-ai-stable-diffusion-laion-csam"),
    "illustrious-xl": ("uncensored",
                       "Auf dem vollständigen Danbooru-2023-Datensatz trainiert; eine eigene, „minimal "
                       "abgesicherte“ Variante gibt es getrennt.",
                       "Trained on the full Danbooru 2023 dataset; a separate \"minimally safety controlled\" "
                       "variant exists.",
                       "https://huggingface.co/OnomaAIResearch/Illustrious-xl-early-release-v0"),
    "noobai-xl-v1.1": ("uncensored",
                       "Auf den vollständigen Danbooru- und e621-Datensätzen trainiert; das Repo ist als "
                       "„Not-For-All-Audiences“ markiert.",
                       "Trained on the full Danbooru and e621 datasets; the repo is labelled "
                       "\"Not-For-All-Audiences\".",
                       "https://huggingface.co/Laxhar/noobai-XL-1.1"),
    "pony-v6-xl": ("uncensored",
                   "Trainingsdaten etwa zu gleichen Teilen sicher, fragwürdig und explizit; entfernt wurden nur "
                   "explizite Inhalte mit Minderjährigen.",
                   "Training data roughly equal parts safe, questionable and explicit; only explicit content "
                   "involving minors was removed.",
                   "https://civitai.com/models/257749/pony-diffusion-v6-xl"),
    "chroma1-hd-fp8": ("uncensored", *_CHROMA),
    "chroma1-hd": ("uncensored", *_CHROMA),
    "flux1-schnell-fp8": ("censored", *_BFL),
    "flux3-klein-nvfp4": ("partial", *_FLUX3),
    "flux3-klein-int8": ("partial", *_FLUX3),
    "flux3-klein-base-nvfp4": ("partial", *_FLUX3),
    "flux3-klein-bf16": ("partial", *_FLUX3),
    "flux3-klein-gguf": ("partial", *_FLUX3),
    "flux2-klein-4b-gguf": ("censored", *_BFL),
    "qwen-image-2512-nvfp4": ("censored", *_QWEN),
    "qwen-image-2512-lightning": ("censored", *_QWEN),
    "qwen-image-2512-int8": ("censored", *_QWEN),
    "qwen-image-2512-fp8": ("censored", *_QWEN),
    "krea2-turbo-nvfp4": ("censored", *_KREA2),
    "krea2-turbo-int8": ("censored", *_KREA2),
    "krea2-turbo-fp8": ("censored", *_KREA2),
    "moss-image-sft-int8": ("partial", *_MOSS),
    "moss-image-sft-bf16": ("partial", *_MOSS),
    "kromoss-int8": ("partial", *_KROMOSS),
    "kromoss-bf16": ("partial", *_KROMOSS),
    "realvisxl-v5": ("partial",
                     "Laut Hersteller erzeugt es „sfw and nsfw images“; das Grundmodell SDXL ist mit gefilterten Daten "
                     "trainiert.",
                     "According to the maker it can produce \"sfw and nsfw images\"; the base model SDXL was trained on "
                     "filtered data.",
                     "https://huggingface.co/SG161222/RealVisXL_V5.0"),
    "z-image": ("partial", *_ZIMAGE),
    "z-image-int8": ("partial", *_ZIMAGE),
    "zimage-turbo-gguf": ("partial", *_ZIMAGE),
    "wan21-t2v-1.3b": ("partial", *_WAN),
    "wan21-i2v-480p-14b": ("partial", *_WAN),
    "wan22-ti2v-5b": ("partial", *_WAN),
    "wan22-ti2v-5b-gguf": ("partial", *_WAN),
    "wan21-vace-1.3b": ("partial", *_WAN),
    "wan22-i2v-a14b": ("partial", *_WAN),
    "wan22-t2v-a14b": ("partial", *_WAN),
    "wan22-i2v-a14b-fp16": ("partial", *_WAN),
    "wan22-t2v-a14b-fp16": ("partial", *_WAN),
    # Phr00t Rapid AIO Mega (30.11.2026): die normale Mischung ohne NSFW-LoRAs wie Wan, die NSFW-Fassung laut Karte
    "wan22-rapid-mega-v12": ("partial", *_WAN),
    "wan22-rapid-mega-v12-nsfw": ("uncensored",
                                  "Laut Modellkarte mit mehreren NSFW-LoRAs für Wan 2.1 und 2.2 gemischt, gedacht für "
                                  "explizite Inhalte.",
                                  "According to the model card merged with several NSFW LoRAs for Wan 2.1 and 2.2, "
                                  "meant for explicit content.",
                                  "https://huggingface.co/Phr00t/WAN2.2-14B-Rapid-AllInOne"),
    "mochi-1-preview-fp8": ("censored",
                            "Laut Modellkarte wurden Schritte unternommen, um NSFW-Inhalte zu begrenzen.",
                            "According to the model card, steps have been taken to limit NSFW content.",
                            "https://web.archive.org/web/20261123110712/https://huggingface.co/genmo/mochi-1-preview"),
    # Ohne verlaessliche Angabe (bewusst nicht eingetragen): Juggernaut XL v9, Qwen-Image 2.1,
    # LongCat-Image, LTX-Video 0.9.5, LTX-2.3, Kandinsky 5.0 Video Lite.
}


def lookup(model_id: str) -> dict[str, Any]:
    """Felder fuer ModelInfo: content, content_note, content_source."""
    entry = CONTENT.get(model_id)
    if not entry:
        return {"content": None, "content_note": "", "content_source": ""}
    level, de, en, source = entry
    return {"content": level, "content_note": t(de, en), "content_source": source}
