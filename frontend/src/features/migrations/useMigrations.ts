import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { listMigrationItems, retryMigrationItem } from '../../api/migrationItemsApi'
import {
  cancelMigration,
  confirmMigration,
  createMigration,
  generateDryRun,
  getMigration,
  listMigrations,
  retryMigration,
  retryMigrationFolder,
  type Migration,
} from '../../api/migrationsApi'
import { migrationKeys } from '../../api/queryKeys'

// `cancellation_requested` keeps polling too — it is still changing on its
// own (07-roadmap.md Phase 8: finalizes to `cancelled` once nothing is
// left in flight) even though no new work is being claimed for it.
const ACTIVE_STATUSES = new Set([
  'inventory_queued',
  'inventory_running',
  'queued',
  'running',
  'cancellation_requested',
])

function cacheMigration(queryClient: ReturnType<typeof useQueryClient>, migration: Migration) {
  queryClient.setQueryData(migrationKeys.detail(migration.id), migration)
}

export function useCreateMigration() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: createMigration,
    onSuccess: (migration) => cacheMigration(queryClient, migration),
  })
}

/**
 * Polls while inventory is still running, and stops once the migration
 * reaches a state Phase 3 doesn't move past on its own — no SSE/websocket
 * until Phase 9 (07-roadmap.md).
 */
export function useMigration(migrationId: string | null) {
  return useQuery({
    queryKey: migrationKeys.detail(migrationId ?? 'none'),
    queryFn: () => getMigration(migrationId as string),
    enabled: migrationId !== null,
    refetchInterval: (query) =>
      ACTIVE_STATUSES.has(query.state.data?.status ?? '') ? 2000 : false,
  })
}

/**
 * Migration history, newest first (07-roadmap.md Phase 9 "Migration
 * history") — a plain one-shot paginated fetch, no polling: past migrations
 * don't change on their own the way an in-progress one does.
 */
export function useMigrationHistory(args: { limit?: number; offset?: number } = {}) {
  const limit = args.limit ?? 20
  const offset = args.offset ?? 0
  return useQuery({
    queryKey: migrationKeys.list(limit, offset),
    queryFn: () => listMigrations({ limit, offset }),
  })
}

export function useGenerateDryRun() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: generateDryRun,
    onSuccess: (migration) => cacheMigration(queryClient, migration),
  })
}

export function useConfirmMigration() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (args: {
      migrationId: string
      confirmationVersion: number
      cleanupEnabled: boolean
    }) =>
      confirmMigration(args.migrationId, {
        confirmationVersion: args.confirmationVersion,
        cleanupEnabled: args.cleanupEnabled,
      }),
    onSuccess: (migration) => cacheMigration(queryClient, migration),
  })
}

export function useCancelMigration() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: cancelMigration,
    onSuccess: (migration) => cacheMigration(queryClient, migration),
  })
}

export const MIGRATION_ITEMS_PAGE_SIZE = 200

/**
 * Per-file progress, loaded only when `enabled` (07-roadmap.md Phase 6) —
 * a folder can hold thousands of files, so this must never be fetched
 * eagerly for every folder the way `useMigration` polls the main resource.
 * `limit` defaults to one page (`MIGRATION_ITEMS_PAGE_SIZE`) — the caller
 * bumps it (e.g. on a "Load more files" click) to fetch a larger page from
 * the start rather than merging separate pages client-side, since a
 * migration folder realistically holds hundreds, not tens of thousands, of
 * items.
 */
export function useMigrationItems(
  migrationId: string,
  folderId: string,
  enabled: boolean,
  limit: number = MIGRATION_ITEMS_PAGE_SIZE,
) {
  return useQuery({
    queryKey: migrationKeys.itemsPage(migrationId, folderId, limit),
    queryFn: () => listMigrationItems(migrationId, folderId, { limit }),
    enabled,
    refetchInterval: enabled ? 3000 : false,
  })
}

// The three retry mutations below (07-roadmap.md Phase 8, FR-016) all
// reopen the migration/folder they touch back toward `running`/
// `processing`, so re-caching the returned `Migration` is enough to
// resume `useMigration`'s own polling automatically.

export function useRetryMigration() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: retryMigration,
    onSuccess: (migration) => cacheMigration(queryClient, migration),
  })
}

export function useRetryMigrationFolder() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (args: { migrationId: string; folderId: string }) =>
      retryMigrationFolder(args.migrationId, args.folderId),
    onSuccess: (migration) => cacheMigration(queryClient, migration),
  })
}

export function useRetryMigrationItem() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (args: { migrationId: string; folderId: string; itemId: string }) =>
      retryMigrationItem(args.migrationId, args.itemId),
    onSuccess: (_item, variables) => {
      // The item response alone doesn't carry the reopened
      // migration/folder status — invalidate both instead of trying to
      // hand-patch the cache.
      queryClient.invalidateQueries({ queryKey: migrationKeys.detail(variables.migrationId) })
      queryClient.invalidateQueries({
        queryKey: migrationKeys.items(variables.migrationId, variables.folderId),
      })
      // This same retry action is also triggerable from the cross-folder
      // "Error panel" (`ReviewItemsPanel`), which has its own query keyed
      // per `kind` — invalidate both ("errors" and "unsupported") via the
      // shared prefix rather than needing this hook to know which kind
      // (if any) the caller currently has open.
      queryClient.invalidateQueries({
        queryKey: ['migrations', variables.migrationId, 'review-items'],
      })
    },
  })
}
