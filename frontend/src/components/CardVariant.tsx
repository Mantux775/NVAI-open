// Neue Karte aus einer Karte (seit 1.10.0; Nutzer 23.12.2026: „character card mit anderen klamoten/auto/objekt und look aus
// anderer character card, damit kann ich dann schnell passenden character oder schnell eine variante von dem gleichen Fahrzeug
// oder Objekt erstellen, dass ähnlich ausschaut“). Dasselbe Formular an der Karte unter Generieren → Charakterblätter und im
// Projekt. Die neue Karte steht danach für sich (server/nvai/card_variant.py), ihre Vorschläge fürs Hauptbild rechnen gleich
// los; wählen und Ansichten erzeugen geht wie bei jeder Karte.
import { useState } from 'react'
import { api, type CastKind, type ModelInfo, type StudioCardRow, type StudioCharacter, type StudioProject } from '../api'
import { trackJob } from '../flow/jobs'
import { takesPictures } from '../flow/studio/logic'
import { t } from '../i18n'
import { KIND_ONE } from '../studio/SceneCast'
import { CardFacts, type CardFactChange, type CardFactValues } from './CardFacts'
import { CardLibrary, cardKey } from './CardLibrary'

type Mode = 'same' | 'match'

const MODES: Record<CastKind, Record<Mode, { title: string; text: string }>> = {
  person: {
    same: { title: t('Gleiche Figur, andere Kleidung', 'Same character, other clothes'), text: t('Gesicht, Haare und Körper bleiben.', 'Face, hair and body stay.') },
    match: { title: t('Passende neue Figur', 'Matching new character'), text: t('Eine andere Person im gleichen Look.', 'Another person in the same look.') },
  },
  group: {
    same: { title: t('Gleiche Gruppe, andere Kleidung', 'Same group, other clothes'), text: t('Dieselben Leute, neu angezogen.', 'The same people, newly dressed.') },
    match: { title: t('Passende neue Gruppe', 'Matching new group'), text: t('Andere Leute im gleichen Look.', 'Other people in the same look.') },
  },
  vehicle: {
    same: { title: t('Gleiches Fahrzeug, verändert', 'Same vehicle, changed'), text: t('Form und Teile bleiben, Farbe, Zustand oder Anbauten sind neu.', 'Shape and parts stay, color, condition or attachments are new.') },
    match: { title: t('Ähnliches, passendes Fahrzeug', 'Similar, matching vehicle'), text: t('Eigene Form im gleichen Look.', 'Its own shape in the same look.') },
  },
  prop: {
    same: { title: t('Gleiches Stück, verändert', 'Same piece, changed'), text: t('Form und Teile bleiben, Farbe, Material oder Zustand sind neu.', 'Shape and parts stay, color, material or condition are new.') },
    match: { title: t('Ähnliches, passendes Stück', 'Similar, matching piece'), text: t('Eigene Form im gleichen Look.', 'Its own shape in the same look.') },
  },
}
const EXAMPLE: Record<CastKind, Record<Mode, string>> = {
  person: { same: 'a blue raincoat, dark jeans and yellow rubber boots', match: 'short grey hair, a full beard, friendly eyes' },
  group: { same: 'summer clothes and straw hats', match: 'musicians with their instruments' },
  vehicle: { same: 'a ski box on the roof, covered in mud', match: 'a motorcycle with a sidecar' },
  prop: { same: 'one glass pane is cracked', match: 'a round shield' },
}

const chosenPicture = (c: StudioCharacter) => {
  const chosen = (c.images ?? []).filter((i) => i.chosen && i.role !== 'sheet')
  return chosen.find((i) => i.role === 'main') ?? chosen[0]
}
/** Lässt sich aus der Karte eine neue machen? Eine Figur nur aus einer LoRA rechnet mit ihr */
export const canVary = (c: StudioCharacter) => !!chosenPicture(c) || c.loras.length > 0

const merged = (old: CardFactValues, change: CardFactChange): CardFactValues =>
  Object.fromEntries(Object.entries({ ...old, ...change }).filter((x): x is [string, string | number] => x[1] !== null && x[1] !== ''))

