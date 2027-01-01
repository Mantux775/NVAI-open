import { LinkText } from '../components/LinkText'
import { Fragment, useCallback, useEffect, useMemo, useState } from 'react'
import {
  api, KIND_LABEL, LORA_BASE_LABEL, type LoraUploadResult, type ModelInfo, type ModelKind, type ServerEvent,
} from '../api'
import type { CardSetup } from '../api'
import type { Downloads } from '../downloads'
import { t } from '../i18n'
import { MODEL_ACTIVATED } from '../flow/generate/models'
import { decimal } from '../studio/time'
import { GpuSettings } from '../components/GpuSettings'
import { EstimateBadge, HardwareSection } from '../components/HardwareInfo'
import { ContentBadge } from '../components/ContentBadge'
import { LICENSES_CHANGED, LicenseBadge, licenseBlocked } from '../components/LicenseBadge'
import { AgentAccess } from '../components/AgentAccess'
import { FolderSettings } from '../components/FolderSettings'
import { RemoteModelsNote } from '../components/RemoteGpu'
import { RemoteSection } from '../components/RemoteSection'
import { HfSearch } from './HfSearch'
import { CivitaiSearch } from './CivitaiSearch'
import { HfToken } from './HfToken'
import { GatedNotice } from '../components/GatedNotice'
import { LoraAssign, LoraUpload } from '../components/LoraFile'
import { onThisPc, OwnModels } from '../components/OwnModels'

interface Props {
  event: ServerEvent | null
  onChanged: () => void
  downloads: Downloads
  /** zählt hoch, wenn eine LoRA hinzukam, zugeordnet oder gelöscht wurde (auch per MCP) */
  modelsVersion?: number
  /** Modelldateien gelöscht oder Unfertiges aufgeräumt: die anderen Reiter lesen ihre Modellliste neu */
  onDeleted?: () => void
  /** Andere Grafikkarte als bei der Einrichtung (seit 1.9.15): Hinweis unter „Deine Hardware“ */
  card?: CardSetup | null
  onSwitching?: () => void
  onSetup?: () => void
}

type Filter = ModelKind | 'all' | 'fav' | 'rec' | 'uncensored'

const FILTERS: { id: Filter; label: string }[] = [
  { id: 'all', label: t('Alle', 'All') },
  { id: 'rec', label: t('Für deine Karte', 'For your GPU') },
  { id: 'fav', label: t('★ Favoriten', '★ Favorites') },
  // Einstufung laut content.py (Nutzer 30.11.2026: „einen filter unter den modellen für unzensiert“)
  { id: 'uncensored', label: t('Unzensiert', 'Uncensored') },
  { id: 'image', label: t('Bild', 'Image') },
  { id: 'audio', label: t('Audio', 'Audio') },
  { id: 'speech', label: t('Sprache', 'Speech') },
  { id: 'video', label: t('Video', 'Video') },
  { id: '3d', label: '3D' },
  { id: 'controlnet', label: 'ControlNet' },
  { id: 'lora', label: 'LoRA' },
  { id: 'upscale', label: t('Hochskalieren', 'Upscale') },
  { id: 'interpolate', label: t('Zwischenbilder', 'Frame interpolation') },
  { id: 'video_upscale', label: t('Video hochskalieren', 'Upscale video') },
  { id: 'talking_photo', label: t('Sprechendes Foto', 'Talking photo') },
  { id: 'singing', label: t('Gesang', 'Singing') },
]

// Namen der Zusatzfunktionen hinter optionalen Dateien (catalog: "optional")
const EXTRAS: Record<string, string> = {
  dfr: t('Höchste Qualität (DFR)', 'Best quality (DFR)'),
  auto_duration: t('Länge automatisch', 'Automatic length'),
  temporal_upscale: t('48 fps', '48 fps'),
  style_reference: t('Stil-Referenz', 'Style reference'),
  layout: t('Layout-Video (Layout to Render)', 'Layout video (layout to render)'),
  fast: t('Schnell (kleinerer Renderer)', 'Fast (smaller renderer)'),
  fast_decode: t('Schnell dekodieren', 'Fast decoding'),
  lightning: t('Lightning (4 statt 20 Schritte, empfohlen)', 'Lightning (4 instead of 20 steps, recommended)'),
  pose_control: t('Im Video tauschen (Posen übernehmen)', 'Swap in the video (follow the poses)'),
  tela_nvfp4: t('NVFP4-Fassung für tela', 'NVFP4 version for tela'),
  minimax_writer: t('Prompt-Aufbereitung (Qwen3.5-9B)', 'Prompt preparation (Qwen3.5-9B)'),
  tela_int4: t('INT4-Fassung für tela', 'INT4 version for tela'),
  refine: t('Bestes Bild (NVIDIA-Refiner und Latent-Upscaler, empfohlen)', 'Best picture (NVIDIA refiner and a latent upscaler, recommended)'),
  second_text: t('Sprachmodell für die zweite Karte', 'Language model for the second card'),
}

