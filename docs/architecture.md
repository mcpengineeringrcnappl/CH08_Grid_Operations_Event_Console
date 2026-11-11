# Grid Operations Event Console Architecture

```mermaid
flowchart LR
  U[Grid operator / engineer / analyst] --> UI[React event console]
  UI --> API[FastAPI host / BFF]
  API --> AUTH[Bearer identity + workspace policy]
  API --> MCPGUARD[Streamable HTTP gateway guard]
  MCPGUARD --> ROUTE[Validate body/header routing mirrors]
  ROUTE --> MCP[Official MCP SDK stateless server]
  MCP --> DOMAIN[Asset / outage / diagnostics fixtures]
  API --> DB[(PostgreSQL requests, event cursors and audit)]
  MCP --> DB
  MCP --> BUS[Workspace-scoped subscription bus]
  BUS --> LISTEN[subscriptions/listen]
  LISTEN --> SSE[Bounded SSE bridge]
  SSE --> UI
  UI --> CURSOR[Replay durable events after cursor]
  CURSOR --> DB
```

The backend separates application routes, transport validation, MCP session/client, grid domain and PostgreSQL persistence. The Streamable HTTP app runs stateless at the protocol layer. A gateway checks content type, 1 MiB body limit, host/origin, bearer and body/header routing agreement before dispatch.

The host invokes only read-only asset status, outage, routed diagnostics and maintenance-window tools. The server exposes a scoped asset resource and reviewed prompt. There are no switching, crew dispatch or control tools. Routing headers never establish identity; the bearer is validated separately, and every domain access checks workspace scope.

Event notifications are workspace resource URIs only. Detailed events are durable PostgreSQL rows with monotonically increasing cursors and are fetched through a separately authorized API. On reconnect, the client replays after its last cursor and tolerates duplicate event IDs. Streams have a 120-second limit, heartbeat, bounded page size and concurrency cap; exactly-once delivery is not claimed.

API correlation IDs, grid request IDs and event cursors remain distinct. All asset, outage and telemetry fixtures are synthetic. Production requires TLS ingress, verified utility identity, real operational safety controls, high-volume backpressure testing, retention/recovery, external telemetry and independent security/conformance review.
