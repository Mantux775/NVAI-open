// Stile für Figuren und Filme (seit 1.9.16): ein Klick statt Prompt-Arbeit, dieselbe Liste in Charakterkarten, Projekt,
// Szene und Assistent (server/nvai/styles.py). Kacheln mit Vorschaubild: überall dieselbe erfundene Person, damit man
// die Stile vergleicht und nicht die Motive. Was ein Stil im Prompt bedeutet, steht nur auf dem Server.
import { useEffect, useState, type ReactNode } from 'react'
import { api, type ModelInfo, type StudioCharacter, type StudioProject, type StyleInfo } from '../api'
import { canExpandPrompt } from '../families'
import { t } from '../i18n'
import { useDraft } from '../studio/fields'

let cached: StyleInfo[] | null = null
let loading: Promise<StyleInfo[]> | null = null

/** Stile des Servers, einmal je Seite geladen (leer, bis sie da sind oder wenn der Server sie nicht kennt) */
export function useStyles(): StyleInfo[] {
  const [list, setList] = useState<StyleInfo[]>(cached ?? [])
  useEffect(() => {
    if (cached) return
    let alive = true
    loading ??= api.studioCast().then((c) => (cached = c.styles ?? []))
    loading.then((s) => { if (alive) setList(s) }).catch(() => { loading = null })
    return () => { alive = false }
  }, [])
  return list
}

/** Stil eines Projekts für Oberflächen, die ihn nur nennen: aus der Liste, in eigenen Worten oder keiner */
export function projectStyle(styles: StyleInfo[], s: StudioProject['settings']): { id: string; label: string; preview?: string; text?: string } | undefined {
  const x = styles.find((y) => y.id === s.style)
  return x ?? (s.style_text ? { id: 'own', label: t('eigener Stil', 'own style'), text: s.style_text } : undefined)
}

/** Satz, den der Server einer Szene voranstellt (Stil der Szene, sonst des Projekts), für „Prompt ausbauen“ */
export function styleLead(styles: StyleInfo[], s: StudioProject['settings'], own: string | null | undefined, kind: 'image' | 'video'): string {
  if (own === 'none') return ''
  const x = styles.find((y) => y.id === own) ?? styles.find((y) => y.id === s.style)
  return [x?.[kind], own && x?.id === own ? '' : s.style_text].filter(Boolean).join(' ')
}

/** Erste Kachel: kein eigener Stil („Wie das Projekt“, „Kein Stil“); preview zeigt, was dann gilt */
export interface NoStyle { label: string; hint?: string; preview?: string }

function Thumb({ src }: { src?: string }) {
  const [gone, setGone] = useState(false)
  useEffect(() => setGone(false), [src])
  return src && !gone ? <img src={src} alt="" loading="lazy" onError={() => setGone(true)} />
    : <span className="style-none" aria-hidden="true">–</span>
}

export function StylePicker({ value, first, none, onChange }: {
  value: string
  /** ohne diese Angabe muss ein Stil gewählt sein (Assistent) */
  first?: NoStyle
  /** zweite Kachel „Ohne Stil“ (id 'none'), wenn first einen Stil mitbringt */
  none?: NoStyle
  onChange: (id: string) => void
}) {
  const styles = useStyles()
  const tile = (id: string, label: string, preview?: string, hint?: string) => (
    <button key={id || 'none'} type="button" aria-pressed={value === id} title={hint}
      className={`style-tile${value === id ? ' sel' : ''}`} onClick={() => onChange(id)}>
      <Thumb src={preview} />
      <span>{label}</span>
    </button>
  )
  return (
    <div className="style-grid" role="group" aria-label={t('Stil', 'Style')}>
      {first && tile('', first.label, first.preview, first.hint)}
      {none && tile('none', none.label, none.preview, none.hint)}
      {styles.map((s) => tile(s.id, s.label, s.preview))}
    </div>
  )
}

