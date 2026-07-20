import { useQuery } from '@tanstack/react-query'

import { getAuditTimeline } from '../../api/auditTimelineApi'
import { migrationKeys } from '../../api/queryKeys'

export function useAuditTimeline(migrationId: string) {
  return useQuery({
    queryKey: migrationKeys.auditTimeline(migrationId),
    queryFn: () => getAuditTimeline(migrationId, { limit: 100 }),
  })
}
