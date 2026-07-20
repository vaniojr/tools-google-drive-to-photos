import { screen, waitFor } from '@testing-library/react'
import { Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { Migration } from '../../src/api/migrationsApi'
import { MigrationDetailPage } from '../../src/pages/MigrationDetailPage'
import { renderWithProviders } from '../testUtils'

const { getSession } = vi.hoisted(() => ({ getSession: vi.fn() }))
const { getMigration } = vi.hoisted(() => ({ getMigration: vi.fn() }))
const { getMigrationReviewItems } = vi.hoisted(() => ({ getMigrationReviewItems: vi.fn() }))
const { getAuditTimeline } = vi.hoisted(() => ({ getAuditTimeline: vi.fn() }))
const { listExports } = vi.hoisted(() => ({ listExports: vi.fn() }))

vi.mock('../../src/api/authApi', () => ({ getSession, logout: vi.fn() }))
vi.mock('../../src/api/migrationsApi', () => ({
  getMigration,
  generateDryRun: vi.fn(),
  confirmMigration: vi.fn(),
  cancelMigration: vi.fn(),
  retryMigration: vi.fn(),
  retryMigrationFolder: vi.fn(),
}))
vi.mock('../../src/api/migrationItemsApi', () => ({
  listMigrationItems: vi.fn(),
  retryMigrationItem: vi.fn(),
}))
vi.mock('../../src/api/migrationReviewItemsApi', () => ({ getMigrationReviewItems }))
vi.mock('../../src/api/auditTimelineApi', () => ({ getAuditTimeline }))
vi.mock('../../src/api/exportsApi', () => ({ listExports, requestExport: vi.fn() }))

function makeMigration(overrides: Partial<Migration> = {}): Migration {
  return {
    id: 'migration-1',
    status: 'completed',
    requestedFolderCount: 1,
    totalFolderCount: 1,
    totalFileCount: 1,
    supportedFileCount: 1,
    unsupportedFileCount: 0,
    completedFileCount: 1,
    failedFileCount: 0,
    cleanupFailedCount: 0,
    totalBytes: 1024,
    processedBytes: 1024,
    isCleanupEnabled: true,
    confirmationVersion: null,
    dryRun: null,
    folders: [],
    ...overrides,
  }
}

describe('MigrationDetailPage', () => {
  beforeEach(() => {
    getSession.mockReset()
    getMigration.mockReset()
    getMigrationReviewItems.mockReset()
    getAuditTimeline.mockReset()
    listExports.mockReset()
    getSession.mockResolvedValue({ driveConnected: true, photosConnected: true })
    getMigration.mockResolvedValue(makeMigration())
    getMigrationReviewItems.mockResolvedValue({ items: [], totalCount: 0 })
    getAuditTimeline.mockResolvedValue({ events: [], totalCount: 0 })
    listExports.mockResolvedValue([])
  })

  it('renders the migration status view plus review/export/audit panels for the routed id', async () => {
    renderWithProviders(
      <Routes>
        <Route path="/migrations/:id" element={<MigrationDetailPage />} />
      </Routes>,
      { route: '/migrations/migration-1' },
    )

    await waitFor(() => {
      expect(getMigration).toHaveBeenCalledWith('migration-1')
      expect(getMigrationReviewItems).toHaveBeenCalledWith('migration-1', 'errors', { limit: 100 })
      expect(getMigrationReviewItems).toHaveBeenCalledWith('migration-1', 'unsupported', {
        limit: 100,
      })
      expect(getAuditTimeline).toHaveBeenCalledWith('migration-1', { limit: 100 })
      expect(listExports).toHaveBeenCalledWith('migration-1')
    })
    expect(screen.getByText('Errors')).toBeInTheDocument()
    expect(screen.getByText('Unsupported files', { selector: 'h3' })).toBeInTheDocument()
    expect(screen.getByText('CSV reports')).toBeInTheDocument()
    expect(screen.getByText('Audit timeline')).toBeInTheDocument()
  })
})
