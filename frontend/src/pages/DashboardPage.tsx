import { HealthStatusCard } from '../components/HealthStatusCard'
import { DashboardSummaryCards } from '../features/dashboard/DashboardSummaryCards'
import { DriveExplorer } from '../features/drive/DriveExplorer'
import { useLiveness, useReadiness } from '../features/health/useHealthStatus'
import { useSession } from '../features/auth/useAuth'
import { AlbumsPanel } from '../features/migrations/AlbumsPanel'
import { PhotosPanel } from '../features/migrations/PhotosPanel'

/**
 * Dashboard hosts the Drive Explorer and Photos panels side by side
 * (07-roadmap.md Phase 2 called the explorer a "panel" rather than its own
 * route specifically so Phase 3 could add this drop target alongside it —
 * 06-fluxos.md SS7 drag-and-drop needs both visible at once).
 */
export function DashboardPage() {
  const liveness = useLiveness()
  const readiness = useReadiness()
  const session = useSession()
  const driveConnected = session.data?.driveConnected ?? false
  const photosConnected = session.data?.photosConnected ?? false

  return (
    <section>
      <h2 className="text-base font-medium text-gray-700 dark:text-gray-300">Overview</h2>
      <div className="mt-4">
        <DashboardSummaryCards />
      </div>

      <h2 className="mt-8 text-base font-medium text-gray-700 dark:text-gray-300">System status</h2>
      <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
        <HealthStatusCard
          label="Backend liveness"
          isLoading={liveness.isLoading}
          isError={liveness.isError}
          status={liveness.data?.status}
        />
        <HealthStatusCard
          label="Backend readiness"
          isLoading={readiness.isLoading}
          isError={readiness.isError}
          status={readiness.data?.status}
        />
      </div>

      <h2 className="mt-8 text-base font-medium text-gray-700 dark:text-gray-300">
        Migrate your photos
      </h2>
      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div>
          <h3 className="text-sm font-medium text-gray-600 dark:text-gray-400">
            Google Drive folders
          </h3>
          <div className="mt-2">
            <DriveExplorer driveConnected={driveConnected} />
          </div>
        </div>
        {driveConnected && (
          <div>
            <h3 className="text-sm font-medium text-gray-600 dark:text-gray-400">
              Drop folders here to migrate
            </h3>
            <div className="mt-2">
              <PhotosPanel photosConnected={photosConnected} />
            </div>
          </div>
        )}
      </div>

      {driveConnected && (
        <>
          <h2 className="mt-8 text-base font-medium text-gray-700 dark:text-gray-300">
            Your Google Photos albums
          </h2>
          <div className="mt-2">
            <AlbumsPanel />
          </div>
        </>
      )}
    </section>
  )
}
