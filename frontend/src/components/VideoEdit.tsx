// Im Video tauschen (seit 1.8.7; Nutzer 6.12.2026: „baue ein feature ein zum beispiel klamoten oder objekte auf einem
// video zu tauschen, oder die pose. es soll in studio und generieren vorhanden sein.“). Dieselbe Eingabe unter einem
// fertigen Video in Generieren und in der Szene im Studio: Weg, Anweisung bzw. Person, Ton, Start mit Zeit.
import { useEffect, useState, type ReactNode } from 'react'
import type { Asset, ModelInfo, VideoEditMode } from '../api'
import { estimateApi, totalSeconds } from '../flow/estimate'
import { fitsMode } from '../flow/generate/models'
import { fmtEta } from '../flow/time'
import { t } from '../i18n'
import { useDraft } from '../studio/fields'

export interface VideoEditChoice {
  mode: VideoEditMode
  instruction: string
  image_asset_id: string | null
  match_pose: boolean
  keep_audio: boolean
}

/** LTX-2.5, das hier rechnet: geladen und nutzbar, die empfohlene Fassung zuerst */
export function videoEditModel(models: ModelInfo[]): ModelInfo | undefined {
  const ok = models.filter((m) => m.kind === 'video' && m.family === 'ltx25' && m.installed && m.usable !== false)
  return ok.find((m) => m.recommended) ?? ok[0]
}

const MODE_LABEL: Record<VideoEditMode, () => string> = {
  restyle: () => t('Aussehen ändern', 'Change the look'),
  pose_edit: () => t('Haltung ändern', 'Change the pose'),
  motion: () => t('Bewegung übernehmen', 'Take over the movement'),
}

const MODE_HINT: Record<VideoEditMode, () => string> = {
  restyle: () => t('Kleidung, Objekte, Farben: FLUX 3 ändert das erste Bild, LTX-2.5 rechnet nur neu, was sich ändert, und folgt dabei Bild für Bild den Bewegungen des Originals. Raum, Kamera und ein unverändertes Gesicht bleiben die aus deinem Clip.',
    'Clothes, objects, colors: FLUX 3 changes the first frame, LTX-2.5 recomputes only what changes and follows the movements of the original frame by frame. The room, the camera and an unchanged face stay those of your clip.'),
  pose_edit: () => t('Eine andere Haltung im ersten Bild (Hand heben, sich setzen), der Clip entsteht daraus neu. Die Bewegung danach ist neu, der Ton bleibt.',
    'A different posture in the first frame (raise a hand, sit down); the clip is recomputed from it. The movement afterwards is new; the sound stays.'),
  motion: () => t('Die Person aus einem Foto oder Video macht die Bewegung dieses Clips nach. FLUX 3 stellt sie zuerst in die erste Pose und den Bildausschnitt des Clips.',
    'The person from a photo or video performs the movement of this clip. FLUX 3 first places them in the first pose and framing of the clip.'),
}

const PLACEHOLDER: Record<VideoEditMode, () => string> = {
  restyle: () => t('z. B. the man wears a bright yellow hooded raincoat', 'e.g. the man wears a bright yellow hooded raincoat'),
  pose_edit: () => t('z. B. she raises her right hand and waves', 'e.g. she raises her right hand and waves'),
  motion: () => '',
}

