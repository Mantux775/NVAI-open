/** Musikvideo im Studio (seit 1.9.3, erprobt im Music Clip): der Song als Audioclip auf einer Tonspur, Szenen, die ihm
 * folgen (params.song_sync: LTX-2.5 bekommt den Song an ihrer Stelle samt Vorlauf als Ton, Lippen und Bewegung folgen
 * ihm; "backing": derselbe Ausschnitt ohne Gesang, damit in Band- und Actionszenen keine fremden Münder mitsingen),
 * „Gesang trennen“, „An den Song angleichen“ (edit.song_sync) und Tempo messen (POST /api/studio/song/analyze). */
import { leadIn } from '../flow/studio/logic'
import { useEffect, useState } from 'react'
import { api, type ModelInfo, type SongSeparation, type StudioClip, type StudioProject, type StudioScene } from '../api'
import { errorParts } from '../components/ErrorText'
import { t } from '../i18n'
import { clipEnd, decimal, mediaAt, sec } from './time'

/** Bahn der Szene, aus der ein Clip im Schnitt kommt (sonst null) */
const laneOf = (p: StudioProject, c: StudioClip) => (c.scene_id && p.scenes.find((s) => s.id === c.scene_id)?.lane) || null
/** Sprecher und Geräusche aus Szenen sind nie ein Song (seit 1.9.16) */
const canBeSong = (p: StudioProject, c: StudioClip) => laneOf(p, c) !== 'voice' && laneOf(p, c) !== 'sfx'

/** Der Audioclip (nur Ton, kein Video mit Ton), der bei `at` läuft, Tonspuren der Reihe nach (A1 zuerst); wie
 * studio._song_at auf dem Server. */
export function songClipAt(p: StudioProject, at: number): StudioClip | null {
  let fallback: StudioClip | null = null
  for (const tr of p.tracks) {
    if (tr.kind !== 'audio') continue
    const c = p.clips.find((x) => x.track === tr.id && x.start <= at && at < clipEnd(x) && canBeSong(p, x) && p.media[x.asset_id]?.kind === 'audio')
    if (c) return c
    // Originalton einer Aufnahme (Video auf einer Tonspur, „Ton trennen“), seit 1.9.3; reine Tondateien gehen vor
    fallback = fallback ?? p.clips.find((x) => x.track === tr.id && x.start <= at && at < clipEnd(x) && !x.muted
      && p.media[x.asset_id]?.kind === 'video' && !!p.media[x.asset_id]?.audio) ?? null
  }
  return fallback
}

/** Der längste Audioclip auf einer Tonspur: im Musikvideo der Song */
export function projectSong(p: StudioProject): StudioClip | null {
  const audio = new Set(p.tracks.filter((tr) => tr.kind === 'audio').map((tr) => tr.id))
  let songs = p.clips.filter((c) => audio.has(c.track) && canBeSong(p, c) && p.media[c.asset_id]?.kind === 'audio')
  if (!songs.length) {  // Dialog: Originalton von Aufnahmen auf einer Tonspur (seit 1.9.3)
    songs = p.clips.filter((c) => audio.has(c.track) && !c.muted && p.media[c.asset_id]?.kind === 'video' && !!p.media[c.asset_id]?.audio)
  }
  if (!songs.length) return null
  return songs.reduce((a, b) => (clipEnd(b) - b.start > clipEnd(a) - a.start ? b : a))
}

/** Hier mit Stable Audio erzeugt: Musik ohne Gesang, also Filmmusik, auch wenn sie ohne Musik-Szene auf der Tonspur
 *  liegt (seit 1.12.4: So legt ein Agent sie hin, und der Kasten „Musikvideo“ warb dann für Gesang und Lippen) */
const madeHere = (p: StudioProject, c: StudioClip) => (p.assets[c.asset_id]?.made?.model ?? '').startsWith('Stable Audio')

/** Ein Musikvideo ist es, wenn der Song von außen kommt oder ihm eine Szene folgt; Musik aus einer Musik-Szene ist sonst
 *  Filmmusik (seit 1.9.16: vorher stand der Kasten „Musikvideo“ in jedem Projekt mit Musik oder Sprecher) */
export function isMusicVideo(p: StudioProject): boolean {
  const song = projectSong(p)
  return p.scenes.some((s) => !!s.params?.song_sync) || (!!song && laneOf(p, song) !== 'music' && !madeHere(p, song))
}

function songName(p: StudioProject, c: StudioClip): string {
  const a = p.assets[c.asset_id]
  const file = a?.url ? decodeURIComponent(a.url.split('/').pop() ?? '') : ''
  return (a?.name || a?.prompt || file || c.asset_id).slice(0, 48)
}

