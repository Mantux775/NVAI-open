// Was Spark bei welchem Modell bringt (Generieren und Studio): gemessen je Familie auf der RTX 5060 Ti
import type { ModelInfo } from '../api'
import { t } from '../i18n'

export const sparkHint = (m?: ModelInfo | null): string => {
  switch (m?.family) {
    case 'ltx25':
      return t('Spark rechnet in der zweiten Stufe nur die wichtigsten Teile der Attention. Gemessen in 1080p mit mehr Detail (DFR): 5 s in 3:37 statt 4:09 min, 8 s in 6:13 min (ohne Spark reichen 16 GB dafür nicht, dann 24 min), das Bild in sechs Vergleichen gleichwertig. Je länger der Clip, desto mehr spart es. Bei Endbild und Schleife ohne Wirkung.',
        'Spark computes only the most important parts of the attention in the second stage. Measured at 1080p with more detail (DFR): 5 s in 3:37 instead of 4:09 min, 8 s in 6:13 min (without Spark 16 GB are not enough for that, then 24 min), with an equivalent picture in six comparisons. The longer the clip, the more it saves. No effect with an end image or a loop.')
    case 'longcat_avatar':
      return t('Spark rechnet nur die wichtigsten Teile der Attention genau. Gemessen mit LongCat in 1280 × 704: ein Drittel weniger Zeit, das Gesicht gleichwertig (zwei Personen).',
        'Spark computes only the most important parts of the attention exactly. Measured with LongCat at 1280 × 704: a third less time, with an equivalent face (two people).')
    default:
      return t('Sparse Attention lässt unwichtige Teile der Attention aus',
        'Sparse attention skips unimportant parts of the attention')
  }
}
