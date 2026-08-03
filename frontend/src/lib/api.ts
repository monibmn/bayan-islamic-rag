import type {
  AnswerMode,
  ApiKeyCreated,
  ApiKeyInfo,
  AuthSession,
  ChatResponse,
  Conversation,
  ConversationDetail,
  Language,
  Metrics,
  SearchResult,
  Source,
  User,
} from '../types'

const BASE = (import.meta.env.VITE_API_BASE || '/api').replace(/\/$/, '')
let csrfToken = ''
let refreshing: Promise<boolean> | null = null

export class ApiError extends Error {
  constructor(public status: number, message: string, public requestId?: string) {
    super(message)
  }
}

function unsafe(method: string) {
  return !['GET', 'HEAD', 'OPTIONS'].includes(method.toUpperCase())
}

async function parseError(response: Response): Promise<ApiError> {
  try {
    const body = await response.json()
    const error = body.error || body
    return new ApiError(response.status, error.message || error.detail || 'خطای ارتباط با سرور', error.request_id)
  } catch {
    return new ApiError(response.status, 'خطای ارتباط با سرور')
  }
}

async function refreshSession(): Promise<boolean> {
  if (!csrfToken) await ensureCsrf()
  const response = await fetch(`${BASE}/auth/refresh`, {
    method: 'POST',
    credentials: 'include',
    headers: { 'X-CSRF-Token': csrfToken },
  })
  if (!response.ok) return false
  const body = await response.json()
  csrfToken = body.csrf_token
  return true
}

async function request<T>(path: string, init: RequestInit = {}, retry = true): Promise<T> {
  const method = init.method || 'GET'
  const headers = new Headers(init.headers)
  if (init.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json')
  if (unsafe(method) && csrfToken) headers.set('X-CSRF-Token', csrfToken)
  const response = await fetch(`${BASE}${path}`, { ...init, headers, credentials: 'include' })
  if (response.status === 401 && retry && !path.startsWith('/auth/')) {
    refreshing ||= refreshSession().finally(() => { refreshing = null })
    if (await refreshing) return request<T>(path, init, false)
  }
  if (!response.ok) throw await parseError(response)
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export async function ensureCsrf() {
  const data = await request<{ csrf_token: string }>('/auth/csrf')
  csrfToken = data.csrf_token
  return csrfToken
}

export const api = {
  async bootstrap() {
    await ensureCsrf()
    try { return await request<User>('/auth/me') } catch (error) {
      if (error instanceof ApiError && error.status === 401) return null
      throw error
    }
  },
  async login(username_or_email: string, password: string) {
    const result = await request<{ user: User; csrf_token: string }>('/auth/login', {
      method: 'POST', body: JSON.stringify({ username_or_email, password }),
    })
    csrfToken = result.csrf_token
    return result.user
  },
  async register(username: string, email: string, password: string, preferred_language: Language) {
    const result = await request<{ user: User; csrf_token: string }>('/auth/register', {
      method: 'POST', body: JSON.stringify({ username, email, password, preferred_language }),
    })
    csrfToken = result.csrf_token
    return result.user
  },
  async logout() {
    await request<void>('/auth/logout', { method: 'POST' }, false)
    await ensureCsrf()
  },
  async logoutAll() {
    await request<void>('/auth/logout-all', { method: 'POST' }, false)
    csrfToken = ''
  },
  sessions: () => request<AuthSession[]>('/auth/sessions'),
  revokeSession: (id: number) => request<void>(`/auth/sessions/${id}`, { method: 'DELETE' }),
  updatePreferences: (preferred_language: Language) => request<User>('/auth/me/preferences', {
    method: 'PATCH', body: JSON.stringify({ preferred_language }),
  }),
  chat(message: string, language: Language, answer_mode: AnswerMode, conversation_id?: number) {
    return request<ChatResponse>('/chat', {
      method: 'POST', body: JSON.stringify({ message, language, answer_mode, conversation_id, use_cache: true }),
    })
  },
  conversations: () => request<Conversation[]>('/conversations'),
  conversation: (id: number) => request<ConversationDetail>(`/conversations/${id}`),
  deleteConversation: (id: number) => request<void>(`/conversations/${id}`, { method: 'DELETE' }),
  sources: () => request<Source[]>('/sources?limit=200'),
  search: (q: string) => request<SearchResult[]>(`/search?q=${encodeURIComponent(q)}&limit=30`),
  feedback: (message_id: number, rating: number) => request('/feedback', {
    method: 'POST', body: JSON.stringify({ message_id, rating }),
  }),
  apiKeys: () => request<ApiKeyInfo[]>('/api-keys'),
  createApiKey: (name: string) => request<ApiKeyCreated>('/api-keys', {
    method: 'POST', body: JSON.stringify({ name }),
  }),
  revokeApiKey: (id: number) => request<void>(`/api-keys/${id}`, { method: 'DELETE' }),
  metrics: () => request<Metrics>('/admin/metrics'),
  adminUsers: () => request<User[]>('/admin/users'),
  adminSources: () => request<Source[]>('/admin/sources?limit=500'),
  setRole: (id: number, role: 'admin' | 'user') => request<User>(`/admin/users/${id}/role?role=${role}`, { method: 'PATCH' }),
  createSource: (payload: Record<string, unknown>) => request<Source>('/admin/sources', {
    method: 'POST', body: JSON.stringify(payload),
  }),
  updateSource: (id: number, payload: Record<string, unknown>) => request<Source>(`/admin/sources/${id}`, {
    method: 'PUT', body: JSON.stringify(payload),
  }),
  archiveSource: (id: number) => request<void>(`/admin/sources/${id}`, { method: 'DELETE' }),
}
