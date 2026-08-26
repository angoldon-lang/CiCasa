/** Dettaglio abitazione: utenze, condominio, inventario, documenti. */

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { clsx } from 'clsx'
import {
  ArrowLeft, Building2, FileText, Package, Plus, Receipt, ShieldCheck, Zap,
} from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'

import {
  Alert, Badge, Button, Card, CardHeader, EmptyState, Field, Input, Modal, Select,
  SkeletonList, TableWrapper, Textarea,
} from '@/components/ui'
import { useAuth } from '@/hooks/useAuth'
import { useToast } from '@/hooks/useToast'
import { api } from '@/lib/api'
import {
  condoItemTypeLabels, deviceCategoryLabels, formatCurrency, formatDate, formatNumber,
  paymentStatusClasses, paymentStatusLabels, propertyTypeLabels, utilityTypeLabels,
  utilityUnits,
} from '@/lib/format'
import type { CondoItemType, DeviceCategory, UtilityType } from '@/types'

type Tab = 'utenze' | 'condominio' | 'inventario' | 'documenti'

const TABS: { id: Tab; label: string; icon: typeof Zap }[] = [
  { id: 'utenze', label: 'Utenze', icon: Zap },
  { id: 'condominio', label: 'Condominio', icon: Building2 },
  { id: 'inventario', label: 'Inventario', icon: Package },
  { id: 'documenti', label: 'Documenti', icon: FileText },
]

export default function PropertyDetailPage() {
  const { propertyId } = useParams()
  const id = Number(propertyId)
  const { can } = useAuth()
  const [tab, setTab] = useState<Tab>('utenze')
  const [billOpen, setBillOpen] = useState(false)
  const [condoOpen, setCondoOpen] = useState(false)
  const [deviceOpen, setDeviceOpen] = useState(false)

  const property = useQuery({
    queryKey: ['properties', id],
    queryFn: () => api.properties.read(id),
    enabled: Number.isFinite(id),
  })

  if (property.isLoading) return <SkeletonList rows={4} />
  if (property.error) return <Alert tone="error">{(property.error as Error).message}</Alert>
  if (!property.data) return null

  const data = property.data

  return (
    <div className="space-y-4">
      <Link
        to="/case"
        className="inline-flex min-h-touch items-center gap-1.5 text-sm font-medium text-brand-600 dark:text-brand-400"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden />
        Tutte le case
      </Link>

      <header className="flex items-start gap-3">
        <span
          className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl text-white"
          style={{ backgroundColor: data.color ?? '#2563eb' }}
          aria-hidden
        >
          <Building2 className="h-6 w-6" />
        </span>
        <div className="min-w-0">
          <h1 className="truncate text-2xl font-bold text-ink-900 dark:text-ink-50">{data.name}</h1>
          <p className="text-sm text-ink-600 dark:text-ink-400">
            {propertyTypeLabels[data.property_type]}
            {data.full_address ? ` · ${data.full_address}` : ''}
          </p>
        </div>
      </header>

      <section className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Summary label="Utenze quest’anno" value={formatCurrency(data.year_utilities_cost)} />
        <Summary label="Dispositivi" value={String(data.device_count)} />
        <Summary label="Documenti" value={String(data.document_count)} />
        <Summary label="Scadenze aperte" value={String(data.open_deadlines)} />
      </section>

      {data.occupants.length > 0 ? (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-medium text-ink-500 dark:text-ink-400">
            Proprietari e occupanti:
          </span>
          {data.occupants.map((occupant) => (
            <Badge key={occupant.member_id}>{occupant.display_name}</Badge>
          ))}
        </div>
      ) : null}

      {/* ------------------------------------------------------------ tab */}
      <div
        className="-mx-4 flex gap-1 overflow-x-auto border-b border-ink-200 px-4 dark:border-ink-800"
        role="tablist"
        aria-label="Sezioni della casa"
      >
        {TABS.map((entry) => (
          <button
            key={entry.id}
            type="button"
            role="tab"
            aria-selected={tab === entry.id}
            onClick={() => setTab(entry.id)}
            className={clsx(
              'flex min-h-touch shrink-0 items-center gap-1.5 border-b-2 px-3 text-sm font-medium transition-colors',
              tab === entry.id
                ? 'border-brand-600 text-brand-700 dark:border-brand-400 dark:text-brand-300'
                : 'border-transparent text-ink-600 hover:text-ink-900 dark:text-ink-400 dark:hover:text-ink-100',
            )}
          >
            <entry.icon className="h-4 w-4" aria-hidden />
            {entry.label}
          </button>
        ))}
      </div>

      {tab === 'utenze' ? (
        <UtilitiesTab
          propertyId={id}
          canEdit={can('edit')}
          onCreate={() => setBillOpen(true)}
        />
      ) : null}
      {tab === 'condominio' ? (
        <CondoTab propertyId={id} canEdit={can('edit')} onCreate={() => setCondoOpen(true)} />
      ) : null}
      {tab === 'inventario' ? (
        <InventoryTab
          propertyId={id}
          canEdit={can('edit')}
          onCreate={() => setDeviceOpen(true)}
        />
      ) : null}
      {tab === 'documenti' ? <DocumentsTab propertyId={id} /> : null}

      <BillFormModal open={billOpen} onClose={() => setBillOpen(false)} propertyId={id} />
      <CondoFormModal open={condoOpen} onClose={() => setCondoOpen(false)} propertyId={id} />
      <DeviceFormModal open={deviceOpen} onClose={() => setDeviceOpen(false)} propertyId={id} />
    </div>
  )
}

