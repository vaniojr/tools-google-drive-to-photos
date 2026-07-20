import { useInfiniteQuery } from '@tanstack/react-query'

import { searchDriveFolders } from '../../api/driveApi'
import { driveKeys } from '../../api/queryKeys'

export function useDriveFolderSearch(query: string, options: { enabled: boolean }) {
  return useInfiniteQuery({
    queryKey: driveKeys.search(query),
    queryFn: ({ pageParam }) => searchDriveFolders(query, pageParam),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) => lastPage.nextPageToken,
    enabled: options.enabled,
  })
}
