// Charakterkarten aus allen Projekten zum Übernehmen (seit 1.10.0; Nutzer 23.12.2026: „ich soll wie in der szene loras oder
// Card s hinzufügen können“): im Assistenten und im Projekt. Die Kopie steht danach für sich, samt Bildern und Stimme
// (studio._card_from).
import { useEffect, useMemo, useState } from 'react'
import { api, type StudioCardRow } from '../api'
import { t } from '../i18n'
import { KIND_ONE } from '../studio/SceneCast'

export const cardKey = (c: { project: string; id: string }) => `${c.project}/${c.id}`
/** Gibt sie einer Szene etwas zu sehen (Bild, LoRA, Beschreibung)? Sonst trägt sie nur eine Stimme */
export const cardShows = (c: StudioCardRow) => !!(c.asset_id || c.loras.length || c.description.trim())

/** Alle Karten, einmal je Öffnen geladen */
export function useCardRows(wanted: boolean): { rows: StudioCardRow[] | null; error: string } {
  const [rows, setRows] = useState<StudioCardRow[] | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    if (!wanted) return
    let live = true
    api.studioCards().then((x) => { if (live) setRows(x) }).catch((e) => { if (live) setError(String(e?.message ?? e)) })
    return () => { live = false }
  }, [wanted])
  return { rows, error }
}

export function CardLibrary({ first, hide, only, taken = [], empty, onPick, onClose }: {
  /** Projekt, dessen Karten zuerst stehen */
  first?: string | null
  /** Projekt, dessen Karten fehlen (seine eigenen hat es schon) */
  hide?: string | null
  /** nur diese Karten */
  only?: (card: StudioCardRow) => boolean
  /** schon genommen (cardKey) */
  taken?: string[]
  /** Text, wenn es keine Karte gibt */
  empty?: string
  onPick: (card: StudioCardRow) => Promise<unknown> | void
  onClose: () => void
}) {
  const { rows, error } = useCardRows(true)
  const [find, setFind] = useState('')
  const [busy, setBusy] = useState('')
  const all = useMemo(() => (rows ?? []).filter((c) => cardShows(c) && c.project !== hide && (!only || only(c))), [rows, hide, only])
  const groups = useMemo(() => {
    const words = find.toLowerCase().split(/\s+/).filter(Boolean)
    const by = new Map<string, StudioCardRow[]>()
    for (const c of all) {
      const text = `${c.name} ${c.description} ${c.project_name}`.toLowerCase()
      if (words.every((w) => text.includes(w))) by.set(c.project, [...(by.get(c.project) ?? []), c])
    }
    return [...by.values()].sort((a, b) => Number(b[0].project === first) - Number(a[0].project === first))
  }, [all, find, first])
  return (
    <div className="cl" role="group" aria-label={t('Karten aus deinen Projekten', 'Cards from your projects')}>
      <div className="cl-head">
        <input type="search" value={find} onChange={(e) => setFind(e.target.value)} autoFocus
          placeholder={t('Karte oder Projekt suchen …', 'Search a card or project …')} aria-label={t('Karten suchen', 'Search cards')} />
        <button type="button" className="btn small ghost" onClick={onClose} title={t('Auswahl schließen', 'Close the selection')}>✕</button>
      </div>
      <div className="cl-list">
        {error ? <p className="warn-text small">{error}</p>
          : !rows ? <p className="muted small">{t('Lädt …', 'Loading …')}</p>
            : !all.length ? <p className="muted small">{empty ?? t('Noch keine Karten in anderen Projekten. Karten legst du unter Generieren → Charakterblätter an.', 'No cards in other projects yet. You create cards under Generate → Character sheets.')}</p>
              : !groups.length ? <p className="muted small">{t('Nichts gefunden.', 'Nothing found.')}</p>
                : groups.map((g) => (
                  <div key={g[0].project} className="sc-group">
                    <span className="sc-group-head">{g[0].project_name}</span>
                    <div className="sc-grid">
                      {g.map((c) => {
                        const key = cardKey(c)
                        const on = taken.includes(key)
                        const has = [c.loras.length ? 'LoRA' : '', c.voice ? t('Stimme', 'voice') : ''].filter(Boolean).join(' · ')
                        return (
                          <button key={key} type="button" className={`sc-card kind-${c.kind}${on ? ' on' : ''}`} disabled={on || !!busy}
                            title={[c.name, KIND_ONE[c.kind], has, c.description].filter(Boolean).join('\n')}
                            onClick={async () => { setBusy(key); try { await onPick(c) } finally { setBusy('') } }}>
                            {c.url ? <img src={c.url} alt="" loading="lazy" decoding="async" />
                              : <span className="sc-noimg" aria-hidden="true">{(c.name || '?').trim().charAt(0).toUpperCase()}</span>}
                            <span className="sc-name">{c.name || t('Ohne Namen', 'Unnamed')}</span>
                            <span className="sc-has">{busy === key ? t('kommt …', 'coming …') : has || KIND_ONE[c.kind]}</span>
                            {on && <span className="sc-check" aria-hidden="true">✓</span>}
                          </button>
                        )
                      })}
                    </div>
                  </div>
                ))}
      </div>
    </div>
  )
}
