// Duenner Typ-Layer ueber die REST-API. Spiegelt server/nvai/schemas.py.

import { decimal, getLang, t } from './i18n'
import type { Estimate } from './flow/estimate'

export type JobStatus = 'queued' | 'running' | 'done' | 'error' | 'cancelled'
export type AssetKind = 'image' | 'audio' | 'video' | 'mesh' | 'upload'
/** 'controlnet' erzeugt nichts eigenstaendig — es ist ein Zusatz zum Bild-Modus. Ebenso 'upscale'
 * (SeedVR2): es schärft beim Restaurieren; 'video_upscale' (RelayVSR, seit 0.5.23) verdoppelt fertige Videos. */
export type ModelKind = 'image' | 'audio' | 'speech' | 'video' | '3d' | 'controlnet' | 'lora' | 'upscale' | 'interpolate'
  | 'video_upscale' | 'talking_photo' | 'singing'

/** Eine LoRA beim Generieren: Katalog-ID (kind 'lora') und Stärke. */
export interface LoraRef {
  model_id: string
  strength: number
}
/** Die vier Modi, die wirklich etwas erzeugen. */
export type GenKind = 'image' | 'audio' | 'speech' | 'video' | '3d'
// Wofür "Prompt ausbauen" schreibt (server/nvai/prompt_targets.py)
export type ExpandTarget = 'image' | 'video' | 'video_sound' | 'video_multishot' | 'video_start' | 'scene' | 'scene_silent' | 'sfx' | 'music' | 'music_sa3' | '3d' | 'translate' | 'minimax' | 'describe' | 'style'

export interface Job {
  id: string
  kind: string
  status: JobStatus
  progress: number
  stage: string
  params: Record<string, any>
  asset_ids: string[]
  error: string | null
  created_at: number
  started_at: number | null
  finished_at: number | null
  /** Seit 1.6.0: von einem Absturz, Stromausfall oder Neustart unterbrochen (bis fortgesetzt oder verworfen) */
  interrupted?: boolean
  /** Seit 1.6.0, bei abgebrochenen und fehlgeschlagenen: neu starten (retry) oder mit Zwischenstand fortsetzen */
  resume?: JobResume | null
}

/** Schalter für INT8-Attention im Klappmenü der Speicher-Anzeige (seit 1.6.0); ein Schalter erscheint nur, wenn supported */
export interface AttentionState {
  radeon: { supported: boolean; arch: string | null; label: string; on: boolean }
  images: { supported: boolean; on: boolean; available_with_radeon: boolean }
  /** Speicherreserve (seit 1.9.5): --vram-headroom in comfy_start.json; pending = ComfyUI startet vor dem nächsten
   *  GPU-Auftrag damit neu */
  headroom?: { supported: boolean; on: boolean; gb: number; pending: boolean }
  /** Eigene Rechenkerne auf einer Radeon ab RDNA 3 (seit 1.18.0). pending: NVAI-open prüft sie vor dem nächsten Clip von
   *  LTX-2.5 auf der Karte; failed: dort nicht bestanden, reason nennt den Grund (englisch), ComfyUI rechnet wie bisher.
   *  blocks: auch die Kerne der Rechenschritte sind frei, sonst nur das Dekodieren */
  kernels?: { supported: boolean; on: boolean; status: 'off' | 'pending' | 'ok' | 'failed'; blocks: boolean; reason: string | null }
}

/** Fortsetzen eines Auftrags (seit 1.6.0): ohne stages von vorn mit denselben Einstellungen und demselben Seed */
export interface JobResume {
  retry: boolean
  /** gesicherte Stufen, etwa ["s1"] */
  stages?: string[]
  /** die letzte gesicherte Stufe als „1/2“ */
  label?: string
  at?: number
  bytes?: number
}

/** Antwort von api.referenceStills (seit 1.9.14) */
export interface ReferenceStills {
  assets: Asset[]
  stills: { asset_id: string; time: number; eyes?: number | null; yaw?: number | null; frontal?: boolean | null
    eyes_open?: boolean | null }[]
  with_face: number
  looked: number
  duration?: number | null
  width?: number
  height?: number
}

export interface Asset {
  id: string
  job_id: string | null
  kind: AssetKind
  /** relativ zum Asset-Ordner; seit 0.5.15 auch in einem Projektordner (Studio/<Name>/…) */
  filename: string
  /** der Ordner, '' = oberste Ebene (Verlauf) */
  folder?: string
  url: string
  thumb_url: string | null
  prompt: string
  model_id: string
  meta: Record<string, any>
  created_at: number
  /** in Listen: die Datei gibt es nicht mehr (seit 1.9.16) */
  missing?: boolean
}

/** Adresse einer Asset-Datei unter /files/, je Abschnitt kodiert (Projektnamen mit Leerzeichen, Umlauten, #). */
/** Bild eines LoRA-Datensatzes (datasets/<id>/<datei>) oder Probebild eines Trainings (runs/<id>/test/<datei>) */
export function loraFileUrl(area: 'datasets' | 'runs', item: string, name: string): string {
  return `/api/lora-train/files/${area}/${encodeURIComponent(item)}/${name.split('/').map(encodeURIComponent).join('/')}`
}

export function fileUrl(name: string): string {
  return '/files/' + name.split('/').map(encodeURIComponent).join('/')
}

/** Ein Projektordner im Material (GET /api/folders) */
export interface AssetFolder {
  path: string
  name: string
  items: number
  updated_at: number | null
  project_id: string | null
  project_name: string | null
}

export interface ModelFile {
  repo: string
  file: string
  target: string
  installed: boolean
  local_path: string | null
  size_gb: number | null
  /** Zusatzfunktion, die diese Datei freischaltet (z. B. "dfr"); null = Pflichtdatei */
  optional?: string | null
}

/** Ein mitgeladenes Teil eines Modells (components.py): commercial true, false oder 'region' (nur in manchen
 *  Ländern); differs: die Lizenz weicht von der des Modells ab */
export interface ModelComponent {
  part: string
  part_label: string
  name: string
  license: string
  commercial: boolean | 'region'
  url: string
  note?: string
  optional?: string
  differs: boolean
}

export interface ModelInfo {
  id: string
  name: string
  kind: ModelKind
  family: string
  workflow: string | null
  files: ModelFile[]
  size_gb: number
  vram_gb: number
  license: string
  commercial_ok: boolean
  /** Mitgeladene Teile anderer Hersteller mit ihrer Lizenz (seit 1.8.3): Text-Encoder, VAE, LoRA */
  components?: ModelComponent[]
  /** Gesetzt, wenn vor dem Einsatz etwas zu beachten ist (z. B. Lizenzausschluss). */
  warning: string
  /** Harte Lizenzgrenze (ganze Länder ausgeschlossen): rote Marke am Modell, die Warnung steht immer sichtbar. */
  license_badge?: string
  /** Rote Marke an jedem Ergebnis dieses Modells (Verlauf, Studio), z. B. „Nicht veröffentlichen“. */
  output_badge?: string
  /** Eigene Genehmigung für die Lizenz bestätigt (Haken unter „Modelle“): Warnung und rote Marken entfallen. */
  license_confirmed?: boolean
  best_for: string
  description: string
  pros: string[]
  cons: string[]
  /** Name der Remote-GPU, auf der dieses Modell gerade rechnet (seit 1.12.0); leer = dieser PC. installed meint dann sie. */
  remote?: string
  installed: boolean
  partially_installed: boolean
  disk_gb: number
  runnable: boolean
  /** seit 1.12.1: fehlt auf der Remote-GPU, dort liegt aber diese Fassung (INT8 statt NVFP4); damit wird gerechnet */
  instead?: string
  favorite: boolean
  /** Passt das Modell auf die erkannte Karte? 'ja' | 'knapp' | 'nein' | 'unklar' */
  fits_vram: string
  /** Für die erkannte Kartengeneration empfohlen (RTX 50: NVFP4, sonst INT8). */
  recommended: boolean
  /** seit 0.5.35: rechnet auf dieser Karte überhaupt (sonst blendet „Nur kompatible anzeigen“ es aus) */
  usable?: boolean
  /** seit 1.9.16: Rang je Zweck (families.ts), je kleiner, desto eher nimmt NVAI-open das Modell von selbst */
  rank?: Record<string, number>
  /** seit 1.9.16: die Zwecke, für die NVAI-open das Modell überhaupt von selbst nimmt */
  auto_for?: string[]
  /** Hinweis, wenn das Format auf dieser Karte nicht in Hardware rechnet. */
  gpu_note: string
  /** Zensiert oder nicht (Bild und Video); null = unbekannt. Beleg und Quelle dazu (content.py). */
  content: 'uncensored' | 'partial' | 'censored' | null
  content_note: string
  content_source: string
  /** Was das Modell beim Generieren kann — steuert die Bedienelemente (registry.features_for). */
  features: Partial<ModelFeatures>
  /** Generatoren: welche LoRA-Basen sie nehmen. LoRAs: Basis steht in family. */
  lora_bases?: string[]
  trigger?: string
  source_url?: string
  /** Gesperrte Hugging-Face-Repos des Modells und je Repo, ob der hinterlegte Token Zugriff hat. */
  gated_repos?: string[]
  gated_access?: Record<string, 'granted' | 'missing' | 'no_token' | 'unknown'>
  /** Seit 0.5.24: aus dem Nutzer-Katalog (Suche, Civitai, vom Rechner); bei LoRAs ist die Zuordnung änderbar. */
  custom?: boolean
  /** LoRA vom Rechner hinzugefügt: lässt sich nicht herunterladen, nur neu hinzufügen. */
  uploaded?: boolean
  /** Seit 1.15.0: eigene Datei auf diesem PC, sie bleibt an ihrem Platz; Löschen nimmt nur den Eintrag heraus. */
  local?: boolean
  /** Eigenes Modell: Katalogmodell, das Text-Encoder, VAE, Ablauf und Einstellungen stellt. */
  based_on?: string | null
  /** LoRAs für Wan 14B: an welchen Experten sie gehen ('high' | 'low' | 'both'); sonst leer. */
  expert?: string
  /** Seit 0.5.29: im Bereich „LoRA erstellen/Bearbeiten“ trainiert (Lauf, Zwischenstand, Epoche, Bilder, Datensatz) */
  trained?: LoraTrained | null
}

export interface LoraTrained {
  run_id: string
  checkpoint: string
  epoch: number
  images?: number
  dataset?: string
  settings?: LoraTrainSettings
}

// ---- LoRA erstellen/Bearbeiten (seit 0.5.29, server/nvai/lora_train.py)

export interface LoraTrainSettings { epochs?: number; lr?: string; rank?: number; alpha?: number; save_every?: number }

export interface LoraTrainImage {
  file: string
  caption: string
  status: 'keep' | 'reject'
  source: 'asset' | 'folder' | 'template' | string
  width: number
  height: number
  pose?: number
  model_id?: string
  license_note?: string
  /** Bild des Datensatzes, aus dem dieses entstand („weitere aus ausgewählten“) */
  ref?: string
}

/** Entwurf der Figur (Assistent): frontal und ganz, aus der Skizze und/oder der Beschreibung */
export interface LoraDraft { file: string; seed: number; from_sketch: boolean; added?: number }

export interface LoraDataset {
  id: string
  name: string
  trigger: string
  class_word: string
  notes: string
  images: LoraTrainImage[]
  template: string | null
  /** Datei, aus der die Vorlage stammt (Skizze oder Entwurf) */
  template_from?: string | null
  /** Ausgangsbild für Entwürfe: Skizze, Foto oder Bild */
  sketch?: string | null
  drafts?: LoraDraft[]
  updated?: number
  /** Hinweis nach dem Hinzufügen (abgelehnte FLUX-Bilder, entfernter Anfang der Bildbeschreibungen) */
  message?: string
}

export interface LoraDatasetSummary {
  id: string
  name: string
  trigger: string
  class_word: string
  images: number
  keep: number
  cover: string | null
  template: string | null
  sketch?: string | null
  drafts?: number
  updated?: number
}

// Bereich „Audio“ (seit 17.11.2026, Server: audio_lab.py)
export interface AudioModel {
  id: string
  label: string
  task: 'voice' | 'dialogue' | 'denoise' | 'music' | string
  license_code: string
  license_weights: string
  commercial_ok: boolean
  license_url?: string
  sample_rate: number
  stems: string[]
  vram_gb?: number
  seconds_per_minute?: number
  device?: 'cuda' | 'cpu'
  notes: string
  installed: boolean
  size_mb: number
  recommended_for: string[]
}

export interface AudioTrack {
  id: string
  name: string
  kind: 'original' | 'stem' | 'processed' | 'preview'
  frames: number
  bars: number
  peak: number
  /** Beginn in Sekunden (Vorschau eines Ausschnitts) */
  offset: number
  gain_db: number
  mute: boolean
  solo: boolean
  color: string
  op: Record<string, any> | null
  created: number
  /** Abtastrate der Spur (sonst die des Projekts) */
  sr?: number
  /** Herkunft, z. B. „VDR“ (Kanäle eines Schiffsschreibers) */
  group?: string
  /** Kanal eines Schiffsschreibers: Eingang (MIC1, VHF1), Ort an Bord, Art (MIC, VHF) */
  channel?: { input: string; position?: string; category?: string }
  /** Spektrogramm (Ton-Forensik), Stufen mit 1-, 32- und 1024-facher Spaltenbreite */
  spec?: { bins: number; hop: number; sr: number; fmax: number; levels: { factor: number; cols: number }[] }
  /** Sprachaktivität (aus dem Spektrogramm-Durchgang oder Silero VAD) */
  activity?: { method: string; rate: number; segments: number; speech_seconds: number }
  /** Sprachkarte mit Silero VAD (je 0,1 s), genauer als activity; nötig bei geschalteten VDR-Mikrofonen */
  vad?: { method: string; rate: number; speech_seconds: number; time: number }
  /** „Bester Kanal“: aus welchen Spuren gemischt */
  mix_of?: string[]
}

export interface AudioMarker { id: string; start: number; end: number; kind: 'noise' | 'keep' | 'note'; label: string; author?: string; created?: number }

export interface AudioProfile {
  id: string
  name: string
  created: number
  track: string
  metrics: { noise_reduction_db: number | null; clean_change_db: number | null; examples: number; example_seconds: number;
    clean_seconds: number; steps: number; train_seconds: number; device: string }
}

/** Fall im Papierkorb der Ton-Forensik (wiederherstellbar, bis er endgültig gelöscht wird) */
export interface AudioTrashEntry { entry: string; id: string; name: string; deleted: number; duration: number | null; tracks: number; kind: string; size: number; exists: boolean }
export interface AudioProjectSummary { id: string; name: string; duration?: number; status?: string; tracks: number; updated?: number; has_video: boolean; kind?: string; source_kind?: string }

export interface AudioProject {
  id: string
  name: string
  status: 'preparing' | 'ready' | 'error'
  error?: string | null
  source: { kind?: 'vdr' | string; name: string; asset_id?: string; path?: string; has_video?: boolean; sha256?: string; size?: number; sha256_time?: number; video?: { width: number; height: number; fps: number | null; codec: string } | null; codec?: string; container?: string; source_rate?: number; source_channels?: number }
  sample_rate?: number
  channels?: number
  duration?: number
  analysis?: { lufs: number | null; noise_floor_db: number | null; peak_db: number | null; clipped: number; levels_db?: number[]; hum?: { freq: number; db_over_floor: number; harmonics_db: number[]; present: boolean } | null }
  tracks: AudioTrack[]
  markers: AudioMarker[]
  history: Record<string, any>[]
  suggestions?: { kind: 'classic' | 'ai' | 'info'; chain?: Record<string, any>[]; task?: string; model?: string; text: string }[]
  /** gelernte Geräusche (Geräusch lernen) */
  profiles?: AudioProfile[]
  /** Ergebnis der Ton-Suche (Alarme, Piepser): Gruppen nach Tonhöhe mit ihren Stellen */
  scan?: { clusters: { freqs: number[]; freq: number; count: number; total_s: number; mean_s: number; tonality_db: number; score: number;
    events: [number, number][] }[]; events: number; seconds_scanned: number; track: string; time: number }
  job_id?: string
  updated?: number
  /** Zeitpunkt (UTC, Unix-Sekunden) von Sekunde 0, z. B. Beginn der Aufzeichnung eines Schiffsschreibers */
  time_origin?: number | null
  /** Zusammenfassung eines Schiffsschreibers (audio_vdr.py) */
  vdr?: Record<string, any>
  /** zugeordnetes Video (z. B. Bildschirmaufnahme des Wiedergabeprogramms), über den Ton ausgerichtet:
   * Video-Zeit = a · Aufnahme-Zeit + b */
  video?: { path: string; name: string; size: number; fit: { a: number; b: number }; drift_ppm: number; method?: 'clock' | 'audio';
    residual_ms: { median: number; max: number }; points: number; duration: number; time: number }
}

/** Ton-Forensik: Block der Übersetzer-Spur */
export interface TranscriptSegment {
  /** Spur von Hand festgelegt (Übersetzer-KI mit fester Spur); ein Lauf mit Automatik lässt den Block stehen */
  pinned?: boolean
  id: string
  start: number
  end: number
  track: string
  speaker: string
  kind: 'speech' | 'radio' | 'sound' | 'note'
  /** Original in der Quellsprache */
  text: string
  lang: string
  /** Übersetzung je Zielsprache */
  translation: Record<string, string>
  conf: number | null
  /** draft = Entwurf der KI, checked = von einem Menschen geprüft */
  status: 'draft' | 'checked'
  /** ai: ungeänderter Entwurf der KI (ein neuer Lauf ersetzt ihn), human: von Hand angelegt oder geändert */
  origin?: 'ai' | 'human'
  /** zweitbester Kanal (Gegenprobe) */
  second?: string | null
  note: string
  /** je Wort: Anfang, Ende, Wort, Sicherheit (min. Whisper/Omnilingual), bestätigt (Omnilingual hört dasselbe) */
  words?: [number | null, number | null, string, number, number?][]
  /** Zweitmeinung: was Omnilingual CTC 1B selbst hört */
  alt_text?: string
  /** Buchstaben-Ähnlichkeit zwischen Whisper und Zweitmeinung (0–1), null = keine brauchbare Zweitmeinung */
  second_sim?: number | null
}

export interface TranscriptDoc {
  version?: number
  source_lang: string
  target_lang: string
  speakers: { id: string; name: string; color: string }[]
  segments: TranscriptSegment[]
  runs?: Record<string, any>[]
  updated?: number
  /** womit gerechnet wurde (vom Server zusammengefasst, im Prüfpaket fest eingetragen) */
  credits?: TranscriptCredits | null
}

/** Modelle (Hersteller, Lizenz), Grafikkarten und Programmstand der Läufe der Übersetzer-Spur */
export interface TranscriptCredits {
  local: boolean
  models: { role: 'asr' | 'translate' | 'second' | 'vad' | string; id: string; name: string; by: string; license: string; license_url: string }[]
  /** festgehaltene Karten; gpus_now = Karte des Auswerte-Rechners für Läufe ohne Eintrag (unrecorded) */
  gpus: string[]
  gpus_now: string[]
  runs: number
  unrecorded: number
  programs: string[]
}

/** Daten eines Schiffsschreibers: je Sekunde ein Wert (null = keiner) */
export interface VdrSeries { t0_utc: number; dt: number; n: number; series: Record<string, { label_de: string; label_en: string; unit: string; values: (number | null)[] }> }
export interface VdrEvent { t: number; end: number | null; kind: string; label: string; detail: string; source: string }
export interface VdrImages { sources: { id: string; label: string; count: number }[]; frames: Record<string, [number, string][]> }

export interface AudioStatus {
  root: string
  models_dir: string
  env_ready: boolean
  env: string
  nvidia: boolean
  free_gb: number
  models: AudioModel[]
  recommended: Record<string, string>
  projects: AudioProjectSummary[]
  tasks: Record<string, { label: string; stems: string[] }>
  stem_labels: Record<string, string>
}

export interface AudioOp {
  kind: 'classic' | 'ai' | 'learned'
  /** bei kind = learned: das gelernte Geräusch */
  profile?: string
  track: string
  chain?: Record<string, any>[]
  model?: string
  task?: string
  params?: Record<string, any>
  region?: [number, number] | null
  name?: string
}

/** Kennung dieses Browserfensters: Es lädt bei seinen eigenen Speicher-Meldungen nicht neu */
export const CLIENT_ID = Math.random().toString(36).slice(2, 12)

/** Prüf-App (eigenständig, ohne Server): Ton, Video und Dateien kommen aus dem Fallordner. Der Haken liefert dann für
 * eine Server-Adresse eine Objekt-URL; ohne Prüf-App bleibt er leer. */
export const mediaHook: { url?: (path: string) => string | undefined } = {}
const media = (path: string): string => mediaHook.url?.(path) ?? path

export function audioSpecUrl(pid: string, tid: string, level: '0' | '1' | '2' | '3' | 'act' | 'vad'): string {
  return `/api/audio/projects/${encodeURIComponent(pid)}/spec/${encodeURIComponent(tid)}/${level}`
}

export function vdrImageUrl(pid: string, source: string, index: number): string {
  return `/api/audio/projects/${encodeURIComponent(pid)}/vdr/image/${encodeURIComponent(source)}/${index}`
}

export function audioVideoUrl(pid: string): string {
  return media(`/api/audio/projects/${encodeURIComponent(pid)}/video`)
}

export function audioSourceUrl(pid: string): string {
  return media(`/api/audio/projects/${encodeURIComponent(pid)}/source`)
}

export function audioFileUrl(pid: string, area: 'tracks' | 'peaks' | 'proxy' | 'exports' | 'data', name: string): string {
  return media(`/api/audio/projects/${encodeURIComponent(pid)}/files/${area}/${encodeURIComponent(name)}`)
}

export interface LoraCheckpoint { file: string; epoch: number; final: boolean; size_mb: number }

export interface LoraRun {
  id: string
  name: string
  trigger: string
  class_word?: string
  dataset_id?: string
  images?: number
  settings: LoraTrainSettings
  status: 'scheduled' | 'queued' | 'running' | 'done' | 'error' | 'cancelled' | string
  /** geplanter Start (Unix-Sekunden), solange status = scheduled */
  start_at?: number
  queued?: number
  started?: number
  finished?: number
  job_id?: string
  error?: string | null
  log?: string
  checkpoints: LoraCheckpoint[]
  test_prompts?: string[]
  tests: { prompts?: string[]; images?: Record<string, string[]>; time?: number; model_id?: string }
  adopted?: { checkpoint: string; model_id: string; time: number }[]
  /** Verlauf des Verlusts: [Schritt, gleitender Mittelwert] (nur in GET /runs/{id}) */
  loss?: [number, number][]
  /** während des Trainings: Stand und Tempo */
  live?: { step: number; steps: number; epoch: number; epochs: number; s_per_step: number | null; eta: string; loss: number | null; time: number } | null
  /** angeforderte Pause, solange der Lauf noch rechnet */
  pause?: 'epoch' | 'now' | null
  /** Haltepunkt zum Fortsetzen: Zustand nach dieser Epoche */
  state?: { dir: string; epoch: number; size_mb: number } | null
  epochs_done?: number
  /** Abzweigung: Epoche des Zwischenstands, ab dem es weiterging */
  epoch_base?: number
  parent?: { run: string; checkpoint: string; epoch: number }
  quick?: { file: string; checkpoint: string; epoch: number; strength: number; prompt: string; seed: number; time: number }[]
  note?: string | null
  resumed?: number | null
}

