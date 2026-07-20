import { apiGet, apiPost, buildApiUrl } from './client'

export type ExportType =
  | 'unsupported_files_csv'
  | 'failed_items_csv'
  | 'manual_actions_csv'
  | 'migration_summary_csv'
  | 'audit_summary_csv'

export type Export = {
  id: string
  migrationId: string
  exportType: string
  status: string
  fileName: string | null
  sizeBytes: number | null
  expiresAt: string | null
  lastErrorMessage: string | null
  createdAt: string
  completedAt: string | null
}

// Only creates the `pending` row and queues async generation
// (07-roadmap.md Phase 9 "CSV exports") — the file itself isn't ready
// immediately, poll `listExports` until its status settles.
export function requestExport(migrationId: string, exportType: ExportType): Promise<Export> {
  return apiPost<Export>(`/api/migrations/${migrationId}/exports`, { exportType })
}

export function listExports(migrationId: string): Promise<Export[]> {
  return apiGet<Export[]>(`/api/migrations/${migrationId}/exports`)
}

// Not a JSON response (a raw CSV file) — must be used as a real
// navigation (an anchor href), never through `apiGet`.
export function getExportDownloadUrl(migrationId: string, exportId: string): string {
  return buildApiUrl(`/api/migrations/${migrationId}/exports/${exportId}/download`)
}
