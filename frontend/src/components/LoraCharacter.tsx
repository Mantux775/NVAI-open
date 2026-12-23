// Figuren aus LoRAs (seit 1.9.15; Nutzer 22.12.2026: „ein character soll auch als lora eingebunden werden können“, „bei
// einer szene auch“). „+ Figur aus LoRA“ und die LoRA-Zeilen einer Karte, gleich im Projekt, in der Szene und unter
// Charakterblätter. Der Server füllt die neue Karte (character.add mit from_lora): Name, Stärke und bei hier
// trainierten LoRAs Beschreibung und Bild aus dem Datensatz.
import { useState } from 'react'
import { LORA_BASE_LABEL, type ModelInfo, type StudioCharacter } from '../api'
import { isLookLora, loraShort } from '../flow/studio/logic'
import { t } from '../i18n'
import { StrengthInput } from '../studio/fields'

const baseName = (family: string) => LORA_BASE_LABEL[family] ?? family

/** Auswahl „+ Figur aus LoRA …“: eigene zuerst, dann geladene für Bild- und Videomodelle. LoRAs, die schon an einer Karte
 *  hängen, fehlen hier. Ohne passende LoRA zeigt sie nichts. */
export function AddLoraCharacter({ cards, models, onAdd, title }: {
  /** Karten, die es schon gibt (ihre LoRAs fehlen in der Liste) */
  cards: Pick<StudioCharacter, 'loras'>[]
  models: ModelInfo[]
  onAdd: (loraId: string) => Promise<unknown>
  title?: string
}) {
  const [busy, setBusy] = useState(false)
  const free = models.filter((m) => isLookLora(m) && !cards.some((c) => c.loras.some((l) => l.model_id === m.id)))
  const mine = free.filter((m) => m.trained || m.uploaded).reverse() // zuletzt trainierte zuerst
  const rest = free.filter((m) => !m.trained && !m.uploaded)
  const forImages = (m: ModelInfo) => models.some((x) => x.kind === 'image' && (x.lora_bases ?? []).includes(m.family))
  const groups = [
    { label: t('Meine LoRAs', 'My LoRAs'), list: mine },
    { label: t('Weitere für Bildmodelle', 'Others for image models'), list: rest.filter(forImages) },
    { label: t('Weitere für Videomodelle', 'Others for video models'), list: rest.filter((m) => !forImages(m)) },
  ].filter((g) => g.list.length)
  if (!groups.length) return null
  return (
    <select className="sc-add-lora" value="" disabled={busy} aria-label={t('Figur aus LoRA', 'Character from LoRA')}
      title={title ?? t('Karte aus einer LoRA anlegen. Bei selbst trainierten kommen Bild, Beschreibung und Stärke aus dem Training.',
        'Create a card from a LoRA. For LoRAs trained here, picture, description and strength come from the training.')}
      onChange={async (e) => {
        const id = e.target.value
        if (!id) return
        setBusy(true)
        try { await onAdd(id) } finally { setBusy(false) }
      }}>
      <option value="">{busy ? t('Figur wird angelegt …', 'Creating the character …') : t('+ Figur aus LoRA …', '+ Character from LoRA …')}</option>
      {groups.map((g) => (
        <optgroup key={g.label} label={g.label}>
          {/* eigene mit vollem Namen: zwei Fassungen unterscheiden sich oft nur in der Klammer */}
          {g.list.map((m) => <option key={m.id} value={m.id}>{mine.includes(m) ? m.name : loraShort(m.name)}</option>)}
        </optgroup>
      ))}
    </select>
  )
}

/** LoRAs einer Karte: Stärke, entfernen, hinzufügen */
export function CardLoras({ c, models, onChange, onShowModels }: {
  c: StudioCharacter
  models: ModelInfo[]
  onChange: (loras: StudioCharacter['loras']) => void
  onShowModels?: () => void
}) {
  const label = (id: string) => loraShort(models.find((x) => x.id === id)?.name ?? id)
  const loraModels = models.filter(isLookLora) // ohne Turbo-LoRAs und solche für eine Funktion (Schleife, Zeitlupe …)
  const own = (m: ModelInfo) => !!(m.trained || m.uploaded)
  const usable = loraModels.filter((m) => !c.loras.some((l) => l.model_id === m.id))
  const free = [...usable.filter(own).reverse(), ...usable.filter((m) => !own(m))]
  return (
    <div className="st-field">
      <span>{t('Eigene LoRAs (je Szene gilt, was zum Modell passt)', 'Its own LoRAs (each scene uses those that fit its model)')}</span>
      {c.loras.map((l) => {
        const m = models.find((x) => x.id === l.model_id)
        return (
          <div key={l.model_id} className="st-lora-row">
            <span className="st-lora-name" title={m?.trigger ? `Trigger: ${m.trigger}` : ''}>
              <span>{label(l.model_id)}</span>
              <span className={m?.installed || !models.length ? 'muted small' : 'warn-text small'}>
                {m ? (m.installed ? baseName(m.family) : t('nicht geladen', 'not downloaded')) : models.length ? t('fehlt', 'missing') : '…'}
              </span>
            </span>
            <StrengthInput value={l.strength}
              onCommit={(v) => onChange(c.loras.map((x) => (x.model_id === l.model_id ? { ...x, strength: v } : x)))} />
            <button type="button" className="btn small ghost" title={t('LoRA entfernen', 'Remove LoRA')}
              onClick={() => onChange(c.loras.filter((x) => x.model_id !== l.model_id))}>✕</button>
          </div>
        )
      })}
      {loraModels.length > 0 ? (
        <select value="" aria-label={t('LoRA hinzufügen', 'Add a LoRA')}
          onChange={(e) => {
            const m = models.find((x) => x.id === e.target.value)
            if (m) onChange([...c.loras, { model_id: m.id, strength: m.features?.strength ?? 0.8 }])
          }}>
          <option value="">{t('+ LoRA hinzufügen …', '+ Add LoRA …')}</option>
          {free.map((m) => (
            <option key={m.id} value={m.id}>{own(m) ? m.name : loraShort(m.name)} ({baseName(m.family)})</option>
          ))}
        </select>
      ) : (
        <span className="small">{t('Noch keine LoRA geladen: unter „Modelle“ suchen oder eine eigene LoRA-Datei hinzufügen.',
          'No LoRA downloaded yet: search under "Models" or add your own LoRA file.')}
        {onShowModels && (
          <>{' '}<button type="button" className="link-btn small" onClick={onShowModels}>{t('Unter „Modelle“ suchen', 'Search under “Models”')}</button></>
        )}</span>
      )}
    </div>
  )
}
