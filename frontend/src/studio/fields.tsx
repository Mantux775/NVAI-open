// Eingabefelder der Studio-Eigenschaften, die Inspector.tsx und Project.tsx teilen (seit 1.9.15 eigene Datei).
import { useEffect, useRef, useState } from 'react'
import type { StudioProject } from '../api'
import { GuideLight } from '../components/GuideLight'
import { t } from '../i18n'
import { decimal } from './time'

/** Getipptes bis zum Verlassen des Felds, sonst der gespeicherte Stand: [Text, setzen, übernehmen, gespeichert]. Ändert
 *  sich das Gespeicherte anderswo (Rückgängig, Studio, Agent), steht der neue Stand im Feld; vorher schrieben die
 *  Charakterkarten beim Verlassen den alten darüber. Meldet onCommit false, gilt die Eingabe nicht (keine Zahl, leer): Im
 *  Feld steht wieder der gespeicherte Stand. „gespeichert“ ist für Texte, die auf anderem Weg schon übernommen sind. */
export function useDraft(value: string, onCommit: (v: string) => unknown) {
  const [v, setV] = useState(value)
  // Zuletzt abgeschickter Text: verhindert, dass Verlassen und Verschwinden ihn doppelt schicken, solange die Antwort
  // aussteht. Kommt ein neuer Stand (Antwort, Rückgängig, Änderung per MCP), gilt er nicht mehr: Vorher ließ sich nach
  // Strg+Z derselbe Text nicht noch einmal speichern
  const committed = useRef<string | null>(null)
  useEffect(() => {
    // Antwort auf das eigene Speichern: Was seitdem getippt wurde, ist neuer und bleibt stehen (seit 1.11.0)
    const sent = committed.current
    committed.current = null
    setV((cur) => (sent !== null && sent.trim() === value.trim() && cur !== sent ? cur : value))
  }, [value])
  const commit = (text = v) => {
    setV(text)
    if (text !== value && text !== committed.current) {
      committed.current = text
      if (onCommit(text) === false) {
        committed.current = null
        setV(value)
      }
    }
  }
  const saved = (text: string) => {
    committed.current = text
    setV(text)
  }
  // Nicht gespeichert (Server weg, Wert abgelehnt): Der Text steht weiter im Feld und geht beim nächsten Verlassen noch
  // einmal hinaus. Vorher galt er als abgeschickt und kam nie an, obwohl er dastand
  useEffect(() => {
    const on = () => { committed.current = null }
    window.addEventListener('nvai-save-failed', on)
    return () => window.removeEventListener('nvai-save-failed', on)
  }, [])
  // Verschwindet das Feld, bevor es den Fokus verliert (anderes Objekt angeklickt), den getippten Wert noch an sein
  // eigenes Objekt geben; sonst landete er im neu gewählten oder ging verloren
  const latest = useRef({ v, value, onCommit })
  latest.current = { v, value, onCommit }
  useEffect(() => () => {
    const { v: cur, value: orig, onCommit: commitTo } = latest.current
    if (cur !== orig && cur !== committed.current) commitTo(cur)
  }, [])
  return [v, setV, commit, saved] as const
}

