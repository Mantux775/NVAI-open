import { useEffect, useState } from 'react'
import { api, type StudioClip, type StudioProject, type Transcription } from '../api'
import { errorParts } from '../components/ErrorText'
import { t } from '../i18n'

/** Untertitel aus der Originalaufnahme (seit 1.9.3; ein Tester wollte türkischen Dialog unverändert lassen und genau
 * untertiteln): Whisper large-v3 aus dem Bereich „Audio“ erkennt den Ton des Clips; die Sätze kommen zeitgenau als
 * Untertitel auf eine Textspur (im Export eingebrannt) und ins SRT. */
const KEY_LANG = 'nvai-studio-transcribe-lang'
const LANGS: [string, string, string][] = [
  ['auto', 'Automatisch erkennen', 'Detect automatically'],
  ['tr', 'Türkisch', 'Turkish'],
  ['de', 'Deutsch', 'German'],
  ['en', 'Englisch', 'English'],
  ['fr', 'Französisch', 'French'],
  ['es', 'Spanisch', 'Spanish'],
  ['it', 'Italienisch', 'Italian'],
  ['pt', 'Portugiesisch', 'Portuguese'],
  ['nl', 'Niederländisch', 'Dutch'],
  ['pl', 'Polnisch', 'Polish'],
  ['ru', 'Russisch', 'Russian'],
  ['uk', 'Ukrainisch', 'Ukrainian'],
  ['ar', 'Arabisch', 'Arabic'],
  ['fa', 'Persisch', 'Persian'],
  ['zh', 'Chinesisch', 'Chinese'],
  ['ja', 'Japanisch', 'Japanese'],
  ['ko', 'Koreanisch', 'Korean'],
  ['hi', 'Hindi', 'Hindi'],
]

function langName(code: string): string {
  const x = LANGS.find((l) => l[0] === code)
  return x ? t(x[1], x[2]) : code
}

function storedLang(): string {
  try {
    return localStorage.getItem(KEY_LANG) || 'auto'
  } catch {
    return 'auto'
  }
}

/** Kopfzeile des Abschnitts: Stand der Untertitel dieses Clips */
export function transcribeSummary(p: StudioProject, c: StudioClip): string {
  const tr = p.transcripts?.[c.id]
  if (!tr) return t('noch keine', 'none yet')
  const n = tr.lines.length
  const lang = tr.language && tr.language !== 'auto' ? `${langName(tr.language)} · ` : ''
  return lang + (n === 1 ? t('1 Satz', '1 line') : t(`${n} Sätze`, `${n} lines`))
}

export function TranscribeBox({ p, c }: { p: StudioProject; c: StudioClip }) {
  const [st, setSt] = useState<Transcription | null>(null)
  const [lang, setLang] = useState(storedLang)
  const [err, setErr] = useState<string | null>(null)
  const running = st?.status === 'running'
  useEffect(() => {
    let live = true
    let timer = 0
    const poll = () => api.studioTranscription(p.id, c.id).then((r) => {
      if (!live) return
      setSt(r)
      if (r.status === 'running') timer = window.setTimeout(poll, 3000)
    }).catch(() => {})
    void poll()
    return () => { live = false; window.clearTimeout(timer) }
  }, [p.id, c.id, running])
  const start = async () => {
    setErr(null)
    try {
      localStorage.setItem(KEY_LANG, lang)
    } catch { /* privates Fenster */ }
    try {
      setSt(await api.studioTranscribe(p.id, c.id, lang))
    } catch (e) {
      setErr(String((e as Error).message ?? e))
    }
  }
  const have = p.transcripts?.[c.id]
  return (
    <>
      <p className="muted small">
        {t('Whisper hört den Ton dieses Clips ab. Jeder Satz kommt mit seiner Zeit als Untertitel auf eine Textspur, wird im Export eingebrannt und steht im SRT. Der Ton bleibt unverändert.',
          'Whisper listens to the sound of this clip. Each line goes onto a text track as a subtitle with its timing, is burned in on export and is in the SRT. The sound stays unchanged.')}
      </p>
      <div className="st-grid2">
        <label className="st-field">
          <span>{t('Sprache', 'Language')}</span>
          <select value={lang} onChange={(e) => setLang(e.target.value)} disabled={running}>
            {LANGS.map(([code, de, en]) => <option key={code} value={code}>{t(de, en)}</option>)}
          </select>
        </label>
        <div className="st-field">
          <span>&nbsp;</span>
          <button className="btn small" disabled={running || !!st?.missing} onClick={() => { void start() }}>
            {running ? t('Erkennt die Sprache …', 'Recognising the speech …') : have ? t('Neu erkennen', 'Recognise again') : t('Untertitel erkennen', 'Recognise subtitles')}
          </button>
        </div>
      </div>
      {running && <p className="muted small">{t('Läuft im Hintergrund weiter; die Untertitel erscheinen auf der Textspur, sobald Whisper fertig ist.', 'Keeps running in the background; the subtitles appear on the text track once Whisper is done.')}</p>}
      {st?.status === 'done' && (
        <p className="small">✓ {st.lines === 1
          ? t('1 Satz als Untertitel auf der Textspur.', '1 line as a subtitle on the text track.')
          : t(`${st.lines ?? 0} Sätze als Untertitel auf der Textspur.`, `${st.lines ?? 0} lines as subtitles on the text track.`)}</p>
      )}
      {have && (
        <p className="muted small">
          {t('Whisper verhört sich manchmal: Text auf der Textspur prüfen und korrigieren. Korrekturen bleiben, wenn die Untertitel neu angelegt werden, und kommen ins SRT.',
            'Whisper sometimes mishears: check the text on the text track and correct it. Corrections stay when the subtitles are rebuilt and go into the SRT.')}
        </p>
      )}
      {st?.missing && <p className="warn-text small">{st.missing}</p>}
      {st?.status === 'error' && <p className="warn-text small" title={st.error ?? ''}>{errorParts(st.error ?? '')[0]}</p>}
      {err && <p className="warn-text small">{err}</p>}
    </>
  )
}
