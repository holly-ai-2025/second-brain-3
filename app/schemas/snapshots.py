from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


class LoadSnapshotInput(BaseModel):
    gpt_type: str = Field(..., min_length=1)
    voice_safe_only: bool = False
    snapshot_name: str = "base_snapshot"
    explicit_collection_names: list[str] | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class RefreshSnapshotInput(BaseModel):
    gpt_type: str = Field(..., min_length=1)
    voice_safe_only: bool = False
    explicit_collection_names: list[str] | None = None
    refresh_reason: str = "manual_refresh"
    metadata: dict[str, Any] = Field(default_factory=dict)


class LoadCollectionPackInput(BaseModel):
    collection_name: str = Field(..., min_length=1)
    gpt_type: str = Field(..., min_length=1)
    limit_override: int | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class LoadEntityPackInput(BaseModel):
    entity_id: str = Field(..., min_length=1)
    gpt_type: str = Field(..., min_length=1)
    metadata: dict[str, Any] = Field(default_factory=dict)
