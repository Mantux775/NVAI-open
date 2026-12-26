// Remote-GPU von selbst (seit 1.12.0; Nutzer 25.12.2026: „remote gpu muss automatisch funktionieren, bei einem user, am besten
// begleitet mit tips“): nach dem Anmelden Vorhaben wählen, dann richtet ein Knopf Programme und Modelle ein, schaltet um und
// rechnet ein Probebild. Danach „Kosten im Griff“: an ruhende Server erinnern, mit dem API-Schlüssel des Anbieters von selbst
// einfrieren und starten. Server: remote_auto.py, remote_watch.py, remote_provider.py.
import { useEffect, useMemo, useState } from 'react'
import { api, type RemoteAutoPlan, type RemoteServer, type SetupModel, type SetupTask } from '../api'
import { fmtClock, fmtGb } from '../flow/time'
import { t } from '../i18n'
import { focusTokenField, hfGuideUrl } from './GatedNotice'
import { fmtDuration, taskText } from './HardwareInfo'
import { NumSlider } from './NumSlider'
import { money, remoteChanged, useRemote } from './RemoteGpu'

const message = (e: unknown) => (e instanceof Error ? e.message : String(e))
const took = (s: number) => (s < 60 ? `${Math.max(1, Math.round(s))} s` : `${fmtClock(s)} min`)
const clock = (at: number) => new Date(at * 1000).toLocaleTimeString(t('de-DE', 'en-GB'), { hour: '2-digit', minute: '2-digit' })

// ------------------------------------------------------------------------------------------------------ Mieten

/** Vor dem ersten Anmelden: der ganze Weg in vier Schritten */
export function RemoteWay({ onProviders }: { onProviders: () => void }) {
  return (
    <div className="remote-way">
      <b>{t('So geht es', 'How it works')}</b>
      <ol>
        <li>{t('Server mieten, nach Stunden bezahlt: Linux (Ubuntu 22.04 oder 24.04) mit NVIDIA-Karte, 24 oder 32 GB Grafikspeicher, 32 GB Arbeitsspeicher und mindestens 150 GB Platte. Für kurze Videos reichen 16 GB Grafikspeicher. Wichtig ist voller SSH-Zugang. ',
          'Rent a server, paid by the hour: Linux (Ubuntu 22.04 or 24.04) with an NVIDIA card, 24 or 32 GB of graphics memory, 32 GB of RAM and at least 150 GB of disk. For short videos 16 GB of graphics memory are enough. Full SSH access is a must. ')}
        <button type="button" className="link-btn" onClick={onProviders}>{t('Anbieter ansehen', 'See providers')}</button></li>
        <li>{t('SSH-Befehl und Passwort des Anbieters unten eintragen. NVAI-open prüft den Server und legt dort seinen eigenen Schlüssel ab.',
          'Enter the provider’s SSH command and password below. NVAI-open checks the server and stores its own key there.')}</li>
        <li>{t('Vorhaben wählen. Programme, Modelle, Umschalten und ein Probebild macht NVAI-open von selbst.',
          'Choose what you want to make. NVAI-open does the rest by itself: programs, models, switching over and a test image.')}</li>
        <li>{t('Rechnen wie sonst auch. Bist du fertig, den Server beim Anbieter einfrieren oder kündigen, sonst kostet er weiter.',
          'Compute as usual. When you are done, freeze or cancel the server at the provider, otherwise it keeps costing money.')}</li>
      </ol>
    </div>
  )
}

// ------------------------------------------------------------------------------------------------- Einrichten

const STEP: Record<string, string> = {
  program: t('Programme auf dem Server', 'Programs on the server'),
  models: t('Modelle laden', 'Download the models'),
  switch: t('Auf den Server umschalten', 'Switch over to the server'),
  test: t('Probebild rechnen', 'Compute a test image'),
}

