/**
 * Caricamento documenti: PDF da desktop, foto dalla fotocamera dell'iPhone.
 *
 * Il flusso e' volutamente corto (file + casa + categoria + data + importo):
 * l'obiettivo del PRD e' archiviare una bolletta in meno di trenta secondi.
 */

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { clsx } from 'clsx'
import { Camera, FileUp, Image as ImageIcon, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'

import { Alert, Button, Field, Input, Modal, Select, Textarea } from '@/components/ui'
import { useToast } from '@/hooks/useToast'
import { api } from '@/lib/api'
import { dataClassLabels, formatBytes } from '@/lib/format'
import type { CategoryNode, DataClass } from '@/types'

const ACCEPTED = 'application/pdf,image/*'

/** Appiattisce l'albero per la tendina, mantenendo l'indentazione visiva. */
function flattenCategories(nodes: CategoryNode[], depth = 0): { id: number; label: string }[] {
  return nodes.flatMap((node) => [
    { id: node.id, label: `${'  '.repeat(depth)}${depth > 0 ? '└ ' : ''}${node.name}` },
    ...flattenCategories(node.children, depth + 1),
  ])
}

export function DocumentUploadModal({
  open,
  onClose,
  captureFromCamera = false,
  defaultPropertyId,
  defaultCategoryId,
  defaultMemberId,
  onUploaded,
}: {
  open: boolean
  onClose: () => void
  captureFromCamera?: boolean
  defaultPropertyId?: number
  defaultCategoryId?: number
  defaultMemberId?: number
  onUploaded?: (documentId: number) => void
}) {
  const { notify, notifyError } = useToast()
  const queryClient = useQueryClient()
  const fileInputRef = useRef<HTMLInputElement>(null)
  const cameraInputRef = useRef<HTMLInputElement>(null)

  const [file, setFile] = useState<File | null>(null)
  const [previewUrl, setPreviewUrl] = useState<string | null>(null)
  const [title, setTitle] = useState('')
  const [categoryId, setCategoryId] = useState(defaultCategoryId?.toString() ?? '')
  const [propertyId, setPropertyId] = useState(defaultPropertyId?.toString() ?? '')
  const [memberId, setMemberId] = useState(defaultMemberId?.toString() ?? '')
  const [documentDate, setDocumentDate] = useState('')
  const [amount, setAmount] = useState('')
  const [issuer, setIssuer] = useState('')
  const [dataClass, setDataClass] = useState<DataClass>('personal')
  const [expiresAt, setExpiresAt] = useState('')
  const [tags, setTags] = useState('')
  const [description, setDescription] = useState('')
  const [dragging, setDragging] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const { data: categories } = useQuery({
    queryKey: ['categories', 'tree'],
    queryFn: () => api.categories.tree(),
    enabled: open,
  })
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

  const categoryOptions = useMemo(
    () => (categories ? flattenCategories(categories) : []),
    [categories],
  )

  // Apre direttamente la fotocamera quando si arriva da "Scatta ricevuta".
  useEffect(() => {
    if (open && captureFromCamera && !file) {
      const timer = window.setTimeout(() => cameraInputRef.current?.click(), 150)
      return () => window.clearTimeout(timer)
    }
  }, [open, captureFromCamera, file])

  // L'anteprima locale usa un object URL, da revocare per non perdere memoria.
  useEffect(() => {
    if (!file || !file.type.startsWith('image/')) {
      setPreviewUrl(null)
      return
    }
    const url = URL.createObjectURL(file)
    setPreviewUrl(url)
    return () => URL.revokeObjectURL(url)
  }, [file])

  const reset = () => {
    setFile(null)
    setTitle('')
    setDocumentDate('')
    setAmount('')
    setIssuer('')
    setExpiresAt('')
    setTags('')
    setDescription('')
    setError(null)
  }

  const selectFile = (selected: File | null | undefined) => {
    if (!selected) return
    setFile(selected)
    setError(null)
    if (!title) {
      // Titolo suggerito dal nome del file, senza estensione.
      setTitle(selected.name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' '))
    }
  }

  const upload = useMutation({
    mutationFn: async () => {
      if (!file) throw new Error('Selezionare un file da caricare.')
      return api.documents.upload(file, {
        title: title || null,
        description: description || null,
        category_id: categoryId ? Number(categoryId) : null,
        property_id: propertyId ? Number(propertyId) : null,
        owner_member_id: memberId ? Number(memberId) : null,
        document_date: documentDate || null,
        amount: amount || null,
        issuer: issuer || null,
        data_class: dataClass,
        expires_at: expiresAt || null,
        tags: tags
          .split(',')
          .map((tag) => tag.trim())
          .filter(Boolean),
      })
    },
    onSuccess: (result) => {
      notify(
        result.warning
          ? 'Documento caricato. Attenzione: sembra un duplicato.'
          : 'Documento caricato.',
        result.warning ? 'info' : 'success',
      )
      void queryClient.invalidateQueries({ queryKey: ['documents'] })
      void queryClient.invalidateQueries({ queryKey: ['analytics'] })
      void queryClient.invalidateQueries({ queryKey: ['categories'] })
      onUploaded?.(result.document.id)
      reset()
      onClose()
    },
    onError: (caught) => {
      setError(caught instanceof Error ? caught.message : 'Caricamento non riuscito.')
      notifyError(caught)
    },
  })

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Carica un documento"
      description="PDF o foto: il file viene archiviato e indicizzato subito."
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Annulla
          </Button>
          <Button onClick={() => upload.mutate()} loading={upload.isPending} disabled={!file}>
            Salva documento
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <Alert tone="error">{error}</Alert> : null}

        {/* ------------------------------------------------ selezione file */}
        {file ? (
          <div className="flex items-center gap-3 rounded-xl border border-ink-200 bg-ink-50 p-3 dark:border-ink-800 dark:bg-ink-950">
            {previewUrl ? (
              <img
                src={previewUrl}
                alt=""
                className="h-16 w-16 shrink-0 rounded-lg object-cover"
              />
            ) : (
              <span className="flex h-16 w-16 shrink-0 items-center justify-center rounded-lg bg-brand-100 text-brand-700 dark:bg-brand-900/40 dark:text-brand-300">
                <FileUp className="h-6 w-6" aria-hidden />
              </span>
            )}
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium text-ink-900 dark:text-ink-100">
                {file.name}
              </p>
              <p className="text-xs text-ink-500 dark:text-ink-400">
                {formatBytes(file.size)} · {file.type || 'tipo sconosciuto'}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setFile(null)}
              className="min-h-touch min-w-touch shrink-0 rounded-xl text-ink-500 hover:bg-ink-200 dark:hover:bg-ink-800"
              aria-label="Rimuovi il file selezionato"
            >
              <X className="h-5 w-5" aria-hidden />
            </button>
          </div>
        ) : (
          <div
            onDragOver={(event) => {
              event.preventDefault()
              setDragging(true)
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(event) => {
              event.preventDefault()
              setDragging(false)
              selectFile(event.dataTransfer.files?.[0])
            }}
            className={clsx(
              'rounded-xl border-2 border-dashed p-5 text-center transition-colors',
              dragging
                ? 'border-brand-500 bg-brand-50 dark:bg-brand-900/20'
                : 'border-ink-300 dark:border-ink-700',
            )}
          >
            <div className="flex flex-col gap-2 sm:flex-row sm:justify-center">
              <Button
                type="button"
                variant="secondary"
                icon={<FileUp className="h-4 w-4" aria-hidden />}
                onClick={() => fileInputRef.current?.click()}
              >
                Scegli un file
              </Button>
              {/* Su iPhone questo apre direttamente la fotocamera posteriore. */}
              <Button
                type="button"
                variant="secondary"
                icon={<Camera className="h-4 w-4" aria-hidden />}
                onClick={() => cameraInputRef.current?.click()}
              >
                Scatta una foto
              </Button>
            </div>
            <p className="mt-3 text-xs text-ink-500 dark:text-ink-400">
              PDF, JPG, PNG e HEIC. Su desktop puoi trascinare il file qui.
            </p>

            <input
              ref={fileInputRef}
              type="file"
              accept={ACCEPTED}
              className="sr-only"
              onChange={(event) => selectFile(event.target.files?.[0])}
            />
            <input
              ref={cameraInputRef}
              type="file"
              accept="image/*"
              capture="environment"
              className="sr-only"
              onChange={(event) => selectFile(event.target.files?.[0])}
            />
          </div>
        )}

        {/* ----------------------------------------------------- metadati */}
        <Field label="Titolo" htmlFor="upload-title">
          <Input
            id="upload-title"
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            placeholder="Es. Bolletta luce marzo 2026"
          />
        </Field>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Casa" htmlFor="upload-property">
            <Select
              id="upload-property"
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

          <Field label="Categoria" htmlFor="upload-category">
            <Select
              id="upload-category"
              value={categoryId}
              onChange={(event) => setCategoryId(event.target.value)}
            >
              <option value="">Senza categoria</option>
              {categoryOptions.map((option) => (
                <option key={option.id} value={option.id}>
                  {option.label}
                </option>
              ))}
            </Select>
          </Field>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Data del documento" htmlFor="upload-date">
            <Input
              id="upload-date"
              type="date"
              value={documentDate}
              onChange={(event) => setDocumentDate(event.target.value)}
            />
          </Field>

          <Field label="Importo" htmlFor="upload-amount">
            <Input
              id="upload-amount"
              type="number"
              inputMode="decimal"
              step="0.01"
              min="0"
              value={amount}
              onChange={(event) => setAmount(event.target.value)}
              placeholder="0,00"
            />
          </Field>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Intestato a" htmlFor="upload-member">
            <Select
              id="upload-member"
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

          <Field
            label="Riservatezza"
            htmlFor="upload-class"
            hint="Personale, finanziario e sanitario vengono cifrati su disco."
          >
            <Select
              id="upload-class"
              value={dataClass}
              onChange={(event) => setDataClass(event.target.value as DataClass)}
            >
              {Object.entries(dataClassLabels).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
          </Field>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Emittente / fornitore" htmlFor="upload-issuer">
            <Input
              id="upload-issuer"
              value={issuer}
              onChange={(event) => setIssuer(event.target.value)}
              placeholder="Es. Enel, farmacia, scuola"
            />
          </Field>

          <Field
            label="Scade il"
            htmlFor="upload-expires"
            hint="Crea una scadenza automatica (carta d’identità, polizza…)"
          >
            <Input
              id="upload-expires"
              type="date"
              value={expiresAt}
              onChange={(event) => setExpiresAt(event.target.value)}
            />
          </Field>
        </div>

        <Field label="Tag" htmlFor="upload-tags" hint="Separati da virgola">
          <Input
            id="upload-tags"
            value={tags}
            onChange={(event) => setTags(event.target.value)}
            placeholder="Da pagare, Garanzia"
          />
        </Field>

        <Field label="Note" htmlFor="upload-description">
          <Textarea
            id="upload-description"
            value={description}
            onChange={(event) => setDescription(event.target.value)}
          />
        </Field>

        {previewUrl ? (
          <p className="flex items-center gap-1.5 text-xs text-ink-500 dark:text-ink-400">
            <ImageIcon className="h-3.5 w-3.5" aria-hidden />
            L’anteprima mostrata è locale: il file viene inviato solo al salvataggio.
          </p>
        ) : null}
      </div>
    </Modal>
  )
}
