// Rechenweg für Bilder und Videos (seit 0.5.35; Nutzer 22.11.2026: „ich soll unter Models Your hardware zwischen cuda
// und vulkan mit stabledifusion.cpp umstellen können … mit dem tip welches ist am besten für welches und auto als auswahl
// in dropdown“, „genau so beim anklicken auf die ram anzeige (wie beim multigpu)“, „bei nicht kompaktiblen gpus gibt es
// dann nur kompaktible optionen zur auswahl“). Der Server (engine.py) bietet nur an, was auf der Karte läuft, und lädt
// das Programm von stable-diffusion.cpp beim ersten Wechsel. Seit 0.5.38 (Nutzer 24.11.2026: „bau ROCm für RX 5000 und
// 6000 so ein. keine zluda.“) auf RX 5000 und RX 6500/6400 zusätzlich „ComfyUI (ROCm, experimentell)“ neben Vulkan.
import { useCallback, useEffect, useState } from 'react'
import { api, type EngineId, type EngineState, type MinimaxEngine, type MinimaxEngineState, type SdcppBackend,
  type VulkanVram } from '../api'
import { t } from '../i18n'
import { useGpusChanged } from './GpuPicker'
import { NumSlider } from './NumSlider'
import { decimal } from '../studio/time'

type BackendChoice = 'auto' | SdcppBackend

/** Gemessen auf der RTX 5060 Ti 16 GB, Sekunden je Auftrag samt Laden (notizen/gpu.md, „Rechenweg“) */
export const ENGINE_MEASURED = {
  sdxl: { comfyui: 15, cuda: 23, vulkan: 24 },
  wan: { comfyui: 125, cuda: 168, vulkan: 182 },
}

/** Zustand vom Server; während das Programm lädt, alle 1,5 s neu */
export function useEngine(): [EngineState | null, (s: EngineState) => void] {
  const [st, setSt] = useState<EngineState | null>(null)
  const load = useCallback(() => {
    api.engine().then(setSt).catch(() => { /* älterer Server ohne /api/engine */ })
  }, [])
  useEffect(load, [load])
  useGpusChanged(load)
  useEffect(() => {  // an anderer Stelle geändert (api.setEngine)
    const on = (e: Event) => setSt((e as CustomEvent<EngineState>).detail)
    window.addEventListener('nvai-engine', on)
    return () => window.removeEventListener('nvai-engine', on)
  }, [])
  const loading = !!st?.install && !st.install.error
  useEffect(() => {
    if (!loading) return
    const id = window.setInterval(load, 1500)
    return () => window.clearInterval(id)
  }, [loading, load])
  return [st, setSt]
}

function engineLabel(id: EngineId, st: EngineState): string {
  if (id === 'auto') return t('Auto (empfohlen)', 'Auto (recommended)')
  if (id === 'comfyui') {
    if (st.rocm_optional) return t('ComfyUI (ROCm, experimentell)', 'ComfyUI (ROCm, experimental)')
    return st.vendor === 'amd' ? 'ComfyUI (ROCm)' : 'ComfyUI (CUDA)'
  }
  // Womit sd.cpp rechnet (Nutzer 25.11.2026: „es sollte auch (Vulkan) stehen“): der gewählte sd.cpp-Modus, bei Auto
  // CUDA auf NVIDIA, sonst Vulkan, wie engine.effective auf dem Server
  const ids = st.backends.map((b) => b.id)
  const chosen = ids.includes(st.sdcpp_backend) ? st.sdcpp_backend : 'auto'
  const backend = chosen !== 'auto' ? chosen : ids.includes('cuda') ? 'cuda' : 'vulkan'
  return `stable-diffusion.cpp (${backend === 'cuda' ? 'CUDA' : 'Vulkan'})`
}

function backendLabel(b: EngineState['backends'][number]): string {
  const name = b.id === 'auto' ? 'Auto' : b.id === 'cuda' ? 'CUDA' : 'Vulkan'
  if (b.id === 'auto' || b.installed) return name
  return t(`${name} · lädt ${b.download_mb} MB`, `${name} · downloads ${b.download_mb} MB`)
}

const sec = (s: number) => `${Math.round(s)} s`

