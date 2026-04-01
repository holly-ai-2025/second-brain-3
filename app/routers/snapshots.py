from fastapi import APIRouter, HTTPException

from app.core.container import get_snapshot_service
from app.schemas.snapshots import (
    LoadSnapshotInput,
    RefreshSnapshotInput,
    LoadCollectionPackInput,
    LoadEntityPackInput,
)

router = APIRouter(tags=["snapshots"])


@router.post("/load_snapshot")
def load_snapshot(input_data: LoadSnapshotInput):
    try:
        return get_snapshot_service().load_snapshot(**input_data.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/refresh_snapshot")
def refresh_snapshot(input_data: RefreshSnapshotInput):
    try:
        return get_snapshot_service().refresh_snapshot(**input_data.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/load_collection_pack")
def load_collection_pack(input_data: LoadCollectionPackInput):
    try:
        return get_snapshot_service().load_collection_pack(**input_data.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/load_entity_pack")
def load_entity_pack(input_data: LoadEntityPackInput):
    try:
        return get_snapshot_service().load_entity_linked_pack(**input_data.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
