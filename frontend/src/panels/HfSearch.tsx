import { useMemo, useRef, useState } from 'react'
import { api, LORA_BASE_LABEL, type HfCheck, type HfPartKind, type HfResult, type ModelInfo } from '../api'
import { locale, t } from '../i18n'
import { decimal } from '../studio/time'

interface Props {
  /** Der Katalog -- passende Modelle stehen über den Treffern von Hugging Face. */
  catalog: ModelInfo[]
  /** Ein Katalogmodell in der Liste aufklappen und hinscrollen. */
  onShowModel: (id: string) => void
  /** Nach dem Start eines Downloads: Modellliste neu laden. */
  onQueued: (message: string) => void
}

const PART_LABEL: Record<HfPartKind, () => string> = {
  diffusion: () => t('Diffusionsmodell', 'diffusion model'),
  text_encoder: () => t('Text-Encoder', 'text encoder'),
  vae: () => 'VAE',
  lora: () => 'LoRA',
  controlnet: () => 'ControlNet',
  upscaler: () => t('Hochskalierer', 'upscaler'),
}
/** So viele Dateien prüft die Suche zugleich; der Browser hält je Server höchstens sechs Verbindungen offen. */
const PARALLEL = 4
const LIMIT = { model: 50, lora: 30 }

type Check = HfCheck | 'checking'
const keyOf = (repo: string, file: string) => `${repo}/${file}`
/** LoRAs unter den Modelltreffern stehen nicht in der Liste (sie haben ihre eigene Suche), außer es ist nach genau diesem Repo gefragt. */
const aside = (r: HfResult, all: number, lora: boolean) => !lora && r.kind === 'lora' && all > 1
export const gb = (x: number | null | undefined) => (x === null || x === undefined ? '?' : decimal(String(x)))

/** Katalogmodelle, deren Name, ID oder Familie alle Wörter der Suche enthält. Versionsnummern
 *  ("2.1") zählen nur zur Reihenfolge, damit "qwen 2.1" die vorhandenen Qwen-Modelle zeigt. */
function catalogHits(catalog: ModelInfo[], query: string): ModelInfo[] {
  const words = query.toLowerCase().split(/[\s_-]+/).filter(Boolean)
  const names = words.filter((w) => /[a-z]/.test(w))
  if (!names.length) return []
  const text = (m: ModelInfo) => `${m.name} ${m.id} ${m.family}`.toLowerCase().replace(/[\s_-]+/g, ' ')
  const score = (m: ModelInfo) => words.filter((w) => text(m).includes(w)).length
  return catalog
    .filter((m) => m.kind !== 'controlnet' && !m.custom && names.every((w) => text(m).includes(w)))
    .sort((a, b) => score(b) - score(a))
    .slice(0, 6)
}

/**
 * Modelle und LoRAs auf Hugging Face suchen (seit 1.15.0 neu): Der Server liest von jedem Treffer nur den Dateikopf, die
 * Suche prüft die passendste Datei je Repo von selbst und stellt nach vorn, was hier läuft. Ein Diffusionsmodell rechnet mit
 * Text-Encoder, VAE und Ablauf des Katalogmodells mit demselben Aufbau (server own_models.judge); was nicht läuft, steht
 * darunter mit dem Grund.
 */
