type Status = 'loading' | 'error' | 'success'

type HealthStatusCardProps = {
  label: string
  isLoading: boolean
  isError: boolean
  status: string | undefined
}

const STATE_STYLES: Record<Status, string> = {
  loading: 'border-gray-300 text-gray-600 dark:border-gray-600 dark:text-gray-300',
  error: 'border-red-400 text-red-700 dark:border-red-500 dark:text-red-400',
  success: 'border-green-400 text-green-700 dark:border-green-500 dark:text-green-400',
}

/**
 * Small presentational card for a single health check result. Kept free of
 * data-fetching logic (CLAUDE.md Frontend Rules) — callers pass query state
 * in as plain props.
 */
export function HealthStatusCard({ label, isLoading, isError, status }: HealthStatusCardProps) {
  const state: Status = isLoading ? 'loading' : isError ? 'error' : 'success'
  const displayText =
    state === 'loading' ? 'Checking…' : state === 'error' ? 'Unreachable' : (status ?? 'unknown')

  return (
    <div
      role="status"
      aria-live="polite"
      className={`rounded-lg border p-4 ${STATE_STYLES[state]}`}
    >
      <p className="text-sm font-medium">{label}</p>
      <p className="mt-1 text-lg font-semibold">{displayText}</p>
    </div>
  )
}
