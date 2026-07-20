import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { ReviewItemsPanel } from '../../src/features/migrations/ReviewItemsPanel'
import { renderWithProviders } from '../testUtils'

const { getMigrationReviewItems } = vi.hoisted(() => ({ getMigrationReviewItems: vi.fn() }))
const { retryMigrationItem } = vi.hoisted(() => ({ retryMigrationItem: vi.fn() }))

vi.mock('../../src/api/migrationReviewItemsApi', () => ({ getMigrationReviewItems }))
vi.mock('../../src/api/migrationItemsApi', () => ({ retryMigrationItem }))

describe('ReviewItemsPanel', () => {
  beforeEach(() => {
    getMigrationReviewItems.mockReset()
    retryMigrationItem.mockReset()
  })

  it('lists cross-folder items needing review', async () => {
    getMigrationReviewItems.mockResolvedValue({
      items: [
        {
          id: 'item-1',
          migrationFolderId: 'folder-1',
          folderSourceName: 'Japan',
          googleDriveFileId: 'file-1',
          fileName: 'photo-1.jpg',
          compatibilityStatus: 'supported_photo',
          status: 'failed',
          sizeBytes: 1000,
          lastErrorCode: 'DRIVE_DOWNLOAD_FAILED',
          lastErrorMessage: 'boom',
          isRetryable: true,
        },
      ],
      totalCount: 1,
    })

    renderWithProviders(<ReviewItemsPanel migrationId="migration-1" kind="errors" title="Errors" />)

    await waitFor(() => {
      expect(screen.getByText('Errors (1)')).toBeInTheDocument()
      expect(screen.getByText('Japan / photo-1.jpg')).toBeInTheDocument()
      expect(screen.getByText('boom')).toBeInTheDocument()
    })
    expect(getMigrationReviewItems).toHaveBeenCalledWith('migration-1', 'errors', { limit: 100 })
  })

  it('shows an empty state when nothing needs review', async () => {
    getMigrationReviewItems.mockResolvedValue({ items: [], totalCount: 0 })

    renderWithProviders(
      <ReviewItemsPanel migrationId="migration-1" kind="unsupported" title="Unsupported files" />,
    )

    await waitFor(() => {
      expect(screen.getByText('Nothing here.')).toBeInTheDocument()
    })
  })

  it('shows an error state when the request fails', async () => {
    getMigrationReviewItems.mockRejectedValue(new Error('failed'))

    renderWithProviders(<ReviewItemsPanel migrationId="migration-1" kind="errors" title="Errors" />)

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/could not load errors/i)
    })
  })

  it('lets a failed item be retried directly from the panel', async () => {
    getMigrationReviewItems.mockResolvedValue({
      items: [
        {
          id: 'item-1',
          migrationFolderId: 'folder-1',
          folderSourceName: 'Japan',
          googleDriveFileId: 'file-1',
          fileName: 'photo-1.jpg',
          compatibilityStatus: 'supported_photo',
          status: 'failed',
          sizeBytes: 1000,
          lastErrorCode: 'DRIVE_DOWNLOAD_FAILED',
          lastErrorMessage: 'boom',
          isRetryable: true,
        },
      ],
      totalCount: 1,
    })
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

    renderWithProviders(<ReviewItemsPanel migrationId="migration-1" kind="errors" title="Errors" />)
    await userEvent.click(await screen.findByRole('button', { name: 'Retry' }))

    await waitFor(() => {
      expect(retryMigrationItem).toHaveBeenCalledWith('migration-1', 'item-1')
    })
  })

  it('discloses the duplicate-media risk before retrying a manual-action item', async () => {
    getMigrationReviewItems.mockResolvedValue({
      items: [
        {
          id: 'item-1',
          migrationFolderId: 'folder-1',
          folderSourceName: 'Japan',
          googleDriveFileId: 'file-1',
          fileName: 'photo-1.jpg',
          compatibilityStatus: 'supported_photo',
          status: 'manual_action_required',
          sizeBytes: 1000,
          lastErrorCode: 'GOOGLE_TEMPORARY_FAILURE',
          lastErrorMessage: 'Ambiguous result creating the media item.',
          isRetryable: false,
        },
      ],
      totalCount: 1,
    })

    renderWithProviders(<ReviewItemsPanel migrationId="migration-1" kind="errors" title="Errors" />)
    await userEvent.click(await screen.findByRole('button', { name: 'Review' }))

    expect(screen.getByText(/ambiguous result creating the media item/i)).toBeInTheDocument()
    expect(retryMigrationItem).not.toHaveBeenCalled()

    await userEvent.click(screen.getByRole('button', { name: 'Retry anyway' }))

    await waitFor(() => {
      expect(retryMigrationItem).toHaveBeenCalledWith('migration-1', 'item-1')
    })
  })
})
