// Eigene Stimme als Vorlage. „Selbst aufnehmen“ ist seit 1.10.1 eine eigene Wahl neben „aus einer Aufnahme“ (Nutzer 24.12.2026:
// „ich kann eine stimme aufnehmen, dafür wähle ich die gesprochene sprache, es schlägt mir text vor den ich vorlesen muss, nvai
// fragt nach mikrofon zum auswählen. aufnahmen werden in dem projekt gespeichert“). Der Browser nimmt in WebM oder MP4 auf,
// abgelegt wird eine WAV-Datei: Die lesen Sprachmodelle und Studio ohne Umweg. Text und Sprache stehen an der Datei
// (meta.recorded), daran erkennt die App eigene Aufnahmen wieder.
import { useEffect, useRef, useState } from 'react'
import { api, SPEECH_LANGUAGES, type Asset, type ModelInfo } from '../api'
import { t } from '../i18n'
import { freeVoiceName, KeepVoice, refreshMyVoices, useMyVoices, voiceName, VoiceNameField, voicesKnown } from './myVoices'
import { firstReadingLanguage, readingTexts } from './readingTexts'

/** Mikrofone gibt der Browser nur auf diesem Rechner (localhost) oder über https frei */
export const canRecord = () => typeof MediaRecorder !== 'undefined' && !!navigator.mediaDevices?.getUserMedia

/** Ordner für die Datei; eine Funktion, wenn er erst entstehen muss (Assistent legt dabei das Projekt an) */
type Folder = string | null | (() => Promise<string | undefined>)
const folderOf = async (f?: Folder) => (typeof f === 'function' ? await f() : f) || undefined
const message = (e: unknown) => String((e as Error)?.message ?? e)

/** Eine eigene Aufnahme, wie Listen und Rekorder sie zeigen; voiceId = ihr Eintrag unter „Meine Stimmen“ */
export interface OwnRecording { id: string; name: string; url: string; said: string; language: string; voiceId?: string }
export const ownRecording = (a: Asset): OwnRecording | null => {
  const r = a.meta?.recorded as { said?: string; language?: string } | undefined
  return r ? { id: a.id, name: voiceName(a), url: a.url, said: r.said ?? '', language: r.language ?? '', voiceId: String(a.meta?.voice_id ?? a.id) } : null
}

export const languageName = (id: string) => SPEECH_LANGUAGES.find((l) => l.id === id)?.label ?? id

const MIN_S = 3
const GOOD_S = 8
const MAX_S = 30
const TAIL_MS = 450
const MIC_KEY = 'nvai-microphone'
const LANG_KEY = 'nvai-voice-language'
const recall = (key: string) => { try { return localStorage.getItem(key) } catch { return null } }
const remember = (key: string, value: string) => { try { localStorage.setItem(key, value) } catch { /* privates Fenster */ } }

interface Mic { id: string; label: string }
/** Die Namen nennt der Browser erst, wenn das Mikrofon freigegeben ist; vorher ist die Liste leer */
async function microphones(): Promise<Mic[]> {
  const list = await navigator.mediaDevices.enumerateDevices()
  return list.filter((d) => d.kind === 'audioinput' && d.label && d.deviceId !== 'communications')
    .map((d) => ({ id: d.deviceId, label: d.label.replace(/\s*\([0-9a-f]{4}:[0-9a-f]{4}\)$/i, '') }))
}

async function openMicrophone(id: string): Promise<MediaStream> {
  // Ohne Echo- und Rauschunterdrückung: Beide verändern den Stimmklang
  const audio = { echoCancellation: false, noiseSuppression: false, autoGainControl: true }
  try {
    return await navigator.mediaDevices.getUserMedia({ audio: id ? { ...audio, deviceId: { exact: id } } : audio })
  } catch (e) {
    const gone = ['OverconstrainedError', 'NotFoundError'].includes((e as Error)?.name)
    if (!id || !gone) throw e
    return navigator.mediaDevices.getUserMedia({ audio })  // das gemerkte ist abgesteckt
  }
}

