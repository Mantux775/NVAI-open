// Remote-GPU (seit 1.12.0; Nutzer 25.12.2026: „unter modellen und im ram menü soll ich einen remote gpu anmelden können, mit
// aufklapp menü wichtiger hinweiss, dass mann sich informieren sollte ob der angebotener dienst privat ist, empfehle ein
// paar hoster mit notiz das wir nicht gesponsort sind“): ein gemieteter Linux-Server mit NVIDIA-Karte, Server: remote.py.
// Hier: was mehrere Stellen brauchen, also der Umschalter im Menü der Speicher-Anzeige („das ist für den schnellen wechsel“)
// und die Marke an Szene, Projekt und Modellwahl. Alles andere steht im Aufklappreiter unter „Modelle“ (RemoteSection.tsx).
import { useEffect, useRef, useState } from 'react'
import { api, type ModelInfo, type RemoteServer, type RemoteState } from '../api'
import { decimal, t } from '../i18n'
import { cardName, useGpusChanged } from './GpuPicker'

const CHANGED = 'nvai-remote'
export const OPEN_REMOTE = 'nvai-remote-open'
let wantedAt = 0

/** Zum Aufklappreiter „Remote-GPU“ unter „Modelle“, von überall */
export const openRemote = () => {
  wantedAt = Date.now()
  window.dispatchEvent(new Event(OPEN_REMOTE))
}
/** Der Reiter erscheint gerade erst, weil jemand ihn von woanders öffnen wollte */
export const remoteWanted = () => Date.now() - wantedAt < 4000
export const remoteChanged = () => window.dispatchEvent(new Event(CHANGED))

/** Ein Menü mit dem Knopf dorthin schließt sich dabei */
export function useCloseOnRemote(close: () => void) {
  const ref = useRef(close)
  ref.current = close
  useEffect(() => {
    const on = () => ref.current()
    window.addEventListener(OPEN_REMOTE, on)
    return () => window.removeEventListener(OPEN_REMOTE, on)
  }, [])
}

/** Einmal in der App: openRemote() und der Direktlink #remote-gpu (Anleitung, Agenten) wechseln zu „Modelle“ */
export function useRemoteLink(showModels: () => void) {
  const show = useRef(showModels)
  show.current = showModels
  useEffect(() => {
    const on = () => show.current()
    const hash = () => {
      if (location.hash !== '#remote-gpu') return
      history.replaceState(null, '', location.pathname + location.search)
      openRemote()
    }
    window.addEventListener(OPEN_REMOTE, on)
    window.addEventListener('hashchange', hash)
    hash()
    return () => { window.removeEventListener(OPEN_REMOTE, on); window.removeEventListener('hashchange', hash) }
  }, [])
}

/** version: neu laden, sobald sie sich ändert (Modelle geladen oder gelöscht: freier Platz) */
export function useRemote(version = 0): [RemoteState | null, () => void] {
  const [state, setState] = useState<RemoteState | null>(null)
  const load = () => { api.remote().then(setState).catch(() => { /* älterer Server */ }) }
  useEffect(() => {
    load()
    window.addEventListener(CHANGED, load)
    return () => window.removeEventListener(CHANGED, load)
  }, [version])
  useGpusChanged(load)
  // Einrichten dauert Minuten und läuft im Hintergrund: Stand mitlesen
  const installing = !!state?.servers.some((s) => (s.installing && !s.installing.error) || s.auto?.state === 'running')
  useEffect(() => {
    if (!installing) return
    const timer = setInterval(load, 1500)
    return () => clearInterval(timer)
  }, [installing])
  return [state, load]
}

/** Der Server, der gerade rechnet; null = dieser PC */
export function useRemoteActive(version = 0): RemoteServer | null {
  const [state] = useRemote(version)
  return state?.servers.find((s) => s.id === state.active) ?? null
}

