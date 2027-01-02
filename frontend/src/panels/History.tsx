import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, type Asset, type AssetFolder, type Job, type ModelInfo, type ServerEvent } from '../api'
import { AssetView } from '../components/AssetView'
import { KernelNote, kernelsOf } from '../components/ownKernels'
import { CompareButton, CompareStage, comparableMedia, compareItems } from '../components/CompareStage'
import { FolderIcon } from '../components/FolderIcon'
import { OutputBadge, badgeOf, useOutputBadges } from '../components/LicenseBadge'
import { againLabel } from '../flow/JobDock'
import { stagedDraft } from '../flow/generate/plan'
import { jobKindLabel } from '../flow/jobKinds'
import { resumeJob } from '../flow/jobs'
import { ErrorText } from '../components/ErrorText'
import { Trash, TrashButton, mb, useTrashCount } from '../components/Trash'
import { locale, t } from '../i18n'

interface Props {
  event: ServerEvent | null
}

const KIND_FILTERS = [
  { id: 'all', label: t('Alle', 'All') },
  { id: 'image', label: t('Bild', 'Image') },
  { id: 'audio', label: t('Audio', 'Audio') },
  { id: 'video', label: t('Video', 'Video') },
  { id: 'mesh', label: '3D' },
]

/** Zustand eines Auftrags als Text (die Marke zeigte sonst „done“, „queued“ auch auf Deutsch) */
const STATUS_TEXT: Record<string, () => string> = {
  queued: () => t('wartet', 'queued'),
  running: () => t('läuft', 'running'),
  done: () => t('fertig', 'done'),
  error: () => t('Fehler', 'error'),
  cancelled: () => t('abgebrochen', 'cancelled'),
}
const filterLabel = (id: string) => KIND_FILTERS.find((f) => f.id === id)?.label ?? id

/** Einträge je Seite im Verlauf. */
const PAGE = 50

