import { useQuery } from '@tanstack/react-query'

import { getMigrationReviewItems, type ReviewItemKind } from '../../api/migrationReviewItemsApi'
import { migrationKeys } from '../../api/queryKeys'

/**
 * Cross-folder "Error panel"/"Unsupported file panel" (07-roadmap.md
 * Phase 9) — the user never has to expand every folder one at a time to
 * find what needs review.
 */
export function useReviewItems(migrationId: string, kind: ReviewItemKind) {
  return useQuery({
    queryKey: migrationKeys.reviewItems(migrationId, kind),
    queryFn: () => getMigrationReviewItems(migrationId, kind, { limit: 100 }),
  })
}
