// Eigenschaften eines Textblocks (seit 1.9.0, Nutzer 9.12.2026: „in den einstellungen tippe ich dann den text und wähle
// schriftart und animations keys. und ein paar weitere sinnvolle elemente“). Text tippen (die Vorschau folgt nach einer
// kurzen Pause), Vorlagen, Schrift, Größe, Farbe, Ausrichtung, Kontur, Schatten, Kasten, Zeit mit Ein-/Ausblendung und
// Keys für Lage, Größe, Deckkraft und Drehung am Abspielkopf.
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { api, TPS, type StudioFonts, type StudioProject, type StudioText } from '../api'
import { t } from '../i18n'
import { Section } from './Section'
import { decimal, frameTicks, sec, snapFrame } from './time'
import { keyed, keyedState, TEXT_ANIM_LABEL, TEXT_PRESET_LABEL, type TextKeyField } from './textRender'

let fontCache: Promise<StudioFonts> | null = null
const loadFonts = () => {
  if (!fontCache) fontCache = api.studioFonts().catch((e) => { fontCache = null; throw e })
  return fontCache
}

// „Text bearbeiten“ (Doppelklick, neu gesetzt) kann kommen, bevor die Eigenschaften des Blocks stehen: merken
let pendingEdit: string | null = null
window.addEventListener('nvai:text-edit', (e) => { pendingEdit = String((e as CustomEvent).detail ?? '') })

type Command = (command: string, params: Record<string, unknown>) => Promise<any>
const label = (pair: [string, string] | undefined, fallback: string) => (pair ? t(pair[0], pair[1]) : fallback)
const r3 = (v: number) => Math.round(v * 1000) / 1000

/** Schieberegler mit Zahl; schickt erst beim Loslassen. `factor` zeigt Anteile als Prozent. */
function NumRange({ name, value, min, max, step, factor = 1, unit = '', onCommit, disabled = false }: {
  name: string; value: number; min: number; max: number; step: number; factor?: number; unit?: string
  onCommit: (v: number) => void; disabled?: boolean
}) {
  const [draft, setDraft] = useState<number | null>(null)
  const v = draft ?? value
  const commit = () => {
    if (draft !== null && Math.abs(draft - value) > 1e-9) onCommit(r3(draft))
    setDraft(null)
  }
  const shown = decimal(String(Math.round(v * factor * 10) / 10))
  return (
    <label className={`st-field st-num-range${disabled ? ' st-disabled' : ''}`}>
      <span>{name}: {shown}{unit}</span>
      <input type="range" min={min} max={max} step={step} value={v} disabled={disabled}
        onChange={(e) => setDraft(Number(e.target.value))} onPointerUp={commit} onKeyUp={commit} onBlur={commit} />
    </label>
  )
}

/** Farbwahl: schickt erst, wenn der Wähler eine Weile ruht (sonst ein Befehl je Mausbewegung). */
function ColorField({ name, value, onCommit }: { name: string; value: string; onCommit: (v: string) => void }) {
  const [draft, setDraft] = useState<string | null>(null)
  const timer = useRef<number | undefined>(undefined)
  useEffect(() => () => window.clearTimeout(timer.current), [])
  return (
    <label className="st-field st-color">
      <span>{name}</span>
      <input type="color" value={draft ?? value}
        onChange={(e) => {
          const v = e.target.value
          setDraft(v)
          window.clearTimeout(timer.current)
          timer.current = window.setTimeout(() => { setDraft(null); if (v !== value) onCommit(v) }, 350)
        }} />
    </label>
  )
}

function Toggle({ on, title, children, onClick }: { on: boolean; title: string; children: ReactNode; onClick: () => void }) {
  return <button type="button" className={`st-toggle${on ? ' on' : ''}`} title={title} aria-pressed={on} onClick={onClick}>{children}</button>
}

