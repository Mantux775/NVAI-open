// „Meine Stimmen“ (seit 1.11.0; Nutzer 24.12.2026: „ich muss meine Stimme auch für andere Projekte übernehmen können als ein
// asset, auch umbenennen und löschen, also mehrere aufgelistet im dropdown“): eine Liste für alle Projekte, geteilt zwischen
// Generieren, Studio und Assistent. Ein Projekt, das eine nimmt, bekommt vom Server eine Kopie in seinen Ordner.
import { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { api, SPEECH_LANGUAGES, type Asset } from '../api'
import { t } from '../i18n'

let rows: Asset[] | null = null
const NONE: Asset[] = []
const listeners = new Set<() => void>()
const subscribe = (f: () => void) => { listeners.add(f); return () => { listeners.delete(f) } }

export const voiceName = (a: Asset) => String(a.meta?.original_name ?? '').replace(/\.(wav|mp3|flac|ogg|m4a|aac|opus)$/i, '') || a.filename
let asked = 0
export const refreshMyVoices = async () => {
  const turn = ++asked
  try {
    const got = await api.ownVoices()
    if (turn !== asked) return  // eine spätere Anfrage ist unterwegs: ihre Antwort gilt
    rows = got.sort((a, b) => voiceName(a).localeCompare(voiceName(b), undefined, { numeric: true }))
    listeners.forEach((f) => f())
  } catch { /* die Liste bleibt, wie sie war */ }
}
/** Der Server meldet eine Änderung, auch aus einem anderen Fenster; geladen wird nur, wenn die Liste schon gebraucht wurde */
export const myVoicesChanged = () => { if (rows !== null) void refreshMyVoices() }
export function useMyVoices(): Asset[] {
  const now = useSyncExternalStore(subscribe, () => rows)
  useEffect(() => { void refreshMyVoices() }, [])
  return now ?? NONE
}
/** false, solange der Server noch nicht geantwortet hat */
export const voicesKnown = (list: Asset[]) => list !== NONE

/** Ein freier Name: „Meine Stimme“, „Meine Stimme 2“ … */
export function freeVoiceName(list: Asset[]): string {
  const base = t('Meine Stimme', 'My voice')
  const taken = new Set(list.map((a) => voiceName(a).toLowerCase()))
  for (let n = 1; ; n++) {
    const name = n === 1 ? base : `${base} ${n}`
    if (!taken.has(name.toLowerCase())) return name
  }
}

/** Eintrag einer Auswahl „Stimme“; only: gibt es nur (noch) in diesem Projekt */
export interface VoiceEntry { id: string; name: string; said: string; only?: boolean }
export const entryOf = (a: Asset): VoiceEntry => ({ id: a.id, name: voiceName(a), said: (a.meta?.recorded as { said?: string } | undefined)?.said ?? '' })

/** Die Stimmen in einer Auswahl „Stimme“; ihr Wert ist voice:<id> */
export function MyVoiceOptions({ list }: { list: VoiceEntry[] }) {
  if (list.length === 0) return null
  return (
    <optgroup label={t('Meine Stimmen', 'My voices')}>
      {list.map((v) => <option key={v.id} value={`voice:${v.id}`}>{v.name}{v.only ? t(' (nur in diesem Projekt)', ' (only in this project)') : ''}</option>)}
    </optgroup>
  )
}

/** Namensfeld: Eingabetaste speichert, Esc bricht ab */
export function VoiceNameField({ start, save, busy, onSave, onCancel }: { start: string; save: string; busy?: boolean; onSave: (name: string) => void; onCancel: () => void }) {
  const [name, setName] = useState(start)
  const ref = useRef<HTMLInputElement>(null)
  useEffect(() => { ref.current?.focus(); ref.current?.select() }, [])
  const done = () => { if (name.trim() && !busy) onSave(name.trim()) }
  return (
    <div className="vr-row vr-naming">
      <input ref={ref} value={name} maxLength={60} aria-label={t('Name der Stimme', 'Name of the voice')} onChange={(e) => setName(e.target.value)}
        onKeyDown={(e) => {
          e.stopPropagation()  // Tasten des Studios (Leertaste, Entf …) nicht auslösen
          if (e.key === 'Enter') { e.preventDefault(); done() }
          if (e.key === 'Escape') onCancel()
        }} />
      <button type="button" className="btn small" disabled={!name.trim() || busy} onClick={done}>{save}</button>
      <button type="button" className="btn small ghost" title={t('Abbrechen', 'Cancel')} aria-label={t('Abbrechen', 'Cancel')} onClick={onCancel}>✕</button>
    </div>
  )
}

/** „In „Meine Stimmen“ behalten“ an einer Tondatei: danach steht sie in allen Projekten zur Wahl. Mit der gesprochenen Sprache
 *  (und dem Text) bleibt auch ihr Akzent erhalten. */
export function KeepVoice({ assetId, start, said, language, disabled, onKept }: {
  assetId: string
  /** vorgeschlagener Name */
  start: string
  said?: string
  language?: string | null
  disabled?: boolean
  onKept: (id: string, said: string) => void
}) {
  const [naming, setNaming] = useState(false)
  const [spoken, setSpoken] = useState('auto')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const keep = async (name: string) => {
    setBusy(true)
    setError('')
    try {
      const lang = language || (spoken === 'auto' ? '' : spoken)
      const v = await api.keepVoice({ asset_id: assetId, name, ...(said?.trim() ? { said } : {}), ...(lang ? { language: lang } : {}) })
      await refreshMyVoices()
      setNaming(false)
      onKept(v.id, v.said)
    } catch (e) {
      setError(String((e as Error)?.message ?? e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      {naming ? (
        <div className="vr">
          <VoiceNameField start={start} save={t('Behalten', 'Keep')} busy={busy} onSave={(n) => void keep(n)} onCancel={() => { setNaming(false); setError('') }} />
          {!language && (
            <label className="st-field">
              <span>{t('Sprache der Aufnahme', 'Language of the recording')}</span>
              <select value={spoken} disabled={busy} onChange={(e) => setSpoken(e.target.value)}>
                {SPEECH_LANGUAGES.map((l) => <option key={l.id} value={l.id}>{l.id === 'auto' ? t('weiß ich nicht', 'I don\'t know') : l.label}</option>)}
              </select>
              {!said?.trim() && <span className="small">{t('Der Akzent bleibt nur erhalten, wenn oben auch steht, was gesagt wird.', 'The accent only stays if what is said is written above as well.')}</span>}
            </label>
          )}
        </div>
      ) : (
        <button type="button" className="btn small ghost vr-keep" disabled={disabled} onClick={() => setNaming(true)}
          title={t('Steht danach in allen Projekten unter „Meine Stimmen“ zur Wahl', 'You can then choose it in every project under "My voices"')}>
          ＋ {t('In „Meine Stimmen“ behalten', 'Keep in "My voices"')}
        </button>
      )}
      {error && <span className="warn-text small">{error}</span>}
    </>
  )
}
