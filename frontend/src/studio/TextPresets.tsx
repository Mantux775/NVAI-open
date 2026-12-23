// Vorlagen eines Textblocks: „Clean“ und die mitgelieferten, dahinter die eigenen (seit 1.10.0, Nutzer 23.12.2026: „eigene
// vorlage auch hinzufügen können aus autuell eingestelleten mit position und allen einstellungen, den namen selbst
// vergeben. und auch löschen können mit rechtsclick menü und umbenenen auch“). Rechtsklick auf eine eigene: anwenden,
// umbenennen, überschreiben, löschen; gelöschte holt „Rückgängig“ zurück. Eigene gelten in allen Projekten.
import { useEffect, useRef, useState, type MouseEvent } from 'react'
import { api, type StudioFonts, type TextPresetRow } from '../api'
import { t } from '../i18n'
import { ContextMenu, type MenuState } from './ContextMenu'
import { TEXT_PRESET_LABEL } from './textRender'

let cache: TextPresetRow[] | null = null
const byName = (rows: TextPresetRow[]) => [...rows].sort((a, b) => a.name.localeCompare(b.name))

/** Namensfeld in der Knopfzeile: Enter speichert, Esc bricht ab */
function NameField({ start, save, onSave, onCancel }: { start: string; save: string; onSave: (name: string) => void; onCancel: () => void }) {
  const [name, setName] = useState(start)
  const ref = useRef<HTMLInputElement>(null)
  useEffect(() => { ref.current?.focus(); ref.current?.select() }, [])
  const done = () => { if (name.trim()) onSave(name.trim()) }
  return (
    <span className="st-preset-name">
      <input ref={ref} value={name} maxLength={60} placeholder={t('Name der Vorlage', 'Name of the preset')} aria-label={t('Name der Vorlage', 'Name of the preset')}
        onChange={(e) => setName(e.target.value)}
        onKeyDown={(e) => {
          e.stopPropagation() // Tasten des Studios (Leertaste, Entf …) nicht auslösen
          if (e.key === 'Enter') { e.preventDefault(); done() }
          if (e.key === 'Escape') onCancel()
        }} />
      <button type="button" className="btn small" disabled={!name.trim()} onClick={done}>{save}</button>
      <button type="button" className="btn small ghost" title={t('Abbrechen', 'Cancel')} aria-label={t('Abbrechen', 'Cancel')} onClick={onCancel}>✕</button>
    </span>
  )
}

