// Vom grauen Blocking zur Filmszene, sichtbar gemacht (Nutzer 6.12.2026 abends: „der Block feature ist ein bisschen zu
// versteckt, muss erst wissen dass ich das model runterladen soll. unter generieren es als eigenen topic eintrag
// eintragen mit allen hilfe tools dafür und tipps. im studio genau so in der szene als klapp menü.“). Eine Hilfe für
// beide Orte, in vier Schritten: das Modell (laden, Lizenz), ein Blocking-Video (Beispiel, Blender-Skript, Anleitung),
// Charakterblätter und der Prompt (Vorlage, Tipps). Die Felder selbst (Layout-Video, Referenzbilder, Prompt) bleiben
// dort, wo sie schon sind: unter Generieren im Weg „Layout/Blocking“, im Studio an der Szene.
import { useState } from 'react'
import { api, type Asset, type ModelInfo } from '../api'
import type { Downloads } from '../downloads'
import { ModelNeed } from '../flow/ModelNeed'
import { getLang, t } from '../i18n'

/** MiniMax H3 Referenz (Ref2VA) nimmt das Blocking als <Video 1> und die Charakterblätter als <Picture 1> … */
export const BLOCKING_WORKFLOW = 'minimax_h3_ref2va'

/** Beispiel und Skript liegen in frontend/public/blocking (gleich wie docs/blocking im öffentlichen Repo) */
const EXAMPLE_URL = '/blocking/blocking_v3.mp4'
const SCRIPT_URL = '/blocking/fold_blocking_v3.py'
const DOC_URL = 'https://github.com/Mantux775/NVAI-open/blob/main/docs/BLOCKING.md'
const DOC_URL_DE = 'https://github.com/Mantux775/NVAI-open/blob/main/docs/de/BLOCKING.md'

/** Prompt-Vorlage nach dem Beispiel (docs/BLOCKING.md); Eckige Klammern sind zum Ersetzen */
export const BLOCKING_TEMPLATE = 'Realistic live-action cinematic look, shot on 35 mm film in deep focus, everything sharp '
  + 'from the people to the far end of the scene. [Place, time of day and light.] Exactly two people [walk side by side '
  + 'away from the camera]: on the left the man from <Picture 2>, with exactly his face, hair and clothing, who is the '
  + 'charcoal grey figure in <Video 1>; on the right the woman from <Picture 1>, with exactly her face, hair and '
  + 'clothing, who is the red figure in <Video 1>. [What happens, as in the blocking, with the ground, buildings and '
  + 'objects it moves.] The camera [follows them from behind, then tilts smoothly upward]. Follow only the camera path, '
  + 'the timing and the motion of <Video 1>, never its look. Audio: [footsteps, the place, the loud sounds of the event].'

/** Kann das Modell ein Blocking nehmen? MiniMax H3 Referenz immer, LTX-2.5 mit der Layout-To-Render-LoRA */
export function takesBlocking(m?: ModelInfo): boolean {
  return !!m && (m.workflow === BLOCKING_WORKFLOW || (m.family === 'ltx25' && !!m.features?.layout))
}

/** Das beste geladene Modell für ein Blocking: MiniMax H3 Referenz, sonst LTX-2.5 mit Layout-LoRA */
export function blockingModel(models: ModelInfo[]): ModelInfo | undefined {
  const ok = models.filter((m) => m.kind === 'video' && m.installed && m.usable !== false)
  return ok.find((m) => m.workflow === BLOCKING_WORKFLOW)
    ?? ok.find((m) => m.family === 'ltx25' && m.recommended && !!m.features?.layout)
    ?? ok.find((m) => m.family === 'ltx25' && !!m.features?.layout)
}

interface Props {
  models: ModelInfo[]
  downloads?: Downloads
  /** das gewählte Modell (Generieren) bzw. das der Szene (Studio) */
  selected?: ModelInfo
  onPickModel: (id: string) => void
  /** das Beispiel-Blocking ist hochgeladen: als Layout-Video setzen */
  onGuide: (a: Asset) => void
  onPrompt: (text: string) => void
  /** steht schon ein Prompt da (die Vorlage ersetzt ihn) */
  hasPrompt: boolean
  onShowModels?: () => void
  /** Studio: Ordner des Projekts für das Beispiel */
  folder?: string | null
  /** schmal (Studio-Eigenschaften) */
  compact?: boolean
}

