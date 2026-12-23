// Eigene Stimme als Vorlage (seit 1.10.0; Nutzer 23.12.2026: „ich soll auch eigenen voice hinzufügen können oder aus der
// aufnahme und so weiter“): eine Datei hochladen oder gleich mit dem Mikrofon aufnehmen. Der Browser nimmt in WebM oder MP4
// auf, abgelegt wird eine WAV-Datei: Die lesen Sprachmodelle und Studio ohne Umweg.
import { useEffect, useRef, useState } from 'react'
import { api, type Asset, type SpeechLanguage } from '../api'
import { getLang, t } from '../i18n'

/** Mikrofone gibt der Browser nur auf diesem Rechner (localhost) oder über https frei */
export const canRecord = () => typeof MediaRecorder !== 'undefined' && !!navigator.mediaDevices?.getUserMedia

/** Zum Vorlesen, rund 8 bis 10 s in ruhigem Ton: So lange braucht Chatterbox, um eine Stimme gut zu treffen */
const READ: Record<string, string> = {
  de: 'Heute nehme ich meine Stimme auf. Ich spreche ganz normal, so wie ich einem Freund etwas erzähle. Draußen ist es ruhig, und ich habe alle Zeit der Welt.',
  en: 'Today I am recording my voice. I speak quite normally, the way I would tell a friend a story. It is quiet outside, and I have all the time in the world.',
  fr: 'Aujourd’hui, j’enregistre ma voix. Je parle tout à fait normalement, comme si je racontais quelque chose à un ami. Dehors, tout est calme, et j’ai tout mon temps.',
  es: 'Hoy grabo mi voz. Hablo con total normalidad, como si le contara algo a un amigo. Fuera todo está tranquilo y tengo todo el tiempo del mundo.',
  it: 'Oggi registro la mia voce. Parlo in modo del tutto normale, come se raccontassi qualcosa a un amico. Fuori è tranquillo e ho tutto il tempo del mondo.',
  tr: 'Bugün sesimi kaydediyorum. Bir arkadaşıma bir şey anlatır gibi, gayet normal konuşuyorum. Dışarısı sessiz ve bol bol vaktim var.',
  zh: '今天我来录制自己的声音。我用平常的语气说话，就像给朋友讲一件事。外面很安静，我有足够的时间。',
}
export const readingText = (lang?: SpeechLanguage | string | null) => READ[lang ?? ''] ?? READ[getLang()] ?? READ.en

const MIN_S = 3
const MAX_S = 30

/** 16-Bit-WAV in Mono */
function wavOf(buf: AudioBuffer): { blob: Blob; peak: number } {
  const n = buf.length
  const v = new DataView(new ArrayBuffer(44 + n * 2))
  const word = (at: number, s: string) => [...s].forEach((c, i) => v.setUint8(at + i, c.charCodeAt(0)))
  word(0, 'RIFF'); v.setUint32(4, 36 + n * 2, true); word(8, 'WAVEfmt ')
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true)
  v.setUint32(24, buf.sampleRate, true); v.setUint32(28, buf.sampleRate * 2, true)
  v.setUint16(32, 2, true); v.setUint16(34, 16, true); word(36, 'data'); v.setUint32(40, n * 2, true)
  const ch = Array.from({ length: buf.numberOfChannels }, (_, c) => buf.getChannelData(c))
  let peak = 0
  for (let i = 0; i < n; i++) {
    let x = 0
    for (const c of ch) x += c[i] / ch.length
    peak = Math.max(peak, Math.abs(x))
    v.setInt16(44 + i * 2, Math.round(Math.max(-1, Math.min(1, x)) * 32767), true)
  }
  return { blob: new Blob([v.buffer as ArrayBuffer], { type: 'audio/wav' }), peak }
}

