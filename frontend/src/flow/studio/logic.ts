// Studio im Fluss (seit 0.5.42, Konzept „NVAI im Fluss“, Bildschirme D und E): Zustand je Szene, Weg einer Videoszene
// und der nächste Schritt des Projekts, abgeleitet aus dem Projektmodell (Szenen mit Bahn und Art, Takes, Startbilder,
// Anschlüsse, Clips im Schnitt, Export). Reine Funktionen; die Oberfläche steht in FlowBar.tsx und SceneFocus.tsx.
// Jeder Bildschirm beantwortet „Was passiert gerade? Was fehlt noch? Was kommt als Nächstes?“.

import { TPS, type ModelInfo, type StudioCharacter, type StudioProject, type StudioScene } from '../../api'
import type { Downloads } from '../../downloads'
import { autoFor, byPreference, rankOf, type Purpose } from '../../families'
import { t } from '../../i18n'
import { brief, decimal, sec, snapFrame } from '../../studio/time'
import { startImageUse } from '../../videoStart'
import type { Estimate } from '../estimate'

export type Tone = 'ok' | 'info' | 'warn' | 'err' | ''

/** „Startbild erzeugen“ einer Szene: zwei Varianten, die bessere wird das Startbild. Der Lauf steht am Projekt
 *  (scene.start_run, seit 1.9.16): Er übersteht Neuladen und Projektwechsel, das Bild setzt der Server ein. */
export interface StartRun {
  job: string
  status: 'running' | 'done' | 'error'
  variants: { id: string; url: string; prompt: string }[]
  error?: string
  /** das Bild wird erweitert (seit 1.11.0), statt zweier Varianten kommt ein Bild */
  extend?: boolean
}

/** Die Startbild-Läufe eines Projekts je Szene; Varianten, die es nicht mehr gibt, fallen weg */
export function startRunsOf(p: StudioProject | null): Record<string, StartRun> {
  const out: Record<string, StartRun> = {}
  for (const s of p?.scenes ?? []) {
    const r = s.start_run
    if (!r) continue
    out[s.id] = {
      job: r.job ?? '', status: r.error ? 'error' : r.done ? 'done' : 'running', error: r.error,
      extend: r.kind === 'extend',
      variants: (r.variants ?? []).flatMap((id) => (p?.assets[id] ? [{ id, url: p.assets[id].url, prompt: p.assets[id].prompt }] : [])),
    }
  }
  return out
}

/** Was das Studio den Eigenschaften einer Szene mitgibt (Bildschirm E) */
export interface SceneFlow {
  startRuns: Record<string, StartRun>
  onStartImages: (sceneIds: string[]) => void
  /** Dialog „Bild erweitern“ öffnen (seit 1.11.0): für das Startbild bzw. den gewählten Take eines Standbilds */
  onExtend?: (sceneId: string, assetId: string) => void
  /** Nur diese Szenen in den Schnitt legen (fragt wie „Übernehmen“ nach, wenn Vorhandenes betroffen ist) */
  onConform: (sceneIds: string[]) => void
  /** Fortschritt (0 bis 1) des laufenden Auftrags einer Szene, null = unbekannt */
  progressOf: (s: StudioScene) => number | null
  downloads?: Downloads
  /** Ein Feld nach einem Klick auf den großen Knopf in den Blick holen (n zählt hoch) */
  focus?: { scene: string; field: FocusField; n: number } | null
}

export type FocusField = 'prompt' | 'takes' | 'model' | 'state' | 'way'

export interface FlowCtx {
  p: StudioProject
  models: ModelInfo[]
  active?: Partial<Record<string, string | null>>
  startRuns: Record<string, StartRun>
  progress: (s: StudioScene) => number | null
}

// ----------------------------------------------------------------------------------------------- Benennen

const LANE_ORDER = ['video', 'voice', 'music', 'sfx']

/** Bildszenen nach ihrem Start, danach Sprecher, Musik und Klang */
export function sceneOrder(p: StudioProject): StudioScene[] {
  return [...p.scenes].sort((a, b) => LANE_ORDER.indexOf(a.lane) - LANE_ORDER.indexOf(b.lane) || a.start - b.start)
}

/** Nummer einer Bildszene (1, 2, 3 …) bzw. Bahn und Nummer einer Tonszene („Sprecher 2“, bei nur einer „Musik“) */
export function sceneNum(p: StudioProject, id: string | null | undefined): string {
  const s = p.scenes.find((x) => x.id === id)
  if (!s) return '?'
  const same = p.scenes.filter((x) => x.lane === s.lane).sort((a, b) => a.start - b.start)
  const n = same.findIndex((x) => x.id === s.id) + 1
  if (s.lane === 'video') return String(n)
  const one = same.length === 1
  if (s.lane === 'voice') return one ? t('Sprecher', 'Voice') : t(`Sprecher ${n}`, `Voice ${n}`)
  if (s.lane === 'music') return one ? t('Musik', 'Music') : t(`Musik ${n}`, `Music ${n}`)
  return one ? t('Klang', 'Sound') : t(`Klang ${n}`, `Sound ${n}`)
}

/** „Szene 3“ bzw. „Sprecher 2“, für Sätze wie „wartet auf Szene 3“ */
export function sceneRef(p: StudioProject, id: string | null | undefined): string {
  const s = p.scenes.find((x) => x.id === id)
  if (!s) return t('eine gelöschte Szene', 'a deleted scene')
  const num = sceneNum(p, id)
  return s.lane === 'video' ? t(`Szene ${num}`, `Scene ${num}`) : num
}

/** Ansichten der Charakterkarten (server/nvai/cast.py ROLES) */
export const VIEW_LABEL: Record<string, string> = {
  main: t('Hauptbild', 'Main image'),
  closeup: t('Nahaufnahme', 'Close-up'),
  front: t('Vorn', 'Front'),
  three_quarter: t('Schräg (45°)', 'Angled (45°)'),
  profile: t('Profil', 'Profile'),
  back: t('Rücken', 'Back view'),
  side: t('Seite', 'Side'),
  rear: t('Hinten', 'Rear'),
  interior: t('Innenraum', 'Interior'),
  detail: t('Detail', 'Detail'),
  sheet: t('Blatt', 'Sheet'),
}

/** Wie ein Bild oder Clip des Projekts heißt: „Ben · Rücken“ (Karte), „Szene 1 · Startbild“, „Szene 1 · Video“; sonst
 *  null. Seit 1.9.16, weil der Prompt mit dem Stil beginnt und dann alle Bilder und Clips gleich anfangen */
export function pictureName(p: StudioProject | null | undefined, assetId: string): string | null {
  for (const c of p?.characters ?? []) {
    const i = c.images?.find((x) => x.asset_id === assetId)
    if (i) return cardView(c, i.role)
  }
  const s = p?.scenes.find((x) => x.params?.image_asset_id === assetId || x.start_run?.variants?.includes(assetId) || x.start_made?.includes(assetId))
  if (p && s) return `${sceneRef(p, s.id)} · ${t('Startbild', 'Start image')}`
  const made = p?.scenes.find((x) => x.lane === 'video' && x.takes.includes(assetId))
  return p && made ? `${sceneRef(p, made.id)} · ${made.kind === 'image' ? t('Bild', 'Image') : t('Video', 'Video')}` : null
}
export function cardView(c: StudioCharacter | undefined, role: string): string {
  return `${c?.name || t('Karte', 'Card')} · ${VIEW_LABEL[role] ?? role}`
}

/** Titel einer Szene; ohne Titel der Anfang des Prompts */
export function sceneTitle(s: StudioScene): string {
  return s.title || brief(s.prompt) || t('ohne Titel', 'untitled')
}

/** Länge kurz: „22 s“, „1:05 min“ */
export function fmtLength(ticks: number): string {
  const s = Math.round(sec(ticks))
  return s < 60 ? `${s} s` : `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')} min`
}

// --------------------------------------------------------------------------------------------- Modelle

export type ModelKindOf = 'image' | 'video' | 'speech' | 'audio'