export function HistoryPanel({ event }: Props) {
  const [jobs, setJobs] = useState<Job[]>([])
  const [assets, setAssets] = useState<Record<string, Asset[]>>({})
  // Zwischenspeicher der geholten Dateien je Auftrag (load liest ihn, ohne neu zu entstehen).
  const assetsRef = useRef<Record<string, Asset[]>>({})
  const [selected, setSelected] = useState<Asset | null>(null)
  const [filter, setFilter] = useState('all')
  const [listed, setListed] = useState('all')  // mit welchem Filter der Server die Liste geliefert hat
  // Ordner (seit 0.5.15, Nutzer 27.10.2026: „dann soll Verlauf auch die Unterordner von Studio miteinbeziehen“):
  // 'all' = alles samt Projektordnern (Vorgabe), '' = nur der allgemeine Verlauf, sonst ein Projektordner
  const [folder, setFolder] = useState('all')
  const [folders, setFolders] = useState<AssetFolder[]>([])
  const [confirmJob, setConfirmJob] = useState<string | null>(null)
  const [confirmClear, setConfirmClear] = useState(false)
  // Papierkorb (seit 1.15.0) statt der Liste; stamp zählt jedes Löschen und Zurückholen
  const [trashOpen, setTrashOpen] = useState(false)
  const [stamp, setStamp] = useState(0)
  const trash = useTrashCount(stamp)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  // Modelle, deren Ergebnisse nicht veröffentlicht werden dürfen (output_badge): Marke an jeder Datei
  const badges = useOutputBadges()
  // Aufgeklappte Prompts (Job-IDs): lange Video-Prompts passen nicht in eine Zeile.
  const [openPrompts, setOpenPrompts] = useState<Set<string>>(() => new Set())
  // Vergleich über Aufträge hinweg (seit 1.9.15): anderer Seed, andere Einstellung, anderes Modell
  const [versus, setVersus] = useState<Asset[]>([])
  const [versusOpen, setVersusOpen] = useState(false)
  const inVersus = (a: Asset) => versus.some((x) => x.id === a.id)
  const toggleVersus = (a: Asset) => setVersus((list) => (list.some((x) => x.id === a.id) ? list.filter((x) => x.id !== a.id) : [...list, a]))
  const versusTitle = (a: Asset) => (inVersus(a) ? t('Aus dem Vergleich nehmen', 'Take out of the comparison')
    : t('Zum Vergleich vormerken, auch aus verschiedenen Einträgen', 'Mark for comparison, also across entries'))
  const togglePrompt = (id: string) => {
    // Beim Markieren von Text nicht zuklappen.
    if (window.getSelection()?.toString()) return
    setOpenPrompts((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  // Nutzerwunsch 25.10.2026: in 50er-Schritten laden, darunter „Weitere 50 laden“ (vorher fest die letzten
  // 80 Aufträge samt Downloads; nach vielen Aufträgen an einem Tag fehlten die vom Vortag).
  const [limit, setLimit] = useState(PAGE)
  const [hasMore, setHasMore] = useState(false)
  const [loadingMore, setLoadingMore] = useState(false)
  const [ready, setReady] = useState(false)  // vor der ersten Antwort „lädt“ statt „Noch nichts generiert“

  const ask = useRef(0)  // seit 1.8.2: nur die Antwort auf die letzte Anfrage zählt (wie Bin.load)
  const load = useCallback(async () => {
    const my = ++ask.current
    // Ohne Downloads und ohne die Aufträge des LoRA-Bereichs (Training, Probebilder): die haben kein Material im Verlauf
    // Ton-Forensik ebenso ohne Material (Export, Video-Export und Lagebild legen eins an und bleiben sichtbar)
    const js = await api.jobs(limit + 1, 0, 'download,lora_train,lora_test,lora_dataset,lora_setup,audio_prepare,audio_dsp,audio_ai,audio_setup,'
      + 'audio_learn,audio_scan,audio_spectro,audio_hash,audio_transcribe,audio_mix,audio_vad,audio_align,audio_package,'
      + 'audio_vdr_import,audio_vdr_verify',
      // Der Server filtert (seit 1.9.16): Vorher war es nur die geladene Seite, „Audio“ blieb leer, obwohl weiter hinten welche standen
      folder === 'all' ? undefined : folder, filter === 'all' ? undefined : filter)
    if (my !== ask.current) return  // inzwischen anderer Ordner, anderer Filter oder mehr Einträge angefragt
    api.assetFolders().then((f) => my === ask.current && setFolders(f)).catch(() => {})
    setHasMore(js.length > limit)
    const list = js.slice(0, limit)
    setJobs(list)
    setListed(filter)
    setReady(true)
    // Dateien nur für Einträge holen, die neu sind oder sich geändert haben (beim Weiterblättern sonst
    // jedes Mal für alle bis zu einige hundert Anfragen).
    const done = list.filter((j) => j.status === 'done' && j.asset_ids.length)
    const missing = done.filter((j) => assetsRef.current[j.id]?.length !== j.asset_ids.length)
    const pairs = await Promise.all(missing.map(async (j) => [j.id, await api.jobAssets(j.id)] as const))
    if (my !== ask.current) return
    const next: Record<string, Asset[]> = {}
    for (const j of done) next[j.id] = assetsRef.current[j.id] ?? []
    for (const [id, list] of pairs) next[id] = list
    assetsRef.current = next
    setAssets(next)
  }, [limit, folder, filter])

  const refresh = useCallback(() => load().then(() => setLoadError(null)).catch((e) => {
    setReady(true)
    setLoadError(e instanceof Error ? e.message : String(e))
  }).finally(() => setLoadingMore(false)), [load])
  useEffect(() => { refresh() }, [refresh])

  // Vorschau mit Esc schließen, wie die große Ansicht unter „Generieren“ (seit 1.9.15)
  useEffect(() => {
    if (!selected) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setSelected(null)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [selected])

  const loadMore = () => {
    setLoadingMore(true)
    if (loadError) refresh()  // die Seite kam nicht an: dieselbe noch einmal
    else setLimit((n) => n + PAGE)
  }

  useEffect(() => {
    if (event && ['job.done', 'job.error', 'job.cancelled'].includes(event.type)) refresh()
  }, [event]) // eslint-disable-line react-hooks/exhaustive-deps

  const removeJob = async (job: Job) => {
    setConfirmJob(null)
    setBusy(true)
    setError(null)
    try {
      const res = await api.deleteJob(job.id)
      setMessage(
        t(
          res.assets ? `Eintrag im Papierkorb: ${res.assets} Datei(en), ${mb(res.trash_mb * 1048576)}, einen Tag lang wiederherstellbar.` : 'Eintrag gelöscht.',
          res.assets ? `Entry in the trash: ${res.assets} file(s), ${mb(res.trash_mb * 1048576)}, can be restored for one day.` : 'Entry deleted.',
        ),
      )
      setStamp((n) => n + 1)
      await load()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  // Video hochskalieren (seit 0.5.23): RelayVSR verdoppelt Breite und Höhe; nur mit geladenem Modell und bis
  // 1920 × 1088 (daraus wird 4K). Das Ergebnis legt der Server neben das Original (Projektordner bleibt).
  const [upscaler, setUpscaler] = useState<ModelInfo | null>(null)
  useEffect(() => {
    api.models('video_upscale').then((ms) => setUpscaler(ms.find((m) => m.runnable) ?? null)).catch(() => undefined)
  }, [])
  const canUpscale = (a: Asset) => {
    const w = Number(a.meta?.width) || 0
    const h = Number(a.meta?.height) || 0
    return a.kind === 'video' && !!upscaler && !(w && h && w * h > 1920 * 1088)
  }
  const upscale = async (asset: Asset) => {
    setError(null)
    try {
      await api.upscaleVideo({ asset_id: asset.id })
      setMessage(t('Hochskalieren läuft: Das Ergebnis erscheint gleich oben im Verlauf, im selben Ordner wie das '
          + 'Original (5 s in 1080p brauchen rund 2 Minuten).',
        'Upscaling is running: the result shows up at the top of the History, in the same folder as the original '
          + '(5 s at 1080p take about 2 minutes).'))
      await load()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  // Einen Entwurf fertig rechnen (seit 1.10.0, ab seiner ersten Stufe) oder einen MiniMax-Clip aus „Bestes Bild“ finalisieren
  // (seit 1.9.15: nur der zweite Durchgang neu, mit den vollen Stufen)
  const canFinalize = (a: Asset) => !!stagedDraft(a) || (a.kind === 'video' && !!a.meta?.latent
    && (a.meta?.refine as { way?: string } | undefined)?.way !== 'full')
  const finalize = async (asset: Asset) => {
    setError(null)
    try {
      await api.finalizeVideo({ asset_id: asset.id })
      setMessage(stagedDraft(asset) ? t('Der Entwurf wird fertig gerechnet: Der Clip erscheint oben im Verlauf, im selben Ordner. '
          + 'Der Entwurf bleibt.',
        'The draft is being finished: the clip shows up at the top of the History, in the same folder. The draft stays.') : t('Finalisieren läuft: Das Ergebnis erscheint oben im Verlauf, im selben Ordner wie der Clip (5 s rund '
          + '4 Minuten auf einer RTX 5060 Ti). Der Clip bleibt.',
        'Finalizing is running: the result shows up at the top of the History, in the same folder as the clip (5 s take '
          + 'about 4 minutes on an RTX 5060 Ti). The clip stays.'))
      await load()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  const removeAsset = async (asset: Asset) => {
    setBusy(true)
    setError(null)
    try {
      const res = await api.deleteAsset(asset.id)
      setMessage(
        t(`Datei im Papierkorb (${mb(res.trash_mb * 1048576)}), einen Tag lang wiederherstellbar.`,
          `File in the trash (${mb(res.trash_mb * 1048576)}), can be restored for one day.`),
      )
      setStamp((n) => n + 1)
      setSelected(null)
      setVersus((list) => list.filter((x) => x.id !== asset.id))
      await load()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  const clearAll = async () => {
    setConfirmClear(false)
    setBusy(true)
    setError(null)
    try {
      const res = await api.clearHistory(filter === 'all' ? undefined : filter)
      setMessage(
        t(
          `Verlauf geleert: ${res.jobs} Einträge, ${res.assets} Dateien. Sie liegen noch einen Tag im Papierkorb (${mb(res.trash_mb * 1048576)}).`,
          `History cleared: ${res.jobs} entries, ${res.assets} files. They stay in the trash for one day (${mb(res.trash_mb * 1048576)}).`,
        ),
      )
      setStamp((n) => n + 1)
      await load()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  const shown = useMemo(() => {
    if (filter === 'all' || listed === filter) return jobs
    // bis die Antwort da ist: aus der alten Liste, was passt
    return jobs.filter((j) =>
      (assets[j.id] ?? []).some((a) => {
        if (a.kind !== filter) return false
        // Das Freistell-Bild eines 3D-Jobs soll den Bild-Filter nicht füllen.
        if (filter === 'image' && a.meta?.cutout_for) return false
        return true
      }),
    )
  }, [jobs, assets, filter, listed])

  return (
    <div className="history">
      <div className="model-toolbar">
        <div className="filters">
          {KIND_FILTERS.map((f) => (
            <button
              key={f.id}
              className={filter === f.id ? 'tab active' : 'tab'}
              onClick={() => {
                setFilter(f.id)
                setLimit(PAGE)
                setConfirmClear(false)
              }}
            >
              {f.label}
            </button>
          ))}
          {folders.length > 0 && (
            <select className="history-folder" value={folder} onChange={(e) => setFolder(e.target.value)}
              title={t('Ordner: alles, nur der allgemeine Verlauf oder der Ordner eines Studio-Projekts',
                'Folder: everything, only the general history or the folder of a Studio project')}>
              <option value="all">{t('Alle Ordner', 'All folders')}</option>
              <option value="">{t('Nur Verlauf (ohne Studio)', 'History only (no Studio)')}</option>
              {folders.map((f) => (
                <option key={f.path} value={f.path}>{t('Studio', 'Studio')}: {f.name}</option>
              ))}
            </select>
          )}
        </div>

        <span className="hist-tools">
        {jobs.length > 0 && !trashOpen && (folder === 'all' || folder === '') &&
          (confirmClear ? (
            <span className="confirm">
              <span className="muted small">
                {/* Ohne Zahl: Geladen ist nur eine Seite, gelöscht wird alles dieser Art (die API nennt keine Gesamtzahl) */}
                {filter === 'all'
                  ? t('Alle Einträge samt Dateien löschen?', 'Delete all entries including their files?')
                  : t(`Alle Einträge der Art „${filterLabel(filter)}“ samt Dateien löschen?`,
                    `Delete all “${filterLabel(filter)}” entries including their files?`)}
                {' '}{t('Sie liegen danach noch einen Tag im Papierkorb.', 'They stay in the trash for one day.')}
                {folders.length > 0 && t(' Projektordner des Studios und was ein Projekt nutzt, bleiben.',
                  ' Studio project folders and anything a project uses stay.')}
              </span>
              <button className="btn small danger" onClick={clearAll} disabled={busy}>
                {t('Ja, löschen', 'Yes, delete')}
              </button>
              <button className="btn small ghost" onClick={() => setConfirmClear(false)}>
                {t('Abbrechen', 'Cancel')}
              </button>
            </span>
          ) : (
            <button
              className="btn small ghost danger-text"
              onClick={() => setConfirmClear(true)}
              disabled={busy || shown.length === 0}
            >
              {filter === 'all'
                ? t('Verlauf leeren', 'Clear history')
                : t(`„${filterLabel(filter)}“ leeren`, `Clear ${filterLabel(filter)} entries`)}
            </button>
          ))}
          <TrashButton open={trashOpen} count={trash.count} bytes={trash.bytes}
            onClick={() => { setTrashOpen((v) => !v); setConfirmClear(false); setMessage(null) }} />
        </span>
      </div>

      {(error || loadError) && <div className="error">{error || loadError}</div>}
      {message && <div className="notice">{message}</div>}

      {trashOpen && (
        <Trash kind={filter} folder={folder} stamp={stamp} onError={setError} onChanged={() => { setStamp((n) => n + 1); refresh() }}
          onDone={(text) => { setError(null); setMessage(text) }} />
      )}

      {!trashOpen && !jobs.length && (
        <div className="placeholder">{!ready ? t('lädt …', 'loading …')
          : filter === 'all' && folder === 'all' ? t('Noch nichts generiert.', 'Nothing generated yet.')
            : t('Hier ist nichts davon.', 'Nothing of this kind here.')}</div>
      )}

      {!trashOpen && shown.map((job) => {
        const list = assets[job.id] ?? []
        const inFolder = list.find((a) => a.folder)?.folder
        // Bild→3D-Jobs haben keinen eigenen Prompt; sie erben den des Quellbilds.
        // Hochskalieren (seit 0.5.23) hat keinen eigenen Prompt: Kennung davor, dann der Prompt des Quellvideos.
        const upscaled = job.kind === 'video_upscale' ? t('Hochskaliert ×2: ', 'Upscaled ×2: ') : ''
        const prompt = upscaled + (
          String(job.params.prompt ?? '') ||
          list.find((a) => a.prompt && !a.prompt.startsWith('Freistellung'))?.prompt ||
          (job.kind === 'img23d' ? t('Bild → 3D', 'Image → 3D') : ''))
        return (
          <article key={job.id} className="panel run">
            <header className="run-head">
              <span className={`badge ${job.status}`}>{STATUS_TEXT[job.status]?.() ?? job.status}</span>
              {/* Seit 1.6.0: abgebrochen oder fehlgeschlagen -> fortsetzen (Zwischenstand) oder neu starten */}
              {againLabel(job) && (
                <button className="btn small" disabled={busy}
                  title={job.resume?.stages?.length
                    ? t('Rechnet nach der letzten gesicherten Stufe weiter, mit denselben Einstellungen und demselben Seed.',
                      'Continues after the last saved stage, with the same settings and the same seed.')
                    : t('Startet denselben Auftrag noch einmal: gleicher Prompt, gleicher Seed, gleiche Einstellungen.',
                      'Runs the same job again: same prompt, same seed, same settings.')}
                  onClick={() => {
                    setError(null)
                    resumeJob(job.id).then(() => load()).catch((e) => setError(e instanceof Error ? e.message : String(e)))
                  }}>
                  ↻ {againLabel(job)}
                </button>
              )}
              {prompt ? (
                <span
                  className={openPrompts.has(job.id) ? 'prompt open' : 'prompt'}
                  role="button"
                  tabIndex={0}
                  aria-expanded={openPrompts.has(job.id)}
                  title={openPrompts.has(job.id)
                    ? t('Klicken zum Zuklappen', 'Click to collapse')
                    : t('Klicken für den ganzen Prompt', 'Click for the whole prompt')}
                  onClick={() => togglePrompt(job.id)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault()
                      togglePrompt(job.id)
                    }
                  }}
                >
                  {prompt}
                </span>
              ) : (
                <span className="prompt"><em>{jobKindLabel(job.kind)}</em></span>
              )}
              {inFolder && (
                <span className="history-folder-tag" title={t(`Im Ordner ${inFolder}`, `In the folder ${inFolder}`)}>
                  <FolderIcon size={12} /> {inFolder.split('/').pop()}
                </span>
              )}
              <CompareButton assets={list} title={prompt || undefined} />
              <span className="muted small">
                {new Date(job.created_at * 1000).toLocaleString(locale())}
              </span>
              {confirmJob === job.id ? (
                <span className="confirm">
                  <button className="btn small danger" onClick={() => removeJob(job)} disabled={busy}>
                    {t('Löschen', 'Delete')}
                  </button>
                  <button className="btn small ghost" onClick={() => setConfirmJob(null)}>
                    {t('Abbrechen', 'Cancel')}
                  </button>
                </span>
              ) : (
                <button
                  className="icon-btn"
                  title={t('Diesen Eintrag samt Dateien löschen', 'Delete this entry including its files')}
                  onClick={() => setConfirmJob(job.id)}
                  disabled={busy}
                >
                  ×
                </button>
              )}
            </header>

            {job.error && <div className="error"><ErrorText text={job.error} /></div>}

            {/* Jedes Asset nach seinem eigenen Typ darstellen. Ein Job kann
                gemischt sein: Bild→3D liefert das freigestellte Quellbild UND
                das Mesh. Über den Typ des ersten Assets zu entscheiden, würde
                das Mesh als <img> rendern. */}
            {list.length > 0 && (
              <div className="asset-mix">
                {list.map((a) =>
                  a.missing ? (
                    <div key={a.id} className="card hist-gone">
                      <button className="icon-btn" title={t('Eintrag entfernen', 'Remove entry')} aria-label={t('Eintrag entfernen', 'Remove entry')}
                        onClick={() => removeAsset(a)} disabled={busy}>×</button>
                      <b>{t('Datei fehlt', 'File missing')}</b>
                      <span className="muted small">{a.filename}</span>
                    </div>
                  ) : a.kind === 'image' || a.kind === 'upload' ? (
                    <div key={a.id} className="hist-cell">
                      <button
                        className="card as-button"
                        onClick={() => setSelected(a)}
                        title={a.prompt}
                      >
                        <img src={a.url} alt="" loading="lazy" />
                        <OutputBadge model={badgeOf(badges, a)} />
                      </button>
                      {comparableMedia(a) && (
                        <button type="button" className={`hist-cmp${inVersus(a) ? ' on' : ''}`} aria-pressed={inVersus(a)} title={versusTitle(a)}
                          aria-label={versusTitle(a)} onClick={() => toggleVersus(a)}>⇄</button>
                      )}
                    </div>
                  ) : (
                    <div key={a.id} className="card result wide">
                      <AssetView asset={a} compact />
                      <div className="muted small pad row-between">
                        <span>
                          <OutputBadge model={badgeOf(badges, a)} />{' '}
                          {a.model_id}
                          {a.meta.seed != null && ` · seed ${a.meta.seed}`} ·{' '}
                          {kernelsOf(a.meta) && <><KernelNote kernels={kernelsOf(a.meta)} /> ·{' '}</>}
                          <a href={a.url} download>
                            {t('Download', 'Download')}
                          </a>
                          {comparableMedia(a) && (
                            <>
                              {' · '}
                              <button className="link-btn" aria-pressed={inVersus(a)} onClick={() => toggleVersus(a)} title={versusTitle(a)}>
                                {inVersus(a) ? t('✓ im Vergleich', '✓ in comparison') : t('⇄ Vormerken', '⇄ Mark')}
                              </button>
                            </>
                          )}
                          {canFinalize(a) && (
                            <>
                              {' · '}
                              <button
                                className="link-btn"
                                onClick={() => finalize(a)}
                                disabled={busy}
                                title={stagedDraft(a) ? t('Rechnet genau diesen Clip in voller Größe fertig: gleiche Bewegung, gleicher Ton, scharfes Bild',
                                  'Finishes exactly this clip at full size: same motion, same sound, sharp picture') : t('Zweiter Durchgang noch einmal mit den vollen Stufen von NVIDIAs Refiner: feinere Haut, Haare und Stoffe; Lippen, Augen und Ton bleiben',
                                  'The second pass again with the full steps of NVIDIA’s refiner: finer skin, hair and fabric; lips, eyes and sound stay')}
                              >
                                {stagedDraft(a) ? t('⇧ Final', '⇧ Final') : t('Finalisieren', 'Finalize')}
                              </button>
                            </>
                          )}
                          {canUpscale(a) && (
                            <>
                              {' · '}
                              <button
                                className="link-btn"
                                onClick={() => upscale(a)}
                                disabled={busy}
                                title={t('Mit RelayVSR auf doppelte Breite und Höhe bringen; Ton und Bildrate bleiben',
                                  'Double the width and height with RelayVSR; sound and frame rate stay')}
                              >
                                {t('Hochskalieren ×2', 'Upscale ×2')}
                              </button>
                            </>
                          )}
                        </span>
                        <button
                          className="icon-btn"
                          title={t('Nur diese Datei löschen', 'Delete only this file')}
                          onClick={() => removeAsset(a)}
                          disabled={busy}
                        >
                          ×
                        </button>
                      </div>
                    </div>
                  ),
                )}
              </div>
            )}
          </article>
        )
      })}

      {hasMore && !trashOpen && (
        <div className="history-more">
          <button className="btn" onClick={loadMore} disabled={loadingMore}>
            {loadingMore ? t('lädt …', 'loading …') : t(`Weitere ${PAGE} laden`, `Load ${PAGE} more`)}
          </button>
          <span className="muted small">
            {t(`${jobs.length} Einträge geladen`, `${jobs.length} entries loaded`)}
          </span>
        </div>
      )}

      {versus.length > 0 && (
        <div className="hist-versus" role="status">
          <span>
            <b>{t('Vergleich', 'Comparison')}: {versus.length}</b>{' '}
            <span className="muted small">
              {versus.length < 2 ? t('noch eine Fassung vormerken (⇄)', 'mark one more version (⇄)')
                : new Set(versus.map(comparableMedia)).size > 1 ? t('Bilder und Videos zusammen: Ein Bild steht still', 'Pictures and videos together: a picture stands still')
                  : t('in der Reihenfolge des Vormerkens', 'in the order you marked them')}
            </span>
          </span>
          <button type="button" className="btn small primary" disabled={versus.length < 2} onClick={() => setVersusOpen(true)}>
            ⇄ {t('Vergleichen', 'Compare')}
          </button>
          <button type="button" className="btn small ghost" onClick={() => setVersus([])}>{t('Leeren', 'Clear')}</button>
        </div>
      )}
      {versusOpen && versus.length > 1 && (
        <CompareStage title={t('Vergleich', 'Comparison')} items={compareItems(versus)} onClose={() => setVersusOpen(false)} />
      )}

      {selected && (
        <div className="lightbox" onClick={() => setSelected(null)}>
          <img src={selected.url} alt={selected.prompt} />
          <div className="lightbox-meta" onClick={(e) => e.stopPropagation()}>
            <div className="lightbox-text" tabIndex={0}>{selected.prompt}</div>
            <p className="muted small">
              <OutputBadge model={badgeOf(badges, selected)} />{' '}
              {selected.model_id} · seed {String(selected.meta.seed ?? '?')} · {kernelsOf(selected.meta) && <><KernelNote kernels={kernelsOf(selected.meta)} /> · </>}{selected.filename}
            </p>
            <div className="lightbox-actions">
              <a className="btn small" href={selected.url} download>
                {t('Herunterladen', 'Download')}
              </a>
              {comparableMedia(selected) && (
                <button className="btn small ghost" aria-pressed={inVersus(selected)} title={versusTitle(selected)} onClick={() => toggleVersus(selected)}>
                  {inVersus(selected) ? t('✓ im Vergleich', '✓ in comparison') : t('⇄ Vormerken', '⇄ Mark')}
                </button>
              )}
              <button
                className="btn small ghost danger-text"
                onClick={() => removeAsset(selected)}
                disabled={busy}
              >
                {t('Löschen', 'Delete')}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
