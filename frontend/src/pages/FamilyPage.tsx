/** Profili familiari, con gestione del codice fiscale cifrato. */

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Eye, EyeOff, Plus, UserRound } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'

import {
  Alert, Avatar, Badge, Button, Card, EmptyState, Field, Input, Modal, Select, SkeletonList,
} from '@/components/ui'
import { useAuth } from '@/hooks/useAuth'
import { useToast } from '@/hooks/useToast'
import { api } from '@/lib/api'
import { colorFromName, familyRoleLabels, formatDate } from '@/lib/format'
import type { FamilyMember, FamilyRole } from '@/types'

export default function FamilyPage() {
  const { can } = useAuth()
  const [formOpen, setFormOpen] = useState(false)
  const [selected, setSelected] = useState<FamilyMember | null>(null)

  const { data, isLoading, error } = useQuery({
    queryKey: ['family'],
    queryFn: () => api.family.list(),
  })

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-ink-900 dark:text-ink-50">Famiglia</h1>
          <p className="mt-0.5 text-sm text-ink-600 dark:text-ink-400">
            Profili, documenti personali e scadenze individuali
          </p>
        </div>
        {can('edit') ? (
          <Button onClick={() => setFormOpen(true)} icon={<Plus className="h-4 w-4" aria-hidden />}>
            Aggiungi familiare
          </Button>
        ) : null}
      </header>

      {error ? <Alert tone="error">{(error as Error).message}</Alert> : null}

      {isLoading ? (
        <SkeletonList rows={3} />
      ) : !data || data.length === 0 ? (
        <Card>
          <EmptyState
            icon={<UserRound className="h-6 w-6" aria-hidden />}
            title="Nessun familiare registrato"
            description="Aggiungi i membri della famiglia per separare documenti personali e raccolte fiscali."
            action={
              can('edit') ? (
                <Button onClick={() => setFormOpen(true)}>Aggiungi il primo familiare</Button>
              ) : undefined
            }
          />
        </Card>
      ) : (
        <ul className="grid gap-3 sm:grid-cols-2">
          {data.map((member) => (
            <li key={member.id}>
              <button
                type="button"
                onClick={() => setSelected(member)}
                className="card flex w-full items-start gap-3 p-4 text-left transition-colors hover:border-brand-300 hover:bg-brand-50/40 dark:hover:bg-ink-800/60"
              >
                <Avatar
                  name={member.display_name}
                  color={member.avatar_color ?? colorFromName(member.display_name)}
                  size="lg"
                />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-base font-semibold text-ink-900 dark:text-ink-100">
                    {member.display_name}
                  </span>
                  <span className="mt-0.5 block text-xs text-ink-500 dark:text-ink-400">
                    {familyRoleLabels[member.family_role]}
                    {member.birth_date ? ` · ${formatDate(member.birth_date)}` : ''}
                  </span>
                  <span className="mt-2 flex flex-wrap gap-1.5">
                    {member.has_account ? <Badge>Ha un account</Badge> : null}
                    {member.tax_code_hint ? <Badge>CF ••••{member.tax_code_hint}</Badge> : null}
                    {!member.is_active ? <Badge>Non attivo</Badge> : null}
                  </span>
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}

      <MemberFormModal open={formOpen} onClose={() => setFormOpen(false)} />
      <MemberDetailModal member={selected} onClose={() => setSelected(null)} />
    </div>
  )
}

function MemberFormModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { notify, notifyError } = useToast()
  const queryClient = useQueryClient()

  const [firstName, setFirstName] = useState('')
  const [lastName, setLastName] = useState('')
  const [birthDate, setBirthDate] = useState('')
  const [familyRole, setFamilyRole] = useState<FamilyRole>('adult')
  const [taxCode, setTaxCode] = useState('')
  const [email, setEmail] = useState('')
  const [phone, setPhone] = useState('')
  const [error, setError] = useState<string | null>(null)

  const create = useMutation({
    mutationFn: () =>
      api.family.create({
        first_name: firstName,
        last_name: lastName,
        birth_date: birthDate || null,
        family_role: familyRole,
        tax_code: taxCode || null,
        email: email || null,
        phone: phone || null,
        avatar_color: colorFromName(`${firstName} ${lastName}`),
      }),
    onSuccess: () => {
      notify('Familiare aggiunto.')
      void queryClient.invalidateQueries({ queryKey: ['family'] })
      setFirstName('')
      setLastName('')
      setBirthDate('')
      setTaxCode('')
      setEmail('')
      setPhone('')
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
      title="Nuovo familiare"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Annulla
          </Button>
          <Button
            onClick={() => create.mutate()}
            loading={create.isPending}
            disabled={!firstName.trim() || !lastName.trim()}
          >
            Aggiungi
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <Alert tone="error">{error}</Alert> : null}

        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Nome" htmlFor="member-first" required>
            <Input
              id="member-first"
              value={firstName}
              onChange={(event) => setFirstName(event.target.value)}
              autoComplete="given-name"
            />
          </Field>
          <Field label="Cognome" htmlFor="member-last" required>
            <Input
              id="member-last"
              value={lastName}
              onChange={(event) => setLastName(event.target.value)}
              autoComplete="family-name"
            />
          </Field>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Data di nascita" htmlFor="member-birth">
            <Input
              id="member-birth"
              type="date"
              value={birthDate}
              onChange={(event) => setBirthDate(event.target.value)}
            />
          </Field>
          <Field label="Ruolo in famiglia" htmlFor="member-role">
            <Select
              id="member-role"
              value={familyRole}
              onChange={(event) => setFamilyRole(event.target.value as FamilyRole)}
            >
              {Object.entries(familyRoleLabels).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
          </Field>
        </div>

        <Field
          label="Codice fiscale"
          htmlFor="member-cf"
          hint="Dato personale: viene cifrato nel database, in chiaro restano solo le ultime 4 cifre."
        >
          <Input
            id="member-cf"
            value={taxCode}
            onChange={(event) => setTaxCode(event.target.value.toUpperCase())}
            maxLength={16}
            className="uppercase font-mono"
            autoCapitalize="characters"
            autoCorrect="off"
          />
        </Field>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Email" htmlFor="member-email">
            <Input
              id="member-email"
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </Field>
          <Field label="Telefono" htmlFor="member-phone">
            <Input
              id="member-phone"
              type="tel"
              value={phone}
              onChange={(event) => setPhone(event.target.value)}
            />
          </Field>
        </div>
      </div>
    </Modal>
  )
}

function MemberDetailModal({
  member,
  onClose,
}: {
  member: FamilyMember | null
  onClose: () => void
}) {
  const { notifyError } = useToast()
  const [taxCode, setTaxCode] = useState<string | null>(null)
  const [revealing, setRevealing] = useState(false)

  const detail = useQuery({
    queryKey: ['family', member?.id],
    queryFn: () => api.family.read(member!.id),
    enabled: member !== null,
  })

  const reveal = async () => {
    if (!member) return
    setRevealing(true)
    try {
      const result = await api.family.revealTaxCode(member.id)
      setTaxCode(result.tax_code)
    } catch (error) {
      notifyError(error)
    } finally {
      setRevealing(false)
    }
  }

  if (!member) return null

  return (
    <Modal
      open
      onClose={() => {
        setTaxCode(null)
        onClose()
      }}
      title={member.display_name}
      description={familyRoleLabels[member.family_role]}
    >
      <div className="space-y-4">
        <div className="flex items-center gap-3">
          <Avatar
            name={member.display_name}
            color={member.avatar_color ?? colorFromName(member.display_name)}
            size="lg"
          />
          <div className="min-w-0">
            <p className="text-sm text-ink-700 dark:text-ink-300">
              {member.email ?? 'Nessuna email'}
            </p>
            <p className="text-sm text-ink-500 dark:text-ink-400">
              {member.phone ?? 'Nessun telefono'}
            </p>
          </div>
        </div>

        {member.tax_code_hint ? (
          <div className="rounded-xl border border-ink-200 p-3 dark:border-ink-800">
            <p className="label mb-1">Codice fiscale</p>
            <div className="flex items-center justify-between gap-3">
              <span className="font-mono text-sm text-ink-900 dark:text-ink-100">
                {taxCode ?? `••••••••••••${member.tax_code_hint}`}
              </span>
              <Button
                variant="ghost"
                onClick={() => (taxCode ? setTaxCode(null) : void reveal())}
                loading={revealing}
                icon={
                  taxCode ? (
                    <EyeOff className="h-4 w-4" aria-hidden />
                  ) : (
                    <Eye className="h-4 w-4" aria-hidden />
                  )
                }
              >
                {taxCode ? 'Nascondi' : 'Mostra'}
              </Button>
            </div>
            <p className="mt-2 text-xs text-ink-500 dark:text-ink-400">
              Ogni consultazione del codice in chiaro viene registrata nel registro di audit.
            </p>
          </div>
        ) : null}

        {detail.data ? (
          <>
            <div className="grid grid-cols-2 gap-3">
              <div className="card p-3">
                <p className="text-xs font-medium text-ink-500 dark:text-ink-400">Documenti</p>
                <p className="mt-0.5 text-lg font-bold text-ink-900 dark:text-ink-50">
                  {detail.data.document_count}
                </p>
              </div>
              <div className="card p-3">
                <p className="text-xs font-medium text-ink-500 dark:text-ink-400">
                  Scadenze aperte
                </p>
                <p className="mt-0.5 text-lg font-bold text-ink-900 dark:text-ink-50">
                  {detail.data.open_deadlines}
                </p>
              </div>
            </div>

            {detail.data.tax_years.length > 0 ? (
              <div>
                <p className="label">Raccolte fiscali</p>
                <div className="flex flex-wrap gap-2">
                  {detail.data.tax_years.map((year) => (
                    <Link
                      key={year}
                      to={`/fiscale/${member.id}/${year}`}
                      onClick={onClose}
                      className="chip bg-brand-100 text-brand-700 hover:underline dark:bg-brand-900/40 dark:text-brand-200"
                    >
                      {year}
                    </Link>
                  ))}
                </div>
              </div>
            ) : null}

            <Link to="/documenti" onClick={onClose} className="btn-secondary w-full justify-center">
              Vedi i documenti in archivio
            </Link>
          </>
        ) : null}
      </div>
    </Modal>
  )
}
