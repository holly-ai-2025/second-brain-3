from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


class ExecuteBatchInput(BaseModel):
    operations: list[dict[str, Any]] = Field(default_factory=list)
    session_log_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    gpt_type: str = "action_gpt"
    summary: str | None = None


class UndoBatchInput(BaseModel):
    execution_id: str = Field(..., min_length=1)
