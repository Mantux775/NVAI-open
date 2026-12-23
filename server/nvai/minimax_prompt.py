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
_QUOTE = re.compile(r'"([^"\n]{1,400})"|“([^”\n]{1,400})”|„([^“”\n]{1,400})[“”]|«\s?([^»\n]{1,400}?)\s?»|「([^」\n]{1,400})」')
_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"“„«(\[])")
_SOUND_LEAD = re.compile(r"^(audio|sound|sounds|ambience|ambient sound|soundscape)\s*:\s*", re.I)
_SOUND_WORDS = re.compile(r"\b(we hear|you hear|can be heard|is heard|are heard|sounds? of|the sound|audible|noise|"
                          r"ambience|ambient)\b", re.I)
_MUSIC_WORDS = re.compile(r"\b(music|score|soundtrack)\b", re.I)
_DIEGETIC = re.compile(r"\b(plays|playing|radio|band|street musician|sings|singing|speaker|stereo)\b", re.I)
_SPEECH_VERB = re.compile(r"\b(says|said|asks|asked|shouts|shouted|calls out|calls|whispers|whispered|replies|"
                          r"replied|answers|answered|sings|tells|yells|exclaims|mutters|adds|speaks|cries)\b", re.I)
# Sprache des Gesprochenen (seit 1.9.15 neu: „Ihr kriegt mich nie!“ galt als Englisch). Sicher spricht H3 laut MiniMax
# Arabisch, Chinesisch, Englisch, Französisch, Deutsch, Italienisch, Japanisch, Koreanisch, Portugiesisch, Russisch und
# Spanisch, andere eingeschränkt. Eigene Schriften erkennt schon der Zeichensatz, sonst zählen häufige kurze Wörter; was
# in zwei Sprachen vorkommt, steht in beiden Listen und hebt sich auf.
_SCRIPTS = (("Japanese", re.compile(r"[\u3040-\u30ff]")), ("Korean", re.compile(r"[\uac00-\ud7af]")),
            ("Chinese", re.compile(r"[\u4e00-\u9fff]")), ("Arabic", re.compile(r"[\u0600-\u06ff]")),
            ("Russian", re.compile(r"[\u0400-\u04ff]")), ("Greek", re.compile(r"[\u0370-\u03ff]")),
            ("Hindi", re.compile(r"[\u0900-\u097f]")))
# Buchstaben, die (fast) nur eine der Sprachen hat; ohne re.I, sonst passt das türkische „ı“ auch auf „I“
_LETTERS = (("Turkish", re.compile(r"[ğışİĞŞ]")), ("Spanish", re.compile(r"[ñ¿¡Ñ]")), ("Portuguese", re.compile(r"[ãõÃÕ]")),
            ("German", re.compile(r"[ßäÄ]")))
