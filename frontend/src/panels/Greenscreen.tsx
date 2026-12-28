import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { api, type Asset, type GreenscreenParams, type Job, type ModelInfo, type StudioProjectInfo } from '../api'
import { decimal, t } from '../i18n'
import { LicenseBadge } from '../components/LicenseBadge'
import { NumSlider } from '../components/NumSlider'
import { VideoStill } from '../components/VideoStill'

/** Startbild aus Greenscreen (seit 1.9.3; ein Tester filmt Schauspieler vor Grün, hat eine Radeon mit 16 GB): Aufnahme
 * (Bild oder ein Bild aus einem Video) freistellen, auf einen Hintergrund setzen, Licht angleichen. Nur CPU, am Gesicht
 * rechnet keine KI. Das Ergebnis ist ein Startbild (etwa für LTX-2.5 mit dem Originalton) oder das ganze Video
 * freigestellt. Der Hintergrund kommt aus dem Verlauf, wird hier erzeugt (aktives Bildmodell) oder ist eine Farbe. */

const FORMATS = [
  { id: 'portrait', w: 1088, h: 1920, de: 'Hochkant 1088 × 1920 (1080p)', en: 'Portrait 1088 × 1920 (1080p)' },
  { id: 'landscape', w: 1920, h: 1088, de: 'Quer 1920 × 1088 (1080p)', en: 'Landscape 1920 × 1088 (1080p)' },
  { id: 'portrait720', w: 704, h: 1280, de: 'Hochkant 704 × 1280 (720p, auch Radeon)', en: 'Portrait 704 × 1280 (720p, also Radeon)' },
  { id: 'landscape720', w: 1280, h: 704, de: 'Quer 1280 × 704 (720p, auch Radeon)', en: 'Landscape 1280 × 704 (720p, also Radeon)' },
] as const
type FormatId = typeof FORMATS[number]['id']
type BgMode = 'prompt' | 'asset' | 'color'

const isVideo = (a?: Asset | null) => !!a && (a.kind === 'video' || /\.(mp4|mov|mkv|webm|avi|m4v|mxf)$/i.test(a.filename))
const isImage = (a?: Asset | null) => !!a && (a.kind === 'image' || /\.(png|jpe?g|webp|bmp|tiff?)$/i.test(a.filename))
const sleep = (ms: number) => new Promise((r) => window.setTimeout(r, ms))

/** Format des Bildmodells mit dem nächsten Seitenverhältnis (der Hintergrund wird danach passend beschnitten). Passt keins und rechnet
 *  das Modell auch so groß (FLUX 3 nennt kein 16:9, nimmt aber jedes Vielfache von 16), dann genau das gewählte Format. */
function bestSize(m: ModelInfo | undefined, w: number, h: number): { w: number; h: number } {
  const sizes = m?.features?.sizes ?? []
  if (!sizes.length) return { w: Math.round(w / 16) * 16, h: Math.round(h / 16) * 16 }
  const want = Math.log(w / h)
  const off = (s: { w: number; h: number }) => Math.abs(Math.log(s.w / s.h) - want)
  const best = [...sizes].sort((a, b) => off(a) - off(b) || b.w * b.h - a.w * a.h)[0]
  const largest = Math.max(...sizes.map((s) => s.w * s.h))
  return off(best) > 0.08 && largest >= 0.9 * w * h ? { w: Math.round(w / 16) * 16, h: Math.round(h / 16) * 16 } : best
}

async function waitJob(id: string, onUpdate: (j: Job) => void): Promise<Job> {
  for (;;) {
    const j = await api.job(id)
    onUpdate(j)
    if (j.status === 'done' || j.status === 'error' || j.status === 'cancelled') return j
    await sleep(1500)
  }
}

function Thumbs({ items, selected, onPick, empty }: { items: Asset[]; selected: string; onPick: (a: Asset) => void; empty: string }) {
  if (!items.length) return <p className="muted small">{empty}</p>
  return (
    <div className="gs-thumbs">
      {items.map((a) => (
        <button key={a.id} type="button" className={`gs-thumb${a.id === selected ? ' active' : ''}`} onClick={() => onPick(a)}
          title={a.prompt || a.filename}>
          {isVideo(a) ? <VideoStill url={a.url} /> : <img src={a.thumb_url || a.url} alt="" loading="lazy" />}
          {isVideo(a) && <span className="gs-badge">▶</span>}
        </button>
      ))}
    </div>
  )
}

