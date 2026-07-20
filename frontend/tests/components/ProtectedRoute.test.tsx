import { screen, waitFor } from '@testing-library/react'
import { Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { ProtectedRoute } from '../../src/components/ProtectedRoute'
import { renderWithProviders } from '../testUtils'

const { getSession } = vi.hoisted(() => ({ getSession: vi.fn() }))

vi.mock('../../src/api/authApi', async () => {
  const actual =
    await vi.importActual<typeof import('../../src/api/authApi')>('../../src/api/authApi')
  return { ...actual, getSession }
})

function renderProtectedApp() {
  return renderWithProviders(
    <Routes>
      <Route path="/login" element={<div>Login page</div>} />
      <Route element={<ProtectedRoute />}>
        <Route path="/" element={<div>Protected dashboard</div>} />
      </Route>
    </Routes>,
  )
}

describe('ProtectedRoute', () => {
  beforeEach(() => {
    getSession.mockReset()
  })

  it('renders the protected content when the session is valid', async () => {
    getSession.mockResolvedValue({
      id: '1',
      email: 'user@example.com',
      displayName: null,
      profileImageUrl: null,
      googleConnected: true,
    })

    renderProtectedApp()

    await waitFor(() => {
      expect(screen.getByText('Protected dashboard')).toBeInTheDocument()
    })
  })

  it('redirects to /login when there is no valid session', async () => {
    getSession.mockRejectedValue(new Error('unauthenticated'))

    renderProtectedApp()

    await waitFor(() => {
      expect(screen.getByText('Login page')).toBeInTheDocument()
    })
    expect(screen.queryByText('Protected dashboard')).not.toBeInTheDocument()
  })
})
