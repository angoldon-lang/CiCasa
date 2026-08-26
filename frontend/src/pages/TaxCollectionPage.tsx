/**
 * Dettaglio di una raccolta fiscale e wizard "Prepara per il commercialista".
 */

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { clsx } from 'clsx'
import {
  ArrowLeft, ArrowRight, CheckCircle2, Download, FileCheck2, Package, Plus, Trash2,
  Upload,
} from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'

import { DocumentUploadModal } from '@/components/DocumentUploadModal'
import {
  Alert, Badge, Button, Card, CardHeader, EmptyState, Field, Input, Modal, Select,
  SkeletonList, TableWrapper, Textarea,
} from '@/components/ui'
import { useAuth } from '@/hooks/useAuth'
import { useToast } from '@/hooks/useToast'
import { api } from '@/lib/api'
import {
  formatBytes, formatCurrency, formatDate, plural, taxStatusLabels, verificationLabels,
} from '@/lib/format'
import type { TaxVerificationStatus } from '@/types'

export default function TaxCollectionPage() {
  const { memberId, year } = useParams()
  const member = Number(memberId)
  const taxYear = Number(year)
  const { can } = useAuth()
  const { notify, notifyError } = useToast()
  const queryClient = useQueryClient()

  const [addOpen, setAddOpen] = useState(false)
  const [wizardOpen, setWizardOpen] = useState(false)

  const collection = useQuery({
    queryKey: ['tax', 'collection', member, taxYear],
    queryFn: () => api.tax.collection(member, taxYear),
    enabled: Number.isFinite(member) && Number.isFinite(taxYear),
  })

  const updateStatus = useMutation({
    mutationFn: (status: string) =>
      api.tax.updateYear(collection.data!.id, { status }),
    onSuccess: () => {
      notify('Stato della raccolta aggiornato.')
      void queryClient.invalidateQueries({ queryKey: ['tax'] })
      void queryClient.invalidateQueries({ queryKey: ['deadlines'] })
    },
    onError: notifyError,
  })

  const updateVerification = useMutation({
    mutationFn: ({ id, status }: { id: number; status: TaxVerificationStatus }) =>
      api.tax.updateDocument(id, { verification_status: status }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['tax', 'collection'] })
    },
    onError: notifyError,
  })

  const removeDocument = useMutation({
    mutationFn: (id: number) => api.tax.removeDocument(id),
    onSuccess: () => {
      notify('Documento rimosso dalla raccolta. Il file resta in archivio.')
      void queryClient.invalidateQueries({ queryKey: ['tax', 'collection'] })
    },
    onError: notifyError,
  })

  if (collection.isLoading) return <SkeletonList rows={4} />
  if (collection.error) {
    return (
      <div className="space-y-4">
        <BackLink />
        <Alert tone="error">{(collection.error as Error).message}</Alert>
      </div>
    )
  }
  if (!collection.data) return null

  const data = collection.data
  const categories = Object.entries(data.by_category)

  return (
    <div className="space-y-4">
      <BackLink />

      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-ink-900 dark:text-ink-50">
            {data.member_name}
          </h1>
          <p className="mt-0.5 text-sm text-ink-600 dark:text-ink-400">
            Anno d’imposta {data.year} · {taxStatusLabels[data.status]}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {can('upload') ? (
            <Button
              variant="secondary"
              onClick={() => setAddOpen(true)}
              icon={<Plus className="h-4 w-4" aria-hidden />}
            >
              Aggiungi documento
            </Button>
          ) : null}
          {can('export') ? (
            <Button
              onClick={() => setWizardOpen(true)}
              icon={<Package className="h-4 w-4" aria-hidden />}
              disabled={data.document_count === 0}
            >
              Prepara per il commercialista
            </Button>
          ) : null}
        </div>
      </header>

      <section className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Summary label="Documenti" value={String(data.document_count)} />
        <Summary label="Da verificare" value={String(data.to_verify_count)} />
        <Summary label="Totale dichiarato" value={formatCurrency(data.total_amount)} />
        <Summary
          label="Ultimo export"
          value={
            data.last_export?.completed_at ? formatDate(data.last_export.completed_at) : 'Mai'
          }
        />
      </section>

      {can('edit') ? (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-sm text-ink-600 dark:text-ink-400">Stato della raccolta:</span>
          <Select
            value={data.status}
            onChange={(event) => updateStatus.mutate(event.target.value)}
            className="w-auto"
            aria-label="Stato della raccolta"
          >
            {Object.entries(taxStatusLabels).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </Select>
        </div>
      ) : null}

      {/* --------------------------------------------------- per categoria */}
      {categories.length > 0 ? (
        <Card>
          <CardHeader title="Riepilogo per categoria" />
          <TableWrapper>
            <table className="w-full min-w-[520px] text-sm">
              <thead>
                <tr className="border-b border-ink-200 text-left text-xs uppercase tracking-wide text-ink-500 dark:border-ink-800 dark:text-ink-400">
                  <th className="px-4 py-2 font-semibold">Categoria</th>
                  <th className="px-4 py-2 text-right font-semibold">Documenti</th>
                  <th className="px-4 py-2 text-right font-semibold">Da verificare</th>
                  <th className="px-4 py-2 text-right font-semibold">Totale</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-200 dark:divide-ink-800">
                {categories.map(([name, values]) => (
                  <tr key={name}>
                    <td className="px-4 py-2.5 text-ink-900 dark:text-ink-100">
                      <span className="font-mono text-xs text-ink-500">{values.code}</span> {name}
                    </td>
                    <td className="px-4 py-2.5 text-right text-ink-700 dark:text-ink-300">
                      {values.count}
                    </td>
                    <td className="px-4 py-2.5 text-right">
                      {values.to_verify > 0 ? (
                        <span className="chip bg-caution-100 text-caution-700 dark:bg-caution-700/25 dark:text-caution-100">
                          {values.to_verify}
                        </span>
                      ) : (
                        <span className="text-ink-400">—</span>
                      )}
                    </td>
                    <td className="px-4 py-2.5 text-right font-semibold text-ink-900 dark:text-ink-100">
                      {formatCurrency(values.total)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrapper>
        </Card>
      ) : null}

      {/* ------------------------------------------------------- documenti */}
      <Card>
        <CardHeader title="Documenti della raccolta" />
        {data.documents.length === 0 ? (
          <EmptyState
            icon={<FileCheck2 className="h-6 w-6" aria-hidden />}
            title="Nessun documento raccolto"
            description="Aggiungi le spese detraibili man mano che arrivano: a fine anno l’export sarà già pronto."
            action={
              can('upload') ? (
                <Button onClick={() => setAddOpen(true)}>Aggiungi il primo documento</Button>
              ) : undefined
            }
          />
        ) : (
          <ul className="divide-y divide-ink-200 dark:divide-ink-800">
            {data.documents.map((taxDocument) => (
              <li key={taxDocument.id} className="flex items-start gap-3 px-4 py-3">
                <span className="mt-0.5 font-mono text-xs text-ink-400">
                  {taxDocument.category_code}
                </span>
                <div className="min-w-0 flex-1">
                  <Link
                    to={`/documenti?apri=${taxDocument.document_id}`}
                    className="block truncate text-sm font-medium text-ink-900 hover:underline dark:text-ink-100"
                  >
                    {taxDocument.document_title ?? 'Documento'}
                  </Link>
                  <p className="mt-0.5 truncate text-xs text-ink-500 dark:text-ink-400">
                    {[
                      taxDocument.category_name,
                      formatDate(taxDocument.document_date),
                      taxDocument.issuer,
                      taxDocument.is_deductible ? 'Detraibile' : null,
                    ]
                      .filter(Boolean)
                      .join(' · ')}
                  </p>
                  {taxDocument.accountant_notes ? (
                    <p className="mt-1 text-xs italic text-ink-600 dark:text-ink-400">
                      {taxDocument.accountant_notes}
                    </p>
                  ) : null}
                </div>
                <div className="shrink-0 text-right">
                  <p className="text-sm font-semibold text-ink-900 dark:text-ink-100">
                    {formatCurrency(taxDocument.amount)}
                  </p>
                  {can('edit') ? (
                    <select
                      value={taxDocument.verification_status}
                      onChange={(event) =>
                        updateVerification.mutate({
                          id: taxDocument.id,
                          status: event.target.value as TaxVerificationStatus,
                        })
                      }
                      className={clsx(
                        'mt-1 rounded-lg border-0 py-1 pl-2 pr-7 text-xs font-medium',
                        taxDocument.verification_status === 'valid'
                          ? 'bg-positive-100 text-positive-700 dark:bg-positive-700/25 dark:text-positive-100'
                          : taxDocument.verification_status === 'to_check'
                            ? 'bg-caution-100 text-caution-700 dark:bg-caution-700/25 dark:text-caution-100'
                            : 'bg-ink-100 text-ink-600 dark:bg-ink-800 dark:text-ink-400',
                      )}
                      aria-label={`Stato di verifica di ${taxDocument.document_title}`}
                    >
                      {Object.entries(verificationLabels).map(([value, label]) => (
                        <option key={value} value={value}>
                          {label}
                        </option>
                      ))}
                    </select>
                  ) : (
                    <Badge>{verificationLabels[taxDocument.verification_status]}</Badge>
                  )}
                </div>
                {can('edit') ? (
                  <button
                    type="button"
                    onClick={() => removeDocument.mutate(taxDocument.id)}
                    className="min-h-touch min-w-touch shrink-0 rounded-xl text-ink-400 hover:bg-danger-50 hover:text-danger-600 dark:hover:bg-danger-700/20"
                    aria-label={`Rimuovi ${taxDocument.document_title} dalla raccolta`}
                  >
                    <Trash2 className="h-4 w-4" aria-hidden />
                  </button>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </Card>

      <AddTaxDocumentModal
        open={addOpen}
        onClose={() => setAddOpen(false)}
        taxYearId={data.id}
        memberId={member}
        year={taxYear}
      />
      <ExportWizard
        open={wizardOpen}
        onClose={() => setWizardOpen(false)}
        taxYearId={data.id}
      />
    </div>
  )
}

function BackLink() {
  return (
    <Link
      to="/fiscale"
      className="inline-flex min-h-touch items-center gap-1.5 text-sm font-medium text-brand-600 dark:text-brand-400"
    >
      <ArrowLeft className="h-4 w-4" aria-hidden />
      Tutte le raccolte
    </Link>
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

// ------------------------------------------------------ aggiunta documento
function AddTaxDocumentModal({
  open,
  onClose,
  taxYearId,
  memberId,
  year,
}: {
  open: boolean
  onClose: () => void
  taxYearId: number
  memberId: number
  year: number
}) {
  const { notify, notifyError } = useToast()
  const queryClient = useQueryClient()

  const [mode, setMode] = useState<'existing' | 'upload'>('upload')
  const [documentId, setDocumentId] = useState('')
  const [categoryId, setCategoryId] = useState('')
  const [amount, setAmount] = useState('')
  const [documentDate, setDocumentDate] = useState('')
  const [issuer, setIssuer] = useState('')
  const [deductible, setDeductible] = useState(true)
  const [notes, setNotes] = useState('')
  const [uploadOpen, setUploadOpen] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const { data: categories } = useQuery({
    queryKey: ['tax', 'categories'],
    queryFn: () => api.tax.categories(),
    enabled: open,
  })
  const { data: documents } = useQuery({
    queryKey: ['documents', 'for-tax', memberId, year],
    queryFn: () => api.documents.search({ page_size: 100, sort: 'recent' }),
    enabled: open && mode === 'existing',
  })

  const attach = useMutation({
    mutationFn: (docId: number) =>
      api.tax.addDocument(taxYearId, {
        document_id: docId,
        category_id: Number(categoryId),
        amount: amount || null,
        document_date: documentDate || null,
        issuer: issuer || null,
        is_deductible: deductible,
        accountant_notes: notes || null,
      }),
    onSuccess: () => {
      notify('Documento aggiunto alla raccolta.')
      void queryClient.invalidateQueries({ queryKey: ['tax', 'collection'] })
      setDocumentId('')
      setAmount('')
      setDocumentDate('')
      setIssuer('')
      setNotes('')
      setError(null)
      onClose()
    },
    onError: (caught) => {
      setError(caught instanceof Error ? caught.message : 'Aggiunta non riuscita.')
      notifyError(caught)
    },
  })

  return (
    <>
      <Modal
        open={open && !uploadOpen}
        onClose={onClose}
        title="Aggiungi un documento fiscale"
        description={`Raccolta ${year}`}
        footer={
          mode === 'existing' ? (
            <>
              <Button variant="secondary" onClick={onClose}>
                Annulla
              </Button>
              <Button
                onClick={() => attach.mutate(Number(documentId))}
                loading={attach.isPending}
                disabled={!documentId || !categoryId}
              >
                Aggiungi
              </Button>
            </>
          ) : (
            <Button variant="secondary" onClick={onClose}>
              Chiudi
            </Button>
          )
        }
      >
        <div className="space-y-4">
          {error ? <Alert tone="error">{error}</Alert> : null}

          <div
            className="inline-flex w-full rounded-xl border border-ink-300 p-0.5 dark:border-ink-700"
            role="tablist"
          >
            {(
              [
                ['upload', 'Carica un file nuovo'],
                ['existing', 'Usa un documento in archivio'],
              ] as const
            ).map(([value, label]) => (
              <button
                key={value}
                type="button"
                role="tab"
                aria-selected={mode === value}
                onClick={() => setMode(value)}
                className={clsx(
                  'min-h-touch flex-1 rounded-lg px-3 text-sm font-medium',
                  mode === value ? 'bg-brand-600 text-white' : 'text-ink-700 dark:text-ink-300',
                )}
              >
                {label}
              </button>
            ))}
          </div>

          <Field label="Categoria fiscale" htmlFor="tax-doc-category" required>
            <Select
              id="tax-doc-category"
              value={categoryId}
              onChange={(event) => {
                setCategoryId(event.target.value)
                const chosen = categories?.find((c) => c.id === Number(event.target.value))
                if (chosen) setDeductible(chosen.is_deductible)
              }}
            >
              <option value="">Seleziona una categoria</option>
              {categories?.map((category) => (
                <option key={category.id} value={category.id}>
                  {category.code} — {category.name}
                </option>
              ))}
            </Select>
          </Field>

          {mode === 'upload' ? (
            <>
              <Alert tone="info">
                Il file verrà caricato in archivio e collegato subito a questa raccolta.
              </Alert>
              <Button
                fullWidth
                onClick={() => setUploadOpen(true)}
                disabled={!categoryId}
                icon={<Upload className="h-4 w-4" aria-hidden />}
              >
                Scegli o scatta il documento
              </Button>
            </>
          ) : (
            <>
              <Field label="Documento in archivio" htmlFor="tax-doc-existing" required>
                <Select
                  id="tax-doc-existing"
                  value={documentId}
                  onChange={(event) => setDocumentId(event.target.value)}
                >
                  <option value="">Seleziona un documento</option>
                  {documents?.items.map((document) => (
                    <option key={document.id} value={document.id}>
                      {document.title}
                      {document.document_date ? ` — ${formatDate(document.document_date)}` : ''}
                    </option>
                  ))}
                </Select>
              </Field>

              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Data documento" htmlFor="tax-doc-date">
                  <Input
                    id="tax-doc-date"
                    type="date"
                    value={documentDate}
                    onChange={(event) => setDocumentDate(event.target.value)}
                  />
                </Field>
                <Field label="Importo" htmlFor="tax-doc-amount">
                  <Input
                    id="tax-doc-amount"
                    type="number"
                    inputMode="decimal"
                    step="0.01"
                    min="0"
                    value={amount}
                    onChange={(event) => setAmount(event.target.value)}
                  />
                </Field>
              </div>

              <Field label="Fornitore / ente" htmlFor="tax-doc-issuer">
                <Input
                  id="tax-doc-issuer"
                  value={issuer}
                  onChange={(event) => setIssuer(event.target.value)}
                  placeholder="Farmacia, scuola, assicurazione…"
                />
              </Field>

              <label className="flex min-h-touch items-center gap-2.5">
                <input
                  type="checkbox"
                  checked={deductible}
                  onChange={(event) => setDeductible(event.target.checked)}
                  className="h-4.5 w-4.5 rounded border-ink-300 text-brand-600"
                />
                <span className="text-sm text-ink-800 dark:text-ink-200">
                  Detraibile o deducibile
                </span>
              </label>

              <Field label="Note per il commercialista" htmlFor="tax-doc-notes">
                <Textarea
                  id="tax-doc-notes"
                  value={notes}
                  onChange={(event) => setNotes(event.target.value)}
                />
              </Field>
            </>
          )}
        </div>
      </Modal>

      <DocumentUploadModal
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
        defaultMemberId={memberId}
        onUploaded={(uploadedId) => {
          setUploadOpen(false)
          attach.mutate(uploadedId)
        }}
      />
    </>
  )
}

// ------------------------------------------------------------------ wizard
function ExportWizard({
  open,
  onClose,
  taxYearId,
}: {
  open: boolean
  onClose: () => void
  taxYearId: number
}) {
  const { notify, notifyError } = useToast()
  const queryClient = useQueryClient()
  const [step, setStep] = useState(1)

  const preview = useQuery({
    queryKey: ['tax', 'export-preview', taxYearId],
    queryFn: () => api.tax.exportPreview(taxYearId),
    enabled: open,
  })

  const generate = useMutation({
    mutationFn: () => api.tax.createExport(taxYearId),
    onSuccess: () => {
      notify('Pacchetto generato.')
      void queryClient.invalidateQueries({ queryKey: ['tax'] })
      setStep(3)
    },
    onError: notifyError,
  })

  const close = () => {
    setStep(1)
    generate.reset()
    onClose()
  }

  return (
    <Modal
      open={open}
      onClose={close}
      title="Prepara per il commercialista"
      description={`Passo ${step} di 3`}
      size="lg"
      footer={
        step === 1 ? (
          <>
            <Button variant="secondary" onClick={close}>
              Annulla
            </Button>
            <Button
              onClick={() => setStep(2)}
              disabled={!preview.data || preview.data.included_count === 0}
              icon={<ArrowRight className="h-4 w-4" aria-hidden />}
            >
              Continua
            </Button>
          </>
        ) : step === 2 ? (
          <>
            <Button variant="secondary" onClick={() => setStep(1)}>
              Indietro
            </Button>
            <Button
              onClick={() => generate.mutate()}
              loading={generate.isPending}
              icon={<Package className="h-4 w-4" aria-hidden />}
            >
              Genera il pacchetto
            </Button>
          </>
        ) : (
          <Button onClick={close}>Chiudi</Button>
        )
      }
    >
      {preview.isLoading ? (
        <SkeletonList rows={3} />
      ) : preview.error ? (
        <Alert tone="error">{(preview.error as Error).message}</Alert>
      ) : preview.data ? (
        <div className="space-y-4">
          {/* --------------------------------------------------- passo 1 */}
          {step === 1 ? (
            <>
              <p className="text-sm text-ink-700 dark:text-ink-300">
                Raccolta di <strong>{preview.data.member_name}</strong> per l’anno d’imposta{' '}
                <strong>{preview.data.year}</strong>.
              </p>

              <div className="grid grid-cols-3 gap-3">
                <Summary label="Inclusi" value={String(preview.data.included_count)} />
                <Summary label="Esclusi" value={String(preview.data.excluded_count)} />
                <Summary label="Totale" value={formatCurrency(preview.data.total_amount)} />
              </div>

              {preview.data.included_count === 0 ? (
                <Alert tone="warning">
                  Nessun documento è esportabile: tutti risultano esclusi o duplicati.
                </Alert>
              ) : null}

              <div>
                <p className="label">Totali per categoria</p>
                <ul className="divide-y divide-ink-200 rounded-xl border border-ink-200 dark:divide-ink-800 dark:border-ink-800">
                  {Object.entries(preview.data.totals_by_category).map(([name, total]) => (
                    <li key={name} className="flex justify-between px-3 py-2 text-sm">
                      <span className="text-ink-700 dark:text-ink-300">{name}</span>
                      <span className="font-semibold text-ink-900 dark:text-ink-100">
                        {formatCurrency(total)}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>

              {preview.data.excluded.length > 0 ? (
                <details className="rounded-xl border border-ink-200 p-3 dark:border-ink-800">
                  <summary className="cursor-pointer text-sm font-medium text-ink-800 dark:text-ink-200">
                    {preview.data.excluded.length} documenti esclusi dal pacchetto
                  </summary>
                  <ul className="mt-2 space-y-1">
                    {preview.data.excluded.map((row) => (
                      <li key={row.tax_document_id} className="text-xs text-ink-600 dark:text-ink-400">
                        {row.title} — {verificationLabels[row.verification_status]}
                      </li>
                    ))}
                  </ul>
                </details>
              ) : null}
            </>
          ) : null}

          {/* --------------------------------------------------- passo 2 */}
          {step === 2 ? (
            <>
              <Alert tone="info" title="Cosa contiene il pacchetto">
                Una cartella per ogni categoria fiscale, il riepilogo leggibile{' '}
                <code>00_README_Riepilogo.txt</code> e il file{' '}
                <code>manifest_documenti.csv</code> con l’hash SHA-256 di ogni documento.
                Gli originali in archivio non vengono modificati.
              </Alert>

              <TableWrapper>
                <table className="w-full min-w-[560px] text-sm">
                  <thead>
                    <tr className="border-b border-ink-200 text-left text-xs uppercase tracking-wide text-ink-500 dark:border-ink-800 dark:text-ink-400">
                      <th className="px-3 py-2 font-semibold">Cartella</th>
                      <th className="px-3 py-2 font-semibold">Documento</th>
                      <th className="px-3 py-2 font-semibold">Data</th>
                      <th className="px-3 py-2 text-right font-semibold">Importo</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-ink-200 dark:divide-ink-800">
                    {preview.data.included.map((row) => (
                      <tr key={row.tax_document_id}>
                        <td className="px-3 py-2 font-mono text-xs text-ink-500">
                          {row.category_code}
                        </td>
                        <td className="px-3 py-2 text-ink-900 dark:text-ink-100">{row.title}</td>
                        <td className="px-3 py-2 text-ink-700 dark:text-ink-300">
                          {formatDate(row.document_date)}
                        </td>
                        <td className="px-3 py-2 text-right text-ink-900 dark:text-ink-100">
                          {formatCurrency(row.amount)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableWrapper>
            </>
          ) : null}

          {/* --------------------------------------------------- passo 3 */}
          {step === 3 && generate.data ? (
            <div className="space-y-4 text-center">
              <CheckCircle2
                className="mx-auto h-12 w-12 text-positive-600 dark:text-positive-400"
                aria-hidden
              />
              <div>
                <p className="text-base font-semibold text-ink-900 dark:text-ink-50">
                  Pacchetto pronto
                </p>
                <p className="mt-1 text-sm text-ink-600 dark:text-ink-400">
                  {plural(generate.data.document_count, 'documento', 'documenti')}
                  {generate.data.excluded_count > 0
                    ? `, ${generate.data.excluded_count} esclusi`
                    : ''}
                  {generate.data.size_bytes
                    ? ` · ${formatBytes(generate.data.size_bytes)}`
                    : ''}
                </p>
              </div>

              <Button
                fullWidth
                onClick={() =>
                  api.tax
                    .downloadExport(
                      generate.data!.uid,
                      generate.data!.filename ?? 'export.zip',
                    )
                    .catch(notifyError)
                }
                icon={<Download className="h-4 w-4" aria-hidden />}
              >
                Scarica {generate.data.filename}
              </Button>

              {generate.data.sha256 ? (
                <p className="break-all rounded-lg bg-ink-100 p-2 font-mono text-[11px] text-ink-600 dark:bg-ink-800 dark:text-ink-400">
                  SHA-256: {generate.data.sha256}
                </p>
              ) : null}

              <p className="text-xs text-ink-500 dark:text-ink-400">
                L’hash permette al commercialista di verificare che il pacchetto ricevuto sia
                integro. Il file resta disponibile per{' '}
                {generate.data.expires_at ? formatDate(generate.data.expires_at) : 'alcuni giorni'}.
              </p>
            </div>
          ) : null}
        </div>
      ) : null}
    </Modal>
  )
}