function measuredLine(): string {
  const m = ENGINE_MEASURED
  if (!m.sdxl.comfyui) return ''
  return t(
    ` Gemessen auf einer RTX 5060 Ti: SDXL 1024² mit ComfyUI ${sec(m.sdxl.comfyui)}, sd.cpp CUDA ${sec(m.sdxl.cuda)}, Vulkan ${sec(m.sdxl.vulkan)}; Wan 1.3B 2 s Video ${sec(m.wan.comfyui)}, ${sec(m.wan.cuda)} und ${sec(m.wan.vulkan)}.`,
    ` Measured on an RTX 5060 Ti: SDXL 1024² with ComfyUI ${sec(m.sdxl.comfyui)}, sd.cpp CUDA ${sec(m.sdxl.cuda)}, Vulkan ${sec(m.sdxl.vulkan)}; Wan 1.3B 2 s of video ${sec(m.wan.comfyui)}, ${sec(m.wan.cuda)} and ${sec(m.wan.vulkan)}.`,
  )
}

/** RX 5000, RX 6500/6400 (seit 0.5.38): ROCm ist eingerichtet, Auto bleibt Vulkan, bis ROCm dort gemessen ist */
function optionalTip(id: EngineId, st: EngineState): string {
  const vulkan = st.engines.includes('sdcpp')
  if (id === 'comfyui') {
    return t('ComfyUI rechnet alles mit AMDs ROCm auf der Karte: alle Modelle, die in den Grafikspeicher passen, außer 3D und Kandinsky 6 (nur NVIDIA). Experimentell: AMDs Pakete für diese Karte sind neu und hier ungemessen, auf der RX 5000 berichten Nutzer anderer Programme von schwacher Leistung. Läuft etwas nicht, zurück auf Auto und bitte über „Problem melden“ berichten. Beim Wechsel startet ComfyUI neu.',
      'ComfyUI computes everything with AMD\'s ROCm on the card: every model that fits into the graphics memory, except 3D and Kandinsky 6 (NVIDIA only). Experimental: AMD\'s packages for this card are new and unmeasured here; on the RX 5000, users of other programs report weak performance. If something does not work, go back to Auto and please tell us via "Report a problem". ComfyUI restarts when you switch.')
  }
  if (id === 'auto' && !vulkan) {
    return t('Vulkan sieht diese Karte nicht: ComfyUI rechnet über ROCm (experimentell).',
      'Vulkan does not see this card: ComfyUI computes through ROCm (experimental).')
  }
  const vk = t('Bilder (FLUX.2 Klein 4B, Z-Image Turbo, FLUX 3, SDXL) und Videos (LTX-2.5, Wan 2.2 TI2V 5B, Wan 2.1 1.3B) über stable-diffusion.cpp mit Vulkan, Ton und Stimme über audio.cpp, alles andere auf dem Prozessor.',
    'Images (FLUX.2 Klein 4B, Z-Image Turbo, FLUX 3, SDXL) and videos (LTX-2.5, Wan 2.2 TI2V 5B, Wan 2.1 1.3B) through stable-diffusion.cpp with Vulkan, sound and voice through audio.cpp, everything else on the processor.')
  if (id === 'sdcpp') return t('Wie Auto: ', 'Same as Auto: ') + vk
  return vk + ' ' + t('Die Vorgabe, bis ROCm auf dieser Karte gemessen ist.', 'The default until ROCm is measured on this card.')
}

function engineTip(id: EngineId, st: EngineState): string {
  if (st.rocm_optional) return optionalTip(id, st)
  if (id === 'auto') {
    return st.cpu_mode
      ? t('Bilder (FLUX.2 Klein 4B, Z-Image Turbo, FLUX 3, SDXL) und Videos (LTX-2.5, Wan 2.2 TI2V 5B, Wan 2.1 1.3B) über stable-diffusion.cpp mit Vulkan, Ton und Stimme über audio.cpp, alles andere auf dem Prozessor.',
        'Images (FLUX.2 Klein 4B, Z-Image Turbo, FLUX 3, SDXL) and videos (LTX-2.5, Wan 2.2 TI2V 5B, Wan 2.1 1.3B) through stable-diffusion.cpp with Vulkan, sound and voice through audio.cpp, everything else on the processor.')
      : t('ComfyUI rechnet alles: auf dieser Karte am schnellsten, mit allen Modellen und Funktionen.',
        'ComfyUI computes everything: the fastest on this card, with all models and features.')
  }
  if (id === 'comfyui') {
    return st.vendor === 'amd'
      ? t('Alle Bild-, Video- und Tonmodelle mit allen Funktionen; nur 3D und Kandinsky 6 brauchen NVIDIA. Erste Wahl auf Radeon ab RX 6600.',
        'All image, video and sound models with all features; only 3D and Kandinsky 6 need NVIDIA. The first choice on Radeon from the RX 6600.')
      : t('Alle Modelle mit allen Funktionen: NVFP4 auf RTX 50, Video mit Ton, 3D, Restaurieren. Erste Wahl auf NVIDIA.',
        'All models with all features: NVFP4 on RTX 50, video with sound, 3D, restoring. The first choice on NVIDIA.')
  }
  if (st.cpu_mode) {
    return t('Der Weg auf die Karte ohne CUDA und ROCm: Bilder und Videos mit den GGUF- und SDXL-Modellen über Vulkan.',
      'The way onto the card without CUDA and ROCm: images and videos with the GGUF and SDXL models through Vulkan.')
  }
  return t('Ein kleines Programm ohne PyTorch rechnet SDXL-Bilder und Wan 2.1 1.3B. Alle anderen Modelle und was sd.cpp fehlt (Referenzbilder, Video-LoRAs) rechnet weiter ComfyUI.',
    'A small program without PyTorch computes SDXL images and Wan 2.1 1.3B. All other models and what sd.cpp lacks (reference images, video LoRAs) stay with ComfyUI.') + measuredLine()
}

