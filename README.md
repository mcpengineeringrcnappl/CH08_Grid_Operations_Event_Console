# Grid Operations Event Console

Chapter 8 implementation from the MCP Engineering PRDs. This synthetic utility control-room console demonstrates stateless Streamable HTTP, body-mirrored routing headers, authenticated asset reads, `subscriptions/listen`, SSE delivery and cursor-based event recovery.

> Synthetic grid assets, outage records, telemetry and events only. This read-only learning console cannot switch equipment, dispatch crews or issue control instructions. Simulated events are written only to a local fixture ledger. Do not enter real operational data.

## Run with Docker Compose

Prerequisites: Docker Engine/Desktop with Compose v2 and network access for the initial image build. Create a private password once:

```bash
python3 -c 'import os,secrets; fd=os.open(".env", os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600); f=os.fdopen(fd,"w"); f.write("POSTGRES_PASSWORD="+secrets.token_urlsafe(32)+"\nGRID_SUBNET=10.253.51.0/24\n"); f.close()'
docker compose up --build -d
docker compose ps
```

Keep the ignored `.env` for later starts; the command refuses to overwrite an existing credentials file. PostgreSQL persists in the `grid-data` volume. All published services bind to loopback.

| Surface | URL |
|---|---|
| Grid operations console | <http://localhost:5181> |
| Request history | <http://localhost:5181/history> |
| API Explorer | <http://localhost:5181/api> |
| Streamable HTTP MCP endpoint | <http://localhost:8008/mcp/> |
| Swagger UI | <http://localhost:5181/docs> or <http://localhost:8008/docs> |
| Backend readiness | <http://localhost:8008/api/v1/health> |

Demo identities are `demo-operator`, `demo-engineer`, `demo-analyst` and `demo-admin`. These public local fixtures are not production authentication.

```bash
docker compose logs --tail=80 backend
docker compose stop       # keeps .env and PostgreSQL volume
docker compose up -d      # resumes the same project
```

## Try the event flow

1. Select a grid workspace and inspect an asset through status, outage, diagnostics or maintenance context.
2. Open **Live MCP capabilities** to see tools, a resource and a prompt discovered through Streamable HTTP.
3. Start the event feed. It first replays durable events after the displayed cursor, then listens for `subscriptions/listen` notifications.
4. As the administrator, simulate a synthetic event. The notification contains only the workspace event URI; the client fetches the event record through the authorized cursor API.
5. Stop the stream, restart it from the cursor and inspect request history, routing tests, API Explorer, Swagger and the seven-question Knowledge Base topics.

## Transport and trust boundaries

The live client/server pair uses the official MCP Python SDK 2.3.0 and protocol `2026-07-28` over stateless Streamable HTTP. Modern request metadata is validated at `params._meta`. `Mcp-Method`, `Mcp-Name` and `MCP-Protocol-Version` must mirror the JSON-RPC method, named operation/resource and protocol version before dispatch. The body limit is 1 MiB; host and origin allow-lists are explicit.

Routing headers are hints, not identity. The gateway independently validates the bearer, and each MCP handler rechecks workspace authorization. Subscription notifications contain only the exact workspace event URI; durable details live in PostgreSQL and are fetched with a workspace-scoped cursor. The HTTP stream is bounded to 120 seconds and 20 concurrent consumers. Reconnect supports duplicate-tolerant cursor replay; no exactly-once delivery claim is made.

## Implemented stack

| Technology | Role |
|---|---|
| Python 3.13, FastAPI, Pydantic | Typed API, gateway middleware and generated OpenAPI/Swagger |
| Official MCP Python SDK 2.3.0 | Stateless Streamable HTTP, routing, discovery, tools/resources/prompts and subscriptions |
| LangChain 1.x, LangGraph 1.x | Fixed evidence-first asset/outage context workflow |
| PostgreSQL 17, Psycopg 3 | Requests, invocation audit and cursor-addressable synthetic events |
| OpenTelemetry SDK | Local HTTP/MCP spans, counters and latency; external export disabled |
| React 19, TypeScript, React Router, Vite, Lucide | Operator console, live event feed and learning UI |
| pytest, Vitest, Playwright | Routing, protocol, authorization, event replay, UI and browser tests |
| Docker Compose, nginx | Isolated PostgreSQL, backend and static frontend |

Dependencies are pinned in [backend/requirements.lock](backend/requirements.lock) and [frontend/package-lock.json](frontend/package-lock.json). No external language model or telemetry exporter is used.

## API and MCP

See [docs/API.md](docs/API.md) for HTTP and MCP operations, [docs/architecture.md](docs/architecture.md) for transport/subscription boundaries, and [docs/screenshots/index.md](docs/screenshots/index.md) for captures. The compatibility and routing guards are specific to the pinned 2026-07-28 baseline; they are not a formal conformance claim.

## Tests

```bash
docker compose exec -T backend python -m pytest -q -p no:cacheprovider
cd frontend
npm ci
npm test
npm run build
npx playwright install chromium   # only if Playwright's browser is absent
npm run test:e2e
npm run screenshots              # requires the running Compose app
```

## Working screenshots

The [screenshot index](docs/screenshots/index.md) links 16 captures of routed requests, the live feed, simulated events, capabilities, learning topics, API and mobile console.

- [Grid event console](docs/screenshots/01-grid-event-console.png)
- [Routed diagnostics](docs/screenshots/02-routed-diagnostics.png)
- [Live subscription](docs/screenshots/03-live-subscription.png)
- [Synthetic event](docs/screenshots/04-synthetic-event.png)
- [Live MCP capabilities](docs/screenshots/05-live-mcp-capabilities.png)
- [Routing headers learning](docs/screenshots/07-routing-headers-learning.png)
- [Subscriptions learning](docs/screenshots/09-subscriptions-learning.png)
- [Cursor replay learning](docs/screenshots/10-cursor-replay-learning.png)
- [API Explorer](docs/screenshots/12-api-explorer.png)
- [Swagger UI](docs/screenshots/13-swagger.png)
- [Mobile layout](docs/screenshots/16-grid-mobile.png)

## Scope and limits

This folder implements Chapter 8 only. Chapters 1–7 have separate implementations; Chapters 9–45 remain pending individual projects. Grid assets, outage records and event payloads are synthetic. Production identity, TLS termination, utility-system integration, real operational safety controls, high-volume backpressure testing, retention/backup policy, external telemetry and formal conformance remain out of scope.
