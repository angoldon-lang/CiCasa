import { KeyRound, LockKeyhole, ShieldCheck } from 'lucide-react'
import { useState } from 'react'

import { Alert, Button, Field, Input } from '@/components/ui'
import { useAuth } from '@/hooks/useAuth'
import { ApiError } from '@/lib/api'

export function LoginPage() {
  const { login, loginWithPin } = useAuth()
  const [mode, setMode] = useState<'password' | 'pin'>('password')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [pin, setPin] = useState('')
  const [totpCode, setTotpCode] = useState('')
  const [requiresTotp, setRequiresTotp] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault()
    setError(null)
    setSubmitting(true)
    try {
      if (mode === 'pin') {
        await loginWithPin(pin)
      } else {
        await login(email, password, totpCode || undefined)
      }
    } catch (caught) {
      if (caught instanceof ApiError) {
        // Il backend segnala con un header quando manca il secondo fattore.
        if (caught.status === 401 && caught.message.includes('due fattori')) {
          setRequiresTotp(true)
          setError('Inserire il codice dell’app di autenticazione.')
        } else {
          setError(caught.message)
        }
      } else {
        setError('Accesso non riuscito. Riprovare.')
      }
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div
      className="flex min-h-dvh items-center justify-center bg-ink-50 px-4 py-10 dark:bg-ink-950"
      style={{
        paddingTop: 'max(2.5rem, env(safe-area-inset-top))',
        paddingBottom: 'max(2.5rem, env(safe-area-inset-bottom))',
      }}
    >
      <div className="w-full max-w-sm">
        <div className="mb-8 flex flex-col items-center text-center">
          <img src="/icons/icon.svg" alt="" className="h-16 w-16 rounded-2xl shadow-lift" />
          <h1 className="mt-4 text-2xl font-bold text-ink-900 dark:text-ink-50">CiCasa</h1>
          <p className="mt-1 text-sm text-ink-600 dark:text-ink-400">
            Casa, famiglia e documenti in un unico posto
          </p>
        </div>

        <form onSubmit={handleSubmit} className="card space-y-4 p-5">
          {error ? <Alert tone="error">{error}</Alert> : null}

          {mode === 'password' ? (
            <>
              <Field label="Indirizzo email" htmlFor="email" required>
                <Input
                  id="email"
                  type="email"
                  autoComplete="username"
                  inputMode="email"
                  autoCapitalize="none"
                  autoCorrect="off"
                  required
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  placeholder="nome@esempio.it"
                />
              </Field>

              <Field label="Password" htmlFor="password" required>
                <Input
                  id="password"
                  type="password"
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                />
              </Field>

              {requiresTotp ? (
                <Field
                  label="Codice di verifica"
                  htmlFor="totp"
                  hint="Sei cifre dall’app di autenticazione"
                  required
                >
                  <Input
                    id="totp"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    maxLength={6}
                    pattern="[0-9]{6}"
                    value={totpCode}
                    onChange={(event) => setTotpCode(event.target.value.replace(/\D/g, ''))}
                  />
                </Field>
              ) : null}
            </>
          ) : (
            <Field
              label="PIN rapido"
              htmlFor="pin"
              hint="Disponibile solo su un dispositivo già usato per accedere"
              required
            >
              <Input
                id="pin"
                type="password"
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={12}
                value={pin}
                onChange={(event) => setPin(event.target.value.replace(/\D/g, ''))}
              />
            </Field>
          )}

          <Button
            type="submit"
            fullWidth
            loading={submitting}
            icon={<LockKeyhole className="h-4 w-4" aria-hidden />}
          >
            Accedi
          </Button>

          <button
            type="button"
            onClick={() => {
              setMode(mode === 'password' ? 'pin' : 'password')
              setError(null)
            }}
            className="flex min-h-touch w-full items-center justify-center gap-2 text-sm font-medium text-brand-600 hover:underline dark:text-brand-400"
          >
            <KeyRound className="h-4 w-4" aria-hidden />
            {mode === 'password' ? 'Usa il PIN rapido' : 'Usa email e password'}
          </button>
        </form>

        <p className="mt-6 flex items-start justify-center gap-2 px-2 text-center text-xs text-ink-500 dark:text-ink-400">
          <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
          <span>
            I dati restano sul server di casa. Nessuna informazione viene inviata a servizi esterni.
          </span>
        </p>
      </div>
    </div>
  )
}
