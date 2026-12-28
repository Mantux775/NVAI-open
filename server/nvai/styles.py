"""Stile für Figuren und Filme (seit 1.9.16): ein Klick statt Prompt-Arbeit, dieselbe Liste für Charakterblätter, Projekt
und Assistent.

Anlass: Ein Nutzer wollte aus Fotos erkennbare Trickfilmfiguren machen. Mit dem eigenen Stil der Karte blieb es beim
Foto, weil der Prompt die Person nur zeigte, statt sie umzugestalten (gemessen 23.12.2026, FLUX 3 Klein: „3D animated
film still … A medium shot … of the person“ gab wieder ein Foto; „Redesign the person from the first image as a character
of …“ mit dem, was erkennbar bleiben muss, gab die Figur, 22 s je Bild).

Ein Stil heißt nach seinem Aussehen, nie nach einem Studio oder einer Marke; auch die Prompts nennen keine.

Felder je Stil:
- image, video: erster Satz jedes Bild- bzw. Videoprompts einer Szene
- film:   wofür die Figur gemacht ist („a modern 3D animated family film“)
- medium: Zeichentechnik oder Material, gilt für Figuren, Fahrzeuge und Requisiten
- face:   wie dieser Stil Gesichter zeichnet (nur Figuren und Gruppen). Nichts, was die Person verändert: „full softly
          flowing hair“ gab einem Jungen lange Haare (23.12.2026)
- stage:  Licht und Hintergrund der Blätter
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Any

from .i18n import t


# Gesichtszüge, die nur Menschen haben. Mit „velvety skin, hair with a soft silky shine“ bekam ein Schneemann einen Kinderkopf auf
# seinen eigenen gesetzt (3 von 3) und ein Vogel Haare und ein Kindergesicht (27.12.2026, Stil 3D-Märchen)
_HUMAN_ONLY = re.compile(r"\b(skin|hair|nose|mouth|brows?|eyebrows?|cheeks|grin|pores)\b", re.I)


@dataclass(frozen=True)
class Style:
    id: str
    de: str
    en: str
    image: str
    video: str
    film: str
    medium: str
    face: str
    stage: str
    photo: bool = False  # Fotografie: Die Person bleibt, wie sie ist, statt umgestaltet zu werden
    more: str = ""       # eigene Worte der Karte oder des Projekts dazu

    @property
    def label(self) -> str:
        return t(self.de, self.en)

    def traits(self, being: str = "human") -> str:
        """Gesichtszüge des Stils für diese Figur (card_facts.being): Menschen wie geschrieben, Tiere nur, was ein Tier auch hat
        (Augen, Ausdruck). Andere Wesen, etwa ein Schneemann oder ein Roboter, beschreiben sich selbst."""
        if being == "human":
            return self.face
        if being != "animal":
            return ""
        kept = [x for x in re.split(r",\s+", self.face.rstrip(".")) if x and not _HUMAN_ONLY.search(x)]
        return f"{', '.join(kept)}." if kept else ""

    def lead(self, kind: str) -> str:
        """Erster Satz eines Szenen-Prompts (kind: image oder video)."""
        return f"{self.image if kind == 'image' else self.video} {self.more}".strip()


GREY = "plain medium grey studio background"

STYLES: tuple[Style, ...] = (
    Style("film", "Realfilm", "Live action",
          "Cinematic film still, photographed with natural light, realistic detail.",
          "A cinematic live-action shot with natural light and realistic detail.",
          "a live-action film",
          "Photographed with a full-frame cinema camera, natural skin and fabric texture, realistic detail.",
          "", "Soft even daylight, plain light grey seamless studio background.", photo=True),
    Style("anim3d", "3D-Trickfilm", "3D animated film",
          "3D animated film still in the style of a modern animated feature film, soft warm lighting, rich colors.",
          "A 3D animated film scene in the style of a modern animated feature film, soft warm lighting.",
          "a modern 3D animated family film",
          "High-end computer-generated render with softly simplified, rounded shapes, soft global illumination, rich "
          "colors and real material texture.",
          "Eyes a little larger than life with detailed irises and relaxed upper eyelids, a small rounded nose, smooth "
          "skin with gentle subsurface scattering and slightly rosy cheeks, finely groomed individual strands of hair.",
          f"Soft key light with a gentle warm rim light, {GREY}."),
    Style("fairytale3d", "3D-Märchen", "3D fairy tale",
          # „elegant flowing shapes“ malte FLUX 3 als Zierranken an den Bildrand (28.12.2026, Mädchen mit roter Keksdose:
          # 4 von 4 Bildern, auch mit „fills the whole frame from edge to edge“; mit „soft rounded shapes“ 0 von 4)
          "3D animated fairy-tale film still, soft rounded shapes, golden glowing light, a soft magical shimmer in "
          "the air, storybook colors.",
          # Im Video ohne „fairy-tale … elegant flowing shapes, golden glowing light“: LTX-2.5 malte daraus Feenflügel und
          # durchsichtige Bänder hinter die Figuren (28.12.2026: 3 von 4 Clips, mit diesem Text 0 von 10)
          "A 3D animated film scene with soft rounded shapes, warm golden light and storybook colors.",
          "a 3D animated fairy-tale musical",
          "Elegant computer-generated render with smooth flowing shapes, velvety surfaces, golden glowing light and "
          "storybook colors.",
          "Big shining eyes with bright catchlights, a small delicate nose, a gentle warm expression, velvety skin, hair "
          "with a soft silky shine.",
          "Golden, softly glowing light, plain pale blue background with a faint shimmer."),
    Style("comedy3d", "3D-Komödie", "3D comedy",
          "3D animated comedy film still with playful, exaggerated proportions, simplified rounded forms, strong "
          "silhouettes, saturated colors and crisp bright light.",
          "A 3D animated comedy scene with playful, exaggerated proportions, simplified rounded forms, saturated colors and "
          "snappy, exaggerated movement.",
          "a 3D animated comedy",
          # „Boldly caricatured … angular, detailed surface texture“ zog FLUX 3 zur verzerrten Fotografie (23.12.2026)
          "Computer-generated cartoon render with playful, exaggerated proportions, simplified rounded forms, smooth matte "
          "surfaces, a strong silhouette and saturated colors.",
          "Large round lively eyes, thick simple eyebrows lying relaxed and level, a big soft round nose, a wide happy "
          "grin, smooth matte skin without pores, hair in a few thick sculpted strands.",
          "Crisp bright light, plain warm yellow background."),
    Style("painted", "Gemalter Trickfilm", "Hand-painted film",
          "Hand-painted 2D animated film frame with thin soft outlines, gentle flat colors and a lush gouache-painted "
          "background, calm natural daylight.",
          "A hand-painted 2D animated film scene with thin soft outlines, gentle flat colors and a lush gouache-painted "
          "background.",
          "a hand-painted 2D animated film",
          "Traditional hand-drawn animation: thin soft dark-brown outlines, gentle flat colors with one soft shadow "
          "tone, no gradients, no gloss.",
          "Simple rounded facial features, round dark eyes with one small highlight, a tiny nose and a small mouth, hair "
          "drawn as a few simple clumps.",
          "Calm natural daylight, plain pale sky-blue gouache-painted background."),
    Style("anime", "Anime", "Anime",
          "Anime illustration with clean line art and soft cel shading.",
          "An anime-style animation with clean line art and soft cel shading.",
          "a modern anime series",
          "Clean sharp line art, crisp cel shading with two shadow tones, clear bright colors.",
          "Large detailed anime eyes with layered irises and bright highlights, a small simple nose and mouth, hair in "
          "defined strands with glossy highlights.",
          "Soft even light, plain light grey background."),
    Style("cartoon", "Zeichentrick", "Cartoon",
          "Hand-drawn 2D cartoon frame with clean black ink lines and flat colors, simple and expressive. No glossy "
          "highlights, no lens flare.",
          "A hand-drawn 2D cartoon animation with clean black ink lines and flat colors.",
          "a hand-drawn 2D cartoon",
          "Clean black ink outlines of even width, flat colors without gradients, strongly simplified shapes.",
          "Big round white eyes with simple black pupils, a simple nose, an expressive mouth, hair as one flat shape "
          "with a few lines.",
          "Plain flat light turquoise background."),
    Style("comic", "Comic", "Comic book",
          "Comic book panel with bold black ink outlines, hatching, solid black shadows, flat vivid colors and halftone "
          "dots.",
          "An animated comic book scene with bold black ink outlines, hatching, flat vivid colors and halftone dots.",
          "a printed comic book",
          "Bold black ink outlines with varying line weight, hatching and solid black shadows, a few flat vivid colors "
          "with hard edges and visible halftone dots on slightly rough paper.",
          "The face is drawn, simplified into few flat skin tones with hard-edged shadows, strong eyes and brows, crisp "
          "facial planes set by ink lines.",
          "Hard side light, plain flat muted red background with halftone dots."),
    Style("watercolor", "Aquarell", "Watercolor",
          "Watercolor picture-book illustration with fine pencil outlines, visible brush strokes, soft color bleeds and "
          "white paper showing through.",
          "An animated watercolor picture-book scene with fine pencil outlines, visible brush strokes and soft color "
          "bleeds.",
          "an illustrated watercolor picture book",
          "Loose watercolor painting with fine pencil outlines, visible brush strokes, soft color bleeds and pigment "
          "edges, white paper showing through.",
          "A simplified, charming storybook face: small simple eyes, a few pencil lines for nose and mouth, skin as one "
          "light wash, cheeks as a soft pink wash.",
          "White watercolor paper background with a soft pale wash behind the figure."),
    Style("stopmotion", "Stop-Motion", "Stop motion",
          "Stop-motion animated film still of handmade puppets on a miniature set, real fabric, wool and clay, soft "
          "miniature studio light, shallow depth of field.",
          "A stop-motion animated film scene with handmade puppets on a miniature set, slightly jerky movement, soft "
          "miniature studio light.",
          "a stop-motion animated film",
          "A real handmade miniature photographed on a set: modelling clay with subtle fingerprints and seams, felt and "
          "real fabric with coarse visible stitches.",
          "A clay puppet head slightly too large for the body, glossy round glass-bead eyes, clay eyebrows, a small "
          "clay nose, hair made of thick wool strands.",
          f"Soft miniature studio light, shallow depth of field, {GREY}."),
    Style("cgi", "CGI, halb echt", "Semi-realistic CGI",
          "Semi-realistic CGI film still in the quality of a high-end video game cinematic, physically based materials, "
          "dramatic cinematic light.",
          "A semi-realistic CGI scene in the quality of a high-end video game cinematic, physically based materials, "
          "cinematic light.",
          "a high-end video game cinematic",
          "Semi-realistic computer-generated render with physically based materials, fine surface detail and cinematic "
          "light.",
          "Realistic proportions with slightly larger eyes and slightly idealized, clean features, detailed skin with "
          "fine pores, strand-based hair.",
          "Cinematic key light with a cool rim light, plain dark blue-grey background."),
    Style("ink", "Tusche", "Ink",
          "Hand-drawn 2D cartoon frame, mostly black and white, with imperfect, slightly wobbly black ink lines and a few "
          "loose grey hatching strokes, on a diffuse black background with a faint grey glow.",
          "A hand-drawn 2D cartoon animation, mostly black and white, with imperfect, slightly wobbly black ink lines and "
          "flat grey shading on a diffuse black background.",
          "a hand-drawn black-and-white ink cartoon",
          "Imperfect, slightly wobbly black ink lines, a few loose grey hatching strokes, only black, white and grey.",
          "Big round white eyes with small black pupils, a simple nose, an expressive mouth.",
          "Dark, nearly black background with a soft grey glow behind the figure."),
)

_BY_ID = {s.id: s for s in STYLES}

# Woran man die Person erkennt; sagt der Prompt es nicht, wird aus ihr eine beliebige Figur des Stils. Keine Merkmale
# nennen, die nicht jeder hat: Mit „the same glasses, freckles or beard if there are any“ bekam ein Junge ohne Brille in
# fünf von fünf Bildern eine, dazu zweimal einen Bart, eine Frau zweimal (23.12.2026), wie schon bei face_fix.PROMPT
LIKENESS = {
    "person": "The character stays clearly recognizable as this person: the same face shape, hairstyle, hair color, eye "
              "color, eyebrows, nose, mouth and smile, the same age, gender and skin tone, everything the person wears on "
              "the head and face, and the same clothes.",
    "animal": "The character stays clearly recognizable as this animal: the same breed, face, fur color and markings, ears, eye "
              "color, tail, build and age, and everything it wears.",
    "vehicle": "It stays clearly recognizable as this vehicle: the same model, proportions, color, wheels, lights, wear "
               "and parts.",
    "prop": "It stays clearly recognizable as this object: the same shape, color, parts and wear.",
    "group": "All of them stay clearly recognizable: for each person the same face shape, hairstyle, hair color, age, skin "
             "tone and clothes.",
}


def get(style_id: str | None) -> Style | None:
    return _BY_ID.get(str(style_id or ""))


# Eigener Stil: was darin von Gesichtern spricht, gilt für das Hauptbild einer Figur; in den Ansichten zöge es sie weiter
# weg, in Szenen stünde es vor jedem Prompt
_FACE = re.compile(r"\b(faces?|facial|eyes?|noses?|mouths?|skin|hair)\b", re.I)


def without_faces(text: str) -> str:
    return " ".join(s for s in re.split(r"(?<=[.!?])\s+", text) if not _FACE.search(s)) or text


def custom(words: str | None) -> Style | None:
    """Ein Stil in eigenen Worten (selbst geschrieben oder aus einem Bild gelesen, Ziel „style“ in prompt_targets.py): Der
    erste Satz nennt die Machart und reicht dem Videoprompt, das Startbild zeigt den Rest."""
    text = " ".join((words or "").split())
    if not text:
        return None
    text = text if text[-1] in ".!?" else f"{text}."
    return Style("", "Eigener Stil", "Own style", image=without_faces(text), video=re.split(r"(?<=[.!?])\s+", text)[0], film="",
                 medium=text, face="", stage="", photo=re.search(r"\bphoto|\blive[- ]action", text, re.I) is not None)


def resolve(style_id: str | None, words: str | None = "") -> Style | None:
    """Was gilt: ein Stil der Liste, eigene Worte allein als Stil oder beides zusammen (die Worte ergänzen)."""
    own, style = custom(words), get(style_id)
    return own if style is None else style if own is None else replace(style, more=own.medium)


def catalog() -> list[dict[str, Any]]:
    """Für Oberfläche und MCP: Kennung, Name, Vorschaubild und die Sätze für Szenen."""
    return [{"id": s.id, "label": s.label, "preview": f"/styles/{s.id}.jpg", "image": s.image, "video": s.video}
            for s in STYLES]


def strip(prompt: str) -> str:
    """Stilsätze dieser Liste vom Anfang eines Prompts nehmen (der Assistent schreibt sie hinein)."""
    text = prompt.strip()
    for s in STYLES:
        for sentence in (s.image, s.video, s.video.rstrip(".")):
            if text.startswith(sentence):
                return text[len(sentence):].lstrip(" .")
    return text


# Prompt im Format von MiniMax: Der Stil gehört in die erste Einstellung, nicht vor den Feldnamen
_H3 = re.compile(r"integrated_multimodal_description:\s*(?:\[Shot 1\]\s*)?")


def apply(prompt: str, style: Style | None, kind: str) -> str:
    """Den Stil vorn in einen Szenen-Prompt setzen (kind: image oder video). Ein anderer Stil dieser Liste am Anfang wird
    ersetzt: Wechselt der Stil des Projekts, passen auch die Szenen, die der Assistent geschrieben hat. Ein Prompt als
    JSON (Layout für MOSS-Image) bleibt, wie er ist."""
    if style is None or not prompt.strip() or prompt.lstrip().startswith("{"):
        return prompt
    lead = style.lead(kind)
    m = _H3.search(prompt)
    head, rest = (prompt[:m.end()], prompt[m.end():]) if m else ("", prompt)
    rest = rest.strip()
    rest = rest[len(lead):].strip() if rest.startswith(lead) else strip(rest)
    return f"{head}{lead} {rest[:1].upper()}{rest[1:]}".strip()