export function modelKindOf(s: StudioScene): ModelKindOf {
  return s.lane === 'video' ? (s.kind === 'image' ? 'image' : 'video') : s.lane === 'voice' ? 'speech' : 'audio'
}

/** Das Modell, mit dem die Szene rechnet: ihr eigenes, wenn es zur Art passt und auf dieser Karte rechnet, sonst das
 *  aktive (wie studio._known_model) */
export function sceneModel(s: StudioScene, models: ModelInfo[], active?: Partial<Record<string, string | null>>): ModelInfo | undefined {
  const kind = modelKindOf(s)
  const own = s.model_id ? models.find((m) => m.id === s.model_id && m.kind === kind && m.usable !== false) : undefined
  return versionThere(own, models) ?? own ?? models.find((m) => m.id === active?.[kind] && m.kind === kind)
}

/** Remote-GPU: Fehlt dort dieses Modell, liegt es aber in einer anderen Fassung bereit, rechnet sie (registry.version_there) */
export function versionThere(m: ModelInfo | undefined, models: ModelInfo[]): ModelInfo | undefined {
  return m && !m.installed && m.instead ? models.find((x) => x.id === m.instead) : undefined
}

/** Fehlt der Szene noch ein Prompt? LongCat lässt eine Aufnahme sprechen, dort reichen Foto und Ton (Server: _speaking_line) */
export function lacksPrompt(s: StudioScene, models: ModelInfo[], active?: Partial<Record<string, string | null>>): boolean {
  return !s.prompt.trim() && !(s.lane === 'video' && s.kind !== 'image' && sceneModel(s, models, active)?.features?.speaking_prompt)
}

/** Das Modell, das an der Szene steht, auf dieser Karte aber nicht rechnet (Karte getauscht, Projekt von einem anderen
 *  Rechner): Dann nimmt sie das aktive, und die Oberfläche sagt es */
export function modelNotHere(s: StudioScene, models: ModelInfo[]): ModelInfo | undefined {
  const m = s.model_id ? models.find((x) => x.id === s.model_id && x.kind === modelKindOf(s)) : undefined
  return m?.usable === false ? m : undefined
}

/** Wofür die Bahn der Szene ein Modell sucht (families.ts, wie studio.BEST_PURPOSE); Standbilder wie der Assistent
 *  (Qwen-Image-2512 zuerst: Apache-2.0) */
function purposeFor(s: StudioScene): Purpose {
  const kind = modelKindOf(s)
  return (kind === 'audio' ? s.lane : kind) as Purpose
}

/** Das empfohlene Modell der Art, das man laden müsste, wenn keins da ist */
export function bestModelFor(s: StudioScene, models: ModelInfo[]): ModelInfo | undefined {
  const kind = modelKindOf(s)
  const purpose = purposeFor(s)
  return models.filter((m) => m.kind === kind && m.usable !== false && !m.custom && (m.recommended || autoFor(m, purpose)))
    .sort(byPreference(purpose))[0]
}

/** Fehlt das Modell der Szene? Das fehlende Modell (zum Laden), sonst null. Solange die Liste lädt: null. */
export function missingModel(s: StudioScene, models: ModelInfo[], active?: Partial<Record<string, string | null>>): ModelInfo | null {
  if (!models.length) return null
  const m = sceneModel(s, models, active)
  if (m && m.usable !== false) return m.installed ? null : m
  const kind = modelKindOf(s)
  if (models.some((x) => x.kind === kind && x.installed && x.usable !== false)) return null // aktives Modell noch nicht gemeldet
  return bestModelFor(s, models) ?? null
}

/** Ein geladenes Modell, das es auch tut (für „Lieber … (geladen)“) */
export function loadedAlternative(s: StudioScene, models: ModelInfo[], missing: ModelInfo): ModelInfo | undefined {
  const kind = modelKindOf(s)
  const purpose = purposeFor(s)
  // zuerst eine andere Fassung derselben Familie, aber nicht deren Entwurfsfassung (Qwen-Image Lightning)
  const near = (m: ModelInfo) => (m.family === missing.family && (autoFor(m, purpose) || !autoFor(missing, purpose))
    ? -1 : rankOf(m, purpose))
  return models.filter((m) => m.kind === kind && m.installed && m.usable !== false && m.id !== missing.id)
    .sort((a, b) => near(a) - near(b))[0]
}

// ------------------------------------------------------------------------------------------- Weg (Video)

/** Wege einer Videoszene, eine Wahl statt Klappen (Bildschirm E, wie B im Reiter Generieren) */
/** Auftrag, der gerade das Start- oder Endbild einer „Fassung in anderem Format“ schärft: Bis dahin fehlt nichts, was man wählen müsste */
export function cropRun(s: StudioScene): string | undefined {
  type Crop = { job?: string; sharp?: string | null; unsharp?: string; end?: Crop }
  const crop = s.params?.reframe as Crop | undefined
  return [crop, crop?.end].find((x) => x?.job && !x.sharp && !x.unsharp)?.job
}

export type Way = 'text' | 'start' | 'chain' | 'loop' | 'ends' | 'layout'
export const WAY_ORDER: Way[] = ['text', 'start', 'chain', 'loop', 'ends', 'layout']

/** Der Weg aus den Angaben der Szene; ohne eigene Wahl ein Startbild, wenn das Modell eins nimmt (so arbeitet auch der
 *  Assistent). params.way merkt sich die Wahl, solange das Bild bzw. Layout noch fehlt. */
export function wayOf(s: StudioScene, model?: ModelInfo): Way {
  const q = s.params ?? {}
  const use = model ? startImageUse(model) : 'optional'
  if (s.chain_from) return 'chain'
  if (q.guide_asset_id) return 'layout'
  if (q.loop) return 'loop'
  if (q.end_image_asset_id) return 'ends'
  if (q.way === 'layout' || q.way === 'ends') return q.way
  if (q.image_asset_id) return 'start'
  if (q.way === 'text' && use !== 'required') return 'text'
  return use === null ? 'text' : 'start'
}

/** Vorlauf in s, den die Szene rechnet und der Schnitt überspringt: nur LTX-2.5 mit Startbild, wie studio._job_request */
export function leadIn(p: StudioProject, s: StudioScene, model?: ModelInfo): number {
  const q = s.params ?? {}
  if (model?.family !== 'ltx25' || !q.image_asset_id || s.chain_from || s.chain_marker) return 0
  return q.end_image_asset_id || q.loop || q.guide_asset_id ? 0 : Number(p.settings.lead_in_s ?? 1.4)
}

/** Was das Modell kann (features); die aktuelle Wahl zeigt die Oberfläche zusätzlich, auch wenn es sie nicht kann */
export function waysFor(model: ModelInfo | undefined, hasEarlier: boolean): Way[] {
  const use = model ? startImageUse(model) : 'optional'
  const f = model?.features ?? {}
  const out: Way[] = []
  if (use !== 'required') out.push('text')
  if (use !== null) out.push('start')
  if (use !== null && hasEarlier) out.push('chain')
  if (f.loop) out.push('loop')
  if (f.end_image) out.push('ends')
  // MiniMax H3 Ref2VA (seit 1.8.5): Vorlagenvideo als <Video 1>
  if ((model?.family === 'ltx25' && f.layout) || f.guide_video) out.push('layout')
  return out
}

/** Die Bildszene direkt davor (Ziel von „Anschluss an“, wie studio._resolve_chain_markers, und von „Gleicher Ort“,
 *  studio.scene_before) */
export function sceneBefore(p: StudioProject, s: StudioScene): StudioScene | undefined {
  return p.scenes.filter((x) => x.lane === 'video' && x.id !== s.id && x.start < s.start)
    .sort((a, b) => b.start - a.start)[0]
}

