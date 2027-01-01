import type { CardSetup, Health } from '../api'
import { t } from '../i18n'
import { CardChangeBox } from './CardChange'
import { ComputeMenu, useCardPop } from './CardMenu'
import { GpuPicker, popPlace } from './GpuPicker'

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
  const { open, setOpen, ref } = useCardPop()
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
        <div className="gpu-pop" role="dialog" style={popPlace(ref.current)}>
          <div className="gpu-pop-title">{name ?? 'GPU'}{remote && <span className="badge ok">Remote</span>}</div>
          {card && (
            <CardChangeBox card={card} onSwitching={() => { setOpen(false); onSwitching?.() }}
              onAssistant={onSetup && (() => { setOpen(false); onSetup() })} />
          )}
          {/* nur bei mehreren Karten; rechnen andere als die gezeigte mit, etwa eine Arc neben der GeForce */}
          {!remote && <GpuPicker onSwitching={() => { setOpen(false); onSwitching?.() }} />}
          <ComputeMenu onChanged={onChanged} setupDue={setupDue} onSetup={onSetup && (() => { setOpen(false); onSetup() })} />
        </div>
      )}
    </span>
  )
}
