/** Creazione di una scadenza manuale. */

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { Alert, Button, Field, Input, Modal, Select, Textarea } from '@/components/ui'
import { useToast } from '@/hooks/useToast'
import { api } from '@/lib/api'
import type { RecurrenceRule } from '@/types'

const REMINDER_CHOICES = [90, 60, 30, 15, 7, 1]

const RECURRENCE_LABELS: Record<RecurrenceRule, string> = {
  none: 'Nessuna ripetizione',
  monthly: 'Mensile',
  quarterly: 'Trimestrale',
  biannual: 'Semestrale',
  annual: 'Annuale',
  custom: 'Personalizzata (ogni N giorni)',
}

export function DeadlineFormModal({
  open,
  onClose,
  defaultPropertyId,
}: {
  open: boolean
  onClose: () => void
  defaultPropertyId?: number
}) {
  const { notify, notifyError } = useToast()
  const queryClient = useQueryClient()

  const [title, setTitle] = useState('')
  const [dueDate, setDueDate] = useState('')
  const [description, setDescription] = useState('')
  const [severity, setSeverity] = useState('info')
  const [amount, setAmount] = useState('')
  const [propertyId, setPropertyId] = useState<string>(defaultPropertyId?.toString() ?? '')
  const [memberId, setMemberId] = useState('')
  const [recurrence, setRecurrence] = useState<RecurrenceRule>('none')
  const [intervalDays, setIntervalDays] = useState('')
  const [reminders, setReminders] = useState<number[]>([30, 7, 1])
  const [error, setError] = useState<string | null>(null)

  const { data: properties } = useQuery({
    queryKey: ['properties'],
    queryFn: () => api.properties.list(),
    enabled: open,
  })
  const { data: members } = useQuery({
    queryKey: ['family'],
    queryFn: () => api.family.list(),
    enabled: open,
  })

  const reset = () => {
    setTitle('')
    setDueDate('')
    setDescription('')
    setSeverity('info')
    setAmount('')
    setMemberId('')
    setRecurrence('none')
    setIntervalDays('')
    setReminders([30, 7, 1])
    setError(null)
  }

  const create = useMutation({
    mutationFn: () =>
      api.deadlines.create({
        title,
        due_date: dueDate,
        description: description || null,
        severity,
        amount: amount || null,
        property_id: propertyId ? Number(propertyId) : null,
        member_id: memberId ? Number(memberId) : null,
        recurrence,
        recurrence_interval_days:
          recurrence === 'custom' && intervalDays ? Number(intervalDays) : null,
        reminder_offsets: reminders,
      }),
    onSuccess: () => {
      notify('Scadenza creata.')
      void queryClient.invalidateQueries({ queryKey: ['deadlines'] })
      void queryClient.invalidateQueries({ queryKey: ['analytics'] })
      reset()
      onClose()
    },
    onError: (caught) => {
      setError(caught instanceof Error ? caught.message : 'Creazione non riuscita.')
      notifyError(caught)
    },
  })

  const canSubmit = title.trim().length > 0 && dueDate.length > 0

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Nuova scadenza"
      description="Verrà mostrata nella timeline e genererà i promemoria scelti."
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Annulla
          </Button>
          <Button
            onClick={() => create.mutate()}
            loading={create.isPending}
            disabled={!canSubmit}
          >
            Crea scadenza
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <Alert tone="error">{error}</Alert> : null}

        <Field label="Titolo" htmlFor="deadline-title" required>
          <Input
            id="deadline-title"
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            placeholder="Es. Revisione auto"
            maxLength={200}
          />
        </Field>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Data di scadenza" htmlFor="deadline-date" required>
            <Input
              id="deadline-date"
              type="date"
              value={dueDate}
              onChange={(event) => setDueDate(event.target.value)}
            />
          </Field>

          <Field label="Priorità" htmlFor="deadline-severity">
            <Select
              id="deadline-severity"
              value={severity}
              onChange={(event) => setSeverity(event.target.value)}
            >
              <option value="info">Informativa</option>
              <option value="warning">Attenzione</option>
              <option value="urgent">Urgente</option>
            </Select>
          </Field>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Importo (facoltativo)" htmlFor="deadline-amount">
            <Input
              id="deadline-amount"
              type="number"
              inputMode="decimal"
              step="0.01"
              min="0"
              value={amount}
              onChange={(event) => setAmount(event.target.value)}
              placeholder="0,00"
            />
          </Field>

          <Field label="Casa (facoltativo)" htmlFor="deadline-property">
            <Select
              id="deadline-property"
              value={propertyId}
              onChange={(event) => setPropertyId(event.target.value)}
            >
              <option value="">Nessuna casa</option>
              {properties?.map((property) => (
                <option key={property.id} value={property.id}>
                  {property.name}
                </option>
              ))}
            </Select>
          </Field>
        </div>

        <Field label="Familiare (facoltativo)" htmlFor="deadline-member">
          <Select
            id="deadline-member"
            value={memberId}
            onChange={(event) => setMemberId(event.target.value)}
          >
            <option value="">Nessun familiare</option>
            {members?.map((member) => (
              <option key={member.id} value={member.id}>
                {member.display_name}
              </option>
            ))}
          </Select>
        </Field>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Ripetizione" htmlFor="deadline-recurrence">
            <Select
              id="deadline-recurrence"
              value={recurrence}
              onChange={(event) => setRecurrence(event.target.value as RecurrenceRule)}
            >
              {Object.entries(RECURRENCE_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
          </Field>

          {recurrence === 'custom' ? (
            <Field label="Ogni quanti giorni" htmlFor="deadline-interval" required>
              <Input
                id="deadline-interval"
                type="number"
                min="1"
                max="3650"
                value={intervalDays}
                onChange={(event) => setIntervalDays(event.target.value)}
              />
            </Field>
          ) : null}
        </div>

        <fieldset>
          <legend className="label">Promemoria (giorni prima)</legend>
          <div className="flex flex-wrap gap-2">
            {REMINDER_CHOICES.map((offset) => {
              const active = reminders.includes(offset)
              return (
                <button
                  key={offset}
                  type="button"
                  onClick={() =>
                    setReminders((current) =>
                      active ? current.filter((o) => o !== offset) : [...current, offset],
                    )
                  }
                  aria-pressed={active}
                  className={
                    active
                      ? 'min-h-touch rounded-xl bg-brand-600 px-3.5 text-sm font-semibold text-white'
                      : 'min-h-touch rounded-xl border border-ink-300 px-3.5 text-sm font-medium text-ink-700 dark:border-ink-700 dark:text-ink-300'
                  }
                >
                  {offset === 1 ? '1 giorno' : `${offset} giorni`}
                </button>
              )
            })}
          </div>
        </fieldset>

        <Field label="Note (facoltativo)" htmlFor="deadline-description">
          <Textarea
            id="deadline-description"
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            placeholder="Dettagli utili al promemoria"
          />
        </Field>
      </div>
    </Modal>
  )
}
