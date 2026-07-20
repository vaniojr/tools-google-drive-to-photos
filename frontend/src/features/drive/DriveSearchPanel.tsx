import { useEffect, useState } from 'react'
import type { DragEvent } from 'react'

import type { DriveFolder } from '../../api/driveApi'
import { DriveFolderRow } from './DriveFolderRow'
import type { SelectionModifiers } from './driveSelection'
import { useDriveFolderSearch } from './useDriveSearch'

type DriveSearchPanelProps = {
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

/**
 * Search results are a flat list — Drive's search API returns matches from
 * anywhere in the tree, not scoped to what's currently expanded — so
 * results are rendered without a breadcrumb (no ancestor data is available
 * for a folder the user hasn't browsed to).
 */
export function DriveSearchPanel({
  selectedIds,
  onSelectFolder,
  onDragFolder,
  onFoldersLoaded,
}: DriveSearchPanelProps) {
  const [query, setQuery] = useState('')
  const trimmedQuery = query.trim()
  const searchQuery = useDriveFolderSearch(trimmedQuery, { enabled: trimmedQuery.length > 0 })
  const results = searchQuery.data?.pages.flatMap((page) => page.folders) ?? []
  const resultIds = results.map((folder) => folder.id)

  useEffect(() => {
    if (results.length > 0) {
      onFoldersLoaded(results)
    }
  })

  return (
    <div>
      <label htmlFor="drive-folder-search" className="sr-only">
        Search Drive folders
      </label>
      <input
        id="drive-folder-search"
        type="search"
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        placeholder="Search folders by name…"
        className="w-full rounded-md border border-gray-300 px-3 py-1.5 text-sm dark:border-gray-700 dark:bg-gray-950 dark:text-gray-100"
      />

      {trimmedQuery.length > 0 && (
        <div className="mt-2">
          {searchQuery.isLoading && (
            <p className="text-sm text-gray-500 dark:text-gray-400">Searching…</p>
          )}
          {searchQuery.isError && (
            <p role="alert" className="text-sm text-red-600 dark:text-red-400">
              Search failed. Please try again.
            </p>
          )}
          {searchQuery.isSuccess && results.length === 0 && (
            <p className="text-sm text-gray-500 dark:text-gray-400">
              No folders match "{trimmedQuery}".
            </p>
          )}
          {results.length > 0 && (
            <div role="tree" aria-label="Search results" className="max-h-96 overflow-y-auto">
              {results.map((folder) => (
                <DriveFolderRow
                  key={folder.id}
                  folder={folder}
                  depth={0}
                  isSelected={selectedIds.has(folder.id)}
                  isExpandable={false}
                  onRowClick={(event) =>
                    onSelectFolder(folder, [], resultIds, {
                      ctrlOrCmd: event.ctrlKey || event.metaKey,
                      shift: event.shiftKey,
                    })
                  }
                  onDragStart={(event) => onDragFolder(folder, event)}
                />
              ))}
              {searchQuery.hasNextPage && (
                <button
                  type="button"
                  onClick={() => searchQuery.fetchNextPage()}
                  disabled={searchQuery.isFetchingNextPage}
                  className="py-1 pl-2 text-xs font-medium text-blue-600 hover:underline disabled:opacity-50 dark:text-blue-400"
                >
                  {searchQuery.isFetchingNextPage ? 'Loading…' : 'Load more'}
                </button>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
