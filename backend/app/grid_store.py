import hashlib
import json
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .grid_domain import ASSETS, CAPABILITY_NAMES, IDENTITIES, WORKSPACES, authorize
from .grid_models import AppError


def now():
    return datetime.now(timezone.utc)


def fingerprint(value: dict) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


class Store:
    def __init__(self, dsn: str):
        self.dsn = dsn

    @contextmanager
    def connect(self):
        with psycopg.connect(self.dsn, row_factory=dict_row, connect_timeout=5) as db:
            yield db

    def ready(self):
        with self.connect() as db:
            db.execute("SELECT 1")

    def initialize(self):
        with self.connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS grid_requests (
                    id TEXT PRIMARY KEY, actor TEXT NOT NULL, workspace_id TEXT NOT NULL,
                    asset_id TEXT NOT NULL, operation TEXT NOT NULL, status TEXT NOT NULL,
                    result JSONB, error JSONB, payload_hash TEXT NOT NULL, idempotency_key TEXT NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL, correlation_id TEXT NOT NULL,
                    UNIQUE(actor, workspace_id, idempotency_key)
                );
                CREATE TABLE IF NOT EXISTS grid_invocations (
                    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                    request_id TEXT NOT NULL REFERENCES grid_requests(id), actor TEXT NOT NULL,
                    workspace_id TEXT NOT NULL, rpc_id TEXT NOT NULL, method TEXT NOT NULL,
                    outcome TEXT NOT NULL, duration_ms INTEGER NOT NULL, protocol TEXT NOT NULL,
                    correlation_id TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS grid_audit (
                    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY, actor TEXT NOT NULL,
                    workspace_id TEXT NOT NULL, action TEXT NOT NULL, resource TEXT NOT NULL,
                    outcome TEXT NOT NULL, correlation_id TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL
                );
                CREATE TABLE IF NOT EXISTS grid_capability_policy (
                    workspace_id TEXT NOT NULL, capability TEXT NOT NULL, enabled BOOLEAN NOT NULL,
                    PRIMARY KEY(workspace_id, capability)
                );
                CREATE TABLE IF NOT EXISTS grid_events (
                    cursor BIGINT GENERATED ALWAYS AS IDENTITY UNIQUE,
                    event_id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL, asset_id TEXT NOT NULL,
                    event_type TEXT NOT NULL, severity TEXT NOT NULL, summary TEXT NOT NULL,
                    actor TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL
                );
                CREATE TABLE IF NOT EXISTS grid_feedback (
                    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                    request_id TEXT NOT NULL REFERENCES grid_requests(id), actor TEXT NOT NULL,
                    rating TEXT NOT NULL, reason TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL
                );
            """)
            with db.cursor() as cursor:
                cursor.executemany(
                    "INSERT INTO grid_capability_policy(workspace_id,capability,enabled) VALUES(%s,%s,TRUE) ON CONFLICT DO NOTHING",
                    [(workspace, capability) for workspace in WORKSPACES for capability in CAPABILITY_NAMES],
                )
            seeds = [
                ("GE-N-0001", "grid-north", "AST-N-101", "asset.status.changed", "info", "Synthetic asset status snapshot refreshed."),
                ("GE-S-0001", "grid-south", "AST-S-202", "outage.alert", "warning", "Synthetic feeder outage remains under crew response."),
            ]
            with db.cursor() as cursor:
                cursor.executemany(
                    "INSERT INTO grid_events(event_id,workspace_id,asset_id,event_type,severity,summary,actor,created_at) VALUES(%s,%s,%s,%s,%s,%s,'system-fixture',%s) ON CONFLICT(event_id) DO NOTHING",
                    [(*event, now()) for event in seeds],
                )

    def guard(self, actor: str, workspace_id: str, capability: str | None = None):
        authorize(actor, workspace_id)
        if capability:
            with self.connect() as db:
                row = db.execute("SELECT enabled FROM grid_capability_policy WHERE workspace_id=%s AND capability=%s",
                                 (workspace_id, capability)).fetchone()
            if not row or not row["enabled"]:
                raise AppError("capability_disabled", "This grid capability is disabled by workspace policy.", 409)

    def audit(self, db, actor: str, workspace: str, action: str, resource: str,
              outcome: str, trace: str):
        db.execute("INSERT INTO grid_audit(actor,workspace_id,action,resource,outcome,correlation_id,created_at) VALUES(%s,%s,%s,%s,%s,%s,%s)",
                   (actor, workspace, action, resource, outcome, trace, now()))

    def create_request(self, actor: str, payload: dict, key: str, trace: str) -> tuple[str, bool]:
        workspace = payload["workspace_id"]
        authorize(actor, workspace)
        asset = ASSETS.get(payload["asset_id"])
        if not asset or asset["workspace_id"] != workspace:
            raise AppError("permission_denied", "Asset is not available in the selected workspace.", 403)
        digest = fingerprint(payload)
        with self.connect() as db:
            old = db.execute("SELECT id,payload_hash,status FROM grid_requests WHERE actor=%s AND workspace_id=%s AND idempotency_key=%s",
                             (actor, workspace, key)).fetchone()
            if old:
                if old["payload_hash"] != digest:
                    raise AppError("conflict", "Idempotency key is bound to different grid request input.", 409)
                return old["id"], False
            request_id = uuid.uuid4().hex
            db.execute("INSERT INTO grid_requests(id,actor,workspace_id,asset_id,operation,status,payload_hash,idempotency_key,created_at,correlation_id) VALUES(%s,%s,%s,%s,%s,'processing',%s,%s,%s,%s)",
                       (request_id, actor, workspace, payload["asset_id"], payload["operation"], digest, key, now(), trace))
        return request_id, True

    def finish(self, actor: str, workspace: str, request_id: str, trace: str, result=None, error=None):
        status = "failed" if error else "completed"
        with self.connect() as db:
            db.execute("UPDATE grid_requests SET status=%s,result=%s,error=%s WHERE id=%s AND actor=%s AND workspace_id=%s",
                       (status, Jsonb(result) if result is not None else None, Jsonb(error) if error else None, request_id, actor, workspace))
            self.audit(db, actor, workspace, "grid_request", request_id, status, trace)

    def request(self, actor: str, workspace: str, request_id: str) -> dict:
        self.guard(actor, workspace)
        with self.connect() as db:
            row = db.execute("SELECT id,actor,workspace_id,asset_id,operation,status,result,error,created_at,correlation_id FROM grid_requests WHERE id=%s AND actor=%s AND workspace_id=%s",
                             (request_id, actor, workspace)).fetchone()
            if not row:
                raise AppError("not_found", "Grid request is not available in this workspace.", 404)
            row["invocations"] = list(db.execute("SELECT rpc_id,method,outcome,duration_ms,protocol,correlation_id FROM grid_invocations WHERE request_id=%s AND actor=%s AND workspace_id=%s ORDER BY id",
                                                   (request_id, actor, workspace)))
            return row

    def record_invocation(self, request_id: str, actor: str, workspace: str, rpc_id: str,
                          method: str, outcome: str, duration: int, protocol: str, trace: str):
        with self.connect() as db:
            db.execute("INSERT INTO grid_invocations(request_id,actor,workspace_id,rpc_id,method,outcome,duration_ms,protocol,correlation_id) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                       (request_id, actor, workspace, rpc_id, method, outcome, duration, protocol, trace))

    def events(self, actor: str, workspace: str, after: int = 0, limit: int = 100) -> dict:
        self.guard(actor, workspace)
        if after < 0 or limit < 1 or limit > 100:
            raise AppError("validation", "Event cursor or page limit is invalid.", 422)
        with self.connect() as db:
            rows = list(db.execute("SELECT cursor,event_id,workspace_id,asset_id,event_type,severity,summary,created_at FROM grid_events WHERE workspace_id=%s AND cursor>%s ORDER BY cursor LIMIT %s",
                                   (workspace, after, limit)))
        next_cursor = rows[-1]["cursor"] if rows else after
        return {"events": rows, "cursor": next_cursor, "has_more": len(rows) == limit}

    def create_simulated_event(self, actor: str, workspace: str, asset_id: str,
                               event_type: str, severity: str, summary: str, trace: str) -> dict:
        if actor != "demo-admin":
            raise AppError("permission_denied", "Only the synthetic administrator can add a simulated grid event.", 403)
        self.guard(actor, workspace)
        asset = ASSETS.get(asset_id)
        if not asset or asset["workspace_id"] != workspace:
            raise AppError("permission_denied", "Asset is not available in this workspace.", 403)
        event_id = f"GE-{uuid.uuid4().hex[:12].upper()}"
        with self.connect() as db:
            row = db.execute("INSERT INTO grid_events(event_id,workspace_id,asset_id,event_type,severity,summary,actor,created_at) VALUES(%s,%s,%s,%s,%s,%s,%s,%s) RETURNING cursor,event_id,workspace_id,asset_id,event_type,severity,summary,created_at",
                             (event_id, workspace, asset_id, event_type, severity, summary, actor, now())).fetchone()
            self.audit(db, actor, workspace, "simulate_grid_event", event_id, "created", trace)
        return row

    def history(self, actor: str, workspace: str) -> dict:
        self.guard(actor, workspace)
        with self.connect() as db:
            requests = list(db.execute("SELECT id,asset_id,operation,status,created_at,correlation_id FROM grid_requests WHERE actor=%s AND workspace_id=%s ORDER BY created_at DESC LIMIT 50",
                                       (actor, workspace)))
            audit = list(db.execute("SELECT action,resource,outcome,correlation_id,created_at FROM grid_audit WHERE actor=%s AND workspace_id=%s ORDER BY id DESC LIMIT 50",
                                    (actor, workspace)))
        return {"requests": requests, "audit": audit}

    def feedback(self, request_id: str, actor: str, workspace: str, rating: str, reason: str):
        self.request(actor, workspace, request_id)
        with self.connect() as db:
            db.execute("INSERT INTO grid_feedback(request_id,actor,rating,reason,created_at) VALUES(%s,%s,%s,%s,%s)",
                       (request_id, actor, rating, reason, now()))

    def capabilities(self, workspace: str, include_disabled: bool = False) -> dict[str, bool]:
        with self.connect() as db:
            rows = db.execute("SELECT capability,enabled FROM grid_capability_policy WHERE workspace_id=%s", (workspace,))
            result = {row["capability"]: row["enabled"] for row in rows}
        return result if include_disabled else {key: value for key, value in result.items() if value}

    def set_capability(self, workspace: str, capability: str, enabled: bool, actor: str, trace: str):
        if actor != "demo-admin":
            raise AppError("permission_denied", "Capability administration requires the synthetic administrator.", 403)
        if capability not in CAPABILITY_NAMES:
            raise AppError("not_found", "Grid capability is not registered.", 404)
        with self.connect() as db:
            db.execute("UPDATE grid_capability_policy SET enabled=%s WHERE workspace_id=%s AND capability=%s",
                       (enabled, workspace, capability))
            self.audit(db, actor, workspace, "capability_policy", capability,
                       "enabled" if enabled else "disabled", trace)
