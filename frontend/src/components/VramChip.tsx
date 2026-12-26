import { useEffect, useRef, useState } from 'react'
import type { CardSetup, Health } from '../api'
import { t } from '../i18n'
import { AttentionSwitches } from './AttentionSwitches'
import { CardChangeBox } from './CardChange'
import { EngineChoice } from './EngineChoice'
import { GpuPicker, popHeight } from './GpuPicker'
import { RemoteRow, useCloseOnRemote } from './RemoteGpu'

/**
 * Speicher-Anzeige in der Kopfleiste bei einer Karte (seit 0.5.35; Nutzer 22.11.2026: „genau so beim anklicken auf die
 * ram anzeige (wie beim multigpu)“): Balken und Belegung wie bisher, ein Klick öffnet die Wahl des Rechenwegs. Rechnet
 * stable-diffusion.cpp, steht das vor dem Balken.
 */
export function VramChip({ name, label, pct, engine, remote, onChanged, onSetup, setupDue = false, card, onSwitching }: {
  name?: string
  label: string
  pct: number
  engine?: Health['engine']
  /** Es rechnet eine Remote-GPU (seit 1.12.0): Name, Balken und Belegung gehören dann ihr */
  remote?: Health['remote']
  onChanged: () => void
  /** Einrichtungsassistent öffnen (Eintrag unter dem Rechenweg) */
  onSetup?: () => void
  /** nach einem Update noch nicht eingerichtet: Eintrag hervorgehoben */
  setupDue?: boolean
  /** andere Grafikkarte als bei der Einrichtung (seit 1.9.15): Hinweis ganz oben im Menü */
  card?: CardSetup | null
  onSwitching?: () => void
}) {
  const [open, setOpen] = useState(false)
  useCloseOnRemote(() => setOpen(false))
  const ref = useRef<HTMLSpanElement>(null)

  useEffect(() => {
    if (!open) return
    const close = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', esc)
    return () => {
      document.removeEventListener('mousedown', close)
      document.removeEventListener('keydown', esc)
    }
  }, [open])

  const sd = engine?.engine === 'sdcpp' && engine.ready
  return (
    <span className="gpu-chip" ref={ref}>
      <button
        type="button"
        className={open ? 'vram gpu-chip-btn open' : 'vram gpu-chip-btn'}
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        title={(remote ? t('Remote-GPU', 'Remote GPU') + ' · ' : '') + `${name ?? 'GPU'} · ${label} · ` + t('Klicken: Rechenweg wählen', 'Click: choose the compute engine')}
      >
        {remote && <span className="gpu-roles remote-mark">{remote.connected ? 'Remote' : t('Remote (getrennt)', 'Remote (offline)')}</span>}
        {sd && <span className="gpu-roles">sd.cpp ({engine?.backend === 'cuda' ? 'CUDA' : 'Vulkan'})</span>}
        <span className="vram-bar">
          <span className={pct > 85 ? 'vram-fill high' : 'vram-fill'} style={{ width: `${pct}%` }} />
        </span>
        <span className="muted small">{label}</span>
        <span className={setupDue || card ? 'gpu-chip-caret due' : 'gpu-chip-caret'}>▾</span>
      </button>
      {open && (
        <div className="gpu-pop" role="dialog" style={popHeight(ref.current)}>
          <div className="gpu-pop-title">{name ?? 'GPU'}{remote && <span className="badge ok">Remote</span>}</div>
          {card && (
            <CardChangeBox card={card} onSwitching={() => { setOpen(false); onSwitching?.() }}
              onAssistant={onSetup && (() => { setOpen(false); onSetup() })} />
          )}
          {/* nur bei mehreren Karten; rechnen andere als die gezeigte mit, etwa eine Arc neben der GeForce */}
          {!remote && <GpuPicker onSwitching={() => { setOpen(false); onSwitching?.() }} />}
          <EngineChoice onChanged={onChanged} />
          {/* Remote-GPU (seit 1.12.0): gemieteter Server, wenn die eigene Karte nicht reicht */}
          <div className="gpu-pop-sep" />
          <RemoteRow />
          {onSetup && (
            <>
              <div className="gpu-pop-sep" />
              {/* Einrichtungsassistent (seit 1.6.0 hier statt als Knopf in der Kopfzeile; Nutzer 5.12.2026: „set-up sollte
                  in dem klapp menü von vram sein unter dem engine, oben nimmt es sonnt zu viel platz weg“) */}
              <button type="button" className={setupDue ? 'btn small gpu-pop-setup due' : 'btn small gpu-pop-setup'}
                onClick={() => { setOpen(false); onSetup() }}>
                {t('Einrichten …', 'Set up …')}
              </button>
              <div className="muted small gpu-pop-note">
                {t('Rechner prüfen, Modell-Laufwerk messen, passende Modelle laden und einstellen.',
                  'Check the computer, measure the model drive, download and select the right models.')}
              </div>
            </>
          )}
          {/* INT8-Attention (seit 1.6.0): ganz unten, nur was diese Karte kann */}
          <AttentionSwitches onChanged={onChanged} />
        </div>
      )}
    </span>
  )
}
