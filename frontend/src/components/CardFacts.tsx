// Angaben einer Charakterkarte neben ihrer Art (seit 1.10.0; Nutzer 23.12.2026: „neben "Kind" (Art des characters) wennes ein
// character ist, soll es fragen mänlich weiblich, den alter. das wird in den promts übernommen. sonnst kommt ein junge aus dem
// Papa raus … genau so ein system auch für andere wie Prop oder Vehicle oder group. sinnvolle eingaben“). Der Server
// (card_facts.py) setzt daraus und aus der Beschreibung den Satz, der in Hauptbild, Ansichten und Startbildern steht. Dieselben
// Felder in Charakterblätter, Studio → Projekt und im Assistenten.
import { useId } from 'react'
import type { CastKind } from '../api'
import { useDraft } from '../studio/fields'
import { getLang, t } from '../i18n'

export type CardFactValues = Record<string, string | number>
/** null entfernt eine Angabe */
export type CardFactChange = Record<string, string | number | null>

type Pair = [value: string, label: string]
type Spec = { key: string; label: string; choices?: Pair[]; number?: [number, number]; suggest?: Pair[]; placeholder?: string; wide?: boolean }

const CONDITION: Pair[] = [['new', t('neu', 'new')], ['clean', t('gepflegt', 'clean')], ['used', t('gebraucht', 'used')], ['worn', t('abgenutzt', 'worn')], ['broken', t('kaputt', 'broken')]]
const COLORS: Pair[] = [['black', t('schwarz', 'black')], ['white', t('weiß', 'white')], ['gray', t('grau', 'gray')], ['silver', t('silbern', 'silver')], ['red', t('rot', 'red')],
  ['orange', 'orange'], ['yellow', t('gelb', 'yellow')], ['green', t('grün', 'green')], ['olive green', t('olivgrün', 'olive green')], ['blue', t('blau', 'blue')],
  ['turquoise', t('türkis', 'turquoise')], ['brown', t('braun', 'brown')], ['beige', 'beige'], ['pink', t('rosa', 'pink')], ['gold', t('golden', 'gold')]]
const AGES: Pair[] = [['young', t('jung', 'young')], ['adult', t('erwachsen', 'adult')], ['old', t('alt', 'old')]]

