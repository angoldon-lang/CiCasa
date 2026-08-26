/** Impostazioni: profilo, sicurezza, utenti, notifiche, sistema e backup. */

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { clsx } from 'clsx'
import {
  Bell, Database, HardDrive, KeyRound, Play, Plus, RefreshCw, ShieldCheck, Smartphone,
  UserCog,
} from 'lucide-react'
import { useState } from 'react'
import { useParams } from 'react-router-dom'

import {
  Alert, Badge, Button, Card, CardHeader, EmptyState, Field, Input, Modal, Select,
  SkeletonList, TableWrapper,
} from '@/components/ui'
import { useAuth } from '@/hooks/useAuth'
import { useToast } from '@/hooks/useToast'
import { api } from '@/lib/api'
import {
  dataClassLabels, formatBytes, formatDateTime, permissionLabels, userRoleLabels,
} from '@/lib/format'
import type { UserRole } from '@/types'

type Section = 'profilo' | 'sicurezza' | 'utenti' | 'notifiche' | 'sistema'

const SECTIONS: { id: Section; label: string; adminOnly?: boolean }[] = [
  { id: 'profilo', label: 'Profilo' },
  { id: 'sicurezza', label: 'Sicurezza' },
  { id: 'notifiche', label: 'Notifiche' },
  { id: 'utenti', label: 'Utenti e permessi', adminOnly: true },
  { id: 'sistema', label: 'Sistema e backup', adminOnly: true },
]

export default function SettingsPage() {
  const { section: routeSection } = useParams()
  const { isAdmin } = useAuth()
  const [section, setSection] = useState<Section>(
    (routeSection as Section) && SECTIONS.some((s) => s.id === routeSection)
      ? (routeSection as Section)
      : 'profilo',
  )

  const visible = SECTIONS.filter((entry) => !entry.adminOnly || isAdmin)

  return (
    <div className="space-y-4">
      <header>
        <h1 className="text-2xl font-bold text-ink-900 dark:text-ink-50">Impostazioni</h1>
      </header>

      <div
        className="-mx-4 flex gap-1 overflow-x-auto border-b border-ink-200 px-4 dark:border-ink-800"
        role="tablist"
        aria-label="Sezioni delle impostazioni"
      >
        {visible.map((entry) => (
          <button
            key={entry.id}
            type="button"
            role="tab"
            aria-selected={section === entry.id}
            onClick={() => setSection(entry.id)}
            className={clsx(
              'min-h-touch shrink-0 border-b-2 px-3 text-sm font-medium transition-colors',
              section === entry.id
                ? 'border-brand-600 text-brand-700 dark:border-brand-400 dark:text-brand-300'
                : 'border-transparent text-ink-600 hover:text-ink-900 dark:text-ink-400 dark:hover:text-ink-100',
            )}
          >
            {entry.label}
          </button>
        ))}
      </div>

      {section === 'profilo' ? <ProfileSection /> : null}
      {section === 'sicurezza' ? <SecuritySection /> : null}
      {section === 'notifiche' ? <NotificationsSection /> : null}
      {section === 'utenti' && isAdmin ? <UsersSection /> : null}
      {section === 'sistema' && isAdmin ? <SystemSection /> : null}
    </div>
  )
}

// ---------------------------------------------------------------- profilo
function ProfileSection() {
  const { session } = useAuth()
  if (!session) return null

  return (
    <Card>
      <CardHeader title="Il tuo profilo" />
      <dl className="grid gap-4 p-4 sm:grid-cols-2">
        <Detail label="Nome" value={session.user.full_name} />
        <Detail label="Email" value={session.user.email} />
        <Detail label="Ruolo" value={userRoleLabels[session.user.role]} />
        <Detail
          label="Ultimo accesso"
          value={session.user.last_login_at ? formatDateTime(session.user.last_login_at) : '—'}
        />
        <Detail
          label="Permessi"
          value={session.permissions.map((p) => permissionLabels[p]).join(', ')}
        />
        <Detail
          label="Classi di dato visibili"
          value={session.data_classes.map((c) => dataClassLabels[c]).join(', ')}
        />
      </dl>
      <div className="border-t border-ink-200 px-4 py-3 dark:border-ink-800">
        <p className="text-xs text-ink-500 dark:text-ink-400">
          Il tema chiaro o scuro segue automaticamente le preferenze di sistema di
          iOS e macOS: non serve alcuna impostazione qui.
        </p>
      </div>
    </Card>
  )
}

function Detail({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs font-medium text-ink-500 dark:text-ink-400">{label}</dt>
      <dd className="truncate text-sm text-ink-900 dark:text-ink-100">{value}</dd>
    </div>
  )
}

