// Hinweise unter dem Prompt eines Videos, für Generieren und die Szene im Studio (dort seit 1.12.1)
import { t } from '../i18n'

/** Prompt-Fallen für LTX-2.5 (seit 1.9.8, wie server prompt_check.py): Untertitel immer, Musik, Text und Schnitte nur
 *  verneint (gewollte Musik oder Schnitte in Prosa bleiben erlaubt). Gibt die gefundenen Stellen zurück. */
const videoPromptTraps = (prompt: string): string[] => {
  const found: string[] = []
  for (const m of prompt.matchAll(/\b(sub-?titles?|captions?|closed[- ]captions?|untertitel\w*)\b/gi)) found.push(m[0])
  const neg = /\b(no|not|never|without|none|kein\w*|ohne|nie)\b[^.;!?\n]{0,40}?\b(music|soundtrack|songs?|text|lettering|logos?|watermarks?|cuts?|transitions?|musik|text\w*|schnitt\w*|logo\w*)\b/gi
  for (const m of prompt.matchAll(neg)) {
    if (!/sub-?titles?|captions?|untertitel/i.test(m[0])) found.push(m[0])
  }
  return [...new Set(found)]
}

/** Hinweise zu einem MiniMax-Prompt (wie server prompt_check.minimax_prompt_warnings): Rede ohne Worte, Verneintes,
 *  knappe Beschreibung, sonst fehlende Kamera (der Ausbau ergänzt sie). Nur die Bildbeschreibung zählt, nicht Gesprochenes, Schrift, Ton und Musik. */
const minimaxPromptHints = (prompt: string): string[] => {
  const picture = prompt.replace(/<d>[\s\S]*?<\/d>/g, ' ').replace(/["“„][^"“”\n]{1,300}["“”]/g, ' ')
    .split(/overall_soundscape:|non_diegetic_music:/)[0].split('integrated_multimodal_description:').pop() ?? ''
  const words = (picture.match(/[\p{L}\p{N}_]+/gu) ?? []).length
  if (words < 4) return []
  const out: string[] = []
  if (/\b(says|said|speaks?|talks?|talking|speaking|shouts?|shouting|yells?|whispers?|whispering|sings?|singing|replies|exclaims|mutters|sagt|spricht|ruft|schreit|flüstert|singt|fragt|antwortet)\b/i.test(picture)
    && !/<d>|["“„«「]/.test(prompt)) {
    out.push(t('Jemand spricht oder singt, aber die Worte fehlen: MiniMax macht daraus unverständliche Laute. Die Worte in '
      + 'Anführungszeichen dazuschreiben, z. B.: He says: "Good morning."',
    'Someone speaks or sings but the words are missing: MiniMax turns that into unintelligible sounds. Add the words in '
      + 'quotation marks, e.g. He says: "Good morning."'))
  }
  const neg = picture.match(/\b(?:no|not|never|without|nobody|nothing|kein\w*|ohne|nicht|nie)\b[^.;:!?<\n]{0,45}/i)
  if (neg) {
    out.push(t(`„${neg[0].trim()}“: MiniMax H3 rechnet ohne Negativprompt, Genanntes kommt eher ins Bild. Lieber beschreiben, `
      + 'was stattdessen zu sehen ist.',
    `“${neg[0].trim()}”: MiniMax H3 has no negative prompt, whatever is named tends to appear. Better describe what is there `
      + 'instead.'))
  }
  // Hält der Text den Ausschnitt fest, hält MiniMax auch die Figur fest (gemessen); wie prompt_check.py
  const frozen = picture.match(/\b(?:stays?|remains?|keeps?) (?:exactly )?(?:the|at the) same size\b[^.]*/i)
  const lively = picture.match(/\b(screams?|screaming|sings?|singing|dances?|dancing|races?|racing|chases?|fights?|fighting|roars?|explodes?|headbang\w*|punk|rock|concert|shouts?|shouting|jumps?|jumping)\b/i)
  if (frozen && lively) {
    out.push(t(`„${frozen[0].trim().slice(0, 80)}“ hält bei MiniMax auch die Figur fest. Für eine lebhafte Szene („${lively[0]}“) weglassen, `
      + 'Mimik und Oberkörper mit Tempo beschreiben: „The camera shakes strongly with the car from beginning to end.“',
    `“${frozen[0].trim().slice(0, 80)}” also freezes the person in MiniMax. For a lively scene (“${lively[0]}”) leave it out and describe `
      + 'face and upper body with a pace: “The camera shakes strongly with the car from beginning to end.”'))
  }
  if (words >= 60 && !/\b(camera|static shot|tracking shot|arc shot|zooms?|push(?:es)? in|pulls? out|pans?|tilts?|drone|pov|handheld|kamera\w*|schwenk\w*)\b/i.test(picture)) {
    out.push(t('Die Kamera ist nicht genannt, MiniMax wählt dann selbst. Ruhig: „The camera holds a static shot.“ Mitfahrend: '
      + '„… moves rigidly with the car, so the driver stays the same size in the same place for the whole shot.“ Lebhaft: '
      + '„The camera shakes strongly with the car from beginning to end.“',
    'The camera is not named, so MiniMax decides. Calm: “The camera holds a static shot.” Travelling: “… moves rigidly with '
      + 'the car, so the driver stays the same size in the same place for the whole shot.” Lively: “The camera shakes strongly '
      + 'with the car from beginning to end.”'))
  }
  if (words < 60) {
    out.push(t(`Knappe Bildbeschreibung (${words} Wörter): Was offen bleibt, erfindet MiniMax. „Prompt ausbauen“ beschreibt `
      + 'Szene oder Startbild ausführlich im MiniMax-Format (rund 15 s).',
    `Short picture description (${words} words): MiniMax invents what is left open. “Expand prompt” describes the scene or the `
      + 'start image in detail in the MiniMax format (about 15 s).'))
  }
  return out
}

/** Unter dem Prompt-Feld: was LTX-2.5 oder MiniMax H3 daraus anders macht als gemeint */
export function PromptHints({ family, prompt }: { family?: string | null; prompt: string }) {
  if (family === 'minimax_h3' || family === 'minimax_h3_fast') {
    return <>{minimaxPromptHints(prompt).map((h) => <p key={h} className="hint small">{h}</p>)}</>
  }
  if (family !== 'ltx25') return null
  return (
    <>
      {videoPromptTraps(prompt).map((w) => (
        <p key={w} className="hint warn small">
          {t(`„${w}“ im Prompt: Was der Prompt nennt, bringt LTX-2.5 hinein, auch verneint (ein Test mit „No cuts, `
            + 'music, or subtitles.“ bekam eingebrannte Untertitel mit Schreibfehlern); bei CFG 1 wirkt kein '
            + 'Negativprompt. Den Satz streichen und positiv sagen, was zu hören ist („Only his voice is heard in '
            + 'the quiet studio.“). Echte Untertitel kommen aus der Textspur des Studios.',
          `“${w}” in the prompt: whatever the prompt names, LTX-2.5 brings in, even negated (a test with “No cuts, `
            + 'music, or subtitles.” got misspelled subtitles burned in); at CFG 1 no negative prompt works. Delete '
            + 'the sentence and say positively what is heard (“Only his voice is heard in the quiet studio.”). Real '
            + 'subtitles come from the Studio\'s text track.')}
        </p>
      ))}
    </>
  )
}