/** Anschluss, der nicht mehr an seine Vorlage grenzt (seit sich Szenen in der Kartenreihe umordnen lassen): die
 *  Vorlage, wenn sie nicht direkt (± 0,5 s) vor der Szene endet, sonst null. Mit Take zählt, wessen Ende der Take
 *  wirklich fortsetzt (carry_from vom Server, auch bei einem Anschluss aus einem Marker), ohne Take der Anschluss, mit
 *  dem er entstünde. Der Anschluss bleibt bestehen; der Zustand zeigt nur an, dass die Naht nicht mehr passt. */
export function chainApart(p: StudioProject, s: StudioScene): StudioScene | null {
  if (s.lane !== 'video' || s.kind !== 'video') return null
  const id = s.take ? s.carry_from : s.chain_from
  const src = id ? p.scenes.find((x) => x.id === id) : undefined
  if (!src) return null
  const before = sceneBefore(p, s)
  return before?.id === src.id && Math.abs(src.start + src.duration - s.start) <= TPS / 2 ? null : src
}

/** Neue Startzeiten, wenn die Szenen einer Bahn in der Reihenfolge `ids` liegen sollen: lückenlos ab dem Start der
 *  bisher ersten, Längen bleiben, aufs Bildraster des Projekts. Nur die Szenen, deren Start sich ändert. */
export function reorderStarts(p: StudioProject, lane: string, ids: string[]): { id: string; start: number }[] {
  const scenes = p.scenes.filter((s) => s.lane === lane)
  if (!scenes.length) return []
  let at = Math.min(...scenes.map((s) => s.start))
  const out: { id: string; start: number }[] = []
  for (const id of ids) {
    const s = scenes.find((x) => x.id === id)
    if (!s) continue
    const start = snapFrame(p, at)
    if (start !== s.start) out.push({ id, start })
    at += s.duration
  }
  return out
}

/** Was ein Wechsel des Wegs aus der Szene genommen hat und beim Zurückwechseln wiederbringt (params.way_kept, seit
 *  1.9.15; Nutzer 22.12.2026: „wenn ich in der szene auf nur text oder was anderes wechsele, und dann zurück, ist das
 *  startbild weg“). Gerechnet wird nur, was in den Feldern der Szene selbst steht. */
export interface WayKept {
  image_asset_id?: string
  end_image_asset_id?: string
  guide_asset_id?: string
  chain_from?: string
  quality?: string
  temporal_upscale?: boolean
}

/** Welche Bilder und Videos ein Weg braucht; beim Anschluss bleibt das Startbild unbenutzt liegen */
const WAY_USES: Record<Way, ('image_asset_id' | 'end_image_asset_id' | 'guide_asset_id')[]> = {
  text: [],
  start: ['image_asset_id'],
  chain: ['image_asset_id'],
  loop: ['image_asset_id'],
  ends: ['image_asset_id', 'end_image_asset_id'],
  layout: ['image_asset_id', 'guide_asset_id'],
}

/** Das gemerkte Startbild einer Szene, die gerade ohne rechnet („Nur Text“), sofern es die Datei noch gibt */
export function keptStart(p: StudioProject, s: StudioScene): string | null {
  const id = (s.params?.way_kept as WayKept | null | undefined)?.image_asset_id
  return id && !s.params?.image_asset_id && p.assets[id] ? id : null
}

/** Ziel von „Anschluss an“: das jetzige, sonst das gemerkte, solange es noch vor der Szene liegt, sonst die Szene davor */
export function chainTarget(p: StudioProject, s: StudioScene): string | null {
  if (s.chain_from) return s.chain_from
  const kept = (s.params?.way_kept as WayKept | null | undefined)?.chain_from
  const src = kept ? p.scenes.find((x) => x.id === kept) : undefined
  return src && src.lane === 'video' && src.start < s.start ? src.id : sceneBefore(p, s)?.id ?? null
}

/** Was ein Klick auf einen Weg an der Szene ändert (Felder für scene.update). Endbild, Schleife und Layout gehen nicht
 *  mit DFR und 48 fps (wie bisher unter „Vorlagen und Zusätze“). Was der neue Weg nicht braucht, wandert nach
 *  params.way_kept und kommt beim Zurückwechseln wieder, außer die Datei ist inzwischen gelöscht. */
export function wayChange(p: StudioProject, s: StudioScene, way: Way, chainTo: string | null): Record<string, unknown> {
  const q = s.params ?? {}
  const had: WayKept = q.way_kept ?? {}
  const kept: WayKept = {}
  const params: Record<string, unknown> = { way, loop: way === 'loop' }
  for (const key of ['image_asset_id', 'end_image_asset_id', 'guide_asset_id'] as const) {
    const old = had[key]
    const value: string | null = q[key] || (old && p.assets[old] ? old : null)
    const uses = WAY_USES[way].includes(key)
    params[key] = uses ? value : null
    if (!uses && value) kept[key] = value
  }
  const quality: string | null = q.quality ?? null
  const fps48 = !!q.temporal_upscale
  if (noDfrWay(way)) {
    if (quality === 'dfr' || (!quality && had.quality)) kept.quality = quality ?? had.quality
    if (fps48 || had.temporal_upscale) kept.temporal_upscale = true
    if (quality === 'dfr') params.quality = null
    params.temporal_upscale = null
  } else {
    if (!quality && had.quality) params.quality = had.quality
    if (!fps48 && had.temporal_upscale) params.temporal_upscale = true
  }
  const chain = way === 'chain' ? { chain_from: chainTo } : s.chain_from ? { chain_from: null } : {}
  const from = way === 'chain' ? undefined : s.chain_from ?? had.chain_from
  if (from) kept.chain_from = from
  params.way_kept = Object.keys(kept).length ? kept : null
  return { ...chain, params }
}

/** Endbild, Schleife und Layout rechnet LTX-2.5 ohne DFR */
export const noDfrWay = (way: Way) => way === 'ends' || way === 'loop' || way === 'layout'

/** Rechnet die Videoszene mit DFR bzw. in „Bestes Bild“ (MiniMax H3, zwei Durchgänge)? Das sagt der Server (s.render,
 *  studio._video_quality): eigene Wahl, sonst das Projekt, und nur, wo Modell, Karte und Weg es können. Bei einem Entwurf
 *  gilt der fertige Clip, der daraus weiterrechnet. */
export const usesDfr = (s: StudioScene): boolean => (s.render?.final ?? s.render)?.quality === 'dfr'
export const usesRefine = (s: StudioScene): boolean => (s.render?.final ?? s.render)?.quality === 'refine'
/** Die Szene wird als Entwurf gerechnet, aus dem „⇧ Final“ weiterrechnet (seit 1.10.0) */
export const isDrafting = (s: StudioScene): boolean => s.render?.quality === 'draft'

/** „Slow Motion Control (LTX-2.5, Lightricks)“ → „Slow Motion Control“, Dateiname ohne Ordner und Endung */
// Die Klammer zuerst: „FLUX 3 Image Klein (INT8, für RTX 20/30/40)“ hieß sonst „40)“
export const loraShort = (name?: string | null) => (name || '?').replace(/\s*\([^)]*\)\s*$/, '').replace(/^.*\//, '').replace(/\.safetensors$/, '')
  .replace(/\s*\([^)]*\)\s*$/, '').trim()

/** Taugt eine LoRA fürs Aussehen des Projekts (seit 1.9.15)? Geladen, nicht fürs Tempo (Turbo, Lightning) und nicht an
 *  eine Funktion gebunden (Schleife, Zeitlupe, Montage tragen, Figur tauschen) */
export function isLookLora(m: ModelInfo): boolean {
  const f: Record<string, unknown> = m.features ?? {}
  return m.kind === 'lora' && m.installed && !f.turbo && !f.speed && !f.use && !f.ripple
    && m.id !== 'minimax-h3-image-character-swap-v1' && !/turbo|lightning|\blcm\b/i.test(m.name)
}

/** Aussehen des Projekts (settings.loras), das zum Modell der Szene passt, wie studio._character_look; was die Szene
 *  selbst nennt, steht dort. on = false: in dieser Szene abgeschaltet (params.loras_off) */
