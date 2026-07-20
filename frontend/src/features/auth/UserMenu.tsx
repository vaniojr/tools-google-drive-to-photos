import { useLogout, useSession } from './useAuth'

export function UserMenu() {
  const session = useSession()
  const logout = useLogout()

  if (!session.data) {
    return null
  }

  return (
    <div className="flex items-center gap-3">
      <span className="text-sm text-gray-600 dark:text-gray-400">{session.data.email}</span>
      <button
        type="button"
        onClick={() => logout.mutate()}
        disabled={logout.isPending}
        className="rounded-md border border-gray-300 px-3 py-1.5 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50 dark:border-gray-700 dark:text-gray-200 dark:hover:bg-gray-900"
      >
        Log out
      </button>
    </div>
  )
}
