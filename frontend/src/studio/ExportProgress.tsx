// Laufender Export in der Werkzeugleiste des Studios (seit 1.11.0; Nutzer 24.12.2026: „ladebalken mit status wäre
// vielleicht cool für längere exports“): Balken, Prozent, Restzeit aus dem bisherigen Tempo, was gerade geschieht, und
// Abbrechen mit Rückfrage. Vorher stand dort nur „45 % · Video mit h264_nvenc“, abbrechen ging allein in der
// Auftragsleiste. Eigene Komponente, damit die Restzeit läuft, ohne das ganze Studio jede Sekunde neu zu zeichnen.
import { useEffect, useState, type CSSProperties } from 'react'
import { api } from '../api'
import { remainingSeconds, useJob, useNow } from '../flow/jobs'
import { fmtLeft } from '../flow/time'
import { t } from '../i18n'

export function ExportProgress({ id, progress, stage, preset, onError }: {
  id: string
  progress: number
  stage: string
  /** Name der Vorlage für den Hinweis */
  preset: string
  onError: (message: string) => void
}) {
  const job = useJob(id)
  const now = useNow(true)
  const [ask, setAsk] = useState(false)
  useEffect(() => {
    if (!ask) return
    const timer = window.setTimeout(() => setAsk(false), 4000)
    return () => window.clearTimeout(timer)
  }, [ask])
  const pct = Math.round(progress * 100)
  const left = job && progress < 0.99 ? fmtLeft(remainingSeconds(job, null, now)) : ''
  const cancel = () => {
    if (!ask) {
      setAsk(true)
      return
    }
    setAsk(false)
    api.cancelJob(id).catch((e: any) => onError(String(e.message ?? e)))
  }
  return (
    <span className="st-gen st-exp" title={[preset, `${pct} %`, left, stage].filter(Boolean).join(' · ')}
      style={{ '--sf-p': `${Math.round(progress * 1000) / 10}%` } as CSSProperties}>
      <span className="st-gen-text" role="progressbar" aria-label={t('Export', 'Export')} aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct}>
        <span className="st-gen-num">{pct} %{left && <> · {left}</>}</span>
        {stage && <span className="st-gen-name">&nbsp;· {stage}</span>}
      </span>
      <button type="button" className={`btn small ghost st-gen-cancel${ask ? ' armed' : ''}`} onClick={cancel}
        title={t('Den laufenden Export abbrechen; die halbe Datei wird gelöscht', 'Cancel the running export; the unfinished file is deleted')}>
        {ask ? t('Wirklich abbrechen?', 'Really cancel?') : <>✕<span className="st-wide"> {t('Abbrechen', 'Cancel')}</span></>}
      </button>
    </span>
  )
}
