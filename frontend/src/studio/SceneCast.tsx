// Charakterkarten einer Szene im Studio (seit 1.9.1, Nutzer 9.12.2026: „Character card sollte im studio unter
// ausgewählter szene "picture" … gut zu finden sein … als aufklappmenü direkt als erstes“ und „eine Vorschau haben, und
// einen link zum "generieren" bereich. also hübsch und übersichtlich“). Die Karten des Projekts als Kacheln mit
// Vorschau, nach Art geordnet; angeklickt gehören sie zur Szene (params.characters). Je gewählter Karte ihre Ansichten als
// kleine Bilder: welche ins Startbild bzw. Standbild als Referenz mitgehen (params.cast_views, mindestens eine). Beim
// Zeigen auf ein Bild erscheint es groß neben dem Inspector. Der Server setzt die Beschreibung der Karten vor den Prompt
// und nimmt ihre LoRAs (studio._scene_cast, _character_look).
import { useState, type MouseEvent } from 'react'
import { type StudioCharacter, type StudioProject, type StudioScene } from '../api'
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
const KINDS: { kind: string; label: string }[] = [
  { kind: 'person', label: t('Figuren', 'Characters') },
  { kind: 'vehicle', label: t('Fahrzeuge', 'Vehicles') },
  { kind: 'prop', label: t('Requisiten', 'Props') },
  { kind: 'group', label: t('Gruppen', 'Groups') },
]
/** Art einer einzelnen Karte (Einzahl) */
const KIND_ONE: Record<string, string> = {
  person: t('Figur', 'Character'),
  vehicle: t('Fahrzeug', 'Vehicle'),
  prop: t('Requisite', 'Prop'),
  group: t('Gruppe', 'Group'),
}
const ORDER = ['closeup', 'main', 'front', 'three_quarter', 'profile', 'side', 'rear', 'back', 'interior', 'detail', 'sheet']
/** wie studio.START_ROLES: Person mit Gesicht und Körper, alles andere das Hauptbild */
const DEFAULT_ROLES: Record<string, string[]> = { person: ['closeup', 'main'], vehicle: ['main'], prop: ['main'], group: ['main'] }

type Peek = { url: string; label: string; top: number; left: number | null; right: number | null }

/** je Ansicht das gewählte Bild, sonst das neueste */
function viewsOf(c: StudioCharacter): { role: string; asset_id: string }[] {
  const imgs = c.images ?? []
  return ORDER.flatMap((role) => {
    const of = imgs.filter((i) => i.role === role)
    const pick = of.find((i) => i.chosen) ?? [...of].sort((a, b) => (b.at ?? 0) - (a.at ?? 0))[0]
    return pick ? [{ role, asset_id: pick.asset_id }] : []
  })
}

function cardsOf(p: StudioProject): StudioCharacter[] {
  return (p.characters ?? []).filter((c) => (c.images ?? []).length > 0)
}

/** Kopfzeile des Abschnitts: gewählte Karten oder der Stand */
export function sceneCastSummary(p: StudioProject, s: StudioScene): string {
  const ids: string[] = s.params?.characters ?? []
  const cards = cardsOf(p)
  const names = cards.filter((c) => ids.includes(c.id)).map((c) => c.name || '?')
  if (names.length) return names.join(', ')
  return cards.length ? t(`keine gewählt (${cards.length} im Projekt)`, `none chosen (${cards.length} in the project)`)
    : t('noch keine Karten', 'no cards yet')
}

