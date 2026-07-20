import { useNavigate, useParams } from 'react-router-dom'

import { useSession } from '../features/auth/useAuth'
import { AuditTimelinePanel } from '../features/migrations/AuditTimelinePanel'
import { ExportsPanel } from '../features/migrations/ExportsPanel'
import { MigrationStatusView } from '../features/migrations/MigrationStatusView'
import { ReviewItemsPanel } from '../features/migrations/ReviewItemsPanel'

/**
 * Deep-linkable migration detail (07-roadmap.md Phase 9 "Migration
 * details") — reachable from `MigrationHistoryPage`, unlike
 * `PhotosPanel`'s inline view of a migration just created, which stays
 * client-state-only.
 */
export function MigrationDetailPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const session = useSession()
  const photosConnected = session.data?.photosConnected ?? false

  if (!id) {
    return (
      <p role="alert" className="text-sm text-red-600 dark:text-red-400">
        Migration not found.
      </p>
    )
  }

  return (
    <section className="space-y-6">
      <MigrationStatusView
        migrationId={id}
        photosConnected={photosConnected}
        onStartOver={() => navigate('/')}
      />
      <ReviewItemsPanel migrationId={id} kind="errors" title="Errors" />
      <ReviewItemsPanel migrationId={id} kind="unsupported" title="Unsupported files" />
      <ExportsPanel migrationId={id} />
      <AuditTimelinePanel migrationId={id} />
    </section>
  )
}
