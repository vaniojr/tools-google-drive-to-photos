import { Navigate, useSearchParams } from 'react-router-dom'

import { GOOGLE_LOGIN_URL } from '../api/authApi'
import { useSession } from '../features/auth/useAuth'

const ERROR_MESSAGES: Record<string, string> = {
  invalid_state: 'Login session expired or was invalid. Please try again.',
}

export function LoginPage() {
  const [searchParams] = useSearchParams()
  const session = useSession()

  if (session.isLoading) {
    return null
  }

  if (session.isSuccess) {
    return <Navigate to="/" replace />
  }

  const errorCode = searchParams.get('error')
  const errorMessage = errorCode
    ? (ERROR_MESSAGES[errorCode] ?? 'Login failed. Please try again.')
    : null

  return (
    <div className="flex min-h-screen items-center justify-center bg-white dark:bg-gray-950">
      <div className="w-full max-w-sm rounded-lg border border-gray-200 p-8 text-center dark:border-gray-800">
        <h1 className="text-lg font-semibold text-gray-900 dark:text-gray-100">
          Google Drive to Photos Migrator
        </h1>
        {errorMessage && (
          <p
            role="alert"
            className="mt-4 rounded-md bg-red-50 p-3 text-sm text-red-700 dark:bg-red-950 dark:text-red-400"
          >
            {errorMessage}
          </p>
        )}
        {/* A real navigation, not a button+fetch: Google must see a
            top-level redirect started by the backend (DEC-007). */}
        <a
          href={GOOGLE_LOGIN_URL}
          className="mt-6 inline-flex w-full items-center justify-center rounded-md border border-gray-300 px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 dark:border-gray-700 dark:text-gray-200 dark:hover:bg-gray-900"
        >
          Sign in with Google
        </a>
      </div>
    </div>
  )
}
