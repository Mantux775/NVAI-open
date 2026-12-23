// Projektbereich des Studios (rechts, wenn nichts gewählt ist), seit 1.9.15 in eigener Datei und neu geordnet. Nutzer
// 22.12.2026: „"Videoszenen (LTX-2.5)" das ist irgendwie nicht mehr alles … es muss noch übersichtlich bleiben, aber
// wofür ist es?“, „Figuren option passt auch nicht mehr ganz, und layout ist kaputt, es muss ja dann auch character
// cards rein und grey blocking“, „projekt soll auch "Aussehen" loras anbieten können die dann für das projekt eingesetzt
// werden (in den clips default)“. Oben Name, Format und die Qualität der Videoszenen (mit einer Zeile je Videomodell,
// was sie dort bedeutet), darunter aufklappbar Aussehen, Charakterkarten, Blocking, Ton im Export und die Hilfe.
import { Fragment, useEffect, useRef, useState } from 'react'
import {
  LORA_BASE_LABEL, SPEECH_LANGUAGES, api, type ModelInfo, type StudioCharacter, type StudioProject, type StudioScene,
} from '../api'
import { CardFacts } from '../components/CardFacts'
import { CardVariant, VariantOrigin, canVary } from '../components/CardVariant'
import { AddLoraCharacter, CardLoras } from '../components/LoraCharacter'
import { StyleField, StyleWords, projectStyle, styleSources, useStyles } from '../components/StylePicker'
import { VideoStill } from '../components/VideoStill'
import { isLookLora, loraShort, sceneModel, sceneNum, sceneTitle } from '../flow/studio/logic'
import { t } from '../i18n'
import { Field, PickFirst, StrengthInput, recordingsOf, useVoiceSource, type VoiceSource } from './fields'
import { CardLibrary } from '../components/CardLibrary'
import { VoiceInput } from '../components/VoiceRecorder'
import { KINDS, KIND_ONE, viewsOf } from './SceneCast'
import { Section } from './Section'
import { SongPanel } from './Song'
import { decimal, sec } from './time'
import type { Selection } from './Timelines'

type Command = (command: string, params: Record<string, unknown>) => Promise<any>
type Active = Partial<Record<string, string | null>> | undefined

/** Formate für bestehende Projekte (neue beginnen mit 1920 × 1080) */
const FORMATS: { label: string; w: number; h: number }[] = [
  { label: t('1920 × 1080 Querformat (YouTube)', '1920 × 1080 landscape (YouTube)'), w: 1920, h: 1080 },
  { label: t('1080 × 1920 Hochformat (Shorts)', '1080 × 1920 portrait (Shorts)'), w: 1080, h: 1920 },
  { label: t('1280 × 720 Querformat', '1280 × 720 landscape'), w: 1280, h: 720 },
  { label: t('3840 × 2160 (4K)', '3840 × 2160 (4K)'), w: 3840, h: 2160 },
]
const FRAME_RATES = [24, 25, 30, 50, 60]

