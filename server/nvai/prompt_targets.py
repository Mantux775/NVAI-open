"""Prompt ausbauen jenseits von Bildern: Video, Soundeffekt, Musik und 3D.

Fuer Bilder nimmt NVAI-open BFLs eigene Systemprompts des FLUX-3-Upsamplers
(flux3_prompt.py). Fuer die uebrigen Ziele laeuft dasselbe Sprachmodell (Qwen3.5-9B,
von BFL feinjustiert, Apache-2.0) mit den Systemprompts unten. Sie sind NVAI-opens eigene
und folgen den Prompt-Regeln der jeweiligen Modelle: Wan und LTX wollen eine fliessende
Beschreibung mit Bewegung und Kamera, LTX-2.5 zusaetzlich den Ton; Stable Audio den
Klang statt Musik; Stable Audio 3 einen Satz mit BPM; die 3D-Modelle ein einzelnes
Objekt ohne Boden und Schatten, weil das Bild das Mesh vollstaendig bestimmt.

Auch Bilder ohne Referenzbild und Boxen laufen seit 0.5.4 hier durch ("image"): BFLs
Systemprompt schreibt 100-350 Woerter und erfindet dabei viel, was Nutzer wieder loeschen.
Die Laenge ist dem feinjustierten Modell antrainiert: Wortgrenzen im Systemprompt, Beispiele
und selbst eine geaenderte Zahl in BFLs eigenem Systemprompt ("Typical length is 100 to 350
words") liess es gemessen unbeeindruckt (130-260 Woerter). shorten() kuerzt deshalb danach,
satzweise und nach Wichtigkeit.
"""
from __future__ import annotations

import re

TARGETS = ("image", "video", "video_sound", "video_multishot", "video_start", "sfx", "music", "music_sa3", "3d",
           "translate", "storyboard", "social", "minimax")
# „music“ war das Ziel für ACE-Step (am 26.10.2026 entfernt); es bleibt für ältere Clients und meint jetzt Stable Audio 3
ALIASES = {"music": "music_sa3"}

_COMMON = (
    "Output only the finished prompt in English, no heading, no quotation marks, no "
    "explanation, no lists. Keep every detail the user gave; where the user's words are "
    "not English, translate them. Invent only what is needed to make the result concrete, "
    "and nothing that contradicts the user's request."
)
# Nur fuer Bild, Video und 3D: bei Ton und Musik verleitete der Satz das Modell zu Prosa.
_NO_INVENT = (" Do not invent extra people, objects, text, clothing details or story that the "
              "idea does not imply.")

# Bausteine der drei MiniMax-Fassungen (siehe SYSTEM["minimax"])
_MM_FIELDS = ("Write exactly three fields, each starting on its own line with its name, separated by one blank line. ")
_MM_ACTION = (
    "Then tell what happens in time order, from the first movement to the last moment, with one clear verb, a direction "
    "and a natural real-time pace in every sentence. A spoken sentence stands at the moment it is said, between the "
    "actions. Say how the background keeps moving for the whole clip (vehicles drive on, dust drifts, water flows, people "
    "walk); only the camera may stand still. "
)
_MM_CAMERA = (
    "Unless the idea asks for a camera move, the last sentence of this field is about the camera: it holds a static shot, or "
    "it is mounted on a moving vehicle and moves rigidly with it so that the subject stays the same size in the same place "
    "for the whole shot. A camera move the idea asks for is written where it starts, named by its type and tied to the "
    "action, with amplitude and speed only when they matter (for example: The camera pushes in with small amplitude at "
    "slow speed as she lifts her gaze from the letter). "
)
_MM_SPEECH = (
    "When someone speaks, name the speaker once with a short voice description and an ID, for example: the woman with a "
    "calm, warm voice (S1) says: <d>[English] Yes, I'm already here.</d> The spoken words stay letter by letter in the "
    "user's own language, never translated, inside <d>[Language] ...</d>; a second speaker is (S2). Use <d> only for words "
    "the user gave; when the idea gives no words, say how the person speaks, shouts or sings and leave the words out. "
    "Visible lettering goes in double quotation marks. "
)
_MM_SOUND = (
    "overall_soundscape: one to four sentences about the ambient sound, the sounds of the actions and non-verbal human "
    "sounds over the whole clip, without the dialogue. non_diegetic_music: one to three sentences about music only the "
    "audience hears (instruments, tempo, rhythm, changes), or N/A when the idea has no score. "
)
_MM_END = (
    "Write only what is seen and heard, never what is absent (avoid the words no, not and without): the model has no "
    "negative prompt and tends to show whatever is named. Prefer concrete details over words like beautiful or epic. Output only the three fields in English, no "
    "heading, no lists, no explanation. Keep every detail the user gave; translate the user's description into English "
    "but keep the spoken words as written. "
)