// Was beim jeweiligen Schritt gerade nützt; wechselt alle 14 Sekunden
const TIPS: Record<string, string[]> = {
  program: [
    t('Du kannst dieses Fenster schließen. Der Server lädt weiter, und NVAI-open macht im Hintergrund die nächsten Schritte.', 'You can close this window. The server keeps downloading, and NVAI-open does the next steps in the background.'),
    t('Alles liegt auf dem Server in einem eigenen Ordner. Was dein Anbieter schon installiert hat, bleibt unberührt.', 'Everything goes into a folder of its own on the server. Whatever your provider has preinstalled stays untouched.'),
    t('Deine Projekte bleiben auf diesem PC. Zum Server gehen je Auftrag nur Prompt, Bilder und Ton, danach werden sie dort gelöscht.', 'Your projects stay on this PC. Per job only the prompt, images and sound go to the server, and they are deleted there afterwards.'),
  ],
  models: [
    t('Der Server lädt die Modelle selbst, deine Internetleitung bleibt frei.', 'The server downloads the models itself; your own internet connection stays free.'),
    t('Die Modelle bleiben auf der Platte des Servers, auch wenn du ihn einfrierst. Erst beim Kündigen sind sie weg.', 'The models stay on the server’s disk, even when you freeze it. They are only gone once you cancel the server.'),
    t('Dein Hugging-Face-Token verlässt diesen PC nicht. Der Server bekommt nur einen Link, der kurz gilt.', 'Your Hugging Face token never leaves this PC. The server only gets a link that is valid for a short time.'),
    t('Weitere Modelle kannst du später unter „Modelle und Speicher“ dazuladen oder dort löschen.', 'You can add more models later under “Models and storage”, or delete them there.'),
  ],
  switch: [t('Oben in der Speicher-Anzeige schaltest du jederzeit mit einem Klick zwischen diesem PC und dem Server um.', 'In the memory display at the top you can switch between this PC and the server at any time with one click.')],
  test: [
    t('Das erste Bild dauert am längsten, weil das Modell noch in den Grafikspeicher muss. Danach geht es deutlich schneller.', 'The first image takes longest because the model still has to go into the graphics memory. After that it is much faster.'),
    t('Szenen und Projekte zeigen, auf welchem Server sie rechnen.', 'Scenes and projects show which server they compute on.'),
  ],
}

function Tip({ step }: { step: string }) {
  const [n, setN] = useState(0)
  const list = TIPS[step] ?? []
  useEffect(() => {
    setN(0)
    if (list.length < 2) return
    const timer = setInterval(() => setN((v) => v + 1), 14000)
    return () => clearInterval(timer)
  }, [step])
  return list.length ? <p className="ra-tip small"><b>{t('Tipp:', 'Tip:')}</b> {list[n % list.length]}</p> : null
}

