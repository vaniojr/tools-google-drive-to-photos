import { CONNECT_PHOTOS_URL } from '../../api/authApi'

export function ConnectPhotosPrompt() {
  return (
    <div className="rounded-lg border border-dashed border-gray-300 p-6 text-center dark:border-gray-700">
      <p className="text-sm text-gray-600 dark:text-gray-400">
        Connect your Google Photos account so this migration can create an album and upload your
        photos and videos.
      </p>
      {/* A real navigation, not a button+fetch — same reasoning as
          ConnectDrivePrompt.tsx (DEC-007). */}
      <a
        href={CONNECT_PHOTOS_URL}
        className="mt-4 inline-flex items-center justify-center rounded-md border border-gray-300 px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 dark:border-gray-700 dark:text-gray-200 dark:hover:bg-gray-900"
      >
        Connect Google Photos
      </a>
    </div>
  )
}
