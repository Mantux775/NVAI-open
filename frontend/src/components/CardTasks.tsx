import { useEffect, useState, type CSSProperties } from 'react'
import { api, type GpuInfo, type GpuRole, type SecondCard, type UpsamplerFit } from '../api'
import { t } from '../i18n'
import { shortCard, useGpusChanged } from './GpuPicker'
import { canHelp, shareCards, TwoCardsTest, useTwoCards } from './TwoCardsTest'

const ISSUES = 'https://github.com/Mantux775/NVAI-open/issues'
// Messwerte mit zwei Karten (RTX 5060 Ti + RTX 4060), seit 0.5.6 nicht mehr im README
const MEASURED = 'https://github.com/Mantux775/NVAI-open/issues/1#issuecomment-6373776729'

const FOLD = 'nvai.cardTasks'

export const GPU_ROLES: { id: GpuRole; label: string; hint: string }[] = [
  { id: 'image', label: t('Bilder, Video, Audio', 'Images, video, audio'), hint: t('FLUX 3, Qwen, Wan, LTX, Stable Audio', 'FLUX 3, Qwen, Wan, LTX, Stable Audio') },
  { id: 'text', label: t('Sprachmodelle', 'Language models'), hint: t('Prompt-Upsampler, „Prompt ausbauen“', 'prompt upsampler, “Expand prompt”') },
  { id: 'mesh', label: '3D', hint: 'TripoSG, TRELLIS.2' },
]

interface Cards {
  gpus: GpuInfo[]
  assign: Record<GpuRole, number>
  auto: boolean
  second: SecondCard | null
  upsampler: UpsamplerFit | null
  /** Radeon mit ROCm; ältere rechnen über Vulkan */
  rocm: boolean
  /** Aufgaben fest auf mehrere Karten verteilt */
  split: boolean
  /** aufgeklappt stünde dort eine Warnung */
  warn: boolean
}

/** Die Karten im Rechner und wie die Arbeit auf sie verteilt ist; null vor der Antwort oder mit einem älteren Server */
export function useCards(): Cards | null {
  const [state, setState] = useState<Cards | null>(null)
  const load = () => {
    api.gpus().then((r) => {
      const split = new Set(Object.values(r.assignment)).size > 1
      setState({
        gpus: r.gpus, assign: r.assignment, auto: Boolean(r.auto), second: r.second ?? null, upsampler: r.upsampler ?? null, split,
        rocm: r.vendor === 'amd' && (r.cards ?? []).every((c) => !c.active || c.compute === 'rocm'),
        warn: r.gpus.length > 1 && (split || (r.upsampler != null && !r.upsampler.fits)),
      })
    }).catch(() => { /* älterer Server ohne /api/gpus */ })
  }
  useEffect(load, [])
  useGpusChanged(load)
  return state
}

/** Radeon mit ROCm: was dort läuft und die Bitte um Rückmeldung (bis 1.16.0 ein eigener Kasten „AMD-Grafikkarte“) */
export function RocmNote() {
  return (
    <p className="hint small">
      {t(
        'NVAI-open rechnet auf dieser Radeon mit ROCm (experimentell; bisher haben Tester die RX 9060 XT gemessen). '
          + 'Unter „Für deine Karte“ stehen die passenden Fassungen (auf der RX 9000 FP8 und bf16, auf älteren '
          + 'Karten INT8); NVFP4 ist ein NVIDIA-Format, und 3D braucht derzeit NVIDIA. ',
        'NVAI-open computes with ROCm on this Radeon (experimental; so far testers have measured the RX 9060 XT). '
          + '"For your GPU" lists the suitable versions (FP8 and bf16 on the RX 9000, INT8 on older cards); '
          + 'NVFP4 is an NVIDIA format, and 3D currently needs NVIDIA. ',
      )}
      <a href={ISSUES} target="_blank" rel="noreferrer">
        {t('Bitte erzähl uns auf GitHub, was geht und was nicht.', 'Please tell us on GitHub what works and what does not.')}
      </a>
    </p>
  )
}

/**
 * „Aufgaben fest zuordnen“ unter „Deine Hardware“ (Nutzer 1.1.2027: der Kasten „Grafikkarten“ „soll unter hardware eingebaut werden“):
 * Aufgaben als Zeilen, Karten als Spalten, ein Klick verschiebt die Aufgabe sofort. Darunter quer über alle Karten „Automatisch“.
 * Gemessen brachte die feste Verteilung nichts (Issue #1), deshalb lädt dieser Knopf zum Ausprobieren ein, sobald er nicht gewählt ist.
 * Anfangs offen (seit 1.17.1; Nutzer: „sollte default aufgeklappt sein“), zugeklappt bleibt es zu.
 */
