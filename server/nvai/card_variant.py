"""Neue Karte aus einer Karte (seit 1.10.0; Nutzer 23.12.2026: „character card mit anderen klamoten/auto/objekt und look aus
anderer character card, damit kann ich dann schnell passenden character oder schnell eine variante von dem gleichen Fahrzeug
oder Objekt erstellen, dass ähnlich ausschaut“).

- same:  dieselbe Figur in anderer Kleidung oder dasselbe Stück verändert. Gesicht, Körper und Form kommen aus dem Bild der
         Ausgangskarte, Kleidung, Farben und Material auf Wunsch aus dem Bild einer zweiten Karte (look)
- match: eine neue Figur oder ein neues Stück, das zur Ausgangskarte passt: gleiche Machart, Farben, Materialien

Die neue Karte steht für sich. In variant merkt sie sich, nach welchen Bildern ihr Hauptbild entsteht: mode, of und look (Name,
Art und Bild der Vorlagen beim Anlegen) und topics (was anders ist). Wird die Ausgangskarte später geändert oder gelöscht,
ändert sich hier nichts. Ihre Beschreibung enthält von Anfang an nur, was für sie gilt: Stünde die alte Kleidung noch darin,
zöge jede Ansicht und jedes Startbild sie wieder an. Deshalb zerlegt dieses Modul Beschreibungen in Satzteile.

Hier nur Texte und Regeln, ohne Zugriff auf Projekte und Dateien; das macht studio.py.
"""
from __future__ import annotations

import re
from typing import Any, Callable

from . import card_facts, cast, styles
from .i18n import t

MODES = ("same", "match")
PEOPLE = ("person", "group")


class VariantError(ValueError):
    """Geht so nicht; der Text sagt dem Nutzer, was fehlt."""


# ---------------------------------------------------------------------------------- Beschreibungen zerlegen

# Kleidung und was man sonst trägt, englisch und deutsch. Die Brille gehört zum Gesicht, nicht zur Kleidung
_GARMENT = re.compile(
    r"\b(?:\w*coats?|\w*jackets?|blazers?|vests?|waistcoats?|sweaters?|jumpers?|pullovers?|cardigans?|hood(?:ie|ed)?s?|\w*shirts?|"
    r"tees?|blouses?|(?:tank|crop|halter)[ -]tops?|(?:sun|night|ball)?dress(?:es)?|gowns?|\w*skirts?|\w*trousers|\w*pants|jeans|"
    r"shorts|leggings|overalls?|dungarees|jumpsuits?|\w*suits?|tuxedos?|uniforms?|\w*robes?|cloaks?|capes?|ponchos?|aprons?|"
    r"armou?r|costumes?|outfits?|gear|garb|rags|(?!eye)\w+wear|clothes|clothing|garments?|attire|kimonos?|saris?|tunics?|py?jamas|underwear|lingerie|bikini|"
    r"stockings?|tights|\w*socks?|\w*shoes?|\w*boots?|sneakers?|trainers|sandals?|heels|slippers|scar(?:f|ves)|shawls?|\w*gloves?|"
    r"mittens?|hats?|caps?|beanies?|helmets?|headscar(?:f|ves)|bandanas?|turbans?|crowns?|ties?|bow[ -]ties?|\w*belts?|suspenders|"
    r"collars?|sleeves?|cuffs?|goggles|backpacks?|\w*bags?|satchels?|purses?|necklaces?|bracelets?|earrings?|harness(?:es)?|leashe?s?|"
    r"neckerchiefs?|(?:hand)?kerchiefs?|sash(?:es)?|corsets?|bodices?|coveralls?|parkas?|anoraks?|windbreakers?|oilskins?|turtlenecks?|jerseys?|kilts?|fedoras?|berets?|"
    r"sombreros?|veils?|headbands?|masks?|gaiters|wellingtons|clogs|loafers|moccasins|brooch(?:es)?|holsters?|epaulettes?|"
    r"kittel|schleier|schärpen?|korsett|trikots?|dirndl|masken?|barett|sandalen|stirnband|fliege|"
    r"\w*mantel|\w*mäntel|\w*jacken?|\w*westen?|\w*pulli(?:s)?|\w*hemd(?:en)?|\w*blusen?|\w*kleid(?:er|ung)?|\w*hosen?|\w*anzug|\w*anzüge|"
    r"\w*schuhe?n?|\w*stiefeln?|(?:stroh|sonnen|zylinder)?hut|hüte|\w*mützen?|kappen?|\w*helme?|kapuzen?\w*|\w*schals?|krawatten?|"
    r"rucksack|\w*taschen?|halskette\w*|ohrringe?|armb[aä]nd\w*|gürteln?|umhang|schürzen?|rüstung(?:en)?|kostüme?|tracht|socken|strümpfe|halsband|halstuch|\w*tuch|ärmel|(?-i:Rock)|\w+röcke|minirock)\b"
    r"|\ban?\s+(?:[\w-]+\s+){0,3}top\b(?!\s+(?:of|hat))", re.I)
# Einzelne Stücke, die zur übrigen Kleidung dazukommen oder ihresgleichen ersetzen: Kopf, Hals, Hände, Beine, Füße …
_PIECES = tuple(re.compile(rf"\b(?:{x})\b", re.I) for x in (
    r"hats?|caps?|beanies?|helmets?|headscar(?:f|ves)|turbans?|crowns?|fedoras?|berets?|sombreros?|veils?|headbands?|(?:stroh|sonnen|zylinder)?hut|"
    r"hüte|\w*mützen?|kappen?|\w*helme?|kopftuch|barett|stirnband|schleier",
    r"scar(?:f|ves)|shawls?|neckerchiefs?|kerchiefs?|bandanas?|(?:bow[ -])?ties?|\w*schals?|halstuch|krawatten?|fliege",
    r"\w*gloves?|mittens?|\w*handschuhe?n?", r"stockings?|tights|\w*socks?|strümpfe|socken",
    r"\w*shoes?|\w*boots?|sneakers?|trainers|sandals?|heels|slippers|clogs|loafers|moccasins|wellingtons|(?!\w*hand)\w*schuhe?n?|\w*stiefeln?|sandalen|barefoot(?:ed)?|barfuß",
    r"\w*belts?|suspenders|sash(?:es)?|gürteln?|schärpen?", r"backpacks?|\w*bags?|satchels?|purses?|rucksack|\w*taschen?", r"aprons?|schürzen?",
    r"masks?|goggles|masken?", r"necklaces?|bracelets?|earrings?|brooch(?:es)?|halskette\w*|ohrringe?|armb[aä]nd\w*"))