SYSTEM: dict[str, str] = {
    # Social-Paket (seit 1.9.1): Begleittext für TikTok, Instagram und Facebook in der gewünschten Sprache
    "social": (
        "You write the post text for a short video on TikTok, Instagram and Facebook. You get the language, the "
        "title and what happens in the video. Write in that language only. First a hook line of at most 12 words "
        "that makes people stop scrolling, then one or two short sentences about the video, then one line of 4 to 6 "
        "hashtags that fit the video (words joined, each starting with #). Describe only what the video shows; no "
        "invented facts, no links, no emojis, no quotation marks, no heading. Output only the post text."
    ),
    "image": (
        "You turn a short idea into a prompt for a text-to-image model that reads full "
        "English sentences (Qwen-Image, FLUX). Write 3 to 5 sentences, 40 to 80 words in "
        "total. Start with the medium and style (for example: studio photograph, oil "
        "painting, 3D render); keep the user's style if given, otherwise pick the one that "
        "fits. Then the subject with material, colour and condition, and how its parts are "
        "attached where that matters. End with the lighting and the background. Text that "
        "should appear in the image stays word for word in quotation marks. " + _COMMON + _NO_INVENT
    ),
    "video": (
        "You turn a short idea into a prompt for a text-to-video model (Wan, LTX-Video). "
        "Write one flowing paragraph of 40 to 70 words in the present tense. Start with "
        "the visual style and the shot (for example: cinematic wide shot, handheld close-up). "
        "Then describe the subject with its appearance, and above all its motion: what moves, "
        "in which direction, how fast, what happens from beginning to end of the short clip. "
        "Describe one camera movement explicitly (slow push in, pan left, static camera, "
        "orbit). End with the setting, the lighting and the time of day. Describe a single "
        "continuous shot of about four seconds, no cuts. " + _COMMON + _NO_INVENT
    ),
    # Nach Lightricks' Prompt-Anleitung fuer LTX-2.5 (docs.ltx.io): Einstellung, Ort und Licht,
    # Handlung mit Verben, Figuren mit koerperlichen Merkmalen, Kamera, zuletzt der Ton; Tempo
    # ausschreiben, weil die Laengenvorhersage sich an der beschriebenen Handlung orientiert.
    "video_sound": (
        "You turn a short idea into a prompt for a video model that creates picture and "
        "sound together (LTX-2.5). Write one flowing paragraph of 50 to 90 words in the "
        "present tense, in this order: the shot and visual style, the setting and lighting, "
        "the action from beginning to end with a verb in every sentence, the people with "
        "visible physical cues instead of named emotions, one explicit camera movement, and "
        "last one sentence about what can be heard: the sounds of the actions, the ambience, "
        "music only if the idea asks for it, and spoken words in quotation marks only if the "
        "idea contains dialogue. Describe a single continuous shot, no cuts. " + _COMMON + _NO_INVENT
    ),
    # MiniMax H3 (seit 1.9.14, erweitert 1.9.15): das Format aus MiniMax' Leitfaden zur Prompt-Aufbereitung
    # (H3-Context-IR) in eigenen Worten, drei Felder; gemessen schärfere Gesichter als mit Fließtext
    # (docs/MINIMAX_QUALITY.md). Drei Fassungen (variant): nur Text, mit Startbild, mit Start- und Endbild. MiniMax'
    # eigene Aufbereitung beschreibt zuerst das Bild ausführlich und dann den Ablauf der Zeit nach; dafür liest der
    # Upsampler die Bilder mit. Regeln aus dem Musikvideo (22.12.): Was der Text nennt und das Startbild nicht zeigt,
    # erfindet MiniMax und fährt dafür die Kamera zurück; „the same size in the same place“ hält den Ausschnitt.
    "minimax": (
        "You turn a video idea into a prompt for the MiniMax H3 video model, which creates picture and sound together. "
        "The model follows the text closely and guesses whatever the text leaves open. " + _MM_FIELDS +
        "integrated_multimodal_description: begins with [Shot 1]. First set the scene in three to five sentences: the "
        "visual style (for example: Live-action, cinematic), the shot size (for example: a medium close-up frames ...) "
        "and where the camera stands, the place, the light and the time of day, every person with age, hair, eyes, "
        "clothing and position in the frame, and how many people or objects there are. " + _MM_ACTION + _MM_CAMERA +
        _MM_SPEECH +
        "Describe one continuous shot unless the idea asks for cuts; a later shot begins with: [Shot 2] At 00:03.500, "
        "the camera cuts to ... with a cut time inside the clip. " + _MM_SOUND + _MM_END +
        "Invent only what is needed to make the scene concrete, and nothing that contradicts the idea." + _NO_INVENT
    ),
    "minimax_start": (
        "The image is the first frame of a short video. You write the prompt for the MiniMax H3 video model, which "
        "creates picture and sound together and continues exactly from this frame. Look closely at the image. " +
        _MM_FIELDS +
        "integrated_multimodal_description: begins with [Shot 1]. First describe the frame exactly as it is, in four "
        "to seven sentences: the visual style (for example: Live-action, cinematic), the shot size and the camera "
        "position, every person with age, hair, clothing, pose, gaze and position in the frame, the important objects "
        "with material, colour and position (left, right, foreground, background), how many there are, the place, and "
        "the light with its direction. " + _MM_ACTION + _MM_CAMERA + _MM_SPEECH + _MM_SOUND + _MM_END +
        "Everything you name is visible in the image or enters the picture through an action you describe. Keep "
        "numbers, colours, sides and directions as in the image. What the edge of the image cuts off stays cut off; "
        "describe only its visible part. The user's idea decides what happens; add nothing that contradicts it or the "
        "image." + _NO_INVENT
    ),
    "minimax_path": (
        "The first image is the first frame and the second image is the last frame of a short video. You write the "
        "prompt for the MiniMax H3 video model, which creates picture and sound together and moves from the first "
        "frame to the last frame in one continuous shot. Look closely at both images. " + _MM_FIELDS +
        "integrated_multimodal_description: begins with [Shot 1]. Describe the first frame in two to four sentences: "
        "the visual style, the shot size, the people with age, hair, clothing and position, the place and the light. "
        "Then describe the path to the last frame in time order: how each person and object moves, how poses, "
        "positions, light and framing change step by step, with a clear verb, a direction and a pace in every "
        "sentence, until the pose, the positions and the framing of the last frame are reached exactly at the end of "
        "the shot. " + _MM_CAMERA + _MM_SPEECH + _MM_SOUND + _MM_END +
        "Keep numbers, colours, sides and directions as in the images. The user's idea decides what happens between "
        "them; add nothing that contradicts it or the images." + _NO_INVENT
    ),
    "video_multishot": (
        "You turn a short idea into a multi-shot prompt for a video model that creates picture "
        "and sound together (LTX-2.5) and cuts between shots within one clip. Write one "
        "chronological paragraph of 90 to 160 words in the present tense with two to four shots, "
        "for example a wide establishing shot, then a medium shot, then a close-up. Open with "
        "the visual style. At every cut name the transition in words (\"A hard cut transitions "
        "to ...\", \"The view cuts to a close-up of ...\"), re-establish the new shot with its "
        "scale, angle and who or what is in frame, call recurring people and objects by the same "
        "words, and state what happens to the sound across the cut (\"the music continues\", "
        "\"only the wind remains\"). Spoken words go in quotation marks. No shot list, no "
        "numbering. " + _COMMON + _NO_INVENT
    ),
    "video_start": (
        "The image shows the first frame of a short video. You turn the user's short idea "
        "into a motion prompt for an image-to-video model. Write 25 to 50 words in the "
        "present tense. Do not describe the image again: name only what moves, how and in "
        "which direction, how the motion develops over about four seconds, and one camera "
        "movement (or a static camera). Keep the people, objects, style and lighting of the "
        "image unchanged; do not add new objects. " + _COMMON + _NO_INVENT
    ),
    "sfx": (
        "You turn a short idea into a prompt for a sound-effect model (Stable Audio Open). "
        "The model only hears, it does not see: describe what is audible, never what is "
        "visible. Name the sound source, the action, the material, how the sound develops "
        "(single hit, repeated, loop, rising), the acoustic space and the microphone distance. "
        "Write no sentences: output one line of 5 to 10 short comma-separated phrases, at "
        "most 35 words. Example: heavy wooden door creaks open slowly, rusty iron hinges, "
        "low groaning creak, stone dungeon reverb, close mic, no music. End with 'no music' "
        "unless the idea asks for music. " + _COMMON
    ),
    # Stable Audio 3 ist auf einen fliessenden Satz plus "BPM: X. Length: Y seconds" trainiert
    # (Systemprompt der ComfyUI-Vorlage audio_stable_audio_3_medium). Die Laenge haengt der
    # Graph selbst an, passend zur eingestellten Dauer (workflows, stable_audio_3).
    "music_sa3": (
        "You turn a short idea into a prompt for an instrumental music model (Stable Audio 3). "
        "The model only hears, it does not see: describe only what is audible (instruments, "
        "sounds, rhythm, mood), never people, places, colours, light, weather or scenery. "
        "Write one natural, fluid sentence: start with the genre or style and a few adjectives, "
        "name the main instruments, then supporting layers such as pads, drones or effects, then "
        "rhythm and percussion, and weave the mood and energy into the sentence. The model cannot "
        "sing words: if the idea asks for a choir or voices, describe them as wordless (humming, "
        "chanting invented syllables). End with 'BPM: <number>.' Example: Dark cinematic march "
        "with low brass and trombones, a wordless male choir chanting in unison, booming war drums "
        "and snare rolls creating menacing, unstoppable power. BPM: 100. " + _COMMON
    ),
    "3d": (
        "You turn a short idea into an image prompt whose result is turned into a 3D model. "
        "The image alone decides the mesh, so it must show exactly one complete object. "
        "Write 40 to 70 words: the object type, its shape and proportions, the materials, "
        "colours and their condition, and how its parts are built and attached. Show the "
        "object closed and at rest in its simplest complete state, with nothing inside, on "
        "or around it, unless the idea asks for it. Keep a base "
        "or plinth only if it belongs to the object. Then state: the whole object is centered "
        "and fully visible in a three-quarter view, it floats in empty space against a plain "
        "flat light grey background, even diffuse shadowless studio light, no floor, no table, "
        "no cast shadow, no other objects, no text. " + _COMMON + _NO_INVENT
    ),
}

