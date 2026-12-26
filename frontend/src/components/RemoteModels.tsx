// Remote-GPU → „Modelle und Speicher“ (seit 1.12.0; Nutzer 25.12.2026: „dort soll ich modelle runterladen können … und wieviel
// speicher da ist und was wiviel belegt“, „auch die modelle mit ssd anzeige da rein“): die Platte des Servers, was darauf wie viel
// belegt, und Modelle laden, die zu seiner Karte passen. Gilt auch, während dieser PC rechnet. Server: remote_models.storage.
import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api, KIND_LABEL, type HardwareInfo, type ModelInfo, type RemoteServer, type RemoteStorage } from '../api'
import type { Downloads } from '../downloads'
import { gatedMissing, licenseLine } from '../flow/ModelNeed'
import { decimal, t } from '../i18n'
import { focusTokenField } from './GatedNotice'
import { fmtDuration, taskText } from './HardwareInfo'
import { LicenseBadge, licenseBlocked } from './LicenseBadge'
import { remoteChanged } from './RemoteGpu'

const gb = (n: number) => (n > 0 && n < 0.05 ? t('unter 0,1 GB', 'under 0.1 GB') : `${decimal(n < 10 ? n.toFixed(1) : String(Math.round(n)))} GB`)
const message = (e: unknown) => (e instanceof Error ? e.message : String(e))
const fileName = (path: string) => path.split('/').pop() ?? path

type List = { models: ModelInfo[]; estimates: HardwareInfo['estimates'] }

export function RemoteModels({ server: s, downloads }: { server: RemoteServer; downloads: Downloads }) {
  const [disk, setDisk] = useState<RemoteStorage | null>(null)
  const [list, setList] = useState<List | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState<string | null>(null)
  const asleep = !!s.power?.asleep && !s.connected
  const load = useCallback(async () => {
    setBusy(true)
    if (asleep) {
      setDisk(null)
      setError(null)
    } else {
      try {
        setDisk(await api.remoteStorage(s.id)) // liest nach, was dort liegt; die Modellliste danach stimmt damit
        setError(null)
      } catch (e) {
        setError(message(e))
      }
    }
    await api.remoteModels(s.id).then(setList).catch(() => { /* der Grund steht schon da */ })
    setBusy(false)
    remoteChanged()
  }, [s.id, asleep])
  useEffect(() => { void load() }, [load, downloads.finished])

  const remove = async (work: () => Promise<{ freed_gb: number; failed?: string[] }>) => {
    setError(null)
    setDone(null)
    try {
      const r = await work()
      setDone([t(`${gb(r.freed_gb)} auf dem Server frei gemacht.`, `Freed ${gb(r.freed_gb)} on the server.`), ...(r.failed ?? [])].join(' '))
      await load()
    } catch (e) {
      setError(message(e))
    }
  }
  return (
    <div className="remote-models-pane">
      {error && <span className="error small" role="alert">{error}</span>}
      {disk ? <Disk disk={disk} server={s} busy={busy} onReload={load} onRemove={remove} />
        : asleep ? <span className="muted small">{t('Der Server läuft gerade nicht. Die Liste zeigt, was beim letzten Mal dort lag; wie voll die Platte ist, steht hier wieder, sobald er läuft.',
          'The server is not running right now. The list shows what was there last time; how full the disk is appears here again as soon as it runs.')}</span>
        : !error && <span className="muted small">{t('Lese den Speicher des Servers …', 'Reading the server’s storage …')}</span>}
      {done && <span className="small" role="status">{done}</span>}
      {error && !busy && <button type="button" className="btn small remote-add" onClick={load}>{t('Noch einmal versuchen', 'Try again')}</button>}
      {list && <Loader list={list} server={s} free={disk?.free_gb ?? s.disk_free_gb} downloads={downloads} onError={setError} />}
    </div>
  )
}

// --------------------------------------------------------------------------------------------------------- Speicher