/** Sekunden als Zahl (Komma oder Punkt), intern Ticks; rastet aufs Bildraster ein. */
function SecondsInput({ name, value, onCommit, p, min = 0 }: { name: string; value: number; onCommit: (ticks: number) => void; p: StudioProject; min?: number }) {
  const text = decimal(sec(value).toFixed(2))
  const [v, setV] = useState(text)
  useEffect(() => setV(text), [text])
  const commit = () => {
    const n = parseFloat(v.replace(',', '.'))
    if (!Number.isFinite(n) || n < min) return setV(text)
    const ticks = Math.max(min > 0 ? frameTicks(p) : 0, snapFrame(p, Math.round(n * TPS)))
    if (ticks !== value) onCommit(ticks)
  }
  return (
    <label className="st-field">
      <span>{name}</span>
      <input value={v} onChange={(e) => setV(e.target.value)} onBlur={commit}
        onKeyDown={(e) => e.key === 'Enter' && (e.target as HTMLInputElement).blur()} />
    </label>
  )
}

export function TextProps({ p, x, playhead, onCommand, onPlayhead }: {
  p: StudioProject; x: StudioText; playhead: number; onCommand: Command; onPlayhead: (t: number) => void
}) {
  const [fonts, setFonts] = useState<StudioFonts | null>(null)
  useEffect(() => { loadFonts().then(setFonts).catch(() => {}) }, [])
  const update = (fields: Record<string, unknown>) => onCommand('text.update', { id: x.id, ...fields })

  // Text: tippen, die Vorschau folgt nach 0,6 s Pause; die Antwort auf das eigene Schicken überschreibt den Entwurf nicht
  const [draft, setDraft] = useState(x.text)
  const sent = useRef<string | null>(null)
  const timer = useRef<number | undefined>(undefined)
  const box = useRef<HTMLTextAreaElement>(null)
  useEffect(() => {
    if (x.text === sent.current) return
    setDraft(x.text)
    sent.current = null
  }, [x.text])
  const send = (v: string) => {
    window.clearTimeout(timer.current)
    if (v !== x.text && v !== sent.current) {
      sent.current = v
      update({ text: v })
    }
  }
  const latest = useRef({ draft, send })
  latest.current = { draft, send }
  useEffect(() => () => latest.current.send(latest.current.draft), [])
  useEffect(() => {
    const focus = () => window.setTimeout(() => { box.current?.focus(); box.current?.select() }, 0)
    if (pendingEdit === x.id) {
      pendingEdit = null
      focus()
    }
    const on = (e: Event) => {
      if ((e as CustomEvent).detail !== x.id) return
      pendingEdit = null
      focus()
    }
    window.addEventListener('nvai:text-edit', on)
    return () => window.removeEventListener('nvai:text-edit', on)
  }, [x.id])

  const inside = playhead >= x.start && playhead < x.start + x.duration
  const st = keyedState(x, inside ? playhead : x.start)
  const families = fonts?.families.map((f) => f.family) ?? []
  if (!families.includes(x.font)) families.unshift(x.font)

  /** Wert am Abspielkopf ändern: mit Keys für diesen Wert (oder ohne Grundwert: Größe, Drehung) ein Key, sonst der Block. */
  const setValue = (f: TextKeyField, v: number) => {
    if (keyed(x, f) || f === 'scale' || f === 'rotation') {
      if (!inside) return
      onCommand('text.key', { id: x.id, at: playhead, [f]: v })
    } else {
      update({ [f]: v })
    }
  }
  const keyHere = () => onCommand('text.key', { id: x.id, at: playhead, x: r3(st.x), y: r3(st.y), scale: r3(st.scale), opacity: r3(st.opacity), rotation: r3(st.rotation) })
  const keys = x.keys ?? []
  const half = frameTicks(p) / 2
  const keyAtHead = keys.find((k) => Math.abs(x.start + k.at - playhead) <= half)

  const anim = (which: 'anim_in' | 'anim_out') => {
    const an = x[which] ?? { kind: 'none', seconds: 0 }
    const kinds = (fonts?.animations ?? Object.keys(TEXT_ANIM_LABEL)).filter((k) => which === 'anim_in' || k !== 'type')
    return (
      <div className="st-grid2">
        <label className="st-field">
          <span>{which === 'anim_in' ? t('Einblenden', 'In') : t('Ausblenden', 'Out')}</span>
          <select value={an.kind} onChange={(e) => update({ [which]: { kind: e.target.value, seconds: an.seconds || 0.4 } })}>
            {kinds.map((k) => <option key={k} value={k}>{label(TEXT_ANIM_LABEL[k], k)}</option>)}
          </select>
        </label>
        <NumRange name={t('Dauer', 'Length')} value={an.seconds} min={0} max={3} step={0.05} unit=" s" disabled={an.kind === 'none'}
          onCommit={(v) => update({ [which]: { kind: an.kind, seconds: v } })} />
      </div>
    )
  }

  return (
    <div className="st-inspector st-text-props">
      <h3>{t('Text', 'Text')} <span className="muted small">{x.track} · {decimal(sec(x.start).toFixed(2))}–{decimal(sec(x.start + x.duration).toFixed(2))} s</span></h3>
      <label className="st-field">
        <span>{t('Text (Umschalt+Enter: neue Zeile)', 'Text (Shift+Enter: new line)')}</span>
        <textarea ref={box} rows={3} value={draft} placeholder={t('Text eingeben …', 'Type the text …')}
          onChange={(e) => {
            const v = e.target.value
            setDraft(v)
            window.clearTimeout(timer.current)
            timer.current = window.setTimeout(() => send(v), 600)
          }}
          onBlur={() => send(draft)}
          onKeyDown={(e) => {
            // Enter schickt ab, Umschalt+Enter bricht um; Tasten des Studios (Leertaste, Entf …) nicht auslösen
            e.stopPropagation()
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault()
              send(draft)
              ;(e.target as HTMLTextAreaElement).blur()
            }
          }} />
      </label>
      {fonts && (
        <div className="st-presets">
          {Object.keys(fonts.presets).map((k) => (
            <button key={k} type="button" className="btn small ghost" onClick={() => update(fonts.presets[k])}
              title={t('Vorlage anwenden (Text und Zeit bleiben)', 'Apply the preset (text and timing stay)')}>
              {label(TEXT_PRESET_LABEL[k], k)}
            </button>
          ))}
        </div>
      )}

      <div className="st-font-row">
        <label className="st-field st-grow">
          <span>{t('Schrift', 'Font')}</span>
          <select value={x.font} onChange={(e) => update({ font: e.target.value })} style={{ fontFamily: `"${x.font}", sans-serif` }}>
            {families.map((f) => <option key={f} value={f}>{f}</option>)}
          </select>
        </label>
        <Toggle on={x.bold} title={t('Fett', 'Bold')} onClick={() => update({ bold: !x.bold })}><b>B</b></Toggle>
        <Toggle on={x.italic} title={t('Kursiv', 'Italic')} onClick={() => update({ italic: !x.italic })}><i>I</i></Toggle>
        <Toggle on={x.uppercase} title={t('Großbuchstaben', 'Upper case')} onClick={() => update({ uppercase: !x.uppercase })}>AA</Toggle>
      </div>
      <div className="st-grid2">
        <NumRange name={t('Größe', 'Size')} value={x.size} min={0.01} max={0.3} step={0.005} factor={100} unit=" %"
          onCommit={(v) => update({ size: v })} />
        <ColorField name={t('Farbe', 'Colour')} value={x.color} onCommit={(v) => update({ color: v })} />
      </div>
      <div className="st-align-row">
        {(['left', 'center', 'right'] as const).map((a) => (
          <Toggle key={a} on={x.align === a} title={{ left: t('Linksbündig', 'Align left'), center: t('Zentriert', 'Centre'), right: t('Rechtsbündig', 'Align right') }[a]}
            onClick={() => update({ align: a })}>
            <svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden>
              {a === 'left' && <path d="M2 4h12M2 8h8M2 12h10" />}
              {a === 'center' && <path d="M2 4h12M4 8h8M3 12h10" />}
              {a === 'right' && <path d="M2 4h12M6 8h8M4 12h10" />}
            </svg>
          </Toggle>
        ))}
        <NumRange name={t('Zeilenabstand', 'Line height')} value={x.line_height} min={0.6} max={2.5} step={0.05} onCommit={(v) => update({ line_height: v })} />
        <NumRange name={t('Laufweite', 'Tracking')} value={x.letter_spacing} min={-0.1} max={0.6} step={0.01} factor={100} unit=" %"
          onCommit={(v) => update({ letter_spacing: v })} />
      </div>

      <Section id="text.look" title={t('Kontur, Schatten, Kasten', 'Outline, shadow, box')}
        summary={[x.stroke?.width > 0 && t('Kontur', 'outline'), x.shadow?.on && t('Schatten', 'shadow'), x.box?.on && t('Kasten', 'box')].filter(Boolean).join(', ') || t('nichts', 'none')}>
        <div className="st-grid2">
          <NumRange name={t('Kontur', 'Outline')} value={x.stroke.width} min={0} max={0.3} step={0.005} factor={100} unit=" %"
            onCommit={(v) => update({ stroke: { width: v } })} />
          <ColorField name={t('Konturfarbe', 'Outline colour')} value={x.stroke.color} onCommit={(v) => update({ stroke: { color: v } })} />
        </div>
        <label className="st-check">
          <input type="checkbox" checked={x.shadow.on} onChange={(e) => update({ shadow: { on: e.target.checked } })} /> {t('Schatten', 'Shadow')}
        </label>
        {x.shadow.on && (
          <div className="st-grid2">
            <ColorField name={t('Schattenfarbe', 'Shadow colour')} value={x.shadow.color} onCommit={(v) => update({ shadow: { color: v } })} />
            <NumRange name={t('Deckkraft', 'Opacity')} value={x.shadow.opacity} min={0} max={1} step={0.05} factor={100} unit=" %" onCommit={(v) => update({ shadow: { opacity: v } })} />
            <NumRange name={t('Weichheit', 'Blur')} value={x.shadow.blur} min={0} max={0.5} step={0.01} factor={100} unit=" %" onCommit={(v) => update({ shadow: { blur: v } })} />
            <NumRange name={t('Versatz unten', 'Offset down')} value={x.shadow.dy} min={-0.3} max={0.3} step={0.01} factor={100} unit=" %" onCommit={(v) => update({ shadow: { dy: v } })} />
          </div>
        )}
        <label className="st-check">
          <input type="checkbox" checked={x.box.on} onChange={(e) => update({ box: { on: e.target.checked } })} /> {t('Kasten hinter dem Text', 'Box behind the text')}
        </label>
        {x.box.on && (
          <div className="st-grid2">
            <ColorField name={t('Kastenfarbe', 'Box colour')} value={x.box.color} onCommit={(v) => update({ box: { color: v } })} />
            <NumRange name={t('Deckkraft', 'Opacity')} value={x.box.opacity} min={0} max={1} step={0.05} factor={100} unit=" %" onCommit={(v) => update({ box: { opacity: v } })} />
            <NumRange name={t('Rand', 'Padding')} value={x.box.pad} min={0} max={1.5} step={0.05} factor={100} unit=" %" onCommit={(v) => update({ box: { pad: v } })} />
            <NumRange name={t('Ecken', 'Corners')} value={x.box.radius} min={0} max={1} step={0.05} factor={100} unit=" %" onCommit={(v) => update({ box: { radius: v } })} />
          </div>
        )}
        <p className="muted small">{t('Maße in Prozent der Schriftgröße.', 'Sizes in percent of the font size.')}</p>
      </Section>

      <Section id="text.time" title={t('Zeit und Ein-/Ausblenden', 'Timing, in and out')}
        summary={`${decimal(sec(x.duration).toFixed(2))} s · ${label(TEXT_ANIM_LABEL[x.anim_in?.kind ?? 'none'], '')} / ${label(TEXT_ANIM_LABEL[x.anim_out?.kind ?? 'none'], '')}`}>
        <div className="st-grid2">
          <SecondsInput p={p} name={t('Beginn (s)', 'Start (s)')} value={x.start} onCommit={(v) => update({ start: v })} />
          <SecondsInput p={p} min={0.01} name={t('Dauer (s)', 'Duration (s)')} value={x.duration} onCommit={(v) => update({ duration: v })} />
        </div>
        {anim('anim_in')}
        {anim('anim_out')}
      </Section>

      <Section id="text.keys" title={t('Lage und Animation (Keys)', 'Position and animation (keys)')}
        summary={keys.length ? t(`${keys.length} Keys`, `${keys.length} keys`) : t('ohne Keys', 'no keys')}>
        {!inside && (
          <p className="muted small">
            {t('Der Abspielkopf steht außerhalb des Blocks. ', 'The playhead is outside the block. ')}
            <button type="button" className="btn small ghost" onClick={() => onPlayhead(snapFrame(p, x.start + Math.min(x.duration / 2, Math.round((x.anim_in?.seconds ?? 0) * TPS))))}>
              {t('Hineinspringen', 'Jump in')}
            </button>
          </p>
        )}
        <div className="st-grid2">
          <NumRange name={t('Waagerecht', 'Horizontal')} value={st.x} min={-0.2} max={1.2} step={0.005} factor={100} unit=" %"
            disabled={keyed(x, 'x') && !inside} onCommit={(v) => setValue('x', v)} />
          <NumRange name={t('Senkrecht', 'Vertical')} value={st.y} min={-0.2} max={1.2} step={0.005} factor={100} unit=" %"
            disabled={keyed(x, 'y') && !inside} onCommit={(v) => setValue('y', v)} />
          <NumRange name={t('Skalierung', 'Scale')} value={st.scale} min={0.1} max={4} step={0.05} factor={100} unit=" %"
            disabled={!inside} onCommit={(v) => setValue('scale', v)} />
          <NumRange name={t('Deckkraft', 'Opacity')} value={st.opacity} min={0} max={1} step={0.05} factor={100} unit=" %"
            disabled={keyed(x, 'opacity') && !inside} onCommit={(v) => setValue('opacity', v)} />
          <NumRange name={t('Drehung', 'Rotation')} value={st.rotation} min={-180} max={180} step={1} unit=" °"
            disabled={!inside} onCommit={(v) => setValue('rotation', v)} />
        </div>
        <p className="muted small">
          {t('Ohne Keys gilt die Lage für den ganzen Block. Mit Keys setzt jede Änderung (auch Ziehen im Monitor) einen Key am Abspielkopf; dazwischen gleitet der Wert linear. Skalierung und Drehung sind immer Keys.',
            'Without keys the position holds for the whole block. With keys every change (dragging in the monitor too) sets a key at the playhead; in between the value glides linearly. Scale and rotation are always keys.')}
        </p>
        <div className="st-actions">
          <button type="button" className="btn small" disabled={!inside} onClick={keyHere}
            title={t('Alle Werte am Abspielkopf als Key festhalten', 'Record all values at the playhead as a key')}>
            ◆ {keyAtHead ? t('Key aktualisieren', 'Update key') : t('Key am Abspielkopf', 'Key at the playhead')}
          </button>
          {keyAtHead && (
            <button type="button" className="btn small ghost" onClick={() => onCommand('text.key', { id: x.id, at: playhead, delete: true })}>
              {t('Key löschen', 'Delete key')}
            </button>
          )}
          {keys.length > 0 && (
            <button type="button" className="btn small ghost" onClick={() => onCommand('text.key', { id: x.id, clear: true })}>
              {t('Alle Keys löschen', 'Delete all keys')}
            </button>
          )}
        </div>
        {keys.length > 0 && (
          <ul className="st-key-list">
            {keys.map((k) => (
              <li key={k.at} className={k === keyAtHead ? 'on' : undefined}>
                <button type="button" className="linkish" onClick={() => onPlayhead(x.start + k.at)}>
                  ◆ {decimal(sec(x.start + k.at).toFixed(2))} s
                </button>
                <span className="muted small">
                  {[k.x != null && `x ${Math.round(k.x * 100)} %`, k.y != null && `y ${Math.round(k.y * 100)} %`,
                    k.scale != null && `${Math.round(k.scale * 100)} %`, k.opacity != null && `${t('Deckkraft', 'opacity')} ${Math.round(k.opacity * 100)} %`,
                    k.rotation != null && `${Math.round(k.rotation)}°`].filter(Boolean).join(' · ')}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Section>

      <div className="st-actions">
        <button type="button" className="btn small danger" onClick={() => onCommand('text.delete', { id: x.id })}>
          {t('Textblock löschen', 'Delete text block')}
        </button>
      </div>
    </div>
  )
}
