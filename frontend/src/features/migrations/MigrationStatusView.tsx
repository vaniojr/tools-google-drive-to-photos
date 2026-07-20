import { useEffect, useState } from 'react'

import type { Migration, MigrationFolder } from '../../api/migrationsApi'
import { formatBytes } from '../../lib/formatBytes'
import { ConnectPhotosPrompt } from './ConnectPhotosPrompt'
import {
  MIGRATION_ITEMS_PAGE_SIZE,
  useCancelMigration,
  useConfirmMigration,
  useGenerateDryRun,
  useMigration,
  useMigrationItems,
  useRetryMigration,
  useRetryMigrationFolder,
  useRetryMigrationItem,
} from './useMigrations'

type MigrationStatusViewProps = {
  migrationId: string
  photosConnected: boolean
  onStartOver: () => void
}

const INVENTORY_TERMINAL_FOLDER_STATUSES = new Set([
  'inventory_completed',
  'no_supported_media',
  'failed',
])
// Cancellable immediately — nothing has executed yet (06-fluxos.md SS10).
const CANCELLABLE_NOW_STATUSES = new Set([
  'draft',
  'inventory_queued',
  'inventory_running',
  'ready_for_confirmation',
])
// Cancellable only by *request* — execution has already started, so the
// backend waits for whatever is currently in flight to finish before the
// migration actually becomes `cancelled` (07-roadmap.md Phase 8).
const CANCELLABLE_BY_REQUEST_STATUSES = new Set(['queued', 'running'])
const RETRYABLE_FOLDER_STATUSES = new Set(['failed', 'partially_completed'])
const RETRYABLE_MIGRATION_STATUSES = new Set(['failed', 'partially_completed'])
const RETRYABLE_ITEM_STATUSES = new Set(['failed', 'uploaded_cleanup_failed'])
// Once a folder's album exists, CreateAlbumUseCase queues its items and
// moves it straight to `processing` (07-roadmap.md Phase 6) — files can be
// viewed for any folder that reached at least that point, including the
// terminal outcomes Phase 7 cleanup can end in.
const CAN_VIEW_FILES_STATUSES = new Set([
  'processing',
  'failed',
  'completed',
  'partially_completed',
])
const MIGRATION_TERMINAL_STATUSES = new Set(['completed', 'partially_completed'])

function folderStatusLabel(status: string): string {
  switch (status) {
    case 'pending_inventory':
      return 'Waiting…'
    case 'inventory_running':
      return 'Analyzing…'
    case 'inventory_completed':
      return 'Done'
    case 'no_supported_media':
      return 'No supported media'
    case 'album_pending':
      return 'Waiting to create album…'
    case 'album_creating':
      return 'Creating album…'
    case 'processing':
      return 'Uploading files…'
    case 'completed':
      return 'Completed'
    case 'partially_completed':
      return 'Completed with issues'
    case 'failed':
      return 'Failed'
    default:
      return status
  }
}

function itemStatusLabel(status: string): string {
  switch (status) {
    case 'ready':
      return 'Waiting…'
    case 'downloading':
      return 'Downloading…'
    case 'uploading_bytes':
      return 'Uploading…'
    case 'upload_token_created':
    case 'creating_media_item':
      return 'Finishing…'
    case 'media_item_created':
    case 'persisting_confirmation':
      return 'Confirming…'
    case 'uploaded':
      return 'Uploaded'
    case 'trashing_source':
      return 'Cleaning up Drive…'
    case 'completed':
      return 'Completed'
    case 'uploaded_cleanup_failed':
      return 'Uploaded (cleanup failed)'
    case 'manual_action_required':
      return 'Needs review'
    case 'failed':
      return 'Failed'
    default:
      return status
  }
}

