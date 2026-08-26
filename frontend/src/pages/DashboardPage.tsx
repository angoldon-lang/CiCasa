/** Dashboard analitiche: utenze, documenti, fiscale, scadenze. */

import { useQuery } from '@tanstack/react-query'
import { clsx } from 'clsx'
import { AlertTriangle, BarChart3, TableIcon } from 'lucide-react'
import { useMemo, useState } from 'react'
import {
  Bar, BarChart, CartesianGrid, Cell, Line, LineChart, ResponsiveContainer,
  Tooltip, XAxis, YAxis,
} from 'recharts'

import {
  Alert, Card, CardHeader, EmptyState, Select, SkeletonList, TableWrapper,
} from '@/components/ui'
import { useChartPalette } from '@/hooks/useChartPalette'
import { api } from '@/lib/api'
import { capSeries } from '@/lib/chartTheme'
import {
  formatBytes, formatCurrency, formatMonth, formatNumber, utilityTypeLabels,
} from '@/lib/format'
import type { UtilityType } from '@/types'

type Section = 'utenze' | 'documenti' | 'fiscale' | 'scadenze'

const SECTIONS: { id: Section; label: string }[] = [
  { id: 'utenze', label: 'Utenze' },
  { id: 'documenti', label: 'Documenti' },
  { id: 'fiscale', label: 'Fiscale' },
  { id: 'scadenze', label: 'Scadenze' },
]

export default function DashboardPage() {
  const [section, setSection] = useState<Section>('utenze')

  return (
    <div className="space-y-4">
      <header>
        <h1 className="text-2xl font-bold text-ink-900 dark:text-ink-50">Dashboard</h1>
        <p className="mt-0.5 text-sm text-ink-600 dark:text-ink-400">
          Costi, consumi, archivio e stato della raccolta fiscale
        </p>
      </header>

      <div
        className="-mx-4 flex gap-1 overflow-x-auto border-b border-ink-200 px-4 dark:border-ink-800"
        role="tablist"
        aria-label="Sezioni della dashboard"
      >
        {SECTIONS.map((entry) => (
          <button
            key={entry.id}
            type="button"
            role="tab"
            aria-selected={section === entry.id}
            onClick={() => setSection(entry.id)}
            className={clsx(
              'min-h-touch shrink-0 border-b-2 px-3 text-sm font-medium transition-colors',
              section === entry.id
                ? 'border-brand-600 text-brand-700 dark:border-brand-400 dark:text-brand-300'
                : 'border-transparent text-ink-600 hover:text-ink-900 dark:text-ink-400 dark:hover:text-ink-100',
            )}
          >
            {entry.label}
          </button>
        ))}
      </div>

      {section === 'utenze' ? <UtilitiesSection /> : null}
      {section === 'documenti' ? <DocumentsSection /> : null}
      {section === 'fiscale' ? <TaxSection /> : null}
      {section === 'scadenze' ? <DeadlinesSection /> : null}
    </div>
  )
}