export function CardVariant({ p, card, models, run, problem, onMade, onClose, onShowModels }: {
  p: StudioProject
  card: StudioCharacter
  models: ModelInfo[]
  /** Befehl ausführen; undefined, wenn er scheitert (den Grund zeigt der Aufrufer oder problem) */
  run: (command: string, params: Record<string, unknown>) => Promise<any>
  problem?: string | null
  /** Die neue Karte ist da; error, wenn ihr Hauptbild nicht rechnen konnte */
  onMade: (id: string, error?: string) => void
  onClose: () => void
  onShowModels?: () => void
}) {
  const kind = card.kind ?? 'person'
  const people = kind === 'person' || kind === 'group'
  const picture = chosenPicture(card)
  const url = picture ? p.assets[picture.asset_id]?.url : undefined
  const base = card.facts ?? {}
  const [mode, setMode] = useState<Mode>('same')
  const [change, setChange] = useState('')
  const [look, setLook] = useState<StudioCardRow | null>(null)
  const [choosing, setChoosing] = useState(false)
  const [name, setName] = useState<string | null>(null)
  // Eine passende neue Person ist jemand anderes: Von den Angaben gilt nur, was für ein Wesen sie ist
  const [facts, setFacts] = useState<Record<Mode, CardFactValues>>({
    same: base,
    match: kind === 'person' ? (base.being ? { being: base.being } : {}) : base,
  })
  const [busy, setBusy] = useState(false)

  const words = MODES[kind]
  const cards = p.characters ?? []
  const stem = card.name.replace(/\s*\([^()]*\)\s*$/, '').trim() || KIND_ONE[kind]
  const names = new Set(cards.map((c) => c.name))
  let n = 2
  while (names.has(`${stem} (${n})`)) n += 1
  const preset = mode === 'same' ? `${stem} (${n})` : `${KIND_ONE[kind]} ${cards.filter((c) => (c.kind ?? 'person') === kind).length + 1}`

  const values = facts[mode]
  const askFacts = mode === 'match' || !people
  const changed = Object.fromEntries([...new Set([...Object.keys(base), ...Object.keys(values)])]
    .filter((k) => values[k] !== base[k]).map((k) => [k, values[k] ?? null]))
  // Bei Kleidung reicht „andere“: Dann schlägt das Modell etwas vor. Ein Fahrzeug braucht eine Angabe, was sich ändert
  const open = mode === 'same' && !people && !look && !change.trim() && !Object.keys(changed).length
  // Ohne Bild rechnet die LoRA, sonst ein Modell mit Referenzbildern
  const noModel = !!picture && !models.some((m) => m.kind === 'image' && m.installed && m.runnable && m.usable !== false && takesPictures(m))

  const create = async () => {
    setBusy(true)
    const r = await run('character.add', {
      name: (name ?? '').trim() || preset,
      variant: { of: card.id, mode, change: change.trim(), ...(mode === 'same' && look ? { look: { project: look.project, id: look.id } } : {}) },
      ...(askFacts ? { facts: changed } : {}),
      // Bei einer neuen Figur zählt, was hier steht, nicht was sich gegenüber der alten geändert hat
      ...(mode === 'match' ? { facts: { ...Object.fromEntries(Object.keys(base).map((k) => [k, null])), ...values } } : {}),
    })
    if (!r?.id) { setBusy(false); return }
    const id = String(r.id)
    try {
      const g = await api.castGenerate(p.id, id, { role: 'main' })
      trackJob({ id: g.job, kind: 'txt2img', status: 'queued', progress: 0, stage: '', asset_ids: [], params: {}, error: null } as any)
      onMade(id)
    } catch (e) {
      onMade(id, e instanceof Error ? e.message : String(e))
    }
  }

  return (
    <div className="cv" role="group" aria-label={t(`Variante von „${card.name}“`, `Variant of “${card.name}”`)}>
      <div className="cv-head">
        {url && <img src={url} alt="" />}
        <strong>{t(`Variante von „${card.name}“`, `Variant of “${card.name}”`)}</strong>
        <button type="button" className="btn small ghost" onClick={onClose} title={t('Schließen, ohne eine Karte anzulegen', 'Close without creating a card')}>✕</button>
      </div>
      <div className="cv-modes" role="radiogroup" aria-label={t('Was entsteht', 'What is made')}>
        {(['same', 'match'] as Mode[]).map((m) => {
          const off = m === 'match' && !picture
          return (
            <button key={m} type="button" role="radio" aria-checked={mode === m} className={`cv-mode${mode === m ? ' on' : ''}`} disabled={off} onClick={() => setMode(m)}>
              <b>{words[m].title}</b>
              <span>{off ? t('Dafür braucht die Karte erst ein Hauptbild.', 'The card needs a main image first.') : words[m].text}</span>
            </button>
          )
        })}
      </div>
      <label className="st-field">
        <span>{mode === 'match' ? (kind === 'person' ? t('Wie soll die neue Figur sein? (freiwillig, englisch wirkt am besten)', 'What should the new character be like? (optional)')
          : kind === 'group' ? t('Wie soll die neue Gruppe sein? (freiwillig, englisch wirkt am besten)', 'What should the new group be like? (optional)')
            : t('Was soll es sein? (freiwillig, englisch wirkt am besten)', 'What should it be? (optional)'))
          : people && !look ? t('Was ist anders? (englisch wirkt am besten; leer = Vorschläge)', 'What is different? (empty = suggestions)')
            : t('Was ist anders? (englisch wirkt am besten)', 'What is different?')}</span>
        <textarea rows={2} value={change} placeholder={t(`z. B. ${EXAMPLE[kind][mode]}`, `e.g. ${EXAMPLE[kind][mode]}`)} onChange={(e) => setChange(e.target.value)} />
      </label>
      {askFacts && <CardFacts key={mode} kind={kind} value={values} lora={mode === 'same'} onChange={(c) => setFacts((old) => ({ ...old, [mode]: merged(old[mode], c) }))} />}
      {mode === 'same' && (
        <div className="st-field">
          <span>{people ? t('Look von einer anderen Karte (freiwillig): ihre Kleidung, Farben und Materialien', 'Look from another card (optional): its clothes, colors and materials')
            : t('Look von einer anderen Karte (freiwillig): ihre Farben, Materialien und ihr Zustand', 'Look from another card (optional): its colors, materials and condition')}</span>
          <div className="cv-look">
            {look && (
              <span className="cv-chip" title={look.description || undefined}>
                {look.url ? <img src={look.url} alt="" /> : <i aria-hidden="true">{(look.name || '?').trim().charAt(0).toUpperCase()}</i>}
                <span>{look.name || t('Ohne Namen', 'Unnamed')}{look.project !== p.id ? ` · ${look.project_name}` : ''}</span>
                <button type="button" className="btn tiny ghost" onClick={() => setLook(null)} title={t('Look entfernen', 'Remove look')}>✕</button>
              </span>
            )}
            <button type="button" className={`btn small ghost${choosing ? ' on' : ''}`} aria-expanded={choosing} onClick={() => setChoosing((x) => !x)}>
              {look ? t('Andere Karte …', 'Another card …') : t('Karte wählen …', 'Choose a card …')}
            </button>
          </div>
          {choosing && (
            <CardLibrary first={p.id} only={(c) => !(c.project === p.id && c.id === card.id) && !!(c.url || c.description.trim())} taken={look ? [cardKey(look)] : []}
              empty={t('Noch keine andere Karte in deinen Projekten.', 'No other card in your projects yet.')}
              onPick={(c) => { setLook(c); setChoosing(false) }} onClose={() => setChoosing(false)} />
          )}
        </div>
      )}
      <label className="st-field">
        <span>{t('Name der neuen Karte', 'Name of the new card')}</span>
        <input value={name ?? preset} maxLength={80} onChange={(e) => setName(e.target.value)} />
      </label>
      {noModel && (
        <p className="hint warn small">{t('Dafür fehlt ein Bildmodell mit Referenzbildern, am besten FLUX 3 Klein. ', 'This needs an image model that takes reference images, best FLUX 3 Klein. ')}
          {onShowModels && <button type="button" className="btn tiny" onClick={onShowModels}>{t('Modelle', 'Models')}</button>}</p>
      )}
      <p className="muted small">{mode === 'same' && people
        ? t(`Stimme und LoRAs kommen mit. Die Karte „${card.name}“ bleibt unverändert.`, `Voice and LoRAs come along. The card “${card.name}” stays unchanged.`)
        : t(`Die Karte „${card.name}“ bleibt unverändert.`, `The card “${card.name}” stays unchanged.`)}</p>
      {problem && <p className="warn-text small" role="alert">{problem}</p>}
      <div className="st-actions">
        <button type="button" className="btn small primary" disabled={busy || noModel || open} onClick={() => void create()}
          title={open ? t('Erst eine Angabe ändern, etwas beschreiben oder einen Look wählen', 'First change a detail, describe something or choose a look') : undefined}>
          {busy ? t('Legt an …', 'Creating …') : t('Variante erzeugen', 'Create variant')}
        </button>
        <button type="button" className="btn small ghost" onClick={onClose}>{t('Abbrechen', 'Cancel')}</button>
        {open && <span className="muted small">{t('Was soll anders sein?', 'What should be different?')}</span>}
      </div>
    </div>
  )
}