export interface LoraFilePart { key: string; label: string; size_gb: number; installed: boolean }

export interface LoraTrainStatus {
  root: string
  nvidia: boolean
  vendor: string | null
  vram_gb: number | null
  free_gb: number
  tool: { installed: boolean; stale?: boolean; version: string | null; tag: string; size_gb: number; uv: boolean }
  weights: LoraFilePart[]
  edit: LoraFilePart[]
  base: { installed: boolean; model_id: string | null; te_fp8: boolean }
  ready: boolean
  template_ready: boolean
  defaults: Required<LoraTrainSettings>
  timing: { seconds_per_step: number; te_seconds_per_caption: number; test_seconds_per_image: number;
    edit_seconds_per_image: number }
  poses: string[]
  test_prompts: string[]
  min_images: number
  datasets: LoraDatasetSummary[]
  runs: LoraRun[]
}

/** Prüfung einer LoRA-Datei vor dem Hochladen (POST /api/loras/inspect), aus ihrem safetensors-Kopf. */
export interface LoraCheck {
  /** LoRA mit erkannter Basis, für die es ein Modell im Katalog gibt */
  ok: boolean
  /** überhaupt eine LoRA */
  lora: boolean
  /** am Dateikopf erkannte Basis (LORA_BASE_LABEL); null = nicht erkannt */
  family: string | null
  /** erkannte Basis oder Vorschlag aus den Metadaten der Datei */
  suggested: string | null
  /** Katalogmodelle, die LoRAs dieser Basis nehmen */
  catalog: string[]
  verdict: string
  /** Trigger-Wörter aus den Metadaten der Datei */
  trigger: string
  /** Wan 2.2 A14B: Experte laut Dateiname */
  expert: 'high' | 'low' | null
  /** Vorschlag für den Namen: der Dateiname ohne Endung */
  name: string
}

export type LoraExpert = 'high' | 'low' | 'both'

/** Zuordnung einer LoRA: Basis (bei welchen Modellen sie erscheint), Name, Trigger, bei Wan 14B der Experte. */
export interface LoraAssignment {
  family: string
  name: string
  trigger: string
  expert?: LoraExpert | ''
}

export interface LoraUploadResult {
  model: ModelInfo
  /** dieselbe Datei war schon da; sie bekam nur die neuen Angaben */
  existing: boolean
  /** Zuordnung weicht vom Dateikopf ab */
  warning: string
}

/** Ein Treffer der Hugging-Face-Suche (GET /api/models/search). */
export interface HfResult {
  repo: string
  downloads: number
  likes: number
  license: string
  gated: boolean
  pipeline_tag: string
  /** safetensors-Dateien, die als Checkpoint in Frage kommen */
  files: string[]
  /** Erkannte Modellteile: Diffusionsmodell, Text-Encoder, VAE, LoRA … */
  parts: { file: string; kind: HfPartKind }[]
  /** Was das Repo im Ganzen ist: ladbare Checkpoints, Teile eines Modells, LoRA oder nichts davon */
  kind: 'checkpoint' | 'parts' | 'lora' | 'other'
  /** Grundmodell laut Repo-Tags, z. B. "Qwen/Qwen-Image-2.1" */
  base_model: string
  /** Warum keine Datei in Frage kommt (Diffusers, GGUF …) */
  note: string
  /** Seit 1.15.0: die Datei, die sich für diese Karte zuerst zu prüfen lohnt; leer = keine */
  check: string
  /** Katalogmodelle, die aus diesem Repo laden */
  catalog: { id: string; name: string }[]
  /** LoRA-Repos: Basis laut Tags (loras.BASES) und Trigger-Wörter aus der Modellkarte */
  lora_base?: string | null
  trigger?: string
}

/** Ergebnis der Prüfung vor dem Laden (GET /api/models/inspect). */
export type HfPartKind = 'lora' | 'text_encoder' | 'vae' | 'controlnet' | 'upscaler' | 'diffusion'

export interface HfCheck {
  repo: string
  file: string
  ok: boolean
  family: string | null
  workflow: string | null
  size_gb: number | null
  verdict: string
  /** Katalogmodelle mit derselben Architektur */
  catalog?: string[]
  /** LoRAs: kind 'lora', family = LoRA-Basis, Trigger-Wörter; sonst die Art des Modells */
  kind?: ModelKind | null
  trigger?: string
  /** Seit 1.15.0: Diffusionsmodell, das mit den Teilen dieses Katalogmodells rechnet */
  target?: string | null
  based_on?: string | null
  based_on_name?: string
  /** So viel fehlt noch an Text-Encoder und VAE */
  missing_gb?: number
  /** Wan 2.2 A14B: die zweite Datei des Paares */
  second?: string
}

/** Eine Datei auf diesem PC (POST /api/models/own/look, seit 1.15.0). */
export interface OwnFile {
  path: string
  name: string
  size_gb: number
  ok: boolean
  verdict: string
  /** ID des Eintrags, wenn die Datei schon dabei ist */
  added: string
  kind?: ModelKind | null
  family?: string | null
  based_on?: string | null
  based_on_name?: string
  missing_gb?: number
  second?: string
}

export interface OwnFiles {
  path: string
  files: OwnFile[]
  /** mehr Dateien, als gezeigt werden */
  more: boolean
}

/** Ein Treffer der Civitai-Suche (GET /api/civitai/search), je Modell die neueste Version. */
export interface CivitaiResult {
  model_id: number
  version_id: number
  name: string
  version: string
  base_model: string
  lora_base: string | null
  targets: string[]
  trigger: string
  file: string
  size_gb: number
  url: string
  page: string
  nsfw: boolean
  commercial: string
  creator: string
  downloads: number
}

export interface CivitaiCheck {
  ok: boolean
  family: string | null
  checked: boolean
  catalog: string[]
  verdict: string
  size_gb?: number | null
  trigger?: string
}

export interface ModelSize {
  label: string
  w: number
  h: number
  /** MiniMax H3 (seit 1.9.15): dieses Format rechnet „Bestes Bild“ (features.refine), die anderen einen Durchgang */
  quality?: 'refine'
}

/** Wie das Bild einer Szene im Rahmen des Projekts sitzt und was dazu kommt (studio.extend_plan, seit 1.11.0) */
export interface ExtendPlan {
  asset_id: string
  model_id: string
  model_name: string
  width: number
  height: number
  /** Größe des Bilds im Rahmen */
  outpaint_fit: [number, number]
  /** links, oben, rechts, unten */
  outpaint: [number, number, number, number]
  /** malt per Referenz weiter (FLUX 3); false: Modell mit Maske, die alte Kante bleibt eher zu sehen */
  seamless: boolean
}

export interface ModelFeatures {
  /** Sprecherstimme: Sprachen des Modells (seit 1.9.8 wählt NVAI-open danach das Modell) */
  languages?: string[]
  voice_design?: boolean
  voice_clone?: boolean
  steps: number
  cfg: number
  /** Wirkt der negative Prompt? Nur bei CFG > 1. */
  negative_prompt: boolean
  /** Einstellungen, die der Rechenweg fest vorgibt (steps, cfg, sampler, scheduler, negative_prompt): kein Feld dafür */
  fixed?: string[]
  /** Greift, wenn kein eigener Negativprompt angegeben ist. */
  default_negative: string
  /** FLUX 3: Prompt-Upsampler baut die Anfrage vorher aus. */
  upsampler: boolean
  /** Wie viele Referenzbilder das Modell nimmt (0 = keine). */
  references: number
  bbox: boolean
  img2img: boolean
  /** Maske (Inpainting) und damit auch Outpainting; 'reference': Bearbeitungsmodell (FLUX 3) füllt über ein grau
   *  markiertes Referenzbild und nimmt dabei weitere Referenzen (registry.features_for) */
  mask: boolean | 'reference'
  /** Erweitern: über ein Referenzbild (FLUX 3 u. a.), über eine Maske (Qwen) oder gar nicht. */
  outpaint: 'reference' | 'mask' | null
  /** Aufbau nach Vorlage (seit 1.11.0, ControlNet): der Zusatz zu diesem Modell, ob er geladen ist und ob SDPose für
   *  „Haltung“ da ist; false: auf dieser Karte nicht */
  controlnet?: { model_id: string; installed: boolean; pose: boolean } | false
  hires: boolean
  text_rendering: boolean
  /** Zusätzliche, für dieses Modell empfohlene Formate. */
  sizes: ModelSize[]
  /** Bild: längste Seite, die das Modell noch sauber rechnet (fehlt: 2048) */
  max_side?: number
  prompt_hint: string
  placeholder: string
  // Video, LTX-2.5 (seit 0.5.8). auto_duration, dfr und temporal_upscale sind nur true, wenn die
  // optionalen Dateien da sind; sonst nennt missing die Seite auf Hugging Face.
  /** Video: „required“ = ohne Startbild läuft es nicht, „optional“ = nimmt eins; fehlt: nimmt keins */
  start_image: 'required' | 'optional'
  end_image: boolean
  loop: boolean
  /** Video: nimmt einen vorgegebenen Ton, dem Bild und Lippen folgen (LTX-2.5, LongCat) */
  audio_input: boolean
  /** Video: rechnet nur mit einer Aufnahme (LongCat-Video-Avatar, seit 1.12.0) */
  needs_sound?: boolean
  /** Vorschlag für den Prompt, wenn jemand eine Aufnahme spricht (LongCat): wie, nicht was */
  speaking_prompt?: string
  auto_duration: boolean
  dfr: boolean
  temporal_upscale: boolean
  /** Schnell dekodieren (seit 1.7.0): das Faltungs-VAE liegt bereit */
  fast_decode?: boolean
  /** Layout-To-Render (seit 0.5.36): das IC-LoRA ist geladen, ein Layout-Video ist moeglich */
  layout?: boolean
  /** Im Video tauschen (seit 1.8.7): Union-Control und SDPose da (Aussehen ändern, Bewegung übernehmen) */
  pose_control?: boolean
  /** MiniMax H3 Ref2VA (seit 1.8.5): nimmt ein Vorlagenvideo (guide_asset_id), im Prompt <Video 1> */
  guide_video?: boolean
  motion_speed: boolean
  multishot: boolean
  fps: number
  max_seconds: number
  // Videomodelle mit eigenem Bilderraster (seit 31.10.2026): Vorgabe, Grenzen und Schritt der Bildzahl, dazu die
  // Rundungsregel für den Hinweis (sonst 4n+1).
  default_frames: number
  min_frames: number
  max_frames: number
  frame_step: number
  frame_rule: string
  /** Kandinsky 6 (seit 0.5.25): eigene Tonbeschreibung (audio_prompt) mit Beispieltext */
  audio_prompt?: boolean
  audio_placeholder?: string
  missing: Record<string, string>
  // Krea 2 (seit 0.5.10): Referenzbilder geben nur den Stil vor, freigeschaltet durch die optionale
  // Stil-LoRA (style_reference); ohne sie steht die Quelle unter missing.style_reference.
  reference_kind: 'style'
  style_reference: boolean
  /** false: bearbeitet per Referenzbild, aber nicht zum Restaurieren und Gesicht-Nachrechnen (GGUF-Modelle für
   *  stable-diffusion.cpp auf Karten ohne CUDA/ROCm, seit 3.12.2026; das läuft nur über ComfyUI) */
  restore: boolean
  // LoRAs: empfohlene Stärke, wozu sie gehört, für welche Modellfamilien empfohlen, Testergebnis. tested gibt es auch bei
  // Modellen: gemessene Zeiten, kurz unter dem Modell angezeigt.
  strength: number
  use: 'start_image' | 'end_image' | 'audio_input' | 'motion_speed' | 'loop'
  recommended_for: string[]
  tested: string
  // MiniMax H3 (seit 0.5.18): Beschleuniger, die das Modell auf dieser Karte kennt, und die gemessene Empfehlung, die
  // die Generieren-Seite beim Wechsel aufs Modell vorwählt (Studio und MCP bekommen sie vom Server).
  sparse_attention: SparseAttention[]
  int8_attention: boolean
  /** Schritt-Cache (ComfyUI ab 0.50, „Forecast Cache“; in tela LiteCa): sagt Schritte voraus, statt sie zu rechnen */
  step_cache?: boolean
  /** LTX in ComfyUI (seit 1.9.2): Vorgabe der Startbild-Kompression (33), unter „Feineinstellung“ änderbar */
  img_compression?: number
  /** Wie der Prompt Referenzen nennt: 'picture' = <Picture 1> … (MiniMax-H3-Image), sonst „the first image“ */
  reference_label?: 'picture' | 'image'
  /** Vorwahl für das bestmögliche Ergebnis (seit 0.5.18): Format [w, h], Länge in s, Qualität; bei MiniMax H3 auch
   *  Turbo-LoRA, Sparse Attention und INT8-Attention */
  recommended: {
    size?: [number, number]; seconds?: number; quality?: 'standard' | 'dfr' | 'refine'
    loras?: LoraRef[]; sparse_attention?: SparseAttention; int8_attention?: boolean; step_cache?: boolean
    /** Bilder: Anzahl je Auftrag (Jeveration: 8 Entwürfe) */
    batch_size?: number
    /** FLUX 3 (seit 1.9.2): Größe je Referenzbild für neue Bilder aus Referenzen (0,5 MP) */
    reference_megapixels?: number
  }
  /** Größtes Format, das auf dieser Karte sicher durchlief (seit 1.6.2: LTX-2.5 auf Radeons 1280 × 704); darüber
   *  warnt Generieren unter der Formatwahl */
  size_caution?: { max: [number, number] }
  /** LTX-2.5 auf kleinen NVIDIA-Karten (seit 1.9.16): DFR in 1080p passt nicht in den Grafikspeicher; ab wie viel GB es geht, steht in dfr_needs_gb */
  dfr_caution?: boolean
  dfr_needs_gb?: number
  /** LTX-2.5 (seit 1.10.0): Megapixel mal Bilder, die je Qualität in den Grafikspeicher dieser Karte passen; darüber
   *  weicht Windows in den Arbeitsspeicher aus, und der Clip dauert ein Vielfaches */
  mp_frames?: { dfr: number; standard: number; dfr48?: number }
  /** dasselbe ohne die eigenen Rechenkerne (seit 1.19.0): ComfyUIs Weg braucht mehr Speicher; fehlt, wo es gleich ist */
  mp_frames_plain?: { dfr: number; standard: number; dfr48?: number }
  /** Auf dieser Karte rechnet das Modell mit eigenen Rechenkernen (Triton, seit 1.19.0); je Auftrag abwählbar */
  own_kernels?: boolean
  /** Turbo-LoRAs (MiniMax H3): Schritte, Shift, Sampler; immer nur eine aktiv */
  turbo: { steps: number; shift?: number[]; sampler?: string; scheduler?: string; ref_image_size?: string }
  /** MiniMax H3 (seit 1.9.15): „Bestes Bild“, zwei Durchgänge mit NVIDIAs Refiner (quality "refine"); fehlen
   *  seine zwei Dateien, steht es unter missing.refine */
  refine?: boolean
  /** Entwurf und Final (seit 27.11.2026): erst schnell im Entwurfsformat, den besten Take dann mit gleichem Seed im
   *  Finalformat (MiniMax H3: 1344 × 768 → 1920 × 1088, auf 16 GB gemessen bis final_max_frames, darüber springt mit
   *  tela das Bild ("jump"), in ComfyUI ist es nicht gemessen ("unmeasured"); LTX-2.5: 1280 × 704
   *  Standard → 1920 × 1088 DFR). Kleine Gesichter brauchen das Finalformat (in 768p fehlten die Pupillen). */
  draft_final?: {
    draft: { w: number; h: number; quality?: 'standard' | 'dfr' | 'refine' }
    final: { w: number; h: number; quality?: 'standard' | 'dfr' | 'refine' }
    final_max_frames?: number
    final_beyond?: 'jump' | 'unmeasured'
  }
  /** Entwürfe aus der ersten Stufe (seit 1.10.0): Das Modell rechnet in Stufen, ein Entwurf hört nach der ersten auf, und
   *  „⇧ Final“ rechnet genau dort weiter: derselbe Clip, dieselbe Bewegung, derselbe Ton, nur schärfer. draft_final bleibt
   *  für Wege ohne eigene erste Stufe (Endbild und Schleife bei LTX-2.5, andere Modelle) */
  draft_stage?: boolean
  /** Nur die Formate aus sizes, keine allgemeinen (Jeveration: 512 × 512) */
  sizes_only?: boolean
  /** Ein Entwurfsmodell (Jeveration, seit 1.2.0): unter den Ergebnissen „⇧ Fertigstellen“ mit einem großen Bildmodell */
  draft?: boolean
  /** Nimmt das Modell LoRAs? false = keine (Jeveration) */
  loras?: boolean
  /** Turbo-LoRA für Bilder (Wuli Turbo): Schritte und CFG, mit denen sie gedacht ist */
  speed?: { steps: number; cfg: number }
}

export type SparseAttention = 'spark-attn' | 'sol-attn' | 'veda'

export interface Health {
  ok: boolean
  comfy_running: boolean
  gpu: { name: string; vram_total_mb: number; vram_free_mb: number | null } | null
  active_models: Record<GenKind, string | null>
  queue_depth: number
  current_job: string | null
  /** rechnet gleichzeitig auf der zweiten Karte (seit 1.16.0) */
  second_job?: string | null
  /** die Karte, die mitrechnet (seit 1.17.0) */
  second_card?: number | null
  download_queue_depth: number
  current_download: string | null
  hf_token: boolean
  /** Mesh-Worker (TripoSG, TRELLIS.2) je Schlüssel — eingerichtet und laufend. */
  /** hint: was zu tun ist, wenn der Worker nicht eingerichtet ist (seit 1.9.16) */
  mesh_workers: Record<string, { name: string; ready: boolean; running: boolean; hint?: string }>
  /** Was gerade wirklich im VRAM liegt. Leer = nichts geladen. */
  /** card: auf welcher Karte es liegt (nur bei mehreren) */
  vram_loaded: { backend: string; model: string; card?: number }[]
  /** Alle Karten (experimentell seit 0.5). Fehlt bei älteren Servern. */
  gpus?: GpuInfo[]
  /** Eigenes ComfyUI für die Sprachmodelle, wenn sie auf einer anderen Karte liegen. */
  text_backend?: { separate: boolean; running: boolean; loaded: string | null }
  /** Keine Karte, auf der PyTorch rechnet: ComfyUI läuft auf dem Prozessor (GitHub-Issue #3). "rocm_optional" (seit
   * 0.5.38): RX 5000 oder RX 6500/6400 mit eingerichtetem ROCm, gewählt ist aber Vulkan (Auto). */
  cpu_mode?: {
    reason: 'amd_unsupported' | 'nvidia_unsupported' | 'no_gpu_compute' | 'no_cuda_rocm' | 'rocm_optional' | 'needs_setup' | string
    cards: string[]
  } | null
  /** Andere Grafikkarte als bei der Einrichtung (seit 1.9.15) */
  card_setup?: CardSetup | null
  /** Startzeit des Servers (seit 1.9.15): ändert sich, sobald er neu gestartet ist */
  started_at?: number
  /** Es rechnet eine Remote-GPU (seit 1.12.0); gpu ist dann ihre Karte */
  remote?: { id: string; name: string; connected: boolean } | null
  /** seit 0.5.34 Video, seit 0.5.35 auch Bilder über die Vulkan-Engine (stable-diffusion.cpp), Karten ohne CUDA/ROCm */
  vulkan_engine?: boolean
  /** seit 0.5.35: Ton und Sprecherstimme über audio.cpp (Vulkan) auf Karten ohne CUDA/ROCm */
  vulkan_audio?: boolean
  /** seit 0.5.35: was Bilder und Videos rechnet (Wahl unter „Deine Hardware“ bzw. an der Speicher-Anzeige) */
  engine?: { engine: 'comfyui' | 'sdcpp'; backend: SdcppBackend | null; ready: boolean }
}

export type EngineId = 'auto' | 'comfyui' | 'sdcpp'
export type SdcppBackend = 'cuda' | 'vulkan'

/** Rechenweg (seit 0.5.35, server/nvai/engine.py): angeboten wird nur, was auf dieser Karte läuft. */
export interface EngineState {
  engine: EngineId
  sdcpp_backend: 'auto' | SdcppBackend
  engines: EngineId[]
  backends: { id: 'auto' | SdcppBackend; installed: boolean; download_mb: number }[]
  effective: { engine: 'comfyui' | 'sdcpp'; backend: SdcppBackend | null }
  /** false, solange das Programm des gewählten Wegs noch lädt: bis dahin rechnet ComfyUI */
  ready: boolean
  vendor: 'nvidia' | 'amd' | null
  cpu_mode: boolean
  /** RX 5000, RX 6500/6400 (seit 0.5.38): ROCm eingerichtet und geprüft, Auto = Vulkan, „ComfyUI (ROCm)“ wählbar */
  rocm_optional?: boolean
  /** Laufender oder gescheiterter Download; "audio" = audio.cpp aus der Reparatur ohne CUDA/ROCm (seit 0.5.37),
   *  "tela" = tela für MiniMax H3 (seit 1.9.11) */
  install: { backend: SdcppBackend | 'audio' | 'tela'; done: number; total: number; error: string | null } | null
  /** Rechenweg für MiniMax H3 (seit 1.9.11, tela.py); fehlt auf Karten, auf denen tela nicht läuft */
  minimax?: MinimaxEngineState | null
  /** Grafikspeicher für Vulkan (seit 1.9.15, sdcpp.vram_plan); fehlt, wo nichts über Vulkan rechnet */
  vulkan_vram?: VulkanVram | null
}

export interface VulkanVram {
  total_gb: number
  /** Was andere Programme gerade belegen; null, wenn Windows es nicht nennt */
  used_gb: number | null
  reserve_gb: number
  /** Ermittelt: gesamt minus andere Programme minus Reserve */
  recommended_gb: number
  /** Eigene Grenze; null = automatisch, vor jedem Auftrag neu ermittelt */
  choice_gb: number | null
  limit_gb: number
  min_gb: number
}

export type MinimaxEngine = 'auto' | 'tela' | 'comfyui'