export function projectLooks(p: StudioProject, s: StudioScene, model: ModelInfo | undefined, models: ModelInfo[]): { model_id: string; strength: number; on: boolean }[] {
  const own: { model_id: string }[] = s.params?.loras ?? []
  const off: string[] = s.params?.loras_off ?? []
  return (p.settings.loras ?? [])
    .filter((l) => !own.some((x) => x.model_id === l.model_id)
      && models.some((m) => m.id === l.model_id && m.installed && (model?.lora_bases ?? []).includes(m.family)))
    .map((l) => ({ ...l, on: !off.includes(l.model_id) }))
}

/** Auflösung des (fertigen) Clips, wie der Server sie rechnet (s.render): „1080p“, „720p“; andere Seitenverhältnisse in
 *  Pixeln */
export function videoRes(s: StudioScene): string {
  const r = s.render?.final ?? s.render
  if (!r) return ''
  const long = Math.max(r.width, r.height)
  const short = Math.min(r.width, r.height)
  if (Math.abs(long / short / (16 / 9) - 1) > 0.06) return `${r.width} × ${r.height}`
  return `${long >= 1900 ? 1080 : short >= 700 && short <= 720 ? 720 : short}p`
}

/** „5 s · 1080p · Standard“ unter dem Modell-Chip */
export function sceneFacts(s: StudioScene, model: ModelInfo | undefined): string {
  const len = `${decimal(String(Math.round(sec(s.duration) * 10) / 10))} s`
  if (s.lane === 'voice') return t('Länge folgt dem Satz', 'length follows the line')
  if (s.lane !== 'video') return len
  if (s.kind === 'image') return t(`Standbild · ${len}`, `still image · ${len}`)
  // Entwurf zuerst: „5 s · Entwurf, danach 1080p“
  if (isDrafting(s)) return [len, t(`Entwurf, danach ${videoRes(s)}`, `draft, then ${videoRes(s)}`)].join(' · ')
  const parts = [len, videoRes(s)]
  if (model?.family === 'ltx25') parts.push(usesDfr(s) ? 'DFR' : t('Standard', 'standard'))
  if (model?.features?.refine) parts.push(usesRefine(s) ? t('Bestes Bild', 'best picture') : t('ein Durchgang', 'one pass'))
  if (s.params?.temporal_upscale && usesDfr(s)) parts.push('48 fps')
  return parts.filter(Boolean).join(' · ')
}

// ------------------------------------------------------------------------------------------ Zustand je Szene

/** Der gewählte Take liegt als Clip im Schnitt */
export function inEdit(p: StudioProject, s: StudioScene): boolean {
  // rückwärts oder gespiegelt (seit 1.9.0) spielt der Clip eine abgeleitete Datei; das Original zählt
  return !!s.take && p.clips.some((c) => c.scene_id === s.id && (c.source_asset_id ?? c.asset_id) === s.take)
}

/** Mehrere Takes, keiner bestätigt (Klick auf einen Take oder „Diesen behalten“ setzt params.take_ok), und noch nicht
 *  im Schnitt: Dann wählt der Nutzer, bevor es weitergeht (Bildschirm D: „Take wählen (2)“). */
export function needsChoice(p: StudioProject, s: StudioScene): boolean {
  return s.takes.length > 1 && !!s.take && s.params?.take_ok !== s.take && !inEdit(p, s)
}

/** Ein Sprechersatz, den eine Videoszene als Ton spricht (params.audio_from, LTX-2.5 und LongCat): kommt nicht eigens in den
 *  Schnitt (wie studio._spoken_in_video) */
export function spokenInVideo(c: FlowCtx, s: StudioScene): boolean {
  if (s.lane !== 'voice') return false
  if (c.p.clips.some((x) => x.scene_id === s.id)) return false
  return c.p.scenes.some((v) => v.lane === 'video' && v.kind === 'video' && v.params?.audio_from === s.id
    && !!sceneModel(v, c.models, c.active)?.features?.audio_input)
}

export type StateKey =
  | 'running' | 'waiting' | 'start_running' | 'error' | 'cancelled' | 'stale' | 'choose' | 'in_edit' | 'done'
  | 'model' | 'prompt' | 'chain_wait' | 'start_missing' | 'end_missing' | 'layout_missing' | 'start_set' | 'ready'
  | 'chain_apart' | 'seam' | 'sound_missing'

export interface SceneState {
  key: StateKey
  tone: Tone
  label: string
}

function doneLabel(s: StudioScene): string {
  if (s.lane === 'voice') return t('Satz fertig', 'line done')
  if (s.lane !== 'video') return t('Ton fertig', 'sound done')
  if (s.kind === 'image') return t('Bild fertig', 'image done')
  return isDraft(s) ? t('Entwurf fertig', 'draft done') : t('Video fertig', 'video done')
}

/** Der gewählte Take ist ein Entwurf, dessen fertiger Clip noch fehlt (s.final vom Server) */
export const isDraft = (s: StudioScene): boolean => !!s.final && !s.final.done

/** Was „⇧ Final“ an dieser Szene rechnet: Schließt ihr Entwurf an einen anderen an, gehen die davor mit (der Server zieht sie
 *  vor). Leer, wenn es nicht geht; der Grund steht dann in s.final.why. */
export function finalBatch(p: StudioProject, s: StudioScene): string[] {
  const out: string[] = []
  for (let cur: StudioScene | undefined = s; cur && !out.includes(cur.id);) {
    const f: StudioScene['final'] = cur.final
    if (!f || f.done || (f.why && !f.after)) return []
    out.unshift(cur.id)
    if (!f.after) return out
    cur = p.scenes.find((x) => x.id === f.after)
  }
  return []
}

