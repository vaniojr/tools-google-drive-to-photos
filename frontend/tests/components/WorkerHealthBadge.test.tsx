import { screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { WorkerHealthBadge } from '../../src/components/WorkerHealthBadge'
import { renderWithProviders } from '../testUtils'

const { getWorkerHealth } = vi.hoisted(() => ({ getWorkerHealth: vi.fn() }))

vi.mock('../../src/api/workersApi', () => ({ getWorkerHealth }))

describe('WorkerHealthBadge', () => {
  beforeEach(() => {
    getWorkerHealth.mockReset()
  })

  it('shows a healthy badge when every worker is healthy', async () => {
    getWorkerHealth.mockResolvedValue([
      {
        id: 'worker-1',
        status: 'idle',
        isHealthy: true,
        lastHeartbeatAt: '2026-01-01T00:00:00Z',
        hostname: 'worker-1',
      },
    ])

    renderWithProviders(<WorkerHealthBadge />)

    await waitFor(() => {
      expect(screen.getByText('Worker healthy')).toBeInTheDocument()
    })
  })

  it('shows a warning badge when a worker is unhealthy', async () => {
    getWorkerHealth.mockResolvedValue([
      {
        id: 'worker-1',
        status: 'idle',
        isHealthy: false,
        lastHeartbeatAt: '2026-01-01T00:00:00Z',
        hostname: 'worker-1',
      },
    ])

    renderWithProviders(<WorkerHealthBadge />)

    await waitFor(() => {
      expect(screen.getByText('Worker issue')).toBeInTheDocument()
    })
  })

  it('renders nothing when no worker has ever registered', async () => {
    getWorkerHealth.mockResolvedValue([])

    const { container } = renderWithProviders(<WorkerHealthBadge />)

    await waitFor(() => {
      expect(getWorkerHealth).toHaveBeenCalled()
    })
    expect(container).toBeEmptyDOMElement()
  })

  it('renders nothing when the request fails', async () => {
    getWorkerHealth.mockRejectedValue(new Error('failed'))

    const { container } = renderWithProviders(<WorkerHealthBadge />)

    await waitFor(() => {
      expect(getWorkerHealth).toHaveBeenCalled()
    })
    expect(container).toBeEmptyDOMElement()
  })
})
