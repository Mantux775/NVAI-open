// Aufklappreiter „Remote-GPU“ unter „Modelle“ (seit 1.12.0; Nutzer 25.12.2026: „eigentlich sollte remote gpu mit allen seinen
// funtionen in den eigenen aufklappreiter, da kommt in der zukunft noch mehr. auch die modelle mit ssd anzeige da rein“): Server
// anmelden, einrichten und wählen, Modelle und Speicher, Sicherheit, Anbieter. Der schnelle Wechsel bleibt zusätzlich im Menü der
// Speicher-Anzeige (RemoteGpu.tsx). Server: remote.py, remote_models.py.
import { useCallback, useEffect, useRef, useState } from 'react'
import { api, type RemoteServer, type RemoteState } from '../api'
import type { Downloads } from '../downloads'
import { t } from '../i18n'
import { cardName } from './GpuPicker'
import { money, OPEN_REMOTE, remoteChanged, remoteWanted, running, sleeping, useRemote, WhereChoice } from './RemoteGpu'
import { RemoteAuto, RemotePower, RemoteWay } from './RemoteAuto'
import { RemoteModels } from './RemoteModels'

const GUIDE = 'https://github.com/Mantux775/NVAI-open/blob/main/docs/'
type Pane = 'server' | 'models' | 'security' | 'providers'

/** Zugeklappt in einer Zeile: welcher Server, ob er rechnet, wie viel Platz er noch hat */
function summary(state: RemoteState): string {
  const s = state.servers.find((x) => x.id === state.active) ?? state.servers[0]
  if (!s) return t('nicht eingerichtet; für alles, was deine Karte nicht schafft', 'not set up; for everything your card cannot do')
  const card = cardName(s.card.name)
  const asleep = !s.connected && !!s.power?.asleep
  return [s.name, s.name.includes(card.replace('GeForce ', '')) ? '' : card, `${Math.round(s.card.vram_total_gb)} GB`,
    state.active !== s.id ? t('gerade nicht gewählt', 'not selected right now') : asleep ? t('gewählt', 'selected') : t('rechnet', 'computes'),
    s.connected ? t('verbunden', 'connected') : asleep ? sleeping(s) : t('nicht verbunden', 'not connected'),
    t(`${s.disk_free_gb} GB Platz`, `${s.disk_free_gb} GB of space`),
    state.servers.length > 1 ? t(`und ${state.servers.length - 1} weitere`, `and ${state.servers.length - 1} more`) : ''].filter(Boolean).join(' · ')
}

