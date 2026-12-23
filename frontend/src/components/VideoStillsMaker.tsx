// Standbilder aus einem Video als Referenzbilder (seit 1.9.14). Anlass: Ein Tester wollte wie bei Cloud-Diensten einen
// Clip als Referenz geben, aus dem nur das Aussehen der Person kommt, während die Bewegung neu aus dem Prompt entsteht.
// Das Vorlagenvideo von MiniMax H3 Referenz (Weg „Layout/Blocking“, <Video 1>) gibt dagegen Kamera und Bewegung vor;
// dieser Baustein sagt das dazu. Der Server wählt scharfe Bilder mit gut sichtbarem Gesicht (nur CPU, wenige Sekunden),
// die Seite legt sie zu den Referenzen. Zugeklappt nur ein Knopf.
import { useRef, useState } from 'react'
import { api, type Asset } from '../api'
import { t } from '../i18n'

/** „<Picture 2>, <Picture 3> and <Picture 4>“ */
function tags(numbers: number[]): string {
  const list = numbers.map((k) => `<Picture ${k}>`)
  return list.length > 1 ? `${list.slice(0, -1).join(', ')} and ${list[list.length - 1]}` : list[0] ?? ''
}

/** Der Satz für den Prompt: alle Standbilder zeigen dieselbe Person (englisch, wie die übrigen Prompt-Hilfen) */
export function stillsSentence(numbers: number[]): string {
  return numbers.length > 1
    ? `The person in ${tags(numbers)} is one and the same person seen at different moments; keep exactly their face, hair and clothes.`
    : `The person from ${tags(numbers)}, with exactly their face, hair and clothes.`
}

const SENTENCE = /The person (?:in|from) <Picture \d+>(?:(?:, | and )<Picture \d+>)*(?: is one and the same person seen at different moments; keep|, with) exactly their face, hair and clothes\.\s*/g

/** Der Prompt mit dem Satz davor; ein früherer mit anderen Nummern fällt weg */
export function withStillsSentence(prompt: string, sentence: string): string {
  const rest = prompt.replace(SENTENCE, '').trim()
  return rest ? `${sentence} ${rest}` : sentence
}