export function SceneCast({ p, s, update, onOpenCast }: {
  p: StudioProject
  s: StudioScene
  update: (fields: Record<string, unknown>) => void
  /** Generieren → Charakterblätter mit diesem Projekt öffnen, auf Wunsch gleich bei einer Karte */
  onOpenCast?: (cardId?: string) => void
}) {
  const params = s.params || {}
  const chosen: string[] = params.characters ?? []
  const views: Record<string, string[]> = params.cast_views ?? {}
  const cards = cardsOf(p)
  const picked = cards.filter((c) => chosen.includes(c.id))
  const others = cards.filter((c) => !chosen.includes(c.id))
  const [more, setMore] = useState(false)
  const [peek, setPeek] = useState<Peek | null>(null)
  const url = (id: string) => p.assets[id]?.url ?? ''
  const rolesFor = (c: StudioCharacter): string[] => {
    const have = viewsOf(c).map((v) => v.role)
    const own = (views[c.id] ?? []).filter((r) => have.includes(r))
    if (own.length) return own
    const def = DEFAULT_ROLES[c.kind ?? 'person'].filter((r) => have.includes(r))
    return def.length ? def : have.slice(0, 1)
  }
  const toggleCard = (c: StudioCharacter) => {
    setPeek(null)
    update({ params: { characters: chosen.includes(c.id) ? chosen.filter((x) => x !== c.id) : [...chosen, c.id] } })
  }
  const toggleView = (c: StudioCharacter, role: string) => {
    const cur = rolesFor(c)
    if (cur.includes(role) && cur.length === 1) return // eine Ansicht bleibt; ganz ohne Bild: Karte abwählen
    const next = cur.includes(role) ? cur.filter((r) => r !== role) : [...cur, role]
    update({ params: { cast_views: { ...views, [c.id]: next } } })
  }
  // Vorschau groß neben dem Inspector (links davon, wenn dort Platz ist), fest im Fenster, damit nichts abschneidet
  const show = (e: MouseEvent<HTMLElement>, asset: string, label: string) => {
    const r = e.currentTarget.getBoundingClientRect()
    const size = 300
    const top = Math.max(8, Math.min(r.top - 40, window.innerHeight - size - 60))
    setPeek(r.left > size + 40
      ? { url: url(asset), label, top, left: null, right: window.innerWidth - r.left + 12 }
      : { url: url(asset), label, top, left: r.right + 12, right: null })
  }
  const hide = () => setPeek(null)
  const link = onOpenCast && (
    <button type="button" className="btn small ghost sc-open" onClick={() => onOpenCast()}
      title={t('Generieren → Charakterblätter mit diesem Projekt öffnen: Karten anlegen, Ansichten erzeugen und wählen',
        'Open Generate → Character sheets with this project: create cards, make and choose views')}>
      {cards.length ? t('Charakterblätter öffnen →', 'Open character sheets →') : t('Erste Karte anlegen →', 'Create the first card →')}
    </button>
  )

  if (!cards.length) {
    return (
      <div className="sc sc-empty">
        <p className="small">
          {t('Noch keine Charakterkarten in diesem Projekt. Eine Karte hält Gesicht, Kleidung oder Fahrzeug über alle Einstellungen gleich: einmal unter Generieren → Charakterblätter anlegen, dann gehen ihre Ansichten in jedes Startbild mit.',
            'No character cards in this project yet. A card keeps a face, clothes or a vehicle the same across every shot: create it once under Generate → Character sheets, then its views go into every start image.')}
        </p>
        {link}
      </div>
    )
  }

  const tile = (c: StudioCharacter) => {
    const on = chosen.includes(c.id)
    const thumb = viewsOf(c).find((v) => v.role === 'main') ?? viewsOf(c)[0]
    return (
      <button key={c.id} type="button" className={`sc-card kind-${c.kind ?? 'person'}${on ? ' on' : ''}`} onClick={() => toggleCard(c)}
        onMouseEnter={(e) => thumb && show(e, thumb.asset_id, c.name)} onMouseLeave={hide}
        aria-pressed={on}
        title={on ? t('Klick: aus der Szene nehmen', 'Click: remove from the scene') : t('Klick: in die Szene nehmen', 'Click: put into the scene')}>
        {thumb ? <img src={url(thumb.asset_id)} alt="" loading="lazy" decoding="async" /> : <span className="sc-noimg" />}
        <span className="sc-name">{c.name || t('Ohne Namen', 'Unnamed')}</span>
        {on && <span className="sc-check" aria-hidden="true">✓</span>}
      </button>
    )
  }
  const grid = (list: StudioCharacter[]) => KINDS.map(({ kind, label }) => {
    const of = list.filter((c) => (c.kind ?? 'person') === kind)
    if (!of.length) return null
    return (
      <div key={kind} className="sc-group">
        <span className="sc-group-head">{label}</span>
        <div className="sc-grid">{of.map(tile)}</div>
      </div>
    )
  })

  return (
    <div className="sc">
      {picked.map((c) => {
        const sel = rolesFor(c)
        const list = viewsOf(c)
        return (
          <div key={c.id} className="sc-pick">
            <div className="sc-pick-head">
              <strong>{c.name || t('Ohne Namen', 'Unnamed')}</strong>
              <span className="sc-kind">{KIND_ONE[c.kind ?? 'person'] ?? ''}</span>
              <span className="sc-pick-actions">
                {onOpenCast && (
                  <button type="button" className="btn tiny ghost" onClick={() => onOpenCast(c.id)}
                    title={t('Diese Karte unter Generieren → Charakterblätter öffnen', 'Open this card under Generate → Character sheets')}>
                    {t('Karte öffnen', 'Open card')}
                  </button>
                )}
                <button type="button" className="btn tiny ghost" onClick={() => toggleCard(c)}
                  title={t('Aus der Szene nehmen', 'Remove from the scene')}>✕</button>
              </span>
            </div>
            {c.description && <p className="sc-desc small" title={c.description}>{c.description}</p>}
            <div className="sc-views">
              {list.map((v) => (
                <button key={v.role} type="button" className={`sc-view${sel.includes(v.role) ? ' on' : ''}`}
                  onClick={() => toggleView(c, v.role)} aria-pressed={sel.includes(v.role)}
                  onMouseEnter={(e) => show(e, v.asset_id, `${c.name} · ${ROLE[v.role] ?? v.role}`)} onMouseLeave={hide}
                  title={sel.includes(v.role)
                    ? (sel.length === 1 ? t('Geht als Referenzbild mit (eine Ansicht bleibt immer)', 'Goes along as a reference image (one view always stays)')
                      : t('Geht als Referenzbild ins Startbild; Klick nimmt sie heraus', 'Goes into the start image as a reference; click to drop it'))
                    : t('Diese Ansicht ins Startbild mitgeben', 'Send this view into the start image')}>
                  <img src={url(v.asset_id)} alt="" loading="lazy" decoding="async" />
                  <span>{ROLE[v.role] ?? v.role}</span>
                </button>
              ))}
            </div>
          </div>
        )
      })}
      {picked.length > 0 && others.length > 0 && (
        <button type="button" className="sc-more" onClick={() => setMore(!more)} aria-expanded={more}>
          {more ? t('Weitere Karten ausblenden', 'Hide the other cards') : t(`+ weitere Karten (${others.length})`, `+ more cards (${others.length})`)}
        </button>
      )}
      {(picked.length === 0 || more) && grid(others)}
      <p className="muted small">
        {picked.length
          ? t('„Startbild erzeugen“ nimmt die markierten Ansichten als Referenzbilder (FLUX 3) und setzt die Beschreibung der Karten vor den Prompt; ihre LoRAs gehen ins Bild und ins Video. Für eine Seitenaufnahme die Seite markieren. Nur Karten wählen, die im Bild zu sehen sind: jede weitere Person kostet Gesichtsgröße.',
            '"Generate start image" takes the marked views as reference images (FLUX 3) and puts the cards\' descriptions before the prompt; their LoRAs go into the picture and the video. For a side shot, mark the side view. Only choose cards that are seen in the shot: every extra person costs face size.')
          : t('Karten anklicken, die in dieser Einstellung zu sehen sind.', 'Click the cards that are seen in this shot.')}
      </p>
      {link}
      {peek && (
        <div className="sc-peek" style={{ top: peek.top, ...(peek.right !== null ? { right: peek.right } : { left: peek.left ?? 0 }) }}>
          <img src={peek.url} alt="" />
          <span>{peek.label}</span>
        </div>
      )}
    </div>
  )
}
