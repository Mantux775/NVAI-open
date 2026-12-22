import { type MouseEvent as ReactMouseEvent, useEffect, useMemo, useRef, useState } from 'react'
import { api, type SelectionItem, type SelectionRound } from '../api'
import { t } from '../i18n'
import { CompareStage, type CompareItem } from './CompareStage'

/**
 * Auswahlrunde (seit 1.9.11, server/nvai/selection.py): Ein Agent legt Kandidaten vor (MCP ask_user_choice), der Nutzer
 * wählt je Gruppe, mit Lupe in voller Auflösung, großer Ansicht, Anmerkung und „Keins passt“. Vorbild war die Seite,
 * die Claude dafür bisher selbst baute (Nutzer 26.11.2026: „lasse mich vor jedem video generieren die bilder anschauen
 * und wählen … deine entscheidungen waren oft daneben“; 18.12.2026: „baue die bilder auswahl für MCP ein“).
 * Der Stand wird je Runde im Browser gemerkt, bis er abgeschickt ist.
 */
type Draft = { picks: Record<string, string[]>; notes: Record<string, string>; redo: Record<string, boolean> }

const LENS = 300
const ZOOM = 2

function loadDraft(id: string): Draft {
  try {
    const d = JSON.parse(localStorage.getItem(`nvai-selection-${id}`) || 'null') as Draft | null
    if (d) return { picks: d.picks || {}, notes: d.notes || {}, redo: d.redo || {} }
  } catch { /* ohne Speicher */ }
  return { picks: {}, notes: {}, redo: {} }
}

function storeDraft(id: string, d: Draft | null): void {
  try {
    if (d) localStorage.setItem(`nvai-selection-${id}`, JSON.stringify(d))
    else localStorage.removeItem(`nvai-selection-${id}`)
  } catch { /* ohne Speicher */ }
}

/** Bilder und Videos einer Gruppe für das Vergleichsfenster: erst die Kandidaten, dann das Bisherige (nicht wählbar) */
function comparables(candidates: SelectionItem[], compare: SelectionItem[]): CompareItem[] {
  const seen = new Set<string>()
  return [...candidates.map((c) => ({ c, fixed: false })), ...compare.map((c) => ({ c, fixed: true }))].flatMap(({ c, fixed }) => {
    if (c.missing || !c.url || (c.media !== 'image' && c.media !== 'video') || seen.has(c.asset_id)) return []
    seen.add(c.asset_id)
    const name = c.filename?.split('/').pop() ?? c.asset_id
    return [{ id: c.asset_id, url: c.url, media: c.media, fps: c.fps ?? undefined, lead: c.lead_in_s ?? undefined, fixed,
      label: c.label || (fixed ? t('Bisher', 'Previous version') : name), note: [c.label ? name : '', c.note].filter(Boolean).join(' · ') }]
  })
}

