// Assistent im Studio (seit 0.5.28; Nutzer 14.11.2026: „im studio will ich eine art Wizzard … es soll mich durch den
// ganzen prozess durchführen … ich soll bestimmen protagonist, thema, szenen und so weiter, es soll auch ein bisschen
// wie ein tutorial wirken aber nicht zu umständlich“). Sieben kurze Schritte: Weg, Idee, Figur, Szenen, Ton, Modelle
// und Zeit, Los. Jeder Schritt erklärt in einem Satz, wozu er gut ist. Der Assistent legt ein normales Studio-Projekt an
// (Figur, Szenen mit fertigen Prompts, Sätze, Musik), erzeugt zuerst die Startbilder zum Auswählen und dann die Videos;
// danach geht es im Studio weiter wie gewohnt. Prompts entstehen aus festen englischen Bausteinen (Stil, Bildausschnitt,
// Licht, Kamera, Ton) und dem Text des Nutzers; Modelle und Zeiten kommen vom Server (wizard.py, Hardware-Katalog).
// Eine Figur ist nur bei „Figur spricht“ und „Gesicht aus einem Foto“ Pflicht (Nutzer 14.11.: „assistent soll in
// betracht ziehen, dass es keine figur gibt“). Die Modelle sind wählbar, das beste ist vorgewählt, fehlende lädt er nach
// Rückfrage (Nutzer 14.11.: „der assistent soll auch model auswählen lassen, aber der beste ist vorgewählt, und wenn
// kein noch da anfragen zum herunterladen“).

import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { api, SPEECH_LANGUAGES, type Asset, type ModelInfo, type SongSeparation, type SpeechLanguage, type StudioCardRow, type StudioProject, type WizardModel, type WizardPlan, type WizardWay, type WizardWayId, type WizardRole } from '../api'
import { hfGuideUrl } from '../components/GatedNotice'
import { StylePicker, projectStyle, styleLead, useStyles } from '../components/StylePicker'
import { expandSize } from './Inspector'
import { canKeepAccent } from '../components/VoiceRecorder'
import { NumSlider } from '../components/NumSlider'
import { LabelRect, PrintTips } from '../components/PrintRestore'
import { fmtDuration } from '../components/HardwareInfo'
import type { DlState, Downloads } from '../downloads'
import { startRunsOf } from '../flow/studio/logic'
import { CardFacts, factWords } from '../components/CardFacts'
import { errorParts } from '../components/ErrorText'
import { getLang, locale, t } from '../i18n'
import { CastList, SeenChips, VOICES, VoiceBlock, blankFigure, canSpeak, figureName, figureReady, isSpeaker, keepsVoice, mentions, newFigure, newVoice,
  recorded, voiceFixed, voiceFor, withFacts, type CastDraft, type Speaker, type VoiceId, type VoicePick, type VoiceSample } from './WizardCast'

export type PathId = 'music' | 'oneshot' | 'print' | 'story' | 'scenario' | 'narration' | 'character' | 'face' | 'animation'
/** Stil aus der Liste des Servers (server/nvai/styles.py); 'film' ist der einzige, der Menschen fotografiert zeigt */
type StyleId = string
type MoodId = 'dramatic' | 'happy' | 'cool' | 'calm' | 'tense'
type FramingId = 'wide' | 'medium' | 'close' | 'detail' | 'behind'
type StepId = 'path' | 'idea' | 'character' | 'scenes' | 'sound' | 'models' | 'create'

interface SceneDraft {
  framing: FramingId
  action: string
  line: string
  seconds: number
  hint: string
  /** Szenario (seit 1.6.0): setzt die vorige Einstellung ohne Schnitt fort (Anschluss, Latent-Kette) */
  cont?: boolean
  /** Szenario: der Bild-Prompt kommt fertig und englisch aus dem Drehbuch (nicht übersetzen, keine Bausteine davor) */
  ready?: boolean
  /** Szenario: wer den Satz sagt (aus dem Drehbuch) */
  speaker?: string
  /** Wer zu sehen ist (CastDraft.id, seit 1.10.0); ohne Angabe nach den Namen im Text */
  seen?: string[]
  /** Wer den Satz sagt: eine Figur oder 'narrator' (aus dem Off); ohne Angabe die erste im Bild */
  who?: string
  /** Szenario: Schnitt gegen Drift nach vier Anschlüssen (scenario.MAX_CONT), nicht aus dem Drehbuch */
  reanchor?: boolean
  /** Musikvideo (seit 1.9.3): hier singt jemand mit sichtbarem Mund; die Szene bekommt den Song als Ton (die Lippen
   *  folgen ihm), die übrigen nur die Begleitung (Song ohne Gesang), sonst singen fremde Münder mit */
  sing?: boolean
}

interface PathDef {
  id: PathId
  icon: string
  title: string
  text: string
  /** Figur: nötig (spricht in die Kamera, Gesicht aus dem Foto), üblich (vorgewählt, ohne geht auch) oder freiwillig
   *  (ohne vorgewählt) */
  character: 'required' | 'usual' | 'optional'
  /** Beispiel im Schritt „Idee“, wenn es nicht um eine Figur geht */
  idea?: string
  /** Langes Video aus einem Szenario (seit 1.6.0): das Drehbuch schreibt die KI, Schnitte und Anschlüsse gemischt */
  scenario?: boolean
  /** Produkt mit echtem Druck (seit 1.6.0): Produktfoto als Vorlage der Startbilder; nach jedem Clip legt das Studio
   *  den echten Druck wieder auf (params.print_auto, Produktdruck wiederherstellen) */
  print?: boolean
  /** gesprochene Sätze: keine, mit Lippen (Figur spricht) oder als Sprecher aus dem Off */
  lines: 'none' | 'lipsync' | 'narration'
  /** eine durchgehende Einstellung: Clip 2 und 3 setzen Clip 1 nahtlos fort (Anschluss) */
  chain: boolean
  style: StyleId
  /** Gesicht aus einem Foto: das Porträt ist Referenz jedes Startbilds, jeder Clip endet wieder im Startbild */
  photo?: boolean
  /** Musikvideo (seit 1.9.3): eigener Song auf A1, Szenen auf seinem Takt-Raster, Gesang lippensynchron */
  song?: boolean
  /** Vorschläge für die Anzahl der Szenen: kurz, empfohlen (Vorgabe), länger */
  counts: [number, number, number]
  /** Szenen für eine Anzahl (ohne Angabe die empfohlene), mit passenden Hinweisen; cast false: Hinweise ohne Figur */
  scenes: (n?: number, cast?: boolean) => SceneDraft[]
}

const sc = (framing: FramingId, seconds: number, hint: string): SceneDraft => ({ framing, action: '', line: '', seconds, hint })

/** Höchstens so viele Szenen im Assistenten (im Studio gehen mehr) */
const MAX_SCENES = 20
/** Szenario (seit 1.6.0): bis fünf Minuten in Einstellungen von 3 bis 5 s */
const MAX_SHOTS = 75
const SCENARIO_LENGTHS = [30, 60, 120, 180]

/** Szenen für eine Anzahl (Nutzer 14.11.: „der user soll auch szenen anzahl auswählen, du schlägst ein paar auswahl
 *  möglichkeiten vor und der user kann aber auch selbst bestimmen“): Anfang und Ende stehen fest, dazwischen kommt die
 *  Mitte in dieser Reihenfolge, danach `more` (bekommt die Nummer der Szene in der Mitte, ab 1); eine einzelne Szene
 *  bekommt einen eigenen Hinweis. */
const arc = (n: number, a: { single: SceneDraft; first: SceneDraft; middle: SceneDraft[]; more: (k: number) => SceneDraft; last: SceneDraft }) =>
  n <= 1 ? [a.single]
    : [a.first, ...Array.from({ length: n - 2 }, (_, k) => (k < a.middle.length ? { ...a.middle[k] } : a.more(k + 1))), a.last]

/** Szene, in der jemand singt (Musikvideo) */
const sing = (d: SceneDraft): SceneDraft => ({ ...d, sing: true })
/** Musikvideo: Einstellungen 1,9 bis 4 s auf dem Raster des Songs. Das Studio rechnet 1,4 s Vorlauf dazu; ein 1080p-Clip
 *  über rund 5 s läuft auf 16 GB über den Grafikspeicher hinaus (gemessen: 4 s Szene = 5,4 s Clip, mehrfache Zeit). Im
 *  Music Clip waren die Einstellungen 2 bis 4 s lang */
const SONG_MIN_S = 1.9
const SONG_MAX_S = 4.05

const PATHS: PathDef[] = [
  {
    // Seit 1.9.3 (Nutzer 11.12.2026: „dann auch in den assistenten als Musik Video gleich in der ersten stelle
    // einbauen“): der Ablauf aus dem Music Clip, docs/MUSIC_VIDEO.md
    id: 'music', icon: '🎸', character: 'usual', lines: 'none', chain: false, style: 'film', song: true,
    title: t('Musikvideo zu deinem Song', 'A music video for your song'),
    text: t('Du lädst deinen Song: Die Szenen liegen auf seinen Takten, wer singt, bewegt die Lippen zum echten Gesang, Band und Action laufen im Takt mit.',
      'You load your song: the scenes sit on its bars, whoever sings moves their lips to the real vocals, band and action move in time.'),
    idea: t('z. B. Eine Band spielt auf einem rostigen Truck, der durch die Wüste rast; die Sängerin singt am offenen Fenster.',
      'e.g. A band plays on a rusty truck racing through the desert; the singer sings at the open window.'),
    counts: [4, 8, 12],
    scenes: (n = 8) => arc(n, {
      single: sing(sc('close', 3, t('Die Figur singt den Song, nah aufs Gesicht: Wo ist sie, was passiert um sie herum?', 'The character sings the song, close on the face: where is it, what happens around it?'))),
      first: sc('wide', 3, t('Intro: der Ort und die Stimmung, alles schon in Bewegung (Wind, Staub, Lichter).', 'Intro: the place and the mood, everything already moving (wind, dust, lights).')),
      middle: [
        sing(sc('close', 3, t('Strophe: Die Figur singt, das Gesicht groß im Bild.', 'Verse: the character sings, the face large in the frame.'))),
        sc('medium', 3, t('Band oder Tanz: Hände an den Instrumenten, Bewegung im Takt.', 'Band or dance: hands on the instruments, motion in time.')),
        sc('detail', 3, t('Detail im Takt: eine Hand auf den Saiten, ein Fuß auf dem Pedal, ein Rad im Staub.', 'Detail in time: a hand on the strings, a foot on the pedal, a wheel in the dust.')),
        sing(sc('close', 3, t('Refrain: Die Figur singt mit voller Kraft.', 'Chorus: the character sings at full power.'))),
        sc('wide', 3, t('Action: etwas Großes passiert (Fahrt, Feuer, Menge).', 'Action: something big happens (a ride, fire, a crowd).')),
        sing(sc('medium', 3, t('Refrain halbnah: die Figur und die Band zusammen.', 'Chorus, medium shot: the character and the band together.'))),
      ],
      more: (k) => (k % 2 ? sing(sc('close', 3, t('Gesang: nah aufs Gesicht.', 'Vocals: close on the face.')))
        : sc('medium', 3, t('Bild zur Musik: Was passiert?', 'Picture for the music: what happens?'))),
      last: sc('wide', 3, t('Schluss: der letzte Akkord, ein Schlussbild.', 'Ending: the last chord, a final image.')),
    }),
  },
  {
    id: 'oneshot', icon: '🌅', character: 'optional', lines: 'none', chain: true, style: 'film',
    title: t('Eine durchgehende Einstellung', 'One continuous shot'),
    text: t('Ein Moment ohne Schnitt, aus nahtlos verbundenen Clips. Gut für Orte, Stimmungen, ein Produkt.',
      'One moment without a cut, made of seamlessly joined clips. Good for places, moods, a product.'),
    idea: t('z. B. Ein Morgen an einem stillen See: Nebel, dann bricht die Sonne durch.', 'e.g. A morning at a quiet lake: mist, then the sun breaks through.'),
    counts: [2, 3, 4],
    scenes: (n = 3) => arc(n, {
      single: sc('wide', 5, t('Was sieht man, was passiert? z. B. „Nebel liegt über einem stillen See, die Sonne bricht durch.“', 'What do we see, what happens? e.g. "Mist lies over a quiet lake, the sun breaks through."')),
      first: sc('wide', 5, t('Anfang: Was sieht man zuerst? z. B. „Nebel liegt über einem stillen See im Morgenlicht.“', 'Start: what do we see first? e.g. "Mist lies over a quiet lake in the morning light."')),
      middle: [sc('wide', 5, t('Weiter: Was passiert dann? z. B. „Die Sonne bricht durch, ein Ruderboot treibt ins Bild.“', 'Next: what happens then? e.g. "The sun breaks through, a rowing boat drifts into view."'))],
      more: () => sc('wide', 5, t('Weiter: Was passiert dann?', 'Next: what happens then?')),
      last: sc('wide', 5, t('Ende: Wie hört der Moment auf? z. B. „Ein Reiher fliegt auf, das Licht wird golden.“', 'End: how does the moment end? e.g. "A heron takes off, the light turns golden."')),
    }),
  },
  {
    // Seit 1.6.0 (Nutzer 5.12.2026: „einen kompletten ablauf für restore print anbieten mit allen einzelnen schritten
    // und tipps … direkt nach one continuous shot“)
    id: 'print', icon: '🏷️', character: 'optional', lines: 'none', chain: false, style: 'film', print: true,
    title: t('Produkt mit echtem Druck', 'A product with its real print'),
    text: t('Dein Produkt im Video, Schrift und Logo so scharf wie auf dem Foto. Videomodelle verwischen kleinen Druck; nach jedem Clip legt NVAI den echten Druck aus deinem Produktfoto wieder auf.',
      'Your product in a video, lettering and logo as sharp as in the photo. Video models smear small print; after every clip NVAI puts the real print from your product photo back on.'),
    idea: t('z. B. Eine Hand stellt die Teepackung auf einen Holztisch und dreht sie langsam zur Kamera.', 'e.g. A hand puts the tea box on a wooden table and slowly turns it towards the camera.'),
    counts: [1, 2, 3],
    scenes: (n = 2) => arc(n, {
      single: sc('medium', 5, t('Was passiert mit dem Produkt? Groß im Bild, das Etikett zur Kamera, ruhige Bewegung.', 'What happens with the product? Large in the frame, the label towards the camera, calm movement.')),
      first: sc('medium', 5, t('Erste Einstellung: Das Produkt kommt ins Bild, das Etikett zur Kamera.', 'First shot: the product comes into view, the label towards the camera.')),
      middle: [sc('close', 5, t('Nah dran: Das Etikett füllt etwa ein Drittel des Bilds, die Kamera fährt langsam heran.', 'Close up: the label fills about a third of the frame, the camera slowly pushes in.'))],
      more: () => sc('medium', 5, t('Was passiert dann? Das Etikett bleibt zur Kamera gedreht.', 'What happens next? The label stays turned towards the camera.')),
      last: sc('medium', 5, t('Schlussbild: das Produkt ruhig im schönen Licht.', 'Final image: the product still, in beautiful light.')),
    }),
  },
  {
    id: 'story', icon: '🎬', character: 'usual', lines: 'lipsync', chain: false, style: 'film',
    title: t('Kurzgeschichte in Szenen', 'A short story in scenes'),
    text: t('Mehrere Einstellungen wie in einem Kurzfilm: Einführung, Handlung, Ende.', 'Several shots like a short film: introduction, action, ending.'),
    counts: [3, 5, 8],
    scenes: (n = 5, cast = true) => arc(n, {
      single: sc('medium', 5, cast ? t('Die ganze Geschichte in einer Einstellung: Wer tut was?', 'The whole story in one shot: who does what?')
        : t('Die ganze Geschichte in einer Einstellung: Was passiert?', 'The whole story in one shot: what happens?')),
      first: sc('wide', 5, cast ? t('Einführung: Wo sind wir, wer ist da?', 'Introduction: where are we, who is there?')
        : t('Einführung: Wo sind wir, was sieht man?', 'Introduction: where are we, what do we see?')),
      middle: [
        sc('medium', 5, cast ? t('Handlung: Was tut die Figur?', 'Action: what does the character do?') : t('Handlung: Was passiert?', 'Action: what happens?')),
        sc('close', 5, cast ? t('Reaktion: Was fühlt sie? Hier passt ein Satz.', 'Reaction: what does it feel? A line fits here.')
          : t('Nah dran: Was sieht man aus der Nähe?', 'Close up: what do we see up close?')),
        sc('detail', 4, cast ? t('Detail: ein wichtiger Gegenstand oder eine Hand.', 'Detail: an important object or a hand.')
          : t('Detail: ein wichtiger Gegenstand.', 'Detail: an important object.')),
        sc('medium', 5, t('Wendung: Etwas Unerwartetes passiert.', 'Twist: something unexpected happens.')),
        sc('close', 5, t('Höhepunkt: der entscheidende Moment.', 'Climax: the decisive moment.')),
        sc('medium', 5, t('Auflösung: Wie geht es aus?', 'Resolution: how does it turn out?')),
      ],
      more: () => sc('medium', 5, t('Was passiert dann?', 'What happens then?')),
      last: sc('wide', 5, t('Ende: ein ruhiges Schlussbild.', 'Ending: a quiet final image.')),
    }),
  },
  {
    // Seit 1.6.0 (Wunsch eines Testers): ganze Handlung und Länge, die KI teilt sie in Einstellungen von 3 bis 5 s
    id: 'scenario', icon: '📜', character: 'optional', lines: 'lipsync', chain: false, style: 'film', scenario: true,
    title: t('Langes Video aus einem Szenario', 'A long video from a scenario'),
    text: t('Du schreibst die ganze Handlung und die Länge. Die KI teilt sie in Clips von 3 bis 5 s, Anschlüsse laufen nahtlos weiter, und nach einem Absturz geht es beim letzten fertigen Clip weiter.',
      'You write the whole story and the length. The AI splits it into clips of 3 to 5 s, continuations run on seamlessly, and after a crash it carries on from the last finished clip.'),
    idea: t('z. B. Ein alter Fischer rudert im Morgennebel hinaus. Er wirft sein Netz aus, ein Sturm zieht auf, er kämpft sich zurück. Im Hafen wartet seine Enkelin mit einer Laterne.',
      'e.g. An old fisherman rows out in the morning mist. He casts his net, a storm comes up, he fights his way back. His granddaughter waits in the harbor with a lantern.'),
    counts: [8, 15, 30],
    scenes: (n = 15) => Array.from({ length: n }, (_, i) => sc('medium', 4, i === 0
      ? t('Erste Einstellung: „Drehbuch erstellen“ füllt alle aus, oder selbst schreiben.', 'First shot: "Write the storyboard" fills them all in, or write it yourself.')
      : t('Was passiert dann?', 'What happens then?'))),
  },
  {
    id: 'narration', icon: '🎙️', character: 'optional', lines: 'narration', chain: false, style: 'film',
    title: t('Mit Sprecher', 'With a narrator'),
    text: t('Eine Stimme erzählt, dazu passende Bilder in Bewegung. Gut für Erklärvideos und kleine Dokus.', 'A voice tells the story over matching moving pictures. Good for explainers and small documentaries.'),
    idea: t('z. B. Wie aus einer Kaffeebohne ein Espresso wird.', 'e.g. How a coffee bean becomes an espresso.'),
    counts: [3, 4, 6],
    scenes: (n = 4) => arc(n, {
      single: sc('wide', 5, t('Das Bild zum Text: was man sieht, während der Sprecher erzählt.', 'The picture for the text: what we see while the narrator talks.')),
      first: sc('wide', 5, t('Einstieg: ein Bild, das neugierig macht.', 'Opening: a picture that makes you curious.')),
      middle: [sc('medium', 5, t('Punkt 1: was gezeigt wird, während der Sprecher erzählt.', 'Point 1: what we see while the narrator talks.'))],
      more: (k) => sc('medium', 5, t(`Punkt ${k}.`, `Point ${k}.`)),
      last: sc('wide', 5, t('Schluss: ein Bild zum Nachklingen.', 'Ending: a picture that lingers.')),
    }),
  },
  {
    id: 'character', icon: '🗣️', character: 'required', lines: 'lipsync', chain: false, style: 'anim3d',
    title: t('Figur spricht', 'A character speaks'),
    text: t('Eine Figur spricht in die Kamera, die Lippen folgen jedem Satz. Gut für Begrüßungen und kurze Botschaften.', 'A character talks into the camera, the lips follow every line. Good for greetings and short messages.'),
    counts: [1, 3, 5],
    scenes: (n = 3) => arc(n, {
      single: sc('medium', 5, t('Begrüßung und Botschaft in einem: Was sagt sie?', 'Greeting and message in one: what does it say?')),
      first: sc('medium', 5, t('Begrüßung: Wie fängt sie an?', 'Greeting: how does it start?')),
      middle: [sc('medium', 5, t('Die Botschaft.', 'The message.'))],
      more: () => sc('medium', 5, t('Noch ein Gedanke.', 'One more thought.')),
      last: sc('close', 5, t('Abschluss: ein letzter Satz, ein Lächeln.', 'Ending: a last line, a smile.')),
    }),
  },
  {
    id: 'face', icon: '📷', character: 'required', lines: 'lipsync', chain: false, style: 'film', photo: true,
    title: t('Gesicht aus einem Foto', 'A face from a photo'),
    text: t('Ein Porträtfoto wird zur Hauptfigur: in einer Rolle, an einem Ort, mit Bewegung und Stimme.', 'A portrait photo becomes the main character: in a role, at a place, with movement and voice.'),
    counts: [1, 3, 5],
    scenes: (n = 3) => arc(n, {
      single: sc('medium', 5, t('Wo ist die Person, was tut sie? Gern mit einem Satz.', 'Where is the person, what does it do? A line works well here.')),
      first: sc('medium', 5, t('Erste Einstellung: Wo ist die Person, was tut sie?', 'First shot: where is the person, what does it do?')),
      middle: [],
      more: () => sc('medium', 5, t('Was passiert dann?', 'What happens next?')),
      last: sc('close', 5, t('Nah aufs Gesicht, gern mit einem Satz.', 'Close on the face, a line works well here.')),
    }),
  },
  {
    id: 'animation', icon: '🎨', character: 'usual', lines: 'lipsync', chain: false, style: 'cartoon',
    title: t('Animation', 'Animation'),
    text: t('Gezeichnet oder als 3D-Animation, mit eigener Figur oder ohne. Ein kleiner Gag oder eine Geschichte.', 'Drawn or as 3D animation, with a character of your own or without. A small gag or a story.'),
    counts: [3, 4, 6],
    scenes: (n = 4, cast = true) => arc(n, {
      single: sc('medium', 5, t('Der ganze Gag in einer Einstellung.', 'The whole gag in one shot.')),
      first: sc('wide', 5, cast ? t('Einführung: die Figur in ihrer Welt.', 'Introduction: the character in its world.')
        : t('Einführung: Wo sind wir, was sieht man?', 'Introduction: where are we, what do we see?')),
      middle: [
        sc('medium', 5, t('Handlung: Was passiert?', 'Action: what happens?')),
        sc('close', 4, cast ? t('Reaktion, gern mit einem Satz.', 'Reaction, a line works well here.')
          : t('Nah dran: Was sieht man aus der Nähe?', 'Close up: what do we see up close?')),
        sc('medium', 5, t('Es geht schief: Was passiert Unerwartetes?', 'It goes wrong: what unexpected thing happens?')),
        sc('close', 4, cast ? t('Noch eine Reaktion.', 'Another reaction.') : t('Noch ein Blick aus der Nähe.', 'Another look up close.')),
      ],
      more: () => sc('medium', 5, t('Was passiert dann?', 'What happens then?')),
      last: sc('wide', 5, t('Ende: die Pointe oder ein stilles Schlussbild.', 'Ending: the punchline or a quiet final image.')),
    }),
  },
]

