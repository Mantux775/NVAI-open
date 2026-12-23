"""Angaben einer Charakterkarte je Art (seit 1.10.0; Nutzer 23.12.2026: „neben "Kind" (Art des characters) wennes ein
character ist, soll es fragen mänlich weiblich, den alter. das wird in den promts übernommen. sonnst kommt ein junge aus dem
Papa raus, wenn ich den default promt nicht ergänze. genau so ein system auch für andere wie Prop oder Vehicle oder group“).

Eine Karte trägt in facts, was das Modell sonst raten müsste: bei Figuren Wesen, Geschlecht und Alter, bei Fahrzeugen Typ,
Baujahr, Farbe, Zustand und Lenkradseite, bei Requisiten Typ, Größe, Material, Farbe und Zustand, bei Gruppen Anzahl, wer,
Alter und Rolle. Alles freiwillig. looks() macht daraus mit der Beschreibung einen englischen Text, der überall steht, wo
bis 1.9.16 nur die Beschreibung stand (Hauptbild, Ansichten, Startbilder, Assistent); noun() nennt die Figur beim Wort
(„the man from the first image“ statt „the person“). Was die Beschreibung schon sagt, steht nicht doppelt da: „a 42-year-old
man. A man with …“ lasen Bildmodelle sonst als zwei Männer.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Fact:
    """Eine Angabe: Auswahl (choices), Zahl (number: von, bis) oder kurzer Text."""
    key: str
    choices: tuple[str, ...] = ()
    number: tuple[int, int] | None = None

    @property
    def type(self) -> str:
        return "choice" if self.choices else "number" if self.number else "text"


CONDITIONS = ("new", "clean", "used", "worn", "broken")
FACTS: dict[str, tuple[Fact, ...]] = {
    # stage statt age bei Tieren und Wesen: Ein Hund ist mit 12 alt, ein Drache mit 300 jung
    "person": (Fact("being", ("human", "animal", "creature")), Fact("gender", ("male", "female")), Fact("age", number=(0, 120)),
               Fact("stage", ("young", "adult", "old"))),
    "vehicle": (Fact("type"), Fact("era"), Fact("color"), Fact("condition", CONDITIONS), Fact("drive", ("left", "right"))),
    "prop": (Fact("type"), Fact("size"), Fact("material"), Fact("color"), Fact("condition", CONDITIONS)),
    "group": (Fact("count", number=(2, 40)), Fact("who", ("men", "women", "mixed", "children")),
              Fact("ages", ("young", "adult", "old", "mixed")), Fact("role")),
}
TEXT_MAX = 80


def catalog() -> dict[str, list[dict[str, Any]]]:
    """Für Oberfläche und MCP: Angaben je Art (die Beschriftungen macht die Oberfläche)."""
    return {kind: [{"key": f.key, "type": f.type, **({"choices": list(f.choices)} if f.choices else {}),
                    **({"min": f.number[0], "max": f.number[1]} if f.number else {})} for f in fields]
            for kind, fields in FACTS.items()}


def clean(kind: str, values: Any) -> dict[str, Any]:
    """Geprüfte Angaben dieser Art; leere fallen weg. Unbekanntes und Unmögliches: ValueError(Feld, erlaubt)."""
    if not isinstance(values, dict):
        raise ValueError("facts", ", ".join(f.key for f in FACTS[kind]))
    known = {f.key: f for f in FACTS[kind]}
    out: dict[str, Any] = {}
    for key, value in values.items():
        fact = known.get(str(key))
        if fact is None:
            if any(key == f.key for fields in FACTS.values() for f in fields):
                continue  # gehört zu einer anderen Art (die Karte hat sie gewechselt)
            raise ValueError(str(key), ", ".join(known))
        if value is None or str(value).strip() == "":
            continue
        if fact.choices:
            if str(value) not in fact.choices:
                raise ValueError(fact.key, ", ".join(fact.choices))
            out[fact.key] = str(value)
        elif fact.number:
            low, high = fact.number
            try:
                n = int(float(str(value).strip()))
            except (ValueError, OverflowError):
                n = low - 1
            if not low <= n <= high:
                raise ValueError(fact.key, f"{low}–{high}")
            out[fact.key] = n
        else:
            out[fact.key] = " ".join(str(value).split())[:TEXT_MAX].strip(" .,;")
    return {k: v for k, v in out.items() if v != ""}


def _of(card: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    kind = card.get("kind") or "person"
    facts = card.get("facts")
    return kind, facts if isinstance(facts, dict) else {}


def being(card: dict[str, Any]) -> str:
    """human, animal oder creature; für alles, was keine Figur ist, human."""
    kind, f = _of(card)
    return str(f.get("being") or "human") if kind == "person" else "human"


def human(card: dict[str, Any]) -> bool:
    return being(card) == "human"


def _article(words: str) -> str:
    """a oder an: „an 8-year-old boy“, „an 11-, 18- und 80-year-old“, sonst nach dem Anfangslaut."""
    n = re.match(r"\d+", words)
    if n:
        return "an" if n[0].startswith("8") or n[0] in ("11", "18") else "a"
    return "an" if re.match(r"(?:[aeio]|u(?!ni|se))", words, re.I) else "a"


def noun(card: dict[str, Any]) -> str:
    """Hauptwort einer Figur nach Geschlecht und Alter („man“, „girl“, „animal“); \"\" ohne solche Angaben. Ohne Alter bleibt es
    bei „male person“: „man“ machte aus einem Jungen einen Mann."""
    kind, f = _of(card)
    if kind != "person":
        return ""
    if f.get("being") == "animal":
        return "animal"
    if f.get("being") == "creature":
        return "character"
    gender, age = f.get("gender"), f.get("age")
    if age is None:
        return f"{gender} person" if gender else ""
    pick = {"male": 0, "female": 1}.get(str(gender), 2)
    if age >= 18:
        return ("man", "woman", "person")[pick]
    if age >= 13:
        return ("teenage boy", "teenage girl", "teenager")[pick]
    if age >= 4:
        return ("boy", "girl", "child")[pick]
    if age >= 1:
        return ("toddler boy", "toddler girl", "toddler")[pick]
    return ("baby boy", "baby girl", "baby")[pick]


# Nennt die Beschreibung selbst schon, wer es ist und wie alt?
_WHO = (r"man|woman|boy|girl|child|kid|toddler|baby|infant|teenager|teen|lady|gentleman|guy|person|grandfather|grandmother|"
        r"grandpa|grandma|father|mother|dad|mom|mum")
_WHO_ANY = re.compile(rf"\b(?:{_WHO}|Mann|Frau|Junge|Mädchen|Kind|Oma|Opa|Vater|Mutter|Mama|Papa)\b", re.I)
_WHO_PHRASE = re.compile(rf"\b(an?)\s+((?:[\w'’-]+,?\s+){{0,5}}?)({_WHO})\b", re.I)
_AGE = re.compile(r"\b\d{1,3}\s*(?:-|–)?\s*(?:years?|yrs?|y/o|Jahre?|jährige?[rsn]?)\b|\byears?[- ]old\b|\baged\s+\w+|\bmiddle-aged\b|\belderly\b|"
                  r"\bteen(?:age[rd]?|s)?\b|\btoddler\b|\bbaby\b|\binfant\b|\bpensioner\b|\bin (?:his|her|their) (?:early |mid[- ]?|late )?"
                  r"(?:teens|\w+ties)\b|\bJahren? alt\b|\bold(?:er)? (?:man|woman|lady|gentleman)\b|\byoung (?:man|woman|lady|adult)\b", re.I)


def _person(f: dict[str, Any], desc: str, card: dict[str, Any]) -> str:
    if f.get("being") in ("animal", "creature"):
        # Was für ein Tier es ist, sagt die Beschreibung oder das Bild; hier nur, was dort fehlen kann
        words = [w for w in (str(f.get("stage") or ""), str(f.get("gender") or "")) if w and not re.search(rf"\b{w}\b", desc, re.I)]
        if not words:
            return desc
        extra = f"The {noun(card)} is {' and '.join(words)}."
        return f"{desc} {extra}".strip()
    age, gender = f.get("age"), f.get("gender")
    if card.get("loras") and (age is not None or gender):
        # Mit LoRA steht vorn ihr Auslösewort, und nicht jede Figur ist ein Mensch: nur Eigenschaften, kein „man“
        if _AGE.search(desc) or _WHO_ANY.search(desc):
            return desc
        words = ", ".join(x for x in (str(gender or ""), f"{age} years old" if age is not None else "") if x)
        return _after(f"{words[0].upper()}{words[1:]}.", desc)
    who = noun(card)
    if not who:
        if age is None:
            return desc
        who = "person"
    if age is None:
        phrase = who
    elif age == 0:
        phrase = who
    else:
        phrase = f"{age}-year-old {who}"
        if age >= 65:
            phrase = f"elderly {phrase}"
    first = re.split(r"(?<=[.!?])\s+", desc, maxsplit=1)[0] if desc else ""
    if _WHO_ANY.search(first):
        if age is None or _AGE.search(desc):
            return desc  # sagt schon alles
        m = _WHO_PHRASE.search(first)
        if m and not re.search(r"\b(?:of|with|like|as)\s+$", first[:m.start()], re.I):
            old = "elderly " if age >= 65 else ""
            put = f"{old}{age}-year-old" if age else "newborn"
            art = _article(put)
            return f"{desc[:m.start()]}{art.capitalize() if m[1][0].isupper() else art} {put} {m[2]}{m[3]}{desc[m.end():]}"
        return f"{desc} Age: {age}."
    return _after(f"{_article(phrase).capitalize()} {phrase}.", desc)


_CONDITION = {"new": "brand-new", "clean": "well-kept", "used": "used", "worn": "worn and battered", "broken": "broken"}
_VEHICLE_CONDITION = {**_CONDITION, "worn": "rusty and battered", "broken": "wrecked"}


def _thing(kind: str, f: dict[str, Any], desc: str) -> str:
    """„A rusty and battered sand-yellow 1970s pickup truck, left-hand drive.“, davor, was die Beschreibung nicht schon sagt."""
    def said(value: Any) -> bool:
        return bool(value) and re.search(rf"(?<!\w){re.escape(str(value))}(?!\w)", desc, re.I) is not None

    condition = (_VEHICLE_CONDITION if kind == "vehicle" else _CONDITION).get(str(f.get("condition") or ""), "")
    era = str(f.get("era") or "")
    traits = [x for x in (condition, str(f.get("color") or ""), str(f.get("material") or "")) if x and not said(x)]
    era = "" if said(era) else era
    tail = []
    if f.get("drive") and not re.search(r"\b(?:left|right)-hand drive\b", desc, re.I):
        tail.append(f"{f['drive']}-hand drive with the steering wheel on the {f['drive']} side")
    if f.get("size") and not said(f["size"]):
        tail.append(f"size: {f['size']}")
    name = str(f.get("type") or "")
    if name and not said(name):
        words = " ".join(x for x in (", ".join(traits), era, name) if x)
        head = f"{_article(words).capitalize()} {words}"
        return _after(f"{', '.join([head, *tail])}.", desc)
    if era:
        traits.append(f"from the {era}" if re.search(r"\ds$", era) else f"from {era}")
    rest = [*traits, *tail]
    if not rest:
        return desc
    it = {"vehicle": "vehicle", "prop": "object"}[kind]
    if not desc:  # nur Eigenschaften, der Typ fehlt: das Foto zeigt ihn
        return f"The {it} is {', '.join(rest)}."
    return f"{desc} The {it} is {', '.join(rest)}."


_NUMBERS = ("two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")
_WHO_GROUP = {"men": "men", "women": "women", "mixed": "men and women", "children": "children"}


def _group(f: dict[str, Any], desc: str) -> str:
    n = f.get("count")
    who = _WHO_GROUP.get(str(f.get("who") or ""), "")
    ages = str(f.get("ages") or "") if f.get("who") != "children" else ""
    if not (n or who or ages or f.get("role")):
        return desc
    number = (_NUMBERS[n - 2] if n - 2 < len(_NUMBERS) else str(n)) if n else ""
    words = " ".join(x for x in (number, {"young": "young", "adult": "middle-aged", "old": "elderly"}.get(ages, ""), who or "people") if x)
    if ages == "mixed":
        words += " of different ages"
    if f.get("role"):
        words += f", {f['role']}"
    if desc and re.match(rf"(?:a group of )?(?:{number or '-'}|{n or '-'})\b", desc, re.I) and (not who or re.search(rf"\b{who.split()[0]}\b", desc, re.I)):
        return desc  # beginnt schon mit derselben Anzahl
    return _after(f"{words[0].upper()}{words[1:]}.", desc)


def _sentence(text: str) -> str:
    text = " ".join(text.split())
    return text if not text or text[-1] in ".!?" else f"{text}."


def _after(head: str, desc: str) -> str:
    """Die Beschreibung als eigener Satz hinter den Angaben: „A 42-year-old man. Short dark hair, …“"""
    return f"{head} {desc[:1].upper()}{desc[1:]}".strip()


def looks(card: dict[str, Any]) -> str:
    """Wie die Karte aussieht: Angaben und Beschreibung als ein englischer Text; ohne Angaben genau die Beschreibung."""
    kind, f = _of(card)
    desc = str(card.get("description") or "").strip()
    if not f:
        return desc
    if kind == "person":
        return _person(f, _sentence(desc), card)
    if kind == "group":
        return _group(f, _sentence(desc))
    return _thing(kind, f, _sentence(desc))


def build(card: dict[str, Any]) -> str:
    """Körperbau nach Alter für umgestaltete Figuren (gezeichnet, animiert): Große Köpfe und Augen eines Stils machten aus
    einem Vater sonst einen Jungen mit Bart (Nutzer 23.12.2026). \"\" ohne Alter."""
    kind, f = _of(card)
    age = f.get("age")
    if kind != "person" or age is None or not human(card):
        return ""
    if age >= 18:
        grown = {"male": "man", "female": "woman"}.get(str(f.get("gender")), "person")
        return (f"The character is clearly an adult: a grown {grown} with adult body proportions, tall, with long legs and a "
                "head that is small compared to the body.")
    if age >= 13:
        return "The character is clearly a teenager: taller and slimmer than a child, not yet grown up."
    return "The character is clearly a child of this age, with the body proportions of a child."


