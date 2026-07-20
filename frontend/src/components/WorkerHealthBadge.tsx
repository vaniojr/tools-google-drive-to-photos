import { useWorkerHealth } from '../features/dashboard/useWorkerHealth'

/**
 * Worker registration/heartbeat status (07-roadmap.md Phase 9 "Worker
 * status"). Silent (renders nothing) while loading, on error, or before any
 * worker has ever registered — this is a secondary operational indicator,
 * not something that should ever compete with a real page error.
 */
export function WorkerHealthBadge() {
  const query = useWorkerHealth()
  const workers = query.data ?? []

  if (query.isLoading || query.isError || workers.length === 0) {
    return null
  }

  const allHealthy = workers.every((worker) => worker.isHealthy)

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-medium ${
        allHealthy
          ? 'bg-green-100 text-green-800 dark:bg-green-950 dark:text-green-300'
          : 'bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300'
      }`}
    >
      <span
        className={`h-1.5 w-1.5 rounded-full ${allHealthy ? 'bg-green-500' : 'bg-amber-500'}`}
      />
      {allHealthy ? 'Worker healthy' : 'Worker issue'}
    </span>
  )
}