/** Stand der Gesangstrennung eines Songs; läuft sie, alle 3 s neu */
export function useSeparation(songId: string | null): [SongSeparation | null, (s: SongSeparation) => void] {
  const [st, setSt] = useState<SongSeparation | null>(null)
  useEffect(() => {
    if (!songId) { setSt(null); return }
    let live = true
    let timer = 0
    const poll = () => api.studioSongSeparation(songId).then((r) => {
      if (!live) return
      setSt(r)
      if (r.status === 'running') timer = window.setTimeout(poll, 3000)
    }).catch(() => {})
    void poll()
    return () => { live = false; window.clearTimeout(timer) }
  }, [songId, st?.status === 'running'])
  return [st, setSt]
}

/** Knopf „Gesang trennen“ mit Stand (Projekteinstellungen und Szene) */
function SeparateButton({ p, songId, sep, onState }: {
  p: StudioProject; songId: string; sep: SongSeparation | null; onState: (s: SongSeparation) => void
}) {
  const [err, setErr] = useState<string | null>(null)
  const start = async () => {
    setErr(null)
    try {
      onState(await api.studioSongSeparate(songId, p.id))
    } catch (e) {
      setErr(String((e as Error).message ?? e))
    }
  }
  if (sep?.status === 'done') return <span className="small">✓ {t('Begleitung ohne Gesang liegt bereit.', 'The backing track without vocals is ready.')}</span>
  return (
    <>
      <button className="btn small" disabled={sep?.status === 'running' || !!sep?.missing} onClick={() => { void start() }}
        title={t('Mel-RoFormer aus dem Bereich „Audio“ trennt Gesang und Begleitung (rund 30 s für 2,5 min Song, auf der Grafikkarte).',
          'Mel-RoFormer from the “Audio” area separates vocals and backing (about 30 s for a 2.5 min song, on the graphics card).')}>
        {sep?.status === 'running' ? t('Trennt den Gesang …', 'Separating the vocals …') : t('Gesang trennen', 'Separate the vocals')}
      </button>
      {sep?.missing && <span className="warn-text small">{sep.missing}</span>}
      {sep?.status === 'error' && <span className="warn-text small" title={sep.error ?? ''}>{errorParts(sep.error ?? '')[0]}</span>}
      {err && <span className="warn-text small">{err}</span>}
    </>
  )
}

/** In der Szene, gleich unter dem Weg: „Zum Song“ mit Gesang (Lippen) oder nur Begleitung (Band, Action). Nur für
 * Modelle, die Ton als Vorgabe nehmen (LTX-2.5), und nur, wenn ein Song im Schnitt liegt oder der Schalter an ist.
 * quiet: unter „Vorlagen und Ton“, für Filmmusik aus einer Musik-Szene (selten gebraucht, soll oben nicht stören). */
