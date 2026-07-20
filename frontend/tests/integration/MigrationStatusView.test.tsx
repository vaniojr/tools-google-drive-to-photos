import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { Migration } from '../../src/api/migrationsApi'
import { MigrationStatusView } from '../../src/features/migrations/MigrationStatusView'
import { renderWithProviders } from '../testUtils'

const {
  getMigration,
  generateDryRun,
  confirmMigration,
  cancelMigration,
  retryMigration,
  retryMigrationFolder,
  listMigrationItems,
  retryMigrationItem,
} = vi.hoisted(() => ({
  getMigration: vi.fn(),
  generateDryRun: vi.fn(),
  confirmMigration: vi.fn(),
  cancelMigration: vi.fn(),
  retryMigration: vi.fn(),
  retryMigrationFolder: vi.fn(),
  listMigrationItems: vi.fn(),
  retryMigrationItem: vi.fn(),
}))

vi.mock('../../src/api/migrationsApi', () => ({
  getMigration,
  generateDryRun,
  confirmMigration,
  cancelMigration,
  retryMigration,
  retryMigrationFolder,
}))

vi.mock('../../src/api/migrationItemsApi', () => ({
  listMigrationItems,
  retryMigrationItem,
}))

function makeMigration(overrides: Partial<Migration> = {}): Migration {
  return {
    id: 'migration-1',
    status: 'inventory_running',
    requestedFolderCount: 1,
    totalFolderCount: 0,
    totalFileCount: 0,
    supportedFileCount: 0,
    unsupportedFileCount: 0,
    completedFileCount: 0,
    failedFileCount: 0,
    cleanupFailedCount: 0,
    totalBytes: 0,
    processedBytes: 0,
    isCleanupEnabled: true,
    confirmationVersion: null,
    dryRun: null,
    folders: [
      {
        id: 'folder-row-1',
        googleDriveFolderId: 'drive-folder-1',
        sourceName: 'Japan',
        status: 'inventory_running',
        totalFileCount: 0,
        supportedFileCount: 0,
        unsupportedFileCount: 0,
        totalBytes: 0,
        targetAlbumTitle: null,
      },
    ],
    ...overrides,
  }
}

const READY_MIGRATION = makeMigration({
  status: 'ready_for_confirmation',
  totalFolderCount: 2,
  totalFileCount: 15,
  supportedFileCount: 13,
  unsupportedFileCount: 2,
  totalBytes: 1024 * 1024 * 5,
  folders: [
    {
      id: 'folder-row-1',
      googleDriveFolderId: 'drive-folder-1',
      sourceName: 'Japan',
      status: 'inventory_completed',
      totalFileCount: 10,
      supportedFileCount: 8,
      unsupportedFileCount: 2,
      totalBytes: 1024 * 1024 * 3,
      targetAlbumTitle: null,
    },
  ],
})

const DRY_RUN_MIGRATION = makeMigration({
  ...READY_MIGRATION,
  confirmationVersion: 1,
  dryRun: {
    version: 1,
    generatedAt: '2026-01-01T00:00:00Z',
    cleanupEnabled: true,
    warnings: ['"Japan" has 2 unsupported files that will stay in Google Drive.'],
    folders: [
      {
        driveFolderId: 'drive-folder-1',
        sourceName: 'Japan',
        targetAlbumTitle: 'Japan (2)',
        supportedPhotos: 6,
        supportedVideos: 2,
        unsupportedFiles: 2,
        totalBytes: 1024 * 1024 * 3,
      },
    ],
  },
})