_GLASSES = re.compile(r"\b(?:\w*glasses|spectacles|monocle|\w*brille)\b", re.I)
_HAIR = re.compile(
    r"\b(?:\w*hair(?:ed|style|cut|do)?|braid(?:s|ed)?|ponytails?|pigtails?|bald|curl(?:s|y)|bangs|dreadlocks|mohawk|mullet|blonde?|"
    r"brunette|ginger|redhead(?:ed)?|\w*haare?n?|\w*haarig\w*|frisur|zopf|zöpfe|glatze|locken|lockig\w*)\b", re.I)
_BEARD = re.compile(r"\b(?:beard(?:ed)?|mou?stache|goatee|stubble|(?:clean-)?shaven|unshaven|\w*bart|stoppeln|rasiert)\b", re.I)
_AGE = re.compile(r"\b(?:older|younger|aged|elderly|teenage[rd]?|(?:\d+|\w+)[ -]years?(?:[ -]old)?|as an? (?:child|kid|adult|baby)|"
                  r"als (?:kind|baby|erwachsene[rn]?)|älter|jünger|\d+\s*jahre?|\d+-?jährig\w*|in (?:his|her|their) (?:early |mid[- ]?|late )?\w+ties)\b", re.I)
_BUILD = re.compile(r"\b(?:slim(?:mer)?|thin(?:ner)?|fat(?:ter)?|chubby|muscular|stocky|pregnant|taller|smaller|schlank\w*|dünn\w*|dick\w*|"
                    r"muskulös\w*|schwanger|größer|kleiner)\b", re.I)
# Zustand und Miene: Die Kleidung bleibt, sie ist nur nass, schmutzig …
_STATE = re.compile(r"\b(?:wet|soaked|dirty|mud(?:dy)?|dust(?:y)?|bloody|blood|injured|wounded|bandaged?|tired|exhausted|frozen|burnt|sooty|"
                    r"sweaty|snow-covered|torn|ripped|nass\w*|dreckig\w*|schmutzig\w*|verschwitzt\w*|verletzt\w*|müde|erschöpft|zerrissen\w*|"
                    r"smil(?:e|es|ing)|grin(?:s|ning)?|laugh(?:s|ing)?|sad|angry|scared|crying|serious|lächel\w*|lacht|lachend\w*|traurig\w*|wütend\w*|"
                    r"ernst\w*)\b", re.I)
# „torn clothes“, „same outfit, but wet“ meint die Kleidung, die die Figur schon trägt
_OUTFIT = re.compile(r"\b(?:clothes|clothing|outfit|garments|attire|kleidung|klamotten|sachen)\b", re.I)
_SAME_ONES = re.compile(r"\b(?:same|gleichen?|(?:die)?selben?)\b", re.I)
# Was zum Körper gehört: Ein „with“ danach meint die Figur, nicht das Kleidungsstück davor
_BODY = re.compile(
    r"\b(?:\w*hair(?:ed)?|eyes?|\w+-eyed|eyebrows?|brows?|freckles?|nose|lips?|mouth|teeth|chin|jaw|cheek(?:s|bones?)?|forehead|faces?|facial|"
    r"features|skin|ears?|tail|fur|feathers?|scars?|wrinkles?|tattoos?|beard|mou?stache|stubble|goatee|build|body|shoulders|hands?|arms?|legs?|"
    r"years?|(?:teen|twen|thir|for|fif|six|seven|eigh|nine)ties|teens|haare?|augen?|sommersprossen|gesicht\w*|haut|narben?|falten|bart|"
    r"figur|statur|hände|arme|beine|jahren?)\b", re.I)
_GOES_ON = re.compile(r"^(?:torn|patched|covered|made|buttoned|unbuttoned|open|tied|rolled|worn|faded|stained|trimmed|lined|embroidered|"
                      r"pushed|slung|tucked|zerrissen|offen|geflickt|bestickt|gefüttert)\b", re.I)
_WORN = r"wear(?:s|ing)?|dressed in|clad in|trägt|gekleidet in|bekleidet mit"
_JOINT = re.compile(rf"((?:[,;]\s*|\s+)(?:(?:and|und)\s+)?(?:with|mit|in|(?:(?:who|that|is|are|now|der|die|das|jetzt)\s+)*(?:{_WORN}))\s+|"
                    r"(?:[,;]\s*|\s+)(?:and|und)\s+|[,;]\s*)", re.I)
_TONE = (r"red|orange|yellow|green|blue|turquoise|teal|cyan|purple|violet|pink|magenta|brown|beige|cream|ivory|white|black|gr[ae]y|silver|"
         r"gold(?:en)?|copper|bronze|maroon|crimson|scarlet|khaki|navy|olive")
_TON = r"rot|orange|gelb|grün|blau|türkis|lila|violett|rosa|braun|beige|creme|weiß|schwarz|grau|silber|gold"
_SHADE = (r"(?:light|dark|pale|deep|bright|dull)(?:er)?|faded|metallic|matte?|glossy|pastel|sand|mint|olive|navy|sky|royal|brick|rust|lemon|forest|"
          r"neon|electric|candy|cherry|wine|blood|emerald|mustard|lime|racing|signal|fire|ice|baby|petrol|hell(?:er\w*)?|dunk(?:el|ler\w*)|blass|knall")
