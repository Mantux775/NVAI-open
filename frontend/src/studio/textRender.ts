// Textblöcke der Textspur in der Vorschau (seit 1.9.0). Dieselbe Rechnung wie der Export (studio_render.text_state und
// render_text_block): Keys linear je Wert, Ein- und Ausblendung mit derselben Kurve, Maße als Anteil der Bildhöhe bzw.
// der Schriftgröße. Die Vorschau zeichnet mit CSS, der Export mit PIL; beide setzen die Mitte des Blocks auf x/y und
// drehen positiv im Uhrzeigersinn.
import type { CSSProperties } from 'react'
import { TPS, type StudioProject, type StudioText, type StudioTextKey } from '../api'

export const TEXT_KEY_FIELDS = ['x', 'y', 'scale', 'opacity', 'rotation'] as const
export type TextKeyField = (typeof TEXT_KEY_FIELDS)[number]

export interface TextState {
  x: number
  y: number
  scale: number
  opacity: number
  rotation: number
  /** Schreibmaschine: so viele Zeichen sind zu sehen (null = alle) */
  chars: number | null
}

const easeOut = (p: number) => 1 - (1 - Math.min(1, Math.max(0, p))) ** 3

/** Werte aus Block und Keys zur Zeit (Ticks auf der Zeitleiste), ohne Ein-/Ausblendung: Grundlage fürs Ziehen. */
export function keyedState(x: StudioText, time: number): TextState {
  const local = time - x.start
  const st: TextState = { x: x.x ?? 0.5, y: x.y ?? 0.5, scale: 1, opacity: x.opacity ?? 1, rotation: 0, chars: null }
  const keys = x.keys ?? []
  for (const f of TEXT_KEY_FIELDS) {
    const ks = keys.filter((k) => k[f] != null)
    if (!ks.length) continue
    let v = ks[ks.length - 1][f] as number
    if (local <= ks[0].at) v = ks[0][f] as number
    else if (local < ks[ks.length - 1].at) {
      for (let i = 0; i + 1 < ks.length; i++) {
        const a = ks[i]
        const b = ks[i + 1]
        if (a.at <= local && local <= b.at) {
          const u = (local - a.at) / Math.max(1, b.at - a.at)
          v = (a[f] as number) + ((b[f] as number) - (a[f] as number)) * u
          break
        }
      }
    }
    st[f] = v
  }
  return st
}

/** Zustand zur Zeit (Ticks) samt Ein-/Ausblendung; null = der Block ist dann nicht zu sehen. */
export function textState(x: StudioText, time: number): TextState | null {
  const local = time - x.start
  if (local < 0 || local >= x.duration) return null
  const st = keyedState(x, time)
  const chars = [...(x.text ?? '')].length
  for (const [an, amount] of [[x.anim_in, local / TPS], [x.anim_out, (x.duration - local) / TPS]] as const) {
    const kind = an?.kind ?? 'none'
    const secs = an?.seconds ?? 0
    if (kind === 'none' || secs <= 0 || amount >= secs) continue
    const f = easeOut(amount / secs)
    if (kind === 'type' && an === x.anim_in) {
      st.chars = Math.round(chars * f)
      continue
    }
    st.opacity *= f
    if (kind === 'slide_up') st.y += (1 - f) * 0.08
    else if (kind === 'slide_down') st.y -= (1 - f) * 0.08
    else if (kind === 'slide_left') st.x += (1 - f) * 0.12
    else if (kind === 'slide_right') st.x -= (1 - f) * 0.12
    else if (kind === 'zoom') st.scale *= 0.6 + 0.4 * f
    else if (kind === 'pop') st.scale *= 1 + 0.3 * (1 - f)
  }
  return st
}

function rgba(hex: string | undefined, alpha: number): string {
  const h = (hex || '#ffffff').replace('#', '')
  const n = (i: number) => parseInt(h.slice(i, i + 2), 16) || 0
  return `rgba(${n(0)}, ${n(2)}, ${n(4)}, ${Math.max(0, Math.min(1, alpha))})`
}

/** Sichtbarer Text (Großbuchstaben, Schreibmaschine) wie im Export. */
export function visibleText(x: StudioText, st: TextState): string {
  let text = x.text ?? ''
  if (x.uppercase) text = text.toUpperCase()
  if (st.chars !== null) text = [...text].slice(0, st.chars).join('')
  return text
}

