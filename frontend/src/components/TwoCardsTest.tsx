// Beide Karten kurz zusammen testen (seit 1.17.1): Die Hauptkarte malt ein Bild, und gleichzeitig spricht die zweite einen Satz.
// Als Frage zu Beginn des Einrichtungsassistenten (ask) und als Angebot unter „Modelle“ → „Deine Hardware“, sobald die zweite mitrechnet.
import { useEffect, useRef, useState } from 'react'
import { api, type GpuInfo, type Job } from '../api'
import { useEstimates, totalSeconds } from '../flow/estimate'
import { fmtSpan } from '../flow/time'
import { getLang, t } from '../i18n'
import { shortCard, useGpusChanged } from './GpuPicker'

export interface TwoCardsInfo {
  /** Kurznamen: die Karte, die rechnet, und die zweite */
  main: string
  other: string
  /** die zweite rechnet mit und spricht die Stimmen */
  helps: boolean
  /** Aufgaben fest auf mehrere Karten verteilt: dann hilft sie nicht mit */
  fixed: boolean
  /** Bild- und Sprachmodell sind da, beide Karten lassen sich testen */
  ready: boolean
  image: string | null
  /** Qwen3-TTS ist da: Die Stimme lässt sich beschreiben, Chatterbox kann das nicht */
  described: boolean
}

/** Groß genug, um mitzurechnen (gpu.SECOND_MIN_GB) */
export const canHelp = (g: GpuInfo) => g.vendor === 'nvidia' && g.vram_total_mb >= 7.5 * 1024

async function look(): Promise<TwoCardsInfo | null> {
  const [r, health] = await Promise.all([api.gpus(), api.health()])
  const fixed = new Set(Object.values(r.assignment)).size > 1
  const second = r.second
  let main = r.gpus.find((g) => g.index === r.assignment.image)
  let other = second?.available ? r.gpus.find((g) => g.index === second.card) : undefined
  if (fixed) {  // der Server nennt dann keine zweite Karte; mit „Automatisch“ wäre es die stärkste neben der Hauptkarte
    main = r.gpus.find((g) => g.strongest) ?? r.gpus[0]
    other = r.gpus.filter((g) => g !== main && canHelp(g)).sort((a, b) => b.vram_total_mb - a.vram_total_mb)[0]
  }
  if (!second || !main || !other || main.vendor !== 'nvidia') return null
  const image = health.active_models.image
  const voices = second.voice?.ready ?? []
  return {
    main: shortCard(main, r.gpus), other: shortCard(other, r.gpus), fixed, image,
    helps: second.on && second.uses?.voice !== false,
    ready: !!image && (second.available ? voices.length > 0 : !!health.active_models.speech),
    described: second.available ? voices.includes('Qwen3-TTS') : !!health.active_models.speech?.startsWith('qwen3-tts'),
  }
}

/** Die zwei Karten im Rechner; null ohne eine, die mitrechnen kann. refresh: neu nachsehen, etwa nach einem Download */
export function useTwoCards(refresh = 0): TwoCardsInfo | null {
  const [info, setInfo] = useState<TwoCardsInfo | null>(null)
  const load = () => { look().then(setInfo).catch(() => { /* älterer Server ohne /api/gpus */ }) }
  useEffect(load, [refresh])
  useGpusChanged(load)
  return info
}

/** „Automatisch“: Die stärkste Karte rechnet, und die zweite rechnet mit, auch wenn sie vorher ganz abgewählt war */
export async function shareCards(): Promise<void> {
  let r = await api.gpus()
  if (!r.auto) {
    await api.setGpus({ auto: true })
    r = await api.gpus()
  }
  if (r.second?.available && !r.second.on) await api.setGpus({ second: true })
}

const over = (j: Job) => j.status === 'done' || j.status === 'error' || j.status === 'cancelled'
const seconds = (j: Job) => Math.max(1, Math.round((j.finished_at ?? 0) - (j.started_at ?? 0)))
const PICTURE = { prompt: 'A photograph of a red apple on a wooden table in soft morning light.', width: 1024, height: 1024, batch_size: 1 }  // ohne Seed: derselbe käme beim zweiten Mal fertig aus dem Zwischenspeicher
/** Der Satz, den die zweite Karte spricht: deutsch oder englisch, die kann jedes Sprachmodell */
const spoken = () => (getLang() === 'de'
  ? { text: 'Hallo! Ich spreche auf der zweiten Karte, während die erste ein Bild malt.', language: 'de' as const, voice: 'eine freundliche, klare Frauenstimme, etwa dreißig, ruhiges Tempo' }
  : { text: 'Hi! I am speaking on the second card while the first one paints a picture.', language: 'en' as const, voice: 'a friendly, clear female voice, about thirty, calm pace' })

