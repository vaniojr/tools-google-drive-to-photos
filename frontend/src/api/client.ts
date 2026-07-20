const API_BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'

export class ApiError extends Error {
  readonly status: number
  readonly correlationId: string | null

  constructor(message: string, status: number, correlationId: string | null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.correlationId = correlationId
  }
}

type ErrorBody = {
  error?: { code?: string; message?: string }
}

async function handleResponse<T>(response: Response, path: string): Promise<T> {
  const correlationId = response.headers.get('X-Correlation-Id')

  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as ErrorBody | null
    const message =
      body?.error?.message ?? `Request to ${path} failed with status ${response.status}`
    throw new ApiError(message, response.status, correlationId)
  }

  return (await response.json()) as T
}

/**
 * Centralized fetch wrappers. Components must never call `fetch` directly
 * (10-coding-standards.md SS15.7) so that error shape, base URL, headers and
 * credentials stay consistent in one place. `credentials: 'include'` is
 * required here because the frontend and backend are different origins
 * (:3000 vs :8000) and the session cookie would otherwise never be sent.
 */
export async function apiGet<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: { Accept: 'application/json' },
    credentials: 'include',
  })
  return handleResponse<T>(response, path)
}

export async function apiPost<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: 'POST',
    headers: {
      Accept: 'application/json',
      ...(body ? { 'Content-Type': 'application/json' } : {}),
    },
    credentials: 'include',
    body: body ? JSON.stringify(body) : undefined,
  })
  return handleResponse<T>(response, path)
}

/**
 * For endpoints whose response isn't JSON (e.g. a CSV file download) and so
 * can't go through `apiGet`/`handleResponse` — triggered as a real browser
 * navigation (an anchor href), not `fetch`, so the session cookie is sent
 * the same way any other same-tab navigation sends it.
 */
export function buildApiUrl(path: string): string {
  return `${API_BASE_URL}${path}`
}