export function TextPresets({ project, text, builtIn, onApply }: { project: string; text: string; builtIn: StudioFonts['presets']; onApply: (preset: string) => void }) {
  const [own, setOwn] = useState<TextPresetRow[]>(cache ?? [])
  const [naming, setNaming] = useState<'new' | TextPresetRow | null>(null)
  const [menu, setMenu] = useState<MenuState | null>(null)
  const [note, setNote] = useState<{ text: string; undo?: TextPresetRow; bad?: boolean } | null>(null)
  const keep = (rows: TextPresetRow[]) => { cache = byName(rows); setOwn(cache) }
  useEffect(() => { api.textPresets().then(keep).catch(() => {}) }, [])
  // Hinweis („gespeichert“, „gelöscht · Rückgängig“) nach einer Weile weg; Fehler bleiben, bis etwas anderes geschieht
  useEffect(() => {
    if (!note || note.bad) return
    const timer = window.setTimeout(() => setNote(null), note.undo ? 12000 : 4000)
    return () => window.clearTimeout(timer)
  }, [note])
  const run = async (work: () => Promise<void>) => {
    setNote(null)
    try { await work() } catch (e) { setNote({ text: e instanceof Error ? e.message : String(e), bad: true }) }
  }
  const here = { project_id: project, text_id: text }

  const saveNew = (name: string) => run(async () => {
    const row = await api.saveTextPreset({ name, ...here })
    keep([...(cache ?? []), row])
    setNaming(null)
    setNote({ text: t(`Vorlage „${row.name}“ gespeichert. Sie gilt in allen Projekten.`, `Preset "${row.name}" saved. It is there in every project.`) })
  })
  const rename = (row: TextPresetRow, name: string) => run(async () => {
    const next = await api.changeTextPreset(row.id, { name })
    keep((cache ?? []).map((r) => (r.id === row.id ? next : r)))
    setNaming(null)
  })
  const overwrite = (row: TextPresetRow) => run(async () => {
    const next = await api.changeTextPreset(row.id, here)
    keep((cache ?? []).map((r) => (r.id === row.id ? next : r)))
    setNote({ text: t(`Vorlage „${row.name}“ hat jetzt die Einstellungen dieses Textes.`, `Preset "${row.name}" now has the settings of this text.`) })
  })
  const remove = (row: TextPresetRow) => run(async () => {
    await api.deleteTextPreset(row.id)
    keep((cache ?? []).filter((r) => r.id !== row.id))
    setNote({ text: t(`Vorlage „${row.name}“ gelöscht.`, `Preset "${row.name}" deleted.`), undo: row })
  })
  const restore = (row: TextPresetRow) => run(async () => {
    const back = await api.saveTextPreset(row)
    keep([...(cache ?? []), back])
  })

  const open = (e: MouseEvent, row: TextPresetRow) => {
    e.preventDefault()
    e.stopPropagation()
    setMenu({ x: e.clientX, y: e.clientY, items: [
      { label: t('Anwenden', 'Apply'), onClick: () => onApply(row.id) },
      { label: t('Umbenennen …', 'Rename …'), onClick: () => { setNote(null); setNaming(row) } },
      { label: t('Mit den jetzigen Einstellungen überschreiben', 'Overwrite with the current settings'), onClick: () => overwrite(row) },
      { label: t('Löschen', 'Delete'), danger: true, separator: true, onClick: () => remove(row) },
    ] })
  }

  return (
    <>
      <div className="st-presets">
        {Object.keys(builtIn).map((k) => (
          <button key={k} type="button" className="btn small ghost" onClick={() => onApply(k)}
            title={k === 'clean' ? t('Zurück auf Anfang: Aussehen, Lage und Keys wie bei einem neuen Text (Text und Zeit bleiben)', 'Back to the start: look, position and keys as in a new text (text and timing stay)')
              : t('Vorlage anwenden (Text und Zeit bleiben)', 'Apply the preset (text and timing stay)')}>
            {TEXT_PRESET_LABEL[k] ? t(TEXT_PRESET_LABEL[k][0], TEXT_PRESET_LABEL[k][1]) : k}
          </button>
        ))}
        {own.map((row) => (naming !== null && naming !== 'new' && naming.id === row.id
          ? <NameField key={row.id} start={row.name} save={t('Umbenennen', 'Rename')} onSave={(name) => rename(row, name)} onCancel={() => { setNaming(null); setNote(null) }} />
          : (
            <button key={row.id} type="button" className="btn small ghost st-preset-own" onClick={() => onApply(row.id)} onContextMenu={(e) => open(e, row)}
              title={t('Eigene Vorlage mit Lage und Keys anwenden (Text und Zeit bleiben). Rechtsklick: umbenennen, überschreiben, löschen', 'Apply your own preset with position and keys (text and timing stay). Right-click: rename, overwrite, delete')}>
              {row.name}
            </button>
          )))}
        {naming === 'new'
          ? <NameField start="" save={t('Speichern', 'Save')} onSave={saveNew} onCancel={() => { setNaming(null); setNote(null) }} />
          : (
            <button type="button" className="btn small ghost st-preset-add" onClick={() => { setNote(null); setNaming('new') }}
              title={t('Alle Einstellungen dieses Textes samt Lage und Keys als eigene Vorlage speichern', 'Save all settings of this text with position and keys as your own preset')}>
              ＋ {t('Vorlage', 'Preset')}
            </button>
          )}
      </div>
      {note && (
        <p className={`small st-preset-note${note.bad ? ' warn' : ' muted'}`} role="status">
          {note.text}
          {note.undo && <> <button type="button" className="linkish" onClick={() => restore(note.undo!)}>{t('Rückgängig', 'Undo')}</button></>}
        </p>
      )}
      <ContextMenu menu={menu} onClose={() => setMenu(null)} />
    </>
  )
}
