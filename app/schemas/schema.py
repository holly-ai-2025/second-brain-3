from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


class UpsertCollectionDefinitionInput(BaseModel):
    collection_name: str = Field(..., min_length=1)
    display_name: str = Field(..., min_length=1)
    table_name: str = Field(..., min_length=1)
    description: str | None = None
    entity_type: str | None = None
    primary_key_field: str = "id"
    default_fields: list[str] = Field(default_factory=list)
    default_limit: int = 10
    load_mode: str = "standard"
    load_priority: int = 100
    snapshot_included: bool = False
    voice_safe: bool = False
    searchable: bool = True
    vector_enabled: bool = False
    editable_by_gpt_types: list[str] = Field(default_factory=list)
    relationship_targets: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
