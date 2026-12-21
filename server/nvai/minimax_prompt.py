"""MiniMax H3: Prompts im Format, das MiniMax vorgibt (seit 1.9.14).

MiniMax nennt die eigene Prompt-Aufbereitung (H3-Context-IR) entscheidend für die Qualität und beschreibt das Format im
Leitfaden der Modellkarte: drei Felder `integrated_multimodal_description` (Bild, Handlung, Kamera, Sprache der Zeit
nach, jede Einstellung als `[Shot n]`), `overall_soundscape` (Geräusche) und `non_diegetic_music` (Musik, die nur das
Publikum hört), Sprecher mit fester Kennung `(S1)`, Gesprochenes wörtlich in `<d>[Sprache] …</d>`, mit Start- oder
Endbild eine feste erste Zeile. Gemessen auf einer RTX 5060 Ti (docs/MINIMAX_QUALITY.md): gleiche Szene im Format statt
als Fließtext, Schärfe im Gesicht +32 % in 768p und +14 % in 1080p, keine Mehrzeit.

`to_h3` bringt einen Fließtext ohne Sprachmodell in diese Form: Es verteilt die Sätze auf die drei Felder, setzt
Gesprochenes in `<d>`-Klammern und erfindet nichts dazu. `expand_prompt(target="minimax")` schreibt das Format dagegen
mit dem Sprachmodell aus einer knappen Idee (prompt_targets.SYSTEM["minimax"]).
"""
from __future__ import annotations

import re
from typing import Any

FIELD = "integrated_multimodal_description:"
SOUND, MUSIC = "overall_soundscape:", "non_diegetic_music:"
# Ohne Geräusche im Text: neutral statt erfunden (der Leitfaden will N/A nur bei ausdrücklicher Stille)
NEUTRAL_SOUND = "Natural ambient sound of the scene and of the actions described."

# Gesprochenes in geraden, typografischen, deutschen und französischen Anführungszeichen (einfache nicht: Apostrophe)
_QUOTE = re.compile(r'"([^"\n]{1,400})"|“([^”\n]{1,400})”|„([^“”\n]{1,400})[“”]|«\s?([^»\n]{1,400}?)\s?»')
_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"“„«(\[])")
_SOUND_LEAD = re.compile(r"^(audio|sound|sounds|ambience|ambient sound|soundscape)\s*:\s*", re.I)
_SOUND_WORDS = re.compile(r"\b(we hear|you hear|can be heard|is heard|are heard|sounds? of|the sound|audible|noise|"
                          r"ambience|ambient)\b", re.I)
_MUSIC_WORDS = re.compile(r"\b(music|score|soundtrack)\b", re.I)
_DIEGETIC = re.compile(r"\b(plays|playing|radio|band|street musician|sings|singing|speaker|stereo)\b", re.I)
_SPEECH_VERB = re.compile(r"\b(says|said|asks|asked|shouts|shouted|calls out|calls|whispers|whispered|replies|"
                          r"replied|answers|answered|sings|tells|yells|exclaims|mutters|adds|speaks|cries)\b", re.I)
# Buchstaben ohne re.I: mit ihm passt das türkische „ı“ auch auf „I“ („I'm“ wurde Türkisch); Wörter mit (?i:…)
_LANGS = (
    ("Turkish", re.compile(r"[ğışİĞŞ]|(?i:\b(ben|sen|evet|hayır|merhaba|teşekkürler|nasılsın)\b)")),
    ("Spanish", re.compile(r"[ñ¿¡]|(?i:\b(estoy|aquí|gracias|hola|vamos|qué)\b)")),
    # Akzente allein reichen nicht („café“ steht auch in englischen Sätzen), darum französische Funktionswörter
    ("French", re.compile(r"(?i:\b(je|tu|nous|vous|c'est|suis|merci|oui|bonjour|très|pas)\b)")),
    ("German", re.compile(r"[äöüßÄÖÜ]|(?i:\b(ich|nicht|und|ist|du|wir|mein|meine|hier|schon|komm)\b)")),
)
_MUSIC_LEAD = re.compile(r"^(music|score|soundtrack)\s*:\s*", re.I)


def is_h3(text: str) -> bool:
    """Steht der Prompt schon im MiniMax-Format?"""
    return FIELD in (text or "")


def language(words: str) -> str:
    """Sprache des Gesprochenen für den Kennzeichner in `<d>[…]`; ohne Hinweis Englisch."""
    for name, pattern in _LANGS:
        if pattern.search(words):
            return name
    return "English"


def _sentences(text: str) -> tuple[list[str], list[str]]:
    """Sätze, mit Gesprochenem als Platzhalter (Satzzeichen darin trennen sonst mitten im Zitat)."""
    quotes: list[str] = []

    def keep(m: re.Match) -> str:
        quotes.append(next(g for g in m.groups() if g is not None).strip())
        # Endet das Gesprochene mit einem Satzzeichen, beginnt danach ein neuer Satz (Marke \x01)
        end = "\x01" if re.search(r"[.!?]$", quotes[-1]) else ""
        return f"\x00{len(quotes) - 1}\x00{end}"

    flat = " ".join(_QUOTE.sub(keep, text).split())
    parts = []
    for chunk in re.split(r"\x01\s+(?=[A-Z0-9])", flat):
        parts += _SENT.split(chunk.replace("\x01", ""))
    return [s.strip() for s in parts if s.strip()], quotes


def _restore(sentence: str, quotes: list[str]) -> str:
    return re.sub(r"\x00(\d+)\x00", lambda m: f"<d>[{language(quotes[int(m.group(1))])}] {quotes[int(m.group(1))]}</d>",
                  sentence)


