import { screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { DashboardSummaryCards } from '../../src/features/dashboard/DashboardSummaryCards'
import { renderWithProviders } from '../testUtils'

const { getDashboardSummary } = vi.hoisted(() => ({ getDashboardSummary: vi.fn() }))

vi.mock('../../src/api/dashboardApi', () => ({ getDashboardSummary }))

describe('DashboardSummaryCards', () => {
  beforeEach(() => {
    getDashboardSummary.mockReset()
  })

  it('shows the aggregated metrics', async () => {
    getDashboardSummary.mockResolvedValue({
      totalMigrations: 3,
      activeMigrations: 1,
      totalAlbums: 2,
      completedFileCount: 42,
      processedBytes: 1024 * 1024,
      failedItemsCount: 5,
    })

    renderWithProviders(<DashboardSummaryCards />)

    await waitFor(() => {
      expect(screen.getByText('Migrations')).toBeInTheDocument()
      expect(screen.getByText('3')).toBeInTheDocument()
      expect(screen.getByText('42')).toBeInTheDocument()
      expect(screen.getByText('1.0 MB')).toBeInTheDocument()
      expect(screen.getByText('5')).toBeInTheDocument()
    })
  })

  it('shows an error state when the request fails', async () => {
    getDashboardSummary.mockRejectedValue(new Error('failed'))

    renderWithProviders(<DashboardSummaryCards />)

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/could not load dashboard metrics/i)
    })
  })
})
