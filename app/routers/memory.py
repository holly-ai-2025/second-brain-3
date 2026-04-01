from fastapi import APIRouter, HTTPException

from app.core.container import get_session_memory_service, get_supabase
from app.schemas.memory import StartConversationInput, SaveSessionMemoryInput

router = APIRouter(tags=["memory"])


@router.post("/start_conversation")
def start_conversation(input_data: StartConversationInput):
    supabase = get_supabase()
    result = supabase.table("conversations").insert(input_data.model_dump()).execute()
    rows = result.data or []
    if not rows:
        raise HTTPException(status_code=500, detail="Failed to create conversation.")
    return rows[0]


@router.post("/save_session_memory")
def save_session_memory(input_data: SaveSessionMemoryInput):
    try:
        return get_session_memory_service().save_session_memory(**input_data.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
