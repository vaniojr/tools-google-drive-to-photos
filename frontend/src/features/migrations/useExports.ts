import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { type Export, type ExportType, listExports, requestExport } from '../../api/exportsApi'
import { migrationKeys } from '../../api/queryKeys'

const IN_PROGRESS_STATUSES = new Set(['pending', 'generating'])

/**
 * Polls while any export is still `pending`/`generating` (mirroring
 * `useMigration`'s `ACTIVE_STATUSES` pattern) so a freshly requested CSV
 * becomes downloadable without a manual refresh.
 */
export function useExports(migrationId: string) {
  return useQuery({
    queryKey: migrationKeys.exports(migrationId),
    queryFn: () => listExports(migrationId),
    refetchInterval: (query) =>
      (query.state.data ?? ([] as Export[])).some((item) => IN_PROGRESS_STATUSES.has(item.status))
        ? 2000
        : false,
  })
}

export function useRequestExport(migrationId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (exportType: ExportType) => requestExport(migrationId, exportType),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: migrationKeys.exports(migrationId) })
    },
  })
}
