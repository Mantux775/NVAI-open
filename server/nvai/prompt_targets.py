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

Video-Prompts schreibt seit 1.9.16 ein unveraendertes Sprachmodell (jobs.text_writer): Der Upsampler beschreibt auch dort
ein Standbild in 180 bis 220 Woertern, und beim Kuerzen fiel gerade die Handlung weg (aus "sie blaettert um und die Kinder
lachen" blieb "Keep the camera fixed"). Qwen3.5-9B und Qwen3-VL-4B halten sich an Laenge und Aufbau (2 bis 7 s).
"""
from __future__ import annotations

import re

TARGETS = ("image", "video", "video_sound", "video_multishot", "video_start", "scene", "scene_silent", "sfx", "music",
           "music_sa3", "3d", "translate", "storyboard", "outline", "social", "social_translate", "minimax", "describe", "style")
# Diese Ziele schreibt ein unverändertes Sprachmodell statt des Upsamplers, wenn eins geladen ist (jobs.text_writer)
PLAIN = ("scene", "scene_silent", "video", "video_sound", "video_multishot", "video_start")
# „music“ gehörte zu einem am 26.10.2026 entfernten Modell; es bleibt für ältere Clients und meint jetzt Stable Audio 3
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
    # Lebhaftes ausdrücklich spielen lassen (23.12., Musikvideo): Kopf 0,33 → 1,52, Mimik 0,18 → 0,61, gleichauf mit LTX-2.5;
    # Kopfdrehen kostete die Ähnlichkeit (0,79 → 0,71, schwächste Stellen 0,41), eine hochgerissene Gitarre zerfiel
    "When the idea is energetic (a song, a stage, a chase, a fight, sport, a storm), write it with that energy from the first "
    "frame on: the person acts with the face and the whole upper body, name eyebrows, eyes, teeth, shoulders and the "
    "pace; a face that matters stays turned to the camera while the head jerks to the beat; an instrument or a tool stays "
    "close to the body while the hand moves fast; a vehicle bounces, wind tears at hair and clothes. A calm idea stays calm. "
)
_MM_CAMERA = (
    "Unless the idea asks for a camera move, the last sentence of this field is about the camera. In a calm scene it holds a "
    "static shot, or it is mounted on a moving vehicle and moves rigidly with it so that the subject stays the same size in "
    "the same place for the whole shot. In an energetic scene leave out that promise, because it freezes the person too, and "
    "let the camera live with the action, for example: The camera shakes strongly with the car from beginning to end. "
    "A camera move the idea asks for is written where it starts, named by its type and tied to the "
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

def _scene_system(sound: bool) -> str:
    """Text einer Studio-Szene (seit 1.9.16): Er macht erst das Startbild und dann den Clip, deshalb diese Reihenfolge.
    still_text.still_prompt nimmt fürs Startbild die Sätze ohne „Then“, „The camera“ und „Sound:“."""
    return (
        "You turn a short idea into the text of one film scene. The same text first makes the start image and then the clip "
        "that continues from it" + (" with picture and sound" if sound else "") + ", so the order matters. Write one paragraph "
        "of 60 to 130 words in plain English in the present tense, in exactly this order:\n"
        "1. The first moment as a still picture, two to four sentences: the shot size, who or what is where in the picture, "
        "what they do with their hands and eyes, the place and the light. It already shows the situation the idea begins with.\n"
        "2. What happens next, one to three sentences, each beginning with the word \"Then\": every event of the idea in its "
        "order, with clear verbs, calm enough for about four seconds. If the idea names no event, one small natural movement "
        "(someone smiles, looks up or turns a page, leaves move in the wind).\n"
        "3. One sentence beginning with \"The camera\": the move the idea asks for, otherwise \"The camera stays still.\"\n"
        + ("4. One sentence beginning with \"Sound:\": what can be heard, ending with \"no speech.\" if nobody speaks.\n" if sound else "")
        + "Everything the idea says must appear and nothing may contradict it. Show only who and what the idea names: when it "
        "names no people, there are none. Things that only appear later stand only in part 2. Do not mention an art style. " + ("Words that are spoken stand in part 2 with who says them, in quotation marks, letter by "
                                    "letter as the idea gives them and in its language. " if sound else "")
        + "Write short, simple sentences. Output only the paragraph, no numbers, no headings, no explanation."
    )


SYSTEM: dict[str, str] = {
    "scene": _scene_system(True),
    "scene_silent": _scene_system(False),
    # Social-Paket (seit 1.9.1): Begleittext für TikTok, Instagram und Facebook in der gewünschten Sprache
    "social": (
        # Seit 1.12.1 mit Beispiel in der Nachricht (studio.social_message) und vom unveränderten Modell geschrieben: Der auf
        # Bildbeschreibungen feinjustierte Upsampler erzählte jede Szene nach, samt Kleidung und Licht
        "You write the text that stands under a short video on TikTok, Instagram and Facebook, the way a friendly person "
        "writes who made the video. You get the language, the title and the story. The story is background for you: never "
        "retell it scene by scene, never describe clothes, colors, furniture, light, camera or art style, never mention how "
        "long the video is or that it is a video, and never give away the end.\n"
        "Output exactly three lines and nothing else:\n"
        "line 1: a hook of at most 10 words, a question or a small surprise from this story that makes people want to see more\n"
        "line 2: one or two short, simple sentences, together at most 25 words\n"
        "line 3: 4 to 6 hashtags that fit the story, words joined, each starting with #\n"
        "Write in the requested language only. Invent no facts and no names; no links, no emojis, no quotation marks, no labels."
    ),
    "social_translate": (
        "You translate a short social media post. Write it the way a native speaker would say it to friends: natural, simple and "
        "correct, not word for word. Keep the meaning, the three lines and their order: hook, one or two short sentences, "
        "hashtags. Translate the hashtags too, words joined, each starting with #. Output only the translated post, nothing else."
    ),
    # Im Video tauschen (seit 1.12.4, video_edit.describe): die Beschreibung des alten Clips, passend zur Änderung
    "changed": (
        "A finished video clip is changed in one point and then made again. You get the change and the description of the old "
        "clip. Write the description of the new clip.\n"
        "The change is true from the first moment to the last. Rewrite every part of the old description that does not fit it: "
        "new clothes or objects take the place of the old ones, and whatever only came from the old thing goes with it (steam of "
        "hot food, crumbs, the rustle of a coat). A new posture or action takes the place of everything the "
        "person did before and fills the whole clip. A new person takes the place of the old one completely, with the own hair and "
        "clothes and he or she as it fits, and does exactly what the old one did; a new place takes the place of the old one "
        "completely. Keep all the rest as it is, word for word where you can: the kind of shot, the camera, the place, the light, "
        "the person's other features, what moves in the background and the sound.\n"
        "Never mention the old state, never say what is gone or no longer happens, invent nothing. One paragraph in English, "
        "present tense, not longer than the old description. Output only the description."
    ),
    # Bewegung übernehmen (seit 1.12.4): die Haltung im ersten Bild in Worten, damit FLUX sie trifft; wer und wo auf dem neuen Bild ist
    "posture": (
        "You look at one frame of a video and describe only the posture of the main person, so that somebody else can take exactly "
        "the same posture. One sentence of 15 to 40 words in English, beginning with \"The person\". Say how the person stands, sits "
        "or lies, which way the body and the head face, what each arm and each hand does (left and right as seen in the picture) and "
        "what the legs do if they are visible. Never mention clothes, hair, age, gender, face, objects in the background, light or "
        "colors. Output only the sentence."
    ),
    "seen": (
        "You look at one picture and write exactly two lines in English and nothing else.\n"
        "Person: who is seen, in at most 35 words: man, woman or child, age, hair, glasses or beard, and every visible piece of "
        "clothing with its color. Nothing about posture, gesture, expression or the direction of the look.\n"
        "Place: where it is, in at most 30 words: the room or the landscape with its main things and the light. Nothing about the "
        "person."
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
        "present tense, in this order: the shot (and the visual style if the idea names one), the setting and lighting, "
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
        "the visual style if the idea names one, otherwise with the first shot. At every cut name the transition in words (\"A hard cut transitions "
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

# Szenen vorschlagen (seit 1.12.1, wizard.outline_message): Der Nutzer liest und ändert die Sätze, deshalb schlicht und in
# seiner Sprache; Ausschnitt, Ort, Licht und Kamera setzt der Assistent selbst davor
SYSTEM["outline"] = (
    "You help someone who has an idea for a short film but no plan. You suggest what is seen in each scene, in plain "
    "words that the person reads and changes. Write in the language of the idea. Tell one small story that belongs to the "
    "idea, with a beginning, a middle and an end; keep every detail the idea gives and add only what the story needs. "
    "One scene is one shot of a few seconds in which one clear thing happens that a camera can see. It becomes a moving "
    "picture: say with a strong verb what the main character or thing does and how it moves the whole time, never only that "
    "it stands, sits, lies, rests, waits or leaves, and let one small thing around it move too (steam, leaves, waves, a "
    "curtain, sparks of light). Every scene is painted "
    "on its own by someone who does not know the others. So decide once how the main character or thing looks (size, color, "
    "material, in three to six words) and repeat exactly these words in every scene, never only he, she or it; people whose "
    "names the request lists are known already, for them the name alone is enough. And say in every scene the time of day and "
    "where it happens: the new place as soon as the story has moved on. Say only what can be seen: no feelings that nobody "
    "can see, no camera words, no art style, no sounds, no lettering, nothing that is missing.\n"
    "Output exactly one line per scene and nothing else. A line has three parts with | between them: the framing (wide, "
    "medium, close, detail or behind), what is seen (one or two short sentences, together at most 40 words, without any "
    "spoken words), and the spoken words as the request says, or -."
)

# Charakterkarten (seit 1.9.16): ein Foto bzw. einen Zeichenstil in Worte fassen. Ein Stilbild als zweite Referenz neben
# dem Foto gab bei FLUX 3 die Person des Stilbilds statt der eigenen (2 von 2, 23.12.2026); als Text überträgt sich nur der
# Stil. „Was fehlt, nicht nennen“: sonst malt das Bildmodell es dazu (styles.LIKENESS)
SYSTEM["describe"] = (
    "You describe the main subject of a photo for an artist who draws it again without seeing the photo. Output two to "
    "four plain English sentences and nothing else, at most 70 words. Begin with what it is, for a person with age and "
    "gender (\"A boy of about six\"). Then only what can be seen and belongs to the subject: for a person hair color, "
    "hair length and hairstyle, eye color, skin tone, face shape, striking features and every piece of clothing with "
    "color and material; for a vehicle or an object its type, shape, colors, materials, parts and wear. Never mention "
    "the background, the light, the pose, the facial expression, the camera, the crop or the picture itself, never say "
    "what is missing or outside, never guess names, origin or character."
)
SYSTEM["style"] = (
    "You describe the art style of a picture so that an artist can redesign a completely different person in exactly the "
    "same style. Output exactly three plain English sentences and nothing else, at most 80 words.\n"
    "Sentence 1 names the kind of work and begins with \"A\" or \"An\": \"A modern 3D animated family film.\", \"A "
    "hand-painted 2D animated film.\", \"An illustrated watercolor picture book.\", \"A grainy black-and-white "
    "photograph.\"\n"
    "Sentence 2 is the technique: how it is made (computer-generated render, ink, gouache, clay …), outlines, shapes, "
    "surface texture, shading, color palette, light.\n"
    "Sentence 3 is how faces are designed in this style compared with a real face: how much larger and how the eyes are "
    "drawn, the nose, the mouth, the skin, the strands of the hair.\n"
    "Name only what every character of this work would share. Never mention who is shown, age, gender, hair color, "
    "hairstyle, glasses, clothes, objects or the place. No names of artists, studios, films or brands."
)

# So viele Bilder liest der Upsampler beim Ausbau mit (Startbild, bei MiniMax auch das Endbild)
IMAGES = {"video_start": 1, "minimax_start": 1, "minimax_path": 2, "describe": 1, "style": 1}


def seen(text: str) -> tuple[str, str]:
    """(Person, Ort) aus den zwei Zeilen von „seen“; leer, was fehlt. Die Wörter „Person:“ und „Place:“ lassen beide Sprachmodelle meist
    weg, dann zählt die Reihenfolge."""
    lines = [" ".join(x.split()).strip("*-• ") for x in text.splitlines() if x.strip()]
    named = {m[1].lower(): m[2] for x in lines if (m := re.match(r"(?i)(person|place)\W*:\W*(.+)", x))}
    who, where = (named.get("person", ""), named.get("place", "")) if named else (lines + ["", ""])[:2]
    return tuple(x.rstrip(". ") if len(x.split()) > 1 else "" for x in (who, where))


def variant(target: str, images: int) -> str:
    """MiniMax bekommt je nach Bildern andere Anweisungen: eines ist das Startbild, zwei sind Start- und Endbild."""
    if target == "minimax" and images:
        return "minimax_start" if images == 1 else "minimax_path"
    return target


# Sanktion wiederholter Wörter: Für ein Drehbuch schädlich, es wiederholt Form („| NEW |“) und die Merkmale der Figuren
# in jeder Zeile (sonst wechselten Haare und Kleidung von Clip zu Clip)
PRESENCE = {"storyboard": 0.0, "outline": 0.0, "changed": 0.0, "posture": 0.0, "seen": 0.0, "social": 0.0, "social_translate": 0.0, "scene": 0.0, "scene_silent": 0.0}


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


# Namen von Figuren, die schon sagen, wer es ist, und Hauptwörter aus deutschen Beschreibungen
_ROLES = {"mama": "mother", "mutti": "mother", "mutter": "mother", "mom": "mother", "mommy": "mother", "mum": "mother", "maman": "mother",
          "papa": "father", "vati": "father", "vater": "father", "dad": "father", "daddy": "father", "baba": "father",
          "oma": "grandmother", "großmutter": "grandmother", "grandma": "grandmother", "opa": "grandfather",
          "großvater": "grandfather", "grandpa": "grandfather",
          # seit 1.10.1: Karte „Papa“, Idee „Dad comes to the sofa“
          "paps": "father", "pops": "father", "mami": "mother", "mams": "mother", "omi": "grandmother", "granny": "grandmother",
          "babaanne": "grandmother", "anneanne": "grandmother", "opi": "grandfather", "granddad": "grandfather",
          "grandad": "grandfather", "dede": "grandfather"}
_NOUNS = {"junge": "boy", "mädchen": "girl", "frau": "woman", "mann": "man", "kind": "child", "kinder": "children", "hund": "dog",
          "katze": "cat", "pferd": "horse", "auto": "car", "wagen": "car", "schiff": "ship", "boot": "boat", "flugzeug": "plane", **_ROLES}


_WHOSE = r"(?:my|your|his|her|their|our|the|(?:mein|dein|sein|ihr|unser)(?:e[nmrs]?)?|der|die|den|dem|des)"


def _noun(name: str, look: str) -> str:
    """Wie eine Figur im Text heißt: „a young white boy around seven years old“ → „boy“; Mama → „mother“."""
    if name.lower() in _ROLES:
        return _ROLES[name.lower()]
    head = re.split(r"[,.;:(]|\b(?:with|in|on|at|of|from|who|that|which|wearing|around|about|aged|mit|im|in|auf|aus|von|der|die|das|etwa|"
                    r"ca|um)\b", look.strip(), maxsplit=1)[0].split()
    word = head[-1].lower() if head else ""
    return _NOUNS.get(word, word) if len(head) > 1 and word.isalpha() else ""


def cast_names(idea: str, people: str) -> tuple[str, list[str]]:
    """Namen der Karten in der Idee durch „the boy“, „the mother“ ersetzen. Bild- und Videomodell kennen „Lena“ nicht,
    und mit den Namen verwechselte das Sprachmodell die Figuren (aus „Lena spielt mit dem Hund“ wurden Junge und Frau).
    people: „Ben = a boy around seven; Lena = a girl“. Zwei gleiche heißen „the first boy“, „the second boy“, in der
    Reihenfolge ihrer Karten. Gibt den Text und die Bezeichnungen zurück."""
    pairs = [(n.strip(), look.strip()) for n, _, look in (x.partition("=") for x in people.split(";")) if n.strip()]
    nouns = [_noun(n, look) for n, look in pairs]
    names = []
    for i, ((name, _), noun) in enumerate(zip(pairs, nouns)):
        if not noun:
            continue
        same = nouns.count(noun)
        which = ("first ", "second ", "third ", "fourth ", "fifth ")[min(nouns[:i].count(noun), 4)] if same > 1 else ""
        label = f"the {which}{noun}"
        names.append(label)
        idea = re.sub(rf"(?<!\w){re.escape(name)}(['’]?s)?(?!\w)", lambda m, x=label: x + ("'s" if m.group(1) else ""), idea, flags=re.I)
        # Dieselbe Rolle mit einem anderen Wort (seit 1.10.1): Karte „Papa“, Idee „Dad comes to the sofa“. Ohne das hielt das
        # Sprachmodell Papa für jemanden, der nicht im Bild ist, und ließ Mama die Decke holen
        words = [w for w, role in _ROLES.items() if role == noun] if same == 1 else []
        if words:
            words.append(noun)
            idea = re.sub(rf"(?<!\w)(?:{_WHOSE}\s+)?(?:{'|'.join(map(re.escape, words))})(['’]s)?(?!\w)",
                          lambda m, x=label: x + ("'s" if m.group(1) else ""), idea, flags=re.I)
    return idea, names


def _listed(names: list[str]) -> str:
    return " and ".join([", ".join(names[:-1]), names[-1]]) if len(names) > 1 else names[0]


# Kennungen, unter denen MiniMax H3 (Referenz, H3-Image) und Qwen-Image 2.1 ihre Referenzen im Prompt finden. Ohne Ansage
# ließ das Sprachmodell sie in 6 von 6 Proben weg (23.12.2026): Im Clip wäre irgendeine Frau statt der vom Bild gewesen.
_REF = re.compile(r"<\s*(picture|video|image)\s*(\d+)\s*>", re.I)
_REF_LOOSE = re.compile(r"(?:<\s*)?\b(picture|video|image)\s*(\d+)\b(?:\s*>)?", re.I)
_ARTICLE = r"(?:the|an?|one|his|her|their|der|die|das|den|dem|des|eine?[mnrs]?)"
# „the old fisherman from“, „der Hund“ am Ende dessen, was vor der Kennung steht
_REF_NOUN = re.compile(rf"(?i)\b{_ARTICLE}\s+(?:[\w-]+\s+){{0,3}}?([\w-]+)(?:\s+(?:from|in|of|on|aus|von|vom|im|auf|as|like|wie))?\s*$")


def refs(text: str) -> list[str]:
    """„<Picture 1>“, „<Video 1>“, „<image2>“ in der Reihenfolge des Textes, jede einmal."""
    return list(dict.fromkeys(m.group() for m in _REF.finditer(text)))


_ORDINALS = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth", "eleventh",
             "twelfth", "thirteenth", "fourteenth", "fifteenth", "sixteenth")
_ORD = "|".join(_ORDINALS)
_ORD_MANY = re.compile(rf"\bthe\s+((?:{_ORD})(?:\s*,\s*(?:{_ORD}))*,?\s+and\s+(?:{_ORD}))\s+(?:(?:reference|input)\s+)?"
                       r"(?:images|pictures|photos)\b", re.I)
_ORD_ONE = re.compile(rf"\bthe\s+({_ORD})\s+(?:(?:reference|input)\s+)?(?:image|picture|photo)\b", re.I)
_ORD_NUM = re.compile(r"(?<!<)\b(?:the\s+)?(?:(?:reference|input)\s+)?(?:image|picture)\s+(\d{1,2})\b(?!\s*>)", re.I)


def name_refs(text: str, label: str | None, count: int) -> str:
    """Die count Referenzbilder so nennen, wie das Modell sie kennt (seit 1.9.16): label „picture“ → <Picture 1> (MiniMax),
    „image“ → <image1> (Qwen-Image 2.1), sonst „the first image“ (FLUX 3). So trifft ein Prompt auch nach einem Wechsel des
    Modells und nach „Prompt ausbauen“ die richtigen Bilder."""
    name = {"picture": "<Picture {}>", "image": "<image{}>"}.get(label or "")
    if name is None:
        return _REF.sub(lambda m: f"the {_ORDINALS[int(m[2]) - 1]} image" if m[1].lower() != "video"
                        and 1 <= int(m[2]) <= min(count, len(_ORDINALS)) else m.group(), text)
    one = lambda n, m: name.format(n) if 1 <= n <= count else m.group()  # noqa: E731
    text = _REF.sub(lambda m: m.group() if m[1].lower() == "video" else one(int(m[2]), m), text)
    text = _ORD_MANY.sub(lambda m: re.sub(rf"(?i)\b(?:{_ORD})\b", lambda x: one(_ORDINALS.index(x.group().lower()) + 1, x), m[1]), text)
    text = _ORD_ONE.sub(lambda m: one(_ORDINALS.index(m[1].lower()) + 1, m), text)
    return _ORD_NUM.sub(lambda m: one(int(m[1]), m), text)


def _bound(idea: str) -> str:
    """„im Boot <Picture 3>“ → „im Boot from <Picture 3>“: Ohne das Wort machte das Sprachmodell daraus einen dritten Mann.
    Steht gar kein Wort davor („<Picture 1> und <Picture 2> tanzen“), riet es Frau und Mann: „the subject from <Picture 1>“."""
    def put(m: re.Match[str]) -> str:
        before = re.split(r"[.,;:!?]", idea[:m.start()])[-1].rstrip()
        last = re.search(r"[\w-]+$", before)
        word = last.group().lower() if last else ""
        if word in ("from", "in", "of", "on", "as", "like", "aus", "von", "vom", "im", "auf", "als", "wie"):
            return m.group()
        if word in ("", "and", "or", "und", "oder", "with", "mit", "to", "zu", "zum", "zur"):
            return m.group() if m[1].lower() == "video" else f"the subject from {m.group()}"
        noun = re.search(rf"(?i)\b(?:{_ARTICLE}|im|am|vom|zum|zur|ins|beim)\s+(?:[\w-]+\s+){{0,2}}[\w-]+$", before)
        return f"from {m.group()}" if noun else m.group()  # „Put <Picture 2> on the hood“: davor steht ein Verb
    return _REF.sub(put, idea)


def _refs_rule(idea: str) -> str:
    labels = refs(idea)
    if not labels:
        return ""
    return (f"\nThe idea points to reference files: {_listed(labels)}. The model finds each file only by its label. Write every "
            "label into the paragraph, letter by letter with its angle brackets, right after the person or thing it shows, for "
            f"example: the woman from {labels[0]}. If the idea does not say what a file shows, write: the subject from "
            f"{labels[0]}. Do not describe how these people and things look, the files show it.")


def keep_refs(text: str, idea: str) -> str:
    """Jede Kennung der Idee steht auch im fertigen Text, in ihrer Schreibweise, und keine erfundene. Eine vergessene kommt
    hinter das Wort, bei dem sie in der Idee stand, sonst in einen kurzen Satz davor."""
    want = refs(idea)
    if not want:
        return text
    by = {tuple(x.lower() for x in _REF.match(label).groups()): label for label in want}
    text = _REF_LOOSE.sub(lambda m: by.get((m[1].lower(), m[2]), "\0" if m.group().startswith("<") else m.group()), text)
    text = re.sub(r"\s+(?:(?:from|in|of|on|as)\s+)?\0", "", text).replace("\0", "")
    front = []
    for label in (x for x in want if x not in text):
        before = _REF.split(re.split(r"[.!?;:\"“”„]", idea.split(label, 1)[0])[-1])[-1]
        found = _REF_NOUN.search(before.strip(" ,"))
        noun = found.group(1).lower() if found else ""
        noun = _NOUNS.get(noun, noun)
        spot = re.search(rf"(?i)\b{_ARTICLE}\s+(?:[\w-]+\s+){{0,3}}?{re.escape(noun)}\b(?!\s+from\s+<)", text) if noun else None
        if spot:
            text = f"{text[:spot.end()]} from {label}{text[spot.end():]}"
        else:
            front.append(f"{label} shows the {noun}." if noun else f"{label} is in the scene.")
    return " ".join([*front, text])


def _scene_user(target: str, idea: str, people: str, plain: bool) -> str:
    """Nachricht für den Szenentext. Ein Beispiel hält die Form besser als jede Regel; der FLUX-Upsampler schrieb die
    Angler daraus in fremde Szenen, er bekommt keins. people: Karten der Szene („Ben = a boy around seven“), ihr
    Aussehen kommt aus ihren Bildern und stünde sonst zweimal und widersprüchlich im Auftrag."""
    sound = target == "scene"
    idea, names = cast_names(idea, people)
    old, girl = ("the grandfather", "the girl") if names else ("a grandfather with a white beard and a straw hat",
                                                               "a girl with a blonde braid and a red raincoat")
    who = "the grandfather und the girl" if names else "Opa und Mia"
    example = (
        f"Example idea: {who} angeln am See, dann beißt ein riesiger Fisch an\n"
        f"Example answer: Medium shot of {old} on the right and {girl} on the left, sitting side by side at the end of a wooden "
        "pier. Both hold a fishing rod and look at the water in front of them. Behind them lies a calm lake with reeds and low "
        "morning mist in soft golden light. Then the girl's rod bends sharply, she leans back and the grandfather grabs the rod "
        "with her. Then a huge fish jumps out of the water. The camera stays still."
        + (" Sound: water lapping, a reel whirring and a big splash, no speech." if sound else "") + "\n\n"
        # ohne dieses zweite Beispiel stand auch vor „ein Drache“ und „Bergsee“ immer jemand im Bild
        + "Example idea: Leuchtturm im Sturm\n"
        "Example answer: Wide shot of a white lighthouse on a rocky cliff on the right, dark waves break at its foot. Heavy "
        "clouds cover the evening sky and the lamp at the top glows yellow. Then a high wave crashes against the rocks and "
        "white spray flies up. The camera stays still." + (" Sound: roaring waves and wind, no speech." if sound else "") + "\n\n"
        ) if plain else ""
    look = "a short look (age, hair and clothing in a few words)"
    rule = (f"In the picture: {_listed(names)}. They are already designed: call them exactly that and never describe their face, "
            f"hair, clothing, age or colour. Anyone else the idea names gets {look}."
            if names else f"If the idea names a person, that person gets {look}. If it names no person, show no person.")
    return f"{example}Idea: {idea}\n{rule}"


def user_text(target: str, prompt: str, style: str = "", people: str = "", plain: bool = False) -> str:
    if target in ("storyboard", "outline", "social", "social_translate", "changed", "posture", "seen"):
        return prompt.strip()  # scenario.compose, wizard.outline_message, studio.social_message bzw. video_edit baut die ganze Nachricht
    if target == "translate":
        return f"Text:\n{prompt.strip()}\nOutput only the English translation."
    if target == "describe":
        return f"Describe {prompt.strip()} in the image in 2 to 4 sentences, at most 70 words, only what belongs to it."
    if target == "style":
        return ("Describe the art style of the image in the three sentences: kind of work, technique, how faces are designed. "
                "Not what it shows.")
    extra = ""
    if target.startswith("minimax"):
        from .minimax_prompt import mark_spoken, spoken_hint
        extra = spoken_hint(prompt)
        prompt = mark_spoken(prompt)
    style = "" if target in ("scene", "scene_silent") else " ".join(style.split())  # sonst stand er halb im Szenentext
    if style and target not in ("sfx", "music_sa3", "translate", "storyboard", "social"):
        # Der Stil des Films steht schon vor dem Prompt; ohne den Hinweis schrieb das Modell „A cinematic photograph of …“
        extra += (f"\nThe finished work has this art style: {style} Write nothing that contradicts it (no photograph, no "
                  "camera or lens if it is drawn) and do not describe the art style yourself, it is already set.")
    if target in PLAIN or target == "image":
        extra += _refs_rule(prompt)
        prompt = _bound(prompt)
    if target in ("scene", "scene_silent"):
        return (f"{_scene_user(target, prompt.strip(), ' '.join(people.split()), plain)}\nWrite the paragraph, 60 to 130 words."
                f"{_refs_rule(prompt)}")
    if plain and target in PLAIN:
        extra = (" Write in English, whatever the language of the idea. Invent no visual style, no names and no spoken words that "
                 "the idea does not give.") + extra
    return f"Idea: {prompt.strip()}\n{FORMAT.get(target, 'Output the prompt.')}{extra}"


# Hoechstlaenge in Woertern nach dem Kuerzen. Ton und Musik bleiben ungekuerzt, sie sind kurz.
BUDGET = {"image": 75, "video": 70, "video_sound": 90, "video_multishot": 170, "video_start": 50, "3d": 80}
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"“])")
_SOUND = re.compile(r"\b(sounds?|hear|heard|audible|audio|noise|creak\w*|rattl\w*|thud\w*|echo\w*|"
                    r"music|voices?|says?|whisper\w*|hum\w*|roar\w*|clang\w*)\b", re.I)


# Sätze, die etwas nicht Sichtbares nennen („No written words or signs appear anywhere.“): Die Videomodelle zeigen eher,
# was dasteht, und „subtitles“ brachte sogar verneint welche
_ABSENT = re.compile(r"\b(?:no|without any)\b(?!\s+spoken)[^.]*\b(?:text|words?|letters?|lettering|signs?(?! of)|captions?|subtitles?|watermarks?|logos?)\b|"
                     r"\bsubtitles?\b|^(?:no|there (?:is|are) no)\b[^.]*\b(?:visible|appears?|present|seen|in (?:the )?(?:frame|picture|scene|view))\b", re.I)
_SILENCE = re.compile(r"(?:,?\s*(?:and|but|with)?\s*\bno (?:other )?(?:speech|spoken words?|dialogue|talking|voices?)\b)", re.I)
_LATER = re.compile(r"^(?:Then|After that|Afterwards|A moment later|Next|Finally)\b,?\s*", re.I)
_QUOTE = re.compile(r"[\"“”„«»]")
# Nennt die Idee eine Kamerabewegung oder eine Fahrt? Sonst steht die Kamera: Ein erfundener Schwenk zeigt etwas, das im
# Startbild fehlt, und das Videomodell erfindet es dazu
_CAMERA_IDEA = re.compile(r"\b(?:camera|kamera\w*|caméra|zoom\w*|pan(?:s|ning)?|tilts?|dolly|orbit\w*|crane|drone|drohne\w*|tracking|"
                          r"push(?:es)? in|pull(?:s)? (?:back|out)|flies|fly|flying|flight|flieg\w*|flug\w*|drives?|driving|fährt|"
                          r"fahren|fahrt|rides?|riding|reitet|rennt|runs|running|schwenk\w*|umkreis\w*|kreist|travelling|uç\w*|sür\w*)\b|"
                          r"镜头|摄像机|相机|航拍|飞|驾", re.I)
_AFTER = re.compile(r"(?:(?<=[.!?])|(?<=[.!?][\"”]))\s+(?=[A-Z\"“])")  # auch nach „…!“ endet ein Satz
_LABEL = re.compile(r"^(?:assistant|answer|example answer|paragraph|prompt|output|scene)\s*:\s*", re.I)


def _present(sentence: str) -> str:
    """Einen Satz ohne das, was es nicht gibt: „No people are visible.“ fällt weg, aus „Only rain is heard, no text or
    words.“ bleibt „Only rain is heard.“"""
    if not _ABSENT.search(sentence) or _QUOTE.search(sentence):
        return sentence
    if re.match(r"(?:no|without|there (?:is|are) no)\b", sentence, re.I):
        return ""
    rest = re.sub(r",?\s*(?:(?:and|but|with)\s+)?\b(?:no|without any)\b(?!\s+spoken)[^.,;]*", "", sentence).rstrip(" .,;")
    return "" if len(rest.split()) < 2 or _ABSENT.search(rest) else f"{rest}."


def _unsaid(sentence: str) -> str:
    """Einen Satz mit erfundener Rede (sie steht als \0) ohne sie: „Then it bellows \0 and spits fire.“ -> „Then it spits
    fire.“, „The music swells as the chef says, \0 and the scene ends.“ -> „The music swells and the scene ends.“; bleibt
    nichts Eigenes übrig, fällt der Satz weg."""
    left, right = sentence.split("\0", 1)
    left = re.sub(r"[,;]\s*(?:saying|calling(?: out)?|adding|asking|shouting|whispering)\b[^,;]*,?\s*$", " ", left)
    right = re.sub(r"\0", "", right).strip()
    more = re.match(r"[,.!]?\s*(?:and|then|while|as|before)\s+(?=\w)", right)
    clause = re.sub(r"(?:^|[,;]?\s*\b(?:as|while|and|then|before)\b)(?:(?!\b(?:as|while|and|then|before)\b)[^,;])*,?\s*$", "", left.rstrip(" ,:"), flags=re.I)
    if not more:
        if not left.strip():  # „"Hello," she says and the door opens.“
            rest = re.sub(r"^[,.!]?\s*(?:the\s+)?\w+\s+\w+(?:s|ed)\b[\s,.]*(?:and\s+|as\s+|while\s+)?", "", right)
            return rest[:1].upper() + rest[1:] if len(rest.split()) > 2 else ""
        return f"{clause.rstrip(' ,')}." if len(clause.split()) > 2 else ""
    rest = right[more.end():]
    if re.match(r"(?:the|a|an|he|she|they|it|his|her|their|its|both|two|\w+'s)\b", rest, re.I):  # neuer Teilsatz mit eigenem Subjekt
        return f"{clause.rstrip(' ,')} {right.lstrip(' ,')}" if len(clause.split()) > 2 else rest[:1].upper() + rest[1:]
    subject = re.sub(r"\s+\w+(?:s|ed|ing)\b(?:(?!\s\w+(?:s|ed|ing)\b)[^,;])*$", "", left.rstrip(" ,:"))
    return f"{subject} {rest}"


def spoken(text: str, idea: str) -> str:
    """Rede an die Idee binden wie bei MiniMax (minimax_prompt.bind_idea): was der Nutzer in Anführungszeichen schrieb, steht
    wörtlich und in seiner Sprache da (ein Modell übersetzte „Kinder, es schneit!“, eins vergaß den Satz), erfundene Rede
    fällt weg. Schrift im Bild („a sign reading "Open"“) bleibt."""
    from . import minimax_prompt as mp

    def mark(m: re.Match) -> str:
        words = next(g for g in m.groups() if g is not None).strip()
        return m.group() if mp.lettering(text[max(0, m.start() - 70):m.end()]) else f"<d>[x] {words}</d>"
    if not any(not mp.lettering(x) for x in _AFTER.split(idea) if mp._QUOTE.search(x)):
        bare = mp._QUOTE.sub(lambda m: m.group() if mark(m) == m.group() else "\0", text)
        return " ".join(x for x in (_unsaid(x) if "\0" in x else x for x in re.split(r"(?<=[.!?\0])\s+(?=[A-Z\0])", bare)) if x)
    bound = mp.bind_idea(idea, mp._QUOTE.sub(mark, text))
    bound = re.sub(r"<d>\[[^\]]*\]\s*(.*?)\s*</d>", r'"\1"', bound)
    return " ".join(re.sub(r"\s*\(S\d\)", "", bound).split()).replace("The person in the picture says", "The person says")


def _no_words(sound: str) -> str:
    """„Sound: wind, and her voice saying“ -> „Sound: wind“: Die Rede steht schon im Satz mit der Figur."""
    parts = [x.strip(" .!") for x in re.split(r",\s*(?:and\s+)?|\s+and\s+(?=[^,]*\bsay)", sound)]
    return ", ".join(x for x in parts if x and not re.search(r"\b(?:say(?:s|ing)|calls?(?: out)?|calling(?: out)?|"
                                                             r"shout(?:s|ing)|speak(?:s|ing)|ask(?:s|ing))$", x, re.I))


def scene_text(text: str, idea: str = "", sound: bool = True, people: str = "") -> str:
    """Szenentext in Form bringen: ein Absatz ohne Nummern; was auf das erste „Then“ folgt, beginnt auch mit „Then“
    (sonst stünde es schon im Startbild); genau ein Satz zur Kamera, bei Ton am Ende „Sound: …“ mit „no speech“, wenn
    niemand spricht."""
    from .minimax_prompt import _QUOTE as WORDS, lettering
    lines = [re.sub(r"^\s*(?:[-*•]|\(?\d{1,2}[.)])\s+", "", x) for x in text.replace("\r", "").split("\n")]
    named, labels = cast_names(idea, people)
    flat = _LABEL.sub("", " ".join(" ".join(lines).split())).strip(" *")
    # Der Ton-Satz bleibt davor weg: Stand die Rede nur dort („her voice saying "…"“), sagte sie im Bild niemand
    cut = re.search(r"(?:^|(?<=[.!?\"”] ))Sounds?\s*:", flat)
    flat, tail = (flat[:cut.start()].strip(), WORDS.sub("", flat[cut.start():])) if cut else (flat, "")
    flat = spoken(flat, named)
    said = [m.group() for x in _AFTER.split(named) for m in WORDS.finditer(x) if not lettering(x)]
    if said and labels:  # eine vergessene Rede sagt die Karte, die in der Idee zuletzt davor steht
        before = named.split(said[0], 1)[0].lower()
        who = max((x for x in labels if x in before), key=before.rfind, default="")
        flat = flat.replace("The person says", f"{who[:1].upper()}{who[1:]} says") if who else flat
    flat = f"{flat} {tail}".strip()
    first, later, camera, heard = [], [], [], []
    for x in (x.strip() for x in _AFTER.split(flat)):
        x = x if x.lower().startswith("sound") else _present(x)
        if not x:
            continue
        if re.match(r"(?:Sounds?|Audio)\s*:|The (?:only )?sounds?\b", x, re.I):
            heard.append(x)
        elif re.match(r"The camera\b", x, re.I):
            camera.append(x)
        elif later or _LATER.match(x):
            rest = _LATER.sub("", x)
            if re.match(r"the camera\b", rest, re.I):  # „Then the camera glides forward“: Das ist der Kamerasatz
                camera.append(rest[:1].upper() + rest[1:])
                continue
            word = re.match(r"\w*", rest).group()
            # Namen behalten ihren großen Buchstaben: Sie stehen auch mitten in einem Satz groß
            named = word == "I" or word and re.search(rf"[\w,;:] {re.escape(word)}\b", f"{flat} {idea}")
            later.append("Then " + (rest if named else rest[:1].lower() + rest[1:]))
        else:
            first.append(x)
    heard = [_no_words(x) for x in heard]
    speech = bool(said) or any(_QUOTE.search(x) and not lettering(x) for x in first + later)
    out = first + later + [camera[0] if camera and _CAMERA_IDEA.search(idea) else "The camera stays still."]
    if sound:
        s = " ".join(heard).strip()
        s = _SILENCE.sub("", s).rstrip(" .,;") if s else ""
        if s and not re.match(r"Sounds?\s*:", s, re.I):
            s = "Sound: " + re.sub(r"^The (?:only )?sounds?(?: of| is| are)?\s*", "", s, flags=re.I)
        out.append(f"{s}{'' if speech else ', no speech'}." if s else "Sound: quiet ambience." if speech else "Sound: quiet ambience, no speech.")
    return " ".join(out)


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


_TAG = re.compile(r"#[^\s#.,;:!?…、。，！？]+")
_SOCIAL_MOST = 320  # Zeichen ohne Hashtags: mehr liest unter einem kurzen Video niemand


def social(text: str) -> str:
    """Begleittext aufräumen: Überschrift, vorangestellte Etiketten („Hook:“, auch übersetzt), Anführungszeichen und
    Markdown weg, Leerzeilen zusammen, höchstens 2200 Zeichen (Grenze von TikTok und Instagram). Seit 1.12.1 stehen die
    Hashtags immer in einer eigenen letzten Zeile (höchstens sechs), und ein zu langer Text endet nach ganzen Sätzen."""
    lines = []
    for line in text.replace("\r", "").split("\n"):
        x = line.strip().strip("*").strip()
        if not x or x.lower().rstrip(":") in ("post", "post text", "caption", "text", "hashtags"):
            continue
        x = _SOCIAL_LABEL.sub("", x, count=1).lstrip("* ").strip() or x
        if len(x) > 1 and x[0] == x[-1] and x[0] in "\"'“”":
            x = x[1:-1].strip()
        lines.append(x)
    body: list[str] = []
    tags: list[str] = []
    for x in lines:
        found = _TAG.findall(x)
        if len(found) > 1 or x.startswith("#"):
            tags += found
            x = re.sub(r"\b(?:use|with|and|hashtags?|tags?)\W*$", "", x[:x.index("#")], flags=re.I).strip(" :-–")
        if x:
            body.append(x)
    if sum(len(x) for x in body) > _SOCIAL_MOST:
        kept, length = [], 0
        for i, s in enumerate(s for x in body for s in re.split(r"(?<=[.!?…。！？])\s*(?=\S)", x)):
            if i > 1 and length + len(s) > _SOCIAL_MOST:
                break
            kept.append(s)
            length += len(s)
        body = [kept[0], " ".join(kept[1:])] if len(kept) > 1 else kept
    line = " ".join(list(dict.fromkeys(tags))[:6])
    return "\n".join([*body, line] if line else body)[:2200].strip()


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


# Trotz Verbot beschreibt das Modell gern auch Haltung und Bildaufbau („faces the camera directly in a centered portrait“,
# „the red brick wall fills the space behind her“); auf der Charakterkarte legte das jede Ansicht fest
_POSE = re.compile(r",?\s+(?:and\s+)?(?:(?:he|she|they|it)\s+)?(?:(?:faces|facing|looks|looking|gazes|gazing|stares|staring)\b[^,.;]*\b"
                   r"(?:camera|viewer|lens)\b[^,.;]*|(?:stands?|standing|sits?|sitting|kneels?|kneeling|leans?|leaning|crouch\w*|lies|lying)\s+"
                   r"(?:on|in|at|against|beside|by|near|next to|in front of)\s+(?:an?|the)\s+(?:[\w-]+\s+){0,3}?(?:floor|ground|grass|lawn|chair|"
                   r"bench|stool|sofa|couch|table|wall|fence|street|road|path|beach|field|garden|room|door\w*|window|steps?|stairs|rock)\b)", re.I)
_ABOUT_PICTURE = re.compile(r"\b(camera|viewer|portrait|composition|crop(?:s|ped)?|frame[ds]?|framing|background|backdrop|"
                            r"photo(?:graph)?|picture|image|posture|pose[ds]?|expression|not visible|unseen|smil\w*|grin\w*|"
                            r"behind (?:her|him|them|it))\b|\b(?:shoulders?|arms?|hands?|head)\s+(?:rests?|hangs?|tilts?|turns?|lies?|(?:is|are)\s+"
                            r"(?:\w+ly\s+)?(?:level|relaxed|crossed|folded|at|by|in|held|down|raised|resting|hidden|clasped|tucked|tilted|turned)|"
                            r"(?:relaxed|crossed|folded|resting|hanging|clasped|raised|tilted|turned|at (?:his|her|their) sides?))\b", re.I)
_LEAD_IN = re.compile(r"^(?:(?:in|within) (?:the|this) (?:photo\w*|picture|image|portrait),?\s+|(?:the|this) (?:photo\w*|picture|image|"
                      r"portrait) (?:shows|depicts|features|captures)\s+)", re.I)
_CLAUSE = re.compile(r"(;\s+|,\s+(?:(?:and|though|although|but|while|whereas|as|with)\s+)?|\s+(?:though|although|but|whereas|while)\s+|"
                     r"\s+and\s+(?=(?:he|she|they|his|her|their|holds?|has|have|wears?|looks?|stands?|sits?|smiles?|faces|is|are|"
                     r"shows?|displays?|keeps?)\b))")
_OWN_SUBJECT = re.compile(r"(?i)^(?:he|she|they|it|wear(?:s|ing)|dressed|the (?:boy|girl|man|woman|child|person)|"
                          r"(?:his|her|their)(?:\s+[\w-]+){1,4}?\s+(?:is|are|has|have|falls?|reach\w*|continues?))\b")
_FACE_MOOD = r"(?:(?:an?|his|her|their)\s+)?(?:[\w-]+,?\s+){0,4}?(?:smile|grin|expression)\b"
_WITH_MOOD = re.compile(rf"\b(with|has|have)\s+{_FACE_MOOD}(?:,\s+and|,|\s+and)\s+", re.I)
_AND_MOOD = re.compile(rf",?\s+(?:and\s+)?with\s+{_FACE_MOOD}|,?\s+and\s+{_FACE_MOOD}", re.I)


def subject_only(text: str) -> str:
    """Streicht, was nicht zur Person oder Sache gehört, je Satzteil: „He wears a T-shirt …; his lower body continues into dark
    trousers and white sneakers, though the portrait crops below the chest“ verlor bis zum 23.12.2026 die ganze Kleidung.
    Beginnt ein Satz mit dem Bild selbst („The background …“), bleiben nur Teile mit eigenem Subjekt („…, he wears …“)."""
    out = []
    for s in _SENTENCE.split(" ".join(_POSE.sub("", text).split())):
        s = _AND_MOOD.sub("", _WITH_MOOD.sub(r"\1 ", _LEAD_IN.sub("", s)))
        parts = _CLAUSE.split(s.rstrip("."))
        kept = "" if _ABOUT_PICTURE.search(parts[0]) else parts[0].strip()
        for sep, part in zip(parts[1::2], parts[2::2]):
            if part and not _ABOUT_PICTURE.search(part) and (kept or _OWN_SUBJECT.search(part)):
                kept += (sep if kept else "") + part
        if kept:
            out.append(kept[:1].upper() + kept[1:] + ".")
    return " ".join(out) or text


_LEGS = re.compile(r"\b(?:trousers|pants|jeans|shorts|skirt|leggings|tights|overalls|dungarees|dress(?!\s+shirt)|gown|robe|jumpsuit|romper|kimono|"
                   r"slacks|chinos|armou?r|spacesuit|costume)\b", re.I)
_FEET = re.compile(r"\b(?:shoes?|sneakers?|trainers|boots?|sandals?|slippers|loafers|heels|pumps|flip-flops|barefoot)\b", re.I)
_TOP = re.compile(r"\b((?:[\w'’-]+\s+){0,6})(t-shirt|shirt|sweater|hoodie|jacket|blouse|pullover|cardigan|polo|top|coat|sweatshirt|vest|"
                  r"blazer|suit|tuxedo|uniform|jumper|tunic)\b", re.I)


def whole_outfit(text: str) -> str:
    """Ergänzt Hose und Schuhe, wenn die Beschreibung einer Person nur das Oberteil nennt: Das Foto endet meist darüber, und
    jede Ansicht der Charakterkarte erfand sonst eigene (23.12.2026: Schuhe vorn schwarz, sonst braun). Das Sprachmodell
    schreibt nur, was es sieht („his trousers and shoes are outside the image“), trotz dreier Fassungen der Anweisung; der
    Nutzer sieht den Satz im Feld und kann ihn ändern. Gruppen bleiben, wie sie sind."""
    tops = [(m.group(1).lower(), m.group(2).lower()) for m in _TOP.finditer(text)]
    if not tops or re.match(r"(?i)(?:an? (?:group|pair|couple|family|trio)|two|three|four|five|six|several|some|the (?:two|three))\b", text):
        return text
    legs, feet = bool(_LEGS.search(text)), bool(_FEET.search(text))
    formal = any(kind in ("suit", "tuxedo", "blazer", "uniform") for _, kind in tops)
    shoes = "black leather shoes" if formal else "white sneakers"
    if legs and feet:
        return text
    if legs:
        return f"{text} The shoes are {'plain white shoes' if re.search(r'(?i)dress|gown|skirt', text) else shoes}."
    if formal:
        trousers = "matching trousers"
    else:
        trousers = "straight beige cotton trousers" if any(re.search(r"\b(?:blue|navy|denim)\b", color) for color, _ in tops) else "straight dark blue jeans"
    return f"{text} Worn with {trousers}{'' if feet else ' and ' + shoes}."


# Stilworte: Augenfarbe, Sommersprossen, Lächeln und Hintergrund gehören der Vorlage. Das Modell nennt sie trotz Verbot,
# und die neue Figur bekam blaue statt grüner Augen (23.12.2026, drei von drei Vorlagen)
_COLOR = r"(?:light|dark|bright|pale|deep|soft|warm|cool|gr[ae]y|blue|green|brown|hazel|amber|golden|black|teal|violet)"
_EYE_COLOR = re.compile(rf"\b{_COLOR}(?:[-\s]+{_COLOR})*[-\s]+(?=(?:[\w-]+\s+)?(?:eyes?|irises)\b)", re.I)
_BACKDROP = re.compile(r"\s*\b(?:against|in front of|set on|on)\s+(?:an?|the)\s+[^,.;]*?\bback(?:ground|drop)\b", re.I)
_PERSONAL = re.compile(r"freckle|glasses|spectacles|beard|mustache|moustache|smil|grin|expression|\bgaze|background|backdrop|"
                       r"\b(?:boy|girl|man|woman|child|kid|lady|person)\b|\b(?:shirt|sweater|jacket|dress|hat)\b", re.I)


def style_only(text: str) -> str:
    out = []
    for s in _SENTENCE.split(" ".join(text.split())):
        s = _BACKDROP.sub("", _EYE_COLOR.sub("", s))
        parts = [x for i, x in enumerate(re.split(r",\s+", s.rstrip("."))) if i == 0 or not _PERSONAL.search(x)]
        s = ", ".join(parts)
        if s and not (len(parts) == 1 and _PERSONAL.search(s)):
            out.append(s + ".")
    text = " ".join(out) or text
    # „character portrait“ legte den Ausschnitt fest
    return re.sub(r"\b(?:character )?portrait\b(?! format)", "character design", re.sub(r"\bThe portrait\b", "The style", text))


def clean(target: str, text: str, idea: str = "", plain: bool = False, people: str = "") -> str:
    """Die Antwort des Sprachmodells in Form bringen (_cleaned); die Kennungen der Referenzen gehen dabei nie verloren."""
    out = _cleaned(target, text, idea, plain, people)
    return keep_refs(out, idea) if target in PLAIN or target == "image" else out


def _cleaned(target: str, text: str, idea: str = "", plain: bool = False, people: str = "") -> str:
    """Anfuehrungszeichen und eine vorangestellte Ueberschrift entfernen, die das Modell
    trotz Anweisung gelegentlich schreibt. plain: Den Text schrieb ein unveraendertes Sprachmodell (jobs.text_writer), es
    haelt die Laenge selbst ein und wird nicht gekuerzt."""
    if target in ("scene", "scene_silent"):
        return scene_text(text, idea, target == "scene", people)
    if target in ("storyboard", "outline"):
        return text.strip()  # scenario.parse bzw. wizard.outline_scenes liest die Zeilen selbst
    if target.startswith("minimax"):
        return minimax_fields(text)
    if target in ("social", "social_translate"):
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
    if target == "seen":
        return text.strip()
    if target in ("changed", "posture"):
        return re.sub(r"(?i)^(?:the |new )*(?:description|clip)(?: of the new clip)?\s*:\s*", "", _LABEL.sub("", " ".join(out.split())))
    if target == "describe":
        return whole_outfit(subject_only(out))
    if target == "style":
        return style_only(out)
    if target == "music_sa3":
        return music_sa3(out)
    if target == "sfx":
        # Schreibt das Modell doch Prosa, haengt es die Tag-Zeile oft in Anfuehrungszeichen an.
        tags = [m for m in re.findall(r'["“]([^"”]{20,})["”]', out) if m.count(",") >= 3]
        if tags:
            out = tags[-1]
        out = " ".join(out.split())
    if plain and target in PLAIN:
        out = spoken(_LABEL.sub("", " ".join(out.split())), idea)
        return " ".join(x for x in map(_present, _AFTER.split(out)) if x) or out
    return shorten(target, out)
