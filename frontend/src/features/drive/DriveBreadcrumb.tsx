import type { DriveFolder } from '../../api/driveApi'

type DriveBreadcrumbProps = {
  path: DriveFolder[]
}

/**
 * Shows the ancestor path of the most recently clicked folder. Built
 * entirely from tree state already available on the client (the chain of
 * folders the user expanded to reach it) — no extra backend endpoint
 * needed to resolve a folder's ancestry.
 */
export function DriveBreadcrumb({ path }: DriveBreadcrumbProps) {
  if (path.length === 0) {
    return <p className="text-xs text-gray-400 dark:text-gray-500">No folder selected</p>
  }

  return (
    <nav
      aria-label="Selected folder path"
      className="flex flex-wrap items-center gap-1 text-xs text-gray-500 dark:text-gray-400"
    >
      <span>My Drive</span>
      {path.map((folder) => (
        <span key={folder.id} className="flex items-center gap-1">
          <span aria-hidden="true">/</span>
          <span className="text-gray-700 dark:text-gray-300">{folder.name}</span>
        </span>
      ))}
    </nav>
  )
}