export function VideoStillsMaker({ projectId, videos, refs, room, uploadFolder, onDone, onSentence }: {
  /** Studio-Projekt: die Standbilder kommen in seinen Ordner */
  projectId?: string | null
  /** wählbare Videos (Verlauf, Uploads, Projektmaterial) */
  videos: { id: string; label: string }[]
  /** die gewählten Referenzen in ihrer Reihenfolge: daraus die Nummern der Standbilder, auch nach dem Abwählen */
  refs: string[]
  /** noch freie Plätze für Referenzen */
  room: number
  /** Ordner für ein hochgeladenes Video (Projektordner), sonst oberste Ebene */
  uploadFolder?: string
  onDone: (assetIds: string[]) => void
  /** Satz in den Prompt übernehmen; ohne Rückruf kein Knopf */
  onSentence?: (text: string) => void
}) {
  const [open, setOpen] = useState(false)
  const [videoId, setVideoId] = useState('')
  const [uploads, setUploads] = useState<Asset[]>([])
  const [count, setCount] = useState(4)
  const [busy, setBusy] = useState<'' | 'upload' | 'stills'>('')
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<{ ids: string[]; times: number[]; faces: boolean } | null>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const max = Math.max(0, Math.min(9, room))
  const n = Math.min(count, max)
  const choices = [...uploads.map((a) => ({ id: a.id, label: String(a.meta?.original_name || a.filename).slice(0, 60) })),
    ...videos.filter((v) => !uploads.some((a) => a.id === v.id))]

  const upload = async (f: File) => {
    setError(null)
    setBusy('upload')
    try {
      const a = await api.upload(f, uploadFolder || undefined)
      setUploads((list) => [a, ...list])
      setVideoId(a.id)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy('')
    }
  }

  const start = async () => {
    if (!videoId || n < 1) return
    setError(null)
    setResult(null)
    setBusy('stills')
    try {
      const r = await api.referenceStills({ asset_id: videoId, count: n, project_id: projectId ?? null })
      const ids = r.assets.map((a) => a.id)
      setResult({ ids, times: r.stills.map((s) => s.time), faces: r.with_face > 0 })
      onDone(ids)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy('')
    }
  }

  const fmt = (s: number) => t(s.toFixed(1).replace('.', ','), s.toFixed(1))
  const numbers = refs.flatMap((id, i) => (result?.ids.includes(id) ? [i + 1] : []))
  const done = result && (
    <p className="muted small">
      {result.faces
        ? t(`${result.ids.length} Standbilder bei ${result.times.map(fmt).join(' · ')} s, das frontale zuerst. Bilder mit Hand vor dem Gesicht, geschlossenen Augen oder angeschnittenem Kopf oben abwählen.`,
          `${result.ids.length} stills at ${result.times.map(fmt).join(' · ')} s, the frontal one first. Deselect pictures above with a hand in front of the face, closed eyes or a cut-off head.`)
        : t(`Kein Gesicht gefunden: ${result.ids.length} der schärfsten Bilder, über das Video verteilt.`,
          `No face found: ${result.ids.length} of the sharpest frames, spread over the video.`)}
      {onSentence && numbers.length > 0 && (
        <>
          {' '}
          <button type="button" className="btn small ghost" onClick={() => onSentence(stillsSentence(numbers))}
            title={stillsSentence(numbers)}>
            {t('Satz in den Prompt', 'Add the sentence to the prompt')}
          </button>
        </>
      )}
    </p>
  )

  if (!open) {
    return (
      <div className="sheet-maker">
        <button type="button" className="btn small ghost" onClick={() => setOpen(true)} disabled={max < 1}
          title={max < 1
            ? t('Alle Plätze für Referenzen sind belegt.', 'All reference slots are taken.')
            : t('Aussehen aus einem Video übernehmen: NVAI-open zieht scharfe Bilder der Person heraus und legt sie als Referenzen an. Die Bewegung beschreibt der Prompt.',
              'Take the look from a video: NVAI-open pulls sharp frames of the person out of it and adds them as references. The prompt describes the motion.')}>
          {t('＋ Standbilder aus einem Video', '＋ Stills from a video')}
        </button>
        {done}
      </div>
    )
  }
  return (
    <div className="sheet-maker sheet-form">
      <label className="st-field">
        <span>{t('Video mit der Person', 'Video of the person')}</span>
        <select value={videoId} disabled={!!busy} onChange={(e) => setVideoId(e.target.value)}>
          <option value="">{t('— Video wählen —', '— choose a video —')}</option>
          {choices.map((v) => <option key={v.id} value={v.id}>{v.label}</option>)}
        </select>
      </label>
      <input ref={fileRef} type="file" accept="video/*" hidden onChange={(e) => {
        const f = e.target.files?.[0]
        e.target.value = ''
        if (f) void upload(f)
      }} />
      <div className="row-between">
        <button type="button" className="btn small ghost" style={{ whiteSpace: 'nowrap' }} disabled={!!busy}
          onClick={() => fileRef.current?.click()}>
          {busy === 'upload' ? t('lädt hoch …', 'uploading …') : t('Video hochladen', 'Upload video')}
        </button>
        <select value={n} disabled={!!busy || max < 1} onChange={(e) => setCount(Number(e.target.value))}
          style={{ width: 'auto', flex: '0 0 auto' }} title={t('Wie viele Standbilder', 'How many stills')}>
          {Array.from({ length: max }, (_, i) => i + 1).map((k) => (
            <option key={k} value={k}>{k === 1 ? t('1 Bild', '1 picture') : t(`${k} Bilder`, `${k} pictures`)}</option>
          ))}
        </select>
        <button type="button" className="btn small primary" disabled={!videoId || !!busy || n < 1} onClick={start}>
          {busy === 'stills' ? t('sucht Standbilder …', 'finding stills …') : t('Standbilder holen', 'Get stills')}
        </button>
        <button type="button" className="btn small ghost" disabled={!!busy} onClick={() => setOpen(false)}>
          {t('Zuklappen', 'Collapse')}
        </button>
      </div>
      {done}
      <p className="hint small">{t(
        'Aus dem Video kommt nur das Aussehen: Gesicht, Haare, Kleidung. Gewählt werden scharfe Bilder mit gut sichtbarem Gesicht, verschieden in Zeit, Kopfhaltung und Ausschnitt. Im Prompt alle als dieselbe Person ansprechen, dann die neue Bewegung beschreiben; ein scharfes Porträtfoto vorn in der Liste hilft dem Gesicht. Soll das Video dagegen Kamera und Bewegung vorgeben: Weg „Layout/Blocking“.',
        'Only the look comes from the video: face, hair, clothes. It picks sharp frames with a clearly visible face, different in time, head turn and framing. Address them all as the same person in the prompt, then describe the new motion; a sharp portrait photo first in the list helps the face. If the video should set camera and motion instead: path “Layout/Blocking”.')}</p>
      {error && <p className="warn-text small">{error}</p>}
    </div>
  )
}