/** „Hochladen …“ und „🎙 Aufnehmen“ nebeneinander. onAsset bekommt die Aufnahme und, was vorgelesen wurde ('' bei Dateien). */
export function VoiceInput({ language, folder, disabled, onAsset }: {
  language?: SpeechLanguage | string | null
  /** Ordner für die Datei; eine Funktion, wenn er erst entstehen muss (Assistent legt dabei das Projekt an) */
  folder?: string | null | (() => Promise<string | undefined>)
  disabled?: boolean
  onAsset: (a: Asset, said: string) => void
}) {
  const [open, setOpen] = useState(false)
  const [state, setState] = useState<'idle' | 'ask' | 'on' | 'save'>('idle')
  const [error, setError] = useState('')
  const [secs, setSecs] = useState(0)
  const [level, setLevel] = useState(0)
  const file = useRef<HTMLInputElement>(null)
  const stopRef = useRef<((keep: boolean) => void) | null>(null)
  const alive = useRef(true)
  useEffect(() => {
    alive.current = true
    return () => { alive.current = false; stopRef.current?.(false) }
  }, [])
  const text = readingText(language)

  const save = async (f: File, said: string) => {
    setState('save')
    try {
      const a = await api.upload(f, (typeof folder === 'function' ? await folder() : folder) || undefined)
      onAsset(a, said)
      if (alive.current) setOpen(false)
    } catch (e: any) {
      if (alive.current) setError(String(e?.message ?? e))
    } finally {
      if (alive.current) setState('idle')
    }
  }

  const start = async () => {
    setError('')
    setState('ask')
    let stream: MediaStream
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: true } })
    } catch (e: any) {
      if (!alive.current) return
      setState('idle')
      setError(e?.name === 'NotAllowedError' ? t('Der Browser gibt das Mikrofon nicht frei. Erlaube es links neben der Adresse und versuch es noch einmal.', 'The browser does not allow the microphone. Allow it to the left of the address and try again.')
        : e?.name === 'NotFoundError' ? t('Kein Mikrofon gefunden.', 'No microphone found.') : String(e?.message ?? e))
      return
    }
    const release = () => stream.getTracks().forEach((x) => x.stop())
    if (!alive.current) { release(); return }
    const ctx = new AudioContext()
    const meter = ctx.createAnalyser()
    ctx.createMediaStreamSource(stream).connect(meter)
    const wave = new Float32Array(meter.fftSize)
    const rec = new MediaRecorder(stream)
    const parts: Blob[] = []
    rec.ondataavailable = (e) => { if (e.data.size) parts.push(e.data) }
    const began = performance.now()
    const timer = window.setInterval(() => {
      meter.getFloatTimeDomainData(wave)
      setLevel(wave.reduce((m, x) => Math.max(m, Math.abs(x)), 0))
      const s = (performance.now() - began) / 1000
      setSecs(s)
      if (s >= MAX_S) stopRef.current?.(true)
    }, 100)
    stopRef.current = (keep) => {
      stopRef.current = null
      window.clearInterval(timer)
      rec.onstop = async () => {
        release()
        try {
          if (!keep) return
          const buf = await ctx.decodeAudioData(await new Blob(parts, { type: rec.mimeType }).arrayBuffer())
          if (buf.duration < MIN_S) throw new Error(t(`Zu kurz: Mindestens ${MIN_S} Sekunden, besser 8 bis 10.`, `Too short: at least ${MIN_S} seconds, better 8 to 10.`))
          const { blob, peak } = wavOf(buf)
          if (peak < 0.02) throw new Error(t('Es kam kein Ton an. Ist in Windows das richtige Mikrofon gewählt?', 'No sound arrived. Is the right microphone selected in Windows?'))
          const at = new Date()
          const two = (x: number) => String(x).padStart(2, '0')
          await save(new File([blob], `${t('Stimme', 'Voice')} ${at.getFullYear()}-${two(at.getMonth() + 1)}-${two(at.getDate())} ${two(at.getHours())}-${two(at.getMinutes())}.wav`, { type: 'audio/wav' }), text)
        } catch (e: any) {
          if (alive.current) { setError(String(e?.message ?? e)); setState('idle') }
        } finally {
          void ctx.close()
        }
      }
      if (rec.state !== 'inactive') rec.stop()
      if (alive.current) { setLevel(0); setState(keep ? 'save' : 'idle') }
    }
    setSecs(0)
    rec.start()
    setState('on')
  }

  const on = state === 'on'
  return (
    <>
      <div className="vr-buttons">
        <button type="button" className="btn small" disabled={disabled || state !== 'idle'} onClick={() => file.current?.click()}>
          {state === 'save' ? t('Lädt …', 'Uploading …') : t('Datei hochladen …', 'Upload a file …')}
        </button>
        {canRecord() && (
          <button type="button" className={`btn small${open ? ' on' : ''}`} disabled={disabled || state !== 'idle'} aria-expanded={open}
            onClick={() => { setOpen((x) => !x); setError('') }}>🎙 {t('Aufnehmen', 'Record')}</button>
        )}
        <input ref={file} type="file" accept="audio/*,video/*" hidden onChange={(e) => {
          const f = e.target.files?.[0]
          e.target.value = ''
          setError('')
          if (f) void save(f, '')
        }} />
      </div>
      {open && (
        <div className="vr">
          <p className="vr-text">{text}</p>
          <div className="vr-row">
            {on ? (
              <button type="button" className="btn small primary" onClick={() => stopRef.current?.(true)}>■ {t('Fertig', 'Done')}</button>
            ) : (
              <button type="button" className="btn small primary" disabled={state !== 'idle'} onClick={start}>
                ● {state === 'ask' ? t('Warte auf das Mikrofon …', 'Waiting for the microphone …') : t('Aufnahme starten', 'Start recording')}
              </button>
            )}
            <span className="vr-level" aria-hidden="true"><i style={{ width: `${Math.min(100, Math.round(Math.sqrt(level) * 100))}%` }} /></span>
            <span className="muted small vr-time">{on ? `${secs.toFixed(0)} s` : ''}</span>
            <button type="button" className="btn small ghost" onClick={() => { stopRef.current?.(false); setOpen(false) }}>{t('Abbrechen', 'Cancel')}</button>
          </div>
          <span className="muted small">{t('Lies den Text in deinem normalen Ton vor, ohne Musik im Hintergrund. 8 bis 10 Sekunden sind am besten.', 'Read the text in your normal tone, without music in the background. 8 to 10 seconds are best.')}</span>
        </div>
      )}
      {error && <span className="warn-text small">{error}</span>}
    </>
  )
}