COLOR = (rf"(?:(?:{_SHADE})[ -]?)*(?:(?:{_TONE})(?:ish)?(?:-?colou?red)?|\w+-colou?red|(?:{_TON})(?:e[rsnm]?|farben\w*)?)")
_COLOR = re.compile(rf"\b{COLOR}\b", re.I)
_FABRIC = re.compile(r"\b(?:leather|denim|canvas|linen|silk|wool|velvet|lace|camouflage|leder|leinen|seide|wolle|lumpen)\b", re.I)
_ONLY_COLOR = re.compile(rf"(?:all\s+)?{COLOR}(?:\s+(?:and|und)\s+{COLOR})*", re.I)
_CONDITION = re.compile(
    r"\b(?:brand-?new|new|shiny|polished|clean|well-kept|pristine|used|worn(?:-out)?|battered|rust(?:y|ed|-streaked)|"
    r"rust(?![ -](?:colou?red|red|brown|orange))|dented|scratched|scuffed|"
    r"dirty|dusty|muddy|weathered|broken|wrecked|damaged|burnt(?:-out)?|crumbling|restored|neu\w{0,2}|glänzend\w*|sauber\w*|gebraucht\w*|abgenutzt\w*|"
    r"rostig\w*|verrostet\w*|verbeult\w*|kaputt\w*|dreckig\w*|schmutzig\w*|staubig\w*|zerstört\w*|restauriert\w*)\b", re.I)
_MATERIAL = re.compile(
    r"\b(?:wood(?:en)?|metal|brass|steel|iron|chrome|leather(?:-(?:bound|covered))?|plastic|glass|stone|clay|copper|tin|paper|cardboard|ceramic|porcelain|rubber|bone|marble|"
    r"holz|hölzern\w*|metall\w*|messing|stahl|eisen|leder\w*|plastik|kunststoff|stein|ton|kupfer|papier|pappe|keramik|gummi|knochen|marmor)\b", re.I)
_MEASURE = (r"(?:(?:about|around|roughly|approximately|etwa|rund|ca\.?)\s+)?\d+(?:[.,]\d+)?[\s-]*(?:cm|mm|m|inch(?:es)?|feet|ft)"
            r"(?:\s+(?:wide|tall|long|high|deep|across|in diameter|breit|hoch|lang|tief))?")
_SIZE = re.compile(rf"\b(?:{_MEASURE}|"
                   r"(?:palm|life|full|half)-size[d]?|tiny|huge|giant|winzig\w*|riesig\w*)\b", re.I)
_WORDS = {"color": _COLOR, "condition": _CONDITION, "material": _MATERIAL, "size": _SIZE}
# Farbe, Material und Größe können auch nur einen Teil meinen („a black roof“, „a glass cylinder“); der Zustand gilt fürs Ganze.
# Ab _PARTS geht es im Satz um Teile, _ITSELF beginnt einen späteren Satz über das ganze Stück, _FILL steht neben den Werten,
# ohne ein Teil zu nennen („painted dark green“, „a small blue one“)
_PARTS = re.compile(r"\s+(?:with|has|have|having|featuring|on|under|around|over|mit|hat|auf|unter|(?:and|und)\s+(?:the|an?|der|die|das|ein\w*))\s+", re.I)
_ITSELF = re.compile(r"(?:it|es|sie|er|(?:the|der|die|das)\s+(?:whole\s+)?(?:car|truck|van|vehicle|object|paint(?:work)?|colou?r|body(?:work)?|finish|material|"
                     r"auto|wagen|fahrzeug|lack(?:ierung)?|farbe|karosserie))\b", re.I)
_ADJECTIVE = (r"old|small|big|large|little|long|short|tall|high|wide|heavy|round|square|simple|plain|elegant|vintage|antique|modern|classic|sturdy|rugged|"
              r"compact|boxy|sleek|ornate|beautiful|cute|funny|alt\w{0,2}|klein\w{0,2}|groß\w{0,2}|lang\w{0,2}|hoch|breit|rund\w{0,2}|schwer\w{0,2}|schön\w{0,2}")
_FILL = re.compile(rf"(?:{_ADJECTIVE}|the|an?|this|same|it|is|are|be|now|all|completely|entirely|fully|very|more|in|of|out|made|from|and|or|re-?painted|painted|"
                   r"colou?red|covered|one|piece|version|variant|colou?r|paint(?:work)?|job|finish|body(?:work)?|car|truck|pickup|pick-up|van|wagon|sedan|coupe|bus|"
                   r"bike|bicycle|motorcycle|boat|ship|plane|vehicle|object|jetzt|ganz|komplett|aus|und|oder|ein\w{0,2}|der|die|das|es|ist|lackiert|lack(?:ierung)?|"
                   r"farbe|auto|wagen|fahrzeug|variante)", re.I)
_SHELL = r"(?:body(?:work)?|paint(?:work|\s?job)?|finish|shell|karosserie|lack(?:ierung)?|gehäuse)"  # seine Farbe ist die des Ganzen
_SHELL_COLOR = re.compile(rf"{COLOR}(?:\s+(?:and|und)\s+{COLOR})*\s+(?={_SHELL}\b)|(?P<shell>\b{_SHELL})\s+in\s+{COLOR}(?:\s+(?:and|und)\s+{COLOR})*", re.I)
_OTHER_COLOR = re.compile(r"\b(?:another|other|different|new|ander\w*|neue\w*)\s+(?:colou?rs?|paint\w*|farben?|lackierung)\b", re.I)
_WHO = (r"man|woman|boy|girl|child|kid|person|lady|gentleman|guy|teenager|people|men|women|children|mann|frau|junge|mädchen|kind|leute|"
        r"männer|frauen|kinder|dog|cat|horse|bear|rabbit|hund|katze|pferd")


def _clothes(sep: str, part: str) -> bool:
    """Ist dieser Satzteil Kleidung? sep ist, was ihn mit dem Rest verbindet („wearing“, „in“, Komma)."""
    if _GARMENT.search(part):
        return True
    if re.search(rf"\b(?:{_WORN})\b", sep, re.I):
        return not (_GLASSES.search(part) or _BODY.search(part))
    return bool(re.search(r"\bin\s*$", sep, re.I) and (_ONLY_COLOR.fullmatch(part) or _FABRIC.search(part)))  # „a woman in red“


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", " ".join((text or "").split())) if s]


def _parts(sentence: str) -> list[tuple[str, str]]:
    bits = _JOINT.split(sentence.rstrip(".!? "))
    return [(bits[i - 1] if i else "", bits[i].strip()) for i in range(0, len(bits), 2) if bits[i].strip()]


def _hangs(sep: str, part: str) -> bool:
    """Gehört der Teil zu dem davor („a red coat with a fur collar“, „covered in dust“)?"""
    return bool((re.search(r"\b(?:with|mit|in)\s*$", sep, re.I) or _GOES_ON.match(part)) and not (_BODY.search(part) or _GLASSES.search(part)))


