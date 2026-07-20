import { screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { LoginPage } from '../../src/pages/LoginPage'
import { renderWithProviders } from '../testUtils'

const { getSession } = vi.hoisted(() => ({ getSession: vi.fn() }))

vi.mock('../../src/api/authApi', async () => {
  const actual =
    await vi.importActual<typeof import('../../src/api/authApi')>('../../src/api/authApi')
  return { ...actual, getSession }
})

describe('LoginPage', () => {
  beforeEach(() => {
    getSession.mockReset()
  })

  it('shows a Sign in with Google link pointing at the backend', async () => {
    getSession.mockRejectedValue(new Error('not logged in'))

    renderWithProviders(<LoginPage />)

    await waitFor(() => {
      expect(screen.getByRole('link', { name: 'Sign in with Google' })).toHaveAttribute(
        'href',
        'http://localhost:8000/api/auth/google',
      )
    })
  })

  it('shows an error message when redirected back with an invalid_state error', async () => {
    getSession.mockRejectedValue(new Error('not logged in'))

    renderWithProviders(<LoginPage />, { route: '/login?error=invalid_state' })

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/expired or was invalid/i)
    })
  })

  it('does not show an error message on a plain visit', async () => {
    getSession.mockRejectedValue(new Error('not logged in'))

    renderWithProviders(<LoginPage />)

    await waitFor(() => {
      expect(screen.getByRole('link', { name: 'Sign in with Google' })).toBeInTheDocument()
    })
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})
