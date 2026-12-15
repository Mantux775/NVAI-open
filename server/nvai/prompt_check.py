"""Prompt-Fallen für Videos mit LTX-2.5 (seit 1.9.8): Was der Prompt nennt, zeigt oder spielt LTX, auch verneint.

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


def warnings_payload(prompt: str) -> dict[str, Any]:
    found = video_prompt_warnings(prompt)
    return {"prompt_warnings": found} if found else {}