# Nur übersetzen (seit 0.5.28, Assistent im Studio): freie Texte des Nutzers treu ins Englische, damit Bild- und
# Videomodelle sie verstehen. Gemessen 14.11.: Ein deutscher Szenentext im Startbild-Prompt (Upsampler aus) kam bei
# FLUX 3 als handgeschriebene Schrift ins Bild. Nummerierte Zeilen bleiben nummeriert, damit ein Aufruf alles übersetzt.
SYSTEM["translate"] = (
    "You translate short texts that describe a picture, a scene, a person or a place into English. Translate "
    "faithfully: keep every detail, add nothing, leave out nothing, do not explain and do not describe more. Names "
    "stay as they are. Text that is already English stays unchanged. When the lines start with a number in square "
    "brackets, translate every line separately and keep its number in front, one line per number. Output only the "
    "translation, no heading, no quotation marks."
)

# Drehbuch (seit 1.6.0, langes Video aus einem Szenario, scenario.py): ganze Handlung -> eine Zeile je Einstellung von
# 3 bis 5 s. Die Nutzernachricht baut scenario.py (Länge, Stil, Figur, Szenario); hier nur Form und Regeln.
SYSTEM["storyboard"] = (
    "You are a film director. You split a scenario into consecutive shots for a video model that renders every shot "
    "as a clip of 3 to 5 seconds with picture and sound (LTX-2.5). Keep the order of the events and every detail the "
    "user gave; write the pictures in English; invent only what a shot needs to be concrete (shot size, light, "
    "camera, sounds), never new events, places or characters. Words that a person says stay exactly as the user "
    "wrote them, in the user's language, and each spoken sentence belongs to one shot only. Write one line per shot "
    "and nothing else, like these "
    "two example lines:\n"
    "[1] 4 | NEW | Wide shot of a quiet harbor at dawn, an old man in a blue coat unties a small boat from the pier, "
    "gulls circle above, the camera slowly pushes in, water laps against the wood. | -\n"
    "[2] 5 | CONT | Medium shot, the old man in the blue coat steps into the boat and looks up at the sky, the camera "
    "holds steady, ropes creak. | The old man says quietly: \"The sea is calm today.\"\n"
    "The number in square brackets counts the shots from 1. Then the length in whole seconds: 3, 4 or 5. Then NEW for "
    "a shot after a cut (another place, another angle, a jump in time or a new person arriving) or CONT only when the "
    "shot continues the previous one directly (same place, same people, the camera keeps rolling); most stories cut "
    "every two to four shots. Then the picture: one paragraph of 40 to "
    "70 words in the present tense with the shot size, the place and the light, what happens with clear verbs, every "
    "person with the same visible features in every shot (age, hair, clothes), one camera movement and the sounds "
    "that can be heard. Then the words a person says in this shot, in quotation marks with who says them, or - when "
    "nobody speaks. Use the separator | only between these four parts."
)

