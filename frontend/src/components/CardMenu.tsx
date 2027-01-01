// Klappmenüs der Speicher-Anzeige (Nutzer 1.1.2027: „bei zwei GPUs oben in der Leiste gibt es jetzt zwei RAM-Menüs mit identischer Auswahl …
// auf einer Karte nur deren Optionen“): Die Karte, die rechnet, zeigt Rechenweg, Remote-GPU und Einrichten (VramChip mit einer Karte,
// GpuChip bei der Hauptkarte), die zweite nur, was sie übernimmt.
import { useEffect, useRef, useState } from 'react'
import { t } from '../i18n'
import { AttentionSwitches } from './AttentionSwitches'
import { EngineChoice } from './EngineChoice'
import { RemoteRow, useCloseOnRemote } from './RemoteGpu'

/** Auf- und zuklappen: Klick daneben oder Esc schließt */
export function useCardPop() {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLSpanElement>(null)
  useCloseOnRemote(() => setOpen(false))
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
  return { open, setOpen, ref }
}

/** Was für die Karte gilt, die rechnet: erst der Rechenweg samt INT8-Attention, dann Remote-GPU, zuletzt „Einrichten …“ */
export function ComputeMenu({ onChanged, onSetup, setupDue = false }: {
  onChanged: () => void
  /** Einrichtungsassistent öffnen */
  onSetup?: () => void
  /** nach einem Update noch nicht eingerichtet: Knopf hervorgehoben */
  setupDue?: boolean
}) {
  return (
    <>
      <EngineChoice onChanged={onChanged} />
      <AttentionSwitches onChanged={onChanged} />
      {/* Remote-GPU (seit 1.12.0): gemieteter Server, wenn die eigene Karte nicht reicht */}
      <div className="gpu-pop-sep" />
      <RemoteRow />
      {onSetup && (
        <>
          <div className="gpu-pop-sep" />
          {/* Einrichtungsassistent (seit 1.6.0 hier statt als Knopf in der Kopfzeile; Nutzer 5.12.2026: „set-up sollte in dem
              klapp menü von vram sein unter dem engine, oben nimmt es sonnt zu viel platz weg“) */}
          <button type="button" className={setupDue ? 'btn small gpu-pop-setup due' : 'btn small gpu-pop-setup'} onClick={onSetup}>
            {t('Einrichten …', 'Set up …')}
          </button>
          <div className="muted small gpu-pop-note">
            {t('Rechner prüfen, Modell-Laufwerk messen, passende Modelle laden und einstellen.',
              'Check the computer, measure the model drive, download and select the right models.')}
          </div>
        </>
      )}
    </>
  )
}