/** Zustand einer Szene als Chip: was gerade passiert, was fehlt, was als Nächstes kommt */
export function sceneState(c: FlowCtx, s: StudioScene): SceneState {
  const { p } = c
  if (s.status === 'running') {
    const pr = c.progress(s)
    return { key: 'running', tone: 'info', label: pr == null ? t('rechnet', 'computing') : t(`rechnet ${Math.round(pr * 100)} %`, `computing ${Math.round(pr * 100)} %`) }
  }
  if (s.status === 'waiting') {
    return { key: 'waiting', tone: '', label: t(`wartet auf ${sceneRef(p, s.waiting_for)}`, `waits for ${sceneRef(p, s.waiting_for)}`) }
  }
  if (c.startRuns[s.id]?.status === 'running') return { key: 'start_running', tone: 'info',
    label: c.startRuns[s.id].extend ? t('Startbild wird erweitert', 'start image being extended') : t('Startbild entsteht', 'start image in progress') }
  // Scheitert ein weiterer Versuch, bleibt der gute Take: Die Szene ist weiter fertig, der Fehler steht in ihren
  // Eigenschaften (bis 1.9.15 hielt er den geführten Weg vor „In den Schnitt übernehmen“ an)
  if (s.status === 'error' && !s.take) return { key: 'error', tone: 'err', label: t('Fehler', 'error') }
  // Datei des gewählten Takes gelöscht oder verschoben (der Server lässt sie dann aus p.assets)
  if (s.take && !p.assets[s.take]) return { key: 'error', tone: 'err', label: t('Take fehlt', 'take missing') }
  if (s.stale && s.take) return { key: 'stale', tone: 'warn', label: t('veraltet', 'outdated') }
  // Übergang springt sichtbar (seit 1.6.0, gemessen nach jedem Anschluss-Take)
  if (s.seam && s.take === s.seam.take) return { key: 'seam', tone: 'warn', label: t('Übergang springt', 'seam jumps') }
  const apart = { key: 'chain_apart' as const, tone: 'warn' as const, label: t('Anschluss getrennt', 'chain apart') }
  if (s.take && chainApart(p, s)) return apart
  if (s.take) {
    if (needsChoice(p, s)) return { key: 'choose', tone: 'info', label: t(`Take wählen (${s.takes.length})`, `choose a take (${s.takes.length})`) }
    if (inEdit(p, s)) return { key: 'in_edit', tone: 'ok', label: isDraft(s) ? t('Entwurf im Schnitt', 'draft in the edit') : t('im Schnitt', 'in the edit') }
    return { key: 'done', tone: 'ok', label: doneLabel(s) }
  }
  if (s.cancelled) return { key: 'cancelled', tone: 'warn', label: t('abgebrochen', 'cancelled') }
  // Auch Bildszenen einer „Fassung in anderem Format“ (seit 1.12.4): Ihr Ausschnitt wird der Take, bis dahin gibt es nichts zu erzeugen
  if (s.lane === 'video' && s.kind === 'image' && cropRun(s)) return { key: 'start_running', tone: 'info', label: t('Ausschnitt wird geschärft …', 'the crop is being sharpened …') }
  if (missingModel(s, c.models, c.active)) return { key: 'model', tone: 'warn', label: t('Modell fehlt', 'model missing') }
  if (lacksPrompt(s, c.models, c.active)) return { key: 'prompt', tone: 'warn', label: t('Prompt fehlt', 'prompt missing') }
  if (s.lane === 'video' && s.kind === 'video') {
    const model = sceneModel(s, c.models, c.active)
    const way = wayOf(s, model)
    const q = s.params ?? {}
    // LongCat (seit 1.12.0) bewegt den Mund zu einer Aufnahme: ohne Satz oder Aufnahme rechnet die Szene nicht
    if (model?.features?.needs_sound && !q.audio_asset_id && !p.scenes.some((x) => x.id === q.audio_from && x.lane === 'voice')) {
      return { key: 'sound_missing', tone: 'warn', label: t('Aufnahme fehlt', 'recording missing') }
    }
    if (way === 'chain') {
      if (chainApart(p, s)) return apart
      const src = p.scenes.find((x) => x.id === s.chain_from)
      return src && !src.take
        ? { key: 'chain_wait', tone: '', label: t(`wartet auf ${sceneRef(p, src.id)}`, `waits for ${sceneRef(p, src.id)}`) }
        : { key: 'ready', tone: '', label: t(`Anschluss an ${sceneNum(p, s.chain_from)}`, `chained to ${sceneNum(p, s.chain_from)}`) }
    }
    if (way === 'layout' && !(q.guide_asset_id && p.assets[q.guide_asset_id])) return { key: 'layout_missing', tone: 'warn', label: t('Layout fehlt', 'layout missing') }
    const has = (id: unknown): id is string => typeof id === 'string' && !!id && !!p.assets[id]
    if (cropRun(s)) return { key: 'start_running', tone: 'info', label: t('Ausschnitt wird geschärft …', 'the crop is being sharpened …') }
    if ((way === 'start' || way === 'loop' || way === 'ends') && !has(q.image_asset_id)) {
      return { key: 'start_missing', tone: 'warn', label: t('Startbild fehlt', 'start image missing') }
    }
    if (way === 'ends' && !has(q.end_image_asset_id)) return { key: 'end_missing', tone: 'warn', label: t('Endbild fehlt', 'end image missing') }
    if (q.image_asset_id) return { key: 'start_set', tone: '', label: t('Startbild gewählt', 'start image chosen') }
    return { key: 'ready', tone: '', label: way === 'text' ? t('nur Text', 'text only') : t('bereit', 'ready') }
  }
  return { key: 'ready', tone: '', label: t('bereit', 'ready') }
}

/** Szenen, auf deren Take diese wartet (Anschluss, Satz für die Lippen, gleiche Stimme), wie studio._dependencies */
export function dependencies(p: StudioProject, s: StudioScene): string[] {
  const q = s.params ?? {}
  if (s.lane === 'voice') {
    const ch = (p.characters ?? []).find((x) => x.id === q.character)
    const from = ch ? (ch.voice_from !== s.id ? ch.voice_from : null) : q.voice_from
    return from ? [from] : []
  }
  return [s.chain_from, s.lane === 'video' && s.kind === 'video' ? q.audio_from : null].filter((x): x is string => !!x)
}

/** Die Szene samt ihren Vorlagen ohne Take, die noch nicht laufen: Allein scheiterte ein Anschluss an „braucht die
 *  vorherige Szene erst ein Video“; zusammen wartet er auf sie (studio.generate). */
export function withSources(p: StudioProject, ids: string[]): string[] {
  const out = new Set<string>()
  const add = (id: string, depth: number) => {
    if (out.has(id) || depth > 20) return
    out.add(id)
    const s = p.scenes.find((x) => x.id === id)
    if (!s) return
    for (const d of dependencies(p, s)) {
      const src = p.scenes.find((x) => x.id === d)
      if (src && !src.take && !src.jobs.length && !src.waiting_for) add(d, depth + 1)
    }
  }
  ids.forEach((id) => add(id, 0))
  return [...out]
}

// ------------------------------------------------------------------------------------- Nächster Schritt (D)

export interface ExportInfo {
  /** Auftrag des Exports: Restzeit im großen Knopf */
  id?: string
  status: 'none' | 'running' | 'done' | 'error'
  progress: number
  /** Dateiname der fertigen Datei */
  file?: string
  /** Der fertige Export zeigt den heutigen Schnitt (nach einer Änderung wird neu exportiert) */
  fresh: boolean
  /** „Shorts 1080 × 1920“ */
  preset: string
}

export type NextKind = 'wizard' | 'model' | 'prompt' | 'start' | 'pick' | 'choose' | 'stale' | 'generate' | 'busy'
  | 'error' | 'conform' | 'final' | 'export' | 'exporting' | 'done' | 'idle'

// Kein Schritt „Hochskalieren“ mehr (seit 7.12.2026; Nutzer: „hochskalieren keine gute lösung“, „nimm die empfehlung
// fürs skalieren raus“): RelayVSR rundete im Test Kanten, schärfte sie zu stark und erfand bei Bewegung Inhalte. Für
// 1080p gleich in 1080p erzeugen. Die Empfehlung vom 30.11. ist zurückgenommen.

export interface Next {
  kind: NextKind
  /** Schritt der Leiste, der dran ist (0 Idee … 5 Export, 6 alles erledigt) */
  step: number
  scenes: StudioScene[]
  label: string
  /** zweite Zeile, wenn keine Zeit passt: „2 Varianten“, „4 Clips“, „ansehen“ */
  note?: string
  /** Export läuft: So weit füllt sich der Knopf (0 … 1) */
  progress?: number
  disabled?: boolean
  /** Feld, das nach dem Klick in den Blick kommt */
  field?: FocusField
}

const nums = (p: StudioProject, list: StudioScene[]) => list.map((s) => sceneNum(p, s.id))

/** „Szene 4“, „Szene 3 und 4“, bei mehr als drei „5 Szenen“ */
function forScenes(p: StudioProject, list: StudioScene[]): { de: string; en: string } {
  const n = nums(p, list)
  const pics = list.every((s) => s.lane === 'video')
  if (list.length === 1) return { de: sceneRef(p, list[0].id), en: sceneRef(p, list[0].id) }
  if (list.length <= 3 && pics) {
    const head = n.slice(0, -1).join(', ')
    return { de: `Szene ${head} und ${n[n.length - 1]}`, en: `scenes ${head} and ${n[n.length - 1]}` }
  }
  return { de: `${list.length} Szenen`, en: `${list.length} scenes` }
}

