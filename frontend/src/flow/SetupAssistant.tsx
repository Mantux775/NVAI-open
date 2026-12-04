// Einrichtungsassistent (seit 1.5.0; GitHub-Issue #5, Vorschlag des Melders: „Install → Automatic configuration →
// Create“; Nutzer 3.12.2026: „bitte setze den assistenten um, aber ohne ki analyse, es kann oben neben engine auswahl bei
// gpu Anzeige dann auch nach dem update durchgeführt werden.“, „und es soll auch erkennen wenn festplatte langsam für
// modelle ist und auch empfehlungen aussprechen können.“). Regelbasiert (setup_assistant.py): Rechner prüfen, je Aufgabe
// das Modell für diese Karte, mit Zustimmung laden und setzen, ein kurzer Testlauf. Ein KI-Optimierer kommt später.
import { useEffect, useMemo, useRef, useState } from 'react'
import { api, type SetupData, type SetupFinding, type SetupModel, type SetupTask } from '../api'
import { fmtDuration } from '../components/HardwareInfo'
import { hfGuideUrl } from '../components/GatedNotice'
import type { Downloads } from '../downloads'
import { t } from '../i18n'
import { downloadSeconds, fmtGb, fmtSpan } from './time'

type Step = 'check' | 'setup' | 'done'
const LEVEL: Record<SetupFinding['level'], { icon: string; cls: string }> = {
  ok: { icon: '✓', cls: 'ok' }, info: { icon: 'i', cls: 'info' }, warn: { icon: '!', cls: 'warn' }, bad: { icon: '✕', cls: 'err' },
}
// Welche Aufgabe das aktive Modell ihrer Art setzt (Startbilder nur, wenn „Bilder“ nicht gewählt ist)
const ACTIVE_FOR: Record<string, string> = { video: 'video', image: 'image', start_images: 'image', music: 'audio', sfx: 'audio', speech: 'speech' }

function missingGb(m: SetupModel): number {
  return m.installed ? 0 : m.missing_gb
}

