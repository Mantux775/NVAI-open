// Fläche füllen (seit 1.9.2, Nutzer 10.12.2026: „baue das füllen mit rechteck und figur aus karte“): Auf dem
// Ausgangsbild ein oder mehrere Rechtecke ziehen; daraus wird eine Maske in Bildgröße (weiß = neu), hochgeladen wie das
// Etikett-Rechteck beim Produktdruck (LabelRect). Außerhalb der Rechtecke bleibt das Bild pixelgleich. Anlass Music Clip:
// ein falscher Gitarrist im Startbild, per Maske ersetzt, im Prompt nur die Fläche beschrieben.
import { useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from 'react'
import { api } from '../api'
import { t } from '../i18n'

interface Box { x0: number; y0: number; x1: number; y1: number }

/** Rechtecke auf einem Ausgangsbild und die Maske daraus (null: noch keine). Liegt in Generieren (seit 1.9.16; vorher hier,
 *  und jeder Wechsel des Reiters verwarf sie). */
export interface Fill { src: string; boxes: Box[]; mask: string | null }

const NO_BOXES: Box[] = []
const style = (b: Box) => ({
  left: `${Math.min(b.x0, b.x1) * 100}%`, top: `${Math.min(b.y0, b.y1) * 100}%`,
  width: `${Math.abs(b.x1 - b.x0) * 100}%`, height: `${Math.abs(b.y1 - b.y0) * 100}%`,
})

/** Rechtecke auf dem Ausgangsbild; nach jeder Änderung die neue Maske hochladen. Ein anderes Ausgangsbild beginnt ohne
 *  Rechtecke. */
export function FillRects({ src, fill, onFill, folder }: {
  src: string; fill: Fill | null; onFill: (change: (cur: Fill | null) => Fill | null) => void; folder?: string
}) {
  const img = useRef<HTMLImageElement>(null)
  // während des Ziehens in einer Referenz: die Ereignisse lesen sie sofort, nicht erst nach dem nächsten Zeichnen
  const dragRef = useRef<Box | null>(null)
  const [drag, setDragState] = useState<Box | null>(null)
  const setDrag = (b: Box | null) => { dragRef.current = b; setDragState(b) }
  const boxes = fill?.src === src ? fill.boxes : NO_BOXES
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const seq = useRef(0)  // nur die Antwort der letzten Änderung zählt

  // Die Maske gehört zu genau diesen Rechtecken auf diesem Bild; eine verspätete Antwort zu älteren ändert nichts
  const setMask = (list: Box[], id: string) => onFill((cur) => (cur && cur.src === src && cur.boxes === list ? { ...cur, mask: id } : cur))

  useEffect(() => {
    seq.current++
    setDrag(null)
    setBusy(false)
    setError(null)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [src])

  const upload = async (list: Box[]) => {
    const n = ++seq.current
    if (!list.length) {
      setBusy(false)
      return
    }
    const el = img.current
    if (!el || !el.naturalWidth) return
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
      for (const b of list) {
        g.fillRect(Math.round(b.x0 * w), Math.round(b.y0 * h), Math.round((b.x1 - b.x0) * w), Math.round((b.y1 - b.y0) * h))
      }
      const blob = await new Promise<Blob | null>((res) => c.toBlob(res, 'image/png'))
      if (!blob) throw new Error(t('Maske ließ sich nicht erzeugen.', 'Could not create the mask.'))
      const a = await api.upload(new File([blob], 'fill_mask.png', { type: 'image/png' }), folder)
      setMask(list, a.id)
    } catch (e) {
      if (n === seq.current) setError(e instanceof Error ? e.message : String(e))
    } finally {
      if (n === seq.current) setBusy(false)
    }
  }
  const change = (list: Box[]) => {
    onFill(() => ({ src, boxes: list, mask: null }))
    void upload(list)
  }
  const pos = (e: ReactPointerEvent) => {
    const r = img.current!.getBoundingClientRect()
    return { x: Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), y: Math.min(1, Math.max(0, (e.clientY - r.top) / r.height)) }
  }
  const finish = (d: Box) => {
    const b = { x0: Math.min(d.x0, d.x1), y0: Math.min(d.y0, d.y1), x1: Math.max(d.x0, d.x1), y1: Math.max(d.y0, d.y1) }
    if (b.x1 - b.x0 < 0.02 || b.y1 - b.y0 < 0.02) return  // ein Klick ohne Ziehen
    change([...boxes, b])
  }

  return (
    <div className="print-rect-wrap fill-rects">
      <div className="print-rect"
        onPointerDown={(e) => {
          if (!img.current || e.button !== 0) return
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
        {/* Rechtecke ohne Maske (Reiter gewechselt, bevor sie hochgeladen war): jetzt nachholen */}
        <img ref={img} src={src} alt="" draggable={false} onLoad={() => { if (boxes.length && !fill?.mask) void upload(boxes) }} />
        {boxes.map((b, i) => (
          <div key={`${i}-${b.x0}-${b.y0}`} className="print-rect-box fill-rect-box" style={style(b)}>
            <button type="button" className="fill-rect-x" title={t('Diese Fläche entfernen', 'Remove this area')}
              onPointerDown={(e) => e.stopPropagation()}
              onClick={(e) => { e.stopPropagation(); change(boxes.filter((_, j) => j !== i)) }}>×</button>
          </div>
        ))}
        {drag && <div className="print-rect-box" style={style(drag)} />}
      </div>
      <div className="flow-row">
        <span className="muted small">
          {busy ? t('Maske wird angelegt …', 'Creating the mask …')
            : boxes.length === 1 ? t('Eine Fläche markiert: nur dort wird neu gemalt, außen bleibt das Bild pixelgleich.',
              'One area marked: only there is painted anew, outside the picture stays pixel for pixel.')
              : boxes.length > 1 ? t(`${boxes.length} Flächen markiert: nur dort wird neu gemalt, außen bleibt das Bild pixelgleich.`,
                `${boxes.length} areas marked: only there is painted anew, outside the picture stays pixel for pixel.`)
                : t('Ein Rechteck um das ziehen, was neu entstehen oder ersetzt werden soll; mehrere gehen auch. Eng halten, '
                  + 'aber mit Platz für das Neue: Eine stehende Person braucht Luft bis über den Kopf, sonst wird er abgeschnitten.',
                  'Drag a rectangle around what should be created or replaced; several work too. Keep it tight, but leave '
                  + 'room for what comes in: a standing person needs space above the head, otherwise it gets cut off.')}
        </span>
        {boxes.length > 0 && !busy && (
          <button type="button" className="btn small ghost" onClick={() => change([])}>
            {t('Alle entfernen', 'Remove all')}
          </button>
        )}
      </div>
      {error && <p className="warn-text small">{error}</p>}
    </div>
  )
}