function ProgressSummary({ migration }: { migration: Migration }) {
  const completedFolders = migration.folders.filter((folder) =>
    INVENTORY_TERMINAL_FOLDER_STATUSES.has(folder.status),
  ).length

  return (
    <div>
      <p className="text-sm text-gray-700 dark:text-gray-300">
        Analyzing your folders… ({completedFolders} of {migration.folders.length} done)
      </p>
      <ul className="mt-3 space-y-1">
        {migration.folders.map((folder) => (
          <li
            key={folder.id}
            className="flex items-center justify-between text-sm text-gray-600 dark:text-gray-400"
          >
            <span className="truncate">{folder.sourceName}</span>
            <span className="shrink-0 pl-2 text-xs">{folderStatusLabel(folder.status)}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

export function ItemRow({
  migrationId,
  folderId,
  item,
  label,
}: {
  migrationId: string
  folderId: string
  item: { id: string; fileName: string; status: string; lastErrorMessage: string | null }
  label?: string
}) {
  const retryItem = useRetryMigrationItem()
  const [confirmingRisk, setConfirmingRisk] = useState(false)
  const isOrdinaryRetryable = RETRYABLE_ITEM_STATUSES.has(item.status)
  const needsManualAction = item.status === 'manual_action_required'

  return (
    <li className="text-xs text-gray-500 dark:text-gray-400">
      <div className="flex items-center justify-between">
        <span className="truncate">{label ?? item.fileName}</span>
        <span className="flex shrink-0 items-center gap-2 pl-2">
          {itemStatusLabel(item.status)}
          {isOrdinaryRetryable && (
            <button
              type="button"
              onClick={() => retryItem.mutate({ migrationId, folderId, itemId: item.id })}
              disabled={retryItem.isPending}
              className="underline decoration-dotted underline-offset-2 disabled:opacity-50"
            >
              Retry
            </button>
          )}
          {needsManualAction && !confirmingRisk && (
            <button
              type="button"
              onClick={() => setConfirmingRisk(true)}
              className="underline decoration-dotted underline-offset-2"
            >
              Review
            </button>
          )}
        </span>
      </div>
      {!needsManualAction && item.lastErrorMessage && (
        <p className="text-gray-400 dark:text-gray-500">{item.lastErrorMessage}</p>
      )}
      {needsManualAction && confirmingRisk && (
        <div className="mt-1 rounded-md bg-amber-50 p-2 text-amber-800 dark:bg-amber-950 dark:text-amber-300">
          <p>{item.lastErrorMessage ?? 'This file needs manual review before it can retry.'}</p>
          <p className="mt-1">
            Retrying could, in rare cases, create a duplicate in Google Photos if the previous
            attempt actually succeeded despite the error. Check Google Photos first if you want to
            be sure.
          </p>
          <div className="mt-2 flex gap-2">
            <button
              type="button"
              onClick={() => {
                retryItem.mutate({ migrationId, folderId, itemId: item.id })
                setConfirmingRisk(false)
              }}
              disabled={retryItem.isPending}
              className="rounded-md bg-amber-600 px-2 py-1 font-medium text-white hover:bg-amber-700 disabled:opacity-50"
            >
              Retry anyway
            </button>
            <button
              type="button"
              onClick={() => setConfirmingRisk(false)}
              className="rounded-md border border-amber-300 px-2 py-1 font-medium text-amber-800 dark:border-amber-700 dark:text-amber-300"
            >
              Cancel
            </button>
          </div>
        </div>
      )}
    </li>
  )
}

function FolderExecutionRow({
  migrationId,
  folder,
}: {
  migrationId: string
  folder: MigrationFolder
}) {
  const [expanded, setExpanded] = useState(false)
  const [itemsLimit, setItemsLimit] = useState(MIGRATION_ITEMS_PAGE_SIZE)
  const canViewFiles = CAN_VIEW_FILES_STATUSES.has(folder.status)
  const canRetryFolder = RETRYABLE_FOLDER_STATUSES.has(folder.status)
  const itemsQuery = useMigrationItems(migrationId, folder.id, expanded && canViewFiles, itemsLimit)
  const retryFolder = useRetryMigrationFolder()
  // A full page came back, so there may be more — `listMigrationItems`
  // doesn't return a total count (07-roadmap.md Phase 6 never needed one
  // until a folder large enough to hit the page size showed up in real
  // use), so this is the same page-size heuristic Google Drive's own
  // folder browser already uses elsewhere in this app.
  const mayHaveMoreItems = (itemsQuery.data?.length ?? 0) >= itemsLimit

  return (
    <li className="text-sm text-gray-600 dark:text-gray-400">
      <div className="flex items-center justify-between">
        <span className="truncate">
          {folder.sourceName}
          {folder.targetAlbumTitle && folder.targetAlbumTitle !== folder.sourceName && (
            <span className="text-gray-400 dark:text-gray-500"> → {folder.targetAlbumTitle}</span>
          )}
        </span>
        <span className="flex shrink-0 items-center gap-2 pl-2 text-xs">
          {folderStatusLabel(folder.status)}
          {canRetryFolder && (
            <button
              type="button"
              onClick={() => retryFolder.mutate({ migrationId, folderId: folder.id })}
              disabled={retryFolder.isPending}
              className="underline decoration-dotted underline-offset-2 disabled:opacity-50"
            >
              {retryFolder.isPending ? 'Retrying…' : 'Retry folder'}
            </button>
          )}
          {canViewFiles && (
            <button
              type="button"
              onClick={() => setExpanded((value) => !value)}
              className="underline decoration-dotted underline-offset-2"
            >
              {expanded ? 'Hide files' : 'View files'}
            </button>
          )}
        </span>
      </div>
      {expanded && canViewFiles && (
        <ul className="mt-1 space-y-0.5 border-l border-gray-200 pl-4 dark:border-gray-800">
          {itemsQuery.isLoading && (
            <li className="text-xs text-gray-400 dark:text-gray-500">Loading files…</li>
          )}
          {itemsQuery.isError && (
            <li role="alert" className="text-xs text-red-600 dark:text-red-400">
              Could not load these files.
            </li>
          )}
          {itemsQuery.data?.map((item) => (
            <ItemRow key={item.id} migrationId={migrationId} folderId={folder.id} item={item} />
          ))}
          {mayHaveMoreItems && (
            <li>
              <button
                type="button"
                onClick={() => setItemsLimit((value) => value + MIGRATION_ITEMS_PAGE_SIZE)}
                disabled={itemsQuery.isFetching}
                className="mt-1 text-xs underline decoration-dotted underline-offset-2 disabled:opacity-50"
              >
                {itemsQuery.isFetching ? 'Loading more…' : 'Load more files'}
              </button>
            </li>
          )}
        </ul>
      )}
    </li>
  )
}

function executionMessage(migration: Migration): string {
  if (migration.status === 'completed') {
    return migration.isCleanupEnabled
      ? 'Migration completed. Every file was uploaded to Google Photos and moved to Google Drive Trash.'
      : 'Migration completed. Every file was uploaded to Google Photos.'
  }
  if (migration.status === 'partially_completed') {
    return 'Migration finished with some issues — check the files below for details.'
  }
  const uploadedCount = migration.completedFileCount
  const totalSupported = migration.supportedFileCount
  return `Uploading your photos and videos… (${uploadedCount} of ${totalSupported} done)`
}

function ExecutionProgress({
  migration,
  migrationId,
  photosConnected,
}: {
  migration: Migration
  migrationId: string
  photosConnected: boolean
}) {
  const anyAlbumFailed = migration.folders.some((folder) => folder.status === 'failed')

  return (
    <div>
      {!photosConnected && (
        <div className="mb-3">
          <ConnectPhotosPrompt />
        </div>
      )}
      <p className="text-sm text-gray-700 dark:text-gray-300">{executionMessage(migration)}</p>
      {anyAlbumFailed && (
        <p role="alert" className="mt-2 text-xs text-red-600 dark:text-red-400">
          Some albums could not be created. Make sure Google Photos is connected and try again
          later.
        </p>
      )}
      {migration.cleanupFailedCount > 0 && (
        <p role="alert" className="mt-2 text-xs text-red-600 dark:text-red-400">
          {migration.cleanupFailedCount} file(s) were uploaded successfully but could not be moved
          to Google Drive Trash. Your photos are safe in Google Photos — automatic retries are in
          progress.
        </p>
      )}
      <ul className="mt-3 space-y-1">
        {migration.folders.map((folder) => (
          <FolderExecutionRow key={folder.id} migrationId={migrationId} folder={folder} />
        ))}
      </ul>
    </div>
  )
}

type DryRunReviewProps = {
  migration: Migration
  photosConnected: boolean
  cleanupEnabled: boolean
  onCleanupEnabledChange: (value: boolean) => void
  onConfirm: () => void
  isConfirming: boolean
}

function DryRunReview({
  migration,
  photosConnected,
  cleanupEnabled,
  onCleanupEnabledChange,
  onConfirm,
  isConfirming,
}: DryRunReviewProps) {
  const dryRun = migration.dryRun

  if (dryRun === null) {
    return <p className="text-sm text-gray-500 dark:text-gray-400">Preparing your review…</p>
  }

  return (
    <div>
      <p className="text-sm font-medium text-gray-900 dark:text-gray-100">
        Review before migrating
      </p>
      <dl className="mt-3 grid grid-cols-2 gap-2 text-sm sm:grid-cols-4">
        <div>
          <dt className="text-xs text-gray-500 dark:text-gray-400">Folders</dt>
          <dd className="text-gray-900 dark:text-gray-100">{migration.totalFolderCount}</dd>
        </div>
        <div>
          <dt className="text-xs text-gray-500 dark:text-gray-400">Files found</dt>
          <dd className="text-gray-900 dark:text-gray-100">{migration.totalFileCount}</dd>
        </div>
        <div>
          <dt className="text-xs text-gray-500 dark:text-gray-400">Supported</dt>
          <dd className="text-gray-900 dark:text-gray-100">{migration.supportedFileCount}</dd>
        </div>
        <div>
          <dt className="text-xs text-gray-500 dark:text-gray-400">Unsupported</dt>
          <dd className="text-gray-900 dark:text-gray-100">{migration.unsupportedFileCount}</dd>
        </div>
      </dl>
      <p className="mt-2 text-xs text-gray-500 dark:text-gray-400">
        Estimated size: {formatBytes(migration.totalBytes)}
      </p>

      {dryRun.warnings.length > 0 && (
        <ul className="mt-3 space-y-1 rounded-md bg-amber-50 p-2 text-xs text-amber-800 dark:bg-amber-950 dark:text-amber-300">
          {dryRun.warnings.map((warning) => (
            <li key={warning}>{warning}</li>
          ))}
        </ul>
      )}

      <ul className="mt-3 space-y-1">
        {dryRun.folders.map((folder) => (
          <li
            key={folder.driveFolderId}
            className="flex items-center justify-between text-sm text-gray-600 dark:text-gray-400"
          >
            <span className="truncate">
              {folder.sourceName}
              {folder.targetAlbumTitle && folder.targetAlbumTitle !== folder.sourceName && (
                <span className="text-gray-400 dark:text-gray-500">
                  {' '}
                  → {folder.targetAlbumTitle}
                </span>
              )}
            </span>
            <span className="shrink-0 pl-2 text-xs">
              {folder.supportedPhotos + folder.supportedVideos} supported
            </span>
          </li>
        ))}
      </ul>

      <label className="mt-4 flex items-center gap-2 text-sm text-gray-700 dark:text-gray-300">
        <input
          type="checkbox"
          checked={cleanupEnabled}
          onChange={(event) => onCleanupEnabledChange(event.target.checked)}
        />
        Move originals to Google Drive Trash after a successful upload
      </label>
      {cleanupEnabled && (
        <p className="mt-1 text-xs text-amber-700 dark:text-amber-400">
          This moves your original files to Google Drive's Trash — it does not permanently delete
          them, but they will be removed from their current folder. Trash is only requested for a
          file once its copy is confirmed safe in Google Photos.
        </p>
      )}

      {migration.supportedFileCount === 0 ? (
        <p className="mt-4 text-xs text-gray-500 dark:text-gray-400">
          Nothing to confirm — none of the selected folders have supported photos or videos. Cancel
          this migration or start a new one instead.
        </p>
      ) : !photosConnected ? (
        <div className="mt-4">
          <ConnectPhotosPrompt />
        </div>
      ) : (
        <button
          type="button"
          onClick={onConfirm}
          disabled={isConfirming}
          className="mt-4 rounded-md bg-blue-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
        >
          {isConfirming ? 'Confirming…' : 'Confirm migration'}
        </button>
      )}
    </div>
  )
}

export function MigrationStatusView({
  migrationId,
  photosConnected,
  onStartOver,
}: MigrationStatusViewProps) {
  const migrationQuery = useMigration(migrationId)
  const generateDryRun = useGenerateDryRun()
  const confirmMigration = useConfirmMigration()
  const cancelMigration = useCancelMigration()
  const retryMigration = useRetryMigration()
  const [cleanupEnabled, setCleanupEnabled] = useState(true)

  const migration = migrationQuery.data

  useEffect(() => {
    if (
      migration &&
      migration.status === 'ready_for_confirmation' &&
      migration.dryRun === null &&
      !generateDryRun.isPending
    ) {
      generateDryRun.mutate(migrationId)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [migration?.status, migration?.dryRun, migrationId])

  // Adjusts state during render instead of syncing via an effect (React's
  // own recommended alternative for "reset state when a prop changes") —
  // seeds the editable checkbox from the freshly generated dry run's
  // default exactly once per new dry run version, not on every render.
  const [lastSeenDryRunVersion, setLastSeenDryRunVersion] = useState<number | null>(null)
  if (migration?.dryRun && migration.dryRun.version !== lastSeenDryRunVersion) {
    setLastSeenDryRunVersion(migration.dryRun.version)
    setCleanupEnabled(migration.dryRun.cleanupEnabled)
  }

  const canCancelNow = migration !== undefined && CANCELLABLE_NOW_STATUSES.has(migration.status)
  const canRequestCancel =
    migration !== undefined && CANCELLABLE_BY_REQUEST_STATUSES.has(migration.status)
  const cancellationRequested = migration?.status === 'cancellation_requested'
  // Once cancellation was requested, the button stays visible (disabled,
  // reading "Cancelling…") rather than disappearing — otherwise the user
  // would have no feedback that anything is happening.
  const canCancel = canCancelNow || canRequestCancel || cancellationRequested
  const canRetryMigration =
    migration !== undefined && RETRYABLE_MIGRATION_STATUSES.has(migration.status)

  function requestCancel() {
    cancelMigration.mutate(migrationId, {
      // An immediate pre-confirmation cancel always finalizes synchronously
      // (06-fluxos.md SS10); a request against a `queued`/`running`
      // migration only finalizes immediately when nothing was in flight —
      // otherwise it comes back `cancellation_requested`, and this view
      // stays open so the user can watch it finish (07-roadmap.md Phase 8).
      onSuccess: (result) => {
        if (result.status === 'cancelled') onStartOver()
      },
    })
  }

  return (
    <div className="rounded-lg border border-gray-200 p-4 dark:border-gray-800">
      {migrationQuery.isLoading && (
        <p className="text-sm text-gray-500 dark:text-gray-400">Loading migration…</p>
      )}
      {migrationQuery.isError && (
        <p role="alert" className="text-sm text-red-600 dark:text-red-400">
          Could not load this migration's status.
        </p>
      )}
      {migration && migration.status === 'failed' && (
        <p role="alert" className="text-sm text-red-600 dark:text-red-400">
          Inventory failed. Please try again.
        </p>
      )}
      {migration && migration.status === 'cancelled' && (
        <p className="text-sm text-gray-600 dark:text-gray-400">This migration was cancelled.</p>
      )}
      {cancellationRequested && (
        <p className="text-sm text-gray-600 dark:text-gray-400">
          Cancelling — finishing up work already in progress…
        </p>
      )}
      {migration && migration.status === 'ready_for_confirmation' && (
        <DryRunReview
          migration={migration}
          photosConnected={photosConnected}
          cleanupEnabled={cleanupEnabled}
          onCleanupEnabledChange={setCleanupEnabled}
          isConfirming={confirmMigration.isPending}
          onConfirm={() => {
            if (migration.confirmationVersion !== null) {
              confirmMigration.mutate({
                migrationId,
                confirmationVersion: migration.confirmationVersion,
                cleanupEnabled,
              })
            }
          }}
        />
      )}
      {migration && ['inventory_queued', 'inventory_running'].includes(migration.status) && (
        <ProgressSummary migration={migration} />
      )}
      {migration &&
        (['queued', 'running', 'cancellation_requested'].includes(migration.status) ||
          MIGRATION_TERMINAL_STATUSES.has(migration.status)) && (
          <ExecutionProgress
            migration={migration}
            migrationId={migrationId}
            photosConnected={photosConnected}
          />
        )}

      <div className="mt-4 flex gap-2">
        {canRetryMigration && (
          <button
            type="button"
            onClick={() => retryMigration.mutate(migrationId)}
            disabled={retryMigration.isPending}
            className="rounded-md bg-blue-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {retryMigration.isPending ? 'Retrying…' : 'Retry migration'}
          </button>
        )}
        {canCancel && (
          <button
            type="button"
            onClick={requestCancel}
            disabled={cancelMigration.isPending || cancellationRequested}
            className="rounded-md border border-red-300 px-3 py-1.5 text-sm font-medium text-red-700 hover:bg-red-50 disabled:opacity-50 dark:border-red-800 dark:text-red-400 dark:hover:bg-red-950"
          >
            {cancelMigration.isPending || cancellationRequested
              ? 'Cancelling…'
              : 'Cancel migration'}
          </button>
        )}
        <button
          type="button"
          onClick={() => {
            // A pending migration must be resolved before moving on — never
            // leave an unconfirmed/uncancelled draft orphaned in the
            // database just because the user wanted to look at something
            // else (raised by the user after testing the Phase 4 UI).
            if (canCancelNow) {
              cancelMigration.mutate(migrationId, { onSuccess: onStartOver })
            } else {
              onStartOver()
            }
          }}
          disabled={cancelMigration.isPending}
          className="rounded-md border border-gray-300 px-3 py-1.5 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50 dark:border-gray-700 dark:text-gray-200 dark:hover:bg-gray-900"
        >
          Start a new migration
        </button>
      </div>
    </div>
  )
}
