import { LinkText } from '../components/LinkText'
import { Fragment, useEffect, useMemo, useRef, useState, type PointerEvent as RPointerEvent } from 'react'

/** Bildraster mit eigenem Scrollbereich: Ist es am Ende, scrollt das Mausrad die Seite weiter. Sonst hält Chrome die
 *  Geste im Raster fest, und mit vielen Bildern ging es nicht nach unten zum Knopf (Nutzer 22.11.2026: „ich kann nicht
 *  nach unten scrollen um es zu bestätigen“; gemessen: 5 Rastungen bewegten die Seite nur 120 px, der Rest ins Raster). */
const chained = new WeakSet<HTMLElement>()
function chainWheel(el: HTMLDivElement | null) {
  if (!el || chained.has(el)) return
  chained.add(el)
  el.addEventListener('wheel', (e) => {
    const down = e.deltaY > 0
    const atEnd = down ? el.scrollTop + el.clientHeight >= el.scrollHeight - 1 : el.scrollTop <= 0
    const page = el.closest('main.content') as HTMLElement | null
    if (!atEnd || !page || e.deltaY === 0) return
    e.preventDefault()
    page.scrollBy({ top: e.deltaY * (e.deltaMode === 1 ? 40 : e.deltaMode === 2 ? page.clientHeight : 1) })
  }, { passive: false })
}
import { api, LORA_BASE_LABEL, SPEECH_LANGUAGES, SPEECH_EXPRESSION, type ModelFeatures, type ModelSize, type SpeechLanguage, type ExpandTarget, type LoraRef, type LoraUploadResult, type Asset, type GenKind, type Health, type Job, type Mesh3DParams, type ModelInfo, type RestoreMode, type ServerEvent, type SparseAttention, type StudioChangedEvent, type StudioProjectInfo, type CastStartRefs } from '../api'
import { LoraUpload } from '../components/LoraFile'
import { CastPicker, type CastPick } from '../components/CastPicker'
import { FillRects, type Fill } from '../components/FillRects'
import { AssetView } from '../components/AssetView'
import type { Downloads } from '../downloads'
import { ContentBadge } from '../components/ContentBadge'
import { LicenseBadge, OutputBadge, licenseBlocked } from '../components/LicenseBadge'
import { ModelTip, Recommendations } from '../components/Recommendations'
import { ModelEstimate } from '../components/HardwareInfo'
import { CompareButton } from '../components/CompareStage'
import { Lightbox } from '../components/Lightbox'
import { NumSlider } from '../components/NumSlider'
import { CharacterSheetMaker } from '../components/CharacterSheetMaker'
import { VideoStillsMaker, withStillsSentence } from '../components/VideoStillsMaker'
import { FaceChoice } from '../components/FaceChoice'
import { CastWorkspace } from './Cast'
import { GreenscreenWorkspace } from './Greenscreen'
import { SingingWorkspace } from './Singing'
import { BLOCKING_WORKFLOW, BlockingGuide, blockingModel, takesBlocking } from '../components/BlockingGuide'
import { StructureFields, StructureNeeds, structureModel, structureStrength, type StructureMode } from '../components/Structure'
import { PhotoCrop } from '../components/PhotoCrop'
import { entryOf, KeepVoice, MyVoiceOptions, useMyVoices, voiceName } from '../components/myVoices'
import { AccentField, canKeepAccent, keepsAccent, ownRecording, VoiceRecorder, VoiceUpload, type Accent } from '../components/VoiceRecorder'
import { ErrorText } from '../components/ErrorText'
import { decimal, locale, t } from '../i18n'
import { startImageUse } from '../videoStart'
// Konzept „NVAI im Fluss“ (seit 0.5.42), Bildschirme B und C: Weg statt Klappen, Modell-Chip, Knopf mit Zeit, Phasen,
// nächste Schritte unter dem Ergebnis
import { sourceText, totalSeconds, useEstimates, type Estimate } from '../flow/estimate'
import { isActive, trackJob, useJob } from '../flow/jobs'
import { JobPhases } from '../flow/JobPhases'
import { ModelNeed } from '../flow/ModelNeed'
import { fmtClock, fmtEta } from '../flow/time'
import { loraShort } from '../flow/studio/logic'
import { autoFor, byPreference, canExpandPrompt, makesSound, speakingModel } from '../families'
import { MODEL_ACTIVATED, MODE_PURPOSES, fitsMode, missingChoices, modeOfJob, pickMissing, pickRunnable, type GenMode } from '../flow/generate/models'
import { ChipNumber, ChipSelect, NextSteps, RunningEta, SeedCopy, Slot, type NextStep, type SlotAsset } from '../flow/generate/parts'
import { PrintRestorePanel, printInfoOf, printVideoOf, type PrintBoxes, type PrintReplace } from '../components/PrintRestore'
import { VideoEditPanel, videoEditModel, type VideoEditChoice } from '../components/VideoEdit'
import { RemoteTag } from '../components/RemoteGpu'
import { estimateItem, FINAL_FULL_LENGTH_GB, finalPlan, finishPlan, rerunPlan, sendPlan, stagedDraft, type Plan } from '../flow/generate/plan'
import {
  aspectDiffers, closestSize, ltxFramesFor, padToAspect, sameQuality, sizeInShape, videoWays, wayDetail, wayLabel, wayNote,
  wayRules,
  type VideoWay,
} from '../flow/generate/ways'
import '../flow/generate.css'

// Dezimalzahl im Format der gewählten Sprache (Deutsch mit Komma)
const dec = (n: number, digits: number) =>
  n.toLocaleString(locale(), { minimumFractionDigits: digits, maximumFractionDigits: digits })

// Modellname ohne die Fassung: „Qwen-Image-2512 (NVFP4, volle 50 Schritte)“ → „Qwen-Image-2512“,
// „Kandinsky 6 Pro, destilliert (INT8, mit Ton)“ → „Kandinsky 6 Pro“
const shortName = (m: ModelInfo) => m.name.split(' (')[0].split(', ')[0]

/** Prompt-Fallen für LTX-2.5 (seit 1.9.8, wie server prompt_check.py): Untertitel immer, Musik, Text und Schnitte nur
 *  verneint (gewollte Musik oder Schnitte in Prosa bleiben erlaubt). Gibt die gefundenen Stellen zurück. */
const videoPromptTraps = (prompt: string): string[] => {
  const found: string[] = []
  for (const m of prompt.matchAll(/\b(sub-?titles?|captions?|closed[- ]captions?|untertitel\w*)\b/gi)) found.push(m[0])
  const neg = /\b(no|not|never|without|none|kein\w*|ohne|nie)\b[^.;!?\n]{0,40}?\b(music|soundtrack|songs?|text|lettering|logos?|watermarks?|cuts?|transitions?|musik|text\w*|schnitt\w*|logo\w*)\b/gi
  for (const m of prompt.matchAll(neg)) {
    if (!/sub-?titles?|captions?|untertitel/i.test(m[0])) found.push(m[0])
  }
  return [...new Set(found)]
}

/** Hinweise zu einem MiniMax-Prompt (wie server prompt_check.minimax_prompt_warnings): Rede ohne Worte, Verneintes,
 *  knappe Beschreibung, sonst fehlende Kamera (der Ausbau ergänzt sie). Nur die Bildbeschreibung zählt, nicht Gesprochenes, Schrift, Ton und Musik. */
const minimaxPromptHints = (prompt: string): string[] => {
  const picture = prompt.replace(/<d>[\s\S]*?<\/d>/g, ' ').replace(/["“„][^"“”\n]{1,300}["“”]/g, ' ')
    .split(/overall_soundscape:|non_diegetic_music:/)[0].split('integrated_multimodal_description:').pop() ?? ''
  const words = (picture.match(/[\p{L}\p{N}_]+/gu) ?? []).length
  if (words < 4) return []
  const out: string[] = []
  if (/\b(says|said|speaks?|talks?|talking|speaking|shouts?|shouting|yells?|whispers?|whispering|sings?|singing|replies|exclaims|mutters|sagt|spricht|ruft|schreit|flüstert|singt|fragt|antwortet)\b/i.test(picture)
    && !/<d>|["“„«「]/.test(prompt)) {
    out.push(t('Jemand spricht oder singt, aber die Worte fehlen: MiniMax macht daraus unverständliche Laute. Die Worte in '
      + 'Anführungszeichen dazuschreiben, z. B.: He says: "Good morning."',
    'Someone speaks or sings but the words are missing: MiniMax turns that into unintelligible sounds. Add the words in '
      + 'quotation marks, e.g. He says: "Good morning."'))
  }
  const neg = picture.match(/\b(?:no|not|never|without|nobody|nothing|kein\w*|ohne|nicht|nie)\b[^.;:!?<\n]{0,45}/i)
  if (neg) {
    out.push(t(`„${neg[0].trim()}“: MiniMax H3 rechnet ohne Negativprompt, Genanntes kommt eher ins Bild. Lieber beschreiben, `
      + 'was stattdessen zu sehen ist.',
    `“${neg[0].trim()}”: MiniMax H3 has no negative prompt, whatever is named tends to appear. Better describe what is there `
      + 'instead.'))
  }
  // Hält der Text den Ausschnitt fest, hält MiniMax auch die Figur fest (gemessen); wie prompt_check.py
  const frozen = picture.match(/\b(?:stays?|remains?|keeps?) (?:exactly )?(?:the|at the) same size\b[^.]*/i)
  const lively = picture.match(/\b(screams?|screaming|sings?|singing|dances?|dancing|races?|racing|chases?|fights?|fighting|roars?|explodes?|headbang\w*|punk|rock|concert|shouts?|shouting|jumps?|jumping)\b/i)
  if (frozen && lively) {
    out.push(t(`„${frozen[0].trim().slice(0, 80)}“ hält bei MiniMax auch die Figur fest. Für eine lebhafte Szene („${lively[0]}“) weglassen, `
      + 'Mimik und Oberkörper mit Tempo beschreiben: „The camera shakes strongly with the car from beginning to end.“',
    `“${frozen[0].trim().slice(0, 80)}” also freezes the person in MiniMax. For a lively scene (“${lively[0]}”) leave it out and describe `
      + 'face and upper body with a pace: “The camera shakes strongly with the car from beginning to end.”'))
  }
  if (words >= 60 && !/\b(camera|static shot|tracking shot|arc shot|zooms?|push(?:es)? in|pulls? out|pans?|tilts?|drone|pov|handheld|kamera\w*|schwenk\w*)\b/i.test(picture)) {
    out.push(t('Die Kamera ist nicht genannt, MiniMax wählt dann selbst. Ruhig: „The camera holds a static shot.“ Mitfahrend: '
      + '„… moves rigidly with the car, so the driver stays the same size in the same place for the whole shot.“ Lebhaft: '
      + '„The camera shakes strongly with the car from beginning to end.“',
    'The camera is not named, so MiniMax decides. Calm: “The camera holds a static shot.” Travelling: “… moves rigidly with '
      + 'the car, so the driver stays the same size in the same place for the whole shot.” Lively: “The camera shakes strongly '
      + 'with the car from beginning to end.”'))
  }
  if (words < 60) {
    out.push(t(`Knappe Bildbeschreibung (${words} Wörter): Was offen bleibt, erfindet MiniMax. „Prompt ausbauen“ beschreibt `
      + 'Szene oder Startbild ausführlich im MiniMax-Format (rund 15 s).',
    `Short picture description (${words} words): MiniMax invents what is left open. “Expand prompt” describes the scene or the `
      + 'start image in detail in the MiniMax format (about 15 s).'))
  }
  return out
}

// "restore" (seit 0.5.11) erzeugt nichts Neues, sondern bessert ein Foto aus: eigener Reiter, eigener Endpunkt.
// "cast" (seit 1.9.0): Charakterblätter, eigener Reiter mit eigener Oberfläche (panels/Cast.tsx)
// "greenscreen" (seit 1.9.3): Startbild aus Greenscreen, eigener Reiter (panels/Greenscreen.tsx), nur CPU
// "singing" (seit 1.11.0): ein Lied mit der eigenen Stimme, eigener Reiter (panels/Singing.tsx)
type Mode = GenKind | 'restore' | 'cast' | 'greenscreen' | 'singing'
/** Reiter mit eigener Oberfläche in beiden Spalten */
const ownPanel = (m: Mode) => m === 'cast' || m === 'greenscreen' || m === 'singing'

// Erst, was entsteht, dann die Werkzeuge dafür (tool); „Blocking“ kommt in der Leiste als weiteres Werkzeug dazu
const MODES: { id: Mode; label: string; icon: string; tool?: boolean }[] = [
  { id: 'image', label: t('Bild', 'Image'), icon: '▣' },
  { id: 'video', label: t('Video', 'Video'), icon: '▶' },
  { id: 'audio', label: t('Audio', 'Audio'), icon: '♪' },
  { id: 'speech', label: t('Sprache', 'Speech'), icon: '❝' },
  { id: '3d', label: '3D', icon: '◈' },
  { id: 'cast', label: t('Charakterblätter', 'Character sheets'), icon: '☺', tool: true },
  { id: 'greenscreen', label: t('Greenscreen', 'Green screen'), icon: '◧', tool: true },
  { id: 'restore', label: t('Restaurieren', 'Restore'), icon: '✦', tool: true },
  { id: 'singing', label: t('Gesang', 'Singing'), icon: '♫', tool: true },
]

// Bildauswahl: so viele Bilder und Uploads zeigen und je Klick auf „Weitere laden“ dazunehmen.
const SOURCE_PAGE = 50
/** Videos zum Verlängern, als Layout und für die Person: je Seite */
const VIDEO_PAGE = 40
const NO_PICKS: CastPick[] = []
/** Je Reiter das empfohlene Modell, das der Knopf dort gerade lädt: lesen (ohne id), merken, löschen (null) */
function recLoading(mode: string, id?: string | null): string | undefined {
  try {
    const all = (JSON.parse(sessionStorage.getItem('nvai-generate-rec-loading') || '{}') ?? {}) as Record<string, string>
    if (id === undefined) return all[mode]
    if (id) all[mode] = id
    else delete all[mode]
    sessionStorage.setItem('nvai-generate-rec-loading', JSON.stringify(all))
  } catch {
    /* privates Fenster: dann bleibt die bisherige Wahl */
  }
  return undefined
}
/** Wie FLUX 3 & Co. Referenzbilder im Prompt nennen (Zwilling: cast.ORDINALS) */
const ORDINAL = ['first', 'second', 'third', 'fourth', 'fifth', 'sixth', 'seventh', 'eighth', 'ninth', 'tenth']

// Allgemeine Formate, alle rund 1 Megapixel. Das Format folgt der Silhouette: ein
// stehender Mensch im Quadrat verliert eher Beine und bekommt weniger Pixel für die
// Teile, auf die es ankommt. Modelle mit eigenen Empfehlungen (Qwen nativ, FLUX 3
// bis 4 MP) bringen weitere über features.sizes mit.
const IMAGE_SIZES = [
  { label: t('832 × 1216 — Figuren, Soldaten', '832 × 1216 — figures, soldiers'), w: 832, h: 1216 },
  { label: t('896 × 1152 — Figuren, moderat', '896 × 1152 — figures, moderate'), w: 896, h: 1152 },
  { label: t('1024 × 1024 — Objekte, Icons', '1024 × 1024 — objects, icons'), w: 1024, h: 1024 },
  { label: t('1216 × 832 — Fahrzeuge quer', '1216 × 832 — vehicles, landscape'), w: 1216, h: 832 },
  { label: t('1344 × 768 — breit, Panorama', '1344 × 768 — wide, panorama'), w: 1344, h: 768 },
  { label: t('512 × 512 — Icon/Tile', '512 × 512 — icon/tile'), w: 512, h: 512 },
]

/** Startbilder im Projektformat enden darauf (Assistent: ohne den Satz Balken in 4 von 12 Bildern) */
const FILL_FRAME = 'The picture fills the whole frame from edge to edge.'

const SAMPLERS = ['euler', 'dpmpp_2m', 'dpmpp_2m_sde', 'dpmpp_3m_sde', 'uni_pc', 'ddim']
// karras und exponential fehlen bewusst: sie quetschen die formgebende Phase in
// wenige Riesenschritte und verschlimmern genau die Deformationen, um die es geht.
const SCHEDULERS = ['simple', 'normal', 'sgm_uniform', 'beta', 'ddim_uniform']

const VIDEO_SIZES = [
  { label: t('832 × 480 (Wan-Standard)', '832 × 480 (Wan default)'), w: 832, h: 480 },
  { label: t('768 × 512 (Kandinsky)', '768 × 512 (Kandinsky)'), w: 768, h: 512 },
  { label: t('640 × 640 (quadratisch)', '640 × 640 (square)'), w: 640, h: 640 },
  { label: t('480 × 832 (Hochformat)', '480 × 832 (portrait)'), w: 480, h: 832 },
  { label: t('1280 × 720 (720p, langsam)', '1280 × 720 (720p, slow)'), w: 1280, h: 720 },
]

// Person aus einem Foto: Ergebnisse erkennt man am festen Anfang des Prompts, ihr Gesicht stammt aus
// meta.reference_asset_ids[0]. Neue Versuche nehmen immer dieses Foto und nie ein Ergebnis (Nutzer 23.11.2026: „jedes
// weitere Versuch macht er nur schlimmer“: das erste Ergebnis wurde Startbild und damit Vorlage, FLUX malte jedes Mal
// die Runde davor nach, das Gesicht verlor mit jedem Durchgang, zuerst die Augen).
// Unter Bild (seit 23.11.2026) ohne „Cinematic film still.“: Dort bestimmt die Rolle den Stil, ohne Angabe wird es bei
// FLUX 3 ein Foto. Erkannt werden beide Anfänge.
const PERSON_IMAGE_HEAD = 'The person from the first image'
const PERSON_HEAD = `Cinematic film still. ${PERSON_IMAGE_HEAD}`
const isPersonResult = (a?: Asset | null) => !!a && a.kind === 'image'
  && (a.prompt || '').replace(/^Cinematic film still\. /, '').startsWith(PERSON_IMAGE_HEAD)

// Personen brauchen Pixel: In 864 × 480 ist der Kopf in einer Halbtotalen nur ~150 px hoch, die Augen verformen sich.
// Startbilder für kleine Videoformate deshalb mit mindestens ~0,9 MP im selben Seitenverhältnis;
// die Videomodelle ziehen das Startbild selbst auf ihr Format (ImageScale, lanczos).
function personSize(w: number, h: number): { w: number; h: number } {
  if (w * h >= 880_000) return { w, h }
  for (const k of [1.25, 1.5, 1.75, 2, 2.5, 3]) {
    const W = w * k
    const H = h * k
    if (Number.isInteger(W / 16) && Number.isInteger(H / 16) && W * H >= 880_000) return { w: W, h: H }
  }
  const k = Math.sqrt(921_600 / (w * h))
  return { w: Math.round((w * k) / 16) * 16, h: Math.round((h * k) / 16) * 16 }
}

const PLACEHOLDER: Record<Mode, string> = {
  cast: '',
  greenscreen: '',
  singing: '',
  image: 'stylized fantasy sword, game asset, orthographic, clean background',
  audio: 'footsteps on gravel, close mic, dry, no music',
  video: 'a torch flickering in a dark stone corridor, slow camera push in',
  '3d': 'a weathered stone gargoyle',
  speech: t('Willkommen in der alten Mühle. Hier wurde früher Korn gemahlen, heute erzählt sie Geschichten.',
    'Welcome to the old mill. Grain used to be ground here, today it tells stories.'),
  restore: '',
}

// Was "Prompt ausbauen" je Reiter daraus macht -- steht im Tooltip des Knopfs.
const EXPAND_TIP: Record<Mode, string> = {
  cast: '',
  greenscreen: '',
  singing: '',
  image: t('Aus „a medieval blacksmith“ wird eine ganze Schmiede: Esse, Amboss, Funken, Licht.',
    'Turns “a medieval blacksmith” into a whole forge: hearth, anvil, sparks, light.'),
  video: t('Ergänzt Bewegung, Kamerafahrt, Ort und Licht; bei LTX-2.5 auch den Ton, mit Startbild nur die Bewegung.',
    'Adds motion, camera move, setting and light; with LTX-2.5 also the sound, with a start image only the motion.'),
  audio: t('Stable Audio: Klang-Tags (Quelle, Material, Raum, Mikrofon). Stable Audio 3: ein Satz mit Gattung, Instrumenten, Stimmung und BPM.',
    'Stable Audio: sound tags (source, material, room, microphone). Stable Audio 3: one sentence with genre, instruments, mood and BPM.'),
  '3d': t('Beschreibt ein einzelnes, geschlossenes Objekt ohne Boden und Schatten, so wie die 3D-Modelle es brauchen.',
    'Describes a single closed object without floor or shadow, the way the 3D models need it.'),
  speech: '',
  restore: '',
}

// Wie mcp_server.MESH_PROMPT_SUFFIX / MESH_NEGATIVE: was ein Bild für die Mesh-Rekonstruktion braucht.
const MESH_SUFFIX = 'Show the complete object, including any base or plinth that belongs to it, as a '
  + 'single subject, centered and fully visible. It floats in empty space against a plain, flat light '
  + 'grey background, lit by even, diffuse, shadowless studio light. Product shot.'
const MESH_NEGATIVE = 'cast shadow, drop shadow, floor, ground plane, table surface, room, landscape, '
  + 'environment, background objects, multiple objects, cropped, text, watermark'

const HINT: Record<Mode, string> = {
  cast: '',
  greenscreen: '',
  singing: '',
  image: '',
  audio: t(
    'Stable Audio: Klang beschreiben (SFX). Stable Audio 3: Musik in einem Satz, ohne Gesang.',
    'Stable Audio: describe the sound (SFX). Stable Audio 3: music in one sentence, no vocals.',
  ),
  video: t(
    'Bewegung mitbeschreiben — je genauer, desto stabiler der Clip.',
    'Describe the motion too — the more precise, the more stable the clip.',
  ),
  '3d': t(
    'Ein einzelnes Objekt ohne Untergrund und Schlagschatten. Ein Sockel, der zum Objekt '
      + 'gehört, darf bleiben. TRELLIS.2 und TripoSG arbeiten rein bildbasiert — was im Bild '
      + 'steht, landet im Mesh.',
    'A single object without ground or cast shadow. A base that belongs to the object '
      + 'may stay. TRELLIS.2 and TripoSG work purely from the image — whatever is in the '
      + 'image ends up in the mesh.',
  ),
  speech: t('Der Text wird so gesprochen, wie er dasteht; Satzzeichen setzen Pausen.',
    'The text is spoken as written; punctuation sets the pauses.'),
  restore: '',
}

/** Was an einem Modell eingestellt war; Generieren merkt es sich je Reiter und Modell, solange die Seite offen ist */
interface Kept {
  imgSize?: ModelSize; batch?: number; cfg?: string; sampler?: string; scheduler?: string
  seconds?: number
  vidSize?: ModelSize; ltxSeconds?: number; ltxFps?: number; fps?: number; frames?: number
  sparse?: SparseAttention | ''; int8?: boolean
  /** Das Format wurde selbst gewählt (nicht von der Vorwahl des Modells) */
  chosen?: boolean
}

interface Props {
  health: Health | null
  event: ServerEvent | null
  downloads: Downloads
  /** zählt hoch, wenn eine LoRA hinzukam, zugeordnet oder gelöscht wurde (auch per MCP): Modellliste neu laden */
  modelsVersion?: number
  onShowModels: () => void
  /** Auftragsleiste „Zeigen“ (Konzept „NVAI im Fluss“, Bildschirm F): diesen Auftrag samt Ergebnis zeigen, den Reiter
   *  passend umschalten; n zählt bei jedem Klick hoch */
  focus?: { jobId: string; n: number } | null
  /** Willkommen-Bildschirm: mit diesem Reiter anfangen; n zählt bei jedem Klick hoch */
  preset?: { mode: Mode | 'blocking'; n: number; projectId?: string; cardId?: string } | null
  /** „Ins Studio“ unter einem Ergebnis: das Projekt öffnen, die neue Szene gewählt */
  onOpenStudio?: (projectId: string, sceneId?: string | null) => void
  /** Studio-Projekt geändert (Charakterblätter laden ihre Karten neu) */
  studioEvent?: StudioChangedEvent | null
  /** Der Reiter bleibt beim Wechsel bestehen: Beim Zurückkommen die Projekte samt ihrem Aussehen neu laden */
  visible?: boolean
}

// Was nach dem ersten Auftrag nur noch rechnet (JobPhases: „… braucht nur die Rechenzeit“), je Reiter schon übersetzt
const NEXT_TEXT: Record<Mode, string> = {
  cast: '',
  greenscreen: '',
  singing: '',
  image: t('das nächste Bild', 'the next image'),
  video: t('das nächste Video', 'the next video'),
  audio: t('der nächste Ton', 'the next sound'),
  speech: t('der nächste Satz', 'the next line'),
  '3d': t('das nächste Mesh', 'the next mesh'),
  restore: t('das nächste Foto', 'the next photo'),
}

/** Kurzer Titel für eine Szene im Studio: die ersten Wörter des Prompts */
function sceneTitle(a: Asset): string {
  const text = String(a.meta?.text || a.prompt || a.meta?.original_name || a.filename)
    .replace(/^Cinematic film still\. /, '').replace(/\s+/g, ' ').trim()
  const words = text.split(' ').slice(0, 6).join(' ')
  return words.length > 48 ? `${words.slice(0, 46)}…` : words
}

/** Kurzer Name eines Assets für einen Platz („Startbild: Holzfass …“) */
function assetName(a: Asset): string {
  const text = String(a.prompt || a.meta?.original_name || a.filename).replace(/^Cinematic film still\. /, '')
  return text.length > 60 ? `${text.slice(0, 58)}…` : text
}

/** Holt ein Element in den sichtbaren Bereich, wenn sein Anfang nicht schon gut zu sehen ist */
function bringIntoView(el: Element | null | undefined) {
  if (!el) return
  const r = el.getBoundingClientRect()
  if (!r.width && !r.height) return // ausgeblendet (anderer Reiter)
  const box = (el.closest('main.content') as HTMLElement | null)?.getBoundingClientRect()
  const top = box?.top ?? 0
  const bottom = box?.bottom ?? window.innerHeight
  if (r.top >= top && r.top <= bottom - Math.min(r.height, 220)) return
  let smooth = true
  try {
    smooth = !window.matchMedia('(prefers-reduced-motion: reduce)').matches
  } catch {
    /* alter Browser: weich scrollen */
  }
  el.scrollIntoView({ block: 'start', behavior: smooth ? 'smooth' : 'auto' })
}

/** Hochgeladene Dateien, die als Quellbild taugen */
const IMAGE_FILE = /\.(png|jpe?g|webp|bmp|gif|tiff?)$/i
/** Masken, die die Seite selbst hochlädt (Fläche füllen, Etikett beim Produktdruck): keine Ausgangsbilder (seit 1.9.2) */
const APP_MASK = /^(fill|label)_mask\.png$/

// Bild erweitern ohne eigenen Prompt (Nutzer 22.11.2026: „wenn ich nur extend will dann lieber neuen button
// einblenden“): neutral, damit nichts erfunden wird; FLUX 3 ergaenzt die Beschreibung aus dem Vorlagenbild selbst
const EXTEND_PROMPT = 'The same scene continues seamlessly beyond the edges, in the same style, with the same lighting '
  + 'and the same perspective.'

export function GeneratePanel({ health, event, downloads, modelsVersion = 0, onShowModels, focus, preset, onOpenStudio,
  studioEvent, visible = true }: Props) {
  const [mode, setModeRaw] = useState<Mode>('image')
  // Eigener Eintrag „Blocking“ (Nutzer 6.12.2026: „der Block feature ist ein bisschen zu versteckt … unter generieren es
  // als eigenen topic eintrag eintragen mit allen hilfe tools dafür und tipps“): rechnet wie Video, zeigt aber nur
  // Modelle, die ein Blocking nehmen, nur den Weg „Layout/Blocking“ und die Hilfe (BlockingGuide) darüber. Modell und Weg
  // von Video kommen beim Verlassen zurück.
  const [blocking, setBlocking] = useState(false)
  const videoBefore = useRef<{ model: string; way: VideoWay; size: ModelSize } | null>(null)
  const [models, setModels] = useState<ModelInfo[]>([])
  const [modelId, setModelId] = useState<Record<Mode, string>>({
    image: '', audio: '', speech: '', video: '', '3d': '', restore: '', cast: '', greenscreen: '', singing: '',
  })

  const [prompt, setPrompt] = useState('')
  const [negative, setNegative] = useState('')
  // Kandinsky 6 (seit 0.5.25): was zu hören ist, getrennt von der Bildbeschreibung (features.audio_prompt)
  const [audioPrompt, setAudioPrompt] = useState('')
  const [seconds, setSeconds] = useState(10)
  const [imgSize, setImgSize] = useState<ModelSize>(IMAGE_SIZES[0])
  const [vidSize, setVidSize] = useState<ModelSize>(VIDEO_SIZES[0])
  const [frames, setFrames] = useState(49)
  const [fps, setFps] = useState(16)
  // LTX-2.5: Länge in Sekunden statt Frames, und die Zusatzwege (features des Modells)
  const [ltxSeconds, setLtxSeconds] = useState(5)
  const [ltxFps, setLtxFps] = useState(24)
  const [autoDuration, setAutoDuration] = useState(false)
  const [endId, setEndId] = useState('')
  // Konzept „NVAI im Fluss“, Bildschirm B: der Weg (Nur Text, Mit Startbild, Start und Ende, Schleife, Layout-Video,
  // Verlängern) statt einzelner Klappen; was nicht zum Weg passt, wirkt nicht (flow/generate/ways.ts). Die Schleife ist
  // seitdem ein Weg und kein eigener Schalter mehr.
  const [way, setWay] = useState<VideoWay>('text')
  // Welche Auswahl unter den Plätzen des Wegs offen ist
  const [slotOpen, setSlotOpen] = useState<'start' | 'end' | 'layout' | 'extend' | 'talk' | 'sound' | null>(null)
  // 🗣️ Sprechendes Foto (seit 1.8.0): mit einem Foto wird aus „Text sprechen“ ein sprechendes Foto; talkAudio = eine
  // vorhandene Aufnahme statt eines neuen Textes (nächster Schritt unter einer Sprachaufnahme)
  const [talkPhoto, setTalkPhoto] = useState('')
  const [talkAudio, setTalkAudio] = useState<{ id: string; name: string } | null>(null)
  const [talkQuality, setTalkQuality] = useState<'full' | 'fast'>('full')
  const talkFileRef = useRef<HTMLInputElement>(null)
  const [quality, setQuality] = useState<'standard' | 'dfr'>('standard')
  // DFR ist die Vorgabe, sobald das Detail-LoRA installiert ist (Nutzer, 24.10.: "die höhere Qualität
  // immer bevorzugen, aber darauf hinweisen"), bis jemand die Qualität selbst umstellt.
  const qualityTouched = useRef(false)
  const chooseQuality = (q: 'standard' | 'dfr') => {
    qualityTouched.current = true
    setQuality(q)
  }
  const [temporal, setTemporal] = useState(false)
  // Entwurf zuerst (seit 1.10.0): nur die erste Stufe des Clips, „⇧ Final“ darunter rechnet daraus weiter
  const [draftFirst, setDraftFirst] = useState(false)
  // Schnell dekodieren (seit 1.7.0): Faltungs-VAE statt Diffusions-Decoder, nur LTX-2.5 mit features.fast_decode
  const [fastDecode, setFastDecode] = useState(false)
  const [audioId, setAudioId] = useState('')
  const [audioAssets, setAudioAssets] = useState<Asset[]>([])
  // „Ton vorgeben“: eigene Aufnahme hochladen (seit 1.9.3; ein Tester fand für seine Originalaufnahme keinen Weg)
  const soundInput = useRef<HTMLInputElement>(null)
  const [soundBusy, setSoundBusy] = useState(false)
  // Sprecherstimme (seit 0.5.21): Stimme beschreiben oder aus einer Aufnahme übernehmen
  // beschreiben, selbst aufnehmen (seit 1.10.1) oder aus einer vorhandenen Aufnahme; jede Wahl merkt sich ihre Aufnahme
  const [voiceMode, setVoiceMode] = useState<'design' | 'record' | 'clone'>('design')
  const [ownVoice, setOwnVoice] = useState('')
  const [accent, setAccent] = useState<Accent>('keep')
  const [voiceDesc, setVoiceDesc] = useState('')
  const [voiceAsset, setVoiceAsset] = useState('')
  const [voiceText, setVoiceText] = useState('')
  const [speechLang, setSpeechLang] = useState<SpeechLanguage>('auto')
  // Chatterbox (seit 1.9.8): Takes und Ausdruck
  const [speechTakes, setSpeechTakes] = useState(3)
  const [speechExpr, setSpeechExpr] = useState<'calm' | 'lively' | 'tense'>('calm')
  const [voiceRefs, setVoiceRefs] = useState<Asset[]>([])
  const ownVoices = useMyVoices()
  // Video verlängern (seit 0.5.10): ein vorhandenes Video fortsetzen, sein letzter Frame wird Startbild
  const [extendId, setExtendId] = useState('')
  // Layout-To-Render (seit 0.5.36): Layout-Video (erzeugt oder hochgeladen)
  const [guideId, setGuideId] = useState('')
  const [layoutUploads, setLayoutUploads] = useState<Asset[]>([])
  const videoInput = useRef<HTMLInputElement>(null)
  /** Wohin das hochgeladene Video kommt: Layout-Video oder Video zum Verlängern */
  const videoTo = useRef<'layout' | 'extend'>('layout')
  // Endbild des Wegs „Start und Ende“ hochladen
  const endFileRef = useRef<HTMLInputElement>(null)
  // Breite der Einstellungen ziehen wie die Spalten im Studio (Nutzer 22.11.2026: „den abstand zwischen linken und
  // rechten bereich im generieren … verschieben können wie in studio fenstern“); Doppelklick stellt sie zurück
  const splitRef = useRef<HTMLDivElement>(null)
  const [leftWidth, setLeftWidth] = useState<number | null>(() => {
    try {
      const v = Number(localStorage.getItem('nvai-generate-left'))
      return v >= 320 ? v : null
    } catch {
      return null
    }
  })
  const dragSplit = (e: RPointerEvent) => {
    const box = splitRef.current?.getBoundingClientRect()
    if (!box) return
    e.preventDefault()
    ;(e.target as HTMLElement).setPointerCapture(e.pointerId)
    const move = (ev: PointerEvent) => {
      const w = Math.round(Math.min(box.width - 340, Math.max(340, ev.clientX - box.left - 4)))
      setLeftWidth(w)
      try { localStorage.setItem('nvai-generate-left', String(w)) } catch { /* privates Fenster: nur diese Sitzung */ }
    }
    const up = () => {
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', up)
    }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', up)
  }
  const resetSplit = () => {
    setLeftWidth(null)
    try { localStorage.removeItem('nvai-generate-left') } catch { /* egal */ }
  }
  const [videoAssets, setVideoAssets] = useState<Asset[]>([])
  const [motionSpeed, setMotionSpeed] = useState(1)
  // Verlustfreie Kopie jedes Videos (FFV1/MKV) für Schnitt und Studio-Export; kostet Platz, deshalb abschaltbar
  const [master, setMasterState] = useState(() => {
    try {
      return localStorage.getItem('nvai-video-master') !== '0'
    } catch {
      return true
    }
  })
  const setMaster = (on: boolean) => {
    setMasterState(on)
    try {
      localStorage.setItem('nvai-video-master', on ? '1' : '0')
    } catch {
      /* privates Fenster */
    }
  }
  // Ablegen in (seit 0.5.15, Nutzer 27.10.2026: „neu generierte Assets für das Projekt wie Referenzbilder gleich im
  // Projektordner“): Verlauf oder der Ordner eines Studio-Projekts, gemerkt im Browser; ein gelöschtes Projekt fällt
  // auf den Verlauf zurück
  const [projects, setProjects] = useState<StudioProjectInfo[]>([])
  const [target, setTarget] = useState(() => {
    try {
      return localStorage.getItem('nvai-generate-project') ?? ''
    } catch {
      return ''
    }
  })
  const refreshProjects = () => {
    api.studioProjects().then(setProjects).catch(() => {})
  }
  useEffect(() => {
    if (visible) refreshProjects()
  }, [visible])
  const projectId = projects.some((x) => x.id === target) ? target : ''
  // Karten gehören zu einem Projekt: ohne eigene Wahl das Projekt, das im Studio offen ist (seit 1.10.0)
  const castProject = projectId || (projects.find((x) => {
    try {
      return x.id === localStorage.getItem('nvai-studio-project')
    } catch {
      return false
    }
  })?.id ?? '')
  const chooseProject = (id: string) => {
    setTarget(id)
    try {
      localStorage.setItem('nvai-generate-project', id)
    } catch {
      /* privates Fenster */
    }
  }
  const [multishot, setMultishot] = useState(false)
  // Person aus einem Foto (seit 0.5.8): Rolle, in der FLUX 3 die Person aus dem Startbild zeigen soll
  const [roleText, setRoleText] = useState('')
  // Modell dafür (seit 23.11.2026 wählbar, Nutzer: „auch andere modelle als flux3 auswählen können“), das Foto mit dem
  // Gesicht (aufgelöst aus dem Startbild) und der Dialog zum Zuschneiden
  const [personModelId, setPersonModelId] = useState(() => {
    try {
      return localStorage.getItem('nvai-person-model') || ''
    } catch {
      return ''
    }
  })
  const [facePhoto, setFacePhoto] = useState<{ id: string; asset: Asset | null } | null>(null)
  const [cropOpen, setCropOpen] = useState(false)
  // Unter Bild hat der Abschnitt eine eigene Fotoauswahl: Das Quellbild dort gehört zum Überarbeiten (img2img)
  const [personPhotoId, setPersonPhotoId] = useState('')
  const personFileRef = useRef<HTMLInputElement>(null)
  // „Schritte“ gelten für das Modell, bei dem sie eingetragen sind (bis 1.9.15 gingen sie in jedes Modell und jeden Reiter
  // mit: 30 Schritte für ein Bild machten aus einem Video mit 4 Schritten eins mit 30)
  const [stepsBy, setStepsBy] = useState<Record<string, string>>({})
  const [seed, setSeed] = useState('')
  const [batch, setBatch] = useState(1)
  // Varianten beim Restaurieren, getrennt von der Anzahl der Bilder (acht Entwürfe wurden sonst vier Restaurierungen)
  const [variants, setVariants] = useState(1)
  // Foto restaurieren: Schritte (Schäden, Farbe, Schärfe) und Hinweise an FLUX 3
  const [restoreRepair, setRestoreRepair] = useState(true)
  const [restoreMode, setRestoreMode] = useState<RestoreMode>('auto')
  const [restoreColorize, setRestoreColorize] = useState(false)
  const [restoreSharpen, setRestoreSharpen] = useState(false)
  const [restoreScale, setRestoreScale] = useState(2)
  const [restoreNotes, setRestoreNotes] = useState('')

  // Bild: Feineinstellung
  const [cfg, setCfg] = useState('')
  const [sampler, setSampler] = useState('')
  const [scheduler, setScheduler] = useState('')
  const [hires, setHires] = useState(false)
  const [hiresScale, setHiresScale] = useState(1.25)
  const [hiresDenoise, setHiresDenoise] = useState(0.45)
  const [useSource, setUseSource] = useState(false)
  const [denoise, setDenoise] = useState(0.5)
  const [outpaintOn, setOutpaintOn] = useState(false)
  // Fläche füllen (seit 1.9.2): Rechtecke auf dem Ausgangsbild ergeben die Maske (weiß = neu); beide bleiben beim Wechsel
  // des Reiters stehen und gelten nur für dieses Ausgangsbild
  const [fillOn, setFillOn] = useState(false)
  // Aufbau nach Vorlage (seit 1.11.0, ControlNet): eigener Haken neben Überarbeiten, Erweitern und Füllen, immer nur einer
  const [structOn, setStructOn] = useState(false)
  const [structId, setStructId] = useState('')
  const [structMode, setStructMode] = useState<StructureMode>('canny')
  /** null = Vorwahl zur Art der Vorlage */
  const [structOwn, setStructOwn] = useState<number | null>(null)
  const structStrength = structOwn ?? structureStrength(structMode)
  /** Modell vor dem Haken, falls er es gewechselt hat: Ohne Haken kommt es zurück */
  const structBefore = useRef<string | null>(null)
  const [fill, setFill] = useState<Fill | null>(null)
  // Feineinstellung (seit 1.9.2): Startbild-Kompression für LTX (null = Vorgabe 33) und Größe der Referenzbilder
  // (null = Vorwahl des Modells: FLUX 3 0,5 MP für neue Bilder, 1 MP beim Bearbeiten, Füllen, Erweitern)
  const [imgComp, setImgComp] = useState<number | null>(null)
  const [refMp, setRefMp] = useState<number | null>(null)
  const [pad, setPad] = useState({ left: 0, top: 0, right: 0, bottom: 0 })
  const [srcDims, setSrcDims] = useState<{ w: number; h: number; url: string } | null>(null)
  const [advanced, setAdvanced] = useState(false)
  // FLUX 3: Upsampler und Referenzbilder (Reihenfolge = "the first image", ...)
  const [upsample, setUpsample] = useState(true)
  const [refIds, setRefIds] = useState<string[]>([])
  // Figuren aus dem Projekt (seit 1.9.0): ihre Referenzen stehen vor den übrigen, dazu LoRAs und Gesichtsvorlagen. Die Wahl
  // merkt sich Generieren je Projekt (seit 1.9.16), was der Server daraus macht, gilt nur für das Projekt der Anfrage
  const [castPicks, setCastPicks] = useState<Record<string, CastPick[]>>({})
  const [castFound, setCastFound] = useState<{ project: string; refs: CastStartRefs } | null>(null)
  const castRefs = castFound && castFound.project === projectId ? castFound.refs : null
  const [projectFormat, setProjectFormat] = useState<{ width: number; height: number } | null>(null)
  // Für loadSources, das auch aus älteren Effekten heraus läuft: die aktuelle Auswahl
  const refIdsRef = useRef(refIds)
  refIdsRef.current = refIds
  const [loraPicks, setLoraPicks] = useState<LoraRef[]>([])
  // Beschleuniger für Videomodelle, die sie kennen (MiniMax H3); beim Wechsel aufs Modell mit dessen Empfehlung belegt
  const [sparse, setSparse] = useState<SparseAttention | ''>('')
  // MiniMax H3 FL2VA (seit 1.9.14): Prompt im Format von MiniMax senden (minimax_prompt.py); gemessen schärfere Gesichter
  const [mmFormat, setMmFormat] = useState(true)
  const [int8, setInt8] = useState(false)
  // "Prompt ausbauen": vorheriger Prompt zum Zurücknehmen, Laufzeit der letzten Runde
  const [expanding, setExpanding] = useState(false)
  const [promptBefore, setPromptBefore] = useState<string | null>(null)
  // Was zuletzt ausgebaut wurde und wofür (seit 1.8.1): Das 3D-Quellbild lässt seinen Zusatz nur bei einem für 3D
  // ausgebauten, unveränderten Prompt weg; vorher galt jeder einmal ausgebaute Prompt, bis „Zurück“
  const [expandedAs, setExpandedAs] = useState<{ text: string; target: string } | null>(null)
  // Nach „Zurück zum eigenen Prompt“ der ausgebaute Text, auch ein schon bearbeiteter: ein Klick holt ihn wieder
  const [promptAfter, setPromptAfter] = useState<string | null>(null)
  const promptNow = useRef(prompt)  // der aktuelle Prompt für Antworten, die erst später kommen
  promptNow.current = prompt
  const [expandSecs, setExpandSecs] = useState<number | null>(null)

  // 3D
  const [sourceImages, setSourceImages] = useState<Asset[]>([])
  const [sourceId, setSourceId] = useState<string>('')
  // Vom Laden vorgewählt (neuestes Bild), nicht vom Nutzer: Unter Video gilt das nicht als Startbild (Nutzer 23.11.2026
  // nach dem Neuladen: „Nichts vorauswählen“; sonst stand bei „Person aus einem Foto“ schon ein Foto)
  const sourceAuto = useRef(false)
  const pickSource = (id: string) => {
    sourceAuto.current = false
    setSourceId(id)
  }
  const [faces, setFaces] = useState('')
  const [textureSize, setTextureSize] = useState(2048)
  const [bgMode, setBgMode] = useState<'birefnet' | 'flood' | 'alpha'>('birefnet')
  const [cleanSpecks, setCleanSpecks] = useState(true)
  const [projectFront, setProjectFront] = useState(false)
  const [confirmClearSources, setConfirmClearSources] = useState(false)
  const fileInput = useRef<HTMLInputElement>(null)
  // Wohin das hochgeladene Bild kommt, je nachdem, welcher Knopf es war (bis 1.9.15 wurde ein Quellbild auch zur Referenz
  // und eine Referenz auch zum Quellbild)
  const uploadTo = useRef<'source' | 'ref' | 'structure'>('source')
  const pickFile = (to: 'source' | 'ref' | 'structure') => {
    uploadTo.current = to
    fileInput.current?.click()
  }

  const [jobId, setJobId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [results, setResults] = useState<Asset[]>([])
  // Große Ansicht eines Ergebnisbildes (Index in results), siehe components/Lightbox.tsx
  const [preview, setPreview] = useState<number | null>(null)
  const imageResults = useMemo(() => results.filter((r) => r.kind === 'image'), [results])
  useEffect(() => setPreview(null), [results])
  const busy = jobId !== null

  const jobRef = useRef<string | null>(null)
  jobRef.current = jobId
  // Konzept „NVAI im Fluss“, Bildschirm C: Welcher Auftrag rechts zu sehen ist (der eigene, oder einer aus der
  // Auftragsleiste über „Zeigen“), samt Phasen, Ergebnis und nächsten Schritten
  const [viewId, setViewId] = useState<string | null>(null)
  const viewRef = useRef<string | null>(null)
  viewRef.current = viewId
  // Der Auftrag hinter dem Ergebnis, wie der Server ihn kennt: Dauer, Parameter für „4 Varianten“
  const [viewJob, setViewJob] = useState<Job | null>(null)
  // Ergebnisse schon geladen für diesen Auftrag (sonst lüde jedes Ereignis sie neu)
  const loadedFor = useRef<string | null>(null)
  // Was beim Abschicken feststand: Titel, Modell für „Modell lädt (…)“, geschätzte Rechenzeit für die Restzeit
  const [run, setRun] = useState<{ id: string; title: string; modelName?: string; modelGb?: number;
    expected: number | null; next: string } | null>(null)
  // Reiter des eigenen Auftrags beim Abschicken: Das Ergebnis wird danach eingeordnet, auch wenn inzwischen ein anderer
  // Reiter offen ist (etwa nach „Zeigen“ in der Auftragsleiste)
  const jobModeRef = useRef<Mode>('image')
  // Das Ergebnis, mit dem die nächsten Schritte weitergehen (bei mehreren Bildern wählbar, Vorgabe das erste)
  const [pickedId, setPickedId] = useState<string | null>(null)
  // Ein nächster Schritt braucht ein Modell, das noch fehlt: dann steht ModelNeed unter den Schritten
  const [nextNeed, setNextNeed] = useState<{ step: string; model: ModelInfo; alternative?: ModelInfo; alt?: () => void } | null>(null)
  // 🏷️ Produktdruck wiederherstellen (2.12.2026): offen für welches Ergebnis, Vorlage und Maske (Etikett-Rechteck)
  const [printFor, setPrintFor] = useState<string | null>(null)
  // Im Video tauschen (seit 1.8.7): unter welchem Video die Eingabe offen ist, und die gewählte Person (Bewegung)
  const [editFor, setEditFor] = useState<string | null>(null)
  // Weg, Anweisung und Haken je Video: Nach dem Lauf oder einem anderen Schritt stand das Feld sonst leer da
  const [editDrafts, setEditDrafts] = useState<Record<string, Partial<VideoEditChoice>>>({})
  // ☺ mit mehreren Personen im Bild: erst wählen, wessen Gesicht und welches (seit 1.9.16)
  const [faceFor, setFaceFor] = useState<{ id: string; who: string; left: number | null } | null>(null)
  const [countingFaces, setCountingFaces] = useState(false)
  const [editPerson, setEditPerson] = useState<string | null>(null)
  const [printRef, setPrintRef] = useState('')
  const printOwn = useRef(false)  // Vorlage selbst gewählt, nicht vorgeschlagen
  const [printMask, setPrintMask] = useState<string | null>(null)
  // Suchbereiche je Einstellung, Art des Ersetzens, Schärfe (seit 3.12.2026)
  const [printBoxes, setPrintBoxes] = useState<PrintBoxes>({})
  const [printReplace, setPrintReplace] = useState<PrintReplace>('label')
  const [printSoften, setPrintSoften] = useState(1)
  const [studioNote, setStudioNote] = useState<string | null>(null)
  const [studioBusy, setStudioBusy] = useState(false)
  // Zählt hoch: Phasen bzw. Ergebnis ins Bild holen; Prompt fokussieren nach einem vorbereitenden Schritt
  const [reveal, setReveal] = useState(0)
  const [focusPrompt, setFocusPrompt] = useState(0)
  const outputRef = useRef<HTMLElement>(null)
  const resultRef = useRef<HTMLDivElement>(null)
  // Ein Auftrag ist unterwegs zum Server (noch ohne Antwort): ein zweiter Klick schickt ihn nicht doppelt
  const sending = useRef(false)
  const controlsRef = useRef<HTMLElement>(null)
  const promptRef = useRef<HTMLTextAreaElement>(null)

  const gsOpen = mode === 'greenscreen' && !blocking
  const castOpen = mode === 'cast' && !blocking
  const singOpen = mode === 'singing' && !blocking
  const visited = useRef({ gs: false, cast: false, sing: false })
  const [singJob, setSingJob] = useState<{ id: string; n: number } | null>(null)
  // Ein laufendes Video oder Lied in einem versteckten Werkzeug wäre weiter zu hören
  useEffect(() => {
    document.querySelectorAll<HTMLMediaElement>('.gen-tool[style*="none"] video, .gen-tool[style*="none"] audio').forEach((v) => v.pause())
  }, [gsOpen, castOpen, singOpen])

  // Jeder Wechsel des Reiters verlässt „Blocking“ und gibt Video sein Modell und seinen Weg zurück
  const setMode = (m: Mode) => {
    if (blocking) {
      const before = videoBefore.current
      videoBefore.current = null
      setBlocking(false)
      if (before) {
        if (before.model) setModelId((cur) => ({ ...cur, video: before.model }))
        setWay(before.way)
        // Stand dort schon dasselbe Modell, bringt kein Modellwechsel sein Format zurück
        if (before.model === modelId.video) setVidSize(before.size)
      }
    }
    setModeRaw(m)
  }
  const enterBlocking = () => {
    if (!blocking) videoBefore.current = { model: modelId.video, way, size: vidSize }
    setBlocking(true)
    setModeRaw('video')
    const m = blockingModel(models)
    if (m) setModelId((cur) => ({ ...cur, video: m.id }))
    setWay('layout')
  }

  // Nur neu laden, wenn sich die aktiven Modelle wirklich ändern: health kommt alle 5 s als neues Objekt, und jedes Mal
  // die ganze Modellliste (samt Fragen an Hugging Face) zu holen belastete den Server
  const activeKey = JSON.stringify(health?.active_models ?? {})
  useEffect(() => {
    api.models().then(setModels).catch((e) => setError(String((e as Error).message ?? e)))
  }, [activeKey, downloads.finished, modelsVersion])
  // Vorwahl je Reiter: das aktive Modell, sonst das beste geladene. Erst wenn Liste und Status da sind (seit 1.9.16): Kam die
  // Liste zuerst, blieb das erste im Katalog gewählt (SDXL neben Qwen-Image), und der Status änderte daran nichts mehr
  const known = !!health
  useEffect(() => {
    if (!known || !models.length) return
    setModelId((cur) => {
      const next = { ...cur }
      for (const m of MODES) {
        if (next[m.id] || ownPanel(m.id)) continue  // eigene Reiter ohne Modellwahl hier
        next[m.id] = bestFor(models, m.id) ?? ''
      }
      return next
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps -- activeKey steht für health.active_models
  }, [models, activeKey, known])
  /** Vorwahl eines Reiters. Restaurieren kennt kein aktives Modell: wie der Server zuerst FLUX 3 (destilliert). */
  const bestFor = (list: ModelInfo[], m: GenMode) =>
    (m === 'restore'
      ? pickRunnable(list, (x) => fitsMode(x, m) && x.workflow === 'flux3_klein')
      : list.find((x) => x.id === health?.active_models?.[m] && x.runnable && x.usable !== false)
    )?.id ?? pickRunnable(list, (x) => fitsMode(x, m), MODE_PURPOSES[m][0])?.id
  const blockingRef = useRef(false)
  blockingRef.current = blocking
  useEffect(() => {
    const on = (e: Event) => {
      const { kind, id } = (e as CustomEvent<{ kind: string; id: string }>).detail
      // Unter „Blocking“ steht das Videomodell fest: Das aktivierte gilt, sobald man den Reiter verlässt
      if (kind === 'video' && blockingRef.current && videoBefore.current) videoBefore.current = { ...videoBefore.current, model: id }
      else setModelId((cur) => (kind in cur ? { ...cur, [kind]: id } : cur))
    }
    window.addEventListener(MODEL_ACTIVATED, on)
    return () => window.removeEventListener(MODEL_ACTIVATED, on)
  }, [])

  // Bildauswahl (Quell-, Start-, Referenzbild, Foto): die neuesten Bilder und Uploads, mit „Weitere 50 laden“
  // wie der Verlauf (Nutzerwunsch 25.10.2026, vorher fest 40 Bilder und 20 Uploads). Die Grenze steht in einem
  // Ref, damit auch die Effekte unten mit der aktuellen nachladen.
  const sourceLimit = useRef(SOURCE_PAGE)
  const [sourceMore, setSourceMore] = useState(false)
  const loadSources = () => {
    const limit = sourceLimit.current
    // Der Server lässt Videos und Töne unter den Uploads schon weg (seit 1.9.16; vorher zählten sie mit, und nach einem
    // Abend mit vielen Clips fehlten hochgeladene Fotos in der Auswahl)
    api.assetPage({ media: 'image', limit: limit + 1, offset: 0 }).then((page) => {
      const all = page.slice(0, limit).filter((a) => a.kind !== 'upload'
        || (IMAGE_FILE.test(a.filename) && !APP_MASK.test(String(a.meta?.original_name ?? ''))))
      setSourceMore(page.length > limit)
      setSourceImages(all)
      // Unter Video ohne eigene Wahl kein Startbild (reines Text-zu-Video, „Person aus einem Foto“ leer); sonst das
      // neueste Bild als automatische Wahl
      setSourceId((cur) => {
        if (cur || mode === 'video') return cur
        sourceAuto.current = !!all[0]
        return all[0]?.id || ''
      })
      // Gewählte Referenzen, die aus den neuesten Bildern gefallen sind, bleiben sichtbar und gewählt (vorher fielen sie
      // nach ein paar Läufen still aus dem Auftrag); gelöschte fallen aus der Auswahl
      const outside = refIdsRef.current.filter((id) => !all.some((a) => a.id === id))
      if (!outside.length) return
      Promise.all(outside.map((id) => api.asset(id).catch(() => null))).then((found) => {
        const kept = found.filter((a): a is Asset => !!a)
        if (kept.length) setSourceImages((list) => [...list, ...kept.filter((a) => !list.some((x) => x.id === a.id))])
        const gone = outside.filter((id) => !kept.some((a) => a.id === id))
        if (gone.length) setRefIds((list) => list.filter((id) => !gone.includes(id)))
      })
    }).catch(() => { /* die Auswahl bleibt, wie sie war; der nächste Abgleich holt sie */ })
  }
  const loadMoreSources = () => {
    sourceLimit.current += SOURCE_PAGE
    loadSources()
  }
  const moreSourcesButton = sourceMore && (
    <button className="btn small ghost" onClick={loadMoreSources}>
      {t(`Weitere ${SOURCE_PAGE} laden`, `Load ${SOURCE_PAGE} more`)}
    </button>
  )

  // Bilder werden überall gebraucht: als Mesh-Quelle, als Video-Startbild, als
  // Vorlage zum Überarbeiten.
  useEffect(() => {
    // Ein in einem anderen Modus automatisch vorgewähltes Bild ist unter Video kein Startbild
    if (mode === 'video' && sourceAuto.current) {
      sourceAuto.current = false
      setSourceId('')
    }
    loadSources()
  }, [mode])

  // Ergebnis eines Auftrags rechts zeigen und ins Bild holen (Konzept, Bildschirm C: „Das Ergebnis rückt ins Bild“;
  // vorher erschien es oben rechts außer Sicht, während die Seite unten beim Knopf stand)
  const showResults = (id: string, assets: Asset[]) => {
    if (viewRef.current !== id) return
    loadedFor.current = id
    setResults(assets)
    setPickedId(assets[0]?.id ?? null)
    setReveal((n) => n + 1)
    api.job(id).then((j) => { if (viewRef.current === id) setViewJob(j) }).catch(() => {})
  }

  const applyDone = (id: string) => {
    const jobMode = jobModeRef.current
    // Schon hier: Die gemeinsame Auftragsliste meldet das Ende auch, das Ergebnis soll aber nur einmal kommen
    if (viewRef.current === id) loadedFor.current = id
    api.jobAssets(id).then((assets) => {
      showResults(id, assets)
      // 3D aus Text und Person aus einem Foto: das frische Bild gleich als Quell- bzw. Startbild auswählen.
      if ((jobMode === '3d' || jobMode === 'video') && assets[0]?.kind === 'image') {
        pickSource(assets[0].id)
        if (jobMode === 'video') setWay((w) => (w === 'text' || w === 'refs' || w === 'extend' ? 'start' : w))
        loadSources()
      }
    })
    setJobId(null)
    if (jobMode === 'image') loadSources()
  }

  // Rückfall, wenn das Ende-Ereignis verpasst wurde (der Auftrag scheiterte schon vor der Antwort auf das Absenden,
  // der Live-Feed verband neu, ein Folgeereignis überschrieb es): den Auftrag selbst nachsehen, gleich und alle 5 s.
  // Sonst blieb Generieren gesperrt, bis man die Seite neu lud.
  useEffect(() => {
    if (!jobId) return
    let alive = true
    const check = () =>
      api
        .job(jobId)
        .then((j) => {
          if (!alive || jobRef.current !== jobId) return
          if (j.status === 'done') applyDone(jobId)
          else if (j.status === 'error') {
            setError(j.error ?? t('Fehler', 'Error'))
            endOwn(jobId)
          } else if (j.status === 'cancelled') {
            endOwn(jobId)
          }
        })
        .catch(() => {})
    check()
    const timer = setInterval(check, 5000)
    return () => {
      alive = false
      clearInterval(timer)
    }
  }, [jobId])

  // Eigener Auftrag ohne Ergebnis zu Ende (Fehler, abgebrochen): Knopf frei, die Phasen verschwinden
  const endOwn = (id: string) => {
    setJobId(null)
    if (viewRef.current === id) {
      viewRef.current = null
      setViewId(null)
    }
  }

  // Fortschritt und Phasen zeigt JobPhases aus der gemeinsamen Auftragsliste (flow/jobs.ts); hier nur das Ende
  useEffect(() => {
    if (!event || !('job_id' in event) || event.job_id !== jobRef.current) return
    if (event.type === 'job.done') {
      applyDone(event.job_id)
    } else if (event.type === 'job.error') {
      setError(event.error)
      endOwn(event.job_id)
    } else if (event.type === 'job.cancelled') {
      // Auch ein Stopp über die Kopfleiste oder aus dem PhotoCraft-Add-on landet hier.
      endOwn(event.job_id)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- applyDone liest den Reiter des Auftrags aus jobModeRef
  }, [event])

  const cancelJob = async () => {
    if (!jobId) return
    const id = jobId
    try {
      const res = await api.cancelJob(id)
      if (!res.ok) {
        // „schon beendet“: dann den Endstand übernehmen, statt gesperrt zu bleiben
        const j = await api.job(id).catch(() => null)
        if (j?.status === 'done') {
          applyDone(id)
        } else if (j && ['error', 'cancelled'].includes(j.status)) {
          endOwn(id)
          if (j.status === 'error') setError(j.error ?? res.reason ?? null)
        } else if (res.reason) setError(res.reason)
      } else {
        endOwn(id)
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  // Der gezeigte Auftrag, wie die gemeinsame Auftragsliste ihn kennt (Phasen, Ende eines fremden Auftrags). Sind seine
  // Ergebnisse schon da, läuft er nicht mehr, auch wenn die Liste das Ende noch nicht kennt.
  const viewTracked = useJob(viewId)
  const viewActive = !!viewId && (viewId === jobId
    || (loadedFor.current !== viewId && !!viewTracked && isActive(viewTracked)))
  // Abbrechen gilt dem gezeigten Auftrag: dem eigenen wie bisher, sonst dem aus der Auftragsleiste
  const cancelView = async () => {
    if (!viewId) return
    if (viewId === jobId) {
      await cancelJob()
      return
    }
    try {
      const res = await api.cancelJob(viewId)
      if (!res.ok && res.reason) setError(res.reason)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }
  // Ein fremder gezeigter Auftrag (Studio, Claude per MCP) wird fertig: sein Ergebnis zeigen
  useEffect(() => {
    if (!viewId || viewId === jobId || !viewTracked) return
    if (viewTracked.status === 'done' && loadedFor.current !== viewId) {
      loadedFor.current = viewId
      const id = viewId
      api.jobAssets(id).then((assets) => showResults(id, assets)).catch(() => {})
    } else if (viewTracked.status === 'error' && viewTracked.error) {
      setError(viewTracked.error)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- nur beim Wechsel des Zustands
  }, [viewId, jobId, viewTracked?.status])

  // Phasen bzw. Ergebnis ins Bild holen, nachdem sie gerendert sind
  useEffect(() => {
    if (!reveal) return
    const id = window.requestAnimationFrame(() => bringIntoView(resultRef.current ?? outputRef.current))
    return () => window.cancelAnimationFrame(id)
  }, [reveal])

  // Nach einem vorbereitenden Schritt (Video daraus, Überarbeiten, Verlängern): Weg und Prompt ins Bild, der Prompt
  // markiert, damit man gleich die Bewegung bzw. die Änderung schreibt (Strg+Z holt den alten Text zurück)
  useEffect(() => {
    if (!focusPrompt) return
    const id = window.requestAnimationFrame(() => {
      bringIntoView(controlsRef.current)
      const el = promptRef.current
      if (el) {
        el.focus({ preventScroll: true })
        el.select()
      }
    })
    return () => window.cancelAnimationFrame(id)
  }, [focusPrompt])

  /** Ein abgeschickter Auftrag: in die gemeinsame Auftragsliste, rechts mit seinen Phasen zeigen (Konzept, Bildschirm C) */
  const startJob = (job: Job, info: { mode: Mode; title: string; model?: ModelInfo | null; est?: Estimate | null }) => {
    trackJob(job, info.est)
    jobModeRef.current = info.mode
    loadedFor.current = null
    setRun({
      id: job.id, title: info.title, modelName: info.model ? shortName(info.model) : undefined,
      modelGb: info.model?.vram_gb || undefined, expected: info.est?.seconds ?? null, next: NEXT_TEXT[info.mode],
    })
    setViewId(job.id)
    setViewJob(null)
    setResults([])
    setPickedId(null)
    setNextNeed(null)
    setStudioNote(null)
    setJobId(job.id)
    setReveal((n) => n + 1)
  }

  // Restaurieren nimmt Bildmodelle, die per Referenzbild bearbeiten (FLUX 3); Stilvorlagen (Krea 2) zählen nicht.
  const available = useMemo(
    () => mode === 'restore'
      ? models.filter((m) => fitsMode(m, 'restore') && m.runnable && m.usable !== false)
      // nur, was auf dieser Karte rechnet (usable, seit 0.5.35; auf NVIDIA alles)
      : models.filter((m) => m.kind === mode && m.runnable && m.usable !== false
        && (!blocking || mode !== 'video' || takesBlocking(m)))
        // Favoriten (★), dann das für den Zweck Beste, wie die Vorwahl (seit 1.9.16; vorher wie im Katalog, SDXL ganz oben)
        .sort((a, b) => Number(b.favorite) - Number(a.favorite) || byPreference(MODE_PURPOSES[mode as GenMode]?.[0])(a, b)),
    [models, mode, blocking],
  )
  const selected = available.find((m) => m.id === modelId[mode])
  const stepsFor = (m: Mode, id: string | undefined) => stepsBy[`${m}:${id ?? ''}`] ?? ''
  const steps = stepsFor(mode, selected?.id)
  const setSteps = (v: string) => setStepsBy((by) => ({ ...by, [`${mode}:${selected?.id ?? ''}`]: v }))
  // Wie lang ein Ton höchstens wird, sagt das Modell (Stable Audio Open 47 s, Stable Audio 3 Small 120 s); ohne Angabe 300 s
  const audioMax = mode === 'audio' ? Number(selected?.features?.max_seconds ?? 300) : 300
  const noModel = available.length === 0
  const modelsLoading = models.length === 0  // der Katalog ist nie leer: solange nichts da ist, lädt die Liste noch
  // Sprecherstimme (seit 1.9.8): das Modell nach Sprache und Stimme, wie registry.pick_speech_model. Eigene Aufnahme, deren
  // Akzent bleiben soll (seit 1.10.1): Qwen3-TTS mit ihrem Wortlaut, Chatterbox spricht fast ohne ihn. Stimme aus einer
  // echten Aufnahme mit Sprache: Chatterbox (gemessen 0,90–0,96 ähnlich, Qwen3-TTS 0,47–0,95); beschriebene Stimme:
  // Qwen3-TTS; Türkisch u. a.: das Modell, das die Sprache spricht.
  const speechModels = useMemo(() => models.filter((m) => m.kind === 'speech' && m.runnable && m.usable !== false),
    [models])
  // „Automatisch“ erkennt nur Qwen3-TTS; Chatterbox braucht die Sprache (Zwilling: registry.pick_speech_model)
  const speaks = (m: ModelInfo | undefined, lang: string) =>
    !!m && (lang === 'auto' ? m.family !== 'chatterbox' : (m.features?.languages ?? []).includes(lang))
  const chatterboxModel = speechModels.find((m) => m.family === 'chatterbox')
  const qwenSpeech = speechModels.find((m) => m.family === 'qwen3_tts')
  // Eine eigene Stimme, die es nicht mehr gibt (gelöscht, auch in einem anderen Fenster), gilt nicht mehr
  const voiceId = voiceMode === 'design' ? '' : voiceMode === 'clone' ? voiceAsset : ownVoices.some((a) => a.id === ownVoice) ? ownVoice : ''
  const voiceRef = (voiceMode === 'record' ? ownVoices : voiceRefs).find((a) => a.id === voiceId)
  const ownPick = voiceMode === 'record' && voiceRef ? ownRecording(voiceRef) : null
  const refFromQwen = !!voiceRef?.meta?.speech && models.find((m) => m.id === voiceRef?.model_id)?.family === 'qwen3_tts'
  const cloneReal = !!voiceId && !refFromQwen
  const chosenSpeech = speechModels.find((m) => m.id === modelId.speech)
  // Selbst gewählt (seit 1.9.16): gilt, solange Stimme, Aufnahme und Sprache dieselben bleiben. Vorher sprang die Auswahl
  // still auf das andere Modell zurück, etwa bei Qwen3-TTS mit einer echten Aufnahme
  const [speechOwn, setSpeechOwn] = useState('')
  useEffect(() => setSpeechOwn(''), [voiceMode, voiceId, speechLang, accent])
  const speechPick: ModelInfo | undefined = mode !== 'speech' ? undefined
    : speechOwn && chosenSpeech?.id === speechOwn && speaks(chosenSpeech, speechLang) ? chosenSpeech
    : ownPick && speaks(qwenSpeech, speechLang) && keepsAccent(ownPick.language, speechLang, accent) ? qwenSpeech
    : cloneReal && speechLang !== 'auto' && speaks(chatterboxModel, speechLang) ? chatterboxModel
      : speaks(chosenSpeech, speechLang)
        && !(voiceMode === 'design' && chosenSpeech?.family === 'chatterbox' && speaks(qwenSpeech, speechLang))
        ? chosenSpeech
        : [...(voiceMode === 'design' ? [qwenSpeech, chatterboxModel] : [chatterboxModel, qwenSpeech]), ...speechModels]
          .find((m) => speaks(m, speechLang))
  const isChatterbox = speechPick?.family === 'chatterbox'
  // Spricht kein geladenes Modell die Sprache: das Modell aus dem Katalog, das sie spricht (zum Laden)
  const speechNeed = mode === 'speech' && !speechPick
    ? models.find((m) => m.kind === 'speech' && m.usable !== false && speaks(m, speechLang)) : undefined
  // Nur Chatterbox geladen und die Sprache steht auf „Automatisch“: Es fehlt kein Modell, nur die Angabe
  const speechNeedsLang = mode === 'speech' && !speechPick && speechLang === 'auto' && !!chatterboxModel
  const modeLabel = MODES.find((m) => m.id === mode)?.label ?? ''
  // TRELLIS.2 liefert PBR-Texturen; TripoSG nur Geometrie.
  const isTextured = selected?.workflow === 'trellis2'
  // Ein gelöschtes oder hier nicht lauffähiges Modell bleibt nicht gewählt (die Auswahl zeigte sonst ein anderes, der
  // Auftrag ging aber an das alte): dann das aktive, sonst das empfohlene, sonst das erste geladene
  useEffect(() => {
    if (!known || !available.length || available.some((m) => m.id === modelId[mode])) return
    const id = (blocking && mode === 'video' ? blockingModel(available)?.id : undefined)
      ?? (ownPanel(mode) ? undefined : bestFor(available, mode as GenMode)) ?? available[0].id
    setModelId((cur) => ({ ...cur, [mode]: id }))
    // eslint-disable-next-line react-hooks/exhaustive-deps -- activeKey steht für health.active_models
  }, [available, mode, modelId, activeKey, known])
  // Sprecherstimme: die Auswahl folgt dem passenden Modell (Sprache, Stimme), damit Chip und Auftrag übereinstimmen
  useEffect(() => {
    if (mode === 'speech' && speechPick && modelId.speech !== speechPick.id) {
      setModelId((cur) => ({ ...cur, speech: speechPick.id }))
    }
  }, [mode, speechPick, modelId.speech])
  // Bild-zu-Video: diese Modelle brauchen zwingend ein Startbild, Wan 2.2 TI2V
  // kann beides. Reine Text-zu-Video-Modelle bekommen die Auswahl gar nicht erst.
  const startUse = mode === 'video' && selected ? startImageUse(selected) : null
  const usesStart = startUse !== null
  const meshWorker = selected?.workflow ? health?.mesh_workers?.[selected.workflow] : undefined
  // 3D-Programm nicht eingerichtet (Setup ohne 3D): das zuerst sagen, statt 7 GB Modell anzubieten, die dann nicht rechnen
  const mesh3d = mode === '3d' ? meshWorker ?? health?.mesh_workers?.[models.find((m) => m.kind === '3d' && m.usable !== false)?.workflow ?? ''] : undefined
  const meshHint = mesh3d && !mesh3d.ready ? mesh3d.hint || t('Das 3D-Programm ist nicht eingerichtet.', 'The 3D program is not set up.') : ''

  // LoRAs, die zum gewählten Modell passen (Basis in lora_bases). Die Auswahl gilt je Modell;
  // was nicht passt, fällt beim Wechsel weg.
  const loraChoices = useMemo(
    () => models.filter((m) => m.kind === 'lora' && m.installed
      && (selected?.lora_bases ?? []).includes(m.family)),
    [models, selected],
  )
  const activeLoras = loraPicks.filter((p) => loraChoices.some((l) => l.id === p.model_id))
  // Nimmt das gewählte Modell keine LoRAs, nennt der LoRA-Bereich die eigenen Modelle dieser Art, die welche nehmen
  // (je Familie einmal, mit der Zahl geladener LoRAs), sonst einen Vorschlag aus dem Katalog. Die Turbo-LoRAs von
  // MiniMax H3 zählen dafür nicht: Sie beschleunigen nur, einen Stil bringen sie nicht (Nutzer 12.11.2026: „wenn für
  // das gewählte model keine loras hat oder nicht kompaktibel ist da wo loras stehen dann lieber ein Hinweiss“).
  const loraModels = useMemo(() => {
    const openBases = (m: ModelInfo) => (m.lora_bases ?? []).filter((b) => !b.startsWith('minimax_'))
    const seen = new Set<string>()
    return available
      .filter((m) => m.id !== selected?.id && openBases(m).length > 0)
      .map((m) => ({
        model: m,
        count: models.filter((l) => l.kind === 'lora' && l.installed && openBases(m).includes(l.family)).length,
      }))
      .sort((a, b) => b.count - a.count)
      .filter((x) => !seen.has(shortName(x.model)) && seen.add(shortName(x.model)))
      .slice(0, 3)
  }, [available, models, selected])
  const loraSuggestion = useMemo(() => {
    if (loraModels.length > 0) return undefined
    const takes = (m: ModelInfo) => m.kind === mode && !m.runnable
      && (m.lora_bases ?? []).some((b) => !b.startsWith('minimax_'))
    return models.find((m) => takes(m) && m.recommended) ?? models.find(takes)
  }, [loraModels, models, mode])
  const toggleLora = (id: string, strength = 0.8) =>
    setLoraPicks((list) => (list.some((p) => p.model_id === id)
      ? list.filter((p) => p.model_id !== id)
      : [...list, { model_id: id, strength }]))
  // LoRAs mit features.use "loop" (Cinemagraph) wirken nur mit Schleife: gemessen 25.10. bewegten sich
  // ohne Schleife 82–89 % des Bildes, mit Schleife 6 %. Beim Einschalten deshalb den Weg „Schleife“ wählen (DFR,
  // Endbild und Layout gelten dort nicht).
  const pickLora = (l: ModelInfo, strength = l.features?.strength) => {
    const on = !loraPicks.some((p) => p.model_id === l.id)
    if (on && l.features?.use === 'loop' && sourceId && ways.includes('loop')) setWay('loop')
    // Turbo-LoRAs (MiniMax H3) legen Schritte und Shift fest: immer nur eine
    if (on && l.features?.turbo) {
      setLoraPicks((list) => list.filter((p) => !models.find((m) => m.id === p.model_id)?.features?.turbo))
    }
    toggleLora(l.id, strength)
  }

  // Aussehen des Projekts aus „Ablegen in“ (settings.loras, seit 1.9.15): im Studio gilt es von selbst, hier mit einem
  // Klick, soweit es zum gewählten Modell passt
  const projectLooks = (projects.find((x) => x.id === projectId)?.loras ?? [])
    .flatMap((l) => { const m = loraChoices.find((x) => x.id === l.model_id); return m ? [{ ref: l, model: m }] : [] })

  // Eigene LoRA-Datei direkt in der Auswahl hinzufügen (seit 0.5.24); passt sie zum gewählten Modell, gleich anhaken
  const [loraUploadOpen, setLoraUploadOpen] = useState(false)
  const [loraNote, setLoraNote] = useState<string | null>(null)
  const loraAdded = (r: LoraUploadResult) => {
    const m = r.model
    setModels((list) => [...list.filter((x) => x.id !== m.id), m])
    setLoraUploadOpen(false)
    const fits = (selected?.lora_bases ?? []).includes(m.family)
    if (fits && !loraPicks.some((p) => p.model_id === m.id)) toggleLora(m.id, m.features?.strength)
    const base = LORA_BASE_LABEL[m.family] ?? m.family
    setLoraNote(
      (r.existing
        ? t(`Diese Datei war schon da („${m.name}“), ihre Angaben sind aktualisiert. `,
          `This file was already there (“${m.name}”); its details were updated. `)
        : '')
      + (fits
        ? (r.existing ? t(`„${m.name}“ ist angehakt.`, `“${m.name}” is ticked.`)
          : t(`„${m.name}“ ist hinzugefügt und angehakt.`, `“${m.name}” was added and ticked.`))
          + (m.trigger ? t(` Trigger-Wörter: ${m.trigger}`, ` Trigger words: ${m.trigger}`) : '')
        : (r.existing ? '' : t(`„${m.name}“ ist hinzugefügt. `, `“${m.name}” was added. `))
          + t(`Sie gehört zu ${base} und erscheint bei den Modellen dafür.`,
            `It belongs to ${base} and shows up with the models for it.`))
      + (r.warning ? ` ${r.warning}` : ''),
    )
  }

  // LTX-2.5 (seit 0.5.8): eigene Formate, Länge in Sekunden, Zusatzwege laut features.
  const vfeat = mode === 'video' ? selected?.features : undefined
  const isLtx25 = mode === 'video' && selected?.family === 'ltx25'
  const dfrReady = !!vfeat?.dfr
  // Konzept „NVAI im Fluss“, Bildschirm B: Der Weg bestimmt, welche Felder, Qualitäten und Zusätze gelten. Was nicht
  // zum Weg passt, bleibt eingestellt (zurück auf den Weg ist es wieder da), wirkt aber nicht und geht nicht in den
  // Auftrag; vorher löste die Oberfläche Konflikte still oder der Server lehnte den Auftrag ab.
  const ways = useMemo(() => (mode === 'video' ? videoWays(selected).filter((w) => !blocking || w === 'layout') : []),
    [mode, selected, blocking])
  const rules = wayRules(way)
  const wayStart = mode === 'video' && usesStart && rules.start !== 'none'
  const effStart = wayStart ? sourceId : ''
  const effEnd = vfeat?.end_image && way === 'ends' ? endId : ''
  const effLoop = !!vfeat?.loop && way === 'loop' && !!sourceId
  // Layout-Video: LTX-2.5 mit der Layout-LoRA, MiniMax H3 Ref2VA als Vorlagenvideo <Video 1> (seit 1.8.5)
  const guideReady = isLtx25 ? !!vfeat?.layout : !!vfeat?.guide_video
  const effGuide = way === 'layout' && guideReady ? guideId : ''
  // MiniMax Ref2VA nimmt auf dem Layout-Weg auch die Referenzbilder
  const refsWay = way === 'refs' || (way === 'layout' && !isLtx25 && !!vfeat?.guide_video)
  const effExtend = isLtx25 && way === 'extend' ? extendId : ''
  const effAudio = vfeat?.audio_input && rules.audio ? audioId : ''
  const needsSound = !!vfeat?.needs_sound // LongCat: ohne Aufnahme rechnet es nicht
  const dfrWay = isLtx25 && rules.dfr
  const effQuality: 'standard' | 'dfr' = dfrWay && dfrReady && quality === 'dfr' ? 'dfr' : 'standard'
  const effTemporal = effQuality === 'dfr' && temporal && !!vfeat?.temporal_upscale
  // MiniMax H3 „Bestes Bild“ (seit 1.9.15): zwei Durchgänge, wenn das gewählte Format eines davon ist (features.sizes mit
  // quality „refine“); der Umschalter „Qualität“ wechselt nur das Format
  const refineSizes = vfeat?.refine ? (vfeat.sizes ?? []).filter((s) => s.quality === 'refine') : []
  const effRefine = refineSizes.some((s) => s.w === vidSize.w && s.h === vidSize.h)
  // Entwurf zuerst: wo das Modell in Stufen rechnet und der Weg eine eigene erste Stufe hat (drafts.stage)
  const draftWay = !!vfeat?.draft_stage && (isLtx25 ? rules.dfr && way !== 'extend' : effRefine)
  const effDraft = draftWay && draftFirst
  const effFastDecode = isLtx25 && fastDecode && !!vfeat?.fast_decode
  const effAuto = isLtx25 && !!vfeat?.auto_duration && rules.auto && autoDuration && !effAudio
  const effMultishot = isLtx25 && !!vfeat?.multishot && rules.multishot && multishot
  const effMotion = isLtx25 && vfeat?.motion_speed && rules.motion ? motionSpeed : 1
  // DFR ist die Vorgabe, sobald das Detail-LoRA da ist, bis jemand die Qualität selbst umstellt; ob der Weg DFR
  // erlaubt, entscheidet effQuality. Nur unter Video: sonst fiel eine eigene DFR-Wahl bei jedem Reiterwechsel weg.
  // Wählt der Server für diese Karte ausdrücklich „standard“ vor (Radeon mit ROCm, seit 1.6.0), bleibt es dabei.
  // Eine eigene Wahl bleibt auch nach einem Modell ohne DFR (bis 1.9.15 stand danach „Standard“ da).
  const recStandard = vfeat?.recommended?.quality === 'standard'
  useEffect(() => {
    if (mode !== 'video' || !dfrReady || qualityTouched.current) return
    const want = recStandard ? 'standard' : 'dfr'
    if (quality !== want) setQuality(want)
  }, [mode, dfrReady, quality, recStandard])
  // Ein Weg, den das gewählte Modell nicht kann, fällt auf den naheliegenden zurück: mit gewähltem Startbild (oder bei
  // reinen Bild-zu-Video-Modellen) „Mit Startbild“, sonst den ersten
  useEffect(() => {
    if (mode !== 'video' || !ways.length || ways.includes(way)) return
    setWay(ways.includes('start') && (sourceId || !ways.includes('text')) ? 'start' : ways[0])
  }, [mode, ways, way, sourceId])
  const chooseWay = (w: VideoWay) => {
    setWay(w)
    // Was der Weg noch braucht, gleich zur Auswahl öffnen
    const r = wayRules(w)
    setSlotOpen(r.start === 'required' && !sourceId ? 'start'
      : w === 'ends' && !endId ? 'end'
        : w === 'layout' && !guideId ? 'layout'
          : w === 'extend' && !extendId ? 'extend' : null)
  }
  const videoSizes = vfeat?.sizes?.length ? vfeat.sizes : VIDEO_SIZES
  // Blocking mit MiniMax H3 Referenz: ihr eigenes 768p-Format vorwählen (so gemessen, 8 s in ComfyUI rund 31 min)
  useEffect(() => {
    if (!blocking || selected?.workflow !== BLOCKING_WORKFLOW) return
    const z = (vfeat?.sizes ?? []).find((x) => x.w === 1344 && x.h === 768)
    if (z && (vidSize.w !== z.w || vidSize.h !== z.h)) setVidSize(z)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- nur beim Betreten und beim Wechsel des Modells
  }, [blocking, selected?.id])
  // 8n+1 Frames, der nächste Wert zu ltxSeconds (wie workflows.ltx_frames_for_seconds: 5 s = 121).
  // Höchstens 481 Frames (API-Grenze): 20 s bei 24 fps, 19 s bei 25, 16 s bei 30.
  const ltxMaxSeconds = Math.min(vfeat?.max_seconds ?? 20, Math.floor(480 / ltxFps))
  const ltxFrames = ltxFramesFor(ltxSeconds, ltxFps, vfeat?.max_seconds ?? 20)
  // Empfohlene LoRAs für die gewählte Videofamilie (catalog.LORA_MODELS, features.recommended_for)
  const recLoras = useMemo(
    () => models.filter((m) => m.kind === 'lora'
      && (m.features?.recommended_for ?? []).includes(selected?.family ?? '-')),
    [models, selected],
  )
  // Vorwahl für das bestmögliche Ergebnis (features.recommended, gemessen oder laut Hersteller) beim Wechsel aufs
  // Modell: Format (Bild, Video), Länge (Musik, Video), DFR bei LTX-2.5, LoRAs der Vorwahl (wenn geladen),
  // Sparse Attention und INT8-Attention. Danach gilt, was der Nutzer einstellt; Video-Aufträge schicken alles
  // ausdrücklich mit (recommended: false). Der Server nimmt auf älteren Karten und AMD aus, was dort nicht läuft.
  const recFor = selected && (mode === 'image' || mode === 'audio' || mode === 'video') ? `${mode}:${selected.id}` : ''
  // Je Reiter das zuletzt vorgewählte Modell: Kehrt man nur aus einem anderen Reiter zurück, bleibt, was man eingestellt
  // hatte (vorher kamen Format, Länge und DFR wieder, der nächste Lauf dauerte dann 13 statt gut 1 Minute)
  const presetFor = useRef<Record<string, string>>({})
  // Eigene Einstellungen gehören zu ihrem Modell (seit 1.9.16): Kommt man zu ihm zurück, stehen sie wieder da. Bis 1.9.15
  // kam jedes Mal die Vorwahl, und Bildrate und Länge von MiniMax H3 blieben bei Wan stehen.
  const keptFor = useRef<Record<string, Kept>>({})
  // Format selbst gewählt: Das nächste Modell behält wenigstens das Seitenverhältnis (hochkant bleibt hochkant)
  const sizeChosen = useRef<{ image?: boolean; video?: boolean }>({})
  /** Einstellungen für ein Modell holen: beim ersten Mal seine Vorwahl, danach das, was man dort eingestellt hatte. Was am
   *  bisherigen Modell stand, wird vorher gemerkt. DFR stellt der Effekt oben. */
  const settleModel = (m: 'image' | 'audio' | 'video', next: ModelInfo) => {
    const last = presetFor.current[m]
    if (last === next.id) return
    if (last) {
      keptFor.current[`${m}:${last}`] = m === 'image'
        ? { imgSize, batch, cfg, sampler, scheduler, chosen: sizeChosen.current.image }
        : m === 'audio' ? { seconds }
          : { vidSize, ltxSeconds, ltxFps, fps, frames, sparse, int8, chosen: sizeChosen.current.video }
    }
    presetFor.current[m] = next.id
    const own = keptFor.current[`${m}:${next.id}`]
    const f = next.features
    const rec = f?.recommended
    const [w, h] = rec?.size ?? [0, 0]
    if (m === 'image') {
      const list = imageSizesFor(next)
      const preset = list.find((s) => s.w === w && s.h === h)
      const shaped = !own && last && sizeChosen.current.image
        ? sizeInShape(list, imgSize.w / imgSize.h, preset ?? imgSize) : undefined
      const size = own?.imgSize ?? shaped ?? preset
      if (size) setImgSize(size)
      sizeChosen.current.image = own ? own.chosen : !!shaped
      // Jeveration: acht Entwürfe auf einmal; das nächste Modell rechnet dann nicht auch acht
      const drafts = models.find((x) => x.id === last)?.features?.recommended?.batch_size
      setBatch(own?.batch ?? rec?.batch_size ?? (drafts && batch === drafts ? 1 : batch))
      setCfg(own?.cfg ?? '')
      setSampler(own?.sampler ?? '')
      setScheduler(own?.scheduler ?? '')
      return
    }
    if (m === 'audio') {
      const secs = own?.seconds ?? rec?.seconds
      if (secs) setSeconds(secs)
      return
    }
    const list = f?.sizes?.length ? f.sizes : VIDEO_SIZES
    const preset = list.find((s) => s.w === w && s.h === h)
    const near = preset ?? vidSize
    const shaped = !own && last && sizeChosen.current.video && !blocking
      ? sizeInShape(sameQuality(list, near), vidSize.w / vidSize.h, near) : undefined
    // Blocking nimmt immer sein gemessenes Format
    const size = (blocking ? undefined : own?.vidSize) ?? shaped ?? preset
    if (size) setVidSize(size)
    sizeChosen.current.video = own ? own.chosen : !!shaped
    const secs = own?.ltxSeconds ?? rec?.seconds
    if (secs) setLtxSeconds(secs)
    if (next.family === 'ltx25') {
      if (own?.ltxFps) setLtxFps(own.ltxFps)
    } else {
      setFps(own?.fps ?? f?.fps ?? 16)
      setFrames(own?.frames ?? f?.default_frames ?? 49)
    }
    setSparse(own ? own.sparse ?? '' : rec?.sparse_attention ?? '')
    setInt8(own ? !!own.int8 : !!rec?.int8_attention)
    if (own) return
    const picks = (rec?.loras ?? []).filter((r) => loraChoices.some((l) => l.id === r.model_id))
    if (picks.length) {
      setLoraPicks((list) => [
        ...list.filter((p) => !models.find((m) => m.id === p.model_id)?.features?.turbo
          && !picks.some((r) => r.model_id === p.model_id)),
        ...picks,
      ])
    }
  }
  useEffect(() => {
    if (recFor && selected) settleModel(mode as 'image' | 'audio' | 'video', selected)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- nur beim Wechsel des Modells
  }, [recFor])
  // Ein Format, das dieses Modell nicht kennt, fällt auf seine Vorwahl. Nur unter Video: In den anderen Reitern gibt es keine
  // Formate, dort ging das eingestellte bei jedem Wechsel verloren. Läuft nach der Vorwahl oben und sieht deren Wert (cur).
  useEffect(() => {
    if (mode !== 'video' || !selected) return
    const [w, h] = blocking && selected.workflow === BLOCKING_WORKFLOW ? [1344, 768] : vfeat?.recommended?.size ?? [0, 0]
    setVidSize((cur) => (videoSizes.some((s) => s.label === cur.label) ? cur
      : videoSizes.find((s) => s.w === cur.w && s.h === cur.h) ?? videoSizes.find((s) => s.w === w && s.h === h) ?? videoSizes[0]))
    // eslint-disable-next-line react-hooks/exhaustive-deps -- vfeat und blocking gehören zum gewählten Modell
  }, [mode, selected?.id, videoSizes, vidSize.label])
  // „Das Format folgt dem Startbild“ (Konzept, Weg „Mit Startbild“; CLAUDE.md: Seitenverhältnis des Startbilds treffen):
  // Wird ein Startbild gewählt, stellt sich das Format auf das nächste passende Seitenverhältnis, bei gleich gutem auf
  // die Größe nahe der bisherigen, in derselben Qualität. Einmal je Startbild und Modell; ein danach selbst gewähltes Format
  // bleibt.
  const videoSizesRef = useRef(videoSizes)
  videoSizesRef.current = videoSizes
  const startAspectFor = useRef<Record<string, string>>({})
  useEffect(() => {
    const model = selected?.id ?? ''
    if (!wayStart || !sourceId || !model || startAspectFor.current[model] === sourceId) return
    const url = sourceImages.find((a) => a.id === sourceId)?.url
    if (!url) return
    let alive = true
    const img = new Image()
    img.onload = () => {
      if (!alive || !img.naturalWidth || !img.naturalHeight) return
      startAspectFor.current[model] = sourceId
      const aspect = img.naturalWidth / img.naturalHeight
      setVidSize((cur) => (aspectDiffers(cur, aspect)
        ? closestSize(sameQuality(videoSizesRef.current, cur), aspect, cur) ?? cur : cur))
    }
    img.src = url
    return () => {
      alive = false
    }
  }, [wayStart, sourceId, sourceImages, selected?.id])
  // Videos zur Auswahl auch für MiniMax H3 Referenz (Layout-Video, Standbilder aus einem Video; seit 1.9.14): vorher nur
  // für LTX-2.5 geladen, die Auswahl des Layout-Videos bot dort nur frisch hochgeladene an
  const wantVideos = isLtx25 || !!vfeat?.guide_video || (mode === 'video' && (vfeat?.references ?? 0) > 0) || editFor !== null
  const [videoLimit, setVideoLimit] = useState(VIDEO_PAGE)
  const [videoMore, setVideoMore] = useState(false)
  useEffect(() => {
    // auch hochgeladene Aufnahmen (WAV, MP3 …: kind upload, nach Endung; seit 1.9.3, vorher nur erzeugte Töne)
    if (vfeat?.audio_input) api.assetPage({ media: 'audio', limit: 60, offset: 0 }).then(setAudioAssets).catch(() => setAudioAssets([]))
    if (wantVideos) {
      // Eine Seite aus erzeugten und hochgeladenen Videos (seit 1.9.16; vorher 30 erzeugte und was unter den letzten 60
      // Uploads ein Video war), „Weitere laden“ steht unter der Auswahl
      api.assetPage({ media: 'video', limit: videoLimit + 1, offset: 0 }).then((page) => {
        const list = page.slice(0, videoLimit).filter((a) => !/\.gif$/i.test(a.filename)) // kein Video, aus dem ein Clip wird
        setVideoMore(page.length > videoLimit)
        setVideoAssets(list.filter((a) => a.kind === 'video'))
        setLayoutUploads(list.filter((a) => a.kind !== 'video'))
      }).catch(() => { /* die Listen bleiben, wie sie waren */ })
    }
  }, [vfeat?.audio_input, wantVideos, videoLimit, results])
  // Aufnahmen, aus denen sich eine Stimme übernehmen lässt: Ton (auch eigene Sprecherzeilen), Videos mit Ton, Uploads
  useEffect(() => {
    if (mode !== 'speech') return
    Promise.all([api.assetPage({ media: 'audio', limit: 60, offset: 0 }), api.assetPage({ media: 'video', limit: 30, offset: 0 })])
      .then(([aud, vid]) => setVoiceRefs([...aud, ...vid]))
      .catch(() => setVoiceRefs([]))
  }, [mode, results])
  // Fehlt eine optionale Datei (eigene Freigabe auf Hugging Face), nennt der Weg sie mit „Zusätze laden“ (extrasLine)
  const setLoraStrength = (id: string, strength: number) =>
    setLoraPicks((list) => list.map((p) => (p.model_id === id ? { ...p, strength } : p)))

  // Was das gewählte Bildmodell kann (registry.features_for). Fehlt ein Eintrag, gilt
  // das alte Verhalten: alles anbieten.
  const feat = mode === 'image' ? selected?.features : undefined
  // Bildmodelle melden es über features.negative_prompt, destillierte Videomodelle (Kandinsky 6) ebenso
  const negWorks = selected?.features?.negative_prompt !== false
  // Was das Modell fest vorgibt, hat kein Feld und geht nicht in den Auftrag (seit 1.9.16; „Schritte“ stand bei LTX-2.5,
  // ohne etwas zu ändern)
  const isFixed = (key: string) => !!selected?.features?.fixed?.includes(key)
  const canImg2img = feat?.img2img !== false
  const canHires = feat?.hires !== false
  // Erweitern geht über Masken (Qwen) oder über ein Referenzbild (FLUX 3 und andere
  // Bearbeitungsmodelle; dort deutlich nahtloser). Stil-Referenzen (Krea 2) bearbeiten nichts.
  const styleRefs = feat?.reference_kind === 'style'
  const outpaintByRef = (feat?.references ?? 0) > 0 && feat?.outpaint === 'reference'
  const canOutpaint = (canImg2img && feat?.mask !== false) || outpaintByRef
  // „Bild erweitern“ angehakt, auch noch ohne Rand (dann wartet der Knopf)
  const extending = mode === 'image' && useSource && canOutpaint && outpaintOn
  const outpainting = extending && pad.left + pad.top + pad.right + pad.bottom > 0
  // „Vorhandenes Bild überarbeiten“ mit Rauschen auf dem Bild (Qwen & Co.) oder über das Bild als erste Referenz (FLUX 3 &
  // Co., seit 1.9.16 am selben Haken; vorher fehlte er dort, und das weiter gewählte Bild ging still nicht mit)
  const editByRefs = mode === 'image' && (feat?.references ?? 0) > 0 && !styleRefs && !canImg2img
  const canRework = mode === 'image' && (canImg2img || editByRefs)
  const reworking = canRework && useSource && !outpaintOn && !fillOn
  // Füllen: Maskenmodelle (Qwen) über die Maske, Bearbeitungsmodelle (FLUX 3) über ein grau markiertes Referenzbild;
  // nur dort gehen Figuren als weitere Referenzen mit (das Ausgangsbild ist dann „the first image“)
  const canFill = mode === 'image' && !!feat?.mask && !styleRefs
  const fillByRef = feat?.mask === 'reference'
  const filling = mode === 'image' && useSource && canFill && fillOn && !outpaintOn
  // Aufbau nach Vorlage: das gewählte Modell, wenn es Vorlagen nimmt, sonst Qwen-Image-2512; dorthin wechselt der Haken
  const structModel = mode === 'image' ? structureModel(models, selected ?? undefined) : undefined
  const structuring = !!structModel && structOn
  const structFits = structuring && selected?.id === structModel.id && !!feat?.controlnet
  const structReady = structFits && !!feat.controlnet && feat.controlnet.installed && (structMode !== 'pose' || feat.controlnet.pose)
  const structUrl = sourceImages.find((a) => a.id === structId)?.url
  const maxRefs = (mode === 'image' ? feat?.references : vfeat?.references) ?? 0
  // Beim Überarbeiten und Füllen über Referenzen ist das Ausgangsbild „the first image“ (so reiht es der Server ein), Figuren
  // und Referenzbilder zählen ab dem zweiten. Erweitern und eine Stilvorlage zum Ausgangsbild nehmen keine weiteren.
  const sourceFirst = (reworking && editByRefs) || (filling && fillByRef)
  const refOffset = sourceFirst ? 1 : 0
  const noRefs = extending || (filling && !fillByRef) || (reworking && styleRefs)
  const refRoom = noRefs ? 0 : Math.max(0, maxRefs - refOffset)
  const castRefIds = mode === 'image' ? castRefs?.reference_asset_ids ?? [] : []
  const allRefIds = [...castRefIds, ...refIds.filter((id) => !castRefIds.includes(id))]
    .filter((id) => !(sourceFirst && id === sourceId))
  // Wie der Prompt ein Bild nennt
  const refName = (i: number) => (feat?.reference_label === 'picture' ? `<Picture ${i + 1}>`
    : feat?.reference_label === 'image' ? `<image${i + 1}>` : `the ${ORDINAL[i] ?? `${i + 1}th`} image`)
  // MiniMax H3 Referenz: Referenzbilder statt Startbild, mindestens eins (im Prompt <Picture 1> …); seit dem Konzept
  // „NVAI im Fluss“ der Weg „Mit Referenzbildern“ (videoWays)
  const videoRefs = mode === 'video' ? refIds.slice(0, maxRefs) : []
  // Nimmt das neue Modell weniger Referenzen, bleiben die übrigen gewählt und blass markiert, sie gehen nur nicht mit (bis
  // 1.9.15 fielen sie aus der Auswahl und fehlten auch wieder zurück beim alten Modell)
  /** Die gewählten Referenzen, die es noch gibt (anderswo gelöschte fallen aus der Auswahl), höchstens so viele, wie
   *  das Modell nimmt; auch solche, die nicht mehr unter den neuesten Bildern stehen */
  const liveRefs = async (): Promise<string[]> => {
    const ids = allRefIds.slice(0, refRoom)
    const ok = await Promise.all(ids.map((id) => api.asset(id).then(() => true, () => false)))
    const gone = ids.filter((_, i) => !ok[i])
    if (gone.length) setRefIds((list) => list.filter((id) => !gone.includes(id)))
    return ids.filter((_, i) => ok[i])
  }
  // Modelle mit festen Formaten (Jeveration: nur 512 × 512) zeigen nur ihre eigenen. Mit einem Studio-Projekt unter
  // „Ablegen in“ kommt dessen Videoformat als Startbild-Größe dazu (auf Vielfache von 16, 1920 × 1080 → 1920 × 1088),
  // wenn das Modell 2 MP kann (FLUX 3 bis 2048²); kleinere Modelle malen Startbilder in ihren eigenen Formaten
  const startSizeFor = (f: Partial<ModelFeatures> | undefined): ModelSize | null => {
    if (!projectFormat || !f?.sizes?.some((x) => x.w * x.h >= 1.9e6)) return null
    const w = Math.ceil(projectFormat.width / 16) * 16
    const h = Math.ceil(projectFormat.height / 16) * 16
    return { label: t(`${w} × ${h} — Projektformat (Startbild)`, `${w} × ${h} — project format (start image)`), w, h }
  }
  const imageSizesFor = (m: ModelInfo | undefined): ModelSize[] => {
    const f = m?.features
    const base = f?.sizes_only && f.sizes?.length ? f.sizes : [...IMAGE_SIZES, ...(f?.sizes ?? [])]
    const start = startSizeFor(f)
    return start && !base.some((x) => x.w === start.w && x.h === start.h) ? [start, ...base] : base
  }
  // eslint-disable-next-line react-hooks/exhaustive-deps -- startSizeFor hängt nur an projectFormat
  const startSize = useMemo(() => startSizeFor(feat), [projectFormat, feat])
  // eslint-disable-next-line react-hooks/exhaustive-deps -- imageSizesFor hängt nur an projectFormat
  const sizes = useMemo(() => imageSizesFor(mode === 'image' ? selected : undefined), [projectFormat, feat])
  // Startbild im Projektformat: der Satz gegen Balken kommt ans Ende des Prompts (sichtbar im Hinweis unter dem Format)
  const startFrame = mode === 'image' && !!startSize && imgSize.w === startSize.w && imgSize.h === startSize.h
  const chips = useMemo(() => {
    if (!feat) return []
    const out: { text: string; ok: boolean }[] = [
      {
        text: negWorks
          ? t('Negativprompt wirkt', 'Negative prompt works')
          : t('Negativprompt wirkungslos', 'Negative prompt has no effect'),
        ok: negWorks,
      },
    ]
    if (feat.text_rendering) out.push({ text: t('Schrift im Bild', 'Text in images'), ok: true })
    if (feat.upsampler) out.push({ text: t('Prompt-Upsampler', 'Prompt upsampler'), ok: true })
    if (feat.references) {
      out.push({
        text: feat.reference_kind === 'style'
          ? t(`bis ${feat.references} Stil-Referenzen`, `up to ${feat.references} style references`)
          : t(`bis ${feat.references} Referenzbilder`, `up to ${feat.references} reference images`),
        ok: true,
      })
    }
    if (feat.bbox) out.push({ text: t('Platzierung per Box', 'Box placement'), ok: true })
    if (feat.sizes?.length) out.push({ text: t('eigene Formate', 'own sizes'), ok: true })
    if (feat.steps) {
      out.push({
        text: t(`${feat.steps} Schritte · CFG ${feat.cfg}`, `${feat.steps} steps · CFG ${feat.cfg}`),
        ok: true,
      })
    }
    return out
  }, [feat, negWorks])
  // Lizenzhinweis ohne harte Grenze (etwa FLUX Kommunity): steht im Klappmenü „Modell-Infos“
  const infoWarning = selected && !selected.license_badge
    && (mode === 'image' || (mode === 'video' && selected.commercial_ok === false))
    ? selected.warning ?? '' : ''

  // Ein modelleigenes Format gilt nach dem Wechsel nicht mehr -- zurück auf die Vorwahl des neuen Modells, sonst das
  // erste. Läuft nach der Vorwahl oben und sieht deren Wert (cur). Nur unter Bild: Die anderen Reiter kennen die Formate des
  // Bildmodells nicht, dort wurde aus 1440 × 1440 bei jedem Wechsel 832 × 1216.
  useEffect(() => {
    if (mode !== 'image' || !selected) return
    const [w, h] = feat?.recommended?.size ?? [0, 0]
    setImgSize((cur) => (sizes.some((s) => s.label === cur.label) ? cur
      : sizes.find((s) => s.w === cur.w && s.h === cur.h) ?? sizes.find((s) => s.w === w && s.h === h) ?? sizes[0]))
    // eslint-disable-next-line react-hooks/exhaustive-deps -- feat gehört zum gewählten Modell
  }, [mode, selected?.id, sizes, imgSize.label])

  const toggleRef = (id: string) =>
    setRefIds((list) =>
      list.includes(id) ? list.filter((x) => x !== id) : list.length < refRoom - castRefIds.length ? [...list, id] : list,
    )

  const removeSource = async (asset: Asset) => {
    setError(null)
    try {
      await api.deleteAsset(asset.id)
      setSourceImages((list) => {
        const rest = list.filter((a) => a.id !== asset.id)
        // War das ausgewählte Bild dabei, rückt das nächste nach (unter Video keins: dort nichts vorauswählen).
        if (sourceId === asset.id) {
          const next = mode === 'video' ? '' : rest[0]?.id ?? ''
          sourceAuto.current = !!next
          setSourceId(next)
        }
        return rest
      })
      setRefIds((list) => list.filter((id) => id !== asset.id))
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  const clearSources = async () => {
    setConfirmClearSources(false)
    setError(null)
    try {
      // Nur Bilder und Uploads des allgemeinen Verlaufs: Meshes und alles in Projektordnern (Studio) bleiben.
      const gone = sourceImages.filter((a) => !a.folder)
      // Was als Clip im Studio-Schnitt liegt, lehnt der Server ab (409): das bleibt, der Rest geht
      const done = await Promise.allSettled(gone.map((a) => api.deleteAsset(a.id)))
      const deleted = new Set(gone.filter((_, i) => done[i].status === 'fulfilled').map((a) => a.id))
      const rest = sourceImages.filter((a) => !deleted.has(a.id))
      setSourceImages(rest)
      setSourceId((cur) => (rest.some((a) => a.id === cur) ? cur : ''))
      setRefIds((list) => list.filter((id) => !deleted.has(id)))
      const kept = gone.length - deleted.size
      if (kept) {
        setError(t(`${kept} Bild(er) liegen als Clip im Studio-Schnitt und bleiben.`,
          `${kept} image(s) are clips in a Studio edit and stay.`))
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  const upload = async (file: File, to: 'source' | 'ref' | 'structure' = 'source') => {
    setError(null)
    try {
      const asset = await api.upload(file)
      setSourceImages((s) => [asset, ...s])
      if (to === 'source') {
        pickSource(asset.id)
        setSlotOpen((o) => (o === 'start' ? null : o))  // wie nach einem Klick in die Liste
      } else if (to === 'structure') setStructId(asset.id)
      else if (refIds.length < refRoom - castRefIds.length) setRefIds((r) => [...r, asset.id])
      else {
        setError(t(`Das Bild steht jetzt in der Auswahl, ist aber nicht angehakt: Mehr als ${refRoom} Referenzbilder nimmt das Modell hier nicht.`,
          `The image is in the selection now but not ticked: the model takes no more than ${refRoom} reference images here.`))
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  // Foto für „Person aus einem Foto“ unter Bild: nur im Abschnitt auswählen, nicht als Quell- oder Referenzbild
  const uploadPerson = async (file: File) => {
    setError(null)
    try {
      const asset = await api.upload(file)
      setSourceImages((s) => [asset, ...s])
      setPersonPhotoId(asset.id)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  // Größe des Quellbilds, damit das Outpainting das Zielformat vorher anzeigen kann.
  const sourceUrl = sourceImages.find((a) => a.id === sourceId)?.url
  const fillMask = fill && fill.src === sourceUrl ? fill.mask : null
  useEffect(() => {
    setSrcDims(null)
    if (!sourceUrl) return
    const img = new Image()
    img.onload = () => setSrcDims({ w: img.naturalWidth, h: img.naturalHeight, url: sourceUrl })
    img.src = sourceUrl
  }, [sourceUrl])
  // Überarbeiten im Seitenverhältnis des Ausgangsbilds, je Bild und Modell einmal, danach gilt die eigene Wahl: Ein anderes
  // Format setzte FLUX 3 neu zusammen, Qwen schnitt zu. Haken wieder weg: das Format von vorher
  const reworkFormat = useRef<{ key: string; before: ModelSize; set: ModelSize } | null>(null)
  useEffect(() => {
    if (mode !== 'image' || !selected) return
    const done = reworkFormat.current
    if (!reworking) {
      reworkFormat.current = null
      if (done?.key.startsWith(`${selected.id} `) && imgSize.w === done.set.w && imgSize.h === done.set.h) setImgSize(done.before)
      return
    }
    const key = `${selected.id} ${sourceId}`
    if (!srcDims || srcDims.url !== sourceUrl || done?.key === key) return
    const fit = closestSize(sizes, srcDims.w / srcDims.h, imgSize)
    if (!fit) return
    const before = done?.key.startsWith(`${selected.id} `) ? done.before : imgSize
    reworkFormat.current = { key, before, set: fit }
    if (fit.w !== imgSize.w || fit.h !== imgSize.h) setImgSize(fit)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- das Format selbst löst nichts aus, sonst ginge die eigene Wahl verloren
  }, [mode, reworking, srcDims, sourceUrl, selected?.id])
  const padTo = srcDims && {
    w: Math.round((srcDims.w + pad.left + pad.right) / 16) * 16,
    h: Math.round((srcDims.h + pad.top + pad.bottom) / 16) * 16,
  }
  const padPreset = (left: number, top: number, right: number, bottom: number) =>
    setPad({ left, top, right, bottom })

  // Schärfen beim Restaurieren: SeedVR2 (Art "upscale"), die für die Karte empfohlene Fassung zuerst.
  const upscalers = models.filter((m) => m.kind === 'upscale' && m.runnable && m.usable !== false)
  const upscaler = upscalers.find((m) => m.recommended) ?? upscalers[0]
  const seedvr2 = models.find((m) => m.kind === 'upscale' && m.usable !== false && m.recommended)
    ?? models.find((m) => m.kind === 'upscale' && m.usable !== false)
  // 3D braucht CUDA-Erweiterungen (Radeon, Arc, ältere GeForce: nein): dann kein Laden anbieten, textureNotice sagt es
  const no3d = models.some((m) => m.kind === '3d') && !models.some((m) => m.kind === '3d' && m.usable !== false)
  const nothingHere = models.length > 0 && !ownPanel(mode)
    && !models.some((m) => fitsMode(m, mode as GenMode) && m.usable !== false)
  const restoreEdits = restoreRepair || restoreColorize
  const restoreReady = !!sourceId && (restoreEdits ? available.length > 0 : restoreSharpen && !!upscaler)
  // Hat der Video-Weg, was er braucht (Startbild, Endbild, Layout-Video, Video zum Verlängern, Referenzbilder)?
  const wayReady = mode !== 'video' ? true
    : way === 'refs' ? videoRefs.length > 0
      : way === 'start' || way === 'loop' ? !!sourceId
        : way === 'ends' ? !!endId
          : way === 'layout' ? !!guideId && guideReady
            : way === 'extend' ? !!extendId
              : true
  const soundReady = mode !== 'video' || !needsSound || !!effAudio
  const talkModel = models.find((m) => m.kind === 'talking_photo' && m.installed && m.usable !== false)
  const talkNeed = talkModel ? undefined : models.find((m) => m.kind === 'talking_photo' && m.usable !== false)
  // Eine Person im Video spricht eine Aufnahme (seit 1.12.0): das dafür empfohlene Modell, geladen oder noch zu laden
  const speaker = speakingModel(models)
  /** Hinüber zu „Video“ mit diesem Modell, dazu Startbild und Aufnahme, soweit schon gewählt. Der Prompt gilt in allen
   *  Reitern, unter „Sprache“ steht darin der Satz: LongCat malte ihn als Untertitel ins Bild. Statt seiner kommt ein
   *  Vorschlag hinein, wie gesprochen wird; der Satz steht wieder da, wenn man zu „Sprache“ zurückgeht. */
  const lineBefore = useRef('')
  const speakInVideo = (m: ModelInfo, image?: string, sound?: string) => {
    const said = String([...results, ...audioAssets].find((a) => a.id === sound)?.meta?.text ?? '').trim()
    if (mode === 'speech' || !prompt.trim() || prompt.trim() === said) {
      lineBefore.current = prompt
      setPrompt(m.features?.speaking_prompt ?? '')
    }
    setMode('video')
    setModelId((c) => ({ ...c, video: m.id }))
    setWay('start')
    if (image) pickSource(image)
    if (sound) setAudioId(sound)
    setSlotOpen(image ? (sound ? null : 'sound') : 'start')
    setFocusPrompt((n) => n + 1)
  }
  useEffect(() => {
    if (mode !== 'speech' || !lineBefore.current) return
    const line = lineBefore.current
    lineBefore.current = ''
    setPrompt((cur) => (models.some((m) => m.features?.speaking_prompt === cur) ? line : cur))
    // eslint-disable-next-line react-hooks/exhaustive-deps -- nur beim Wechsel des Reiters
  }, [mode])
  const canGenerate =
    mode === 'speech'
      ? (talkPhoto && !talkModel ? false
        : talkPhoto && talkAudio ? true
          : !!prompt.trim() && !!speechPick && (voiceMode === 'design' || !!voiceId))
      : mode === 'restore'
      ? restoreReady
      : mode === '3d'
      ? !!sourceId && (!meshWorker || meshWorker.ready)
      : mode === 'video'
        ? !!prompt.trim() && wayReady && soundReady
        : extending
          ? outpainting && !!sourceId
          : filling
          ? !!sourceId && !!fillMask
          : reworking
          ? !!prompt.trim() && !!sourceId
          : structuring
          ? !!prompt.trim() && structReady && !!structUrl
          : !!prompt.trim()
  // Warum „Generieren“ gesperrt ist (oder nicht erweitert), wenn es sonst nirgends zu sehen ist, etwa bei zugeklappter
  // Feineinstellung
  const blockedHint = busy ? null
    : extending && !outpainting
        ? t('Zum Erweitern erst einen Rand angeben, etwa „↔ breiter“.', 'To extend, set a border first, for example “↔ wider”.')
      : reworking && !sourceId
        ? t('Zum Überarbeiten erst ein Ausgangsbild wählen.', 'To rework, first choose a source image.')
      : structuring && !structFits
        ? t(`Aufbau nach Vorlage rechnet ${structModel.name}: dieses Modell wählen oder den Haken entfernen.`,
          `Structure from a template needs ${structModel.name}: choose that model or untick the box.`)
      : structuring && !structReady
        ? t('Für den Aufbau nach Vorlage fehlt noch ein Zusatz: oben unter „Zusätze“ laden.', 'The structure from a template still needs an add-on: download it above under "Extras".')
      : structuring && !structUrl
        ? t('Erst eine Vorlage wählen oder hochladen.', 'First choose or upload a template.')
      : speechNeedsLang && !talkAudio
        ? t('Erst die Sprache des Textes wählen: Chatterbox erkennt sie nicht selbst.',
          'First choose the language of the text: Chatterbox does not detect it by itself.')
      : mode === 'speech' && voiceMode === 'record' && !voiceId && !(talkPhoto && talkAudio)
        ? t('Erst deine Stimme aufnehmen.', 'First record your voice.')
      : mode === 'speech' && voiceMode === 'clone' && !voiceId && !(talkPhoto && talkAudio)
        ? t('Erst eine Aufnahme der Stimme wählen oder hochladen.', 'First choose or upload a recording of the voice.')
      : nothingHere ? null
      : mode === 'restore' && !sourceId
        ? t('Erst ein Foto wählen oder hochladen.', 'First choose or upload a photo.')
      : meshHint ? meshHint
      : mode === '3d' && !sourceId
        ? t('Erst ein Bild wählen oder hochladen.', 'First choose or upload an image.')
      : mode === 'image' && filling && !(sourceId && fillMask)
        ? t('Zum Füllen erst ein Ausgangsbild wählen und darauf ein Rechteck ziehen.',
          'To fill, first choose a source image and drag a rectangle on it.')
        : mode === 'restore' && !restoreEdits && !(restoreSharpen && upscaler)
          ? t('Mindestens einen Schritt wählen.', 'Choose at least one step.')
          : mode === 'video' && !wayReady
            ? (way === 'refs' ? t('Für diesen Weg fehlt noch: mindestens ein Referenzbild.', 'This path still needs: at least one reference image.')
              : way === 'ends' ? t('Für diesen Weg fehlt noch: das Endbild.', 'This path still needs: the end image.')
                : way === 'layout' ? (guideReady
                  ? t('Für diesen Weg fehlt noch: das Layout-Video.', 'This path still needs: the layout video.')
                  : t('Für Layout-Videos fehlt noch die Layout-To-Render-LoRA (oben bei „Weg“).',
                    'Layout videos still need the Layout-To-Render LoRA (see “Path” above).'))
                  : way === 'extend' ? t('Für diesen Weg fehlt noch: das Video zum Verlängern.', 'This path still needs: the video to extend.')
                    : t('Für diesen Weg fehlt noch: das Startbild.', 'This path still needs: the start image.'))
            : !soundReady ? t('Es fehlt noch: die Aufnahme, die gesprochen wird.', 'Still needed: the recording to be spoken.')
            : null
  // Sonst fehlt nur noch der Text: leiser gesagt, denn so beginnt jeder Auftrag
  const emptyHint = busy || canGenerate || blockedHint || prompt.trim() || mode === '3d' || mode === 'restore' || (mode === 'speech' && !speechPick) ? null
    : mode === 'speech' ? t('Noch leer: der Text, der gesprochen wird.', 'Still empty: the text to be spoken.')
      : t('Noch leer: der Prompt.', 'Still empty: the prompt.')

  // Prompt ausbauen geht mit jedem Modell, braucht aber die Upsampler-Datei von FLUX 3.
  const mmFl2va = selected?.family === 'minimax_h3' || selected?.family === 'minimax_h3_fast'
  // Videos schreibt ein unverändertes Sprachmodell (jobs.text_writer), das mit FLUX 3, Krea 2 oder MOSS-Image schon da ist
  const canExpand = canExpandPrompt(models, mode !== 'video' ? 'image' : mmFl2va ? 'minimax' : 'video')
  const expandTarget: ExpandTarget =
    mode === 'image' ? 'image'
      : mode === '3d' ? '3d'
        : mode === 'audio' ? (selected?.family === 'stable_audio3' ? 'music_sa3' : 'sfx')
          : mmFl2va ? 'minimax'
          : effMultishot ? 'video_multishot'
            : effStart ? 'video_start'
              : makesSound(selected) ? 'video_sound' : 'video'

  const expandPrompt = async () => {
    if (expanding || busy || !prompt.trim()) return
    setExpanding(true)
    setError(null)
    try {
      // Was der Auftrag als „the first image“ … sieht, liest auch der Ausbauer in dieser Reihenfolge; eine Stilvorlage nicht:
      // Ihr Inhalt gehört nicht in den Text
      const refs = expandTarget === 'image' && maxRefs > 0
        ? styleRefs ? [] : extending ? (outpaintByRef && sourceId ? [sourceId] : [])
          : [...(sourceFirst && sourceId ? [sourceId] : []), ...await liveRefs()]
        : expandTarget === 'video_start' ? [effStart]
          // MiniMax: Startbild und Endbild mitlesen; ein Endbild allein beschreibt der Text
          : expandTarget === 'minimax' && effStart ? [effStart, ...(effEnd ? [effEnd] : [])] : []
      const sent = prompt
      const r = await api.expandPrompt({
        prompt: sent, target: expandTarget,
        // Das Format zählt nur für Bilder (den Aufbau); das zuletzt eingestellte Bildformat sagt über ein Video nichts
        ...(expandTarget === 'image' ? { width: imgSize.w, height: imgSize.h } : {}),
        ...(refs.length ? { reference_asset_ids: refs } : {}),
      })
      // Inzwischen weitergetippt (seit 1.8.1, wie im Studio): nichts überschreiben
      if (promptNow.current !== sent) {
        setError(t('Der Prompt wurde inzwischen geändert; der ausgebaute Text ist nicht übernommen.',
          'The prompt was changed in the meantime; the expanded text was not applied.'))
        return
      }
      setPromptBefore(sent)
      setPromptAfter(null)
      setExpandedAs({ text: r.expanded, target: expandTarget })
      setPrompt(r.expanded)
      setExpandSecs(r.seconds)
      // Schon ausgebaut: FLUX 3 soll ihn nicht ein zweites Mal umschreiben.
      if (mode === 'image' && feat?.upsampler) setUpsample(false)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setExpanding(false)
    }
  }

  /** Zwischen eigenem und ausgebautem Prompt wechseln; der andere bleibt mit seinen Änderungen gemerkt (bis 1.9.15 war der
   *  ausgebaute nach „Zurück“ weg) */
  const undoExpand = () => {
    if (promptBefore === null) return
    setPromptAfter(prompt)
    setPrompt(promptBefore)
    setPromptBefore(null)
    if (mode === 'image' && feat?.upsampler) setUpsample(true)
  }
  const redoExpand = () => {
    if (promptAfter === null) return
    setPromptBefore(prompt)
    setPrompt(promptAfter)
    setPromptAfter(null)
    if (mode === 'image' && feat?.upsampler) setUpsample(false)
  }
  // Prompt geleert: ein neuer Einfall, die Knöpfe zum vorigen verschwinden mit ihm
  useEffect(() => {
    if (prompt.trim()) return
    setPromptBefore(null)
    setPromptAfter(null)
  }, [prompt])

  // 3D aus Text: erst ein Bild mit dem aktiven Bildmodell, das dann als Quellbild dient.
  const imageModel = models.find((m) => m.kind === 'image' && m.runnable && m.usable !== false && m.id === modelId.image)
  // Der Auftrag „Quellbild erzeugen“ (auch für seine Zeit am Knopf)
  const meshImagePlan = (): Plan => ({
    kind: 'txt2img',
    params: {
      // Ein für 3D ausgebauter, unveränderter Prompt enthält die Angaben schon.
      prompt: expandedAs?.target === '3d' && expandedAs.text === prompt ? prompt
        : `${prompt.trim().replace(/[ .,]+$/, '')}. ${MESH_SUFFIX}`,
      negative_prompt: imageModel?.features?.negative_prompt === false ? '' : MESH_NEGATIVE,
      model_id: imageModel?.id ?? null,
      steps: null, seed: seed ? Number(seed) : null,
      width: 1024, height: 1024, batch_size: 1,
    },
  })
  const meshImage = async () => {
    if (busy || !prompt.trim() || sending.current) return
    sending.current = true  // ein Doppelklick schickt ihn nicht doppelt (seit 1.8.1, wie generate)
    setError(null)
    try {
      const job = await sendPlan(meshImagePlan())
      startJob(job, { mode: '3d', title: t('Quellbild erzeugen', 'Create source image'), model: imageModel, est: meshEst })
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      sending.current = false
    }
  }

  // Person aus einem Foto: ein Bildmodell mit Referenzbildern nimmt das Foto als Vorlage, behält das Gesicht und
  // erzeugt vier Startbilder im Videoformat (kleine Formate größer, siehe personSize). Gemessen 24.10. mit FLUX 3:
  // ~95 s für vier Bilder bei 1280 × 704, 242–247 s bei 1920 × 1088 (mit zwei Referenzen); das Gesicht trifft es
  // besser, wenn das Foto nur Kopf und Schultern zeigt (dafür „Zuschneiden“). Stilvorlagen (Krea 2) halten kein Gesicht.
  const personModels = models
    .filter((m) => m.kind === 'image' && m.runnable && m.usable !== false && (m.features?.references ?? 0) > 0
      && m.features?.reference_kind !== 'style')
    .sort((a, b) => Number(b.recommended) - Number(a.recommended) || Number(b.family === 'flux3') - Number(a.family === 'flux3'))
  const personModel = personModels.find((m) => m.id === personModelId) ?? personModels[0]
  const choosePersonModel = (id: string) => {
    setPersonModelId(id)
    try {
      localStorage.setItem('nvai-person-model', id)
    } catch {
      /* privates Fenster */
    }
  }
  // Weitere geeignete Modelle, die noch fehlen: je Familie eines, als Hinweis auf „Modelle“
  const morePersonModels = [...new Map(models
    .filter((m) => m.kind === 'image' && !m.installed && m.usable !== false && (m.features?.references ?? 0) > 0
      && m.features?.reference_kind !== 'style' && !personModels.some((p) => p.family === m.family))
    .map((m) => [m.family, m.name.replace(/\s*\(.*\)\s*$/, '')])).values()]
  // Zielformat: unter Video das Videoformat, unter Bild das gewählte Bildformat
  const personTarget = mode === 'image' ? imgSize : vidSize
  const personWork = personSize(personTarget.w, personTarget.h)
  const personMinutes = personModel?.family === 'flux3'
    ? (personWork.w * personWork.h > 1_500_000 ? 4 : 1.5)
    : personModel?.family === 'qwenimageedit' ? (personWork.w * personWork.h > 1_500_000 ? 5 : 2.5) : null
  // Das Gesicht kommt aus dem Startbild (unter Bild aus dem Foto des Abschnitts); ist das ein Ergebnis dieser Funktion,
  // aus dessen Vorlage (bis zum Foto zurück). asset=null: Das Foto ist inzwischen gelöscht.
  const personSrc = mode === 'image' ? personPhotoId : sourceId
  useEffect(() => {
    let alive = true
    const find = async (id: string) => sourceImages.find((a) => a.id === id) ?? await api.asset(id).catch(() => null)
    ;(async () => {
      if (!personSrc) {
        setFacePhoto(null)
        return
      }
      let id = personSrc
      let a = await find(id)
      for (let i = 0; i < 20 && isPersonResult(a); i++) {
        const ref = a?.meta?.reference_asset_ids?.[0]
        if (typeof ref !== 'string' || !ref) break
        id = ref
        a = await find(ref)
      }
      if (alive) setFacePhoto({ id, asset: a ?? null })
    })()
    return () => {
      alive = false
    }
  }, [personSrc, sourceImages])
  // Der Auftrag „Vier Bilder“ bzw. „Vier Startbilder“ (auch für seine Zeit am Knopf)
  const personPlan = (): Plan | null => {
    if (!personModel) return null
    const role = roleText.trim().replace(/[ .]+$/, '')
    // Unter Video ein Filmstandbild mit Luft über dem Kopf (die Kamera bewegt sich noch), unter Bild bestimmt die
    // Rolle den Stil; halbnah in beiden, damit das Gesicht genug Pixel hat
    const tail = `, with exactly the same face, eyes, nose, mouth and hair color: ${role}. `
      + 'Medium shot from the waist up, the face clearly visible'
    return {
      kind: 'txt2img',
      params: {
        prompt: mode === 'video' ? `${PERSON_HEAD}${tail}, free space above the head.` : `${PERSON_IMAGE_HEAD}${tail}.`,
        negative_prompt: '', model_id: personModel.id, steps: null, seed: seed ? Number(seed) : null,
        width: personWork.w, height: personWork.h, batch_size: 4,
        reference_asset_ids: [facePhoto?.id ?? personSrc ?? 'ref'],
        // Das Gesicht zählt: Foto in voller Referenzgröße, nicht die 0,5 MP der Startbilder aus Karten (seit 1.9.2)
        reference_megapixels: 1.0,
        project_id: projectId || null,
      },
    }
  }
  const personImages = async () => {
    if (busy || !roleText.trim() || !facePhoto?.asset || !personModel || sending.current) return
    setError(null)
    const p = personPlan()
    if (!p) return
    sending.current = true  // Doppelklick: sonst zwei FLUX-Aufträge (seit 1.8.1)
    try {
      const job = await sendPlan(p)
      startJob(job, {
        mode,
        title: mode === 'video' ? t('Vier Startbilder erzeugen', 'Create four start images') : t('Vier Bilder erzeugen', 'Create four images'),
        model: personModel, est: personEst,
      })
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      sending.current = false
    }
  }

  // Abschnitt „Person aus einem Foto“: unter Video bei den Startbildern (Foto = gewähltes Startbild, vier Startbilder im
  // Videoformat), seit 23.11.2026 auch unter Bild (Nutzer: „baue die szene aus dem foto auch unter fotos ein, es ist
  // zwar redundant aber stört nicht“) mit eigener Fotoauswahl und vier Bildern im gewählten Format. Modell, Zuschneiden
  // und die Regel „Vorlage immer das Foto“ sind dieselben.
  const personSection = () => {
    const forVideo = mode === 'video'
    return (
      <>
        <details className="mesh-from-text" open={!!roleText.trim()}>
          <summary>{t('Person aus einem Foto (optional)', 'Person from a photo (optional)')}</summary>
          <p className="hint small">
            {forVideo ? t('Das Foto oben als Startbild wählen oder hochladen und hier auf Kopf und Schultern '
              + 'zuschneiden. Dann beschreiben, wer die Person sein soll: Stil, Kleidung, Ort. Das Modell behält '
              + 'das Gesicht und erzeugt vier Startbilder im Videoformat. Die vier in voller Größe vergleichen '
              + '(anklicken), das ähnlichste oben auswählen, dann unten Bewegung und Gesprochenes beschreiben.',
            'Pick or upload the photo as the start image above and crop it to head and shoulders here. Then '
              + 'describe who the person should be: style, clothing, place. The model keeps the face and creates '
              + 'four start images in the video format. Compare the four at full size (click them), pick the '
              + 'most similar one above, then describe the motion and what is said below.')
            : t('Das Foto hier wählen oder hochladen und auf Kopf und Schultern zuschneiden. Dann beschreiben, '
              + 'wer die Person sein soll und wo: Stil, Kleidung, Ort. Das Modell behält das Gesicht und erzeugt '
              + 'vier Bilder im gewählten Format, halbnah, damit das Gesicht genug Pixel hat. Die vier in voller '
              + 'Größe vergleichen (anklicken).',
            'Pick or upload the photo here and crop it to head and shoulders. Then describe who the person '
              + 'should be and where: style, clothing, place. The model keeps the face and creates four images in '
              + 'the chosen size, as a medium shot so the face gets enough pixels. Compare the four at full size '
              + '(click them).')}
          </p>
          {!forVideo && (
            <>
              {sourceImages.length > 0 && (
                <div className="source-grid" ref={chainWheel}>
                  {sourceImages.map((a) => (
                    <div key={a.id} className={personPhotoId === a.id ? 'source selected' : 'source'}
                      title={a.prompt || a.filename}>
                      <img src={a.url} alt={a.prompt} loading="lazy"
                        onClick={() => setPersonPhotoId((cur) => (cur === a.id ? '' : a.id))} />
                    </div>
                  ))}
                </div>
              )}
              {moreSourcesButton}
              <button className="btn small ghost full" onClick={() => personFileRef.current?.click()}>
                {t('Foto hochladen', 'Upload photo')}
              </button>
              <input ref={personFileRef} type="file" accept="image/*" style={{ display: 'none' }}
                onChange={(e) => {
                  const f = e.target.files?.[0]
                  e.target.value = ''
                  if (f) uploadPerson(f)
                }} />
            </>
          )}
          {facePhoto && (
            <div className="person-photo">
              {facePhoto.asset
                ? <img src={facePhoto.asset.thumb_url || facePhoto.asset.url} alt="" />
                : <span className="person-photo-gone">?</span>}
              <div>
                <span className="small">{t('Gesicht aus diesem Foto', 'Face from this photo')}</span>
                {!facePhoto.asset ? (
                  <p className="hint small warn">
                    {forVideo
                      ? t('Das Foto zu diesem Startbild ist gelöscht. Oben dein Foto wählen oder neu hochladen.',
                        'The photo behind this start image was deleted. Pick your photo above or upload it again.')
                      : t('Das Foto zu diesem Bild ist gelöscht. Hier dein Foto wählen oder neu hochladen.',
                        'The photo behind this image was deleted. Pick your photo here or upload it again.')}
                  </p>
                ) : facePhoto.id !== personSrc && (
                  <p className="muted small">
                    {/* Je ein ganzer Satz, damit die Sprachpakete (zh, fr) ihn finden */}
                    {forVideo
                      ? t('Neue Versuche nehmen immer dieses Foto, nicht das gewählte Startbild: sonst malt das Modell '
                        + 'jedes Mal das letzte Ergebnis nach, und das Gesicht wird von Runde zu Runde schlechter.',
                      'New attempts always use this photo, not the selected start image: otherwise the model repaints '
                        + 'the last result each time and the face gets worse with every round.')
                      : t('Neue Versuche nehmen immer dieses Foto, nicht das gewählte Ergebnis: sonst malt das Modell '
                        + 'jedes Mal das letzte Ergebnis nach, und das Gesicht wird von Runde zu Runde schlechter.',
                      'New attempts always use this photo, not the selected result: otherwise the model repaints '
                        + 'the last result each time and the face gets worse with every round.')}
                  </p>
                )}
                <button className="btn small ghost" disabled={!facePhoto.asset || busy}
                  onClick={() => setCropOpen(true)}
                  title={t('Ausschnitt mit Kopf und Schultern wählen, mit Beispielkontur',
                    'Choose a head-and-shoulders crop, with an example outline')}>
                  {t('Zuschneiden', 'Crop')}
                </button>
              </div>
            </div>
          )}
          {personModels.length > 0 && (
            <label className="person-model">
              <span className="small">{t('Modell', 'Model')}</span>
              <select value={personModel?.id ?? ''} onChange={(e) => choosePersonModel(e.target.value)}>
                {personModels.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name}{m.commercial_ok ? '' : t(' – nicht kommerziell', ' – non-commercial')}
                  </option>
                ))}
              </select>
            </label>
          )}
          {personModel && (
            <p className="hint small">
              {personModel.family === 'flux3'
                ? t('FLUX 3 hielt im Test vom 24.10. das Gesicht. Lizenz: kommerziell nur unter 5 Mio. US-$ '
                  + 'Umsatz, jedes Bild vor dem Veröffentlichen prüfen.',
                'FLUX 3 kept the face in the test of 24 Oct. License: commercial use only below US$5M '
                  + 'revenue, review every image before publishing.')
                : personModel.family === 'qwenimageedit'
                  ? t('Qwen-Image-Edit-2511 (Apache-2.0, ohne Umsatzgrenze): Im Test vom 23.11. waren die '
                    + 'Augen sauber, das Gesicht aber weniger getroffen als mit FLUX 3, eher eine ähnliche Person. '
                    + 'Gut für Figuren; für echte Personen FLUX 3.',
                  'Qwen-Image-Edit-2511 (Apache-2.0, no revenue limit): in the test of 23 Nov the eyes were clean, '
                    + 'but the face was matched less well than with FLUX 3, more of a similar-looking person. Good for '
                    + 'characters; for real people use FLUX 3.')
                  : t(`${personModel.name}: mit echten Gesichtern hier nicht gemessen.`,
                    `${personModel.name}: not measured here with real faces.`)}
              {personWork.w !== personTarget.w && (forVideo
                ? t(` Gerechnet in ${personWork.w} × ${personWork.h}, damit das Gesicht genug Pixel hat; das Video `
                  + 'zieht es auf sein Format.',
                ` Rendered at ${personWork.w} × ${personWork.h} so the face gets enough pixels; the video scales it `
                  + 'to its format.')
                : t(` Gerechnet in ${personWork.w} × ${personWork.h}, damit das Gesicht genug Pixel hat.`,
                  ` Rendered at ${personWork.w} × ${personWork.h} so the face gets enough pixels.`))}
            </p>
          )}
          {morePersonModels.length > 0 && (
            <p className="muted small">
              {t(`Weitere mit Referenzbildern unter „Modelle“: ${morePersonModels.join(', ')}.`,
                `More with reference images under “Models”: ${morePersonModels.join(', ')}.`)}
            </p>
          )}
          <textarea
            value={roleText}
            onChange={(e) => setRoleText(e.target.value)}
            rows={3}
            placeholder={t(
              'z. B. als Superheldin in Blau und Grün mit langem Umhang, die bei Sonnenuntergang über einer Stadt schwebt',
              'e.g. as a superheroine in blue and green with a long cape, floating above a city at sunset',
            )}
          />
          <button
            className="btn small full"
            onClick={personImages}
            disabled={busy || !roleText.trim() || !facePhoto?.asset || !personModel}
            title={!personModel
              ? t('Braucht ein Bildmodell mit Referenzbildern', 'Needs an image model with reference images')
              : !facePhoto?.asset
                ? (forVideo ? t('Erst oben das Foto als Startbild wählen', 'First pick the photo as the start image above')
                  : t('Erst hier ein Foto wählen oder hochladen', 'First pick or upload a photo here'))
                : personMinutes
                  ? t(`Vier Bilder mit ${personModel.name} in ${personWork.w} × ${personWork.h}, rund `
                    + `${decimal(personMinutes)} Minuten`,
                  `Four images with ${personModel.name} at ${personWork.w} × ${personWork.h}, about ${decimal(personMinutes)} minutes`)
                  : t(`Vier Bilder mit ${personModel.name} in ${personWork.w} × ${personWork.h}`,
                    `Four images with ${personModel.name} at ${personWork.w} × ${personWork.h}`)}
          >
            {forVideo ? t('Vier Startbilder erzeugen', 'Create four start images')
              : t('Vier Bilder erzeugen', 'Create four images')}
            {/* Ehrliche Zeit auch hier (Konzept „NVAI im Fluss“) */}
            {personEst && <span className="flow-eta">{fmtEta(totalSeconds(personEst))}</span>}
          </button>
          {!personModel && (
            <p className="hint small warn">
              {t('Braucht ein Bildmodell mit Referenzbildern, z. B. FLUX 3 Image Klein:',
                'Needs an image model with reference images, e.g. FLUX 3 Image Klein:')}{' '}
              <button className="link-btn" onClick={onShowModels}>{t('unter „Modelle“ laden', 'download it under “Models”')}</button>
            </p>
          )}
        </details>
        {cropOpen && facePhoto?.asset && (
          <PhotoCrop url={facePhoto.asset.url}
            name={String(facePhoto.asset.meta?.original_name || facePhoto.asset.filename)}
            onDone={async (file) => {
              // Der Zuschnitt wird das neue Foto: unter Video als Startbild, unter Bild im Abschnitt
              await (forVideo ? upload(file) : uploadPerson(file))
              setCropOpen(false)
            }}
            onClose={() => setCropOpen(false)} />
        )}
      </>
    )
  }

  // Der Hinweis zum Prompt steht im leeren Feld selbst, nicht als Absatz darunter. Videomodelle mit eigenem Hinweis
  // (LTX-2.5, MiniMax H3) zeigen ihren statt des allgemeinen.
  const promptHint = mode === 'image' ? feat?.prompt_hint || '' : vfeat?.prompt_hint || HINT[mode]
  const placeholder = [promptHint, `${t('z. B.', 'e.g.')} ${feat?.placeholder
    || vfeat?.placeholder || PLACEHOLDER[mode]}`]
    .filter(Boolean).join('\n\n')

  // Sprecherstimme: Text, Stimme (beschreiben oder aus einer Aufnahme), Sprache. Eine eigene Aufnahme kommt über
  // „Hochladen“ dazu und steht dann gleich in der Liste.
  const pickVoice = (id: string) => {
    setVoiceAsset(id)
    const ref = voiceRefs.find((a) => a.id === id)
    // Eine eigene Sprecherzeile kennt ihren Text: dann wortgenau übernehmen; sonst das Feld leeren (seit 1.8.1:
    // vorher blieb der Text der vorigen Aufnahme stehen und verdarb das Übernehmen der Stimme)
    setVoiceText(ref?.meta?.speech && typeof ref.meta.text === 'string' ? ref.meta.text : '')
  }
  // 🗣️ Sprechendes Foto (seit 1.8.0): optionales Foto über dem Text; TalkingHead bewegt danach das Gesicht
  const talkSection = () => (
    <div className="talk-photo">
      <h3>{t('Foto, das spricht (optional)', 'Photo that speaks (optional)')}</h3>
      <div className="gen-slots">
        <Slot key="talk" label={t('Foto', 'Photo')} asset={slotImage(talkPhoto)} accept="image"
          empty={t('optional: wählen oder hierher ziehen', 'optional: choose or drag here')}
          open={slotOpen === 'talk'} onToggle={() => setSlotOpen((o) => (o === 'talk' ? null : 'talk'))}
          onClear={() => { setTalkPhoto(''); setTalkAudio(null) }} {...dropImage((id) => setTalkPhoto(id))} />
      </div>
      {slotOpen === 'talk' && (
        <div className="gen-pick">
          {imageGrid(talkPhoto, (id) => { setTalkPhoto(id); setSlotOpen(null) })}
          <button type="button" className="btn small ghost full" onClick={() => talkFileRef.current?.click()}>
            {t('Bild hochladen', 'Upload image')}
          </button>
          <input ref={talkFileRef} type="file" accept="image/*" hidden onChange={(e) => {
            const f = e.target.files?.[0]
            e.target.value = ''
            if (f) uploadImage(f).then((a) => { if (a) { setTalkPhoto(a.id); setSlotOpen(null) } })
          }} />
        </div>
      )}
      {talkPhoto && (
        <>
          <div className="gen-chips">
            <ChipSelect label={t('Qualität', 'Quality')} value={talkQuality}
              options={[{ value: 'full', label: t('Genau (Vorgabe)', 'Exact (default)') },
                { value: 'fast', label: t('Schnell, etwas weicher', 'Fast, slightly softer') }]}
              onChange={(v) => setTalkQuality(v === 'fast' ? 'fast' : 'full')}
              display={talkQuality === 'fast' ? t('Schnell', 'Fast') : t('Genau', 'Exact')} />
          </div>
          <p className="hint small">
            {t('TalkingHead bewegt Lippen, Kopf und Lider passend zur Stimme; das Gesicht kommt zurück ins Foto, das Video '
              + 'hat 25 Bilder je Sekunde und den Ton der Aufnahme. Am besten ein Foto von vorn, ein Gesicht, Mund geschlossen. '
              + 'Trainiert auf Englisch und Nepali; bei anderen Sprachen das Ergebnis ansehen. Höchstens 30 s. '
              + 'Gemessen: 7,8 s Sprache in 42 s (Genau) bzw. 17 s (Schnell).',
            'TalkingHead moves lips, head and eyelids to match the voice; the face goes back into the photo, the video has '
              + '25 frames per second and the sound of the recording. Best: a photo from the front, one face, mouth closed. '
              + 'Trained on English and Nepali; with other languages, check the result. At most 30 s. Measured: '
              + '7.8 s of speech in 42 s (exact) or 17 s (fast).')}
          </p>
          {speaker && (
            <p className="hint small">
              {t('Sollen sich auch Oberkörper und Hände bewegen: LongCat macht aus Foto und Aufnahme ein Video, die Lippen sitzen '
                + 'dort am genauesten; es rechnet deutlich länger.',
              'If the upper body and the hands should move too: LongCat turns photo and recording into a video, with the most '
                + 'exact lips; it takes much longer to compute.')}{' '}
              {talkAudio || !prompt.trim() ? (
                <button type="button" className="link-btn" onClick={() => speakInVideo(speaker, talkPhoto, talkAudio?.id)}>
                  {t('Als Video rechnen', 'Compute as a video')}
                </button>
              ) : t('Dafür zuerst den Satz ohne Foto sprechen lassen, danach am Ergebnis „Im Video sprechen lassen“.',
                'For that, first have the line spoken without the photo, then choose "Have it spoken in a video" at the result.')}
            </p>
          )}
          {/* Fehlt TalkingHead, hier gleich laden (seit 1.8.1): vorher stand die Karte im Ergebnisbereich, und ohne
              Ergebnis passierte auf „Laden …“ nichts */}
          {!talkModel && talkNeed && (
            <ModelNeed model={talkNeed} why={NEXT_WHY.talk} downloads={downloads} compact />
          )}
          {talkAudio && (
            <p className="talk-audio">
              {t('Spricht die Aufnahme: ', 'Speaks the recording: ')}<strong>{talkAudio.name}</strong>{' '}
              <button type="button" className="btn small ghost" onClick={() => setTalkAudio(null)}>
                {t('stattdessen einen Text sprechen', 'speak a text instead')}
              </button>
            </p>
          )}
        </>
      )}
    </div>
  )

  const speechControls = () => (
    <>
      {talkSection()}
      {!(talkPhoto && talkAudio) && (<>
      <h3>{t('Text', 'Text')}</h3>
      <textarea
        ref={promptRef}
        value={prompt}
        onChange={(e) => setPrompt(e.target.value)}
        placeholder={`${t('z. B.', 'e.g.')} ${PLACEHOLDER.speech}`}
        rows={5}
        maxLength={1500}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) generate()
        }}
      />
      <p className="hint small">{HINT.speech} {prompt.length > 1200 ? `(${prompt.length}/1500)` : ''}</p>
      {/* Seit 1.8.1: Was über 30 s hinausgeht, schneidet TalkingHead ab; vorher ohne Hinweis */}
      {talkPhoto && prompt.length > 420 && (
        <p className="hint small warn-text">
          {t('Mehr als rund 30 s Sprache: TalkingHead nimmt nur die ersten 30 s.',
            'More than about 30 s of speech: TalkingHead takes only the first 30 s.')}
        </p>
      )}

      <h3>{t('Stimme', 'Voice')}</h3>
      {/* wie im Studio (studio/VoiceSample.tsx): die eigenen Stimmen stehen gleich in der Auswahl */}
      <select className="voice-mode" aria-label={t('Stimme', 'Voice')} value={voiceMode === 'design' ? 'describe' : voiceMode === 'clone' ? 'asset' : voiceId ? `voice:${voiceId}` : 'record'}
        onChange={(e) => {
          const v = e.target.value
          setVoiceMode(v === 'describe' ? 'design' : v === 'asset' ? 'clone' : 'record')
          if (v !== 'describe' && v !== 'asset') setOwnVoice(v.startsWith('voice:') ? v.slice(6) : '')
        }}>
        <option value="describe">{t('beschreiben', 'describe')}</option>
        <MyVoiceOptions list={ownVoices.map(entryOf)} />
        <option value="record">{t('selbst aufnehmen', 'record it yourself')}</option>
        <option value="asset">{t('aus einer Aufnahme', 'from a recording')}</option>
      </select>
      {voiceMode === 'design' ? (
        <>
          <textarea
            value={voiceDesc}
            onChange={(e) => setVoiceDesc(e.target.value)}
            rows={3}
            maxLength={600}
            placeholder={t('z. B. eine ruhige, tiefe Männerstimme, etwa fünfzig, warm und leicht rau',
              'e.g. a calm, deep male voice, about fifty, warm and slightly rough')}
          />
          <p className="hint small">
            {t('Geschlecht, Alter, Tonlage, Tempo und Stimmung in einem Satz; leer wählt das Modell selbst. Jeder Seed '
              + 'klingt etwas anders: Für dieselbe Stimme in weiteren Sätzen eine gelungene Aufnahme unter „aus einer '
              + 'Aufnahme“ als Vorlage wählen.',
              'Gender, age, pitch, pace and mood in one sentence; empty lets the model choose. Every seed sounds a '
              + 'little different: for the same voice in further sentences, choose a good recording under “from a '
              + 'recording” as the reference.')}
          </p>
        </>
      ) : voiceMode === 'record' ? (
        <div className="vr-box">
          <VoiceRecorder language={speechLang} disabled={busy} current={ownPick} onGone={() => setOwnVoice('')}
            onAsset={(a, _said, spoken) => {
              setOwnVoice(a.id)
              // Chatterbox trifft eine echte Stimme am besten, braucht aber die Sprache
              if (speechLang === 'auto') setSpeechLang(spoken as SpeechLanguage)
            }} />
          {ownPick && <AccentField value={accent} recorded={ownPick.language} language={speechLang} able={canKeepAccent(models, speechLang)} onChange={setAccent} />}
        </div>
      ) : (
        <>
          <div className="voice-ref">
            <select value={voiceAsset} onChange={(e) => pickVoice(e.target.value)}>
              <option value="">{t('Aufnahme wählen …', 'Choose a recording …')}</option>
              {voiceRefs.filter((a) => !a.meta?.recorded).map((a) => (
                <option key={a.id} value={a.id}>
                  {a.kind === 'video' ? '▶ ' : '♪ '}
                  {(a.prompt || String(a.meta?.original_name || '') || a.filename).slice(0, 60)}
                  {a.meta?.seconds ? ` (${a.meta.seconds} s)` : ''}
                </option>
              ))}
            </select>
          </div>
          <div className="vr-box">
            <VoiceUpload folder={projects.find((x) => x.id === projectId)?.folder ?? null} disabled={busy} onAsset={(a) => {
              setVoiceRefs((list) => [a, ...list])
              setVoiceAsset(a.id)
              setVoiceText('')  // eine Datei kommt ohne Text (seit 1.8.1)
            }} />
          </div>
          {!isChatterbox && (
            <textarea
              value={voiceText}
              onChange={(e) => setVoiceText(e.target.value)}
              rows={2}
              maxLength={2000}
              placeholder={t('Was in der Aufnahme gesagt wird, wortgenau (optional)',
                'What is said in the recording, word for word (optional)')}
            />
          )}
          <p className="hint small">
            {isChatterbox
              ? t('Am besten 8–10 s durchgehend gesprochen, ohne Musik; ein Video mit Ton geht auch. Den Text der '
                + 'Aufnahme braucht Chatterbox nicht. Nur Aufnahmen, deren Sprecher zugestimmt haben.',
                'Ideally 8–10 s of continuous speech, no music; a video with sound works too. Chatterbox does not need '
                + 'the text of the recording. Only recordings whose speakers agreed.')
              : t('Genutzt werden die ersten 20 s, drei Sekunden reichen. Mit dem Text übernimmt das Modell auch '
                + 'Sprechweise und Betonung, ohne ihn nur den Stimmklang. Nur Aufnahmen, deren Sprecher zugestimmt haben.',
                'The first 20 s are used, three seconds are enough. With the text the model also takes over the way of '
                + 'speaking, without it only the sound of the voice. Only recordings whose speakers agreed.')}
          </p>
          {voiceRef && /\.(wav|mp3|flac|ogg|m4a|aac|opus)$/i.test(voiceRef.url) && (
            <KeepVoice key={voiceRef.id} assetId={voiceRef.id} said={voiceText} disabled={busy} start={voiceRef.kind === 'upload' ? voiceName(voiceRef).slice(0, 60) : ''}
              onKept={(id) => { setVoiceMode('record'); setOwnVoice(id) }} />
          )}
          {cloneReal && <AccentField value={accent} language={speechLang} able={canKeepAccent(models, speechLang)} onChange={setAccent} />}
        </>
      )}

      <h3>{t('Sprache', 'Language')}</h3>
      <select value={speechLang} onChange={(e) => setSpeechLang(e.target.value as SpeechLanguage)}>
        {SPEECH_LANGUAGES.map((l) => <option key={l.id} value={l.id}>{l.label}</option>)}
      </select>
      {voiceMode === 'clone' && speechLang === 'auto' && chatterboxModel && (
        <p className="hint small">
          {t('Tipp: Die Sprache des Textes wählen. Dann spricht Chatterbox, das eine echte Stimme gemessen treuer '
            + 'trifft (0,90–0,96 statt 0,47–0,95), mit drei bewerteten Takes.',
            'Tip: choose the language of the text. Then Chatterbox speaks, which measurably matches a real voice more '
            + 'closely (0.90–0.96 instead of 0.47–0.95), with three rated takes.')}
        </p>
      )}
      {speechNeedsLang && (
        <p className="hint warn small">
          {t('Chatterbox erkennt die Sprache nicht selbst: bitte die des Textes wählen.',
            'Chatterbox does not detect the language by itself: please choose the one of the text.')}
        </p>
      )}
      {speechNeed && !speechNeedsLang && (
        <p className="hint warn small">
          {t(`Diese Sprache spricht ${speechNeed.name}. `, `${speechNeed.name} speaks this language. `)}
          <button type="button" className="link-btn" onClick={onShowModels}>
            {t('Unter „Modelle“ laden', 'Download it under “Models”')}
          </button>
        </p>
      )}
      {isChatterbox && (
        <>
          <p className="hint small">
            {voiceMode === 'record' && !voiceId
              ? t(`Spricht mit ${speechPick?.name} und übernimmt die Stimme aus deiner Aufnahme.`,
                `Speaks with ${speechPick?.name} and takes the voice over from your recording.`)
              : voiceMode === 'clone' && !voiceAsset
              ? t(`Spricht mit ${speechPick?.name} und übernimmt die Stimme aus der Aufnahme, die du oben wählst.`,
                `Speaks with ${speechPick?.name} and takes over the voice from the recording you choose above.`)
              : cloneReal && talkPhoto
              ? t(`Spricht mit ${speechPick?.name} und übernimmt die Stimme aus der Aufnahme.`,
                `Speaks with ${speechPick?.name} and takes the voice over from the recording.`)
              : cloneReal
              ? t(`Spricht mit ${speechPick?.name}: übernimmt die Stimme aus der Aufnahme (das beste 10-s-Stück sucht `
                + 'es selbst), misst jeden Take auf Ähnlichkeit und richtige Wörter und legt den besten nach vorn.',
                `Speaks with ${speechPick?.name}: takes the voice over from the recording (it finds the best 10 s itself), `
                + 'measures every take for similarity and the right words and puts the best one first.')
              : voiceMode === 'clone'
              ? t(`Spricht mit ${speechPick?.name} und übernimmt die Stimme aus der Aufnahme.`,
                `Speaks with ${speechPick?.name} and takes the voice over from the recording.`)
              : <>
                {t(`Spricht mit ${speechPick?.name}. Ohne Aufnahme spricht eine eingebaute Stimme; eine Beschreibung wirkt hier nicht.`,
                  `Speaks with ${speechPick?.name}. Without a recording a built-in voice speaks; a description has no effect here.`)}
                {qwenSpeech && ` ${t('Qwen3-TTS kann diese Sprache nicht.', 'Qwen3-TTS cannot do this language.')}`}
              </>}
          </p>
          {/* Das sprechende Foto rechnet einen Satz mit der Vorgabe: Ausdruck und Takes gingen dort nicht mit */}
          {!talkPhoto && <div className="row">
            <label>
              {t('Ausdruck', 'Expression')}{' '}
              <select value={speechExpr} onChange={(e) => setSpeechExpr(e.target.value as 'calm' | 'lively' | 'tense')}>
                {SPEECH_EXPRESSION.map((x) => <option key={x.id} value={x.id}>{x.label}</option>)}
              </select>
            </label>
            <label>
              {t('Takes', 'Takes')}{' '}
              <select value={speechTakes} onChange={(e) => setSpeechTakes(Number(e.target.value))}>
                {[1, 2, 3, 4, 5, 6].map((n) => <option key={n} value={n}>{n}</option>)}
              </select>
            </label>
          </div>}
          <p className="hint small">
            {!talkPhoto && t('Rund 5 s je Take. ', 'About 5 s per take. ')}
            {t('Anhören: Aussprache und Betonung kann nur ein Mensch beurteilen, bei einer fremden '
              + 'Sprache am besten jemand, der sie spricht. Jede Ausgabe trägt ein unhörbares Wasserzeichen (KI-Stimme).',
              'Listen: only a person can judge pronunciation and intonation, for a foreign language '
              + 'ideally someone who speaks it. Every output carries an inaudible watermark (AI voice).')}
          </p>
        </>
      )}
      </>)}
    </>
  )

  const expandRow = () => (
    <div className="expand-row">
      <button
        className="btn small"
        onClick={expandPrompt}
        disabled={!canExpand || expanding || busy || !prompt.trim()}
        title={canExpand
          ? EXPAND_TIP[mode]
          : mode === 'video' && mmFl2va
            ? t('Braucht die „Prompt-Aufbereitung (Qwen3.5-9B)“, einen Zusatz von MiniMax H3 (7,3 GB) unter „Modelle“',
              'Needs “Prompt preparation (Qwen3.5-9B)”, an optional file of MiniMax H3 (7.3 GB) under “Models”')
            : t('Braucht den Upsampler von FLUX 3 Image Klein — das Modell unter „Modelle“ laden',
              'Needs the FLUX 3 Image Klein upsampler — download that model under “Models”')}
      >
        {expanding ? t('Baut aus …', 'Expanding …') : t('✨ Prompt ausbauen', '✨ Expand prompt')}
      </button>
      {promptBefore !== null && !expanding && (
        <button className="btn small ghost" onClick={undoExpand}>
          {t('Zurück zum eigenen Prompt', 'Back to my prompt')}
        </button>
      )}
      {promptAfter !== null && promptBefore === null && !expanding && (
        <button className="btn small ghost" onClick={redoExpand}>
          {t('Wieder zum ausgebauten Prompt', 'Back to the expanded prompt')}
        </button>
      )}
      {(expanding || promptBefore !== null || (!canExpand && !modelsLoading)) && (
        <span className="muted small">
          {expanding
            ? t('meist 3–40 s', 'usually 3–40 s')
            : promptBefore !== null
              ? t(`ausgebaut in ${expandSecs} s — lesen und streichen, was nicht stimmt`,
                `expanded in ${expandSecs} s — read it and remove what is wrong`)
              : mode === 'video' && mmFl2va
                ? t('Braucht den Zusatz „Prompt-Aufbereitung“ von MiniMax H3 (7,3 GB).',
                  'Needs the optional file “Prompt preparation” of MiniMax H3 (7.3 GB).')
                : t('Braucht FLUX 3 Image Klein (Upsampler).', 'Needs FLUX 3 Image Klein (upsampler).')}
        </span>
      )}
      {!canExpand && !modelsLoading && !expanding && promptBefore === null && (
        <button className="link-btn small" onClick={onShowModels}>{t('unter „Modelle“ laden', 'download it under “Models”')}</button>
      )}
    </div>
  )

  // 3D: Nur TRELLIS.2 liefert Texturen. Fehlt es, steht das gut sichtbar oben, mit Download.
  const trellis = models.find((m) => m.kind === '3d' && m.workflow === 'trellis2')
  const trellisDl = trellis ? downloads.active[trellis.id] : undefined
  const [dlError, setDlError] = useState<string | null>(null)

  const textureNotice = () => {
    // Ohne CUDA läuft 3D nicht (TripoSG und TRELLIS.2 brauchen CUDA-Erweiterungen, das Setup lässt es weg):
    // dann keine Werbung für 16 GB TRELLIS.2, sondern ein kurzer Hinweis.
    if (no3d) {
      return (
        <div className="texture-note important">
          <p>
            <strong>{t('3D braucht derzeit eine NVIDIA-Karte ab GTX 16 oder RTX 20.', '3D currently needs an NVIDIA card, GTX 16, RTX 20 or newer.')}</strong>{' '}
            {t('TripoSG und TRELLIS.2 nutzen CUDA-Erweiterungen, auf dieser Karte laufen sie nicht.',
              'TripoSG and TRELLIS.2 use CUDA extensions; they do not run on this card.')}
          </p>
        </div>
      )
    }
    if (!trellis) return null
    // In der installierten Fassung gibt es den TRELLIS.2-Worker nicht: kein Laden von 16 GB anbieten, die nie rechnen
    if (trellis.usable === false) {
      return meshHint ? null : (
        <div className="texture-note">
          <strong>{t('Ohne Texturen: ', 'No textures: ')}</strong>
          {t('TripoSG baut nur die Form. Farbe bringt „Vorderseite aus dem Bild übernehmen“, den Rest eine 3D-Software.',
            'TripoSG only builds the shape. “Take the front from the image” brings color, a 3D program the rest.')}
        </div>
      )
    }
    if (trellis.installed && trellis.runnable) {
      if (modelId['3d'] === trellis.id) return null
      return (
        <div className="texture-note">
          <strong>{t('Ohne Texturen: ', 'No textures: ')}</strong>
          {projectFront
            ? t('das gewählte Modell baut nur die Form; Farbe kommt allein aus deinem Bild. ',
              'the selected model only builds the shape; color comes from your image alone. ')
            : t('das gewählte Modell baut nur die Form, das Mesh bleibt grau. ',
              'the selected model only builds the shape, the mesh stays grey. ')}
          <button className="link-btn" onClick={() => setModelId((c) => ({ ...c, '3d': trellis.id }))}>
            {t('Auf TRELLIS.2 mit Texturen wechseln', 'Switch to TRELLIS.2 with textures')}
          </button>
        </div>
      )
    }
    const pct = trellisDl ? Math.round(trellisDl.progress * 100) : 0
    return (
      <div className="texture-note important">
        <p>
          <strong>{t('Wichtig: Texturen gibt es nur mit TRELLIS.2.', 'Important: textures only come with TRELLIS.2.')}</strong>{' '}
          {t(
            'TripoSG baut nur die Form, das Mesh ist grau und muss selbst texturiert werden. TRELLIS.2 '
              + '(MIT-Lizenz) legt Farbe, Metall und Rauheit als PBR-Texturen (2048²) mit UVs an, '
              + 'fertig für Unity, Blender und Co. Rund 2,5 Minuten pro Modell, ~14 GB VRAM.',
            'TripoSG only builds the shape: the mesh is grey and has to be textured by hand. TRELLIS.2 '
              + '(MIT license) creates color, metal and roughness as PBR textures (2048²) with UVs, '
              + 'ready for Unity, Blender and the like. About 2.5 minutes per model, ~14 GB VRAM.',
          )}
        </p>
        {trellisDl ? (
          <div className="dl">
            <div className="progress">
              <div className="bar" style={{ width: `${pct}%` }} />
            </div>
            <span className="muted small">
              {trellisDl.status === 'queued'
                ? t('wartet auf den laufenden Download', 'waiting for the running download')
                : `${pct} % · ${trellisDl.stage}`}
            </span>
          </div>
        ) : (
          <div className="row-gap">
            <button
              className="btn small primary"
              onClick={async () => {
                setDlError(null)
                try {
                  await downloads.start(trellis.id)
                } catch (e) {
                  setDlError(e instanceof Error ? e.message : String(e))
                }
              }}
            >
              {t(`⬇ TRELLIS.2 herunterladen (${dec(trellis.size_gb, 1)} GB)`, `⬇ Download TRELLIS.2 (${dec(trellis.size_gb, 1)} GB)`)}
            </button>
            <button className="link-btn" onClick={onShowModels}>
              {t('Alle 3D-Modelle ansehen', 'See all 3D models')}
            </button>
          </div>
        )}
        {dlError && <p className="hint warn small">{dlError}</p>}
      </div>
    )
  }

  // Mesh-Auftrag für ein Bild mit den Einstellungen unter „Mesh“ und „Freistellen“ (großer Knopf und „◈ 3D-Modell“)
  const meshParams = (m: ModelInfo | undefined, imageId: string): Mesh3DParams => {
    const textured = m?.workflow === 'trellis2'
    return {
      image_asset_id: imageId,
      model_id: m?.id ?? (modelId['3d'] || null),
      steps: Number(stepsFor('3d', m?.id ?? modelId['3d'])) || 50,
      seed: seed ? Number(seed) : null,
      faces: faces ? Number(faces) : textured ? 100000 : -1,
      remove_background: bgMode !== 'alpha',
      background_mode: bgMode,
      project_front: projectFront,
      ...(textured ? { resolution: 512, texture_size: textureSize, clean_specks: cleanSpecks } : {}),
    }
  }

  /** Der Auftrag des großen Knopfs mit genau den Parametern, die abgeschickt werden; dieselben gehen in die Schätzung.
   *  refs: beim Abschicken die noch vorhandenen Referenzbilder, für die Schätzung die gewählten. */
  const plan = (refs: string[]): Plan => {
    const common = {
      // Bild erweitern ohne eigenen Prompt (Nutzer 22.11.2026): ein neutraler Satz; FLUX 3 beschreibt das Vorlagenbild
      // dazu selbst (Upsampler), die Maskenmodelle bekommen wenigstens Stil, Licht und Perspektive vorgegeben
      prompt: mode === 'image' && outpainting && !prompt.trim() ? EXTEND_PROMPT
        : startFrame && !filling && !extending && !/fills the whole frame/i.test(prompt) ? `${prompt.trim()} ${FILL_FRAME}` : prompt,
      negative_prompt: negWorks ? negative : '',
      model_id: modelId[mode] || null,
      steps: steps && !isFixed('steps') ? Number(steps) : null,
      seed: seed ? Number(seed) : null,
      project_id: projectId || null,
    }
    if (mode === 'image') {
      return {
        kind: 'txt2img',
        params: {
          ...common,
          width: imgSize.w, height: imgSize.h, batch_size: batch,
          cfg: cfg && !isFixed('cfg') ? Number(cfg) : null,
          sampler: !isFixed('sampler') && sampler || null,
          scheduler: !isFixed('scheduler') && scheduler || null,
          hires: hires && canHires, hires_scale: hiresScale, hires_denoise: hiresDenoise,
          image_asset_id: filling || reworking || outpainting ? sourceId || null : null,
          denoise: reworking && canImg2img ? denoise : 1.0,
          mask_asset_id: filling ? fillMask : null,
          outpaint: outpainting ? [pad.left, pad.top, pad.right, pad.bottom] : null,
          ...(structReady && structUrl ? { controlnet_image_asset_id: structId, controlnet_preprocess: structMode, controlnet_strength: structStrength } : {}),
          reference_asset_ids: noRefs ? [] : refs,
          reference_megapixels: refMp,
          upsample_prompt: feat?.upsampler ? upsample : null,
          // Beim Erweitern gehen Figuren nicht mit, auch nicht ihre LoRAs
          loras: [...activeLoras, ...(extending ? [] : castRefs?.loras ?? []).filter((l) => !activeLoras.some((a) => a.model_id === l.model_id))],
        },
      }
    }
    if (mode === 'restore') {
      return {
        kind: 'restore',
        params: {
          image_asset_id: sourceId,
          repair: restoreRepair,
          repair_mode: restoreMode,
          colorize: restoreColorize,
          sharpen: restoreSharpen && !!upscaler,
          scale: restoreScale,
          notes: restoreNotes,
          batch_size: variants,
          model_id: restoreEdits ? modelId.restore || null : null,
          upscale_model_id: restoreSharpen && upscaler ? upscaler.id : null,
          seed: seed ? Number(seed) : null,
          project_id: projectId || null,
        },
      }
    }
    if (mode === 'speech' && talkPhoto) {
      return {
        kind: 'talking_photo',
        params: {
          image_asset_id: talkPhoto, audio_asset_id: talkAudio?.id ?? null,
          text: talkAudio ? '' : prompt,
          voice: voiceMode === 'design' ? voiceDesc : '',
          voice_asset_id: voiceId || null,
          voice_text: voiceMode === 'clone' ? voiceText : ownPick?.said ?? '',
          accent: cloneReal ? accent : 'keep',
          language: speechLang, speech_model_id: speechPick?.id ?? common.model_id, quality: talkQuality,
          seed: common.seed, project_id: common.project_id,
        },
      }
    }
    if (mode === 'speech') {
      return {
        kind: 'tts',
        params: {
          text: prompt,
          voice: voiceMode === 'design' ? voiceDesc : '',
          voice_asset_id: voiceId || null,
          voice_text: isChatterbox ? '' : voiceMode === 'clone' ? voiceText : ownPick?.said ?? '',
          accent: cloneReal ? accent : 'keep',
          language: speechLang,
          model_id: speechPick?.id ?? common.model_id, seed: common.seed, project_id: common.project_id,
          ...(isChatterbox ? {
            takes: speechTakes,
            exaggeration: (SPEECH_EXPRESSION.find((x) => x.id === speechExpr) ?? SPEECH_EXPRESSION[0]).exaggeration,
            cfg_weight: (SPEECH_EXPRESSION.find((x) => x.id === speechExpr) ?? SPEECH_EXPRESSION[0]).cfg_weight,
          } : {}),
        },
      }
    }
    if (mode === 'audio') return { kind: 'txt2audio', params: { ...common, seconds: Math.min(seconds, audioMax) } }
    if (mode === 'video') {
      return {
        kind: 'txt2video',
        params: {
          ...common, width: vidSize.w, height: vidSize.h,
          frames: isLtx25 ? ltxFrames : frames, fps: isLtx25 ? ltxFps : fps,
          // Nur, was zum Weg gehört (Konzept, Bildschirm B); der Rest bleibt eingestellt, wirkt aber nicht
          image_asset_id: effStart || null,
          reference_asset_ids: refsWay ? refs : [],
          // Layout-Video: LTX-2.5 (Layout-To-Render) und seit 1.8.5 MiniMax H3 Referenz (<Video 1>); stand vorher nur im
          // LTX-Teil unten, MiniMax bekam es dann nicht
          guide_asset_id: effGuide || null,
          loras: activeLoras,
          sparse_attention: sparse && vfeat?.sparse_attention?.includes(sparse) ? sparse : null,
          int8_attention: vfeat?.int8_attention ? int8 : null,
          // MiniMax-Format (seit 1.9.14): nur ausdrücklich aus schicken, sonst wandelt der Server um
          minimax_format: mmFl2va && !mmFormat ? false : null,
          ...(vfeat?.refine ? { quality: effRefine ? 'refine' as const : 'standard' as const } : {}),
          ...(effDraft ? { draft: true } : {}),
          // Alles steht ausdrücklich da (die Empfehlung ist oben vorgewählt), der Server ergänzt nichts
          recommended: false,
          master,
          ...(vfeat?.audio_prompt ? { audio_prompt: audioPrompt } : {}),
          // Endbild und Schleife kennen auch MiniMax H3 und Wan 2.2 AIO (bis 1.9.15 standen sie nur im LTX-Teil: Der Weg
          // „Start und Ende“ rechnete dort ohne das Endbild)
          ...(vfeat?.end_image ? { end_image_asset_id: effEnd || null } : {}),
          ...(vfeat?.loop ? { loop: effLoop } : {}),
          ...(vfeat?.audio_input ? { audio_asset_id: effAudio || null } : {}),
          ...(isLtx25 ? {
            quality: effQuality,
            temporal_upscale: effTemporal,
            fast_decode: effFastDecode,
            auto_duration: effAuto,
            motion_speed: effMotion,
            img_compression: vfeat?.img_compression != null ? imgComp : null,
            extend_asset_id: effExtend || null,
          } : {}),
        },
      }
    }
    return { kind: 'img23d', params: meshParams(selected, sourceId) }
  }

  // Was der große Knopf tut, in Worten (Konzept „NVAI im Fluss“: „Ein Knopf nennt Aktion und Zeit“)
  const actionLabel = mode === 'image'
    ? (extending ? t('Bild erweitern', 'Extend image')
      : filling ? t('Fläche füllen', 'Fill area')
      : reworking && sourceId ? t('Bild überarbeiten', 'Rework image')
        : batch > 1 ? t(`${batch} Bilder erzeugen`, `Create ${batch} images`) : t('Bild erzeugen', 'Create image'))
    : mode === 'video' ? (way === 'extend' ? t('Video verlängern', 'Extend video')
      : effDraft ? t('Entwurf erzeugen', 'Create draft') : t('Video erzeugen', 'Create video'))
      : mode === 'audio' ? (selected?.family === 'stable_audio3' ? t('Musik erzeugen', 'Create music') : t('Ton erzeugen', 'Create sound'))
        : mode === 'speech' ? (talkPhoto ? t('Foto sprechen lassen', 'Make the photo speak') : t('Text sprechen', 'Speak the text'))
          : mode === '3d' ? t('Mesh erzeugen', 'Create mesh')
            : t('Foto restaurieren', 'Restore photo')

  // ---------------------------------------------- Fehlendes Modell an Ort und Stelle (Konzept „NVAI im Fluss“)
  // Ein noch nicht geladenes Modell lässt sich in der Modellwahl vormerken; geladen wird erst nach dem Klick auf „Laden“
  // (ModelNeed), danach ist es gewählt. Ohne geladenes Modell der Art steht das empfohlene da. Vorher stand „Kein
  // Bild-Modell installiert“ unter dem Knopf außer Sicht und führte nirgends hin.
  const [want, setWant] = useState<Partial<Record<Mode, string>>>({})
  // Warum hier nichts rechnet. Bis 1.9.15 hieß es immer „braucht eine Grafikkarte“, auch auf Rechnern mit einer.
  const nothingWhy = !(health?.cpu_mode?.cards ?? []).length && !health?.gpu
    ? t('Dafür braucht NVAI-open eine Grafikkarte: Auf diesem Rechner rechnet kein Modell dieser Art.',
      'NVAI-open needs a graphics card for this: no model of this kind computes on this computer.')
    : health?.cpu_mode && !health.vulkan_engine && (mode === 'image' || mode === 'video')
      ? t('Auf dieser Karte rechnen Bilder und Videos über die Vulkan-Engine, und die fehlt noch. „NVAI-open reparieren“ im Startmenü richtet sie ein.',
        'On this card images and videos compute through the Vulkan engine, which is still missing. “Repair NVAI-open” in the Start menu sets it up.')
      : t('Das geht auf dieser Karte noch nicht. Es braucht eine NVIDIA-Karte ab GTX 16 oder RTX 20 oder eine Radeon ab RX 6600.',
        'This does not work on this card yet. It needs an NVIDIA card, GTX 16, RTX 20 or newer, or a Radeon from the RX 6600.')
  const missing = useMemo(() => (mode === '3d' && (no3d || meshHint) ? []
    : blocking && mode === 'video'
      ? models.filter((m) => m.workflow === BLOCKING_WORKFLOW && !m.installed && m.usable !== false && !m.custom).slice(0, 1)
      : ownPanel(mode) ? [] : missingChoices(models, mode as GenMode)), [models, mode, no3d, blocking, meshHint])
  const wantModel = want[mode] ? models.find((m) => m.id === want[mode] && !available.some((a) => a.id === m.id)) : undefined
  const need = mode === 'restore' && !restoreEdits ? undefined : wantModel ?? (noModel ? missing[0] : undefined)
  // Kein hier empfohlenes Modell geladen, gewählt ist ein anderes (etwa Wan statt LTX-2.5): ModelNeed bietet das empfohlene
  // an, ohne das Erzeugen zu sperren; „Lieber … (geladen)“ blendet den Hinweis für diesen Reiter aus (gemerkt)
  const [recDismissed, setRecDismissed] = useState<Partial<Record<Mode, boolean>>>(() => {
    try {
      return (JSON.parse(localStorage.getItem('nvai-generate-rec-ok') || '{}') ?? {}) as Partial<Record<Mode, boolean>>
    } catch {
      return {}
    }
  })
  const recOffer = !need && !blocking && selected && !ownPanel(mode) && !recDismissed[mode]
    && (mode === 'restore' ? restoreEdits && !autoFor(selected, 'start_images') : !available.some((m) => m.recommended))
    ? pickMissing(models, (m) => fitsMode(m, mode as GenMode), MODE_PURPOSES[mode as GenMode][0]) : undefined
  const recMissing = recOffer?.recommended ? recOffer : undefined
  // Mit dem Knopf hier geladen: danach gleich dieses Modell wählen (auch nach einem Neuladen der Seite). Was unter
  // „Modelle“ lädt, ändert die Wahl nicht; dort gibt es „Aktivieren“
  const recDownloads: Downloads = { ...downloads, start: (id, clean) => { recLoading(mode, id); return downloads.start(id, clean) } }
  useEffect(() => {
    const id = recLoading(mode)
    if (id && available.some((m) => m.id === id)) {
      recLoading(mode, null)
      setModelId((cur) => ({ ...cur, [mode]: id }))
    }
  }, [available, mode])
  const dismissRec = () => {
    const next = { ...recDismissed, [mode]: true }
    setRecDismissed(next)
    try {
      localStorage.setItem('nvai-generate-rec-ok', JSON.stringify(next))
    } catch {
      /* privates Fenster: nur diese Sitzung */
    }
  }
  useEffect(() => {
    const id = want[mode]
    if (id && available.some((m) => m.id === id)) {
      setModelId((cur) => ({ ...cur, [mode]: id }))
      setWant((w) => ({ ...w, [mode]: undefined }))
    }
  }, [available, mode, want])
  const chooseModel = (id: string) => {
    if (!id) return
    if (available.some((m) => m.id === id)) {
      setModelId((cur) => ({ ...cur, [mode]: id }))
      setWant((w) => ({ ...w, [mode]: undefined }))
      if (mode === 'speech') {
        // Chatterbox übernimmt Stimmen aus Aufnahmen; eine Beschreibung wirkt dort nicht
        if (id === chatterboxModel?.id && voiceMode === 'design' && speaks(qwenSpeech, speechLang)) setVoiceMode('clone')
        else setSpeechOwn(id)
      }
    } else {
      setWant((w) => ({ ...w, [mode]: id }))
    }
  }
  /** Haken „Aufbau nach Vorlage“: Kann das gewählte Modell es nicht, kommt Qwen-Image-2512; ohne Haken wieder das alte */
  const toggleStructure = (on: boolean) => {
    setStructOn(on)
    if (on) {
      setUseSource(false)
      setOutpaintOn(false)
      setFillOn(false)
      if (structModel && !feat?.controlnet && structModel.installed) {
        structBefore.current = selected?.id ?? null
        chooseModel(structModel.id)
      }
    } else {
      if (structBefore.current && selected?.id === structModel?.id) chooseModel(structBefore.current)
      structBefore.current = null
    }
  }
  const NEED_WHY: Record<Mode, string> = {
    cast: '',
    greenscreen: '',
    singing: '',
    image: t('für Bilder', 'for images'),
    video: t('für Video mit Ton', 'for video with sound'),
    audio: t('für Musik und Geräusche', 'for music and sound effects'),
    speech: t('für die Sprecherstimme', 'for the narrator voice'),
    '3d': t('für 3D aus Bildern', 'for 3D from images'),
    restore: t('zum Restaurieren', 'for restoring'),
  }
  /** Chip mit Zustand: „LTX-2.5 · bereit“, „· lädt 42 %“, „· fehlt“ */
  const modelChip = (m: ModelInfo | undefined, isMissing: boolean, key = 'model') => {
    if (!m) return null
    const dl = downloads.active[m.id]
    const worker = mode === '3d' && !isMissing && m.workflow ? health?.mesh_workers?.[m.workflow] : undefined
    const [cls, text] = dl
      ? ['info', dl.status === 'queued' ? t(`${shortName(m)} · wartet auf den Download`, `${shortName(m)} · waiting to download`)
        : t(`${shortName(m)} · lädt ${Math.round(dl.progress * 100)} %`, `${shortName(m)} · downloading ${Math.round(dl.progress * 100)} %`)]
      : isMissing ? ['warn', t(`${shortName(m)} · fehlt`, `${shortName(m)} · missing`)]
        : worker && !worker.ready ? ['warn', t(`${shortName(m)} · nicht eingerichtet`, `${shortName(m)} · not set up`)]
          : ['ok', t(`${shortName(m)} · bereit`, `${shortName(m)} · ready`)]
    return <span key={key} className={`flow-chip ${cls}`} title={m.name}>{text}</span>
  }

  // ---------------------------------------------- Zeit am Knopf (Konzept „NVAI im Fluss“: „Ehrliche Zeit“)
  /** Der große Knopf und Strg+Enter */
  const blocked = busy || !!need || (mode !== 'restore' && noModel) || !canGenerate
  const mainPlan = plan(mode === 'image' ? allRefIds.slice(0, refRoom) : mode === 'video' && refsWay ? videoRefs : [])
  // Video: dieselbe Einstellung mit der anderen Qualität, für „Standard · DFR ≈ 13 min“
  const altPlan: Plan | null = effDraft ? null : mainPlan.kind === 'txt2video' && dfrWay && dfrReady
    ? { kind: 'txt2video', params: { ...mainPlan.params, quality: effQuality === 'dfr' ? 'standard' : 'dfr', temporal_upscale: false } }
    // MiniMax „Bestes Bild“ gegen einen Durchgang (seit 1.9.15)
    : mainPlan.kind === 'txt2video' && refineSizes.length > 0 && vfeat?.draft_final
      ? { kind: 'txt2video', params: { ...mainPlan.params, quality: effRefine ? 'standard' : 'refine',
        width: effRefine ? vfeat.draft_final.draft.w : vfeat.draft_final.final.w,
        height: effRefine ? vfeat.draft_final.draft.h : vfeat.draft_final.final.h } }
    : null
  const meshPlanNow = mode === '3d' && imageModel ? meshImagePlan() : null
  const personPlanNow = mode === 'image' || wayStart ? personPlan() : null
  const estItems = [estimateItem(mainPlan), estimateItem(altPlan), estimateItem(meshPlanNow), estimateItem(personPlanNow)]
  // Auch neu schätzen, wenn sich ändert, was auf der Karte liegt: Nach dem ersten Auftrag fällt das Laden weg (Jeveration
  // 2 statt 30 s), sonst blieb die Zeit vom Kaltstart stehen, bis sich eine Einstellung änderte
  const loadedKey = JSON.stringify(health?.vram_loaded ?? []) + (busy ? '|busy' : '')
  const ests = useEstimates(estItems, JSON.stringify(estItems) + loadedKey)
  // Eine Antwort für ein anderes Modell (die Anfrage zum neuen Reiter läuft noch) zeigt keine falsche Zeit
  const fitEst = (e: Estimate | undefined, p: Plan | null): Estimate | null => {
    if (!e || !p) return null
    const wanted = (p.params as { model_id?: string | null }).model_id
    return wanted && e.model_id && e.model_id !== wanted ? null : e
  }
  const mainEst = fitEst(ests?.[0], mainPlan)
  const altEst = fitEst(ests?.[1], altPlan)
  const meshEst = fitEst(ests?.[2], meshPlanNow)
  const personEst = fitEst(ests?.[3], personPlanNow)

  const generate = async () => {
    if (blocked || sending.current) return
    sending.current = true
    setError(null)
    try {
      // Referenzen auch dann, wenn sie nicht mehr unter den neuesten Bildern stehen; gelöschte fallen weg
      const refs = maxRefs > 0 && (mode === 'image' || (mode === 'video' && refsWay)) ? await liveRefs() : []
      const job = await sendPlan(plan(refs))
      startJob(job, {
        mode, title: actionLabel, model: mode === 'restore' && !restoreEdits ? upscaler : selected, est: mainEst,
      })
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      sending.current = false
    }
  }

  // ---------------------------------------------- Willkommen und Auftragsleiste
  // Willkommen-Bildschirm: mit diesem Reiter anfangen
  useEffect(() => {
    if (preset?.mode === 'blocking') enterBlocking()
    else if (preset) setMode(preset.mode)
    // aus dem Studio (Charakterkarten der Szene, seit 1.9.1): dieses Projekt wählen, Liste neu laden (neues Projekt)
    if (preset?.projectId) {
      chooseProject(preset.projectId)
      refreshProjects()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- nur bei einem neuen Klick
  }, [preset?.n])
  // Auftragsleiste „Zeigen“ (Bildschirm F): diesen Auftrag samt Ergebnis zeigen, den Reiter passend umschalten; läuft er
  // noch, stehen rechts seine Phasen
  useEffect(() => {
    if (!focus) return
    let alive = true
    const id = focus.jobId
    api.job(id).then(async (j) => {
      // „Gesicht nachrechnen“ gibt es für Bild und Video: Solange das Ergebnis fehlt, sagt es die Vorlage
      const src = j.kind === 'face_fix' && j.params?.asset_id ? await api.asset(String(j.params.asset_id)).catch(() => undefined) : undefined
      if (!alive) return
      if (j.kind === 'singing') {  // eigener Reiter mit Hörvergleich
        setSingJob({ id: j.id, n: focus.n })
        setMode('singing')
        return
      }
      trackJob(j)
      const m = modeOfJob(j, src) as Mode | undefined
      if (m) setMode(m)
      viewRef.current = j.id
      setViewId(j.id)
      setViewJob(j)
      setNextNeed(null)
      setStudioNote(null)
      if (j.id !== jobRef.current) {
        const known = models.find((x) => x.id === j.params?.model_id)
        const label = MODES.find((x) => x.id === m)?.label ?? t('Auftrag', 'Job')
        setRun({
          id: j.id, title: known ? `${label} · ${shortName(known)}` : label,
          modelName: known ? shortName(known) : undefined, modelGb: known?.vram_gb || undefined, expected: null,
          next: NEXT_TEXT[m ?? 'image'],
        })
      }
      if (j.status === 'done') {
        api.jobAssets(j.id).then((assets) => {
          if (!alive) return
          const byResult = modeOfJob(j, assets[0]) as Mode | undefined
          if (byResult && byResult !== m) setMode(byResult)
          showResults(j.id, assets)
        }).catch(() => {})
      } else {
        loadedFor.current = null
        setResults([])
        setPickedId(null)
        setError(j.status === 'error' ? j.error ?? t('Fehler', 'Error') : null)
        setReveal((n) => n + 1)
      }
    }).catch((e) => { if (alive) setError(e instanceof Error ? e.message : String(e)) })
    return () => {
      alive = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- nur bei einem neuen Klick
  }, [focus?.n])

  // ---------------------------------------------- Nächste Schritte unter dem Ergebnis (Konzept, Bildschirm C)
  const picked = results.find((a) => a.id === pickedId) ?? results[0]
  // Größe des gewählten Ergebnisses (für „ins Videoformat“ und das passende Format); ohne Angabe aus dem Bild selbst
  const [pickedDims, setPickedDims] = useState<{ id: string; w: number; h: number } | null>(null)
  useEffect(() => {
    if (!picked || (picked.kind !== 'image' && picked.kind !== 'video')) return
    const w = Number(picked.meta?.width)
    const h = Number(picked.meta?.height)
    if (w > 0 && h > 0) {
      setPickedDims({ id: picked.id, w, h })
      return
    }
    if (picked.kind !== 'image') return
    let alive = true
    const img = new Image()
    img.onload = () => { if (alive) setPickedDims({ id: picked.id, w: img.naturalWidth, h: img.naturalHeight }) }
    img.src = picked.url
    return () => {
      alive = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- je Ergebnis einmal
  }, [picked?.id])
  const dims = picked && pickedDims?.id === picked.id ? pickedDims : null
  // Originalfoto über die Herkunft des Ergebnisses (Person aus einem Foto, Startbild, Standbild) für „☺ Gesicht
  // nachrechnen“: je Ergebnis einmal gefragt
  const [lineagePhoto, setLineagePhoto] = useState<{ id: string; photo: string | null } | null>(null)
  useEffect(() => {
    if (!picked || (picked.kind !== 'image' && picked.kind !== 'video')) return
    let alive = true
    api.facePhoto(picked.id).then((r) => { if (alive) setLineagePhoto({ id: picked.id, photo: r.photo }) }).catch(() => {})
    return () => {
      alive = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- je Ergebnis einmal
  }, [picked?.id])
  // Ein fertig geladenes Modell für einen Schritt: Der Hinweis darunter erledigt sich
  useEffect(() => {
    if (nextNeed && models.some((m) => m.id === nextNeed.model.id && m.runnable)) setNextNeed(null)
  }, [models, nextNeed])

  /** Format, Länge und Qualität, mit denen der Reiter Video für dieses Modell rechnen würde: die Vorwahl des Modells,
   *  solange sie noch nicht gesetzt ist, sonst die eigene Einstellung */
  const videoSetupFor = (m: ModelInfo) => {
    const f = m.features ?? {}
    const sizes: ModelSize[] = f.sizes?.length ? f.sizes : VIDEO_SIZES
    const own: Kept | undefined = presetFor.current.video === m.id ? { vidSize, ltxSeconds, fps, frames } : keptFor.current[`video:${m.id}`]
    const rec = f.recommended ?? {}
    const rs = rec.size
    const recSize = rs ? sizes.find((s) => s.w === rs[0] && s.h === rs[1]) : undefined
    const size: ModelSize = (own?.vidSize && sizes.some((s) => s.label === own.vidSize?.label) ? own.vidSize : recSize) ?? sizes[0]
    const ltx = m.family === 'ltx25'
    const secs = own?.ltxSeconds ?? rec.seconds ?? ltxSeconds
    const wantDfr = qualityTouched.current ? quality === 'dfr' : (rec.quality ?? 'dfr') === 'dfr'
    return {
      size, sizes, ltx,
      quality: (ltx && f.dfr && wantDfr ? 'dfr' : 'standard') as 'standard' | 'dfr',
      fps: ltx ? ltxFps : own?.fps ?? f.fps ?? 16,
      frames: ltx ? ltxFramesFor(secs, ltxFps, f.max_seconds ?? 20) : own?.frames ?? f.default_frames ?? 49,
    }
  }
  const addSource = (a: Asset) => setSourceImages((list) => (list.some((x) => x.id === a.id) ? list : [a, ...list]))
  const curVideoModel = models.find((m) => m.id === modelId.video && m.runnable && m.usable !== false)
  const takesStart = (m: ModelInfo) => m.kind === 'video' && !!startImageUse(m)
  // ▶ Video daraus: das gewählte Videomodell, wenn es ein Startbild nimmt, sonst das beste hier (LTX-2.5)
  const startModel = curVideoModel && startImageUse(curVideoModel) ? curVideoModel : pickRunnable(models, takesStart, 'video')
  const startNeed = startModel ? undefined : pickMissing(models, takesStart, 'video')
  const startTarget = startModel ?? startNeed
  const videoFromPlan: Plan | null = picked?.kind === 'image' && startTarget ? (() => {
    const s = videoSetupFor(startTarget)
    const size: ModelSize = dims && aspectDiffers(s.size, dims.w / dims.h)
      ? closestSize(sameQuality(s.sizes, s.size), dims.w / dims.h, s.size) ?? s.size : s.size
    // MiniMax „Bestes Bild“ hängt am Format; ohne Angabe schätzte der Server einen einzigen Durchgang
    const best = s.sizes.some((x) => x.quality === 'refine' && x.w === size.w && x.h === size.h)
    return {
      kind: 'txt2video' as const,
      params: {
        prompt: '', model_id: startTarget.id, width: size.w, height: size.h, frames: s.frames, fps: s.fps,
        image_asset_id: picked.id, recommended: false,
        ...(s.ltx ? { quality: s.quality } : startTarget.features?.refine ? { quality: best ? 'refine' as const : 'standard' as const } : {}),
      },
    }
  })() : null
  // ◈ 3D-Modell: das gewählte 3D-Modell, sonst das beste, das passt; ohne CUDA gibt es kein 3D
  const meshOnly = (m: ModelInfo) => m.kind === '3d'
  const meshNext = models.find((m) => m.id === modelId['3d'] && m.runnable && m.usable !== false)
    ?? pickRunnable(models, meshOnly, '3d')
  const meshNeed = meshNext ? undefined : pickMissing(models, meshOnly, '3d')
  const meshNextPlan: Plan | null = picked?.kind === 'image' && !no3d && (meshNext ?? meshNeed)
    ? { kind: 'img23d', params: meshParams(meshNext ?? meshNeed, picked.id) } : null
  // ⤢ Erweitern ins Videoformat: per Referenz (FLUX 3), nahtloser als über eine Maske
  const outByRef = (m: ModelInfo) => m.kind === 'image' && m.features?.outpaint === 'reference' && (m.features?.references ?? 0) > 0
  const outModel = pickRunnable(models, outByRef, 'start_images')
  const outNeed = outModel ? undefined : pickMissing(models, outByRef, 'start_images')
  const outMask = outModel ? undefined : pickRunnable(models, (m) => m.kind === 'image' && m.features?.img2img !== false
    && m.features?.mask !== false, 'image')
  const outSize = startTarget ? videoSetupFor(startTarget).size : vidSize
  const outPad = picked?.kind === 'image' && dims ? padToAspect(dims.w, dims.h, outSize.w / outSize.h) : null
  const outPlanFor = (m: ModelInfo | undefined): Plan | null => (outPad && dims && picked ? {
    kind: 'txt2img',
    params: {
      prompt: EXTEND_PROMPT, negative_prompt: '', model_id: m?.id ?? null, steps: null, seed: null, batch_size: 1,
      width: Math.round((dims.w + outPad[0] + outPad[2]) / 16) * 16,
      height: Math.round((dims.h + outPad[1] + outPad[3]) / 16) * 16,
      image_asset_id: picked.id, denoise: 1.0, outpaint: [...outPad], reference_asset_ids: [],
      upsample_prompt: m?.features?.upsampler ? true : null, project_id: projectId || null,
    },
  } : null)
  const outPlan = outPlanFor(outModel ?? outNeed)
  // ⟳ Varianten: derselbe Auftrag noch einmal, neuer Seed (Bilder und Fotos zu viert)
  const variantPlan: Plan | null = viewJob?.status === 'done' && results.length > 0 ? rerunPlan(viewJob, 4) : null
  // ✎ Überarbeiten: Bearbeiten mit diesem Bild als Referenz (FLUX 3), im Format des Bildes
  const editByRef = (m: ModelInfo) => m.kind === 'image' && (m.features?.references ?? 0) > 0 && m.features?.reference_kind !== 'style'
  const editModel = pickRunnable(models, editByRef, 'start_images')
  const editNeed = editModel ? undefined : pickMissing(models, editByRef, 'start_images')
  const editImg2img = editModel ? undefined : pickRunnable(models, (m) => m.kind === 'image' && m.features?.img2img !== false, 'image')
  const editSizeFor = (m: ModelInfo) => {
    const list = [...IMAGE_SIZES, ...(m.features?.sizes ?? [])]
    const rs = m.features?.recommended?.size
    const near = rs ? { w: rs[0], h: rs[1] } : imgSize
    return (dims ? closestSize(list, dims.w / dims.h, near) : undefined)
      ?? list.find((s) => s.w === near.w && s.h === near.h) ?? list[0]
  }
  const editTarget = editModel ?? editNeed
  const editPlan: Plan | null = picked?.kind === 'image' && editTarget ? {
    kind: 'txt2img',
    params: {
      prompt: '', model_id: editTarget.id, width: editSizeFor(editTarget).w, height: editSizeFor(editTarget).h,
      batch_size: 1, image_asset_id: picked.id,
    },
  } : null
  // Video: ⇥ Verlängern (LTX-2.5) und ⤡ Hochskalieren (RelayVSR, Eingang bis 1920 × 1088)
  const ltxOnly = (m: ModelInfo) => m.kind === 'video' && m.family === 'ltx25'
  const ltxNext = (curVideoModel?.family === 'ltx25' ? curVideoModel : undefined) ?? pickRunnable(models, ltxOnly, 'video')
  const ltxNeed = ltxNext ? undefined : pickMissing(models, ltxOnly, 'video')
  // Ein sprechendes Foto (TalkingHead, seit 1.8.0) verlängert, druckt oder rechnet sein Gesicht nicht nach: die Lippen
  // gingen verloren (Gesicht nachrechnen ist nur für Clips ohne Sprechen) bzw. es ergäbe keinen Sinn
  const talkingResult = !!picked?.meta?.talking_photo
  const extendPlan: Plan | null = picked?.kind === 'video' && !talkingResult && (ltxNext ?? ltxNeed) ? (() => {
    const m = (ltxNext ?? ltxNeed)!
    const s = videoSetupFor(m)
    const w = Number(picked.meta?.width) || s.size.w
    const h = Number(picked.meta?.height) || s.size.h
    // Ein 48-fps-Video lässt sich nur mit DFR und 48 fps fortsetzen (jobs._prepare_extension)
    const fast = Number(picked.meta?.fps) > 30
    return {
      kind: 'txt2video' as const,
      params: {
        prompt: '', model_id: m.id, width: Math.max(256, Math.floor(w / 64) * 64), height: Math.max(256, Math.floor(h / 64) * 64),
        frames: s.frames, fps: 24, extend_asset_id: picked.id, quality: fast ? 'dfr' as const : s.quality,
        temporal_upscale: fast, recommended: false,
      },
    }
  })() : null
  const vupOnly = (m: ModelInfo) => m.kind === 'video_upscale'
  const vupModel = pickRunnable(models, vupOnly)
  const vupNeed = vupModel ? undefined
    : models.find((m) => vupOnly(m) && !m.installed && m.recommended && m.usable !== false)
      ?? models.find((m) => vupOnly(m) && !m.installed && m.usable !== false)
  const vw = Number(picked?.meta?.width) || 0
  const vh = Number(picked?.meta?.height) || 0
  const upscalable = picked?.kind === 'video' && vw > 0 && Math.max(vw, vh) <= 1920 && Math.min(vw, vh) <= 1088
  const upscalePlan: Plan | null = upscalable && picked && (vupModel ?? vupNeed)
    ? { kind: 'video_upscale', params: { asset_id: picked.id, model_id: (vupModel ?? vupNeed)!.id, project_id: projectId || null } }
    : null
  // ⇧ Final: derselbe Auftrag im Finalformat, gleicher Seed (erst Entwurf, dann Final; Nutzer 27.11.2026)
  const finalModel = picked?.kind === 'video' ? models.find((m) => m.id === picked.model_id) : undefined
  const final = viewJob?.status === 'done' && picked?.kind === 'video'
    ? finalPlan(viewJob, picked, finalModel, health?.gpu?.vram_total_mb ?? 0) : null
  // ⇧ Final aus einem Entwurf (seit 1.10.0): der Server rechnet ab seiner ersten Stufe weiter, es wird genau dieser Clip
  const staged = stagedDraft(picked)
  const stagedPlan: Plan | null = picked && staged
    ? { kind: 'video_finalize', params: { asset_id: picked.id, project_id: projectId || null } } : null
  // ◆ Finalisieren (MiniMax „Bestes Bild“, seit 1.9.15): nur der zweite Durchgang neu, mit den vollen Stufen
  const finalizePlan: Plan | null = picked?.kind === 'video' && !!picked.meta?.latent && !staged
    && (picked.meta?.refine as { way?: string } | undefined)?.way !== 'full'
    ? { kind: 'video_finalize', params: { asset_id: picked.id, project_id: projectId || null } } : null
  // ☺ Gesicht nachrechnen (Nutzer 28.11.2026): Bild oder Video mit Person, das Gesicht neu aus dem Originalfoto
  // (Referenz des Auftrags, sonst das Foto unter „Person aus einem Foto“)
  // Vorrang hat die Herkunft des Ergebnisses (der Server folgt Startbild und Standbild bis zum Foto), dann die
  // Referenzen des Auftrags (außer Stilvorlagen; das Gesicht steht zuletzt), dann das Foto unter „Person aus einem Foto“
  const jobModel = models.find((m) => m.id === viewJob?.params?.model_id)
  const jobRefs = jobModel?.features?.reference_kind === 'style'
    ? [] : (viewJob?.params?.reference_asset_ids ?? []) as string[]
  const fromLineage = picked && lineagePhoto?.id === picked.id ? lineagePhoto.photo : null
  // Entstand das Bild mit Figuren aus dem Projekt, ist die Vorlage deren Nahaufnahme (sonst Hauptbild), nicht die
  // letzte Referenz (das wäre etwa die Fahrzeugseite)
  const facePeople = (castRefs?.faces ?? []).filter((f) => castRefs!.items.some((it) => it.character_id === f.character_id
    && jobRefs.includes(it.asset_id)))
  const castFace = facePeople[0]?.asset_id
  const faceRef = fromLineage || castFace || jobRefs[jobRefs.length - 1] || personPhotoId || ''
  const faceRefName = sourceImages.find((a) => a.id === faceRef)?.filename.split('/').pop()
  const facePlan: Plan | null = picked && (picked.kind === 'image' || picked.kind === 'video') && !talkingResult && faceRef && faceRef !== picked.id
    ? { kind: 'face_fix', params: { asset_id: picked.id, reference_asset_id: faceRef, project_id: projectId || null } }
    : null
  // ☺ Mit Ton nachrechnen (seit 1.8.7, Nutzer 6.12.2026): LTX-2.5 rechnet einen Ausschnitt des Gesichts nach, der Ton
  // des Clips führt die Lippen; ohne Foto, auch für Clips mit Sprechen. Nur mit geladenem LTX-2.5.
  const faceSoundPlan: Plan | null = picked?.kind === 'video' && ltxNext
    ? { kind: 'face_fix', params: { asset_id: picked.id, method: 'video', region: 'auto', project_id: projectId || null } }
    : null
  // ⇧ Fertigstellen (Jeveration, seit 1.2.0): ein Entwurf als Startbild für Qwen-Image-2512, mit Wuli Turbo, wenn geladen
  const pickedModel = picked ? models.find((m) => m.id === picked.model_id) : undefined
  const isDraft = picked?.kind === 'image' && !!pickedModel?.features?.draft
  const FINISH_IDS = ['qwen-image-2512-nvfp4', 'qwen-image-2512-int8', 'qwen-image-2512-fp8']
  const finishable = (m: ModelInfo) => FINISH_IDS.includes(m.id) && m.usable !== false
  const finishModel = isDraft
    ? models.find((m) => finishable(m) && m.installed && m.recommended) ?? models.find((m) => finishable(m) && m.installed)
    : undefined
  const finishNeed = isDraft && !finishModel
    ? models.find((m) => finishable(m) && m.recommended) ?? models.find(finishable) : undefined
  const finishLora = finishModel
    ? models.find((m) => m.kind === 'lora' && m.installed && !!m.features?.speed
      && (finishModel.lora_bases ?? []).includes(m.family))
    : undefined
  const finishP: Plan | null = isDraft && finishModel && picked && viewJob
    ? finishPlan(viewJob, picked, finishModel, finishLora, projectId || null) : null
  const nextPlans = [videoFromPlan, meshNextPlan, outPlan, variantPlan, editPlan, extendPlan, upscalePlan,
    stagedPlan ?? final?.plan ?? null, facePlan, finishP, faceSoundPlan, finalizePlan]
  const nextItems = results.length ? nextPlans.map(estimateItem) : null
  const nextEsts = useEstimates(nextItems, JSON.stringify(nextItems) + loadedKey)
  const nextEta = (i: number) => fmtEta(totalSeconds(fitEst(nextEsts?.[i], nextPlans[i])))
  const nextTitle = (i: number) => sourceText(fitEst(nextEsts?.[i], nextPlans[i]))

  // Ins Studio: das gewählte Zielprojekt, sonst das zuletzt bearbeitete, sonst ein neues
  const studioTarget = projects.find((p) => p.id === projectId) ?? [...projects].sort((a, b) => b.updated_at - a.updated_at)[0]
  const toStudio = async (a: Asset) => {
    if (studioBusy) return
    setStudioBusy(true)
    setError(null)
    setStudioNote(null)
    try {
      let pid = studioTarget?.id
      let name = studioTarget?.name ?? ''
      if (!pid) {
        const p = await api.studioCreate(sceneTitle(a) || t('Neues Projekt', 'New project'))
        pid = p.id
        name = p.name
        refreshProjects()
      }
      const title = sceneTitle(a)
      const secs = Number(a.meta?.duration_s ?? a.meta?.seconds) || undefined
      const family = models.find((m) => m.id === a.model_id)?.family
      const taken = { takes: [a.id], take: a.id, ...(secs ? { duration_s: secs } : {}) }
      // Ein Bild wird das Startbild einer Videoszene (die Bewegung beschreibt man dort); Video, Ton und Stimme kommen als
      // Take und gleich in den Schnitt
      const add: Record<string, unknown> = a.kind === 'image'
        ? { lane: 'video', kind: 'video', title, prompt: '', params: { image_asset_id: a.id } }
        : a.kind === 'video'
          ? { lane: 'video', kind: 'video', title, prompt: a.prompt, model_id: a.model_id || null, ...taken }
          : a.meta?.speech
            ? { lane: 'voice', title, prompt: String(a.meta?.text ?? a.prompt), model_id: a.model_id || null, ...taken,
              params: { voice: String(a.meta?.voice ?? ''), language: String(a.meta?.language ?? 'auto') } }
            : { lane: family === 'stable_audio3' ? 'music' : 'sfx', kind: 'audio', title, prompt: a.prompt,
              model_id: a.model_id || null, ...taken }
      const r = await api.studioCommand(pid, 'scene.add', add)
      const sceneId: string | null = r.result?.id ?? null
      if (sceneId && a.kind !== 'image') await api.studioCommand(pid, 'edit.conform', { scenes: [sceneId] }).catch(() => null)
      setStudioNote(a.kind === 'image'
        ? t(`Als Szene mit diesem Startbild im Studio-Projekt „${name}“; dort die Bewegung beschreiben.`,
          `Added as a scene with this start image to the Studio project “${name}”; describe the motion there.`)
        : t(`Als Szene im Studio-Projekt „${name}“ und im Schnitt.`, `Added as a scene to the Studio project “${name}” and to the edit.`))
      onOpenStudio?.(pid, sceneId)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setStudioBusy(false)
    }
  }

  /** Schritt mit fehlendem Modell: ModelNeed darunter zeigen, statt etwas zu starten (geladen wird erst nach „Laden“) */
  const needOr = (step: string, model: ModelInfo | undefined, missingModel: ModelInfo | undefined, run: () => void,
    alternative?: ModelInfo, alt?: () => void) => () => {
    if (!model && missingModel) {
      setNextNeed({ step, model: missingModel, alternative, alt })
      return
    }
    setNextNeed(null)
    run()
  }
  /** Ein Schritt, der gleich rechnet: abschicken und rechts mit Phasen zeigen */
  const runNext = async (p: Plan | null, m: Mode, title: string, model: ModelInfo | undefined, i: number) => {
    if (!p || busy || sending.current) return
    sending.current = true
    setError(null)
    try {
      const job = await sendPlan(p)
      startJob(job, { mode: m, title, model, est: fitEst(nextEsts?.[i], p) })
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      sending.current = false
    }
  }

  /** Ein Gesicht im Bild: gleich nachrechnen. Mehrere: Sonst bekäme das deutlichste die Vorlage, womöglich die falsche Person */
  const runFace = (extra: Record<string, unknown> = {}) => {
    if (!facePlan || !picked) return
    setFaceFor(null)
    void runNext({ ...facePlan, params: { ...facePlan.params, ...extra } }, picked.kind === 'video' ? 'video' : 'image',
      t('Gesicht nachrechnen', 'Recompute face'), undefined, 8)
  }
  const startFace = async () => {
    if (!picked || !facePlan || countingFaces) return
    if (faceFor?.id === picked.id) { setFaceFor(null); return }
    let n = facePeople.length
    if (n < 2 && picked.kind === 'image') {
      setCountingFaces(true)
      n = await api.assetFaces(picked.id).then((r) => r.faces.length).catch(() => 1)
      setCountingFaces(false)
    }
    // Bei mehreren Karten ist keine Person vorgewählt: Vorlage und Gesicht im Bild müssen zusammenpassen
    if (n > 1) setFaceFor({ id: picked.id, who: facePeople.length > 1 ? '' : faceRef, left: null })
    else runFace()
  }

  const nextSteps: NextStep[] = []
  // Unter 3D (Quellbild aus Text) ist das Mesh der naheliegende Schritt, sonst das Video
  const meshFirst = mode === '3d'
  if (picked && !viewActive) {
    // Bei einem Entwurf zuerst: fertigstellen, dann erst Video, 3D, Erweitern (die arbeiten mit 512 × 512)
    if (isDraft && (finishModel || finishNeed)) {
      const fm = (finishModel ?? finishNeed)!
      nextSteps.push({
        key: 'finish', icon: '⇧', label: t('Fertigstellen', 'Finish'), primary: true,
        small: [shortName(fm) + (finishLora ? ` + ${shortName(finishLora)}` : '') + (finishModel ? '' : t(' fehlt', ' missing')),
          '1024 × 1024', t('Änderungsgrad 0,55', 'denoise 0.55'), nextEta(9)].filter(Boolean).join(', '),
        title: t('Der gewählte Entwurf als Startbild für Qwen-Image-2512 (Bild zu Bild), gleicher Prompt. Bei Änderungsgrad 0,55 '
          + 'bleiben Anordnung und Licht, der Blickwinkel meist; Schrift und Details kommen neu (gemessen: „SUPPLIES“ in 5 von '
          + '6 Bildern richtig). Mit der Wuli-Turbo-LoRA 4 Schritte, rund 22 s, direkt danach 8 s.',
        'The picked draft as the start image for Qwen-Image-2512 (image to image), same prompt. At denoise 0.55 layout and '
          + 'light stay, the angle mostly too; lettering and details are drawn new (measured: “SUPPLIES” right in 5 of 6 '
          + 'images). With the Wuli Turbo LoRA 4 steps, about 22 s, right after that 8 s.'),
        disabled: busy,
        onClick: needOr('finish', finishModel, finishNeed,
          () => runNext(finishP, 'image', t('Fertigstellen', 'Finish'), finishModel, 9)),
      })
    }
    if (picked.kind === 'image' && startTarget) {
      nextSteps.push({
        key: 'video', icon: '▶', label: t('Video daraus', 'Video from it'), primary: !meshFirst && !isDraft,
        small: [t('Startbild', 'start image'), shortName(startTarget) + (startModel ? '' : t(' fehlt', ' missing')), nextEta(0)]
          .filter(Boolean).join(', '),
        title: nextTitle(0),
        onClick: needOr('video', startModel, startNeed, () => {
          const m = startModel!
          addSource(picked)
          setMode('video')
          setModelId((c) => ({ ...c, video: m.id }))
          setWay('start')
          setSlotOpen(null)
          pickSource(picked.id)
          setFocusPrompt((n) => n + 1)
        }),
      })
    }
    // Für restaurierte Fotos gibt es kein 3D (ein Mesh braucht ein freigestelltes Objekt)
    if (meshNextPlan && viewJob?.kind !== 'restore') {
      const m = meshNext ?? meshNeed!
      nextSteps.push({
        key: '3d', icon: '◈', label: t('3D-Modell', '3D model'), primary: meshFirst,
        small: [shortName(m) + (meshNext ? '' : t(' fehlt', ' missing')), nextEta(1)].filter(Boolean).join(', '),
        title: nextTitle(1), disabled: busy,
        onClick: needOr('3d', meshNext, meshNeed, () => {
          addSource(picked)
          setMode('3d')
          setModelId((c) => ({ ...c, '3d': m.id }))
          pickSource(picked.id)
          runNext(meshNextPlan, '3d', t('Mesh erzeugen', 'Create mesh'), m, 1)
        }),
      })
    }
    if (outPlan && outPad && dims) {
      const m = outModel ?? outNeed
      const run = (use: ModelInfo) => {
        const p = outPlanFor(use)
        addSource(picked)
        setMode('image')
        setModelId((c) => ({ ...c, image: use.id }))
        setUseSource(true)
        setOutpaintOn(true)
        setFillOn(false)
        setStructOn(false)
        pickSource(picked.id)
        setPad({ left: outPad[0], top: outPad[1], right: outPad[2], bottom: outPad[3] })
        runNext(p, 'image', t('Bild erweitern', 'Extend image'), use, 2)
      }
      if (m) {
        nextSteps.push({
          key: 'outpaint', icon: '⤢', label: t('Erweitern', 'Extend image'),
          small: [shortName(m) + (outModel ? '' : t(' fehlt', ' missing')),
            t(`ins Videoformat ${outSize.w} × ${outSize.h}`, `to the video format ${outSize.w} × ${outSize.h}`), nextEta(2)]
            .filter(Boolean).join(', '),
          title: nextTitle(2), disabled: busy,
          onClick: needOr('outpaint', outModel, outNeed, () => run(outModel!), outMask, outMask ? () => run(outMask) : undefined),
        })
      }
    }
    if (variantPlan && viewJob) {
      const four = variantPlan.kind === 'txt2img' || variantPlan.kind === 'restore'
      const vm = (modeOfJob(viewJob, picked) ?? mode) as Mode
      nextSteps.push({
        key: 'variants', icon: '⟳', label: four ? t('4 Varianten', '4 variants') : t('Noch eine Variante', 'One more variant'),
        small: [variantPlan.kind === 'tts' ? t('gleicher Text, neuer Seed', 'same text, new seed')
          : variantPlan.kind === 'restore' ? t('gleiches Foto, neuer Seed', 'same photo, new seed')
            : t('gleicher Prompt', 'same prompt'), nextEta(3)].filter(Boolean).join(', '),
        title: nextTitle(3), disabled: busy,
        onClick: () => {
          setNextNeed(null)
          if (vm !== mode) setMode(vm)
          const known = models.find((x) => x.id === (variantPlan.params as { model_id?: string | null }).model_id)
          runNext(variantPlan, vm, four ? t('4 Varianten', '4 variants') : t('Noch eine Variante', 'One more variant'), known, 3)
        },
      })
    }
    if (picked.kind === 'image' && editTarget) {
      const run = (use: ModelInfo) => {
        addSource(picked)
        setMode('image')
        setModelId((c) => ({ ...c, image: use.id }))
        // „Vorhandenes Bild überarbeiten“ mit diesem Bild (seit 1.9.16; vorher als erste Referenz, mit gewählten Figuren
        // davor): allein, ohne die Referenzen des letzten Bilds. Das Format folgt ihm von selbst.
        settleModel('image', use)
        setUseSource(true)
        setOutpaintOn(false)
        setFillOn(false)
        setStructOn(false)
        pickSource(picked.id)
        setRefIds([])
        setCastPicks((all) => ({ ...all, [projectId]: NO_PICKS }))
        setFocusPrompt((n) => n + 1)
      }
      // Ohne Bearbeitungsmodell: „Vorhandenes Bild überarbeiten“ mit dem geladenen Bildmodell
      const viaImg2img = editImg2img ? () => {
        const use = editImg2img
        addSource(picked)
        setMode('image')
        setModelId((c) => ({ ...c, image: use.id }))
        setOutpaintOn(false)
        setFillOn(false)
        setStructOn(false)
        setUseSource(true)
        pickSource(picked.id)
        setFocusPrompt((n) => n + 1)
      } : undefined
      nextSteps.push({
        key: 'edit', icon: '✎', label: t('Überarbeiten', 'Rework'),
        small: [t('sagen, was sich ändert', 'say what changes'), shortName(editTarget) + (editModel ? '' : t(' fehlt', ' missing'))].join(', '),
        title: nextTitle(4),
        onClick: needOr('edit', editModel, editNeed, () => run(editModel!), editImg2img, viaImg2img),
      })
    }
    if (extendPlan) {
      const m = ltxNext ?? ltxNeed!
      nextSteps.push({
        key: 'extend', icon: '⇥', label: t('Verlängern', 'Extend'), primary: true,
        small: [shortName(m) + (ltxNext ? '' : t(' fehlt', ' missing')), t('die letzte Sekunde trägt über', 'the last second carries over'),
          nextEta(5)].filter(Boolean).join(', '),
        title: nextTitle(5),
        onClick: needOr('extend', ltxNext, ltxNeed, () => {
          setVideoAssets((list) => (list.some((x) => x.id === picked.id) ? list : [picked, ...list]))
          setMode('video')
          setModelId((c) => ({ ...c, video: m.id }))
          setWay('extend')
          setSlotOpen(null)
          setExtendId(picked.id)
          // 48 fps fortsetzen geht nur mit DFR und 48 fps: gleich so einstellen
          if (Number(picked.meta?.fps) > 30) {
            chooseQuality('dfr')
            setTemporal(true)
          }
          setFocusPrompt((n) => n + 1)
        }),
      })
    }
    if (staged && stagedPlan) {
      nextSteps.unshift({   // unter einem Entwurf der nächste Schritt schlechthin
        key: 'final', icon: '⇧', label: t('Final', 'Final'), primary: true,
        small: [`${staged.width} × ${staged.height}`, t('genau dieser Clip', 'exactly this clip'), nextEta(7)].filter(Boolean).join(', '),
        title: t('Rechnet aus der ersten Stufe dieses Entwurfs weiter: gleiche Bewegung, gleiche Kamera, gleicher Ton, dazu das '
          + 'scharfe Bild. Gesichter und Feines werden erst hier scharf. Der Entwurf bleibt.',
        'Continues from the first stage of this draft: same motion, same camera, same sound, now with the sharp picture. '
          + 'Faces and fine detail only become sharp here. The draft stays.'),
        disabled: busy,
        onClick: () => runNext(stagedPlan, 'video', t('Final', 'Final'), finalModel, 7),
      })
    }
    if (final) {
      const fp = final.plan.params as { width?: number; height?: number }
      nextSteps.push({
        key: 'final', icon: '⇧', label: t('Final rechnen', 'Render final'), primary: true,
        small: [`${fp.width} × ${fp.height}`, t('gleicher Seed', 'same seed'),
          final.capped ? t(`${decimal((final.capped / 24).toFixed(1))} s (mehr ist auf dieser Karte nicht gemessen)`,
            `${decimal((final.capped / 24).toFixed(1))} s (more is not measured on this card)`) : '',
          nextEta(7)].filter(Boolean).join(', '),
        title: t('Erst schnell als Entwurf prüfen, dann den besten Take final rechnen. Kleine Gesichter brauchen das '
          + 'Finalformat: in 768p fehlten die Pupillen schon im ersten Bild. Das Ergebnis ist ähnlich, nicht bildgleich.',
        'Check quickly as a draft first, then render the best take as final. Small faces need the final size: at 768p '
          + 'the pupils were missing from the first frame. The result is similar, not identical.'),
        disabled: busy,
        onClick: () => runNext(final.plan, 'video', t('Final rechnen', 'Render final'), finalModel, 7),
      })
    }
    if (finalizePlan) {
      nextSteps.push({
        key: 'finalize', icon: '◆', label: t('Finalisieren', 'Finalize'), primary: true,
        small: [t('feinere Zeichnung, gleiche Bewegung', 'finer detail, same motion'), nextEta(11)].filter(Boolean).join(', '),
        title: t('Für den besten Clip: Der zweite Durchgang läuft noch einmal mit den vollen Stufen von NVIDIAs Refiner. Haut, '
          + 'Haare, Stoffe und Hintergrund werden feiner, Lippen, Augen und Ton kommen aus diesem Clip. Er bleibt.',
        'For the best clip: the second pass runs again with the full steps of NVIDIA’s refiner. Skin, hair, fabric and '
          + 'background get finer; lips, eyes and sound come from this clip. It stays.'),
        disabled: busy,
        onClick: () => runNext(finalizePlan, 'video', t('Finalisieren', 'Finalize'), models.find((m) => m.id === picked.model_id), 11),
      })
    }
    // 🏷️ Produktdruck wiederherstellen (Nutzer 2.12.2026): unter jedem Video; die Vorlage wählt man im Feld darunter
    // (vorgewählt: die Referenz oder das Startbild des Auftrags, da steht das Produkt meist drauf)
    if (picked.kind === 'video' && !talkingResult) {
      const open = printFor === picked.id
      nextSteps.push({
        key: 'print', icon: '🏷️', label: t('Druck wiederherstellen', 'Restore print'), primary: true,  // erzeugt etwas: grün (Nutzer 5.12.2026)
        small: t('echter Produktdruck aus einer Vorlage, nur CPU', 'the real product print from a reference, CPU only'),
        title: t('Videomodelle lassen kleinen Produktdruck zerlaufen (MiniMax H3 beim Produktersatz, LTX, Wan). Hier kommt der echte Druck aus einem scharfen Bild des Produkts zurück aufs Video, so weich wie das Video ringsum. Es werden keine Buchstaben erfunden. Neues Ergebnis, das alte bleibt.',
          'Video models melt small product print (MiniMax H3 product replacement, LTX, Wan). This puts the real print from a sharp picture of the product back onto the video, as soft as the video around it. No letters are invented. A new result; the old one stays.'),
        disabled: busy,
        onClick: () => {
          if (open) { setPrintFor(null); return }
          // die Vorlage eines schon wiederhergestellten Videos, sonst die Referenzen, sonst das Startbild des Auftrags
          const prior = viewJob?.kind === 'text_restore' ? viewJob.params.reference_asset_id as string | undefined : undefined
          const refs = (viewJob?.params?.reference_asset_ids ?? []) as string[]
          const start = viewJob?.params?.image_asset_id as string | undefined
          const known = (id?: string) => !!id && sourceImages.some((a) => a.id === id)
          const guess = (known(prior) ? prior : undefined) ?? [...refs].reverse().find((id) => known(id))
            ?? (known(start) ? start : '') ?? ''
          // Selbst gewählt (ein Packshot für mehrere Takes) bleibt sie, sonst gehört sie zu diesem Video; die Markierung
          // des Etiketts gilt nur für ihr Bild
          const keep = printOwn.current && !known(prior) && known(printRef)
          if (!keep) {
            printOwn.current = false
            setPrintRef(guess)
            setPrintMask(known(prior) ? (viewJob?.params.mask_asset_id as string | undefined) ?? null : null)
          }
          // ein schon wiederhergestelltes Video: seine Suchbereiche und Einstellungen wieder vorlegen (es rechnet vom
          // Original aus, die Bilder sind dieselben)
          const tr = picked.meta?.text_restore
          setPrintBoxes(tr?.search_boxes && typeof tr.search_boxes === 'object' ? tr.search_boxes : {})
          setPrintReplace(tr?.replace === 'print only' || tr?.replace === 'whole area' ? tr.replace : 'label')
          setPrintSoften(typeof tr?.soften === 'number' ? tr.soften : 1)
          setPrintFor(picked.id)
        },
      })
    }
    // ⇄ Im Video tauschen (seit 1.8.7): Aussehen, Haltung oder Bewegung; die Eingabe klappt unter den Schritten auf
    if (picked.kind === 'video' && !talkingResult) {
      const open = editFor === picked.id
      const em = videoEditModel(models)
      nextSteps.push({
        key: 'video-edit', icon: '⇄', label: t('Im Video tauschen', 'Swap in the video'),
        small: [em ? shortName(em) : t('LTX-2.5 fehlt', 'LTX-2.5 missing'), t('Kleidung, Objekte, Haltung, Bewegung', 'clothes, objects, pose, movement')].join(', '),
        title: t('Kleidung, Objekte oder Farben ändern, eine andere Haltung oder die Bewegung auf eine andere Person übertragen. FLUX 3 baut das erste Bild um, LTX-2.5 rechnet den Clip daraus neu; Ton und Format bleiben. Neues Ergebnis, das Original bleibt.',
          'Change clothes, objects or colors, a different posture, or move the movement onto another person. FLUX 3 rebuilds the first frame, LTX-2.5 recomputes the clip from it; sound and format stay. A new result; the original stays.'),
        disabled: busy,
        onClick: () => setEditFor(open ? null : picked.id),
      })
    }
    // Nur, wenn ein Foto der Person bekannt ist: sonst stünde der Schritt unter jedem Bild ohne Person
    if (facePlan) {
      nextSteps.push({
        key: 'face', icon: '☺', label: t('Gesicht nachrechnen', 'Recompute face'),
        small: countingFaces ? t('zählt die Gesichter …', 'counting the faces …')
          : facePeople.length > 1 ? t(`${facePeople.map((f) => f.name).join(', ')}, neues Ergebnis`, `${facePeople.map((f) => f.name).join(', ')}, a new result`)
            : faceRefName ? t(`aus ${faceRefName}, neues Ergebnis`, `from ${faceRefName}, a new result`)
              : t('aus dem Originalfoto, neues Ergebnis', 'from the original photo, a new result'),
        title: t('Das Gesicht kommt neu aus dem Originalfoto (FLUX 3), im Video auf jedes Bild gelegt. Für kleine Gesichter (unter rund 150 px fehlen die Pupillen) und Gesichter, die vom Foto abweichen. Im Video nur für Clips ohne Sprechen: Mund und Lider bewegen sich danach nicht.',
          'The face is redrawn from the original photo (FLUX 3), in a video placed on every frame. For small faces (under about 150 px the pupils go missing) and faces that drift from the photo. In a video only for clips without speech: the mouth and eyelids no longer move afterwards.'),
        disabled: busy || countingFaces,
        onClick: () => void startFace(),
      })
    }
    if (faceSoundPlan) {
      nextSteps.push({
        key: 'face-sound', icon: '☺', label: t('Gesicht mit Ton nachrechnen', 'Recompute face with sound'),
        small: [shortName(ltxNext!), t('ohne Foto', 'no photo'), nextEta(10)].filter(Boolean).join(', '),
        title: t('LTX-2.5 zeichnet den Mund neu, der Ton des Clips führt dabei die Lippen. Gegen breiige Zähne und unruhige Münder, auch in Clips mit Sprechen; kein Foto nötig. Große Gesichter (ab 150 px): Lippen, Zähne und Mundhöhle kommen neu, alles andere bleibt. Kleinere: das ganze Gesicht, sanft. Was vor dem Mund liegt (Mikrofon, Hand), wird mitgezeichnet. Neues Ergebnis, das Original bleibt: immer vergleichen. Jeder Lauf wird anders.',
          'LTX-2.5 redraws the mouth, with the clip’s sound guiding the lips. Against mushy teeth and restless mouths, also in clips with speech; no photo needed. Large faces (150 px and more): lips, teeth and the inside of the mouth are new, everything else stays. Smaller ones: the whole face, gently. Whatever is in front of the mouth (a microphone, a hand) is redrawn too. A new result, the original stays: always compare. Every run turns out differently.'),
        disabled: busy,
        onClick: () => runNext(faceSoundPlan, 'video', t('Gesicht mit Ton nachrechnen', 'Recompute face with sound'), ltxNext, 10),
      })
    }
    if (upscalePlan) {
      const m = vupModel ?? vupNeed!
      // Nur noch ein Werkzeug, keine Empfehlung (Nutzer 7.12.2026: „hochskalieren keine gute lösung“; im Test rundete
      // RelayVSR Kanten, schärfte sie zu stark und erfand bei schneller Bewegung Inhalte). Die Empfehlung vom 30.11.
      // (hervorgehoben, als erster Schritt) ist damit zurückgenommen.
      nextSteps.push({
        key: 'upscale', icon: '⤡', label: t('Hochskalieren', 'Upscale'),
        small: [`${shortName(m)}${vupModel ? '' : t(' fehlt', ' missing')}`, `${vw * 2} × ${vh * 2}`, nextEta(6)]
          .filter(Boolean).join(', '),
        title: t(`RelayVSR verdoppelt das Video auf ${vw * 2} × ${vh * 2}; Ton und Bildrate bleiben, das Original auch. Bei schneller Bewegung rundet es Kanten, schärft sie zu stark nach und kann Inhalte erfinden: für 1080p besser gleich in 1080p erzeugen. ${nextTitle(6)}`,
          `RelayVSR doubles the video to ${vw * 2} × ${vh * 2}; sound and frame rate stay, so does the original. With fast motion it rounds edges, oversharpens them and can invent content: for 1080p, better generate at 1080p directly. ${nextTitle(6)}`),
        disabled: busy,
        onClick: needOr('upscale', vupModel, vupNeed, () => runNext(upscalePlan, 'video', t('Video hochskalieren', 'Upscale video'), m, 6)),
      })
    }
    if (picked.kind === 'audio' && picked.meta?.speech) {
      nextSteps.push({
        key: 'voice', icon: '◎', label: t('Als Stimmvorlage', 'As voice template'),
        small: t('gleiche Stimme für den nächsten Satz', 'same voice for the next line'),
        onClick: () => {
          setNextNeed(null)
          setMode('speech')
          setVoiceRefs((list) => (list.some((x) => x.id === picked.id) ? list : [picked, ...list]))
          setVoiceMode('clone')
          setVoiceAsset(picked.id)
          setVoiceText(String(picked.meta?.text ?? picked.prompt ?? ''))
          setFocusPrompt((n) => n + 1)
        },
      })
    }
    // 🗣️ Sprechendes Foto (seit 1.8.0): ein Bild spricht einen Text, eine Sprachaufnahme kommt in ein Foto
    if (picked.kind === 'image') {
      nextSteps.push({
        key: 'talk', icon: '🗣️', label: t('Sprechen lassen', 'Make it speak'),
        small: t('Text und Stimme wählen, TalkingHead bewegt das Gesicht', 'choose text and voice, TalkingHead moves the face'),
        title: t('Das Bild spricht einen Text: erst entsteht die Stimme, dann bewegt TalkingHead Lippen, Kopf und Lider. Am besten '
          + 'ein Gesicht von vorn mit geschlossenem Mund.',
        'The image speaks a text: first the voice is made, then TalkingHead moves lips, head and eyelids. Best with one face from '
          + 'the front, mouth closed.'),
        onClick: () => {
          setNextNeed(null)
          setMode('speech')
          setTalkPhoto(picked.id)
          setTalkAudio(null)
          setFocusPrompt((n) => n + 1)
        },
      })
    }
    if (picked.kind === 'audio' && picked.meta?.speech) {
      nextSteps.push({
        key: 'talk-audio', icon: '🗣️', label: t('Foto sprechen lassen', 'Make a photo speak it'),
        small: t('ein Foto wählen, das diese Aufnahme spricht', 'choose a photo that speaks this recording'),
        onClick: () => {
          setNextNeed(null)
          setMode('speech')
          setTalkAudio({ id: picked.id, name: assetName(picked) })
          setSlotOpen('talk')
        },
      })
      if (speaker) {
        nextSteps.push({
          key: 'speaker', icon: '🎬', label: t('Im Video sprechen lassen', 'Have it spoken in a video'),
          small: t(`empfohlen: ${shortName(speaker)}, genaue Lippen`, `recommended: ${shortName(speaker)}, exact lips`)
            + (speaker.installed ? '' : t(', fehlt', ', missing')),
          title: t('Ein Startbild mit einer Person wählen: Sie spricht genau diese Aufnahme, mit Oberkörper und Händen.',
            'Choose a start image with one person: they speak exactly this recording, with upper body and hands.'),
          onClick: needOr('speaker', speaker.installed ? speaker : undefined, speaker,
            () => speakInVideo(speaker, undefined, picked.id)),
        })
      }
    }
    if (picked.kind !== 'mesh') {
      nextSteps.push({
        key: 'studio', icon: '➜', label: t('Ins Studio', 'To the Studio'), disabled: studioBusy,
        small: studioTarget ? t(`als Szene in „${studioTarget.name}“`, `as a scene in “${studioTarget.name}”`)
          : t('als Szene in ein neues Projekt', 'as a scene in a new project'),
        onClick: () => {
          setNextNeed(null)
          toStudio(picked)
        },
      })
    }
  }
  const nextHeading = picked?.kind === 'video' ? t('Weiter mit diesem Video', 'Continue with this video')
    : picked?.kind === 'audio' ? (picked.meta?.speech ? t('Weiter mit diesem Satz', 'Continue with this line')
      : t('Weiter mit diesem Ton', 'Continue with this sound'))
      : t('Weiter mit diesem Bild', 'Continue with this image')
  const NEXT_WHY: Record<string, string> = {
    video: t('für ein Video aus diesem Bild', 'for a video from this image'),
    '3d': t('für 3D aus diesem Bild', 'for 3D from this image'),
    outpaint: t('zum Erweitern ins Videoformat', 'to extend to the video format'),
    edit: t('zum Überarbeiten mit Referenz', 'to rework with a reference'),
    extend: t('zum Verlängern', 'to extend'),
    upscale: t('zum Hochskalieren', 'to upscale'),
    finish: t('zum Fertigstellen des Entwurfs', 'to finish the draft'),
    talk: t('für das sprechende Foto', 'for the talking photo'),
    speaker: t('damit jemand im Video diese Aufnahme spricht', 'so that someone in a video speaks this recording'),
  }
  // Kopf über dem Ergebnis: „Fertig nach 3:38“, Modell · Größe, Seed genau zum Kopieren (Konzept, Bildschirm C)
  const resultSeeds = [...new Set(results.map((a) => a.meta?.seed).filter((s) => s !== undefined && s !== null).map(String))]
  const resultHead = () => {
    const j = viewJob && viewJob.id === viewId ? viewJob : null
    const secs = j?.finished_at && j.created_at ? j.finished_at - j.created_at : null
    const first = picked ?? results[0]
    const known = first ? models.find((m) => m.id === first.model_id) : undefined
    const modelName = known ? shortName(known) : String(first?.meta?.model_name ?? first?.model_id ?? '').split(' (')[0]
    const w = Number(first?.meta?.width)
    const h = Number(first?.meta?.height)
    const size = w > 0 && h > 0 ? `${w} × ${h}`
      : first?.kind === 'audio' && first.meta?.seconds ? `${dec(Number(first.meta.seconds), 1)} s` : ''
    return (
      <div className="gen-result-head">
        <b>{secs != null ? t(`Fertig nach ${fmtClock(secs)}`, `Done after ${fmtClock(secs)}`) : t('Fertig', 'Done')}</b>
        <span className="muted small">
          {[modelName, size, results.length > 1 ? t(`${results.length} Ergebnisse`, `${results.length} results`) : '']
            .filter(Boolean).join(' · ')}
        </span>
        {resultSeeds.length === 1 && <SeedCopy seed={resultSeeds[0]} />}
        <CompareButton key={viewId ?? ''} assets={results} chosen={results.length > 1 && picked ? [picked.id] : undefined}
          chooseLabel={t('Weiter damit', 'Continue with this')}
          onChoose={results.length > 1 ? (id) => { setPickedId(id); setNextNeed(null) } : undefined} />
      </div>
    )
  }

  // Quellbild-Auswahl. Identisch fuer 3D und Bild-zu-Video -- nur dass Video
  // ohne Startbild auskommen darf, wenn das Modell auch Text-zu-Video kann. Unter Video steht sie im Platz des Wegs
  // (ohne eigene Überschrift) und schließt sich nach der Wahl.
  const sourcePicker = (allowNone: boolean, opts: { heading?: boolean; onPicked?: () => void } = {}) => (
    <>
      {opts.heading !== false && (
        <h3>{mode === 'video' ? t('Startbild', 'Start image') : mode === 'restore' ? t('Foto', 'Photo') : t('Quellbild', 'Source image')}</h3>
      )}
      {sourceImages.length === 0 ? (
        <p className="hint warn">
          {t(
            'Noch keine Bilder da. Erst eines generieren oder hochladen.',
            'No images yet. Generate or upload one first.',
          )}
        </p>
      ) : (
        <>
          <div className="source-grid" ref={chainWheel}>
            {allowNone && (
              <button
                className={sourceId ? 'source none' : 'source none selected'}
                title={t('Ohne Startbild — reines Text-zu-Video', 'No start image — pure text-to-video')}
                onClick={() => pickSource('')}
              >
                {t('ohne', 'none')}
              </button>
            )}
            {sourceImages.map((a) => (
              <div
                key={a.id}
                className={sourceId === a.id ? 'source selected' : 'source'}
                title={a.prompt || a.filename}
              >
                <img src={a.url} alt={a.prompt} loading="lazy" onClick={() => {
                  pickSource(a.id)
                  opts.onPicked?.()
                }} />
                {/* Bilder in Projektordnern gehören dem Studio (Startbilder, Takes): hier nicht löschbar */}
                {!a.folder && (
                  <button
                    className="source-del"
                    title={t('Dieses Quellbild löschen', 'Delete this source image')}
                    onClick={(e) => {
                      e.stopPropagation()
                      removeSource(a)
                    }}
                  >
                    ×
                  </button>
                )}
              </div>
            ))}
          </div>
          <div className="row-between source-actions">
            <span className="muted small">
              {sourceImages.length === 1 ? t('1 Bild', '1 image')
                : t(`${sourceImages.length} Bilder`, `${sourceImages.length} images`)} {moreSourcesButton}
            </span>
            {confirmClearSources ? (
              <span className="confirm">
                <span className="muted small">
                  {t('Alle Quellbilder des Verlaufs löschen? Bilder in Projektordnern bleiben.',
                    'Delete all source images of the History? Images in project folders stay.')}
                </span>
                <button className="btn small danger" onClick={clearSources}>{t('Ja', 'Yes')}</button>
                <button className="btn small ghost" onClick={() => setConfirmClearSources(false)}>
                  {t('Nein', 'No')}
                </button>
              </span>
            ) : (
              <button
                className="btn small ghost danger-text"
                onClick={() => setConfirmClearSources(true)}
              >
                {t('Alle löschen', 'Delete all')}
              </button>
            )}
          </div>
        </>
      )}
      <button className="btn small ghost full" onClick={() => pickFile('source')}>
        {t('Bild hochladen', 'Upload image')}
      </button>
    </>
  )

  // Referenzbilder: FLUX 3 und andere Bearbeitungsmodelle, Stilvorlage bei Krea 2, Figur und Gesicht bei der
  // Referenz-Fassung von MiniMax H3 (Video)
  // Als Klappmenue wie die LoRA-Auswahl, bei Bildern standardmaessig zu (Nutzer 22.11.2026: „reference images sollte
  // als klapp menü standart mässig zugeklappt sein“); beim Referenz-Video sind sie Pflicht und deshalb offen
  const refPicker = () => (
    <details className="lora-picker ref-picker" open={mode === 'video' || undefined}>
      <summary>
        {styleRefs ? t('Stil-Referenz', 'Style reference') : t('Referenzbilder', 'Reference images')}{' '}
        <span className="muted small">
          {t(`— ${Math.min(allRefIds.length, refRoom)} von ${refRoom}`, `— ${Math.min(allRefIds.length, refRoom)} of ${refRoom}`)}
        </span>
      </summary>
      {sourceImages.length === 0 ? (
        <p className="hint small">
          {t(
            'Noch keine Bilder da. Erst eines generieren oder hochladen.',
            'No images yet. Generate or upload one first.',
          )}
        </p>
      ) : (
        <div className="source-grid" ref={chainWheel}>
          {sourceImages.map((a) => {
            // Das Ausgangsbild steht mit seiner Nummer dabei und lässt sich hier nicht abwählen
            const isSource = sourceFirst && a.id === sourceId
            const idx = isSource ? 0 : allRefIds.indexOf(a.id)
            const over = idx >= 0 && !isSource && idx >= refRoom
            return (
              <div
                key={a.id}
                className={`source${idx >= 0 ? ' selected' : ''}${over ? ' over' : ''}`}
                title={isSource ? t('Das Ausgangsbild von „Zusätze“ geht von selbst als erstes mit', 'The source image from “Extras” goes along first by itself')
                  : over ? t('Geht nicht mit: mehr Referenzbilder nimmt das Modell hier nicht', 'Does not go along: the model takes no more reference images here')
                    : a.prompt || a.filename}
              >
                <img src={a.url} alt={a.prompt} loading="lazy" onClick={() => { if (!isSource) toggleRef(a.id) }} />
                {idx >= 0 && <span className="ref-no">{over ? '–' : isSource ? 1 : idx + 1 + refOffset}</span>}
              </div>
            )
          })}
        </div>
      )}
      {reworking && styleRefs && refIds.length > 0 && (
        <p className="hint warn small">
          {t('Zum Überarbeiten eines vorhandenen Bilds nimmt dieses Modell keine Stilvorlage. Die Auswahl bleibt für neue Bilder gemerkt.',
            'This model takes no style reference when reworking an existing image. The selection is kept for new images.')}
        </p>
      )}
      {allRefIds.length > refRoom && !noRefs && (
        <p className="hint warn small">
          {t(`${allRefIds.length - refRoom} gewählte(s) Bild(er) gehen nicht mit (blass): Dieses Modell nimmt hier ${refRoom}. Sie bleiben für ein anderes Modell gemerkt.`,
            `${allRefIds.length - refRoom} chosen image(s) do not go along (faded): this model takes ${refRoom} here. They are kept for another model.`)}
        </p>
      )}
      <p className="hint small">
        {mode === 'video' && way === 'layout'
          ? t(
            'Optional, bis zu neun: Figuren, Gesichter oder Stil. Im Prompt als <Picture 1>, <Picture 2> … ansprechen '
              + 'und an die Figuren im Layout-Video binden („the woman from <Picture 1> is the red figure in <Video 1>“).',
            'Optional, up to nine: characters, faces or a style. Address them in the prompt as <Picture 1>, <Picture 2> … '
              + 'and bind them to the figures in the layout video (“the woman from <Picture 1> is the red figure in '
              + '<Video 1>”).',
          )
          : mode === 'video'
          ? t(
            'Mindestens eins, bis zu neun: Figur, Gesicht oder Stil. Im Prompt als <Picture 1>, <Picture 2> … in '
              + 'der Reihenfolge der Nummern ansprechen und sagen, was jedes vorgibt („the man from <Picture 1>, with '
              + 'exactly his face“). Die Szene entsteht aus dem Text, ohne Startbild.',
            'At least one, up to nine: a character, a face or a style. Address them in the prompt as <Picture 1>, '
              + '<Picture 2> … in the order of their numbers and say what each one sets (“the man from <Picture 1>, '
              + 'with exactly his face”). The scene comes from the text, without a start image.',
          )
          : styleRefs
          ? t(
            'Optional, ein oder zwei Bilder: Krea übernimmt ihren Stil (Malweise, Farben, Licht), '
              + 'nicht ihren Inhalt. Was zu sehen sein soll, beschreibt der Prompt.',
            'Optional, one or two images: Krea takes over their style (technique, colors, light), '
              + 'not their content. What should be in the picture is up to the prompt.',
          )
          : t(
            `Optional. Im Prompt heißen sie „${refName(refOffset)}“, „${refName(refOffset + 1)}“ … in der Reihenfolge der `
              + 'Nummern: Figuren, Objekte oder ein Stil für das neue Bild. Ein vorhandenes Bild ändern: unter „Zusätze“ '
              + '„Vorhandenes Bild überarbeiten“.',
            `Optional. In the prompt they are called “${refName(refOffset)}”, “${refName(refOffset + 1)}” … in the order of `
              + 'their numbers: figures, objects or a style for the new image. To change an existing image: “Rework an '
              + 'existing image” under “Extras”.',
          )}
      </p>
      {/* Alles zum Hinzufügen in einer Reihe, geöffnete Formulare in voller Breite (seit 1.9.15) */}
      <div className="ref-actions">
        {mode === 'video' && (
          // Charakterblätter fürs Video (seit 1.8.5): ein einzelnes Blatt wird gleich gewählt, mehrere stehen oben im
          // Raster zur Auswahl
          <CharacterSheetMaker owner="generate" projectId={projectId || null} photos={sourceImages} onDone={(ids) => {
            loadSources()
            if (ids.length === 1) setRefIds((r) => (r.includes(ids[0]) || r.length >= maxRefs ? r : [...r, ids[0]]))
          }} />
        )}
        {mode === 'video' && (
          // Standbilder aus einem Video (seit 1.9.14): Aussehen aus dem Video, Bewegung aus dem Prompt; kommen gleich in
          // die Auswahl, der Satz mit ihren <Picture n> auf Wunsch vorn in den Prompt
          <VideoStillsMaker projectId={projectId || null} refs={refIds} room={maxRefs - refIds.length}
            uploadFolder={projects.find((x) => x.id === projectId)?.folder ?? undefined}
            videos={[...layoutUploads, ...videoAssets].map((a) => ({ id: a.id,
              label: String(a.meta?.original_name || a.prompt || a.filename).slice(0, 60) }))}
            onDone={(ids) => {
              loadSources()
              setRefIds((r) => [...r, ...ids.filter((x) => !r.includes(x))].slice(0, maxRefs))
            }}
            onSentence={(text) => setPrompt((cur) => withStillsSentence(cur, text))} />
        )}
        <button className="btn small ghost" onClick={() => pickFile('ref')}>
          {t('Bild hochladen', 'Upload image')}
        </button>
        {moreSourcesButton}
        {refIds.length > 0 && (
          <button className="btn small ghost" onClick={() => setRefIds([])}>
            {t('Auswahl leeren', 'Clear selection')}
          </button>
        )}
      </div>
    </details>
  )

  // Foto restaurieren: Quellfoto, Schritte, Hinweise. Zeiten gemessen auf der RTX 5060 Ti (25.10.2026).
  const restoreControls = () => (
    <>
      {sourcePicker(false)}
      <h3>{t('Schritte', 'Steps')}</h3>
      <div className="restore-steps">
        <label className="check">
          <input type="checkbox" checked={restoreRepair} onChange={(e) => setRestoreRepair(e.target.checked)} />
          <span>
            {t('Schäden entfernen', 'Remove damage')}{' '}
            <span className="muted small">{t('(Kratzer, Staub, Risse, Flecken)', '(scratches, dust, tears, stains)')}</span>
          </span>
        </label>
        {restoreRepair && (
          <div className="restore-sub">
            <div className="flow-seg" role="group" aria-label={t('Schäden entfernen', 'Remove damage')}>
              {([
                ['auto', t('Automatisch', 'Automatic')],
                ['thorough', t('Gründlich', 'Thorough')],
                ['gentle', t('Schonend', 'Gentle')],
              ] as const).map(([id, label]) => (
                <button key={id} type="button" aria-pressed={restoreMode === id} onClick={() => setRestoreMode(id)}>
                  {label}
                </button>
              ))}
            </div>
            <span className="muted small">
              {restoreMode === 'auto'
                ? t('das Bildmodell sieht sich das Foto an: Wasserflecken oder Rissnetze → gründlich, sonst schonend (bei 20 von 21 Testfotos die bessere Wahl)',
                  'the image model looks at the photo: water stains or crack networks → thorough, otherwise gentle (the better choice on 20 of 21 test photos)')
                : restoreMode === 'thorough'
                ? t('für flächige Alterung (Wasserflecken, Craquelé, Korn, Ausbleichen): rechnet das ganze Foto neu; Gesichter können sich je Variante leicht ändern',
                  'for overall aging (water stains, crack networks, grain, fading): redraws the whole photo; faces may change slightly from variant to variant')
                : t('für einzelne Schäden auf einem sonst guten Foto (Staub, Kratzer, Streifen, Risse, Lichteinfall): ersetzt nur diese Stellen, Schärfe und Gesichter bleiben original',
                  'for separate damage on an otherwise good photo (dust, scratches, stripes, tears, light leaks): replaces only those spots, sharpness and faces stay original')}
            </span>
          </div>
        )}
        <label className="check">
          <input type="checkbox" checked={restoreColorize} onChange={(e) => setRestoreColorize(e.target.checked)} />
          <span>
            {t('Einfärben', 'Colorize')}{' '}
            <span className="muted small">
              {t('(Farbe von FLUX 3, Helligkeit und Gesichter vom Foto)', '(color from FLUX 3, brightness and faces from the photo)')}
            </span>
          </span>
        </label>
        <label className="check" title={upscaler ? '' : t('Braucht SeedVR2', 'Needs SeedVR2')}>
          <input type="checkbox" checked={restoreSharpen && !!upscaler} disabled={!upscaler}
            onChange={(e) => setRestoreSharpen(e.target.checked)} />
          <span>
            {t('Schärfen und vergrößern', 'Sharpen and enlarge')}{' '}
            <span className="muted small">(SeedVR2)</span>
          </span>
        </label>
        {restoreSharpen && upscaler && (
          <div className="restore-sub">
            <div className="flow-seg" role="group" aria-label={t('Vergrößerung', 'Upscale')}>
              {[1, 2, 4].map((f) => (
                <button key={f} type="button" aria-pressed={restoreScale === f} onClick={() => setRestoreScale(f)}>{f}×</button>
              ))}
            </div>
            <span className="muted small">
              {restoreScale === 1 ? t('gleiche Größe, nur schärfen', 'same size, sharpen only')
                : t(`${restoreScale}× so groß, höchstens 16 Megapixel`, `${restoreScale}× the size, at most 16 megapixels`)}
            </span>
          </div>
        )}
        {!upscaler && seedvr2 && (
          <div className="restore-sub">
            <button className="btn small" onClick={() => downloads.start(seedvr2.id).catch((e) => setError(String(e)))}>
              {t(`⬇ SeedVR2 laden (${dec(seedvr2.size_gb, 1)} GB) zum Schärfen`, `⬇ Download SeedVR2 (${dec(seedvr2.size_gb, 1)} GB) for sharpening`)}
            </button>
          </div>
        )}
      </div>
      <h3>
        {t('Hinweise', 'Hints')} <span className="h3-note">{t('optional, am besten englisch', 'optional')}</span>
      </h3>
      <textarea
        value={restoreNotes}
        onChange={(e) => setRestoreNotes(e.target.value)}
        rows={3}
        placeholder={t('z. B. „her dress is dark red with white dots, the car is pale turquoise“',
          'e.g. “her dress is dark red with white dots, the car is pale turquoise”')}
      />
      <p className="hint small">
        {t('Bekannte Farben treffen genauer: Bei einem Foto mit bekannten Farben sank die Farbabweichung damit um 40 %. '
          + 'Dauer je Variante auf einer RTX 5060 Ti: Schäden rund 35–75 s, Einfärben rund 40 s, Schärfen 6–20 s.',
        'Known colors come out more accurately: on a photo with known colors the color error fell by 40 %. '
          + 'Time per variant on an RTX 5060 Ti: damage about 35–75 s, colorizing about 40 s, sharpening 6–20 s.')}
      </p>
    </>
  )

  // ---------------------------------------------- Konzept „NVAI im Fluss“, Bildschirm B: Weg, Plätze, Zusätze, Chips
  const slotImage = (id: string): SlotAsset | null => {
    if (!id) return null
    const a = sourceImages.find((x) => x.id === id) ?? results.find((x) => x.id === id)
    return a ? { url: a.url, thumb: a.thumb_url, name: assetName(a) } : { url: '', name: t('gewählt', 'selected') }
  }
  const slotVideo = (id: string): SlotAsset | null => {
    if (!id) return null
    const a = [...layoutUploads, ...videoAssets].find((x) => x.id === id) ?? results.find((x) => x.id === id)
    if (!a) return { url: '', video: true, name: t('gewählt', 'selected') }
    const secs = a.meta?.seconds ?? a.meta?.duration_s
    const name = String(a.meta?.original_name || a.prompt || a.filename).slice(0, 60)
    return { url: a.url, thumb: a.thumb_url, video: true, name: secs ? `${name} (${secs} s)` : name }
  }
  // Ein Bild aus der Auswahl oder vom Rechner auf einen Platz ziehen
  const uploadImage = async (f: File): Promise<Asset | null> => {
    setError(null)
    try {
      const a = await api.upload(f)
      setSourceImages((s) => [a, ...s])
      return a
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
      return null
    }
  }
  const uploadVideo = async (f: File, to: 'layout' | 'extend') => {
    setError(null)
    try {
      const a = await api.upload(f)
      setLayoutUploads((list) => [a, ...list.filter((x) => x.id !== a.id)])
      if (to === 'extend') setExtendId(a.id)
      else setGuideId(a.id)
      setSlotOpen(null)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }
  const pickVideoFile = (to: 'layout' | 'extend') => {
    videoTo.current = to
    videoInput.current?.click()
  }
  const dropImage = (set: (id: string) => void) => ({
    onDropFile: (f: File) => { uploadImage(f).then((a) => a && set(a.id)) },
    onDropUrl: (url: string) => {
      const a = sourceImages.find((x) => url === x.url || url.endsWith(x.url) || (!!x.thumb_url && url.endsWith(x.thumb_url)))
      if (a) set(a.id)
      return !!a
    },
  })
  const imageGrid = (selectedId: string, onPick: (id: string) => void) => (
    sourceImages.length === 0 ? (
      <p className="hint small">{t('Noch keine Bilder da. Erst eines generieren oder hochladen.', 'No images yet. Generate or upload one first.')}</p>
    ) : (
      <div className="source-grid" ref={chainWheel}>
        {sourceImages.map((a) => (
          <div key={a.id} className={selectedId === a.id ? 'source selected' : 'source'} title={a.prompt || a.filename}>
            <img src={a.url} alt={a.prompt} loading="lazy" onClick={() => onPick(a.id)} />
          </div>
        ))}
      </div>
    )
  )
  // Fehlende Zusätze von LTX-2.5, die dieser Weg nutzen würde: an Ort und Stelle nachladen (lädt nur, was fehlt); bei
  // MiniMax H3 die zwei Dateien von „Bestes Bild“ (seit 1.9.15)
  const extrasMissing = !selected ? [] : !isLtx25 ? [
    vfeat?.missing?.refine ? t('Bestes Bild (NVIDIA-Refiner und Latent-Upscaler, 4,5 GB, empfohlen)',
      'Best picture (NVIDIA refiner and a latent upscaler, 4.5 GB, recommended)') : '',
  ].filter(Boolean) : [
    rules.dfr && vfeat?.missing?.dfr ? t('Höchste Qualität (DFR)', 'Best quality (DFR)') : '',
    rules.dfr && vfeat?.missing?.temporal_upscale ? '48 fps' : '',
    rules.auto && vfeat?.missing?.auto_duration ? t('Länge automatisch', 'Automatic length') : '',
    way === 'layout' && vfeat?.missing?.layout ? t('Layout-Video (Layout to Render)', 'Layout video (layout to render)') : '',
  ].filter(Boolean)
  const extrasLine = () => {
    if (!selected || !extrasMissing.length) return null
    const dl = downloads.active[selected.id]
    const url = !isLtx25 ? vfeat?.missing?.refine : vfeat?.missing?.[way === 'layout' && vfeat?.missing?.layout ? 'layout' : 'dfr']
      ?? Object.values(vfeat?.missing ?? {})[0]
    return (
      <p className="gen-muted-line">
        {t(`Noch nicht geladen: ${extrasMissing.join(', ')}.`, `Not downloaded yet: ${extrasMissing.join(', ')}.`)}{' '}
        {dl ? (
          <span>{dl.status === 'queued' ? t('wartet auf den Download', 'waiting to download') : `${Math.round(dl.progress * 100)} %`}</span>
        ) : (
          <>
            {url && (
              <><a href={url} target="_blank" rel="noreferrer">{isLtx25 ? t('Freigabe auf Hugging Face', 'access on Hugging Face') : t('Seite auf Hugging Face', 'page on Hugging Face')}</a>{', '}</>
            )}
            <button type="button" className="link-btn"
              title={isLtx25 ? t('Lädt nur die fehlenden Zusatzdateien von LTX-2.5; gesperrte Repos brauchen vorher die Freigabe.',
                'Downloads only the missing extra files of LTX-2.5; gated repos need access first.')
                : t('Lädt nur die fehlenden Zusatzdateien von MiniMax H3; sie stehen unter derselben Lizenz.',
                  'Downloads only the missing extra files of MiniMax H3; they are under the same license.')}
              onClick={() => downloads.start(selected.id).catch((e) => setError(e instanceof Error ? e.message : String(e)))}>
              {t('Zusätze laden', 'Download extras')}
            </button>
          </>
        )}
      </p>
    )
  }

  const videoWaySection = () => {
    const startSlot = (label: string, required: boolean) => (
      <Slot key="start" label={label} asset={slotImage(sourceId)} required={required} accept="image"
        empty={required ? t('wählen oder hierher ziehen', 'choose or drag here') : t('optional, wählen oder hierher ziehen', 'optional, choose or drag here')}
        open={slotOpen === 'start'} onToggle={() => setSlotOpen((o) => (o === 'start' ? null : 'start'))}
        onClear={() => pickSource('')} {...dropImage((id) => pickSource(id))} />
    )
    const slots: React.ReactNode[] = []
    if (way === 'start') slots.push(startSlot(t('Startbild', 'Start image'), true))
    if (way === 'ends') {
      slots.push(startSlot(t('Startbild', 'Start image'), false))
      slots.push(
        <Slot key="end" label={t('Endbild', 'End image')} asset={slotImage(endId)} required accept="image"
          empty={t('wählen oder hierher ziehen', 'choose or drag here')}
          open={slotOpen === 'end'} onToggle={() => setSlotOpen((o) => (o === 'end' ? null : 'end'))}
          onClear={() => setEndId('')} {...dropImage((id) => setEndId(id))} />,
      )
    }
    if (way === 'loop') slots.push(startSlot(t('Startbild = Endbild', 'Start image = end image'), true))
    if (way === 'layout' && guideReady) {
      slots.push(
        <Slot key="layout" label={t('Layout-Video', 'Layout video')} asset={slotVideo(guideId)} required accept="video"
          empty={t('grobe Animation wählen oder hochladen', 'choose or upload a rough animation')}
          open={slotOpen === 'layout'} onToggle={() => setSlotOpen((o) => (o === 'layout' ? null : 'layout'))}
          onClear={() => setGuideId('')} onDropFile={(f) => void uploadVideo(f, 'layout')} />,
      )
      if (isLtx25) slots.push(startSlot(t('Erstes Bild', 'First image'), false))
    }
    if (way === 'extend') {
      slots.push(
        <Slot key="extend" label={t('Video', 'Video')} asset={slotVideo(extendId)} required accept="video"
          empty={t('das Video wählen oder hochladen, das weitergehen soll', 'choose or upload the video to continue')}
          open={slotOpen === 'extend'} onToggle={() => setSlotOpen((o) => (o === 'extend' ? null : 'extend'))}
          onClear={() => setExtendId('')} onDropFile={(f) => void uploadVideo(f, 'extend')} />,
      )
    }
    if (needsSound) {
      const given = [...audioAssets, ...allVideos].find((a) => a.id === audioId)
      slots.push(
        <Slot key="sound" label={t('Aufnahme', 'Recording')} required
          asset={given ? { url: '', name: String(given.prompt || given.meta?.original_name || given.filename).slice(0, 80) } : null}
          empty={t('wählen oder hochladen, was gesprochen wird', 'choose or upload what is spoken')}
          open={slotOpen === 'sound'} onToggle={() => setSlotOpen((o) => (o === 'sound' ? null : 'sound'))}
          onClear={() => setAudioId('')} />,
      )
    }
    return (
      <div className="gen-way">
        <h3>{t('Weg', 'Path')}</h3>
        {ways.length > 1 && (
          <div className="flow-seg" role="group" aria-label={t('Weg', 'Path')}>
            {ways.map((w) => (
              <button key={w} type="button" aria-pressed={way === w} onClick={() => chooseWay(w)}>{wayLabel(w)}</button>
            ))}
          </div>
        )}
        {ways.length === 1 && <span className="flow-chip">{wayLabel(ways[0])}</span>}
        {way === 'refs' ? refPicker() : slots.length > 0 ? (
          <div className="gen-slots">{slots}</div>
        ) : way === 'text' && (
          <span className="muted small">{t('Kein Bild nötig.', 'No image needed.')}</span>
        )}
        {way === 'layout' && refsWay && refPicker()}
        {slotOpen === 'start' && rules.start !== 'none' && (
          <div className="gen-pick">
            {sourcePicker(rules.start === 'optional', { heading: false, onPicked: () => setSlotOpen(null) })}
          </div>
        )}
        {slotOpen === 'sound' && needsSound && (
          <div className="gen-pick">
            <select value={audioId} aria-label={t('Aufnahme', 'Recording')} onChange={(e) => {
              if (e.target.value === '__upload__') soundInput.current?.click()
              else setAudioId(e.target.value)
            }}>
              <option value="">{t('— bitte wählen —', '— please choose —')}</option>
              {soundOptions().map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
              {allVideos.some(mayHaveSound) && (
                <optgroup label={t('Ton aus einem Video', 'Sound from a video')}>
                  {allVideos.filter(mayHaveSound).map((a) => <option key={a.id} value={a.id}>{videoOption(a)}</option>)}
                </optgroup>
              )}
            </select>
            {soundUpload()}
            <button type="button" className="btn small ghost full" disabled={soundBusy} onClick={() => soundInput.current?.click()}>
              {soundBusy ? t('lädt hoch …', 'uploading …') : t('Aufnahme hochladen (WAV, MP3 …)', 'Upload a recording (WAV, MP3 …)')}
            </button>
            <p className="hint small">
              {t('Klare Sprache ohne Musik darunter, höchstens 20 s. Noch keine da? Unter „Sprache“ einen Text sprechen lassen, '
                + 'auch mit deiner eigenen Stimme; danach steht er hier.',
                'Clear speech without music underneath, at most 20 s. None yet? Have a text spoken under “Speech”, also in your '
                + 'own voice; it then shows up here.')}{' '}
              <button type="button" className="link-btn" onClick={() => { setSlotOpen(null); setMode('speech') }}>{t('Zu „Sprache“', 'Go to “Speech”')}</button>
            </p>
          </div>
        )}
        {slotOpen === 'end' && way === 'ends' && (
          <div className="gen-pick">
            {imageGrid(endId, (id) => {
              setEndId(id)
              setSlotOpen(null)
            })}
            <button type="button" className="btn small ghost full" onClick={() => endFileRef.current?.click()}>
              {t('Bild hochladen', 'Upload image')}
            </button>
          </div>
        )}
        {slotOpen === 'layout' && way === 'layout' && guideReady && (
          <div className="gen-pick">
            <div className="row">
              <select value={guideId} onChange={(e) => {
                setGuideId(e.target.value)
                if (e.target.value) setSlotOpen(null)
              }}>
                <option value="">{t('— kein Layout —', '— no layout —')}</option>
                {[...layoutUploads, ...videoAssets].map((a) => (
                  <option key={a.id} value={a.id}>{String(a.meta?.original_name || a.prompt || a.filename).slice(0, 60)}</option>
                ))}
              </select>
              <button type="button" className="btn small ghost" onClick={() => pickVideoFile('layout')}>
                {t('Video hochladen', 'Upload video')}
              </button>
            </div>
          </div>
        )}
        {slotOpen === 'extend' && way === 'extend' && (
          <div className="gen-pick">
            <div className="row">
              <select value={extendId} onChange={(e) => {
                setExtendId(e.target.value)
                if (e.target.value) setSlotOpen(null)
              }}>
                <option value="">{t('Video wählen …', 'Choose a video …')}</option>
                {allVideos.map((a) => <option key={a.id} value={a.id}>{videoOption(a)}</option>)}
              </select>
              <button type="button" className="btn small ghost" onClick={() => pickVideoFile('extend')}>
                {t('Video hochladen', 'Upload video')}
              </button>
            </div>
            {videoMore && (
              <button type="button" className="btn small ghost" onClick={() => setVideoLimit((n) => n + VIDEO_PAGE)}>
                {t('Ältere Videos laden', 'Load older videos')}
              </button>
            )}
            {videoAssets.length + layoutUploads.length === 0 && (
              <p className="hint small">{t('Noch kein Video da. Eines erzeugen oder hochladen.', 'No video yet. Create or upload one.')}</p>
            )}
          </div>
        )}
        {way === 'layout' && !guideReady ? (
          <p className="flow-note warn small">
            {t('Das Layout-Video braucht die Layout-To-Render-LoRA, einen Zusatz von LTX-2.5.',
              'The layout video needs the Layout-To-Render LoRA, an extra for LTX-2.5.')}
          </p>
        ) : (
          <p className="flow-note small" title={wayDetail(way, isLtx25) || undefined}>{wayNote(way, { ltx: isLtx25, dfr: dfrReady, minimax: mmFl2va, speaks: needsSound })}</p>
        )}
        {way === 'layout' && vfeat?.layout && (
          <p className="gen-muted-line">
            {t('Der erste Auftrag lädt zwei Knoten von Lightricks (LTX-2 Community License) von GitHub.',
              'The first job downloads two nodes by Lightricks (LTX-2 Community License) from GitHub.')}
          </p>
        )}
        {extrasLine()}
        {wayStart && personSection()}
      </div>
    )
  }

  /** Erzeugte und hochgeladene Videos, neueste zuerst, und ihre Zeile in den Auswahlen */
  const allVideos = [...videoAssets, ...layoutUploads].sort((a, b) => b.created_at - a.created_at)
  const videoOption = (a: Asset) => {
    const s = a.meta?.seconds ?? a.meta?.duration_s
    return `${String(a.meta?.original_name || a.prompt || a.filename).slice(0, 60)}${s ? ` (${s} s)` : ''}`
  }
  /** Bei Uploads gemessen (seit 1.9.16), bei erzeugten Videos nach dem Modell; im Zweifel ja, der Server sagt es sonst */
  const mayHaveSound = (a: Asset) => {
    const m = models.find((x) => x.id === a.model_id)
    return a.meta?.audio !== false && (m?.kind !== 'video' || makesSound(m))
  }

  /** Vorhandene Töne zur Auswahl: erzeugte und hochgeladene */
  const soundOptions = () => audioAssets.map((a) => ({
    value: a.id, label: `${(a.prompt || a.meta?.original_name || a.filename).slice(0, 60)}${a.meta?.seconds ? ` (${a.meta.seconds} s)` : ''}`,
  }))
  const soundUpload = () => (
    <input key="audio-file" ref={soundInput} type="file" accept="audio/*,.wav,.mp3,.flac,.ogg,.m4a" hidden
      onChange={async (e) => {
        const f = e.target.files?.[0]
        e.target.value = ''
        if (!f) return
        setSoundBusy(true)
        try {
          const a = await api.upload(f)
          setAudioAssets((list) => [a, ...list.filter((x) => x.id !== a.id)])
          setAudioId(a.id)
        } catch (err) {
          setError(err instanceof Error ? err.message : String(err))
        } finally { setSoundBusy(false) }
      }} />
  )

  // Zusätze, die zum Weg passen (LTX-2.5): Zeitlupe, Ton vorgeben, Länge automatisch, mehrere Einstellungen
  const videoExtras = () => {
    if (!isLtx25) return null
    const chips: React.ReactNode[] = []
    const lines: string[] = []
    let speaks: React.ReactNode = null
    if (vfeat?.motion_speed && rules.motion) {
      const speeds: [number, string][] = [[1, t('aus (Echtzeit)', 'off (real time)')], [0.5, '2×'], [0.2, '5×'], [0.1, '10×'],
        [0.05, '20×'], [0.025, '40×']]
      const slow = speeds.find(([v]) => v === motionSpeed)?.[1] ?? ''
      chips.push(
        <ChipSelect key="motion" className={motionSpeed < 1 ? 'ok' : ''} label={t('Zeitlupe', 'Slow motion')}
          value={String(motionSpeed)} options={speeds.map(([v, l]) => ({ value: String(v), label: l }))}
          onChange={(v) => setMotionSpeed(Number(v))}
          display={motionSpeed < 1 ? t(`Zeitlupe ${slow}`, `Slow motion ${slow}`) : t('Zeitlupe aus', 'Slow motion off')} />,
      )
      if (motionSpeed < 1) {
        lines.push(t('Zeitlupe mit der LoRA „Slow Motion Control“ (empfohlene LoRAs) und einem Startbild. Gemessen bei 1080p '
          + 'und 5×: Gischt sank über 5 s statt in 1,5 s; ohne LoRA stand sie als milchiger Schleier.',
        'Slow motion with the “Slow Motion Control” LoRA (recommended LoRAs) and a start image. Measured at 1080p and 5×: '
          + 'spray fell over 5 s instead of 1.5 s; without the LoRA it stood still as a milky veil.'))
      }
    }
    if (vfeat?.fast_decode || vfeat?.missing?.fast_decode) {
      chips.push(
        <ChipSelect key="decode" className={effFastDecode ? 'ok' : ''} label={t('Dekodieren', 'Decoding')}
          value={effFastDecode ? 'fast' : 'exact'}
          options={[{ value: 'exact', label: t('Genau (Diffusions-Decoder)', 'Exact (diffusion decoder)') },
            { value: 'fast', label: t('Schnell (Faltungs-VAE, etwas kontrastreicher)', 'Fast (convolutional VAE, a little more contrasty)'),
              disabled: !vfeat?.fast_decode }]}
          onChange={(v) => setFastDecode(v === 'fast')}
          title={t('Schnell: Das Faltungs-VAE dekodiert 5 s in 1080p in rund 33 statt 77 s (720p: 16 statt 34 s), das Bild wird '
            + 'etwas kontrastreicher. Genau: der Diffusions-Decoder von LTX-2.5. Beide ohne Nähte.',
          'Fast: the convolutional VAE decodes 5 s at 1080p in about 33 instead of 77 s (720p: 16 instead of 34 s), '
            + 'the picture becomes a little more contrasty. Exact: the diffusion decoder of LTX-2.5. Both without seams.')
            + (vfeat?.fast_decode ? '' : t(' Das Faltungs-VAE (1,45 GB) fehlt noch: unter „Modelle“ bei LTX-2.5 „Zusätze laden“.',
              ' The convolutional VAE (1.45 GB) is still missing: “Download extras” for LTX-2.5 under “Models”.'))}
          display={effFastDecode ? t('Schnell dekodieren', 'Fast decoding') : t('Genau dekodieren', 'Exact decoding')} />,
      )
    }
    if (vfeat?.audio_input && rules.audio) {
      const given = [...audioAssets, ...allVideos].find((a) => a.id === audioId)
      chips.push(
        <ChipSelect key="audio" className={audioId ? 'ok' : ''} label={t('Ton vorgeben', 'Given sound')} value={audioId}
          options={[{ value: '', label: t('— keiner, LTX-2.5 erzeugt den Ton —', '— none, LTX-2.5 creates the sound —') },
            { value: '__upload__', label: soundBusy ? t('lädt hoch …', 'uploading …') : t('Eigene Aufnahme hochladen (WAV, MP3 …) …', 'Upload your own recording (WAV, MP3 …) …') },
            ...soundOptions()]}
          groups={[{ label: t('Ton aus einem Video', 'Sound from a video'), options: allVideos.filter(mayHaveSound).map((a) => ({ value: a.id, label: videoOption(a) })) }]}
          onChange={(v) => { if (v === '__upload__') soundInput.current?.click(); else setAudioId(v) }}
          display={audioId ? t(`Ton: ${(given?.prompt || given?.meta?.original_name || given?.filename || '').slice(0, 24)}`, `Sound: ${(given?.prompt || given?.meta?.original_name || given?.filename || '').slice(0, 24)}`)
            : t('Ton vorgeben', 'Given sound')} />,
        soundUpload(),
      )
      if (effAudio) {
        lines.push(t('Der Ton bleibt unverändert im Video, das Bild richtet sich nach ihm; er bestimmt die Länge (höchstens 20 s).',
          'The sound stays unchanged in the video and the picture follows it; it sets the length (at most 20 s).'))
        // Empfehlung fürs Sprechen (seit 1.12.0): ein Klick wählt LongCat oder merkt es zum Laden vor
        const better = speakingModel(models)
        if (better) {
          speaks = (
            <p className="gen-muted-line">
              {t('Spricht jemand im Bild? LongCat-Video-Avatar trifft Lippen und Zähne genauer, rechnet aber rund sechsmal so lang.',
                'Does someone in the picture speak? LongCat-Video-Avatar hits lips and teeth more closely but takes about six times as long.')}{' '}
              <button type="button" className="link-btn" onClick={() => (better.installed ? chooseModel(better.id) : setWant((w) => ({ ...w, video: better.id })))}>
                {better.installed ? t('LongCat nehmen', 'Use LongCat') : t('LongCat laden …', 'Download LongCat …')}
              </button>
            </p>
          )
        }
      }
    }
    if (vfeat?.auto_duration && rules.auto && !effAudio) {
      chips.push(
        <button key="auto" type="button" className="flow-chip" aria-pressed={autoDuration}
          onClick={() => setAutoDuration((v) => !v)}
          title={t('Länge automatisch aus der beschriebenen Handlung (1–20 s)', 'Automatic length from the described action (1–20 s)')}>
          {t('Länge automatisch', 'Automatic length')}
        </button>,
      )
      if (effAuto) {
        lines.push(t('Pausen ausschreiben („a beat of silence“), sonst wird der Clip kurz.',
          'Write pauses out (“a beat of silence”), otherwise the clip gets short.'))
      }
    }
    if (vfeat?.multishot && rules.multishot) {
      chips.push(
        <button key="multishot" type="button" className="flow-chip" aria-pressed={multishot}
          onClick={() => setMultishot((v) => !v)}
          title={t('Mehrere Einstellungen (Multishot): „Prompt ausbauen“ schreibt 2–4 Einstellungen mit Schnitten',
            'Several shots (multi-shot): “Expand prompt” writes 2–4 shots with cuts')}>
          {t('Mehrere Einstellungen', 'Several shots')}
        </button>,
      )
      if (effMultishot) {
        lines.push(t('„Prompt ausbauen“ schreibt 2–4 Einstellungen mit Schnitten.', '“Expand prompt” writes 2–4 shots with cuts.'))
      }
    }
    if (!chips.length) return null
    return (
      <div className="gen-extras">
        <h3>{t('Zusätze', 'Extras')}</h3>
        <div className="gen-chips">{chips}</div>
        {lines.map((l) => <p key={l} className="gen-muted-line">{l}</p>)}
        {speaks}
      </div>
    )
  }

  // Über dem größten sicheren Format der Karte (features.size_caution, seit 1.6.2: LTX-2.5 auf Radeons 1280 × 704)
  // ein Hinweis unter den Chips, mit Knopf zurück aufs sichere Format
  const sizeCaution = () => {
    // Zu lang für den Grafikspeicher dieser Karte (features.mp_frames, seit 1.10.0)
    const fits = isLtx25 && way !== 'extend' && !effAudio && !effAuto ? vfeat?.mp_frames : undefined
    const mp = (vidSize.w * vidSize.h) / 1e6
    const room = fits?.[effQuality === 'dfr' ? 'dfr' : 'standard'] ?? 0
    if (mode === 'video' && fits && mp * ltxFrames > room) {
      const secs = Math.floor(room / mp / ltxFps)
      return (
        <p className="hint warn small">
          {t(`Zu lang für den Grafikspeicher dieser Karte: In dieser Größe und Qualität passen bis ${dec(room / mp / ltxFps, 1)} s hinein, `
            + 'darüber dauert es ein Vielfaches.',
          `Too long for the graphics memory of this card: at this size and quality up to ${dec(room / mp / ltxFps, 1)} s fit, `
            + 'beyond that it takes many times longer.')}{' '}
          {secs >= 1 && (
            <button className="link-btn" onClick={() => setLtxSeconds(secs)}>{t(`Auf ${secs} s kürzen`, `Shorten to ${secs} s`)}</button>
          )}
          {effQuality === 'dfr' && mp * ltxFrames <= fits.standard && (
            <>{secs >= 1 ? ' · ' : ''}<button className="link-btn" onClick={() => {
              chooseQuality('standard')
              setTemporal(false)
            }}>
              {t('Auf Standard stellen', 'Switch to Standard')}
            </button></>
          )}
        </p>
      )
    }
    // Zu lang für 16 GB, wie die Hinweise an der Szene im Studio (studio._hints)
    const vram = (health?.gpu?.vram_total_mb ?? 0) / 1024
    const most = effRefine ? vfeat?.draft_final?.final_max_frames ?? 0 : 0
    if (mode === 'video' && most && frames > most && vram > 0 && vram < FINAL_FULL_LENGTH_GB) {
      const s = dec(most / Math.max(fps, 1), 1)
      return (
        <p className="hint warn small">
          {t(`„Bestes Bild“ läuft auf Karten bis 16 GB bis ${s} s am Stück, darüber kann das Bild mittendrin springen.`,
            `“Best picture” runs up to ${s} s in one go on cards with up to 16 GB; beyond that the picture can jump midway.`)}{' '}
          <button className="link-btn" onClick={() => setFrames(most)}>{t(`Auf ${s} s kürzen`, `Shorten to ${s} s`)}</button>
        </p>
      )
    }
    const max = vfeat?.size_caution?.max
    if (mode !== 'video' || way === 'extend' || !max || vidSize.w * vidSize.h <= max[0] * max[1]) return null
    const safe = videoSizes.find((s) => s.w === max[0] && s.h === max[1])
    return (
      <p className="hint warn small">
        {t(`Auf Radeons lief ${vidSize.w} × ${vidSize.h} noch nicht sicher durch: Ein 1080p-Lauf endete auf einer `
          + `RX 9060 XT mit einem Absturz von Windows. Sicherer ist ${max[0]} × ${max[1]}. `
          + `Wer es versucht: „Schnell dekodieren“ an (der Decoder braucht dann keine Attention und `
          + `weniger Speicher), Standard statt DFR, höchstens 4 s, vorher alles speichern.`,
        `On Radeons ${vidSize.w} × ${vidSize.h} has not run safely yet: a 1080p run ended in a Windows `
          + `crash on an RX 9060 XT. Safer is ${max[0]} × ${max[1]}. If you try it: turn on `
          + `“Fast decoding” (the decoder then needs no attention and less memory), Standard instead of DFR, at most `
          + `4 s, and save your work first.`)}
        {safe && (
          <>
            {' '}
            <button className="link-btn" onClick={() => setVidSize(safe)}>
              {t(`Auf ${max[0]} × ${max[1]} stellen`, `Switch to ${max[0]} × ${max[1]}`)}
            </button>
          </>
        )}
      </p>
    )
  }

  // Chips über dem großen Knopf: Modell mit Zustand, Format, Länge bzw. Anzahl, Qualität (Konzept, Bildschirm B)
  const chipRow = () => {
    const chips: React.ReactNode[] = []
    if (mode === 'restore') {
      if (restoreEdits) chips.push(modelChip(need ?? selected, !!need, 'edit'))
      if (restoreSharpen) chips.push(modelChip(upscaler ?? seedvr2, !upscaler, 'sharp'))
    } else {
      chips.push(modelChip(need ?? selected, !!need))
    }
    if (mode === 'image') {
      chips.push(outpainting ? (
        <span key="size" className="flow-chip" title={t('Beim Erweitern ergibt sich das Format aus Bild und Rand',
          'When extending, the size follows from image and border')}>
          {padTo ? `${padTo.w} × ${padTo.h}` : t('Format aus Bild und Rand', 'size from image and border')}
        </span>
      ) : (
        <ChipSelect key="size" label={t('Format', 'Size')} value={imgSize.label}
          options={sizes.map((s) => ({ value: s.label, label: s.label }))}
          onChange={(v) => { sizeChosen.current.image = true; setImgSize(sizes.find((s) => s.label === v) ?? sizes[0]) }}
          display={`${imgSize.w} × ${imgSize.h}${startFrame ? t(' · Startbild', ' · start image') : ''}`}
          title={(startFrame
            ? t('Projektformat als Startbild: ans Ende des Prompts kommt „The picture fills the whole frame from edge to edge.“ '
              + '(ohne den Satz hatten 4 von 12 Startbildern Balken). ',
            'Project format as a start image: “The picture fills the whole frame from edge to edge.” goes at the end of the prompt '
              + '(without it 4 of 12 start images had bars). ') : '')
            + t('Stehende Figuren im Hochformat — im Quadrat fehlen ihnen oft die Beine.',
            'Standing figures in portrait format — in a square they often lose their legs.')
            + (feat?.sizes?.length ? t(' Die modelleigenen Formate unten in der Liste geben mehr Detail und kosten mehr Zeit.',
              ' The model-specific sizes at the end of the list give more detail and take longer.') : '')} />
      ))
      chips.push(
        <ChipNumber key="count" label={t('Anzahl', 'Count')} value={batch} min={1} max={8}
          onChange={setBatch}
          unit={batch === 1 ? t('Bild', 'image') : t('Bilder', 'images')} />,
      )
    }
    if (mode === 'restore') {
      chips.push(
        <ChipNumber key="count" label={t('Varianten', 'Variants')} value={variants} min={1} max={4}
          onChange={setVariants}
          unit={variants === 1 ? t('Variante', 'variant') : t('Varianten', 'variants')} />,
      )
    }
    if (mode === 'audio') {
      chips.push(
        <ChipNumber key="len" label={t('Länge in Sekunden', 'Length in seconds')} value={Math.min(seconds, audioMax)}
          min={1} max={audioMax} onChange={setSeconds} unit="s" />,
      )
    }
    if (mode === 'video') {
      chips.push(way === 'extend' ? (
        <span key="size" className="flow-chip" title={t('Format und Bildrate kommen vom Video.', 'Size and frame rate come from the video.')}>
          {t('Format wie das Video', 'Size as the video')}
        </span>
      ) : (
        <ChipSelect key="size" label={t('Format', 'Size')} value={vidSize.label}
          options={videoSizes.map((s) => ({ value: s.label, label: s.label }))}
          onChange={(v) => { sizeChosen.current.video = true; setVidSize(videoSizes.find((s) => s.label === v) ?? videoSizes[0]) }}
          display={`${vidSize.w} × ${vidSize.h}`} />
      ))
      if (isLtx25) {
        chips.push(effAudio ? (
          <span key="len" className="flow-chip" title={t('Mit vorgegebenem Ton bestimmt der Ton die Länge.', 'With a given sound, the sound sets the length.')}>
            {t('Länge wie der Ton', 'Length as the sound')}
          </span>
        ) : effAuto ? (
          <span key="len" className="flow-chip">{t('Länge automatisch', 'Automatic length')}</span>
        ) : (
          <ChipNumber key="len" label={t('Länge in Sekunden', 'Length in seconds')} value={ltxSeconds} min={1} max={ltxMaxSeconds}
            onChange={setLtxSeconds} unit="s"
            title={t(`${ltxFrames} Frames ≈ ${dec(ltxFrames / ltxFps, 1)} s`, `${ltxFrames} frames ≈ ${dec(ltxFrames / ltxFps, 1)} s`)
              + (way === 'extend' ? t('; gilt für das neue Stück', '; applies to the new part')
                : way === 'layout' ? t('; höchstens so lang wie das Layout', '; at most as long as the layout') : '')} />
        ))
      } else if (needsSound) {
        chips.push(
          <span key="len" className="flow-chip" title={t('Der Clip wird so lang wie die Aufnahme.', 'The clip becomes as long as the recording.')}>
            {t('Länge wie die Aufnahme', 'Length as the recording')}
          </span>,
        )
      } else {
        chips.push(
          <ChipNumber key="len" label={t('Frames', 'Frames')} value={frames} min={vfeat?.min_frames ?? 9}
            max={vfeat?.max_frames ?? 201} step={vfeat?.frame_step ?? 4} onChange={setFrames}
            unit={t(`Frames ≈ ${dec(frames / Math.max(fps, 1), 1)} s`, `frames ≈ ${dec(frames / Math.max(fps, 1), 1)} s`)}
            title={t(`Frames werden auf ${vfeat?.frame_rule ?? '4n+1'} gerundet`, `frames are rounded to ${vfeat?.frame_rule ?? '4n+1'}`)} />,
        )
      }
      if (dfrWay) {
        const value = effQuality === 'dfr' ? (effTemporal ? 'dfr48' : 'dfr') : 'standard'
        const options = [
          { value: 'standard', label: t('Standard', 'Standard') },
          { value: 'dfr', label: t('Höchste Qualität (DFR)', 'Best quality (DFR)'), disabled: !dfrReady },
          ...(vfeat?.temporal_upscale ? [{ value: 'dfr48', label: t('DFR mit 48 fps (zeitlich verdoppelt, langsamer)', 'DFR at 48 fps (temporal upscale, slower)'), disabled: !dfrReady }] : []),
        ]
        const altTime = fmtEta(totalSeconds(altEst))
        chips.push(
          <ChipSelect key="quality" label={t('Qualität', 'Quality')} value={value} options={options}
            onChange={(v) => {
              chooseQuality(v === 'standard' ? 'standard' : 'dfr')
              setTemporal(v === 'dfr48')
            }}
            className={effQuality === 'dfr' ? 'ok' : ''}
            title={t('DFR rechnet Detail-Keyframes mit und eine zweite Stufe mit einem Detail-IC-LoRA: Gesicht und Stoffe '
              + 'bleiben über die ganze Länge scharf. Gemessen auf der RTX 5060 Ti: 5 s in 1080p in 4:00 statt 2:40 Minuten.',
            'DFR computes detail keyframes and a second stage with a detail IC-LoRA: faces and fabric stay sharp over the '
              + 'whole clip. Measured on an RTX 5060 Ti: 5 s at 1080p in 4:00 instead of 2:40 minutes.')
              + (dfrReady ? '' : t(' Das Detail-IC-LoRA fehlt noch (oben „Zusätze laden“).', ' The detail IC-LoRA is still missing (“Download extras” above).'))}
            display={<>
              {effQuality === 'dfr' ? (effTemporal ? 'DFR · 48 fps' : 'DFR') : t('Standard', 'Standard')}
              {altTime && <span className="gen-chip-alt"> · {effQuality === 'dfr' ? t('Standard', 'Standard') : 'DFR'} {altTime}</span>}
            </>} />,
        )
      } else if (refineSizes.length > 0) {
        const altTime = fmtEta(totalSeconds(altEst))
        const upright = vidSize.h > vidSize.w
        const draft = vfeat?.draft_final?.draft
        const pick = (best: boolean) => {
          const list = best ? refineSizes : (videoSizes as ModelSize[]).filter((s) => s.quality !== 'refine'
            && (!draft || Math.max(s.w, s.h) === Math.max(draft.w, draft.h)))
          const next = list.find((s) => (s.h > s.w) === upright) ?? list[0]
          if (next) setVidSize(next)
        }
        chips.push(
          <ChipSelect key="quality" label={t('Qualität', 'Quality')} value={effRefine ? 'refine' : 'standard'}
            options={[
              { value: 'refine', label: t('Bestes Bild (zwei Durchgänge, 1080p)', 'Best picture (two passes, 1080p)') },
              { value: 'standard', label: t('Ein Durchgang (1344 × 768)', 'One pass (1344 × 768)') },
            ]}
            onChange={(v) => pick(v === 'refine')}
            className={effRefine ? 'ok' : ''}
            title={t('Bestes Bild: Bewegung und Ton entstehen in 1280 × 704, danach zeichnet NVIDIAs Refiner das Bild in rund 2 MP nach. '
              + 'Gemessen auf der RTX 5060 Ti: 5,2 s in 6:35 Minuten, Gesichter, Haare und Stoffe deutlich schärfer als in einem '
              + 'Durchgang. Den besten Clip danach „Finalisieren“.',
            'Best picture: motion and sound are made at 1280 × 704, then NVIDIA’s refiner redraws the picture at about 2 MP. '
              + 'Measured on an RTX 5060 Ti: 5.2 s in 6:35 minutes, faces, hair and fabric clearly sharper than in one pass. '
              + 'Then “Finalize” the best clip.')}
            display={<>
              {effRefine ? t('Bestes Bild', 'Best picture') : t('Ein Durchgang', 'One pass')}
              {altTime && <span className="gen-chip-alt"> · {effRefine ? t('Ein Durchgang', 'One pass') : t('Bestes Bild', 'Best picture')} {altTime}</span>}
            </>} />,
        )
      } else if (isLtx25) {
        chips.push(
          <span key="quality" className="flow-chip" title={t('DFR entfällt bei diesem Weg.', 'DFR is not available on this path.')}>
            {t('Standard', 'Standard')}
          </span>,
        )
      }
      if (draftWay) {
        chips.push(
          <button key="draft" type="button" className="flow-chip" aria-pressed={draftFirst} onClick={() => setDraftFirst((v) => !v)}
            title={t('Rechnet nur die erste Stufe des Clips: Bewegung, Kamera und Ton stehen, das Bild ist noch weich. Passt er, macht '
              + '„⇧ Final“ unter dem Ergebnis daraus genau diesen Clip in voller Größe.',
            'Computes only the first stage of the clip: motion, camera and sound are set, the picture is still soft. If it fits, '
              + '“⇧ Final” below the result turns exactly this clip into the full size.')}>
            {t('Entwurf zuerst', 'Draft first')}
          </button>,
        )
      }
    }
    return <div className="gen-chips">{chips}</div>
  }

  // Bild: CFG, Sampler und Scheduler (vorher eigener Knopf „Feineinstellung“ im Bild-Reiter)
  const imageFine = () => (
    <>
      <div className="row">
        {!isFixed('cfg') && (
          <label>
            CFG
            <input value={cfg} onChange={(e) => setCfg(e.target.value)}
              placeholder={feat?.cfg !== undefined ? String(feat.cfg) : 'auto'} inputMode="decimal" />
          </label>
        )}
        {!isFixed('sampler') && (
          <label>
            Sampler
            <select value={sampler} onChange={(e) => setSampler(e.target.value)}>
              <option value="">{t('Standard', 'Default')}</option>
              {SAMPLERS.map((s) => <option key={s}>{s}</option>)}
            </select>
          </label>
        )}
        {!isFixed('scheduler') && (
          <label>
            Scheduler
            <select value={scheduler} onChange={(e) => setScheduler(e.target.value)}>
              <option value="">{t('Standard', 'Default')}</option>
              {SCHEDULERS.map((s) => <option key={s}>{s}</option>)}
            </select>
          </label>
        )}
      </div>
      <p className="hint small">
        {t(
          'Leer lassen = Modellstandard. Eine höhere CFG gibt verbrannte Farben, keine besseren Formen',
          'Leave empty = model default. A higher CFG gives burnt colors, not better shapes',
        )}
        {feat?.cfg === 1
          ? t('; dieses Modell ist auf CFG 1 destilliert', '; this model is distilled to CFG 1')
          : ''}
        {t(
          '. karras und exponential stehen bewusst nicht zur Wahl.',
          '. karras and exponential are deliberately not offered.',
        )}
      </p>
    </>
  )

  // Feineinstellung (Konzept: „Schritte, Seed, Sampler und Formate bleiben unter „Feineinstellung“, nur nicht mehr im
  // Weg“); die Zeile sagt, was davon gesetzt ist
  const fineSet = [
    steps && !isFixed('steps') && mode !== 'restore' && mode !== 'speech' ? t(`${steps} Schritte`, `${steps} steps`) : '',
    seed ? `Seed ${seed}` : '',
    mode === 'image' && cfg && !isFixed('cfg') ? `CFG ${cfg}` : '',
    mode === 'image' && sampler && !isFixed('sampler') ? sampler : '',
    mode === 'image' && scheduler && !isFixed('scheduler') ? scheduler : '',
    mode === 'video' && isLtx25 && ltxFps !== 24 ? `${ltxFps} fps` : '',
    mode === 'video' && vfeat?.img_compression != null && imgComp != null && imgComp !== vfeat.img_compression
      ? t(`Kompression ${imgComp}`, `compression ${imgComp}`) : '',
    mode === 'image' && refMp != null ? t(`Referenzen ${decimal(refMp)} MP`, `references ${decimal(refMp)} MP`) : '',
    mode === 'video' && !master ? t('ohne verlustfreie Kopie', 'no lossless copy') : '',
  ].filter(Boolean)
  const fineSettings = () => (
    <details className="flow-fine" open={advanced} onToggle={(e) => setAdvanced(e.currentTarget.open)}>
      <summary>
        {t('Feineinstellung', 'Advanced settings')}
        {fineSet.length > 0 && <span className="gen-fine-set"> · {fineSet.join(', ')}</span>}
      </summary>
      <div className="advanced">
        <div className="row">
          {mode !== 'restore' && mode !== 'speech' && !isFixed('steps') && (
            <label>
              {t('Schritte', 'Steps')}
              <input value={steps} onChange={(e) => setSteps(e.target.value)}
                placeholder={mode === '3d' ? '50' : feat?.steps ? String(feat.steps) : 'auto'}
                inputMode="numeric" />
            </label>
          )}
          <label>
            {t('Seed', 'Seed')}
            <input value={seed} onChange={(e) => setSeed(e.target.value)}
              placeholder={t('zufällig', 'random')} inputMode="numeric" />
          </label>
          {mode === 'video' && (
            <label>
              fps
              {isLtx25 ? (
                <select value={ltxFps} onChange={(e) => setLtxFps(Number(e.target.value))}>
                  {[24, 25, 30].map((f) => <option key={f} value={f}>{f}</option>)}
                </select>
              ) : (
                <input type="number" min={1} max={60} value={fps} onChange={(e) => setFps(Number(e.target.value))} />
              )}
            </label>
          )}
        </div>
        {mode === 'image' && imageFine()}
        {mode === 'image' && maxRefs > 0 && (
          <div className="row"><label title={t('Jedes Referenzbild verlängert die Rechnung; mit drei Referenzen in 1920 × 1088 dauerte es mit 1 MP je Bild 86 s, mit 0,5 MP 49 s bei praktisch gleichem Bild. Automatisch nimmt 0,5 MP für neue Bilder aus Referenzen und 1 MP beim Bearbeiten, Füllen und Erweitern, wo das Ausgangsbild selbst die erste Referenz ist.',
            'Each reference image lengthens the computation; with three references at 1920 × 1088 it took 86 s at 1 MP each and 49 s at 0.5 MP for practically the same picture. Automatic uses 0.5 MP for new images made from references and 1 MP when editing, filling or extending, where the source image itself is the first reference.')}>
            {t('Größe der Referenzbilder', 'Size of the reference images')}
            <select value={refMp == null ? '' : String(refMp)} onChange={(e) => setRefMp(e.target.value === '' ? null : Number(e.target.value))}>
              <option value="">{t('Automatisch (0,5 MP für neue Bilder, 1 MP beim Bearbeiten)', 'Automatic (0.5 MP for new images, 1 MP when editing)')}</option>
              <option value="0.5">{dec(0.5, 1)} MP</option>
              <option value="1">1 MP</option>
              <option value="2">2 MP</option>
            </select>
          </label></div>
        )}
        {mode === 'video' && vfeat?.img_compression != null && (
          <div className="row"><label title={t('Kompression des Startbilds, bevor LTX es animiert (0–100). Höher löst das Video stärker vom Startbild: Mit 33 statt 18 bewegte es sich an drei Fahrzeug-Einstellungen 1,3- bis 2,7-mal so stark, der Hintergrund bis 3,5-mal, ohne neue Verformungen. Hilft vor allem bei vielen bewegten Dingen im Bild (Fahrzeuge, Staub, Hintergrund). 0 hält sich am engsten an das Startbild.',
            'Compression of the start image before LTX animates it (0–100). Higher detaches the video more from the start image: with 33 instead of 18 it moved 1.3 to 2.7 times as much on three vehicle shots, the background up to 3.5 times, without new deformations. Helps most with many moving things in the picture (vehicles, dust, background). 0 stays closest to the start image.')}>
            {t('Startbild-Kompression', 'Start image compression')}
            <input type="number" min={0} max={100} step={1} value={imgComp ?? vfeat.img_compression}
              onChange={(e) => setImgComp(e.target.value === '' ? null : Math.max(0, Math.min(100, Math.round(Number(e.target.value)))))} />
          </label></div>
        )}
        {mode === 'video' && ((vfeat?.sparse_attention?.length ?? 0) > 0 || vfeat?.int8_attention) && (
          <div className="accel-row">
            <span className="muted small">{t('Beschleuniger', 'Speed-up')}</span>
            {(vfeat?.sparse_attention?.length ?? 0) > 0 && (
              <select value={sparse} onChange={(e) => setSparse(e.target.value as SparseAttention | '')}
                title={t('Sparse Attention lässt unwichtige Teile der Attention aus',
                  'Sparse attention skips unimportant parts of the attention')}>
                <option value="">{t('Sparse Attention aus', 'Sparse attention off')}</option>
                {vfeat?.sparse_attention?.map((m) => (
                  <option key={m} value={m}>{m === 'veda' ? t('Veda (springt evtl. am Ende)', 'Veda (may jump near the end)') : 'sol-attn'}</option>
                ))}
              </select>
            )}
            {vfeat?.int8_attention && (
              <label className="check">
                <input type="checkbox" checked={int8} onChange={(e) => setInt8(e.target.checked)} />
                {t('INT8-Attention', 'INT8 attention')}
              </label>
            )}
          </div>
        )}
        {mode === 'video' && mmFl2va && (
          <label className="check" title={t('Bringt den Prompt vor dem Rechnen in das Format, das MiniMax vorgibt: drei Felder (Bild, Geräusche, Musik), Sprecher als (S1), Gesprochenes in <d>[English] …</d>. Gemessen: Gesichter schärfer (+26 % bei der automatischen Umwandlung), keine Mehrzeit. Ein Prompt, der schon so geschrieben ist, bleibt, wie er ist.',
            'Brings the prompt into the format MiniMax specifies before rendering: three fields (picture, sounds, music), speakers as (S1), spoken words in <d>[English] …</d>. Measured: sharper faces (+26 % with the automatic conversion), no extra time. A prompt already written that way stays as it is.')}>
            <input type="checkbox" checked={mmFormat} onChange={(e) => setMmFormat(e.target.checked)} />
            <span>
              {t('Prompt im MiniMax-Format senden', 'Send the prompt in the MiniMax format')}{' '}
              <span className="muted small">{t('— empfohlen, schärfere Gesichter', '— recommended, sharper faces')}</span>
            </span>
          </label>
        )}
        {mode === 'video' && (
          <label className="check" title={t('Speichert das Video zusätzlich Bild für Bild ohne Kompression (FFV1, Ton als Float-PCM). Das Studio schneidet und exportiert daraus: gemessen 42,3 statt 37,7 dB PSNR beim YouTube-Export, Anschluss-Startbilder pixelgenau. Kostet Platz: rund 32 MB je Sekunde bei 1080p, 16 MB bei 720p (5 s 1080p: 162 statt 10 MB).',
              'Also stores the video frame by frame without compression (FFV1, sound as float PCM). The Studio cuts and exports from it: measured 42.3 instead of 37.7 dB PSNR for the YouTube export, chain start images pixel-exact. Costs space: about 32 MB per second at 1080p, 16 MB at 720p (5 s at 1080p: 162 instead of 10 MB).')}>
            <input type="checkbox" checked={master} onChange={(e) => setMaster(e.target.checked)} />
            <span>
              {t('Verlustfreie Kopie für den Schnitt (MKV)', 'Lossless copy for editing (MKV)')}{' '}
              <span className="muted small">{t('— bessere Exporte, rund 32 MB je Sekunde', '— better exports, about 32 MB per second')}</span>
            </span>
          </label>
        )}
      </div>
    </details>
  )

  // Zwei Gruppen in natürlicher Breite: So bleibt jede Beschriftung ganz lesbar; wird es eng, rutscht die zweite Gruppe
  // als Ganzes in die nächste Reihe
  const modeButton = (key: string, label: string, icon: string, on: boolean, open: () => void, title = label) => (
    <button key={key} type="button" className={on ? 'mode active' : 'mode'} aria-pressed={on} onClick={open}
      disabled={busy} title={title}>
      <span className="icon" aria-hidden="true">{icon}</span>
      {label}
    </button>
  )
  const modeBar = (
    <div className="mode-switch">
      {[false, true].map((tools) => (
        <div key={tools ? 'tools' : 'make'} className="mode-group" role="group"
          aria-label={tools ? t('Werkzeuge', 'Tools') : t('Erzeugen', 'Create')}>
          {MODES.filter((m) => !!m.tool === tools).map((m) => (
            <Fragment key={m.id}>
              {modeButton(m.id, m.label, m.icon, mode === m.id && !blocking, () => setMode(m.id))}
              {m.id === 'cast' && modeButton('blocking', t('Blocking', 'Blocking'), '▦', blocking, enterBlocking,
                t('Vom grauen Blocking zur Filmszene: Kamera und Bewegung aus Blender, Figuren aus Charakterblättern',
                  'From a grey blocking to a film shot: camera and motion from Blender, characters from character sheets'))}
            </Fragment>
          ))}
        </div>
      ))}
    </div>
  )
  const splitter = (
    <div className="gen-vsplit" onPointerDown={dragSplit} onDoubleClick={resetSplit}
      title={t('Ziehen: Breite der Einstellungen · Doppelklick: zurücksetzen',
        'Drag: width of the settings · double-click: reset')} />
  )
  // Beide Werkzeuge bleiben nach dem ersten Besuch bestehen und werden nur versteckt (seit 1.9.16): Aufnahme, Hintergrund und
  // Regler oder die offene Karte sind nach einem Abstecher in einen anderen Reiter noch da
  if (gsOpen) visited.current.gs = true
  if (castOpen) visited.current.cast = true
  if (singOpen) visited.current.sing = true
  const columns = leftWidth ? { gridTemplateColumns: `${leftWidth}px 9px minmax(0, 1fr)` } : undefined
  const tools = (
    <>
      {/* Startbild aus Greenscreen (seit 1.9.3): eigene Oberfläche in beiden Spalten (Greenscreen.tsx); „Als Startbild“
          springt nach Video mit dem Bild als Startbild, wie „▶ Video daraus“ */}
      {visited.current.gs && (
        <div key="gs" className="split split-resizable gen-tool" ref={gsOpen ? splitRef : undefined} style={gsOpen ? columns : { display: 'none' }}>
          <GreenscreenWorkspace modeBar={gsOpen ? modeBar : null} splitter={gsOpen ? splitter : null} models={models} visible={gsOpen && visible}
            activeImageModel={health?.active_models?.image ?? undefined} projects={projects} projectId={projectId}
            onChooseProject={chooseProject}
            onUseAsStart={(a, soundId) => {
              const use = soundId && startModel?.family !== 'ltx25' ? ltxNext ?? startModel : startModel
              addSource(a)
              setMode('video')
              if (use) setModelId((c) => ({ ...c, video: use.id }))
              if (soundId && use?.family === 'ltx25') setAudioId(soundId)
              setWay('start')
              setSlotOpen(null)
              pickSource(a.id)
              setFocusPrompt((n) => n + 1)
            }} />
        </div>
      )}
      {/* Charakterblätter (seit 1.9.0): eigene Oberfläche in beiden Spalten, Projekt- und Kartenverwaltung in Cast.tsx */}
      {visited.current.cast && (
        <div key="cast" className="split split-resizable gen-tool" ref={castOpen ? splitRef : undefined} style={castOpen ? columns : { display: 'none' }}>
          <CastWorkspace modeBar={castOpen ? modeBar : null} splitter={castOpen ? splitter : null} projects={projects} projectId={castProject}
            onChooseProject={chooseProject} onProjectsChanged={refreshProjects} models={models} studioEvent={studioEvent}
            onOpenStudio={onOpenStudio ? (id) => onOpenStudio(id) : undefined} onShowModels={onShowModels}
            focusCard={preset?.mode === 'cast' && preset.cardId ? { id: preset.cardId, n: preset.n } : null} />
        </div>
      )}
      {/* Gesang (seit 1.11.0): Lied, Stimme und Mischung links, der Hörvergleich rechts (Singing.tsx) */}
      {visited.current.sing && (
        <div key="sing" className="split split-resizable gen-tool" ref={singOpen ? splitRef : undefined} style={singOpen ? columns : { display: 'none' }}>
          <SingingWorkspace modeBar={singOpen ? modeBar : null} splitter={singOpen ? splitter : null} visible={singOpen && visible}
            projects={projects} projectId={projectId} onChooseProject={chooseProject} focusJob={singJob} />
        </div>
      )}
    </>
  )
  if (gsOpen || castOpen || singOpen) return <>{tools}{null}</>

  return (
    <>
    {tools}
    <div className="split split-resizable" ref={splitRef} style={columns}>
      <section className="panel controls" ref={controlsRef}>
        {/* Einmal für alle Auswahlen: Quellbild, Startbild und Referenzbilder. */}
        <input
          ref={fileInput}
          type="file"
          accept="image/*"
          style={{ display: 'none' }}
          onChange={(e) => {
            const f = e.target.files?.[0]
            if (f) void upload(f, uploadTo.current)
            e.target.value = ''
          }}
        />
        {/* Endbild und Layout-Video des Video-Wegs hochladen */}
        <input ref={endFileRef} type="file" accept="image/*" style={{ display: 'none' }}
          onChange={(e) => {
            const f = e.target.files?.[0]
            e.target.value = ''
            if (f) uploadImage(f).then((a) => {
              if (!a) return
              setEndId(a.id)
              setSlotOpen(null)
            })
          }} />
        <input ref={videoInput} type="file" accept="video/*" style={{ display: 'none' }}
          onChange={(e) => {
            const f = e.target.files?.[0]
            e.target.value = ''
            if (f) void uploadVideo(f, videoTo.current)
          }} />
        {modeBar}

        {!blocking && !ownPanel(mode) && <Recommendations mode={mode} />}
        {blocking && mode === 'video' && (
          <BlockingGuide models={models} downloads={downloads} selected={selected} onShowModels={onShowModels}
            onPickModel={(id) => setModelId((cur) => ({ ...cur, video: id }))}
            onGuide={(a) => {
              setLayoutUploads((list) => [a, ...list])
              setGuideId(a.id)
              setWay('layout')
              setSlotOpen(null)
              // das Beispiel ist 8 s lang (192 Bilder mit 24 fps, im 17k+5-Raster)
              if (isLtx25) setLtxSeconds(8)
              else setFrames(192)
            }}
            hasPrompt={!!prompt.trim()}
            onPrompt={(text) => {
              setPrompt(text)
              window.requestAnimationFrame(() => promptRef.current?.focus())
            }} />
        )}

        {mode === 'restore' ? restoreControls() : mode === 'speech' ? speechControls() : mode === '3d' ? (
          <>
            {textureNotice()}
            <details className="mesh-from-text" open={!!prompt.trim() || sourceImages.length === 0}>
              <summary>{t('Objekt aus Text (optional)', 'Object from text (optional)')}</summary>
              <textarea
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                placeholder={placeholder}
                rows={3}
              />
              {expandRow()}
              <button
                className="btn small full"
                onClick={meshImage}
                disabled={busy || !prompt.trim() || !imageModel}
                title={imageModel
                  ? t(`Erzeugt mit ${imageModel.name} ein Quellbild; danach unten das Mesh bauen`,
                    `Creates a source image with ${imageModel.name}; then build the mesh below`)
                  : t('Kein Bildmodell installiert', 'No image model installed')}
              >
                {t('Quellbild erzeugen', 'Create source image')}
                {meshEst && <span className="flow-eta">{fmtEta(totalSeconds(meshEst))}</span>}
              </button>
            </details>
            {sourcePicker(false)}
          </>
        ) : (
          <>
            {/* Konzept „NVAI im Fluss“, Bildschirm B: ein Weg statt der Klappen für Endbild, Schleife, Layout-Video und
                Verlängern; die Plätze und der Hinweis gehören zum gewählten Weg */}
            {mode === 'video' && videoWaySection()}
            <h3>{t('Prompt', 'Prompt')}</h3>
            <textarea
              ref={promptRef}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder={placeholder}
              rows={feat?.upsampler ? 4 : 6}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) generate()
              }}
            />
            {expandRow()}
            {mode === 'video' && mmFl2va && minimaxPromptHints(prompt).map((h) => (
              <p key={h} className="hint small">{h}</p>
            ))}
            {mode === 'video' && isLtx25 && videoPromptTraps(prompt).map((w) => (
              <p key={w} className="hint warn small">
                {t(`„${w}“ im Prompt: Was der Prompt nennt, bringt LTX-2.5 hinein, auch verneint (ein Test mit „No cuts, `
                  + 'music, or subtitles.“ bekam eingebrannte Untertitel mit Schreibfehlern); bei CFG 1 wirkt kein '
                  + 'Negativprompt. Den Satz streichen und positiv sagen, was zu hören ist („Only his voice is heard in '
                  + 'the quiet studio.“). Echte Untertitel kommen aus der Textspur des Studios.',
                `“${w}” in the prompt: whatever the prompt names, LTX-2.5 brings in, even negated (a test with “No cuts, `
                  + 'music, or subtitles.” got misspelled subtitles burned in); at CFG 1 no negative prompt works. Delete '
                  + 'the sentence and say positively what is heard (“Only his voice is heard in the quiet studio.”). Real '
                  + 'subtitles come from the Studio\'s text track.')}
              </p>
            ))}
            {mode === 'image' && filling && (
              <p className="hint small">
                {t('Füllen: nur beschreiben, was in die Fläche gehört (Material, Form, was dahinter liegt), nicht das ganze '
                  + 'Bild. Ein Prompt für das ganze Bild kam 2 von 2 als ganze Szene im Kleinen in der Fläche zurück, nur die '
                  + 'Fläche beschrieben 2 von 2 sauber. Leer gelassen setzt das Modell die Umgebung fort (zum Entfernen).',
                'Filling: describe only what belongs in the area (material, shape, what lies behind it), not the whole '
                  + 'picture. A prompt for the whole picture came back as the entire scene in miniature inside the area 2 of 2 '
                  + 'times, describing the area alone was clean 2 of 2. Left empty, the model continues the surroundings (to '
                  + 'remove something).')}
              </p>
            )}
            {mode === 'video' && vfeat?.audio_prompt && (
              <>
                <h3>{t('Ton', 'Sound')}</h3>
                <textarea
                  value={audioPrompt}
                  onChange={(e) => setAudioPrompt(e.target.value)}
                  rows={2}
                  placeholder={vfeat.audio_placeholder || t('Was zu hören ist', 'What can be heard')}
                />
                <p className="hint small">
                  {t('Was zu hören ist: Geräusche, Musik, Art der Stimme; laute Quellen ausdrücklich nennen. '
                      + 'Gesprochene Sätze stehen im Prompt als <S>…<E>.',
                    'What can be heard: sounds, music, the kind of voice; name loud sources explicitly. '
                      + 'Spoken lines go into the prompt as <S>…<E>.')}
                </p>
              </>
            )}

            {/* Nur, wenn er beim gewählten Modell wirkt; sonst sagt es die Plakette in den Modell-Infos (kompakter,
                Nutzer 22.11.2026) */}
            {negWorks && (<>
            <h3>{t('Negativ', 'Negative')}</h3>
            <textarea
              value={negWorks ? negative : ''}
              onChange={(e) => setNegative(e.target.value)}
              rows={2}
              disabled={!negWorks}
              placeholder={
                !negWorks
                  ? t(
                      'wirkt bei diesem Modell nicht (cfg 1) — Ausschlüsse im Prompt positiv formulieren',
                      'has no effect with this model (cfg 1) — phrase exclusions positively in the prompt',
                    )
                  : mode === 'video'
                    ? t('leer = sinnvoller Standard', 'empty = sensible default')
                    : feat?.default_negative
                      ? t(
                          'leer = der empfohlene Negativprompt aus der Modellkarte',
                          'empty = the recommended negative prompt from the model card',
                        )
                      : 'blurry, low quality'
              }
            />
            </>)}
            {mode === 'video' && videoExtras()}
          </>
        )}

        <h3>{t('Modell', 'Model')} <RemoteTag model={need ?? selected} /></h3>
        {/* Noch nicht geladene Modelle stehen mit Größe darunter: gewählt, erscheint unten „Laden“ (ModelNeed), geladen
            wird erst nach dem Klick (Konzept „NVAI im Fluss“: „Fehlendes an Ort und Stelle“) */}
        <select
          value={wantModel?.id ?? (noModel ? need?.id ?? '' : modelId[mode])}
          onChange={(e) => chooseModel(e.target.value)}
          disabled={noModel && missing.length === 0}
        >
          {noModel && missing.length === 0 && <option>{modelsLoading ? t('lädt …', 'loading …') : t(`— kein ${modeLabel}-Modell —`, `— no ${modeLabel} model —`)}</option>}
          {available.map((m) => (
            <option key={m.id} value={m.id}>
              {m.favorite ? '★ ' : ''}
              {licenseBlocked(m) ? '⚠ ' : ''}
              {m.name}
            </option>
          ))}
          {missing.length > 0 && (
            <optgroup label={t('Noch nicht geladen', 'Not downloaded yet')}>
              {missing.map((m) => (
                <option key={m.id} value={m.id}>{m.name} · {dec(m.size_gb, 1)} GB</option>
              ))}
            </optgroup>
          )}
        </select>
        {(need ?? selected) && <p className="hint small">{(need ?? selected)?.best_for}</p>}
        {(need ?? selected)?.features?.tested && <p className="hint small tested">{(need ?? selected)?.features?.tested}</p>}
        {!ownPanel(mode) && <ModelTip mode={mode} model={need ?? selected} />}
        <ModelEstimate id={need?.id ?? selected?.id} />
        {/* Merkmale und Lizenz als Klappmenü unter dem Tipp, kompakt und standardmäßig zu (Nutzer 22.11.2026: „sollte als
            aufklappmenü unter tip sein (auch kompakter) mit icon model infos“); die harte Lizenzgrenze bleibt sichtbar */}
        {selected && ((mode === 'image' || mode === 'video') || chips.length > 0 || !!infoWarning) && (
          <details className="model-info">
            <summary>
              <span className="model-info-icon" aria-hidden="true">ⓘ</span> {t('Modell-Infos', 'Model info')}
              {/* Lizenzhinweis auch zugeklappt erkennbar (FLUX 3, Krea 2: jedes Bild vor der Veröffentlichung prüfen) */}
              {infoWarning && <span className="model-info-warn"> · {t('Lizenzhinweis', 'license note')}</span>}
            </summary>
            <div className="feature-chips">
              {(mode === 'image' || mode === 'video') && <><ContentBadge model={selected} /><LicenseBadge model={selected} /></>}
              {chips.map((c) => (
                <span key={c.text} className={c.ok ? 'badge ok' : 'badge warn'}>{c.text}</span>
              ))}
            </div>
            {infoWarning && <p className="hint small warn">{infoWarning}</p>}
          </details>
        )}
        {/* Harte Lizenzgrenze: roter Kasten, bis der Nutzer unter „Modelle“ eine Genehmigung bestätigt; danach keiner */}
        {selected?.license_badge && licenseBlocked(selected) && selected.warning && (
          <p className="warn-banner"><LinkText text={selected.warning} /></p>
        )}
        {mode === 'image' && feat?.missing?.style_reference && (
          <p className="hint small">
            {t('Stil-Referenz (Bilder als Stilvorlage): ', 'Style reference (images as a style template): ')}
            <a href={feat.missing.style_reference} target="_blank" rel="noreferrer">
              {t('Stil-LoRA von ostris', 'style LoRA by ostris')}
            </a>
            {t(', 0,46 GB. Laden: unter „Modelle“ bei Krea 2 „Zusätze laden“.',
              ', 0.46 GB. To get it: “Download extras” for Krea 2 under “Models”.')}
          </p>
        )}
        {/* LoRA-Bereich: immer sichtbar wie „Modell“ und „Format“ (Nutzer 12.11.2026: „loras auswahl soll besser
            zu sehen sein“); nimmt das Modell keine oder ist keine passende geladen, steht hier ein Hinweis */}
        {(mode === 'image' || mode === 'video') && selected && (
          <div className="lora-section">
            {(selected.lora_bases?.length ?? 0) === 0 ? (
              <>
              <h3>LoRAs</h3>
              <p className="lora-box lora-none hint small">
                {t(`${shortName(selected)} nimmt keine LoRAs.`, `${shortName(selected)} does not take LoRAs.`)}{' '}
                {loraModels.length > 0 ? (
                  <>
                    {t('LoRAs gehen mit ', 'LoRAs work with ')}
                    {loraModels.map((x, i) => (
                      <span key={x.model.id}>
                        {i > 0 && ', '}
                        <button className="link-btn" title={x.model.name}
                          onClick={() => setModelId({ ...modelId, [mode]: x.model.id })}>
                          {shortName(x.model)}
                        </button>
                        {x.count > 0 && t(` (${x.count} geladen)`, ` (${x.count} downloaded)`)}
                      </span>
                    ))}
                    .
                  </>
                ) : loraSuggestion ? (
                  <>
                    {t(`Von deinen Modellen nimmt keines LoRAs; ${shortName(loraSuggestion)} zum Beispiel schon: `,
                      `None of your models takes LoRAs; ${shortName(loraSuggestion)} does, for example: `)}
                    <button className="link-btn" onClick={onShowModels}>
                      {t('unter „Modelle“ laden', 'download it under “Models”')}
                    </button>
                    .
                  </>
                ) : (
                  t('Von deinen Modellen nimmt keines LoRAs.', 'None of your models takes LoRAs.')
                )}
              </p>
              </>
            ) : (
              // Aufklappbar, standardmäßig zu (Nutzer 22.11.2026: „loras "xx available" sollte auch zugeklappt sein,
              // aufklapbar“); die Zeile sagt, wie viele da und aktiv sind
              <details className="lora-picker lora-fold">
              <summary>
                LoRAs{' '}
                <span className={activeLoras.length > 0 ? 'h3-note on' : 'h3-note'}>
                  {activeLoras.length > 0
                    ? t(`${activeLoras.length} von ${loraChoices.length} aktiv`,
                      `${activeLoras.length} of ${loraChoices.length} active`)
                    : loraChoices.length > 0
                      ? t(`${loraChoices.length} verfügbar`, `${loraChoices.length} available`)
                      : t('keine geladen', 'none downloaded')}
                </span>
              </summary>
              <div className="lora-box">
                {loraChoices.length === 0 ? (
                  <p className="hint small">
                    {t(`Für ${shortName(selected)} ist noch keine LoRA geladen`,
                      `No LoRA for ${shortName(selected)} downloaded yet`)}
                    {/* Familie nur nennen, wenn sie mehr sagt als der Modellname (LTX-2.5 nimmt LTX-2/2.3-LoRAs) */}
                    {(() => {
                      const fit = (selected.lora_bases ?? []).map((b) => LORA_BASE_LABEL[b] ?? b)
                        .filter((l) => l !== shortName(selected))
                      return fit.length > 0 ? t(` (passend: ${fit.join(', ')})`, ` (fitting: ${fit.join(', ')})`) : ''
                    })()}
                    {'. '}
                    <button className="link-btn" onClick={onShowModels}>
                      {t('Unter „Modelle“ suchen', 'Search under “Models”')}
                    </button>
                    {t(' oder unten eine eigene Datei hinzufügen.', ' or add your own file below.')}
                  </p>
                ) : (
                  <div className="lora-list">
                    {loraChoices.map((l) => {
                      const pick = loraPicks.find((p) => p.model_id === l.id)
                      return (
                        <div key={l.id} className={pick ? 'lora-row on' : 'lora-row'}>
                          <label title={l.source_url || l.name}>
                            <input type="checkbox" checked={!!pick} onChange={() => pickLora(l)} />
                            <span className="lora-name">{l.name.replace(/^.*\//, '').replace(/\.safetensors$/, '')}</span>
                          </label>
                          {pick && (
                            <>
                              <NumSlider name={t('Stärke', 'Strength')} value={pick.strength} min={0}
                                max={Math.max(2, Math.ceil(l.features?.strength ?? 1))} step={0.05} live
                                reset={l.features?.strength ?? 0.8}
                                onChange={(v) => setLoraStrength(l.id, v)} />
                              {l.trigger && !prompt.includes(l.trigger) && (
                                <button className="btn small ghost" title={l.trigger}
                                  onClick={() => setPrompt((p) => (p.trim() ? `${l.trigger}, ${p}` : l.trigger!))}>
                                  {t('+ Trigger', '+ trigger')}
                                </button>
                              )}
                            </>
                          )}
                        </div>
                      )
                    })}
                  </div>
                )}
                <div className="lora-own">
                  <button className="link-btn" onClick={() => {
                    setLoraUploadOpen((o) => !o)
                    setLoraNote(null)
                  }}>
                    {loraUploadOpen
                      ? t('Eigene LoRA-Datei: schließen', 'Own LoRA file: close')
                      : t('+ Eigene LoRA-Datei hinzufügen', '+ Add your own LoRA file')}
                  </button>
                  {loraUploadOpen && (
                    <LoraUpload compact catalog={models} preferBase={selected?.lora_bases} onDone={loraAdded} />
                  )}
                  {loraNote && <p className="ok-text small">{loraNote}</p>}
                </div>
              </div>
              </details>
            )}
          </div>
        )}
        {/* Die Beschleuniger (MiniMax H3) stehen unter „Feineinstellung“ */}
        {mode === 'video' && recLoras.length > 0 && (
          <details className="lora-picker rec-loras">
            <summary>
              {t(`Empfohlene LoRAs für ${selected?.name.split(' (')[0]}`,
                `Recommended LoRAs for ${selected?.name.split(' (')[0]}`)}{' '}
              <span className="muted small">
                {t(`${recLoras.filter((l) => l.installed).length} von ${recLoras.length} geladen`,
                  `${recLoras.filter((l) => l.installed).length} of ${recLoras.length} downloaded`)}
              </span>
            </summary>
            <p className="hint small">
              {t('Geladene LoRAs erscheinen auch oben in der Auswahl. Trigger-Wörter gehören in den Prompt. '
                  + 'LTX-2.3-LoRAs laufen laut Lightricks meist auch auf LTX-2.5.',
                'Downloaded LoRAs also appear in the list above. Trigger words go into the prompt. '
                  + 'According to Lightricks, LTX-2.3 LoRAs mostly run on LTX-2.5 too.')}
            </p>
            {recLoras.map((l) => {
              const dl = downloads.active[l.id]
              const pick = loraPicks.find((p) => p.model_id === l.id)
              const use = l.features?.use
              const useHint = use === 'start_image' ? t('mit Startbild', 'with a start image')
                : use === 'end_image' ? t('mit Start- und Endbild', 'with a start and end image')
                  : use === 'audio_input' ? t('mit „Ton vorgeben“', 'with “Given sound”')
                    : use === 'motion_speed' ? t('mit Startbild und „Zeitlupe“', 'with a start image and “Slow motion”')
                      : use === 'loop' ? t('mit Startbild und „Schleife“', 'with a start image and “Loop”')
                        : ''
              return (
                <div key={l.id} className="rec-lora">
                  <div className="row-between">
                    <span className="lora-name">{l.name}</span>
                    <span className="muted small">{dec(l.size_gb, 2)} GB · {l.license}</span>
                  </div>
                  <p className="hint small">
                    {l.best_for}
                    {useHint ? ` · ${useHint}` : ''}
                    {l.trigger ? ` · Trigger: ${l.trigger}` : ''}
                    {` · ${t('Stärke', 'strength')} ${dec(l.features?.strength ?? 1, 1)}`}
                  </p>
                  {l.features?.tested && <p className="hint small tested">{l.features.tested}</p>}
                  {l.warning && !(l.license_badge && l.license_confirmed) && <p className="hint small warn">{l.warning}</p>}
                  <div className="row">
                    {l.installed ? (
                      <button className={pick ? 'btn small primary' : 'btn small'}
                        onClick={() => pickLora(l, l.features?.strength ?? 1)}>
                        {pick ? t('✓ aktiv', '✓ active') : t('Aktivieren', 'Activate')}
                      </button>
                    ) : dl ? (
                      <span className="muted small">{dl.stage || t('wartet', 'queued')}</span>
                    ) : (
                      <button className="btn small" onClick={() => downloads.start(l.id).catch((e) => setError(String((e as Error).message ?? e)))}>
                        {t(`Laden (${dec(l.size_gb, 2)} GB)`, `Download (${dec(l.size_gb, 2)} GB)`)}
                      </button>
                    )}
                    {l.source_url && (
                      <a className="small" href={l.source_url} target="_blank" rel="noreferrer">
                        {t('Quelle', 'Source')}
                      </a>
                    )}
                  </div>
                </div>
              )
            })}
          </details>
        )}

        {mode !== '3d' && projects.length > 0 && (
          <label className="gen-target"
            title={t('Verlauf oder der Ordner eines Studio-Projekts: Was du für ein Projekt erzeugst (etwa Start- oder '
              + 'Referenzbilder), liegt dann gleich in seinem Ordner, im Studio wie im Verlauf.',
              'History or the folder of a Studio project: what you make for a project (start or reference images, '
              + 'say) goes straight into its folder, in the Studio and in the history.')}>
            <span>{t('Ablegen in', 'Save to')}</span>
            <select value={projectId} onPointerDown={refreshProjects} onChange={(e) => chooseProject(e.target.value)}>
              <option value="">{t('Verlauf', 'History')}</option>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>{t('Studio-Projekt', 'Studio project')}: {p.name}</option>
              ))}
            </select>
          </label>
        )}
        {(mode === 'image' || mode === 'video') && projectLooks.length > 0 && (
          <div className="gen-looks" title={t('LoRAs, die in den Szenen dieses Projekts von selbst gelten. Hier mit einem Klick dazunehmen, damit Bild oder Clip zum Projekt passt.',
            'LoRAs that are used in this project\'s scenes by default. Add them here with one click so the picture or clip matches the project.')}>
            <span>{t('Aussehen des Projekts', 'Look of the project')}</span>
            <div className="flow-row">
              {projectLooks.map(({ ref, model: m }) => {
                const on = loraPicks.some((x) => x.model_id === m.id)
                return (
                  <button key={m.id} type="button" className={`sf-toggle${on ? ' on' : ''}`} aria-pressed={on} onClick={() => pickLora(m, ref.strength)}>
                    {loraShort(m.name)}
                  </button>
                )
              })}
            </div>
          </div>
        )}

        {mode === 'image' && (
          <>
            {/* Format und Anzahl stehen als Chips über dem Knopf (Konzept „NVAI im Fluss“, Bildschirm B) */}
            {/* Beim Erweitern gehen weder Figuren noch Referenzen mit: Auswahl versteckt, nicht vergessen */}
            <div hidden={extending}>
              <CastPicker projectId={projectId} picks={castPicks[projectId] ?? NO_PICKS} modelId={modelId.image || null} models={models}
                onPicks={(change) => setCastPicks((all) => ({ ...all, [projectId]: change(all[projectId] ?? NO_PICKS) }))}
                onPickModel={(id) => setModelId((m) => ({ ...m, image: id }))}
                maxRefs={noRefs && !filling ? maxRefs : refRoom} offset={refOffset} fill={filling} refName={refName}
                onChange={(refs) => setCastFound(refs ? { project: projectId, refs } : null)} onFormat={setProjectFormat}
                onInsert={(text) => setPrompt((cur) => (cur.includes(text) ? cur : `${text}\n${cur}`.trim()))} />
            </div>

            {maxRefs > 0 && !extending && refPicker()}

            {personSection()}

            {(!!feat?.upsampler || canHires || canRework || canOutpaint || canFill || !!structModel) && (
              <h3>{t('Zusätze', 'Extras')}</h3>
            )}
            {feat?.upsampler && (
              <label className="check" title={t(
                'Der mitgelieferte Upsampler schreibt aus dem Prompt die lange Bildbeschreibung, auf die das Modell '
                  + 'trainiert ist. Abschalten, wenn der Prompt schon eine volle Beschreibung ist oder Bauweise, Anzahl '
                  + 'und Blickrichtung genau stimmen müssen: Bei FLUX 3 kam mit Ausbauer in 4 von 6 Bildern eine zweite '
                  + 'Angelschnur dazu, ohne in 0 von 2.',
                'The bundled upsampler turns the prompt into the long image description the model was trained on. '
                  + 'Switch it off if the prompt already is a full description or construction, counts and gaze have '
                  + 'to be exact: with FLUX 3 a second fishing line appeared in 4 of 6 images with the upsampler, in 0 '
                  + 'of 2 without.')}>
                <input type="checkbox" checked={upsample} onChange={(e) => setUpsample(e.target.checked)} />
                {/* Ein Textblock statt Text + span: sonst quetscht Flex die Beschriftung schmal. */}
                <span>
                  {t('Prompt ausbauen lassen', 'Expand the prompt')}{' '}
                  <span className="muted small">
                    {t('— aus für genaue Bauweise, Anzahl und Blickrichtung', '— off for exact construction, counts and gaze')}
                  </span>
                </span>
              </label>
            )}

            {canHires && (
              <label className="check">
                <input type="checkbox" checked={hires} onChange={(e) => setHires(e.target.checked)} />
                <span>
                  {t('Zweiter Durchgang', 'Second pass')}{' '}
                  <span className="muted small">
                    {t(
                      '— rechnet Hände, Gesichter und feine Technik nach. Dauert etwa die Hälfte länger.',
                      '— re-renders hands, faces and fine technical detail. Takes about 50 % longer.',
                    )}
                  </span>
                </span>
              </label>
            )}
            {canHires && hires && (
              <div className="row">
                <label>
                  {t('Vergrößerung', 'Upscale')}
                  <input type="number" min={1.05} max={2} step={0.05} value={hiresScale}
                    onChange={(e) => setHiresScale(Number(e.target.value))} />
                </label>
                <label>
                  {t('Stärke', 'Strength')}
                  <input type="number" min={0.1} max={1} step={0.05} value={hiresDenoise}
                    onChange={(e) => setHiresDenoise(Number(e.target.value))} />
                </label>
              </div>
            )}

            {canRework && (
              <label className="check">
                <input type="checkbox" checked={reworking}
                  onChange={(e) => { setUseSource(e.target.checked); setOutpaintOn(false); setFillOn(false); setStructOn(false) }} />
                <span>
                  {t('Vorhandenes Bild überarbeiten', 'Rework an existing image')}{' '}
                  <span className="muted small">
                    {t('— statt neu zu würfeln.', '— instead of rolling a new one.')}
                  </span>
                </span>
              </label>
            )}
            {/* Erweitern als eigener Haken (Nutzer 22.11.2026: „die steuerungselemente sollten nicht zu sehen sein
                solange ich nicht den checkbox für extend image ausgewählt habe“): Bildauswahl und Rand erst danach */}
            {canOutpaint && (
              <label className="check">
                <input type="checkbox" checked={extending}
                  onChange={(e) => { setUseSource(e.target.checked); setOutpaintOn(e.target.checked); setFillOn(false); setStructOn(false) }} />
                <span>
                  {t('Bild erweitern (Outpainting)', 'Extend an image (outpainting)')}{' '}
                  <span className="muted small">
                    {t('— über den Rand hinaus, ein Prompt ist nicht nötig.', '— beyond its edges, no prompt needed.')}
                  </span>
                </span>
              </label>
            )}
            {canFill && (
              <label className="check">
                <input type="checkbox" checked={filling}
                  onChange={(e) => { setUseSource(e.target.checked); setFillOn(e.target.checked); setOutpaintOn(false); setStructOn(false) }} />
                <span>
                  {t('Fläche füllen (Rechteck)', 'Fill an area (rectangle)')}{' '}
                  <span className="muted small">
                    {t('— nur im markierten Bereich neu malen, etwa eine falsche Person ersetzen.',
                      '— paint anew only inside the marked area, for example to replace a wrong person.')}
                  </span>
                </span>
              </label>
            )}
            {structModel && (
              <label className="check">
                <input type="checkbox" checked={structuring} onChange={(e) => toggleStructure(e.target.checked)} />
                <span>
                  {t('Aufbau nach Vorlage', 'Structure from a template')}{' '}
                  <span className="muted small">
                    {t('— Skizze, Haltung oder Foto bestimmt, wo was steht.', '— a sketch, a pose or a photo sets where things are.')}
                    {!feat?.controlnet && ` ${t(`Wechselt zu ${structModel.name}.`, `Switches to ${structModel.name}.`)}`}
                  </span>
                </span>
              </label>
            )}
            {structuring && (
              <>
                {!structFits && structModel.installed && (
                  <p className="hint small">
                    {t(`${selected?.name ?? 'Dieses Modell'} nimmt keine Vorlage. `, `${selected?.name ?? 'This model'} takes no template. `)}
                    <button type="button" className="link-btn" onClick={() => chooseModel(structModel.id)}>
                      {t(`${structModel.name} nehmen`, `Use ${structModel.name}`)}
                    </button>
                  </p>
                )}
                <StructureNeeds models={models} model={structModel} mode={structMode} downloads={downloads} onShowModels={onShowModels} />
                <StructureFields chosen={!!structUrl} mode={structMode} strength={structStrength} onMode={setStructMode} onStrength={(v) => setStructOwn(v === structureStrength(structMode) ? null : v)}
                  picker={(
                    <>
                      {imageGrid(structId, setStructId)}
                      <button type="button" className="btn small ghost full" onClick={() => pickFile('structure')}>{t('Bild hochladen', 'Upload image')}</button>
                    </>
                  )} />
                {structUrl && (
                  <p className="hint small">
                    {t('Die Vorlage gibt nur den Aufbau vor: Beschreib im Prompt genau, was zu sehen sein soll. Sie wird ganz in das gewählte Format gelegt.',
                      'The template only sets the structure: describe exactly what should be seen in the prompt. It is placed whole into the chosen format.')}
                  </p>
                )}
              </>
            )}
            {(reworking || extending || filling) && (
              <>
                {sourcePicker(false)}
                {filling ? (
                  <div className="fill-area">
                    {sourceUrl ? <FillRects src={sourceUrl} fill={fill} onFill={setFill} />
                      : <p className="hint small">{t('Erst oben ein Ausgangsbild wählen.', 'First choose a source image above.')}</p>}
                    <p className="hint small">
                      {fillByRef
                        ? t('Eine Person oder ein Fahrzeug aus einer Karte: oben bei „Figuren aus dem Projekt“ anklicken, sie geht '
                          + 'als weiteres Referenzbild mit.',
                          'A person or a vehicle from a card: click it above under “Characters from the project”, it goes along '
                          + 'as another reference image.')
                        : t('Dieses Modell füllt über die Maske. Am nahtlosesten und mit Figur aus einer Karte füllt FLUX 3.',
                          'This model fills through the mask. FLUX 3 fills most seamlessly and can take a character from a card.')}
                    </p>
                  </div>
                ) : extending ? (
                  <div className="outpaint">
                    <div className="row">
                      {([
                        ['left', t('Links', 'Left')],
                        ['top', t('Oben', 'Top')],
                        ['right', t('Rechts', 'Right')],
                        ['bottom', t('Unten', 'Bottom')],
                      ] as const).map(([side, label]) => (
                        <label key={side}>
                          {label}
                          <input type="number" min={0} max={1024} step={64} value={pad[side]}
                            onChange={(e) => setPad((p) => ({
                              ...p, [side]: Math.max(0, Math.min(1024, Number(e.target.value) || 0)),
                            }))} />
                        </label>
                      ))}
                    </div>
                    <div className="outpaint-presets">
                      <button className="btn small ghost" onClick={() => padPreset(256, 0, 256, 0)}>
                        {t('↔ breiter', '↔ wider')}
                      </button>
                      <button className="btn small ghost" onClick={() => padPreset(0, 256, 0, 256)}>
                        {t('↕ höher', '↕ taller')}
                      </button>
                      <button className="btn small ghost" onClick={() => padPreset(0, 0, 0, 384)}>
                        {t('↓ nach unten', '↓ downwards')}
                      </button>
                      <button className="btn small ghost" onClick={() => padPreset(128, 128, 128, 128)}>
                        {t('rundum', 'all around')}
                      </button>
                    </div>
                    <p className="hint small">
                      {srcDims && padTo && (
                        <>{srcDims.w} × {srcDims.h} → <b>{padTo.w} × {padTo.h}</b>
                          {(padTo.w > 2560 || padTo.h > 2560) && (
                            <span className="warn-text"> {t('(zu groß, höchstens 2560)', '(too large, at most 2560)')}</span>
                          )}
                          {' · '}</>
                      )}
                      {t(
                        'Das Bild bleibt, nur der neue Rand wird gemalt. Ein Prompt ist freiwillig; wenn, beschreibt er das ganze erweiterte Bild.',
                        'The image stays; only the new border is painted. A prompt is optional; if given, it describes the whole extended picture.',
                      )}
                      {!outpaintByRef && (
                        <span className="warn-text">
                          {t(
                            ' Dieses Modell malt den Rand oft als eigene Szene an; nahtloser wird es mit FLUX 3.',
                            ' This model often paints the border as a separate scene; FLUX 3 gives seamless transitions.',
                          )}
                        </span>
                      )}
                    </p>
                  </div>
                ) : !canImg2img ? (
                  <p className="hint small">
                    {t(`Im Prompt sagen, was sich ändert und was bleibt, etwa „replace the red hat with a blue cap, keep everything else unchanged“. Dieses Bild heißt dort „${refName(0)}“, weitere Referenzbilder folgen ab „${refName(1)}“.`,
                      `Say in the prompt what changes and what stays, for example “replace the red hat with a blue cap, keep everything else unchanged”. There this image is “${refName(0)}”; more reference images follow from “${refName(1)}”.`)}
                  </p>
                ) : (
                  <>
                    <div className="row">
                      <label>
                        {t('Änderungsgrad', 'Denoise')}
                        <input type="number" min={0.1} max={1} step={0.05} value={denoise}
                          onChange={(e) => setDenoise(Number(e.target.value))} />
                      </label>
                    </div>
                    <p className="hint small">
                      {t(
                        '0,3 behutsam · 0,5 deutlich · 1,0 verwirft die Vorlage',
                        '0.3 gentle · 0.5 noticeable · 1.0 discards the source',
                      )}
                    </p>
                  </>
                )}
              </>
            )}
          </>
        )}

        {/* Video und Ton: Format, Länge und Qualität stehen als Chips über dem Knopf, Layout-Video und Verlängern
            als Weg, Ton vorgeben, Zeitlupe und Multishot unter „Zusätze“, Bildrate und verlustfreie Kopie unter
            „Feineinstellung“ (Konzept „NVAI im Fluss“, Bildschirm B) */}

        {mode === '3d' && (
          <>
            <h3>{t('Mesh', 'Mesh')}</h3>
            <div className="row">
              <label>
                {t('Max. Faces', 'Max faces')}
                <input value={faces} onChange={(e) => setFaces(e.target.value)}
                  placeholder={isTextured ? '100000' : t('alle', 'all')} inputMode="numeric" />
              </label>
              {isTextured && (
                <label>
                  {t('Textur', 'Texture')}
                  <select value={textureSize} onChange={(e) => setTextureSize(Number(e.target.value))}>
                    <option value={1024}>1024²</option>
                    <option value={2048}>2048²</option>
                    <option value={4096}>4096²</option>
                  </select>
                </label>
              )}
            </div>
            {isTextured && (
              <p className="hint small">
                {t(
                  'Erzeugt PBR-Texturen (Albedo, Normal, Roughness/Metallic) bei 512³ Voxeln.',
                  'Creates PBR textures (albedo, normal, roughness/metallic) at 512³ voxels.',
                )}
              </p>
            )}

            <h3>{t('Freistellen', 'Background removal')}</h3>
            {/* BiRefNet hat nur der TRELLIS.2-Worker; TripoSG stellt immer per Randfarben-Füllung frei */}
            <select value={!isTextured && bgMode === 'birefnet' ? 'flood' : bgMode}
              onChange={(e) => setBgMode(e.target.value as typeof bgMode)}>
              {isTextured && (
                <option value="birefnet">
                  {t('BiRefNet — sauberste Kanten (empfohlen)', 'BiRefNet — cleanest edges (recommended)')}
                </option>
              )}
              <option value="flood">
                {t(
                  'Randfarben-Füllung — schnell, nur bei ruhigem Hintergrund',
                  'Edge color fill — fast, only for plain backgrounds',
                )}
              </option>
              <option value="alpha">
                {t('Bild bringt Alphakanal mit', 'Image has its own alpha channel')}
              </option>
            </select>
            <p className="hint small">
              {t(
                'Bleibt Hintergrund stehen, baut das Modell ihn als Geometrie mit — daher '
                  + 'die typischen Striche und Bodenplatten.',
                'Any background left in the image gets built into the geometry — hence '
                  + 'the typical stray strokes and ground plates.',
              )}
            </p>

            {isTextured && (
              <label className="check">
                <input type="checkbox" checked={cleanSpecks}
                  onChange={(e) => setCleanSpecks(e.target.checked)} />
                {t(
                  'Lose Fragmente entfernen (freischwebende Striche)',
                  'Remove loose fragments (floating strokes)',
                )}
              </label>
            )}
            <label className="check">
              <input type="checkbox" checked={projectFront}
                onChange={(e) => setProjectFront(e.target.checked)} />
              <span>
                {t('Vorderseite aus dem Bild übernehmen', 'Take the front from the image')}{' '}
                <span className="muted small">
                  {isTextured
                    ? t('— legt das Quellbild auf die sichtbare Vorderseite, damit Schrift und Aufkleber lesbar '
                        + 'bleiben; der Rest behält die Textur von TRELLIS.2.',
                      '— puts the source image onto the visible front so lettering and stickers stay readable; '
                        + 'the rest keeps the TRELLIS.2 texture.')
                    : t('— legt das Quellbild auf die sichtbare Vorderseite, damit Schrift und Aufkleber lesbar '
                        + 'bleiben; der Rest bekommt Farben aus dem Bild.',
                      '— puts the source image onto the visible front so lettering and stickers stay readable; '
                        + 'the rest gets colors from the image.')}
                </span>
              </span>
            </label>
          </>
        )}

        {/* Schritte, Seed, Sampler, Bildrate … unter einer Klappe (Konzept: „nur nicht mehr im Weg“) */}
        {fineSettings()}

        {/* Nur, wenn gerade ein anderes Modell den Grafikspeicher belegt (dieselbe Angabe wie oben in der Leiste); liegt
            genau dieses schon dort, gibt es nichts zu leeren */}
        {selected && selected.vram_gb > 13
          && (health?.vram_loaded ?? []).some((l) => l.model !== selected.name) && (
          <p className="hint warn">
            {t(
              `${selected.vram_gb} GB VRAM: eng auf 16 GB. Vorher „VRAM leeren“ drücken.`,
              `${selected.vram_gb} GB VRAM: tight on 16 GB. Press “Free VRAM” first.`,
            )}
          </p>
        )}

        {/* Klebt unten an der linken Spalte: Knopf ohne Scrollen erreichbar, auch wenn Erweitern, Referenzen oder die
            Video-Teile aufgeklappt sind (Nutzer 22.11.2026: „kann nicht nach unten scrollen um es zu bestätigen“). Seit
            dem Konzept „NVAI im Fluss“ (Bildschirm B) darüber die Chips mit Modell, Format, Länge und Qualität und, wenn
            ein Modell fehlt, „Laden“ an Ort und Stelle; der Knopf nennt Aktion und Zeit. */}
        <div className="gen-submit">
          {chipRow()}
          {sizeCaution()}
          {need && blocking && (
            <p className="hint warn small">{t(`Erst ${need.name} laden (oben, Schritt 1).`, `Download ${need.name} first (above, step 1).`)}</p>
          )}
          {need && !blocking && (
            <ModelNeed model={need} why={NEED_WHY[mode]} downloads={downloads}
              alternative={wantModel ? selected ?? null : null}
              onUseAlternative={() => setWant((w) => ({ ...w, [mode]: undefined }))}
              onShowModels={onShowModels} />
          )}
          {recMissing && selected && (
            <ModelNeed model={recMissing} why={NEED_WHY[mode]} downloads={recDownloads} compact
              alternative={selected} onUseAlternative={dismissRec} onShowModels={onShowModels} />
          )}
          {!need && noModel && !meshHint && !modelsLoading && nothingHere && mode !== '3d' && (
            <p className="hint warn small">{nothingWhy}</p>
          )}
          {!need && noModel && !meshHint && !modelsLoading && !nothingHere && (mode !== 'restore' || restoreEdits) && (
            <p className="hint warn small">
              {mode === 'restore'
                ? t('Schäden entfernen und Einfärben brauchen FLUX 3 Image Klein:', 'Removing damage and colorizing need FLUX 3 Image Klein:')
                : t(`Kein ${modeLabel}-Modell installiert:`, `No ${modeLabel} model installed:`)}{' '}
              <button className="link-btn" onClick={onShowModels}>{t('unter „Modelle“ laden', 'download it under “Models”')}</button>
            </p>
          )}
          <button className="btn primary flow-big" onClick={generate}
            disabled={blocked}
            title={[sourceText(mainEst), mode !== '3d' ? t('Strg+Enter', 'Ctrl+Enter') : ''].filter(Boolean).join(' · ') || undefined}>
            <span>{busy ? t('Läuft …', 'Running …') : actionLabel}</span>
            {busy && jobId
              ? <RunningEta jobId={jobId} expected={run?.id === jobId ? run.expected : null} />
              : <span className="flow-eta">{fmtEta(totalSeconds(mainEst))}</span>}
          </button>
          {blockedHint && <p className="hint warn small">{blockedHint}</p>}
          {emptyHint && !need && !noModel && <p className="hint small">{emptyHint}</p>}
        </div>
      </section>

      {splitter}

      <section className="panel output" ref={outputRef}>
        {/* Konzept „NVAI im Fluss“, Bildschirm C: Phasen mit Restzeit statt „generiert · 2 %“ */}
        {viewActive && viewId && (
          <div className="gen-run">
            <div className="gen-run-head">
              <span className="flow-label">{run?.id === viewId ? run.title : t('Auftrag', 'Job')}</span>
              <button className="btn small ghost danger-text" onClick={cancelView}>
                {t('Abbrechen', 'Cancel')}
              </button>
            </div>
            <JobPhases jobId={viewId}
              modelName={run?.id === viewId ? run.modelName : undefined}
              modelGb={run?.id === viewId ? run.modelGb : undefined}
              expected={run?.id === viewId ? run.expected : null}
              next={run?.id === viewId ? run.next : undefined} />
          </div>
        )}

        {error && <div className="error"><ErrorText text={error} /></div>}

        {results.length > 0 ? (
          <div className="gen-result" ref={resultRef}>
            {resultHead()}
            <div className={results[0].kind === 'image' ? 'grid' : 'stack'}>
              {results.map((a) => {
                const isPicked = results.length > 1 && picked?.id === a.id
                return (
                  <figure key={a.id} className={isPicked ? 'card result picked' : 'card result'}>
                    {a.kind === 'image' ? (
                      <div className="result-open" role="button" tabIndex={0} title={t('Groß ansehen', 'View large')}
                        onClick={() => setPreview(imageResults.indexOf(a))}
                        onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), setPreview(imageResults.indexOf(a)))}>
                        <AssetView asset={a} />
                      </div>
                    ) : (
                      <AssetView asset={a} />
                    )}
                    <figcaption className="muted small">
                      <OutputBadge model={models.find((m) => m.id === a.model_id && m.output_badge)
                        ?? models.find((m) => m.id === a.meta?.badge_model)} />{' '}
                      {resultSeeds.length > 1 && a.meta.seed != null && <><SeedCopy seed={a.meta.seed} />{' · '}</>}
                      <a href={a.url} download>{t('Download', 'Download')}</a>
                      {/* Mehrere Bilder: Mit welchem es weitergeht, wählt man hier (Vorgabe das erste) */}
                      {typeof a.meta.rank === 'number' && (
                        <span className={a.meta.words_ok === false ? 'warn-text' : ''}>
                          {' · '}{t(`Take ${a.meta.rank}`, `Take ${a.meta.rank}`)}
                          {typeof a.meta.similarity === 'number'
                            && t(` · Stimme ${decimal(a.meta.similarity)}`, ` · voice ${decimal(a.meta.similarity)}`)}
                          {a.meta.words_ok === true && t(' · Wörter ✓', ' · words ✓')}
                          {a.meta.words_ok === false && t(` · gehört: „${String(a.meta.heard ?? '')}“`,
                            ` · heard: “${String(a.meta.heard ?? '')}”`)}{' '}
                        </span>
                      )}
                      {/* Seit 1.9.10: Die Karte konnte einen Schritt nicht rechnen, der Worker hat auf dem Prozessor beendet */}
                      {a.meta.computed_on === 'cpu' && (
                        <span title={t(`Gleiches Modell, nur langsamer. Die Grafikkarte meldete: ${String(a.meta.computed_on_reason ?? '')}`,
                          `Same model, just slower. The graphics card reported: ${String(a.meta.computed_on_reason ?? '')}`)}>
                          {t('· auf dem Prozessor gerechnet', '· computed on the processor')}{' '}
                        </span>
                      )}
                      {results.length > 1 && (a.kind === 'image' || !!a.meta?.speech) && (
                        <button type="button" className={isPicked ? 'btn small primary gen-pick-btn' : 'btn small ghost gen-pick-btn'}
                          aria-pressed={isPicked} onClick={() => {
                            setPickedId(a.id)
                            setNextNeed(null)
                          }}>
                          {isPicked ? t('✓ weiter damit', '✓ continue with this') : t('weiter damit', 'continue with this')}
                        </button>
                      )}
                      {typeof a.meta.caption === 'string' && (
                        <details className="caption">
                          <summary>{t('Beschreibung vom Upsampler', 'Description from the upsampler')}</summary>
                          <p>{a.meta.caption}</p>
                        </details>
                      )}
                    </figcaption>
                  </figure>
                )
              })}
            </div>
            {/* Jedes Ergebnis führt weiter: die naheliegenden nächsten Schritte mit Modell und Zeit */}
            <NextSteps heading={nextHeading} steps={nextSteps}>
              {picked && picked.kind === 'video' && printFor === picked.id && (
                <PrintRestorePanel images={sourceImages} refId={printRef} onRef={(id) => { printOwn.current = true; setPrintRef(id) }}
                  maskId={printMask} onMask={setPrintMask} onUpload={addSource} busy={busy}
                  video={printVideoOf(picked)} boxes={printBoxes} onBoxes={setPrintBoxes}
                  shots={printInfoOf(picked)?.shots ?? []} result={printInfoOf(picked)}
                  replace={printReplace} onReplace={setPrintReplace} soften={printSoften} onSoften={setPrintSoften}
                  onRun={() => {
                    const plan: Plan = { kind: 'text_restore', params: { asset_id: picked.id, reference_asset_id: printRef,
                      mask_asset_id: printMask, project_id: projectId || null,
                      search_boxes: Object.keys(printBoxes).length ? printBoxes : null, soften: printSoften,
                      replace: printReplace } }
                    setPrintFor(null)
                    void runNext(plan, 'video', t('Produktdruck wiederherstellen', 'Restore product print'), undefined, -1)
                  }} />
              )}
              {picked && picked.kind === 'video' && editFor === picked.id && (
                <VideoEditPanel assetId={picked.id} models={models} images={sourceImages}
                  videos={[...videoAssets, ...layoutUploads].filter((a) => a.id !== picked.id)} personId={editPerson}
                  onPerson={setEditPerson} busy={busy} onShowModels={onShowModels}
                  initial={editDrafts[picked.id]} onDraft={(d) => setEditDrafts((all) => ({ ...all, [picked.id]: d }))}
                  onRun={(c) => {
                    const plan: Plan = { kind: 'video_edit', params: { asset_id: picked.id, ...c,
                      project_id: projectId || null } }
                    setEditFor(null)
                    void runNext(plan, 'video', t('Im Video tauschen', 'Swap in the video'), videoEditModel(models), -1)
                  }} />
              )}
              {picked && facePlan && faceFor?.id === picked.id && (
                <div className="print-panel gen-face">
                  <FaceChoice people={facePeople.length > 1 ? facePeople : []} who={faceFor.who} onWho={(who) => setFaceFor({ ...faceFor, who })}
                    left={faceFor.left} onLeft={(left) => setFaceFor({ ...faceFor, left })} />
                  <button type="button" className="btn small primary" disabled={busy || !faceFor.who || (facePeople.length > 1 && faceFor.left === null)}
                    onClick={() => runFace({ reference_asset_id: faceFor.who, face_from_left: faceFor.left })}>
                    {t('Gesicht nachrechnen', 'Recompute face')} {nextEta(8)}</button>
                </div>
              )}
              {nextNeed && (
                <ModelNeed model={models.find((m) => m.id === nextNeed.model.id) ?? nextNeed.model}
                  why={NEXT_WHY[nextNeed.step]} downloads={downloads}
                  alternative={nextNeed.alternative ?? null}
                  onUseAlternative={nextNeed.alt ? () => {
                    const go = nextNeed.alt
                    setNextNeed(null)
                    go?.()
                  } : undefined}
                  onShowModels={onShowModels} />
              )}
              {studioNote && <p className="ok-text small gen-studio-note">{studioNote}</p>}
            </NextSteps>
          </div>
        ) : (
          !viewActive && <div className="placeholder">{t('Ergebnisse erscheinen hier.', 'Results appear here.')}</div>
        )}
        {preview !== null && imageResults[preview] && (
          <Lightbox assets={imageResults} index={preview} onIndex={setPreview} onClose={() => setPreview(null)} />
        )}
      </section>
    </div>
    </>
  )
}
