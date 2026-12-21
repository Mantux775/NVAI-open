// Eigenschaften der Auswahl: Szene (Prompt, Modell, Startbild, Länge, Anschluss, Takes), Clip (In/Out, Geschwindigkeit,
// Lautstärke, Übergang), Übergang (Art, Dauer), Marker (Art, Auftrag, Angaben je Art) oder Material (Angaben, Einfügen,
// Löschen); mehrere Objekte zeigen, was für alle gilt; ohne Auswahl das Projekt (Format, Bildrate). Eingaben gelten
// beim Verlassen des Feldes oder mit Enter; jede Änderung am Projekt ist ein Befehl und lässt sich rückgängig machen.

import { Fragment, useEffect, useRef, useState, type DragEvent as RDragEvent } from 'react'
import {
  api,
  fileUrl,
  LORA_BASE_LABEL,
  SPEECH_LANGUAGES,
  SPEECH_EXPRESSION,
  TPS,
  type Asset,
  type ModelInfo,
  type StudioCharacter,
  type StudioClip,
  type StudioLane,
  type StudioMarker,
  type StudioMarkerKind,
  type StudioProject,
  type StudioScene,
  type StudioTransitionKind,
  type ExpandTarget,
  type AssetFolder,
} from '../api'
import { ModelTip, type RecommendationMode } from '../components/Recommendations'
import { VideoStill } from '../components/VideoStill'
import {
  LabelRect, PrintOptions, PrintResult, PrintTips, SearchBoxes, printMissing,
  type PrintBoxes, type PrintInfo, type PrintReplace, type PrintVideo,
} from '../components/PrintRestore'
import { OutputBadge, licenseBlocked } from '../components/LicenseBadge'
import { totalSeconds } from '../flow/estimate'
import { useSceneEstimate, useStartImageEstimate } from '../flow/studio/estimates'
import {
  missingModel, modelKindOf, sceneModel, sceneNum, sceneRef, sceneState, spokenInVideo, usesDfr, wayChange, wayOf,
  withSources,
  type FlowCtx, type SceneFlow, type Way,
} from '../flow/studio/logic'
import { ModelLine, SceneFoot, SceneHead, SceneTakes, SceneToggles, StateNote, WaySeg } from '../flow/studio/SceneFocus'
import { fmtEta } from '../flow/time'
import { t } from '../i18n'
import { assetFacts, assetLabel, mediaKind } from './Bin'
import { SCALE_MAX, SCALE_MIN, clipEnd, clipLength, clipScaleAt, clipSpeed, decimal, frameTicks, keyTime, mediaAt, sec, snapFrame, tracksOf, trackOrHighest } from './time'
import { ASSET_MIME, selIds, TRANSITION_LABEL, type Selection } from './Timelines'
import { startImageUse } from '../videoStart'
import { Section } from './Section'
import { SceneCast, sceneCastSummary } from './SceneCast'
import { bestStart } from './faces'
import { useViewerKeys } from './viewerKeys'
import { CharacterSheetMaker } from '../components/CharacterSheetMaker'
import { VideoStillsMaker } from '../components/VideoStillsMaker'
import { BlockingGuide, takesBlocking } from '../components/BlockingGuide'
import { VideoEditPanel } from '../components/VideoEdit'
import { TextProps } from './TextProps'
import { SongPanel, SongSyncBox } from './Song'
import { TranscribeBox, transcribeSummary } from './Transcribe'

interface Props {
  project: StudioProject
  selection: Selection
  models: ModelInfo[]
  /** aktive Modelle je Art (GET /api/health), für „aktives Modell (Name)“ */
  active?: Partial<Record<string, string | null>>
  onCommand: (command: string, params: Record<string, unknown>) => Promise<any>
  onGenerate: (sceneIds: string[]) => void
  onSelect: (s: Selection) => void
  /** angeklicktes Material (Auswahl „asset“) */
  asset: Asset | null
  playhead: number
  onDeleteAsset: (a: Asset) => Promise<void>
  /** Geschwindigkeit setzen; fragt nach, wenn der längere Clip an den nächsten stößt */
  onSpeed: (c: StudioClip, speed: number) => void
  /** Abspielkopf setzen (Springen zwischen Keyframes) */
  onPlayhead: (t: number) => void
  /** Reiter „Modelle“ öffnen, wenn ein Modell fehlt */
  onShowModels?: () => void
  /** Generieren → Charakterblätter mit diesem Projekt öffnen, auf Wunsch bei einer Karte (seit 1.9.1) */
  onOpenCast?: (cardId?: string) => void
  /** Konzept „NVAI im Fluss“, Bildschirm E (seit 0.5.42): Startbild-Aufträge, Fortschritt, Downloads und „In den Schnitt“
   *  vom Studio, damit der Zustand oben in der Szene stimmt */
  flow?: SceneFlow
}

/** Formate für bestehende Projekte (neue beginnen mit 1920 × 1080) */
export const FORMATS: { label: string; w: number; h: number }[] = [
  { label: t('Querformat 1920 × 1080 (YouTube)', 'Landscape 1920 × 1080 (YouTube)'), w: 1920, h: 1080 },
  { label: t('Hochformat 1080 × 1920 (Shorts)', 'Portrait 1080 × 1920 (Shorts)'), w: 1080, h: 1920 },
  { label: t('Querformat 1280 × 720', 'Landscape 1280 × 720'), w: 1280, h: 720 },
  { label: t('4K 3840 × 2160', '4K 3840 × 2160'), w: 3840, h: 2160 },
]
const FRAME_RATES = [24, 25, 30, 50, 60]

export const LANE_LABEL: Record<StudioLane, string> = {
  video: t('Bild/Video', 'Picture'),
  voice: t('Sprecher', 'Voice'),
  music: t('Musik', 'Music'),
  sfx: t('Klang', 'Sound'),
}

export const MARKER_LABEL: Record<StudioMarkerKind, string> = {
  place: t('Platzieren', 'Place'),
  transition: t('Übergang', 'Transition'),
  chain: t('Anschluss', 'Chain'),
  audio: t('Ton ab hier', 'Audio from here'),
  ai: t('KI-Auftrag', 'AI task'),
  note: t('Notiz', 'Note'),
}

const MARKER_HINT: Record<StudioMarkerKind, string> = {
  place: t('Beim Übernehmen kommt die gewählte Szene an diese Stelle, auf die gewählte Spur (V2 liegt über V1).',
    'On conform, the chosen scene goes here, on the chosen track (V2 is above V1).'),
  transition: t('Der Videoclip, der hier beginnt, bekommt diesen Übergang: sofort, wenn er schon im Schnitt liegt, sonst beim Übernehmen. Wandert der Marker, wandert der Übergang mit.',
    'The video clip that starts here gets this transition: right away if it is already in the edit, otherwise on conform. Move the marker and the transition moves along.'),
  chain: t('Beim Erzeugen setzt die Videoszene an dieser Stelle die Szene davor fort: mit LTX-2.5 beginnt sie mit deren '
    + 'letzter Sekunde, und „Übernehmen“ blendet über diese Sekunde über (Latent-Kette, ohne Sprung an der Naht); sonst mit '
    + 'deren letztem Bild.',
    'On generate, the video scene starting here continues the scene before it: with LTX-2.5 it begins with that scene’s '
    + 'last second, and “Conform” crossfades over that second (latent chain, no jump at the seam); otherwise with its last '
    + 'frame.'),
  audio: t('Beim Übernehmen beginnt die gewählte Ton-Szene (Musik, Sprecher, Klang) an dieser Stelle.',
    'On conform, the chosen audio scene (music, voice, sound) starts here.'),
  ai: t('Ein Auftrag für Claude: Es liest ihn per MCP, arbeitet ihn ab und hakt ihn ab.',
    'A task for Claude: it reads it through MCP, carries it out and ticks it off.'),
  note: t('Nur eine Notiz, ohne Wirkung.', 'Just a note, no effect.'),
}

/** Textfeld, das beim Verlassen oder mit Enter übernimmt. */
function sceneName(p: StudioProject, id?: string | null): string {
  const s = p.scenes.find((x) => x.id === id)
  return s ? s.title || s.prompt.slice(0, 40) || s.id : '?'
}

function Field({ label, value, onCommit, area = false, rows = 4, placeholder, prompt = false }: {
  label: string
  value: string
  onCommit: (v: string) => void
  area?: boolean
  rows?: number
  placeholder?: string
  /** Prompt-Feld: etwas höher (st-prompt) */
  prompt?: boolean
}) {
  const [v, setV] = useState(value)
  // Zuletzt abgeschickter Text: verhindert, dass Verlassen und Verschwinden ihn doppelt schicken, solange die Antwort
  // aussteht. Kommt ein neuer Stand (Antwort, Rückgängig, Änderung per MCP), gilt er nicht mehr: Vorher ließ sich nach
  // Strg+Z derselbe Text nicht noch einmal speichern
  const committed = useRef<string | null>(null)
  useEffect(() => {
    setV(value)
    committed.current = null
  }, [value])
  const commit = () => {
    if (v !== value && v !== committed.current) {
      committed.current = v
      onCommit(v)
    }
  }
  // Verschwindet das Feld, bevor es den Fokus verliert (anderes Objekt angeklickt), den getippten Wert noch an sein
  // eigenes Objekt geben; sonst landete er im neu gewählten oder ging verloren
  const latest = useRef({ v, value, onCommit })
  latest.current = { v, value, onCommit }
  useEffect(() => () => {
    const { v: cur, value: orig, onCommit: commitTo } = latest.current
    if (cur !== orig && cur !== committed.current) commitTo(cur)
  }, [])
  return (
    <label className="st-field">
      <span>{label}</span>
      {area ? (
        <textarea className={prompt ? 'st-prompt' : undefined} value={v} rows={rows} placeholder={placeholder}
          onChange={(e) => setV(e.target.value)} onBlur={commit} />
      ) : (
        <input
          value={v}
          placeholder={placeholder}
          onChange={(e) => setV(e.target.value)}
          onBlur={commit}
          onKeyDown={(e) => e.key === 'Enter' && (e.target as HTMLInputElement).blur()}
        />
      )}
    </label>
  )
}

/** Zahl in Sekunden (Komma oder Punkt nach Sprache, beides wird gelesen), intern Ticks. Mit `p` rastet der Wert aufs
 * Bildraster des Projekts ein wie beim Ziehen: Die Anzeige rundet auf 0,01 s, und „2,96“ hinter einen Clip bis Bild 71
 * (2,958 s) gesetzt ließ sonst ein Bild Lücke, im Export schwarz. */
function Seconds({ label, value, onCommit, min = 0, p }: {
  label: string; value: number; onCommit: (ticks: number) => void; min?: number; p?: StudioProject
}) {
  const text = decimal(sec(value).toFixed(2))
  return (
    <Field
      label={label}
      value={text}
      onCommit={(v) => {
        const n = parseFloat(v.replace(',', '.'))
        if (!Number.isFinite(n) || n < min) return
        const ticks = Math.round(n * TPS)
        onCommit(p ? Math.max(min > 0 ? frameTicks(p) : 0, snapFrame(p, ticks)) : ticks)
      }}
    />
  )
}

export function Inspector({ project, selection, models, active, onCommand, onGenerate, onSelect, asset, playhead, onDeleteAsset, onSpeed, onPlayhead, onShowModels, onOpenCast, flow }: Props) {
  const p = project
  if (!selection) return <ProjectProps p={p} models={models} onCommand={onCommand} onShowModels={onShowModels} />
  if (selection.type === 'asset') {
    return asset ? <AssetProps key={asset.id} p={p} a={asset} model={models.find((m) => m.id === asset.model_id)} playhead={playhead} onCommand={onCommand} onDelete={onDeleteAsset} /> : null
  }
  if ((selection.ids?.length ?? 1) > 1) return <ManyProps p={p} selection={selection} onCommand={onCommand} onGenerate={onGenerate} onSelect={onSelect} />
  if (selection.type === 'scene') {
    const s = p.scenes.find((x) => x.id === selection.id)
    return s ? <SceneProps key={s.id} p={p} s={s} models={models} active={active} onCommand={onCommand} onGenerate={onGenerate} onShowModels={onShowModels} onOpenCast={onOpenCast} flow={flow} /> : null
  }
  if (selection.type === 'clip') {
    const c = p.clips.find((x) => x.id === selection.id)
    return c ? <ClipProps key={c.id} p={p} c={c} onCommand={onCommand} onSelect={onSelect} onSpeed={onSpeed} playhead={playhead} onPlayhead={onPlayhead} /> : null
  }
  if (selection.type === 'transition') {
    const c = p.clips.find((x) => x.id === selection.id)
    return c?.transition ? <TransitionProps key={c.id} p={p} c={c} onCommand={onCommand} onSelect={onSelect} /> : null
  }
  if (selection.type === 'text') {
    const x = p.texts?.find((o) => o.id === selection.id)
    return x ? <TextProps key={x.id} p={p} x={x} playhead={playhead} onCommand={onCommand} onPlayhead={onPlayhead} /> : null
  }
  const m = p.markers.find((x) => x.id === selection.id)
  return m ? <MarkerProps key={m.id} p={p} m={m} onCommand={onCommand} /> : null
}

/** Mehrere Objekte derselben Art (Rahmen oder Umschalt-Klick): was für alle gilt. */
function ManyProps({ p, selection, onCommand, onGenerate, onSelect }: {
  p: StudioProject
  selection: NonNullable<Selection>
  onCommand: Props['onCommand']
  onGenerate: Props['onGenerate']
  onSelect: Props['onSelect']
}) {
  const ids = selIds(selection, selection.type)
  const batch = (command: string, items: Record<string, unknown>[]) =>
    onCommand('batch', { commands: items.map((params) => ({ command, params })) })
  if (selection.type === 'clip') {
    const clips = p.clips.filter((c) => ids.includes(c.id))
    const allMuted = clips.every((c) => c.muted)
    const from = Math.min(...clips.map((c) => c.start))
    const to = Math.max(...clips.map((c) => c.start + clipLength(c)))
    return (
      <div className="st-inspector">
        <h3>{t(`${clips.length} Clips`, `${clips.length} clips`)}</h3>
        <p className="muted small">
          {t(`Von ${decimal(sec(from).toFixed(2))} bis ${decimal(sec(to).toFixed(2))} s. Ziehen verschiebt alle zusammen, auch auf eine andere Spur.`,
            `From ${decimal(sec(from).toFixed(2))} to ${decimal(sec(to).toFixed(2))} s. Dragging moves them all together, also to another track.`)}
        </p>
        <div className="st-actions">
          <button className="btn small ghost" onClick={() => batch('clip.update', clips.map((c) => ({ id: c.id, muted: !allMuted })))}>
            {allMuted ? t('Ton an', 'Unmute') : t('Stumm schalten', 'Mute')}
          </button>
          <button className="btn small ghost" onClick={() => batch('clip.update', clips.map((c) => ({ id: c.id, transition: { kind: 'dissolve', duration_s: 0.5 } })))}>
            {t('Überblendung 0,5 s an jeden', 'Dissolve 0.5 s on each')}
          </button>
        </div>
        <div className="st-actions">
          <button className="btn small ghost" onClick={() => { onCommand('clip.delete', { ids }); onSelect(null) }}>{t('Löschen', 'Delete')}</button>
          <button className="btn small ghost" onClick={() => { onCommand('clip.delete', { ids, ripple: true }); onSelect(null) }}>
            {t('Löschen, Lücken schließen', 'Delete, close gaps')}
          </button>
        </div>
      </div>
    )
  }
  if (selection.type === 'scene') {
    const scenes = p.scenes.filter((s) => ids.includes(s.id))
    const busy = scenes.filter((s) => s.status === 'running' || s.status === 'waiting').length
    return (
      <div className="st-inspector">
        <h3>{t(`${scenes.length} Szenen`, `${scenes.length} scenes`)}</h3>
        <p className="muted small">{t('Ziehen verschiebt alle zusammen.', 'Dragging moves them all together.')}</p>
        <div className="st-actions">
          <button className="btn primary small" disabled={busy === scenes.length} onClick={() => onGenerate(scenes.filter((s) => s.status !== 'running' && s.status !== 'waiting').map((s) => s.id))}>
            {t('Alle erzeugen', 'Generate all')}
          </button>
          <button className="btn small ghost" onClick={() => { batch('scene.delete', scenes.map((s) => ({ id: s.id }))); onSelect(null) }}>{t('Löschen', 'Delete')}</button>
        </div>
      </div>
    )
  }
  if (selection.type === 'text') {
    const texts = (p.texts ?? []).filter((x) => ids.includes(x.id))
    return (
      <div className="st-inspector">
        <h3>{t(`${texts.length} Textblöcke`, `${texts.length} text blocks`)}</h3>
        <div className="st-actions">
          <button className="btn small ghost" onClick={() => { onCommand('text.delete', { ids: texts.map((x) => x.id) }); onSelect(null) }}>{t('Löschen', 'Delete')}</button>
        </div>
      </div>
    )
  }
  const markers = p.markers.filter((m) => ids.includes(m.id))
  const allDone = markers.every((m) => m.done)
  return (
    <div className="st-inspector">
      <h3>{t(`${markers.length} Marker`, `${markers.length} markers`)}</h3>
      <div className="st-actions">
        <button className="btn small ghost" onClick={() => batch('marker.update', markers.map((m) => ({ id: m.id, done: !allDone })))}>
          {allDone ? t('Wieder offen', 'Reopen') : t('Erledigt', 'Done')}
        </button>
        <button className="btn small ghost" onClick={() => { batch('marker.delete', markers.map((m) => ({ id: m.id }))); onSelect(null) }}>{t('Löschen', 'Delete')}</button>
      </div>
    </div>
  )
}

/** Zuletzt in den Blick geholter Wunsch des großen Knopfs (SceneFlow.focus.n zählt nur hoch) */
const focusUsed = { n: 0 }

/** Eigenschaften einer Szene. Konzept „NVAI im Fluss“, Bildschirm E (seit 0.5.42): oben Zustand und passender Knopf,
 * Modell, Weg (Videoszenen), Prompt, was das Modell dazu kann, Takes; Seltenes unter „Feineinstellung“; „Neu erzeugen“
 * und „In den Schnitt“ stehen fest unten. Vorher wanderten die Knöpfe mit langen Eigenschaften nach unten. */
