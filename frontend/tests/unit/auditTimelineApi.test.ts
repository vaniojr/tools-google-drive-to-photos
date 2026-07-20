import { beforeEach, describe, expect, it, vi } from 'vitest'

import { getAuditTimeline } from '../../src/api/auditTimelineApi'

const { apiGet } = vi.hoisted(() => ({ apiGet: vi.fn() }))

vi.mock('../../src/api/client', () => ({ apiGet }))

describe('getAuditTimeline', () => {
  beforeEach(() => {
    apiGet.mockReset()
  })

  it('requests without query params when none are given', async () => {
    apiGet.mockResolvedValue({ events: [], totalCount: 0 })

    await getAuditTimeline('migration-1')

    expect(apiGet).toHaveBeenCalledWith('/api/migrations/migration-1/audit-timeline')
  })

  it('includes limit and offset when given', async () => {
    apiGet.mockResolvedValue({ events: [], totalCount: 0 })

    await getAuditTimeline('migration-1', { limit: 50, offset: 10 })

    expect(apiGet).toHaveBeenCalledWith(
      '/api/migrations/migration-1/audit-timeline?limit=50&offset=10',
    )
  })
})
