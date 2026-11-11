import pytest

from app.grid_protocol import ProtocolValidationError, validate_http_route


def message(method="tools/call", name="asset_status"):
    params = {"name": name, "arguments": {"asset_id": "AST-N-101", "workspace_id": "grid-north"}}
    params["_meta"] = {"io.modelcontextprotocol/protocolVersion": "2026-07-28",
                       "io.modelcontextprotocol/clientCapabilities": {}}
    return {"jsonrpc": "2.0", "id": "route-test-1", "method": method, "params": params}


def headers(method="tools/call", name="asset_status"):
    return {"Mcp-Method": method, "Mcp-Name": name, "MCP-Protocol-Version": "2026-07-28"}


def test_route_headers_must_mirror_body_metadata():
    route = validate_http_route(message(), headers())
    assert route == {"method": "tools/call", "name": "asset_status", "protocol_version": "2026-07-28"}


def test_mismatched_method_name_and_version_are_rejected():
    for request_headers in [
        headers(method="resources/read"),
        headers(name="outage_lookup"),
        {**headers(), "MCP-Protocol-Version": "2025-11-25"},
        {"Mcp-Name": "asset_status", "MCP-Protocol-Version": "2026-07-28"},
    ]:
        with pytest.raises(ProtocolValidationError):
            validate_http_route(message(), request_headers)


def test_unknown_protocol_metadata_is_rejected():
    request = message()
    request["params"]["_meta"]["io.modelcontextprotocol/protocolVersion"] = "2025-11-25"
    with pytest.raises(ProtocolValidationError, match="Unsupported"):
        validate_http_route(request, headers())
