import { apiGet, apiPost } from './client'

export type MigrationItemDetail = {
  id: string
  googleDriveFileId: string
  fileName: string
  compatibilityStatus: string
  status: string
  sizeBytes: number | null
  lastErrorCode: string | null
  lastErrorMessage: string | null
  isRetryable: boolean
}

// Lazy-loaded a page at a time — never inlined on the main migration
// response, which a folder with thousands of files would otherwise bloat.
export function listMigrationItems(
  migrationId: string,
  folderId: string,
  args: { limit?: number; offset?: number } = {},
): Promise<MigrationItemDetail[]> {
  const params = new URLSearchParams()
  if (args.limit !== undefined) params.set('limit', String(args.limit))
  if (args.offset !== undefined) params.set('offset', String(args.offset))
  const query = params.toString()
  return apiGet<MigrationItemDetail[]>(
    `/api/migrations/${migrationId}/folders/${folderId}/items${query ? `?${query}` : ''}`,
  )
}

export function retryMigrationItem(
  migrationId: string,
  itemId: string,
): Promise<MigrationItemDetail> {
  return apiPost<MigrationItemDetail>(`/api/migrations/${migrationId}/items/${itemId}/retry`)
}