export function ProjectProps({ p, models, active, onCommand, onSelect, onShowModels, onOpenCast, onOpenBlocking }: {
  p: StudioProject
  models: ModelInfo[]
  active?: Active
  onCommand: Command
  onSelect: (s: Selection) => void
  onShowModels?: () => void
  /** Generieren → Charakterblätter mit diesem Projekt, auf Wunsch bei einer Karte */
  onOpenCast?: (cardId?: string) => void
  /** Generieren → Blocking mit diesem Projekt (seit 1.9.15) */
  onOpenBlocking?: () => void
}) {
  const s = p.settings
  const fps = s.fps[0] / s.fps[1]
  const format = FORMATS.findIndex((f) => f.w === s.width && f.h === s.height)
  const sound = [s.ducking ? t('Musik unter Sprache leiser', 'music lower under speech') : '',
    s.music_first ? t('Effekte unter der Musik', 'effects under the music') : ''].filter(Boolean)
  return (
    <div className="st-inspector st-project">
      <h3>{t('Projekt', 'Project')}</h3>
      <Field label={t('Name', 'Name')} value={p.name} required onCommit={(v) => onCommand('project.update', { name: v.trim() })} />
      {/* Musikvideo (seit 1.9.3): oben, sobald ein Song auf einer Tonspur liegt */}
      <SongPanel p={p} onCommand={onCommand} />
      <div className="st-grid2">
        <label className="st-field">
          <span>{t('Format', 'Format')}</span>
          <select value={format} onChange={(e) => {
            const f = FORMATS[Number(e.target.value)]
            if (f) onCommand('project.update', { width: f.w, height: f.h })
          }}>
            {format < 0 && <option value={-1}>{s.width} × {s.height}</option>}
            {FORMATS.map((f, i) => <option key={f.label} value={i}>{f.label}</option>)}
          </select>
        </label>
        <label className="st-field">
          <span>{t('Bildrate', 'Frame rate')}</span>
          <select value={FRAME_RATES.includes(fps) ? fps : ''} onChange={(e) => onCommand('project.update', { fps: [Number(e.target.value), 1] })}>
            {!FRAME_RATES.includes(fps) && <option value="">{decimal(fps.toFixed(3))}</option>}
            {FRAME_RATES.map((r) => <option key={r} value={r}>{r} fps</option>)}
          </select>
        </label>
      </div>
      <VideoQuality p={p} models={models} active={active} onCommand={onCommand} />
      <Looks p={p} models={models} active={active} onCommand={onCommand} onShowModels={onShowModels} />
      <Cards p={p} models={models} onCommand={onCommand} onShowModels={onShowModels} onOpenCast={onOpenCast} />
      <Blocking p={p} onSelect={onSelect} onOpenBlocking={onOpenBlocking} />
      <Section id="project.sound" title={t('Ton im Export', 'Sound in the export')}
        summary={sound.join(', ') || t('unverändert', 'unchanged')}>
        <label className="st-check" title={t('Beim Export wird die Musik (Tonspuren ohne Bahn) unter jedem Satz der Spur „Stimme“ um 10 dB leiser, mit kurzem Vorlauf und weichem Übergang. Stimme, Geräusche und der Ton der Videos bleiben unverändert.',
          'On export, the music (audio tracks without a lane) drops by 10 dB under every line on the “Voice” track, with a short lead and a soft transition. Voice, sound effects and the sound of the videos stay unchanged.')}>
          <input type="checkbox" checked={!!s.ducking} onChange={(e) => onCommand('project.update', { ducking: e.target.checked })} />
          <span>{t('Musik unter Sprache leiser (Ducking, −10 dB)', 'Music lower under speech (ducking, −10 dB)')}</span>
        </label>
        <label className="st-check" title={t('Beim Export bleiben der Ton der Videos und die Geräusche überall, wo Musik läuft, mindestens 6 dB unter der Musik; nur Lauteres wird abgesenkt, mit kurzem Vorlauf und weicher Rückkehr. Für Musikvideos.',
          'On export, the sound of the videos and the sound effects stay at least 6 dB under the music wherever music plays; only louder parts are lowered, with a short lead and a soft return. For music videos.')}>
          <input type="checkbox" checked={!!s.music_first} onChange={(e) => onCommand('project.update', { music_first: e.target.checked })} />
          <span>{t('Effekte unter der Musik halten (Musikvideo)', 'Keep effects under the music (music video)')}</span>
        </label>
      </Section>
      <Section id="project.help" title={t('So geht es', 'How it works')} summary={t('Werkzeuge und Tasten', 'tools and keys')}>
        <p className="muted small">
          {t('Eine Szene, einen Clip, einen Marker oder links Material anklicken; Rechtsklick zeigt überall, was geht. Werkzeuge links oben: Auswahl (V), Schneiden (C), Magnet (S, ohne Magnet andocken mit Umschalt). Mehrere Objekte: Rahmen im Leeren aufziehen oder Umschalt-Klick. Leertaste spielt ab, Strg+K schneidet am Abspielkopf, Strg+C/X/V kopiert, schneidet aus, fügt am Abspielkopf ein, Strg+D setzt eine Überblendung, Entf löscht, Esc zeigt wieder den Schnitt. Spuren: Rechtsklick auf V1, A1 … fügt hinzu oder entfernt, Auge und Lautsprecher schalten Bild und Ton (auch im Export).',
            'Click a scene, a clip, a marker or media on the left; right-click anywhere shows what you can do. Tools at the top left: Selection (V), Razor (C), Magnet (S; without it, hold Shift to dock). Several objects: drag a box in empty space or Shift-click. Space plays, Ctrl+K cuts at the playhead, Ctrl+C/X/V copies, cuts, pastes at the playhead, Ctrl+D adds a dissolve, Del deletes, Esc shows the edit again. Tracks: right-click V1, A1 … to add or remove, the eye and speaker switch picture and sound (also in the export).')}
        </p>
      </Section>
      <p className="muted small st-project-stats">
        {t(`${p.scenes.length} Szenen, ${p.clips.length} Clips, Schnitt ${decimal(sec(p.edit_duration).toFixed(1))} s`,
          `${p.scenes.length} scenes, ${p.clips.length} clips, edit ${decimal(sec(p.edit_duration).toFixed(1))} s`)}
      </p>
    </div>
  )
}

// ------------------------------------------------------------------------------------------ Qualität der Videoszenen

/** Kurzname fürs Videomodell: „LTX-2.5 (NVFP4, distilled, with sound)“ → „LTX-2.5“ */
const shortModel = (m: ModelInfo) => m.name.replace(/\s*\([^)]*\)\s*$/, '')

interface QualityRow { key: string; name: string; best: string; fast: string; draft: string | null; choice: boolean }

