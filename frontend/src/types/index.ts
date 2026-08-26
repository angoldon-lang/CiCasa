/** Tipi condivisi, allineati agli schemi Pydantic del backend. */

export type UserRole = 'admin' | 'adult' | 'reader' | 'minor' | 'tech_guest'
export type Permission = 'read' | 'upload' | 'edit' | 'export' | 'delete'
export type DataClass = 'public_home' | 'personal' | 'financial' | 'health'
export type FamilyRole = 'adult' | 'child' | 'other'
export type PropertyType = 'primary' | 'secondary' | 'rented' | 'investment' | 'other'
export type UtilityType =
  | 'electricity' | 'gas' | 'water' | 'internet' | 'phone' | 'waste' | 'heating' | 'other'
export type PaymentStatus = 'unpaid' | 'paid' | 'scheduled' | 'overdue' | 'disputed'
export type CondoItemType = 'installment' | 'minutes' | 'assembly' | 'communication' | 'other'
export type DeviceCategory =
  | 'tv' | 'fridge' | 'washing_machine' | 'dishwasher' | 'oven' | 'boiler'
  | 'air_conditioner' | 'router' | 'alarm' | 'computer' | 'photovoltaic' | 'other'
export type DeadlineStatus = 'open' | 'completed' | 'postponed' | 'cancelled'
export type DeadlineSeverity = 'info' | 'warning' | 'urgent'
export type DeadlineSource =
  | 'manual' | 'utility' | 'condo' | 'device' | 'document' | 'tax' | 'maintenance'
export type RecurrenceRule = 'none' | 'monthly' | 'quarterly' | 'biannual' | 'annual' | 'custom'
export type TaxCollectionStatus = 'open' | 'in_review' | 'ready' | 'submitted' | 'archived'
export type TaxVerificationStatus = 'to_check' | 'valid' | 'excluded' | 'duplicate'
export type TaxDocumentKind =
  | 'pdf' | 'photo' | 'receipt' | 'invoice' | 'cu' | 'f24' | 'declaration' | 'other'
export type NotificationChannel = 'in_app' | 'email' | 'telegram' | 'web_push'
export type ExportStatus = 'pending' | 'running' | 'completed' | 'failed' | 'expired'
export type MaintenanceStatus = 'planned' | 'done' | 'skipped'

export interface Page<T> {
  items: T[]
  total: number
  page: number
  page_size: number
  pages: number
}

export interface Message {
  detail: string
}

export interface OperationResult {
  success: boolean
  detail: string
  affected: number
}

export interface User {
  id: number
  email: string
  full_name: string
  role: UserRole
  is_active: boolean
  family_member_id: number | null
  totp_enabled: boolean
  last_login_at: string | null
  created_at: string
}

export interface SessionInfo {
  user: User
  permissions: Permission[]
  data_classes: DataClass[]
  has_pin: boolean
  unread_notifications: number
  expires_at: string
}

export interface FamilyMember {
  id: number
  first_name: string
  last_name: string
  display_name: string
  birth_date: string | null
  family_role: FamilyRole
  email: string | null
  phone: string | null
  avatar_color: string | null
  notes: string | null
  is_active: boolean
  tax_code_hint: string | null
  has_account: boolean
  created_at: string
}

export interface FamilyMemberDetail extends FamilyMember {
  document_count: number
  open_deadlines: number
  tax_years: number[]
}

export interface Property {
  id: number
  name: string
  property_type: PropertyType
  street: string | null
  postal_code: string | null
  city: string | null
  province: string | null
  country: string
  full_address: string
  admin_name: string | null
  admin_email: string | null
  admin_phone: string | null
  admin_pec: string | null
  color: string | null
  notes: string | null
  is_archived: boolean
  created_at: string
}

export interface PropertyDetail extends Property {
  occupants: { member_id: number; relation: string; display_name: string | null }[]
  device_count: number
  document_count: number
  open_deadlines: number
  year_utilities_cost: string
}

export interface UtilityBill {
  id: number
  property_id: number
  contract_id: number | null
  document_id: number | null
  utility_type: UtilityType
  supplier: string | null
  invoice_number: string | null
  period_start: string | null
  period_end: string | null
  issue_date: string | null
  due_date: string | null
  amount: string
  consumption: string | null
  consumption_unit: string | null
  payment_status: PaymentStatus
  paid_at: string | null
  notes: string | null
  created_at: string
}

export interface CondoItem {
  id: number
  property_id: number
  document_id: number | null
  item_type: CondoItemType
  title: string
  description: string | null
  amount: string | null
  due_date: string | null
  event_date: string | null
  fiscal_year: number | null
  payment_status: PaymentStatus
  paid_at: string | null
  created_at: string
}

