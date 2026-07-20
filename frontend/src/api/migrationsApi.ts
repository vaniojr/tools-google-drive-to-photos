import { apiGet, apiPost } from './client'

export type SelectedFolder = {
  driveFolderId: string
  name: string
}

export type MigrationFolder = {
  id: string
  googleDriveFolderId: string
  sourceName: string
  status: string
  totalFileCount: number
  supportedFileCount: number
  unsupportedFileCount: number
  totalBytes: number
  targetAlbumTitle: string | null
}

export type DryRunFolder = {
  driveFolderId: string
  sourceName: string
  targetAlbumTitle: string | null
  supportedPhotos: number
  supportedVideos: number
  unsupportedFiles: number
  totalBytes: number
}

export type DryRun = {
  version: number
  generatedAt: string
  folders: DryRunFolder[]
  warnings: string[]
  cleanupEnabled: boolean
}

export type Migration = {
  id: string
  status: string
  requestedFolderCount: number
  totalFolderCount: number
  totalFileCount: number
  supportedFileCount: number
  unsupportedFileCount: number
  completedFileCount: number
  failedFileCount: number
  cleanupFailedCount: number
  totalBytes: number
  processedBytes: number
  isCleanupEnabled: boolean
  confirmationVersion: number | null
  dryRun: DryRun | null
  folders: MigrationFolder[]
}

export type MigrationSummary = {
  id: string
  status: string
  totalFolderCount: number
  totalFileCount: number
  supportedFileCount: number
  unsupportedFileCount: number
  completedFileCount: number
  failedFileCount: number
  cleanupFailedCount: number
  isCleanupEnabled: boolean
  createdAt: string
  completedAt: string | null
}

export type MigrationsPage = {
  migrations: MigrationSummary[]
  totalCount: number
}

// Newest first, paginated (07-roadmap.md Phase 9 "Migration history") —
// deliberately lighter than `Migration` (no folders/dry-run) since this is
// a list, not a detail view.
export function listMigrations(
  args: { limit?: number; offset?: number } = {},
): Promise<MigrationsPage> {
  const params = new URLSearchParams()
  if (args.limit !== undefined) params.set('limit', String(args.limit))
  if (args.offset !== undefined) params.set('offset', String(args.offset))
  const query = params.toString()
  return apiGet<MigrationsPage>(`/api/migrations${query ? `?${query}` : ''}`)
}

export function createMigration(folders: SelectedFolder[]): Promise<Migration> {
  return apiPost<Migration>('/api/migrations', { folders })
}

export function getMigration(migrationId: string): Promise<Migration> {
  return apiGet<Migration>(`/api/migrations/${migrationId}`)
}

export function generateDryRun(migrationId: string): Promise<Migration> {
  return apiPost<Migration>(`/api/migrations/${migrationId}/dry-run`)
}

export function confirmMigration(
  migrationId: string,
  args: { confirmationVersion: number; cleanupEnabled: boolean },
): Promise<Migration> {
  return apiPost<Migration>(`/api/migrations/${migrationId}/confirm`, args)
}

export function cancelMigration(migrationId: string): Promise<Migration> {
  return apiPost<Migration>(`/api/migrations/${migrationId}/cancel`)
}

export function retryMigration(migrationId: string): Promise<Migration> {
  return apiPost<Migration>(`/api/migrations/${migrationId}/retry`)
}

export function retryMigrationFolder(migrationId: string, folderId: string): Promise<Migration> {
  return apiPost<Migration>(`/api/migrations/${migrationId}/folders/${folderId}/retry`)
}
