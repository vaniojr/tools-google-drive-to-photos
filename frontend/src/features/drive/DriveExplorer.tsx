import { useRef, useState } from 'react'
import type { DragEvent } from 'react'

import type { DriveFolder } from '../../api/driveApi'
import { ConnectDrivePrompt } from './ConnectDrivePrompt'
import { DriveBreadcrumb } from './DriveBreadcrumb'
import { DriveFolderTree } from './DriveFolderTree'
import { DriveSearchPanel } from './DriveSearchPanel'
import { EMPTY_SELECTION, applyRowClick, selectionForDrag } from './driveSelection'
import type { SelectionModifiers } from './driveSelection'

type DriveExplorerProps = {
  driveConnected: boolean
}

/**
 * Orchestrates the Drive Explorer panel (07-roadmap.md Phase 2). Owns the
 * only two pieces of state that must be shared across the tree and search
 * results: the overall selection and the breadcrumb path of the last
 * clicked folder. Everything else (expand/collapse, per-node pagination)
 * stays local to the component that renders it.
 *
 * `knownFoldersRef` is a side-channel id -> folder registry, populated as
 * the tree and search results load data, not just when a row is clicked —
 * a shift-range selection can include rows the user never directly clicked,
 * so click-time capture alone would miss their names. It is a ref (not
 * state) because populating it must never itself trigger a re-render.
 */
export function DriveExplorer({ driveConnected }: DriveExplorerProps) {
  const [selection, setSelection] = useState(EMPTY_SELECTION)
  const [breadcrumbPath, setBreadcrumbPath] = useState<DriveFolder[]>([])
  const knownFoldersRef = useRef(new Map<string, DriveFolder>())

  if (!driveConnected) {
    return <ConnectDrivePrompt />
  }

  function handleFoldersLoaded(folders: DriveFolder[]) {
    for (const folder of folders) {
      knownFoldersRef.current.set(folder.id, folder)
    }
  }

  function handleSelectFolder(
    folder: DriveFolder,
    ancestors: DriveFolder[],
    siblingIds: string[],
    modifiers: SelectionModifiers,
  ) {
    setSelection((current) => applyRowClick(current, folder.id, siblingIds, modifiers))
    setBreadcrumbPath([...ancestors, folder])
  }

  function handleDragFolder(folder: DriveFolder, event: DragEvent) {
    const next = selectionForDrag(selection, folder.id)
    if (next !== selection) {
      setSelection(next)
    }
    const draggedFolders = [...next.selectedIds]
      .map((id) => knownFoldersRef.current.get(id))
      .filter((known): known is DriveFolder => known !== undefined)
    event.dataTransfer.setData(
      'application/json',
      JSON.stringify({
        folders: draggedFolders.map((known) => ({ driveFolderId: known.id, name: known.name })),
      }),
    )
    event.dataTransfer.effectAllowed = 'copy'
  }

  const selectedCount = selection.selectedIds.size

  return (
    <div className="space-y-3">
      <DriveSearchPanel
        selectedIds={selection.selectedIds}
        onSelectFolder={handleSelectFolder}
        onDragFolder={handleDragFolder}
        onFoldersLoaded={handleFoldersLoaded}
      />
      <DriveBreadcrumb path={breadcrumbPath} />
      <DriveFolderTree
        selectedIds={selection.selectedIds}
        onSelectFolder={handleSelectFolder}
        onDragFolder={handleDragFolder}
        onFoldersLoaded={handleFoldersLoaded}
      />
      <p className="text-xs text-gray-500 dark:text-gray-400">
        {selectedCount === 0
          ? 'No folders selected yet.'
          : `${selectedCount} folder${selectedCount === 1 ? '' : 's'} selected.`}
      </p>
    </div>
  )
}
