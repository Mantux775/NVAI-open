// Ein Auftrag, wie ihn der große Knopf oder ein nächster Schritt abschickt: die Art (wie /api/estimate sie kennt) und
// genau seine Parameter. Dieselben Parameter gehen in die Schätzung (Konzept „NVAI im Fluss“: „Ehrliche Zeit“), damit
// die Zeit am Knopf zu dem passt, was wirklich läuft.
import {
  api, type Asset, type AudioParams, type ImageParams, type Job, type Mesh3DParams, type ModelInfo, type RestoreParams,
  type SpeechParams, type TalkingPhotoParams, type VideoEditBody, type VideoParams,
} from '../../api'
import type { EstimateItem } from '../estimate'

export type Plan =
  | { kind: 'txt2img'; params: ImageParams }
  | { kind: 'restore'; params: RestoreParams }
  | { kind: 'tts'; params: SpeechParams }
  | { kind: 'talking_photo'; params: TalkingPhotoParams }
  | { kind: 'txt2audio'; params: AudioParams }
  | { kind: 'txt2video'; params: VideoParams }
  | { kind: 'img23d'; params: Mesh3DParams }
  | { kind: 'video_upscale'; params: { asset_id: string; model_id?: string | null; project_id?: string | null } }
  | { kind: 'video_finalize'; params: { asset_id: string; lips?: boolean; project_id?: string | null } }
  | { kind: 'face_fix'; params: { asset_id: string; reference_asset_id?: string | null; project_id?: string | null
      method?: 'photo' | 'video'; region?: 'auto' | 'mouth' | 'face' } }
  | { kind: 'video_edit'; params: VideoEditBody }
  | { kind: 'text_restore'; params: { asset_id: string; reference_asset_id: string; mask_asset_id?: string | null; project_id?: string | null
      search_boxes?: Record<string, number[]> | null; soften?: number; replace?: 'label' | 'print only' | 'whole area' } }

export function sendPlan(p: Plan): Promise<Job> {
  switch (p.kind) {
    case 'txt2img': return api.generateImage(p.params)
    case 'restore': return api.restoreImage(p.params)
    case 'tts': return api.generateSpeech(p.params)
    case 'talking_photo': return api.talkingPhoto(p.params)
    case 'txt2audio': return api.generateAudio(p.params)
    case 'txt2video': return api.generateVideo(p.params)
    case 'img23d': return api.generate3D(p.params)
    case 'video_upscale': return api.upscaleVideo(p.params)
    case 'video_finalize': return api.finalizeVideo(p.params)
    case 'face_fix': return api.faceFix(p.params)
    case 'text_restore': return api.textRestore(p.params)
    case 'video_edit': return api.videoEdit(p.params)
  }
}

// Texte ändern die Rechenzeit nicht: ohne sie fragt die Seite nicht bei jedem Tastendruck neu
const TEXT_KEYS = new Set(['prompt', 'negative_prompt', 'text', 'voice', 'voice_text', 'notes', 'audio_prompt'])

/** Platzhalter für eine leere Stelle in einer Liste fester Länge (der Server antwortet mit „keine Zahl“) */
export const NO_ITEM: EstimateItem = { kind: 'none', params: {} }

export function estimateItem(p: Plan | null | undefined): EstimateItem {
  if (!p) return NO_ITEM
  const params: Record<string, unknown> = {}
  for (const [k, v] of Object.entries(p.params as unknown as Record<string, unknown>)) {
    if (!TEXT_KEYS.has(k)) params[k] = v
  }
  // Sprechendes Foto: die Länge des Textes bestimmt die Zeit (gerundet, damit nicht jeder Tastendruck neu fragt)
  // auf 20 gerundet, damit nicht jeder Tastendruck fragt; mindestens 20 (seit 1.8.1: kurze Texte ergaben 0, keine Zahl)
  if (p.kind === 'talking_photo' && p.params.text) params.text_chars = Math.max(20, Math.round(p.params.text.length / 20) * 20)
  return { kind: p.kind, params }
}

/** Parameter eines fertigen Auftrags für einen neuen Lauf desselben Auftrags (Varianten): das Projekt wie beim
 *  Abschicken (der Server speichert es als studio_project), neuer Seed */
export function rerunParams(job: Job, extra: Record<string, unknown> = {}): Record<string, unknown> {
  const { studio_project: project, ...rest } = job.params ?? {}
  return { ...rest, project_id: project ?? null, seed: null, ...extra }
}

/** Änderungsgrad (denoise) beim Fertigstellen eines Jeveration-Entwurfs: gemessen (29.11.2026) blieben Anordnung und Licht, der
 *  Blickwinkel in 4 von 6 Bildern, die Schrift wurde in 5 von 6 richtig; bei 0,70 fiel ein Deckel weg, bei 0,85 wechselte
 *  der Blickwinkel. */
export const FINISH_DENOISE = 0.55

/** „⇧ Fertigstellen“ (Jeveration, seit 1.2.0): der gewählte
 *  Entwurf als Startbild (Bild zu Bild) für ein großes Bildmodell in 1024 × 1024, gleicher Prompt, neuer Seed. Mit
 *  einer Turbo-LoRA (features.speed, Wuli Turbo für Qwen-Image-2512) deren Schritte und CFG: 4 Schritte statt 50. */
export function finishPlan(job: Job, asset: Asset, model: ModelInfo, lora: ModelInfo | undefined,
  projectId: string | null): Plan {
  const speed = lora?.features?.speed
  const params: Record<string, unknown> = {
    model_id: model.id, prompt: String(job.params?.prompt ?? asset.prompt ?? ''), negative_prompt: '',
    width: 1024, height: 1024, batch_size: 1, seed: null, image_asset_id: asset.id, denoise: FINISH_DENOISE,
    loras: lora ? [{ model_id: lora.id, strength: lora.features?.strength ?? 1.0 }] : [],
    ...(speed ? { steps: speed.steps, cfg: speed.cfg } : {}),
    recommended: false, project_id: projectId,
  }
  return { kind: 'txt2img', params: params as unknown as ImageParams }
}

