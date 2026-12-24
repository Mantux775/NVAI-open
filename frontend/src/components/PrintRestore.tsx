// Produktdruck wiederherstellen (seit 2.12.2026, Auftrag text_restore): der echte Druck eines Produkts aus einer
// scharfen Vorlage zurück aufs Video, in dem das Videomodell ihn zerlaufen ließ. Hier: die Vorlage wählen und bei einem
// Foto das Etikett als Rechteck aufziehen. Daraus wird eine Maske in Größe der Vorlage (weiß = Etikett mit Druck);
// ein Packshot auf schlichtem Grund geht ohne. Seit 3.12.2026 dazu: Suchbereiche je Einstellung (ein Bild des Videos
// wählen, ein Rechteck um das Produkt ziehen), Art des Ersetzens, Schärfe, Tipps und die Rückmeldung je Einstellung.
import { useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from 'react'
import { createPortal } from 'react-dom'
import { api, fileUrl, type Asset } from '../api'
import { decimal, t } from '../i18n'
import { NumSlider } from './NumSlider'

type Rect = { x0: number; y0: number; x1: number; y1: number }

/** Suchbereiche: Bildnummer -> [x0, y0, x1, y1] in Pixeln des Videos */
export type PrintBoxes = Record<string, number[]>
/** Eine Einstellung aus dem letzten Lauf (meta.text_restore.shot_list): Bilder a bis b-1; fit = wie gut der Druck passt
 *  (1 = genau; fehlt bei Läufen vor dem 24.12.2026) */
export type PrintShot = { a: number; b: number; found: number; kept: boolean; box: boolean; fit?: number | null }
export type PrintReplace = 'label' | 'print only' | 'whole area'
/** Das Video, auf dem die Suchbereiche gezogen werden; Maße und Bildrate aus seinen Metadaten */
export interface PrintVideo { url: string; width?: number; height?: number; fps?: number; frames?: number }

export function printVideoOf(a: Asset | undefined | null): PrintVideo | null {
  if (!a) return null
  const m = a.meta ?? {}
  const fps = Array.isArray(m.fps) ? Number(m.fps[0]) / Number(m.fps[1] || 1) : Number(m.fps)
  const frames = Number(m.frames) || (Number(m.duration_s) && fps ? Math.round(Number(m.duration_s) * fps) : 0)
  return {
    url: a.url, width: Number(m.width) || undefined, height: Number(m.height) || undefined,
    fps: Number.isFinite(fps) && fps > 0 ? fps : undefined, frames: frames || undefined,
  }
}

/** Stand eines wiederhergestellten Videos: Einstellungen (leer vor dem 3.12.2026), Verfolgung als Adresse, Bilder */
export interface PrintInfo { shots: PrintShot[]; track?: string | null; restored?: number | null }

/** Aus einem Asset (Verlauf, Generieren); im Studio steht dasselbe in project.assets[id].print */
export function printInfoOf(a: Asset | undefined | null): PrintInfo | null {
  const tr = a?.meta?.text_restore
  if (!tr) return null
  return {
    shots: Array.isArray(tr.shot_list) ? tr.shot_list : [],
    track: a?.meta?.print_track ? fileUrl(String(a.meta.print_track)) : null,
    restored: typeof tr.restored === 'number' ? tr.restored : null,
  }
}

/** Einstellungen ohne Fund, in denen (noch) kein Suchbereich liegt */
export function printMissing(shots: PrintShot[], boxes: PrintBoxes): PrintShot[] {
  return shots.filter((x) => shotState(x) === 'miss'
    && !Object.keys(boxes).some((f) => Number(f) >= x.a && Number(f) < x.b))
}

/** Darunter ist ein Fund unsicher: In den Messungen passten falsche Stellen (Wand, Haar, Bademantel) mit höchstens 0,62,
 *  richtige meist über 0,7 (wie SURE in ptr_core) */
const SURE_FIT = 0.6

/** Zustand einer Einstellung: unverändert (der Clip zeichnet den Druck schon richtig), gefunden, unsicher (passt schwach
 *  oder nur in Teilen), nicht */
function shotState(s: PrintShot): 'kept' | 'found' | 'weak' | 'miss' {
  if (s.kept) return 'kept'
  if (s.found <= 0) return 'miss'
  return s.found < 0.5 * (s.b - s.a) || (s.fit ?? 1) < SURE_FIT ? 'weak' : 'found'
}

/** Das Etikett auf der Vorlage als Rechteck aufziehen; beim Loslassen wird daraus eine Maske (PNG) hochgeladen */
export function LabelRect({ src, maskId, onMask, folder }: {
  src: string; maskId: string | null; onMask: (id: string | null) => void; folder?: string
}) {
  const img = useRef<HTMLImageElement>(null)
  // während des Ziehens in einer Referenz: die Ereignisse lesen sie sofort, nicht erst nach dem nächsten Zeichnen
  const dragRef = useRef<Rect | null>(null)
  const [drag, setDragState] = useState<Rect | null>(null)
  const setDrag = (r: Rect | null) => { dragRef.current = r; setDragState(r) }
  const [shown, setShown] = useState<Rect | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const pos = (e: ReactPointerEvent) => {
    const r = img.current!.getBoundingClientRect()
    return { x: Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), y: Math.min(1, Math.max(0, (e.clientY - r.top) / r.height)) }
  }
  const finish = async (r: Rect) => {
    const el = img.current
    if (!el) return
    const x0 = Math.min(r.x0, r.x1), x1 = Math.max(r.x0, r.x1), y0 = Math.min(r.y0, r.y1), y1 = Math.max(r.y0, r.y1)
    if (x1 - x0 < 0.03 || y1 - y0 < 0.03) return          // ein Klick ohne Ziehen
    setShown({ x0, y0, x1, y1 })
    setBusy(true)
    setError(null)
    try {
      const w = el.naturalWidth, h = el.naturalHeight
      const c = document.createElement('canvas')
      c.width = w
      c.height = h
      const g = c.getContext('2d')!
      g.fillStyle = '#000'
      g.fillRect(0, 0, w, h)
      g.fillStyle = '#fff'
      g.fillRect(Math.round(x0 * w), Math.round(y0 * h), Math.round((x1 - x0) * w), Math.round((y1 - y0) * h))
      const blob = await new Promise<Blob | null>((res) => c.toBlob(res, 'image/png'))
      if (!blob) throw new Error(t('Maske ließ sich nicht erzeugen.', 'Could not create the mask.'))
      const a = await api.upload(new File([blob], 'label_mask.png', { type: 'image/png' }), folder)
      onMask(a.id)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }
  const box = drag ?? shown
  return (
    <div className="print-rect-wrap">
      <div className="print-rect"
        onPointerDown={(e) => {
          if (!img.current) return
          ;(e.target as Element).setPointerCapture?.(e.pointerId)
          const p = pos(e)
          setDrag({ x0: p.x, y0: p.y, x1: p.x, y1: p.y })
        }}
        onPointerMove={(e) => {
          const d = dragRef.current
          if (!d) return
          const p = pos(e)
          setDrag({ ...d, x1: p.x, y1: p.y })
        }}
        onPointerUp={(e) => {
          const d = dragRef.current
          if (!d) return
          const p = pos(e)
          setDrag(null)
          void finish({ ...d, x1: p.x, y1: p.y })
        }}>
        <img ref={img} src={src} alt="" draggable={false} />
        {box && (
          <div className="print-rect-box" style={{
            left: `${Math.min(box.x0, box.x1) * 100}%`, top: `${Math.min(box.y0, box.y1) * 100}%`,
            width: `${Math.abs(box.x1 - box.x0) * 100}%`, height: `${Math.abs(box.y1 - box.y0) * 100}%`,
          }} />
        )}
      </div>
      <div className="flow-row">
        <span className="muted small">
          {busy ? t('Maske wird angelegt …', 'Creating the mask …')
            : maskId ? t('Etikett markiert: nur dort wird der Druck ersetzt.', 'Label marked: the print is replaced only there.')
              : t('Bei einem Foto: ein Rechteck um allen Druck des Etiketts ziehen. Ein Packshot auf schlichtem Grund geht ohne.',
                'For a photo: drag a rectangle around all the print on the label. A packshot on a plain background works without.')}
        </span>
        {maskId && !busy && (
          <button type="button" className="btn small ghost" onClick={() => { setShown(null); onMask(null) }}>
            {t('Markierung entfernen', 'Remove the mark')}
          </button>
        )}
      </div>
      {error && <p className="warn-text small">{error}</p>}
    </div>
  )
}

/** Leiste über dem Video: je Einstellung des letzten Laufs ein Abschnitt (grün gefunden, orange unsicher, rot nicht
 *  gefunden, grau unverändert); ein Klick springt in die Mitte der Einstellung */
function ShotStrip({ shots, total, frame, onSeek }: {
  shots: PrintShot[]; total: number; frame: number; onSeek: (f: number) => void
}) {
  const end = Math.max(total, ...shots.map((s) => s.b))
  return (
    <div className="print-shots" role="group" aria-label={t('Einstellungen', 'Shots')}>
      {shots.map((s, i) => {
        const st = shotState(s)
        const found = t(`gefunden in ${s.found} von ${s.b - s.a} Bildern`, `found in ${s.found} of ${s.b - s.a} frames`)
          + (typeof s.fit === 'number' ? t(`, Passung ${decimal(s.fit.toFixed(2))}`, `, fit ${decimal(s.fit.toFixed(2))}`) : '')
        const label = st === 'kept' ? t('unverändert: der Clip zeichnet den Druck schon richtig', 'left as it is: the clip already draws the print right')
          : st === 'found' ? found
            : st === 'weak' ? t(`unsicher, ${found}`, `unsure, ${found}`)
              : t('nicht gefunden: hier einen Suchbereich ziehen', 'not found: drag a search box here')
        return (
          <button key={`${s.a}-${s.b}`} type="button"
            className={`print-shot ${st}${s.box ? ' boxed' : ''}${frame >= s.a && frame < s.b ? ' here' : ''}`}
            style={{ flexGrow: Math.max(1, s.b - s.a) / end }}
            title={t(`Einstellung ${i + 1} (Bild ${s.a}–${s.b - 1}): ${label}`, `Shot ${i + 1} (frames ${s.a}–${s.b - 1}): ${label}`)}
            onClick={() => onSeek(Math.floor((s.a + s.b - 1) / 2))}>
            {i + 1}
          </button>
        )
      })}
    </div>
  )
}

/** Suchbereiche je Einstellung (seit 3.12.2026): ein Bild des Videos wählen und ein grobes Rechteck um das Produkt
 *  ziehen. Für kleine Produkte neben einem Gesicht, die die Suche nicht oder an der falschen Stelle findet. Ein Bild
 *  der Einstellung genügt; die Bildnummer kommt aus der Zeit im Video und seiner Bildrate. Das gefundene Etikett muss
 *  0,15- bis 2,5-mal so groß sein wie das Rechteck (ptr_core, gegen einen winzigen Treffer aufs Logo): grob, aber nicht
 *  viel größer als das Sechsfache des Etiketts. In der schmalen Spalte ist das Produkt klein, darum „Groß ziehen“. */
export function SearchBoxes({ video, boxes, onChange, shots = [] }: {
  video: PrintVideo; boxes: PrintBoxes; onChange: (b: PrintBoxes) => void; shots?: PrintShot[]
}) {
  const vid = useRef<HTMLVideoElement>(null)
  const dragRef = useRef<Rect | null>(null)
  const [drag, setDragState] = useState<Rect | null>(null)
  const setDrag = (r: Rect | null) => { dragRef.current = r; setDragState(r) }
  const [frame, setFrame] = useState(0)
  const [dims, setDims] = useState<{ w: number; h: number; dur: number } | null>(null)
  const [big, setBig] = useState(false)
  useEffect(() => {
    if (!big) return
    const close = (e: KeyboardEvent) => { if (e.key === 'Escape') setBig(false) }
    window.addEventListener('keydown', close)
    return () => window.removeEventListener('keydown', close)
  }, [big])
  const fps = video.fps ?? 24
  const total = Math.max(1, video.frames ?? Math.round((dims?.dur ?? 0) * fps))
  const W = video.width ?? dims?.w ?? 0
  const H = video.height ?? dims?.h ?? 0
  const seek = (f: number) => {
    const ff = Math.min(total - 1, Math.max(0, Math.round(f)))
    setFrame(ff)
    const v = vid.current
    if (v && v.readyState >= 1) v.currentTime = (ff + 0.5) / fps
  }
  // erster Halt: die erste Einstellung ohne Fund und ohne Suchbereich, dann die erste unsichere, sonst der Anfang; ist
  // die Länge noch unbekannt (Metadaten ohne Bildzahl), holt das Laden des Videos den Sprung nach
  const target = useRef<number | null>(null)
  useEffect(() => {
    const miss = shots.find((s) => shotState(s) === 'miss' && !s.box) ?? shots.find((s) => shotState(s) === 'weak' && !s.box)
    target.current = miss ? Math.floor((miss.a + miss.b - 1) / 2) : null
    if (target.current !== null) seek(target.current)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [video.url])
  const pos = (e: ReactPointerEvent) => {
    const r = vid.current!.getBoundingClientRect()
    return { x: Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), y: Math.min(1, Math.max(0, (e.clientY - r.top) / r.height)) }
  }
  const finish = (r: Rect) => {
    const x0 = Math.min(r.x0, r.x1), x1 = Math.max(r.x0, r.x1), y0 = Math.min(r.y0, r.y1), y1 = Math.max(r.y0, r.y1)
    if (x1 - x0 < 0.02 || y1 - y0 < 0.02 || !W || !H) return
    // ein Suchbereich je Einstellung: einer in derselben Einstellung wird ersetzt
    const cur = shots.find((s) => frame >= s.a && frame < s.b)
    const rest = Object.fromEntries(Object.entries(boxes).filter(([f]) => !cur || Number(f) < cur.a || Number(f) >= cur.b))
    onChange({ ...rest, [String(frame)]: [Math.round(x0 * W), Math.round(y0 * H), Math.round(x1 * W), Math.round(y1 * H)] })
  }
  const shotOf = (f: number) => shots.find((s) => f >= s.a && f < s.b)
  const cur = shotOf(frame)
  // sichtbar: der Suchbereich dieses Bildes, bei bekannten Einstellungen der dieser Einstellung
  const shown = Object.entries(boxes).filter(([f]) => Number(f) === frame || (!!cur && shotOf(Number(f)) === cur))
  const pct = (b: number[]) => W && H ? {
    left: `${(b[0] / W) * 100}%`, top: `${(b[1] / H) * 100}%`,
    width: `${((b[2] - b[0]) / W) * 100}%`, height: `${((b[3] - b[1]) / H) * 100}%`,
  } : { display: 'none' }
  const entries = Object.entries(boxes).sort((a, b) => Number(a[0]) - Number(b[0]))
  const secs = (f: number) => decimal((f / fps).toFixed(2))
  const hint = t('Ein Bild der Einstellung wählen und ein grobes Rechteck um das Produkt ziehen, höchstens etwa sechsmal so groß wie das Etikett. Eines je Einstellung.',
    'Pick a frame of the shot and drag a rough rectangle around the product, at most about six times the size of the label. One per shot.')
  const editor = (large: boolean) => (
    <div className={`print-rect-wrap${large ? ' large' : ''}`}>
      {shots.length > 1 && <ShotStrip shots={shots} total={total} frame={frame} onSeek={seek} />}
      <div className="print-rect print-video"
        onPointerDown={(e) => {
          if (!vid.current) return
          ;(e.target as Element).setPointerCapture?.(e.pointerId)
          const p = pos(e)
          setDrag({ x0: p.x, y0: p.y, x1: p.x, y1: p.y })
        }}
        onPointerMove={(e) => {
          const d = dragRef.current
          if (!d) return
          const p = pos(e)
          setDrag({ ...d, x1: p.x, y1: p.y })
        }}
        onPointerUp={(e) => {
          const d = dragRef.current
          if (!d) return
          const p = pos(e)
          setDrag(null)
          finish({ ...d, x1: p.x, y1: p.y })
        }}>
        <video ref={vid} src={video.url} muted playsInline preload="auto"
          onLoadedMetadata={(e) => {
            const v = e.currentTarget
            setDims({ w: v.videoWidth, h: v.videoHeight, dur: v.duration })
            const n = Math.max(1, video.frames ?? Math.round(v.duration * fps))
            const ff = Math.min(n - 1, Math.max(0, target.current ?? frame))
            target.current = null
            setFrame(ff)
            v.currentTime = (ff + 0.5) / fps
          }} />
        {shown.map(([f, b]) => <div key={f} className="print-rect-box print-search-box" style={pct(b)} />)}
        {drag && (
          <div className="print-rect-box print-search-box" style={{
            left: `${Math.min(drag.x0, drag.x1) * 100}%`, top: `${Math.min(drag.y0, drag.y1) * 100}%`,
            width: `${Math.abs(drag.x1 - drag.x0) * 100}%`, height: `${Math.abs(drag.y1 - drag.y0) * 100}%`,
          }} />
        )}
      </div>
      <div className="print-scrub">
        <button type="button" className="btn small ghost" disabled={frame <= 0} onClick={() => seek(frame - 1)}
          title={t('Ein Bild zurück', 'One frame back')}>◀</button>
        <NumSlider name={t('Bild im Video', 'Frame in the video')} title={t('Bild im Video', 'Frame in the video')} value={frame} min={0} max={total - 1}
          step={1} live onChange={seek} />
        <button type="button" className="btn small ghost" disabled={frame >= total - 1} onClick={() => seek(frame + 1)}
          title={t('Ein Bild weiter', 'One frame on')}>▶</button>
      </div>
      {entries.length > 0 ? (
        <ul className="print-box-list small">
          {entries.map(([f, b]) => (
            <li key={f}>
              <button type="button" className="link-btn" onClick={() => seek(Number(f))}
                title={t('Zu diesem Bild springen', 'Go to this frame')}>
                {t(`Bild ${f} (${secs(Number(f))} s)`, `Frame ${f} (${secs(Number(f))} s)`)}
              </button>
              <span className="muted">{b.join(', ')}</span>
              <button type="button" className="btn small ghost" title={t('Suchbereich entfernen', 'Remove the search box')}
                onClick={() => onChange(Object.fromEntries(Object.entries(boxes).filter(([k]) => k !== f)))}>×</button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted small">
          {t('Kein Suchbereich: die Suche läuft im ganzen Bild. ', 'No search box: the search covers the whole frame. ')}{hint}
        </p>
      )}
    </div>
  )
  return (
    <>
      {big ? (
        <p className="muted small">{t('Wird in der großen Ansicht bearbeitet …', 'Being edited in the large view …')}</p>
      ) : (
        <>
          {editor(false)}
          <button type="button" className="btn small ghost" onClick={() => setBig(true)}
            title={t('Video groß zeigen: kleine Produkte lassen sich so genauer umrahmen', 'Show the video large: small products are easier to frame')}>
            ⤢ {t('Groß ziehen', 'Draw large')}
          </button>
        </>
      )}
      {big && createPortal(
        <div className="print-overlay" role="dialog" aria-modal="true" aria-label={t('Suchbereiche ziehen', 'Draw search boxes')}
          onPointerDown={(e) => { if (e.target === e.currentTarget) setBig(false) }}>
          <div className="print-overlay-box">
            <div className="print-overlay-head">
              <b>{t('Suchbereiche ziehen', 'Draw search boxes')}</b>
              <span className="muted small">{hint}</span>
              <button type="button" className="btn small primary" onClick={() => setBig(false)}>{t('Fertig', 'Done')}</button>
            </div>
            {editor(true)}
          </div>
        </div>,
        document.body,
      )}
    </>
  )
}

/** Art des Ersetzens und Schärfe (Vorgaben: Druckfläche, so weich wie der Clip) */
export function PrintOptions({ replace, soften, onReplace, onSoften }: {
  replace: PrintReplace; soften: number; onReplace: (v: PrintReplace) => void; onSoften: (v: number) => void
}) {
  return (
    <div className="print-options">
      <label>
        <span className="muted small">{t('Ersetzen', 'Replace')}</span>
        <select value={replace} onChange={(e) => onReplace(e.target.value as PrintReplace)}
          title={t('Druckfläche: die ganze Fläche mit Druck einmal je Einstellung, ohne Schimmern und Kanten. Nur der Druck: Flicken um die Buchstaben (ältere Art). Ganze Fläche: alles Markierte.',
            'Print area: the whole printed area once per shot, without shimmer or edges. Print only: patches around the letters (the older way). Whole area: everything marked.')}>
          <option value="label">{t('Druckfläche (empfohlen)', 'Print area (recommended)')}</option>
          <option value="print only">{t('nur der Druck', 'print only')}</option>
          <option value="whole area">{t('ganze markierte Fläche', 'whole marked area')}</option>
        </select>
      </label>
      <label>
        <span className="muted small">{t('Schärfe', 'Sharpness')}</span>
        <select value={String(soften)} onChange={(e) => onSoften(Number(e.target.value))}
          title={t('Wie der Clip: der Druck so weich wie das Video ringsum, das wirkt echt. Schärfer fällt auf, wenn das Video weich ist.',
            'Like the clip: the print as soft as the video around it, which looks real. Sharper stands out when the video is soft.')}>
          <option value="1">{t('wie der Clip (empfohlen)', 'like the clip (recommended)')}</option>
          <option value="0.5">{t('etwas schärfer', 'a little sharper')}</option>
          <option value="0">{t('scharf', 'sharp')}</option>
        </select>
      </label>
    </div>
  )
}

/** Tipps für das beste Ergebnis (gemessen am 2., 3. und 24.12.2026, notizen/video.md) */
export function PrintTips() {
  return (
    <details className="print-tips">
      <summary>{t('Tipps für das beste Ergebnis', 'Tips for the best result')}</summary>
      <ul className="small">
        <li>{t('Vorlage: dieselbe Produktseite, scharf und gerade von vorn. Ein Packshot auf schlichtem Grund geht ohne Markierung; bei einem Foto ein Rechteck um allen Druck ziehen.',
          'Reference: the same product side, sharp and straight on. A packshot on a plain background needs no mark; for a photo, drag a rectangle around all the print.')}</li>
        <li>{t('Erst ohne Suchbereich rechnen. Danach zeigt die Leiste über dem Video je Einstellung, ob der Druck gefunden wurde; nur wo nicht (rot), ein grobes Rechteck um das Produkt ziehen und neu rechnen.',
          'Run it without a search box first. Afterwards the bar above the video shows per shot whether the print was found; only where it was not (red), drag a rough rectangle around the product and run it again.')}</li>
        <li>{t('Kleine Produkte neben einem Gesicht findet die Suche am sichersten, wenn dasselbe Produkt in einer anderen Einstellung groß zu sehen ist: Dann sucht sie es so, wie das Video es zeichnet. Ohne eine solche Einstellung gleich einen Suchbereich ziehen.',
          'Small products next to a face are found most reliably when the same product is seen large in another shot: the search then looks for it the way the video draws it. Without such a shot, draw a search box right away.')}</li>
        <li>{t('Dreht sich das Etikett um mehr als etwa 30°, braucht diese Seite eine eigene Vorlage. Nahaufnahmen, in denen das Video den Druck schon richtig zeichnet, bleiben unverändert.',
          'If the label turns by more than about 30°, that side needs its own reference. Close-ups in which the video already draws the print right stay as they are.')}</li>
        <li>{t('„Verfolgung ansehen“ zeigt grün, wo der Druck sitzt, orange, wo es unsicher war, hellblau die Suchbereiche.',
          '"View tracking" shows in green where the print sits, in orange where it was unsure, in light blue the search boxes.')}</li>
      </ul>
    </details>
  )
}

/** Rückmeldung zu einem wiederhergestellten Video: in wie vielen Einstellungen der Druck gefunden wurde, welche
 *  unverändert blieben, wo ein Suchbereich fehlt; dazu die Verfolgung als Video */
export function PrintResult({ info }: { info?: PrintInfo | null }) {
  if (!info) return null
  const shots = info.shots
  const missing = shots.filter((s) => shotState(s) === 'miss')
  const weak = shots.filter((s) => shotState(s) === 'weak')
  const kept = shots.filter((s) => s.kept).length
  const track = info.track
  const range = (s: PrintShot) => `${s.a}–${s.b - 1}`
  return (
    <div className="print-result small">
      <span>
        {shots.length
          ? t(`Druck in ${shots.length - missing.length} von ${shots.length} Einstellungen gefunden`,
            `Print found in ${shots.length - missing.length} of ${shots.length} shots`)
          : t(`${info.restored ?? 0} Bilder wiederhergestellt`, `${info.restored ?? 0} frames restored`)}
        {kept > 0 && t(`, ${kept} unverändert (das Video zeichnet ihn dort schon richtig)`, `, ${kept} left as they are (the video already draws it right there)`)}
        .
      </span>
      {missing.length > 0 && (
        <span className="warn-text">
          {t(`Nicht gefunden in Bild ${missing.map(range).join(', ')}: dort einen Suchbereich ziehen und neu rechnen.`,
            `Not found in frames ${missing.map(range).join(', ')}: drag a search box there and run it again.`)}
        </span>
      )}
      {weak.length > 0 && (
        <span className="muted">
          {t(`Unsicher in Bild ${weak.map(range).join(', ')}: in der Verfolgung prüfen. Sitzt der Druck falsch, dort einen Suchbereich ziehen und neu rechnen.`,
            `Unsure in frames ${weak.map(range).join(', ')}: check the tracking. If the print sits in the wrong place, drag a search box there and run it again.`)}
        </span>
      )}
      {track && (
        <a href={track} target="_blank" rel="noreferrer">{t('Verfolgung ansehen', 'View tracking')}</a>
      )}
    </div>
  )
}

/** Unter „Generieren“: Vorlage aus den Bildern wählen oder hochladen, Etikett markieren, Suchbereiche, starten */
export function PrintRestorePanel({ images, refId, onRef, maskId, onMask, onUpload, busy, onRun, folder, video, boxes,
  onBoxes, shots, replace, onReplace, soften, onSoften, result }: {
  images: Asset[]; refId: string; onRef: (id: string) => void; maskId: string | null
  onMask: (id: string | null) => void; onUpload: (a: Asset) => void; busy: boolean; onRun: () => void
  folder?: string
  /** das Video, auf dem die Suchbereiche gezogen werden */
  video: PrintVideo | null
  boxes: PrintBoxes
  onBoxes: (b: PrintBoxes) => void
  /** Einstellungen aus dem letzten Lauf auf diesem Video */
  shots: PrintShot[]
  replace: PrintReplace
  onReplace: (v: PrintReplace) => void
  soften: number
  onSoften: (v: number) => void
  /** ein schon wiederhergestelltes Video: seine Rückmeldung */
  result?: PrintInfo | null
}) {
  const file = useRef<HTMLInputElement>(null)
  const ref = images.find((a) => a.id === refId)
  const [boxOpen, setBoxOpen] = useState(() => Object.keys(boxes).length > 0 || shots.some((s) => shotState(s) === 'miss'))
  const [upError, setUpError] = useState<string | null>(null)
  // Etikett-Masken (aus dem Rechteck; der Server benennt Uploads um, der Name steht in meta.original_name) sind keine
  // Vorlagen
  const isMask = (a: Asset) => /^label_mask[^/]*\.png$/i.test(String(a.meta?.original_name ?? ''))
  const choices = images.filter((a) => !isMask(a))
  const nBoxes = Object.keys(boxes).length
  return (
    <div className="print-panel">
      <p className="hint small">
        {t('Vorlage: ein scharfes Bild derselben Produktseite, gerade von vorn (Packshot oder Foto). Es werden keine '
          + 'Buchstaben erfunden: der Druck der Vorlage kommt auf die eigene Fläche des Videos, so weich wie das Video '
          + 'ringsum; Hände davor bleiben davor. Rechnet nur auf der CPU, neben der Grafikkarte.',
        'Reference: a sharp, straight-on picture of the same product side (a packshot or a photo). No letters are '
          + 'invented: the reference print goes onto the video\'s own surface, as soft as the video around it; hands '
          + 'in front stay in front. Runs on the CPU only, next to the graphics card.')}
      </p>
      <PrintResult info={result} />
      {choices.length > 0 && (
        <div className="source-grid">
          {choices.map((a) => (
            <div key={a.id} className={refId === a.id ? 'source selected' : 'source'} title={a.prompt || a.filename}>
              <img src={a.thumb_url || a.url} alt={a.prompt} loading="lazy" onClick={() => { onRef(a.id); onMask(null) }} />
            </div>
          ))}
        </div>
      )}
      <button type="button" className="btn small ghost full" onClick={() => file.current?.click()}>
        {t('Vorlage hochladen', 'Upload reference')}
      </button>
      <input ref={file} type="file" accept="image/*" style={{ display: 'none' }}
        onChange={async (e) => {
          const f = e.target.files?.[0]
          e.target.value = ''
          if (!f) return
          setUpError(null)
          try {
            const a = await api.upload(f, folder)
            onUpload(a)
            onRef(a.id)
            onMask(null)
          } catch (err) {
            setUpError(err instanceof Error ? err.message : String(err))  // seit 1.8.2 sichtbar statt still
          }
        }} />
      {upError && <p className="warn-text small">{upError}</p>}
      {ref && <LabelRect key={ref.id} src={ref.url} maskId={maskId} onMask={onMask} folder={folder} />}
      {video && (
        <details className="print-sub" open={boxOpen} onToggle={(e) => setBoxOpen(e.currentTarget.open)}>
          <summary>
            {t('Suchbereiche', 'Search boxes')}
            <span className="muted small">
              {nBoxes ? t(` · ${nBoxes} gezogen`, ` · ${nBoxes} drawn`) : t(' · keiner, die Suche läuft im ganzen Bild', ' · none, the search covers the whole frame')}
            </span>
          </summary>
          {boxOpen && <SearchBoxes video={video} boxes={boxes} onChange={onBoxes} shots={shots} />}
        </details>
      )}
      <PrintOptions replace={replace} soften={soften} onReplace={onReplace} onSoften={onSoften} />
      <PrintTips />
      <div className="flow-row">
        <button type="button" className="btn primary" disabled={busy || !refId} onClick={onRun}>
          🏷️ {t('Druck wiederherstellen', 'Restore the print')}
        </button>
        <span className="muted small">{t('rund 1 min je 5 s Video in 720p', 'about 1 min per 5 s of 720p video')}</span>
      </div>
    </div>
  )
}
