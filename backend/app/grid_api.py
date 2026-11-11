import asyncio
import json
import logging
import os
import time
import uuid
from contextlib import asynccontextmanager
from time import monotonic

from fastapi import Depends, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from mcp.server.subscriptions import InMemorySubscriptionBus
from mcp.server.transport_security import TransportSecuritySettings
from mcp.shared.subscriptions import ResourceUpdated

from .grid_transport import MCPAdapter
from .grid_agent import GridOperationsAgent
from .grid_domain import ASSETS, DEMO_TOKENS, IDENTITIES, LIVE_PROTOCOL_VERSION, WORKSPACES, authorize
from .grid_mcp import build_server, publish_asset_update
from .grid_models import AppError, FeedbackInput, GridRequestInput, SimulatedEventInput
from .grid_protocol import ProtocolValidationError, validate_http_route
from .grid_store import Store
from .grid_telemetry import Telemetry

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
LOGGER = logging.getLogger("grid.api")
BEARER = HTTPBearer(auto_error=False)
MCP_HOSTS = {"127.0.0.1:8001", "localhost:8001", "127.0.0.1:8008", "localhost:8008"}
MCP_ORIGINS = {"http://localhost:5181", "http://127.0.0.1:5181", "http://localhost:8008", "http://127.0.0.1:8008"}


def _response(send, status: int, body: dict):
    async def send_response():
        data = json.dumps(body).encode()
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"content-type", b"application/json"), (b"cache-control", b"no-store")]})
        await send({"type": "http.response.body", "body": data})
    return send_response()


class ProtocolHeaderGuard:
    """Authenticate the bearer and validate routing mirrors before MCP dispatch."""

    def __init__(self, app, max_body_bytes: int = 1_048_576):
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {key.decode("latin1").lower(): value.decode("latin1")
                   for key, value in scope.get("headers", [])}
        host = headers.get("host", "").lower()
        if host not in MCP_HOSTS:
            await _response(send, 400, {"error": {"category": "invalid_host", "message": "MCP host is not allowed."}})
            return
        origin = headers.get("origin")
        if origin and origin not in MCP_ORIGINS:
            await _response(send, 403, {"error": {"category": "origin_denied", "message": "MCP origin is not allowed."}})
            return
        scheme, _, token = headers.get("authorization", "").partition(" ")
        actor = DEMO_TOKENS.get(token) if scheme.lower() == "bearer" else None
        if not actor:
            await _response(send, 401, {"error": {"category": "authentication_required", "message": "A valid synthetic grid bearer is required."}})
            return
        if scope.get("method", "GET").upper() != "POST":
            await self.app(scope, receive, send)
            return
        if not headers.get("content-type", "").lower().startswith("application/json"):
            await _response(send, 415, {"error": {"category": "content_type", "message": "MCP POST requests require application/json."}})
            return

        chunks = []
        size = 0
        more_body = True
        while more_body:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            size += len(chunk)
            if size > self.max_body_bytes:
                await _response(send, 413, {"error": {"category": "body_too_large", "message": "MCP request exceeds the configured body limit."}})
                return
            chunks.append(chunk)
            more_body = message.get("more_body", False)
        body = b"".join(chunks)
        try:
            message = json.loads(body)
            validate_http_route(message, headers)
        except (json.JSONDecodeError, ProtocolValidationError, TypeError) as error:
            await _response(send, 400, {"error": {"category": "routing_validation", "message": str(error)}})
            return

        replayed = False
        async def replay_receive():
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        await self.app(scope, replay_receive, send)


