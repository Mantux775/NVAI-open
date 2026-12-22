// Andere Grafikkarte als bei der Einrichtung (seit 1.9.15; GitHub-Issue #10, Server: card_change.py). Nutzer 22.12.2026:
// „nvai hat die änderung nicht gemerkt, es sollte vorschlagen alles dementsprechend einzurichten. der startup, oben beim
// vram menü und unter hardware unter models.“ Ein Kasten für alle drei Stellen, dazu die Wartefläche beim Umstellen.
import { useEffect, useRef, useState } from 'react'
import { api, type CardSetup } from '../api'
import { t } from '../i18n'

/** Kurz für die Leiste oben */
export function cardShort(c: CardSetup): string {
  if (c.kind === 'driver') return t('Grafiktreiber fehlt', 'Graphics driver missing')
  if (c.kind === 'missing') return t('Grafikkarte nicht gefunden', 'Graphics card not found')
  return t('Neue Grafikkarte', 'New graphics card')
}

/** Was ansteht, mit „Jetzt umstellen“ (Setup-Skript lädt und startet NVAI-open neu) oder, wenn die Einrichtung schon
 *  passt, dem Weg zum Assistenten. onLater gibt es nur im Fenster beim Start. */
export function CardChangeBox({ card, onSwitching, onAssistant, onLater }: {
  card: CardSetup
  onSwitching: () => void
  onAssistant?: () => void
  onLater?: () => void
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const run = async () => {
    setBusy(true)
    setError(null)
    try {
      await api.setupRuntime()
      onSwitching()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }
  const canSwitch = card.can_run && !!card.action
  return (
    <div className="card-change" role="status">
      <b>{card.title}</b>
      <span>{card.text}</span>
      {card.error && <span className="warn-text">{card.error}</span>}
      {error && <span className="error small">{error}</span>}
      {(canSwitch || onLater || card.url || (card.kind === 'new' && onAssistant)) && (
        <span className="card-change-actions">
          {canSwitch && (
            <button type="button" className={card.kind === 'setup' ? 'btn small primary' : 'btn small'} disabled={busy} onClick={run}>
              {card.action}
            </button>
          )}
          {card.url && (
            <a className="btn small primary" href={card.url} target="_blank" rel="noreferrer">{t('Zum Treiber ↗', 'Get the driver ↗')}</a>
          )}
          {card.kind === 'new' && onAssistant && (
            <button type="button" className="btn small primary" onClick={onAssistant}>{t('Passende Modelle zeigen', 'Show the right models')}</button>
          )}
          {onLater && <button type="button" className="btn small" disabled={busy} onClick={onLater}>{t('Später', 'Later')}</button>}
        </span>
      )}
    </div>
  )
}

/** Wartefläche beim Umstellen: Das Setup-Fenster lädt, der Server ist so lange weg. Meldet sich ein neu gestarteter,
 *  lädt die Seite neu; ob es geklappt hat, zeigt dann wieder der Kasten. */
export function SwitchOverlay({ startedAt, onClose }: { startedAt?: number; onClose: () => void }) {
  const [minutes, setMinutes] = useState(0)
  const [idle, setIdle] = useState(false)
  const before = useRef(startedAt)
  useEffect(() => {
    let alive = true
    let gone = false
    const t0 = Date.now()
    const look = async () => {
      while (alive) {
        await new Promise((r) => setTimeout(r, 2000))
        setMinutes(Math.floor((Date.now() - t0) / 60_000))
        try {
          const h = await api.health()
          if (gone || (before.current && h.started_at && h.started_at !== before.current)) {
            window.location.reload()
            return
          }
          setIdle(Date.now() - t0 > 60_000)  // der alte Server läuft nach einer Minute noch: das Fenster kam nicht
        } catch {
          gone = true
          setIdle(false)
        }
      }
    }
    look()
    return () => { alive = false }
  }, [])
  return (
    <div className="modal-backdrop switch-overlay">
      <div className="modal" role="alertdialog" aria-modal="true" aria-labelledby="switch-title">
        <h3 id="switch-title">{t('NVAI-open wird umgestellt', 'NVAI-open is being switched')}</h3>
        <p>{t('Ein eigenes Fenster zeigt, was gerade geladen wird. Diese Seite lädt von selbst neu, sobald NVAI-open wieder läuft.',
          'A separate window shows what is being downloaded. This page reloads by itself once NVAI-open is running again.')}</p>
        <p className="muted small">{minutes < 1 ? t('Gerade gestartet.', 'Just started.')
          : t(`Läuft seit ${minutes} min, je nach Leitung sind es 2 bis 20.`, `Running for ${minutes} min; it takes 2 to 20, depending on your connection.`)}</p>
        {idle && (
          <>
            <p className="warn-text small">{t('NVAI-open läuft noch unverändert. Siehst du kein Fenster, ist das Umstellen nicht gestartet; dann im Startmenü „NVAI-open reparieren“ ausführen.',
              'NVAI-open is still running unchanged. If you see no window, the switch did not start; then run "Repair NVAI-open" from the Start menu.')}</p>
            <button type="button" className="btn small" onClick={onClose}>{t('Schließen', 'Close')}</button>
          </>
        )}
      </div>
    </div>
  )
}