const SPECS: Record<CastKind, Spec[]> = {
  person: [
    { key: 'being', label: t('Wesen', 'Being'), choices: [['human', t('Mensch', 'human')], ['animal', t('Tier', 'animal')], ['creature', t('Fantasiewesen, Roboter', 'creature, robot')]] },
    { key: 'gender', label: t('Geschlecht', 'Gender'), choices: [['male', t('männlich', 'male')], ['female', t('weiblich', 'female')]] },
    { key: 'age', label: t('Alter in Jahren', 'Age in years'), number: [0, 120], placeholder: t('z. B. 42', 'e.g. 42') },
    { key: 'stage', label: t('Alter', 'Age'), choices: AGES },
  ],
  vehicle: [
    { key: 'type', label: t('Typ', 'Type'), wide: true, placeholder: t('z. B. pickup truck', 'e.g. pickup truck'), suggest: [['car', t('Auto', 'car')], ['pickup truck', t('Pick-up', 'pickup truck')],
      ['van', t('Transporter', 'van')], ['truck', t('Lastwagen', 'truck')], ['bus', 'bus'], ['motorcycle', t('Motorrad', 'motorcycle')], ['bicycle', t('Fahrrad', 'bicycle')],
      ['tractor', t('Traktor', 'tractor')], ['steam train', t('Dampfzug', 'steam train')], ['sailing ship', t('Segelschiff', 'sailing ship')], ['motorboat', t('Motorboot', 'motorboat')],
      ['airplane', t('Flugzeug', 'airplane')], ['helicopter', t('Hubschrauber', 'helicopter')], ['spaceship', t('Raumschiff', 'spaceship')]] },
    { key: 'era', label: t('Baujahr', 'Era'), placeholder: t('z. B. 1970s', 'e.g. 1970s'), suggest: ([['1920s', t('1920er', '1920s')], ['1930s', t('1930er', '1930s')], ['1950s', t('1950er', '1950s')], ['1960s', t('1960er', '1960s')],
      ['1970s', t('1970er', '1970s')], ['1980s', t('1980er', '1980s')], ['1990s', t('1990er', '1990s')], ['modern', 'modern'], ['futuristic', t('futuristisch', 'futuristic')]]) },
    { key: 'color', label: t('Farbe', 'Color'), placeholder: t('z. B. red', 'e.g. red'), suggest: COLORS },
    { key: 'condition', label: t('Zustand', 'Condition'), choices: CONDITION },
    { key: 'drive', label: t('Lenkrad', 'Steering wheel'), choices: [['left', t('links', 'left')], ['right', t('rechts', 'right')]] },
  ],
  prop: [
    { key: 'type', label: t('Was ist es?', 'What is it?'), wide: true, placeholder: t('z. B. lantern', 'e.g. lantern'), suggest: [['book', t('Buch', 'book')], ['lantern', t('Laterne', 'lantern')], ['backpack', t('Rucksack', 'backpack')],
      ['guitar', t('Gitarre', 'guitar')], ['sword', t('Schwert', 'sword')], ['treasure chest', t('Schatzkiste', 'treasure chest')], ['teddy bear', t('Teddybär', 'teddy bear')], ['umbrella', t('Regenschirm', 'umbrella')],
      ['bottle', t('Flasche', 'bottle')], ['chair', t('Stuhl', 'chair')]] },
    { key: 'size', label: t('Größe', 'Size'), placeholder: t('z. B. hand-sized', 'e.g. hand-sized'), suggest: [['hand-sized', t('handgroß', 'hand-sized')], ['as long as a forearm', t('unterarmlang', 'as long as a forearm')],
      ['waist-high', t('hüfthoch', 'waist-high')], ['as tall as a person', t('mannshoch', 'as tall as a person')], ['as big as a car', t('groß wie ein Auto', 'as big as a car')]] },
    { key: 'material', label: t('Material', 'Material'), placeholder: t('z. B. wood', 'e.g. wood'), suggest: [['wood', t('Holz', 'wood')], ['metal', t('Metall', 'metal')], ['brass', t('Messing', 'brass')], ['leather', t('Leder', 'leather')],
      ['fabric', t('Stoff', 'fabric')], ['glass', t('Glas', 'glass')], ['plastic', t('Kunststoff', 'plastic')], ['stone', t('Stein', 'stone')], ['paper', t('Papier', 'paper')]] },
    { key: 'color', label: t('Farbe', 'Color'), placeholder: t('z. B. red', 'e.g. red'), suggest: COLORS },
    { key: 'condition', label: t('Zustand', 'Condition'), choices: CONDITION },
  ],
  group: [
    { key: 'count', label: t('Anzahl', 'Count'), number: [2, 40], placeholder: t('z. B. 5', 'e.g. 5') },
    { key: 'who', label: t('Wer?', 'Who?'), choices: [['men', t('Männer', 'men')], ['women', t('Frauen', 'women')], ['mixed', t('gemischt', 'mixed')], ['children', t('Kinder', 'children')]] },
    { key: 'ages', label: t('Alter', 'Age'), choices: [...AGES, ['mixed', t('gemischt', 'mixed')]] },
    { key: 'role', label: t('Rolle', 'Role'), wide: true, placeholder: t('z. B. villagers', 'e.g. villagers'), suggest: [['family', t('Familie', 'family')], ['villagers', t('Dorfbewohner', 'villagers')], ['tourists', t('Touristen', 'tourists')],
      ['musicians', t('Musiker', 'musicians')], ['soldiers', t('Soldaten', 'soldiers')], ['football team', t('Fußballmannschaft', 'football team')], ['school class', t('Schulklasse', 'school class')], ['office workers', t('Büroangestellte', 'office workers')]] },
  ],
}

