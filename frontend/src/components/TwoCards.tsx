import { Fragment, useEffect, useState } from 'react'
import { api, type SecondCard, type SecondUse } from '../api'
import { decimal, t } from '../i18n'
import { shortCard, useGpusChanged } from './GpuPicker'

/** Gemessen am 31.12.2026 und 1.1.2027 mit RTX 5060 Ti 16 GB und RTX 4060 8 GB, beide Karten gegen die RTX 5060 Ti allein (notizen/zwei-karten.md). */
const MEASURED = { clips: ['6:18', '7:31'], minimax: ['11:02', '16'], jobs: ['2:38', '3:17'], text: ['4:05', '4:17'], voice: '3', split: ['69', '89'] }

const FOLD = 'nvai.twoCards'

/**
 * Zwei Grafikkarten (seit 1.16.0; Nutzer 31.12.2026: „integriere die multigpu auswahl in dem Ram Menü … und unter Modellen bei der
 * HArdware, es soll sinnvolle auswahl geben wie clips parallel rechen, modelle aufteilen (sprach model in die kleine GPU)“). Steht im
 * Klappmenü der zweiten Karte und mit Messwerten (full) unter „Deine Hardware“, beide zum Auf- und Zuklappen (Nutzer 1.1.2027): dort
 * anfangs offen, weil das Menü genau dafür da ist, hier zu. Gilt sofort, auch während ein Auftrag läuft.
 */
