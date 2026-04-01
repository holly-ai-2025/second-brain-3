# Second Brain 2 — Full First-Pass Backend

This is a **first-pass full release bundle** for the GPT-led, backend-enforced AI Companion.

## Run locally

1. Copy `.env.example` to `.env` and fill in your values.
2. Run the SQL in `migrations/001_registry_entity_session_vector_foundation.sql` in Supabase SQL Editor.
3. Install dependencies:

```powershell
pip install -r requirements.txt
```

4. Start the server:

```powershell
uvicorn main:app --reload
```

5. Open:
- `/health`
- `/docs`

## Design notes

- Root `main.py` is only a shim for `uvicorn main:app`.
- The real FastAPI app lives in `app/main.py`.
- The backend does not do free-form reasoning.
- The backend owns validation, registry, snapshots, resolution, batches, undo, and session memory.
- Vector retrieval is included as an early retrieval layer, but it is not the authority for truth or execution.