/** Textfeld, das beim Verlassen oder mit Enter übernimmt. */
export function Field({ label, value, onCommit, area = false, rows = 4, placeholder, prompt = false, required = false, light }: {
  label: string
  value: string
  /** Kennung eines Guide Light neben der Beschriftung (GuideLight.tsx) */
  light?: string
  /** false = Eingabe gilt nicht, das Feld zeigt wieder den gespeicherten Stand */
  onCommit: (v: string) => unknown
  area?: boolean
  rows?: number
  placeholder?: string
  /** Prompt-Feld: etwas höher (st-prompt) */
  prompt?: boolean
  /** Leer geht nicht: Beim Verlassen steht wieder der gespeicherte Text da */
  required?: boolean
}) {
  const [v, setV, save] = useDraft(value, (text) => (!required || text.trim() ? onCommit(text) : false))
  const commit = () => (required && !v.trim() ? setV(value) : save())
  // Der erste Prompt einer Szene gilt nach einer kurzen Pause, nicht erst beim Verlassen des Felds (seit 1.11.0): Vorher stand
  // oben weiter „Prompt fehlt“, obwohl der Text dastand, und die Knöpfe blieben grau
  useEffect(() => {
    if (!prompt || value.trim() || !v.trim()) return
    const id = window.setTimeout(() => save(), 600)
    return () => window.clearTimeout(id)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [v, value, prompt])
  return (
    <label className="st-field">
      <span>{label}{light && <GuideLight id={light} />}</span>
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
  const [text, setText, commit] = useDraft(show(value), (raw) => {
    const v = Math.round(Number(raw.replace(',', '.')) * 100) / 100
    return raw.trim() !== '' && Number.isFinite(v) && v >= 0 && v <= 3 && v !== value ? onCommit(v) : false
  })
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

/** Woher die Stimme einer Sprecher-Szene oder Figur kommt („record“ ist eine eigene Stimme: gewählt aus „Meine Stimmen“ oder
 *  gerade aufzunehmen). Umschalten merkt sich je Szene und Figur, was vorher gewählt
 *  war (solange die Seite offen ist), und wählt nichts ungefragt: Bis 1.9.15 stand nach „aus einer Aufnahme“ die erste
 *  Aufnahme der Liste da, mit dem Text der vorigen, und beim Zurückschalten war die eigene Wahl weg. */
export type VoiceSource = 'describe' | 'character' | 'scene' | 'record' | 'asset'
interface VoicePick { character?: string | null; voice_from?: string | null; voice_asset_id?: string | null; voice_text?: string }
const VOICE_FIELD = { character: 'character', scene: 'voice_from', record: 'voice_asset_id', asset: 'voice_asset_id' } as const
const keptVoices = new Map<string, Partial<Record<VoiceSource, string>>>()
const keptTexts = new Map<string, string>()

export function useVoiceSource(owner: string, now: VoicePick, options: Partial<Record<VoiceSource, string[]>>, update: (fields: VoicePick) => void) {
  const [open, setOpen] = useState<{ owner: string; source: VoiceSource } | null>(null)
  // Eine im Rekorder gesprochene Aufnahme steht unter „selbst aufnehmen“, jede andere unter „aus einer Aufnahme“ (seit 1.10.1)
  const current: VoiceSource = now.character ? 'character' : now.voice_from ? 'scene'
    : now.voice_asset_id ? (options.record?.includes(now.voice_asset_id) ? 'record' : 'asset') : 'describe'
  const source = current === 'describe' && open?.owner === owner ? open.source : current
  const keep = () => {
    if (current !== 'describe') keptVoices.set(owner, { ...keptVoices.get(owner), [current]: now[VOICE_FIELD[current]] ?? undefined })
    if (now.voice_asset_id) keptTexts.set(`${owner} ${now.voice_asset_id}`, now.voice_text ?? '')
  }
  const textOf = (id: string | null) => (id ? keptTexts.get(`${owner} ${id}`) ?? '' : now.voice_text ?? '')
  return {
    source,
    /** gewählt, aber noch nichts ausgesucht: bis dahin gilt die Beschreibung */
    open: source !== current,
    choose: (v: VoiceSource) => {
      keep()
      const list = options[v] ?? []
      const before = keptVoices.get(owner)?.[v]
      // „selbst aufnehmen“ öffnet den Rekorder, die vorhandenen Stimmen stehen darüber in der Auswahl (seit 1.11.0)
      const pick = v === 'describe' || v === 'record' ? null : before && list.includes(before) ? before : list.length === 1 ? list[0] : null
      setOpen(v === 'describe' || pick ? null : { owner, source: v })
      update({ ...('character' in now ? { character: v === 'character' ? pick : null } : {}), voice_from: v === 'scene' ? pick : null,
        voice_asset_id: v === 'asset' ? pick : null, ...(v === 'asset' && pick ? { voice_text: textOf(pick) } : {}) })
    },
    /** Eine aus „Meine Stimmen“ (seit 1.11.0): Der Server legt eine Kopie in den Projektordner, die danach gilt */
    pickMine: (id: string, said: string) => {
      keep()
      setOpen(null)
      update({ ...('character' in now ? { character: null } : {}), voice_from: null, voice_asset_id: id, voice_text: said })
    },
    /** andere Aufnahme: Der Text gehört zur Aufnahme */
    pickRecording: (id: string) => {
      keep()
      if (id) update({ voice_asset_id: id, voice_text: textOf(id) })
    },
  }
}

/** Erster Eintrag einer Liste, in der noch nichts gewählt ist */
export function PickFirst({ show }: { show: boolean }) {
  return show ? <option value="" disabled>{t('bitte wählen', 'please choose')}</option> : null
}

/** Aufnahmen im Projekt, die als Stimmvorlage taugen (Ton, Video, hochgeladene Ton- und Videodateien) */
export function recordingsOf(p: StudioProject) {
  return Object.entries(p.assets).filter(([, a]) => a.kind === 'audio' || a.kind === 'video'
    || (a.kind === 'upload' && /\.(wav|mp3|flac|ogg|m4a|aac|opus|mp4|mov|mkv|webm)$/i.test(a.url)))
}
