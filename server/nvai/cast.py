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


def subject_of(card: dict[str, Any]) -> str:
    """Wie eine Karte im Prompt heißt, wenn ihr Bild mitgeht: „the person from the first image“, mit LoRA „the
    character …“ (die Figur ist nicht immer ein Mensch)."""
    kind = card.get("kind") or "person"
    return "the character" if kind == "person" and card.get("loras") else SUBJECT.get(kind, "the person")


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


def build_prompt(card: dict[str, Any], role: str, with_main: bool, triggers: list[str] | None = None) -> str:
    """Vollständiger englischer Prompt einer Ansicht: Stil, Bildausschnitt, Beschreibung, was gleich bleibt.
    with_main: das gewählte Hauptbild geht als erstes Bild mit (alle Ansichten außer dem Hauptbild selbst).
    triggers (seit 1.9.15): das Hauptbild rechnet mit der LoRA der Karte, das sind ihre Trigger-Wörter."""
    kind = card.get("kind") or "person"
    info = role_info(kind, role)
    if info is None:
        raise ValueError(f"{kind}/{role}")
    own = (card.get("style") or "").strip()
    if triggers is not None and not with_main:
        return " ".join(x for x in (lead_in(triggers, card.get("description") or ""), own.rstrip(".") + "." if own else "",
                                    LORA_MAIN[kind], "" if own else LORA_STAGE, TAIL) if x)
    subject = subject_of(card)
    it = f"{subject} from the first image" if with_main else subject
    frame = info[2].replace("{It}", it[0].upper() + it[1:]).replace("{it}", it)
    if with_main and card.get("loras"):
        frame = frame.replace(" with a calm expression", "")
    style = own or (LORA_STYLE if with_main and card.get("loras") else STYLE[kind])
    desc = (card.get("description") or "").strip()
    parts = [style.rstrip(".") + ".", frame]
    if desc:
        parts.append(desc[0].upper() + desc[1:].rstrip(".") + ".")
    if with_main:
        parts.append(KEEP_ROLE.get((kind, role)) or KEEP[kind])
    parts.append(TAIL)
    return " ".join(parts)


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
                           str(SHEET_H)], capture_output=True, text=True, timeout=300,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError(proc.stderr.strip()[-400:] or "compose-sheet")
    return json.loads(proc.stdout.strip().splitlines()[-1])
