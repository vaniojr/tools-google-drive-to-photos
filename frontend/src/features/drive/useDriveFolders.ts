import { useInfiniteQuery } from '@tanstack/react-query'

import { listDriveFolders } from '../../api/driveApi'
import { driveKeys } from '../../api/queryKeys'

/**
 * One page group per parent folder (07-roadmap.md Phase 2: lazy loading —
 * subfolders are only requested once a node is expanded).
 */
export function useDriveFolderChildren(parentId: string, options: { enabled: boolean }) {
  return useInfiniteQuery({
    queryKey: driveKeys.folders(parentId),
    queryFn: ({ pageParam }) => listDriveFolders(parentId, pageParam),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) => lastPage.nextPageToken,
    enabled: options.enabled,
  })
}