/** Von „angemeldet“ bis „rechnet“: Vorhaben, ein Knopf, Fortschritt, Probebild */
export function RemoteAuto({ server: s, onClose }: { server: RemoteServer; onClose?: () => void }) {
  const [again, setAgain] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const run = async (work: () => Promise<unknown>) => {
    setBusy(true)
    setError(null)
    try {
      await work()
      setAgain(false)
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
      remoteChanged()
    }
  }
  const a = s.auto
  const start = (models: string[]) => run(() => api.remoteAutoStart(s.id, models))
  if (!a || again) {
    return <Choose server={s} busy={busy} error={error} chosen={a?.models} onStart={start} onBack={again ? () => setAgain(false) : onClose} />
  }
  if (a.state === 'done') {
    return (
      <div className="ra-box ra-done" role="status">
        <b>{t(`Fertig: „${s.name}“ rechnet für dich.`, `Done: “${s.name}” computes for you.`)}</b>
        <div className="ra-result">
          {a.image && <img src={a.image} alt={t('Das Probebild vom Server', 'The test image from the server')} />}
          <ul>
            {a.seconds != null && <li>{t(`Probebild in ${took(a.seconds)}, samt Laden des Modells.`, `Test image in ${took(a.seconds)}, including loading the model.`)}</li>}
            <li>{t('Ab jetzt im Studio oder unter „Generieren“ wie gewohnt arbeiten, nur rechnet der Server.', 'Now work in the Studio or under “Generate” as usual; only the server does the computing.')}</li>
            <li>{t('Zurück auf diesen PC: oben in der Speicher-Anzeige „Dieser PC“.', 'Back to this PC: “This PC” in the memory display at the top.')}</li>
            <li>{s.power ? t('Er kostet, solange er läuft. Unten kannst du ihn von selbst einfrieren lassen.', 'It costs money as long as it runs. Below you can have it frozen automatically.')
              : t('Er kostet, solange er läuft. Bist du fertig, halte ihn beim Anbieter an.', 'It costs money as long as it runs. When you are done, stop it at the provider.')}</li>
          </ul>
        </div>
        <button type="button" className="btn small" disabled={busy} onClick={() => run(() => api.remoteAutoStop(s.id))}>{t('Verstanden', 'Got it')}</button>
      </div>
    )
  }
  const now = a.steps.find((x) => x.status === 'running')
  return (
    <div className="ra-box">
      <b>{a.state === 'running' ? t('Der Server wird eingerichtet', 'The server is being set up')
        : a.state === 'error' ? t('Das Einrichten ist stehen geblieben', 'The setup has stopped')
          : t('Das Einrichten wurde unterbrochen', 'The setup was interrupted')}</b>
      {a.steps.length > 0 && (
        <ol className="ra-steps">
          {a.steps.map((x) => (
            <li key={x.id} className={x.status}>
              <span className="ra-mark" aria-hidden>{x.status === 'done' ? '✓' : x.status === 'error' ? '!' : ''}</span>
              <span className="ra-text">
                <span>{STEP[x.id]}{x.status === 'done' && !!x.seconds && x.seconds > 2 && <span className="muted small"> {took(x.seconds)}</span>}</span>
                {x.status === 'running' && (
                  <>
                    <span className="progress"><span className="bar" style={{ width: `${Math.round(x.progress * 100)}%` }} /></span>
                    {x.text && <span className="muted small">{x.text}</span>}
                  </>
                )}
              </span>
            </li>
          ))}
        </ol>
      )}
      {a.error && <span className="error small ra-error" role="alert">{a.error}</span>}
      {error && <span className="error small" role="alert">{error}</span>}
      {now && <Tip step={now.id} />}
      {a.state !== 'running' && <span className="muted small">{t('Was fertig ist, bleibt. Es geht dort weiter, wo es stehen blieb.', 'What is finished stays. It goes on where it stopped.')}</span>}
      <span className="card-change-actions">
        {a.state === 'running'
          ? <button type="button" className="btn small" disabled={busy} onClick={() => run(() => api.remoteAutoStop(s.id))}>{t('Anhalten', 'Stop')}</button>
          : (
            <>
              <button type="button" className="btn small primary" disabled={busy} onClick={() => start(a.models)}>{busy ? t('Startet …', 'Starting …') : t('Weiter', 'Continue')}</button>
              <button type="button" className="btn small" disabled={busy} onClick={() => setAgain(true)}>{t('Andere Modelle wählen', 'Choose other models')}</button>
            </>
          )}
      </span>
    </div>
  )
}