export function CardTasks({ cards }: { cards: Cards }) {
  const { gpus, assign, auto, second, upsampler, split, warn } = cards
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)
  const [open] = useState(() => { try { return localStorage.getItem(FOLD) !== 'zu' } catch { return true } })
  const two = useTwoCards()
  if (gpus.length < 2) return null

  const run = async (what: () => Promise<unknown>, saved: string) => {
    setBusy(true)
    setMsg(null)
    try {
      await what()
      setMsg(saved)
    } catch (e) {
      setMsg(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }
  const main = gpus.find((g) => g.index === assign.image)
  // Verteilt der Nutzer selbst, meldet der Server keine zweite Karte; ohne eigene Wahl rechnete sie aber mit (NVIDIA ab 8 GB)
  const shares = second?.available || (split && gpus.filter(canHelp).length > 1)
  // „Automatisch“ ist gewählt: nichts fest verteilt, und eine zweite Karte, die es kann, rechnet auch mit
  const automatic = auto && (!second?.available || second.on)
  const summary = split
    ? GPU_ROLES.map((r) => `${r.label}: ${shortCard(gpus.find((g) => g.index === assign[r.id]) ?? { index: assign[r.id], name: 'GPU' }, gpus)}`).join(' · ')
    : automatic ? t('automatisch', 'automatic') : auto ? t('die zweite Karte ruht', 'the second card is resting') : main ? t(`alles auf der ${shortCard(main, gpus)}`, `everything on the ${shortCard(main, gpus)}`) : ''

  return (
    <details className="gpu-tasks hw-fold card-tasks" open={open || split}
      onToggle={(e) => { try { localStorage.setItem(FOLD, e.currentTarget.open ? 'auf' : 'zu') } catch { /* privates Fenster */ } }}>
      <summary>{warn && <span className="warn-text">⚠ </span>}{t('Aufgaben fest zuordnen', 'Assign tasks permanently')}<span className="muted"> · {summary}</span></summary>
      <p className="hint small">
        {shares ? t(
          'Ohne eigene Wahl rechnet die stärkste Karte, und die zweite nimmt ihr Arbeit ab. Hier legst du Aufgaben fest auf eine Karte; '
            + 'dann rechnet die zweite nicht mehr mit. ',
          'Without your own choice the strongest card computes, and the second one takes work off it. Here you assign tasks to one card '
            + 'permanently; the second one then no longer helps out. ',
        ) : t(
          'Ohne eigene Wahl rechnet alles auf der stärksten Karte. Zwei Karten legen ihren Speicher '
            + 'nicht für ein Modell zusammen, größere Modelle passen dadurch nicht. Gemessen mit '
            + 'RTX 5060 Ti und RTX 4060: Bilder auf der schwächeren Karte dauerten 3- bis 11-mal so lange, '
            + 'die Sprachmodelle dort brachten kaum etwas. ',
          'Without your own choice everything runs on the strongest card. Two cards do not pool their '
            + 'memory for one model, so they do not make room for larger models. Measured with an '
            + 'RTX 5060 Ti and an RTX 4060: images on the weaker card took 3 to 11 times as long, and '
            + 'the language models there brought little. ',
        )}
        <a href={MEASURED} target="_blank" rel="noreferrer">
          {t('Messwerte und Rückmeldungen in Issue #1 auf GitHub.', 'Measurements and feedback in issue #1 on GitHub.')}
        </a>
      </p>
      <div className="gpu-matrix" style={{ '--cards': gpus.length } as CSSProperties}>
        <span />
        {gpus.map((g) => (
          <span key={g.index} className="gpu-matrix-head">
            {shortCard(g, gpus)}
            <span className="muted small">{`${(g.vram_total_mb / 1024).toFixed(0)} GB`}</span>
            {g.pcie_gen && g.pcie_width && (
              <span className="muted small" title={t(
                'Anschluss der Karte. An einem langsamen Anschluss (bis 4 GB/s, etwa PCIe 3.0 x4 am Riser) '
                  + 'lohnt die kleinere NVFP4-Fassung, wenn nur sie in den Grafikspeicher passt.',
                'The card’s connection. On a slow connection (up to 4 GB/s, such as PCIe 3.0 x4 on a riser) '
                  + 'the smaller NVFP4 version pays off when only it fits into the graphics memory.')}>
                {`PCIe ${g.pcie_gen}.0 x${g.pcie_width}`}
              </span>
            )}
            {(g.pcie_gbps ?? 99) <= 4 && <span className="badge warn">{t('langsamer Anschluss', 'slow connection')}</span>}
            {g.strongest && <span className="badge ok">{t('stärkste', 'strongest')}</span>}
          </span>
        ))}
        {GPU_ROLES.map((r) => (
          <RoleRow key={r.id} role={r} gpus={gpus} current={assign[r.id]} busy={busy} automatic={automatic}
            onPick={(index) => run(() => api.setGpus({ [r.id]: index }), t('Gespeichert. Die Backends starten beim nächsten Auftrag auf der neuen Karte.',
              'Saved. The backends start on the new card with the next job.'))} />
        ))}
        <span className="gpu-matrix-role">
          <strong>{t('Empfehlung', 'Our recommendation')}</strong>
          <span className="small">{shares ? t('beide Karten zusammen', 'both cards together') : t('alles auf einer Karte', 'everything on one card')}</span>
        </span>
        <button type="button" className={automatic ? 'gpu-cell auto on' : 'gpu-cell auto'}
          disabled={automatic || busy} aria-pressed={automatic}
          onClick={() => run(shareCards, shares ? t('Gespeichert. Beide Karten rechnen jetzt zusammen.', 'Saved. Both cards now compute together.')
            : t('Gespeichert. Alles rechnet jetzt auf der stärksten Karte.', 'Saved. Everything now computes on the strongest card.'))}>
          {automatic ? '✓ ' : <span>{t('Automatisch ausprobieren', 'Try automatic')}</span>}
          <span>{shares ? automatic ? t('Automatisch: stärkste Karte, die zweite rechnet mit', 'Automatic: strongest card, the second one helps out')
            : t('stärkste Karte, die zweite rechnet mit', 'strongest card, the second one helps out')
            : automatic ? t('Automatisch: stärkste Karte', 'Automatic: strongest card') : t('alles auf der stärksten Karte', 'everything on the strongest card')}</span>
        </button>
      </div>
      {msg && <p className="muted small gpu-saved">{msg}</p>}
      {automatic && two?.helps && two.ready && <TwoCardsTest info={two} />}
      {upsampler && !upsampler.fits && (
        <p className="hint small warn-text">
          {t(
            `Der Prompt-Upsampler (${upsampler.variant}, rund ${upsampler.need_gb.toLocaleString('de-DE')} GB) `
              + `passt nicht ganz in die ${upsampler.card_gb?.toLocaleString('de-DE')} GB von GPU ${upsampler.card}. `
              + '„Prompt ausbauen“ dauerte so im Test 134–203 s statt 11 s. Besser die Sprachmodelle auf die '
              + 'stärkste Karte legen.',
            `The prompt upsampler (${upsampler.variant}, about ${upsampler.need_gb} GB) does not quite fit into `
              + `the ${upsampler.card_gb} GB of GPU ${upsampler.card}. “Expand prompt” then took 134–203 s instead `
              + 'of 11 s in testing. Better put the language models on the strongest card.',
          )}
        </p>
      )}
      {split && (
        <p className="hint small warn-text">
          {t(
            'Mit Aufgaben auf zwei Karten können beide gleichzeitig unter Volllast laufen. Im Test fiel dabei '
              + 'eine RTX 4060 am Riser-Kabel einmal aus (Windows: „BusReset TDR“), zurück kam sie erst mit '
              + 'einem Neustart.',
            'With tasks on two cards, both can run at full load at the same time. In testing, an RTX 4060 on '
              + 'a riser cable dropped out once (Windows: “BusReset TDR”) and only came back after a restart.',
          )}
        </p>
      )}
    </details>
  )
}

function RoleRow({ role, gpus, current, busy, automatic, onPick }: {
  role: { id: GpuRole; label: string; hint: string }
  gpus: GpuInfo[]
  current: number
  busy: boolean
  /** von „Automatisch“ so verteilt: umrandet, gefüllt ist dann der Knopf darunter */
  automatic: boolean
  onPick: (index: number) => void
}) {
  return (
    <>
      <span className="gpu-matrix-role">
        <strong>{role.label}</strong>
        <span className="small">{role.hint}</span>
      </span>
      {gpus.map((g) => {
        const on = current === g.index
        return (
          <button key={g.index} type="button" className={!on ? 'gpu-cell' : automatic ? 'gpu-cell on by-auto' : 'gpu-cell on'}
            disabled={on || busy} aria-pressed={on} onClick={() => onPick(g.index)}
            title={on ? t('läuft auf dieser Karte', 'runs on this card') : t('auf diese Karte legen', 'move to this card')}>
            {on ? `✓ ${t('hier', 'here')}` : t('hierher', 'move here')}
          </button>
        )
      })}
    </>
  )
}