/** Ab dieser Kartengröße (GB) schlägt „Final“ die volle Länge vor; darunter gilt die gemessene Grenze final_max_frames
 *  (MiniMax H3 „Bestes Bild“ auf 16 GB: 243 Bilder am Stück in ComfyUI, 175 mit tela). Größere Karten sind nicht gemessen. */
export const FINAL_FULL_LENGTH_GB = 23

/** Finalformat im Seitenverhältnis des Entwurfs (seit 1.9.16; vorher wurde hochkant und quadratisch bei LTX-2.5 quer):
 *  16:9 und 9:16 das Format des Modells, sonst so viele Bildpunkte auf seinem Raster von 64. MiniMax „Bestes Bild“ nimmt
 *  die Größe nur als Seitenverhältnis und rechnet rund 2 MP. */
export function finalSize(w: number, h: number, final: { w: number; h: number; quality?: string }): { width: number; height: number } {
  const ratio = Math.max(w, h) / Math.max(1, Math.min(w, h))
  if (!h || Math.abs(ratio / (final.w / final.h) - 1) < 0.06) return h > w ? { width: final.h, height: final.w } : { width: final.w, height: final.h }
  if (final.quality === 'refine') return { width: w, height: h }
  const k = Math.min(final.w / Math.max(w, h), Math.sqrt((final.w * final.h) / (w * h)))
  const side = (x: number) => Math.max(256, Math.floor((x * k + 1) / 64) * 64)
  return { width: side(w), height: side(h) }
}

/** Ein Entwurf aus der ersten Stufe (seit 1.10.0): welche Größe der fertige Clip bekommt; null für alles andere */
export function stagedDraft(asset: Asset | null | undefined): { width: number; height: number } | null {
  const d = asset?.meta?.draft as { width?: number; height?: number; request?: unknown } | undefined
  return asset?.kind === 'video' && d?.request && d.width && d.height ? { width: d.width, height: d.height } : null
}

/** „⇧ Final“ für einen Entwurf im kleinen Format (seit 1.10.0 nur noch, wo der Weg keine erste Stufe hat, und für ältere
 *  Entwürfe; Nutzer 27.11.2026: „schnell 768, dann 1080 final rechnen, als empfehlung“): derselbe Auftrag im
 *  Finalformat des Modells (features.draft_final) mit dem Seed des Entwurfs; DFR nur, wenn das Modell es gerade kann.
 *  Gibt null zurück, wenn das Video schon im Finalformat ist oder das Modell kein Entwurf/Final kennt; `capped` nennt
 *  die gekürzte Bildzahl, wenn die Karte für die volle Länge in 1080p zu klein ist. */
export function finalPlan(job: Job, asset: Asset, model: ModelInfo | undefined, vramMb: number):
  { plan: Plan; capped: number | null } | null {
  const df = model?.features?.draft_final
  const w = Number(asset.meta?.width) || 0
  if (!df || job.kind !== 'txt2video' || stagedDraft(asset) || !w || Math.max(w, Number(asset.meta?.height) || 0) >= df.final.w) return null
  // Ein verlängertes Video behält das Format seiner Vorlage: Ein zweiter Lauf käme genauso heraus
  if (job.params?.extend_asset_id) return null
  // Über dem, was auf dieser Karte sicher läuft (Radeons: LTX-2.5 bis 1280 × 704), nicht anbieten
  const max = model?.features?.size_caution?.max
  if (max && df.final.w * df.final.h > max[0] * max[1]) return null
  const frames = Number(job.params?.frames) || 0
  const limit = vramMb / 1024 >= FINAL_FULL_LENGTH_GB ? 0 : df.final_max_frames ?? 0
  const capped = limit && frames > limit ? limit : null
  // Endbild, Schleife, Layout und Anschluss rechnet LTX-2.5 ohne DFR (bis 1.9.15 brach „⇧ Final“ dort ab)
  const plain = ['loop', 'end_image_asset_id', 'guide_asset_id'].some((k) => job.params?.[k])
  const quality = df.final.quality === 'dfr' && (!model?.features?.dfr || plain) ? 'standard' : df.final.quality
  const size = finalSize(w, Number(asset.meta?.height) || 0, df.final)
  const params = rerunParams(job, {
    ...size,
    seed: asset.meta?.seed ?? null, recommended: false,
    ...(quality ? { quality } : {}), ...(capped ? { frames: capped } : {}),
  })
  return { plan: { kind: 'txt2video', params: params as unknown as VideoParams }, capped }
}

/** „⟳ Varianten“: derselbe Auftrag noch einmal mit neuem Seed; Bilder und Fotos gleich `count`-mal (Fotos höchstens
 *  4), Ton und Stimme einmal. Andere Arten bieten keine Varianten. */
export function rerunPlan(job: Job, count: number): Plan | null {
  switch (job.kind) {
    case 'txt2img':
      return { kind: 'txt2img', params: rerunParams(job, { batch_size: count }) as unknown as ImageParams }
    case 'restore':
      return { kind: 'restore', params: rerunParams(job, { batch_size: Math.min(4, count) }) as unknown as RestoreParams }
    case 'txt2audio':
      return { kind: 'txt2audio', params: rerunParams(job) as unknown as AudioParams }
    case 'tts':
      return { kind: 'tts', params: rerunParams(job) as unknown as SpeechParams }
    default:
      return null
  }
}
