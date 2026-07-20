import { useQuery } from '@tanstack/react-query'

import { getDashboardSummary } from '../../api/dashboardApi'
import { dashboardKeys } from '../../api/queryKeys'

export function useDashboardSummary() {
  return useQuery({
    queryKey: dashboardKeys.summary,
    queryFn: getDashboardSummary,
  })
}