_WORDS = {name: frozenset(words.split()) for name, words in {
    "English": "the i you he she it we they is are am was were be been have has had do does did not don't can can't will "
               "won't would should and or but if of to in on at for with from this that these those my your his her our their "
               "me him us them what who where when why how here there now never always no yes hello please thank thanks "
               "let's let go get come i'm you're it's we're they're i'll you'll i've stop look wait die hat man so back off "
               "up out over just know want need right good all one",
    "German": "ich du er sie es wir ihr mich dich sich uns euch mir dir ihm ihn nicht nichts nie niemals kein keine keinen "
              "niemand und oder aber ist sind bist bin war hat habe haben hast wird werden wirst werde der die das den dem "
              "des ein eine einen einem einer mein meine meinen dein deine sein seine unser unsere zu mit von vom zum zur auf "
              "aus bei nach für über unter ohne gegen hier da dort schon noch jetzt gleich komm kommt kommst los wer was wo "
              "wie warum wann ja nein doch hallo alles weg raus rein weiter geh geht gehen danke bitte heute morgen gestern "
              "immer nur auch wenn dann dass weil kann kannst können muss musst müssen will willst wollen soll sehr wieder "
              "vorsicht achtung guten gute gut tag abend nacht schau halt lass endlich mal man so in an am im um",
    "French": "je tu il elle nous vous ils elles on suis es est sommes êtes sont pas ne rien jamais plus merci oui non "
              "bonjour bonsoir salut très trop le la les un une des du de et ou mais avec sans pour par dans sur ici là qui "
              "que quoi où quand comment pourquoi mon ma mes ton ta tes notre votre moi toi lui viens venez allez allons va "
              "vas faut peux peut veux toujours encore maintenant attends attention bien ce cette ça tout",
    "Spanish": "yo tú él ella nosotros ellos el los las un una y o pero es está estoy están eres soy somos no sí que qué "
               "quién dónde cuándo cómo aquí allí gracias hola adiós vamos ven vete por para con sin mi mis tu tus su me te "
               "se nos lo la le muy más nunca siempre nada todo todos ahora hay buenos buenas días quiero puedo tengo de en "
               "al del bien",
    "Italian": "io tu lui lei noi voi loro sono sei è siamo siete non niente mai sempre ciao grazie sì no che chi cosa dove "
               "quando come perché il lo la gli le un una uno e o ma per con senza di da del della nel qui qua mi ti ci vi "
               "si mio mia tuo tua andiamo vieni andate voglio posso ho hai ha tutto tutti adesso ora molto più buongiorno "
               "bene questo questa",
    "Portuguese": "eu você ele ela nós vocês eles sou é está estou estamos são não nunca sempre obrigado obrigada olá oi sim "
                  "que quem onde quando como por para com sem o os as um uma e ou mas de do da dos das no na em meu minha seu "
                  "sua me te se vamos vem vai quero posso tenho tudo agora aqui muito mais bom dia bem isso esta este",
    "Turkish": "ben sen o biz siz onlar beni seni bana sana benim senin bizim evet hayır merhaba selam teşekkürler teşekkür "
               "nasılsın nasıl ne neden nerede kim bu şu bir ve ama için ile çok daha hiç var yok değil gel git gidelim "
               "hadi haydi dur tamam şimdi burada buraya artık her zaman lütfen güle iyi günler geceler mi mı mu mü",
}.items()}
_ELISION = {"French": re.compile(r"\b(?:j|l|n|qu|c|d|s|t|m)['’](?=\w)", re.I)}
_MUSIC_LEAD = re.compile(r"^(music|score|soundtrack)\s*:\s*", re.I)


def is_h3(text: str) -> bool:
    """Steht der Prompt schon im MiniMax-Format?"""
    return FIELD in (text or "")


def language(words: str, context: str = "") -> str:
    """Sprache des Gesprochenen für den Kennzeichner in `<d>[…]`. Ein kurzer Ausruf verrät sie oft nicht („Alarm!“): dann
    gilt die Sprache des Textes darum herum (context), sonst Englisch."""
    for name, pattern in _SCRIPTS:
        if pattern.search(words):
            return name
    tokens = re.findall(r"[^\W\d_]+(?:['’][^\W\d_]+)?", words.replace("İ", "i").lower().replace("’", "'"))
    score = {name: sum(w in vocabulary for w in tokens) for name, vocabulary in _WORDS.items()}
    for name, pattern in _LETTERS:
        score[name] += 2 * bool(pattern.search(words))
    for name, pattern in _ELISION.items():
        score[name] += len(pattern.findall(words))
    best = max(score.values())
    top = [name for name, value in score.items() if value == best]
    if best and len(top) == 1:
        return top[0]
    around = language(context) if context.strip() else "English"
    return around if not best or around in top else top[0]


# Schrift im Bild statt Rede („a sign reading "OPEN"“): bleibt laut Leitfaden in Anführungszeichen, ohne <d> (22.12.2026)
_SIGN = re.compile(r"\b(signs?|signboard|labels?|labell?ed|lettering|letters|banner|poster|neon|billboard|plaque|logo|"
                   r"titled?|number plate|license plate|screen|display|reads|reading|inscription|written|schild\w*|"
                   r"aufschrift|schriftzug|panneau|enseigne|affiche|inscription|tabela|levha|afiş)\b[^.!?\"“”„«»]{0,40}$|"
                   r"(?:招牌|标牌|牌子|海报|标语|写着|写有)[^。！？“”「」]{0,20}$", re.I)