export function nextStep(c: FlowCtx, ex: ExportInfo): Next {
  const { p } = c
  const all = sceneOrder(p)
  const exporting: Next = { kind: 'exporting', step: 5, scenes: [], disabled: true, progress: ex.progress,
    label: t(`Export läuft · ${Math.round(ex.progress * 100)} %`, `Exporting · ${Math.round(ex.progress * 100)} %`) }
  if (!all.length && ex.status === 'running') return exporting  // nur geschnitten, ohne Szenen
  if (!all.length) {
    return { kind: 'wizard', step: 0, scenes: [], label: t('Mit dem Assistenten beginnen', 'Start with the assistant'),
      note: t('ein ganzes Video, sieben kurze Schritte', 'a whole video, seven short steps') }
  }
  const states = new Map(all.map((s) => [s.id, sceneState(c, s)]))
  const of = (...keys: StateKey[]) => all.filter((s) => keys.includes(states.get(s.id)!.key))
  const first = (...keys: StateKey[]) => of(...keys)[0]

  const model = first('model')
  if (model) {
    const m = missingModel(model, c.models, c.active)
    return { kind: 'model', step: 3, scenes: [model], field: 'model',
      label: m ? t(`${m.name} für ${sceneRef(p, model.id)} laden`, `Download ${m.name} for ${sceneRef(p, model.id)}`)
        : t(`Modell für ${sceneRef(p, model.id)} laden`, `Download the model for ${sceneRef(p, model.id)}`),
      note: t('Größe und Lizenz ansehen', 'see size and license') }
  }
  const prompt = first('prompt')
  if (prompt) {
    return { kind: 'prompt', step: 1, scenes: [prompt], field: 'prompt',
      label: t(`Prompt für ${sceneRef(p, prompt.id)} schreiben`, `Write the prompt for ${sceneRef(p, prompt.id)}`) }
  }
  // Startbilder, die gerade entstehen, erst ansehen (zwei Varianten), dann die Videos
  const making = of('start_running')
  if (making.length) {
    const f = forScenes(p, making)
    return { kind: 'busy', step: 2, scenes: making, field: 'way',
      label: making.length === 1 ? t(`Startbild für ${f.de} entsteht`, `Start image for ${f.en} in progress`)
        : t(`Startbilder für ${f.de} entstehen`, `Start images for ${f.en} in progress`) }
  }
  const starts = of('start_missing')
  if (starts.length && c.models.length && !startImageModel(c.models, undefined, undefined, c.active?.image)) {
    // Ohne Bildmodell gibt es kein Startbild: erst das Modell, an Ort und Stelle in der Szene
    return { kind: 'model', step: 2, scenes: [starts[0]], field: 'state',
      label: t('Bildmodell für die Startbilder laden', 'Download an image model for the start images'),
      note: t('Größe und Lizenz ansehen', 'see size and license') }
  }
  if (starts.length) {
    const f = forScenes(p, starts)
    return { kind: 'start', step: 2, scenes: starts,
      label: starts.length === 1 ? t(`Startbild für ${f.de} erzeugen`, `Generate the start image for ${f.en}`)
        : t(`Startbilder für ${f.de} erzeugen`, `Generate start images for ${f.en}`) }
  }
  const pick = first('end_missing', 'layout_missing')
  if (pick) {
    const end = states.get(pick.id)!.key === 'end_missing'
    return { kind: 'pick', step: 2, scenes: [pick], field: 'way',
      label: end ? t(`Endbild für ${sceneRef(p, pick.id)} wählen`, `Choose the end image for ${sceneRef(p, pick.id)}`)
        : t(`Layout-Video für ${sceneRef(p, pick.id)} wählen`, `Choose the layout video for ${sceneRef(p, pick.id)}`) }
  }
  // Takes wählen: Vorlagen von Anschlüssen zuerst, ihr Take bestimmt den Anfang der nächsten Szene
  const isSource = (s: StudioScene) => p.scenes.some((x) => x.chain_from === s.id)
  const choose = of('choose').sort((a, b) => Number(isSource(b)) - Number(isSource(a)))[0]
  if (choose) {
    return { kind: 'choose', step: 3, scenes: [choose], field: 'takes',
      label: t(`Take für ${sceneRef(p, choose.id)} wählen`, `Choose a take for ${sceneRef(p, choose.id)}`),
      note: t(`${choose.takes.length} Varianten`, `${choose.takes.length} variants`) }
  }
  const stale = first('stale')
  if (stale) {
    return { kind: 'stale', step: 3, scenes: [stale], field: 'state',
      label: t(`${sceneRef(p, stale.id)} ist veraltet`, `${sceneRef(p, stale.id)} is outdated`), note: t('ansehen', 'review') }
  }
  // Übergang springt (seit 1.6.0): wie veraltet ansehen, neu rechnen oder so lassen
  const seam = first('seam')
  if (seam) {
    return { kind: 'stale', step: 3, scenes: [seam], field: 'state',
      label: t(`Übergang zu ${sceneRef(p, seam.id)} springt`, `The seam into ${sceneRef(p, seam.id)} jumps`), note: t('ansehen', 'review') }
  }
  const gen = all.filter((s) => ['ready', 'start_set', 'chain_wait', 'cancelled'].includes(states.get(s.id)!.key)
    || (states.get(s.id)!.key === 'chain_apart' && !s.take))
  if (gen.length) {
    const f = forScenes(p, gen)
    const videos = gen.every((s) => s.lane === 'video' && s.kind === 'video')
    return { kind: 'generate', step: 3, scenes: gen,
      label: videos
        ? gen.length === 1 ? t(`Video für ${f.de} erzeugen`, `Generate the video for ${f.en}`) : t(`Videos für ${f.de} erzeugen`, `Generate videos for ${f.en}`)
        : gen.length === 1 ? t(`${f.de} erzeugen`, `Generate ${f.en}`) : t(`${gen.length} Szenen erzeugen`, `Generate ${gen.length} scenes`) }
  }
  const busy = of('running', 'waiting')
  if (busy.length) {
    const cur = busy.find((s) => s.status === 'running') ?? busy[0]
    const pr = c.progress(cur)
    const more = busy.length > 1 ? t(` · ${busy.length - 1} weitere`, ` · ${busy.length - 1} more`) : ''
    return { kind: 'busy', step: 3, scenes: [cur], field: 'state',
      label: cur.status === 'running'
        ? t(`${sceneRef(p, cur.id)} rechnet${pr == null ? '' : ` · ${Math.round(pr * 100)} %`}`, `${sceneRef(p, cur.id)} computing${pr == null ? '' : ` · ${Math.round(pr * 100)} %`}`) + more
        : t(`${sceneRef(p, cur.id)} wartet`, `${sceneRef(p, cur.id)} waiting`) + more }
  }
  const err = first('error')
  if (err) {
    return { kind: 'error', step: 3, scenes: [err], field: 'state',
      label: t(`Fehler in ${sceneRef(p, err.id)}`, `Error in ${sceneRef(p, err.id)}`), note: t('ansehen', 'review') }
  }
  const withTake = all.filter((s) => s.take && !spokenInVideo(c, s))
  const pending = withTake.filter((s) => !inEdit(p, s))
  if (pending.length) {
    return { kind: 'conform', step: 4, scenes: pending,
      label: pending.length === withTake.length ? t('Alles in den Schnitt legen', 'Put everything into the edit') : t('In den Schnitt legen', 'Put into the edit'),
      note: pending.length === 1 ? t('1 Clip', '1 clip') : t(`${pending.length} Clips`, `${pending.length} clips`) }
  }
  if (!p.clips.length) {
    return { kind: 'idle', step: 4, scenes: [], label: t('Der Schnitt ist leer', 'The edit is empty'), disabled: true }
  }
  // Der Film liegt als Entwurf im Schnitt, jetzt die Clips fertig rechnen (seit 1.9.16). Welche, sagt der Server samt
  // Anschlüssen, deren Vorlage mitläuft (p.finals). Kleine Formate (s.final.set) nur in einem Projekt auf „Entwurf“: Sonst
  // können sie so gewollt sein
  const ready = new Set(ex.status === 'running' ? [] : p.finals ?? [])
  const drafts = all.filter((s) => ready.has(s.id) && !!s.final && (p.settings.video_quality === 'draft' || !s.final.set))
  if (drafts.length) {
    const f = drafts[0].final!
    return { kind: 'final', step: 3, scenes: drafts,
      label: drafts.length === 1 ? t(`Entwurf von ${sceneRef(p, drafts[0].id)} fertig rechnen`, `Finalize the draft of ${sceneRef(p, drafts[0].id)}`)
        : t(`${drafts.length} Entwürfe fertig rechnen`, `Finalize ${drafts.length} drafts`),
      note: `${f.width} × ${f.height}` }
  }
  if (ex.status === 'running') return exporting
  if (ex.status === 'done' && ex.fresh) {
    return { kind: 'done', step: 6, scenes: [], label: t(`Fertig: ${ex.file ?? ''}`, `Done: ${ex.file ?? ''}`),
      note: t('ansehen, liegt auch im Projektordner', 'view, also in the project folder') }
  }
  return { kind: 'export', step: 5, scenes: [], label: t(`Exportieren · ${ex.preset}`, `Export · ${ex.preset}`),
    note: t(`${fmtLength(p.edit_duration)} Film`, `${fmtLength(p.edit_duration)} film`) }
}

