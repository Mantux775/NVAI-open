// Bild einer Szene erweitern (seit 1.11.0; Nutzer 24.12.2026: „Standbilder im Studio: ControlNet und Erweitern umsetzen“):
// Das Bild sitzt in einem Rahmen im Format des Projekts, drumherum malt FLUX 3 die Szene weiter. Bei einer Videoszene wird das
// Ergebnis das Startbild, bei einem Standbild ein neuer Take. Modell, Ränder und Zeit rechnet der Server (…/extend mit dry).
import { useEffect, useRef, useState, type PointerEvent as RPointerEvent } from 'react'
import { api, type ExtendPlan, type StudioProject, type StudioScene } from '../api'
import { NumSlider } from '../components/NumSlider'
import type { Estimate } from '../flow/estimate'
import { fmtEta } from '../flow/time'
import { t } from '../i18n'
import { decimal } from './time'

/** Bis zu diesem Rest füllt das Bild den Rahmen schon (studio.EXTEND_MIN) */
const FULL = 0.02
const clamp = (v: number) => Math.min(1, Math.max(0, v))

/** Hat das Bild wohl einen eigenen Rand (weißes Papier, ein Rahmen)? Der äußerste Streifen ist dann auf allen vier Seiten fast
 *  einfarbig und überall gleich. So ein Bild malt das Modell beim Erweitern ganz neu (outpaint_align.py). */
function hasMargin(img: HTMLImageElement): boolean {
  const n = 96
  const c = document.createElement('canvas')
  c.width = c.height = n
  const g = c.getContext('2d', { willReadFrequently: true })
  if (!g) return false
  try {
    g.drawImage(img, 0, 0, n, n)
    const px = g.getImageData(0, 0, n, n).data
    const sides = [(i: number) => i * n, (i: number) => i, (i: number) => i * n + n - 1, (i: number) => (n - 1) * n + i].map((at) => {
      const strip = Array.from({ length: n }, (_, i) => [0, 1, 2].map((k) => px[at(i) * 4 + k]))
      const middle = [0, 1, 2].map((k) => strip.map((v) => v[k]).sort((a, b) => a - b)[n / 2])
      return { middle, plain: strip.filter((v) => v.every((x, k) => Math.abs(x - middle[k]) <= 16)).length / n }
    })
    return sides.every((e) => e.plain >= 0.6 && e.middle.every((x, k) => Math.abs(x - sides[0].middle[k]) <= 24))
  } catch {
    return false   // Bild noch nicht lesbar: dann ohne Hinweis
  }
}

