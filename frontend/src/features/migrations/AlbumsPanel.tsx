import { useAlbums } from './useAlbums'

/**
 * Lists only albums this application created (07-roadmap.md Phase 5
 * "Managed album listing", 09-google-api.md SS56) — never the user's whole
 * Google Photos library.
 */
export function AlbumsPanel() {
  const albums = useAlbums(true)

  if (albums.isLoading) {
    return <p className="text-sm text-gray-500 dark:text-gray-400">Loading albums…</p>
  }
  if (albums.isError) {
    return (
      <p role="alert" className="text-sm text-red-600 dark:text-red-400">
        Could not load your albums.
      </p>
    )
  }
  if (!albums.data || albums.data.length === 0) {
    return (
      <p className="text-sm text-gray-500 dark:text-gray-400">
        No albums yet — they appear here once a confirmed migration creates one.
      </p>
    )
  }

  return (
    <ul className="space-y-1">
      {albums.data.map((album) => (
        <li
          key={album.id}
          className="flex items-center justify-between text-sm text-gray-700 dark:text-gray-300"
        >
          <span className="truncate">{album.title}</span>
          <span className="shrink-0 pl-2 text-xs text-gray-500 dark:text-gray-400">
            {album.mediaItemCount} item{album.mediaItemCount === 1 ? '' : 's'}
          </span>
        </li>
      ))}
    </ul>
  )
}
