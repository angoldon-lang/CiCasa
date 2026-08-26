/** Formattazione localizzata in italiano. */

import type {
  CondoItemType, DataClass, DeadlineSeverity, DeadlineSource, DeviceCategory, FamilyRole,
  PaymentStatus, Permission, PropertyType, TaxCollectionStatus, TaxVerificationStatus,
  UserRole, UtilityType,
} from '@/types'

const currencyFormatter = new Intl.NumberFormat('it-IT', {
  style: 'currency',
  currency: 'EUR',
})

const numberFormatter = new Intl.NumberFormat('it-IT', { maximumFractionDigits: 2 })

export function formatCurrency(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === '') return '—'
  const amount = typeof value === 'string' ? Number.parseFloat(value) : value
  return Number.isFinite(amount) ? currencyFormatter.format(amount) : '—'
}

export function formatNumber(value: string | number | null | undefined, unit?: string | null): string {
  if (value === null || value === undefined || value === '') return '—'
  const amount = typeof value === 'string' ? Number.parseFloat(value) : value
  if (!Number.isFinite(amount)) return '—'
  return unit ? `${numberFormatter.format(amount)} ${unit}` : numberFormatter.format(amount)
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleDateString('it-IT', { day: '2-digit', month: '2-digit', year: 'numeric' })
}

export function formatDateLong(value: string | null | undefined): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleDateString('it-IT', { day: 'numeric', month: 'long', year: 'numeric' })
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleString('it-IT', {
    day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit',
  })
}

/** Etichetta relativa ("fra 3 giorni", "scaduta da 2 giorni"). */
export function formatRelativeDays(days: number | null | undefined): string {
  if (days === null || days === undefined) return ''
  if (days < -1) return `scaduta da ${Math.abs(days)} giorni`
  if (days === -1) return 'scaduta ieri'
  if (days === 0) return 'scade oggi'
  if (days === 1) return 'scade domani'
  if (days < 30) return `fra ${days} giorni`
  const months = Math.round(days / 30)
  return months === 1 ? 'fra circa un mese' : `fra circa ${months} mesi`
}

export function formatBytes(bytes: number | null | undefined): string {
  if (!bytes) return '0 B'
  const units = ['B', 'kB', 'MB', 'GB', 'TB']
  const index = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1)
  return `${numberFormatter.format(bytes / 1024 ** index)} ${units[index]}`
}

export function formatMonth(period: string): string {
  const [year, month] = period.split('-')
  const date = new Date(Number(year), Number(month) - 1, 1)
  return date.toLocaleDateString('it-IT', { month: 'short', year: '2-digit' })
}

export function formatPercent(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—'
  const sign = value > 0 ? '+' : ''
  return `${sign}${numberFormatter.format(value)}%`
}

// ------------------------------------------------------------------ etichette
export const userRoleLabels: Record<UserRole, string> = {
  admin: 'Amministratore',
  adult: 'Adulto',
  reader: 'Lettore',
  minor: 'Minore',
  tech_guest: 'Ospite tecnico',
}

export const familyRoleLabels: Record<FamilyRole, string> = {
  adult: 'Adulto',
  child: 'Figlio/a',
  other: 'Altro',
}

export const propertyTypeLabels: Record<PropertyType, string> = {
  primary: 'Prima casa',
  secondary: 'Seconda casa',
  rented: 'In affitto',
  investment: 'Investimento',
  other: 'Altro',
}

export const utilityTypeLabels: Record<UtilityType, string> = {
  electricity: 'Energia elettrica',
  gas: 'Gas',
  water: 'Acqua',
  internet: 'Internet e fibra',
  phone: 'Telefonia',
  waste: 'Rifiuti / TARI',
  heating: 'Riscaldamento',
  other: 'Altra utenza',
}

export const utilityUnits: Record<UtilityType, string> = {
  electricity: 'kWh',
  gas: 'Smc',
  water: 'mc',
  internet: 'GB',
  phone: 'min',
  waste: 'kg',
  heating: 'kWh',
  other: '',
}