function microphoneError(e: unknown): string {
  const name = (e as Error)?.name
  if (name === 'NotAllowedError') return t('Der Browser gibt das Mikrofon nicht frei. Erlaube es über das Symbol neben der Adresse und versuch es noch einmal.', 'The browser does not allow the microphone. Allow it with the icon next to the address and try again.')
  if (name === 'NotFoundError') return t('Kein Mikrofon gefunden. Steck eins an und versuch es noch einmal.', 'No microphone found. Plug one in and try again.')
  if (name === 'NotReadableError') return t('Windows oder ein anderes Programm gibt das Mikrofon nicht her. Prüfe in Windows: Einstellungen → Datenschutz und Sicherheit → Mikrofon.', 'Windows or another program is holding the microphone. Check in Windows: Settings → Privacy & security → Microphone.')
  return message(e)
}

/** Aufnahme prüfen und Stille an den Rändern abschneiden; Maße in 20-ms-Stücken */
function measure(buf: AudioBuffer) {
  const rate = buf.sampleRate
  const mono = new Float32Array(buf.length)
  for (let c = 0; c < buf.numberOfChannels; c++) {
    const ch = buf.getChannelData(c)
    for (let i = 0; i < mono.length; i++) mono[i] += ch[i] / buf.numberOfChannels
  }
  const hop = Math.round(rate * 0.02)
  const db: number[] = []
  let peak = 0
  let clipped = 0
  for (let i = 0; i + hop <= mono.length; i += hop) {
    let energy = 0
    for (let k = i; k < i + hop; k++) {
      const x = Math.abs(mono[k])
      energy += x * x
      if (x > peak) peak = x
      if (x > 0.985) clipped++
    }
    db.push(10 * Math.log10(energy / hop + 1e-12))
  }
  const sorted = [...db].sort((a, b) => a - b)
  const at = (q: number) => sorted[Math.min(sorted.length - 1, Math.floor(q * sorted.length))] ?? -120
  const loud = at(0.9)
  const voiced = db.map((x) => x > loud - 28)
  const from = Math.max(0, Math.round(voiced.indexOf(true) * hop - rate * 0.25))
  const to = Math.min(mono.length, Math.round((voiced.lastIndexOf(true) + 1) * hop + rate * 0.35))
  const samples = mono.slice(from, to)
  return { samples, rate, peak, clipped, loud, noise: at(0.08), secs: samples.length / rate, speech: voiced.filter(Boolean).length * 0.02 }
}

/** Zeichen je Sekunde, ab denen der Text kaum ganz gelesen sein kann (ruhig gelesen sind es 11 bis 16) */
const TOO_FAST: Record<string, number> = { zh: 8, ja: 12, ko: 13 }

/** Ab diesem Anteil angestoßener Messwerte gilt die Aufnahme als übersteuert. Der Browser regelt den Pegel selbst und hebt die ersten Wörter
 *  um rund 12 dB: dabei stoßen einzelne Spitzen an (gemessen 22 von 420 000), ohne dass es verzerrt (seit 1.12.4, vorher ab 20 Stück) */
const CLIPPED_SHARE = 0.0005

/** Was an der Aufnahme zu verbessern wäre; leer = gut */
function advice(m: ReturnType<typeof measure>, said: string, lang: string): string {
  if (m.clipped > Math.max(20, m.samples.length * CLIPPED_SHARE)) return t('Übersteuert: Geh etwas weiter weg oder stell das Mikrofon leiser.', 'Too loud, it distorts: move back a little or turn the microphone down.')
  if (m.loud < -40) return t('Sehr leise: Geh näher ans Mikrofon.', 'Very quiet: move closer to the microphone.')
  if (m.loud - m.noise < 16) return t('Im Hintergrund ist es laut, das hört man später in der Stimme.', 'There is a lot of background noise, you will hear it in the voice later.')
  if (said.length / m.secs > (TOO_FAST[lang] ?? 21)) return t('Das ging schnell: Hast du den Text ganz gelesen? Nur dann bleibt deine Sprechweise erhalten.', 'That was quick: did you read the whole text? Only then is your way of speaking kept.')
  if (m.speech < GOOD_S * 0.6) return t('Kurz: 8 bis 10 Sekunden treffen deine Stimme besser.', 'Short: 8 to 10 seconds match your voice better.')
  return ''
}