function Summary({ label, value }: { label: string; value: string }) {
  return (
    <div className="card p-3">
      <p className="text-xs font-medium text-ink-500 dark:text-ink-400">{label}</p>
      <p className="mt-0.5 truncate text-lg font-bold text-ink-900 dark:text-ink-50">{value}</p>
    </div>
  )
}

// ------------------------------------------------------------------- utenze
function UtilitiesTab({
  propertyId,
  canEdit,
  onCreate,
}: {
  propertyId: number
  canEdit: boolean
  onCreate: () => void
}) {
  const queryClient = useQueryClient()
  const { notify, notifyError } = useToast()

  const { data, isLoading } = useQuery({
    queryKey: ['bills', propertyId],
    queryFn: () => api.bills.list({ property_id: propertyId, page_size: 100 }),
  })

  const markPaid = useMutation({
    mutationFn: (billId: number) => api.bills.update(billId, { payment_status: 'paid' }),
    onSuccess: () => {
      notify('Bolletta segnata come pagata.')
      void queryClient.invalidateQueries({ queryKey: ['bills'] })
      void queryClient.invalidateQueries({ queryKey: ['deadlines'] })
      void queryClient.invalidateQueries({ queryKey: ['analytics'] })
    },
    onError: notifyError,
  })

  if (isLoading) return <SkeletonList rows={3} />

  return (
    <Card>
      <CardHeader
        title="Bollette"
        description="Archivio storico per fornitore, periodo e stato di pagamento"
        action={
          canEdit ? (
            <Button
              variant="secondary"
              onClick={onCreate}
              icon={<Plus className="h-4 w-4" aria-hidden />}
            >
              Registra
            </Button>
          ) : undefined
        }
      />
      {!data || data.items.length === 0 ? (
        <EmptyState
          icon={<Zap className="h-6 w-6" aria-hidden />}
          title="Nessuna bolletta registrata"
          description="Registra le bollette per vedere i costi nel tempo e non perdere le scadenze."
          action={canEdit ? <Button onClick={onCreate}>Registra bolletta</Button> : undefined}
        />
      ) : (
        <TableWrapper>
          <table className="w-full min-w-[640px] text-sm">
            <thead>
              <tr className="border-b border-ink-200 text-left text-xs uppercase tracking-wide text-ink-500 dark:border-ink-800 dark:text-ink-400">
                <th className="px-4 py-2 font-semibold">Utenza</th>
                <th className="px-4 py-2 font-semibold">Periodo</th>
                <th className="px-4 py-2 font-semibold">Scadenza</th>
                <th className="px-4 py-2 text-right font-semibold">Importo</th>
                <th className="px-4 py-2 text-right font-semibold">Consumo</th>
                <th className="px-4 py-2 font-semibold">Stato</th>
                <th className="px-4 py-2" />
              </tr>
            </thead>
            <tbody className="divide-y divide-ink-200 dark:divide-ink-800">
              {data.items.map((bill) => (
                <tr key={bill.id}>
                  <td className="px-4 py-2.5">
                    <span className="block font-medium text-ink-900 dark:text-ink-100">
                      {utilityTypeLabels[bill.utility_type]}
                    </span>
                    <span className="block text-xs text-ink-500 dark:text-ink-400">
                      {bill.supplier ?? '—'}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 text-ink-700 dark:text-ink-300">
                    {bill.period_start ? formatDate(bill.period_start) : '—'}
                    {bill.period_end ? ` – ${formatDate(bill.period_end)}` : ''}
                  </td>
                  <td className="px-4 py-2.5 text-ink-700 dark:text-ink-300">
                    {formatDate(bill.due_date)}
                  </td>
                  <td className="px-4 py-2.5 text-right font-semibold text-ink-900 dark:text-ink-100">
                    {formatCurrency(bill.amount)}
                  </td>
                  <td className="px-4 py-2.5 text-right text-ink-700 dark:text-ink-300">
                    {formatNumber(bill.consumption, bill.consumption_unit)}
                  </td>
                  <td className="px-4 py-2.5">
                    <span className={clsx('chip', paymentStatusClasses(bill.payment_status))}>
                      {paymentStatusLabels[bill.payment_status]}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 text-right">
                    {canEdit && bill.payment_status !== 'paid' ? (
                      <button
                        type="button"
                        onClick={() => markPaid.mutate(bill.id)}
                        className="text-xs font-semibold text-positive-600 hover:underline dark:text-positive-400"
                      >
                        Segna pagata
                      </button>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrapper>
      )}
    </Card>
  )
}

// --------------------------------------------------------------- condominio
function CondoTab({
  propertyId,
  canEdit,
  onCreate,
}: {
  propertyId: number
  canEdit: boolean
  onCreate: () => void
}) {
  const queryClient = useQueryClient()
  const { notify, notifyError } = useToast()

  const { data, isLoading } = useQuery({
    queryKey: ['condo', propertyId],
    queryFn: () => api.properties.condoItems(propertyId),
  })

  const markPaid = useMutation({
    mutationFn: (itemId: number) => api.condo.update(itemId, { payment_status: 'paid' }),
    onSuccess: () => {
      notify('Rata segnata come pagata.')
      void queryClient.invalidateQueries({ queryKey: ['condo'] })
      void queryClient.invalidateQueries({ queryKey: ['deadlines'] })
    },
    onError: notifyError,
  })

  if (isLoading) return <SkeletonList rows={3} />

  return (
    <Card>
      <CardHeader
        title="Condominio"
        description="Rate, verbali di assemblea e comunicazioni"
        action={
          canEdit ? (
            <Button
              variant="secondary"
              onClick={onCreate}
              icon={<Plus className="h-4 w-4" aria-hidden />}
            >
              Aggiungi
            </Button>
          ) : undefined
        }
      />
      {!data || data.length === 0 ? (
        <EmptyState
          icon={<Building2 className="h-6 w-6" aria-hidden />}
          title="Nessuna voce condominiale"
          description="Registra rate e assemblee: le scadenze compariranno nel calendario."
          action={canEdit ? <Button onClick={onCreate}>Aggiungi voce</Button> : undefined}
        />
      ) : (
        <ul className="divide-y divide-ink-200 dark:divide-ink-800">
          {data.map((item) => (
            <li key={item.id} className="flex items-start gap-3 px-4 py-3">
              <Receipt className="mt-0.5 h-4.5 w-4.5 shrink-0 text-ink-400" aria-hidden />
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium text-ink-900 dark:text-ink-100">
                  {item.title}
                </p>
                <p className="mt-0.5 text-xs text-ink-500 dark:text-ink-400">
                  {condoItemTypeLabels[item.item_type]}
                  {item.due_date ? ` · scade il ${formatDate(item.due_date)}` : ''}
                  {item.event_date ? ` · assemblea il ${formatDate(item.event_date)}` : ''}
                </p>
                {item.description ? (
                  <p className="mt-1 text-xs text-ink-600 dark:text-ink-400">{item.description}</p>
                ) : null}
              </div>
              <div className="shrink-0 text-right">
                {item.amount ? (
                  <p className="text-sm font-semibold text-ink-900 dark:text-ink-100">
                    {formatCurrency(item.amount)}
                  </p>
                ) : null}
                <span className={clsx('chip mt-1', paymentStatusClasses(item.payment_status))}>
                  {paymentStatusLabels[item.payment_status]}
                </span>
                {canEdit && item.payment_status !== 'paid' && item.amount ? (
                  <button
                    type="button"
                    onClick={() => markPaid.mutate(item.id)}
                    className="mt-1 block w-full text-xs font-semibold text-positive-600 hover:underline dark:text-positive-400"
                  >
                    Segna pagata
                  </button>
                ) : null}
              </div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}

// --------------------------------------------------------------- inventario
function InventoryTab({
  propertyId,
  canEdit,
  onCreate,
}: {
  propertyId: number
  canEdit: boolean
  onCreate: () => void
}) {
  const { data, isLoading } = useQuery({
    queryKey: ['devices', propertyId],
    queryFn: () => api.devices.list({ property_id: propertyId, page_size: 100 }),
  })

  if (isLoading) return <SkeletonList rows={3} />

  return (
    <Card>
      <CardHeader
        title="Inventario"
        description="Elettrodomestici, impianti e garanzie"
        action={
          canEdit ? (
            <Button
              variant="secondary"
              onClick={onCreate}
              icon={<Plus className="h-4 w-4" aria-hidden />}
            >
              Aggiungi
            </Button>
          ) : undefined
        }
      />
      {!data || data.items.length === 0 ? (
        <EmptyState
          icon={<Package className="h-6 w-6" aria-hidden />}
          title="Inventario vuoto"
          description="Registra gli acquisti importanti: la scadenza della garanzia verrà tracciata da sola."
          action={canEdit ? <Button onClick={onCreate}>Aggiungi dispositivo</Button> : undefined}
        />
      ) : (
        <ul className="divide-y divide-ink-200 dark:divide-ink-800">
          {data.items.map((device) => {
            const daysLeft = device.warranty_expires_at
              ? Math.round(
                  (new Date(device.warranty_expires_at).getTime() - Date.now()) / 86_400_000,
                )
              : null
            return (
              <li key={device.id} className="flex items-start gap-3 px-4 py-3">
                <Package className="mt-0.5 h-4.5 w-4.5 shrink-0 text-ink-400" aria-hidden />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-ink-900 dark:text-ink-100">
                    {device.name}
                  </p>
                  <p className="mt-0.5 truncate text-xs text-ink-500 dark:text-ink-400">
                    {[
                      deviceCategoryLabels[device.category],
                      device.room,
                      [device.brand, device.model].filter(Boolean).join(' '),
                      device.purchase_price ? formatCurrency(device.purchase_price) : null,
                    ]
                      .filter(Boolean)
                      .join(' · ')}
                  </p>
                </div>
                {device.warranty_expires_at ? (
                  <span
                    className={clsx(
                      'chip shrink-0',
                      daysLeft !== null && daysLeft < 0
                        ? 'bg-ink-100 text-ink-600 dark:bg-ink-800 dark:text-ink-400'
                        : daysLeft !== null && daysLeft <= 60
                          ? 'bg-caution-100 text-caution-700 dark:bg-caution-700/25 dark:text-caution-100'
                          : 'bg-positive-100 text-positive-700 dark:bg-positive-700/25 dark:text-positive-100',
                    )}
                  >
                    <ShieldCheck className="h-3.5 w-3.5" aria-hidden />
                    {daysLeft !== null && daysLeft < 0
                      ? 'Garanzia scaduta'
                      : `Garanzia al ${formatDate(device.warranty_expires_at)}`}
                  </span>
                ) : null}
              </li>
            )
          })}
        </ul>
      )}
    </Card>
  )
}

// ---------------------------------------------------------------- documenti
function DocumentsTab({ propertyId }: { propertyId: number }) {
  const { data, isLoading } = useQuery({
    queryKey: ['documents', { property_id: propertyId }],
    queryFn: () => api.documents.search({ property_id: propertyId, page_size: 50 }),
  })

  if (isLoading) return <SkeletonList rows={3} />

  return (
    <Card>
      <CardHeader title="Documenti della casa" />
      {!data || data.items.length === 0 ? (
        <EmptyState
          icon={<FileText className="h-6 w-6" aria-hidden />}
          title="Nessun documento collegato"
          description="I documenti caricati indicando questa casa compariranno qui."
          action={
            <Link to="/documenti" className="btn-secondary">
              Vai all’archivio
            </Link>
          }
        />
      ) : (
        <ul className="divide-y divide-ink-200 dark:divide-ink-800">
          {data.items.map((document) => (
            <li key={document.id}>
              <Link
                to={`/documenti?apri=${document.id}`}
                className="flex min-h-touch items-center gap-3 px-4 py-2.5 hover:bg-ink-50 dark:hover:bg-ink-800/60"
              >
                <FileText className="h-4.5 w-4.5 shrink-0 text-ink-400" aria-hidden />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-medium text-ink-900 dark:text-ink-100">
                    {document.title}
                  </span>
                  <span className="block truncate text-xs text-ink-500 dark:text-ink-400">
                    {formatDate(document.document_date ?? document.created_at)}
                    {document.amount ? ` · ${formatCurrency(document.amount)}` : ''}
                  </span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}

// -------------------------------------------------------------------- form
function BillFormModal({
  open,
  onClose,
  propertyId,
}: {
  open: boolean
  onClose: () => void
  propertyId: number
}) {
  const { notify, notifyError } = useToast()
  const queryClient = useQueryClient()

  const [utilityType, setUtilityType] = useState<UtilityType>('electricity')
  const [supplier, setSupplier] = useState('')
  const [amount, setAmount] = useState('')
  const [dueDate, setDueDate] = useState('')
  const [periodStart, setPeriodStart] = useState('')
  const [periodEnd, setPeriodEnd] = useState('')
  const [consumption, setConsumption] = useState('')
  const [error, setError] = useState<string | null>(null)

  const create = useMutation({
    mutationFn: () =>
      api.bills.create({
        property_id: propertyId,
        utility_type: utilityType,
        supplier: supplier || null,
        amount: amount || '0',
        due_date: dueDate || null,
        period_start: periodStart || null,
        period_end: periodEnd || null,
        consumption: consumption || null,
        consumption_unit: consumption ? utilityUnits[utilityType] || null : null,
      }),
    onSuccess: () => {
      notify('Bolletta registrata.')
      void queryClient.invalidateQueries({ queryKey: ['bills'] })
      void queryClient.invalidateQueries({ queryKey: ['deadlines'] })
      void queryClient.invalidateQueries({ queryKey: ['analytics'] })
      setSupplier('')
      setAmount('')
      setDueDate('')
      setPeriodStart('')
      setPeriodEnd('')
      setConsumption('')
      setError(null)
      onClose()
    },
    onError: (caught) => {
      setError(caught instanceof Error ? caught.message : 'Registrazione non riuscita.')
      notifyError(caught)
    },
  })

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Registra bolletta"
      description="La scadenza di pagamento verrà creata automaticamente."
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Annulla
          </Button>
          <Button onClick={() => create.mutate()} loading={create.isPending} disabled={!amount}>
            Registra
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <Alert tone="error">{error}</Alert> : null}

        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Tipo di utenza" htmlFor="bill-type" required>
            <Select
              id="bill-type"
              value={utilityType}
              onChange={(event) => setUtilityType(event.target.value as UtilityType)}
            >
              {Object.entries(utilityTypeLabels).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Fornitore" htmlFor="bill-supplier">
            <Input
              id="bill-supplier"
              value={supplier}
              onChange={(event) => setSupplier(event.target.value)}
              placeholder="Es. Enel Energia"
            />
          </Field>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Importo" htmlFor="bill-amount" required>
            <Input
              id="bill-amount"
              type="number"
              inputMode="decimal"
              step="0.01"
              min="0"
              value={amount}
              onChange={(event) => setAmount(event.target.value)}
            />
          </Field>
          <Field label="Scadenza pagamento" htmlFor="bill-due">
            <Input
              id="bill-due"
              type="date"
              value={dueDate}
              onChange={(event) => setDueDate(event.target.value)}
            />
          </Field>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Periodo dal" htmlFor="bill-from">
            <Input
              id="bill-from"
              type="date"
              value={periodStart}
              onChange={(event) => setPeriodStart(event.target.value)}
            />
          </Field>
          <Field label="Periodo al" htmlFor="bill-to">
            <Input
              id="bill-to"
              type="date"
              value={periodEnd}
              onChange={(event) => setPeriodEnd(event.target.value)}
            />
          </Field>
        </div>

        <Field
          label="Consumo"
          htmlFor="bill-consumption"
          hint={utilityUnits[utilityType] ? `Unità: ${utilityUnits[utilityType]}` : undefined}
        >
          <Input
            id="bill-consumption"
            type="number"
            inputMode="decimal"
            step="0.001"
            min="0"
            value={consumption}
            onChange={(event) => setConsumption(event.target.value)}
          />
        </Field>
      </div>
    </Modal>
  )
}

function CondoFormModal({
  open,
  onClose,
  propertyId,
}: {
  open: boolean
  onClose: () => void
  propertyId: number
}) {
  const { notify, notifyError } = useToast()
  const queryClient = useQueryClient()

  const [itemType, setItemType] = useState<CondoItemType>('installment')
  const [title, setTitle] = useState('')
  const [amount, setAmount] = useState('')
  const [dueDate, setDueDate] = useState('')
  const [eventDate, setEventDate] = useState('')
  const [description, setDescription] = useState('')

  const create = useMutation({
    mutationFn: () =>
      api.condo.create({
        property_id: propertyId,
        item_type: itemType,
        title,
        amount: amount || null,
        due_date: dueDate || null,
        event_date: eventDate || null,
        description: description || null,
      }),
    onSuccess: () => {
      notify('Voce condominiale creata.')
      void queryClient.invalidateQueries({ queryKey: ['condo'] })
      void queryClient.invalidateQueries({ queryKey: ['deadlines'] })
      setTitle('')
      setAmount('')
      setDueDate('')
      setEventDate('')
      setDescription('')
      onClose()
    },
    onError: notifyError,
  })

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Nuova voce condominiale"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Annulla
          </Button>
          <Button
            onClick={() => create.mutate()}
            loading={create.isPending}
            disabled={!title.trim()}
          >
            Crea
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <Field label="Tipo" htmlFor="condo-type" required>
          <Select
            id="condo-type"
            value={itemType}
            onChange={(event) => setItemType(event.target.value as CondoItemType)}
          >
            {Object.entries(condoItemTypeLabels).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </Select>
        </Field>

        <Field label="Titolo" htmlFor="condo-title" required>
          <Input
            id="condo-title"
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            placeholder="Es. Rata primo trimestre 2026"
          />
        </Field>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Importo" htmlFor="condo-amount">
            <Input
              id="condo-amount"
              type="number"
              inputMode="decimal"
              step="0.01"
              min="0"
              value={amount}
              onChange={(event) => setAmount(event.target.value)}
            />
          </Field>
          <Field label="Scadenza pagamento" htmlFor="condo-due">
            <Input
              id="condo-due"
              type="date"
              value={dueDate}
              onChange={(event) => setDueDate(event.target.value)}
            />
          </Field>
        </div>

        <Field
          label="Data assemblea"
          htmlFor="condo-event"
          hint="Se indicata, viene creata una scadenza distinta per l’assemblea."
        >
          <Input
            id="condo-event"
            type="date"
            value={eventDate}
            onChange={(event) => setEventDate(event.target.value)}
          />
        </Field>

        <Field label="Descrizione" htmlFor="condo-description">
          <Textarea
            id="condo-description"
            value={description}
            onChange={(event) => setDescription(event.target.value)}
          />
        </Field>
      </div>
    </Modal>
  )
}

function DeviceFormModal({
  open,
  onClose,
  propertyId,
}: {
  open: boolean
  onClose: () => void
  propertyId: number
}) {
  const { notify, notifyError } = useToast()
  const queryClient = useQueryClient()

  const [name, setName] = useState('')
  const [category, setCategory] = useState<DeviceCategory>('other')
  const [room, setRoom] = useState('')
  const [brand, setBrand] = useState('')
  const [model, setModel] = useState('')
  const [serial, setSerial] = useState('')
  const [purchaseDate, setPurchaseDate] = useState('')
  const [price, setPrice] = useState('')
  const [vendor, setVendor] = useState('')
  const [warrantyMonths, setWarrantyMonths] = useState('24')

  const create = useMutation({
    mutationFn: () =>
      api.devices.create({
        property_id: propertyId,
        name,
        category,
        room: room || null,
        brand: brand || null,
        model: model || null,
        serial_number: serial || null,
        purchase_date: purchaseDate || null,
        purchase_price: price || null,
        vendor: vendor || null,
        warranty_months: warrantyMonths ? Number(warrantyMonths) : null,
      }),
    onSuccess: () => {
      notify('Dispositivo aggiunto. La scadenza della garanzia è già in calendario.')
      void queryClient.invalidateQueries({ queryKey: ['devices'] })
      void queryClient.invalidateQueries({ queryKey: ['deadlines'] })
      setName('')
      setRoom('')
      setBrand('')
      setModel('')
      setSerial('')
      setPurchaseDate('')
      setPrice('')
      setVendor('')
      onClose()
    },
    onError: notifyError,
  })

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Nuovo dispositivo"
      description="Dalla data d’acquisto e dalla durata si calcola la scadenza della garanzia."
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Annulla
          </Button>
          <Button
            onClick={() => create.mutate()}
            loading={create.isPending}
            disabled={!name.trim()}
          >
            Aggiungi
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <Field label="Nome" htmlFor="device-name" required>
          <Input
            id="device-name"
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="Es. Lavatrice Bosch"
          />
        </Field>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Categoria" htmlFor="device-category">
            <Select
              id="device-category"
              value={category}
              onChange={(event) => setCategory(event.target.value as DeviceCategory)}
            >
              {Object.entries(deviceCategoryLabels).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Stanza" htmlFor="device-room">
            <Input
              id="device-room"
              value={room}
              onChange={(event) => setRoom(event.target.value)}
              placeholder="Es. Cucina"
            />
          </Field>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Marca" htmlFor="device-brand">
            <Input
              id="device-brand"
              value={brand}
              onChange={(event) => setBrand(event.target.value)}
            />
          </Field>
          <Field label="Modello" htmlFor="device-model">
            <Input
              id="device-model"
              value={model}
              onChange={(event) => setModel(event.target.value)}
            />
          </Field>
        </div>

        <Field label="Numero di serie" htmlFor="device-serial">
          <Input
            id="device-serial"
            value={serial}
            onChange={(event) => setSerial(event.target.value)}
          />
        </Field>

        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Data acquisto" htmlFor="device-date">
            <Input
              id="device-date"
              type="date"
              value={purchaseDate}
              onChange={(event) => setPurchaseDate(event.target.value)}
            />
          </Field>
          <Field label="Prezzo" htmlFor="device-price">
            <Input
              id="device-price"
              type="number"
              inputMode="decimal"
              step="0.01"
              min="0"
              value={price}
              onChange={(event) => setPrice(event.target.value)}
            />
          </Field>
          <Field label="Garanzia (mesi)" htmlFor="device-warranty">
            <Input
              id="device-warranty"
              type="number"
              min="0"
              max="600"
              value={warrantyMonths}
              onChange={(event) => setWarrantyMonths(event.target.value)}
            />
          </Field>
        </div>

        <Field label="Negozio / rivenditore" htmlFor="device-vendor">
          <Input
            id="device-vendor"
            value={vendor}
            onChange={(event) => setVendor(event.target.value)}
          />
        </Field>
      </div>
    </Modal>
  )
}