function backendTip(b: BackendChoice, st: EngineState): string {
  if (b === 'auto') {
    return st.backends.some((x) => x.id === 'cuda') ? t('Auto: CUDA auf NVIDIA, sonst Vulkan.', 'Auto: CUDA on NVIDIA, otherwise Vulkan.')
      : t('Auto: auf dieser Karte Vulkan.', 'Auto: Vulkan on this card.')
  }
  if (b === 'cuda') {
    return t('CUDA: der schnellere Weg auf NVIDIA. Lädt einmalig rund 1 GB (Programm und CUDA-Laufzeit).',
      'CUDA: the faster way on NVIDIA. Downloads about 1 GB once (program and CUDA runtime).')
  }
  return st.vendor === 'nvidia' && !st.cpu_mode
    ? t('Vulkan: zum Vergleichen, wie es auf Radeon- und Intel-Karten läuft; auf NVIDIA langsamer als CUDA. Lädt 30 MB.',
      'Vulkan: to compare how it runs on Radeon and Intel cards; slower than CUDA on NVIDIA. Downloads 30 MB.')
    : t('Vulkan: läuft auf Radeon-, Intel- und älteren NVIDIA-Karten, auch ohne ROCm und CUDA.',
      'Vulkan: runs on Radeon, Intel and older NVIDIA cards, also without ROCm and CUDA.')
}

function nowText(st: EngineState): string {
  const e = st.effective
  if (e.engine === 'comfyui' && st.rocm_optional) {
    return t('Gerade rechnet ComfyUI mit ROCm auf der Karte (experimentell).', 'ComfyUI is computing with ROCm on the card now (experimental).')
  }
  if (e.engine === 'comfyui') return t('Gerade rechnet ComfyUI.', 'ComfyUI is computing now.')
  const name = `stable-diffusion.cpp (${e.backend === 'cuda' ? 'CUDA' : 'Vulkan'})`
  if (!st.ready) return t(`${name} lädt noch; bis dahin rechnet ComfyUI.`, `${name} is still downloading; ComfyUI computes until then.`)
  return st.cpu_mode
    ? t(`Gerade rechnet ${name} Bilder und Videos.`, `${name} is computing images and videos now.`)
    : t(`Gerade rechnet ${name} SDXL und Wan 2.1 1.3B, ComfyUI den Rest.`, `${name} is computing SDXL and Wan 2.1 1.3B now, ComfyUI the rest.`)
}

/** MiniMax H3 über ComfyUI oder tela (seit 1.9.11). Gemessen auf der RTX 5060 Ti 16 GB, Sekunden für „Bestes Bild“ (5,2 s
 *  Video in 1920 × 1056, zwei Durchgänge, INT8, mit Startbild, GPU vorher geprüft frei; ComfyUI 0.50 mit Spark, INT8-Attention
 *  und Forecast Cache, tela mit Spark + LiteCa; notizen/video.md) */
export const TELA_MEASURED = { comfyui: 386, tela: 395 }

function minimaxLabel(id: MinimaxEngine, m: MinimaxEngineState): string {
  const dl = m.installed ? '' : t(` · lädt ${m.download_mb} MB`, ` · downloads ${m.download_mb} MB`)
  const auto = m.auto === 'comfyui' ? 'ComfyUI' : `tela${dl}`
  if (id === 'auto') return t(`Auto (empfohlen): ${auto}`, `Auto (recommended): ${auto}`)
  if (id === 'tela') return `tela ${m.version}` + dl
  return 'ComfyUI'
}

