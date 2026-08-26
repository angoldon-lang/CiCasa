/** Palette dei grafici accordata al tema chiaro/scuro del sistema. */

import { useEffect, useState } from 'react'

import { DARK_PALETTE, LIGHT_PALETTE, type ChartPalette } from '@/lib/chartTheme'

export function useChartPalette(): ChartPalette {
  const [dark, setDark] = useState(
    () => window.matchMedia?.('(prefers-color-scheme: dark)').matches ?? false,
  )

  useEffect(() => {
    const query = window.matchMedia?.('(prefers-color-scheme: dark)')
    if (!query) return
    const onChange = (event: MediaQueryListEvent) => setDark(event.matches)
    query.addEventListener('change', onChange)
    return () => query.removeEventListener('change', onChange)
  }, [])

  return dark ? DARK_PALETTE : LIGHT_PALETTE
}
