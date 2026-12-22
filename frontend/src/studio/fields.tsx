// Eingabefelder der Studio-Eigenschaften, die Inspector.tsx und Project.tsx teilen (seit 1.9.15 eigene Datei).
import { useEffect, useRef, useState } from 'react'
import type { StudioProject } from '../api'
import { t } from '../i18n'
import { decimal } from './time'

/** Textfeld, das beim Verlassen oder mit Enter übernimmt. */
export function Field({ label, value, onCommit, area = false, rows = 4, placeholder, prompt = false }: {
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

/** Stärke einer LoRA als Zahl, übernimmt beim Verlassen oder mit Enter */
export function StrengthInput({ value, onCommit }: { value: number; onCommit: (v: number) => void }) {
  const show = (v: number) => decimal(String(v))
  const [text, setText] = useState(show(value))
  useEffect(() => setText(decimal(String(value))), [value])
  const commit = (raw = text) => {
    const v = Math.round(Number(raw.replace(',', '.')) * 100) / 100
    if (raw.trim() !== '' && Number.isFinite(v) && v >= 0 && v <= 3 && v !== value) onCommit(v)
    else setText(show(value))
  }
  // Bedienung wie NumSlider: Klick markiert die Zahl, Eingabetaste übernimmt, Esc verwirft, Pfeile ändern um 0,05
  return (
    <input className="st-strength" value={text} inputMode="decimal"
      title={t('Stärke 0 bis 3, meist 0,6 bis 1. Eingabetaste übernimmt, Pfeil hoch und runter ändern um 0,05', 'Strength 0 to 3, usually 0.6 to 1. Enter applies, arrow up and down change it by 0.05')}
      onChange={(e) => setText(e.target.value)}
      onFocus={(e) => { const el = e.currentTarget; requestAnimationFrame(() => el.select()) }}
      onBlur={() => commit()}
      onKeyDown={(e) => {
        if (e.key === 'Enter') e.currentTarget.blur()
        else if (e.key === 'Escape') {
          e.stopPropagation()
          setText(show(value))
          const el = e.currentTarget
          requestAnimationFrame(() => el.blur())
        } else if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
          e.preventDefault()
          const cur = Number(text.replace(',', '.'))
          const next = Math.min(3, Math.max(0, (Number.isFinite(cur) ? cur : value) + (e.key === 'ArrowUp' ? 0.05 : -0.05)))
          setText(show(Math.round(next * 100) / 100))
        }
      }} />
  )
}

/** Aufnahmen im Projekt, die als Stimmvorlage taugen (Ton, Video, hochgeladene Ton- und Videodateien) */
export function recordingsOf(p: StudioProject) {
  return Object.entries(p.assets).filter(([, a]) => a.kind === 'audio' || a.kind === 'video'
    || (a.kind === 'upload' && /\.(wav|mp3|flac|ogg|m4a|aac|opus|mp4|mov|mkv|webm)$/i.test(a.url)))
}
