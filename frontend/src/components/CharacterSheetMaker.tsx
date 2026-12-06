// Charakterblatt erstellen (seit 1.8.5, Auftrag character_sheet; Nutzer: „beim generieren einen abschnitt mit character
// sheets fürs video erstellen … mit face korrekturen eingebaut und automatisiert“). Nahaufnahme und vier Ansichten
// einer Figur mit FLUX 3; die kleinen Gesichter rechnet der Server danach mit der Nahaufnahme nach. Zugeklappt nur ein
// Knopf; fertige Blätter meldet onDone (die Seite nimmt sie als Referenz oder zeigt sie zur Auswahl).
import { useEffect, useRef, useState } from 'react'
import { api, type Asset } from '../api'
import { estimateApi, totalSeconds } from '../flow/estimate'
import { fmtEta } from '../flow/time'
import { t } from '../i18n'

export function CharacterSheetMaker({ projectId, photos, onDone }: {
  /** Studio-Projekt: die Blätter kommen in seinen Ordner */
  projectId?: string | null
  /** Fotos, aus denen das Gesicht kommen kann; ohne Liste kein Fotofeld */
  photos?: Asset[]
  onDone: (assetIds: string[]) => void
}) {
  const [open, setOpen] = useState(false)
  const [desc, setDesc] = useState('')
  const [photo, setPhoto] = useState('')
  const [count, setCount] = useState(2)
  const [running, setRunning] = useState<{ stage: string; progress: number } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState(0)
  const [est, setEst] = useState<number | null>(null)
  const alive = useRef(true)
  useEffect(() => () => { alive.current = false }, [])
  useEffect(() => {
    if (!open) return
    estimateApi.many([{ kind: 'character_sheet', params: { count, face_fix: true } }])
      .then((r) => setEst(totalSeconds(r.items[0])))
      .catch(() => setEst(null))
  }, [open, count])

  const start = async () => {
    setError(null)
    setDone(0)
    setRunning({ stage: '', progress: 0 })
    try {
      const job = await api.characterSheet({ description: desc, photo_asset_id: photo || null, count,
        project_id: projectId ?? null })
      while (alive.current) {
        await new Promise((r) => setTimeout(r, 2000))
        const j = await api.job(job.id)
        if (!alive.current) return
        if (j.status === 'done') {
          setRunning(null)
          setDone(j.asset_ids.length)
          onDone(j.asset_ids)
          return
        }
        if (j.status === 'error' || j.status === 'cancelled') {
          setRunning(null)
          setError(j.error || t('Abgebrochen.', 'Cancelled.'))
          return
        }
        setRunning({ stage: j.stage, progress: j.progress })
      }
    } catch (e) {
      setRunning(null)
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  if (!open) {
    return (
      <div className="sheet-maker">
        <button type="button" className="btn small ghost" onClick={() => setOpen(true)}
          title={t('Nahaufnahme und vier Ansichten einer Figur als Referenz fürs Video; die kleinen Gesichter werden automatisch nachgerechnet.',
            'A close-up and four views of a character as a reference for the video; the small faces are recomputed automatically.')}>
          {t('＋ Charakterblatt erstellen', '＋ Create character sheet')}
        </button>
        {done > 0 && (
          <span className="muted small">{done === 1
            ? t(' Blatt fertig.', ' Sheet ready.')
            : t(` ${done} Blätter fertig: eins zur Auswahl anklicken.`, ` ${done} sheets ready: click one to choose it.`)}</span>
        )}
      </div>
    )
  }
  const ready = !!desc.trim() || !!photo
  return (
    <div className="sheet-maker sheet-form">
      <label className="st-field">
        <span>{t('Wer ist zu sehen? Alter, Herkunft, Haare, Kleidung (englisch wirkt am besten)',
          'Who is seen? Age, origin, hair, clothing')}</span>
        <textarea rows={3} value={desc} disabled={!!running} onChange={(e) => setDesc(e.target.value)}
          placeholder="a woman in her late twenties with pale northern European features, long straight copper-red hair, a knee-length red wool coat, black ankle boots" />
      </label>
      {photos && photos.length > 0 && (
        <label className="st-field">
          <span>{t('Gesicht aus einem Foto (optional)', 'Face from a photo (optional)')}</span>
          <select value={photo} disabled={!!running} onChange={(e) => setPhoto(e.target.value)}>
            <option value="">{t('— kein Foto —', '— no photo —')}</option>
            {photos.map((a) => (
              <option key={a.id} value={a.id}>{String(a.meta?.original_name || a.prompt || a.filename).slice(0, 60)}</option>
            ))}
          </select>
        </label>
      )}
      <div className="row-between">
        <select value={count} disabled={!!running} onChange={(e) => setCount(Number(e.target.value))}
          title={t('Wie viele Blätter zur Auswahl', 'How many sheets to choose from')}>
          {[1, 2, 3, 4].map((n) => (
            <option key={n} value={n}>{n === 1 ? t('1 Blatt', '1 sheet') : t(`${n} Blätter`, `${n} sheets`)}</option>
          ))}
        </select>
        <button type="button" className="btn small primary" disabled={!ready || !!running} onClick={start}>
          {running ? `${Math.round(running.progress * 100)} %` : `${t('Blatt erstellen', 'Create sheet')} ${fmtEta(est)}`}
        </button>
        <button type="button" className="btn small ghost" disabled={!!running} onClick={() => setOpen(false)}>
          {t('Zuklappen', 'Collapse')}
        </button>
      </div>
      {running?.stage && <p className="muted small">{running.stage}</p>}
      <p className="hint small">{t('Nahaufnahme und vier Ansichten (vorn, Dreiviertel, Profil, Rücken) mit FLUX 3 in 1920 × 1280. Danach rechnet NVAI-open die kleinen Gesichter mit der Nahaufnahme nach, damit die Augen sauber bleiben.',
        'A close-up and four views (front, three-quarter, profile, back) with FLUX 3 at 1920 × 1280. NVAI-open then recomputes the small faces from the close-up so the eyes stay clean.')}</p>
      {error && <p className="warn-text small">{error}</p>}
    </div>
  )
}
