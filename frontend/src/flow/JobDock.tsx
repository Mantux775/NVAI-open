// Eine Auftragsleiste über alle Reiter (seit 0.5.42, Konzept „NVAI im Fluss“, Bildschirm F): was läuft, was wartet
// (auch Anschluss-Szenen, die auf ihre Vorlage warten), mit Restzeit und Ziel; „Zeigen“ führt direkt zum Ergebnis,
// auch aus einem anderen Reiter. Vorher zeigte jeder Reiter den Fortschritt an anderer Stelle.
import { jobKindLabel, textTaskLabel, usesGpuQueue } from './jobKinds'
import { useEffect, useMemo, useRef, useState } from 'react'
import { api, type StudioChangedEvent, type StudioProject } from '../api'
import { errorParts } from '../components/ErrorText'
import { withKernels } from '../components/ownKernels'
import { t } from '../i18n'
import { estimateApi, type Estimate } from './estimate'
import { cardView, sceneRef } from './studio/logic'
import { currentPhase, dismissJob, isActive, noteEstimate, remainingSeconds, resumeJob, useJobs, useNow, type TrackedJob } from './jobs'
import { fmtClock, fmtEta, fmtLeft } from './time'

export type JobTab = 'generate' | 'studio' | 'vhs' | 'history' | 'models' | 'loras' | 'audio'

/** Wo ein Auftrag hingehört (für „Zeigen“ und ob ein Hinweis nötig ist) */
export function originTab(j: { kind: string; params: Record<string, any> }): JobTab {
  if (j.kind === 'studio_export' || j.params?.studio_project) return 'studio'
  if (j.kind.startsWith('lora_')) return 'loras'
  if (j.kind.startsWith('audio_')) return 'audio'
  if (j.kind.startsWith('vhs')) return 'vhs'
  return 'generate'
}

/** Rechnen auf der Grafikkarte (für „GPU frei in …“); Export und Ton-Forensik laufen in eigenen Schlangen */
/** Kurz, was entsteht: „Video · 5 s“, „Ton · 60 s“, „Bild · Holzfass mit Eisenbändern“ */
function detail(j: TrackedJob): string {
  const p = j.params || {}
  if (j.kind === 'txt2video' && p.frames) return `${Math.round(Number(p.frames) / Number(p.fps || 24))} s`
  if (j.kind === 'txt2audio' && p.seconds) return `${Math.round(Number(p.seconds))} s`
  const prompt = String(p.prompt ?? p.text ?? '').trim()
  if (!prompt) return ''
  const words = prompt.split(/\s+/).slice(0, 5).join(' ')
  return words.length > 34 ? `${words.slice(0, 33)}…` : words
}

function sceneOf(p: StudioProject | undefined, j: TrackedJob) {
  if (!p) return null
  return p.scenes.find((s) => s.jobs.includes(j.id) || isStartRun(s, j) || (j.asset_ids.length > 0 && j.asset_ids.some((a) => s.takes.includes(a)))) ?? null
}
/** Der Auftrag rechnet Startbilder dieser Szene (scene.start_run), auch ein früherer Versuch */
const isStartRun = (s: StudioProject['scenes'][number], j: TrackedJob) => s.start_run?.job === j.id || j.params?.studio_start === s.id

/** Wie im Studio benannt: „Szene 3 · Video“, „Sprecher 2 · Stimme“ (Titel im Tooltip) */
function sceneLabel(p: StudioProject, sceneId: string, kind: string): string {
  return kind ? `${sceneRef(p, sceneId)} · ${kind}` : sceneRef(p, sceneId)
}

interface Row {
  key: string
  /** int: von einem Absturz oder Neustart unterbrochen (seit 1.6.0), wartet auf „Fortsetzen“ oder „Verwerfen“ */
  state: 'run' | 'queue' | 'wait' | 'done' | 'err' | 'off' | 'int'
  label: string
  title?: string
  sub: string
  job?: TrackedJob
  cancel?: boolean
  /** Knopf „Fortsetzen“ (Zwischenstand da) oder „Neu starten“ (dieselben Einstellungen, derselbe Seed) */
  again?: string
  /** unterbrochen: „Verwerfen“ (Hinweis weg, Zwischenstände gelöscht) */
  dismiss?: boolean
}

/** Text des Knopfs für einen abgebrochenen Auftrag: mit Zwischenstand „Fortsetzen“, sonst „Neu starten“ */
export function againLabel(j: { resume?: { retry: boolean; stages?: string[] } | null }): string | undefined {
  if (!j.resume?.retry) return undefined
  return j.resume.stages?.length ? t('Fortsetzen', 'Resume') : t('Neu starten', 'Restart')
}

