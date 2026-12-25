// Stimme aus einer Aufnahme (seit 1.10.1 gemeinsam für Sprecher-Szene und Figur): eine aus „Meine Stimmen“ (seit 1.11.0),
// selbst aufnehmen oder eine vorhandene Datei nehmen, dazu die Wahl, ob ihr Akzent bleibt. Was ein Projekt nimmt, liegt als
// Kopie in seinem Ordner.
import type { ReactNode } from 'react'
import type { ModelInfo, StudioProject } from '../api'
import { entryOf, KeepVoice, MyVoiceOptions, useMyVoices, voicesKnown, type VoiceEntry } from '../components/myVoices'
import { AccentField, canKeepAccent, VoiceRecorder, VoiceUpload, type Accent, type OwnRecording } from '../components/VoiceRecorder'
import { t } from '../i18n'
import { Field, PickFirst, recordingsOf, type useVoiceSource, type VoiceSource } from './fields'

export interface RecordedVoice { voice_asset_id?: string | null; voice_text?: string; accent?: Accent | null; language?: string }

/** Im Projekt aufgenommene Stimmen, neueste zuerst */
export const ownRecordingsOf = (p: StudioProject): OwnRecording[] => Object.entries(p.assets)
  .filter(([, a]) => a.recorded)
  .sort(([, a], [, b]) => (b.recorded!.at ?? 0) - (a.recorded!.at ?? 0))
  .map(([id, a]) => ({ id, name: (a.name || id).replace(/\.wav$/i, ''), url: a.url, said: a.recorded!.said, language: a.recorded!.language, voiceId: a.voice_id ?? id }))

/** Auswahl „Stimme“ einer Sprecher-Szene oder Figur: beschreiben, eine der eigenen Stimmen, selbst aufnehmen, aus einer
 *  Aufnahme; children sind weitere Wege (Figur, andere Szene). Eine gelöschte Stimme, die das Projekt noch hat, steht mit dabei. */
export function VoiceSelect({ p, voice, now, children }: {
  p: StudioProject; voice: ReturnType<typeof useVoiceSource>; now: RecordedVoice; children?: ReactNode
}) {
  const mine = useMyVoices()
  const here = ownRecordingsOf(p)
  const only = voicesKnown(mine) ? here.filter((x) => !mine.some((a) => a.id === x.voiceId || a.id === x.id)) : []
  const list: VoiceEntry[] = [...mine.map(entryOf), ...only.map((x) => ({ id: x.id, name: x.name, said: x.said, only: true }))]
  const used = voice.source === 'record' && !voice.open ? here.find((x) => x.id === now.voice_asset_id) : undefined
  const chosen = used && list.find((v) => v.id === used.voiceId || v.id === used.id)
  return (
    <label className="st-field">
      <span>{t('Stimme', 'Voice')}</span>
      <select value={chosen ? `voice:${chosen.id}` : voice.source} onChange={(e) => {
        const v = list.find((x) => `voice:${x.id}` === e.target.value)
        if (v) voice.pickMine(v.id, v.said)
        else voice.choose(e.target.value as VoiceSource)
      }}>
        <option value="describe">{t('beschreiben', 'describe')}</option>
        <MyVoiceOptions list={list} />
        <option value="record">{t('selbst aufnehmen', 'record it yourself')}</option>
        <option value="asset">{t('aus einer Aufnahme', 'from a recording')}</option>
        {children}
      </select>
    </label>
  )
}

export function VoiceSample({ p, models, source, now, open, onPick, onMine, onChange }: {
  p: StudioProject
  models: ModelInfo[]
  source: 'record' | 'asset'
  now: RecordedVoice
  /** gewählt, aber noch keine Aufnahme ausgesucht */
  open: boolean
  onPick: (id: string) => void
  /** eine Datei ist jetzt eine eigene Stimme (useVoiceSource.pickMine) */
  onMine: (id: string, said: string) => void
  onChange: (fields: RecordedVoice) => void
}) {
  const own = ownRecordingsOf(p)
  const mine = own.find((r) => r.id === now.voice_asset_id) ?? null
  const language = now.language || 'auto'
  const files = recordingsOf(p).filter(([id]) => !own.some((r) => r.id === id))
  const file = now.voice_asset_id && !open ? p.assets[now.voice_asset_id] : undefined
  const accent = !!now.voice_asset_id && !open && (
    <AccentField value={now.accent} recorded={mine?.language} language={language} able={canKeepAccent(models, language)} onChange={(v) => onChange({ accent: v })} />
  )
  if (source === 'record') {
    return (
      <>
        <VoiceRecorder key={p.id} language={language} folder={p.folder} current={mine} onKept={onMine}
          // Chatterbox trifft eine echte Stimme am besten, braucht aber die Sprache: „Automatisch“ wird zur gesprochenen
          onAsset={(a, said, spoken) => onChange({ voice_asset_id: a.id, voice_text: said, ...(language === 'auto' ? { language: spoken } : {}) })} />
        {accent}
      </>
    )
  }
  return (
    <>
      <VoiceUpload folder={p.folder} onAsset={(a) => onChange({ voice_asset_id: a.id, voice_text: '' })} />
      {files.length > 0 && (
        <label className="st-field">
          <span>{t('Aufnahme', 'Recording')}</span>
          <select value={now.voice_asset_id ?? ''} onChange={(e) => onPick(e.target.value)}>
            <PickFirst show={open} />
            {files.map(([id, a]) => (
              <option key={id} value={id}>{a.kind === 'video' ? '▶ ' : '♪ '}{(a.prompt || a.name || id).slice(0, 50)}</option>
            ))}
          </select>
        </label>
      )}
      <Field
        label={t('Was darin gesagt wird (optional)', 'What is said in it (optional)')}
        value={String(now.voice_text ?? '')}
        area
        rows={2}
        placeholder={t('wortgenau; dann auch Sprechweise und Betonung, sonst nur der Stimmklang',
          'word for word; then also the way of speaking, otherwise only the sound of the voice')}
        onCommit={(v) => onChange({ voice_text: v })}
      />
      {file && /\.(wav|mp3|flac|ogg|m4a|aac|opus)$/i.test(file.url) && (
        <KeepVoice key={now.voice_asset_id} assetId={now.voice_asset_id!} start={(file.kind === 'upload' ? file.name ?? '' : '').replace(/\.\w{2,4}$/, '').slice(0, 60)}
          said={now.voice_text} onKept={onMine} />
      )}
      {accent}
      <p className="muted small">{t('Mit einer Sprache spricht Chatterbox: Es trifft eine echte Stimme gemessen treuer, sucht das beste 10-s-Stück '
        + 'selbst, rechnet drei Takes und nimmt den besten; den Text der Aufnahme braucht es nicht. Nur Aufnahmen, deren Sprecher zugestimmt haben.',
        'With a language Chatterbox speaks: it matches a real voice measurably more closely, finds the best 10 s itself, renders three takes and '
        + 'keeps the best; it does not need the text of the recording. Only recordings whose speakers agreed.')}</p>
    </>
  )
}
