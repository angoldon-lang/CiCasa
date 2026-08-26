/** Centro notifiche in-app. */

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { clsx } from 'clsx'
import { BellOff, CheckCheck } from 'lucide-react'
import { Link } from 'react-router-dom'

import { Alert, Button, Card, CardHeader, EmptyState, SkeletonList } from '@/components/ui'
import { useToast } from '@/hooks/useToast'
import { api } from '@/lib/api'
import { formatDateTime, severityClasses, severityLabels } from '@/lib/format'

export default function NotificationsPage() {
  const { notify, notifyError } = useToast()
  const queryClient = useQueryClient()

  const { data, isLoading, error } = useQuery({
    queryKey: ['notifications', 'list'],
    queryFn: () => api.notifications.list({ page_size: 50 }),
  })

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ['notifications'] })
  }

  const markAll = useMutation({
    mutationFn: () => api.notifications.markAllRead(),
    onSuccess: (result) => {
      notify(`${result.affected} notifiche segnate come lette.`)
      invalidate()
    },
    onError: notifyError,
  })

  const markOne = useMutation({
    mutationFn: (id: number) => api.notifications.markRead(id),
    onSuccess: invalidate,
    onError: notifyError,
  })

  const unread = data?.items.filter((item) => item.read_at === null).length ?? 0

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-ink-900 dark:text-ink-50">Notifiche</h1>
          <p className="mt-0.5 text-sm text-ink-600 dark:text-ink-400">
            {unread > 0 ? `${unread} non lette` : 'Tutto letto'}
          </p>
        </div>
        {unread > 0 ? (
          <Button
            variant="secondary"
            onClick={() => markAll.mutate()}
            loading={markAll.isPending}
            icon={<CheckCheck className="h-4 w-4" aria-hidden />}
          >
            Segna tutte come lette
          </Button>
        ) : null}
      </header>

      {error ? <Alert tone="error">{(error as Error).message}</Alert> : null}

      {isLoading ? (
        <SkeletonList rows={4} />
      ) : !data || data.items.length === 0 ? (
        <Card>
          <EmptyState
            icon={<BellOff className="h-6 w-6" aria-hidden />}
            title="Nessuna notifica"
            description="I promemoria delle scadenze compariranno qui secondo gli anticipi configurati."
            action={
              <Link to="/impostazioni/notifiche" className="btn-secondary">
                Configura le notifiche
              </Link>
            }
          />
        </Card>
      ) : (
        <Card>
          <CardHeader title={`${data.total} notifiche`} />
          <ul className="divide-y divide-ink-200 dark:divide-ink-800">
            {data.items.map((notification) => (
              <li
                key={notification.id}
                className={clsx(
                  'flex items-start gap-3 px-4 py-3',
                  notification.read_at === null && 'bg-brand-50/50 dark:bg-brand-900/10',
                )}
              >
                <span
                  className={clsx('chip mt-0.5 shrink-0', severityClasses(notification.severity))}
                >
                  {severityLabels[notification.severity]}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium text-ink-900 dark:text-ink-100">
                    {notification.title}
                  </p>
                  <p className="mt-0.5 whitespace-pre-line text-xs text-ink-600 dark:text-ink-400">
                    {notification.body}
                  </p>
                  <p className="mt-1 text-xs text-ink-400">
                    {formatDateTime(notification.created_at)}
                  </p>
                  {notification.link ? (
                    <Link
                      to={notification.link}
                      className="mt-1 inline-block text-xs font-semibold text-brand-600 hover:underline dark:text-brand-400"
                    >
                      Apri
                    </Link>
                  ) : null}
                </div>
                {notification.read_at === null ? (
                  <button
                    type="button"
                    onClick={() => markOne.mutate(notification.id)}
                    className="min-h-touch min-w-touch shrink-0 rounded-xl text-ink-400 hover:bg-ink-100 dark:hover:bg-ink-800"
                    aria-label={`Segna come letta: ${notification.title}`}
                  >
                    <CheckCheck className="h-4 w-4" aria-hidden />
                  </button>
                ) : null}
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  )
}
