import { useEffect, useState } from 'react'
import { api, type AttentionState } from '../api'
import { t } from '../i18n'
import { useGpusChanged } from './GpuPicker'

/**
 * Schalter für INT8-Attention unten im Klappmenü der Speicher-Anzeige (seit 1.6.0; Nutzer 5.12.2026: „baue "RDNA 4"
 * schalter in das "Vram" klappmenü unten ein, es soll nur dann erscheinen wenn es unterstuzt wird“, zum Bild-Schalter
 * „ja als schalter anbieten“). Jeder Schalter erscheint nur, wo die Karte ihn kann.
 */
export function AttentionSwitches({ onChanged }: { onChanged: () => void }) {
  const [state, setState] = useState<AttentionState | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useGpusChanged(() => { api.attention().then(setState).catch(() => {}) })
  useEffect(() => {
    let live = true
    api.attention().then((s) => { if (live) setState(s) }).catch(() => { /* ohne Server: keine Schalter */ })
    return () => { live = false }
  }, [])

  const set = async (body: { radeon?: boolean; images?: boolean; headroom?: boolean }) => {
    setBusy(true)
    setError(null)
    try {
      setState(await api.setAttention(body))
      onChanged()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  const headroom = state?.headroom
  if (!state || (!state.radeon.supported && !state.images.supported && !headroom?.supported)) return null
  return (
    <>
      <div className="gpu-pop-sep" />
      {headroom?.supported && (
        // Speicherreserve (1.9.5): seit 1.10.0 unnötig, deshalb nur noch zum Ausschalten (attention.headroom_supported)
        <label className="gpu-pop-switch">
          <input type="checkbox" checked={headroom.on} disabled={busy} onChange={(e) => set({ headroom: e.target.checked })} />
          <span>
            <b>{t(`Speicherreserve ${headroom.gb} GB`, `Memory headroom ${headroom.gb} GB`)}</b>
            <span className="muted small">
              {t('Seit 1.10.0 nicht mehr nötig: LTX-2.5 kommt in 1080p mit deutlich weniger Grafikspeicher aus (16 GB, 5 s mit DFR: 262 s ohne, 271 s mit Reserve). Bilder mit Qwen-Image rechnen mit ihr rund 9 % langsamer, also besser ausschalten.',
                'No longer needed since 1.10.0: LTX-2.5 gets by with far less graphics memory at 1080p (16 GB, 5 s with DFR: 262 s without, 271 s with headroom). Qwen-Image pictures are about 9 % slower with it, so better switch it off.')}
            </span>
            {headroom.pending && (
              <span className="muted small">
                {t('Gilt ab dem nächsten Auftrag (ComfyUI startet dafür neu, ein laufender rechnet zu Ende).',
                  'Applies from the next job (ComfyUI restarts for it; a running job finishes first).')}
              </span>
            )}
          </span>
        </label>
      )}
      {state.radeon.supported && (
        <label className="gpu-pop-switch">
          <input type="checkbox" checked={state.radeon.on} disabled={busy} onChange={(e) => set({ radeon: e.target.checked })} />
          <span>
            <b>{t(`INT8-Attention · ${state.radeon.label}`, `INT8 attention · ${state.radeon.label}`)}</b>
            <span className="muted small">
              {t('Experimentell: LTX-2.5 und Wan 2.2 rechnen die Attention in INT8 wie auf NVIDIA (dort 1,3- bis 1,85-mal so schnell). Auf einer RX 9060 XT liefen beide damit durch, den Gewinn hat auf Radeons noch niemand gemessen; bei Fehlern wieder aus.',
                'Experimental: LTX-2.5 and Wan 2.2 compute their attention in INT8 as on NVIDIA (1.3 to 1.85 times as fast there). On an RX 9060 XT both ran through with it, the gain has not been measured on Radeons yet; switch it off again if errors appear.')}
            </span>
          </span>
        </label>
      )}
      {state.images.supported && (
        <label className="gpu-pop-switch">
          <input type="checkbox" checked={state.images.on} disabled={busy} onChange={(e) => set({ images: e.target.checked })} />
          <span>
            <b>{t('INT8-Attention auch für Bilder', 'INT8 attention for images too')}</b>
            <span className="muted small">
              {t('Qwen-Image, FLUX 3 und Krea 2 rechnen 7 bis 21 % schneller (gemessen auf einer RTX 5060 Ti). Bei gleichem Seed entsteht ein anderes Bild.',
                'Qwen-Image, FLUX 3 and Krea 2 compute 7 to 21 % faster (measured on an RTX 5060 Ti). The same seed gives a different picture.')}
            </span>
          </span>
        </label>
      )}
      {error && <div className="warn-text small">{error}</div>}
    </>
  )
}
