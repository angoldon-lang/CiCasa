/** Primitive di interfaccia condivise, accessibili e mobile-first. */

import { clsx } from 'clsx'
import { AlertCircle, CheckCircle2, Info, Loader2, X } from 'lucide-react'
import type { ReactNode } from 'react'
import { useEffect, useRef } from 'react'

// ------------------------------------------------------------------- bottoni
type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger'

interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant
  loading?: boolean
  icon?: ReactNode
  fullWidth?: boolean
}

const buttonVariants: Record<ButtonVariant, string> = {
  primary: 'btn-primary',
  secondary: 'btn-secondary',
  ghost: 'btn-ghost',
  danger: 'btn-danger',
}

export function Button({
  variant = 'primary',
  loading = false,
  icon,
  fullWidth = false,
  className,
  children,
  disabled,
  ...props
}: ButtonProps) {
  return (
    <button
      className={clsx(buttonVariants[variant], fullWidth && 'w-full', className)}
      disabled={disabled || loading}
      {...props}
    >
      {loading ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : icon}
      {children}
    </button>
  )
}

// -------------------------------------------------------------------- schede
export function Card({
  children,
  className,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div className={clsx('card', className)} {...props}>
      {children}
    </div>
  )
}

export function CardHeader({
  title,
  description,
  action,
}: {
  title: ReactNode
  description?: ReactNode
  action?: ReactNode
}) {
  return (
    <div className="flex items-start justify-between gap-3 border-b border-ink-200 px-4 py-3 dark:border-ink-800">
      <div className="min-w-0">
        <h2 className="truncate text-base font-semibold text-ink-900 dark:text-ink-50">{title}</h2>
        {description ? (
          <p className="mt-0.5 text-sm text-ink-600 dark:text-ink-400">{description}</p>
        ) : null}
      </div>
      {action ? <div className="shrink-0">{action}</div> : null}
    </div>
  )
}

// ------------------------------------------------------------------- etichette
export function Badge({
  children,
  className,
}: {
  children: ReactNode
  className?: string
}) {
  return (
    <span
      className={clsx(
        'chip bg-ink-100 text-ink-700 dark:bg-ink-800 dark:text-ink-300',
        className,
      )}
    >
      {children}
    </span>
  )
}

// -------------------------------------------------------------- stati vuoti
export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon?: ReactNode
  title: string
  description?: string
  action?: ReactNode
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 px-6 py-12 text-center">
      {icon ? (
        <div className="rounded-2xl bg-ink-100 p-3 text-ink-500 dark:bg-ink-800 dark:text-ink-400">
          {icon}
        </div>
      ) : null}
      <div>
        <h3 className="text-base font-semibold text-ink-900 dark:text-ink-100">{title}</h3>
        {description ? (
          <p className="mx-auto mt-1 max-w-sm text-sm text-ink-600 dark:text-ink-400">
            {description}
          </p>
        ) : null}
      </div>
      {action}
    </div>
  )
}

// ------------------------------------------------------------------ caricamento
export function Spinner({ label = 'Caricamento…' }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2 py-10 text-ink-600 dark:text-ink-400">
      <Loader2 className="h-5 w-5 animate-spin" aria-hidden />
      <span className="text-sm">{label}</span>
    </div>
  )
}

export function SkeletonList({ rows = 3 }: { rows?: number }) {
  return (
    <div className="space-y-3" aria-hidden>
      {Array.from({ length: rows }).map((_, index) => (
        <div key={index} className="card p-4">
          <div className="skeleton h-4 w-1/3" />
          <div className="skeleton mt-3 h-3 w-2/3" />
        </div>
      ))}
    </div>
  )
}

// ------------------------------------------------------------------- avvisi
type AlertTone = 'info' | 'success' | 'warning' | 'error'

const alertTones: Record<AlertTone, { classes: string; icon: ReactNode }> = {
  info: {
    classes: 'bg-brand-50 text-brand-800 dark:bg-brand-900/30 dark:text-brand-100',
    icon: <Info className="h-4 w-4 shrink-0" aria-hidden />,
  },
  success: {
    classes: 'bg-positive-50 text-positive-700 dark:bg-positive-700/20 dark:text-positive-100',
    icon: <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden />,
  },
  warning: {
    classes: 'bg-caution-50 text-caution-700 dark:bg-caution-700/20 dark:text-caution-100',
    icon: <AlertCircle className="h-4 w-4 shrink-0" aria-hidden />,
  },
  error: {
    classes: 'bg-danger-50 text-danger-700 dark:bg-danger-700/20 dark:text-danger-100',
    icon: <AlertCircle className="h-4 w-4 shrink-0" aria-hidden />,
  },
}

export function Alert({
  tone = 'info',
  title,
  children,
  onDismiss,
}: {
  tone?: AlertTone
  title?: string
  children?: ReactNode
  onDismiss?: () => void
}) {
  const { classes, icon } = alertTones[tone]
  return (
    <div
      className={clsx('flex items-start gap-2.5 rounded-xl px-3.5 py-3 text-sm', classes)}
      role={tone === 'error' ? 'alert' : 'status'}
    >
      {icon}
      <div className="min-w-0 flex-1">
        {title ? <p className="font-semibold">{title}</p> : null}
        {children ? <div className={clsx(title && 'mt-0.5')}>{children}</div> : null}
      </div>
      {onDismiss ? (
        <button
          type="button"
          onClick={onDismiss}
          className="shrink-0 rounded p-0.5 hover:bg-black/5 dark:hover:bg-white/10"
          aria-label="Chiudi avviso"
        >
          <X className="h-4 w-4" aria-hidden />
        </button>
      ) : null}
    </div>
  )
}

