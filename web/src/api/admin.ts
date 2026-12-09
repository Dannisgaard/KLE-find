import { request } from './http'
import type { UpdateStarted, UpdateStatus } from '../types'

export function getUpdateStatus(): Promise<UpdateStatus> {
  return request<UpdateStatus>('/api/v1/admin/status')
}

/** Starts a KLE load in the background. It always fetches the newest edition from the source. */
export function startUpdate(): Promise<UpdateStarted> {
  return request<UpdateStarted>('/api/v1/admin/update-kle?force=true', { method: 'POST' })
}
