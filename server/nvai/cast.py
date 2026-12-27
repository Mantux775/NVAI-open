"""Charakterblätter als eigener Bereich (seit 1.9.0; Nutzer 9.12.2026: „Character sheets sollte als eigenständiger
Eintrag unter Generieren neben Video stehen. da sollten auch die Werkzeuge rein, die man braucht um die Charaktere und
Elemente wie Autos, für solche Projekte zu erstellen und managen, sollten auch direkt in das Projekt gespeichert werden
inklusive Prompt und Einstellungen.“).

Eine Karte ist eine Studio-Figur (p["characters"], dieselben Einträge mit LoRA und Stimme) mit Art (Figur, Fahrzeug,
Requisit, Gruppe), Beschreibung und Bildern je Ansicht. Ablauf aus dem Music Clip (notizen/musikclip-ablauf.md):
erst ein Hauptbild (mehrere Kandidaten, eins wählen), dann jede Ansicht einzeln mit dem gewählten Hauptbild als Vorlage.
Nie alle Ansichten in einem Bild: dort waren die Köpfe 90–140 px hoch und die Augen kaputt. Figuren in 832 × 1216
(Köpfe um 150 px), kleine Gesichter danach mit Nahaufnahme oder Hauptbild nachgerechnet (face_fix). Das Blatt für
Referenz-Videomodelle (alles in einem Bild) setzt compose_sheet aus den gewählten Einzelbildern zusammen, ohne KI.

Hier nur Vorlagen, Formate und das Zusammensetzen; Karten, Aufträge und das Eintragen der Bilder stehen in studio.py.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from . import card_facts, styles

# Rahmen je Art: so beginnt jeder Prompt, wenn die Karte keinen eigenen Stil hat (Stil zuerst, siehe CLAUDE.md)
STYLE = {
    "person": "A photographic character reference for a film production, soft even daylight in a neutral studio, "
              "plain light grey seamless background.",
    "vehicle": "A photographic vehicle reference for a film production, soft even daylight, plain light grey seamless "
               "background.",
    "prop": "A photographic prop reference for a film production, soft even daylight, plain light grey seamless "
            "background.",
    "group": "A photographic reference of a group of extras for a film production, soft even daylight, plain light "
             "grey seamless background.",
}

# Ansichten je Art: (Rolle, Breite, Höhe, Bildausschnitt). {it} wird zu „the person from the first image“ usw., sobald
# das gewählte Hauptbild als Vorlage mitgeht. Formate nach CLAUDE.md („Das Format entscheidet mehr als der Prompt“):
# stehende Figuren hochkant, Fahrzeuge in Seitenansicht quer, Objekte quadratisch; Vielfache von 16 (FLUX 3).
ROLES: dict[str, list[tuple[str, int, int, str]]] = {
    "person": [
        ("main", 896, 1152, "A medium shot from the thighs up of {it}, standing and facing the camera with a calm "
                            "expression, the whole outfit clearly visible, the face large and sharp."),
        ("closeup", 1024, 1024, "A head-and-shoulders close-up portrait of {it}, looking straight into the camera "
                                "with a calm expression, the face filling about a third of the image height."),
        ("front", 832, 1216, "A full-body view of {it} from head to toe, standing and facing the camera, arms relaxed "
                             "at the sides, the whole figure inside the frame."),
        # „turned three-quarters to the left“ blieb oft fast frontal, vor allem gezeichnet; so standen alle acht Testbilder
        # schräg (Mann und Frau, Foto und 3D-Trickfilm, 23.12.2026). Auch „turned 45 degrees“ drehte weniger
        ("three_quarter", 832, 1216, "A full-body view of {it} from head to toe, standing halfway between a front view "
                                     "and a side profile. Chest, hips and both feet point diagonally to the lower left "
                                     "corner of the image, the left shoulder is in front, the right shoulder is partly "
                                     "hidden behind the chest, the face looks past the camera to the left. The whole "
                                     "figure is inside the frame."),
        ("profile", 832, 1216, "A full-body view of {it} from head to toe in exact side profile, facing the left edge "
                               "of the image, the whole figure inside the frame."),
        ("back", 832, 1216, "A full-body view of {it} from head to toe, seen from directly behind, the whole figure "
                            "inside the frame."),
    ],
    "vehicle": [
        ("main", 1216, 832, "A three-quarter front view of {it}, the whole vehicle inside the frame, all wheels on "
                            "the ground."),
        ("side", 1344, 768, "An exact side view of {it} facing the left edge of the image, the whole vehicle inside "
                            "the frame from bumper to bumper."),
        ("front", 1024, 1024, "A straight front view of {it}, the whole vehicle inside the frame."),
        ("rear", 1024, 1024, "A straight rear view of {it}, the whole vehicle inside the frame."),
        ("interior", 1216, 832, "An interior photograph taken inside the cabin of {it}, the camera on the "
                                "passenger seat looking across to the driver's side: dashboard, steering wheel, "
                                "driver's seat, door panel and windscreen frame, no exterior view of the body."),
    ],
    "prop": [
        ("main", 1024, 1024, "A product photograph of {it}, the whole object inside the frame."),
        ("side", 1024, 1024, "{It} seen exactly from the side, the whole object inside the frame."),
        ("detail", 1024, 1024, "A close-up detail of {it} showing its surface, material and construction."),
    ],
    "group": [
        ("main", 1344, 768, "A wide shot of {it}, all of them standing side by side in one row and facing the "
                            "camera, every face clearly visible, the whole bodies inside the frame."),
        ("closeup", 1344, 768, "A medium shot of {it} from the waist up, side by side, every face large and clearly "
                               "visible."),
    ],
}
SUBJECT = {"person": "the person", "vehicle": "the vehicle", "prop": "the object", "group": "the group of people"}
# Was in jeder Ansicht gleich bleiben muss (dafür geht das Hauptbild als erstes Bild mit). Als Blickwechsel formuliert:
# „every part in the same place“ hielt FLUX 3 so fest am Hauptbild, dass der Innenraum (Test 9.12.) wieder die
# Außenansicht von vorn wurde; die Seitenansicht klappte, weil „exact side view“ den Wechsel verlangte.
KEEP = {
    "person": "Same face, hair, body, clothing and props as in the first image, now seen from the angle described "
              "above.",
    "vehicle": "The same vehicle as in the first image, with the same body, colour, wear, wheels and parts, now seen "
               "from the angle described above.",
    "prop": "The same object as in the first image, with the same shape, material, colour and wear, now seen from the "
            "angle described above.",
    "group": "The same people with the same faces, hair and clothing as in the first image.",
    "animal": "Same face, fur, markings, body, size and accessories as in the first image, now seen from the angle described "
              "above.",
}
# Ansichten, für die das allgemeine KEEP nicht passt
KEEP_ROLE = {
    ("vehicle", "interior"): "Inside exactly this vehicle from the first image: the same colours, materials and wear "
                             "as its body, the camera inside the cabin.",
    ("person", "closeup"): "Same face, hair and clothing as in the first image, the camera close to the face.",
    ("animal", "closeup"): "Same face, fur and markings as in the first image, the camera close to the face.",
}
# Tiere stehen anders vor der Kamera als Menschen (seit 1.10.0, card_facts „being“); aufrecht gehende Trickfiguren
# beschreiben sich selbst
ANIMAL = {
    "main": "A view of {it} facing the camera, the whole body visible, the face large and sharp.",
    "closeup": "A close-up portrait of the head of {it}, looking straight into the camera, the face filling about a third of "
               "the image height.",
    "front": "A full view of the whole body of {it}, seen straight from the front, facing the camera.",
    "three_quarter": "A full view of the whole body of {it}, halfway between a front view and a side profile: chest and front "
                     "legs point diagonally to the lower left corner of the image, the face looks past the camera to the left.",
    "profile": "A full view of the whole body of {it} in exact side profile, facing the left edge of the image.",
    "back": "A full view of the whole body of {it}, seen from directly behind.",
}
# Das Hauptbild endet an den Oberschenkeln: Hose und Schuhe, die nicht in der Beschreibung stehen, erfindet jede Ansicht neu
# (Schuhe vorn schwarz, sonst braun). Die Ansicht von vorn als weitere Vorlage half nicht: Die Dreiviertelansicht blieb
# frontal, und am Rücken saß ein Hosenschlitz, auch mit der unteren Bildhälfte allein (gemessen 23.12.2026). Deshalb nennt
# „Aus dem Foto beschreiben“ die ganze Kleidung (prompt_targets „describe“), und die Karte weist auf fehlende hin.
TAIL = "No text, no labels, no frames."
# Karten mit LoRA (seit 1.9.15): Die LoRA bringt Figur und Zeichenstil mit. „A photographic …“ zöge eine gezeichnete
# Figur zum Foto, „with a calm expression“ nähme ihr das Grinsen, und „the person“ passt nicht zu einem Hasen
LORA_STAGE = "Soft even light, plain light grey seamless background."
LORA_STYLE = ("A character reference in exactly the same style as the first image, soft even light, plain light grey "
              "seamless background.")
LORA_MAIN = {
    "person": "A medium shot from the thighs up, standing and facing the camera, the whole outfit clearly visible, the "
              "face large and sharp.",
    "vehicle": "A three-quarter front view, the whole vehicle inside the frame, all wheels on the ground.",
    "prop": "The whole object inside the frame.",
    "group": "A wide shot, all of them standing side by side in one row and facing the camera, the whole bodies inside "
             "the frame.",
}
# Wesen (Schneemann, Roboter, Troll) haben oft weder Kleidung noch Oberschenkel: ganz im Bild (seit 1.12.4)
CREATURE_MAIN = "A full view, standing and facing the camera, the whole body visible, the face large and sharp."
# Tiere ohne Vorlage (seit 1.12.4): das Tier steht im ersten Satz. Kam die Beschreibung erst nach „a character of …“, wurde ein
# Rotkehlchen zum Kind mit Flügeln; „a real animal“ dazu setzte einen Schmetterling auf einen Wolf (27.12.2026, je 4 von 4). „the
# head large“ schnitt Hund und Fuchs an der Brust ab (3 von 4), „to the feet“ gab dem Schmetterling Füße
ANIMAL_MAIN = "A full-length view of the whole animal, facing the camera, with space above and below it, its head sharp."
# Hauptbild nach einem Foto, wenn die Figur Fotografie bleibt (seit 1.9.16): Bis 1.9.15 stand nirgends, dass das Bild
# diese Person zeigt
KEEP_PHOTO = {
    "person": "Exactly this person: the same face, hair, age, skin tone and body, wearing the same clothes.",
    "vehicle": "Exactly this vehicle: the same model, shape, color, wheels, wear and parts.",
    "prop": "Exactly this object: the same shape, material, color and wear.",
    "group": "Exactly these people with the same faces, hair and clothing.",
    "animal": "Exactly this animal: the same breed, face, fur color and markings, ears, tail and body.",
}
# Wie Figuren eines Stils heißen („a character of a modern 3D animated family film“)
FIGURE = {"person": "a character", "vehicle": "a vehicle", "prop": "an object", "group": "characters"}
ORDINALS = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth")
# Ansichten der ganzen Figur: Das Hauptbild endet an den Oberschenkeln, den Körperbau erfindet erst die Ansicht
FULL_BODY = ("front", "three_quarter", "profile", "back")
# Ansichten, deren Gesicht nach dem Malen nachgerechnet wird, wenn es klein ist (Profil und Rücken findet die
# Gesichtssuche nicht frontal genug, Gruppen haben zu viele)
FACE_FIX_ROLES = {("person", "front"), ("person", "three_quarter")}
FACE_FIX_BELOW = 170   # Höhe des Gesichtskastens in px: darunter nachrechnen (Köpfe unter ~180 px, Music Clip)
SHEET_W, SHEET_H = 2560, 2880   # Obergrenzen des Blatts; es wird so groß wie sein Inhalt (video_tools.compose_sheet)


def kinds() -> list[str]:
    return list(ROLES)


def role_info(kind: str, role: str) -> tuple[int, int, str] | None:
    for name, w, h, frame in ROLES.get(kind, []):
        if name == role:
            return w, h, frame
    return None


def catalog() -> dict[str, Any]:
    """Arten und Ansichten mit Format und die Angaben je Art für Oberfläche und MCP (Beschriftungen macht die Oberfläche)."""
    return {"facts": card_facts.catalog(), "kinds": {k: [{"role": r, "width": w, "height": h, "main": r == "main",
                           "face_fix": (k, r) in FACE_FIX_ROLES} for r, w, h, _ in v] for k, v in ROLES.items()},
            "sheet": {"width": SHEET_W, "height": SHEET_H}}


def subject_of(card: dict[str, Any], drawn: bool = False) -> str:
    """Wie eine Karte im Prompt heißt, wenn ihr Bild mitgeht: mit Geschlecht und Alter „the man from the first image“ (seit
    1.10.0), sonst „the person …“, mit LoRA oder einem gezeichneten Stil (drawn) „the character …“ (die Figur ist nicht immer
    ein Mensch)."""
    kind = card.get("kind") or "person"
    word = card_facts.noun(card)
    if word and not card.get("loras"):
        return f"the {word}"
    return "the character" if kind == "person" and (card.get("loras") or drawn) else SUBJECT.get(kind, "the person")


def ordinals(idx: list[int]) -> str:
    """Referenzbilder, wie FLUX 3 sie anspricht: „the first image“, „the first and second images“ (Zählung ab 0)."""
    words = [ORDINALS[i] if i < len(ORDINALS) else f"{i + 1}th" for i in idx]
    if len(words) == 1:
        return f"the {words[0]} image"
    return "the " + ", ".join(words[:-1]) + f" and {words[-1]} images"


def is_drawn(style: styles.Style | None) -> bool:
    """Wird die Figur umgestaltet (gezeichnet, animiert …) statt fotografiert?"""
    return style is not None and not style.photo


def lead_in(triggers: list[str], desc: str) -> str:
    """Trigger und Beschreibung in einem Satz: „somi_dk1, a cartoon rabbit. White fur …“; so stehen sie in den
    Bildbeschreibungen, mit denen trainiert wurde, und bei zwei Figuren gehört jede Beschreibung zu ihrem Trigger."""
    desc = desc.strip().rstrip(".")
    lead = ", ".join(triggers)
    if not lead:
        return desc[:1].upper() + desc[1:] + "." if desc else ""
    if desc.split(" ", 1)[0] in ("A", "An", "The"):  # nur den Artikel klein, Namen bleiben
        desc = desc[0].lower() + desc[1:]
    return f"{lead}, {desc}." if desc else f"{lead}."


def spoken(name: str) -> str:
    """Wie die Figur im Szenentext heißt: Die Karten „Lena (Winter)“ und „Lena (2)“ sind dort einfach Lena."""
    return re.sub(r"\s*\([^()]*\)\s*$", "", name).strip() or name.strip()


def called(name: str, text: str) -> bool:
    """Nennt der Text die Figur beim Namen? Nur ganze Wörter, „Max“ steckt auch in „maximum“."""
    name = spoken(name)
    forms = {name, name[:1].upper() + name[1:]}
    return len(name) > 1 and any(re.search(rf"(?<!\w){re.escape(x)}(?!\w)", text) for x in forms)


def by_name(name: str, triggers: list[str], desc: str) -> str:
    """Wie lead_in, nur beginnt der Satz mit dem Namen der Figur, damit das Modell weiß, wen der Szenentext meint (seit
    1.10.0): „Lena is somi_dk1, a cartoon rabbit …“, „Max is a tall man …“, „Max: White fur, long ears.“"""
    name, sentence = spoken(name), lead_in(triggers, desc)
    if not sentence or sentence.startswith(name):
        return sentence
    if triggers:
        return f"{name} is {sentence}"
    article = sentence.split(" ", 1)[0] in ("A", "An", "The")
    return f"{name} is {sentence[0].lower()}{sentence[1:]}" if article else f"{name}: {sentence}"


def looks_from_training(class_word: str, notes: str) -> str:
    """Beschreibung einer Karte aus den Angaben eines LoRA-Datensatzes (seit 1.9.15). Die Merkmale dort sind Regeln fürs
    Nachzeichnen der Vorlage („exactly the face of the first image: …“); übernommen wird nur, was die Figur selbst
    beschreibt. „Seen from the front“ legte sonst jede Einstellung fest, „everything else is black, white and grey“
    entfärbte die ganze Szene."""
    out = []
    for sent in re.split(r"(?<=[.!?])\s+", (notes or "").strip()):
        if re.match(r"(?:seen|viewed|shown|facing)\b", sent, re.IGNORECASE):
            continue
        if "first image:" in sent:
            sent = sent.split("first image:", 1)[1].strip()
        sent = re.sub(r"\s+(?:of|from|in) the first image\b", "", sent)
        sent = re.sub(r",?\s*(?:and\s+)?everything else\b[^.!?]*", "", sent, flags=re.IGNORECASE)
        sent = re.sub(r"^The same\s+", "", sent).strip()
        if len(sent) > 3:
            out.append(sent[0].upper() + sent[1:])
    head = (class_word or "").strip().rstrip(".")
    return " ".join(([head[0].upper() + head[1:] + "."] if head else []) + out)


def _sentence(text: str) -> str:
    text = text.strip().rstrip(".")
    return f"{text[0].upper()}{text[1:]}." if text else ""


# Was man von hinten nicht sieht (seit 1.9.16): Mit „brown eyes, and large round eyeglasses“ in der Beschreibung malte
# FLUX 3 einer Figur, die mit dem Rücken zur Kamera saß, ein Gesicht samt Brille auf den Hinterkopf (2 von 2)
_FRONT_WORD = (r"smiling|grinning|laughing|bearded|freckled|bespectacled|clean-shaven|unshaven|\w+-eyed|\w+-faced|"
               r"\w+-cheeked")
_FRONT_ADJECTIVE = re.compile(rf",?\s*\b(?:(?:lightly|slightly|softly|heavily|gently|warmly|faintly)\s+)?(?:{_FRONT_WORD})(?:,\s*|\s+)", re.I)
_FRONT_PART = re.compile(
    r"\b(?:eyes?(?!-catching)|eyebrows?|brows?|(?:eye)?lashes|(?:eye|sun)?glasses|spectacles|freckles?|nose|lips?|mouth|"
    r"teeth|smiles?|grins?|beard|goatee|mou?stache|stubble|(?:chin|jaw|cheeks?)(?!-length)|jawline|cheekbones?|forehead|"
    r"faces?|facial|gaze|expression|dimples?|wrinkles?|make-?up|lipstick|lenses|"
    r"Augen?|Augenbrauen|Wimpern|Brille|Sommersprossen?|Nase|Lippen|Mund|Zähne|Lächeln|lächelt|Bart|Schnurrbart|"
    r"Stoppeln|Kinn|Wangen?|Stirn|Gesicht|Gesichtszüge|Blick|Falten|Grübchen)\b", re.I)


def from_behind(text: str) -> str:
    """Beschreibung einer Figur ohne das, was nur von vorn zu sehen ist: Augen, Brille, Bart, Sommersprossen … Haare,
    Statur und Kleidung bleiben. Geht nach Satzteilen (Komma, „and“, „with“); bleibt nichts übrig, kommt \"\" zurück,
    das Referenzbild zeigt die Figur ja."""
    out = []
    for sentence in re.split(r"(?<=[.!?])\s+", _FRONT_ADJECTIVE.sub(" ", " " + text.strip()).strip()):
        parts = re.split(r"((?:[,;]\s*|\s+)(?:and|with|und|mit)\s+|[,;]\s*)", sentence.rstrip(".!? "))
        kept, dropped, joint = "", False, ""
        for i in range(0, len(parts), 2):
            sep, part = parts[i - 1] if i else "", parts[i]
            belongs = re.search(r"\b(?:with|mit)\b", sep) is not None
            if _FRONT_PART.search(part) or (dropped and belongs):  # „eyeglasses with clear lenses“: beides weg
                if belongs and not dropped:
                    joint = sep  # „a man with a beard and a cap“ → „a man with a cap“
                dropped = True
                continue
            kept += (joint or sep if kept else "") + part
            dropped, joint = False, ""
        kept = " ".join(kept.split())
        if re.search(r"\w", kept):
            out.append(kept[0].upper() + kept[1:] + ".")
    return " ".join(out)


_ARTICLE = re.compile(r"(?:A|An|The|One|Two|Three|Ein|Eine|Der|Die|Das)\b")
_WITH_VERB = re.compile(r"(?:\S+\s+){1,5}?(?:is|are|was|has|wears|looks|stands|ist|sind|hat|trägt|sieht|steht)\b", re.I)


def animal_first(desc: str, typed: str) -> tuple[str, str]:
    """Beschreibung eines Tiers: was in den ersten Satz des Prompts passt („a small round robin with …“) und der Rest. Ein
    ganzer Satz („Rex is a brown dog.“) passt nicht hinein: dann \"\" und die Beschreibung, wie sie ist. typed: wie sie
    eingetippt wurde, für den Anfangsbuchstaben („rust-red fur“ bleibt klein)."""
    m = re.match(r"([\s\S]+?)[.!?](?:\s+(?=[A-ZÄÖÜ])|\s*$)", desc)
    first, rest = (m[1].strip(), desc[m.end():].strip()) if m else (desc.strip(), "")
    if _WITH_VERB.match(first):
        return "", desc
    typed = typed.strip()
    if _ARTICLE.match(first) or typed[:1].islower() and typed[:1].upper() == first[:1]:
        first = first[:1].lower() + first[1:]
    return first, rest


def build_prompt(card: dict[str, Any], role: str, with_main: bool, triggers: list[str] | None = None,
                 style: styles.Style | None = None, mine: list[int] | tuple[int, ...] = (),
                 things: list[tuple[int, str]] | tuple[()] = (), it: str = "", keep: str = "") -> str:
    """Vollständiger englischer Prompt einer Ansicht: Stil, Bildausschnitt, Beschreibung, was gleich bleibt.
    with_main: das gewählte Hauptbild geht als erstes Bild mit (alle Ansichten außer dem Hauptbild selbst).
    triggers (seit 1.9.15): das Hauptbild rechnet mit der LoRA der Karte, das sind ihre Trigger-Wörter.
    Seit 1.9.16: style = was gilt (styles.resolve: Karte, sonst Projekt; None = Studiofoto), mine = Stellen der Bilder, die
    die Figur selbst zeigen (Fotos), things = Stellen und Beschreibung mitgegebener Requisiten. Mit Foto und gezeichnetem
    Stil wird die Person umgestaltet („Redesign the person from the first image as …“) und der Prompt sagt, woran man sie
    erkennt; ein bloßer Stilsatz davor ließ FLUX 3 beim Foto bleiben (23.12.2026).
    it, keep (seit 1.10.0, card_variant.py): wen das Bild zeigt und was gleich bleibt, statt „the person from the first image“
    und „Same face …“."""
    kind = card.get("kind") or "person"
    info = role_info(kind, role)
    if info is None:
        raise ValueError(f"{kind}/{role}")
    style = style or styles.custom(card.get("style"))
    own = style is not None and not style.film  # eigene Worte statt eines Stils der Liste
    medium, more = (style.medium, style.more) if style is not None else ("", "")
    looks = card_facts.looks(card)
    desc = _sentence(looks)
    animal = kind == "person" and card_facts.being(card) == "animal"
    keeps = "animal" if animal else kind
    view = ANIMAL.get(role, info[2]) if animal else info[2]
    if role == "back" and kind in ("person", "group"):
        desc = from_behind(desc)
    if triggers is not None and not with_main:
        stage = style.stage if style is not None else LORA_STAGE
        return " ".join(x for x in (lead_in(triggers, looks), medium, more, LORA_MAIN[kind], stage,
                                    TAIL) if x)
    drawn = is_drawn(style)
    belongs = " ".join(f"{_sentence(ordinals([i]))[:-1]} shows something that belongs to {subject_of(card, drawn)}: "
                       f"{text.strip().rstrip('.')}." for i, text in things if text.strip())
    if not drawn:
        subject = subject_of(card)
        shown = [0] if with_main else list(mine)
        it = it or (f"{subject} from {ordinals(shown)}" if shown else subject)
        frame = view.replace("{It}", it[0].upper() + it[1:]).replace("{it}", it)
        if animal and role == "main" and not shown and desc:
            first, rest = animal_first(desc, str(card.get("description") or ""))
            frame, desc = (f"A picture of {first}. {ANIMAL_MAIN}", rest) if first else (f"{desc} {ANIMAL_MAIN}", "")
        if with_main and card.get("loras"):
            frame = frame.replace(" with a calm expression", "")
        lead = (medium if own else LORA_STYLE if with_main and card.get("loras") else
                " ".join(x for x in (medium, more, style.stage) if x) if style is not None else STYLE[kind])
        keep = keep or ((KEEP_ROLE.get((keeps, role)) or KEEP[keeps]) if with_main else KEEP_PHOTO[keeps] if shown else "")
        return " ".join(x for x in (lead.rstrip(".") + ".", frame, desc, keep, belongs, TAIL) if x)
    figure = FIGURE[kind]
    stage = style.stage if not own else "" if re.search(r"\bbackground\b", medium, re.I) else LORA_STAGE
    if with_main:
        subject = subject_of(card, drawn)
        it = it or f"{subject} from the first image"
        frame = view.replace("{It}", it[0].upper() + it[1:]).replace("{it}", it).replace(" with a calm expression", "")
        frame = frame.replace("A product photograph of", "A view of")
        film = f"of {figure} of {style.film}, " if not own else ""
        lead = f"Reference picture {film}in exactly the same style as the first image."
        medium = styles.without_faces(medium) if own else medium
        body = card_facts.build(card) if role in FULL_BODY else ""
        return " ".join(x for x in (lead, medium, more, frame, desc, body, keep or KEEP_ROLE.get((keeps, role)) or KEEP[keeps],
                                    belongs, stage, TAIL) if x)
    being = card_facts.being(card)
    face = style.traits(being) if kind in ("person", "group") else ""
    if mine:
        # Eigene Worte: Mit „as a character in the following style“ blieb das Gesicht fast ein Foto (23.12.2026)
        what = f"{figure}, drawn completely anew as part of this kind of artwork" if own else f"{figure} of {style.film}"
        who = subject_of(card) if kind == "person" else SUBJECT[kind]
        lead, keep = f"Redesign {who} from {ordinals(list(mine))} as {what}.", styles.LIKENESS[keeps]
    else:
        lead, keep = f"Design of {'an animal character' if animal else figure} {'for this kind of artwork' if own else f'of {style.film}'}.", ""
        if animal and desc:
            first, rest = animal_first(desc, str(card.get("description") or ""))
            lead, desc = (f"{lead[:-1]}: {first}.", rest) if first else (f"{lead} {desc}", "")
    frame = ANIMAL_MAIN if animal else CREATURE_MAIN if being == "creature" else LORA_MAIN[kind]
    return " ".join(x for x in (lead, medium, face, more, desc, card_facts.build(card), keep, belongs, frame, stage, TAIL) if x)


def compose_sheet(images: dict[str, Path], kind: str, out: Path) -> dict[str, Any]:
    """Ein Blatt aus den gewählten Einzelbildern (seit 1.9.0, ohne KI), seit 1.10.0 alle etwa gleich groß in Zeilen auf
    hellgrauem Grund, höchstens SHEET_W × SHEET_H; für Videomodelle mit Referenzbildern (MiniMax H3 <Picture 1>), die eine
    Figur aus einem Bild lernen. Gemalt wird im ComfyUI-venv (video_tools.py compose-sheet, Pillow), der Server hat kein
    Pillow."""
    import json
    import subprocess

    from . import comfy

    script = Path(__file__).with_name("video_tools.py")
    proc = subprocess.run([str(comfy.comfy_python()), "-I", str(script), "compose-sheet",
                           json.dumps({k: str(v) for k, v in images.items()}), kind, str(out), str(SHEET_W),
                           str(SHEET_H)], capture_output=True, text=True, errors="replace", timeout=300,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError(proc.stderr.strip()[-400:] or "compose-sheet")
    return json.loads(proc.stdout.strip().splitlines()[-1])