def without(text: str, gone: Callable[[str, str], bool]) -> str:
    """Beschreibung ohne die Satzteile, für die gone(Verbindung, Teil) gilt, samt dem, was an ihnen hängt. Was übrig bleibt,
    liest sich weiter: „a man with a beard and a cap“ ohne Bart wird „a man with a cap“."""
    out = []
    for sentence in _sentences(text):
        kept, dropped, any_dropped, joint = "", False, False, ""
        for sep, part in _parts(sentence):
            if gone(sep, part) or (dropped and (_hangs(sep, part) or _ONLY_COLOR.fullmatch(part))):
                if not dropped and re.search(r"\w", sep) and not re.fullmatch(r"\W*(?:and|und)\W*", sep, re.I):
                    joint = sep
                dropped = any_dropped = True
                continue
            kept += ((_glue(joint, sep, part) if dropped else sep) if kept else "") + part
            dropped, joint = False, ""
        kept = " ".join(kept.split())
        alone = re.fullmatch(r"(?:she|he|they|it|sie|er|es|(?:the|der|die|das)\s+\w+|\w+)", kept, re.I)
        if not re.search(r"\w", kept) or (any_dropped and alone and not re.fullmatch(_WHO, kept, re.I)):
            continue  # „She wears a red coat.“: übrig wäre nur „She“
        out.append(f"{kept[0].upper()}{kept[1:]}{'.' if kept[-1] not in '.!?' else ''}" if any_dropped or out else
                   f"{kept}{'.' if kept[-1] not in '.!?' else ''}")
    return " ".join(out)


def _glue(joint: str, sep: str, part: str) -> str:
    """Womit der nächste Teil an den Satz kommt, wenn die davor weggefallen sind. joint verband den ersten davon."""
    if not re.fullmatch(r"\W*(?:and|und)?\W*", sep, re.I):  # bringt seine eigene Verbindung mit („… and with a scar“)
        return re.sub(r"^\W*(?:and|und)\s+", " ", sep)
    if re.search(r"\b(?:with|mit)\s*$", joint, re.I):
        return joint
    if re.search(rf"\b(?:{_WORN})\b", joint, re.I) and (_GLASSES.search(part) or _GARMENT.search(part)):
        return joint
    if joint and (re.search(r"\w", sep) or re.search(rf"\b(?:{_WORN})\b", joint, re.I)):  # „in a red coat and round glasses“
        return " mit " if re.search(r"\b(?:und|trägt|gekleidet|bekleidet)\b", sep + joint, re.I) else " with "
    return sep


def clothes_of(text: str) -> str:
    """Nur die Kleidung aus einer Beschreibung: „a grey sweater, blue jeans, brown leather boots“; „“ ohne."""
    out = []
    for sentence in _sentences(text):
        last = False
        for sep, part in _parts(sentence):
            if last and re.search(r"\b(?:with|mit)\s*$", sep, re.I) and _hangs(sep, part):
                out[-1] += f"{sep}{part}"  # „an oilskin coat with brass buckles over a sweater“
            elif _clothes(sep, part):
                word = part if not _ONLY_COLOR.fullmatch(part) else f"{part} clothing"
                out.append(re.sub(rf"^(?:(?:her|his|their|the|its|ihr\w*|sein\w*)\s+)?(?:{_WORN})\s+", "", word, flags=re.I))
                last = True
            elif last and _hangs(sep, part):
                out[-1] += f"{sep}{part}"
            elif last and _ONLY_COLOR.fullmatch(part):
                out[-1] = out[-1].removesuffix(" clothing") + f"{sep}{part} clothing"
            else:
                last = False
    return ", ".join(x[0].lower() + x[1:] if x.split(" ", 1)[0] in ("A", "An", "The") else x for x in out)


def _bare(text: str) -> bool:
    """Nennt der Satzteil nur Eigenschaften des ganzen Stücks („painted dark green“, „a small blue one“) und keinen Teil?"""
    rest = text
    for rx in _WORDS.values():
        rest = rx.sub(" ", rest)
    return rest != text and all(_FILL.fullmatch(w) for w in re.findall(r"[\w'-]+", rest))


def _open(text: str) -> bool:
    """Endet der Text auf einem Adjektiv („A small“), fehlt also noch das Hauptwort?"""
    if re.search(r"\s(?:of|from|in|aus)\s", text, re.I):  # „A teapot of porcelain“
        return False
    last = text.split(" ")[-1]
    return bool(re.fullmatch(_ADJECTIVE, last, re.I)) or any(rx.fullmatch(last) for rx in _WORDS.values())


def _own(text: str) -> list[tuple[str, bool]]:
    """Die Beschreibung eines Stücks in Abschnitten: True, wo sie das Ganze meint („A rusty red pickup“, „It is blue“), False, wo es
    um Teile geht („with a black roof“). Aneinandergehängt ergeben sie wieder den Text."""
    out: list[tuple[str, bool]] = []
    for n, sentence in enumerate(_sentences(text)):
        gap = " " if out else ""
        if n and not _ITSELF.match(sentence):
            out.append((gap + sentence, False))
            continue
        cut = m.start() if (m := _PARTS.search(sentence)) else len(sentence)
        named = False  # „A rusty, red pickup, black roof“: Bis zum Hauptwort gehört auch nach dem Komma alles zum Ganzen
        for bit in re.split(r"(?=[,;])", sentence[:cut]):
            words = bit.strip(" ,;.!?")
            out.append((gap + bit, not named or _bare(words)))
            gap, named = "", named or not _open(words)
        if cut < len(sentence):
            out.append((sentence[cut:], False))
    return out