const filled = (s: SceneDraft) => !!(s.action.trim() || s.line.trim())

/** Geschriebenes in die Szenen eines anderen Wegs mitnehmen (seit 1.9.16). Drehbuch-Texte nicht: Sie sind fertige
 *  Bild-Prompts, die anderen Wege bauen Ausschnitt, Ort und Licht selbst davor. */
function carry(from: SceneDraft[], was: PathDef, p: PathDef, cast: boolean): SceneDraft[] {
  if (was.scenario || p.scenario || !from.some(filled)) return p.scenes(undefined, cast)
  return p.scenes(from.length, cast).map((x, i) => ({
    ...x, action: from[i].action, line: p.lines === 'none' ? '' : from[i].line, framing: from[i].framing,
    ...(was.song || p.song ? {} : { seconds: from[i].seconds }),
  }))
}

/** Länge auf das Raster des Songs: ganze Einheiten, 1,9 bis 4 s (im Music Clip waren Einstellungen 2 bis 4 s lang) */
function snapTo(x: number, unit: number): number {
  let n = Math.max(1, Math.round(x / unit))
  while (n * unit > SONG_MAX_S && n > 1) n--
  while (n * unit < SONG_MIN_S) n++
  return Math.round(n * unit * 1000) / 1000
}
const onGrid = (list: SceneDraft[], unit: number | null) => (unit ? list.map((x) => ({ ...x, seconds: snapTo(x.seconds, unit) })) : list)

/** Anzahl ändern, ohne Geschriebenes zu verlieren: Ist noch nichts geschrieben, passen die Hinweise neu zur Anzahl;
 *  sonst kommen neue Szenen vor die letzte (das Ende bleibt das Ende), und entfernt werden nur leere, zuerst aus der
 *  Mitte von hinten. Sind zu viele beschrieben, bleibt die Liste länger als gewünscht. */
function resizeScenes(list: SceneDraft[], n: number, p: PathDef, cast: boolean): SceneDraft[] {
  const tpl = p.scenes(n, cast)
  if (!list.some(filled)) return tpl
  if (list.length === 1 && n > 1) return [list[0], ...tpl.slice(1)]
  const out = [...list]
  while (out.length < n) out.splice(out.length - 1, 0, { ...tpl[out.length - 1] })
  while (out.length > n) {
    const order = [...Array.from({ length: Math.max(0, out.length - 2) }, (_, k) => out.length - 2 - k), out.length - 1, 0]
    const i = order.find((k) => !filled(out[k]))
    if (i === undefined) break
    out.splice(i, 1)
  }
  return out
}

/** Nachts kein Tageslicht: „at night … Bright, warm daylight.“ widerspricht sich, und das Bildmodell mischt beides */
const NIGHT = /\b(night|midnight|evening|dusk|moonlit|moonlight|starry|after dark)\b/i
const lightOf = (mood: MoodId, ...texts: string[]) =>
  mood === 'happy' && texts.some((x) => NIGHT.test(x)) ? 'Warm, cheerful light from lamps and windows.' : MOODS[mood].light

const MOODS: Record<MoodId, { label: string; light: string; music: string; musicLabel: string }> = {
  dramatic: {
    label: t('Dramatisch', 'Dramatic'), light: 'Low-key light with deep shadows.',
    music: 'Slow dramatic cinematic score with deep cello drones, a lonely piano and soft timpani rolls, melancholic and heavy, slowly building and then fading into silence. BPM: 60.',
    musicLabel: t('Langsame Filmmusik mit Cello, Klavier und Pauken', 'Slow film score with cello, piano and timpani'),
  },
  happy: {
    label: t('Fröhlich', 'Cheerful'), light: 'Bright, warm daylight.',
    music: 'Bright playful score with plucked strings, glockenspiel, ukulele and light percussion, cheerful and bouncy. BPM: 120.',
    musicLabel: t('Verspielt mit Zupfstreichern, Glockenspiel und Ukulele', 'Playful with plucked strings, glockenspiel and ukulele'),
  },
  cool: {
    label: t('Lässig', 'Cool'), light: 'A single hard spotlight from above, deep black shadows all around.',
    music: 'Laid-back hip-hop beat with dusty vinyl crackle, a deep warm bass line, brushed drums and a muted jazz trumpet, cool and confident. BPM: 90.',
    musicLabel: t('Lässiger Hip-Hop-Beat mit Plattenknistern, Bass und gedämpfter Trompete', 'Laid-back hip-hop beat with vinyl crackle, bass and muted trumpet'),
  },
  calm: {
    label: t('Ruhig', 'Calm'), light: 'Soft, calm light.',
    music: 'Calm ambient score with soft piano, warm pads and gentle strings, peaceful and warm. BPM: 70.',
    musicLabel: t('Ruhiges Klavier mit warmen Flächen', 'Calm piano with warm pads'),
  },
  tense: {
    label: t('Spannend', 'Suspenseful'), light: 'Moody, high-contrast light.',
    music: 'Tense cinematic score with a pulsing synth bass, ticking percussion and rising strings, suspenseful. BPM: 100.',
    musicLabel: t('Spannung mit pulsierendem Bass und steigenden Streichern', 'Tension with pulsing bass and rising strings'),
  },
}

/** p: mit Figur; n: ohne Figur, denn „from the waist up“ und „of the face“ verlangen eine Person im Bild */
const FRAMINGS: Record<FramingId, { label: string; p: string; n: string }> = {
  wide: { label: t('Totale', 'Wide'), p: 'Wide shot', n: 'Wide shot' },
  medium: { label: t('Halbnah', 'Medium'), p: 'Medium shot from the waist up', n: 'Medium shot' },
  close: { label: t('Nah', 'Close-up'), p: 'Close-up of the face', n: 'Close-up' },
  detail: { label: t('Detail', 'Detail'), p: 'Detail shot', n: 'Detail shot' },
  behind: { label: t('Von hinten', 'From behind'), p: 'Shot from behind', n: 'Shot from behind' },
}

/** Musikvorschläge (Nutzer 14.11.: „assistent soll bei der musik viel mehr vorschläge und promt feld anbieten“). Ein
 *  Satz für Stable Audio 3: Gattung, Instrumente, Schlagwerk, Stimmung, dann das Tempo (CLAUDE.md, Audio). Die ersten
 *  fünf gehören zu den Stimmungen und stehen dort; die Stimmung wählt ihren Vorschlag vor. */
type MusicId = MoodId | 'epic' | 'lofi' | 'synthwave' | 'jazz' | 'rock' | 'folk' | 'techno' | 'ambient' | 'comedy'
  | 'western' | 'horror' | 'chiptune' | 'fantasy' | 'funk' | 'celtic' | 'action' | 'sad'
const MUSIC_MORE: Record<Exclude<MusicId, MoodId>, { label: string; p: string }> = {
  epic: { label: t('Episches Orchester', 'Epic orchestra'), p: 'Epic orchestral score with powerful brass, soaring strings, a choir and thundering taiko drums, heroic and uplifting. BPM: 110.' },
  action: { label: t('Action-Trailer', 'Action trailer'), p: 'Intense action trailer music with pulsing hybrid synths, staccato strings, booming percussion hits and rising brass, urgent and powerful. BPM: 120.' },
  sad: { label: t('Traurig', 'Sad'), p: 'Melancholic solo piano with a soft cello, slow and tender, sad and reflective. BPM: 65.' },
  fantasy: { label: t('Märchen', 'Fairy tale'), p: 'Magical fantasy score with harp, celesta, soft flutes and warm strings, enchanting and full of wonder. BPM: 80.' },
  ambient: { label: t('Ambient', 'Ambient'), p: 'Atmospheric ambient soundscape with slowly evolving synth pads, soft drones and distant chimes, spacious and peaceful. BPM: 60.' },
  lofi: { label: t('Lo-Fi', 'Lo-fi'), p: 'Lo-fi hip-hop beat with mellow Rhodes chords, soft vinyl crackle, a muffled kick and a lazy snare, relaxed and dreamy. BPM: 75.' },
  jazz: { label: t('Jazz-Trio', 'Jazz trio'), p: 'Smooth jazz trio with a walking upright bass, brushed drums and a mellow piano, warm and late-night. BPM: 95.' },
  funk: { label: t('Funk', 'Funk'), p: 'Groovy funk with slap bass, wah-wah guitar, tight drums and a punchy brass section, upbeat and cheeky. BPM: 110.' },
  synthwave: { label: t('Synthwave', 'Synthwave'), p: 'Retro synthwave with a pulsing analog bass, bright arpeggios, gated reverb drums and a warm lead synth, nostalgic and driving. BPM: 105.' },
  techno: { label: t('Techno', 'Techno'), p: 'Driving techno with a deep four-on-the-floor kick, a rolling bass line and hypnotic synth stabs, dark and energetic. BPM: 126.' },
  rock: { label: t('Rock', 'Rock'), p: 'Energetic indie rock with crunchy electric guitars, a punchy bass and driving live drums, bold and confident. BPM: 130.' },
  folk: { label: t('Akustik-Folk', 'Acoustic folk'), p: 'Warm acoustic folk with fingerpicked guitar, a soft mandolin and light hand percussion, gentle and hopeful. BPM: 90.' },
  celtic: { label: t('Keltisch', 'Celtic'), p: 'Lively Celtic folk with tin whistle, fiddle, bodhrán and acoustic guitar, adventurous and joyful. BPM: 115.' },
  western: { label: t('Western', 'Western'), p: 'Dusty western score with twangy electric guitar, a whistled melody, harmonica and a slow galloping rhythm, lonely and wide. BPM: 85.' },
  comedy: { label: t('Komödie', 'Comedy'), p: 'Quirky comedy score with pizzicato strings, bassoon, xylophone and playful woodwinds, bouncy and mischievous. BPM: 125.' },
  horror: { label: t('Grusel', 'Horror'), p: 'Dark horror score with eerie string clusters, low drones, distant metallic scrapes and sudden deep hits, unsettling. BPM: 70.' },
  chiptune: { label: t('8-Bit', '8-bit'), p: 'Upbeat 8-bit chiptune with a square-wave melody, bubbly arpeggios and punchy retro drums, playful and fast. BPM: 140.' },
}
const MUSIC: { id: MusicId; label: string; p: string; title?: string }[] = [
  ...(Object.keys(MOODS) as MoodId[]).map((k) => ({ id: k as MusicId, label: MOODS[k].label, p: MOODS[k].music, title: MOODS[k].musicLabel })),
  ...(Object.keys(MUSIC_MORE) as Exclude<MusicId, MoodId>[]).map((k) => ({ id: k as MusicId, ...MUSIC_MORE[k] })),
]

const STEP_LABEL: Record<StepId, string> = {
  path: t('Weg', 'Path'), idea: t('Idee', 'Idea'), character: t('Figuren', 'Characters'), scenes: t('Szenen', 'Scenes'),
  sound: t('Ton', 'Sound'), models: t('Modelle', 'Models'), create: t('Los', 'Go'),
}

const STEP_HELP: Record<StepId, string> = {
  path: t('Wähle, was für ein Video es werden soll. Du kannst alles später im Studio ändern.',
    'Choose what kind of video you want. You can change everything in the Studio later.'),
  idea: t('Stil und Stimmung gelten für alle Szenen, so passt am Ende alles zusammen.',
    'Style and mood apply to every scene, so everything fits together in the end.'),
  character: t('Wer spielt mit? Neue Figuren beschreibst du und wählst einen Entwurf; fertige nimmst du als Karte oder LoRA. So sieht jede in jeder Szene gleich aus.',
    'Who is in it? You describe new characters and choose a draft; finished ones you take as a card or LoRA. That way each looks the same in every scene.'),
  scenes: t('Wie viele Szenen? Nimm einen Vorschlag oder bestimme die Anzahl selbst. Eine Szene ist eine Einstellung von 4 bis 6 Sekunden; eine klare Handlung je Szene klappt am besten.',
    'How many scenes? Take a suggestion or choose the number yourself. A scene is one shot of 4 to 6 seconds; one clear action per scene works best.'),
  sound: t('Stimme und Musik entstehen auf deinem Rechner. Geräusche macht das Videomodell selbst.',
    'Voice and music are made on your computer. The video model makes the sounds by itself.'),
  models: t('Vorgewählt sind die besten Modelle für deine Karte; je Aufgabe kannst du ein anderes wählen. Die besten brauchen länger, sehen aber am besten aus.',
    'The best models for your card are preselected; you can pick another one for each task. The best ones take longer but look best.'),
  create: t('Zuerst die Startbilder: Sie gehen schnell und legen fest, wie jede Szene aussieht. Gefällt eins nicht, nimm das andere; „↻ Neu“ rechnet zwei neue.',
    'Start images first: they are quick and decide how each scene looks. If you don\'t like one, take the other; "↻ New" makes two new ones.'),
}

const SONG_HELP = t('Dein Song ist der Ton des Videos: Er läuft im Schnitt auf A1, die Clips liegen stumm darüber. Wer singt, bekommt seinen Abschnitt, damit die Lippen passen.',
  'Your song is the sound of the video: it plays on A1 in the edit, the clips lie muted above it. Whoever sings gets their part of it so the lips match.')

const SONG_SCENES_HELP = t('Wie viele Szenen? Die Längen gehen in Schritten des Song-Rasters, 2 bis 4 Sekunden (dazu rechnet das Studio einen kurzen Vorlauf); ♪ singt, wo jemand mit sichtbarem Mund singt.',
  'How many scenes? The lengths go in steps of the song grid, 2 to 4 seconds (the Studio renders a short lead-in on top); ♪ sings where someone sings with the mouth visible.')

const FACE_HELP = t('Ein Foto von Kopf und Schultern, frontal und gut beleuchtet, trifft das Gesicht am besten. Damit es im ganzen Clip gleich bleibt, endet jeder Clip wieder im Startbild; ein bewegter Hintergrund (Wasser, Rauch) steht dann eher still. Das Foto bleibt auf deinem Rechner.',
  'A head-and-shoulders photo, frontal and well lit, gets the face best. To keep it the same through the whole clip, every clip ends in its start image again; a moving background (water, smoke) then stays rather still. The photo stays on your computer.')

/** Hilfe im Schritt „Figur“, wenn es auch ohne geht */
const CAST_HELP = t('Spielt jemand mit? Neue Figuren beschreibst du und wählst einen Entwurf; fertige nimmst du als Karte oder LoRA. So sieht jede in jeder Szene gleich aus. Ohne Figur geht es gleich weiter zu den Szenen.',
  'Is anyone in it? You describe new characters and choose a draft; finished ones you take as a card or LoRA. That way each looks the same in every scene. Without a character you go straight on to the scenes.')

const WAY_LABEL: Record<WizardWayId, string> = {
  best: t('Gleich fertig, beste Qualität', 'Finished right away, best quality'),
  draft: t('Schnelle Entwürfe, danach finalisieren', 'Fast drafts, then finalize'),
  fast: t('Schneller, einfachere Qualität', 'Faster, simpler quality'),
}
const ROLE_LABEL: Record<WizardRole, string> = {
  image: t('Bilder', 'Images'), video: t('Videos', 'Videos'), speech: t('Stimme', 'Voice'), music: t('Musik', 'Music'),
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms))
/** Sekunden mit einer Nachkommastelle in der Schreibweise der Oberfläche (16,2) */
const secText = (x: number) => (Math.round(x * 10) / 10).toLocaleString(locale())
/** Dauer als m:ss (2:33) */
const mss = (x: number) => `${Math.floor(x / 60)}:${String(Math.round(x % 60)).padStart(2, '0')}`

/** Schließt den kurzen Text einer Szene ab, danach kommt nur noch der Ton */
const STEADY = 'The camera holds steady.'

/** Welche dieser Szenen noch nichts haben und auf nichts warten */
const openScenes = (p: StudioProject, ids: string[]) =>
  p.scenes.filter((x) => ids.includes(x.id) && !x.take && !x.jobs.length && !x.waiting_for).map((x) => x.id)

async function waitJob(id: string): Promise<Asset[]> {
  for (;;) {
    const j = await api.job(id)
    if (j.status === 'done') return api.jobAssets(id)
    if (j.status === 'error' || j.status === 'cancelled') throw new Error(j.error || j.status)
    await sleep(1500)
  }
}

/** Sieht der Text nicht englisch aus? Umlaute, ß und deutsche Wörter, die es im Englischen nicht gibt (gemessen 14.11.:
 * „an Deck eines alten Segelschiffs bei hellem Tageslicht“ fiel durch die erste, kürzere Liste). Bei deutscher,
 * chinesischer oder französischer Oberfläche wird ohnehin immer übertragen. */
const NON_EN = /[äöüßÄÖÜ]|\b(der|das|und|ein|eine|einen|eines|einem|einer|mit|auf|bei|vom|zum|zur|dem|des|ist|sind|nicht|sich|unter|hinter|nach|aus|wird|steht|geht|zieht|hebt|langsam|seine|ihre|alten|alte|kleine|kleiner|große|großen|hellem|dunklen)\b/i

/** Freie Texte treu ins Englische (Ziel „translate“ des lokalen Sprachmodells, ein Aufruf für alle, nummeriert). Bild-
 * und Videomodelle verstehen Englisch am besten; ein deutscher Szenentext kam bei FLUX sogar als Schrift ins Bild.
 * Gesprochene Sätze bleiben, wie sie sind. Klappt es nicht, bleibt der Originaltext. */
async function toEnglish(texts: string[]): Promise<string[]> {
  const need = texts.map((x) => !!x.trim() && (getLang() !== 'en' || NON_EN.test(x)))
  if (!need.some(Boolean)) return texts
  const numbered = texts.map((x, i) => (need[i] ? `[${i + 1}] ${x.trim().replace(/\s+/g, ' ')}` : '')).filter(Boolean).join('\n')
  const out = [...texts]
  try {
    const r = await api.expandPrompt({ prompt: numbered, target: 'translate', width: 1024, height: 1024 })
    for (const line of r.expanded.split(/\n+/)) {
      const m = line.match(/^\s*\[(\d+)\]\s*(.+)$/)
      if (m && need[Number(m[1]) - 1]) out[Number(m[1]) - 1] = m[2].trim()
    }
    // Hat das Modell die Nummern verloren: einzeln übersetzen
    for (const [i, x] of texts.entries()) {
      if (need[i] && out[i] === x) {
        const one = await api.expandPrompt({ prompt: x.trim(), target: 'translate', width: 1024, height: 1024 })
        if (one.expanded.trim()) out[i] = one.expanded.trim()
      }
    }
  } catch {
    /* ohne Sprachmodell (FLUX 3 nicht geladen): Originaltext */
  }
  return out
}

/** Eine Zeile im letzten Schritt. own = fertige Angaben fürs Startbild, null = die Szene setzt die vorige fort. Stand,
 *  Varianten und Wahl stehen am Projekt (scene.start_run, seit 1.9.16): Sie überstehen Schließen und Neuladen. */
interface BoardItem {
  sceneId: string
  own: NonNullable<Parameters<typeof api.studioStartImage>[2]> | null
}

// ------------------------------------------------------------------------------------------- Eingaben merken
interface SongInfo { bpm: number; bpm_double: number; bar_s: number; grid_s: number; first_downbeat_s: number; duration_s: number }
/** Was der Assistent im Projekt angelegt hat. Scheitert „Projekt anlegen“ mittendrin, räumt der nächste Versuch das zuerst
 *  weg: vorher standen danach Szenen, Sätze, Musik und Figur doppelt im Projekt */
interface Made { scenes: string[]; characters: string[]; clips: string[] }
const NOTHING_MADE: Made = { scenes: [], characters: [], clips: [] }
/** Szenen und Schalter eines Wegs, während ein anderer gewählt ist */
interface Parked { scenes: SceneDraft[]; style: StyleId; useCharacter: boolean; music: boolean; storyNote: string | null }

/** Alles, was im Assistenten eingegeben wurde oder entstanden ist (seit 1.9.16). Es liegt im Browser, bis die Videos
 *  laufen: Vorher waren zwanzig Szenentexte weg, sobald jemand neben das Fenster klickte. */
interface Entries {
  step: StepId
  pathId: PathId
  idea: string
  place: string
  style: StyleId
  mood: MoodId
  portrait: boolean
  useCharacter: boolean
  /** Figuren (seit 1.10.0 mehrere: neu, Karte, LoRA); bei „Gesicht aus einem Foto“ ist die erste neue die Person */
  cast: CastDraft[]
  scenes: SceneDraft[]
  product: Asset | null
  productMask: string | null
  productName: string
  targetSeconds: number
  song: Asset | null
  songInfo: SongInfo | null
  songFrom: number
  songSep: SongSeparation | null
  storyNote: string | null
  /** Stimme aus dem Off und aller, die keine Figur der Liste sind */
  narrator: VoicePick
  lang: SpeechLanguage
  music: boolean
  musicPick: MusicId | null
  musicText: string | null
  /** Weg für die Videos (seit 1.10.0) */
  quality: WizardWayId
  choice: Partial<Record<WizardRole, string>>
  board: BoardItem[]
  /** Projekt, in dem schon etwas angelegt ist */
  project: string | null
  made: Made
  parked: Partial<Record<PathId, Parked>>
}

function fresh(pathId: PathId, step: StepId, portrait: boolean): Entries {
  const p = PATHS.find((x) => x.id === pathId) ?? PATHS[0]
  const cast = p.character !== 'optional'
  return {
    step, pathId: p.id, idea: '', place: '', style: p.style, mood: 'dramatic', portrait,
    useCharacter: cast, cast: [newFigure()],
    scenes: p.scenes(undefined, cast), product: null, productMask: null, productName: '', targetSeconds: 60,
    song: null, songInfo: null, songFrom: 0, songSep: null, storyNote: null,
    // Sprache der Sätze: die der Oberfläche (Türkisch spricht Chatterbox, der Plan schlägt es dann vor)
    narrator: newVoice('calm_male'), lang: SPEECH_LANGUAGES.find((l) => l.id === getLang())?.id ?? 'auto',
    // Musikvideo: der Song ist die Musik, keine erzeugte dazu
    music: !p.song, musicPick: null, musicText: null, quality: 'best', choice: {},
    board: [], project: null, made: NOTHING_MADE, parked: {},
  }
}

