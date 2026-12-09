import { request } from './http'

/** Calls an MCP tool through the back-end. The arguments are the same as the tool's own. */
export function callTool<T>(name: string, args: Record<string, unknown>): Promise<T> {
  return request<T>(`/api/v1/tools/${name}`, {
    method: 'POST',
    body: JSON.stringify({ arguments: args }),
  })
}
