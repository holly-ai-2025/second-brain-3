from fastapi import APIRouter, HTTPException

from app.core.container import get_schema_registry_service
from app.schemas.schema import UpsertCollectionDefinitionInput

router = APIRouter(tags=["schema"])


@router.get("/load_schema_overview")
def load_schema_overview():
    return get_schema_registry_service().get_schema_overview()


@router.get("/load_collection_registry")
def load_collection_registry():
    rows = get_schema_registry_service().get_registry_rows()
    return {"count": len(rows), "collections": rows}


@router.get("/load_relationship_map")
def load_relationship_map():
    return get_schema_registry_service().get_relationship_map()


@router.get("/load_collection_schema/{collection_name}")
def load_collection_schema(collection_name: str):
    try:
        return get_schema_registry_service().get_collection_schema(collection_name)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/update_collection_registry")
def update_collection_registry(input_data: UpsertCollectionDefinitionInput):
    try:
        return get_schema_registry_service().upsert_collection_definition(**input_data.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/create_collection")
def create_collection(input_data: UpsertCollectionDefinitionInput):
    try:
        return get_schema_registry_service().create_collection_definition(**input_data.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
