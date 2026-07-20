import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { ExportsPanel } from '../../src/features/migrations/ExportsPanel'
import { renderWithProviders } from '../testUtils'

const { listExports, requestExport } = vi.hoisted(() => ({
  listExports: vi.fn(),
  requestExport: vi.fn(),
}))

vi.mock('../../src/api/exportsApi', async () => {
  const actual = await vi.importActual<typeof import('../../src/api/exportsApi')>(
    '../../src/api/exportsApi',
  )
  return { ...actual, listExports, requestExport }
})

describe('ExportsPanel', () => {
  beforeEach(() => {
    listExports.mockReset()
    requestExport.mockReset()
  })

  it('requests an export when a report button is clicked', async () => {
    listExports.mockResolvedValue([])
    requestExport.mockResolvedValue({
      id: 'export-1',
      migrationId: 'migration-1',
      exportType: 'failed_items_csv',
      status: 'pending',
      fileName: null,
      sizeBytes: null,
      expiresAt: null,
      lastErrorMessage: null,
      createdAt: '2026-01-01T00:00:00Z',
      completedAt: null,
    })

    renderWithProviders(<ExportsPanel migrationId="migration-1" />)
    await userEvent.click(await screen.findByRole('button', { name: 'Failed items' }))

    await waitFor(() => {
      expect(requestExport).toHaveBeenCalledWith('migration-1', 'failed_items_csv')
    })
  })

  it('shows a download link once an export is ready', async () => {
    listExports.mockResolvedValue([
      {
        id: 'export-1',
        migrationId: 'migration-1',
        exportType: 'migration_summary_csv',
        status: 'ready',
        fileName: 'migration_summary_csv.csv',
        sizeBytes: 128,
        expiresAt: '2026-01-02T00:00:00Z',
        lastErrorMessage: null,
        createdAt: '2026-01-01T00:00:00Z',
        completedAt: '2026-01-01T00:05:00Z',
      },
    ])

    renderWithProviders(<ExportsPanel migrationId="migration-1" />)

    await waitFor(() => {
      expect(screen.getByText('Ready')).toBeInTheDocument()
      expect(screen.getByRole('link', { name: 'Download' })).toHaveAttribute(
        'href',
        expect.stringContaining('/api/migrations/migration-1/exports/export-1/download'),
      )
    })
  })

  it('shows an error message when the request fails', async () => {
    listExports.mockResolvedValue([])
    requestExport.mockRejectedValue(new Error('failed'))

    renderWithProviders(<ExportsPanel migrationId="migration-1" />)
    await userEvent.click(await screen.findByRole('button', { name: 'Failed items' }))

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/could not request the export/i)
    })
  })
})