/** Tiere und Wesen haben kein Alter in Jahren: Ein Hund ist mit 12 alt, ein Drache mit 300 jung */
const shownSpecs = (kind: CastKind, value: CardFactValues) =>
  SPECS[kind].filter((s) => kind !== 'person' || (value.being && value.being !== 'human' ? s.key !== 'age' : s.key !== 'stage'))

/** Kurz und englisch für das Drehbuch: „male, 42 years old“ */
export const factWords = (f: CardFactValues): string => {
  if (f.being && f.being !== 'human') return [f.stage, f.gender].filter(Boolean).join(' ')
  return [f.gender, f.age !== undefined && f.age !== '' ? `${f.age} years old` : ''].filter(Boolean).join(', ')
}

export function CardFacts({ kind, value, onChange, field = 'st-field', lora = false }: {
  kind: CastKind
  value: CardFactValues
  onChange: (change: CardFactChange) => void
  /** Aussehen der Felder: Studio und Charakterblätter „st-field“, Assistent „wz-field“ */
  field?: 'st-field' | 'wz-field'
  /** Karte mit LoRA: Die LoRA kennt die Figur schon, kein Hinweis auf fehlende Angaben */
  lora?: boolean
}) {
  const human = kind === 'person' && (!value.being || value.being === 'human')
  return (
    <div className="card-facts">
      <div className="card-facts-row">
        {shownSpecs(kind, value).map((s) => <FactField key={`${kind}-${s.key}`} spec={s} value={value[s.key]} field={field} onChange={(v) => onChange({ [s.key]: v })} />)}
      </div>
      {human && !lora && (!value.gender || value.age === undefined) && (
        <p className="muted small">{t('Geschlecht und Alter stehen in jedem Prompt. Fehlen sie, rät das Modell: In Trickstilen wird aus einem Vater leicht ein Junge.',
          'Gender and age go into every prompt. Without them the model guesses: in animated styles a father easily becomes a boy.')}</p>
      )}
    </div>
  )
}

function FactField({ spec, value, field, onChange }: { spec: Spec; value: string | number | undefined; field: string; onChange: (v: string | number | null) => void }) {
  const list = useId()
  const [v, setV, commit] = useDraft(value === undefined ? '' : String(value), (text) => {
    const x = text.trim()
    if (!x) return onChange(null)
    if (!spec.number) return onChange(x)
    const n = Number(x.replace(',', '.'))
    if (!Number.isFinite(n) || n < spec.number[0] || n > spec.number[1]) return false
    return onChange(Math.floor(n))
  })
  if (spec.choices) {
    // Das Wesen ist immer etwas: ohne Wahl ein Mensch
    const first = spec.key === 'being' ? spec.choices[0][0] : ''
    return (
      <label className={field}>
        <span>{spec.label}</span>
        <select value={String(value ?? first)} onChange={(e) => onChange(e.target.value === first ? null : e.target.value)}>
          {!first && <option value="">{t('offen', 'open')}</option>}
          {spec.choices.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
        </select>
      </label>
    )
  }
  return (
    <label className={`${field}${spec.wide ? ' wide' : ''}`}>
      <span>{spec.label}</span>
      <input value={v} placeholder={spec.placeholder} inputMode={spec.number ? 'numeric' : undefined} list={spec.suggest ? list : undefined}
        title={spec.number ? t(`${spec.number[0]} bis ${spec.number[1]}`, `${spec.number[0]} to ${spec.number[1]}`) : spec.suggest ? t('Auswählen oder selbst schreiben, am besten englisch', 'Pick one or type your own') : undefined}
        onChange={(e) => setV(e.target.value)} onBlur={() => commit()} onKeyDown={(e) => { if (e.key === 'Enter') (e.target as HTMLInputElement).blur() }} />
      {spec.suggest && (
        <datalist id={list}>
          {spec.suggest.map(([id, label]) => <option key={id} value={id} label={getLang() === 'en' || label === id ? undefined : label} />)}
        </datalist>
      )}
    </label>
  )
}
