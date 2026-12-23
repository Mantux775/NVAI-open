// Charakterblätter als eigener Reiter unter Generieren (seit 1.9.0; Nutzer 9.12.2026: „Character sheets sollte als
// eigenständiger Eintrag unter Generieren neben Video stehen. da sollten auch die Werkzeuge rein, die man braucht um die
// Charaktere und Elemente wie Autos, für solche Projekte zu erstellen und managen, sollten auch direkt in das Projekt
// gespeichert werden inklusive Prompt und Einstellungen.“). Karten gehören zu einem Studio-Projekt und sind dieselben
// Einträge wie die Studio-Figuren (mit LoRA und Stimme). Links Projekt, Karten und die gewählte Karte, rechts ihre
// Ansichten: erst das Hauptbild (Kandidaten, eins wählen), dann jede Ansicht einzeln mit ihm als Vorlage (server/nvai/
// cast.py); jedes Bild zeigt den Prompt und die Einstellungen, mit denen es entstand.
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import {
  api,
  type CastCatalog,
  type CastKind,
  type ModelInfo,
  type StudioCastImage,
  type StudioChangedEvent,
  type StudioCharacter,
  type StudioProject,
  type StudioProjectInfo,
} from '../api'
import { CardFacts, type CardFactChange } from '../components/CardFacts'
import { CardVariant, VariantOrigin, canVary } from '../components/CardVariant'
import { AddLoraCharacter, CardLoras } from '../components/LoraCharacter'
import { StyleField, StyleWords, projectStyle, styleSources, useStyles } from '../components/StylePicker'
import { isActive, trackJob, useJob } from '../flow/jobs'
import { VIEW_LABEL as ROLE, cardMainModel, loraShort } from '../flow/studio/logic'
import { Field, useDraft } from '../studio/fields'
import { ErrorText } from '../components/ErrorText'
import { t } from '../i18n'

const KINDS: { id: CastKind; label: string; add: string; icon: string }[] = [
  { id: 'person', label: t('Figur', 'Character'), add: t('＋ Figur', '＋ Character'), icon: '☺' },
  { id: 'vehicle', label: t('Fahrzeug', 'Vehicle'), add: t('＋ Fahrzeug', '＋ Vehicle'), icon: '◧' },
  { id: 'prop', label: t('Requisit', 'Prop'), add: t('＋ Requisit', '＋ Prop'), icon: '◆' },
  { id: 'group', label: t('Gruppe', 'Group'), add: t('＋ Gruppe', '＋ Group'), icon: '☷' },
]
const kindOf = (c: StudioCharacter): CastKind => c.kind ?? 'person'

/** Nennt die Beschreibung, was die Figur von der Hüfte abwärts trägt? (englisch und deutsch) */
const LEGWEAR = /\b(trousers|pants|jeans|chinos|slacks|leggings|tights|shorts|skirt|dress|gown|robe|kilt|overalls?|dungarees|jumpsuit|swimsuit|suit|uniform|armou?r|kimono|cloak|\w*hosen?|\w*rock|\w*kleid|\w*anzug|rüstung|robe)\b/i
const FOOTWEAR = /\b(\w*shoes?|\w*boots?|sneakers?|trainers|sandals?|slippers|heels|clogs|loafers|moccasins|barefoot|bare feet|\w*schuhe?n?|\w*stiefeln?|sandalen|pantoffeln)\b|\bbarfu(?:ß|ss)/i

const PLACEHOLDER: Record<CastKind, string> = {
  person: 'a man in his forties with weathered northern European features, short dark hair, a three-day beard, a worn sand-coloured canvas jacket over a dark shirt, a faded red scarf, brass goggles pushed up on his forehead',
  vehicle: 'a rusty sand-yellow 1970s four-door sedan, left-hand drive, a coarse wire mesh guard over the windscreen, a rusted air scoop on the hood, a roof rack with jerrycans, raised suspension, chunky off-road tyres',
  prop: 'a red electric guitar with a worn body, silver hardware, a black strap and scuffed paint on the edges',
  group: 'five desert raiders in dusty mismatched leather and canvas gear, different ages and faces, goggles and scarves',
}

const HINT: Record<CastKind, string> = {
  person: t('Erst das Hauptbild: mehrere Kandidaten, eins wählen. Nahaufnahme und Ansichten entstehen danach einzeln mit ihm als Vorlage, nie alle in einem Bild (dort waren die Köpfe zu klein und die Augen kaputt). Kleine Gesichter rechnet NVAI-open danach mit der Nahaufnahme nach.',
    'Start with the main image: several candidates, choose one. The close-up and the views are then made one by one with it as the reference, never all in one picture (the heads came out too small there and the eyes broke). Small faces are then recomputed from the close-up.'),
  vehicle: t('Erst das Hauptbild, dann Seite, vorn, hinten und Innenraum einzeln mit ihm als Vorlage. Jedes Merkmal in die Beschreibung (Lenkradseite, Gitter, Hutze …): was dort fehlt, erfindet das Modell neu.',
    'Start with the main image, then side, front, rear and interior one by one with it as the reference. Put every feature into the description (steering wheel side, mesh, scoop …): whatever is missing there the model invents anew.'),
  prop: t('Requisiten als feste Vorlage: Ihr gewähltes Hauptbild lässt sich bei Figuren unter „Vorlagen“ mitgeben, dann tragen sie genau dieses Teil.',
    'Props as a fixed reference: add their chosen main image to a character under “References”, and the character holds exactly this piece.'),
  group: t('Für Statisten: ein Gruppenbild als Vorlage für Szenen mit vielen Leuten. Gesichter in Gruppen bleiben klein; wichtige Figuren besser als eigene Karte.',
    'For extras: a group picture as the reference for scenes with many people. Faces in groups stay small; important characters work better as their own card.'),
}

