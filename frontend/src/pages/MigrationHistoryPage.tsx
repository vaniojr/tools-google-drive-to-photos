import { Link } from 'react-router-dom'

import { useMigrationHistory } from '../features/migrations/useMigrations'

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString()
}

/**
 * Migration history (07-roadmap.md Phase 9, FR-017) — every past and
 * current migration for this user, newest first, each linking to its own
 * detail page.
 */
export function MigrationHistoryPage() {
  const historyQuery = useMigrationHistory()
  const migrations = historyQuery.data?.migrations ?? []

  return (
    <section>
      <h2 className="text-base font-medium text-gray-700 dark:text-gray-300">Migration history</h2>
      {historyQuery.isLoading && (
        <p className="mt-4 text-sm text-gray-500 dark:text-gray-400">Loading migration history…</p>
      )}
      {historyQuery.isError && (
        <p role="alert" className="mt-4 text-sm text-red-600 dark:text-red-400">
          Could not load your migration history.
        </p>
      )}
      {historyQuery.data && migrations.length === 0 && (
        <p className="mt-4 text-sm text-gray-500 dark:text-gray-400">
          No migrations yet — drop a Drive folder onto the Photos panel from the dashboard to start
          one.
        </p>
      )}
      <ul className="mt-4 space-y-2">
        {migrations.map((migration) => (
          <li key={migration.id}>
            <Link
              to={`/migrations/${migration.id}`}
              className="block rounded-md border border-gray-200 p-3 text-sm hover:bg-gray-50 dark:border-gray-800 dark:hover:bg-gray-900"
            >
              <div className="flex items-center justify-between">
                <span className="font-medium text-gray-900 dark:text-gray-100">
                  {formatDate(migration.createdAt)}
                </span>
                <span className="text-xs text-gray-500 dark:text-gray-400">{migration.status}</span>
              </div>
              <div className="mt-1 text-xs text-gray-500 dark:text-gray-400">
                {migration.completedFileCount} of {migration.supportedFileCount} files migrated
                {migration.failedFileCount > 0 && ` · ${migration.failedFileCount} failed`}
              </div>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}
