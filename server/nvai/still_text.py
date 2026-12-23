"""Video-Prompt als Bildbeschreibung fürs Startbild („Startbild erzeugen“ ohne eigenen Text).

Weg fallen Ton, Gesprochenes (Anführungszeichen landen sonst als Schrift im Bild), Kamera- und Bewegungssätze und alles, was erst später
im Clip geschieht („Then …“). Bis 1.9.16 fiel dabei jeder Satz mit „says“, „sings“ oder „talking“ ganz weg, oft der mit der Person: Aus „a woman
in a navy blue coat sits at a café table talking on her phone“ wurde ein Startbild ohne Frau. Seit 1.10.0 geht nur der Teil über den Ton;
wer singt, ruft oder redet, ist zu sehen und bleibt."""
from __future__ import annotations

import re

from . import minimax_prompt

FULL_FRAME = "The picture fills the whole frame from edge to edge."

# Kamera- und Bewegungssätze (seit 1.9.5): ins Standbild übernommen zeichnete FLUX „The camera is mounted on a steel arm …“ als Halterung ins
# Bild; die Blickrichtung im ersten Satz („from a camera bolted to the hood“) bleibt. „Then …“ (seit 1.9.16) erzählt, was erst später
# geschieht: Mit dem Satz im Bildtext lachten die Kinder schon im Startbild, obwohl ihr Staunen erst im Clip ins Lachen übergehen sollte
_MOTION = re.compile(r"^(?:(?:The|Static|Fixed|Handheld|Statische|Die) (?:camera|kamera)|Camera:|Kamera:|Locked[- ]off|The framing|"
                     r"Everything is already in motion|The drone keeps|Then|After that|Afterwards|A moment later|Suddenly|Right after|"
                     r"(?:Next|Finally|At the end),|Dann|Danach|Kurz darauf|Plötzlich|Schließlich)(?!\w)", re.I)
# Im ersten Satz steht meist, wer und wo: Von „The camera follows a woman in a red coat …“ bleibt die Frau
_CAMERA_ON = re.compile(r"^The camera\s+(?:\w+ly\s+)?(?:follows|tracks|films|shows|watches|captures|circles(?:\s+around)?|orbits|frames|"
                        r"(?:glides|moves|flies|drifts|pushes|pans|travels|dollies)\s+(?:slowly\s+)?(?:in\s+on|past|along|over|through|across|"
                        r"towards?|around|behind))\s+", re.I)
_TRACKING = re.compile(r"^(?:An?\s+)?(?:\w+\s+)?tracking shot\b", re.I)

_VERB = (r"(?:says?|said|saying|asks?|asking|shouts?|shouting|calls?(?:\s+out)?|calling|whispers?|whispering|replies|answers?|sings?|singing|"
         r"tells?|yells?|exclaims?|mutters?|murmurs?|adds?|speaks?|speaking|cries|announces?|"
         r"sagt|sagen|fragt|ruft|rufen|flüstert|antwortet|schreit|singt|spricht|erklärt|meint)")
# Anfang der Wendung, die zur Rede führt: „…, and right away she says in a warm voice: “…”“
_SPEECH = re.compile(r"(?:^|[,;]\s*|\s+)(?:(?:and|then|while|as|who|und|dann|während|der|die)\s+)?(?:(?:right away|suddenly|now|\w+ly|"
                     r"sofort|plötzlich)\s+)?(?:(?:he|she|they|it|er|sie)\s+)?(?:\w+ly\s+)?\b" + _VERB + r"\b(?:(?!\x00).)*$", re.I | re.S)
_VOICE = re.compile(r",?\s*\b(?:in|with|mit|at the top of)\s+(?:(?:an?|the|his|her|their|einer|seiner|ihrer)\s+)?(?:[\w-]+,?\s+){0,7}"
                    r"(?:voices?|stimme)\b", re.I)
# Wer zu sehen ist: Steht das vor dem ersten Wort über den Ton, geht nur der Teil über den Ton weg, sonst der ganze Satz. Besitzwörter
# zählen nicht („toaster pops under her voice“)
_PERSON = re.compile(r"\b(?:he|she|they|\w*(?:man|men)|girls?|boys?|child|children|kids?|people|person|crowd|couple|drivers?|singers?|"
                     r"dancers?|soldiers?|officers?|teachers?|players?|musicians?|\w+ists?|er|sie|\w*(?:mann|männer|frau|frauen)|junge|"
                     r"mädchen|kinder|leute|menschen)\b", re.I)
# Anführungszeichen ohne Verb des Sagens davor oder dahinter sind Schrift oder ein Name („a big "ERROR" message“)
_SPOKEN = re.compile(r"\b" + _VERB + r"\b|\b(?:voices?|narrat\w*|speaker|dialogue|chant\w*|stimmen?|sprecher\w*|erzähler\w*)\b", re.I)
_HEARS = re.compile(r",?\s*\b(?:and|while|as\s+(?:he|she|they)|und)\s+(?:\w+ly\s+)?(?:hears?|hört)\b[^,;]*", re.I)
_LEAD = re.compile(r"^\W*(?:audio|sounds?|sound effects?|music|soundtrack|score|ambience|ambient sounds?|soundscape|sfx|voice[- ]?over|"
                   r"ton|geräusche?|musik|klang\w*|atmo|sprecher(?:in)?|erzähler(?:in)?)\s*(?:[:–]|-\s)", re.I)