export function SetupAssistant({ downloads, onClose, onOpenModels, onCreate }: {
  downloads: Downloads
  onClose: () => void
  /** Modelle → Speicherorte (langsames oder volles Laufwerk) */
  onOpenModels: () => void
  /** Loslegen: Video ins Studio, sonst Generieren */
  onCreate: (video: boolean) => void
}) {
  const [data, setData] = useState<SetupData | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [step, setStep] = useState<Step>('check')
  const [mode, setMode] = useState<'auto' | 'expert'>('auto')
  const [tasks, setTasks] = useState<string[]>([])
  const [choice, setChoice] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)
  const [test, setTest] = useState<{ state: 'running' | 'done' | 'error'; seconds?: number; text?: string } | null>(null)
  const saved = useRef(false)
  const dataRef = useRef<SetupData | null>(null)
  dataRef.current = data
  // Schließen ohne Einrichten nach einem Update: Version trotzdem merken, sonst öffnete er bei jedem Laden wieder
  const close = useRef(onClose)
  close.current = () => {
    const d = dataRef.current
    if (!saved.current && d?.state.after_update) {
      saved.current = true
      api.setupSave(d.state.mode, d.state.tasks).catch(() => {})
    }
    onClose()
  }

  useEffect(() => {
    api.setup(true).then((d) => {
      setData(d)
      setMode(d.state.mode)
      setTasks(d.state.done_version ? d.state.tasks : d.plan.auto)
    }).catch((e) => setError(e instanceof Error ? e.message : String(e)))
  }, [])
  useEffect(() => {
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') close.current() }
    window.addEventListener('keydown', esc)
    return () => window.removeEventListener('keydown', esc)
  }, [])
  // Ist ein Download fertig, den Modellstand neu holen (geladen, Testlauf möglich); die Prüfung bleibt
  useEffect(() => {
    if (!dataRef.current) return
    api.setup(false).then((d) => setData((old) => (old ? { ...old, plan: d.plan } : old))).catch(() => {})
  }, [downloads.finished])
  const alive = useRef(true)
  useEffect(() => {
    alive.current = true
    return () => { alive.current = false }
  }, [])

  const byTask = useMemo(() => new Map((data?.plan.tasks ?? []).map((x) => [x.task, x])), [data])
  const modelOf = (x: SetupTask): SetupModel | null => {
    if (!x.model) return null
    if (mode === 'auto') return x.model
    const id = choice[x.task]
    return [x.model, ...(x.alternatives ?? [])].find((m) => m.id === id) ?? x.model
  }
  const chosen = (data?.plan.tasks ?? []).filter((x) => tasks.includes(x.task) && x.model)
  const unique = new Map<string, SetupModel>()
  for (const x of chosen) {
    const m = modelOf(x)
    if (m) unique.set(m.id, m)
  }
  const toLoad = [...unique.values()].filter((m) => !m.installed && !downloads.active[m.id])
  const gated = toLoad.filter((m) => m.gated.length > 0)
  const gb = toLoad.reduce((s, m) => s + missingGb(m), 0)
  const free = data?.analysis?.models_drive.free_gb ?? null
  const a = data?.analysis
  const afterUpdate = !!data?.state.after_update

  const apply = async () => {
    if (!data) return
    setBusy(true)
    setError(null)
    try {
      for (const m of toLoad.filter((x) => x.gated.length === 0)) await downloads.start(m.id)
      // Aktive Modelle setzen; ein noch ladendes wird aktiv, sobald es da ist (registry.get_active_model)
      const set = new Set<string>()
      for (const x of chosen) {
        const kind = ACTIVE_FOR[x.task]
        const m = modelOf(x)
        if (!kind || !m || set.has(kind)) continue
        if (x.task === 'start_images' && tasks.includes('image')) continue
        set.add(kind)
        await api.setActiveModel(m.id)
      }
      await api.setupSave(mode, tasks)
      saved.current = true
      setStep('done')
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  // Kurzer Testlauf: ein Bild mit dem gewählten Bildmodell, prüft Stabilität und Tempo (auch gegen die Schätzung)
  const imageModel = (() => {
    const x = byTask.get(tasks.includes('image') ? 'image' : 'start_images')
    return x && tasks.includes(x.task) ? modelOf(x) : null
  })()
  const runTest = async () => {
    if (!imageModel) return
    setTest({ state: 'running' })
    try {
      const job = await api.generateImage({ model_id: imageModel.id, prompt: 'A photograph of a red apple on a wooden table in soft morning light.', seed: 1, batch_size: 1 })
      const t0 = Date.now()
      for (;;) {
        await new Promise((r) => setTimeout(r, 2000))
        if (!alive.current) return
        const j = await api.job(job.id)
        if (j.status === 'done') {
          const secs = j.started_at && j.finished_at ? j.finished_at - j.started_at : (Date.now() - t0) / 1000
          setTest({ state: 'done', seconds: secs })
          return
        }
        if (j.status === 'error' || j.status === 'cancelled') {
          setTest({ state: 'error', text: j.error || j.status })
          return
        }
      }
    } catch (e) {
      setTest({ state: 'error', text: e instanceof Error ? e.message : String(e) })
    }
  }

  const finding = (f: SetupFinding, i: number) => (
    <div key={i} className={`setup-finding ${LEVEL[f.level].cls}`}>
      <span className={`setup-level ${LEVEL[f.level].cls}`}>{LEVEL[f.level].icon}</span>
      <span>
        {f.text}
        {f.action === 'folders' && (
          <> <button type="button" className="btn small" onClick={() => { onOpenModels(); close.current() }}>
            {t('Speicherorte öffnen', 'Open storage locations')}</button></>
        )}
      </span>
    </div>
  )

  const taskRow = (x: SetupTask) => {
    const on = tasks.includes(x.task)
    const m = modelOf(x)
    const dl = m ? downloads.active[m.id] : undefined
    const all = x.model ? [x.model, ...(x.alternatives ?? [])] : []
    return (
      <div key={x.task} className={`setup-task${on ? '' : ' off'}`}>
        <label className="setup-task-name">
          <input type="checkbox" checked={on} disabled={!x.model}
            onChange={(e) => setTasks((p) => e.target.checked ? [...p, x.task] : p.filter((k) => k !== x.task))} />
          <b>{x.title}</b>
        </label>
        <span className="setup-task-model">
          {!x.model ? <span className="muted">{x.reason}</span>
            : mode === 'expert' && all.length > 1 ? (
              <select value={m?.id} onChange={(e) => setChoice((p) => ({ ...p, [x.task]: e.target.value }))}>
                {all.map((o) => <option key={o.id} value={o.id}>{o.name}{o.recommended ? t(' (empfohlen)', ' (recommended)') : ''}{o.installed ? ' ✓' : ''}</option>)}
              </select>
            ) : <span>{m?.name}</span>}
          {m && m.gated.length > 0 && !m.installed && (
            <span className="muted small"> · {t('Hugging-Face-Konto und Lizenz nötig, ', 'Hugging Face account and license needed, ')}
              <a href={hfGuideUrl()} target="_blank" rel="noreferrer">{t('Anleitung', 'guide')}</a></span>
          )}
          {m && afterUpdate && m.recommended && !m.installed && (
            <span className="flow-chip info" style={{ marginLeft: 6 }}>{t('neu empfohlen', 'newly recommended')}</span>
          )}
        </span>
        <span className="setup-task-size">
          {!m ? '' : m.installed ? <span className="ok-text">✓ {t('geladen', 'downloaded')}</span>
            : dl ? `${Math.round(dl.progress * 100)} %` : fmtGb(missingGb(m))}
          {m?.estimate && <span className="muted small" title={t('Typischer Auftrag auf deiner Karte', 'Typical job on your card')}> · {fmtDuration(m.estimate.seconds)}</span>}
        </span>
      </div>
    )
  }

  return (
    <div className="modal-backdrop" onMouseDown={(e) => { if (e.target === e.currentTarget) close.current() }}>
      <div className="modal setup-dialog" role="dialog" aria-modal="true" aria-labelledby="setup-title">
        <div className="flow-row" style={{ justifyContent: 'space-between' }}>
          <h3 id="setup-title">{t('Einrichtungsassistent', 'Setup assistant')}</h3>
          <button type="button" className="btn small ghost" onClick={() => close.current()} aria-label={t('Schließen', 'Close')}>✕</button>
        </div>
        {afterUpdate && data && (
          <p className="hint small" style={{ margin: 0 }}>
            {t(`NVAI-open wurde auf ${data.state.current} aktualisiert. Der Assistent prüft, ob für deinen Rechner etwas Neues empfohlen ist.`,
              `NVAI-open was updated to ${data.state.current}. The assistant checks whether anything new is recommended for your computer.`)}
          </p>
        )}
        <div className="setup-steps">
          {(['check', 'setup', 'done'] as Step[]).map((s, i) => (
            <span key={s} className={`setup-step${step === s ? ' on' : ''}`}>
              {i + 1}. {s === 'check' ? t('Dein Rechner', 'Your computer') : s === 'setup' ? t('Einrichten', 'Set up') : t('Testen und loslegen', 'Test and start')}
            </span>
          ))}
        </div>

        {!data && !error && <p className="muted">{t('Prüfe den Rechner und messe das Laufwerk der Modelle …', 'Checking the computer and measuring the model drive …')}</p>}
        {error && <p className="error small">{error}</p>}

        {data && a && step === 'check' && (
          <>
            <div className="setup-facts">
              <span>{t('System', 'System')}</span><span>{a.os}</span>
              <span>{t('Prozessor', 'Processor')}</span><span>{a.cpu.name} · {a.cpu.threads} {t('Threads', 'threads')}</span>
              <span>{t('Arbeitsspeicher', 'System RAM')}</span><span>{a.ram_gb ? `${Math.round(a.ram_gb)} GB` : '?'}</span>
              <span>{t('Grafikkarte', 'Graphics card')}</span>
              <span>{a.gpu.name ?? t('keine erkannt', 'none detected')}{a.gpu.vram_gb ? ` · ${Math.round(a.gpu.vram_gb)} GB` : ''}{a.gpu.driver && a.gpu.driver !== '?' ? ` · ${t('Treiber', 'driver')} ${a.gpu.driver}` : ''}</span>
              <span>{t('Modelle', 'Models')}</span>
              <span>{a.models_drive.letter ? `${a.models_drive.letter}: ` : ''}{a.models_drive.model ?? ''}
                {a.models_drive.read_mb_s ? ` · ${t('gelesen', 'read')} ${a.models_drive.read_mb_s} MB/s` : ''}
                {a.models_drive.free_gb != null ? ` · ${Math.round(a.models_drive.free_gb)} GB ${t('frei', 'free')}` : ''}</span>
            </div>
            <div className="setup-findings">{a.findings.map(finding)}</div>
            <div className="flow-row" style={{ justifyContent: 'flex-end' }}>
              <button type="button" className="btn small primary" onClick={() => setStep('setup')}>{t('Weiter: einrichten', 'Next: set up')}</button>
            </div>
          </>
        )}

        {data && step === 'setup' && (
          <>
            <div className="flow-row">
              <button type="button" className="flow-intent setup-mode" aria-pressed={mode === 'auto'} onClick={() => setMode('auto')}>
                <b>{t('Automatisch', 'Automatic')}</b>
                <span>{t('Die empfohlenen Modelle für deinen Rechner', 'The recommended models for your computer')}</span>
              </button>
              <button type="button" className="flow-intent setup-mode" aria-pressed={mode === 'expert'} onClick={() => setMode('expert')}>
                <b>{t('Selbst wählen', 'Choose yourself')}</b>
                <span>{t('Je Aufgabe ein anderes Modell wählen', 'Pick another model per task')}</span>
              </button>
            </div>
            <span className="flow-label">{t('Was möchtest du machen?', 'What would you like to make?')}</span>
            <div className="setup-tasks">{data.plan.tasks.map(taskRow)}</div>
            <p className="muted small" style={{ margin: 0 }}>
              {toLoad.length === 0 ? t('Alles da, nichts zu laden.', 'Everything is there, nothing to download.')
                : t(`Zu laden: ${fmtGb(gb)}, bei 100 MBit/s rund ${fmtSpan(downloadSeconds(gb))}. Die Downloads laufen im Hintergrund.`,
                  `To download: ${fmtGb(gb)}, about ${fmtSpan(downloadSeconds(gb))} at 100 Mbit/s. Downloads run in the background.`)}
              {free != null && gb > free - 10 && (
                <span className="warn-text"> {t(`Auf dem Laufwerk der Modelle sind nur ${Math.round(free)} GB frei.`, `Only ${Math.round(free)} GB are free on the model drive.`)}</span>
              )}
              {gated.length > 0 && (
                <span> {t('Gesperrte Modelle lädst du nach der Anleitung unter „Modelle“.', 'Gated models: follow the guide, then download them under "Models".')}</span>
              )}
            </p>
            <div className="flow-row" style={{ justifyContent: 'space-between' }}>
              <button type="button" className="btn small" onClick={() => setStep('check')}>{t('Zurück', 'Back')}</button>
              <button type="button" className="btn small primary" disabled={busy || tasks.length === 0} onClick={apply}>
                {toLoad.length - gated.length > 0 ? t('Laden und einrichten', 'Download and set up') : t('Einrichten', 'Set up')}
              </button>
            </div>
          </>
        )}

        {data && step === 'done' && (
          <>
            <p style={{ margin: 0 }}>
              {Object.keys(downloads.active).length > 0
                ? t('Eingerichtet. Die Modelle laden im Hintergrund (Leiste oben); sobald sie da sind, sind sie ausgewählt.',
                  'Set up. The models download in the background (bar at the top); once they are there, they are selected.')
                : t('Eingerichtet: Die Modelle für deine Aufgaben sind ausgewählt.', 'Set up: the models for your tasks are selected.')}
            </p>
            {imageModel && (
              <div className="setup-test">
                <span>
                  <b>{t('Kurzer Testlauf', 'Short test run')}</b>{' '}
                  <span className="muted small">{t(`ein Bild mit ${imageModel.name}: prüft, ob alles läuft und wie schnell`, `one image with ${imageModel.name}: checks that everything works and how fast`)}</span>
                </span>
                {!test && (
                  <button type="button" className="btn small" disabled={!imageModel.installed} onClick={runTest}
                    title={imageModel.installed ? '' : t('Erst wenn das Modell geladen ist', 'Once the model is downloaded')}>
                    {t('Testlauf starten', 'Start test run')}
                  </button>
                )}
                {test?.state === 'running' && <span className="muted small">{t('läuft …', 'running …')}</span>}
                {test?.state === 'done' && (
                  <span className="ok-text small">
                    ✓ {t(`fertig in ${Math.round(test.seconds ?? 0)} s`, `done in ${Math.round(test.seconds ?? 0)} s`)}
                    {imageModel.estimate ? t(` (geschätzt ${fmtDuration(imageModel.estimate.seconds)})`, ` (estimated ${fmtDuration(imageModel.estimate.seconds)})`) : ''}
                  </span>
                )}
                {test?.state === 'error' && <span className="error small">{test.text}</span>}
              </div>
            )}
            <div className="flow-row" style={{ justifyContent: 'flex-end' }}>
              <button type="button" className="btn small primary" onClick={() => { onCreate(tasks.includes('video')); close.current() }}>
                {t('Loslegen', 'Start creating')}
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