export interface MinimaxEngineState {
  choice: MinimaxEngine
  choices: MinimaxEngine[]
  effective: 'tela' | 'comfyui'
  /** Was Auto auf diesem Rechner nimmt (seit 1.13.0): ComfyUI ab 0.50 auf RTX 50 mit genug Arbeitsspeicher, sonst tela */
  auto?: 'tela' | 'comfyui'
  installed: boolean
  version: string
  license: string
  download_mb: number
  /** NVFP4-Fassung für tela (seit 1.9.11, empfohlen auf RTX 50); null auf anderen Karten */
  nvfp4?: { recommended: boolean; models: { model_id: string; name: string; installed: boolean }[]; missing: string[];
    download_gb: number } | null
  /** INT4-Fassung (W4A8) für tela (seit 1.9.12, empfohlen auf RTX 30/40 mit höchstens 32 GB Arbeitsspeicher);
   *  null, wo sie nicht gilt. ram_gb: erkannter Arbeitsspeicher für den Hinweis */
  int4?: { recommended: boolean; models: { model_id: string; name: string; installed: boolean }[]; missing: string[];
    download_gb: number; ram_gb: number | null } | null
}

export type GpuRole = 'image' | 'text' | 'mesh'

/** GET /api/mcp: wie KI-Agenten NVAI-open über MCP erreichen (seit 0.5.39). */
export interface McpInfo {
  url: string
  command: string
  args: string[]
  env: Record<string, string>
  /** Server hat einen Token: andere Geräte brauchen X-NVAI-Token */
  token: boolean
}

/** GET /api/settings/folders: Daten- und Modellordner (Setup-Fassung: änderbar). */
export interface FolderSettings {
  data_dir: string
  models_dir: string
  models_dir_set: boolean
  data_free_gb: number | null
  models_free_gb: number | null
  managed: boolean
  env_override: string[]
  can_restart: boolean
}

/** POST /api/report: anonymisierter Fehlerbericht fuer GitHub. */
export interface ProblemReport {
  filename: string
  text: string
  created_at: number
  summary: { version: string; os: string; graphics: string; driver: string; torch?: string; last_error: string | null; time: string
    /** seit 1.6.0: Laufwerk der Modelle (Anschluss, Art, gemessene Lesegeschwindigkeit) und der letzte Absturz von Windows */
    models?: string; crash?: string | null }
  issues_url: string
}

/** Eine Karte für „Auf welcher Karte rechnen?“ (seit 1.9.15): alle eigenen im Rechner, auch anderer Hersteller */
export interface GpuChoice {
  vendor: 'nvidia' | 'amd' | 'intel'
  index: number
  name: string
  vram_gb: number | null
  /** rechnet hier (oder ist dafür gewählt) */
  active: boolean
  compute: 'cuda' | 'rocm' | 'vulkan'
  /** die Einrichtung passt schon; sonst lädt das Umstellen download_gb */
  ready: boolean
  download_gb: number | null
  /** NVAI-open aus dem Quellcode stellt sich nicht selbst um: was stattdessen zu tun ist */
  by_hand: string | null
}

export interface GpuInfo {
  index: number
  vendor: 'nvidia' | 'amd' | 'intel'
  name: string
  vram_total_mb: number
  vram_used_mb: number | null
  roles: GpuRole[]
  /** Die Karte mit dem meisten Grafikspeicher (bei Gleichstand der neueren Architektur). */
  strongest?: boolean
  /** Anschluss (seit 0.5.10): höchste Generation, ausgehandelte Breite, nutzbare GB/s */
  pcie_gen?: number | null
  pcie_width?: number | null
  pcie_gbps?: number | null
}

export interface DeleteResult {
  model_id: string
  removed: string[]
  freed_gb: number
  failed: string[]
}

export interface ImageParams {
  loras?: LoraRef[]
  prompt: string
  negative_prompt?: string
  model_id?: string | null
  width?: number
  height?: number
  steps?: number | null
  cfg?: number | null
  seed?: number | null
  batch_size?: number
  sampler?: string | null
  scheduler?: string | null
  /** Vorhandenes Bild ueberarbeiten statt neu wuerfeln */
  image_asset_id?: string | null
  denoise?: number
  /** Fläche füllen (seit 1.9.2 in der Oberfläche): weiß = neu, in Größe des Ausgangsbilds */
  mask_asset_id?: string | null
  /** Größe je Referenzbild in MP; null = Vorwahl des Modells (FLUX 3: 0,5 für neue Bilder, 1 beim Bearbeiten) */
  reference_megapixels?: number | null
  /** Bild über den Rand hinaus erweitern: [links, oben, rechts, unten] in Pixeln */
  outpaint?: number[] | null
  /** Erweitern: Größe [Breite, Höhe], auf die das Bild vorher kommt (seit 1.11.0) */
  outpaint_fit?: [number, number] | null
  /** Aufbau nach Vorlage (seit 1.11.0): das Bild gibt Umrisse, Haltung oder Tiefe vor; Qwen-Image-2512 */
  controlnet_image_asset_id?: string | null
  /** canny = Umrisse, pose = Haltung, sketch = dunkle Striche auf hellem Grund, none = fertige Vorlage */
  controlnet_preprocess?: 'canny' | 'pose' | 'sketch' | 'none'
  controlnet_strength?: number
  /** Nur FLUX 3: bis zu 10 Referenzbilder, im Prompt "the first image", ... */
  reference_asset_ids?: string[]
  /** Nur FLUX 3: Upsampler an (null = Modellstandard) */
  upsample_prompt?: boolean | null
  /** features.own_kernels (seit 1.19.0): false = ohne die eigenen Rechenkerne (Triton), ComfyUI rechnet auf seinem Weg */
  own_kernels?: boolean | null
  /** Zweiter Sampling-Durchgang auf vergroessertem Latent */
  hires?: boolean
  hires_scale?: number
  hires_denoise?: number
  /** SkipLayerGuidanceSD3 — wirkt nur bei SD3-Modellen */
  /** Form aus einer Vorlage erzwingen */
  /** Studio-Projekt: das Ergebnis gleich in seinen Ordner statt in den Verlauf (seit 0.5.15) */
  project_id?: string | null
}

export interface AudioParams {
  prompt: string
  negative_prompt?: string
  model_id?: string | null
  seconds?: number
  steps?: number | null
  cfg?: number | null
  seed?: number | null
  /** Studio-Projekt: das Ergebnis gleich in seinen Ordner statt in den Verlauf (seit 0.5.15) */
  project_id?: string | null
}

/** Sprecherstimme (seit 0.5.21, Qwen3-TTS): Stimme aus einer Beschreibung oder einer Aufnahme. */
export interface SpeechParams {
  text: string
  voice?: string
  voice_asset_id?: string | null
  voice_text?: string
  /** Akzent der Aufnahme behalten (Vorgabe) oder entfernen (seit 1.10.1) */
  accent?: 'keep' | 'remove'
  language?: SpeechLanguage
  model_id?: string | null
  seed?: number | null
  project_id?: string | null
  /** Chatterbox (seit 1.9.8): so viele Takes, bewertet (Stimmähnlichkeit, Wörter), der beste zuerst */
  takes?: number | null
  /** Chatterbox: Ausdruck 0,5 ruhig … 0,7 angespannt */
  exaggeration?: number | null
  /** Chatterbox: Bindung an Stimmprobe und Tempo, 0,5 … 0,3 bei mehr Ausdruck */
  cfg_weight?: number | null
  voice_start_s?: number | null
  voice_end_s?: number | null
}

export type SpeechLanguage = 'auto' | 'de' | 'en' | 'fr' | 'es' | 'it' | 'pt' | 'ru' | 'zh' | 'ja' | 'ko'
  | 'ar' | 'da' | 'el' | 'fi' | 'hi' | 'ms' | 'nl' | 'no' | 'pl' | 'sv' | 'sw' | 'tr'

/** Sprechendes Foto (seit 1.8.0, server: TalkingPhotoRequest): ein Porträt spricht eine Aufnahme oder einen Text, den
 *  die Sprecherstimme im selben Auftrag vorher spricht. */
export interface TalkingPhotoParams {
  image_asset_id: string
  audio_asset_id?: string | null
  text?: string
  voice?: string
  voice_asset_id?: string | null
  voice_text?: string
  accent?: 'keep' | 'remove'
  language?: SpeechLanguage
  speech_model_id?: string | null
  model_id?: string | null
  quality?: 'full' | 'fast'
  emotion?: string | null
  head_motion?: number | null
  gestures?: boolean
  seed?: number | null
  project_id?: string | null
}

/** Gesang mit deiner Stimme (seit 1.11.0, server: SingingRequest): ein Lied, neu gesungen mit der Stimme einer Aufnahme */
export interface SingingParams {
  song_asset_id: string
  voice_asset_id: string
  start_s?: number
  end_s?: number | null
  /** die Datei ist schon reiner Gesang: nichts trennen, keine Begleitung */
  vocals_only?: boolean
  pitch?: 'auto' | 'original' | 'octave_down' | 'octave_up'
  /** best = sechs Durchgänge, je Zeile der sauberste; fast = einer */
  quality?: 'best' | 'fast'
  voice_db?: number
  room?: number
  stems?: boolean
  model_id?: string | null
  project_id?: string | null
}

/** Was für den Gesang noch fehlt (GET /api/singing) */
export interface SingingState {
  missing_gb: number
  ready: boolean
  /** laufende Downloads dafür */
  jobs: Job[]
  max_seconds: number
  min_seconds: number
}

/** Sprachen der Sprecherstimme, jeweils in ihrer eigenen Schreibweise (nur „Automatisch“ übersetzt): Qwen3-TTS und seit
 *  1.9.8 Chatterbox (ab „Türkçe“ in dieser Liste nur Chatterbox). */
export const SPEECH_LANGUAGES: { id: SpeechLanguage; label: string }[] = [
  { id: 'auto', label: t('Automatisch', 'Automatic') },
  { id: 'de', label: 'Deutsch' }, { id: 'en', label: 'English' }, { id: 'fr', label: 'Français' },
  { id: 'es', label: 'Español' }, { id: 'it', label: 'Italiano' }, { id: 'pt', label: 'Português' },
  { id: 'ru', label: 'Русский' }, { id: 'zh', label: '中文' }, { id: 'ja', label: '日本語' }, { id: 'ko', label: '한국어' },
  { id: 'tr', label: 'Türkçe' }, { id: 'nl', label: 'Nederlands' }, { id: 'pl', label: 'Polski' },
  { id: 'sv', label: 'Svenska' }, { id: 'da', label: 'Dansk' }, { id: 'no', label: 'Norsk' }, { id: 'fi', label: 'Suomi' },
  { id: 'el', label: 'Ελληνικά' }, { id: 'ar', label: 'العربية' }, { id: 'hi', label: 'हिन्दी' },
  { id: 'ms', label: 'Bahasa Melayu' }, { id: 'sw', label: 'Kiswahili' },
]

/** Ausdruck für Chatterbox (seit 1.9.8), gemessen an türkischen Takes: ruhig 0,5/0,5, lebhaft 0,6/0,4, angespannt 0,7/0,3
 *  (exaggeration/cfg_weight) gaben je 0,95 Stimmähnlichkeit. */
export const SPEECH_EXPRESSION: { id: 'calm' | 'lively' | 'tense'; label: string; exaggeration: number; cfg_weight: number }[] = [
  { id: 'calm', label: t('ruhig', 'calm'), exaggeration: 0.5, cfg_weight: 0.5 },
  { id: 'lively', label: t('lebhaft', 'lively'), exaggeration: 0.6, cfg_weight: 0.4 },
  { id: 'tense', label: t('angespannt, laut', 'tense, loud'), exaggeration: 0.7, cfg_weight: 0.3 },
]

/** Hardware-Katalog (seit 0.5.28): die rechnende Karte und typische Rechenzeit je Modell für sie */
export interface HardwareDevice {
  name: string | null
  vendor: string | null
  vram_gb: number | null
  catalog_id: string | null
  catalog_name?: string | null
  arch?: string | null
  laptop?: boolean | null
  speed: number | null
  path: string | null
  uncertain?: boolean
  /** nicht im Katalog: Geschwindigkeit nach Hersteller und Bauart angenommen (seit 1.9.16) */
  assumed?: boolean
  reference?: string
}

export interface HardwareInfo {
  device: HardwareDevice
  /** je Modell-ID: Sekunden für einen typischen Auftrag (task) auf dieser Karte */
  /** rough: über die Vulkan-Engine aus Messungen der Kartenklasse grob geschätzt (seit 1.5.0) */
  estimates: Record<string, { seconds: number; task: string; measured: boolean; rough?: boolean }>
  catalog: { devices: number; generated: string | null }
}

/** Assistent im Studio (seit 0.5.28): ein Modell je Aufgabe, für diese Karte gewählt (beste Qualität zuerst) */
export interface WizardModel {
  id: string
  name: string
  family: string
  installed: boolean
  runnable: boolean
  /** angefangener Download */
  partial: boolean
  recommended: boolean
  size_gb: number
  vram_gb: number
  fits_vram: string
  dfr: boolean
  commercial_ok: boolean
  license: string
  /** Video: Ton aus dem Bild, Lippen zum vorgegebenen Satz, Schleife (Endbild = Startbild) */
  sound: boolean
  lipsync: boolean
  loop: boolean
  /** gesperrte Hugging-Face-Repos ohne Freigabe für den hinterlegten Token */
  gated: string[]
}

export type WizardRole = 'image' | 'video' | 'speech' | 'music'

export type WizardSource = 'history' | 'estimate' | 'rough' | 'unknown'
/** gleich fertig in bester Qualität, erst Entwürfe und dann finalisieren, oder schneller in einfacherer Qualität */
export type WizardWayId = 'best' | 'draft' | 'fast'

/** Ein Weg für die Videos (seit 1.10.0), gerechnet wie später im Studio */
export interface WizardWay {
  id: WizardWayId
  /** Einstellung des Projekts dafür (settings.video_quality) */
  quality: 'dfr' | 'standard' | 'draft'
  /** so rechnet der fertige Clip; null = das Modell kennt keine Wahl */
  clip_quality: string | null
  /** MiniMax „Bestes Bild“ (zwei Durchgänge, seit 1.9.15) */
  refine: boolean
  /** Größe des fertigen Clips, auch bei Entwürfen */
  width: number
  height: number
  /** alle Clips, bei „draft“ alle Entwürfe */
  seconds: number | null
  source: WizardSource
  /** Größe der Entwürfe; same_clip = erste Stufe des fertigen Clips, sonst rechnet „⇧ Final“ ihn in groß neu */
  draft: { width: number; height: number; same_clip: boolean } | null
  /** alle Entwürfe danach fertig rechnen */
  final_seconds: number | null
}

/** Plan des Assistenten: erkannte Karte (Hardware-Katalog), Modelle, Bildgröße, Qualität, geschätzte Rechenzeiten */
export interface WizardPlan {
  /** Das Bildmodell hält alle Figuren zugleich; sonst nimmt jede Szene das, das zu ihren Figuren passt */
  figures_held?: boolean
  device: HardwareDevice
  models: { image: WizardModel | null; video: WizardModel | null; speech: WizardModel | null; music: WizardModel | null }
  /** Größe der fertigen Clips und damit der Startbilder */
  width: number
  height: number
  /** Wege, die sich mit diesem Modell auf dieser Karte unterscheiden, und der gewählte (seit 1.10.0) */
  ways: WizardWay[]
  way: WizardWayId
  /** Einstellung des Projekts für diesen Weg */
  quality: 'dfr' | 'standard' | 'draft'
  /** höchste Qualität heißt hier MiniMax „Bestes Bild“ (zwei Durchgänge, seit 1.9.15) */
  refine?: boolean
  /** zur Wahl je Aufgabe, die beste zuerst; best = vorgewählt */
  options: Record<WizardRole, WizardModel[]>
  best: Record<WizardRole, string | null>
  /** seconds null: keine Messung für das gewählte Modell (source 'unknown'); 'rough' = aus einem anderen Modell hochgerechnet */
  steps: { key: string; seconds: number | null; source: WizardSource; runs: number }[]
  total_seconds: number
  /** geladene Videomodelle, die erst mit bestätigter Lizenz zur Wahl stehen (MiniMax H3, seit 1.9.12) */
  license_hidden?: string[]
  notes: string[]
}

export interface VideoParams {
  loras?: LoraRef[]
  prompt: string
  negative_prompt?: string
  model_id?: string | null
  width?: number
  height?: number
  frames?: number
  fps?: number
  steps?: number | null
  cfg?: number | null
  seed?: number | null
  /** Startbild fuer Bild-zu-Video. Bei I2V-Modellen Pflicht. */
  image_asset_id?: string | null
  /** Nur Videomodelle mit features.references (MiniMax H3 Referenz): Figur, Gesicht, Stil statt erstem Bild */
  reference_asset_ids?: string[]
  // Beschleuniger (features.sparse_attention, int8_attention). recommended=false: genau das, was hier steht; ohne
  // ergänzt der Server die Empfehlung des Modells.
  sparse_attention?: SparseAttention | 'off' | null
  int8_attention?: boolean | null
  step_cache?: boolean | null
  /** features.own_kernels (seit 1.19.0): false = ohne die eigenen Rechenkerne (Triton), ComfyUI rechnet auf seinem Weg */
  own_kernels?: boolean | null
  /** MiniMax H3 FL2VA (seit 1.9.14): false = Prompt nicht ins MiniMax-Format bringen; null = an */
  minimax_format?: boolean | null
  recommended?: boolean
  // Nur LTX-2.5 (features des Modells)
  end_image_asset_id?: string | null
  loop?: boolean
  /** „dfr“: LTX-2.5; „refine“: MiniMax H3 in zwei Durchgängen (seit 1.9.15) */
  quality?: 'standard' | 'dfr' | 'refine' | null
  /** Entwurf (seit 1.10.0, features.draft_stage): nur die erste Stufe dieses Clips; finalizeVideo rechnet ihn fertig */
  draft?: boolean
  temporal_upscale?: boolean
  fast_decode?: boolean
  auto_duration?: boolean
  audio_asset_id?: string | null
  motion_speed?: number
  /** LTX: Kompression des Startbilds 0–100, null = Vorgabe (33, seit 1.9.2) */
  img_compression?: number | null
  /** Nur Modelle mit features.audio_prompt (Kandinsky 6): was zu hören ist, getrennt vom Bild */
  audio_prompt?: string
  /** verlustfreie Kopie (FFV1/MKV) neben dem MP4, Vorgabe an */
  master?: boolean
  /** Studio-Projekt: das Ergebnis gleich in seinen Ordner statt in den Verlauf (seit 0.5.15) */
  project_id?: string | null
  /** LTX-2.5: ein vorhandenes Video fortsetzen */
  extend_asset_id?: string | null
  /** LTX-2.5 Layout-To-Render (seit 0.5.36): grobes Layout-Video gibt Kamera und Bewegung vor */
  guide_asset_id?: string | null
}

/** POST /api/image/restore (server: schemas.RestoreImageRequest). */
/** auto (Vorgabe): der Upsampler von FLUX 3 prüft auf Wasserflecken und Rissnetze -> thorough, sonst gentle. */
export type RestoreMode = 'auto' | 'thorough' | 'gentle'

export interface RestoreParams {
  image_asset_id: string
  repair: boolean
  repair_mode: RestoreMode
  colorize: boolean
  sharpen: boolean
  scale: number
  notes: string
  batch_size: number
  model_id?: string | null
  upscale_model_id?: string | null
  seed?: number | null
  /** Studio-Projekt: das Ergebnis gleich in seinen Ordner statt in den Verlauf (seit 0.5.15) */
  project_id?: string | null
}

/** VHS-Bereich (seit 0.5.16): Ergebnis von POST /api/vhs/analyze (server/nvai/vhs_tools.py analyze) */
export interface VhsInfo {
  width: number
  height: number
  fps: [number, number]
  seconds: number | null
  codec: string
  standard: 'PAL' | 'NTSC' | 'other'
  interlaced: boolean
  parity: 'tff' | 'bff'
  aspect: '4:3' | '16:9'
  square_size: [number, number]
  crop: { left: number; top: number; right: number; bottom: number }
  out_fps: [number, number]
  audio: { codec: string; rate: number; channels: number } | null
  sar?: [number, number] | null
  /** 16:9-Datei ohne seitliche Säulen: vom Wandler vermutlich von 4:3 in die Breite gezogen */
  stretched?: boolean
  suggest_aspect?: 'source' | '4:3'
  /** Bildtakt einer 30-fps-Aufnahme: 50to30 = aus 50 Halbbildern/s ausgewählt (Schritte 40/40/20 ms) */
  cadence?: { kind: 'unknown' | 'native' | 'even' | 'mixed' | '50to30' | '25to30'; windows: number }
  /** Sprung an 8-px-Rastergrenzen gegen dazwischen; über 1,1 = sichtbare Blockkanten */
  blockiness?: number
  blocky?: boolean
}

export type VhsAspect = 'auto' | 'source' | '4:3' | '16:9'
export type VhsDeinterlace = 'auto' | 'double' | 'single' | 'off'
export type VhsDenoise = 'off' | 'light' | 'medium' | 'strong'
export type VhsAiSize = '720' | '1080' | 'original'
export type VhsSharpen = 'off' | 'light' | 'medium' | 'strong'
export type VhsChroma = 'off' | 'clean' | 'strong'

export interface VhsSettings {
  deinterlace: VhsDeinterlace
  parity: 'auto' | 'tff' | 'bff'
  crop: [number, number, number, number]
  aspect: VhsAspect
  denoise: VhsDenoise
  /** Farbflecken: clean = neue Farbstufe (auch true), strong = Filter vom 28.10. nachmittags, off */
  chroma_denoise: boolean | VhsChroma
  /** Blockkanten der Kompression glätten (Vorschlag der Analyse) */
  deblock: boolean
  sharpen: VhsSharpen
  /** Takt glätten: 30 fps aus einem 50-Hz-Band mit RIFE-Zwischenbildern auf 50 fps (cadence 50to30) */
  smooth: boolean
  chroma_shift: number
  levels: boolean
  deflicker: boolean
  stabilize: boolean
  ai: boolean
  ai_size: VhsAiSize
  audio_denoise: boolean
  loudnorm: boolean
  codec: 'h264' | 'hevc'
}

export interface VhsAnalysis {
  asset_id: string
  info: VhsInfo
  defaults: VhsSettings
  thumb_url: string
  estimate: { frames: number; classic_s: number; ai_s: number; total_s: number }
}

export interface VhsParams extends VhsSettings {
  asset_id: string
  preview: boolean
  start: number
  duration?: number | null
  upscale_model_id?: string | null
  project_id?: string | null
}

export interface Mesh3DParams {
  image_asset_id: string
  model_id?: string | null
  steps?: number
  guidance?: number
  seed?: number | null
  faces?: number
  remove_background?: boolean
  /** Vorderseite aus dem Bild (seit 0.5.10): Quellbild auf die sichtbare Vorderseite projizieren */
  project_front?: boolean
  /** Nur TRELLIS.2 */
  resolution?: number
  texture_size?: number
  background_mode?: 'birefnet' | 'flood' | 'alpha'
  clean_specks?: boolean
  speck_ratio?: number
}

/** Der Server antwortet nicht (beendet, startet gerade neu, wird aktualisiert). Ein TypeError wie der des Browsers, aber mit
 *  lesbarem Satz statt „Failed to fetch“ (seit 1.9.16). */
export class ServerGoneError extends TypeError {
  constructor() {
    super(t('NVAI-open antwortet nicht. Läuft das Programm noch? Sobald es wieder da ist, geht es hier weiter.',
      'NVAI-open does not answer. Is the program still running? As soon as it is back, this page continues.'))
  }
}

