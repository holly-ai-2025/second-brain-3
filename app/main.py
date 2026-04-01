from fastapi import FastAPI

from app.routers import health, tasks, schema, snapshots, entities, memory, batches, companion


def create_app() -> FastAPI:
    app = FastAPI(
        title="Second Brain 2 Backend",
        version="0.1.0",
        description="GPT-led, backend-enforced AI Companion backend.",
    )

    app.include_router(health.router)
    app.include_router(tasks.router)
    app.include_router(schema.router)
    app.include_router(snapshots.router)
    app.include_router(entities.router)
    app.include_router(memory.router)
    app.include_router(batches.router)
    app.include_router(companion.router)

    return app


app = create_app()