def _drop(text: str, topic: str, only: set[str] | None = None) -> str:
    """Text ohne die Wörter zu topic; only: nur diese Werte (die des ganzen Stücks, wenn sie bei einem Teil wiederkehren)."""
    rx = _WORDS[topic].pattern

    def cut(m: re.Match[str]) -> str:
        return " " if only is None or {x[0].lower() for x in _WORDS[topic].finditer(m[0])} <= only else m[0]

    text = re.sub(rf"\s+(?:made\s+)?(?:(?:entirely|out)\s+)?(?:of|from|aus)\s+(?:(?:solid|dark|light|old|polished|massive[mrn]?|dunkle[mrn]|helle[mrn])\s+)?{rx}(?=\s*(?:[,.;]|$))", cut, text, flags=re.I)
    return re.sub(rf"(?:\b(?:painted|coloured|colored|lackiert in)\s+)?{rx}(?:\s*(?:,|and|und)\s*(?={rx}))?[\s,]*", cut, text, flags=re.I)


def _plain(text: str, topics: set[str], every: bool = False, old: dict[str, Any] | None = None) -> str:
    """Beschreibung eines Fahrzeugs oder Gegenstands ohne Farbe, Zustand, Material oder Größe: Die Wörter stehen vor dem
    Hauptwort („a rusty sand-yellow 1970s sedan“), deshalb fallen hier Wörter weg, nicht Satzteile. Was nur ein Teil hat („a
    black roof“), bleibt; every: alles fällt weg, weil der Look von einer anderen Karte kommt. old: Angaben der Ausgangskarte."""
    for topic in sorted(topics & set(_WORDS)):
        if every or topic == "condition":
            text = _drop(text, topic)
            continue
        bits = _own(text)
        values = {m[0].lower() for bit, whole in bits if whole for m in _WORDS[topic].finditer(bit)} | {str((old or {}).get(topic) or "").lower()}
        kept: list[str] = []
        for bit, whole in bits:
            if not whole and topic == "color":
                bit = _SHELL_COLOR.sub(lambda m: m["shell"] or "", bit)
            elif not whole and topic == "size":
                bit = re.sub(rf"\b{_MEASURE}\b", " ", bit, flags=re.I)
            left = _drop(bit, topic, None if whole else values).strip()
            if whole and left != bit.strip() and kept and _open(kept[-1]) and left.strip(",; "):
                left = left.lstrip(",; ")  # „A small, red pickup“: Das Komma trennte nur zwei Adjektive
            kept.append(left)
        text = " ".join(kept)
        if topic == "material":  # „of white porcelain“
            text = re.sub(rf"\s(?:made\s+)?(?:of|from|aus)\s+({COLOR})(?=\s*(?:[,.;]|$))", r" in \1", text, flags=re.I)
    is_, its = r"\s+(is|are|ist|sind)", rf"(?:(?<=[.!?]\s)|^){_ITSELF.pattern}"
    text = re.sub(rf"{its}{is_}\s+(?:and|und)\s+(?=(?:the|its|der|die|das|sein\w*)\b)|{its}{is_}\s*(?:[.!?;]\s*|$)", "", " ".join(text.split()), flags=re.I)
    text = re.sub(rf"{is_}\s*(?:(?:,|and\b|und\b)\s*)+", r" \1 ", text, flags=re.I)
    text = re.sub(r"(?<=[.!?]\s)[a-zäöü]", lambda m: m[0].upper(), text)
    text = re.sub(r"\s+([,.;])", r"\1", " ".join(text.split()))
    text = re.sub(r"^[,;\s]+|(?<=[.!?])\s*[,;]", "", text)
    text = re.sub(r"\b(an?|A|An)\s+(?=[\w-])(?!(?:and|with|in|of)\b)", lambda m: f"{_article(text[m.end():], m[1])} ", text)
    text = re.sub(r",\s*(?=[,.;])", "", text).rstrip(" ,;").strip()
    return text if re.search(r"\w", text) else ""


def _article(rest: str, old: str) -> str:
    n = re.match(r"\d+", rest)
    vowel = (n[0].startswith("8") or n[0] in ("11", "18")) if n else re.match(r"[aeio]|u(?!ni|se)", rest, re.I)
    word = "an" if vowel else "a"
    return word.capitalize() if old[0] == "A" else word


def _pieces(text: str) -> set[int]:
    """Welche einzelnen Stücke (_PIECES) der Text nennt."""
    return {n for n, rx in enumerate(_PIECES) if rx.search(text)}


def _piece_only(text: str) -> bool:
    """Nennt der Text nur solche Stücke und keine andere Kleidung?"""
    rest = text
    for rx in _PIECES:
        rest = rx.sub(" ", rest)
    return bool(_pieces(text)) and not _GARMENT.search(rest)


def tidy(text: Any) -> str:
    """Der Text aus „Was ist anders?“ als Satz der Beschreibung, ohne „sie trägt jetzt“ davor und „statt …“ dahinter."""
    text = " ".join(str(text or "").split())[:1500]
    text = re.sub(r"\s+(?:instead of|rather than|(?:an)?statt|anstelle)\b[^,.;!?]*", "", text, flags=re.I)
    text = re.sub(rf"^(?:(?:she|he|they|it|sie|er|es|the \w+)\s+)?(?:(?:is|are|now|jetzt)\s+)*(?:{_WORN})\s+(?:(?:now|jetzt|nun)\s+)?", "",
                  text, flags=re.I).strip(" ,;")
    return f"{text[0].upper()}{text[1:]}{'' if text[-1] in '.!?' else '.'}" if text else ""


# --------------------------------------------------------------------------------------- was anders ist

def topics_of(kind: str, change: str, new: bool = False) -> set[str]:
    """Worum geht es in „Was ist anders?“ Bei Figuren steht im Zweifel Kleidung da, das fragt das Formular; nennt der Text nur
    Haare, Bart, Brille, Alter, eine Narbe oder Schmutz, bleibt die Kleidung, wie sie ist. Bei Fahrzeugen und Gegenständen
    zählt nur, was das ganze Stück meint („dark green“, nicht „green doors“). new: Der Text beschreibt ein neues Stück."""
    if not change:
        return set()
    if kind not in PEOPLE:
        if new:
            whole = " ".join(bit for bit, own in _own(change) if own)
        else:
            whole = " , ".join(x for x in re.split(rf"[,;.!?]|{_PARTS.pattern}", change, flags=re.I) if _bare(x))
        found = {k for k, rx in _WORDS.items() if rx.search(change if k == "condition" else whole)}
        return found | ({"color"} if _OTHER_COLOR.search(change) else set())
    found = {k for k, rx in (("hair", _HAIR), ("beard", _BEARD), ("glasses", _GLASSES), ("age", _AGE), ("body", _BUILD)) if rx.search(change)}
    own = _OUTFIT.search(change) and (_SAME_ONES.search(change) or _STATE.search(change))
    named = _OUTFIT.sub(" ", change) if own else change
    if _piece_only(named):
        found.add("piece")
    elif clothes_of(named) or not (found or own or _STATE.search(change) or _BODY.search(change)):
        found.add("clothing")
    return found