/** CSS für den Block. Schriftgröße in cqh: Das Elternelement ist ein Container in Bildgröße (st-text-layer). */
export function textStyle(x: StudioText, st: TextState): { outer: CSSProperties; inner: CSSProperties } {
  const box = x.box
  const sh = x.shadow
  const stroke = x.stroke
  const ls = x.letter_spacing ?? 0
  const outer: CSSProperties = {
    left: `${st.x * 100}%`,
    top: `${st.y * 100}%`,
    transform: `translate(-50%, -50%) rotate(${st.rotation}deg) scale(${st.scale})`,
    opacity: Math.min(1, st.opacity),
    fontSize: `${(x.size ?? 0.08) * 100}cqh`,
    fontFamily: `"${x.font}", sans-serif`,
    fontWeight: x.bold ? 700 : 400,
    fontStyle: x.italic ? 'italic' : 'normal',
    color: x.color,
    textAlign: x.align,
    lineHeight: x.line_height ?? 1.15,
  }
  if (box?.on && box.opacity > 0) {
    outer.background = rgba(box.color, box.opacity)
    outer.padding = `${box.pad}em`
    outer.borderRadius = `${box.radius}em`
  }
  const inner: CSSProperties = { letterSpacing: ls ? `${ls}em` : undefined, marginRight: ls ? `${-ls}em` : undefined }
  if (sh?.on && sh.opacity > 0) {
    // PIL weicht mit GaussianBlur(Radius = Standardabweichung) weich, CSS mit dem doppelten Wert
    inner.textShadow = `${sh.dx}em ${sh.dy}em ${2 * sh.blur}em ${rgba(sh.color, sh.opacity)}`
  }
  if (stroke?.width > 0) {
    // PIL legt die Kontur ganz nach außen, CSS halb nach innen: doppelt so breit und hinter die Füllung
    inner.WebkitTextStroke = `${2 * stroke.width}em ${stroke.color}`
    inner.paintOrder = 'stroke fill'
  }
  return { outer, inner }
}

/** Textspuren von unten nach oben (T1 unten) mit Ebenen-Nummer; ausgeblendete fehlen. */
export function visibleTexts(p: StudioProject, time: number): { x: StudioText; st: TextState; layer: number }[] {
  const hidden = new Set(p.tracks.filter((tr) => tr.kind === 'text' && tr.hidden).map((tr) => tr.id))
  const out: { x: StudioText; st: TextState; layer: number }[] = []
  for (const x of p.texts ?? []) {
    if (hidden.has(x.track) || !(x.text ?? '').trim()) continue
    const st = textState(x, time)
    if (st && st.opacity > 0.003) out.push({ x, st, layer: Number(x.track.slice(1)) || 1 })
  }
  return out.sort((a, b) => a.layer - b.layer || a.x.start - b.x.start)
}

/** Hat der Block Keys für diesen Wert? Dann setzt Ziehen einen Key am Abspielkopf statt den Grundwert zu ändern. */
export const keyed = (x: StudioText, f: TextKeyField) => (x.keys ?? []).some((k: StudioTextKey) => k[f] != null)

export const TEXT_ANIM_LABEL: Record<string, [string, string]> = {
  none: ['Keine', 'None'],
  fade: ['Blende', 'Fade'],
  slide_up: ['Gleiten von unten', 'Slide from below'],
  slide_down: ['Gleiten von oben', 'Slide from above'],
  slide_left: ['Gleiten von rechts', 'Slide from the right'],
  slide_right: ['Gleiten von links', 'Slide from the left'],
  zoom: ['Zoom', 'Zoom'],
  pop: ['Aufploppen', 'Pop'],
  type: ['Schreibmaschine (nur Einblenden)', 'Typewriter (in only)'],
}

export const TEXT_PRESET_LABEL: Record<string, [string, string]> = {
  clean: ['Clean', 'Clean'],
  title: ['Titel', 'Title'],
  subtitle: ['Untertitel', 'Subtitle'],
  lower_third: ['Bauchbinde', 'Lower third'],
  credits: ['Abspann', 'Credits'],
  typewriter: ['Schreibmaschine', 'Typewriter'],
}