async function call(path: string, init?: RequestInit): Promise<Response> {
  try {
    return await fetch(path, init)
  } catch (e) {
    if (e instanceof DOMException) throw e // abgebrochen
    throw new ServerGoneError()
  }
}

/** Liefert der Server inzwischen eine andere Fassung der Oberfläche aus als die, die hier läuft (nach einem Update)? */
export async function pageOutdated(): Promise<boolean> {
  const mine = [...document.scripts].map((s) => s.getAttribute('src') ?? '').find((s) => /\/assets\/index-/.test(s))
  if (!mine) return false // Entwicklungsserver
  const res = await call('/', { cache: 'no-store' })
  return res.ok && !(await res.text()).includes(mine)
}

export async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await call(path, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      // Der Server antwortet in derselben Sprache (Modelltexte, Hinweise, Fehler).
      'Accept-Language': getLang(),
      ...(init?.headers ?? {}),
    },
  })
  if (!res.ok) {
    const body = await res.text()
    let code: string | undefined
    if (res.status === 409) {
      let detail: { code?: string; message?: string; busy?: GpuProcess[]; others?: GpuProcess[] } | null = null
      try { detail = JSON.parse(body).detail } catch { /* kein JSON */ }
      if (detail && typeof detail === 'object') code = detail.code
      if (detail && code === 'gpu_busy') {
        throw new GpuBusyError(String(detail.message ?? ''), detail.busy ?? [], detail.others ?? [])
      }
    }
    // code (etwa „resting“): Damit unterscheidet ein Kasten einen Fehler von „bitte warten“
    throw Object.assign(new Error(errorText(body)), { code })
  }
  return res.json() as Promise<T>
}

/** Angemeldete Remote-GPU (seit 1.12.0, remote.py): gemieteter Linux-Server mit NVIDIA-Karte */
export interface RemoteServer {
  id: string
  name: string
  host: string
  port: number
  user: string
  provider: string | null
  provider_name: string | null
  /** Seite des Anbieters, auf der man den Server anhält */
  manage_url: string | null
  price_h: number | null
  currency?: string | null
  card: { index: number; name: string; vram_total_gb: number; vram_used_mb: number | null; compute_cap: number | null; driver: string }
  cards: number
  os: string | null
  cpus: number | null
  ram_gb: number | null
  disk_free_gb: number
  driver_ok: boolean
  warnings: string[]
  connected: boolean
  error: string | null
  uptime_s: number | null
  /** ComfyUI von NVAI-open ist dort eingerichtet und passt zu dieser Fassung; outdated: eingerichtet, aber älter */
  ready: boolean
  outdated: boolean
  /** Einrichten läuft (error null) oder schlug fehl */
  installing: { progress: number; stage: string; error: string | null } | null
  disk_total_gb?: number | null
  /** Dienste auf dem Server, die ohne Anmeldung antworten, etwa ein vorinstalliertes ComfyUI */
  open: { port: number; name: string }[]
  /** Alle gefundenen ComfyUI und Jupyter. open: antwortet jedem ohne Passwort, login: verlangt eine Anmeldung, local: nur
   *  vom Server selbst erreichbar; own: das ComfyUI von NVAI-open */
  services: { port: number; name: string; state: 'open' | 'login' | 'local'; own?: boolean }[]
  /** Zeitpunkt der letzten Prüfung (Sekunden seit 1970) */
  checked: number | null
  /** „Alles automatisch einrichten“ (remote_auto.py); null = nie begonnen oder weggeklickt */
  auto?: RemoteAutoState | null
  /** Anbindung an den Anbieter (remote_provider.py); null = für diesen Anbieter gibt es keine */
  power?: {
    key: boolean; key_url: string; status: string | null; alive: boolean | null; locked: boolean; checked: number | null
    frozen_pct: number | null; stopped_pct: number | null; auto_start: boolean
    /** Er ruht. why: provider = dort von Hand, sonst von NVAI-open auf Klick; state: angehalten („stopped“) oder eingefroren
     *  („frozen“, auch alte Einträge ohne Angabe). NVAI-open hält nur an, es friert nie ein */
    asleep: { at: number; why: string; state?: string } | null
    /** Starts aus dem Eingefrorenen in den letzten drei Stunden, soweit NVAI-open sie mitbekam */
    starts: number
    /** So oft wurde er in den letzten drei Stunden angehalten, soweit NVAI-open es mitbekam */
    stops: number
    /** Nach drei Starts in drei Stunden startet der Anbieter einen eingefrorenen Server erst ab hier wieder; null = keine Sperre */
    blocked_until: number | null
    /** Der Start ist bestellt, der Server antwortet noch nicht (meist zwei bis drei Minuten) */
    starting?: boolean
  } | null
  /** Läuft, aber dort rechnet seit so vielen Minuten nichts (remote_watch.py); cost: was das kostete */
  idle?: { minutes: number; cost: number | null } | null
  /** Erinnern, wenn dort nichts mehr rechnet */
  remind?: boolean
  /** So viele Läufe rechnet oder reiht dort gerade ein anderes NVAI-open ein (zuletzt nachgesehen, höchstens 90 s alt) */
  others?: number
}

export interface RemoteAutoState {
  state: 'running' | 'error' | 'paused' | 'done'
  error?: string | null
  models: string[]
  steps: { id: string; status: 'waiting' | 'running' | 'done' | 'error'; progress: number; text: string; seconds: number | null }[]
  /** Probebild: Adresse, solange es im Verlauf liegt, und wie lange es dauerte */
  image?: string | null
  seconds?: number | null
}

/** Vorschlag für „Alles automatisch einrichten“ (GET /api/remote/{id}/auto) */
export interface RemoteAutoPlan { tasks: SetupTask[]; suggested: string[]; program_gb: number; free_gb: number }

/** Platte des Servers in GB (GET /api/remote/{id}/storage) */
export interface RemoteStorage {
  total_gb: number
  used_gb: number
  free_gb: number
  models_gb: number
  /** ComfyUI und PyTorch von NVAI-open */
  program_gb: number
  /** alles andere auf dem Server */
  rest_gb: number
  models: { id: string; name: string; kind: ModelKind; gb: number; shared_gb: number; files: number }[]
  shared: { path: string; gb: number; used_by: string[] }[]
  /** Dateien, die kein fertig geladenes Modell braucht; used_by: Modelle, zu denen sie gehören würden */
  loose: { path: string; gb: number; partial: boolean; loading: boolean; used_by: string[] }[]
}

/** active: die Remote-GPU, auf der gerechnet wird, null = dieser PC (here) */
export interface RemoteState {
  servers: RemoteServer[]
  active: string | null
  here: { name: string | null; vram_gb: number | null }
}

/** Ein Prozess auf der GPU (seit 1.9.11, gpu_busy.py) */
export interface GpuProcess { pid: number; name: string; load_pct: number; vram_mb: number; engines?: Record<string, number> }

/** 409 gpu_busy (seit 1.9.11; Nutzer 19.12.2026: „GPU FREI? AUCH IM STUDIO!!!!!“): ein fremdes Programm rechnet auf
 *  der Grafikkarte oder belegt viel Grafikspeicher. */
export class GpuBusyError extends Error {
  busy: GpuProcess[]
  others: GpuProcess[]
  constructor(message: string, busy: GpuProcess[], others: GpuProcess[]) {
    super(message)
    this.busy = busy
    this.others = others
  }
}

/** Fragt, ob trotz belegter GPU gerechnet werden soll (eigenes Fenster, ohne React, damit jeder Aufrufer es bekommt). */
function confirmGpuBusy(e: GpuBusyError): Promise<boolean> {
  return new Promise((resolve) => {
    const back = document.createElement('div')
    back.className = 'modal-backdrop'
    const box = document.createElement('div')
    box.className = 'modal gpu-busy-dialog'
    box.setAttribute('role', 'dialog')
    box.setAttribute('aria-modal', 'true')
    const h = document.createElement('h3')
    h.textContent = t('Die GPU ist nicht frei', 'The GPU is not free')
    const p = document.createElement('p')
    p.className = 'small'
    p.textContent = t(
      'Diese Programme rechnen gerade auf der Grafikkarte oder belegen viel Grafikspeicher. Daneben wird der Auftrag langsamer, und Windows kann Grafikspeicher auslagern.',
      'These programs are computing on the graphics card or hold much of its memory. Next to them the job runs slower, and Windows may swap graphics memory.')
    const ul = document.createElement('ul')
    for (const r of e.busy) {
      const li = document.createElement('li')
      const bits = [`PID ${r.pid}`]
      if (r.load_pct >= 1) bits.push(t(`${Math.round(r.load_pct)} % Last`, `${Math.round(r.load_pct)} % load`))
      if (r.vram_mb >= 100) bits.push(`${decimal((r.vram_mb / 1024).toFixed(1))} GB`)
      li.textContent = `${r.name} · ${bits.join(' · ')}`
      ul.appendChild(li)
    }
    const hint = document.createElement('p')
    hint.className = 'small muted'
    hint.textContent = t('Am besten das Programm beenden und dann noch einmal erzeugen.',
      'Best close the program and then generate again.')
    const row = document.createElement('div')
    row.className = 'modal-close gpu-busy-actions'
    const cancel = document.createElement('button')
    cancel.type = 'button'
    cancel.className = 'btn'
    cancel.textContent = t('Abbrechen', 'Cancel')
    const go = document.createElement('button')
    go.type = 'button'
    go.className = 'btn primary'
    go.textContent = t('Trotzdem rechnen', 'Compute anyway')
    row.append(cancel, go)
    box.append(h, p, ul, hint, row)
    back.appendChild(box)
    const done = (ok: boolean) => {
      window.removeEventListener('keydown', onKey, true)
      back.remove()
      resolve(ok)
    }
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === 'Escape') { ev.stopPropagation(); done(false) }
    }
    cancel.onclick = () => done(false)
    go.onclick = () => done(true)
    back.onmousedown = (ev) => { if (ev.target === back) done(false) }
    window.addEventListener('keydown', onKey, true)
    document.body.appendChild(back)
    cancel.focus()
  })
}

/** Langer GPU-Auftrag mit Rückfrage, wenn die GPU belegt ist: erst ohne, nach „Trotzdem rechnen“ mit ignore_busy_gpu. */
export async function withGpuCheck<T>(run: (ignoreBusyGpu: boolean) => Promise<T>): Promise<T> {
  try {
    return await run(false)
  } catch (e) {
    if (!(e instanceof GpuBusyError)) throw e
    if (await confirmGpuBusy(e)) return run(true)
    throw new Error(t('Nicht gestartet: Die GPU ist nicht frei.', 'Not started: the GPU is not free.'))
  }
}

/** Langer GPU-Auftrag, dessen Anfrage kein eigenes Feld dafür hat (seit 1.9.16): fragt nach, wenn die Karte belegt ist. */
function gpuPost<T>(path: string, body: unknown): Promise<T> {
  return withGpuCheck((ignore) => req<T>(ignore ? `${path}?ignore_busy_gpu=true` : path,
    { method: 'POST', body: JSON.stringify(body) }))
}

/** Fehlertext einer Serverantwort: FastAPI schickt {detail: "…"}, bei ungültigen Feldern (422) aber eine Liste
 * [{loc, msg}] -- die erschien sonst als „[object Object]“, und niemand sah, welches Feld nicht passt. */
export function errorText(body: string): string {
  try {
    const detail = JSON.parse(body).detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail)) {
      return detail
        .map((d: { loc?: unknown[]; msg?: string }) => {
          const field = (d.loc ?? []).filter((x) => x !== 'body').join('.')
          return field ? `${field}: ${d.msg ?? ''}` : String(d.msg ?? '')
        })
        .join('; ')
    }
    if (detail != null && typeof detail.message === 'string') return detail.message
    if (detail != null) return JSON.stringify(detail)
  } catch {
    /* Klartext-Fehler unveraendert lassen */
  }
  if (body.trim() === 'Internal Server Error') {
    return t('Im Server ist etwas schiefgegangen. „Problem melden“ oben legt die Ursache in den Bericht.',
      'Something went wrong in the server. "Report a problem" at the top puts the cause into the report.')
  }
  return body.slice(0, 400)
}

/** Welche Upsampler-Fassung die Karte der Sprachmodelle bekommt und ob sie ganz hineinpasst. */
/** Was die zweite Karte übernimmt (seit 1.16.0): Clips parallel, Bilder und Ton nebenher, das Sprachmodell */
export type SecondUse = 'clips' | 'jobs' | 'text' | 'voice' | 'split'
export interface SecondCard {
  available: boolean
  on: boolean
  card: number | null
  name?: string | null
  vram_gb?: number | null
  uses?: Record<SecondUse, boolean>
  /** ready: Modelle, deren Prompts sie lesen kann; missing: Zusatzdatei, ohne die FLUX 3 dort nicht liest */
  text?: { ready: string[]; missing: { model_id: string; size_gb: number } | null } | null
  /** null ohne MiniMax-Modell; missing: Ihr fehlt noch tela, das MiniMax-Clips dort rechnet */
  clips?: { missing: { size_mb: number; loading: boolean; error: string | null } | null } | null
  /** Sprachmodelle, die sie spricht, und Bildmodelle, die auf beiden Karten zugleich rechnen (seit 1.17.0); leer = keines geladen */
  voice?: { ready: string[] } | null
  split?: { ready: string[] } | null
}

export interface UpsamplerFit {
  variant: 'int8' | 'w4a8' | 'bf16'
  need_gb: number
  card: number
  card_gb: number | null
  fits: boolean
}

/** Im Video tauschen (seit 1.8.7): restyle = Aussehen ändern, pose_edit = Haltung ändern, motion = Bewegung übernehmen */
export type VideoEditMode = 'restyle' | 'pose_edit' | 'motion'
export interface VideoEditBody {
  asset_id: string
  mode: VideoEditMode
  instruction?: string
  image_asset_id?: string | null
  match_pose?: boolean
  prompt?: string
  keep_audio?: boolean
  seed?: number | null
  project_id?: string | null
}

