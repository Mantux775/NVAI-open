// Figuren und Stimmen im Assistenten (seit 1.10.0; Nutzer 23.12.2026: „Charakter auswahl soll überarbeitet werden ich soll wie
// in der szene loras oder Card s hinzufügen können. dann beim Voice, ich soll auch eigenen voice hinzufügen können oder aus
// der aufnahme und so weiter“). Bis 1.9.16 gab es genau eine neue Figur und vier feste Stimmen. Jetzt ist es eine Liste: neue
// Figuren (beschreiben, Entwurf wählen), Karten aus anderen Projekten und Figuren aus LoRAs. Wer spricht, hat seine eigene
// Stimme: eine der vier, eine beschriebene, eine Aufnahme oder die einer Karte; Proben hört man vor dem Anlegen.
import { useState, type ReactNode } from 'react'
import { type Asset, type ModelInfo, type SpeechLanguage, type StudioCardRow } from '../api'
import type { CardFactChange, CardFactValues } from '../components/CardFacts'
import { CardLibrary, cardKey, useCardRows } from '../components/CardLibrary'
import { AddLoraCharacter } from '../components/LoraCharacter'
import { useMyVoices, voiceName } from '../components/myVoices'
import { AccentField, keepsAccent, ownRecording, VoiceRecorder, VoiceUpload, type Accent } from '../components/VoiceRecorder'
import { t } from '../i18n'
import { KIND_ONE } from './SceneCast'

export type VoiceId = 'warm_female' | 'calm_male' | 'old_rough' | 'young_bright'
export const VOICES: Record<VoiceId, { label: string; p: string }> = {
  warm_female: { label: t('Warme Frauenstimme', 'Warm female voice'), p: 'A warm, clear female voice, about thirty-five, calm and friendly.' },
  calm_male: { label: t('Ruhige Männerstimme', 'Calm male voice'), p: 'A calm, deep male voice, about forty-five, warm and steady.' },
  old_rough: { label: t('Alt und rau', 'Old and rough'), p: 'An old man with a rough, gravelly, deep voice, speaking slowly and wearily.' },
  young_bright: { label: t('Jung und fröhlich', 'Young and cheerful'), p: 'A bright, cheerful young voice, lively and friendly.' },
}

/** Gesprochene Probe; von einer beschriebenen Stimme klingt jede anders, die gewählte gibt sie für alle Sätze vor */
export interface VoiceSample { id: string; url: string; text: string }
export interface VoicePick {
  /** record = im Rekorder gesprochen (seit 1.10.1), recording = vorhandene Datei */
  kind: 'preset' | 'describe' | 'record' | 'recording' | 'card'
  preset: VoiceId
  /** selbst angeklickt: Geschlecht und Alter der Figur ändern sie nicht mehr */
  picked?: boolean
  /** eigene Beschreibung */
  text: string
  /** Aufnahme und was darin gesagt wird */
  asset: Asset | null
  said: string
  /** ihren Akzent behalten (Vorgabe) oder entfernen (seit 1.10.1) */
  accent?: Accent
  /** Stimme einer Karte */
  card: StudioCardRow | null
  samples: VoiceSample[]
  chosen: string | null
}
export const newVoice = (preset: VoiceId = 'warm_female', card: StudioCardRow | null = null): VoicePick =>
  ({ kind: card ? 'card' : 'preset', preset, text: '', asset: null, said: '', card, samples: [], chosen: null })
/** Bleibt der Akzent ihrer eigenen Aufnahme? Dann spricht Qwen3-TTS, wenn es kann (canKeepAccent) */
export const keepsVoice = (v: VoicePick, language: string) => (v.kind === 'card' ? keepsAccent(v.card?.voice_language, language, v.card?.accent)
  : v.kind === 'record' && !!v.asset && keepsAccent(ownRecording(v.asset)?.language, language, v.accent))
/** Kommt sie aus einer echten Aufnahme (dann spricht Chatterbox sie am treuesten, außer keepsVoice)? */
export const recorded = (v: VoicePick) => (v.kind === 'recording' || v.kind === 'record' ? !!v.asset : v.kind === 'card' && !!v.card?.voice_url)
/** Trifft jeder Satz dieselbe Stimme? Eine nur beschriebene klingt je Satz anders, dann gibt der erste sie vor */
export const voiceFixed = (v: VoicePick) => recorded(v) || (v.kind !== 'card' && !!v.chosen)

