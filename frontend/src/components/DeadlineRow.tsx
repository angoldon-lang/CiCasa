/** Riga di una scadenza, con azioni rapide di completamento e rinvio. */

import { useMutation, useQueryClient } from '@tanstack/react-query'
import { clsx } from 'clsx'
import { CalendarClock, Check, MoreHorizontal } from 'lucide-react'
import { useState } from 'react'

import { Button, Modal } from '@/components/ui'
import { useAuth } from '@/hooks/useAuth'
import { useToast } from '@/hooks/useToast'
import { api } from '@/lib/api'
import {
  deadlineSourceLabels, formatCurrency, formatDate, formatRelativeDays, severityClasses,
  severityLabels,
} from '@/lib/format'
import type { Deadline } from '@/types'

export function DeadlineRow({ deadline }: { deadline: Deadline }) {
  const { can } = useAuth()
  const { notify, notifyError } = useToast()
  const queryClient = useQueryClient()
  const [postponeOpen, setPostponeOpen] = useState(false)
  const [newDate, setNewDate] = useState('')

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ['deadlines'] })
    void queryClient.invalidateQueries({ queryKey: ['analytics'] })
  }

  const complete = useMutation({
    mutationFn: () => api.deadlines.complete(deadline.id),
    onSuccess: () => {
      notify('Scadenza completata.')
      invalidate()
    },
    onError: notifyError,
  })

  const postpone = useMutation({
    mutationFn: () => api.deadlines.postpone(deadline.id, newDate),
    onSuccess: () => {
      notify('Scadenza rinviata.')
      setPostponeOpen(false)
      invalidate()
    },
    onError: notifyError,
  })

  const severity = deadline.effective_severity ?? deadline.severity
  const isOverdue = (deadline.days_left ?? 0) < 0

  return (
    <>
      <li className="flex items-start gap-3 px-4 py-3">
        <span
          className={clsx(
            'mt-0.5 inline-flex h-2.5 w-2.5 shrink-0 rounded-full',
            severity === 'urgent'
              ? 'bg-danger-500'
              : severity === 'warning'
                ? 'bg-caution-500'
                : 'bg-brand-500',
          )}
          aria-label={severityLabels[severity]}
        />

        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium text-ink-900 dark:text-ink-100">
            {deadline.title}
          </p>
          <p className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-ink-500 dark:text-ink-400">
            <span className={clsx(isOverdue && 'font-semibold text-danger-600 dark:text-danger-400')}>
              {formatDate(deadline.due_date)} · {formatRelativeDays(deadline.days_left)}
            </span>
            {deadline.amount ? <span>{formatCurrency(deadline.amount)}</span> : null}
            {deadline.property_name ? <span>{deadline.property_name}</span> : null}
            {deadline.member_name ? <span>{deadline.member_name}</span> : null}
          </p>
          <span
            className={clsx('chip mt-1.5', severityClasses(severity))}
            title={`Origine: ${deadlineSourceLabels[deadline.source_type]}`}
          >
            {deadlineSourceLabels[deadline.source_type]}
          </span>
        </div>

        {can('edit') && deadline.status === 'open' ? (
          <div className="flex shrink-0 items-center gap-1">
            <button
              type="button"
              onClick={() => complete.mutate()}
              disabled={complete.isPending}
              className="inline-flex min-h-touch min-w-touch items-center justify-center rounded-xl text-positive-600 hover:bg-positive-50 disabled:opacity-50 dark:hover:bg-positive-700/20"
              aria-label={`Segna come completata: ${deadline.title}`}
              title="Segna come completata"
            >
              <Check className="h-5 w-5" aria-hidden />
            </button>
            <button
              type="button"
              onClick={() => {
                setNewDate(deadline.due_date)
                setPostponeOpen(true)
              }}
              className="inline-flex min-h-touch min-w-touch items-center justify-center rounded-xl text-ink-500 hover:bg-ink-100 dark:hover:bg-ink-800"
              aria-label={`Rinvia: ${deadline.title}`}
              title="Rinvia"
            >
              <CalendarClock className="h-5 w-5" aria-hidden />
            </button>
          </div>
        ) : deadline.status !== 'open' ? (
          <MoreHorizontal className="h-5 w-5 shrink-0 text-ink-400" aria-hidden />
        ) : null}
      </li>

      <Modal
        open={postponeOpen}
        onClose={() => setPostponeOpen(false)}
        title="Rinvia scadenza"
        description={deadline.title}
        size="sm"
        footer={
          <>
            <Button variant="secondary" onClick={() => setPostponeOpen(false)}>
              Annulla
            </Button>
            <Button
              onClick={() => postpone.mutate()}
              loading={postpone.isPending}
              disabled={!newDate || newDate <= deadline.due_date}
            >
              Rinvia
            </Button>
          </>
        }
      >
        <label className="label" htmlFor={`postpone-${deadline.id}`}>
          Nuova data
        </label>
        <input
          id={`postpone-${deadline.id}`}
          type="date"
          className="input"
          value={newDate}
          min={deadline.due_date}
          onChange={(event) => setNewDate(event.target.value)}
        />
        <p className="mt-2 text-xs text-ink-500 dark:text-ink-400">
          La nuova data deve essere successiva a quella attuale
          ({formatDate(deadline.due_date)}).
        </p>
      </Modal>
    </>
  )
}
