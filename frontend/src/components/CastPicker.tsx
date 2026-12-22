// Figuren für ein Startbild unter Generieren → Bild (seit 1.9.0, Nutzer 9.12.2026: „unter generate image, muss ich ja
// den character für ein startbild auch auswählen können“). Die Karten (Charakterblätter) des Projekts aus „Ablegen in“:
// anklicken wählt eine Figur, je Figur die Ansichten, die als Referenzbild mitgehen. Der Server baut daraus die
// Referenzen in Reihenfolge, je Figur einen Satz für den Prompt („The person from the first image: …“), die LoRAs der
// Karten und die Gesichtsvorlage fürs Nachrechnen (POST …/cast/start-refs). Erprobt im Music Clip: Startbilder aus
// Porträt, Profil und Fahrzeugseite trafen Figur und Auto, wenn der Prompt jedes Bild beim Namen nennt.
import { useEffect, useMemo, useRef, useState } from 'react'
import { api, type CastKind, type CastStartRefs, type ModelInfo, type StudioCharacter, type StudioProject, type StudioScene } from '../api'
import { cardVisible, loraShort, startImageModel } from '../flow/studio/logic'
import { t } from '../i18n'

const ROLE: Record<string, string> = {
  main: t('Hauptbild', 'Main image'),
  closeup: t('Nahaufnahme', 'Close-up'),
  front: t('Vorn', 'Front'),
  three_quarter: t('Dreiviertel', 'Three-quarter'),
  profile: t('Profil', 'Profile'),
  back: t('Rücken', 'Back'),
  side: t('Seite', 'Side'),
  rear: t('Hinten', 'Rear'),
  interior: t('Innenraum', 'Interior'),
  detail: t('Detail', 'Detail'),
  sheet: t('Blatt', 'Sheet'),
}
const KIND_ICON: Record<CastKind, string> = { person: '☺', vehicle: '🚙', prop: '◆', group: '☺☺' }
const ORDER = ['closeup', 'main', 'front', 'three_quarter', 'profile', 'side', 'rear', 'back', 'interior', 'detail', 'sheet']
/** Vorgabe beim Anklicken einer Karte: Person mit Gesicht und Körper, alles andere das Hauptbild */
const DEFAULT_ROLES: Record<CastKind, string[]> = { person: ['closeup', 'main'], vehicle: ['main'], prop: ['main'], group: ['main'] }

interface Pick { character_id: string; roles: string[] }

/** Ansichten einer Karte, für die es ein Bild gibt (gewählt oder nicht), in sinnvoller Reihenfolge */
function rolesOf(c: StudioCharacter): string[] {
  const have = new Set((c.images ?? []).map((i) => i.role))
  return ORDER.filter((r) => have.has(r))
}

function thumbOf(p: StudioProject, c: StudioCharacter): string {
  const imgs = c.images ?? []
  const pick = imgs.find((i) => i.role === 'main' && i.chosen) ?? imgs.find((i) => i.chosen) ?? imgs[0]
  return pick ? p.assets[pick.asset_id]?.url ?? '' : ''
}