_SOUND = re.compile(r"\b(?:sounds?|sounding|audio|hears?|heard|hearing|audible|voices?|voice-over|music|noises?|noisy|silence|loud|"
                    r"murmur\w*|rumbl\w*|narrator|narration|speech|dialogue|geräusche?\w*|hört|hören|musik|stimmen?|stille|klänge?)\b", re.I)
_ONLY_HEARD = re.compile(r"\b(?:is|are|can be|only)\s+(?:\w+\s+)?(?:heard|audible)\b|\b(?:the\s+)?sounds?\s+of\b|\bzu hören\b|\bhört man\b", re.I)
_NOTHING = re.compile(r"^(?:(?:he|she|they|it|er|sie|and|und|the|a|an|now|then|right away)\b\W*)*(?:" + _VERB + r"\W*)?$", re.I)


def _without_speech(s: str) -> str:
    """Satz ohne das Gesprochene (Platzhalter \\x00n\\x00) und ohne die Wendung davor; was die Person sonst tut, bleibt."""
    while "\x00" in s:
        before, rest = s.split("\x00", 1)
        after = rest.split("\x00", 1)[1] if "\x00" in rest else ""
        before = before.rstrip(" :,;–-")
        cut = _SPEECH.search(before)
        head = (before[:cut.start()] if cut else before).rstrip(" :,;–-")
        if cut and not head:     # „He says “…” and waves“: das Subjekt behalten
            who = re.match(r"(?:He|She|They|It|Er|Sie)\b", before, re.I)
            head = who.group(0) if who else ""
        tail = re.sub(r"^[\s.,;:!?]*(?:(?:and|while|und)\s+)?", "", after)
        if not head:             # „“…”, says the old fisherman and lifts his cap“
            tail = re.sub(rf"^{_VERB}\s+", "", tail, flags=re.I)
            tail = re.sub(r"^((?:the|an?|der|die|das|eine?)\s+(?:[\w-]+\s+){1,5}?)(?:and|und)\s+", r"\1", tail, flags=re.I)
        s = f"{head} {tail}".strip() if len(head.split()) < 2 else ", ".join(x for x in (head, tail) if x)
    return s


def _signs(s: str) -> str:
    """Schrift und Namen in Anführungszeichen (\\x02n\\x02) von Gesprochenem (\\x00n\\x00) trennen."""
    def kind(m: re.Match) -> str:
        spoken = _SPOKEN.search(s[:m.start()]) or re.match(r"[\s,]*" + _VERB + r"\b", s[m.end():], re.I) or not s[:m.start()].strip(" :–-")
        return m.group(0) if spoken else f"\x02{m.group(1)}\x02"
    return re.sub(r"\x00(\d+)\x00", kind, s)


def _visible(s: str, first_one: bool) -> str:
    """Der sichtbare Teil eines Satzes, leer = handelt nur vom Ton. Der erste Satz des Prompts trägt Ort und Person."""
    if _LEAD.match(s) or _ONLY_HEARD.search(s):
        return ""
    whole = s.rstrip(" .!?")
    s = _HEARS.sub("", _VOICE.sub("", _without_speech(_signs(whole)))).rstrip(" .!?,;:")
    if not s or _SOUND.search(" ".join(s.split()[:4])):   # „We hear …“, „The loud engine …“, „Soft piano music plays“
        return ""
    heard = _SOUND.search(s)
    if heard and not first_one and not _PERSON.search(s[:heard.start()]):   # „A sharp click, then the first loud chords …“
        return ""
    first, *others = re.split(r"([,;]\s+)", s)
    for sep, clause in zip(others[::2], others[1::2]):
        if not _SOUND.search(clause):
            first += sep + clause
    if first != whole and (_NOTHING.match(first) or " " not in first):   # „He speaks“ nach „in a low voice“: nichts zu sehen
        return ""
    return first[:1].upper() + first[1:] + "."


def still_prompt(text: str) -> str:
    """Ein Prompt im Format von MiniMax (seit 1.9.16) gibt nur seine erste Einstellung her: Die Feldnamen und die Felder über Ton und
    Musik standen vorher mit im Bildtext. Am Ende steht der Satz gegen schwarze Balken wie in den Startbildern des Assistenten."""
    if minimax_prompt.is_h3(text):
        text = minimax_prompt.first_shot(text)
    # Schrift, die im Bild stehen soll („a wooden sign reads "Bakery"“, seit 1.9.16), ist keine Rede und bleibt
    parts, quotes = minimax_prompt._sentences(text)
    kept: list[str] = []
    for i, s in enumerate(parts):
        if i == 0:
            s = _TRACKING.sub("Shot", s) if len(s.split()) > 5 else s
            on = _CAMERA_ON.match(s)
            s = s[on.end():] if on and len(s[on.end():].split()) > 3 else s
        if not _MOTION.match(s) and not _TRACKING.match(s) and (seen := _visible(s, i == 0)):
            kept.append(seen)
    sign = lambda x: re.sub(r"\x02(\d+)\x02", lambda m: f'"{quotes[int(m.group(1))]}"', x)
    out = sign(" ".join(kept)) or sign(re.sub(r"\x00\d+\x00", "", " ".join(parts)).strip(" :,;–-")) or text.strip()
    return out if FULL_FRAME in out else f"{out} {FULL_FRAME}"
