import { useEffect, useState } from 'react'
import { api, type CardSetup, type GpuInfo } from '../api'
import { decimal, t } from '../i18n'
import { CardChangeBox } from './CardChange'
import { ComputeMenu, useCardPop } from './CardMenu'
import { GPU_ROLES } from './CardTasks'
import { GpuPicker, popPlace, shortCard, useGpusChanged } from './GpuPicker'
import { TwoCards } from './TwoCards'

/**
 * Eine Karte in der Kopfleiste (mehrere Karten): Name, Balken, Speicher. Ein Klick öffnet, was für genau diese Karte gilt
 * (Nutzer 1.1.2027: „auf einer Karte nur deren Optionen … auf dieser Karte rechnen, und welche Optionen da laufen“): bei der
 * Hauptkarte Rechenweg, Remote-GPU und Einrichten, bei der zweiten, was sie übernimmt. Aufgaben fest zuordnen geht unter
 * „Modelle“ → „Deine Hardware“ (CardTasks).
 */
export function GpuChip({ gpu, gpus, model, working = false, onChanged, onError, onSetup, setupDue = false, card, onSwitching }: {
  gpu: GpuInfo
  /** alle Karten der Kopfleiste */
  gpus: GpuInfo[]
  /** was gerade in ihrem Speicher liegt */
  model?: string
  /** rechnet gerade an einem Auftrag */
  working?: boolean
  onChanged: () => void
  onError: (msg: string) => void
  /** Einrichtungsassistent öffnen (Eintrag unter dem Rechenweg) */
  onSetup?: () => void
  setupDue?: boolean
  /** andere Grafikkarte als bei der Einrichtung (seit 1.9.15): Hinweis ganz oben im Menü */
  card?: CardSetup | null
  onSwitching?: () => void
}) {
  const { open, setOpen, ref } = useCardPop()
  const [busy, setBusy] = useState(false)
  // die Karte, die mitrechnen kann (null: keine), und ob sie es tut
  const [second, setSecond] = useState<{ card: number | null; on: boolean } | null>(null)
  const load = () => { api.gpus().then((r) => setSecond(r.second ? { card: r.second.available ? r.second.card : null, on: r.second.on } : null)).catch(() => { /* älterer Server */ }) }
  useEffect(load, [])
  useGpusChanged(load)

  const total = gpu.vram_total_mb / 1024
  const used = (gpu.vram_used_mb ?? 0) / 1024
  const pct = total > 0 ? Math.min(100, (used / total) * 100) : 0
  const main = gpu.roles.includes('image')
  const split = new Set(gpus.flatMap((g) => (g.roles.length ? [g.index] : []))).size > 1  // Aufgaben fest auf mehrere Karten verteilt
  const helps = second?.card === gpu.index
  const name = shortCard(gpu, gpus)
  const mine = GPU_ROLES.filter((r) => gpu.roles.includes(r.id)).map((r) => r.label).join(', ')
  const helper = gpus.find((g) => g.index === second?.card)

  const auto = async () => {
    setBusy(true)
    try {
      await api.setGpus({ auto: true })
      onChanged()
    } catch (e) {
      onError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }
  const state = working ? t('rechnet gerade', 'computing') : main && !split ? t('Hauptkarte', 'main card') : split && mine ? t('fest zugeordnet', 'assigned')
    : helps && second?.on ? t('rechnet mit', 'helps out') : t('ruht', 'resting')
  const due = main && (setupDue || !!card)

  return (
    <span className="gpu-chip" ref={ref}>
      <button
        type="button"
        className={open ? 'vram gpu-chip-btn open' : 'vram gpu-chip-btn'}
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        title={`${gpu.name} · ${decimal(used.toFixed(1))} / ${total.toFixed(0)} GB · ${state}${model ? ` · ${model}` : ''} · `
          + t('Klicken: was diese Karte macht', 'Click: what this card does')}
      >
        <span className={working ? 'gpu-roles working' : 'gpu-roles'}>{name}</span>
        <span className="vram-bar">
          <span className={pct > 85 ? 'vram-fill high' : 'vram-fill'} style={{ width: `${pct}%` }} />
        </span>
        <span className="muted small">
          {gpu.vram_used_mb == null ? `${total.toFixed(0)} GB` : `${decimal(used.toFixed(1))} / ${total.toFixed(0)} GB`}
        </span>
        <span className={due ? 'gpu-chip-caret due' : 'gpu-chip-caret'}>▾</span>
      </button>

      {open && (
        <div className="gpu-pop" role="dialog" style={popPlace(ref.current)}>
          <div className="gpu-pop-title">
            {name} · {total.toFixed(0)} GB
            <span className={state === t('ruht', 'resting') ? 'badge' : 'badge ok'}>{state}</span>
          </div>
          {model && <div className="muted small">{t(`Geladen: ${model}`, `Loaded: ${model}`)}</div>}
          {main && card && (
            <CardChangeBox card={card} onSwitching={() => { setOpen(false); onSwitching?.() }}
              onAssistant={onSetup && (() => { setOpen(false); onSetup() })} />
          )}
          <GpuPicker only={gpu} onSwitching={() => { setOpen(false); onSwitching?.() }}
            note={split ? (mine ? t(`Fest zugeordnet: ${mine}`, `Assigned: ${mine}`) : t('Dann rechnet sie alles.', 'It then computes everything.'))
              : main ? t('Bilder, Videos, Musik und 3D', 'Images, videos, music and 3D')
              : helps ? t(`Dann wird sie die Hauptkarte, und die ${shortCard(gpus.find((g) => g.roles.includes('image')) ?? gpu, gpus)} rechnet mit.`,
                `It then becomes the main card, and the ${shortCard(gpus.find((g) => g.roles.includes('image')) ?? gpu, gpus)} helps out.`)
              : t('Dann wird sie die Hauptkarte.', 'It then becomes the main card.')} />
          {split && (
            <button type="button" className="btn small" disabled={busy} onClick={auto}>
              {t('Automatisch verteilen', 'Distribute automatically')}
            </button>
          )}
          {helps && <TwoCards />}
          {!main && !helps && !split && (
            <div className="muted small gpu-pop-note">
              {helper ? t(`Ruht: Es rechnet immer nur eine zweite Karte mit, hier die ${shortCard(helper, gpus)}.`, `Resting: only one second card helps out, here the ${shortCard(helper, gpus)}.`)
                : t('Ruht: Zwei Karten zugleich rechnen nur mit NVIDIA-Karten ab 8 GB.', 'Resting: two cards compute at once only with NVIDIA cards from 8 GB.')}
            </div>
          )}
          {main && (
            <>
              {/* Karten ohne eigene Anzeige, etwa eine Arc neben zwei GeForce */}
              <GpuPicker without={gpus} onSwitching={() => { setOpen(false); onSwitching?.() }} />
              <div className="gpu-pop-sep" />
              <ComputeMenu onChanged={onChanged} setupDue={setupDue} onSetup={onSetup && (() => { setOpen(false); onSetup() })} />
            </>
          )}
        </div>
      )}
    </span>
  )
}
