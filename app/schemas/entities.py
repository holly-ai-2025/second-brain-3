from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


class ResolveEntitiesInput(BaseModel):
    references: list[dict[str, Any]] = Field(default_factory=list)
    session_log_id: str | None = None
    source_kind: str = "api_request"
    source_id: str | None = None
    loaded_entities: list[dict[str, Any]] = Field(default_factory=list)
    linked_entity_ids: list[str] = Field(default_factory=list)
    write_logs: bool = True
