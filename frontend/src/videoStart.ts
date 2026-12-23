// Welche Videomodelle ein Startbild brauchen oder nehmen; gemeinsam für den Reiter „Generieren“ und die Eigenschaften
// einer Videoszene im Studio (Feld „Startbild“ seit 0.5.27).

import type { ModelInfo } from './api'

/** „required“: ohne Startbild läuft das Modell nicht; „optional“: es nimmt eines, wenn gewählt; null: es nimmt keins.
 *  Was gilt, sagt der Server je Modell (workflows.start_use → features.start_image). */
export function startImageUse(m: Pick<ModelInfo, 'features'>): 'required' | 'optional' | null {
  return m.features?.start_image ?? null
}