/** Woher eine Karte kommt, mit den Bildern ihrer Vorlagen; „Lösen“ macht sie zu einer gewöhnlichen Karte */
export function VariantOrigin({ p, card, onDetach }: { p: StudioProject; card: StudioCharacter; onDetach: () => void }) {
  const v = card.variant
  if (!v) return null
  const pictures = [v.of, v.look].flatMap((x) => (x?.asset_id && p.assets[x.asset_id] ? [{ id: x.asset_id, name: x.name, url: p.assets[x.asset_id].url }] : []))
  return (
    <div className="cv-origin">
      {pictures.map((x) => <img key={x.id} src={x.url} alt="" title={x.name} />)}
      <span className="small">
        {v.mode === 'match' ? t(`Passend zu „${v.of.name}“`, `Matches “${v.of.name}”`)
          : v.look ? t(`Variante von „${v.of.name}“, Look von „${v.look.name}“`, `Variant of “${v.of.name}”, look from “${v.look.name}”`)
            : t(`Variante von „${v.of.name}“`, `Variant of “${v.of.name}”`)}
        {pictures.length > 0 && <><br /><span className="muted">{pictures.length > 1 ? t('Das Hauptbild entsteht nach diesen Bildern.', 'The main image is made from these pictures.')
          : t('Das Hauptbild entsteht nach diesem Bild.', 'The main image is made from this picture.')}</span></>}
      </span>
      <button type="button" className="btn tiny ghost" onClick={onDetach}
        title={t('Danach entsteht das Hauptbild wie bei jeder Karte nach Beschreibung und Vorlagen', 'The main image is then made like for any card, from the description and references')}>{t('Lösen', 'Detach')}</button>
    </div>
  )
}