/** Was die Einstellung bei diesem Modell bewirkt, in einem Satz (wie studio._job_request und studio._refined) */
function qualityRow(m: ModelInfo): QualityRow {
  const f = m.features ?? {}
  // Entwurf (seit 1.9.16) nur, wo das Modell danach größer oder besser kann: aus der ersten Stufe (draft_stage, seit 1.10.0)
  // oder im kleinen Format (draft_final)
  const d = f.draft_final?.draft
  const small = f.draft_stage ? t('erst nur die erste Stufe, weich und schnell; daraus rechnet „Final“ denselben Clip fertig', 'only the first stage at first, soft and fast; from it "Final" finishes the same clip')
    : d ? t(`klein und schnell (${d.w} × ${d.h})`, `small and fast (${d.w} × ${d.h})`) : null
  const row = (best: string, fast: string, choice = true) => ({ key: `${m.family}|${best}`, name: shortModel(m), best, fast, draft: small, choice })
  const box = f.recommended?.size
  if (m.family === 'ltx25' && f.recommended?.quality === 'standard' && box) {
    const own = f.dfr_caution
      ? t(`${box[0]} × ${box[1]} ohne DFR: DFR in 1080p braucht 10 GB Grafikspeicher`, `${box[0]} × ${box[1]} without DFR: DFR at 1080p needs 10 GB of graphics memory`)
      : t(`${box[0]} × ${box[1]} ohne DFR: größer lief auf Radeons noch nicht sicher`, `${box[0]} × ${box[1]} without DFR: larger has not run safely on Radeons yet`)
    return row(own, own, false)
  }
  if (m.family === 'ltx25' && f.dfr) {
    return row(t('mit DFR: über die ganze Länge scharf, rund anderthalbfache Zeit', 'with DFR: sharp over the whole clip, about 1.5 times the time'),
      t('ohne DFR', 'without DFR'))
  }
  if (m.family === 'ltx25' && f.missing?.dfr) {
    const need = t('ohne DFR; dafür fehlt das Detail-IC-LoRA (unter „Modelle“)', 'without DFR; the detail IC-LoRA for it is missing (under "Models")')
    return row(need, need)
  }
  if (f.refine) {
    const fast = t('ein Durchgang in 1344 × 768', 'one pass at 1344 × 768')
    return f.recommended?.quality === 'refine'
      ? row(t('zwei Durchgänge: Bewegung und Ton, dann das Bild in 1080p', 'two passes: motion and sound, then the picture in 1080p'), fast)
      : row(t('ein Durchgang; „Bestes Bild“ je Szene, braucht viel Arbeitsspeicher', 'one pass; "Best picture" per scene, needs a lot of system RAM'), fast, false)
  }
  if (f.missing?.refine) {
    const need = t('ein Durchgang; für „Bestes Bild“ fehlen zwei Dateien (unter „Modelle“)', 'one pass; two files for "Best picture" are missing (under "Models")')
    return row(need, need)
  }
  const same = t('immer gleich, ohne Wahl', 'always the same, no choice')
  return row(same, same, false)
}

/** Vorgabe für alle Videoszenen. Je Videomodell, das die Szenen benutzen (sonst die geladenen mit Wahl), eine Zeile, was
 *  sie dort heißt; hat keines eine Wahl (etwa nur Wan), steht hier nichts. */
function VideoQuality({ p, models, active, onCommand }: { p: StudioProject; models: ModelInfo[]; active?: Active; onCommand: Command }) {
  const s = p.settings
  const used = p.scenes.filter((x) => x.lane === 'video' && x.kind === 'video')
    .map((x) => sceneModel(x, models, active)).filter((m): m is ModelInfo => !!m)
  const list = used.length ? used
    : models.filter((m) => m.kind === 'video' && m.installed && m.usable !== false && qualityRow(m).choice)
  const rows = [...new Map(list.map((m) => { const r = qualityRow(m); return [`${r.name}|${r.best}`, r] })).values()]
  const now = s.video_quality ?? 'dfr'
  const canDraft = now === 'draft' || rows.some((r) => r.draft)
  // Auf Karten unter 16 GB und auf Radeons rechnen „Beste“ und „Schneller“ dasselbe: dann nur „Beste“ (und „Entwurf“)
  const canFast = now === 'standard' || rows.some((r) => r.best !== r.fast)
  const ltx = list.some((m) => m.family === 'ltx25')
  if (!rows.some((r) => r.choice || r.best !== r.fast) && !ltx) return null
  const choices = [['dfr', t('Beste', 'Best')], ...(canFast ? [['standard', t('Schneller', 'Faster')]] : []), ...(canDraft ? [['draft', t('Entwurf', 'Draft')]] : [])] as [typeof now, string][]
  return (
    <>
      <div className="st-field">
        <span>{t('Qualität der Videoszenen', 'Quality of the video scenes')}</span>
        {choices.length > 1 && (
          <div className="flow-seg sf-ways pp-seg" role="group" aria-label={t('Qualität der Videoszenen', 'Quality of the video scenes')}>
            {choices.map(([v, label]) => (
              <button key={v} type="button" aria-pressed={now === v} onClick={() => now !== v && onCommand('project.update', { video_quality: v })}>{label}</button>
            ))}
          </div>
        )}
        <dl className="pp-rows">
          {rows.map((r) => (
            <Fragment key={`${r.name}|${r.best}`}>
              <dt>{r.name}</dt>
              <dd>{now === 'dfr' ? r.best : now === 'draft' && r.draft ? r.draft : r.fast}</dd>
            </Fragment>
          ))}
        </dl>
        <span className="small">{now === 'draft'
          ? t('Erst alle Clips als Entwurf rechnen, ansehen und in den Schnitt legen. Passt der Film, rechnet der grüne Knopf oben sie fertig und tauscht sie im Schnitt.',
            'First render all clips as drafts, look at them and put them into the edit. When the film works, the green button at the top finishes them and swaps them in the edit.')
          : choices.length > 1 && t('Die Vorgabe für alle Videoszenen; unter „Optionen“ kann eine Szene davon abweichen.',
            'The default for all video scenes; a scene can differ under "Options".')}</span>
      </div>
      {ltx && (
        <label className="st-field" title={t('LTX-2.5 steht nach dem Startbild oft 0,6–1,2 s still. Szenen mit Startbild werden so viel länger erzeugt, der Schnitt steigt erst danach ein. Nicht bei Endbild, Schleife, Layout-Video und nahtlosem Anschluss.',
          'After the start image LTX-2.5 often stands still for 0.6–1.2 s. Scenes with a start image are generated this much longer and the edit starts after it. Not with an end image, loop, layout video or seamless chain.')}>
          <span>{t('Vorlauf nach dem Startbild (nur LTX-2.5)', 'Lead-in after the start image (LTX-2.5 only)')}</span>
          <select value={String(s.lead_in_s ?? 1.4)} onChange={(e) => onCommand('project.update', { lead_in_s: Number(e.target.value) })}>
            {![0, 0.7, 1.4, 2].includes(s.lead_in_s ?? 1.4) && <option value={String(s.lead_in_s)}>{decimal(String(s.lead_in_s))} s</option>}
            <option value="1.4">{t('1,4 s (Vorgabe)', '1.4 s (default)')}</option>
            <option value="2">2 s</option>
            <option value="0.7">{t('0,7 s', '0.7 s')}</option>
            <option value="0">{t('Aus', 'Off')}</option>
          </select>
        </label>
      )}
    </>
  )
}