export const paymentStatusLabels: Record<PaymentStatus, string> = {
  unpaid: 'Da pagare',
  paid: 'Pagata',
  scheduled: 'Programmata',
  overdue: 'Scaduta',
  disputed: 'Contestata',
}

export const condoItemTypeLabels: Record<CondoItemType, string> = {
  installment: 'Rata condominiale',
  minutes: 'Verbale assemblea',
  assembly: 'Convocazione assemblea',
  communication: 'Comunicazione',
  other: 'Altro',
}

export const deviceCategoryLabels: Record<DeviceCategory, string> = {
  tv: 'Televisore',
  fridge: 'Frigorifero',
  washing_machine: 'Lavatrice',
  dishwasher: 'Lavastoviglie',
  oven: 'Forno',
  boiler: 'Caldaia',
  air_conditioner: 'Climatizzatore',
  router: 'Router',
  alarm: 'Antifurto',
  computer: 'Computer',
  photovoltaic: 'Fotovoltaico',
  other: 'Altro',
}

export const permissionLabels: Record<Permission, string> = {
  read: 'Consultazione',
  upload: 'Caricamento',
  edit: 'Modifica',
  export: 'Export',
  delete: 'Eliminazione',
}

export const dataClassLabels: Record<DataClass, string> = {
  public_home: 'Pubblico domestico',
  personal: 'Personale',
  financial: 'Finanziario',
  health: 'Sanitario',
}

export const deadlineSourceLabels: Record<DeadlineSource, string> = {
  manual: 'Manuale',
  utility: 'Utenze',
  condo: 'Condominio',
  device: 'Inventario',
  document: 'Documenti',
  tax: 'Fiscale',
  maintenance: 'Manutenzione',
}

export const severityLabels: Record<DeadlineSeverity, string> = {
  info: 'Informativa',
  warning: 'Attenzione',
  urgent: 'Urgente',
}

export const taxStatusLabels: Record<TaxCollectionStatus, string> = {
  open: 'Raccolta aperta',
  in_review: 'In revisione',
  ready: 'Pronta',
  submitted: 'Inviata',
  archived: 'Archiviata',
}

export const verificationLabels: Record<TaxVerificationStatus, string> = {
  to_check: 'Da controllare',
  valid: 'Valido',
  excluded: 'Escluso',
  duplicate: 'Duplicato',
}

/** Colori Tailwind coerenti con la severita' di una scadenza. */
export function severityClasses(severity: DeadlineSeverity | null | undefined): string {
  switch (severity) {
    case 'urgent':
      return 'bg-danger-100 text-danger-700 dark:bg-danger-700/25 dark:text-danger-100'
    case 'warning':
      return 'bg-caution-100 text-caution-700 dark:bg-caution-700/25 dark:text-caution-100'
    default:
      return 'bg-brand-100 text-brand-700 dark:bg-brand-700/25 dark:text-brand-100'
  }
}

export function paymentStatusClasses(status: PaymentStatus): string {
  switch (status) {
    case 'paid':
      return 'bg-positive-100 text-positive-700 dark:bg-positive-700/25 dark:text-positive-100'
    case 'overdue':
    case 'disputed':
      return 'bg-danger-100 text-danger-700 dark:bg-danger-700/25 dark:text-danger-100'
    case 'scheduled':
      return 'bg-brand-100 text-brand-700 dark:bg-brand-700/25 dark:text-brand-100'
    default:
      return 'bg-caution-100 text-caution-700 dark:bg-caution-700/25 dark:text-caution-100'
  }
}

/** Colore stabile derivato dal nome, per gli avatar senza immagine. */
export function colorFromName(name: string): string {
  const palette = ['#2563eb', '#7c3aed', '#0d9488', '#ea580c', '#db2777', '#0891b2', '#65a30d']
  let hash = 0
  for (let i = 0; i < name.length; i += 1) hash = (hash * 31 + name.charCodeAt(i)) >>> 0
  return palette[hash % palette.length]
}

export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? '')
    .join('')
}

/** Concorda il numero con il sostantivo: `plural(1, 'raccolta', 'raccolte')`. */
export function plural(count: number, singular: string, many: string): string {
  return `${count} ${count === 1 ? singular : many}`
}