def create_app(store=None, adapter=None, agent=None):
    store = store or Store(os.environ.get("DATABASE_URL", "postgresql://grid:grid@localhost/grid"))
    telemetry = Telemetry()
    subscriptions = InMemorySubscriptionBus()
    server = build_server(store, subscriptions)
    mcp_http_app = server.streamable_http_app(streamable_http_path="/", stateless_http=True,
                                               json_response=False, max_request_body_size=1_048_576,
                                               max_sessions=64,
                                               transport_security=TransportSecuritySettings(
                                                   allowed_hosts=sorted(MCP_HOSTS),
                                                   allowed_origins=sorted(MCP_ORIGINS)))
    adapter = adapter or MCPAdapter(store, telemetry, os.environ.get("MCP_ENDPOINT", "http://127.0.0.1:8001/mcp/"))
    agent = agent or GridOperationsAgent(adapter)
    active_streams = asyncio.Semaphore(20)

    @asynccontextmanager
    async def lifespan(_app):
        store.initialize()
        async with server.session_manager.run():
            yield
        telemetry.shutdown()

    app = FastAPI(title="Grid Operations Event Console API", version="1.0.0",
                  description="Chapter 8 synthetic utility operations sandbox with authenticated stateless Streamable HTTP, routing-header validation and cursor-recoverable resource subscriptions.",
                  lifespan=lifespan)
    app.state.store, app.state.adapter, app.state.agent = store, adapter, agent
    app.state.subscriptions = subscriptions
    app.mount("/mcp", ProtocolHeaderGuard(mcp_http_app))

    def safe_error(error: AppError, request: Request):
        trace = getattr(request.state, "trace", uuid.uuid4().hex)
        LOGGER.warning("request_error category=%s status=%s trace=%s", error.category, error.status, trace)
        return JSONResponse({"error": {"category": error.category, "message": error.message,
                                        "retryable": error.retryable, "correlation_id": trace}},
                            status_code=error.status,
                            headers={"X-Correlation-ID": trace, "Cache-Control": "no-store"})

    @app.middleware("http")
    async def trace_and_write_policy(request: Request, call_next):
        request.state.trace = uuid.uuid4().hex
        if request.method not in {"GET", "HEAD", "OPTIONS"} and not request.url.path.startswith("/mcp"):
            allowed = {"http://localhost:5181", "http://127.0.0.1:5181", "http://localhost:8008", "http://127.0.0.1:8008"}
            origin = request.headers.get("origin")
            if origin and origin not in allowed:
                return safe_error(AppError("permission_denied", "Unapproved browser origin.", 403), request)
            if request.headers.get("x-requested-with") != "grid-event-console":
                return safe_error(AppError("permission_denied", "The grid-console mutation marker is required.", 403), request)
        started = time.monotonic()
        with telemetry.tracer.start_as_current_span("http.request") as span:
            context = span.get_span_context()
            if context.is_valid:
                request.state.trace = f"{context.trace_id:032x}"
            try:
                response = await call_next(request)
            except AppError as error:
                return safe_error(error, request)
            elapsed = round((time.monotonic() - started) * 1000)
            route = getattr(request.scope.get("route"), "path", "unmatched")
            span.set_attributes({"http.request.method": request.method, "http.route": route,
                                 "http.response.status_code": response.status_code})
            telemetry.record_request(route, request.method, response.status_code, elapsed)
            response.headers["X-Correlation-ID"] = request.state.trace
            response.headers["Cache-Control"] = "no-store"
            return response

    @app.exception_handler(AppError)
    async def app_error(request: Request, error: AppError):
        return safe_error(error, request)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, _error: RequestValidationError):
        return safe_error(AppError("validation", "Check the grid workspace, asset and event contract.", 422), request)

    def principal(credentials: HTTPAuthorizationCredentials | None = Depends(BEARER)) -> str:
        token = credentials.credentials if credentials and credentials.scheme.lower() == "bearer" else None
        if token not in IDENTITIES:
            raise AppError("authentication_required", "Select a synthetic grid identity to continue.", 401)
        return token

    def identity(actor: str = Depends(principal)) -> str:
        return actor

    def write_header(value: str = Header(..., alias="X-Requested-With", description="Required mutation marker. Literal value grid-event-console.")):
        return value

    @app.get("/api/v1/demo-identities", tags=["Identity"], summary="List synthetic grid identities")
    async def demo_identities():
        return {"identities": [{"token": token, **details} for token, details in IDENTITIES.items()],
                "mode": "Local synthetic picker only; not production authentication."}

    @app.get("/api/v1/session", tags=["Identity"], summary="Read the authenticated synthetic identity")
    async def session(actor: str = Depends(identity)):
        return IDENTITIES[actor]

    @app.get("/api/v1/workspaces", tags=["Grid context"], summary="List authorized grid workspaces")
    async def workspaces(actor: str = Depends(identity)):
        return {"workspaces": [WORKSPACES[key] for key in IDENTITIES[actor]["workspaces"]]}

    @app.get("/api/v1/assets", tags=["Grid context"], summary="List synthetic grid assets in an authorized workspace")
    async def assets(workspace_id: str, actor: str = Depends(identity)):
        authorize(actor, workspace_id)
        return {"assets": [asset for asset in ASSETS.values() if asset["workspace_id"] == workspace_id]}

    @app.get("/api/v1/capabilities", tags=["MCP"], summary="Discover tools, resource and prompt over live Streamable HTTP")
    async def capabilities(workspace_id: str, actor: str = Depends(identity)):
        authorize(actor, workspace_id)
        return {"capabilities": await adapter.catalogue(actor, workspace_id)}

    @app.get("/api/v1/resources/assets/{asset_id}", tags=["MCP"], summary="Read an authorized grid asset resource")
    async def asset_resource(asset_id: str, workspace_id: str, actor: str = Depends(identity)):
        authorize(actor, workspace_id)
        return await adapter.read_resource(actor, workspace_id, asset_id)

    @app.post("/api/v1/requests", tags=["Operations"], summary="Create a correlated read-only grid context request")
    async def create_request(body: GridRequestInput, request: Request,
                             idempotency_key: str = Header(min_length=8, max_length=100, alias="Idempotency-Key"),
                             actor: str = Depends(identity), _write_header: str = Depends(write_header)):
        authorize(actor, body.workspace_id)
        request_id, fresh = store.create_request(actor, body.model_dump(mode="json"), idempotency_key, request.state.trace)
        if fresh:
            try:
                result = await agent.run(actor, body.workspace_id, body.asset_id, body.operation,
                                         request_id, body.question, request.state.trace)
                store.finish(actor, body.workspace_id, request_id, request.state.trace, result=result)
            except AppError as error:
                store.finish(actor, body.workspace_id, request_id, request.state.trace,
                             error={"category": error.category, "message": error.message, "retryable": error.retryable})
                raise
        return store.request(actor, body.workspace_id, request_id)

    @app.get("/api/v1/requests/{request_id}", tags=["Operations"], summary="Read grid context result and invocation records")
    async def request_detail(request_id: str, workspace_id: str, actor: str = Depends(identity)):
        return store.request(actor, workspace_id, request_id)

    @app.get("/api/v1/events", tags=["Subscriptions"], summary="Read durable grid events after a workspace cursor")
    async def events(workspace_id: str, after: int = 0, limit: int = 100, actor: str = Depends(identity)):
        return store.events(actor, workspace_id, after, limit)

    @app.get("/api/v1/subscriptions/stream", tags=["Subscriptions"], summary="Subscribe to MCP resource updates and replay events after a cursor")
    async def event_stream(workspace_id: str, cursor: int = 0, request: Request = None,
                           actor: str = Depends(identity)):
        authorize(actor, workspace_id)
        if cursor < 0:
            raise AppError("validation", "Subscription cursor must be non-negative.", 422)

        async def stream():
            async with active_streams:
                current = cursor

                async def replay_after_cursor():
                    nonlocal current
                    while True:
                        page = store.events(actor, workspace_id, current, 100)
                        for record in page["events"]:
                            current = record["cursor"]
                            yield record
                        if not page["has_more"]:
                            break

                try:
                    async with adapter.listen(actor, workspace_id) as notifications:
                        async for event in replay_after_cursor():
                            yield _sse(event)
                        iterator = notifications.__aiter__()
                        pending = asyncio.create_task(anext(iterator))
                        deadline = monotonic() + 120
                        try:
                            while monotonic() < deadline and not await request.is_disconnected():
                                done, _ = await asyncio.wait({pending}, timeout=15)
                                if not done:
                                    yield ": keep-alive\n\n"
                                    continue
                                try:
                                    notification = pending.result()
                                except StopAsyncIteration:
                                    break
                                pending = asyncio.create_task(anext(iterator))
                                event = getattr(notification, "event", notification)
                                if getattr(event, "uri", None) != f"grid://{workspace_id}/events":
                                    continue
                                async for record in replay_after_cursor():
                                    yield _sse(record)
                        finally:
                            if not pending.done():
                                pending.cancel()
                                await asyncio.gather(pending, return_exceptions=True)
                except asyncio.CancelledError:
                    raise
                except AppError as error:
                    LOGGER.warning("subscription_end category=%s trace=%s", error.category, request.state.trace)

        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache, no-store", "X-Accel-Buffering": "no"})

    @app.post("/api/v1/admin/events/simulate", tags=["Administration"], summary="Append a synthetic grid event and publish a scoped resource update")
    async def simulate_event(body: SimulatedEventInput, request: Request,
                             actor: str = Depends(identity), _write_header: str = Depends(write_header)):
        event = store.create_simulated_event(actor, body.workspace_id, body.asset_id,
                                             body.event_type, body.severity, body.summary, request.state.trace)
        await publish_asset_update(subscriptions, body.workspace_id)
        return event

    @app.get("/api/v1/history", tags=["History"], summary="Read actor-scoped grid requests and audit events")
    async def history(workspace_id: str, actor: str = Depends(identity)):
        return store.history(actor, workspace_id)

    @app.post("/api/v1/requests/{request_id}/feedback", tags=["Feedback"], summary="Rate a grid context result or flag an unsafe output")
    async def feedback(request_id: str, body: FeedbackInput, actor: str = Depends(identity),
                       _write_header: str = Depends(write_header)):
        if body.rating != "helpful" and not body.reason.strip():
            raise AppError("validation", "A reason is required for incorrect or unsafe feedback.", 422)
        store.feedback(request_id, actor, body.workspace_id, body.rating, body.reason)
        return {"status": "recorded"}

    @app.get("/api/v1/admin/capabilities", tags=["Administration"], summary="Read workspace MCP capability policy")
    async def admin_capabilities(workspace_id: str, actor: str = Depends(identity)):
        if actor != "demo-admin":
            raise AppError("permission_denied", "Capability administration requires the synthetic administrator.", 403)
        authorize(actor, workspace_id)
        return {"capabilities": [{"name": name, "enabled": enabled}
                                  for name, enabled in store.capabilities(workspace_id, True).items()]}

    @app.patch("/api/v1/admin/capabilities/{capability_id}", tags=["Administration"], summary="Enable or disable a registered grid capability")
    async def set_capability(capability_id: str, workspace_id: str, enabled: bool, request: Request,
                             actor: str = Depends(identity), _write_header: str = Depends(write_header)):
        authorize(actor, workspace_id)
        store.set_capability(workspace_id, capability_id, enabled, actor, request.state.trace)
        return {"status": "updated"}

    @app.get("/api/v1/health", tags=["Operations"], summary="Check PostgreSQL readiness and Streamable HTTP protocol metadata")
    async def health():
        store.ready()
        return {"status": "ready", "database_engine": "PostgreSQL", "protocol_version": LIVE_PROTOCOL_VERSION,
                "mcp_sdk": "2.3.0", "transport": "streamable-http", "mode": "synthetic-local-demo"}

    @app.get("/api/v1/telemetry", tags=["Operations"], summary="Read local OpenTelemetry counters as an administrator")
    async def metrics(actor: str = Depends(identity)):
        if actor != "demo-admin":
            raise AppError("permission_denied", "Telemetry inspection requires the synthetic administrator.", 403)
        return telemetry.snapshot()

    return app


def _sse(event: dict) -> str:
    payload = json.dumps(event, default=str)
    return f"id: {event['cursor']}\nevent: grid.event\ndata: {payload}\n\n"


app = create_app()