/** Balken der ganzen Platte, darunter was wie viel belegt, das Größte zuerst */
function Disk({ disk, server, busy, onReload, onRemove }: {
  disk: RemoteStorage
  server: RemoteServer
  busy: boolean
  onReload: () => void
  onRemove: (work: () => Promise<{ freed_gb: number; failed?: string[] }>) => Promise<void>
}) {
  const [ask, setAsk] = useState<string | null>(null)
  const total = disk.total_gb || 1
  const parts: [string, string, number][] = [
    ['rs-models', t('Modelle', 'Models'), disk.models_gb],
    ['rs-program', t('ComfyUI und PyTorch von NVAI-open', 'NVAI-open’s ComfyUI and PyTorch'), disk.program_gb],
    ['rs-rest', t('Übriges auf dem Server', 'Everything else on the server'), disk.rest_gb],
  ]
  const row = (key: string, name: ReactNode, note: string, size: number, remove?: () => Promise<{ freed_gb: number; failed?: string[] }>) => (
    <li key={key} className="rs-row">
      <span className="rs-name">{name}{note && <span className="muted small"> {note}</span>}</span>
      <span className="rs-share" aria-hidden><i style={{ width: `${Math.max(1, size / total * 100)}%` }} /></span>
      <span className="rs-size">{gb(size)}</span>
      {ask === key && remove ? (
        <span className="rs-ask small">
          {t('Vom Server löschen?', 'Delete from the server?')}
          <button type="button" className="btn small danger" onClick={() => { setAsk(null); void onRemove(remove) }}>{t('Löschen', 'Delete')}</button>
          <button type="button" className="btn small ghost" onClick={() => setAsk(null)}>{t('Nein', 'No')}</button>
        </span>
      ) : <span>{remove && <button type="button" className="btn small ghost" onClick={() => setAsk(key)}>{t('Löschen …', 'Delete …')}</button>}</span>}
    </li>
  )
  const sum = (list: { gb: number }[]) => list.reduce((n, x) => n + x.gb, 0)
  return (
    <div className="remote-disk">
      <div className="remote-card-head">
        <b>{t(`${gb(disk.free_gb)} frei von ${gb(disk.total_gb)}`, `${gb(disk.free_gb)} free of ${gb(disk.total_gb)}`)}</b>
        <button type="button" className="btn small ghost" disabled={busy} onClick={onReload}>{busy ? t('Lese …', 'Reading …') : t('Neu lesen', 'Read again')}</button>
      </div>
      <div className="rs-bar" role="img" aria-label={[...parts.map(([, name, n]) => `${name}: ${gb(n)}`), t(`frei: ${gb(disk.free_gb)}`, `free: ${gb(disk.free_gb)}`)].join(', ')}>
        {parts.map(([id, name, n]) => n > 0 && <i key={id} className={id} style={{ width: `${n / total * 100}%` }} title={`${name}: ${gb(n)}`} />)}
      </div>
      <div className="rs-legend small">
        {parts.map(([id, name, n]) => <span key={id}><i className={id} aria-hidden />{name} <b>{gb(n)}</b></span>)}
        <span><i className="rs-free" aria-hidden />{t('frei', 'free')} <b>{gb(disk.free_gb)}</b></span>
      </div>

      {disk.models.length > 0 ? (
        <ul className="rs-list">
          {disk.models.map((m) => row(m.id, m.name, [KIND_LABEL[m.kind], m.shared_gb > 0 ? t(`dazu ${gb(m.shared_gb)} gemeinsam mit anderen`, `plus ${gb(m.shared_gb)} shared with others`) : ''].filter(Boolean).join(' · '), m.gb,
            () => api.deleteRemoteModel(server.id, m.id)))}
        </ul>
      ) : <span className="muted small">{t('Noch liegt kein fertiges Modell auf dem Server.', 'There is no complete model on the server yet.')}</span>}
      {disk.shared.length > 0 && (
        <details>
          <summary className="small">{t(`Gemeinsam genutzte Dateien: ${gb(sum(disk.shared))}`, `Shared files: ${gb(sum(disk.shared))}`)}</summary>
          <ul className="rs-list">{disk.shared.map((f) => row(f.path, fileName(f.path), t(`für ${f.used_by.join(', ')}`, `for ${f.used_by.join(', ')}`), f.gb))}</ul>
        </details>
      )}
      {disk.loose.length > 0 && (
        <details>
          <summary className="small">{t(`Ohne fertiges Modell: ${gb(sum(disk.loose))}`, `Without a complete model: ${gb(sum(disk.loose))}`)}</summary>
          <p className="muted small">{t('Abgebrochene Downloads und Dateien, die kein Modell aus der Liste braucht. Laden setzt Angefangenes fort.',
            'Cancelled downloads and files that no model of the list needs. Downloading continues what was started.')}</p>
          <ul className="rs-list">
            {disk.loose.map((f) => row(f.path, fileName(f.path), [f.loading ? t('wird gerade geladen', 'downloading right now') : f.partial ? t('angefangen', 'started') : '',
              f.used_by.length ? t(`gehört zu ${f.used_by.join(', ')}`, `belongs to ${f.used_by.join(', ')}`) : ''].filter(Boolean).join(' · '), f.gb,
              f.loading ? undefined : () => api.deleteRemoteFiles(server.id, [f.path])))}
          </ul>
        </details>
      )}
    </div>
  )
}

