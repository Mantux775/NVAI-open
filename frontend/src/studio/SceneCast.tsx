// Charakterkarten einer Szene im Studio (seit 1.9.1, Nutzer 9.12.2026: „Character card sollte im studio unter
// ausgewählter szene "picture" … gut zu finden sein … als aufklappmenü direkt als erstes“ und „eine Vorschau haben, und
// einen link zum "generieren" bereich. also hübsch und übersichtlich“). Die Karten des Projekts als Kacheln mit
// Vorschau, nach Art geordnet; angeklickt gehören sie zur Szene (params.characters). Je gewählter Karte ihre Ansichten als
// kleine Bilder: welche ins Startbild bzw. Standbild als Referenz mitgehen (params.cast_views, mindestens eine). Beim
// Zeigen auf ein Bild erscheint es groß neben dem Inspector. Der Server setzt die Beschreibung der Karten vor den Prompt
// und nimmt ihre LoRAs (studio._scene_cast, _character_look). Seit 1.9.15 auch Karten ohne Bilder, vor allem Figuren aus
// einer LoRA (Nutzer 22.12.2026: „bei einer szene auch“): hier anlegen, wählen, die LoRA für diese Szene abschalten; je
// Karte steht da, woher ihr Aussehen kommt.
import { useLayoutEffect, useRef, useState, type MouseEvent } from 'react'
import { type ModelInfo, type StudioCharacter, type StudioProject, type StudioScene } from '../api'
import { AddLoraCharacter } from '../components/LoraCharacter'
import { VIEW_LABEL as ROLE, cardLoras, cardsHeld, cardVisible, loraShort, startCandidates, startImageModel, takesPictures } from '../flow/studio/logic'
import { t } from '../i18n'
import { decimal } from './time'

/** passt unter das kleine Bild (56 px) */
const SHORT: Record<string, string> = { main: t('Hauptbild', 'Main'), closeup: t('Nah', 'Close-up'), three_quarter: t('Schräg', 'Angled') }
export const KINDS: { kind: string; label: string }[] = [
  { kind: 'person', label: t('Figuren', 'Characters') },
  { kind: 'vehicle', label: t('Fahrzeuge', 'Vehicles') },
  { kind: 'prop', label: t('Requisiten', 'Props') },
  { kind: 'group', label: t('Gruppen', 'Groups') },
]
/** Art einer einzelnen Karte (Einzahl) */
export const KIND_ONE: Record<string, string> = {
  person: t('Figur', 'Character'),
  vehicle: t('Fahrzeug', 'Vehicle'),
  prop: t('Requisit', 'Prop'),
  group: t('Gruppe', 'Group'),
}
const ORDER = ['closeup', 'main', 'front', 'three_quarter', 'profile', 'side', 'rear', 'back', 'interior', 'detail', 'sheet']
/** wie studio.START_ROLES: Person mit Gesicht und Körper, alles andere das Hauptbild */
const DEFAULT_ROLES: Record<string, string[]> = { person: ['closeup', 'main'], vehicle: ['main'], prop: ['main'], group: ['main'] }

type Peek = { url: string; label: string; top: number; left: number | null; right: number | null }

/** je Ansicht das gewählte Bild, sonst das neueste */
export function viewsOf(c: StudioCharacter): { role: string; asset_id: string }[] {
  const imgs = c.images ?? []
  return ORDER.flatMap((role) => {
    const of = imgs.filter((i) => i.role === role)
    const pick = of.find((i) => i.chosen) ?? [...of].sort((a, b) => (b.at ?? 0) - (a.at ?? 0))[0]
    return pick ? [{ role, asset_id: pick.asset_id }] : []
  })
}

/** Karten, die im Bild etwas bewirken, dazu schon gewählte (eine reine Stimme ließe sich sonst nicht abwählen) */
function cardsOf(p: StudioProject, chosen: string[]): StudioCharacter[] {
  return (p.characters ?? []).filter((c) => cardVisible(c) || chosen.includes(c.id))
}

/** Kopfzeile des Abschnitts: gewählte Karten oder der Stand */
export function sceneCastSummary(p: StudioProject, s: StudioScene): string {
  const ids: string[] = s.params?.characters ?? []
  const cards = cardsOf(p, ids)
  const names = cards.filter((c) => ids.includes(c.id)).map((c) => c.name || '?')
  if (names.length) return names.join(', ')
  return cards.length ? t(`keine gewählt (${cards.length} im Projekt)`, `none chosen (${cards.length} in the project)`)
    : t('noch keine Karten', 'no cards yet')
}

