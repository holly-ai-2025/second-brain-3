from fastapi import APIRouter
from app.core.container import get_supabase
from app.schemas.tasks import TaskCreateInput

router = APIRouter(tags=["tasks"])


@router.get("/tasks")
def get_tasks():
    supabase = get_supabase()
    result = supabase.table("tasks").select("*").order("id").execute()
    return result.data or []


@router.post("/tasks")
def add_task(input_data: TaskCreateInput):
    supabase = get_supabase()
    payload = {"title": input_data.title.strip(), "status": input_data.status.strip()}
    result = supabase.table("tasks").insert(payload).execute()
    return result.data or []