// ----------------------------------------------------------------------------------------------------------- Laden

type Filter = 'rec' | 'video' | 'image' | 'audio' | 'lora' | 'more'
const FILTERS: [Filter, string][] = [
  ['rec', t('Empfohlen', 'Recommended')], ['video', t('Video', 'Video')], ['image', t('Bild', 'Image')], ['audio', t('Ton', 'Sound')],
  ['lora', 'LoRA'], ['more', t('Weitere', 'More')],
]
// Zwecke wie catalog.PREFERRED: je einer das Modell, das NVAI-open auf dieser Karte von selbst nähme
const PURPOSES: [string, string][] = [
  ['video', t('Videos', 'Videos')], ['speaking', t('Jemand spricht eine Aufnahme', 'Someone speaks a recording')],
  ['start_images', t('Startbilder', 'Start images')], ['image', t('Bilder mit Schrift und Details', 'Images with lettering and details')],
  ['photo', t('Fotos restaurieren', 'Restoring photos')], ['music', t('Musik', 'Music')], ['sfx', t('Geräusche', 'Sound effects')],
]

function Loader({ list, server, free, downloads, onError }: {
  list: List
  server: RemoteServer
  free: number
  downloads: Downloads
  onError: (text: string) => void
}) {
  const [filter, setFilter] = useState<Filter>('rec')
  const [query, setQuery] = useState('')
  const best = useMemo(() => {
    const out = new Map<string, { m: ModelInfo; what: string[] }>()
    for (const [id, label] of PURPOSES) {
      const m = list.models.filter((x) => x.auto_for?.includes(id) && x.usable !== false && !licenseBlocked(x))
        .sort((a, b) => (a.rank?.[id] ?? 1e6) - (b.rank?.[id] ?? 1e6))[0]
      if (m) out.set(m.id, { m, what: [...(out.get(m.id)?.what ?? []), label] })
    }
    return [...out.values()]
  }, [list])
  const words = query.trim().toLowerCase().split(/\s+/).filter(Boolean)
  const shown: { m: ModelInfo; what: string[] }[] = words.length
    ? list.models.filter((m) => words.every((w) => `${m.name} ${m.best_for} ${KIND_LABEL[m.kind]} ${m.family}`.toLowerCase().includes(w))).map((m) => ({ m, what: [] }))
    : filter === 'rec' ? best
      : list.models.filter((m) => (filter === 'more' ? !['video', 'image', 'audio', 'lora'].includes(m.kind) : m.kind === filter))
        // empfohlene zuerst, Fassungen für andere Karten (mit Hinweis) zuletzt
        .sort((a, b) => Number(b.recommended) - Number(a.recommended) || Number(!!a.gpu_note) - Number(!!b.gpu_note)).map((m) => ({ m, what: [] }))
  return (
    <div className="remote-loader">
      <div className="remote-loader-head">
        <b>{t('Modelle auf den Server laden', 'Download models to the server')}</b>
        <input className="model-search" type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder={t('Alle durchsuchen …', 'Search all …')} />
      </div>
      {!words.length && (
        <div className="filters" role="group" aria-label={t('Art des Modells', 'Kind of model')}>
          {FILTERS.map(([id, label]) => (
            <button key={id} type="button" aria-pressed={filter === id} className={filter === id ? 'tab active' : 'tab'} onClick={() => setFilter(id)}>{label}</button>
          ))}
        </div>
      )}
      {filter === 'rec' && !words.length && (
        <span className="muted small">{t(`Was auf der Karte des Servers (${server.name}) je Aufgabe am besten passt. Er lädt selbst, deine Internetleitung bleibt frei.`,
          `What fits the server’s card (${server.name}) best for each task. The server downloads by itself; your own connection stays free.`)}</span>
      )}
      <ul className="rl-list">
        {shown.map(({ m, what }) => (
          <ModelRow key={m.id} m={m} what={what} time={list.estimates[m.id]} server={server} free={free} downloads={downloads} onError={onError} />
        ))}
      </ul>
      {!shown.length && <span className="muted small">{t('Nichts gefunden.', 'Nothing found.')}</span>}
    </div>
  )
}

