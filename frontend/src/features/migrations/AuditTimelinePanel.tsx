import { useAuditTimeline } from './useAuditTimeline'

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString()
}

export function AuditTimelinePanel({ migrationId }: { migrationId: string }) {
  const query = useAuditTimeline(migrationId)
  const events = query.data?.events ?? []

  return (
    <div>
      <h3 className="text-sm font-medium text-gray-600 dark:text-gray-400">Audit timeline</h3>
      {query.isLoading && <p className="mt-2 text-xs text-gray-500 dark:text-gray-400">Loading…</p>}
      {query.isError && (
        <p role="alert" className="mt-2 text-xs text-red-600 dark:text-red-400">
          Could not load the audit timeline.
        </p>
      )}
      {query.data && events.length === 0 && (
        <p className="mt-2 text-xs text-gray-500 dark:text-gray-400">No events recorded yet.</p>
      )}
      <ul className="mt-2 space-y-1">
        {events.map((event) => (
          <li key={event.id} className="text-xs text-gray-600 dark:text-gray-400">
            <span className="text-gray-400 dark:text-gray-500">{formatDate(event.createdAt)}</span>{' '}
            {event.eventType}
            {event.message && (
              <span className="text-gray-400 dark:text-gray-500"> — {event.message}</span>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}
