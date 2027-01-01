// Einrichtungsassistent (seit 1.5.0; GitHub-Issue #5, Vorschlag des Melders: „Install → Automatic configuration →
// Create“; Nutzer 3.12.2026: „bitte setze den assistenten um, aber ohne ki analyse, es kann oben neben engine auswahl bei
// gpu Anzeige dann auch nach dem update durchgeführt werden.“, „und es soll auch erkennen wenn festplatte langsam für
// modelle ist und auch empfehlungen aussprechen können.“). Regelbasiert (setup_assistant.py): Rechner prüfen, je Aufgabe
// das Modell für diese Karte, mit Zustimmung laden und setzen, ein kurzer Testlauf. Ein KI-Optimierer kommt später.
import { useEffect, useMemo, useRef, useState } from 'react'
import { api, type SetupData, type SetupFinding, type SetupModel, type SetupState, type SetupTask, type SetupUpgrade } from '../api'
import { CardChangeBox } from '../components/CardChange'
import { GpuPicker, useGpusChanged } from '../components/GpuPicker'
import { fmtDuration } from '../components/HardwareInfo'
import { hfGuideUrl } from '../components/GatedNotice'
import { openRemote, useRemoteActive } from '../components/RemoteGpu'
import { TwoCardsTest, useTwoCards } from '../components/TwoCardsTest'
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

