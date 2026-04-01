from fastapi import APIRouter, HTTPException

from app.core.container import get_entity_resolution_service, get_vector_search_service
from app.schemas.entities import ResolveEntitiesInput

router = APIRouter(tags=["entities"])


@router.post("/bulk_resolve_entities")
def bulk_resolve_entities(input_data: ResolveEntitiesInput):
    try:
        return get_entity_resolution_service().bulk_resolve(**input_data.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/vector_search_memory")
def vector_search_memory(payload: dict):
    try:
        return get_vector_search_service().search_memories(
            query_embedding=payload.get("query_embedding") or [],
            match_count=int(payload.get("match_count", 5)),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
