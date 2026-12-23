"""Langes Video aus einem Szenario (seit 1.6.0).

Der Nutzer schreibt die ganze Handlung und die gewünschte Länge. Das Sprachmodell (derselbe Upsampler wie beim
Prompt-Ausbauen, Ziel „storyboard“ in prompt_targets.py) teilt sie in Einstellungen von 3 bis 5 Sekunden: je eine Zeile
mit Länge, Schnitt (NEW) oder Anschluss (CONT), Bild-Prompt im Aufbau von Lightricks und dem gesprochenen Satz. Der
Assistent im Studio legt daraus Szenen an: Anschlüsse setzen den Clip davor über die Latent-Kette fort (die letzten 25
Bilder gehen ein, chain_from), ein Schnitt bekommt ein eigenes Startbild, auf Wunsch aus der Figurenvorlage.

Gegen Drift: Höchstens MAX_CONT Anschlüsse hintereinander, dann ein Schnitt mit neuem Startbild (jede Kette trägt
Farbe, Gesicht und Schärfe ein Stück weiter weg vom Anfang). Lange Szenarien laufen in Teilen (SHOTS_PER_CALL je
Aufruf, das Modell schreibt höchstens 3584 Token); der nächste Teil kennt das Ende des vorigen.

Erzeugt, unterbrochen und fortgesetzt wird wie jedes Studio-Projekt: Jede fertige Szene ist ein Take im Projekt,
„Erzeugen“ rechnet nur, was fehlt, und ein abgebrochener Clip setzt nach seiner letzten gesicherten Stufe fort
(resume.py).
"""
from __future__ import annotations

import re
from typing import Any

CLIP_MIN, CLIP_MAX = 3, 5
CLIP_DEFAULT = 4
MAX_SECONDS = 300            # fünf Minuten; im Studio geht mehr, im Assistenten nicht
SHOTS_PER_CALL = 14          # je Aufruf des Sprachmodells (14 Zeilen mit 70 Wörtern passen sicher in 3584 Token)
MAX_CONT = 4                 # danach ein Schnitt mit neuem Startbild

_LINE = re.compile(
    r"^\s*[\[(]?\s*(\d{1,3})\s*[\])\.:]\s*"          # [3]
    r"(\d+(?:[.,]\d+)?)\s*(?:s\b|sec\w*|seconds?)?\s*\|\s*"  # 4 |
    r"(?:([A-Za-z]+)\s*(?:\||$)\s*)?"                 # NEW | (fehlte im Rauchtest 5.12. ganz: dann ein Schnitt)
    r"(.*)$")                                         # Bild | Satz (Bild auch erst in den Zeilen danach)
# Kopf der nächsten Einstellung mitten in der Zeile (alle Einstellungen in einer Zeile, gemessen 5.12.)
_NEXT_HEAD = re.compile(r"(?<=\S)\s+(?=[\[(]\s*\d{1,3}\s*[\])]\s*\d+(?:[.,]\d+)?\s*(?:s\b|sec\w*|seconds?)?\s*\|)")
# Platzhalter, die das Modell aus der Formbeschreibung abschreibt
_PLACEHOLDER = re.compile(r"^\s*<?(picture|image|visual)>?\s*(\|\s*<?(speech|dialogue|line)>?\s*)?$", re.I)
# Sätze ohne Inhalt fürs Bild: „No dialogue.“, „Nobody speaks.“
_NO_SPEECH = re.compile(r"(?:^|(?<=[.!?]))\s*(?:no (?:additional |further |more |other )?(?:dialogue|speech|"
                        r"one speaks)|nobody speaks|silence|there is no dialogue|"
                        r"[^.!?\"“„]{0,60}\bdialog(?:ue)? (?:is|remains) (?:absent|empty|silent))[^.!?]*[.!?]?", re.I)
# Ein Satz mit wörtlicher Rede im Bildtext: wer spricht und was
_SPOKEN = re.compile(r"(?:^|(?<=[.!?]))\s*([^.!?\"“„]{0,240}?\b(?:says?|said|asks?|calls?|shouts?|whispers?|replies|"
                     r"answers?)\b[^\"“„]{0,40}?)[:,]?\s*[\"“„]([^\"“”„]{2,})[\"”“]", re.I)
_LENGTH_NOTE = re.compile(r",?\s*\b\d(?:\s*[–-]\s*\d)?\s*(?:s|sec|secs|seconds?)\b\s*:", re.I)
_QUOTED = re.compile(r"[\"“„”«»]([^\"“„”«»]{2,})[\"“„”«»]")
_NONE = {"-", "–", "—", "none", "nobody", "no one", "n/a", "silence", "(none)", "nothing"}
_PARA = re.compile(r"\n\s*\n")
_SENT = re.compile(r"(?<=[.!?…])\s+")


def shot_count(seconds: float) -> int:
    return max(1, round(float(seconds) / CLIP_DEFAULT))