def lettering(sentence: str) -> bool:
    """Steht alles in Anführungszeichen in diesem Satz als Schrift im Bild (Schild, Etikett), nicht als Rede?"""
    found = list(_QUOTE.finditer(sentence))
    return bool(found) and all(_SIGN.search(sentence[max(0, m.start() - 70):m.start()]) for m in found)


def first_shot(text: str) -> str:
    """Die erste Einstellung eines Prompts im MiniMax-Format als Fließtext, für ein Startbild (seit 1.9.16): ohne
    Feldnamen, Ton und Musik, ohne Sprecherkennung; für Gesprochenes steht nur noch „“.“, der Satz fällt damit weg."""
    body = text.split(FIELD, 1)[-1].lstrip(" :")
    body = re.split(r"(?:overall_soundscape|non_diegetic_music)\s*:", body, maxsplit=1)[0]
    shot = re.split(r"\[Shot\s*(?:[2-9]|1\d)\]", re.sub(r"^\s*\[Shot\s*1\]\s*", "", body), maxsplit=1)[0]
    return " ".join(re.sub(r"\s*\(S\d\)", "", _D_BLOCK.sub("“.” ", shot)).split())


def _sentences(text: str) -> tuple[list[str], list[str]]:
    """Sätze, mit Gesprochenem als Platzhalter \\x00n\\x00 und Schrift im Bild als \\x02n\\x02 (Satzzeichen darin trennen sonst
    mitten im Zitat)."""
    quotes: list[str] = []

    def keep(m: re.Match) -> str:
        quotes.append(next(g for g in m.groups() if g is not None).strip())
        if _SIGN.search(text[max(0, m.start() - 70):m.start()]):
            return f"\x02{len(quotes) - 1}\x02"
        # Endet das Gesprochene mit einem Satzzeichen, beginnt danach ein neuer Satz (Marke \x01)
        end = "\x01" if re.search(r"[.!?]$", quotes[-1]) else ""
        return f"\x00{len(quotes) - 1}\x00{end}"

    flat = " ".join(_QUOTE.sub(keep, text).split())
    parts = []
    for chunk in re.split(r"\x01\s+(?=[A-Z0-9])", flat):
        parts += _SENT.split(chunk.replace("\x01", ""))
    return [s.strip() for s in parts if s.strip()], quotes


def _restore(sentence: str, quotes: list[str]) -> str:
    around = re.sub(r"[\x00\x02]\d+[\x00\x02]", " ", sentence)
    spoken = re.sub(r"\x00(\d+)\x00",
                    lambda m: f"<d>[{language(quotes[int(m.group(1))], around)}] {quotes[int(m.group(1))]}</d>", sentence)
    return re.sub(r"\x02(\d+)\x02", lambda m: f'"{quotes[int(m.group(1))]}"', spoken)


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
        # Fehlt die Sprache in der Klammer, ergänzen
        return re.sub(r"<d>\s*(?!\[)([^<]*)</d>", lambda m: f"<d>[{language(m.group(1))}] {m.group(1).strip()}</d>", text)
    sentences, quotes = _sentences(text)
    if not quotes:
        return text
    talking = [i for i, s in enumerate(sentences) if "\x00" in s]
    verbs = sum(len(_SPEECH_VERB.findall(sentences[i])) for i in talking)
    if len(talking) == 1 and verbs == 1 and "(S1)" not in sentences[talking[0]]:
        sentences[talking[0]] = _SPEECH_VERB.sub(lambda m: f"(S1) {m.group(0)}", sentences[talking[0]], count=1)
    return " ".join(_restore(s, quotes) for s in sentences)


