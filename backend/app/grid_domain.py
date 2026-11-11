from datetime import datetime, timezone

from .grid_models import AppError

LIVE_PROTOCOL_VERSION = "2026-07-28"
FIXTURE_UPDATED_AT = "2026-11-08T10:00:00Z"
WORKSPACES = {
    "grid-north": {"id": "grid-north", "name": "Northline Grid Control", "region": "Synthetic northern service area"},
    "grid-south": {"id": "grid-south", "name": "Southline Reliability Operations", "region": "Synthetic southern service area"},
}
IDENTITIES = {
    "demo-operator": {"id": "operator-01", "name": "Morgan Lee", "role": "grid operator", "workspaces": ["grid-north"]},
    "demo-engineer": {"id": "engineer-01", "name": "Avery Chen", "role": "control-room engineer", "workspaces": ["grid-north", "grid-south"]},
    "demo-analyst": {"id": "analyst-01", "name": "Riley Patel", "role": "reliability analyst", "workspaces": ["grid-north", "grid-south"]},
    "demo-admin": {"id": "admin-01", "name": "Taylor Quinn", "role": "administrator", "workspaces": list(WORKSPACES)},
}
ASSETS = {
    "AST-N-101": {"asset_id": "AST-N-101", "workspace_id": "grid-north", "name": "Cedar Ridge Substation", "asset_type": "substation", "region": "North-3", "nominal_voltage_kv": 115, "source": "grid://grid-north/assets/AST-N-101"},
    "AST-S-202": {"asset_id": "AST-S-202", "workspace_id": "grid-south", "name": "Riverbend Feeder 12", "asset_type": "distribution feeder", "region": "South-2", "nominal_voltage_kv": 34.5, "source": "grid://grid-south/assets/AST-S-202"},
}
STATUSES = {
    "AST-N-101": {"operating_state": "energized", "load_percent": 72, "frequency_hz": 60.01, "updated_at": FIXTURE_UPDATED_AT},
    "AST-S-202": {"operating_state": "degraded", "load_percent": 91, "frequency_hz": 59.98, "updated_at": FIXTURE_UPDATED_AT},
}
OUTAGES = {
    "AST-N-101": {"outage_id": "OUT-N-044", "status": "monitoring", "customers_affected": 0, "opened_at": "2026-11-08T08:30:00Z", "source": "ops://grid-north/outages/OUT-N-044"},
    "AST-S-202": {"outage_id": "OUT-S-017", "status": "crew_dispatched", "customers_affected": 126, "opened_at": "2026-11-08T09:10:00Z", "source": "ops://grid-south/outages/OUT-S-017"},
}
DIAGNOSTICS = {
    "AST-N-101": [{"code": "BREAKER-TEMP-04", "severity": "warning", "description": "Breaker cabinet temperature exceeds synthetic advisory threshold.", "source": "telemetry://grid-north/AST-N-101/temperature"}],
    "AST-S-202": [{"code": "FEEDER-LOAD-91", "severity": "warning", "description": "Feeder load is above the synthetic planning threshold.", "source": "telemetry://grid-south/AST-S-202/load"}],
}
MAINTENANCE_WINDOWS = {
    "AST-N-101": [{"window_id": "MW-N-0700", "starts_at": "2026-11-12T07:00:00-05:00", "duration_minutes": 60, "crew": "Northline inspection team"}],
    "AST-S-202": [{"window_id": "MW-S-2100", "starts_at": "2026-11-13T21:00:00-05:00", "duration_minutes": 120, "crew": "Southline line crew"}],
}
CAPABILITY_NAMES = {
    "asset_status": "tool", "outage_lookup": "tool", "routed_diagnostics": "tool",
    "maintenance_windows": "tool", "grid_asset": "resource", "grid_event_triage": "prompt",
}
SIDE_EFFECT_CAPABILITIES: set[str] = set()
DEMO_TOKENS = {token: token for token in IDENTITIES}


def authorize(actor: str, workspace_id: str) -> dict:
    identity = IDENTITIES.get(actor)
    if not identity or workspace_id not in identity["workspaces"]:
        raise AppError("permission_denied", "This identity is not authorized for the selected grid workspace.", 403)
    return identity


def source(label: str, uri: str) -> dict:
    return {"provider": "synthetic-grid-systems", "label": label, "uri": uri,
            "updated_at": FIXTURE_UPDATED_AT, "classification": "synthetic"}


def get_asset(asset_id: str, workspace_id: str) -> dict:
    asset = ASSETS.get(asset_id)
    if not asset or asset["workspace_id"] != workspace_id:
        raise AppError("not_found", "Grid asset is not available in this workspace.", 404)
    return {**asset, "source_metadata": source("Synthetic grid asset registry", asset["source"])}


def asset_status(asset_id: str, workspace_id: str) -> dict:
    asset = get_asset(asset_id, workspace_id)
    return {"asset": asset, "status": STATUSES[asset_id],
            "source": source("Synthetic grid telemetry snapshot", f"telemetry://{workspace_id}/{asset_id}/status"),
            "limitation": "Synthetic operational context only; not a switching or safety instruction."}


def outage_lookup(asset_id: str, workspace_id: str) -> dict:
    get_asset(asset_id, workspace_id)
    return {"asset_id": asset_id, "outage": OUTAGES[asset_id],
            "source": source("Synthetic outage management index", OUTAGES[asset_id]["source"])}


def routed_diagnostics(asset_id: str, workspace_id: str) -> dict:
    asset = get_asset(asset_id, workspace_id)
    return {"asset_id": asset_id, "diagnostics": DIAGNOSTICS[asset_id],
            "route": {"service": "grid-diagnostics", "region": asset["region"], "operation": "routed_diagnostics"},
            "source": source("Synthetic diagnostics router", f"diagnostics://{workspace_id}/{asset_id}")}


def maintenance_windows(asset_id: str, workspace_id: str) -> dict:
    get_asset(asset_id, workspace_id)
    return {"asset_id": asset_id, "windows": MAINTENANCE_WINDOWS[asset_id],
            "source": source("Synthetic maintenance planner", f"ops://{workspace_id}/{asset_id}/windows"),
            "notice": "Lookup only; no work order or switching action is created."}


def grid_asset(asset_id: str, workspace_id: str) -> dict:
    asset = get_asset(asset_id, workspace_id)
    return {"asset": asset, "status": STATUSES[asset_id], "outage": OUTAGES[asset_id],
            "source": source("Synthetic grid asset record", asset["source"]),
            "captured_at": datetime.now(timezone.utc).isoformat()}
