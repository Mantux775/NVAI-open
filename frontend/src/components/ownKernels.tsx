// Eigene Rechenkerne von NVAI-open (Triton, server/nvai/own_kernels.py): sehen, ob sie rechnen, und sie je Auftrag abwählen
// (seit 1.19.0; Nutzer 2.1.2027: „nirgendwo ersichtlich, ob es mit Triton-Kernen rechnet“).
import type { ModelInfo, OwnKernels } from '../api'
import { t } from '../i18n'

/** Solange die eigenen Kerne rechnen, hängt der Server es an den Schritt: „Durchgang 1/2 · Schritt 5/8 · Triton“ */
export const withKernels = (stage?: string | null): boolean => (stage ?? '').endsWith(' · Triton')

export const kernelsLabel = (): string => t('Eigene Rechenkerne (Triton)', 'Own compute kernels (Triton)')

/** Was sie bei diesem Modell bringen und was das Abwählen ändert; gemessen auf der RTX 5060 Ti */
export const kernelsHint = (m?: ModelInfo | null): string => {
  const gain = m?.family === 'ltx25'
    ? t('NVAI-open rechnet Schritte und Dekodieren mit eigenen Rechenkernen, so genau wie ComfyUI und schneller: 5 s in 1080p in 107 statt 188 s (RTX 5060 Ti).',
      'NVAI-open computes the steps and the decoding with its own compute kernels, as accurate as ComfyUI and faster: 5 s at 1080p in 107 instead of 188 s (RTX 5060 Ti).')
    : m?.family === 'flux3'
      ? t('NVAI-open rechnet die Schritte mit eigenen Rechenkernen, so genau wie ComfyUI und schneller: 1024 × 1024 in 7,5 statt 9,5 s (RTX 5060 Ti).',
        'NVAI-open computes the steps with its own compute kernels, as accurate as ComfyUI and faster: 1024 × 1024 in 7.5 instead of 9.5 s (RTX 5060 Ti).')
      : m?.family === 'krea2'
        ? t('NVAI-open rechnet die Schritte mit eigenen Rechenkernen, so genau wie ComfyUI und schneller: 1024 × 1024 in 10,5 statt 15,3 s (RTX 5060 Ti).',
          'NVAI-open computes the steps with its own compute kernels, as accurate as ComfyUI and faster: 1024 × 1024 in 10.5 instead of 15.3 s (RTX 5060 Ti).')
        : t('NVAI-open rechnet die Schritte mit eigenen Rechenkernen, so genau wie ComfyUI und schneller: Qwen-Image-2512 in 1328 × 1328 in 112 statt 169 s (RTX 5060 Ti).',
          'NVAI-open computes the steps with its own compute kernels, as accurate as ComfyUI and faster: Qwen-Image-2512 at 1328 × 1328 in 112 instead of 169 s (RTX 5060 Ti).')
  const off = m?.family === 'ltx25'
    ? t('Ohne Haken rechnet ComfyUI auf seinem Weg; der gleiche Seed zeigt dann dieselbe Szene mit anderen Einzelheiten.',
      'Unticked, ComfyUI computes its own way; the same seed then shows the same scene with other details.')
    : t('Ohne Haken rechnet ComfyUI auf seinem Weg; der gleiche Seed gibt dann ein anderes Bild derselben Szene.',
      'Unticked, ComfyUI computes its own way; the same seed then gives another picture of the same scene.')
  return `${gain} ${off}`
}

/** Was am Ergebnis steht, oder nichts: ältere Dateien und Modelle ohne eigene Kerne */
export const kernelsOf = (meta: unknown): OwnKernels | undefined => {
  const k = (meta as { own_kernels?: OwnKernels } | null | undefined)?.own_kernels
  return k && typeof k === 'object' ? k : undefined
}

const inSteps = (k: OwnKernels) => k.steps === 'own' || k.steps === 'part'
const unused = (k: OwnKernels) => !!k.off || (!inSteps(k) && k.decode !== 'own')

/** Kurz: „Triton“, „Triton beim Dekodieren“, „ohne Triton“ */
export function kernelsShort(k: OwnKernels): string {
  if (unused(k)) return t('ohne Triton', 'without Triton')
  if (!inSteps(k)) return t('Triton beim Dekodieren', 'Triton for decoding')
  return k.decode === 'comfyui' ? t('Triton in den Schritten', 'Triton in the steps') : 'Triton'
}

const reason = (k: OwnKernels): string => ({
  small: k.steps === 'part'
    ? t('Die kleinen Schritte des ersten Durchgangs rechnet ComfyUI genauso schnell.', 'ComfyUI computes the small steps of the first pass just as fast.')
    : t('So kleine Formate rechnet ComfyUI in den Schritten genauso schnell.', 'At sizes this small ComfyUI computes the steps just as fast.'),
  triton: t('In der Umgebung von ComfyUI fehlt Triton.', 'Triton is missing in the environment of ComfyUI.'),
  check: t('Die Probe gegen ComfyUI passte nicht, deshalb rechnete ComfyUI.', 'The check against ComfyUI did not match, so ComfyUI computed.'),
  slower: t('Auf dieser Karte ist ComfyUI schneller.', 'On this card ComfyUI is faster.'),
  memory: t('Der Grafikspeicher reichte für sie nicht.', 'The graphics memory was not enough for them.'),
  other: t('Zu diesem Lauf passten sie nicht, den Grund nennt das Protokoll von ComfyUI.', 'They did not fit this run, the log of ComfyUI names the reason.'),
} as Record<string, string>)[k.why ?? ''] ?? ''

/** Ausführlich, für Tooltip und Clip-Info: was mit ihnen gerechnet ist und warum der Rest nicht */
export function kernelsLong(k: OwnKernels): string {
  if (k.off) return t('abgewählt, ComfyUI rechnete auf seinem Weg', 'switched off, ComfyUI computed its own way')
  const own = [
    k.steps === 'own' ? t('Schritte', 'steps') : k.steps === 'part' ? t('ein Teil der Schritte', 'part of the steps') : '',
    k.decode === 'own' ? t('Dekodieren', 'decoding') : '',
  ].filter(Boolean)
  const what = own.length ? own.join(t(' und ', ' and ')) : t('keine, ComfyUI rechnete', 'none, ComfyUI computed')
  const why = reason(k)
  return why ? `${what}. ${why}` : what
}

export const kernelsTitle = (k: OwnKernels): string => `${kernelsLabel()}: ${kernelsLong(k)}`

/** Marke am laufenden Schritt */
export function KernelBadge({ stage }: { stage?: string | null }) {
  if (!withKernels(stage)) return null
  return (
    <span className="own-kernels" title={t('Dieser Schritt rechnet gerade mit den eigenen Rechenkernen von NVAI-open (Triton).', 'This step is computing with the own compute kernels of NVAI-open (Triton) right now.')}>
      Triton
    </span>
  )
}

/** Am fertigen Ergebnis: kurz, mit Erklärung im Tooltip */
export function KernelNote({ kernels, chip = false }: { kernels?: OwnKernels; chip?: boolean }) {
  if (!kernels) return null
  return <span className={chip ? `own-kernels${unused(kernels) ? ' none' : ''}` : undefined} title={kernelsTitle(kernels)}>{kernelsShort(kernels)}</span>
}
