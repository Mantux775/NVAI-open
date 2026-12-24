"""Prompt-Fallen für Videos mit LTX-2.5 (seit 1.9.8) und MiniMax H3 (minimax_prompt_warnings, seit 1.9.15).

LTX-2.5: Was der Prompt nennt, zeigt oder spielt LTX, auch verneint.

Gemessen (Test eines Nutzers mit 1.9.7, Dezember 2026): Ein Prompt, der auf „No cuts, music, or subtitles.“ endete,
bekam eingebrannte Untertitel mit Schreibfehlern. Bei CFG 1 (LTX-2.5 distilled) wirkt der Negativprompt nicht; der
einzige Weg ist, das Unerwünschte gar nicht zu nennen. Die Prüfung warnt nur, sie ändert nichts am Prompt.
"""
from __future__ import annotations

import re
from typing import Any

from .i18n import t

# Immer eine Falle: Untertitel und Bildunterschriften (die echten kommen aus der Textspur des Studios)
_ALWAYS = re.compile(r"\b(sub-?titles?|captions?|closed[- ]captions?|untertitel\w*)\b", re.I)
# Nur verneint eine Falle (Musik, Text, Schnitte dürfen sonst gewollt sein): „no music“, „without text“, „ohne Schnitt“
_NEGATED = re.compile(
    r"\b(no|not|never|without|none|kein\w*|ohne|nie)\b[^.;!?\n]{0,40}?\b(music|soundtrack|songs?|text|lettering|"
    r"words? on screen|logos?|watermarks?|cuts?|transitions?|musik|text\w*|schnitt\w*|logo\w*)\b", re.I)


def video_prompt_warnings(prompt: str) -> list[dict[str, str]]:
    """Warnungen zu einem Videoprompt: je Fund das Wort und ein Satz, was zu tun ist."""
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for m in _ALWAYS.finditer(prompt or ""):
        word = m.group(0)
        if word.lower() in seen:
            continue
        seen.add(word.lower())
        out.append({"word": word, "kind": "subtitles", "message": t(
            f"„{word}“ im Prompt: LTX-2.5 zeichnet Untertitel dann selbst ins Bild, auch verneint und mit "
            "Schreibfehlern. Den Satz streichen; echte Untertitel kommen aus der Textspur des Studios.",
            f"“{word}” in the prompt: LTX-2.5 then draws subtitles into the picture itself, even negated and "
            "misspelled. Delete the sentence; real subtitles come from the Studio's text track.")})
    for m in _NEGATED.finditer(prompt or ""):
        phrase = m.group(0)
        word = m.group(2)
        if word.lower() in seen or _ALWAYS.search(phrase):
            continue
        seen.add(word.lower())
        out.append({"word": phrase, "kind": "negated", "message": t(
            f"„{phrase}“: Was der Prompt nennt, bringt LTX-2.5 eher hinein, auch verneint; bei CFG 1 wirkt kein "
            "Negativprompt. Stattdessen positiv sagen, was zu hören oder zu sehen ist (etwa „Only his voice is "
            "heard in the quiet studio.“).",
            f"“{phrase}”: whatever the prompt names, LTX-2.5 tends to bring in, even negated; at CFG 1 no negative "
            "prompt works. Say positively what is heard or seen instead (e.g. “Only his voice is heard in the quiet "
            "studio.”).")})
    return out


# MiniMax H3 rechnet bei CFG 1 ohne Negativprompt; MiniMax und ComfyUI raten, nur Vorhandenes zu beschreiben
_MM_NEGATED = re.compile(r"\b(?:no|not|never|without|nobody|nothing|kein\w*|ohne|nicht|nie)\b[^.;:!?<\n]{0,45}", re.I)
_MM_CAMERA = re.compile(r"\b(camera|static shot|tracking shot|arc shot|zooms?|push(?:es)? in|pulls? out|pans?|tilts?|"
                        r"drone|pov|handheld|kamera\w*|schwenk\w*)\b", re.I)
# Sprechen ohne vorgegebene Worte gibt laut tela unverständliche Laute (skills/tela/models/minimax-h3.md: „produces gibberish audio“)
_MM_TALKS = re.compile(r"\b(says|said|speaks?|talks?|talking|speaking|shouts?|shouting|yells?|whispers?|whispering|sings?|"
                       r"singing|replies|exclaims|mutters|sagt|spricht|ruft|schreit|flüstert|singt|fragt|antwortet)\b", re.I)
MM_SHORT = 60  # Wörter der Bildbeschreibung; MiniMax' eigene Aufbereitung schreibt 200 bis 500
# „gleich groß an gleicher Stelle“ hält auch die Figur fest (Musikvideo 22./23.12.: Kopf 32 %, Körper 21 % von LTX-2.5)
_MM_FROZEN = re.compile(r"\b(?:stays?|remains?|keeps?) (?:exactly )?(?:the|at the) same size\b[^.]*", re.I)
_MM_LIVELY = re.compile(r"\b(screams?|screaming|sings?|singing|dances?|dancing|races?|racing|chases?|fights?|fighting|roars?|"
                        r"explodes?|headbang\w*|punk|rock|concert|shouts?|shouting|jumps?|jumping)\b", re.I)


