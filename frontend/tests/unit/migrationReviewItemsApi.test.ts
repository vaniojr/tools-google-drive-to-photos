import { beforeEach, describe, expect, it, vi } from 'vitest'

import { getMigrationReviewItems } from '../../src/api/migrationReviewItemsApi'

const { apiGet } = vi.hoisted(() => ({ apiGet: vi.fn() }))

vi.mock('../../src/api/client', () => ({ apiGet }))

describe('getMigrationReviewItems', () => {
  beforeEach(() => {
    apiGet.mockReset()
  })

  it('requests the given kind', async () => {
    apiGet.mockResolvedValue({ items: [], totalCount: 0 })

    await getMigrationReviewItems('migration-1', 'errors')

    expect(apiGet).toHaveBeenCalledWith('/api/migrations/migration-1/review-items?kind=errors')
  })

  it('includes limit and offset when given', async () => {
    apiGet.mockResolvedValue({ items: [], totalCount: 0 })

    await getMigrationReviewItems('migration-1', 'unsupported', { limit: 50, offset: 10 })

    expect(apiGet).toHaveBeenCalledWith(
      '/api/migrations/migration-1/review-items?kind=unsupported&limit=50&offset=10',
    )
  })
})