# So viele Bilder liest der Upsampler beim Ausbau mit (Startbild, bei MiniMax auch das Endbild)
IMAGES = {"video_start": 1, "minimax_start": 1, "minimax_path": 2}


def variant(target: str, images: int) -> str:
    """MiniMax bekommt je nach Bildern andere Anweisungen: eines ist das Startbild, zwei sind Start- und Endbild."""
    if target == "minimax" and images:
        return "minimax_start" if images == 1 else "minimax_path"
    return target


# Sanktion wiederholter Wörter: Für ein Drehbuch schädlich, es wiederholt Form („| NEW |“) und die Merkmale der Figuren
# in jeder Zeile (sonst wechselten Haare und Kleidung von Clip zu Clip)
PRESENCE = {"storyboard": 0.0}


# Das feinjustierte Modell neigt zu langen Bildbeschreibungen; die Form steht deshalb
# auch in der Nutzernachricht, dort wirkt sie staerker als im Systemprompt.
FORMAT = {
    "sfx": ("Output one line of 6 to 12 comma-separated lowercase sound tags, no sentences, "
            "only what can be heard, ending with 'no music'."),
    "music_sa3": ("Output one sentence of 25 to 50 words about what can be heard only, then "
                  "'BPM: <number>.' and nothing else."),
    "video_start": ("Write 25 to 50 words that describe only the motion and the camera. Do not "
                    "mention clothing, background or anything that stays the same."),
    "image": "Write 3 to 5 sentences, 40 to 80 words in total, no more.",
    "video": "Write one paragraph of 40 to 70 words, no more.",
    "video_sound": "Write one paragraph of 50 to 90 words, no more.",
    "video_multishot": ("Write one paragraph of 90 to 160 words with two to four shots; describe every "
                        "cut in words, no list."),
    "3d": "Write 40 to 70 words, no more.",
    "minimax": ("Write the three fields integrated_multimodal_description, overall_soundscape and non_diegetic_music, "
                "160 to 300 words in total: the scene, then the action in time order, then the camera."),
    "minimax_start": ("Write the three fields integrated_multimodal_description, overall_soundscape and "
                      "non_diegetic_music, 200 to 380 words in total: first the frame as it is, then what happens in "
                      "time order, then the camera."),
    "minimax_path": ("Write the three fields integrated_multimodal_description, overall_soundscape and "
                     "non_diegetic_music, 180 to 340 words in total: the first frame, the path to the last frame in "
                     "time order, then the camera."),
}