/** Karte des Sprechers aus dem Off, wie der Assistent sie anlegt (in jeder Sprache der Oberfläche erkannt) */
const isNarrator = (name: string) => [t('Sprecher', 'Narrator'), 'Sprecher', 'Narrator'].includes(name.trim())

/** Steht etwas darin, das man nicht noch einmal eintippen will? */
const worthKeeping = (e: Entries) => !!(e.idea.trim() || e.place.trim() || e.cast.some((f) => !blankFigure(f)) || e.productName.trim()
  || e.musicText !== null || e.product || e.song || e.board.length
  || e.made.scenes.length || e.scenes.some(filled) || Object.values(e.parked).some((p) => p?.scenes.some(filled)))

/** Eingaben bis 1.9.16: ein Häkchen „Beste Qualität“, genau eine Figur und eine Stimme */
interface Old {
  best?: boolean; charName?: string; look?: string; refAsset?: Asset | null; drafts?: Asset[]; chosenDraft?: string | null
  draftJobs?: string[]; voice?: VoiceId
}
/** owner: Projekt, in das eingefügt wird; für ein anderes gelten die Eingaben nicht */
function recall(slot: string, owner: string | null): Entries | null {
  try {
    const d = JSON.parse(localStorage.getItem(slot) ?? 'null') as { v: number; owner: string | null; entries: Partial<Entries> & Old } | null
    if (!d || d.v !== 1 || (d.owner ?? null) !== owner || !PATHS.some((x) => x.id === d.entries.pathId)) return null
    const { best, charName, look, refAsset, drafts, chosenDraft, draftJobs, voice, ...entries } = d.entries
    const first = newFigure(0, { name: charName ?? '', look: look ?? '', ref: refAsset ?? null, drafts: drafts ?? [], chosen: chosenDraft ?? null, jobs: draftJobs ?? [] })
    return { ...fresh(entries.pathId!, 'path', false), ...(best === false ? { quality: 'fast' as const } : {}),
      ...(voice ? { narrator: newVoice(voice) } : {}), cast: [voice ? { ...first, voice: newVoice(voice) } : first], ...entries,
      ...(entries.cast ? { cast: entries.cast.map((f) => ({ ...f, facts: f.facts ?? {} })) } : {}) }
  } catch {
    return null
  }
}
function remember(slot: string, owner: string | null, entries: Entries | null) {
  try {
    if (entries) localStorage.setItem(slot, JSON.stringify({ v: 1, owner, entries }))
    else localStorage.removeItem(slot)
  } catch {
    /* Speicher voll oder gesperrt: dann bleibt es bei diesem Fenster */
  }
}
const SLOT = 'nvai-wizard-draft'
const SLOT_INSERT = 'nvai-wizard-draft-insert'

/** Liegen Eingaben vom letzten Mal bereit? */
export function wizardKept(): boolean {
  const e = recall(SLOT, null)
  return !!e && worthKeeping(e)
}

/** Läufe, die weitergehen, wenn man den Assistenten schließt (Entwürfe, Drehbuch, Upload, Projekt anlegen): Beim
 *  Wiederöffnen wartet er darauf und übernimmt, was sie geändert haben */
interface Working { name: string; changed: Partial<Entries>; figures: Record<string, Partial<CastDraft>>; error: string | null; done: Promise<void> }
const working: Record<string, Working | undefined> = {}

const loadText = (d: DlState) => (d.status === 'queued' ? t('wartet auf den Download', 'waiting to download')
  : t(`lädt … ${Math.round(d.progress * 100)} %`, `downloading … ${Math.round(d.progress * 100)} %`))