export function JobsChip({ open, pinned, onToggle }: { open: boolean; pinned: boolean; onToggle: (shown: boolean) => void }) {
  const jobs = useJobs()
  const recent = jobs.filter((j) => isActive(j) || j.interrupted || (j.finished_at ?? 0) > Date.now() / 1000 - 600)
  if (!recent.length) return null
  const active = recent.filter(isActive).length
  const broken = recent.filter((j) => j.interrupted && !isActive(j)).length
  // Sichtbar ist die Leiste, solange etwas läuft oder auf eine Wahl wartet, oder wenn der Nutzer sie geöffnet hat
  const shown = open && (pinned || active > 0 || broken > 0)
  return (
    <button type="button" className={active ? 'flow-chip ok' : broken ? 'flow-chip warn' : 'flow-chip'} onClick={() => onToggle(shown)} aria-expanded={shown}
      title={broken ? t('Unterbrochene Aufträge: fortsetzen oder verwerfen', 'Interrupted jobs: resume or discard')
        : t('Alle Aufträge mit Restzeit', 'All jobs with time left')}>
      {active ? t(`Aufträge ${active}`, `Jobs ${active}`) : broken ? t(`Unterbrochen ${broken}`, `Interrupted ${broken}`)
        : t('Aufträge ✓', 'Jobs ✓')} {shown ? '▾' : '▴'}
    </button>
  )
}

