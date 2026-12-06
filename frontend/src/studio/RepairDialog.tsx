// Projekt prüfen und reparieren (Nutzer 6.12.2026: „import sollte auch fehler abgreifen und vorschlagen zu reparieren
// wenn was defekt ist“). Zeigt den Bericht des Servers (Import oder GET …/check): je Stelle Problem und Vorschlag;
// behebbare mit Häkchen (vorgewählt), Hinweise ohne. „Reparieren“ wendet die gewählten mit project.repair an (ein Schritt,
// Strg+Z holt alles zurück). Aufbau wie ConformDialog.

import { useState } from 'react'
import type { StudioIssue } from '../api'
import { t } from '../i18n'

export function RepairDialog({ issues, onRun, onClose }: {
  issues: StudioIssue[]
  onRun: (ids: string[]) => void
  onClose: () => void
}) {
  const fixable = issues.filter((i) => i.can_fix)
  const hints = issues.filter((i) => !i.can_fix)
  const [checked, setChecked] = useState(() => new Set(fixable.map((i) => i.id)))
  const toggle = (id: string, on: boolean) =>
    setChecked((old) => {
      const next = new Set(old)
      if (on) next.add(id)
      else next.delete(id)
      return next
    })
  const entry = (i: StudioIssue) => (
    <span>
      <b>{i.title}</b>
      <br />
      <span className="small">{i.problem}</span>
      <br />
      <span className="small muted">→ {i.fix}</span>
    </span>
  )

  return (
    <div className="st-dialog-layer" onPointerDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="st-dialog" role="dialog" aria-label={t('Projekt prüfen', 'Check project')}>
        <h3>{t('Projekt prüfen', 'Check project')}</h3>
        <p className="muted small">
          {t('Diese Stellen rechnen auf diesem Rechner nicht oder zeigen ins Leere, etwa nach dem Import eines Projekts aus NVAI-open für Mac.',
            'These places do not compute on this computer or point to nothing, for example after importing a project from NVAI-open for Mac.')}
        </p>
        {fixable.map((i) => (
          <label key={i.id} className="st-check st-conform-item">
            <input type="checkbox" checked={checked.has(i.id)} onChange={(e) => toggle(i.id, e.target.checked)} />
            {entry(i)}
          </label>
        ))}
        {hints.length > 0 && (
          <>
            <h4>{t('Hinweise (nicht automatisch zu beheben)', 'Notes (cannot be fixed automatically)')}</h4>
            {hints.map((i) => <p key={i.id} className="st-conform-item">{entry(i)}</p>)}
          </>
        )}
        <div className="st-actions st-dialog-actions">
          <button className="btn small ghost" onClick={onClose}>{t('So lassen', 'Leave as is')}</button>
          <button className="btn small primary" disabled={checked.size === 0}
            onClick={() => onRun(fixable.filter((i) => checked.has(i.id)).map((i) => i.id))}>
            {t(`Reparieren (${checked.size})`, `Repair (${checked.size})`)}
          </button>
        </div>
      </div>
    </div>
  )
}