/** 16-Bit-WAV in Mono */
function wavOf(samples: Float32Array, rate: number): Blob {
  const n = samples.length
  const v = new DataView(new ArrayBuffer(44 + n * 2))
  const word = (at: number, s: string) => [...s].forEach((c, i) => v.setUint8(at + i, c.charCodeAt(0)))
  word(0, 'RIFF'); v.setUint32(4, 36 + n * 2, true); word(8, 'WAVEfmt ')
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true)
  v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true)
  v.setUint16(32, 2, true); v.setUint16(34, 16, true); word(36, 'data'); v.setUint32(40, n * 2, true)
  for (let i = 0; i < n; i++) v.setInt16(44 + i * 2, Math.round(Math.max(-1, Math.min(1, samples[i])) * 32767), true)
  return new Blob([v.buffer as ArrayBuffer], { type: 'audio/wav' })
}

/** „Datei hochladen …“ für eine vorhandene Ton- oder Videodatei */
export function VoiceUpload({ folder, disabled, onAsset }: { folder?: Folder; disabled?: boolean; onAsset: (a: Asset) => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const file = useRef<HTMLInputElement>(null)
  const alive = useRef(true)
  useEffect(() => { alive.current = true; return () => { alive.current = false } }, [])
  const save = async (f: File) => {
    setBusy(true)
    setError('')
    try {
      onAsset(await api.upload(f, await folderOf(folder)))
    } catch (e) {
      if (alive.current) setError(message(e))
    } finally {
      if (alive.current) setBusy(false)
    }
  }
  return (
    <div className="vr-buttons">
      <button type="button" className="btn small" disabled={disabled || busy} onClick={() => file.current?.click()}>
        {busy ? t('Lädt …', 'Uploading …') : t('Datei hochladen …', 'Upload a file …')}
      </button>
      <input ref={file} type="file" accept="audio/*,video/*" hidden onChange={(e) => {
        const f = e.target.files?.[0]
        e.target.value = ''
        if (f) void save(f)
      }} />
      {error && <span className="warn-text small">{error}</span>}
    </div>
  )
}

interface Live { stream: MediaStream; ctx: AudioContext; meter: number; idle: number; rec?: MediaRecorder; began?: number }
interface Take { url: string; blob: Blob; secs: number; hint: string; said: string; language: string }
type Phase = 'idle' | 'ask' | 'count' | 'on' | 'work' | 'review' | 'save'

/** „Selbst aufnehmen“: Sprache und Mikrofon wählen, den Text vorlesen, anhören, übernehmen. onAsset bekommt die gespeicherte
 *  Aufnahme, den vorgelesenen Text und seine Sprache. Sie steht danach unter „Meine Stimmen“ (seit 1.11.0), wird hier umbenannt
 *  und gelöscht; mit onPick wählt man hier auch eine andere (im Studio stehen sie in der Auswahl „Stimme“ darüber). */
export function VoiceRecorder({ language, folder, disabled, current, onAsset, onPick, onGone, onKept }: {
  /** Sprache des Textes, den die Stimme später spricht: Vorschlag für die Aufnahme */
  language?: string | null
  /** Projektordner: Die Aufnahme liegt dort gleich als Kopie, onAsset bekommt sie */
  folder?: Folder
  disabled?: boolean
  /** die gewählte eigene Aufnahme */
  current?: OwnRecording | null
  onAsset: (a: Asset, said: string, language: string) => void
  /** eine Stimme der Liste nehmen */
  onPick?: (a: Asset) => void
  /** die gewählte ist gelöscht */
  onGone?: () => void
  /** eine Aufnahme, die es nur in diesem Projekt gibt, steht jetzt unter „Meine Stimmen“ */
  onKept?: (id: string, said: string) => void
}) {
  const voices = useMyVoices()
  const saved = current ? voices.find((a) => a.id === current.id || a.id === current.voiceId) : undefined
  const [managing, setManaging] = useState<'name' | 'delete' | null>(null)
  const [name, setName] = useState('')
  useEffect(() => { setManaging(null) }, [current?.id])
  const wanted = language && language !== 'auto' ? language : null
  const [lang, setLang] = useState(() => firstReadingLanguage(wanted, recall(LANG_KEY)))
  const [picked, setPicked] = useState(false)
  const [text, setText] = useState(0)
  const [mics, setMics] = useState<Mic[]>([])
  const [mic, setMic] = useState(() => recall(MIC_KEY) ?? '')
  const [again, setAgain] = useState(false)
  const [phase, setPhase] = useState<Phase>('idle')
  const [listening, setListening] = useState(false)
  const [count, setCount] = useState(0)
  const [secs, setSecs] = useState(0)
  const [level, setLevel] = useState(0)
  const [take, setTake] = useState<Take | null>(null)
  const [error, setError] = useState('')
  const live = useRef<Live | null>(null)
  const alive = useRef(true)
  const box = useRef<HTMLDivElement>(null)
  const open = !current || again
  // Beim Öffnen ganz zeigen: In der schmalen Spalte des Studios lag „Aufnahme starten“ sonst unter der Kante
  useEffect(() => { if (open) box.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }) }, [open])

  const texts = readingTexts(lang)
  const reading = texts[text % texts.length]
  const busy = phase !== 'idle' && phase !== 'review'

  /** Mikrofon loslassen; eine laufende Aufnahme ist damit verworfen */
  const release = () => {
    const l = live.current
    live.current = null
    if (!l) return
    window.clearInterval(l.meter)
    window.clearTimeout(l.idle)
    if (l.rec && l.rec.state !== 'inactive') { l.rec.onstop = null; l.rec.stop() }
    l.stream.getTracks().forEach((x) => x.stop())
    void l.ctx.close()
    if (alive.current) { setListening(false); setLevel(0) }
  }
  useEffect(() => {
    alive.current = true
    const refresh = () => void microphones().then((list) => { if (alive.current) setMics(list) }).catch(() => {})
    if (canRecord()) refresh()  // schon freigegeben: die Liste steht gleich da
    navigator.mediaDevices?.addEventListener?.('devicechange', refresh)
    return () => {
      alive.current = false
      navigator.mediaDevices?.removeEventListener?.('devicechange', refresh)
      release()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- release arbeitet nur auf Refs
  }, [])
  useEffect(() => () => { if (take) URL.revokeObjectURL(take.url) }, [take])
  // Die Sprache folgt dem Text der Szene, bis hier jemand selbst eine wählt
  useEffect(() => { if (!picked && wanted) { setLang(firstReadingLanguage(wanted, null)); setText(0) } }, [wanted, picked])
  // Ein gemerktes Mikrofon, das nicht mehr da ist, steht nicht in der Liste
  const chosen = mics.some((m) => m.id === mic) ? mic : mics[0]?.id ?? ''

  /** Mikrofon öffnen: Der Browser fragt beim ersten Mal um Erlaubnis, danach läuft der Pegel */
  const listen = async (id: string): Promise<Live | null> => {
    release()
    setError('')
    setPhase('ask')
    let stream: MediaStream
    try {
      stream = await openMicrophone(id)
    } catch (e) {
      if (alive.current) { setPhase('idle'); setError(microphoneError(e)) }
      return null
    }
    if (!alive.current) { stream.getTracks().forEach((x) => x.stop()); return null }
    const ctx = new AudioContext()
    const analyser = ctx.createAnalyser()
    ctx.createMediaStreamSource(stream).connect(analyser)
    const wave = new Float32Array(analyser.fftSize)
    const l: Live = {
      stream, ctx,
      meter: window.setInterval(() => {
        analyser.getFloatTimeDomainData(wave)
        setLevel(wave.reduce((m, x) => Math.max(m, Math.abs(x)), 0))
        if (l.began === undefined) return
        const s = (performance.now() - l.began) / 1000
        setSecs(s)
        if (s >= MAX_S) finish()
      }, 80),
      // Nur zum Ausprobieren geöffnet: nach einer Weile wieder zu
      idle: window.setTimeout(() => { if (live.current === l && !l.rec) release() }, 45_000),
    }
    live.current = l
    setListening(true)
    setPhase('idle')
    const list = await microphones().catch(() => [])
    const used = stream.getAudioTracks()[0]?.getSettings().deviceId
    if (alive.current) {
      setMics(list)
      setMic(list.some((m) => m.id === id) ? id : used ?? list[0]?.id ?? '')
    }
    return live.current === l ? l : null
  }

  const start = async () => {
    const l = live.current ?? await listen(chosen)
    if (!l) return
    window.clearTimeout(l.idle)
    setPhase('count')
    for (let n = 3; n > 0; n--) {
      setCount(n)
      await new Promise((done) => window.setTimeout(done, 700))
      if (live.current !== l) return  // abgebrochen
    }
    const said = reading
    const parts: Blob[] = []
    const rec = new MediaRecorder(l.stream, { audioBitsPerSecond: 256_000 })
    rec.ondataavailable = (e) => { if (e.data.size) parts.push(e.data) }
    rec.onstop = async () => {
      try {
        const buf = await l.ctx.decodeAudioData(await new Blob(parts, { type: rec.mimeType }).arrayBuffer())
        const m = measure(buf)
        if (m.peak < 0.02) throw new Error(t('Es kam kein Ton an. Ist das richtige Mikrofon gewählt?', 'No sound arrived. Is the right microphone selected?'))
        if (m.secs < MIN_S) throw new Error(t(`Zu kurz: mindestens ${MIN_S} Sekunden, besser 8 bis 10.`, `Too short: at least ${MIN_S} seconds, better 8 to 10.`))
        const blob = wavOf(m.samples, m.rate)
        if (alive.current) {
          setTake({ url: URL.createObjectURL(blob), blob, secs: m.secs, hint: advice(m, said, lang), said, language: lang })
          setName((n) => n || freeVoiceName(voices))
          setPhase('review')
        }
      } catch (e) {
        if (alive.current) { setError(message(e)); setPhase('idle') }
      } finally {
        if (live.current === l) release()
      }
    }
    l.rec = rec
    l.began = performance.now()
    setSecs(0)
    rec.start()
    setPhase('on')
  }
  const finish = () => {
    const l = live.current
    const rec = l?.rec
    if (!l || !rec || rec.state === 'inactive' || l.began === undefined) return
    if (alive.current) { setPhase('work'); setLevel(0) }
    l.began = undefined
    // Wer mit dem letzten Wort auf „Fertig“ drückt, dem fehlte sonst dessen Ende: einen Augenblick weiter aufnehmen
    window.setTimeout(() => { if (live.current === l && rec.state !== 'inactive') rec.stop() }, TAIL_MS)
  }
  const cancel = () => { release(); setPhase('idle') }

  const accept = async () => {
    if (!take) return
    setPhase('save')
    setError('')
    try {
      const f = new File([take.blob], 'voice.wav', { type: 'audio/wav' })
      const a = await api.upload(f, await folderOf(folder), { said: take.said, language: take.language, name: name.trim() || freeVoiceName(voices) })
      remember(LANG_KEY, take.language)
      await refreshMyVoices()
      onAsset(a, take.said, take.language)
      if (alive.current) { setTake(null); setName(''); setAgain(false); setPhase('idle') }
    } catch (e) {
      if (alive.current) { setError(message(e)); setPhase('review') }
    }
  }

  /** Umbenennen und Löschen gelten für alle Projekte */
  const manage = async (work: () => Promise<unknown>) => {
    setPhase('save')
    setError('')
    try {
      await work()
      await refreshMyVoices()
      if (alive.current) setManaging(null)
    } catch (e) {
      if (alive.current) setError(message(e))
    } finally {
      if (alive.current) setPhase('idle')
    }
  }
  const choice = onPick && voices.length > 0 && (
    <select value={saved?.id ?? ''} disabled={disabled || busy} aria-label={t('Meine Stimmen', 'My voices')}
      onChange={(e) => { const a = voices.find((x) => x.id === e.target.value); if (a) { setAgain(false); onPick(a) } }}>
      {!saved && <option value="">{current ? current.name : t('oder eine deiner Stimmen wählen …', 'or choose one of your voices …')}</option>}
      {voices.map((a) => <option key={a.id} value={a.id}>{voiceName(a)}</option>)}
    </select>
  )
  if (current && !open) {
    const called = saved ? voiceName(saved) : current.name
    return (
      <div className="vr">
        {managing === 'name' && saved ? (
          <VoiceNameField start={called} save={t('Umbenennen', 'Rename')} busy={busy}
            onSave={(n) => void manage(() => api.changeVoice(saved.id, { name: n }))} onCancel={() => { setManaging(null); setError('') }} />
        ) : onPick && (choice || <strong className="vr-name">{called}</strong>)}
        <audio key={current.url} controls preload="metadata" src={current.url} />
        {managing === 'delete' && saved ? (
          <div className="vr-ask" role="alertdialog" aria-label={t('Stimme löschen', 'Delete voice')}>
            <span className="small">{t(`„${called}“ löschen? Projekte, die sie benutzen, behalten ihre Kopie.`, `Delete "${called}"? Projects that use it keep their copy.`)}</span>
            <div className="vr-row">
              <button type="button" className="btn small danger-text" disabled={busy}
                onClick={() => void manage(async () => { await api.deleteVoice(saved.id); if (saved.id === current.id) onGone?.() })}>{t('Löschen', 'Delete')}</button>
              <button type="button" className="btn small ghost" disabled={busy} onClick={() => setManaging(null)}>{t('Abbrechen', 'Cancel')}</button>
            </div>
          </div>
        ) : managing !== 'name' && (
          <div className="vr-row vr-manage">
            {canRecord() && <button type="button" className="btn small" disabled={disabled || busy} onClick={() => { setName(''); setAgain(true) }}>🎙 {t('Neu aufnehmen', 'Record again')}</button>}
            {saved && <button type="button" className="btn small ghost" disabled={disabled || busy} onClick={() => setManaging('name')}>{t('Umbenennen', 'Rename')}</button>}
            {saved && <button type="button" className="btn small ghost danger-text" disabled={disabled || busy} onClick={() => setManaging('delete')}>{t('Löschen', 'Delete')}</button>}
          </div>
        )}
        {!saved && onKept && voicesKnown(voices) && (
          <>
            <span className="muted small">{t('Diese Stimme gibt es nur in diesem Projekt.', 'This voice exists only in this project.')}</span>
            <KeepVoice assetId={current.id} start={called} said={current.said} language={current.language} disabled={disabled} onKept={onKept} />
          </>
        )}
        {error && <span className="warn-text small">{error}</span>}
      </div>
    )
  }

  if (!canRecord()) {
    return (
      <p className="warn-text small">{t('Aufnehmen geht nur im Browser auf dem Rechner, auf dem NVAI-open läuft (Adresse mit 127.0.0.1 oder localhost). Eine fertige Datei nimmst du über „aus einer Aufnahme“.',
        'Recording only works in the browser on the computer NVAI-open runs on (address with 127.0.0.1 or localhost). Use "from a recording" for a finished file.')}</p>
    )
  }

  const db = level > 0 ? 20 * Math.log10(level) : -120
  return (
    <div className="vr" ref={box}>
      <div className="vr-fields">
        <label className="st-field">
          <span>{t('Ich spreche', 'I speak')}</span>
          <select value={lang} disabled={busy || phase === 'review'} onChange={(e) => { setLang(e.target.value); setPicked(true); setText(0) }}>
            {SPEECH_LANGUAGES.filter((l) => l.id !== 'auto').map((l) => <option key={l.id} value={l.id}>{l.label}</option>)}
          </select>
        </label>
        <label className="st-field">
          <span>{t('Mikrofon', 'Microphone')}</span>
          {mics.length > 0 ? (
            <select value={chosen} disabled={busy || phase === 'review'} onChange={(e) => { setMic(e.target.value); remember(MIC_KEY, e.target.value); void listen(e.target.value) }}>
              {mics.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}
            </select>
          ) : (
            <button type="button" className="btn small" disabled={disabled || busy} onClick={() => void listen('')}>
              {phase === 'ask' ? t('Im Browser erlauben …', 'Allow it in the browser …') : t('Wählen …', 'Choose …')}
            </button>
          )}
        </label>
      </div>
      <div className="vr-read">
        <div className="vr-read-head">
          <span>{t('Lies das vor', 'Read this aloud')}</span>
          {texts.length > 1 && phase !== 'review' && (
            <button type="button" className="link-btn" disabled={busy} onClick={() => setText((n) => n + 1)}>{t('Anderer Text', 'Another text')}</button>
          )}
        </div>
        <p className="vr-text" lang={take?.language ?? lang} dir="auto">{take?.said ?? reading}</p>
      </div>
      {phase === 'review' || phase === 'save' ? take && (
        <>
          <audio controls src={take.url} />
          <label className="st-field vr-called">
            <span>{t('Name', 'Name')}</span>
            <input value={name} maxLength={60} disabled={phase === 'save'} onChange={(e) => setName(e.target.value)} onKeyDown={(e) => e.stopPropagation()} />
          </label>
          <span className={take.hint ? 'warn-text small' : 'small vr-good'}>
            {take.hint || t(`✓ Gute Aufnahme, ${take.secs.toFixed(0)} s. Hör kurz rein.`, `✓ Good recording, ${take.secs.toFixed(0)} s. Have a quick listen.`)}
          </span>
          <div className="vr-row">
            <button type="button" className="btn small primary" disabled={phase === 'save'} onClick={() => void accept()}>
              {phase === 'save' ? t('Speichert …', 'Saving …') : t('Übernehmen', 'Use it')}
            </button>
            <button type="button" className="btn small" disabled={phase === 'save'} onClick={() => { setTake(null); setPhase('idle'); void start() }}>{t('Nochmal', 'Again')}</button>
          </div>
        </>
      ) : (
        <>
          <div className="vr-row">
            {phase === 'on' ? (
              <button type="button" className="btn small primary" onClick={finish}>■ {t('Fertig', 'Done')}</button>
            ) : phase === 'count' ? (
              <button type="button" className="btn small primary vr-count" disabled>{count}</button>
            ) : (
              <button type="button" className="btn small primary" disabled={disabled || busy} onClick={() => void start()}>
                ● {phase === 'ask' ? t('Warte auf das Mikrofon …', 'Waiting for the microphone …') : phase === 'work' ? t('Prüft …', 'Checking …') : t('Aufnahme starten', 'Start recording')}
              </button>
            )}
            <span className={`vr-level${level > 0.97 ? ' hot' : ''}`} aria-hidden="true"><i style={{ width: `${Math.round(Math.max(0, Math.min(1, (db + 54) / 54)) * 100)}%` }} /></span>
            <span className="muted small vr-time">{phase === 'on' ? `${secs.toFixed(0)} s` : ''}</span>
            {(phase === 'on' || phase === 'count') && <button type="button" className="btn small ghost" onClick={cancel}>{t('Abbrechen', 'Cancel')}</button>}
          </div>
          <span className="muted small" aria-live="polite">
            {phase === 'on' ? t('Lies den Text bis zum Ende, dann „Fertig“.', 'Read the text to the end, then "Done".')
              : phase === 'count' ? t('Gleich geht es los …', 'Starting in a moment …')
              : listening ? t('Sprich ein paar Worte: Der Balken muss ausschlagen.', 'Say a few words: the bar has to move.')
              : t('In deinem normalen Ton, ohne Musik im Hintergrund.', 'In your normal tone, without music in the background.')}
            {phase === 'idle' && !listening ? ` ${t('Danach steht sie in allen Projekten unter „Meine Stimmen“.', 'It then stands under "My voices" in every project.')}` : ''}
          </span>
          {current ? <button type="button" className="link-btn small" disabled={busy} onClick={() => { cancel(); setAgain(false) }}>{t('Doch die bisherige Aufnahme behalten', 'Keep the previous recording after all')}</button> : choice}
        </>
      )}
      {error && <span className="warn-text small">{error}</span>}
    </div>
  )
}

