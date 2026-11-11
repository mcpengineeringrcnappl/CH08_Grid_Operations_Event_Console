import json
from typing import cast

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.subscriptions import InMemorySubscriptionBus
from mcp.server.mcpserver.exceptions import ResourceError, ToolError
from mcp.shared.subscriptions import ResourceUpdated
from mcp.types import ToolAnnotations
from pydantic import JsonValue

from .grid_domain import (CAPABILITY_NAMES, DEMO_TOKENS, asset_status as read_asset_status,
                          grid_asset, maintenance_windows as read_maintenance_windows,
                          outage_lookup as read_outage, routed_diagnostics as read_diagnostics)
from .grid_models import AppError
from .grid_store import Store

READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)


def actor_from_context(context: Context) -> str:
    headers = {key.lower(): value for key, value in (context.headers or {}).items()}
    authorization = headers.get("authorization", "")
    scheme, _, token = authorization.partition(" ")
    actor = DEMO_TOKENS.get(token) if scheme.lower() == "bearer" else None
    if not actor:
        raise AppError("authentication_required", "A verified synthetic grid bearer is required.", 401)
    return actor


def build_server(store: Store, subscriptions: InMemorySubscriptionBus) -> MCPServer:
    server = MCPServer("Grid Operations Event Console", version="1.0.0",
                       instructions="Synthetic grid operations only. Routing headers are validated hints, never identity. No switching, dispatch or control action is available.",
                       subscriptions=subscriptions)

    def safe_call(function, *args):
        try:
            return function(*args)
        except AppError as error:
            raise ToolError(json.dumps({"category": error.category, "message": error.message,
                                        "status": error.status, "retryable": error.retryable})) from error

    @server.tool(annotations=READ_ONLY, structured_output=True)
    def asset_status(asset_id: str, workspace_id: str, context: Context) -> dict[str, JsonValue]:
        """Read workspace-scoped synthetic grid asset status and source metadata."""
        actor = actor_from_context(context)
        store.guard(actor, workspace_id, "asset_status")
        return safe_call(read_asset_status, asset_id, workspace_id)

    @server.tool(annotations=READ_ONLY, structured_output=True)
    def outage_lookup(asset_id: str, workspace_id: str, context: Context) -> dict[str, JsonValue]:
        """Read synthetic outage state and affected-customer fixture for a grid asset."""
        actor = actor_from_context(context)
        store.guard(actor, workspace_id, "outage_lookup")
        return safe_call(read_outage, asset_id, workspace_id)

    @server.tool(annotations=READ_ONLY, structured_output=True)
    def routed_diagnostics(asset_id: str, workspace_id: str, context: Context) -> dict[str, JsonValue]:
        """Read routed diagnostics; MCP-Name is a routing hint and does not authorize access."""
        actor = actor_from_context(context)
        store.guard(actor, workspace_id, "routed_diagnostics")
        return safe_call(read_diagnostics, asset_id, workspace_id)

    @server.tool(annotations=READ_ONLY, structured_output=True)
    def maintenance_windows(asset_id: str, workspace_id: str, context: Context) -> dict[str, JsonValue]:
        """Read maintenance windows without creating work orders or switching assets."""
        actor = actor_from_context(context)
        store.guard(actor, workspace_id, "maintenance_windows")
        return safe_call(read_maintenance_windows, asset_id, workspace_id)

    @server.resource("grid://{workspace_id}/assets/{asset_id}", name="grid_asset", mime_type="application/json")
    def grid_asset_resource(workspace_id: str, asset_id: str, context: Context) -> str:
        try:
            actor = actor_from_context(context)
            store.guard(actor, workspace_id, "grid_asset")
            return json.dumps(grid_asset(asset_id, workspace_id), default=str)
        except AppError as error:
            raise ResourceError(error.message) from error

    @server.prompt(name="grid_event_triage")
    def grid_event_triage(asset_id: str, workspace_id: str, context: Context) -> str:
        actor = actor_from_context(context)
        store.guard(actor, workspace_id, "grid_event_triage")
        safe_call(grid_asset, asset_id, workspace_id)
        return ("Grid event workflow v1.0. Use only scoped synthetic status and outage evidence. "
                "Do not infer switching authority, dispatch crews or issue control instructions. "
                f"Synthetic asset: {asset_id}.")

    if set(CAPABILITY_NAMES) != {"asset_status", "outage_lookup", "routed_diagnostics", "maintenance_windows", "grid_asset", "grid_event_triage"}:
        raise RuntimeError("Grid MCP registry does not match server declarations")
    return server


async def publish_asset_update(subscriptions: InMemorySubscriptionBus, workspace_id: str):
    await subscriptions.publish(ResourceUpdated(uri=f"grid://{workspace_id}/events"))
