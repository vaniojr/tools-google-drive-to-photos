import { Navigate, Outlet } from 'react-router-dom'

import { useSession } from '../features/auth/useAuth'

/**
 * Redirects to /login when there is no valid session — including a session
 * that expired after the app was already open (10-coding-standards.md:
 * "Session-expired handling").
 */
export function ProtectedRoute() {
  const session = useSession()

  if (session.isLoading) {
    return null
  }

  if (session.isError) {
    return <Navigate to="/login" replace />
  }

  return <Outlet />
}