export function Wizard({ project, models, downloads, onClose, onOpenProject, onDone, startPath, insertAt }: {
  /** offenes Projekt: Ist es leer, baut der Assistent darin, sonst legt er ein neues an */
  project: StudioProject | null
  /** für „+ Figur aus LoRA“ */
  models: ModelInfo[]
  /** Downloads der ganzen App: Ein laufender ist auch nach Schließen und Öffnen zu sehen */
  downloads?: Downloads
  /** gleich mit diesem Weg beginnen (Schritt „Idee“), etwa „scenario“ vom Rechtsklick in der Komposition (seit 1.6.0) */
  startPath?: PathId
  /** Szenen ab dieser Stelle (Sekunden) ins offene Projekt legen, statt ein neues anzulegen (seit 1.6.0) */
  insertAt?: number | null
  onClose: () => void
  onOpenProject: (id: string) => void
  /** Videos laufen: Assistent zu, Hinweise im Studio zeigen; problem = was nicht gestartet ist */
  onDone: (problem?: string) => void
}) {
  /** Einfügen an einer Stelle des offenen Projekts (Rechtsklick „Szenario hier …“) */
  const inserting = insertAt != null && !!project
  const slot = inserting ? SLOT_INSERT : SLOT
  const owner = inserting && project ? project.id : null
  // Beim Einfügen gilt zuerst der Stil, den das Projekt schon hat ('' = wie das Projekt)
  const hasLook = inserting && !!(project?.settings.style || project?.settings.style_text)
  const blank = () => {
    const x = fresh(startPath ?? 'story', startPath ? 'idea' : 'path',
      inserting && project ? project.settings.height > project.settings.width : false)
    return hasLook && !PATHS.find((p) => p.id === x.pathId)?.photo ? { ...x, style: '' } : x
  }
  const [kept] = useState(() => recall(slot, owner))
  const [init] = useState(() => kept ?? blank())
  const [step, setStep] = useState<StepId>(init.step)
  /** Jeder Schritt fängt oben an, auch wenn der vorige nach unten gerollt war */
  const bodyRef = useRef<HTMLDivElement | null>(null)
  useLayoutEffect(() => { bodyRef.current?.scrollTo(0, 0) }, [step])
  const [pathId, setPathId] = useState<PathId>(init.pathId)
  const path = PATHS.find((x) => x.id === pathId)!
  // Idee
  const [idea, setIdea] = useState(init.idea)
  const [place, setPlace] = useState(init.place)
  const [style, setStyle] = useState<StyleId>(init.style)
  const styles = useStyles()
  const projectLook = hasLook && project ? projectStyle(styles, project.settings) : undefined
  const filmStyle = styles.find((x) => x.id === style) ?? projectLook
  const filmText = styles.find((x) => x.id === filmStyle?.id)?.video ?? project?.settings.style_text ?? ''
  const photographed = filmStyle?.id === 'film' || !filmStyle
  const [mood, setMood] = useState<MoodId>(init.mood)
  const [portrait, setPortrait] = useState(init.portrait)
  // Figur
  const [useCharacter, setUseCharacter] = useState(init.useCharacter)
  const [cast, setCastState] = useState<CastDraft[]>(init.cast)
  const [openFigure, setOpenFigure] = useState<string | null>(init.cast[0]?.id ?? null)
  // Szenen und Ton
  const [scenes, setScenes] = useState<SceneDraft[]>(init.scenes)
  // Produkt mit echtem Druck (seit 1.6.0): Foto des Produkts (Vorlage), Rechteck ums Etikett (Maske), Name
  const [product, setProduct] = useState<Asset | null>(init.product)
  const [productMask, setProductMask] = useState<string | null>(init.productMask)
  const [productName, setProductName] = useState(init.productName)
  const productInput = useRef<HTMLInputElement>(null)
  // Szenario (seit 1.6.0): gewünschte Länge und was das Drehbuch zuletzt lieferte
  const [targetSeconds, setTargetSeconds] = useState(init.targetSeconds)
  // Musikvideo (seit 1.9.3): Song (Upload), Tempo und Schnittraster, Einstieg im Song, Gesangstrennung
  const [song, setSong] = useState<Asset | null>(init.song)
  const [songInfo, setSongInfo] = useState<SongInfo | null>(init.songInfo)
  const [songFrom, setSongFrom] = useState(init.songFrom)
  const [songSep, setSongSep] = useState<SongSeparation | null>(init.songSep)
  const songInput = useRef<HTMLInputElement>(null)
  const [storyNote, setStoryNote] = useState<string | null>(init.storyNote)
  const [narrator, setNarrator] = useState<VoicePick>(init.narrator)
  const [lang, setLang] = useState<SpeechLanguage>(init.lang)
  const [music, setMusic] = useState(init.music)
  // Musik: ohne eigene Wahl der Vorschlag der Stimmung; musicText = eigener oder geänderter Prompt
  const [musicPick, setMusicPick] = useState<MusicId | null>(init.musicPick)
  const [musicText, setMusicText] = useState<string | null>(init.musicText)
  const [quality, setQuality] = useState<WizardWayId>(init.quality)
  // Modelle: eigene Wahl je Aufgabe (sonst die beste)
  const [choice, setChoice] = useState<Partial<Record<WizardRole, string>>>(init.choice)
  const [loadErrors, setLoadErrors] = useState<Record<string, string>>({})
  // Server und Ablauf
  const [plan, setPlan] = useState<WizardPlan | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [stage, setStage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [board, setBoard] = useState<BoardItem[]>(init.board)
  /** Gewählte Variante je Szene, bis das Projekt neu geladen ist */
  const [picked, setPicked] = useState<Record<string, string>>({})
  /** Eben abgeschickte Startbild-Läufe (Szene → Auftrag), bis das Projekt sie zeigt */
  const [sent, setSent] = useState<Record<string, string>>({})
  const pidRef = useRef<string | null>(init.project)
  const made = useRef<Made>(init.made)
  const parked = useRef<Entries['parked']>(init.parked)
  /** Aufnahmen und Sätze aus dem Verlauf, für „Eigene Aufnahme“ */
  const [records, setRecords] = useState<Asset[]>([])

  // Eingaben merken (seit 1.9.16): jede Änderung geht in den Browser-Speicher, bis die Videos laufen
  const now: Entries = {
    step, pathId, idea, place, style, mood, portrait, useCharacter, cast,
    scenes, product, productMask, productName, targetSeconds, song, songInfo, songFrom, songSep, storyNote, narrator, lang, music,
    musicPick, musicText, quality, choice, board, project: pidRef.current, made: made.current, parked: parked.current,
  }
  const setters: { [K in keyof Entries]: (v: Entries[K]) => void } = {
    step: setStep, pathId: setPathId, idea: setIdea, place: setPlace, style: setStyle, mood: setMood, portrait: setPortrait,
    useCharacter: setUseCharacter, cast: setCastState, scenes: setScenes, product: setProduct, productMask: setProductMask,
    productName: setProductName, targetSeconds: setTargetSeconds, song: setSong, songInfo: setSongInfo, songFrom: setSongFrom,
    songSep: setSongSep, storyNote: setStoryNote, narrator: setNarrator, lang: setLang, music: setMusic, musicPick: setMusicPick,
    musicText: setMusicText, quality: setQuality, choice: setChoice, board: setBoard,
    project: (v) => { pidRef.current = v }, made: (v) => { made.current = v }, parked: (v) => { parked.current = v },
  }
  const apply = (x: Partial<Entries>) => {
    for (const k of Object.keys(x) as (keyof Entries)[]) (setters[k] as (v: unknown) => void)(x[k])
  }
  const latest = useRef(now)
  latest.current = now
  const alive = useRef(true)
  /** Die Videos laufen: ab jetzt nichts mehr merken */
  const finished = useRef(false)
  const keep = worthKeeping(now)
  const wrote = useRef(!!kept)
  useEffect(() => {
    if (finished.current || (!keep && !wrote.current)) return
    remember(slot, owner, keep ? now : null)
    wrote.current = keep
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [JSON.stringify(now)])
  /** Ergebnis eines Laufs eintragen, auch wenn das Fenster inzwischen zu ist */
  const put = (x: Partial<Entries>) => {
    latest.current = { ...latest.current, ...x }
    if (alive.current) apply(x)
    else Object.assign(working[slot]?.changed ?? {}, x)
    if (!finished.current) remember(slot, owner, alive.current ? latest.current : { ...(recall(slot, owner) ?? latest.current), ...x })
  }
  /** Eine Figur ändern, auch aus einem Lauf, der nach dem Schließen weitergeht */
  const patchFigure = (id: string, patch: Partial<CastDraft>) => {
    const merge = (list: CastDraft[]) => list.map((f) => (f.id === id ? { ...f, ...patch } : f))
    latest.current = { ...latest.current, cast: merge(latest.current.cast) }
    if (alive.current) {
      setCastState(merge)
      return
    }
    const w = working[slot]
    if (w) w.figures[id] = { ...w.figures[id], ...patch }
    const kept0 = recall(slot, owner)
    if (kept0 && !finished.current) remember(slot, owner, { ...kept0, cast: merge(kept0.cast) })
  }
  useEffect(() => {
    alive.current = true
    const going = working[slot]
    if (going) {
      setBusy(going.name)
      going.done.then(() => {
        if (!alive.current) return
        apply(going.changed)
        for (const [id, patch] of Object.entries(going.figures)) patchFigure(id, patch)
        setError(going.error)
        setBusy(null)
      })
    }
    if (init.project) void checkKept(init.project)
    // Eingefügt spricht der Sprecher des Projekts weiter: seine Karte ist vorgewählt, keine zweite mit anderer Stimme
    const voiceOver = inserting ? project?.characters?.find((c) => isNarrator(c.name)) : undefined
    if (project && voiceOver) {
      api.studioCards().then((rows) => {
        const own = rows.find((c) => c.project === project.id && c.id === voiceOver.id && c.voice)
        if (own && alive.current) setNarrator((v) => (JSON.stringify(v) === JSON.stringify(newVoice('calm_male')) ? newVoice('calm_male', own) : v))
      }).catch(() => { /* ohne Liste bleibt die Vorgabe */ })
    }
    return () => { alive.current = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])
  /** Eingaben zu einem schon angelegten Projekt: Gibt es das noch? Sind seine Szenen längst erzeugt (im Studio
   *  weitergemacht), beginnt der Assistent von vorn. */
  const checkKept = async (pid: string) => {
    try {
      const all = (await api.studioProjects()).map((x) => x.id)
      const there = all.includes(pid)
      if (!alive.current) return
      if (!there) {
        // Bilder und Aufnahmen lagen in seinem Ordner; Karten aus anderen Projekten und LoRAs bleiben
        const voiceless = (v: VoicePick) => newVoice(v.preset, v.card && all.includes(v.card.project) ? v.card : null)
        const cast0 = latest.current.cast.filter((f) => !f.card || all.includes(f.card.project))
          .map((f) => ({ ...f, ref: null, drafts: [], chosen: null, jobs: [], voice: voiceless(f.voice) }))
        apply({ project: null, made: NOTHING_MADE, board: [], cast: cast0.length ? cast0 : [newFigure()], narrator: voiceless(narrator), product: null,
          productMask: null, song: null, songInfo: null, songSep: null, step: init.step === 'path' ? 'path' : 'idea' })
        return
      }
      if (!init.board.length) return
      const p = await api.studioProject(pid)
      if (!alive.current) return
      if (!openScenes(p, init.board.map((b) => b.sceneId)).length) startOver(false)
      else if (project?.id !== pid) onOpenProject(pid)
    } catch {
      /* Server gerade nicht erreichbar: alles lassen, wie es ist */
    }
  }
  const [restored, setRestored] = useState(!!kept)
  /** Für „Eingaben zurückholen“ nach „Neu beginnen“ */
  const [before, setBefore] = useState<Entries | null>(null)
  const startOver = (undo = true) => {
    setBefore(undo ? latest.current : null)
    setRestored(false)
    setPicked({})
    setError(null)
    apply(blank())
  }
  const bringBack = () => {
    if (before) apply(before)
    setBefore(null)
  }

  const characterOn = path.character === 'required' || useCharacter
  /** Wie die Sätze klingen: Ohne Figur spricht niemand im Bild, dann liest sie ein Sprecher aus dem Off */
  const lineMode = path.lines === 'lipsync' && !characterOn ? 'narration' : path.lines
  /** Nimmt das gewählte Videomodell den Satz als Ton (die Lippen folgen ihm)? Sonst bleibt er auf der Spur „Stimme“ */
  const lipsOk = plan?.models.video?.lipsync !== false
  /** Gesicht aus einem Foto: die erste neue Figur ist die Person */
  const person = cast.find((f) => f.from === 'new') ?? null
  /** Wer mitspielt; ein noch leeres Formular zählt nicht */
  const figures = !characterOn || path.print ? [] : path.photo ? (person ? [person] : []) : cast.filter((f) => !blankFigure(f))
  /** Wer in der Szene zu sehen ist: angeklickt, sonst wen der Text nennt, sonst alle. Das Drehbuch nennt die Figuren beim
   *  Namen: Eine Einstellung ohne Namen zeigt dort die der Einstellung davor, wenn von „he“ oder „she“ die Rede ist, sonst
   *  niemanden (der verschneite Garten von oben) */
  const inScene = (s: SceneDraft, at = scenes.indexOf(s)): CastDraft[] => {
    if (path.photo) return figures
    if (s.seen) return figures.filter((f) => s.seen!.includes(f.id))
    const named = figures.filter((f) => mentions(`${s.action} ${s.speaker ?? ''}`, f.name))
    if (named.length) return named
    if (!path.scenario || !scenes.some((x) => x.ready && figures.some((f) => mentions(`${x.action} ${x.speaker ?? ''}`, f.name)))) return figures
    return at > 0 && /\b(he|she|him|her|his|they|them|their)\b/i.test(s.action) ? inScene(scenes[at - 1], at - 1) : []
  }
  /** Wer den Satz sagt: eine Figur, der Sprecher aus dem Off oder im Drehbuch jemand, der nicht in der Liste steht */
  const speakerOf = (s: SceneDraft): CastDraft | 'narrator' | 'other' => {
    if (lineMode !== 'lipsync' || s.who === 'narrator') return 'narrator'
    const chosen = figures.find((f) => f.id === s.who)
    if (chosen) return chosen
    const said = s.who === 'other' ? '' : (s.speaker ?? '').trim()
    if (said) {
      const f = figures.find((x) => canSpeak(x) && isSpeaker(said, x.name))
      if (f) return f
      if (/^(the\s+)?(narrator|voice[- ]?over|off[- ]?screen)/i.test(said)) return 'narrator'
      // Haben alle einen Namen und keiner passt, ist es jemand anderes („the old man“)
      if (figures.length && figures.every((x) => x.name.trim())) return 'other'
    }
    return s.who === 'other' ? 'other' : inScene(s).find(canSpeak) ?? 'narrator'
  }
  /** Wer etwas sagt, in der Reihenfolge des Films, mit Stimme und Sätzen */
  const speakers: Speaker[] = []
  if (path.lines !== 'none') {
    for (const s of scenes) {
      const line = s.line.trim()
      if (!line) continue
      const who = speakerOf(s)
      const f = typeof who === 'string' ? null : who
      const there = speakers.find((x) => x.key === (f?.id ?? 'narrator'))
      if (there) there.lines.push(line)
      else speakers.push({ key: f?.id ?? 'narrator', name: f ? f.name.trim() || t('Figur', 'Character') : t('Sprecher', 'Narrator'), voice: f ? f.voice : narrator, lines: [line], person: f })
    }
  }
  /** Bildausschnitt im Prompt: ohne Figur im Bild ohne Körperteile */
  const frame = (s: SceneDraft) => (inScene(s).some(canSpeak) ? FRAMINGS[s.framing].p : FRAMINGS[s.framing].n)
  const musicId: MusicId = musicPick ?? mood
  /** Spricht nur Chatterbox diese Sprache (Türkisch …)? Eine beschriebene Stimme kann es nicht */
  const builtInVoice = !!plan?.models.speech && !(plan.options?.speech ?? [plan.models.speech]).some((m) => m.family !== 'chatterbox')
  const musicPreset = MUSIC.find((x) => x.id === musicId) ?? MUSIC[0]
  const lines = path.lines === 'none' ? [] : scenes.map((s) => s.line.trim()).filter(Boolean)
  /** Szenen mit eigenem Startbild: bei einer durchgehenden Einstellung nur die erste, im Szenario jeder Schnitt */
  const startCount = (list: SceneDraft[]) => (path.chain ? 1 : list.filter((x, i) => !(x.cont && i > 0)).length)
  const startScenes = startCount(scenes)
  const maxScenes = path.scenario ? MAX_SHOTS : path.song ? 48 : MAX_SCENES
  /** Musikvideo: Schnittraster des Songs (ein Takt oder ein halber, 1 bis 2,2 s) */
  const grid = path.song && songInfo ? songInfo.grid_s : null
  const fit = (list: SceneDraft[]) => onGrid(list, grid)
  /** Songs beginnen selten genau auf einer Eins: Startet das Video mit dem Song, ist die erste Szene so viel länger,
   *  dann liegen alle Schnitte auf dem Raster */
  const songLead = grid && songInfo && songFrom === 0 ? Math.round((songInfo.first_downbeat_s % grid) * 1000) / 1000 : 0
  /** Länge einer Szene im Film: Im Musikvideo trägt die erste den Vorlauf bis zur ersten Eins */
  const lengthOf = (s: SceneDraft, i: number) => s.seconds + (path.song && i === 0 ? songLead : 0)
  /** Setzt sie die Szene davor fort (dann ohne eigenes Startbild)? */
  const continues = (s: SceneDraft, i: number) => (path.chain || s.cont) && i > 0
  const totalSeconds = scenes.reduce((n, s) => n + s.seconds, 0) + songLead
  const steps: StepId[] = ['path', 'idea', 'character', 'scenes', 'sound', 'models', 'create']
  const at = steps.indexOf(step)

  // Plan vom Server: Karte, Modelle, Größe, Zeiten; neu, sobald sich das Vorhaben ändert
  // „band“: spielt zum Song statt zu singen, rechnet mit längerem Vorlauf (nicht die erste Szene, vor ihr läuft noch nichts)
  const clipList = JSON.stringify(scenes.map((s, i) => ({ seconds: lengthOf(s, i), start: !continues(s, i), ...(path.song && i > 0 && !s.sing ? { band: true } : {}) })))
  // Solange nichts eingetragen ist, rechnet der Plan mit einer neuen Figur
  const planned = !characterOn || path.print ? [] : figures.length ? figures : cast.slice(0, 1)
  const openDrafts = path.photo ? 0 : planned.filter((f) => f.from === 'new' && !f.chosen && !f.drafts.length).length
  const castPlan = JSON.stringify(planned.map((f) => (f.card ? { card: { project: f.card.project, id: f.card.id } } : f.lora ? { lora: f.lora.id } : {})))
  const withRef = !!path.print || planned.some((f) => f.from === 'new' && !!f.ref)
  /** Eine Aufnahme spricht Chatterbox, außer ihr Akzent soll bleiben: Das kann nur Qwen3-TTS */
  const keepsAccents = canKeepAccent(models, lang)
  const byChatterbox = speakers.filter((x) => recorded(x.voice) && !(keepsAccents && keepsVoice(x.voice, lang)))
  const allRecorded = speakers.length > 0 && byChatterbox.length === speakers.length
  const planBody = useMemo(() => ({
    format: portrait ? 'portrait' : 'landscape', quality, clips: JSON.parse(clipList), ...(inserting ? { project_id: project!.id } : {}),
    character: openDrafts, character_ref: withRef, cast: characterOn || !!path.print, figures: JSON.parse(castPlan), recording: allRecorded,
    start_images: startScenes, video_seconds: totalSeconds, voice_lines: lines.length, music: music && !path.song, models: choice,
    language: lines.length ? lang : null,
    // Gesicht aus einem Foto: Die Clips laufen als Schleife, DFR gilt dort nie; der Plan rechnet dann mit Standard
    photo: !!path.photo,
  }), [portrait, quality, clipList, castPlan, openDrafts, withRef, allRecorded, characterOn, path.photo, path.print, path.song, startScenes, totalSeconds, lines.length, lang, music, choice])
  // Wofür der Plan gerechnet ist: Er kommt etwas nach jeder Änderung, die Hochrechnung braucht seine eigene Grundlage
  const planFor = useRef(planBody)
  useEffect(() => {
    let live = true
    api.studioWizardPlan(planBody).then((p) => {
      if (!live) return
      planFor.current = planBody
      setPlan(p)
    }).catch(() => {})
    return () => { live = false }
  }, [planBody, downloads?.finished])

  /** Aufgaben, die dieses Video braucht */
  /** Nur ein Teil der Stimmen kommt aus einer Aufnahme: Deren Sätze spricht nicht das Modell der Zeile (Name oder '') */
  const mixedVoices = !allRecorded && !choice.speech && lang !== 'auto' && plan?.models.speech?.family !== 'chatterbox' && byChatterbox.length > 0
    ? plan?.options?.speech?.find((m) => m.family === 'chatterbox' && m.installed)?.name ?? '' : ''
  const usedRoles: WizardRole[] = ['image', 'video', ...(lines.length ? ['speech' as const] : []), ...(music && !path.song ? ['music' as const] : [])]
  /** Gewählte Modelle dieser Aufgaben, die noch nicht geladen sind */
  const missing = (roles: WizardRole[]) => roles.map((r) => plan?.models[r]).filter((m): m is WizardModel => !!m && !m.installed)
  const gbText = (gb: number) => `${gb.toLocaleString(locale(), { maximumFractionDigits: 1 })} GB`

  /** Fehlende Modelle laden, wenn der Nutzer Ja sagt: der normale Download-Auftrag; ist er fertig, kommt der Plan neu */
  const fetchModels = (ids: string[]) => {
    for (const id of ids) {
      if (!downloads || downloads.active[id]) continue
      setLoadErrors(({ [id]: _old, ...rest }) => rest)
      downloads.start(id).catch((e) => setLoadErrors((x) => ({ ...x, [id]: String(e?.message ?? e) })))
    }
  }

  /** Rechenzeit für eine andere Szenenliste, hochgerechnet aus dem Plan des Servers: Startbilder je Szene, Videos und
   *  Export je Sekunde Film; Figur, Stimme und Musik bleiben gleich. Ohne Messung für ein gewähltes Modell: keine Zahl */
  const estimateFor = (list: SceneDraft[]): number | null => {
    if (!plan || plan.steps.some((x) => x.seconds == null)) return null
    const get = (key: string) => plan.steps.find((x) => x.key === key)?.seconds ?? 0
    const base = planFor.current
    const secs = list.reduce((n, s) => n + s.seconds, 0)
    const starts = startCount(list)
    return get('character') + get('voice') + get('music')
      + (base.start_images ? (get('start_images') / base.start_images) * starts : 0)
      + (base.video_seconds ? ((get('videos') + get('export')) / base.video_seconds) * secs : 0)
  }

  // Anzahl der Szenen: drei Vorschläge je Weg oder eine eigene Zahl
  const [ownCount, setOwnCount] = useState<string | null>(null)
  const [countNote, setCountNote] = useState<string | null>(null)
  /** Text der Szenen vor dem letzten Vorschlag und wie viele es schon gab (der nächste erzählt es anders) */
  const [outlineBefore, setOutlineBefore] = useState<SceneDraft[] | null>(null)
  const [outlineRuns, setOutlineRuns] = useState(0)
  const setCount = (n: number) => {
    const want = Math.max(1, Math.min(maxScenes, Math.round(n)))
    const next = fit(resizeScenes(scenes, want, path, characterOn))
    setScenes(next)
    setCountNote(next.length <= want ? null : path.chain
      ? t('Teile mit Text bleiben stehen; entferne sie einzeln mit ✕.', 'Parts with text stay; remove them one by one with ✕.')
      : t('Szenen mit Text bleiben stehen; entferne sie einzeln mit ✕.', 'Scenes with text stay; remove them one by one with ✕.'))
  }
  const countLabel = (n: number) => path.chain
    ? t(`${n} ${n === 1 ? 'Teil' : 'Teile'}`, `${n} ${n === 1 ? 'part' : 'parts'}`)
    : t(`${n} ${n === 1 ? 'Szene' : 'Szenen'}`, `${n} ${n === 1 ? 'scene' : 'scenes'}`)
  const COUNT_TAGS = [t('kurz', 'short'), t('empfohlen', 'recommended'), t('länger', 'longer')]

  /** Weg wechseln (seit 1.9.16 ohne Verlust): Der alte behält seine Szenen, bis man zurückkommt; der neue übernimmt beim
   *  ersten Mal, was schon geschrieben ist. Ein Klick auf den gewählten Weg ändert nichts. */
  const choosePath = (id: PathId) => {
    if (id === pathId) return
    const p = PATHS.find((x) => x.id === id)!
    const back = parked.current[id]
    const cast = back ? back.useCharacter : p.character !== 'optional'
    parked.current = { ...parked.current, [pathId]: { scenes, style, useCharacter, music, storyNote } }
    // Der gewählte Stil bleibt beim Wechsel, auch beim Zurückwechseln; nur wer keinen gewählt hat, bekommt den üblichen
    const picked = !path.photo && style !== path.style ? style : undefined
    apply({
      pathId: id, style: p.photo ? p.style : picked ?? back?.style ?? (hasLook ? '' : p.style), useCharacter: cast, storyNote: back?.storyNote ?? null,
      scenes: onGrid(back?.scenes ?? carry(scenes, path, p, cast), p.song && songInfo ? songInfo.grid_s : null),
      // Musikvideo: der Song ist die Musik, keine erzeugte dazu
      music: back?.music ?? !p.song,
      // Gesicht aus einem Foto: braucht eine Person, auch wenn bisher nur Karten oder LoRAs in der Liste stehen
      ...(p.photo && !person ? { cast: [...latest.current.cast, newFigure(latest.current.cast.length)] } : {}),
    })
    setCountNote(null)
  }

  /** Musikvideo: Song ins Projekt, Tempo und Raster messen, Gesang gleich im Hintergrund trennen (Begleitung für
   *  Szenen ohne Sänger; fehlt die Audio-Umgebung, bekommen sie keinen Song-Ton) */
  const uploadSong = (file?: File) => file && run('song', async () => {
    const pid = await ensureProject()
    const p = await api.studioProject(pid)
    const a = await api.upload(file, p.folder || undefined)
    put({ song: a, songInfo: null, songSep: null, songFrom: 0 })
    const info = await api.studioSongAnalyze(a.id)
    put({ songInfo: info, scenes: onGrid(latest.current.scenes, info.grid_s) })
    put({ songSep: await api.studioSongSeparate(a.id, pid).catch((e) => ({ status: 'error' as const, error: String(e?.message ?? e) })) })
  })

  // Gesangstrennung läuft: Stand alle 3 s
  useEffect(() => {
    if (!song || songSep?.status !== 'running') return
    const timer = window.setTimeout(() => { api.studioSongSeparation(song.id).then(setSongSep).catch(() => {}) }, 3000)
    return () => window.clearTimeout(timer)
  }, [song, songSep])

  /** Mit oder ohne Figur: Die Hinweise der Szenen passen sich an, Geschriebenes bleibt */
  const withCast = (on: boolean) => {
    setUseCharacter(on)
    setScenes((list) => {
      const tpl = path.scenes(list.length, on)
      return list.map((s, i) => ({ ...s, hint: tpl[i]?.hint ?? s.hint }))
    })
  }
  const addFigure = (f: CastDraft) => {
    // Das leere Formular vom Anfang weicht, sobald jemand dazukommt
    setCastState((list) => [...list.filter((x) => !blankFigure(x)), f])
    setOpenFigure(f.id)
  }
  const newOne = () => {
    const empty = cast.find(blankFigure)
    if (empty) setOpenFigure(empty.id)
    else addFigure(newFigure(cast.length))
  }
  const removeFigure = (id: string) => {
    const left = cast.filter((f) => f.id !== id)
    const list = left.length ? left : [newFigure()]
    setCastState(list)
    setOpenFigure(left.length ? null : list[0].id)
    setScenes((all) => all.map((s) => ({ ...s, ...(s.seen ? { seen: s.seen.filter((x) => x !== id) } : {}), ...(s.who === id ? { who: undefined } : {}) })))
  }
  const addCard = (c: StudioCardRow) => {
    // Ohne eigene Stimme die, die zu Geschlecht und Alter der Karte passt; steht dort nichts, der Reihe nach
    const fit = voiceFor(c.facts ?? {})
    addFigure(newFigure(cast.length, { from: 'card', name: c.name, look: c.description, facts: c.facts ?? {}, card: c,
      ...(c.voice ? { voice: newVoice('warm_female', c) } : fit ? { voice: newVoice(fit) } : {}) }))
  }
  const addLora = async (id: string) => {
    const x = await api.studioLoraFigure(id)
    addFigure(newFigure(cast.length, { from: 'lora', name: x.name, look: x.description, lora: { id, description: x.description } }))
  }
  const setVoice = (key: string, patch: (v: VoicePick) => Partial<VoicePick>) => {
    if (key === 'narrator') setNarrator((v) => ({ ...v, ...patch(v) }))
    else setCastState((list) => list.map((f) => (f.id === key ? { ...f, voice: { ...f.voice, ...patch(f.voice) } } : f)))
  }
  // Aufnahmen aus dem Verlauf erst, wenn es um den Ton geht
  useEffect(() => {
    if (step !== 'sound' || path.song) return
    // Eigene Stimmen stehen unter „Meine Stimmen“ (components/myVoices.tsx)
    api.assetPage({ media: 'audio', limit: 60, offset: 0 })
      .then((list) => setRecords(list.filter((a) => !a.meta?.recorded && (a.kind === 'upload' || a.meta?.speech)))).catch(() => {})
  }, [step, path.song])

  /** Szenario (seit 1.6.0): Die KI schreibt das Drehbuch (POST /api/studio/scenario/plan): Einstellungen von 3 bis 5 s
   *  mit Schnitt oder Anschluss, Bild-Prompt und Satz. Höchstens vier Anschlüsse hintereinander, dann ein Schnitt. */
  const makeStoryboard = () => run('storyboard', async () => {
    setStage(t('Die KI schreibt das Drehbuch (je Minute Film rund 1 bis 3 Minuten) …', 'The AI is writing the storyboard (about 1 to 3 minutes per minute of film) …'))
    try {
      // je Zeile eine Figur, „Name: Aussehen“
      const who = figures.map((f) => [f.name.trim(), [factWords(f.facts), f.look.trim().replace(/\s+/g, ' ')].filter(Boolean).join(', ')].filter(Boolean).join(': ')).filter(Boolean).join('\n')
      const r = await api.studioScenarioPlan({ scenario: idea, seconds: targetSeconds, character: who,
        // Die Stimmung heißt „Licht und Musik“, das Licht kam im Drehbuch aber nie an
        style: [filmText, `Light, unless the scenario names another: ${MOODS[mood].light}`].filter(Boolean).join(' ') })
      const shots = r.shots.map((x) => ({
        framing: 'medium' as FramingId, action: x.prompt, line: x.line, seconds: x.seconds, hint: '', cont: x.continues,
        ready: !r.fallback, speaker: x.speaker, reanchor: !!x.reanchor,
      }))
      const cuts = r.shots.filter((x, i) => !(x.continues && i > 0)).length
      put({ scenes: shots, storyNote: r.fallback
        ? t('Die KI lieferte kein lesbares Drehbuch; die Sätze sind gleichmäßig verteilt. Bitte jede Einstellung prüfen.', 'The AI did not return a readable storyboard; the sentences are spread evenly. Please check every shot.')
        : t(`${r.shots.length} Einstellungen, ${r.seconds} s, ${cuts} mit eigenem Startbild, der Rest schließt an. Alles lässt sich unten ändern.`,
          `${r.shots.length} shots, ${r.seconds} s, ${cuts} with their own start image, the rest continue. Everything can be changed below.`) })
    } finally {
      setStage(null)
    }
  })

  /** Szenen vorschlagen (seit 1.12.1): Die KI schreibt aus der Idee, was in jeder Szene zu sehen ist und gesagt wird; bis
   *  dahin standen auf allen Wegen außer dem Szenario nur Hinweise in leeren Feldern */
  const suggestScenes = () => run('outline', async () => {
    setStage(t('Die KI denkt sich etwas aus, das dauert ein paar Sekunden …', 'The AI is thinking something up, this takes a few seconds …'))
    const old = latest.current.scenes
    const who = figures.map((f) => [f.name.trim(), [factWords(f.facts), f.look.trim().replace(/\s+/g, ' ')].filter(Boolean).join(', ')].filter(Boolean).join(': ')).filter(Boolean).join('\n')
    const r = await api.studioWizardScenes({
      idea, place, mood: MOODS[mood].label, lines: lineMode, chain: path.chain, people: who, again: outlineRuns,
      scenes: old.map((s) => ({ framing: s.framing, seconds: s.seconds, hint: s.sing ? `${s.hint} Someone sings here, the face large in the picture.` : s.hint })),
      note: path.print ? `The product (${productName.trim() || 'see the idea'}) is seen in every scene, its label turned to the camera; it moves only slowly.`
        : path.photo ? 'The face of the person is clearly visible in every scene.' : path.song ? 'It is a music video: everything moves with the music.' : '',
    })
    put({ scenes: old.map((s, i) => {
      const x = r.scenes[i]
      if (!x) return s
      // Wer singt oder spricht, braucht ein großes Gesicht: dort bleibt der Ausschnitt des Weges oder wird mindestens halbnah
      const face = s.sing || !!path.photo || path.character === 'required'
      const framing = face ? s.framing : lineMode === 'lipsync' && x.line && !['medium', 'close'].includes(x.framing) ? 'medium' : x.framing as FramingId
      return { ...s, framing, action: x.action, line: path.lines === 'none' ? s.line : x.line, speaker: x.speaker || undefined, ready: false, seen: undefined, who: undefined }
    }) })
    setOutlineBefore(old.some(filled) ? old : null)
    setOutlineRuns((n) => n + 1)
  })

  /** Name aus dem ersten Satzteil der Idee (bis . ! ? : ;), lange Namen an einer Wortgrenze gekürzt; sonst
   *  wurde aus „Somi is in a really good mood today: the sun is …“ ein mitten im Satz abgeschnittener Name */
  const projectName = () => {
    let name = idea.split(/[.!?:;\n]/)[0].trim() || figures[0]?.name.trim() || t('Mein Video', 'My video')
    if (name.length > 48) name = name.slice(0, 48).replace(/[\s,]+\S*$/, '')
    return name
  }

  /** Projekt erst beim ersten Rechenschritt anlegen: das offene, wenn es leer ist, sonst ein neues */
  const ensureProject = async (): Promise<string> => {
    if (latest.current.project) {
      if (project?.id !== latest.current.project) onOpenProject(latest.current.project)
      return latest.current.project
    }
    const [w, h] = portrait ? [1080, 1920] : [1920, 1080]
    let id: string
    if (inserting && project) {
      id = project.id  // an der Stelle des Rechtsklicks: Name, Format und Qualität des Projekts bleiben
    } else if (project && project.scenes.length === 0 && project.clips.length === 0) {
      id = project.id
      await api.studioCommand(id, 'project.update', { name: projectName(), width: w, height: h })
    } else {
      id = (await api.studioCreate(projectName(), w, h)).id
    }
    put({ project: id })
    onOpenProject(id)
    return id
  }

  const cmd = async (pid: string, command: string, params: Record<string, unknown>) =>
    (await api.studioCommand(pid, command, params)).result

  const run = async (name: string, fn: () => Promise<void>) => {
    setBusy(name)
    setError(null)
    const w: Working = { name, changed: {}, figures: {}, error: null, done: Promise.resolve() }
    working[slot] = w
    w.done = fn().catch((e: any) => { w.error = String(e?.message ?? e) })
    await w.done
    if (working[slot] === w) delete working[slot]
    setStage(null)
    setError(w.error)
    setBusy(null)
  }

  /** Ordner des Projekts; legt es dafür an, wenn es noch keins gibt */
  const projectFolder = async () => (await api.studioProject(await ensureProject())).folder || undefined
  const uploadRef = (f: CastDraft, file?: File) => file && run('upload', async () => {
    const a = await api.upload(file, await projectFolder())
    patchFigure(f.id, { ref: a, ...(f.chosen && f.chosen === f.ref?.id ? { chosen: null } : {}) })
  })

  /** Produktfoto (Packshot) ins Projekt: Vorlage der Startbilder und des echten Drucks */
  const uploadProduct = (file?: File) => file && run('product', async () => {
    const pid = await ensureProject()
    const p = await api.studioProject(pid)
    put({ product: await api.upload(file, p.folder || undefined), productMask: null })
  })

  const makeDrafts = (f: CastDraft) => run('drafts', async () => {
    const pid = await ensureProject()
    // Seit 1.9.16 der Prompt der Charakterkarten: Aus einem Foto wird die Figur im Stil neu gezeichnet und bleibt
    // erkennbar (vorher „based on the first image“, dabei blieb FLUX 3 beim Foto)
    const [en] = await toEnglish([f.look])
    // '' = wie das Projekt, in das eingefügt wird: dessen Kachel und Worte
    const look0 = style || !inserting ? { style } : { style: project?.settings.style ?? '', style_text: project?.settings.style_text ?? '' }
    const { prompt } = await api.castDraftPrompt({ facts: f.facts, description: dot(en) || (f.ref ? '' : f.name.trim()), ...look0, photo: !!f.ref })
    const jobs = await Promise.all([0, 1].map(() => api.generateImage({
      prompt, model_id: plan?.models.image?.id ?? null, width: 896, height: 1152, batch_size: 2,
      reference_asset_ids: f.ref ? [f.ref.id] : [], upsample_prompt: false, project_id: pid,
    })))
    patchFigure(f.id, { jobs: jobs.map((j) => j.id) })
  })
  // Entwürfe einsammeln, je Figur für sich und auch nach dem Neuladen der Seite: Die nächste Figur lässt sich so lange schon
  // beschreiben. Scheitert ein Auftrag, zählen die übrigen
  const collecting = useRef(new Set<string>())
  const drawing = cast.filter((f) => f.jobs.length).map((f) => f.jobs[0]).join(' ')
  useEffect(() => {
    for (const f of latest.current.cast) {
      const key = f.jobs[0]
      if (!key || collecting.current.has(key)) continue
      collecting.current.add(key)
      void Promise.allSettled(f.jobs.map(waitJob)).then((all) => {
        if (!alive.current) return // geschlossen: Beim nächsten Öffnen holt er sie
        const out = all.flatMap((r) => (r.status === 'fulfilled' ? r.value : []))
        patchFigure(f.id, { jobs: [], ...(out.length ? { drafts: out, chosen: out[0].id } : {}) })
        const failed = all.find((r) => r.status === 'rejected') as PromiseRejectedResult | undefined
        if (failed && !out.length) setError(String(failed.reason?.message ?? failed.reason))
      })
    }
  }, [drawing])

  /** Stimme eines Sprechers für seine Karte; en = seine Beschreibung auf Englisch */
  const voiceFields = (v: VoicePick, en: string, family?: string): Record<string, unknown> => {
    const none = { voice: '', voice_from: null, voice_asset_id: null, voice_text: '' }
    if (v.kind === 'card') return v.card ? { voice_card: { project: v.card.project, id: v.card.id } } : none
    if ((v.kind === 'recording' || v.kind === 'record') && v.asset) return { ...none, voice_asset_id: v.asset.id, voice_text: v.said.trim(), accent: v.accent ?? 'keep' }
    const sample = v.samples.find((x) => x.id === v.chosen)
    if (sample) return { ...none, voice_asset_id: sample.id, voice_text: sample.text }
    // Chatterbox kann keine Stimme nach Beschreibung, es spricht dann mit seiner eingebauten
    return { ...none, voice: family === 'chatterbox' ? '' : v.kind === 'describe' && v.text.trim() ? dot(en) : VOICES[v.preset].p }
  }
  /** „Probe anhören“: der erste Satz in der gewählten Stimme */
  const speakSample = async (x: Speaker): Promise<VoiceSample> => {
    const pid = await ensureProject()
    const v = x.voice
    const [en] = v.kind === 'describe' ? await toEnglish([v.text]) : ['']
    const own = v.kind === 'recording' || v.kind === 'record' ? { id: v.asset?.id, text: v.said.trim(), accent: v.accent }
      : v.kind === 'card' ? { id: v.card?.voice_asset_id, text: v.card?.voice_text ?? '', accent: v.card?.accent } : null
    const model = plan?.models.speech
    const job = await api.generateSpeech({
      text: x.lines[0], language: lang, project_id: pid, takes: 1,
      // Eine echte Aufnahme spricht das Modell, das sie am treuesten trifft; der Server wählt es
      ...(own?.id ? { voice_asset_id: own.id, voice_text: own.text, accent: own.accent ?? 'keep', model_id: choice.speech ?? null }
        : { voice: String(voiceFields(v, en, model?.family).voice ?? ''), model_id: model?.id ?? null }),
    })
    const [a] = await waitJob(job.id)
    if (!a) throw new Error(t('Es kam keine Probe zurück.', 'No sample came back.'))
    return { id: a.id, url: a.url, text: x.lines[0] }
  }

  /** Texte für die Prompts, schon ins Englische übertragen (toEnglish) */
  interface Tx { idea: string; place: string; looks: Map<string, string>; product: string; actions: string[] }
  const dot = (x: string) => x.trim().replace(/[ .]+$/, '')
  /** Eigene Sätze im Video-Prompt groß beginnen („Wide shot. A dark empty stage …“ statt „… a dark …“) */
  const cap = (x: string) => (x ? x[0].toUpperCase() + x.slice(1) : x)

  /** Startbild einer Szene: Bild-Prompt und Vorlagen. Genau eine neue Figur kommt mit ihrem Entwurf als Vorlage, wie bisher;
   *  mehrere, Karten und LoRAs setzt der Server vor den Text (cast). Der Stil steht nicht in den Prompts: Das Projekt trägt
   *  ihn (eingefügte Szenen selbst), der Server setzt ihn davor. */
  const startOwn = (s: SceneDraft, i: number, tx: Tx): { prompt: string; reference_asset_ids: string[]; cast?: boolean } => {
    const action = dot(tx.actions[i] || tx.idea)
    const setting = dot(tx.place) ? ` Setting: ${dot(tx.place)}.` : ''
    // „Cinematic film still“ gab FLUX 3 schwarze Balken oben und unten (gemessen 14.11. ohne Figur, gleiche Seeds:
    // 4 von 12 Startbildern, mit diesem Satz 0 von 12; 21.11. ruhigerer Prompt: 1 von 6, mit Satz 0 von 6). Der Satz
    // gehört zum Prompt: Aufbau und Motiv bleiben meist, Einzelheiten wie einzelne Häuser können sich ändern
    // (Vergleichsbild docs/images/wizard-full-frame.jpg: gleicher Seed, dieselbe Häuserzeile)
    const full = photographed ? ' The picture fills the whole frame from edge to edge.' : ''
    if (path.print) {
      // Das Produktfoto ist die erste Referenz: Form, Farben und Etikett wie dort; der Druck kommt nach dem Video echt
      const what = dot(tx.product) ? `the product (${dot(tx.product)})` : 'the product'
      return { reference_asset_ids: product ? [product.id] : [],
        prompt: `${cap(what)} from the first image with exactly the same shape, colors and label, large in the frame, the label facing the camera. ${FRAMINGS[s.framing].n}: ${action}.${setting} ${lightOf(mood, tx.place, action)}${full}` }
    }
    if (path.photo) {
      // wie „Person aus einem Foto“ im Reiter Generieren (gemessen 24.10.: Gesicht gehalten), dazu Ausschnitt und Ort
      return { reference_asset_ids: person?.ref ? [person.ref.id] : [],
        prompt: `The person from the first image, with exactly the same face, eyes, nose, mouth and hair color: ${dot(tx.looks.get(person?.id ?? '') ?? '')}. ${frame(s)}: ${action}, the face clearly visible.${setting} ${lightOf(mood, tx.place, action)}${full}` }
    }
    const seen = inScene(s)
    const one = seen.length === 1 && seen[0].from === 'new' && seen[0].chosen ? seen[0] : null
    const char = one ? `The character is ${one.name.trim() || 'the character'} from the first image: the same face, the same body and the same clothes, in the same style. ` : ''
    const refs = { reference_asset_ids: one ? [one.chosen!] : [], ...(seen.length && !one ? { cast: true } : {}) }
    // Drehbuch: Ausschnitt, Ort und Licht stehen schon im Bild-Prompt
    if (path.scenario) return { ...refs, prompt: `${char}${cap(action)}.${full}` }
    // Musikvideo: wer singt, mit offenem Mund und großen, offenen Augen (Augen sind das Erste, was zerfällt)
    const singing = path.song && s.sing ? ', singing with an open mouth, the eyes open and clearly visible' : ''
    return { ...refs, prompt: `${char}${frame(s)}: ${action}${singing}.${setting} ${lightOf(mood, tx.place, action)}${full}` }
  }

  /** Wer spricht, im Video-Prompt: beim Namen; sind mehrere im Bild, mit einem Merkmal, sonst weiß das Videomodell nicht, wessen
   *  Mund sich bewegt */
  const called = (f: CastDraft, tx: Tx, among: number): string => {
    const name = f.name.trim()
    const mark = among > 1 ? dot((tx.looks.get(f.id) ?? '').split(/[,.;\n]/)[0]) : ''
    const short = mark && mark.split(/\s+/).length <= 14 ? mark[0].toLowerCase() + mark.slice(1) : ''
    return name ? (short ? `${name}, ${short},` : name) : cap(short) || 'The character'
  }

  /** Bewegung ausschreiben, bevor die Clips entstehen (seit 1.12.1): Der Textschreiber sieht das gewählte Startbild und nennt nur,
   *  was sich wie bewegt. Gemessen mit LTX-2.5, gleiches Startbild, gleicher Seed: Mit dem kurzen Text blieb der Schmetterling
   *  auf dem Buch liegen (0,13 bis 0,28 px je Bild), mit dem ausgeschriebenen flog er auf (1,48). Nicht, wo die Figur spricht
   *  (ihr Satz steht wörtlich im Text), und nicht bei Produkt, Musikvideo, Drehbuch und Foto, die haben eigene, gemessene Texte. */
  const writeOut = async (pid: string, ids: string[]) => {
    if (path.print || path.song || path.scenario || path.photo) return
    const p = await api.studioProject(pid)
    const list = p.scenes.filter((x) => ids.includes(x.id) && x.lane === 'video' && x.params?.image_asset_id && !x.chain_from && !x.params.audio_from
      && x.prompt.includes(STEADY) && models.find((m) => m.id === x.model_id)?.family === 'ltx25')
    for (const [k, x] of list.entries()) {
      setStage(t(`Bewegung für Szene ${k + 1} von ${list.length} wird ausgeschrieben …`, `Writing out the motion of scene ${k + 1} of ${list.length} …`))
      try {
        const r = await api.expandPrompt({
          prompt: x.prompt, target: 'video_start', ...expandSize(p.settings.width, p.settings.height),
          style: styleLead(styles, p.settings, x.params.style, 'video'), reference_asset_ids: [x.params.image_asset_id],
        })
        // Was zu hören ist, steht am Ende des kurzen Texts und bleibt, sonst spräche der Clip womöglich dazwischen
        const motion = r.expanded.trim()
        if (motion) await cmd(pid, 'scene.update', { id: x.id, prompt: `${motion}${x.prompt.slice(x.prompt.indexOf(STEADY) + STEADY.length)}` })
      } catch {
        break  // kein Textmodell geladen, oder es klappt gerade nicht: Dann gelten die kurzen Texte
      }
    }
    setStage(null)
  }

  /** lips: Das Videomodell nimmt den Satz als Ton, die Figur spricht ihn im Bild */
  const videoPrompt = (s: SceneDraft, i: number, tx: Tx, lips: boolean) => {
    if (path.print) {
      // Etikett zur Kamera, nichts davor, langsame Bewegung: sonst findet die Verfolgung den Druck nicht
      return [`${FRAMINGS[s.framing].n}.`, dot(tx.place) ? `${cap(dot(tx.place))}.` : '', lightOf(mood, tx.place, tx.actions[i] || tx.idea),
        `${cap(dot(tx.actions[i] || tx.idea))}.`, 'The product label stays turned towards the camera and nothing covers it.',
        'The camera moves slowly and smoothly.', 'Natural sounds of the scene.'].filter(Boolean).join(' ')
    }
    const people = inScene(s).filter(canSpeak)
    const line = s.line.trim()
    const who = line ? speakerOf(s) : 'narrator'
    const name = who === 'narrator' ? '' : who === 'other' ? cap((s.speaker || '').trim()) || 'Someone' : called(who, tx, people.length)
    const only = typeof who !== 'string' && people.length > 1 ? ` Only ${who.name.trim() || 'this character'} speaks, the others listen.` : ''
    if (path.scenario) {
      // Drehbuch: Ausschnitt, Ort, Licht, Kamera und Geräusche stehen im Bild-Prompt; der Satz folgt mit Sprecher
      const says = name && lips ? ` ${name} says: "${line}"${only}` : ''
      const quiet = lineMode !== 'none' && !!line && !says ? ' No speech.' : ''
      return `${cap(dot(tx.actions[i] || tx.idea))}.${says}${quiet}`
    }
    if (path.song) {
      // Musikvideo: wer singt, singt mit vollem Einsatz, Augen offen mit Blick in die Kamera, die Kamera ruhig am Gesicht
      // (A/B im Music Clip, gleicher Seed: ohne Wackeln und mit genanntem Blick blieben die Augen in 7 von 7 Nahaufnahmen
      // klar, mit Wackeln verschwammen sie). Wer spielt oder tanzt: kleine, gleichmäßige Bewegungen im Takt und eine
      // stille Kamera; mit fahrender Kamera und „alles in Bewegung“ zerflossen Kochlöffel, Deckel und Besen
      // (28.12.2026). Weite Szenen ohne Figur: Kamerafahrt im Takt, alles schon in Bewegung (LTX steht nach dem
      // Startbild sonst kurz still). Der Ton kommt aus dem Song (song_sync)
      const close = inScene(s).length > 0 || s.framing !== 'wide'
      const singer = people[0]?.name.trim() || (people.length ? 'The character' : 'The singer')
      const singLine = s.sing ? ` ${cap(singer)} sings the song with full voice, the lips following every word, the eyes wide open and looking straight into the camera.` : ''
      return [`${frame(s)}.`, dot(tx.place) ? `${cap(dot(tx.place))}.` : '', lightOf(mood, tx.place, tx.actions[i] || tx.idea),
        `${cap(dot(tx.actions[i] || tx.idea))}.${singLine}`,
        s.sing ? 'The camera stays close on the face and holds steady, so the face stays the same size in the same place.'
          : close ? 'The movements are small and even and land on the beat of the music. The camera holds steady.'
            : 'The camera moves with the rhythm of the music. Everything is already in motion in the first frame.',
        'The music plays loud.'].filter(Boolean).join(' ')
    }
    // Allein im Bild spricht sie in die Kamera, zu mehreren miteinander
    const speaks = name && lips ? ` ${name} ${people.length > 1 ? '' : 'looks into the camera and '}says: "${line}"${only}` : ''
    // Ein Satz ohne Lippen (Sprecher aus dem Off, Videomodell ohne Satz als Ton): Das Video bleibt leise, sonst spräche
    // es womöglich selbst etwas dazu
    const quiet = path.lines === 'narration' || (lineMode !== 'none' && !!line && !speaks)
    const sound = quiet ? 'Quiet ambient sound, no speech.' : speaks ? '' : 'Natural sounds of the scene.'
    return [`${frame(s)}.`, dot(tx.place) ? `${cap(dot(tx.place))}.` : '', lightOf(mood, tx.place, tx.actions[i] || tx.idea),
      `${cap(dot(tx.actions[i] || tx.idea))}.${speaks}`, STEADY, sound].filter(Boolean).join(' ')
  }

  /** Projekt füllen: Figur, Szenen, Sätze, Musik; dann die Startbilder anstoßen */
  const build = () => run('build', async () => {
    const pid = await ensureProject()
    const old = latest.current.made
    if (old.scenes.length || old.characters.length || old.clips.length) {
      const was = await api.studioProject(pid)
      const still = (ids: string[], list: { id: string }[]) => ids.filter((id) => list.some((x) => x.id === id))
      const clips = still(old.clips, was.clips)
      const commands = [
        ...still(old.scenes, was.scenes).map((id) => ({ command: 'scene.delete', params: { id } })),
        ...still(old.characters, was.characters ?? []).map((id) => ({ command: 'character.delete', params: { id } })),
        ...(clips.length ? [{ command: 'clip.delete', params: { ids: clips } }] : []),
      ]
      if (commands.length) await cmd(pid, 'batch', { commands })
    }
    put({ made: NOTHING_MADE })
    // Jedes Stück gleich merken: Bricht es ab oder lädt jemand die Seite neu, räumt der nächste Versuch es zuerst weg
    const note = (kind: keyof Made, id?: string | null) => {
      const m = latest.current.made
      if (id) put({ made: { ...m, [kind]: [...m[kind], id] } })
    }
    setStage(t('Texte werden ins Englische übertragen …', 'Translating the texts into English …'))
    // Der Musik-Prompt nur, wenn er nicht englisch aussieht (die Vorschläge sind englisch und bleiben wörtlich)
    const ownMusic = musicText?.trim() ?? ''
    const musicIn = ownMusic && NON_EN.test(ownMusic) ? ownMusic : ''
    // Was eine LoRA oder Karte über sich selbst weiß, ist schon englisch
    const given = (f: CastDraft) => f.from === 'card' || (f.from === 'lora' && f.look === f.lora?.description)
    const en = await toEnglish([idea, path.scenario ? '' : place, musicIn, path.print ? productName : '',
      ...figures.map((f) => (given(f) ? '' : f.look)), ...speakers.map((x) => (x.voice.kind === 'describe' ? x.voice.text : '')),
      ...scenes.map((s) => (s.ready ? '' : s.action))])
    const from = 4 + figures.length + speakers.length
    const tx: Tx = { idea: en[0], place: en[1], product: en[3], looks: new Map(figures.map((f, k) => [f.id, given(f) ? f.look : en[4 + k]])),
      actions: scenes.map((s, i) => (s.ready ? s.action : en[from + i])) }
    // Geschlecht und Alter gehören zum Aussehen; den Satz daraus macht der Server wie bei jeder Karte
    for (const f of figures) {
      if (f.from === 'new' && Object.keys(f.facts).length) {
        tx.looks.set(f.id, (await api.castDraftPrompt({ facts: f.facts, description: dot(tx.looks.get(f.id) ?? '') })).looks)
      }
    }
    const musicPrompt = musicIn ? en[2] : ownMusic || musicPreset.p
    setStage(t('Szenen werden angelegt …', 'Setting up the scenes …'))
    const p = plan ?? (await api.studioWizardPlan(planBody))
    const [w, h] = portrait ? [1080, 1920] : [1920, 1080]
    if (!inserting) await cmd(pid, 'project.update', { name: projectName(), width: w, height: h, video_quality: p.quality, style })
    // Eingefügt gilt der Stil des Projekts; weicht die Wahl davon ab, tragen ihn die Szenen und die Karte selbst
    const ownStyle = inserting && !!style && (project?.settings.style ?? '') !== style
    // Karten mit Bild und Beschreibung (seit 1.9.16; vorher nur Name und Stimme): Startbilder, die später im Studio
    // entstehen, zeigen sonst eine fremde Figur. Figur im Assistenten → Karte im Projekt
    const cards = new Map<string, string>()
    const voiceOf = (key: string) => {
      const k = speakers.findIndex((x) => x.key === key)
      return k < 0 ? null : { ...voiceFields(speakers[k].voice, en[4 + figures.length + k], p.models.speech?.family), language: lang }
    }
    for (const f of figures) {
      const voice = voiceOf(f.id)
      if (f.card && f.card.project === pid) {
        // schon in diesem Projekt: sie selbst, keine Kopie; ihre eigene Stimme bleibt
        cards.set(f.id, f.card.id)
        if (voice && !f.card.voice) await cmd(pid, 'character.update', { id: f.card.id, ...voice })
        continue
      }
      const name = f.name.trim() || t('Figur', 'Character')
      // Die Karte trägt Angaben und Beschreibung getrennt, beides lässt sich dort ändern
      const looks = dot(f.from === 'new' ? en[4 + figures.indexOf(f)] : tx.looks.get(f.id) ?? '')
      const r = await cmd(pid, 'character.add', {
        ...(f.card ? { from_card: { project: f.card.project, id: f.card.id }, name }
          : f.lora ? { from_lora: f.lora.id, name, description: looks }
            // das echte Foto ist auch die Vorlage fürs Nachrechnen des Gesichts und für neue Bilder der Karte
            : { name, kind: 'person', facts: f.facts, description: looks, ...(f.ref ? { refs: [f.ref.id] } : {}), ...(ownStyle ? { style_id: style } : {}) }),
        ...(voice ?? {}),
      })
      if (!r?.id) continue
      note('characters', r.id)
      cards.set(f.id, r.id)
      const picture = path.photo ? f.ref?.id : f.from === 'new' ? f.chosen : null
      if (picture) await cmd(pid, 'character.image', { id: r.id, asset_id: picture, role: 'main' })
    }
    const offVoice = voiceOf('narrator')
    // Die Stimme einer Karte dieses Projekts: sie selbst spricht, wenn ihre Sprache passt
    const offCard = narrator.kind === 'card' && narrator.card?.project === pid ? project?.characters?.find((c) => c.id === narrator.card!.id) : undefined
    if (offVoice && offCard && [offCard.language || 'auto', 'auto'].includes(lang)) {
      cards.set('narrator', offCard.id)
    } else if (offVoice) {
      const r = await cmd(pid, 'character.add', { name: t('Sprecher', 'Narrator'), ...offVoice })
      if (r?.id) {
        note('characters', r.id)
        cards.set('narrator', r.id)
      }
    }
    let productCard: string[] = []
    if (path.print && product) {
      const r = await cmd(pid, 'character.add', { name: productName.trim() || t('Produkt', 'Product'), kind: 'prop', description: dot(tx.product), refs: [product.id] })
      if (r?.id) {
        note('characters', r.id)
        await cmd(pid, 'character.image', { id: r.id, asset_id: product.id, role: 'main' })
        productCard = [r.id]
      }
    }
    // Was das gewählte Videomodell nicht kann, wird nicht verlangt (sonst bricht die Szene mit einer Meldung ab)
    const lips = p.models.video?.lipsync !== false
    const loop = path.photo && p.models.video?.loop !== false
    // Eingefügt gilt die Qualität des Projekts; weicht die Wahl hier davon ab, steht sie an jeder Szene
    const ownQuality = inserting && project && project.settings.video_quality !== p.quality ? { quality: p.refine ? 'refine' : p.quality } : {}
    // MiniMax H3 (seit 1.9.12 wählbar) neigt zu Zeitlupe; Tempo im Prompt hob die Bewegung um 30–55 % (minimax.TEMPO_HINT).
    // Nicht beim Produkt mit echtem Druck, dort bleibt die Bewegung absichtlich langsam
    const pace = (p.models.video?.family ?? '').startsWith('minimax') && !path.print ? ' Every movement happens at full real-time speed.' : ''
    const ids: string[] = []
    let start = inserting ? Math.max(0, insertAt ?? 0) : 0
    /** erster Satz je Sprecher: Er gibt die Stimme vor */
    const firstLine = new Map<string, string>()
    // Musikvideo: Song auf A1 (der Schnitt spielt ihn, die Clips liegen stumm darüber), Effekte unter der Musik
    const backingOk = songSep?.status === 'done' || songSep?.status === 'running'
    if (path.song && song) {
      if (!inserting) await cmd(pid, 'project.update', { music_first: true })
      const room = Math.max(1, (songInfo?.duration_s ?? totalSeconds + 1) - songFrom)
      const c = await cmd(pid, 'clip.add', { track: 'A1', asset_id: song.id, start_s: start, in_s: songFrom,
        duration_s: Math.min(totalSeconds + 0.5, room) })
      note('clips', c?.id)
    }
    for (const [i, s] of scenes.entries()) {
      // Musikvideo: die erste Szene trägt den Vorlauf bis zur ersten Eins, danach liegt jeder Schnitt auf dem Raster
      const seconds = lengthOf(s, i)
      const r = await cmd(pid, 'scene.add', {
        lane: 'video', kind: 'video', model_id: p.models.video?.id ?? null,
        title: path.scenario ? `${i + 1}${s.cont && i > 0 ? ' ↪' : ''}` : path.song ? `${i + 1} ${s.sing ? '♪ ' : ''}${FRAMINGS[s.framing].label}` : `${i + 1} ${FRAMINGS[s.framing].label}`,
        prompt: videoPrompt(s, i, tx, lips) + pace, start_s: start, duration_s: seconds,
        params: {
          characters: path.print ? productCard : inScene(s).flatMap((f) => cards.get(f.id) ?? []), ...(loop ? { loop: true } : {}), ...ownQuality, ...(ownStyle ? { style } : {}),
          // Musikvideo: wer singt, bekommt den Song (die Lippen folgen ihm), die übrigen nur die Begleitung
          ...(path.song && song && lips ? { song_sync: s.sing ? true : backingOk ? 'backing' : false } : {}),
          // Produkt mit echtem Druck: nach jedem fertigen Clip von selbst wiederherstellen (studio.py, print_auto)
          ...(path.print && product ? { print_auto: true, print_ref_asset_id: product.id, print_mask_asset_id: productMask } : {}),
        },
        chain_from: continues(s, i) ? ids[i - 1] : null,
      })
      ids.push(r.id)
      note('scenes', r.id)
      if (path.lines !== 'none' && s.line.trim()) {
        const words = s.line.trim().split(/\s+/).length
        const who = speakerOf(s)
        const x = speakers.find((y) => y.key === (typeof who === 'string' ? 'narrator' : who.id))!
        const card = cards.get(x.key)
        const v = await cmd(pid, 'scene.add', {
          // Eine echte Aufnahme spricht das Modell, das sie am treuesten trifft (der Server wählt es)
          lane: 'voice', model_id: recorded(x.voice) ? choice.speech ?? null : p.models.speech?.id ?? null, title: t(`Satz ${i + 1}`, `Line ${i + 1}`),
          prompt: s.line.trim(), start_s: start + (who === 'narrator' ? 0.3 : 0.2),
          duration_s: Math.min(s.seconds, 0.6 + words / 2.4), params: card ? { character: card } : {},
        })
        note('scenes', v.id)
        if (who !== 'narrator' && lips) await cmd(pid, 'scene.update', { id: r.id, params: { audio_from: v.id } })
        if (!firstLine.has(x.key)) firstLine.set(x.key, v.id)
      }
      start += seconds
    }
    // Alle Sätze eines Sprechers in derselben Stimme: Ist sie nur beschrieben, gibt der erste sie vor (dieselbe
    // Beschreibung klingt je Seed anders); eine Aufnahme oder eine gewählte Probe steht schon an der Karte
    for (const x of speakers) {
      const card = cards.get(x.key)
      const theirs = x.person?.card?.project === pid && x.person.card.voice
      if (card && x.lines.length > 1 && !voiceFixed(x.voice) && !theirs) await cmd(pid, 'character.update', { id: card, voice_from: firstLine.get(x.key) })
    }
    if (music && !path.song) {
      const m = await cmd(pid, 'scene.add', {
        lane: 'music', model_id: p.models.music?.id ?? null, title: t('Musik', 'Music'),
        prompt: musicPrompt, start_s: inserting ? Math.max(0, insertAt ?? 0) : 0, duration_s: totalSeconds + 0.5,
      })
      note('scenes', m?.id)
    }
    // Startbilder: je Szene zwei zum Auswählen (bei einer durchgehenden Einstellung nur für den Anfang). Seit 1.9.16 über
    // das Studio: Es gibt das Aussehen des Projekts dazu und setzt das bessere Bild auch ohne offenes Fenster ein.
    const items: BoardItem[] = scenes.map((s, i) => ({
      sceneId: ids[i],
      own: continues(s, i) ? null : {
        ...startOwn(s, i, tx),
        // Hält kein Bildmodell alle Figuren zugleich, nimmt jede Szene das, das zu ihren passt (der Server wählt es)
        ...(p.models.image && (p.figures_held !== false || choice.image) ? { model_id: p.models.image.id } : {}),
        // eingefügt im Format des Projekts, das auch quadratisch sein kann
        ...(inserting ? {} : { width: p.width, height: p.height }), upsample_prompt: false,
      },
    }))
    const jobs: Record<string, string> = {}
    for (const it of items) if (it.own) jobs[it.sceneId] = (await api.studioStartImage(pid, it.sceneId, it.own)).id
    setPicked({})
    setSent(jobs)
    put({ board: items })
  })

  // Stand der Startbilder: aus dem offenen Projekt, das sich nach jedem fertigen Bild neu lädt
  const shown = project && project.id === pidRef.current ? project : null
  const runs = useMemo(() => startRunsOf(shown), [shown])
  useEffect(() => setSent((x) => {
    const open = Object.entries(x).filter(([id, job]) => runs[id]?.job !== job)
    return open.length === Object.keys(x).length ? x : Object.fromEntries(open)
  }), [runs])
  const boardRow = (it: BoardItem) => {
    const r = runs[it.sceneId]
    const chosen = picked[it.sceneId] ?? shown?.scenes.find((x) => x.id === it.sceneId)?.params?.image_asset_id ?? null
    const variants = r?.variants.length ? r.variants : chosen && shown?.assets[chosen] ? [{ id: chosen, url: shown.assets[chosen].url }] : []
    return { chosen, variants, making: !shown || !!sent[it.sceneId] || r?.status === 'running',
      error: r?.status === 'error' ? r.error || t('Abgebrochen.', 'Cancelled.')
        : variants.length ? null : t('Noch kein Startbild; ohne entsteht die Szene nur aus dem Text.', 'No start image yet; without one the scene is made from the text only.') }
  }

  const pick = async (sceneId: string, assetId: string) => {
    if (!shown) return
    setPicked((x) => ({ ...x, [sceneId]: assetId }))
    await cmd(shown.id, 'scene.update', { id: sceneId, params: { image_asset_id: assetId } }).catch((e) => setError(String(e?.message ?? e)))
  }
  /** Zwei neue Startbilder für eine Szene; das bessere ersetzt das gewählte, sobald es fertig ist */
  const again = async (it: BoardItem) => {
    if (!shown || !it.own) return
    setError(null)
    try {
      const job = await api.studioStartImage(shown.id, it.sceneId, it.own)
      setPicked(({ [it.sceneId]: _old, ...rest }) => rest)
      setSent((x) => ({ ...x, [it.sceneId]: job.id }))
    } catch (e: any) {
      setError(String(e?.message ?? e))
    }
  }

  const boardReady = board.length > 0 && !!shown && board.every((x) => !x.own || !boardRow(x).making)

  const generateVideos = () => run('videos', async () => {
    const pid = latest.current.project
    if (!pid) return
    // Musikvideo: Szenen mit „nur Begleitung“ brauchen den getrennten Song; läuft die Trennung noch, darauf warten
    if (path.song && song && songSep?.status === 'running') {
      setStage(t('Warte auf die Begleitung (der Gesang wird getrennt) …', 'Waiting for the backing track (the vocals are being separated) …'))
      let st: SongSeparation = songSep
      for (let k = 0; k < 400 && st.status === 'running'; k++) {
        await sleep(3000)
        st = await api.studioSongSeparation(song.id)
      }
      put({ songSep: st })
      setStage(null)
      if (st.status !== 'done') {
        // ohne Begleitung: diese Szenen nehmen ihren eigenen Ton (er liegt im Export unter der Musik)
        const p = await api.studioProject(pid)
        const off = p.scenes.filter((x) => x.params?.song_sync === 'backing')
        if (off.length) await cmd(pid, 'batch', { commands: off.map((x) => ({ command: 'scene.update', params: { id: x.id, params: { song_sync: false } } })) })
      }
    }
    // Nur die Szenen des Assistenten: An einer Stelle eingefügt rechnete er bis 1.9.15 auch alle offenen des Projekts
    const open = openScenes(await api.studioProject(pid), latest.current.made.scenes)
    await writeOut(pid, open)
    const problems = open.length ? Object.values((await api.studioGenerate(pid, open)).errors ?? {}) : []
    finished.current = true
    remember(slot, owner, null)
    onDone(problems.length ? t(`${problems.length} Szene(n) sind nicht gestartet: ${problems[0]}`, `${problems.length} scene(s) did not start: ${problems[0]}`) : undefined)
  })

  // ------------------------------------------------------------------------------------------- Prüfen und Weiter
  const canNext = (): boolean => {
    if (step === 'idea') return path.scenario ? idea.trim().length >= 20 : path.song ? !!song && !!songInfo && idea.trim().length > 0 : idea.trim().length > 0
    if (step === 'character') return path.print ? !!product : path.photo ? !!person?.ref && (person.look.trim().length > 0 || Object.keys(person.facts).length > 0) : !characterOn || (figures.length > 0 && figures.every(figureReady))
    if (step === 'scenes') return scenes.every((s) => s.action.trim().length > 0)
    return true
  }
  const next = () => setStep(steps[Math.min(steps.length - 1, at + 1)])
  const back = () => setStep(steps[Math.max(0, at - 1)])
  const planStep = (key: string) => plan?.steps.find((x) => x.key === key)

  const setScene = (i: number, patch: Partial<SceneDraft>) => setScenes((list) => list.map((s, k) => (k === i ? { ...s, ...patch } : s)))

  /** Was ein gewähltes Videomodell für diesen Weg nicht kann (nur bei einer eigenen Wahl, die beste kann alles) */
  const videoLacks = (m: WizardModel): string[] => [
    ...(!m.sound ? [t('Ohne Ton: Geräusche fehlen, Stimme und Musik bleiben.', 'No sound: no sound effects, voice and music stay.')] : []),
    ...(lineMode === 'lipsync' && lines.length && !m.lipsync ? [t('Die Lippen folgen den Sätzen nicht.', 'The lips do not follow the lines.')] : []),
    ...(path.photo && !m.loop ? [t('Ohne Schleife hält es das Gesicht weniger sicher.', 'Without a loop the face is held less reliably.')] : []),
  ]

  /** Gewählter Weg für die Videos, sofort nach dem Klick (der Plan dazu kommt einen Moment später) */
  const way = plan?.ways.find((x) => x.id === quality) ?? plan?.ways[0]
  const wayNote = (x: WizardWay): string => {
    const size = `${x.width} × ${x.height}`
    if (x.draft) {
      const small = x.draft.width < x.width ? t(`klein (${x.draft.width} × ${x.draft.height})`, `small (${x.draft.width} × ${x.draft.height})`) : t('noch weich', 'still soft')
      return x.draft.same_clip
        ? t(`Jede Szene zuerst ${small}. Was gefällt, rechnest du im Studio mit „⇧ Final“ fertig: derselbe Clip, nur scharf in ${size}.`,
          `Every scene ${small} first. The ones you like you finish in the Studio with "⇧ Final": the same clip, only sharp at ${size}.`)
        : t(`Jede Szene zuerst ${small}. Was gefällt, rechnest du im Studio mit „⇧ Final“ groß (${size}); Einzelheiten ändern sich dabei.`,
          `Every scene ${small} first. The ones you like you render large (${size}) in the Studio with "⇧ Final"; details change in the process.`)
    }
    if (x.id === 'fast') return t(`${size}, weniger Detail in Haut, Haaren und Stoff.`, `${size}, less detail in skin, hair and fabric.`)
    return x.refine ? t(`${size}, zwei Durchgänge („Bestes Bild“).`, `${size}, two passes ("Best picture").`)
      : x.clip_quality === 'dfr' ? t(`${size} mit der höchsten Detailstufe (DFR).`, `${size} with the highest level of detail (DFR).`) : `${size}.`
  }
  const wayTime = (n: number | null) => (n != null ? fmtDuration(n) : '–')

  /** Zeile unter „Modelle“: Aufgabe, Modell (zur Wahl, wenn es mehrere gibt; die beste ist vorgewählt), Zeit */
  const modelRow = (label: string, role: WizardRole, key: string | null, opts: { select?: boolean; extra?: string } = {}) => {
    const st = key ? planStep(key) : undefined
    const m = plan?.models[role] ?? null
    const list = plan?.options?.[role] ?? []
    const dl = m ? downloads?.active[m.id] : undefined
    /** Geladene Videomodelle, die erst mit bestätigter Lizenz zur Wahl stehen (MiniMax H3, seit 1.9.12) */
    const hidden = role === 'video' ? plan?.license_hidden ?? [] : []
    return (
      <tr>
        <td>{label}</td>
        <td>
          {opts.select && list.length > 1 ? (
            <select value={m?.id ?? ''} onChange={(e) => setChoice((c) => ({ ...c, [role]: e.target.value }))}>
              {list.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name}{o.id === plan?.best[role] ? t(' (empfohlen)', ' (recommended)') : ''}{o.installed ? '' : t(` – nicht geladen, ${gbText(o.size_gb)}`, ` – not downloaded, ${gbText(o.size_gb)}`)}
                </option>
              ))}
            </select>
          ) : m ? m.name : t('kein Modell', 'no model')}
          {m && !m.installed && (
            <div className={loadErrors[m.id] ? 'warn-text small' : 'muted small'}>
              {loadErrors[m.id] ?? (dl ? loadText(dl) : t(`noch nicht geladen (${gbText(m.size_gb)})`, `not downloaded yet (${gbText(m.size_gb)})`))}
            </div>
          )}
          {m && !m.commercial_ok && <div className="warn-text small">{t('Lizenz: nicht für kommerzielle Nutzung', 'License: not for commercial use')}</div>}
          {opts.select && role === 'video' && m && videoLacks(m).map((x) => <div key={x} className="warn-text small">{x}</div>)}
          {hidden.length > 0 && (
            <div className="muted small">{t(`Zur Wahl, sobald du unter „Modelle“ die Lizenz bestätigst („Ich habe eine Genehmigung erworben“): ${hidden.join(', ')}.`,
              `Available once you confirm the license under Models ("I have obtained permission"): ${hidden.join(', ')}.`)}</div>
          )}
          {opts.extra && <div className="muted small">{opts.extra}</div>}
        </td>
        <td className="wz-time">{st?.seconds != null ? fmtDuration(st.seconds) : '–'}
          {st && <div className="muted small">{{
            history: t('gemessen bei dir', 'measured here'), estimate: t('geschätzt', 'estimated'),
            rough: t('grob geschätzt', 'rough estimate'), unknown: t('keine Messung', 'not measured'),
          }[st.source]}</div>}
        </td>
      </tr>
    )
  }

  /** Fehlen gewählte Modelle, fragt der Assistent, ob er sie laden soll; danach zeigt er den Fortschritt */
  const fetchBox = (roles: WizardRole[], why: string) => {
    const list = missing(roles)
    if (!list.length) return null
    const open = list.filter((m) => !downloads?.active[m.id])
    const gb = open.reduce((n, m) => n + (m.size_gb || 0), 0)
    return (
      <div className="wz-fetch">
        <p className="small"><strong>{why}</strong></p>
        <ul>
          {list.map((m) => {
            const dl = downloads?.active[m.id]
            return (
              <li key={m.id} className="small">
                {ROLE_LABEL[roles.find((r) => plan?.models[r]?.id === m.id) ?? 'image']}: {m.name} ({gbText(m.size_gb)})
                {dl && <span className="muted"> · {loadText(dl)} <button className="link-button" onClick={() => downloads?.cancel(m.id)}>{t('Abbrechen', 'Cancel')}</button></span>}
                {loadErrors[m.id] && <span className="warn-text"> · {loadErrors[m.id]}</span>}
                {m.gated.length > 0 && !dl && (
                  <div className="muted">
                    {t('Gesperrtes Repo: vorher auf Hugging Face die Lizenz annehmen und unter „Modelle“ einen Token hinterlegen. ', 'Gated repo: first accept the license on Hugging Face and store a token under "Models". ')}
                    <a href={hfGuideUrl()} target="_blank" rel="noreferrer">{t('Anleitung', 'Guide')}</a>
                  </div>
                )}
              </li>
            )
          })}
        </ul>
        {open.length > 0 && (
          <button className="btn small primary" onClick={() => fetchModels(open.map((m) => m.id))}>
            {t(`Ja, jetzt laden (${gbText(gb)})`, `Yes, download now (${gbText(gb)})`)}
          </button>
        )}
      </div>
    )
  }

  /** Wer sagt den Satz? Eine Figur (dann ist sie auch im Bild) oder der Sprecher aus dem Off */
  const whoSelect = (s: SceneDraft, i: number) => {
    const who = speakerOf(s)
    return (
      <select value={typeof who === 'string' ? who : who.id} title={t('Wer sagt das?', 'Who says it?')} aria-label={t('Wer sagt das?', 'Who says it?')}
        onChange={(e) => {
          const f = figures.find((x) => x.id === e.target.value)
          setScene(i, { who: e.target.value, ...(f && !inScene(s).includes(f) ? { seen: [...inScene(s).map((x) => x.id), f.id] } : {}) })
        }}>
        {figures.filter(canSpeak).map((f) => <option key={f.id} value={f.id}>{figureName(f)}</option>)}
        {(who === 'other' || s.speaker) && <option value="other">{t(`${s.speaker || 'jemand'} (nicht in der Liste)`, `${s.speaker || 'someone'} (not in the list)`)}</option>}
        <option value="narrator">{t('Sprecher aus dem Off', 'Narrator off screen')}</option>
      </select>
    )
  }

  /** Foto oder Skizze einer Figur hochladen und wieder entfernen (Nutzer 18.11.: das gewählte Foto entfernen und ein neues
   *  hochladen können) */
  const refField = (f: CastDraft, label: string, empty: string, other: string, remove: string) => (
    <div className="wz-field">
      <span>{label}</span>
      <div className="wz-chips">
        <label className={`wz-chip wz-file${busy ? ' off' : ''}`}>
          {busy === 'upload' ? t('Lädt …', 'Uploading …') : f.ref ? other : empty}
          <input type="file" accept="image/*" disabled={!!busy} onChange={(e) => { uploadRef(f, e.target.files?.[0]); e.target.value = '' }} />
        </label>
        {f.ref && <button className="wz-chip" disabled={!!busy} onClick={() => patchFigure(f.id, { ref: null, ...(f.chosen === f.ref!.id ? { chosen: null } : {}) })}>{remove}</button>}
      </div>
    </div>
  )

  /** Formular einer neuen Figur: Name, Vorlage, Aussehen, vier Entwürfe */
  const figureForm = (f: CastDraft) => (
    <>
      <div className="wz-grid2">
        <label className="wz-field">
          <span>{t('Name', 'Name')}</span>
          <input value={f.name} onChange={(e) => patchFigure(f.id, { name: e.target.value })} placeholder={t('z. B. Somi', 'e.g. Somi')} />
        </label>
        {refField(f, t('Foto oder Skizze als Vorlage (freiwillig)', 'Photo or sketch as a reference (optional)'), t('Skizze oder Foto …', 'Sketch or photo …'), t('Andere Vorlage hochladen …', 'Upload another template …'), t('Vorlage entfernen', 'Remove template'))}
      </div>
      {f.ref && <div className="wz-photo"><img src={f.ref.thumb_url || f.ref.url} alt="" /></div>}
      <CardFacts kind="person" value={f.facts} field="wz-field" onChange={(x) => patchFigure(f.id, withFacts(f, x))} />
      <label className="wz-field">
        <span>{t('Wie sieht sie oder er aus?', 'What does the character look like?')}</span>
        <textarea rows={2} value={f.look} onChange={(e) => patchFigure(f.id, { look: e.target.value })}
          placeholder={t('z. B. ein kleiner weißer Hase mit langen Ohren, müden Augen und hängenden Schultern', 'e.g. a small white rabbit with long ears, tired eyes and slumped shoulders')} />
      </label>
      <p className="muted small">
        {f.ref
          ? t('Mit Vorlage bleibt der Entwurf nah an deinem Bild. Für eine ganz neue Figur ohne Vorlage beschreiben.', 'With a template the draft stays close to your picture. For a completely new character, describe it without one.')
          : t('Tipp: Gib der Figur ein, zwei Erkennungszeichen (eine Farbe, ein Kleidungsstück). Dann erkennt man sie in jeder Szene.', 'Tip: give the character one or two distinctive marks (a colour, a piece of clothing). Then it is recognizable in every scene.')}
      </p>
      {fetchBox(['image'], t('Für die Entwürfe fehlt noch das Bildmodell. Soll ich es laden?', 'The image model for the drafts is not downloaded yet. Shall I download it?'))}
      <div className="wz-actions-left">
        <button className="btn small primary" disabled={!!busy || !!f.jobs.length || (!f.look.trim() && !f.ref && !Object.keys(f.facts).length) || missing(['image']).length > 0} onClick={() => makeDrafts(f)}>
          {f.jobs.length || (busy === 'drafts' && !f.drafts.length) ? t('Entwürfe entstehen …', 'Making drafts …') : f.drafts.length ? t('Neue Entwürfe', 'New drafts') : t('4 Entwürfe erzeugen', 'Make 4 drafts')}
        </button>
        {planStep('character')?.seconds != null && !f.drafts.length && openDrafts > 0 && <span className="muted small">{fmtDuration(planStep('character')!.seconds! / openDrafts)}</span>}
        {f.ref && f.chosen !== f.ref.id && !f.jobs.length && (
          <button className="link-button" onClick={() => patchFigure(f.id, { chosen: f.ref!.id })} title={t('Zeigt die Vorlage die Figur schon fertig und im richtigen Stil, braucht es keine Entwürfe', 'If the template already shows the finished character in the right style, no drafts are needed')}>
            {t('Vorlage unverändert nehmen', 'Use the template as it is')}
          </button>
        )}
        {f.ref && f.chosen === f.ref.id && <span className="small">{t('✓ Die Vorlage gilt als Bild der Figur.', '✓ The template is the picture of the character.')}</span>}
      </div>
      {f.drafts.length > 0 && (
        <div className="wz-pick wz-pick-4">
          {f.drafts.map((a) => (
            <button key={a.id} className={`wz-pick-item${a.id === f.chosen ? ' sel' : ''}`} onClick={() => patchFigure(f.id, { chosen: a.id })}>
              <img src={a.thumb_url || a.url} alt="" />
            </button>
          ))}
        </div>
      )}
    </>
  )

  return (
    // Danebenklicken schließt nur, solange nichts eingegeben ist
    <div className="wz-layer" onPointerDown={(e) => e.target === e.currentTarget && !busy && !keep && onClose()}>
      <div className="wz" role="dialog" aria-label={t('Assistent', 'Assistant')}>
        <div className="wz-head">
          <strong>✨ {t('Assistent', 'Assistant')}</strong>
          <ol className="wz-steps">
            {steps.map((s, i) => (
              <li key={s} className={i === at ? 'now' : i < at ? 'done' : ''}>{s === 'character' && path.print ? t('Produkt', 'Product') : STEP_LABEL[s]}</li>
            ))}
          </ol>
          <button className="btn small ghost" onClick={onClose} title={t('Schließen. Deine Eingaben bleiben gemerkt, Angelegtes bleibt im Studio.', 'Close. Your entries are kept, everything created stays in the Studio.')}>✕</button>
        </div>
        <p className="wz-help">{step === 'sound' && path.song ? SONG_HELP : step === 'scenes' && path.song ? SONG_SCENES_HELP : step !== 'character' ? STEP_HELP[step] : path.print ? t('Zuerst das Produkt: Sein Foto ist Vorlage der Startbilder und Quelle des echten Drucks.', 'The product first: its photo is the reference for the start images and the source of the real print.') : path.photo ? FACE_HELP : path.character === 'required' ? STEP_HELP.character : CAST_HELP}</p>

        {(restored || before) && (
          <p className="wz-kept small">
            {before ? t('Neu begonnen.', 'Started over.') : t('Deine Eingaben vom letzten Mal sind noch da.', 'Your entries from last time are still here.')}{' '}
            <button className="link-button" disabled={!!busy} onClick={before ? bringBack : () => startOver()}>
              {before ? t('Eingaben zurückholen', 'Bring my entries back') : t('Neu beginnen', 'Start over')}
            </button>
          </p>
        )}

        <div className="wz-body" ref={bodyRef}>
          {step === 'path' && (
            <div className="wz-cards">
              {PATHS.map((p) => (
                <button key={p.id} className={`wz-card${p.id === pathId ? ' sel' : ''}`} onClick={() => choosePath(p.id)}>
                  <span className="wz-card-icon">{p.icon}</span>
                  <strong>{p.title}</strong>
                  <span className="small">{p.text}</span>
                  <span className="muted small">{t(`${p.scenes().length} Szenen · ≈ ${p.scenes().reduce((n, s) => n + s.seconds, 0)} s`, `${p.scenes().length} scenes · ≈ ${p.scenes().reduce((n, s) => n + s.seconds, 0)} s`)}</span>
                </button>
              ))}
            </div>
          )}

          {step === 'idea' && (
            <div className="wz-form">
              {path.song && (
                <div className="wz-field">
                  <span>{t('Dein Song (MP3, WAV, FLAC …)', 'Your song (MP3, WAV, FLAC …)')}</span>
                  <div className="wz-chips">
                    <button className="wz-chip" disabled={!!busy} onClick={() => songInput.current?.click()}>
                      {busy === 'song' ? t('Lädt und misst das Tempo …', 'Uploading and measuring the tempo …') : song ? t('Anderer Song …', 'Another song …') : t('Song wählen …', 'Choose a song …')}
                    </button>
                  </div>
                  <input ref={songInput} type="file" accept="audio/*,.mp3,.wav,.flac,.ogg,.m4a" hidden onChange={(e) => { uploadSong(e.target.files?.[0]); e.target.value = '' }} />
                  {song && songInfo && (
                    <span className="small">
                      {t(`${song.meta?.original_name ?? song.filename}: ${mss(songInfo.duration_s)} min, ${Math.round(songInfo.bpm)} BPM${songInfo.bpm < 100 ? ` (oder ${Math.round(songInfo.bpm_double)})` : ''}, Schnittraster ${songInfo.grid_s.toLocaleString(locale(), { maximumFractionDigits: 2 })} s.`,
                        `${song.meta?.original_name ?? song.filename}: ${mss(songInfo.duration_s)} min, ${Math.round(songInfo.bpm)} BPM${songInfo.bpm < 100 ? ` (or ${Math.round(songInfo.bpm_double)})` : ''}, cut grid ${songInfo.grid_s.toLocaleString(locale(), { maximumFractionDigits: 2 })} s.`)}
                    </span>
                  )}
                  {song && songInfo && (
                    <div className="wz-narrow">
                      <NumSlider label={t('Video beginnt im Song bei', 'The video starts in the song at')} min={0} max={Math.max(1, Math.floor(songInfo.duration_s - 5))}
                        step={0.1} unit=" s" reset={0} value={songFrom} title={t('Rastet auf den nächsten Takt ein', 'Snaps to the nearest bar')}
                        onChange={(x) => {
                          // auf die nächste Linie des Rasters (erste Eins + ganze Einheiten), 0 bleibt 0
                          const g = songInfo.grid_s
                          const o = songInfo.first_downbeat_s % g
                          setSongFrom(x < o / 2 ? 0 : Math.round((o + Math.round((x - o) / g) * g) * 1000) / 1000)
                        }} />
                    </div>
                  )}
                  <span className="muted small">{t('Nur Songs, die du verwenden darfst (eigene oder mit Lizenz für Videos). Der Song bleibt auf deinem Rechner.',
                    'Only songs you may use (your own or licensed for videos). The song stays on your computer.')}</span>
                </div>
              )}
              <label className="wz-field">
                <span>{path.scenario
                  ? t('Das ganze Szenario: Was passiert der Reihe nach? In jeder Sprache, gern mit Absätzen.', 'The whole scenario: what happens in order? In any language, paragraphs welcome.')
                  : t('Worum geht es? Ein, zwei Sätze reichen.', 'What is it about? One or two sentences are enough.')}</span>
                <textarea rows={path.scenario ? 9 : 2} value={idea} onChange={(e) => setIdea(e.target.value)}
                  placeholder={path.idea ?? t('z. B. Ein müder Hase zieht eine alte, fast leere Batterie durch die Dunkelheit.', 'e.g. A tired rabbit drags an old, almost empty battery through the dark.')} />
              </label>
              {path.scenario && (
                <div className="wz-field">
                  <span>{t('Länge des Films', 'Length of the film')}</span>
                  <div className="wz-chips">
                    {SCENARIO_LENGTHS.map((n) => (
                      <button key={n} className={`wz-chip${targetSeconds === n ? ' sel' : ''}`} onClick={() => setTargetSeconds(n)}>
                        {n < 60 ? `${n} s` : t(`${n / 60} min`, `${n / 60} min`)}
                      </button>
                    ))}
                  </div>
                  <div className="wz-narrow">
                    <NumSlider name={t('Länge des Films', 'Length of the film')} min={6} max={300} step={1} unit=" s" value={targetSeconds} onChange={(x) => setTargetSeconds(Math.round(x))} />
                  </div>
                  <span className="muted small">{t(`Rund ${Math.max(1, Math.round(targetSeconds / 4))} Clips. Jeder fertige Clip bleibt im Projekt; nach einem Absturz rechnet „Erzeugen“ nur, was fehlt.`,
                    `About ${Math.max(1, Math.round(targetSeconds / 4))} clips. Every finished clip stays in the project; after a crash "Generate" renders only what is missing.`)}</span>
                </div>
              )}
              {!path.scenario && (<label className="wz-field">
                <span>{t('Wo spielt es? (gilt für alle Szenen)', 'Where does it take place? (for all scenes)')}</span>
                <input value={place} onChange={(e) => setPlace(e.target.value)}
                  placeholder={t('z. B. ein diffuser schwarzer Raum, nur eine dünne weiße Linie am Boden', 'e.g. a diffuse black void with a thin white line on the floor')} />
              </label>)}
              <div className="wz-field">
                <span>{t('Stil', 'Style')}</span>
                {path.photo
                  ? <span className="muted small">{t('Realfilm: Hier bleibt das Gesicht echt. Als Trickfigur geht es auch: „Animation“, „Figur spricht“ oder „Kurzgeschichte“ wählen und das Foto dort als Vorlage nehmen.', 'Live action: the face stays real here. As a cartoon character: choose "Animation", "A character speaks" or "A short story" and use the photo as the reference there.')}</span>
                  : <StylePicker value={style} onChange={setStyle} first={projectLook && {
                    label: t(`Wie das Projekt: ${projectLook.label}`, `As the project: ${projectLook.label}`), preview: projectLook.preview, hint: projectLook.text }} />}
              </div>
              <div className="wz-field">
                <span>{t('Stimmung (Licht und Musik)', 'Mood (light and music)')}</span>
                <div className="wz-chips">
                  {(Object.keys(MOODS) as MoodId[]).map((k) => (
                    <button key={k} className={`wz-chip${mood === k ? ' sel' : ''}`} onClick={() => setMood(k)}>{MOODS[k].label}</button>
                  ))}
                </div>
              </div>
              {!inserting && <div className="wz-field">
                <span>{t('Format', 'Format')}</span>
                <div className="wz-chips">
                  <button className={`wz-chip${!portrait ? ' sel' : ''}`} onClick={() => setPortrait(false)}>{t('Quer 16:9 (YouTube)', 'Landscape 16:9 (YouTube)')}</button>
                  <button className={`wz-chip${portrait ? ' sel' : ''}`} onClick={() => setPortrait(true)}>{t('Hochkant 9:16 (Shorts, TikTok, Reels)', 'Portrait 9:16 (Shorts, TikTok, Reels)')}</button>
                </div>
              </div>}
            </div>
          )}

          {step === 'character' && path.print && (
            <div className="wz-form">
              <p className="small">{t('Das Foto deines Produkts ist zweierlei: Vorlage für die Startbilder (Form, Farben, Etikett) und Quelle des echten Drucks, den NVAI nach jedem Clip wieder auflegt.',
                'The photo of your product does two things: it is the reference for the start images (shape, colours, label) and the source of the real print that NVAI puts back on after every clip.')}</p>
              <div className="wz-grid2">
                <label className="wz-field">
                  <span>{t('Name des Produkts (freiwillig)', 'Name of the product (optional)')}</span>
                  <input value={productName} onChange={(e) => setProductName(e.target.value)} placeholder={t('z. B. grüne Teepackung „Morning Mint“', 'e.g. green tea box "Morning Mint"')} />
                </label>
                <div className="wz-field">
                  <span>{t('Produktfoto (Packshot)', 'Product photo (packshot)')}</span>
                  <div className="wz-chips">
                    <button className="wz-chip" disabled={!!busy} onClick={() => productInput.current?.click()}>
                      {busy === 'product' ? t('Lädt …', 'Uploading …') : product ? t('Anderes Foto …', 'Another photo …') : t('Foto wählen …', 'Choose a photo …')}
                    </button>
                    {product && <button className="wz-chip" disabled={!!busy} onClick={() => { setProduct(null); setProductMask(null) }}>{t('Foto entfernen', 'Remove photo')}</button>}
                  </div>
                  <input ref={productInput} type="file" accept="image/*" hidden onChange={(e) => { uploadProduct(e.target.files?.[0]); e.target.value = '' }} />
                </div>
              </div>
              {product && (
                <div className="wz-field">
                  <span>{t('Ein Foto mit Hintergrund? Dann hier ein Rechteck um allen Druck ziehen (ein Packshot auf schlichtem Grund braucht keins).',
                    'A photo with a background? Then drag a rectangle around all the print here (a packshot on a plain background needs none).')}</span>
                  <LabelRect src={product.url} maskId={productMask} onMask={setProductMask} folder={product.folder || undefined} />
                </div>
              )}
              <ol className="small wz-steps-list">
                <li>{t('Foto: dieselbe Seite des Produkts, die im Video zur Kamera zeigt, scharf und gerade von vorn.', 'Photo: the same side of the product that faces the camera in the video, sharp and straight on.')}</li>
                <li>{t('Startbilder: Sie entstehen mit dem Foto als Vorlage (FLUX 3); die Schrift darin muss noch nicht stimmen.', 'Start images: they are made with the photo as reference (FLUX 3); the lettering in them does not have to be right yet.')}</li>
                <li>{t('Videos: Das Produkt bleibt groß im Bild, das Etikett zur Kamera, die Bewegung ruhig. Nichts verdeckt das Etikett.', 'Videos: the product stays large in the frame, the label towards the camera, the movement calm. Nothing covers the label.')}</li>
                <li>{t('Druck: Nach jedem Clip legt NVAI den echten Druck auf (nur Prozessor, rund 1 min je 5 s in 720p). Der Clip mit Druck wird der gewählte Take, der alte bleibt.',
                  'Print: after every clip NVAI puts the real print on (processor only, about 1 min per 5 s in 720p). The clip with the print becomes the chosen take, the old one stays.')}</li>
                <li>{t('Prüfen: Im Studio zeigt die Leiste über dem Video je Einstellung grün (gefunden), orange (unsicher) oder rot (nicht gefunden). Bei Rot am Take „🏷️ Druck wiederherstellen“: ein grobes Rechteck um das Produkt ziehen, neu rechnen.',
                  'Check: in the Studio the bar above the video shows per shot green (found), orange (unsure) or red (not found). On red, use "🏷️ Restore print" at the take: drag a rough rectangle around the product and run it again.')}</li>
                <li>{t('Erst danach exportieren.', 'Only then export.')}</li>
              </ol>
              <PrintTips />
            </div>
          )}

          {step === 'character' && !path.print && (
            <div className="wz-form">
              {path.character !== 'required' && (
                <div className="wz-chips">
                  <button className={`wz-chip wz-opt${characterOn ? ' sel' : ''}`} onClick={() => withCast(true)}>
                    <strong>{t('Mit Figuren', 'With characters')}</strong>
                    <span className="muted small">{t('Sie sehen in jeder Szene gleich aus', 'They look the same in every scene')}</span>
                  </button>
                  <button className={`wz-chip wz-opt${!characterOn ? ' sel' : ''}`} onClick={() => withCast(false)}>
                    <strong>{t('Ohne Figuren', 'Without characters')}</strong>
                    <span className="muted small">{t('Orte, Dinge, Natur: Die Szenen zeigen, was du beschreibst', 'Places, things, nature: the scenes show what you describe')}</span>
                  </button>
                </div>
              )}
              {!characterOn && (
                <p className="muted small">
                  {t('Ohne Figur gibt es keine Entwürfe: Die Startbilder entstehen direkt aus deinen Szenen. Kommen Menschen oder Tiere vor, nenn sie in der Szene; sie sehen dann von Szene zu Szene etwas anders aus.',
                    'Without a character there are no drafts: the start images are made straight from your scenes. If people or animals appear, name them in the scene; they will then look a little different from scene to scene.')}
                  {path.lines === 'lipsync' ? ' ' + t('Sätze spricht ein Sprecher aus dem Off.', 'Lines are spoken by a narrator off screen.') : ''}
                </p>
              )}
              {path.photo && person && (
                <>
                  <div className="wz-grid2">
                    <label className="wz-field">
                      <span>{t('Name (freiwillig)', 'Name (optional)')}</span>
                      <input value={person.name} onChange={(e) => patchFigure(person.id, { name: e.target.value })} placeholder={t('z. B. Kapitän Lena', 'e.g. Captain Lena')} />
                    </label>
                    {refField(person, t('Porträtfoto', 'Portrait photo'), t('Foto wählen …', 'Choose a photo …'), t('Anderes Foto hochladen …', 'Upload another photo …'), t('Foto entfernen', 'Remove photo'))}
                  </div>
                  {person.ref && (
                    <div className="wz-photo"><img src={person.ref.thumb_url || person.ref.url} alt="" /></div>
                  )}
                  <CardFacts kind="person" value={person.facts} field="wz-field" onChange={(x) => patchFigure(person.id, withFacts(person, x))} />
                  <label className="wz-field">
                    <span>{t('Wer soll die Person sein? Rolle und Kleidung', 'Who should the person be? Role and clothes')}</span>
                    <textarea rows={2} value={person.look} onChange={(e) => patchFigure(person.id, { look: e.target.value })}
                      placeholder={t('z. B. eine Kapitänin in dunkelblauer Uniform mit weißer Mütze', 'e.g. a ship captain in a dark blue uniform with a white cap')} />
                  </label>
                </>
              )}
              {characterOn && !path.photo && (
                <CastList cast={cast} open={openFigure} models={models} projectId={inserting ? project!.id : null} busy={!!busy && busy !== 'drafts'} form={figureForm}
                  onOpen={setOpenFigure} onAdd={newOne} onCard={addCard} onLora={addLora} onChange={patchFigure} onRemove={removeFigure} />
              )}
            </div>
          )}

          {step === 'scenes' && (
            <div className="wz-form">
              {path.scenario && (
                <div className="wz-field">
                  <span>{t('Drehbuch', 'Storyboard')}</span>
                  <div className="wz-chips">
                    <button className="btn small primary" disabled={!!busy || idea.trim().length < 20} onClick={makeStoryboard}>
                      {busy === 'storyboard' ? t('KI schreibt …', 'AI is writing …') : scenes.some((x) => x.ready) ? t('Neu erstellen', 'Write again') : t('Drehbuch erstellen', 'Write the storyboard')}
                    </button>
                  </div>
                  {busy === 'storyboard' && stage && <span className="muted small">{stage}</span>}
                  {storyNote && <span className="muted small">{storyNote}</span>}
                  <span className="muted small">{t('„Schließt an“ setzt die Einstellung davor ohne Schnitt fort (die letzten Bilder gehen mit). Nach höchstens vier Anschlüssen kommt ein Schnitt mit neuem Startbild: So driften Gesicht und Farbe nicht weg.',
                    '"Continues" carries on from the shot before without a cut (its last frames go along). After at most four continuations there is a cut with a new start image, so face and colour do not drift away.')}</span>
                </div>
              )}
              {!path.scenario && (<div className="wz-field">
                <span>{path.chain ? t('Wie viele Teile?', 'How many parts?') : t('Wie viele Szenen?', 'How many scenes?')}</span>
                <div className="wz-chips">
                  {path.counts.map((n, k) => {
                    // Szenen mit Text bleiben beim Klick stehen (countNote); hier zählt trotzdem nur, was die Zahl sagt
                    const list = fit(resizeScenes(scenes, n, path, characterOn).slice(0, n))
                    const est = estimateFor(list)
                    return (
                      <button key={n} className={`wz-chip wz-count${scenes.length === n ? ' sel' : ''}`} onClick={() => { setOwnCount(null); setCount(n) }}>
                        <span><strong>{countLabel(n)}</strong> · {COUNT_TAGS[k]}</span>
                        <span className="muted small">{t(`${secText(list.reduce((x, s) => x + s.seconds, 0))} s Film`, `${secText(list.reduce((x, s) => x + s.seconds, 0))} s of film`)}{est != null ? ` · ${fmtDuration(est)}` : ''}</span>
                      </button>
                    )
                  })}
                  <label className={`wz-chip wz-count wz-count-own${path.counts.includes(scenes.length) ? '' : ' sel'}`}>
                    <strong>{t('Eigene Anzahl', 'Custom number')}</strong>
                    <input type="number" min={1} max={maxScenes} value={ownCount ?? String(scenes.length)}
                      onChange={(e) => {
                        setOwnCount(e.target.value)
                        const n = Number(e.target.value)
                        if (Number.isInteger(n) && n >= 1 && n <= maxScenes) setCount(n)
                      }}
                      onBlur={() => setOwnCount(null)} title={t(`1 bis ${maxScenes}`, `1 to ${maxScenes}`)} />
                  </label>
                </div>
                {countNote && <span className="warn-text small">{countNote}</span>}
              </div>)}
              {!path.scenario && (
                <div className="wz-field">
                  <span>{t('Was passiert in jeder Szene?', 'What happens in each scene?')}</span>
                  <div className="wz-chips">
                    <button className={`btn small${scenes.some(filled) ? '' : ' primary'}`} disabled={!!busy || idea.trim().length < 3} onClick={suggestScenes}>
                      ✨ {busy === 'outline' ? t('KI schreibt …', 'AI is writing …') : scenes.some(filled) ? t('Neu vorschlagen', 'Suggest again') : t('Szenen vorschlagen', 'Suggest the scenes')}
                    </button>
                    {outlineBefore && !busy && (
                      <button className="btn small ghost" onClick={() => { setScenes(outlineBefore); setOutlineBefore(null) }}>{t('Vorherigen Text zurückholen', 'Bring back the text before')}</button>
                    )}
                  </div>
                  <span className="muted small">{busy === 'outline' && stage ? stage
                    : t('Die KI auf deinem Rechner macht aus deiner Idee einen Vorschlag. Lies ihn durch und ändere, was du willst, oder schreib alles selbst.',
                      'The AI on your computer turns your idea into a suggestion. Read it and change whatever you like, or write everything yourself.')}</span>
                </div>
              )}
              {scenes.map((s, i) => (
                <div key={i} className="wz-scene">
                  <div className="wz-scene-head">
                    <strong>{path.chain ? t(`Teil ${i + 1}`, `Part ${i + 1}`) : path.scenario ? t(`Einstellung ${i + 1}`, `Shot ${i + 1}`) : t(`Szene ${i + 1}`, `Scene ${i + 1}`)}</strong>
                    {path.scenario && i > 0 && (
                      <label className="wz-cont" title={t('Ohne Schnitt an die Einstellung davor anschließen', 'Continue the shot before without a cut')}>
                        <input type="checkbox" checked={!!s.cont} onChange={(e) => setScene(i, { cont: e.target.checked })} /> {t('schließt an', 'continues')}
                      </label>
                    )}
                    {path.scenario && s.reanchor && !s.cont && (
                      <span className="muted small" title={t('Schnitt nach vier Anschlüssen gegen Drift', 'Cut after four continuations against drift')}>{t('Schnitt gegen Drift', 'cut against drift')}</span>
                    )}
                    {!(path.chain && i > 0) && !path.scenario && (
                      <select value={s.framing} onChange={(e) => setScene(i, { framing: e.target.value as FramingId })} title={t('Bildausschnitt', 'Framing')}>
                        {(Object.keys(FRAMINGS) as FramingId[]).map((k) => <option key={k} value={k}>{FRAMINGS[k].label}</option>)}
                      </select>
                    )}
                    <select value={s.seconds} onChange={(e) => setScene(i, { seconds: Number(e.target.value) })} title={t('Länge', 'Length')}>
                      {(grid ? [1, 2, 3, 4, 5].map((n) => Math.round(n * grid * 1000) / 1000).filter((x) => x >= SONG_MIN_S && x <= SONG_MAX_S)
                        : path.scenario ? [3, 4, 5] : [4, 5, 6]).map((n) => (
                        <option key={n} value={n}>{n.toLocaleString(locale(), { maximumFractionDigits: 1 })} s</option>
                      ))}
                    </select>
                    {path.song && (
                      <label className="wz-cont" title={t('Hier singt jemand mit sichtbarem Mund: die Szene bekommt den Song als Ton, die Lippen folgen ihm. Ohne Haken bekommt sie nur die Begleitung.',
                        'Someone sings here with their mouth visible: the scene gets the song as its sound and the lips follow it. Unticked it only gets the backing.')}>
                        <input type="checkbox" checked={!!s.sing} onChange={(e) => setScene(i, { sing: e.target.checked, ...(e.target.checked && s.framing === 'wide' ? { framing: 'close' as FramingId } : {}) })} /> ♪ {t('singt', 'sings')}
                      </label>
                    )}
                    {scenes.length > 1 && (
                      <button className="btn small ghost" onClick={() => { setScenes((l) => l.filter((_, k) => k !== i)); setCountNote(null) }}
                        title={path.chain ? t('Teil entfernen', 'Remove part') : t('Szene entfernen', 'Remove scene')}>✕</button>
                    )}
                  </div>
                  <textarea rows={path.scenario ? 3 : 2} value={s.action} onChange={(e) => setScene(i, { action: e.target.value, ready: false })} placeholder={s.hint} />
                  {figures.length > 0 && !path.photo && (
                    <SeenChips cast={figures} seen={inScene(s).map((f) => f.id)} onChange={(ids) => setScene(i, { seen: ids })} />
                  )}
                  {path.lines !== 'none' && (
                    <div className="wz-line">
                      <input value={s.line} onChange={(e) => setScene(i, { line: e.target.value })}
                        placeholder={path.lines === 'narration' ? t('Sprecher sagt …', 'The narrator says …')
                          : lineMode === 'narration' ? t('Sprecher aus dem Off sagt (freiwillig) …', 'Narrator off screen says (optional) …')
                            : t('Sagt (freiwillig) …', 'Says (optional) …')} />
                      {lineMode === 'lipsync' && s.line.trim() && figures.some(canSpeak) && whoSelect(s, i)}
                    </div>
                  )}
                </div>
              ))}
              {scenes.length < maxScenes && (
                <button className="btn small ghost" onClick={() => {
                  setScenes((l) => fit([...l, path.chain ? sc('wide', 5, t('Weiter: Was passiert dann?', 'Next: what happens then?')) : sc('medium', 5, t('Was passiert dann?', 'What happens then?'))]))
                  setCountNote(null)
                }}>+ {path.chain ? t('Teil', 'Part') : t('Szene', 'Scene')}</button>
              )}
              <p className="muted small">
                {t(`Zusammen ${secText(totalSeconds)} s Film`, `${secText(totalSeconds)} s of film in total`)}
                {estimateFor(scenes) != null ? t(`, Rechenzeit ${fmtDuration(estimateFor(scenes)!)}.`, `, computing time ${fmtDuration(estimateFor(scenes)!)}.`) : '.'}
                {path.song ? ' ' + (lipsOk
                  ? t(`Die Längen liegen auf dem Takt-Raster des Songs. ♪ singt: Gesicht groß (nah oder halbnah), die Lippen folgen dem Gesang; die übrigen Szenen laufen mit der Begleitung im Takt.`,
                    `The lengths sit on the song's bar grid. ♪ sings: face large (close-up or medium), the lips follow the vocals; the other scenes move in time with the backing.`)
                  : t(`Die Längen liegen auf dem Takt-Raster des Songs. Das gewählte Videomodell nimmt den Song nicht als Ton: Die Lippen folgen dem Gesang nicht.`,
                    `The lengths sit on the song's bar grid. The chosen video model does not take the song as its sound: the lips do not follow the vocals.`)) : ''}
                {lineMode === 'lipsync' ? ' ' + (lipsOk
                  ? t('Ein Satz wird gesprochen, die Lippen folgen ihm. Kurze Sätze wirken am besten.', 'A line is spoken and the lips follow it. Short lines work best.')
                  : t('Die Sätze liegen auf der Spur „Stimme“; das gewählte Videomodell bewegt die Lippen nicht dazu.', 'The lines go on the "Voice" track; the chosen video model does not move the lips to them.'))
                  : path.lines === 'lipsync' ? ' ' + t('Ohne Figur spricht ein Sprecher aus dem Off.', 'Without a character a narrator speaks off screen.') : ''}
              </p>
            </div>
          )}

          {step === 'sound' && path.song && (
            <div className="wz-form">
              <p className="small">
                {song ? t(`Song: ${song.meta?.original_name ?? song.filename}. Er läuft im Schnitt auf A1 von ${songFrom.toLocaleString(locale())} s an; die Videos liegen stumm darüber, Effekte bleiben unter der Musik.`,
                  `Song: ${song.meta?.original_name ?? song.filename}. It plays on A1 in the edit from ${songFrom.toLocaleString(locale())} s; the videos lie muted above it, effects stay under the music.`)
                  : t('Noch kein Song gewählt (Schritt „Idee“).', 'No song chosen yet (step "Idea").')}
              </p>
              {lipsOk ? (
                <ul className="small">
                  <li>{t(`♪ singt (Szenen: ${scenes.filter((x) => x.sing).length}): Die Szene bekommt ihren Abschnitt des Songs samt 1,4 s davor als Ton. LTX-2.5 bewegt Lippen, Atem und Kopf dazu.`,
                    `♪ sings (scenes: ${scenes.filter((x) => x.sing).length}): the scene gets its part of the song plus 1.4 s before it as its sound. LTX-2.5 moves lips, breath and head to it.`)}</li>
                  <li>{t(`Übrige Szenen (${scenes.filter((x) => !x.sing).length}): nur die Begleitung, der Song ohne Gesang, samt bis zu 2,7 s davor. So finden Hände in den Takt, bevor der Schnitt einsteigt, und kein fremder Mund singt mit.`,
                    `Other scenes (${scenes.filter((x) => !x.sing).length}): only the backing, the song without vocals, with up to 2.7 s before the scene. That way hands find the beat before the edit steps in, and no other mouth sings along.`)}</li>
                </ul>
              ) : (
                <p className="warn-text small">{t('Das gewählte Videomodell nimmt den Song nicht als Ton: Die Lippen folgen dem Gesang nicht, die Bewegung nicht dem Takt; nur die Schnitte liegen auf dem Raster. Für ein Musikvideo LTX-2.5 wählen.',
                  'The chosen video model does not take the song as its sound: the lips do not follow the vocals and the motion does not follow the beat; only the cuts sit on the grid. For a music video choose LTX-2.5.')}</p>
              )}
              <p className={songSep?.status === 'error' || songSep?.missing ? 'warn-text small' : 'muted small'}>
                {songSep?.status === 'done' ? '✓ ' + t('Begleitung ohne Gesang liegt bereit.', 'The backing track without vocals is ready.')
                  : songSep?.status === 'running' ? t('Der Gesang wird getrennt (rund eine halbe Minute) …', 'The vocals are being separated (about half a minute) …')
                    : songSep?.status === 'error' ? t(`Trennen ging nicht: ${songSep.error ?? ''} Die übrigen Szenen nehmen dann ihren eigenen Ton (im Export unter der Musik).`, `Separation failed: ${songSep.error ?? ''} The other scenes then use their own sound (under the music in the export).`)
                      : songSep?.missing ? `${songSep.missing} ${t('Bis dahin nehmen die übrigen Szenen ihren eigenen Ton.', 'Until then the other scenes use their own sound.')}`
                        : t('Die Begleitung entsteht nach dem Hochladen von selbst.', 'The backing track is made automatically after the upload.')}
              </p>
              <p className="muted small">{t('Die fertigen Clips passen genau auf den Song. Rückst du ihn später im Studio, klick ins Leere der Zeitleiste und unter „Musikvideo“ auf „Alle Clips an den Song angleichen“.',
                'The finished clips fit the song exactly. If you move it later in the Studio, click an empty spot in the timeline and then "Align all clips to the song" under "Music video".')}</p>
            </div>
          )}

          {step === 'sound' && !path.song && (
            <div className="wz-form">
              {lines.length > 0 ? (
                <>
                  <label className="wz-field wz-narrow">
                    <span>{t('Sprache der Sätze', 'Language of the lines')}</span>
                    <select value={lang} onChange={(e) => setLang(e.target.value as SpeechLanguage)}>
                      {SPEECH_LANGUAGES.map((l) => <option key={l.id} value={l.id}>{l.label}</option>)}
                    </select>
                  </label>
                  {speakers.map((x) => (
                    <VoiceBlock key={x.key} speaker={x} builtIn={builtInVoice} keepsAccents={keepsAccents} language={lang} records={records} folder={projectFolder}
                      fixed={inserting && x.person?.card?.project === project!.id && x.person.card.voice}
                      onChange={(patch) => setVoice(x.key, patch)} onSample={() => speakSample(x)}
                      onSpoken={(spoken) => { if (lang === 'auto') setLang(spoken as SpeechLanguage) }} />
                  ))}
                  {speakers.some((x) => recorded(x.voice) && x.voice.kind !== 'record') && lang === 'auto' && (
                    <p className="warn-text small">{t('Für eine eigene Aufnahme die Sprache der Sätze wählen: Dann spricht Chatterbox, das echte Stimmen deutlich treuer trifft.', 'For your own recording choose the language of the lines: then Chatterbox speaks, which matches real voices much more closely.')}</p>
                  )}
                  {speakers.some((x) => !voiceFixed(x.voice)) && (
                    <p className="muted small">{t('Ohne gewählte Probe gibt der erste Satz die Stimme vor, alle weiteren klingen genauso. Gefällt sie im Studio nicht, erzeuge den ersten Satz neu.', 'Without a chosen sample the first line sets the voice, all others sound the same. If you don\'t like it in the Studio, generate the first line again.')}</p>
                  )}
                </>
              ) : (
                <p className="muted small">{t('Keine gesprochenen Sätze: Das Video bekommt die Geräusche aus dem Videomodell und, wenn du willst, Musik.', 'No spoken lines: the video gets its sounds from the video model and, if you like, music.')}</p>
              )}
              <label className="st-check">
                <input type="checkbox" checked={music} onChange={(e) => setMusic(e.target.checked)} />
                <span>{t('Musik', 'Music')}</span>
              </label>
              {music && (
                <>
                  <div className="wz-field">
                    <span>{t('Vorschläge (die Stimmung hat einen vorgewählt)', 'Suggestions (the mood picked one)')}</span>
                    <div className="wz-chips">
                      {MUSIC.map((x) => (
                        <button key={x.id} title={x.title ?? x.p} className={`wz-chip${musicText === null && musicId === x.id ? ' sel' : ''}`}
                          onClick={() => { setMusicPick(x.id); setMusicText(null) }}>{x.label}</button>
                      ))}
                    </div>
                  </div>
                  <label className="wz-field">
                    <span>{t('Musik-Prompt: ändern oder selbst schreiben', 'Music prompt: change it or write your own')}</span>
                    <textarea rows={3} value={musicText ?? musicPreset.p} onChange={(e) => setMusicText(e.target.value)} />
                  </label>
                  <p className="muted small">{t('Am besten ein Satz: Gattung, Instrumente, Schlagwerk und Stimmung, am Ende das Tempo („BPM: 90.“). Nur Instrumentalmusik, ohne Gesang. Deutscher Text wird vor dem Erzeugen ins Englische übertragen.',
                    'Best as one sentence: genre, instruments, percussion and mood, the tempo at the end ("BPM: 90."). Instrumental music only, no singing.')}</p>
                </>
              )}
            </div>
          )}

          {step === 'models' && (
            <div className="wz-form">
              {plan ? (
                <>
                  <p className="small">
                    {plan.device.name
                      ? t(`Deine Karte: ${plan.device.name}${plan.device.vram_gb ? `, ${Math.round(plan.device.vram_gb)} GB` : ''}.`, `Your card: ${plan.device.name}${plan.device.vram_gb ? `, ${Math.round(plan.device.vram_gb)} GB` : ''}.`)
                      : t('Keine Grafikkarte erkannt.', 'No graphics card detected.')}{' '}
                    {plan.device.speed && plan.device.catalog_id !== 'rtx-5060-ti-16'
                      ? t(`Im Vergleich zur gemessenen RTX 5060 Ti etwa ${plan.device.speed.toLocaleString('de-DE')}-mal so schnell.`, `About ${plan.device.speed}× the speed of the measured RTX 5060 Ti.`)
                      : ''}
                  </p>
                  {fetchBox(usedRoles, t('Noch nicht geladen. Soll ich die Modelle jetzt laden?', 'Not downloaded yet. Shall I download the models now?'))}
                  <table className="wz-table">
                    <thead><tr><th>{t('Aufgabe', 'Task')}</th><th>{t('Modell', 'Model')}</th><th>{t('Zeit', 'Time')}</th></tr></thead>
                    <tbody>
                      {openDrafts > 0 && modelRow(openDrafts === 1 ? t('Figur', 'Character') : t(`Figuren (${openDrafts})`, `Characters (${openDrafts})`), 'image', 'character', { select: true })}
                      {modelRow(t(`Startbilder (${startScenes} × 2)`, `Start images (${startScenes} × 2)`), 'image', 'start_images', { select: !openDrafts })}
                      {lines.length > 0 && modelRow(lines.length === 1 ? t('Stimme (1 Satz)', 'Voice (1 line)') : t(`Stimme (${lines.length} Sätze)`, `Voice (${lines.length} lines)`), 'speech', 'voice', { select: true })}
                      {music && modelRow(t('Musik', 'Music'), 'music', 'music', { select: true })}
                      {modelRow(way?.draft ? t(`Entwürfe (${secText(totalSeconds)} s)`, `Drafts (${secText(totalSeconds)} s)`)
                        : t(`Videos (${secText(totalSeconds)} s)`, `Videos (${secText(totalSeconds)} s)`), 'video', 'videos', { select: true })}
                      {way?.draft && planStep('finals') && (
                        <tr>
                          <td>{t('Fertig rechnen', 'Finalize')}</td>
                          <td className="muted small">{t('später im Studio, nur die Szenen, die dir gefallen', 'later in the Studio, only the scenes you like')}</td>
                          <td className="wz-time">{wayTime(planStep('finals')!.seconds)}<div className="muted small">{t('für alle', 'for all')}</div></td>
                        </tr>
                      )}
                    </tbody>
                    <tfoot><tr><td colSpan={2}>{t('Zusammen', 'Total')}</td><td className="wz-time">{fmtDuration(plan.total_seconds)}{plan.notes.includes('time_unknown') ? ' +' : ''}</td></tr></tfoot>
                  </table>
                  {mixedVoices && <p className="muted small">{t(`Sätze mit einer Aufnahme spricht ${mixedVoices}, es trifft echte Stimmen am treuesten.`, `Lines with a recording are spoken by ${mixedVoices}, it matches real voices best.`)}</p>}
                  {plan.notes.includes('time_unknown') && <p className="muted small">{t('Für ein gewähltes Modell gibt es noch keine Messung; seine Zeit fehlt in der Summe.', 'There is no measurement for a chosen model yet; its time is missing from the total.')}</p>}
                  {plan.ways.length > 1 && (
                    <div className="wz-ways" role="radiogroup" aria-label={t('So entstehen die Videos', 'How the videos are made')}>
                      <span className="wz-ways-head">{t('So entstehen die Videos', 'How the videos are made')}</span>
                      {plan.ways.map((x) => (
                        <label key={x.id} className={`wz-way${x.id === way?.id ? ' sel' : ''}`}>
                          <input type="radio" name="wz-way" checked={x.id === way?.id} onChange={() => setQuality(x.id)} />
                          <span className="wz-way-text">
                            <strong>{WAY_LABEL[x.id]}</strong>
                            <span className="muted small">{wayNote(x)}</span>
                          </span>
                          <span className="wz-way-time">
                            {wayTime(x.seconds)}
                            {x.draft && <span className="muted small">{t(`+ ${wayTime(x.final_seconds)} fertig rechnen`, `+ ${wayTime(x.final_seconds)} to finalize`)}</span>}
                          </span>
                        </label>
                      ))}
                    </div>
                  )}
                  {plan.notes.includes('vram_video') && <p className="warn-text small">{t('Das Videomodell passt nicht ganz in den Grafikspeicher und wird je Schritt nachgeladen; das kostet Zeit.', 'The video model does not quite fit into the graphics memory and is reloaded for each step; that costs time.')}</p>}
                  {plan.notes.includes('unknown_gpu') && <p className="muted small">{t('Deine Karte steht noch nicht im Hardware-Katalog; die Zeiten sind vorsichtig nach ihrer Generation geschätzt.', 'Your card is not in the hardware catalog yet; the times are cautious estimates from its generation.')}</p>}
                  {plan.notes.includes('amd_rough') && <p className="muted small">{t('Radeon: grobe Schätzung, gemessen ist bisher nur NVIDIA.', 'Radeon: rough estimate, so far only NVIDIA has been measured.')}</p>}
                  {way?.draft && <p className="muted small">{t('Im Entwurf prüfst du Bewegung, Blick und Ton. Gesichter und feine Einzelheiten werden erst beim Fertigrechnen scharf.', 'In the draft you check motion, gaze and sound. Faces and fine detail only get sharp when you finalize.')}</p>}
                  <p className="muted small">{t('Die Zeiten sind Schätzungen; nach den ersten Läufen rechnet der Assistent mit deinen echten Zeiten.', 'The times are estimates; after your first runs the assistant uses your real times.')}</p>
                </>
              ) : (
                <p className="muted small">{t('Lädt …', 'Loading …')}</p>
              )}
            </div>
          )}

          {step === 'create' && (
            <div className="wz-form">
              {board.length === 0 ? (
                <>
                  <p className="small">
                    {t(`${path.title}: ${scenes.length} Szenen, ${secText(totalSeconds)} s, ${portrait ? 'hochkant' : 'quer'}, ${filmStyle?.label ?? ''}${figures.length ? `, mit ${figures.map(figureName).join(', ')}` : ', ohne Figuren'}${lines.length ? `, ${lines.length} ${lines.length === 1 ? 'Satz' : 'Sätze'}` : ''}${music ? ', mit Musik' : ''}.`,
                      `${path.title}: ${scenes.length} scenes, ${secText(totalSeconds)} s, ${portrait ? t('hochkant', 'portrait') : t('quer', 'landscape')}, ${filmStyle?.label ?? ''}${figures.length ? t(`, mit ${figures.map(figureName).join(', ')}`, `, with ${figures.map(figureName).join(', ')}`) : t(', ohne Figuren', ', without characters')}${lines.length === 1 ? t(', 1 Satz', ', 1 line') : lines.length ? t(`, ${lines.length} Sätze`, `, ${lines.length} lines`) : ''}${music ? t(', mit Musik', ', with music') : ''}.`)}
                  </p>
                  {fetchBox(usedRoles, t('Noch nicht geladen. Soll ich die Modelle jetzt laden?', 'Not downloaded yet. Shall I download the models now?'))}
                  <div className="wz-actions-left">
                    <button className="btn primary" disabled={!!busy || missing(['image']).length > 0} onClick={build}>
                      {busy === 'build' ? t('Wird angelegt …', 'Setting up …') : t('Projekt anlegen und Startbilder erzeugen', 'Set up the project and make the start images')}
                    </button>
                    {busy === 'build' && stage && <span className="muted small">{stage}</span>}
                    {planStep('start_images')?.seconds != null && <span className="muted small">{fmtDuration(planStep('start_images')!.seconds!)}</span>}
                  </div>
                </>
              ) : (
                <>
                  <div className="wz-board">
                    {board.map((it, i) => {
                      const row = boardRow(it)
                      return (
                        <div key={it.sceneId} className="wz-board-row">
                          <span className="wz-board-num">{i + 1}</span>
                          {!it.own ? (
                            <span className="muted small">{t('setzt die Szene davor nahtlos fort', 'continues the scene before seamlessly')}</span>
                          ) : row.making ? (
                            <span className="muted small">{t('Startbild entsteht …', 'Making the start image …')}</span>
                          ) : (
                            <>
                              {row.variants.length > 0 && (
                                <div className="wz-pick wz-pick-2">
                                  {row.variants.map((a) => (
                                    <button key={a.id} className={`wz-pick-item${a.id === row.chosen ? ' sel' : ''}`} onClick={() => pick(it.sceneId, a.id)}>
                                      <img src={a.url} alt="" />
                                    </button>
                                  ))}
                                </div>
                              )}
                              {row.error && <span className="warn-text small" title={row.error}>{errorParts(row.error)[0]}</span>}
                              <button className="btn small ghost" onClick={() => again(it)} title={t('Zwei neue Startbilder für diese Szene rechnen', 'Make two new start images for this scene')}>
                                ↻ {row.error ? t('Noch einmal', 'Try again') : t('Neu', 'New')}
                              </button>
                            </>
                          )}
                        </div>
                      )
                    })}
                  </div>
                  {path.print && (
                    <p className="muted small">{t('Nach jedem fertigen Clip legt NVAI den echten Druck auf; der Clip mit Druck wird der gewählte Take. Danach im Studio die Leiste über dem Video prüfen: Rot heißt nicht gefunden, dann am Take „🏷️ Druck wiederherstellen“ mit Suchbereich.',
                      'After every finished clip NVAI puts the real print on; the clip with the print becomes the chosen take. Then check the bar above the video in the Studio: red means not found, then use "🏷️ Restore print" at the take with a search box.')}</p>
                  )}
                  {fetchBox(usedRoles, t('Für die Videos fehlt noch etwas. Soll ich es jetzt laden?', 'Something is still missing for the videos. Shall I download it now?'))}
                  <div className="wz-actions-left">
                    <button className="btn primary" disabled={!!busy || !boardReady || missing(usedRoles).length > 0} onClick={generateVideos}>
                      {!boardReady ? t('Warte auf die Startbilder …', 'Waiting for the start images …') : way?.draft ? t('Entwürfe erzeugen', 'Generate the drafts') : t('Videos erzeugen', 'Generate the videos')}
                    </button>
                    {busy === 'videos' && stage ? <span className="muted small">{stage}</span> : planStep('videos')?.seconds != null && <span className="muted small">{fmtDuration((planStep('videos')?.seconds ?? 0) + (planStep('voice')?.seconds ?? 0) + (planStep('music')?.seconds ?? 0))}</span>}
                  </div>
                </>
              )}
            </div>
          )}
          {error && <p className="warn-text small">{error}</p>}
        </div>

        <div className="wz-foot">
          <button className="btn small ghost" disabled={at === 0 || !!busy || (step === 'create' && board.length > 0)} onClick={back}>← {t('Zurück', 'Back')}</button>
          <span className="muted small">{t(`Schritt ${at + 1} von ${steps.length}`, `Step ${at + 1} of ${steps.length}`)}</span>
          {step !== 'create' && (
            <button className="btn small primary" disabled={!canNext() || !!busy} onClick={next}>{t('Weiter', 'Next')} →</button>
          )}
        </div>
      </div>
    </div>
  )
}

