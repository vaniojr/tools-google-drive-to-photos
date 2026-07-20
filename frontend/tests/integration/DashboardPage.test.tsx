import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import type { ReactElement } from 'react'
import { describe, expect, it, vi } from 'vitest'

import { DashboardPage } from '../../src/pages/DashboardPage'

vi.mock('../../src/api/healthApi', () => ({
  getLiveness: vi.fn().mockResolvedValue({ status: 'alive' }),
  getReadiness: vi.fn().mockResolvedValue({ status: 'ready' }),
}))

function renderWithClient(ui: ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>)
}

describe('DashboardPage', () => {
  it('displays liveness and readiness once both checks resolve', async () => {
    renderWithClient(<DashboardPage />)

    await waitFor(() => {
      expect(screen.getByText('alive')).toBeInTheDocument()
      expect(screen.getByText('ready')).toBeInTheDocument()
    })
  })
})