def minor(card: dict[str, Any]) -> bool:
    """Zeigt die Karte ein Kind oder einen Jugendlichen? Das Alter aus den Angaben zählt, sonst die Beschreibung."""
    kind = card.get("kind") or "person"
    if kind not in PEOPLE or not card_facts.human(card):
        return False
    f = card.get("facts") if isinstance(card.get("facts"), dict) else {}
    desc = str(card.get("description") or "")
    if kind == "person" and f.get("age") is not None:
        return int(f["age"]) < 18
    if f.get("who") == "children":
        return True
    ages = [int(x) for x in _YEARS.findall(desc)]
    if kind == "person" and not ages and (age := card_facts.guess(desc).get("age") if desc else None) is not None:
        ages = [age]
    if any(x < 18 for x in ages) or _YOUNG.search(desc):
        return True
    if kind == "person" and ages:
        return False
    return _CHILD.search(desc) is not None or (_FAMILY.search(desc) is not None and not _GROWN.search(desc))


_CHILD = re.compile(r"\b(?:child(?:ren)?|kids?(?!\s+(?:leather|gloves?))|boys?|girls?|toddlers?|bab(?:y|ies)|infants?|teen(?:age[rd]?s?|s)?|school(?:boy|girl|child)\w*|"
                    r"pupils?|kind(?:er|ern|es)?(?!\s+(?:eyes|smile|face|of))|jungen?(?!\s+(?:frau|mann|dame|leute|person|erwachsene|männer|frauen))|mädchen|kleinkind\w*|jugendliche\w*|"
                    r"schulkind\w*)\b", re.I)
_YEARS = re.compile(r"\b(\d{1,2})[\s-]*(?:years?(?:[\s-]old)?|yrs?|y/?o|jahren?|jährig\w*)\b(?!\s+(?:ago|later|before|vor|später))", re.I)
_YOUNG = re.compile(r"\b(?:(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen)[\s-]years?[\s-]olds?|"
                    r"(?:ein|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|elf|zwölf|dreizehn|vierzehn|fünfzehn|sechzehn|siebzehn)jährig\w*)\b", re.I)
# Ohne Alter kann das ein Kind sein; mit Alter oder „grown-up“ nicht
_FAMILY = re.compile(r"\b(?:sons?|daughters?|grand(?:sons?|daughters?)|nieces?|nephews?|lad(?:s|die)?|lass(?:es|ie)?|(?:little|younger|small)\s+(?:sister|brother|sibling)s?|"
                     r"school(?:mate|friend)s?|sohn(?:es|s)?|söhnen?|tochter|töchtern?|enkel\w*|nichten?|neffen?|(?:kleine|jüngere)[rnms]?\s+(?:schwester|bruder|geschwister)\w*|"
                     r"schüler\w*)\b", re.I)
_GROWN = re.compile(r"\b(?:adults?|grown(?:[\s-]up)?|erwachsen\w*)\b", re.I)
_UNDRESSED = re.compile(r"\b(?:nak?ed|nude|nudity|topless|shirtless|bare-chested|undress(?:ed)?|underwear|undies|lingerie|panties|bras?|thongs?|bikinis?|"
                        r"swim(?:suits?|wear)|bathing suits?|swimming trunks|sexy|erotic|seductive|sensual|revealing|see-through|sheer|transparent|"
                        r"nackt\w*|oben ohne|unterwäsche|dessous|höschen|tanga|bade(?:anzug|anzüge|hosen?)|aufreizend\w*|erotisch\w*|durchsichtig\w*)\b", re.I)


def _is_minor(card: dict[str, Any]) -> bool:
    """Für die neue Karte: sie selbst, oder die Ausgangskarte zeigt ein Kind und hier steht kein Alter."""
    v = card.get("variant") or {}
    if (v.get("of") or {}).get("minor") and (v.get("mode") == "same" or (card.get("facts") or {}).get("age") is None):
        return True
    return minor(card)


def safety(card: dict[str, Any]) -> str:
    """Zeigt die Karte ein Kind oder einen Jugendlichen, steht das in jedem Prompt der Variante, auch in einem eigenen."""
    if not _is_minor(card):
        return ""
    who = "Everybody is" if (card.get("kind") or "person") == "group" else f"The {card_facts.noun(card) or 'child'} is"
    return f"{who} fully dressed in complete, age-appropriate clothing."


def check(card: dict[str, Any], text: str) -> None:
    """Kinder und Jugendliche: keine Wörter, die gegen safety() stehen."""
    if _is_minor(card) and (m := _UNDRESSED.search(text)):
        raise VariantError(t(f"Kinder und Jugendliche bekommen hier nur vollständige, altersgerechte Kleidung. Bitte „{m[0]}“ weglassen.",
                             f"Children and teenagers only get complete, age-appropriate clothing here. Please leave out “{m[0]}”."))


# --------------------------------------------------------------------------------------- neue Karte

def picture(card: dict[str, Any]) -> str | None:
    """Das Bild, nach dem gerechnet wird: das gewählte Hauptbild, sonst eine andere gewählte Ansicht, die alles zeigt."""
    chosen = {i["role"]: i["asset_id"] for i in card.get("images") or [] if i.get("chosen")}
    return next((chosen[r] for r in ("main", "front", "closeup", "side", "three_quarter", "profile") if r in chosen), None)


# Eine Figur aus einer LoRA hat keinen Stil in Worten; ihre passende neue Figur bekommt die LoRA nicht und braucht einen
SAME_STYLE = "Exactly the same picture style, line work, shading and colors as in the first image."


