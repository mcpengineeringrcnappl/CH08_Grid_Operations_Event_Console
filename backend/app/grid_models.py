from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class GridModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AppError(Exception):
    def __init__(self, category: str, message: str, status: int = 400, retryable: bool = False):
        super().__init__(message)
        self.category = category
        self.message = message
        self.status = status
        self.retryable = retryable


class GridRequestInput(GridModel):
    workspace_id: Literal["grid-north", "grid-south"]
    asset_id: Literal["AST-N-101", "AST-S-202"]
    operation: Literal["status", "outage", "diagnostics", "maintenance"] = "status"
    question: str = Field(default="", max_length=500)


class SimulatedEventInput(GridModel):
    workspace_id: Literal["grid-north", "grid-south"]
    asset_id: Literal["AST-N-101", "AST-S-202"]
    event_type: Literal["asset.status.changed", "outage.alert", "telemetry.threshold"]
    severity: Literal["info", "warning", "critical"]
    summary: str = Field(min_length=8, max_length=240)


class FeedbackInput(GridModel):
    workspace_id: Literal["grid-north", "grid-south"]
    rating: Literal["helpful", "incorrect", "unsafe"]
    reason: str = Field(default="", max_length=500)


class RequestOut(GridModel):
    id: str
    actor: str
    workspace_id: str
    asset_id: str
    operation: Literal["status", "outage", "diagnostics", "maintenance"]
    status: Literal["completed", "failed"]
    result: dict[str, object] | None = None
    error: dict[str, object] | None = None
    created_at: datetime
    correlation_id: str
    invocations: list[dict[str, object]] = Field(default_factory=list)