/** „0,86 €“, englisch „€0.86“ */
export const money = (v: number, currency?: string | null) => t(`${decimal(v.toFixed(2))} ${currency ?? '€'}`, `${currency ?? '€'}${v.toFixed(2)}`)

/** So steht der ruhende Server überall: angehalten (von hier oder beim Anbieter) oder eingefroren (nur beim Anbieter) */
export const sleeping = (s: RemoteServer) => (s.power?.asleep?.state === 'stopped' ? t('angehalten', 'stopped') : t('eingefroren', 'frozen'))

/** Laufzeit und was sie bisher gekostet hat: „läuft seit 1 h 20 min, rund 0,85 €“ */
export function running(s: RemoteServer): string {
  if (s.uptime_s == null) return ''
  const min = Math.floor(s.uptime_s / 60)
  const time = min < 60 ? `${min} min` : min < 48 * 60 ? `${Math.floor(min / 60)} h ${min % 60} min` : t(`${Math.floor(min / 1440)} Tagen`, `${Math.floor(min / 1440)} days`)
  const cost = s.price_h ? money(s.uptime_s / 3600 * s.price_h, s.currency) : ''
  return cost ? t(`läuft seit ${time}, rund ${cost}`, `running for ${time}, about ${cost}`) : t(`läuft seit ${time}`, `running for ${time}`)
}

/** „Wo rechnen?“: dieser PC oder ein eingerichteter Server. onSetup: Klick auf einen, der noch nicht eingerichtet ist;
 *  im Reiter steht der Knopf dafür schon an seiner Karte. */
export function WhereChoice({ state, onSetup }: { state: RemoteState; onSetup?: () => void }) {
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const pick = async (id: string | null) => {
    setBusy(id ?? 'here')
    setError(null)
    try {
      await api.computeOn(id)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(null)
      remoteChanged()
    }
  }
  const row = (id: string | null, name: string, facts: string, ready: boolean, todo: string) => {
    const on = state.active === id
    return (
      <button key={id ?? 'here'} type="button" className={on ? 'gpu-role on' : 'gpu-role'} aria-pressed={on}
        disabled={on || busy != null || (!ready && !onSetup)} onClick={() => { if (ready) pick(id); else onSetup?.() }}>
        <span className="gpu-role-mark" aria-hidden>{on ? '✓' : ''}</span>
        <span className="gpu-role-text">
          <strong>{name}</strong>
          <span className="small">{facts}</span>
        </span>
        <span className="gpu-role-state">
          {on ? t('rechnet hier', 'computes here') : busy === (id ?? 'here') ? t('schalte um …', 'switching …') : ready ? t('hier rechnen', 'compute here') : todo}
        </span>
      </button>
    )
  }
  return (
    <div className="remote-where">
      <div className="muted small">{t('Wo rechnen?', 'Where to compute?')}</div>
      <div className="gpu-role-list">
        {row(null, t('Dieser PC', 'This PC'),
          [state.here.name ? cardName(state.here.name) : t('keine Grafikkarte erkannt', 'no graphics card detected'), state.here.vram_gb ? `${state.here.vram_gb} GB` : ''].filter(Boolean).join(' · '),
          true, '')}
        {state.servers.map((s) => row(s.id, s.name,
          [`${Math.round(s.card.vram_total_gb)} GB`, s.connected ? running(s) || t('verbunden', 'connected')
            : s.power?.asleep ? s.power.starting ? t('startet …', 'starting …') : [sleeping(s), s.power.auto_start ? t('startet beim nächsten Auftrag', 'starts with the next job') : ''].filter(Boolean).join(', ')
              : t('nicht verbunden', 'not connected'),
            s.others ? t('ein anderes NVAI-open rechnet dort', 'another NVAI-open is computing there') : ''].filter(Boolean).join(' · '),
          s.ready, s.auto?.state === 'running' ? t('wird eingerichtet', 'being set up')
            : s.installing && !s.installing.error ? t(`wird eingerichtet, ${Math.round(s.installing.progress * 100)} %`, `being set up, ${Math.round(s.installing.progress * 100)}%`)
            : s.outdated ? t('erst aktualisieren', 'update first') : t('erst einrichten', 'set up first')))}
      </div>
      {error && <span className="error small" role="alert">{error}</span>}
      {state.active && (
        <span className="muted small">{t('Bilder und Videos rechnen dort, Musik auch, sobald dort ein Tonmodell liegt. Stimmen, Gesang, 3D und der Schnitt bleiben auf diesem PC.',
          'Images and videos compute there, music too once an audio model is there. Voices, singing, 3D and editing stay on this PC.')}</span>
      )}
    </div>
  )
}