export function SceneCast({ p, s, models, model, activeImage, update, onAddLora, onOpenCast }: {
  p: StudioProject
  s: StudioScene
  models: ModelInfo[]
  /** Modell der Szene (Video- oder Bildmodell) */
  model?: ModelInfo
  /** aktives Bildmodell (für LoRAs, die keins der vorgewählten nimmt) */
  activeImage?: string | null
  update: (fields: Record<string, unknown>) => void
  /** Karte aus einer LoRA anlegen und gleich in diese Szene nehmen */
  onAddLora: (loraId: string) => Promise<unknown>
  /** Generieren → Charakterblätter mit diesem Projekt öffnen, auf Wunsch gleich bei einer Karte */
  onOpenCast?: (cardId?: string) => void
}) {
  const params = s.params || {}
  const chosen: string[] = params.characters ?? []
  const views: Record<string, string[]> = params.cast_views ?? {}
  const cards = cardsOf(p, chosen)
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
  // Mehrere Karten nacheinander anklicken: Die übrigen bleiben offen und stehen still, die gewählte legt sich darüber. Bis
  // 1.10.1 klappte die Auswahl nach der ersten zu.
  const rest = useRef<HTMLDivElement>(null)
  const holdAt = useRef<{ top: number; until: number } | null>(null)
  useLayoutEffect(() => {
    const el = rest.current
    const at = holdAt.current
    if (!el || !at) return
    if (performance.now() > at.until) { holdAt.current = null; return }
    const off = el.getBoundingClientRect().top - at.top
    if (Math.abs(off) < 1) return
    let box = el.parentElement
    while (box && !(box.scrollHeight > box.clientHeight && /auto|scroll/.test(getComputedStyle(box).overflowY))) box = box.parentElement
    box?.scrollBy({ top: off, behavior: 'instant' })
  })
  const toggleCard = (c: StudioCharacter) => {
    setPeek(null)
    if (!chosen.includes(c.id)) {
      setMore(true)
      if (rest.current) holdAt.current = { top: rest.current.getBoundingClientRect().top, until: performance.now() + 1500 }
    }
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
  // Woher das Aussehen kommt: Startbild einer Videoszene (dessen Modell wählt der Server) oder das Modell des Standbilds
  const still = s.kind === 'image'
  const off: string[] = params.loras_off ?? []
  const imageModel = still ? model : startImageModel(models, p, s, activeImage)
  const inScene = picked.filter((c) => c.loras.length > 0 || (c.images ?? []).length > 0)
  const held = cardsHeld(inScene, imageModel, models, off)
  const better = still && imageModel && held.length < inScene.length
    ? startCandidates(models, inScene, activeImage).find((m) => cardsHeld(inScene, m, models, off).length === inScene.length) : undefined
  const look = (c: StudioCharacter): { text: string; ok: boolean } | null => {
    if (!imageModel || !cardVisible(c)) return null
    const name = loraShort(imageModel.name)
    const what = still ? t('Bild', 'Picture') : t('Startbild', 'Start image')
    const lora = cardLoras(c, imageModel, models, off).length > 0
    const video = !still && cardLoras(c, model, models, off).length > 0 ? t(' Im Video gilt die LoRA auch.', ' The LoRA applies in the video too.') : ''
    if (lora && !held.includes(c)) {
      return { ok: false, text: t(`${what}: ${name} mit der LoRA, sie vermischt sich hier mit der anderen Figur aus einer LoRA.`,
        `${what}: ${name} with the LoRA, here it mixes with the other character from a LoRA.`) + video }
    }
    if (lora) return { ok: true, text: t(`${what}: ${name} mit der LoRA.`, `${what}: ${name} with the LoRA.`) + video }
    if ((c.images ?? []).length && takesPictures(imageModel)) {
      return { ok: true, text: t(`${what}: ${name} nach den Bildern der Karte.`, `${what}: ${name} from the pictures of the card.`) + video }
    }
    if (!c.loras.length && !(c.images ?? []).length) return { ok: true, text: t(`${what}: ${name} nach der Beschreibung.`, `${what}: ${name} from the description.`) }
    return { ok: !!video, text: t(`${what}: ${name} kennt sie nur aus der Beschreibung.`, `${what}: ${name} knows it only from the description.`) + video }
  }
  const unused = !!imageModel && !takesPictures(imageModel) // die Ansichten gehen bei diesem Modell nicht mit
  const toggleLora = (id: string, on: boolean) =>
    update({ params: { loras_off: on ? off.filter((x) => x !== id) : [...off, id] } })
  const addLora = <AddLoraCharacter cards={p.characters ?? []} models={models} onAdd={onAddLora}
    title={t('Karte aus einer LoRA anlegen und in diese Szene nehmen. Bei selbst trainierten kommen Bild, Beschreibung und Stärke aus dem Training.',
      'Create a card from a LoRA and put it into this scene. For LoRAs trained here, picture, description and strength come from the training.')} />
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
          {t('Noch keine Charakterkarten in diesem Projekt. Eine Karte hält Gesicht, Kleidung oder Fahrzeug über alle Einstellungen gleich: mit Bildern aus Generieren → Charakterblätter oder mit einer LoRA.',
            'No character cards in this project yet. A card keeps a face, clothes or a vehicle the same across every shot: with pictures from Generate → Character sheets or with a LoRA.')}
        </p>
        <div className="st-actions">{link}{addLora}</div>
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
        {thumb ? <img src={url(thumb.asset_id)} alt="" loading="lazy" decoding="async" />
          : <span className="sc-noimg" aria-hidden="true">{(c.name || '?').trim().charAt(0).toUpperCase()}</span>}
        <span className="sc-name">{c.name || t('Ohne Namen', 'Unnamed')}</span>
        {c.loras.length > 0 && <span className="sc-has">LoRA</span>}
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
        const from = look(c)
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
            {list.length > 0 && <div className="sc-views">
              {list.map((v) => (
                <button key={v.role} type="button" className={`sc-view${sel.includes(v.role) ? ' on' : ''}${unused ? ' idle' : ''}`}
                  onClick={() => toggleView(c, v.role)} aria-pressed={sel.includes(v.role)}
                  onMouseEnter={(e) => show(e, v.asset_id, `${c.name} · ${ROLE[v.role] ?? v.role}`)} onMouseLeave={hide}
                  title={unused
                    ? t(`${loraShort(imageModel!.name)} nimmt keine Referenzbilder; die Auswahl gilt, sobald ein Modell mit Referenzbildern rechnet.`,
                      `${loraShort(imageModel!.name)} takes no reference images; the choice counts as soon as a model with references computes.`)
                    : sel.includes(v.role)
                    ? (sel.length === 1 ? t('Geht als Referenzbild mit (eine Ansicht bleibt immer)', 'Goes along as a reference image (one view always stays)')
                      : t('Geht als Referenzbild ins Startbild; Klick nimmt sie heraus', 'Goes into the start image as a reference; click to drop it'))
                    : t('Diese Ansicht ins Startbild mitgeben', 'Send this view into the start image')}>
                  <img src={url(v.asset_id)} alt="" loading="lazy" decoding="async" />
                  <span>{SHORT[v.role] ?? ROLE[v.role] ?? v.role}</span>
                </button>
              ))}
            </div>}
            {c.loras.map((l) => {
              const m = models.find((x) => x.id === l.model_id)
              return (
                <label key={l.model_id} className="st-check sc-lora"
                  title={t('LoRA dieser Karte in dieser Szene nutzen. Ausgeschaltet kommt die Figur aus ihren Bildern.', 'Use the LoRA of this card in this scene. Switched off, the character comes from its pictures.')}>
                  <input type="checkbox" checked={!off.includes(l.model_id)} onChange={(e) => toggleLora(l.model_id, e.target.checked)} />
                  <span>{t(`LoRA: ${loraShort(m?.name ?? l.model_id)} (Stärke ${decimal(String(l.strength))})`,
                    `LoRA: ${loraShort(m?.name ?? l.model_id)} (strength ${l.strength})`)}</span>
                  {models.length > 0 && !m?.installed && <span className="warn-text small">{t('nicht geladen', 'not downloaded')}</span>}
                </label>
              )
            })}
            {from && <p className={`sc-from small ${from.ok ? 'muted' : 'warn-text'}`}>{from.text}</p>}
          </div>
        )
      })}
      {better && (
        <button type="button" className="btn small sc-better" onClick={() => update({ model_id: better.id })}>
          {t(`${loraShort(better.name)} für diese Szene nehmen`, `Use ${loraShort(better.name)} for this scene`)}
        </button>
      )}
      {picked.length > 0 && others.length > 0 && (
        <button type="button" className="sc-more" onClick={() => setMore(!more)} aria-expanded={more}>
          {more ? t('Weitere Karten ausblenden', 'Hide the other cards') : t(`+ weitere Karten (${others.length})`, `+ more cards (${others.length})`)}
        </button>
      )}
      {(picked.length === 0 || more) && others.length > 0 && <div ref={rest}>{grid(others)}</div>}
      <p className="muted small">
        {picked.length && still
          ? t('Die Beschreibung der Karten kommt vor den Prompt, dazu ihre LoRA oder die markierten Ansichten als Referenzbilder, je nachdem, was das Bildmodell nimmt. Nur Karten wählen, die im Bild zu sehen sind.',
            'The cards\' descriptions go before the prompt, plus their LoRA or the marked views as reference images, depending on what the image model takes. Only choose cards that are seen in the picture.')
          : picked.length
          ? t('„Startbild erzeugen“ setzt die Beschreibung der Karten vor den Prompt und nimmt das Modell, das die meisten von ihnen hält: ihre LoRA oder die markierten Ansichten als Referenzbilder (FLUX 3). Für eine Seitenaufnahme die Seite markieren. Nur Karten wählen, die im Bild zu sehen sind: jede weitere Person kostet Gesichtsgröße.',
            '"Generate start image" puts the cards\' descriptions before the prompt and takes the model that keeps most of them: their LoRA, or the marked views as reference images (FLUX 3). For a side shot, mark the side view. Only choose cards that are seen in the shot: every extra person costs face size.')
          : t('Karten anklicken, die in dieser Einstellung zu sehen sind.', 'Click the cards that are seen in this shot.')}
      </p>
      <div className="st-actions">{link}{addLora}</div>
      {peek && (
        <div className="sc-peek" style={{ top: peek.top, ...(peek.right !== null ? { right: peek.right } : { left: peek.left ?? 0 }) }}>
          <img src={peek.url} alt="" />
          <span>{peek.label}</span>
        </div>
      )}
    </div>
  )
}
