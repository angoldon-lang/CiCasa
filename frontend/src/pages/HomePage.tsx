/** Cruscotto iniziale: scadenze, costi, ultimi documenti e azioni rapide. */

import { useQuery } from '@tanstack/react-query'
import { clsx } from 'clsx'
import {
  AlertTriangle, ArrowRight, CalendarPlus, Camera, FileText, Plus, ShieldAlert,
  TrendingDown, TrendingUp, Upload, Wallet,
} from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'

import { DeadlineRow } from '@/components/DeadlineRow'
import { DocumentUploadModal } from '@/components/DocumentUploadModal'
import { DeadlineFormModal } from '@/components/DeadlineFormModal'
import { Alert, Button, Card, CardHeader, EmptyState, SkeletonList } from '@/components/ui'
import { useAuth } from '@/hooks/useAuth'
import { api } from '@/lib/api'
import { formatCurrency, formatDate, formatPercent, plural } from '@/lib/format'
import type { QuickStat } from '@/types'

export default function HomePage() {
  const { session, can } = useAuth()
  const [uploadOpen, setUploadOpen] = useState(false)
  const [cameraCapture, setCameraCapture] = useState(false)
  const [deadlineOpen, setDeadlineOpen] = useState(false)

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['analytics', 'overview'],
    queryFn: () => api.analytics.overview(),
  })

  const firstName = session?.user.full_name.split(' ')[0] ?? ''
  const greeting = getGreeting()

  return (
    <div className="space-y-5">
      <header>
        <h1 className="text-2xl font-bold text-ink-900 dark:text-ink-50">
          {greeting}
          {firstName ? `, ${firstName}` : ''}
        </h1>
        <p className="mt-0.5 text-sm text-ink-600 dark:text-ink-400">
          {new Date().toLocaleDateString('it-IT', {
            weekday: 'long',
            day: 'numeric',
            month: 'long',
          })}
        </p>
      </header>

      {/* ------------------------------------------------------ azioni rapide */}
      <section aria-label="Azioni rapide" className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
        <QuickAction
          icon={<Upload className="h-5 w-5" aria-hidden />}
          label="Carica documento"
          onClick={() => {
            setCameraCapture(false)
            setUploadOpen(true)
          }}
          disabled={!can('upload')}
        />
        <QuickAction
          icon={<Camera className="h-5 w-5" aria-hidden />}
          label="Scatta ricevuta"
          onClick={() => {
            setCameraCapture(true)
            setUploadOpen(true)
          }}
          disabled={!can('upload')}
        />
        <QuickAction
          icon={<CalendarPlus className="h-5 w-5" aria-hidden />}
          label="Aggiungi scadenza"
          onClick={() => setDeadlineOpen(true)}
          disabled={!can('edit')}
        />
        <QuickAction
          icon={<Plus className="h-5 w-5" aria-hidden />}
          label="Aggiungi dispositivo"
          to="/case"
        />
      </section>

      {error ? (
        <Alert tone="error" title="Dati non caricati">
          {(error as Error).message}{' '}
          <button type="button" onClick={() => void refetch()} className="font-semibold underline">
            Riprova
          </button>
        </Alert>
      ) : null}

      {isLoading ? (
        <SkeletonList rows={4} />
      ) : data ? (
        <>
          {/* -------------------------------------------------- indicatori */}
          <section aria-label="Indicatori" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            {data.stats.map((stat) => (
              <StatCard key={stat.label} stat={stat} />
            ))}
          </section>

          {/* ---------------------------------------------------- scadute */}
          {data.overdue.length > 0 ? (
            <Card className="border-danger-300 dark:border-danger-700/60">
              <CardHeader
                title={
                  <span className="flex items-center gap-2 text-danger-700 dark:text-danger-300">
                    <AlertTriangle className="h-4.5 w-4.5" aria-hidden />
                    Scadenze superate
                  </span>
                }
                description={`${data.overdue.length} voci richiedono attenzione immediata`}
              />
              <ul className="divide-y divide-ink-200 dark:divide-ink-800">
                {data.overdue.slice(0, 5).map((deadline) => (
                  <DeadlineRow key={deadline.id} deadline={deadline} />
                ))}
              </ul>
            </Card>
          ) : null}

          {/* ------------------------------------------- prossime scadenze */}
          <Card>
            <CardHeader
              title="Prossime scadenze"
              description="Entro 30, 60 e 90 giorni"
              action={
                <Link
                  to="/scadenze"
                  className="inline-flex min-h-touch items-center gap-1 text-sm font-medium text-brand-600 dark:text-brand-400"
                >
                  Tutte
                  <ArrowRight className="h-4 w-4" aria-hidden />
                </Link>
              }
            />
            {data.deadlines_30.length + data.deadlines_60.length + data.deadlines_90.length ===
            0 ? (
              <EmptyState
                title="Nessuna scadenza nei prossimi 90 giorni"
                description="Le scadenze compaiono qui automaticamente da bollette, rate, garanzie e documenti."
                action={
                  <Button variant="secondary" onClick={() => setDeadlineOpen(true)}>
                    Aggiungi una scadenza
                  </Button>
                }
              />
            ) : (
              <div>
                <DeadlineGroup label="Entro 30 giorni" items={data.deadlines_30} />
                <DeadlineGroup label="Entro 60 giorni" items={data.deadlines_60} />
                <DeadlineGroup label="Entro 90 giorni" items={data.deadlines_90} />
              </div>
            )}
          </Card>

          {/* `items-start`: ogni card si dimensiona sul proprio contenuto
              invece di allungarsi fino all'altezza della vicina. */}
          <div className="grid items-start gap-4 lg:grid-cols-2">
            {/* ------------------------------------------ garanzie in scadenza */}
            <Card>
              <CardHeader
                title="Garanzie in scadenza"
                description="Entro 90 giorni: ancora in tempo per farle valere"
              />
              {data.expiring_warranties.length === 0 ? (
                <EmptyState
                  icon={<ShieldAlert className="h-6 w-6" aria-hidden />}
                  title="Nessuna garanzia in scadenza"
                  description="Aggiungi i tuoi elettrodomestici all’inventario per non perdere le garanzie."
                />
              ) : (
                <ul className="divide-y divide-ink-200 dark:divide-ink-800">
                  {data.expiring_warranties.slice(0, 5).map((deadline) => (
                    <DeadlineRow key={deadline.id} deadline={deadline} />
                  ))}
                </ul>
              )}
            </Card>

            {/* ------------------------------------------- ultimi documenti */}
            <Card>
              <CardHeader
                title="Ultimi documenti"
                action={
                  <Link
                    to="/documenti"
                    className="inline-flex min-h-touch items-center gap-1 text-sm font-medium text-brand-600 dark:text-brand-400"
                  >
                    Archivio
                    <ArrowRight className="h-4 w-4" aria-hidden />
                  </Link>
                }
              />
              {data.recent_documents.length === 0 ? (
                <EmptyState
                  icon={<FileText className="h-6 w-6" aria-hidden />}
                  title="Archivio ancora vuoto"
                  description="Carica la prima bolletta o scatta la foto di uno scontrino."
                  action={
                    can('upload') ? (
                      <Button onClick={() => setUploadOpen(true)}>Carica documento</Button>
                    ) : undefined
                  }
                />
              ) : (
                <ul className="divide-y divide-ink-200 dark:divide-ink-800">
                  {data.recent_documents.map((document) => (
                    <li key={document.id}>
                      <Link
                        to={`/documenti?apri=${document.id}`}
                        className="flex min-h-touch items-center gap-3 px-4 py-2.5 hover:bg-ink-50 dark:hover:bg-ink-800/60"
                      >
                        <FileText
                          className="h-4.5 w-4.5 shrink-0 text-ink-400"
                          aria-hidden
                        />
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-sm font-medium text-ink-900 dark:text-ink-100">
                            {document.title}
                          </span>
                          <span className="block truncate text-xs text-ink-500 dark:text-ink-400">
                            {[
                              document.property_name,
                              document.category_path?.split('/').pop(),
                              formatDate(document.created_at),
                            ]
                              .filter(Boolean)
                              .join(' · ')}
                          </span>
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          </div>

          {/* ------------------------------------------- raccolte fiscali */}
          {data.incomplete_tax_years.length > 0 ? (
            <Card>
              <CardHeader
                title="Raccolta fiscale da completare"
                description="Documenti mancanti o ancora da verificare"
                action={
                  <Link
                    to="/fiscale"
                    className="inline-flex min-h-touch items-center gap-1 text-sm font-medium text-brand-600 dark:text-brand-400"
                  >
                    Apri
                    <ArrowRight className="h-4 w-4" aria-hidden />
                  </Link>
                }
              />
              <ul className="divide-y divide-ink-200 dark:divide-ink-800">
                {data.incomplete_tax_years.map((entry) => (
                  <li key={entry.tax_year_id}>
                    <Link
                      to={`/fiscale/${entry.member_id}/${entry.year}`}
                      className="flex min-h-touch items-center gap-3 px-4 py-3 hover:bg-ink-50 dark:hover:bg-ink-800/60"
                    >
                      <Wallet className="h-4.5 w-4.5 shrink-0 text-ink-400" aria-hidden />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm font-medium text-ink-900 dark:text-ink-100">
                          {entry.member_name} — anno {entry.year}
                        </span>
                        <span className="block text-xs text-ink-500 dark:text-ink-400">
                          {plural(entry.document_count, 'documento', 'documenti')}
                          {entry.to_verify > 0 ? `, ${entry.to_verify} da verificare` : ''}
                        </span>
                      </span>
                      <ArrowRight className="h-4 w-4 shrink-0 text-ink-400" aria-hidden />
                    </Link>
                  </li>
                ))}
              </ul>
            </Card>
          ) : null}
        </>
      ) : null}

      <DocumentUploadModal
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
        captureFromCamera={cameraCapture}
      />
      <DeadlineFormModal open={deadlineOpen} onClose={() => setDeadlineOpen(false)} />
    </div>
  )
}

function getGreeting(): string {
  const hour = new Date().getHours()
  if (hour < 5) return 'Buonanotte'
  if (hour < 13) return 'Buongiorno'
  if (hour < 18) return 'Buon pomeriggio'
  return 'Buonasera'
}

function QuickAction({
  icon,
  label,
  onClick,
  to,
  disabled,
}: {
  icon: React.ReactNode
  label: string
  onClick?: () => void
  to?: string
  disabled?: boolean
}) {
  const classes = clsx(
    'flex min-h-[72px] flex-col items-center justify-center gap-1.5 rounded-2xl px-2 py-3',
    'text-center text-xs font-semibold transition-colors',
    'border border-ink-200 bg-white text-ink-800 shadow-card',
    'hover:border-brand-300 hover:bg-brand-50 hover:text-brand-700',
    'dark:border-ink-800 dark:bg-ink-900 dark:text-ink-100 dark:hover:bg-ink-800',
    disabled && 'pointer-events-none opacity-50',
  )

  if (to) {
    return (
      <Link to={to} className={classes}>
        <span className="text-brand-600 dark:text-brand-400">{icon}</span>
        {label}
      </Link>
    )
  }
  return (
    <button type="button" onClick={onClick} className={classes} disabled={disabled}>
      <span className="text-brand-600 dark:text-brand-400">{icon}</span>
      {label}
    </button>
  )
}

function StatCard({ stat }: { stat: QuickStat }) {
  const TrendIcon = stat.trend === 'up' ? TrendingUp : stat.trend === 'down' ? TrendingDown : null
  return (
    <div className="card p-3.5">
      <p className="text-xs font-medium text-ink-600 dark:text-ink-400">{stat.label}</p>
      <p className="mt-1 text-xl font-bold text-ink-900 dark:text-ink-50">{stat.value}</p>
      <div className="mt-1 flex items-center gap-1.5">
        {stat.delta_percent !== null && TrendIcon ? (
          <span
            className={clsx(
              'inline-flex items-center gap-0.5 text-xs font-semibold',
              stat.delta_percent > 0
                ? 'text-danger-600 dark:text-danger-400'
                : 'text-positive-600 dark:text-positive-400',
            )}
          >
            <TrendIcon className="h-3.5 w-3.5" aria-hidden />
            {formatPercent(stat.delta_percent)}
          </span>
        ) : null}
        {stat.hint ? (
          <span className="truncate text-xs text-ink-500 dark:text-ink-400">{stat.hint}</span>
        ) : null}
      </div>
    </div>
  )
}

function DeadlineGroup({
  label,
  items,
}: {
  label: string
  items: import('@/types').Deadline[]
}) {
  if (items.length === 0) return null
  return (
    <div>
      <p className="bg-ink-50 px-4 py-1.5 text-xs font-semibold uppercase tracking-wide text-ink-500 dark:bg-ink-950/60 dark:text-ink-400">
        {label} · {items.length}
        {items.some((item) => item.amount) ? (
          <span className="ml-2 normal-case tracking-normal">
            {formatCurrency(
              items.reduce((sum, item) => sum + Number.parseFloat(item.amount ?? '0'), 0),
            )}
          </span>
        ) : null}
      </p>
      <ul className="divide-y divide-ink-200 dark:divide-ink-800">
        {items.slice(0, 6).map((deadline) => (
          <DeadlineRow key={deadline.id} deadline={deadline} />
        ))}
      </ul>
    </div>
  )
}
