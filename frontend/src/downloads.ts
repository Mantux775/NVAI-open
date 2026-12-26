import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, type Job, type ServerEvent } from './api'
import { t } from './i18n'

/** Ein laufender oder wartender Modell-Download. */
export interface DlState {
  job: string
  model: string
  /** Remote-GPU, auf die geladen wird; null = dieser PC */
  server: string | null
  /** rechnet immer auf diesem PC (Stimmen, Gesang, 3D), auch wenn sonst eine Remote-GPU rechnet */
  local: boolean
  /** Musik und Geräusche rechnen auf diesem PC, solange dem gewählten Server ein Tonmodell fehlt: Ein Download hierher zählt mit */
  audio: boolean
  name: string
  status: 'queued' | 'running'
  progress: number
  stage: string
}

export interface Downloads {
  /** je Modell-ID, für den Rechner, auf dem das Modell gerade rechnet: So zeigen es Modelle, Generieren und Studio */
  active: Record<string, DlState>
  /** alle, auch die auf einen anderen Rechner */
  all: DlState[]
  /** je Modell-ID nur die auf diesen PC, egal was gerade rechnet (Einrichtungsassistent) */
  here: Record<string, DlState>
  /** Zählt abgeschlossene Downloads hoch -- Panels laden daraufhin ihre Modellliste neu. */
  finished: number
  /** server: Remote-GPU, auf die geladen wird, auch wenn gerade dieser PC rechnet; null = auf diesen PC, auch wenn gerade
   *  eine Remote-GPU rechnet */
  start: (modelId: string, clean?: boolean, server?: string | null) => Promise<void>
  /** Download eines Modells abbrechen; fertige Teile bleiben zum Fortsetzen. */
  cancel: (modelId: string, server?: string | null) => Promise<void>
  sync: () => Promise<void>
}

const LOCAL_KINDS = ['3d', 'speech', 'singing', 'talking_photo'] // wie registry.LOCAL_KINDS

function fromJob(j: Job): DlState {
  const entry = j.params.entry as { id?: string; name?: string; kind?: string } | undefined
  const id = entry?.id ?? j.id
  return {
    job: j.id,
    model: id,
    server: (j.params.server_id as string | null | undefined) ?? null,
    local: LOCAL_KINDS.includes(entry?.kind ?? ''),
    audio: entry?.kind === 'audio',
    name: String(j.params.name ?? entry?.name ?? id),
    status: j.status === 'running' ? 'running' : 'queued',
    progress: j.progress,
    stage: j.stage,
  }
}

/** je Auftrag */
function fromJobs(jobs: Job[]): Record<string, DlState> {
  return Object.fromEntries(jobs.filter((j) => j.kind === 'download' && (j.status === 'queued' || j.status === 'running'))
    .map((j) => [j.id, fromJob(j)]))
}

/**
 * Download-Stand für die ganze App. Wahrheit ist die Jobliste des Servers: beim Start und
 * regelmäßig neu gelesen, dazwischen hält der Event-Feed den Fortschritt aktuell. So geht
 * nichts verloren, wenn man die Seite wechselt oder neu lädt.
 */
export function useDownloads(
  event: ServerEvent | null,
  onError: (message: string) => void,
  /** die Remote-GPU, die gerade rechnet; null = dieser PC */
  computing: string | null = null,
): Downloads {
  const [jobs, setJobs] = useState<Record<string, DlState>>({})
  const [finished, setFinished] = useState(0)
  const jobsRef = useRef(jobs)
  jobsRef.current = jobs
  const all = useMemo(() => Object.values(jobs), [jobs])
  const active = useMemo(() => Object.fromEntries(all.filter((d) => d.server === (d.local ? null : computing) || (d.audio && d.server === null))
    .map((d) => [d.model, d])),
    [all, computing])

  const here = useMemo(() => Object.fromEntries(all.filter((d) => d.server === null).map((d) => [d.model, d])), [all])

  const activeRef = useRef(active)
  activeRef.current = active

  const sync = useCallback(async () => {
    try {
      // alle offenen Downloads, nicht nur die unter den neuesten 50 Aufträgen (ein langer Download fiel sonst heraus)
      const next = fromJobs(await api.activeJobs('download'))
      // Was eben noch lief und jetzt fehlt, ist fertig geworden (oder abgebrochen).
      if (Object.keys(jobsRef.current).some((id) => !(id in next))) setFinished((n) => n + 1)
      setJobs(next)
    } catch {
      /* Server kurz weg -- beim nächsten Durchlauf wieder */
    }
  }, [])

  useEffect(() => {
    sync()
    const timer = setInterval(sync, 4000)
    return () => clearInterval(timer)
  }, [sync])

  useEffect(() => {
    if (!event || !('job_id' in event)) return
    if (event.type === 'job.queued') {
      if (event.kind === 'download') sync()
      return
    }
    const id = event.job_id
    if (!jobsRef.current[id]) return
    if (event.type === 'job.started') {
      setJobs((a) => (a[id] ? { ...a, [id]: { ...a[id], status: 'running' } } : a))
    } else if (event.type === 'job.progress') {
      setJobs((a) =>
        a[id] ? { ...a, [id]: { ...a[id], status: 'running', progress: event.progress, stage: event.stage } } : a,
      )
    } else {
      setJobs((a) => {
        const { [id]: _drop, ...rest } = a
        return rest
      })
      setFinished((n) => n + 1)
      if (event.type === 'job.error') onError(event.error)
    }
  }, [event, sync, onError])

  const start = useCallback(
    async (modelId: string, clean = false, server?: string | null) => {
      const job = await api.downloadModel(modelId, clean, server)
      setJobs((a) => ({ ...a, [job.id]: { ...fromJob(job), model: modelId, status: 'queued', progress: 0, stage: '' } }))
    },
    [],
  )

  const cancel = useCallback(async (modelId: string, server?: string | null) => {
    const dl = server === undefined ? activeRef.current[modelId]
      : Object.values(jobsRef.current).find((d) => d.model === modelId && d.server === server)
    if (!dl) return
    try {
      const res = await api.cancelJob(dl.job)
      if (!res.ok && res.reason) onError(res.reason)
      // Laufender Download: bis zum Ende des Datenblocks "bricht ab …" anzeigen
      setJobs((a) => (a[dl.job] ? { ...a, [dl.job]: { ...a[dl.job], stage: t('bricht ab …', 'cancelling …') } } : a))
    } catch (e) {
      onError(e instanceof Error ? e.message : String(e))
    }
    await sync()
  }, [onError, sync])

  return { active, all, here, finished, start, cancel, sync }
}
