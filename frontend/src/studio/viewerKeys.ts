import { useEffect, useRef, type RefObject } from 'react'

/** Was die Tasten einer Großansicht tun; fehlt etwas, tut die Taste nichts */
export interface ViewerKeys {
  close: () => void
  prev?: () => void
  next?: () => void
  pick?: () => void
  /** eigene Tasten der Ansicht (Vergleichsfenster, seit 1.9.15), vor den übrigen; true = verarbeitet */
  other?: (e: KeyboardEvent) => boolean
}

/**
 * Tasten einer Großansicht (Takes, Startbild, Auswahlliste; 13.12.2026). Sie hört in der Erfassungsphase vor dem Studio
 * und gibt nichts weiter: Vorher schloss Esc die Ansicht und wählte zugleich die Szene ab, die Pfeile blätterten und
 * schoben den Abspielkopf, und Entf hätte die gewählte Szene hinter der Ansicht gelöscht. Nur Tab und die F-Tasten des
 * Browsers gehen durch. Enter und Leertaste auf einem Knopf oder Video der Ansicht wirken dort selbst; sonst wählt Enter,
 * und die Leertaste hält das Video der Ansicht an oder spielt es weiter. Beim Öffnen bekommt die Ansicht den Fokus
 * (`root` braucht dafür tabIndex={-1}).
 */
export function useViewerKeys(root: RefObject<HTMLElement | null>, keys: ViewerKeys): void {
  const current = useRef(keys)
  current.current = keys
  useEffect(() => {
    root.current?.focus({ preventScroll: true })
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Tab' || /^F\d+$/.test(e.key)) return
      e.stopPropagation()
      const k = current.current
      const el = e.target instanceof HTMLElement ? e.target : null
      const own = !!el && !!root.current?.contains(el) && ['BUTTON', 'VIDEO', 'AUDIO'].includes(el.tagName)
      if (e.key === 'Escape') { e.preventDefault(); k.close() }
      else if (!(own && (e.key === 'Enter' || e.key === ' ')) && k.other?.(e)) e.preventDefault()
      else if (own && (e.key === 'Enter' || e.key === ' ')) return
      else if (e.key === 'ArrowLeft') { e.preventDefault(); k.prev?.() }
      else if (e.key === 'ArrowRight') { e.preventDefault(); k.next?.() }
      else if (e.key === 'Enter') { e.preventDefault(); k.pick?.() }
      else if (e.key === ' ') {
        e.preventDefault()
        const media = root.current?.querySelector('video, audio') as HTMLMediaElement | null
        if (media) { if (media.paused) void media.play().catch(() => {}); else media.pause() }
      }
    }
    window.addEventListener('keydown', onKey, true)
    return () => window.removeEventListener('keydown', onKey, true)
  }, [root])
}