export function SongSyncBox({ p, s, model, update, quiet = false }: {
  p: StudioProject; s: StudioScene; model?: ModelInfo; update: (fields: Record<string, unknown>) => void; quiet?: boolean
}) {
  const q = s.params ?? {}
  const mode: 'off' | 'song' | 'backing' = q.song_sync === 'backing' ? 'backing' : q.song_sync ? 'song' : 'off'
  const takesSound = s.kind === 'video' && !!model?.features?.audio_input && !model.features.needs_sound // LongCat spricht nur
  const song = songClipAt(p, s.start)
  const anySong = projectSong(p)
  const [sep, setSep] = useSeparation(mode === 'backing' ? (song ?? anySong)?.asset_id ?? null : null)
  if (!takesSound || (!song && mode === 'off' && !anySong) || quiet === isMusicVideo(p)) return null
  const lead = leadIn(p, s, model)
  const from = song ? sec(mediaAt(song, s.start - song.start)) : null
  // Der Satz einer Sprecher-Szene ruht, solange der Song der Ton ist, und kommt mit „Aus“ zurück
  const set = (m: 'off' | 'song' | 'backing') =>
    update({ params: m === 'off' ? { song_sync: false, ...(q.audio_from_kept ? { audio_from: q.audio_from ?? q.audio_from_kept, audio_from_kept: null } : {}) }
      : { song_sync: m === 'backing' ? 'backing' : true, audio_from: null, ...(q.audio_from ? { audio_from_kept: q.audio_from } : {}) } })
  return (
    <div className={`st-songsync${mode !== 'off' ? ' on' : ''}`}>
      <div className="st-field">
        <span><b>♪ {t('Zum Song', 'To the song')}</b></span>
        <div className="flow-seg sf-ways" role="group" aria-label={t('Ton zum Song', 'Sound to the song')}>
          <button type="button" aria-pressed={mode === 'off'} onClick={() => set('off')}>{t('Aus', 'Off')}</button>
          <button type="button" aria-pressed={mode === 'song'} onClick={() => set('song')}
            title={t('Wer singt, Mund sichtbar: Lippen, Atem und Kopf folgen dem Gesang.', 'Whoever sings, mouth visible: lips, breath and head follow the vocals.')}>
            {t('Lippensynchron (Gesang)', 'Lip sync (vocals)')}
          </button>
          <button type="button" aria-pressed={mode === 'backing'} onClick={() => set('backing')}
            title={t('Band, Tanz, Action: Schläge und Bewegung im Takt, ohne Gesang im Ton singt kein fremder Mund mit.', 'Band, dance, action: beats and motion in time; without vocals in the sound no other mouth sings along.')}>
            {t('Nur Begleitung (Band, Action)', 'Backing only (band, action)')}
          </button>
        </div>
      </div>
      {mode !== 'off' && song && from != null && (
        <p className="small">
          {mode === 'backing'
            ? t(`LTX-2.5 bekommt die Begleitung von „${songName(p, song)}“ als Ton, samt Vorlauf vor der Szene: So ist die Band schon im Takt, wenn der Schnitt einsteigt. Im Schnitt liegt der Clip stumm über dem Song.`,
              `LTX-2.5 gets the backing of "${songName(p, song)}" as its sound, with a lead-in before the scene, so the band is already in time when the edit steps in. In the edit the clip lies muted over the song.`)
            : t(`LTX-2.5 bekommt „${songName(p, song)}“ ab ${decimal(Math.max(0, from - lead).toFixed(1))} s als Ton (${decimal(lead.toFixed(1))} s Vorlauf vor der Szene). Im Schnitt liegt der Clip stumm über dem Song.`,
              `LTX-2.5 gets "${songName(p, song)}" from ${decimal(Math.max(0, from - lead).toFixed(1))} s as its sound (${decimal(lead.toFixed(1))} s lead-in before the scene). In the edit the clip lies muted over the song.`)}
        </p>
      )}
      {mode === 'backing' && (song ?? anySong) && sep?.status !== 'done' && (
        <div className="st-actions">
          <SeparateButton p={p} songId={(song ?? anySong)!.asset_id} sep={sep} onState={setSep} />
        </div>
      )}
      {mode !== 'off' && !song && (
        <p className="warn-text small">
          {t('An dieser Stelle liegt kein Song: den Song in die Medien laden und auf A1 ziehen, so dass er unter der Szene läuft.',
            'No song at this point: load the song into the media and drag it onto A1 so it plays under the scene.')}
        </p>
      )}
      {mode === 'off' && (
        <p className="muted small">
          {t('Musikvideo: Wer singt, bekommt den Song (die Lippen folgen dem echten Gesang), Band und Action nur die Begleitung.',
            'Music video: whoever sings gets the song (the lips follow the real vocals), band and action shots only the backing.')}
        </p>
      )}
      {mode !== 'off' && q.audio_from && (
        <p className="warn-text small">{t('Ton aus einer Sprecher-Szene ist auch gewählt: bitte nur eins.', 'Sound from a voice scene is chosen too: please pick one.')}</p>
      )}
    </div>
  )
}

interface SongAnalysis { bpm: number; bpm_half: number; bpm_double: number; beat_s: number; bar_s: number; first_downbeat_s: number; duration_s: number }

/** In den Projekteinstellungen, sobald ein Song im Schnitt liegt: Tempo messen, Gesang trennen, alle Clips an den Song
 * angleichen */
export type SongSyncReply = { changed?: number; clips?: Record<string, { lag_ms: number | null; score?: number | null; changed: boolean; skip?: string | null }> }

/** Was „An den Song angleichen“ gefunden hat. Unter 0,8 trägt ein Clip nicht den Song als Ton (min_score im Server) und bleibt, wo er ist. */
export function songSyncNote(r: SongSyncReply | undefined): string {
  const rows = Object.values(r?.clips ?? {}).filter((x) => x.lag_ms != null)
  const all = rows.filter((x) => (x.score ?? 1) >= 0.8).length
  const other = rows.length - all
  const changed = r?.changed ?? 0
  return [
    changed ? t(`${all} Clips gemessen, ${changed} angeglichen (Strg+Z nimmt es zurück).`, `${all} clips measured, ${changed} aligned (Ctrl+Z undoes it).`)
      : all ? t(`${all} Clips gemessen, alle sitzen schon.`, `${all} clips measured, all of them already fit.`) : '',
    other ? t(`${other} mit eigenem Ton statt des Songs bleiben, wo sie sind.`, `${other} with a sound of their own instead of the song stay where they are.`) : '',
  ].filter(Boolean).join(' ') || t('Kein Clip mit eigenem Ton über dem Song gefunden.', 'No clip with its own sound over the song found.')
}

