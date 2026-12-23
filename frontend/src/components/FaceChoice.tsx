// Wessen Gesicht, und das wievielte im Bild (seit 1.9.16): für „Gesicht nachrechnen“ bei mehreren Personen, im Studio und
// unter Generieren. Ohne Angabe nimmt der Server das deutlichste Gesicht; mit der Vorlage der ersten Figur bekäme dann
// womöglich eine andere Person deren Gesicht.
import { t } from '../i18n'

export interface FacePerson { asset_id: string; name: string }

export function FaceChoice({ people, who, onWho, left, onLeft }: {
  /** Personen mit ihrer Gesichtsvorlage; leer = nur eine Vorlage, dann ohne die Frage „Wessen Gesicht?“ */
  people: FacePerson[]
  who?: string | null
  /** ohne Rückruf entfällt „Wessen Gesicht?“ (Weg „Mit Ton“: keine Vorlage) */
  onWho?: (assetId: string) => void
  /** 0 = ganz links, null = nicht angegeben */
  left: number | null
  onLeft: (i: number | null) => void
}) {
  return (
    <>
      {people.length > 0 && onWho && (
        <div className="st-field">
          <span>{t('Wessen Gesicht?', 'Whose face?')}</span>
          <div className="flow-seg" role="group" aria-label={t('Wessen Gesicht?', 'Whose face?')}>
            {people.map((c) => (
              <button key={c.asset_id} type="button" aria-pressed={who === c.asset_id} title={t('Gesicht aus dieser Charakterkarte nehmen', 'Take the face from this character card')}
                onClick={() => onWho(c.asset_id)}>
                {c.name || t('ohne Namen', 'no name')}
              </button>
            ))}
          </div>
        </div>
      )}
      <label className="st-field">
        <span>{t('Welches Gesicht im Bild', 'Which face in the picture')}</span>
        <select value={left ?? ''} onChange={(e) => onLeft(e.target.value === '' ? null : Number(e.target.value))}>
          <option value="">{people.length ? t('bitte wählen', 'please choose') : t('das deutlichste (Vorgabe)', 'the clearest one (default)')}</option>
          {[0, 1, 2, 3, 4, 5].map((i) => <option key={i} value={i}>{i ? t(`das ${i + 1}. von links`, `number ${i + 1} from the left`) : t('ganz links', 'far left')}</option>)}
        </select>
      </label>
    </>
  )
}