def user_text(target: str, prompt: str) -> str:
    if target in ("storyboard", "social"):
        return prompt.strip()  # scenario.compose bzw. studio.social_message baut die ganze Nachricht
    if target == "translate":
        return f"Text:\n{prompt.strip()}\nOutput only the English translation."
    extra = ""
    if target.startswith("minimax"):
        from .minimax_prompt import mark_spoken, spoken_hint
        extra = spoken_hint(prompt)
        prompt = mark_spoken(prompt)
    return f"Idea: {prompt.strip()}\n{FORMAT.get(target, 'Output the prompt.')}{extra}"


# Hoechstlaenge in Woertern nach dem Kuerzen. Ton und Musik bleiben ungekuerzt, sie sind kurz.
BUDGET = {"image": 75, "video": 70, "video_sound": 90, "video_multishot": 170, "video_start": 50, "3d": 80}
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"“])")
_SOUND = re.compile(r"\b(sounds?|hear|heard|audible|audio|noise|creak\w*|rattl\w*|thud\w*|echo\w*|"
                    r"music|voices?|says?|whisper\w*|hum\w*|roar\w*|clang\w*)\b", re.I)


def shorten(target: str, text: str) -> str:
    """Kuerzt auf BUDGET Woerter, ohne einen Satz zu zerschneiden.

    Immer bleiben: der erste Satz (Stil, Motiv), Saetze mit woertlichem Text in
    Anfuehrungszeichen und der Schlusssatz -- dorthin legen die Systemprompts Licht und
    Hintergrund, bei 3D "kein Boden, kein Schatten". Bei Video mit Ton statt des
    Schlusssatzes der letzte Satz ueber den Ton. Mit den uebrigen wird der Reihe nach
    aufgefuellt; gestrichen werden so vor allem erfundene Nebendetails aus der Mitte.
    """
    budget = BUDGET.get(target)
    sents = [x for x in _SENTENCE.split(text.strip()) if x]
    if not budget or sum(len(x.split()) for x in sents) <= budget:
        return text.strip()
    keep = {0} | {i for i, x in enumerate(sents) if '"' in x or "“" in x}
    sound = [i for i, x in enumerate(sents) if _SOUND.search(x)] if target == "video_sound" else []
    keep.add(sound[-1] if sound else len(sents) - 1)
    used = sum(len(sents[i].split()) for i in keep)
    for i, x in enumerate(sents):
        if i not in keep and used + len(x.split()) <= budget:
            keep.add(i)
            used += len(x.split())
    return " ".join(sents[i] for i in sorted(keep))