/** Stil einer Szene in einer Zeile: „wie das Projekt: Realfilm“, „Anime, nur hier“, „keiner“ */
export function sceneStyleSummary(styles: StyleInfo[], p: StudioProject, own: string | null | undefined): string {
  const film = projectStyle(styles, p.settings)
  if (own === 'none') return film ? t('keiner, nur hier', 'none, only here') : t('keiner', 'none')
  const x = styles.find((y) => y.id === own)
  if (x) return t(`${x.label}, nur hier`, `${x.label}, only here`)
  return film ? t(`wie das Projekt: ${film.label}`, `as the project: ${film.label}`) : t('keiner', 'none')
}

/** Kacheln einer Szene (seit 1.10.0): wie das Projekt, ohne Stil oder ein eigener nur für sie */
export function SceneStyle({ p, value, onChange }: { p: StudioProject; value: string | null | undefined; onChange: (id: string | null) => void }) {
  const film = projectStyle(useStyles(), p.settings)
  return (
    <>
      <p className="muted small">{film
        ? t('Der Stil steht vor dem Prompt dieser Szene, im Startbild und im Video. Für den ganzen Film wählst du ihn im Projekt unter „Aussehen“.',
          'The style goes in front of this scene\'s prompt, in the start image and the video. For the whole film you choose it in the project under "Look".')
        : t('Ein Klick, und der Stil steht vor dem Prompt dieser Szene, im Startbild und im Video. Soll der ganze Film so aussehen, wähl ihn im Projekt unter „Aussehen“.',
          'One click and the style goes in front of this scene\'s prompt, in the start image and the video. If the whole film should look like that, choose it in the project under "Look".')}</p>
      <StylePicker value={value ?? ''} onChange={(id) => onChange(id || null)}
        first={film ? { label: t(`Wie das Projekt: ${film.label}`, `As the project: ${film.label}`), preview: film.preview, hint: film.text } : { label: t('Kein Stil', 'No style') }}
        none={film || value === 'none' ? { label: t('Ohne Stil', 'Without a style'), hint: t('Nur in dieser Szene', 'Only in this scene') } : undefined} />
    </>
  )
}

/** Woher eine Karte ihren Stil hat, für „Wie eine andere Karte“ */
export const styleSources = (cards: StudioCharacter[]): StyleSource[] => cards.flatMap((c) => {
  const image = (c.images ?? []).find((i) => i.role === 'main' && i.chosen)?.asset_id
  return c.style_id || c.style || image ? [{ id: c.id, name: c.name, style: c.style_id ?? '', text: c.style ?? '', image }] : []
})

/** Eine Zeile mit dem gewählten Stil, aufgeklappt die Kacheln und darunter die eigenen Worte */
export function StyleField({ value, text = '', first, defaultOpen = false, onChange, children }: {
  value: string
  /** eigene Worte: ohne Kachel sind sie der Stil */
  text?: string
  first: NoStyle
  defaultOpen?: boolean
  onChange: (id: string) => void
  children?: ReactNode
}) {
  const styles = useStyles()
  const [open, setOpen] = useState(defaultOpen)
  const s = styles.find((x) => x.id === value)
  return (
    <details className="style-field" open={open} onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)}>
      <summary>
        <Thumb src={s?.preview ?? (text ? undefined : first.preview)} />
        <span className="style-field-name">
          <span className="muted small">{t('Stil', 'Style')}</span>
          <span title={text || undefined}>{s?.label ?? (text ? t('Eigener Stil', 'Own style') : first.label)}
            {s && text && <span className="muted small"> · {t('+ eigene Worte', '+ your own words')}</span>}</span>
        </span>
      </summary>
      <StylePicker value={value} first={first} onChange={onChange} />
      {children}
    </details>
  )
}

/** Eine Karte, deren Stil sich übernehmen lässt: mit eigenem Stil wörtlich, sonst aus ihrem Hauptbild gelesen */
export interface StyleSource { id: string; name: string; style: string; text: string; image?: string }

