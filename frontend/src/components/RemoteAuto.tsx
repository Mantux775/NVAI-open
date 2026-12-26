// Remote-GPU von selbst (seit 1.12.0; Nutzer 25.12.2026: „remote gpu muss automatisch funktionieren, bei einem user, am besten
// begleitet mit tips“): nach dem Anmelden Vorhaben wählen, dann richtet ein Knopf Programme und Modelle ein, schaltet um und
// rechnet ein Probebild. Danach „Kosten im Griff“: an ruhende Server erinnern, mit dem API-Schlüssel des Anbieters von selbst
// anhalten und starten. Server: remote_auto.py, remote_watch.py, remote_provider.py.
import { useEffect, useMemo, useState } from 'react'
import { api, type RemoteAutoPlan, type RemoteServer, type SetupModel, type SetupTask } from '../api'
import { fmtClock, fmtGb } from '../flow/time'
import { t } from '../i18n'
import { focusTokenField, hfGuideUrl } from './GatedNotice'
import { fmtDuration, taskText } from './HardwareInfo'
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
        <li>{t('Rechnen wie sonst auch. Bist du fertig, den Server beim Anbieter anhalten oder kündigen, sonst kostet er weiter.',
          'Compute as usual. When you are done, stop or cancel the server at the provider, otherwise it keeps costing money.')}</li>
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
    t('Die Modelle bleiben auf der Platte des Servers, auch wenn du ihn anhältst. Erst beim Kündigen sind sie weg.', 'The models stay on the server’s disk, even when you stop it. They are only gone once you cancel the server.'),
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
            <li>{s.power ? t('Er kostet, solange er läuft. Bist du fertig, halte ihn unten an.', 'It costs money as long as it runs. When you are done, stop it below.')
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

/** Regeln, die man kennen muss, bevor man anhält und startet: aus den Bedingungen (4.3 bis 4.8), der Seite über die Zustände (beide
 *  gelesen am 26.12.2026) und der Sperrmeldung des Anbieters. NVAI-open friert nie ein und bietet es nicht an (Nutzer 26.12.2026) */
const RULES: Record<string, { url: string; short: string; list: string[] }> = {
  trooper: { url: 'https://www.trooper.ai/terms',
    // auch in der Erinnerung (Nutzer 26.12.2026: „auch in den Hinweisen sollte es regeln Hinweiss geben“)
    short: t('Friere ihn dort besser nicht ein: Nach dem dritten Mal in drei Stunden bleibt er zwölf Stunden gesperrt.',
      'Better not freeze it there: after the third time within three hours it stays blocked for twelve.'),
    list: [
    t('Angehalten bleibt die Karte für dich reserviert, der Server startet schnell wieder und kostet bei Abrechnung nach Stunden 35 %. Nach sechs Tagen am Stück darf der Anbieter ihn selbst einfrieren.',
      'Stopped, the card stays reserved for you, the server starts again quickly and costs 35 % when billed by the hour. After six days in a row the provider may freeze it itself.'),
    t('Eingefroren kostet er nur 10 %, aber nach drei Starts daraus in drei Stunden, oder neun in zwölf, bleibt er zwölf Stunden gesperrt. NVAI-open friert deshalb nie ein und bietet es nicht an.',
      'Frozen it costs only 10 %, but after three starts from frozen within three hours, or nine within twelve, it stays blocked for twelve hours. That is why NVAI-open never freezes it and does not offer it.'),
    t('Port-Scans sind verboten, und wer Server oft löscht oder zurücksetzt, kann sein Konto verlieren. Lösche ihn also nicht, um eine Sperre zu umgehen.',
      'Port scans are forbidden, and deleting or resetting servers often can cost you your account. So do not delete one to get around a block.'),
  ] },
}

function Rules({ provider, who }: { provider?: string | null; who: string }) {
  const r = RULES[provider ?? '']
  if (!r) return null
  return (
    <div className="ra-rules">
      <b>{t(`Regeln von ${who}`, `Rules of ${who}`)}</b>
      <ul>{r.list.map((x) => <li key={x}>{x}</li>)}</ul>
      <a className="small" href={r.url} target="_blank" rel="noreferrer">{t('Bedingungen des Anbieters ↗', 'Terms of the provider ↗')}</a>
    </div>
  )
}

/** Rückfrage vor dem Anhalten (Nutzer 26.12.2026: „beim stop sollte es mich warnen es nicht zu oft zu tun“). Eine Zahl nennt Trooper.AI
 *  nur fürs Auftauen (RULES), wegen „misuse“ gesperrt hat es uns aber schon einmal */
function StopAsk({ server: s, busy, onStop, onCancel }: { server: RemoteServer; busy: boolean; onStop: (warned: boolean) => void; onCancel: () => void }) {
  const n = s.power?.stops ?? 0
  const [others, setOthers] = useState(!!s.others)
  useEffect(() => {
    let live = true
    api.remoteUse(s.id).then((u) => { if (live) setOthers(u.others > 0) }).catch(() => { /* nicht erreichbar: Dort rechnet niemand */ })
    return () => { live = false }
  }, [s.id])
  return (
    <>
      {others && <strong className="small error" role="alert">{t('Dort rechnet gerade ein anderes NVAI-open. Anhalten bricht dessen Lauf ab.', 'Another NVAI-open is computing there right now. Stopping cuts off its run.')}</strong>}
      <span className="small">{t('Halte ihn nicht zu oft an: Häufiges Anhalten und Starten kann der Anbieter als Missbrauch werten und den Server sperren. In einer kurzen Pause lass ihn lieber laufen.',
        'Do not stop it too often: the provider can take frequent stopping and starting for misuse and block the server. In a short break, better let it run.')}
        {n > 0 && <b className="warn-text"> {n === 1 ? t('In den letzten drei Stunden hast du ihn schon einmal angehalten.', 'You have already stopped it once within the last three hours.')
          : t(`In den letzten drei Stunden hast du ihn schon ${n}-mal angehalten.`, `You have already stopped it ${n} times within the last three hours.`)}</b>}</span>
      <button type="button" className="btn small primary" autoFocus disabled={busy} onClick={onCancel}>{t('Weiterlaufen lassen', 'Keep it running')}</button>
      <button type="button" className="btn small" disabled={busy} onClick={() => onStop(others)}>{busy ? t('Hält an …', 'Stopping …') : t('Trotzdem anhalten', 'Stop it anyway')}</button>
    </>
  )
}

/** Erinnern, für einen Auftrag starten, auf Klick anhalten (nie von selbst, nie einfrieren). Ohne Anbindung an den Anbieter bleibt es beim Erinnern. */
export function RemotePower({ server: s }: { server: RemoteServer }) {
  const [key, setKey] = useState('')
  const [busy, setBusy] = useState<string | null>(null)
  const [asking, setAsking] = useState(false)
  const [open, setOpen] = useState(false)
  /** wait: Der Anbieter lässt den Server nur ruhen oder sperrt den Start für eine Weile, es ist nichts kaputt */
  const [error, setError] = useState<{ text: string; wait: boolean } | null>(null)
  const p = s.power
  const who = s.provider_name ?? ''
  const problem = error && <span className={error.wait ? 'small warn-text' : 'error small'} role={error.wait ? 'status' : 'alert'}>{error.text}</span>
  const run = async (what: string, work: () => Promise<unknown>) => {
    setBusy(what)
    setError(null)
    try {
      await work()
      setKey('')
    } catch (e) {
      setError({ text: message(e), wait: ['resting', 'limit'].includes((e as { code?: string }).code ?? '') })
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
        {problem}
      </div>
    )
  }
  const asleep = p.asleep && !s.connected ? p.asleep : null
  const running = s.connected || (p.status === 'running' && !asleep)
  // Antwortet er nicht und fehlt der Schlüssel, steht hier die Lösung: aufgeklappt zeigen
  const help = !p.key && !s.connected && !!s.error
  const rest = s.price_h && p.stopped_pct ? money(s.price_h * p.stopped_pct / 100, s.currency) : null
  return (
    <details className="ra-power" open={!!asleep || help || open || undefined} onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>{t('Kosten im Griff: erinnern, starten, anhalten', 'Costs under control: remind, start, stop')}
        {p.key && p.status && <span className="muted small"> · {who}: {STATUS[p.status] ?? p.status}</span>}
      </summary>
      {asleep && (
        <p className="small">{p.starting ? t('Er startet gerade, das dauert meist zwei bis drei Minuten.', 'It is starting, that usually takes two to three minutes.') : <>{asleep.why !== 'provider' ? asleep.state === 'stopped' ? t(`Seit ${clock(asleep.at)} angehalten.`, `Stopped since ${clock(asleep.at)}.`) : t(`Seit ${clock(asleep.at)} eingefroren.`, `Frozen since ${clock(asleep.at)}.`)
          : asleep.state === 'stopped' ? t(`Bei ${who} angehalten.`, `Stopped at ${who}.`) : t(`Bei ${who} eingefroren.`, `Frozen at ${who}.`)}
        {' '}{p.blocked_until
          ? t(`Nach drei Starts aus dem Eingefrorenen in drei Stunden sperrt ${who} den nächsten: Er startet voraussichtlich ab ${clock(p.blocked_until)} wieder. Solange rechnet dieser PC, wenn du oben in der Speicher-Anzeige „Dieser PC“ wählst.`,
            `After three starts from frozen within three hours ${who} blocks the next one: it probably starts again from ${clock(p.blocked_until)}. Meanwhile this PC computes if you choose “This PC” in the memory display at the top.`)
          : p.auto_start ? t('Der nächste Auftrag startet ihn wieder.', 'The next job starts it again.') : ''}</>}</p>
      )}
      {running && p.blocked_until && (
        <p className="small warn-text">{t(`Das war der dritte Start aus dem Eingefrorenen in drei Stunden. Friere ihn bei ${who} jetzt nicht ein, sonst startet er erst ab etwa ${clock(p.blocked_until)} wieder.`,
          `That was the third start from frozen within three hours. Do not freeze it at ${who} now, otherwise it does not start again before about ${clock(p.blocked_until)}.`)}</p>
      )}
      {running && !p.blocked_until && p.starts === 2 && (
        <p className="small warn-text">{t(`In den letzten drei Stunden schon zweimal aus dem Eingefrorenen gestartet. Friere ihn bei ${who} nicht noch einmal ein: Nach dem dritten Start bleibt er bis zu zwölf Stunden gesperrt.`,
          `Started from frozen twice within the last three hours already. Do not freeze it at ${who} again: after the third start it stays blocked for up to twelve hours.`)}</p>
      )}
      {p.key ? (
        <>
          <label className="check"><input type="checkbox" checked={p.auto_start} disabled={busy != null}
            onChange={(e) => run('auto', () => api.updateRemote(s.id, { auto_start: e.target.checked }))} />
            {t('Von selbst starten, wenn ein Auftrag dorthin geht (dauert meist zwei bis drei Minuten)', 'Start it automatically when a job goes there (usually takes two to three minutes)')}</label>
          {remind}
          <span className="muted small">{t('Von selbst hält NVAI-open ihn nie an, auch nicht beim Beenden: Er läuft und kostet, bis du „Jetzt anhalten“ anklickst.',
            'NVAI-open never stops it by itself, not even when you close it: it runs and costs money until you click “Stop now”.')}
            {rest && t(` Angehalten kostet er noch ${rest} je Stunde, wenn nach Stunden abgerechnet wird.`, ` Stopped it still costs ${rest} per hour if it is billed by the hour.`)}
            {' '}{t('Brauchst du ihn nicht mehr, kündige ihn beim Anbieter.', 'If you no longer need it, cancel it at the provider.')}</span>
          <Rules provider={s.provider} who={who} />
          {running && asking ? (
            <span className="ra-stop" role="group" aria-label={t('Wirklich anhalten?', 'Really stop it?')}>
              <StopAsk server={s} busy={busy != null} onCancel={() => setAsking(false)}
                onStop={(warned) => run('off', () => api.remotePower(s.id, false, warned)).then(() => setAsking(false))} />
            </span>
          ) : <span className="card-change-actions">
            {running
              ? <button type="button" className="btn small" disabled={busy != null} onClick={() => setAsking(true)}>{t('Jetzt anhalten', 'Stop now')}</button>
              : <button type="button" className="btn small primary" disabled={busy != null} onClick={() => run('on', () => api.remotePower(s.id, true))}>
                {busy === 'on' ? t('Startet, meist zwei bis drei Minuten …', 'Starting, usually two to three minutes …') : s.price_h ? t(`Starten (${money(s.price_h, s.currency)}/h)`, `Start (${money(s.price_h, s.currency)}/h)`) : t('Starten', 'Start')}</button>}
            <button type="button" className="btn small ghost" disabled={busy != null} onClick={() => run('key', () => api.remoteProviderKey(s.provider ?? '', ''))}>{t('Schlüssel vergessen', 'Forget the key')}</button>
          </span>}
        </>
      ) : (
        <>
          <p className="small">{t(`Mit deinem API-Schlüssel startest du den Server bei ${who} von hier und hältst ihn hier wieder an; ein Auftrag dorthin startet ihn auch. Einen neuen Port trägt NVAI-open selbst nach. `,
            `With your API key you start and stop the server at ${who} from here; a job for it starts it, too. NVAI-open also picks up a new port by itself. `)}
          <a href={p.key_url} target="_blank" rel="noreferrer">{t('Schlüssel erstellen (READ + WRITE) ↗', 'Create a key (READ + WRITE) ↗')}</a></p>
          <form className="ra-key" onSubmit={(e) => { e.preventDefault(); void run('key', () => api.remoteProviderKey(s.provider ?? '', key)) }}>
            <input type="password" value={key} onChange={(e) => setKey(e.target.value)} placeholder={t('API-Schlüssel', 'API key')} aria-label={t('API-Schlüssel', 'API key')} autoComplete="off" spellCheck={false} />
            <button type="submit" className="btn small primary" disabled={busy != null || key.trim().length < 10}>{busy === 'key' ? t('Prüfe …', 'Checking …') : t('Prüfen und merken', 'Check and keep')}</button>
          </form>
          <span className="muted small">{t(`Er bleibt verschlüsselt auf diesem PC und geht nur an ${who}. NVAI-open mietet und kündigt damit nichts.`,
            `It stays encrypted on this PC and only goes to ${who}. NVAI-open does not rent or cancel anything with it.`)}</span>
          {remind}
          <Rules provider={s.provider} who={who} />
        </>
      )}
      {problem}
    </details>
  )
}

/** Hinweis über der ganzen App: Der Server läuft und kostet, aber dort rechnet nichts mehr */
export function RemoteIdle() {
  const [state] = useRemote()
  const [busy, setBusy] = useState(false)
  const [asking, setAsking] = useState(false)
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
  if (asking && s.power?.key) {
    return (
      <div className="topnotice conn remote-idle" role="group" aria-label={t('Wirklich anhalten?', 'Really stop it?')}>
        <StopAsk server={s} busy={busy} onCancel={() => setAsking(false)} onStop={(warned) => act(() => api.remotePower(s.id, false, warned)).then(() => setAsking(false))} />
      </div>
    )
  }
  return (
    <div className="topnotice conn remote-idle" role="status">
      <span>{t(`Auf „${s.name}“ rechnet seit ${i.minutes} Minuten nichts${cost ? `, das kostete bisher ${cost}` : ''}.`, `Nothing has computed on “${s.name}” for ${i.minutes} minutes${cost ? `; that cost ${cost} so far` : ''}.`)}
        {' '}{s.power?.key ? t('Er läuft weiter, bis du ihn anhältst.', 'It keeps running until you stop it.') : t('Er läuft weiter, bis du ihn beim Anbieter anhältst.', 'It keeps running until you stop it at the provider.')}
        {RULES[s.provider ?? ''] ? ` ${RULES[s.provider ?? ''].short}` : ''}</span>
      {s.power?.key ? <button type="button" className="btn small primary" disabled={busy} onClick={() => setAsking(true)}>{t('Jetzt anhalten', 'Stop now')}</button>
        : s.manage_url && <a className="btn small primary" href={s.manage_url} target="_blank" rel="noreferrer">{t(`Bei ${s.provider_name} anhalten ↗`, `Stop it at ${s.provider_name} ↗`)}</a>}
      <button type="button" className="btn small" disabled={busy} onClick={() => act(() => api.remoteKeep(s.id))}>{t('Noch nicht', 'Not yet')}</button>
      <button type="button" className="btn small ghost" disabled={busy} onClick={() => act(() => api.updateRemote(s.id, { remind: false }))}>{t('Nicht mehr erinnern', 'Do not remind me')}</button>
    </div>
  )
}
