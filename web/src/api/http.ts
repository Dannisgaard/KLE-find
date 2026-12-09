/** Error from the API. code and message come from the JSON body that the back-end returns. */
export class ApiError extends Error {
  readonly code: string
  readonly status: number

  constructor(code: string, message: string, status: number) {
    super(message)
    this.code = code
    this.status = status
  }
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (init.body !== undefined && !(init.body instanceof FormData)) {
    headers['Content-Type'] = 'application/json'
  }

  let response: Response
  try {
    response = await fetch(path, { ...init, headers: { ...headers, ...(init.headers as Record<string, string>) } })
  } catch {
    throw new ApiError('network_error', 'Kunne ikke nå serveren', 0)
  }

  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { code?: string; message?: string } | null
    if (body?.code && body.message) {
      throw new ApiError(body.code, body.message, response.status)
    }
    // Not JSON: the error comes from nginx, or the server is down. Use a message a caseworker can act on.
    throw new ApiError('http_error', messageForStatus(response.status), response.status)
  }
  return (await response.json()) as T
}

function messageForStatus(status: number): string {
  if (status === 413) return 'Filen er for stor. Højst 10 MB.'
  if (status === 502 || status === 503 || status === 504) return 'Serveren svarer ikke. Prøv igen om lidt.'
  return `Der opstod en fejl (${status})`
}
