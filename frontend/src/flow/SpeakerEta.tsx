// Wie lange das Modell für „jemand im Bild spricht eine Aufnahme“ auf dieser Karte braucht: geschätzt für die Länge der
// Szene. Bis 1.13.0 stand dort ein fester Faktor („sechs- bis zwölfmal so lange“); gegen LTX-2.5 in 1920 × 1088 waren
// es gemessen 2,5-mal.
import type { ModelInfo } from '../api'
import { t } from '../i18n'
import { totalSeconds, useEstimates } from './estimate'
import { fmtEta } from './time'

export function SpeakerEta({ model, seconds }: { model: ModelInfo; seconds: number }) {
  const frames = Math.max(25, Math.min(481, Math.round(seconds * 24)))
  const items = [{ kind: 'txt2video', params: { model_id: model.id, width: 1280, height: 704, frames } }]
  const eta = fmtEta(totalSeconds(useEstimates(items, `${model.id}|${frames}`)?.[0]))
  return <>{eta ? t(`, hier ${eta}`, `, ${eta} here`) : t(', rechnet deutlich länger', ', takes much longer')}</>
}