export function SetupAssistant({ downloads, onClose, onSwitching, onOpenModels, onCreate }: {
  downloads: Downloads
  onClose: () => void
  /** Umstellen auf eine andere Grafikkarte läuft (seit 1.9.15) */
  onSwitching: () => void
  /** Modelle → Speicherorte (langsames oder volles Laufwerk) */
  onOpenModels: () => void
  /** Loslegen: Video ins Studio, sonst Generieren */
  onCreate: (video: boolean) => void
}) {
  const [data, setData] = useState<SetupData | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [step, setStep] = useState<Step>('check')
  // Rechnet gerade eine Remote-GPU (seit 1.12.0), richtet der Assistent trotzdem diesen PC ein: Downloads und Wahl gelten hier
  const server = useRemoteActive()
  const [mode, setMode] = useState<'auto' | 'expert'>('auto')
  const [tasks, setTasks] = useState<string[]>([])
  const [choice, setChoice] = useState<Record<string, string>>({})
  // Neue Zusätze für vorhandene Modelle (seit 1.9.15) sind vorgewählt; hier stehen die abgewählten
  const [noUpgrade, setNoUpgrade] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  const [test, setTest] = useState<{ state: 'running' | 'done' | 'error'; seconds?: number; text?: string; image?: string } | null>(null)
  const saved = useRef(false)
  const dataRef = useRef<SetupData | null>(null)
  dataRef.current = data
  // Stand beim Öffnen. Steckt eine andere Grafikkarte im Rechner als bei der Einrichtung (seit 1.9.15), zuerst das klären:
  // Prüfung und Modellvorschläge wären bis zum Umstellen noch die der alten Einrichtung
  const [state, setState] = useState<SetupState | null>(null)
  const card = state?.card ?? null
  const askCard = !!card && card.kind !== 'new' && !card.later
  // Schließen ohne Einrichten nach einem Update oder Kartenwechsel: trotzdem merken, sonst öffnete er bei jedem Laden wieder
  const close = useRef(onClose)
  close.current = () => {
    if (!saved.current && state && (state.after_update || card)) {
      saved.current = true
      api.setupSave(state.mode, state.tasks, !!card && card.kind !== 'new').catch(() => {})
    }
    onClose()
  }

  const fail = (e: unknown) => setError(e instanceof Error ? e.message : String(e))
  const load = () => api.setup(true).then((d) => {
    setData(d)
    setMode(d.state.mode)
    setTasks(d.state.done_version ? d.state.tasks : d.plan.auto)
  }).catch(fail)
  const start = () => {
    setData(null)
    api.setupState().then(({ state: s }) => {
      setState(s)
      if (!s.card || s.card.kind === 'new' || s.card.later) load()
    }).catch(fail)
  }
  useEffect(start, [])
  // Zwei Karten (seit 1.17.1): gleich zu Beginn fragen, ob beide zusammen getestet werden sollen. Fehlen dafür noch Modelle, kommt die
  // Frage am Ende statt des einfachen Testlaufs. tested: in welchem Schritt der Test lief, nur dort steht sein Ergebnis
  const two = useTwoCards(downloads.finished)
  const [noTwo, setNoTwo] = useState(false)
  const [tested, setTested] = useState<Step | null>(null)
  const [touched, setTouched] = useState(false)  // „Ja“ gesagt: Die Antwort bleibt stehen, auch wenn nichts mehr zu fragen ist
  const trying = useRef(false)
  const stale = useRef(false)
  // Andere Karte gewählt: Prüfung und Modelle gelten für sie. Schaltet der Test die zweite Karte ein, erst danach und ohne die Seite zu leeren
  useGpusChanged(() => {
    if (!trying.current) return start()
    stale.current = true  // die Zeile „Sie ruht gerade“ stimmt schon nicht mehr
    setData((d) => d && { ...d, analysis: d.analysis && { ...d.analysis, findings: d.analysis.findings.filter((f) => f.area !== 'second') } })
  })
  const onTwo = (busy: boolean) => {
    trying.current = busy
    if (busy) setTouched(true)
    if (busy || !stale.current) return
    stale.current = false
    api.setup(true).then(setData).catch(() => {})
  }
  // „Später“: merken; nach einem Update geht es mit dem normalen Assistenten weiter
  const later = () => {
    if (!state || !card) return
    if (!state.after_update) {
      close.current()
      return
    }
    saved.current = true
    api.setupSave(state.mode, state.tasks, true).catch(() => {}).finally(load)
    setState({ ...state, card: { ...card, later: true } })
  }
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
  const toLoad = [...unique.values()].filter((m) => !m.installed && !downloads.here[m.id])
  const gated = toLoad.filter((m) => m.gated.length > 0)
  const upgrades = data?.plan.upgrades ?? []
  const newExtras = upgrades.filter((u) => !u.ready && !noUpgrade.includes(u.id) && !downloads.here[u.id])
  const gb = toLoad.reduce((s, m) => s + missingGb(m), 0) + newExtras.reduce((s, u) => s + u.size_gb, 0)
  const free = data?.analysis?.models_drive.free_gb ?? null
  const a = data?.analysis
  const afterUpdate = !!state?.after_update
  const offerTwo = !!two && !!data && !askCard && !server && !noTwo
  const showTwo = offerTwo && (tested ? step === tested : step === 'check' ? two.ready || !two.helps || touched : step === 'done' && two.ready)

  const apply = async () => {
    if (!data) return
    setBusy(true)
    setError(null)
    try {
      for (const m of toLoad.filter((x) => x.gated.length === 0)) await downloads.start(m.id, false, null)
      for (const u of newExtras) await downloads.start(u.id, false, null)
      // Aktive Modelle setzen; ein noch ladendes wird aktiv, sobald es da ist (registry.get_active_model)
      const set = new Set<string>()
      for (const x of chosen) {
        const kind = ACTIVE_FOR[x.task]
        const m = modelOf(x)
        if (!kind || !m || set.has(kind)) continue
        if (x.task === 'start_images' && tasks.includes('image')) continue
        set.add(kind)
        await api.setActiveModel(m.id, true)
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
      const job = await api.generateImage({ model_id: imageModel.id, prompt: 'A photograph of a red apple on a wooden table in soft morning light.', width: 1024, height: 1024, seed: 1, batch_size: 1 })
      const t0 = Date.now()
      for (;;) {
        await new Promise((r) => setTimeout(r, 2000))
        if (!alive.current) return
        const j = await api.job(job.id)
        if (j.status === 'done') {
          const secs = j.started_at && j.finished_at ? j.finished_at - j.started_at : (Date.now() - t0) / 1000
          // Das Bild gehört dazu (seit 1.11.0): Man sieht, dass es wirklich etwas geworden ist
          const image = await api.jobAssets(job.id).then((l) => l.find((x) => x.kind === 'image')?.url).catch(() => undefined)
          if (alive.current) setTest({ state: 'done', seconds: secs, image })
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
        {f.url && <> <a className="btn small" href={f.url} target="_blank" rel="noreferrer">{t('Zum Treiber ↗', 'Get the driver ↗')}</a></>}
      </span>
    </div>
  )

  const taskRow = (x: SetupTask) => {
    const on = tasks.includes(x.task)
    const m = modelOf(x)
    const dl = m ? downloads.here[m.id] : undefined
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

  const upgradeRow = (u: SetupUpgrade) => {
    const dl = downloads.here[u.id]
    const on = u.ready || !noUpgrade.includes(u.id)
    return (
      <div key={u.id} className={`setup-task${on ? '' : ' off'}`}>
        <label className="setup-task-name">
          <input type="checkbox" checked={on} disabled={u.ready || !!dl}
            onChange={(e) => setNoUpgrade((p) => (e.target.checked ? p.filter((k) => k !== u.id) : [...p, u.id]))} />
          <b>{u.title}</b>
        </label>
        <span className="setup-task-model">
          {u.text}
          {!u.ready && <span className="flow-chip info" style={{ marginLeft: 6 }}>{t('neu empfohlen', 'newly recommended')}</span>}
        </span>
        <span className="setup-task-size">
          {u.ready ? <span className="ok-text">✓ {t('geladen', 'downloaded')}</span>
            : dl ? `${Math.round(dl.progress * 100)} %` : fmtGb(u.size_gb)}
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
        {card && (askCard || step === 'check') && (
          <CardChangeBox card={card} onSwitching={onSwitching} onLater={askCard ? later : undefined} />
        )}
        {(askCard || step === 'check') && <GpuPicker onSwitching={onSwitching} />}
        {afterUpdate && data && (
          <p className="hint small" style={{ margin: 0 }}>
            {t(`NVAI-open wurde auf ${data.state.current} aktualisiert. Der Assistent prüft, ob für deinen Rechner etwas Neues empfohlen ist.`,
              `NVAI-open was updated to ${data.state.current}. The assistant checks whether anything new is recommended for your computer.`)}
          </p>
        )}
        {!askCard && <div className="setup-steps">
          {(['check', 'setup', 'done'] as Step[]).map((s, i) => (
            <span key={s} className={`setup-step${step === s ? ' on' : ''}`}>
              {i + 1}. {s === 'check' ? t('Dein Rechner', 'Your computer') : s === 'setup' ? t('Einrichten', 'Set up') : t('Testen und loslegen', 'Test and start')}
            </span>
          ))}
        </div>}

        {server && !askCard && (
          <p className="hint small" style={{ margin: 0 }}>
            {t(`Gerade rechnet „${server.name}“. Dieser Assistent richtet deinen PC ein, den Server richtest du in seinem eigenen Bereich ein.`,
              `“${server.name}” is computing right now. This assistant sets up your PC; you set up the server in its own section.`)}{' '}
            <button type="button" className="link-btn small" onClick={() => { close.current(); openRemote() }}>{t('Zur Remote-GPU', 'Go to the remote GPU')}</button>
          </p>
        )}
        {!data && !error && !askCard && <p className="muted">{t('Prüfe den Rechner und messe das Laufwerk der Modelle …', 'Checking the computer and measuring the model drive …')}</p>}
        {error && <p className="error small">{error}</p>}

        {offerTwo && (
          <div hidden={!showTwo}>
            <TwoCardsTest ask info={two} onBusy={onTwo} onRun={() => setTested(step)} onNo={() => setNoTwo(true)} />
          </div>
        )}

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
            <div className="setup-findings">{a.findings.filter((f) => f.action !== 'card').map(finding)}</div>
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
            {upgrades.length > 0 && (
              <>
                <span className="flow-label">{t('Zusätze für deine Modelle', 'Extras for your models')}</span>
                <div className="setup-tasks">{upgrades.map(upgradeRow)}</div>
              </>
            )}
            <p className="muted small" style={{ margin: 0 }}>
              {toLoad.length + newExtras.length === 0 ? t('Alles da, nichts zu laden.', 'Everything is there, nothing to download.')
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
                {toLoad.length - gated.length + newExtras.length > 0 ? t('Laden und einrichten', 'Download and set up') : t('Einrichten', 'Set up')}
              </button>
            </div>
          </>
        )}

        {data && step === 'done' && (
          <>
            <p style={{ margin: 0 }}>
              {Object.keys(downloads.here).length > 0
                ? t('Eingerichtet. Die Modelle laden im Hintergrund (Leiste oben); sobald sie da sind, sind sie ausgewählt.',
                  'Set up. The models download in the background (bar at the top); once they are there, they are selected.')
                : t('Eingerichtet: Die Modelle für deine Aufgaben sind ausgewählt.', 'Set up: the models for your tasks are selected.')}
            </p>
            {imageModel && server && (
              <p className="muted small" style={{ margin: 0 }}>
                {t('Den kurzen Testlauf gibt es, wenn dieser PC rechnet: oben in der Speicheranzeige „Dieser PC“ wählen.',
                  'The short test run is available when this PC computes: choose “This PC” in the memory display at the top.')}</p>
            )}
            {imageModel && !server && !showTwo && (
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
                {test?.image && <img className="setup-test-img" src={test.image} alt={t('Das Testbild', 'The test picture')} />}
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