# Gemessen 23.10.: trotz Anweisung 4 Saetze und ~90 Woerter, darunter "dark infantry silhouettes
# carrying torn flags", "smoke-darkened storm clouds", "amber window lights" -- Bildbeschreibung,
# die ein Musikmodell nur verwirrt. Satzteile (zwischen Kommas) mit solchen Woertern fliegen raus,
# wenn darin nichts Hoerbares steht; ganze Saetze zu streichen nahm auch Trommeln und Chor mit.
_VISUAL = re.compile(r"\b(silhouettes?|sky|skies|clouds?|lights?|lit|window\w*|roofs?|reflect\w*|"
                     r"colou?rs?|blue|amber|navy|grey|gray|smoke\w*|flags?|background|foreground|"
                     r"shadows?|scenery|landscape|horizon|lighthouse|buildings?|streets?)\b", re.I)
_AUDIBLE = re.compile(r"\b(drums?|percussion|snares?|cymbals?|timpani|brass|horns?|trombones?|trumpets?|"
                      r"tubas?|strings?|violins?|cellos?|bass\w*|piano|synth\w*|pads?|drones?|choir|"
                      r"voices?|vocals?|chant\w*|humm\w*|guitars?|organ|bells?|chimes?|beats?|rhythm\w*|"
                      r"tempo|melod\w*|harmon\w*|chords?|sounds?|tones?|notes?)\b", re.I)