/** Marke an Szene, Projekt und Modellwahl: Das Modell rechnet auf einer Remote-GPU, und auf welcher (Nutzer 25.12.2026: „bei
 *  der szene oder projekt wenn remote GPU model ausgewählt ist, soll es gekennzeichnet werden (und auf welchen remote GPU
 *  server)“) */
export function RemoteTag({ model }: { model?: Pick<ModelInfo, 'remote'> | null }) {
  if (!model?.remote) return null
  return (
    <span className="badge remote-tag" title={t(`Rechnet auf deiner Remote-GPU „${model.remote}“. Umschalten: Speicher-Anzeige oben.`,
      `Computes on your remote GPU “${model.remote}”. Switch it in the memory display at the top.`)}>Remote: {model.remote}</span>
  )
}

/** Dasselbe für Einträge einer Auswahlliste, die keine Marken zeigen kann */
export const remoteSuffix = (m: Pick<ModelInfo, 'remote'>) => (m.remote ? ` · Remote: ${m.remote}` : '')

/** Im Menü der Speicher-Anzeige: schnell umschalten, wo gerechnet wird, und der Weg zum Aufklappreiter */
export function RemoteRow() {
  const [state] = useRemote()
  if (!state) return null
  return (
    <div className="remote-row">
      {state.servers.length > 0 && <WhereChoice state={state} onSetup={openRemote} />}
      {state.servers.filter((s) => s.open.length > 0).map((s) => (
        <span key={s.id} className="warn-text small" role="alert">⚠ {t(`${s.name}: ${s.open[0].name} antwortet dort jedem ohne Passwort.`,
          `${s.name}: ${s.open[0].name} there answers anyone without a password.`)}</span>
      ))}
      <button type="button" className="btn small remote-add" onClick={openRemote}>
        {state.servers.length ? t('Remote-GPU verwalten …', 'Manage remote GPU …') : t('Remote-GPU anmelden …', 'Register a remote GPU …')}
      </button>
      {!state.servers.length && (
        <div className="muted small gpu-pop-note">
          {t('Auf einem gemieteten Server rechnen, wenn deine Karte nicht reicht.', 'Compute on a rented server when your card is not enough.')}
        </div>
      )}
    </div>
  )
}

/** Über der Modellliste, solange eine Remote-GPU rechnet: „geladen“ meint dann den Server */
export function RemoteModelsNote({ version }: { version: number }) {
  const s = useRemoteActive(version)
  if (!s) return null
  return (
    <div className="remote-models small">
      <span>{t(`Es rechnet deine Remote-GPU „${s.name}“: Die Liste zeigt, was dort liegt, und geladen wird direkt dorthin (${s.disk_free_gb} GB frei). Modelle für Stimmen, Gesang und 3D bleiben auf diesem PC.`,
        `Your remote GPU “${s.name}” does the computing: the list shows what is on it, and downloads go straight there (${s.disk_free_gb} GB free). Models for voices, singing and 3D stay on this PC.`)}</span>
      <button type="button" className="btn small" onClick={openRemote}>{t('Wo rechnen …', 'Where to compute …')}</button>
    </div>
  )
}
