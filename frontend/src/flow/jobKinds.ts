// Auftragsarten an einer Stelle (seit 1.9.16): in welcher Schlange sie laufen, ob sie vorziehen, wie sie heißen. Zwilling
// von IO_KINDS, RENDER_KINDS und SHORT_KINDS in server/nvai/jobs.py und JobKind in schemas.py. Vorher führten Auftragsleiste
// und Fortschritt je eine eigene Liste, und „Im Video tauschen“, Ripple und die Ton-Forensik zählten nicht zur Restzeit.
import { t } from '../i18n'

/** Laufen in eigenen Schlangen neben der Grafikkarte (Downloads, Export und was nur den Prozessor braucht) */
const OTHER_QUEUES = new Set(['download', 'studio_export', 'vhs_clean', 'text_restore', 'greenscreen'])
/** Kurze Aufträge ziehen in der Schlange der Grafikkarte an langen vorbei (seit 1.9.2) */
const SHORT_KINDS = new Set(['txt2img', 'restore', 'txt2audio', 'tts', 'expand_prompt', 'img23d', 'character_sheet'])

export const usesGpuQueue = (kind: string) => !OTHER_QUEUES.has(kind)
export const isShortKind = (kind: string) => SHORT_KINDS.has(kind)

const LABEL: Record<string, [string, string]> = {
  txt2img: ['Bild', 'Image'],
  img2img: ['Bild', 'Image'],
  txt2video: ['Video', 'Video'],
  img2video: ['Video', 'Video'],
  txt2audio: ['Ton', 'Sound'],
  tts: ['Stimme', 'Voice'],
  img23d: ['3D-Modell', '3D model'],
  restore: ['Foto restaurieren', 'Restore photo'],
  video_upscale: ['Video hochskalieren', 'Upscale video'],
  video_finalize: ['Video finalisieren', 'Finalize video'],
  video_edit: ['Im Video tauschen', 'Swap in the video'],
  talking_photo: ['Sprechendes Foto', 'Talking photo'],
  singing: ['Gesang', 'Singing'],
  face_fix: ['Gesicht nachrechnen', 'Recompute face'],
  character_sheet: ['Charakterblatt', 'Character sheet'],
  text_restore: ['Produktdruck wiederherstellen', 'Restore product print'],
  greenscreen: ['Greenscreen', 'Green screen'],
  ripple: ['Montage auf den Clip übertragen', 'Carry the composite over the clip'],
  expand_prompt: ['Prompt ausbauen', 'Expand prompt'],
  studio_export: ['Export', 'Export'],
  vhs: ['VHS', 'VHS'],
  vhs_clean: ['VHS-Band säubern', 'Clean VHS tape'],
  lora_train: ['LoRA-Training', 'LoRA training'],
  lora_test: ['LoRA-Probebilder', 'LoRA test images'],
  lora_dataset: ['LoRA-Datensatz', 'LoRA dataset'],
  lora_setup: ['LoRA-Training einrichten', 'Set up LoRA training'],
  download: ['Download', 'Download'],
}

/** Was der Text-Auftrag (expand_prompt) wirklich schreibt, nach seinem Ziel; sein Prompt ist dann eine lange Anweisung an das Sprachmodell */
const TEXT_TASK: Record<string, [string, string]> = {
  outline: ['Szenen vorschlagen', 'Suggest the scenes'],
  storyboard: ['Drehbuch schreiben', 'Write the storyboard'],
  social: ['Begleittext schreiben', 'Write the caption'],
  social_translate: ['Begleittext übersetzen', 'Translate the caption'],
}

/** Name eines Text-Auftrags, der keinen Prompt ausbaut, sonst undefined */
export function textTaskLabel(kind: string, target: unknown): string | undefined {
  const l = kind === 'expand_prompt' ? TEXT_TASK[String(target ?? '')] : undefined
  return l && t(l[0], l[1])
}

/** Name einer Auftragsart */
export function jobKindLabel(kind: string): string {
  const l = LABEL[kind]
  if (l) return t(l[0], l[1])
  return kind.startsWith('audio_') ? t('Ton-Forensik', 'Audio forensics') : kind
}
