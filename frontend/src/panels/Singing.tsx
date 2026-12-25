import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { api, type Asset, type Job, type SingingParams, type SingingState, type StudioProjectInfo } from '../api'
import { entryOf, MyVoiceOptions, useMyVoices } from '../components/myVoices'
import { NumSlider } from '../components/NumSlider'
import { ownRecording, VoiceRecorder, VoiceUpload } from '../components/VoiceRecorder'
import { sourceText, totalSeconds, useEstimates } from '../flow/estimate'
import { decimal, t } from '../i18n'

/** Gesang mit deiner Stimme (seit 1.11.0, server/nvai/singing.py): ein Lied wählen, eine Stimme aus „Meine Stimmen“ oder eine
 * Aufnahme, fertig gemischt zurück. Trennen, umwandeln und mischen laufen in einem Auftrag; Lautstärke und Raum lassen sich
 * danach ändern, ohne dass die Stimme neu rechnet (der Server behält die Zwischenstände). */

const AUDIO = /\.(wav|mp3|flac|ogg|m4a|aac|opus|wma|aiff?)$/i
const VIDEO = /\.(mp4|mov|mkv|webm|avi|m4v)$/i
type Pitch = NonNullable<SingingParams['pitch']>
const OPEN = ['queued', 'running']
const message = (e: unknown) => String((e as Error)?.message ?? e)
const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`
const nameOf = (a: Asset) => String(a.meta?.original_name || a.prompt || a.filename.split('/').pop()).slice(0, 70)
const secondsOf = (a?: Asset | null) => Number(a?.meta?.seconds ?? a?.meta?.duration_s ?? 0) || 0
/** Lied: Musik und Hochgeladenes mit Ton, auch ein Video; keine Sprecherstimmen und Aufnahmen */
const isSong = (a: Asset) => (a.kind === 'audio' || AUDIO.test(a.filename) || VIDEO.test(a.filename)) && !a.meta?.speech && !a.meta?.recorded
  && !(a.meta?.singing as { part?: string } | undefined)?.part

/** Angefangene Aufträge überstehen Neuladen der Seite: Der letzte steht hier, bis ein neuer beginnt */
const LAST = 'nvai-singing-job'
const recall = () => { try { return localStorage.getItem(LAST) } catch { return null } }
const remember = (id: string) => { try { localStorage.setItem(LAST, id) } catch { /* privates Fenster */ } }

/** Vorher und nachher an derselben Stelle: Beide laufen mit, zu hören ist eine */
function Compare({ before, after, offset }: { before: Asset | null; after: Asset; offset: number }) {
  const a = useRef<HTMLAudioElement>(null)
  const b = useRef<HTMLAudioElement>(null)
  const [now, setNow] = useState<'after' | 'before'>('after')
  const swap = (to: 'after' | 'before') => {
    if (to === now) return
    const from = to === 'before' ? b.current : a.current
    const next = to === 'before' ? a.current : b.current
    if (from && next) {
      const shift = to === 'before' ? offset : -offset
      next.currentTime = Math.max(0, from.currentTime + shift)
      if (!from.paused) { from.pause(); void next.play().catch(() => {}) }
    }
    setNow(to)
  }
  useEffect(() => { setNow('after') }, [after.id])
  return (
    <div className="sing-compare">
      {before && (
        <div className="flow-seg" role="group" aria-label={t('Hörvergleich', 'Listening comparison')}>
          {(['after', 'before'] as const).map((k) => (
            <button key={k} type="button" aria-pressed={now === k} onClick={() => swap(k)}>
              {k === 'after' ? t('Neu, mit deiner Stimme', 'New, with your voice') : t('Original', 'Original')}
            </button>
          ))}
        </div>
      )}
      {/* preload none beim Original: sechs Verbindungen je Server sind schnell belegt */}
      <audio ref={b} src={after.url} controls preload="metadata" hidden={now !== 'after'} />
      {before && <audio ref={a} src={before.url} controls preload="none" hidden={now !== 'before'} />}
    </div>
  )
}

interface Props {
  modeBar: ReactNode
  splitter: ReactNode
  projects: StudioProjectInfo[]
  projectId: string
  onChooseProject: (id: string) => void
  /** Der Reiter ist zu sehen; versteckt bleibt sein Stand erhalten */
  visible: boolean
  /** diesen Auftrag zeigen (Auftragsleiste, „Zeigen“) */
  focusJob: { id: string; n: number } | null
}

export function SingingWorkspace({ modeBar, splitter, projects, projectId, onChooseProject, visible, focusJob }: Props) {
  const [songs, setSongs] = useState<Asset[]>([])
  const [extra, setExtra] = useState<Asset[]>([])  // Aufnahmen, die nicht unter „Meine Stimmen“ stehen
  const [songId, setSongId] = useState('')
  const [length, setLength] = useState(0)
  const [part, setPart] = useState(false)
  const [from, setFrom] = useState(0)
  const [to, setTo] = useState(30)
  const [only, setOnly] = useState(false)
  const [voice, setVoice] = useState('')
  const [pitch, setPitch] = useState<Pitch>('original')
  const [fast, setFast] = useState(false)
  const [level, setLevel] = useState(0)
  const [room, setRoom] = useState(1)
  const [stems, setStems] = useState(false)
  const [state, setState] = useState<SingingState | null>(null)
  const [setup, setSetup] = useState<Job[]>([])
  const [job, setJob] = useState<Job | null>(null)
  const [made, setMade] = useState<Asset[]>([])
  const [error, setError] = useState('')
  const [sending, setSending] = useState(false)
  const file = useRef<HTMLInputElement>(null)
  const mine = useMyVoices()

  const song = songs.find((a) => a.id === songId) ?? null
  const own = [...mine, ...extra].find((a) => a.id === voice) ?? null
  const folder = projects.find((x) => x.id === projectId)?.folder ?? undefined

  const keep = useRef<string[]>([])
  keep.current = [songId, String((made[0]?.meta?.singing as { song_asset_id?: string } | undefined)?.song_asset_id ?? '')].filter(Boolean)
  const load = useCallback(() => {
    Promise.all([api.assetPage({ media: 'audio', limit: 80, offset: 0 }), api.assetPage({ media: 'video', limit: 30, offset: 0 })])
      .then(([sound, video]) => {
        const page = [...sound, ...video].filter(isSong).sort((a, b) => (b.created_at ?? 0) - (a.created_at ?? 0))
        setSongs((cur) => [...page, ...cur.filter((a) => keep.current.includes(a.id) && !page.some((x) => x.id === a.id))])
      }).catch(() => {})
    api.singing().then((s) => {
      setState(s)
      if (s.jobs.length) setSetup(s.jobs)  // nach dem Neuladen der Seite laufen sie weiter
    }).catch(() => {})
  }, [])
  useEffect(() => { if (visible) load() }, [visible, load])
  // Die erste eigene Stimme steht gleich da; ist die gewählte gelöscht, wieder die erste
  const known = useRef('')
  useEffect(() => {
    if (own) known.current = own.id
    else if (!voice || known.current === voice) setVoice(mine[0]?.id ?? '')
  }, [mine, voice, own])

  // Laufendes verfolgen: Laden der Modelle und das Lied; auch nach dem Neuladen der Seite
  useEffect(() => {
    const last = focusJob?.id ?? recall()
    if (!last) return
    let gone = false
    api.job(last).then(async (j) => {
      const out = j.status === 'done' ? await api.jobAssets(j.id).catch(() => []) : []
      if (gone || (j.status === 'cancelled' && !focusJob)) return
      setJob(j)
      setMade(out)
    }).catch(() => {})
    return () => { gone = true }
  }, [focusJob?.n])  // eslint-disable-line react-hooks/exhaustive-deps -- nur beim Öffnen und bei einem neuen Klick
  const watching = [...setup, ...(job ? [job] : [])].filter((j) => OPEN.includes(j.status)).map((j) => j.id).join(',')
  useEffect(() => {
    if (!watching) return
    let gone = false
    const tick = async () => {
      for (const id of watching.split(',')) {
        const j = await api.job(id).catch(() => null)
        if (gone || !j) continue
        setSetup((list) => list.map((x) => (x.id === id ? j : x)))
        setJob((x) => (x?.id === id ? j : x))
        if (j.status === 'done' && j.kind === 'singing') setMade(await api.jobAssets(id).catch(() => []))
        if (!OPEN.includes(j.status)) load()
      }
    }
    const h = window.setInterval(() => void tick(), 1500)
    return () => { gone = true; window.clearInterval(h) }
  }, [watching, load])

  const total = secondsOf(song) || length
  const cut = part && total > 0
  const start = cut ? Math.min(from, Math.max(0, total - 3)) : 0
  const end = cut ? Math.max(start + 3, Math.min(to, total)) : null
  const tooLong = !cut && total > (state?.max_seconds ?? 600)
  const params: SingingParams | null = song && voice ? {
    song_asset_id: song.id, voice_asset_id: voice, start_s: start, end_s: end, vocals_only: only, pitch, quality: fast ? 'fast' : 'best',
    voice_db: level, room, stems, project_id: projectId || null,
  } : null
  // Stimme und Tonlage gehören dazu: Was schon gerechnet ist, zählt nicht noch einmal
  const items = useMemo(() => (song && total ? [{ kind: 'singing', params: {
    song_asset_id: song.id, song_s: total, start_s: start, end_s: end, vocals_only: only, quality: fast ? 'fast' : 'best', voice_asset_id: voice, pitch } }] : null),
  [song, total, start, end, only, fast, voice, pitch])
  const estimate = useEstimates(visible ? items : null, JSON.stringify([items, job?.id, job?.status]))?.[0]
  const wait = totalSeconds(estimate)

  const missing = !!state && !state.ready
  const loading = setup.filter((j) => OPEN.includes(j.status))
  const running = !!job && OPEN.includes(job.status)
  const mix = made.find((a) => !(a.meta?.singing as { part?: string } | undefined)?.part) ?? null
  const info = mix?.meta?.singing as { shift?: number; song_asset_id?: string; start_s?: number; vocals_only?: boolean; song?: string; voice?: string } | undefined
  // Das Original steht vielleicht nicht mehr in der Liste (älterer Auftrag)
  const originalId = info?.song_asset_id ?? ''
  useEffect(() => {
    if (!originalId || songs.some((a) => a.id === originalId)) return
    api.asset(originalId).then((a) => setSongs((list) => (list.some((x) => x.id === a.id) ? list : [...list, a]))).catch(() => {})
  }, [originalId])  // eslint-disable-line react-hooks/exhaustive-deps -- einmal je Ergebnis
  const original = songs.find((a) => a.id === originalId) ?? null

  const upload = async (f: File) => {
    setError('')
    try {
      const a = await api.upload(f, folder)
      setSongs((list) => [a, ...list.filter((x) => x.id !== a.id)])
      setSongId(a.id)
      setLength(0)
    } catch (e) { setError(message(e)) }
  }
  const run = async () => {
    if (!params || sending) return
    setError('')
    setSending(true)
    try {
      const j = await api.generateSinging(params)
      remember(j.id)
      setMade([])
      setJob(j)
    } catch (e) { setError(message(e)) } finally { setSending(false) }
  }
  const fetchAll = async () => {
    setError('')
    try { setSetup(await api.singingSetup()) } catch (e) { setError(message(e)) }
  }

  const bar = (j: Job) => (
    <div key={j.id} className="sing-progress">
      <div className="progress"><div className="bar" style={{ width: `${Math.round(j.progress * 100)}%` }} /></div>
      <span className="muted small">{j.stage || t('wartet …', 'waiting …')} · {Math.round(j.progress * 100)} %</span>
    </div>
  )

  const left = (
    <section className="panel controls sing-controls">
      {modeBar}
      <input ref={file} type="file" accept="audio/*,video/*" hidden onChange={(e) => {
        const f = e.target.files?.[0]
        e.target.value = ''
        if (f) void upload(f)
      }} />
      <p className="muted small">
        {t('Ein Lied, gesungen mit deiner Stimme: Melodie, Text und Begleitung bleiben, nur die Stimme wechselt. Eine kurze gesprochene Aufnahme reicht.',
          'A song, sung with your voice: melody, lyrics and backing stay, only the voice changes. A short spoken recording is enough.')}
      </p>

      {missing && (
        <div className="notice sing-need">
          <strong>{t('Einmal laden, dann läuft es ohne Internet', 'Download once, then it runs without internet')}</strong>
          <span className="small">
            {t('SoulX-Singer singt mit deiner Stimme, Mel-Band RoFormer trennt vorher Gesang und Begleitung.',
              'SoulX-Singer sings with your voice, Mel-Band RoFormer separates vocals and backing first.')}
          </span>
          {loading.length > 0 ? loading.map(bar) : (
            <button type="button" className="btn small primary" onClick={() => void fetchAll()}>
              {state?.missing_gb ? t(`Laden (${decimal(state.missing_gb)} GB)`, `Download (${state.missing_gb} GB)`) : t('Einrichten', 'Set up')}
            </button>
          )}
          {setup.filter((j) => j.status === 'error').map((j) => <span key={j.id} className="warn-text small">{j.error}</span>)}
        </div>
      )}

      <h3>1. {t('Lied', 'Song')}</h3>
      <div className="row-between">
        <select value={songId} onChange={(e) => { setSongId(e.target.value); setLength(0) }}>
          <option value="">{t('— wählen —', '— choose —')}</option>
          {songs.map((a) => <option key={a.id} value={a.id}>{nameOf(a)}{secondsOf(a) ? ` (${clock(secondsOf(a))})` : ''}</option>)}
        </select>
        <button type="button" className="btn small" onClick={() => file.current?.click()}>⭱ {t('Hochladen …', 'Upload …')}</button>
      </div>
      {song && <audio key={song.id} src={song.url} controls preload="metadata" onLoadedMetadata={(e) => {
        const d = e.currentTarget.duration
        if (Number.isFinite(d)) { setLength(d); if (d < 30) setTo(Math.round(d)) }
      }} />}
      <label className="st-check"><input type="checkbox" checked={part} disabled={!total} onChange={(e) => setPart(e.target.checked)} />
        <span>{t('Nur ein Abschnitt (gut zum Ausprobieren)', 'Only a section (good for a first try)')}</span></label>
      {cut && (
        <>
          <NumSlider label={t('Anfang', 'Begins at')} value={start} min={0} max={Math.max(0, Math.floor(total - 3))} step={0.5} reset={0} unit=" s" onChange={setFrom} />
          <NumSlider label={t('Ende', 'Ends at')} value={end ?? total} min={Math.min(start + 3, total)} max={Math.ceil(total)} step={0.5} unit=" s" onChange={setTo} />
        </>
      )}
      {tooLong && <p className="warn-text small">{t('Höchstens 10 Minuten je Auftrag: bitte einen Abschnitt wählen.', 'At most 10 minutes per job: please choose a section.')}</p>}
      <label className="st-check"><input type="checkbox" checked={only} onChange={(e) => setOnly(e.target.checked)} />
        <span>{t('Die Datei ist schon reiner Gesang, ohne Musik', 'The file is vocals only, without music')}</span></label>
      <p className="muted small">{t('Am besten mit einer führenden Stimme; Chöre und zweite Stimmen werden unsauber.', 'Works best with one lead voice; choirs and second voices come out unclean.')}</p>

      <h3>2. {t('Wer singt', 'Who sings')}</h3>
      <select value={voice ? `voice:${voice}` : ''} onChange={(e) => setVoice(e.target.value.replace(/^voice:/, ''))}>
        <option value="">{t('— wählen oder unten aufnehmen —', '— choose or record below —')}</option>
        <MyVoiceOptions list={mine.map(entryOf)} />
        {extra.length > 0 && (
          <optgroup label={t('Andere Aufnahmen', 'Other recordings')}>
            {extra.map((a) => <option key={a.id} value={`voice:${a.id}`}>{nameOf(a)}</option>)}
          </optgroup>
        )}
      </select>
      {own && !ownRecording(own)
        ? <audio key={own.id} src={own.url} controls preload="metadata" />
        : <VoiceRecorder current={own ? ownRecording(own) : null} onGone={() => setVoice('')} onAsset={(a) => setVoice(String(a.meta?.voice_id ?? a.id))} />}
      <VoiceUpload folder={folder} onAsset={(a) => { setExtra((list) => [a, ...list]); setVoice(a.id) }} />
      <p className="muted small">{t('Nimm nur deine eigene Stimme oder die von jemandem, der zugestimmt hat.', 'Use only your own voice or that of somebody who agreed to it.')}</p>

      <h3>3. {t('Tonlage', 'Voice pitch')}</h3>
      <div className="flow-seg sing-seg" role="group">
        {([['original', t('Wie im Lied', 'As in the song')], ['octave_down', t('Oktave tiefer', 'Octave lower')], ['octave_up', t('Oktave höher', 'Octave higher')],
          ['auto', t('Automatisch', 'Automatic')]] as [Pitch, string][]).map(([id, label]) => (
          <button key={id} type="button" aria-pressed={pitch === id} onClick={() => setPitch(id)}>{label}</button>
        ))}
      </div>
      <p className="muted small">{t('Liegt das Lied weit weg von deiner Stimme, eine Oktave tiefer oder höher probieren; „Automatisch“ sucht die nächste.',
        'If the song is far from your voice, try an octave lower or higher; “Automatic” picks the closest one.')}</p>

      <h3>4. {t('Mischung', 'Mix')}</h3>
      {!only && (
        <>
          <NumSlider label={t('Stimme lauter oder leiser', 'Voice louder or quieter')} value={level} min={-9} max={9} step={0.5} reset={0} unit=" dB" signed onChange={setLevel} />
          <NumSlider label={t('Raum und Echo auf der Stimme', 'Room and echo on the voice')} value={room} min={0} max={2} step={0.05} reset={1} factor={100} unit=" %" onChange={setRoom} />
          <label className="st-check"><input type="checkbox" checked={stems} onChange={(e) => setStems(e.target.checked)} />
            <span>{t('Stimme und Begleitung zusätzlich einzeln ablegen', 'Also store voice and backing separately')}</span></label>
        </>
      )}
      <label className="st-check"><input type="checkbox" checked={fast} onChange={(e) => setFast(e.target.checked)} />
        <span>{t('Schnell anhören: nur ein Durchgang statt sechs', 'Quick listen: one pass instead of six')}</span></label>
      <p className="muted small">{t('Aus sechs Durchgängen nimmt NVAI-open je Zeile den saubersten. Lautstärke und Raum änderst du danach in Sekunden, dafür rechnet die Stimme nicht neu.',
        'From six passes NVAI-open takes the cleanest one for every line. Loudness and room can be changed afterwards within seconds; the voice is not rendered again.')}</p>

      <h3>5. {t('Projekt (wahlweise)', 'Project (optional)')}</h3>
      <select value={projectId} onChange={(e) => onChooseProject(e.target.value)}>
        <option value="">{t('— kein Projekt: in den Verlauf —', '— no project: into the history —')}</option>
        {projects.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
      </select>

      <div className="gen-submit">
        {error && <p className="warn-text small">{error}</p>}
        <button type="button" className="btn primary" disabled={!params || missing || running || sending || tooLong} onClick={() => void run()} title={sourceText(estimate)}>
          ♫ {sending ? t('startet …', 'starting …') : t('Singen lassen', 'Sing it')}{wait && !sending ? ` · ${wait < 90 ? `≈ ${Math.round(wait)} s` : `≈ ${decimal((wait / 60).toFixed(1))} min`}` : ''}
        </button>
      </div>
    </section>
  )

  const right = (
    <section className="panel sing-result">
      <h3>{t('Ergebnis', 'Result')}</h3>
      {!job && !mix && (
        <div className="empty">
          {t('Links ein Lied und deine Stimme wählen, dann „Singen lassen“. Zum Ausprobieren reicht ein Abschnitt von 30 Sekunden.',
            'Choose a song and your voice on the left, then “Sing it”. For a first try a section of 30 seconds is enough.')}
        </div>
      )}
      {running && job && (
        <>
          {bar(job)}
          <button type="button" className="btn small" onClick={() => void api.cancelJob(job.id).catch((e) => setError(message(e)))}>{t('Abbrechen', 'Cancel')}</button>
        </>
      )}
      {job?.status === 'error' && <p className="warn-text">{job.error}</p>}
      {job?.status === 'cancelled' && <p className="muted">{t('Abgebrochen. Beim nächsten Start geht es beim letzten fertigen Durchgang weiter.', 'Cancelled. The next start goes on after the last finished pass.')}</p>}
      {mix && (
        <>
          <strong className="sing-title">{info?.song} · {info?.voice}</strong>
          <Compare before={original} after={mix} offset={info?.start_s ?? 0} />
          <p className="muted small">
            {info?.shift ? (info.shift < 0 ? t('Eine Oktave tiefer als im Original.', 'One octave lower than the original.') : t('Eine Oktave höher als im Original.', 'One octave higher than the original.'))
              : t('In der Tonlage des Originals.', 'In the pitch of the original.')}{' '}
            {t('Klingt eine Zeile merkwürdig, hilft oft eine andere Tonlage oder ein Lied mit klarer Einzelstimme.', 'If a line sounds odd, another pitch or a song with a clear single voice often helps.')}
          </p>
          <div className="sing-actions">
            <a className="btn" href={mix.url} download={String(mix.meta?.original_name ?? '') || true}>{t('Herunterladen', 'Download')}</a>
            {made.filter((a) => a.id !== mix.id).map((a) => (
              <a key={a.id} className="btn small" href={a.url} download={String(a.meta?.original_name ?? '') || true}>
                {(a.meta?.singing as { part?: string }).part === 'voice' ? t('Nur die neue Stimme', 'New voice only') : t('Nur die Begleitung', 'Backing only')}
              </a>
            ))}
          </div>
          <p className="muted small">
            {t('Das Lied liegt im Verlauf oder im Projektordner und lässt sich im Studio auf eine Tonspur ziehen, auch als Song für ein Musikvideo. Veröffentlichen darfst du es nur mit den Rechten am Lied; kennzeichne es als mit KI erzeugt.',
              'The song is in the history or the project folder and can be dragged onto a sound track in the Studio, also as the song of a music video. You may only publish it with the rights to the song; label it as made with AI.')}
          </p>
        </>
      )}
    </section>
  )

  return <>{left}{splitter}{right}</>
}
