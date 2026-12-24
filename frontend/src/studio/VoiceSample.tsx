// Stimme aus einer Aufnahme (seit 1.10.1 gemeinsam für Sprecher-Szene und Figur): selbst aufnehmen oder eine vorhandene Datei
// nehmen, dazu die Wahl, ob ihr Akzent bleibt. Aufnahmen liegen im Projektordner und stehen allen Szenen und Figuren offen.
import type { ModelInfo, StudioProject } from '../api'
import { AccentField, canKeepAccent, VoiceRecorder, VoiceUpload, type Accent, type OwnRecording } from '../components/VoiceRecorder'
import { t } from '../i18n'
import { Field, PickFirst, recordingsOf } from './fields'

export interface RecordedVoice { voice_asset_id?: string | null; voice_text?: string; accent?: Accent | null; language?: string }

/** Im Projekt aufgenommene Stimmen, neueste zuerst */
export const ownRecordingsOf = (p: StudioProject): OwnRecording[] => Object.entries(p.assets)
  .filter(([, a]) => a.recorded)
  .sort(([, a], [, b]) => (b.recorded!.at ?? 0) - (a.recorded!.at ?? 0))
  .map(([id, a]) => ({ id, name: (a.name || id).replace(/\.wav$/i, ''), url: a.url, said: a.recorded!.said, language: a.recorded!.language }))

export function VoiceSample({ p, models, source, now, open, onPick, onChange }: {
  p: StudioProject
  models: ModelInfo[]
  source: 'record' | 'asset'
  now: RecordedVoice
  /** gewählt, aber noch keine Aufnahme ausgesucht */
  open: boolean
  onPick: (id: string) => void
  onChange: (fields: RecordedVoice) => void
}) {
  const own = ownRecordingsOf(p)
  const mine = own.find((r) => r.id === now.voice_asset_id) ?? null
  const language = now.language || 'auto'
  const files = recordingsOf(p).filter(([id]) => !own.some((r) => r.id === id))
  const accent = !!now.voice_asset_id && !open && (
    <AccentField value={now.accent} recorded={mine?.language} language={language} able={canKeepAccent(models, language)} onChange={(v) => onChange({ accent: v })} />
  )
  if (source === 'record') {
    return (
      <>
        <VoiceRecorder key={p.id} language={language} folder={p.folder} current={mine} earlier={own} onPick={onPick}
          place={t('Die Aufnahme kommt in den Projektordner.', 'The recording goes into the project folder.')}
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
      {accent}
      <p className="muted small">{t('Mit einer Sprache spricht Chatterbox: Es trifft eine echte Stimme gemessen treuer, sucht das beste 10-s-Stück '
        + 'selbst, rechnet drei Takes und nimmt den besten; den Text der Aufnahme braucht es nicht. Nur Aufnahmen, deren Sprecher zugestimmt haben.',
        'With a language Chatterbox speaks: it matches a real voice measurably more closely, finds the best 10 s itself, renders three takes and '
        + 'keeps the best; it does not need the text of the recording. Only recordings whose speakers agreed.')}</p>
    </>
  )
}