export function HfSearch({ catalog, onShowModel, onQueued }: Props) {
  const [query, setQuery] = useState('')
  const [searched, setSearched] = useState('')
  const [results, setResults] = useState<HfResult[] | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [checks, setChecks] = useState<Record<string, Check>>({})
  const [queued, setQueued] = useState<Set<string>>(new Set())
  // LoRAs: eigene Suche (HF-Filter "lora"), die Prüfung ordnet jede Datei einem Modell zu.
  const [loraMode, setLoraMode] = useState(false)
  const turn = useRef(0) // nur die neueste Suche schreibt ihre Prüfungen in die Liste

  const check = async (repo: string, file: string, mine = turn.current) => {
    const key = keyOf(repo, file)
    setChecks((c) => ({ ...c, [key]: 'checking' }))
    try {
      const result = await api.inspectHf(repo, file)
      if (mine === turn.current) setChecks((c) => ({ ...c, [key]: result }))
    } catch (e) {
      if (mine !== turn.current) return
      setError(e instanceof Error ? e.message : String(e))
      setChecks((c) => {
        const next = { ...c }
        delete next[key]
        return next
      })
    }
  }

  const search = async (lora = loraMode) => {
    const q = query.trim()
    if (!q) return
    const mine = ++turn.current
    setBusy(true)
    setError(null)
    try {
      const list = await api.searchHf(q, lora ? LIMIT.lora : LIMIT.model, lora ? 'lora' : undefined)
      if (mine !== turn.current) return
      setResults(list)
      setSearched(q)
      setChecks({})
      const todo = list.filter((r) => r.check && !aside(r, list.length, lora))
      let next = 0
      const work = async () => {
        while (next < todo.length && mine === turn.current) {
          const r = todo[next++]
          await check(r.repo, r.check, mine)
        }
      }
      void Promise.all(Array.from({ length: PARALLEL }, work))
    } catch (e) {
      if (mine === turn.current) setError(e instanceof Error ? e.message : String(e))
    } finally {
      if (mine === turn.current) setBusy(false)
    }
  }

  const switchMode = (lora: boolean) => {
    setLoraMode(lora)
    setResults(null)
    turn.current++
    if (query.trim()) void search(lora)
  }

  const download = async (c: HfCheck, license: string) => {
    const key = keyOf(c.repo, c.file)
    setQueued((s) => new Set(s).add(key))
    try {
      await api.downloadChecked(c, license)
      const name = c.file.split('/').pop()
      const size = gb((c.size_gb ?? 0) + (c.missing_gb ?? 0) || null)
      onQueued(t(`${name} wird geladen (rund ${size} GB) und erscheint in der Liste.`,
        `${name} is downloading (about ${size} GB) and will appear in the list.`))
    } catch (e) {
      setQueued((s) => {
        const next = new Set(s)
        next.delete(key)
        return next
      })
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  const inCatalog = useMemo(() => (searched ? catalogHits(catalog, searched) : []), [catalog, searched])
  const stateOf = (r: HfResult): Check | undefined => (r.check ? checks[keyOf(r.repo, r.check)] : undefined)
  const runs = (r: HfResult) => {
    const c = stateOf(r)
    return r.catalog.length > 0 || (r.check !== '' && (c === undefined || c === 'checking' || c.ok))
  }
  const listed = results?.filter((r) => !aside(r, results.length, loraMode)) ?? []
  const loras = (results?.length ?? 0) - listed.length
  const good = listed.filter(runs)
  const bad = listed.filter((r) => !runs(r))
  const open = listed.filter((r) => stateOf(r) === 'checking' || (r.check && stateOf(r) === undefined)).length

  const fileRow = (r: HfResult, file: string, label?: string) => {
    const c = checks[keyOf(r.repo, file)]
    const name = file.split('/').pop()
    return (
      <div key={file} className="hf-file">
        {label && <span className="badge">{label}</span>}
        <code title={file}>{name}</code>
        {c === undefined && (
          <button className="btn small" onClick={() => check(r.repo, file)}>{t('Prüfen', 'Check')}</button>
        )}
        {c === 'checking' && <span className="muted small">{t('prüft …', 'checking …')}</span>}
        {c && c !== 'checking' && (
          <>
            <span className={c.ok ? 'ok-text small' : 'muted small'}>
              {c.ok ? '✓ ' : ''}{c.verdict}
              {c.kind === 'lora' && c.trigger && ` ${t('Trigger', 'Trigger')}: ${c.trigger}`}
            </span>
            {c.ok && (
              <button className="btn small primary" disabled={queued.has(keyOf(r.repo, file))} onClick={() => download(c, r.license)}>
                {queued.has(keyOf(r.repo, file)) ? t('Wird geladen', 'Downloading')
                  : t(`Herunterladen (${gb(c.size_gb)} GB)`, `Download (${gb(c.size_gb)} GB)`)}
              </button>
            )}
          </>
        )}
      </div>
    )
  }

  const head = (r: HfResult) => (
    <div className="hf-head">
      <a href={`https://huggingface.co/${r.repo}`} target="_blank" rel="noreferrer">{r.repo}</a>
      <span className="muted small">
        {' '}· {r.downloads.toLocaleString(locale())} {t('Downloads', 'downloads')} · {r.likes} ♥
        {r.license && ` · ${r.license}`}
        {r.base_model && r.base_model !== r.repo && ` · ${t('basiert auf', 'based on')} ${r.base_model}`}
      </span>
      {r.gated && <span className="badge warn">{t('Lizenz bestätigen', 'Accept license')}</span>}
    </div>
  )

  const card = (r: HfResult) => {
    const others = [
      ...r.files.filter((f) => f !== r.check).map((f) => ({ file: f, label: undefined as string | undefined })),
      ...r.parts.filter((p) => p.file !== r.check && (p.kind === 'diffusion' || p.kind === 'lora'))
        .map((p) => ({ file: p.file, label: PART_LABEL[p.kind]() })),
    ]
    return (
      <div key={r.repo} className="hf-result">
        {head(r)}
        {r.catalog.length > 0 && (
          <div className="hf-file">
            <span className="ok-text small">✓ {t('Im Katalog, eingestellt und getestet:', 'In the catalog, set up and tested:')}</span>
            {r.catalog.map((c) => (
              <button key={c.id} className="btn small" onClick={() => onShowModel(c.id)}>{c.name}</button>
            ))}
          </div>
        )}
        {loraMode && r.trigger && <p className="muted small">{t('Trigger', 'Trigger')}: <code>{r.trigger}</code></p>}
        {r.check && fileRow(r, r.check)}
        {others.length > 0 && (
          <details className="hf-more">
            <summary className="muted small">
              {others.length === 1 ? t('1 weitere Datei', '1 more file') : t(`${others.length} weitere Dateien`, `${others.length} more files`)}
            </summary>
            {others.map((o) => fileRow(r, o.file, o.label))}
          </details>
        )}
      </div>
    )
  }

  const reason = (r: HfResult) => {
    const c = stateOf(r)
    return c && c !== 'checking' ? c.verdict : r.note || t('Keine Modelldatei erkannt.', 'No model file recognized.')
  }

  return (
    <section className="panel hf-search">
      <div className="row-between">
        <h3>{t('Auf Hugging Face suchen', 'Search Hugging Face')}</h3>
        <div className="seg">
          <button className={loraMode ? 'btn small ghost' : 'btn small'} onClick={() => switchMode(false)}>{t('Modelle', 'Models')}</button>
          <button className={loraMode ? 'btn small' : 'btn small ghost'} onClick={() => switchMode(true)}>LoRAs</button>
        </div>
      </div>
      <p className="muted small">
        {loraMode
          ? t(`NVAI-open liest nur den Dateikopf und sagt, zu welchem Modell eine LoRA passt (${Object.values(LORA_BASE_LABEL).slice(0, 3).join(', ')}, `
            + 'FLUX 3, Krea 2, MOSS-Image, Wan, LTX …). Beim Generieren steht sie dann unter diesem Modell.',
          `NVAI-open only reads the file header and says which model a LoRA fits (${Object.values(LORA_BASE_LABEL).slice(0, 3).join(', ')}, `
            + 'FLUX 3, Krea 2, MOSS-Image, Wan, LTX …). When generating, it shows up under that model.')
          : t('NVAI-open liest vor dem Laden nur den Dateikopf und sagt, was hier läuft: Feinabstimmungen von Qwen-Image, FLUX 3, '
            + 'Krea 2, MOSS-Image, Z-Image, Chroma, Wan und LTX-2.5 (Text-Encoder, VAE und Einstellungen kommen vom Katalogmodell), '
            + 'dazu ganze SDXL- und SD-1.5-Checkpoints. Die Lizenz steht im Repo.',
          'Before downloading, NVAI-open only reads the file header and says what runs here: fine-tunes of Qwen-Image, FLUX 3, '
            + 'Krea 2, MOSS-Image, Z-Image, Chroma, Wan and LTX-2.5 (text encoder, VAE and settings come from the catalog model), '
            + 'and complete SDXL and SD 1.5 checkpoints. The license is stated in the repo.')}
      </p>
      <form className="hf-form" onSubmit={(e) => { e.preventDefault(); void search() }}>
        <input
          type="search"
          placeholder={loraMode
            ? t('z. B. krea 2 realism, wan 2.2 camera oder eine Adresse', 'e.g. krea 2 realism, wan 2.2 camera or an address')
            : t('Name, besitzer/repo oder Adresse von huggingface.co', 'Name, owner/repo or an address on huggingface.co')}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <button className="btn primary" disabled={busy || !query.trim()}>
          {busy ? t('Sucht …', 'Searching …') : t('Suchen', 'Search')}
        </button>
      </form>
      {error && <div className="error">{error}</div>}

      {!loraMode && inCatalog.length > 0 && (
        <div className="hf-catalog">
          <div className="muted small">{t('Schon im Katalog:', 'Already in the catalog:')}</div>
          {inCatalog.map((m) => (
            <div key={m.id} className="hf-file">
              <strong>{m.name}</strong>
              <span className="muted small">
                {gb(m.size_gb)} GB · {m.license}
                {m.installed && ` · ${t('installiert', 'installed')}`}
              </span>
              <button className="btn small" onClick={() => onShowModel(m.id)}>{t('Zeigen', 'Show')}</button>
            </div>
          ))}
        </div>
      )}

      {results && (
        <p className="muted small hf-count" aria-live="polite">
          {listed.length === 0 ? t('Keine Modelle gefunden.', 'No models found.')
            : open > 0 ? t(`${listed.length} Treffer, prüft noch ${open} …`, `${listed.length} results, still checking ${open} …`)
              : good.length === 0 ? t(`${listed.length} Treffer, davon läuft hier keiner.`, `${listed.length} results, none of them runs here.`)
                : t(`${good.length} von ${listed.length} Treffern laufen hier.`, `${good.length} of ${listed.length} results run here.`)}
          {loras > 0 && <>{' '}<button type="button" className="link-btn" onClick={() => switchMode(true)}>
            {loras === 1 ? t('Dazu 1 LoRA', 'And 1 LoRA') : t(`Dazu ${loras} LoRAs`, `And ${loras} LoRAs`)}
          </button></>}
        </p>
      )}
      {good.map(card)}
      {bad.length > 0 && (
        <details className="hf-bad" open={good.length === 0 && open === 0 && bad.length <= 3}>
          <summary className="muted small">{t(`Läuft hier nicht (${bad.length})`, `Doesn't run here (${bad.length})`)}</summary>
          {bad.map((r) => (
            <div key={r.repo} className="hf-result">
              {head(r)}
              <p className="muted small">{reason(r)}</p>
              {r.parts.filter((p) => p.file !== r.check && (p.kind === 'diffusion' || p.kind === 'lora')).length + r.files.filter((f) => f !== r.check).length > 0 && (
                <details className="hf-more">
                  <summary className="muted small">{t('Andere Dateien prüfen', 'Check other files')}</summary>
                  {[...r.files, ...r.parts.filter((p) => p.kind === 'diffusion' || p.kind === 'lora').map((p) => p.file)]
                    .filter((f) => f !== r.check).map((f) => fileRow(r, f))}
                </details>
              )}
            </div>
          ))}
        </details>
      )}
    </section>
  )
}
