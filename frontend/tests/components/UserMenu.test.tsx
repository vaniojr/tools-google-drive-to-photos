import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { UserMenu } from '../../src/features/auth/UserMenu'
import { renderWithProviders } from '../testUtils'

const { getSession, logout } = vi.hoisted(() => ({
  getSession: vi.fn(),
  logout: vi.fn(),
}))

vi.mock('../../src/api/authApi', async () => {
  const actual =
    await vi.importActual<typeof import('../../src/api/authApi')>('../../src/api/authApi')
  return { ...actual, getSession, logout }
})

describe('UserMenu', () => {
  beforeEach(() => {
    getSession.mockReset()
    logout.mockReset()
  })

  it('shows the current user email and logs out on click', async () => {
    getSession.mockResolvedValue({
      id: '1',
      email: 'user@example.com',
      displayName: null,
      profileImageUrl: null,
      googleConnected: true,
    })
    logout.mockResolvedValue({ success: true })

    renderWithProviders(<UserMenu />)

    await waitFor(() => {
      expect(screen.getByText('user@example.com')).toBeInTheDocument()
    })

    await userEvent.click(screen.getByRole('button', { name: 'Log out' }))

    await waitFor(() => {
      expect(logout).toHaveBeenCalledOnce()
    })
  })

  it('renders nothing while there is no session', async () => {
    getSession.mockRejectedValue(new Error('unauthenticated'))

    renderWithProviders(<UserMenu />)

    await waitFor(() => {
      expect(getSession).toHaveBeenCalled()
    })
    expect(screen.queryByRole('button', { name: 'Log out' })).not.toBeInTheDocument()
  })
})