// -------------------------------------------------------------------------------------------- Leiste (D)

export interface RailStep {
  key: 'idea' | 'scenes' | 'starts' | 'videos' | 'edit' | 'export'
  label: string
  small: string
  done: boolean
  title: string
}

/** `nextKind`: Art des nächsten Schritts; „n Clips bereit“ steht erst, wenn das Übernehmen dran ist (vorher „leer“) */
export function railSteps(c: FlowCtx, ex: ExportInfo, nextKind?: NextKind): RailStep[] {
  const { p } = c
  const all = p.scenes
  const states = new Map(all.map((s) => [s.id, sceneState(c, s)]))
  const clips = all.filter((s) => s.lane === 'video' && s.kind === 'video')
  const relevant = clips.filter((s) => wayOf(s, sceneModel(s, c.models, c.active)) !== 'text')
  const covered = relevant.filter((s) => s.take || s.chain_from || s.params?.image_asset_id || s.params?.guide_asset_id).length
  const fine = all.filter((s) => ['done', 'in_edit'].includes(states.get(s.id)!.key)).length
  const withTake = all.filter((s) => s.take && !spokenInVideo(c, s))
  const pending = withTake.filter((s) => !inEdit(p, s)).length
  const sounds = all.filter((s) => s.lane !== 'video').length
  const pictures = all.filter((s) => s.lane === 'video')
  const finePictures = pictures.filter((s) => ['done', 'in_edit'].includes(states.get(s.id)!.key)).length
  return [
    { key: 'idea', label: t('Idee', 'Idea'), small: p.name, done: all.length > 0,
      title: t('Der Name des Projekts; der Assistent nennt es nach der Idee.', 'The project name; the assistant names it after the idea.') },
    { key: 'scenes', label: t('Szenen', 'Scenes'),
      small: all.length === 1 ? t(`1 Szene · ${fmtLength(p.composition_duration)}`, `1 scene · ${fmtLength(p.composition_duration)}`)
        : all.length ? t(`${all.length} Szenen · ${fmtLength(p.composition_duration)}`, `${all.length} scenes · ${fmtLength(p.composition_duration)}`) : t('noch keine', 'none yet'),
      done: all.length > 0 && all.every((s) => s.take || !lacksPrompt(s, c.models, c.active)),
      title: sounds ? t(`Davon ${sounds} auf den Tonbahnen (Sprecher, Musik, Klang).`, `${sounds} of them on the sound lanes (voice, music, sound).`)
        : t('Szenen der Komposition.', 'Scenes of the composition.') },
    { key: 'starts', label: t('Startbilder', 'Start images'),
      small: relevant.length ? t(`${covered} von ${relevant.length}`, `${covered} of ${relevant.length}`) : t('nicht nötig', 'not needed'),
      done: all.length > 0 && covered === relevant.length,
      title: t('Videoszenen mit Startbild, Anschluss oder fertigem Take; „Nur Text“ braucht keins.', 'Video scenes with a start image, a chain or a finished take; "Text only" needs none.') },
    // Gezählt werden die Bildszenen (unter „Videos“ las sich „3 von 4“ mit der Musik als vierter wie ein fehlendes
    // Video); erledigt ist der Schritt erst, wenn auch Sprecher, Musik und Klang einen Take haben
    { key: 'videos', label: t('Videos', 'Videos'),
      small: pictures.length ? t(`${finePictures} von ${pictures.length}`, `${finePictures} of ${pictures.length}`)
        : t(`${fine} von ${all.length}`, `${fine} of ${all.length}`),
      done: all.length > 0 && fine === all.length,
      title: sounds ? t(`Bildszenen mit gewähltem Take; erledigt, wenn auch die ${sounds} Ton-Szenen fertig sind.`,
        `Picture scenes with a chosen take; done when the ${sounds} sound scenes are finished too.`)
        : t('Szenen mit gewähltem Take.', 'Scenes with a chosen take.') },
    { key: 'edit', label: t('Schnitt', 'Edit'),
      small: pending && nextKind === 'conform' ? (pending === 1 ? t('1 Clip bereit', '1 clip ready') : t(`${pending} Clips bereit`, `${pending} clips ready`))
        : p.clips.length ? t(`${fmtLength(p.edit_duration)} im Schnitt`, `${fmtLength(p.edit_duration)} in the edit`) : t('leer', 'empty'),
      done: p.clips.length > 0 && pending === 0,
      title: t('„Übernehmen“ legt die gewählten Takes in den Schnitt.', '"Conform" puts the chosen takes into the edit.') },
    { key: 'export', label: t('Export', 'Export'),
      small: ex.status === 'running' ? `${Math.round(ex.progress * 100)} %` : ex.status === 'done' && ex.fresh && ex.file ? ex.file : ex.preset,
      done: ex.status === 'done' && ex.fresh,
      title: t('Die Vorlage folgt dem Projektformat (Hochformat: Shorts).', 'The preset follows the project format (portrait: Shorts).') },
  ]
}

/** Kurzname einer Exportvorlage für Leiste und Knopf */
export function presetShort(id: string, label: string, p: StudioProject): string {
  const map: Record<string, string> = {
    'shorts-1080x1920': t('Shorts 1080 × 1920', 'Shorts 1080 × 1920'),
    'youtube-1080p': 'YouTube 1080p',
    'youtube-2160p': 'YouTube 4K',
    'av1-1080p': 'AV1 1080p',
    'master': t('Master (FFV1)', 'Master (FFV1)'),
    'prores': 'ProRes 4444',
    'project': `${p.settings.width} × ${p.settings.height}`,
  }
  return map[id] ?? label
}

// ------------------------------------------------------------------------------------------------- Zeiten

/** Geladene LoRAs einer Karte, die zum Modell passen (wie studio._card_loras); off: in der Szene abgeschaltet */
export function cardLoras(c: { loras: { model_id: string }[] }, model: ModelInfo | undefined, models: ModelInfo[], off: string[] = []): ModelInfo[] {
  const bases = model?.lora_bases ?? []
  return c.loras.flatMap((l) => {
    const m = off.includes(l.model_id) ? undefined : models.find((x) => x.id === l.model_id)
    return m && m.installed && bases.includes(m.family) ? [m] : []
  })
}

/** Nimmt ein Bildmodell Bilder als Vorlage für eine Figur? Krea 2 nimmt sie nur als Stil */
export const takesPictures = (m: ModelInfo | undefined): boolean =>
  Number(m?.features?.references ?? 0) > 0 && m?.features?.reference_kind !== 'style'

/** Karten, deren Aussehen das Modell zusammen in einem Bild hält (wie studio._cards_held): über ihre Bilder beliebig
 *  viele, über LoRAs nur die mit derselben LoRA (die größte Gruppe, bei Gleichstand die erste). Figuren aus zwei LoRAs
 *  vermischen sich (22.12.2026) */
export function cardsHeld(cards: StudioCharacter[], model: ModelInfo | undefined, models: ModelInfo[], off: string[] = []): StudioCharacter[] {
  const shown = cards.map((c) => (c.images ?? []).length > 0 && takesPictures(model))
  const ids = cards.map((c, i) => (shown[i] ? [] : cardLoras(c, model, models, off).map((m) => m.id)))
  const within = (own: string[], group: string[]) => own.length > 0 && own.every((id) => group.includes(id))
  let group: string[] = []
  let most = 0
  for (const g of ids) {
    const n = ids.filter((x) => within(x, g)).length
    if (n > most) {
      group = g
      most = n
    }
  }
  return cards.filter((_, i) => shown[i] || within(ids[i], group))
}

