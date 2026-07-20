import { screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { AlbumsPanel } from '../../src/features/migrations/AlbumsPanel'
import { renderWithProviders } from '../testUtils'

const { listAlbums } = vi.hoisted(() => ({
  listAlbums: vi.fn(),
}))

vi.mock('../../src/api/albumsApi', () => ({
  listAlbums,
}))

describe('AlbumsPanel', () => {
  beforeEach(() => {
    listAlbums.mockReset()
  })

  it('shows an empty state when the user has no albums yet', async () => {
    listAlbums.mockResolvedValue([])

    renderWithProviders(<AlbumsPanel />)

    await waitFor(() => {
      expect(screen.getByText(/no albums yet/i)).toBeInTheDocument()
    })
  })

  it('lists albums this application created', async () => {
    listAlbums.mockResolvedValue([
      {
        id: 'album-1',
        googlePhotosAlbumId: 'google-album-1',
        title: 'Japan',
        sourceDriveFolderName: 'Japan',
        mediaItemCount: 42,
        status: 'active',
      },
    ])

    renderWithProviders(<AlbumsPanel />)

    await waitFor(() => {
      expect(screen.getByText('Japan')).toBeInTheDocument()
      expect(screen.getByText('42 items')).toBeInTheDocument()
    })
  })

  it('shows an error state when albums cannot be loaded', async () => {
    listAlbums.mockRejectedValue(new Error('failed'))

    renderWithProviders(<AlbumsPanel />)

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/could not load your albums/i)
    })
  })
})
