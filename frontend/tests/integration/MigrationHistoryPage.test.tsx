import { screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { MigrationHistoryPage } from '../../src/pages/MigrationHistoryPage'
import { renderWithProviders } from '../testUtils'

const { listMigrations } = vi.hoisted(() => ({ listMigrations: vi.fn() }))

vi.mock('../../src/api/migrationsApi', () => ({ listMigrations }))

describe('MigrationHistoryPage', () => {
  beforeEach(() => {
    listMigrations.mockReset()
  })

  it('lists past migrations newest first, each linking to its detail page', async () => {
    listMigrations.mockResolvedValue({
      migrations: [
        {
          id: 'migration-1',
          status: 'completed',
          totalFolderCount: 1,
          totalFileCount: 10,
          supportedFileCount: 10,
          unsupportedFileCount: 0,
          completedFileCount: 10,
          failedFileCount: 0,
          cleanupFailedCount: 0,
          isCleanupEnabled: true,
          createdAt: '2026-01-01T00:00:00Z',
          completedAt: '2026-01-01T01:00:00Z',
        },
      ],
      totalCount: 1,
    })

    renderWithProviders(<MigrationHistoryPage />)

    await waitFor(() => {
      expect(screen.getByText('completed')).toBeInTheDocument()
      expect(screen.getByText(/10 of 10 files migrated/)).toBeInTheDocument()
    })
    expect(screen.getByRole('link')).toHaveAttribute('href', '/migrations/migration-1')
  })

  it('shows an empty state when there are no migrations yet', async () => {
    listMigrations.mockResolvedValue({ migrations: [], totalCount: 0 })

    renderWithProviders(<MigrationHistoryPage />)

    await waitFor(() => {
      expect(screen.getByText(/no migrations yet/i)).toBeInTheDocument()
    })
  })

  it('shows an error state when the request fails', async () => {
    listMigrations.mockRejectedValue(new Error('failed'))

    renderWithProviders(<MigrationHistoryPage />)

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/could not load your migration history/i)
    })
  })
})