export function TwoCards({ full = false }: { full?: boolean }) {
  const [second, setSecond] = useState<SecondCard | null>(null)
  const [open] = useState(() => { try { return full ? false : localStorage.getItem(FOLD) !== 'zu' } catch { return !full } })
  const [main, setMain] = useState('')
  const [card, setCard] = useState('')
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const load = () => api.gpus().then((r) => {
    setSecond(r.second?.available && r.second.uses ? r.second : null)
    const first = r.gpus.find((g) => g.index === r.assignment.image)
    setMain(first ? shortCard(first, r.gpus) : 'GPU')
    const other = r.gpus.find((g) => g.index === r.second?.card)
    setCard(other ? shortCard(other, r.gpus) : 'GPU')
  }).catch(() => { /* älterer Server ohne /api/gpus */ })
  useEffect(() => { load() }, [])
  useGpusChanged(load)
  const missing = second?.text?.missing ?? null
  const tela = second?.clips?.missing ?? null  // rechnet dort MiniMax-Clips
  useEffect(() => {  // lädt die kleine Fassung gerade: nachsehen, bis sie da ist
    if (!loading) return
    if (!missing) { setLoading(false); return }
    const id = window.setInterval(load, 5000)
    return () => window.clearInterval(id)
  }, [loading, missing])
  useEffect(() => {
    if (!tela?.loading) return
    const id = window.setInterval(load, 3000)
    return () => window.clearInterval(id)
  }, [tela?.loading])

  if (!second?.uses) return null
  const uses = second.uses

  const run = async (what: () => Promise<unknown>) => {
    setBusy(true)
    setError(null)
    try {
      await what()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  const every: { use: SecondUse; title: string; text: string; measured: string; hidden?: boolean }[] = [
    {
      use: 'clips',
      title: t('Clips parallel rechnen', 'Compute clips in parallel'),
      text: t(`Die ${card} dekodiert fertige LTX-2.5-Clips, während die ${main} schon den nächsten rechnet.`,
        `The ${card} decodes finished LTX-2.5 clips while the ${main} already computes the next one.`)
        + (second.clips ? ' ' + t('Clips von MiniMax H3 rechnet sie ganz.', 'It computes MiniMax H3 clips completely.') : ''),
      measured: t(`Gemessen mit RTX 5060 Ti und RTX 4060: vier Clips in 1080p in ${MEASURED.clips[0]} statt ${MEASURED.clips[1]} Minuten.`,
        `Measured with an RTX 5060 Ti and an RTX 4060: four 1080p clips in ${MEASURED.clips[0]} instead of ${MEASURED.clips[1]} minutes.`)
        + (second.clips ? ' ' + t(`Drei Clips von MiniMax H3 in ${MEASURED.minimax[0]} statt rund ${MEASURED.minimax[1]} Minuten.`,
          `Three MiniMax H3 clips in ${MEASURED.minimax[0]} instead of about ${MEASURED.minimax[1]} minutes.`) : ''),
    },
    {
      use: 'jobs',
      title: t('Bilder und Ton nebenher', 'Images and sound alongside'),
      text: t('Bilder, Musik, Geräusche und „Prompt ausbauen“ warten nicht auf ein langes Video. Die kleinere Karte bekommt nur, was dort früher fertig ist.',
        'Images, music, sounds and “Expand prompt” do not wait for a long video. The smaller card only gets what is finished sooner there.'),
      measured: t(`Gemessen: ein Clip und vier Bilder in ${MEASURED.jobs[0]} statt ${MEASURED.jobs[1]} Minuten.`,
        `Measured: one clip and four images in ${MEASURED.jobs[0]} instead of ${MEASURED.jobs[1]} minutes.`),
    },
    {
      use: 'text',
      title: t(`Sprachmodell auf die ${card}`, `Language model on the ${card}`),
      text: t(`Sie baut die Prompts für FLUX 3 und MOSS-Image aus, auch schon den nächsten. Das Bildmodell bleibt dabei auf der ${main} geladen.`,
        `It expands the prompts for FLUX 3 and MOSS-Image, already the next one too. The image model stays loaded on the ${main}.`),
      measured: t(`Gemessen: fünf Bilder von MOSS-Image mit neuen Prompts in ${MEASURED.text[0]} statt ${MEASURED.text[1]} Minuten.`,
        `Measured: five MOSS-Image images with new prompts in ${MEASURED.text[0]} instead of ${MEASURED.text[1]} minutes.`),
    },
    {
      use: 'voice',
      hidden: !second.voice?.ready.length,
      title: t(`Sprecherstimmen auf der ${card}`, `Voices on the ${card}`),
      text: t(`Sie spricht jede Zeile, auch während die ${main} ein Video rechnet. Das Modell dort bleibt geladen.`,
        `It speaks every line, even while the ${main} computes a video. The model there stays loaded.`),
      measured: t(`Gemessen: rund ${MEASURED.voice} Sekunden je Zeile, auch neben einem laufenden Video.`,
        `Measured: about ${MEASURED.voice} seconds per line, even beside a running video.`),
    },
    {
      use: 'split',
      hidden: !second.split?.ready.length,
      title: t('MOSS-Image auf beiden Karten', 'MOSS-Image on both cards'),
      text: t(`Jede Karte rechnet einen Teil von jedem Schritt, solange die ${card} nichts anderes zu tun hat. Bei gleichem Seed können Einzelheiten anders ausfallen.`,
        `Each card computes a part of every step, as long as the ${card} has nothing else to do. With the same seed, small details can turn out differently.`),
      measured: t(`Gemessen: ein Bild in der vorgewählten Größe in ${MEASURED.split[0]} statt ${MEASURED.split[1]} Sekunden. Das erste dauert rund 14 Sekunden länger, weil dafür ein eigenes ComfyUI startet.`,
        `Measured: one image at the preset size in ${MEASURED.split[0]} instead of ${MEASURED.split[1]} seconds. The first one takes about 14 seconds longer, because a ComfyUI of its own starts for it.`),
    },
  ]
  const rows = every.filter((r) => !r.hidden && uses[r.use] !== undefined)
  const on = rows.filter((r) => uses[r.use]).length

  return (
    <details className={full ? 'gpu-tasks hw-fold two-cards-fold' : 'gpu-tasks two-cards-fold'} open={open}
      onToggle={(e) => { if (!full) try { localStorage.setItem(FOLD, e.currentTarget.open ? 'auf' : 'zu') } catch { /* privates Fenster */ } }}>
      <summary>{on ? t(`Zwei Karten: Die ${card} rechnet mit`, `Two cards: the ${card} helps out`) : t(`Zwei Karten: Die ${card} ruht`, `Two cards: the ${card} is resting`)}
        {on > 0 && on < rows.length && <span className="muted">{t(` · ${on} von ${rows.length}`, ` · ${on} of ${rows.length}`)}</span>}</summary>
      <div className={full ? 'two-cards full' : 'two-cards'}>
      {rows.map((r) => (
        <Fragment key={r.use}>
          <label className="gpu-pop-switch">
            <input type="checkbox" checked={uses[r.use]} disabled={busy}
              onChange={(e) => run(() => api.setGpus({ second: { [r.use]: e.target.checked } }))} />
            <span>
              <b>{r.title}</b>
              <span className="muted small">{r.text}{full && r.measured ? ` ${r.measured}` : ''}</span>
            </span>
          </label>
          {r.use === 'clips' && uses.clips && tela && (
            <div className="two-cards-missing small">
              <span>{t(`Für MiniMax auf der ${card} fehlt noch das Programm tela. Die ${main} rechnet weiter wie bisher.`,
                `For MiniMax on the ${card} the program tela is still missing. The ${main} keeps computing as before.`)}</span>
              <button type="button" className="btn small" disabled={busy || tela.loading}
                onClick={() => run(async () => { await api.setEngine({ install: 'tela' }); await load() })}>
                {tela.loading ? t('lädt …', 'downloading …') : t(`Laden (${tela.size_mb} MB)`, `Download (${tela.size_mb} MB)`)}
              </button>
              {tela.error && <div className="engine-error">{tela.error}</div>}
            </div>
          )}
          {r.use === 'text' && uses.text && missing && (
            <div className="two-cards-missing small">
              <span>{t(`FLUX 3 braucht dafür eine kleinere Fassung seines Sprachmodells, die ganz in die ${card} passt.`,
                `For this, FLUX 3 needs a smaller version of its language model that fits into the ${card} completely.`)}</span>
              <button type="button" className="btn small" disabled={busy || loading}
                onClick={() => run(async () => { await api.downloadModel(missing.model_id, false, null); setLoading(true) })}>
                {loading ? t('lädt …', 'downloading …') : t(`Laden (${decimal(String(missing.size_gb))} GB)`, `Download (${missing.size_gb} GB)`)}
              </button>
            </div>
          )}
        </Fragment>
      ))}
      {full && (
        <p className="muted small">{t('Ein einzelner Clip wird dadurch nicht schneller, eine Reihe schon: Leg alles auf einmal in die Schlange. Ihren Speicher legen zwei Karten nicht für ein Modell zusammen.',
          'A single clip does not get faster, a series does: put everything into the queue at once. Two cards do not pool their memory for one model.')}</p>
      )}
      {error && <div className="engine-error">{error}</div>}
      </div>
    </details>
  )
}