export interface Device {
  id: number
  property_id: number
  name: string
  room: string | null
  category: DeviceCategory
  brand: string | null
  model: string | null
  serial_number: string | null
  purchase_date: string | null
  purchase_price: string | null
  vendor: string | null
  warranty_months: number | null
  warranty_expires_at: string | null
  extended_warranty_expires_at: string | null
  is_smart: boolean
  is_disposed: boolean
  notes: string | null
  created_at: string
}

export interface Maintenance {
  id: number
  device_id: number
  title: string
  scheduled_for: string | null
  performed_at: string | null
  status: MaintenanceStatus
  cost: string | null
  technician: string | null
  notes: string | null
  recurrence_months: number | null
}

export interface DeviceDetail extends Device {
  documents: { id: number; document_id: number; role: string; title: string | null }[]
  maintenances: Maintenance[]
  integration: SmartIntegration | null
  warranty_days_left: number | null
}

export interface SmartIntegration {
  id: number
  device_id: number
  provider: string
  entity_id: string | null
  mqtt_topic: string | null
  api_endpoint: string | null
  last_state: string | null
  last_attributes: Record<string, unknown> | null
  last_seen_at: string | null
}

export interface Tag {
  id: number
  name: string
  slug: string
  color: string | null
}

export interface CategoryNode {
  id: number
  name: string
  slug: string
  path: string
  depth: number
  parent_id: number | null
  icon: string | null
  data_class: DataClass
  is_system: boolean
  document_count: number
  total_document_count: number
  children: CategoryNode[]
}

export interface DocumentFile {
  original_filename: string
  mime_type: string
  size_bytes: number
  sha256: string
  is_encrypted: boolean
  has_preview: boolean
}

export interface CiDocument {
  id: number
  uid: string
  title: string
  description: string | null
  category_id: number | null
  category_path: string | null
  property_id: number | null
  property_name: string | null
  owner_member_id: number | null
  owner_member_name: string | null
  document_date: string | null
  fiscal_year: number | null
  amount: string | null
  issuer: string | null
  data_class: DataClass
  version: number
  is_archived: boolean
  is_duplicate: boolean
  ocr_status: string
  tags: Tag[]
  file: DocumentFile | null
  created_at: string
  updated_at: string
}

export interface UploadResult {
  document: CiDocument
  duplicate_of: number | null
  warning: string | null
}

export interface Deadline {
  id: number
  title: string
  description: string | null
  due_date: string
  status: DeadlineStatus
  severity: DeadlineSeverity
  effective_severity: DeadlineSeverity | null
  days_left: number | null
  source_type: DeadlineSource
  source_id: number | null
  auto_generated: boolean
  property_id: number | null
  property_name: string | null
  member_id: number | null
  member_name: string | null
  document_id: number | null
  assignee_id: number | null
  amount: string | null
  recurrence: RecurrenceRule
  recurrence_interval_days: number | null
  recurrence_until: string | null
  reminder_offsets: number[]
  completed_at: string | null
  created_at: string
}

export interface CalendarBucket {
  label: string
  from_days: number
  to_days: number | null
  count: number
  total_amount: string
  items: Deadline[]
}

export interface DeadlineCalendar {
  reference_date: string
  overdue: Deadline[]
  buckets: CalendarBucket[]
  total_open: number
}

export interface TaxCategory {
  id: number
  code: string
  name: string
  description: string | null
  is_deductible: boolean
  is_system: boolean
  is_active: boolean
  folder_name: string
}

export interface TaxYear {
  id: number
  member_id: number
  member_name: string | null
  year: number
  status: TaxCollectionStatus
  accountant_name: string | null
  notes: string | null
  submitted_at: string | null
  document_count: number
  to_verify_count: number
  total_amount: string
  created_at: string
}

export interface TaxDocument {
  id: number
  tax_year_id: number
  category_id: number
  category_code: string | null
  category_name: string | null
  document_id: number
  document_title: string | null
  kind: TaxDocumentKind
  document_date: string | null
  amount: string | null
  issuer: string | null
  is_deductible: boolean
  verification_status: TaxVerificationStatus
  accountant_notes: string | null
  created_at: string
}

export interface TaxYearDetail extends TaxYear {
  documents: TaxDocument[]
  by_category: Record<string, { code: string; count: number; total: string; to_verify: number }>
  last_export: ExportJob | null
}

export interface ExportPreviewRow {
  tax_document_id: number
  document_id: number
  title: string
  category_code: string
  category_name: string
  document_date: string | null
  amount: string | null
  issuer: string | null
  verification_status: TaxVerificationStatus
}