interface Run { voice: Job; picture: Job; image?: string; sound?: string }

export function TwoCardsTest({ info, ask = false, onBusy, onRun, onNo }: {
  info: TwoCardsInfo
  /** als Frage mit „Jetzt nicht“ (Einrichtungsassistent) */
  ask?: boolean
  /** es wird eingeschaltet und getestet (true) und ist vorbei (false) */
  onBusy?: (busy: boolean) => void
  /** beide Aufträge sind unterwegs */
  onRun?: () => void
  onNo?: () => void
}) {
  const { main, other, helps, fixed, ready } = info
  const [busy, setBusy] = useState(false)
  const [run, setRun] = useState<Run | null>(null)
  const [on, setOn] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const alive = useRef(true)
  useEffect(() => {
    alive.current = true
    return () => { alive.current = false }
  }, [])
  const s = spoken()
  const voice = { text: s.text, language: s.language, seed: 1, ...(info.described ? { voice: s.voice } : {}) }
  const times = useEstimates(ready && !run ? [{ kind: 'txt2img', params: { ...PICTURE, model_id: info.image } }, { kind: 'tts', params: voice }] : null,
    `${ready} ${info.image} ${helps} ${!!run}`)
  const took = Math.max(0, ...(times ?? []).map((x) => totalSeconds(x) ?? 0))
  const span = took < 55 ? fmtSpan(took) : `${Math.round(took / 60)} min`

  const start = async () => {
    setBusy(true)
    setRun(null)
    setError(null)
    onBusy?.(true)
    try {
      const h = await api.health()
      if (h.current_job || h.second_job || h.queue_depth > 0) {
        throw new Error(t('Gerade rechnet noch ein Auftrag. Danach noch einmal versuchen.', 'A job is still running. Please try again afterwards.'))
      }
      if (!helps) {
        if (fixed) await shareCards()
        const { second } = await api.gpus()
        if (second?.available && (!second.on || second.uses?.voice === false)) await api.setGpus({ second: second.on ? { voice: true } : true })
        setOn(true)
        if (!ready || !second?.voice?.ready.length) return
      }
      const gpu = await api.gpuCheck()  // neben einem Spiel oder einem anderen KI-Programm sagte der Test nichts
      if (!gpu.free) throw new Error(`${gpu.text}. ${t('Danach noch einmal testen.', 'Please test again afterwards.')}`)
      // Der Satz zuerst: Stimmen spricht immer die zweite Karte, und ein Bild von MOSS-Image nähme sonst gleich beide
      const first = await api.generateSpeech(voice)
      const second = await api.generateImage({ ...PICTURE, model_id: info.image })
      const now: Run = { voice: first, picture: second }
      onRun?.()
      const url = (id: string, kind: string) => api.jobAssets(id).then((l) => l.find((x) => x.kind === kind)?.url).catch(() => undefined)
      while (alive.current) {
        setRun({ ...now })
        if (over(now.voice) && over(now.picture)) break
        await new Promise((r) => setTimeout(r, 1000))
        now.voice = over(now.voice) ? now.voice : await api.job(first.id).catch(() => now.voice)
        now.picture = over(now.picture) ? now.picture : await api.job(second.id).catch(() => now.picture)
        if (now.voice.status === 'done') now.sound ??= await url(first.id, 'audio')
        if (now.picture.status === 'done') now.image ??= await url(second.id, 'image')
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      if (alive.current) setBusy(false)
      onBusy?.(false)
    }
  }

  const row = (card: string, what: string, j: Job) => (
    <div className="two-try-row">
      <b>{card}</b>
      <span>{what}</span>
      {j.status === 'done' ? <span className="ok-text">{t(`✓ fertig in ${seconds(j)} s`, `✓ done in ${seconds(j)} s`)}</span>
        : over(j) ? <span className="error">{j.error || t('abgebrochen', 'cancelled')}</span>
          : <span className="muted">{j.status === 'queued' ? t('wartet …', 'waiting …') : j.stage || `${Math.round(j.progress * 100)} %`}</span>}
    </div>
  )
  const fine = !!run && run.voice.status === 'done' && run.picture.status === 'done'
  const helped = !!run && run.voice.params.second_card === true
  const both = helped && (run?.voice.started_at ?? 0) < (run?.picture.finished_at ?? 0) && (run?.picture.started_at ?? 0) < (run?.voice.finished_at ?? 0)

  return (
    <div className={ask ? 'two-try ask' : 'two-try'}>
      <b className="two-try-title">{run ? t('Beide Karten im Test', 'Testing both cards')
        : !ask ? t('Beide Karten zusammen testen', 'Test both cards together')
        : helps || on ? t('Zwei Grafikkarten: Beide zusammen testen?', 'Two graphics cards: test them together?')
          : t(`Zwei Grafikkarten: Soll die ${other} mitrechnen?`, `Two graphics cards: should the ${other} help out?`)}</b>
      {!run && (ready || !on) && (
        <p>
          {!helps && !on && (fixed ? t('Gerade sind die Aufgaben fest verteilt, deshalb hilft sie nicht mit. ', 'The tasks are assigned permanently at the moment, so it does not help out. ')
            : t('Gerade ruht sie. ', 'It is resting at the moment. '))}
          {ready ? t(`Die ${main} malt ein Bild, und gleichzeitig spricht die ${other} einen Satz.`, `The ${main} paints a picture while the ${other} speaks a sentence.`)
            : t(`Sie nimmt der ${main} Arbeit ab, sobald mehrere Aufträge warten.`, `It takes work off the ${main} as soon as several jobs are waiting.`)}
          {ready && took > 0 && ' ' + t(`Das dauert rund ${span}.`, `This takes about ${span}.`)}
        </p>
      )}
      {run && (
        <div className="two-try-run">
          <div className="two-try-rows">
            {row(main, t('ein Bild', 'a picture'), run.picture)}
            {row(other, t('ein Satz', 'a sentence'), run.voice)}
            {run.sound && <audio controls src={run.sound} />}
            {fine && (both ? <p className="ok-text">{t('✓ Beide Karten haben gleichzeitig gerechnet.', '✓ Both cards computed at the same time.')}</p>
              : helped ? <p className="ok-text">{t('✓ Beide Karten haben gerechnet.', '✓ Both cards computed.')}</p>
                : <p className="warn-text">{t(`Diesmal hat die ${main} beides gerechnet. Auf der ${other} läuft ein anderes Programm, oder der Arbeitsspeicher ist gerade knapp.`,
                  `This time the ${main} computed both. Another program is running on the ${other}, or system memory is short right now.`)}</p>)}
            {fine && helped && ask && <p className="muted">{t(`Das passiert von selbst, zum Beispiel wenn mehrere Clips warten. Was die ${other} übernimmt, steht unter „Modelle“ → „Deine Hardware“.`,
              `This happens by itself, for example when several clips are waiting. What the ${other} takes on is under “Models” → “Your hardware”.`)}</p>}
          </div>
          {run.image && <img src={run.image} alt={t('Das Testbild', 'The test picture')} />}
        </div>
      )}
      {on && !ready && !run && !busy && !error && (
        <p className="ok-text">{t(`✓ Die ${other} rechnet ab jetzt mit. Testen kannst du es, sobald ein Bildmodell und eine Sprecherstimme geladen sind.`,
          `✓ The ${other} helps out from now on. You can test it once an image model and a voice model are downloaded.`)}</p>
      )}
      {error && <p className="error">{error}</p>}
      {(ready || !on) && (
        <div className="flow-row">
          {!busy && (
            <button type="button" className={run ? 'btn small' : 'btn small primary'} onClick={start}>
              {run ? t('Noch einmal testen', 'Test again') : !ask ? t('Jetzt testen', 'Test now')
                : helps || on ? t('Ja, testen', 'Yes, test them') : ready ? t('Ja, einschalten und testen', 'Yes, switch it on and test') : t('Ja, einschalten', 'Yes, switch it on')}
            </button>
          )}
          {busy && <span className="muted small">{t('Test läuft …', 'Test is running …')}</span>}
          {ask && !busy && !run && !on && <button type="button" className="btn small" onClick={onNo}>{t('Jetzt nicht', 'Not now')}</button>}
        </div>
      )}
    </div>
  )
}