/** Anteil als Prozent, die Vorschau folgt schon beim Ziehen */
function Slider(props: { label: string; value: number; min: number; max: number; step: number; reset: number; onChange: (v: number) => void }) {
  return <NumSlider {...props} live factor={100} unit=" %" />
}

interface Props {
  modeBar: ReactNode
  splitter: ReactNode
  models: ModelInfo[]
  activeImageModel?: string
  projects: StudioProjectInfo[]
  projectId: string
  onChooseProject: (id: string) => void
  /** soundId: die Aufnahme, deren Ton das Video vorgibt (Lippen zum Originalton) */
  onUseAsStart: (a: Asset, soundId?: string) => void
  /** Der Reiter ist zu sehen; versteckt bleibt sein Stand erhalten (seit 1.9.16) */
  visible: boolean
}

export function GreenscreenWorkspace({ modeBar, splitter, models, activeImageModel, projects, projectId, onChooseProject, onUseAsStart,
  visible }: Props) {
  const [assets, setAssets] = useState<Asset[]>([])
  const [sourceId, setSourceId] = useState('')
  const [timeS, setTimeS] = useState(0)
  const [bgMode, setBgMode] = useState<BgMode>('prompt')
  const [bgId, setBgId] = useState('')
  const [bgPrompt, setBgPrompt] = useState('')
  const [bgColor, setBgColor] = useState('#202226')
  const imageModels = useMemo(() => models.filter((m) => m.kind === 'image' && m.runnable), [models])
  const [bgModel, setBgModel] = useState('')
  const [bgJob, setBgJob] = useState<Job | null>(null)
  const [format, setFormat] = useState<FormatId>('portrait')
  const [tolerance, setTolerance] = useState(0.5)
  const [softness, setSoftness] = useState(0.5)
  const [spill, setSpill] = useState(0.6)
  const [choke, setChoke] = useState(0.2)
  const [clean, setClean] = useState(true)
  const [keyColor, setKeyColor] = useState('auto')
  const [scale, setScale] = useState(1)
  const [px, setPx] = useState(0)
  const [py, setPy] = useState(0)
  const [light, setLight] = useState(0.5)
  const [view, setView] = useState<'composite' | 'matte'>('composite')
  const [preview, setPreview] = useState<string | null>(null)
  const [previewBusy, setPreviewBusy] = useState(false)
  const [previewErr, setPreviewErr] = useState<string | null>(null)
  const [job, setJob] = useState<Job | null>(null)
  const [result, setResult] = useState<Asset | null>(null)
  const [error, setError] = useState<string | null>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const bgFileRef = useRef<HTMLInputElement>(null)

  const load = () => {
    Promise.all([
      api.assetPage({ media: 'image', limit: 40, offset: 0 }),
      api.assetPage({ media: 'video', limit: 30, offset: 0 }),
    ]).then(([img, vid]) => {
      const page = [...img, ...vid].sort((a, b) => (b.created_at ?? 0) - (a.created_at ?? 0))
      // Gewähltes bleibt in der Liste, auch wenn es nicht mehr unter den neuesten steht
      setAssets((cur) => [...page, ...cur.filter((a) => inUse.current.includes(a.id) && !page.some((x) => x.id === a.id))])
    }).catch(() => {})
  }
  const inUse = useRef<string[]>([])
  inUse.current = [sourceId, bgId, result?.id ?? ''].filter(Boolean)
  useEffect(() => { if (visible) load() }, [visible])
  useEffect(() => {
    if (bgModel || !imageModels.length) return
    setBgModel(imageModels.find((m) => m.id === activeImageModel)?.id ?? imageModels.find((m) => m.recommended)?.id ?? imageModels[0].id)
  }, [imageModels, activeImageModel, bgModel])

  const source = assets.find((a) => a.id === sourceId) ?? null
  const fmt = FORMATS.find((f) => f.id === format)!
  const params: GreenscreenParams | null = source ? {
    source_asset_id: source.id,
    time_s: isVideo(source) ? timeS : 0,
    background_asset_id: bgMode === 'color' ? null : bgId || null,
    color: bgColor,
    width: fmt.w,
    height: fmt.h,
    key: { color: keyColor, tolerance, softness, spill, choke, clean },
    place: { scale, x: px, y: py },
    light,
    project_id: projectId || null,
  } : null
  const paramsKey = JSON.stringify(params)

  // Vorschau: kurz nach der letzten Änderung, überholte Anfragen abgebrochen (die Antwort wird immer gelesen)
  useEffect(() => {
    if (!params) { setPreview(null); return }
    if (!visible) return
    const ctrl = new AbortController()
    const h = window.setTimeout(() => {
      setPreviewBusy(true)
      api.greenscreenPreview(params, view, ctrl.signal).then((blob) => {
        setPreviewErr(null)
        setPreview((old) => { if (old) URL.revokeObjectURL(old); return URL.createObjectURL(blob) })
      }).catch((e) => {
        if (!ctrl.signal.aborted) setPreviewErr(String((e as Error).message ?? e))
      }).finally(() => { if (!ctrl.signal.aborted) setPreviewBusy(false) })
    }, 450)
    return () => { window.clearTimeout(h); ctrl.abort() }
  }, [paramsKey, view, visible]) // eslint-disable-line react-hooks/exhaustive-deps -- paramsKey fasst params zusammen
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview) }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const pickSource = (a: Asset) => {
    setSourceId(a.id)
    setTimeS(0)
    setResult(null)
    const w = Number(a.meta?.width ?? 0), h = Number(a.meta?.height ?? 0)
    if (w && h) setFormat(h > w ? 'portrait' : 'landscape')
  }
  const upload = async (file: File, asBackground: boolean) => {
    setError(null)
    try {
      const folder = projects.find((x) => x.id === projectId)?.folder ?? undefined
      const a = await api.upload(file, folder || undefined)
      setAssets((list) => [a, ...list.filter((x) => x.id !== a.id)])
      if (asBackground) { setBgMode('asset'); setBgId(a.id) } else pickSource(a)
    } catch (e) {
      setError(String((e as Error).message ?? e))
    }
  }

  const genBackground = async () => {
    if (!bgPrompt.trim() || !bgModel) return
    const before = bgId
    setError(null)
    try {
      const m = imageModels.find((x) => x.id === bgModel)
      const size = bestSize(m, fmt.w, fmt.h)
      const j = await api.generateImage({
        prompt: `${bgPrompt.trim().replace(/\.?$/, '.')} The place is empty, seen at eye level.`,
        model_id: bgModel, width: size.w, height: size.h, batch_size: 2, project_id: projectId || null,
      })
      setBgJob(j)
      const done = await waitJob(j.id, setBgJob)
      if (done.status !== 'done') { setError(done.error || t('Hintergrund nicht erzeugt.', 'Background not generated.')); return }
      const made = await api.jobAssets(j.id)
      setAssets((list) => [...made, ...list.filter((x) => !made.some((y) => y.id === x.id))])
      if (made[0]) setBgId((cur) => (cur === before ? made[0].id : cur))  // inzwischen selbst gewählt: bleibt
    } catch (e) {
      setError(String((e as Error).message ?? e))
    }
  }

  // Das Ergebnis liegt unter der Vorschau: von selbst ins Bild holen
  const resultRef = useRef<HTMLDivElement>(null)
  useEffect(() => { if (result) resultRef.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }) }, [result])

  const run = async (output: 'image' | 'video') => {
    if (!params) return
    setError(null)
    setResult(null)
    try {
      const j = await api.greenscreen({ ...params, output })
      setJob(j)
      const done = await waitJob(j.id, setJob)
      if (done.status !== 'done') { setError(done.error || t('Abgebrochen.', 'Cancelled.')); return }
      const made = await api.jobAssets(j.id)
      setResult(made[0] ?? null)
      if (made[0]) setAssets((list) => [made[0], ...list])
    } catch (e) {
      setError(String((e as Error).message ?? e))
    }
  }

  // H3 Ripple (seit 1.9.4): die Montage dieses Bildes überträgt MiniMax H3 auf den ganzen Clip
  const RIPPLE_NEEDS: [string, string, string][] = [
    ['minimax-h3-fl2va-int8', 'MiniMax H3 (FL2VA)', 'MiniMax H3 (FL2VA)'],
    ['minimax-h3-pika-flex-fl2va-v1', 'Pika-H3-Flex-LoRA', 'Pika H3 Flex LoRA'],
    ['minimax-h3-ripple-v1', 'Ripple-LoRA', 'Ripple LoRA'],
  ]
  const rippleMissing = RIPPLE_NEEDS.filter(([id]) => !models.some((m) => m.id === id && m.installed))
  const [rippleLen, setRippleLen] = useState(5)
  const [rippleJob, setRippleJob] = useState<Job | null>(null)
  const runRipple = async () => {
    if (!params || !source) return
    setError(null)
    setResult(null)
    try {
      // 1. Montage dieses Bildes in der Größe der Aufnahme (passt genau auf das Bild im Clip)
      const m = await api.greenscreen({ ...params, width: 0, height: 0, output: 'image' })
      setRippleJob(m)
      const md = await waitJob(m.id, setRippleJob)
      if (md.status !== 'done') { setError(md.error || t('Montage nicht erzeugt.', 'Composite not created.')); return }
      const anchor = (await api.jobAssets(m.id))[0]
      if (!anchor) return
      // 2. H3 überträgt sie auf das Fenster um dieses Bild
      const r = await api.ripple({ source_asset_id: source.id, anchors: [{ asset_id: anchor.id, time_s: timeS }],
        duration_s: rippleLen, megapixels: 1, project_id: projectId || null })
      setRippleJob(r)
      const rd = await waitJob(r.id, setRippleJob)
      if (rd.status !== 'done') { setError(rd.error || t('Abgebrochen.', 'Cancelled.')); return }
      const made = await api.jobAssets(r.id)
      setResult(made[0] ?? null)
      if (made[0]) setAssets((list) => [made[0], anchor, ...list])
    } catch (e) {
      setError(String((e as Error).message ?? e))
    }
  }
  const rippleRunning = rippleJob && (rippleJob.status === 'queued' || rippleJob.status === 'running')

  const running = job && (job.status === 'queued' || job.status === 'running')
  const bgRunning = bgJob && (bgJob.status === 'queued' || bgJob.status === 'running')
  const bgList = assets.filter((a) => a.id !== sourceId && (isImage(a) || isVideo(a)))

  const left = (
    <section className="panel controls gs-controls">
      {modeBar}
      <input ref={fileRef} type="file" accept="image/*,video/*" style={{ display: 'none' }}
        onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) void upload(f, false) }} />
      <input ref={bgFileRef} type="file" accept="image/*,video/*" style={{ display: 'none' }}
        onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) void upload(f, true) }} />
      <p className="muted small">
        {t('Personen vor Grün (oder Blau) freistellen und in eine Szene setzen. Am Gesicht rechnet keine KI, die Person bleibt die echte. Ergebnis: ein Startbild, etwa für LTX-2.5 mit dem Originalton als Ton, oder das ganze Video freigestellt. Läuft ohne Grafikkarte.',
          'Key people shot in front of green (or blue) and put them into a scene. No AI touches the face; the person stays the real one. Result: a start image, for example for LTX-2.5 with the original recording as its sound, or the whole video keyed. Runs without the graphics card.')}
      </p>

      <h3>1. {t('Aufnahme vor dem Greenscreen', 'Recording in front of the green screen')}</h3>
      <div className="row-between">
        <span className="muted small">{t('Bild oder Video aus dem Verlauf', 'Image or video from the history')}</span>
        <button type="button" className="btn small" onClick={() => fileRef.current?.click()}>⭱ {t('Hochladen …', 'Upload …')}</button>
      </div>
      <Thumbs items={assets.filter((a) => isImage(a) || isVideo(a))} selected={sourceId} onPick={pickSource}
        empty={t('Noch nichts im Verlauf: Aufnahme hochladen.', 'Nothing in the history yet: upload a recording.')} />
      {source && isVideo(source) && (
        <div className="gs-video">
          <video src={source.url} controls muted preload="metadata"
            onSeeked={(e) => setTimeS(e.currentTarget.currentTime)} onPause={(e) => setTimeS(e.currentTarget.currentTime)} />
          <span className="muted small">
            {t(`Video dort anhalten, wo das Startbild sein soll: ${decimal(timeS.toFixed(2))} s.`, `Pause the video where the start image should be: ${decimal(timeS.toFixed(2))} s.`)}
          </span>
        </div>
      )}

      <h3>2. {t('Hintergrund', 'Background')}</h3>
      <div className="flow-seg gs-seg">
        {([['prompt', t('Neu erzeugen', 'Generate')], ['asset', t('Aus dem Verlauf', 'From the history')], ['color', t('Farbe', 'Colour')]] as const).map(([id, label]) => (
          <button key={id} type="button" className={bgMode === id ? 'active' : ''} aria-pressed={bgMode === id} onClick={() => setBgMode(id)}>{label}</button>
        ))}
      </div>
      {bgMode === 'prompt' && (
        <>
          <textarea rows={3} value={bgPrompt} onChange={(e) => setBgPrompt(e.target.value)}
            placeholder={t('z. B. „A small concert stage at night, warm spotlights from the left, haze, a brick wall behind.“ Ort, Licht und Tageszeit nennen.',
              'e.g. “A small concert stage at night, warm spotlights from the left, haze, a brick wall behind.” Name the place, light and time of day.')} />
          <div className="row-between">
            <select value={bgModel} onChange={(e) => setBgModel(e.target.value)}>
              {imageModels.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
            </select>
            <button type="button" className="btn small" disabled={!bgPrompt.trim() || !bgModel || !!bgRunning} onClick={() => void genBackground()}>
              {bgRunning ? t(`Erzeugt … ${Math.round((bgJob?.progress ?? 0) * 100)} %`, `Generating … ${Math.round((bgJob?.progress ?? 0) * 100)} %`) : t('2 Hintergründe erzeugen', 'Generate 2 backgrounds')}
            </button>
          </div>
          <p className="muted small">{t('Licht und Blickhöhe wie in der Aufnahme beschreiben, sonst passt die Person nicht hinein. Danach einen der Hintergründe wählen.',
            'Describe light and eye level as in the recording, otherwise the person does not fit in. Then choose one of the backgrounds.')}</p>
        </>
      )}
      {bgMode !== 'color' && (
        <>
          {bgMode === 'asset' && (
            <div className="row-between">
              <span className="muted small">{t('Bild oder Video (läuft beim Video mit)', 'Image or video (a video runs along)')}</span>
              <button type="button" className="btn small" onClick={() => bgFileRef.current?.click()}>⭱ {t('Hochladen …', 'Upload …')}</button>
            </div>
          )}
          <Thumbs items={bgMode === 'prompt' ? bgList.filter((a) => a.job_id && a.job_id === bgJob?.id || a.id === bgId) : bgList}
            selected={bgId} onPick={(a) => setBgId(a.id)}
            empty={bgMode === 'prompt' ? t('Noch kein Hintergrund erzeugt.', 'No background generated yet.') : t('Nichts im Verlauf.', 'Nothing in the history.')} />
        </>
      )}
      {bgMode === 'color' && (
        <label className="st-field gs-color"><span>{t('Farbe', 'Colour')}</span><input type="color" value={bgColor} onChange={(e) => setBgColor(e.target.value)} /></label>
      )}

      <h3>3. {t('Format', 'Format')}</h3>
      <select value={format} onChange={(e) => setFormat(e.target.value as FormatId)}>
        {FORMATS.map((f) => <option key={f.id} value={f.id}>{t(f.de, f.en)}</option>)}
      </select>

      <h3>4. {t('Freistellen', 'Keying')}</h3>
      <Slider label={t('Toleranz', 'Tolerance')} value={tolerance} min={0} max={1} step={0.05} onChange={setTolerance} reset={0.5} />
      <Slider label={t('Weiche Kante', 'Soft edge')} value={softness} min={0} max={1} step={0.05} onChange={setSoftness} reset={0.5} />
      <Slider label={t('Grün aus den Kanten nehmen', 'Remove green from the edges')} value={spill} min={0} max={1} step={0.05} onChange={setSpill} reset={0.6} />
      <Slider label={t('Rand verkleinern', 'Shrink the edge')} value={choke} min={0} max={1} step={0.05} onChange={setChoke} reset={0.2} />
      <label className="st-check"><input type="checkbox" checked={clean} onChange={(e) => setClean(e.target.checked)} />
        <span>{t('Markierungskreuze und Flecken entfernen', 'Remove tracking marks and specks')}</span></label>
      <label className="st-check"><input type="checkbox" checked={keyColor !== 'auto'} onChange={(e) => setKeyColor(e.target.checked ? '#3cb043' : 'auto')} />
        <span>{t('Schirmfarbe selbst wählen (sonst vom Bildrand)', 'Choose the screen colour yourself (otherwise from the picture edge)')}</span></label>
      {keyColor !== 'auto' && <input type="color" value={keyColor} onChange={(e) => setKeyColor(e.target.value)} />}

      <h3>5. {t('Platzierung und Licht', 'Placement and light')}</h3>
      <Slider label={t('Größe', 'Size')} value={scale} min={0.4} max={1.6} step={0.02} onChange={setScale} reset={1} />
      <Slider label={t('Links / rechts', 'Left / right')} value={px} min={-0.5} max={0.5} step={0.01} onChange={setPx} reset={0} />
      <Slider label={t('Hoch / runter', 'Up / down')} value={py} min={-0.4} max={0.4} step={0.01} onChange={setPy} reset={0} />
      <Slider label={t('Licht des Hintergrunds übernehmen', 'Take on the background light')} value={light} min={0} max={1} step={0.05} onChange={setLight} reset={0.5} />

      <h3>6. {t('Projekt (wahlweise)', 'Project (optional)')}</h3>
      <select value={projectId} onChange={(e) => onChooseProject(e.target.value)}>
        <option value="">{t('— kein Projekt: in den Verlauf —', '— no project: into the history —')}</option>
        {projects.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
      </select>

      <div className="gs-actions">
        <button type="button" className="btn primary" disabled={!params || !!running} onClick={() => void run('image')}>
          {t('Startbild erzeugen', 'Create start image')}
        </button>
        {source && isVideo(source) && (
          <button type="button" className="btn" disabled={!params || !!running} onClick={() => void run('video')}
            title={t('Jedes Bild des Videos freistellen und auf den Hintergrund setzen, der Ton bleibt. Nur CPU, 0,3 bis 1 s je Bild in 1080p.',
              'Key every frame of the video and put it on the background; the sound stays. CPU only, 0.3 to 1 s per frame at 1080p.')}>
            {t('Ganzes Video freistellen', 'Key the whole video')}
          </button>
        )}
      </div>
      {running && <p className="muted small">{job?.stage || t('Wartet …', 'Waiting …')} {Math.round((job?.progress ?? 0) * 100)} %</p>}
      {source && isVideo(source) && (
        <div className="gs-ripple">
          <h3>{t('Mit MiniMax H3 übertragen (Ripple)', 'Carry over with MiniMax H3 (Ripple)')} <LicenseBadge model={models.find((m) => m.id === 'minimax-h3-fl2va-int8')} /></h3>
          <p className="muted small">
            {t('H3 überträgt die Montage dieses Bildes auf den Clip um dieses Bild: Das Licht der Szene liegt auf der Person, Bewegung, Timing und Ton bleiben. H3 rechnet das Bild mit 1 MP neu (16:9: 1332 × 750), feine Details werden weicher; volle Auflösung gibt „Ganzes Video freistellen“. Grafikkarte, auf einer RTX 5060 Ti rund 11 min je 5 s.',
              'H3 carries the composite of this frame over the clip around it: the light of the scene lies on the person, while motion, timing and sound stay. H3 computes the picture anew at 1 MP (16:9: 1332 × 750), fine detail gets softer; full resolution comes from “Key the whole video”. Graphics card, about 11 min per 5 s on an RTX 5060 Ti.')}
          </p>
          {rippleMissing.length > 0 ? (
            <p className="warn-text small">
              {t('Fehlt unter „Modelle“: ', 'Missing under “Models”: ')}{rippleMissing.map(([, de, en]) => t(de, en)).join(', ')}
            </p>
          ) : (
            <div className="row-between">
              <label className="st-field gs-inline">
                <span>{t('Länge', 'Length')}</span>
                <select value={rippleLen} onChange={(e) => setRippleLen(Number(e.target.value))} disabled={!!rippleRunning}>
                  {[3, 5].map((s) => <option key={s} value={s}>{s} s</option>)}
                </select>
              </label>
              <button type="button" className="btn" disabled={!params || !!rippleRunning || !!running} onClick={() => void runRipple()}>
                {t('Mit H3 übertragen', 'Carry over with H3')}
              </button>
            </div>
          )}
          {rippleRunning && <p className="muted small">{rippleJob?.stage || t('Wartet …', 'Waiting …')} {Math.round((rippleJob?.progress ?? 0) * 100)} %</p>}
        </div>
      )}
      {error && <p className="warn-text small">{error}</p>}
    </section>
  )

  const right = (
    <section className="panel gs-preview-panel">
      <div className="row-between">
        <h3>{t('Vorschau', 'Preview')}</h3>
        <div className="flow-seg gs-seg">
          <button type="button" className={view === 'composite' ? 'active' : ''} aria-pressed={view === 'composite'} onClick={() => setView('composite')}>{t('Bild', 'Picture')}</button>
          <button type="button" className={view === 'matte' ? 'active' : ''} aria-pressed={view === 'matte'} onClick={() => setView('matte')}>{t('Matte', 'Matte')}</button>
        </div>
      </div>
      {!source && <p className="muted">{t('Links eine Aufnahme vor dem Greenscreen wählen.', 'Choose a recording in front of the green screen on the left.')}</p>}
      {source && (
        <div className={`gs-preview${previewBusy ? ' busy' : ''}`}>
          {preview && <img src={preview} alt="" />}
          {previewBusy && <span className="gs-busy">{t('rechnet …', 'computing …')}</span>}
        </div>
      )}
      {previewErr && <p className="warn-text small">{previewErr}</p>}
      {view === 'matte' && <p className="muted small">{t('Weiß = Person, schwarz = Hintergrund, grau = teils durchsichtig (Haare, Kanten).', 'White = person, black = background, grey = partly transparent (hair, edges).')}</p>}
      {result && (
        <div className="gs-result" ref={resultRef}>
          <h3>{t('Ergebnis', 'Result')}</h3>
          {isVideo(result)
            ? <video src={result.url} controls preload="metadata" onLoadedMetadata={() => resultRef.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })} />
            : <img src={result.url} alt="" onLoad={() => resultRef.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })} />}
          <div className="gs-actions">
            {isImage(result) && (
              <button type="button" className="btn primary" onClick={() => onUseAsStart(result)}>
                ▶ {t('Als Startbild für ein Video', 'As the start image of a video')}
              </button>
            )}
            {isImage(result) && isVideo(source) && source?.meta?.audio !== false && (
              <button type="button" className="btn" onClick={() => onUseAsStart(result, source!.id)}
                title={t('LTX-2.5 bekommt den Ton der Aufnahme vorgegeben, die Lippen folgen ihm', 'LTX-2.5 gets the sound of the recording, the lips follow it')}>
                ▶ {t('Startbild mit Originalton', 'Start image with the original sound')}
              </button>
            )}
            <a className="btn" href={result.url} download>{t('Herunterladen', 'Download')}</a>
          </div>
          <p className="muted small">
            {isImage(result)
              ? t('Für Lippen zum Originalton: unter Video LTX-2.5 mit diesem Startbild und der Aufnahme als Ton („Ton vorgeben“). Im Studio liegt das Bild im Projektordner und lässt sich auf eine Szene ziehen.',
                'For lips that follow the original recording: under Video, LTX-2.5 with this start image and the recording as its sound (“Given sound”). In the Studio the picture is in the project folder and can be dragged onto a scene.')
              : t('Das Video liegt im Verlauf bzw. im Projektordner, mit dem Originalton.', 'The video is in the history or the project folder, with the original sound.')}
          </p>
        </div>
      )}
    </section>
  )

  return (
    <>
      {left}
      {splitter}
      {right}
    </>
  )
}