// ----------------------------------------------------------------------------------------------- Aussehen (Stil, LoRAs)

const baseName = (family: string) => LORA_BASE_LABEL[family] ?? family

/** Stil des Films (seit 1.9.16, settings.style): steht vor jedem Szenen-Prompt und gilt für alle Karten ohne eigenen.
 *  LoRAs für das ganze Projekt (settings.loras): gelten in jeder Szene, zu deren Modell sie passen, auch in den
 *  Startbildern. Je Szene abweichend: der Stil unter „Stil“ (params.style), LoRAs unter „Optionen“ (params.loras_off) */
function Looks({ p, models, active, onCommand, onShowModels }: {
  p: StudioProject; models: ModelInfo[]; active?: Active; onCommand: Command; onShowModels?: () => void
}) {
  const looks = p.settings.loras ?? []
  const styles = useStyles()
  const style = projectStyle(styles, p.settings)
  const [error, setError] = useState<string | null>(null)
  const set = (loras: { model_id: string; strength: number }[]) => onCommand('project.update', { loras })
  const byId = (id: string) => models.find((m) => m.id === id)
  const pictures = p.scenes.filter((x) => x.lane === 'video').map((x) => ({ s: x, m: sceneModel(x, models, active) }))
  const scenesFor = (m: ModelInfo) => pictures.filter((x) => (x.m?.lora_bases ?? []).includes(m.family)
    && !(x.s.params?.loras_off ?? []).includes(m.id)).length
  const forImages = (m: ModelInfo) => models.some((x) => x.kind === 'image' && x.installed && (x.lora_bases ?? []).includes(m.family))
  const where = (m: ModelInfo): string => {
    const n = scenesFor(m)
    const parts = [n ? t(`${n} ${n === 1 ? 'Szene' : 'Szenen'}`, `${n} ${n === 1 ? 'scene' : 'scenes'}`) : '',
      forImages(m) ? t('Startbilder', 'start images') : ''].filter(Boolean)
    return parts.join(', ') || t('noch keine passende Szene', 'no matching scene yet')
  }
  // Zur Wahl: erst Basen, die zu Szenen des Projekts passen, dann Bildmodelle (Startbilder), dann der Rest
  const free = models.filter((m) => isLookLora(m) && !looks.some((l) => l.model_id === m.id))
  const rank = (m: ModelInfo) => (scenesFor(m) ? 0 : forImages(m) ? 1 : 2)
  const groups = [...new Set([...free].sort((a, b) => rank(a) - rank(b)).map((m) => m.family))]
  // Karten bestimmen das Bildmodell ihrer Startbilder (mit Bildern FLUX 3, mit LoRA deren Modell): Eine Stil-LoRA für ein
  // anderes gilt dort nicht
  const cards = (p.characters ?? []).some((c) => (c.images ?? []).length || c.loras.length)
  const lost = cards && looks.some((l) => { const m = byId(l.model_id); return !!m && forImages(m) && !m.family.startsWith('flux3') })
  return (
    <Section id="project.looks" title={t('Aussehen', 'Look')} defaultOpen={looks.length > 0 || !!p.settings.style || !!p.settings.style_text}
      summary={[style?.label, ...looks.map((l) => `${loraShort(byId(l.model_id)?.name ?? l.model_id)} ${decimal(String(l.strength))}`)].filter(Boolean).join(', ') || t('kein Stil', 'no style')}>
      <p className="muted small">
        {t('Gilt in jeder Szene, auch in ihrem Startbild, und für alle Charakterkarten ohne eigenen Stil. Eine Szene wählt unter „Stil“ einen anderen oder keinen.',
          'Applies to every scene, also to its start image, and to all character cards without a style of their own. A scene takes another one or none under "Style".')}
      </p>
      <StyleField value={p.settings.style ?? ''} text={p.settings.style_text ?? ''} first={{ label: t('Kein Stil', 'No style'), hint: t('Jede Szene sieht aus, wie ihr Prompt es sagt.', 'Every scene looks the way its prompt says.') }}
        onChange={(id) => onCommand('project.update', { style: id })}>
        <StyleWords value={p.settings.style_text ?? ''} tile={p.settings.style ?? ''} models={models} sources={styleSources(p.characters ?? [])}
          upload={(f) => api.upload(f, p.folder ?? undefined).then((a) => a.id)} onError={setError}
          onChange={(text, tile) => onCommand('project.update', { style_text: text, ...(tile !== undefined ? { style: tile } : {}) })} />
        {error && <p className="warn-text small">{error}</p>}
      </StyleField>
      <p className="muted small">
        {t('LoRAs dazu: gelten in Szenen, deren Modell zu ihnen passt; eine Szene schaltet sie unter „Optionen“ ab.', 'LoRAs on top: used in scenes whose model fits them; a scene switches them off under "Options".')}
      </p>
      {looks.map((l) => {
        const m = byId(l.model_id)
        return (
          <div key={l.model_id} className="st-lora-row">
            <span className="st-lora-name" title={[m?.best_for, m?.trigger ? `Trigger: ${m.trigger}` : ''].filter(Boolean).join(' · ')}>
              <span>{loraShort(m?.name ?? l.model_id)}</span>
              <span className={m?.installed || !models.length ? 'muted small' : 'warn-text small'}>
                {!m ? (models.length ? t('fehlt auf diesem Rechner', 'missing on this computer') : '…') : !m.installed ? t('nicht geladen', 'not downloaded')
                  : `${baseName(m.family)} · ${where(m)}`}
              </span>
            </span>
            <StrengthInput value={l.strength}
              onCommit={(v) => set(looks.map((x) => (x.model_id === l.model_id ? { ...x, strength: v } : x)))} />
            <button type="button" className="btn small ghost" title={t('Aus dem Projekt nehmen', 'Remove from the project')}
              onClick={() => set(looks.filter((x) => x.model_id !== l.model_id))}>✕</button>
          </div>
        )
      })}
      {free.length > 0 ? (
        <label className="st-field">
          <select value="" aria-label={t('LoRA hinzufügen', 'Add a LoRA')}
            onChange={(e) => { const m = byId(e.target.value); if (m) set([...looks, { model_id: m.id, strength: m.features?.strength ?? 0.8 }]) }}>
            <option value="">{t('+ LoRA hinzufügen …', '+ Add LoRA …')}</option>
            {groups.map((g) => (
              <optgroup key={g} label={baseName(g)}>
                {free.filter((m) => m.family === g).map((m) => <option key={m.id} value={m.id}>{loraShort(m.name)}</option>)}
              </optgroup>
            ))}
          </select>
        </label>
      ) : looks.length === 0 && (
        <p className="small">{t('Noch keine LoRA fürs Aussehen geladen.', 'No look LoRA downloaded yet.')}</p>
      )}
      {lost && (
        <p className="muted small">
          {t('In Szenen mit Charakterkarten bestimmen die Karten das Modell fürs Startbild: mit Bildern FLUX 3, mit LoRA deren Modell. Dort gilt nur, was zu ihm passt.',
            'In scenes with character cards, the cards decide the start image model: FLUX 3 for cards with pictures, the LoRA\'s model for cards with a LoRA. Only what fits it is used there.')}
        </p>
      )}
      {onShowModels && (
        <button type="button" className="link-btn small pp-link" onClick={onShowModels}>{t('Weitere LoRAs unter „Modelle“ suchen →', 'Find more LoRAs under "Models" →')}</button>
      )}
    </Section>
  )
}

