// Gelöschte Charakterkarten im Papierkorb des Verlaufs (seit 1.11.0; Nutzer 25.12.2026: „es muss wiederherstellbar sein. aber nur einen tag lang.
// am besten im verlauf. dort kann ich es dann final löschen“). Der Server hält sie einen Tag lang bereit (server/nvai/card_trash.py).
import { useCallback, useEffect, useState } from 'react'
import { api, type StudioDeletedCard, type StudioProjectInfo } from '../api'
import { locale, t } from '../i18n'
import { KIND_ONE } from '../studio/SceneCast'

const left = (seconds: number) => (seconds >= 5400
  ? t(`noch ${Math.round(seconds / 3600)} Std.`, `${Math.round(seconds / 3600)} h left`)
  : t(`noch ${Math.max(1, Math.round(seconds / 60))} Min.`, `${Math.max(1, Math.round(seconds / 60))} min left`))

export function DeletedCards({ folder, onDone, onError, onCount }: {
  /** Ordner im Verlauf: 'all' oder der eines Projekts */
  folder: string
  /** Meldung für die Leiste; files: Dateien im Verlauf haben sich geändert */
  onDone: (message: string, files: boolean) => void
  onError: (message: string) => void
  /** Wie viele hier stehen */
  onCount?: (n: number) => void
}) {
  const [cards, setCards] = useState<StudioDeletedCard[]>([])
  const load = useCallback(() => api.studioDeletedCards().then(setCards).catch(() => undefined), [])
  useEffect(() => { void load() }, [load])
  const shown = cards.filter((c) => folder === 'all' || c.folder === folder)
  useEffect(() => onCount?.(shown.length), [onCount, shown.length])
  if (!shown.length) return null
  return (
    <section className="panel hist-cards">
      <h3>{t('Gelöschte Charakterkarten', 'Deleted character cards')}
        <span className="muted small">{t('einen Tag lang wiederherstellbar', 'can be restored for one day')}</span></h3>
      {shown.map((c) => <Row key={`${c.project}/${c.id}`} c={c} onError={onError} onDone={(m, files) => { onDone(m, files); void load() }} />)}
    </section>
  )
}

function Row({ c, onDone, onError }: { c: StudioDeletedCard; onDone: (message: string, files: boolean) => void; onError: (message: string) => void }) {
  const [sure, setSure] = useState(false)
  const [pictures, setPictures] = useState(false)
  const [busy, setBusy] = useState(false)
  // Gibt es ihr Projekt nicht mehr, wählt der Nutzer ein anderes
  const [projects, setProjects] = useState<StudioProjectInfo[]>([])
  const [target, setTarget] = useState('')
  useEffect(() => {
    if (!c.project_exists) api.studioProjects().then((x) => { setProjects(x); setTarget((now) => now || x[0]?.id || '') }).catch(() => undefined)
  }, [c.project_exists])
  const name = c.name || t('Ohne Namen', 'Unnamed')
  const run = async (work: () => Promise<void>) => {
    setBusy(true)
    try { await work() } catch (e) { onError(e instanceof Error ? e.message : String(e)) } finally { setBusy(false) }
  }
  const restore = () => run(async () => {
    const pid = c.project_exists ? c.project : target
    const r = await api.studioCommand(pid, 'character.restore', c.project_exists ? { id: c.id } : { id: c.id, project: c.project })
    const scenes = Number((r.result as { scenes?: number } | null)?.scenes ?? 0)
    onDone(scenes
      ? t(`„${name}“ ist zurück im Projekt „${r.project.name}“, auch in den Szenen (${scenes}).`, `“${name}” is back in the project “${r.project.name}”, in its scenes too (${scenes}).`)
      : t(`„${name}“ ist zurück im Projekt „${r.project.name}“.`, `“${name}” is back in the project “${r.project.name}”.`), false)
  })
  const forever = () => run(async () => {
    const r = await api.studioDeleteCardForever(c.project, c.id, pictures && c.pictures > 0)
    const kept = r.kept ? ' ' + t(`Bilder, die ein Projekt noch nutzt, bleiben (${r.kept}).`, `Pictures a project still uses stay (${r.kept}).`) : ''
    onDone((r.pictures
      ? t(`„${name}“ endgültig gelöscht, Bilder: ${r.pictures}, ${r.freed_mb} MB frei.`, `“${name}” deleted for good, pictures: ${r.pictures}, ${r.freed_mb} MB freed.`)
      : t(`„${name}“ endgültig gelöscht.`, `“${name}” deleted for good.`)) + kept, r.pictures > 0)
  })
  const when = new Date(c.deleted_at * 1000).toLocaleTimeString(locale(), { hour: '2-digit', minute: '2-digit' })
  return (
    <div className="hist-card">
      {c.url ? <img src={c.url} alt="" loading="lazy" decoding="async" /> : <span className="sc-noimg" aria-hidden="true">{name.trim().charAt(0).toUpperCase()}</span>}
      <div className="hist-card-text">
        <b>{name}</b> <span className="muted small">{KIND_ONE[c.kind]}</span>
        <span className="muted small">
          {c.project_exists ? t(`Projekt „${c.project_name}“`, `Project “${c.project_name}”`)
            : t(`Projekt „${c.project_name}“ gibt es nicht mehr`, `The project “${c.project_name}” no longer exists`)}
          {' · '}{t(`gelöscht ${when}`, `deleted ${when}`)}{' · '}{left(c.expires_at - Date.now() / 1000)}
        </span>
      </div>
      {sure ? (
        <div className="hist-card-acts">
          <span>{t('Endgültig löschen? Danach ist sie weg.', 'Delete for good? It is gone after that.')}</span>
          {c.pictures > 0 && (
            <label className="check">
              <input type="checkbox" checked={pictures} onChange={(e) => setPictures(e.target.checked)} />
              {t(`auch ihre erzeugten Bilder (${c.pictures})`, `its generated pictures too (${c.pictures})`)}
            </label>
          )}
          <button type="button" className="btn small danger" disabled={busy} onClick={forever}>{t('Ja, löschen', 'Yes, delete')}</button>
          <button type="button" className="btn small ghost" onClick={() => setSure(false)}>{t('Abbrechen', 'Cancel')}</button>
        </div>
      ) : (
        <div className="hist-card-acts">
          {!c.project_exists && projects.length > 0 && (
            <select value={target} onChange={(e) => setTarget(e.target.value)} aria-label={t('In welches Projekt?', 'Into which project?')}
              title={t('In welches Projekt?', 'Into which project?')}>
              {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          )}
          <button type="button" className="btn small" disabled={busy || (!c.project_exists && !target)} onClick={restore}>↺ {t('Wiederherstellen', 'Restore card')}</button>
          <button type="button" className="btn small ghost danger-text" disabled={busy} onClick={() => setSure(true)}>{t('Endgültig löschen', 'Delete for good')}</button>
        </div>
      )}
    </div>
  )
}