function minimaxTip(m: MinimaxEngineState): string {
  const m8 = TELA_MEASURED
  const chosen = m.choice === 'tela' && m.auto === 'comfyui' ? t(
    'Du hast tela fest gewählt. „Auto“ nimmt auf diesem Rechner inzwischen ComfyUI: gleich gute Bilder, und 10 Sekunden in einem Stück. ',
    'You have chosen tela yourself. “Auto” now takes ComfyUI on this computer: equally good pictures, and 10 seconds in one piece. ') : ''
  const measured = t(
    ` Gemessen auf der RTX 5060 Ti („Bestes Bild“, 5,2 s): ComfyUI ${sec(m8.comfyui)}, tela ${sec(m8.tela)}, die Bilder sind gleich gut.`,
    ` Measured on the RTX 5060 Ti (“Best picture”, 5.2 s): ComfyUI ${sec(m8.comfyui)}, tela ${sec(m8.tela)}, with equally good pictures.`)
  const base = t(
    'MiniMax H3 rechnet in ComfyUI wie die anderen Modelle oder mit tela, einem eigenen Programm, das den Grafikspeicher selbst einteilt.',
    'MiniMax H3 computes in ComfyUI like the other models, or with tela, a program of its own that divides the graphics memory itself.')
  const lic = t(
    ` Lizenz von tela, ${m.license}: frei privat und für Einzelpersonen oder Firmen unter 1 Mio. US-$ Umsatz. Ripple, Veda, FastH3, H3-Tiny und H3-Image rechnet immer ComfyUI.`,
    ` License of tela, ${m.license}: free for private use and for individuals or companies below USD 1M in revenue. Ripple, Veda, FastH3, H3-Tiny and H3-Image always compute in ComfyUI.`)
  return chosen + base + measured + lic
}

const gb = (n: number) => decimal(Math.round(n * 10) / 10)

/** Grafikspeicher für die Vulkan-Engine (seit 1.9.15). Nutzer 22.12.2026: „es soll die grenze anhand der verfügbarem gpu
 *  vram ermitteln“, „einstellen können, die empfohlene größe ist markiert (ermittelt)“. Automatisch folgt vor jedem Auftrag
 *  dem freien Speicher; wer den Regler bewegt, legt eine eigene Grenze fest, die Markierung oder ↺ stellt zurück. */
function VulkanMemory({ v, busy, onChange }: { v: VulkanVram; busy: boolean; onChange: (gb: number | null) => void }) {
  const own = v.choice_gb !== null
  const from = v.used_gb !== null
    ? t(`Ermittelt: ${gb(v.total_gb)} GB hat die Karte, ${gb(v.used_gb)} GB belegen andere Programme, ${gb(v.reserve_gb)} GB bleibt als Reserve frei.`,
      `Worked out: the card has ${gb(v.total_gb)} GB, other programs hold ${gb(v.used_gb)} GB, ${gb(v.reserve_gb)} GB stays free as a reserve.`)
    : t(`Ermittelt aus den ${gb(v.total_gb)} GB der Karte; 2 GB bleiben für andere Programme frei.`,
      `Worked out from the card's ${gb(v.total_gb)} GB; 2 GB stay free for other programs.`)
  const note = !own
    ? t('Automatisch, vor jedem Auftrag neu ermittelt.', 'Automatic, worked out again before every job.')
    : v.limit_gb > v.recommended_gb
      ? t('Eigene Grenze über der Empfehlung: Wird der Speicher knapp, lagert Windows ihn in den Arbeitsspeicher aus, und der Auftrag wird sehr viel langsamer.',
        'Your own limit above the recommendation: when memory runs short, Windows moves it into system RAM and the job becomes much slower.')
      : v.limit_gb < v.recommended_gb
        ? t('Eigene Grenze unter der Empfehlung: Mehr vom Modell liegt im Arbeitsspeicher. Das lässt Platz für andere Programme und rechnet langsamer.',
          'Your own limit below the recommendation: more of the model stays in system RAM. That leaves room for other programs and computes more slowly.')
        : t('Eigene Grenze, gleich der Empfehlung.', 'Your own limit, equal to the recommendation.')
  return (
    <div className="engine-memory">
      <NumSlider label={t('Grafikspeicher für Vulkan', 'Graphics memory for Vulkan')} value={v.limit_gb} min={v.min_gb}
        max={v.total_gb} step={0.5} unit=" GB" digits={1} disabled={busy} reset={v.recommended_gb}
        mark={{ value: v.recommended_gb, text: t(`empfohlen ${gb(v.recommended_gb)} GB`, `recommended ${gb(v.recommended_gb)} GB`) }}
        onChange={(n) => onChange(Math.abs(n - v.recommended_gb) < 0.05 ? null : n)} />
      <p className="engine-tip muted small">{note} {from}</p>
    </div>
  )
}