function Choose({ server: s, busy, error, chosen, onStart, onBack }: {
  server: RemoteServer
  busy: boolean
  error: string | null
  /** Beim letzten Mal gewählte Modelle */
  chosen?: string[]
  onStart: (models: string[]) => void
  onBack?: () => void
}) {
  const [plan, setPlan] = useState<RemoteAutoPlan | null>(null)
  const [failed, setFailed] = useState<string | null>(null)
  const [on, setOn] = useState<string[]>([])
  const [other, setOther] = useState<Record<string, string>>({})
  const load = () => {
    setFailed(null)
    api.remoteAutoPlan(s.id).then((p) => {
      setPlan(p)
      setOn((v) => (v.length ? v : chosen?.length ? p.tasks.filter((x) => x.model && chosen.includes(x.model.id)).map((x) => x.task) : p.suggested))
    }).catch((e) => setFailed(message(e)))
  }
  useEffect(load, [s.id])
  // Zurück von Hugging Face (Lizenz angenommen, Token eingetragen): neu nachsehen
  useEffect(() => {
    window.addEventListener('focus', load)
    return () => window.removeEventListener('focus', load)
  }, [s.id])
  const modelOf = (x: SetupTask): SetupModel | null => [x.model, ...(x.alternatives ?? [])].find((m) => m?.id === other[x.task]) ?? x.model
  const picked = useMemo(() => {
    const out = new Map<string, SetupModel>()
    for (const x of plan?.tasks ?? []) {
      const m = on.includes(x.task) ? modelOf(x) : null
      if (m) out.set(m.id, m)
    }
    return [...out.values()]
  }, [plan, on, other])
  if (!plan) return failed ? <span className="error small" role="alert">{failed}</span> : <span className="muted small">{t('Suche passende Modelle für diese Karte …', 'Looking for models that fit this card …')}</span>
  const need = plan.program_gb + picked.reduce((n, m) => n + m.missing_gb, 0)
  const blocked = picked.filter((m) => !m.installed && m.gated.length > 0)
  const full = need > plan.free_gb - 1
  return (
    <div className="ra-box">
      <b>{t('Was möchtest du auf dem Server machen?', 'What do you want to make on the server?')}</b>
      <div className="ra-tasks">
        {plan.tasks.map((x) => {
          const m = modelOf(x)
          const active = on.includes(x.task)
          const free = m && m.gated.length > 0 && !m.installed ? (x.alternatives ?? []).find((y) => y.gated.length === 0) : undefined
          return (
            <div key={x.task} className="ra-task">
              <label>
                <input type="checkbox" checked={active && !!m} disabled={!m || busy}
                  onChange={(e) => setOn((v) => (e.target.checked ? [...v, x.task] : v.filter((k) => k !== x.task)))} />
                <span>{x.title}</span>
              </label>
              <span className="muted small">
                {m ? [m.name, m.installed ? t('schon auf dem Server', 'already on the server') : fmtGb(m.missing_gb), m.estimate ? `${fmtDuration(m.estimate.seconds)} ${taskText(m.estimate.task)}` : ''].filter(Boolean).join(' · ')
                  : x.reason}
              </span>
              {active && m && m.gated.length > 0 && !m.installed && (
                <span className="small ra-gated">
                  {t('Vorher einmal die Lizenz annehmen: ', 'Accept the license once first: ')}
                  {m.gated.map((r) => <a key={r} href={`https://huggingface.co/${r}`} target="_blank" rel="noreferrer">{r} ↗ </a>)}
                  <button type="button" className="link-btn small" onClick={focusTokenField}>{t('Token eintragen', 'Enter the token')}</button>
                  {' '}(<a href={hfGuideUrl()} target="_blank" rel="noreferrer">{t('Anleitung', 'guide')} ↗</a>)
                  {free && <>. {t('Ohne Konto: ', 'Without an account: ')}<button type="button" className="link-btn small" onClick={() => setOther((v) => ({ ...v, [x.task]: free.id }))}>{t(`${free.name} nehmen`, `use ${free.name}`)}</button></>}
                </span>
              )}
            </div>
          )
        })}
      </div>
      <span className={full ? 'warn-text small' : 'muted small'}>
        {full ? t(`Zu viel für die Platte: nötig sind ${fmtGb(need)}, frei sind ${fmtGb(plan.free_gb)}.`, `Too much for the disk: ${fmtGb(need)} needed, ${fmtGb(plan.free_gb)} free.`)
          : t(`Der Server lädt zusammen ${fmtGb(need)}, frei sind dort ${fmtGb(plan.free_gb)}. Deine Internetleitung bleibt frei.`,
            `The server downloads ${fmtGb(need)} in total; ${fmtGb(plan.free_gb)} are free there. Your own internet connection stays free.`)}
      </span>
      {error && <span className="error small" role="alert">{error}</span>}
      <span className="card-change-actions">
        <button type="button" className="btn primary" disabled={busy || !picked.length || blocked.length > 0 || full || !s.driver_ok} onClick={() => onStart(picked.map((m) => m.id))}>
          {busy ? t('Startet …', 'Starting …') : t('Alles automatisch einrichten', 'Set everything up automatically')}
        </button>
        {onBack && <button type="button" className="btn" disabled={busy} onClick={onBack}>{t('Zurück', 'Back')}</button>}
      </span>
      <span className="muted small">{t('Danach laufen Programme, Modelle, Umschalten und ein Probebild von selbst nacheinander.', 'After that, programs, models, switching over and a test image run one after another by themselves.')}</span>
    </div>
  )
}