export function CastPicker({ projectId, modelId, models, maxRefs, onChange, onFormat, onInsert, onPickModel, offset = 0,
  fill = false, pictures = false }: {
  /** Projekt aus „Ablegen in“ ('' = keins) */
  projectId: string
  modelId: string | null
  models: ModelInfo[]
  /** Referenzbilder, die das Modell nimmt (0: nur Beschreibung und LoRAs) */
  maxRefs: number
  onChange: (r: CastStartRefs | null) => void
  /** Format des Projekts (für die Größe „Projektformat“) */
  onFormat: (f: { width: number; height: number } | null) => void
  /** Sätze vorn in den Prompt */
  onInsert: (text: string) => void
  /** anderes Bildmodell wählen (seit 1.9.15: das, das die gewählten Figuren hält) */
  onPickModel: (id: string) => void
  /** Bilder vor den Figuren (seit 1.9.2): beim Füllen das Ausgangsbild, die Figuren sind dann „the second image“ … */
  offset?: number
  /** Fläche füllen (seit 1.9.2): Hinweise für eine Figur, die in die markierte Fläche kommt */
  fill?: boolean
  /** Das Modell nennt Referenzen <Picture 1>, <Picture 2> … (MiniMax-H3-Image, seit 1.9.2) statt „the first image“ */
  pictures?: boolean
}) {
  const [project, setProject] = useState<StudioProject | null>(null)
  const [picks, setPicks] = useState<Pick[]>([])
  const [result, setResult] = useState<CastStartRefs | null>(null)
  const [error, setError] = useState<string | null>(null)
  const seq = useRef(0)

  useEffect(() => {
    setPicks([])
    setResult(null)
    onChange(null)
    if (!projectId) {
      setProject(null)
      onFormat(null)
      return
    }
    let alive = true
    api.studioProject(projectId).then((p) => {
      if (!alive) return
      setProject(p)
      onFormat({ width: p.settings.width, height: p.settings.height })
    }).catch((e) => alive && setError(String(e?.message ?? e)))
    return () => { alive = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId])

  // Server fragen, sobald sich Auswahl, Modell oder Grenze ändern (die Antwort der letzten Frage gilt)
  useEffect(() => {
    if (!projectId || !picks.length) {
      setResult(null)
      onChange(null)
      return
    }
    const n = ++seq.current
    api.studioCastStartRefs(projectId, { picks, model_id: modelId, limit: maxRefs, offset })
      .then((r) => {
        if (n !== seq.current) return
        setResult(r)
        setError(null)
        onChange(r)
      })
      .catch((e) => n === seq.current && setError(String(e?.message ?? e)))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId, picks, modelId, maxRefs, offset])

  // Seit 1.9.15 auch Karten ohne Bild: Figuren aus einer LoRA oder nur beschriebene
  const cards = useMemo(() => (project?.characters ?? []).filter(cardVisible), [project])
  const toggle = (c: StudioCharacter) => {
    setPicks((list) => {
      if (list.some((x) => x.character_id === c.id)) return list.filter((x) => x.character_id !== c.id)
      const have = rolesOf(c)
      const want = DEFAULT_ROLES[c.kind ?? 'person'].filter((r) => have.includes(r))
      return [...list, { character_id: c.id, roles: want.length ? want : have.slice(0, 1) }]
    })
  }
  const toggleRole = (cid: string, role: string) => {
    setPicks((list) => list.map((x) => x.character_id !== cid ? x
      : { ...x, roles: x.roles.includes(role) ? x.roles.filter((r) => r !== role) : [...x.roles, role] }))
  }
  // Hält das gewählte Modell eine Figur weder über Bilder noch über ihre LoRA: das Modell, das alle hält, falls es eins gibt
  const unheld = result?.unheld ?? []
  const mixed = result?.mixed ?? [] // aus verschiedenen LoRAs: vermischen sich in einem Bild
  const better = project && (unheld.length || mixed.length)
    ? startImageModel(models, project, { params: { characters: picks.map((x) => x.character_id) } } as unknown as StudioScene) : undefined
  const numberOf = (cid: string, role: string) => result?.items.find((i) => i.character_id === cid && i.role === role)?.index

  const summary = picks.length
    ? t(`— ${picks.length} gewählt`, `— ${picks.length} chosen`)
      + (result ? t(`, ${result.reference_asset_ids.length} Referenzbild(er)`, `, ${result.reference_asset_ids.length} reference image(s)`) : '')
    : ''

  return (
    <details className="lora-picker cast-picker" open>
      <summary>
        {t('Figuren aus dem Projekt', 'Characters from the project')} <span className="muted small">{summary}</span>
      </summary>
      {!projectId && (
        <p className="hint small">
          {t('Oben unter „Ablegen in“ ein Studio-Projekt wählen: Seine Charakterblätter (Figuren, Fahrzeuge, Requisiten) '
            + 'stehen dann hier und gehen als Referenzbilder ins Startbild.',
          'Pick a Studio project under “Save to” above: its character sheets (characters, vehicles, props) then show '
            + 'up here and go into the start image as reference images.')}
        </p>
      )}
      {project && cards.length === 0 && (
        <p className="hint small">
          {t('Dieses Projekt hat noch keine Figuren. Unter „Charakterblätter“ anlegen, mit Bildern oder aus einer LoRA.',
            'This project has no characters yet. Create them under “Character sheets”, with pictures or from a LoRA.')}
        </p>
      )}
      {project && cards.length > 0 && (
        <>
          <div className="cast-pick-grid">
            {cards.map((c) => {
              const on = picks.some((x) => x.character_id === c.id)
              const url = thumbOf(project, c)
              return (
                <button key={c.id} type="button" className={`cast-pick${on ? ' on' : ''}`} onClick={() => toggle(c)}
                  title={c.description || c.name}>
                  {url ? <img src={url} alt="" /> : <span className="cast-pick-icon">{KIND_ICON[c.kind ?? 'person']}</span>}
                  <span className="cast-pick-name">{c.name || t('Ohne Namen', 'Unnamed')}</span>
                  {c.loras.length > 0 && <span className="cast-pick-lora">LoRA</span>}
                </button>
              )
            })}
          </div>
          {picks.map((pk) => {
            const c = cards.find((x) => x.id === pk.character_id)
            if (!c || !rolesOf(c).length) return null
            return (
              <div key={pk.character_id} className="cast-pick-row">
                <span className="cast-pick-row-name">{c.name}</span>
                {rolesOf(c).map((r) => {
                  const n = numberOf(c.id, r)
                  const on = pk.roles.includes(r)
                  return (
                    <button key={r} type="button" className={`chip${on ? ' on' : ''}`} onClick={() => toggleRole(c.id, r)}
                      title={on ? t('Ansicht geht als Referenzbild mit; Klick nimmt sie heraus', 'This view goes along as a reference image; click to drop it')
                        : t('Diese Ansicht als Referenzbild mitgeben', 'Send this view as a reference image')}>
                      {n !== undefined && <b className="cast-pick-no">{n + 1}</b>}
                      {ROLE[r] ?? r}
                    </button>
                  )
                })}
              </div>
            )
          })}
          {(unheld.length > 0 || mixed.length > 0) && (
            <p className="hint small warn">
              {unheld.length > 0 && t(`Dieses Modell kennt ${unheld.map((u) => u.name).join(', ')} nur aus der Beschreibung. `,
                `This model knows ${unheld.map((u) => u.name).join(', ')} only from the description. `)}
              {mixed.length > 0 && t(`${mixed.map((u) => u.name).join(', ')} kommen aus verschiedenen LoRAs und vermischen sich in einem Bild.`,
                `${mixed.map((u) => u.name).join(', ')} come from different LoRAs and mix in one picture.`)}
              {mixed.some((u) => !u.images) && t(' Mit einem Hauptbild je Karte hält FLUX 3 sie auseinander.',
                ' With a main image on each card FLUX 3 keeps them apart.')}
              {better && better.id !== modelId && (
                <> <button type="button" className="btn tiny" onClick={() => onPickModel(better.id)}>
                  {t(`${loraShort(better.name)} nehmen`, `Use ${loraShort(better.name)}`)}</button></>
              )}
            </p>
          )}
          {result && (result.missing.length > 0 || (maxRefs > 0 && result.dropped.length > 0)) && (
            <p className="hint small warn">
              {result.missing.length > 0 && t(`Ohne Bild: ${result.missing.map((m) => `${m.name} (${ROLE[m.role] ?? m.role})`).join(', ')}. `,
                `No image: ${result.missing.map((m) => `${m.name} (${ROLE[m.role] ?? m.role})`).join(', ')}. `)}
              {maxRefs > 0 && result.dropped.length > 0 && t(`Das Modell nimmt höchstens ${maxRefs} Referenzbilder, ohne: ${result.dropped.map((m) => `${m.name} (${ROLE[m.role] ?? m.role})`).join(', ')}.`,
                `The model takes at most ${maxRefs} reference images, left out: ${result.dropped.map((m) => `${m.name} (${ROLE[m.role] ?? m.role})`).join(', ')}.`)}
            </p>
          )}
          {result?.prompt && (
            <div className="cast-pick-prompt">
              <p className="small">{result.prompt}</p>
              <button type="button" className="btn small" onClick={() => onInsert(result.prompt)}
                title={t('Die Sätze vorn in den Prompt setzen; danach die Szene beschreiben', 'Put these sentences at the start of the prompt, then describe the scene')}>
                {t('In den Prompt', 'Into the prompt')}
              </button>
            </div>
          )}
          {picks.length > 0 && fill && (
            <p className="hint small">
              {maxRefs > 0
                ? t('Die Figur geht als weiteres Referenzbild mit: Das Ausgangsbild ist „the first image“, die Figuren folgen ab '
                  + '„the second image“. Im Prompt nur die Fläche beschreiben, etwa „the man from the second image, standing on '
                  + 'the bumper and playing his guitar“; nur in Worten beschrieben bekam eine Person 2 von 2 ein fremdes Gesicht.',
                'The character goes along as another reference image: the source image is “the first image”, the characters '
                  + 'follow from “the second image”. In the prompt describe only the area, for example “the man from the second '
                  + 'image, standing on the bumper and playing his guitar”; described in words only, a person got a stranger’s '
                  + 'face 2 of 2 times.')
                : t('Dieses Modell füllt ohne Referenzbilder: Es gehen nur Beschreibung und LoRAs der Karte mit. Eine Person mit '
                  + 'genau diesem Gesicht in die Fläche setzen geht mit FLUX 3.',
                'This model fills without reference images: only the description and the LoRAs of the card go along. To put '
                  + 'a person with exactly this face into the area, use FLUX 3.')}
            </p>
          )}
          {picks.length > 0 && !fill && (
            <p className="hint small">
              {maxRefs > 0 && pictures
                ? t('Die Figuren stehen als Referenzbilder vor deinen übrigen, im Prompt heißen sie <Picture 1>, <Picture 2> … '
                  + 'Für ein Startbild den Moment vor der Handlung zeigen und Blickrichtung, Fahrtrichtung und sichtbare Seite nennen.',
                'The characters come first among the reference images; in the prompt they are <Picture 1>, <Picture 2> … '
                  + 'For a start image show the moment before the action and name the gaze, the driving direction and the visible side.')
                : maxRefs > 0
                ? t('Die Figuren stehen als Referenzbilder vor deinen übrigen, im Prompt heißen sie „the first image“, „the second image“ … '
                  + 'Für ein Startbild den Moment vor der Handlung zeigen und Blickrichtung, Fahrtrichtung und sichtbare Seite nennen.',
                'The characters come first among the reference images; in the prompt they are “the first image”, “the second image” … '
                  + 'For a start image show the moment before the action and name the gaze, the driving direction and the visible side.')
                : t('Dieses Modell nimmt keine Referenzbilder: Es gehen die Beschreibungen und die LoRAs der Karten mit. '
                  + '„In den Prompt“ setzt auch die Trigger-Wörter ein.',
                'This model takes no reference images: the descriptions and the LoRAs of the cards go along. '
                  + '“Into the prompt” also puts in the trigger words.')}
              {result && result.loras.length > 0 && t(` LoRAs der Karten: ${result.loras.length}.`, ` LoRAs from the cards: ${result.loras.length}.`)}
            </p>
          )}
        </>
      )}
      {error && <p className="hint small warn">{error}</p>}
    </details>
  )
}
