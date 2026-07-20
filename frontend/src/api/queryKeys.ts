/**
 * Centralized, predictable query keys (10-coding-standards.md SS16).
 */
export const healthKeys = {
  liveness: ['health', 'liveness'] as const,
  readiness: ['health', 'readiness'] as const,
}

export const authKeys = {
  session: ['auth', 'session'] as const,
}

export const driveKeys = {
  folders: (parentId: string) => ['drive', 'folders', parentId] as const,
  search: (query: string) => ['drive', 'search', query] as const,
}

export const migrationKeys = {
  detail: (migrationId: string) => ['migrations', migrationId] as const,
  // Deliberately does NOT include `limit` — used as an invalidation prefix
  // that must match every page size's cache entry (see `itemsPage` below),
  // since TanStack Query's default `invalidateQueries` matching is
  // prefix-based.
  items: (migrationId: string, folderId: string) =>
    ['migrations', migrationId, 'folders', folderId, 'items'] as const,
  itemsPage: (migrationId: string, folderId: string, limit: number) =>
    [...migrationKeys.items(migrationId, folderId), limit] as const,
  list: (limit: number, offset: number) => ['migrations', 'list', limit, offset] as const,
  reviewItems: (migrationId: string, kind: string) =>
    ['migrations', migrationId, 'review-items', kind] as const,
  auditTimeline: (migrationId: string) => ['migrations', migrationId, 'audit-timeline'] as const,
  exports: (migrationId: string) => ['migrations', migrationId, 'exports'] as const,
}

export const albumKeys = {
  list: ['albums'] as const,
}

export const dashboardKeys = {
  summary: ['dashboard', 'summary'] as const,
}

export const workerKeys = {
  health: ['workers', 'health'] as const,
}
