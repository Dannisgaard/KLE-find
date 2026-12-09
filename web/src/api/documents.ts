import { request } from './http'
import type { Suggestions } from '../types'

/**
 * Suggestions from an uploaded document. This goes to REST, not MCP: MCP has no file tool,
 * and the route checks the file size and type on the server.
 */
export function suggestFromDocument(file: File, count: number): Promise<Suggestions> {
  const form = new FormData()
  form.append('file', file)
  form.append('count', String(count))
  return request<Suggestions>('/api/v1/suggestions/document', { method: 'POST', body: form })
}
