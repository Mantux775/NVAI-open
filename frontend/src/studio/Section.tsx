// Aufklappbarer Abschnitt im Inspector des Studios (Nutzer 3.12.2026: „statte es mit einem aufklappmenü aus und klappe
// es zu, grupiere eventuell ein paar elemente zusammen“). Zugeklappt steht in der Kopfzeile eine Zeile Zusammenfassung,
// davor ⚠, wenn aufgeklappt eine Warnung stünde (wie „Speicherorte“ unter Modelle). Was man aufklappt, bleibt offen,
// auch für die nächste Szene oder den nächsten Clip (im Browser gemerkt, je Abschnitt).
import { useEffect, useState, type ReactNode } from 'react'

const KEY = 'nvai.studio.sections'

function loadOpen(): Record<string, boolean> {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) || '{}')
    return v && typeof v === 'object' ? v : {}
  } catch {
    return {}
  }
}

let opened: Record<string, boolean> = loadOpen()

export function Section({ id, title, summary, warn = false, openSignal = 0, defaultOpen = false, className, children }: {
  /** Schlüssel für „bleibt offen“, z. B. "scene.print" */
  id: string
  title: ReactNode
  /** eine Zeile Stand, auch aufgeklappt sichtbar */
  summary?: ReactNode
  /** aufgeklappt stünde eine Warnung: ⚠ und warme Farbe in der Kopfzeile */
  warn?: boolean
  /** ändert sich die Zahl (über 0), klappt der Abschnitt auf, z. B. beim Klick auf das Modell oben */
  openSignal?: number
  /** offen, solange der Nutzer den Abschnitt noch nie zugeklappt hat (Charakterkarten, seit 1.9.1) */
  defaultOpen?: boolean
  /** zusätzliche Klasse, z. B. für einen hervorgehobenen Abschnitt */
  className?: string
  children: ReactNode
}) {
  const [open, setOpen] = useState(() => opened[id] ?? defaultOpen)
  useEffect(() => {
    if (openSignal > 0) setOpen(true)
  }, [openSignal])
  const toggle = () => {
    const next = !open
    setOpen(next)
    opened = { ...opened, [id]: next }
    try {
      localStorage.setItem(KEY, JSON.stringify(opened))
    } catch {
      // ohne Speicher (privates Fenster): gilt nur bis zum Neuladen
    }
  }
  return (
    <section className={`st-sec${open ? ' open' : ''}${warn ? ' warn' : ''}${className ? ` ${className}` : ''}`}>
      <button type="button" className="st-sec-head" onClick={toggle} aria-expanded={open}>
        <span className="st-sec-title">{title}</span>
        {summary !== undefined && summary !== null && summary !== '' && (
          <span className="st-sec-summary">{warn ? '⚠ ' : ''}{summary}</span>
        )}
        <span className="st-sec-caret" aria-hidden="true">{open ? '▴' : '▾'}</span>
      </button>
      {open && <div className="st-sec-body sf-stack">{children}</div>}
    </section>
  )
}
