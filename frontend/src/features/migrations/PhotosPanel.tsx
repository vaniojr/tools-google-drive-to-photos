import { useState } from 'react'
import type { DragEvent } from 'react'

import type { SelectedFolder } from '../../api/migrationsApi'
import { MigrationStatusView } from './MigrationStatusView'
import { useCreateMigration } from './useMigrations'

type DragPayload = {
  folders: SelectedFolder[]
}

function parseDragPayload(event: DragEvent): SelectedFolder[] | null {
  const raw = event.dataTransfer.getData('application/json')
  if (!raw) {
    return null
  }
  try {
    const payload = JSON.parse(raw) as DragPayload
    return Array.isArray(payload.folders) ? payload.folders : null
  } catch {
    return null
  }
}

/**
 * The drop target for folders dragged out of the Drive Explorer
 * (06-fluxos.md SS7: "Drop on Photos Panel -> Create Migration Draft ->
 * Queue Inventory Job"). Plain HTML5 drag-and-drop — no react-dnd — since
 * this is the only drop target in the app; the Drive Explorer's rows are
 * already native-draggable from Phase 2 (DEC-046-style scope decision).
 */
type PhotosPanelProps = {
  photosConnected: boolean
}

export function PhotosPanel({ photosConnected }: PhotosPanelProps) {
  const [isDraggingOver, setIsDraggingOver] = useState(false)
  const [activeMigrationId, setActiveMigrationId] = useState<string | null>(null)
  const createMigration = useCreateMigration()

  if (activeMigrationId) {
    return (
      <MigrationStatusView
        migrationId={activeMigrationId}
        photosConnected={photosConnected}
        onStartOver={() => setActiveMigrationId(null)}
      />
    )
  }

  function handleDrop(event: DragEvent) {
    event.preventDefault()
    setIsDraggingOver(false)
    const folders = parseDragPayload(event)
    if (!folders || folders.length === 0) {
      return
    }
    createMigration.mutate(folders, {
      onSuccess: (migration) => setActiveMigrationId(migration.id),
    })
  }

  return (
    <div
      role="region"
      aria-label="Photos migration drop zone"
      onDragOver={(event) => {
        event.preventDefault()
        event.dataTransfer.dropEffect = 'copy'
        setIsDraggingOver(true)
      }}
      onDragLeave={() => setIsDraggingOver(false)}
      onDrop={handleDrop}
      className={`rounded-lg border-2 border-dashed p-6 text-center transition-colors ${
        isDraggingOver
          ? 'border-blue-400 bg-blue-50 dark:border-blue-600 dark:bg-blue-950'
          : 'border-gray-300 dark:border-gray-700'
      }`}
    >
      <p className="text-sm text-gray-600 dark:text-gray-400">
        Drag folders here from your Google Drive to start a migration.
      </p>
      {createMigration.isPending && (
        <p className="mt-2 text-xs text-gray-500 dark:text-gray-400">Creating migration…</p>
      )}
      {createMigration.isError && (
        <p role="alert" className="mt-2 text-xs text-red-600 dark:text-red-400">
          Could not create the migration. Please try again.
        </p>
      )}
    </div>
  )
}