export function JobDock({ open, pinned = false, onClose, onShow, tab, studioEvent }: {
  open: boolean
  /** vom Nutzer geöffnet: auch ohne laufende Aufträge zeigen */
  pinned?: boolean
  onClose: () => void
  /** „Zeigen“/„Ansehen“: zum Ergebnis, auch in einem anderen Reiter */
  onShow: (job: TrackedJob, sceneId: string | null) => void
  tab: JobTab
  studioEvent: StudioChangedEvent | null
}) {
  const jobs = useJobs()
  const active = jobs.filter(isActive)
  const now = useNow(active.length > 0)
  const [projects, setProjects] = useState<Record<string, StudioProject>>({})
  const [estimates, setEstimates] = useState<Record<string, Estimate>>({})
  const [toast, setToast] = useState<{ job: TrackedJob; text: string; err: boolean } | null>(null)
  const prevStatus = useRef<Record<string, string>>({})

  // Projekte der Studio-Aufträge: Szenennamen und wartende Anschlüsse (neu bei jeder Änderung des Projekts)
  const pids = useMemo(() => [...new Set(jobs
    .filter((j) => isActive(j) || (j.finished_at ?? 0) > now / 1000 - 600)
    .map((j) => String(j.params?.studio_project ?? (j.kind === 'studio_export' ? j.params?.project_id ?? '' : '')))
    .filter(Boolean))].sort(), [jobs, now])
  const pidKey = pids.join(',')
  useEffect(() => {
    for (const pid of pids) {
      api.studioProject(pid).then((p) => setProjects((m) => ({ ...m, [pid]: p }))).catch(() => { /* gelöscht */ })
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pidKey])
  useEffect(() => {
    if (studioEvent && pids.includes(studioEvent.project_id)) {
      api.studioProject(studioEvent.project_id).then((p) => setProjects((m) => ({ ...m, [p.id]: p }))).catch(() => {})
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [studioEvent])

  // Erwartete Rechenzeit je offenem Auftrag (einmal je Auftrag)
  const missingEst = active.filter((j) => !estimates[j.id] && Object.keys(j.params || {}).length > 0 && usesGpuQueue(j.kind))
  const estKey = missingEst.map((j) => j.id).join(',')
  useEffect(() => {
    if (!missingEst.length) return
    estimateApi.many(missingEst.map((j) => ({ kind: j.kind, params: j.params })))
      .then((r) => setEstimates((m) => {
        const next = { ...m }
        missingEst.forEach((j, i) => {
          if (!r.items[i]) return
          next[j.id] = r.items[i]
          noteEstimate(j.id, r.items[i])
        })
        return next
      }))
      .catch(() => { /* ohne Zeit */ })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [estKey])

  // Hinweis, wenn etwas fertig wird, das nicht im offenen Reiter liegt
  useEffect(() => {
    const prev = prevStatus.current
    for (const j of jobs) {
      const was = prev[j.id]
      if (was && (was === 'queued' || was === 'running') && (j.status === 'done' || j.status === 'error')
        && j.kind !== 'expand_prompt' && originTab(j) !== tab) {
        const p = projects[String(j.params?.studio_project ?? '')]
        const s = sceneOf(p, j)
        // In „Generieren“ gemacht und nur in ein Projekt abgelegt: Das Ergebnis steht dort schon, die Meldung läge über dem Knopf
        if (tab === 'generate' && p && !s && !j.params?.cast && j.kind !== 'studio_export') {
          prev[j.id] = j.status
          continue
        }
        const what = s && p ? sceneLabel(p, s.id, jobKindLabel(j.kind)) : jobKindLabel(j.kind)
        setToast({
          job: j,
          err: j.status === 'error',
          text: j.status === 'error'
            ? t(`${what}: Fehler`, `${what}: error`)
            : s ? t(`${what} ist fertig, ein neuer Take liegt bereit.`, `${what} is done, a new take is ready.`)
              : t(`${what} ist fertig.`, `${what} is done.`),
        })
      }
      prev[j.id] = j.status
    }
  }, [jobs, tab, projects])
  useEffect(() => {
    if (!toast) return
    const timer = window.setTimeout(() => setToast(null), 10000)
    return () => window.clearTimeout(timer)
  }, [toast])

  const rows: Row[] = []
  const running = active.filter((j) => j.status === 'running')
  const queued = active.filter((j) => j.status === 'queued').sort((a, b) => a.created_at - b.created_at)
  const label = (j: TrackedJob): { label: string; title?: string; scene: string | null } => {
    const p = projects[String(j.params?.studio_project ?? '')]
    const s = sceneOf(p, j)
    if (p && s) return { label: sceneLabel(p, s.id, isStartRun(s, j) ? (j.params?.outpaint ? t('Startbild erweitern', 'Extend start image') : t('Startbild', 'Start image')) : jobKindLabel(j.kind)), title: [s.title, p.name].filter(Boolean).join(' · '), scene: s.id }
    if (p && j.params?.cast) {  // Bild einer Charakterkarte: „Ben · Rücken“ statt des Anfangs vom Prompt
      const c = p.characters?.find((x) => x.id === j.params!.cast.character_id)
      const name = cardView(c, String(j.params.cast.role))
      return { label: j.kind === 'txt2img' ? name : `${name} · ${jobKindLabel(j.kind)}`, title: [String(j.params.prompt ?? ''), p.name].filter(Boolean).join('\n'), scene: null }
    }
    if (j.kind === 'studio_export') {
      const ep = projects[String(j.params?.project_id ?? '')]
      return { label: `${jobKindLabel(j.kind)}${ep ? ` · ${ep.name}` : ''}`, scene: null }
    }
    const text = textTaskLabel(j.kind, j.params?.target)
    if (text) return { label: text, scene: null }
    const d = detail(j)
    return { label: d ? `${jobKindLabel(j.kind)} · ${d}` : jobKindLabel(j.kind), title: String(j.params?.prompt ?? ''), scene: null }
  }
  const phaseText = (j: TrackedJob) => ({
    queue: t('wartet', 'queued'), prepare: t('bereitet vor', 'preparing'), start: t('Rechner startet', 'engine starts'),
    load: t('Modell lädt', 'model loads'), run: t('rechnet', 'computing'), save: t('speichert', 'saving'),
  }[currentPhase(j) ?? 'run'])
  let gpuLeft = 0
  let gpuAny = false
  for (const j of running) {
    const l = label(j)
    const est = estimates[j.id]
    const left = remainingSeconds(j, est?.seconds ?? null, now)
    const second = !!j.params?.second_card  // rechnet neben dem Auftrag der stärksten Karte, die Schlange wartet nicht darauf
    if (usesGpuQueue(j.kind)) { gpuAny = true; if (!second) gpuLeft += left ?? est?.seconds ?? 0 }
    const pct = Math.round(j.progress * 100)
    const ph = currentPhase(j)
    rows.push({
      key: j.id, state: 'run', label: l.label, title: l.title, job: j, cancel: true,
      sub: [ph === 'run' && pct > 2 ? `${pct} %` : phaseText(j), fmtLeft(left), ph === 'run' && withKernels(j.stage) && 'Triton', second && t('zweite Karte', 'second card'), !!j.params?.both_cards && t('beide Karten', 'both cards')].filter(Boolean).join(' · '),
    })
  }
  for (const j of queued) {
    const l = label(j)
    const est = estimates[j.id]
    if (usesGpuQueue(j.kind)) { gpuAny = true; gpuLeft += est?.seconds ?? 0 }
    rows.push({ key: j.id, state: 'queue', label: l.label, title: l.title, job: j, cancel: true,
      sub: [t('wartet', 'queued'), fmtEta(est?.seconds)].filter(Boolean).join(' · ') })
  }
  for (const p of Object.values(projects)) {
    for (const s of p.scenes) {
      if (!s.waiting_for) continue
      const src = p.scenes.find((x) => x.id === s.waiting_for)
      rows.push({
        // nach der Bahn (seit 1.8.2): auch Sprecherzeilen warten (voice_from, Satz für die Lippen)
        key: `wait-${s.id}`, state: 'wait', label: sceneLabel(p, s.id, jobKindLabel(s.lane === 'voice' ? 'tts'
          : s.lane === 'music' || s.lane === 'sfx' ? 'txt2audio' : s.kind === 'image' ? 'txt2img' : 'txt2video')),
        title: p.name,
        sub: src ? t(`wartet auf ${sceneLabel(p, src.id, '')}`, `waits for ${sceneLabel(p, src.id, '')}`) : t('wartet auf die Vorlage', 'waits for its source'),
      })
    }
  }
  // Von einem Absturz, Stromausfall oder Neustart unterbrochen (seit 1.6.0): bleiben stehen, bis der Nutzer wählt
  for (const j of jobs.filter((x) => x.interrupted && !isActive(x))) {
    const l = label(j)
    const pct = Math.round(j.progress * 100)
    const saved = j.resume?.stages?.length ? j.resume.label : null
    rows.push({
      key: `int-${j.id}`, state: 'int', label: l.label, title: l.title, job: j, again: againLabel(j), dismiss: true,
      sub: [pct > 0 ? t(`unterbrochen bei ${pct} %`, `interrupted at ${pct} %`) : t('unterbrochen', 'interrupted'),
        saved ? t(`gesichert bis Stufe ${saved}`, `saved up to stage ${saved}`) : t('ohne Zwischenstand', 'no saved stage')]
        .join(' · '),
    })
  }
  const finished = jobs
    .filter((j) => !isActive(j) && !j.interrupted && (j.finished_at ?? 0) > now / 1000 - 600 && j.kind !== 'expand_prompt')
    .slice(0, 6)
  for (const j of finished) {
    const l = label(j)
    const p = projects[String(j.params?.studio_project ?? '')]
    const took = j.started_at && j.finished_at ? fmtClock(j.finished_at - j.started_at) : ''
    rows.push({
      key: j.id, job: j, label: l.label, title: l.title, again: j.status !== 'done' ? againLabel(j) : undefined,
      state: j.status === 'done' ? 'done' : j.status === 'error' ? 'err' : 'off',
      sub: j.status === 'error' ? (j.error ? errorParts(j.error)[0] : t('Fehler', 'Error'))
        : j.status === 'cancelled' ? t('abgebrochen', 'cancelled')
        : p ? t(`fertig · im Projekt „${p.name}“`, `done · in the project “${p.name}”`)
        : took ? t(`fertig nach ${took}`, `done after ${took}`) : t('fertig', 'done'),
    })
  }

  const show = (j: TrackedJob) => {
    const p = projects[String(j.params?.studio_project ?? '')]
    onShow(j, sceneOf(p, j)?.id ?? null)
  }
  const again = (j: TrackedJob) => {
    resumeJob(j.id).catch((e) => setToast({ job: j, err: true, text: e instanceof Error ? e.message : String(e) }))
  }
  const discard = (j: TrackedJob) => {
    dismissJob(j.id).catch((e) => setToast({ job: j, err: true, text: e instanceof Error ? e.message : String(e) }))
  }

  // Von selbst nur, solange etwas läuft oder wartet: danach verdeckte sie zehn Minuten lang die Zeitleiste
  const shown = open && rows.length > 0 && (pinned || rows.some((r) => r.state === 'run' || r.state === 'queue' || r.state === 'wait' || r.state === 'int'))
  // Ihre Höhe an die Seite melden: Um so viel lässt sich der Inhalt unter ihr hervorscrollen (flow.css, --dock-h)
  const dockRef = useRef<HTMLDivElement>(null)
  const tell = () => {
    const el = dockRef.current
    if (!el) return
    const root = document.documentElement.style
    root.setProperty('--dock-h', `${el.offsetHeight + 16}px`)
    // Im Studio: wie weit sie in die Eigenschaften hineinragt (styles.css .st-side::after, studio.css .sf-foot)
    const dock = el.getBoundingClientRect()
    const side = document.querySelector('.st-side')?.getBoundingClientRect()
    const over = side && side.right > dock.left && side.left < dock.right ? Math.max(0, side.bottom - dock.top) : 0
    root.setProperty('--dock-side', `${over ? Math.round(over) + 8 : 0}px`)
  }
  useEffect(() => {
    const el = dockRef.current
    if (!shown || !el) return
    const seen = new ResizeObserver(tell)
    seen.observe(el)
    window.addEventListener('resize', tell)
    return () => {
      seen.disconnect()
      window.removeEventListener('resize', tell)
      document.documentElement.style.removeProperty('--dock-h')
      document.documentElement.style.removeProperty('--dock-side')
    }
  }, [shown])
  // Reiter und Höhe der Eigenschaften wechseln, ohne dass die Leiste es merkt: bei jedem Zeichnen neu messen
  useEffect(() => { if (shown) tell() })

  return (
    <>
      {shown && (
        <div className="flow-dock" ref={dockRef} role="region" aria-label={t('Aufträge', 'Jobs')}>
          <div className="flow-dock-head">
            <b>{t('Aufträge', 'Jobs')}</b>
            <span className="flow-row">
              {gpuAny && gpuLeft > 0 && <span className="muted small">{t(`GPU frei in ${fmtEta(gpuLeft)}`, `GPU free in ${fmtEta(gpuLeft)}`)}</span>}
              <button type="button" className="btn small ghost" onClick={onClose} aria-label={t('Auftragsleiste schließen', 'Close the job list')}>✕</button>
            </span>
          </div>
          <ul>
            {rows.map((r) => (
              <li key={r.key}>
                <span className={`flow-dot ${r.state === 'run' ? 'run' : r.state === 'done' ? 'done' : r.state === 'err' || r.state === 'int' ? 'err' : ''}`} aria-hidden="true" />
                <span title={r.title || undefined} style={{ minWidth: 0 }}>
                  <span className="label">{r.label}</span>
                  <span className="sub">{r.sub}</span>
                </span>
                {r.cancel && r.job ? (
                  <button type="button" className="btn small ghost" aria-label={t(`${r.label}: abbrechen`, `${r.label}: cancel`)}
                    title={t('Abbrechen', 'Cancel')} onClick={() => api.cancelJob(r.job!.id).catch(() => { /* schon fertig */ })}>✕</button>
                ) : r.job && (r.again || r.dismiss) ? (
                  <span className="flow-row" style={{ gap: 4, flexWrap: 'nowrap' }}>
                    {r.again && (
                      <button type="button" className="btn small" onClick={() => again(r.job!)}
                        title={r.job.resume?.stages?.length
                          ? t('Rechnet nach der letzten gesicherten Stufe weiter, mit denselben Einstellungen und demselben Seed.',
                            'Continues after the last saved stage, with the same settings and the same seed.')
                          : t('Startet denselben Auftrag noch einmal: gleicher Prompt, gleicher Seed, gleiche Einstellungen.',
                            'Runs the same job again: same prompt, same seed, same settings.')}>↻ {r.again}</button>
                    )}
                    {r.dismiss ? (
                      <button type="button" className="btn small ghost" aria-label={t(`${r.label}: verwerfen`, `${r.label}: discard`)}
                        title={t('Nicht fortsetzen, Zwischenstand löschen', 'Do not resume, delete the saved stage')} onClick={() => discard(r.job!)}>✕</button>
                    ) : r.state === 'err' ? (
                      <button type="button" className="btn small ghost" onClick={() => show(r.job!)}>{t('Zeigen', 'Show')}</button>
                    ) : null}
                  </span>
                ) : r.job && (r.state === 'done' || r.state === 'err') ? (
                  <button type="button" className="btn small" onClick={() => show(r.job!)}>{t('Zeigen', 'Show')}</button>
                ) : <span />}
              </li>
            ))}
          </ul>
        </div>
      )}
      {toast && (
        <div className={toast.err ? 'flow-toast err' : 'flow-toast'} role="status">
          <span>{toast.text}</span>
          <button type="button" className="btn small" onClick={() => { show(toast.job); setToast(null) }}>{t('Ansehen', 'View')}</button>
          <button type="button" className="btn small ghost" onClick={() => setToast(null)} aria-label={t('Schließen', 'Close')}>✕</button>
        </div>
      )}
    </>
  )
}