export const api = {
  health: () => req<Health>('/api/health'),
  /** ui (seit 0.5.42): Bereiche, die nur auf Wunsch erscheinen, etwa {vhs: true} aus <Daten>/ui.json */
  version: () => req<{ version: string; comfyui: string | null; ui?: { vhs?: boolean } }>('/api/version'),
  /** Neuere Version auf GitHub? (3.12.2026) url: Release-Seite mit dem Setup */
  update: () => req<UpdateInfo>('/api/update'),
  /** Einrichtungsassistent: mit analyze die Prüfung des Rechners samt Lesemessung (einige Sekunden) */
  setup: (analyze = true) => req<SetupData>(`/api/setup?analyze=${analyze}`),
  /** nur der Stand (nach einem Update noch nicht geöffnet?), ohne Modellplan und Prüfung */
  setupState: () => req<{ state: SetupState }>('/api/setup?analyze=false&plan=false'),
  setupSave: (mode: 'auto' | 'expert', tasks: string[], later = false) =>
    req<SetupState>('/api/setup', { method: 'PUT', body: JSON.stringify({ mode, tasks, later }) }),
  /** Auf die neue oder eine gewählte Grafikkarte umstellen (seit 1.9.15): das Setup-Skript beendet NVAI-open, lädt und
   *  startet es neu */
  setupRuntime: (pick?: Pick<GpuChoice, 'vendor' | 'index'>) =>
    req<{ ok: boolean }>('/api/setup/runtime', { method: 'POST', body: pick && JSON.stringify(pick) }),
  startBackend: () => req<{ started: boolean }>('/api/backend/start', { method: 'POST' }),
  freeVram: () => req<{ ok: boolean; freed: string[] }>('/api/backend/free', { method: 'POST' }),
  /** Auswahlrunden (seit 1.9.11): ein Agent legt Kandidaten vor, der Nutzer wählt im Fenster */
  selections: (status?: 'open') => req<SelectionBrief[]>(`/api/selection${status ? `?status=${status}` : ''}`),
  selection: (id: string) => req<SelectionRound>(`/api/selection/${id}`),
  answerSelection: (id: string, body: { picks: Record<string, string[]>; notes: Record<string, string>; redo: string[] }) =>
    req<SelectionRound>(`/api/selection/${id}/answer`, { method: 'POST', body: JSON.stringify(body) }),
  cancelSelection: (id: string) => req<SelectionBrief>(`/api/selection/${id}`, { method: 'DELETE' }),
  gpus: () =>
    req<{ gpus: GpuInfo[]; assignment: Record<GpuRole, number>; vendor: GpuInfo['vendor'] | null; cards?: GpuChoice[];
      separate_text_backend: boolean; recommended?: Record<GpuRole, number>; auto?: boolean
      /** zweite Karte, die der stärksten Arbeit abnimmt (seit 1.16.0) */
      second?: SecondCard
      upsampler?: UpsamplerFit | null }>('/api/gpus'),
  /** Teilangaben verschieben einzelne Aufgaben; {auto: true} stellt die automatische Verteilung her; {vendor, index} (seit
   *  1.9.15) nimmt alles auf diese Karte. Danach laden die Anzeigen neu (useGpusChanged). */
  setGpus: (a: Partial<Record<GpuRole, number>> | { auto: true } | { second: boolean | Partial<Record<SecondUse, boolean>> }
    | Pick<GpuChoice, 'vendor' | 'index'>) =>
    req<{ assignment: Record<GpuRole, number>; separate_text_backend: boolean; auto?: boolean }>(
      '/api/gpus', { method: 'PUT', body: JSON.stringify(a) },
    ).then((r) => { window.dispatchEvent(new Event('nvai-gpus')); return r }),
  /** Remote-GPU (seit 1.12.0): host nimmt auch den ganzen SSH-Befehl; das Passwort wird nicht gespeichert */
  remote: () => req<RemoteState>('/api/remote'),
  remoteKey: () => req<{ public_key: string }>('/api/remote/key'),
  registerRemote: (b: { host: string; port?: string | number; user: string; password?: string; price_h?: string; name?: string }) =>
    req<RemoteServer>('/api/remote', { method: 'POST', body: JSON.stringify(b) }),
  checkRemote: (id: string) => req<RemoteServer>(`/api/remote/${id}/check`, { method: 'POST' }),
  /** auto_start: für einen Auftrag starten; remind: erinnern, wenn dort nichts mehr rechnet */
  updateRemote: (id: string, b: { host?: string; port?: string | number; user?: string; name?: string; price_h?: string; auto_start?: boolean; remind?: boolean }) =>
    req<RemoteServer>(`/api/remote/${id}`, { method: 'PATCH', body: JSON.stringify(b) }),
  forgetRemote: (id: string, clean: boolean) => req<{ ok: boolean; cleaned: boolean; shared?: boolean }>(`/api/remote/${id}?clean=${clean}`, { method: 'DELETE' })
    .then((r) => { window.dispatchEvent(new Event('nvai-gpus')); return r }),
  /** Modelle, die dort rechnen können, mit Empfehlung, Größe und Zeiten für seine Karte; gilt auch, während dieser PC rechnet */
  remoteModels: (id: string) => req<{ models: ModelInfo[]; estimates: HardwareInfo['estimates'] }>(`/api/remote/${id}/models`),
  /** Verbindet, wenn nötig, und liest die Platte neu */
  remoteStorage: (id: string) => req<RemoteStorage>(`/api/remote/${id}/storage`),
  deleteRemoteModel: (id: string, model_id: string) => req<DeleteResult>(`/api/remote/${id}/models/${model_id}`, { method: 'DELETE' }),
  deleteRemoteFiles: (id: string, paths: string[]) =>
    req<{ freed_gb: number }>(`/api/remote/${id}/files/delete`, { method: 'POST', body: JSON.stringify({ paths }) }),
  /** Alles in einem Zug: Programme, Modelle, Umschalten, Probebild; Stand unter auto, noch einmal aufgerufen geht es weiter */
  remoteAutoPlan: (id: string) => req<RemoteAutoPlan>(`/api/remote/${id}/auto`),
  remoteAutoStart: (id: string, models: string[]) =>
    req<RemoteState>(`/api/remote/${id}/auto`, { method: 'POST', body: JSON.stringify({ models }) }),
  remoteAutoStop: (id: string) => req<RemoteState>(`/api/remote/${id}/auto`, { method: 'DELETE' }),
  /** Beim Anbieter nachsehen, ob er läuft */
  remotePowerState: (id: string) => req<RemoteState>(`/api/remote/${id}/power`),
  /** Beim Anbieter starten oder anhalten (eingefroren wird nie), mit dem gemerkten API-Schlüssel */
  remotePower: (id: string, on: boolean, force = false) => req<RemoteState>(`/api/remote/${id}/power`, { method: 'PUT', body: JSON.stringify(force ? { on, force } : { on }) }),
  /** Rechnet dort gerade ein anderes NVAI-open (zweiter PC, Mac, jemand aus dem Team)? */
  remoteUse: (id: string) => req<{ others: number }>(`/api/remote/${id}/use`),
  /** „Noch nicht“: Die Uhr für die Erinnerung beginnt neu */
  remoteKeep: (id: string) => req<RemoteState>(`/api/remote/${id}/keep`, { method: 'POST' }),
  /** API-Schlüssel des Anbieters prüfen und verschlüsselt merken; leer = vergessen */
  remoteProviderKey: (provider: string, key: string) =>
    req<RemoteState>(`/api/remote/provider/${provider}/key`, { method: 'PUT', body: JSON.stringify({ key }) }),
  /** ComfyUI und PyTorch auf dem Server einrichten; läuft im Hintergrund, Stand unter installing */
  setupRemote: (id: string) => req<RemoteState>(`/api/remote/${id}/setup`, { method: 'POST' }),
  /** Wo Bilder, Videos und Musik rechnen: eine eingerichtete Remote-GPU oder null = dieser PC. Danach laden Karte,
   *  Modelle und Zeiten neu (useGpusChanged). */
  computeOn: (id: string | null) => req<RemoteState>('/api/remote/active', { method: 'PUT', body: JSON.stringify({ id }) })
    .then((r) => { window.dispatchEvent(new Event('nvai-gpus')); return r }),
  /** Rechenweg für Bilder und Videos (seit 0.5.35) */
  engine: () => req<EngineState>('/api/engine'),
  /** vulkan_vram_gb (seit 1.9.15): null = automatisch */
  /** install (seit 1.16.0): tela für die zweite Karte laden, ohne die Wahl der stärksten zu ändern */
  setEngine: (a: { engine?: EngineId; sdcpp_backend?: 'auto' | SdcppBackend; minimax_engine?: MinimaxEngine;
    vulkan_vram_gb?: number | null } | { install: 'tela' }) =>
    req<EngineState>('/api/engine', { method: 'PUT', body: JSON.stringify(a) })
      // Menü der Speicher-Anzeige und „Deine Hardware“ können zugleich offen sein: beide zeigen den neuen Stand (useEngine)
      .then((r) => { window.dispatchEvent(new CustomEvent('nvai-engine', { detail: r })); return r }),
  /** Stoppt den laufenden GPU-Job (Generierung), nicht die Downloads. */
  cancelCurrentJob: () =>
    req<{ ok: boolean; job_id?: string; stopped?: string[]; reason?: string }>(
      '/api/jobs/current/cancel',
      { method: 'POST' },
    ),
  backendLog: () => req<{ log: string }>('/api/backend/log'),

  models: (kind?: ModelKind) => req<ModelInfo[]>(`/api/models${kind ? `?kind=${kind}` : ''}`),
  /** clean=true löscht einen unvollständigen Stand vorher und lädt frisch. server_id: auf diese Remote-GPU; null = auf
   *  diesen PC, auch wenn gerade eine Remote-GPU rechnet; ohne Angabe auf den Rechner, der gerade rechnet. */
  downloadModel: (model_id: string, clean = false, server_id?: string | null) =>
    req<Job>(server_id === null ? '/api/models/download?here=1' : '/api/models/download', {
      method: 'POST',
      body: JSON.stringify({ model_id, clean, server_id: server_id ?? undefined }),
    }),
  hfTokenStatus: () => req<{ logged_in: boolean; name: string | null }>('/api/settings/hf-token'),
  setHfToken: (token: string) =>
    req<{ logged_in: boolean; name: string | null }>('/api/settings/hf-token', {
      method: 'POST',
      body: JSON.stringify({ token }),
    }),
  deleteHfToken: () =>
    req<{ logged_in: boolean; name: string | null }>('/api/settings/hf-token', {
      method: 'DELETE',
    }),
  searchHf: (q: string, limit = 50, kind?: 'lora') =>
    req<HfResult[]>(`/api/models/search?q=${encodeURIComponent(q)}&limit=${limit}${kind ? `&kind=${kind}` : ''}`),
  civitaiStatus: () => req<{ logged_in: boolean; name: string | null }>('/api/settings/civitai'),
  setCivitaiToken: (token: string) =>
    req<{ logged_in: boolean; name: string | null }>('/api/settings/civitai', {
      method: 'POST', body: JSON.stringify({ token }),
    }),
  deleteCivitaiToken: () =>
    req<{ logged_in: boolean; name: string | null }>('/api/settings/civitai', { method: 'DELETE' }),
  searchCivitai: (q: string, loraBase?: string) =>
    req<CivitaiResult[]>(
      `/api/civitai/search?q=${encodeURIComponent(q)}&limit=40${loraBase ? `&lora_base=${encodeURIComponent(loraBase)}` : ''}`,
    ),
  checkCivitai: (r: CivitaiResult) =>
    req<CivitaiCheck>(
      `/api/civitai/check?url=${encodeURIComponent(r.url)}&base_model=${encodeURIComponent(r.base_model)}`,
    ),
  /** Lädt eine Civitai-LoRA direkt von dort und nimmt sie in den Katalog auf. */
  downloadCivitai: (r: CivitaiResult, family: string, trigger: string) =>
    req<Job>('/api/models/download', {
      method: 'POST',
      body: JSON.stringify({
        repo: `civitai/${r.name.replace(/[^\w.-]+/g, '_').slice(0, 60)}`,
        file: r.file, kind: 'lora', family, workflow: null, target: 'loras',
        license: r.commercial ? `Civitai: ${r.commercial}` : 'Civitai',
        size_gb: r.size_gb, url: r.url, source_url: r.page, trigger,
      }),
    }),
  inspectHf: (repo: string, file: string) =>
    req<HfCheck>(
      `/api/models/inspect?repo=${encodeURIComponent(repo)}&file=${encodeURIComponent(file)}`,
    ),
  /** Lädt eine geprüfte Datei aus der Suche und nimmt sie in den Katalog auf. */
  downloadChecked: (c: HfCheck, license: string) =>
    req<Job>('/api/models/download', {
      method: 'POST',
      body: JSON.stringify({
        repo: c.repo,
        file: c.file,
        target: c.target || 'checkpoints',
        kind: c.kind || 'image',
        family: c.family,
        workflow: c.workflow,
        license: license || null,
        size_gb: c.size_gb,
        based_on: c.based_on || null,
        second: c.second || null,
        ...(c.kind === 'lora'
          ? { kind: 'lora', target: 'loras', workflow: null, trigger: c.trigger ?? '' }
          : {}),
      }),
    }),
  /** Eigene Dateien auf diesem PC (seit 1.15.0): ansehen und einbinden, nur vom selben PC aus. */
  lookOwnModels: (path: string) => req<OwnFiles>('/api/models/own/look', { method: 'POST', body: JSON.stringify({ path }) }),
  addOwnModel: (path: string) => req<{ model_id: string; name: string; kind: ModelKind; installed: boolean }>(
    '/api/models/own/add', { method: 'POST', body: JSON.stringify({ path }) }),
  /** forget: auch den Eintrag aus der Suche oder von Hand herausnehmen, nicht nur die Dateien */
  deleteModel: (model_id: string, forget = false) =>
    req<DeleteResult>(`/api/models/${model_id}${forget ? '?forget=true' : ''}`, { method: 'DELETE' }),
  /** Prüft eine LoRA-Datei vor dem Hochladen. An den Server geht nur ihr Anfang: 8 Byte Kopflänge und der
   * safetensors-Kopf (meist wenige KB), nicht die ganze Datei. */
  inspectLora: async (file: File) => {
    const first = new DataView(await file.slice(0, 8).arrayBuffer())
    let end = Math.min(8, file.size)
    if (first.byteLength === 8) {
      // Kopflänge als 64-Bit-Zahl (little endian). Was nicht passt, schickt nur die 8 Byte; der Server meldet es.
      const n = first.getUint32(0, true) + first.getUint32(4, true) * 2 ** 32
      if (n > 0 && n <= 64 * 1024 * 1024 && 8 + n <= file.size) end = 8 + n
    }
    return req<LoraCheck>(`/api/loras/inspect?file_name=${encodeURIComponent(file.name)}`, {
      method: 'POST', body: file.slice(0, end), headers: { 'Content-Type': 'application/octet-stream' },
    })
  },
  /** Lädt eine LoRA-Datei hoch und ordnet sie zu. XHR statt fetch: nur so gibt es den Fortschritt beim Senden. */
  uploadLora: (file: File, a: LoraAssignment, onProgress?: (fraction: number) => void, signal?: AbortSignal) =>
    new Promise<LoraUploadResult>((resolve, reject) => {
      const q = new URLSearchParams({
        file_name: file.name, family: a.family, name: a.name, trigger: a.trigger, expert: a.expert ?? '',
      })
      const xhr = new XMLHttpRequest()
      xhr.open('POST', `/api/loras/upload?${q}`)
      xhr.setRequestHeader('Content-Type', 'application/octet-stream')
      xhr.setRequestHeader('Accept-Language', getLang())
      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable) onProgress?.(e.loaded / e.total)
      }
      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) resolve(JSON.parse(xhr.responseText) as LoraUploadResult)
        else reject(new Error(errorText(xhr.responseText)))
      }
      xhr.onerror = () =>
        reject(new Error(t('Verbindung zum Server unterbrochen.', 'The connection to the server was interrupted.')))
      xhr.onabort = () => reject(new DOMException('aborted', 'AbortError'))
      signal?.addEventListener('abort', () => xhr.abort())
      xhr.send(file)
    }),
  /** Zuordnung einer LoRA aus dem Nutzer-Katalog ändern; fehlende Felder bleiben, wie sie sind. */
  updateLora: (id: string, a: Partial<LoraAssignment>) =>
    req<ModelInfo>(`/api/loras/${encodeURIComponent(id)}`, { method: 'PUT', body: JSON.stringify(a) }),
  // Bereich „Audio“ (seit 17.11.2026)
  audioStatus: () => req<AudioStatus>('/api/audio/status'),
  audioSetup: (o: { env?: boolean; models?: string[] }) => req<Job>('/api/audio/setup', { method: 'POST', body: JSON.stringify(o) }),
  audioModelDelete: (id: string) => req<{ ok: boolean }>(`/api/audio/models/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  audioCreate: (o: { asset_id?: string; path?: string; name?: string }) =>
    req<AudioProject>('/api/audio/projects', { method: 'POST', body: JSON.stringify(o) }),
  audioProject: (id: string) => req<AudioProject>(`/api/audio/projects/${encodeURIComponent(id)}`),
  /** Einlesen wiederholen, etwa nach einem Abbruch oder Fehler (seit 0.5.31; VDR-Fälle lesen ihren Export neu) */
  audioPrepare: (id: string) => req<Job>(`/api/audio/projects/${encodeURIComponent(id)}/prepare`, { method: 'POST' }),
  audioProjectUpdate: (id: string, o: { name?: string }) =>
    req<AudioProject>(`/api/audio/projects/${encodeURIComponent(id)}`, { method: 'PUT', body: JSON.stringify(o) }),
  audioProjectDelete: (id: string) => req<{ ok: boolean; trash: string }>(`/api/audio/projects/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  audioTrash: () => req<AudioTrashEntry[]>('/api/audio/trash'),
  audioTrashRestore: (entry: string) => req<{ ok: boolean; id: string }>(`/api/audio/trash/${encodeURIComponent(entry)}/restore`, { method: 'POST' }),
  audioTrashPurge: (entry: string) => req<{ ok: boolean; count: number; freed: number }>(`/api/audio/trash/${encodeURIComponent(entry)}`, { method: 'DELETE' }),
  audioTrashEmpty: () => req<{ ok: boolean; count: number; freed: number }>('/api/audio/trash', { method: 'DELETE' }),
  audioTrack: (id: string, tid: string, o: Partial<Pick<AudioTrack, 'name' | 'gain_db' | 'mute' | 'solo' | 'color'>>) =>
    req<AudioProject>(`/api/audio/projects/${encodeURIComponent(id)}/tracks/${encodeURIComponent(tid)}`, { method: 'PUT', body: JSON.stringify(o) }),
  audioTrackDelete: (id: string, tid: string) =>
    req<AudioProject>(`/api/audio/projects/${encodeURIComponent(id)}/tracks/${encodeURIComponent(tid)}`, { method: 'DELETE' }),
  audioMarkers: (id: string, markers: AudioMarker[]) =>
    req<AudioProject>(`/api/audio/projects/${encodeURIComponent(id)}/markers`, { method: 'PUT', body: JSON.stringify({ markers }) }),
  audioOp: (id: string, op: AudioOp) => req<Job>(`/api/audio/projects/${encodeURIComponent(id)}/ops`, { method: 'POST', body: JSON.stringify(op) }),
  audioLearn: (id: string, o: { name: string; track: string; steps: number }) =>
    req<Job>(`/api/audio/projects/${encodeURIComponent(id)}/learn`, { method: 'POST', body: JSON.stringify(o) }),
  audioScan: (id: string, track = 't_orig') => req<Job>(`/api/audio/projects/${encodeURIComponent(id)}/scan?track=${encodeURIComponent(track)}`, { method: 'POST' }),
  audioProfileDelete: (id: string, prof: string) =>
    req<AudioProject>(`/api/audio/projects/${encodeURIComponent(id)}/profiles/${encodeURIComponent(prof)}`, { method: 'DELETE' }),
  audioPackageEstimate: (id: string) => req<{ base: number; images: number; video: number; video_name: string | null; originals: Record<string, number>; app: boolean }>(`/api/audio/projects/${encodeURIComponent(id)}/package/estimate`),
  audioPackage: (id: string, o: { dest_dir: string; images: boolean; video: boolean; originals: string[] }) =>
    req<Job>(`/api/audio/projects/${encodeURIComponent(id)}/package`, { method: 'POST', body: JSON.stringify(o) }),
  audioReveal: (id: string, index: number) => req<{ ok: boolean }>(`/api/audio/projects/${encodeURIComponent(id)}/reveal/${index}`, { method: 'POST' }),
  audioExport: (id: string, o: { tracks: { id: string; gain_db: number; mute?: boolean }[]; format: string; into_video: boolean; name?: string; mono?: boolean; region?: [number, number] | null; dest_dir?: string | null }) =>
    req<Job>(`/api/audio/projects/${encodeURIComponent(id)}/export`, { method: 'POST', body: JSON.stringify(o) }),
  // Ton-Forensik (seit 17.11.2026 abends, Server: audio_forensic.py, audio_vdr.py)
  audioSpectro: (id: string, tid: string) =>
    req<Job>(`/api/audio/projects/${encodeURIComponent(id)}/tracks/${encodeURIComponent(tid)}/spectro`, { method: 'POST' }),
  audioActivity: (id: string, tid: string) =>
    req<{ track: string; rate: number; method: string; segments: [number, number][]; speech_seconds: number }>(`/api/audio/projects/${encodeURIComponent(id)}/activity/${encodeURIComponent(tid)}`),
  audioTranscript: (id: string) => req<TranscriptDoc>(`/api/audio/projects/${encodeURIComponent(id)}/transcript`),
  audioHash: (id: string) => req<Job>(`/api/audio/projects/${encodeURIComponent(id)}/hash`, { method: 'POST' }),
  audioVideoLink: (id: string, path: string, method: 'clock' | 'audio' = 'clock') =>
    req<Job>(`/api/audio/projects/${encodeURIComponent(id)}/video`, { method: 'POST', body: JSON.stringify({ path, method }) }),
  audioVideoExport: (id: string, o: { tracks: { id: string; gain_db: number; mute?: boolean }[]; region: [number, number] | null; subtitles: 'none' | 'original' | 'translation'; burn?: boolean; mono: boolean; name?: string; dest_dir?: string | null }) =>
    req<Job>(`/api/audio/projects/${encodeURIComponent(id)}/video/export`, { method: 'POST', body: JSON.stringify(o) }),
  audioRenderVideo: (id: string, o: { panels: string[]; tracks: { id: string; gain_db: number; view: string }[]; region: [number, number] | null; fps: number; mono: boolean; lang: string; spec: { lo: number; hi: number; fmax: number }; dest_dir?: string | null }) =>
    req<Job>(`/api/audio/projects/${encodeURIComponent(id)}/render`, { method: 'POST', body: JSON.stringify(o) }),
  audioVad: (id: string, tracks: string[]) =>
    req<Job>(`/api/audio/projects/${encodeURIComponent(id)}/vad`, { method: 'POST', body: JSON.stringify({ tracks }) }),
  audioAutomix: (id: string, tracks: string[]) =>
    req<Job>(`/api/audio/projects/${encodeURIComponent(id)}/automix`, { method: 'POST', body: JSON.stringify({ tracks }) }),
  audioTranscribe: (id: string, o: { tracks: string[]; source_lang: string; target_lang: string; region: [number, number] | null; translate?: boolean; force?: boolean }) =>
    req<Job>(`/api/audio/projects/${encodeURIComponent(id)}/transcribe`, { method: 'POST', body: JSON.stringify(o) }),
  audioTranscriptSave: (id: string, doc: TranscriptDoc) =>
    req<TranscriptDoc>(`/api/audio/projects/${encodeURIComponent(id)}/transcript`, { method: 'PUT', body: JSON.stringify({ ...doc, client: CLIENT_ID }) }),
  vdrInspect: (path: string) => req<Record<string, any>>('/api/audio/vdr/inspect', { method: 'POST', body: JSON.stringify({ path }) }),
  vdrCreate: (o: { path: string; name?: string }) => req<AudioProject>('/api/audio/vdr/projects', { method: 'POST', body: JSON.stringify(o) }),
  vdrVerify: (id: string) => req<Job>(`/api/audio/projects/${encodeURIComponent(id)}/vdr/verify`, { method: 'POST' }),
  vdrRaw: (id: string, time: number) =>
    req<{ block: string; start: number; lines: { t: number; channel: string; text: string }[] }>(`/api/audio/projects/${encodeURIComponent(id)}/vdr/raw?t=${time}`),
  // LoRA erstellen/Bearbeiten (seit 0.5.29)
  loraTrainStatus: () => req<LoraTrainStatus>('/api/lora-train/status'),
  loraTrainSetup: (parts: ('tool' | 'weights' | 'edit')[]) =>
    req<Job>('/api/lora-train/setup', { method: 'POST', body: JSON.stringify({ parts }) }),
  loraDatasetCreate: (d: { name: string; trigger: string; class_word: string; notes?: string }) =>
    req<LoraDataset>('/api/lora-train/datasets', { method: 'POST', body: JSON.stringify(d) }),
  loraDataset: (id: string) => req<LoraDataset>(`/api/lora-train/datasets/${id}`),
  loraDatasetUpdate: (id: string, d: Partial<Pick<LoraDataset, 'name' | 'trigger' | 'class_word' | 'notes'>>) =>
    req<LoraDataset>(`/api/lora-train/datasets/${id}`, { method: 'PUT', body: JSON.stringify(d) }),
  loraDatasetDelete: (id: string) => req<{ ok: boolean }>(`/api/lora-train/datasets/${id}`, { method: 'DELETE' }),
  loraDatasetAddAssets: (id: string, asset_ids: string[], caption = '') =>
    req<LoraDataset>(`/api/lora-train/datasets/${id}/assets`, { method: 'POST', body: JSON.stringify({ asset_ids, caption }) }),
  loraDatasetAddFolder: (id: string, path: string) =>
    req<LoraDataset>(`/api/lora-train/datasets/${id}/folder`, { method: 'POST', body: JSON.stringify({ path }) }),
  loraDatasetTemplate: (id: string, asset_id: string) =>
    req<LoraDataset>(`/api/lora-train/datasets/${id}/template`, { method: 'POST', body: JSON.stringify({ asset_id }) }),
  loraDatasetGenerate: (id: string, o: { count?: number; notes?: string; replace?: string[]; sources?: string[] }) =>
    req<Job>(`/api/lora-train/datasets/${id}/generate`, { method: 'POST', body: JSON.stringify(o) }),
  loraDatasetSketch: (id: string, asset_id: string) =>
    req<LoraDataset>(`/api/lora-train/datasets/${id}/sketch`, { method: 'POST', body: JSON.stringify({ asset_id }) }),
  loraDatasetDrafts: (id: string, o: { count: number; notes?: string }) =>
    req<Job>(`/api/lora-train/datasets/${id}/drafts`, { method: 'POST', body: JSON.stringify(o) }),
  loraDatasetDraftsClear: (id: string, keep?: string) =>
    req<LoraDataset>(`/api/lora-train/datasets/${id}/drafts${keep ? `?keep=${encodeURIComponent(keep)}` : ''}`, { method: 'DELETE' }),
  loraTemplatePick: (id: string, file: string) =>
    req<LoraDataset>(`/api/lora-train/datasets/${id}/template/pick`, { method: 'POST', body: JSON.stringify({ file }) }),
  loraImageUpdate: (id: string, file: string, d: { caption?: string; status?: 'keep' | 'reject' }) =>
    req<LoraTrainImage>(`/api/lora-train/datasets/${id}/images/${encodeURIComponent(file)}`, { method: 'PUT', body: JSON.stringify(d) }),
  loraImageDelete: (id: string, file: string) =>
    req<LoraDataset>(`/api/lora-train/datasets/${id}/images/${encodeURIComponent(file)}`, { method: 'DELETE' }),
  /** Sofort: der Auftrag. Mit start_at (Unix-Sekunden): der vorgemerkte Lauf mit scheduled = true. */
  loraTrain: (id: string, s: Required<LoraTrainSettings> & { test: boolean; prompts: string[]; start_at?: number }) =>
    req<Job | (LoraRun & { scheduled: true })>(`/api/lora-train/datasets/${id}/train`, { method: 'POST', body: JSON.stringify(s) }),
  loraRun: (id: string) => req<LoraRun>(`/api/lora-train/runs/${encodeURIComponent(id)}`),
  loraRunTest: (id: string, prompts: string[]) =>
    req<Job>(`/api/lora-train/runs/${encodeURIComponent(id)}/test`, { method: 'POST', body: JSON.stringify({ prompts }) }),
  loraRunAdopt: (id: string, checkpoint: string, name: string) =>
    req<{ model: ModelInfo }>(`/api/lora-train/runs/${encodeURIComponent(id)}/adopt`, { method: 'POST', body: JSON.stringify({ checkpoint, name }) }),
  loraRunDelete: (id: string) => req<{ ok: boolean }>(`/api/lora-train/runs/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  loraRunPause: (id: string, mode: 'epoch' | 'now') =>
    req<LoraRun>(`/api/lora-train/runs/${encodeURIComponent(id)}/pause`, { method: 'POST', body: JSON.stringify({ mode }) }),
  loraRunResume: (id: string, o: { epochs?: number; test?: boolean; start_at?: number }) =>
    req<LoraRun & { scheduled?: boolean }>(`/api/lora-train/runs/${encodeURIComponent(id)}/resume`, { method: 'POST', body: JSON.stringify(o) }),
  loraRunBranch: (id: string, o: { checkpoint: string; epochs: number; lr: string; save_every?: number; test?: boolean; start_at?: number }) =>
    req<LoraRun & { scheduled?: boolean }>(`/api/lora-train/runs/${encodeURIComponent(id)}/branch`, { method: 'POST', body: JSON.stringify(o) }),
  loraRunQuick: (id: string, o: { checkpoint: string; prompt: string; strengths: number[]; seed: number }) =>
    req<Job>(`/api/lora-train/runs/${encodeURIComponent(id)}/quicktest`, { method: 'POST', body: JSON.stringify(o) }),
  loraRunLog: (id: string, lines = 80) => req<{ path: string | null; lines: string[] }>(`/api/lora-train/runs/${encodeURIComponent(id)}/log?lines=${lines}`),
  loraRunStateDelete: (id: string) => req<LoraRun>(`/api/lora-train/runs/${encodeURIComponent(id)}/state`, { method: 'DELETE' }),
  attention: () => req<AttentionState>('/api/attention'),
  setAttention: (body: { radeon?: boolean; images?: boolean; headroom?: boolean; kernels?: boolean }) =>
    req<AttentionState>('/api/attention', { method: 'PUT', body: JSON.stringify(body) }),
  /** Abgebrochenen oder abgestürzten Auftrag wieder anstellen (seit 1.6.0): mit Zwischenstand ab der letzten
   *  gesicherten Stufe, sonst von vorn mit denselben Einstellungen und demselben Seed */
  resumeJob: (id: string) => req<Job>(`/api/jobs/${encodeURIComponent(id)}/resume`, { method: 'POST' }),
  /** Unterbrochenen Auftrag nicht fortsetzen: Hinweis weg, Zwischenstände gelöscht (seit 1.6.0) */
  dismissJob: (id: string) =>
    req<{ ok: boolean; freed_bytes: number }>(`/api/jobs/${encodeURIComponent(id)}/dismiss`, { method: 'POST' }),
  /** Von Absturz oder Neustart unterbrochene Aufträge, die noch auf eine Entscheidung warten (seit 1.6.0) */
  interruptedJobs: () => req<Job[]>('/api/jobs?interrupted=true&limit=20'),
  /** Einen Job abbrechen: wartend sofort, Generierung sofort, Download nach dem aktuellen Datenblock. */
  cancelJob: (id: string) =>
    req<{ ok: boolean; job_id?: string; reason?: string; pending?: boolean; stopped?: string[] }>(
      `/api/jobs/${id}/cancel`, { method: 'POST' },
    ),
  cancelDownloads: () =>
    req<{ ok: boolean; cancelled: number; was_running: string | null }>(
      '/api/downloads/cancel',
      { method: 'POST' },
    ),
  cleanupPartial: () =>
    req<{ ok: boolean; cleaned: { model_id: string; name: string }[]; freed_gb: number }>(
      '/api/models/cleanup',
      { method: 'POST' },
    ),
  /** here: für diesen PC, auch wenn gerade eine Remote-GPU rechnet (Einrichtungsassistent) */
  setActiveModel: (model_id: string, here = false) =>
    req<{ active_model: string; kind: ModelKind }>(here ? '/api/models/active?here=1' : '/api/models/active', {
      method: 'POST',
      body: JSON.stringify({ model_id }),
    }),
  /** Favorit setzen/entfernen. Ohne Wert wird umgeschaltet. */
  toggleFavorite: (model_id: string, favorite?: boolean) =>
    req<{ model_id: string; favorite: boolean }>(`/api/models/${model_id}/favorite`, {
      method: 'POST',
      body: JSON.stringify(favorite === undefined ? {} : { favorite }),
    }),
  /** Eigene Genehmigung für die Lizenz des Modells bestätigen oder widerrufen (gilt für alle Modelle der Lizenz). */
  confirmLicense: (model_id: string, confirmed: boolean) =>
    req<{ model_id: string; license: string; confirmed: boolean }>(`/api/models/${model_id}/license`, {
      method: 'POST',
      body: JSON.stringify({ confirmed }),
    }),

  generateImage: (p: ImageParams) =>
    req<Job>('/api/generate/image', { method: 'POST', body: JSON.stringify(p) }),
  /** Prompt ausbauen: der FLUX-3-Upsampler schreibt die volle Bildbeschreibung, für jedes Bildmodell. */
  folders: () => req<FolderSettings>('/api/settings/folders'),
  /** Anschluss für KI-Agenten (seit 0.5.39): MCP-Adresse und stdio-Befehl. */
  mcpInfo: () => req<McpInfo>('/api/mcp'),
  checkFolder: (path: string) =>
    req<{ path: string; free_gb: number | null }>('/api/settings/folders/check', { method: 'POST', body: JSON.stringify({ path }) }),
  browseFolder: (initial: string) =>
    req<{ path: string | null }>('/api/settings/folders/browse', { method: 'POST', body: JSON.stringify({ initial }) }),
  saveFolders: (f: { data_dir?: string; models_dir?: string }) =>
    req<{ saved: Record<string, string>; restart_needed: boolean }>('/api/settings/folders', { method: 'PUT', body: JSON.stringify(f) }),
  restart: () => req<{ ok: boolean }>('/api/restart', { method: 'POST' }),
  report: (description: string) =>
    req<ProblemReport>('/api/report', { method: 'POST', body: JSON.stringify({ description }) }),
  expandPrompt: (p: {
    prompt: string
    /** Nur für Bilder: das geplante Format, nach dem sich der Bildaufbau richtet */
    width?: number; height?: number
    reference_asset_ids?: string[]
    target?: ExpandTarget
    /** Stil, der danach vor den Prompt kommt (Studio): Der ausgebaute Text passt dazu und wiederholt ihn nicht */
    style?: string
    /** Nur scene: Karten der Szene, „Ben = a boy around seven; Lena = a girl“; der Text nennt sie the boy, the girl */
    people?: string
  }) =>
    req<{ prompt: string; expanded: string; seconds: number; facts?: Record<string, string | number> }>(
      '/api/prompt/expand', { method: 'POST', body: JSON.stringify(p) },
    ),
  generateAudio: (p: AudioParams) =>
    req<Job>('/api/generate/audio', { method: 'POST', body: JSON.stringify(p) }),
  generateSpeech: (p: SpeechParams) =>
    req<Job>('/api/generate/speech', { method: 'POST', body: JSON.stringify(p) }),
  generateVideo: (p: VideoParams) =>
    withGpuCheck((ignore) => req<Job>('/api/generate/video',
      { method: 'POST', body: JSON.stringify(ignore ? { ...p, ignore_busy_gpu: true } : p) })),
  generate3D: (p: Mesh3DParams) =>
    req<Job>('/api/generate/3d', { method: 'POST', body: JSON.stringify(p) }),
  /** Foto restaurieren (seit 0.5.11): Schäden entfernen, einfärben, schärfen. */
  restoreImage: (p: RestoreParams) =>
    req<Job>('/api/image/restore', { method: 'POST', body: JSON.stringify(p) }),
  /** Sprechendes Foto (seit 1.8.0): TalkingHead über audio.cpp, Ergebnis Video (und die Stimme, wenn sie neu ist). */
  talkingPhoto: (p: TalkingPhotoParams) =>
    gpuPost<Job>('/api/generate/talking-photo', p),
  /** Gesang mit deiner Stimme (seit 1.11.0): das ganze Lied fertig gemischt, mit stems dazu Stimme und Begleitung einzeln */
  generateSinging: (p: SingingParams) => gpuPost<Job>('/api/generate/singing', p),
  singing: () => req<SingingState>('/api/singing'),
  /** das Modell laden (Stimme und Trennung in einem Download) */
  singingSetup: () => req<Job[]>('/api/singing/setup', { method: 'POST' }),
  /** Video hochskalieren (seit 0.5.23): RelayVSR verdoppelt Breite und Höhe, Ton und Bildrate bleiben. */
  upscaleVideo: (p: { asset_id: string; detail?: number; model_id?: string | null; project_id?: string | null }) =>
    gpuPost<Job>('/api/video/upscale', p),
  /** Einen Entwurf fertig rechnen (seit 1.10.0) oder einen MiniMax-Clip aus „Bestes Bild“ finalisieren (seit 1.9.15: nur der
   *  zweite Durchgang neu, mit den vollen Stufen) */
  finalizeVideo: (p: { asset_id: string; lips?: boolean; project_id?: string | null }) =>
    withGpuCheck((ignore) => req<Job>('/api/video/finalize', { method: 'POST', body: JSON.stringify({ ...p, ignore_busy_gpu: ignore }) })),
  vhsAnalyze: (asset_id: string) =>
    req<VhsAnalysis>('/api/vhs/analyze', { method: 'POST', body: JSON.stringify({ asset_id }) }),
  vhsProcess: (p: VhsParams) => gpuPost<Job>('/api/vhs/process', p),

  /** Bild-Upload als Quelle für Bild→3D. Kein JSON — FormData. `folder`: ein Projektordner (Material im Studio). */
  /** recorded (seit 1.10.1): vorgelesener Text und Sprache einer Stimmaufnahme aus dem Rekorder, dazu ihr Name unter „Meine Stimmen“ */
  upload: async (file: File, folder?: string, recorded?: { said: string; language: string; name?: string }) => {
    const fd = new FormData()
    fd.append('file', file)
    if (folder) fd.append('folder', folder)
    if (recorded) { fd.append('said', recorded.said); fd.append('language', recorded.language); fd.append('voice_name', recorded.name ?? '') }
    // Content-Type setzt der Browser selbst (multipart mit Boundary), die Sprache nicht.
    const res = await call('/api/upload', {
      method: 'POST',
      body: fd,
      headers: { 'Accept-Language': getLang() },
    })
    if (!res.ok) throw new Error(errorText(await res.text()))
    return (await res.json()) as Asset
  },

  /** Neueste zuerst; `exclude` laesst eine Art weg (Verlauf: Downloads). `folder` (seit 0.5.15): ohne Angabe alles samt
   * Projektordnern, '' nur der allgemeine Verlauf, 'Studio/<Name>' ein Projektordner. `assetKind` (seit 1.9.16): nur
   * Aufträge mit Ergebnissen dieser Art (image, video, audio, mesh). */
  jobs: (limit = 50, offset = 0, exclude?: string, folder?: string, assetKind?: string) =>
    req<Job[]>(`/api/jobs?limit=${limit}&offset=${offset}${exclude ? `&exclude=${exclude}` : ''}${folder !== undefined ? `&folder=${encodeURIComponent(folder)}` : ''}${assetKind ? `&asset_kind=${assetKind}` : ''}`),
  /** Alle wartenden und laufenden Aufträge einer Art, unabhängig davon, wie viele neuere es gibt */
  activeJobs: (kind: string) => req<Job[]>(`/api/jobs?limit=1000&kind=${encodeURIComponent(kind)}&active=true`),
  job: (id: string) => req<Job>(`/api/jobs/${id}`),
  jobAssets: (id: string) => req<Asset[]>(`/api/jobs/${id}/assets`),
  assets: (kind?: string, limit = 100) =>
    req<Asset[]>(`/api/assets?limit=${limit}${kind ? `&kind=${kind}` : ''}`),
  /** Eine Seite fürs Material des Studios: media zählt Uploads nach Endung dazu, q sucht in allen Assets, folder nur
   * in einem Ordner ('' = oberste Ebene). Ohne `gone` nur, was noch als Datei da ist (seit 1.9.16) */
  assetPage: (opts: { media: 'all' | 'image' | 'video' | 'audio'; q?: string; folder?: string; limit: number; offset: number; gone?: boolean }) =>
    req<Asset[]>(`/api/assets?media=${opts.media}&limit=${opts.limit}&offset=${opts.offset}${opts.gone ? '' : '&present=true'}${opts.q ? `&q=${encodeURIComponent(opts.q)}` : ''}${opts.folder !== undefined ? `&folder=${encodeURIComponent(opts.folder)}` : ''}`),
  /** „Meine Stimmen“ (seit 1.11.0, components/myVoices.tsx): eigene Stimmen für alle Projekte */
  ownVoices: () => req<Asset[]>('/api/assets?media=audio&folder=Stimmen&present=true&limit=500'),
  keepVoice: (body: { asset_id: string; name?: string; said?: string; language?: string }) =>
    req<MyVoice>('/api/voices', { method: 'POST', body: JSON.stringify(body) }),
  changeVoice: (id: string, body: { name?: string; said?: string; language?: string }) =>
    req<MyVoice>(`/api/voices/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  deleteVoice: (id: string) => req<{ ok: boolean; freed_mb: number }>(`/api/voices/${id}`, { method: 'DELETE' }),
  /** Die Projektordner (seit 0.5.15) */
  assetFolders: () => req<AssetFolder[]>('/api/folders'),
  /** Einen Projektordner im Explorer öffnen (nur auf dem Rechner mit NVAI-open) */
  revealFolder: (path: string) => req<{ ok: boolean; path: string }>('/api/folders/reveal', { method: 'POST', body: JSON.stringify({ path }) }),
  asset: (id: string) => req<Asset>(`/api/assets/${id}`),

  // Studio (seit 0.6): Projekte mit Komposition und Schnitt; jede Änderung ist ein Befehl.
  studioProjects: () => req<StudioProjectInfo[]>('/api/studio/projects'),
  studioCreate: (name: string, width = 1920, height = 1080, fps: [number, number] = [24, 1]) =>
    req<StudioProject>('/api/studio/projects', { method: 'POST', body: JSON.stringify({ name, width, height, fps }) }),
  studioProject: (id: string) => req<StudioProject>(`/api/studio/projects/${id}`),
  studioDelete: (id: string) => req<{ ok: boolean }>(`/api/studio/projects/${id}`, { method: 'DELETE' }),
  studioCommand: (id: string, command: string, params: Record<string, unknown> = {}) =>
    req<{ project: StudioProject; result: any }>(`/api/studio/projects/${id}/command`, {
      method: 'POST',
      body: JSON.stringify({ command, params }),
    }).catch((e) => {
      // Nicht gespeichert: Felder halten ihren Text sonst für abgeschickt und senden ihn nie wieder (useDraft)
      window.dispatchEvent(new Event('nvai-save-failed'))
      throw e
    }),
  studioUndo: (id: string) => req<StudioProject>(`/api/studio/projects/${id}/undo`, { method: 'POST' }),
  studioRedo: (id: string) => req<StudioProject>(`/api/studio/projects/${id}/redo`, { method: 'POST' }),
  /** final (seit 1.9.16) = „⇧ Final“: aus den Entwürfen unter den Szenen die fertigen Clips */
  studioGenerate: (id: string, scene_ids?: string[], final = false) =>
    withGpuCheck((ignore) => req<{ jobs: Record<string, string>; waiting: Record<string, string>; errors: Record<string, string> }>(`/api/studio/projects/${id}/generate`, {
      method: 'POST',
      body: JSON.stringify({ ...(scene_ids ? { scene_ids } : {}), ...(final ? { final: true } : {}), ...(ignore ? { ignore_busy_gpu: true } : {}) }),
    })),
  /** Ist die GPU frei? (seit 1.9.11) */
  gpuCheck: () => req<{ free: boolean; busy: GpuProcess[]; others: GpuProcess[]; text: string; supported: boolean }>('/api/gpu/check'),
  /** „Startbild erzeugen“ für eine Videoszene: zwei Varianten im Projektordner (seit 0.5.30) */
  studioStartImage: (id: string, sceneId: string, own: {
    /** fertiger Bild-Prompt samt Vorlagen (Assistent); leer: aus Prompt und Figuren der Szene */
    prompt?: string; model_id?: string; width?: number; height?: number; reference_asset_ids?: string[]; upsample_prompt?: boolean
    /** prompt ist nur der Text der Szene; ihre Karten kommen als Vorlagen und Sätze dazu (seit 1.10.0) */
    cast?: boolean
  } = {}) =>
    req<Job>(`/api/studio/projects/${id}/scenes/${sceneId}/start-image`, { method: 'POST', body: JSON.stringify(own) }),
  /** Bild einer Szene erweitern (seit 1.11.0): Startbild bzw. Take, im Format des Projekts; dry rechnet nur Plan und Zeit */
  studioExtend: (id: string, sceneId: string, body: { asset_id?: string; scale?: number; x?: number; y?: number; prompt?: string; dry?: boolean }) =>
    req<{ plan: ExtendPlan; estimate?: Estimate; job?: Job }>(`/api/studio/projects/${id}/scenes/${sceneId}/extend`,
      { method: 'POST', body: JSON.stringify(body) }),
  /** Fassung in anderem Format (seit 1.9.5): neues Projekt, Startbilder als Ausschnitte der abgenommenen Startbilder */
  studioReformat: (id: string, format: string, name = '') =>
    req<{ project: string; name: string; width: number; height: number; scenes: number }>(
      `/api/studio/projects/${id}/reformat`,
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ format, name }) }),
  /** Ausschnitt einer Szene aus „Fassung in anderem Format“ neu setzen; center 0–1, null = automatisch */
  studioReframe: (id: string, sceneId: string, center: number | null) =>
    req<{ scene: string; strip: string; job: string | null }>(`/api/studio/projects/${id}/scenes/${sceneId}/reframe`,
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ center }) }),
  /** Schriften, Vorlagen und Animationen der Textspur (seit 1.9.0) */
  studioFonts: (refresh = false) => req<StudioFonts>(`/api/studio/fonts${refresh ? '?refresh=true' : ''}`),
  /** Eigene Vorlagen für Textblöcke (seit 1.10.0): in allen Projekten, mit Lage und Keys */
  textPresets: () => req<TextPresetRow[]>('/api/studio/text-presets'),
  saveTextPreset: (body: { name: string; id?: string; look?: TextPresetRow['look']; project_id?: string; text_id?: string }) =>
    req<TextPresetRow>('/api/studio/text-presets', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
  changeTextPreset: (id: string, body: { name?: string; project_id?: string; text_id?: string }) =>
    req<TextPresetRow>(`/api/studio/text-presets/${id}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
  deleteTextPreset: (id: string) => req<TextPresetRow>(`/api/studio/text-presets/${id}`, { method: 'DELETE' }),
  /** Figuren für ein Startbild: Karten und Ansichten → Referenzbilder, Prompt-Sätze, LoRAs (seit 1.9.0) */
  studioCastStartRefs: (pid: string, body: { picks: { character_id: string; roles?: string[] }[]; model_id?: string | null; limit?: number | null
    /** Bilder davor (seit 1.9.2): beim Füllen ist das Ausgangsbild das erste, die Figuren zählen ab dem zweiten */
    offset?: number }) =>
    req<CastStartRefs>(`/api/studio/projects/${pid}/cast/start-refs`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
  /** Charakterblätter (seit 1.9.0): Arten und Ansichten mit Format */
  studioCast: () => req<CastCatalog>('/api/studio/cast'),
  /** Prompt für das Hauptbild einer Figur, die noch keine Karte hat (Entwürfe des Assistenten, seit 1.9.16) */
  /** Charakterkarten aller Projekte, das zuletzt geänderte zuerst (seit 1.10.0) */
  studioCards: () => req<StudioCardRow[]>('/api/studio/cards'),
  /** Gelöschte Karten, bis einen Tag danach (seit 1.11.0); zurück kommt eine mit dem Befehl character.restore */
  studioDeletedCards: () => req<StudioDeletedCard[]>('/api/studio/cards/deleted'),
  studioDeleteCardForever: (project: string, id: string, pictures: boolean) =>
    req<{ ok: boolean; pictures: number; kept: number; freed_mb: number }>(
      `/api/studio/cards/deleted/${encodeURIComponent(project)}/${encodeURIComponent(id)}?pictures=${pictures}`, { method: 'DELETE' }),
  /** Was „+ Figur aus LoRA“ einträgt, vor dem Anlegen */
  studioLoraFigure: (id: string) =>
    req<{ model_id: string; name: string; description: string; picture: boolean }>(`/api/studio/lora-figure/${encodeURIComponent(id)}`),
  castDraftPrompt: (body: { kind?: CastKind; facts?: Record<string, string | number>; description?: string; style?: string; style_text?: string; photo?: boolean }) =>
    req<{ prompt: string; looks: string }>('/api/studio/cast/prompt', { method: 'POST', body: JSON.stringify(body) }),
  /** Prompt, mit dem eine Ansicht gerechnet würde (eigener oder Vorlage) */
  castPrompt: (id: string, cid: string, role: string) =>
    req<{ role: string; prompt: string; own: boolean }>(`/api/studio/projects/${id}/characters/${cid}/prompt`,
      { method: 'POST', body: JSON.stringify({ role }) }),
  /** Bilder einer Ansicht erzeugen; sie kommen mit Prompt und Einstellungen in die Karte */
  castGenerate: (id: string, cid: string, body: { role: string; count?: number; model_id?: string | null;
    seed?: number | null; prompt?: string; face_fix?: boolean }) =>
    req<{ job: string; role: string; prompt: string; model_id: string; width: number; height: number; count: number;
      references: string[]; face_fix: boolean }>(`/api/studio/projects/${id}/characters/${cid}/generate`,
      { method: 'POST', body: JSON.stringify(body) }),
  /** Gesicht eines Kartenbilds mit Nahaufnahme oder Hauptbild nachrechnen */
  castFace: (id: string, cid: string, imageId: string) =>
    req<{ job: string }>(`/api/studio/projects/${id}/characters/${cid}/face`,
      { method: 'POST', body: JSON.stringify({ image_id: imageId }) }),
  /** Blatt aus den gewählten Bildern zusammensetzen (ohne KI) */
  castSheet: (id: string, cid: string) =>
    req<{ image_id: string; asset_id: string; roles: string[] }>(`/api/studio/projects/${id}/characters/${cid}/sheet`,
      { method: 'POST' }),
  /** Prüfschritt (seit 1.9.0): Video-Takes ohne Messung messen; neue misst das Studio gleich nach dem Erzeugen */
  studioCheckTakes: (id: string) =>
    req<{ measured: number; flagged: Record<string, string[]> }>(`/api/studio/projects/${id}/check-takes`, { method: 'POST' }),
  /** Erzeugen abbrechen: laufende und wartende Aufträge der Szenen, wartende Anschlüsse (seit 0.5.19) */
  studioCancel: (id: string) =>
    req<{ cancelled: string[] }>(`/api/studio/projects/${id}/cancel`, { method: 'POST' }),
  /** Take einer Szene hochskalieren (seit 1.2.3, RelayVSR ×2): neuer, gewählter Take, der alte bleibt */
  studioUpscale: (id: string, sceneId: string) =>
    gpuPost<{ job: string }>(`/api/studio/projects/${id}/upscale`, { scene_id: sceneId }),
  /** MiniMax-Take einer Szene finalisieren (seit 1.9.15): neuer, gewählter Take, der alte bleibt */
  studioFinalize: (id: string, sceneId: string) =>
    withGpuCheck((ignore) => req<{ job: string }>(`/api/studio/projects/${id}/finalize`, { method: 'POST',
      body: JSON.stringify({ scene_id: sceneId, ignore_busy_gpu: ignore }) })),
  /** Gesicht nachrechnen am Take einer Szene (seit 28.11.2026): neuer Take; Foto sonst das gemerkte der Szene */
  studioFaceFix: (id: string, sceneId: string, referenceAssetId?: string | null, method: 'photo' | 'video' = 'photo',
    region: 'auto' | 'mouth' | 'face' = 'auto', faceFromLeft: number | null = null) =>
    gpuPost<{ job: string; reference_asset_id?: string }>(`/api/studio/projects/${id}/face-fix`,
      { scene_id: sceneId, reference_asset_id: referenceAssetId ?? null, method, region, face_from_left: faceFromLeft }),
  /** Gesicht nachrechnen an einem Bild oder Video (seit 28.11.2026, Auftrag face_fix); ohne Foto sucht der Server es */
  /** method 'video' (seit 1.8.7): LTX-2.5 rechnet den Gesichtsausschnitt mit dem Ton des Clips nach, ohne Foto */
  /** Im Video tauschen (seit 1.8.7, Auftrag video_edit): Aussehen, Haltung oder Bewegung */
  videoEdit: (body: VideoEditBody) => gpuPost<Job>('/api/generate/video-edit', body),
  /** Im Video tauschen am Take einer Szene (seit 1.8.7): neuer Take */
  studioVideoEdit: (id: string, sceneId: string, body: Omit<VideoEditBody, 'asset_id' | 'project_id'>) =>
    gpuPost<{ job: string }>(`/api/studio/projects/${id}/video-edit`, { scene_id: sceneId, ...body }),
  /** Gesichter eines Bildes, größtes zuerst (gemessen und gemerkt, nur CPU) */
  assetFaces: (assetId: string) => req<{ faces: { eyes_1080: number }[] }>(`/api/assets/${assetId}/faces`),
  faceFix: (body: { asset_id: string; reference_asset_id?: string | null; project_id?: string | null; seed?: number | null
    face_from_left?: number | null
    method?: 'photo' | 'video'; region?: 'auto' | 'mouth' | 'face' }) =>
    gpuPost<Job>('/api/generate/face-fix', body),
  /** Charakterblatt (seit 1.8.5, Auftrag character_sheet): Nahaufnahme und vier Ansichten, kleine Gesichter
   *  nachgerechnet; als Referenz fürs Video */
  /** Standbilder aus einem Video als Referenzbilder (seit 1.9.14, nur CPU): Aussehen aus dem Video, Bewegung aus dem
   *  Prompt (MiniMax H3 Referenz); das beste frontale Bild zuerst */
  referenceStills: (body: { asset_id: string; count?: number; project_id?: string | null }) =>
    req<ReferenceStills>('/api/video/reference-stills', { method: 'POST', body: JSON.stringify(body) }),
  characterSheet: (body: { description: string; photo_asset_id?: string | null; count?: number;
    project_id?: string | null; seed?: number | null }) =>
    gpuPost<Job>('/api/generate/character-sheet', body),
  /** Produktdruck wiederherstellen (seit 2.12.2026, Auftrag text_restore, nur CPU): der echte Druck aus der Vorlage
   *  zurück aufs Video; Maske optional (weiß = Etikett) */
  textRestore: (body: { asset_id: string; reference_asset_id: string; mask_asset_id?: string | null; soften?: number
    project_id?: string | null; search_boxes?: Record<string, number[]> | null; replace?: 'label' | 'print only' | 'whole area' }) =>
    req<Job>('/api/generate/text-restore', { method: 'POST', body: JSON.stringify(body) }),
  /** Produktdruck wiederherstellen am Take einer Szene: neuer Take; Vorlage und Maske sonst die gemerkten der Szene */
  studioTextRestore: (id: string, sceneId: string, referenceAssetId?: string | null, maskAssetId?: string | null,
    opts?: { searchBoxes?: Record<string, number[]>; soften?: number; replace?: string }) =>
    req<{ job: string; reference_asset_id: string }>(`/api/studio/projects/${id}/text-restore`, {
      method: 'POST',
      body: JSON.stringify({ scene_id: sceneId, reference_asset_id: referenceAssetId ?? null, mask_asset_id: maskAssetId ?? null,
        ...(opts?.searchBoxes ? { search_boxes: opts.searchBoxes } : {}),
        ...(opts?.soften !== undefined ? { soften: opts.soften } : {}),
        ...(opts?.replace ? { replace: opts.replace } : {}) }),
    }),
  /** Originalfoto, aus dem ein Bild oder Video entstand (Herkunft: Person aus einem Foto, Startbild, Standbild) */
  facePhoto: (assetId: string) => req<{ photo: string | null }>(`/api/assets/${assetId}/face-photo`),
  /** Standbild eines Videoclips an der Stelle `at` (Ticks) ins Material (seit 27.11.2026) */
  studioStill: (id: string, clipId: string, at: number) =>
    req<Asset>(`/api/studio/projects/${id}/still`, { method: 'POST', body: JSON.stringify({ clip_id: clipId, at }) }),
  studioExport: (id: string, preset: string, fit?: 'fit' | 'fill' | 'blur') =>
    req<Job>(`/api/studio/projects/${id}/export`, { method: 'POST', body: JSON.stringify({ preset, ...(fit ? { fit } : {}) }) }),
  studioPresets: () => req<{ id: string; label: string; codec: string; ext: string; fit?: string }[]>('/api/studio/presets'),
  /** Social-Paket (seit 1.9.1): Plattformen, Begleittext vom lokalen Sprachmodell, Paket mit Exporten */
  socialPlatforms: () => req<SocialPlatform[]>('/api/studio/social/platforms'),
  socialText: (id: string, language: string) =>
    req<{ text: string; language: string }>(`/api/studio/projects/${id}/social/text`, { method: 'POST', body: JSON.stringify({ language }) }),
  socialPackage: (id: string, body: { platforms: string[]; fit: string; text: string; language: string; subtitles?: boolean }) =>
    req<{ id: string; exports: Record<string, string>; warnings: string[]; text_file: string }>(`/api/studio/projects/${id}/social`, { method: 'POST', body: JSON.stringify(body) }),
  /** Hardware-Katalog (seit 0.5.28): erkannte Karte und typische Zeiten je Modell */
  hardware: () => req<HardwareInfo>('/api/hardware'),
  /** Assistent (seit 0.5.28): Karte, Modelle und geschätzte Zeiten für ein Vorhaben */
  /** Langes Video aus einem Szenario (seit 1.6.0): Die KI teilt die Handlung in Einstellungen von 3 bis 5 s. Blockiert
   *  bis fertig (je Minute Film rund 1 bis 3 Minuten). */
  studioScenarioPlan: (body: { scenario: string; seconds: number; style?: string; character?: string }) =>
    req<{ shots: { seconds: number; continues: boolean; prompt: string; line: string; speaker: string; reanchor?: boolean }[];
      seconds: number; fallback: boolean; took_s: number; max_continuations: number }>('/api/studio/scenario/plan', { method: 'POST', body: JSON.stringify(body) }),
  /** Szenen vorschlagen (seit 1.12.1): Die KI schreibt aus der Idee je Szene Ausschnitt, Handlung und Satz. Blockiert bis
   *  fertig (rund 5 bis 20 s). */
  studioWizardScenes: (body: { idea: string; scenes: { framing: string; seconds: number; hint: string }[]; lines: 'none' | 'narration' | 'lipsync'
    chain?: boolean; place?: string; mood?: string; people?: string; note?: string; again?: number }) =>
    req<{ scenes: { framing: string; action: string; line: string; speaker: string }[]; took_s: number }>(
      '/api/studio/wizard/scenes', { method: 'POST', body: JSON.stringify(body) }),
  studioWizardPlan: (body: Record<string, unknown>) =>
    req<WizardPlan>('/api/studio/wizard/plan', { method: 'POST', body: JSON.stringify(body) }),
  /** Musikvideo (seit 1.9.3): Tempo, Schläge und Takte eines Songs aus den Medien */
  studioSongAnalyze: (assetId: string) =>
    req<{ bpm: number; bpm_half: number; bpm_double: number; beat_s: number; bar_s: number; grid_s: number; first_beat_s: number
      first_downbeat_s: number; duration_s: number; beats: number[]; downbeats: number[] }>(
      '/api/studio/song/analyze', { method: 'POST', body: JSON.stringify({ asset_id: assetId }) }),
  /** Musikvideo (seit 1.9.3): Gesang vom Song trennen, die Begleitung (Song ohne Gesang) für Szenen ohne Sänger */
  studioSongSeparate: (assetId: string, projectId?: string) =>
    req<SongSeparation>('/api/studio/song/separate', { method: 'POST', body: JSON.stringify({ asset_id: assetId, project_id: projectId }) }),
  studioSongSeparation: (assetId: string) =>
    req<SongSeparation>(`/api/studio/song/separate?asset_id=${encodeURIComponent(assetId)}`),
  /** Startbild aus Greenscreen (seit 1.9.3): Vorschau als JPEG (ohne Asset), signal bricht eine überholte ab */
  greenscreenPreview: async (body: GreenscreenParams, view: 'composite' | 'matte', signal?: AbortSignal) => {
    const res = await call(`/api/greenscreen/preview?view=${view}`, {
      method: 'POST', body: JSON.stringify(body), signal,
      headers: { 'Content-Type': 'application/json', 'Accept-Language': getLang() },
    })
    if (!res.ok) throw new Error(errorText(await res.text()))
    return res.blob()
  },
  /** H3 Ripple (seit 1.9.4): bearbeitete Bilder eines Clips auf den ganzen Clip übertragen (MiniMax H3 FL2VA) */
  ripple: (body: { source_asset_id: string; anchors: { asset_id: string; time_s: number }[]; start_s?: number | null;
    duration_s?: number; megapixels?: number; seed?: number | null; project_id?: string | null }) =>
    gpuPost<Job>('/api/generate/ripple', body),
  /** Startbild aus Greenscreen als Auftrag (CPU): output image = Startbild, video = ganzes Video mit Ton */
  greenscreen: (body: GreenscreenParams) =>
    req<Job>('/api/generate/greenscreen', { method: 'POST', body: JSON.stringify(body) }),
  /** Untertitel aus der Originalaufnahme (seit 1.9.3): Whisper erkennt den Ton eines Clips, läuft im Hintergrund */
  studioTranscribe: (projectId: string, clipId: string, language: string) =>
    req<Transcription>(`/api/studio/projects/${projectId}/transcribe`, { method: 'POST', body: JSON.stringify({ clip_id: clipId, language }) }),
  studioTranscription: (projectId: string, clipId: string) =>
    req<Transcription>(`/api/studio/projects/${projectId}/transcribe?clip_id=${encodeURIComponent(clipId)}`),
  studioConformPlan: (id: string) =>
    req<{ items: StudioConformItem[]; without_take: number; transition_markers: number; spoken_in_video?: number }>(`/api/studio/projects/${id}/conform`),
  studioPackageInfo: (id: string) =>
    req<{ name: string; files: number; bytes: number; master_bytes: number }>(`/api/studio/projects/${id}/package/info`),
  /** Download-Adresse des Pakets (ZIP); der Browser lädt es über einen Link */
  studioPackageUrl: (id: string, masters: boolean) => `/api/studio/projects/${id}/package?masters=${masters ? 'true' : 'false'}`,
  studioImport: async (file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    // wie upload: den Content-Type (multipart mit Boundary) setzt der Browser
    const res = await call('/api/studio/import', { method: 'POST', body: fd, headers: { 'Accept-Language': getLang() } })
    if (!res.ok) throw new Error(errorText(await res.text()))
    // mit dem Prüfbericht (issues): was hier nicht rechnet oder ins Leere zeigt
    return (await res.json()) as StudioProject & { issues?: StudioIssue[] }
  },
  /** Projekt prüfen, ohne etwas zu ändern (anwenden mit dem Befehl project.repair) */
  studioCheck: (id: string) => req<{ issues: StudioIssue[] }>(`/api/studio/projects/${id}/check`),
  /** Absenkung von Musik und Effekten wie im Export, für die Vorschau; {} ohne */
  studioLevels: (id: string) => req<StudioLevels>(`/api/studio/projects/${id}/levels`),
  revealAsset: (id: string) => req<{ ok: boolean; path: string }>(`/api/assets/${id}/reveal`, { method: 'POST' }),

  /** H.264-Vorschau für ein Video, das der Browser nicht abspielt (MKV, MOV …); fertig meldet assets.changed */
  assetPreview: (id: string) => req<{ ok: boolean }>(`/api/assets/${id}/preview`, { method: 'POST' }),
  /** Gelöschtes liegt noch einen Tag im Papierkorb (trash_mb), deshalb wird erst beim Leeren etwas frei */
  deleteAsset: (id: string) =>
    req<{ ok: boolean; freed_mb: number; trash_mb: number }>(`/api/assets/${id}`, { method: 'DELETE' }),
  deleteJob: (id: string) =>
    req<{ ok: boolean; assets: number; freed_mb: number; trash_mb: number }>(`/api/jobs/${id}`, { method: 'DELETE' }),
  trash: (countOnly = false) => req<{ count: number; bytes: number; items: TrashItem[] }>(`/api/trash${countOnly ? '?count_only=true' : ''}`),
  trashRestore: (ids: string[]) =>
    req<{ ok: boolean; restored: string[] }>('/api/trash/restore', { method: 'POST', body: JSON.stringify({ ids }) }),
  trashEmpty: (ids: string[]) =>
    req<{ ok: boolean; assets: number; freed_mb: number }>('/api/trash/empty', { method: 'POST', body: JSON.stringify({ ids }) }),
  clearHistory: (kind?: string) =>
    req<{ ok: boolean; jobs: number; assets: number; freed_mb: number; trash_mb: number }>(
      `/api/history${kind ? `?kind=${kind}` : ''}`,
      { method: 'DELETE' },
    ),
}

export type ServerEvent =
  | { type: 'ping' }
  | { type: 'job.queued'; job_id: string; kind: string }
  | { type: 'job.started'; job_id: string }
  /** phase (seit 0.5.42): 'start' GPU-Backend startet, 'load' Modell lädt, 'save' speichert; sonst leer */
  | { type: 'job.progress'; job_id: string; progress: number; stage: string; phase?: 'start' | 'load' | 'save' }
  | { type: 'job.done'; job_id: string; asset_ids: string[] }
  | { type: 'job.error'; job_id: string; error: string }
  | { type: 'job.cancelled'; job_id: string }
  /** Seit 1.6.0: unterbrochener Auftrag verworfen (Hinweis weg) */
  | { type: 'job.dismissed'; job_id: string }
  | StudioChangedEvent
  | { type: 'assets.changed' }
  /** „Meine Stimmen“ geändert (seit 1.11.0) */
  | { type: 'voices.changed' }
  /** LoRA hinzugefügt, zugeordnet oder gelöscht (auch per MCP): Modelllisten neu laden */
  | { type: 'models.changed' }
  /** Remote-GPU: eingerichtet, angehalten oder seit einer Weile ohne Arbeit (seit 1.12.0) */
  | { type: 'remote.changed' }
  /** LoRA erstellen/Bearbeiten: Datensatz oder Training geändert (neue Bilder, Zwischenstände, Probebilder) */
  | { type: 'lora.changed'; dataset_id?: string; run_id?: string }
  /** Bereich „Audio“: Projekt oder Modelle geändert */
  | { type: 'audio.changed'; project_id?: string }
  /** Ton-Forensik: Übersetzer-Spur geändert */
  | { type: 'audio.transcript'; project_id: string; client?: string }
  /** Seit 1.9.11: Auswahlrunde angelegt (Agent per MCP ask_user_choice) bzw. beantwortet oder verworfen */
  | { type: 'selection.created'; id: string }
  | { type: 'selection.answered'; id: string }

/** Auswahlrunde (seit 1.9.11, server/nvai/selection.py) */
export type SelectionItem = {
  asset_id: string
  label: string
  note: string
  url?: string
  thumb_url?: string | null
  filename?: string
  media?: 'image' | 'video' | 'audio' | 'other'
  width?: number | null
  height?: number | null
  lead_in_s?: number | null
  fps?: number | null
  missing?: boolean
}
export type SelectionGroup = {
  id: string
  title: string
  text: string
  candidates: SelectionItem[]
  compare: SelectionItem[]
  scene_id: string | null
  apply: 'start_image' | 'take' | null
  multi: boolean
}
export type SelectionRound = {
  id: string
  title: string
  intro: string
  project_id: string | null
  groups: SelectionGroup[]
  status: 'open' | 'answered' | 'cancelled'
  created_at: number
  answer: { picks: Record<string, string[]>; notes: Record<string, string>; redo: string[]; at: number } | null
  applied: Record<string, unknown>
}
export type SelectionBrief = { id: string; title: string; status: string; created_at: number; groups: number; project_id: string | null }

/** Ein Studio-Projekt wurde gespeichert (Befehl, Claude per MCP, fertiger Auftrag, startender Anschluss). */
export type StudioChangedEvent = { type: 'studio.changed'; project_id: string; updated_at: number | null }

/** Reconnectender WebSocket auf den Job-Event-Feed. onBack: Die Verbindung steht nach einer Unterbrechung wieder; was
 *  dazwischen geschah, kam hier nicht an und muss neu geholt werden. onFirst: Sie steht zum ersten Mal; was zwischen dem
 *  Laden der Seite und jetzt fertig wurde, kam auch nicht an. */
export function connectEvents(onEvent: (e: ServerEvent) => void, onBack?: () => void, onFirst?: () => void): () => void {
  let ws: WebSocket | null = null
  let closed = false
  let lost = false
  let retry: number | undefined

  const open = () => {
    if (closed) return
    const proto = location.protocol === 'https:' ? 'wss' : 'ws'
    ws = new WebSocket(`${proto}://${location.host}/ws`)
    ws.onmessage = (ev) => onEvent(JSON.parse(ev.data))
    ws.onopen = () => {
      if (closed) return
      if (lost) onBack?.()
      else onFirst?.()
      lost = false
    }
    ws.onclose = () => {
      if (closed) return
      lost = true
      retry = window.setTimeout(open, 2000)
    }
    ws.onerror = () => ws?.close()
  }
  open()

  return () => {
    closed = true
    if (retry) clearTimeout(retry)
    ws?.close()
  }
}