_COUNTED = {w: i for i, w in enumerate(("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
                                       "fifteen sixteen seventeen eighteen nineteen twenty").split())}
_DECADES = {"twenties": 20, "thirties": 30, "forties": 40, "fifties": 50, "sixties": 60, "seventies": 70, "eighties": 80,
            "nineties": 90}
_MALE = re.compile(r"\b(?:man|boy|gentleman|guy|father|grandfather|dad|grandpa|male|Mann|Junge|Vater|Opa)\b", re.I)
_FEMALE = re.compile(r"\b(?:woman|girl|lady|mother|grandmother|mom|mum|grandma|female|Frau|Mädchen|Mutter|Oma)\b", re.I)


def guess(text: str) -> dict[str, Any]:
    """Geschlecht und Alter aus einer Beschreibung („A middle-aged woman …“, „a boy around seven years old“), damit „Aus dem
    Foto beschreiben“ die Felder gleich füllt. Nur, was dort steht; der Nutzer sieht und ändert es."""
    out: dict[str, Any] = {}
    people = list(re.finditer(rf"\b(?:{_WHO}|son|daughter|children|brother|sister|wife|husband)\b", text, re.I))
    if len(people) > 1:  # „A young woman holding her five-year-old son“: Das Alter vor der zweiten Person gehört nicht zu ihr
        head, between = text[:people[0].end()], text[people[0].end():people[1].start()]
        text = head + re.sub(r"\b(?:his|her|their|an?|the|two|three)\s+(?:[\w'’-]+\s+){0,4}$", "", between)
    first = re.split(r"(?<=[.!?])\s+", text.strip(), maxsplit=1)[0]
    he, she = _MALE.search(first), _FEMALE.search(first)
    if he or she:
        out["gender"] = "male" if he and (not she or he.start() < she.start()) else "female"
    number = "|".join(_COUNTED)
    if m := re.search(rf"\b(\d{{1,3}}|{number})(?:\s*(?:-|–|to|or)\s*(\d{{1,3}}|{number}))?[\s-]+years?\b", text, re.I):
        low, high = (int(x) if x.isdigit() else _COUNTED[x.lower()] for x in (m[1], m[2] or m[1]))
        age = (low + high) // 2
    elif m := re.search(rf"\b(early|mid|late)?[- ]?({'|'.join(_DECADES)})\b", text, re.I):
        age = _DECADES[m[2].lower()] + {"early": 2, "late": 8}.get((m[1] or "").lower(), 5)
    else:
        ages = ((r"middle-aged", 45), (r"elderly|old (?:man|woman|lady|gentleman)|grandfather|grandmother", 72), (r"teen(?:age[rd]?)?", 15),
                (r"toddler", 2), (r"baby|infant", 0), (r"young (?:man|woman|lady|adult)", 25))
        age = next((n for words_, n in ages if re.search(rf"\b(?:{words_})\b", first, re.I)), None)
    if age is not None and 0 <= age <= 120:
        out["age"] = age
    return out


def words(card: dict[str, Any]) -> str:
    """Kurz für Listen und Drehbuch: „male, 42 years old“, „animal, young, female“, „rusty, 1970s pickup truck“."""
    kind, f = _of(card)
    if kind == "person":
        parts = [str(f["being"]) if f.get("being") in ("animal", "creature") else "", str(f.get("stage") or "") if not human(card) else "",
                 str(f.get("gender") or ""), f"{f['age']} years old" if f.get("age") is not None and human(card) else ""]
        return ", ".join(x for x in parts if x)
    return looks({"kind": kind, "facts": f}).rstrip(".")
