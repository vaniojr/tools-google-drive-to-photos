import { apiGet, apiPost } from './client'

const API_BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'

// A real browser navigation, not a fetch: Google must see a top-level
// redirect, and the backend owns the entire OAuth handshake (DEC-007).
export const GOOGLE_LOGIN_URL = `${API_BASE_URL}/api/auth/google`

// Same reasoning as GOOGLE_LOGIN_URL — incremental authorization for the
// Drive scope also needs a real top-level redirect (09-google-api.md SS16).
export const CONNECT_DRIVE_URL = `${API_BASE_URL}/api/auth/google/connect-drive`

// Same reasoning, for the Google Photos scopes (07-roadmap.md Phase 5).
export const CONNECT_PHOTOS_URL = `${API_BASE_URL}/api/auth/google/connect-photos`

export type CurrentUser = {
  id: string
  email: string
  displayName: string | null
  profileImageUrl: string | null
  googleConnected: boolean
  driveConnected: boolean
  photosConnected: boolean
}

export function getSession(): Promise<CurrentUser> {
  return apiGet<CurrentUser>('/api/auth/session')
}

export function logout(): Promise<{ success: boolean }> {
  return apiPost<{ success: boolean }>('/api/auth/logout')
}
