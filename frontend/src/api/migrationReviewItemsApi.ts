import { apiGet } from './client'

export type ReviewItemKind = 'errors' | 'unsupported'

export type MigrationReviewItem = {
  id: string
  migrationFolderId: string
  folderSourceName: string
  googleDriveFileId: string
  fileName: string
  compatibilityStatus: string
  status: string
  sizeBytes: number | null
  lastErrorCode: string | null
  lastErrorMessage: string | null
  isRetryable: boolean
}

export type MigrationReviewItemsPage = {
  items: MigrationReviewItem[]
  totalCount: number
}

// Cross-folder "Error panel"/"Unsupported file panel" (07-roadmap.md
// Phase 9) — unlike `listMigrationItems`, this scans every folder of the
// migration, not just one.
export function getMigrationReviewItems(
  migrationId: string,
  kind: ReviewItemKind,
  args: { limit?: number; offset?: number } = {},
): Promise<MigrationReviewItemsPage> {
  const params = new URLSearchParams({ kind })
  if (args.limit !== undefined) params.set('limit', String(args.limit))
  if (args.offset !== undefined) params.set('offset', String(args.offset))
  return apiGet<MigrationReviewItemsPage>(
    `/api/migrations/${migrationId}/review-items?${params.toString()}`,
  )
}
