// Обёртка над fetch: baseURL '', Bearer-токен из localStorage,
// при 401 — один refresh через POST /api/auth/refresh, иначе очистка storage и редирект на /login.

export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

const ACCESS_KEY = 'access_token'
const REFRESH_KEY = 'refresh_token'

export function getAccessToken(): string | null {
  return localStorage.getItem(ACCESS_KEY)
}

export function setTokens(accessToken: string, refreshToken: string): void {
  localStorage.setItem(ACCESS_KEY, accessToken)
  localStorage.setItem(REFRESH_KEY, refreshToken)
}

export function clearTokens(): void {
  localStorage.removeItem(ACCESS_KEY)
  localStorage.removeItem(REFRESH_KEY)
}

export function errorMessage(e: unknown): string {
  if (e instanceof ApiError) return e.message
  if (e instanceof Error) return e.message
  return 'Неизвестная ошибка'
}

interface DetailError {
  loc?: unknown[]
  msg?: string
}

// Извлекает русское сообщение из тела ошибки:
// {detail:{message}} | {detail:'...'} | {message:'...'} | 422 {detail:[{loc,msg}]}
function extractMessage(data: unknown, status: number): string {
  if (data !== null && typeof data === 'object') {
    const body = data as Record<string, unknown>
    const detail = body.detail
    if (typeof detail === 'string' && detail) return detail
    if (Array.isArray(detail)) {
      const parts = detail
        .map((item: unknown) => {
          const err = item as DetailError
          if (err && typeof err === 'object') {
            const field = Array.isArray(err.loc)
              ? err.loc
                  .filter((p): p is string => typeof p === 'string')
                  .filter((p) => p !== 'body' && p !== 'query' && p !== 'path')
                  .join('.')
              : ''
            const msg = typeof err.msg === 'string' ? err.msg : ''
            return field ? `${field}: ${msg}` : msg
          }
          return ''
        })
        .filter(Boolean)
      if (parts.length > 0) return parts.join('; ')
    }
    if (detail !== null && typeof detail === 'object') {
      const d = detail as Record<string, unknown>
      if (typeof d.message === 'string' && d.message) return d.message
      if (typeof d.detail === 'string' && d.detail) return d.detail
    }
    if (typeof body.message === 'string' && body.message) return body.message
  }
  return `Ошибка запроса (${status})`
}

let refreshPromise: Promise<boolean> | null = null

async function doRefresh(): Promise<boolean> {
  const refreshToken = localStorage.getItem(REFRESH_KEY)
  if (!refreshToken) return false
  try {
    const res = await fetch('/api/auth/refresh', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refreshToken }),
    })
    if (!res.ok) return false
    const data = (await res.json()) as { access_token?: string; refresh_token?: string }
    if (!data.access_token || !data.refresh_token) return false
    setTokens(data.access_token, data.refresh_token)
    return true
  } catch {
    return false
  }
}

function toLogin(): void {
  clearTokens()
  if (!window.location.pathname.startsWith('/login')) {
    window.location.href = '/login'
  }
}

export interface RequestOptions {
  method?: string
  body?: unknown
  query?: Record<string, string | number | boolean | undefined | null>
}

function buildUrl(path: string, query?: RequestOptions['query']): string {
  if (!query) return path
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== null) params.set(key, String(value))
  }
  const qs = params.toString()
  return qs ? `${path}?${qs}` : path
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}, allowRefresh = true): Promise<T> {
  const { method = 'GET', body, query } = options
  const headers: Record<string, string> = {}
  const token = getAccessToken()
  if (token) headers['Authorization'] = `Bearer ${token}`
  if (body !== undefined) headers['Content-Type'] = 'application/json'

  const url = buildUrl(path, query)
  const res = await fetch(url, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })

  if (res.status === 401 && allowRefresh && !path.startsWith('/api/auth/login')) {
    refreshPromise ??= doRefresh().finally(() => {
      refreshPromise = null
    })
    const refreshed = await refreshPromise
    if (refreshed) return apiRequest<T>(path, options, false)
    toLogin()
    throw new ApiError(401, 'Сессия истекла. Войдите снова.')
  }

  if (!res.ok) {
    let data: unknown = null
    try {
      data = await res.json()
    } catch {
      // тело не JSON — оставляем заглушку
    }
    throw new ApiError(res.status, extractMessage(data, res.status))
  }

  if (res.status === 204) return undefined as T
  const text = await res.text()
  if (!text) return undefined as T
  try {
    return JSON.parse(text) as T
  } catch {
    return undefined as T
  }
}

// Скачивание файла (экспорт): fetch → blob → ObjectURL на стороне вызова.
// Ошибки разбираются как в apiRequest (JSON с русским сообщением).
export async function apiDownload(path: string, fallbackName: string): Promise<{ blob: Blob; filename: string }> {
  const headers: Record<string, string> = {}
  const token = getAccessToken()
  if (token) headers['Authorization'] = `Bearer ${token}`

  const res = await fetch(path, { headers })

  if (res.status === 401) {
    refreshPromise ??= doRefresh().finally(() => {
      refreshPromise = null
    })
    const refreshed = await refreshPromise
    if (refreshed) return apiDownload(path, fallbackName)
    toLogin()
    throw new ApiError(401, 'Сессия истекла. Войдите снова.')
  }

  if (!res.ok) {
    let data: unknown = null
    try {
      data = await res.json()
    } catch {
      // тело не JSON — оставляем заглушку
    }
    throw new ApiError(res.status, extractMessage(data, res.status))
  }

  const blob = await res.blob()
  const disposition = res.headers.get('Content-Disposition') ?? ''
  const match = /filename\*?=(?:UTF-8''|")?([^";]+)"?/i.exec(disposition)
  const filename = match ? decodeURIComponent(match[1]) : fallbackName
  return { blob, filename }
}