export function RemoteSection({ version, downloads }: { version: number; downloads: Downloads }) {
  const [state, reload] = useRemote(version)
  const [open, setOpen] = useState(remoteWanted)
  const [pane, setPane] = useState<Pane>('server')
  const [adding, setAdding] = useState(false)
  const [which, setWhich] = useState<string | null>(null)
  const [checking, setChecking] = useState<string[]>([])
  const box = useRef<HTMLElement>(null)

  useEffect(() => {
    const show = () => { setOpen(true); setTimeout(() => box.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 80) }
    if (remoteWanted()) show()
    window.addEventListener(OPEN_REMOTE, show)
    return () => window.removeEventListener(OPEN_REMOTE, show)
  }, [])

  const check = useCallback(async (id: string) => {
    setChecking((c) => [...c, id])
    await api.checkRemote(id).catch(() => { /* der Grund steht danach an der Karte (error) */ })
    setChecking((c) => c.filter((x) => x !== id))
    remoteChanged()
  }, [])
  // Beim Aufklappen verbinden und neu prüfen, was länger als zehn Minuten her ist (Nutzer: „es checkt ob mein confyui unsicher
  // ist“). Zugeklappt ruft NVAI-open einen vielleicht angehaltenen Server nie von selbst an.
  const loaded = !!state
  useEffect(() => {
    if (!open || !state) return
    for (const s of state.servers) {
      if (s.installing || s.auto?.state === 'running') continue
      // Angehalten oder eingefroren: dort gibt es nichts zu prüfen, nur beim Anbieter, ob er inzwischen wieder läuft
      if (s.power?.asleep) void api.remotePowerState(s.id).then(remoteChanged).catch(() => { /* ohne Schlüssel oder Netz bleibt der letzte Stand */ })
      else if (!s.connected || !s.checked || Date.now() / 1000 - s.checked > 600) void check(s.id)
    }
  }, [open, loaded, check])

  if (!state) return null
  const have = state.servers.length > 0
  const risky = state.servers.some((s) => s.open.length > 0)
  const server = state.servers.find((s) => s.id === which) ?? state.servers.find((s) => s.id === state.active) ?? state.servers[0]
  const panes: [Pane, string][] = [
    ['server', t('Server', 'Server')],
    ...(have ? [['models', t('Modelle und Speicher', 'Models and storage')]] as [Pane, string][] : []),
    ['security', t('Sicherheit', 'Security')],
    ['providers', t('Anbieter', 'Providers')],
  ]
  const now = panes.some(([id]) => id === pane) ? pane : 'server'
  return (
    <section className="panel folder-settings remote-section" ref={box}>
      <button className="folder-head" onClick={() => setOpen(!open)} aria-expanded={open}>
        <span className="folder-title">{t('Remote-GPU', 'Remote GPU')}</span>
        <span className="muted small folder-summary">{summary(state)}</span>
        {risky && <span className="warn-text small">⚠ {t('Server offen', 'Server is open')}</span>}
        <span className="muted">{open ? '▴' : '▾'}</span>
      </button>
      {open && (
        <div className="folder-body remote-body">
          <div className="filters remote-panes" role="tablist" aria-label={t('Remote-GPU', 'Remote GPU')}>
            {panes.map(([id, label]) => (
              <button key={id} type="button" role="tab" aria-selected={now === id} className={now === id ? 'tab active' : 'tab'} onClick={() => setPane(id)}>
                {id === 'security' && risky && <span className="warn-text">⚠ </span>}{label}
                {id === 'models' && now !== id && <i className="tab-dot" aria-hidden="true" />}
              </button>
            ))}
            <a className="small remote-guide" href={GUIDE + t('de/REMOTE_GPU.md', 'REMOTE_GPU.md')} target="_blank" rel="noreferrer">{t('Anleitung ↗', 'Guide ↗')}</a>
          </div>

          {(now === 'models' || now === 'security') && state.servers.length > 1 && (
            <div className="filters" role="group" aria-label={t('Welcher Server?', 'Which server?')}>
              {state.servers.map((s) => (
                <button key={s.id} type="button" className={s === server ? 'tab active' : 'tab'} aria-pressed={s === server} onClick={() => setWhich(s.id)}>{s.name}</button>
              ))}
            </div>
          )}

          {now === 'server' && (
            <>
              <p className="hint">
                {t('Reicht deine Grafikkarte nicht, rechnet ein gemieteter Server. NVAI-open und deine Projekte bleiben auf diesem PC, nur das Rechnen läuft dort.',
                  'When your graphics card is not enough, a rented server does the computing. NVAI-open and your projects stay on this PC; only the computing runs there.')}
              </p>
              {!have && <RemoteWay onProviders={() => setPane('providers')} />}
              {have && <WhereChoice state={state} />}
              {state.servers.map((s) => <ServerCard key={s.id} server={s} checking={checking.includes(s.id)} onCheck={() => check(s.id)} />)}
              <details className="remote-note">
                <summary>{t('Wichtiger Hinweis: Ist der Anbieter privat genug für dich, und welche Regeln hat er?', 'Important: is the provider private enough for you, and what are its rules?')}</summary>
                <ul>
                  <li>{t('Auf deinem PC bleibt alles bei dir, auf einem gemieteten Server nicht mehr. Prompts, Bilder, Aufnahmen und eigene LoRAs eines Auftrags gehen dorthin, und wer den Rechner betreibt, kommt technisch daran.',
                    'On your PC everything stays with you; on a rented server it no longer does. The prompts, pictures, recordings and own LoRAs of a job go there, and whoever runs the machine can technically get at them.')}</li>
                  <li>{t('Informiere dich vorher: Wem gehört der Rechner? In welchem Land steht er? Was sagt die Datenschutzerklärung, und gibt es einen Vertrag zur Auftragsverarbeitung (AVV)?',
                    'Inform yourself first: who owns the machine? Which country is it in? What does the privacy policy say, and is there a data processing agreement (DPA)?')}</li>
                  <li>{t('Fotos und Stimmen anderer Menschen nur hochladen, wenn sie einverstanden sind.',
                    'Upload photos and voices of other people only if they agree.')}</li>
                  <li>{t('Die Verbindung ist verschlüsselt (SSH). Dein Hugging-Face-Token verlässt diesen PC nicht.',
                    'The connection is encrypted (SSH). Your Hugging Face token never leaves this PC.')}</li>
                  <li>{t('Jeder Anbieter hat eigene Regeln. Lies sie, bevor du mietest: wie oft ein Server starten darf, was verboten ist und was ein angehaltener kostet.',
                    'Every provider has its own rules. Read them before you rent: how often a server may start, what is forbidden and what a stopped one costs.')}</li>
                  <li>{t('Trooper.AI zum Beispiel sperrt einen Server zwölf Stunden lang, wenn er in drei Stunden dreimal eingefroren und wieder gestartet wird, und verbietet Port-Scans. NVAI-open friert deshalb nie ein und bietet es auch nicht an; anhalten kannst du ihn von hier.',
                    'Trooper.AI, for example, blocks a server for twelve hours when it is frozen and started again three times within three hours, and it forbids port scans. That is why NVAI-open never freezes a server and does not offer it either; you can stop it from here.')}</li>
                  <li>{t('Der Server kostet, solange er läuft, auch wenn nichts rechnet. NVAI-open erinnert dich daran. Kündigen kannst du ihn nur beim Anbieter, anhalten dort auch.',
                    'The server costs money as long as it runs, even when nothing computes. NVAI-open reminds you of it. You can only cancel it at the provider, and stop it there too.')}</li>
                </ul>
              </details>
              {!have || adding
                ? <RegisterForm onDone={() => { setAdding(false); remoteChanged(); reload() }} onCancel={have ? () => setAdding(false) : undefined} />
                : (
                  <button type="button" className="btn small remote-add" onClick={() => setAdding(true)}>
                    {t('Weitere Remote-GPU anmelden …', 'Register another remote GPU …')}
                  </button>
                )}
            </>
          )}
          {now === 'models' && server && (server.ready
            ? <RemoteModels key={server.id} server={server} downloads={downloads} />
            : (
              <p className="hint">
                {t('Dieser Server ist noch nicht eingerichtet. ', 'This server is not set up yet. ')}
                <button type="button" className="link-btn" onClick={() => setPane('server')}>{t('Zum Einrichten', 'Set it up')}</button>
              </p>
            ))}
          {now === 'security' && <Security server={server} checking={!!server && checking.includes(server.id)} onCheck={() => server && check(server.id)} />}
          {now === 'providers' && (
            <div className="remote-hosters">
              <b>{t('Anbieter, die passen (niemand davon sponsert uns)', 'Providers that fit (none of them sponsors us)')}</b>
              <p className="muted small">{t('Eine Orientierung, keine Garantie. Gelesen auf den Seiten der Anbieter am 25.12.2026, Preise ändern sich. Nötig sind Linux, eine NVIDIA-Karte und voller SSH-Zugang.',
                'A starting point, not a guarantee. Read on the providers’ pages on 25 December 2026; prices change. You need Linux, an NVIDIA card and full SSH access.')}</p>
              <p className="small">{t('Jeder Anbieter hat eigene Regeln: wie oft ein Server starten darf, was verboten ist und was ein angehaltener kostet. Lies sie, bevor du mietest.',
                'Every provider has its own rules: how often a server may start, what is forbidden and what a stopped one costs. Read them before you rent.')}</p>
              <ul>
                {HOSTERS.map((h) => (
                  <li key={h.name}><a href={h.url} target="_blank" rel="noreferrer">{h.name} ↗</a> {h.text}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </section>
  )
}

/** Ist das ComfyUI auf dem Server für Fremde offen? (Nutzer 25.12.2026: „confyui und firewal müssen abgesichert werden … das soll
 *  auch in der anleitung auch in der NVAI einen hinweiss geben“, „es checkt ob mein confyui unsicher ist“, „firewall keine ip
 *  sperre weil die sich ja jede nacht ändert“) */
function Security({ server: s, checking, onCheck }: { server?: RemoteServer; checking: boolean; onCheck: () => void }) {
  const others = s?.services.filter((x) => !x.own) ?? []
  const own = s?.services.find((x) => x.own)
  const line = (key: string | number, ok: boolean, text: string) => (
    <li key={key} className={ok ? undefined : 'warn-text'} role={ok ? undefined : 'alert'}><span aria-hidden>{ok ? '✓' : '⚠'}</span> {text}</li>
  )
  return (
    <>
      {s && (
        <div className="remote-card remote-check">
          <div className="remote-card-head">
            <b>{s.services.some((x) => x.state === 'open')
              ? t('Nicht geschützt: Hier kommt jeder ohne Passwort hinein', 'Not protected: anyone can get in here without a password')
              : s.checked ? t('Geschützt: Kein ComfyUI antwortet ohne Passwort', 'Protected: no ComfyUI answers without a password') : t('Noch nicht geprüft', 'Not checked yet')}</b>
            <button type="button" className="btn small" disabled={checking} onClick={onCheck}>{checking ? t('Prüfe …', 'Checking …') : t('Jetzt prüfen', 'Check now')}</button>
          </div>
          <ul>
            {own?.state === 'open'
              ? line('own', false, t('Das ComfyUI von NVAI-open lauscht nach außen. Das sollte nie so sein: bitte oben „Server“ → „Neu prüfen“, danach melden.',
                'NVAI-open’s own ComfyUI listens to the outside. That should never happen: please use “Server” → “Check again” above, then report it.'))
              : line('own', true, own ? t('Das ComfyUI von NVAI-open ist nur über die verschlüsselte Verbindung dieses PCs erreichbar.', 'NVAI-open’s own ComfyUI is reachable only through this PC’s encrypted connection.')
                : t('Das ComfyUI von NVAI-open läuft gerade nicht. Rechnet es, ist es nur über die verschlüsselte Verbindung dieses PCs erreichbar.', 'NVAI-open’s own ComfyUI is not running right now. When it computes, it is reachable only through this PC’s encrypted connection.'))}
            {others.map((x) => line(x.port, x.state !== 'open', x.state === 'open'
              ? t(`${x.name} auf Port ${x.port} antwortet jedem ohne Passwort. Setze eines oder schalte es ab; NVAI-open braucht es nicht.`,
                `${x.name} on port ${x.port} answers anyone without a password. Set one or switch it off; NVAI-open does not need it.`)
              : x.state === 'login' ? t(`${x.name} auf Port ${x.port} verlangt eine Anmeldung.`, `${x.name} on port ${x.port} asks for a login.`)
                : t(`${x.name} auf Port ${x.port} ist nur vom Server selbst erreichbar.`, `${x.name} on port ${x.port} is reachable only from the server itself.`)))}
            {!!s.checked && !others.length && line('none', true, t('Kein weiteres ComfyUI und kein Jupyter gefunden.', 'No other ComfyUI and no Jupyter found.'))}
          </ul>
          <span className="muted small">
            {s.checked ? t(`Geprüft: ${new Date(s.checked * 1000).toLocaleString('de-DE', { dateStyle: 'short', timeStyle: 'short' })}. `, `Checked: ${new Date(s.checked * 1000).toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' })}. `) : ''}
            {!checking && !s.connected ? t('Der Server antwortet gerade nicht. ', 'The server is not answering right now. ') : ''}
            {t('NVAI-open sieht nach, wenn du diesen Reiter öffnest und wenn du dorthin umschaltest. Ob eine Firewall davor steht, lässt sich von hier nicht erkennen.',
              'NVAI-open checks when you open this section and when you switch to the server. Whether a firewall protects it cannot be seen from here.')}
          </span>
        </div>
      )}
      <div className="remote-tips">
        <b>{t('So bleibt dein Server zu', 'Keep your server closed')}</b>
        <ul>
          <li>{t('Lass die Firewall deines Anbieters an. NVAI-open braucht nur den SSH-Zugang und keinen weiteren offenen Port. Eine Sperre auf deine eigene Adresse ist nicht nötig, bei vielen Anschlüssen ändert sie sich jede Nacht.',
            'Leave your provider’s firewall on. NVAI-open only needs the SSH access and no other open port. There is no need to limit it to your own address; on many connections that changes every night.')}</li>
          <li>{t('Ein vorinstalliertes ComfyUI oder Jupyter nie ohne Passwort laufen lassen: Passwort setzen oder abschalten. Wer es erreicht, rechnet auf deine Kosten und kommt an deine Dateien. NVAI-open bringt sein eigenes ComfyUI mit, das nur auf dem Server selbst zuhört.',
            'Never leave a preinstalled ComfyUI or Jupyter running without a password: set one or switch it off. Anyone who reaches it computes at your expense and can get at your files. NVAI-open brings its own ComfyUI, which only listens on the server itself.')}</li>
          <li>{t('Ein SSH-Schlüssel ist sicherer als ein Passwort. NVAI-open trägt seinen beim Anmelden ein. Bietet dein Anbieter an, die Anmeldung mit Passwort abzuschalten, geht das danach; behalte aber einen zweiten Weg hinein, etwa seine Web-Konsole.',
            'An SSH key is safer than a password. NVAI-open adds its own when you register. If your provider lets you switch off password login, you can do that afterwards; but keep a second way in, for example its web console.')}</li>
          <li>{t('Passwort und API-Schlüssel des Anbieters nie weitergeben. Mit dem Schlüssel lassen sich Server auf deine Rechnung mieten.',
            'Never pass on the provider’s password or API key. With the key, servers can be rented on your bill.')}</li>
          <li>{t('Brauchst du ihn nicht mehr? Beim Abmelden „Vorher auf dem Server aufräumen“ ankreuzen, dann den Server beim Anbieter kündigen.',
            'No longer need it? Tick “Clean up on the server first” when you unregister it, then cancel the server at the provider.')}</li>
        </ul>
      </div>
    </>
  )
}

// Aus den Seiten der Anbieter, gelesen am 25.12.2026. Die Reihenfolge ist keine Wertung.
const HOSTERS: { name: string; url: string; text: string }[] = [
  { name: 'Trooper.AI', url: 'https://www.trooper.ai/', text: t(
    'Deutschland, Rechenzentren in Deutschland, den Niederlanden und Frankreich. Eigener Rechner je Mieter, Abrechnung nach Stunden, Anmeldung mit Passwort. Angehalten kostet er weiter 35 %. Eingefroren sind es 10 %, aber nach drei Starts daraus in drei Stunden bleibt er zwölf Stunden gesperrt.',
    'Germany, data centers in Germany, the Netherlands and France. A machine of your own, billed by the hour, login with a password. Stopped it still costs 35 %. Frozen it is 10 %, but after three starts from frozen within three hours it stays blocked for twelve.') },
  { name: 'Verda', url: 'https://verda.com/', text: t(
    'Finnland (früher DataCrunch), Rechenzentren in Helsinki und Hamburg. 32 GB ab rund 1 US-$ je Stunde, Anmeldung mit SSH-Schlüssel. Auch ausgeschaltet kostet der Server weiter, bis du ihn löschst.',
    'Finland (formerly DataCrunch), data centers in Helsinki and Hamburg. 32 GB from about US$1 per hour, login with an SSH key. A shut-down server keeps costing money until you delete it.') },
  { name: 'Hetzner', url: 'https://www.hetzner.com/dedicated-rootserver/matrix-gpu/', text: t(
    'Deutschland, der GPU-Server mit 24 GB (GEX45) steht in Helsinki. Eigener Rechner für rund 214 € im Monat oder 0,34 € je Stunde, dazu einmal 209 € Einrichtung, alles ohne MwSt. Eher für Dauernutzer.',
    'Germany; the GPU server with 24 GB (GEX45) is in Helsinki. A machine of your own for about €214 per month or €0.34 per hour plus €209 setup once, all without VAT. Rather for constant use.') },
  { name: 'RunPod', url: 'https://www.runpod.io/', text: t(
    'USA, Abrechnung nach Sekunden, RTX 4090 ab 0,89 US-$ und RTX 5090 ab 1,39 US-$ je Stunde. „Secure Cloud“ nehmen, diese Rechner stehen in Rechenzentren; in der „Community Cloud“ gehören sie anderen Leuten. Anmeldung mit SSH-Schlüssel.',
    'USA, billed by the second, RTX 4090 from US$0.89 and RTX 5090 from US$1.39 per hour. Take “Secure Cloud”, those machines are in data centers; in the “Community Cloud” they belong to other people. Login with an SSH key.') },
  { name: 'Vast.ai', url: 'https://vast.ai/', text: t(
    'USA, ein Marktplatz: Die Rechner gehören Firmen und Privatleuten. Für alles Persönliche nur „Secure Cloud“ wählen. Anmeldung mit SSH-Schlüssel, der Speicherplatz kostet auch angehalten.',
    'USA, a marketplace: the machines belong to companies and private people. For anything personal, choose “Secure Cloud” only. Login with an SSH key; the storage costs money even when stopped.') },
]

const EMPTY = { host: '', port: '', user: '', password: '', price: '' }

/** Anmelden: Der SSH-Befehl des Anbieters füllt Adresse, Port und Benutzer */
function RegisterForm({ onDone, onCancel }: { onDone: () => void; onCancel?: () => void }) {
  const [f, setF] = useState(EMPTY)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const set = (k: keyof typeof EMPTY) => (e: { target: { value: string } }) => { setF((v) => ({ ...v, [k]: e.target.value })); setError(null) }
  // „ssh name@adresse -p 22001“ eingefügt: gleich auf die Felder verteilen
  const setHost = (text: string) => {
    setError(null)
    const cmd = text.trim()
    if (!/^ssh\s|@/.test(cmd)) return setF((v) => ({ ...v, host: text }))
    const port = /(?:^|\s)-p\s*(\d{1,5})\b/.exec(cmd)?.[1] ?? /@[^\s:]+:(\d{1,5})\b/.exec(cmd)?.[1]
    const at = /([A-Za-z_][\w.-]*)@([^\s:]+)/.exec(cmd)
    if (!at) return setF((v) => ({ ...v, host: text }))
    setF((v) => ({ ...v, host: at[2], user: at[1], port: port ?? v.port }))
  }
  const submit = async () => {
    setBusy(true)
    setError(null)
    try {
      await api.registerRemote({ host: f.host, port: f.port || undefined, user: f.user, password: f.password, price_h: f.price })
      setF(EMPTY)
      onDone()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <form className="remote-form" onSubmit={(e) => { e.preventDefault(); submit() }} autoComplete="off">
      <b>{t('Server anmelden', 'Register the server')}</b>
      <span className="muted small">{t('Der Server muss beim Anbieter laufen. Dort steht unter „SSH“ ein Befehl zum Kopieren, einfach ins erste Feld einfügen.',
        'The server has to be running at the provider. Under “SSH” it shows a command to copy; just paste it into the first field.')}</span>
      <div className="remote-fields">
        <label className="wide"><span>{t('Adresse oder SSH-Befehl', 'Address or SSH command')}</span>
          <input value={f.host} onChange={(e) => setHost(e.target.value)} placeholder="ssh name@connect01.example.com -p 22001" spellCheck={false} autoComplete="off" /></label>
        <label><span>{t('Port', 'Port')}</span>
          <input value={f.port} onChange={set('port')} inputMode="numeric" placeholder="22" autoComplete="off" /></label>
        <label><span>{t('Benutzer', 'User')}</span>
          <input value={f.user} onChange={set('user')} spellCheck={false} autoComplete="off" /></label>
        <label><span>{t('Passwort', 'Password')}</span>
          <input type="password" value={f.password} onChange={set('password')} autoComplete="new-password" /></label>
        <label><span>{t('Preis je Stunde (freiwillig)', 'Price per hour (optional)')}</span>
          <input value={f.price} onChange={set('price')} placeholder={t('0,64 €', '$0.64')} autoComplete="off" /></label>
      </div>
      <span className="muted small">{t('Das Passwort wird nur dieses eine Mal gebraucht: NVAI-open trägt damit seinen eigenen Schlüssel ein und speichert es nicht.',
        'The password is needed only this once: NVAI-open uses it to add its own key and does not store it.')}</span>
      <KeyHint />
      {error && <span className="error small" role="alert">{error}</span>}
      <span className="card-change-actions">
        <button type="submit" className="btn primary" disabled={busy || !f.host.trim() || !f.user.trim()}>
          {busy ? t('Verbinde und prüfe …', 'Connecting and checking …') : t('Verbinden und prüfen', 'Connect and check')}
        </button>
        {onCancel && <button type="button" className="btn" disabled={busy} onClick={onCancel}>{t('Abbrechen', 'Cancel')}</button>}
      </span>
    </form>
  )
}

/** Anbieter, die einen SSH-Schlüssel statt eines Passworts wollen */
function KeyHint() {
  const [key, setKey] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)
  return (
    <details className="remote-key" onToggle={(e) => { if (e.currentTarget.open && !key) api.remoteKey().then((r) => setKey(r.public_key)).catch(() => {}) }}>
      <summary>{t('Dein Anbieter verlangt einen SSH-Schlüssel statt eines Passworts?', 'Does your provider want an SSH key instead of a password?')}</summary>
      <span className="muted small">{t('Diese Zeile beim Anbieter als SSH-Schlüssel eintragen, bei manchen vor dem Mieten. Das Passwort oben bleibt dann leer.',
        'Add this line as an SSH key at the provider, with some of them before renting. Then leave the password above empty.')}</span>
      {key && (
        <span className="remote-keyline">
          <code>{key}</code>
          <button type="button" className="btn small" onClick={() => navigator.clipboard.writeText(key).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1800) })}>
            {copied ? t('Kopiert ✓', 'Copied ✓') : t('Kopieren', 'Copy')}
          </button>
        </span>
      )}
    </details>
  )
}

/** Ein angemeldeter Server: Karte, Platz, Laufzeit; prüfen, Adresse ändern, abmelden */
function ServerCard({ server: s, checking, onCheck }: { server: RemoteServer; checking: boolean; onCheck: () => void }) {
  const [doing, setBusy] = useState<'forget' | 'save' | 'setup' | null>(null)
  const busy = checking ? 'check' : doing
  const [error, setError] = useState<string | null>(null)
  const [ask, setAsk] = useState(false)
  /** Nutzer 26.12.2026: „sollte … standardmässig aus sein“. Die Modelle dort neu zu laden dauert lange */
  const [clean, setClean] = useState(false)
  const [guide, setGuide] = useState(false)
  const [edit, setEdit] = useState<{ host: string; port: string; price_h: string } | null>(null)
  const run = async (what: 'forget' | 'save' | 'setup', work: () => Promise<unknown>) => {
    setBusy(what)
    setError(null)
    try {
      await work()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(null)
      remoteChanged()
    }
  }
  const facts = [
    `${cardName(s.card.name)}, ${Math.round(s.card.vram_total_gb)} GB`, s.os ?? '', s.ram_gb ? `${s.ram_gb} GB RAM` : '',
    t(`${s.disk_free_gb} GB frei`, `${s.disk_free_gb} GB free`), t(`Treiber ${s.card.driver}`, `driver ${s.card.driver}`),
  ].filter(Boolean).join(' · ')
  const installing = s.installing && !s.installing.error ? s.installing : null
  const pct = Math.round((installing?.progress ?? 0) * 100)
  return (
    <div className="remote-card">
      <div className="remote-card-head">
        <span className={s.connected ? 'remote-dot on' : 'remote-dot'} aria-hidden />
        <b>{s.name}</b>
        <span className="muted small">{s.connected ? [t('verbunden', 'connected'), running(s)].filter(Boolean).join(' · ') : checking ? t('verbinde …', 'connecting …')
          : s.power?.asleep ? s.power.starting ? t('startet …', 'starting …') : sleeping(s) : t('nicht verbunden', 'not connected')}</span>
      </div>
      <span className="small">{facts}</span>
      {s.warnings.map((w) => <span key={w} className="warn-text small">⚠ {w}</span>)}
      {s.open.map((o) => (
        <span key={o.port} className="warn-text small" role="alert">⚠ {t(
          `${o.name} auf Port ${o.port} antwortet ohne Passwort. Schütze es mit einem Passwort oder schalte es ab, und lass die Firewall deines Anbieters an. NVAI-open braucht es nicht.`,
          `${o.name} on port ${o.port} answers without a password. Protect it with a password or switch it off, and leave your provider’s firewall on. NVAI-open does not need it.`)}</span>
      ))}
      {installing ? (
        <div className="remote-setup" role="status">
          <span className="small">{installing.stage || t('Wird eingerichtet', 'Setting up')} · {pct} %</span>
          <div className="progress"><div className="bar" style={{ width: `${pct}%` }} /></div>
        </div>
      ) : s.auto || guide || (!s.ready && !s.outdated) ? <RemoteAuto key={s.id} server={s} onClose={guide && !s.auto ? () => setGuide(false) : undefined} /> : s.outdated && (
        <div className="remote-setup">
          {s.installing?.error && <span className="error small" role="alert">{s.installing.error}</span>}
          <span className="small">{t('Auf dem Server liegt noch der Stand einer früheren Version von NVAI-open. Dein nächster Auftrag dort bringt ihn von selbst auf den neuen, oder du machst es jetzt. Deine Modelle dort bleiben.', 'The server still has the state of an earlier version of NVAI-open. Your next job there brings it up to date by itself, or do it now. Your models there stay.')}</span>
          <button type="button" className="btn small primary" disabled={busy != null || !s.driver_ok} onClick={() => run('setup', () => api.setupRemote(s.id))}>
            {t('Server aktualisieren', 'Update the server')}</button>
        </div>
      )}
      {s.ready && !s.auto && !guide && (
        <button type="button" className="link-btn small" onClick={() => setGuide(true)}>{t('Weitere Vorhaben einrichten: Modelle laden und testen …', 'Set up more: download models and test …')}</button>
      )}
      {(s.ready || s.power) && <RemotePower server={s} />}
      {error ? <span className="error small" role="alert">{error}</span>
        : s.error && !checking && !s.power?.asleep && <span className="warn-text small" role="status">{s.error}</span>}
      {edit ? (
        <div className="remote-fields">
          <label className="wide"><span>{t('Adresse', 'Address')}</span><input value={edit.host} onChange={(e) => setEdit({ ...edit, host: e.target.value })} spellCheck={false} /></label>
          <label><span>{t('Port', 'Port')}</span><input value={edit.port} onChange={(e) => setEdit({ ...edit, port: e.target.value })} inputMode="numeric" /></label>
          <label><span>{t('Preis je Stunde', 'Price per hour')}</span><input value={edit.price_h} onChange={(e) => setEdit({ ...edit, price_h: e.target.value })} placeholder={t('0,64 €', '$0.64')} /></label>
          <span className="card-change-actions">
            <button type="button" className="btn small primary" disabled={busy != null}
              onClick={() => run('save', async () => { await api.updateRemote(s.id, edit); setEdit(null); await api.checkRemote(s.id) })}>{t('Speichern und verbinden', 'Save and connect')}</button>
            <button type="button" className="btn small" onClick={() => setEdit(null)}>{t('Abbrechen', 'Cancel')}</button>
          </span>
        </div>
      ) : ask ? (
        <div className="remote-forget">
          <label className="check"><input type="checkbox" checked={clean} onChange={(e) => setClean(e.target.checked)} />
            {t('Vorher auf dem Server aufräumen: Modelle und alles von NVAI-open löschen, Schlüssel austragen', 'Clean up on the server first: delete the models and everything from NVAI-open, remove the key')}</label>
          <span className="muted small">{clean
            ? t('Die Modelle dort musst du danach neu laden. Benutzt noch ein anderer Rechner mit NVAI-open den Server, bleiben sie für ihn liegen.',
              'You have to download the models there again afterwards. If another computer still uses the server with NVAI-open, they stay there for it.')
            : t('Modelle und Zugang bleiben auf dem Server. Meldest du ihn wieder an, geht es ohne Passwort gleich weiter.',
              'The models and the access stay on the server. If you register it again, it continues right away, without a password.')}
            {' '}{t('Beim Anbieter läuft er weiter und kostet, bis du ihn dort anhältst.', 'At the provider it keeps running and costs money until you stop it there.')}</span>
          <span className="card-change-actions">
            <button type="button" className="btn small danger" disabled={busy != null} onClick={() => run('forget', () => api.forgetRemote(s.id, clean))}>
              {busy === 'forget' ? clean ? t('Räume auf …', 'Cleaning up …') : t('Moment …', 'One moment …') : t('Abmelden', 'Unregister')}</button>
            <button type="button" className="btn small" disabled={busy != null} onClick={() => setAsk(false)}>{t('Abbrechen', 'Cancel')}</button>
          </span>
        </div>
      ) : (
        <span className="card-change-actions">
          <button type="button" className="btn small" disabled={busy != null} onClick={() => { setError(null); onCheck() }}>
            {busy === 'check' ? t('Prüfe …', 'Checking …') : s.connected ? t('Neu prüfen', 'Check again') : t('Verbinden', 'Connect')}</button>
          <button type="button" className="btn small" disabled={busy != null} onClick={() => setEdit({ host: s.host, port: String(s.port), price_h: s.price_h ? money(s.price_h, s.currency) : '' })}>{t('Adresse oder Preis ändern …', 'Change address or price …')}</button>
          {s.manage_url && <a className="btn small" href={s.manage_url} target="_blank" rel="noreferrer">{s.connected && !s.power?.key ? t(`Bei ${s.provider_name} anhalten ↗`, `Stop it at ${s.provider_name} ↗`) : t(`Zu ${s.provider_name} ↗`, `Go to ${s.provider_name} ↗`)}</a>}
          <button type="button" className="btn small" disabled={busy != null} onClick={() => setAsk(true)}>{t('Abmelden …', 'Unregister …')}</button>
        </span>
      )}
    </div>
  )
}
