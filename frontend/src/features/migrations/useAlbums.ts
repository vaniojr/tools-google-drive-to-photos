import { useQuery } from '@tanstack/react-query'

import { listAlbums } from '../../api/albumsApi'
import { albumKeys } from '../../api/queryKeys'

export function useAlbums(enabled: boolean) {
  return useQuery({
    queryKey: albumKeys.list,
    queryFn: listAlbums,
    enabled,
  })
}