// ------------------------------------------------------------------------------------------------ Charakterkarten

/** Alle Karten des Projekts als Kacheln nach Art. Angeklickt steht darunter, was am Projekt hängt: Name, LoRAs, Stimme;
 *  Bilder und Ansichten macht Generieren → Charakterblätter. */
function Cards({ p, models, onCommand, onShowModels, onOpenCast }: {
  p: StudioProject; models: ModelInfo[]; onCommand: Command; onShowModels?: () => void; onOpenCast?: (cardId?: string) => void
}) {
  const cards = p.characters ?? []
  const [openId, setOpenId] = useState<string | null>(null)
  const [library, setLibrary] = useState(false)
  const [problem, setProblem] = useState('')  // Karte angelegt, aber ihr Hauptbild rechnet nicht
  const counts = KINDS.map(({ kind, label }) => {
    const n = cards.filter((c) => (c.kind ?? 'person') === kind).length
    return { n, label: n === 1 ? KIND_ONE[kind] : label }
  }).filter((x) => x.n)
  const add = async (params: Record<string, unknown> = {}) => {
    const r = await onCommand('character.add', params)
    if (r?.id) setOpenId(String(r.id))
  }
  return (
    <Section id="project.cards" title={t('Charakterkarten', 'Character cards')} className="st-sec-cast" defaultOpen
      summary={counts.map((x) => `${x.n} ${x.label}`).join(', ') || t('noch keine', 'none yet')}>
      <div className="sc">
        {!cards.length && (
          <p className="muted small">
            {t('Eine Karte hält Gesicht, Kleidung oder Fahrzeug über alle Einstellungen gleich: mit Bildern aus den Charakterblättern oder mit einer LoRA, dazu auf Wunsch eine Stimme. In der Szene wählst du, wer zu sehen ist.',
              'A card keeps a face, clothes or a vehicle the same across every shot: with pictures from the character sheets or with a LoRA, plus a voice if you like. In the scene you choose who is seen.')}
          </p>
        )}
        {KINDS.map(({ kind, label }) => {
          const of = cards.filter((c) => (c.kind ?? 'person') === kind)
          if (!of.length) return null
          const open = of.find((c) => c.id === openId)
          return (
            <div key={kind} className="sc-group">
              <span className="sc-group-head">{label}</span>
              <div className="sc-grid">
                {of.map((c) => <CardTile key={c.id} p={p} c={c} open={c.id === openId} onClick={() => setOpenId(c.id === openId ? null : c.id)} />)}
              </div>
              {open && <CardEditor key={open.id} p={p} c={open} models={models} onCommand={onCommand} onShowModels={onShowModels}
                onOpenCast={onOpenCast} onClose={() => { setOpenId(null); setProblem('') }} problem={problem}
                onMade={(id, error) => { setProblem(error ?? ''); setOpenId(id) }} />}
            </div>
          )
        })}
        <div className="st-actions">
          <button type="button" className="btn small" onClick={() => void add()}
            title={t('Leere Karte anlegen, etwa nur für eine Stimme', 'Create an empty card, e.g. just for a voice')}>{t('+ Karte', '+ Card')}</button>
          <button type="button" className={`btn small${library ? ' on' : ''}`} aria-expanded={library} onClick={() => setLibrary((x) => !x)}
            title={t('Eine fertige Karte aus einem anderen Projekt übernehmen, mit Bildern, LoRAs und Stimme', 'Take a finished card from another project, with pictures, LoRAs and voice')}>
            {t('+ Aus anderem Projekt …', '+ From another project …')}
          </button>
          <AddLoraCharacter cards={cards} models={models} onAdd={(id) => add({ from_lora: id })} />
          {onOpenCast && (
            <button type="button" className="btn small ghost" onClick={() => onOpenCast()}
              title={t('Generieren → Charakterblätter mit diesem Projekt: Karten mit Bildern anlegen, Ansichten erzeugen und wählen',
                'Generate → Character sheets with this project: create cards with pictures, make and choose views')}>
              {t('Charakterblätter öffnen →', 'Open character sheets →')}
            </button>
          )}
        </div>
        {library && (
          <CardLibrary hide={p.id} onClose={() => setLibrary(false)}
            onPick={async (c) => { await add({ from_card: { project: c.project, id: c.id } }); setLibrary(false) }} />
        )}
      </div>
    </Section>
  )
}

