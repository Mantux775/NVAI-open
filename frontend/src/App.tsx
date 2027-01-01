import { Fragment, useCallback, useEffect, useState } from 'react'
import { useEventLine } from './eventLine'
import { myVoicesChanged } from './components/myVoices'
import { api, connectEvents, pageOutdated, ServerGoneError, type Health, type SelectionBrief, type ServerEvent, type StudioChangedEvent, type UpdateInfo } from './api'
import { GpuChip } from './components/GpuChip'
import { shortCard } from './components/GpuPicker'
import { VramChip } from './components/VramChip'
import { RemoteIdle } from './components/RemoteAuto'
import { remoteChanged, useRemoteLink } from './components/RemoteGpu'
import { useGpusChanged } from './components/GpuPicker'
import { cardShort, SwitchOverlay } from './components/CardChange'
import { ReportDialog } from './components/ReportDialog'
import { ErrorBoundary } from './components/ErrorBoundary'
import { SelectionDialog } from './components/SelectionDialog'
import { useDownloads } from './downloads'
import { decimal, getLang, setLang, t, type Lang } from './i18n'
import { GeneratePanel } from './panels/Generate'
import { HistoryPanel } from './panels/History'
import { LorasPanel } from './panels/Loras'
import { ModelsPanel } from './panels/Models'
import { StudioPanel } from './panels/Studio'
import { VhsPanel } from './panels/Vhs'
import { AudioPanel } from './panels/Audio'
import { JobDock, JobsChip, originTab } from './flow/JobDock'
import { applyJobEvent, syncJobs, type TrackedJob } from './flow/jobs'
import { Welcome, type Intent } from './flow/Welcome'
import { SetupAssistant } from './flow/SetupAssistant'
import { FoldChevron } from './flow/studio/FlowBar'

type Tab = 'generate' | 'studio' | 'vhs' | 'history' | 'models' | 'loras' | 'audio'

// Studio vorn und beim Start offen (Nutzer 27.10.2026: „die App soll zukünftig mit Studio in der ersten Position und
// gleich offen starten, danach folgen Generate, History und Models“); VHS seit 28.10. als eigener Reiter (Nutzer:
// „Eigener Reiter VHS“), ganz hinten hinter den Modellen (Nutzer 28.10. abends: „schiebe VHS Abschnitt ganz nach hinten“)
const TABS: { id: Tab; label: string }[] = [
  { id: 'studio', label: t('Studio', 'Studio') },
  { id: 'generate', label: t('Generieren', 'Generate') },
  { id: 'history', label: t('Verlauf', 'History') },
  { id: 'models', label: t('Modelle', 'Models') },
  // Seit 0.5.29 (Nutzer 16.11.2026: „integriere neuen Bereich ‚LoRA erstellen/Bearbeiten‘“), vor VHS, das ganz hinten bleibt
  { id: 'loras', label: t('LoRA erstellen/Bearbeiten', 'Create/Edit LoRA') },
  // Seit 17.11.2026 (Nutzer: „dann neuer Bereich Audio“): Stimme trennen, entrauschen, Filter, Export, vor VHS
  { id: 'audio', label: t('Ton-Forensik', 'Audio forensics') },
  { id: 'vhs', label: t('VHS', 'VHS') },
]
// Hinter dem Winkel (seit 1.6.0; Nutzer 5.12.2026: „Create/Edit LoRA und Audio forensics bereiche sollen hinter genau so
// einemm pfeil wie show the bar with next step versteckt sein (default) wenn ich es anklicke dann erscheinen die
// bereiche hinter dem pfeil“)
const FOLDED_TABS: Tab[] = ['loras', 'audio']

// Sprachnamen stehen in ihrer eigenen Sprache, damit man sie in jeder Einstellung findet.
// Sprachen der Oberfläche, jede in ihrem eigenen Namen (Chinesisch und Französisch seit 0.5.39, Türkisch seit 1.5.0;
// Nutzer 5.12.2026: „türkisch sollte direk nach deutsch im sprachmenü stehen“, „chinesisch ganz unten“)
const LANGS: { id: Lang; name: string }[] = [
  { id: 'en', name: 'English' },
  { id: 'de', name: 'Deutsch' },
  { id: 'tr', name: 'Türkçe' },
  { id: 'fr', name: 'Français' },
  { id: 'zh', name: '简体中文' },
]

