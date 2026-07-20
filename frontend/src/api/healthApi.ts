import { apiGet } from './client'

export type HealthStatus = {
  status: string
}

export function getLiveness(): Promise<HealthStatus> {
  return apiGet<HealthStatus>('/health/live')
}

export function getReadiness(): Promise<HealthStatus> {
  return apiGet<HealthStatus>('/health/ready')
}