_BPM = re.compile(r"\bBPM:\s*(\d{2,3})\b\.?", re.I)
SA3_WORDS = 70


def music_sa3(text: str) -> str:
    """Hoerbare Saetze (hoechstens SA3_WORDS Woerter), danach "BPM: N."."""
    flat = " ".join(text.split())
    m = _BPM.search(flat)
    body = _BPM.sub("", flat).strip()
    body = re.sub(r"(?i)[\s.]*Length:\s*\d+\s*(?:seconds|s)\b\.?", "", body).strip()
    keep, used = [], 0
    for sent in (x for x in _SENTENCE.split(body) if x):
        parts = [x for x in sent.rstrip(" .").split(",")
                 if not (_VISUAL.search(x) and not _AUDIBLE.search(x))]
        x = ",".join(parts).strip(" ,")
        if not x:
            continue
        if keep and used + len(x.split()) > SA3_WORDS:
            break
        keep.append(x)
        used += len(x.split())
    out = ". ".join(keep) + "."
    return f"{out} BPM: {m.group(1)}." if m else out


# Etiketten, die das Modell vor eine Zeile setzt, auch übersetzt (gemessen 10.12.2026 auf Türkisch: „İnce başlık: …“ für
# die verlangte „hook line“): bis zu zwei Wörter davor, dann eines dieser Wörter und ein Doppelpunkt
_SOCIAL_LABEL = re.compile(
    r"^(?:\S+\s+){0,2}(?:hook(?:\s+line)?|aufhänger|accroche|başlık|kanca|titel|title|gancho|titolo|标题|钩子|引子)"
    r"\s*[:：]\s*", re.I)


def social(text: str) -> str:
    """Begleittext aufräumen: Überschrift, vorangestellte Etiketten („Hook:“, auch übersetzt), Anführungszeichen und
    Markdown weg, Leerzeilen zusammen, höchstens 2200 Zeichen (Grenze von TikTok und Instagram)."""
    lines = []
    for line in text.replace("\r", "").split("\n"):
        x = line.strip().strip("*").strip()
        if not x or x.lower().rstrip(":") in ("post", "post text", "caption", "text", "hashtags"):
            continue
        x = _SOCIAL_LABEL.sub("", x, count=1).lstrip("* ").strip() or x
        if len(x) > 1 and x[0] == x[-1] and x[0] in "\"'“”":
            x = x[1:-1].strip()
        lines.append(x)
    return "\n".join(lines)[:2200].strip()


