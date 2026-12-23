// Fehlertext eines Auftrags (seit 1.9.16): Der erste Absatz sagt, was los ist und was hilft; was das Programm selbst
// meldete, liegt darunter unter „Einzelheiten“ (server/nvai/failure.py trennt beides mit einer Leerzeile).
import { t } from '../i18n'

/** [Satz, Einzelheiten]. Aufträge von vor 1.9.16 tragen noch „RuntimeError: …“ davor. */
export function errorParts(text: string): [string, string] {
  const clean = text.replace(/^(?:[a-z_]\w*\.)*[A-Z]\w*(?:Error|Exception): (?=\S)/, '')
  const cut = clean.search(/\n\s*\n/)
  if (cut < 0) return [clean, '']
  return [clean.slice(0, cut).trim(), clean.slice(cut).trim()]
}

export function ErrorText({ text }: { text: string }) {
  const [head, detail] = errorParts(text)
  return (
    <>
      {head}
      {detail && (
        <details className="err-more">
          <summary>{t('Einzelheiten', 'Details')}</summary>
          <pre>{detail}</pre>
        </details>
      )}
    </>
  )
}