/** Eine Figur des Videos */
export interface CastDraft {
  id: string
  from: 'new' | 'card' | 'lora'
  name: string
  /** Aussehen in eigenen Worten (bei LoRA und Karte aus Training bzw. Karte) */
  look: string
  /** Geschlecht, Alter, Wesen (seit 1.10.0) */
  facts: CardFactValues
  /** Foto oder Skizze als Vorlage */
  ref: Asset | null
  drafts: Asset[]
  /** Bild, nach dem alle Startbilder entstehen: ein Entwurf oder die Vorlage selbst */
  chosen: string | null
  /** laufende Aufträge der Entwürfe */
  jobs: string[]
  card: StudioCardRow | null
  lora: { id: string; description: string } | null
  voice: VoicePick
}
let count = 0
const ORDER: VoiceId[] = ['warm_female', 'calm_male', 'young_bright', 'old_rough']
export const newFigure = (nth = 0, fields: Partial<CastDraft> = {}): CastDraft => ({
  id: `f${Date.now().toString(36)}${count++}`, from: 'new', name: '', look: '', facts: {}, ref: null, drafts: [], chosen: null, jobs: [],
  card: null, lora: null, voice: newVoice(ORDER[nth % ORDER.length]), ...fields,
})
/** Stimme, die zu Geschlecht und Alter passt; null, solange beides offen ist */
export const voiceFor = (f: CardFactValues): VoiceId | null => {
  const age = typeof f.age === 'number' ? f.age : f.stage === 'young' ? 10 : f.stage === 'old' ? 70 : null
  if (age !== null && age < 16) return 'young_bright'
  if (f.gender === 'male') return age !== null && age >= 65 ? 'old_rough' : 'calm_male'
  return f.gender === 'female' ? 'warm_female' : null
}
/** Geänderte Angaben einer neuen Figur; ihre vorgeschlagene Stimme zieht mit, eine selbst gewählte oder gehörte bleibt */
export const withFacts = (f: CastDraft, change: CardFactChange): Partial<CastDraft> => {
  const facts = Object.fromEntries(Object.entries({ ...f.facts, ...change }).filter(([, v]) => v !== null)) as CardFactValues
  const next = voiceFor(facts)
  const untouched = f.voice.kind === 'preset' && !f.voice.samples.length && !f.voice.picked
  return { facts, ...(next && untouched ? { voice: { ...f.voice, preset: next } } : {}) }
}
/** Noch nichts eingegeben: zählt nicht als Figur */
export const blankFigure = (f: CastDraft) => f.from === 'new' && !(f.name.trim() || f.look.trim() || Object.keys(f.facts).length || f.ref || f.drafts.length || f.jobs.length || f.chosen)
export const figureReady = (f: CastDraft) => f.from !== 'new' || !!f.chosen
export const kindOf = (f: CastDraft) => f.card?.kind ?? 'person'
/** Fahrzeuge und Requisiten sprechen nicht */
export const canSpeak = (f: CastDraft) => kindOf(f) === 'person' || kindOf(f) === 'group'
export const figureName = (f: CastDraft) => f.name.trim() || t('Neue Figur', 'New character')
/** ihr Bild im Projekt; Karten und LoRAs bringen ihres selbst mit */
export function pictureOf(f: CastDraft): string | null {
  const a = f.drafts.find((x) => x.id === f.chosen) ?? (f.ref && f.ref.id === f.chosen ? f.ref : null)
  return a ? a.thumb_url || a.url : f.card?.url ?? null
}

/** Nennt der Text sie beim Namen („Lena“, „Lenas“, „Lena's“)? */
export function mentions(text: string, name: string): boolean {
  const n = name.trim()
  if (!n) return false
  try {
    return new RegExp(`(?<![\\p{L}\\p{N}])${n.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?:['’]?s)?(?![\\p{L}\\p{N}])`, 'iu').test(text)
  } catch {
    return text.toLowerCase().includes(n.toLowerCase())
  }
}
/** Ist mit dem Sprecher aus dem Drehbuch („Lena“, „the girl Lena (whispering)“) sie gemeint? „Lena's mother“ nicht */
export function isSpeaker(said: string, name: string): boolean {
  const n = name.trim().toLowerCase()
  const s = said.trim().toLowerCase().replace(/^the\s+/, '')
  return !!n && (s === n || new RegExp(`(?:^|\\s)${n.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?=$|[\\s(,:])`, 'u').test(s))
}

// ------------------------------------------------------------------------------------------------------------ Figuren

