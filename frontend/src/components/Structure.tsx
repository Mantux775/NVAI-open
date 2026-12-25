// Aufbau nach Vorlage (ControlNet, seit 1.11.0; Nutzer 24.12.2026: „Standbilder im Studio: ControlNet und Erweitern umsetzen“):
// Ein Bild gibt Haltung, Umrisse oder Tiefe vor, der Prompt den Inhalt. Dieselben Bedienelemente im Studio (Standbild und
// Startbild) und unter „Generieren“ → Bild; das Bild selbst wählt die Stelle, die sie zeigt.
import { type ReactNode } from 'react'
import type { ModelInfo } from '../api'
import type { Downloads } from '../downloads'
import { ModelNeed } from '../flow/ModelNeed'
import { t } from '../i18n'
import { NumSlider } from './NumSlider'

export type StructureMode = 'canny' | 'pose' | 'sketch' | 'none'
export const STRUCTURE_MODES: StructureMode[] = ['canny', 'pose', 'sketch', 'none']
/** Vorwahl je Art der Vorlage, wie workflows.structure_strength (gemessen 25.12.2026: Skizzen wirken mit 80 % flach) */
export const structureStrength = (m: StructureMode): number => (m === 'sketch' ? 0.5 : 0.8)

export const structureLabel = (m: StructureMode): string => ({
  canny: t('Umrisse', 'Outlines'), pose: t('Haltung', 'Pose'), sketch: t('Skizze', 'Sketch'), none: t('Fertige Vorlage', 'Finished template'),
})[m]

const structureHint = (m: StructureMode): string => ({
  canny: t('Foto oder Zeichnung: Das neue Bild folgt den Kanten, also Form, Lage und Größe. Für Fahrzeuge, Gebäude und Gegenstände.',
    'Photo or drawing: the new picture follows the edges, that is shape, position and size. For vehicles, buildings and objects.'),
  pose: t('Foto mit Personen: Nur ihre Haltung zählt, samt Händen und Blickrichtung. Kleidung, Gesicht und Ort kommen aus dem Prompt.',
    'Photo with people: only their pose counts, including hands and the way they look. Clothes, face and place come from the prompt.'),
  sketch: t('Deine eigene Skizze: dunkle Striche auf hellem Grund, grob genügt. Mit 50 % steht alles, wo du es gezeichnet hast. Mehr folgt jedem Strich, wirkt aber flach.',
    'Your own sketch: dark strokes on a light background, rough is enough. At 50 % everything is where you drew it. More follows every stroke, but looks flat.'),
  none: t('Schon vorbereitet, etwa in Blender: Tiefenkarte (nah = hell), weiße Linien auf Schwarz, Strichfiguren oder ein Graubild.',
    'Already prepared, for example in Blender: depth map (near = bright), white lines on black, stick figures or a grey picture.'),
})[m]

/** Bildmodell für einen Aufbau nach Vorlage: das gewählte, wenn es Vorlagen nimmt, sonst das empfohlene (wie studio.structure_model);
 *  undefined, wenn es auf dieser Karte keins gibt */
export function structureModel(models: ModelInfo[], chosen?: ModelInfo): ModelInfo | undefined {
  if (chosen?.features?.controlnet && chosen.installed) return chosen
  const able = models.filter((m) => m.kind === 'image' && m.features?.controlnet && m.usable !== false && !m.id.endsWith('-lightning'))
  return able.find((m) => m.installed && m.recommended) ?? able.find((m) => m.installed) ?? able.find((m) => m.recommended) ?? able[0]
}

/** Was für den Aufbau nach Vorlage noch fehlt: das Bildmodell, das ControlNet und für „Haltung“ SDPose */
export function StructureNeeds({ models, model, mode, downloads, onShowModels }: {
  models: ModelInfo[]
  /** Ergebnis von structureModel */
  model?: ModelInfo
  mode: StructureMode
  downloads?: Downloads
  onShowModels?: () => void
}) {
  const info = model?.features?.controlnet || undefined
  const net = info ? models.find((m) => m.id === info.model_id) : undefined
  if (!model || !downloads) return null
  return (
    <>
      {!model.installed && <ModelNeed model={model} why={t('für den Aufbau nach Vorlage', 'for the structure from a template')} downloads={downloads} onShowModels={onShowModels} compact />}
      {net && !net.installed && <ModelNeed model={net} why={t('als Zusatz dazu', 'as the add-on to it')} downloads={downloads} onShowModels={onShowModels} compact />}
      {net?.installed && mode === 'pose' && !info?.pose && (
        <div className="flow-need">
          <div>{t('Für „Haltung“ fehlt noch SDPose (2 GB, MIT).', 'SDPose (2 GB, MIT) is still missing for "Pose".')}</div>
          {downloads.active[net.id]
            ? <span className="muted small">{`${Math.round(downloads.active[net.id].progress * 100)} %`}</span>
            : <button type="button" className="btn small primary" onClick={() => { void downloads.start(net.id) }}>{t('Laden', 'Download')}</button>}
        </div>
      )}
    </>
  )
}

/** Wahl der Vorlage, ihre Art und wie streng sie gilt. `picker` = die Bildwahl der Stelle, die es zeigt. */
export function StructureFields({ picker, chosen, mode, strength, onMode, onStrength }: {
  picker: ReactNode
  chosen: boolean
  mode: StructureMode
  strength: number
  onMode: (m: StructureMode) => void
  onStrength: (v: number) => void
}) {
  return (
    <div className="structure">
      {picker}
      {chosen && (
        <>
          <div className="flow-seg sf-ways" role="group" aria-label={t('Was die Vorlage vorgibt', 'What the template sets')}>
            {STRUCTURE_MODES.map((m) => (
              <button key={m} type="button" aria-pressed={mode === m} title={structureHint(m)} onClick={() => mode !== m && onMode(m)}>
                {structureLabel(m)}
              </button>
            ))}
          </div>
          <p className="muted small">{structureHint(mode)}</p>
          <NumSlider label={t('Wie streng', 'How strict')} value={strength} min={0.3} max={1} hardMax={1.5} step={0.05} factor={100} unit=" %"
            reset={structureStrength(mode)} onChange={onStrength}
            title={t('Vorgewählt ist der gemessene Wert für diese Art von Vorlage; weniger lässt dem Modell mehr Freiheit', 'The measured value for this kind of template is preselected; less gives the model more freedom')} />
        </>
      )}
    </div>
  )
}
