// Charakterblatt erstellen (seit 1.8.5, Auftrag character_sheet; Nutzer: „beim generieren einen abschnitt mit character
// sheets fürs video erstellen … mit face korrekturen eingebaut und automatisiert“). Nahaufnahme und vier Ansichten
// einer Figur mit FLUX 3; die kleinen Gesichter rechnet der Server danach mit der Nahaufnahme nach. Zugeklappt nur ein
// Knopf; fertige Blätter meldet onDone (die Seite nimmt sie als Referenz oder zeigt sie zur Auswahl).
import { useEffect, useRef, useState } from 'react'
import { api, type Asset, type Job } from '../api'
import { estimateApi, totalSeconds } from '../flow/estimate'
import { fmtEta } from '../flow/time'
import { t } from '../i18n'

// Laufende Blätter je Ort (Szene bzw. Generieren). Bis 1.9.15 hörte die Verfolgung auf, sobald das Formular verschwand
// (andere Szene, „Bild“ statt „Video“, Seite neu geladen): Das fertige Blatt kam nie bei den Referenzen an, und der Knopf
// lud zu einem zweiten Lauf ein.
const KEY_RUNS = 'nvai-sheet-runs'

function runs(): Record<string, string> {
  try {
    const x: unknown = JSON.parse(localStorage.getItem(KEY_RUNS) ?? '{}')
    return x && typeof x === 'object' ? x as Record<string, string> : {}
  } catch {
    return {}
  }
}

function remember(owner: string, job: string | null) {
  try {
    const all = runs()
    if (job) all[owner] = job
    else delete all[owner]
    localStorage.setItem(KEY_RUNS, JSON.stringify(all))
  } catch {
    /* gesperrter Speicher: dann nur, solange das Formular da ist */
  }
}

/** Eingaben je Ort, bis die Seite neu lädt */
const drafts = new Map<string, { open: boolean; desc: string; photo: string; count: number }>()

export function CharacterSheetMaker({ owner, projectId, photos, onDone }: {
  /** Wofür das Blatt ist (Szene, Generieren): Dorthin kommt es auch, wenn das Formular inzwischen weg war */
  owner: string
  /** Studio-Projekt: die Blätter kommen in seinen Ordner */
  projectId?: string | null
  /** Fotos, aus denen das Gesicht kommen kann; ohne Liste kein Fotofeld */
  photos?: Asset[]
  onDone: (assetIds: string[]) => void
}) {
  const kept = drafts.get(owner)
  const [open, setOpen] = useState(kept?.open ?? false)
  const [desc, setDesc] = useState(kept?.desc ?? '')
  const [photo, setPhoto] = useState(kept?.photo ?? '')
  const [count, setCount] = useState(kept?.count ?? 2)
  const [running, setRunning] = useState<{ stage: string; progress: number } | null>(() => (runs()[owner] ? { stage: '', progress: 0 } : null))
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState(0)
  const [est, setEst] = useState<number | null>(null)
  const alive = useRef(true)
  const deliver = useRef(onDone)
  deliver.current = onDone
  useEffect(() => { drafts.set(owner, { open, desc, photo, count }) }, [owner, open, desc, photo, count])

  const follow = async (id: string) => {
    for (;;) {
      let j: Job | undefined
      try {
        j = await api.job(id)
      } catch (e) {
        if (!alive.current) return
        if (!(e instanceof TypeError)) { // TypeError: Server gerade nicht erreichbar, dann weiter warten
          remember(owner, null)
          setRunning(null)
          setError(e instanceof Error ? e.message : String(e))
          return
        }
      }
      if (!alive.current) return
      if (j?.status === 'done') {
        remember(owner, null)
        setRunning(null)
        setDone(j.asset_ids.length)
        setOpen(false) // die Meldung „Blatt fertig“ steht am zugeklappten Knopf
        deliver.current(j.asset_ids)
        return
      }
      if (j?.status === 'error' || j?.status === 'cancelled') {
        remember(owner, null)
        setRunning(null)
        setError(j.error || t('Abgebrochen.', 'Cancelled.'))
        return
      }
      if (j) setRunning({ stage: j.stage, progress: j.progress })
      await new Promise((r) => setTimeout(r, 2000))
    }
  }

  useEffect(() => {
    alive.current = true
    const id = runs()[owner]
    if (id) void follow(id)
    return () => { alive.current = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- nur beim Öffnen: owner wechselt nie an Ort und Stelle
  }, [])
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
      remember(owner, job.id)
      if (alive.current) await follow(job.id)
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
        {running && <span className="muted small">{Math.round(running.progress * 100)} %{running.stage ? ` · ${running.stage}` : ''}</span>}
        {!running && done > 0 && (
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
