from fastapi import APIRouter, HTTPException

from app.core.container import (
    get_snapshot_service,
    get_entity_resolution_service,
    get_session_memory_service,
    get_batch_execution_service,
    get_schema_registry_service,
)
from app.schemas.common import CompanionInput
from app.schemas.snapshots import LoadSnapshotInput, RefreshSnapshotInput, LoadCollectionPackInput, LoadEntityPackInput
from app.schemas.entities import ResolveEntitiesInput
from app.schemas.memory import SaveSessionMemoryInput
from app.schemas.batches import ExecuteBatchInput, UndoBatchInput

router = APIRouter(tags=["companion"])


@router.post("/companion")
def companion(input_data: CompanionInput):
    action = input_data.action.strip().lower()
    payload = input_data.payload or {}

    try:
        if action == "load_snapshot":
            request = LoadSnapshotInput(**payload)
            return {"action": action, "result": get_snapshot_service().load_snapshot(**request.model_dump())}

        if action == "refresh_snapshot":
            request = RefreshSnapshotInput(**payload)
            return {"action": action, "result": get_snapshot_service().refresh_snapshot(**request.model_dump())}

        if action == "load_collection_pack":
            request = LoadCollectionPackInput(**payload)
            return {"action": action, "result": get_snapshot_service().load_collection_pack(**request.model_dump())}

        if action == "load_entity_pack":
            request = LoadEntityPackInput(**payload)
            return {"action": action, "result": get_snapshot_service().load_entity_linked_pack(**request.model_dump())}

        if action == "bulk_resolve_entities":
            request = ResolveEntitiesInput(**payload)
            return {"action": action, "result": get_entity_resolution_service().bulk_resolve(**request.model_dump())}

        if action == "save_session_memory":
            request = SaveSessionMemoryInput(**payload)
            return {"action": action, "result": get_session_memory_service().save_session_memory(**request.model_dump())}

        if action == "apply_batch":
            request = ExecuteBatchInput(**payload)
            return {"action": action, "result": get_batch_execution_service().execute_batch(**request.model_dump())}

        if action == "undo_batch":
            request = UndoBatchInput(**payload)
            return {"action": action, "result": get_batch_execution_service().undo_batch(batch_id=request.execution_id)}

        if action == "load_schema_overview":
            return {"action": action, "result": get_schema_registry_service().get_schema_overview()}

        if action == "load_collection_registry":
            rows = get_schema_registry_service().get_registry_rows()
            return {"action": action, "result": {"count": len(rows), "collections": rows}}

        if action == "load_relationship_map":
            return {"action": action, "result": get_schema_registry_service().get_relationship_map()}

        raise HTTPException(status_code=400, detail=f"Unsupported companion action: {action}")

    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
