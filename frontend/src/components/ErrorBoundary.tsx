import { Component, type ReactNode } from 'react'
import { t } from '../i18n'

interface Props {
  /** Was hier steht, für den Fehlerbericht („Studio: Eigenschaften“) */
  area: string
  /** Ändert sich der Wert (andere Szene gewählt, Projekt geändert), versucht es der Bereich von selbst noch einmal */
  resetKey?: unknown
  /** Klassen der Ersatzanzeige, etwa der Platz im Raster des Studios */
  className?: string
  /** Weiterer Knopf, etwa „Ohne Projekt öffnen“ */
  extra?: ReactNode
  children: ReactNode
}

/** Fängt Fehler beim Zeichnen ab (seit 1.9.16): Ohne sie nimmt React die ganze Seite weg. Ein LoRA-Eintrag ohne Modell in
 *  einer einzigen Szene hinterließ so ein leeres Fenster, auch nach dem Neuladen. Jetzt fehlt nur der betroffene Bereich. */
export class ErrorBoundary extends Component<Props, { error: Error | null }> {
  state: { error: Error | null } = { error: null }

  static getDerivedStateFromError(error: unknown) {
    return { error: error instanceof Error ? error : new Error(String(error)) }
  }

  componentDidUpdate(before: Props, state: { error: Error | null }) {
    // state.error: erst ab dem nächsten Durchgang, sonst zeichnete der Wechsel, der den Fehler brachte, endlos neu
    if (this.state.error && state.error && before.resetKey !== this.props.resetKey) this.setState({ error: null })
  }

  render() {
    const { error } = this.state
    if (!error) return this.props.children
    const text = `${this.props.area}: ${error.message}`
    return (
      <div className={`crash ${this.props.className ?? ''}`} role="alert">
        <b>{t('Dieser Bereich lässt sich gerade nicht anzeigen.', 'This area cannot be shown right now.')}</b>
        <span>
          {t('Gespeichertes ist nicht betroffen. Wähle etwas anderes aus oder versuche es noch einmal; kommt der Fehler wieder, melde ihn bitte.',
            'Nothing saved is affected. Choose something else or try again; if the error comes back, please report it.')}
        </span>
        <code>{text}</code>
        <div className="crash-actions">
          <button type="button" className="btn small" onClick={() => this.setState({ error: null })}>{t('Noch einmal versuchen', 'Try again')}</button>
          <button type="button" className="btn small" onClick={() => window.location.reload()}>{t('Seite neu laden', 'Reload page')}</button>
          <button type="button" className="btn small" onClick={() => window.dispatchEvent(new CustomEvent('nvai-report', { detail: text }))}>
            {t('Problem melden', 'Report a problem')}
          </button>
          {this.props.extra}
        </div>
      </div>
    )
  }
}