// -------------------------------------------------------------------- campi
interface FieldProps {
  label: string
  htmlFor?: string
  hint?: string
  error?: string
  required?: boolean
  children: ReactNode
}

export function Field({ label, htmlFor, hint, error, required, children }: FieldProps) {
  return (
    <div>
      <label className="label" htmlFor={htmlFor}>
        {label}
        {required ? <span className="ml-0.5 text-danger-600">*</span> : null}
      </label>
      {children}
      {hint && !error ? (
        <p className="mt-1 text-xs text-ink-500 dark:text-ink-400">{hint}</p>
      ) : null}
      {error ? (
        <p className="mt-1 text-xs text-danger-600 dark:text-danger-400" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  )
}

export function Input(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={clsx('input', props.className)} />
}

export function Select(props: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return <select {...props} className={clsx('input', props.className)} />
}

export function Textarea(props: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...props} className={clsx('input min-h-[88px]', props.className)} />
}

// ------------------------------------------------------------------- modale
export function Modal({
  open,
  onClose,
  title,
  description,
  children,
  footer,
  size = 'md',
}: {
  open: boolean
  onClose: () => void
  title: string
  description?: string
  children: ReactNode
  footer?: ReactNode
  size?: 'sm' | 'md' | 'lg'
}) {
  const panelRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', onKeyDown)
    // Blocca lo scorrimento della pagina sottostante mentre la modale e' aperta.
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    panelRef.current?.focus()
    return () => {
      document.removeEventListener('keydown', onKeyDown)
      document.body.style.overflow = previousOverflow
    }
  }, [open, onClose])

  if (!open) return null

  const widths = { sm: 'max-w-sm', md: 'max-w-lg', lg: 'max-w-3xl' }

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-ink-950/50 p-0 sm:items-center sm:p-4"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <div
        ref={panelRef}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className={clsx(
          'max-h-[92dvh] w-full overflow-y-auto rounded-t-2xl bg-white shadow-lift animate-slide-up',
          'sm:rounded-2xl dark:bg-ink-900',
          widths[size],
        )}
        style={{ paddingBottom: 'env(safe-area-inset-bottom)' }}
      >
        <div className="sticky top-0 z-10 flex items-start justify-between gap-3 border-b border-ink-200 bg-white px-4 py-3 dark:border-ink-800 dark:bg-ink-900">
          <div className="min-w-0">
            <h2 className="text-base font-semibold text-ink-900 dark:text-ink-50">{title}</h2>
            {description ? (
              <p className="mt-0.5 text-sm text-ink-600 dark:text-ink-400">{description}</p>
            ) : null}
          </div>
          <button
            type="button"
            onClick={onClose}
            className="min-h-touch min-w-touch shrink-0 rounded-xl p-2 text-ink-500 hover:bg-ink-100 dark:hover:bg-ink-800"
            aria-label="Chiudi"
          >
            <X className="h-5 w-5" aria-hidden />
          </button>
        </div>
        <div className="px-4 py-4">{children}</div>
        {footer ? (
          <div className="sticky bottom-0 flex justify-end gap-2 border-t border-ink-200 bg-white px-4 py-3 dark:border-ink-800 dark:bg-ink-900">
            {footer}
          </div>
        ) : null}
      </div>
    </div>
  )
}

// ------------------------------------------------------------- conferma azione
export function ConfirmDialog({
  open,
  title,
  message,
  confirmLabel = 'Conferma',
  destructive = false,
  loading = false,
  onConfirm,
  onCancel,
}: {
  open: boolean
  title: string
  message: string
  confirmLabel?: string
  destructive?: boolean
  loading?: boolean
  onConfirm: () => void
  onCancel: () => void
}) {
  return (
    <Modal
      open={open}
      onClose={onCancel}
      title={title}
      size="sm"
      footer={
        <>
          <Button variant="secondary" onClick={onCancel}>
            Annulla
          </Button>
          <Button
            variant={destructive ? 'danger' : 'primary'}
            onClick={onConfirm}
            loading={loading}
          >
            {confirmLabel}
          </Button>
        </>
      }
    >
      <p className="text-sm text-ink-700 dark:text-ink-300">{message}</p>
    </Modal>
  )
}

// ------------------------------------------------------------------- avatar
export function Avatar({
  name,
  color,
  size = 'md',
}: {
  name: string
  color?: string | null
  size?: 'sm' | 'md' | 'lg'
}) {
  const sizes = {
    sm: 'h-8 w-8 text-xs',
    md: 'h-10 w-10 text-sm',
    lg: 'h-14 w-14 text-lg',
  }
  const letters = name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? '')
    .join('')

  return (
    <span
      className={clsx(
        'inline-flex shrink-0 items-center justify-center rounded-full font-semibold text-white',
        sizes[size],
      )}
      style={{ backgroundColor: color ?? '#6c757d' }}
      aria-hidden
    >
      {letters}
    </span>
  )
}

// ------------------------------------------------------------------ tabelle
export function TableWrapper({ children }: { children: ReactNode }) {
  // Le tabelle larghe scorrono nel proprio contenitore: la pagina non deve
  // mai avere una barra di scorrimento orizzontale su mobile.
  return <div className="-mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0">{children}</div>
}