// --------------------------------------------------------------------------------------------- Kosten im Griff

const STATUS: Record<string, string> = {
  running: t('läuft', 'running'), frozen: t('eingefroren', 'frozen'), stopped: t('angehalten', 'stopped'), pending: t('startet', 'starting'),
}

/** Erinnern, von selbst einfrieren und starten. Ohne Anbindung an den Anbieter bleibt es beim Erinnern. */
export function RemotePower({ server: s }: { server: RemoteServer }) {
  const [key, setKey] = useState('')
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const p = s.power
  const who = s.provider_name ?? ''
  const run = async (what: string, work: () => Promise<unknown>) => {
    setBusy(what)
    setError(null)
    try {
      await work()
      setKey('')
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(null)
      remoteChanged()
    }
  }
  const remind = (
    <label className="check"><input type="checkbox" checked={!!s.remind} disabled={busy != null}
      onChange={(e) => run('auto', () => api.updateRemote(s.id, { remind: e.target.checked }))} />
      <span>{t('Erinnern, wenn dort 20 Minuten nichts gerechnet hat', 'Remind me when nothing has computed there for 20 minutes')}</span></label>
  )
  if (!p) {
    return (
      <div className="ra-power">
        {remind}
        <span className="muted small">{t('Er kostet, solange er läuft. Anhalten geht nur beim Anbieter', 'It costs money as long as it runs. You can only stop it at the provider')}
          {s.manage_url ? <>: <a href={s.manage_url} target="_blank" rel="noreferrer">{who} ↗</a></> : '.'}</span>
        {error && <span className="error small" role="alert">{error}</span>}
      </div>
    )
  }
  const asleep = p.asleep && !s.connected ? p.asleep : null
  const running = s.connected || (p.status === 'running' && !asleep)
  // Antwortet er nicht und fehlt der Schlüssel, steht hier die Lösung: aufgeklappt zeigen
  const help = !p.key && !s.connected && !!s.error
  const rest = s.price_h && p.frozen_pct ? money(s.price_h * p.frozen_pct / 100, s.currency) : null
  return (
    <details className="ra-power" open={!!asleep || help || undefined}>
      <summary>{t('Kosten im Griff: von selbst einfrieren und starten', 'Costs under control: freeze and start automatically')}
        {p.key && <span className="muted small"> · {[p.auto_freeze_min ? t(`friert nach ${p.auto_freeze_min} min Ruhe ein`, `freezes after ${p.auto_freeze_min} min of rest`) : '', p.status ? `${who}: ${STATUS[p.status] ?? p.status}` : ''].filter(Boolean).join(' · ')}</span>}
      </summary>
      {asleep && (
        <p className="small">{asleep.why === 'idle' ? t(`Um ${clock(asleep.at)} eingefroren, weil dort nichts mehr rechnete.`, `Frozen at ${clock(asleep.at)} because nothing was computing there any more.`)
          : asleep.why === 'exit' ? t(`Um ${clock(asleep.at)} beim Beenden von NVAI-open eingefroren.`, `Frozen at ${clock(asleep.at)} when NVAI-open was closed.`)
            : asleep.why === 'provider' ? t(`Bei ${who} eingefroren oder angehalten.`, `Frozen or stopped at ${who}.`)
              : t(`Um ${clock(asleep.at)} eingefroren.`, `Frozen at ${clock(asleep.at)}.`)}
        {' '}{p.auto_start ? t('Der nächste Auftrag startet ihn wieder.', 'The next job starts it again.') : ''}</p>
      )}
      {p.key ? (
        <>
          <label className="check"><input type="checkbox" checked={!!p.auto_freeze_min} disabled={busy != null}
            onChange={(e) => run('auto', () => api.updateRemote(s.id, { auto_freeze_min: e.target.checked ? 45 : null }))} />
            {t('Einfrieren, wenn dort nichts mehr rechnet, auch beim Beenden von NVAI-open', 'Freeze it when nothing is computing there any more, also when NVAI-open is closed')}</label>
          {!!p.auto_freeze_min && (
            <NumSlider name={t('Minuten ohne Arbeit', 'Minutes without work')} value={p.auto_freeze_min} min={10} max={180} step={5} hardMax={720} reset={45} unit=" min"
              onChange={(v) => run('auto', () => api.updateRemote(s.id, { auto_freeze_min: v }))} />
          )}
          <label className="check"><input type="checkbox" checked={p.auto_start} disabled={busy != null}
            onChange={(e) => run('auto', () => api.updateRemote(s.id, { auto_start: e.target.checked }))} />
            {t('Von selbst starten, wenn ein Auftrag dorthin geht (dauert gut zwei Minuten)', 'Start it automatically when a job goes there (takes a good two minutes)')}</label>
          {!p.auto_freeze_min && remind}
          <span className="muted small">{rest && t(`Eingefroren kostet er noch ${rest} je Stunde. `, `Frozen it still costs ${rest} per hour. `)}
            {t('Nach dem Einfrieren ruht er etwa 15 Minuten, erst dann startet er wieder; ein Auftrag wartet so lange. Seine Karte gibt er dabei frei: Ist beim Starten keine da, dauert es länger. Beende NVAI-open, bevor du den PC ausschaltest; nach einem Absturz sieh beim Anbieter nach.',
              'After freezing it rests for about 15 minutes before it can start again; a job waits that long. It also gives its card back: if none is free when it starts, that takes longer. Close NVAI-open before you switch the PC off; after a crash, look at the provider.')}</span>
          <span className="card-change-actions">
            {running
              ? <button type="button" className="btn small" disabled={busy != null} onClick={() => run('off', () => api.remotePower(s.id, false))}>{busy === 'off' ? t('Friert ein …', 'Freezing …') : t('Jetzt einfrieren', 'Freeze now')}</button>
              : <button type="button" className="btn small primary" disabled={busy != null} onClick={() => run('on', () => api.remotePower(s.id, true))}>
                {busy === 'on' ? t('Startet, gut zwei Minuten …', 'Starting, a good two minutes …') : s.price_h ? t(`Starten (${money(s.price_h, s.currency)}/h)`, `Start (${money(s.price_h, s.currency)}/h)`) : t('Starten', 'Start')}</button>}
            <button type="button" className="btn small ghost" disabled={busy != null} onClick={() => run('key', () => api.remoteProviderKey(s.provider ?? '', ''))}>{t('Schlüssel vergessen', 'Forget the key')}</button>
          </span>
        </>
      ) : (
        <>
          <p className="small">{t(`Mit deinem API-Schlüssel friert NVAI-open den Server bei ${who} ein, wenn nichts mehr rechnet, und startet ihn beim nächsten Auftrag. Einen neuen Port nach dem Auftauen trägt es selbst nach. `,
            `With your API key NVAI-open freezes the server at ${who} when nothing is computing any more, and starts it for the next job. It also picks up a new port after thawing. `)}
          <a href={p.key_url} target="_blank" rel="noreferrer">{t('Schlüssel erstellen (READ + WRITE) ↗', 'Create a key (READ + WRITE) ↗')}</a></p>
          <form className="ra-key" onSubmit={(e) => { e.preventDefault(); void run('key', async () => { await api.remoteProviderKey(s.provider ?? '', key); await api.updateRemote(s.id, { auto_freeze_min: 45 }) }) }}>
            <input type="password" value={key} onChange={(e) => setKey(e.target.value)} placeholder={t('API-Schlüssel', 'API key')} aria-label={t('API-Schlüssel', 'API key')} autoComplete="off" spellCheck={false} />
            <button type="submit" className="btn small primary" disabled={busy != null || key.trim().length < 10}>{busy === 'key' ? t('Prüfe …', 'Checking …') : t('Prüfen und merken', 'Check and keep')}</button>
          </form>
          <span className="muted small">{t(`Er bleibt verschlüsselt auf diesem PC und geht nur an ${who}. NVAI-open mietet und kündigt damit nichts.`,
            `It stays encrypted on this PC and only goes to ${who}. NVAI-open does not rent or cancel anything with it.`)}</span>
          {remind}
        </>
      )}
      {error && <span className="error small" role="alert">{error}</span>}
    </details>
  )
}