def instruction(first: bool, last: bool, seconds: float | None) -> str:
    """Die feste erste Zeile samt Leerzeile, wenn Start- und/oder Endbild den Clip festlegen (Leitfaden von MiniMax)."""
    if first and last:
        return ("How the reference pictures align with the target video — Picture 1 (from Shot 1) aligns with the "
                f"0.00-second mark of the target video; Picture 2 (from Shot 1) aligns with the {seconds or 0:.2f}-second "
                "mark of the target video.\n\n")
    if first:
        return ("For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully "
                "referenced.\n\n")
    if last:
        return ("How the reference pictures align with the target video — <Picture 1> (from [Shot 1]) aligns with the "
                f"{seconds or 0:.2f}-second mark of the target video.\n\n")
    return ""


def speech_tags(text: str) -> str:
    """Gesprochenes in Anführungszeichen → `<d>[Sprache] …</d>`; bei genau einem Sprechakt die Kennung (S1) vor dem Verb.
    Für Antworten des Sprachmodells, das Rede oft in Anführungszeichen statt in `<d>`-Klammern schreibt."""
    if "<d>" in text:
        return text
    sentences, quotes = _sentences(text)
    if not quotes:
        return text
    talking = [i for i, s in enumerate(sentences) if "\x00" in s]
    verbs = sum(len(_SPEECH_VERB.findall(sentences[i])) for i in talking)
    if len(talking) == 1 and verbs == 1 and "(S1)" not in sentences[talking[0]]:
        sentences[talking[0]] = _SPEECH_VERB.sub(lambda m: f"(S1) {m.group(0)}", sentences[talking[0]], count=1)
    return " ".join(_restore(s, quotes) for s in sentences)


def to_h3(text: str, first: bool = False, last: bool = False, seconds: float | None = None) -> str:
    """Fließtext → MiniMax-Format, ohne etwas hinzuzuerfinden. `first`/`last`: Start- bzw. Endbild vorhanden; `seconds`:
    Länge des Clips (für die Zeile zum Endbild)."""
    text = (text or "").strip()
    if not text or is_h3(text):
        return text
    sentences, quotes = _sentences(text)
    picture: list[str] = []
    sound: list[str] = []
    music: list[str] = []
    for s in sentences:
        spoken = "\x00" in s
        lead = _SOUND_LEAD.match(s)
        if lead and not spoken:
            sound.append(s[lead.end():].strip())
        elif not spoken and _MUSIC_WORDS.search(s) and not _DIEGETIC.search(s):
            lead_m = _MUSIC_LEAD.match(s)
            music.append(s[lead_m.end():].strip() if lead_m else s)
        elif not spoken and _SOUND_WORDS.search(s):
            sound.append(s)
        else:
            picture.append(s)
    # Genau ein Sprechakt (ein Verb des Sagens bei Gesprochenem): dessen Sprecher bekommt die Kennung (S1) vor dem Verb.
    # Bei zweien bleibt es ohne Kennung, eine falsche wäre schlimmer als keine.
    talking = [i for i, s in enumerate(picture) if "\x00" in s]
    verbs = sum(len(_SPEECH_VERB.findall(picture[i])) for i in talking)
    if len(talking) == 1 and verbs == 1 and "(S1)" not in picture[talking[0]]:
        picture[talking[0]] = _SPEECH_VERB.sub(lambda m: f"(S1) {m.group(0)}", picture[talking[0]], count=1)
    body = " ".join(_restore(s, quotes) for s in picture) or _restore(" ".join(sentences), quotes)
    head = instruction(first, last, seconds)
    snd = " ".join(_restore(s, quotes) for s in sound if s) or NEUTRAL_SOUND
    mus = " ".join(_restore(s, quotes) for s in music if s) or "N/A"
    return f"{head}{FIELD} [Shot 1] {body}\n\n{SOUND} {snd}\n\n{MUSIC} {mus}"


def for_job(entry: dict[str, Any], p: dict[str, Any]) -> tuple[str | None, dict[str, Any]]:
    """Für einen MiniMax-FL2VA-Auftrag: der Prompt im MiniMax-Format, wenn er nicht schon so geschrieben ist (Schalter
    `minimax_format`, Vorgabe an). Ref2VA, H3-Tiny und Ripple haben eigene Formen und bleiben, ebenso Prompts mit
    Abschnitten je Fenster (` || `). Gibt (Prompt oder None, Metadaten für das Asset)."""
    from . import minimax
    if entry.get("workflow") not in (minimax.WORKFLOW, getattr(minimax, "WORKFLOW_FAST", minimax.WORKFLOW)):
        return None, {}
    prompt = str(p.get("prompt") or "")
    if p.get("ripple") or not prompt.strip() or " || " in prompt:
        return None, {}
    first = bool(p.get("start_image") or p.get("image_asset_id"))
    last = bool(p.get("end_image") or p.get("end_image_asset_id"))
    frames = int(p.get("frames") or getattr(minimax, "DEFAULT_FRAMES", 124))
    seconds = frames / float(p.get("fps") or 24)
    if is_h3(prompt):
        # Schon im Format (etwa von expand_prompt(target="minimax")): mit Start- oder Endbild fehlt dann oft die
        # vorgeschriebene erste Zeile, die das Sprachmodell nicht kennt
        if (first or last) and not prompt.lstrip().startswith(("For the target video", "How the reference pictures")):
            sent = instruction(first, last, seconds) + prompt.lstrip()
            return sent, {"prompt_format": "minimax", "prompt_sent": sent}
        return None, {"prompt_format": "minimax"}
    if p.get("minimax_format") is False:
        return None, {"prompt_format": "plain"}
    sent = to_h3(prompt, first=first, last=last, seconds=seconds)
    return sent, {"prompt_format": "minimax", "prompt_sent": sent}