function SceneProps({ p, s, models, active, onCommand, onGenerate, onShowModels, onOpenCast, flow }: {
  p: StudioProject
  s: StudioScene
  models: ModelInfo[]
  active: Props['active']
  onCommand: Props['onCommand']
  onGenerate: Props['onGenerate']
  onShowModels?: () => void
  onOpenCast?: (cardId?: string) => void
  flow?: SceneFlow
}) {
  const update = (fields: Record<string, unknown>) => onCommand('scene.update', { id: s.id, ...fields })
  const modelKind = modelKindOf(s)
  // Entwurfsmodelle (Jeveration, nur 512 × 512) gehören nicht in ein 1080p-Projekt: erst unter „Generieren“ fertigstellen
  const usable = models.filter((m) => m.kind === modelKind && m.installed && !m.features?.draft)
  // Das Modell der Szene ist nicht installiert (gelöscht, vom Assistenten gewählt, aber nie geladen): ehrlich anzeigen.
  // Die Auswahl zeigte sonst „aktives Modell“, der Server rechnete aber mit diesem und scheiterte.
  const sceneModelInfo = s.model_id ? models.find((m) => m.id === s.model_id) : undefined
  const missingSelected = sceneModelInfo && sceneModelInfo.kind === modelKind && !sceneModelInfo.installed ? sceneModelInfo : undefined
  // Welches Modell „aktiv“ ist, steht dabei (Nutzer 3.11.2026: in der Sprecher-Bahn stand nur „aktives Modell“)
  const activeName = usable.find((m) => m.id === active?.[modelKind])?.name
  const earlier = p.scenes.filter((x) => x.lane === 'video' && x.id !== s.id && x.start < s.start)
  const model = sceneModel(s, models, active)
  const c: FlowCtx = { p, models, active, startRuns: flow?.startRuns ?? {}, progress: flow?.progressOf ?? (() => null) }
  const state = sceneState(c, s)
  const video = s.lane === 'video' && s.kind === 'video'
  const way: Way | null = video ? wayOf(s, model) : null
  const est = useSceneEstimate(c, s)
  const eta = fmtEta(totalSeconds(est))
  // Zeit für „Startbild erzeugen“ nur, wenn der Weg ein Startbild nimmt
  const startEta = fmtEta(useStartImageEstimate(p, models, video && way !== 'text' && way !== 'chain' ? [s] : []))
  const missing = !!missingModel(s, models, active)
  const q = s.params ?? {}
  // Ohne das nötige Bild scheiterte der Auftrag beim Server (Schleife ohne Startbild) oder täte nicht, was gewählt ist
  const lacks = way === 'loop' && !q.image_asset_id ? t('Erst ein Startbild wählen', 'Choose a start image first')
    : way === 'ends' && !q.end_image_asset_id ? t('Erst ein Endbild wählen', 'Choose an end image first')
      : way === 'layout' && !q.guide_asset_id ? t('Erst ein Layout-Video wählen', 'Choose a layout video first') : undefined
  // Klick auf das Modell oben klappt „Feineinstellung“ auf und holt die Modellwahl in den Blick
  const [fineSignal, setFineSignal] = useState(0)
  const modelSelect = useRef<HTMLSelectElement>(null)
  const topBox = useRef<HTMLDivElement>(null)
  const wayBox = useRef<HTMLDivElement>(null)
  const promptBox = useRef<HTMLDivElement>(null)
  const takesBox = useRef<HTMLDivElement>(null)
  // Nach einem Klick auf den großen Knopf (Studio-Leiste) das passende Feld in den Blick holen; jeder Klick nur einmal,
  // sonst sprang es beim nächsten Wählen derselben Szene wieder dorthin
  const focusN = flow?.focus?.scene === s.id ? flow.focus.n : 0
  useEffect(() => {
    const field = flow?.focus?.field
    if (!focusN || !field || focusN <= focusUsed.n) return
    focusUsed.n = focusN
    const el = field === 'prompt' ? promptBox.current : field === 'takes' ? takesBox.current
      : field === 'way' ? wayBox.current ?? topBox.current : topBox.current
    el?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
    if (field === 'prompt') el?.querySelector('textarea')?.focus()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focusN])
  const openModel = () => {
    setFineSignal((n) => n + 1)
    // die Auswahl gibt es erst nach dem Aufklappen
    window.requestAnimationFrame(() => window.requestAnimationFrame(() => {
      modelSelect.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
      modelSelect.current?.focus()
    }))
  }
  // Vorlagen ohne Take (Anschluss, Satz für die Lippen, gleiche Stimme) gehen mit, der Server wartet dann auf sie;
  // allein scheiterte die Szene an „braucht die vorherige Szene erst ein Video“
  const batch = withSources(p, [s.id])
  const generate = () => onGenerate(batch)
  const alsoNames = batch.filter((id) => id !== s.id).map((id) => sceneRef(p, id)).join(', ')
  // Klick auf einen Take wählt ihn und bestätigt die Wahl (params.take_ok): „Take wählen“ ist damit erledigt
  const pickTake = (id: string) => onCommand('batch', { commands: [
    { command: 'scene.take', params: { id: s.id, asset_id: id } },
    { command: 'scene.update', params: { id: s.id, params: { take_ok: id } } },
  ] })
  const setWay = (w: Way, chainTo: string | null) => update(wayChange(s, w, chainTo))
  // ⇧ Final (Nutzer 27.11.2026: „schnell 768, dann 1080 final rechnen, als empfehlung“): Kennt das Modell Entwurf und
  // Final und rechnet die Szene noch im Entwurf, dieselbe Szene im Finalformat mit dem Seed des gewählten Takes; der
  // Entwurf bleibt als Take daneben
  const df = video ? model?.features?.draft_final : undefined
  const isFinal = !!df && Number(q.width) >= df.final.w
  const renderFinal = df && s.take && !isFinal ? async () => {
    const a = await api.asset(s.take!).catch(() => null)
    const quality = df.final.quality === 'dfr' && !model?.features?.dfr ? 'standard' : df.final.quality
    await onCommand('scene.update', { id: s.id, params: {
      width: df.final.w, height: df.final.h, seed: a?.meta?.seed ?? q.seed ?? null, ...(quality ? { quality } : {}),
    } })
    generate()
  } : undefined
  // Harte Lizenzgrenze des gewählten Modells: Warnung sichtbar, bis eine Genehmigung bestätigt ist
  const blocked = licenseBlocked(model) && model?.warning ? model.warning : null
  const refsGroup = s.lane === 'video' ? refsSummary(p, s, model, models) : null
  // Referenz-Videomodelle (MiniMax H3 Referenz): die Charakterblätter gehören zum Weg, nicht in den zugeklappten Teil
  const sheetsUp = video && !!model && Number(model.features?.references ?? 0) > 0 && startImageUse(model) === null
  const takeRef = s.take ? p.assets[s.take] : undefined
  const printable = s.lane === 'video' && !!takeRef && !s.face?.talking && (takeRef.kind === 'video'
    || (takeRef.kind === 'upload' && /\.(mp4|webm|mov|mkv|m4v)(\?|$)/i.test(takeRef.url)))
  const printState = printSummary(p, s)
  return (
    <div className="st-inspector sf-scene">
      <div ref={topBox} className="sf-stack">
        <SceneHead p={p} s={s} state={state} onTitle={(v) => update({ title: v })} />
        <StateNote p={p} s={s} state={state} model={model} models={models} eta={eta} startEta={startEta} expected={est?.seconds ?? null}
          flow={flow} onGenerate={generate} onWay={(w, to) => setWay(w, to ?? null)} update={update} />
        {s.error && state.key !== 'error' && <p className="warn-text small">{s.error}</p>}
        {(s.hints ?? []).map((h) => <p key={h} className="st-hint small">{h}</p>)}
        <ModelLine p={p} s={s} models={models} active={active} flow={flow} onPick={(id) => update({ model_id: id })}
          onModelClick={openModel} onShowModels={onShowModels} />
        {blocked && <p className="warn-banner small">{blocked}</p>}
      </div>
      {video && (
        <div ref={wayBox} className="sf-stack">
          <WaySeg p={p} s={s} model={model} onWay={setWay} />
          <WaySlots p={p} s={s} way={way!} model={model} models={models} active={active} update={update} flow={flow}
            startEta={startEta} earlier={earlier} />
          {/* Musikvideo (seit 1.9.3): gleich unter dem Weg, nicht zugeklappt, sobald ein Song im Schnitt liegt */}
          <SongSyncBox p={p} s={s} model={model} update={update} />
          {sheetsUp && <SceneRefs p={p} s={s} model={model} update={update} />}
        </div>
      )}
      {video && (
        // Blocking als Klappmenü in der Szene (Nutzer 6.12.2026: „im studio genau so in der szene als klapp menü“):
        // Modell wählen oder laden, Beispiel-Blocking, Blender-Skript, Prompt-Vorlage und Tipps
        <Section id="scene.blocking" title={t('Blocking: Kamera und Bewegung aus Blender', 'Blocking: camera and motion from Blender')}
          summary={takesBlocking(model)
            ? (way === 'layout' && q.guide_asset_id ? t('Blocking gewählt', 'blocking chosen') : t('Modell nimmt ein Blocking', 'model takes a blocking'))
            : t('graues Blocking, Charakterblätter, MiniMax H3', 'grey blocking, character sheets, MiniMax H3')}>
          <BlockingGuide compact models={models} downloads={flow?.downloads} selected={model} onShowModels={onShowModels}
            folder={p.folder}
            onPickModel={(id) => update({ model_id: id, ...(way === 'layout' ? {} : wayChange(s, 'layout', null)) })}
            onGuide={(a) => {
              const fields = wayChange(s, 'layout', null)
              update({ ...fields, params: { ...(fields.params as Record<string, unknown>), guide_asset_id: a.id } })
            }}
            hasPrompt={!!s.prompt.trim()}
            onPrompt={(text) => update({ prompt: text })} />
        </Section>
      )}
      <div ref={promptBox} className="sf-stack">
        <Field
          label={s.lane === 'video' ? t('Prompt (was zu sehen ist und wie es sich bewegt)', 'Prompt (what is seen and how it moves)') : s.lane === 'voice' ? t('Text (was gesprochen wird)', 'Text (what is said)') : t('Prompt (Klang, Stil, Tempo)', 'Prompt (sound, style, tempo)')}
          value={s.prompt}
          area
          prompt
          rows={8}
          placeholder={s.lane === 'video' ? t(
            'Ein Absatz: Einstellung, Handlung, Kamera, Ton. Personen: Gesicht im Bild lassen, sonst erfindet LTX ein neues; sprechen nur mit Gesicht im Bild, die Stimme immer gleich beschreiben („in a warm, cheerful, clear female voice“).',
            'One paragraph: shot, action, camera, sound. People: keep the face in the picture, or LTX invents a new one; let them speak only with their face in the shot and describe the voice the same way every time ("in a warm, cheerful, clear female voice").',
          ) : s.lane === 'voice' ? t(
            'So, wie es gesprochen werden soll; Satzzeichen setzen Pausen. Die Szene wird so lang wie ihr Take.',
            'As it should be spoken; punctuation sets the pauses. The scene takes the length of its take.',
          ) : undefined}
          onCommit={(v) => update({ prompt: v })}
        />
        <ExpandPrompt p={p} s={s} models={models} active={active} update={update} box={promptBox} />
      </div>
      {s.lane === 'voice' && <VoiceProps p={p} s={s} update={update} />}
      <div ref={takesBox}>
        <SceneTakes p={p} s={s} attention={state.key === 'choose'} onPick={pickTake}
          onCheck={async () => { await api.studioCheckTakes(p.id) }} />
      </div>
      {/* Seltener Gebrauchtes zugeklappt, je mit einer Zeile Stand (Nutzer 3.12.2026); was man öffnet, bleibt offen */}
      {refsGroup && (
        <Section id="scene.refs" title={t('Vorlagen und Figuren', 'References and characters')}
          summary={refsGroup.summary} warn={refsGroup.warn}>
          {!sheetsUp && <SceneRefs p={p} s={s} model={model} update={update} />}
          {video && <SceneSound s={s} model={model} update={update} />}
          <SceneCharacters p={p} s={s} models={models} active={active} update={update} hint={false} />
        </Section>
      )}
      {s.lane === 'video' && (
        // Charakterkarten unter dem Prompt, direkt vor „Gesicht nachrechnen“ (Nutzer 11.12.2026: „es soll vor Recompute
        // Face sein, unter promt“; vom 9.12. an stand der Abschnitt ganz oben): ihre Ansichten gehen als Referenzen ins
        // Startbild bzw. Standbild, ihre Beschreibung vor den Prompt
        <Section id="scene.cast" className="st-sec-cast" defaultOpen
          title={t('Charakterkarten', 'Character cards')} summary={sceneCastSummary(p, s)}>
          <SceneCast p={p} s={s} update={update} onOpenCast={onOpenCast} />
        </Section>
      )}
      {s.lane === 'video' && s.take && (
        <Section id="scene.face" title={t('Gesicht nachrechnen', 'Recompute face')}
          summary={q.face_method === 'video' || s.face?.talking ? t('mit Ton', 'with sound')
            : (q.face_ref_asset_id || s.face?.photo) ? t('Foto gewählt', 'photo chosen') : t('noch kein Foto', 'no photo yet')}>
          <SceneFaceFix p={p} s={s} models={models} busy={state.key === 'running' || state.key === 'waiting'} update={update} />
        </Section>
      )}
      {s.lane === 'video' && s.take && !s.face?.talking && (
        <Section id="scene.edit" title={t('Im Video tauschen', 'Swap in the video')}
          summary={q.edit_instruction ? String(q.edit_instruction).slice(0, 40) : t('Kleidung, Objekte, Haltung', 'clothes, objects, pose')}>
          <SceneVideoEdit p={p} s={s} models={models} busy={state.key === 'running' || state.key === 'waiting'}
            update={update} />
        </Section>
      )}
      {printable && (
        <Section id="scene.print" title={t('Druck wiederherstellen', 'Restore print')} summary={printState.text}
          warn={printState.warn}>
          <SceneTextRestore p={p} s={s} busy={state.key === 'running' || state.key === 'waiting'} update={update} />
        </Section>
      )}
      {/* Optionen (DFR, Zeitlupe …) unten vor der Feineinstellung: die Vorgaben passen meist (Nutzer 9.12.2026) */}
      {model && (
        <Section id="scene.options" title={t('Optionen', 'Options')} summary={optionsSummary(p, s, model)}>
          <SceneToggles p={p} s={s} model={model} models={models} update={update} />
        </Section>
      )}
      <Section id="scene.fine" title={t('Feineinstellung', 'Advanced settings')} openSignal={fineSignal}
        summary={t(`${LANE_LABEL[s.lane]}, ${decimal(sec(s.duration).toFixed(1))} s, Modell, Löschen`,
          `${LANE_LABEL[s.lane]}, ${decimal(sec(s.duration).toFixed(1))} s, model, delete`)}>
          <div className="st-grid2">
            <label className="st-field">
              <span>{t('Bahn', 'Lane')}</span>
              <select value={s.lane} onChange={(e) => update({ lane: e.target.value, kind: e.target.value === 'video' ? 'video' : 'audio' })}>
                {Object.entries(LANE_LABEL).map(([id, label]) => (
                  <option key={id} value={id}>{label}</option>
                ))}
              </select>
            </label>
            {s.lane === 'video' && (
              <label className="st-field">
                <span>{t('Art', 'Kind')}</span>
                <select value={s.kind} onChange={(e) => update({ kind: e.target.value })}>
                  <option value="video">{t('Videoclip', 'Video clip')}</option>
                  <option value="image">{t('Standbild', 'Still image')}</option>
                </select>
              </label>
            )}
            <Seconds p={p} label={t('Start (s)', 'Start (s)')} value={s.start} onCommit={(v) => update({ start: v })} />
            <Seconds p={p} label={t('Dauer (s)', 'Duration (s)')} value={s.duration} min={0.1} onCommit={(v) => update({ duration: v })} />
          </div>
          <label className="st-field">
            <span>{t('Modell', 'Model')}</span>
            <select ref={modelSelect} value={s.model_id ?? ''} onChange={(e) => update({ model_id: e.target.value || null })}>
              <option value="">{activeName ? t(`aktives Modell (${activeName})`, `active model (${activeName})`) : t('aktives Modell', 'active model')}</option>
              {missingSelected && (
                <option value={missingSelected.id} disabled>
                  {t(`${missingSelected.name} (nicht installiert)`, `${missingSelected.name} (not installed)`)}
                </option>
              )}
              {usable.map((m) => (
                <option key={m.id} value={m.id}>{licenseBlocked(m) ? '⚠ ' : ''}{m.name}</option>
              ))}
            </select>
          </label>
          {(() => {
            // Kurzer Tipp zum gewählten Modell wie unter der Modellwahl im Reiter Generieren (seit 0.5.30)
            const chosen = usable.find((m) => m.id === (s.model_id || active?.[modelKind]))
            const mode: RecommendationMode = modelKind === 'speech' ? 'speech' : modelKind === 'audio' ? 'audio' : modelKind === 'image' ? 'image' : 'video'
            return <ModelTip mode={mode} model={chosen ?? null} />
          })()}
          <SceneFine p={p} s={s} model={model} models={models} update={update} />
          {s.lane === 'video' && !(p.characters ?? []).length && (
            <p className="muted small">
              {t('Figuren (Aussehen per LoRA, eigene Stimme) legst du in den Projekteinstellungen an: dafür im Leeren klicken.',
                'Characters (look via LoRA, their own voice) are set up in the project settings: click an empty spot.')}
            </p>
          )}
          <div className="st-actions">
            <button className="btn small ghost" onClick={() => onCommand('scene.delete', { id: s.id })}>{t('Szene löschen', 'Delete scene')}</button>
          </div>
      </Section>
      <SceneFoot p={p} s={s} state={state} eta={eta} missing={missing} lacks={lacks} also={alsoNames} spoken={spokenInVideo(c, s)} onGenerate={generate}
        onConform={() => flow?.onConform([s.id])}
        final={renderFinal && df ? { run: renderFinal, label: `${df.final.w} × ${df.final.h}`, maxFrames: df.final_max_frames } : undefined} />
    </div>
  )
}

/** Unter der Wegwahl: was der Weg braucht (Startbild, Endbild, Layout-Video, Vorlage des Anschlusses). Endbild und Layout
 * setzen wie bisher Schleife, DFR und 48 fps zurück, die damit nicht gehen. Passt etwas nicht zum Modell, steht es dabei. */
function WaySlots({ p, s, way, model, models, active, update, flow, startEta, earlier }: {
  p: StudioProject
  s: StudioScene
  way: Way
  model?: ModelInfo
  models: ModelInfo[]
  active: Props['active']
  update: (fields: Record<string, unknown>) => void
  flow?: SceneFlow
  startEta: string
  earlier: StudioScene[]
}) {
  const q = s.params ?? {}
  const f = model?.features
  const ltx = model?.family === 'ltx25'
  const name = model?.name ?? t('Dieses Modell', 'This model')
  const plain = { quality: null, temporal_upscale: null }
  const set = (fields: Record<string, unknown>) => update({ params: fields })
  const end: string | null = q.end_image_asset_id || null
  const guide: string | null = q.guide_asset_id || null
  const start = <StartImage p={p} s={s} models={models} active={active} update={update} flow={flow} eta={startEta} />
  if (way === 'text') {
    return <p className="muted small">{t('Kein Bild nötig: Das Modell erfindet den Anfang aus dem Prompt.', 'No image needed: the model invents the beginning from the prompt.')}</p>
  }
  if (way === 'chain') {
    if (s.chain_marker) {
      return <p className="muted small">{t('Kommt vom Anschluss-Marker. Zum Ändern den Marker verschieben oder löschen.', 'Set by a chain marker. Move or delete the marker to change it.')}</p>
    }
    const source = p.scenes.find((x) => x.id === s.chain_from)
    const options = source && !earlier.includes(source) ? [source, ...earlier] : earlier
    return (
      <>
        {options.length > 1 && (
          <label className="st-field">
            <span>{t('Anschluss an', 'Chain to')}</span>
            <select value={s.chain_from ?? ''} onChange={(e) => e.target.value && update({ chain_from: e.target.value })}>
              {options.map((x) => (
                <option key={x.id} value={x.id}>{sceneNum(p, x.id)} · {x.title || x.prompt.slice(0, 40) || x.id}</option>
              ))}
            </select>
          </label>
        )}
        <p className="muted small">{ltx
          ? t('Der Clip beginnt mit der letzten Sekunde dieser Szene und setzt ihre Bewegung fort; „Übernehmen“ blendet darüber.', 'The clip begins with the last second of that scene and continues its motion; "Conform" crossfades over it.')
          : t('Der Clip beginnt mit dem letzten Bild dieser Szene.', 'The clip begins with the last frame of that scene.')}</p>
      </>
    )
  }
  if (way === 'ends') {
    return (
      <>
        {start}
        <AssetPicker p={p} media="image" ids={end ? [end] : []} max={f?.end_image ? 1 : 0} label={t('Endbild', 'End image')}
          empty={t('Bild aus dem Material hierher ziehen', 'Drag an image from the media here')}
          onChange={(ids) => set({ end_image_asset_id: ids[0] ?? null, ...(ids[0] ? { loop: false, guide_asset_id: null, ...plain } : {}) })} />
        {!f?.end_image && <p className="warn-text small">{t(`${name} nimmt kein Endbild: entfernen oder LTX-2.5 wählen.`, `${name} takes no end image: remove it or choose LTX-2.5.`)}</p>}
      </>
    )
  }
  if (way === 'loop') {
    return (
      <>
        {start}
        {f?.loop
          ? <p className="muted small">{t('Endet wieder im Startbild. Nur mit ruhiger Kamera; Wasser und Rauch stehen dann still.', 'Ends with the start image again. Only with a calm camera; water and smoke then stand still.')}</p>
          : <p className="warn-text small">{t(`${name} kann keine Schleife: einen anderen Weg oder LTX-2.5 wählen.`, `${name} cannot loop: choose another path or LTX-2.5.`)}</p>}
      </>
    )
  }
  if (way === 'layout') {
    return (
      <>
        <AssetPicker p={p} media="video" ids={guide ? [guide] : []} max={(ltx && f?.layout) || f?.guide_video ? 1 : 0}
          label={f?.guide_video ? t('Layout-Video (im Prompt <Video 1>)', 'Layout video (<Video 1> in the prompt)')
            : t('Layout-Video (Layout to Render)', 'Layout video (layout to render)')}
          empty={ltx && !f?.layout
            ? t('Braucht die Layout-To-Render-LoRA: unter „Modelle“ bei LTX-2.5 „Zusätze laden“.', 'Needs the Layout-To-Render LoRA: "Download extras" for LTX-2.5 under "Models".')
            : t('Video aus dem Material hierher ziehen', 'Drag a video from the media here')}
          onChange={(ids) => set({ guide_asset_id: ids[0] ?? null, ...(ids[0] ? { end_image_asset_id: null, loop: false, ...plain } : {}) })} />
        {guide && !ltx && !f?.guide_video && <p className="warn-text small">{t(`${name} nimmt kein Layout-Video; es bleibt hier unbenutzt.`, `${name} takes no layout video; it stays unused here.`)}</p>}
        {guide && ltx && (q.audio_from || q.audio_asset_id || q.song_sync) && (
          <p className="warn-text small">{t('Ein Layout geht nicht zusammen mit Ton aus einer Sprecher-Szene.', 'A layout does not combine with sound from a voice scene.')}</p>
        )}
        {ltx && f?.layout && (
          <p className="muted small">{t('Eine grobe graue Animation (24 fps) gibt Kamera und Bewegung vor, das Startbild Look und Licht. Ohne Ton und DFR, höchstens so lang wie das Layout. Der erste Auftrag lädt zwei Knoten von Lightricks.',
            'A rough grey animation (24 fps) sets camera and motion, the start image look and light. No sound, no DFR, at most as long as the layout. The first job downloads two nodes by Lightricks.')}</p>
        )}
        {f?.guide_video && (
          <p className="muted small">{t('Ein graues Blocking oder ein anderes Video gibt Kamera, Timing und Bewegung vor (im Prompt <Video 1>), die Referenzbilder Figuren und Look. Andere Bildraten werden auf 24 fps umgerechnet, höchstens so lang wie das Video.',
            'A grey blocking or another video sets the camera, timing and motion (<Video 1> in the prompt), the reference images the characters and the look. Other frame rates are converted to 24 fps, at most as long as the video.')}</p>
        )}
        {f?.guide_video ? null : start}
      </>
    )
  }
  if (way === 'start' && s.kind === 'video') {
    // Nur Gesagtes bewegt sich (27.11.: Nachtstraße mit fester Kamera stand still, Nutzer: „die strasse … hat sich
    // nicht bewegt“); Endbild und Schleife sagen es schon bei ihrem Weg
    return (
      <>
        {start}
        <p className="muted small">{t('Im Prompt die Bewegung beschreiben, auch die im Hintergrund (Wasser, Rauch, Lichter), sonst steht er still.',
          'Describe the motion in the prompt, including the background (water, smoke, lights), or it stands still.')}</p>
      </>
    )
  }
  return start
}