// -------------------------------------------------------------- sicurezza
function SecuritySection() {
  const { session, refresh } = useAuth()
  const { notify, notifyError } = useToast()
  const queryClient = useQueryClient()

  const [passwordOpen, setPasswordOpen] = useState(false)
  const [pinOpen, setPinOpen] = useState(false)
  const [totpOpen, setTotpOpen] = useState(false)
  const [recoveryCode, setRecoveryCode] = useState<string | null>(null)

  const credentials = useQuery({
    queryKey: ['webauthn', 'credentials'],
    queryFn: () => api.auth.listCredentials(),
  })

  const removePin = useMutation({
    mutationFn: () => api.auth.removePin(),
    onSuccess: () => {
      notify('PIN rimosso.')
      void refresh()
    },
    onError: notifyError,
  })

  const generateRecovery = useMutation({
    mutationFn: () => api.auth.recoveryCode(),
    onSuccess: (result) => setRecoveryCode(result.recovery_code),
    onError: notifyError,
  })

  const removeCredential = useMutation({
    mutationFn: (id: number) => api.auth.deleteCredential(id),
    onSuccess: () => {
      notify('Passkey rimossa.')
      void queryClient.invalidateQueries({ queryKey: ['webauthn'] })
    },
    onError: notifyError,
  })

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader title="Accesso" description="Password, PIN rapido e secondo fattore" />
        <ul className="divide-y divide-ink-200 dark:divide-ink-800">
          <SettingRow
            icon={<KeyRound className="h-5 w-5" aria-hidden />}
            title="Password"
            description="Protetta con Argon2id. Cambiandola, le altre sessioni vengono chiuse."
            action={
              <Button variant="secondary" onClick={() => setPasswordOpen(true)}>
                Cambia
              </Button>
            }
          />
          <SettingRow
            icon={<Smartphone className="h-5 w-5" aria-hidden />}
            title="PIN rapido"
            description={
              session?.has_pin
                ? 'Attivo: riapre la sessione su questo dispositivo senza ridigitare la password.'
                : 'Non impostato. Utile per riaprire l’app velocemente da iPhone.'
            }
            action={
              session?.has_pin ? (
                <Button
                  variant="ghost"
                  onClick={() => removePin.mutate()}
                  loading={removePin.isPending}
                >
                  Rimuovi
                </Button>
              ) : (
                <Button variant="secondary" onClick={() => setPinOpen(true)}>
                  Imposta
                </Button>
              )
            }
          />
          <SettingRow
            icon={<ShieldCheck className="h-5 w-5" aria-hidden />}
            title="Verifica in due passaggi"
            description={
              session?.user.totp_enabled
                ? 'Attiva: all’accesso viene richiesto un codice temporaneo.'
                : 'Non attiva. Consigliata per gli account amministratore.'
            }
            action={
              session?.user.totp_enabled ? (
                <Badge>Attiva</Badge>
              ) : (
                <Button variant="secondary" onClick={() => setTotpOpen(true)}>
                  Attiva
                </Button>
              )
            }
          />
        </ul>
      </Card>

      <Card>
        <CardHeader
          title="Passkey"
          description="Su iPhone e Mac la passkey si sblocca con Face ID o Touch ID"
        />
        {credentials.isLoading ? (
          <SkeletonList rows={1} />
        ) : !credentials.data || credentials.data.length === 0 ? (
          <EmptyState
            icon={<Smartphone className="h-6 w-6" aria-hidden />}
            title="Nessuna passkey registrata"
            description="La registrazione va avviata dal dispositivo che vuoi usare, in HTTPS. Face ID e Touch ID sono il modo con cui iOS soddisfa la verifica utente di WebAuthn: non esiste un’API diretta per il riconoscimento biometrico."
          />
        ) : (
          <ul className="divide-y divide-ink-200 dark:divide-ink-800">
            {credentials.data.map((credential) => (
              <li key={credential.id} className="flex items-center gap-3 px-4 py-3">
                <Smartphone className="h-4.5 w-4.5 shrink-0 text-ink-400" aria-hidden />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-ink-900 dark:text-ink-100">
                    {credential.device_label}
                  </p>
                  <p className="text-xs text-ink-500 dark:text-ink-400">
                    Registrata il {formatDateTime(credential.created_at)}
                    {credential.last_used_at
                      ? ` · usata il ${formatDateTime(credential.last_used_at)}`
                      : ''}
                  </p>
                </div>
                <Button
                  variant="ghost"
                  onClick={() => removeCredential.mutate(credential.id)}
                  loading={removeCredential.isPending}
                >
                  Rimuovi
                </Button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card>
        <CardHeader
          title="Codice di recupero"
          description="Da conservare offline: serve se perdi password e secondo fattore"
        />
        <div className="p-4">
          {recoveryCode ? (
            <Alert tone="warning" title="Annotalo adesso">
              <p className="mt-1 font-mono text-base tracking-wider">{recoveryCode}</p>
              <p className="mt-2 text-xs">
                Non verrà mostrato di nuovo. Conservalo fuori da questo dispositivo.
              </p>
            </Alert>
          ) : (
            <Button
              variant="secondary"
              onClick={() => generateRecovery.mutate()}
              loading={generateRecovery.isPending}
            >
              Genera un nuovo codice
            </Button>
          )}
        </div>
      </Card>

      <ChangePasswordModal open={passwordOpen} onClose={() => setPasswordOpen(false)} />
      <SetPinModal open={pinOpen} onClose={() => setPinOpen(false)} />
      <TotpModal open={totpOpen} onClose={() => setTotpOpen(false)} />
    </div>
  )
}

function SettingRow({
  icon,
  title,
  description,
  action,
}: {
  icon: React.ReactNode
  title: string
  description: string
  action: React.ReactNode
}) {
  return (
    <li className="flex items-start gap-3 px-4 py-3">
      <span className="mt-0.5 shrink-0 text-ink-400">{icon}</span>
      <div className="min-w-0 flex-1">
        <p className="text-sm font-medium text-ink-900 dark:text-ink-100">{title}</p>
        <p className="mt-0.5 text-xs text-ink-600 dark:text-ink-400">{description}</p>
      </div>
      <div className="shrink-0">{action}</div>
    </li>
  )
}

function ChangePasswordModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { notify, notifyError } = useToast()
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState<string | null>(null)

  const change = useMutation({
    mutationFn: () => api.auth.changePassword(current, next),
    onSuccess: () => {
      notify('Password aggiornata.')
      setCurrent('')
      setNext('')
      setConfirm('')
      setError(null)
      onClose()
    },
    onError: (caught) => {
      setError(caught instanceof Error ? caught.message : 'Modifica non riuscita.')
      notifyError(caught)
    },
  })

  const mismatch = confirm.length > 0 && next !== confirm

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Cambia password"
      size="sm"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Annulla
          </Button>
          <Button
            onClick={() => change.mutate()}
            loading={change.isPending}
            disabled={!current || !next || mismatch}
          >
            Salva
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <Alert tone="error">{error}</Alert> : null}
        <Field label="Password attuale" htmlFor="pwd-current" required>
          <Input
            id="pwd-current"
            type="password"
            autoComplete="current-password"
            value={current}
            onChange={(event) => setCurrent(event.target.value)}
          />
        </Field>
        <Field
          label="Nuova password"
          htmlFor="pwd-new"
          hint="Almeno 10 caratteri, con lettere e numeri"
          required
        >
          <Input
            id="pwd-new"
            type="password"
            autoComplete="new-password"
            value={next}
            onChange={(event) => setNext(event.target.value)}
          />
        </Field>
        <Field
          label="Conferma nuova password"
          htmlFor="pwd-confirm"
          error={mismatch ? 'Le due password non coincidono.' : undefined}
          required
        >
          <Input
            id="pwd-confirm"
            type="password"
            autoComplete="new-password"
            value={confirm}
            onChange={(event) => setConfirm(event.target.value)}
          />
        </Field>
      </div>
    </Modal>
  )
}

function SetPinModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { notify, notifyError } = useToast()
  const { refresh } = useAuth()
  const [pin, setPin] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)

  const save = useMutation({
    mutationFn: () => api.auth.setPin(pin, password),
    onSuccess: () => {
      notify('PIN impostato.')
      void refresh()
      setPin('')
      setPassword('')
      setError(null)
      onClose()
    },
    onError: (caught) => {
      setError(caught instanceof Error ? caught.message : 'Operazione non riuscita.')
      notifyError(caught)
    },
  })

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Imposta il PIN rapido"
      description="Vale solo su questo dispositivo, dopo un accesso completo."
      size="sm"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Annulla
          </Button>
          <Button
            onClick={() => save.mutate()}
            loading={save.isPending}
            disabled={pin.length < 4 || !password}
          >
            Imposta
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <Alert tone="error">{error}</Alert> : null}
        <Field label="Nuovo PIN" htmlFor="pin-new" hint="Da 4 a 12 cifre" required>
          <Input
            id="pin-new"
            type="password"
            inputMode="numeric"
            maxLength={12}
            value={pin}
            onChange={(event) => setPin(event.target.value.replace(/\D/g, ''))}
          />
        </Field>
        <Field label="Conferma con la password" htmlFor="pin-password" required>
          <Input
            id="pin-password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </Field>
      </div>
    </Modal>
  )
}

function TotpModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { notify, notifyError } = useToast()
  const { refresh } = useAuth()
  const [secret, setSecret] = useState<{ secret: string; otpauth_uri: string } | null>(null)
  const [code, setCode] = useState('')

  const start = useMutation({
    mutationFn: () => api.auth.totpSetup(),
    onSuccess: setSecret,
    onError: notifyError,
  })

  const confirm = useMutation({
    mutationFn: () => api.auth.totpConfirm(code),
    onSuccess: () => {
      notify('Verifica in due passaggi attivata.')
      void refresh()
      setSecret(null)
      setCode('')
      onClose()
    },
    onError: notifyError,
  })

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Verifica in due passaggi"
      size="sm"
      footer={
        secret ? (
          <>
            <Button variant="secondary" onClick={onClose}>
              Annulla
            </Button>
            <Button
              onClick={() => confirm.mutate()}
              loading={confirm.isPending}
              disabled={code.length !== 6}
            >
              Attiva
            </Button>
          </>
        ) : (
          <>
            <Button variant="secondary" onClick={onClose}>
              Annulla
            </Button>
            <Button onClick={() => start.mutate()} loading={start.isPending}>
              Inizia
            </Button>
          </>
        )
      }
    >
      {secret ? (
        <div className="space-y-4">
          <p className="text-sm text-ink-700 dark:text-ink-300">
            Aggiungi questa chiave nell’app di autenticazione (1Password, Authy, Google
            Authenticator…), poi inserisci il codice che genera.
          </p>
          <div className="rounded-xl bg-ink-100 p-3 dark:bg-ink-800">
            <p className="text-xs text-ink-500 dark:text-ink-400">Chiave segreta</p>
            <p className="mt-1 break-all font-mono text-sm text-ink-900 dark:text-ink-100">
              {secret.secret}
            </p>
          </div>
          <Field label="Codice a sei cifre" htmlFor="totp-code" required>
            <Input
              id="totp-code"
              inputMode="numeric"
              maxLength={6}
              value={code}
              onChange={(event) => setCode(event.target.value.replace(/\D/g, ''))}
            />
          </Field>
        </div>
      ) : (
        <p className="text-sm text-ink-700 dark:text-ink-300">
          All’accesso verrà richiesto, oltre alla password, un codice temporaneo generato dal
          telefono. Consigliato per gli account amministratore.
        </p>
      )}
    </Modal>
  )
}