_VOICE_IDEA = re.compile(r"\b(sag\w*|ruf\w*|sing\w*|sprech\w*|sprich\w*|flüster\w*|schrei\w*|frag\w*|antwort\w*|"
                         r"erzähl\w*|murmel\w*|says?|said|speak\w*|talk\w*|shout\w*|yell\w*|whisper\w*|ask\w*|"
                         r"answer\w*|repl\w*|tell\w*|call\w*|mutter\w*|dit|disent|crie\w*|chant\w*|murmur\w*|parl(?:e|ent|er|ons|ez|ait|ant)|demande\w*|"
                         r"répond\w*|söyl\w*|diyor|bağır\w*|fısılda\w*|konuş\w*|sor(?:uyor|ar)|şarkı\w*)\b|"
                         r"[说喊唱问叫讲答]|低语|耳语", re.I)
_MUSIC_IDEA = re.compile(r"musik|musique|müzik|音乐|配乐|歌曲|\bmusic|\bscore\b|soundtrack|melod|orchest|\bsong\b|\blied\b|\bbeat\b", re.I)


def spoken_hint(idea: str) -> str:
    """Zusatz zur Nutzernachricht: wie die Worte des Nutzers (mark_spoken) stehen sollen, oder dass es keine gibt."""
    if any(not sign for _, sign in _quotes(idea)):
        return ("\nKeep every <d>...</d> block of the idea letter by letter, at its place in the course of the action, before "
                "the sentence about the camera. Write each one as: the man (or woman, child ...) with a ... voice (S1) says: "
                "<d>...</d>, a second speaker is (S2).")
    return "\nThe idea gives no spoken words: write no <d> block and no dialogue."


def mark_spoken(idea: str) -> str:
    """Idee mit den gesprochenen Worten schon in der `<d>`-Form an ihrer Stelle: Eine Liste am Ende der Nachricht setzte
    das Sprachmodell auch ans Ende der Beschreibung, hinter die Kamera."""
    idea = idea or ""

    def mark(m: re.Match) -> str:
        words = next(g for g in m.groups() if g is not None).strip()
        if _SIGN.search(idea[max(0, m.start() - 70):m.start()]):
            return m.group(0)
        return f"<d>[{language(words, _around(idea))}] {words}</d>"

    return _QUOTE.sub(mark, idea)


def _around(idea: str) -> str:
    """Die Idee ohne das Zitierte: verrät die Sprache, wenn das Zitat zu kurz ist."""
    return _QUOTE.sub(" ", idea or "")


def _quotes(idea: str) -> list[tuple[str, bool]]:
    """Anführungszeichen der Idee: (Text, ist Schrift im Bild)."""
    return [(next(g for g in m.groups() if g is not None).strip(),
             bool(_SIGN.search(idea[max(0, m.start() - 70):m.start()]))) for m in _QUOTE.finditer(idea or "")]


def _plain(words: str) -> str:
    return re.sub(r"\W+", " ", words or "").strip().lower()


_D_BLOCK = re.compile(r"<d>\s*(?:\[[^\]]*\])?\s*(.*?)\s*</d>[.\s]*", re.S)
_SPEECH_CLAUSE = re.compile(r"[,;]?\s*(?:\b(?:and|then|who|while|as (?:he|she|they)|he|she|they)\s+)*(?:\(S\d\)\s*)?(?:\w+ly\s+)?"
                            + _SPEECH_VERB.pattern + r"[^.!?]*$", re.I)


def _place_forgotten(parts: list[str], before: str) -> tuple[int, str]:
    """Stelle und Anfang für einen Satz, den das Sprachmodell vergaß: hinter den vorigen Satz des Nutzers (before), sonst
    hinter „… as he shouts.“, sonst vor die abschließenden Sätze zur Kamera."""
    who = "The person in the picture (S1) says"
    if before:
        for i, s in enumerate(parts):
            if "<d>" in s and _plain(before) in _plain(re.sub(r"</?d>|\[[^\]]*\]", " ", s)):
                return i + 1, who
    for i, s in enumerate(parts):
        verb = _SPEECH_VERB.search(s)
        if verb and "<d>" not in s:
            person = re.findall(r"\b(he|she|they)\b", s[:verb.start()], re.I)
            return i + 1, f"{person[-1].capitalize()} (S1) {verb.group(0).lower()}" if person else who
    end = len(parts)
    while end and "<d>" not in parts[end - 1] and re.search(r"\bcamera\b", parts[end - 1], re.I):
        end -= 1
    return end or len(parts), who