export const KIND_LABEL: Record<ModelKind, string> = {
  image: t('Bild', 'Image'),
  audio: t('Audio', 'Audio'),
  speech: t('Sprache', 'Speech'),
  video: t('Video', 'Video'),
  '3d': '3D',
  controlnet: 'ControlNet',
  lora: 'LoRA',
  upscale: t('Hochskalieren', 'Upscale'),
  interpolate: t('Zwischenbilder', 'Frame interpolation'),
  video_upscale: t('Video hochskalieren', 'Upscale video'),
  talking_photo: t('Sprechendes Foto', 'Talking photo'),
  singing: t('Gesang', 'Singing'),
}

/** Anzeigenamen der LoRA-Basen (server: loras.BASES). */
export const LORA_BASE_LABEL: Record<string, string> = {
  sdxl: 'SDXL (Pony, Illustrious, NoobAI …)',
  sd15: 'SD 1.5',
  qwenimage: 'Qwen-Image',
  zimage: 'Z-Image',
  flux1: 'FLUX.1 / Chroma',
  flux2: 'FLUX.2 Klein',
  'wan-1.3b': 'Wan 2.1 1.3B',
  'wan-5b': 'Wan 2.2 TI2V 5B',
  'wan-14b': 'Wan 14B (2.1, 2.2 A14B)',
  ltx2: 'LTX-2 / 2.3 / 2.5',
  ltxv: 'LTX-Video 0.9',
  flux3: 'FLUX 3 Image Klein',
  krea2: 'Krea 2',
  moss: 'MOSS-Image',
  minimax_h3_fl2va: 'MiniMax H3 FL2VA',
  minimax_h3_ref2va: 'MiniMax H3 Ref2VA',
}

