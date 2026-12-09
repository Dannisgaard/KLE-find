import { request } from './http'
import type { UpdateStarted, UpdateStatus } from '../types'

export function getUpdateStatus(): Promise<UpdateStatus> {
  return request<UpdateStatus>('/api/v1/admin/status')
}

/** Starts a KLE load in the background. Use force to load even when the edition is unchanged. */
export function startUpdate(force: boolean): Promise<UpdateStarted> {
  return request<UpdateStarted>(`/api/v1/admin/update-kle?force=${force}`, { method: 'POST' })
}