def parts(scenario: str, seconds: float) -> list[tuple[str, float]]:
    """Szenario in Teile für je einen Aufruf: an Absätzen, sonst an Sätzen, mit einer Länge je Teil nach seinem Anteil
    am Text. Ein Teil endet nie mitten im Satz."""
    text = scenario.strip()
    n = shot_count(seconds)
    if n <= SHOTS_PER_CALL:
        return [(text, float(seconds))]
    pieces = [p.strip() for p in _PARA.split(text) if p.strip()]
    if len(pieces) < 2:
        pieces = [s.strip() for s in _SENT.split(text) if s.strip()]
    groups = max(2, -(-n // SHOTS_PER_CALL))
    total = sum(len(p) for p in pieces) or 1
    want = total / groups
    out: list[list[str]] = [[]]
    size = 0
    for p in pieces:
        if out[-1] and size + len(p) / 2 > want and len(out) < groups:
            out.append([])
            size = 0
        out[-1].append(p)
        size += len(p)
    chunks = ["\n\n".join(g) for g in out if g]
    return [(c, float(seconds) * len(c) / sum(len(x) for x in chunks)) for c in chunks]


def compose(part: str, seconds: float, style: str = "", character: str = "", previous: str = "") -> str:
    """Nutzernachricht für das Ziel „storyboard“."""
    n = shot_count(seconds)
    lines = [f"Total length of this part: {round(seconds)} seconds in about {n} shots of 3 to 5 seconds."]
    if style.strip():
        lines.append(f"Visual style of every shot: {style.strip()}")
    figures = [x.strip() for x in character.splitlines() if x.strip()]
    if len(figures) == 1:
        lines.append(f"Main character, with the same look in every shot: {figures[0]}")
    elif figures:  # je Zeile eine Figur, „Name: Aussehen“ (seit 1.10.0)
        lines.append("Characters, each with the same look in every shot. Call them by exactly these names in every picture they "
                     f"appear in and as the speaker of their lines: {' | '.join(figures)}")
    if previous.strip():
        lines.append(f"The film so far ends with this shot (continue the story from there): {previous.strip()}")
    lines += ["Scenario:", part.strip(), "", f"Write the lines now, from [1] to about [{n}]."]
    return "\n".join(lines)


def _speech(raw: str) -> tuple[str, str]:
    """(Satz, Sprecher) aus der vierten Spalte: zitierter Text ist der Satz, der Rest nennt, wer spricht."""
    raw = raw.strip()
    if raw.lower().strip(" .") in _NONE or not raw:
        return "", ""
    quoted = _QUOTED.findall(raw)
    if quoted:
        line = " ".join(q.strip() for q in quoted)
        who = _QUOTED.sub("", raw)
        who = re.sub(r"\b(says?|said|speaks?|asks?|shouts?|whispers?|calls?|replies)\b.*$", "", who, flags=re.I)
        return line, who.strip(" :,-–—()")
    return raw.strip("\"' "), ""


def _split_speech(picture: str) -> tuple[str, str, str]:
    """Steht die Rede im Bildtext (das Modell schreibt sie oft dort hinein), wird sie herausgelöst: (Bild ohne Zitat und
    Sprecher, Satz, Sprecher). Die Handlung im selben Satz bleibt („He rests one arm around her shoulders and says: …“ →
    „He rests one arm around her shoulders.“). „No dialogue.“ fällt weg."""
    picture = _NO_SPEECH.sub("", picture).strip()
    m = _SPOKEN.search(picture)
    if not m:
        return picture, "", ""
    clause = m.group(1)
    verb = re.search(r"\b(says?|said|asks?|calls?|shouts?|whispers?|replies|answers?)\b", clause, re.I)
    before = clause[:verb.start()] if verb else clause
    who = _speaker(before.strip(" ,:;-–—"))
    keep = before
    if who and keep.rstrip().endswith(who):
        keep = keep.rstrip()[:-len(who)]           # „…, then the fisherman“ → „…, then“
    keep = re.sub(r"(?:\s*(?:,|;|\band\b|\bthen\b))+\s*$", "", keep.rstrip(), flags=re.I).strip()
    if keep and who and keep.lower() == who.lower():
        keep = ""
    if keep and not keep.endswith((".", "!", "?")):
        keep += "."
    end = m.end()
    if not m.group(2).rstrip().endswith((".", "!", "?", "…")):
        # „… says "Hello", smiling.“: der Satz endet erst nach dem Zitat
        tail = re.match(r"[^.!?]{0,60}[.!?]", picture[end:])
        end += tail.end() if tail else 0
    rest = (picture[:m.start(1)] + " " + keep + " " + picture[end:]).strip()
    return " ".join(rest.split()), m.group(2).strip(), who


def _speaker(before: str) -> str:
    """Wer spricht: der letzte Satzteil vor „says“, wenn er wie ein Subjekt aussieht („the old man“, „his
    granddaughter“, „she“); sonst leer (der Assistent nimmt dann den Namen der Figur)."""
    parts = [x.strip() for x in re.split(r",|;|\band\b|\bthen\b", before) if x.strip()]
    if not parts:
        return ""
    words = parts[-1].split()
    end = re.search(r"\b(he|she|they)\s*$", parts[-1], re.I)  # „… toward the camera as he“
    if end and len(words) > 1:
        return end.group(1)
    if words[0].lower() in ("he", "she", "they", "i", "we"):
        return words[0] if len(words) > 1 else parts[-1]
    if len(words) <= 5 and words[0].lower() in ("the", "his", "her", "their", "a", "an", "old", "young", "little"):
        return parts[-1]
    # „… as he raises his face toward the camera and says“: Subjekt des vorigen Verbs (Rauchtest 5.12.)
    if re.search(r"\b(?:and|then)\s*$", before.strip(), re.I):
        pron = re.findall(r"\b(he|she|they)\b", parts[-1], re.I)
        if pron:
            return pron[-1]
    return ""


def parse(text: str) -> list[dict[str, Any]]:
    """Einstellungen aus „[n] Sekunden | NEW/CONT | Bild | Satz“. Das Bild darf auch in den Zeilen nach der Kopfzeile
    stehen (gemessen 5.12.: das Modell schrieb „[1] 4 | NEW | picture | speech“ und darunter den Absatz), die Rede auch
    im Bildtext. Unlesbares fällt weg."""
    found: list[tuple[re.Match[str], list[str]]] = []
    for raw in _NEXT_HEAD.sub("\n", text).splitlines():
        line = raw.strip().strip("*`").strip()
        m = _LINE.match(line)
        if m:
            found.append((m, []))
        elif line and found:
            found[-1][1].append(line)
    shots: list[dict[str, Any]] = []
    for m, more in found:
        try:
            secs = float(m.group(2).replace(",", "."))
        except ValueError:
            secs = CLIP_DEFAULT
        kind = (m.group(3) or "NEW").upper()
        head = (m.group(4) or "").strip()
        if _PLACEHOLDER.match(head):
            head = ""
        # Zeilen danach gehören nur dann zum Bild, wenn die Kopfzeile selbst keins hat (sonst sind es Anmerkungen)
        body = " ".join([head, *more]).strip() if not head else head
        cols = [c.strip() for c in body.split(" | ")] if " | " in body else [body]
        # „… the bow. -“: leere Rede ohne Trenner angehängt (gemessen 5.12.)
        picture = re.sub(r"\s+[-–—]\s*$", "", cols[0].strip()).strip().strip('"')
        # „…, 3–5 seconds: …“ aus der Anfrage abgeschrieben (gemessen 5.12.), nur am Anfang
        picture = _LENGTH_NOTE.sub(":", picture[:90], count=1) + picture[90:]
        line, who = _speech(" | ".join(cols[1:])) if len(cols) > 1 else ("", "")
        if not line:
            picture, line, who = _split_speech(picture)
        if len(picture.split()) < 4:
            continue
        shots.append({"seconds": min(CLIP_MAX, max(CLIP_MIN, round(secs))),
                      "continues": kind.startswith("CONT") or kind in ("C", "CONTINUE", "CONTINUES"),
                      "prompt": picture, "line": line.strip().rstrip(",;"), "speaker": who})
    return shots


def fallback(part: str, seconds: float) -> list[dict[str, Any]]:
    """Ohne lesbares Drehbuch: Sätze gleichmäßig auf die Einstellungen verteilen; derselbe Absatz läuft als Anschluss
    weiter, ein neuer Absatz beginnt mit einem Schnitt. Die Prompts sind dann die Sätze selbst (der Assistent übersetzt
    sie wie jede eigene Eingabe)."""
    n = shot_count(seconds)
    paras = [[s.strip() for s in _SENT.split(p) if s.strip()] for p in _PARA.split(part.strip()) if p.strip()]
    sents = [(i, s) for i, p in enumerate(paras) for s in p] or [(0, part.strip())]
    n = max(1, min(n, len(sents)))
    out = []
    for k in range(n):
        group = sents[k * len(sents) // n:(k + 1) * len(sents) // n] or [sents[-1]]
        out.append({"seconds": CLIP_DEFAULT, "continues": k > 0 and group[0][0] == out[-1]["para"],
                    "prompt": " ".join(s for _, s in group), "line": "", "speaker": "", "para": group[-1][0]})
    for s in out:
        s.pop("para", None)
    return out


def normalize(shots: list[dict[str, Any]], seconds: float) -> list[dict[str, Any]]:
    """Erste Einstellung ist ein Anfang (kein Anschluss), nach MAX_CONT Anschlüssen ein Schnitt, Längen 3 bis 5 s und
    zusammen möglichst die gewünschte Länge (in ganzen Sekunden je Einstellung)."""
    out = [dict(s) for s in shots]
    run = 0
    for i, s in enumerate(out):
        s["continues"] = bool(s.get("continues")) and i > 0
        run = run + 1 if s["continues"] else 0
        if run > MAX_CONT:
            s["continues"] = False
            s["reanchor"] = True  # Schnitt gegen Drift, nicht aus dem Drehbuch
            run = 0
    diff = round(float(seconds)) - sum(s["seconds"] for s in out)
    step = 1 if diff > 0 else -1
    while diff and out:
        moved = False
        for s in out:
            if not diff:
                break
            if CLIP_MIN <= s["seconds"] + step <= CLIP_MAX:
                s["seconds"] += step
                diff -= step
                moved = True
        if not moved:
            break
    return out