/** Gesicht nachrechnen (seit 28.11.2026, face_fix.py), zwei Wege:
 *  - aus dem Foto: ein Originalfoto der Person (gemerkt an der Szene, sonst die erste Referenz), dann ein neuer Take,
 *    dessen Gesicht aus dem Foto kommt; im Video in jedem Bild auf den laufenden Kopf gelegt. Bei kleinen oder
 *    abweichenden Gesichtern (unter ~150 px fehlten die Pupillen); Mund und Lider stehen danach.
 *  - mit Ton (seit 1.8.7): LTX-2.5 rechnet einen Ausschnitt des Gesichts nach, der Ton des Takes führt die Lippen; ohne
 *    Foto, auch für Takes mit Sprechen. Bereich auto = ab 150 px nur der Mund, darunter das ganze Gesicht. */
function SceneFaceFix({ p, s, models, busy, update }: {
  p: StudioProject; s: StudioScene; models: ModelInfo[]; busy: boolean; update: (fields: Record<string, unknown>) => void
}) {
  const q = s.params ?? {}
  // Gemerkt, sonst was der Server über die Herkunft fand (Referenz, Startbild aus „Person aus einem Foto“, Anschluss)
  const ref: string | null = q.face_ref_asset_id || s.face?.photo || null
  const talking = !!s.face?.talking
  const ltx = models.find((m) => m.kind === 'video' && m.family === 'ltx25' && m.installed && m.usable !== false)
  // Ein sprechendes Foto geht nur mit Ton (aus dem Foto stünden die Lippen)
  const method: 'photo' | 'video' = talking || q.face_method === 'video' ? 'video' : 'photo'
  const [region, setRegion] = useState<'auto' | 'mouth' | 'face'>('auto')
  const [error, setError] = useState<string | null>(null)
  const [sending, setSending] = useState(false)
  const run = async () => {
    setError(null)
    setSending(true)
    try {
      // Der Server speichert den Auftrag an der Szene und meldet studio.changed: das Projekt lädt von selbst neu,
      // der Fortschritt läuft auf der Karte
      await api.studioFaceFix(p.id, s.id, method === 'photo' ? ref : null, method, region)
    } catch (e) {
      setError(String((e as Error).message ?? e))
    } finally {
      setSending(false)
    }
  }
  return (
    <div className="sf-stack">
      <div className="flow-seg" role="group" aria-label={t('Weg', 'Path')}>
        <button type="button" aria-pressed={method === 'photo'} disabled={talking}
          title={talking ? t('Ein sprechendes Foto geht nur mit Ton: aus dem Foto stünden die Lippen.', 'A talking photo only works with sound: from the photo the lips would stand still.')
            : t('Das Gesicht kommt neu aus dem Originalfoto (FLUX 3). Für kleine Gesichter und Gesichter, die vom Foto abweichen; Mund und Lider bewegen sich danach nicht.', 'The face is redrawn from the original photo (FLUX 3). For small faces and faces that drift from the photo; the mouth and eyelids no longer move afterwards.')}
          onClick={() => update({ params: { face_method: 'photo' } })}>
          {t('Aus dem Foto', 'From the photo')}
        </button>
        <button type="button" aria-pressed={method === 'video'}
          title={t('LTX-2.5 rechnet einen ruhigen Ausschnitt des Gesichts noch einmal, der Ton des Takes führt dabei die Lippen. Gegen breiige Zähne und unruhige Münder, auch beim Sprechen; kein Foto nötig.', 'LTX-2.5 recomputes a steady crop of the face, with the take’s sound guiding the lips. Against mushy teeth and restless mouths, also while speaking; no photo needed.')}
          onClick={() => update({ params: { face_method: 'video' } })}>
          {t('Mit Ton', 'With sound')}
        </button>
      </div>
      {method === 'photo' ? (
        <AssetPicker p={p} media="image" ids={ref ? [ref] : []} max={1}
          label={t('Gesicht nachrechnen: Originalfoto der Person', 'Recompute face: original photo of the person')}
          empty={t('Foto aus dem Material hierher ziehen', 'Drag a photo from the media here')}
          onChange={(ids) => update({ params: { face_ref_asset_id: ids[0] ?? null } })} />
      ) : (
        <label className="st-field">
          <span>{t('Bereich', 'Area')}</span>
          <select value={region} onChange={(e) => setRegion(e.target.value as 'auto' | 'mouth' | 'face')}>
            <option value="auto">{t('automatisch (nach Gesichtsgröße)', 'automatic (by face size)')}</option>
            <option value="mouth">{t('nur der Mund', 'only the mouth')}</option>
            <option value="face">{t('das ganze Gesicht', 'the whole face')}</option>
          </select>
          <span className="small">{t('Große Gesichter: Nur der Mund wird ersetzt, Augen und Haut bleiben (das ganze Gesicht neu wirkte weich). Ab 150 px automatisch so.', 'Large faces: only the mouth is replaced, eyes and skin stay (the whole face recomputed looked soft). Automatic from 150 px.')}</span>
        </label>
      )}
      {method === 'video' && !ltx && (
        <p className="warn-text small">{t('Braucht LTX-2.5: unter „Modelle“ laden.', 'Needs LTX-2.5: download it under “Models”.')}</p>
      )}
      <div className="flow-row">
        <button type="button" className="btn small" disabled={busy || sending || (method === 'photo' ? !ref : !ltx)} onClick={run}
          title={method === 'photo'
            ? t('Das Gesicht im gewählten Take kommt neu aus dem Foto (FLUX 3), im Video auf jedes Bild gelegt. Für kleine Gesichter (Pupillen fehlen) und Gesichter, die vom Foto abweichen. Nur für Clips ohne Sprechen: Mund und Lider bewegen sich danach nicht. Neuer Take, der alte bleibt.',
              'The face in the chosen take is redrawn from the photo (FLUX 3), in a video placed on every frame. For small faces (missing pupils) and faces that drift from the photo. Only for clips without speech: the mouth and eyelids no longer move afterwards. A new take; the old one stays.')
            : t('LTX-2.5 rechnet den Gesichtsausschnitt des gewählten Takes mit seinem Ton nach und setzt ihn ein. Neuer Take, der alte bleibt: beide vergleichen.',
              'LTX-2.5 recomputes the face crop of the chosen take with its sound and puts it back. A new take; the old one stays: compare both.')}>
          ☺ {method === 'photo' ? t('Gesicht nachrechnen', 'Recompute face') : t('Mit Ton nachrechnen', 'Recompute with sound')}
        </button>
        <span className="muted small">{method === 'photo'
          ? t('Bild rund 1 min, Video rund 2 min', 'Image about 1 min, video about 2 min')
          : t('5 s Video rund 2 min', '5 s of video about 2 min')}</span>
      </div>
      {error && <p className="warn-text small">{error}</p>}
    </div>
  )
}

/** Im Video tauschen (seit 1.8.7, video_edit.py) am gewählten Take: Aussehen, Haltung oder Bewegung; das Ergebnis wird
 *  ein neuer, gewählter Take, der alte bleibt. Anweisung und Person merkt sich die Szene. */
function SceneVideoEdit({ p, s, models, busy, update }: {
  p: StudioProject; s: StudioScene; models: ModelInfo[]; busy: boolean; update: (fields: Record<string, unknown>) => void
}) {
  const q = s.params ?? {}
  const person: string | null = q.edit_person_asset_id || null
  const [error, setError] = useState<string | null>(null)
  const [sending, setSending] = useState(false)
  return (
    <div className="sf-stack">
      <VideoEditPanel assetId={s.take!} models={models} busy={busy || sending} compact
        initial={{ mode: q.edit_mode, instruction: q.edit_instruction ?? '' }} personId={person}
        personSlot={
          <AssetPicker p={p} media="image" ids={person ? [person] : []} max={1}
            label={t('Person (Foto)', 'Person (photo)')}
            empty={t('Foto aus dem Material hierher ziehen', 'Drag a photo from the media here')}
            onChange={(ids) => update({ params: { edit_person_asset_id: ids[0] ?? null } })} />
        }
        onRun={async (c) => {
          setError(null)
          setSending(true)
          try {
            await api.studioVideoEdit(p.id, s.id, c)
          } catch (e) {
            setError(String((e as Error).message ?? e))
          } finally {
            setSending(false)
          }
        }} />
      {error && <p className="warn-text small">{error}</p>}
    </div>
  )
}

/** Das Original des gewählten Takes: ein schon wiederhergestellter Take rechnet vom Original aus, seine Suchbereiche
 *  gelten für dessen Bilder (params.print_boxes ist je Original gemerkt) */
function printSource(p: StudioProject, s: StudioScene): string | null {
  if (!s.take) return null
  return p.assets[s.take]?.print?.source || s.take
}

/** Stand des letzten Laufs auf diesem Original: der gewählte Take selbst oder der jüngste aus ihm wiederhergestellte */
function lastPrint(p: StudioProject, s: StudioScene): PrintInfo | null {
  const src = printSource(p, s)
  const own = s.take ? p.assets[s.take]?.print : undefined
  const pr = own ?? [...s.takes].reverse().map((id) => p.assets[id]?.print).find((x) => x && x.source === src)
  return pr ? { shots: pr.shots ?? [], track: pr.track ?? null, restored: pr.restored ?? null } : null
}

/** Kopfzeile „Druck wiederherstellen“: Vorlage, Suchbereiche, wie viele Einstellungen zuletzt gefunden wurden; ⚠, wo
 *  eine nicht gefunden wurde und noch kein Suchbereich liegt */
function printSummary(p: StudioProject, s: StudioScene): { text: string; warn: boolean } {
  const q = s.params ?? {}
  const boxes: PrintBoxes = (q.print_boxes ?? {})[printSource(p, s) ?? ''] ?? {}
  const n = Object.keys(boxes).length
  const last = lastPrint(p, s)
  const parts = [q.print_ref_asset_id ? t('Vorlage gewählt', 'reference chosen') : t('noch keine Vorlage', 'no reference yet')]
  if (n) parts.push(n > 1 ? t(`${n} Suchbereiche`, `${n} search boxes`) : t('1 Suchbereich', '1 search box'))
  let warn = false
  if (last && last.shots.length) {
    const found = last.shots.filter((x) => x.kept || x.found > 0).length
    parts.push(t(`zuletzt ${found} von ${last.shots.length} Einstellungen gefunden`, `last run: ${found} of ${last.shots.length} shots found`))
    warn = printMissing(last.shots, boxes).length > 0
  }
  return { text: parts.join(' · '), warn }
}

/** Produktdruck wiederherstellen (seit 2.12.2026, text_restore.py): eine Vorlage (scharfes Bild derselben
 *  Produktseite, gemerkt an der Szene), bei einem Foto das Etikett als Rechteck; dann ein neuer Take, auf dem der
 *  echte Druck so weich liegt wie der Clip ringsum. Nur CPU, läuft neben der Grafikkarte. Seit 3.12.2026 dazu
 *  Suchbereiche je Einstellung (auf dem gewählten Take gezogen), Ersetzen, Schärfe, Tipps und der Stand des letzten
 *  Laufs mit der Verfolgung. */
function SceneTextRestore({ p, s, busy, update }: {
  p: StudioProject; s: StudioScene; busy: boolean; update: (fields: Record<string, unknown>) => void
}) {
  const q = s.params ?? {}
  const ref: string | null = q.print_ref_asset_id || null
  const mask: string | null = q.print_mask_asset_id || null
  const src = printSource(p, s)
  const allBoxes: Record<string, PrintBoxes> = q.print_boxes ?? {}
  const boxes: PrintBoxes = allBoxes[src ?? ''] ?? {}
  const last = lastPrint(p, s)
  const replace: PrintReplace = q.print_replace === 'print only' || q.print_replace === 'whole area' ? q.print_replace : 'label'
  const soften = Number.isFinite(Number(q.print_soften)) ? Number(q.print_soften) : 1
  const [error, setError] = useState<string | null>(null)
  const [sending, setSending] = useState(false)
  const nBoxes = Object.keys(boxes).length
  const [boxOpen, setBoxOpen] = useState(() => nBoxes > 0 || (!!last && printMissing(last.shots, boxes).length > 0))
  const run = async () => {
    setError(null)
    setSending(true)
    try {
      // wie beim Gesicht: der Auftrag hängt an der Szene, das Projekt lädt nach studio.changed von selbst neu
      await api.studioTextRestore(p.id, s.id, ref, mask, { searchBoxes: boxes, soften, replace })
    } catch (e) {
      setError(String((e as Error).message ?? e))
    } finally {
      setSending(false)
    }
  }
  const refAsset = ref ? p.assets[ref] : undefined
  // Gezogen wird auf dem gewählten Take; die Vorschau-Datei nur, wenn die echte Größe bekannt ist (die Rechtecke
  // gelten in Pixeln des Originals)
  // Größe, Bildrate und Länge liefert der Server (aus meta, bei hochgeladenen Videos aus der Messung des Projekts)
  const take = s.take ? p.assets[s.take] : undefined
  const width = take?.width
  const height = take?.height
  const video: PrintVideo | null = take ? {
    url: width && height && take.preview ? take.preview : take.url, width, height, fps: take.fps,
    frames: take.fps && take.duration_s ? Math.round(take.duration_s * take.fps) : undefined,
  } : null
  return (
    <div className="sf-stack">
      <PrintResult info={last} />
      <AssetPicker p={p} media="image" ids={ref ? [ref] : []} max={1}
        label={t('Vorlage (scharfes Bild derselben Produktseite)', 'Reference (sharp picture of the same product side)')}
        empty={t('Bild des Produkts aus dem Material hierher ziehen', 'Drag a picture of the product from the media here')}
        onChange={(ids) => update({ params: { print_ref_asset_id: ids[0] ?? null, print_mask_asset_id: null } })} />
      {refAsset && (
        <LabelRect key={ref!} src={refAsset.url} maskId={mask} folder={p.folder ?? undefined}
          onMask={(id) => update({ params: { print_mask_asset_id: id } })} />
      )}
      {video && src && (
        <details className="print-sub" open={boxOpen} onToggle={(e) => setBoxOpen(e.currentTarget.open)}>
          <summary>
            {t('Suchbereiche', 'Search boxes')}
            <span className="muted small">
              {nBoxes ? t(` · ${nBoxes} gezogen`, ` · ${nBoxes} drawn`) : t(' · keiner, die Suche läuft im ganzen Bild', ' · none, the search covers the whole frame')}
            </span>
          </summary>
          {boxOpen && (
            <SearchBoxes key={s.take!} video={video} boxes={boxes} shots={last?.shots ?? []}
              onChange={(b) => update({ params: { print_boxes: { ...allBoxes, [src]: b } } })} />
          )}
        </details>
      )}
      <PrintOptions replace={replace} soften={soften} onReplace={(v) => update({ params: { print_replace: v } })}
        onSoften={(v) => update({ params: { print_soften: v } })} />
      <PrintTips />
      <div className="flow-row">
        <button type="button" className="btn small primary" disabled={busy || sending || !ref} onClick={run}
          title={t('Videomodelle lassen kleinen Produktdruck zerlaufen. Der echte Druck der Vorlage kommt auf die eigene Fläche des gewählten Takes, so weich wie der Clip ringsum; es werden keine Buchstaben erfunden, Hände davor bleiben davor. Neuer Take, der alte bleibt.',
            'Video models melt small product print. The real print of the reference goes onto the chosen take\'s own surface, as soft as the clip around it; no letters are invented, hands in front stay in front. A new take; the old one stays.')}>
          🏷 {t('Druck wiederherstellen', 'Restore print')}
        </button>
        <span className="muted small">{t('rund 2 min je 5 s in 720p, nur CPU', 'about 2 min per 5 s at 720p, CPU only')}</span>
      </div>
      {error && <p className="warn-text small">{error}</p>}
    </div>
  )
}

/** Kopfzeile „Vorlagen und Figuren“: Referenzbilder, Figuren, Ton; null, wenn nichts davon zur Szene passt. ⚠, wenn
 *  das Modell ein Referenzbild braucht, zu viele gewählt sind oder einer Figur die passende LoRA fehlt. */
function refsSummary(p: StudioProject, s: StudioScene, model: ModelInfo | undefined, models: ModelInfo[]): { summary: string; warn: boolean } | null {
  const f = model?.features
  const q = s.params ?? {}
  const refs: string[] = q.reference_asset_ids ?? []
  const maxRefs = Number(f?.references ?? 0)
  const chars = (p.characters ?? []).filter((c) => !(c.images ?? []).length) // Karten: eigener Abschnitt oben
  const chosen: string[] = (q.characters ?? []).filter((id: string) => chars.some((c) => c.id === id))
  const sound = String(q.audio_prompt ?? '')
  const speaks = s.kind === 'video' && !!f?.audio_input
  const hasRefs = maxRefs > 0 || refs.length > 0
  const hasChars = chars.length > 0 || (speaks && !!q.audio_from)
  const hasSound = s.kind === 'video' && (!!f?.audio_prompt || !!sound)
  if (!hasRefs && !hasChars && !hasSound) return null
  const still = s.kind === 'image'
  const needs = maxRefs > 0 && refs.length === 0
    && (still ? model?.workflow === 'qwen_image_edit' : !!model && startImageUse(model) === null)
  const bases = model?.lora_bases ?? []
  const noLora = chosen.some((id) => {
    const c = chars.find((x) => x.id === id)
    return !!c && !c.loras.some((l) => {
      const m = models.find((x) => x.id === l.model_id)
      return !!m && m.installed && bases.includes(m.family)
    })
  })
  const warn = (maxRefs === 0 && refs.length > 0) || refs.length > maxRefs || needs || noLora
  const parts: string[] = []
  if (refs.length) parts.push(refs.length > 1 ? t(`${refs.length} Referenzbilder`, `${refs.length} reference images`) : t('1 Referenzbild', '1 reference image'))
  else if (needs) parts.push(t('braucht ein Referenzbild', 'needs a reference image'))
  const names = chosen.map((id) => chars.find((c) => c.id === id)?.name).filter(Boolean)
  if (names.length) parts.push(t(`Figuren: ${names.join(', ')}`, `Characters: ${names.join(', ')}`))
  if (speaks && q.audio_from) parts.push(t(`spricht: ${sceneName(p, q.audio_from)}`, `speaks: ${sceneName(p, q.audio_from)}`))
  if (sound) parts.push(t('Ton beschrieben', 'sound described'))
  return { summary: parts.join(' · ') || t('keine', 'none'), warn }
}

/** Kopfzeile „Optionen“: was davon an ist (DFR, Zeitlupe, 48 fps, LoRAs, fester Seed) */
function optionsSummary(p: StudioProject, s: StudioScene, model: ModelInfo): string {
  const q = s.params ?? {}
  const parts: string[] = []
  if (s.lane === 'video' && s.kind === 'video' && model.family === 'ltx25' && usesDfr(p, s, model)) parts.push('DFR')
  if (Number(q.motion_speed ?? 1) < 1) parts.push(t('Zeitlupe', 'slow motion'))
  if (q.temporal_upscale) parts.push('48 fps')
  if (q.fast_decode) parts.push(t('schnell dekodiert', 'fast decoding'))
  if (q.img_compression != null) parts.push(t(`Kompression ${q.img_compression}`, `compression ${q.img_compression}`))
  const loras = (q.loras ?? []).length
  if (loras) parts.push(`${loras} LoRA`)
  if (q.seed != null) parts.push(t(`Seed ${q.seed}`, `seed ${q.seed}`))
  return parts.join(' · ') || t('Standard', 'default')
}

