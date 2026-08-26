/**
 * Client HTTP verso l'API CiCasa.
 *
 * L'autenticazione viaggia su cookie `HttpOnly`: nessun token e' mai salvato
 * in `localStorage`, dove sarebbe leggibile da qualunque script.
 */

import type {
  AppNotification, AuditEntry, CategoryNode, CiDocument, CondoItem, Deadline,
  DeadlineAnalytics, DeadlineCalendar, Device, DeviceDetail, DocumentAnalytics,
  ExportJob, ExportPreview, FamilyMember, FamilyMemberDetail, HomeOverview, Maintenance,
  Message, NotificationPreference, OperationResult, Page, Property, PropertyDetail,
  SessionInfo, SmartDevice, SystemInfo, Tag, TaxAnalytics, TaxCategory, TaxDocument,
  TaxYear, TaxYearDetail, User, UtilityAnalytics, UtilityBill,
} from '@/types'

const BASE = '/api'

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public details?: unknown,
  ) {
    super(message)
    this.name = 'ApiError'
  }

  /** La sessione e' scaduta o assente: va mostrata la schermata di accesso. */
  get isUnauthorized(): boolean {
    return this.status === 401
  }

  get isForbidden(): boolean {
    return this.status === 403
  }
}

type QueryValue = string | number | boolean | null | undefined | (string | number)[]

function buildQuery(params?: Record<string, QueryValue>): string {
  if (!params) return ''
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '') continue
    if (Array.isArray(value)) {
      value.forEach((entry) => search.append(key, String(entry)))
    } else {
      search.append(key, String(value))
    }
  }
  const query = search.toString()
  return query ? `?${query}` : ''
}

async function request<T>(
  path: string,
  options: RequestInit & { params?: Record<string, QueryValue> } = {},
): Promise<T> {
  const { params, ...init } = options
  let response: Response

  try {
    response = await fetch(`${BASE}${path}${buildQuery(params)}`, {
      // Indispensabile perche' il cookie di sessione venga inviato.
      credentials: 'same-origin',
      ...init,
      headers: {
        Accept: 'application/json',
        ...(init.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
        ...init.headers,
      },
    })
  } catch {
    throw new ApiError(
      'Server non raggiungibile. Verificare la connessione alla rete di casa.',
      0,
    )
  }

  if (response.status === 204) return undefined as T

  const contentType = response.headers.get('content-type') ?? ''
  const isJson = contentType.includes('application/json')
  const payload = isJson ? await response.json().catch(() => null) : await response.text()

  if (!response.ok) {
    const detail =
      (isJson && payload && typeof payload === 'object' && 'detail' in payload
        ? String((payload as { detail: unknown }).detail)
        : null) ?? `Errore ${response.status}`
    throw new ApiError(detail, response.status, payload)
  }

  return payload as T
}

/** Scarica un file preservando il nome proposto dal server. */
async function download(path: string, fallbackName: string): Promise<void> {
  const response = await fetch(`${BASE}${path}`, { credentials: 'same-origin' })
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    throw new ApiError(payload?.detail ?? `Errore ${response.status}`, response.status)
  }

  const disposition = response.headers.get('content-disposition') ?? ''
  const utf8Match = disposition.match(/filename\*=UTF-8''([^;]+)/i)
  const plainMatch = disposition.match(/filename="([^"]+)"/i)
  const filename = utf8Match
    ? decodeURIComponent(utf8Match[1])
    : (plainMatch?.[1] ?? fallbackName)

  const blob = await response.blob()
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  // Il revoke immediato interromperebbe il download su alcuni browser.
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}

const get = <T,>(path: string, params?: Record<string, QueryValue>) =>
  request<T>(path, { method: 'GET', params })
const post = <T,>(path: string, body?: unknown) =>
  request<T>(path, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) })
const patch = <T,>(path: string, body: unknown) =>
  request<T>(path, { method: 'PATCH', body: JSON.stringify(body) })
const del = <T,>(path: string, params?: Record<string, QueryValue>) =>
  request<T>(path, { method: 'DELETE', params })

