import { formatBytes } from '../../lib/formatBytes'
import { useDashboardSummary } from './useDashboardSummary'

export function DashboardSummaryCards() {
  const query = useDashboardSummary()

  if (query.isLoading) {
    return <p className="text-sm text-gray-500 dark:text-gray-400">Loading dashboard metrics…</p>
  }
  if (query.isError || !query.data) {
    return (
      <p role="alert" className="text-sm text-red-600 dark:text-red-400">
        Could not load dashboard metrics.
      </p>
    )
  }

  const summary = query.data
  const metrics = [
    { label: 'Migrations', value: String(summary.totalMigrations) },
    { label: 'Active now', value: String(summary.activeMigrations) },
    { label: 'Albums created', value: String(summary.totalAlbums) },
    { label: 'Files migrated', value: String(summary.completedFileCount) },
    { label: 'Data migrated', value: formatBytes(summary.processedBytes) },
    { label: 'Needs attention', value: String(summary.failedItemsCount) },
  ]

  return (
    <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
      {metrics.map((metric) => (
        <div
          key={metric.label}
          className="rounded-lg border border-gray-200 p-3 dark:border-gray-800"
        >
          <dt className="text-xs text-gray-500 dark:text-gray-400">{metric.label}</dt>
          <dd className="mt-1 text-lg font-semibold text-gray-900 dark:text-gray-100">
            {metric.value}
          </dd>
        </div>
      ))}
    </dl>
  )
}