def plan(base: dict[str, Any], mode: str = "same", change: Any = "", facts: dict[str, Any] | None = None,
         look: dict[str, Any] | None = None, drawn: bool = False, look_drawn: bool = False) -> tuple[dict[str, Any], dict[str, Any]]:
    """(Beschreibung, Angaben und Stil der neuen Karte, ihre Herkunft für variant). facts: bei same nur, was sich ändert (None
    entfernt), bei match alles, was über die neue Figur bekannt ist. drawn, look_drawn: ist die Vorlage gezeichnet?"""
    if mode not in MODES:
        raise VariantError(t(f"mode {mode}: möglich sind same (dieselbe Figur, anders) und match (passende neue Figur).",
                             f"mode {mode}: possible are same (the same character, changed) and match (a matching new one)."))
    if look is not None and mode == "match":
        raise VariantError(t("Eine passende neue Karte nimmt den Look von ihrer Ausgangskarte. Für den Look einer dritten Karte „same“ wählen.",
                             "A matching new card takes its look from the card it is made from. For the look of a third card choose “same”."))
    kind = base.get("kind") or "person"
    name, people = str(base.get("name") or ""), kind in PEOPLE
    main = picture(base)
    change = tidy(change)
    old, given = dict(base.get("facts") or {}), dict(facts or {})
    if main is None and not (mode == "same" and base.get("loras")):
        raise VariantError(t(f"„{name}“ hat noch kein Bild. Erst dort ein Hauptbild erzeugen und wählen.",
                             f"“{name}” has no picture yet. Generate and choose a main image there first."))
    if mode == "match":
        if people:
            start = {k: old[k] for k in ("being",) if k in old and "being" not in given}
        else:  # ohne Angaben dasselbe noch einmal anders; nennt der Text etwas, sagt er, was es ist
            start = {k: v for k, v in old.items() if k not in given and k not in topics_of(kind, change, True) and (not change or k in ("era", "color", "material", "condition"))}
        new = {k: v for k, v in {**start, **given}.items() if v is not None}
        fields = {"description": change, "facts": new}
        if base.get("loras") and not (base.get("style_id") or base.get("style")):
            fields["style"] = SAME_STYLE
        return fields, _record(mode, set(), change, base, None, main, drawn, False)

    changed = {k for k in given if given[k] != old.get(k)}
    said = topics_of(kind, change)
    worn = clothes_of(card_facts.looks(look)) if look is not None and people else ""
    shown = picture(look) if look is not None else None
    if look is not None and shown is None and not worn and not (not people and look.get("facts")):
        raise VariantError(t(f"„{look.get('name') or ''}“ hat weder ein Bild noch eine Beschreibung der Kleidung, die sich übernehmen ließe.",
                             f"“{look.get('name') or ''}” has neither a picture nor a description of clothing to take over."))
    if look is not None and main is None and not worn:
        raise VariantError(t(f"„{name}“ entsteht nur aus ihrer LoRA; der Look kommt dann aus der Beschreibung der anderen Karte, und dort steht keine Kleidung.",
                             f"“{name}” is made from its LoRA alone; the look then comes from the other card's description, which names no clothing."))
    if not people and not change and not changed and look is None:
        raise VariantError(t("Was soll anders sein? Eine Angabe ändern, es beschreiben oder den Look einer anderen Karte wählen.",
                             "What should be different? Change a detail, describe it or choose the look of another card."))
    new = {k: v for k, v in {**old, **given}.items() if v is not None}
    desc = str(base.get("description") or "").strip()
    if people:
        if look is not None or not change:
            said.add("clothing")
        if "age" in said and "age" not in changed:  # „20 years older“: das alte Alter stimmt nicht mehr
            new.pop("age", None)
            if (age := card_facts.guess(change).get("age")) is not None:
                new["age"] = age
        wanted = _pieces(change)
        tests = {"clothing": _clothes, "piece": lambda _sep, part: bool(_pieces(part) & wanted), "hair": _by(_HAIR), "beard": _by(_BEARD), "glasses": _by(_GLASSES), "age": _by(_AGE)}
        gone = [fn for key, fn in tests.items() if key in said]
        if gone:
            desc = without(desc, lambda sep, part: any(fn(sep, part) for fn in gone))
        if worn and "piece" in said:  # „a green cap“ zum Look des Kapitäns: Seine Mütze kommt nicht mit
            worn = without(worn, tests["piece"]).rstrip(".")
        outfit = f"{worn[0].upper()}{worn[1:]}." if worn else ""
        topics = said
    else:
        source = look.get("facts") or {} if look is not None else {}
        topics = said | {k for k in changed if k in _WORDS or k in ("era", "drive", "type")}
        if look is not None:
            topics |= {"color", "condition", "material"}
        for key in _WORDS:
            if key in topics and key not in changed:
                new.pop(key, None)
                if source.get(key) and key not in said:
                    new[key] = source[key]
        desc, outfit = _plain(desc, topics, look is not None, old), ""
    desc = " ".join(x if x[-1] in ".!?" else f"{x}." for x in (desc, outfit, change) if x)
    return {"description": desc, "facts": new}, _record(mode, topics, change, base, look, main, drawn, look_drawn)


def _by(rx: re.Pattern[str]) -> Callable[[str, str], bool]:
    return lambda _sep, part: rx.search(part) is not None


def _origin(card: dict[str, Any], asset_id: str | None, drawn: bool) -> dict[str, Any]:
    return {"id": card.get("id"), "name": card.get("name") or "", "kind": card.get("kind") or "person",
            "noun": cast.subject_of(card, drawn), "asset_id": asset_id}


def _record(mode: str, topics: set[str], change: str, base: dict[str, Any], look: dict[str, Any] | None, main: str | None,
            drawn: bool, look_drawn: bool) -> dict[str, Any]:
    out = {"mode": mode, "topics": sorted(topics), "change": change, "of": {**_origin(base, main, drawn), "minor": minor(base)}, "look": None}
    if look is not None:
        out["look"] = {**_origin(look, picture(look), look_drawn), "worn": _GARMENT.search(card_facts.looks(look)) is not None}
    return out


def pictures(card: dict[str, Any]) -> list[str]:
    """Bilder der Vorlagen in der Reihenfolge, in der der Prompt sie nennt: Ausgangskarte, dann Look."""
    v = card.get("variant") or {}
    of = (v.get("of") or {}).get("asset_id")
    look = (v.get("look") or {}).get("asset_id")
    return [x for x in (of, look) if x] if of else []


