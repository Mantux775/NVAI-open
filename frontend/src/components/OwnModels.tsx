import { useRef, useState } from 'react'
import { api, KIND_LABEL, LORA_BASE_LABEL, type OwnFile, type OwnFiles } from '../api'
import { t } from '../i18n'
import { decimal } from '../studio/time'

/** Läuft die Oberfläche auf dem PC, auf dem auch NVAI-open rechnet? Nur dort kennt der Server die Ordner. */
export const onThisPc = () => ['127.0.0.1', 'localhost', '[::1]', '::1'].includes(window.location.hostname)

const errorText = (e: unknown) => (e instanceof Error ? e.message : String(e))
const size = (x: number) => (x < 0.1 ? `${Math.max(1, Math.round(x * 1000))} MB` : `${decimal(x.toFixed(1))} GB`)

/**
 * Eigene Modelle und LoRAs, die schon auf diesem PC liegen (seit 1.15.0, server own_models.py): Ordner oder Datei ansehen,
 * je Datei steht da, ob sie hier läuft und womit. Eingebunden wird nur ein Verweis, die Datei bleibt, wo sie ist.
 */
export function OwnModels({ onAdded, onShowModel }: {
  /** Ein Modell oder eine LoRA ist eingebunden: Liste neu laden; `load` = Text-Encoder oder VAE fehlen noch */
  onAdded: (ids: { model_id: string; load: boolean }[], message: string) => void
  onShowModel: (id: string) => void
}) {
  const [path, setPath] = useState('')
  const [found, setFound] = useState<OwnFiles | null>(null)
  const [busy, setBusy] = useState(false)
  const [adding, setAdding] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const turn = useRef(0)

  const look = async (where = path) => {
    const p = where.trim()
    if (!p) return
    const mine = ++turn.current
    setBusy(true)
    setError(null)
    try {
      const r = await api.lookOwnModels(p)
      if (mine === turn.current) setFound(r)
    } catch (e) {
      if (mine === turn.current) { setFound(null); setError(errorText(e)) }
    } finally {
      if (mine === turn.current) setBusy(false)
    }
  }

  const browse = async () => {
    setError(null)
    try {
      const r = await api.browseFolder(path.trim())
      if (r.path) { setPath(r.path); void look(r.path) }
    } catch (e) {
      setError(errorText(e))
    }
  }

  const add = async (files: OwnFile[]) => {
    setError(null)
    const done: { model_id: string; load: boolean }[] = []
    for (const f of files) {
      setAdding(f.path)
      try {
        const r = await api.addOwnModel(f.path)
        done.push({ model_id: r.model_id, load: !r.installed })
        setFound((x) => x && { ...x, files: x.files.map((y) => (y.path === f.path ? { ...y, added: r.model_id, ok: false } : y)) })
      } catch (e) {
        setError(`${f.name}: ${errorText(e)}`)
        break
      }
    }
    setAdding(null)
    if (done.length) {
      onAdded(done, done.length === 1
        ? t(`„${files[0].name}“ ist eingebunden.`, `“${files[0].name}” is linked.`)
        : t(`${done.length} Dateien sind eingebunden.`, `${done.length} files are linked.`))
    }
  }

  const usable = found?.files.filter((f) => f.ok) ?? []
  const linked = found?.files.filter((f) => f.added) ?? []
  const rest = found?.files.filter((f) => !f.ok && !f.added) ?? []
  const ready = usable.filter((f) => !f.missing_gb)
  const kind = (f: OwnFile) => (f.kind === 'lora' ? `LoRA · ${LORA_BASE_LABEL[f.family ?? ''] ?? f.family}`
    : f.kind ? KIND_LABEL[f.kind as keyof typeof KIND_LABEL] ?? f.kind : '')

  return (
    <section className="panel own-models">
      <h3>{t('Eigene Dateien von diesem PC', 'Your own files on this PC')}</h3>
      <p className="muted small">
        {t('Modelle und LoRAs, die schon hier liegen, etwa von ComfyUI. NVAI-open erkennt am Dateikopf, womit sie rechnen, und liest '
          + 'sie an ihrem Platz: Nichts wird kopiert, verschoben oder gelöscht.',
        'Models and LoRAs you already have here, for example from ComfyUI. NVAI-open recognizes from the file header what they run '
          + 'with and reads them where they are: nothing is copied, moved or deleted.')}
      </p>
      <form className="hf-form" onSubmit={(e) => { e.preventDefault(); void look() }}>
        <input
          type="text"
          spellCheck={false}
          aria-label={t('Ordner oder Datei', 'Folder or file')}
          placeholder={t('Ordner oder Datei, z. B. D:\\ComfyUI\\models', 'Folder or file, e.g. D:\\ComfyUI\\models')}
          value={path}
          onChange={(e) => setPath(e.target.value)}
        />
        <button type="button" className="btn" onClick={() => void browse()}>{t('Ordner wählen …', 'Choose folder …')}</button>
        <button className="btn primary" disabled={busy || !path.trim()}>{busy ? t('Liest …', 'Reading …') : t('Ansehen', 'Look')}</button>
      </form>
      {error && <div className="error">{error}</div>}
      {found && found.files.length === 0 && (
        <p className="muted">{t('Hier liegt keine Modelldatei (.safetensors).', 'There is no model file (.safetensors) here.')}</p>
      )}
      {found?.more && (
        <p className="warn-text small">{t('Sehr viele Dateien: Gezeigt sind die ersten 400. Wähle einen Unterordner für den Rest.',
          'Very many files: the first 400 are shown. Choose a subfolder for the rest.')}</p>
      )}
      {ready.length > 1 && (
        <div className="hf-file">
          <button className="btn small primary" disabled={adding !== null} onClick={() => void add(ready)}>
            {t(`Alle ${ready.length} einbinden`, `Link all ${ready.length}`)}
          </button>
        </div>
      )}
      {usable.map((f) => (
        <div key={f.path} className="hf-result own-file">
          <div className="hf-head">
            <strong title={f.path}>{f.name}</strong>
            <span className="muted small"> · {kind(f)} · {size(f.size_gb)}{f.second && ` · ${t('High- und Low-Noise', 'high and low noise')}`}</span>
          </div>
          <div className="hf-file">
            <span className="ok-text small">✓ {f.verdict}</span>
            <button className="btn small primary" disabled={adding !== null} onClick={() => void add([f])}>
              {adding === f.path ? t('Bindet ein …', 'Linking …')
                : f.missing_gb ? t('Einbinden und Fehlendes laden', 'Link and download what is missing') : t('Einbinden', 'Link')}
            </button>
          </div>
        </div>
      ))}
      {linked.map((f) => (
        <div key={f.path} className="hf-file own-linked">
          <span className="ok-text small">✓ {t('Dabei:', 'Included:')}</span>
          <strong title={f.path}>{f.name}</strong>
          <button className="btn small ghost" onClick={() => onShowModel(f.added)}>{t('Zeigen', 'Show')}</button>
        </div>
      ))}
      {rest.length > 0 && (
        <details className="hf-bad" open={usable.length === 0 && linked.length === 0 && rest.length <= 4}>
          <summary className="muted small">{t(`Läuft hier nicht (${rest.length})`, `Doesn't run here (${rest.length})`)}</summary>
          {rest.map((f) => (
            <div key={f.path} className="hf-file">
              <strong title={f.path}>{f.name}</strong>
              <span className="muted small">{size(f.size_gb)} · {f.verdict}</span>
            </div>
          ))}
        </details>
      )}
    </section>
  )
}
