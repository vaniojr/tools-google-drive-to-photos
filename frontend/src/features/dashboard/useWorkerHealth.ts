import { useQuery } from '@tanstack/react-query'

import { getWorkerHealth } from '../../api/workersApi'
import { workerKeys } from '../../api/queryKeys'

export function useWorkerHealth() {
  return useQuery({
    queryKey: workerKeys.health,
    queryFn: getWorkerHealth,
    refetchInterval: 15_000,
  })
}