def _mm_picture(prompt: str) -> str:
    """Nur die Bildbeschreibung, ohne Gesprochenes, Schrift in Anführungszeichen und die Felder für Ton und Musik."""
    text = re.sub(r"<d>.*?</d>", " ", prompt or "", flags=re.S)
    text = re.sub(r"[\"“„][^\"“”\n]{1,300}[\"“”]", " ", text)
    text = re.split(r"overall_soundscape:|non_diegetic_music:", text)[0]
    return text.split("integrated_multimodal_description:", 1)[-1]


def minimax_prompt_warnings(prompt: str) -> list[dict[str, str]]:
    """Hinweise zu einem MiniMax-Prompt: Rede ohne Worte, Verneintes, fehlende Kamera, knappe Beschreibung. Ändert nichts
    am Prompt."""
    picture = _mm_picture(prompt)
    words = len(re.findall(r"\w+", picture))
    if not words:
        return []
    out: list[dict[str, str]] = []
    talks = _MM_TALKS.search(picture)
    if talks and "<d>" not in prompt and not re.search(r"[\"“„«「]", prompt):
        out.append({"word": talks.group(0), "kind": "speech", "message": t(
            "Jemand spricht oder singt, aber die Worte fehlen: MiniMax macht daraus unverständliche Laute. Die Worte in "
            "Anführungszeichen dazuschreiben, z. B.: He says: \"Good morning.\"",
            "Someone speaks or sings but the words are missing: MiniMax turns that into unintelligible sounds. Add the words "
            "in quotation marks, e.g. He says: \"Good morning.\"")})
    for phrase in list(dict.fromkeys(m.group(0).strip() for m in _MM_NEGATED.finditer(picture)))[:3]:
        out.append({"word": phrase, "kind": "negated", "message": t(
            f"„{phrase}“: MiniMax H3 rechnet ohne Negativprompt (CFG 1), Genanntes kommt eher ins Bild. Lieber "
            "beschreiben, was stattdessen zu sehen ist.",
            f"“{phrase}”: MiniMax H3 has no negative prompt (CFG 1), whatever is named tends to appear. Better describe "
            "what is there instead.")})
    frozen, lively = _MM_FROZEN.search(picture), _MM_LIVELY.search(picture)
    if frozen and lively:
        out.append({"word": frozen.group(0).strip()[:80], "kind": "frozen", "message": t(
            f"„{frozen.group(0).strip()[:80]}“ hält bei MiniMax auch die Figur fest. Für eine lebhafte Szene („{lively.group(0)}“) "
            "weglassen, Mimik und Oberkörper mit Tempo beschreiben und die Kamera mitgehen lassen: „The camera shakes strongly "
            "with the car from beginning to end.“",
            f"“{frozen.group(0).strip()[:80]}” also freezes the person in MiniMax. For a lively scene (“{lively.group(0)}”) leave it "
            "out, describe face and upper body with a pace and let the camera live with the action: “The camera shakes strongly "
            "with the car from beginning to end.”")})
    if not _MM_CAMERA.search(picture):
        out.append({"word": "", "kind": "camera", "message": t(
            "Die Kamera ist nicht genannt, MiniMax wählt dann selbst. Ruhig: „The camera holds a static shot.“ Ruhig "
            "mitfahrend: „The camera moves rigidly with the car, so the driver stays the same size in the same place for the "
            "whole shot.“ Lebhaft: „The camera shakes strongly with the car from beginning to end.“",
            "The camera is not named, so MiniMax decides. Calm: “The camera holds a static shot.” Calm and travelling: “The "
            "camera moves rigidly with the car, so the driver stays the same size in the same place for the whole shot.” "
            "Lively: “The camera shakes strongly with the car from beginning to end.”")})
    if words < MM_SHORT:
        out.append({"word": "", "kind": "short", "message": t(
            f"Knappe Bildbeschreibung ({words} Wörter): Was offen bleibt, erfindet MiniMax. „Prompt ausbauen“ beschreibt "
            "Szene oder Startbild ausführlich im MiniMax-Format (rund 15 s).",
            f"Short picture description ({words} words): MiniMax invents what is left open. “Expand prompt” describes the "
            "scene or the start image in detail in the MiniMax format (about 15 s).")})
    return out


MINIMAX_FAMILIES = ("minimax_h3", "minimax_h3_fast")


def warnings_payload(prompt: str, family: str | None = None) -> dict[str, Any]:
    found = minimax_prompt_warnings(prompt) if family in MINIMAX_FAMILIES else video_prompt_warnings(prompt)
    return {"prompt_warnings": found} if found else {}