def _spoken_blocks(idea: str, found: list[str]) -> list[str]:
    """Zu jeder `<d>`-Klammer der Antwort (found) ihr endgültiger Inhalt, "" = streichen."""
    given = [q for q, sign in _quotes(idea) if not sign]
    around = _around(idea)
    flat = f" {_plain(around)} "
    out: list[str] = []
    i = 0
    for quote in given:
        if i >= len(found):
            break
        # Die Antwort darf einen Satz des Nutzers auf mehrere Klammern verteilen, sonst steht er ganz in der nächsten
        k = next((k for k in range(1, len(found) - i + 1)
                  if _plain(" ".join(found[i:i + k])) == _plain(quote)), None)
        parts = found[i:i + k] if k and k > 1 else [quote]
        out += [f"<d>[{language(quote, around)}] {part}</d>" for part in parts]
        i += len(parts)
    for words in found[i:]:
        # ohne Anführungszeichen vorgegeben („sagt Hallo“), sonst erfunden
        known = _plain(words) and f" {_plain(words)} " in flat
        out.append(f"<d>[{language(words, around)}] {words}</d>" if known else "")
    return out


def bind_idea(idea: str, text: str) -> str:
    """Ausgebauten Prompt an die Vorgabe binden (22.12.2026), weil Sprachmodelle hier zuverlässig dazuerfinden:
    - Was der Nutzer in Anführungszeichen schrieb, steht wörtlich und in seiner Sprache in den `<d>`-Klammern („Er kommt
      nicht mehr.“ kam auf Englisch zurück); vergaß das Modell einen Satz, kommt er dorthin, wo die Beschreibung jemanden
      sprechen lässt, sonst vor den Satz zur Kamera (_place_forgotten).
    - Rede, die der Nutzer nicht vorgab, fällt weg: der ganze Satzteil, wenn in der Idee niemand spricht; nur die Worte,
      wenn jemand sprechen oder singen soll (prompt_check weist dann darauf hin, dass sie fehlen).
    - Musik fürs Publikum steht nur da, wenn die Idee Musik nennt, sonst N/A."""
    given = [q for q, sign in _quotes(idea) if not sign]
    talks = bool(given or _VOICE_IDEA.search(idea or ""))
    head, sep, rest = text.partition(SOUND)
    lead, name, body = head.partition(FIELD)
    if not name:
        lead, body = "", head
    blocks = _spoken_blocks(idea, [m.group(1) for m in _D_BLOCK.finditer(body)])
    count = iter(range(len(blocks)))

    def hold(m: re.Match) -> str:
        i = next(count)
        # Endet das Gesprochene mit einem Satzzeichen, beginnt danach ein neuer Satz (Marke \x01)
        return f"\x03{i}\x03" + ("\x01" if not blocks[i] or re.search(r"[.!?…。！？]</d>$", blocks[i]) else " ")

    parts: list[str] = []
    marker = ""
    for chunk in re.split(r"\x01\s*", _D_BLOCK.sub(hold, body)):
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z\[<])", chunk):
            ids = [int(i) for i in re.findall(r"\x03(\d+)\x03", sentence)]
            if ids and not any(blocks[i] for i in ids):
                sentence = re.sub(r"\s*[:,]?\s*\x03\d+\x03", "", sentence).rstrip(" ,:")
                if not talks:
                    shot = re.match(r"\s*(\[Shot \d+\])\s*", sentence)
                    marker = shot.group(1) + " " if shot else marker
                    sentence = _SPEECH_CLAUSE.sub("", sentence[shot.end():] if shot else sentence).rstrip(" ,:")
                    sentence = re.sub(r"\s*\(S\d\)", "", sentence)
                    if len(sentence.split()) < 8:
                        continue       # „The man shouts“ allein trägt nichts bei
                sentence += "" if re.search(r"[.!?]$", sentence) else "."
            if sentence.strip():
                parts.append(marker + re.sub(r"\x03(\d+)\x03", lambda m: blocks[int(m.group(1))], sentence).strip())
                marker = ""
    said = _plain(" ".join(re.sub(r"</?d>|\[[^\]]*\]", " ", x) for x in blocks))
    for k, quote in enumerate(given):
        if _plain(quote) not in said:
            at, who = _place_forgotten(parts, given[k - 1] if k else "")
            parts.insert(at, f"{who}: <d>[{language(quote, _around(idea))}] {quote}</d>")
    desc = marker + " ".join(parts)
    if desc.count("<d>") == 1 and not re.search(r"\(S\d\)", desc):
        # Genau ein Sprecher ohne Kennung: (S1) vor das Verb, das zur Klammer gehört
        i = desc.index("<d>")
        verbs = [m for m in _SPEECH_VERB.finditer(desc[:i]) if not re.search(r"[.!?]\s", desc[m.end():i])]
        if verbs:
            desc = desc[:verbs[-1].start()] + "(S1) " + desc[verbs[-1].start():]
    out = (lead.strip() + "\n\n" if lead.strip() else "") + (f"{FIELD} " if name else "") + desc
    if not sep:
        return out.strip()
    if MUSIC in rest and not _MUSIC_IDEA.search(idea or ""):
        rest = rest.split(MUSIC)[0].rstrip() + f"\n\n{MUSIC} N/A"
    return f"{out.strip()}\n\n{sep}{rest}"