export function ExtendDialog({ p, s, assetId, onClose, onExtend }: {
  p: StudioProject
  s: StudioScene
  /** das Bild, das erweitert wird: Startbild der Videoszene bzw. gewählter Take */
  assetId: string
  onClose: () => void
  onExtend: (sceneId: string, body: { asset_id: string; scale: number; x: number; y: number; prompt: string }) => Promise<void>
}) {
  const a = p.assets[assetId]
  const [dims, setDims] = useState<{ w: number; h: number } | null>(a?.width && a.height ? { w: a.width, h: a.height } : null)
  const [scale, setScale] = useState<number | null>(null)
  const [pos, setPos] = useState({ x: 0.5, y: 0.5 })
  const [text, setText] = useState('')
  const [plan, setPlan] = useState<ExtendPlan | null>(null)
  const [est, setEst] = useState<Estimate | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [margin, setMargin] = useState(false)
  const frame = useRef<HTMLDivElement>(null)
  const drag = useRef<{ px: number; py: number; x: number; y: number } | null>(null)
  const { width: W, height: H } = p.settings
  // Passt das Seitenverhältnis schon, fängt es mit 80 % an: Bei 100 % gäbe es nichts zu malen
  const k = dims ? Math.min(W / dims.w, H / dims.h) : 1
  const fits = dims ? Math.abs(1 - (dims.w * k) / W) < FULL && Math.abs(1 - (dims.h * k) / H) < FULL : false
  const size = scale ?? (fits ? 0.8 : 1)
  const w = dims ? Math.min(1, (dims.w * k * size) / W) : 1
  const h = dims ? Math.min(1, (dims.h * k * size) / H) : 1
  const roomX = 1 - w > FULL
  const roomY = 1 - h > FULL
  useEffect(() => {
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') { e.stopPropagation(); onClose() } }
    window.addEventListener('keydown', key, true)
    return () => window.removeEventListener('keydown', key, true)
  }, [onClose])
  // Plan des Servers, kurz entprellt: Beim Ziehen fragt nicht jeder Pixel
  useEffect(() => {
    if (!dims) return
    let gone = false
    const timer = window.setTimeout(() => {
      api.studioExtend(p.id, s.id, { asset_id: assetId, scale: size, ...pos, dry: true })
        .then((r) => { if (!gone) { setPlan(r.plan); setEst(r.estimate ?? null); setError(null) } })
        .catch((e) => { if (!gone) { setPlan(null); setError(e instanceof Error ? e.message : String(e)) } })
    }, 250)
    return () => { gone = true; window.clearTimeout(timer) }
  }, [p.id, s.id, assetId, dims, size, pos])
  const down = (e: RPointerEvent<HTMLImageElement>) => {
    e.preventDefault()
    e.currentTarget.setPointerCapture(e.pointerId)
    drag.current = { px: e.clientX, py: e.clientY, ...pos }
  }
  const move = (e: RPointerEvent<HTMLImageElement>) => {
    const d = drag.current
    const box = frame.current?.getBoundingClientRect()
    if (!d || !box) return
    setPos({
      x: roomX ? clamp(d.x + (e.clientX - d.px) / (box.width * (1 - w))) : 0.5,
      y: roomY ? clamp(d.y + (e.clientY - d.py) / (box.height * (1 - h))) : 0.5,
    })
  }
  const run = async () => {
    setBusy(true)
    setError(null)
    try {
      await onExtend(s.id, { asset_id: assetId, scale: size, ...pos, prompt: text.trim() })
      onClose()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
      setBusy(false)
    }
  }
  const still = s.kind === 'image'
  // Ein kleines Bild wird für den Rahmen vergrößert: vorher sagen, denn schärfer wird es dadurch nicht
  const grown = plan && dims ? plan.outpaint_fit[0] / dims.w : 1
  const eta = est?.seconds ? fmtEta(est.seconds + (est.cold?.start ?? 0) + (est.cold?.load ?? 0)) : ''
  return (
    <div className="st-dialog-layer" onPointerDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="st-dialog st-extend" role="dialog" aria-label={t('Bild erweitern', 'Extend the image')}>
        <h3>{t('Bild erweitern', 'Extend the image')}</h3>
        <p className="muted small">
          {t('Dein Bild bleibt, wie es ist. Die schraffierte Fläche wird dazu gemalt, bis der Rahmen des Projekts gefüllt ist. Zieh das Bild an die Stelle, an der es sitzen soll.',
            'Your picture stays as it is. The hatched area is painted around it until the project frame is filled. Drag the picture to where it should sit.')}
        </p>
        <div ref={frame} className="st-extend-frame" style={{ aspectRatio: `${W} / ${H}`, maxWidth: `min(100%, ${Math.round(46 * (W / H))}vh)` }}>
          {a && (
            <img src={a.url} alt="" draggable={false} onLoad={(e) => {
              const el = e.currentTarget
              if (!dims && el.naturalWidth) setDims({ w: el.naturalWidth, h: el.naturalHeight })
              setMargin(hasMargin(el))
            }}
              onPointerDown={down} onPointerMove={move} onPointerUp={() => { drag.current = null }} onPointerCancel={() => { drag.current = null }}
              style={{ width: `${w * 100}%`, height: `${h * 100}%`, left: `${(1 - w) * pos.x * 100}%`, top: `${(1 - h) * pos.y * 100}%` }} />
          )}
        </div>
        <div className="st-extend-sliders">
          <NumSlider label={t('Größe im Rahmen', 'Size in the frame')} value={size} min={0.3} max={1} step={0.01} factor={100} unit=" %" live
            reset={fits ? 0.8 : 1} onChange={setScale}
            title={t('Kleiner heißt: weiter weg, rundum kommt mehr dazu', 'Smaller means further away: more is added all around')} />
          {roomX && (
            <NumSlider label={t('Lage: links bis rechts', 'Position: left to right')} value={pos.x} min={0} max={1} step={0.01} factor={100} unit=" %" live
              reset={0.5} onChange={(x) => setPos((o) => ({ ...o, x }))} />
          )}
          {roomY && (
            <NumSlider label={t('Lage: oben bis unten', 'Position: top to bottom')} value={pos.y} min={0} max={1} step={0.01} factor={100} unit=" %" live
              reset={0.5} onChange={(y) => setPos((o) => ({ ...o, y }))} />
          )}
        </div>
        <label className="st-field">
          <span>{t('Was außen zu sehen sein soll (freiwillig, am besten englisch)', 'What should be seen outside (optional)')}</span>
          <textarea rows={2} value={text} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key !== 'Escape') e.stopPropagation() }}
            placeholder={t('Leer: Die Szene geht einfach weiter. Oder etwa: tall pine trees on both sides, a lake on the right',
              'Empty: the scene simply continues. Or for example: tall pine trees on both sides, a lake on the right')} />
        </label>
        {error ? <p className="warn-text small">{error}</p> : (
          <p className="muted small">
            {plan ? t(`${plan.width} × ${plan.height}, ${plan.model_name}. `, `${plan.width} × ${plan.height}, ${plan.model_name}. `) : t('Rechnet nach …', 'Working it out …')}
            {plan && (still ? t('Das Ergebnis wird ein neuer Take, der jetzige bleibt.', 'The result becomes a new take, the current one stays.')
              : t('Das Ergebnis wird das Startbild, das jetzige bleibt daneben zur Wahl.', 'The result becomes the start image, the current one stays next to it to choose from.'))}
          </p>
        )}
        {plan && !plan.seamless && (
          <p className="warn-text small">{t('Dieses Modell malt den Rand eher als eigene Szene an. Nahtloser wird es mit FLUX 3 Image Klein.',
            'This model tends to paint the border as a separate scene. FLUX 3 Image Klein makes it seamless.')}</p>
        )}
        {margin && (
          <p className="warn-text small">
            {t('Hat dein Bild einen eigenen Rand, etwa weißes Papier oder einen Rahmen? Dann wird es ganz neu gemalt, auch Gesichter. Schneide den Rand vorher ab, wenn es bleiben soll, wie es ist.',
              'Does your picture have a margin of its own, such as white paper or a frame? Then all of it is painted anew, faces too. Crop the margin off first if it should stay as it is.')}
          </p>
        )}
        {grown > 1.3 && (
          <p className="warn-text small">
            {t(`Das Bild ist klein und wird dafür auf das ${decimal(grown.toFixed(1))}-Fache vergrößert, es wirkt dann weicher. Unter „Restaurieren“ lässt es sich vorher schärfen.`,
              `The picture is small and gets enlarged ${grown.toFixed(1)}× for this, so it looks softer. You can sharpen it first under "Restore".`)}
          </p>
        )}
        <div className="st-actions st-dialog-actions">
          <button type="button" className="btn small ghost" onClick={onClose}>{t('Abbrechen', 'Cancel')}</button>
          <button type="button" className="btn small primary" disabled={busy || !plan || !!error} onClick={() => { void run() }}>
            {t('Erweitern', 'Extend picture')}{eta && <span className="flow-eta">&nbsp;· {eta}</span>}
          </button>
        </div>
      </div>
    </div>
  )
}