export function VideoEditPanel({ assetId, models, images, videos, personSlot, personId, onPerson, busy, onRun, onShowModels,
  initial, onDraft, compact }: {
  /** das Video (bei „Bewegung übernehmen“: dessen Bewegung übernommen wird) */
  assetId: string
  models: ModelInfo[]
  /** Fotos zur Wahl der Person (Generieren); im Studio stattdessen personSlot */
  images?: Asset[]
  /** Videos zur Wahl der Person: Es zählt ihr erstes Bild (seit 1.9.16; die Frage hieß schon immer „Foto oder Video“) */
  videos?: Asset[]
  personSlot?: ReactNode
  personId?: string | null
  onPerson?: (id: string | null) => void
  busy: boolean
  onRun: (choice: VideoEditChoice) => void
  onShowModels?: () => void
  initial?: Partial<VideoEditChoice>
  /** Studio: jede Änderung an der Szene merken, bis 1.9.15 war eine getippte Anweisung beim Szenenwechsel weg */
  onDraft?: (draft: Pick<VideoEditChoice, 'mode' | 'instruction' | 'match_pose' | 'keep_audio'>) => void
  compact?: boolean
}) {
  const [mode, setMode] = useState<VideoEditMode>(initial?.mode ?? 'restyle')
  const [instruction, setInstruction, saveInstruction] = useDraft(initial?.instruction ?? '', (v) => keep({ instruction: v }))
  const [matchPose, setMatchPose] = useState(initial?.match_pose ?? true)
  const [keepAudio, setKeepAudio] = useState(initial?.keep_audio ?? true)
  const [est, setEst] = useState<number | null>(null)
  const keep = (d: Partial<VideoEditChoice>) => onDraft?.({ mode, instruction, match_pose: matchPose, keep_audio: keepAudio, ...d })
  const ltx = videoEditModel(models)
  const needsPose = mode !== 'pose_edit'
  const poseReady = !!ltx?.features?.pose_control
  const missingLink = (ltx?.features?.missing as Record<string, string> | undefined)?.pose_control
  // Das erste Bild baut FLUX 3 um; nur „Bewegung übernehmen“ ohne den Haltungs-Schritt kommt ohne aus
  const needsFlux = mode !== 'motion' || matchPose
  const fluxReady = models.some((m) => fitsMode(m, 'restore') && m.installed && m.usable !== false)
  const person = personId ?? null
  useEffect(() => {
    estimateApi.many([{ kind: 'video_edit', params: { asset_id: assetId, mode } }])
      .then((r) => setEst(totalSeconds(r.items[0])))
      .catch(() => setEst(null))
  }, [assetId, mode])
  const blocked = !ltx || (needsPose && !poseReady) || (needsFlux && !fluxReady) || (mode === 'motion' ? !person : !instruction.trim())
  return (
    <div className={compact ? 'video-edit compact' : 'video-edit'}>
      <div className="flow-seg" role="group" aria-label={t('Weg', 'Path')}>
        {(['restyle', 'pose_edit', 'motion'] as VideoEditMode[]).map((m) => (
          <button key={m} type="button" aria-pressed={mode === m} title={MODE_HINT[m]()}
            onClick={() => { if (m !== mode) { setMode(m); keep({ mode: m }) } }}>
            {MODE_LABEL[m]()}
          </button>
        ))}
      </div>
      <p className="hint small">{MODE_HINT[mode]()}</p>
      {mode !== 'motion' ? (
        <label className="st-field">
          <span>{mode === 'restyle' ? t('Was ändert sich? (ein englischer Satz)', 'What changes? (one English sentence)')
            : t('Welche Haltung? (ein englischer Satz)', 'Which posture? (one English sentence)')}</span>
          <textarea rows={2} value={instruction} placeholder={PLACEHOLDER[mode]()}
            onChange={(e) => setInstruction(e.target.value)}
            onBlur={() => saveInstruction()} />
        </label>
      ) : (
        <>
          {personSlot ?? (
            <label className="st-field">
              <span>{t('Person (Foto oder Video)', 'Person (photo or video)')}</span>
              <select value={person ?? ''} onChange={(e) => onPerson?.(e.target.value || null)}>
                <option value="">{t('– wählen –', '– choose –')}</option>
                {([[t('Bilder', 'Images'), images ?? []], [t('Videos (ihr erstes Bild)', 'Videos (their first frame)'), videos ?? []]] as const)
                  .filter(([, list]) => list.length > 0).map(([label, list]) => (
                    <optgroup key={label} label={label}>
                      {list.map((a) => (
                        <option key={a.id} value={a.id}>{String(a.meta?.original_name || a.prompt || a.filename.split('/').pop()).slice(0, 70)}</option>
                      ))}
                    </optgroup>
                  ))}
              </select>
            </label>
          )}
          <label className="check small">
            <input type="checkbox" checked={matchPose} onChange={(e) => { setMatchPose(e.target.checked); keep({ match_pose: e.target.checked }) }} />
            {t('Person zuerst in die erste Pose stellen (FLUX 3)', 'Place the person in the first pose first (FLUX 3)')}
          </label>
        </>
      )}
      <label className="check small">
        <input type="checkbox" checked={keepAudio} onChange={(e) => { setKeepAudio(e.target.checked); keep({ keep_audio: e.target.checked }) }} />
        {t('Ton des Originals behalten (die Lippen folgen ihm)', 'Keep the original sound (the lips follow it)')}
      </label>
      {!ltx && (
        <p className="warn-text small">
          {t('Braucht LTX-2.5: unter „Modelle“ laden.', 'Needs LTX-2.5: download it under “Models”.')}{' '}
          {onShowModels && <button type="button" className="btn small ghost" onClick={onShowModels}>{t('Modelle', 'Models')}</button>}
        </p>
      )}
      {ltx && needsPose && !poseReady && (
        <p className="warn-text small">
          {t('Dafür fehlen Union-Control und SDPose (2,7 GB): LTX-2.5 unter „Modelle“ erneut laden, es holt nur, was fehlt.',
            'Union-Control and SDPose are missing for this (2.7 GB): download LTX-2.5 again under “Models”; it only fetches what is missing.')}
          {missingLink && <> <a href={missingLink} target="_blank" rel="noreferrer">{t('Quelle', 'Source')}</a></>}
        </p>
      )}
      {ltx && needsFlux && !fluxReady && (
        <p className="warn-text small">
          {t('Braucht FLUX 3 Image Klein: unter „Modelle“ laden.', 'Needs FLUX 3 Image Klein: download it under “Models”.')}{' '}
          {onShowModels && <button type="button" className="btn small ghost" onClick={onShowModels}>{t('Modelle', 'Models')}</button>}
        </p>
      )}
      <div className="flow-row">
        <button type="button" className="btn small primary" disabled={busy || blocked}
          onClick={() => onRun({ mode, instruction: instruction.trim(), image_asset_id: person, match_pose: matchPose,
            keep_audio: keepAudio })}>
          ⇄ {MODE_LABEL[mode]()}
        </button>
        <span className="muted small">
          {est ? fmtEta(est) : ''}{est ? ' · ' : ''}{t('neues Ergebnis, das Original bleibt', 'a new result; the original stays')}
        </span>
      </div>
    </div>
  )
}
