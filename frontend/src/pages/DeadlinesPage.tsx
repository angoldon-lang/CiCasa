/** Scadenziario centralizzato con timeline 30/60/90 giorni e filtri. */

import { useQuery } from '@tanstack/react-query'
import { clsx } from 'clsx'
import { CalendarPlus, CheckCircle2, Filter } from 'lucide-react'
import { useState } from 'react'

import { DeadlineFormModal } from '@/components/DeadlineFormModal'
import { DeadlineRow } from '@/components/DeadlineRow'
import {
  Alert, Button, Card, CardHeader, EmptyState, Select, SkeletonList,
} from '@/components/ui'
import { useAuth } from '@/hooks/useAuth'
import { api } from '@/lib/api'
import { deadlineSourceLabels, formatCurrency } from '@/lib/format'
import type { DeadlineSource } from '@/types'

type ViewMode = 'timeline' | 'list'

export default function DeadlinesPage() {
  const { can } = useAuth()
  const [view, setView] = useState<ViewMode>('timeline')
  const [propertyId, setPropertyId] = useState('')
  const [source, setSource] = useState<DeadlineSource | ''>('')
  const [statusFilter, setStatusFilter] = useState('open')
  const [formOpen, setFormOpen] = useState(false)

  const { data: properties } = useQuery({
    queryKey: ['properties'],
    queryFn: () => api.properties.list(),
  })

  const calendar = useQuery({
    queryKey: ['deadlines', 'calendar', propertyId],
    queryFn: () => api.deadlines.calendar(propertyId ? Number(propertyId) : undefined),
    enabled: view === 'timeline',
  })

  const list = useQuery({
    queryKey: ['deadlines', 'list', propertyId, source, statusFilter],
    queryFn: () =>
      api.deadlines.list({
        property_id: propertyId ? Number(propertyId) : undefined,
        source_type: source || undefined,
        status: statusFilter || undefined,
        page_size: 100,
      }),
    enabled: view === 'list',
  })

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-ink-900 dark:text-ink-50">Scadenze</h1>
          <p className="mt-0.5 text-sm text-ink-600 dark:text-ink-400">
            Bollette, rate, garanzie, documenti e promemoria in un unico calendario
          </p>
        </div>
        {can('edit') ? (
          <Button
            onClick={() => setFormOpen(true)}
            icon={<CalendarPlus className="h-4 w-4" aria-hidden />}
          >
            Nuova scadenza
          </Button>
        ) : null}
      </header>

      {/* -------------------------------------------------------- controlli */}
      <div className="flex flex-wrap items-center gap-2">
        <div
          className="inline-flex rounded-xl border border-ink-300 p-0.5 dark:border-ink-700"
          role="tablist"
          aria-label="Modalità di visualizzazione"
        >
          {(['timeline', 'list'] as ViewMode[]).map((mode) => (
            <button
              key={mode}
              type="button"
              role="tab"
              aria-selected={view === mode}
              onClick={() => setView(mode)}
              className={clsx(
                'min-h-touch rounded-lg px-4 text-sm font-medium transition-colors',
                view === mode
                  ? 'bg-brand-600 text-white'
                  : 'text-ink-700 dark:text-ink-300',
              )}
            >
              {mode === 'timeline' ? 'Timeline' : 'Elenco'}
            </button>
          ))}
        </div>

        <Select
          value={propertyId}
          onChange={(event) => setPropertyId(event.target.value)}
          className="w-auto"
          aria-label="Filtra per casa"
        >
          <option value="">Tutte le case</option>
          {properties?.map((property) => (
            <option key={property.id} value={property.id}>
              {property.name}
            </option>
          ))}
        </Select>

        {view === 'list' ? (
          <>
            <Select
              value={source}
              onChange={(event) => setSource(event.target.value as DeadlineSource | '')}
              className="w-auto"
              aria-label="Filtra per origine"
            >
              <option value="">Tutte le origini</option>
              {Object.entries(deadlineSourceLabels).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
            <Select
              value={statusFilter}
              onChange={(event) => setStatusFilter(event.target.value)}
              className="w-auto"
              aria-label="Filtra per stato"
            >
              <option value="open">Aperte</option>
              <option value="completed">Completate</option>
              <option value="cancelled">Annullate</option>
              <option value="">Tutte</option>
            </Select>
          </>
        ) : null}
      </div>

      {/* --------------------------------------------------------- timeline */}
      {view === 'timeline' ? (
        calendar.isLoading ? (
          <SkeletonList rows={4} />
        ) : calendar.error ? (
          <Alert tone="error">{(calendar.error as Error).message}</Alert>
        ) : calendar.data ? (
          <div className="space-y-4">
            {calendar.data.overdue.length > 0 ? (
              <Card className="border-danger-300 dark:border-danger-700/60">
                <CardHeader
                  title={`Superate · ${calendar.data.overdue.length}`}
                  description="Da sistemare al più presto"
                />
                <ul className="divide-y divide-ink-200 dark:divide-ink-800">
                  {calendar.data.overdue.map((deadline) => (
                    <DeadlineRow key={deadline.id} deadline={deadline} />
                  ))}
                </ul>
              </Card>
            ) : null}

            {calendar.data.total_open === 0 ? (
              <Card>
                <EmptyState
                  icon={<CheckCircle2 className="h-6 w-6" aria-hidden />}
                  title="Tutto in ordine"
                  description="Non ci sono scadenze aperte. Le nuove compariranno qui automaticamente."
                  action={
                    can('edit') ? (
                      <Button variant="secondary" onClick={() => setFormOpen(true)}>
                        Aggiungi una scadenza
                      </Button>
                    ) : undefined
                  }
                />
              </Card>
            ) : (
              calendar.data.buckets.map((bucket) => (
                <Card key={bucket.label}>
                  <CardHeader
                    title={`${bucket.label} · ${bucket.count}`}
                    description={
                      Number.parseFloat(bucket.total_amount) > 0
                        ? `Totale ${formatCurrency(bucket.total_amount)}`
                        : undefined
                    }
                  />
                  {bucket.items.length === 0 ? (
                    <p className="px-4 py-5 text-center text-sm text-ink-500 dark:text-ink-400">
                      Nessuna scadenza in questo periodo.
                    </p>
                  ) : (
                    <ul className="divide-y divide-ink-200 dark:divide-ink-800">
                      {bucket.items.map((deadline) => (
                        <DeadlineRow key={deadline.id} deadline={deadline} />
                      ))}
                    </ul>
                  )}
                </Card>
              ))
            )}
          </div>
        ) : null
      ) : list.isLoading ? (
        <SkeletonList rows={5} />
      ) : list.error ? (
        <Alert tone="error">{(list.error as Error).message}</Alert>
      ) : !list.data || list.data.items.length === 0 ? (
        <Card>
          <EmptyState
            icon={<Filter className="h-6 w-6" aria-hidden />}
            title="Nessuna scadenza con questi filtri"
            description="Modifica i filtri per vedere altre voci."
          />
        </Card>
      ) : (
        <Card>
          <CardHeader title={`${list.data.total} scadenze`} />
          <ul className="divide-y divide-ink-200 dark:divide-ink-800">
            {list.data.items.map((deadline) => (
              <DeadlineRow key={deadline.id} deadline={deadline} />
            ))}
          </ul>
        </Card>
      )}

      <DeadlineFormModal
        open={formOpen}
        onClose={() => setFormOpen(false)}
        defaultPropertyId={propertyId ? Number(propertyId) : undefined}
      />
    </div>
  )
}
