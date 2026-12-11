// Gesichter in Startbildern (seit 1.9.1, Nutzer 9.12.2026: „stelle sicher, dass andere user solche probleme nicht
// begegnen“): Der Server misst jedes neue Bild (meta.faces, Augenabstand auf 1080 Zeilen). Unter 40 px zerfiel das Gesicht
// im Video, sobald sich der Kopf bewegte (Music Clip 10.12.: 34 px, 2 von 2), Nachrechnen unter 30 px machte es schief
// (e09/e15). Von mehreren Startbild-Varianten nimmt das Studio deshalb die mit dem größten Hauptgesicht, wenn die erste
// darunter liegt.
import type { Asset } from '../api'

/** wie studio.CHECK_SMALL_FACE: darunter zerfiel das Gesicht, sobald sich der Kopf bewegte */
export const SMALL_FACE = 40

/** Augenabstand des größten Gesichts (px bei 1080 Zeilen); null = nicht gemessen oder kein Gesicht */
export function mainEyes(a: Asset | undefined): number | null {
  const fs = a?.meta?.faces?.faces
  return Array.isArray(fs) && fs.length ? Number(fs[0].eyes_1080) : null
}

/** Variante fürs Startbild: die erste, außer ihr Hauptgesicht ist zu klein und eine andere hat ein größeres */
export function bestStart(variants: Asset[]): Asset | undefined {
  const first = variants[0]
  const e = mainEyes(first)
  if (!first || e === null || e >= SMALL_FACE) return first
  let best = first
  for (const v of variants.slice(1)) {
    const ev = mainEyes(v)
    if (ev !== null && ev > (mainEyes(best) ?? 0)) best = v
  }
  return best
}