# ------------------------------------------------------------------------------------------- Prompt

_SAME = {"person": ("face", "hair", "age", "skin tone", "body"), "animal": ("breed", "face", "fur color and markings", "ears", "tail", "body"),
         "creature": ("face", "body", "skin or fur", "features"), "group": ("faces", "hair", "ages", "skin tones", "bodies")}
_THING = {"vehicle": "the same model, body shape, proportions, wheels, lights and parts", "prop": "the same shape, proportions and parts"}
_NEW = {"color": "the color", "material": "the material", "condition": "the condition", "size": "the size", "era": "the period",
        "drive": "the side of the steering wheel"}


def _list(words: list[str]) -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def expands(card: dict[str, Any]) -> bool:
    """Soll FLUX 3 den Prompt selbst ausbauen? Nur bei einer passenden neuen Figur: Ohne Ausbau trug sie genau die Kleidung der
    Vorlage, auch mit „other pieces“; mit ihm denkt sich das Modell eigene Stücke aus. Nie bei Kindern, der Ausbau könnte den Satz
    zur Kleidung weglassen."""
    v = card.get("variant") or {}
    return v.get("mode") == "match" and (card.get("kind") or "person") in PEOPLE and not safety(card)


def _keep_same(card: dict[str, Any], v: dict[str, Any], who: str) -> str:
    kind, topics = card.get("kind") or "person", set(v.get("topics") or [])
    look = v.get("look") if (v.get("look") or {}).get("asset_id") else None
    desc, said = str(card.get("description") or ""), str(v.get("change") or "")
    said = said if said.rstrip(".!?") in desc else ""  # Hat der Nutzer die Beschreibung danach geändert, gilt nur noch sie
    if kind not in PEOPLE:
        out = f"Exactly the same {who} as in the first image: {_THING[kind]}."
        if look is not None:
            of = f"the clothing of {look['noun']}" if look["kind"] in PEOPLE else look["noun"]
            return (f"{out} The colors, patterns, materials and wear come from {of} in the second image, the shape only from the first image."
                    f"{f' Also new: {said}' if said else ''}")
        facts = card.get("facts") or {}
        new = [f"{words}{f' ({facts[key]})' if facts.get(key) else ''}" for key, words in _NEW.items() if key in topics]
        if not new and not said:
            return f"{out} New is only what is described here."
        new += [f"this: {said.rstrip('.')}"] if said else []
        return f"{out} Changed {'is' if len(new) == 1 else 'are'} only {_list(new)}. Everything not described differently here stays exactly as in the first image."
    being = card_facts.being(card)
    same = [x for x in _SAME[kind if kind == "group" or being == "human" else being] if x.rstrip("s") not in topics and x not in topics]
    head = f"Exactly the same {who} as in the first image: the same {_list(same)}."
    if "clothing" not in topics:
        return f"{head} The clothing is the same as in the first image too; new is only {f'this: {said}' if said else 'what is described here.'}"
    if look is None:
        what = "as described here" if clothes_of(desc) or v.get("change") else "a completely different outfit that suits the character"
        return f"{head} Only the clothing is new, {what}; nothing of the clothing in the first image remains."
    also = f" Different from the second image, as described here: {said}" if said and {"clothing", "piece"} & topics_of(kind, said) else ""
    if look["kind"] in PEOPLE:
        return (f"{head} The clothing comes from {look['noun']} in the second image: exactly the same garments, colors, materials, shoes and "
                f"accessories. From the second image take only the clothing; the {_list(same)} come only from the first image.{also}")
    if look.get("worn"):
        return f"{head} The {who} wears exactly {look['noun']} from the second image.{also}"
    return (f"{head} The clothing is new and designed to match {look['noun']} in the second image: its colors, patterns, materials and wear, made "
            f"into an outfit. Only the {who} is in the picture.{also}")


def _keep_match(card: dict[str, Any], v: dict[str, Any], drawn: bool) -> tuple[str, str]:
    """(Hauptwort im Bildausschnitt, was gleich und was anders ist) für eine passende neue Figur oder ein passendes Stück."""
    kind, of = card.get("kind") or "person", v["of"]["noun"]
    if kind in ("vehicle", "prop"):
        what = "vehicle" if kind == "vehicle" else "object"
        return (f"a new {what} that belongs together with {of} in the first image",
                f"Clearly a different {what} with a shape of its own, designed as a set with the one in the first image: the same design, "
                "materials, colors, ornaments and wear.")
    if kind == "group":
        return (f"a new group of people from the same story as {of} in the first image",
                "Clearly different people, each with a face, hair and body of their own. Their clothing belongs to the same world as in the first "
                "image: the same style, materials, colors and wear, but other pieces.")
    build = card_facts.build(card) if drawn else ""
    return (f"a new character from the same story as {of} in the first image",
            f"{f'{build} ' if build else ''}This is not {of} but somebody else, with a face, hair and body of their own. The clothing belongs to the "
            "same world as in the first image: the same style, materials, colors and wear, but other pieces.")


def prompt(card: dict[str, Any], style: styles.Style | None = None, mine: list[int] | tuple[int, ...] = (),
           things: list[tuple[int, str]] | tuple[()] = ()) -> str:
    """Prompt fürs Hauptbild einer Variante: wie eine Ansicht aus cast.build_prompt (Machart, Ausschnitt, Beschreibung), nur
    sagt er statt „alles gleich“, was bleibt und was neu ist. mine: Fotos, die der Nutzer der neuen Karte mitgibt."""
    v, kind = card["variant"], card.get("kind") or "person"
    drawn = cast.is_drawn(style)
    who = cast.subject_of(card, drawn).removeprefix("the ")
    if v.get("mode") == "match":
        it, keep = _keep_match(card, v, drawn)
        more = f"The new character is the {who} from {cast.ordinals(list(mine))}: the same face, hair and age." if mine and kind == "person" else ""
    else:
        it, keep = "", _keep_same(card, v, who)
        more = f"The same {who} is also shown in {cast.ordinals(list(mine))}." if mine else ""
    return cast.build_prompt(card, "main", with_main=True, style=style, things=things, it=it,
                             keep=" ".join(x for x in (keep, more, safety(card)) if x))
