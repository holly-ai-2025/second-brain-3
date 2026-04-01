from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


class StartConversationInput(BaseModel):
    session_name: str | None = None
    session_type: str | None = None
    source: str | None = "manual_start"
    metadata: dict[str, Any] = Field(default_factory=dict)


class SaveSessionMemoryInput(BaseModel):
    gpt_type: str = Field(..., min_length=1)
    session_type: str = Field(..., min_length=1)
    closure_command: str = Field(..., min_length=1)
    session_memory_items: list[dict[str, Any]] = Field(default_factory=list)
    conversation_id: str | None = None
    snapshot_type: str | None = None
    snapshot_context: dict[str, Any] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)
    session_summary: str | None = None
    source: str | None = "api"
    auto_create_conversation: bool = True
    write_resolution_logs: bool = True
