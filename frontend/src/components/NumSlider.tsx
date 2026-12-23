import { type ReactNode, useEffect, useRef, useState } from 'react'
import { getLang, t } from '../i18n'

/**
 * Regler mit Zahl (seit 1.9.15), der einzige für die ganze App. Nutzer 22.12.2026: „wenn ich zum beispiel zoom von einem
 * clip geändert habe komme ich kaum wieder zurück auf 100% weil ich keine zahl sehe ich kann es auch nicht eingeben, oder
 * zurücksetzen. … ui muss bedienbar sein“. Deshalb hat jeder Regler
 * - die Zahl daneben, sie läuft beim Ziehen mit und lässt sich eintippen (Eingabetaste oder Verlassen übernimmt, Esc
 *   verwirft, Pfeil hoch/runter ändert um einen Schritt, mit Umschalt um zehn),
 * - ↺ auf den Ausgangswert `reset`; beim Ziehen mit der Maus rastet er dort ein.
 * Ohne `live` meldet er erst beim Loslassen: ein Schritt im Rückgängig statt eines je Pixel.
 */
export function NumSlider({ label, name, value, min, max, step, onChange, live = false, reset, factor = 1, unit = '', digits,
  hardMin, hardMax, signed = false, words, disabled = false, title, inline = false, mark }: {
  /** Beschriftung über dem Regler; ohne sie steht alles in einer Zeile und `name` benennt ihn für Vorleser */
  label?: ReactNode
  name?: string
  value: number
  min: number
  max: number
  step: number
  onChange: (v: number) => void
  /** schon beim Ziehen melden (Vorschau im Browser) */
  live?: boolean
  /** Ausgangswert für ↺ und das Einrasten; ohne gibt es beides nicht */
  reset?: number
  /** Anzeige = Wert × factor (0,5 → 50 %) */
  factor?: number
  unit?: string
  /** Nachkommastellen der Zahl; ohne aus dem Schritt */
  digits?: number
  /** Grenzen der eingetippten Zahl, wenn sie weiter gehen als der Regler */
  hardMin?: number
  hardMax?: number
  /** Pluszeichen vor positiven Werten (dB) */
  signed?: boolean
  /** Wort statt der Zahl bei bestimmten Werten („voll“); beim Tippen gilt die Zahl */
  words?: (v: number) => string | null
  disabled?: boolean
  title?: string
  inline?: boolean
  /** Markierung an einer Stelle des Reglers samt Wort darunter, etwa der empfohlene Wert; ein Klick stellt ihn ein */
  mark?: { value: number; text: string }
}) {
  const [draft, setDraft] = useState<number | null>(null)
  const [text, setText] = useState<string | null>(null)
  const dragging = useRef(false)
  /** Text beim Hineinklicken: Unverändert schickt das Verlassen nichts (die Anzeige ist gerundet) */
  const typed = useRef('')
  const v = draft ?? value
  const lo = hardMin ?? min
  const hi = hardMax ?? max
  const places = digits ?? Math.min(3, Math.max(0, (String(Math.round(step * factor * 1e6) / 1e6).split('.')[1] ?? '').length))
  const comma = getLang() === 'de' || getLang() === 'fr'
  const fmt = (x: number) => {
    const s = String(Number((x * factor).toFixed(places)))
    return `${signed && x * factor > 0 ? '+' : ''}${comma ? s.replace('.', ',') : s}`
  }
  const round = (x: number) => Math.round(x * 1e6) / 1e6
  const same = (a: number, b: number) => Math.abs(a - b) < 1e-6
  const put = (x: number) => {
    const next = round(Math.min(hi, Math.max(lo, x)))
    setDraft(null)
    if (!same(next, value)) onChange(next)
  }
  const slide = (x: number) => {
    const next = dragging.current && reset !== undefined && Math.abs(x - reset) <= (max - min) * 0.015 ? reset : x
    if (live) onChange(next)
    else setDraft(next)
  }
  const release = () => {
    dragging.current = false
    if (draft !== null) put(draft)
  }
  const type = () => {
    if (text === null) return
    const n = parseFloat(text.replace(/\s/g, '').replace(',', '.').replace(/^\+/, ''))
    setText(null)
    if (text !== typed.current && Number.isFinite(n)) put(n / factor)
  }
  // Verschwindet der Regler mit einer getippten Zahl (Klick auf einen anderen Clip: Die Zeitleiste wählt schon beim Drücken
  // aus, das Feld wird nie „verlassen“), gilt sie trotzdem, und zwar für ihren eigenen Clip
  const leave = useRef(type)
  leave.current = type
  useEffect(() => () => leave.current(), [])
  const word = text === null ? words?.(v) ?? null : null
  const spoken = name ?? (typeof label === 'string' ? label : undefined)
  const number = (
    <span className="ns-value">
      <input type="text" inputMode="decimal" className="ns-num" size={5} disabled={disabled} value={text ?? word ?? fmt(v)}
        aria-label={spoken ? t(`${spoken}, Zahl`, `${spoken}, number`) : t('Zahl', 'Number')}
        title={t('Zahl eintippen, Eingabetaste übernimmt', 'Type a number, Enter applies it')}
        onFocus={(e) => { typed.current = fmt(value); setText(typed.current); const el = e.currentTarget; requestAnimationFrame(() => el.select()) }}
        onChange={(e) => setText(e.target.value)} onBlur={type}
        onKeyDown={(e) => {
          e.stopPropagation()  // Kürzel des Studios (V, Z, Entf …) gelten beim Tippen nicht
          if (e.key === 'Enter') e.currentTarget.blur()  // das Verlassen übernimmt
          else if (e.key === 'Escape') { setText(null); const el = e.currentTarget; requestAnimationFrame(() => el.blur()) }
          else if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
            e.preventDefault()
            const next = round(Math.min(hi, Math.max(lo, value + step * (e.shiftKey ? 10 : 1) * (e.key === 'ArrowUp' ? 1 : -1))))
            typed.current = fmt(next)
            setText(typed.current)
            put(next)
          }
        }} />
      {unit && !word && <span className="ns-unit">{unit.trim()}</span>}
    </span>
  )
  const back = reset !== undefined && (
    <button type="button" className="ns-reset" disabled={disabled || same(v, reset)} onClick={() => put(reset)}
      title={t(`Zurück auf ${fmt(reset)}${unit}`, `Back to ${fmt(reset)}${unit}`)}
      aria-label={t(`Zurück auf ${fmt(reset)}${unit}`, `Back to ${fmt(reset)}${unit}`)}>↺</button>
  )
  const range = (
    <input type="range" min={min} max={max} step={step} value={Math.min(max, Math.max(min, v))} disabled={disabled} aria-label={spoken} title={title}
      onPointerDown={() => { dragging.current = true }} onPointerUp={release} onPointerCancel={release} onBlur={release} onKeyUp={release}
      onChange={(e) => slide(Number(e.target.value))} />
  )
  if (label === undefined || inline) {
    return <div className={`ns ns-row${disabled ? ' ns-off' : ''}`}>{label !== undefined && <span className="ns-name">{label}</span>}{range}{number}{back}</div>
  }
  const at = mark ? Math.min(1, Math.max(0, (mark.value - min) / Math.max(1e-9, max - min))) : 0
  return (
    <div className={`ns${disabled ? ' ns-off' : ''}`}>
      <div className="ns-head" title={title}><span className="ns-name">{label}</span>{number}{back}</div>
      {range}
      {mark && (
        // Der Knopf des Reglers ist 16 px breit: seine Mitte läuft von 8 px bis 100 % − 8 px
        <div className="ns-mark">
          <span className="ns-tick" style={{ left: `calc(8px + (100% - 16px) * ${at})` }} />
          <button type="button" className={same(v, mark.value) ? 'ns-mark-text on' : 'ns-mark-text'} disabled={disabled}
            style={{ left: `calc(8px + (100% - 16px) * ${at})`, transform: `translateX(-${Math.round(at * 100)}%)` }}
            onClick={() => put(mark.value)}>{mark.text}</button>
        </div>
      )}
    </div>
  )
}
