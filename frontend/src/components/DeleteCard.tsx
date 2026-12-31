// Charakterkarte löschen mit Rückfrage (seit 1.11.0; Nutzer 25.12.2026: „wenn ich im projekt eine character card lösche soll es mich
// warnen dass es auch wo anders gelöscht wird. es muss wiederherstellbar sein. aber nur einen tag lang.“). Im Studio und unter
// Generieren ist es derselbe Eintrag; der Verlauf hält ihn einen Tag lang bereit (components/DeletedCards.tsx).
import { useEffect, useRef, useState } from 'react'
import type { StudioCharacter, StudioProject } from '../api'
import { sceneTitle } from '../flow/studio/logic'
import { t } from '../i18n'

export function DeleteCard({ p, card, place, onDelete }: {
  p: StudioProject
  card: StudioCharacter
  /** wo der Knopf steht: Die Rückfrage nennt die andere Stelle */
  place: 'studio' | 'generate'
  onDelete: () => Promise<unknown> | void
}) {
  const [ask, setAsk] = useState(false)
  const [busy, setBusy] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => setAsk(false), [card.id])
  useEffect(() => { if (ask) box.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }) }, [ask])

  if (!ask) {
    return (
      <div className="st-actions">
        <button type="button" className="btn small ghost danger-text" onClick={() => setAsk(true)}>{t('Karte löschen', 'Delete card')}</button>
      </div>
    )
  }
  const name = card.name || t('Ohne Namen', 'Unnamed')
  const used = p.scenes.filter((s) => s.params?.characters?.includes(card.id) || s.params?.character === card.id)
  const names = used.slice(0, 3).map((s) => t(`„${sceneTitle(s)}“`, `“${sceneTitle(s)}”`)).join(', ')
  const more = used.length > 3 ? t(` und ${used.length - 3} weitere`, ` and ${used.length - 3} more`) : ''
  return (
    <div ref={box} className="card-delete" role="alertdialog" aria-label={t(`Karte „${name}“ löschen?`, `Delete the card “${name}”?`)}>
      <b>{t(`Karte „${name}“ löschen?`, `Delete the card “${name}”?`)}</b>
      <ul>
        <li>{place === 'studio'
          ? t('Es ist dieselbe Karte wie unter Generieren → Charakterblätter: Sie wird auch dort gelöscht.', 'It is the same card as under Generate → Character sheets: it is deleted there too.')
          : t(`Es ist dieselbe Karte wie im Studio, Projekt „${p.name}“: Sie wird auch dort gelöscht.`, `It is the same card as in the Studio, project “${p.name}”: it is deleted there too.`)}</li>
        {used.length > 0 && (
          <li>{used.length === 1
            ? t(`Eine Szene verliert sie: ${names}.`, `One scene loses it: ${names}.`)
            : t(`${used.length} Szenen verlieren sie: ${names}${more}.`, `${used.length} scenes lose it: ${names}${more}.`)}</li>
        )}
        <li>{t('Ihre Bilder bleiben im Projektordner, Kopien der Karte in anderen Projekten bleiben auch.', 'Its pictures stay in the project folder, copies of the card in other projects stay too.')}</li>
      </ul>
      <p>{t('Einen Tag lang kannst du sie im Verlauf aus dem Papierkorb wiederherstellen, dort auch endgültig löschen.', 'For one day you can restore it from the trash in the History, or delete it there for good.')}</p>
      <div className="st-actions">
        <button type="button" className="btn small danger" disabled={busy} autoFocus onClick={async () => { setBusy(true); try { await onDelete() } finally { setBusy(false) } }}>
          {t('Löschen', 'Delete')}
        </button>
        <button type="button" className="btn small ghost" onClick={() => setAsk(false)}>{t('Abbrechen', 'Cancel')}</button>
      </div>
    </div>
  )
}
