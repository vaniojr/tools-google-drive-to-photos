import { beforeEach, describe, expect, it, vi } from 'vitest'

import { getExportDownloadUrl, listExports, requestExport } from '../../src/api/exportsApi'

const { apiGet, apiPost } = vi.hoisted(() => ({ apiGet: vi.fn(), apiPost: vi.fn() }))

vi.mock('../../src/api/client', () => ({
  apiGet,
  apiPost,
  buildApiUrl: (path: string) => `http://localhost:8000${path}`,
}))

describe('requestExport', () => {
  beforeEach(() => {
    apiPost.mockReset()
  })

  it('posts the export type', async () => {
    apiPost.mockResolvedValue({ id: 'export-1' })

    await requestExport('migration-1', 'failed_items_csv')

    expect(apiPost).toHaveBeenCalledWith('/api/migrations/migration-1/exports', {
      exportType: 'failed_items_csv',
    })
  })
})

describe('listExports', () => {
  beforeEach(() => {
    apiGet.mockReset()
  })

  it('requests every export for the migration', async () => {
    apiGet.mockResolvedValue([])

    await listExports('migration-1')

    expect(apiGet).toHaveBeenCalledWith('/api/migrations/migration-1/exports')
  })
})

describe('getExportDownloadUrl', () => {
  it('builds the full download URL', () => {
    expect(getExportDownloadUrl('migration-1', 'export-1')).toBe(
      'http://localhost:8000/api/migrations/migration-1/exports/export-1/download',
    )
  })
})
