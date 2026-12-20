const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) || '/api/v1'

const ACCESS_TOKEN_KEY = 'fieldvoice_access_token'
const REFRESH_TOKEN_KEY = 'fieldvoice_refresh_token'

export class ApiError extends Error {
  status: number
  code: string
  details: Record<string, unknown>

  constructor(message: string, status: number, code = 'API_ERROR', details: Record<string, unknown> = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}

export function getAccessToken(): string | null {
  return localStorage.getItem(ACCESS_TOKEN_KEY)
}

export function getRefreshToken(): string | null {
  return localStorage.getItem(REFRESH_TOKEN_KEY)
}

export function setTokens(access: string, refresh: string): void {
  localStorage.setItem(ACCESS_TOKEN_KEY, access)
  localStorage.setItem(REFRESH_TOKEN_KEY, refresh)
}

export function clearTokens(): void {
  localStorage.removeItem(ACCESS_TOKEN_KEY)
  localStorage.removeItem(REFRESH_TOKEN_KEY)
}

let refreshPromise: Promise<string | null> | null = null

async function attemptTokenRefresh(): Promise<string | null> {
  const refresh = getRefreshToken()
  if (!refresh) return null
  if (!refreshPromise) {
    refreshPromise = (async () => {
      try {
        const res = await fetch(`${API_BASE}/auth/refresh`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ refresh_token: refresh }),
        })
        if (!res.ok) {
          clearTokens()
          return null
        }
        const data = (await res.json()) as { access_token: string; refresh_token: string }
        setTokens(data.access_token, data.refresh_token)
        return data.access_token
      } catch {
        return null
      } finally {
        refreshPromise = null
      }
    })()
  }
  return refreshPromise
}

export interface RequestOptions extends Omit<RequestInit, 'body'> {
  body?: unknown
  skipAuth?: boolean
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { body, skipAuth = false, headers: customHeaders, ...rest } = options
  const headers = new Headers(customHeaders)

  const isFormData = body instanceof FormData
  if (body !== undefined && !isFormData && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  const token = getAccessToken()
  if (!skipAuth && token) {
    headers.set('Authorization', `Bearer ${token}`)
  }

  const fetchInit: RequestInit = {
    ...rest,
    headers,
    body: body === undefined ? undefined : isFormData ? body : JSON.stringify(body),
  }

  let response = await fetch(`${API_BASE}${path}`, fetchInit)

  // Transparent single token refresh retry on 401
  if (response.status === 401 && !skipAuth && getRefreshToken()) {
    const newAccess = await attemptTokenRefresh()
    if (newAccess) {
      headers.set('Authorization', `Bearer ${newAccess}`)
      response = await fetch(`${API_BASE}${path}`, { ...fetchInit, headers })
    }
  }

  if (!response.ok) {
    let message = `Request failed (${response.status})`
    let code = `HTTP_${response.status}`
    let details: Record<string, unknown> = {}
    try {
      const payload = await response.json()
      if (payload?.error) {
        message = payload.error.message || message
        code = payload.error.code || code
        details = payload.error.details || {}
      } else if (payload?.detail) {
        message = typeof payload.detail === 'string' ? payload.detail : message
      }
    } catch {
      // keep default error message
    }
    throw new ApiError(message, response.status, code, details)
  }

  if (response.status === 204) {
    return undefined as T
  }
  return (await response.json()) as T
}

export async function fetchAuthorizedBlobUrl(path: string): Promise<string> {
  const send = async (tok: string | null) => {
    const headers = new Headers()
    if (tok) headers.set('Authorization', `Bearer ${tok}`)
    return fetch(`${API_BASE}${path}`, { headers })
  }

  let res = await send(getAccessToken())
  if (res.status === 401 && getRefreshToken()) {
    const refreshed = await attemptTokenRefresh()
    if (refreshed) {
      res = await send(refreshed)
    }
  }
  if (!res.ok) {
    throw new ApiError('Unable to load audio recording.', res.status)
  }
  const blob = await res.blob()
  return URL.createObjectURL(blob)
}
