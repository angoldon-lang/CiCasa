/** DMS: ricerca globale, filtri, albero categorie e anteprima. */

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { clsx } from 'clsx'
import {
  ChevronDown, ChevronRight, Download, FileText, Filter, Folder, Image as ImageIcon,
  Lock, Search, Trash2, Upload, X,
} from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'

import { DocumentUploadModal } from '@/components/DocumentUploadModal'
import {
  Alert, Badge, Button, Card, ConfirmDialog, EmptyState, Field, Input, Modal, Select,
  SkeletonList,
} from '@/components/ui'
import { useAuth } from '@/hooks/useAuth'
import { useToast } from '@/hooks/useToast'
import { api } from '@/lib/api'
import { dataClassLabels, formatBytes, formatCurrency, formatDate } from '@/lib/format'
import type { CategoryNode, CiDocument } from '@/types'

export default function DocumentsPage() {
  const { can } = useAuth()
  const { notify, notifyError } = useToast()
  const queryClient = useQueryClient()
  const [searchParams, setSearchParams] = useSearchParams()

  const [query, setQuery] = useState('')
  const [debouncedQuery, setDebouncedQuery] = useState('')
  const [categoryId, setCategoryId] = useState<number | null>(null)
  const [propertyId, setPropertyId] = useState('')
  const [memberId, setMemberId] = useState('')
  const [fiscalYear, setFiscalYear] = useState('')
  const [selectedTags, setSelectedTags] = useState<string[]>([])
  const [sort, setSort] = useState('recent')
  const [page, setPage] = useState(1)
  const [filtersOpen, setFiltersOpen] = useState(false)
  const [uploadOpen, setUploadOpen] = useState(false)
  const [detail, setDetail] = useState<CiDocument | null>(null)
  const [toDelete, setToDelete] = useState<CiDocument | null>(null)

  // La ricerca parte dopo una breve pausa: evita una richiesta per ogni tasto.
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedQuery(query)
      setPage(1)
    }, 300)
    return () => window.clearTimeout(timer)
  }, [query])

  // Apertura diretta di un documento da un link della Home.
  const openId = searchParams.get('apri')
  useEffect(() => {
    if (!openId) return
    void api.documents
      .read(Number(openId))
      .then(setDetail)
      .catch(() => notify('Documento non trovato o non accessibile.', 'error'))
      .finally(() => {
        searchParams.delete('apri')
        setSearchParams(searchParams, { replace: true })
      })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [openId])

  useEffect(() => {
    if (searchParams.get('azione') === 'carica' && can('upload')) {
      setUploadOpen(true)
      searchParams.delete('azione')
      setSearchParams(searchParams, { replace: true })
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams])

  const { data: tree } = useQuery({
    queryKey: ['categories', 'tree'],
    queryFn: () => api.categories.tree(),
  })
  const { data: properties } = useQuery({
    queryKey: ['properties'],
    queryFn: () => api.properties.list(),
  })
  const { data: members } = useQuery({ queryKey: ['family'], queryFn: () => api.family.list() })
  const { data: tags } = useQuery({ queryKey: ['tags'], queryFn: () => api.tags.list() })

  const filters = useMemo(
    () => ({
      q: debouncedQuery || undefined,
      category_id: categoryId ?? undefined,
      property_id: propertyId ? Number(propertyId) : undefined,
      owner_member_id: memberId ? Number(memberId) : undefined,
      fiscal_year: fiscalYear ? Number(fiscalYear) : undefined,
      tags: selectedTags.length ? selectedTags : undefined,
      sort,
      page,
      page_size: 25,
    }),
    [debouncedQuery, categoryId, propertyId, memberId, fiscalYear, selectedTags, sort, page],
  )

  const { data, isLoading, error } = useQuery({
    queryKey: ['documents', filters],
    queryFn: () => api.documents.search(filters),
  })

  const remove = useMutation({
    mutationFn: (document: CiDocument) => api.documents.remove(document.id),
    onSuccess: () => {
      notify('Documento archiviato.')
      setToDelete(null)
      setDetail(null)
      void queryClient.invalidateQueries({ queryKey: ['documents'] })
    },
    onError: notifyError,
  })

  const activeFilters =
    (categoryId ? 1 : 0) +
    (propertyId ? 1 : 0) +
    (memberId ? 1 : 0) +
    (fiscalYear ? 1 : 0) +
    selectedTags.length

  const resetFilters = () => {
    setCategoryId(null)
    setPropertyId('')
    setMemberId('')
    setFiscalYear('')
    setSelectedTags([])
    setPage(1)
  }

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-ink-900 dark:text-ink-50">Documenti</h1>
          <p className="mt-0.5 text-sm text-ink-600 dark:text-ink-400">
            {data ? `${data.total} documenti in archivio` : 'Archivio di famiglia'}
          </p>
        </div>
        {can('upload') ? (
          <Button
            onClick={() => setUploadOpen(true)}
            icon={<Upload className="h-4 w-4" aria-hidden />}
          >
            Carica
          </Button>
        ) : null}
      </header>

      {/* ------------------------------------------------------- ricerca */}
      <div className="flex gap-2">
        <div className="relative flex-1">
          <Search
            className="pointer-events-none absolute left-3 top-1/2 h-4.5 w-4.5 -translate-y-1/2 text-ink-400"
            aria-hidden
          />
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Cerca per nome, emittente, contenuto…"
            className="input pl-10"
            aria-label="Cerca nei documenti"
          />
        </div>
        <Button
          variant={activeFilters > 0 ? 'primary' : 'secondary'}
          onClick={() => setFiltersOpen(true)}
          icon={<Filter className="h-4 w-4" aria-hidden />}
          aria-label={`Filtri${activeFilters ? `, ${activeFilters} attivi` : ''}`}
        >
          <span className="hidden sm:inline">Filtri</span>
          {activeFilters > 0 ? (
            <span className="rounded-full bg-white/25 px-1.5 text-xs font-bold">
              {activeFilters}
            </span>
          ) : null}
        </Button>
      </div>

      {activeFilters > 0 ? (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-medium text-ink-500 dark:text-ink-400">Filtri attivi:</span>
          {selectedTags.map((tag) => (
            <FilterChip key={tag} label={tag} onRemove={() => setSelectedTags((c) => c.filter((t) => t !== tag))} />
          ))}
          {categoryId ? (
            <FilterChip
              label={findCategoryName(tree ?? [], categoryId) ?? 'Categoria'}
              onRemove={() => setCategoryId(null)}
            />
          ) : null}
          {propertyId ? (
            <FilterChip
              label={properties?.find((p) => p.id === Number(propertyId))?.name ?? 'Casa'}
              onRemove={() => setPropertyId('')}
            />
          ) : null}
          {memberId ? (
            <FilterChip
              label={members?.find((m) => m.id === Number(memberId))?.display_name ?? 'Familiare'}
              onRemove={() => setMemberId('')}
            />
          ) : null}
          {fiscalYear ? (
            <FilterChip label={`Anno ${fiscalYear}`} onRemove={() => setFiscalYear('')} />
          ) : null}
          <button
            type="button"
            onClick={resetFilters}
            className="text-xs font-semibold text-brand-600 hover:underline dark:text-brand-400"
          >
            Azzera
          </button>
        </div>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-[240px_1fr]">
        {/* --------------------------------------------------- categorie */}
        <aside className="hidden lg:block">
          <Card className="p-2">
            <p className="px-2 py-1.5 text-xs font-semibold uppercase tracking-wide text-ink-500 dark:text-ink-400">
              Categorie
            </p>
            <button
              type="button"
              onClick={() => setCategoryId(null)}
              className={clsx(
                'flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-sm',
                categoryId === null
                  ? 'bg-brand-50 font-semibold text-brand-700 dark:bg-brand-900/40 dark:text-brand-200'
                  : 'text-ink-700 hover:bg-ink-100 dark:text-ink-300 dark:hover:bg-ink-800',
              )}
            >
              <Folder className="h-4 w-4 shrink-0" aria-hidden />
              Tutti i documenti
            </button>
            {tree?.map((node) => (
              <CategoryTreeNode
                key={node.id}
                node={node}
                selectedId={categoryId}
                onSelect={(id) => {
                  setCategoryId(id)
                  setPage(1)
                }}
              />
            ))}
          </Card>
        </aside>

        {/* ---------------------------------------------------- risultati */}
        <div className="min-w-0">
          {error ? <Alert tone="error">{(error as Error).message}</Alert> : null}

          {isLoading ? (
            <SkeletonList rows={5} />
          ) : !data || data.items.length === 0 ? (
            <Card>
              <EmptyState
                icon={<FileText className="h-6 w-6" aria-hidden />}
                title={
                  debouncedQuery || activeFilters
                    ? 'Nessun documento corrisponde ai criteri'
                    : 'Archivio ancora vuoto'
                }
                description={
                  debouncedQuery || activeFilters
                    ? 'Prova ad allargare la ricerca o ad azzerare i filtri.'
                    : 'Carica la prima bolletta, fattura o ricevuta: la ritroverai sempre da qui.'
                }
                action={
                  debouncedQuery || activeFilters ? (
                    <Button variant="secondary" onClick={resetFilters}>
                      Azzera i filtri
                    </Button>
                  ) : can('upload') ? (
                    <Button onClick={() => setUploadOpen(true)}>Carica documento</Button>
                  ) : undefined
                }
              />
            </Card>
          ) : (
            <>
              <div className="mb-3 flex items-center justify-between gap-3">
                <p className="text-sm text-ink-600 dark:text-ink-400">
                  {data.total} risultati
                </p>
                <Select
                  value={sort}
                  onChange={(event) => setSort(event.target.value)}
                  className="w-auto"
                  aria-label="Ordinamento"
                >
                  <option value="recent">Più recenti</option>
                  <option value="date">Data documento</option>
                  <option value="title">Titolo</option>
                  <option value="size">Dimensione</option>
                </Select>
              </div>

              <ul className="space-y-2">
                {data.items.map((document) => (
                  <li key={document.id}>
                    <DocumentCard document={document} onOpen={() => setDetail(document)} />
                  </li>
                ))}
              </ul>

              {data.pages > 1 ? (
                <nav
                  className="mt-4 flex items-center justify-between gap-3"
                  aria-label="Paginazione"
                >
                  <Button
                    variant="secondary"
                    disabled={page <= 1}
                    onClick={() => setPage((current) => current - 1)}
                  >
                    Precedente
                  </Button>
                  <span className="text-sm text-ink-600 dark:text-ink-400">
                    Pagina {data.page} di {data.pages}
                  </span>
                  <Button
                    variant="secondary"
                    disabled={page >= data.pages}
                    onClick={() => setPage((current) => current + 1)}
                  >
                    Successiva
                  </Button>
                </nav>
              ) : null}
            </>
          )}
        </div>
      </div>

      {/* ------------------------------------------------------- modali */}
      <Modal
        open={filtersOpen}
        onClose={() => setFiltersOpen(false)}
        title="Filtri di ricerca"
        footer={
          <>
            <Button variant="secondary" onClick={resetFilters}>
              Azzera
            </Button>
            <Button onClick={() => setFiltersOpen(false)}>Applica</Button>
          </>
        }
      >
        <div className="space-y-4">
          <Field label="Categoria" htmlFor="filter-category">
            <Select
              id="filter-category"
              value={categoryId ?? ''}
              onChange={(event) =>
                setCategoryId(event.target.value ? Number(event.target.value) : null)
              }
            >
              <option value="">Tutte le categorie</option>
              {flattenTree(tree ?? []).map((option) => (
                <option key={option.id} value={option.id}>
                  {option.label}
                </option>
              ))}
            </Select>
          </Field>

          <Field label="Casa" htmlFor="filter-property">
            <Select
              id="filter-property"
              value={propertyId}
              onChange={(event) => setPropertyId(event.target.value)}
            >
              <option value="">Tutte le case</option>
              {properties?.map((property) => (
                <option key={property.id} value={property.id}>
                  {property.name}
                </option>
              ))}
            </Select>
          </Field>

          <Field label="Familiare" htmlFor="filter-member">
            <Select
              id="filter-member"
              value={memberId}
              onChange={(event) => setMemberId(event.target.value)}
            >
              <option value="">Tutti i familiari</option>
              {members?.map((member) => (
                <option key={member.id} value={member.id}>
                  {member.display_name}
                </option>
              ))}
            </Select>
          </Field>

          <Field label="Anno" htmlFor="filter-year">
            <Input
              id="filter-year"
              type="number"
              min="1990"
              max="2200"
              value={fiscalYear}
              onChange={(event) => setFiscalYear(event.target.value)}
              placeholder="Es. 2026"
            />
          </Field>

          {tags && tags.length > 0 ? (
            <fieldset>
              <legend className="label">Tag</legend>
              <div className="flex flex-wrap gap-2">
                {tags.map((tag) => {
                  const active = selectedTags.includes(tag.name)
                  return (
                    <button
                      key={tag.id}
                      type="button"
                      aria-pressed={active}
                      onClick={() =>
                        setSelectedTags((current) =>
                          active
                            ? current.filter((name) => name !== tag.name)
                            : [...current, tag.name],
                        )
                      }
                      className={clsx(
                        'min-h-touch rounded-xl px-3 text-sm font-medium',
                        active
                          ? 'bg-brand-600 text-white'
                          : 'border border-ink-300 text-ink-700 dark:border-ink-700 dark:text-ink-300',
                      )}
                    >
                      {tag.name}
                    </button>
                  )
                })}
              </div>
            </fieldset>
          ) : null}
        </div>
      </Modal>

      <DocumentDetailModal
        document={detail}
        onClose={() => setDetail(null)}
        onDelete={can('delete') ? () => setToDelete(detail) : undefined}
      />

      <ConfirmDialog
        open={toDelete !== null}
        title="Archiviare il documento?"
        message={`«${toDelete?.title ?? ''}» verrà spostato in archivio. Il file resta conservato e recuperabile.`}
        confirmLabel="Archivia"
        destructive
        loading={remove.isPending}
        onCancel={() => setToDelete(null)}
        onConfirm={() => toDelete && remove.mutate(toDelete)}
      />

      <DocumentUploadModal
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
        defaultCategoryId={categoryId ?? undefined}
        defaultPropertyId={propertyId ? Number(propertyId) : undefined}
      />
    </div>
  )
}

// ------------------------------------------------------------------ helper UI
function FilterChip({ label, onRemove }: { label: string; onRemove: () => void }) {
  return (
    <span className="chip bg-brand-100 text-brand-700 dark:bg-brand-900/40 dark:text-brand-200">
      {label}
      <button type="button" onClick={onRemove} aria-label={`Rimuovi filtro ${label}`}>
        <X className="h-3.5 w-3.5" aria-hidden />
      </button>
    </span>
  )
}

function flattenTree(nodes: CategoryNode[], depth = 0): { id: number; label: string }[] {
  return nodes.flatMap((node) => [
    { id: node.id, label: `${'  '.repeat(depth)}${depth ? '└ ' : ''}${node.name}` },
    ...flattenTree(node.children, depth + 1),
  ])
}

function findCategoryName(nodes: CategoryNode[], id: number): string | null {
  for (const node of nodes) {
    if (node.id === id) return node.name
    const found = findCategoryName(node.children, id)
    if (found) return found
  }
  return null
}

function CategoryTreeNode({
  node,
  selectedId,
  onSelect,
  depth = 0,
}: {
  node: CategoryNode
  selectedId: number | null
  onSelect: (id: number) => void
  depth?: number
}) {
  const [expanded, setExpanded] = useState(depth === 0)
  const hasChildren = node.children.length > 0

  return (
    <div>
      <div className="flex items-center" style={{ paddingLeft: `${depth * 10}px` }}>
        {hasChildren ? (
          <button
            type="button"
            onClick={() => setExpanded((value) => !value)}
            className="shrink-0 rounded p-1 text-ink-400 hover:bg-ink-100 dark:hover:bg-ink-800"
            aria-label={expanded ? `Comprimi ${node.name}` : `Espandi ${node.name}`}
            aria-expanded={expanded}
          >
            {expanded ? (
              <ChevronDown className="h-3.5 w-3.5" aria-hidden />
            ) : (
              <ChevronRight className="h-3.5 w-3.5" aria-hidden />
            )}
          </button>
        ) : (
          <span className="w-[22px]" />
        )}
        <button
          type="button"
          onClick={() => onSelect(node.id)}
          className={clsx(
            'flex min-w-0 flex-1 items-center justify-between gap-2 rounded-lg px-2 py-1.5 text-left text-sm',
            selectedId === node.id
              ? 'bg-brand-50 font-semibold text-brand-700 dark:bg-brand-900/40 dark:text-brand-200'
              : 'text-ink-700 hover:bg-ink-100 dark:text-ink-300 dark:hover:bg-ink-800',
          )}
        >
          <span className="truncate">{node.name}</span>
          {node.total_document_count > 0 ? (
            <span className="shrink-0 text-xs text-ink-400">{node.total_document_count}</span>
          ) : null}
        </button>
      </div>
      {expanded
        ? node.children.map((child) => (
            <CategoryTreeNode
              key={child.id}
              node={child}
              selectedId={selectedId}
              onSelect={onSelect}
              depth={depth + 1}
            />
          ))
        : null}
    </div>
  )
}

function DocumentCard({ document, onOpen }: { document: CiDocument; onOpen: () => void }) {
  const isImage = document.file?.mime_type.startsWith('image/')
  return (
    <button
      type="button"
      onClick={onOpen}
      className="card flex w-full items-start gap-3 p-3 text-left transition-colors hover:border-brand-300 hover:bg-brand-50/40 dark:hover:bg-ink-800/60"
    >
      {document.file?.has_preview ? (
        <img
          src={api.documents.previewUrl(document.id)}
          alt=""
          loading="lazy"
          className="h-14 w-14 shrink-0 rounded-lg border border-ink-200 object-cover dark:border-ink-700"
        />
      ) : (
        <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-lg bg-ink-100 text-ink-500 dark:bg-ink-800 dark:text-ink-400">
          {isImage ? (
            <ImageIcon className="h-5 w-5" aria-hidden />
          ) : (
            <FileText className="h-5 w-5" aria-hidden />
          )}
        </span>
      )}

      <span className="min-w-0 flex-1">
        <span className="flex items-start gap-2">
          <span className="min-w-0 flex-1 truncate text-sm font-semibold text-ink-900 dark:text-ink-100">
            {document.title}
          </span>
          {document.file?.is_encrypted ? (
            <Lock
              className="mt-0.5 h-3.5 w-3.5 shrink-0 text-ink-400"
              aria-label="Cifrato su disco"
            />
          ) : null}
        </span>

        <span className="mt-0.5 block truncate text-xs text-ink-500 dark:text-ink-400">
          {[
            document.category_path?.split('/').slice(-2).join(' / '),
            document.property_name,
            document.owner_member_name,
            formatDate(document.document_date ?? document.created_at),
            document.amount ? formatCurrency(document.amount) : null,
          ]
            .filter(Boolean)
            .join(' · ')}
        </span>

        {document.tags.length > 0 || document.is_duplicate ? (
          <span className="mt-1.5 flex flex-wrap gap-1">
            {document.is_duplicate ? (
              <Badge className="bg-caution-100 text-caution-700 dark:bg-caution-700/25 dark:text-caution-100">
                Possibile duplicato
              </Badge>
            ) : null}
            {document.tags.slice(0, 3).map((tag) => (
              <Badge key={tag.id}>{tag.name}</Badge>
            ))}
          </span>
        ) : null}
      </span>
    </button>
  )
}

function DocumentDetailModal({
  document,
  onClose,
  onDelete,
}: {
  document: CiDocument | null
  onClose: () => void
  onDelete?: () => void
}) {
  const { notifyError } = useToast()
  if (!document) return null

  const handleDownload = async () => {
    try {
      await api.documents.download(document.id, document.file?.original_filename ?? 'documento')
    } catch (error) {
      notifyError(error)
    }
  }

  return (
    <Modal
      open
      onClose={onClose}
      title={document.title}
      description={document.category_path ?? undefined}
      size="lg"
      footer={
        <>
          {onDelete ? (
            <Button
              variant="ghost"
              onClick={onDelete}
              icon={<Trash2 className="h-4 w-4" aria-hidden />}
            >
              Archivia
            </Button>
          ) : null}
          <Button
            onClick={handleDownload}
            icon={<Download className="h-4 w-4" aria-hidden />}
          >
            Scarica
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {document.file?.has_preview ? (
          <img
            src={api.documents.previewUrl(document.id)}
            alt={`Anteprima di ${document.title}`}
            className="mx-auto max-h-80 rounded-xl border border-ink-200 object-contain dark:border-ink-700"
          />
        ) : null}

        <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
          <Detail label="Data documento" value={formatDate(document.document_date)} />
          <Detail label="Importo" value={document.amount ? formatCurrency(document.amount) : '—'} />
          <Detail label="Emittente" value={document.issuer ?? '—'} />
          <Detail label="Anno fiscale" value={document.fiscal_year?.toString() ?? '—'} />
          <Detail label="Casa" value={document.property_name ?? '—'} />
          <Detail label="Intestato a" value={document.owner_member_name ?? '—'} />
          <Detail label="Riservatezza" value={dataClassLabels[document.data_class]} />
          <Detail label="Versione" value={`v${document.version}`} />
          <Detail label="Caricato il" value={formatDate(document.created_at)} />
          <Detail
            label="File"
            value={
              document.file
                ? `${document.file.original_filename} · ${formatBytes(document.file.size_bytes)}`
                : '—'
            }
          />
        </dl>

        {document.description ? (
          <div>
            <p className="label">Note</p>
            <p className="text-sm text-ink-700 dark:text-ink-300">{document.description}</p>
          </div>
        ) : null}

        {document.tags.length > 0 ? (
          <div className="flex flex-wrap gap-1.5">
            {document.tags.map((tag) => (
              <Badge key={tag.id}>{tag.name}</Badge>
            ))}
          </div>
        ) : null}

        {document.file?.is_encrypted ? (
          <Alert tone="info">
            Questo documento è cifrato sul disco con AES-256-GCM. Solo l’applicazione, con la
            chiave master configurata, può rileggerlo.
          </Alert>
        ) : null}
      </div>
    </Modal>
  )
}

function Detail({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs font-medium text-ink-500 dark:text-ink-400">{label}</dt>
      <dd className="truncate text-ink-900 dark:text-ink-100">{value}</dd>
    </div>
  )
}
