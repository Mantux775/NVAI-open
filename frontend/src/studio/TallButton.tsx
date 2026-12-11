import { t } from '../i18n'

/** Kapsel-Knopf (seit 1.9.3, Wunsch des Nutzers 11.12.2026): zieht das Material bzw. die Eigenschaften bis ganz nach
 * unten, die Zeitleiste rückt zur Seite und der Bereich hat mehr Platz. Das Symbol, eine unten zu einem Drittel
 * gefüllte Kapsel, zeigt den Bereich, der bis nach unten reicht. */
export function TallButton({ what, active, onClick }: { what: 'bin' | 'side'; active: boolean; onClick: () => void }) {
  const title = what === 'bin'
    ? (active
      ? t('Zeitleiste wieder unter das Material', 'Timeline back under the media')
      : t('Material bis ganz nach unten, die Zeitleiste rückt zur Seite', 'Media all the way down, the timeline moves aside'))
    : (active
      ? t('Zeitleiste wieder unter die Eigenschaften', 'Timeline back under the properties')
      : t('Eigenschaften bis ganz nach unten, die Zeitleiste rückt zur Seite', 'Properties all the way down, the timeline moves aside'))
  return (
    <button type="button" className={`btn small ghost st-tall${active ? ' active' : ''}`} onClick={onClick}
      title={title} aria-label={title} aria-pressed={active}>
      <svg width="10" height="16" viewBox="0 0 10 16" aria-hidden="true">
        <rect x="1" y="1" width="8" height="14" rx="4" fill="none" stroke="currentColor" strokeWidth="1.3" />
        <path d="M1.65 10.1H8.35V11A3.35 3.35 0 0 1 1.65 11Z" fill="currentColor" />
      </svg>
    </button>
  )
}
