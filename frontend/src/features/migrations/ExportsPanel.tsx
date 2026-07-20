import { type ExportType, getExportDownloadUrl } from '../../api/exportsApi'
import { useExports, useRequestExport } from './useExports'

const EXPORT_TYPES: { value: ExportType; label: string }[] = [
  { value: 'unsupported_files_csv', label: 'Unsupported files' },
  { value: 'failed_items_csv', label: 'Failed items' },
  { value: 'manual_actions_csv', label: 'Manual actions' },
  { value: 'migration_summary_csv', label: 'Migration summary' },
  { value: 'audit_summary_csv', label: 'Audit summary' },
]

function exportStatusLabel(status: string): string {
  switch (status) {
    case 'pending':
      return 'Queued…'
    case 'generating':
      return 'Generating…'
    case 'ready':
      return 'Ready'
    case 'failed':
      return 'Failed'
    case 'expired':
      return 'Expired'
    default:
      return status
  }
}

/**
 * Requests and lists CSV reports for one migration (07-roadmap.md
 * Phase 9 "CSV exports") — generation happens asynchronously on the
 * worker, so this polls (`useExports`) until a requested export's status
 * settles to `ready`/`failed`.
 */
export function ExportsPanel({ migrationId }: { migrationId: string }) {
  const exportsQuery = useExports(migrationId)
  const requestExport = useRequestExport(migrationId)
  const exports = exportsQuery.data ?? []

  return (
    <div>
      <h3 className="text-sm font-medium text-gray-600 dark:text-gray-400">CSV reports</h3>
      <div className="mt-2 flex flex-wrap gap-2">
        {EXPORT_TYPES.map((type) => (
          <button
            key={type.value}
            type="button"
            onClick={() => requestExport.mutate(type.value)}
            disabled={requestExport.isPending}
            className="rounded-md border border-gray-300 px-2 py-1 text-xs font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50 dark:border-gray-700 dark:text-gray-200 dark:hover:bg-gray-900"
          >
            {type.label}
          </button>
        ))}
      </div>
      {requestExport.isError && (
        <p role="alert" className="mt-2 text-xs text-red-600 dark:text-red-400">
          Could not request the export.
        </p>
      )}
      {exportsQuery.isError && (
        <p role="alert" className="mt-2 text-xs text-red-600 dark:text-red-400">
          Could not load your exports.
        </p>
      )}
      <ul className="mt-3 space-y-1">
        {exports.map((exportItem) => (
          <li
            key={exportItem.id}
            className="flex items-center justify-between text-xs text-gray-600 dark:text-gray-400"
          >
            <span className="truncate">{exportItem.exportType}</span>
            <span className="flex shrink-0 items-center gap-2 pl-2">
              {exportStatusLabel(exportItem.status)}
              {exportItem.status === 'ready' && (
                <a
                  href={getExportDownloadUrl(migrationId, exportItem.id)}
                  className="underline decoration-dotted underline-offset-2"
                >
                  Download
                </a>
              )}
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}