export function CastList({ cast, open, models, projectId, busy, form, onOpen, onAdd, onCard, onLora, onChange, onRemove }: {
  cast: CastDraft[]
  open: string | null
  models: ModelInfo[]
  /** Projekt, in das eingefügt wird: Seine Karten stehen zuerst */
  projectId: string | null
  busy: boolean
  /** Formular einer neuen Figur (Name, Vorlage, Aussehen, Entwürfe) */
  form: (f: CastDraft) => ReactNode
  onOpen: (id: string | null) => void
  onAdd: () => void
  onCard: (c: StudioCardRow) => void
  onLora: (id: string) => Promise<unknown>
  onChange: (id: string, patch: Partial<CastDraft>) => void
  onRemove: (id: string) => void
}) {
  const [library, setLibrary] = useState(false)
  const now = cast.find((f) => f.id === open)
  const state = (f: CastDraft) => (f.from === 'card' ? t('Karte', 'Card') : f.from === 'lora' ? 'LoRA'
    : f.jobs.length ? t('Entwürfe entstehen …', 'Making drafts …') : f.chosen ? t('neu', 'new') : f.drafts.length ? t('Entwurf wählen', 'choose a draft') : t('noch ohne Bild', 'no picture yet'))
  return (
    <div className="sc">
      <div className="sc-grid wz-cast">
        {cast.map((f) => {
          const pic = pictureOf(f)
          return (
            <button key={f.id} type="button" className={`sc-card kind-${kindOf(f)}${f.id === open ? ' on' : ''}`} aria-expanded={f.id === open}
              title={[figureName(f), f.look].filter(Boolean).join('\n')} onClick={() => onOpen(f.id === open ? null : f.id)}>
              {pic ? <img src={pic} alt="" decoding="async" /> : <span className="sc-noimg" aria-hidden="true">{f.name.trim() ? f.name.trim().charAt(0).toUpperCase() : '?'}</span>}
              <span className="sc-name">{figureName(f)}</span>
              <span className="sc-has">{state(f)}</span>
            </button>
          )
        })}
      </div>
      <div className="st-actions">
        <button type="button" className="btn small" disabled={busy} onClick={onAdd}>{t('+ Neue Figur', '+ New character')}</button>
        <button type="button" className={`btn small${library ? ' on' : ''}`} aria-expanded={library} onClick={() => setLibrary((x) => !x)}
          title={t('Eine fertige Figur, ein Fahrzeug oder ein Requisit aus einem deiner Projekte nehmen', 'Take a finished character, vehicle or prop from one of your projects')}>{t('+ Karte …', '+ Card …')}</button>
        <AddLoraCharacter cards={cast.map((f) => ({ loras: f.lora ? [{ model_id: f.lora.id, strength: 1 }] : f.card?.loras ?? [] }))} models={models} onAdd={onLora} />
      </div>
      {library && (
        <CardLibrary first={projectId} taken={cast.filter((f) => f.card).map((f) => cardKey(f.card!))} onPick={onCard} onClose={() => setLibrary(false)} />
      )}
      {now && (
        <div className="sc-pick wz-figure">
          <div className="sc-pick-head">
            <strong>{figureName(now)}</strong>
            <span className="sc-kind">{now.from === 'card' ? t(`${KIND_ONE[kindOf(now)]} aus „${now.card!.project_name}“`, `${KIND_ONE[kindOf(now)]} from "${now.card!.project_name}"`)
              : now.from === 'lora' ? t('Figur aus LoRA', 'Character from LoRA') : t('Neue Figur', 'New character')}</span>
            <span className="sc-pick-actions">
              <button type="button" className="btn small ghost" disabled={busy} onClick={() => onRemove(now.id)}>{t('Entfernen', 'Remove')}</button>
            </span>
          </div>
          {now.from === 'new' ? form(now) : (
            <>
              <div className="wz-field">
                <span>{t('Name (steht so auch in deinen Szenen)', 'Name (use it like this in your scenes)')}</span>
                <input value={now.name} aria-label={t('Name', 'Name')} onChange={(e) => onChange(now.id, { name: e.target.value })} />
              </div>
              {now.from === 'lora' ? (
                <label className="wz-field">
                  <span>{t('Aussehen, soweit die LoRA es nicht von selbst trifft', 'Looks, where the LoRA does not get them right by itself')}</span>
                  <textarea rows={2} value={now.look} onChange={(e) => onChange(now.id, { look: e.target.value })}
                    placeholder={t('z. B. ein Hase mit blauen Ohren und roter Jacke', 'e.g. a rabbit with blue ears and a red jacket')} />
                </label>
              ) : now.card!.description && <p className="sc-desc small" title={now.card!.description}>{now.card!.description}</p>}
              <p className="muted small">{now.from === 'card'
                ? t('Die Karte kommt mit ihren Bildern, LoRAs und ihrer Stimme als Kopie in dieses Projekt.', 'The card comes into this project as a copy, with its pictures, LoRAs and voice.')
                : t('Name, Stärke und Auslösewort kommen aus der LoRA. Startbilder entstehen mit einem Bildmodell, das sie nimmt.', 'Name, strength and trigger word come from the LoRA. Start images are made with an image model that takes it.')}</p>
            </>
          )}
        </div>
      )}
    </div>
  )
}