export interface ExportPreview {
  tax_year_id: number
  year: number
  member_name: string
  status: string
  included: ExportPreviewRow[]
  excluded: ExportPreviewRow[]
  included_count: number
  excluded_count: number
  totals_by_category: Record<string, string>
  total_amount: string
}

export interface ExportJob {
  id: number
  uid: string
  tax_year_id: number | null
  member_id: number | null
  member_name: string | null
  year: number
  status: ExportStatus
  filename: string | null
  size_bytes: number | null
  sha256: string | null
  document_count: number
  excluded_count: number
  total_amount: string | null
  summary: Record<string, unknown> | null
  error_message: string | null
  completed_at: string | null
  expires_at: string | null
  created_at: string
}

export interface QuickStat {
  label: string
  value: string
  delta_percent: number | null
  trend: 'up' | 'down' | 'flat' | null
  hint: string | null
}

export interface HomeOverview {
  generated_at: string
  stats: QuickStat[]
  deadlines_30: Deadline[]
  deadlines_60: Deadline[]
  deadlines_90: Deadline[]
  overdue: Deadline[]
  recent_documents: CiDocument[]
  expiring_warranties: Deadline[]
  utilities_current_month: string
  utilities_previous_month: string
  utilities_delta_percent: number | null
  unpaid_bills_count: number
  unpaid_bills_amount: string
  incomplete_tax_years: {
    tax_year_id: number
    member_id: number
    member_name: string
    year: number
    status: string
    document_count: number
    to_verify: number
  }[]
  unread_notifications: number
}

export interface MonthlyPoint {
  period: string
  amount: string
  consumption: string | null
  count: number
}

export interface SeriesByKey {
  key: string
  label: string
  total: string
  points: MonthlyPoint[]
}

export interface UtilityAnalytics {
  period_from: string
  period_to: string
  total_amount: string
  average_monthly: string
  by_month: MonthlyPoint[]
  by_utility_type: SeriesByKey[]
  by_property: SeriesByKey[]
  by_supplier: SeriesByKey[]
  anomalies: {
    bill_id: number
    property_id: number
    property_name: string
    utility_type: UtilityType
    period: string | null
    amount: string
    average: string
    increase_percent: number
  }[]
  missing_periods: {
    property_id: number
    property_name: string
    utility_type: UtilityType
    missing_periods: string[]
  }[]
}

export interface DocumentAnalytics {
  total: number
  by_month: MonthlyPoint[]
  by_category: SeriesByKey[]
  by_data_class: Record<string, number>
  missing_metadata: number
  to_verify: number
  duplicates: number
  storage_bytes: number
  storage_by_kind: Record<string, number>
  recent: CiDocument[]
}

export interface TaxAnalytics {
  year: number
  by_member: {
    member_id: number
    member_name: string
    tax_year_id: number
    status: string
    document_count: number
    to_verify: number
    total_amount: string
  }[]
  by_category: SeriesByKey[]
  total_amount: string
  to_verify: number
  collection_status: Record<string, number>
  last_export: Record<string, unknown> | null
}

export interface DeadlineAnalytics {
  open_total: number
  overdue_total: number
  by_severity: Record<string, number>
  by_source: Record<string, number>
  by_month: MonthlyPoint[]
  completion_rate_90d: number
}

export interface AppNotification {
  id: number
  channel: NotificationChannel
  status: string
  title: string
  body: string
  link: string | null
  severity: DeadlineSeverity
  deadline_id: number | null
  sent_at: string | null
  read_at: string | null
  created_at: string
}

export interface NotificationPreference {
  in_app_enabled: boolean
  email_enabled: boolean
  telegram_enabled: boolean
  web_push_enabled: boolean
  email_address: string | null
  telegram_chat_id: string | null
  default_reminder_offsets: number[]
  quiet_hours_start: string | null
  quiet_hours_end: string | null
}

export interface SystemInfo {
  app: { name: string; version: string; environment: string; timezone: string; base_url: string }
  features: Record<string, boolean>
  limits: Record<string, number>
  storage: Record<string, number>
  counts: Record<string, number>
  security: { master_key_fingerprint: string; warnings: string[] }
}

export interface SmartDevice {
  device_id: number
  name: string
  room: string | null
  property_id: number
  category: DeviceCategory
  provider: string | null
  entity_id: string | null
  state: string | null
  online: boolean
  last_seen_at: string | null
  metrics: {
    temperature: number | null
    humidity: number | null
    battery: number | null
    power: number | null
    unit: string | null
  }
}

export interface AuditEntry {
  id: number
  created_at: string
  user_email: string | null
  action: string
  entity_type: string | null
  entity_id: number | null
  summary: string | null
  success: boolean
  ip_address: string | null
  details: Record<string, unknown> | null
}
