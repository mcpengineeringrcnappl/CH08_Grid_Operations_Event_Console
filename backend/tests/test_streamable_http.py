import json
import asyncio
import os
import sys
from pathlib import Path
import uuid

import httpx
import httpx
import pytest
from mcp import Client
from mcp.shared.subscriptions import ResourceUpdated

from app.grid_api import app
from app.grid_store import Store
from app.grid_transport import RoutedStreamableHTTPTransport
from app.grid_transport import MCPAdapter


BASE = "http://127.0.0.1:8001/mcp/"


@pytest.mark.asyncio
async def test_official_sdk_uses_stateless_streamable_http_and_discovers_grid_tools():
    Store(os.environ["DATABASE_URL"]).initialize()
    transport = RoutedStreamableHTTPTransport(BASE, "demo-operator")
    async with Client(transport, mode="2026-07-28", read_timeout_seconds=8) as client:
        assert client.protocol_version == "2026-07-28"
        tools = (await client.list_tools()).tools
        assert {tool.name for tool in tools} == {
            "asset_status", "outage_lookup", "routed_diagnostics", "maintenance_windows",
        }
        result = await client.call_tool("asset_status", {"asset_id": "AST-N-101", "workspace_id": "grid-north"})
        assert result.is_error is False
        assert result.structured_content["status"]["operating_state"] == "energized"
        assert any(item.name == "grid_asset" for item in (await client.list_resource_templates()).resource_templates)
        assert any(item.name == "grid_event_triage" for item in (await client.list_prompts()).prompts)


@pytest.mark.asyncio
async def test_gateway_rejects_missing_or_mismatched_routing_headers_before_dispatch():
    Store(os.environ["DATABASE_URL"]).initialize()
    body = {"jsonrpc": "2.0", "id": "guard-1", "method": "server/discover",
            "params": {"_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28",
                      "io.modelcontextprotocol/clientCapabilities": {}}}}
    async with httpx.AsyncClient() as client:
        missing = await client.post(BASE, headers={"Authorization": "Bearer demo-operator"}, json=body)
        assert missing.status_code == 400
        mismatch = await client.post(BASE, headers={"Authorization": "Bearer demo-operator",
                                                    "Mcp-Method": "tools/call",
                                                    "MCP-Protocol-Version": "2026-07-28"}, json=body)
        assert mismatch.status_code == 400
        unauthorized = await client.post(BASE, headers={"Authorization": "Bearer spoofed",
                                                        "Mcp-Method": "server/discover",
                                                        "MCP-Protocol-Version": "2026-07-28"}, json=body)
        assert unauthorized.status_code == 401


@pytest.mark.asyncio
async def test_mcp_listen_receives_only_the_subscribed_workspace_resource_update():
    store = Store(os.environ["DATABASE_URL"])
    store.initialize()
    adapter = MCPAdapter(store, endpoint=BASE)
    summary = f"Subscription integration fixture {uuid.uuid4().hex}"
    async with adapter.listen("demo-operator", "grid-north") as events:
        async with httpx.AsyncClient() as client:
            response = await client.post("http://127.0.0.1:8001/api/v1/admin/events/simulate",
                                         headers={"Authorization": "Bearer demo-admin",
                                                  "X-Requested-With": "grid-event-console"},
                                         json={"workspace_id": "grid-north", "asset_id": "AST-N-101",
                                               "event_type": "asset.status.changed", "severity": "warning",
                                               "summary": summary})
        assert response.status_code == 200
        event = await asyncio.wait_for(anext(events), timeout=5)
        assert isinstance(event, ResourceUpdated)
        assert event.uri == "grid://grid-north/events"
        assert event.uri != "grid://grid-south/events"