/** Eigene Worte zum Stil, auf Wunsch aus einem Bild gelesen (Ziel „style“ des Upsamplers) und danach frei änderbar. Das
 *  Bild selbst geht nicht mit: FLUX 3 malte dann die Person daraus statt in ihrem Stil (gemessen 23.12.2026) */
export function StyleWords({ value, tile, sources, models, upload, onChange, onError }: {
  value: string
  /** gewählter Stil der Liste; ein gelesener Stil tritt an seine Stelle */
  tile: string
  sources: StyleSource[]
  models: ModelInfo[]
  upload: (f: File) => Promise<string>
  /** tile fehlt = nur die Worte ändern sich */
  onChange: (text: string, tile?: string) => void
  onError: (e: string | null) => void
}) {
  const [text, setText, save, saved] = useDraft(value, (v) => onChange(v))
  const [reading, setReading] = useState(false)
  const [before, setBefore] = useState<{ text: string; tile: string } | null>(null)
  const can = models.length === 0 || canExpandPrompt(models)
  const take = (next: string, nextTile: string) => { setBefore({ text, tile }); saved(next); onChange(next, nextTile) }
  const read = async (asset: string | Promise<string>) => {
    setReading(true)
    onError(null)
    try {
      const r = await api.expandPrompt({ prompt: 'style', target: 'style', reference_asset_ids: [await asset], width: 1024, height: 1024 })
      take(r.expanded, '')
    } catch (e) {
      onError(e instanceof Error ? e.message : String(e))
    }
    setReading(false)
  }
  return (
    <div className="st-field">
      <label className="st-field">
        <span>{tile ? t('In eigenen Worten dazu (englisch, freiwillig)', 'In your own words on top (optional)')
          : t('Oder ein eigener Stil in Worten (englisch)', 'Or a style of your own in words')}</span>
        <textarea rows={text.length > 160 ? 5 : 2} value={text} disabled={reading}
          placeholder={tile ? t('z. B. „Pastel colors, soft morning light“', 'e.g. "Pastel colors, soft morning light"') : t('z. B. „A pencil sketch on yellow paper.“', 'e.g. "A pencil sketch on yellow paper."')}
          onChange={(e) => setText(e.target.value)} onBlur={() => save()} />
      </label>
      <div className="cast-refs">
        <label className={`btn small ghost${reading || !can ? ' disabled' : ''}`} title={can
          ? t('Die KI beschreibt den Zeichenstil des Bilds in Worten (rund 10 s). Der Text lässt sich danach ändern.', 'The AI puts the art style of the picture into words (about 10 s). You can edit the text afterwards.')
          : t('Braucht FLUX 3 Image Klein mit Prompt-Upsampler (Reiter „Modelle“).', 'Needs FLUX 3 Image Klein with its prompt upsampler ("Models" tab).')}>
          {reading ? t('Liest das Bild …', 'Reading the picture …') : t('Stil aus einem Bild …', 'Style from a picture …')}
          <input type="file" accept="image/*" style={{ display: 'none' }} disabled={reading || !can}
            onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) void read(upload(f)) }} />
        </label>
        {sources.length > 0 && (
          <select value="" disabled={reading} aria-label={t('Stil einer anderen Karte', 'Style of another card')}
            onChange={(e) => {
              const s = sources.find((x) => x.id === e.target.value)
              if (!s) return
              if (s.style || s.text) take(s.text, s.style)
              else if (s.image) void read(s.image)
            }}>
            <option value="">{t('Wie eine andere Karte …', 'Like another card …')}</option>
            {sources.map((s) => <option key={s.id} value={s.id} disabled={!s.style && !s.text && !can}>{s.name}</option>)}
          </select>
        )}
        {before && !reading && (
          <button type="button" className="btn small ghost" onClick={() => { setText(before.text); onChange(before.text, before.tile); setBefore(null) }}>{t('Zurück zum vorigen Stil', 'Back to the previous style')}</button>
        )}
      </div>
    </div>
  )
}
