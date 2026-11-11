import os
import uuid

import pytest

from app.grid_models import AppError
from app.grid_store import Store


def test_event_cursor_replay_is_workspace_scoped_and_simulation_is_admin_only():
    store = Store(os.environ["DATABASE_URL"])
    store.initialize()
    initial = store.events("demo-operator", "grid-north")
    assert initial["events"]
    cursor = initial["events"][-1]["cursor"]
    event = store.create_simulated_event("demo-admin", "grid-north", "AST-N-101",
                                         "asset.status.changed", "warning", "Synthetic test alert received.",
                                         "trace-event-test")
    replay = store.events("demo-operator", "grid-north", cursor)
    assert replay["events"][-1]["event_id"] == event["event_id"]
    assert replay["cursor"] == event["cursor"]
    with pytest.raises(AppError) as error:
        store.events("demo-operator", "grid-south")
    assert error.value.category == "permission_denied"
    with pytest.raises(AppError) as error:
        store.create_simulated_event("demo-operator", "grid-north", "AST-N-101",
                                     "outage.alert", "warning", "Synthetic unauthorized event.",
                                     "trace-denied")
    assert error.value.category == "permission_denied"


def test_request_creation_is_idempotent_for_same_payload():
    store = Store(os.environ["DATABASE_URL"])
    key = f"grid-test-{uuid.uuid4().hex}"
    body = {"workspace_id": "grid-north", "asset_id": "AST-N-101", "operation": "status", "question": "Read status"}
    first, fresh = store.create_request("demo-operator", body, key, "trace-first")
    replay, replay_fresh = store.create_request("demo-operator", body, key, "trace-replay")
    assert first == replay
    assert fresh is True
    assert replay_fresh is False
