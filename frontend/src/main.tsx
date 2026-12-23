// Zuerst: Sprachpakete (zh, fr) anmelden, bevor Module beim Laden t() auswerten
import './langpacks'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './App'
import { ErrorBoundary } from './components/ErrorBoundary'
import { getLang } from './i18n'
import './styles.css'
// Geführte Oberfläche (seit 0.5.42): Wegwahl, Phasen, Schrittleiste, Auftragsleiste
import './flow/flow.css'

// index.html sagt fest lang="de" -- fuer Browser und Screenreader die gewaehlte Sprache setzen.
document.documentElement.lang = getLang()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ErrorBoundary area="NVAI-open">
      <App />
    </ErrorBoundary>
  </StrictMode>,
)