function ModelRow({ m, what, time, server, free, downloads, onError }: {
  m: ModelInfo
  what: string[]
  time?: HardwareInfo['estimates'][string]
  server: RemoteServer
  free: number
  downloads: Downloads
  onError: (text: string) => void
}) {
  const [busy, setBusy] = useState(false)
  const dl = downloads.all.find((d) => d.model === m.id && d.server === server.id)
  const need = Math.max(0, m.size_gb - (m.disk_gb || 0))
  const full = !m.installed && need > free - 1
  const gated = gatedMissing(m)
  const pct = dl ? Math.round(dl.progress * 100) : 0
  const start = async () => {
    setBusy(true)
    await downloads.start(m.id, false, server.id).catch((e) => onError(message(e)))
    setBusy(false)
  }
  return (
    <li className="rl-row">
      <div className="rl-text">
        <span>
          {what.length > 0 && <b className="rl-what">{what.join(', ')}: </b>}{m.name}
          {m.recommended && what.length === 0 && <span className="badge rec">{t('empfohlen', 'recommended')}</span>}
          <LicenseBadge model={m} />
          {m.usable === false && <span className="badge">{t('rechnet dort nicht', 'does not compute there')}</span>}
        </span>
        <span className="muted small">
          {[m.uploaded ? t('eigene Datei, geht von diesem PC auf den Server', 'own file, goes from this PC to the server') : `${gb(m.size_gb)} · ${licenseLine(m)}`,
            time ? `${fmtDuration(time.seconds)} ${taskText(time.task)}` : ''].filter(Boolean).join(' · ')}
        </span>
        {m.gpu_note && !m.installed && <span className="small rl-note" title={m.gpu_note}>⚠ {m.gpu_note}</span>}
        {gated && !dl && (
          <span className="small">
            {t('Vorher die Lizenz annehmen: ', 'Accept the license first: ')}
            {(m.gated_repos ?? []).map((r) => <a key={r} href={`https://huggingface.co/${r}`} target="_blank" rel="noreferrer">{r} ↗ </a>)}
            <button type="button" className="link-btn small" onClick={focusTokenField}>{t('Token eintragen', 'Enter the token')}</button>
          </span>
        )}
        {full && !dl && <span className="warn-text small">{t(`Zu groß: Auf dem Server sind nur ${gb(free)} frei.`, `Too large: only ${gb(free)} are free on the server.`)}</span>}
        {dl && (
          <span className="rl-progress small">
            <span className="progress"><span className="bar" style={{ width: `${dl.status === 'queued' ? 0 : pct}%` }} /></span>
            <span className="muted">{dl.status === 'queued' ? t('wartet', 'waiting') : `${pct} %${dl.stage ? ` · ${dl.stage}` : ''}`}</span>
          </span>
        )}
      </div>
      {dl ? <button type="button" className="btn small ghost" onClick={() => downloads.cancel(m.id, server.id)}>{t('Abbrechen', 'Cancel')}</button>
        : m.installed ? <span className="rl-there small">{t('auf dem Server ✓', 'on the server ✓')}</span>
          : (
            <button type="button" className="btn small primary" disabled={busy || gated || full || m.usable === false} onClick={start}>
              {m.partially_installed ? t('Fortsetzen', 'Resume') : m.uploaded ? t('Hochladen', 'Upload') : t('Laden', 'Download')}
            </button>
          )}
    </li>
  )
}
