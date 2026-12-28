// Programmmonitor: spielt die Schnitt-Zeitleiste im Browser ab. Der Browser dekodiert in Hardware; jeder sichtbare
// Clip hat ein eigenes Video-Element, der nächste wird kurz vor dem Schnitt geladen (so laufen Schnitte ohne Lücke),
// bei Überblendungen spielen beide mit wechselnder Deckkraft und Lautstärke. Eine eigene Uhr führt den Abspielkopf;
// die Medien werden nur nachgezogen, wenn sie mehr als eine Viertelsekunde abweichen (wie FilmCraft: das Bild folgt
// der Uhr, nicht umgekehrt). Der fertige Export rechnet das Gleiche genau (studio_render.py), auch beim Einpassen:
// Bei fast gleichem Seitenverhältnis füllt das Bild den Rahmen (LTX-2.5 rechnet 1080p als 1920 × 1088).
// Ein Klick im Material macht ihn zum Quellmonitor: Das Asset läuft mit eigenen Bedienelementen, bis wieder etwas im
// Schnitt gewählt wird.
// Skalieren (seit 0.5.16): jede Ebene mit transform: scale() um ihren Fokuspunkt (transform-origin), wie
// studio_render.place. Mit dem Werkzeug „Skalieren“ (Z) zieht man im Bild: nach oben größer, nach unten kleiner; das
// setzt beim Loslassen einen Keyframe am Abspielkopf. Ein Klick ohne Ziehen setzt den Fokuspunkt, das Mausrad
// skaliert fein.
// Vollbild und Rechtsklick (Nutzer 3.12.2026: „in dem timeline vorschau (video oder bild) auch vollbild vorschau haben
// können und rechtsklick befehle“, „in der normalen vorschau ist aktuell auch nur rechtsklick vom browser“): Der ganze
// Monitor geht ins Vollbild (Knopf, F, Doppelklick, Rechtsklick), für Schnitt und Quelle. Im Vollbild liegt die Leiste
// mit Abspielen und Zeitbalken über dem Bild und blendet beim Abspielen mit dem Mauszeiger aus. Das Menü baut das
// Studio (onMenu), wie bei Material und Zeitleisten.

import { useEffect, useImperativeHandle, useRef, useState, type CSSProperties, type MouseEvent as ReactMouseEvent, type PointerEvent as ReactPointerEvent, type Ref, type WheelEvent as ReactWheelEvent } from 'react'
import { api, TPS, type Asset, type StudioClip, type StudioLevels, type StudioProject, type StudioText } from '../api'
import { t } from '../i18n'
import { assetFacts, assetLabel, mediaKind, previewUrl } from './Bin'
import { setLevel } from './level'
import { SCALE_MAX, SCALE_MIN, clipAt, clipScaleAt, clipSpeed, frameTicks, previousClip, sec, snapFrame, timecode, tracksOf } from './time'
import type { Tool } from './Timelines'
import { keyed, keyedState, textStyle, visibleText, visibleTexts } from './textRender'

/** Was das Rechtsklickmenü des Monitors wissen muss */
export interface MonitorMenu {
  /** Clip, der am Abspielkopf zu sehen ist (der gewählte vor dem obersten); null in einer Lücke und in der Quelle */
  clip: StudioClip | null
  fullscreen: boolean
  toggleFullscreen: () => void
}

/** Für die Tasten des Studios: F, und in der Quelle (angeklicktes Material) Leertaste und Pfeile */
export interface MonitorHandle {
  toggleFullscreen: () => void
  /** Quelle abspielen oder anhalten; false: dort läuft nichts (Bild, Schnitt) */
  toggleSource: () => boolean
  /** Quelle anhalten und um ein Bild (oder eine Sekunde) weiter: 1 vor, -1 zurück; false wie oben */
  stepSource: (direction: 1 | -1, second: boolean) => boolean
}

/** Ohne Mausbewegung blendet die Leiste im Vollbild beim Abspielen nach dieser Zeit aus */
const IDLE_MS = 2500

interface Props {
  project: StudioProject
  playhead: number
  playing: boolean
  onPlayhead: (t: number) => void
  onStop: () => void
  /** Angeklicktes Material: der Monitor zeigt dann dieses statt des Schnitts */
  source: Asset | null
  onCloseSource: () => void
  /** Werkzeug der Zeitleiste: „scale“ macht das Bild zur Fläche zum Skalieren */
  tool?: Tool
  /** gewählter Clip: den skaliert das Werkzeug, wenn er am Abspielkopf liegt */
  selectedClip?: string | null
  onCommand?: (command: string, params: Record<string, unknown>) => Promise<any>
  /** Rechtsklick ins Bild: das Studio zeigt sein Menü */
  onMenu?: (e: { clientX: number; clientY: number }, ctx: MonitorMenu) => void
  /** Abspielen und Anhalten aus der Leiste im Vollbild */
  onTogglePlay?: () => void
  /** gewählte Textblöcke (seit 1.9.0): Rahmen im Bild; ziehen verschiebt sie */
  selectedTexts?: string[]
  onSelectText?: (id: string, additive?: boolean) => void
  ref?: Ref<MonitorHandle>
}

