import { type PointerEvent as ReactPointerEvent, type WheelEvent as ReactWheelEvent, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { api, type Asset } from '../api'
import { locale, t } from '../i18n'
import { useViewerKeys } from '../studio/viewerKeys'

/**
 * Vergleichsfenster (seit 1.9.15): Fassungen eines Bildes oder Videos übereinander, umschalten mit den Zifferntasten, an
 * derselben Stelle in voller Auflösung, Videos im gleichen Moment. Vorbild war eine Vergleichsseite, die Claude selbst
 * gebaut hatte (Nutzer 22.12.2026: „das fand ich sehr gut“; „das auswahlfenster für entwürfe und vergleiche sollst du
 * fest in die nvai einbauen, es soll auch für die mcp agents vorgeschlagen werden“). Es öffnet sich aus der Auswahlrunde
 * eines Agenten, an den Takes einer Szene, an mehreren Ergebnissen unter „Generieren“ und im Verlauf.
 *
 * Es spielt immer nur die sichtbare Fassung: Laufende Videos im Browser kosten Grafikkarte, während NVAI-open rechnet.
 * Beim Umschalten springt die neue zur gleichen Stelle und wird erst dann sichtbar, die alte bleibt so lange stehen. Die
 * Dateien liegen als Blob im Speicher: Der Browser hält je Server nur sechs Verbindungen offen, und offene <video>
 * hielten sonst die Meldungen des Servers auf.
 */
export interface CompareItem {
  id: string
  label: string
  /** zweite Zeile: Dateiname, Anmerkung */
  note?: string
  url: string
  media: 'image' | 'video'
  /** Vorlauf in Sekunden, den der Schnitt überspringt: Alle Fassungen beginnen beim gleichen Moment */
  lead?: number
  fps?: number
  /** nur zum Vergleich, nicht wählbar */
  fixed?: boolean
}

type Zoom = 'fit' | 1 | 2
type Size = { w: number; h: number }

const ZOOMS: Zoom[] = ['fit', 1, 2]
/** größere Videos werden direkt abgespielt statt erst ganz geladen */
const MAX_BLOB = 400 * 1024 * 1024

/** Bild, Video oder nichts Vergleichbares; Hochgeladenes nach der Endung */
export function comparableMedia(a: { kind: string; url: string } | undefined): 'image' | 'video' | null {
  if (!a) return null
  if (a.kind === 'image' || a.kind === 'video') return a.kind
  if (a.kind !== 'upload') return null
  if (/\.(mp4|webm|mov|mkv|m4v)(\?|$)/i.test(a.url)) return 'video'
  return /\.(png|jpe?g|webp|bmp|gif)(\?|$)/i.test(a.url) ? 'image' : null
}

/** Fassungen aus Assets; `label` benennt sie, sonst Modell und Seed. Bei lauter Fassungen desselben Modells steht auf
 *  den Reitern nur der Seed, der Name dann in der Bildzeile. */
export function compareItems(assets: Asset[], label?: (a: Asset, i: number) => string): CompareItem[] {
  const name = (a: Asset) => String(a.meta?.model_name ?? a.model_id ?? '').split(' (')[0]
  const seeds = assets.map((a) => a.meta?.seed)
  const oneModel = assets.length > 1 && assets.every((a) => name(a) === name(assets[0])) && seeds.every((s) => s != null)
    && new Set(seeds).size === seeds.length
  return assets.flatMap((a, i) => {
    const media = comparableMedia(a)
    if (!media) return []
    const m = a.meta ?? {}
    const size = Number(m.width) > 0 && Number(m.height) > 0 ? `${m.width} × ${m.height}` : ''
    return [{
      id: a.id, url: a.url, media, lead: Number(m.lead_in_s) || 0, fps: Number(m.fps) || undefined,
      label: label?.(a, i) || [oneModel ? '' : name(a), m.seed != null ? `Seed ${m.seed}` : ''].filter(Boolean).join(' · ') || t(`Fassung ${i + 1}`, `Version ${i + 1}`),
      note: [oneModel ? name(a) : '', size, a.filename?.split('/').pop()].filter(Boolean).join(' · '),
    }]
  })
}

/**
 * Knopf „Vergleichen“ über mehreren Ergebnissen. Nachbearbeitetes (finalisiert, hochskaliert, restauriert:
 * meta.source_asset_id) bekommt sein Original als „Vorher“ dazu, deshalb gibt es ihn dort schon bei einem Ergebnis.
 */
export function CompareButton({ assets, title, label, chosen, chooseLabel, onChoose }: {
  assets: Asset[]
  title?: string
  label?: (a: Asset, i: number) => string
  chosen?: string[]
  chooseLabel?: string
  onChoose?: (id: string) => void
}) {
  const [items, setItems] = useState<CompareItem[] | null>(null)
  const [gone, setGone] = useState(false)
  const first = assets.find((a) => comparableMedia(a) && !a.meta?.cutout_for)
  if (!first) return null
  const kind = comparableMedia(first)
  const same = assets.filter((a) => comparableMedia(a) === kind && !a.meta?.cutout_for)
  const sources = [...new Set(same.map((a) => a.meta?.source_asset_id)
    .filter((x): x is string => typeof x === 'string' && !same.some((a) => a.id === x)))].slice(0, 4)
  if (same.length + sources.length < 2) return null
  const open = async () => {
    const found = await Promise.all(sources.map((id) => api.asset(id).catch(() => null)))
    const before = found.filter((a): a is Asset => !!a && comparableMedia(a) === kind)
    const list = [...compareItems(same, label),
      ...compareItems(before, () => t('Vorher', 'Before')).map((i) => ({ ...i, fixed: true }))]
    if (list.length < 2) setGone(true)
    else setItems(list)
  }
  return (
    <>
      <button type="button" className="btn small ghost" disabled={gone} onClick={() => void open()}
        title={gone ? t('Das Original gibt es nicht mehr', 'The original no longer exists')
          : t('Übereinander legen: Zifferntasten schalten an derselben Stelle und im selben Moment um, bis 200 %',
            'Put on top of each other: number keys switch at the same spot and the same moment, up to 200 %')}>
        ⇄ {t('Vergleichen', 'Compare')}
      </button>
      {items && (
        <CompareStage title={title} items={items} chosen={chosen} chooseLabel={chooseLabel} onChoose={onChoose} onClose={() => setItems(null)} />
      )}
    </>
  )
}

const digit = (i: number) => (i < 9 ? String(i + 1) : i === 9 ? '0' : '')
const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v))