const ASK_KEY = 'nvai-wizard-ask'

/** Ob beim Start und bei neuen Projekten gefragt wird (Kästchen „Nicht mehr anzeigen“) */
export function wizardAskWanted(): boolean {
  try {
    return localStorage.getItem(ASK_KEY) !== 'never'
  } catch {
    return true
  }
}

/** Frage beim Start des Studios und bei einem neuen Projekt: geführt werden oder nicht */
export function WizardAsk({ onStart, onClose }: { onStart: () => void; onClose: (never: boolean) => void }) {
  const [never, setNever] = useState(false)
  const [kept] = useState(wizardKept)
  const close = (start: boolean) => {
    if (never) {
      try {
        localStorage.setItem(ASK_KEY, 'never')
      } catch {
        /* nicht speicherbar: dann fragt es beim nächsten Start wieder */
      }
    }
    if (start) onStart()
    onClose(never)
  }
  return (
    <div className="st-dialog-layer">
      <div className="st-dialog st-dialog-small wz-ask" role="dialog" aria-label={t('Assistent', 'Assistant')}>
        <h3>✨ {kept ? t('Weitermachen, wo du warst?', 'Carry on where you left off?') : t('Soll ich dich durch dein Video führen?', 'Shall I guide you through your video?')}</h3>
        <p className="small">{kept ? t('Deine Eingaben im Assistenten sind noch da.', 'Your entries in the assistant are still here.')
          : t('In sieben kurzen Schritten: Idee, Szenen und, wenn du willst, eine Figur wählst du; Modelle und Prompts schlägt der Assistent vor.', 'In seven short steps: you choose the idea, the scenes and, if you like, a character; the assistant suggests models and prompts.')}</p>
        <label className="st-check">
          <input type="checkbox" checked={never} onChange={(e) => setNever(e.target.checked)} />
          <span>{t('Nicht mehr anzeigen', 'Don\'t show again')}</span>
        </label>
        <div className="st-dialog-choices st-dialog-actions">
          <button className="btn small ghost" onClick={() => close(false)}>{t('Nein, danke', 'No, thanks')}</button>
          <button className="btn small primary" onClick={() => close(true)}>{t('Ja, führ mich', 'Yes, guide me')}</button>
        </div>
      </div>
    </div>
  )
}

