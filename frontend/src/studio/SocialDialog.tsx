// Für soziale Netzwerke (seit 1.9.1, Wunsch aus Issue #5: „video, caption and hashtags should come to us for preview
// and revisions … nothing should be published automatically before approval“). Plattformen wählen (gleiche Formate
// rechnet der Server nur einmal), wie ein 16:9-Film ins Hochformat kommt, Begleittext mit Hashtags vom lokalen
// Sprachmodell in der gewünschten Sprache, dann „Paket erstellen“. Die Pakete stehen darunter mit Fortschritt, Videos,
// Text und Freigabe. Gepostet wird nichts: Die Plattformen nehmen Videos nur über eigene, geprüfte Apps an.
import { useEffect, useMemo, useState } from 'react'
import { api, type Asset, type SocialPackage, type SocialPlatform, type StudioProject } from '../api'
import { getLang, t, locale } from '../i18n'
import { Field } from './fields'

const FITS: { id: 'blur' | 'fill' | 'fit'; label: string; hint: string }[] = [
  { id: 'blur', label: t('Ganzes Bild, unscharfer Hintergrund', 'Whole picture, blurred background'),
    hint: t('Nichts wird abgeschnitten; oben und unten eine weiche, dunkle Vergrößerung desselben Bildes.', 'Nothing is cut off; above and below a soft, darkened enlargement of the same picture.') },
  { id: 'fill', label: t('Mitte füllen', 'Fill from the middle'),
    hint: t('Füllt das Hochformat ganz, links und rechts fällt viel weg: nur, wenn das Wichtige in der Mitte ist.', 'Fills the vertical frame; a lot is cut off left and right: only if what matters is in the middle.') },
  { id: 'fit', label: t('Schwarze Ränder', 'Black bars'), hint: t('Wie bisher.', 'As before.') },
]
const LANGS = [['de', 'Deutsch'], ['en', 'English'], ['tr', 'Türkçe'], ['fr', 'Français'], ['es', 'Español'], ['it', 'Italiano'], ['zh', '中文']]

type ExportState = { status: string; progress: number; assets: Asset[]; error?: string | null }

// Eingaben je Projekt, solange die Seite offen ist: Ein Klick neben das Fenster verwarf sonst den ganzen Begleittext
interface Draft { chosen: string[]; fit: 'blur' | 'fill' | 'fit'; lang: string; text: string; subtitles?: boolean }
const drafts = new Map<string, Draft>()
// Sprache des Begleittexts: die der App, sonst die des Browsers, wenn es sie in der Liste gibt
const ownLang = () => [getLang(), (navigator.language || '').slice(0, 2)].find((x) => LANGS.some(([id]) => id === x)) ?? 'en'