export type Accent = 'keep' | 'remove'
/** Bleibt der Akzent dieser eigenen Aufnahme? Dafür muss sie in der Sprache des Textes sein; Zwilling: registry.kept_accent */
export const keepsAccent = (recorded?: string | null, language?: string | null, accent?: string | null) =>
  !!recorded && accent !== 'remove' && (!language || language === 'auto' || recorded === language)
/** Behalten kann ihn nur Qwen3-TTS, mit dem Wortlaut der Aufnahme; Chatterbox spricht fast ohne ihn (gemessen 24.12.2026,
 *  notizen/audio.md). Ist es geladen und spricht die Sprache? */
export const canKeepAccent = (models: ModelInfo[], language?: string | null) => models.some((m) => m.kind === 'speech' && m.family === 'qwen3_tts'
  && m.runnable && m.usable !== false && (!language || language === 'auto' || (m.features?.languages ?? []).includes(language)))

/** Akzent der Aufnahme (seit 1.10.1; Nutzer: „wenn ich english mit dialekt rede, soll auswählbar sein dialekt behalten oder
 *  entfernen“). recorded = Sprache einer eigenen Aufnahme (eine Datei nennt keine), language = Sprache des Textes, able =
 *  canKeepAccent */
export function AccentField({ value, recorded, language, able, onChange }: {
  value?: string | null; recorded?: string; language?: string | null; able: boolean; onChange: (v: Accent) => void
}) {
  const other = !!recorded && !!language && language !== 'auto' && recorded !== language
  const remove = value === 'remove'
  return (
    <label className="st-field">
      <span>{t('Akzent oder Dialekt', 'Accent or dialect')}</span>
      <select value={remove ? 'remove' : 'keep'} onChange={(e) => onChange(e.target.value as Accent)}>
        <option value="keep">{t('behalten', 'keep it')}</option>
        <option value="remove">{t('entfernen', 'remove it')}</option>
      </select>
      <span className="small">
        {remove ? t('Deine Stimme, gesprochen wie von jemandem, der mit der Sprache aufgewachsen ist.', 'Your voice, spoken like someone who grew up with the language.')
          : other ? t('Deine Aufnahme ist in einer anderen Sprache als der Text, das hört man als Akzent. Echter klingt eine Aufnahme in der Sprache des Textes.',
            'Your recording is in another language than the text, you hear that as an accent. A recording in the language of the text sounds more like you.')
          : !recorded ? t('Aus einer Datei wird ein starker Akzent schwächer. Ganz bleibt er mit „selbst aufnehmen“, weil dort der Text bekannt ist.',
            'From a file a strong accent gets weaker. It stays completely with "record it yourself", because the text is known there.')
          : !able ? t('Ein starker Akzent wird hier schwächer. Ganz behält ihn nur Qwen3-TTS (zehn Sprachen, unter „Modelle“).',
            'A strong accent gets weaker here. Only Qwen3-TTS keeps it completely (ten languages, under "Models").')
          : t('Klingt so, wie du in der Aufnahme sprichst.', 'Sounds the way you speak in the recording.')}
      </span>
    </label>
  )
}
