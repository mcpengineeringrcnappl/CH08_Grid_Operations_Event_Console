import json
from typing import Any

SUPPORTED_VERSION = "2026-07-28"
PROTOCOL_VERSION_KEY = "io.modelcontextprotocol/protocolVersion"
CLIENT_CAPS_KEY = "io.modelcontextprotocol/clientCapabilities"


class ProtocolValidationError(ValueError):
    pass


def expected_route_name(message: dict[str, Any]) -> str | None:
    method = message.get("method")
    params = message.get("params") or {}
    if method in {"tools/call", "prompts/get"}:
        return params.get("name")
    if method == "resources/read":
        return params.get("uri")
    return None


def validate_http_route(message: dict[str, Any], headers: dict[str, str]):
    lowered = {key.lower(): value for key, value in headers.items()}
    if message.get("jsonrpc") != "2.0" or not isinstance(message.get("id"), (str, int)):
        raise ProtocolValidationError("A correlated JSON-RPC 2.0 request is required.")
    method = message.get("method")
    if not isinstance(method, str) or not method:
        raise ProtocolValidationError("A JSON-RPC method is required.")
    params = message.get("params")
    meta = params.get("_meta") if isinstance(params, dict) else None
    if not isinstance(meta, dict):
        raise ProtocolValidationError("Modern MCP request metadata is required.")
    if meta.get(PROTOCOL_VERSION_KEY) != SUPPORTED_VERSION:
        raise ProtocolValidationError("Unsupported or missing MCP protocol version metadata.")
    if not isinstance(meta.get(CLIENT_CAPS_KEY), dict):
        raise ProtocolValidationError("Client capabilities metadata must be an object.")
    if lowered.get("mcp-method") != method:
        raise ProtocolValidationError("Mcp-Method header is missing or does not match the request body.")
    expected_name = expected_route_name(message)
    if expected_name is not None and lowered.get("mcp-name") != expected_name:
        raise ProtocolValidationError("Mcp-Name header is missing or does not match the request body.")
    if lowered.get("mcp-protocol-version") != meta[PROTOCOL_VERSION_KEY]:
        raise ProtocolValidationError("MCP-Protocol-Version header is missing or does not match request metadata.")
    return {"method": method, "name": expected_name, "protocol_version": meta[PROTOCOL_VERSION_KEY]}


def add_routing_headers(request):
    if request.method.upper() != "POST":
        return
    try:
        body = json.loads(request.content)
    except (ValueError, TypeError) as error:
        raise ProtocolValidationError("MCP request body must be valid JSON.") from error
    if not isinstance(body, dict):
        raise ProtocolValidationError("Batched MCP requests are not enabled in this grid console.")
    method = body.get("method")
    if not isinstance(method, str):
        raise ProtocolValidationError("MCP request method is required.")
    request.headers["Mcp-Method"] = method
    name = expected_route_name(body)
    if name is not None:
        request.headers["Mcp-Name"] = str(name)
    params = body.get("params")
    meta = params.get("_meta") if isinstance(params, dict) else None
    version = meta.get(PROTOCOL_VERSION_KEY) if isinstance(meta, dict) else None
    if isinstance(version, str):
        request.headers["MCP-Protocol-Version"] = version