/** Referenzbilder, wenn das Modell welche nimmt (FLUX 3, MiniMax H3 Referenz …) oder schon welche gewählt sind */
function SceneRefs({ p, s, model, update }: {
  p: StudioProject; s: StudioScene; model?: ModelInfo; update: (fields: Record<string, unknown>) => void
}) {
  const still = s.kind === 'image'
  const f = model?.features
  const refs: string[] = s.params?.reference_asset_ids ?? []
  const maxRefs = Number(f?.references ?? 0)
  if (maxRefs <= 0 && refs.length === 0) return null
  const name = model?.name ?? t('Dieses Modell', 'This model')
  const needsRefs = maxRefs > 0 && refs.length === 0
    && (still ? model?.workflow === 'qwen_image_edit' : !!model && startImageUse(model) === null)
  return (
    <div className="sf-stack">
      <AssetPicker p={p} media="image" ids={refs} max={maxRefs}
        label={f?.reference_kind === 'style' ? t('Stilvorlage', 'Style template')
          : still ? t('Referenzbilder', 'Reference images')
            : t('Charakterblätter und Referenzbilder (im Prompt <Picture 1>, <Picture 2> …)',
              'Character sheets and reference images (<Picture 1>, <Picture 2> … in the prompt)')}
        empty={t('Bild aus dem Material hierher ziehen', 'Drag an image from the media here')}
        onChange={(ids) => update({ params: { reference_asset_ids: ids } })} />
      {!still && f?.reference_kind !== 'style' && maxRefs > 0 && (
        // Charakterblatt fürs Video (seit 1.8.5): landet im Projektordner; ein einzelnes kommt gleich dazu
        <CharacterSheetMaker projectId={p.id} onDone={(ids) => {
          if (ids.length === 1 && refs.length < maxRefs) update({ params: { reference_asset_ids: [...refs, ids[0]] } })
        }} />
      )}
      {!still && f?.reference_kind !== 'style' && maxRefs > 0 && (
        // Standbilder aus einem Video (seit 1.9.14): Aussehen aus dem Video, Bewegung aus dem Prompt
        <VideoStillsMaker projectId={p.id} used={refs.length} room={maxRefs - refs.length}
          uploadFolder={p.folder ?? undefined}
          videos={Object.entries(p.assets).filter(([, a]) => a.kind === 'video')
            .map(([id, a]) => ({ id, label: String(a.name || a.prompt || id).slice(0, 60) }))}
          onDone={(ids) => update({ params: { reference_asset_ids:
            [...refs, ...ids.filter((x) => !refs.includes(x))].slice(0, maxRefs) } })}
          onSentence={(text) => update({ prompt: (s.prompt ?? '').includes(text) ? s.prompt
            : (s.prompt ?? '').trim() ? `${text} ${(s.prompt ?? '').trim()}` : text })} />
      )}
      {maxRefs === 0 || refs.length > maxRefs
        ? <p className="warn-text small">{maxRefs === 0
          ? t(`${name} nimmt keine Referenzbilder: entfernen oder ein anderes Modell wählen.`, `${name} takes no reference images: remove them or choose another model.`)
          : t(`${name} nimmt höchstens ${maxRefs}.`, `${name} takes at most ${maxRefs}.`)}</p>
        : needsRefs
          ? <p className="warn-text small">{t(`${name} braucht ein Referenzbild.`, `${name} needs a reference image.`)}</p>
          : f?.reference_kind === 'style'
            ? <p className="muted small">{t('Gibt nur den Stil vor, nicht den Inhalt.', 'Sets the style only, not the content.')}</p>
            : !still && model && startImageUse(model) === null
              // Referenz-Videomodelle (MiniMax H3 Referenz) zählen die Bilder als <Picture 1> …, nicht als „first image“
              ? <p className="muted small">{t('Im Prompt als <Picture 1>, <Picture 2> … in der Reihenfolge der Bilder ansprechen; mit Layout-Video jede Person an eine Puppenfarbe binden („the woman from <Picture 1> is the red figure in <Video 1>“).',
                'Address them in the prompt as <Picture 1>, <Picture 2> … in the order of the images; with a layout video bind each person to a mannequin color ("the woman from <Picture 1> is the red figure in <Video 1>").')}</p>
              : <p className="muted small">{t('Im Prompt nennen: „The person from the first image …“ zeigt die Person aus einem Foto, „the first image“ eine Figur oder ein Ding.',
              'Name them in the prompt: "The person from the first image …" shows the person from a photo, "the first image" a character or an object.')}</p>}
    </div>
  )
}

/** Eigene Tonbeschreibung (Kandinsky 6, features.audio_prompt) */
function SceneSound({ s, model, update }: { s: StudioScene; model?: ModelInfo; update: (fields: Record<string, unknown>) => void }) {
  const f = model?.features
  const sound = String(s.params?.audio_prompt ?? '')
  if (!f?.audio_prompt && !sound) return null
  return (
    <>
      <Field label={t('Ton (was zu hören ist)', 'Sound (what is heard)')} value={sound} area rows={2}
        placeholder={f?.audio_placeholder} onCommit={(v) => update({ params: { audio_prompt: v } })} />
      {!f?.audio_prompt && sound && (
        <p className="muted small">{t(`${model?.name ?? 'Dieses Modell'} nimmt keine eigene Tonbeschreibung; sie bleibt hier unbenutzt.`, `${model?.name ?? 'This model'} takes no separate sound description; it stays unused here.`)}</p>
      )}
    </>
  )
}

/** Stimme einer Sprecher-Szene (seit 0.5.21): beschreiben, gleich wie eine andere Sprecher-Szene (deren Take mit
 * seinem Text als Vorlage) oder aus einer Aufnahme im Projekt. params.voice / voice_from / voice_asset_id. */
