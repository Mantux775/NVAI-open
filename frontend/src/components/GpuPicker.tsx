// „Auf welcher Karte rechnen?“ (seit 1.9.15; Nutzer 22.12.2026: „und bei multi gpu soll ich auch auswählen können auf
// welchem“): alle eigenen Karten im Rechner, auch von verschiedenen Herstellern (GeForce und Arc). Passt die Einrichtung
// schon, wechselt ein Klick sofort; sonst lädt das Setup erst PyTorch oder die Vulkan-Engines für diese Karte
// (card_change.py). Mit nur einer Karte erscheint nichts.
import { Fragment, useEffect, useRef, useState } from 'react'
import { api, type GpuChoice, type GpuInfo } from '../api'
import { decimal, t } from '../i18n'

/** „Intel(R) Arc(TM) Pro B70 Graphics“ → „Intel Arc Pro B70“ */
export const cardName = (name: string) =>
  name.replace(/\((?:R|TM)\)/gi, '').replace(/ Graphics$/i, '').replace(/^(?:NVIDIA|AMD) /i, '').replace(/\s+/g, ' ').trim()

/** „RTX 4060“, „RX 9060 XT“; bei zwei gleichen Karten mit Nummer */
export const shortCard = (gpu: { index: number; name: string }, all: { index: number; name: string }[] = []) => {
  const kurz = (n: string) => cardName(n).replace(/^(?:GeForce|Radeon) /i, '')
  return kurz(gpu.name) + (all.some((g) => g.index !== gpu.index && kurz(g.name) === kurz(gpu.name)) ? ` (GPU ${gpu.index})` : '')
}

/** Rechnet NVAI-open auf einer anderen Karte, gelten andere Modelle, Zeiten und Rechenwege: Anzeigen laden dann neu
 *  (das Ereignis kommt aus api.setGpus) */
export function useGpusChanged(fn: () => void) {
  const ref = useRef(fn)
  ref.current = fn
  useEffect(() => {
    const on = () => ref.current()
    window.addEventListener('nvai-gpus', on)
    return () => window.removeEventListener('nvai-gpus', on)
  }, [])
}

/** Klappmenüs der Speicher-Anzeige: höchstens bis zum unteren Fensterrand, der Rest rollt. Sie hängen am rechten Rand ihrer Anzeige;
 *  steht die in einem schmalen Fenster am Zeilenanfang (drei Karten), rücken sie nach rechts, statt links hinauszuragen. */
export const popPlace = (chip: HTMLElement | null) => {
  const r = chip?.getBoundingClientRect()
  const width = Math.min(350, window.innerWidth - 16)
  const out = r ? 8 - (r.right - width) : 0
  return { maxHeight: window.innerHeight - (r?.bottom ?? 60) - 18, width, right: out > 0 ? -out : 0 }
}

const COMPUTE: Record<GpuChoice['compute'], string> = {
  cuda: 'CUDA',
  rocm: t('ROCm, experimentell', 'ROCm, experimental'),
  vulkan: t('Vulkan, experimentell, weniger Modelle', 'Vulkan, experimental, fewer models'),
}

export function GpuPicker({ onSwitching, only, without, note }: {
  onSwitching: () => void
  /** nur diese Karte: „Auf dieser Karte rechnen“ im Menü ihrer Anzeige (seit 1.17.0), note sagt, was das heißt */
  only?: GpuInfo
  note?: string
  /** nur Karten, die keine eigene Anzeige haben */
  without?: GpuInfo[]
}) {
  const [all, setCards] = useState<GpuChoice[]>([])
  // Karte, für die NVAI-open erst umgestellt werden muss: Rückfrage offen
  const [ask, setAsk] = useState<string | null>(null)
  const [going, setGoing] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const load = () => { api.gpus().then((r) => setCards(r.cards ?? [])).catch(() => { /* älterer Server */ }) }
  useEffect(load, [])
  useGpusChanged(load)
  const cards = all.filter((c) => only ? c.vendor === only.vendor && c.index === only.index
    : !without?.some((g) => g.vendor === c.vendor && g.index === c.index))
  if (all.length < 2 || !cards.length) return null

  const run = async (work: () => Promise<unknown>) => {
    setBusy(true)
    setError(null)
    try {
      await work()
      setAsk(null)
      setCards((await api.gpus()).cards ?? [])  // erst dann wieder klickbar, mit dem neuen Stand
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="gpu-picker">
      {!only && <div className="engine-head">{without ? t('Andere Karte rechnen lassen', 'Let another card compute') : t('Auf welcher Karte rechnen?', 'Which card should compute?')}</div>}
      <div className="gpu-role-list">
        {cards.map((c) => {
          const key = `${c.vendor}-${c.index}`
          const on = c.active && c.ready
          const gb = c.download_gb ?? 0
          return (
            <Fragment key={key}>
              <button type="button" className={on ? 'gpu-role on' : 'gpu-role'} disabled={on || busy} aria-pressed={c.active}
                aria-expanded={c.ready ? undefined : ask === key} title={c.name}
                onClick={() => {
                  if (!c.ready) return setAsk(ask === key ? null : key)
                  setGoing(key)
                  run(() => api.setGpus({ vendor: c.vendor, index: c.index })).finally(() => setGoing(null))
                }}>
                <span className="gpu-role-mark" aria-hidden>{on ? '✓' : ''}</span>
                <span className="gpu-role-text">
                  <strong>{only ? t('Auf dieser Karte rechnen', 'Compute on this card') : cardName(c.name)}</strong>
                  <span className="small">
                    {only && note && c.ready ? note : [c.vram_gb ? `${Math.round(c.vram_gb)} GB` : '', COMPUTE[c.compute],
                      c.active && !c.ready ? t('gewählt, noch nicht eingerichtet', 'chosen, not set up yet') : ''].filter(Boolean).join(' · ')}
                  </span>
                </span>
                <span className="gpu-role-state">
                  {on ? t('rechnet hier', 'computes here') : going === key ? t('wechselt …', 'switching …')
                    : c.ready ? t('wechseln', 'switch') : t('umstellen …', 'set up …')}
                </span>
              </button>
              {ask === key && !c.ready && (
                <div className="gpu-pick-ask small">
                  <span>
                    {c.by_hand ?? t(`NVAI-open beendet sich, lädt rund ${decimal(gb)} GB für diese Karte und startet neu. Projekte, Modelle und Bilder bleiben.`,
                      `NVAI-open closes, downloads about ${decimal(gb)} GB for this card and starts again. Projects, models and images stay.`)}
                    {c.compute !== 'cuda' && all.some((x) => x.compute === 'cuda')
                      && ` ${t('3D und LoRA-Training gehen nur auf der NVIDIA-Karte.', '3D and LoRA training only work on the NVIDIA card.')}`}
                  </span>
                  <span className="card-change-actions">
                    {!c.by_hand && (
                      <button type="button" className="btn small primary" disabled={busy}
                        onClick={() => run(async () => { await api.setupRuntime({ vendor: c.vendor, index: c.index }); onSwitching() })}>
                        {t('Jetzt umstellen', 'Switch now')}
                      </button>
                    )}
                    <button type="button" className="btn small" disabled={busy} onClick={() => setAsk(null)}>
                      {c.by_hand ? t('Schließen', 'Close') : t('Abbrechen', 'Cancel')}
                    </button>
                  </span>
                </div>
              )}
            </Fragment>
          )
        })}
      </div>
      {error && <span className="error small">{error}</span>}
    </div>
  )
}