interface Props {
  /** Reiterleiste von Generieren (oben links) */
  modeBar: ReactNode
  /** Trenner zwischen den Spalten (Breite ziehen) */
  splitter: ReactNode
  projects: StudioProjectInfo[]
  projectId: string
  onChooseProject: (id: string) => void
  onProjectsChanged: () => void
  models: ModelInfo[]
  studioEvent?: StudioChangedEvent | null
  onOpenStudio?: (projectId: string) => void
  onShowModels: () => void
  /** aus dem Studio („Karte öffnen“, seit 1.9.1): diese Karte zeigen; n zählt je Klick hoch */
  focusCard?: { id: string; n: number } | null
}

export function CastWorkspace({ modeBar, splitter, projects, projectId, onChooseProject, onProjectsChanged, models,
  studioEvent, onOpenStudio, onShowModels, focusCard }: Props) {
  const [p, setP] = useState<StudioProject | null>(null)
  const [catalog, setCatalog] = useState<CastCatalog | null>(null)
  const [cardId, setCardId] = useState(focusCard?.id ?? '')
  useEffect(() => {
    if (focusCard?.id) setCardId(focusCard.id)
  }, [focusCard?.n]) // eslint-disable-line react-hooks/exhaustive-deps -- nur bei einem neuen Klick
  const [error, setError] = useState<string | null>(null)
  const [zoom, setZoom] = useState<{ ids: string[]; index: number } | null>(null)
  const [newName, setNewName] = useState('')
  const [varying, setVarying] = useState('')  // Karte, aus der gerade eine neue entsteht

  useEffect(() => { api.studioCast().then(setCatalog).catch(() => {}) }, [])
  // Antworten des vorigen Projekts (langsames Laden, ein noch gespeichertes Feld) ersetzen das neue nicht
  const wanted = useRef(projectId)
  wanted.current = projectId
  const load = useCallback(() => {
    if (!projectId) { setP(null); return }
    api.studioProject(projectId).then((x) => { if (wanted.current === projectId) setP(x) })
      .catch((e) => { if (wanted.current === projectId) setError(e instanceof Error ? e.message : String(e)) })
  }, [projectId])
  useEffect(load, [load])
  useEffect(() => {
    if (studioEvent && studioEvent.project_id === projectId) load()
  }, [studioEvent, projectId, load])
  // Sicherheitsnetz: solange eine Karte rechnet, alle 5 s nachladen (falls ein Ereignis fehlt)
  const computing = !!p?.characters?.some((c) => (c.jobs ?? []).length > 0)
  useEffect(() => {
    if (!computing) return
    const h = window.setInterval(load, 5000)
    return () => window.clearInterval(h)
  }, [computing, load])

  const cards = p?.characters ?? []
  const card = cards.find((c) => c.id === cardId) ?? cards[0]

  /** undefined = nicht gespeichert (der Grund steht unten), sonst das Ergebnis des Befehls (oft null) */
  const run = async (command: string, params: Record<string, unknown>) => {
    if (!p) return undefined
    setError(null)
    try {
      const r = await api.studioCommand(p.id, command, params)
      if (wanted.current === r.project.id) setP(r.project)
      return r.result
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
      return undefined
    }
  }

  const addCard = async (kind: CastKind) => {
    const n = cards.filter((c) => kindOf(c) === kind).length + 1
    const label = KINDS.find((k) => k.id === kind)?.label ?? ''
    const r = await run('character.add', { name: `${label} ${n}`, kind })
    if (r?.id) setCardId(r.id)
  }

  const createProject = async () => {
    const name = newName.trim() || t('Neues Projekt', 'New project')
    try {
      const np = await api.studioCreate(name)
      setNewName('')
      onProjectsChanged()
      onChooseProject(np.id)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  const urlOf = (assetId: string) => p?.assets[assetId]?.url ?? ''
  const thumb = (c: StudioCharacter) => {
    const img = (c.images ?? []).find((i) => i.role === 'main' && i.chosen) ?? (c.images ?? []).find((i) => i.chosen)
    return img ? urlOf(img.asset_id) : ''
  }

  const left = (
    <section className="panel controls cast-controls">
      {modeBar}
      <div className="cast-project">
        <label className="st-field">
          <span>{t('Projekt (Karten, Bilder, Prompts und Einstellungen werden dort gespeichert)', 'Project (cards, images, prompts and settings are saved there)')}</span>
          <select value={projectId} onChange={(e) => onChooseProject(e.target.value)}>
            {!projectId && <option value="">{t('— Projekt wählen —', '— choose a project —')}</option>}
            {projects.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
          </select>
        </label>
        <div className="row-between cast-new-project">
          <input value={newName} onChange={(e) => setNewName(e.target.value)} placeholder={t('Neues Projekt …', 'New project …')}
            onKeyDown={(e) => { if (e.key === 'Enter') void createProject() }} />
          <button type="button" className="btn small ghost" onClick={() => void createProject()}>{t('Anlegen', 'Create')}</button>
        </div>
      </div>
      {p && (
        <>
          <div className="cast-add">
            {KINDS.map((k) => (
              <button key={k.id} type="button" className="btn small" onClick={() => void addCard(k.id)}>{k.add}</button>
            ))}
            <AddLoraCharacter cards={cards} models={models} onAdd={async (id) => {
              const r = await run('character.add', { from_lora: id })
              if (r?.id) setCardId(r.id)
            }} />
          </div>
          {cards.length === 0 && (
            <p className="muted small">{t('Noch keine Karten. Lege Figuren, Fahrzeuge, Requisiten oder eine Gruppe an, oder eine Figur aus einer LoRA; im Studio sind es dieselben Karten.',
              'No cards yet. Add characters, vehicles, props or a group, or a character from a LoRA; in the Studio they are the same cards.')}</p>
          )}
          <div className="cast-list">
            {KINDS.map((k) => {
              const list = cards.filter((c) => kindOf(c) === k.id)
              if (!list.length) return null
              return (
                <div key={k.id} className="cast-list-group">
                  <span className="flow-label">{k.label}</span>
                  {list.map((c) => {
                    const url = thumb(c)
                    return (
                      <button key={c.id} type="button" className={`cast-row${card?.id === c.id ? ' active' : ''}`}
                        onClick={() => setCardId(c.id)}>
                        {url ? <img src={url} alt="" /> : <span className="cast-row-icon">{k.icon}</span>}
                        <span className="cast-row-name">{c.name}</span>
                        {(c.jobs ?? []).length > 0 && <span className="cast-row-busy">{t('rechnet …', 'computing …')}</span>}
                        {c.error && <span className="warn-text small">!</span>}
                      </button>
                    )
                  })}
                </div>
              )
            })}
          </div>
          {card && (varying === card.id ? (
            <CardVariant p={p} card={card} models={models} run={run} problem={error} onShowModels={onShowModels} onClose={() => { setError(null); setVarying('') }}
              onMade={(id, problem) => { setVarying(''); setCardId(id); load(); if (problem) setError(problem) }} />
          ) : (
            <CardEditor key={card.id} p={p} card={card} cards={cards} models={models} run={run} urlOf={urlOf}
              onOpenStudio={onOpenStudio} onShowModels={onShowModels} onDeleted={() => setCardId('')}
              onVary={() => { setError(null); setVarying(card.id) }} onError={setError} onProject={setP} />
          ))}
        </>
      )}
      {error && !(card && varying === card.id) && <p className="warn-text small">{error}</p>}
    </section>
  )

  const right = (
    <section className="panel output cast-output">
      {!p && <div className="placeholder">{t('Erst ein Projekt wählen oder anlegen: Karten gehören zu einem Projekt.', 'Choose or create a project first: cards belong to a project.')}</div>}
      {p && !card && <div className="placeholder">{t('Links eine Karte anlegen.', 'Add a card on the left.')}</div>}
      {p && card && catalog && (
        <CardViews p={p} card={card} catalog={catalog} run={run} urlOf={urlOf} onZoom={(ids, index) => setZoom({ ids, index })}
          onError={setError} reload={load} />
      )}
      {zoom && <Zoom urls={zoom.ids.map(urlOf)} index={zoom.index} onIndex={(i) => setZoom({ ...zoom, index: i })} onClose={() => setZoom(null)} />}
    </section>
  )

  return <>{left}{splitter}{right}</>
}

// ------------------------------------------------------------------------------------------------ Karteneditor

function CardEditor({ p, card, cards, models, run, urlOf, onOpenStudio, onShowModels, onDeleted, onVary, onError, onProject }: {
  p: StudioProject
  card: StudioCharacter
  cards: StudioCharacter[]
  models: ModelInfo[]
  run: (command: string, params: Record<string, unknown>) => Promise<any>
  urlOf: (assetId: string) => string
  onOpenStudio?: (projectId: string) => void
  onShowModels: () => void
  onDeleted: () => void
  onVary: () => void
  onError: (e: string | null) => void
  onProject: (p: StudioProject) => void
}) {
  const kind = kindOf(card)
  const [sure, setSure] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)
  // Krea 2 nimmt Bilder nur als Stilvorlage, die Figur hielte es nicht
  const refModels = useMemo(() => models.filter((m) => m.kind === 'image' && m.installed && m.runnable && m.usable !== false
    && (m.features?.references ?? 0) > 0 && m.features?.reference_kind !== 'style'), [models])
  const settings = card.settings ?? {}
  const save = (fields: Record<string, unknown>) => void run('character.update', { id: card.id, ...fields })
  const [desc, setDesc, saveDesc] = useDraft(card.description ?? '', (v) => save({ description: v }))
  const refs = card.refs ?? []
  // Vorlagen aus anderen Karten: deren gewähltes Hauptbild (etwa ein Requisit für eine Figur)
  const others = cards.filter((c) => c.id !== card.id).map((c) => ({ c, img: (c.images ?? []).find((i) => i.role === 'main' && i.chosen) }))
    .filter((x) => x.img && !refs.includes(x.img.asset_id))
  const hasImages = (card.images ?? []).length > 0
  // Karte mit LoRA (seit 1.9.15): das Hauptbild rechnet ein Modell, das sie nimmt, die Ansichten wie immer FLUX 3 daraus
  const withLora = card.loras.length > 0
  // Das Hauptbild einer Variante entsteht nach dem Bild ihrer Vorlage, auch mit LoRA (seit 1.10.0)
  const fromCard = !!card.variant?.of.asset_id
  const mainModel = withLora ? cardMainModel(card, models) : undefined

  const upload = async (f: File, use: (assetId: string) => Record<string, unknown> = (id) => ({ refs: [...refs, id] })) => {
    try {
      const a = await api.upload(f, p.folder ?? undefined)
      await run('character.update', { id: card.id, ...use(a.id) })
    } catch (e) {
      onError(e instanceof Error ? e.message : String(e))
    }
  }

  // Beschreibung aus dem Foto (seit 1.9.16): der Upsampler von FLUX 3 liest das Bild. Der alte Text kommt mit einem Klick zurück
  const photo = refs.find((id) => !cards.some((c) => (c.images ?? []).some((i) => i.asset_id === id)))
  const [reading, setReading] = useState(false)
  const [descBefore, setDescBefore] = useState<string | null>(null)
  const descNow = useRef(desc)  // was beim Ende des Lesens im Feld steht
  descNow.current = desc
  const factsNow = useRef(card.facts ?? {})
  factsNow.current = card.facts ?? {}
  // Das Hauptbild endet an den Oberschenkeln: Was darunter nicht beschrieben ist, erfindet jede Ansicht neu
  const outfitOpen = kind === 'person' && !withLora && !(LEGWEAR.test(desc) && FOOTWEAR.test(desc))
  const readPhoto = async () => {
    if (!photo) return
    setReading(true)
    onError(null)
    try {
      const what = { person: 'the person', vehicle: 'the vehicle', prop: 'the object', group: 'the group of people' }[kind]
      const r = await api.expandPrompt({ prompt: what, target: 'describe', reference_asset_ids: [photo], width: 1024, height: 1024 })
      setDescBefore(descNow.current.trim() ? descNow.current : null)
      saveDesc(r.expanded)
      // Geschlecht und Alter stehen im Text: leere Felder gleich mitfüllen, Eingetragenes bleibt
      const known = factsNow.current
      const found = kind === 'person' ? Object.fromEntries(Object.entries(r.facts ?? {}).filter(([k]) => known[k] === undefined)) : {}
      if (Object.keys(found).length) save({ facts: found })
    } catch (e) {
      onError(e instanceof Error ? e.message : String(e))
    }
    setReading(false)
  }

  // Stil (seit 1.9.16): der Karte, sonst der des Projekts, sonst ein Studiofoto; eine LoRA bringt ihren Stil mit
  const styles = useStyles()
  const filmStyle = projectStyle(styles, p.settings)
  const [newCard] = useState(!hasImages)
  const inherited = withLora ? { label: t('Wie in der LoRA', 'As in the LoRA') }
    : filmStyle ? { label: t(`Wie das Projekt: ${filmStyle.label}`, `As the project: ${filmStyle.label}`), preview: filmStyle.preview, hint: filmStyle.text }
      : { label: t('Wie das Projekt: Foto', 'As the project: photo'), hint: t('Das Projekt hat noch keinen Stil (Studio → Projekt → Aussehen).', 'The project has no style yet (Studio → Project → Look).') }
  const now = card.style_id || (card.style ? 'own' : withLora ? '' : filmStyle?.id ?? '')
  // Bilder in einem anderen Stil bleiben, wie sie sind; das Hauptbild bestimmt die Ansichten. Ein nachgerechnetes
  // Gesicht hat den Stil seines Vorbilds; Bilder bis 1.9.15 nennen keinen, dort galten schon die eigenen Worte der Karte
  let main = (card.images ?? []).find((i) => i.role === 'main' && i.chosen)
  for (let k = 0; main?.fixed_from && k < 8; k++) main = (card.images ?? []).find((i) => i.id === main!.fixed_from)
  const otherStyle = !!main?.settings.model_id && !main.settings.face_fix
    && (main.settings.style ?? (card.style && !card.style_id ? 'own' : '')) !== now

  return (
    <div className="cast-editor">
      <input ref={fileRef} type="file" accept="image/*" style={{ display: 'none' }}
        onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) void upload(f) }} />
      <div className="cv-bar">
        <button type="button" className="btn small" disabled={!canVary(card)} onClick={onVary}>{t('Variante …', 'Variant …')}</button>
        <span className="muted small">{!canVary(card) ? t('Mit einem Hauptbild wird aus der Karte schnell eine zweite.', 'With a main image this card quickly becomes a second one.')
          : kind === 'person' || kind === 'group' ? t('Neue Karte: andere Kleidung oder eine passende Figur', 'New card: other clothes or a matching character')
            : t('Neue Karte: andere Farbe, anderer Zustand oder ein passendes Stück', 'New card: another color, another condition or a matching piece')}</span>
      </div>
      {card.variant && <VariantOrigin p={p} card={card} onDetach={() => save({ variant: null })} />}
      <Field label={t('Name', 'Name')} value={card.name} required onCommit={(v) => save({ name: v.trim() })} />
      <label className="st-field">
        <span>{t('Art', 'Kind')}</span>
        <select value={kind} disabled={hasImages} onChange={(e) => save({ kind: e.target.value })}
          title={hasImages ? t('Die Art lässt sich nur ändern, solange die Karte keine Bilder hat.', 'The kind can only change while the card has no images.') : undefined}>
          {KINDS.map((k) => <option key={k.id} value={k.id}>{k.label}</option>)}
        </select>
      </label>
      <CardFacts kind={kind} value={card.facts ?? {}} lora={withLora} onChange={(facts: CardFactChange) => save({ facts })} />
      <div className="st-field">
        <span>{kind === 'person' ? t('Foto der Person, dazu Requisiten (freiwillig)', 'Photo of the person, plus props (optional)')
          : t('Fotos als Vorlage (freiwillig)', 'Photos as references (optional)')}</span>
        <div className="cast-refs">
          {refs.map((id) => (
            <figure key={id} className="cast-ref">
              <img src={urlOf(id)} alt="" />
              <button type="button" className="btn tiny ghost" onClick={() => save({ refs: refs.filter((x) => x !== id) })}
                title={t('Vorlage entfernen', 'Remove reference')}>✕</button>
            </figure>
          ))}
          <button type="button" className="btn small ghost" onClick={() => fileRef.current?.click()}>{t('Foto hochladen …', 'Upload photo …')}</button>
          {others.length > 0 && (
            <select value="" onChange={(e) => { if (e.target.value) save({ refs: [...refs, e.target.value] }) }}>
              <option value="">{t('Hauptbild einer anderen Karte …', 'Main image of another card …')}</option>
              {others.map(({ c, img }) => <option key={c.id} value={img!.asset_id}>{c.name}</option>)}
            </select>
          )}
        </div>
      </div>
      <StyleField value={card.style_id ?? ''} first={inherited} defaultOpen={newCard}
        text={card.style ?? ''} onChange={(id) => save({ style_id: id })}>
        <StyleWords value={card.style ?? ''} tile={card.style_id ?? ''} models={models} onError={onError}
          sources={styleSources(cards.filter((c) => c.id !== card.id))} upload={(f) => api.upload(f, p.folder ?? undefined).then((a) => a.id)}
          onChange={(text, tile) => save({ style: text, ...(tile !== undefined ? { style_id: tile } : {}) })} />
      </StyleField>
      {otherStyle && (
        <p className="hint small">{t('Das gewählte Hauptbild hat noch einen anderen Stil: neu erzeugen, danach die Ansichten.', 'The chosen main image still has another style: generate it again, then the views.')}</p>
      )}
      <div className="st-field">
        <label htmlFor={`desc-${card.id}`}>{photo ? t('Beschreibung (englisch, mit Foto freiwillig): was wichtig ist oder anders sein soll', 'Description (optional with a photo): what matters or should differ')
          : t('Beschreibung (englisch wirkt am besten): Aussehen, Bauweise, jedes Merkmal', 'Description: looks, construction, every feature')}</label>
        <textarea id={`desc-${card.id}`} rows={photo && !desc ? 3 : 5} value={desc} placeholder={PLACEHOLDER[kind]} onChange={(e) => setDesc(e.target.value)}
          onBlur={() => saveDesc()} />
        {photo && (
          <div className="cast-refs">
            <button type="button" className="btn small ghost" disabled={reading} onClick={() => void readPhoto()}
              title={t('Die KI beschreibt Gesicht, Haare und Kleidung auf dem Foto (rund 10 s). Das hilft in Szenen und bei Modellen ohne Referenzbilder.', 'The AI describes face, hair and clothes in the photo (about 10 s). This helps in scenes and with models without reference images.')}>
              {reading ? t('Liest das Foto …', 'Reading the photo …') : t('Aus dem Foto beschreiben', 'Describe from the photo')}</button>
            {descBefore !== null && <button type="button" className="btn small ghost" onClick={() => { saveDesc(descBefore); setDescBefore(null) }}>{t('Vorheriger Text', 'Previous text')}</button>}
          </div>
        )}
        {outfitOpen && (
          <p className="hint small">{t('Auch Hose oder Rock und Schuhe mit Farbe nennen, sonst sehen sie in jeder Ansicht anders aus.', 'Name trousers or skirt and shoes with their colors too, otherwise they look different in every view.')}
            {photo ? ` ${t('„Aus dem Foto beschreiben“ ergänzt sie.', '“Describe from the photo” adds them.')}` : ''}</p>
        )}
      </div>

      <CardLoras c={card} models={models} onChange={(loras) => save({ loras })} onShowModels={onShowModels} />

      <details className="cast-settings" open>
        <summary>{t('Einstellungen der Karte', 'Card settings')}</summary>
        <label className="st-field">
          <span>{withLora ? t('Bildmodell der Ansichten (braucht Referenzbilder)', 'Image model for the views (needs reference images)')
            : t('Bildmodell (braucht Referenzbilder für die Ansichten)', 'Image model (needs reference images for the views)')}</span>
          <select value={settings.model_id ?? ''} onChange={(e) => save({ settings: { model_id: e.target.value || null } })}>
            <option value="">{t('Empfohlen (FLUX 3 Klein)', 'Recommended (FLUX 3 Klein)')}</option>
            {refModels.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
          </select>
        </label>
        {withLora && !fromCard && (mainModel
          ? <p className="muted small">{t(`Hauptbild: ${loraShort(mainModel.name)} mit der LoRA.`, `Main image: ${loraShort(mainModel.name)} with the LoRA.`)}</p>
          : (
            <p className="hint warn small">{t('Kein geladenes Bildmodell nimmt diese LoRA: Das Hauptbild entsteht dann nur nach der Beschreibung. ', 'No downloaded image model takes this LoRA: the main image then follows the description only. ')}
              <button type="button" className="btn tiny" onClick={onShowModels}>{t('Modelle', 'Models')}</button></p>
          ))}
        {refModels.length === 0 && (
          <p className="hint warn small">{t('Kein Bildmodell mit Referenzbildern geladen. ', 'No image model with reference images downloaded. ')}
            <button type="button" className="btn tiny" onClick={onShowModels}>{t('Modelle', 'Models')}</button></p>
        )}
        <div className="row-between">
          <label className="st-field">
            <span>{t('Kandidaten je Ansicht', 'Candidates per view')}</span>
            <select value={settings.count ?? 2} onChange={(e) => save({ settings: { count: Number(e.target.value) } })}>
              {[1, 2, 3, 4].map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          </label>
          <Field label={t('Seed (leer = zufällig)', 'Seed (empty = random)')} value={settings.seed == null ? '' : String(settings.seed)}
            onCommit={(v) => { const n = Number.parseInt(v, 10); save({ settings: { seed: Number.isFinite(n) && n >= 0 ? n : null } }) }} />
        </div>
        {kind === 'person' && (
          <label className="check">
            <input type="checkbox" checked={settings.face_fix !== false} onChange={(e) => save({ settings: { face_fix: e.target.checked } })} />
            {t('Kleine Gesichter in „Vorn“ und „Schräg (45°)“ automatisch nachrechnen', 'Recompute small faces in “Front” and “Angled (45°)” automatically')}
          </label>
        )}
      </details>

      {kind === 'person' && (
        <p className="muted small">
          {t('Die Stimme dieser Figur stellst du im Studio unter „Charakterkarten“ ein; dort ist es dieselbe Karte.', 'The voice of this character is set in the Studio under “Character cards”; it is the same card there.')}
          {onOpenStudio && <> <button type="button" className="btn tiny ghost" onClick={() => onOpenStudio(p.id)}>{t('Studio öffnen', 'Open Studio')}</button></>}
        </p>
      )}
      <p className="hint small">{withLora && !fromCard
        ? t('Figur aus LoRA: Das Hauptbild entsteht mit der LoRA, Nahaufnahme und Ansichten danach einzeln mit ihm als Vorlage. Mit Bildern hält auch FLUX 3 die Figur, etwa zusammen mit Karten ohne LoRA. Farben in die Beschreibung schreiben: Was dort fehlt, rät die LoRA.',
          'Character from a LoRA: the main image is made with the LoRA, close-up and views then one by one with it as the reference. With pictures FLUX 3 keeps the character too, for example together with cards without a LoRA. Put colors into the description: whatever is missing there, the LoRA guesses.')
        : HINT[kind]}</p>
      <div className="row-between">
        {!sure
          ? <button type="button" className="btn small ghost danger" onClick={() => setSure(true)}>{t('Karte löschen', 'Delete card')}</button>
          : (
            <span>
              {t('Karte löschen? Ihre Bilder bleiben im Projektordner. ', 'Delete the card? Its images stay in the project folder. ')}
              <button type="button" className="btn small danger" onClick={async () => {
                const r = await api.studioCommand(p.id, 'character.delete', { id: card.id }).catch((e) => { onError(String(e?.message ?? e)); return null })
                if (r) { onProject(r.project); onDeleted() }
              }}>{t('Löschen', 'Delete')}</button>
              <button type="button" className="btn small ghost" onClick={() => setSure(false)}>{t('Abbrechen', 'Cancel')}</button>
            </span>
          )}
      </div>
    </div>
  )
}

// ------------------------------------------------------------------------------------------------ Ansichten

function CardViews({ p, card, catalog, run, urlOf, onZoom, onError, reload }: {
  p: StudioProject
  card: StudioCharacter
  catalog: CastCatalog
  run: (command: string, params: Record<string, unknown>) => Promise<any>
  urlOf: (assetId: string) => string
  onZoom: (assetIds: string[], index: number) => void
  onError: (e: string | null) => void
  reload: () => void
}) {
  const kind = kindOf(card)
  const roles = catalog.kinds[kind] ?? []
  const images = card.images ?? []
  const mainChosen = images.some((i) => i.role === 'main' && i.chosen)
  // Das Blatt braucht das Hauptbild oder bei Personen die Nahaufnahme
  const sheetHero = mainChosen || ((card.kind || 'person') === 'person' && images.some((i) => i.role === 'closeup' && i.chosen))
  const chosenViews = images.filter((i) => i.chosen && i.role !== 'sheet').length
  const [sheetBusy, setSheetBusy] = useState(false)
  return (
    <div className="cast-views">
      <div className="cast-views-head">
        <h2>{card.name}</h2>
        <span className="muted small">{KINDS.find((k) => k.id === kind)?.label}</span>
        {card.error && <div className="warn-text small"><ErrorText text={card.error} /></div>}
      </div>
      {roles.map((r) => (
        <RoleRow key={r.role} p={p} card={card} role={r.role} size={`${r.width} × ${r.height}`} wide={r.width > r.height * 1.15} faceFix={r.face_fix}
          locked={r.role !== 'main' && !mainChosen} run={run} urlOf={urlOf} onZoom={onZoom} onError={onError} reload={reload} />
      ))}
      <div className="cast-role">
        <div className="cast-role-head">
          <h3>{ROLE.sheet}</h3>
          <span className="muted small">{t('alle gewählten Ansichten, etwa gleich groß', 'all chosen views at about the same size')}</span>
          <button type="button" className="btn small" disabled={!sheetHero || chosenViews < 2 || sheetBusy}
            title={t('Setzt die gewählten Bilder ohne KI zu einem Blatt zusammen: Referenz für Videomodelle, die eine Figur aus einem Bild lernen (MiniMax H3).',
              'Puts the chosen images together into one sheet without AI: a reference for video models that learn a character from one picture (MiniMax H3).')}
            onClick={async () => {
              setSheetBusy(true)
              try { await api.castSheet(p.id, card.id); reload() } catch (e) { onError(e instanceof Error ? e.message : String(e)) }
              setSheetBusy(false)
            }}>{sheetBusy ? t('Setzt zusammen …', 'Composing …') : t('Blatt zusammensetzen', 'Compose sheet')}</button>
        </div>
        <Candidates p={p} card={card} images={images.filter((i) => i.role === 'sheet')} wide run={run} urlOf={urlOf} onZoom={onZoom} onError={onError} reload={reload} />
      </div>
    </div>
  )
}

function RoleRow({ p, card, role, size, wide, faceFix, locked, run, urlOf, onZoom, onError, reload }: {
  p: StudioProject
  card: StudioCharacter
  role: string
  size: string
  wide: boolean
  faceFix: boolean
  locked: boolean
  run: (command: string, params: Record<string, unknown>) => Promise<any>
  urlOf: (assetId: string) => string
  onZoom: (assetIds: string[], index: number) => void
  onError: (e: string | null) => void
  reload: () => void
}) {
  const images = (card.images ?? []).filter((i) => i.role === role)
  const running = (card.jobs ?? []).filter((j) => j.role === role)
  const count = card.settings?.count ?? 2
  const [promptOpen, setPromptOpen] = useState(false)
  const [prompt, setPrompt] = useState<string | null>(null)
  // Getipptes gilt, bis der Server es hat; vorher lud jede Änderung am Projekt den Text neu und warf es weg
  const [typed, setTyped] = useState<string | null>(null)
  const [own, setOwn] = useState(false)
  const [sending, setSending] = useState(false)
  const loadPrompt = useCallback(() => api.castPrompt(p.id, card.id, role)
    .then((r) => { setPrompt(r.prompt); setOwn(r.own) }).catch(() => {}), [p.id, card.id, role])
  const madeOf = JSON.stringify([card.kind, card.facts, card.description, card.style, card.style_id, card.refs, card.loras, card.variant, p.settings.style,
    p.settings.style_text, card.prompts?.[role]])
  useEffect(() => { if (promptOpen) void loadPrompt() }, [promptOpen, loadPrompt, madeOf])

  const generate = async () => {
    setSending(true)
    onError(null)
    try {
      // Der Text im Feld gilt auch, wenn er gerade erst gespeichert wird
      const r = await api.castGenerate(p.id, card.id, { role, ...(typed?.trim() ? { prompt: typed.trim() } : {}) })
      trackJob({ id: r.job, kind: 'txt2img', status: 'queued', progress: 0, stage: '', asset_ids: [], params: {}, error: null } as any)
      reload()
    } catch (e) {
      onError(e instanceof Error ? e.message : String(e))
    }
    setSending(false)
  }
  const saveOwn = async (text: string | null) => {
    const prompts = { ...(card.prompts ?? {}) }
    if (text && text.trim()) prompts[role] = text
    else delete prompts[role]
    if (text === null) setTyped(null)
    if (await run('character.update', { id: card.id, prompts }) === undefined) return
    await loadPrompt()
    setTyped((cur) => (cur === text ? null : cur))
  }

  return (
    <div className={`cast-role${locked ? ' locked' : ''}`}>
      <div className="cast-role-head">
        <h3>{ROLE[role] ?? role}</h3>
        <span className="muted small">{size}{faceFix ? t(' · Gesicht wird bei Bedarf nachgerechnet', ' · face recomputed when needed') : ''}
        </span>
        {running.length > 0
          ? running.map((j) => <RunningJob key={j.job} jobId={j.job} fix={!!j.fixed_from} />)
          : (
            <button type="button" className="btn small primary" disabled={locked || sending} onClick={() => void generate()}
              title={locked ? t('Erst ein Hauptbild erzeugen und wählen: Diese Ansicht entsteht mit ihm als Vorlage.', 'Generate and choose a main image first: this view uses it as its reference.') : undefined}>
              {images.length ? t(`Neu erzeugen (${count})`, `Generate again (${count})`) : t(`Erzeugen (${count})`, `Generate (${count})`)}
            </button>
          )}
      </div>
      <details className="cast-prompt" onToggle={(e) => setPromptOpen((e.target as HTMLDetailsElement).open)}>
        <summary>{own ? t('Eigener Prompt', 'Own prompt') : t('Prompt', 'Prompt')}</summary>
        {prompt !== null && (
          <>
            <textarea rows={6} value={typed ?? prompt} onChange={(e) => setTyped(e.target.value)}
              onBlur={() => { if (typed !== null) void saveOwn(typed) }} />
            <div className="row-between">
              <span className="muted small">{own || typed !== null ? t('Dein eigener Text gilt für diese Ansicht.', 'Your own text is used for this view.')
                : t('Entsteht aus Foto, Stil, Angaben und Beschreibung; eine Änderung gilt sofort.', 'Built from photo, style, details and description; a change applies at once.')}</span>
              {own && <button type="button" className="btn tiny ghost" onClick={() => void saveOwn(null)}>{t('Zurück zur Vorlage', 'Back to the template')}</button>}
            </div>
          </>
        )}
      </details>
      <Candidates p={p} card={card} images={images} wide={wide} run={run} urlOf={urlOf} onZoom={onZoom} onError={onError} reload={reload} />
    </div>
  )
}

function RunningJob({ jobId, fix }: { jobId: string; fix: boolean }) {
  const j = useJob(jobId)
  const pct = j ? Math.round((j.progress ?? 0) * 100) : 0
  return (
    <span className="cast-running small">
      {fix ? t('rechnet das Gesicht nach', 'recomputing the face') : t('rechnet', 'computing')}
      {j && isActive(j) ? ` · ${pct} %` : ' …'}{j?.stage ? ` · ${j.stage}` : ''}
    </span>
  )
}

function Candidates({ p, card, images, wide, run, urlOf, onZoom, onError, reload }: {
  p: StudioProject
  card: StudioCharacter
  images: StudioCastImage[]
  wide?: boolean
  run: (command: string, params: Record<string, unknown>) => Promise<any>
  urlOf: (assetId: string) => string
  onZoom: (assetIds: string[], index: number) => void
  onError: (e: string | null) => void
  reload: () => void
}) {
  const [info, setInfo] = useState<string | null>(null)
  const styles = useStyles()
  if (!images.length) return null
  const ids = images.map((i) => i.asset_id)
  const shown = images.find((i) => i.id === info)
  const name = (assetId: string) => {
    const c = (p.characters ?? []).find((x) => (x.images ?? []).some((i) => i.asset_id === assetId))
    return c ? c.name : assetId
  }
  return (
    <>
      <div className={`cast-cands${wide ? ' wide' : ''}`}>
        {images.map((img, k) => (
          <figure key={img.id} className={`cast-cand${img.chosen ? ' chosen' : ''}`}>
            <img src={urlOf(img.asset_id)} alt="" onClick={() => void run('character.image', { id: card.id, image_id: img.id, chosen: true })}
              onDoubleClick={() => onZoom(ids, k)}
              title={img.chosen ? t('Gewählt · Doppelklick: groß', 'Chosen · double-click: large') : t('Klick: wählen · Doppelklick: groß', 'Click: choose · double-click: large')} />
            <figcaption>
              <span>{img.chosen ? t('✓ gewählt', '✓ chosen') : ''}{img.fixed_from ? t(' · Gesicht nachgerechnet', ' · face recomputed') : ''}</span>
              <span className="cast-cand-tools">
                <button type="button" className="btn tiny ghost" onClick={() => onZoom(ids, k)} title={t('Groß ansehen', 'View large')}>⤢</button>
                <button type="button" className="btn tiny ghost" onClick={() => setInfo(info === img.id ? null : img.id)}
                  title={t('Prompt und Einstellungen', 'Prompt and settings')}>ⓘ</button>
                {kindOf(card) === 'person' && img.role !== 'sheet' && img.role !== 'back' && (
                  <button type="button" className="btn tiny ghost" title={t('Gesicht mit Nahaufnahme oder Hauptbild nachrechnen (neues Bild)', 'Recompute the face from the close-up or main image (new image)')}
                    onClick={async () => {
                      try { await api.castFace(p.id, card.id, img.id); reload() } catch (e) { onError(e instanceof Error ? e.message : String(e)) }
                    }}>☺</button>
                )}
                <button type="button" className="btn tiny ghost" title={t('Aus der Karte nehmen (die Datei bleibt im Projektordner)', 'Remove from the card (the file stays in the project folder)')}
                  onClick={() => void run('character.image', { id: card.id, image_id: img.id, delete: true })}>✕</button>
              </span>
            </figcaption>
          </figure>
        ))}
      </div>
      {shown && (
        <div className="cast-info small">
          {shown.prompt && <p><b>{t('Prompt', 'Prompt')}:</b> {shown.prompt}</p>}
          <p className="muted">{settingsText(shown.settings, name, (id) => (id === 'own' ? t('in eigenen Worten', 'in your own words') : styles.find((s) => s.id === id)?.label ?? id))}</p>
        </div>
      )}
    </>
  )
}

function settingsText(s: Record<string, any>, name: (assetId: string) => string, styleName: (id: string) => string): string {
  const parts: string[] = []
  if (s.style) parts.push(t('Stil', 'style') + ` ${styleName(s.style)}`)
  if (s.face_fix) parts.push(t('Gesicht nachgerechnet', 'face recomputed') + (s.reference_asset_id ? ` (${t('Vorlage', 'reference')}: ${name(s.reference_asset_id)})` : ''))
  if (s.added) parts.push(t('übernommen', 'added'))
  if (s.from_training) parts.push(t('Trainingsbild der LoRA', 'training picture of the LoRA'))
  if (s.composed_from) parts.push(t('zusammengesetzt aus', 'composed from') + ' ' + Object.keys(s.composed_from).map((r) => ROLE[r] ?? r).join(', '))
  if (s.model_id) parts.push(String(s.model_id))
  if (s.width && s.height) parts.push(`${s.width} × ${s.height}`)
  if (s.seed !== undefined && s.seed !== null) parts.push(`Seed ${s.seed}`)
  if (s.steps) parts.push(t(`${s.steps} Schritte`, `${s.steps} steps`))
  if (s.cfg) parts.push(`CFG ${s.cfg}`)
  if (Array.isArray(s.reference_asset_ids) && s.reference_asset_ids.length) {
    parts.push(t('Vorlagen', 'references') + ': ' + s.reference_asset_ids.map(name).join(', '))
  }
  if (Array.isArray(s.loras) && s.loras.length) parts.push('LoRA: ' + s.loras.map((l: any) => l.model_id).join(', '))
  return parts.join(' · ')
}

function Zoom({ urls, index, onIndex, onClose }: { urls: string[]; index: number; onIndex: (i: number) => void; onClose: () => void }) {
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
      else if (e.key === 'ArrowRight') onIndex(Math.min(urls.length - 1, index + 1))
      else if (e.key === 'ArrowLeft') onIndex(Math.max(0, index - 1))
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [urls.length, index, onIndex, onClose])
  return (
    <div className="cast-zoom" onClick={onClose}>
      <img src={urls[index]} alt="" onClick={(e) => e.stopPropagation()} />
      {urls.length > 1 && <span className="cast-zoom-count">{index + 1} / {urls.length}</span>}
    </div>
  )
}