function VoiceProps({ p, s, update }: { p: StudioProject; s: StudioScene; update: (fields: Record<string, unknown>) => void }) {
  const params = s.params || {}
  const chars = p.characters ?? []
  const character = chars.find((c) => c.id === params.character)
  const source = character ? 'character' : params.voice_from ? 'scene' : params.voice_asset_id ? 'asset' : 'describe'
  const others = p.scenes.filter((x) => x.lane === 'voice' && x.id !== s.id)
  const recordings = recordingsOf(p)
  const setSource = (v: string) => update({ params: {
    character: v === 'character' ? (chars[0]?.id ?? null) : null,
    voice_from: v === 'scene' ? (others[0]?.id ?? null) : null,
    voice_asset_id: v === 'asset' ? (recordings[0]?.[0] ?? null) : null,
  } })
  return (
    <>
      <label className="st-field">
        <span>{t('Stimme', 'Voice')}</span>
        <select value={source} onChange={(e) => setSource(e.target.value)}>
          <option value="describe">{t('beschreiben', 'describe')}</option>
          <option value="character" disabled={chars.length === 0}>{t('einer Figur …', 'of a character …')}</option>
          <option value="scene" disabled={others.length === 0}>{t('gleich wie Szene …', 'same as scene …')}</option>
          <option value="asset" disabled={recordings.length === 0}>{t('aus einer Aufnahme', 'from a recording')}</option>
        </select>
      </label>
      {character && (
        <label className="st-field">
          <span>{t('Figur', 'Character')}</span>
          <select value={character.id} onChange={(e) => update({ params: { character: e.target.value } })}>
            {chars.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
          <span className="small">{voiceSummary(p, character, s.id)}</span>
        </label>
      )}
      {source === 'describe' && (
        <Field
          label={t('Beschreibung der Stimme', 'Description of the voice')}
          value={String(params.voice ?? '')}
          area
          rows={3}
          placeholder={t('z. B. eine ruhige, tiefe Männerstimme, etwa fünfzig, warm und leicht rau. Leer: das Modell wählt.',
            'e.g. a calm, deep male voice, about fifty, warm and slightly rough. Empty: the model chooses.')}
          onCommit={(v) => update({ params: { voice: v } })}
        />
      )}
      {source === 'scene' && (
        <label className="st-field">
          <span>{t('Gleiche Stimme wie', 'Same voice as')}</span>
          <select value={params.voice_from ?? ''} onChange={(e) => update({ params: { voice_from: e.target.value || null } })}>
            {others.map((x) => (
              <option key={x.id} value={x.id}>{x.title || x.prompt.slice(0, 40) || x.id}</option>
            ))}
          </select>
          <span className="small">{t('Deren gewählter Take ist die Vorlage; ohne Take wird sie zuerst erzeugt.',
            'Its chosen take is the reference; without a take it is generated first.')}</span>
        </label>
      )}
      {source === 'asset' && (
        <>
          <label className="st-field">
            <span>{t('Aufnahme', 'Recording')}</span>
            <select value={params.voice_asset_id ?? ''} onChange={(e) => update({ params: { voice_asset_id: e.target.value || null } })}>
              {recordings.map(([id, a]) => (
                <option key={id} value={id}>{a.kind === 'video' ? '▶ ' : '♪ '}{(a.prompt || id).slice(0, 50)}</option>
              ))}
            </select>
          </label>
          <Field
            label={t('Was darin gesagt wird (optional)', 'What is said in it (optional)')}
            value={String(params.voice_text ?? '')}
            area
            rows={2}
            placeholder={t('wortgenau; dann auch Sprechweise und Betonung, sonst nur der Stimmklang',
              'word for word; then also the way of speaking, otherwise only the sound of the voice')}
            onCommit={(v) => update({ params: { voice_text: v } })}
          />
          <p className="muted small">{t('Mit einer Sprache spricht Chatterbox (seit 1.9.8): trifft eine echte Stimme gemessen '
            + 'treuer, sucht das beste 10-s-Stück selbst, rechnet drei Takes und nimmt den besten; den Text der Aufnahme '
            + 'braucht es nicht. Nur Aufnahmen, deren Sprecher zugestimmt haben.',
            'With a language Chatterbox speaks (since 1.9.8): it matches a real voice measurably more closely, finds the '
            + 'best 10 s itself, renders three takes and keeps the best; it does not need the text of the recording. Only '
            + 'recordings whose speakers agreed.')}</p>
        </>
      )}
      {!character && (
        <label className="st-field">
          <span>{t('Sprache', 'Language')}</span>
          <select value={params.language ?? 'auto'} onChange={(e) => update({ params: { language: e.target.value } })}>
            {SPEECH_LANGUAGES.map((l) => <option key={l.id} value={l.id}>{l.label}</option>)}
          </select>
        </label>
      )}
      {source === 'asset' && (params.language ?? 'auto') !== 'auto' && (
        <label className="st-field">
          <span>{t('Ausdruck', 'Expression')}</span>
          <select value={String(SPEECH_EXPRESSION.find((x) => x.exaggeration === params.exaggeration)?.id ?? 'calm')}
            onChange={(e) => {
              const x = SPEECH_EXPRESSION.find((y) => y.id === e.target.value) ?? SPEECH_EXPRESSION[0]
              update({ params: { exaggeration: x.exaggeration, cfg_weight: x.cfg_weight } })
            }}>
            {SPEECH_EXPRESSION.map((x) => <option key={x.id} value={x.id}>{x.label}</option>)}
          </select>
        </label>
      )}
    </>
  )
}

/** Startbild einer Videoszene (seit 0.5.27; Nutzer 14.11.2026: „Startbild in die Szenen-Eigenschaften einbauen“):
 * params.image_asset_id, das erste Bild des Clips; so bleibt eine Figur in jeder Einstellung gleich. Ein Bild aus dem
 * Material hierher ziehen oder aus dem Projektordner wählen. Vorher ging das nur per MCP/REST, und ein Bild auf der Szene
 * wurde ein Take (das bleibt so). Ein Anschluss hat Vorrang: Dann beginnt der Clip mit dem Ende der Szene davor. */
/** Videomodelle mit eigenem Ton (wie wizard.SOUND_FAMILIES) */
const SOUND_FAMILIES = ['ltx25', 'ltx23', 'kandinsky6']

/** Format für „Prompt ausbauen“: Der Server nimmt 256 bis 2560 in Vielfachen von 8 (schemas.ExpandPromptRequest); ein
 *  4K-Projekt (3840 × 2160) oder eines mit 1366 × 768 scheiterte sonst. Das Seitenverhältnis bleibt. */
function expandSize(w: number, h: number): { width: number; height: number } {
  const k = Math.min(1, 2560 / Math.max(w, h, 1))
  const fit = (x: number) => Math.max(256, Math.min(2560, Math.round((x * k) / 8) * 8))
  return { width: fit(w), height: fit(h) }
}

/** „Prompt ausbauen“ (seit 0.5.30): wie im Reiter Generieren, das Ziel nach Art der Szene (mit Startbild nur die
 * Bewegung); überträgt nebenbei ins Englische. Ersetzt den Prompt, Strg+Z holt den alten zurück. */
function ExpandPrompt({ p, s, models, active, update, box }: {
  p: StudioProject
  s: StudioScene
  models: ModelInfo[]
  active: Props['active']
  update: (fields: Record<string, unknown>) => void
  /** der Kasten mit dem Prompt-Feld: dessen Text gilt, auch ungespeichert (seit 1.8.1) */
  box?: { current: HTMLDivElement | null }
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const latest = useRef(p)  // der neueste Stand des Projekts, wenn das Ergebnis nach rund 15 s kommt
  latest.current = p
  if (s.lane === 'voice') return null
  const video = models.find((m) => m.id === (s.model_id || active?.video))
  const image: string | null = s.params?.image_asset_id || null
  const target: ExpandTarget = s.lane === 'music' ? 'music_sa3' : s.lane === 'sfx' ? 'sfx' : s.kind === 'image' ? 'image'
    // MiniMax H3 FL2VA (seit 1.9.14): sein eigenes Format, auch mit Startbild (die erste Zeile setzt der Server)
    : video && (video.family === 'minimax_h3' || video.family === 'minimax_h3_fast') ? 'minimax'
    : image || s.chain_from || s.chain_marker ? 'video_start'
      : video && SOUND_FAMILIES.includes(video.family) ? 'video_sound' : 'video'
  const run = async () => {
    // Der Text im Feld, nicht der zuletzt gespeicherte (seit 1.8.1): Der Klick direkt nach dem Tippen speichert erst
    // beim Verlassen des Felds; vorher baute er den alten Prompt aus und verwarf das Ergebnis danach
    const sent = box?.current?.querySelector('textarea')?.value ?? s.prompt
    if (!sent.trim()) return
    setBusy(true)
    setError(null)
    try {
      const r = await api.expandPrompt({
        prompt: sent, target, ...expandSize(p.settings.width, p.settings.height),
        ...(image && target === 'video_start' ? { reference_asset_ids: [image] }
          : target === 'image' && s.params?.reference_asset_ids?.length ? { reference_asset_ids: s.params.reference_asset_ids } : {}),
      })
      // Nur übernehmen, wenn der Prompt inzwischen nicht geändert wurde (vorher ersetzte das Ergebnis neue Eingaben)
      const now = latest.current.scenes.find((x) => x.id === s.id)
      if (now && now.prompt !== sent) {
        setError(t('Der Prompt wurde inzwischen geändert; der ausgebaute Text ist nicht übernommen.',
          'The prompt was changed in the meantime; the expanded text was not applied.'))
      } else if (r.expanded.trim()) update({ prompt: r.expanded.trim() })
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="st-start-actions">
      {/* nicht am gespeicherten Prompt sperren (seit 1.8.1): Bei einer neuen Szene blieb der Knopf nach dem Tippen
          gesperrt, bis das Feld verlassen war; run prüft den Text im Feld */}
      <button className="btn small ghost" disabled={busy} onClick={run}
        title={t('Baut den Prompt zur vollen Beschreibung aus und überträgt ihn ins Englische (rund 15 s auf der Grafikkarte). Danach lesen und Erfundenes streichen; Strg+Z holt den alten zurück.',
          'Expands the prompt into a full description and translates it into English (about 15 s on the graphics card). Read it afterwards and remove anything invented; Ctrl+Z brings back the old one.')}>
        {busy ? t('Baut aus …', 'Expanding …') : t('Prompt ausbauen', 'Expand prompt')}
      </button>
      {error && <span className="warn-text small">{error}</span>}
    </div>
  )
}

/** Startbild groß ansehen (seit 1.9.5; Nutzer 11.12.2026: „"Start Image" muss ich auch im vollbild anschauen können“):
 * das Bild in voller Größe, mit ← → durch das Startbild und die erzeugten Varianten, „Als Startbild wählen“ (auch Enter),
 * schließen mit Esc oder Klick daneben. */
/** Ein Klick wählt, ein Doppelklick zeigt nur groß: der Klick wartet kurz, ob ein zweiter folgt (sonst wählte schon
 * der erste Klick des Doppelklicks um; wie bei den Takes) */
function useClickOrDouble<T>(onClick: (v: T) => void, onDouble: (v: T) => void) {
  const timer = useRef<number | null>(null)
  useEffect(() => () => { if (timer.current) window.clearTimeout(timer.current) }, [])
  return {
    click: (e: { detail: number }, v: T) => {
      if (e.detail >= 2) return
      if (timer.current) window.clearTimeout(timer.current)
      timer.current = window.setTimeout(() => { timer.current = null; onClick(v) }, 220)
    },
    double: (v: T) => {
      if (timer.current) { window.clearTimeout(timer.current); timer.current = null }
      onDouble(v)
    },
  }
}

function ImageViewer({ items, index, chosen, onIndex, onPick, onClose, pickLabel, heading }: {
  items: { id: string; url: string; prompt?: string; video?: boolean }[]
  index: number
  /** die gewählten IDs */
  chosen: string[]
  onIndex: (i: number) => void
  onPick: (id: string) => void
  onClose: () => void
  /** Knopf zum Wählen (Vorgabe: „Als Startbild wählen“); seit 13.12.2026 auch aus der Auswahlliste */
  pickLabel?: string
  /** Überschrift (Vorgabe: „Startbild“ bzw. „Variante“) */
  heading?: (sel: boolean) => string
}) {
  const x = items[index]
  const last = items.length - 1
  const sel = !!x && chosen.includes(x.id)
  const box = useRef<HTMLDivElement>(null)
  useViewerKeys(box, {
    close: onClose,
    prev: () => { if (index > 0) onIndex(index - 1) },
    next: () => { if (index < last) onIndex(index + 1) },
    pick: () => { if (x && !sel) onPick(x.id) },
  })
  if (!x) return null
  return (
    <div className="lightbox st-take-viewer" onClick={onClose} ref={box} tabIndex={-1}>
      <div className="st-tv-stage" onClick={(e) => e.stopPropagation()}>
        {x.video ? <video key={x.id} src={x.url} controls autoPlay loop playsInline />
          : <img key={x.id} src={x.url} alt={x.prompt ?? ''} />}
      </div>
      <div className="lightbox-meta" onClick={(e) => e.stopPropagation()}>
        <p>
          {heading ? heading(sel) : sel ? t('Startbild', 'Start image') : t('Variante', 'Variant')}
          {items.length > 1 && <span className="muted"> · {index + 1}/{items.length}</span>}
          {sel && <span className="flow-chip ok st-tv-chip">{t('gewählt', 'chosen')}</span>}
        </p>
        {x.prompt && <p className="muted small st-tv-prompt">{x.prompt}</p>}
        <div className="lightbox-actions">
          {items.length > 1 && (
            <button type="button" className="btn small ghost" disabled={index === 0} onClick={() => onIndex(index - 1)}
              title={t('Vorheriges (Pfeil links)', 'Previous (left arrow)')}>←</button>
          )}
          <button type="button" className={sel ? 'btn small ghost' : 'btn small'} disabled={sel} onClick={() => onPick(x.id)}
            title={pickLabel ? `${pickLabel} (Enter)` : t('Dieses Bild als Startbild der Szene (Enter)', 'Use this image as the start image of the scene (Enter)')}>
            {sel ? t('Gewählt', 'Chosen') : pickLabel ?? t('Als Startbild wählen', 'Use as start image')}
          </button>
          {items.length > 1 && (
            <button type="button" className="btn small ghost" disabled={index === last} onClick={() => onIndex(index + 1)}
              title={t('Nächstes (Pfeil rechts)', 'Next (right arrow)')}>→</button>
          )}
          <button type="button" className="btn small ghost" onClick={onClose}>{t('Schließen (Esc)', 'Close (Esc)')}</button>
        </div>
      </div>
    </div>
  )
}

function StartImage({ p, s, models, active, update, flow, eta }: {
  p: StudioProject
  s: StudioScene
  models: ModelInfo[]
  active: Props['active']
  update: (fields: Record<string, unknown>) => void
  /** Startbild-Aufträge des Studios (seit 0.5.42): laufen weiter, wenn man eine andere Szene wählt */
  flow?: SceneFlow
  /** geschätzte Zeit für zwei Varianten: „≈ 40 s“ */
  eta?: string
}) {
  const id: string | null = s.params?.image_asset_id || null
  const model = models.find((m) => m.id === (s.model_id || active?.video))
  const use = model ? startImageUse(model) : 'optional'
  const [open, setOpen] = useState(false)
  const [over, setOver] = useState(false)
  // Vollbild (seit 1.9.5): welches Bild groß zu sehen ist, null = zu
  const [viewAt, setViewAt] = useState<number | null>(null)
  const set = (v: string | null) => update({ params: { image_asset_id: v } })
  // Varianten: Klick wählt, Doppelklick zeigt groß (viewItems: das Startbild vorn, dann die übrigen Varianten; erst
  // beim Doppelklick gelesen, also nach dem Rendern)
  const variantClick = useClickOrDouble<string>((v) => set(v),
    (v) => setViewAt(Math.max(0, viewItems.findIndex((x) => x.id === v))))
  // „Startbild erzeugen“ (seit 0.5.30): zwei Varianten wie im Assistenten, die erste wird gleich das Startbild
  const [gen, setGen] = useState<{ busy: boolean; error: string | null; variants: Asset[] }>({ busy: false, error: null, variants: [] })
  const latest = useRef(p)  // der neueste Stand des Projekts, wenn die Bilder nach rund einer Minute kommen
  latest.current = p
  const generate = async () => {
    const before = s.params?.image_asset_id ?? null
    setGen({ busy: true, error: null, variants: [] })
    try {
      const job = await api.studioStartImage(p.id, s.id)
      for (;;) {
        const j = await api.job(job.id)
        if (j.status === 'done') break
        if (j.status === 'error' || j.status === 'cancelled') throw new Error(j.error || j.status)
        await new Promise((r) => setTimeout(r, 1500))
      }
      const variants = await api.jobAssets(job.id)
      // Startbild nur setzen, wenn inzwischen kein anderes gewählt wurde (vorher überschrieb das Ergebnis die Wahl)
      const now = latest.current.scenes.find((x) => x.id === s.id)
      // die Variante mit sauberem Gesicht (seit 1.9.1: die erste, außer ihr Gesicht ist zu klein)
      const pick = bestStart(variants)
      if (pick && (!now || (now.params?.image_asset_id ?? null) === before)) set(pick.id)
      setGen({ busy: false, error: null, variants })
    } catch (e) {
      setGen({ busy: false, error: e instanceof Error ? e.message : String(e), variants: [] })
    }
  }
  // Mit dem Studio (Konzept „NVAI im Fluss“) gehört der Auftrag ihm: Zustand, Varianten und Fehler kommen von dort
  const shared = flow ? flow.startRuns[s.id] : undefined
  const busy = flow ? shared?.status === 'running' : gen.busy
  const error = flow ? (shared?.status === 'error' ? shared.error ?? t('Fehler', 'Error') : null) : gen.error
  const variants = flow ? (shared?.status === 'done' ? shared.variants : []) : gen.variants
  const start = flow ? () => flow.onStartImages([s.id]) : generate
  const accept = (e: RDragEvent) => {
    if (!e.dataTransfer.types.includes(ASSET_MIME)) return
    e.preventDefault()
    e.dataTransfer.dropEffect = 'copy'
    setOver(true)
  }
  const drop = (e: RDragEvent) => {
    setOver(false)
    const raw = e.dataTransfer.getData(ASSET_MIME)
    if (!raw) return
    e.preventDefault()
    const dropped = JSON.parse(raw) as { id: string; kind: string | null }
    if (dropped.kind === 'image') set(dropped.id)
  }
  if (use === null && !id) {
    return <p className="muted small">{t(`${model?.name ?? 'Dieses Modell'} nimmt kein Startbild.`, `${model?.name ?? 'This model'} takes no start image.`)}</p>
  }
  const a = id ? p.assets[id] : undefined
  const chained = !!(s.chain_from || s.chain_marker)
  // Im Vollbild: das Startbild und die erzeugten Varianten
  const viewItems = [...(id && a ? [{ id, url: a.url, prompt: a.prompt }] : []),
    ...variants.filter((v) => v.id !== id).map((v) => ({ id: v.id, url: v.url, prompt: v.prompt }))]
  return (
    <div className="st-field">
      <span>{t('Startbild', 'Start image')}{use === 'required' ? ` ${t('(nötig)', '(required)')}` : ''}</span>
      {/* Großansicht per Klick auf die Fläche: das Bild selbst hat pointer-events: none (Ziehen und Ablegen), daher
          wirkte ein Klick darauf nie (Nutzer 13.12.2026: „start image soll auch gross angeschaut werden können“) */}
      <div className={`st-start${over ? ' st-over' : ''}${a ? ' st-start-has' : ''}`} onDragOver={accept} onDragEnter={accept}
        onDragLeave={() => setOver(false)} onDrop={drop} onClick={a ? () => setViewAt(0) : undefined}
        title={a ? t('Klick: groß ansehen', 'Click: view large') : undefined}>
        {id
          ? (a ? <><img src={a.url} alt="" /><span className="st-take-zoom" aria-hidden="true">⛶</span></>
            : <span className="warn-text small">{t('Das Bild fehlt (gelöscht?).', 'The image is missing (deleted?).')}</span>)
          : <span className="small">{t('Bild aus dem Material hierher ziehen', 'Drag an image from the media here')}</span>}
      </div>
      <div className="st-start-actions">
        <button className="btn small ghost" onClick={() => setOpen((x) => !x)}>
          {open ? t('Auswahl schließen', 'Close the selection') : t('Auswählen oder hochladen …', 'Choose or upload …')}
        </button>
        {id && <button className="btn small ghost" onClick={() => set(null)}>{t('Entfernen', 'Remove')}</button>}
        {use !== null && !chained && (
          <button className="btn small ghost" disabled={busy || !s.prompt.trim()} onClick={start}
            title={t('Zwei Varianten aus dem Prompt der Szene, wie die Startbilder des Assistenten: mit den Figuren der Szene (ihre LoRAs), ohne die Sätze über Ton, ohne schwarze Balken. Beide landen im Projektordner; die erste wird das Startbild.',
              'Two variants from the scene prompt, like the start images of the assistant: with the characters of the scene (their LoRAs), without the sentences about sound, without black bars. Both go into the project folder; the first becomes the start image.')}>
            {busy ? t('Erzeugt zwei Varianten …', 'Generating two variants …') : t('Startbild erzeugen', 'Generate start image')}
            {!busy && eta && <span className="flow-eta">&nbsp;· {eta}</span>}
          </button>
        )}
      </div>
      {error && <span className="warn-text small">{error}</span>}
      {viewAt !== null && viewItems.length > 0 && (
        <ImageViewer items={viewItems} index={Math.min(viewAt, viewItems.length - 1)} chosen={id ? [id] : []} onIndex={setViewAt}
          onPick={(v) => set(v)} onClose={() => setViewAt(null)} />
      )}
      {variants.length > 1 && (
        <div className="st-takes st-start-grid">
          {variants.map((x) => (
            <button key={x.id} className={`st-take${x.id === id ? ' st-sel' : ''}`}
              title={`${assetLabel(x)}\n${t('Klick wählt, Doppelklick zeigt es groß', 'Click to choose, double-click to view it large')}`}
              onClick={(e) => variantClick.click(e, x.id)} onDoubleClick={() => variantClick.double(x.id)}>
              <img src={x.thumb_url || x.url} alt="" />
              <span className="st-take-zoom" title={t('Groß ansehen (auch: Doppelklick)', 'View large (also: double-click)')}
                onClick={(e) => { e.stopPropagation(); variantClick.double(x.id) }}>⛶</span>
            </button>
          ))}
        </div>
      )}
      {open && (
        <FolderPick home={p.folder ?? ''} media="image" selected={id ? [id] : []} room={1}
          pickLabel={t('Als Startbild wählen', 'Use as start image')}
          onPick={(picked) => { if (picked.length) { set(picked[picked.length - 1]); setOpen(false) } }} />
      )}
      {s.params?.reframe && <Reframe p={p} s={s} />}
      {/* Die Erklärung des Wegs steht seit 0.5.42 am Knopf „Startbild“ der Wegwahl; hier nur, was nicht passt */}
      {(chained || use === null) && (
        <span className="small">
          {chained
            ? t('Der Anschluss hat Vorrang: Der Clip beginnt mit dem Ende der Szene davor.', 'The chain comes first: the clip begins with the end of the scene before.')
            : t('Dieses Modell nimmt kein Startbild; es bleibt hier unbenutzt.', 'This model takes no start image; it stays unused here.')}
        </span>
      )}
    </div>
  )
}

/** Ausschnitt aus dem abgenommenen Bild (seit 1.9.5, „Fassung in anderem Format“): das Quellbild mit dem Rahmen,
 * ein Regler entlang der Schiebeachse; „Hier neu schneiden“ schärft wieder mit SeedVR2 und setzt das Ergebnis als
 * Startbild ein. Warnt, wenn am Rand viel Bild liegt oder kein Gesicht ganz drin ist: Angeschnittenes erfindet das
 * Videomodell, sobald es ins Bild kommt (Nutzer 11.12.2026: „es soll komplett zu sehen sein“). */
function Reframe({ p, s }: { p: StudioProject; s: StudioScene }) {
  const info = (s.params?.reframe ?? {}) as {
    source?: string; box?: number[]; size?: number[]; axis?: string; center?: number | null
    cut?: { start?: boolean; end?: boolean; faces_outside?: boolean }; sharp?: string | null; error?: string
  }
  const [pos, setPos] = useState(Math.round((info.center ?? 0.5) * 100))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => { setPos(Math.round((info.center ?? 0.5) * 100)) }, [info.center, s.id])
  if (info.error) {
    return <span className="warn-text small">{t('Ausschnitt nicht möglich: ', 'Crop failed: ')}{info.error}</span>
  }
  if (!info.source || !info.box || !info.size) return null
  const [, , w, h] = info.box
  const [cols, rows] = info.size
  const axisX = info.axis !== 'y'
  const span = axisX ? cols - w : rows - h
  const start = Math.round((pos / 100) * Math.max(span, 0))
  const frame = axisX
    ? { left: `${(start / cols) * 100}%`, top: '0%', width: `${(w / cols) * 100}%`, height: '100%' }
    : { left: '0%', top: `${(start / rows) * 100}%`, width: '100%', height: `${(h / rows) * 100}%` }
  const src = p.assets[info.source]
  const cut = info.cut ?? {}
  const apply = async (center: number | null) => {
    setBusy(true)
    setError(null)
    try {
      await api.studioReframe(p.id, s.id, center)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="st-reframe">
      <span>{t('Ausschnitt aus dem abgenommenen Bild', 'Crop of the approved picture')}</span>
      {src && (
        <div className="st-reframe-src">
          <img src={src.url} alt="" />
          <div className="st-reframe-box" style={frame} />
        </div>
      )}
      {span > 0 && (
        <input type="range" min={0} max={100} value={pos} onChange={(e) => setPos(Number(e.target.value))}
          aria-label={t('Lage des Ausschnitts', 'Position of the crop')} />
      )}
      <div className="st-start-actions">
        <button className="btn small" disabled={busy || span <= 0} onClick={() => { void apply(pos / 100) }}
          title={t('Schneidet an dieser Stelle neu, schärft mit SeedVR2 und setzt das Ergebnis als Startbild ein',
            'Cuts again at this place, sharpens with SeedVR2 and sets the result as the start image')}>
          {busy ? t('Schneidet …', 'Cutting …') : t('Hier neu schneiden', 'Cut here')}
        </button>
        <button className="btn small ghost" disabled={busy} onClick={() => { void apply(null) }}
          title={t('Lage wieder selbst wählen lassen (Gesichter, sonst die Stelle mit den meisten Details)',
            'Let the Studio choose the place again (faces, otherwise the spot with the most detail)')}>
          {t('Automatisch', 'Automatic')}
        </button>
      </div>
      {!info.sharp && <span className="small muted">{t('Wird mit SeedVR2 geschärft …', 'Being sharpened with SeedVR2 …')}</span>}
      {(cut.start || cut.end) && (
        <span className="warn-text small">
          {t('Am Rand des Ausschnitts liegt viel Bild: Prüfe, ob das Motiv ganz drin ist. Angeschnittenes erfindet das Videomodell, sobald es ins Bild kommt.',
            'A lot of picture sits on the edge of the crop: check that the subject is whole. The video model invents what is cut off as soon as it moves in.')}
        </span>
      )}
      {cut.faces_outside && (
        <span className="warn-text small">
          {t('Kein Gesicht liegt ganz im Ausschnitt: den Rahmen auf die Person schieben.', 'No face is whole in the crop: move the frame onto the person.')}
        </span>
      )}
      {error && <span className="warn-text small">{error}</span>}
    </div>
  )
}

/** Die Liste zum Wählen (seit 1.9.4; Nutzer: „ich will auch in anderen ordnern suchen oder hochladen können“): zuerst
 * der Projektordner, dazu andere Ordner, der Verlauf oder alle, eine Suche über alles, Hochladen in den Projektordner
 * und je 60 weitere. Ein Ladefehler steht da, statt als „nichts Passendes“ zu erscheinen. */
function FolderPick({ home, media, selected, room, onPick, pickLabel }: {
  /** Projektordner ('' = keiner) */
  home: string
  media: 'image' | 'video'
  selected: string[]
  /** so viele Dateien nimmt ein Hochladen höchstens; 0 = schon voll */
  room: number
  /** gewählte oder hochgeladene IDs, in dieser Reihenfolge */
  onPick: (ids: string[]) => void
  /** Knopf in der Großansicht (Vorgabe „Wählen“) */
  pickLabel?: string
}) {
  const PAGE = 60
  const ALL = '*'  // kein Ordnername (Windows erlaubt * nicht)
  const [where, setWhere] = useState(home)
  const [typed, setTyped] = useState('')
  const [q, setQ] = useState('')
  const [list, setList] = useState<Asset[] | null>(null)
  const [more, setMore] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [folders, setFolders] = useState<AssetFolder[]>([])
  const [uploading, setUploading] = useState(false)
  // Groß ansehen (Nutzer 13.12.2026: „die auswahl Liste qwetscht die vorschau Bilder vertikal zusammen … so sehe ich es
  // schlecht“): Doppelklick oder ⛶, blättern mit ← →, wählen mit Enter
  const [view, setView] = useState<number | null>(null)
  const itemClick = useClickOrDouble<number>((i) => { const x = list?.[i]; if (x) onPick([x.id]) }, (i) => setView(i))
  useEffect(() => {
    const id = window.setTimeout(() => setQ(typed.trim()), 300)
    return () => window.clearTimeout(id)
  }, [typed])
  const page = (offset: number) => api.assetPage({ media, limit: PAGE, offset,
    ...(q ? { q } : where === ALL ? {} : { folder: where }) })
  useEffect(() => {
    let alive = true
    setList(null)
    setError(null)
    page(0)
      .then((found) => { if (alive) { setList(found); setMore(found.length === PAGE) } })
      .catch((e) => { if (alive) { setList([]); setMore(false); setError(String((e as Error)?.message ?? e)) } })
    return () => { alive = false }
  }, [media, where, q])
  useEffect(() => {
    let alive = true
    api.assetFolders().then((f) => { if (alive) setFolders(f) }).catch(() => {})
    return () => { alive = false }
  }, [])
  const loadMore = () => {
    if (!list) return
    page(list.length)
      .then((found) => {
        setList((l) => [...(l ?? []), ...found.filter((x) => !(l ?? []).some((y) => y.id === x.id))])
        setMore(found.length === PAGE)
      })
      .catch((e) => setError(String((e as Error)?.message ?? e)))
  }
  const upload = async (files: FileList | null) => {
    if (!files?.length) return
    if (room < 1) {
      setError(t('Schon voll: erst eines entfernen.', 'Already full: remove one first.'))
      return
    }
    setUploading(true)
    setError(null)
    const got: string[] = []
    try {
      for (const file of Array.from(files).slice(0, room)) {
        const a = await api.upload(file, home || undefined)
        setList((l) => [a, ...(l ?? [])])
        got.push(a.id)
      }
    } catch (err) {
      setError(String((err as Error)?.message ?? err))
    } finally {
      setUploading(false)
      if (got.length) onPick(got)
    }
  }
  const others = folders.filter((f) => f.path !== home)
  const nothing = q
    ? t('Die Suche findet nichts Passendes.', 'The search finds nothing suitable.')
    : where === home && home
      ? t('Im Projektordner liegt noch nichts Passendes: oben einen anderen Ordner wählen, suchen oder hochladen.',
          'There is nothing suitable in the project folder yet: pick another folder above, search or upload.')
      : t('Hier liegt nichts Passendes.', 'There is nothing suitable here.')
  const picture = (x: { url: string; thumb_url?: string | null }) => media === 'video'
    ? <VideoStill url={x.url} />
    : <img src={x.thumb_url || x.url} alt="" loading="lazy" />
  return (
    <>
      <div className="st-pick-bar">
        <select value={q ? '' : where} disabled={!!q} onChange={(e) => setWhere(e.target.value)}
          title={t('Wo gesucht wird', 'Where to look')}>
          {home && <option value={home}>{t('Projektordner', 'Project folder')}</option>}
          <option value="">{t('Verlauf (oberste Ebene)', 'History (top level)')}</option>
          {others.map((f) => <option key={f.path} value={f.path}>{f.project_name || f.name} ({f.items})</option>)}
          <option value={ALL}>{t('Alle Ordner, neueste zuerst', 'All folders, newest first')}</option>
        </select>
        <input type="search" value={typed} onChange={(e) => setTyped(e.target.value)}
          placeholder={t('In allem suchen (Prompt, Dateiname) …', 'Search everything (prompt, file name) …')} />
        <label className={`btn small ghost${uploading ? ' disabled' : ''}`}
          title={t('In den Projektordner hochladen und gleich wählen', 'Upload into the project folder and pick it right away')}>
          {uploading ? t('Lädt hoch …', 'Uploading …') : t('Hochladen …', 'Upload …')}
          <input type="file" hidden multiple={room > 1} accept={media === 'video' ? 'video/*' : 'image/*'} disabled={uploading}
            onChange={(e) => { void upload(e.target.files); e.target.value = '' }} />
        </label>
      </div>
      {error && <span className="warn-text small">{t('Laden fehlgeschlagen: ', 'Loading failed: ')}{error}</span>}
      {list === null
        ? <span className="small">{t('Lädt …', 'Loading …')}</span>
        : list.length === 0
          ? (!error && <span className="small">{nothing}</span>)
          : (
            <>
              <div className="st-takes st-start-grid">
                {list.map((x, i) => (
                  <button key={x.id} type="button" className={`st-take${selected.includes(x.id) ? ' st-sel' : ''}`}
                    title={`${assetLabel(x)}\n${t('Klick wählt, Doppelklick zeigt es groß', 'Click to choose, double-click to view it large')}`}
                    onClick={(e) => itemClick.click(e, i)} onDoubleClick={() => itemClick.double(i)}>
                    {picture(x)}
                    <span className="st-take-zoom" title={t('Groß ansehen (auch: Doppelklick)', 'View large (also: double-click)')}
                      onClick={(e) => { e.stopPropagation(); itemClick.double(i) }}>⛶</span>
                  </button>
                ))}
              </div>
              {more && (
                <button type="button" className="btn small ghost" onClick={loadMore}>
                  {t(`Weitere ${PAGE} laden`, `Load ${PAGE} more`)}
                </button>
              )}
            </>
          )}
      {view !== null && list && view < list.length && (
        <ImageViewer items={list.map((x) => ({ id: x.id, url: x.url, prompt: assetLabel(x), video: media === 'video' }))}
          index={view} chosen={selected} onIndex={setView} onClose={() => setView(null)} onPick={(v) => onPick([v])}
          pickLabel={pickLabel ?? t('Wählen', 'Choose')}
          heading={() => (media === 'video' ? t('Video', 'Video') : t('Bild', 'Image'))} />
      )}
    </>
  )
}

/** Bilder oder Videos wählen: aus dem Material hierher ziehen oder aus der Liste (FolderPick). Mit `max` 1 ersetzt die
 * neue Wahl die alte; 0 heißt, das Modell nimmt keine (dann nur noch entfernen). */
function AssetPicker({ p, media, ids, max, label, empty, onChange }: {
  p: StudioProject
  media: 'image' | 'video'
  ids: string[]
  max: number
  label: string
  empty: string
  onChange: (ids: string[]) => void
}) {
  const [open, setOpen] = useState(false)
  const [over, setOver] = useState(false)
  const add = (picked: string[]) => {
    if (!picked.length) return
    if (max === 1) {
      onChange([picked[picked.length - 1]])
      setOpen(false)
    } else onChange([...ids, ...picked.filter((x) => !ids.includes(x))].slice(0, max))
  }
  const accept = (e: RDragEvent) => {
    if (max < 1 || !e.dataTransfer.types.includes(ASSET_MIME)) return
    e.preventDefault()
    e.dataTransfer.dropEffect = 'copy'
    setOver(true)
  }
  const drop = (e: RDragEvent) => {
    setOver(false)
    const raw = e.dataTransfer.getData(ASSET_MIME)
    if (!raw || max < 1) return
    e.preventDefault()
    const dropped = JSON.parse(raw) as { id: string; kind: string | null }
    if (dropped.kind === media) add([dropped.id])
  }
  const picture = (x: { url: string; thumb_url?: string | null }) => media === 'video'
    ? <VideoStill url={x.url} />
    : <img src={x.thumb_url || x.url} alt="" loading="lazy" />
  return (
    <div className="st-field">
      <span>{label}{max > 1 ? ` (${ids.length}/${max})` : ''}</span>
      <div className={`st-drop${over ? ' st-over' : ''}`} onDragOver={accept} onDragEnter={accept}
        onDragLeave={() => setOver(false)} onDrop={drop}>
        {ids.length === 0 ? <span className="small">{empty}</span> : (
          <div className="st-takes">
            {ids.map((id) => {
              const a = p.assets[id]
              return (
                <button key={id} type="button" className="st-take" onClick={() => onChange(ids.filter((x) => x !== id))}
                  title={t('Klick entfernt es', 'Click to remove it')}>
                  {a ? picture(a) : <span className="warn-text small">{t('fehlt', 'missing')}</span>}
                  <span className="st-take-x">✕</span>
                </button>
              )
            })}
          </div>
        )}
      </div>
      {max > 0 && (
        <div className="st-start-actions">
          <button type="button" className="btn small ghost" onClick={() => setOpen((x) => !x)}>
            {open ? t('Auswahl schließen', 'Close the selection') : t('Auswählen oder hochladen …', 'Choose or upload …')}
          </button>
        </div>
      )}
      {open && max > 0 && (
        <FolderPick home={p.folder ?? ''} media={media} selected={ids} room={max === 1 ? 1 : max - ids.length} onPick={add}
          pickLabel={max === 1 ? t('Wählen', 'Choose') : t('Hinzufügen', 'Add')} />
      )}
    </div>
  )
}

/** Feineinstellung einer Szene (seit 0.5.42; vorher „Vorlagen und Zusätze“, 0.5.40/0.5.41): Qualität, Faktor der
 * Zeitlupe, 48 fps, LoRAs mit Stärke und der Seed als Zahl. Die Schalter oben („Was … dazu kann“) setzen dieselben
 * Felder; Weg, Endbild, Layout, Referenzen und Ton stehen sichtbar oben. Ohne eigene Wahl gilt das Projekt bzw. das
 * Modell. */
function SceneFine({ p, s, model, models, update }: {
  p: StudioProject
  s: StudioScene
  model?: ModelInfo
  models: ModelInfo[]
  update: (fields: Record<string, unknown>) => void
}) {
  const picture = s.lane === 'video'
  const still = s.kind === 'image'
  const f = model?.features
  const params = s.params ?? {}
  const end: string | null = params.end_image_asset_id || null
  const guide: string | null = params.guide_asset_id || null
  const loop = !!params.loop
  const ltx = picture && !still && model?.family === 'ltx25'
  const noDfr = !!end || loop || !!guide
  const quality: string = params.quality ?? ''
  const projectDfr = (p.settings.video_quality ?? 'dfr') === 'dfr' && !!f?.dfr
  const dfr = !noDfr && (quality ? quality === 'dfr' : projectDfr)
  const speed = Number(params.motion_speed ?? 1)
  const loras: { model_id: string; strength: number }[] = params.loras ?? []
  const fitting = picture ? models.filter((m) => m.kind === 'lora' && m.installed && (model?.lora_bases ?? []).includes(m.family)) : []
  const loraName = (id: string) => models.find((m) => m.id === id)?.name ?? id
  const seed = params.seed ?? null
  const set = (fields: Record<string, unknown>) => update({ params: fields })
  return (
    <>
      {ltx && (
        <>
          <div className="st-grid2">
            <label className="st-field">
              <span>{t('Qualität', 'Quality')}</span>
              <select value={noDfr ? 'standard' : quality} disabled={noDfr}
                onChange={(e) => set({ quality: e.target.value || null, ...(e.target.value === 'dfr' ? {} : { temporal_upscale: null }) })}>
                <option value="">{projectDfr ? t('wie im Projekt (DFR)', 'as in the project (DFR)') : t('wie im Projekt (Standard)', 'as in the project (standard)')}</option>
                <option value="standard">{t('Standard', 'Standard')}</option>
                <option value="dfr" disabled={!f?.dfr}>{t('Höchste Qualität (DFR)', 'Best quality (DFR)')}</option>
              </select>
            </label>
            {f?.motion_speed && (
              <label className="st-field">
                <span>{t('Zeitlupe', 'Slow motion')}</span>
                <select value={speed} onChange={(e) => set({ motion_speed: Number(e.target.value) < 1 ? Number(e.target.value) : null })}>
                  {([[1, t('aus (Echtzeit)', 'off (real time)')], [0.5, '2×'], [0.2, '5×'], [0.1, '10×'], [0.05, '20×'],
                    [0.025, '40×']] as [number, string][]).map(([v, label]) => <option key={v} value={v}>{label}</option>)}
                </select>
              </label>
            )}
          </div>
          {f?.fast_decode && (
            <label className="st-check" title={t('Schnell: Das Faltungs-VAE dekodiert 5 s in 1080p in rund 33 statt 77 s (720p: 16 statt 34 s), das Bild wird '
            + 'etwas kontrastreicher. Genau: der Diffusions-Decoder von LTX-2.5. Beide ohne Nähte.',
          'Fast: the convolutional VAE decodes 5 s at 1080p in about 33 instead of 77 s (720p: 16 instead of 34 s), '
            + 'the picture becomes a little more contrasty. Exact: the diffusion decoder of LTX-2.5. Both without seams.')}>
              <input type="checkbox" checked={!!params.fast_decode}
                onChange={(e) => set({ fast_decode: e.target.checked ? true : null })} />
              <span>{t('Schnell dekodieren (Faltungs-VAE, etwas kontrastreicher)', 'Fast decoding (convolutional VAE, a little more contrasty)')}</span>
            </label>
          )}
          {f?.img_compression != null && (
            <label className="st-field" title={t('Kompression des Startbilds, bevor LTX es animiert (0–100). Höher löst das Video stärker vom Startbild: Mit 33 statt 18 bewegte es sich an drei Fahrzeug-Einstellungen 1,3- bis 2,7-mal so stark, der Hintergrund bis 3,5-mal, ohne neue Verformungen. Hilft vor allem bei vielen bewegten Dingen im Bild. 0 hält sich am engsten an das Startbild.',
              'Compression of the start image before LTX animates it (0–100). Higher detaches the video more from the start image: with 33 instead of 18 it moved 1.3 to 2.7 times as much on three vehicle shots, the background up to 3.5 times, without new deformations. Helps most with many moving things in the picture. 0 stays closest to the start image.')}>
              <span>{t('Startbild-Kompression', 'Start image compression')}</span>
              <input type="number" min={0} max={100} step={1} value={params.img_compression ?? f.img_compression}
                onChange={(e) => {
                  const v = e.target.value === '' ? null : Math.max(0, Math.min(100, Math.round(Number(e.target.value))))
                  set({ img_compression: v == null || v === f.img_compression ? null : v })
                }} />
            </label>
          )}
          {dfr && f?.temporal_upscale && (
            <label className="st-check">
              <input type="checkbox" checked={!!params.temporal_upscale}
                onChange={(e) => set(e.target.checked ? { temporal_upscale: true, quality: 'dfr' } : { temporal_upscale: null })} />
              <span>{t('48 fps (zeitlich verdoppelt, langsamer)', '48 fps (temporal upscale, slower)')}</span>
            </label>
          )}
          <p className="muted small">{noDfr
            ? t('Mit Endbild, Schleife oder Layout rechnet LTX-2.5 im Standardweg.', 'With an end image, a loop or a layout, LTX-2.5 renders the standard way.')
            : t('DFR: über die ganze Länge scharf, rund doppelt so lang.', 'DFR: sharp over the whole clip, about twice the time.')}</p>
          {speed < 1 && (
            <p className="muted small">{t('Zeitlupe: mit der LoRA „Slow Motion Control“ und einem Startbild.', 'Slow motion: with the "Slow Motion Control" LoRA and a start image.')}</p>
          )}
        </>
      )}
      {(fitting.length > 0 || loras.length > 0) && (
        <div className="st-field">
          <span>{t('LoRAs dieser Szene', 'LoRAs of this scene')}</span>
          {loras.map((l) => {
            const m = models.find((x) => x.id === l.model_id)
            const fits = fitting.some((x) => x.id === l.model_id)
            return (
              <div key={l.model_id} className="st-lora-row">
                <span className="st-lora-name" title={m?.trigger ? t(`Trigger: ${m.trigger}`, `Trigger: ${m.trigger}`) : ''}>
                  <span>{loraName(l.model_id)}</span>
                  {!fits && <span className="warn-text small">{m?.installed ? t('passt nicht zum Modell', 'does not fit the model') : t('fehlt', 'missing')}</span>}
                </span>
                <StrengthInput value={l.strength}
                  onCommit={(v) => set({ loras: loras.map((x) => (x.model_id === l.model_id ? { ...x, strength: v } : x)) })} />
                <button type="button" className="btn small ghost" title={t('LoRA entfernen', 'Remove LoRA')}
                  onClick={() => set({ loras: loras.filter((x) => x.model_id !== l.model_id) })}>✕</button>
              </div>
            )
          })}
          <select value="" onChange={(e) => e.target.value && set({ loras: [...loras, { model_id: e.target.value, strength: models.find((m) => m.id === e.target.value)?.features?.strength ?? 0.8 }] })}>
            <option value="">{t('+ LoRA hinzufügen …', '+ Add LoRA …')}</option>
            {fitting.filter((m) => !loras.some((l) => l.model_id === m.id)).map((m) => (
              <option key={m.id} value={m.id}>{loraName(m.id)}</option>
            ))}
          </select>
        </div>
      )}
      {model && (
        <Field label={t('Seed (leer = zufällig)', 'Seed (empty = random)')} value={seed === null ? '' : String(seed)}
          onCommit={(v) => { const n = Number.parseInt(v, 10); set({ seed: Number.isFinite(n) && n >= 0 ? n : null }) }} />
      )}
    </>
  )
}

/** Aufnahmen im Projekt, die als Stimmvorlage taugen (Ton, Video, hochgeladene Ton- und Videodateien) */
function recordingsOf(p: StudioProject) {
  return Object.entries(p.assets).filter(([, a]) => a.kind === 'audio' || a.kind === 'video'
    || (a.kind === 'upload' && /\.(wav|mp3|flac|ogg|m4a|aac|opus|mp4|mov|mkv|webm)$/i.test(a.url)))
}

/** Woher die Stimme einer Figur kommt, in einem Satz */
function voiceSummary(p: StudioProject, c: StudioCharacter, sceneId?: string): string {
  if (c.voice_from && c.voice_from !== sceneId) {
    return t(`Stimme wie der Take von „${sceneName(p, c.voice_from)}“.`, `Voice like the take of "${sceneName(p, c.voice_from)}".`)
  }
  if (c.voice_asset_id) {
    const a = p.assets[c.voice_asset_id]
    return t(`Stimme aus der Aufnahme „${(a?.prompt || c.voice_asset_id).slice(0, 40)}“.`,
      `Voice from the recording "${(a?.prompt || c.voice_asset_id).slice(0, 40)}".`)
  }
  return c.voice
    ? t(`Stimme: ${c.voice}`, `Voice: ${c.voice}`)
    : t('Ohne Beschreibung: das Modell wählt eine Stimme.', 'No description: the model picks a voice.')
}

/** Figuren im Bild (seit 0.5.24): ihre LoRAs, die zum Modell der Szene passen, und deren Trigger-Wörter kommen in den
 * Auftrag. Videoszenen mit LTX-2.5 können dazu den Satz einer Sprecher-Szene als Ton nehmen: Er wird zuerst in der
 * Stimme seiner Figur gesprochen, das Video folgt ihm mit den Lippen. */
function SceneCharacters({ p, s, models, active, update, hint = true }: {
  p: StudioProject
  s: StudioScene
  models: ModelInfo[]
  active: Props['active']
  update: (fields: Record<string, unknown>) => void
  /** false: ohne Figuren nichts zeigen (der Hinweis steht dann unter „Feineinstellung“) */
  hint?: boolean
}) {
  // Karten mit Bildern wählt der Abschnitt „Charakterkarten“ (unter dem Prompt); hier nur Figuren aus LoRA und Stimme
  const chars = (p.characters ?? []).filter((c) => !(c.images ?? []).length)
  const params = s.params || {}
  const chosen: string[] = params.characters ?? []
  const model = models.find((m) => m.id === (s.model_id || active?.[s.kind === 'image' ? 'image' : 'video']))
  const bases = model?.lora_bases ?? []
  const fits = (c: StudioCharacter) => c.loras.some((l) => {
    const m = models.find((x) => x.id === l.model_id)
    return !!m && m.installed && bases.includes(m.family)
  })
  const voices = p.scenes.filter((x) => x.lane === 'voice')
  const speaks = s.kind === 'video' && !!model?.features?.audio_input
  const nameOf = (id?: string) => chars.find((c) => c.id === id)?.name
  if (chars.length === 0 && !(speaks && params.audio_from)) {
    if (!hint) return null
    return (
      <p className="muted small">
        {t('Figuren (Aussehen per LoRA, eigene Stimme) legst du in den Projekteinstellungen an: dafür im Leeren klicken.',
          'Characters (look via LoRA, their own voice) are set up in the project settings: click an empty spot.')}
      </p>
    )
  }
  return (
    <>
      {chars.length > 0 && (
        <div className="st-field">
          <span>{t('Figuren im Bild', 'Characters in the picture')}</span>
          {chars.map((c) => (
            <label key={c.id} className="st-check">
              <input type="checkbox" checked={chosen.includes(c.id)}
                onChange={(e) => update({ params: { characters: e.target.checked ? [...chosen, c.id] : chosen.filter((x) => x !== c.id) } })} />
              <span>{c.name}</span>
              {chosen.includes(c.id) && !fits(c) && (
                <span className="warn-text small">{model
                  ? t(`keine LoRA für ${model.name}`, `no LoRA for ${model.name}`)
                  : t('keine passende LoRA', 'no matching LoRA')}</span>
              )}
            </label>
          ))}
        </div>
      )}
      {speaks && (
        <label className="st-field">
          <span>{t('Ton aus Sprecher-Szene', 'Sound from voice scene')}</span>
          <select value={params.audio_from ?? ''} onChange={(e) => update({ params: { audio_from: e.target.value || null } })}>
            <option value="">{t('keiner, LTX macht den Ton', 'none, LTX makes the sound')}</option>
            {voices.map((x) => (
              <option key={x.id} value={x.id}>
                {(x.title || x.prompt.slice(0, 40) || x.id) + (nameOf(x.params?.character) ? ` (${nameOf(x.params?.character)})` : '')}
              </option>
            ))}
          </select>
          <span className="small">
            {t('Der Satz wird zuerst gesprochen, in der Stimme seiner Figur; das Video folgt ihm mit den Lippen und wird so lang wie er. Beim Übernehmen kommt er nicht noch einmal in den Schnitt.',
              'The line is spoken first, in its character\'s voice; the video follows it with the lips and takes its length. Conform does not add it to the edit a second time.')}
          </span>
        </label>
      )}
    </>
  )
}

/** Stärke einer LoRA: gilt beim Verlassen des Feldes oder mit Enter (jede Änderung ist ein Befehl mit Rückgängig) */
function StrengthInput({ value, onCommit }: { value: number; onCommit: (v: number) => void }) {
  const [text, setText] = useState(decimal(String(value)))
  useEffect(() => setText(decimal(String(value))), [value])
  const commit = () => {
    const v = Number(text.replace(',', '.'))
    if (Number.isFinite(v) && v >= 0 && v <= 3 && v !== value) onCommit(Math.round(v * 100) / 100)
    else setText(decimal(String(value)))
  }
  return (
    <input className="st-strength" value={text} inputMode="decimal" title={t('Stärke 0 bis 3, meist 0,6 bis 1', 'Strength 0 to 3, usually 0.6 to 1')}
      onChange={(e) => setText(e.target.value)} onBlur={commit} onKeyDown={(e) => e.key === 'Enter' && commit()} />
  )
}

/** Eine Figur in den Projekteinstellungen: Name, Aussehen (LoRAs), Stimme */
function CharacterEditor({ p, c, models, onCommand, onShowModels }: {
  p: StudioProject
  c: StudioCharacter
  models: ModelInfo[]
  onCommand: Props['onCommand']
  onShowModels?: () => void
}) {
  const update = (fields: Record<string, unknown>) => onCommand('character.update', { id: c.id, ...fields })
  const loraModels = models.filter((m) => m.kind === 'lora' && m.installed)
  const voiceScenes = p.scenes.filter((x) => x.lane === 'voice')
  const recordings = recordingsOf(p)
  const source = c.voice_from ? 'scene' : c.voice_asset_id ? 'asset' : 'describe'
  const setSource = (v: string) => update({
    voice_from: v === 'scene' ? (voiceScenes.find((x) => x.params?.character === c.id)?.id ?? voiceScenes[0]?.id ?? null) : null,
    voice_asset_id: v === 'asset' ? (recordings[0]?.[0] ?? null) : null,
  })
  const label = (id: string) => {
    const m = models.find((x) => x.id === id)
    return m ? m.name.replace(/^.*\//, '').replace(/\.safetensors$/, '') : id
  }
  // Charakterblätter (seit 1.9.0): gewähltes Hauptbild und Art; Fahrzeuge, Requisiten und Gruppen sprechen nicht
  const kind = c.kind ?? 'person'
  const main = (c.images ?? []).find((i) => i.role === 'main' && i.chosen)
  const kindLabel = kind === 'vehicle' ? t('Fahrzeug', 'Vehicle') : kind === 'prop' ? t('Requisit', 'Prop')
    : kind === 'group' ? t('Gruppe', 'Group') : ''
  return (
    <details className="st-character">
      <summary>
        {main && p.assets[main.asset_id] && <img className="st-character-thumb" src={p.assets[main.asset_id].url} alt="" />}
        <strong>{c.name}</strong>
        <span className="muted small">
          {kindLabel ? `${kindLabel} · ` : ''}
          {c.loras.length ? c.loras.map((l) => label(l.model_id)).join(', ') : t('ohne LoRA', 'no LoRA')}
        </span>
      </summary>
      <Field label={t('Name', 'Name')} value={c.name} onCommit={(v) => v.trim() && update({ name: v.trim() })} />
      <div className="st-field">
        <span>{t('Aussehen (LoRAs; je Szene gilt, was zum Modell passt)', 'Look (LoRAs; each scene uses those that fit its model)')}</span>
        {c.loras.map((l) => {
          const m = models.find((x) => x.id === l.model_id)
          return (
            <div key={l.model_id} className="st-lora-row">
              <span className="st-lora-name" title={m?.trigger ? t(`Trigger: ${m.trigger}`, `Trigger: ${m.trigger}`) : ''}>
                <span>{label(l.model_id)}</span>
                <span className={m?.installed ? 'muted small' : 'warn-text small'}>
                  {m ? (m.installed ? (LORA_BASE_LABEL[m.family] ?? m.family) : t('nicht geladen', 'not downloaded')) : t('fehlt', 'missing')}
                </span>
              </span>
              <StrengthInput value={l.strength}
                onCommit={(v) => update({ loras: c.loras.map((x) => (x.model_id === l.model_id ? { ...x, strength: v } : x)) })} />
              <button className="btn small ghost" title={t('LoRA entfernen', 'Remove LoRA')}
                onClick={() => update({ loras: c.loras.filter((x) => x.model_id !== l.model_id) })}>✕</button>
            </div>
          )
        })}
        <select value="" onChange={(e) => e.target.value && update({ loras: [...c.loras, { model_id: e.target.value, strength: 0.8 }] })}>
          <option value="">{t('+ LoRA hinzufügen …', '+ Add LoRA …')}</option>
          {loraModels.filter((m) => !c.loras.some((l) => l.model_id === m.id)).map((m) => (
            <option key={m.id} value={m.id}>{label(m.id)} ({LORA_BASE_LABEL[m.family] ?? m.family})</option>
          ))}
        </select>
        {loraModels.length === 0 && (
          <span className="small">{t('Noch keine LoRA geladen: unter „Modelle“ suchen oder eine eigene LoRA-Datei hinzufügen.',
            'No LoRA downloaded yet: search under "Models" or add your own LoRA file.')}
          {onShowModels && (
            <>{' '}<button className="link-btn small" onClick={onShowModels}>{t('Unter „Modelle“ suchen', 'Search under “Models”')}</button></>
          )}</span>
        )}
      </div>
      {kind !== 'person' && (
        <p className="muted small">{t('Bilder und Ansichten dieser Karte: Generieren → Charakterblätter.', 'Pictures and views of this card: Generate → Character sheets.')}</p>
      )}
      {kind === 'person' && <>
      <label className="st-field">
        <span>{t('Stimme', 'Voice')}</span>
        <select value={source} onChange={(e) => setSource(e.target.value)}>
          <option value="describe">{t('beschreiben', 'describe')}</option>
          <option value="scene" disabled={voiceScenes.length === 0}>{t('wie der Take einer Sprecher-Szene …', 'like the take of a voice scene …')}</option>
          <option value="asset" disabled={recordings.length === 0}>{t('aus einer Aufnahme', 'from a recording')}</option>
        </select>
      </label>
      {source === 'describe' && (
        <Field
          label={t('Beschreibung der Stimme', 'Description of the voice')}
          value={c.voice}
          area
          rows={3}
          placeholder={t('z. B. eine tiefe, raue Männerstimme, etwa sechzig. Dieselbe Beschreibung klingt je Satz etwas anders: ist ein Satz gut, ihn als Vorlage wählen.',
            'e.g. a deep, rough male voice, about sixty. The same description sounds a little different per line: once a line is good, choose it as the reference.')}
          onCommit={(v) => update({ voice: v })}
        />
      )}
      {source === 'scene' && (
        <label className="st-field">
          <span>{t('Vorlage', 'Reference')}</span>
          <select value={c.voice_from ?? ''} onChange={(e) => update({ voice_from: e.target.value || null })}>
            {voiceScenes.map((x) => <option key={x.id} value={x.id}>{x.title || x.prompt.slice(0, 40) || x.id}</option>)}
          </select>
          <span className="small">{t('Deren gewählter Take gibt die Stimme für alle Sätze der Figur vor; ohne Take wird sie zuerst erzeugt (nach der Beschreibung).',
            'Its chosen take sets the voice for all of the character\'s lines; without a take it is generated first (from the description).')}</span>
        </label>
      )}
      {source === 'asset' && (
        <>
          <label className="st-field">
            <span>{t('Aufnahme', 'Recording')}</span>
            <select value={c.voice_asset_id ?? ''} onChange={(e) => update({ voice_asset_id: e.target.value || null })}>
              {recordings.map(([id, a]) => (
                <option key={id} value={id}>{a.kind === 'video' ? '▶ ' : '♪ '}{(a.prompt || id).slice(0, 50)}</option>
              ))}
            </select>
          </label>
          <Field
            label={t('Was darin gesagt wird (optional)', 'What is said in it (optional)')}
            value={c.voice_text}
            area
            rows={2}
            placeholder={t('wortgenau; dann auch Sprechweise und Betonung, sonst nur der Stimmklang',
              'word for word; then also the way of speaking, otherwise only the sound of the voice')}
            onCommit={(v) => update({ voice_text: v })}
          />
        </>
      )}
      <label className="st-field">
        <span>{t('Sprache', 'Language')}</span>
        <select value={c.language || 'auto'} onChange={(e) => update({ language: e.target.value })}>
          {SPEECH_LANGUAGES.map((l) => <option key={l.id} value={l.id}>{l.label}</option>)}
        </select>
      </label>
      </>}
      <div className="st-actions">
        <button className="btn small ghost danger-text" onClick={() => onCommand('character.delete', { id: c.id })}>
          {t('Figur löschen', 'Delete character')}
        </button>
      </div>
    </details>
  )
}

function ProjectProps({ p, models, onCommand, onShowModels }: {
  p: StudioProject; models: ModelInfo[]; onCommand: Props['onCommand']; onShowModels?: () => void
}) {
  const s = p.settings
  const fps = s.fps[0] / s.fps[1]
  const format = FORMATS.findIndex((f) => f.w === s.width && f.h === s.height)
  return (
    <div className="st-inspector">
      <h3>{t('Projekt', 'Project')}</h3>
      <Field label={t('Name', 'Name')} value={p.name} onCommit={(v) => v.trim() && onCommand('project.update', { name: v.trim() })} />
      {/* Musikvideo (seit 1.9.3): oben, sobald ein Song auf einer Tonspur liegt */}
      <SongPanel p={p} onCommand={onCommand} />
      <div className="st-grid2">
        <label className="st-field">
          <span>{t('Format', 'Format')}</span>
          <select
            value={format}
            onChange={(e) => {
              const f = FORMATS[Number(e.target.value)]
              if (f) onCommand('project.update', { width: f.w, height: f.h })
            }}
          >
            {format < 0 && <option value={-1}>{s.width} × {s.height}</option>}
            {FORMATS.map((f, i) => (
              <option key={f.label} value={i}>{f.label}</option>
            ))}
          </select>
        </label>
        <label className="st-field">
          <span>{t('Bildrate', 'Frame rate')}</span>
          <select value={FRAME_RATES.includes(fps) ? fps : ''} onChange={(e) => onCommand('project.update', { fps: [Number(e.target.value), 1] })}>
            {!FRAME_RATES.includes(fps) && <option value="">{decimal(fps.toFixed(3))}</option>}
            {FRAME_RATES.map((r) => (
              <option key={r} value={r}>{r} fps</option>
            ))}
          </select>
        </label>
      </div>
      <label className="st-field">
        <span>{t('Videoszenen (LTX-2.5)', 'Video scenes (LTX-2.5)')}</span>
        <select value={s.video_quality ?? 'dfr'} onChange={(e) => onCommand('project.update', { video_quality: e.target.value })}>
          <option value="dfr">{t('Höchste Qualität (DFR), rund 3× so lang', 'Best quality (DFR), about 3× as long')}</option>
          <option value="standard">{t('Standard, schneller', 'Standard, faster')}</option>
        </select>
      </label>
      <label className="st-field" title={t('LTX-2.5 steht nach dem Startbild oft 0,6–1,2 s still. Szenen mit Startbild werden so viel länger erzeugt, der Schnitt steigt erst danach ein. Nicht bei Endbild, Schleife, Layout-Video und nahtlosem Anschluss.',
        'After the start image LTX-2.5 often stands still for 0.6–1.2 s. Scenes with a start image are generated this much longer and the edit starts after it. Not with an end image, loop, layout video or seamless chain.')}>
        <span>{t('Vorlauf nach dem Startbild', 'Lead-in after the start image')}</span>
        <select value={String(s.lead_in_s ?? 1.4)} onChange={(e) => onCommand('project.update', { lead_in_s: Number(e.target.value) })}>
          {![0, 0.7, 1.4, 2].includes(s.lead_in_s ?? 1.4) && <option value={String(s.lead_in_s)}>{decimal(String(s.lead_in_s))} s</option>}
          <option value="1.4">{t('1,4 s (Vorgabe)', '1.4 s (default)')}</option>
          <option value="2">2 s</option>
          <option value="0.7">{t('0,7 s', '0.7 s')}</option>
          <option value="0">{t('Aus', 'Off')}</option>
        </select>
      </label>
      <label className="st-check" title={t('Beim Export wird die Musik (Tonspuren ohne Bahn) unter jedem Satz der Spur „Stimme“ um 10 dB leiser, mit kurzem Vorlauf und weichem Übergang. Stimme, Geräusche und der Ton der Videos bleiben unverändert.',
        'On export, the music (audio tracks without a lane) drops by 10 dB under every line on the “Voice” track, with a short lead and a soft transition. Voice, sound effects and the sound of the videos stay unchanged.')}>
        <input type="checkbox" checked={!!s.ducking} onChange={(e) => onCommand('project.update', { ducking: e.target.checked })} />
        <span>{t('Musik unter Sprache leiser (Ducking, −10 dB)', 'Music lower under speech (ducking, −10 dB)')}</span>
      </label>
      <label className="st-check" title={t('Beim Export bleiben der Ton der Videos und die Geräusche überall, wo Musik läuft, mindestens 6 dB unter der Musik; nur Lauteres wird abgesenkt, mit kurzem Vorlauf und weicher Rückkehr. Für Musikvideos.',
        'On export, the sound of the videos and the sound effects stay at least 6 dB under the music wherever music plays; only louder parts are lowered, with a short lead and a soft return. For music videos.')}>
        <input type="checkbox" checked={!!s.music_first} onChange={(e) => onCommand('project.update', { music_first: e.target.checked })} />
        <span>{t('Effekte unter der Musik halten (Musikvideo)', 'Keep effects under the music (music video)')}</span>
      </label>
      <p className="muted small">
        {t(`${p.scenes.length} Szenen, ${p.clips.length} Clips, Schnitt ${decimal(sec(p.edit_duration).toFixed(1))} s.`,
          `${p.scenes.length} scenes, ${p.clips.length} clips, edit ${decimal(sec(p.edit_duration).toFixed(1))} s.`)}{' '}
        {t('LTX-2.5 rechnet mit 24 fps, 1080p als 1920 × 1088; den Rand schneidet der Export ab. Gemessen 5 s 1080p: DFR rund 330 s, Standard rund 160 s. DFR braucht das Detail-IC-LoRA (unter „Modelle“), sonst gilt Standard.',
          'LTX-2.5 renders at 24 fps, 1080p as 1920 × 1088; the export crops the edge. Measured 5 s at 1080p: DFR about 330 s, standard about 160 s. DFR needs the detail IC-LoRA (under "Models"), otherwise standard applies.')}
      </p>
      <h4>{t('Figuren', 'Characters')}</h4>
      <p className="muted small">
        {t('Eine Figur bündelt Aussehen (LoRA, etwa selbst trainiert) und Stimme. Bild- und Videoszenen wählen unter „Figuren im Bild“, wer zu sehen ist, Sprecher-Szenen unter „Stimme“, wer spricht. Eine Videoszene mit „Ton aus Sprecher-Szene“ spricht deren Satz mit den Lippen.',
          'A character bundles a look (LoRA, e.g. one you trained) and a voice. Picture scenes choose under "Characters in the picture" who is seen, voice scenes under "Voice" who speaks. A video scene with "Sound from voice scene" speaks that line with its lips.')}
      </p>
      <div className="st-chars">
        {(p.characters ?? []).map((c) => <CharacterEditor key={c.id} p={p} c={c} models={models} onCommand={onCommand} onShowModels={onShowModels} />)}
      </div>
      <div className="st-actions">
        <button className="btn small" onClick={() => onCommand('character.add', {})}>{t('+ Figur', '+ Character')}</button>
      </div>
      <h4>{t('So geht es', 'How it works')}</h4>
      <p className="muted small">
        {t('Eine Szene, einen Clip, einen Marker oder links Material anklicken; Rechtsklick zeigt überall, was geht. Werkzeuge links oben: Auswahl (V), Schneiden (C), Magnet (S, ohne Magnet andocken mit Umschalt). Mehrere Objekte: Rahmen im Leeren aufziehen oder Umschalt-Klick. Leertaste spielt ab, Strg+K schneidet am Abspielkopf, Strg+C/X/V kopiert, schneidet aus, fügt am Abspielkopf ein, Strg+D setzt eine Überblendung, Entf löscht, Esc zeigt wieder den Schnitt. Spuren: Rechtsklick auf V1, A1 … fügt hinzu oder entfernt, Auge und Lautsprecher schalten Bild und Ton (auch im Export).',
          'Click a scene, a clip, a marker or media on the left; right-click anywhere shows what you can do. Tools at the top left: Selection (V), Razor (C), Magnet (S; without it, hold Shift to dock). Several objects: drag a box in empty space or Shift-click. Space plays, Ctrl+K cuts at the playhead, Ctrl+C/X/V copies, cuts, pastes at the playhead, Ctrl+D adds a dissolve, Del deletes, Esc shows the edit again. Tracks: right-click V1, A1 … to add or remove, the eye and speaker switch picture and sound (also in the export).')}
      </p>
    </div>
  )
}

/** Wie ein Video entstand (seit 1.9.14, Nutzer: „in der Clip-Info … nur dass es MiniMax H3 INT8 war, obwohl auch andere
 *  Faktoren waren“): Rechenweg, Gewichte, Beschleuniger, Schritte, LoRAs, Fenster von tela, Speicherplan, Rechenzeit und
 *  ob Windows auslagerte. Nur was in meta steht; ältere Assets zeigen weniger. */
function generationRows(m: Record<string, any>): [string, string][] {
  const rows: [string, string][] = []
  const engine = String(m.engine || '')
  if (engine === 'tela') rows.push([t('Rechenweg', 'Engine'), `tela ${m.engine_version || ''}`.trim()])
  else if (engine === 'comfyui') rows.push([t('Rechenweg', 'Engine'), 'ComfyUI'])
  else if (engine) rows.push([t('Rechenweg', 'Engine'), engine])
  if (m.dit) rows.push([t('Gewichte (DiT)', 'Weights (DiT)'), String(m.dit).toUpperCase()])
  const acc: string[] = []
  if (engine === 'tela') {
    if (m.spark) acc.push('Spark')
    if (m.step_cache) acc.push(String(m.step_cache) === 'liteca' ? t('LiteCa (Schritt-Cache)', 'LiteCa (step cache)') : String(m.step_cache))
  } else {
    if (m.sparse_attention) acc.push(String(m.sparse_attention))
    if (m.int8_attention) acc.push(t('INT8-Attention', 'INT8 attention'))
  }
  if (m.steps && (engine || acc.length)) rows.push([t('Beschleuniger', 'Accelerators'), acc.length ? acc.join(' + ') : t('keine', 'none')])
  if (m.steps) rows.push([t('Schritte', 'Steps'), m.cfg !== undefined && m.cfg !== null ? `${m.steps} · CFG ${decimal(String(m.cfg))}` : String(m.steps)])
  if (Array.isArray(m.loras) && m.loras.length) {
    rows.push(['LoRAs', m.loras.map((l: { model_id?: string; strength?: number }) =>
      `${l.model_id ?? '?'}${l.strength !== undefined ? ` (${decimal(String(l.strength))})` : ''}`).join(', ')])
  }
  if (engine === 'tela' && m.tela_windows) {
    rows.push([t('Fenster', 'Windows'), Number(m.tela_windows) > 1
      ? t(`${m.tela_windows} (an den Grenzen sind Sprünge möglich)`, `${m.tela_windows} (jumps possible at the borders)`)
      : t('1 (am Stück)', '1 (one pass)')])
  }
  if (m.prompt_format === 'minimax') {
    rows.push([t('Prompt-Format', 'Prompt format'), m.prompt_sent
      ? t('MiniMax-Format (von NVAI-open umgewandelt)', 'MiniMax format (converted by NVAI-open)')
      : t('MiniMax-Format', 'MiniMax format')])
  } else if (m.prompt_format === 'plain') {
    rows.push([t('Prompt-Format', 'Prompt format'), t('Fließtext (Umwandlung aus)', 'plain prose (conversion off)')])
  }
  if (m.tela_resident) rows.push([t('Speicherplan', 'Memory plan'), t(`${m.tela_resident} Blöcke im Grafikspeicher`, `${m.tela_resident} blocks in video memory`)])
  const secs = Number(m.engine_s || m.tela_total_s || 0)
  if (secs > 0) {
    const mm = Math.floor(secs / 60)
    const ss = Math.round(secs % 60)
    rows.push([t('Rechenzeit', 'Compute time'), mm ? `${mm}:${String(ss).padStart(2, '0')} min` : `${ss} s`])
  }
  if (Number(m.gpu_swap_s) > 0) rows.push([t('Ausgelagert', 'Swapped out'), t(`${m.gpu_swap_s} s (Windows lagerte Grafikspeicher aus)`, `${m.gpu_swap_s} s (Windows swapped video memory)`)])
  return rows
}

function AssetProps({ p, a, model, playhead, onCommand, onDelete }: {
  p: StudioProject
  a: Asset
  /** Das Modell, das die Datei erzeugt hat (für die Marke „nicht veröffentlichen“), sonst undefined */
  model?: ModelInfo
  playhead: number
  onCommand: Props['onCommand']
  onDelete: Props['onDeleteAsset']
}) {
  const [asking, setAsking] = useState(false)
  useEffect(() => setAsking(false), [a.id])
  const kind = mediaKind(a)
  const m = a.meta ?? {}
  const used = p.clips.some((c) => c.asset_id === a.id)
  const track = kind === 'audio' ? trackOrHighest(p, 'A2', 'audio') : 'V1'
  const created = new Date(a.created_at * 1000).toLocaleString(t('de-DE', 'en-GB'), { dateStyle: 'short', timeStyle: 'short' })
  const rows: [string, string][] = []
  if (m.model_name) rows.push([t('Modell', 'Model'), String(m.model_name)])
  rows.push(...generationRows(m))
  const facts = assetFacts(a)
  if (facts.length) rows.push([t('Länge, Größe', 'Length, size'), facts.join(' · ')])
  // Exporte melden die Bildrate als [Zähler, Nenner], erzeugte Videos als Zahl
  const fps = Array.isArray(m.fps) ? m.fps[0] / m.fps[1] : Number(m.fps)
  if (fps) rows.push([t('Bildrate', 'Frame rate'), `${decimal(String(Math.round(fps * 1000) / 1000))} fps`])
  if (m.seed !== undefined && m.seed !== null) rows.push(['Seed', String(m.seed)])
  rows.push([t('Erstellt', 'Created'), created])
  // Projektordner (seit 0.5.15); oberste Ebene = der allgemeine Verlauf
  rows.push([t('Ordner', 'Folder'), a.folder ? a.folder.split('/').pop()! : t('Verlauf', 'History')])
  return (
    <div className="st-inspector">
      <h3>
        {t('Material', 'Media')} · {kind === 'video' ? t('Video', 'Video') : kind === 'audio' ? t('Ton', 'Audio') : t('Bild', 'Image')}
        {used && <span className="badge">{t('im Schnitt', 'in edit')}</span>}
        <OutputBadge model={model} />
      </h3>
      <FileName name={a.filename.split('/').pop() || a.filename} />
      {model?.output_badge && !model.license_confirmed && model.warning && (
        <p className="warn-banner small">{model.warning}</p>
      )}
      <p className="st-asset-prompt small">{assetLabel(a)}</p>
      <table className="st-facts small">
        <tbody>
          {rows.map(([k, v]) => (
            <tr key={k}>
              <td className="muted">{k}</td>
              <td>{v}</td>
            </tr>
          ))}
          {kind === 'video' && a.kind !== 'upload' && (
            <tr>
              <td className="muted">{t('Verlustfrei', 'Lossless')}</td>
              <td>
                {m.preset === 'master' ? (
                  t('ja, diese Datei (FFV1)', 'yes, this file (FFV1)')
                ) : m.preset === 'prores' ? (
                  t('ProRes 4444, fast verlustfrei', 'ProRes 4444, near lossless')
                ) : m.master ? (
                  <a href={fileUrl(m.master)} download title={t('FFV1 in MKV, Ton als Float-PCM', 'FFV1 in MKV, sound as float PCM')}>
                    {t('MKV herunterladen', 'Download MKV')}
                  </a>
                ) : m.studio_project ? (
                  t('nein, ein Export', 'no, an export')
                ) : m.imported ? (
                  t('nein, ohne verlustfreie Kopie importiert', 'no, imported without the lossless copy')
                ) : (
                  t('nein (vor 0.5.13 oder abgeschaltet)', 'no (before 0.5.13 or switched off)')
                )}
              </td>
            </tr>
          )}
        </tbody>
      </table>
      <div className="st-actions">
        <button className="btn small primary" onClick={() => onCommand('clip.add', { track, asset_id: a.id, start: playhead })}>
          {t(`Am Abspielkopf einfügen (${track})`, `Insert at the playhead (${track})`)}
        </button>
        <a className="btn small ghost" href={a.url} target="_blank" rel="noreferrer">{t('Datei öffnen', 'Open file')}</a>
      </div>
      <div className="st-actions">
        <button
          className="btn small ghost"
          disabled={used}
          title={used ? t('Liegt im Schnitt: erst den Clip löschen.', 'It is in the edit: delete the clip first.') : undefined}
          onClick={() => {
            if (!asking) {
              setAsking(true)
              return
            }
            setAsking(false)
            onDelete(a)
          }}
        >
          {asking ? t('Wirklich löschen? Die Datei ist dann weg.', 'Really delete? The file will be gone.') : t('Löschen', 'Delete')}
        </button>
      </div>
    </div>
  )
}

/** Dateiname der angeklickten Datei (Nutzer 15.11.2026: „sonst finde ich die nicht“): ein Klick markiert ihn ganz,
 *  der Knopf kopiert ihn. Ohne sicheren Kontext (Aufruf im LAN über http) fehlt navigator.clipboard, dann kopiert
 *  der Knopf über die Markierung. */
function FileName({ name }: { name: string }) {
  const [copied, setCopied] = useState(false)
  const ref = useRef<HTMLSpanElement>(null)
  useEffect(() => setCopied(false), [name])
  const copy = async () => {
    let ok = false
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(name)
        ok = true
      }
    } catch {
      ok = false
    }
    if (!ok && ref.current) {
      const range = document.createRange()
      range.selectNodeContents(ref.current)
      const sel = window.getSelection()
      sel?.removeAllRanges()
      sel?.addRange(range)
      ok = document.execCommand('copy')
    }
    setCopied(ok)
    if (ok) window.setTimeout(() => setCopied(false), 1500)
  }
  return (
    <div className="st-filename">
      <span ref={ref} className="st-filename-name" title={t('Ein Klick markiert den ganzen Namen', 'One click selects the whole name')}>
        {/* Umbruch bevorzugt nach _ . - (wbr trägt keine Zeichen bei, kopiert wird genau der Name) */}
        {name.split(/(?<=[_.-])/).map((part, i) => (
          <Fragment key={i}>{part}<wbr /></Fragment>
        ))}
      </span>
      <button className="btn small ghost" onClick={copy} title={t('Dateinamen in die Zwischenablage kopieren', 'Copy the file name to the clipboard')}>
        {copied ? t('Kopiert', 'Copied') : t('Kopieren', 'Copy')}
      </button>
    </div>
  )
}

/** Auswahl der Übergangsart (klassisch gerechnet, in Vorschau und Export gleich). */
function TransitionKind({ value, onChange }: { value: StudioTransitionKind; onChange: (k: StudioTransitionKind) => void }) {
  return (
    <label className="st-field">
      <span>{t('Art', 'Kind')}</span>
      <select value={value} onChange={(e) => onChange(e.target.value as StudioTransitionKind)}>
        {Object.entries(TRANSITION_LABEL).map(([id, label]) => (
          <option key={id} value={id}>{label}</option>
        ))}
      </select>
    </label>
  )
}

/** Geschwindigkeit in Prozent (wie FilmCraft: In und Out bleiben, die Länge ändert sich). */
function Speed({ c, onSpeed }: { c: StudioClip; onSpeed: Props['onSpeed'] }) {
  const pct = Math.round(clipSpeed(c) * 1000) / 10
  return (
    <Field
      label={t('Geschwindigkeit (%)', 'Speed (%)')}
      value={decimal(String(pct))}
      onCommit={(v) => {
        const n = parseFloat(v.replace(',', '.').replace('%', ''))
        if (Number.isFinite(n) && n >= 10 && n <= 1000 && n !== pct) onSpeed(c, n / 100)
      }}
    />
  )
}

function ClipProps({ p, c, onCommand, onSelect, onSpeed, playhead, onPlayhead }: {
  p: StudioProject
  c: StudioClip
  onCommand: Props['onCommand']
  onSelect: Props['onSelect']
  onSpeed: Props['onSpeed']
  playhead: number
  onPlayhead: (t: number) => void
}) {
  const media = p.media[c.asset_id]
  const scene = c.scene_id ? p.scenes.find((s) => s.id === c.scene_id) : undefined
  const update = (fields: Record<string, unknown>) => onCommand('clip.update', { id: c.id, ...fields })
  const speed = clipSpeed(c)
  return (
    <div className="st-inspector">
      <h3>{t('Clip', 'Clip')} · {c.track}</h3>
      <p className="muted small">{p.assets[c.asset_id]?.prompt || c.asset_id}</p>
      {scene && (
        <button className="link-btn small" onClick={() => onSelect({ type: 'scene', id: scene.id })}>
          {t('aus Szene', 'from scene')}: {scene.title || scene.prompt.slice(0, 40)}
        </button>
      )}
      <div className="st-grid2">
        {/* unlinked (seit 1.8.1): Hier steht genau ein Clip; ein verknüpfter ist dann mit Alt einzeln gewählt und wirkt
            allein, wie Entf-Taste und Ziehen. Vorher gingen Löschen und Start auf die ganze Gruppe */}
        <Seconds p={p} label={t('Start (s)', 'Start (s)')} value={c.start} onCommit={(v) => onCommand('clip.move', { id: c.id, start: v, unlinked: true })} />
        <Seconds p={p} label={t('Länge (s)', 'Length (s)')} value={clipLength(c)} min={0.04} onCommit={(v) => onCommand('clip.trim', { id: c.id, out: c.in + Math.round(v * speed) })} />
      </div>
      {media?.kind !== 'image' && (
        <>
          <VolumeRange value={c.gain_db} onCommit={(v) => update({ gain_db: v })} />
          <label className="st-check">
            <input type="checkbox" checked={c.muted} onChange={(e) => update({ muted: e.target.checked })} />
            <span>{t('Stumm', 'Muted')}</span>
          </label>
        </>
      )}
      {/* Seltener Gebrauchtes zugeklappt, je mit einer Zeile Stand (Nutzer 3.12.2026); was man öffnet, bleibt offen */}
      <Section id="clip.trim" title={media?.kind !== 'image' ? t('Zuschnitt und Tempo', 'Trim and speed') : t('Zuschnitt', 'Trim')}
        summary={t(`In ${decimal(sec(c.in).toFixed(2))} s · Out ${decimal(sec(c.out).toFixed(2))} s`, `In ${decimal(sec(c.in).toFixed(2))} s · Out ${decimal(sec(c.out).toFixed(2))} s`)
          + (media?.kind !== 'image' ? ` · ${decimal(String(Math.round(speed * 1000) / 10))} %` : '')}>
        <div className="st-grid2">
          <Seconds label={t('In (s)', 'In (s)')} value={c.in} onCommit={(v) => onCommand('clip.trim', { id: c.id, in: v })} />
          <Seconds label={t('Out (s)', 'Out (s)')} value={c.out} onCommit={(v) => onCommand('clip.trim', { id: c.id, out: v })} />
          {media?.kind !== 'image' && <Speed c={c} onSpeed={onSpeed} />}
        </div>
        {media?.kind !== 'image' && speed !== 1 && (
          <p className="muted small">
            {t('In und Out sind Zeiten im Material. Der Ton behält seine Tonhöhe.', 'In and Out are times in the material. The sound keeps its pitch.')}
          </p>
        )}
      </Section>
      <Section id="clip.transition" title={t('Übergang', 'Transition')}
        summary={c.transition ? `${TRANSITION_LABEL[c.transition.kind]}, ${decimal(sec(c.transition.duration).toFixed(2))} s` : t('keiner', 'none')}>
        <label className="st-check">
          <input
            type="checkbox"
            checked={!!c.transition}
            onChange={(e) => update({ transition: e.target.checked ? { kind: 'dissolve', duration_s: 0.5 } : null })}
          />
          <span>{t('Übergang vom vorigen Clip', 'Transition from the previous clip')}</span>
        </label>
        {c.transition && (
          <div className="st-grid2">
            <TransitionKind value={c.transition.kind} onChange={(kind) => update({ transition: { kind, duration: c.transition!.duration } })} />
            <Seconds
              p={p}
              label={t('Dauer (s)', 'Duration (s)')}
              value={c.transition.duration}
              min={0.04}
              onCommit={(v) => update({ transition: { kind: c.transition!.kind, duration: v } })}
            />
          </div>
        )}
      </Section>
      {p.tracks.find((tr) => tr.id === c.track)?.kind === 'video' && (
        <Section id="clip.scale" title={t('Skalieren', 'Scale')} summary={scaleSummary(c)}>
          <ScaleSection p={p} c={c} playhead={playhead} onCommand={onCommand} onPlayhead={onPlayhead} />
        </Section>
      )}
      {(media?.kind === 'audio' || (media?.kind === 'video' && media.audio)) && !c.reverse && (
        <Section id="clip.transcribe" title={t('Untertitel aus dem Ton', 'Subtitles from the sound')} summary={transcribeSummary(p, c)}>
          <TranscribeBox p={p} c={c} />
        </Section>
      )}
      <div className="st-actions">
        <button className="btn small ghost" onClick={() => onCommand('clip.delete', { ids: [c.id], unlinked: true })}>{t('Löschen', 'Delete')}</button>
        <button className="btn small ghost" onClick={() => onCommand('clip.delete', { ids: [c.id], ripple: true, unlinked: true })}>
          {t('Löschen, Lücke schließen', 'Delete, close gap')}
        </button>
      </div>
    </div>
  )
}

/** Regler, der erst beim Loslassen meldet: ein Schritt im Rückgängig statt eines je Pixel. */
/** Lautstärke: der Wert zieht beim Schieben mit, gespeichert wird beim Loslassen (vorher je Schritt ein clip.update:
 * bis zu 42 Einträge auf dem Rückgängig-Stapel, und ein Zwischenwert konnte als letzter gespeichert bleiben) */
function VolumeRange({ value, onCommit }: { value: number; onCommit: (v: number) => void }) {
  const [draft, setDraft] = useState<number | null>(null)
  const v = draft ?? value
  const commit = () => {
    if (draft !== null && draft !== value) onCommit(draft)
    setDraft(null)
  }
  return (
    <label className="st-field">
      <span>{t('Lautstärke', 'Volume')}: {v > 0 ? '+' : ''}{v} dB</span>
      <input type="range" min={-30} max={12} step={1} value={v}
        onChange={(e) => setDraft(Number(e.target.value))} onPointerUp={commit} onKeyUp={commit} onBlur={commit} />
    </label>
  )
}

function CommitRange({ value, min, max, onCommit }: { value: number; min: number; max: number; onCommit: (v: number) => void }) {
  const [draft, setDraft] = useState<number | null>(null)
  const commit = () => {
    if (draft !== null && draft !== value) onCommit(draft)
    setDraft(null)
  }
  return (
    <input type="range" min={min} max={max} step={1} value={draft ?? value}
      onChange={(e) => setDraft(Number(e.target.value))} onPointerUp={commit} onKeyUp={commit} onBlur={commit} />
  )
}

/** Kopfzeile „Skalieren“: Größe, Fokuspunkt oder Keyframes */
function scaleSummary(c: StudioClip): string {
  const keys = c.scale_keys ?? []
  if (keys.length) return keys.length > 1 ? t(`${keys.length} Keyframes`, `${keys.length} keyframes`) : t('1 Keyframe', '1 keyframe')
  const a = c.anchor ?? [0.5, 0.5]
  const focus = a[0] === 0.5 && a[1] === 0.5 ? '' : t(`, Fokus ${Math.round(a[0] * 100)} / ${Math.round(a[1] * 100)} %`, `, focus ${Math.round(a[0] * 100)} / ${Math.round(a[1] * 100)} %`)
  return `${Math.round((c.scale ?? 1) * 100)} %${focus}`
}

/** Skalieren (seit 0.5.16): Wert am Abspielkopf, Fokuspunkt, Keyframes. */
function ScaleSection({ p, c, playhead, onCommand, onPlayhead }: {
  p: StudioProject
  c: StudioClip
  playhead: number
  onCommand: Props['onCommand']
  onPlayhead: (t: number) => void
}) {
  const keys = c.scale_keys ?? []
  const inside = playhead >= c.start && playhead <= clipEnd(c)
  const at = inside ? playhead : c.start
  const media = mediaAt(c, at - c.start)
  const value = clipScaleAt(c, media)
  const near = (frameTicks(p) * clipSpeed(c)) / 2
  const keyHere = keys.some((k) => Math.abs(k.at - media) <= near)
  const anchor = c.anchor ?? [0.5, 0.5]
  const times = keys.map((k) => keyTime(c, k.at)).filter((x) => x >= c.start && x <= clipEnd(c))
  const prev = [...times].reverse().find((x) => x < playhead - near)
  const next = times.find((x) => x > playhead + near)
  const setValue = (percent: number) => {
    const v = Math.min(SCALE_MAX, Math.max(SCALE_MIN, percent / 100))
    if (keys.length && inside) onCommand('clip.key', { id: c.id, at, value: v })
    else if (!keys.length) onCommand('clip.update', { id: c.id, scale: v })
  }
  const setAnchor = (i: 0 | 1, percent: number) => {
    const a: [number, number] = [anchor[0], anchor[1]]
    a[i] = percent / 100
    onCommand('clip.update', { id: c.id, anchor: a })
  }
  return (
    <>
      <label className="st-field">
        <span>
          {t('Skalierung', 'Scale')}: {Math.round(value * 100)} %
          {keys.length > 0 && (keyHere ? ' ◆' : inside ? t(' (zwischen Keyframes)', ' (between keyframes)') : t(' (Abspielkopf außerhalb)', ' (playhead outside)'))}
        </span>
        <CommitRange value={Math.round(value * 100)} min={10} max={400} onCommit={setValue} />
      </label>
      <div className="st-grid2">
        <label className="st-field">
          <span>{t('Fokuspunkt X', 'Focus point X')}: {Math.round(anchor[0] * 100)} %</span>
          <CommitRange value={Math.round(anchor[0] * 100)} min={0} max={100} onCommit={(v) => setAnchor(0, v)} />
        </label>
        <label className="st-field">
          <span>{t('Fokuspunkt Y', 'Focus point Y')}: {Math.round(anchor[1] * 100)} %</span>
          <CommitRange value={Math.round(anchor[1] * 100)} min={0} max={100} onCommit={(v) => setAnchor(1, v)} />
        </label>
      </div>
      <div className="st-actions">
        <button className="btn small" disabled={!inside} onClick={() => onCommand('clip.key', { id: c.id, at, value })}
          title={t('Keyframe mit dem jetzigen Wert am Abspielkopf', 'Keyframe with the current value at the playhead')}>
          ◆ {t('Keyframe setzen', 'Set keyframe')}
        </button>
        <button className="btn small ghost" disabled={!keyHere || !inside} onClick={() => onCommand('clip.key', { id: c.id, at, delete: true })}>
          {t('Keyframe löschen', 'Delete keyframe')}
        </button>
        <button className="btn small ghost" disabled={prev === undefined} onClick={() => prev !== undefined && onPlayhead(prev)}
          title={t('Voriger Keyframe', 'Previous keyframe')}>◀ ◆</button>
        <button className="btn small ghost" disabled={next === undefined} onClick={() => next !== undefined && onPlayhead(next)}
          title={t('Nächster Keyframe', 'Next keyframe')}>◆ ▶</button>
        {keys.length > 0 && (
          <button className="btn small ghost" onClick={() => onCommand('clip.key', { id: c.id, clear: true })}>
            {t(`Alle ${keys.length} Keyframes löschen`, `Delete all ${keys.length} keyframes`)}
          </button>
        )}
      </div>
      <p className="muted small">
        {t('Werkzeug Skalieren (Z): im Monitor ziehen setzt einen Keyframe am Abspielkopf, ein Klick den Fokuspunkt. Zwischen zwei Keyframes läuft die Skalierung gleichmäßig; unter 100 % scheint die Spur darunter durch. Keyframes hängen am Material und wandern beim Schneiden mit.',
          'Scale tool (Z): dragging in the monitor sets a keyframe at the playhead, a click the focus point. Between two keyframes the scale changes evenly; below 100 % the track underneath shows through. Keyframes stick to the material and move with it when you cut.')}
      </p>
    </>
  )
}

function TransitionProps({ p, c, onCommand, onSelect }: { p: StudioProject; c: StudioClip; onCommand: Props['onCommand']; onSelect: Props['onSelect'] }) {
  const tr = c.transition!
  const update = (fields: Record<string, unknown>) => onCommand('clip.update', { id: c.id, transition: { kind: tr.kind, duration: tr.duration, ...fields } })
  const marker = tr.marker ? p.markers.find((m) => m.id === tr.marker) : undefined
  return (
    <div className="st-inspector">
      <h3>{t('Übergang', 'Transition')} · {c.track}</h3>
      <p className="muted small">
        {t('Klassisch gerechnet, ohne KI: Vorschau und Export zeigen dasselbe. Der vorige Clip läuft dafür über sein Ende hinaus weiter; reicht sein Material nicht, steht sein letztes Bild.',
          'Computed classically, no AI: preview and export show the same. The previous clip runs on past its end; if its material runs out, its last frame holds.')}
      </p>
      <div className="st-grid2">
        <TransitionKind value={tr.kind} onChange={(kind) => update({ kind })} />
        <Seconds p={p} label={t('Dauer (s)', 'Duration (s)')} value={tr.duration} min={0.04} onCommit={(v) => update({ duration: v })} />
      </div>
      {marker && (
        <button className="link-btn small" onClick={() => onSelect({ type: 'marker', id: marker.id })}>
          {t('Kommt vom Übergang-Marker', 'Comes from the transition marker')} {marker.name ? t(`„${marker.name}“`, `"${marker.name}"`) : ''}
        </button>
      )}
      <div className="st-actions">
        <button className="btn small ghost" onClick={() => onSelect({ type: 'clip', id: c.id })}>{t('Zum Clip', 'To the clip')}</button>
        <button className="btn small ghost" onClick={() => { onCommand('clip.update', { id: c.id, transition: null }); onSelect({ type: 'clip', id: c.id }) }}>
          {t('Entfernen', 'Remove')}
        </button>
      </div>
    </div>
  )
}

function MarkerProps({ p, m, onCommand }: { p: StudioProject; m: StudioMarker; onCommand: Props['onCommand'] }) {
  const update = (fields: Record<string, unknown>) => onCommand('marker.update', { id: m.id, ...fields })
  const sceneSelect = (lanes: StudioLane[]) => (
    <label className="st-field">
      <span>{t('Szene', 'Scene')}</span>
      <select value={m.params.scene_id ?? ''} onChange={(e) => update({ params: { scene_id: e.target.value || null } })}>
        <option value="">{t('— wählen —', '— choose —')}</option>
        {p.scenes.filter((s) => lanes.includes(s.lane)).map((s) => (
          <option key={s.id} value={s.id}>{s.title || s.prompt.slice(0, 40) || s.id}</option>
        ))}
      </select>
    </label>
  )
  return (
    <div className="st-inspector">
      <h3>{t('Marker', 'Marker')}</h3>
      <label className="st-field">
        <span>{t('Art', 'Kind')}</span>
        <select value={m.kind} onChange={(e) => update({ kind: e.target.value, color: null })}>
          {Object.entries(MARKER_LABEL).map(([id, label]) => (
            <option key={id} value={id}>{label}</option>
          ))}
        </select>
      </label>
      <p className="muted small">{MARKER_HINT[m.kind]}</p>
      <Field label={t('Name', 'Name')} value={m.name} onCommit={(v) => update({ name: v })} />
      <Field
        label={m.kind === 'ai' ? t('Auftrag an die KI', 'Task for the AI') : t('Kommentar', 'Comment')}
        value={m.comment}
        area
        prompt={m.kind === 'ai'}
        rows={m.kind === 'ai' ? 5 : 3}
        placeholder={m.kind === 'ai' ? t('z. B. „Diese Szene ruhiger, die Kamera steht.“', 'e.g. "Calmer here, the camera stays still."') : ''}
        onCommit={(v) => update({ comment: v })}
      />
      <div className="st-grid2">
        <Seconds p={p} label={t('Position (s)', 'Position (s)')} value={m.at} onCommit={(v) => update({ at: v })} />
        <Seconds p={p} label={t('Dauer (s)', 'Duration (s)')} value={m.duration} onCommit={(v) => update({ duration: v })} />
      </div>
      {m.kind === 'place' && (
        <>
          {sceneSelect(['video'])}
          <label className="st-field">
            <span>{t('Spur', 'Track')}</span>
            <select value={trackOrHighest(p, m.params.track ?? 'V2', 'video')} onChange={(e) => update({ params: { track: e.target.value } })}>
              {tracksOf(p, 'video').map((tr, i) => (
                <option key={tr.id} value={tr.id}>{tr.id}{i === 0 ? ` (${t('oben', 'top')})` : ''}</option>
              ))}
            </select>
          </label>
        </>
      )}
      {m.kind === 'audio' && sceneSelect(['voice', 'music', 'sfx'])}
      {m.kind === 'transition' && (
        <div className="st-grid2">
          <TransitionKind value={m.params.transition ?? 'dissolve'} onChange={(kind) => update({ params: { transition: kind } })} />
          {!m.duration && (
            <Seconds
              label={t('Dauer (s)', 'Duration (s)')}
              value={Math.round((m.params.seconds ?? 0.5) * TPS)}
              min={0.04}
              onCommit={(v) => update({ params: { seconds: v / TPS } })}
            />
          )}
        </div>
      )}
      <label className="st-check">
        <input type="checkbox" checked={m.done} onChange={(e) => update({ done: e.target.checked })} />
        <span>{t('Erledigt', 'Done')}</span>
      </label>
      <div className="st-actions">
        <button className="btn small ghost" onClick={() => onCommand('marker.delete', { id: m.id })}>{t('Löschen', 'Delete')}</button>
      </div>
    </div>
  )
}