/** Hinweis über der ganzen App: Der Server läuft und kostet, aber dort rechnet nichts mehr */
export function RemoteIdle() {
  const [state] = useRemote()
  const [busy, setBusy] = useState(false)
  const s = state?.servers.find((x) => x.idle)
  const i = s?.idle
  if (!s || !i) return null
  const act = async (work: () => Promise<unknown>) => {
    setBusy(true)
    await work().catch(() => { /* der Stand danach zeigt es */ })
    setBusy(false)
    remoteChanged()
  }
  const cost = i.cost != null ? money(i.cost, s.currency) : null
  return (
    <div className="topnotice conn remote-idle" role="status">
      <span>{t(`Auf „${s.name}“ rechnet seit ${i.minutes} Minuten nichts${cost ? `, das kostete bisher ${cost}` : ''}.`, `Nothing has computed on “${s.name}” for ${i.minutes} minutes${cost ? `; that cost ${cost} so far` : ''}.`)}
        {i.freeze_at ? t(` NVAI-open friert ihn um ${clock(i.freeze_at)} ein.`, ` NVAI-open freezes it at ${clock(i.freeze_at)}.`) : ''}</span>
      {s.power?.key ? <button type="button" className="btn small primary" disabled={busy} onClick={() => act(() => api.remotePower(s.id, false))}>{busy ? t('Moment …', 'One moment …') : t('Jetzt einfrieren', 'Freeze now')}</button>
        : s.manage_url && <a className="btn small primary" href={s.manage_url} target="_blank" rel="noreferrer">{t(`Bei ${s.provider_name} anhalten ↗`, `Stop it at ${s.provider_name} ↗`)}</a>}
      <button type="button" className="btn small" disabled={busy} onClick={() => act(() => api.remoteKeep(s.id))}>{t('Noch nicht', 'Not yet')}</button>
      {!i.freeze_at && <button type="button" className="btn small ghost" disabled={busy} onClick={() => act(() => api.updateRemote(s.id, { remind: false }))}>{t('Nicht mehr erinnern', 'Do not remind me')}</button>}
    </div>
  )
}
