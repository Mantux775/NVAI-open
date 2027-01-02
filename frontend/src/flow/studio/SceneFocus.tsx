// Konzept „NVAI im Fluss“, Bildschirm E (seit 0.5.42): Szene im Fokus. Oben der Zustand mit dem passenden Knopf (fehlt,
// wartet, rechnet, wählen, veraltet), darunter Modell und Weg, dann nur die Zusätze, die das Modell kann; die Aktionen
// stehen fest unten, statt mit langen Eigenschaften nach unten zu wandern. Die Felder selbst (Startbild, Endbild,
// Layout, Prompt …) bleiben in studio/Inspector.tsx, Seltenes dort unter „Feineinstellung“.

import { useEffect, useRef, useState, type ReactNode } from 'react'
import type { LoraRef, ModelInfo, StudioProject, StudioScene, StudioTakeCheck } from '../../api'
import { voiceMismatch } from '../../components/AssetView'
import { ErrorText } from '../../components/ErrorText'
import { locale, t } from '../../i18n'
import { CompareStage, comparableMedia, type CompareItem } from '../../components/CompareStage'
import { VideoStill } from '../../components/VideoStill'
import { KernelBadge, KernelNote, kernelsOf, kernelsTitle } from '../../components/ownKernels'
import { RemoteTag } from '../../components/RemoteGpu'
import { currentPhase, decoding, isActive, remainingSeconds, useJob, useNow } from '../jobs'
import { ModelNeed } from '../ModelNeed'
import { fmtLeft } from '../time'
import { decimal } from '../../studio/time'
import { useViewerKeys } from '../../studio/viewerKeys'
import { takeSeed } from './estimates'
import {
  chainApart, chainTarget, loadedAlternative, missingModel, modelNotHere, noDfrWay, sceneBefore, sceneFacts, sceneModel, sceneNum, sceneRef, versionThere,
  isDrafting, loraShort, needsChoice, projectLooks, usesDfr, usesRefine, WAY_ORDER, waysFor, wayOf, type SceneFlow, type SceneState, type Way, cropRun,
} from './logic'

const WAY_LABEL: Record<Way, string> = {
  text: t('Nur Text', 'Text only'),
  start: t('Startbild', 'Start image'),
  chain: t('Anschluss', 'Chain'),
  loop: t('Schleife', 'Loop'),
  ends: t('Start und Ende', 'Start and end'),
  layout: t('Layout/Blocking', 'Layout/Blocking'),
}

const WAY_HINT: Record<Way, string> = {
  text: t('Das Modell erfindet das erste Bild aus dem Prompt.', 'The model invents the first frame from the prompt.'),
  start: t('Der Clip beginnt mit einem Bild; so sieht eine Figur in jeder Einstellung gleich aus.', 'The clip begins with an image, so a character looks the same in every shot.'),
  chain: t('Beginnt mit dem Ende der Szene davor; mit LTX-2.5 mit deren letzter Sekunde, beim Übernehmen überblendet.', 'Begins with the end of the scene before; with LTX-2.5 with its last second, crossfaded on conform.'),
  loop: t('Endet wieder im Startbild. Nur mit ruhiger Kamera; Wasser und Rauch stehen dann still.', 'Ends with the start image again. Only with a calm camera; water and smoke then stand still.'),
  ends: t('Start- und Endbild halten Kamera und Gesicht.', 'Start and end image hold camera and face.'),
  layout: t('Ein grobes Layout-Video gibt Kamera und Bewegung vor, das Startbild Look und Licht.', 'A rough layout video sets camera and motion, the start image look and light.'),
}

/** Wege ohne DFR; nur LTX-2.5 hat DFR, bei den anderen Modellen steht davon nichts da */
const NO_DFR = new Set<Way>(['loop', 'ends', 'layout'])

// ------------------------------------------------------------------------------------------------- Kopf

/** Titel im Kopf, direkt bearbeitbar; gilt beim Verlassen oder mit Enter wie die übrigen Felder */
function InlineTitle({ value, placeholder, onCommit }: { value: string; placeholder: string; onCommit: (v: string) => void }) {
  const [v, setV] = useState(value)
  const committed = useRef<string | null>(null)
  useEffect(() => {
    setV(value)
    committed.current = null
  }, [value])
  const commit = () => {
    if (v !== value && v !== committed.current) {
      committed.current = v
      onCommit(v)
    }
  }
  // Verschwindet der Kopf vor dem Verlassen des Feldes (andere Szene gewählt), den Titel noch an seine Szene geben
  const latest = useRef({ v, value, onCommit })
  latest.current = { v, value, onCommit }
  useEffect(() => () => {
    const { v: cur, value: orig, onCommit: to } = latest.current
    if (cur !== orig && cur !== committed.current) to(cur)
  }, [])
  return (
    <input className="sf-title" value={v} placeholder={placeholder} aria-label={t('Titel', 'Title')}
      onChange={(e) => setV(e.target.value)} onBlur={commit}
      onKeyDown={(e) => e.key === 'Enter' && (e.target as HTMLInputElement).blur()} />
  )
}

export function SceneHead({ p, s, state, onTitle }: {
  p: StudioProject; s: StudioScene; state: SceneState; onTitle: (v: string) => void
}) {
  return (
    <h3 className="sf-head">
      <span className="sf-num">{s.lane === 'video' ? sceneRef(p, s.id) : sceneNum(p, s.id)} ·</span>
      <InlineTitle value={s.title} placeholder={t('Titel', 'Title')} onCommit={onTitle} />
      <span className={`flow-chip ${state.tone}`}>{state.label}</span>
    </h3>
  )
}

// ------------------------------------------------------------------------------------------- Zustand oben

/** Fortschritt des laufenden Auftrags: Phase, Balken, Restzeit (aus der Auftragsliste, sonst aus dem Live-Feed) */
function RunNote({ jobId, fallback, expected, what }: { jobId?: string; fallback: number | null; expected: number | null; what?: string }) {
  const job = useJob(jobId)
  const now = useNow(!!job && isActive(job))
  const phase = job ? currentPhase(job) : null
  const pct = Math.max(0, Math.min(100, Math.round((job ? job.progress : fallback ?? 0) * 100)))
  const left = job ? remainingSeconds(job, expected, now) : null
  const label = phase === 'queue' ? t('Wartet auf die GPU', 'Waiting for the GPU')
    : phase === 'prepare' ? t('Bereitet vor', 'Preparing')
      : phase === 'start' ? t('Rechner startet (ComfyUI)', 'Engine starts (ComfyUI)')
        : phase === 'load' ? t('Modell lädt', 'Model loads')
          : phase === 'save' ? t('Speichert', 'Saving')
            : job?.step && decoding(job.stage) ? t(`Rechnet · Bilder dekodieren · Schritt ${job.step.n} von ${job.step.of}`, `Computing · decoding the frames · step ${job.step.n} of ${job.step.of}`)
            : job?.step && job.step.pass ? t(`Rechnet · Durchgang ${job.step.pass.n} von ${job.step.pass.of} · Schritt ${job.step.n} von ${job.step.of}`, `Computing · pass ${job.step.pass.n} of ${job.step.pass.of} · step ${job.step.n} of ${job.step.of}`)
            : job?.step ? t(`Rechnet · Schritt ${job.step.n} von ${job.step.of}`, `Computing · step ${job.step.n} of ${job.step.of}`)
              : t(`Rechnet · ${pct} %`, `Computing · ${pct} %`)
  return (
    <div className="flow-note small sf-run" aria-live="polite">
      <div className="sf-run-line">
        <span>{what ? `${what}: ` : ''}{label}{phase === 'run' && <KernelBadge stage={job?.stage} />}</span>
        <span className="sf-run-left">{fmtLeft(left)}</span>
      </div>
      <div className="flow-bar"><i style={{ width: `${!job || phase === 'run' ? pct : phase === 'save' ? 100 : 0}%` }} /></div>
    </div>
  )
}