// -------------------------------------------------------------- notifiche
function NotificationsSection() {
  const { notify, notifyError } = useToast()
  const queryClient = useQueryClient()

  const { data, isLoading } = useQuery({
    queryKey: ['notifications', 'preferences'],
    queryFn: () => api.notifications.preferences(),
  })

  const update = useMutation({
    mutationFn: (body: Record<string, unknown>) => api.notifications.updatePreferences(body),
    onSuccess: () => {
      notify('Preferenze aggiornate.')
      void queryClient.invalidateQueries({ queryKey: ['notifications', 'preferences'] })
    },
    onError: notifyError,
  })

  const test = useMutation({
    mutationFn: (channel: string) => api.notifications.test(channel),
    onSuccess: (result) => notify(result.detail, result.success ? 'success' : 'error'),
    onError: notifyError,
  })

  if (isLoading) return <SkeletonList rows={2} />
  if (!data) return null

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader title="Canali di recapito" />
        <ul className="divide-y divide-ink-200 dark:divide-ink-800">
          <ChannelRow
            title="In-app"
            description="Sempre attivo: è il canale di riferimento, non dipende da servizi esterni."
            enabled={data.in_app_enabled}
            onToggle={(value) => update.mutate({ in_app_enabled: value })}
            onTest={() => test.mutate('in_app')}
          />
          <ChannelRow
            title="Email"
            description="Richiede un server SMTP configurato nel file .env."
            enabled={data.email_enabled}
            onToggle={(value) => update.mutate({ email_enabled: value })}
            onTest={() => test.mutate('email')}
          />
          <ChannelRow
            title="Telegram"
            description="Bot privato con chat autorizzata. Utile quando le push web non funzionano."
            enabled={data.telegram_enabled}
            onToggle={(value) => update.mutate({ telegram_enabled: value })}
            onTest={() => test.mutate('telegram')}
          />
        </ul>
        <div className="border-t border-ink-200 px-4 py-3 dark:border-ink-800">
          <p className="text-xs text-ink-500 dark:text-ink-400">
            Su iPhone le notifiche push web arrivano solo se l’app è installata sulla Home e
            il permesso è stato concesso: email e Telegram restano i canali di riserva
            affidabili.
          </p>
        </div>
      </Card>

      <Card>
        <CardHeader
          title="Recapiti"
          description="Usati dai canali attivi"
        />
        <div className="space-y-4 p-4">
          <Field label="Indirizzo email" htmlFor="pref-email">
            <Input
              id="pref-email"
              type="email"
              defaultValue={data.email_address ?? ''}
              onBlur={(event) =>
                event.target.value !== (data.email_address ?? '') &&
                update.mutate({ email_address: event.target.value || null })
              }
            />
          </Field>
          <Field
            label="Chat ID Telegram"
            htmlFor="pref-telegram"
            hint="Si ottiene scrivendo al bot e leggendo getUpdates."
          >
            <Input
              id="pref-telegram"
              defaultValue={data.telegram_chat_id ?? ''}
              onBlur={(event) =>
                event.target.value !== (data.telegram_chat_id ?? '') &&
                update.mutate({ telegram_chat_id: event.target.value || null })
              }
            />
          </Field>
        </div>
      </Card>

      <Card>
        <CardHeader
          title="Anticipi predefiniti"
          description="Giorni prima della scadenza per le nuove voci"
        />
        <div className="flex flex-wrap gap-2 p-4">
          {[90, 60, 30, 15, 7, 1].map((offset) => {
            const active = data.default_reminder_offsets.includes(offset)
            return (
              <button
                key={offset}
                type="button"
                aria-pressed={active}
                onClick={() =>
                  update.mutate({
                    default_reminder_offsets: active
                      ? data.default_reminder_offsets.filter((value) => value !== offset)
                      : [...data.default_reminder_offsets, offset],
                  })
                }
                className={clsx(
                  'min-h-touch rounded-xl px-3.5 text-sm font-medium',
                  active
                    ? 'bg-brand-600 text-white'
                    : 'border border-ink-300 text-ink-700 dark:border-ink-700 dark:text-ink-300',
                )}
              >
                {offset === 1 ? '1 giorno' : `${offset} giorni`}
              </button>
            )
          })}
        </div>
      </Card>
    </div>
  )
}