/** Musik unter der Stimme und Effekte unter der Musik klingen in der Vorschau wie im Export: Der Server rechnet die Kurve,
 *  sobald sich am Ton des Schnitts etwas ändert; bis die neue da ist, gilt die alte. */
function useLevels(p: StudioProject) {
  const curves = useRef<StudioLevels>({})
  const { ducking, music_first } = p.settings
  const key = ducking || music_first ? JSON.stringify([p.id, ducking, music_first, p.tracks.map((x) => [x.id, x.lane, x.muted]),
    p.clips.map((c) => [c.track, c.asset_id, c.start, c.in, c.out, c.speed, c.gain_db, c.muted, c.transition?.duration])]) : ''
  useEffect(() => {
    if (!key) {
      curves.current = {}
      return
    }
    let gone = false
    const timer = window.setTimeout(() => {
      api.studioLevels(p.id).then((r) => { if (!gone) curves.current = r }, () => {})
    }, 400)
    return () => {
      gone = true
      window.clearTimeout(timer)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key])
  return curves
}

/** Absenkung eines Clips an dieser Stelle (0..1). Wer Musik ist und wer Effekt, entscheidet studio.render_plan genauso. */
function loweredTo(curves: StudioLevels, p: StudioProject, c: StudioClip, time: number): number {
  const lane = p.tracks.find((x) => x.id === c.track)?.lane
  const curve = lane === 'voice' ? undefined : p.media[c.asset_id]?.kind === 'audio' && !lane ? curves.music : curves.other
  if (!curve?.length || !curves.step) return 1
  const at = Math.max(0, sec(time) / curves.step)
  const i = Math.min(curve.length - 1, Math.floor(at))
  const next = curve[Math.min(curve.length - 1, i + 1)]
  return curve[i] + (next - curve[i]) * Math.min(1, at - i)
}

/** Ziehen eines Textblocks im Bild: Versatz als Anteil der Bildbreite/-höhe, Hilfslinien beim Einrasten in der Mitte */
interface TextDrag { id: string; dx: number; dy: number; guideV: boolean; guideH: boolean }
const round3 = (v: number) => Math.round(v * 1000) / 1000

const COVER_TOLERANCE = 0.05

interface Layer {
  clip: StudioClip
  mediaTime: number // Sekunden im Material
  opacity: number
  volume: number
  /** Stapelhöhe: V1 unten (0), darüber V2 (1) … */
  order: number
  /** Wischblende: sichtbarer Anteil von links (0 bis 1) */
  wipe?: number
  /** ausgeblendete Spur: kein Bild, der Ton läuft weiter */
  hidden: boolean
  /** stumme Spur oder stummer Clip */
  muted: boolean
  /** Skalierung zu dieser Zeit (1 = 100 %) und Fokuspunkt */
  scale: number
  anchor: [number, number]
}

const CENTER: [number, number] = [0.5, 0.5]

/** CSS für Skalierung um den Fokuspunkt, wie studio_render.place. */
function scaleStyle(scale: number, anchor: [number, number]): CSSProperties {
  if (Math.abs(scale - 1) < 1e-4) return { transform: '', transformOrigin: '' }
  return { transform: `scale(${scale})`, transformOrigin: `${anchor[0] * 100}% ${anchor[1] * 100}%` }
}

/** Abblende über Schwarz oder Weiß: Farbfläche über einer Spur */
interface Dip {
  order: number
  color: string
  opacity: number
}

const PRELOAD = 2 * TPS
const WIPE_EDGE = 0.04 // wie studio_render.WIPE_EDGE

/** Was zur Zeit t zu sehen und zu hören ist: Videospuren von V1 aufwärts, dann der Ton aller Spuren. Rechnet
 * Übergänge wie studio_render.blend: Überblendung über die Deckkraft, Abblenden mit einer Farbfläche (erste Hälfte
 * ab-, zweite aufblenden), Wischblende mit einer Maske von links. */
function layersAt(p: StudioProject, t: number): { layers: Layer[]; dips: Dip[] } {
  const layers: Layer[] = []
  const dips: Dip[] = []
  const video = [...tracksOf(p, 'video')].reverse()
  for (const track of [...video, ...tracksOf(p, 'audio')]) {
    const c = clipAt(p, track.id, t)
    if (!c) continue
    const order = track.kind === 'video' ? video.indexOf(track) : 0
    const hidden = !!(track.kind === 'video' && track.hidden)
    const local = t - c.start
    const tr = c.transition
    let opacity = 1
    let volume = 1
    let wipe: number | undefined
    if (tr && local < tr.duration) {
      const a = local / tr.duration
      volume = a
      let prevOpacity = 1
      if (tr.kind === 'dip_black' || tr.kind === 'dip_white') {
        opacity = a < 0.5 ? 0 : 1
        prevOpacity = a < 0.5 ? 1 : 0
        dips.push({ order, color: tr.kind === 'dip_black' ? '#000' : '#fff', opacity: a < 0.5 ? 2 * a : 2 - 2 * a })
      } else if (tr.kind === 'wipe') {
        wipe = a
      } else {
        opacity = a
      }
      const prev = previousClip(p, c)
      if (prev) {
        const prevMedia = prev.out + local * clipSpeed(prev)
        layers.push({ clip: prev, mediaTime: sec(prevMedia), opacity: prevOpacity, volume: 1 - a,
          order, hidden, muted: !!(track.muted || prev.muted), scale: clipScaleAt(prev, prevMedia),
          anchor: prev.anchor ?? CENTER })
      }
    }
    const media = c.in + local * clipSpeed(c)
    layers.push({ clip: c, mediaTime: sec(media), opacity: track.kind === 'video' ? opacity : 1, volume,
      order, wipe, hidden, muted: !!(track.muted || c.muted), scale: clipScaleAt(c, media), anchor: c.anchor ?? CENTER })
  }
  return { layers, dips }
}

/** Maske der Wischblende: links sichtbar, weiche Kante wie im Export. */
function wipeMask(a: number): CSSProperties {
  const x1 = a * (1 + WIPE_EDGE) * 100
  const mask = `linear-gradient(to right, #000 ${x1 - WIPE_EDGE * 100}%, transparent ${x1}%)`
  return { maskImage: mask, WebkitMaskImage: mask }
}
const NO_MASK: CSSProperties = { maskImage: '', WebkitMaskImage: '' }

/** Clips, die gleich beginnen: schon laden, damit der Schnitt sitzt. */
function upcoming(p: StudioProject, t: number): StudioClip[] {
  return p.clips.filter((c) => c.start > t && c.start - t < PRELOAD)
}

const gain = (db: number) => Math.pow(10, db / 20)

export function Monitor({ project, playhead, playing, onPlayhead, onStop, source, onCloseSource, tool, selectedClip, onCommand, onMenu, onTogglePlay, selectedTexts, onSelectText, ref }: Props) {
  const [textDrag, setTextDrag] = useState<TextDrag | null>(null)
  const textDragRef = useRef<{ id: string; x0: number; y0: number; w: number; h: number; moved: boolean } | null>(null)
  // Vollbild: der ganze Monitor; beide Ansichten (Schnitt, Quelle) haben dasselbe äußere div, React behält es beim Wechsel
  const root = useRef<HTMLDivElement>(null)
  const [full, setFull] = useState(false)
  const [idle, setIdle] = useState(false)
  const idleTimer = useRef<number | undefined>(undefined)
  const toggleFullscreen = () => {
    const el = root.current
    if (!el) return
    if (document.fullscreenElement === el) document.exitFullscreen().catch(() => {})
    else el.requestFullscreen().catch(() => {})
  }
  const sourceMedia = () => root.current?.querySelector<HTMLMediaElement>('.st-source video, .st-source audio') ?? null
  const toggleSource = () => {
    const el = sourceMedia()
    if (!el) return false
    if (el.paused) void el.play().catch(() => {})
    else el.pause()
    return true
  }
  const stepSource = (direction: 1 | -1, second: boolean) => {
    const el = sourceMedia()
    if (!el || !Number.isFinite(el.duration)) return false
    el.pause()
    const own = source?.meta?.fps
    const [n, d] = Array.isArray(own) ? own : [Number(own) || 0, 1]
    const fps = n / d || project.settings.fps[0] / project.settings.fps[1]
    // Mitte des Bildes: Genau auf der Grenze zeigt der Browser mal das eine, mal das andere
    const frame = Math.floor(el.currentTime * fps + 0.01) + direction * (second ? Math.round(fps) : 1)
    el.currentTime = Math.min(Math.max(0, (frame + 0.5) / fps), Math.max(0, el.duration - 0.5 / fps))
    return true
  }
  useImperativeHandle(ref, () => ({ toggleFullscreen, toggleSource, stepSource }))
  useEffect(() => {
    const on = () => setFull(!!root.current && document.fullscreenElement === root.current)
    document.addEventListener('fullscreenchange', on)
    return () => {
      document.removeEventListener('fullscreenchange', on)
      window.clearTimeout(idleTimer.current)
    }
  }, [])
  const wake = () => {
    setIdle(false)
    window.clearTimeout(idleTimer.current)
    idleTimer.current = window.setTimeout(() => setIdle(true), IDLE_MS)
  }
  useEffect(() => {
    if (full) wake()
    else {
      window.clearTimeout(idleTimer.current)
      setIdle(false)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [full])
  const menu = (e: ReactMouseEvent, clip: StudioClip | null) => {
    if (!onMenu) return
    e.preventDefault() // statt des Browsermenüs (Video speichern, Steuerelemente …)
    onMenu(e, { clip, fullscreen: full, toggleFullscreen })
  }
  /** Knöpfe geben den Fokus gleich ab, sonst löst die Leertaste sie ein zweites Mal aus */
  const press = (action?: () => void) => (e: ReactMouseEvent<HTMLButtonElement>) => {
    e.currentTarget.blur()
    action?.()
  }
  const fullButton = (
    <button className="btn small ghost st-mon-btn" onClick={press(toggleFullscreen)}
      title={full ? t('Vollbild beenden (Esc)', 'Exit full screen (Esc)') : t('Vorschau im Vollbild (F, Doppelklick)', 'Preview in full screen (F, double-click)')}>
      {full ? t('Vollbild beenden', 'Exit full screen') : '⛶'}
    </button>
  )

  const els = useRef(new Map<string, HTMLMediaElement>())
  const clock = useRef({ wall: 0, tick: 0 })
  const now = useRef(playhead)
  const p = project
  const levels = useLevels(p)
  // Skalieren im Bild: Vorschau während des Ziehens, erst beim Loslassen ein Befehl (ein Schritt im Rückgängig)
  const [preview, setPreview] = useState<{ id: string; scale: number } | null>(null)
  const dragRef = useRef<{ id: string; y: number; x: number; start: number; moved: boolean } | null>(null)
  const wheelTimer = useRef<number | undefined>(undefined)
  const scaleOf = (l: Layer) => (preview && preview.id === l.clip.id ? preview.scale : l.scale)
  // MKV, MOV & Co. spielt der Browser über ihre H.264-Vorschau
  const urlOf = (c: StudioClip) => p.assets[c.asset_id]?.preview ?? p.assets[c.asset_id]?.url ?? ''
  const kindOf = (c: StudioClip) => p.media[c.asset_id]?.kind ?? 'video'
  /** Füllen, wenn das Seitenverhältnis höchstens 5 % abweicht (wie studio_render.target_size), sonst einpassen. */
  const fitOf = (c: StudioClip): 'cover' | 'contain' => {
    const m = p.media[c.asset_id]
    if (!m?.width || !m?.height) return 'contain'
    const off = m.width / m.height / (p.settings.width / p.settings.height)
    return Math.abs(off - 1) <= COVER_TOLERANCE ? 'cover' : 'contain'
  }

  const sync = (time: number, isPlaying: boolean) => {
    const { layers } = layersAt(p, time)
    const byId = new Map(layers.map((l) => [l.clip.id, l]))
    els.current.forEach((el, id) => {
      const layer = byId.get(id)
      if (!layer) {
        if (!el.paused) el.pause()
        if (el instanceof HTMLVideoElement) el.style.opacity = '0'
        const c = p.clips.find((x) => x.id === id)
        if (c && Math.abs(el.currentTime - sec(c.in)) > 0.05 && el.readyState > 0) el.currentTime = sec(c.in)
        return
      }
      if (el instanceof HTMLVideoElement) {
        el.style.opacity = String(layer.hidden ? 0 : layer.opacity)
        Object.assign(el.style, layer.wipe !== undefined ? wipeMask(layer.wipe) : NO_MASK, scaleStyle(scaleOf(layer), layer.anchor))
      }
      el.muted = layer.muted
      setLevel(el, gain(layer.clip.gain_db) * layer.volume * loweredTo(levels.current, p, layer.clip, time), isPlaying)
      // Geschwindigkeit: der Browser behält die Tonhöhe, wie der Export (atempo)
      const rate = clipSpeed(layer.clip)
      if (el.playbackRate !== rate) el.playbackRate = rate
      const drift = Math.abs(el.currentTime - layer.mediaTime)
      if (isPlaying) {
        if (el.paused) el.play().catch(() => {})
        if (drift > 0.25 * Math.max(1, rate)) el.currentTime = layer.mediaTime
      } else {
        if (!el.paused) el.pause()
        if (drift > 0.03) el.currentTime = layer.mediaTime
      }
    })
  }

  // Abspielen: eigene Uhr, Abspielkopf etwa 20-mal je Sekunde an die Zeitleiste melden
  const running = useRef(false)
  useEffect(() => {
    if (!playing) {
      running.current = false
      sync(playhead, false)
      return
    }
    // Am Ende oder dahinter gestartet: von vorn, wie jeder Player. Bis 1.9.15 tat „Abspielen“ dort nichts, also auch nach
    // jedem zu Ende gespielten Film. Wird das Projekt beim Abspielen nur neu geladen, läuft es an seiner Stelle weiter.
    const from = !running.current && playhead >= p.edit_duration - frameTicks(p) ? 0 : playhead
    running.current = true
    clock.current = { wall: performance.now(), tick: from }
    let frame = 0
    let lastEmit = 0
    const step = (ms: number) => {
      const time = clock.current.tick + ((ms - clock.current.wall) / 1000) * TPS
      now.current = time
      if (time >= p.edit_duration) {
        sync(p.edit_duration, false)
        onPlayhead(p.edit_duration)
        onStop()
        return
      }
      sync(time, true)
      if (ms - lastEmit > 50) {
        lastEmit = ms
        onPlayhead(Math.round(time))
      }
      frame = requestAnimationFrame(step)
    }
    frame = requestAnimationFrame(step)
    return () => cancelAnimationFrame(frame)
    // Nur Start/Stopp und ein neues Projekt setzen die Uhr; der gemeldete Abspielkopf nicht.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, p])

  useEffect(() => {
    if (!playing) sync(playhead, false)
  })

  if (source) {
    const kind = mediaKind(source)
    const m = source.meta ?? {}
    const ratio = m.width && m.height ? m.width / m.height : p.settings.width / p.settings.height
    return (
      <div className="st-monitor" ref={root} onContextMenu={(e) => menu(e, null)}>
        <div className="st-stage">
          <div className="st-screen st-source" style={{ '--ar': ratio } as CSSProperties}>
            {/* nofullscreen: Vollbild nur für den ganzen Monitor, damit das Studio-Menü auch dort erscheint */}
            {kind === 'video' && previewUrl(source) && <video key={source.id} src={previewUrl(source)!} controls controlsList="nofullscreen" autoPlay playsInline
              onDoubleClick={(e) => { e.preventDefault(); toggleFullscreen() }} />}
            {kind === 'image' && <img key={source.id} src={source.url} alt="" draggable={false} onDoubleClick={toggleFullscreen} />}
            {kind === 'video' && !previewUrl(source) && (
              <div className="st-empty">
                <div>
                  {t('Diese Datei spielt der Browser nicht ab (etwa FFV1 oder ProRes). NVAI-open legt eine Vorschau an; sie erscheint hier, sobald sie fertig ist.',
                    'The browser cannot play this file (e.g. FFV1 or ProRes). NVAI-open makes a preview; it shows up here as soon as it is ready.')}
                  <p className="st-actions" style={{ justifyContent: 'center' }}>
                    <button className="btn small" onClick={() => api.assetPreview(source.id).catch(() => {})}>{t('Vorschau erstellen', 'Make a preview')}</button>
                    <a className="btn small ghost" href={source.url} download>{t('Original herunterladen', 'Download the original')}</a>
                  </p>
                </div>
              </div>
            )}
            {kind === 'audio' && (
              <div className="st-source-audio">
                <span>♪</span>
                <audio key={source.id} src={source.url} controls autoPlay />
              </div>
            )}
          </div>
        </div>
        <div className="st-monitor-bar">
          <span className="st-source-tag">{t('Quelle', 'Source')}</span>
          <span className="st-source-name" title={assetLabel(source)}>{assetLabel(source)}</span>
          <span className="muted small">
            {assetFacts(source).join(' · ')}
            {source.meta?.preview && <> · {t('Vorschau H.264', 'H.264 preview')} · <a href={source.url} download>{t('Original', 'original')}</a></>}
          </span>
          <button className="btn small ghost st-format" onClick={onCloseSource} title="Esc">
            {t('Zurück zum Schnitt', 'Back to the edit')}
          </button>
          {fullButton}
        </div>
      </div>
    )
  }

  const time = playing ? now.current : playhead
  const { layers, dips } = layersAt(p, time)
  const mounted = new Map<string, StudioClip>()
  for (const l of layers) mounted.set(l.clip.id, l.clip)
  for (const c of upcoming(p, time)) mounted.set(c.id, c)
  const videoIds = new Set(tracksOf(p, 'video').map((tr) => tr.id))
  const visual = layers.filter((l) => videoIds.has(l.clip.track))
  const ratio = p.settings.width / p.settings.height
  const bottomUp = [...tracksOf(p, 'video')].reverse().map((tr) => tr.id)

  // Werkzeug „Skalieren“: der gewählte Clip, wenn er am Abspielkopf zu sehen ist, sonst der oberste sichtbare
  const scaling = tool === 'scale' && !playing && !!onCommand
  const shown = visual.filter((l) => !l.hidden)
  const target = shown.find((l) => l.clip.id === selectedClip) ?? shown.reduce<Layer | undefined>((top, l) => (!top || l.order >= top.order ? l : top), undefined)
  const clampScale = (v: number) => Math.min(SCALE_MAX, Math.max(SCALE_MIN, v))
  const commitScale = async (id: string, value: number) => {
    await onCommand?.('clip.key', { id, at: playhead, value: Math.round(value * 1000) / 1000 })
    setPreview(null)
  }
  const onDown = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (!scaling || !target || e.button !== 0) return
    e.currentTarget.setPointerCapture(e.pointerId)
    dragRef.current = { id: target.clip.id, y: e.clientY, x: e.clientX, start: scaleOf(target), moved: false }
  }
  const onMove = (e: ReactPointerEvent<HTMLDivElement>) => {
    const d = dragRef.current
    if (!d) return
    if (Math.abs(d.y - e.clientY) > 3 || Math.abs(d.x - e.clientX) > 3) d.moved = true
    if (d.moved) setPreview({ id: d.id, scale: clampScale(d.start * Math.exp((d.y - e.clientY) / 200)) })
  }
  const onUp = (e: ReactPointerEvent<HTMLDivElement>) => {
    const d = dragRef.current
    dragRef.current = null
    if (!d) return
    if (!d.moved) {
      // Klick ohne Ziehen: dieser Punkt bleibt beim Skalieren stehen
      const r = e.currentTarget.getBoundingClientRect()
      const at = (v: number) => Math.round(Math.min(1, Math.max(0, v)) * 1000) / 1000
      onCommand?.('clip.update', { id: d.id, anchor: [at((e.clientX - r.left) / r.width), at((e.clientY - r.top) / r.height)] })
    } else if (preview) {
      commitScale(d.id, preview.scale)
    }
  }
  const onWheel = (e: ReactWheelEvent<HTMLDivElement>) => {
    if (!scaling || !target) return
    const id = target.clip.id
    const value = clampScale(scaleOf(target) * (e.deltaY < 0 ? 1.05 : 1 / 1.05))
    setPreview({ id, scale: value })
    window.clearTimeout(wheelTimer.current)
    wheelTimer.current = window.setTimeout(() => commitScale(id, value), 350)
  }

  // Textblöcke (seit 1.9.0): wie im Export über allen Videospuren. Angehalten lassen sie sich wählen und ziehen; das
  // Werkzeug Text setzt mit einem Klick ins Leere einen neuen Block am Abspielkopf
  const texts = visibleTexts(p, time)
  const textLive = !playing && !!onCommand && (tool === 'select' || tool === 'text')
  const textTool = textLive && tool === 'text'
  // Ein gewählter Block, der gerade ein- oder ausblendet (oder noch kein Zeichen tippt), bleibt als Umriss greifbar
  const ghosts = new Set<string>()
  if (!playing) {
    for (const id of selectedTexts ?? []) {
      const x = p.texts?.find((o) => o.id === id)
      if (!x || time < x.start || time >= x.start + x.duration) continue
      const shownNow = texts.find((v) => v.x.id === id)
      if (!shownNow || shownNow.st.opacity < 0.3 || shownNow.st.chars === 0) {
        ghosts.add(id)
        if (!shownNow) texts.push({ x, st: keyedState(x, time), layer: Number(x.track.slice(1)) || 1 })
      }
    }
  }
  const textAt = (id: string) => p.texts?.find((o) => o.id === id)
  const downText = (e: ReactPointerEvent<HTMLDivElement>, x: StudioText) => {
    if (e.button !== 0 || !textLive) return
    e.stopPropagation()
    onSelectText?.(x.id, e.shiftKey || e.ctrlKey || e.metaKey)
    const layer = (e.currentTarget.parentElement as HTMLElement).getBoundingClientRect()
    e.currentTarget.setPointerCapture(e.pointerId)
    textDragRef.current = { id: x.id, x0: e.clientX, y0: e.clientY, w: Math.max(1, layer.width), h: Math.max(1, layer.height), moved: false }
  }
  const moveText = (e: ReactPointerEvent<HTMLDivElement>) => {
    const d = textDragRef.current
    const x = d && textAt(d.id)
    if (!d || !x) return
    if (!d.moved && Math.abs(e.clientX - d.x0) + Math.abs(e.clientY - d.y0) < 3) return
    d.moved = true
    let dx = (e.clientX - d.x0) / d.w
    let dy = (e.clientY - d.y0) / d.h
    const base = keyedState(x, playhead)
    let guideV = false
    let guideH = false
    if (!e.shiftKey) {
      // an der Bildmitte einrasten (mit Umschalt frei)
      if (Math.abs(base.x + dx - 0.5) < 0.012) { dx = 0.5 - base.x; guideV = true }
      if (Math.abs(base.y + dy - 0.5) < 0.012) { dy = 0.5 - base.y; guideH = true }
    }
    setTextDrag({ id: d.id, dx, dy, guideV, guideH })
  }
  const upText = async () => {
    const d = textDragRef.current
    textDragRef.current = null
    const x = d && textAt(d.id)
    if (!d || !x || !d.moved || !textDrag || textDrag.id !== d.id) {
      setTextDrag(null)
      return
    }
    const base = keyedState(x, playhead)
    const pos = { x: round3(base.x + textDrag.dx), y: round3(base.y + textDrag.dy) }
    // mit Keys für die Lage setzt Ziehen einen Key am Abspielkopf (Animation), sonst die Lage des ganzen Blocks
    if (keyed(x, 'x') || keyed(x, 'y')) await onCommand?.('text.key', { id: x.id, at: playhead, ...pos })
    else await onCommand?.('text.update', { id: x.id, ...pos })
    setTextDrag(null)
  }
  const placeText = async (e: ReactPointerEvent<HTMLDivElement>) => {
    if (!textTool || e.button !== 0 || e.target !== e.currentTarget) return
    e.stopPropagation()
    const r = e.currentTarget.getBoundingClientRect()
    const res = await onCommand?.('text.add', {
      start: snapFrame(p, playhead),
      x: round3((e.clientX - r.left) / Math.max(1, r.width)),
      y: round3((e.clientY - r.top) / Math.max(1, r.height)),
    })
    if (res?.id) {
      onSelectText?.(res.id)
      window.dispatchEvent(new CustomEvent('nvai:text-edit', { detail: res.id }))
    }
  }

  // Zeitbalken im Vollbild (die Zeitleiste ist dann nicht zu sehen): Klicken oder Ziehen setzt den Abspielkopf
  const scrubTo = (e: ReactPointerEvent<HTMLDivElement>) => {
    const r = e.currentTarget.getBoundingClientRect()
    const f = Math.min(1, Math.max(0, (e.clientX - r.left) / Math.max(1, r.width)))
    onPlayhead(snapFrame(p, Math.round(f * p.edit_duration)))
  }
  const pct = p.edit_duration > 0 ? Math.min(100, (time / p.edit_duration) * 100) : 0

  return (
    <div className={`st-monitor${full ? ' st-full' : ''}${full && idle && playing ? ' st-idle' : ''}`} ref={root}
      onContextMenu={(e) => menu(e, target?.clip ?? null)} onPointerMove={full ? wake : undefined}>
      <div className="st-stage">
      <div className={`st-screen${scaling ? ' st-scaling' : ''}`} style={{ '--ar': ratio } as CSSProperties}
        onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp} onWheel={onWheel}
        onDoubleClick={() => { if (!scaling) toggleFullscreen() }}>
        {[...mounted.values()].map((c) => {
          const kind = kindOf(c)
          const visible = visual.find((l) => l.clip.id === c.id)
          // je Spur zehn Stufen: der vorige Clip, darüber der Clip, darüber die Farbfläche einer Abblende
          const z = 10 + Math.max(0, bottomUp.indexOf(c.track)) * 10 + (c.transition ? 2 : 1)
          if (kind === 'image') {
            return visible && !visible.hidden ? (
              <img key={c.id} src={urlOf(c)} alt="" draggable={false}
                style={{ opacity: visible.opacity, zIndex: z, objectFit: fitOf(c), ...(visible.wipe !== undefined ? wipeMask(visible.wipe) : {}),
                  ...scaleStyle(scaleOf(visible), visible.anchor) }} />
            ) : null
          }
          if (kind === 'audio' || !videoIds.has(c.track)) {
            return (
              <audio
                key={c.id}
                src={urlOf(c)}
                preload="auto"
                ref={(el) => {
                  if (el) els.current.set(c.id, el)
                  else els.current.delete(c.id)
                }}
              />
            )
          }
          return (
            <video
              key={c.id}
              src={urlOf(c)}
              preload="auto"
              playsInline
              style={{ opacity: visible && !visible.hidden ? visible.opacity : 0, zIndex: z, objectFit: fitOf(c) }}
              ref={(el) => {
                if (el) els.current.set(c.id, el)
                else els.current.delete(c.id)
              }}
            />
          )
        })}
        {dips.map((d) => (
          <div key={`dip-${d.order}`} className="st-dip" style={{ background: d.color, opacity: d.opacity, zIndex: 13 + d.order * 10 }} />
        ))}
        {(texts.length > 0 || textTool) && (
          <div className={`st-text-layer${textLive ? ' st-text-live' : ''}${textTool ? ' st-text-tool' : ''}`}
            onPointerDown={placeText} onDoubleClick={(e) => textTool && e.stopPropagation()}
            title={textTool ? t('Klick: Textblock am Abspielkopf einfügen', 'Click: add a text block at the playhead') : undefined}>
            {texts.map(({ x, st, layer }) => {
              const shownSt = textDrag?.id === x.id ? { ...st, x: st.x + textDrag.dx, y: st.y + textDrag.dy } : st
              const ghost = ghosts.has(x.id)
              const { outer, inner } = textStyle(x, ghost ? { ...shownSt, opacity: 0.35, chars: null } : shownSt)
              return (
                <div key={x.id} className={`st-text${selectedTexts?.includes(x.id) ? ' st-sel' : ''}${ghost ? ' st-ghost' : ''}`}
                  style={{ ...outer, zIndex: layer * 10 }}
                  title={textLive ? t('Ziehen: verschieben (Mitte rastet ein, Umschalt frei) · Doppelklick: Text bearbeiten', 'Drag: move (snaps to the centre, Shift moves freely) · Double click: edit the text') : undefined}
                  onPointerDown={(e) => downText(e, x)} onPointerMove={moveText} onPointerUp={upText}
                  onPointerCancel={() => { textDragRef.current = null; setTextDrag(null) }}
                  onDoubleClick={(e) => { e.stopPropagation(); window.dispatchEvent(new CustomEvent('nvai:text-edit', { detail: x.id })) }}>
                  <span style={inner}>{visibleText(x, ghost ? { ...shownSt, chars: null } : shownSt)}</span>
                </div>
              )
            })}
            {(textTool || textDrag) && <div className="st-safe" />}
            {textDrag?.guideV && <div className="st-guide st-guide-v" />}
            {textDrag?.guideH && <div className="st-guide st-guide-h" />}
          </div>
        )}
        {scaling && target && (
          <>
            <div className="st-anchor" style={{ left: `${target.anchor[0] * 100}%`, top: `${target.anchor[1] * 100}%` }} />
            <div className="st-scale-hud">
              <b>{Math.round(scaleOf(target) * 100)} %</b>{' '}
              {t('Ziehen: skalieren (Keyframe am Abspielkopf) · Klick: Fokuspunkt · Mausrad: fein',
                'Drag: scale (keyframe at the playhead) · Click: focus point · Wheel: fine')}
            </div>
          </>
        )}
        {p.clips.length === 0 && (
          <div className="st-empty">
            {t('Noch nichts im Schnitt. Szenen erzeugen und „Übernehmen“, oder Material auf eine Spur ziehen.',
              'Nothing in the edit yet. Generate scenes and "Conform", or drag media onto a track.')}
          </div>
        )}
      </div>
      </div>
      <div className="st-monitor-bar">
        {full && (
          <button className="btn small st-mon-btn" disabled={!p.clips.length} onClick={press(onTogglePlay)}
            title={t('Abspielen (Leertaste)', 'Play (Space)')}>
            {playing ? '❚❚' : '▶'}
          </button>
        )}
        <span className="st-timecode">{timecode(time, p.settings.fps)}</span>
        {full && (
          <div className="st-scrub" title={t('Klicken oder ziehen: Abspielkopf', 'Click or drag: playhead')}
            onPointerDown={(e) => {
              if (e.button !== 0) return
              e.currentTarget.setPointerCapture(e.pointerId)
              if (playing) onStop()
              scrubTo(e)
            }}
            onPointerMove={(e) => {
              if (e.currentTarget.hasPointerCapture(e.pointerId)) scrubTo(e)
            }}>
            <div className="st-scrub-fill" style={{ width: `${pct}%` }} />
            <div className="st-scrub-knob" style={{ left: `${pct}%` }} />
          </div>
        )}
        <span className="muted small">/ {timecode(p.edit_duration, p.settings.fps)}</span>
        <span className="muted small st-format">
          {p.settings.width} × {p.settings.height} · {(p.settings.fps[0] / p.settings.fps[1]).toFixed(p.settings.fps[1] === 1 ? 0 : 2)} fps
        </span>
        {fullButton}
      </div>
    </div>
  )
}