// ------------------------------------------------------------------------------------------- Studio

/** Zeit in Ticks wie bei FilmCraft: 254 016 000 000 je Sekunde (teilt jede Bild- und Abtastrate). */
export const TPS = 254_016_000_000

/** GET /api/update: neuere NVAI-open-Version auf GitHub (der Server fragt höchstens alle 12 Stunden) */
export interface UpdateInfo {
  enabled: boolean
  current: string
  available: boolean
  latest: string | null
  url: string | null
}

/** Einrichtungsassistent (seit 1.5.0): Befund der Prüfung; action: folders = Speicherorte, repair = Reparatur */
export interface SetupFinding { level: 'ok' | 'info' | 'warn' | 'bad'; area: string; text: string; action?: string; url?: string }
export interface SetupDrive {
  letter: string; bus?: string; media?: string; model?: string; free_gb?: number; total_gb?: number
  path?: string; read_mb_s?: number | null; sample?: string | null
}
export interface SetupModel {
  id: string; name: string; kind: string; family: string; installed: boolean; recommended: boolean
  size_gb: number; missing_gb: number; license: string; commercial_ok: boolean; gated: string[]; gpu_note: string
  estimate?: { seconds: number; task: string; measured: boolean; rough?: boolean } | null
}
export interface SetupTask { task: string; title: string; with?: string | null; model: SetupModel | null; alternatives?: SetupModel[]; reason?: string }
export interface SetupState {
  current: string; done_version: string | null; mode: 'auto' | 'expert'; tasks: string[]; after_update: boolean; card?: CardSetup | null
}
/** Andere Grafikkarte als bei der Einrichtung (seit 1.9.15, server/nvai/card_change.py). setup: umstellen nötig; missing: die
 *  Karte, für die eingerichtet ist, fehlt; driver: Treiber fehlt; new: Einrichtung passt, andere Modelle sind besser */
export interface CardSetup {
  kind: 'setup' | 'missing' | 'driver' | 'new'
  card: string | null; vendor: string | null; vram_gb: number | null; before: string | null
  needs: 'cuda' | 'rocm' | 'vulkan' | null; download_gb: number | null
  /** can_run: die Setup-Fassung stellt sich selbst um; later: „Später“ gewählt, öffnet sich nicht mehr von selbst */
  can_run: boolean; later: boolean; title: string; text: string; action: string | null; error: string | null
  /** Treiberseite des Herstellers (kind driver) */
  url: string | null
}
export interface SetupAnalysis {
  version: string; os: string; torch: string; comfyui: string | null; ram_gb: number | null
  cpu: { name: string; threads: number }; cpu_mode: boolean
  gpu: { name: string | null; vram_gb: number | null; arch?: string | null; catalog_name?: string | null; path?: string | null; driver?: string }
  models_drive: SetupDrive; drives: SetupDrive[]; findings: SetupFinding[]
}
/** Neuer Zusatz für ein schon geladenes Modell (seit 1.9.15), geladen über dessen „Zusätze laden“ */
export interface SetupUpgrade { id: string; name: string; title: string; text: string; ready: boolean; size_gb: number }
export interface SetupData {
  state: SetupState
  plan: { tasks: SetupTask[]; auto: string[]; upgrades?: SetupUpgrade[] }
  analysis?: SetupAnalysis
}

export type StudioLane = 'video' | 'voice' | 'music' | 'sfx'
export type StudioMarkerKind = 'place' | 'transition' | 'chain' | 'audio' | 'ai' | 'note'

