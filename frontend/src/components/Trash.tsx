// Papierkorb des Verlaufs (seit 1.15.0; Nutzer 31.12.2026: „neben verlauf leeren noch ein knopf mit dem mülleimer“).
// Gelöschtes liegt einen Tag bereit: Dateien und Einträge (server/nvai/asset_trash.py) und Charakterkarten (DeletedCards).
import { useCallback, useEffect, useState } from 'react'
import { api, type TrashItem } from '../api'
import { locale, t } from '../i18n'
import { DeletedCards } from './DeletedCards'

/** Kacheln je Seite: Vorschauvideos halten sonst zu viele Verbindungen offen */
const PAGE = 24

export function TrashIcon() {
  return (
    <svg viewBox="0 0 16 16" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M2.5 4.2h11M6.2 4.2V2.6h3.6v1.6M3.8 4.2l.7 9.2h7l.7-9.2M6.6 6.8v4.2M9.4 6.8v4.2" />
    </svg>
  )
}

export function mb(bytes: number): string {
  const n = bytes / 1024 / 1024
  if (n < 0.1) return `${Math.ceil(bytes / 1024)} KB`
  return n >= 1024 ? `${(n / 1024).toLocaleString(locale(), { maximumFractionDigits: 1 })} GB`
    : `${n.toLocaleString(locale(), { maximumFractionDigits: n < 10 ? 1 : 0 })} MB`
}

const left = (seconds: number) => (seconds >= 5400
  ? t(`noch ${Math.round(seconds / 3600)} Std.`, `${Math.round(seconds / 3600)} h left`)
  : t(`noch ${Math.max(1, Math.round(seconds / 60))} Min.`, `${Math.max(1, Math.round(seconds / 60))} min left`))

/** Wie viel liegt darin? Dateien und Charakterkarten zusammen, für die Zahl am Knopf */
export function useTrashCount(stamp: unknown): { count: number; bytes: number; reload: () => void } {
  const [now, setNow] = useState({ count: 0, bytes: 0 })
  const reload = useCallback(() => {
    void Promise.all([api.trash(true).catch(() => ({ count: 0, bytes: 0 })), api.studioDeletedCards().catch(() => [])])
      .then(([files, cards]) => setNow({ count: files.count + cards.length, bytes: files.bytes }))
  }, [])
  useEffect(() => reload(), [reload, stamp])
  return { ...now, reload }
}

export function TrashButton({ open, count, bytes, onClick }: { open: boolean; count: number; bytes: number; onClick: () => void }) {
  const name = t('Papierkorb', 'Trash')
  return (
    <button type="button" className={`btn small ghost trash-btn${open ? ' active' : ''}`} aria-pressed={open} onClick={onClick}
      aria-label={count ? `${name} (${count})` : name}
      title={t('Papierkorb: Gelöschtes bleibt einen Tag lang wiederherstellbar', 'Trash: what you delete can be restored for one day')
        + (bytes ? ` · ${mb(bytes)}` : '')}>
      <TrashIcon />{count > 0 && <span className="trash-count">{count}</span>}
    </button>
  )
}

