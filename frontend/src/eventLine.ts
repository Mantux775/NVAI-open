import { useCallback, useEffect, useRef, useState } from 'react'

/** Ereignisse des Servers der Reihe nach an die Panels geben (seit 1.9.16). Treffen zwei dicht hintereinander ein (ein Auftrag
 *  ist fertig, der nächste beginnt), fasst React sie zu einem Rendern zusammen: Ein einfacher Zustand verlöre das erste, das
 *  Ergebnis erschiene erst später. Hier kommt das nächste erst dran, wenn die Effekte der Panels (Kinder vor Eltern) das vorige
 *  gesehen haben. `replaces`: ein noch wartendes Ereignis, das ein neueres überflüssig macht (Fortschritt desselben Auftrags). */
export function useEventLine<T>(replaces?: (waiting: T, next: T) => boolean): [T | null, (e: T) => void] {
  const [current, setCurrent] = useState<T | null>(null)
  const line = useRef<T[]>([])  // line[0] ist gerade bei den Panels
  const rule = useRef(replaces)
  rule.current = replaces
  const push = useCallback((e: T) => {
    const q = line.current
    if (q.length > 1 && rule.current?.(q[q.length - 1], e)) q[q.length - 1] = e
    else q.push(e)
    if (q.length === 1) setCurrent(e)
  }, [])
  useEffect(() => {
    if (current === null) return
    line.current.shift()
    if (line.current.length) setCurrent(line.current[0])
  }, [current])
  return [current, push]
}
