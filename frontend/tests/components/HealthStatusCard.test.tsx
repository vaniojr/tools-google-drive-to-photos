import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { HealthStatusCard } from '../../src/components/HealthStatusCard'

describe('HealthStatusCard', () => {
  it('shows a loading state while the check is in flight', () => {
    render(
      <HealthStatusCard label="Backend liveness" isLoading isError={false} status={undefined} />,
    )

    expect(screen.getByText('Checking…')).toBeInTheDocument()
  })

  it('shows an error state when the check fails', () => {
    render(
      <HealthStatusCard label="Backend liveness" isLoading={false} isError status={undefined} />,
    )

    expect(screen.getByText('Unreachable')).toBeInTheDocument()
  })

  it('shows the reported status once the check succeeds', () => {
    render(
      <HealthStatusCard
        label="Backend liveness"
        isLoading={false}
        isError={false}
        status="alive"
      />,
    )

    expect(screen.getByText('alive')).toBeInTheDocument()
  })

  it('exposes the result through an accessible live region', () => {
    render(
      <HealthStatusCard
        label="Backend liveness"
        isLoading={false}
        isError={false}
        status="alive"
      />,
    )

    expect(screen.getByRole('status')).toHaveTextContent('Backend liveness')
  })
})