/** Kurzform für Zusammenfassungen („Deine Hardware“, Kopfleiste) */
export function engineShort(st: EngineState | null): string {
  if (!st) return ''
  const e = st.effective
  return e.engine === 'sdcpp' ? `sd.cpp (${e.backend === 'cuda' ? 'CUDA' : 'Vulkan'})` : 'ComfyUI'
}

/** Auswahl Rechenweg und sd.cpp-Modus mit Tipp; null, wenn auf diesem Rechner nichts zu wählen ist */
export function EngineChoice({ onChanged }: { onChanged?: () => void }) {
  const [st, setSt] = useEngine()
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  if (!st || st.engines.length < 2) return null

  const set = async (a: { engine?: EngineId; sdcpp_backend?: BackendChoice; minimax_engine?: MinimaxEngine;
    vulkan_vram_gb?: number | null }) => {
    setBusy(true)
    setErr(null)
    try {
      setSt(await api.setEngine(a))
      onChanged?.()
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }
  // Eine Wahl, die auf dieser Karte nicht läuft (Karte gewechselt), gilt als Auto
  const engine: EngineId = st.engines.includes(st.engine) ? st.engine : 'auto'
  const backend: BackendChoice = st.backends.some((b) => b.id === st.sdcpp_backend) ? st.sdcpp_backend : 'auto'
  const showBackend = st.backends.length > 0 && (engine === 'sdcpp' || st.effective.engine === 'sdcpp')
  const inst = st.install
  // Ohne CUDA/ROCm lädt der Server auch audio.cpp nach, wenn das Setup die Vulkan-Engines nicht einrichten konnte
  const instName = !inst ? '' : inst.backend === 'audio' ? 'audio.cpp (Vulkan)'
    : inst.backend === 'tela' ? 'tela (MiniMax H3)'
    : `stable-diffusion.cpp (${inst.backend === 'cuda' ? 'CUDA' : 'Vulkan'})`
  const mm = st.minimax
  const int4Ram = Math.round(mm?.int4?.ram_gb ?? 32)
  // Optionale tela-Fassungen (NVFP4, INT4) für alle installierten MiniMax-Einträge nachladen
  const loadMissing = async (ids: string[]) => {
    setBusy(true)
    setErr(null)
    try {
      for (const id of ids) await api.downloadModel(id, false, null) // tela rechnet nur auf diesem PC
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="engine-choice">
      <div className="engine-head">{t('Rechenweg für Bilder und Videos', 'Compute engine for images and videos')}</div>
      <label className="engine-row">
        <span>Engine</span>
        <select value={engine} disabled={busy} onChange={(e) => set({ engine: e.target.value as EngineId })}>
          {st.engines.map((id) => <option key={id} value={id}>{engineLabel(id, st)}</option>)}
        </select>
      </label>
      <p className="engine-tip muted small">{engineTip(engine, st)}</p>
      {showBackend && (
        <>
          <label className="engine-row">
            <span>{t('sd.cpp-Modus', 'sd.cpp mode')}</span>
            <select value={backend} disabled={busy}
              onChange={(e) => set({ sdcpp_backend: e.target.value as BackendChoice })}>
              {st.backends.map((b) => <option key={b.id} value={b.id}>{backendLabel(b)}</option>)}
            </select>
          </label>
          <p className="engine-tip muted small">{backendTip(backend, st)}</p>
        </>
      )}
      {st.vulkan_vram && <VulkanMemory v={st.vulkan_vram} busy={busy} onChange={(n) => set({ vulkan_vram_gb: n })} />}
      {mm && (
        // zugeklappt, damit das Menü kurz bleibt (Wunsch des Nutzers); ein Punkt zeigt, dass eine
        // empfohlene Fassung zum Laden bereitsteht
        <details className="gpu-tasks engine-more">
          <summary>
            MiniMax H3: {mm.choice === 'auto' ? `Auto (${mm.auto === 'comfyui' ? 'ComfyUI' : 'tela'})` : mm.choice === 'tela' ? 'tela' : 'ComfyUI'}
            {((mm.nvfp4?.missing.length ?? 0) > 0 || (mm.int4?.missing.length ?? 0) > 0) && (
              <span className="badge">{t('Fassung empfohlen', 'version recommended')}</span>
            )}
          </summary>
          <label className="engine-row">
            <span>Engine</span>
            <select value={mm.choice} disabled={busy}
              onChange={(e) => set({ minimax_engine: e.target.value as MinimaxEngine })}>
              {mm.choices.map((id) => <option key={id} value={id}>{minimaxLabel(id, mm)}</option>)}
            </select>
          </label>
          <p className="engine-tip muted small">{minimaxTip(mm)}</p>
          {mm.nvfp4 && (mm.nvfp4.missing.length > 0 ? (
            <div className="engine-install">
              <span>{t(`Empfohlen: die NVFP4-Fassung für tela (${decimal(String(mm.nvfp4.download_gb))} GB je MiniMax-Fassung, rund 13 % schneller als INT8).`,
                `Recommended: the NVFP4 version for tela (${decimal(String(mm.nvfp4.download_gb))} GB per MiniMax version, about 13 % faster than INT8).`)}</span>
              <button type="button" className="btn small" disabled={busy}
                onClick={() => loadMissing(mm.nvfp4?.missing ?? [])}>{t('NVFP4 laden', 'Download NVFP4')}</button>
            </div>
          ) : (
            <p className="engine-tip muted small">{t('NVFP4-Fassung für tela ist da und wird genutzt (empfohlen).',
              'The NVFP4 version for tela is installed and used (recommended).')}</p>
          ))}
          {/* RTX 30/40 mit höchstens 32 GB Arbeitsspeicher (seit 1.9.12): tela hält unter Windows höchstens die Hälfte
              des Arbeitsspeichers fest, INT8 (21 GB) passt dann nicht ganz hinein; ungemessen (minimax.TELA_INT4) */}
          {mm.int4 && (mm.int4.missing.length > 0 ? (
            <div className="engine-install">
              <span>{t(`Empfohlen bei ${int4Ram} GB Arbeitsspeicher: die INT4-Fassung für tela (${mm.int4.download_gb.toLocaleString('de-DE')} statt 21 GB je MiniMax-Fassung), weil INT8 dann nicht ganz in den Arbeitsspeicher passt. Ungemessen; INT8 bleibt die Qualitätsreferenz.`,
                `Recommended with ${int4Ram} GB of system memory: the INT4 version for tela (${mm.int4.download_gb} instead of 21 GB per MiniMax version), because INT8 then does not fit entirely into system memory. Not measured; INT8 remains the quality reference.`)}</span>
              <button type="button" className="btn small" disabled={busy}
                onClick={() => loadMissing(mm.int4?.missing ?? [])}>{t('INT4 laden', 'Download INT4')}</button>
            </div>
          ) : (
            <p className="engine-tip muted small">{t(`INT4-Fassung für tela ist da und wird genutzt (empfohlen bei ${int4Ram} GB Arbeitsspeicher).`,
              `The INT4 version for tela is installed and used (recommended with ${int4Ram} GB of system memory).`)}</p>
          ))}
        </details>
      )}
      {inst && !inst.error && (
        <div className="engine-install">
          <span>{t(`Lädt ${instName}: ${Math.round(inst.done / 1e6)} von ${Math.round(inst.total / 1e6)} MB`,
            `Downloading ${instName}: ${Math.round(inst.done / 1e6)} of ${Math.round(inst.total / 1e6)} MB`)}</span>
          <span className="vram-bar"><span className="vram-fill" style={{ width: `${Math.min(100, (inst.done / Math.max(1, inst.total)) * 100)}%` }} /></span>
        </div>
      )}
      {inst?.error && (
        <div className="engine-error">
          <span>{t('Laden fehlgeschlagen: ', 'Download failed: ')}{inst.error}</span>
          <button type="button" className="btn small ghost" disabled={busy}
            onClick={() => set({ engine, sdcpp_backend: backend })}>{t('Erneut versuchen', 'Try again')}</button>
        </div>
      )}
      {err && <div className="engine-error">{err}</div>}
      <p className="engine-now small">{nowText(st)}</p>
    </div>
  )
}