export function SelectionDialog({ roundId, onClose, onDone }: {
  roundId: string
  onClose: () => void
  onDone: () => void
}) {
  const [round, setRound] = useState<SelectionRound | null>(null)
  const [error, setError] = useState('')
  const [draft, setDraft] = useState<Draft>(() => loadDraft(roundId))
  const [sending, setSending] = useState(false)
  const [big, setBig] = useState<string | null>(null)
  /** Vergleichsfenster einer Gruppe, `start` ist die zuerst gezeigte Fassung */
  const [stage, setStage] = useState<{ gid: string; start: number } | null>(null)
  const lensRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    let alive = true
    setRound(null)
    setError('')
    setDraft(loadDraft(roundId))
    api.selection(roundId).then((r) => alive && setRound(r)).catch((e: unknown) => alive && setError(String(e)))
    return () => { alive = false }
  }, [roundId])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || stage) return  // das Vergleichsfenster schließt sich selbst
      if (big) setBig(null)
      else onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [big, stage, onClose])

  const update = (fn: (d: Draft) => Draft) => {
    setDraft((d) => {
      const next = fn(d)
      storeDraft(roundId, next)
      return next
    })
  }

  const open = useMemo(() => (round?.groups ?? []).filter((g) => !(draft.picks[g.id]?.length) && !draft.redo[g.id]).length,
    [round, draft])

  const pick = (gid: string, multi: boolean, aid: string) => update((d) => {
    const cur = d.picks[gid] ?? []
    const has = cur.includes(aid)
    const next = multi ? (has ? cur.filter((x) => x !== aid) : [...cur, aid]) : (has ? [] : [aid])
    return { ...d, picks: { ...d.picks, [gid]: next }, redo: { ...d.redo, [gid]: next.length ? false : d.redo[gid] } }
  })

  const send = async () => {
    if (!round) return
    setSending(true)
    setError('')
    try {
      const picks: Record<string, string[]> = {}
      for (const g of round.groups) if (draft.picks[g.id]?.length) picks[g.id] = draft.picks[g.id]
      await api.answerSelection(round.id, {
        picks, notes: Object.fromEntries(Object.entries(draft.notes).filter(([, v]) => v.trim())),
        redo: round.groups.filter((g) => draft.redo[g.id] && !picks[g.id]).map((g) => g.id),
      })
      storeDraft(round.id, null)
      onDone()
    } catch (e) {
      setError(String(e))
    } finally {
      setSending(false)
    }
  }

  const discard = async () => {
    if (!round) return
    try {
      await api.cancelSelection(round.id)
      storeDraft(round.id, null)
      onDone()
    } catch (e) {
      setError(String(e))
    }
  }

  const lensMove = (img: HTMLImageElement, url: string, ev: ReactMouseEvent) => {
    const lens = lensRef.current
    if (!lens || !img.naturalWidth) return
    const r = img.getBoundingClientRect()
    const fx = (ev.clientX - r.left) / r.width
    const fy = (ev.clientY - r.top) / r.height
    const w = img.naturalWidth * ZOOM
    const h = img.naturalHeight * ZOOM
    lens.style.display = 'block'
    lens.style.backgroundImage = `url("${url}")`
    lens.style.backgroundSize = `${w}px ${h}px`
    lens.style.backgroundPosition = `${LENS / 2 - fx * w}px ${LENS / 2 - fy * h}px`
    const left = ev.clientX + 24 + LENS > window.innerWidth ? ev.clientX - LENS - 24 : ev.clientX + 24
    lens.style.left = `${left}px`
    lens.style.top = `${Math.max(8, ev.clientY - LENS / 2)}px`
  }
  const lensOff = () => { if (lensRef.current) lensRef.current.style.display = 'none' }

  const media = (c: SelectionItem, selectable: boolean) => {
    if (c.missing || !c.url) return <div className="sel-missing">{t('Datei fehlt', 'File missing')}</div>
    if (c.media === 'video') {
      return <video src={c.url} poster={c.thumb_url ?? undefined} controls loop playsInline preload={c.thumb_url ? 'none' : 'metadata'} />
    }
    if (c.media === 'audio') return <div className="sel-audio"><audio src={c.url} controls preload="none" /></div>
    return (
      <img src={c.thumb_url && !selectable ? c.thumb_url : c.url} alt={c.filename ?? ''} loading="lazy"
        onMouseMove={(e) => lensMove(e.currentTarget, c.url!, e)} onMouseLeave={lensOff} />
    )
  }

  return (
    <div className="modal-backdrop sel-backdrop" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose() }}>
      <div className="modal sel-dialog" role="dialog" aria-modal="true" aria-labelledby="sel-title">
        {!round && !error && <p>{t('Lädt …', 'Loading …')}</p>}
        {round && (
          <>
            <h3 id="sel-title">{round.title}</h3>
            {round.intro && <p className="sel-intro">{round.intro}</p>}
            <p className="sel-hint">
              {round.groups.some((g) => g.candidates.some((c) => c.media === 'image'))
                && t('Klick auf ein Bild wählt es. Mit der Maus darüber zeigt die Lupe die volle Auflösung (doppelt vergrößert, gut für die Augen); „Groß“ zeigt das Bild in voller Größe. ',
                  'Click a picture to choose it. Hovering shows a magnifier at full resolution (twice enlarged, good for the eyes); “Large” shows the picture at full size. ')}
              {round.groups.some((g) => comparables(g.candidates, g.compare).length > 1)
                && t('„Vergleichen“ legt die Fassungen übereinander: Die Zifferntasten schalten an derselben Stelle um, Videos im selben Moment.',
                  '“Compare” puts the versions on top of each other: the number keys switch at the same spot, videos at the same moment.')}
            </p>
            {round.status !== 'open' && (
              <p className="sel-done">{round.status === 'answered' ? t('Diese Auswahl ist schon abgeschickt.', 'This choice was already sent.')
                : t('Diese Auswahl wurde verworfen.', 'This choice was discarded.')}</p>
            )}
            {round.groups.map((g) => (
              <section key={g.id} className="sel-group">
                <h4>
                  {g.title}
                  {comparables(g.candidates, g.compare).length > 1 && (
                    <button type="button" className="btn small sel-cmp" onClick={() => setStage({ gid: g.id, start: 0 })}
                      title={t('Übereinander legen und mit den Zifferntasten umschalten, in voller Auflösung', 'Put them on top of each other and switch with the number keys, at full resolution')}>
                      ⇄ {t('Vergleichen', 'Compare')}
                    </button>
                  )}
                </h4>
                {g.text && <p className="sel-text">{g.text}</p>}
                {g.compare.length > 0 && (
                  <div className="sel-compare">
                    {g.compare.map((c) => (
                      <figure key={c.asset_id}>
                        {media(c, false)}
                        <figcaption>{c.label || c.filename}</figcaption>
                      </figure>
                    ))}
                  </div>
                )}
                <div className="sel-grid">
                  {g.candidates.map((c) => {
                    const chosen = (draft.picks[g.id] ?? []).includes(c.asset_id)
                    return (
                      <div key={c.asset_id} className={chosen ? 'sel-cand chosen' : 'sel-cand'}
                        onClick={(e) => {
                          const tag = (e.target as HTMLElement).tagName
                          if (tag === 'VIDEO' || tag === 'AUDIO' || tag === 'BUTTON' || round.status !== 'open') return
                          pick(g.id, g.multi, c.asset_id)
                        }}>
                        {chosen && <span className="sel-tick">{t('gewählt', 'chosen')}</span>}
                        {media(c, true)}
                        <div className="sel-cap">
                          <span className="sel-name" title={c.filename}>{c.label ? `${c.label} · ` : ''}{c.filename}</span>
                          {c.media === 'image' && c.url && (
                            <button type="button" className="btn small" onClick={() => setBig(c.url!)}>{t('Groß', 'Large')}</button>
                          )}
                          {/* ein Klick auf Video oder Ton bedient den Spieler, gewählt wird deshalb mit einem Knopf */}
                          {(c.media === 'video' || c.media === 'audio') && c.url && round.status === 'open' && (
                            <button type="button" className={chosen ? 'btn small' : 'btn small primary'} aria-pressed={chosen}
                              onClick={() => pick(g.id, g.multi, c.asset_id)}>
                              {chosen ? t('✓ Gewählt', '✓ Chosen') : t('Wählen', 'Choose')}
                            </button>
                          )}
                        </div>
                        {c.note && <div className="sel-note">{c.note}</div>}
                      </div>
                    )
                  })}
                </div>
                {round.status === 'open' && (
                  <div className="sel-row">
                    <textarea value={draft.notes[g.id] ?? ''} rows={1}
                      placeholder={t('Anmerkung (optional), z. B. was am gewählten Bild noch anders sein soll',
                        'Note (optional), e.g. what should still change in the chosen picture')}
                      onChange={(e) => update((d) => ({ ...d, notes: { ...d.notes, [g.id]: e.target.value } }))} />
                    <label className="sel-redo">
                      <input type="checkbox" checked={!!draft.redo[g.id]}
                        onChange={(e) => update((d) => ({ ...d, redo: { ...d.redo, [g.id]: e.target.checked },
                          picks: e.target.checked ? { ...d.picks, [g.id]: [] } : d.picks }))} />
                      {' '}{t('Keins passt, neu machen', 'None fits, make it again')}
                    </label>
                  </div>
                )}
              </section>
            ))}
          </>
        )}
        {error && <p className="error">{error}</p>}
        <div className="sel-footer">
          {round?.status === 'open' && (
            <span className="sel-status">{open ? t(`Noch ${open} von ${round.groups.length} Gruppen offen.`, `${open} of ${round.groups.length} groups still open.`)
              : t('Alles gewählt.', 'Everything chosen.')}</span>
          )}
          <span style={{ flex: 1 }} />
          {round?.status === 'open' && (
            <button type="button" className="btn small" onClick={discard}
              title={t('Die Runde verwerfen; der Agent sieht „verworfen“.', 'Discard the round; the agent sees “discarded”.')}>
              {t('Verwerfen', 'Discard')}
            </button>
          )}
          <button type="button" className="btn" onClick={onClose}>{round?.status === 'open' ? t('Später', 'Later') : t('Schließen', 'Close')}</button>
          {round?.status === 'open' && (
            <button type="button" className="btn primary" disabled={!!open || sending} onClick={send}>
              {sending ? t('Sendet …', 'Sending …') : t('Auswahl abschicken', 'Send choice')}
            </button>
          )}
        </div>
      </div>
      <div ref={lensRef} className="sel-lens" style={{ width: LENS, height: LENS }} />
      {stage && round && (() => {
        const g = round.groups.find((x) => x.id === stage.gid)
        if (!g) return null
        return (
          <CompareStage title={g.title} items={comparables(g.candidates, g.compare)} start={stage.start} chosen={draft.picks[g.id] ?? []}
            onChoose={round.status === 'open' ? (id) => pick(g.id, g.multi, id) : undefined} onClose={() => setStage(null)} />
        )
      })()}
      {big && (
        <div className="sel-big" onClick={() => setBig(null)}>
          <span className="sel-big-hint">{t('Klick oder Esc schließt', 'Click or Esc closes')}</span>
          <img src={big} alt="" />
        </div>
      )}
    </div>
  )
}
