from fastapi import APIRouter, HTTPException

from app.core.container import get_batch_execution_service
from app.schemas.batches import ExecuteBatchInput, UndoBatchInput

router = APIRouter(tags=["batches"])


@router.post("/apply_batch")
def apply_batch(input_data: ExecuteBatchInput):
    try:
        return get_batch_execution_service().execute_batch(**input_data.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/undo_batch")
def undo_batch(input_data: UndoBatchInput):
    try:
        return get_batch_execution_service().undo_batch(batch_id=input_data.execution_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
