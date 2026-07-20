import type { DragEvent, MouseEvent } from 'react'

import type { DriveFolder } from '../../api/driveApi'

type DriveFolderRowProps = {
  folder: DriveFolder
  depth: number
  isSelected: boolean
  isExpandable: boolean
  isExpanded?: boolean
  onToggleExpand?: () => void
  onRowClick: (event: MouseEvent) => void
  onDragStart: (event: DragEvent) => void
}

/**
 * Shared row presentation for both the folder tree and the flat search
 * results (08-testes.md SS8 component targets: "Drive folder tree",
 * "folder expansion", "multiple selection", "drag and drop").
 */
export function DriveFolderRow({
  folder,
  depth,
  isSelected,
  isExpandable,
  isExpanded = false,
  onToggleExpand,
  onRowClick,
  onDragStart,
}: DriveFolderRowProps) {
  return (
    <div
      role="treeitem"
      aria-selected={isSelected}
      aria-expanded={isExpandable ? isExpanded : undefined}
      draggable
      onDragStart={onDragStart}
      onClick={onRowClick}
      style={{ paddingInlineStart: `${depth * 1.25 + 0.5}rem` }}
      className={`flex cursor-pointer select-none items-center gap-1.5 rounded-md py-1.5 pr-2 text-sm ${
        isSelected
          ? 'bg-blue-50 text-blue-900 dark:bg-blue-950 dark:text-blue-100'
          : 'text-gray-700 hover:bg-gray-50 dark:text-gray-300 dark:hover:bg-gray-900'
      }`}
    >
      {isExpandable ? (
        <button
          type="button"
          aria-label={isExpanded ? `Collapse ${folder.name}` : `Expand ${folder.name}`}
          onClick={(event) => {
            event.stopPropagation()
            onToggleExpand?.()
          }}
          className="flex h-4 w-4 shrink-0 items-center justify-center text-gray-400 dark:text-gray-500"
        >
          {isExpanded ? '▾' : '▸'}
        </button>
      ) : (
        <span className="h-4 w-4 shrink-0" />
      )}
      <span className="truncate">{folder.name}</span>
    </div>
  )
}
