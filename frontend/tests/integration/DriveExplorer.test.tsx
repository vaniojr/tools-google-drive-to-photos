import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { DriveFolderPage } from '../../src/api/driveApi'
import { DriveExplorer } from '../../src/features/drive/DriveExplorer'
import { renderWithProviders } from '../testUtils'

const { listDriveFolders, searchDriveFolders } = vi.hoisted(() => ({
  listDriveFolders: vi.fn(),
  searchDriveFolders: vi.fn(),
}))

vi.mock('../../src/api/driveApi', async () => {
  const actual =
    await vi.importActual<typeof import('../../src/api/driveApi')>('../../src/api/driveApi')
  return { ...actual, listDriveFolders, searchDriveFolders }
})

const EMPTY_PAGE: DriveFolderPage = { folders: [], nextPageToken: null }

describe('DriveExplorer', () => {
  beforeEach(() => {
    listDriveFolders.mockReset()
    searchDriveFolders.mockReset()
  })

  it('shows a Connect Drive prompt instead of the tree when Drive is not connected', () => {
    renderWithProviders(<DriveExplorer driveConnected={false} />)

    expect(screen.getByRole('link', { name: 'Connect Google Drive' })).toHaveAttribute(
      'href',
      'http://localhost:8000/api/auth/google/connect-drive',
    )
    expect(listDriveFolders).not.toHaveBeenCalled()
  })

  it('lists the root folders once they load', async () => {
    listDriveFolders.mockResolvedValue({
      folders: [
        { id: 'folder-1', name: 'Japan' },
        { id: 'folder-2', name: 'Brazil' },
      ],
      nextPageToken: null,
    })

    renderWithProviders(<DriveExplorer driveConnected />)

    await waitFor(() => {
      expect(screen.getByText('Japan')).toBeInTheDocument()
      expect(screen.getByText('Brazil')).toBeInTheDocument()
    })
    expect(listDriveFolders).toHaveBeenCalledWith('root', null)
  })

  it('only requests a folder’s children once it is expanded (lazy loading)', async () => {
    listDriveFolders.mockImplementation((parentId: string) => {
      if (parentId === 'root') {
        return Promise.resolve({
          folders: [{ id: 'folder-1', name: 'Trips' }],
          nextPageToken: null,
        } satisfies DriveFolderPage)
      }
      if (parentId === 'folder-1') {
        return Promise.resolve({
          folders: [{ id: 'folder-2', name: 'Japan' }],
          nextPageToken: null,
        } satisfies DriveFolderPage)
      }
      return Promise.resolve(EMPTY_PAGE)
    })

    renderWithProviders(<DriveExplorer driveConnected />)

    await waitFor(() => {
      expect(screen.getByText('Trips')).toBeInTheDocument()
    })
    expect(listDriveFolders).not.toHaveBeenCalledWith('folder-1', null)
    expect(screen.queryByText('Japan')).not.toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Expand Trips' }))

    await waitFor(() => {
      expect(screen.getByText('Japan')).toBeInTheDocument()
    })
    expect(listDriveFolders).toHaveBeenCalledWith('folder-1', null)
  })

  it('loads the next page of a node’s children on "Load more"', async () => {
    listDriveFolders.mockImplementation((parentId: string, pageToken?: string | null) => {
      if (parentId === 'root') {
        return Promise.resolve({
          folders: [{ id: 'folder-1', name: 'Trips' }],
          nextPageToken: null,
        } satisfies DriveFolderPage)
      }
      if (parentId === 'folder-1' && !pageToken) {
        return Promise.resolve({
          folders: [{ id: 'folder-2', name: 'Japan' }],
          nextPageToken: 'page-2',
        } satisfies DriveFolderPage)
      }
      if (parentId === 'folder-1') {
        return Promise.resolve({
          folders: [{ id: 'folder-3', name: 'Brazil' }],
          nextPageToken: null,
        } satisfies DriveFolderPage)
      }
      return Promise.resolve(EMPTY_PAGE)
    })

    renderWithProviders(<DriveExplorer driveConnected />)

    await screen.findByText('Trips')
    await userEvent.click(screen.getByRole('button', { name: 'Expand Trips' }))
    await screen.findByText('Japan')

    await userEvent.click(screen.getByRole('button', { name: 'Load more' }))

    await waitFor(() => {
      expect(listDriveFolders).toHaveBeenCalledWith('folder-1', 'page-2')
      expect(screen.getByText('Brazil')).toBeInTheDocument()
    })
  })

  it('selects a single folder on click', async () => {
    listDriveFolders.mockResolvedValue({
      folders: [{ id: 'folder-1', name: 'Japan' }],
      nextPageToken: null,
    })

    renderWithProviders(<DriveExplorer driveConnected />)

    const row = await screen.findByText('Japan')
    await userEvent.click(row)

    expect(screen.getByText('1 folder selected.')).toBeInTheDocument()
    expect(row.closest('[role="treeitem"]')).toHaveAttribute('aria-selected', 'true')
  })

  it('adds to the selection on ctrl/cmd click (multiple selection)', async () => {
    listDriveFolders.mockResolvedValue({
      folders: [
        { id: 'folder-1', name: 'Japan' },
        { id: 'folder-2', name: 'Brazil' },
      ],
      nextPageToken: null,
    })

    renderWithProviders(<DriveExplorer driveConnected />)

    const japan = await screen.findByText('Japan')
    const brazil = screen.getByText('Brazil')

    await userEvent.click(japan)
    fireEvent.click(brazil, { ctrlKey: true })

    expect(screen.getByText('2 folders selected.')).toBeInTheDocument()
  })

  it('shows the ancestor path of the last clicked folder as a breadcrumb', async () => {
    listDriveFolders.mockResolvedValue({
      folders: [{ id: 'folder-1', name: 'Japan' }],
      nextPageToken: null,
    })

    renderWithProviders(<DriveExplorer driveConnected />)

    const row = await screen.findByText('Japan')
    await userEvent.click(row)

    const breadcrumb = screen.getByRole('navigation', { name: 'Selected folder path' })
    expect(within(breadcrumb).getByText('Japan')).toBeInTheDocument()
  })

  it('shows matching folders when searching', async () => {
    listDriveFolders.mockResolvedValue(EMPTY_PAGE)
    searchDriveFolders.mockResolvedValue({
      folders: [{ id: 'folder-9', name: 'Japan Trip 2019' }],
      nextPageToken: null,
    })

    renderWithProviders(<DriveExplorer driveConnected />)

    await userEvent.type(screen.getByLabelText('Search Drive folders'), 'japan')

    await waitFor(() => {
      expect(searchDriveFolders).toHaveBeenCalledWith('japan', null)
      expect(screen.getByText('Japan Trip 2019')).toBeInTheDocument()
    })
  })

  it('selects a search result on click, same as a tree row', async () => {
    listDriveFolders.mockResolvedValue(EMPTY_PAGE)
    searchDriveFolders.mockResolvedValue({
      folders: [{ id: 'folder-9', name: 'Japan Trip 2019' }],
      nextPageToken: null,
    })

    renderWithProviders(<DriveExplorer driveConnected />)

    await userEvent.type(screen.getByLabelText('Search Drive folders'), 'japan')
    const result = await screen.findByText('Japan Trip 2019')
    await userEvent.click(result)

    expect(screen.getByText('1 folder selected.')).toBeInTheDocument()
  })

  it('loads the next page of search results on "Load more"', async () => {
    listDriveFolders.mockResolvedValue(EMPTY_PAGE)
    searchDriveFolders.mockImplementation((_query: string, pageToken?: string | null) => {
      if (!pageToken) {
        return Promise.resolve({
          folders: [{ id: 'folder-1', name: 'Japan Trip 2019' }],
          nextPageToken: 'page-2',
        } satisfies DriveFolderPage)
      }
      return Promise.resolve({
        folders: [{ id: 'folder-2', name: 'Japan Trip 2021' }],
        nextPageToken: null,
      } satisfies DriveFolderPage)
    })

    renderWithProviders(<DriveExplorer driveConnected />)

    await userEvent.type(screen.getByLabelText('Search Drive folders'), 'japan')
    await screen.findByText('Japan Trip 2019')

    await userEvent.click(screen.getByRole('button', { name: 'Load more' }))

    await waitFor(() => {
      expect(searchDriveFolders).toHaveBeenCalledWith('japan', 'page-2')
      expect(screen.getByText('Japan Trip 2021')).toBeInTheDocument()
    })
  })

  it('shows an error message when the root folder listing fails', async () => {
    listDriveFolders.mockRejectedValue(new Error('backend unreachable'))

    renderWithProviders(<DriveExplorer driveConnected />)

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/could not load your google drive/i)
    })
  })

  it('loads the next page of root folders on "Load more"', async () => {
    listDriveFolders.mockImplementation((parentId: string, pageToken?: string | null) => {
      if (parentId !== 'root') {
        return Promise.resolve(EMPTY_PAGE)
      }
      if (!pageToken) {
        return Promise.resolve({
          folders: [{ id: 'folder-1', name: 'Japan' }],
          nextPageToken: 'page-2',
        } satisfies DriveFolderPage)
      }
      return Promise.resolve({
        folders: [{ id: 'folder-2', name: 'Brazil' }],
        nextPageToken: null,
      } satisfies DriveFolderPage)
    })

    renderWithProviders(<DriveExplorer driveConnected />)

    await screen.findByText('Japan')
    await userEvent.click(screen.getByRole('button', { name: 'Load more' }))

    await waitFor(() => {
      expect(listDriveFolders).toHaveBeenCalledWith('root', 'page-2')
      expect(screen.getByText('Brazil')).toBeInTheDocument()
    })
  })

  it('carries the selected folder id and name in the drag payload', async () => {
    listDriveFolders.mockResolvedValue({
      folders: [{ id: 'folder-1', name: 'Japan' }],
      nextPageToken: null,
    })

    renderWithProviders(<DriveExplorer driveConnected />)

    const row = (await screen.findByText('Japan')).closest('[role="treeitem"]') as HTMLElement
    const dataTransfer = { setData: vi.fn(), effectAllowed: '' }

    fireEvent.dragStart(row, { dataTransfer })

    expect(dataTransfer.setData).toHaveBeenCalledWith(
      'application/json',
      JSON.stringify({ folders: [{ driveFolderId: 'folder-1', name: 'Japan' }] }),
    )
  })
})
