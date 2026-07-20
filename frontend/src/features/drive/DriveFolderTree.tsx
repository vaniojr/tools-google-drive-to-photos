import { useEffect } from 'react'
import type { DragEvent } from 'react'

import { DRIVE_ROOT, type DriveFolder } from '../../api/driveApi'
import { DriveFolderNode } from './DriveFolderNode'
import type { SelectionModifiers } from './driveSelection'
import { useDriveFolderChildren } from './useDriveFolders'

type DriveFolderTreeProps = {
  selectedIds: ReadonlySet<string>
  onSelectFolder: (
    folder: DriveFolder,
    ancestors: DriveFolder[],
    siblingIds: string[],
    modifiers: SelectionModifiers,
  ) => void
  onDragFolder: (folder: DriveFolder, event: DragEvent) => void
  onFoldersLoaded: (folders: DriveFolder[]) => void
}

export function DriveFolderTree({
  selectedIds,
  onSelectFolder,
  onDragFolder,
  onFoldersLoaded,
}: DriveFolderTreeProps) {
  const rootQuery = useDriveFolderChildren(DRIVE_ROOT, { enabled: true })
  const rootFolders = rootQuery.data?.pages.flatMap((page) => page.folders) ?? []
  const rootIds = rootFolders.map((folder) => folder.id)

  useEffect(() => {
    if (rootFolders.length > 0) {
      onFoldersLoaded(rootFolders)
    }
  })

  if (rootQuery.isLoading) {
    return <p className="text-sm text-gray-500 dark:text-gray-400">Loading your Drive folders…</p>
  }

  if (rootQuery.isError) {
    return (
      <p role="alert" className="text-sm text-red-600 dark:text-red-400">
        Could not load your Google Drive folders. Please try again.
      </p>
    )
  }

  if (rootFolders.length === 0) {
    return (
      <p className="text-sm text-gray-500 dark:text-gray-400">
        No folders found in your Google Drive.
      </p>
    )
  }

  return (
    <div role="tree" aria-label="Google Drive folders" className="max-h-96 overflow-y-auto">
      {rootFolders.map((folder) => (
        <DriveFolderNode
          key={folder.id}
          folder={folder}
          ancestors={[]}
          depth={0}
          siblingIds={rootIds}
          selectedIds={selectedIds}
          onSelectFolder={onSelectFolder}
          onDragFolder={onDragFolder}
          onFoldersLoaded={onFoldersLoaded}
        />
      ))}
      {rootQuery.hasNextPage && (
        <button
          type="button"
          onClick={() => rootQuery.fetchNextPage()}
          disabled={rootQuery.isFetchingNextPage}
          className="py-1 pl-2 text-xs font-medium text-blue-600 hover:underline disabled:opacity-50 dark:text-blue-400"
        >
          {rootQuery.isFetchingNextPage ? 'Loading…' : 'Load more'}
        </button>
      )}
    </div>
  )
}