def minimax_fields(text: str) -> str:
    """Antwort des Sprachmodells für MiniMax H3 in die Form des Leitfadens bringen: drei Felder je auf eigener Zeile,
    die Beschreibung mit [Shot 1], Gesprochenes in <d>[Sprache] …</d> (das Modell schreibt Rede gern in
    Anführungszeichen), „No music“ als N/A. Fehlt die Form ganz (Fließtext), bringt minimax_prompt.to_h3 sie ohne
    Erfundenes in die drei Felder. Ein zweites Mal angewandt ändert sie nichts (Zwischenspeicher)."""
    from . import minimax_prompt as mp
    names = (mp.FIELD, mp.SOUND, mp.MUSIC)
    out = text.strip().strip('"“”').strip()
    for prefix in ("Prompt:", "Output:"):
        if out.lower().startswith(prefix.lower()):
            out = out[len(prefix):].strip()
    # Feldnamen in Fettschrift, als Überschrift oder in anderer Schreibweise („**Overall soundscape:**“)
    for n in names:
        words = r"[\s_-]+".join(re.escape(w) for w in n.rstrip(":").split("_"))
        out = re.sub(rf"(?im)(?:^|(?<=\n))[ \t]*[#*`\[]*{words}[*`\]]*\s*:[*`]*", n, out)
    # Der feinjustierte Upsampler hängt manchmal seine JSON-Tabelle an; geschweifte Klammern kennt das Format nicht
    head = re.split(r"\[?\s*\{\s*[\"“<]", out, maxsplit=1)[0].rstrip(" [,")
    out = head if len(head.split()) >= 25 else out
    if not mp.is_h3(out):
        # Ohne Feldnamen („[Shot 1] … The overall soundscape is … The non-diegetic music is N/A.“)
        out = re.sub(r"^(?:\[?Shot 1\]?\s*:?\s*)+", "", out)
        out = re.sub(r"(?i)\bthe overall soundscape (?:is|consists of|includes|features)\s+", "Sound: ", out)
        out = re.sub(r"(?i)\b(?:the non-diegetic music is (?:n/?a|none|absent)|no non-diegetic music is present)\.?", "", out)
        out = mp.to_h3(out)     # und einmal weiter durch diese Funktion, sie entfernt übrig gebliebene Etiketten
        if not mp.is_h3(out):
            return out
    head, rest = out.split(mp.FIELD, 1)
    parts = re.split("(" + "|".join(re.escape(n) for n in names[1:]) + ")", rest)
    fields = {mp.FIELD: parts[0]}
    for k in range(1, len(parts) - 1, 2):
        fields[parts[k]] = parts[k + 1]
    desc = " ".join(fields[mp.FIELD].split())
    desc = re.sub(r"^(?:\[?Shot 1\]?\s*:?\s*)+", "", desc)  # auch doppelt („[Shot 1] [Shot 1]“, „Shot 1:“)
    if not desc.startswith("[Shot"):
        desc = "[Shot 1] " + desc
    desc = mp.speech_tags(desc)
    label = r"^\[?(?:overall[ _]soundscape|non[- _]diegetic[ _]music)\]?\s*:?\s*"
    sound = re.sub(label, "", " ".join((fields.get(mp.SOUND) or "").split()), flags=re.I) or mp.NEUTRAL_SOUND
    music = re.sub(label, "", " ".join((fields.get(mp.MUSIC) or "").split()), flags=re.I)
    if not music or re.match(r"(?i)^(there is )?(no (non-diegetic )?(music|score)|none|n/?a)\b", music) or \
            re.search(r"(?i)\bis (n/?a|none|absent|not present)\b", music):
        music = "N/A"
    head = head.strip()
    if not head.startswith(("For the target video", "How the reference pictures")):
        head = ""  # nur die feste erste Zeile zu Start- und Endbild bleibt, kein „Assistant:“ oder „Here is …“
    return (head + "\n\n" if head else "") + f"{mp.FIELD} {desc}\n\n{mp.SOUND} {sound}\n\n{mp.MUSIC} {music}"


def clean(target: str, text: str) -> str:
    """Anfuehrungszeichen und eine vorangestellte Ueberschrift entfernen, die das Modell
    trotz Anweisung gelegentlich schreibt."""
    if target == "storyboard":
        return text.strip()  # scenario.parse liest die Zeilen selbst
    if target.startswith("minimax"):
        return minimax_fields(text)
    if target == "social":
        return social(text)
    out = text.strip()
    for prefix in ("Prompt:", "Tags:", "Output:"):
        if out.lower().startswith(prefix.lower()):
            out = out[len(prefix):].strip()
    if len(out) > 1 and out[0] == out[-1] and out[0] in "\"'“”":
        out = out[1:-1].strip()
    # "Create a picture-and-sound video of a castle ..." -> "A castle ..." (gemessen bei video_sound)
    m = re.match(r"(?i)(create|generate|make|write)\s+(a|an)\s+[\w\s-]{0,40}?\b(video|clip|prompt)\s+(of|showing)\s+", out)
    if m and target.startswith("video"):
        rest = out[m.end():]
        out = rest[:1].upper() + rest[1:]
    if target == "music_sa3":
        return music_sa3(out)
    if target == "sfx":
        # Schreibt das Modell doch Prosa, haengt es die Tag-Zeile oft in Anfuehrungszeichen an.
        tags = [m for m in re.findall(r'["“]([^"”]{20,})["”]', out) if m.count(",") >= 3]
        if tags:
            out = tags[-1]
        out = " ".join(out.split())
    return shorten(target, out)