function ChannelRow({
  title,
  description,
  enabled,
  onToggle,
  onTest,
}: {
  title: string
  description: string
  enabled: boolean
  onToggle: (value: boolean) => void
  onTest: () => void
}) {
  return (
    <li className="flex items-start gap-3 px-4 py-3">
      <Bell className="mt-0.5 h-5 w-5 shrink-0 text-ink-400" aria-hidden />
      <div className="min-w-0 flex-1">
        <p className="text-sm font-medium text-ink-900 dark:text-ink-100">{title}</p>
        <p className="mt-0.5 text-xs text-ink-600 dark:text-ink-400">{description}</p>
      </div>
      <div className="flex shrink-0 items-center gap-2">
        <Button variant="ghost" onClick={onTest}>
          Prova
        </Button>
        <label className="inline-flex min-h-touch items-center">
          <input
            type="checkbox"
            checked={enabled}
            onChange={(event) => onToggle(event.target.checked)}
            className="h-5 w-5 rounded border-ink-300 text-brand-600"
            aria-label={`Attiva il canale ${title}`}
          />
        </label>
      </div>
    </li>
  )
}

// ----------------------------------------------------------------- utenti
function UsersSection() {
  const { notify, notifyError } = useToast()
  const queryClient = useQueryClient()
  const [createOpen, setCreateOpen] = useState(false)

  const { data, isLoading } = useQuery({
    queryKey: ['users'],
    queryFn: () => api.auth.listUsers(),
  })

  const changeRole = useMutation({
    mutationFn: ({ id, role }: { id: number; role: UserRole }) =>
      api.auth.updateUser(id, { role }),
    onSuccess: () => {
      notify('Ruolo aggiornato.')
      void queryClient.invalidateQueries({ queryKey: ['users'] })
    },
    onError: notifyError,
  })

  if (isLoading) return <SkeletonList rows={3} />

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader
          title="Utenti"
          description="Ruoli e stato degli account"
          action={
            <Button
              variant="secondary"
              onClick={() => setCreateOpen(true)}
              icon={<Plus className="h-4 w-4" aria-hidden />}
            >
              Nuovo utente
            </Button>
          }
        />
        <TableWrapper>
          <table className="w-full min-w-[560px] text-sm">
            <thead>
              <tr className="border-b border-ink-200 text-left text-xs uppercase text-ink-500 dark:border-ink-800">
                <th className="px-4 py-2 font-semibold">Utente</th>
                <th className="px-4 py-2 font-semibold">Ruolo</th>
                <th className="px-4 py-2 font-semibold">Stato</th>
                <th className="px-4 py-2 font-semibold">Ultimo accesso</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-ink-200 dark:divide-ink-800">
              {data?.map((user) => (
                <tr key={user.id}>
                  <td className="px-4 py-2.5">
                    <span className="block font-medium text-ink-900 dark:text-ink-100">
                      {user.full_name}
                    </span>
                    <span className="block text-xs text-ink-500 dark:text-ink-400">
                      {user.email}
                    </span>
                  </td>
                  <td className="px-4 py-2.5">
                    <Select
                      value={user.role}
                      onChange={(event) =>
                        changeRole.mutate({ id: user.id, role: event.target.value as UserRole })
                      }
                      className="w-auto py-1 text-xs"
                      aria-label={`Ruolo di ${user.full_name}`}
                    >
                      {Object.entries(userRoleLabels).map(([value, label]) => (
                        <option key={value} value={value}>
                          {label}
                        </option>
                      ))}
                    </Select>
                  </td>
                  <td className="px-4 py-2.5">
                    {user.is_active ? (
                      <Badge className="bg-positive-100 text-positive-700 dark:bg-positive-700/25 dark:text-positive-100">
                        Attivo
                      </Badge>
                    ) : (
                      <Badge>Disattivato</Badge>
                    )}
                  </td>
                  <td className="px-4 py-2.5 text-xs text-ink-600 dark:text-ink-400">
                    {user.last_login_at ? formatDateTime(user.last_login_at) : 'Mai'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrapper>
      </Card>

      <Alert tone="info" title="Come funzionano i ruoli">
        <ul className="mt-1 space-y-0.5 text-xs">
          <li>
            <strong>Amministratore</strong>: configura app, utenti, categorie, backup.
          </li>
          <li>
            <strong>Adulto</strong>: gestisce documenti, case autorizzate e scadenze.
          </li>
          <li>
            <strong>Lettore</strong>: consulta, senza accesso a dati finanziari e sanitari.
          </li>
          <li>
            <strong>Minore</strong> e <strong>Ospite tecnico</strong>: accesso limitato ai soli
            contenuti non sensibili.
          </li>
        </ul>
      </Alert>

      <CreateUserModal open={createOpen} onClose={() => setCreateOpen(false)} />
    </div>
  )
}

function CreateUserModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { notify, notifyError } = useToast()
  const queryClient = useQueryClient()

  const [email, setEmail] = useState('')
  const [fullName, setFullName] = useState('')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState<UserRole>('adult')
  const [memberId, setMemberId] = useState('')
  const [error, setError] = useState<string | null>(null)

  const { data: members } = useQuery({
    queryKey: ['family'],
    queryFn: () => api.family.list(),
    enabled: open,
  })

  const create = useMutation({
    mutationFn: () =>
      api.auth.createUser({
        email,
        full_name: fullName,
        password,
        role,
        family_member_id: memberId ? Number(memberId) : null,
      }),
    onSuccess: () => {
      notify('Utente creato.')
      void queryClient.invalidateQueries({ queryKey: ['users'] })
      setEmail('')
      setFullName('')
      setPassword('')
      setMemberId('')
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
      title="Nuovo utente"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Annulla
          </Button>
          <Button
            onClick={() => create.mutate()}
            loading={create.isPending}
            disabled={!email || !fullName || password.length < 10}
          >
            Crea
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <Alert tone="error">{error}</Alert> : null}

        <Field label="Nome e cognome" htmlFor="user-name" required>
          <Input
            id="user-name"
            value={fullName}
            onChange={(event) => setFullName(event.target.value)}
          />
        </Field>
        <Field label="Email" htmlFor="user-email" required>
          <Input
            id="user-email"
            type="email"
            autoCapitalize="none"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
        </Field>
        <Field
          label="Password iniziale"
          htmlFor="user-password"
          hint="Almeno 10 caratteri, con lettere e numeri"
          required
        >
          <Input
            id="user-password"
            type="password"
            autoComplete="new-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </Field>
        <Field label="Ruolo" htmlFor="user-role">
          <Select
            id="user-role"
            value={role}
            onChange={(event) => setRole(event.target.value as UserRole)}
          >
            {Object.entries(userRoleLabels).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </Select>
        </Field>
        <Field
          label="Familiare collegato"
          htmlFor="user-member"
          hint="Collega l’account a un profilo familiare per i documenti personali."
        >
          <Select
            id="user-member"
            value={memberId}
            onChange={(event) => setMemberId(event.target.value)}
          >
            <option value="">Nessuno</option>
            {members?.map((member) => (
              <option key={member.id} value={member.id}>
                {member.display_name}
              </option>
            ))}
          </Select>
        </Field>
      </div>
    </Modal>
  )
}

// ---------------------------------------------------------------- sistema
function SystemSection() {
  const { notify, notifyError } = useToast()
  const queryClient = useQueryClient()

  const info = useQuery({ queryKey: ['system', 'info'], queryFn: () => api.system.info() })
  const backups = useQuery({ queryKey: ['system', 'backups'], queryFn: () => api.system.backups() })
  const jobs = useQuery({ queryKey: ['system', 'jobs'], queryFn: () => api.system.jobs() })

  const createBackup = useMutation({
    mutationFn: () => api.system.createBackup(),
    onSuccess: (result) => {
      notify(`Backup creato: ${result.filename}`)
      void queryClient.invalidateQueries({ queryKey: ['system'] })
    },
    onError: notifyError,
  })

  const verify = useMutation({
    mutationFn: (deep: boolean) => api.system.verifyIntegrity(deep),
    onSuccess: (report) => {
      notify(
        report.healthy
          ? `Verifica completata: ${report.total_blobs} documenti integri.`
          : `Anomalie: ${report.missing_files.length} mancanti, ${report.corrupted_files.length} non verificabili.`,
        report.healthy ? 'success' : 'error',
      )
    },
    onError: notifyError,
  })

  const runJob = useMutation({
    mutationFn: (name: string) => api.system.runJob(name),
    onSuccess: (result) => {
      notify(result.detail, result.success ? 'success' : 'error')
      void queryClient.invalidateQueries({ queryKey: ['system', 'jobs'] })
    },
    onError: notifyError,
  })

  if (info.isLoading) return <SkeletonList rows={3} />

  return (
    <div className="space-y-4">
      {info.data && info.data.security.warnings.length > 0 ? (
        <Alert tone="warning" title="Avvisi di configurazione">
          <ul className="mt-1 list-inside list-disc space-y-0.5 text-xs">
            {info.data.security.warnings.map((warning, index) => (
              <li key={index}>{warning}</li>
            ))}
          </ul>
        </Alert>
      ) : null}

      {info.data ? (
        <Card>
          <CardHeader
            title="Stato del sistema"
            description={`${info.data.app.name} ${info.data.app.version}`}
          />
          <dl className="grid gap-4 p-4 sm:grid-cols-2 lg:grid-cols-3">
            <Detail label="Fuso orario" value={info.data.app.timezone} />
            <Detail label="URL pubblico" value={info.data.app.base_url} />
            <Detail
              label="Cifratura documenti"
              value={info.data.features.encryption_at_rest ? 'Attiva' : 'Disattivata'}
            />
            <Detail
              label="Impronta chiave master"
              value={info.data.security.master_key_fingerprint}
            />
            <Detail label="Documenti" value={String(info.data.counts.documents)} />
            <Detail
              label="Spazio occupato"
              value={formatBytes(info.data.storage.total_bytes)}
            />
            <Detail
              label="Spazio libero"
              value={formatBytes(info.data.storage.free_disk_bytes)}
            />
            <Detail
              label="Anteprime"
              value={info.data.features.previews ? 'Attive' : 'Disattivate'}
            />
            <Detail label="OCR" value={info.data.features.ocr ? 'Attivo' : 'Disattivato'} />
          </dl>
          <div className="border-t border-ink-200 px-4 py-3 dark:border-ink-800">
            <p className="text-xs text-ink-500 dark:text-ink-400">
              L’impronta della chiave master serve a verificare, dopo un restore, che la
              chiave sia la stessa con cui i documenti erano stati cifrati. Se cambia, i
              documenti cifrati non saranno più leggibili.
            </p>
          </div>
        </Card>
      ) : null}

      <Card>
        <CardHeader
          title="Backup e integrità"
          description="Dump del database e verifica dei file su disco"
        />
        <div className="flex flex-wrap gap-2 p-4">
          <Button
            variant="secondary"
            onClick={() => createBackup.mutate()}
            loading={createBackup.isPending}
            icon={<Database className="h-4 w-4" aria-hidden />}
          >
            Esegui backup del database
          </Button>
          <Button
            variant="secondary"
            onClick={() => verify.mutate(false)}
            loading={verify.isPending}
            icon={<RefreshCw className="h-4 w-4" aria-hidden />}
          >
            Verifica rapida
          </Button>
          <Button
            variant="secondary"
            onClick={() => verify.mutate(true)}
            loading={verify.isPending}
            icon={<ShieldCheck className="h-4 w-4" aria-hidden />}
          >
            Verifica approfondita
          </Button>
        </div>

        {backups.data && backups.data.length > 0 ? (
          <ul className="divide-y divide-ink-200 border-t border-ink-200 dark:divide-ink-800 dark:border-ink-800">
            {backups.data.slice(0, 8).map((backup) => (
              <li key={backup.filename} className="flex items-center gap-3 px-4 py-2.5">
                <HardDrive className="h-4 w-4 shrink-0 text-ink-400" aria-hidden />
                <span className="min-w-0 flex-1 truncate font-mono text-xs text-ink-700 dark:text-ink-300">
                  {backup.filename}
                </span>
                <span className="shrink-0 text-xs text-ink-500 dark:text-ink-400">
                  {formatBytes(backup.size_bytes)}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <div className="border-t border-ink-200 px-4 py-3 dark:border-ink-800">
            <p className="text-xs text-ink-500 dark:text-ink-400">
              Nessun dump presente. Il backup completo (database + documenti + configurazione)
              si esegue dall’host con <code>./scripts/backup.sh</code>.
            </p>
          </div>
        )}
      </Card>

      <Card>
        <CardHeader title="Job pianificati" description="Ultime esecuzioni" />
        <div className="flex flex-wrap gap-2 p-4">
          {[
            ['reminders', 'Promemoria'],
            ['cleanup', 'Pulizia'],
            ['integrity', 'Integrità'],
            ['smart_refresh', 'Smart home'],
          ].map(([name, label]) => (
            <Button
              key={name}
              variant="secondary"
              onClick={() => runJob.mutate(name)}
              loading={runJob.isPending}
              icon={<Play className="h-4 w-4" aria-hidden />}
            >
              {label}
            </Button>
          ))}
        </div>
        {jobs.data && jobs.data.length > 0 ? (
          <ul className="divide-y divide-ink-200 border-t border-ink-200 dark:divide-ink-800 dark:border-ink-800">
            {jobs.data.slice(0, 10).map((job) => (
              <li key={job.id} className="flex items-start gap-3 px-4 py-2.5">
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium text-ink-900 dark:text-ink-100">
                    {job.job_name}
                  </p>
                  <p className="text-xs text-ink-500 dark:text-ink-400">
                    {formatDateTime(job.started_at)} · {job.message ?? '—'}
                  </p>
                </div>
                <Badge
                  className={clsx(
                    'shrink-0',
                    job.status === 'success'
                      ? 'bg-positive-100 text-positive-700 dark:bg-positive-700/25 dark:text-positive-100'
                      : job.status === 'failed'
                        ? 'bg-danger-100 text-danger-700 dark:bg-danger-700/25 dark:text-danger-100'
                        : undefined,
                  )}
                >
                  {job.status}
                </Badge>
              </li>
            ))}
          </ul>
        ) : null}
      </Card>

      <AuditCard />
    </div>
  )
}

function AuditCard() {
  const { data, isLoading } = useQuery({
    queryKey: ['system', 'audit'],
    queryFn: () => api.system.audit({ page_size: 25 }),
  })

  return (
    <Card>
      <CardHeader
        title="Registro di audit"
        description="Accessi, caricamenti, download, export e modifiche ai permessi"
      />
      {isLoading ? (
        <SkeletonList rows={2} />
      ) : !data || data.items.length === 0 ? (
        <EmptyState
          icon={<UserCog className="h-6 w-6" aria-hidden />}
          title="Nessuna voce registrata"
        />
      ) : (
        <TableWrapper>
          <table className="w-full min-w-[560px] text-sm">
            <thead>
              <tr className="border-b border-ink-200 text-left text-xs uppercase text-ink-500 dark:border-ink-800">
                <th className="px-4 py-2 font-semibold">Quando</th>
                <th className="px-4 py-2 font-semibold">Chi</th>
                <th className="px-4 py-2 font-semibold">Azione</th>
                <th className="px-4 py-2 font-semibold">Dettaglio</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-ink-200 dark:divide-ink-800">
              {data.items.map((entry) => (
                <tr key={entry.id} className={entry.success ? undefined : 'bg-danger-50/50 dark:bg-danger-900/10'}>
                  <td className="whitespace-nowrap px-4 py-2 text-xs text-ink-600 dark:text-ink-400">
                    {formatDateTime(entry.created_at)}
                  </td>
                  <td className="px-4 py-2 text-xs text-ink-700 dark:text-ink-300">
                    {entry.user_email ?? '—'}
                  </td>
                  <td className="px-4 py-2 text-xs font-medium text-ink-900 dark:text-ink-100">
                    {entry.action}
                  </td>
                  <td className="px-4 py-2 text-xs text-ink-600 dark:text-ink-400">
                    {entry.summary ?? '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrapper>
      )}
      <div className="border-t border-ink-200 px-4 py-3 dark:border-ink-800">
        <p className="text-xs text-ink-500 dark:text-ink-400">
          Il registro non contiene mai il contenuto dei documenti né password: solo azione,
          entità coinvolta ed esito.
        </p>
      </div>
    </Card>
  )
}
