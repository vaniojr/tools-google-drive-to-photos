import { useQuery } from '@tanstack/react-query'

import { healthKeys } from '../../api/queryKeys'
import { getLiveness, getReadiness } from '../../api/healthApi'

export function useLiveness() {
  return useQuery({
    queryKey: healthKeys.liveness,
    queryFn: getLiveness,
    refetchInterval: 15_000,
  })
}

export function useReadiness() {
  return useQuery({
    queryKey: healthKeys.readiness,
    queryFn: getReadiness,
    refetchInterval: 15_000,
  })
}
