import { apiGet } from './client'

export type AuditTimelineEvent = {
  id: string
  eventType: string
  createdAt: string
  migrationFolderId: string | null
  migrationItemId: string | null
  message: string | null
}

export type AuditTimelinePage = {
  events: AuditTimelineEvent[]
  totalCount: number
}

// The migration's immutable audit trail, newest first (07-roadmap.md
// Phase 9 "Audit timeline").
export function getAuditTimeline(
  migrationId: string,
  args: { limit?: number; offset?: number } = {},
): Promise<AuditTimelinePage> {
  const params = new URLSearchParams()
  if (args.limit !== undefined) params.set('limit', String(args.limit))
  if (args.offset !== undefined) params.set('offset', String(args.offset))
  const query = params.toString()
  return apiGet<AuditTimelinePage>(
    `/api/migrations/${migrationId}/audit-timeline${query ? `?${query}` : ''}`,
  )
}