describe('MigrationStatusView', () => {
  beforeEach(() => {
    getMigration.mockReset()
    generateDryRun.mockReset()
    confirmMigration.mockReset()
    cancelMigration.mockReset()
    retryMigration.mockReset()
    retryMigrationFolder.mockReset()
    listMigrationItems.mockReset()
    retryMigrationItem.mockReset()
  })

  it('shows per-folder progress while inventory is running', async () => {
    getMigration.mockResolvedValue(makeMigration())

    renderWithProviders(
      <MigrationStatusView
        migrationId="migration-1"
        photosConnected={true}
        onStartOver={vi.fn()}
      />,
    )

    await waitFor(() => {
      expect(screen.getByText(/analyzing your folders/i)).toBeInTheDocument()
      expect(screen.getByText('Japan')).toBeInTheDocument()
      expect(screen.getByText('Analyzing…')).toBeInTheDocument()
    })
  })

  it('automatically generates a dry run once inventory is ready', async () => {
    getMigration.mockResolvedValue(READY_MIGRATION)
    generateDryRun.mockResolvedValue(DRY_RUN_MIGRATION)

    renderWithProviders(
      <MigrationStatusView
        migrationId="migration-1"
        photosConnected={true}
        onStartOver={vi.fn()}
      />,
    )

    await waitFor(() => {
      expect(generateDryRun).toHaveBeenCalled()
    })
    expect(generateDryRun.mock.calls[0][0]).toBe('migration-1')
  })

  it('shows planned album titles, counts and warnings once the dry run is ready', async () => {
    getMigration.mockResolvedValue(DRY_RUN_MIGRATION)

    renderWithProviders(
      <MigrationStatusView
        migrationId="migration-1"
        photosConnected={true}
        onStartOver={vi.fn()}
      />,
    )

    await waitFor(() => {
      expect(screen.getByText('Review before migrating')).toBeInTheDocument()
      expect(screen.getByText('15')).toBeInTheDocument()
      expect(screen.getByText('13')).toBeInTheDocument()
      expect(screen.getByText('Japan', { selector: '.truncate' })).toBeInTheDocument()
      expect(screen.getByText(/→ Japan \(2\)/)).toBeInTheDocument()
      expect(
        screen.getByText('"Japan" has 2 unsupported files that will stay in Google Drive.'),
      ).toBeInTheDocument()
    })
    expect(generateDryRun).not.toHaveBeenCalled()
  })

  it('hides the confirm button and explains why when no files are supported', async () => {
    getMigration.mockResolvedValue(
      makeMigration({
        status: 'ready_for_confirmation',
        supportedFileCount: 0,
        confirmationVersion: 1,
        dryRun: {
          version: 1,
          generatedAt: '2026-01-01T00:00:00Z',
          cleanupEnabled: true,
          warnings: [],
          folders: [],
        },
      }),
    )

    renderWithProviders(
      <MigrationStatusView
        migrationId="migration-1"
        photosConnected={true}
        onStartOver={vi.fn()}
      />,
    )

    await waitFor(() => {
      expect(screen.getByText(/nothing to confirm/i)).toBeInTheDocument()
    })
    expect(screen.queryByRole('button', { name: 'Confirm migration' })).not.toBeInTheDocument()
  })

  it('shows a Connect Photos prompt instead of the confirm button when Photos is not connected', async () => {
    getMigration.mockResolvedValue(DRY_RUN_MIGRATION)

    renderWithProviders(
      <MigrationStatusView
        migrationId="migration-1"
        photosConnected={false}
        onStartOver={vi.fn()}
      />,
    )

    await waitFor(() => {
      expect(screen.getByText('Review before migrating')).toBeInTheDocument()
      expect(screen.getByRole('link', { name: 'Connect Google Photos' })).toBeInTheDocument()
    })
    expect(screen.queryByRole('button', { name: 'Confirm migration' })).not.toBeInTheDocument()
  })

  it('shows a clear destructive-action warning while cleanup is enabled', async () => {
    getMigration.mockResolvedValue(DRY_RUN_MIGRATION)

    renderWithProviders(
      <MigrationStatusView
        migrationId="migration-1"
        photosConnected={true}
        onStartOver={vi.fn()}
      />,
    )
    await screen.findByText('Review before migrating')

    expect(
      screen.getByText(/moves your original files to google drive's trash/i),
    ).toBeInTheDocument()

    await userEvent.click(screen.getByRole('checkbox', { name: /move originals/i }))
    expect(
      screen.queryByText(/moves your original files to google drive's trash/i),
    ).not.toBeInTheDocument()
  })

  it('confirms the migration with the current dry run version and cleanup choice', async () => {
    getMigration.mockResolvedValue(DRY_RUN_MIGRATION)
    confirmMigration.mockResolvedValue(makeMigration({ status: 'queued' }))

    renderWithProviders(
      <MigrationStatusView
        migrationId="migration-1"
        photosConnected={true}
        onStartOver={vi.fn()}
      />,
    )
    await screen.findByText('Review before migrating')

    const checkbox = screen.getByRole('checkbox', { name: /move originals/i })
    await userEvent.click(checkbox) // turn cleanup off
    await userEvent.click(screen.getByRole('button', { name: 'Confirm migration' }))

    await waitFor(() => {
      expect(confirmMigration).toHaveBeenCalledWith('migration-1', {
        confirmationVersion: 1,
        cleanupEnabled: false,
      })
    })
  })

  it('shows execution progress once the migration is queued', async () => {
    getMigration.mockResolvedValue(
      makeMigration({
        status: 'queued',
        folders: [
          {
            id: 'folder-row-1',
            googleDriveFolderId: 'drive-folder-1',
            sourceName: 'Japan',
            status: 'album_pending',
            totalFileCount: 0,
            supportedFileCount: 0,
            unsupportedFileCount: 0,
            totalBytes: 0,
            targetAlbumTitle: 'Japan',
          },
        ],
      }),
    )

    renderWithProviders(
      <MigrationStatusView
        migrationId="migration-1"
        photosConnected={true}
        onStartOver={vi.fn()}
      />,
    )

    await waitFor(() => {
      expect(screen.getByText(/uploading your photos and videos/i)).toBeInTheDocument()
      expect(screen.getByText('Waiting to create album…')).toBeInTheDocument()
    })
    // 07-roadmap.md Phase 8: cancellation is now available once execution
    // has started too — it just goes through `cancellation_requested`
    // instead of finalizing immediately.
    expect(screen.getByRole('button', { name: 'Cancel migration' })).toBeInTheDocument()
  })

  it('lets the user view per-file progress once a folder is processing', async () => {
    getMigration.mockResolvedValue(
      makeMigration({
        status: 'running',
        completedFileCount: 1,
        supportedFileCount: 2,
        folders: [
          {
            id: 'folder-row-1',
            googleDriveFolderId: 'drive-folder-1',
            sourceName: 'Japan',
            status: 'processing',
            totalFileCount: 2,
            supportedFileCount: 2,
            unsupportedFileCount: 0,
            totalBytes: 0,
            targetAlbumTitle: 'Japan',
          },
        ],
      }),
    )
    listMigrationItems.mockResolvedValue([
      {
        id: 'item-1',
        googleDriveFileId: 'file-1',
        fileName: 'photo-1.jpg',
        compatibilityStatus: 'supported_photo',
        status: 'uploaded',
        sizeBytes: 1000,
        lastErrorCode: null,
        lastErrorMessage: null,
      },
      {
        id: 'item-2',
        googleDriveFileId: 'file-2',
        fileName: 'photo-2.jpg',
        compatibilityStatus: 'supported_photo',
        status: 'uploading_bytes',
        sizeBytes: 2000,
        lastErrorCode: null,
        lastErrorMessage: null,
      },
    ])

    renderWithProviders(
      <MigrationStatusView
        migrationId="migration-1"
        photosConnected={true}
        onStartOver={vi.fn()}
      />,
    )

    await waitFor(() => {
      expect(
        screen.getByText(/uploading your photos and videos… \(1 of 2 done\)/i),
      ).toBeInTheDocument()
    })
    expect(listMigrationItems).not.toHaveBeenCalled()

    await userEvent.click(screen.getByRole('button', { name: 'View files' }))

    await waitFor(() => {
      expect(listMigrationItems).toHaveBeenCalledWith('migration-1', 'folder-row-1', { limit: 200 })
      expect(screen.getByText('photo-1.jpg')).toBeInTheDocument()
      expect(screen.getByText('Uploaded')).toBeInTheDocument()
      expect(screen.getByText('photo-2.jpg')).toBeInTheDocument()
      expect(screen.getByText('Uploading…')).toBeInTheDocument()
    })

    await userEvent.click(screen.getByRole('button', { name: 'Hide files' }))
    expect(screen.queryByText('photo-1.jpg')).not.toBeInTheDocument()
  })

  it('offers to load more files once a full page comes back', async () => {
    getMigration.mockResolvedValue(
      makeMigration({
        status: 'running',
        completedFileCount: 200,
        supportedFileCount: 280,
        folders: [
          {
            id: 'folder-row-1',
            googleDriveFolderId: 'drive-folder-1',
            sourceName: '2004-09-17 - niver eduarda - der',
            status: 'processing',
            totalFileCount: 280,
            supportedFileCount: 280,
            unsupportedFileCount: 0,
            totalBytes: 0,
            targetAlbumTitle: '2004-09-17 - niver eduarda - der',
          },
        ],
      }),
    )
    const firstPage = Array.from({ length: 200 }, (_, index) => ({
      id: `item-${index}`,
      googleDriveFileId: `file-${index}`,
      fileName: `photo-${index}.jpg`,
      compatibilityStatus: 'supported_photo',
      status: 'uploaded',
      sizeBytes: 1000,
      lastErrorCode: null,
      lastErrorMessage: null,
    }))
    const secondPage = [
      ...firstPage,
      {
        id: 'item-280',
        googleDriveFileId: 'file-280',
        fileName: 'photo-280.jpg',
        compatibilityStatus: 'supported_photo',
        status: 'uploaded',
        sizeBytes: 1000,
        lastErrorCode: null,
        lastErrorMessage: null,
      },
    ]
    listMigrationItems.mockResolvedValueOnce(firstPage).mockResolvedValueOnce(secondPage)

    renderWithProviders(
      <MigrationStatusView
        migrationId="migration-1"
        photosConnected={true}
        onStartOver={vi.fn()}
      />,
    )
    await userEvent.click(await screen.findByRole('button', { name: 'View files' }))
    await screen.findByText('photo-0.jpg')

    const loadMoreButton = screen.getByRole('button', { name: 'Load more files' })
    await userEvent.click(loadMoreButton)

    await waitFor(() => {
      expect(listMigrationItems).toHaveBeenLastCalledWith('migration-1', 'folder-row-1', {
        limit: 400,
      })
      expect(screen.getByText('photo-280.jpg')).toBeInTheDocument()
    })
    // Fewer than 400 came back (281 total), so the button is gone now.
    expect(screen.queryByRole('button', { name: 'Load more files' })).not.toBeInTheDocument()
  })

  it('shows the completed message and lets files still be viewed once the migration finishes', async () => {
    getMigration.mockResolvedValue(
      makeMigration({
        status: 'completed',
        completedFileCount: 2,
        supportedFileCount: 2,
        isCleanupEnabled: true,
        folders: [
          {
            id: 'folder-row-1',
            googleDriveFolderId: 'drive-folder-1',
            sourceName: 'Japan',
            status: 'completed',
            totalFileCount: 2,
            supportedFileCount: 2,
            unsupportedFileCount: 0,
            totalBytes: 0,
            targetAlbumTitle: 'Japan',
          },
        ],
      }),
    )

    renderWithProviders(
      <MigrationStatusView
        migrationId="migration-1"
        photosConnected={true}
        onStartOver={vi.fn()}
      />,
    )

    await waitFor(() => {
      expect(
        screen.getByText(
          /every file was uploaded to google photos and moved to google drive trash/i,
        ),
      ).toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'View files' })).toBeInTheDocument()
    })
  })

  it('shows a partially-completed message and the cleanup-failed count', async () => {
    getMigration.mockResolvedValue(
      makeMigration({
        status: 'partially_completed',
        completedFileCount: 1,
        supportedFileCount: 2,
        cleanupFailedCount: 1,
        folders: [
          {
            id: 'folder-row-1',
            googleDriveFolderId: 'drive-folder-1',
            sourceName: 'Japan',
            status: 'partially_completed',
            totalFileCount: 2,
            supportedFileCount: 2,
            unsupportedFileCount: 0,
            totalBytes: 0,
            targetAlbumTitle: 'Japan',
          },
        ],
      }),
    )

    renderWithProviders(
      <MigrationStatusView
        migrationId="migration-1"
        photosConnected={true}
        onStartOver={vi.fn()}
      />,
    )

    await waitFor(() => {
      expect(screen.getByText(/finished with some issues/i)).toBeInTheDocument()
      expect(screen.getByText('Completed with issues')).toBeInTheDocument()
      expect(
        screen.getByText(/1 file\(s\) were uploaded successfully but could not be moved/i),
      ).toBeInTheDocument()
    })
  })

  it('shows a Connect Photos prompt alongside execution progress when Photos got disconnected', async () => {
    getMigration.mockResolvedValue(makeMigration({ status: 'running' }))

    renderWithProviders(
      <MigrationStatusView
        migrationId="migration-1"
        photosConnected={false}
        onStartOver={vi.fn()}
      />,
    )

    await waitFor(() => {
      expect(screen.getByRole('link', { name: 'Connect Google Photos' })).toBeInTheDocument()
    })
  })

  it('shows a failure message when inventory fails', async () => {
    getMigration.mockResolvedValue(makeMigration({ status: 'failed' }))

    renderWithProviders(
      <MigrationStatusView
        migrationId="migration-1"
        photosConnected={true}
        onStartOver={vi.fn()}
      />,
    )

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/inventory failed/i)
    })
  })

  it('offers a cancel button while inventory is still running', async () => {
    getMigration.mockResolvedValue(makeMigration())

    renderWithProviders(
      <MigrationStatusView
        migrationId="migration-1"
        photosConnected={true}
        onStartOver={vi.fn()}
      />,
    )

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Cancel migration' })).toBeInTheDocument()
    })
  })

  it('cancels the migration and returns to the drop zone when the cancel button is clicked', async () => {
    getMigration.mockResolvedValue(makeMigration())
    cancelMigration.mockResolvedValue(makeMigration({ status: 'cancelled' }))
    const onStartOver = vi.fn()

    renderWithProviders(
      <MigrationStatusView
        migrationId="migration-1"
        photosConnected={true}
        onStartOver={onStartOver}
      />,
    )
    await userEvent.click(await screen.findByRole('button', { name: 'Cancel migration' }))

    await waitFor(() => {
      expect(cancelMigration).toHaveBeenCalled()
    })
    expect(cancelMigration.mock.calls[0][0]).toBe('migration-1')
    await waitFor(() => {
      expect(onStartOver).toHaveBeenCalledOnce()
    })
  })

  it('cancels the still-unresolved migration before starting a new one', async () => {
    getMigration.mockResolvedValue(makeMigration())
    cancelMigration.mockResolvedValue(makeMigration({ status: 'cancelled' }))
    const onStartOver = vi.fn()

    renderWithProviders(
      <MigrationStatusView
        migrationId="migration-1"
        photosConnected={true}
        onStartOver={onStartOver}
      />,
    )

    await waitFor(() => {
      expect(screen.getByText('Japan')).toBeInTheDocument()
    })
    await userEvent.click(screen.getByRole('button', { name: 'Start a new migration' }))

    await waitFor(() => {
      expect(cancelMigration).toHaveBeenCalled()
    })
    expect(cancelMigration.mock.calls[0][0]).toBe('migration-1')
    await waitFor(() => {
      expect(onStartOver).toHaveBeenCalledOnce()
    })
  })

  it('starts a new migration directly, without cancelling, once the migration is already resolved', async () => {
    getMigration.mockResolvedValue(makeMigration({ status: 'running' }))
    const onStartOver = vi.fn()

    renderWithProviders(
      <MigrationStatusView
        migrationId="migration-1"
        photosConnected={true}
        onStartOver={onStartOver}
      />,
    )

    await waitFor(() => {
      expect(screen.getByText(/uploading your photos and videos/i)).toBeInTheDocument()
    })
    await userEvent.click(screen.getByRole('button', { name: 'Start a new migration' }))

    expect(onStartOver).toHaveBeenCalledOnce()
    expect(cancelMigration).not.toHaveBeenCalled()
  })

  it('shows an error state when the migration cannot be loaded', async () => {
    getMigration.mockRejectedValue(new Error('not found'))

    renderWithProviders(
      <MigrationStatusView
        migrationId="migration-1"
        photosConnected={true}
        onStartOver={vi.fn()}
      />,
    )

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/could not load this migration/i)
    })
  })

  it('shows a cancellation-in-progress message while cancellation_requested', async () => {
    getMigration.mockResolvedValue(makeMigration({ status: 'cancellation_requested' }))

    renderWithProviders(
      <MigrationStatusView
        migrationId="migration-1"
        photosConnected={true}
        onStartOver={vi.fn()}
      />,
    )

    await waitFor(() => {
      expect(screen.getByText(/finishing up work already in progress/i)).toBeInTheDocument()
    })
    expect(screen.getByRole('button', { name: 'Cancelling…' }) as HTMLButtonElement).toBeDisabled()
  })

  it('offers a retry-migration button once partially completed, and requests a retry', async () => {
    getMigration.mockResolvedValue(
      makeMigration({
        status: 'partially_completed',
        folders: [
          {
            id: 'folder-row-1',
            googleDriveFolderId: 'drive-folder-1',
            sourceName: 'Japan',
            status: 'partially_completed',
            totalFileCount: 1,
            supportedFileCount: 1,
            unsupportedFileCount: 0,
            totalBytes: 0,
            targetAlbumTitle: 'Japan',
          },
        ],
      }),
    )
    retryMigration.mockResolvedValue(makeMigration({ status: 'running' }))

    renderWithProviders(
      <MigrationStatusView
        migrationId="migration-1"
        photosConnected={true}
        onStartOver={vi.fn()}
      />,
    )
    await userEvent.click(await screen.findByRole('button', { name: 'Retry migration' }))

    await waitFor(() => {
      expect(retryMigration).toHaveBeenCalled()
    })
    expect(retryMigration.mock.calls[0][0]).toBe('migration-1')
  })

  it('offers a retry-folder button on a failed folder, and requests a retry', async () => {
    getMigration.mockResolvedValue(
      makeMigration({
        status: 'partially_completed',
        folders: [
          {
            id: 'folder-row-1',
            googleDriveFolderId: 'drive-folder-1',
            sourceName: 'Japan',
            status: 'failed',
            totalFileCount: 1,
            supportedFileCount: 1,
            unsupportedFileCount: 0,
            totalBytes: 0,
            targetAlbumTitle: 'Japan',
          },
        ],
      }),
    )
    retryMigrationFolder.mockResolvedValue(makeMigration({ status: 'running' }))

    renderWithProviders(
      <MigrationStatusView
        migrationId="migration-1"
        photosConnected={true}
        onStartOver={vi.fn()}
      />,
    )
    await userEvent.click(await screen.findByRole('button', { name: 'Retry folder' }))

    await waitFor(() => {
      expect(retryMigrationFolder).toHaveBeenCalledWith('migration-1', 'folder-row-1')
    })
  })

  it('lets a failed file be retried inline', async () => {
    getMigration.mockResolvedValue(
      makeMigration({
        status: 'partially_completed',
        folders: [
          {
            id: 'folder-row-1',
            googleDriveFolderId: 'drive-folder-1',
            sourceName: 'Japan',
            status: 'partially_completed',
            totalFileCount: 1,
            supportedFileCount: 1,
            unsupportedFileCount: 0,
            totalBytes: 0,
            targetAlbumTitle: 'Japan',
          },
        ],
      }),
    )
    listMigrationItems.mockResolvedValue([
      {
        id: 'item-1',
        googleDriveFileId: 'file-1',
        fileName: 'photo-1.jpg',
        compatibilityStatus: 'supported_photo',
        status: 'failed',
        sizeBytes: 1000,
        lastErrorCode: 'DRIVE_DOWNLOAD_FAILED',
        lastErrorMessage: 'boom',
        isRetryable: true,
      },
    ])
    retryMigrationItem.mockResolvedValue({
      id: 'item-1',
      googleDriveFileId: 'file-1',
      fileName: 'photo-1.jpg',
      compatibilityStatus: 'supported_photo',
      status: 'ready',
      sizeBytes: 1000,
      lastErrorCode: null,
      lastErrorMessage: null,
      isRetryable: false,
    })

    renderWithProviders(
      <MigrationStatusView
        migrationId="migration-1"
        photosConnected={true}
        onStartOver={vi.fn()}
      />,
    )
    await userEvent.click(await screen.findByRole('button', { name: 'View files' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Retry' }))

    await waitFor(() => {
      expect(retryMigrationItem).toHaveBeenCalledWith('migration-1', 'item-1')
    })
  })

  it('discloses the duplicate-media risk before retrying a manual-action item', async () => {
    getMigration.mockResolvedValue(
      makeMigration({
        status: 'partially_completed',
        folders: [
          {
            id: 'folder-row-1',
            googleDriveFolderId: 'drive-folder-1',
            sourceName: 'Japan',
            status: 'partially_completed',
            totalFileCount: 1,
            supportedFileCount: 1,
            unsupportedFileCount: 0,
            totalBytes: 0,
            targetAlbumTitle: 'Japan',
          },
        ],
      }),
    )
    listMigrationItems.mockResolvedValue([
      {
        id: 'item-1',
        googleDriveFileId: 'file-1',
        fileName: 'photo-1.jpg',
        compatibilityStatus: 'supported_photo',
        status: 'manual_action_required',
        sizeBytes: 1000,
        lastErrorCode: 'GOOGLE_TEMPORARY_FAILURE',
        lastErrorMessage: 'Ambiguous result creating the media item.',
        isRetryable: false,
      },
    ])

    renderWithProviders(
      <MigrationStatusView
        migrationId="migration-1"
        photosConnected={true}
        onStartOver={vi.fn()}
      />,
    )
    await userEvent.click(await screen.findByRole('button', { name: 'View files' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Review' }))

    expect(screen.getByText(/ambiguous result creating the media item/i)).toBeInTheDocument()
    expect(screen.getByText(/could, in rare cases, create a duplicate/i)).toBeInTheDocument()
    expect(retryMigrationItem).not.toHaveBeenCalled()

    await userEvent.click(screen.getByRole('button', { name: 'Retry anyway' }))

    await waitFor(() => {
      expect(retryMigrationItem).toHaveBeenCalledWith('migration-1', 'item-1')
    })
  })
})
