import type { Asset } from '../api'
import { stagedDraft } from '../flow/generate/plan'
import { t } from '../i18n'
import { MeshView } from './MeshView'
import { useRef } from 'react'
import { useVideoStill } from './VideoStill'

/** Abspieler im Verlauf und unter den Ergebnissen: lädt das Video erst beim Abspielen, bis dahin zeigt er sein
 *  Standbild (VideoStill). Mit preload="metadata" hielt jedes Video im Raster einen Dekoder im Grafikspeicher
 *  (seit 1.9.2; die Studio-Seite eines großen Projekts belegte so rund 4 GB). */
function VideoPlayer({ url, poster }: { url: string; poster?: string | null }) {
  const ref = useRef<HTMLVideoElement>(null)
  const still = useVideoStill(poster ? null : url, ref)
  return <video ref={ref} controls loop playsInline preload="none" src={url} poster={poster ?? still ?? undefined} />
}

/** Aufnahme und Wortlaut passten nicht zusammen (Sprachprogramm, seit 1.10.1): Nur der Klang der Stimme ist übernommen */
export const voiceMismatch = () =>
  t('Der Text passte nicht zur Aufnahme, übernommen ist nur der Klang der Stimme. Nimm sie neu auf und lies den Text bis zum Ende.',
    'The text did not match the recording, so only the sound of the voice was used. Record it again and read the text to the end.')
const mismatched = (asset: Asset) => String(asset.meta.voice_reference ?? '').startsWith('klang (Wortlaut')

/** Einheitliche Vorschau fuer alle Asset-Typen. Audio und Video bekommen
 *  native Player -- WEBM/VP9 und MP3 laufen in jedem aktuellen Browser. */
export function AssetView({ asset, compact = false }: { asset: Asset; compact?: boolean }) {
  if (asset.kind === 'audio') {
    return (
      <div className="asset audio">
        <div className="waveform-hint">
          <span className="icon">♪</span>
          <span className="muted small">
            {asset.meta.seconds ? `${asset.meta.seconds} s` : ''} {asset.meta.model_name ?? ''}
          </span>
        </div>
        <audio controls preload="metadata" src={asset.url} />
        {mismatched(asset) && <p className="warn-text small">{voiceMismatch()}</p>}
      </div>
    )
  }

  if (asset.kind === 'video') {
    return (
      <div className="asset video">
        {/* Ohne muted: nichts spielt hier von selbst ab, und LTX-2.5 liefert Ton (stumm hielt man ihn für fehlend) */}
        <VideoPlayer url={asset.url} poster={asset.thumb_url} />
        {!compact && (
          <div className="muted small">
            {stagedDraft(asset) ? `${t('Entwurf', 'Draft')} · ` : ''}{asset.meta.width}×{asset.meta.height} · {asset.meta.frames} Frames ·{' '}
            {asset.meta.fps} fps · {asset.meta.duration_s} s
          </div>
        )}
      </div>
    )
  }

  if (asset.kind === 'mesh') {
    return <MeshView asset={asset} />
  }

  return (
    <div className="asset image">
      <img src={asset.url} alt={asset.prompt} loading="lazy" />
    </div>
  )
}