export function StateNote({ p, s, state, model, eta, expected, flow, onGenerate, onWay, onPick, update }: {
  p: StudioProject
  s: StudioScene
  state: SceneState
  model?: ModelInfo
  /** „≈ 1:50“ für Erzeugen bzw. Neu rechnen */
  eta: string
  /** geschätzte Rechenzeit ohne Start und Laden (Sekunden) für die Restzeit */
  expected: number | null
  flow?: SceneFlow
  onGenerate: () => void
  /** Weg wechseln; beim Anschluss mit der Szene, an die er gehen soll */
  onWay: (w: Way, chainTo?: string | null) => void
  /** einen anderen Take wählen (der fertige Clip zu einem Entwurf) */
  onPick?: (assetId: string) => void
  update: (fields: Record<string, unknown>) => void
}) {
  const withEta = (label: string, e: string) => (e ? `${label} · ${e}` : label)
  switch (state.key) {
    case 'running':
      return <RunNote jobId={s.jobs[s.jobs.length - 1]} fallback={flow?.progressOf(s) ?? null} expected={expected} />
    case 'start_running': {
      const run = flow?.startRuns[s.id]
      return <RunNote jobId={run?.job ?? cropRun(s)} fallback={null} expected={null}
        what={run?.extend ? t('Startbild erweitern', 'Extending the start image') : t('Startbild', 'Start image')} />
    }
    case 'waiting': {
      const src = p.scenes.find((x) => x.id === s.waiting_for)
      const ref = sceneRef(p, s.waiting_for)
      return (
        <p className="flow-note small">
          {s.lane === 'voice'
            ? t(`Wartet auf den Take von ${ref}: Er gibt die Stimme vor.`, `Waiting for the take of ${ref}: it sets the voice.`)
            : src?.lane === 'voice'
              ? t(`Wartet auf den Satz von ${ref}: Diese Szene spricht ihn.`, `Waiting for the line of ${ref}: this scene speaks it.`)
              : t(`Wartet auf ${ref}: Diese Szene beginnt mit deren Ende.`, `Waiting for ${ref}: this scene begins with its ending.`)}
        </p>
      )
    }
    case 'chain_wait':
      return (
        <p className="flow-note small">
          {t(`Schließt an ${sceneRef(p, s.chain_from)} an, die noch kein Video hat. „Erzeugen“ rechnet erst sie, dann diese.`,
            `Continues ${sceneRef(p, s.chain_from)}, which has no video yet. "Generate" renders it first, then this one.`)}
        </p>
      )
    case 'error':
      return (
        <div className="flow-note warn small">
          <b>{t('Fehler', 'Error')}:</b> {s.take && !p.assets[s.take]
            ? t('Die Datei des gewählten Takes wurde gelöscht oder verschoben. Unten einen anderen Take wählen oder neu erzeugen.', 'The file of the chosen take was deleted or moved. Choose another take below or generate again.')
            : <ErrorText text={s.error ?? ''} />}
          <div className="flow-row sf-note-actions">
            <button type="button" className="btn small" onClick={onGenerate}>{withEta(t('Erneut versuchen', 'Try again'), eta)}</button>
          </div>
        </div>
      )
    case 'cancelled':
      return (
        <div className="flow-note warn small">
          {t('Der letzte Auftrag wurde abgebrochen.', 'The last job was cancelled.')}
          <div className="flow-row sf-note-actions">
            <button type="button" className="btn small" onClick={onGenerate}>{withEta(t('Neu erzeugen', 'Generate again'), eta)}</button>
          </div>
        </div>
      )
    case 'stale': {
      const st = s.stale!
      const text = st.why === 'take'
        ? t(`${sceneRef(p, st.source)} hat einen neuen Take. Diese Szene schließt daran an und beginnt noch mit dem alten Ende.`,
          `${sceneRef(p, st.source)} has a new take. This scene continues from it and still begins with the old ending.`)
        : st.reason
      return (
        <div className="flow-note warn small" role="status">
          {text}
          <div className="flow-row sf-note-actions">
            <button type="button" className="btn small primary" onClick={onGenerate}>{withEta(t('Neu rechnen', 'Render again'), eta)}</button>
            <button type="button" className="btn small" onClick={() => update({ params: { chain_keep: { take: s.take, source: st.take } } })}
              title={t('Den Hinweis für genau diesen Take nicht mehr zeigen (Strg+Z holt ihn zurück)', 'Stop showing this notice for exactly this take (Ctrl+Z brings it back)')}>
              {t('So lassen', 'Keep as is')}
            </button>
          </div>
        </div>
      )
    }
    case 'seam': {
      const sm = s.seam!
      return (
        <div className="flow-note warn small" role="status">
          {t(`Am Übergang von ${sceneRef(p, s.chain_from)} springt das Bild sichtbar: ${sm.step.toLocaleString(locale(), { maximumFractionDigits: 1 })} % Bildwechsel, ${sm.jump.toLocaleString(locale(), { maximumFractionDigits: 1 })}-mal so viel wie die übrige Bewegung im Clip. Ein neuer Take mit anderem Seed hält meist besser.`,
            `At the seam from ${sceneRef(p, s.chain_from)} the picture jumps visibly: ${sm.step.toLocaleString(locale(), { maximumFractionDigits: 1 })} % change, ${sm.jump.toLocaleString(locale(), { maximumFractionDigits: 1 })} times the other motion in the clip. A new take with another seed usually holds better.`)}
          <div className="flow-row sf-note-actions">
            <button type="button" className="btn small primary" onClick={onGenerate}>{withEta(t('Neu rechnen', 'Render again'), eta)}</button>
            <button type="button" className="btn small" onClick={() => update({ params: { seam_keep: s.take } })}
              title={t('Den Hinweis für genau diesen Take nicht mehr zeigen (Strg+Z holt ihn zurück)', 'Stop showing this notice for exactly this take (Ctrl+Z brings it back)')}>
              {t('So lassen', 'Keep as is')}
            </button>
          </div>
        </div>
      )
    }
    case 'choose': {
      const i = s.takes.indexOf(s.take ?? '')
      return (
        <div className="flow-note small">
          {t(`${s.takes.length} Takes: unten den besten wählen; der gewählte kommt in den Schnitt.`,
            `${s.takes.length} takes: choose the best one below; the chosen one goes into the edit.`)}
          <div className="flow-row sf-note-actions">
            <button type="button" className="btn small" onClick={() => update({ params: { take_ok: s.take } })}>
              {t(`Take ${takeLetter(i)} behalten`, `Keep take ${takeLetter(i)}`)}
            </button>
          </div>
        </div>
      )
    }
    case 'sound_missing':
      return <p className="flow-note warn small">{t('Dieses Modell bewegt den Mund zu einer Aufnahme: unter „Vorlagen und Ton“ einen Satz der Sprecherstimme oder eine Aufnahme wählen.',
        'This model moves the mouth to a recording: choose a line of the narrator voice or a recording under "References and sound".')}</p>
    case 'start_missing':
      // Steht seit 1.11.0 allein im Feld „Startbild“ darunter (StartImage): Der Hinweis hier oben hatte denselben Knopf noch einmal
      // und schob beim Speichern des Prompts alles nach unten
      return null
    case 'chain_apart': {
      // Seit sich Szenen in der Kartenreihe umordnen lassen: Der Anschluss bleibt, die Naht passt aber nicht mehr
      const src = chainApart(p, s)
      const before = sceneBefore(p, s)
      const ref = sceneRef(p, src?.id)
      const canStart = !!model && waysFor(model, false).includes('start')
      return (
        <div className="flow-note warn small">
          {s.take
            ? t(`${ref} liegt nicht mehr direkt vor dieser Szene. Der Take beginnt mit deren Ende; im Schnitt passt die Naht so nicht.`,
              `${ref} is no longer directly before this scene. The take begins with its ending; in the edit the seam does not fit like this.`)
            : t(`${ref} liegt nicht mehr direkt vor dieser Szene; ein neuer Take begänne trotzdem mit deren Ende.`,
              `${ref} is no longer directly before this scene; a new take would still begin with its ending.`)}
          <div className="flow-row sf-note-actions">
            {before && before.id !== src?.id && before.kind === 'video' && (
              <button type="button" className="btn small" onClick={() => onWay('chain', before.id)}>
                {t(`Anschluss an ${sceneNum(p, before.id)}`, `Chain to ${sceneNum(p, before.id)}`)}
              </button>
            )}
            {canStart && !!s.chain_from && !s.chain_marker && (
              <button type="button" className="btn small" onClick={() => onWay('start')}>{t('Startbild statt Anschluss', 'Start image instead')}</button>
            )}
          </div>
        </div>
      )
    }
    case 'done': {
      // Entwurf und Final (Nutzer 27.11.2026: „so anpassen, dass es dem user vorgeschlagen wird“): Ein Take im
      // Entwurfsformat bekommt den Vorschlag, ihn final zu rechnen (Knopf „⇧ Final“ unten). Ob er einer ist, sagt der
      // Server am Take selbst (seit 1.9.16; vorher zählte die Einstellung der Szene)
      const draft = s.final
      const done = draft?.done && s.takes.includes(draft.done) ? draft.done : null
      // Gesicht nachrechnen als vorgeschlagene Routine (Nutzer 28.11.2026): Szenen, zu denen ein Foto der Person
      // bekannt ist (studio.scene_face: gemerkt, Referenz, Herkunft des Startbilds, Anschluss) und deren Take noch
      // nicht nachgerechnet ist. Nicht bei Sprache im Video: Das Gesicht kommt aus einem Bild, der Mund stünde still.
      // ein sprechendes Foto spricht immer (seit 1.8.1, face.talking)
      const speaks = s.kind === 'video' && (!!s.params?.audio_from || !!s.face?.talking || /["„“”«»]/.test(s.prompt ?? ''))
      // erst am fertigen Clip: im Entwurf ist das Gesicht noch klein und wird beim Fertigrechnen ohnehin neu gezeichnet
      const person = !!s.face?.photo && !s.face.done && !speaks && (!draft || !!draft.set)
      const polish = !!s.finalize && !s.finalize.done && !s.finalize.why
      if (!draft && !person && !polish) return null
      return (
        <div className="flow-note small">
          {draft?.why && <p>{draft.why}</p>}
          {draft && !draft.set && !draft.why && !draft.done && <p>{t(`Entwurf: Bewegung, Kamera und Ton sind schon die des fertigen Clips; Gesichter und Feines werden erst im Final scharf. Passt er, unten „⇧ Final“: derselbe Clip in ${draft.width} × ${draft.height}.`,
            `Draft: motion, camera and sound are already those of the finished clip; faces and fine detail only become sharp in the final. If it fits, "⇧ Final" below: the same clip at ${draft.width} × ${draft.height}.`)}</p>}
          {draft?.done && <p>{t('Zu diesem Entwurf gibt es schon den fertigen Clip.', 'The finished clip for this draft already exists.')}</p>}
          {done && onPick && (
            <div className="flow-row sf-note-actions">
              <button type="button" className="btn small" onClick={() => onPick(done)}>{t('Fertigen Clip nehmen', 'Use the finished clip')}</button>
            </div>
          )}
          {draft?.set && !draft.why && <p>{t(`Entwurf. Passt der Take, unten „⇧ Final“ rechnen: ${draft.width} × ${draft.height}, gleicher Seed. Kleine Gesichter brauchen das Finalformat (im Entwurf fehlen ihnen die Pupillen).`,
            `Draft. If the take fits, render "⇧ Final" below: ${draft.width} × ${draft.height}, same seed. Small faces need the final size (in the draft their pupils are missing).`)}</p>}
          {polish && <p>{t('Ist der Take abgenommen, unten „◆ Finalisieren“: feinere Haut, Haare und Stoffe mit den vollen Stufen von NVIDIAs Refiner, Bewegung, Lippen und Ton bleiben (neuer Take).',
            'Once the take is approved, "◆ Finalize" below: finer skin, hair and fabric with the full steps of NVIDIA’s refiner; motion, lips and sound stay (a new take).')}</p>}
          {person && <p>{s.face?.drawn
            ? t('Weicht das Gesicht von der Charakterkarte ab: unten „☺ Gesicht nachrechnen“ (neuer Take, das Gesicht aus der Karte). Nur für Clips ohne Sprechen: der Mund bewegt sich danach nicht.',
              'If the face drifts from the character card: "☺ Recompute face" below (a new take, the face from the card). Only for clips without speech: the mouth no longer moves afterwards.')
            : t('Weicht das Gesicht vom Foto ab oder fehlen Pupillen: unten „☺ Gesicht nachrechnen“ (neuer Take, das Gesicht aus dem Originalfoto). Nur für Clips ohne Sprechen: der Mund bewegt sich danach nicht.',
              'If the face drifts from the photo or pupils are missing: "☺ Recompute face" below (a new take, the face from the original photo). Only for clips without speech: the mouth no longer moves afterwards.')}</p>}
        </div>
      )
    }
    case 'end_missing':
      return <p className="flow-note warn small">{t('Endbild fehlt: unten ein Bild wählen.', 'The end image is missing: choose an image below.')}</p>
    case 'layout_missing':
      return <p className="flow-note warn small">{t('Layout-Video fehlt: unten ein Video wählen.', 'The layout video is missing: choose a video below.')}</p>
    default:
      return null
  }
}

// ----------------------------------------------------------------------------------------------- Modell

export function ModelLine({ s, models, active, flow, onPick, onModelClick, onShowModels }: {
  s: StudioScene
  models: ModelInfo[]
  active?: Partial<Record<string, string | null>>
  flow?: SceneFlow
  onPick: (modelId: string) => void
  /** Modell wechseln (öffnet „Feineinstellung“ mit der Auswahl) */
  onModelClick: () => void
  onShowModels?: () => void
}) {
  const missing = missingModel(s, models, active)
  const model = sceneModel(s, models, active)
  // Karte getauscht oder Projekt von einem anderen Rechner: Die Szene rechnet mit dem Modell dieser Karte, ihre Wahl bleibt
  const old = modelNotHere(s, models)
  const swapped = old && (
    <p className="muted small sf-other-card">
      {t(`Im Projekt steht „${old.name}“. Das rechnet auf dieser Karte nicht, die Szene nimmt deshalb dieses Modell.`,
        `The project names “${old.name}”. It does not compute on this card, so the scene uses this model.`)}
    </p>
  )
  const named = s.model_id && s.model_id !== model?.id ? models.find((m) => m.id === s.model_id) : undefined
  const other = versionThere(named, models) && (
    <p className="muted small sf-other-card">
      {t(`Im Projekt steht „${named?.name}“. Auf der Remote-GPU liegt das Modell in dieser Fassung, die Szene rechnet damit.`,
        `The project names “${named?.name}”. The remote GPU has the model in this version, so the scene uses it.`)}
    </p>
  )
  if (missing) {
    const alt = loadedAlternative(s, models, missing)
    if (flow?.downloads) {
      return (
        <>
          <ModelNeed model={missing} why={t('für diese Szene', 'for this scene')} downloads={flow.downloads} compact
            alternative={alt} onUseAlternative={alt ? () => onPick(alt.id) : undefined} onShowModels={onShowModels} />
          {swapped}
        </>
      )
    }
    return (
      <p className="warn-text small">
        {t(`${missing.name} ist nicht installiert:`, `${missing.name} is not installed:`)}{' '}
        {onShowModels && <button type="button" className="link-btn small" onClick={onShowModels}>{t('unter „Modelle“ laden', 'download it under “Models”')}</button>}
      </p>
    )
  }
  if (!model) return null
  const dl = flow?.downloads?.active[model.id]
  return (
    <>
      <div className="sf-model">
        <button type="button" className="flow-chip ok" onClick={onModelClick}
          title={t('Modell wechseln (unter „Feineinstellung“)', 'Change the model (under "Advanced settings")')}>
          {model.name} · {dl ? t(`lädt ${Math.round(dl.progress * 100)} %`, `downloading ${Math.round(dl.progress * 100)} %`) : t('bereit', 'ready')}
        </button>
        <RemoteTag model={model} />
        <span className="muted">{sceneFacts(s, model)}</span>
      </div>
      {swapped || other}
    </>
  )
}

// ------------------------------------------------------------------------------------------------- Weg

export function WaySeg({ p, s, model, onWay }: {
  p: StudioProject
  s: StudioScene
  model?: ModelInfo
  onWay: (w: Way, chainTo: string | null) => void
}) {
  const current = wayOf(s, model)
  const before = sceneBefore(p, s)
  const ways = waysFor(model, !!before)
  if (!ways.includes(current)) ways.push(current) // die aktuelle Wahl bleibt sichtbar, auch wenn das Modell sie nicht kann
  const marker = !!s.chain_marker
  const target = chainTarget(p, s)
  return (
    <div className="flow-seg sf-ways" role="group" aria-label={t('Weg', 'Path')}>
      {WAY_ORDER.filter((w) => ways.includes(w)).map((w) => (
        <button key={w} type="button" aria-pressed={current === w} disabled={marker && w !== current}
          title={marker && w !== current
            ? t('Der Anschluss kommt von einem Anschluss-Marker: zum Ändern den Marker verschieben oder löschen.', 'The chain comes from a chain marker: move or delete the marker to change it.')
            : WAY_HINT[w] + (model?.family === 'ltx25' && NO_DFR.has(w) ? ` ${t('Ohne DFR.', 'No DFR.')}` : '')}
          onClick={() => current !== w && onWay(w, w === 'chain' ? target : null)}>
          {w === 'chain' ? t(`Anschluss an ${sceneNum(p, target)}`, `Chain to ${sceneNum(p, target)}`) : WAY_LABEL[w]}
        </button>
      ))}
    </div>
  )
}

// ---------------------------------------------------------------------------------- Was das Modell dazu kann

function Toggle({ on, label, title, onClick }: { on: boolean; label: string; title?: string; onClick: () => void }) {
  return (
    <button type="button" className={`sf-toggle${on ? ' on' : ''}`} aria-pressed={on} title={title} onClick={onClick}>
      {label}
    </button>
  )
}

/** Schalter für das, was das Modell der Szene laut Katalog kann: DFR, Zeitlupe, 48 fps, passende LoRAs, Seed festhalten.
 *  Genaue Werte (Faktor der Zeitlupe, Stärke der LoRAs, Seed als Zahl) stehen unter „Feineinstellung“. */
export function SceneToggles({ p, s, model, models, update }: {
  p: StudioProject
  s: StudioScene
  model?: ModelInfo
  models: ModelInfo[]
  update: (fields: Record<string, unknown>) => void
}) {
  const [seedBusy, setSeedBusy] = useState(false)
  if (!model) return null
  const f = model.features ?? {}
  const q = s.params ?? {}
  const video = s.lane === 'video' && s.kind === 'video'
  const picture = s.lane === 'video'
  const ltx = video && model.family === 'ltx25'
  const way = wayOf(s, model)
  const dfr = usesDfr(s)
  const speed = Number(q.motion_speed ?? 1)
  const loras: LoraRef[] = q.loras ?? []
  const set = (fields: Record<string, unknown>) => update({ params: fields })
  // LoRAs: die der Szene und die für dieses Modell empfohlenen, die gerade passen (Zeitlupe, Schleife, Start und Ende …)
  const fitting = picture ? models.filter((m) => m.kind === 'lora' && m.installed && (model.lora_bases ?? []).includes(m.family)) : []
  const uses = new Set<string>()
  if (q.image_asset_id) uses.add('start_image')
  if (way === 'loop') uses.add('loop')
  if (way === 'ends') uses.add('end_image')
  if (speed < 1) uses.add('motion_speed')
  if (q.audio_from || q.audio_asset_id) uses.add('audio_input')
  const offered = fitting.filter((m) => (m.features?.recommended_for ?? []).includes(model.family)
    && (!m.features?.use || uses.has(m.features.use)))
  // Aussehen des Projekts (seit 1.9.15; Nutzer: „in den clips default“): von selbst an, Klick schaltet es hier ab
  const looks = picture ? projectLooks(p, s, model, models) : []
  const off: string[] = q.loras_off ?? []
  const shown = [...loras.map((l) => l.model_id), ...offered.map((m) => m.id).filter((id) => !loras.some((l) => l.model_id === id)
    && !looks.some((l) => l.model_id === id))].slice(0, 5)
  const keepSeed = async () => {
    if (q.seed != null) {
      set({ seed: null })
      return
    }
    setSeedBusy(true)
    const seed = s.take ? await takeSeed(s.take) : null
    setSeedBusy(false)
    set({ seed: seed ?? Math.floor(Math.random() * 2 ** 31) })
  }
  const items: ReactNode[] = []
  // Entwurf zuerst (seit 1.10.0): nur die erste Stufe, „⇧ Final“ rechnet daraus weiter. Steht das ganze Projekt auf „Entwurf“,
  // schaltet der Klick ihn hier ab (nur wo das Modell eine höchste Qualität hat; „Schneller“ bleibt dort ein Entwurf)
  const projectDraft = p.settings.video_quality === 'draft'
  const ownDraft = q.quality === 'draft'
  const drafting = isDrafting(s)
  const top = f.refine ? 'refine' : f.dfr ? 'dfr' : null
  if (video && f.draft_stage && !noDfrWay(way) && (!projectDraft || ownDraft || !!top)) {
    items.push(<Toggle key="draft" on={drafting} label={t('Entwurf zuerst', 'Draft first')}
      title={t('Rechnet nur die erste Stufe des Clips: Bewegung, Kamera und Ton stehen, das Bild ist noch weich. Passt er, macht „⇧ Final“ daraus genau diesen Clip in voller Größe.',
        'Computes only the first stage of the clip: motion, camera and sound are set, the picture is still soft. If it fits, "⇧ Final" turns exactly this clip into the full size.')}
      onClick={() => set({ quality: drafting ? (projectDraft ? top : null) : projectDraft ? null : 'draft' })} />)
  }
  if (ltx && f.dfr && !noDfrWay(way) && !ownDraft) {
    items.push(<Toggle key="dfr" on={dfr} label="DFR"
      title={t('Höchste Qualität: über die ganze Länge scharf, rund anderthalbfache Zeit', 'Best quality: sharp over the whole clip, about 1.5 times the time')}
      onClick={() => set(dfr ? { quality: 'standard', temporal_upscale: null } : { quality: drafting ? null : 'dfr' })} />)
  }
  if (video && f.refine && !ownDraft) {
    const best = usesRefine(s)
    items.push(<Toggle key="refine" on={best} label={t('Bestes Bild', 'Best picture')}
      title={t('Zwei Durchgänge: Bewegung und Ton in 1280 × 704, dann zeichnet NVIDIAs Refiner in 1080p nach (5,2 s in 6:35 Minuten auf einer RTX 5060 Ti). Aus: ein Durchgang in 1344 × 768',
        'Two passes: motion and sound at 1280 × 704, then NVIDIA’s refiner redraws at 1080p (5.2 s in 6:35 minutes on an RTX 5060 Ti). Off: one pass at 1344 × 768')}
      onClick={() => set({ quality: best ? 'standard' : drafting ? null : 'refine', width: null, height: null })} />)
  }
  if (ltx && f.motion_speed) {
    items.push(<Toggle key="slow" on={speed < 1}
      label={speed < 1 ? t(`Zeitlupe ${Math.round(1 / speed)}×`, `Slow motion ${Math.round(1 / speed)}×`) : t('Zeitlupe 2×', 'Slow motion 2×')}
      title={t('Echte Zeitlupe mit der LoRA „Slow Motion Control“ und einem Startbild; den Faktor stellst du unter „Feineinstellung“ ein.', 'Real slow motion with the "Slow Motion Control" LoRA and a start image; set the factor under "Advanced settings".')}
      onClick={() => set({ motion_speed: speed < 1 ? null : 0.5 })} />)
  }
  if (ltx && f.temporal_upscale && dfr) {
    items.push(<Toggle key="fps" on={!!q.temporal_upscale} label="48 fps"
      title={t('Zeitlich verdoppelt, langsamer (nur mit DFR)', 'Temporal upscale, slower (DFR only)')}
      onClick={() => set(q.temporal_upscale ? { temporal_upscale: null } : { temporal_upscale: true, ...(drafting ? {} : { quality: 'dfr' }) })} />)
  }
  for (const l of looks) {
    const m = models.find((x) => x.id === l.model_id)
    const how = l.on ? t('Klick schaltet es nur in dieser Szene ab.', 'Click to switch it off in this scene only.')
      : t('In dieser Szene abgeschaltet; Klick schaltet es wieder ein.', 'Off in this scene; click to switch it on again.')
    items.push(<Toggle key={`look-${l.model_id}`} on={l.on} label={t(`Projekt-Look: ${loraShort(m?.name ?? l.model_id)}`, `Project look: ${loraShort(m?.name ?? l.model_id)}`)}
      title={[t(`Aussehen des Projekts, Stärke ${decimal(String(l.strength))}. ${how}`,
        `The project's look, strength ${l.strength}. ${how}`), m?.best_for].filter(Boolean).join(' · ')}
      onClick={() => set({ loras_off: l.on ? [...off, l.model_id] : off.filter((x) => x !== l.model_id) })} />)
  }
  for (const id of shown) {
    const m = models.find((x) => x.id === id)
    const on = loras.some((l) => l.model_id === id)
    items.push(<Toggle key={id} on={on} label={`LoRA: ${loraShort(m?.name ?? id)}`}
      title={[m?.best_for, m?.trigger ? t(`Trigger: ${m.trigger}`, `Trigger: ${m.trigger}`) : ''].filter(Boolean).join(' · ')}
      onClick={() => set({ loras: on ? loras.filter((l) => l.model_id !== id) : [...loras, { model_id: id, strength: m?.features?.strength ?? 0.8 }] })} />)
  }
  items.push(<Toggle key="seed" on={q.seed != null} label={seedBusy ? t('Seed …', 'Seed …') : t('Seed festhalten', 'Keep the seed')}
    title={q.seed != null ? t(`Seed ${q.seed}: „Neu erzeugen“ rechnet mit demselben Zufall`, `Seed ${q.seed}: "Generate again" uses the same randomness`)
      : t('Den Seed des gewählten Takes behalten, um nur den Prompt zu ändern', 'Keep the seed of the chosen take to change only the prompt')}
    onClick={keepSeed} />)
  return (
    <div className="sf-can">
      <span className="flow-label">{t(`Was ${model.name} dazu kann`, `What ${model.name} adds`)}</span>
      <div className="flow-row sf-toggles">{items}</div>
    </div>
  )
}

// ------------------------------------------------------------------------------------------------- Takes

/** A, B, C … (ab dem 27. die Nummer) */
export const takeLetter = (i: number) => (i >= 0 && i < 26 ? String.fromCharCode(65 + i) : String(i + 1))

/** Hinweise des Prüfschritts (seit 1.9.0, studio.take_flags) als Sätze; die Laufrichtung des Hintergrunds als Angabe
 *  dazu (Fahrtrichtung erkennt die Messung nicht, so lässt sie sich mit dem Prompt vergleichen) */
export function takeCheckLines(c: StudioTakeCheck): { warn: boolean; text: string }[] {
  const n = (v: number | null | undefined, digits = 2) => (v ?? 0).toLocaleString(locale(), { maximumFractionDigits: digits })
  const where = (parts: number[] | undefined, de: boolean) => (parts ?? [])
    .map((i) => (de ? ['am Anfang', 'in der Mitte', 'am Ende'] : ['at the start', 'in the middle', 'at the end'])[i])
    .filter(Boolean).join(de ? ' und ' : ' and ')
  const out = c.flags.map((f) => {
    const warn = f.level === 'warn'
    switch (f.code) {
      case 'still': return { warn, text: t(`Bild steht fast still (${n(f.value)} px/Bild)`, `The picture barely moves (${n(f.value)} px/frame)`) }
      case 'still_part': return { warn, text: t(`Steht ${where(f.parts, true)} fast still`, `Barely moves ${where(f.parts, false)}`) }
      case 'slow_start': return { warn, text: t(`Steht ab dem Einstieg ${n(f.value, 1)} s still: im Schnitt später einsteigen oder mit längerem Vorlauf neu erzeugen (Projekt)`, `Stands still for ${n(f.value, 1)} s from the in-point: start later in the edit or generate again with a longer lead-in (project)`) }
      case 'frozen': return { warn, text: t(`${Math.round((f.value ?? 0) * 100)} % der Bildwechsel ohne jede Bewegung (eingefroren)`, `${Math.round((f.value ?? 0) * 100)} % of the frame changes without any motion (frozen)`) }
      case 'rim_still': return { warn, text: t('Hintergrund steht, nur die Bildmitte bewegt sich', 'The background stands still, only the middle moves') }
      case 'small_face': return { warn, text: t(`Gesicht klein (${n(f.value, 0)} px Augenabstand): zerfällt oft, sobald sich der Kopf bewegt; näher neu erzeugen`, `Small face (${n(f.value, 0)} px between the eyes): often falls apart as soon as the head moves; make the shot again closer`) }
      case 'tight_face': return { warn, text: t(`Gesicht knapp (${n(f.value, 0)} px Augenabstand): hält bei ruhigem Kopf, Augen genau ansehen`, `Face on the small side (${n(f.value, 0)} px between the eyes): holds while the head stays calm, look closely at the eyes`) }
      case 'side_faces': return { warn, text: t(`${f.count ?? 1} kleine Nebengesichter (ab ${n(f.value, 0)} px): im Video werden ihre Augen oft defekt`, `${f.count ?? 1} small faces besides the main one (from ${n(f.value, 0)} px): their eyes often break in a video`) }
      case 'voice_text': return { warn, text: voiceMismatch() }
      default: return { warn, text: f.code }
    }
  })
  if (Math.abs(c.rim_dx) >= 0.3) {
    out.push({ warn: false, text: c.rim_dx > 0 ? t(`Hintergrund läuft nach rechts (${n(c.rim_dx)} px/Bild)`, `The background moves right (${n(c.rim_dx)} px/frame)`)
      : t(`Hintergrund läuft nach links (${n(-c.rim_dx)} px/Bild)`, `The background moves left (${n(-c.rim_dx)} px/frame)`) })
  }
  return out
}

/** Takes einer Szene groß ansehen (seit 1.9.5; Nutzer 11.12.2026: „unter szene choosen takes muss ich die takes auch in
 *  vollbild anschauen und zwischen denen blättern können und auswählen können“): das Video mit Ton in Schleife, blättern
 *  mit ← → (Knöpfe oder Tasten), „Diesen Take wählen“ (auch Enter), schließen mit Esc oder Klick daneben; darunter der
 *  Prüfschritt. Es spielt immer nur ein Video (der Browser hält je Server nur wenige Verbindungen offen). */
function TakeViewer({ p, s, index, onIndex, onPick, onClose }: {
  p: StudioProject; s: StudioScene; index: number
  onIndex: (i: number) => void; onPick: (assetId: string) => void; onClose: () => void
}) {
  const id = s.takes[index]
  const a = id ? p.assets[id] : undefined
  const sel = s.take === id
  // Der neueste Take ist schon eingesetzt, aber noch nicht bestätigt: Hier ließ er sich nicht wählen („Gewählt“, grau), und
  // der nächste Schritt blieb bei „Take wählen“ stehen
  const open = sel && needsChoice(p, s)
  const lines = a?.check ? takeCheckLines(a.check) : []
  const last = s.takes.length - 1
  // Tasten zuerst hier, nicht ans Studio dahinter (13.12.2026: Esc wählte sonst auch die Szene ab, ← → schoben den
  // Abspielkopf)
  const box = useRef<HTMLDivElement>(null)
  useViewerKeys(box, {
    close: onClose,
    prev: () => { if (index > 0) onIndex(index - 1) },
    next: () => { if (index < last) onIndex(index + 1) },
    pick: () => { if (id && (!sel || open)) onPick(id) },
  })
  if (!id) return null
  // Eigene Dateien nach ihrer Endung (seit 1.12.4: eine hochgeladene Tonaufnahme erschien als kaputtes Bild)
  const media = comparableMedia(a)
  return (
    <div className="lightbox st-take-viewer" onClick={onClose} ref={box} tabIndex={-1}>
      <div className="st-tv-stage" onClick={(e) => e.stopPropagation()}>
        {!a ? <span className="warn-text">{t('Die Datei fehlt (gelöscht?).', 'The file is missing (deleted?).')}</span>
          : media === 'video' ? <video key={id} src={a.url} controls autoPlay loop playsInline />
            : media === 'image' ? <img key={id} src={a.url} alt={a.prompt} />
              // Ton (seit 1.12.4): der gesprochene Satz groß darüber, bei Musik und Geräuschen ihr Prompt
              : (
                <div className="st-tv-sound">
                  {a.prompt && <p className={s.lane === 'voice' ? 'st-tv-said' : 'st-tv-prompt muted small'}>{a.prompt}</p>}
                  <audio key={id} src={a.url} controls autoPlay />
                </div>
              )}
      </div>
      <div className="lightbox-meta" onClick={(e) => e.stopPropagation()}>
        <p>
          {t('Take', 'Take')} {takeLetter(index)}
          <span className="muted"> · {index + 1}/{s.takes.length}</span>
          {sel && !open && <span className="flow-chip ok st-tv-chip">{t('gewählt', 'chosen')}</span>}
          <KernelNote chip kernels={kernelsOf(a?.made)} />
        </p>
        {lines.length > 0 && (
          <ul className="st-take-lines small">
            {lines.map((l) => <li key={l.text} className={l.warn ? 'warn' : 'muted'}>{l.warn ? '⚠' : 'ⓘ'} {l.text}</li>)}
          </ul>
        )}
        <div className="lightbox-actions">
          <button type="button" className="btn small ghost" disabled={index === 0} onClick={() => onIndex(index - 1)}
            title={t('Vorheriger Take (Pfeil links)', 'Previous take (left arrow)')}>←</button>
          <button type="button" className={sel && !open ? 'btn small ghost' : 'btn small'} disabled={sel && !open} onClick={() => onPick(id)}
            title={t('Diesen Take für die Szene wählen (Enter)', 'Choose this take for the scene (Enter)')}>
            {sel && !open ? t('Gewählt', 'Chosen') : t('Diesen Take wählen', 'Choose this take')}
          </button>
          <button type="button" className="btn small ghost" disabled={index === last} onClick={() => onIndex(index + 1)}
            title={t('Nächster Take (Pfeil rechts)', 'Next take (right arrow)')}>→</button>
          <button type="button" className="btn small ghost" onClick={onClose}>{t('Schließen (Esc)', 'Close (Esc)')}</button>
        </div>
      </div>
    </div>
  )
}

export function SceneTakes({ p, s, attention, onPick, onCheck, onExtend }: {
  p: StudioProject; s: StudioScene; attention: boolean; onPick: (assetId: string) => void
  /** Standbild: den gewählten Take über seine Ränder hinaus weitermalen (seit 1.11.0) */
  onExtend?: (assetId: string) => void
  /** Prüfschritt für Takes ohne Messung (seit 1.9.0, ältere Takes) */
  onCheck?: () => Promise<void>
}) {
  const [checking, setChecking] = useState(false)
  // Vollbild (seit 1.9.5): welcher Take groß zu sehen ist, null = zu
  const [view, setView] = useState<number | null>(null)
  // Vergleichsfenster (seit 1.9.15): Takes übereinander, umschalten mit den Zifferntasten
  const [comparing, setComparing] = useState(false)
  const versions: CompareItem[] = s.takes.flatMap((id, i) => {
    const a = p.assets[id]
    const media = comparableMedia(a)
    return a && media ? [{ id, url: a.url, media, fps: a.fps, lead: a.lead_in_s, label: `Take ${takeLetter(i)}`,
      note: [a.width && a.height ? `${a.width} × ${a.height}` : '', a.seed != null ? `Seed ${a.seed}` : ''].filter(Boolean).join(' · ') }] : []
  })
  // Ein Klick wählt, ein Doppelklick zeigt nur groß: der Klick wartet kurz, ob ein zweiter folgt (sonst wählte schon der
  // erste Klick des Doppelklicks um)
  const clickTimer = useRef<number | null>(null)
  const pickSoon = (id: string) => {
    if (clickTimer.current) window.clearTimeout(clickTimer.current)
    clickTimer.current = window.setTimeout(() => { clickTimer.current = null; onPick(id) }, 220)
  }
  const viewNow = (i: number) => {
    if (clickTimer.current) { window.clearTimeout(clickTimer.current); clickTimer.current = null }
    setView(i)
  }
  const unchecked = s.takes.some((id) => p.assets[id]?.kind === 'video' && !p.assets[id]?.check)
  const chosen = s.take ? p.assets[s.take]?.check : undefined
  const chosenLines = chosen ? takeCheckLines(chosen) : []
  return (
    <div className={`sf-takes${attention ? ' sf-attn' : ''}`}>
      <div className="sf-takes-head">
        <span className="flow-label">{t('Takes', 'Takes')} ({s.takes.length})</span>
        {s.takes.length > 0 && (
          <button type="button" className="btn small ghost"
            title={t('Takes groß ansehen, mit ← → blättern und einen wählen (auch: Doppelklick auf einen Take)',
              'View the takes large, page with ← → and choose one (also: double-click a take)')}
            onClick={() => setView(Math.max(0, s.take ? s.takes.indexOf(s.take) : 0))}>
            ⛶ {t('Vollbild', 'Full screen')}
          </button>
        )}
        {versions.length > 1 && (
          <button type="button" className="btn small ghost" onClick={() => setComparing(true)}
            title={t('Takes übereinander legen: Zifferntasten schalten an derselben Stelle und im selben Moment um, bis 200 %',
              'Put the takes on top of each other: number keys switch at the same spot and the same moment, up to 200 %')}>
            ⇄ {t('Vergleichen', 'Compare')}
          </button>
        )}
        {onExtend && s.take && p.assets[s.take]?.kind !== 'video' && p.assets[s.take] && (
          <button type="button" className="btn small ghost" disabled={s.jobs.length > 0} onClick={() => onExtend(s.take!)}
            title={t('Den gewählten Take über seine Ränder hinaus weitermalen, bis er das Format des Projekts füllt. Das Ergebnis wird ein neuer Take.',
              'Paint the chosen take beyond its edges until it fills the project format. The result becomes a new take.')}>
            ⤢ {t('Erweitern', 'Extend picture')}
          </button>
        )}
        {/* Womit der gewählte Take gerechnet ist (seit 1.19.0) */}
        {s.take && <KernelNote chip kernels={kernelsOf(p.assets[s.take]?.made)} />}
      </div>
      {s.takes.length === 0 && (
        <p className="muted small">{t('Noch keine. Erzeugen oder ein Asset aus der Medienleiste auf die Szene ziehen.', 'None yet. Generate, or drag an asset from the media bin onto the scene.')}</p>
      )}
      {s.takes.length > 0 && (
        <div className="st-takes">
          {s.takes.map((id, i) => {
            const a = p.assets[id]
            const sel = s.take === id
            const lines = a?.check ? takeCheckLines(a.check) : []
            const warns = lines.filter((l) => l.warn).length
            const head = sel ? t('Gewählt. Klick bestätigt die Wahl.', 'Chosen. Click to confirm the choice.') : a?.prompt
            return (
              <button key={id} type="button" className={`st-take${sel ? ' st-sel' : ''}`}
                onClick={(e) => { if (e.detail < 2) pickSoon(id) }} onDoubleClick={() => viewNow(i)}
                title={[head, kernelsOf(a?.made) && kernelsTitle(kernelsOf(a?.made)!), ...lines.map((l) => `${l.warn ? '⚠' : 'ⓘ'} ${l.text}`)].filter(Boolean).join('\n')}>
                {!a ? <span className="warn-text small">{t('Datei fehlt', 'file missing')}</span>
                  : comparableMedia(a) === 'image' ? <img src={a.url} alt="" /> : comparableMedia(a) === 'video' ? <VideoStill url={a.preview ?? a.url} /> : <span>♪</span>}
                <span className="small">{takeLetter(i)}{sel ? ` · ${t('gewählt', 'chosen')}` : ''}</span>
                {a?.check && <span className={`st-take-check${warns ? ' warn' : ''}`}>{warns ? `⚠ ${warns}` : lines.length ? 'ⓘ' : '✓'}</span>}
              </button>
            )
          })}
        </div>
      )}
      {chosenLines.length > 0 && (
        <ul className="st-take-lines small">
          {chosenLines.map((l) => <li key={l.text} className={l.warn ? 'warn' : 'muted'}>{l.warn ? '⚠' : 'ⓘ'} {l.text}</li>)}
        </ul>
      )}
      {view !== null && view < s.takes.length && (
        <TakeViewer p={p} s={s} index={view} onIndex={setView} onPick={onPick} onClose={() => setView(null)} />
      )}
      {comparing && versions.length > 1 && (
        <CompareStage title={s.title || t('Takes', 'Takes')} items={versions} start={Math.max(0, versions.findIndex((v) => v.id === s.take))}
          chosen={s.take && !needsChoice(p, s) ? [s.take] : []} chooseLabel={t('Diesen Take wählen', 'Choose this take')}
          onChoose={(id) => { if (id !== s.take || needsChoice(p, s)) onPick(id) }} onClose={() => setComparing(false)} />
      )}
      {unchecked && onCheck && (
        <button type="button" className="btn small ghost" disabled={checking}
          title={t('Misst Bewegung und Gesichtsgröße der Takes ohne Prüfung (neue prüft das Studio gleich nach dem Erzeugen)', 'Measures motion and face size of the takes without a check (new ones are checked right after generating)')}
          onClick={() => { setChecking(true); void onCheck().finally(() => setChecking(false)) }}>
          {checking ? t('Prüft …', 'Checking …') : t('Takes prüfen', 'Check takes')}
        </button>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------------------- Fester Fuß

/** Anhang am Tipp zu „Final“: bis zu welcher Länge das Finalformat auf 16 GB gemessen ist. */
const measuredUpTo = (frames?: number | null): string => (frames
  ? t(` Auf 16 GB gemessen bis ${decimal((frames / 24).toFixed(1))} s; mehr Grafikspeicher trägt längere Szenen.`,
    ` Measured on 16 GB up to ${decimal((frames / 24).toFixed(1))} s; more video memory carries longer scenes.`)
  : '')

export function SceneFoot({ p, s, state, eta, missing, noPrompt, lacks, textOnly, also, spoken, onGenerate, onConform, final, onFinalize, problem }: {
  p: StudioProject
  s: StudioScene
  state: SceneState
  eta: string
  /** fehlendes Modell: Erzeugen geht erst nach dem Laden */
  missing: boolean
  /** die Szene braucht noch einen Prompt (LongCat reichen Foto und Aufnahme) */
  noPrompt: boolean
  /** dem gewählten Weg fehlt noch etwas (Schleife ohne Startbild …): der Grund */
  lacks?: string
  /** Weg „Startbild“, aber noch keins da: Das Modell rechnet dann nur aus dem Text, und das sagt der Knopf */
  textOnly?: boolean
  /** Vorlagen ohne Take, die mit erzeugt werden („Szene 2“) */
  also?: string
  /** Sprechersatz, den eine Videoszene schon als Ton spricht: kommt nicht eigens in den Schnitt */
  spoken?: boolean
  onGenerate: () => void
  onConform: () => void
  /** Der Take ist ein Entwurf: fertig rechnen. small = Entwurf im kleinen Format, mit gleichem Seed noch einmal groß (bis
   *  1.9.16, Endbild und Schleife); sonst derselbe Clip ab seiner ersten Stufe. before = Szenen, die dafür mitlaufen */
  final?: { run: () => void; label: string; eta?: string; small?: boolean; before?: string; maxFrames?: number; why?: string }
  /** MiniMax-Take aus „Bestes Bild“ finalisieren (seit 1.9.15) */
  onFinalize?: () => void
  /** warum der letzte Klick auf „Finalisieren“ abgelehnt wurde */
  problem?: string | null
}) {
  const busy = state.key === 'running' || state.key === 'waiting'
  const linked = p.clips.filter((c) => c.scene_id === s.id)
  const inEditNow = !!s.take && linked.some((c) => (c.source_asset_id ?? c.asset_id) === s.take)  // rückwärts/gespiegelt (1.9.0): Original zählt
  // Solange das erste Startbild entsteht, gäbe „Ohne Startbild erzeugen“ nur einen Clip mit erfundenem Gesicht
  const making = state.key === 'start_running' && !!textOnly
  const label = state.key === 'running' ? t('Rechnet …', 'Computing …')
    : state.key === 'waiting' ? t('Wartet …', 'Waiting …')
      : making ? t('Startbild entsteht …', 'Start image in progress …')
      : also ? t(`Erzeugen, ${also} zuerst`, `Generate, ${also} first`)
        : textOnly ? t('Ohne Startbild erzeugen', 'Generate without start image')
          : s.take ? t('Neu erzeugen', 'Generate again') : t('Erzeugen', 'Generate')
  const why = noPrompt ? t('Erst einen Prompt schreiben', 'Write a prompt first')
    : missing ? t('Erst das Modell laden (oben)', 'Download the model first (above)') : lacks
  return (
    <div className="sf-foot">
      <button type="button" className="btn small primary" disabled={busy || making || !!why} onClick={onGenerate}
        title={why ?? (making ? t('Das Video entsteht aus dem Startbild: erst abwarten, dann ansehen', 'The video is made from the start image: wait for it, then look at it') : undefined)}>
        <span>{label}</span>{eta && !busy && !making && <span className="flow-eta">· {eta}</span>}
      </button>
      <button type="button" className="btn small" disabled={!s.take || inEditNow || spoken} onClick={onConform}
        title={spoken ? t('Den Satz spricht schon eine Videoszene; er kommt nicht noch einmal in den Schnitt', 'A video scene already speaks this line; it does not go into the edit a second time')
          : inEditNow ? t('Dieser Take liegt schon im Schnitt', 'This take is already in the edit')
          : linked.length ? t('Den Clip im Schnitt gegen diesen Take tauschen (fragt nach, wenn er geschnitten ist)', 'Swap the clip in the edit for this take (asks if it was trimmed)')
            : t('Diese Szene in den Schnitt legen', 'Put this scene into the edit')}>
        {inEditNow ? t('Im Schnitt', 'In the edit') : t('In den Schnitt', 'Into the edit')}
      </button>
      {final && (
        <button type="button" className="btn small" disabled={busy || !!why || !!final.why} onClick={final.run}
          title={final.why ?? (!final.small ? t(`Rechnet genau diesen Clip fertig: ${final.label}, gleiche Bewegung, gleicher Ton, scharfes Bild; der Entwurf bleibt als Take`,
            `Finishes exactly this clip: ${final.label}, same motion, same sound, sharp picture; the draft stays as a take`) : t(`Erst als Entwurf prüfen, dann den gewählten Take final rechnen: ${final.label}, gleicher Seed; der Entwurf bleibt als Take. Kleine Gesichter brauchen das Finalformat (im Entwurf fehlten die Pupillen schon im ersten Bild). Ähnlich, nicht bildgleich.${measuredUpTo(final.maxFrames)}`,
            `Check as a draft first, then render the chosen take as final: ${final.label}, same seed; the draft stays as a take. Small faces need the final size (in the draft the pupils were missing from the first frame). Similar, not identical.${measuredUpTo(final.maxFrames)}`))}>
          <span>⇧ {t('Final', 'Final')} {final.label}{final.before ? t(`, ${final.before} zuerst`, `, ${final.before} first`) : ''}</span>{final.eta && !busy && <span className="flow-eta">· {final.eta}</span>}
        </button>
      )}
      {s.finalize && !s.finalize.done && onFinalize && (
        <button type="button" className="btn small" disabled={busy || !!s.finalize.why} onClick={onFinalize}
          title={s.finalize.why ?? t('Zweiter Durchgang noch einmal mit den vollen Stufen von NVIDIAs Refiner (5 s rund 4 Minuten auf einer RTX 5060 Ti); Lippen, Augen und Ton kommen aus diesem Take, er bleibt',
            'The second pass again with the full steps of NVIDIA’s refiner (5 s take about 4 minutes on an RTX 5060 Ti); lips, eyes and sound come from this take, which stays')}>
          ◆ {t('Finalisieren', 'Finalize')}
        </button>
      )}
      {problem && <p className="warn-text small">{problem}</p>}
    </div>
  )
}