export function SocialDialog({ p, onCommand, onClose }: {
  p: StudioProject
  onCommand: (command: string, params: Record<string, unknown>) => Promise<any>
  onClose: () => void
}) {
  const [platforms, setPlatforms] = useState<SocialPlatform[]>([])
  const [draft, setDraft] = useState<Draft>(() => drafts.get(p.id) ?? { chosen: ['tiktok', 'instagram_reels'], fit: 'blur', lang: ownLang(), text: '' })
  const change = (d: Partial<Draft>) => setDraft((old) => {
    const next = { ...old, ...d }
    drafts.set(p.id, next)
    return next
  })
  const { chosen, fit, lang, text } = draft
  // Untertitel (seit 1.9.1): vorgewählt, sobald im Projekt jemand spricht (viele schauen ohne Ton): Sprecher-Szenen,
  // Videos, die deren Satz sprechen, Videos mit zitiertem Satz im Prompt (LTX-2.5: says "…") und Sätze aus der
  // Originalaufnahme, wie studio.subtitle_lines
  const speaks = Object.values(p.transcripts ?? {}).some((x) => x.lines.length > 0) || p.scenes.some((s) => s.lane === 'voice' || !!(s.params as Record<string, unknown> | undefined)?.audio_from
    || (s.lane === 'video' && /["“„][^"“”„]{2,}["”“]/.test(s.prompt || '')))
  const subtitles = draft.subtitles ?? speaks
  const [busy, setBusy] = useState<'' | 'text' | 'pack'>('')
  const [error, setError] = useState<string | null>(null)
  const [exports, setExports] = useState<Record<string, ExportState>>({})
  const length = (p.edit_duration ?? 0) / (p.tps || 1)
  const packs: SocialPackage[] = useMemo(() => [...(p.social ?? [])].reverse(), [p.social])

  useEffect(() => {
    api.socialPlatforms().then(setPlatforms).catch(() => {})
  }, [])

  // Fortschritt der Exporte aller Pakete, solange einer läuft
  useEffect(() => {
    const ids = packs.flatMap((x) => Object.values(x.exports))
    if (!ids.length) return
    let stop = false
    const poll = async () => {
      const next: Record<string, ExportState> = {}
      for (const id of ids) {
        try {
          const j = await api.job(id)
          next[id] = { status: j.status, progress: j.progress ?? 0, assets: j.status === 'done' ? await api.jobAssets(id) : [], error: j.error }
        } catch {
          next[id] = { status: 'gone', progress: 0, assets: [] }
        }
      }
      if (stop) return
      setExports(next)
      if (Object.values(next).some((x) => x.status === 'queued' || x.status === 'running')) setTimeout(poll, 2000)
    }
    void poll()
    return () => { stop = true }
  }, [packs])

  const suggest = async () => {
    setBusy('text'); setError(null)
    try {
      change({ text: (await api.socialText(p.id, lang)).text })
    } catch (e: any) {
      setError(String(e.message ?? e))
    } finally {
      setBusy('')
    }
  }
  /** Neues Paket; again: ein gescheitertes noch einmal, mit seinen Angaben und an seiner Stelle */
  const create = async (again?: SocialPackage) => {
    setBusy('pack'); setError(null)
    try {
      await api.socialPackage(p.id, again ? { platforms: again.platforms, fit: again.fit, text: again.text, language: again.language }
        : { platforms: chosen, fit, text, language: lang, subtitles })
      if (again) await onCommand('social.delete', { id: again.id })
    } catch (e: any) {
      setError(String(e.message ?? e))
    } finally {
      setBusy('')
    }
  }
  const label = (id: string) => platforms.find((x) => x.id === id)?.label ?? id

  return (
    <div className="st-dialog-layer" onPointerDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="st-dialog soc" role="dialog" aria-label={t('Für soziale Netzwerke', 'For social media')}>
        <h3>{t('Für soziale Netzwerke', 'For social media')}</h3>
        <p className="muted small">
          {t('Fassungen je Plattform mit Begleittext und Hashtags, zum Ansehen, Überarbeiten und Freigeben. Gepostet wird nichts: Die Plattformen nehmen Videos nur über eigene, geprüfte Apps an, das Paket lädst du selbst hoch.',
            'Versions per platform with a post text and hashtags, to review, revise and approve. Nothing is posted: the platforms only accept videos through their own reviewed apps, so you upload the package yourself.')}
        </p>

        <h4>{t('Plattformen', 'Platforms')}</h4>
        <div className="soc-platforms">
          {platforms.map((x) => {
            const long = length > x.max_s
            return (
              <label key={x.id} className={`soc-platform${chosen.includes(x.id) ? ' on' : ''}`}>
                <input type="checkbox" checked={chosen.includes(x.id)}
                  onChange={(e) => change({ chosen: e.target.checked ? [...chosen, x.id] : chosen.filter((y) => y !== x.id) })} />
                <span>
                  <b>{x.label}</b>
                  <span className="small muted"> {x.size}</span>
                  {long && <span className="small warn-text"> · {t(`höchstens ${x.max_s} s, der Schnitt hat ${Math.round(length)} s`, `at most ${x.max_s} s, the edit has ${Math.round(length)} s`)}</span>}
                </span>
              </label>
            )
          })}
        </div>

        <h4>{t('Querformat ins Hochformat', 'Landscape into portrait')}</h4>
        <div className="soc-fits">
          {FITS.map((f) => (
            <label key={f.id} className={`soc-fit${fit === f.id ? ' on' : ''}`} title={f.hint}>
              <input type="radio" name="soc-fit" checked={fit === f.id} onChange={() => change({ fit: f.id })} />
              <span className={`soc-fit-pic ${f.id}`} aria-hidden="true"><i /></span>
              <span className="small">{f.label}</span>
            </label>
          ))}
        </div>

        <label className="soc-subs">
          <input type="checkbox" checked={subtitles} onChange={(e) => change({ subtitles: e.target.checked })} />
          <span>
            {t('Untertitel aus den gesprochenen Sätzen einblenden', 'Show the spoken lines as subtitles')}
            <span className="small muted"> · {speaks
              ? t('auf einer eigenen Textspur, dort änderbar; viele schauen ohne Ton', 'on a text track of their own, editable there; many watch without sound')
              : t('in diesem Projekt spricht niemand', 'nobody speaks in this project')}</span>
          </span>
        </label>
        <p className="small muted">{t('Texte bleiben in jeder Fassung im sicheren Bereich, im Hochformat frei von den Knöpfen rechts und dem Begleittext unten.',
          'Texts stay inside the safe area of every version; in portrait clear of the buttons on the right and the caption at the bottom.')}</p>

        <h4>{t('Begleittext mit Hashtags', 'Post text with hashtags')}</h4>
        <div className="soc-textbar">
          <select value={lang} onChange={(e) => change({ lang: e.target.value })} title={t('Sprache des Textes', 'Language of the text')}>
            {LANGS.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
          </select>
          <button className="btn small" disabled={busy !== ''} onClick={suggest}>
            {busy === 'text' ? t('schreibt …', 'writing …') : t('Vorschlagen', 'Suggest')}
          </button>
          <span className="small muted">{t('lokales Sprachmodell, beim ersten Mal rund 20 s, danach wenige Sekunden', 'local language model, about 20 s the first time, then a few seconds')}</span>
        </div>
        <textarea rows={5} value={text} maxLength={2200} onChange={(e) => change({ text: e.target.value })}
          placeholder={t('Erste Zeile als Aufhänger, ein, zwei Sätze, dann eine Zeile mit Hashtags.', 'A hook line, one or two sentences, then one line of hashtags.')} />
        <span className="small muted soc-count">{text.length} / 2200</span>
        {error && <p className="warn-text small">{error}</p>}

        <div className="st-actions st-dialog-actions">
          <button className="btn small ghost" onClick={onClose}>{t('Schließen', 'Close')}</button>
          <button className="btn small primary" disabled={!chosen.length || busy !== '' || !p.clips.length} onClick={() => void create()}
            title={p.clips.length ? undefined : t('Der Schnitt ist leer.', 'The edit is empty.')}>
            {busy === 'pack' ? t('legt an …', 'creating …') : t('Paket erstellen', 'Create package')}
          </button>
        </div>

        {packs.length > 0 && <h4>{t('Pakete', 'Packages')}</h4>}
        {packs.map((pk) => {
          const states = Object.entries(pk.exports).map(([preset, job]) => ({ preset, job, st: exports[job] }))
          const done = states.every((x) => x.st?.status === 'done')
          const broken = states.filter((x) => x.st && ['error', 'cancelled', 'gone'].includes(x.st.status))
          const short = (preset: string) => preset.replace(/^(shorts|feed|square)-/, '').replace(/(\d)x(\d)/, '$1 × $2')
          return (
            <div key={pk.id} className={`soc-pack${pk.approved_at ? ' approved' : ''}`}>
              <div className="soc-pack-head">
                <b>{new Date(pk.created_at * 1000).toLocaleString(locale(), { dateStyle: 'medium', timeStyle: 'short' })}</b>
                <span className="small muted">{pk.platforms.map(label).join(', ')}</span>
                {pk.approved_at
                  ? <span className="soc-badge ok">{t('freigegeben', 'approved')}</span>
                  : <span className="soc-badge">{done ? t('zur Freigabe', 'awaiting approval') : broken.length ? t('unvollständig', 'incomplete') : t('wird gerechnet', 'rendering')}</span>}
              </div>
              <div className="soc-videos">
                {states.map(({ preset, st }) => (
                  <span key={preset} className="soc-video">
                    {st?.status === 'done' && st.assets[0]
                      ? <a href={st.assets[0].url} target="_blank" rel="noreferrer">{short(preset)} ▶</a>
                      : st?.status === 'done' || st?.status === 'gone' ? <span className="small warn-text">{short(preset)}: {t('Datei fehlt', 'file missing')}</span>
                        : st?.status === 'error' || st?.status === 'cancelled'
                          ? <span className="small warn-text" title={st.error ?? undefined}>{short(preset)}: {st.status === 'error' ? st.error || t('Fehler', 'error') : t('abgebrochen', 'cancelled')}</span>
                          : <span className="small muted soc-run">{short(preset)}
                            <span className="st-gen-bar"><span style={{ width: `${(st?.progress ?? 0) * 100}%` }} /></span>
                            {st ? `${Math.round((st.progress ?? 0) * 100)} %` : '…'}</span>}
                  </span>
                ))}
              </div>
              {pk.warnings?.map((w) => <p key={w} className="small warn-text">{w}</p>)}
              <Field label={t('Begleittext', 'Post text')} value={pk.text} area rows={4} onCommit={(v) => void onCommand('social.update', { id: pk.id, text: v })} />
              <div className="soc-pack-actions">
                {broken.length > 0 && (
                  <button className="btn tiny primary" disabled={busy !== '' || !p.clips.length} onClick={() => void create(pk)}
                    title={t('Rechnet dieses Paket mit denselben Angaben neu, aus dem heutigen Schnitt', 'Renders this package again with the same settings, from the current edit')}>
                    ↻ {t('Noch einmal', 'Try again')}
                  </button>
                )}
                {pk.text && (
                  <button className="btn tiny ghost" onClick={() => void navigator.clipboard?.writeText(pk.text)}>
                    {t('Text kopieren', 'Copy text')}
                  </button>
                )}
                <button className="btn tiny ghost" disabled={!done}
                  onClick={() => void onCommand('social.update', { id: pk.id, approved: !pk.approved_at })}
                  title={t('Nur du gibst frei; danach lädst du die Videos selbst hoch.', 'Only you approve; then you upload the videos yourself.')}>
                  {pk.approved_at ? t('Freigabe zurücknehmen', 'Withdraw approval') : t('Freigeben', 'Approve')}
                </button>
                <button className="btn tiny ghost" onClick={() => void onCommand('social.delete', { id: pk.id })}
                  title={t('Videos und Textdatei bleiben im Projektordner.', 'The videos and the text file stay in the project folder.')}>
                  {t('Aus der Liste nehmen', 'Remove from the list')}
                </button>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
