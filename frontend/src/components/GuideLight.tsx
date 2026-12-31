// Guide Light (seit 1.15.0; Nutzer 31.12.2026: „Das ist unser Guide Light, es soll zur Orientierung helfen. in der Zukunft
// kommen noch ein paar mehr davon rein.“): ein weicher weißer Punkt, der kurz neben einem Feld aufleuchtet, das jetzt dran ist.
// Er kommt groß und diffus (20 px), zieht sich auf 7 px zusammen, bleibt kurz und blendet langsam aus. Er verschiebt nichts,
// fängt keine Klicks und erscheint nur nach einem Anlass, nie von allein.
//
// Ein neues Licht: <GuideLight id="…" /> neben die Beschriftung setzen und beim Anlass guideLight('…') aufrufen.
import { useEffect, useRef, useState } from 'react'

/** So lange wartet ein Wunsch auf sein Feld, falls die Ansicht erst noch aufgeht (ms) */
const WAIT_MS = 6000

const wanted = new Map<string, number>()
const lights = new Set<() => void>()

/** Das Licht mit dieser Kennung einmal aufleuchten lassen */
export function guideLight(id: string): void {
  wanted.set(id, performance.now())
  lights.forEach((look) => look())
}

export function GuideLight({ id }: { id: string }) {
  const [run, setRun] = useState(0)
  const dot = useRef<HTMLSpanElement>(null)
  useEffect(() => {
    const look = () => {
      const at = wanted.get(id)
      if (at === undefined) return
      wanted.delete(id)
      if (performance.now() - at < WAIT_MS) setRun((n) => n + 1)
    }
    look()
    lights.add(look)
    return () => { lights.delete(look) }
  }, [id])
  // Das Feld kann aus der Ansicht gerollt sein: hinholen, sonst leuchtet es ungesehen
  useEffect(() => { if (run) dot.current?.scrollIntoView({ block: 'nearest' }) }, [run])
  return run ? <span key={run} ref={dot} className="guide-light" aria-hidden="true" onAnimationEnd={() => setRun(0)} /> : null
}
