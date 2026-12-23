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

from . import styles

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
        ("three_quarter", 832, 1216, "A full-body view of {it} from head to toe, standing, turned three-quarters to "
                                     "the left, the whole figure inside the frame."),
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
}
# Ansichten, für die das allgemeine KEEP nicht passt
KEEP_ROLE = {
    ("vehicle", "interior"): "Inside exactly this vehicle from the first image: the same colours, materials and wear "
                             "as its body, the camera inside the cabin.",
    ("person", "closeup"): "Same face, hair and clothing as in the first image, the camera close to the face.",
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
# Hauptbild nach einem Foto, wenn die Figur Fotografie bleibt (seit 1.9.16): Bis 1.9.15 stand nirgends, dass das Bild
# diese Person zeigt
KEEP_PHOTO = {
    "person": "Exactly this person: the same face, hair, age, skin tone and body, wearing the same clothes.",
    "vehicle": "Exactly this vehicle: the same model, shape, color, wheels, wear and parts.",
    "prop": "Exactly this object: the same shape, material, color and wear.",
    "group": "Exactly these people with the same faces, hair and clothing.",
}
# Wie Figuren eines Stils heißen („a character of a modern 3D animated family film“)
FIGURE = {"person": "a character", "vehicle": "a vehicle", "prop": "an object", "group": "characters"}
ORDINALS = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth")
# Ansichten, deren Gesicht nach dem Malen nachgerechnet wird, wenn es klein ist (Profil und Rücken findet die
# Gesichtssuche nicht frontal genug, Gruppen haben zu viele)
FACE_FIX_ROLES = {("person", "front"), ("person", "three_quarter")}
FACE_FIX_BELOW = 170   # Höhe des Gesichtskastens in px: darunter nachrechnen (Köpfe unter ~180 px, Music Clip)
SHEET_W, SHEET_H = 1920, 1280   # wie das bisherige Charakterblatt (character_sheet.py)


def kinds() -> list[str]:
    return list(ROLES)


def role_info(kind: str, role: str) -> tuple[int, int, str] | None:
    for name, w, h, frame in ROLES.get(kind, []):
        if name == role:
            return w, h, frame
    return None


def catalog() -> dict[str, Any]:
    """Arten und Ansichten mit Format für Oberfläche und MCP (Beschriftungen macht die Oberfläche)."""
    return {"kinds": {k: [{"role": r, "width": w, "height": h, "main": r == "main",
                           "face_fix": (k, r) in FACE_FIX_ROLES} for r, w, h, _ in v] for k, v in ROLES.items()},
            "sheet": {"width": SHEET_W, "height": SHEET_H}}


def subject_of(card: dict[str, Any], drawn: bool = False) -> str:
    """Wie eine Karte im Prompt heißt, wenn ihr Bild mitgeht: „the person from the first image“, mit LoRA oder einem
    gezeichneten Stil (drawn) „the character …“ (die Figur ist nicht immer ein Mensch)."""
    kind = card.get("kind") or "person"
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


def build_prompt(card: dict[str, Any], role: str, with_main: bool, triggers: list[str] | None = None,
                 style: styles.Style | None = None, mine: list[int] | tuple[int, ...] = (),
                 things: list[tuple[int, str]] | tuple[()] = ()) -> str:
    """Vollständiger englischer Prompt einer Ansicht: Stil, Bildausschnitt, Beschreibung, was gleich bleibt.
    with_main: das gewählte Hauptbild geht als erstes Bild mit (alle Ansichten außer dem Hauptbild selbst).
    triggers (seit 1.9.15): das Hauptbild rechnet mit der LoRA der Karte, das sind ihre Trigger-Wörter.
    Seit 1.9.16: style = was gilt (styles.resolve: Karte, sonst Projekt; None = Studiofoto), mine = Stellen der Bilder, die
    die Figur selbst zeigen (Fotos), things = Stellen und Beschreibung mitgegebener Requisiten. Mit Foto und gezeichnetem
    Stil wird die Person umgestaltet („Redesign the person from the first image as …“) und der Prompt sagt, woran man sie
    erkennt; ein bloßer Stilsatz davor ließ FLUX 3 beim Foto bleiben (23.12.2026)."""
    kind = card.get("kind") or "person"
    info = role_info(kind, role)
    if info is None:
        raise ValueError(f"{kind}/{role}")
    style = style or styles.custom(card.get("style"))
    own = style is not None and not style.film  # eigene Worte statt eines Stils der Liste
    medium, more = (style.medium, style.more) if style is not None else ("", "")
    desc = _sentence(card.get("description") or "")
    if role == "back" and kind in ("person", "group"):
        desc = from_behind(desc)
    if triggers is not None and not with_main:
        stage = style.stage if style is not None else LORA_STAGE
        return " ".join(x for x in (lead_in(triggers, card.get("description") or ""), medium, more, LORA_MAIN[kind], stage,
                                    TAIL) if x)
    drawn = is_drawn(style)
    belongs = " ".join(f"{_sentence(ordinals([i]))[:-1]} shows something that belongs to {subject_of(card, drawn)}: "
                       f"{text.strip().rstrip('.')}." for i, text in things if text.strip())
    if not drawn:
        subject = subject_of(card)
        shown = [0] if with_main else list(mine)
        it = f"{subject} from {ordinals(shown)}" if shown else subject
        frame = info[2].replace("{It}", it[0].upper() + it[1:]).replace("{it}", it)
        if with_main and card.get("loras"):
            frame = frame.replace(" with a calm expression", "")
        lead = (medium if own else LORA_STYLE if with_main and card.get("loras") else
                " ".join(x for x in (medium, more, style.stage) if x) if style is not None else STYLE[kind])
        keep = (KEEP_ROLE.get((kind, role)) or KEEP[kind]) if with_main else KEEP_PHOTO[kind] if shown else ""
        return " ".join(x for x in (lead.rstrip(".") + ".", frame, desc, keep, belongs, TAIL) if x)
    figure = FIGURE[kind]
    stage = style.stage if not own else "" if re.search(r"\bbackground\b", medium, re.I) else LORA_STAGE
    if with_main:
        subject = subject_of(card, drawn)
        it = f"{subject} from the first image"
        frame = info[2].replace("{It}", it[0].upper() + it[1:]).replace("{it}", it).replace(" with a calm expression", "")
        film = f"{figure} of {style.film}, " if not own else ""
        lead = f"Reference picture of {film}in exactly the same style as the first image."
        medium = styles.without_faces(medium) if own else medium
        return " ".join(x for x in (lead, medium, more, frame, desc, KEEP_ROLE.get((kind, role)) or KEEP[kind], belongs, stage,
                                    TAIL) if x)
    face = style.face if kind in ("person", "group") else ""
    if mine:
        # Eigene Worte: Mit „as a character in the following style“ blieb das Gesicht fast ein Foto (23.12.2026)
        what = f"{figure}, drawn completely anew as part of this kind of artwork" if own else f"{figure} of {style.film}"
        lead, keep = f"Redesign {SUBJECT[kind]} from {ordinals(list(mine))} as {what}.", styles.LIKENESS[kind]
    else:
        lead, keep = f"Design of {figure} {'for this kind of artwork' if own else f'of {style.film}'}.", ""
    return " ".join(x for x in (lead, medium, face, more, desc, keep, belongs, LORA_MAIN[kind], stage, TAIL) if x)


def compose_sheet(images: dict[str, Path], kind: str, out: Path) -> dict[str, Any]:
    """Ein Blatt aus den gewählten Einzelbildern (seit 1.9.0, ohne KI): links groß Nahaufnahme oder Hauptbild, rechts
    die Ansichten nebeneinander, auf hellgrauem Grund in SHEET_W × SHEET_H wie das bisherige Charakterblatt; für
    Videomodelle mit Referenzbildern (MiniMax H3 <Picture 1>), die eine Figur aus einem Bild lernen. Gemalt wird im
    ComfyUI-venv (video_tools.py compose-sheet, Pillow), der Server hat kein Pillow."""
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