export function App() {
  const [tab, setTab] = useState<Tab>('studio')
  // Weitere Bereiche (LoRA, Ton-Forensik) zeigen: standardmäßig zu, je Sitzung gemerkt
  const [moreTabs, setMoreTabsState] = useState(() => {
    try {
      return sessionStorage.getItem('nvai-more-tabs') === '1'
    } catch {
      return false
    }
  })
  const setMoreTabs = (open: boolean) => {
    setMoreTabsState(open)
    try {
      sessionStorage.setItem('nvai-more-tabs', open ? '1' : '0')
    } catch {
      /* nur für diese Ansicht */
    }
  }
  // Reiter, die nach dem ersten Besuch bestehen bleiben (siehe unten bei <main>)
  // Seit 26.11.2026 auch das Studio: ein laufender Export, Abspielkopf und Auswahl gingen sonst beim Reiterwechsel verloren
  const [kept, setKept] = useState<{ generate?: boolean; vhs?: boolean; loras?: boolean; audio?: boolean; studio?: boolean }>({})
  useEffect(() => {
    if ((tab === 'generate' || tab === 'vhs' || tab === 'loras' || tab === 'audio' || tab === 'studio') && !kept[tab]) {
      setKept((k) => ({ ...k, [tab]: true }))
    }
  }, [tab, kept])
  const [health, setHealth] = useState<Health | null>(null)
  const [events, passEvent] = useEventLine<ServerEvent>((a, b) => a.type === 'job.progress' && b.type === 'job.progress' && a.job_id === b.job_id)
  // Auswahlrunden eines Agenten (seit 1.9.11, MCP ask_user_choice): offen = noch nicht abgeschickt; eine neue öffnet sich
  // von selbst, „#auswahl=<id>“ in der Adresse ebenso
  const [openRounds, setOpenRounds] = useState<SelectionBrief[]>([])
  const [shownRound, setShownRound] = useState<string | null>(() => {
    const m = /auswahl=(sel_[0-9a-f]+)/.exec(window.location.hash)
    return m ? m[1] : null
  })
  const refreshRounds = useCallback(() => {
    api.selections('open').then(setOpenRounds).catch(() => {})
  }, [])
  useEffect(() => {
    refreshRounds()
    const onHash = () => {
      const m = /auswahl=(sel_[0-9a-f]+)/.exec(window.location.hash)
      if (m) setShownRound(m[1])
    }
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [refreshRounds])
  const closeRound = () => {
    setShownRound(null)
    if (/auswahl=/.test(window.location.hash)) history.replaceState(null, '', window.location.pathname + window.location.search)
  }
  // Eigener Platz: Studio speichert oft, das darf ein job.done im gemeinsamen Platz nicht verdrängen
  const [studioEvent, passStudioEvent] = useEventLine<StudioChangedEvent>((a, b) => a.project_id === b.project_id)
  // Material gelöscht oder hochgeladen: zählt hoch, das Studio lädt seine Medienleiste neu
  const [assetsVersion, setAssetsVersion] = useState(0)
  // LoRA hinzugefügt, zugeordnet oder gelöscht (auch per MCP): Generieren und Modelle laden ihre Liste neu
  const [modelsVersion, setModelsVersion] = useState(0)
  const [starting, setStarting] = useState(false)
  const [stopping, setStopping] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)
  // „Problem melden“: null = zu, sonst der Text, mit dem das Feld beginnt (aus einer Fehlergrenze)
  const [reporting, setReporting] = useState<string | null>(null)
  useEffect(() => {
    const on = (e: Event) => setReporting(String((e as CustomEvent).detail ?? ''))
    window.addEventListener('nvai-report', on)
    return () => window.removeEventListener('nvai-report', on)
  }, [])
  const [versions, setVersions] = useState<{ version: string; comfyui: string | null; ui?: { vhs?: boolean } } | null>(null)
  // VHS ist seit 0.5.42 ausgeblendet; der Server schaltet den Reiter über <Daten>/ui.json wieder ein
  const showVhs = !!versions?.ui?.vhs
  const downloads = useDownloads(events, setNotice, health?.remote?.id ?? null)
  const dlList = downloads.all
  useRemoteLink(() => setTab('models'))

  // Der Server ist weg (Neustart, Update, Absturz) bzw. liefert danach eine neue Oberfläche aus (seit 1.9.16)
  const [offline, setOffline] = useState(false)
  const [outdated, setOutdated] = useState(false)
  const refreshHealth = useCallback(() => {
    api.health().then((h) => { setHealth(h); setOffline(false) }).catch((e) => {
      setHealth(null)
      setOffline(e instanceof ServerGoneError)
    })
  }, [])
  // Auf einer anderen Karte rechnen (seit 1.9.15): Empfehlungen und Hinweise an den Modellen gelten dann für sie
  useGpusChanged(() => { refreshHealth(); setModelsVersion((v) => v + 1) })

  // Versionen neben dem Logo: einmal beim Laden, sie ändern sich nur mit einem Update.
  useEffect(() => {
    api.version().then(setVersions).catch(() => setVersions(null))
  }, [])

  // Neue Version auf GitHub (Nutzer 3.12.2026: „ausrufezeichen eingekreist in blau neben dem nvai logo … mouseover
  // text "update verfügbar" … leitet es mich auf die release seite“): beim Laden und alle sechs Stunden nachsehen;
  // der Server fragt GitHub selbst höchstens alle zwölf Stunden.
  const [update, setUpdate] = useState<UpdateInfo | null>(null)
  useEffect(() => {
    const look = () => api.update().then(setUpdate).catch(() => {})
    look()
    const timer = window.setInterval(look, 6 * 3600 * 1000)
    return () => window.clearInterval(timer)
  }, [])

  // Einrichtungsassistent (seit 1.5.0): seit 1.6.0 im Klappmenü der Speicher-Anzeige unter dem Rechenweg; nach einem
  // Update öffnet er sich einmal von selbst
  // (setup.json merkt sich die Version, mit der er zuletzt lief; beim allerersten Start übernimmt das Willkommen)
  const [setupOpen, setSetupOpen] = useState(false)
  const [setupDue, setSetupDue] = useState(false)
  // Von selbst nie über eine Auswahl, die ein Link oder ein Agent geöffnet hat: Dann kommt er, sobald sie zu ist
  const [setupNext, setSetupNext] = useState(false)
  useEffect(() => {
    if (setupNext && !shownRound) {
      setSetupNext(false)
      setSetupOpen(true)
    }
  }, [setupNext, shownRound])
  // Andere Grafikkarte als bei der Einrichtung (seit 1.9.15, GitHub-Issue #10): Der Assistent öffnet sich beim Start und
  // bietet das Umstellen an; bis das erledigt ist, steht es auch im Klappmenü der Speicher-Anzeige und unter „Deine Hardware“
  const [switching, setSwitching] = useState(false)
  useEffect(() => {
    api.setupState().then((d) => {
      if (d.state.card && !d.state.card.later) setSetupNext(true)
      if (d.state.after_update) {
        setSetupDue(true)
        setSetupNext(true)
      } else if (!d.state.done_version) {
        // erster Start (das Willkommen richtet ein): Version merken, damit der Assistent nach dem nächsten Update kommt
        api.setupSave(d.state.mode, d.state.tasks).catch(() => {})
      }
    }).catch(() => {})
  }, [])

  useEffect(() => {
    refreshHealth()
    const timer = setInterval(refreshHealth, 5000)
    return () => clearInterval(timer)
  }, [refreshHealth])

  // Ein WS-Abo für die ganze App; die Panels bekommen jedes Ereignis einzeln (eventLine.ts)
  useEffect(() => {
    return connectEvents((e) => {
      // Auftragsliste mit Phasen (seit 0.5.42): jedes Ereignis einzeln, auch wenn React mehrere bündelt
      applyJobEvent(e)
      if (e.type === 'studio.changed') passStudioEvent(e)
      else if (e.type === 'selection.created') {
        refreshRounds()
        setShownRound(e.id)
      } else if (e.type === 'selection.answered') {
        refreshRounds()
        setShownRound((cur) => (cur === e.id ? null : cur))
      } else if (e.type === 'assets.changed') setAssetsVersion((v) => v + 1)
      else if (e.type === 'voices.changed') myVoicesChanged()
      else if (e.type === 'models.changed') setModelsVersion((v) => v + 1)
      else if (e.type === 'remote.changed') remoteChanged()
      else if (e.type !== 'ping') passEvent(e)
    }, () => {
      // Wieder verbunden: Was dazwischen geschah, kam nicht an. Alles einmal neu holen; das Studio holt dazu nach, was es
      // nicht speichern konnte
      refreshHealth()
      syncJobs()
      refreshRounds()
      setAssetsVersion((v) => v + 1)
      setModelsVersion((v) => v + 1)
      myVoicesChanged()
      api.version().then(setVersions).catch(() => {})
      pageOutdated().then(setOutdated).catch(() => {})
      window.dispatchEvent(new Event('nvai-reconnected'))
    }, syncJobs)
  }, [refreshHealth, refreshRounds])

  // Abgleich mit der Auftragsliste des Servers: beim Laden (laufende Aufträge von vorher, auch von Claude per MCP) und
  // regelmäßig, falls ein Ereignis beim Wiederverbinden des WebSockets fehlte
  useEffect(() => {
    syncJobs()
    const timer = setInterval(syncJobs, 8000)
    return () => clearInterval(timer)
  }, [])

  // Auftragsleiste (Konzept „NVAI im Fluss“, Bildschirm F): offen, bis man sie schließt; je Sitzung gemerkt
  const [dockOpen, setDockOpenState] = useState(() => {
    try {
      return sessionStorage.getItem('nvai-dock') !== '0'
    } catch {
      return true
    }
  })
  // Vom Nutzer über „Aufträge“ geöffnet: bleibt auch offen, wenn nichts mehr läuft (sonst klappt sie dann von selbst weg)
  const [dockPinned, setDockPinned] = useState(false)
  const setDockOpen = (open: boolean) => {
    setDockOpenState(open)
    try {
      sessionStorage.setItem('nvai-dock', open ? '1' : '0')
    } catch {
      /* nur für diese Ansicht */
    }
  }

  // Wohin ein anderer Bereich führt (Konzept „NVAI im Fluss“): Szene im Studio, Auftrag unter Generieren, Assistent.
  // `n` zählt bei jedem Wunsch hoch, damit derselbe Wunsch zweimal wirkt.
  const [studioFocus, setStudioFocus] = useState<{ projectId: string; sceneId?: string | null; n: number } | null>(null)
  const [wizardN, setWizardN] = useState(0)
  const [genFocus, setGenFocus] = useState<{ jobId: string; n: number } | null>(null)
  const [genPreset, setGenPreset] = useState<{ mode: 'image' | 'video' | 'audio' | 'speech' | '3d' | 'restore' | 'cast' | 'blocking'; n: number; projectId?: string; cardId?: string } | null>(null)

  const openStudio = (projectId: string, sceneId?: string | null) => {
    setTab('studio')
    setStudioFocus({ projectId, sceneId: sceneId ?? null, n: Date.now() })
  }

  // Studio → Charakterblätter (seit 1.9.1): Generieren im Reiter „Charakterblätter“ mit diesem Projekt, ggf. bei einer Karte
  const openCast = (projectId: string, cardId?: string) => {
    setTab('generate')
    setGenPreset({ mode: 'cast', n: Date.now(), projectId, cardId })
  }

  // Studio → Blocking (seit 1.9.15): Generieren im Reiter „Blocking“ mit diesem Projekt
  const openBlocking = (projectId: string) => {
    setTab('generate')
    setGenPreset({ mode: 'blocking', n: Date.now(), projectId })
  }

  // „Zeigen“ aus der Auftragsleiste: in den Reiter des Auftrags, im Studio gleich zur Szene
  const showJob = (job: TrackedJob, sceneId: string | null) => {
    const where = originTab(job)
    const pid = String(job.params?.studio_project ?? (job.kind === 'studio_export' ? job.params?.project_id ?? '' : ''))
    if (where === 'studio' && pid) openStudio(pid, sceneId)
    else if (where === 'generate') {
      setTab('generate')
      setGenFocus({ jobId: job.id, n: Date.now() })
    } else setTab(where)
  }

  // Erster Start: nach der Wahl der Absicht in den passenden Reiter; ein Video beginnt mit dem Assistenten
  const startIntent = (intent: Intent) => {
    if (intent === 'video') {
      setTab('studio')
      setWizardN((n) => n + 1)
    } else {
      setTab('generate')
      setGenPreset({ mode: intent === 'audio' ? 'audio' : intent === 'photo' ? 'restore' : intent === 'cast' ? 'cast' : 'image',
        n: Date.now() })
    }
  }

  const startBackend = async () => {
    setStarting(true)
    try {
      await api.startBackend()
    } catch (e) {
      setNotice(String((e as Error).message ?? e))
    } finally {
      setStarting(false)
      refreshHealth()
    }
  }

  // Ohne Angabe (AMD bei ausgeschaltetem Backend) nicht „voll“ anzeigen
  const freeMb = health?.gpu?.vram_free_mb
  const usedGb = health?.gpu && freeMb != null
    ? (health.gpu.vram_total_mb - freeMb) / 1024
    : 0
  const totalGb = health?.gpu ? health.gpu.vram_total_mb / 1024 : 0
  const vram = health?.gpu ? `${freeMb != null ? decimal(usedGb.toFixed(1)) : '–'} / ${totalGb.toFixed(0)} GB` : '–'
  const vramPct = totalGb > 0 ? Math.min(100, (usedGb / totalGb) * 100) : 0
  const multiGpu = !health?.remote && (health?.gpus?.length ?? 0) > 1  // rechnet eine Remote-GPU, zeigt die Kopfzeile nur sie
  const cardDue = health?.card_setup && health.card_setup.kind !== 'new' && !health.card_setup.later ? health.card_setup : null
  const loaded = [
    ...(health?.vram_loaded ?? []),
    // Eigenes ComfyUI für Sprachmodelle (mehrere Karten): was dort geladen ist.
    ...(health?.text_backend?.running && health.text_backend.loaded
      ? [{ backend: 'ComfyUI (Text)', model: health.text_backend.loaded }] : []),
  ]
  const busy = !!health?.current_job
  // „· RTX 4060“, auf zwei Karten verteilt beide
  const where = (l: { backend: string; model: string; card?: number }) => {
    const on = loaded.filter((o) => 'card' in o && o.card != null && o.model === l.model && o.backend === l.backend)
      .map((o) => health?.gpus?.find((g) => g.index === (o as { card?: number }).card)).filter((g) => !!g)
    return multiGpu && on.length ? ` · ${on.map((g) => shortCard(g!, health!.gpus!)).join(' + ')}` : ''
  }

  const stopJob = async () => {
    setStopping(true)
    try {
      const res = await api.cancelCurrentJob()
      if (!res.ok && res.reason) setNotice(res.reason)
      else if (res.stopped?.length) {
        const list = res.stopped.join(', ')
        setNotice(t(`Gestoppt: ${list}`, `Stopped: ${list}`))
      }
    } catch (e) {
      setNotice(e instanceof Error ? e.message : String(e))
    } finally {
      setStopping(false)
      refreshHealth()
    }
  }

  const freeVram = async () => {
    setStopping(true)
    try {
      const res = await api.freeVram()
      const list = res.freed.join(', ')
      setNotice(t(`VRAM freigegeben: ${list}`, `VRAM freed: ${list}`))
    } catch (e) {
      setNotice(String((e as Error).message ?? e))
    } finally {
      setStopping(false)
      refreshHealth()
    }
  }

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand" title="NVAI-open">
          NV<span>AI</span>
          {update?.available && update.url && (
            <a className="update-badge" href={update.url} target="_blank" rel="noreferrer"
              title={t(`Update verfügbar: NVAI-open ${update.latest}`, `Update available: NVAI-open ${update.latest}`)}
              aria-label={t('Update verfügbar', 'Update available')}>
              !
            </a>
          )}
          {versions && (
            <span className="brand-version" title={t('Versionen von NVAI-open und ComfyUI', 'Versions of NVAI-open and ComfyUI')}>
              {versions.version}
              {versions.comfyui && <><br />ComfyUI {versions.comfyui}</>}
            </span>
          )}
        </div>

        <nav className="tabs">
          {TABS.filter((tb) => tb.id !== 'vhs' || showVhs).map((tb) => {
            // Zugeklappt verschwinden die Reiter hinter dem Winkel; ist einer gerade offen (etwa über „Zeigen“ in der
            // Auftragsleiste), bleibt er sichtbar
            const shown = !FOLDED_TABS.includes(tb.id) || moreTabs || tab === tb.id
            return (
              <Fragment key={tb.id}>
                {tb.id === FOLDED_TABS[0] && (
                  <button type="button" className="btn small sf-fold tabs-fold" onClick={() => setMoreTabs(!moreTabs)}
                    aria-expanded={moreTabs}
                    title={moreTabs ? t('Weitere Bereiche ausblenden', 'Hide more areas')
                      : t('Weitere Bereiche: LoRA erstellen/Bearbeiten, Ton-Forensik', 'More areas: Create/Edit LoRA, Audio forensics')}>
                    <FoldChevron open={moreTabs} />
                  </button>
                )}
                {shown && (
                  <button className={tab === tb.id ? 'tab active' : 'tab'} onClick={() => setTab(tb.id)}>
                    {tb.label}
                  </button>
                )}
              </Fragment>
            )
          })}
        </nav>

        <div className="status">
          {openRounds.length > 0 && (
            <button type="button" className="btn small sel-chip" onClick={() => setShownRound(openRounds[0].id)}
              title={t('Ein Agent wartet auf deine Auswahl: anklicken öffnet sie', 'An agent is waiting for your choice: click to open it')}>
              {t(`Auswahl offen (${openRounds.length})`, `Choice open (${openRounds.length})`)}
            </button>
          )}
          <JobsChip open={dockOpen} pinned={dockPinned} onToggle={(shown) => { setDockOpen(!shown); setDockPinned(!shown) }} />
          {cardDue ? (
            <button type="button" className="cpu-mode" onClick={() => setSetupOpen(true)} title={cardDue.text}>⚠ {cardShort(cardDue)}</button>
          ) : health?.cpu_mode && !health.remote && <CpuModeChip mode={health.cpu_mode} vulkan={!!health.vulkan_engine} audio={!!health.vulkan_audio} />}
          <span className={health?.comfy_running ? 'dot ok' : 'dot off'} />

          {/* Was liegt im VRAM? Wichtiger als der GPU-Name, deshalb zuerst. */}
          {multiGpu ? (
            // Mehrere Karten: je Karte Name und Balken; ein Klick öffnet, was für sie gilt
            health!.gpus!.map((g) => (
              <GpuChip key={g.index} gpu={g} gpus={health!.gpus!} model={(health!.vram_loaded ?? []).filter((l) => l.card === g.index).map((l) => l.model).join(', ')}
                working={!!(g.roles.includes('image') ? health!.current_job : health!.second_job && g.index === health!.second_card)} onChanged={refreshHealth} onError={setNotice}
                onSetup={() => setSetupOpen(true)} setupDue={setupDue} card={health?.card_setup} onSwitching={() => setSwitching(true)} />
            ))
          ) : (
            // Eine Karte: Balken und Belegung; ein Klick wählt den Rechenweg (ComfyUI oder stable-diffusion.cpp)
            <VramChip name={health?.gpu?.name} label={vram} pct={vramPct} engine={health?.engine} remote={health?.remote}
              onChanged={refreshHealth} onSetup={() => setSetupOpen(true)} setupDue={setupDue}
              card={health?.card_setup} onSwitching={() => setSwitching(true)} />
          )}

          {loaded.length > 0 && (
            <span className="loaded">
              {loaded.filter((l, i) => loaded.findIndex((o) => o.model === l.model && o.backend === l.backend) === i).map((l) => (
                <span
                  key={`${l.backend} ${l.model}`}
                  className="badge ok"
                  title={t(`geladen in ${l.backend}`, `loaded in ${l.backend}`) + where(l)}
                >
                  {l.model}
                </span>
              ))}
            </span>
          )}
          {/* Ein Knopf (Nutzer 5.12.2026): „VRAM leer“, solange nichts geladen ist, sonst „VRAM leeren“; während eines
              Auftrags gesperrt, das Entladen bräche ihn ab */}
          <button
            className="btn small ghost"
            onClick={freeVram}
            disabled={loaded.length === 0 || busy || stopping}
            title={loaded.length === 0
              ? t('Im Grafikspeicher liegt kein Modell.', 'No model is loaded in video memory.')
              : busy ? t('Geht nach dem laufenden Auftrag.', 'Possible after the running job.')
                : t('Alle Modelle aus dem Grafikspeicher entladen', 'Unload all models from video memory')}
          >
            {loaded.length === 0 ? t('VRAM leer', 'VRAM empty') : t('VRAM leeren', 'Free VRAM')}
          </button>

          {busy && (
            <button
              className="btn small danger"
              onClick={stopJob}
              disabled={stopping}
              title={t('Laufende Generierung abbrechen', 'Cancel the running generation')}
            >
              {stopping ? '…' : t('■ Stopp', '■ Stop')}
            </button>
          )}

          {/* Nur, wenn ComfyUI wirklich nicht läuft (Nutzer 5.12.2026): nicht während eines Auftrags, in dem es unter
              Last die Statusabfrage verpasst; der Server zählt einen lebenden Prozess seit 1.6.0 als laufend */}
          {health && !health.comfy_running && !busy && (
            <button className="btn small" onClick={startBackend} disabled={starting}
              title={t('ComfyUI schon jetzt starten. Sonst startet es beim ersten Auftrag von selbst (rund 30 s).',
                'Start ComfyUI now. Otherwise it starts by itself with the first job (about 30 s).')}>
              {starting ? t('startet…', 'starting…') : t('Backend starten', 'Start backend')}
            </button>
          )}
        </div>

        <button
          className="btn small ghost report-btn"
          onClick={() => setReporting('')}
          title={t('Anonymisierten Fehlerbericht erstellen und auf GitHub melden',
            'Create an anonymized problem report and send it to GitHub')}
        >
          {t('Problem melden', 'Report a problem')}
        </button>

        {/* Sprachwahl: speichert und laedt neu (i18n.setLang). */}
        <select
          className="lang-select"
          value={getLang()}
          aria-label={t('Sprache', 'Language')}
          title={t('Sprache', 'Language')}
          onChange={(e) => {
            const l = e.target.value as Lang
            if (getLang() !== l) setLang(l)
          }}
        >
          {LANGS.map((l) => (
            <option key={l.id} value={l.id} lang={l.id}>
              {l.name}
            </option>
          ))}
        </select>
      </header>

      {reporting !== null && <ReportDialog initial={reporting} onClose={() => setReporting(null)} />}
      {shownRound && <SelectionDialog roundId={shownRound} onClose={closeRound} onDone={() => { closeRound(); refreshRounds() }} />}
      {setupOpen && (
        <SetupAssistant downloads={downloads} onClose={() => { setSetupOpen(false); setSetupDue(false); refreshHealth() }}
          onSwitching={() => { setSetupOpen(false); setSwitching(true) }}
          onOpenModels={() => setTab('models')} onCreate={(video) => startIntent(video ? 'video' : 'image')} />
      )}

      {switching && <SwitchOverlay startedAt={health?.started_at} onClose={() => setSwitching(false)} />}

      {offline ? (
        <div className="topnotice conn" role="status">
          {t('Keine Verbindung zu NVAI-open. Läuft das Programm noch? Sobald es wieder da ist, geht es hier von selbst weiter; diese Seite offen lassen.',
            'No connection to NVAI-open. Is the program still running? As soon as it is back, everything continues here by itself; keep this page open.')}
        </div>
      ) : outdated && (
        <div className="topnotice conn" role="status">
          {t('NVAI-open wurde aktualisiert, diese Seite zeigt noch die alte Fassung.', 'NVAI-open was updated, and this page still shows the old version.')}
          <button type="button" className="btn small primary" onClick={() => window.location.reload()}>{t('Seite neu laden', 'Reload page')}</button>
        </div>
      )}

      <RemoteIdle />

      {notice && (
        <div
          className="topnotice"
          onClick={() => setNotice(null)}
          title={t('klicken zum Schließen', 'click to close')}
        >
          {notice}
        </div>
      )}

      {/* Downloads auf jeder Seite: Name, Balken, Prozent, was gerade geladen wird. */}
      {dlList.length > 0 && (
        <div className="dlbar" role="status" aria-live="polite">
          {dlList.map((d) => {
            const pct = Math.round(d.progress * 100)
            return (
              <span key={d.job} className="dl-row">
                <button
                  className="dl-item"
                  onClick={() => setTab('models')}
                  title={t('Zur Modellverwaltung', 'Go to model management')}
                >
                  <span className="dl-icon">⬇</span>
                  <span className="dl-name">{d.server ? t(`${d.name} (Remote-GPU)`, `${d.name} (remote GPU)`) : d.name}</span>
                  <span className="dl-track">
                    <span className="dl-fill" style={{ width: `${d.status === 'queued' ? 0 : pct}%` }} />
                  </span>
                  <span className="dl-pct">{d.status === 'queued' ? t('wartet', 'queued') : `${pct} %`}</span>
                  {d.stage && d.status === 'running' && <span className="dl-stage muted small">{d.stage}</span>}
                </button>
                <button
                  className="dl-cancel"
                  onClick={() => downloads.cancel(d.model, d.server)}
                  title={t('Download abbrechen (fertige Dateien bleiben, „Fortsetzen“ lädt den Rest)',
                    'Cancel download (finished files stay; “Resume” downloads the rest)')}
                  aria-label={t(`${d.name}: Download abbrechen`, `${d.name}: cancel download`)}
                >
                  ✕
                </button>
              </span>
            )
          })}
        </div>
      )}

      {/* Erster Start ohne Modell (Konzept „NVAI im Fluss“, Bildschirm A): erst die Absicht, dann die Modelle dafür */}
      {(tab === 'studio' || tab === 'generate') && (
        <Welcome downloads={downloads} modelsVersion={modelsVersion} onGo={startIntent} onShowModels={() => setTab('models')} />
      )}

      <JobDock open={dockOpen} pinned={dockPinned} onClose={() => { setDockOpen(false); setDockPinned(false) }} onShow={showJob}
        tab={tab} studioEvent={studioEvent} />

      <main className={tab === 'studio' ? 'content studio-mode' : 'content'}>
        {/* Generieren und VHS bleiben nach dem ersten Besuch bestehen, nur ausgeblendet: Ein laufender Auftrag behält so
            Fortschritt und „Abbrechen“, Prompt und Einstellungen bleiben (vorher war beim Zurückkommen alles weg) */}
        {(tab === 'generate' || kept.generate) && (
          <div hidden={tab !== 'generate'}>
            <ErrorBoundary area={t('Generieren', 'Generate')}>
              <GeneratePanel health={health} event={events} downloads={downloads} modelsVersion={modelsVersion}
                onShowModels={() => setTab('models')} focus={genFocus} preset={genPreset} onOpenStudio={openStudio}
                studioEvent={studioEvent} visible={tab === 'generate'} />
            </ErrorBoundary>
          </div>
        )}
        {(tab === 'vhs' || kept.vhs) && (
          <div hidden={tab !== 'vhs'}>
            <ErrorBoundary area="VHS"><VhsPanel event={events} downloads={downloads} onShowModels={() => setTab('models')} /></ErrorBoundary>
          </div>
        )}
        {(tab === 'loras' || kept.loras) && (
          <div hidden={tab !== 'loras'}>
            <ErrorBoundary area="LoRAs"><LorasPanel event={events} modelsVersion={modelsVersion} onShowModels={() => setTab('models')} /></ErrorBoundary>
          </div>
        )}
        {(tab === 'audio' || kept.audio) && (
          <div hidden={tab !== 'audio'}>
            <ErrorBoundary area="Audio"><AudioPanel event={events} active={tab === 'audio'} /></ErrorBoundary>
          </div>
        )}
        {tab === 'history' && <ErrorBoundary area={t('Verlauf', 'History')}><HistoryPanel event={events} /></ErrorBoundary>}
        {tab === 'models' && (
          // Ein gelöschtes Modell: Generieren und Studio lesen ihre Modellliste neu (der Server meldet nur LoRAs)
          <ErrorBoundary area={t('Modelle', 'Models')}>
            <ModelsPanel event={events} onChanged={refreshHealth} downloads={downloads} modelsVersion={modelsVersion}
              onDeleted={() => setModelsVersion((v) => v + 1)}
              card={health?.card_setup} onSwitching={() => setSwitching(true)} onSetup={() => setSetupOpen(true)} />
          </ErrorBoundary>
        )}
        {/* Das Studio bleibt wie die anderen bestehen; ausgeblendet blendet es sich selbst aus (seine Wurzel ist ein Grid) */}
        {(tab === 'studio' || kept.studio) && (
          <ErrorBoundary area="Studio" className={tab === 'studio' ? '' : 'crash-away'} extra={
            // Liegt es am Projekt, käme der Fehler nach jedem Neuladen wieder
            <button type="button" className="btn small" onClick={() => {
              try { sessionStorage.setItem('nvai-studio-closed', '1') } catch { /* gesperrter Speicher: dann nur neu laden */ }
              window.location.reload()
            }}>{t('Ohne Projekt öffnen', 'Open without a project')}</button>
          }>
            <StudioPanel event={events} studioEvent={studioEvent} assetsVersion={assetsVersion} modelsVersion={modelsVersion}
              visible={tab === 'studio'} onShowModels={() => setTab('models')} onOpenCast={openCast} onOpenBlocking={openBlocking} downloads={downloads}
              focus={studioFocus} wizard={wizardN} />
          </ErrorBoundary>
        )}
      </main>
    </div>
  )
}