function CardTile({ p, c, open, onClick }: { p: StudioProject; c: StudioCharacter; open: boolean; onClick: () => void }) {
  const views = viewsOf(c)
  const thumb = views.find((v) => v.role === 'main') ?? views[0]
  const url = thumb ? p.assets[thumb.asset_id]?.url : undefined
  const voice = !!(c.voice || c.voice_from || c.voice_asset_id)
  const has = (c.jobs ?? []).length ? t('rechnet …', 'computing …')
    : [c.loras.length ? 'LoRA' : '', voice ? t('Stimme', 'voice') : ''].filter(Boolean).join(' · ')
  return (
    <button type="button" className={`sc-card kind-${c.kind ?? 'person'}${open ? ' on' : ''}`} onClick={onClick} aria-expanded={open}
      title={[c.name, has, c.description].filter(Boolean).join('\n')}>
      {url ? <img src={url} alt="" loading="lazy" decoding="async" />
        : <span className="sc-noimg" aria-hidden="true">{(c.name || '?').trim().charAt(0).toUpperCase()}</span>}
      <span className="sc-name">{c.name || t('Ohne Namen', 'Unnamed')}</span>
      {has && <span className="sc-has">{has}</span>}
    </button>
  )
}

/** Eine Karte im Projekt: Name, Aussehen (LoRAs), Stimme (bis 1.9.14 „Figur“ als Klappzeile) */
function CardEditor({ p, c, models, onCommand, onShowModels, onOpenCast, onClose, onMade, problem }: {
  p: StudioProject
  c: StudioCharacter
  models: ModelInfo[]
  onCommand: Command
  onShowModels?: () => void
  onOpenCast?: (cardId?: string) => void
  onClose: () => void
  /** eine Variante dieser Karte ist angelegt */
  onMade: (id: string, error?: string) => void
  problem?: string
}) {
  const box = useRef<HTMLDivElement>(null)
  const [varying, setVarying] = useState(false)
  useEffect(() => { box.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }) }, [varying])
  const update = (fields: Record<string, unknown>) => onCommand('character.update', { id: c.id, ...fields })
  const voiceScenes = p.scenes.filter((x) => x.lane === 'voice')
  const recordings = recordingsOf(p)
  // Eine Sprecher-Szene dieser Figur ist die naheliegende Vorlage, sonst wählt der Nutzer selbst
  const mine = voiceScenes.filter((x) => x.params?.character === c.id)
  const voice = useVoiceSource(c.id, { voice_from: c.voice_from, voice_asset_id: c.voice_asset_id, voice_text: c.voice_text },
    { scene: (mine.length === 1 ? mine : voiceScenes).map((x) => x.id), asset: recordings.map(([id]) => id) }, (fields) => update({ ...fields }))
  const source = voice.source
  const kind = c.kind ?? 'person'
  const pictures = (c.images ?? []).length > 0
  if (varying) {
    return (
      <div className="sc-pick pp-card" ref={box}>
        <CardVariant p={p} card={c} models={models} run={onCommand} onShowModels={onShowModels} onClose={() => setVarying(false)} onMade={onMade} />
      </div>
    )
  }
  return (
    <div className="sc-pick pp-card" ref={box}>
      <div className="sc-pick-head">
        <strong>{c.name || t('Ohne Namen', 'Unnamed')}</strong>
        <span className="sc-kind">{KIND_ONE[kind] ?? ''}</span>
        <span className="sc-pick-actions">
          {canVary(c) && (
            <button type="button" className="btn tiny ghost" onClick={() => setVarying(true)}
              title={kind === 'person' || kind === 'group' ? t('Neue Karte aus dieser: andere Kleidung oder eine passende Figur', 'New card from this one: other clothes or a matching character')
                : t('Neue Karte aus dieser: andere Farbe, anderer Zustand oder ein passendes Stück', 'New card from this one: another color, another condition or a matching piece')}>
              {t('Variante …', 'Variant …')}
            </button>
          )}
          {onOpenCast && (
            <button type="button" className="btn tiny ghost" onClick={() => onOpenCast(c.id)}
              title={t('Bilder, Ansichten und Beschreibung: diese Karte unter Generieren → Charakterblätter öffnen', 'Pictures, views and description: open this card under Generate → Character sheets')}>
              {pictures ? t('Karte öffnen', 'Open card') : t('Bilder anlegen', 'Add pictures')}
            </button>
          )}
          <button type="button" className="btn tiny ghost" onClick={onClose} title={t('Zuklappen', 'Close')}>✕</button>
        </span>
      </div>
      {c.description && <p className="sc-desc small" title={c.description}>{c.description}</p>}
      {problem && <p className="warn-text small">{t('Das Hauptbild rechnet noch nicht: ', 'The main image is not computing yet: ')}{problem}</p>}
      {c.variant && <VariantOrigin p={p} card={c} onDetach={() => update({ variant: null })} />}
      {pictures ? (
        <Field label={t('Name', 'Name')} value={c.name} required onCommit={(v) => update({ name: v.trim() })} />
      ) : (
        <div className="st-grid2">
          <Field label={t('Name', 'Name')} value={c.name} required onCommit={(v) => update({ name: v.trim() })} />
          <label className="st-field">
            <span>{t('Art', 'Kind')}</span>
            <select value={kind} onChange={(e) => update({ kind: e.target.value })}>
              {Object.entries(KIND_ONE).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
            </select>
          </label>
        </div>
      )}
      <CardFacts kind={kind} value={c.facts ?? {}} lora={c.loras.length > 0} onChange={(facts) => update({ facts })} />
      <CardLoras c={c} models={models} onChange={(loras) => update({ loras })} onShowModels={onShowModels} />
      {kind === 'person' && <>
        <div className="st-grid2">
          <label className="st-field">
            <span>{t('Stimme', 'Voice')}</span>
            <select value={source} onChange={(e) => voice.choose(e.target.value as VoiceSource)}>
              <option value="describe">{t('beschreiben', 'describe')}</option>
              <option value="scene" disabled={voiceScenes.length === 0}>{t('wie der Take einer Sprecher-Szene …', 'like the take of a voice scene …')}</option>
              <option value="asset">{t('aus einer Aufnahme', 'from a recording')}</option>
            </select>
          </label>
          <label className="st-field">
            <span>{t('Sprache', 'Language')}</span>
            <select value={c.language || 'auto'} onChange={(e) => update({ language: e.target.value })}>
              {SPEECH_LANGUAGES.map((l) => <option key={l.id} value={l.id}>{l.label}</option>)}
            </select>
          </label>
        </div>
        {source === 'describe' && (
          <Field label={t('Beschreibung der Stimme', 'Description of the voice')} value={c.voice} area rows={3}
            placeholder={t('z. B. eine tiefe, raue Männerstimme, etwa sechzig. Dieselbe Beschreibung klingt je Satz etwas anders: ist ein Satz gut, ihn als Vorlage wählen.',
              'e.g. a deep, rough male voice, about sixty. The same description sounds a little different per line: once a line is good, choose it as the reference.')}
            onCommit={(v) => update({ voice: v })} />
        )}
        {source === 'scene' && (
          <label className="st-field">
            <span>{t('Vorlage', 'Reference')}</span>
            <select value={c.voice_from ?? ''} onChange={(e) => update({ voice_from: e.target.value || null })}>
              <PickFirst show={voice.open} />
              {voiceScenes.map((x) => <option key={x.id} value={x.id}>{x.title || x.prompt.slice(0, 40) || x.id}</option>)}
            </select>
            <span className="small">{t('Deren gewählter Take gibt die Stimme für alle Sätze der Figur vor; ohne Take wird sie zuerst erzeugt (nach der Beschreibung).',
              'Its chosen take sets the voice for all of the character\'s lines; without a take it is generated first (from the description).')}</span>
          </label>
        )}
        {source === 'asset' && (
          <>
            <VoiceInput language={c.language || 'auto'} folder={p.folder}
              onAsset={(a, said) => update({ voice_from: null, voice_asset_id: a.id, voice_text: said })} />
            {recordings.length > 0 && (
              <label className="st-field">
                <span>{t('Aufnahme', 'Recording')}</span>
                <select value={c.voice_asset_id ?? ''} onChange={(e) => voice.pickRecording(e.target.value)}>
                  <PickFirst show={voice.open} />
                  {recordings.map(([id, a]) => (
                    <option key={id} value={id}>{a.kind === 'video' ? '▶ ' : '♪ '}{(a.prompt || a.name || id).slice(0, 50)}</option>
                  ))}
                </select>
              </label>
            )}
            <Field label={t('Was darin gesagt wird (optional)', 'What is said in it (optional)')} value={c.voice_text} area rows={2}
              placeholder={t('wortgenau; dann auch Sprechweise und Betonung, sonst nur der Stimmklang',
                'word for word; then also the way of speaking, otherwise only the sound of the voice')}
              onCommit={(v) => update({ voice_text: v })} />
          </>
        )}
        <p className="muted small">
          {t('Sprecher-Szenen wählen die Figur unter „Stimme“. Eine Videoszene mit „Ton aus Sprecher-Szene“ spricht deren Satz mit den Lippen.',
            'Voice scenes choose the character under "Voice". A video scene with "Sound from voice scene" speaks that line with its lips.')}
        </p>
      </>}
      <div className="st-actions">
        <button type="button" className="btn small ghost danger-text" onClick={() => { onClose(); onCommand('character.delete', { id: c.id }) }}
          title={t('Aus dem Projekt nehmen; die Bilder bleiben im Projektordner. Strg+Z holt die Karte zurück.', 'Remove it from the project; the pictures stay in the project folder. Ctrl+Z brings the card back.')}>
          {t('Karte löschen', 'Delete card')}
        </button>
      </div>
    </div>
  )
}

