/**
 * Tema dei grafici.
 *
 * La palette categoriale e i suoi passi per il tema scuro sono stati validati
 * con lo script `validate_palette.js`: banda di luminosita', soglia di croma,
 * separazione per daltonismo (Delta E >= 8 fra coppie adiacenti) e contrasto.
 * Gli slot vanno assegnati in ordine fisso e mai riciclati: oltre l'ottava
 * serie si raggruppa in «Altro» invece di generare nuove tinte.
 *
 * In tema chiaro tre slot restano sotto il rapporto 3:1 rispetto alla
 * superficie: per questo ogni grafico mostra sempre una legenda e, accanto,
 * la stessa informazione in forma tabellare (regola del "rilievo").
 */

export const CHART_SERIES_LIGHT = [
  '#2a78d6', // 1 blu
  '#eb6834', // 2 arancio
  '#1baf7a', // 3 acqua
  '#eda100', // 4 giallo
  '#e87ba4', // 5 magenta
  '#008300', // 6 verde
  '#4a3aa7', // 7 viola
  '#e34948', // 8 rosso
] as const

export const CHART_SERIES_DARK = [
  '#3987e5',
  '#d95926',
  '#199e70',
  '#c98500',
  '#d55181',
  '#008300',
  '#9085e9',
  '#e66767',
] as const

/** Numero massimo di serie distinte: oltre, si raggruppa in «Altro». */
export const MAX_SERIES = 8

export interface ChartPalette {
  series: readonly string[]
  grid: string
  axis: string
  text: string
  textMuted: string
  surface: string
  tooltipBorder: string
}

export const LIGHT_PALETTE: ChartPalette = {
  series: CHART_SERIES_LIGHT,
  grid: '#e9ecef',
  axis: '#adb5bd',
  text: '#212529',
  textMuted: '#6c757d',
  surface: '#ffffff',
  tooltipBorder: '#dee2e6',
}

export const DARK_PALETTE: ChartPalette = {
  series: CHART_SERIES_DARK,
  grid: '#343a40',
  axis: '#495057',
  text: '#f1f3f5',
  textMuted: '#adb5bd',
  surface: '#212529',
  tooltipBorder: '#343a40',
}

/**
 * Riduce una lista di serie al tetto massimo, accorpando la coda in «Altro».
 * Il colore segue l'entita' (la sua posizione nell'elenco ordinato), non il
 * suo rango momentaneo: un filtro non deve ricolorare le serie superstiti.
 */
export function capSeries<T extends { key: string; label: string; total: string }>(
  series: T[],
  max = MAX_SERIES,
): { key: string; label: string; total: number }[] {
  const normalised = series.map((entry) => ({
    key: entry.key,
    label: entry.label,
    total: Number.parseFloat(entry.total) || 0,
  }))
  if (normalised.length <= max) return normalised

  const head = normalised.slice(0, max - 1)
  const tail = normalised.slice(max - 1)
  return [
    ...head,
    {
      key: '__altro__',
      label: `Altro (${tail.length})`,
      total: tail.reduce((sum, entry) => sum + entry.total, 0),
    },
  ]
}
