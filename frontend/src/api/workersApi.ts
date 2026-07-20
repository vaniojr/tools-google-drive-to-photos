import { apiGet } from './client'

export type WorkerHealthEntry = {
  id: string
  status: string
  isHealthy: boolean
  lastHeartbeatAt: string
  hostname: string | null
}

// `isHealthy` is precomputed backend-side against the same staleness
// threshold the Docker healthcheck uses (DEC-037) — never re-derive health
// from `lastHeartbeatAt` here.
export function getWorkerHealth(): Promise<WorkerHealthEntry[]> {
  return apiGet<WorkerHealthEntry[]>('/api/workers')
}
