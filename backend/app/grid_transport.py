import json
import time
from contextlib import AsyncExitStack, asynccontextmanager

import httpx
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from .grid_domain import CAPABILITY_NAMES, LIVE_PROTOCOL_VERSION
from .grid_protocol import add_routing_headers
from .grid_models import AppError


class RoutedStreamableHTTPTransport:
    def __init__(self, url: str, token: str):
        self.url = url
        self.token = token
        self.exit_stack = AsyncExitStack()

    async def __aenter__(self):
        async def route_request(request: httpx.Request):
            try:
                add_routing_headers(request)
            except (ValueError, json.JSONDecodeError) as error:
                raise AppError("protocol_validation", str(error), 400) from error

        client = await self.exit_stack.enter_async_context(httpx.AsyncClient(
            headers={"Authorization": f"Bearer {self.token}"},
            timeout=httpx.Timeout(30, connect=5),
            event_hooks={"request": [route_request]},
            follow_redirects=False,
        ))
        streams = streamable_http_client(self.url, http_client=client, terminate_on_close=False)
        return await self.exit_stack.enter_async_context(streams)

    async def __aexit__(self, exc_type, exc_value, traceback):
        return await self.exit_stack.__aexit__(exc_type, exc_value, traceback)


class MCPAdapter:
    def __init__(self, store, telemetry=None, endpoint: str = "http://127.0.0.1:8001/mcp/"):
        self.store = store
        self.telemetry = telemetry
        self.endpoint = endpoint

    @asynccontextmanager
    async def connect(self, actor: str, workspace: str):
        self.store.guard(actor, workspace)
        transport = RoutedStreamableHTTPTransport(self.endpoint, actor)
        async with Client(transport, read_timeout_seconds=10, mode=LIVE_PROTOCOL_VERSION) as client:
            if client.protocol_version != LIVE_PROTOCOL_VERSION:
                raise AppError("protocol_mismatch", "Grid MCP server negotiated an unapproved protocol version.", 502)
            yield client

    async def invoke(self, client, actor: str, workspace: str, request_id: str,
                     name: str, arguments: dict, trace: str) -> dict:
        allowed = {"asset_status", "outage_lookup", "routed_diagnostics", "maintenance_windows"}
        if name not in allowed:
            raise AppError("permission_denied", "The grid host cannot invoke an unregistered capability.", 403)
        self.store.guard(actor, workspace, name)
        invocation_id = f"{request_id}:{name}"
        started = time.monotonic()
        outcome = "failed"
        try:
            if self.telemetry:
                with self.telemetry.tracer.start_as_current_span("mcp.tools.call") as span:
                    span.set_attribute("rpc.system", "jsonrpc")
                    span.set_attribute("rpc.method", "tools/call")
                    span.set_attribute("rpc.route.name", name)
                    span.set_attribute("grid.workspace_id", workspace)
                    result = await client.call_tool(name, {**arguments, "workspace_id": workspace})
            else:
                result = await client.call_tool(name, {**arguments, "workspace_id": workspace})
            if result.is_error:
                text = "\n".join(item.text for item in result.content if item.type == "text")
                try:
                    detail = json.loads(text)
                except json.JSONDecodeError as error:
                    raise AppError("provider_contract", "Grid MCP tool returned an invalid error object.", 502) from error
                raise AppError(detail.get("category", "provider_error"), detail.get("message", "Grid MCP request failed."),
                               int(detail.get("status", 502)), bool(detail.get("retryable", False)))
            if not isinstance(result.structured_content, dict):
                raise AppError("provider_contract", "Grid MCP tool returned no structured result.", 502)
            outcome = "completed"
            return result.structured_content
        finally:
            duration = round((time.monotonic() - started) * 1000)
            self.store.record_invocation(request_id, actor, workspace, invocation_id, name,
                                         outcome, duration, LIVE_PROTOCOL_VERSION, trace)
            if self.telemetry:
                self.telemetry.record_tool(name, outcome, duration)

    async def catalogue(self, actor: str, workspace: str) -> list[dict]:
        self.store.guard(actor, workspace)
        async with self.connect(actor, workspace) as client:
            tools = (await client.list_tools()).tools
            resources = (await client.list_resource_templates()).resource_templates
            prompts = (await client.list_prompts()).prompts
            found = [{"name": item.name, "kind": "tool", "description": item.description or "",
                      "input_schema": item.input_schema, "uri": None} for item in tools]
            found += [{"name": item.name, "kind": "resource", "description": item.description or "",
                       "input_schema": {}, "uri": str(item.uri_template)} for item in resources]
            found += [{"name": item.name, "kind": "prompt", "description": item.description or "",
                       "input_schema": {arg.name: "string" for arg in item.arguments or []}, "uri": None} for item in prompts]
            if {item["name"] for item in found} != set(CAPABILITY_NAMES):
                raise AppError("provider_contract", "Grid MCP discovery differs from the approved capability catalogue.", 502)
            enabled = self.store.capabilities(workspace)
            return [{**item, "id": item["name"], "side_effect": False,
                     "owner": "Grid Operations", "protocol_version": client.protocol_version}
                    for item in found if enabled.get(item["name"], False)]

    async def read_resource(self, actor: str, workspace: str, asset_id: str) -> dict:
        self.store.guard(actor, workspace, "grid_asset")
        async with self.connect(actor, workspace) as client:
            result = await client.read_resource(f"grid://{workspace}/assets/{asset_id}")
            if len(result.contents) != 1 or not hasattr(result.contents[0], "text"):
                raise AppError("provider_contract", "Grid asset resource has an invalid representation.", 502)
            try:
                return json.loads(result.contents[0].text)
            except json.JSONDecodeError as error:
                raise AppError("provider_contract", "Grid asset resource returned invalid JSON.", 502) from error

    @asynccontextmanager
    async def listen(self, actor: str, workspace: str):
        self.store.guard(actor, workspace)
        async with self.connect(actor, workspace) as client:
            async with client.listen(resource_subscriptions=[f"grid://{workspace}/events"]) as events:
                yield events