/** Hinweis oben in der Leiste: Karte ohne CUDA/ROCm (GitHub-Issue #3; Nutzer 21.11.2026: „oben in der Leiste warnen,
 * dass es auf der CPU läuft, und mouse over Hinweis, was es für ihn bedeutet und was zu machen wäre“). Bilder und Videos
 * rechnen dort über die Vulkan-Engine (stable-diffusion.cpp), Ton und Stimme über audio.cpp. Ohne Vulkan-Engine rechnet
 * alles auf dem Prozessor. */
function CpuModeChip({ mode, vulkan, audio }: {
  mode: NonNullable<Health['cpu_mode']>; vulkan: boolean; audio: boolean
}) {
  const cards = mode.cards.length ? mode.cards.join(', ') : t('die Grafikkarte', 'the graphics card')
  const why = mode.reason === 'amd_unsupported'
    ? t(`${cards} wird von AMDs PyTorch für Windows (ROCm) nicht unterstützt.`,
      `${cards} is not supported by AMD's PyTorch for Windows (ROCm).`)
    : mode.reason === 'nvidia_unsupported'
      ? t(`${cards}: PyTorch mit CUDA 13 rechnet erst ab GeForce GTX 16 und RTX 20.`,
        `${cards}: PyTorch with CUDA 13 needs a GeForce GTX 16, an RTX 20 or newer.`)
      : mode.reason === 'no_cuda_rocm'
      ? t(`${cards}: NVAI-open nutzt PyTorch unter Windows nur auf NVIDIA-Karten (CUDA) und neueren Radeons (ROCm).`,
        `${cards}: on Windows, NVAI-open uses PyTorch only on NVIDIA cards (CUDA) and newer Radeons (ROCm).`)
      : t(`PyTorch konnte beim Einrichten nicht auf ${cards} rechnen.`,
        `PyTorch could not compute on ${cards} during setup.`)
  const report = t('Läuft etwas nicht oder ist es sehr langsam: bitte über „Problem melden“ (oben rechts) berichten, der Bericht enthält die Zeiten.',
    'If something does not work or is very slow: please tell us via "Report a problem" (top right); the report includes the timings.')
  if (mode.reason === 'rocm_optional') {
    // RX 5000, RX 6500/6400 (seit 0.5.38; Nutzer 24.11.2026: „bau ROCm für RX 5000 und 6000 so ein“): ROCm eingerichtet
    // und geprüft, Vulkan bleibt die Vorgabe, bis ROCm auf diesen Karten gemessen ist
    const now = vulkan
      ? t(`Auf ${cards} rechnet NVAI-open Bilder (FLUX.2 Klein 4B, Z-Image Turbo, FLUX 3, SDXL) und Videos (LTX-2.5, Wan 2.2 TI2V 5B, Wan 2.1 1.3B) zunächst über Vulkan (stable-diffusion.cpp)${audio ? ', Ton und Sprecherstimme über audio.cpp' : ''}, alles andere auf dem Prozessor.`,
        `On ${cards}, NVAI-open computes images (FLUX.2 Klein 4B, Z-Image Turbo, FLUX 3, SDXL) and videos (LTX-2.5, Wan 2.2 TI2V 5B, Wan 2.1 1.3B) through Vulkan (stable-diffusion.cpp) for now${audio ? t(', Ton und Sprecherstimme über audio.cpp', ', sound and the narrator voice through audio.cpp') : ''}, everything else on the processor.`)
      : t(`Auf ${cards} rechnet NVAI-open auf dem Prozessor, bis die Vulkan-Engine geladen ist.`,
        `On ${cards}, NVAI-open computes on the processor until the Vulkan engine is downloaded.`)
    const choice = t('AMDs PyTorch mit ROCm ist für diese Karte eingerichtet und hat beim Einrichten gerechnet. Für alle Modelle, die in den Grafikspeicher passen: unter „Modelle → Deine Hardware“ oder per Klick auf die Speicher-Anzeige „ComfyUI (ROCm, experimentell)“ wählen. Die Pakete für diese Karte sind neu und hier ungemessen; auf der RX 5000 berichten Nutzer anderer Programme von schwacher Leistung.',
      'AMD\'s PyTorch with ROCm is set up for this card and computed during setup. For every model that fits into the graphics memory: choose "ComfyUI (ROCm, experimental)" under "Models → Your hardware" or by clicking the memory display. The packages for this card are new and unmeasured here; on the RX 5000, users of other programs report weak performance.')
    return (
      <span className="cpu-mode" title={`${now}\n\n${choice}\n\n${report}`}>
        ⚠ {t('Vulkan (experimentell)', 'Vulkan (experimental)')}
      </span>
    )
  }
  if (vulkan) {
    const how = t('Deshalb rechnet NVAI-open Bilder und Videos über Vulkan auf der Karte (stable-diffusion.cpp, experimentell).',
      'NVAI-open therefore computes images and videos through Vulkan on the card (stable-diffusion.cpp, experimental).')
    const sound = audio
      ? t('Ton (Stable Audio 3) und Sprecherstimme (Qwen3-TTS) rechnen über audio.cpp ebenfalls auf der Karte. Qwen-Image, Krea 2, Fotos restaurieren und 3D gehen auf dieser Karte nicht.',
        'Sound (Stable Audio 3) and the narrator voice (Qwen3-TTS) also compute on the card through audio.cpp. Qwen-Image, Krea 2, restoring photos and 3D do not work on this card.')
      : t('Ton rechnet auf dem Prozessor und braucht länger. Qwen-Image, Krea 2, Fotos restaurieren, die Sprecherstimme und 3D gehen auf dieser Karte nicht.',
        'Sound computes on the processor and takes longer. Qwen-Image, Krea 2, restoring photos, the narrator voice and 3D do not work on this card.')
    const means = t('Was das heißt: Gedacht sind die Modelle, die unter „Modelle“ als empfohlen markiert sind: FLUX.2 Klein 4B (schnell, auch mit Referenzbildern) und Z-Image Turbo für Bilder mit Schrift, dazu SDXL-Modelle wie Juggernaut XL, Pony oder Illustrious; für Videos LTX-2.5 mit Ton (GGUF, ab 32 GB Arbeitsspeicher), Wan 2.2 TI2V 5B mit Startbild und Wan 2.1 T2V 1.3B (alle langsam).',
      'What this means: the models marked as recommended under "Models" are meant for it: FLUX.2 Klein 4B (fast, also with reference images) and Z-Image Turbo for images with text, plus SDXL models such as Juggernaut XL, Pony or Illustrious; for videos LTX-2.5 with sound (GGUF, from 32 GB of system RAM), Wan 2.2 TI2V 5B with a start image and Wan 2.1 T2V 1.3B (all slow).') + ' ' + sound + ' ' + t('Studio-Schnitt und Export laufen normal.', 'Studio editing and export work normally.')
    return (
      <span className="cpu-mode" title={`${why} ${how}\n\n${means}\n\n${report}`}>
        ⚠ {t('Vulkan (experimentell)', 'Vulkan (experimental)')}
      </span>
    )
  }
  const means = t('Deshalb rechnet NVAI-open auf dem Prozessor. Was das heißt: Bilder und Videos dauern sehr lange (viele Minuten je Bild), große Modelle wie Qwen-Image, FLUX oder LTX sind kaum nutzbar, Sprecherstimme und 3D gehen nicht. Studio-Schnitt und Export laufen normal; Audio-Werkzeuge und Ton-Forensik rechnen ebenfalls auf dem Prozessor und brauchen länger.',
    'NVAI-open therefore computes on the processor. What this means: images and videos take very long (many minutes per image), large models such as Qwen-Image, FLUX or LTX are hardly usable, the narrator voice and 3D do not work. Studio editing and export work normally; the audio tools and audio forensics also compute on the processor and take longer.')
  const todo = ['amd_unsupported', 'nvidia_unsupported', 'no_cuda_rocm'].includes(mode.reason)
    ? t('Was hilft: den aktuellen Grafiktreiber installieren und im Startmenü „NVAI-open reparieren“ ausführen; dann richtet das Setup Vulkan für die Karte ein, wenn Vulkan sie sieht. Am schnellsten ist eine NVIDIA-Grafikkarte oder eine Radeon RX 7000 oder 9000 (RX 5000 und RX 6000 experimentell).',
      'What helps: install the current graphics driver and run "Repair NVAI-open" from the Start menu; the setup then sets up Vulkan for the card if Vulkan sees it. Fastest is an NVIDIA graphics card or a Radeon RX 7000 or 9000 (RX 5000 and RX 6000 experimental).')
    : t('Was hilft: den aktuellen Grafiktreiber installieren (bei AMD Adrenalin 26.2.2 oder neuer), danach im Startmenü „NVAI-open reparieren“ ausführen.',
      'What helps: install the current graphics driver (for AMD, Adrenalin 26.2.2 or newer), then run "Repair NVAI-open" from the Start menu.')
  return (
    <span className="cpu-mode" title={`${why} ${means}\n\n${todo}\n\n${report}`}>
      ⚠ {t('Rechnet auf dem Prozessor', 'Running on the CPU')}
    </span>
  )
}