export function SongPanel({ p, onCommand }: {
  p: StudioProject
  onCommand: (command: string, params: Record<string, unknown>) => Promise<unknown>
}) {
  const song = projectSong(p)
  const [tempo, setTempo] = useState<SongAnalysis | null>(null)
  const [busy, setBusy] = useState<'tempo' | 'sync' | null>(null)
  const [note, setNote] = useState<string | null>(null)
  const [sep, setSep] = useSeparation(song?.asset_id ?? null)
  if (!song || !isMusicVideo(p)) return null
  const sung = p.scenes.filter((s) => s.params?.song_sync && s.params.song_sync !== 'backing').length
  const backed = p.scenes.filter((s) => s.params?.song_sync === 'backing').length
  const measure = async () => {
    setBusy('tempo')
    setNote(null)
    try {
      setTempo(await api.studioSongAnalyze(song.asset_id) as SongAnalysis)
    } catch (e) {
      setNote(String((e as Error).message ?? e))
    } finally {
      setBusy(null)
    }
  }
  const sync = async () => {
    setBusy('sync')
    setNote(null)
    try {
      const r = await onCommand('edit.song_sync', {}) as SongSyncReply | undefined
      const own = Object.values(r?.clips ?? {}).filter((x) => x.skip === 'own_in_point').length
      setNote(songSyncNote(r)
        + (own ? ' ' + t(`${own} mit von Hand gesetztem Einstieg bleiben (Rechtsklick → „An den Song angleichen“ gleicht einzeln an).`,
          `${own} with a hand-set in-point stay as they are (right-click → "Align to the song" aligns one by one).`) : ''))
    } catch (e) {
      setNote(String((e as Error).message ?? e))
    } finally {
      setBusy(null)
    }
  }
  return (
    <div className="st-songpanel">
      <h4>♪ {t('Musikvideo', 'Music video')}</h4>
      <p className="small">
        {t(`Song: ${songName(p, song)}, ${decimal(sec(clipEnd(song) - song.start).toFixed(1))} s auf ${song.track}. Szenen lippensynchron: ${sung}, mit der Begleitung: ${backed}.`,
          `Song: ${songName(p, song)}, ${decimal(sec(clipEnd(song) - song.start).toFixed(1))} s on ${song.track}. Scenes lip-synced: ${sung}, with the backing: ${backed}.`)}
      </p>
      <div className="st-actions">
        <button className="btn small" disabled={!!busy} onClick={() => { void measure() }}>
          {busy === 'tempo' ? t('Misst …', 'Measuring …') : t('Tempo und Takte messen', 'Measure tempo and bars')}
        </button>
        <SeparateButton p={p} songId={song.asset_id} sep={sep} onState={setSep} />
        <button className="btn small" disabled={!!busy} onClick={() => { void sync() }}
          title={t('Misst den Ton jedes Videoclips gegen den Song und rückt den Einstieg, bis Lippen und Schläge sitzen; Start und Länge im Schnitt bleiben.',
            'Measures each video clip\'s sound against the song and shifts its in-point until lips and beats line up; start and length in the edit stay.')}>
          {busy === 'sync' ? t('Gleicht an …', 'Aligning …') : t('Alle Clips an den Song angleichen', 'Align all clips to the song')}
        </button>
      </div>
      {tempo && (
        <p className="small">
          {t(`${decimal(tempo.bpm.toFixed(1))} BPM (oder ${decimal(tempo.bpm_double.toFixed(1))}), ein Takt ${decimal(tempo.bar_s.toFixed(2))} s, erste Eins bei ${decimal(tempo.first_downbeat_s.toFixed(2))} s. Szenen auf ganze Takte legen: Schnitte sitzen dann auf der Musik.`,
            `${decimal(tempo.bpm.toFixed(1))} BPM (or ${decimal(tempo.bpm_double.toFixed(1))}), one bar ${decimal(tempo.bar_s.toFixed(2))} s, first downbeat at ${decimal(tempo.first_downbeat_s.toFixed(2))} s. Put scenes on whole bars: the cuts then sit on the music.`)}
        </p>
      )}
      {note && <p className="small">{note}</p>}
      <p className="muted small">
        {t('Ablauf: Song auf A1, Szenen auf ganze Takte. Wer singt: „Lippensynchron“, Gesicht groß (Augenabstand ab 70 px). Band und Action: „Nur Begleitung“. Rückst du den Song später, holt „Alle Clips an den Song angleichen“ die Bilder nach.',
          'Workflow: song on A1, scenes on whole bars. Whoever sings: "Lip sync", face large (eyes 70 px apart or more). Band and action: "Backing only". If you move the song later, "Align all clips to the song" brings the pictures back in line.')}
      </p>
    </div>
  )
}