/** Lizenzen der mitgeladenen Teile (seit 1.8.3, server components.py): Für den kommerziellen Einsatz zählt jede, nicht
 *  nur die des Modells. Sichtbar nur, was abweicht oder nicht überall kommerziell ist; der Rest steht im Tooltip. */
function partNotable(c: NonNullable<ModelInfo['components']>[number]): boolean {
  return c.differs || c.commercial !== true
}

/** Steht die Art schon im Namen („Qwen-Image-VAE“), reicht der Name: „VAE Qwen-Image-VAE“ sagte es doppelt. */
const partName = (c: NonNullable<ModelInfo['components']>[number]) => c.name.includes(c.part_label) ? c.name : `${c.part_label} ${c.name}`

function partsTitle(m: ModelInfo): string | undefined {
  const all = m.components ?? []
  if (!all.length) return undefined
  return t('Mitgeladene Teile: ', 'Parts loaded with it: ')
    + all.map((c) => `${partName(c)} (${c.license})`).join(', ')
}

function PartLicenses({ model: m }: { model: ModelInfo }) {
  const shown = (m.components ?? []).filter(partNotable)
  if (!shown.length) return null
  return (
    <p className="muted small">
      {t('Teile mit eigener Lizenz: ', 'Parts with their own license: ')}
      {shown.map((c, i) => (
        <span key={c.name}>
          {i > 0 && ' · '}
          <span title={[c.note, c.optional ? t(`nur mit dem Zusatz ${c.optional}`, `only with the add-on ${c.optional}`) : '']
            .filter(Boolean).join(' · ') || undefined}>
            {partName(c)}:{' '}
            <a href={c.url} target="_blank" rel="noreferrer" className={c.commercial === true ? '' : 'warn-text'}>
              {c.license}
            </a>
            {c.commercial === false ? t(' (nicht kommerziell)', ' (non-commercial)')
              : c.commercial === 'region' ? t(' (nicht in jedem Land)', ' (not in every country)') : ''}
          </span>
        </span>
      ))}
    </p>
  )
}

function extrasLabel(m: ModelInfo): string {
  const names = new Set(m.files.filter((f) => f.optional && !f.installed).map((f) => f.optional as string))
  return [...names].map((n) => EXTRAS[n] ?? n).join(', ')
}

