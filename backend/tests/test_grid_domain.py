import pytest

from app.grid_domain import asset_status, authorize, get_asset, outage_lookup
from app.grid_models import AppError


def test_grid_workspace_scopes_and_fixtures_are_synthetic():
    assert authorize("demo-operator", "grid-north")["role"] == "grid operator"
    assert get_asset("AST-N-101", "grid-north")["source_metadata"]["classification"] == "synthetic"
    with pytest.raises(AppError) as error:
        authorize("demo-operator", "grid-south")
    assert error.value.category == "permission_denied"
    with pytest.raises(AppError) as error:
        get_asset("AST-S-202", "grid-north")
    assert error.value.status == 404


def test_status_and_outage_results_include_provenance_and_limits():
    status = asset_status("AST-N-101", "grid-north")
    outage = outage_lookup("AST-S-202", "grid-south")
    assert status["status"]["operating_state"] == "energized"
    assert "not a switching" in status["limitation"]
    assert outage["outage"]["customers_affected"] == 126
    assert outage["source"]["classification"] == "synthetic"
