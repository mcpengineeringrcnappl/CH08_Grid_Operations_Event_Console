export interface Workspace { id: string; name: string; region: string }
export interface Identity { token?: string; id: string; name: string; role: string; workspaces: string[] }
export interface GridAsset { asset_id: string; workspace_id: string; name: string; asset_type: string; region: string; nominal_voltage_kv: number; source: string }
export interface Capability { id: string; name: string; kind: 'tool' | 'resource' | 'prompt'; description: string; input_schema: Record<string, unknown>; uri: string | null; side_effect: boolean; owner: string; protocol_version: string }
export interface GridEvent { cursor: number; event_id: string; workspace_id: string; asset_id: string; event_type: string; severity: 'info' | 'warning' | 'critical'; summary: string; created_at: string }
export interface GridRequest { id: string; actor: string; workspace_id: string; asset_id: string; operation: 'status' | 'outage' | 'diagnostics' | 'maintenance'; status: 'completed' | 'failed'; result: { evidence: Record<string, Record<string, unknown>>; workflow_steps: string[]; protocol_version: string; limitations: string } | null; error: { category: string; message: string; retryable: boolean } | null; created_at: string; correlation_id: string; invocations: { rpc_id: string; method: string; outcome: string; duration_ms: number; protocol: string; correlation_id: string }[] }
export interface GridHistory { requests: { id: string; asset_id: string; operation: string; status: string; created_at: string; correlation_id: string }[]; audit: { action: string; resource: string; outcome: string; correlation_id: string; created_at: string }[] }

export class ApiError extends Error {
  status: number
  category: string
  correlationId: string
  retryable: boolean
  constructor(status: number, detail: Record<string, unknown>) {
    const body = typeof detail.error === 'object' && detail.error !== null ? detail.error as Record<string, unknown> : detail
    super(typeof body.message === 'string' ? body.message : 'The API request could not be completed.')
    this.status = status
    this.category = typeof body.category === 'string' ? body.category : 'request_failed'
    this.correlationId = typeof body.correlation_id === 'string' ? body.correlation_id : ''
    this.retryable = body.retryable === true
  }
}

export async function api<T>(path: string, options: { method?: string; body?: unknown; headers?: Record<string, string>; signal?: AbortSignal } = {}): Promise<T> {
  const method = options.method ?? 'GET'
  const headers: Record<string, string> = {
    Authorization: `Bearer ${sessionStorage.getItem('grid-demo-token') ?? 'demo-operator'}`,
    ...options.headers,
  }
  if (method !== 'GET' && method !== 'HEAD') headers['X-Requested-With'] = 'grid-event-console'
  if (options.body !== undefined) headers['Content-Type'] = 'application/json'
  const response = await fetch(`/api/v1${path}`, { method, headers,
    body: options.body === undefined ? undefined : JSON.stringify(options.body), signal: options.signal, cache: 'no-store' })
  const value = await response.json().catch(() => ({})) as Record<string, unknown>
  if (!response.ok) throw new ApiError(response.status, value)
  return value as T
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return `${error.category}: ${error.message}${error.correlationId ? ` (trace ${error.correlationId})` : ''}`
  return error instanceof Error ? error.message : 'Unexpected request failure.'
}
