import { apiGet } from './client'

export type DashboardSummary = {
  totalMigrations: number
  activeMigrations: number
  totalAlbums: number
  completedFileCount: number
  processedBytes: number
  failedItemsCount: number
}

// Scoped to the caller's own migrations/albums (07-roadmap.md Phase 9
// "Dashboard").
export function getDashboardSummary(): Promise<DashboardSummary> {
  return apiGet<DashboardSummary>('/api/dashboard/summary')
}
