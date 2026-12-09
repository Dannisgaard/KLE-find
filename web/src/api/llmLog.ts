import { request } from './http'
import type { LlmCall, LlmSummary } from '../types'

export function listLlmCalls(limit = 100): Promise<LlmCall[]> {
  return request<LlmCall[]>(`/api/v1/admin/llm-log?limit=${limit}`)
}

export function getLlmSummary(days = 7): Promise<LlmSummary> {
  return request<LlmSummary>(`/api/v1/admin/llm-log/summary?days=${days}`)
}