export function CompareStage({ title, items, start = 0, chosen = [], chooseLabel, onChoose, onClose }: {
  title?: string
  items: CompareItem[]
  start?: number
  /** IDs der gewählten Fassungen */
  chosen?: string[]
  chooseLabel?: string
  /** ohne onChoose nur ansehen */
  onChoose?: (id: string) => void
  onClose: () => void
}) {
  const box = useRef<HTMLDivElement>(null)
  const stage = useRef<HTMLDivElement>(null)
  const els = useRef<(HTMLVideoElement | HTMLImageElement | null)[]>([])
  const bar = useRef<HTMLInputElement>(null)
  const clock = useRef<HTMLSpanElement>(null)
  /** gemeinsame Zeit ab dem Vorlauf */
  const now = useRef(0)
  const [idx, setIdx] = useState(() => clamp(start, 0, items.length - 1))
  /** sichtbare Ebene: wechselt erst, wenn die neue Fassung an der richtigen Stelle steht */
  const [shown, setShown] = useState(idx)
  const [zoom, setZoom] = useState<Zoom>('fit')
  const [center, setCenter] = useState({ x: 0.5, y: 0.42 })
  const [playing, setPlaying] = useState(true)
  const [sound, setSound] = useState(false)
  const [src, setSrc] = useState<Record<string, string>>({})
  const [failed, setFailed] = useState<Record<string, boolean>>({})
  const [sizes, setSizes] = useState<Record<string, Size>>({})
  const [area, setArea] = useState<Size>({ w: 0, h: 0 })
  const live = useRef({ shown, playing })
  live.current = { shown, playing }

  const item = items[idx]
  const isVideo = item?.media === 'video'
  const ids = items.map((i) => i.id).join(' ')

  // Videos nacheinander als Blob laden, die gewählte Fassung zuerst
  useEffect(() => {
    const stop = new AbortController()
    const made: string[] = []
    const load = async (it: CompareItem): Promise<string> => {
      const r = await fetch(it.url, { signal: stop.signal })
      if (!r.ok || Number(r.headers.get('content-length') ?? 0) > MAX_BLOB) {
        await r.body?.cancel()  // sonst bleibt die Verbindung belegt
        if (!r.ok) throw new Error(String(r.status))
        return it.url
      }
      const url = URL.createObjectURL(await r.blob())
      made.push(url)
      return url
    }
    void (async () => {
      const first = items[clamp(start, 0, items.length - 1)]
      for (const it of [first, ...items.filter((i) => i !== first)]) {
        if (it.media !== 'video') continue
        try {
          const url = await load(it)
          if (stop.signal.aborted) return
          setSrc((s) => ({ ...s, [it.id]: url }))
        } catch {
          if (stop.signal.aborted) return
          setFailed((f) => ({ ...f, [it.id]: true }))
        }
      }
    })()
    return () => { stop.abort(); made.forEach((u) => URL.revokeObjectURL(u)) }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- nur neu laden, wenn sich die Fassungen ändern
  }, [ids])

  useLayoutEffect(() => {
    const el = stage.current
    if (!el) return
    const measure = () => setArea({ w: el.clientWidth, h: el.clientHeight })
    measure()
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  // Umschalten: die neue Fassung an dieselbe Stelle setzen, dann erst zeigen und die alte anhalten
  const itemSrc = item ? (item.media === 'video' ? src[item.id] : item.url) : undefined
  useEffect(() => {
    const el = els.current[idx]
    const rest = () => els.current.forEach((x, k) => { if (k !== idx && x instanceof HTMLVideoElement) x.pause() })
    if (!(el instanceof HTMLVideoElement)) { rest(); setShown(idx); return }
    if (!itemSrc) return
    const show = () => {
      rest()
      setShown(idx)
      if (live.current.playing) void el.play().catch(() => {})
    }
    const seek = () => {
      const lead = items[idx].lead ?? 0
      const end = Math.max(0, (el.duration || 0) - lead)
      if (now.current >= end) now.current = 0
      el.addEventListener('seeked', show, { once: true })
      // läuft die alte Fassung weiter, ist sie bis zum Zeigen rund zwei Bilder voraus
      el.currentTime = Math.min(el.duration || 0, lead + now.current + (live.current.playing && now.current > 0 ? 0.06 : 0.001))
    }
    if (el.readyState >= 1) seek()
    else el.addEventListener('loadedmetadata', seek, { once: true })
    return () => { el.removeEventListener('loadedmetadata', seek); el.removeEventListener('seeked', show) }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- itemSrc steht für die geladene Datei der Fassung
  }, [idx, itemSrc])

  useEffect(() => {
    els.current.forEach((x, k) => { if (x instanceof HTMLVideoElement) x.muted = !(sound && k === shown) })
  }, [sound, shown, src])

  // Zeit der sichtbaren Fassung mitschreiben, am Ende von vorn (ohne den Vorlauf)
  useEffect(() => {
    let raf = 0
    const tick = () => {
      const el = els.current[live.current.shown]
      const it = items[live.current.shown]
      if (el instanceof HTMLVideoElement && it) {
        const lead = it.lead ?? 0
        if (live.current.playing && el.ended) { el.currentTime = lead; void el.play().catch(() => {}) }
        else if (!el.paused && !el.seeking) now.current = Math.max(0, el.currentTime - lead)
        const end = Math.max(0.01, (el.duration || 0) - lead)
        if (bar.current) { bar.current.max = String(end); bar.current.value = String(now.current) }
        if (clock.current) {
          const text = `${now.current.toLocaleString(locale(), { minimumFractionDigits: 2, maximumFractionDigits: 2 })} s`
          if (clock.current.textContent !== text) clock.current.textContent = text
        }
      }
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ids])

  const play = useCallback((on: boolean) => {
    setPlaying(on)
    const el = els.current[live.current.shown]
    if (!(el instanceof HTMLVideoElement)) return
    if (on) void el.play().catch(() => {})
    else el.pause()
  }, [])

  const seekTo = useCallback((s: number) => {
    const el = els.current[live.current.shown]
    const it = items[live.current.shown]
    if (!(el instanceof HTMLVideoElement) || !it) return
    play(false)
    now.current = clamp(s, 0, Math.max(0, (el.duration || 0) - (it.lead ?? 0) - 0.001))
    el.currentTime = (it.lead ?? 0) + now.current
  }, [items, play])

  /** ein Bild weiter oder zurück, auf die Mitte des Bildes */
  const step = (d: number) => {
    const fps = items[shown]?.fps || 24
    seekTo((Math.floor(now.current * fps + 0.01) + d + 0.5) / fps)
  }

  const go = (i: number) => { if (items[i]) setIdx(i) }
  const pick = () => { if (onChoose && item && !item.fixed) onChoose(item.id) }

  useViewerKeys(box, {
    close: onClose,
    pick,
    other: (e) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return false
      const k = e.key.toLowerCase()
      if (/^[0-9]$/.test(k)) { go((Number(k) + 9) % 10); return true }
      if (k === ' ') { if (isVideo) play(!playing); return true }
      if (k === 'arrowleft' || k === 'arrowright') {
        const d = k === 'arrowleft' ? -1 : 1
        if (isVideo) step(d)
        else go((idx + d + items.length) % items.length)
        return true
      }
      if (k === 'arrowup' || k === 'arrowdown') { go((idx + (k === 'arrowup' ? -1 : 1) + items.length) % items.length); return true }
      if (k === 'm') { setSound((v) => !v); return true }
      if (k === 'z') { setZoom((z) => ZOOMS[(ZOOMS.indexOf(z) + 1) % ZOOMS.length]); return true }
      return false
    },
  })

  // Alle Fassungen auf die Bildgröße der größten bringen, Mitte auf Mitte: gleiche Stelle im Bild, auch bei 720p gegen 1080p
  const ref = useMemo<Size>(() => items.map((i) => sizes[i.id]).filter(Boolean)
    .reduce<Size>((a, b) => (b.w * b.h > a.w * a.h ? b : a), { w: 0, h: 0 }), [items, sizes])
  const dpr = window.devicePixelRatio || 1
  const scale = !ref.w ? 1 : zoom === 'fit' ? Math.min(area.w / ref.w, area.h / ref.h) : zoom / dpr
  const mid = zoom === 'fit' ? { x: 0.5, y: 0.5 } : center
  const place = (it: CompareItem): string => {
    const s = sizes[it.id]
    if (!s || !ref.w) return 'scale(0)'
    const f = Math.min(ref.w / s.w, ref.h / s.h)
    const px = (v: number) => Math.round(v * dpr) / dpr
    const x = area.w / 2 - mid.x * ref.w * scale + ((ref.w - s.w * f) / 2) * scale
    const y = area.h / 2 - mid.y * ref.h * scale + ((ref.h - s.h * f) / 2) * scale
    return `translate(${px(x)}px, ${px(y)}px) scale(${f * scale})`
  }

  // Klick vergrößert an der Stelle bzw. passt wieder ein, Ziehen verschiebt, das Mausrad wechselt die Stufe
  const drag = useRef<{ x: number; y: number; cx: number; cy: number; moved: boolean } | null>(null)
  const pointAt = (clientX: number, clientY: number) => {
    const r = stage.current!.getBoundingClientRect()
    return {
      x: clamp(mid.x + (clientX - r.left - area.w / 2) / (ref.w * scale || 1), 0, 1),
      y: clamp(mid.y + (clientY - r.top - area.h / 2) / (ref.h * scale || 1), 0, 1),
    }
  }
  const down = (e: ReactPointerEvent) => {
    if (e.button !== 0) return
    drag.current = { x: e.clientX, y: e.clientY, cx: center.x, cy: center.y, moved: false }
    e.currentTarget.setPointerCapture(e.pointerId)
  }
  const move = (e: ReactPointerEvent) => {
    const d = drag.current
    if (!d) return
    if (Math.abs(e.clientX - d.x) + Math.abs(e.clientY - d.y) > 4) d.moved = true
    if (d.moved && zoom !== 'fit') {
      setCenter({ x: clamp(d.cx - (e.clientX - d.x) / (ref.w * scale), 0, 1), y: clamp(d.cy - (e.clientY - d.y) / (ref.h * scale), 0, 1) })
    }
  }
  const up = (e: ReactPointerEvent) => {
    const d = drag.current
    drag.current = null
    if (!d || d.moved) return
    if (zoom === 'fit') { setCenter(pointAt(e.clientX, e.clientY)); setZoom(1) } else setZoom('fit')
  }
  const wheel = (e: ReactWheelEvent) => {
    const next = ZOOMS[clamp(ZOOMS.indexOf(zoom) + (e.deltaY < 0 ? 1 : -1), 0, ZOOMS.length - 1)]
    if (next === zoom) return
    if (zoom === 'fit') setCenter(pointAt(e.clientX, e.clientY))
    setZoom(next)
  }

  if (!item) return null
  const taken = chosen.includes(item.id)
  const waiting = shown !== idx || (isVideo && !itemSrc && !failed[item.id])
  return createPortal(
    <div className="cmp" ref={box} tabIndex={-1} role="dialog" aria-modal="true" aria-label={title ?? t('Vergleichen', 'Compare')}
      onMouseDown={(e) => e.stopPropagation()} onClick={(e) => e.stopPropagation()}>
      <div className="cmp-bar">
        {title && <b className="cmp-title">{title}</b>}
        <div className="cmp-tabs">
          {items.map((it, i) => (
            <button key={it.id} type="button" className={`cmp-tab${i === idx ? ' on' : ''}${chosen.includes(it.id) ? ' chosen' : ''}`}
              aria-pressed={i === idx} title={it.note} onClick={() => go(i)}>
              {digit(i) && <kbd>{digit(i)}</kbd>}<span>{it.label}</span>{chosen.includes(it.id) && ' ✓'}
            </button>
          ))}
        </div>
        <button type="button" className="btn small ghost" onClick={onClose}>{t('Schließen (Esc)', 'Close (Esc)')}</button>
      </div>
      <div className={`cmp-stage${zoom === 'fit' ? '' : ' zoomed'}`} ref={stage} onPointerDown={down} onPointerMove={move}
        onPointerUp={up} onPointerCancel={() => { drag.current = null }} onWheel={wheel}>
        {items.map((it, i) => {
          const style = { transform: place(it), width: sizes[it.id]?.w, height: sizes[it.id]?.h }
          const cls = `cmp-layer${i === shown ? ' on' : ''}`
          return it.media === 'video' ? (
            <video key={it.id} ref={(el) => { els.current[i] = el }} src={src[it.id]} className={cls} style={style} muted playsInline
              preload="auto" onLoadedMetadata={(e) => {
                const v = e.currentTarget
                setSizes((s) => ({ ...s, [it.id]: { w: v.videoWidth, h: v.videoHeight } }))
              }} onError={() => src[it.id] && setFailed((f) => ({ ...f, [it.id]: true }))} />
          ) : (
            <img key={it.id} ref={(el) => { els.current[i] = el }} src={it.url} alt="" draggable={false} className={cls} style={style}
              onLoad={(e) => {
                const g = e.currentTarget
                setSizes((s) => ({ ...s, [it.id]: { w: g.naturalWidth, h: g.naturalHeight } }))
              }} onError={() => setFailed((f) => ({ ...f, [it.id]: true }))} />
          )
        })}
        <div className="cmp-cap">
          <b>{item.label}</b>
          {item.note && <span>{item.note}</span>}
          {failed[item.id] ? <span className="warn-text">{t('Die Datei lässt sich nicht öffnen.', 'The file cannot be opened.')}</span>
            : waiting && <span className="muted">{t('lädt …', 'loading …')}</span>}
        </div>
      </div>
      <div className="cmp-bar bottom">
        {isVideo && (
          <>
            <button type="button" className="btn small" onClick={() => play(!playing)} title={t('Leertaste', 'Space')}>
              {playing ? t('Pause', 'Pause') : t('Abspielen', 'Play')}
            </button>
            <button type="button" className="btn small ghost" onClick={() => step(-1)} title={t('Ein Bild zurück (Pfeil links)', 'One frame back (left arrow)')}
              aria-label={t('Ein Bild zurück', 'One frame back')}>◂</button>
            <button type="button" className="btn small ghost" onClick={() => step(1)} title={t('Ein Bild weiter (Pfeil rechts)', 'One frame forward (right arrow)')}
              aria-label={t('Ein Bild weiter', 'One frame forward')}>▸</button>
            <input ref={bar} type="range" min={0} max={1} step={0.001} defaultValue={0} aria-label={t('Zeit', 'Time')}
              onInput={(e) => seekTo(Number(e.currentTarget.value))} />
            <span className="cmp-clock" ref={clock} />
            <button type="button" className="btn small ghost" aria-pressed={sound} onClick={() => setSound((v) => !v)} title={t('Taste M', 'Key M')}>
              {sound ? t('Ton an', 'Sound on') : t('Ton aus', 'Sound off')}
            </button>
          </>
        )}
        <div className="cmp-zoom" role="group" aria-label={t('Größe', 'Size')}>
          {ZOOMS.map((z) => (
            <button key={z} type="button" className={`btn small${zoom === z ? '' : ' ghost'}`} aria-pressed={zoom === z} onClick={() => setZoom(z)}
              title={z === 'fit' ? t('Ganz sichtbar (Taste Z wechselt)', 'Fit to the window (key Z cycles)')
                : z === 1 ? t('Ein Bildpunkt je Bildschirmpunkt der größten Fassung; ziehen verschiebt', 'One picture pixel per screen pixel of the largest version; drag to move')
                  : t('Doppelt so groß wie 100 %; ziehen verschiebt', 'Twice the size of 100 %; drag to move')}>
              {z === 'fit' ? t('Einpassen', 'Fit') : `${z * 100} %`}
            </button>
          ))}
        </div>
        <span className="cmp-hint muted small">{t('Zifferntasten schalten um, Klick vergrößert die Stelle', 'Number keys switch, a click enlarges the spot')}</span>
        {onChoose && (
          <button type="button" className={taken ? 'btn small' : 'btn small primary'} disabled={!!item.fixed} onClick={pick}
            title={item.fixed ? t('Nur zum Vergleich', 'For comparison only') : t('Eingabetaste', 'Enter')}>
            {taken ? t('✓ Gewählt', '✓ Chosen') : chooseLabel ?? t('Diese Fassung nehmen', 'Use this version')}
          </button>
        )}
      </div>
    </div>,
    document.body,
  )
}