export function Trash({ kind, folder, stamp, onChanged, onError, onDone }: {
  /** Filter des Verlaufs: 'all' oder eine Art */
  kind: string
  /** Ordner im Verlauf: 'all', '' (nur Verlauf) oder der eines Projekts */
  folder: string
  /** Ändert sich, wenn im Verlauf etwas gelöscht wurde */
  stamp: unknown
  /** Etwas kam zurück oder ist endgültig weg */
  onChanged: () => void
  onDone: (message: string) => void
  onError: (message: string) => void
}) {
  const [items, setItems] = useState<TrashItem[] | null>(null)
  const [shown, setShown] = useState(PAGE)
  const [sure, setSure] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [cards, setCards] = useState(0)
  const load = useCallback(() => api.trash().then((r) => setItems(r.items)).catch((e) => onError(e instanceof Error ? e.message : String(e))), [onError])
  useEffect(() => { void load() }, [load, stamp])

  const list = (items ?? []).filter((i) => (folder === 'all' || i.folder === folder) && (kind === 'all' || i.kind === kind))
  const run = async (work: () => Promise<string>) => {
    setBusy(true)
    setSure(null)
    try {
      onDone(await work())
      await load()
      onChanged()
    } catch (e) {
      onError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }
  const restore = (ids: string[]) => run(async () => {
    const r = await api.trashRestore(ids)
    return r.restored.length === 1 ? t('Zurück im Verlauf.', 'Back in the History.')
      : t(`${r.restored.length} Dateien sind zurück im Verlauf.`, `${r.restored.length} files are back in the History.`)
  })
  const empty = (ids: string[]) => run(async () => {
    const r = await api.trashEmpty(ids)
    const free = mb(list.filter((i) => ids.includes(i.id)).reduce((n, i) => n + i.bytes, 0))
    return r.assets === 1 ? t(`Endgültig gelöscht, ${free} frei.`, `Deleted for good, ${free} freed.`)
      : t(`${r.assets} Dateien endgültig gelöscht, ${free} frei.`, `${r.assets} files deleted for good, ${free} freed.`)
  })
  const size = list.reduce((n, i) => n + i.bytes, 0)

  return (
    <div className="trash">
      <section className="panel trash-head">
        <h3><TrashIcon /> {t('Papierkorb', 'Trash')}
          <span className="muted small">{t('Gelöschtes bleibt einen Tag lang wiederherstellbar, danach ist es weg.',
            'What you delete can be restored for one day, after that it is gone.')}</span></h3>
        {list.length > 0 && (sure === 'all' ? (
          <span className="confirm">
            <span className="muted small">{t(`${list.length} Dateien endgültig löschen (${mb(size)})? Das lässt sich nicht rückgängig machen.`,
              `Delete ${list.length} files for good (${mb(size)})? This cannot be undone.`)}</span>
            <button type="button" className="btn small danger" disabled={busy} onClick={() => empty(list.map((i) => i.id))}>{t('Ja, löschen', 'Yes, delete')}</button>
            <button type="button" className="btn small ghost" onClick={() => setSure(null)}>{t('Abbrechen', 'Cancel')}</button>
          </span>
        ) : (
          <span className="confirm">
            <button type="button" className="btn small ghost" disabled={busy} onClick={() => restore(list.map((i) => i.id))}>↺ {t('Alles wiederherstellen', 'Restore everything')}</button>
            <button type="button" className="btn small ghost danger-text" disabled={busy} onClick={() => setSure('all')}>{t('Papierkorb leeren', 'Empty trash')} ({mb(size)})</button>
          </span>
        ))}
      </section>

      {(kind === 'all' || kind === 'image') && (
        <DeletedCards folder={folder} onError={onError} onCount={setCards} onDone={(text) => { onDone(text); onChanged() }} />
      )}

      {items !== null && !list.length && !cards && (
        <div className="placeholder">{t('Der Papierkorb ist leer.', 'The trash is empty.')}</div>
      )}
      <div className="trash-grid">
        {list.slice(0, shown).map((i) => (
          <figure key={i.id} className="panel trash-item">
            <div className="trash-pic"><Preview i={i} /></div>
            <figcaption>
              <span className="trash-text" title={i.prompt || i.name}>{i.prompt || i.name}</span>
              <span className="muted small">{left(i.expires_at - Date.now() / 1000)} · {mb(i.bytes)}{i.folder ? ` · ${i.folder.split('/').pop()}` : ''}</span>
            </figcaption>
            {sure === i.id ? (
              <div className="trash-acts">
                <button type="button" className="btn small danger" disabled={busy} onClick={() => empty([i.id])}>{t('Ja, löschen', 'Yes, delete')}</button>
                <button type="button" className="btn small ghost" onClick={() => setSure(null)}>{t('Abbrechen', 'Cancel')}</button>
              </div>
            ) : (
              <div className="trash-acts">
                <button type="button" className="btn small" disabled={busy} onClick={() => restore([i.id])}>↺ {t('Wiederherstellen', 'Restore')}</button>
                <button type="button" className="btn small ghost danger-text" disabled={busy} onClick={() => setSure(i.id)}
                  aria-label={t('Endgültig löschen', 'Delete for good')} title={t('Endgültig löschen', 'Delete for good')}><TrashIcon /></button>
              </div>
            )}
          </figure>
        ))}
      </div>
      {list.length > shown && (
        <button type="button" className="btn ghost" onClick={() => setShown((n) => n + PAGE)}>{t(`Mehr zeigen (${list.length - shown})`, `Show more (${list.length - shown})`)}</button>
      )}
    </div>
  )
}

function Preview({ i }: { i: TrashItem }) {
  if (!i.url) return <span className="muted small">{t('Datei fehlt', 'File missing')}</span>
  const ext = i.name.split('.').pop()?.toLowerCase() ?? ''
  if (i.kind === 'video' || ['mp4', 'webm', 'mov', 'm4v'].includes(ext)) {
    return <video src={i.url} muted loop playsInline preload="metadata" onMouseEnter={(e) => { void e.currentTarget.play().catch(() => undefined) }}
      onMouseLeave={(e) => e.currentTarget.pause()} />
  }
  if (i.kind === 'audio' || ['mp3', 'wav', 'flac', 'ogg', 'm4a', 'opus'].includes(ext)) return <audio src={i.url} controls preload="none" />
  if (i.kind === 'image' || ['png', 'jpg', 'jpeg', 'webp', 'gif'].includes(ext)) return <img src={i.url} alt="" loading="lazy" decoding="async" />
  return <span className="muted">{i.kind === 'mesh' ? '3D' : ext.toUpperCase()}</span>
}
