from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/")
def root():
    return {"message": "Second Brain backend running"}


@router.get("/health")
def health():
    return {
        "status": "ok",
        "services": {
            "schema_registry": "ready",
            "entity_resolution": "ready",
            "snapshots": "ready",
            "session_memory": "ready",
            "batch_execution": "ready",
            "vector_search": "ready",
        },
    }