/** Kurze Hinweise nach dem Assistenten: was jetzt im Studio passiert und wie es weitergeht */
export function WizardCoach({ running, missing, drafts, onClose }: {
  running: number
  /** Szenen ohne Take: Gleich nach dem Assistenten sind die Aufträge noch unterwegs, dann ist noch nichts fertig */
  missing: number
  /** Die Szenen entstehen als Entwürfe: Vor dem Export gehört „⇧ Final“ dazu */
  drafts?: boolean
  onClose: () => void
}) {
  // Bis der erste Auftrag läuft, zählen die Szenen ohne Take; danach nur noch, was läuft (abgebrochen oder fehlgeschlagen
  // heißt nicht mehr „entsteht“)
  const [seen, setSeen] = useState(false)
  useEffect(() => { if (running) setSeen(true) }, [running])
  const left = running || (seen ? 0 : missing)
  return (
    <div className="wz-coach" role="status">
      <div className="wz-coach-head">
        <strong>✨ {t('So geht es weiter', 'What happens next')}</strong>
        <button className="btn small ghost" onClick={onClose}>✕</button>
      </div>
      <ol>
        <li className={left ? 'now' : 'done'}>{left
          ? t(`Die Szenen entstehen (${left} offen). Den Fortschritt siehst du oben neben „Übernehmen“.`, `The scenes are being made (${left} left). You see the progress at the top next to "Conform".`)
          : drafts ? t('Die Entwürfe sind fertig.', 'The drafts are done.') : t('Die Szenen sind fertig.', 'The scenes are done.')}</li>
        <li>{t('Takes prüfen: eine Szene anklicken, rechts unter „Takes“. Gefällt einer nicht: „Neu erzeugen“.', 'Check the takes: click a scene, see "Takes" on the right. Don\'t like one: "Generate again".')}</li>
        {drafts && <li>{t('„⇧ Final“ an der Szene macht aus dem Entwurf den fertigen, scharfen Clip. Alle auf einmal: oben „Entwürfe fertig rechnen“.', '"⇧ Final" at the scene turns the draft into the finished, sharp clip. All at once: "Finalize … drafts" at the top.')}</li>}
        <li>{t('„Übernehmen ↓“ legt alles in den Schnitt.', '"Conform ↓" puts everything into the edit.')}</li>
        <li>{t('Format wählen und „Exportieren“.', 'Pick a format and "Export".')}</li>
        <li>{t('Für TikTok, Instagram oder Facebook: „Social …“ neben „Exportieren“ macht die Fassungen je Plattform mit Untertiteln, Begleittext und deiner Freigabe.',
          'For TikTok, Instagram or Facebook: "Social …" next to "Export" makes the versions per platform with subtitles, a post text and your approval.')}</li>
      </ol>
    </div>
  )
}
