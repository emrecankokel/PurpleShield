// Phase 0: a hand-written call. From Phase 1 the API client is generated from
// the OpenAPI schema (docs/adr/0011-openapi-typescript-client.md).

export type LiveStatus = { status: 'ok' }

export async function fetchLiveStatus(signal?: AbortSignal): Promise<LiveStatus> {
  const response = await fetch('/api/v1/health/live', { signal })
  if (!response.ok) {
    throw new Error(`Health check failed with HTTP ${response.status}`)
  }
  return (await response.json()) as LiveStatus
}
