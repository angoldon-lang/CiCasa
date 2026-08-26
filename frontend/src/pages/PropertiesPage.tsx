/** Elenco delle abitazioni gestite. */

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Building2, MapPin, Plus } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'

import {
  Alert, Button, Card, EmptyState, Field, Input, Modal, Select, SkeletonList, Textarea,
} from '@/components/ui'
import { useAuth } from '@/hooks/useAuth'
import { useToast } from '@/hooks/useToast'
import { api } from '@/lib/api'
import { propertyTypeLabels } from '@/lib/format'
import type { PropertyType } from '@/types'

export default function PropertiesPage() {
  const { can } = useAuth()
  const [formOpen, setFormOpen] = useState(false)

  const { data, isLoading, error } = useQuery({
    queryKey: ['properties'],
    queryFn: () => api.properties.list(),
  })

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-ink-900 dark:text-ink-50">Case</h1>
          <p className="mt-0.5 text-sm text-ink-600 dark:text-ink-400">
            Utenze, condominio, inventario e documenti per ogni abitazione
          </p>
        </div>
        {can('edit') ? (
          <Button onClick={() => setFormOpen(true)} icon={<Plus className="h-4 w-4" aria-hidden />}>
            Nuova casa
          </Button>
        ) : null}
      </header>

      {error ? <Alert tone="error">{(error as Error).message}</Alert> : null}

      {isLoading ? (
        <SkeletonList rows={3} />
      ) : !data || data.length === 0 ? (
        <Card>
          <EmptyState
            icon={<Building2 className="h-6 w-6" aria-hidden />}
            title="Nessuna abitazione registrata"
            description="Aggiungi la prima casa per iniziare a tracciare bollette, rate condominiali e garanzie."
            action={
              can('edit') ? (
                <Button onClick={() => setFormOpen(true)}>Aggiungi la prima casa</Button>
              ) : undefined
            }
          />
        </Card>
      ) : (
        <ul className="grid gap-3 sm:grid-cols-2">
          {data.map((property) => (
            <li key={property.id}>
              <Link
                to={`/case/${property.id}`}
                className="card flex h-full items-start gap-3 p-4 transition-colors hover:border-brand-300 hover:bg-brand-50/40 dark:hover:bg-ink-800/60"
              >
                <span
                  className="mt-0.5 flex h-11 w-11 shrink-0 items-center justify-center rounded-xl text-white"
                  style={{ backgroundColor: property.color ?? '#2563eb' }}
                  aria-hidden
                >
                  <Building2 className="h-5 w-5" />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-base font-semibold text-ink-900 dark:text-ink-100">
                    {property.name}
                  </span>
                  <span className="mt-0.5 block text-xs font-medium text-brand-600 dark:text-brand-400">
                    {propertyTypeLabels[property.property_type]}
                  </span>
                  {property.full_address ? (
                    <span className="mt-1.5 flex items-start gap-1 text-xs text-ink-500 dark:text-ink-400">
                      <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
                      <span className="truncate">{property.full_address}</span>
                    </span>
                  ) : null}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}

      <PropertyFormModal open={formOpen} onClose={() => setFormOpen(false)} />
    </div>
  )
}

export function PropertyFormModal({
  open,
  onClose,
}: {
  open: boolean
  onClose: () => void
}) {
  const { notify, notifyError } = useToast()
  const queryClient = useQueryClient()

  const [name, setName] = useState('')
  const [propertyType, setPropertyType] = useState<PropertyType>('primary')
  const [street, setStreet] = useState('')
  const [postalCode, setPostalCode] = useState('')
  const [city, setCity] = useState('')
  const [province, setProvince] = useState('')
  const [adminName, setAdminName] = useState('')
  const [adminEmail, setAdminEmail] = useState('')
  const [adminPhone, setAdminPhone] = useState('')
  const [notes, setNotes] = useState('')
  const [error, setError] = useState<string | null>(null)

  const create = useMutation({
    mutationFn: () =>
      api.properties.create({
        name,
        property_type: propertyType,
        street: street || null,
        postal_code: postalCode || null,
        city: city || null,
        province: province ? province.toUpperCase() : null,
        admin_name: adminName || null,
        admin_email: adminEmail || null,
        admin_phone: adminPhone || null,
        notes: notes || null,
      }),
    onSuccess: () => {
      notify('Abitazione creata.')
      void queryClient.invalidateQueries({ queryKey: ['properties'] })
      setName('')
      setStreet('')
      setPostalCode('')
      setCity('')
      setProvince('')
      setAdminName('')
      setAdminEmail('')
      setAdminPhone('')
      setNotes('')
      setError(null)
      onClose()
    },
    onError: (caught) => {
      setError(caught instanceof Error ? caught.message : 'Creazione non riuscita.')
      notifyError(caught)
    },
  })

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Nuova abitazione"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Annulla
          </Button>
          <Button
            onClick={() => create.mutate()}
            loading={create.isPending}
            disabled={name.trim().length === 0}
          >
            Crea
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <Alert tone="error">{error}</Alert> : null}

        <Field label="Nome della casa" htmlFor="property-name" required>
          <Input
            id="property-name"
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="Es. Casa Modena"
          />
        </Field>

        <Field label="Tipologia" htmlFor="property-type">
          <Select
            id="property-type"
            value={propertyType}
            onChange={(event) => setPropertyType(event.target.value as PropertyType)}
          >
            {Object.entries(propertyTypeLabels).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </Select>
        </Field>

        <Field label="Indirizzo" htmlFor="property-street">
          <Input
            id="property-street"
            value={street}
            onChange={(event) => setStreet(event.target.value)}
            placeholder="Via e numero civico"
          />
        </Field>

        <div className="grid grid-cols-3 gap-3">
          <Field label="CAP" htmlFor="property-cap">
            <Input
              id="property-cap"
              value={postalCode}
              onChange={(event) => setPostalCode(event.target.value)}
              inputMode="numeric"
              maxLength={5}
            />
          </Field>
          <Field label="Comune" htmlFor="property-city">
            <Input
              id="property-city"
              value={city}
              onChange={(event) => setCity(event.target.value)}
            />
          </Field>
          <Field label="Prov." htmlFor="property-province">
            <Input
              id="property-province"
              value={province}
              onChange={(event) => setProvince(event.target.value)}
              maxLength={2}
              className="uppercase"
            />
          </Field>
        </div>

        <fieldset className="space-y-3 rounded-xl border border-ink-200 p-3 dark:border-ink-800">
          <legend className="px-1 text-sm font-medium text-ink-700 dark:text-ink-300">
            Amministratore di condominio (facoltativo)
          </legend>
          <Field label="Nome o studio" htmlFor="property-admin">
            <Input
              id="property-admin"
              value={adminName}
              onChange={(event) => setAdminName(event.target.value)}
            />
          </Field>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Email" htmlFor="property-admin-email">
              <Input
                id="property-admin-email"
                type="email"
                value={adminEmail}
                onChange={(event) => setAdminEmail(event.target.value)}
              />
            </Field>
            <Field label="Telefono" htmlFor="property-admin-phone">
              <Input
                id="property-admin-phone"
                type="tel"
                value={adminPhone}
                onChange={(event) => setAdminPhone(event.target.value)}
              />
            </Field>
          </div>
        </fieldset>

        <Field label="Note" htmlFor="property-notes">
          <Textarea
            id="property-notes"
            value={notes}
            onChange={(event) => setNotes(event.target.value)}
          />
        </Field>
      </div>
    </Modal>
  )
}

