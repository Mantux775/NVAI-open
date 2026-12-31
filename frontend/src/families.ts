// Welches Modell NVAI-open von selbst nimmt: Rang und Eignung je Zweck kommen seit 1.9.16 mit jedem Modell vom Server
// (ModelInfo.rank und .auto_for, registry.set_ranks). So wählen Generieren, Studio, Willkommen, beide Assistenten und
// Agenten dasselbe; vorher führte jede Stelle ihre eigene Liste, und auf manchen Karten widersprachen sie sich.
import type { ModelInfo } from './api'

export type Purpose = 'image' | 'start_images' | 'video' | 'speaking' | 'music' | 'sfx' | 'speech' | '3d' | 'photo'

/** Nimmt NVAI-open das Modell für diesen Zweck von selbst? Entwurfs- und Base-Fassungen und unbekannte Familien nicht. */
export const autoFor = (m: ModelInfo, purpose: Purpose): boolean => !!m.auto_for?.includes(purpose)

/** Rang für den Zweck, je kleiner, desto eher: Empfohlenes zuerst, dann was hier flott genug rechnet, dann die Familie.
 *  Ohne Zweck zählt nur, ob das Modell hier empfohlen ist. */
export const rankOf = (m: ModelInfo, purpose?: Purpose): number =>
  (purpose ? m.rank?.[purpose] ?? 1e6 : Number(!m.recommended))

/** Sortierung nach dem Rang; bei Gleichstand bleibt die Reihenfolge der Liste */
export const byPreference = (purpose?: Purpose) => (a: ModelInfo, b: ModelInfo): number =>
  rankOf(a, purpose) - rankOf(b, purpose)

/** Videomodelle, die den Ton mit dem Bild erzeugen (Zwilling: studio.SOUND_FAMILIES und wizard.SOUND_FAMILIES) */
export const SOUND_FAMILIES = new Set(['ltx25', 'ltx25_gguf', 'ltx23', 'kandinsky6', 'minimax_h3', 'minimax_h3_fast', 'minimax_h3_ref2va', 'minimax_h3_tiny', 'magi2'])
export const makesSound = (m?: ModelInfo | null): boolean => !!m && SOUND_FAMILIES.has(m.family)

/** Das Modell für „jemand im Bild spricht eine Aufnahme“ (LongCat-Video-Avatar, seit 1.12.0), wenn NVAI-open es für diese Karte empfiehlt */
export const speakingModel = (models: ModelInfo[]): ModelInfo | undefined => models
  .filter((m) => m.features?.needs_sound && m.usable !== false && m.recommended && autoFor(m, 'speaking')).sort(byPreference('speaking'))[0]

/** Schreibt der Rechner Texte (Prompt ausbauen, Foto und Stil beschreiben)? Bilder, Ton und 3D macht der Upsampler von
 *  FLUX 3, Videos auch das unveränderte Qwen3.5-9B oder Qwen3-VL-4B aus FLUX 3 und Krea 2, MiniMax nur das große davon
 *  (jobs.text_writer) */
export const canExpandPrompt = (models: ModelInfo[], kind: 'image' | 'video' | 'minimax' = 'image'): boolean => models.some((m) => m.usable !== false && m.files.some((f) =>
  f.installed && (f.file.includes('upsampler') || (kind !== 'image' && f.file.includes('qwen3.5_9b_w4a8'))
    || (kind === 'video' && /(^|\/)qwen3vl_4b[^/]*\.safetensors$/.test(f.file)))))
