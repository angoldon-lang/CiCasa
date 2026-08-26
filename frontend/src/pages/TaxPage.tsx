/** Modulo fiscale: raccolte per familiare e anno, con storico export. */

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { clsx } from 'clsx'
import { Archive, Download, FileCheck2, Plus, Wallet } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'

import {
  Alert, Badge, Button, Card, CardHeader, EmptyState, Field, Modal, Select, SkeletonList,
} from '@/components/ui'
import { useAuth } from '@/hooks/useAuth'
import { useToast } from '@/hooks/useToast'
import { api } from '@/lib/api'
import {
  formatBytes, formatCurrency, formatDateTime, plural, taxStatusLabels,
} from '@/lib/format'

export default function TaxPage() {
  const { can } = useAuth()
  const { notifyError } = useToast()
  const [createOpen, setCreateOpen] = useState(false)

  const years = useQuery({ queryKey: ['tax', 'years'], queryFn: () => api.tax.years() })
  const exports = useQuery({ queryKey: ['tax', 'exports'], queryFn: () => api.tax.exports() })

  // Le raccolte si raggruppano per anno, dal piu' recente.
  const grouped = (years.data ?? []).reduce<Record<number, typeof years.data>>((acc, year) => {
    acc[year.year] = [...(acc[year.year] ?? []), year]
    return acc
  }, {})
  const sortedYears = Object.keys(grouped)
    .map(Number)
    .sort((a, b) => b - a)

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-ink-900 dark:text-ink-50">Fiscale</h1>
          <p className="mt-0.5 text-sm text-ink-600 dark:text-ink-400">
            Raccolta documenti per la dichiarazione dei redditi, separata per familiare e anno
          </p>
        </div>
        {can('edit') ? (
          <Button
            onClick={() => setCreateOpen(true)}
            icon={<Plus className="h-4 w-4" aria-hidden />}
          >
            Apri raccolta
          </Button>
        ) : null}
      </header>

      {years.error ? <Alert tone="error">{(years.error as Error).message}</Alert> : null}

      {years.isLoading ? (
        <SkeletonList rows={3} />
      ) : sortedYears.length === 0 ? (
        <Card>
          <EmptyState
            icon={<Wallet className="h-6 w-6" aria-hidden />}
            title="Nessuna raccolta fiscale aperta"
            description="Apri la raccolta di un anno per iniziare a mettere da parte spese mediche, CU, interessi del mutuo e ricevute."
            action={
              can('edit') ? (
                <Button onClick={() => setCreateOpen(true)}>Apri la prima raccolta</Button>
              ) : undefined
            }
          />
        </Card>
      ) : (
        sortedYears.map((year) => (
          <Card key={year}>
            <CardHeader
              title={`Anno d’imposta ${year}`}
              description={plural(grouped[year]?.length ?? 0, 'raccolta', 'raccolte')}
            />
            <ul className="divide-y divide-ink-200 dark:divide-ink-800">
              {grouped[year]?.map((collection) => (
                <li key={collection.id}>
                  <Link
                    to={`/fiscale/${collection.member_id}/${collection.year}`}
                    className="flex min-h-touch items-center gap-3 px-4 py-3 hover:bg-ink-50 dark:hover:bg-ink-800/60"
                  >
                    <FileCheck2 className="h-4.5 w-4.5 shrink-0 text-ink-400" aria-hidden />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-semibold text-ink-900 dark:text-ink-100">
                        {collection.member_name}
                      </p>
                      <p className="mt-0.5 text-xs text-ink-500 dark:text-ink-400">
                        {collection.document_count} documenti
                        {collection.to_verify_count > 0
                          ? ` · ${collection.to_verify_count} da verificare`
                          : ''}
                      </p>
                    </div>
                    <div className="shrink-0 text-right">
                      <p className="text-sm font-semibold text-ink-900 dark:text-ink-100">
                        {formatCurrency(collection.total_amount)}
                      </p>
                      <span
                        className={clsx(
                          'chip mt-1',
                          collection.status === 'submitted' || collection.status === 'archived'
                            ? 'bg-positive-100 text-positive-700 dark:bg-positive-700/25 dark:text-positive-100'
                            : collection.status === 'ready'
                              ? 'bg-brand-100 text-brand-700 dark:bg-brand-700/25 dark:text-brand-100'
                              : 'bg-caution-100 text-caution-700 dark:bg-caution-700/25 dark:text-caution-100',
                        )}
                      >
                        {taxStatusLabels[collection.status]}
                      </span>
                    </div>
                  </Link>
                </li>
              ))}
            </ul>
          </Card>
        ))
      )}

      {/* ---------------------------------------------------- storico export */}
      <Card>
        <CardHeader
          title="Export per il commercialista"
          description="Pacchetti generati, con hash di verifica dell’integrità"
        />
        {exports.isLoading ? (
          <SkeletonList rows={2} />
        ) : !exports.data || exports.data.length === 0 ? (
          <EmptyState
            icon={<Archive className="h-6 w-6" aria-hidden />}
            title="Nessun export generato"
            description="Dalla scheda di una raccolta puoi creare lo ZIP ordinato da consegnare al commercialista."
          />
        ) : (
          <ul className="divide-y divide-ink-200 dark:divide-ink-800">
            {exports.data.map((job) => (
              <li key={job.uid} className="flex items-start gap-3 px-4 py-3">
                <Archive className="mt-0.5 h-4.5 w-4.5 shrink-0 text-ink-400" aria-hidden />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-ink-900 dark:text-ink-100">
                    {job.filename ?? `Export ${job.year}`}
                  </p>
                  <p className="mt-0.5 text-xs text-ink-500 dark:text-ink-400">
                    {job.member_name} · {plural(job.document_count, 'documento', 'documenti')}
                    {job.size_bytes ? ` · ${formatBytes(job.size_bytes)}` : ''}
                    {job.completed_at ? ` · ${formatDateTime(job.completed_at)}` : ''}
                  </p>
                  {job.sha256 ? (
                    <p className="mt-1 truncate font-mono text-[11px] text-ink-400">
                      SHA-256 {job.sha256.slice(0, 24)}…
                    </p>
                  ) : null}
                </div>
                {job.status === 'completed' ? (
                  <Button
                    variant="secondary"
                    onClick={() =>
                      api.tax
                        .downloadExport(job.uid, job.filename ?? 'export.zip')
                        .catch(notifyError)
                    }
                    icon={<Download className="h-4 w-4" aria-hidden />}
                  >
                    <span className="hidden sm:inline">Scarica</span>
                  </Button>
                ) : (
                  <Badge>{job.status === 'expired' ? 'Scaduto' : job.status}</Badge>
                )}
              </li>
            ))}
          </ul>
        )}
      </Card>

      <CreateCollectionModal open={createOpen} onClose={() => setCreateOpen(false)} />
    </div>
  )
}

function CreateCollectionModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { notify, notifyError } = useToast()
  const queryClient = useQueryClient()
  const currentYear = new Date().getFullYear()

  const [memberId, setMemberId] = useState('')
  const [year, setYear] = useState(String(currentYear))
  const [error, setError] = useState<string | null>(null)

  const { data: members } = useQuery({
    queryKey: ['family'],
    queryFn: () => api.family.list(),
    enabled: open,
  })

  const create = useMutation({
    mutationFn: () => api.tax.createYear(Number(memberId), Number(year)),
    onSuccess: () => {
      notify('Raccolta fiscale aperta.')
      void queryClient.invalidateQueries({ queryKey: ['tax'] })
      void queryClient.invalidateQueries({ queryKey: ['deadlines'] })
      setError(null)
      onClose()
    },
    onError: (caught) => {
      setError(caught instanceof Error ? caught.message : 'Apertura non riuscita.')
      notifyError(caught)
    },
  })

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Apri una raccolta fiscale"
      description="Un contenitore per anno e familiare, con le categorie standard già pronte."
      size="sm"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Annulla
          </Button>
          <Button onClick={() => create.mutate()} loading={create.isPending} disabled={!memberId}>
            Apri
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <Alert tone="error">{error}</Alert> : null}

        <Field label="Familiare" htmlFor="tax-member" required>
          <Select
            id="tax-member"
            value={memberId}
            onChange={(event) => setMemberId(event.target.value)}
          >
            <option value="">Seleziona un familiare</option>
            {members?.map((member) => (
              <option key={member.id} value={member.id}>
                {member.display_name}
              </option>
            ))}
          </Select>
        </Field>

        <Field label="Anno d’imposta" htmlFor="tax-year" required>
          <Select id="tax-year" value={year} onChange={(event) => setYear(event.target.value)}>
            {Array.from({ length: 8 }, (_, index) => currentYear + 1 - index).map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </Select>
        </Field>

        {!members?.length ? (
          <Alert tone="warning">
            Nessun familiare registrato. Aggiungine uno dalla sezione Famiglia prima di aprire
            una raccolta.
          </Alert>
        ) : null}
      </div>
    </Modal>
  )
}