_TIMELINE = re.compile(r"\[\s*(?:(\d+):)?(\d+(?:\.\d+)?)\s*s?\s*[-–—]\s*(?:\d+:)?\d+(?:\.\d+)?\s*s?\s*\]\s*"
                       r"(?:shot\s*\d+\s*[:.–-]?\s*)?", re.I)
_SHOT_SIZE = re.compile(r"(?:(?:extreme|tight|low-angle|high-angle|aerial|overhead|static|slow|handheld|wide|medium|full|long)"
                        r"[\s-]+)*(?:close-?up|shot|view|angle)\b", re.I)


def timeline_shots(text: str) -> str:
    """„[0s-3s] Medium shot … [3s-5s] Close-up …“ (so empfahl es NVAI-open bis 1.9.14) → die Schnitte von MiniMax:
    „… [Shot 2] At 00:03.000, the camera cuts to a close-up …“. Die erste Einstellung bekommt keine Zeit."""
    marks = list(_TIMELINE.finditer(text))
    if not marks:
        return text
    out = [text[:marks[0].start()].strip()]
    for i, m in enumerate(marks):
        part = text[m.end():marks[i + 1].start() if i + 1 < len(marks) else len(text)].strip()
        if not part:
            continue
        if i:
            at = 60 * int(m.group(1) or 0) + float(m.group(2))
            cut = f"[Shot {i + 1}] At {int(at // 60):02d}:{at % 60:06.3f}, the camera cuts to "
            if _SHOT_SIZE.match(part):
                article = "an " if part[0].lower() in "aeio" else "a "
                part = cut + article + part[0].lower() + part[1:]
            elif re.match(r"(?:a|an|the)\s", part, re.I):
                part = cut + part[0].lower() + part[1:]
            else:
                part = cut + "the next shot. " + part[0].upper() + part[1:]
        elif not out[0] or out[0][-1] in ".!?":
            part = part[0].upper() + part[1:]
        out.append(part)
    return " ".join(x for x in out if x)


def to_h3(text: str, first: bool = False, last: bool = False, seconds: float | None = None) -> str:
    """Fließtext → MiniMax-Format, ohne etwas hinzuzuerfinden. `first`/`last`: Start- bzw. Endbild vorhanden; `seconds`:
    Länge des Clips (für die Zeile zum Endbild)."""
    text = (text or "").strip()
    if not text or is_h3(text):
        return text
    sentences, quotes = _sentences(timeline_shots(text))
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
    last = bool(p.get("end_image") or p.get("end_image_asset_id") or p.get("loop"))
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
