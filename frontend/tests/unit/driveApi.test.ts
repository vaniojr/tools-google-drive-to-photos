import { beforeEach, describe, expect, it, vi } from 'vitest'

import { listDriveFolders, searchDriveFolders } from '../../src/api/driveApi'

const { apiGet } = vi.hoisted(() => ({ apiGet: vi.fn() }))

vi.mock('../../src/api/client', () => ({ apiGet }))

describe('listDriveFolders', () => {
  beforeEach(() => {
    apiGet.mockReset()
  })

  it('requests the given parent without a pageToken when none is provided', async () => {
    apiGet.mockResolvedValue({ folders: [], nextPageToken: null })

    await listDriveFolders('root')

    expect(apiGet).toHaveBeenCalledWith('/api/drive/folders?parentId=root')
  })

  it('includes the pageToken when one is provided', async () => {
    apiGet.mockResolvedValue({ folders: [], nextPageToken: null })

    await listDriveFolders('folder-1', 'page-2')

    expect(apiGet).toHaveBeenCalledWith('/api/drive/folders?parentId=folder-1&pageToken=page-2')
  })

  it('omits the pageToken when it is null', async () => {
    apiGet.mockResolvedValue({ folders: [], nextPageToken: null })

    await listDriveFolders('root', null)

    expect(apiGet).toHaveBeenCalledWith('/api/drive/folders?parentId=root')
  })
})

describe('searchDriveFolders', () => {
  beforeEach(() => {
    apiGet.mockReset()
  })

  it('requests the given query without a pageToken when none is provided', async () => {
    apiGet.mockResolvedValue({ folders: [], nextPageToken: null })

    await searchDriveFolders('japan')

    expect(apiGet).toHaveBeenCalledWith('/api/drive/folders/search?q=japan')
  })

  it('includes the pageToken when one is provided', async () => {
    apiGet.mockResolvedValue({ folders: [], nextPageToken: null })

    await searchDriveFolders('japan', 'page-2')

    expect(apiGet).toHaveBeenCalledWith('/api/drive/folders/search?q=japan&pageToken=page-2')
  })
})