/** Wer in einer Szene zu sehen ist: ein Klick je Figur */
export function SeenChips({ cast, seen, onChange }: { cast: CastDraft[]; seen: string[]; onChange: (ids: string[]) => void }) {
  return (
    <div className="wz-seen">
      <span className="muted small">{t('Im Bild:', 'In the picture:')}</span>
      {cast.map((f) => {
        const on = seen.includes(f.id)
        const pic = pictureOf(f)
        return (
          <button key={f.id} type="button" className={`wz-chip wz-who${on ? ' sel' : ''}`} aria-pressed={on}
            onClick={() => onChange(on ? seen.filter((x) => x !== f.id) : [...seen, f.id])}>
            {pic && <img src={pic} alt="" />}{figureName(f)}
          </button>
        )
      })}
    </div>
  )
}

// ------------------------------------------------------------------------------------------------------------ Stimmen

export interface Speaker { key: string; name: string; voice: VoicePick; lines: string[]; person: CastDraft | null }

export function VoiceBlock({ speaker, builtIn, keepsAccents, language, records, folder, fixed, onChange, onSample, onSpoken }: {
  speaker: Speaker
  /** Diese Sprache spricht nur Chatterbox: Eine beschriebene Stimme gibt es dort nicht, nur die eingebaute */
  builtIn: boolean
  /** canKeepAccent für die Sprache der Sätze */
  keepsAccents: boolean
  language: SpeechLanguage
  /** Aufnahmen und Sätze aus dem Verlauf */
  records: Asset[]
  folder: () => Promise<string | undefined>
  /** Karte des Projekts, in das eingefügt wird, mit eigener Stimme: Sie gilt dort auch für andere Szenen */
  fixed: boolean
  onChange: (patch: (v: VoicePick) => Partial<VoicePick>) => void
  /** Spricht den ersten Satz in der gewählten Stimme */
  onSample: () => Promise<VoiceSample>
  /** Sprache einer neuen eigenen Aufnahme */
  onSpoken?: (language: string) => void
}) {
  const v = speaker.voice
  const [making, setMaking] = useState(false)
  const [error, setError] = useState('')
  const cards = useCardRows(true).rows ?? []
  const withVoice = cards.filter((c) => c.voice)
  // Eine andere Stimme: Die Proben der vorigen gelten nicht mehr
  const set = (patch: Partial<VoicePick>) => onChange(() => ({ samples: [], chosen: null, ...patch }))
  const described = v.kind === 'preset' || v.kind === 'describe'
  const all = v.asset && !records.some((a) => a.id === v.asset!.id) ? [v.asset, ...records] : records
  const list = all.filter((a) => !a.meta?.recorded)
  // Eigene Stimme: eine aus „Meine Stimmen“ oder eine neue Aufnahme (fresh)
  const mine = useMyVoices()
  const [fresh, setFresh] = useState(false)
  const current = v.kind === 'record' && v.asset ? ownRecording(mine.find((a) => a.id === v.asset!.id) ?? v.asset) : null
  const choosing = v.kind === 'record' && !v.asset && !fresh && mine.length > 0
  const pickOwn = (a: Asset | null) => { setFresh(false); set({ kind: 'record', asset: a, said: (a && ownRecording(a)?.said) ?? '' }) }
  const listen = async () => {
    setMaking(true)
    setError('')
    try {
      const s = await onSample()
      onChange((x) => ({ samples: [...x.samples, s].slice(-4), ...(x.kind === 'preset' || x.kind === 'describe' ? { chosen: s.id } : {}) }))
    } catch (e: any) {
      setError(String(e?.message ?? e))
    } finally {
      setMaking(false)
    }
  }
  const chip = (on: boolean, label: string, click: () => void, title?: string) => (
    <button type="button" className={`wz-chip${on ? ' sel' : ''}`} aria-pressed={on} title={title} onClick={click}>{label}</button>
  )
  const ready = v.kind === 'recording' || v.kind === 'record' ? !!v.asset : v.kind === 'card' ? !!v.card : v.kind === 'describe' ? !!v.text.trim() : true
  return (
    <div className="wz-voice">
      <div className="wz-voice-head">
        {speaker.person && pictureOf(speaker.person) && <img src={pictureOf(speaker.person)!} alt="" />}
        <strong>{speaker.name}</strong>
        <span className="muted small">{speaker.lines.length === 1 ? t('1 Satz', '1 line') : t(`${speaker.lines.length} Sätze`, `${speaker.lines.length} lines`)}</span>
      </div>
      {fixed ? (
        <span className="muted small">{t('Spricht mit der Stimme ihrer Karte in diesem Projekt. Ändern lässt sie sich dort.', 'Speaks with the voice of its card in this project. You change it there.')}</span>
      ) : (
        <>
          <div className="wz-chips">
            {speaker.person?.card?.voice && chip(v.kind === 'card' && v.card?.id === speaker.person.card.id, t('Stimme der Karte', 'Voice of the card'), () => set({ kind: 'card', card: speaker.person!.card }))}
            {builtIn ? chip(described, t('Eingebaute Stimme', 'Built-in voice'), () => set({ kind: 'preset' }),
              t('Diese Sprache spricht Chatterbox. Eine Stimme nach Beschreibung kann es nicht, eine Aufnahme schon.', 'Chatterbox speaks this language. It cannot make a voice from a description, but it can from a recording.'))
              : (Object.keys(VOICES) as VoiceId[]).map((k) => <span key={k}>{chip(v.kind === 'preset' && v.preset === k, VOICES[k].label, () => set({ kind: 'preset', preset: k, picked: true }))}</span>)}
            {!builtIn && chip(v.kind === 'describe', t('Selbst beschreiben', 'Describe it yourself'), () => set({ kind: 'describe' }))}
            {mine.length > 0 && chip(v.kind === 'record' && (!!v.asset || choosing), t('Meine Stimmen', 'My voices'), () => pickOwn(mine.length === 1 ? mine[0] : null),
              t('Eine Stimme, die du schon aufgenommen hast', 'A voice you have already recorded'))}
            {chip(v.kind === 'record' && !v.asset && !choosing, t('Selbst aufnehmen', 'Record it yourself'), () => { setFresh(true); set({ kind: 'record', asset: null, said: '' }) },
              t('Einen kurzen Text ins Mikrofon lesen; danach steht die Stimme in allen Projekten zur Wahl', 'Read a short text into the microphone; you can then choose the voice in every project'))}
            {chip(v.kind === 'recording', t('Aus einer Aufnahme', 'From a recording'), () => set({ kind: 'recording', asset: null, said: '' }), t('Datei hochladen oder eine Aufnahme aus dem Verlauf nehmen', 'Upload a file or take a recording from the history'))}
            {withVoice.some((c) => c.id !== speaker.person?.card?.id)
              && chip(v.kind === 'card' && v.card?.id !== speaker.person?.card?.id, t('Aus einer Karte …', 'From a card …'), () => set({ kind: 'card', card: null }))}
          </div>
          {v.kind === 'describe' && (
            <textarea rows={2} value={v.text} aria-label={t('Beschreibung der Stimme', 'Description of the voice')} onChange={(e) => set({ text: e.target.value })}
              placeholder={t('z. B. eine helle Mädchenstimme, etwa acht, neugierig und ein bisschen atemlos', 'e.g. a bright girl\'s voice, about eight, curious and a little out of breath')} />
          )}
          {v.kind === 'card' && v.card?.id !== speaker.person?.card?.id && (
            <select value={v.card ? cardKey(v.card) : ''} aria-label={t('Karte mit Stimme', 'Card with a voice')}
              onChange={(e) => set({ card: withVoice.find((c) => cardKey(c) === e.target.value) ?? null })}>
              <option value="" disabled>{t('Karte wählen …', 'Choose a card …')}</option>
              {withVoice.map((c) => <option key={cardKey(c)} value={cardKey(c)}>{c.name || '?'} ({c.project_name})</option>)}
            </select>
          )}
          {choosing && (
            <select value="" aria-label={t('Meine Stimmen', 'My voices')} onChange={(e) => pickOwn(mine.find((a) => a.id === e.target.value) ?? null)}>
              <option value="" disabled>{t('Stimme wählen …', 'Choose a voice …')}</option>
              {mine.map((a) => <option key={a.id} value={a.id}>{voiceName(a)}</option>)}
            </select>
          )}
          {v.kind === 'record' && !choosing && (
            <VoiceRecorder language={language} current={current} onPick={pickOwn} onGone={() => pickOwn(null)}
              onAsset={(a, said, spoken) => { set({ asset: a, said }); onSpoken?.(spoken) }} />
          )}
          {v.kind === 'recording' && (
            <>
              <VoiceUpload folder={folder} onAsset={(a) => set({ asset: a, said: '' })} />
              {list.length > 0 && (
                <select value={v.asset?.id ?? ''} aria-label={t('Aufnahme', 'Recording')}
                  onChange={(e) => {
                    const a = list.find((x) => x.id === e.target.value) ?? null
                    // Ein hier gesprochener Satz kennt seinen Text
                    set({ asset: a, said: a?.meta?.speech && typeof a.meta.text === 'string' ? a.meta.text : '' })
                  }}>
                  <option value="">{t('oder aus dem Verlauf wählen …', 'or choose from the history …')}</option>
                  {list.map((a) => (
                    <option key={a.id} value={a.id}>{(String(a.meta?.original_name || '') || a.prompt || a.filename).slice(0, 60)}{a.meta?.seconds ? ` (${a.meta.seconds} s)` : ''}</option>
                  ))}
                </select>
              )}
              {v.asset && (
                <>
                  <audio controls preload="none" src={v.asset.url} />
                  <textarea rows={2} value={v.said} onChange={(e) => set({ said: e.target.value })} aria-label={t('Was darin gesagt wird', 'What is said in it')}
                    placeholder={t('Was darin gesagt wird, wortgenau (freiwillig; hilft Qwen3-TTS bei der Sprechweise)', 'What is said in it, word for word (optional; helps Qwen3-TTS with the way of speaking)')} />
                </>
              )}
              <span className="muted small">{t('8 bis 10 Sekunden durchgehend gesprochen, ohne Musik. Nur Aufnahmen, deren Sprecher zugestimmt haben.', '8 to 10 seconds of continuous speech, without music. Only recordings whose speakers agreed.')}</span>
            </>
          )}
          {(v.kind === 'record' || v.kind === 'recording') && v.asset && (
            <AccentField value={v.accent} recorded={current?.language} language={language} able={keepsAccents} onChange={(accent) => set({ accent })} />
          )}
          {v.kind === 'card' && v.card && (v.card.voice_url ? <audio controls preload="none" src={v.card.voice_url} />
            : <span className="muted small">{t('Die Stimme der Karte ist beschrieben, eine Aufnahme gibt es noch nicht.', 'The voice of the card is described, there is no recording yet.')}</span>)}
          {ready && !(v.kind === 'card' && !v.card?.voice_url) && (
            <div className="wz-samples">
              <button type="button" className="btn small" disabled={making} onClick={listen}>
                {making ? t('Probe entsteht …', 'Making a sample …') : v.samples.length ? t('▶ Noch eine Probe', '▶ Another sample') : t('▶ Probe anhören', '▶ Hear a sample')}
              </button>
              <span className="muted small">{t(`„${speaker.lines[0].length > 60 ? `${speaker.lines[0].slice(0, 57)}…` : speaker.lines[0]}“`, `"${speaker.lines[0].length > 60 ? `${speaker.lines[0].slice(0, 57)}…` : speaker.lines[0]}"`)}</span>
              {v.samples.map((s, i) => (
                <label key={s.id} className={`wz-sample${v.chosen === s.id ? ' sel' : ''}`}>
                  {described && <input type="radio" name={`wz-sample-${speaker.key}`} checked={v.chosen === s.id} onChange={() => onChange(() => ({ chosen: s.id }))} />}
                  <span className="small">{t(`Probe ${i + 1}`, `Sample ${i + 1}`)}</span>
                  <audio controls preload="none" src={s.url} />
                </label>
              ))}
              {described && !builtIn && v.samples.length > 0 && (
                <span className="muted small">{t('Dieselbe Beschreibung klingt jedes Mal etwas anders. Die gewählte Probe gibt die Stimme für alle Sätze vor.', 'The same description sounds a little different every time. The chosen sample sets the voice for all lines.')}</span>
              )}
            </div>
          )}
          {error && <span className="warn-text small">{error}</span>}
        </>
      )}
    </div>
  )
}