// -------------------------------------------------------------------------------------------------------- Blocking

/** Graue Animationen aus Blender, die Kamera und Bewegung vorgeben (params.guide_asset_id): welche Szenen eine haben und
 *  der Weg in den Bereich Generieren → Blocking */
function Blocking({ p, onSelect, onOpenBlocking }: { p: StudioProject; onSelect: (s: Selection) => void; onOpenBlocking?: () => void }) {
  const scenes = p.scenes.filter((x: StudioScene) => x.lane === 'video' && x.params?.guide_asset_id)
  return (
    <Section id="project.blocking" title={t('Blocking', 'Blocking')}
      summary={scenes.length ? t(`${scenes.length} ${scenes.length === 1 ? 'Szene' : 'Szenen'}`, `${scenes.length} ${scenes.length === 1 ? 'scene' : 'scenes'}`) : t('keins', 'none')}>
      <p className="muted small">
        {t('Eine graue Animation, etwa aus Blender, legt Kamera, Wege und Timing fest; das Videomodell malt darauf die fertige Szene. In der Szene: Weg „Layout/Blocking“.',
          'A grey animation, from Blender for example, sets the camera, the paths and the timing; the video model paints the finished scene on it. In the scene: path "Layout/Blocking".')}
      </p>
      {scenes.length > 0 && (
        <div className="pp-scenes">
          {scenes.map((x) => {
            const url = p.assets[x.params.guide_asset_id]?.url
            return (
              <button key={x.id} type="button" className="pp-scene" onClick={() => onSelect({ type: 'scene', id: x.id })}
                title={t('Szene öffnen', 'Open the scene')}>
                {url ? <VideoStill url={url} /> : <span className="sc-noimg" />}
                <span className="pp-scene-name">{sceneNum(p, x.id)} · {sceneTitle(x)}</span>
              </button>
            )
          })}
        </div>
      )}
      {onOpenBlocking && (
        <button type="button" className="btn small ghost pp-link" onClick={onOpenBlocking}
          title={t('Generieren → Blocking mit diesem Projekt: Blocking hochladen, Startbild und Prompt dazu', 'Generate → Blocking with this project: upload the blocking, add start image and prompt')}>
          {t('Blocking öffnen →', 'Open Blocking →')}
        </button>
      )}
    </Section>
  )
}