/** Karte, die im Bild etwas bewirkt: mit Bildern, LoRA oder Beschreibung (sonst hat sie nur eine Stimme) */
export const cardVisible = (c: StudioCharacter): boolean =>
  (c.images ?? []).length > 0 || c.loras.length > 0 || !!(c.description ?? '').trim()

/** Geladene Bildmodelle für Startbilder in der Reihenfolge des Servers (studio._start_candidates): je Familie die
 *  empfohlene Fassung, dazu eins für LoRAs anderer Basen (SDXL, Z-Image …), das aktive zuerst */
export function startCandidates(models: ModelInfo[], cards: StudioCharacter[] = [], active?: string | null): ModelInfo[] {
  const seen = new Set<string>()
  const out = models.filter((m) => m.kind === 'image' && autoFor(m, 'start_images') && m.installed && m.runnable
    && m.usable !== false).sort(byPreference('start_images')).filter((m) => {
    if (seen.has(m.family)) return false
    seen.add(m.family)
    return true
  })
  const bases = new Set(cards.flatMap((c) => c.loras.flatMap((l) => {
    const m = models.find((x) => x.id === l.model_id)
    return m?.installed ? [m.family] : []
  })))
  for (const base of [...bases].sort()) {
    if (out.some((m) => (m.lora_bases ?? []).includes(base))) continue
    const fits = models.filter((m) => m.kind === 'image' && m.installed && m.runnable && m.usable !== false && (m.lora_bases ?? []).includes(base))
    if (fits.length) out.push(fits.find((m) => m.id === active) ?? fits[0])
  }
  return out
}

/** Womit das Hauptbild einer Karte mit LoRA entsteht (wie studio._card_look): ihr eigenes Modell, wenn eine LoRA passt,
 *  sonst das geladene, zu dem die meisten passen; keins: undefined */
export function cardMainModel(c: StudioCharacter, models: ModelInfo[], active?: string | null): ModelInfo | undefined {
  const own = models.find((m) => m.id === c.settings?.model_id && m.usable !== false)
  if (own && cardLoras(c, own, models).length) return own
  let best: ModelInfo | undefined
  let bestFit = 0
  for (const m of startCandidates(models, [c], active)) {
    const fit = cardLoras(c, m, models).length
    if (fit > bestFit) {
      best = m
      bestFit = fit
    }
  }
  return best
}

/** Fehlt jedes Bildmodell für Startbilder: das, das man laden sollte (Qwen-Image-2512 zuerst, Apache-2.0 und ohne
 *  Freigabe auf Hugging Face) */
export function startImageNeed(models: ModelInfo[], active?: string | null): ModelInfo | undefined {
  if (!models.length || startImageModel(models, undefined, undefined, active)) return undefined
  return bestModelFor({ lane: 'video', kind: 'image' } as StudioScene, models)
}
/** Bildmodell für „Startbild erzeugen“ wie studio._start_image_model: mit Karten in der Szene das, das die meisten
 *  zusammen hält (LoRA oder Bilder), bei Gleichstand das, zu dem mehr ihrer LoRAs passen; ohne Karten entscheidet das Aussehen des
 *  Projekts, ohne p und s das erste geladene der Familien. Ist keine davon da (nur SDXL, Z-Image …), rechnet der Server mit dem
 *  aktiven Bildmodell; bis 1.9.15 verlangte der große Knopf dann trotzdem erst einen Download */
export function startImageModel(models: ModelInfo[], p?: StudioProject, s?: StudioScene, active?: string | null): ModelInfo | undefined {
  const off: string[] = s?.params?.loras_off ?? []
  const cards = (p?.characters ?? []).filter((c) => (s?.params?.characters ?? []).includes(c.id)
    && ((c.images ?? []).length > 0 || c.loras.some((l) => !off.includes(l.model_id))))
  const looks = { loras: p?.settings.loras ?? [] }
  let best: ModelInfo | undefined
  let bestHeld = -1
  let bestFit = -1
  for (const m of startCandidates(models, cards, active)) {
    const held = cardsHeld(cards, m, models, off).length
    const fit = cards.length ? cards.reduce((n, c) => n + cardLoras(c, m, models, off).length, 0) : cardLoras(looks, m, models, off).length
    if (held > bestHeld || (held === bestHeld && fit > bestFit)) {
      best = m
      bestHeld = held
      bestFit = fit
    }
  }
  return best ?? models.find((m) => m.id === active && m.kind === 'image' && m.installed && m.runnable && m.usable !== false)
}

/** Bildgröße im Seitenverhältnis des Projekts wie studio._image_size (preselect.image_size) */
export function imageSize(p: StudioProject, model: ModelInfo | undefined): { width: number; height: number } {
  const rec = model?.features?.recommended?.size
  const target = rec ? rec[0] * rec[1] : 1_048_576
  const { width: w, height: h } = p.settings
  const scale = Math.min(Math.sqrt(target / (w * h)), (model?.features?.max_side ?? 2048) / Math.max(w, h))
  const fit = (x: number) => Math.max(256, Math.floor((x * scale + 1e-6) / 16) * 16)
  return { width: fit(w), height: fit(h) }
}

/** Schätzanfragen für „Startbild erzeugen“ (zwei Varianten je Szene) */
export function startImageItems(p: StudioProject, models: ModelInfo[], scenes: StudioScene[], active?: string | null) {
  const picks = scenes.map((s) => startImageModel(models, p, s, active))
  if (!scenes.length || picks.some((m) => !m)) return null
  return picks.map((m) => ({ kind: 'txt2img', params: { model_id: m!.id, ...imageSize(p, m), batch_size: 2 } }))
}

/** Eine Folge von Aufträgen: Rechenzeit je Auftrag, Start einmal, Laden einmal je Modell. unknown zählt die ohne Zahl. */
export function sumEstimates(list: (Estimate | null | undefined)[]): { seconds: number | null; unknown: number } {
  let total = 0
  let start = 0
  let known = 0
  const loads = new Map<string, number>()
  for (const e of list) {
    if (!e || e.seconds == null) continue
    known += 1
    total += e.seconds
    start = Math.max(start, e.cold?.start ?? 0)
    const key = e.model_id ?? ''
    if (!loads.has(key)) loads.set(key, e.cold?.load ?? 0)
  }
  const load = [...loads.values()].reduce((a, b) => a + b, 0)
  return { seconds: known ? total + start + load : null, unknown: list.length - known }
}

/** Zeit je Szene: was der Server schätzt; Szenen ohne Zahl (ein Anschluss, dessen Vorlage erst im selben Lauf
 *  entsteht) aus der Rate einer Szene mit demselben Modell, hochgerechnet auf ihre Länge */
export function sceneEstimates(c: FlowCtx, scenes: StudioScene[], got: Record<string, Estimate> | null): (Estimate | null)[] {
  const out = scenes.map((s) => (got?.[s.id]?.seconds != null ? got[s.id] : null))
  const rate = new Map<string, { perSec: number; e: Estimate }>()
  scenes.forEach((s, i) => {
    const e = out[i]
    const m = sceneModel(s, c.models, c.active)?.id
    if (e && m && !rate.has(m)) rate.set(m, { perSec: (e.seconds ?? 0) / Math.max(0.5, sec(s.duration)), e })
  })
  return scenes.map((s, i) => {
    if (out[i]) return out[i]
    const m = sceneModel(s, c.models, c.active)?.id
    const r = m ? rate.get(m) : undefined
    return r ? { ...r.e, seconds: r.perSec * sec(s.duration), source: 'rough' as const } : null
  })
}

// ---------------------------------------------------------------------------------------------- Takes

/** Art, Bildrate und Seed eines Takes aus der Datenbank (api.asset), für „Seed festhalten“ */
export interface TakeInfo { kind: string; fps: number | null; seed: number | null }