export function BlockingGuide({ models, downloads, selected, onPickModel, onGuide, onPrompt, hasPrompt, onShowModels,
  folder, compact }: Props) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const refs = models.filter((m) => m.workflow === BLOCKING_WORKFLOW && m.usable !== false)
  const refReady = refs.find((m) => m.installed)
  const refMissing = refReady ? undefined : refs.find((m) => m.recommended) ?? refs.find((m) => m.partially_installed) ?? refs[0]
  const ltx = models.find((m) => m.family === 'ltx25' && m.installed && m.usable !== false && !!m.features?.layout)
  const usingRef = selected?.workflow === BLOCKING_WORKFLOW
  const usingLtx = selected?.family === 'ltx25' && !!selected.features?.layout
  const doc = getLang() === 'de' ? DOC_URL_DE : DOC_URL

  const useExample = async () => {
    setError(null)
    setBusy(true)
    try {
      const res = await fetch(EXAMPLE_URL)
      if (!res.ok) throw new Error(`${res.status}`)
      const file = new File([await res.blob()], 'blocking_v3.mp4', { type: 'video/mp4' })
      onGuide(await api.upload(file, folder || undefined))
    } catch (e) {
      setError(t(`Beispiel nicht geladen: ${e instanceof Error ? e.message : String(e)}`,
        `Example not loaded: ${e instanceof Error ? e.message : String(e)}`))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className={compact ? 'blocking-guide compact' : 'blocking-guide'}>
      {/* Der Satz in Generieren und Studio, darunter die vier Schritte zugeklappt (Nutzer 13.12.2026: „unter dem Satz …
          die 4 punkte als aufklappmenü sein, standard zugeklappt“) */}
      <p className="blocking-lead">
        {t('Eine grobe graue Animation gibt Kamera und Bewegung vor, je Person ein Charakterblatt, wer zu sehen ist, '
          + 'und MiniMax H3 macht daraus die Filmszene.',
        'A rough grey animation sets the camera and the motion, one character sheet per person sets who is seen, '
          + 'and MiniMax H3 turns it into the film shot.')}
      </p>
      <details className="blocking-more">
        <summary>
          {t('Die 4 Schritte: Modell, Blocking-Video, Charakterblätter, Prompt', 'The 4 steps: model, blocking video, character sheets, prompt')}
          {!refReady && refs.length > 0 && <span className="warn-text"> · {t('Modell fehlt', 'model missing')}</span>}
        </summary>
        <ol className="blocking-steps">
          <li>
            <b>{t('Modell', 'Model')}</b>
            {refReady ? (
              <div className="small">
                {usingRef ? '✓ ' : ''}{refReady.name}{usingRef ? t(' ist gewählt.', ' is selected.') : t(' ist geladen.', ' is downloaded.')}
                {!usingRef && (
                  <> <button type="button" className="link-btn" onClick={() => onPickModel(refReady.id)}>{t('Wählen', 'Select')}</button></>
                )}
              </div>
            ) : refMissing && downloads ? (
              <ModelNeed model={refMissing} downloads={downloads} compact={compact} onShowModels={onShowModels}
                why={t('nimmt das Blocking als <Video 1> und die Charakterblätter', 'takes the blocking as <Video 1> and the character sheets')}
                alternative={ltx} onUseAlternative={ltx ? () => onPickModel(ltx.id) : undefined} />
            ) : refMissing ? (
              <div className="small">
                {t(`${refMissing.name} fehlt: unter „Modelle“ laden.`, `${refMissing.name} is missing: download it under "Models".`)}
                {onShowModels && <> <button type="button" className="link-btn" onClick={onShowModels}>{t('Zu den Modellen', 'To the models')}</button></>}
              </div>
            ) : (
              <div className="small muted">
                {t('MiniMax H3 rechnet auf dieser Karte nicht. LTX-2.5 nimmt ein Blocking mit der Layout-To-Render-LoRA.',
                  'MiniMax H3 does not run on this card. LTX-2.5 takes a blocking with the Layout-To-Render LoRA.')}
              </div>
            )}
            {refs.length > 0 && (
              <div className="warn-text small">
                {t('Lizenz: In der EU, in Großbritannien, Südkorea und den USA nur mit eigener Lizenz von MiniMax, auch privat.',
                  'License: in the EU, the UK, South Korea and the USA only with a separate license from MiniMax, private use included.')}
              </div>
            )}
            {ltx && !usingRef && !usingLtx && refReady && (
              <div className="small muted">
                {t(`Auch ${ltx.name} nimmt ein Blocking, mit einem Startbild statt Charakterblättern.`,
                  `${ltx.name} takes a blocking too, with a start image instead of character sheets.`)}{' '}
                <button type="button" className="link-btn" onClick={() => onPickModel(ltx.id)}>{t('Wählen', 'Select')}</button>
              </div>
            )}
            {usingLtx && (
              <div className="small muted">
                {t('LTX-2.5 nimmt das Blocking als Layout und ein Startbild für Look und Licht; Charakterblätter nimmt nur MiniMax H3 Referenz.',
                  'LTX-2.5 takes the blocking as a layout and a start image for look and light; only MiniMax H3 Reference takes character sheets.')}
              </div>
            )}
          </li>
          <li>
            <b>{t('Blocking-Video', 'Blocking video')}</b>
            <div className="small">
              {t('Graue Klötze und Gliederpuppen, etwa aus Blender, 24 fps, so lang wie die Szene (bis 15 s). Jede Person '
                + 'eine kräftige Farbe, flach anfangen, Kamera und Bewegung in glatten Kurven.',
              'Grey blocks and jointed mannequins, for example from Blender, 24 fps, as long as the shot (up to 15 s). '
                + 'One strong color per person, start flat, camera and motion in smooth curves.')}
            </div>
            <div className="blocking-tools">
              <button type="button" className="btn small" disabled={busy} onClick={useExample}>
                {busy ? t('lädt …', 'loading …') : t('Beispiel nehmen (faltende Straße, 8 s)', 'Use the example (folding street, 8 s)')}
              </button>
              <a className="btn small ghost" href={SCRIPT_URL} download="fold_blocking_v3.py"
                title={t('Baut und rendert das Beispiel in Blender: blender --background --python fold_blocking_v3.py -- <Ordner>',
                  'Builds and renders the example in Blender: blender --background --python fold_blocking_v3.py -- <folder>')}>
                {t('Blender-Skript', 'Blender script')}
              </a>
              <a className="btn small ghost" href={doc} target="_blank" rel="noreferrer">{t('Anleitung', 'Guide')}</a>
            </div>
            {error && <div className="warn-text small">{error}</div>}
          </li>
          <li>
            <b>{t('Charakterblätter', 'Character sheets')}</b>
            <div className="small">
              {usingLtx
                ? t('Mit LTX-2.5 ein Startbild wählen, das Look und Figuren zeigt.', 'With LTX-2.5 choose a start image that shows the look and the characters.')
                : t('Je Person ein Blatt: „＋ Charakterblatt erstellen“ bei den Referenzbildern malt Nahaufnahme und vier '
                  + 'Ansichten und rechnet die kleinen Gesichter nach (rund 3 min je Blatt). Für Personen in mehreren Szenen '
                  + 'besser eine Charakterkarte mit „Blatt zusammensetzen“. Reihenfolge = <Picture 1>, <Picture 2> …',
                'One sheet per person: "＋ Create character sheet" at the reference images paints a close-up and four views '
                  + 'and recomputes the small faces (about 3 min per sheet). For people in several scenes a character card '
                  + 'with "Compose sheet" is better. Order = <Picture 1>, <Picture 2> …')}
            </div>
          </li>
          <li>
            <b>{t('Prompt', 'Prompt')}</b>
            <div className="blocking-tools">
              <button type="button" className="btn small" onClick={() => onPrompt(BLOCKING_TEMPLATE)}>
                {hasPrompt ? t('Vorlage einsetzen (ersetzt den Prompt)', 'Insert template (replaces the prompt)') : t('Vorlage einsetzen', 'Insert template')}
              </button>
            </div>
            <ul className="small">
              <li>{t('Jede Person an ihre Puppenfarbe binden: „the woman from <Picture 1> … who is the red figure in <Video 1>“.',
                'Bind each person to their mannequin color: "the woman from <Picture 1> … who is the red figure in <Video 1>".')}</li>
              <li>{t('Die Zahl nennen („exactly two people“), sonst kommen Passanten dazu.', 'Name the number ("exactly two people"), or passers-by join in.')}</li>
              <li>{t('Was sich verformt, braucht Boden: Dächer, Straßen, parkende Autos ausdrücklich nennen.',
                'What deforms needs ground: name roofs, streets and parked cars explicitly.')}</li>
              <li>{t('„deep focus“ hält auch das Ferne scharf.', '"deep focus" keeps the far part sharp too.')}</li>
              <li>{t('Fehlt <Video 1> im Prompt, hängt NVAI-open an, dass nur Kamera, Timing und Bewegung aus dem Blocking kommen.',
                'If <Video 1> is missing from the prompt, NVAI-open adds that only camera, timing and motion come from the blocking.')}</li>
            </ul>
          </li>
        </ol>
      </details>
      <p className="small muted">
        {t('Die Zeit steht am Knopf „Generieren“; das Blocking braucht gut doppelt so lange wie ein Clip ohne. 1920 × 1088 passt auf 16 GB nur für rund 3 s; Hochskalieren ist kein Ersatz (rundet Kanten, erfindet bei Bewegung Inhalte).',
          'The time is on the “Generate” button; the blocking takes a good twice as long as a clip without it. On 16 GB 1920 × 1088 only fits for about 3 s; upscaling is no substitute (it rounds edges and invents content in motion).')}
      </p>
    </div>
  )
}
