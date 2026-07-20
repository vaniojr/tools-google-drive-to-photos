import type { ReviewItemKind } from '../../api/migrationReviewItemsApi'
import { ItemRow } from './MigrationStatusView'
import { useReviewItems } from './useReviewItems'

type ReviewItemsPanelProps = {
  migrationId: string
  kind: ReviewItemKind
  title: string
}

/**
 * Cross-folder "Error panel"/"Unsupported file panel" (07-roadmap.md
 * Phase 9) — lists items across every folder of the migration, unlike the
 * per-folder file list in `MigrationStatusView`. Reuses `ItemRow` so retry
 * (including the disclosed-risk confirmation for `manual_action_required`
 * items, DEC-068) works exactly the same way here as it does per-folder —
 * this panel exists so the user never has to expand every folder just to
 * act on what needs attention.
 */
export function ReviewItemsPanel({ migrationId, kind, title }: ReviewItemsPanelProps) {
  const query = useReviewItems(migrationId, kind)
  const items = query.data?.items ?? []

  return (
    <div>
      <h3 className="text-sm font-medium text-gray-600 dark:text-gray-400">
        {title}
        {query.data && ` (${query.data.totalCount})`}
      </h3>
      {query.isLoading && <p className="mt-2 text-xs text-gray-500 dark:text-gray-400">Loading…</p>}
      {query.isError && (
        <p role="alert" className="mt-2 text-xs text-red-600 dark:text-red-400">
          Could not load {title.toLowerCase()}.
        </p>
      )}
      {query.data && items.length === 0 && (
        <p className="mt-2 text-xs text-gray-500 dark:text-gray-400">Nothing here.</p>
      )}
      <ul className="mt-2 space-y-1">
        {items.map((item) => (
          <ItemRow
            key={item.id}
            migrationId={migrationId}
            folderId={item.migrationFolderId}
            label={`${item.folderSourceName} / ${item.fileName}`}
            item={{
              id: item.id,
              fileName: item.fileName,
              status: item.status,
              lastErrorMessage: item.lastErrorMessage,
            }}
          />
        ))}
      </ul>
    </div>
  )
}