export interface StudioScene {
  id: string
  lane: StudioLane
  start: number
  duration: number
  title: string
  prompt: string
  kind: 'video' | 'image' | 'audio'
  model_id: string | null
  lyrics: string
  params: Record<string, any>
  chain_from: string | null
  /** Anschluss kommt aus einem Marker (nur angezeigt, nicht gespeichert) */
  chain_marker?: string
  /** Wartet auf die Vorlage, die im selben Lauf entsteht */
  waiting_for?: string
  takes: string[]
  take: string | null
  jobs: string[]
  /** „Startbild erzeugen“ (seit 1.9.16 am Projekt statt am Fenster): laufender oder letzter Auftrag; der Server setzt die
   *  bessere Variante ein (picked), wenn inzwischen kein anderes Bild gewählt wurde */
  start_run?: { token: string; job?: string; before: string | null; done?: boolean; variants?: string[]; picked?: string; error?: string
    /** „extend“ (seit 1.11.0): das Startbild wird erweitert statt neu erzeugt */
    kind?: 'extend' }
  /** alle je für diese Szene erzeugten Startbilder, für ihre Namen in Material und Aufträgen */
  start_made?: string[]
  error: string | null
  status: 'empty' | 'waiting' | 'running' | 'done' | 'error'
  /** Der letzte Auftrag der Szene wurde abgebrochen (Stopp, Verlauf, Serverneustart); wer auf sie wartet, nimmt dann
   *  nicht ihren alten Take (seit 26.11.2026) */
  cancelled?: boolean
  /** Hinweise wie im Assistenten: zu lang für die Karte, Figur ohne Startbild, Prompt nicht englisch … (seit 0.5.30) */
  hints?: string[]
  /** Veraltet (seit 0.5.42, studio.scene_stale): Der Take dieser Anschluss-Szene ging von einem anderen Take der Vorlage
   *  aus als dem jetzt gewählten. source: Szene, take: deren gewählter Take, used: der, von dem diese ausging; why
   *  'scene': der Anschluss zeigt inzwischen auf eine andere Szene. „So lassen“ setzt params.chain_keep {take, source}. */
  stale?: { source: string; take: string; used: string; why: 'take' | 'scene'; reason: string }
  /** Seit 1.6.0, nur abgeleitet: Der Übergang dieses Anschluss-Takes springt sichtbar (step: Bildwechsel in Prozent,
   *  jump: so viel mal die übliche Bewegung im Clip); „So lassen“ setzt params.seam_keep */
  seam?: { take: string; step: number; jump: number; source?: string }
  /** Szene, deren Ende der gewählte Take fortsetzt (Anschluss, auch aus einem Marker; seit 0.5.42, studio.scene_carry):
   *  Liegt sie nach dem Umordnen nicht mehr direkt davor, warnt die Kartenreihe */
  carry_from?: string
  /** Gesicht nachrechnen (seit 28.11.2026, studio.scene_face): photo = Originalfoto der Person (gemerkt, Referenz,
   *  Herkunft des Startbilds, Anschluss; null = unbekannt), done = der gewählte Take ist schon nachgerechnet */
  /** talking (seit 1.8.1): der Take ist ein sprechendes Foto; kein Gesicht-Nachrechnen, kein Druck */
  /** drawn (seit 1.9.16): gezeichnete Figur, das Gesicht kommt aus ihrer Karte; people: mehrere Personen in der Szene, erst
   *  wählen, wessen Gesicht gemeint ist (photo bleibt dann leer) */
  face?: { photo: string | null; done: boolean; talking?: boolean; drawn?: boolean; people?: { name: string; asset_id: string }[] }
  /** Nur bei MiniMax-Takes aus „Bestes Bild“ (seit 1.9.15, studio.scene_finalize): done = schon finalisiert, why = warum es
   *  gerade nicht geht */
  finalize?: { done: boolean; why?: string }
  /** Größe und Qualität, in der die Videoszene jetzt gerechnet würde (seit 1.9.16, studio.scene_render): dieselbe Regel
   *  wie im Auftrag; quality null = das Modell kennt keine Wahl, „draft“ = Entwurf aus der ersten Stufe (seit 1.10.0), dann
   *  steht unter final, was daraus wird */
  render?: { width: number; height: number; quality: 'dfr' | 'standard' | 'refine' | 'draft' | string | null
    final?: { width: number; height: number; quality: string | null } }
  /** „⇧ Final“ (studio.scene_final): Der gewählte Take ist ein Entwurf. Ohne set rechnet der fertige Clip aus seiner ersten
   *  Stufe weiter (seit 1.10.0); set = Entwurf im kleinen Format, den die Szene mit seinem Seed groß rechnet. why = warum es
   *  gerade nicht geht, after = nur, weil erst diese Szene davor fertig sein muss, done = der fertige Clip dazu,
   *  max_frames = gemessene Grenze unter 24 GB */
  final?: { width: number; height: number; quality: string | null; set?: Record<string, unknown>; max_frames?: number
    why?: string; after?: string; done?: string }
}

export interface StudioMarker {
  id: string
  at: number
  duration: number
  kind: StudioMarkerKind
  name: string
  comment: string
  color: string
  params: Record<string, any>
  done: boolean
}

export interface StudioClip {
  /** Datei gelöscht (nur in der Ansicht) */
  missing?: boolean
  id: string
  track: string
  asset_id: string
  scene_id: string | null
  start: number
  in: number
  out: number
  /** 1 = 100 %; die Länge auf der Zeitleiste ist (out − in) / speed */
  speed?: number
  gain_db: number
  muted: boolean
  /** Verknüpfung (clip.link, seit 3.12.2026): Clips mit demselben Wert verschieben, löschen und schneiden sich gemeinsam */
  link?: string | null
  /** Übergang am Anfang; marker: kommt von einem Übergang-Marker (wandert mit ihm) */
  transition: { kind: StudioTransitionKind; duration: number; marker?: string } | null
  /** Skalieren (seit 0.5.16): 1 = 100 %, gilt ohne Keyframes */
  scale?: number
  /** Fokuspunkt [x, y] von 0 bis 1: bleibt beim Skalieren an seiner Stelle (Vorgabe Mitte) */
  anchor?: [number, number]
  /** Keyframes der Skalierung, `at` in Ticks Medienzeit wie in/out; dazwischen linear */
  scale_keys?: { at: number; value: number }[]
  /** Rückwärts abspielen (seit 1.9.0): asset_id zeigt dann auf eine abgeleitete Datei, source_asset_id aufs Original */
  reverse?: boolean
  /** Waagerecht gespiegelt (seit 1.9.0), ebenfalls als abgeleitete Datei */
  mirror?: boolean
  source_asset_id?: string
  /** abgetrennter Ton: Kennung des Videoclips, zu dem er gehört (clip.detach_audio) */
  detached_from?: string
}

export type StudioTransitionKind = 'dissolve' | 'dip_black' | 'dip_white' | 'wipe'

/** Prüfung eines Video-Takes (seit 1.9.0, studio.take_check_view): flags wie studio.take_flags */
export interface StudioTakeCheck {
  flags: { code: 'still' | 'still_part' | 'slow_start' | 'rim_still' | 'frozen' | 'small_face' | 'tight_face' | 'side_faces' | string
    level: 'warn' | 'info'; value?: number; parts?: number[]; count?: number }[]
  mid: number
  rim: number
  /** mittlere waagerechte Bewegung des Rands, + = nach rechts */
  rim_dx: number
  frozen?: number
  faces: number
  samples: number
  eyes?: number | null
  /** Bild statt Video (seit 1.9.1): nur Gesichter gemessen, mid/rim 0 */
  image?: boolean
}

/** Wie weit der Export absenkt: alle `step` Sekunden ein Wert (0..1), „music“ unter der Stimme, „other“ unter der Musik */
export interface StudioLevels { step?: number; music?: number[]; other?: number[] }

export interface StudioTrack {
  id: string
  /** 'text' seit 1.9.0: Textspur (T1, T2 …) mit Textblöcken aus StudioProject.texts */
  kind: 'video' | 'audio' | 'text'
  /** Bild der Videospur aus (Vorschau und Export) */
  hidden?: boolean
  /** Ton der Spur aus, bei Videospuren der Ton ihrer Clips */
  muted?: boolean
  /** 'voice': die Tonspur „Stimme“, auf die das Übernehmen Sprecherzeilen legt (seit 0.5.22); 'sfx': „Klang“ (0.5.31) */
  lane?: 'voice' | 'sfx'
}

/** Was „Übernehmen“ täte (GET /api/studio/projects/{id}/conform) */
/** Ein Befund aus „Projekt prüfen“ (studio.check): fremdes Modell, Verweis ins Leere, fehlender Take, Clip ohne
 *  Material; can_fix: project.repair kann es beheben, sonst nur ein Hinweis */
export interface StudioIssue {
  id: string
  scope: 'scene' | 'clip' | 'project'
  target: string
  title: string
  problem: string
  fix: string
  can_fix: boolean
}

export interface StudioConformItem {
  scene_id: string
  title: string
  lane: StudioLane
  track: string
  /** Name der Spur, nur bei der Spur „Stimme“ */
  track_name?: string
  /** die Spur „Stimme“ gibt es noch nicht, das Übernehmen legt sie an */
  track_new?: boolean
  action: 'create' | 'replace' | 'same' | 'error'
  start_s?: number
  length_s?: number
  scene_s?: number
  clip_ids?: string[]
  overlaps?: { clip_id: string; title: string; seconds: number }[]
  in_edit?: boolean
  edited?: boolean
  /** unveränderter Satz mit neuem Take (seit 1.9.16): seine neue Länge, und was davon nicht mehr vor den nächsten Clip passt */
  new_length_s?: number
  cut_s?: number
  error?: string
  default: boolean
}

/** Stand der Gesangstrennung eines Songs (seit 1.9.3) */
/** Startbild aus Greenscreen (seit 1.9.3, greenscreen.py) */
export interface GreenscreenKey {
  /** "auto" oder "#rrggbb" */
  color: string
  tolerance: number
  softness: number
  spill: number
  /** Rand verkleinern, 0–1 (bis 2 % der Bildgröße) */
  choke: number
  clean: boolean
  crop?: number[]
}

export interface GreenscreenParams {
  source_asset_id: string
  time_s?: number
  background_asset_id?: string | null
  color?: string
  width?: number
  height?: number
  key?: Partial<GreenscreenKey>
  place?: { scale: number; x: number; y: number }
  light?: number
  output?: 'image' | 'video'
  project_id?: string | null
}

/** Stand der Untertitel aus dem Ton eines Clips (seit 1.9.3) */
export interface Transcription {
  status: 'none' | 'running' | 'done' | 'error'
  language?: string
  /** erkannte Sätze und daraus angelegte Einblendungen */
  lines?: number
  blocks?: number
  track?: string
  error?: string
  /** was für Whisper fehlt (Audio-Umgebung, Modell), sonst null */
  missing?: string | null
  started?: number
}

export interface SongSeparation {
  status: 'none' | 'running' | 'done' | 'error'
  backing_asset_id?: string
  error?: string
  /** was für die Trennung fehlt (Audio-Umgebung, Modell), sonst null */
  missing?: string | null
}

export interface StudioMedia {
  kind: 'video' | 'image' | 'audio'
  duration: number | null
  audio?: boolean
  width?: number
  height?: number
}

/** Plattform des Social-Pakets (seit 1.9.1) */
export interface SocialPlatform { id: string; label: string; preset: string; max_s: number; size: string }

/** Social-Paket im Projekt (seit 1.9.1): exports = Vorlage → Auftrag; approved_at setzt nur der Nutzer */
export interface SocialPackage {
  id: string
  created_at: number
  platforms: string[]
  fit: string
  text: string
  language: string
  exports: Record<string, string>
  warnings?: string[]
  approved_at: number | null
  text_file?: string
}

export interface StudioProject {
  id: string
  name: string
  /** Szenen, deren Entwurf sich jetzt fertig rechnen lässt, Vorlagen vor ihren Anschlüssen (seit 1.10.0, studio._finals) */
  finals?: string[]
  /** video_quality 'draft' (seit 1.9.16): alle Videoszenen als Entwurf, die guten danach final */
  settings: { width: number; height: number; fps: [number, number]; sample_rate: number; video_quality?: 'dfr' | 'standard' | 'draft'
    /** Musik unter den Sätzen der Spur „Stimme“ im Export leiser (seit 1.7.0) */
    ducking?: boolean
    /** Vorlauf von LTX-2.5-Szenen mit Startbild in Sekunden, der Schnitt steigt danach ein (seit 1.9.2, Vorgabe 1,4) */
    lead_in_s?: number
    /** Ton der Videos und Geräusche im Export mindestens 6 dB unter der Musik (seit 1.9.2) */
    music_first?: boolean
    /** Aussehen des Projekts (seit 1.9.15): gilt in jeder Bild- und Videoszene, zu deren Modell es passt, auch in ihrem
     *  Startbild; eine Szene schaltet es mit params.loras_off ab */
    loras?: LoraRef[]
    /** Stil des Films (seit 1.9.16, Kennung aus StyleInfo): Szenen und Karten ohne eigenen Stil folgen ihm; eine Szene
     *  hat mit params.style einen eigenen ('none' = ohne) */
    style?: string
    /** eigene Worte zum Stil des Films, ohne style sind sie der Stil */
    style_text?: string }
  scenes: StudioScene[]
  markers: StudioMarker[]
  tracks: StudioTrack[]
  clips: StudioClip[]
  media: Record<string, StudioMedia>
  /** Adresse und Art aller verwendeten Assets (Takes und Clips) */
  /** Adresse und Art der verwendeten Assets; Videos dazu Größe und Bildrate, wiederhergestellter Druck seinen Stand
   *  (für die Suchbereiche, seit 3.12.2026) */
  assets: Record<string, {
    url: string; kind: string; prompt: string; preview?: string
    /** Originalname einer hochgeladenen Datei (seit 1.9.3) */
    name?: string
    fps?: number; width?: number; height?: number; duration_s?: number
    /** Vorlauf, den der Schnitt überspringt, und Seed (seit 1.9.15, Vergleichsfenster) */
    lead_in_s?: number; seed?: number
    print?: { source?: string | null; shots: { a: number; b: number; found: number; kept: boolean; box: boolean }[]
      boxes: Record<string, number[]>; restored?: number | null; track?: string | null }
    /** Prüfschritt (seit 1.9.0): Bewegung in px/Bild bei 480 px Breite, Augenabstand bei 1080 Zeilen, Hinweise */
    check?: StudioTakeCheck
    /** Womit gerechnet (seit 1.10.1), steht neben dem Clip-Namen */
    made?: ClipMade
    /** im Rekorder gesprochen (seit 1.10.1): vorgelesener Text, Sprache, Zeitpunkt */
    recorded?: { said: string; language: string; at?: number }
    /** Kopie dieser eigenen Stimme (seit 1.11.0) */
    voice_id?: string
  }>
  tps: number
  edit_duration: number
  composition_duration: number
  history: { undo: number; redo: number }
  /** eigener Ordner im Material (Studio/<Name>, seit 0.5.15) */
  folder?: string
  /** Figuren (seit 0.5.24): Aussehen über LoRAs, Stimme wie bei Sprecher-Szenen */
  characters?: StudioCharacter[]
  /** Textblöcke der Textspuren (seit 1.9.0) */
  texts?: StudioText[]
  /** Social-Pakete (seit 1.9.1) */
  social?: SocialPackage[]
  /** Untertitel aus der Originalaufnahme je Clip (seit 1.9.3): Sätze in der Zeit der Datei */
  transcripts?: Record<string, { language: string; lines: [number, number, string][]; at: number }>
  updated_at: number
}

/** Womit ein Clip gerechnet ist (seit 1.10.1, server/nvai/clip_info.py): nur Bekanntes. Der Seed ist Text, weil JavaScript
 *  große Zahlen rundet. */
/** Womit Schritte und Dekodieren gerechnet sind (meta.own_kernels, seit 1.19.0): eigene Rechenkerne (Triton) oder ComfyUI, und warum */
export interface OwnKernels {
  /** für diesen Auftrag abgewählt */
  off?: boolean
  steps?: 'own' | 'part' | 'comfyui'
  decode?: 'own' | 'comfyui'
  why?: 'small' | 'triton' | 'check' | 'slower' | 'memory' | 'other'
}

export interface ClipMade {
  model?: string
  model_full?: string
  /** LTX-2.5: draft, standard, dfr; MiniMax H3: draft, one (ein Durchgang), refine („Bestes Bild“), full (finalisiert) */
  quality?: 'draft' | 'standard' | 'dfr' | 'one' | 'refine' | 'full'
  /** Größe des ersten Durchgangs bei „Bestes Bild“ */
  first?: [number, number]
  steps?: number
  /** Schritte des zweiten Durchgangs */
  steps2?: number
  cfg?: number
  seed?: string
  loras?: { name: string; strength?: number }[]
  engine?: string
  own_kernels?: OwnKernels
  /** Name der Remote-GPU, auf der er gerechnet wurde, und ihre Karte (seit 1.12.0) */
  remote?: string
  remote_gpu?: string
  /** Bild mit zweitem Durchgang (hires) */
  hires?: boolean
  /** aus einem Entwurf fertig gerechnet bzw. finalisiert */
  final?: boolean
  /** Nachbearbeitung: print, face, upscale, ripple, greenscreen, restore, swap */
  edits?: string[]
  /** hochgeladen, womit gerechnet ist unbekannt */
  upload?: boolean
}

/** Eine Figur im Studio-Projekt (seit 0.5.24). Bild- und Videoszenen nennen sie in params.characters (ihre LoRAs, die
 * zum Modell passen, und deren Trigger), Sprecher-Szenen in params.character (ihre Stimme); eine Videoszene mit
 * params.audio_from spricht den Satz einer Sprecher-Szene, LTX-2.5 bewegt die Lippen dazu. */
export interface StudioCharacter {
  id: string
  name: string
  loras: { model_id: string; strength: number }[]
  /** Beschreibung der Stimme */
  voice: string
  /** Sprecher-Szene, deren Take die Stimme vorgibt */
  voice_from: string | null
  /** Aufnahme als Vorlage, mit voice_text wortgenau */
  voice_asset_id: string | null
  voice_text: string
  /** Akzent der Aufnahme behalten oder entfernen (seit 1.10.1) */
  accent?: 'keep' | 'remove'
  language: string
  /** Charakterblätter (seit 1.9.0): Art der Karte, Beschreibung (englisch), eigener Stil, Vorlagen, Vorgaben */
  kind?: CastKind
  /** Angaben je Art (seit 1.10.0): Geschlecht, Alter, Typ … gehen in jeden Prompt der Karte */
  facts?: Record<string, string | number>
  description?: string
  /** Angaben und Beschreibung als ein englischer Text (seit 1.10.1, vom Server) */
  looks?: string
  /** eigener Stiltext; mit style_id ergänzt er den Stil aus der Liste */
  style?: string
  /** Stil aus der Liste (seit 1.9.16), leer = wie das Projekt */
  style_id?: string
  refs?: string[]
  settings?: { model_id?: string | null; count?: number; seed?: number | null; face_fix?: boolean }
  /** eigener Prompt je Ansicht (sonst die Vorlage des Servers) */
  prompts?: Record<string, string>
  images?: StudioCastImage[]
  /** laufende Aufträge der Karte */
  jobs?: { job: string; role: string; prompt?: string; face_fix?: boolean; fixed_from?: string }[]
  error?: string | null
  /** aus einer anderen Karte entstanden (seit 1.10.0, card_variant.py) */
  variant?: { mode: 'same' | 'match'; topics: string[]; change: string; of: StudioCardOrigin; look: StudioCardOrigin | null }
}
export interface StudioCardOrigin { id: string; name: string; kind: CastKind; asset_id: string | null }

export type CastKind = 'person' | 'vehicle' | 'prop' | 'group'

/** Karte aus einem beliebigen Projekt (seit 1.10.0, GET /api/studio/cards) */
/** Etwas im Papierkorb des Verlaufs */
export interface TrashItem {
  id: string
  kind: string
  name: string
  folder: string
  prompt: string
  url: string | null
  bytes: number
  deleted_at: number
  expires_at: number
}

export interface StudioDeletedCard {
  project: string
  project_name: string
  project_exists: boolean
  folder: string
  id: string
  name: string
  kind: CastKind
  asset_id: string | null
  url: string | null
  /** für sie erzeugte Bilder, die es noch gibt */
  pictures: number
  scenes: number
  deleted_at: number
  expires_at: number
}

export interface StudioCardRow {
  project: string
  project_name: string
  id: string
  name: string
  kind: CastKind
  description: string
  /** Art, Geschlecht und Alter (seit 1.9.0) */
  facts?: Record<string, string | number>
  asset_id: string | null
  url: string | null
  loras: { model_id: string; strength: number }[]
  voice: boolean
  /** ihre Aufnahme, wenn sie eine hat (sonst ist die Stimme nur beschrieben) */
  voice_url: string | null
  voice_asset_id: string | null
  voice_text: string
  accent?: 'keep' | 'remove'
  /** Sprache einer eigenen Aufnahme (seit 1.10.1), sonst '' */
  voice_language?: string
}

/** Animations-Key eines Textblocks: at in Ticks ab Blockbeginn; fehlende Werte gelten aus dem Block */
export interface StudioTextKey { at: number; x?: number; y?: number; scale?: number; opacity?: number; rotation?: number }

/** Textblock auf einer Textspur (seit 1.9.0, studio.text.*). Maße als Anteile: x, y = Mitte des Blocks im Bild,
 *  size = Schriftgröße als Anteil der Bildhöhe, Kontur/Schatten/Kasten als Anteil der Schriftgröße. */
export interface StudioText {
  id: string
  track: string
  start: number
  duration: number
  text: string
  font: string
  bold: boolean
  italic: boolean
  size: number
  color: string
  opacity: number
  align: 'left' | 'center' | 'right'
  line_height: number
  uppercase: boolean
  letter_spacing: number
  stroke: { width: number; color: string }
  shadow: { on: boolean; color: string; opacity: number; blur: number; dx: number; dy: number }
  box: { on: boolean; color: string; opacity: number; pad: number; radius: number }
  x: number
  y: number
  anim_in: { kind: string; seconds: number }
  anim_out: { kind: string; seconds: number }
  keys: StudioTextKey[]
}

/** Eigene Vorlage eines Textblocks: alles außer Text und Zeit */
/** Eigene Stimme (GET /api/voices, seit 1.11.0) */
export interface MyVoice { id: string; name: string; url: string; said: string; language: string; seconds?: number | null; created_at: number }

export interface TextPresetRow { id: string; name: string; look: Partial<StudioText> }

export interface StudioFonts {
  families: { family: string; bold: boolean; italic: boolean; styles: number }[]
  presets: Record<string, Partial<StudioText>>
  defaults: Partial<StudioText>
  animations: string[]
}

/** Ein Bild einer Karte mit dem Prompt und den Einstellungen, mit denen es entstand */
export interface StudioCastImage {
  id: string
  /** main, closeup, front, three_quarter, profile, back, side, rear, interior, detail, sheet */
  role: string
  asset_id: string
  prompt: string
  settings: Record<string, any>
  chosen: boolean
  job_id?: string | null
  at: number
  /** nachgerechnetes Gesicht: aus diesem Bild */
  fixed_from?: string
}

/** Figuren für ein Startbild (seit 1.9.0, POST …/cast/start-refs): Referenzen in Reihenfolge, Sätze für den Prompt */
export interface CastStartRefs {
  reference_asset_ids: string[]
  prompt: string
  /** Stil des Projekts als erster Satz eines Bildes, leer ohne Stil (seit 1.9.16) */
  style?: string
  loras: LoraRef[]
  triggers: string[]
  faces: { character_id: string; name: string; asset_id: string }[]
  items: { character_id: string; name: string; kind: CastKind; role: string; asset_id: string; index: number }[]
  missing: { character_id: string; name: string; role: string }[]
  dropped: { character_id: string; name: string; role: string }[]
  /** Karten, deren Aussehen das Modell weder über Bilder noch über eine LoRA hält (seit 1.9.15) */
  unheld?: { character_id: string; name: string; kind: CastKind; loras: boolean; images: boolean }[]
  /** Figuren aus verschiedenen LoRAs ohne Bild im Auftrag: Sie vermischen sich in einem Bild (seit 1.9.15) */
  mixed?: { character_id: string; name: string; images: boolean }[]
}

export interface CastCatalog {
  kinds: Record<CastKind, { role: string; width: number; height: number; main: boolean; face_fix: boolean }[]>
  sheet: { width: number; height: number }
  /** Angaben je Art (seit 1.10.0), Felder in components/CardFacts.tsx */
  facts?: Record<CastKind, { key: string; type: 'choice' | 'number' | 'text'; choices?: string[]; min?: number; max?: number }[]>
  /** Stile für Karten, Projekt und Szenen (seit 1.9.16) */
  styles?: StyleInfo[]
}

/** Ein Stil aus server/nvai/styles.py; image und video sind der erste Satz eines Szenen-Prompts */
export interface StyleInfo { id: string; label: string; preview: string; image: string; video: string }

export interface StudioProjectInfo {
  id: string
  name: string
  updated_at: number
  scenes: number
  clips: number
  duration_s: number
  folder?: string | null
  /** Aussehen des Projekts (settings.loras, seit 1.9.15) */
  loras?: LoraRef[]
}
