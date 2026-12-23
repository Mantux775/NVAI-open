// Welches Modell eine Art oder ein nächster Schritt braucht, und welches noch fehlt (Konzept „NVAI im Fluss“: „Fehlendes
// an Ort und Stelle“). Bevorzugt werden die Familien, die gemessen am besten sind, in der für diese Karte empfohlenen
// Fassung (ModelInfo.recommended: NVFP4 auf RTX 50, sonst INT8, über Vulkan GGUF).
import type { ModelInfo } from '../../api'
import { autoFor, byPreference, type Purpose } from '../../families'

export type GenMode = 'image' | 'audio' | 'speech' | 'video' | '3d' | 'restore'

/** Wofür ein Reiter Modelle sucht, der wichtigste Zweck zuerst (families.ts). Restaurieren: Bildmodelle, die per Referenz
 *  bearbeiten, wie bei den Startbildern (FLUX 3); fitsMode lässt nur passende durch. */
export const MODE_PURPOSES: Record<GenMode, Purpose[]> = {
  image: ['image'],
  video: ['video'],
  audio: ['music', 'sfx'],
  speech: ['speech'],
  '3d': ['3d'],
  restore: ['start_images'],
}

/** Passt das Modell zum Reiter? Restaurieren nimmt Bildmodelle, die per Referenzbild bearbeiten (keine Stilvorlagen). */
export function fitsMode(m: ModelInfo, mode: GenMode): boolean {
  if (mode === 'restore') {
    return m.kind === 'image' && (m.features?.references ?? 0) > 0 && m.features?.reference_kind !== 'style'
      && m.features?.restore !== false
  }
  return m.kind === mode
}

/** „Aktivieren“ unter Modelle ({kind, id}): Generieren nimmt das Modell gleich, auch wenn dort schon eines gewählt war */
export const MODEL_ACTIVATED = 'nvai-model-activated'

/** Das geladene, lauffähige Modell, das `pred` erfüllt und für den Zweck am weitesten vorn steht */
export function pickRunnable(models: ModelInfo[], pred: (m: ModelInfo) => boolean, purpose?: Purpose):
  ModelInfo | undefined {
  return models.filter((m) => pred(m) && m.runnable && m.usable !== false).sort(byPreference(purpose))[0]
}

/** Je Familie, die NVAI-open für den Zweck von selbst nimmt, das noch nicht geladene Modell, das `pred` erfüllt: die hier
 *  empfohlene Fassung, sonst ein angefangener Download; keins, wenn von der Familie schon eine Fassung da ist */
function missingOf(models: ModelInfo[], pred: (m: ModelInfo) => boolean, purpose: Purpose): ModelInfo[] {
  const own = models.filter((m) => pred(m) && autoFor(m, purpose) && m.usable !== false && !m.custom)
  const loaded = new Set(own.filter((m) => m.installed).map((m) => m.family))
  const byFamily = new Map<string, ModelInfo>()
  for (const m of own.filter((x) => !loaded.has(x.family)).sort(byPreference(purpose))) {
    const have = byFamily.get(m.family)
    if (!have || (!have.recommended && !have.partially_installed && m.partially_installed)) byFamily.set(m.family, m)
  }
  return [...byFamily.values()].sort(byPreference(purpose))
}

/** Das Modell, das man für den Zweck laden müsste, solange von seiner Familie noch keine Fassung da ist */
export function pickMissing(models: ModelInfo[], pred: (m: ModelInfo) => boolean, purpose: Purpose):
  ModelInfo | undefined {
  return missingOf(models, pred, purpose)[0]
}

/** Fehlende Modelle für die Modellwahl eines Reiters: je Familie die passende Fassung, solange von der Familie noch keine
 *  geladen ist; nur hier empfohlene (bei 3D ist keins eigens empfohlen, dann alle) */
export function missingChoices(models: ModelInfo[], mode: GenMode): ModelInfo[] {
  const any = models.some((m) => fitsMode(m, mode) && m.recommended)
  const out = MODE_PURPOSES[mode].flatMap((p) => missingOf(models, (m) => fitsMode(m, mode), p))
  return out.filter((m, i) => (m.recommended || !any) && out.findIndex((x) => x.id === m.id) === i)
}

/** Art des Auftrags (Job.kind) → Reiter, in dem er hingehört */
const MODE_OF_KIND: Record<string, GenMode> = {
  txt2img: 'image', img2img: 'image', character_sheet: 'image', txt2video: 'video', img2video: 'video', video_upscale: 'video',
  video_finalize: 'video', video_edit: 'video', text_restore: 'video', ripple: 'video',
  txt2audio: 'audio', tts: 'speech', img23d: '3d', restore: 'restore', talking_photo: 'speech',
}

/** Der Reiter zu einem Auftrag. Greenscreen und „Gesicht nachrechnen“ gibt es für Bild und Video: Dort entscheidet das
 *  Ergebnis, vorher die Angabe im Auftrag (bis 1.9.15 blieb „Zeigen“ bei diesen und den neueren Arten im alten Reiter, der
 *  gezeigte Clip stand dann etwa unter „Audio“). */
export function modeOfJob(job: { kind: string; params?: Record<string, unknown> }, result?: { kind: string; filename?: string }): GenMode | undefined {
  const known = MODE_OF_KIND[job.kind]
  if (known) return known
  if (job.kind !== 'greenscreen' && job.kind !== 'face_fix') return undefined
  if (result) return result.kind === 'video' || /\.(mp4|mov|mkv|webm|avi|m4v)$/i.test(result.filename ?? '') ? 'video' : 'image'
  return job.params?.output === 'video' ? 'video' : 'image'
}
