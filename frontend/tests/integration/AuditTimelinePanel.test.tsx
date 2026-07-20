import { screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { AuditTimelinePanel } from '../../src/features/migrations/AuditTimelinePanel'
import { renderWithProviders } from '../testUtils'

const { getAuditTimeline } = vi.hoisted(() => ({ getAuditTimeline: vi.fn() }))

vi.mock('../../src/api/auditTimelineApi', () => ({ getAuditTimeline }))

describe('AuditTimelinePanel', () => {
  beforeEach(() => {
    getAuditTimeline.mockReset()
  })

  it('lists audit events newest first', async () => {
    getAuditTimeline.mockResolvedValue({
      events: [
        {
          id: 'event-1',
          eventType: 'migration_confirmed',
          createdAt: '2026-01-01T00:00:00Z',
          migrationFolderId: null,
          migrationItemId: null,
          message: null,
        },
      ],
      totalCount: 1,
    })

    renderWithProviders(<AuditTimelinePanel migrationId="migration-1" />)

    await waitFor(() => {
      expect(screen.getByText(/migration_confirmed/)).toBeInTheDocument()
    })
    expect(getAuditTimeline).toHaveBeenCalledWith('migration-1', { limit: 100 })
  })

  it('shows an empty state when there are no events', async () => {
    getAuditTimeline.mockResolvedValue({ events: [], totalCount: 0 })

    renderWithProviders(<AuditTimelinePanel migrationId="migration-1" />)

    await waitFor(() => {
      expect(screen.getByText('No events recorded yet.')).toBeInTheDocument()
    })
  })

  it('shows an error state when the request fails', async () => {
    getAuditTimeline.mockRejectedValue(new Error('failed'))

    renderWithProviders(<AuditTimelinePanel migrationId="migration-1" />)

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/could not load the audit timeline/i)
    })
  })
})