export function ModelsPanel({ event: _event, onChanged, downloads: dls, modelsVersion = 0, onDeleted, card, onSwitching, onSetup }: Props) {
  const [models, setModels] = useState<ModelInfo[]>([])
  const [active, setActive] = useState<Record<string, string | null>>({})
  const [filter, setFilter] = useState<Filter>('all')
  const [query, setQuery] = useState('')
  // Nur, was auf dieser Karte rechnet (Nutzer 22.11.2026: „es soll nicht kompaktible modelle via default ausblenden
  // (unter filter "nur Kompaktible anzeigen")“); Vorgabe an, die Wahl bleibt gespeichert
  const [onlyCompatible, setOnlyCompatible] = useState(() => {
    try { return localStorage.getItem('nvai-models-compatible') !== '0' } catch { return true }
  })
  const toggleCompatible = (on: boolean) => {
    setOnlyCompatible(on)
    try { localStorage.setItem('nvai-models-compatible', on ? '1' : '0') } catch { /* nur diese Sitzung */ }
  }
  const [hfOpen, setHfOpen] = useState(false)
  // Eigene LoRA-Datei hinzufügen (seit 0.5.24) und die LoRA, deren Zuordnung gerade offen ist
  const [uploadOpen, setUploadOpen] = useState(false)
  const [assigning, setAssigning] = useState<string | null>(null)
  const [expanded, setExpanded] = useState<Set<string>>(new Set())
  const [confirmDelete, setConfirmDelete] = useState<string | null>(null)
  const [confirmCleanup, setConfirmCleanup] = useState(false)
  const [busyDownloads, setBusyDownloads] = useState(0)
  const [busyDelete, setBusyDelete] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    const [m, h] = await Promise.all([api.models(), api.health()])
    setModels(m)
    setActive(h.active_models)
    setBusyDownloads((h.current_download ? 1 : 0) + h.download_queue_depth)
  }, [])

  const cancelDownloads = async () => {
    setError(null)
    try {
      const res = await api.cancelDownloads()
      setMessage(
        res.cancelled
          ? t(
              `${res.cancelled} Download(s) abgebrochen. Fertige Dateien bleiben, „Fortsetzen“ lädt den Rest.`,
              `${res.cancelled} download(s) cancelled. Finished files stay; “Resume” downloads the rest.`,
            )
          : t('Es lief kein Download.', 'No download was running.'),
      )
      await dls.sync()
      await load()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  const cleanup = async () => {
    setConfirmCleanup(false)
    setError(null)
    try {
      const res = await api.cleanupPartial()
      const names = res.cleaned.map((c) => c.name).join(', ')
      setMessage(
        res.cleaned.length
          ? t(
              `Aufgeräumt: ${names} — ${decimal(String(res.freed_gb))} GB frei`,
              `Cleaned up: ${names} — ${decimal(String(res.freed_gb))} GB freed`,
            )
          : t('Keine unvollständigen Installationen gefunden.', 'No incomplete installations found.'),
      )
      await load()
      onChanged()
      if (res.cleaned.length) onDeleted?.()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  useEffect(() => {
    load().catch((e) => setError(String((e as Error).message ?? e)))
  }, [load])

  // LoRA von außen hinzugekommen oder geändert (MCP add_lora, Generieren-Seite): Liste neu lesen
  useEffect(() => {
    if (modelsVersion) load()
  }, [modelsVersion, load])

  /** Ein Modell in der Liste aufklappen und hinscrollen; ein gesetzter Filter könnte es verbergen */
  const showModel = (id: string) => {
    setFilter('all')
    setQuery('')
    setExpanded((s) => new Set(s).add(id))
    setTimeout(() => document.getElementById(`model-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' }), 80)
  }

  const loraAdded = async (r: LoraUploadResult) => {
    const base = LORA_BASE_LABEL[r.model.family] ?? r.model.family
    setError(null)
    setMessage(
      (r.existing
        ? t(`Diese Datei ist schon da als „${r.model.name}“; ihre Zuordnung ist jetzt ${base}.`,
          `This file is already there as “${r.model.name}”; its assignment is now ${base}.`)
        : t(`„${r.model.name}“ ist hinzugefügt (${base}). Beim Generieren erscheint sie unter „LoRAs“, sobald ein `
            + 'passendes Modell gewählt ist.',
          `“${r.model.name}” was added (${base}). When generating, it shows up under “LoRAs” as soon as a matching `
            + 'model is selected.'))
      + (r.warning ? ` ${r.warning}` : ''),
    )
    setUploadOpen(false)
    setFilter('lora')
    setQuery('')
    await load()
    showModel(r.model.id)
  }

  // Ein Download ist fertig geworden (egal auf welcher Seite gestartet): Liste neu lesen.
  useEffect(() => {
    if (dls.finished === 0) return
    load()
    onChanged()
  }, [dls.finished, load, onChanged])

  // clean=true bei unvollstaendigem Stand: Reste weg, dann frisch laden.
  // Fortsetzen ist bei kaputten Fragmenten unzuverlaessiger als ein Neustart.
  const download = async (m: ModelInfo, clean = false) => {
    setError(null)
    try {
      await dls.start(m.id, clean)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  const remove = async (m: ModelInfo, forget = false) => {
    setConfirmDelete(null)
    setBusyDelete(m.id)
    setError(null)
    setMessage(null)
    try {
      const res = await api.deleteModel(m.id, forget)
      const parts = []
      if (m.local) parts.push(t(`„${m.name}“ ist aus der Liste, die Datei liegt noch an ihrem Platz`, `“${m.name}” is off the list, the file is still where it was`))
      else if (forget) parts.push(t(`„${m.name}“ ist aus der Liste`, `“${m.name}” is off the list`))
      if (res.removed.length) {
        parts.push(
          t(
            `${res.removed.length} Datei(en), ${decimal(String(res.freed_gb))} GB frei`,
            `${res.removed.length} file(s), ${decimal(String(res.freed_gb))} GB freed`,
          ),
        )
      }
      if (res.failed.length) {
        const kept = res.failed.join('; ')
        parts.push(t(`behalten: ${kept}`, `kept: ${kept}`))
      }
      setMessage(`${m.name}: ${parts.join(' · ') || t('nichts zu löschen', 'nothing to delete')}`)
      await load()
      onChanged()
      onDeleted?.()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusyDelete(null)
    }
  }

  // Haken „Ich habe eine Genehmigung erworben“ (Nutzer 31.10.2026): gilt für alle Modelle mit derselben Lizenz,
  // deshalb sofort bei allen umschalten; bei Fehler zurückdrehen.
  const confirmLicense = async (m: ModelInfo, confirmed: boolean) => {
    const mark = (value: boolean) =>
      setModels((list) => list.map((x) => (x.license_badge && x.license === m.license ? { ...x, license_confirmed: value } : x)))
    mark(confirmed)
    try {
      await api.confirmLicense(m.id, confirmed)
      window.dispatchEvent(new Event(LICENSES_CHANGED))  // Verlauf und Studio prüfen ihre Marken neu
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
      mark(!confirmed)
    }
  }

  const toggleFav = async (m: ModelInfo) => {
    // Sofort umschalten, damit der Klick nicht nachhängt; bei Fehler zurückdrehen.
    setModels((list) =>
      list.map((x) => (x.id === m.id ? { ...x, favorite: !x.favorite } : x)),
    )
    try {
      await api.toggleFavorite(m.id, !m.favorite)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
      setModels((list) =>
        list.map((x) => (x.id === m.id ? { ...x, favorite: m.favorite } : x)),
      )
    }
  }

  const activate = async (m: ModelInfo) => {
    setError(null)
    try {
      await api.setActiveModel(m.id)
      window.dispatchEvent(new CustomEvent(MODEL_ACTIVATED, { detail: { kind: m.kind, id: m.id } }))
      await load()
      onChanged()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  const toggle = (id: string) =>
    setExpanded((s) => {
      const next = new Set(s)
      next.has(id) ? next.delete(id) : next.add(id)
      return next
    })

  const incompatible = useMemo(() => models.filter((m) => m.usable === false).length, [models])
  const pool = useMemo(() => (onlyCompatible ? models.filter((m) => m.usable !== false) : models),
    [models, onlyCompatible])
  const shown = useMemo(() => {
    const base =
      filter === 'fav'
        ? pool.filter((m) => m.favorite)
        : filter === 'rec'
          ? pool.filter((m) => m.recommended)
          : filter === 'uncensored'
          ? pool.filter((m) => m.content === 'uncensored' || m.content === 'partial')
          : filter === 'all'
            ? pool
            : pool.filter((m) => m.kind === filter)
    // Jedes Wort muss irgendwo vorkommen: Name, Einsatzzweck, Familie, Lizenz oder Beschreibung.
    const words = query.toLowerCase().split(/\s+/).filter(Boolean)
    const hits = words.length
      ? base.filter((m) => {
          const text = [m.name, m.id, m.best_for, m.family, m.license, m.description]
            .join(' ')
            .toLowerCase()
          return words.every((w) => text.includes(w))
        })
      : base
    // Favoriten oben -- der Zweck der Markierung ist schnelles Wiederfinden --, dann
    // die Empfehlungen für die erkannte Karte.
    // Unter „Unzensiert“ stehen die teilweise gefilterten als eigene Gruppe darunter (seit 1.10.0)
    const free = (m: ModelInfo) => Number(filter === 'uncensored' && m.content === 'uncensored')
    return [...hits].sort(
      (a, b) =>
        free(b) - free(a) || Number(b.favorite) - Number(a.favorite) || Number(b.recommended) - Number(a.recommended),
    )
  }, [pool, filter, query])

  const favCount = useMemo(() => models.filter((m) => m.favorite).length, [models])

  const totalDisk = useMemo(
    () => models.filter((m) => m.installed).reduce((s, m) => s + m.disk_gb, 0),
    [models],
  )
  const hasPartial = useMemo(() => models.some((m) => m.partially_installed), [models])

  return (
    <div className="models">
      <FolderSettings />
      <HardwareSection card={card} onSwitching={onSwitching} onSetup={onSetup} />
      <RemoteSection version={modelsVersion} downloads={dls} />
      <GpuSettings />
      <AgentAccess />
      <RemoteModelsNote version={modelsVersion} />
      <div className="model-toolbar">
        <div className="filters">
          {FILTERS.filter((f) => f.id !== 'controlnet' || models.some((m) => m.kind === 'controlnet')).map((f) => (
            <button
              key={f.id}
              className={filter === f.id ? 'tab active' : 'tab'}
              onClick={() => setFilter(f.id)}
            >
              {f.label}
              <span className="count">
                {f.id === 'all'
                  ? pool.length
                  : f.id === 'fav'
                    ? favCount
                    : f.id === 'rec'
                      ? pool.filter((m) => m.recommended).length
                      : f.id === 'uncensored'
                      ? pool.filter((m) => m.content === 'uncensored').length
                      : pool.filter((m) => m.kind === f.id).length}
              </span>
            </button>
          ))}
        </div>
        <div className="toolbar-actions">
          {incompatible > 0 && (
            <label className="check compat-filter" title={t(
              'Blendet Modelle aus, die auf dieser Grafikkarte nicht rechnen (der Hinweis auf ihrer Karte sagt, warum).',
              'Hides models that do not compute on this graphics card (the note on their card says why).')}>
              <input type="checkbox" checked={onlyCompatible} onChange={(e) => toggleCompatible(e.target.checked)} />
              {t('Nur kompatible anzeigen', 'Show only compatible')}
              {onlyCompatible && <span className="muted small"> ({t(`${incompatible} ausgeblendet`, `${incompatible} hidden`)})</span>}
            </label>
          )}
          <input
            className="model-search"
            type="search"
            placeholder={t('Modelle durchsuchen …', 'Search models …')}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <button
            className={hfOpen ? 'btn small' : 'btn small ghost'}
            onClick={() => setHfOpen((o) => !o)}
          >
            {hfOpen
              ? t('Suche schließen', 'Close search')
              : t('Modelle und LoRAs suchen', 'Search models and LoRAs')}
          </button>
          <button
            className={uploadOpen ? 'btn small' : 'btn small ghost'}
            title={t('Modelle und LoRAs einbinden, die schon auf diesem PC liegen',
              'Link models and LoRAs you already have on this PC')}
            onClick={() => setUploadOpen((o) => !o)}
          >
            {uploadOpen ? t('Eigene Dateien schließen', 'Close own files') : t('Eigene Dateien einbinden', 'Add your own files')}
          </button>
          {busyDownloads > 0 && (
            <button className="btn small ghost danger-text" onClick={cancelDownloads}>
              {busyDownloads > 1
                ? t(`${busyDownloads} Downloads abbrechen`, `Cancel ${busyDownloads} downloads`)
                : t('1 Download abbrechen', 'Cancel 1 download')}
            </button>
          )}
          {hasPartial &&
            (confirmCleanup ? (
              <span className="confirm">
                <span className="muted small">
                  {t('Unfertige Daten löschen?', 'Delete incomplete data?')}
                </span>
                <button className="btn small danger" onClick={cleanup}>
                  {t('Ja', 'Yes')}
                </button>
                <button className="btn small ghost" onClick={() => setConfirmCleanup(false)}>
                  {t('Nein', 'No')}
                </button>
              </span>
            ) : (
              <button
                className="btn small ghost"
                title={t(
                  'Löscht unvollständige Installationen und Download-Fragmente',
                  'Deletes incomplete installations and download fragments',
                )}
                onClick={() => setConfirmCleanup(true)}
              >
                {t('Unfertiges aufräumen', 'Clean up incomplete')}
              </button>
            ))}
          <span className="muted small">
            {t(`${decimal(totalDisk.toFixed(1))} GB belegt`, `${decimal(totalDisk.toFixed(1))} GB used`)}
          </span>
        </div>
      </div>

      {error && <div className="error">{error}</div>}
      {message && <div className="notice">{message}</div>}

      {/* key: beim Wechsel auf den LoRA-Filter neu aufgeklappt */}
      <details className="lora-intro" open={filter === 'lora'} key={filter === 'lora' ? 'open' : 'closed'}>
        <summary>{t('Wozu sind LoRAs gut?', 'What are LoRAs for?')}</summary>
        <p>
          {t(
            'Eine LoRA ist ein kleiner Zusatz (meist 50 MB bis 1 GB) zu einem großen Modell. Sie bringt ihm '
              + 'eine Sache bei, die es allein nicht so gut kann: einen Stil (Pixel-Art, Film-Look), mehr '
              + 'Realismus (Hautstruktur, natürliches Licht), eine Kamerafahrt im Video oder eine bestimmte '
              + 'Figur. Das Modell selbst bleibt unverändert, die LoRA wird nur beim Generieren dazugeschaltet.',
            'A LoRA is a small add-on (usually 50 MB to 1 GB) for a large model. It teaches the model one '
              + 'thing it cannot do as well on its own: a style (pixel art, film look), more realism (skin '
              + 'texture, natural light), a camera move in a video or a specific character. The model itself '
              + 'stays unchanged; the LoRA is only switched on while generating.',
          )}
        </p>
        <p>
          {t(
            'So geht es: Über „Modelle und LoRAs suchen“ eine LoRA laden, NVAI-open prüft vorher, zu welchem '
              + 'Modell sie passt. Beim Generieren erscheint sie unter dem gewählten Modell: anhaken, Stärke '
              + 'meist 0,6 bis 1,0, und die Trigger-Wörter in den Prompt. Eine LoRA kostet etwas Rechenzeit. '
              + 'Ob Ergebnisse verkauft werden dürfen, steht bei jeder LoRA unter Lizenz.',
            'How to use: load a LoRA via “Search models and LoRAs”; NVAI-open checks first which model it fits. '
              + 'When generating it appears below the selected model: tick it, strength usually 0.6 to 1.0, '
              + 'and put the trigger words into the prompt. A LoRA costs some extra time. Whether results '
              + 'may be sold is shown under license for each LoRA.',
          )}
        </p>
        <p>
          {t(
            'Eigene Modelle und LoRAs (selbst trainiert oder von anderswo): „Eigene Dateien einbinden“. NVAI-open erkennt am '
              + 'Dateikopf, zu welchem Modell eine LoRA gehört; unter „Zuordnung“ an der LoRA lässt sich das ändern, auch '
              + 'Name, Trigger-Wörter und bei Wan 2.2 der Experte (High- oder Low-Noise).',
            'Your own models and LoRAs (trained yourself or from elsewhere): “Add your own files”. NVAI-open detects from the file '
              + 'header which model a LoRA belongs to; “Assignment” on the LoRA changes that, as well as the name, the '
              + 'trigger words and, for Wan 2.2, the expert (high or low noise).',
          )}
        </p>
      </details>

      {uploadOpen && onThisPc() && (
        <OwnModels
          onShowModel={showModel}
          onAdded={(ids, text) => {
            setMessage(text)
            void load()
            for (const x of ids) if (x.load) void dls.start(x.model_id).catch((e) => setError(e instanceof Error ? e.message : String(e)))
          }}
        />
      )}
      {uploadOpen && <LoraUpload catalog={models} onDone={loraAdded} />}

      <HfToken />

      {hfOpen && (
        <HfSearch
          catalog={models}
          onShowModel={showModel}
          onQueued={(text) => {
            setMessage(text)
            load()
          }}
        />
      )}
      {hfOpen && (
        <CivitaiSearch
          catalog={models}
          onQueued={(text) => {
            setMessage(text)
            load()
          }}
        />
      )}

      {shown.map((m, i) => {
        const dl = dls.active[m.id]
        const isActive = active[m.kind] === m.id
        const open = expanded.has(m.id)
        return (
          <Fragment key={m.id}>
          {filter === 'uncensored' && m.content === 'partial' && shown[i - 1]?.content !== 'partial' && (
            <div className="model-group-head">
              <h3>{t('Teilweise zensiert', 'Partly censored')}</h3>
              <p className="muted small">
                {t('Die Trainingsdaten sind teilweise gefiltert: Nacktheit ist möglich, gelingt aber nicht zuverlässig. Der Beleg steht an der Marke jedes Modells.',
                  'The training data is partly filtered: nudity is possible but not reliable. The evidence is in the label of each model.')}
              </p>
            </div>
          )}
          <article
            id={`model-${m.id}`}
            className={`panel model${m.installed ? ' installed' : ''}${m.favorite ? ' fav' : ''}`}
          >
            <button
              className={m.favorite ? 'fav-star on' : 'fav-star'}
              title={
                m.favorite
                  ? t('Favorit entfernen', 'Remove favorite')
                  : t('Als Favorit markieren', 'Mark as favorite')
              }
              onClick={() => toggleFav(m)}
            >
              {m.favorite ? '★' : '☆'}
            </button>
            <div className="model-head">
              <div className="model-title">
                <h3>
                  {m.warning && !(m.license_badge && m.license_confirmed) && (
                    <span className="warn-mark" title={m.warning}>
                      !
                    </span>
                  )}
                  {m.name}
                  <LicenseBadge model={m} />
                  <span className="badge kind">{KIND_LABEL[m.kind]}</span>
                  <ContentBadge model={m} />
                  {isActive && <span className="badge done">{t('aktiv', 'active')}</span>}
                  {m.recommended && (
                    <span
                      className="badge rec"
                      title={t(
                        'Für die erkannte Grafikkarte empfohlen',
                        'Recommended for the detected graphics card',
                      )}
                    >
                      {t('empfohlen', 'recommended')}
                    </span>
                  )}
                  <EstimateBadge id={m.id} />
                  {m.partially_installed && (
                    <span className="badge running">{t('unvollständig', 'incomplete')}</span>
                  )}
                  {m.fits_vram === 'knapp' && (
                    <span
                      className="badge warn"
                      title={t(
                        'Läuft, aber ohne Reserve — vorher VRAM leeren',
                        'Runs, but without headroom — free VRAM first',
                      )}
                    >
                      {t('knapp für diese Karte', 'tight for this GPU')}
                    </span>
                  )}
                  {m.fits_vram === 'nein' && (
                    // Kein Warnzeichen: Das Modell läuft (Nutzer las „lädt nach“ am 25.10. als „lädt nicht“,
                    // obwohl LTX-2.5 tags zuvor Videos gerechnet hatte).
                    <span
                      className="badge"
                      title={t(
                        'Läuft. Das Modell ist größer als der Grafikspeicher, deshalb holt ComfyUI bei jedem Schritt '
                          + 'Teile aus dem Arbeitsspeicher. Gemessen an einem normalen Anschluss (PCIe 4.0 x8) kostet das '
                          + 'wenig (Krea 2 INT8 mit 8 GB: 13,0 statt 12,2 s mit 16 GB), an einem langsamen (PCIe 3.0 x4 '
                          + 'am Riser) viel.',
                        'Runs. The model is larger than the graphics memory, so ComfyUI fetches parts from system '
                          + 'memory at every step. Measured on a normal connection (PCIe 4.0 x8) this costs little '
                          + '(Krea 2 INT8 with 8 GB: 13.0 instead of 12.2 s with 16 GB), on a slow one (PCIe 3.0 x4 on '
                          + 'a riser) a lot.',
                      )}
                    >
                      {t('läuft mit Auslagern (größer als der Grafikspeicher)', 'runs with offloading (larger than graphics memory)')}
                    </span>
                  )}
                  {!m.workflow && m.kind !== 'lora' && <span className="badge">{t('kein Workflow', 'no workflow')}</span>}
                </h3>
                <p className="best-for">{m.best_for}</p>
                {/* Gemessene Zeiten kurz unter dem Modell (features.tested; Nutzer 31.10.2026) */}
                {m.features?.tested && <p className="hint small tested">{m.features.tested}</p>}
                {/* Harte Lizenzgrenze: Warnung immer sichtbar, nicht erst unter „Details“, bis der Nutzer eine eigene
                    Genehmigung bestätigt */}
                {licenseBlocked(m) && m.warning && <p className="warn-banner"><LinkText text={m.warning} /></p>}
                {m.license_badge && (
                  <label
                    className="license-confirm small"
                    title={t(
                      `Gilt für alle Modelle mit der ${m.license}. Nur setzen, wenn die Genehmigung wirklich vorliegt; `
                        + 'dann entfallen Warnung und rote Marken.',
                      `Applies to all models under the ${m.license}. Only tick it if you really have the permission; `
                        + 'the warning and the red marks then go away.',
                    )}
                  >
                    <input
                      type="checkbox"
                      checked={!!m.license_confirmed}
                      onChange={(e) => confirmLicense(m, e.target.checked)}
                    />
                    {t('Ich habe eine Genehmigung erworben', 'I have obtained permission')}
                  </label>
                )}
                {m.kind === 'lora' && m.trigger && (
                  <p className="muted small">{t('Trigger', 'Trigger')}: <code>{m.trigger}</code></p>
                )}
                {m.gpu_note && <p className="warn-text small">{m.gpu_note}</p>}
                <GatedNotice model={m} onRecheck={load} />
                <p className="muted small">
                  {m.uploaded
                    ? t(`${decimal(String(m.disk_gb))} GB · vom Rechner hinzugefügt`, `${decimal(String(m.disk_gb))} GB · added from this computer`)
                    : m.local
                      ? t(`${decimal(String(m.size_gb))} GB · eigene Datei auf diesem PC`, `${decimal(String(m.size_gb))} GB · your own file on this PC`)
                        + (m.vram_gb ? ` · ~${decimal(String(m.vram_gb))} GB VRAM` : '')
                    : m.files.length === 1
                      ? t(`${decimal(String(m.size_gb))} GB Download · ~${decimal(String(m.vram_gb))} GB VRAM · 1 Datei`,
                        `${decimal(String(m.size_gb))} GB download · ~${decimal(String(m.vram_gb))} GB VRAM · 1 file`)
                      : t(`${decimal(String(m.size_gb))} GB Download · ~${decimal(String(m.vram_gb))} GB VRAM · ${m.files.length} Dateien`,
                        `${decimal(String(m.size_gb))} GB download · ~${decimal(String(m.vram_gb))} GB VRAM · ${m.files.length} files`)} ·{' '}
                  <span className={m.commercial_ok ? 'ok-text' : 'warn-text'} title={partsTitle(m)}>
                    {m.license}
                    {m.commercial_ok || (m.local && !m.based_on) ? '' : t(' · nicht kommerziell', ' · non-commercial')}
                  </span>
                </p>
                <PartLicenses model={m} />
              </div>

              <div className="model-actions">
                {dl ? (
                  <div className="dl">
                    <div className="progress">
                      <div className="bar" style={{ width: `${Math.round(dl.progress * 100)}%` }} />
                    </div>
                    <span className="muted small">
                      {dl.status === 'queued'
                        ? t('wartet auf den laufenden Download', 'waiting for the running download')
                        : `${Math.round(dl.progress * 100)} % · ${dl.stage}`}
                    </span>
                    <button
                      className="btn small ghost danger-text"
                      onClick={() => dls.cancel(m.id)}
                      title={t('Fertige Teile bleiben liegen; ein neuer Download setzt dort fort.',
                        'Finished parts stay; a new download resumes from there.')}
                    >
                      {t('Abbrechen', 'Cancel')}
                    </button>
                  </div>
                ) : m.installed ? (
                  <>
                    {!isActive && m.runnable && (
                      <button className="btn small" onClick={() => activate(m)}>
                        {t('Aktivieren', 'Activate')}
                      </button>
                    )}
                    {/* Eigene LoRAs (vom Rechner, aus der Suche): zu welchem Modell sie gehören, ist änderbar */}
                    {m.kind === 'lora' && m.custom && (
                      <button
                        className={assigning === m.id ? 'btn small' : 'btn small ghost'}
                        title={t('Zu welchem Modell die LoRA gehört, Name, Trigger-Wörter',
                          'Which model the LoRA belongs to, name, trigger words')}
                        onClick={() => setAssigning((a) => (a === m.id ? null : m.id))}
                      >
                        {t('Zuordnung', 'Assignment')}
                      </button>
                    )}
                    {/* Optionale Dateien (DFR, Stil-Referenz …) fehlen: nur diese nachladen (seit 0.5.10) */}
                    {m.files.some((f) => f.optional && !f.installed) && (
                      <button
                        className="btn small"
                        title={t(
                          `Lädt nur die fehlenden Zusatzdateien: ${extrasLabel(m)}. Gesperrte Repos brauchen vorher `
                            + 'die Freigabe auf Hugging Face.',
                          `Downloads only the missing extra files: ${extrasLabel(m)}. Gated repos need access on `
                            + 'Hugging Face first.',
                        )}
                        onClick={() => download(m)}
                      >
                        {t('Zusätze laden', 'Download extras')}
                      </button>
                    )}
                    {confirmDelete === m.id ? (
                      <span className="confirm">
                        <span className="muted small">
                          {m.local && !m.remote ? t('Aus der Liste nehmen? Die Datei bleibt.', 'Take off the list? The file stays.')
                            : t(`${decimal(String(m.disk_gb))} GB löschen?`, `Delete ${decimal(String(m.disk_gb))} GB?`)}
                        </span>
                        <button className="btn small danger" onClick={() => remove(m)}>
                          {t('Ja', 'Yes')}
                        </button>
                        <button className="btn small ghost" onClick={() => setConfirmDelete(null)}>
                          {t('Nein', 'No')}
                        </button>
                      </span>
                    ) : (
                      <button
                        className="btn small ghost danger-text"
                        onClick={() => setConfirmDelete(m.id)}
                        disabled={busyDelete === m.id}
                      >
                        {busyDelete === m.id ? t('löscht…', 'deleting…') : m.local && !m.remote ? t('Aus der Liste', 'Take off the list') : t('Löschen', 'Delete')}
                      </button>
                    )}
                  </>
                ) : !m.remote && (m.uploaded || (m.local && m.files.some((f) => f.repo === 'local' && !f.installed))) ? (
                  // Vom Rechner hinzugefügt, die Datei ist aber weg: neu hinzufügen statt herunterladen
                  <>
                    <span className="warn-text small">{t('Datei fehlt', 'File missing')}</span>
                    <button className="btn small ghost danger-text" onClick={() => remove(m)} disabled={busyDelete === m.id}>
                      {t('Entfernen', 'Remove')}
                    </button>
                  </>
                ) : m.partially_installed ? (
                  <>
                    {/* Fortsetzen lädt nur, was fehlt; fertige Dateien bleiben (vorher löschte der einzige Knopf sie) */}
                    <button
                      className="btn small primary"
                      title={t('Nur die fehlenden Dateien laden; fertige bleiben', 'Download only the missing files; finished ones stay')}
                      onClick={() => download(m)}
                    >
                      {t('Fortsetzen', 'Resume')}
                    </button>
                    <button
                      className="btn small ghost"
                      title={t(
                        'Unvollständigen Stand löschen und komplett neu laden',
                        'Delete the incomplete download and download everything again',
                      )}
                      onClick={() => download(m, true)}
                    >
                      {t('Neu laden', 'Download again')}
                    </button>
                  </>
                ) : (
                  <button className="btn small primary" onClick={() => download(m)}>
                    {m.remote && (m.local || m.uploaded) ? t('Auf den Server laden', 'Send to the server')
                      : m.local ? t('Fehlendes laden', 'Download what is missing') : t('Herunterladen', 'Download')}
                  </button>
                )}
                {/* Aus der Suche und nicht (mehr) geladen: der Eintrag darf auch ganz weg (seit 1.15.0) */}
                {!dl && !m.installed && m.custom && !m.uploaded && !m.local && (
                  <button className="btn small ghost danger-text" onClick={() => remove(m, true)} disabled={busyDelete === m.id}
                    title={t('Den Eintrag und unfertige Teile entfernen', 'Remove the entry and unfinished parts')}>
                    {t('Aus der Liste', 'Take off the list')}
                  </button>
                )}
                <button className="btn small ghost" onClick={() => toggle(m.id)}>
                  {open ? t('Weniger', 'Less') : t('Details', 'Details')}
                </button>
              </div>
            </div>

            {assigning === m.id && (
              <LoraAssign
                model={m}
                catalog={models}
                onCancel={() => setAssigning(null)}
                onSaved={(x) => {
                  setModels((list) => list.map((y) => (y.id === x.id ? x : y)))
                  setAssigning(null)
                  setError(null)
                  setMessage(t(`„${x.name}“ gehört jetzt zu ${LORA_BASE_LABEL[x.family] ?? x.family}.`,
                    `“${x.name}” now belongs to ${LORA_BASE_LABEL[x.family] ?? x.family}.`))
                }}
              />
            )}

            {open && (
              <div className="model-detail">
                {m.warning && !m.license_badge && <p className="warn-banner"><LinkText text={m.warning} /></p>}
                <p className="description">{m.description}</p>
                <div className="proscons">
                  {m.pros.length > 0 && <div>
                    <h4 className="pro">{t('Spricht dafür', 'Pros')}</h4>
                    <ul>
                      {m.pros.map((p) => (
                        <li key={p}>{p}</li>
                      ))}
                    </ul>
                  </div>}
                  <div>
                    <h4 className="con">{t('Spricht dagegen', 'Cons')}</h4>
                    <ul>
                      {m.cons.map((c) => (
                        <li key={c}>{c}</li>
                      ))}
                    </ul>
                  </div>
                </div>
                <details className="files">
                  <summary className="muted small">
                    {t(`Dateien (${m.files.length})`, `Files (${m.files.length})`)}
                  </summary>
                  <ul>
                    {m.files.map((f) => (
                      <li key={f.file} className="small">
                        <span className={f.installed ? 'ok-text' : 'muted'}>
                          {f.installed ? '✓' : '○'}
                        </span>{' '}
                        {f.repo === 'local' ? <code>{f.file}</code> : <>
                          {m.uploaded ? t('vom Rechner', 'from this computer') : <code>{f.repo}</code>} →{' '}
                          {f.target}/{f.file.split('/').pop()}
                        </>}
                        {f.size_gb ? ` (${decimal(String(f.size_gb))} GB)` : ''}
                      </li>
                    ))}
                  </ul>
                </details>
              </div>
            )}
          </article>
          </Fragment>
        )
      })}
    </div>
  )
}
