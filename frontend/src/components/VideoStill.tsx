import { useEffect, useRef, useState, type RefObject } from 'react'

/**
 * Standbilder von Videos als JPEG statt eines <video>-Elements je Vorschau (seit 1.9.2; Nutzer 11.12.2026: „ich habe
 * nur nvai studio offen mit dem projekt und es verbraucht 4GB“). Jedes <video>, das sein erstes Bild zeigt, hält in
 * Chrome einen Hardware-Dekoder samt Bildpuffern im Grafikspeicher. Mit 91 Clips, 43 Szenenkarten, den Takes und dem
 * Material eines Projekts belegte die Studio-Seite so rund 4 GB, die der Rechnung fehlten: LTX-2.5 1080p DFR brauchte
 * für Durchgang 1 130 statt 43 s, ein Schritt von Durchgang 2 141 s bei 52 W.
 *
 * Hier öffnet eine Warteschlange jedes Video einmal, zeichnet das Bild bei 0,1 s auf eine Leinwand, gibt das Video
 * sofort wieder frei und zeigt nur noch das JPEG; es läuft immer höchstens ein Dekoder. Die Bilder bleiben im Cache
 * Storage des Browsers, beim nächsten Öffnen kommen sie ohne Video. Erst geladen, wenn die Vorschau sichtbar wird.
 */

/** Durchsichtiger Platzhalter, damit Größe und Hintergrund aus dem CSS gelten, solange das Bild noch fehlt */
const BLANK = 'data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7'
const MAX_WIDTH = 480
const CACHE_NAME = 'nvai-video-stills-v1'
const ready = new Map<string, string>()
const pending = new Map<string, Promise<string | null>>()
let queue: Promise<unknown> = Promise.resolve()

async function fromCache(url: string): Promise<string | null> {
  try {
    if (!('caches' in window)) return null
    const hit = await (await caches.open(CACHE_NAME)).match(url)
    return hit ? URL.createObjectURL(await hit.blob()) : null
  } catch {
    return null
  }
}

async function toCache(url: string, blob: Blob): Promise<void> {
  try {
    if (!('caches' in window)) return
    await (await caches.open(CACHE_NAME)).put(url, new Response(blob, { headers: { 'Content-Type': 'image/jpeg' } }))
  } catch {
    /* privates Fenster oder Speicher voll: dann eben beim nächsten Mal neu */
  }
}

/** Ein Bild bei 0,1 s als JPEG; das Video wird danach sofort entladen (gibt den Dekoder frei). */
function grab(url: string): Promise<Blob | null> {
  return new Promise((resolve) => {
    const video = document.createElement('video')
    let finished = false
    const finish = (blob: Blob | null) => {
      if (finished) return
      finished = true
      window.clearTimeout(timer)
      video.pause()
      video.removeAttribute('src')
      video.load()
      resolve(blob)
    }
    const timer = window.setTimeout(() => finish(null), 20000)
    video.muted = true
    video.playsInline = true
    video.preload = 'auto'
    video.onerror = () => finish(null)
    video.onloadedmetadata = () => {
      video.currentTime = Math.min(0.1, (video.duration || 1) / 2)
    }
    video.onseeked = () => {
      const width = Math.min(MAX_WIDTH, video.videoWidth || MAX_WIDTH)
      const height = Math.max(1, Math.round((width * (video.videoHeight || 9)) / (video.videoWidth || 16)))
      const canvas = document.createElement('canvas')
      canvas.width = width
      canvas.height = height
      const ctx = canvas.getContext('2d')
      if (!ctx) {
        finish(null)
        return
      }
      ctx.drawImage(video, 0, 0, width, height)
      canvas.toBlob((blob) => finish(blob), 'image/jpeg', 0.82)
    }
    video.src = url
  })
}

/** Standbild eines Videos als Objekt-Adresse (aus dem Speicher, dem Cache oder neu gezogen); null, wenn es nicht ging. */
export function videoStill(url: string): Promise<string | null> {
  const known = ready.get(url)
  if (known) return Promise.resolve(known)
  const waiting = pending.get(url)
  if (waiting) return waiting
  const job = (async () => {
    const cached = await fromCache(url)
    if (cached) {
      ready.set(url, cached)
      return cached
    }
    const run = queue.then(() => grab(url))
    queue = run
    const blob = await run
    if (!blob) return null
    void toCache(url, blob)
    const still = URL.createObjectURL(blob)
    ready.set(url, still)
    return still
  })()
  pending.set(url, job)
  void job.finally(() => pending.delete(url))
  return job
}

/** Standbild für ein Element, sobald es sichtbar wird (oder gleich, wenn es schon da ist). */
export function useVideoStill(url: string | null | undefined, target: RefObject<Element | null>): string | null {
  const [still, setStill] = useState<string | null>(() => (url ? ready.get(url) ?? null : null))
  useEffect(() => {
    if (!url) {
      setStill(null)
      return
    }
    const known = ready.get(url)
    if (known) {
      setStill(known)
      return
    }
    setStill(null)
    let alive = true
    const load = () => void videoStill(url).then((s) => { if (alive && s) setStill(s) })
    const el = target.current
    if (!el || typeof IntersectionObserver === 'undefined') {
      load()
      return () => { alive = false }
    }
    const io = new IntersectionObserver((entries) => {
      if (!entries.some((e) => e.isIntersecting)) return
      io.disconnect()
      load()
    }, { rootMargin: '300px' })
    io.observe(el)
    return () => {
      alive = false
      io.disconnect()
    }
  }, [url, target])
  return still
}

/** Vorschaubild eines Videos als <img> (CSS wie für das bisherige <video>). */
export function VideoStill({ url, className, title }: { url: string; className?: string; title?: string }) {
  const ref = useRef<HTMLImageElement>(null)
  const still = useVideoStill(url, ref)
  return <img ref={ref} className={className} src={still ?? BLANK} alt="" title={title} draggable={false} />
}
