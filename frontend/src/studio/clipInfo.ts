// Womit ein Clip gerechnet ist, für die Klammer neben seinem Namen in den Eigenschaften (Nutzer 24.12.2026: „rechts neben dem
// clip namen in klammern die auflösung und quallität, mit wechchem model und ein paar haumteinstellungen“).
import type { StudioProject } from '../api'
import { kernelsOf, kernelsShort, kernelsTitle } from '../components/ownKernels'
import { t } from '../i18n'
import { decimal } from './time'

type ClipAsset = StudioProject['assets'][string]

const quality = (q: string): string | undefined => ({
  draft: t('Entwurf', 'draft'),
  standard: t('Standard', 'standard'),
  dfr: t('beste Qualität, DFR', 'best quality, DFR'),
  one: t('ein Durchgang', 'one pass'),
  refine: t('Bestes Bild', 'best picture'),
  full: t('Bestes Bild, finalisiert', 'best picture, finalized'),
} as Record<string, string>)[q]

const edit = (e: string): string => ({
  print: t('Druck wiederhergestellt', 'print restored'),
  face: t('Gesicht nachgerechnet', 'face recomputed'),
  upscale: t('hochskaliert', 'upscaled'),
  ripple: 'Ripple',
  greenscreen: 'Greenscreen',
  restore: t('geschärft', 'sharpened'),
  swap: t('im Video getauscht', 'swapped in the video'),
} as Record<string, string>)[e] ?? e

const size = (w: number, h: number) => `${w} × ${h}`
const lora = (l: { name: string; strength?: number }) => l.name + (l.strength !== undefined ? ` ${decimal(String(l.strength))}` : '')

function steps(m: NonNullable<ClipAsset['made']>): string[] {
  if (!m.steps) return []
  return [m.steps2 ? t(`${m.steps} + ${m.steps2} Schritte`, `${m.steps} + ${m.steps2} steps`) : t(`${m.steps} Schritte`, `${m.steps} steps`)]
}

/** Auflösung, Qualität, Modell und Haupteinstellungen, in dieser Reihenfolge; nur, was bekannt ist */
export function clipFacts(a: ClipAsset | undefined): string[] {
  if (!a) return []
  const m = a.made ?? {}
  const own = kernelsOf(m)
  return [
    ...(a.width && a.height && a.kind !== 'audio' ? [size(a.width, a.height)] : []),
    ...(m.quality ? [quality(m.quality) ?? ''] : m.hires ? [t('zwei Durchgänge', 'two passes')] : []),
    ...(m.model ? [m.model] : []),
    ...(m.remote ? [`Remote: ${m.remote}`] : []),
    ...(m.first ? [t(`1. Durchgang ${size(...m.first)}`, `first pass ${size(...m.first)}`)] : []),
    ...steps(m),
    ...(own ? [kernelsShort(own)] : []),
    ...(m.cfg && m.cfg !== 1 ? [`CFG ${decimal(String(m.cfg))}`] : []),
    ...(a.fps && a.kind === 'video' ? [`${decimal(String(Math.round(a.fps * 100) / 100))} fps`] : []),
    ...(m.loras ?? []).map((l) => `LoRA ${lora(l)}`),
    ...(m.seed ? [`Seed ${m.seed}`] : []),
    ...(m.edits ?? []).map(edit),
    ...(m.upload ? [t('hochgeladen', 'uploaded')] : []),
  ].filter(Boolean)
}

/** Alles als Tooltip, dazu voller Modellname und Rechenweg */
export function clipFactsTitle(a: ClipAsset | undefined): string {
  const m = a?.made ?? {}
  const own = kernelsOf(m)
  return [
    clipFacts(a).join(' · '),
    m.model_full ? `${t('Modell', 'Model')}: ${m.model_full}` : '',
    m.engine ? `${t('Gerechnet mit', 'Rendered with')}: ${m.engine === 'comfyui' ? 'ComfyUI' : m.engine}` : '',
    own ? kernelsTitle(own) : '',
    m.remote ? t(`Auf der Remote-GPU „${m.remote}“ gerechnet${m.remote_gpu ? ` (${m.remote_gpu})` : ''}`, `Rendered on the remote GPU “${m.remote}”${m.remote_gpu ? ` (${m.remote_gpu})` : ''}`) : '',
    m.final ? t('Aus einem Entwurf fertig gerechnet', 'Finished from a draft') : '',
    m.upload && !m.model ? t('Hochgeladen; womit gerechnet wurde, ist nicht bekannt', 'Uploaded; what it was rendered with is not known') : '',
  ].filter(Boolean).join('\n')
}