export const api = {
  // ------------------------------------------------------------------ auth
  auth: {
    login: (email: string, password: string, totpCode?: string, rememberMe = true) =>
      post<SessionInfo>('/auth/login', {
        email,
        password,
        totp_code: totpCode || null,
        remember_me: rememberMe,
      }),
    pinLogin: (pin: string) => post<SessionInfo>('/auth/pin-login', { pin }),
    logout: () => post<Message>('/auth/logout'),
    me: () => get<SessionInfo>('/auth/me'),
    changePassword: (currentPassword: string, newPassword: string) =>
      post<Message>('/auth/change-password', {
        current_password: currentPassword,
        new_password: newPassword,
      }),
    setPin: (pin: string, currentPassword: string) =>
      post<Message>('/auth/pin', { pin, current_password: currentPassword }),
    removePin: () => del<Message>('/auth/pin'),
    recoveryCode: () => post<{ recovery_code: string; detail: string }>('/auth/recovery-code'),
    totpSetup: () => post<{ secret: string; otpauth_uri: string }>('/auth/totp/setup'),
    totpConfirm: (code: string) => post<Message>('/auth/totp/confirm', { code }),
    listUsers: () => get<User[]>('/auth/users'),
    createUser: (body: Record<string, unknown>) => post<User>('/auth/users', body),
    updateUser: (id: number, body: Record<string, unknown>) =>
      patch<User>(`/auth/users/${id}`, body),
    deactivateUser: (id: number) => del<Message>(`/auth/users/${id}`),
    listCredentials: () =>
      get<{ id: number; device_label: string; created_at: string; last_used_at: string | null }[]>(
        '/auth/webauthn/credentials',
      ),
    deleteCredential: (id: number) => del<Message>(`/auth/webauthn/credentials/${id}`),
    webauthnRegisterStart: (deviceLabel: string) =>
      post<Record<string, unknown>>('/auth/webauthn/register/start', {
        device_label: deviceLabel,
      }),
    webauthnRegisterFinish: (deviceLabel: string, credential: unknown) =>
      post<Message>('/auth/webauthn/register/finish', {
        device_label: deviceLabel,
        credential,
      }),
    webauthnLoginStart: (email?: string) =>
      post<Record<string, unknown>>('/auth/webauthn/login/start', { email: email ?? null }),
    webauthnLoginFinish: (credential: unknown) =>
      post<SessionInfo>('/auth/webauthn/login/finish', { credential }),
  },

  // --------------------------------------------------------------- famiglia
  family: {
    list: (includeInactive = false) =>
      get<FamilyMember[]>('/family-members', { include_inactive: includeInactive }),
    read: (id: number) => get<FamilyMemberDetail>(`/family-members/${id}`),
    create: (body: Record<string, unknown>) => post<FamilyMember>('/family-members', body),
    update: (id: number, body: Record<string, unknown>) =>
      patch<FamilyMember>(`/family-members/${id}`, body),
    remove: (id: number) => del<Message>(`/family-members/${id}`),
    revealTaxCode: (id: number) =>
      get<{ member_id: number; tax_code: string }>(`/family-members/${id}/tax-code`),
  },

  // ------------------------------------------------------------------- case
  properties: {
    list: (includeArchived = false) =>
      get<Property[]>('/properties', { include_archived: includeArchived }),
    read: (id: number) => get<PropertyDetail>(`/properties/${id}`),
    create: (body: Record<string, unknown>) => post<Property>('/properties', body),
    update: (id: number, body: Record<string, unknown>) =>
      patch<Property>(`/properties/${id}`, body),
    archive: (id: number) => del<Message>(`/properties/${id}`),
    condoItems: (id: number, params?: Record<string, QueryValue>) =>
      get<CondoItem[]>(`/properties/${id}/condo`, params),
  },

  bills: {
    list: (params?: Record<string, QueryValue>) => get<Page<UtilityBill>>('/utility-bills', params),
    read: (id: number) => get<UtilityBill>(`/utility-bills/${id}`),
    create: (body: Record<string, unknown>) => post<UtilityBill>('/utility-bills', body),
    update: (id: number, body: Record<string, unknown>) =>
      patch<UtilityBill>(`/utility-bills/${id}`, body),
    remove: (id: number) => del<Message>(`/utility-bills/${id}`),
  },

  condo: {
    create: (body: Record<string, unknown>) => post<CondoItem>('/condo-items', body),
    update: (id: number, body: Record<string, unknown>) =>
      patch<CondoItem>(`/condo-items/${id}`, body),
    remove: (id: number) => del<Message>(`/condo-items/${id}`),
  },

  // ------------------------------------------------------------- inventario
  devices: {
    list: (params?: Record<string, QueryValue>) => get<Page<Device>>('/devices', params),
    read: (id: number) => get<DeviceDetail>(`/devices/${id}`),
    create: (body: Record<string, unknown>) => post<Device>('/devices', body),
    update: (id: number, body: Record<string, unknown>) => patch<Device>(`/devices/${id}`, body),
    remove: (id: number, hard = false) => del<Message>(`/devices/${id}`, { hard }),
    linkDocument: (id: number, documentId: number, role: string) =>
      post(`/devices/${id}/documents`, { document_id: documentId, role }),
    maintenances: (id: number) => get<Maintenance[]>(`/devices/${id}/maintenances`),
    createMaintenance: (id: number, body: Record<string, unknown>) =>
      post<Maintenance>(`/devices/${id}/maintenances`, body),
    updateMaintenance: (id: number, body: Record<string, unknown>) =>
      patch<Maintenance>(`/maintenances/${id}`, body),
    setIntegration: (id: number, body: Record<string, unknown>) =>
      request(`/devices/${id}/integration`, { method: 'PUT', body: JSON.stringify(body) }),
  },

  // --------------------------------------------------------------- documenti
  documents: {
    search: (params?: Record<string, QueryValue>) => get<Page<CiDocument>>('/documents', params),
    read: (id: number) => get<CiDocument>(`/documents/${id}`),
    update: (id: number, body: Record<string, unknown>) =>
      patch<CiDocument>(`/documents/${id}`, body),
    remove: (id: number, hard = false) => del<Message>(`/documents/${id}`, { hard }),
    versions: (id: number) =>
      get<{ id: number; version: number; filename: string | null; note: string | null }[]>(
        `/documents/${id}/versions`,
      ),
    upload: (file: File, metadata: Record<string, unknown>) => {
      const form = new FormData()
      form.append('file', file)
      form.append('metadata', JSON.stringify(metadata))
      return request<import('@/types').UploadResult>('/documents/upload', {
        method: 'POST',
        body: form,
      })
    },
    replace: (id: number, file: File, note?: string) => {
      const form = new FormData()
      form.append('file', file)
      if (note) form.append('note', note)
      return request<CiDocument>(`/documents/${id}/replace`, { method: 'POST', body: form })
    },
    downloadUrl: (id: number) => `${BASE}/documents/${id}/download`,
    previewUrl: (id: number) => `${BASE}/documents/${id}/preview`,
    download: (id: number, filename: string) =>
      download(`/documents/${id}/download`, filename),
  },

  categories: {
    tree: () => get<CategoryNode[]>('/categories/tree'),
    create: (body: Record<string, unknown>) => post('/categories', body),
    update: (id: number, body: Record<string, unknown>) => patch(`/categories/${id}`, body),
    remove: (id: number) => del<Message>(`/categories/${id}`),
  },

  tags: {
    list: () => get<Tag[]>('/tags'),
    create: (name: string, color?: string) => post<Tag>('/tags', { name, color: color ?? null }),
    remove: (id: number) => del<Message>(`/tags/${id}`),
  },

  // ---------------------------------------------------------------- scadenze
  deadlines: {
    list: (params?: Record<string, QueryValue>) => get<Page<Deadline>>('/deadlines', params),
    calendar: (propertyId?: number) =>
      get<DeadlineCalendar>('/deadlines/calendar', { property_id: propertyId }),
    read: (id: number) => get<Deadline>(`/deadlines/${id}`),
    create: (body: Record<string, unknown>) => post<Deadline>('/deadlines', body),
    update: (id: number, body: Record<string, unknown>) =>
      patch<Deadline>(`/deadlines/${id}`, body),
    complete: (id: number) => post<Deadline>(`/deadlines/${id}/complete`),
    postpone: (id: number, newDate: string, reason?: string) =>
      post<Deadline>(`/deadlines/${id}/postpone`, { new_date: newDate, reason: reason ?? null }),
    remove: (id: number) => del<Message>(`/deadlines/${id}`),
  },

  // ----------------------------------------------------------------- fiscale
  tax: {
    categories: () => get<TaxCategory[]>('/tax-categories'),
    createCategory: (body: Record<string, unknown>) => post<TaxCategory>('/tax-categories', body),
    years: (params?: Record<string, QueryValue>) => get<TaxYear[]>('/tax-years', params),
    createYear: (memberId: number, year: number) =>
      post<TaxYear>('/tax-years', { member_id: memberId, year }),
    updateYear: (id: number, body: Record<string, unknown>) =>
      patch<TaxYear>(`/tax-years/${id}`, body),
    collection: (memberId: number, year: number) =>
      get<TaxYearDetail>(`/tax/${memberId}/${year}`),
    addDocument: (taxYearId: number, body: Record<string, unknown>) =>
      post<TaxDocument>(`/tax-years/${taxYearId}/documents`, body),
    updateDocument: (id: number, body: Record<string, unknown>) =>
      patch<TaxDocument>(`/tax-documents/${id}`, body),
    removeDocument: (id: number) => del<Message>(`/tax-documents/${id}`),
    exportPreview: (taxYearId: number) =>
      get<ExportPreview>(`/tax-export/preview/${taxYearId}`),
    createExport: (taxYearId: number) =>
      post<ExportJob>('/tax-export', { tax_year_id: taxYearId }),
    exports: (memberId?: number) => get<ExportJob[]>('/tax-export', { member_id: memberId }),
    downloadExport: (uid: string, filename: string) =>
      download(`/tax-export/${uid}/download`, filename),
    removeExport: (uid: string) => del<Message>(`/tax-export/${uid}`),
  },

  // --------------------------------------------------------------- dashboard
  analytics: {
    overview: () => get<HomeOverview>('/analytics/overview'),
    utilities: (params?: Record<string, QueryValue>) =>
      get<UtilityAnalytics>('/analytics/utilities', params),
    documents: (months = 12) => get<DocumentAnalytics>('/analytics/documents', { months }),
    tax: (year?: number) => get<TaxAnalytics>('/analytics/tax', { year }),
    deadlines: () => get<DeadlineAnalytics>('/analytics/deadlines'),
  },

  // --------------------------------------------------------------- notifiche
  notifications: {
    list: (params?: Record<string, QueryValue>) =>
      get<Page<AppNotification>>('/notifications', params),
    unreadCount: () => get<{ unread: number }>('/notifications/unread-count'),
    markRead: (id: number) => post<Message>(`/notifications/${id}/read`),
    markAllRead: () => post<OperationResult>('/notifications/read-all'),
    preferences: () => get<NotificationPreference>('/notifications/preferences'),
    updatePreferences: (body: Record<string, unknown>) =>
      patch<NotificationPreference>('/notifications/preferences', body),
    test: (channel: string) => post<OperationResult>('/notifications/test', { channel }),
  },

  // ------------------------------------------------------------- smart home
  smart: {
    status: () =>
      get<{ enabled: boolean; reachable: boolean; message: string }>(
        '/integrations/home-assistant/status',
      ),
    entities: (domain?: string) =>
      get<{ entity_id: string; friendly_name: string; state: string; domain: string }[]>(
        '/integrations/home-assistant/entities',
        { domain },
      ),
    refresh: () => post<OperationResult>('/integrations/home-assistant/refresh'),
    devices: (propertyId?: number) =>
      get<SmartDevice[]>('/smart/devices', { property_id: propertyId }),
  },

  // ----------------------------------------------------------------- sistema
  system: {
    health: () => get<{ status: string; version: string }>('/health'),
    info: () => get<SystemInfo>('/system/info'),
    backups: () =>
      get<{ filename: string; size_bytes: number; created_at: string }[]>('/backups'),
    createBackup: () => post<{ filename: string; size_bytes: number; detail: string }>('/backups'),
    verifyIntegrity: (deep = false) =>
      request<{
        total_blobs: number
        files_present: number
        missing_files: unknown[]
        corrupted_files: unknown[]
        healthy: boolean
        master_key_fingerprint: string
      }>('/backups/verify', { method: 'POST', params: { deep } }),
    jobs: () =>
      get<
        {
          id: number
          job_name: string
          started_at: string
          finished_at: string | null
          status: string
          items_processed: number
          message: string | null
        }[]
      >('/system/jobs'),
    runJob: (name: string) => post<OperationResult>(`/system/jobs/${name}/run`),
    audit: (params?: Record<string, QueryValue>) => get<Page<AuditEntry>>('/audit', params),
  },
}
