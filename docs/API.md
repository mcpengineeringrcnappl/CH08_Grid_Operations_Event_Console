# Grid Operations Event Console API

The live FastAPI contract is available in the [API Explorer](http://localhost:5181/api), [Swagger UI](http://localhost:5181/docs) and [OpenAPI JSON](http://localhost:5181/openapi.json). The direct backend is at `http://localhost:8008`; the Streamable HTTP MCP endpoint is `http://localhost:8008/mcp/`.

Protected application endpoints require `Authorization: Bearer <demo-token>`. Tokens are `demo-operator`, `demo-engineer`, `demo-analyst` and `demo-admin`; these are local fixtures, not production authentication. Mutating REST routes also require `X-Requested-With: grid-event-console`. The MCP endpoint independently validates the bearer and does not use routing headers as identity.

## HTTP operations

| Method | Path | Purpose | Access |
|---|---|---|---|
| GET | `/api/v1/health` | PostgreSQL and protocol readiness | Local health |
| GET | `/api/v1/demo-identities` | List synthetic identities and workspaces | Public local demo |
| GET | `/api/v1/session` | Resolve bearer identity | Authenticated |
| GET | `/api/v1/workspaces` | List authorized grid workspaces | Authenticated |
| GET | `/api/v1/assets?workspace_id=...` | List synthetic workspace assets | Authenticated, scoped |
| GET | `/api/v1/capabilities?workspace_id=...` | Discover actual live MCP tools, resource and prompt | Authenticated, live SDK client |
| GET | `/api/v1/resources/assets/{asset_id}?workspace_id=...` | Read a scoped grid MCP resource | Authenticated, scoped |
| POST | `/api/v1/requests` | Run read-only asset/outage/diagnostic context | Authenticated, scoped, idempotency key |
| GET | `/api/v1/requests/{request_id}?workspace_id=...` | Read result and correlated invocation records | Request owner/workspace |
| GET | `/api/v1/events?workspace_id=...&after=...&limit=...` | Replay durable events after a cursor | Authenticated, scoped |
| GET | `/api/v1/subscriptions/stream?workspace_id=...&cursor=...` | Bridge MCP resource-update subscription to bounded SSE | Authenticated, scoped |
| POST | `/api/v1/admin/events/simulate` | Append a synthetic event and publish a resource update | Synthetic administrator |
| GET | `/api/v1/history?workspace_id=...` | Read actor-scoped requests and audit | Authenticated, scoped |
| POST | `/api/v1/requests/{request_id}/feedback` | Record helpful, incorrect or unsafe feedback | Request owner/workspace |
| GET | `/api/v1/admin/capabilities?workspace_id=...` | Inspect workspace capability policy | Synthetic administrator |
| PATCH | `/api/v1/admin/capabilities/{capability_id}?workspace_id=...&enabled=...` | Enable/disable a registered capability | Synthetic administrator |
| GET | `/api/v1/telemetry` | Read local HTTP/MCP counters | Synthetic administrator |

## Streamable HTTP routing

The MCP server uses the official SDK’s stateless Streamable HTTP app. Modern requests carry version and client capabilities in `params._meta`. The gateway requires:

| Header | Must match |
|---|---|
| `Mcp-Method` | JSON-RPC `method` |
| `Mcp-Name` | Named tool/prompt operation or resource URI when applicable |
| `MCP-Protocol-Version` | Protocol version in `params._meta` |

Missing or mismatched mirrors are rejected before MCP dispatch. Requests are JSON-only, bounded to 1 MiB and checked against explicit host/origin allow-lists. These headers are routing hints only. The bearer is validated independently by the gateway and again at the MCP domain boundary.

## Event cursors and subscriptions

`GET /api/v1/events?workspace_id=grid-north&after=0&limit=100` reads durable event rows with monotonically increasing cursors. The cursor is workspace-scoped, and page sizes are limited to 100.

The UI opens `GET /api/v1/subscriptions/stream?workspace_id=grid-north&cursor=1`. The backend subscribes to MCP `subscriptions/listen` for `grid://grid-north/events`, replays durable events after the cursor, and emits bounded SSE records. The MCP notification includes only the scoped resource URI; detailed event data is fetched from PostgreSQL under the verified principal.

On reconnect, the UI sends its last cursor and de-duplicates by event ID. The stream has a 120-second lifetime, 15-second heartbeats and a 20-connection cap. The subscription is a notification channel, not a durable log or exactly-once delivery guarantee.

`POST /api/v1/admin/events/simulate` accepts a synthetic `workspace_id`, `asset_id`, one of `asset.status.changed`, `outage.alert`, `telemetry.threshold`, severity and a short summary. It appends only to the local fixture ledger and publishes a resource-update notification; no grid equipment or external system is contacted.

## Live MCP capabilities

| Name | Type | Access | Behavior |
|---|---|---|---|
| `asset_status` | Tool | Read-only | Read scoped synthetic asset status |
| `outage_lookup` | Tool | Read-only | Read synthetic outage record |
| `routed_diagnostics` | Tool | Read-only | Retrieve diagnostic fixture and route metadata |
| `maintenance_windows` | Tool | Read-only | Look up fixture windows; creates no work order |
| `grid://{workspace_id}/assets/{asset_id}` | Resource | Read-only | Return scoped asset, status and outage context |
| `grid_event_triage` | Prompt | Reviewed template | Guide bounded event-context review |

Errors use `{ "error": { "category", "message", "retryable", "correlation_id" } }`. Credentials and raw stack traces are never returned.
