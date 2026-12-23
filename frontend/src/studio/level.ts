// Lautstärke im Monitor, auch über 0 dB (seit 1.9.16): Ein <video> oder <audio> lässt sich nur leiser stellen, der Regler am
// Clip geht aber bis +12 dB. Bis 1.9.15 war eine Anhebung deshalb nur im Export zu hören. Angehobene Clips laufen jetzt über
// Web Audio, alle übrigen bleiben beim Element selbst.

let ctx: AudioContext | null = null
const gains = new WeakMap<HTMLMediaElement, GainNode>()

/** Leitet das Element über einen eigenen Regler. Erst beim Abspielen: Vorher hält der Browser Web Audio an (es fehlt die
 *  Eingabe des Nutzers), und ein angeschlossenes Element bliebe stumm. */
function connect(el: HTMLMediaElement): GainNode | null {
  try {
    ctx ??= new AudioContext()
    const node = ctx.createGain()
    ctx.createMediaElementSource(el).connect(node).connect(ctx.destination)
    gains.set(el, node)
    return node
  } catch {
    return null
  }
}

/** level: 1 = unverändert, 2 = +6 dB */
export function setLevel(el: HTMLMediaElement, level: number, playing: boolean): void {
  const node = gains.get(el) ?? (playing && level > 1 ? connect(el) : null)
  if (!node) {
    el.volume = Math.max(0, Math.min(1, level))
    return
  }
  if (playing && ctx?.state === 'suspended') void ctx.resume()
  el.volume = 1
  node.gain.value = Math.max(0, level)
}
