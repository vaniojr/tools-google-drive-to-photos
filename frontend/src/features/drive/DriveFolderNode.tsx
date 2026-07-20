import { useEffect, useState } from 'react'
import type { DragEvent } from 'react'

import type { DriveFolder } from '../../api/driveApi'
import type { SelectionModifiers } from './driveSelection'
import { DriveFolderRow } from './DriveFolderRow'
import { useDriveFolderChildren } from './useDriveFolders'

type DriveFolderNodeProps = {
  folder: DriveFolder
  ancestors: DriveFolder[]
  depth: number
  siblingIds: string[]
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

function indentStyle(depth: number) {
  return { paddingInlineStart: `${depth * 1.25 + 0.5}rem` }
}

/**
 * One tree node, lazily fetching its own children only once expanded
 * (06-fluxos.md SS5: "Subfolders are requested only when expanded").
 */
export function DriveFolderNode({
  folder,
  ancestors,
  depth,
  siblingIds,
  selectedIds,
  onSelectFolder,
  onDragFolder,
  onFoldersLoaded,
}: DriveFolderNodeProps) {
  const [isExpanded, setIsExpanded] = useState(false)
  const childrenQuery = useDriveFolderChildren(folder.id, { enabled: isExpanded })
  const childFolders = childrenQuery.data?.pages.flatMap((page) => page.folders) ?? []
  const childIds = childFolders.map((child) => child.id)
  const childAncestors = [...ancestors, folder]

  useEffect(() => {
    if (childFolders.length > 0) {
      onFoldersLoaded(childFolders)
    }
  })

  return (
    <div role="group">
      <DriveFolderRow
        folder={folder}
        depth={depth}
        isSelected={selectedIds.has(folder.id)}
        isExpandable
        isExpanded={isExpanded}
        onToggleExpand={() => setIsExpanded((current) => !current)}
        onRowClick={(event) =>
          onSelectFolder(folder, ancestors, siblingIds, {
            ctrlOrCmd: event.ctrlKey || event.metaKey,
            shift: event.shiftKey,
          })
        }
        onDragStart={(event) => onDragFolder(folder, event)}
      />
      {isExpanded && (
        <div>
          {childrenQuery.isLoading && (
            <p
              className="py-1 text-xs text-gray-400 dark:text-gray-500"
              style={indentStyle(depth + 1)}
            >
              Loading…
            </p>
          )}
          {childrenQuery.isError && (
            <p
              role="alert"
              className="py-1 text-xs text-red-600 dark:text-red-400"
              style={indentStyle(depth + 1)}
            >
              Could not load this folder's contents.
            </p>
          )}
          {childrenQuery.isSuccess && childFolders.length === 0 && (
            <p
              className="py-1 text-xs text-gray-400 dark:text-gray-500"
              style={indentStyle(depth + 1)}
            >
              No subfolders
            </p>
          )}
          {childFolders.map((child) => (
            <DriveFolderNode
              key={child.id}
              folder={child}
              ancestors={childAncestors}
              depth={depth + 1}
              siblingIds={childIds}
              selectedIds={selectedIds}
              onSelectFolder={onSelectFolder}
              onDragFolder={onDragFolder}
              onFoldersLoaded={onFoldersLoaded}
            />
          ))}
          {childrenQuery.hasNextPage && (
            <button
              type="button"
              onClick={() => childrenQuery.fetchNextPage()}
              disabled={childrenQuery.isFetchingNextPage}
              style={indentStyle(depth + 1)}
              className="py-1 text-xs font-medium text-blue-600 hover:underline disabled:opacity-50 dark:text-blue-400"
            >
              {childrenQuery.isFetchingNextPage ? 'Loading…' : 'Load more'}
            </button>
          )}
        </div>
      )}
    </div>
  )
}