// ---------------------------------------------------------------- tooltip
function ChartTooltip({
  active,
  payload,
  label,
  formatter,
}: {
  active?: boolean
  payload?: { name?: string; value?: number; color?: string }[]
  label?: string
  formatter?: (value: number) => string
}) {
  if (!active || !payload?.length) return null
  const format = formatter ?? ((value: number) => formatNumber(value))
  return (
    <div className="rounded-xl border border-ink-200 bg-white px-3 py-2 text-xs shadow-lift dark:border-ink-700 dark:bg-ink-900">
      {label ? (
        <p className="mb-1 font-semibold text-ink-900 dark:text-ink-100">{label}</p>
      ) : null}
      <ul className="space-y-0.5">
        {payload.map((entry, index) => (
          <li key={index} className="flex items-center gap-2">
            <span
              className="inline-block h-2.5 w-2.5 shrink-0 rounded-sm"
              style={{ backgroundColor: entry.color }}
              aria-hidden
            />
            <span className="text-ink-600 dark:text-ink-400">{entry.name}</span>
            <span className="ml-auto font-semibold text-ink-900 dark:text-ink-100">
              {format(entry.value ?? 0)}
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** Selettore grafico/tabella: la tabella e' anche il "rilievo" di accessibilita'. */
function ViewToggle({
  view,
  onChange,
}: {
  view: 'chart' | 'table'
  onChange: (view: 'chart' | 'table') => void
}) {
  return (
    <div className="inline-flex rounded-lg border border-ink-300 p-0.5 dark:border-ink-700">
      {(
        [
          ['chart', 'Grafico', BarChart3],
          ['table', 'Tabella', TableIcon],
        ] as const
      ).map(([value, label, Icon]) => (
        <button
          key={value}
          type="button"
          onClick={() => onChange(value)}
          aria-pressed={view === value}
          className={clsx(
            'inline-flex min-h-[36px] items-center gap-1.5 rounded px-2.5 text-xs font-medium',
            view === value ? 'bg-brand-600 text-white' : 'text-ink-600 dark:text-ink-400',
          )}
        >
          <Icon className="h-3.5 w-3.5" aria-hidden />
          {label}
        </button>
      ))}
    </div>
  )
}

// ----------------------------------------------------------------- utenze
function UtilitiesSection() {
  const palette = useChartPalette()
  const [months, setMonths] = useState(12)
  const [propertyId, setPropertyId] = useState('')
  const [view, setView] = useState<'chart' | 'table'>('chart')

  const { data: properties } = useQuery({
    queryKey: ['properties'],
    queryFn: () => api.properties.list(),
  })

  const { data, isLoading, error } = useQuery({
    queryKey: ['analytics', 'utilities', months, propertyId],
    queryFn: () =>
      api.analytics.utilities({
        months,
        property_id: propertyId ? Number(propertyId) : undefined,
      }),
  })

  const monthly = useMemo(
    () =>
      (data?.by_month ?? []).map((point) => ({
        period: formatMonth(point.period),
        raw: point.period,
        importo: Number.parseFloat(point.amount) || 0,
      })),
    [data],
  )

  const byType = useMemo(() => capSeries(data?.by_utility_type ?? []), [data])

  if (isLoading) return <SkeletonList rows={3} />
  if (error) return <Alert tone="error">{(error as Error).message}</Alert>
  if (!data) return null

  const hasData = monthly.some((point) => point.importo > 0)

  return (
    <div className="space-y-4">
      {/* Filtri in un'unica riga sopra i grafici. */}
      <div className="flex flex-wrap items-center gap-2">
        <Select
          value={months}
          onChange={(event) => setMonths(Number(event.target.value))}
          className="w-auto"
          aria-label="Periodo"
        >
          <option value={6}>Ultimi 6 mesi</option>
          <option value={12}>Ultimi 12 mesi</option>
          <option value={24}>Ultimi 24 mesi</option>
        </Select>
        <Select
          value={propertyId}
          onChange={(event) => setPropertyId(event.target.value)}
          className="w-auto"
          aria-label="Casa"
        >
          <option value="">Tutte le case</option>
          {properties?.map((property) => (
            <option key={property.id} value={property.id}>
              {property.name}
            </option>
          ))}
        </Select>
        <div className="ml-auto">
          <ViewToggle view={view} onChange={setView} />
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Totale periodo" value={formatCurrency(data.total_amount)} />
        <Stat label="Media mensile" value={formatCurrency(data.average_monthly)} />
        <Stat label="Tipi di utenza" value={String(data.by_utility_type.length)} />
        <Stat label="Anomalie" value={String(data.anomalies.length)} />
      </div>

      {!hasData ? (
        <Card>
          <EmptyState
            title="Nessuna bolletta nel periodo"
            description="Registra le bollette dalla scheda di una casa per vedere l’andamento dei costi."
          />
        </Card>
      ) : (
        <>
          {/* ------------------------------------------ andamento mensile */}
          <Card>
            <CardHeader title="Spesa mensile" description="Totale di tutte le utenze" />
            <div className="p-4">
              {view === 'chart' ? (
                <div className="h-64" role="img" aria-label="Grafico della spesa mensile">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={monthly} margin={{ top: 8, right: 8, left: 4, bottom: 4 }}>
                      <CartesianGrid stroke={palette.grid} strokeDasharray="3 3" vertical={false} />
                      <XAxis
                        dataKey="period"
                        stroke={palette.axis}
                        tick={{ fill: palette.textMuted, fontSize: 11 }}
                        tickLine={false}
                        axisLine={{ stroke: palette.grid }}
                      />
                      <YAxis
                        stroke={palette.axis}
                        tick={{ fill: palette.textMuted, fontSize: 11 }}
                        tickLine={false}
                        axisLine={false}
                        width={56}
                        tickFormatter={(value: number) => `${value} €`}
                      />
                      <Tooltip
                        content={<ChartTooltip formatter={formatCurrency} />}
                        cursor={{ stroke: palette.axis, strokeWidth: 1 }}
                      />
                      {/* Serie unica: il titolo la nomina, nessuna legenda. */}
                      {/* Tratto lineare: una curva morbida suggerirebbe valori
                          intermedi fra un mese e l'altro che non esistono. */}
                      <Line
                        type="linear"
                        dataKey="importo"
                        name="Spesa"
                        stroke={palette.series[0]}
                        strokeWidth={2}
                        dot={{ r: 3, strokeWidth: 0, fill: palette.series[0] }}
                        activeDot={{ r: 5, stroke: palette.surface, strokeWidth: 2 }}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <TableWrapper>
                  <table className="w-full min-w-[320px] text-sm">
                    <thead>
                      <tr className="border-b border-ink-200 text-left text-xs uppercase text-ink-500 dark:border-ink-800">
                        <th className="py-2 font-semibold">Mese</th>
                        <th className="py-2 text-right font-semibold">Spesa</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-ink-200 dark:divide-ink-800">
                      {monthly.map((point) => (
                        <tr key={point.raw}>
                          <td className="py-2 text-ink-700 dark:text-ink-300">{point.period}</td>
                          <td className="py-2 text-right font-medium text-ink-900 dark:text-ink-100">
                            {formatCurrency(point.importo)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </TableWrapper>
              )}
            </div>
          </Card>

          {/* ------------------------------------------- per tipo utenza */}
          <Card>
            <CardHeader
              title="Spesa per tipo di utenza"
              description="Totale del periodo selezionato"
            />
            <div className="p-4">
              {view === 'chart' ? (
                <>
                  <div className="h-64" role="img" aria-label="Grafico della spesa per tipo di utenza">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart
                        data={byType.map((entry) => ({
                          nome: utilityTypeLabels[entry.key as UtilityType] ?? entry.label,
                          totale: entry.total,
                        }))}
                        layout="vertical"
                        margin={{ top: 4, right: 16, left: 4, bottom: 4 }}
                      >
                        <CartesianGrid
                          stroke={palette.grid}
                          strokeDasharray="3 3"
                          horizontal={false}
                        />
                        <XAxis
                          type="number"
                          stroke={palette.axis}
                          tick={{ fill: palette.textMuted, fontSize: 11 }}
                          tickLine={false}
                          axisLine={false}
                          tickFormatter={(value: number) => `${value} €`}
                        />
                        <YAxis
                          type="category"
                          dataKey="nome"
                          stroke={palette.axis}
                          tick={{ fill: palette.textMuted, fontSize: 11 }}
                          tickLine={false}
                          axisLine={false}
                          width={120}
                        />
                        <Tooltip
                          content={<ChartTooltip formatter={formatCurrency} />}
                          cursor={{ fill: palette.grid, fillOpacity: 0.4 }}
                        />
                        <Bar dataKey="totale" name="Totale" radius={[0, 4, 4, 0]}>
                          {byType.map((entry, index) => (
                            <Cell
                              key={entry.key}
                              fill={palette.series[index % palette.series.length]}
                              stroke={palette.surface}
                              strokeWidth={2}
                            />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                  {/* Legenda sempre presente con due o piu' serie. */}
                  <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-1.5">
                    {byType.map((entry, index) => (
                      <li key={entry.key} className="flex items-center gap-1.5 text-xs">
                        <span
                          className="inline-block h-2.5 w-2.5 rounded-sm"
                          style={{ backgroundColor: palette.series[index % palette.series.length] }}
                          aria-hidden
                        />
                        <span className="text-ink-700 dark:text-ink-300">
                          {utilityTypeLabels[entry.key as UtilityType] ?? entry.label}
                        </span>
                        <span className="font-semibold text-ink-900 dark:text-ink-100">
                          {formatCurrency(entry.total)}
                        </span>
                      </li>
                    ))}
                  </ul>
                </>
              ) : (
                <TableWrapper>
                  <table className="w-full min-w-[320px] text-sm">
                    <thead>
                      <tr className="border-b border-ink-200 text-left text-xs uppercase text-ink-500 dark:border-ink-800">
                        <th className="py-2 font-semibold">Utenza</th>
                        <th className="py-2 text-right font-semibold">Totale</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-ink-200 dark:divide-ink-800">
                      {byType.map((entry) => (
                        <tr key={entry.key}>
                          <td className="py-2 text-ink-700 dark:text-ink-300">
                            {utilityTypeLabels[entry.key as UtilityType] ?? entry.label}
                          </td>
                          <td className="py-2 text-right font-medium text-ink-900 dark:text-ink-100">
                            {formatCurrency(entry.total)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </TableWrapper>
              )}
            </div>
          </Card>
        </>
      )}

      {/* --------------------------------------------------------- anomalie */}
      {data.anomalies.length > 0 ? (
        <Card className="border-caution-300 dark:border-caution-700/60">
          <CardHeader
            title={
              <span className="flex items-center gap-2 text-caution-700 dark:text-caution-300">
                <AlertTriangle className="h-4.5 w-4.5" aria-hidden />
                Consumi anomali
              </span>
            }
            description="Bollette molto sopra la media storica della stessa fornitura"
          />
          <ul className="divide-y divide-ink-200 dark:divide-ink-800">
            {data.anomalies.map((anomaly) => (
              <li key={anomaly.bill_id} className="flex items-start gap-3 px-4 py-3">
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-ink-900 dark:text-ink-100">
                    {utilityTypeLabels[anomaly.utility_type]} — {anomaly.property_name}
                  </p>
                  <p className="text-xs text-ink-500 dark:text-ink-400">
                    {anomaly.period ? formatMonth(anomaly.period) : 'periodo non indicato'} · media{' '}
                    {formatCurrency(anomaly.average)}
                  </p>
                </div>
                <div className="shrink-0 text-right">
                  <p className="text-sm font-semibold text-ink-900 dark:text-ink-100">
                    {formatCurrency(anomaly.amount)}
                  </p>
                  <p className="text-xs font-semibold text-caution-700 dark:text-caution-300">
                    +{anomaly.increase_percent}%
                  </p>
                </div>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}

      {data.missing_periods.length > 0 ? (
        <Alert tone="warning" title="Periodi senza bolletta">
          <ul className="mt-1 space-y-0.5">
            {data.missing_periods.map((entry, index) => (
              <li key={index}>
                {utilityTypeLabels[entry.utility_type]} — {entry.property_name}:{' '}
                {entry.missing_periods.map(formatMonth).join(', ')}
              </li>
            ))}
          </ul>
        </Alert>
      ) : null}
    </div>
  )
}

// -------------------------------------------------------------- documenti
function DocumentsSection() {
  const palette = useChartPalette()
  const { data, isLoading, error } = useQuery({
    queryKey: ['analytics', 'documents'],
    queryFn: () => api.analytics.documents(12),
  })

  if (isLoading) return <SkeletonList rows={3} />
  if (error) return <Alert tone="error">{(error as Error).message}</Alert>
  if (!data) return null

  const monthly = data.by_month.map((point) => ({
    period: formatMonth(point.period),
    raw: point.period,
    documenti: point.count,
  }))
  const categories = capSeries(data.by_category).slice(0, 8)

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Documenti" value={String(data.total)} />
        <Stat label="Senza metadati" value={String(data.missing_metadata)} />
        <Stat label="Duplicati" value={String(data.duplicates)} />
        <Stat label="Spazio occupato" value={formatBytes(data.storage_bytes)} />
      </div>

      <Card>
        <CardHeader title="Documenti caricati per mese" />
        <div className="h-56 p-4" role="img" aria-label="Grafico dei documenti caricati per mese">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={monthly} margin={{ top: 8, right: 8, left: 0, bottom: 4 }}>
              <CartesianGrid stroke={palette.grid} strokeDasharray="3 3" vertical={false} />
              <XAxis
                dataKey="period"
                stroke={palette.axis}
                tick={{ fill: palette.textMuted, fontSize: 11 }}
                tickLine={false}
                axisLine={{ stroke: palette.grid }}
              />
              <YAxis
                stroke={palette.axis}
                tick={{ fill: palette.textMuted, fontSize: 11 }}
                tickLine={false}
                axisLine={false}
                width={32}
                allowDecimals={false}
              />
              <Tooltip
                content={<ChartTooltip formatter={(value) => `${value} documenti`} />}
                cursor={{ fill: palette.grid, fillOpacity: 0.4 }}
              />
              <Bar
                dataKey="documenti"
                name="Documenti"
                fill={palette.series[0]}
                radius={[4, 4, 0, 0]}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>

      <Card>
        <CardHeader title="Documenti per categoria" />
        {categories.length === 0 ? (
          <EmptyState title="Nessun documento in archivio" />
        ) : (
          <TableWrapper>
            <table className="w-full min-w-[320px] text-sm">
              <thead>
                <tr className="border-b border-ink-200 text-left text-xs uppercase text-ink-500 dark:border-ink-800">
                  <th className="px-4 py-2 font-semibold">Categoria</th>
                  <th className="px-4 py-2 text-right font-semibold">Documenti</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-200 dark:divide-ink-800">
                {categories.map((entry, index) => (
                  <tr key={entry.key}>
                    <td className="flex items-center gap-2 px-4 py-2 text-ink-700 dark:text-ink-300">
                      <span
                        className="inline-block h-2.5 w-2.5 shrink-0 rounded-sm"
                        style={{ backgroundColor: palette.series[index % palette.series.length] }}
                        aria-hidden
                      />
                      {entry.label}
                    </td>
                    <td className="px-4 py-2 text-right font-medium text-ink-900 dark:text-ink-100">
                      {entry.total}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrapper>
        )}
      </Card>
    </div>
  )
}

// ---------------------------------------------------------------- fiscale
function TaxSection() {
  const palette = useChartPalette()
  const currentYear = new Date().getFullYear()
  const [year, setYear] = useState(currentYear)

  const { data, isLoading, error } = useQuery({
    queryKey: ['analytics', 'tax', year],
    queryFn: () => api.analytics.tax(year),
  })

  if (isLoading) return <SkeletonList rows={3} />
  if (error) return <Alert tone="error">{(error as Error).message}</Alert>
  if (!data) return null

  const categories = capSeries(data.by_category)

  return (
    <div className="space-y-4">
      <Select
        value={year}
        onChange={(event) => setYear(Number(event.target.value))}
        className="w-auto"
        aria-label="Anno d’imposta"
      >
        {Array.from({ length: 6 }, (_, index) => currentYear + 1 - index).map((value) => (
          <option key={value} value={value}>
            Anno {value}
          </option>
        ))}
      </Select>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
        <Stat label="Totale dichiarato" value={formatCurrency(data.total_amount)} />
        <Stat label="Da verificare" value={String(data.to_verify)} />
        <Stat label="Raccolte" value={String(data.by_member.length)} />
      </div>

      <Card>
        <CardHeader title="Per familiare" />
        {data.by_member.length === 0 ? (
          <EmptyState title={`Nessuna raccolta per l’anno ${year}`} />
        ) : (
          <TableWrapper>
            <table className="w-full min-w-[480px] text-sm">
              <thead>
                <tr className="border-b border-ink-200 text-left text-xs uppercase text-ink-500 dark:border-ink-800">
                  <th className="px-4 py-2 font-semibold">Familiare</th>
                  <th className="px-4 py-2 text-right font-semibold">Documenti</th>
                  <th className="px-4 py-2 text-right font-semibold">Da verificare</th>
                  <th className="px-4 py-2 text-right font-semibold">Totale</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-200 dark:divide-ink-800">
                {data.by_member.map((entry) => (
                  <tr key={entry.tax_year_id}>
                    <td className="px-4 py-2 text-ink-900 dark:text-ink-100">
                      {entry.member_name}
                    </td>
                    <td className="px-4 py-2 text-right text-ink-700 dark:text-ink-300">
                      {entry.document_count}
                    </td>
                    <td className="px-4 py-2 text-right text-ink-700 dark:text-ink-300">
                      {entry.to_verify}
                    </td>
                    <td className="px-4 py-2 text-right font-semibold text-ink-900 dark:text-ink-100">
                      {formatCurrency(entry.total_amount)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrapper>
        )}
      </Card>

      {categories.length > 0 ? (
        <Card>
          <CardHeader title="Importi per categoria fiscale" />
          <div className="p-4">
            <div
              style={{ height: Math.max(200, categories.length * 34) }}
              role="img"
              aria-label="Grafico degli importi per categoria fiscale"
            >
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={categories.map((entry) => ({ nome: entry.label, totale: entry.total }))}
                  layout="vertical"
                  margin={{ top: 4, right: 16, left: 4, bottom: 4 }}
                >
                  <CartesianGrid stroke={palette.grid} strokeDasharray="3 3" horizontal={false} />
                  <XAxis
                    type="number"
                    stroke={palette.axis}
                    tick={{ fill: palette.textMuted, fontSize: 11 }}
                    tickLine={false}
                    axisLine={false}
                    tickFormatter={(value: number) => `${value} €`}
                  />
                  <YAxis
                    type="category"
                    dataKey="nome"
                    stroke={palette.axis}
                    tick={{ fill: palette.textMuted, fontSize: 11 }}
                    tickLine={false}
                    axisLine={false}
                    width={160}
                  />
                  <Tooltip
                    content={<ChartTooltip formatter={formatCurrency} />}
                    cursor={{ fill: palette.grid, fillOpacity: 0.4 }}
                  />
                  <Bar dataKey="totale" name="Totale" radius={[0, 4, 4, 0]}>
                    {categories.map((entry, index) => (
                      <Cell
                        key={entry.key}
                        fill={palette.series[index % palette.series.length]}
                        stroke={palette.surface}
                        strokeWidth={2}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </Card>
      ) : null}
    </div>
  )
}

// --------------------------------------------------------------- scadenze
function DeadlinesSection() {
  const palette = useChartPalette()
  const { data, isLoading, error } = useQuery({
    queryKey: ['analytics', 'deadlines'],
    queryFn: () => api.analytics.deadlines(),
  })

  if (isLoading) return <SkeletonList rows={3} />
  if (error) return <Alert tone="error">{(error as Error).message}</Alert>
  if (!data) return null

  const monthly = data.by_month.map((point) => ({
    period: formatMonth(point.period),
    raw: point.period,
    scadenze: point.count,
  }))

  const severityLabelsIt: Record<string, string> = {
    urgent: 'Urgenti',
    warning: 'Attenzione',
    info: 'Informative',
  }

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Scadenze aperte" value={String(data.open_total)} />
        <Stat label="Superate" value={String(data.overdue_total)} />
        <Stat label="Urgenti" value={String(data.by_severity.urgent ?? 0)} />
        <Stat label="Chiuse in orario (90gg)" value={`${data.completion_rate_90d}%`} />
      </div>

      <Card>
        <CardHeader title="Scadenze per mese" description="Prossimi mesi" />
        <div className="h-56 p-4" role="img" aria-label="Grafico delle scadenze per mese">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={monthly} margin={{ top: 8, right: 8, left: 0, bottom: 4 }}>
              <CartesianGrid stroke={palette.grid} strokeDasharray="3 3" vertical={false} />
              <XAxis
                dataKey="period"
                stroke={palette.axis}
                tick={{ fill: palette.textMuted, fontSize: 11 }}
                tickLine={false}
                axisLine={{ stroke: palette.grid }}
              />
              <YAxis
                stroke={palette.axis}
                tick={{ fill: palette.textMuted, fontSize: 11 }}
                tickLine={false}
                axisLine={false}
                width={32}
                allowDecimals={false}
              />
              <Tooltip
                content={<ChartTooltip formatter={(value) => `${value} scadenze`} />}
                cursor={{ fill: palette.grid, fillOpacity: 0.4 }}
              />
              <Bar
                dataKey="scadenze"
                name="Scadenze"
                fill={palette.series[0]}
                radius={[4, 4, 0, 0]}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>

      <div className="grid gap-4 sm:grid-cols-2">
        <Card>
          <CardHeader title="Per priorità" />
          <ul className="divide-y divide-ink-200 dark:divide-ink-800">
            {Object.entries(data.by_severity).map(([key, count]) => (
              <li key={key} className="flex items-center justify-between px-4 py-2.5 text-sm">
                <span className="text-ink-700 dark:text-ink-300">
                  {severityLabelsIt[key] ?? key}
                </span>
                <span className="font-semibold text-ink-900 dark:text-ink-100">{count}</span>
              </li>
            ))}
          </ul>
        </Card>

        <Card>
          <CardHeader title="Per origine" />
          <ul className="divide-y divide-ink-200 dark:divide-ink-800">
            {Object.entries(data.by_source).map(([key, count]) => (
              <li key={key} className="flex items-center justify-between px-4 py-2.5 text-sm">
                <span className="text-ink-700 dark:text-ink-300">{key}</span>
                <span className="font-semibold text-ink-900 dark:text-ink-100">{count}</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </div>
  )
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="card p-3">
      <p className="text-xs font-medium text-ink-500 dark:text-ink-400">{label}</p>
      <p className="mt-0.5 truncate text-xl font-bold text-ink-900 dark:text-ink-50">{value}</p>
    </div>
  )
}
