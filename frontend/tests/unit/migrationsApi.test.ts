import { beforeEach, describe, expect, it, vi } from 'vitest'

import { listMigrations } from '../../src/api/migrationsApi'

const { apiGet } = vi.hoisted(() => ({ apiGet: vi.fn() }))

vi.mock('../../src/api/client', () => ({ apiGet, apiPost: vi.fn() }))

describe('listMigrations', () => {
  beforeEach(() => {
    apiGet.mockReset()
  })

  it('requests without query params when none are given', async () => {
    apiGet.mockResolvedValue({ migrations: [], totalCount: 0 })

    await listMigrations()

    expect(apiGet).toHaveBeenCalledWith('/api/migrations')
  })

  it('includes limit and offset when given', async () => {
    apiGet.mockResolvedValue({ migrations: [], totalCount: 0 })

    await listMigrations({ limit: 10, offset: 20 })

    expect(apiGet).toHaveBeenCalledWith('/api/migrations?limit=10&offset=20')
  })
})
