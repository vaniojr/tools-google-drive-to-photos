import { fireEvent, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { PhotosPanel } from '../../src/features/migrations/PhotosPanel'
import { renderWithProviders } from '../testUtils'

const {
  createMigration,
  getMigration,
  generateDryRun,
  confirmMigration,
  cancelMigration,
  retryMigration,
  retryMigrationFolder,
} = vi.hoisted(() => ({
  createMigration: vi.fn(),
  getMigration: vi.fn(),
  generateDryRun: vi.fn(),
  confirmMigration: vi.fn(),
  cancelMigration: vi.fn(),
  retryMigration: vi.fn(),
  retryMigrationFolder: vi.fn(),
}))

vi.mock('../../src/api/migrationsApi', () => ({
  createMigration,
  getMigration,
  generateDryRun,
  confirmMigration,
  cancelMigration,
  retryMigration,
  retryMigrationFolder,
}))

function dropPayload(folders: { driveFolderId: string; name: string }[]) {
  return { dataTransfer: { getData: () => JSON.stringify({ folders }) } }
}

describe('PhotosPanel', () => {
  beforeEach(() => {
    createMigration.mockReset()
    getMigration.mockReset()
  })

  it('renders a drop zone', () => {
    renderWithProviders(<PhotosPanel photosConnected={true} />)

    expect(screen.getByRole('region', { name: 'Photos migration drop zone' })).toBeInTheDocument()
  })

  it('creates a migration when folders are dropped', async () => {
    createMigration.mockResolvedValue({
      id: 'migration-1',
      status: 'inventory_queued',
      requestedFolderCount: 1,
      totalFolderCount: 0,
      totalFileCount: 0,
      supportedFileCount: 0,
      unsupportedFileCount: 0,
      totalBytes: 0,
      folders: [
        {
          id: 'folder-row-1',
          googleDriveFolderId: 'drive-folder-1',
          sourceName: 'Japan',
          status: 'pending_inventory',
          totalFileCount: 0,
          supportedFileCount: 0,
          unsupportedFileCount: 0,
          totalBytes: 0,
        },
      ],
    })
    getMigration.mockResolvedValue({
      id: 'migration-1',
      status: 'inventory_queued',
      requestedFolderCount: 1,
      totalFolderCount: 0,
      totalFileCount: 0,
      supportedFileCount: 0,
      unsupportedFileCount: 0,
      totalBytes: 0,
      folders: [
        {
          id: 'folder-row-1',
          googleDriveFolderId: 'drive-folder-1',
          sourceName: 'Japan',
          status: 'pending_inventory',
          totalFileCount: 0,
          supportedFileCount: 0,
          unsupportedFileCount: 0,
          totalBytes: 0,
        },
      ],
    })

    renderWithProviders(<PhotosPanel photosConnected={true} />)
    const dropZone = screen.getByRole('region', { name: 'Photos migration drop zone' })

    fireEvent.drop(dropZone, dropPayload([{ driveFolderId: 'drive-folder-1', name: 'Japan' }]))

    await waitFor(() => {
      expect(createMigration).toHaveBeenCalled()
    })
    expect(createMigration.mock.calls[0][0]).toEqual([
      { driveFolderId: 'drive-folder-1', name: 'Japan' },
    ])
    await waitFor(() => {
      expect(screen.getByText('Japan')).toBeInTheDocument()
    })
  })

  it('ignores a drop with no usable payload', () => {
    renderWithProviders(<PhotosPanel photosConnected={true} />)
    const dropZone = screen.getByRole('region', { name: 'Photos migration drop zone' })

    fireEvent.drop(dropZone, { dataTransfer: { getData: () => '' } })

    expect(createMigration).not.toHaveBeenCalled()
  })

  it('shows an error message when migration creation fails', async () => {
    createMigration.mockRejectedValue(new Error('failed'))

    renderWithProviders(<PhotosPanel photosConnected={true} />)
    const dropZone = screen.getByRole('region', { name: 'Photos migration drop zone' })

    fireEvent.drop(dropZone, dropPayload([{ driveFolderId: 'drive-folder-1', name: 'Japan' }]))

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/could not create the migration/i)
    })
  })
})
